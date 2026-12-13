#define _GNU_SOURCE
/* davemusik – Retro-Internetradio für Dave OS (Miyoo Mini Plus)
 *
 * Spielt einen MP3-Stream über HTTP ab (wie das Radio der Dave Box im Browser).
 * Aufruf: davemusik <lautstärke 0-128> <url> [url ...]
 * Die Adressen werden reihum probiert; bricht ein Sender ab, kommt nach kurzer Pause der nächste.
 * SIGTERM/SIGINT: leise ausblenden und beenden.
 *
 * Dekodiert wird mit SDL_mixer (MP3 über libmad) des Geräts. Den Datenstrom liefert eine eigene
 * SDL_RWops über einen Socket; die ersten 64 KB bleiben im Speicher, damit SDL_mixer beim
 * Erkennen des Formats zurückspulen kann.
 */
#include <SDL/SDL.h>
#include <netdb.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <unistd.h>
#include <pthread.h>
#include <time.h>

#include <stdint.h>
#include "mad.h"

/* Ablauf: Netz-Faden -> Ring mit MP3-Daten -> Dekodier-Faden (libmad) -> Ring mit fertigem Ton
   -> SDL-Tonausgabe. Die Ausgabe nimmt nur fertigen Ton und wartet nie auf WLAN oder Dekoder.
   Die Ausgabe läuft mit der Abtastrate des Senders (sonst spielt alles zu schnell). */

#define MP3_RING (512 * 1024)              /* ~25 s bei 160 kbit/s */
#define PCM_RING (48000 * 4)               /* Stereo-Rahmen: ~4 s */
#define PCM_START (44100 * 3 / 2)          /* 1,5 s fertigen Ton sammeln, dann los */

static volatile int ende;
static void signal_ende(int s) { (void)s; ende = 1; }

static pthread_mutex_t sperre = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t neu = PTHREAD_COND_INITIALIZER;

/* MP3-Ring (vom Netz) */
static unsigned char *mp3;
static long mp3_lese, mp3_schreib;
static int netz_ende, strom_stop, fd = -1;

/* Ton-Ring (int16 Stereo) */
static int16_t *pcm;
static long pcm_lese, pcm_schreib;
static int dekoder_ende, rate;
static volatile int laut_jetzt;
static long dekoder_vorlauf;               /* schon gelesene Bytes am Anfang von ein[] */            /* 0..128, für Ein-/Ausblenden */

static void warte(void)
{
    struct timespec t; clock_gettime(CLOCK_REALTIME, &t);
    t.tv_nsec += 200000000; if (t.tv_nsec >= 1000000000) { t.tv_sec++; t.tv_nsec -= 1000000000; }
    pthread_cond_timedwait(&neu, &sperre, &t);
}

static void *netz_faden(void *x)
{
    (void)x;
    unsigned char puf[8192];
    for (;;) {
        pthread_mutex_lock(&sperre);
        while (!ende && !strom_stop && mp3_schreib - mp3_lese > MP3_RING - (long)sizeof puf) warte();
        int stop = ende || strom_stop;
        pthread_mutex_unlock(&sperre);
        if (stop) break;
        long r = recv(fd, puf, sizeof puf, 0);
        pthread_mutex_lock(&sperre);
        if (r <= 0) { netz_ende = 1; pthread_cond_broadcast(&neu); pthread_mutex_unlock(&sperre); break; }
        for (long i = 0; i < r; i++) mp3[(mp3_schreib + i) % MP3_RING] = puf[i];
        mp3_schreib += r;
        pthread_cond_broadcast(&neu);
        pthread_mutex_unlock(&sperre);
    }
    return NULL;
}

static long mp3_holen(unsigned char *z, long n)
{
    pthread_mutex_lock(&sperre);
    while (!ende && !strom_stop && !netz_ende && mp3_schreib == mp3_lese) warte();
    long da = mp3_schreib - mp3_lese;
    if (da > n) da = n;
    for (long i = 0; i < da; i++) z[i] = mp3[(mp3_lese + i) % MP3_RING];
    mp3_lese += da;
    pthread_cond_broadcast(&neu);
    pthread_mutex_unlock(&sperre);
    return da;
}

