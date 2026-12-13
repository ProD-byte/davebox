/* davepure: kleines Startprogramm für den DOSBox-Pure-Kern auf dem Miyoo Mini Plus (Dave OS).
 * Teil der Dave Box (GPL-3.0). DOSBox Pure: GPL-2.0-or-later, https://codeberg.org/schelling/dosbox-pure
 *
 * Aufruf: davepure <kern.so> <spiel.conf>
 * Umgebung: DAVEOS_MAUS=1  -> Steuerkreuz = Maus, A/B = Maustasten (Select + L schaltet um)
 *           DAVEPURE_PROTOKOLL=1 -> Leistungsanzeige von Pure ins Protokoll
 *
 * Bild: 180° gedreht (Bildschirm steckt verkehrt im Gerät), nur geänderte Zeilen, jedes 2. Bild.
 * Ton:  Ringpuffer; der Füllstand taktet die Emulation (kein Vorlauf, kein Stocken).
 * Tasten: die Miyoo-Knöpfe kommen als SDL-Tasten an und gehen 1:1 als Tastatur an DOS
 *         (wie bei DOSBox 0.74 in Dave OS). Select + Start beendet.
 */
#define _GNU_SOURCE
#include <SDL/SDL.h>
#include <dlfcn.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/time.h>
#include <time.h>
#include "libretro.h"

#define B 640
#define H 480

static SDL_Surface *schirm;
static int laeuft = 1, protokoll;
static enum retro_pixel_format pixfmt = RETRO_PIXEL_FORMAT_0RGB1555;
static struct retro_system_av_info av;
static retro_keyboard_event_t tasten_cb;
static const char *verzeichnis = "/mnt/SDCARD/DaveOS/daten/pure";

/* ---------- Kern-Funktionen ---------- */
static void (*k_init)(void), (*k_deinit)(void), (*k_run)(void), (*k_unload)(void);
static void (*k_set_env)(retro_environment_t), (*k_set_video)(retro_video_refresh_t),
            (*k_set_audio)(retro_audio_sample_t), (*k_set_audio_batch)(retro_audio_sample_batch_t),
            (*k_set_poll)(retro_input_poll_t), (*k_set_state)(retro_input_state_t);
static bool (*k_load)(const struct retro_game_info *);
static void (*k_av)(struct retro_system_av_info *);

/* ---------- Einstellungen für den Kern ---------- */
static const char *OPTIONEN[][2] = {
    {"dosbox_pure_cycles", "max"},
    {"dosbox_pure_cycle_limit", "100%"},
    {"dosbox_pure_cpu_core", "dynamic"},
    {"dosbox_pure_force60fps", "false"},
    {"dosbox_pure_audiorate", "48000"},
    {"dosbox_pure_auto_mapping", "false"},
    {"dosbox_pure_on_screen_keyboard", "false"},
    {"dosbox_pure_menu_time", "-1"},
    {"dosbox_pure_mouse_input", "true"},
    {"dosbox_pure_aspect_correction", "false"},
    {"dosbox_pure_savestate", "disabled"},
    {"dosbox_pure_perfstats", "none"},
    {"dosbox_pure_conf", "outside"},
};

/* Eigene Werte aus daten/pure_optionen.txt (Zeilen "schluessel=wert") gehen vor */
static char extra[32][2][64];
static int extra_n;
static void optionen_lesen(void)
{
    char pfad[300], z[160];
    snprintf(pfad, sizeof pfad, "%s/../pure_optionen.txt", verzeichnis);
    FILE *f = fopen(pfad, "r");
    if (!f) return;
    while (extra_n < 32 && fgets(z, sizeof z, f)) {
        z[strcspn(z, "\r\n")] = 0;
        char *g = strchr(z, '=');
        if (!g || z[0] == '#') continue;
        *g = 0;
        snprintf(extra[extra_n][0], 64, "%s", z);
        snprintf(extra[extra_n][1], 64, "%s", g + 1);
        extra_n++;
    }
    fclose(f);
}

static void log_aus(enum retro_log_level l, const char *fmt, ...)
{
    if (l < RETRO_LOG_WARN && !protokoll) return;
    va_list a; va_start(a, fmt); vfprintf(stderr, fmt, a); va_end(a);
}

