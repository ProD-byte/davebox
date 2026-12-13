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
#include <SDL/SDL_mixer.h>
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

#define VORN 65536

static volatile int ende;
static void signal_ende(int s) { (void)s; ende = 1; }

#define RING (512 * 1024)          /* Netzpuffer: bei 128-192 kbit/s gut 20 Sekunden */
#define VORPUFFER (64 * 1024)      /* so viel erst sammeln, bevor es losgeht (~3-4 s) */

typedef struct {
    int fd;
    unsigned char vorn[VORN];   /* die ersten Bytes (zum Zurückspulen) */
    long vorn_n;                /* wie viele davon belegt sind */
    long pos;                   /* Leseposition im Strom */
    /* Ringpuffer: ein eigener Faden liest das Netz, die Tonausgabe wartet nie auf das WLAN */
    unsigned char *ring;
    long lese, schreib;         /* fortlaufende Zähler */
    int netz_ende;
    pthread_t faden;
    pthread_mutex_t sperre;
    pthread_cond_t neu;
} Strom;

static void *netz_faden(void *x)
{
    Strom *s = x;
    unsigned char puf[8192];
    while (!ende) {
        pthread_mutex_lock(&s->sperre);
        while (!ende && s->schreib - s->lese > RING - (long)sizeof puf) {
            struct timespec t; clock_gettime(CLOCK_REALTIME, &t); t.tv_sec += 1;
            pthread_cond_timedwait(&s->neu, &s->sperre, &t);
        }
        pthread_mutex_unlock(&s->sperre);
        if (ende) break;
        long r = recv(s->fd, puf, sizeof puf, 0);
        pthread_mutex_lock(&s->sperre);
        if (r <= 0) { s->netz_ende = 1; pthread_cond_broadcast(&s->neu); pthread_mutex_unlock(&s->sperre); break; }
        for (long i = 0; i < r; i++) s->ring[(s->schreib + i) % RING] = puf[i];
        s->schreib += r;
        pthread_cond_broadcast(&s->neu);
        pthread_mutex_unlock(&s->sperre);
    }
    return NULL;
}

static long strom_lesen_roh(Strom *s, void *ziel, long n)
{
    unsigned char *z = ziel;
    pthread_mutex_lock(&s->sperre);
    while (!ende && !s->netz_ende && s->schreib == s->lese) {     /* leer: auf das Netz warten */
        struct timespec t; clock_gettime(CLOCK_REALTIME, &t); t.tv_sec += 1;
        pthread_cond_timedwait(&s->neu, &s->sperre, &t);
    }
    long da = s->schreib - s->lese;
    if (da > n) da = n;
    for (long i = 0; i < da; i++) z[i] = s->ring[(s->lese + i) % RING];
    s->lese += da;
    pthread_cond_broadcast(&s->neu);
    pthread_mutex_unlock(&s->sperre);
    return da;
}

static int rw_lesen(SDL_RWops *rw, void *ziel, int groesse, int anzahl)
{
    Strom *s = rw->hidden.unknown.data1;
    long n = (long)groesse * anzahl, fertig = 0;
    unsigned char *z = ziel;
    while (fertig < n && !ende) {
        if (s->pos < s->vorn_n) {                       /* aus dem Anfangspuffer */
            long k = s->vorn_n - s->pos;
            if (k > n - fertig) k = n - fertig;
            memcpy(z + fertig, s->vorn + s->pos, k);
            s->pos += k; fertig += k;
            continue;
        }
        long r = strom_lesen_roh(s, z + fertig, n - fertig);
        if (r <= 0) break;
        if (s->vorn_n < VORN && s->pos == s->vorn_n) {  /* noch im Anfang: merken */
            long k = r < VORN - s->vorn_n ? r : VORN - s->vorn_n;
            memcpy(s->vorn + s->vorn_n, z + fertig, k);
            s->vorn_n += k;
        }
        s->pos += r; fertig += r;
    }
    return groesse ? (int)(fertig / groesse) : 0;
}

static int rw_spulen(SDL_RWops *rw, int versatz, int woher)
{
    Strom *s = rw->hidden.unknown.data1;
    long ziel = woher == RW_SEEK_SET ? versatz : woher == RW_SEEK_CUR ? s->pos + versatz : -1;
    if (ziel < 0 || ziel > s->vorn_n || (ziel < s->pos && s->pos > s->vorn_n)) return -1;
    s->pos = ziel;
    return (int)ziel;
}

static int rw_schreiben(SDL_RWops *rw, const void *q, int g, int a) { (void)rw; (void)q; (void)g; (void)a; return -1; }
static int rw_schliessen(SDL_RWops *rw) { (void)rw; return 0; }   /* der Socket gehört main() */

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