static inline int16_t wandeln(mad_fixed_t s)
{
    s += 1L << (MAD_F_FRACBITS - 16);                          /* runden */
    if (s >= MAD_F_ONE) s = MAD_F_ONE - 1;
    else if (s < -MAD_F_ONE) s = -MAD_F_ONE;
    return (int16_t)(s >> (MAD_F_FRACBITS + 1 - 16));
}

/* WAV-Strom (z. B. CD-Spuren der Jukebox): 16 Bit PCM, Mono oder Stereo, unverändert in den Ton-Ring */
static void wav_dekodieren(const unsigned char *kopf, long da)
{
    int kanaele = 2, hz = 44100;
    long p = 12;                                       /* nach „RIFF....WAVE“ */
    unsigned char k[8];
    unsigned char *anfang = malloc(da);
    memcpy(anfang, kopf, da);
    long a_pos = 12, a_len = da;
    for (;;) {                                         /* Blöcke bis „data“ */
        for (int i = 0; i < 8; i++) {
            if (a_pos < a_len) k[i] = anfang[a_pos++];
            else if (mp3_holen(k + i, 1) != 1) { free(anfang); return; }
        }
        p += 8;
        unsigned long l = k[4] | k[5] << 8 | k[6] << 16 | (unsigned long)k[7] << 24;
        if (!memcmp(k, "data", 4)) break;
        unsigned char f[16];
        for (unsigned long i = 0; i < l; i++) {
            unsigned char c;
            if (a_pos < a_len) c = anfang[a_pos++];
            else if (mp3_holen(&c, 1) != 1) { free(anfang); return; }
            if (i < 16) f[i] = c;
        }
        if (!memcmp(k, "fmt ", 4) && l >= 16) { kanaele = f[2] | f[3] << 8; hz = f[4] | f[5] << 8 | f[6] << 16 | f[7] << 24; }
    }
    pthread_mutex_lock(&sperre);
    rate = hz; pthread_cond_broadcast(&neu);
    pthread_mutex_unlock(&sperre);
    unsigned char roh[8192 + 4];
    long rest = 0;
    int rahmen = kanaele == 1 ? 2 : 4;
    while (!ende && !strom_stop) {
        long n;
        if (a_pos < a_len) { n = a_len - a_pos; if (n > 8192) n = 8192; memcpy(roh + rest, anfang + a_pos, n); a_pos += n; }
        else n = mp3_holen(roh + rest, 8192);
        if (n <= 0) break;
        n += rest;
        long f = n / rahmen;
        pthread_mutex_lock(&sperre);
        while (!ende && !strom_stop && pcm_schreib - pcm_lese > PCM_RING - f) warte();
        for (long i = 0; i < f; i++) {
            long z = ((pcm_schreib + i) % PCM_RING) * 2;
            const unsigned char *q = roh + i * rahmen;
            int16_t l = (int16_t)(q[0] | q[1] << 8);
            pcm[z] = l;
            pcm[z + 1] = rahmen == 4 ? (int16_t)(q[2] | q[3] << 8) : l;
        }
        pcm_schreib += f;
        pthread_mutex_unlock(&sperre);
        rest = n - f * rahmen;
        memmove(roh, roh + f * rahmen, rest);
    }
    free(anfang);
}