static retro_time_t zeit_us(void) { struct timeval t; gettimeofday(&t, NULL); return t.tv_sec * 1000000LL + t.tv_usec; }
static retro_perf_tick_t perf_zaehler(void) { return (retro_perf_tick_t)zeit_us(); }
static uint64_t cpu_merkmale(void) { return 0; }
static void perf_leer(struct retro_perf_counter *c) { (void)c; }

static bool umgebung(unsigned cmd, void *daten)
{
    switch (cmd) {
    case RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY:
    case RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY:
    case RETRO_ENVIRONMENT_GET_CORE_ASSETS_DIRECTORY:
        *(const char **)daten = verzeichnis; return true;
    case RETRO_ENVIRONMENT_SET_PIXEL_FORMAT: {
        enum retro_pixel_format f = *(enum retro_pixel_format *)daten;
        if (f == RETRO_PIXEL_FORMAT_XRGB8888 || f == RETRO_PIXEL_FORMAT_RGB565) { pixfmt = f; return true; }
        return false;
    }
    case RETRO_ENVIRONMENT_GET_VARIABLE: {
        struct retro_variable *v = daten;
        if (protokoll && !strcmp(v->key, "dosbox_pure_perfstats")) { v->value = "detailed"; return true; }
        for (int i = 0; i < extra_n; i++)
            if (!strcmp(v->key, extra[i][0])) { v->value = extra[i][1]; return true; }
        for (size_t i = 0; i < sizeof OPTIONEN / sizeof *OPTIONEN; i++)
            if (!strcmp(v->key, OPTIONEN[i][0])) { v->value = OPTIONEN[i][1]; return true; }
        v->value = NULL; return false;
    }
    case RETRO_ENVIRONMENT_GET_VARIABLE_UPDATE: *(bool *)daten = false; return true;
    case RETRO_ENVIRONMENT_SET_VARIABLES:
    case RETRO_ENVIRONMENT_SET_CORE_OPTIONS:
    case RETRO_ENVIRONMENT_SET_CORE_OPTIONS_V2:
    case RETRO_ENVIRONMENT_SET_CORE_OPTIONS_DISPLAY:
    case RETRO_ENVIRONMENT_SET_CORE_OPTIONS_UPDATE_DISPLAY_CALLBACK:
    case RETRO_ENVIRONMENT_SET_SUPPORT_NO_GAME:
    case RETRO_ENVIRONMENT_SET_SUPPORT_ACHIEVEMENTS:
    case RETRO_ENVIRONMENT_SET_MEMORY_MAPS:
    case RETRO_ENVIRONMENT_SET_DISK_CONTROL_INTERFACE:
    case RETRO_ENVIRONMENT_SET_DISK_CONTROL_EXT_INTERFACE:
    case RETRO_ENVIRONMENT_SET_INPUT_DESCRIPTORS:
    case RETRO_ENVIRONMENT_SET_CONTROLLER_INFO:
        return true;
    case RETRO_ENVIRONMENT_GET_CORE_OPTIONS_VERSION: *(unsigned *)daten = 0; return true;
    case RETRO_ENVIRONMENT_GET_LOG_INTERFACE:
        ((struct retro_log_callback *)daten)->log = log_aus; return true;
    case RETRO_ENVIRONMENT_GET_PERF_INTERFACE: {
        struct retro_perf_callback *p = daten;
        p->get_time_usec = zeit_us; p->get_cpu_features = cpu_merkmale; p->get_perf_counter = perf_zaehler;
        p->perf_register = perf_leer; p->perf_start = perf_leer; p->perf_stop = perf_leer; p->perf_log = NULL;
        return true;
    }
    case RETRO_ENVIRONMENT_SET_KEYBOARD_CALLBACK:
        tasten_cb = ((struct retro_keyboard_callback *)daten)->callback; return true;
    case RETRO_ENVIRONMENT_SET_GEOMETRY:
        av.geometry = *(struct retro_game_geometry *)daten; return true;
    case RETRO_ENVIRONMENT_SET_SYSTEM_AV_INFO:
        av = *(struct retro_system_av_info *)daten; return true;
    case RETRO_ENVIRONMENT_SET_MESSAGE_EXT:
    case RETRO_ENVIRONMENT_SET_MESSAGE: {
        const char *m = cmd == RETRO_ENVIRONMENT_SET_MESSAGE ? ((struct retro_message *)daten)->msg
                                                              : ((struct retro_message_ext *)daten)->msg;
        if (protokoll && m) fprintf(stderr, "Pure: %s\n", m);
        return true;
    }
    case RETRO_ENVIRONMENT_GET_THROTTLE_STATE: {
        struct retro_throttle_state *t = daten;
        t->mode = RETRO_THROTTLE_NONE; t->rate = av.timing.fps; return true;
    }
    case RETRO_ENVIRONMENT_GET_FASTFORWARDING: *(bool *)daten = false; return true;
    case RETRO_ENVIRONMENT_SHUTDOWN: laeuft = 0; return true;
    default: return false;
    }
}