/* Bis zum ersten MP3-Rahmenanfang vorlesen (sonst erkennt SDL_mixer das Format nicht) */
static int bis_rahmen(Strom *s)
{
    unsigned char a = 0, b;
    for (long i = 0; i < 200000 && !ende; i++) {
        if (recv(s->fd, &b, 1, 0) != 1) return 0;
        if (a == 0xFF && (b & 0xE0) == 0xE0) { s->vorn[0] = a; s->vorn[1] = b; s->vorn_n = 2; return 1; }
        a = b;
    }
    return 0;
}

int main(int argc, char **argv)
{
    if (argc < 3) { fprintf(stderr, "Aufruf: davemusik <lautstärke 0-128> <url> [url ...]\n"); return 2; }
    int laut = atoi(argv[1]);
    signal(SIGTERM, signal_ende);
    signal(SIGINT, signal_ende);
    signal(SIGPIPE, SIG_IGN);
    if (SDL_Init(SDL_INIT_AUDIO) != 0) { fprintf(stderr, "SDL: %s\n", SDL_GetError()); return 1; }
    if (Mix_OpenAudio(48000, AUDIO_S16SYS, 2, 4096)   /* wie der Tonchip (mi_ao), sonst läuft alles zu schnell */ != 0) { fprintf(stderr, "Mixer: %s\n", Mix_GetError()); return 1; }

    int nr = 0, fehler_folge = 0;
    static Strom s;
    while (!ende) {
        const char *url = argv[2 + nr % (argc - 2)];
        nr++;
        unsigned char *ring_alt = s.ring;
        memset(&s, 0, sizeof s);
        s.ring = ring_alt;
        s.fd = verbinden(url, 0);
        if (s.fd < 0 || !bis_rahmen(&s)) {
            fprintf(stderr, "Sender geht nicht: %s\n", url);
            if (s.fd >= 0) close(s.fd);
            if (++fehler_folge % (argc - 2) == 0)          /* alle durch: etwas warten */
                for (int i = 0; i < 30 && !ende; i++) sleep(1);
            continue;
        }
        /* Netz-Faden starten und erst etwas Vorrat sammeln */
        if (!s.ring) s.ring = malloc(RING);
        pthread_mutex_init(&s.sperre, NULL);
        pthread_cond_init(&s.neu, NULL);
        pthread_create(&s.faden, NULL, netz_faden, &s);
        for (int i = 0; i < 100 && !ende; i++) {             /* höchstens 10 s */
            pthread_mutex_lock(&s.sperre);
            int genug = s.schreib >= VORPUFFER || s.netz_ende;
            pthread_mutex_unlock(&s.sperre);
            if (genug) break;
            SDL_Delay(100);
        }
        SDL_RWops *rw = SDL_AllocRW();
        rw->read = rw_lesen; rw->seek = rw_spulen; rw->write = rw_schreiben; rw->close = rw_schliessen;
        rw->hidden.unknown.data1 = &s;
        Mix_Music *m = Mix_LoadMUS_RW(rw);
        if (!m) {
            fprintf(stderr, "Format: %s (%s)\n", Mix_GetError(), url);
            shutdown(s.fd, SHUT_RDWR); pthread_join(s.faden, NULL);
            close(s.fd); SDL_FreeRW(rw);
            continue;
        }
        fprintf(stderr, "Spiele %s\n", url);
        FILE *jetzt = fopen("/tmp/davemusik_jetzt", "w");   /* für den Lauftext der Oberfläche */
        if (jetzt) { fprintf(jetzt, "%s\n", url); fclose(jetzt); }
        fehler_folge = 0;
        Mix_VolumeMusic(0);
        Mix_PlayMusic(m, 1);
        for (int v = 0; v <= laut && !ende; v += 4) { Mix_VolumeMusic(v); SDL_Delay(60); }  /* einblenden */
        Mix_VolumeMusic(laut);
        for (int t = 0; !ende && Mix_PlayingMusic(); t++) {
            SDL_Delay(200);
            if (getenv("DAVEMUSIK_PROTOKOLL") && t % 10 == 0) {
                pthread_mutex_lock(&s.sperre);
                fprintf(stderr, "Puffer %ld KB, gelesen %ld KB, empfangen %ld KB\n",
                        (s.schreib - s.lese) / 1024, s.lese / 1024, s.schreib / 1024);
                pthread_mutex_unlock(&s.sperre);
            }
        }
        if (ende) { Mix_FadeOutMusic(700); SDL_Delay(750); }
        Mix_HaltMusic();
        unlink("/tmp/davemusik_jetzt");
        Mix_FreeMusic(m);
        shutdown(s.fd, SHUT_RDWR);
        pthread_mutex_lock(&s.sperre); pthread_cond_broadcast(&s.neu); s.lese = s.schreib; pthread_mutex_unlock(&s.sperre);
        pthread_join(s.faden, NULL);
        close(s.fd);
        SDL_FreeRW(rw);
        nr--;                                               /* abgebrochen: denselben Sender noch einmal */
        if (!ende) SDL_Delay(2000);
    }
    Mix_CloseAudio();
    SDL_Quit();
    return 0;
}