static void *dekoder_faden(void *x)
{
    (void)x;
    static unsigned char ein[16384 + MAD_BUFFER_GUARD];
    {   /* Erst schauen: WAV oder MP3? */
        unsigned char k[12];
        long n = 0;
        while (n < 12) { long r = mp3_holen(k + n, 12 - n); if (r <= 0) break; n += r; }
        if (n == 12 && !memcmp(k, "RIFF", 4) && !memcmp(k + 8, "WAVE", 4)) {
            wav_dekodieren(k, 12);
            pthread_mutex_lock(&sperre);
            dekoder_ende = 1; pthread_cond_broadcast(&neu);
            pthread_mutex_unlock(&sperre);
            return NULL;
        }
        memcpy(ein, k, n);                             /* MP3: die 12 Bytes gehören dazu */
        long m = mp3_holen(ein + n, 16384 - n);
        if (m > 0) n += m;
        if (n <= 0) { pthread_mutex_lock(&sperre); dekoder_ende = 1; pthread_cond_broadcast(&neu); pthread_mutex_unlock(&sperre); return NULL; }
        dekoder_vorlauf = n;
    }
    struct mad_stream st; struct mad_frame fr; struct mad_synth sy;
    mad_stream_init(&st); mad_frame_init(&fr); mad_synth_init(&sy);
    mad_stream_buffer(&st, ein, dekoder_vorlauf);
    while (!ende && !strom_stop) {
        if (st.error == MAD_ERROR_BUFLEN) {
            size_t rest = 0;
            if (st.next_frame) { rest = st.bufend - st.next_frame; memmove(ein, st.next_frame, rest); }
            long n = mp3_holen(ein + rest, 16384 - rest);
            if (n <= 0) break;
            mad_stream_buffer(&st, ein, rest + n);
            st.error = MAD_ERROR_NONE;
        }
        if (mad_frame_decode(&fr, &st)) {
            if (MAD_RECOVERABLE(st.error) || st.error == MAD_ERROR_BUFLEN) continue;
            break;
        }
        mad_synth_frame(&sy, &fr);
        int n = sy.pcm.length, zwei = sy.pcm.channels == 2;
        pthread_mutex_lock(&sperre);
        if (!rate) { rate = sy.pcm.samplerate; pthread_cond_broadcast(&neu); }
        while (!ende && !strom_stop && pcm_schreib - pcm_lese > PCM_RING - n) warte();
        for (int i = 0; i < n; i++) {
            long k = ((pcm_schreib + i) % PCM_RING) * 2;
            pcm[k] = wandeln(sy.pcm.samples[0][i]);
            pcm[k + 1] = wandeln(sy.pcm.samples[zwei ? 1 : 0][i]);
        }
        pcm_schreib += n;
        pthread_mutex_unlock(&sperre);
    }
    mad_synth_finish(&sy); mad_frame_finish(&fr); mad_stream_finish(&st);
    pthread_mutex_lock(&sperre);
    dekoder_ende = 1; pthread_cond_broadcast(&neu);
    pthread_mutex_unlock(&sperre);
    return NULL;
}

static long luecken;                        /* wie oft die Ausgabe leer lief (Protokoll) */
static void ton_ausgabe(void *u, Uint8 *aus, int len)
{
    (void)u;
    int16_t *o = (int16_t *)aus;
    long n = len / 4, da;
    pthread_mutex_lock(&sperre);
    da = pcm_schreib - pcm_lese;
    if (da > n) da = n;
    for (long i = 0; i < da; i++) {
        long k = ((pcm_lese + i) % PCM_RING) * 2;
        o[2 * i] = pcm[k]; o[2 * i + 1] = pcm[k + 1];
    }
    pcm_lese += da;
    pthread_cond_broadcast(&neu);
    pthread_mutex_unlock(&sperre);
    if (da < n) { memset(o + 2 * da, 0, (n - da) * 4); if (!dekoder_ende) luecken++; }
    int v = laut_jetzt;
    for (long i = 0; i < 2 * da; i++) o[i] = (int16_t)((o[i] * v) >> 7);
}

/* http://host[:port]/pfad -> verbundener Socket, Kopfzeilen schon gelesen; -1 bei Fehler.
   Folgt einer Weiterleitung auf eine andere http-Adresse. */
