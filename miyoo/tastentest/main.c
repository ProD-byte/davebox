/*
 * Dave OS – Tastentest für den Miyoo Mini Plus
 * Zeigt jede gedrückte Taste (SDL-Taste und rohen Linux-Eingabecode) an
 * und schreibt sie zusätzlich in tasten.log neben das Programm.
 * Beenden: Select + Start gleichzeitig.
 *
 * Teil der Dave Box, GPL-3.0.
 */
#include <SDL/SDL.h>
#include <SDL/SDL_ttf.h>
#include <fcntl.h>
#include <linux/input.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <dirent.h>

#define BREITE 640
#define HOEHE 480
#define ZEILEN 14

static char zeilen[ZEILEN][96];
static int anzahl = 0;
static FILE *logdatei;

static void merke(const char *text)
{
    if (anzahl < ZEILEN) {
        strncpy(zeilen[anzahl++], text, 95);
    } else {
        memmove(zeilen[0], zeilen[1], sizeof(zeilen[0]) * (ZEILEN - 1));
        strncpy(zeilen[ZEILEN - 1], text, 95);
    }
    if (logdatei) {
        fprintf(logdatei, "%u %s\n", SDL_GetTicks(), text);
        fflush(logdatei);
    }
}

static void schreibe(SDL_Surface *ziel, TTF_Font *f, const char *text, int x, int y, SDL_Color farbe)
{
    SDL_Surface *s = TTF_RenderUTF8_Blended(f, text, farbe);
    if (!s) return;
    SDL_Rect r = {x, y, 0, 0};
    SDL_BlitSurface(s, NULL, ziel, &r);
    SDL_FreeSurface(s);
}

/* Alle /dev/input/event* öffnen (nicht blockierend), um Tasten zu sehen, die SDL nicht meldet */
static int roh[8];
static int roh_anzahl = 0;

static void roh_oeffnen(void)
{
    char pfad[64];
    for (int i = 0; i < 8; i++) {
        snprintf(pfad, sizeof pfad, "/dev/input/event%d", i);
        int fd = open(pfad, O_RDONLY | O_NONBLOCK);
        if (fd >= 0) {
            char name[64] = "?";
            ioctl(fd, EVIOCGNAME(sizeof name), name);
            char t[96];
            snprintf(t, sizeof t, "Eingabe event%d: %s", i, name);
            merke(t);
            roh[roh_anzahl++] = fd;
        }
    }
}

static void roh_lesen(void)
{
    struct input_event ev;
    for (int i = 0; i < roh_anzahl; i++) {
        while (read(roh[i], &ev, sizeof ev) == sizeof ev) {
            if (ev.type != EV_KEY) continue;
            char t[96];
            snprintf(t, sizeof t, "roh: Code %d %s", ev.code,
                     ev.value == 1 ? "gedrueckt" : ev.value == 0 ? "los" : "halten");
            if (ev.value != 2) merke(t);
        }
    }
}

static void drehen180(SDL_Surface *von, SDL_Surface *nach)
{
    SDL_LockSurface(von);
    SDL_LockSurface(nach);
    for (int y = 0; y < HOEHE; y++) {
        Uint32 *q = (Uint32 *)((Uint8 *)von->pixels + y * von->pitch);
        Uint32 *z = (Uint32 *)((Uint8 *)nach->pixels + (HOEHE - 1 - y) * nach->pitch) + (BREITE - 1);
        for (int x = 0; x < BREITE; x++) *z-- = *q++;
    }
    SDL_UnlockSurface(nach);
    SDL_UnlockSurface(von);
}

int main(int argc, char **argv)
{
    char pfad[512];
    const char *ordner = argc > 1 ? argv[1] : ".";
    snprintf(pfad, sizeof pfad, "%s/tasten.log", ordner);
    logdatei = fopen(pfad, "w");

    if (SDL_Init(SDL_INIT_VIDEO) < 0) {
        if (logdatei) fprintf(logdatei, "SDL_Init: %s\n", SDL_GetError());
        return 1;
    }
    SDL_ShowCursor(0);
    SDL_Surface *echt = SDL_SetVideoMode(BREITE, HOEHE, 32, SDL_SWSURFACE);
    if (!echt) {
        if (logdatei) fprintf(logdatei, "SetVideoMode: %s\n", SDL_GetError());
        return 1;
    }
    /* Der Bildschirm ist im Miyoo um 180 Grad gedreht eingebaut:
       wir zeichnen in einen Puffer und kopieren ihn gedreht. */
    SDL_Surface *schirm = SDL_CreateRGBSurface(SDL_SWSURFACE, BREITE, HOEHE, 32,
        echt->format->Rmask, echt->format->Gmask, echt->format->Bmask, 0);
    TTF_Init();
    snprintf(pfad, sizeof pfad, "%s/PermanentMarker.ttf", ordner);
    TTF_Font *titel = TTF_OpenFont(pfad, 34);
    snprintf(pfad, sizeof pfad, "%s/DejaVuSans.ttf", ordner);
    TTF_Font *text = TTF_OpenFont(pfad, 19);
    if (!titel || !text) {
        if (logdatei) fprintf(logdatei, "Schrift fehlt: %s\n", TTF_GetError());
        return 1;
    }

    roh_oeffnen();
    merke("Druecke Tasten. Beenden: Select + Start");

    Uint32 nacht = SDL_MapRGB(schirm->format, 0x0b, 0x16, 0x26);
    Uint32 petrol = SDL_MapRGB(schirm->format, 0x14, 0x50, 0x6a);
    SDL_Color orange = {0xff, 0x8a, 0x1f, 0}, grau = {0xf4, 0xf0, 0xe6, 0}, gelb = {0xff, 0xd2, 0x3f, 0};

    int select = 0, start = 0, laeuft = 1;
    while (laeuft) {
        SDL_Event e;
        while (SDL_PollEvent(&e)) {
            if (e.type == SDL_QUIT) laeuft = 0;
            if (e.type == SDL_KEYDOWN || e.type == SDL_KEYUP) {
                int unten = e.type == SDL_KEYDOWN;
                SDLKey k = e.key.keysym.sym;
                char t[96];
                snprintf(t, sizeof t, "SDL: %d (%s) %s", k, SDL_GetKeyName(k), unten ? "gedrueckt" : "los");
                merke(t);
                if (k == SDLK_RCTRL) select = unten;
                if (k == SDLK_RETURN) start = unten;
                if (select && start) laeuft = 0;
            }
        }
        roh_lesen();

        SDL_FillRect(schirm, NULL, nacht);
        SDL_Rect leiste = {0, 0, BREITE, 64};
        SDL_FillRect(schirm, &leiste, petrol);
        schreibe(schirm, titel, "Dave OS", 20, 4, orange);
        schreibe(schirm, text, "Tastentest", 220, 22, gelb);
        for (int i = 0; i < anzahl; i++)
            schreibe(schirm, text, zeilen[i], 20, 76 + i * 28, grau);
        drehen180(schirm, echt);
        SDL_Flip(echt);
        SDL_Delay(16);
    }

    if (logdatei) fclose(logdatei);
    TTF_Quit();
    SDL_Quit();
    return 0;
}