/* ---------- Bild ---------- */
static uint32_t alt[H][B];          /* was zuletzt auf dem Schirm steht (aufrecht) */
static int bildnr, letzte_w, letzte_h;

static void bild(const void *daten, unsigned w, unsigned h, size_t pitch)
{
    if (!daten || ++bildnr % 2) return;                     /* jedes zweite Bild zeigen */
    int fx = w <= 320 ? 2 : 1, fy = h <= 240 ? 2 : 1;
    int zw = w * fx, zh = h * fy;
    if (zw > B) zw = B;
    if (zh > H) zh = H;
    int ox = (B - zw) / 2, oy = (H - zh) / 2;
    SDL_LockSurface(schirm);
    if ((int)w != letzte_w || (int)h != letzte_h) {         /* neue Auflösung: alles schwarz */
        memset(alt, 0, sizeof alt);
        for (int y = 0; y < H; y++) memset((uint8_t *)schirm->pixels + y * schirm->pitch, 0, B * 4);
        letzte_w = w; letzte_h = h;
        memset(alt, 0xff, sizeof alt);                      /* erzwingt volles Neuzeichnen */
    }
    uint32_t zeile[B];
    int oben = H, unten = -1;
    for (int y = 0; y < zh; y++) {
        const uint8_t *q = (const uint8_t *)daten + (y / fy) * pitch;
        if (pixfmt == RETRO_PIXEL_FORMAT_XRGB8888) {
            const uint32_t *p = (const uint32_t *)q;
            if (fx == 1) memcpy(zeile, p, zw * 4);
            else for (int x = 0; x < zw; x++) zeile[x] = p[x >> 1];
        } else {
            const uint16_t *p = (const uint16_t *)q;
            for (int x = 0; x < zw; x++) {
                uint16_t c = p[x / fx];
                zeile[x] = ((c & 0xf800) << 8) | ((c & 0x07e0) << 5) | ((c & 0x001f) << 3);
            }
        }
        int sy = oy + y;
        if (!memcmp(alt[sy] + ox, zeile, zw * 4)) continue;     /* Zeile unverändert */
        memcpy(alt[sy] + ox, zeile, zw * 4);
        uint32_t *z = (uint32_t *)((uint8_t *)schirm->pixels + (H - 1 - sy) * schirm->pitch) + (B - 1 - ox);
        for (int x = 0; x < zw; x++) *z-- = zeile[x];
        if (sy < oben) oben = sy;
        if (sy > unten) unten = sy;
    }
    SDL_UnlockSurface(schirm);
    if (unten >= oben) SDL_UpdateRect(schirm, 0, H - 1 - unten, B, unten - oben + 1);
}

/* ---------- Ton ---------- */
#define RING 32768                    /* Stereo-Rahmen (~0,7 s bei 48 kHz) */
static int16_t ring[RING * 2];
static volatile long r_lese, r_schreib;

static void ton_ausgabe(void *u, Uint8 *aus, int len)
{
    (void)u;
    int16_t *o = (int16_t *)aus;
    long n = len / 4, da = r_schreib - r_lese;
    if (da > n) da = n;
    for (long i = 0; i < da; i++) {
        long k = ((r_lese + i) % RING) * 2;
        o[2 * i] = ring[k]; o[2 * i + 1] = ring[k + 1];
    }
    r_lese += da;
    if (da < n) memset(o + 2 * da, 0, (n - da) * 4);
}