static int verbinden(const char *url, int tiefe)
{
    char host[256], pfad[1024] = "/", port[8] = "80";
    if (strncmp(url, "http://", 7) != 0 || tiefe > 3) return -1;
    const char *h = url + 7, *p = strchr(h, '/');
    size_t hl = p ? (size_t)(p - h) : strlen(h);
    if (hl >= sizeof host) return -1;
    memcpy(host, h, hl); host[hl] = 0;
    if (p) snprintf(pfad, sizeof pfad, "%s", p);
    char *dp = strchr(host, ':');
    if (dp) { *dp = 0; snprintf(port, sizeof port, "%s", dp + 1); }

    struct addrinfo hinw = {0}, *ai;
    hinw.ai_socktype = SOCK_STREAM;
    if (getaddrinfo(host, port, &hinw, &ai) != 0) return -1;
    int fd = socket(ai->ai_family, ai->ai_socktype, ai->ai_protocol);
    struct timeval tv = {15, 0};
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof tv);
    setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof tv);
    if (fd < 0 || connect(fd, ai->ai_addr, ai->ai_addrlen) != 0) {
        freeaddrinfo(ai); if (fd >= 0) close(fd); return -1;
    }
    freeaddrinfo(ai);
    char anfrage[1600];
    int n = snprintf(anfrage, sizeof anfrage,
                     "GET %s HTTP/1.0\r\nHost: %s\r\nUser-Agent: DaveBox-Radio (Dave OS)\r\nAccept: */*\r\n\r\n", pfad, host);
    if (send(fd, anfrage, n, 0) != n) { close(fd); return -1; }

    /* Kopf zeichenweise lesen (danach beginnen die MP3-Daten) */
    char kopf[4096]; int k = 0;
    while (k < (int)sizeof kopf - 1) {
        if (recv(fd, kopf + k, 1, 0) != 1) { close(fd); return -1; }
        k++;
        if (k >= 4 && !memcmp(kopf + k - 4, "\r\n\r\n", 4)) break;
    }
    kopf[k] = 0;
    int status = 0;
    sscanf(kopf, "%*s %d", &status);                 /* "HTTP/1.0 200" oder "ICY 200 OK" */
    if (status >= 300 && status < 400) {
        char *ort = strcasestr(kopf, "\nLocation:");
        close(fd);
        if (!ort) return -1;
        ort += 10; while (*ort == ' ') ort++;
        char neu[1024]; int i = 0;
        while (ort[i] && ort[i] != '\r' && ort[i] != '\n' && i < (int)sizeof neu - 1) { neu[i] = ort[i]; i++; }
        neu[i] = 0;
        return verbinden(neu, tiefe + 1);
    }
    if (status != 200) { close(fd); return -1; }
    return fd;
}

static int ton_rate;                        /* mit welcher Rate SDL gerade offen ist */
static int ton_oeffnen(int r)
{
    if (ton_rate == r) return 1;
    if (ton_rate) SDL_CloseAudio();
    SDL_AudioSpec w = {0};
    w.freq = r; w.format = AUDIO_S16SYS; w.channels = 2; w.samples = 2048; w.callback = ton_ausgabe;
    if (SDL_OpenAudio(&w, NULL) != 0) { fprintf(stderr, "Ton: %s\n", SDL_GetError()); ton_rate = 0; return 0; }
    ton_rate = r;
    return 1;
}

/* Geräusch abspielen: davemusik -w <datei.wav> <lautstärke 0-128> (für die Oberfläche, z. B. CD-Laufwerk) */
static Uint8 *wav_daten;
static Uint32 wav_len, wav_pos;
static int wav_laut;
static void wav_ausgabe(void *u, Uint8 *aus, int len)
{
    (void)u;
    memset(aus, 0, len);
    Uint32 n = wav_len - wav_pos < (Uint32)len ? wav_len - wav_pos : (Uint32)len;
    if (n) SDL_MixAudio(aus, wav_daten + wav_pos, n, wav_laut);
    wav_pos += n;
}
static int wav_spielen(const char *datei, int laut)
{
    if (SDL_Init(SDL_INIT_AUDIO) != 0) return 1;
    SDL_AudioSpec spec;
    if (!SDL_LoadWAV(datei, &spec, &wav_daten, &wav_len)) { fprintf(stderr, "WAV: %s\n", SDL_GetError()); return 1; }
    wav_laut = laut;
    spec.callback = wav_ausgabe;
    spec.samples = 1024;
    if (SDL_OpenAudio(&spec, NULL) != 0) { fprintf(stderr, "Ton: %s\n", SDL_GetError()); return 1; }
    SDL_PauseAudio(0);
    while (wav_pos < wav_len && !ende) SDL_Delay(20);
    SDL_Delay(150);
    SDL_CloseAudio();
    SDL_FreeWAV(wav_daten);
    SDL_Quit();
    return 0;
}