static size_t ton_stapel(const int16_t *d, size_t rahmen)
{
    for (size_t i = 0; i < rahmen; i++) {
        if (r_schreib - r_lese >= RING) break;               /* voll: Rest verwerfen */
        long k = (r_schreib % RING) * 2;
        ring[k] = d[2 * i]; ring[k + 1] = d[2 * i + 1];
        r_schreib++;
    }
    return rahmen;
}
static void ton_einzeln(int16_t l, int16_t r) { int16_t s[2] = {l, r}; ton_stapel(s, 1); }

/* ---------- Eingabe ---------- */
static uint8_t taste[RETROK_LAST];
static int maus_modus, maus_dx, maus_dy, maus_l, maus_r;
static int hoch, runter, links, rechts;
static float rest_x, rest_y;
static Uint32 maus_seit, maus_zuletzt;

static void eingabe_abfragen(void)
{
    SDL_Event e;
    while (SDL_PollEvent(&e)) {
        if (e.type == SDL_QUIT) { laeuft = 0; continue; }
        if (e.type != SDL_KEYDOWN && e.type != SDL_KEYUP) continue;
        int unten = e.type == SDL_KEYDOWN;
        SDLKey k = e.key.keysym.sym;
        if ((int)k >= (int)RETROK_LAST) continue;
        /* Select (rechte Strg) + Start (Enter) = beenden, Select + L = Maus/Pfeile umschalten */
        if (unten && k == SDLK_RETURN && taste[SDLK_RCTRL]) { laeuft = 0; continue; }
        if (unten && k == SDLK_e && taste[SDLK_RCTRL]) {
            maus_modus = !maus_modus; hoch = runter = links = rechts = 0; continue;
        }
        if (maus_modus) {
            int *p = k == SDLK_UP ? &hoch : k == SDLK_DOWN ? &runter : k == SDLK_LEFT ? &links :
                     k == SDLK_RIGHT ? &rechts : k == SDLK_SPACE ? &maus_l : k == SDLK_LCTRL ? &maus_r : NULL;
            if (p) { *p = unten; continue; }
        }
        if (taste[k] == unten) continue;
        taste[k] = unten;
        if (tasten_cb) tasten_cb(unten, k, 0, (uint16_t)SDL_GetModState());
    }
    /* Maus: erst langsam (fein zielen), nach einer Sekunde schnell */
    Uint32 jetzt = SDL_GetTicks();
    Uint32 dt = maus_zuletzt ? jetzt - maus_zuletzt : 0;
    maus_zuletzt = jetzt;
    int dx = rechts - links, dy = runter - hoch;
    if (!maus_modus || (!dx && !dy)) { maus_seit = 0; rest_x = rest_y = 0; return; }
    if (!maus_seit) maus_seit = jetzt;
    if (dt > 50) dt = 50;
    float t = (jetzt - maus_seit) / 1000.0f; if (t > 1) t = 1;
    float tempo = 90 + 390 * t * t;
    rest_x += dx * tempo * dt / 1000.0f; rest_y += dy * tempo * dt / 1000.0f;
    int mx = (int)rest_x, my = (int)rest_y;
    rest_x -= mx; rest_y -= my;
    maus_dx += mx; maus_dy += my;
}

static void abfragen(void) { eingabe_abfragen(); }

static int16_t zustand(unsigned port, unsigned geraet, unsigned index, unsigned id)
{
    (void)index;
    if (port != 0) return 0;
    switch (geraet & RETRO_DEVICE_MASK) {
    case RETRO_DEVICE_KEYBOARD: return id < RETROK_LAST ? taste[id] : 0;
    case RETRO_DEVICE_MOUSE:
        if (id == RETRO_DEVICE_ID_MOUSE_X) { int v = maus_dx; maus_dx = 0; return v; }
        if (id == RETRO_DEVICE_ID_MOUSE_Y) { int v = maus_dy; maus_dy = 0; return v; }
        if (id == RETRO_DEVICE_ID_MOUSE_LEFT) return maus_l;
        if (id == RETRO_DEVICE_ID_MOUSE_RIGHT) return maus_r;
        return 0;
    default: return 0;
    }
}