int main(int argc, char **argv)
{
    if (argc == 4 && !strcmp(argv[1], "-w")) { signal(SIGTERM, signal_ende); return wav_spielen(argv[2], atoi(argv[3])); }
    if (argc < 3) { fprintf(stderr, "Aufruf: davemusik <lautstärke 0-128> <url> [url ...]\n"); return 2; }
    int laut = atoi(argv[1]);
    int protokoll = getenv("DAVEMUSIK_PROTOKOLL") != NULL;
    signal(SIGTERM, signal_ende);
    signal(SIGINT, signal_ende);
    signal(SIGPIPE, SIG_IGN);
    if (SDL_Init(SDL_INIT_AUDIO) != 0) { fprintf(stderr, "SDL: %s\n", SDL_GetError()); return 1; }
    mp3 = malloc(MP3_RING);
    pcm = malloc(PCM_RING * 4);

    int nr = 0, fehler_folge = 0;
    while (!ende) {
        const char *url = argv[2 + nr % (argc - 2)];
        nr++;
        fd = verbinden(url, 0);
        if (fd < 0) {
            fprintf(stderr, "Sender geht nicht: %s\n", url);
            if (++fehler_folge % (argc - 2) == 0)
                for (int i = 0; i < 30 && !ende; i++) sleep(1);
            continue;
        }
        mp3_lese = mp3_schreib = pcm_lese = pcm_schreib = 0;
        netz_ende = strom_stop = dekoder_ende = rate = 0;
        luecken = 0;
        pthread_t tn, td;
        pthread_create(&tn, NULL, netz_faden, NULL);
        pthread_create(&td, NULL, dekoder_faden, NULL);

        /* Vorrat sammeln (höchstens 10 s) */
        int ok = 0;
        for (int i = 0; i < 100 && !ende; i++) {
            pthread_mutex_lock(&sperre);
            int r = rate, fertig = dekoder_ende;
            long vorrat = pcm_schreib - pcm_lese;
            pthread_mutex_unlock(&sperre);
            if (fertig) break;
            if (r && vorrat >= r * 3 / 2) { ok = 1; break; }
            SDL_Delay(100);
        }
        if (ok && ton_oeffnen(rate)) {
            fprintf(stderr, "Spiele %s (%d Hz)\n", url, rate);
            FILE *jetzt = fopen("/tmp/davemusik_jetzt", "w");   /* für den Lauftext der Oberfläche */
            if (jetzt) { fprintf(jetzt, "%s\n", url); fclose(jetzt); }
            fehler_folge = 0;
            laut_jetzt = 0;
            SDL_PauseAudio(0);
            for (int v = 0; v <= laut && !ende; v += 4) { laut_jetzt = v; SDL_Delay(60); }   /* einblenden */
            laut_jetzt = laut;
            for (int t = 0; !ende; t++) {
                SDL_Delay(200);
                pthread_mutex_lock(&sperre);
                int aus = dekoder_ende && pcm_schreib == pcm_lese;
                long vorrat = pcm_schreib - pcm_lese, roh = mp3_schreib - mp3_lese;
                pthread_mutex_unlock(&sperre);
                if (aus) break;
                if (protokoll && t % 10 == 0)
                    fprintf(stderr, "Vorrat: %ld ms Ton, %ld KB MP3, Lücken %ld\n", vorrat * 1000 / rate, roh / 1024, luecken);
            }
            if (ende) { for (int v = laut_jetzt; v > 0; v -= 6) { laut_jetzt = v; SDL_Delay(25); } }  /* ausblenden */
            laut_jetzt = 0;
            SDL_PauseAudio(1);
            unlink("/tmp/davemusik_jetzt");
        } else
            fprintf(stderr, "Format/Vorrat: %s\n", url);

        pthread_mutex_lock(&sperre);
        strom_stop = 1; pthread_cond_broadcast(&neu);
        pthread_mutex_unlock(&sperre);
        shutdown(fd, SHUT_RDWR);
        pthread_join(tn, NULL);
        pthread_join(td, NULL);
        close(fd); fd = -1;
        if (ok) nr--;                                        /* abgebrochen: denselben Sender noch einmal */
        if (!ende) SDL_Delay(2000);
    }
    if (ton_rate) SDL_CloseAudio();
    SDL_Quit();
    return 0;
}