/* ---------- Hauptprogramm ---------- */
#define LADE(f, n) do { *(void **)&f = dlsym(kern, n); if (!f) { fprintf(stderr, "Kern: %s fehlt\n", n); return 1; } } while (0)

int main(int argc, char **argv)
{
    if (argc < 3) { fprintf(stderr, "Aufruf: davepure <kern.so> <spiel.conf>\n"); return 2; }
    protokoll = getenv("DAVEPURE_PROTOKOLL") != NULL;
    maus_modus = getenv("DAVEOS_MAUS") && getenv("DAVEOS_MAUS")[0] == '1';
    if (getenv("DAVEPURE_DATEN")) verzeichnis = getenv("DAVEPURE_DATEN");
    optionen_lesen();

    void *kern = dlopen(argv[1], RTLD_NOW);
    if (!kern) { fprintf(stderr, "Kern: %s\n", dlerror()); return 1; }
    LADE(k_init, "retro_init"); LADE(k_deinit, "retro_deinit"); LADE(k_run, "retro_run");
    LADE(k_unload, "retro_unload_game"); LADE(k_load, "retro_load_game"); LADE(k_av, "retro_get_system_av_info");
    LADE(k_set_env, "retro_set_environment"); LADE(k_set_video, "retro_set_video_refresh");
    LADE(k_set_audio, "retro_set_audio_sample"); LADE(k_set_audio_batch, "retro_set_audio_sample_batch");
    LADE(k_set_poll, "retro_set_input_poll"); LADE(k_set_state, "retro_set_input_state");

    if (SDL_Init(SDL_INIT_VIDEO | SDL_INIT_AUDIO) != 0) { fprintf(stderr, "SDL: %s\n", SDL_GetError()); return 1; }
    SDL_ShowCursor(0);
    schirm = SDL_SetVideoMode(B, H, 32, SDL_SWSURFACE);
    if (!schirm) { fprintf(stderr, "Bild: %s\n", SDL_GetError()); return 1; }
    SDL_FillRect(schirm, NULL, 0); SDL_Flip(schirm);

    k_set_env(umgebung);
    k_init();
    k_set_video(bild); k_set_audio(ton_einzeln); k_set_audio_batch(ton_stapel);
    k_set_poll(abfragen); k_set_state(zustand);

    struct retro_game_info spiel = {argv[2], NULL, 0, NULL};
    if (!k_load(&spiel)) { fprintf(stderr, "Spiel ließ sich nicht laden: %s\n", argv[2]); return 1; }
    k_av(&av);
    int rate = av.timing.sample_rate > 0 ? (int)(av.timing.sample_rate + 0.5) : 48000;
    fprintf(stderr, "davepure: %ux%u, %.2f Bilder/s, Ton %d Hz\n", av.geometry.base_width, av.geometry.base_height,
            av.timing.fps, rate);

    SDL_AudioSpec w = {0};
    w.freq = rate; w.format = AUDIO_S16SYS; w.channels = 2; w.samples = 1024; w.callback = ton_ausgabe;
    if (SDL_OpenAudio(&w, NULL) != 0) fprintf(stderr, "Ton: %s\n", SDL_GetError());

    /* Takt: so viele Bilder rechnen, dass ~80 ms Ton im Vorrat sind. Ohne Ton: nach der Uhr. */
    long ziel = rate * 80 / 1000;
    int ton_an = 0;
    Uint32 naechstes = SDL_GetTicks();
    while (laeuft) {
        k_run();
        if (!ton_an && r_schreib - r_lese >= ziel) { SDL_PauseAudio(0); ton_an = 1; }
        if (ton_an) {
            while (laeuft && r_schreib - r_lese > ziel) SDL_Delay(1);
        } else {
            double fps = av.timing.fps > 1 ? av.timing.fps : 60;
            naechstes += (Uint32)(1000.0 / fps);
            Sint32 warten = (Sint32)(naechstes - SDL_GetTicks());
            if (warten > 0) SDL_Delay(warten); else if (warten < -200) naechstes = SDL_GetTicks();
        }
    }
    SDL_PauseAudio(1);
    k_unload();
    k_deinit();
    SDL_CloseAudio();
    SDL_Quit();
    return 0;
}
