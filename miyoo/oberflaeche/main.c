/*
 * Dave OS – Oberfläche der Dave Box für den Miyoo Mini Plus
 *
 * Zeichnet den Schreibtisch der Dave Box (Filter, Kacheln, Leiste, Info-Fenster,
 * Dave-Menü) für 640×480 und die eingebauten Tasten. Alle Daten kommen vom
 * unveränderten Dave-Box-Server (server.py) auf demselben Gerät.
 *
 * Teil der Dave Box, GPL-3.0.
 */
#define _GNU_SOURCE                 /* strcasestr */
#include "grafik.h"
#include "json.h"
#include "netz.h"
#include <pthread.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <dirent.h>
#include <ctype.h>
#include <strings.h>
#include <math.h>
#include <time.h>
#include <unistd.h>

/* --- Tasten (gemessen, siehe miyoo/TASTEN.md) ------------------------------ */
enum {
    T_KEINE, T_HOCH, T_RUNTER, T_LINKS, T_RECHTS, T_A, T_B, T_X, T_Y,
    T_L, T_R, T_L2, T_R2, T_SELECT, T_START, T_MENUE, T_POWER, T_LEISER, T_LAUTER
};

/* --- Sprache (Deutsch / Englisch, wie in den Einstellungen) ---------------- */
static int englisch;
static char mein_name[64];          /* aus der Ersteinrichtung */
static const char *const UEBERSETZT[][2] = {
    {"Weiterspielen", "Continue"},
    {"Alle", "All"},
    {"Spiel hinzufügen", "Add game"},
    {"ZIP · CD · Diskette", "ZIP · CD · Floppy"},
    {"NEU", "NEW"},
    {"Noch nichts gespielt.", "Nothing played yet."},
    {"Keine Spiele in dieser Gruppe.", "No games in this group."},
    {"▶ Spielen", "▶ Play"},
    {"Handbuch", "Manual"},
    {"Technik", "Tech"},
    {"Schließen", "Close"},
    {"Zu diesem Spiel habe ich noch keine Packungsrückseite gefunden.", "I haven't found the back of the box for this game yet."},
    {"Ich lese die Packungsrückseite …", "Reading the back of the box …"},
    {"Alle Spiele", "All games"},
    {"Spiele aus dem Internet", "Games from the internet"},
    {"Sehen & Hören", "See & hear"},
    {"Demoszene", "Demoscene"},
    {"KI-Assistent", "AI assistant"},
    {"DOS-Musik", "DOS music"},
    {"Mit Freunden", "With friends"},
    {"LAN-Party", "LAN party"},
    {"Nachrichten", "Messages"},
    {"Sprechfunk", "Walkie-talkie"},
    {"Freunde schauen zu", "Friends watching"},
    {"Einstellungen", "Settings"},
    {"Über", "About"},
    {"Ausschalten", "Shut down"},
    {"CD wird eingelegt …", "Inserting CD …"},
    {"CD ausgeworfen", "CD ejected"},
    {"Das Spiel ließ sich nicht starten.", "The game could not be started."},
    {"Das Spiel ist gleich wieder beendet worden.", "The game quit right away."},
    {"Ja", "Yes"},
    {"Nein", "No"},
    {"Die Dave Box jetzt ausschalten?", "Shut down the Dave Box now?"},
    {"„%s“ kommt in einem der nächsten Schritte.", "“%s” is coming in a later update."},
    {"Handbuch und Technik kommen in einem der nächsten Schritte.", "Manual and tech info are coming in a later update."},
    {"Spiele hinzufügen kommt in einem der nächsten Schritte.", "Adding games is coming in a later update."},
    {"startet …", "starting …"},
    {"Die Spieleliste lädt noch …", "Loading the game list …"},
    {"Dave Box %s · Dave OS für Miyoo Mini Plus", "Dave Box %s · Dave OS for Miyoo Mini Plus"},
    {"(Version unbekannt)", "(version unknown)"},
    {"Hallo, %s! · Dave Box %s · Dave OS für Miyoo Mini Plus", "Hi %s! · Dave Box %s · Dave OS for Miyoo Mini Plus"},
    {"Leerzeichen", "Space"},
    {"A tippen · B löschen · X groß/klein · Y Leerzeichen · Start fertig · Select abbrechen", "A type · B delete · X shift · Y space · Start done · Select cancel"},
    {"A wählen · B zurück", "A select · B back"},
    {"Schön, dass du da bist! Wähle zuerst deine Sprache.", "Nice to have you here! First choose your language."},
    {"Dein Name", "Your name"},
    {"Wie heißt du? So begrüßt dich die Dave Box – und so sehen dich deine Freunde im Netz.", "What's your name? The Dave Box greets you with it – and your friends see it on the network."},
    {"Bitte gib einen Namen ein – ein Spitzname reicht.", "Please enter a name – a nickname is fine."},
    {"Ich sehe nach, ob das WLAN verbunden ist …", "Checking the Wi-Fi connection …"},
    {"Du bist mit „%s“ verbunden.", "You are connected to “%s”."},
    {"Weiter", "Next"},
    {"So lassen", "Keep it"},
    {"Anderes WLAN wählen", "Choose another network"},
    {"Ich suche WLAN-Netze …", "Looking for Wi-Fi networks …"},
    {"gesichert", "secured"},
    {"offen", "open"},
    {"↻ Neu suchen", "↻ Search again"},
    {"Ohne WLAN weiter", "Continue without Wi-Fi"},
    {"Wähle dein WLAN:", "Choose your network:"},
    {"Ich finde gerade kein WLAN.", "I can't find any Wi-Fi right now."},
    {"Kennwort für „%s“:", "Password for “%s”:"},
    {"WLAN-Kennwort", "Wi-Fi password"},
    {"Ich verbinde mit „%s“ … das dauert bis zu 30 Sekunden.", "Connecting to “%s” … this takes up to 30 seconds."},
    {"Verbunden mit „%s“.", "Connected to “%s”."},
    {"Die Verbindung klappte nicht – stimmt das Kennwort?", "Connection failed – is the password right?"},
    {"Nochmal", "Try again"},
    {"Einrichtung · Schritt %d von 4", "Setup · step %d of 4"},
    {"Willkommen bei Dave OS!", "Welcome to Dave OS!"},
    {"Alles bereit, %s!\n\nSo bedienst du die Dave Box:\nSteuerkreuz – Spiel aussuchen · A – Packung ansehen · Start – sofort spielen\nL / R – Gruppe wechseln · L2 / R2 – blättern · Select – Dave-Menü\n\nIm Spiel: Select + Start beendet · Select + R Tastatur · Select + L Maus", "All set, %s!\n\nHow to use the Dave Box:\nD-pad – pick a game · A – look at the box · Start – play right away\nL / R – switch group · L2 / R2 – page · Select – Dave menu\n\nIn a game: Select + Start quits · Select + R keyboard · Select + L mouse"},
    {"Los geht’s!", "Let's go!"},
    {"Sprache", "Language"},
    {"Ersteinrichtung wiederholen", "Run setup again"},
};
static const char *T(const char *de)
{
    if (!englisch) return de;
    for (size_t i = 0; i < sizeof UEBERSETZT / sizeof *UEBERSETZT; i++)
        if (!strcmp(UEBERSETZT[i][0], de)) return UEBERSETZT[i][1];
    return de;
}

static int taste_von_sdl(SDLKey k)
{
    switch (k) {
    case SDLK_UP: return T_HOCH;
    case SDLK_DOWN: return T_RUNTER;
    case SDLK_LEFT: return T_LINKS;
    case SDLK_RIGHT: return T_RECHTS;
    case SDLK_SPACE: return T_A;
    case SDLK_LCTRL: return T_B;
    case SDLK_LSHIFT: return T_X;
    case SDLK_LALT: return T_Y;
    case SDLK_e: return T_L;
    case SDLK_t: return T_R;
    case SDLK_TAB: return T_L2;
    case SDLK_BACKSPACE: return T_R2;
    case SDLK_RCTRL: return T_SELECT;
    case SDLK_RETURN: return T_START;
    case SDLK_ESCAPE: return T_MENUE;
    case SDLK_POWER: return T_POWER;
    case SDLK_RSUPER: return T_LEISER;
    case SDLK_LSUPER: return T_LAUTER;
    default: return T_KEINE;
    }
}

static int taste_von_name(const char *n)
{
    static const char *namen[] = {"", "hoch", "runter", "links", "rechts", "a", "b", "x", "y",
                                  "l", "r", "l2", "r2", "select", "start", "menue", "power", "leiser", "lauter"};
    for (int i = 1; i < (int)(sizeof namen / sizeof *namen); i++)
        if (!strcmp(n, namen[i])) return i;
    return T_KEINE;
}

/* --- Schriften ----------------------------------------------------------- */
static TTF_Font *f_text, *f_klein, *f_fett, *f_fett_gross, *f_marker, *f_titel;

static TTF_Font *schrift(const char *ordner, const char *datei, int groesse)
{
    char p[512];
    snprintf(p, sizeof p, "%s/schriften/%s", ordner, datei);
    TTF_Font *f = TTF_OpenFont(p, groesse);
    if (!f) { fprintf(stderr, "Schrift fehlt: %s\n", p); exit(1); }
    return f;
}

/* --- Spiele -------------------------------------------------------------- */
typedef struct {
    char id[64], name[160], genre[48], icon[160];
    int neu, cd;               /* cd: spielt mit (eingebundener) CD */
    double zuletzt, spielzeit;
    int handbuecher, setup;
    SDL_Surface *kachel;       /* verkleinertes Cover für die Kachel */
    int laden;                 /* 0 = noch nicht, 1 = geladen/versucht */
} Spiel;

#define MAX_SPIELE 512
static Spiel spiele[MAX_SPIELE];
static int anzahl_spiele;
static pthread_mutex_t sperre = PTHREAD_MUTEX_INITIALIZER;

#define MAX_FILTER 24
static char filter[MAX_FILTER][48];
static int anzahl_filter, filter_wahl = 1;     /* 0 = Weiterspielen, 1 = Alle */

static int sichtbar[MAX_SPIELE + 1];           /* Index in spiele[], -1 = „Spiel hinzufügen“ */
static int anzahl_sichtbar;

#define SPALTEN 4
#define REIHEN 2
#define PRO_SEITE (SPALTEN * REIHEN)
#define KACHEL_W 150
#define KACHEL_H 168
#define COVER_W 104
#define COVER_H 120

static int wahl;                               /* markierte Kachel (Index in sichtbar[]) */

static int genre_vergleich(const void *a, const void *b)
{
    const char *x = a, *y = b;
    int dx = !strcmp(x, "Demoszene"), dy = !strcmp(y, "Demoszene");
    if (dx != dy) return dx - dy;                /* Demoszene ans Ende, wie in der großen Box */
    return strcmp(x, y);
}

static int zuletzt_vergleich(const void *a, const void *b)
{
    double x = spiele[*(const int *)a].zuletzt, y = spiele[*(const int *)b].zuletzt;
    return x < y ? 1 : x > y ? -1 : 0;
}

static void sichtbar_neu(void)
{
    anzahl_sichtbar = 0;
    if (filter_wahl == 1) sichtbar[anzahl_sichtbar++] = -1;
    for (int i = 0; i < anzahl_spiele; i++) {
        Spiel *s = &spiele[i];
        int ok = filter_wahl == 1 || (filter_wahl == 0 && s->zuletzt > 0) ||
                 (filter_wahl > 1 && !strcmp(s->genre, filter[filter_wahl]));
        if (ok) sichtbar[anzahl_sichtbar++] = i;
    }
    if (filter_wahl == 0) qsort(sichtbar, anzahl_sichtbar, sizeof *sichtbar, zuletzt_vergleich);
    if (wahl >= anzahl_sichtbar) wahl = anzahl_sichtbar ? anzahl_sichtbar - 1 : 0;
}

static void kopiere(char *ziel, size_t n, const char *q)
{
    snprintf(ziel, n, "%s", q ? q : "");
}

static int spiele_laden(void)
{
    char *t = netz_holen("/api/spiele", NULL, NULL, 15);
    JWert *liste = json_lesen(t);
    free(t);
    if (!liste || liste->typ != J_LISTE) { json_frei(liste); return 0; }
    pthread_mutex_lock(&sperre);
    for (int i = 0; i < anzahl_spiele; i++)
        if (spiele[i].kachel) SDL_FreeSurface(spiele[i].kachel);
    anzahl_spiele = 0;
    for (JWert *e = liste->kind; e && anzahl_spiele < MAX_SPIELE; e = e->naechstes) {
        Spiel *s = &spiele[anzahl_spiele++];
        memset(s, 0, sizeof *s);
        kopiere(s->id, sizeof s->id, json_text(e, "id", ""));
        kopiere(s->name, sizeof s->name, json_text(e, "name", s->id));
        kopiere(s->genre, sizeof s->genre, json_text(e, "genre", ""));
        kopiere(s->icon, sizeof s->icon, json_text(e, "icon", ""));
        s->neu = json_wahr(e, "neu");
        JWert *cds = json_feld(e, "cds");
        s->cd = cds && cds->typ == J_LISTE && cds->kind;
        s->zuletzt = json_zahl(e, "zuletzt", 0);
        s->spielzeit = json_zahl(e, "spielzeit", 0);
        s->handbuecher = json_anzahl(json_feld(e, "handbuecher"));
        s->setup = json_text(e, "setup", NULL) != NULL;
    }
    json_frei(liste);

    /* Filter: Weiterspielen, Alle, dann die Genres */
    anzahl_filter = 2;
    kopiere(filter[0], sizeof filter[0], T("Weiterspielen"));
    kopiere(filter[1], sizeof filter[1], T("Alle"));
    char genres[MAX_FILTER][48];
    int ng = 0;
    for (int i = 0; i < anzahl_spiele && ng < MAX_FILTER - 2; i++) {
        if (!spiele[i].genre[0]) continue;
        int da = 0;
        for (int g = 0; g < ng; g++) da |= !strcmp(genres[g], spiele[i].genre);
        if (!da) kopiere(genres[ng++], sizeof genres[0], spiele[i].genre);
    }
    qsort(genres, ng, sizeof genres[0], genre_vergleich);
    for (int g = 0; g < ng; g++) kopiere(filter[anzahl_filter++], sizeof filter[0], genres[g]);
    if (filter_wahl >= anzahl_filter) filter_wahl = 1;
    sichtbar_neu();
    pthread_mutex_unlock(&sperre);
    return 1;
}

/* Cover im Hintergrund laden: zuerst die gerade sichtbare Seite */
static volatile int neu_zeichnen = 1;
static volatile int laeuft = 1;

static SDL_Surface *bild_holen(const char *pfad, int w, int h)
{
    size_t n;
    int status;
    char *d = netz_holen(pfad, &n, &status, 20);
    SDL_Surface *b = NULL;
    if (d && status == 200) {
        SDL_Surface *gross = bild_aus_speicher(d, n);
        b = bild_einpassen(gross, w, h);
        if (gross) SDL_FreeSurface(gross);
    }
    free(d);
    return b;
}

static void *cover_lader(void *x)
{
    (void)x;
    while (laeuft) {
        int ziel = -1;
        pthread_mutex_lock(&sperre);
        int seite = wahl / PRO_SEITE;
        for (int runde = 0; runde < 2 && ziel < 0; runde++) {
            int von = runde == 0 ? seite * PRO_SEITE : 0, bis = runde == 0 ? von + PRO_SEITE : anzahl_sichtbar;
            for (int i = von; i < bis && i < anzahl_sichtbar && ziel < 0; i++) {
                int k = sichtbar[i];
                if (k >= 0 && !spiele[k].laden && spiele[k].icon[0]) ziel = k;
            }
        }
        if (ziel < 0)
            for (int k = 0; k < anzahl_spiele && ziel < 0; k++)
                if (!spiele[k].laden && spiele[k].icon[0]) ziel = k;
        char pfad[200] = "";
        if (ziel >= 0) {
            spiele[ziel].laden = 1;
            kopiere(pfad, sizeof pfad, spiele[ziel].icon);
        }
        pthread_mutex_unlock(&sperre);
        if (ziel < 0) { usleep(200000); continue; }
        SDL_Surface *b = bild_holen(pfad, COVER_W, COVER_H);
        pthread_mutex_lock(&sperre);
        if (ziel < anzahl_spiele && !strcmp(spiele[ziel].icon, pfad)) spiele[ziel].kachel = b;
        else if (b) SDL_FreeSurface(b);
        pthread_mutex_unlock(&sperre);
        neu_zeichnen = 1;
    }
    return NULL;
}

/* --- Zustand vom Server (WLAN, Version, laufendes Spiel) ------------------ */
static int wlan_da, wlan_signal;
static char version[32] = "";

/* Absturz-Bericht des Servers (ein Spiel hat gleich nach dem Start aufgehört): wird nur einmal
   geliefert – wer auch immer gerade den Status holt, legt ihn hier ab (funktionen.c zeigt ihn). */
typedef struct {
    int da;
    char id[64], name[160], grund[400], rat[400], loesung[32], schirm[2200];
} Absturz;
static Absturz absturz;
static pthread_mutex_t absturz_sperre = PTHREAD_MUTEX_INITIALIZER;
static double frei_bytes;

static void status_holen(int *spiel_laeuft)
{
    char *t = netz_holen("/api/status", NULL, NULL, 5);
    JWert *s = json_lesen(t);
    free(t);
    if (!s) return;
    frei_bytes = json_zahl(s, "frei", 0);
    JWert *ab = json_feld(s, "absturz");
    if (ab && ab->typ == J_OBJEKT) {
        pthread_mutex_lock(&absturz_sperre);
        absturz.da = 1;
        kopiere(absturz.id, sizeof absturz.id, json_text(ab, "id", ""));
        kopiere(absturz.name, sizeof absturz.name, json_text(ab, "name", ""));
        kopiere(absturz.grund, sizeof absturz.grund, json_text(ab, "grund", ""));
        kopiere(absturz.rat, sizeof absturz.rat, json_text(ab, "rat", ""));
        kopiere(absturz.loesung, sizeof absturz.loesung, json_text(ab, "loesung", ""));
        absturz.schirm[0] = 0;
        JWert *z = json_feld(ab, "bildschirm");
        for (JWert *x = z ? z->kind : NULL; x; x = x->naechstes)
            if (x->typ == J_TEXT && strlen(absturz.schirm) + strlen(x->text) + 2 < sizeof absturz.schirm) {
                strcat(absturz.schirm, x->text);
                strcat(absturz.schirm, "\n");
            }
        pthread_mutex_unlock(&absturz_sperre);
    }
    JWert *w = json_feld(s, "wlan");
    wlan_da = w && json_wahr(w, "an");
    wlan_signal = w ? (int)json_zahl(w, "signal", 0) : 0;
    kopiere(version, sizeof version, json_text(s, "version", version));
    if (spiel_laeuft) {
        JWert *l = json_feld(s, "laeuft");
        *spiel_laeuft = l && l->typ != J_NULL;
    }
    json_frei(s);
}

/* --- Meldung unten ("Toast") --------------------------------------------- */
static char meldung[256];
static Uint32 meldung_bis;

static void melde(const char *t)
{
    kopiere(meldung, sizeof meldung, t);
    meldung_bis = SDL_GetTicks() + 3000;
    neu_zeichnen = 1;
}

/* --- Hintergrund (einmal vorberechnet) ------------------------------------ */
static SDL_Surface *hintergrund;

static void hintergrund_bauen(void)
{
    verlauf(0, 0, BREITE, HOEHE, F_TIEF, F_NACHT, 255);
    for (int x = 0; x < BREITE; x += 32) rechteck(x, 0, 1, HOEHE, F_PETROL, 40);
    for (int y = 0; y < HOEHE; y += 32) rechteck(0, y, BREITE, 1, F_PETROL, 40);
    srand(7);
    for (int i = 0; i < 70; i++) {
        int x = rand() % BREITE, y = rand() % HOEHE, a = 40 + rand() % 120;
        rechteck(x, y, 2, 2, F_WEISS, a);
    }
    hintergrund = SDL_ConvertSurface(leinwand, leinwand->format, SDL_SWSURFACE);
}

/* --- Zeichnen: Schreibtisch ---------------------------------------------- */
static void pille(int x, int y, int w, int h, const char *t, int aktiv)
{
    if (aktiv) {
        rund(x, y, w, h, h / 2, F_GELB, 255);
        text(f_fett, t, x + w / 2, y + (h - TTF_FontHeight(f_fett)) / 2, F_SCHWARZ, MITTE);
    } else {
        rund(x, y, w, h, h / 2, F_PETROL, 110);
        rund_rahmen(x, y, w, h, h / 2, 1, F_GRAU, 60);
        text(f_fett, t, x + w / 2, y + (h - TTF_FontHeight(f_fett)) / 2, F_GRAU_HELL, MITTE);
    }
}

static void filterleiste(void)
{
    int x = 12, y = 12, h = 30, abstand = 8;
    int breiten[MAX_FILTER], summe = 0, bis_wahl = 0;
    for (int i = 0; i < anzahl_filter; i++) {
        breiten[i] = text_breite(f_fett, filter[i]) + 26;
        if (i < filter_wahl) bis_wahl += breiten[i] + abstand;
        summe += breiten[i] + abstand;
    }
    int platz = BREITE - 12 - 110;
    int verschub = 0;
    if (summe > platz && bis_wahl + breiten[filter_wahl] > platz - 40)
        verschub = bis_wahl + breiten[filter_wahl] - (platz - 40);
    x -= verschub;
    for (int i = 0; i < anzahl_filter; i++) {
        if (x + breiten[i] > 0 && x < platz) pille(x, y, breiten[i], h, filter[i], i == filter_wahl);
        x += breiten[i] + abstand;
    }
    char n[32];
    snprintf(n, sizeof n, "%d %s", anzahl_spiele, anzahl_spiele == 1 ? "Spiel" : "Spiele");
    rechteck(platz, 0, BREITE - platz, 54, F_TIEF, 255);
    text(f_klein, n, BREITE - 12, y + 7, F_GRAU, RECHTS);
}

static void kachel(int x, int y, int index, int markiert)
{
    int k = sichtbar[index];
    char kurz[200];
    if (markiert) {
        rund(x, y, KACHEL_W, KACHEL_H, 12, F_GELB, 40);
        rund_rahmen(x, y, KACHEL_W, KACHEL_H, 12, 3, F_GELB, 255);
    }
    if (k < 0) {   /* „Spiel hinzufügen“ */
        int bx = x + (KACHEL_W - 84) / 2, by = y + 18;
        for (int i = 0; i < 84; i += 10) {             /* gestrichelter Rahmen */
            rechteck(bx + i, by, 6, 2, F_GELB, 255);
            rechteck(bx + i, by + 82, 6, 2, F_GELB, 255);
            rechteck(bx, by + i, 2, 6, F_GELB, 255);
            rechteck(bx + 82, by + i, 2, 6, F_GELB, 255);
        }
        rechteck(bx + 38, by + 22, 8, 40, F_GELB, 255);
        rechteck(bx + 22, by + 38, 40, 8, F_GELB, 255);
        text(f_fett, text_kuerzen(f_fett, T("Spiel hinzufügen"), KACHEL_W - 8, kurz, sizeof kurz),
             x + KACHEL_W / 2, y + 112, F_GELB, MITTE);
        text(f_klein, T("ZIP · CD · Diskette"), x + KACHEL_W / 2, y + 136, F_GRAU, MITTE);
        return;
    }
    Spiel *s = &spiele[k];
    SDL_Surface *c = s->kachel;
    int cy = y + 8;
    if (c) {
        rechteck(x + (KACHEL_W - c->w) / 2 + 3, cy + 3 + (COVER_H - c->h), c->w, c->h, F_SCHWARZ, 120);  /* Schatten */
        bild_zeichnen(c, x + (KACHEL_W - c->w) / 2, cy + (COVER_H - c->h), 255);
    } else {
        rund(x + (KACHEL_W - 86) / 2, cy + 6, 86, COVER_H - 6, 6, F_PETROL, 160);
        text(f_marker, "?", x + KACHEL_W / 2, cy + 36, F_GRAU, MITTE);
    }
    if (s->neu) {
        rund(x + KACHEL_W - 46, y + 6, 40, 18, 9, F_ROT, 255);
        text(f_klein, T("NEU"), x + KACHEL_W - 26, y + 7, F_WEISS, MITTE);
    }
    text(f_fett, text_kuerzen(f_fett, s->name, KACHEL_W - 8, kurz, sizeof kurz),
         x + KACHEL_W / 2, y + 132, markiert ? F_GELB : F_WEISS, MITTE);
    text(f_klein, s->genre, x + KACHEL_W / 2, y + 150, F_GRAU, MITTE);
}

static int lauf_zeichnen(void);

/* Akkustand und ob geladen wird (schreibt der Akku-Wächter batmon) */
static void akku_lesen(int *akku, int *laedt)
{
    *akku = -1; *laedt = 0;
    FILE *f = fopen("/tmp/percBat", "r");
    if (f) { if (fscanf(f, "%d", akku) != 1) *akku = -1; fclose(f); }
    f = fopen("/tmp/.axp_result", "r");             /* {"battery":58, "voltage":3968, "charging":3} */
    if (f) {
        char z[200] = "";
        if (fgets(z, sizeof z, f)) { char *c = strstr(z, "\"charging\":"); if (c) *laedt = atoi(c + 11) > 0; }
        fclose(f);
    }
}

static void leiste(void)
{
    int y = HOEHE - 40;
    verlauf(0, y, BREITE, 40, F_TIEF, F_NACHT, 255);
    rechteck(0, y, BREITE, 2, F_ORANGE, 255);
    /* Dave-Knopf */
    rund(8, y + 7, 92, 28, 14, F_GELB, 255);
    kreis(23, y + 21, 10, F_SCHWARZ, 255);
    text(f_fett, "D", 23, y + 21 - TTF_FontHeight(f_fett) / 2, F_GELB, MITTE);
    text(f_fett, "Dave", 64, y + 21 - TTF_FontHeight(f_fett) / 2, F_SCHWARZ, MITTE);
    text(f_klein, "Select", 108, y + 13, F_GRAU_DUNKEL, LINKS);

    lauf_zeichnen();

    /* Taskleiste rechts: WLAN, Akku, Uhr */
    int bx = BREITE - 150;
    rund(bx, y + 7, 142, 28, 14, F_NACHT, 200);
    rund_rahmen(bx, y + 7, 142, 28, 14, 1, F_PETROL, 255);
    for (int i = 0; i < 4; i++) {                 /* WLAN-Balken */
        int hb = 5 + i * 4, an = wlan_da && wlan_signal >= 20 + i * 20;
        rechteck(bx + 14 + i * 6, y + 29 - hb, 4, hb, an ? F_GRAU_HELL : F_GRAU_DUNKEL, an ? 255 : 120);
    }
    int akku, laedt;
    akku_lesen(&akku, &laedt);
    if (akku >= 0) {
        rund_rahmen(bx + 46, y + 14, 26, 14, 3, 1, laedt ? F_GELB : F_GRAU_HELL, 255);
        rechteck(bx + 72, y + 18, 2, 6, laedt ? F_GELB : F_GRAU_HELL, 255);
        int fw = 22 * (akku > 100 ? 100 : akku) / 100;
        rechteck(bx + 48, y + 16, fw, 10, laedt ? F_GELB : akku <= 15 ? F_ROT : F_GRAU_HELL, 255);
        if (laedt) {                                /* Blitz in der Mitte */
            static const char *blitz[] = {"...##", "..##.", ".##..", "#####", "..##.", ".##..", "##..."};
            for (int r = 0; r < 7; r++)
                for (int c = 0; c < 5; c++)
                    if (blitz[r][c] == '#') {
                        rechteck(bx + 55 + c * 2 - 1, y + 14 + r * 2 - 1 + 1, 4, 3, F_SCHWARZ, 255);
                    }
            for (int r = 0; r < 7; r++)
                for (int c = 0; c < 5; c++)
                    if (blitz[r][c] == '#') rechteck(bx + 55 + c * 2, y + 14 + r * 2 + 1, 2, 2, F_WEISS, 255);
        }
    }
    time_t jetzt = time(NULL);
    struct tm *lt = localtime(&jetzt);
    char uhr[8];
    strftime(uhr, sizeof uhr, "%H:%M", lt);
    text(f_fett, uhr, BREITE - 18, y + 21 - TTF_FontHeight(f_fett) / 2, F_WEISS, RECHTS);
}

static void schreibtisch(void)
{
    SDL_BlitSurface(hintergrund, NULL, leinwand, NULL);
    pthread_mutex_lock(&sperre);
    filterleiste();
    int seite = wahl / PRO_SEITE, seiten = (anzahl_sichtbar + PRO_SEITE - 1) / PRO_SEITE;
    int x0 = (BREITE - SPALTEN * KACHEL_W) / 2, y0 = 60;
    for (int i = 0; i < PRO_SEITE; i++) {
        int idx = seite * PRO_SEITE + i;
        if (idx >= anzahl_sichtbar) break;
        kachel(x0 + (i % SPALTEN) * KACHEL_W, y0 + (i / SPALTEN) * (KACHEL_H + 8), idx, idx == wahl);
    }
    if (anzahl_sichtbar == 0)
        text(f_text, filter_wahl == 0 ? T("Noch nichts gespielt.") : T("Keine Spiele in dieser Gruppe."),
             BREITE / 2, 200, F_GRAU, MITTE);
    if (seiten > 1) {
        int bx = BREITE / 2 - (seiten * 18) / 2;
        for (int s = 0; s < seiten; s++) kreis(bx + s * 18 + 9, 418, 4, s == seite ? F_GELB : F_GRAU_DUNKEL, 255);
        if (seite > 0) text(f_fett_gross, "◀", 4, 200, F_GELB, LINKS);
        if (seite < seiten - 1) text(f_fett_gross, "▶", BREITE - 4, 200, F_GELB, RECHTS);
    }
    pthread_mutex_unlock(&sperre);
    leiste();
}

/* --- Info-Fenster („Rückseite der Packung“) ------------------------------ */
typedef struct {
    int offen, knopf, ab, zeilen, sichtbar;
    char id[64], name[160];
    char *text;
    char fakten[512], gespielt[200];
    SDL_Surface *cover;
    volatile int fertig;
} Info;
static Info info;
static const char *info_knoepfe[] = {"▶ Spielen", "Handbuch", "Mehr …", "Schließen"};

static void liste_als_text(JWert *w, char *ziel, size_t n)
{
    ziel[0] = 0;
    if (!w) return;
    if (w->typ == J_TEXT) { kopiere(ziel, n, w->text); return; }
    if (w->typ != J_LISTE) return;
    for (JWert *k = w->kind; k; k = k->naechstes) {
        if (k->typ != J_TEXT) continue;
        if (ziel[0]) strncat(ziel, ", ", n - strlen(ziel) - 1);
        strncat(ziel, k->text, n - strlen(ziel) - 1);
    }
}

static void *info_lader(void *x)
{
    char *id = x, pfad[160], icon[160] = "";
    /* Cover (im Hintergrund, die Bedienung friert sonst bis zu 20 s ein) */
    pthread_mutex_lock(&sperre);
    for (int i = 0; i < anzahl_spiele; i++)
        if (!strcmp(spiele[i].id, id)) { kopiere(icon, sizeof icon, spiele[i].icon); if (spiele[i].neu) spiele[i].neu = 2; }
    pthread_mutex_unlock(&sperre);
    if (icon[0]) {
        SDL_Surface *c = bild_holen(icon, 170, 230);
        pthread_mutex_lock(&sperre);
        if (info.offen && !strcmp(info.id, id) && !info.cover) info.cover = c;
        else if (c) SDL_FreeSurface(c);
        pthread_mutex_unlock(&sperre);
        neu_zeichnen = 1;
    }
    /* „Neu“-Schild weg, sobald man die Packung angesehen hat (wie am PC) */
    char json[160], idj[100];
    netz_json_text(idj, sizeof idj, id);
    snprintf(json, sizeof json, "{\"id\": %s}", idj);
    free(netz_senden("/api/gesehen", json, NULL, 5));
    pthread_mutex_lock(&sperre);
    for (int i = 0; i < anzahl_spiele; i++) if (!strcmp(spiele[i].id, id) && spiele[i].neu == 2) spiele[i].neu = 0;
    pthread_mutex_unlock(&sperre);
    snprintf(pfad, sizeof pfad, "/api/spielinfo?id=%s", id);
    char *t = netz_holen(pfad, NULL, NULL, 60);
    JWert *d = json_lesen(t);
    free(t);
    char *text_neu = NULL, fakten[512] = "";
    if (d && json_text(d, "fehler", NULL)) {
        char m[300];
        snprintf(m, sizeof m, "Die Packungsrückseite ließ sich nicht laden: %s", json_text(d, "fehler", ""));
        text_neu = strdup(m);
    } else if (d) {
        const char *tx = json_text(d, "text", NULL);
        if (tx) text_neu = strdup(tx);
        char jahr[16], ent[160], ver[160];
        kopiere(jahr, sizeof jahr, json_text(d, "jahr", ""));
        liste_als_text(json_feld(d, "entwickler"), ent, sizeof ent);
        liste_als_text(json_feld(d, "verlag"), ver, sizeof ver);
        snprintf(fakten, sizeof fakten, "%s%s%s%s%s", jahr, jahr[0] && ent[0] ? " · " : "", ent,
                 ver[0] && strcmp(ver, ent) ? " · " : "", strcmp(ver, ent) ? ver : "");
    }
    json_frei(d);
    if (!text_neu) text_neu = strdup(T("Zu diesem Spiel habe ich noch keine Packungsrückseite gefunden."));
    pthread_mutex_lock(&sperre);
    if (info.offen && !strcmp(info.id, id)) {
        free(info.text);
        info.text = text_neu;
        kopiere(info.fakten, sizeof info.fakten, fakten);
        info.fertig = 1;
    } else {
        free(text_neu);
    }
    pthread_mutex_unlock(&sperre);
    neu_zeichnen = 1;
    free(id);
    return NULL;
}

static void zuletzt_text(double wann, char *ziel, size_t n);
static void dauer_text(double sek, char *ziel, size_t n);

static void info_oeffnen(Spiel *s)
{
    pthread_mutex_lock(&sperre);
    free(info.text);
    if (info.cover) SDL_FreeSurface(info.cover);
    memset(&info, 0, sizeof info);
    info.offen = 1;
    kopiere(info.id, sizeof info.id, s->id);
    kopiere(info.name, sizeof info.name, s->name);
    if (s->zuletzt > 0) {                      /* wie am PC: zuletzt gespielt · insgesamt */
        char a[64], b[64];
        zuletzt_text(s->zuletzt, a, sizeof a);
        dauer_text(s->spielzeit, b, sizeof b);
        snprintf(info.gespielt, sizeof info.gespielt, T("Zuletzt gespielt %s · insgesamt %s"), a, b);
    }
    pthread_mutex_unlock(&sperre);
    pthread_t t;
    if (pthread_create(&t, NULL, info_lader, strdup(s->id)) == 0) pthread_detach(t);
    neu_zeichnen = 1;
}

static void info_schliessen(void)
{
    pthread_mutex_lock(&sperre);
    info.offen = 0;
    free(info.text);
    info.text = NULL;
    if (info.cover) SDL_FreeSurface(info.cover);
    info.cover = NULL;
    pthread_mutex_unlock(&sperre);
    neu_zeichnen = 1;
}

/* Fenster im Stil der Dave Box: beiger Rahmen, oranger Titel, dunkle Fläche */
static void fenster(int x, int y, int w, int h, const char *titel)
{
    rechteck(0, 0, BREITE, HOEHE, F_NACHT, 140);
    rund(x + 4, y + 6, w, h, 6, F_SCHWARZ, 120);
    rund(x, y, w, h, 6, F_GRAU, 255);
    verlauf_quer(x + 4, y + 4, w - 8, 26, F_ROT, F_ORANGE, 255);
    text(f_fett, titel, x + 12, y + 8, F_WEISS, LINKS);
    rechteck(x + 8, y + 36, w - 16, h - 44, F_TIEF, 255);
}

static void knopf(int x, int y, int w, const char *t, int haupt, int markiert)
{
    rund(x, y, w, 30, 3, haupt ? F_ORANGE : F_GRAU, 255);
    rechteck(x + 2, y + 28, w - 4, 2, F_SCHWARZ, 90);
    if (markiert) rund_rahmen(x - 3, y - 3, w + 6, 36, 5, 2, F_GELB, 255);
    text(f_fett, t, x + w / 2, y + 6, haupt ? F_WEISS : F_SCHWARZ, MITTE);
}

static void info_zeichnen(void)
{
    char kurz[200];
    int x = 20, y = 16, w = BREITE - 40, h = HOEHE - 32;
    fenster(x, y, w, h, text_kuerzen(f_fett, info.name, w - 40, kurz, sizeof kurz));
    int ix = x + 20, iy = y + 50;
    if (info.cover) {
        rechteck(ix + 4, iy + 4, info.cover->w, info.cover->h, F_SCHWARZ, 140);
        bild_zeichnen(info.cover, ix, iy, 255);
    }
    int tx = ix + 186, tw = x + w - 24 - tx;
    text(f_fett_gross, text_kuerzen(f_fett_gross, info.name, tw, kurz, sizeof kurz), tx, iy - 2, F_GELB, LINKS);
    pthread_mutex_lock(&sperre);
    if (!info.fertig) {
        text(f_klein, T("Ich lese die Packungsrückseite …"), tx, iy + 30, F_GRAU, LINKS);
    } else {
        int zy = iy + 30;
        if (info.fakten[0]) {
            text(f_klein, text_kuerzen(f_klein, info.fakten, tw, kurz, sizeof kurz), tx, zy, F_GRAU, LINKS);
            zy += 22;
        }
        if (info.gespielt[0]) {
            text(f_klein, text_kuerzen(f_klein, info.gespielt, tw, kurz, sizeof kurz), tx, zy, F_GELB, LINKS);
            zy += 22;
        }
        int sichtbare = (y + h - 64 - zy) / TTF_FontLineSkip(f_text);
        info.zeilen = text_kasten(f_text, info.text, tx, zy, tw, sichtbare, info.ab, F_GRAU_HELL);
        info.sichtbar = sichtbare;
        if (info.zeilen > sichtbare) {           /* Laufleiste */
            int lh = y + h - 64 - zy, gh = lh * sichtbare / info.zeilen;
            int gy = zy + (lh - gh) * info.ab / (info.zeilen - sichtbare > 0 ? info.zeilen - sichtbare : 1);
            rechteck(x + w - 16, zy, 4, lh, F_PETROL, 255);
            rechteck(x + w - 16, gy, 4, gh, F_GELB, 255);
        }
    }
    pthread_mutex_unlock(&sperre);
    int kb[] = {120, 110, 100, 110}, kx = x + w - 20;
    for (int i = 3; i >= 0; i--) {
        kx -= kb[i];
        knopf(kx, y + h - 44, kb[i] - 8, T(info_knoepfe[i]), i == 0, i == info.knopf);
    }
}

/* --- Dave-Menü ----------------------------------------------------------- */
typedef struct { const char *gruppe, *name; } Eintrag;
static const Eintrag menue[] = {
    {NULL, "Alle Spiele"},
    {NULL, "Spiel hinzufügen"},
    {NULL, "Spiele aus dem Internet"},
    {"Sehen & Hören", "Demoszene"},
    {NULL, "DOS-Musik"},
    {"Mit Freunden", "LAN-Party"},
    {NULL, "Nachrichten"},
    {NULL, "Sprechfunk"},
    {NULL, "Freunde schauen zu"},
    {"Dave Box", "KI-Assistent"},
    {NULL, "Einstellungen"},
    {NULL, "Über"},
    {NULL, "Ausschalten"},
};
#define MENUE_ANZAHL ((int)(sizeof menue / sizeof *menue))
static int menue_offen, menue_wahl;

static void menue_zeichnen(void)
{
    rechteck(0, 0, BREITE, HOEHE - 40, F_NACHT, 120);
    int w = 270, zh = 23, gruppen = 0;
    for (int i = 0; i < MENUE_ANZAHL; i++) gruppen += menue[i].gruppe != NULL;
    int h = MENUE_ANZAHL * zh + gruppen * 20 + 52, x = 8, y = HOEHE - 46 - h;
    rund(x + 4, y + 4, w, h, 8, F_SCHWARZ, 120);
    rund(x, y, w, h, 8, F_GRAU_HELL, 255);
    rund(x, y, w, 40, 8, F_GELB, 255);
    rechteck(x, y + 30, w, 10, F_GELB, 255);
    kreis(x + 22, y + 20, 12, F_SCHWARZ, 255);
    text(f_fett, "D", x + 22, y + 20 - TTF_FontHeight(f_fett) / 2, F_GELB, MITTE);
    text(f_marker, "Dave Box", x + 44, y + 1, F_SCHWARZ, LINKS);
    int zy = y + 46;
    for (int i = 0; i < MENUE_ANZAHL; i++) {
        if (menue[i].gruppe) {
            int gb = text(f_klein, T(menue[i].gruppe), x + 14, zy + 2, F_GRAU_DUNKEL, LINKS);
            rechteck(x + 22 + gb, zy + 10, w - 36 - gb, 1, F_GRAU_DUNKEL, 255);
            zy += 20;
        }
        if (i == menue_wahl) rund(x + 6, zy, w - 12, zh - 2, 5, F_ORANGE, 255);
        text(f_text, T(menue[i].name), x + 18, zy + 3, i == menue_wahl ? F_WEISS : F_SCHWARZ, LINKS);
        zy += zh;
    }
}

/* --- Hintergrundmusik (Retro-Internetradio) -------------------------------- */
/* Wie das Radio der Dave Box im Browser (web/radio.js), aber nur die MP3-Sender über HTTP:
   davemusik (miyoo/musik) spielt sie über SDL_mixer des Geräts. Während eines Spiels aus. */
static pid_t musik_pid;
static const char *SENDER[][3] = {       /* Kurzname, Adresse 1, Adresse 2 */
    {"slay", "http://relay3.slayradio.org:8000/", "http://relay4.slayradio.org:8000/"},
    {"nectarine", "http://necta.burn.net:8000/nectarine", "http://nectarine.ers35.net:8000/necta192.mp3"},
    {"rainwave", "http://allrelays.rainwave.cc/chiptune.mp3", "http://relay.rainwave.cc/chiptune.mp3"},
};
#define SENDER_ANZAHL 3
static const char *SENDER_NAME[][2] = {    /* wie RADIO_SENDER in web/radio.js */
    {"SLAY Radio", "C64-Remixe"}, {"Nectarine", "Demoszene-Radio"}, {"Rainwave Chiptune", "Chiptune & Spielemusik"},
};

/* Lauftext in der Leiste (wie #radio-lauf am PC): Sender und – wenn er es verrät – das Stück */
static TTF_Font *f_lauf;
static pthread_mutex_t lauf_sperre = PTHREAD_MUTEX_INITIALIZER;
static int lauf_sender = -1;                /* läuft gerade (aus /tmp/davemusik_jetzt) */
static char lauf_titel[200];                /* vom Server (/api/radio/titel) */
static char lauf_text_alt[300];
static SDL_Surface *lauf_bild;
static Uint32 lauf_start;
#define LAUF_X 158
#define LAUF_W 324

/* DOS-Musik (Jukebox, sehen_freunde.c) läuft über denselben Player: Album und Stücke merken */
#define JB_MAX 512
static char jb_album[160];
static char *jb_url[JB_MAX], *jb_name[JB_MAX];
static int jb_anzahl;
static char jb_spur[200];
static int jb_nr = -1;                        /* laufender Titel (jukebox_kern.c), -1 = keiner */
static pid_t jb_pid;

static int sender_jetzt(void)
{
    char url[300] = "";
    FILE *f = fopen("/tmp/davemusik_jetzt", "r");
    if (!f) return -1;
    if (!fgets(url, sizeof url, f)) url[0] = 0;
    fclose(f);
    url[strcspn(url, "\r\n")] = 0;
    for (int i = 0; i < SENDER_ANZAHL; i++)
        if (!strcmp(url, SENDER[i][1]) || !strcmp(url, SENDER[i][2])) return i;
    if (jb_pid <= 0 || !url[0]) return -1;          /* DOS-Musik läuft */
    pthread_mutex_lock(&lauf_sperre);
    kopiere(jb_spur, sizeof jb_spur, jb_nr >= 0 && jb_nr < jb_anzahl ? jb_name[jb_nr] : "");
    pthread_mutex_unlock(&lauf_sperre);
    return 99;
}

static void *titel_holer(void *x)
{
    (void)x;
    int fuer = -1;
    time_t zuletzt = 0;
    while (laeuft) {
        int k = sender_jetzt();
        if (k >= 0 && k < SENDER_ANZAHL && (k != fuer || time(NULL) - zuletzt >= 20)) {
            char pfad[80], titel[200] = "";
            snprintf(pfad, sizeof pfad, "/api/radio/titel?sender=%s", SENDER[k][0]);
            char *t = netz_holen(pfad, NULL, NULL, 10);
            JWert *a = json_lesen(t);
            free(t);
            kopiere(titel, sizeof titel, json_text(a, "titel", ""));
            json_frei(a);
            fuer = k; zuletzt = time(NULL);
            pthread_mutex_lock(&lauf_sperre);
            kopiere(lauf_titel, sizeof lauf_titel, titel);
            pthread_mutex_unlock(&lauf_sperre);
        }
        pthread_mutex_lock(&lauf_sperre);
        lauf_sender = k;
        if (k < 0) lauf_titel[0] = 0;
        pthread_mutex_unlock(&lauf_sperre);
        sleep(1);
    }
    return NULL;
}

/* Text mit Bernstein-Leuchten (wie text-shadow am PC) und kleinem Radio vorn -> Fläche */
static SDL_Surface *lauf_bauen(const char *t)
{
    SDL_Color glut = {0xff, 0xaa, 0x28, 0}, hell = {0xff, 0xb5, 0x2e, 0};
    SDL_Surface *g = TTF_RenderUTF8_Blended(f_lauf, t, glut), *v = TTF_RenderUTF8_Blended(f_lauf, t, hell);
    if (!g || !v) { if (g) SDL_FreeSurface(g); if (v) SDL_FreeSurface(v); return NULL; }
    int icon = 22, w = icon + v->w + 4, h = v->h + 4;
    SDL_Surface *b = SDL_CreateRGBSurface(SDL_SWSURFACE, w, h, 32, 0x00ff0000, 0x0000ff00, 0x000000ff, 0xff000000);
    SDL_FillRect(b, NULL, SDL_MapRGBA(b->format, 0x10, 0x16, 0x0f, 255));
    /* Radio: Gehäuse, Lautsprecher, Skala, Antenne */
    Uint32 bern = SDL_MapRGBA(b->format, 0xff, 0xb5, 0x2e, 255), dunkel = SDL_MapRGBA(b->format, 0x10, 0x16, 0x0f, 255);
    int my = h / 2;
    SDL_Rect r = {2, my - 4, 16, 11}; SDL_FillRect(b, &r, bern);
    r = (SDL_Rect){4, my - 2, 6, 7}; SDL_FillRect(b, &r, dunkel);
    r = (SDL_Rect){12, my - 2, 4, 2}; SDL_FillRect(b, &r, dunkel);
    r = (SDL_Rect){12, my + 2, 4, 2}; SDL_FillRect(b, &r, dunkel);
    for (int i = 0; i < 6; i++) { r = (SDL_Rect){5 + i, my - 5 - i, 1, 1}; SDL_FillRect(b, &r, bern); }
    SDL_SetAlpha(g, SDL_SRCALPHA, 90);
    const int d[4][2] = {{-1, 0}, {1, 0}, {0, -1}, {0, 1}};
    for (int i = 0; i < 4; i++) { r = (SDL_Rect){icon + 2 + d[i][0], 2 + d[i][1], 0, 0}; SDL_BlitSurface(g, NULL, b, &r); }
    SDL_SetAlpha(v, SDL_SRCALPHA, 255);
    r = (SDL_Rect){icon + 2, 2, 0, 0}; SDL_BlitSurface(v, NULL, b, &r);
    SDL_FreeSurface(g); SDL_FreeSurface(v);
    return b;
}

/* Feld zeichnen (1 = es läuft etwas) */
static int lauf_zeichnen(void)
{
    char t[300] = "";
    pthread_mutex_lock(&lauf_sperre);
    int k = lauf_sender;
    if (k == 99)
        snprintf(t, sizeof t, "♫ %s%s%s", jb_album, jb_spur[0] ? "  ·  " : "", jb_spur);   /* wie jukeboxJetzt() am PC */
    else if (k >= 0)
        snprintf(t, sizeof t, "%s  ·  %s%s", SENDER_NAME[k][0], lauf_titel[0] ? "♪ " : "",
                 lauf_titel[0] ? lauf_titel : SENDER_NAME[k][1]);
    pthread_mutex_unlock(&lauf_sperre);
    if (k < 0 || !f_lauf) return 0;
    if (strcmp(t, lauf_text_alt) != 0 || !lauf_bild) {
        if (lauf_bild) SDL_FreeSurface(lauf_bild);
        lauf_bild = lauf_bauen(t);
        kopiere(lauf_text_alt, sizeof lauf_text_alt, t);
        lauf_start = SDL_GetTicks();
    }
    int y = HOEHE - 40 + 7, h = 28;
    /* eingelassenes Feld wie am PC: oben/links dunkel, unten/rechts hell */
    rechteck(LAUF_X, y, LAUF_W, h, F_GRAU_DUNKEL, 255);
    rechteck(LAUF_X + 2, y + 2, LAUF_W - 2, h - 2, F_GRAU_HELL, 255);
    rechteck(LAUF_X + 2, y + 2, LAUF_W - 4, h - 4, FARBE(0x10160f), 255);
    if (!lauf_bild) return 1;
    int innen = LAUF_W - 4, weg = innen + lauf_bild->w;
    int x = innen - (int)((SDL_GetTicks() - lauf_start) * 45 / 1000) % weg;   /* ~45 Pixel/s, von rechts */
    SDL_Rect clip = {LAUF_X + 2, y + 2, innen, h - 4};
    SDL_SetClipRect(leinwand, &clip);
    SDL_Rect r = {LAUF_X + 2 + x, y + 2 + (h - 4 - lauf_bild->h) / 2, 0, 0};
    SDL_BlitSurface(lauf_bild, NULL, leinwand, &r);
    SDL_SetClipRect(leinwand, NULL);
    return 1;
}

static void musik_aus(void)
{
    if (musik_pid <= 0) return;
    kill(musik_pid, SIGTERM);
    for (int i = 0; i < 20 && waitpid(musik_pid, NULL, WNOHANG) == 0; i++) usleep(100000);
    kill(musik_pid, SIGKILL);
    waitpid(musik_pid, NULL, 0);
    musik_pid = 0;
}

static void musik_an(void)
{
    if (musik_pid > 0) return;
    char *t = netz_holen("/api/einstellungen", NULL, NULL, 5);
    JWert *e = json_lesen(t);
    free(t);
    JWert *m = json_feld(e, "musik");
    int an = !(m && m->typ == J_FALSCH);
    double regler = json_zahl(e, "musik_lautstaerke", 50);
    char wahl[32];
    kopiere(wahl, sizeof wahl, json_text(e, "radio", "zufall"));
    json_frei(e);
    if (!an || regler <= 0) return;
    /* so leise wie im Browser: 28 % bei Regler 50 (SDL_mixer: 0..128) */
    int laut = (int)(128 * 0.28 * regler / 50);
    if (laut > 128) laut = 128;
    int erster = rand() % SENDER_ANZAHL;             /* "zufall" und die eingebaute Musik (gibt es hier nicht) */
    for (int i = 0; i < SENDER_ANZAHL; i++) if (!strcmp(wahl, SENDER[i][0])) erster = i;
    char lautstaerke[8];
    snprintf(lautstaerke, sizeof lautstaerke, "%d", laut);
    const char *arg[2 + 2 * SENDER_ANZAHL + 1];
    int n = 0;
    arg[n++] = "davemusik";
    arg[n++] = lautstaerke;
    for (int i = 0; i < SENDER_ANZAHL; i++) {
        int k = (erster + i) % SENDER_ANZAHL;
        arg[n++] = SENDER[k][1];
        arg[n++] = SENDER[k][2];
    }
    arg[n] = NULL;
    pid_t p = fork();
    if (p == 0) {
        setenv("LD_LIBRARY_PATH", "/mnt/SDCARD/miyoo/lib:/customer/lib:/config/lib:/lib", 1);
        if (access("/mnt/SDCARD/miyoo/lib/libpadsp.so", F_OK) == 0)
            setenv("LD_PRELOAD", "/mnt/SDCARD/miyoo/lib/libpadsp.so", 1);   /* über den audioserver */
        freopen("/tmp/davemusik.log", "w", stderr);
        execv("/mnt/SDCARD/DaveOS/musik/davemusik", (char **)arg);
        _exit(1);
    }
    musik_pid = p > 0 ? p : 0;
}

#include "jukebox_kern.c"

/* --- Spiel starten -------------------------------------------------------- */
/* Läuft ein Spiel, gibt die Oberfläche den Bildschirm frei, bis es vorbei ist (auch wenn es
   anders gestartet wurde: Handy, Absturz-Hilfe ...). */
/* Läuft ein Emulator? Direkt in /proc nachsehen: weckt den (ausgelagerten) Server nicht auf,
   der sonst dem Spiel Speicher wegnimmt. */
static int prozess_da(const char *gesucht)
{
    DIR *d = opendir("/proc");
    if (!d) return 0;
    struct dirent *e;
    int da = 0;
    while (!da && (e = readdir(d))) {
        if (e->d_name[0] < '0' || e->d_name[0] > '9') continue;
        char pfad[64], name[32] = "";
        snprintf(pfad, sizeof pfad, "/proc/%s/comm", e->d_name);
        FILE *f = fopen(pfad, "r");
        if (!f) continue;
        if (fgets(name, sizeof name, f)) name[strcspn(name, "\n")] = 0;
        fclose(f);
        da = !strcmp(name, gesucht);
    }
    closedir(d);
    return da;
}

static int emulator_laeuft(void)
{
    DIR *d = opendir("/proc");
    if (!d) return 0;
    struct dirent *e;
    int da = 0;
    while (!da && (e = readdir(d))) {
        if (e->d_name[0] < '0' || e->d_name[0] > '9') continue;
        char pfad[64], name[32] = "";
        snprintf(pfad, sizeof pfad, "/proc/%s/comm", e->d_name);
        FILE *f = fopen(pfad, "r");
        if (!f) continue;
        if (fgets(name, sizeof name, f)) name[strcspn(name, "\n")] = 0;
        fclose(f);
        da = !strcmp(name, "dosbox") || !strcmp(name, "scummvm") || !strcmp(name, "davepure") || !strcmp(name, "devilutionx") || !strcmp(name, "eduke32");
    }
    closedir(d);
    return da;
}

/* Fragt alle 2 s im Hintergrund nach dem Zustand (WLAN, Version, läuft ein Spiel?). */
static volatile int spiel_von_aussen, im_spiel;
static void *status_waechter(void *x)
{
    (void)x;
    while (laeuft) {
        for (int i = 0; i < 20 && laeuft; i++) usleep(100000);
        if (im_spiel || !laeuft) continue;
        int spiel = 0, w_alt = wlan_da * 1000 + wlan_signal;
        char v_alt[32];
        kopiere(v_alt, sizeof v_alt, version);
        status_holen(&spiel);
        if (spiel && !im_spiel) spiel_von_aussen = 1;
        if (w_alt != wlan_da * 1000 + wlan_signal || strcmp(v_alt, version)) neu_zeichnen = 1;
    }
    return NULL;
}

static void spiel_abwarten(void)
{
    int spiel = 1;
    im_spiel = 1;
    musik_aus();
    SDL_QuitSubSystem(SDL_INIT_VIDEO);
    sleep(3);                                      /* DOSBox kommt hoch */
    while (spiel) {
        sleep(2);
        if (emulator_laeuft()) continue;
        spiel = 0; status_holen(&spiel);           /* zur Sicherheit beim Server nachfragen */
    }
    SDL_InitSubSystem(SDL_INIT_VIDEO);
    SDL_ShowCursor(0);
    grafik_start();
    spiele_laden();
    neu_zeichnen = 1;
    musik_an();
    im_spiel = 0;
}

/* --- CD-Laufwerk: Einlegen vor dem Spiel, Auswerfen danach (wie am PC) ------
   Ein beiges Laufwerk, schräg von oben gesehen. Die CD (mit dem Cover als Aufdruck) gleitet
   von oben in den Schlitz, danach flackert die Leuchte. Beim Auswerfen umgekehrt. */
static double sanft(double t) { if (t < 0) t = 0; if (t > 1) t = 1; return t * t * (3 - 2 * t); }

#define CD_R 118                       /* Halbmesser der Scheibe (quer) */
#define CD_RY 40                       /* flach liegend, schräg von oben gesehen */
#define CD_SCHLITZ 236                 /* Höhe der Schublade in der Öffnung */
static int cd_vorne = HOEHE;          /* Oberkante der Schubladenblende: davor verdeckt */
/* Flach liegende CD; alles über dem Schlitz ist schon im Laufwerk (hinter der Blende). */
static double cd_skala = 1.0;         /* größer, solange die CD über der Schublade schwebt */
static int cd_min_y = CD_SCHLITZ;     /* darüber: schon im Laufwerk */
static void cd_scheibe(int cx, int cy, SDL_Surface *cover)
{
    const int RR = (int)(CD_R * cd_skala), RYY = (int)(CD_RY * cd_skala);
    SDL_LockSurface(leinwand);
    if (cover) SDL_LockSurface(cover);
    Uint32 *px = leinwand->pixels;
    int pitch = leinwand->pitch / 4;
    SDL_PixelFormat *f = leinwand->format;
    double k = (double)RR / RYY;
    for (int y = cy - RYY; y <= cy + RYY + 3; y++) {
        if (y < cd_min_y || y >= cd_vorne || y >= HOEHE) continue;
        for (int x = cx - RR; x <= cx + RR; x++) {
            int dx = x - cx;
            double dy = (y - cy) * k, rr = dx * dx + dy * dy;
            int R, G, B;
            if (rr > (double)RR * RR) {                              /* Kante (Dicke der CD) */
                double dy2 = (y - 3 - cy) * k;
                if (y > cy && dx * dx + dy2 * dy2 <= (double)RR * RR) { R = 120; G = 124; B = 134; }
                else continue;
            } else {
                /* wie eine echte gepresste CD (60 mm): Loch 7,5 mm, durchsichtig bis 16,5 mm,
                   Spiegelring bis 23 mm, dann der Aufdruck bis kurz vor den Rand */
                double r = sqrt(rr) / RR;
                Uint32 *ziel = &px[y * pitch + x];
                if (r < 0.125) continue;                                      /* Loch */
                if (r < 0.275) {                                              /* durchsichtig */
                    Uint8 r8, g8, b8;
                    SDL_GetRGB(*ziel, f, &r8, &g8, &b8);
                    R = (r8 + 200) / 2; G = (g8 + 206) / 2; B = (b8 + 214) / 2;
                    if (r > 0.26 || r < 0.14) { R -= 30; G -= 30; B -= 30; }
                } else if (r < 0.38 || !cover) {                               /* Spiegel (Silber, Regenbogen) */
                    double w = atan2(dy, (double)dx);
                    double h = w * 2 + r * 6;
                    double glanz = 0.5 + 0.5 * cos(2 * w - 0.9);
                    int basis = 178 + (int)(60 * glanz);
                    R = basis + (int)(28 * sin(h)); G = basis + (int)(28 * sin(h + 2.1)); B = basis + (int)(28 * sin(h + 4.2)) + 8;
                    if (r > 0.37 && cover) { R -= 40; G -= 40; B -= 40; }
                } else if (r > 0.975) {                                       /* klarer Außenrand */
                    R = 168; G = 172; B = 182;
                } else {                                                      /* Aufdruck: Cover */
                    int sx = (int)((dx + RR) * cover->w / (2.0 * RR)), sy = (int)((dy + RR) * cover->h / (2.0 * RR));
                    if (sx < 0) sx = 0;
                    if (sy < 0) sy = 0;
                    if (sx >= cover->w) sx = cover->w - 1;
                    if (sy >= cover->h) sy = cover->h - 1;
                    Uint8 r8, g8, b8;
                    SDL_GetRGB(((Uint32 *)cover->pixels)[sy * (cover->pitch / 4) + sx], cover->format, &r8, &g8, &b8);
                    /* Licht von links oben: leichter Glanz auf dem Druck */
                    double licht = 0.9 + 0.18 * (-(double)dx - dy) / (2.0 * RR);
                    R = (int)(r8 * licht); G = (int)(g8 * licht); B = (int)(b8 * licht);
                }
            }
            if (R < 0) R = 0; if (G < 0) G = 0; if (B < 0) B = 0;
            if (R > 255) R = 255; if (G > 255) G = 255; if (B > 255) B = 255;
            px[y * pitch + x] = SDL_MapRGB(f, R, G, B);
        }
    }
    if (cover) SDL_UnlockSurface(cover);
    SDL_UnlockSurface(leinwand);
}

static void flach_ellipse(int cx, int cy, int rx, int ry, Farbe f, int alpha, int ymin, int ymax)
{
    for (int j = -ry; j <= ry; j++) {
        int y = cy + j;
        if (y < ymin || y >= ymax) continue;
        double q = 1 - (double)j * j / ((double)ry * ry);
        int d = (int)(rx * sqrt(q > 0 ? q : 0) + 0.5);
        if (d > 0) rechteck(cx - d, y, 2 * d, 1, f, alpha);
    }
}

/* Klassisches Schubladen-Laufwerk der 90er (beige). auf: 0 = Schublade zu, 1 = ganz offen */
static void cd_bild(SDL_Surface *grund, double auf, double hoch, int led, const char *name, SDL_Surface *cover,
                    const char *zeile)
{
    SDL_BlitSurface(grund, NULL, leinwand, NULL);
    const int X0 = 130, X1 = 510, OBEN = 150, VORN = 196, UNTEN = 300;
    const int TX0 = 150, TX1 = 490, TY = 210, TH = 40;                  /* Schubladenblende */
    int O = (int)(auf * 150);
    /* Blechdeckel (Trapez) mit Aufkleber */
    for (int y = OBEN; y < VORN; y++) {
        double q = (double)(y - OBEN) / (VORN - OBEN);
        int xa = 168 + (int)((X0 - 168) * q), xb = 472 + (int)((X1 - 472) * q);
        int hell = 206 + (int)(20 * q);
        rechteck(xa, y, xb - xa, 1, (Farbe){hell, hell - 2, hell - 8}, 255);
    }
    rechteck(262, 160, 110, 14, FARBE(0xf1d56b), 255);
    rechteck(300, 162, 56, 5, FARBE(0xfaf7ee), 255);
    rechteck(278, 168, 40, 3, FARBE(0x9a8a4a), 255);
    /* Front */
    verlauf(X0, VORN, X1 - X0, UNTEN - VORN, FARBE(0xeee9dc), FARBE(0xd6cfbd), 255);
    rechteck(X0, VORN, X1 - X0, 1, FARBE(0xfdfbf5), 255);
    rund_rahmen(X0, VORN, X1 - X0, UNTEN - VORN, 3, 1, FARBE(0x9d9686), 255);
    rund(TX0 - 3, TY - 3, TX1 - TX0 + 6, TH + 8, 4, FARBE(0xb9b19c), 255);   /* Rahmen der Öffnung */
    if (O > 0) rechteck(TX0, TY, TX1 - TX0, TH, FARBE(0x151412), 255);      /* dunkle Öffnung */
    /* untere Leiste: Kopfhörer, Lautstärke, Logo, Leuchte, Auswurf */
    kreis(176, 274, 6, FARBE(0x6e675a), 255);
    kreis(176, 274, 3, FARBE(0x2a2722), 255);
    rund(206, 268, 18, 12, 2, FARBE(0x6e675a), 255);
    rund(210, 271, 10, 6, 1, FARBE(0x3a3631), 255);
    text(f_klein, "COMPACT", 372, 260, FARBE(0x5d574a), LINKS);
    text(f_fett, "disc", 372, 272, FARBE(0x4a4539), LINKS);
    kreis(426, 279, 3, led ? FARBE(0x6dff4a) : FARBE(0x33402b), 255);
    if (led) kreis(426, 279, 7, FARBE(0x6dff4a), 60);
    rund(442, 268, 46, 20, 5, FARBE(0xcfc7b2), 255);
    rund_rahmen(442, 268, 46, 20, 5, 1, FARBE(0x6e675a), 255);
    for (int j = 0; j < 5; j++) rechteck(465 - j, 260 - 5 + j, 2 * j + 1, 1, FARBE(0x4a4539), 255);   /* ⏏ */
    rechteck(460, 261, 11, 2, FARBE(0x4a4539), 255);
    /* herausgefahrene Schublade mit der CD */
    if (O > 0) {
        int vorne = TY + O;
        /* Schublade wie in echt: schwarzer Kunststoff, Mulde für 12-cm- und 8-cm-CDs, in der Mitte
           das Loch für den Drehteller und nach hinten der offene Schlitz, durch den der Laser liest */
        const int SX0 = TX0 + 12, SX1 = TX1 - 12;
        for (int y = CD_SCHLITZ; y < vorne; y++) {
            rechteck(SX0, y, SX1 - SX0, 1, FARBE(0x26262a), 255);
            rechteck(SX0, y, 2, 1, FARBE(0x3c3c42), 255);                      /* Seitenkanten */
            rechteck(SX1 - 2, y, 2, 1, FARBE(0x19191c), 255);
        }
        int cy = vorne - CD_RY - 12;
        flach_ellipse(BREITE / 2, cy, CD_R + 8, CD_RY + 3, FARBE(0x3a3a40), 255, CD_SCHLITZ, vorne);   /* Rand oben */
        flach_ellipse(BREITE / 2, cy + 1, CD_R + 7, CD_RY + 2, FARBE(0x1c1c1f), 255, CD_SCHLITZ, vorne); /* 12-cm-Mulde */
        flach_ellipse(BREITE / 2, cy, CD_R * 2 / 3 + 2, CD_RY * 2 / 3 + 1, FARBE(0x34343a), 255, CD_SCHLITZ, vorne);
        flach_ellipse(BREITE / 2, cy + 1, CD_R * 2 / 3, CD_RY * 2 / 3, FARBE(0x151517), 255, CD_SCHLITZ, vorne); /* 8-cm-Mulde */
        /* Laserschlitz von der Mitte bis zur Hinterkante – man sieht durch auf Schienen und Linse */
        int lx0 = BREITE / 2 - 22, lx1 = BREITE / 2 + 22;
        for (int y = CD_SCHLITZ; y < cy && y < vorne; y++) {
            rechteck(lx0, y, lx1 - lx0, 1, FARBE(0x060607), 255);
            rechteck(lx0 + 6, y, 2, 1, FARBE(0x4a4d55), 255);                  /* Führungsschienen */
            rechteck(lx1 - 8, y, 2, 1, FARBE(0x4a4d55), 255);
        }
        rechteck(lx0 - 1, CD_SCHLITZ, 1, cy - CD_SCHLITZ > 0 ? cy - CD_SCHLITZ : 0, FARBE(0x3a3a40), 255);
        int ly = cy - CD_RY / 2 - 4;                                            /* Laserschlitten mit Linse */
        if (ly > CD_SCHLITZ + 4 && ly < vorne) {
            flach_ellipse(BREITE / 2, ly, 13, 6, FARBE(0x3d4048), 255, CD_SCHLITZ, vorne);
            flach_ellipse(BREITE / 2, ly, 7, 3, FARBE(0x1d2c66), 255, CD_SCHLITZ, vorne);
            flach_ellipse(BREITE / 2 - 2, ly - 1, 2, 1, FARBE(0xb9c8ff), 255, CD_SCHLITZ, vorne);
        }
        /* Loch für den Drehteller (darunter der Teller mit dem Dorn) */
        flach_ellipse(BREITE / 2, cy, CD_R / 4, CD_RY / 4 + 1, FARBE(0x060607), 255, CD_SCHLITZ, vorne);
        flach_ellipse(BREITE / 2, cy + 2, CD_R / 7, CD_RY / 7 + 1, FARBE(0x55585f), 255, CD_SCHLITZ, vorne);
        flach_ellipse(BREITE / 2, cy + 1, CD_R / 16, CD_RY / 16 + 1, FARBE(0x8b8f98), 255, CD_SCHLITZ, vorne);
        if (hoch > 0.001 && hoch < 0.999) {                                     /* Schatten */
            int a = (int)(150 * (1 - hoch));
            for (int j = -CD_RY; j <= CD_RY; j++) {
                int y = cy + 6 + j;
                if (y < CD_SCHLITZ || y >= vorne) continue;
                double q = 1 - (double)j * j / ((double)CD_RY * CD_RY);
                int d = (int)(CD_R * (1 + 0.25 * hoch) * sqrt(q > 0 ? q : 0));
                rechteck(BREITE / 2 - d, y, 2 * d, 1, FARBE(0x050506), a);
            }
        }
        if (hoch < 0.999) {
            cd_vorne = vorne;
            cd_skala = 1 + 0.15 * hoch;
            cd_min_y = hoch > 0.001 ? 0 : CD_SCHLITZ;           /* schwebt: über dem Laufwerk */
            cd_scheibe(BREITE / 2, cy - (int)(hoch * 300), cover);
            cd_vorne = HOEHE; cd_skala = 1.0; cd_min_y = CD_SCHLITZ;
        }
    }
    /* Schubladenblende (an ihrer Stelle oder herausgefahren) */
    rund(TX0, TY + O, TX1 - TX0, TH, 3, FARBE(0xe2dbc7), 255);
    verlauf(TX0 + 2, TY + O + 2, TX1 - TX0 - 4, TH - 4, FARBE(0xece6d4), FARBE(0xd9d1bb), 255);
    rechteck(TX0 + 2, TY + O + TH - 2, TX1 - TX0 - 4, 1, FARBE(0xa59d88), 255);
    /* Text darunter */
    char kurz[200];
    text(f_fett_gross, text_kuerzen(f_fett_gross, name, BREITE - 40, kurz, sizeof kurz), BREITE / 2, 408, F_WEISS, MITTE);
    text(f_text, zeile, BREITE / 2, 438, F_GRAU, MITTE);
}

static SDL_Surface *cd_grund(void)
{
    SDL_Surface *grund = SDL_ConvertSurface(leinwand, leinwand->format, SDL_SWSURFACE);
    if (!grund) return NULL;
    SDL_Surface *alt = leinwand;
    leinwand = grund; rechteck(0, 0, BREITE, HOEHE, F_NACHT, 225); leinwand = alt;
    return grund;
}

/* Zustand der Animation zur Zeit t (Sekunden) */
static void cd_zustand(int einlegen, double t, double *auf, double *hoch, int *led)
{
    if (einlegen) {   /* Schublade leer auf, CD wird hineingelegt, Schublade zu, Leuchte */
        *auf = t < 1.3 ? sanft(t / 0.45) : 1 - sanft((t - 1.3) / 0.55);
        *hoch = 1 - sanft((t - 0.45) / 0.6);
        *led = t > 1.85 && ((int)(t * 8) & 1);
    } else {          /* Leuchte, Schublade mit CD auf */
        *auf = sanft((t - 0.3) / 0.5);
        *hoch = 0;
        *led = t < 0.3 && ((int)(t * 8) & 1);
    }
}

/* Geräusch über davemusik (-w) abspielen, losgelöst; Lautstärke wie die Musik-Einstellung */
static void geraeusch(const char *datei)
{
    /* nach einem Spiel startet das Tonprogramm des Geräts erst wieder: kurz darauf warten */
    if (access("/mnt/SDCARD/miyoo/lib/libpadsp.so", F_OK) == 0)
        for (int i = 0; i < 30 && !prozess_da("audioserver"); i++) usleep(100000);
    char *t = netz_holen("/api/einstellungen", NULL, NULL, 3);
    JWert *e = json_lesen(t);
    free(t);
    double regler = json_zahl(e, "lautstaerke_effekte", json_zahl(e, "musik_lautstaerke", 50));
    json_frei(e);
    int laut = (int)(128 * 0.7 * regler / 50);
    if (laut > 128) laut = 128;
    if (laut <= 0) return;
    char l[8];
    snprintf(l, sizeof l, "%d", laut);
    pid_t p = fork();                       /* doppelt: der Enkel gehört dann init (kein Zombie) */
    if (p == 0) {
        if (fork() != 0) _exit(0);
        setenv("LD_LIBRARY_PATH", "/mnt/SDCARD/miyoo/lib:/customer/lib:/config/lib:/lib", 1);
        if (access("/mnt/SDCARD/miyoo/lib/libpadsp.so", F_OK) == 0)
            setenv("LD_PRELOAD", "/mnt/SDCARD/miyoo/lib/libpadsp.so", 1);
        freopen("/dev/null", "w", stderr);
        execl("/mnt/SDCARD/DaveOS/musik/davemusik", "davemusik", "-w", datei, l, (char *)NULL);
        _exit(1);
    }
    if (p > 0) waitpid(p, NULL, 0);
}

static void cd_animation(const char *name, SDL_Surface *cover, int einlegen)
{
    geraeusch(einlegen ? "/mnt/SDCARD/DaveOS/klang/cd_ein.wav" : "/mnt/SDCARD/DaveOS/klang/cd_aus.wav");
    SDL_Surface *grund = cd_grund();
    if (!grund) return;
    Uint32 start = SDL_GetTicks(), dauer = einlegen ? 2800 : 1700;
    for (;;) {
        double t = (SDL_GetTicks() - start) / 1000.0, auf, hoch;
        int led;
        if (t * 1000 >= dauer) break;
        cd_zustand(einlegen, t, &auf, &hoch, &led);
        cd_bild(grund, auf, hoch, led, name, cover, einlegen ? T("CD wird eingelegt …") : T("CD ausgeworfen"));
        grafik_zeigen();
        SDL_Delay(10);
    }
    SDL_FreeSurface(grund);
}

/* Prüfbilder ohne Bildschirm: DAVEUI_CD_PROBE=<spiel-id> -> /tmp/cd_<n>.bmp */
static void cd_probe(const char *id)
{
    char name[160] = "", icon[160] = "";
    for (int i = 0; i < anzahl_spiele; i++)
        if (!strcmp(spiele[i].id, id)) { kopiere(name, sizeof name, spiele[i].name); kopiere(icon, sizeof icon, spiele[i].icon); }
    name[strcspn(name, ":")] = 0;
    SDL_Surface *cover = icon[0] ? bild_holen(icon, 240, 240) : NULL;
    schreibtisch();
    SDL_Surface *grund = cd_grund();
    double zeiten[] = {0.4, 0.65, 0.85, 1.1, 1.55, 2.0};
    for (int i = 0; i < 6; i++) {
        double auf, hoch; int led;
        cd_zustand(1, zeiten[i], &auf, &hoch, &led);
        cd_bild(grund, auf, hoch, led || i == 5, name, cover, T("CD wird eingelegt …"));
        char pfad[40]; snprintf(pfad, sizeof pfad, "/tmp/cd_%d.bmp", i);
        grafik_foto(pfad);
    }
}

static void absturz_zeigen(void);
static void spiel_starten_modus(const char *id, const char *modus)
{
    char json[200], idj[100];
    netz_json_text(idj, sizeof idj, id);
    if (modus) snprintf(json, sizeof json, "{\"id\": %s, \"modus\": \"%s\"}", idj, modus);
    else snprintf(json, sizeof json, "{\"id\": %s}", idj);
    im_spiel = 1;                    /* der Statuswächter pausiert */
    musik_aus();                     /* vor dem Spiel still (DOSBox braucht den Ton) */
    /* Name und CD merken: die Spieleliste wird nach dem Spiel neu geladen */
    char name[160] = "", icon[160] = "";
    int mit_cd = 0;
    pthread_mutex_lock(&sperre);
    for (int i = 0; i < anzahl_spiele; i++)
        if (!strcmp(spiele[i].id, id)) {
            mit_cd = spiele[i].cd;
            kopiere(name, sizeof name, spiele[i].name); kopiere(icon, sizeof icon, spiele[i].icon);
        }
    pthread_mutex_unlock(&sperre);
    name[strcspn(name, ":")] = 0;    /* „Warcraft II: Tides of Darkness“ -> „Warcraft II“ */
    SDL_Surface *cover = mit_cd && icon[0] ? bild_holen(icon, 240, 240) : NULL;
    if (mit_cd) cd_animation(name, cover, 1);
    int status;
    char *t = netz_senden("/api/start", json, &status, 30);
    JWert *a = json_lesen(t);
    free(t);
    const char *fehler = json_text(a, "fehler", NULL);
    if (status != 200 || fehler) {
        if (mit_cd) { schreibtisch(); cd_animation(name, cover, 0); }
        melde(fehler ? fehler : T("Das Spiel ließ sich nicht starten."));
        json_frei(a);
        if (cover) SDL_FreeSurface(cover);
        musik_an();
        im_spiel = 0;
        return;
    }
    json_frei(a);
    /* Läuft das Spiel, gibt die Oberfläche den Bildschirm frei, bis es vorbei ist. */
    int spiel = 0;
    for (int i = 0; i < 20 && !spiel; i++) { status_holen(&spiel); if (!spiel) usleep(100000); }
    if (!spiel) {
        if (mit_cd) { schreibtisch(); cd_animation(name, cover, 0); }
        if (cover) SDL_FreeSurface(cover);
        musik_an();
        im_spiel = 0;
        absturz_zeigen();
        if (!absturz.da) melde(T("Das Spiel ist gleich wieder beendet worden."));
        return;
    }
    spiel_abwarten();
    if (mit_cd) { schreibtisch(); cd_animation(name, cover, 0); neu_zeichnen = 1; }
    if (cover) SDL_FreeSurface(cover);
    absturz_zeigen();
}
static void spiel_starten(const char *id) { spiel_starten_modus(id, NULL); }

/* --- Ja/Nein-Abfrage ------------------------------------------------------ */
static int frage_offen, frage_ja;
static char frage_text[200];
static void (*frage_aktion)(void);
static void frage(const char *t, void (*aktion)(void))
{
    kopiere(frage_text, sizeof frage_text, t);
    frage_aktion = aktion;
    frage_ja = 0;                    /* „Nein“ vorgewählt: nichts passiert aus Versehen */
    frage_offen = 1;
    neu_zeichnen = 1;
}
static void frage_zeichnen(void)
{
    int w = 420, h = 150, x = (BREITE - w) / 2, y = (HOEHE - h) / 2;
    fenster(x, y, w, h, "Dave Box");
    text_kasten(f_text, frage_text, x + 24, y + 50, w - 48, 2, 0, F_GRAU_HELL);
    knopf(x + w / 2 - 130, y + h - 44, 120, T("Ja"), 1, frage_ja);
    knopf(x + w / 2 + 10, y + h - 44, 120, T("Nein"), 0, !frage_ja);
}
static void ausschalten(void)
{
    /* boot.sh schaltet aus, sobald die Oberfläche endet (unter Onion: zurück zu Onion) */
    FILE *f = fopen("/tmp/daveos_aus", "w"); if (f) fclose(f);
    laeuft = 0;
}

/* --- Dialoge mit eigener Tastenschleife ------------------------------------ */
/* Ersteinrichtung und Einstellungen laufen als eigene kleine Schleifen: sie warten auf eine
   Taste, zeichnen neu und kehren mit dem Ergebnis zurück. Die Test-Fernbedienung
   (/tmp/daveos_tasten, /tmp/daveos_foto) wirkt auch hier. */
static const char *ui_ordner = ".";
static int fern_puffer[64], fern_anzahl, fern_pos;
static void (*modal_bild)(void);

static int modal_taste(void)
{
    for (;;) {
        SDL_Event e;
        while (SDL_PollEvent(&e)) {
            if (e.type == SDL_QUIT) { laeuft = 0; return T_MENUE; }
            if (e.type == SDL_KEYDOWN) {
                int t = taste_von_sdl(e.key.keysym.sym);
                if (t) return t;
            }
        }
        if (fern_pos < fern_anzahl) return fern_puffer[fern_pos++];
        FILE *f = fopen("/tmp/daveos_tasten", "r");
        if (f) {
            char w[32];
            fern_anzahl = fern_pos = 0;
            while (fern_anzahl < 64 && fscanf(f, "%31s", w) == 1) {
                int t = taste_von_name(w);
                if (t) fern_puffer[fern_anzahl++] = t;
            }
            fclose(f);
            unlink("/tmp/daveos_tasten");
            continue;
        }
        if (access("/tmp/daveos_foto", F_OK) == 0) {
            char p[512];
            snprintf(p, sizeof p, "%s/../foto.bmp", ui_ordner);
            unlink("/tmp/daveos_foto");
            if (modal_bild) modal_bild();
            grafik_foto(p);
        }
        if (!laeuft) return T_MENUE;
        jb_tick();
        SDL_Delay(15);
    }
}

/* Fußzeile mit Tastenhilfe */
static void tastenhilfe(int x, int y, int w, const char *t)
{
    char kurz[300];
    text(f_klein, text_kuerzen(f_klein, t, w, kurz, sizeof kurz), x, y, F_GRAU_DUNKEL, LINKS);
}

/* --- Bildschirmtastatur ---------------------------------------------------- */
static const char *const TAST_KLEIN[4][11] = {
    {"1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "ß"},
    {"q", "w", "e", "r", "t", "z", "u", "i", "o", "p", "ü"},
    {"a", "s", "d", "f", "g", "h", "j", "k", "l", "ö", "ä"},
    {"⇧", "y", "x", "c", "v", "b", "n", "m", "-", ".", "←"}};
static const char *const TAST_GROSS[4][11] = {
    {"!", "\"", "§", "$", "%", "&", "/", "(", ")", "=", "?"},
    {"Q", "W", "E", "R", "T", "Z", "U", "I", "O", "P", "Ü"},
    {"A", "S", "D", "F", "G", "H", "J", "K", "L", "Ö", "Ä"},
    {"⇧", "Y", "X", "C", "V", "B", "N", "M", "_", ":", "←"}};
static const char *const TAST_ZEICHEN[4][11] = {
    {"1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "@"},
    {"!", "?", "#", "+", "*", "'", "\"", "&", "%", "$", "€"},
    {"(", ")", "[", "]", "{", "}", "<", ">", "=", "/", "\\"},
    {"⇧", ",", ";", ":", "_", "~", "|", "^", "`", "°", "←"}};
#define TK_W 50
#define TK_H 38
#define TK_X0 25
#define TK_Y0 178

typedef struct {
    const char *titel, *frage;
    char *puf;
    size_t max;
    int zeichen, umschalt, r, s;      /* umschalt: 0 klein, 1 ein Buchstabe groß, 2 fest groß */
} Eingabe;
static Eingabe *ein;

static void eingabe_zeichnen(void)
{
    schreibtisch();
    int x = 10, y = 12, w = BREITE - 20, h = HOEHE - 24;
    fenster(x, y, w, h, ein->titel);
    text_kasten(f_text, ein->frage, x + 22, y + 44, w - 44, 2, 0, F_GRAU_HELL);
    /* Eingabefeld: zeigt das Ende, wenn der Text zu lang wird */
    rund(x + 20, y + 92, w - 40, 44, 6, F_GRAU_HELL, 255);
    const char *p = ein->puf;
    while (*p && text_breite(f_fett_gross, p) > w - 80) { p++; while ((*p & 0xC0) == 0x80) p++; }
    int tb = *p ? text(f_fett_gross, p, x + 34, y + 101, F_SCHWARZ, LINKS) : 0;
    rechteck(x + 36 + tb, y + 100, 3, 28, F_ORANGE, 255);
    const char *const (*seite)[11] = ein->zeichen ? TAST_ZEICHEN : ein->umschalt ? TAST_GROSS : TAST_KLEIN;
    for (int r = 0; r < 5; r++) {
        for (int s = 0; s < 11; s++) {
            int breite = 1;
            const char *l;
            if (r < 4) l = seite[r][s];
            else if (s == 0) { l = ein->zeichen ? "ABC" : "123"; breite = 2; }
            else if (s == 2) { l = T("Leerzeichen"); breite = 7; }
            else if (s == 9) { l = "OK"; breite = 2; }
            else continue;
            int kx = TK_X0 + s * (TK_W + 4), ky = TK_Y0 + r * (TK_H + 4), kw = breite * (TK_W + 4) - 4;
            int an = r == ein->r && (r < 4 ? s == ein->s : ein->s >= s && ein->s < s + breite);
            int sonder = r == 4 || (r == 3 && (s == 0 || s == 10) && !ein->zeichen) || (r == 3 && s == 10);
            Farbe hg = an ? F_ORANGE : (r == 3 && s == 0 && ein->umschalt && !ein->zeichen) ? F_GELB
                     : (r == 4 && s == 9) ? F_PETROL : sonder ? F_GRAU_DUNKEL : F_GRAU;
            rund(kx + 2, ky + 3, kw, TK_H, 5, F_SCHWARZ, 110);
            rund(kx, ky, kw, TK_H, 5, hg, 255);
            TTF_Font *sf = r == 4 ? f_fett : f_fett_gross;
            Farbe vf = an || (r == 4 && s == 9) ? F_WEISS : sonder ? F_GRAU_HELL : F_SCHWARZ;
            if (r == 3 && s == 0 && ein->umschalt == 2 && !ein->zeichen) rechteck(kx + 14, ky + 30, kw - 28, 3, F_SCHWARZ, 255);
            text(sf, l, kx + kw / 2, ky + TK_H / 2 - TTF_FontHeight(sf) / 2, vf, MITTE);
        }
    }
    tastenhilfe(x + 22, y + h - 22, w - 44,
                T("A tippen · B löschen · X groß/klein · Y Leerzeichen · Start fertig · Select abbrechen"));
}

static void eingabe_anhaengen(const char *z)
{
    size_t n = strlen(ein->puf), m = strlen(z);
    if (n + m + 1 > ein->max) return;
    memcpy(ein->puf + n, z, m + 1);
    if (ein->umschalt == 1) ein->umschalt = 0;
}

static void eingabe_loeschen(void)
{
    size_t n = strlen(ein->puf);
    while (n > 0 && (ein->puf[n - 1] & 0xC0) == 0x80) n--;      /* ganzes UTF-8-Zeichen */
    if (n > 0) n--;
    ein->puf[n] = 0;
}

/* Text eingeben. gross_anfang: erster Buchstabe groß (Namen). Rückgabe 1 = OK, 0 = abgebrochen
   (puf bleibt dann unverändert). */
static int eingabe(const char *titel, const char *frage, char *puf, size_t max, int gross_anfang)
{
    char alt[256];
    kopiere(alt, sizeof alt, puf);
    Eingabe e = {titel, frage, puf, max, 0, gross_anfang && !puf[0] ? 1 : 0, 1, 0};
    Eingabe *vorher = ein;
    void (*bild_vorher)(void) = modal_bild;
    ein = &e;
    modal_bild = eingabe_zeichnen;
    int ergebnis = -1;
    while (ergebnis < 0) {
        eingabe_zeichnen();
        grafik_zeigen();
        int t = modal_taste();
        switch (t) {
        case T_HOCH: e.r = (e.r + 4) % 5; break;
        case T_RUNTER: e.r = (e.r + 1) % 5; break;
        case T_LINKS:
            if (e.r == 4) e.s = e.s >= 9 ? 2 : e.s >= 2 ? 0 : 9;
            else e.s = (e.s + 10) % 11;
            break;
        case T_RECHTS:
            if (e.r == 4) e.s = e.s < 2 ? 2 : e.s < 9 ? 9 : 0;
            else e.s = (e.s + 1) % 11;
            break;
        case T_B: eingabe_loeschen(); break;
        case T_X: e.umschalt = (e.umschalt + 1) % 3; break;
        case T_Y: eingabe_anhaengen(" "); break;
        case T_START: ergebnis = 1; break;
        case T_SELECT: case T_MENUE: ergebnis = 0; break;
        case T_A:
            if (e.r == 4) {
                if (e.s < 2) e.zeichen = !e.zeichen;
                else if (e.s < 9) eingabe_anhaengen(" ");
                else ergebnis = 1;
            } else if (e.r == 3 && e.s == 10) eingabe_loeschen();
            else if (e.r == 3 && e.s == 0 && !e.zeichen) e.umschalt = (e.umschalt + 1) % 3;
            else {
                const char *const (*seite)[11] = e.zeichen ? TAST_ZEICHEN : e.umschalt ? TAST_GROSS : TAST_KLEIN;
                eingabe_anhaengen(seite[e.r][e.s]);
            }
            break;
        }
    }
    if (!ergebnis) kopiere(puf, max, alt);
    ein = vorher;
    modal_bild = bild_vorher;
    neu_zeichnen = 1;
    return ergebnis;
}

/* --- Auswahl-Liste und Hinweis-Fenster ------------------------------------- */
typedef struct {
    const char *titel, *frage;
    const char **eintraege, **rechts;
    int anzahl, wahl, ab;
} Auswahl;
static Auswahl *aw;
#define AW_ZEILE 34
#define AW_SICHTBAR 8

static void auswahl_zeichnen(void)
{
    schreibtisch();
    int x = 50, y = 24, w = BREITE - 100, h = HOEHE - 48;
    fenster(x, y, w, h, aw->titel);
    int zeilen = aw->frage && aw->frage[0] ? text_kasten(f_text, aw->frage, x + 22, y + 44, w - 44, 3, 0, F_GRAU_HELL) : 0;
    if (zeilen > 3) zeilen = 3;
    int ly = y + 50 + zeilen * TTF_FontLineSkip(f_text);
    int sichtbar = (y + h - 40 - ly) / AW_ZEILE;
    if (aw->wahl < aw->ab) aw->ab = aw->wahl;
    if (aw->wahl >= aw->ab + sichtbar) aw->ab = aw->wahl - sichtbar + 1;
    char kurz[200];
    for (int i = aw->ab; i < aw->anzahl && i < aw->ab + sichtbar; i++) {
        int zy = ly + (i - aw->ab) * AW_ZEILE, an = i == aw->wahl;
        rund(x + 18, zy, w - 36, AW_ZEILE - 4, 5, an ? F_ORANGE : F_TIEF, 255);
        if (!an) rund_rahmen(x + 18, zy, w - 36, AW_ZEILE - 4, 5, 1, F_PETROL, 255);
        int rb = aw->rechts && aw->rechts[i] ? text_breite(f_klein, aw->rechts[i]) + 16 : 0;
        text(f_fett, text_kuerzen(f_fett, aw->eintraege[i], w - 70 - rb, kurz, sizeof kurz), x + 32, zy + 7,
             an ? F_WEISS : F_GRAU_HELL, LINKS);
        if (rb) text(f_klein, aw->rechts[i], x + w - 32, zy + 9, an ? F_WEISS : F_GRAU, RECHTS);
    }
    if (aw->ab > 0) text(f_fett, "▲", x + w - 30, ly - 18, F_GELB, MITTE);
    if (aw->ab + sichtbar < aw->anzahl) text(f_fett, "▼", x + w - 30, ly + sichtbar * AW_ZEILE - 4, F_GELB, MITTE);
    tastenhilfe(x + 22, y + h - 24, w - 44, T("A wählen · B zurück"));
}

/* Rückgabe: gewählter Eintrag oder -1 (B / Select) */
static int auswahl(const char *titel, const char *frage, const char **eintraege, const char **rechts,
                   int anzahl, int start)
{
    Auswahl a = {titel, frage, eintraege, rechts, anzahl, start >= 0 && start < anzahl ? start : 0, 0};
    Auswahl *vorher = aw;
    void (*bild_vorher)(void) = modal_bild;
    aw = &a;
    modal_bild = auswahl_zeichnen;
    int ergebnis = -2;
    while (ergebnis == -2) {
        auswahl_zeichnen();
        grafik_zeigen();
        int t = modal_taste();
        if (t == T_HOCH) a.wahl = (a.wahl + a.anzahl - 1) % a.anzahl;
        else if (t == T_RUNTER) a.wahl = (a.wahl + 1) % a.anzahl;
        else if (t == T_L) a.wahl = a.wahl > 6 ? a.wahl - 6 : 0;
        else if (t == T_R) a.wahl = a.wahl + 6 < a.anzahl ? a.wahl + 6 : a.anzahl - 1;
        else if (t == T_A || t == T_START) ergebnis = a.wahl;
        else if (t == T_B || t == T_SELECT || t == T_MENUE) ergebnis = -1;
    }
    aw = vorher;
    modal_bild = bild_vorher;
    neu_zeichnen = 1;
    return ergebnis;
}

/* Fenster mit Text und einem Knopf. Rückgabe 1 = A/Start, 0 = B */
static const char *hw_titel, *hw_text, *hw_knopf;
static void hinweis_zeichnen(void)
{
    schreibtisch();
    int x = 50, y = 40, w = BREITE - 100, h = HOEHE - 80;
    fenster(x, y, w, h, hw_titel);
    text_kasten(f_text, hw_text, x + 24, y + 50, w - 48, (h - 110) / TTF_FontLineSkip(f_text), 0, F_GRAU_HELL);
    if (hw_knopf) {
        int kw = text_breite(f_fett, hw_knopf) + 40;
        knopf(x + w - 24 - kw, y + h - 46, kw, hw_knopf, 1, 1);
    }
}
static int hinweis(const char *titel, const char *t, const char *knopf_text)
{
    hw_titel = titel; hw_text = t; hw_knopf = knopf_text;
    void (*bild_vorher)(void) = modal_bild;
    modal_bild = hinweis_zeichnen;
    int ergebnis = -1;
    while (ergebnis < 0) {
        hinweis_zeichnen();
        grafik_zeigen();
        int k = modal_taste();
        if (k == T_A || k == T_START) ergebnis = 1;
        else if (k == T_B || k == T_SELECT || k == T_MENUE) ergebnis = 0;
    }
    modal_bild = bild_vorher;
    neu_zeichnen = 1;
    return ergebnis;
}
/* Nur anzeigen (vor einer längeren Arbeit) */
static void bitte_warten(const char *titel, const char *t)
{
    hw_titel = titel; hw_text = t; hw_knopf = NULL;
    hinweis_zeichnen();
    grafik_zeigen();
}

/* --- Einstellungen am Server ----------------------------------------------- */
static void einstellung_senden(const char *schluessel, const char *wert_json)
{
    char json[300];
    snprintf(json, sizeof json, "{\"%s\": %s}", schluessel, wert_json);
    free(netz_senden("/api/einstellungen", json, NULL, 5));
}

static void einstellung_lesen(const char *schluessel, char *ziel, size_t groesse)
{
    char *t = netz_holen("/api/einstellungen", NULL, NULL, 5);
    JWert *e = json_lesen(t);
    free(t);
    kopiere(ziel, groesse, json_text(e, schluessel, ""));
    json_frei(e);
}

static void sprache_setzen(int en)
{
    englisch = en;
    einstellung_senden("sprache", en ? "\"en\"" : "\"de\"");
    pthread_mutex_lock(&sperre);
    kopiere(filter[0], sizeof filter[0], T("Weiterspielen"));
    kopiere(filter[1], sizeof filter[1], T("Alle"));
    pthread_mutex_unlock(&sperre);
}

static int sprache_waehlen(const char *titel)
{
    const char *e[] = {"Deutsch", "English"};
    int w = auswahl(titel, T("Schön, dass du da bist! Wähle zuerst deine Sprache."), e, NULL, 2, englisch);
    if (w < 0) return 0;
    sprache_setzen(w == 1);
    return 1;
}

static int name_eingeben(void)
{
    char name[64];
    einstellung_lesen("name", name, sizeof name);
    for (;;) {
        if (!eingabe(T("Dein Name"), T("Wie heißt du? So begrüßt dich die Dave Box – und so sehen dich deine Freunde im Netz."),
                     name, 25, 1))
            return 0;
        char *a = name;
        while (*a == ' ') a++;
        memmove(name, a, strlen(a) + 1);
        for (size_t n = strlen(name); n > 0 && name[n - 1] == ' '; n--) name[n - 1] = 0;
        if (name[0]) break;
        hinweis(T("Dein Name"), T("Bitte gib einen Namen ein – ein Spitzname reicht."), "OK");
    }
    char nj[100];
    netz_json_text(nj, sizeof nj, name);
    einstellung_senden("name", nj);
    kopiere(mein_name, sizeof mein_name, name);
    return 1;
}

/* WLAN: zeigt die Verbindung, sucht Netze, fragt das Kennwort. Rückgabe 1 = weiter, 0 = zurück */
static int wlan_einrichten(int im_assistenten)
{
    bitte_warten("WLAN", T("Ich sehe nach, ob das WLAN verbunden ist …"));
    char *t = netz_holen("/api/miyoo/wlan", NULL, NULL, 10);
    JWert *st = json_lesen(t);
    free(t);
    int verbunden = json_wahr(st, "verbunden");
    char ssid_jetzt[80];
    kopiere(ssid_jetzt, sizeof ssid_jetzt, json_text(st, "ssid", ""));
    json_frei(st);
    if (verbunden) {
        char frage[200];
        snprintf(frage, sizeof frage, T("Du bist mit „%s“ verbunden."), ssid_jetzt);
        const char *e[] = {im_assistenten ? T("Weiter") : T("So lassen"), T("Anderes WLAN wählen")};
        int w = auswahl("WLAN", frage, e, NULL, 2, 0);
        if (w < 0) return 0;
        if (w == 0) return 1;
    }
    for (;;) {
        bitte_warten("WLAN", T("Ich suche WLAN-Netze …"));
        t = netz_holen("/api/miyoo/wlan?suchen=1", NULL, NULL, 25);
        JWert *d = json_lesen(t);
        free(t);
        JWert *netze = json_feld(d, "netze");
        int n = 0;
        const char *namen[40], *rechts[40];
        int gesichert[40];
        char rechts_puf[40][48];
        for (JWert *e = netze ? netze->kind : NULL; e && n < 37; e = e->naechstes) {
            namen[n] = json_text(e, "ssid", "?");
            gesichert[n] = json_wahr(e, "gesichert");
            int st4 = (int)json_zahl(e, "staerke", 0);
            static const char *balken[] = {"▁", "▁▃", "▁▃▅", "▁▃▅▇", "▁▃▅▇"};
            snprintf(rechts_puf[n], sizeof rechts_puf[n], "%s  %s", gesichert[n] ? T("gesichert") : T("offen"),
                     balken[st4 < 0 ? 0 : st4 > 4 ? 4 : st4]);
            rechts[n] = rechts_puf[n];
            n++;
        }
        int neu_suchen = n, ohne = -1;
        namen[n] = T("↻ Neu suchen"); rechts[n++] = NULL;
        if (im_assistenten) { ohne = n; namen[n] = T("Ohne WLAN weiter"); rechts[n++] = NULL; }
        int w = auswahl("WLAN", neu_suchen ? T("Wähle dein WLAN:") : T("Ich finde gerade kein WLAN."), namen, rechts, n, 0);
        if (w < 0) { json_frei(d); return 0; }
        if (w == ohne) { json_frei(d); return 1; }
        if (w == neu_suchen) { json_frei(d); continue; }
        char ssid[80], kennwort[80] = "";
        kopiere(ssid, sizeof ssid, namen[w]);
        int mit_kennwort = gesichert[w];
        json_frei(d);
        if (mit_kennwort) {
            char frage[200];
            snprintf(frage, sizeof frage, T("Kennwort für „%s“:"), ssid);
            if (!eingabe(T("WLAN-Kennwort"), frage, kennwort, 64, 0)) continue;
        }
        char meldung_t[200];
        snprintf(meldung_t, sizeof meldung_t, T("Ich verbinde mit „%s“ … das dauert bis zu 30 Sekunden."), ssid);
        bitte_warten("WLAN", meldung_t);
        char sj[200], kj[200], json[420];
        netz_json_text(sj, sizeof sj, ssid);
        netz_json_text(kj, sizeof kj, kennwort);
        snprintf(json, sizeof json, "{\"ssid\": %s, \"kennwort\": %s}", sj, kj);
        int status = 0;
        t = netz_senden("/api/miyoo/wlan", json, &status, 60);
        JWert *a = json_lesen(t);
        free(t);
        const char *fehler = json_text(a, "fehler", NULL);
        if (status == 200 && !fehler && json_wahr(a, "verbunden")) {
            json_frei(a);
            snprintf(meldung_t, sizeof meldung_t, T("Verbunden mit „%s“."), ssid);
            hinweis("WLAN", meldung_t, T("Weiter"));
            return 1;
        }
        hinweis("WLAN", fehler ? fehler : T("Die Verbindung klappte nicht – stimmt das Kennwort?"), T("Nochmal"));
        json_frei(a);
    }
}

/* Ersteinrichtung: Sprache, Name, WLAN, Tastenübersicht */
static void ersteinrichtung(void)
{
    int schritt = 0;
    while (laeuft && schritt < 4) {
        char titel[96];
        snprintf(titel, sizeof titel, T("Einrichtung · Schritt %d von 4"), schritt + 1);
        int ok;
        if (schritt == 0) ok = sprache_waehlen(T("Willkommen bei Dave OS!"));
        else if (schritt == 1) ok = name_eingeben();
        else if (schritt == 2) ok = wlan_einrichten(1);
        else {
            char t[900];
            snprintf(t, sizeof t, T("Alles bereit, %s!\n\nSo bedienst du die Dave Box:\n"
                                    "Steuerkreuz – Spiel aussuchen · A – Packung ansehen · Start – sofort spielen\n"
                                    "L / R – Gruppe wechseln · L2 / R2 – blättern · Select – Dave-Menü\n\n"
                                    "Im Spiel: Select + Start beendet · Select + R Tastatur · Select + L Maus"),
                     mein_name[0] ? mein_name : "");
            ok = hinweis(titel, t, T("Los geht’s!"));
        }
        schritt = ok ? schritt + 1 : schritt > 0 ? schritt - 1 : 0;
    }
    free(netz_senden("/api/ersteinrichtung", "{\"aktion\": \"fertig\"}", NULL, 5));
    neu_zeichnen = 1;
}

static int ersteinrichtung_offen(void)
{
    char *t = netz_holen("/api/ersteinrichtung", NULL, NULL, 10);
    JWert *d = json_lesen(t);
    free(t);
    int offen = json_wahr(d, "offen");
    json_frei(d);
    return offen;
}

/* Dave-Menü → Einstellungen */
#include "funktionen.c"
#include "hinzufuegen.c"
#include "sehen_freunde.c"
#include "jukebox.c"

static void einstellungen_fenster(void)
{
    int wahl = 0;
    for (;;) {
        char name_z[80];
        snprintf(name_z, sizeof name_z, "%s", mein_name[0] ? mein_name : "—");
        const char *e[] = {T("Ton & Musik"), T("Sprache"), T("Dein Name"), "WLAN", T("Nach Updates suchen"),
                           T("Ersteinrichtung wiederholen"), T("Neu starten")};
        const char *r[] = {NULL, englisch ? "English" : "Deutsch", name_z, NULL, version[0] ? version : NULL, NULL, NULL};
        wahl = auswahl(T("Einstellungen"), NULL, e, r, 7, wahl);
        if (wahl < 0) return;
        if (wahl == 0) ton_fenster();
        else if (wahl == 1) sprache_waehlen(T("Sprache"));
        else if (wahl == 2) name_eingeben();
        else if (wahl == 3) wlan_einrichten(0);
        else if (wahl == 4) updates_fenster();
        else if (wahl == 5) ersteinrichtung();
        else { const char *jn[] = {T("Nein"), T("Ja, neu starten")};
               if (auswahl(T("Neu starten"), T("Die Dave Box jetzt neu starten?"), jn, NULL, 2, 0) == 1) { neustart(); return; } }
    }
}

/* --- Bedienung ----------------------------------------------------------- */
static int select_gedrueckt, start_gedrueckt;

static void taste(int t)
{
    neu_zeichnen = 1;
    if (frage_offen) {
        if (t == T_LINKS || t == T_RECHTS) frage_ja = !frage_ja;
        else if (t == T_B) frage_offen = 0;
        else if (t == T_A || t == T_START) {
            frage_offen = 0;
            if (frage_ja && frage_aktion) frage_aktion();
        }
        return;
    }
    if (menue_offen) {
        if (t == T_HOCH) menue_wahl = (menue_wahl + MENUE_ANZAHL - 1) % MENUE_ANZAHL;
        else if (t == T_RUNTER) menue_wahl = (menue_wahl + 1) % MENUE_ANZAHL;
        else if (t == T_B || t == T_SELECT || t == T_MENUE) menue_offen = 0;
        else if (t == T_A || t == T_START) {
            const char *n = menue[menue_wahl].name;
            menue_offen = 0;
            if (!strcmp(n, "Alle Spiele")) { filter_wahl = 1; pthread_mutex_lock(&sperre); sichtbar_neu(); pthread_mutex_unlock(&sperre); wahl = 0; }
            else if (!strcmp(n, "Einstellungen")) einstellungen_fenster();
            else if (!strcmp(n, "Spiel hinzufügen")) spiel_hinzufuegen_fenster();
            else if (!strcmp(n, "Spiele aus dem Internet")) internet_fenster();
            else if (!strcmp(n, "Ausschalten")) frage(T("Die Dave Box jetzt ausschalten?"), ausschalten);
            else if (!strcmp(n, "Über")) ueber_fenster();
            else if (!strcmp(n, "Demoszene")) demoszene_fenster();
            else if (!strcmp(n, "DOS-Musik")) jukebox_fenster();
            else if (!strcmp(n, "Nachrichten")) nachrichten_fenster();
            else if (!strcmp(n, "KI-Assistent")) ki_fenster();
            else if (!strcmp(n, "LAN-Party")) lan_fenster();
            else if (!strcmp(n, "Sprechfunk")) sprechfunk_fenster();
            else if (!strcmp(n, "Freunde schauen zu")) zuschauen_fenster();
            else {
                char m[160];
                snprintf(m, sizeof m, T("„%s“ kommt in einem der nächsten Schritte."), T(n));
                melde(m);
            }
        }
        return;
    }
    if (info.offen) {
        if (t == T_LINKS && info.knopf > 0) info.knopf--;
        else if (t == T_RECHTS && info.knopf < 3) info.knopf++;
        else if (t == T_HOCH && info.ab > 0) info.ab--;
        else if (t == T_RUNTER && info.ab < info.zeilen - info.sichtbar) info.ab++;
        else if (t == T_L) info.ab = info.ab > 6 ? info.ab - 6 : 0;
        else if (t == T_R) {
            int ende = info.zeilen - info.sichtbar > 0 ? info.zeilen - info.sichtbar : 0;
            info.ab = info.ab + 6 < ende ? info.ab + 6 : ende;
        }
        else if (t == T_B || (t == T_A && info.knopf == 3)) info_schliessen();
        else if (t == T_START || (t == T_A && info.knopf == 0)) {
            char id[64];
            kopiere(id, sizeof id, info.id);
            info_schliessen();
            spiel_starten(id);
        } else if (t == T_A && info.knopf == 1) {
            char id[64], name[160];
            kopiere(id, sizeof id, info.id); kopiere(name, sizeof name, info.name);
            handbuch_zeigen(id, name);
        } else if (t == T_A && info.knopf == 2) {
            char id[64];
            kopiere(id, sizeof id, info.id);
            spiel_mehr(id);
        } else if (t == T_Y) {
            char id[64];
            kopiere(id, sizeof id, info.id);
            technik_zeigen(id);
        }
        return;
    }
    int seite = wahl / PRO_SEITE, spalte = (wahl % PRO_SEITE) % SPALTEN, reihe = (wahl % PRO_SEITE) / SPALTEN;
    switch (t) {
    case T_RECHTS:
        if (wahl + 1 < anzahl_sichtbar) wahl++;
        break;
    case T_LINKS:
        if (wahl > 0) wahl--;
        break;
    case T_RUNTER:
        if (reihe < REIHEN - 1 && wahl + SPALTEN < anzahl_sichtbar) wahl += SPALTEN;
        else if (reihe < REIHEN - 1 && seite * PRO_SEITE + SPALTEN < anzahl_sichtbar) {
            int letzte = seite * PRO_SEITE + PRO_SEITE - 1;      /* letzte Kachel dieser Seite */
            wahl = anzahl_sichtbar - 1 < letzte ? anzahl_sichtbar - 1 : letzte;
        }
        break;
    case T_HOCH:
        if (reihe > 0) wahl -= SPALTEN;
        break;
    case T_L: case T_R:
        filter_wahl = (filter_wahl + (t == T_R ? 1 : anzahl_filter - 1)) % anzahl_filter;
        pthread_mutex_lock(&sperre);
        sichtbar_neu();
        pthread_mutex_unlock(&sperre);
        wahl = 0;
        break;
    case T_L2:
        wahl = seite > 0 ? (seite - 1) * PRO_SEITE + spalte : wahl;
        break;
    case T_R2:
        if ((seite + 1) * PRO_SEITE < anzahl_sichtbar) {
            wahl = (seite + 1) * PRO_SEITE + spalte;
            if (wahl >= anzahl_sichtbar) wahl = anzahl_sichtbar - 1;
        }
        break;
    case T_SELECT: case T_MENUE:
        menue_offen = 1;
        menue_wahl = 0;
        break;
    case T_A: case T_START:
        if (wahl < anzahl_sichtbar) {
            int k = sichtbar[wahl];
            if (k < 0) spiel_hinzufuegen_fenster();
            else if (t == T_A) info_oeffnen(&spiele[k]);
            else spiel_starten(spiele[k].id);
        }
        break;
    }
}

/* Fernbedienung zum Testen: Tastennamen in /tmp/daveos_tasten, Bildschirmfoto mit /tmp/daveos_foto */
static void fernbedienung(const char *ordner)
{
    FILE *f = fopen("/tmp/daveos_tasten", "r");
    if (f) {
        /* erst alles lesen und die Datei löschen: öffnet eine Taste ein Fenster, holt sich
           dieses die restlichen Tasten aus demselben Puffer (sonst kämen sie doppelt) */
        char w[32];
        fern_anzahl = fern_pos = 0;
        while (fern_anzahl < 64 && fscanf(f, "%31s", w) == 1) {
            int t = taste_von_name(w);
            if (t) fern_puffer[fern_anzahl++] = t;
        }
        fclose(f);
        unlink("/tmp/daveos_tasten");
        while (fern_pos < fern_anzahl) taste(fern_puffer[fern_pos++]);
    }
    if (access("/tmp/daveos_foto", F_OK) == 0) {
        char p[512];
        snprintf(p, sizeof p, "%s/../foto.bmp", ordner);
        unlink("/tmp/daveos_foto");
        schreibtisch();
        if (info.offen) info_zeichnen();
        if (menue_offen) menue_zeichnen();
        grafik_foto(p);
    }
}

static void warten_auf_server(void)
{
    for (int i = 0; i < 600; i++) {
        SDL_FillRect(leinwand, NULL, 0);
        verlauf(0, 0, BREITE, HOEHE, F_TIEF, F_NACHT, 255);
        text(f_titel, "Dave Box", BREITE / 2, 160, F_GELB, MITTE);
        text(f_text, T("startet …"), BREITE / 2, 250, F_GRAU, MITTE);
        int punkte = (i / 3) % 4;
        for (int p = 0; p < 3; p++) kreis(BREITE / 2 - 20 + p * 20, 300, 5, p < punkte ? F_ORANGE : F_PETROL, 255);
        grafik_zeigen();
        int st = 0;
        char *t = netz_holen("/api/status", NULL, &st, 2);
        free(t);
        if (st == 200) return;
        usleep(200000);
    }
}

int main(int argc, char **argv)
{
    const char *ordner = argc > 1 ? argv[1] : ".";
    signal(SIGPIPE, SIG_IGN);
    if (SDL_Init(SDL_INIT_VIDEO) < 0) { fprintf(stderr, "SDL: %s\n", SDL_GetError()); return 1; }
    SDL_ShowCursor(0);
    if (!grafik_start()) { fprintf(stderr, "Bildschirm: %s\n", SDL_GetError()); return 1; }
    TTF_Init();
    f_text = schrift(ordner, "DejaVuSans.ttf", 15);
    f_klein = schrift(ordner, "DejaVuSans.ttf", 12);
    f_fett = schrift(ordner, "DejaVuSans-Bold.ttf", 14);
    f_fett_gross = schrift(ordner, "DejaVuSans-Bold.ttf", 20);
    f_marker = schrift(ordner, "PermanentMarker.ttf", 26);
    f_titel = schrift(ordner, "PermanentMarker.ttf", 64);
    f_lauf = schrift(ordner, "DejaVuSansMono-Bold.ttf", 15);
    f_mono = schrift(ordner, "DejaVuSansMono-Bold.ttf", 13);

    ui_ordner = ordner;
    warten_auf_server();
    {   /* Sprache und Name aus den Einstellungen */
        char *t = netz_holen("/api/einstellungen", NULL, NULL, 5);
        JWert *e = json_lesen(t);
        free(t);
        englisch = !strcmp(json_text(e, "sprache", "de"), "en");
        kopiere(mein_name, sizeof mein_name, json_text(e, "name", ""));
        json_frei(e);
    }
    hintergrund_bauen();
    for (int versuch = 0; !spiele_laden() && versuch < 30; versuch++) {
        SDL_BlitSurface(hintergrund, NULL, leinwand, NULL);
        text(f_text, T("Die Spieleliste lädt noch …"), BREITE / 2, HOEHE / 2, F_GRAU, MITTE);
        grafik_zeigen();
        sleep(2);
    }
    if (getenv("DAVEUI_CD_PROBE")) { cd_probe(getenv("DAVEUI_CD_PROBE")); return 0; }
    status_holen(NULL);
    srand(time(NULL));
    musik_an();
    pthread_t lader, titel, waechter;
    pthread_create(&titel, NULL, titel_holer, NULL);
    pthread_create(&waechter, NULL, status_waechter, NULL);
    pthread_create(&lader, NULL, cover_lader, NULL);
    if (ersteinrichtung_offen()) ersteinrichtung();

    Uint32 letzte_minute = 0, letzter_lauf = 0, letzter_akku = 0;
    int akku_alt = -2, laedt_alt = -1;
    while (laeuft) {
        SDL_Event e;
        while (SDL_PollEvent(&e)) {
            if (e.type == SDL_QUIT) laeuft = 0;
            if (e.type == SDL_KEYDOWN || e.type == SDL_KEYUP) {
                int t = taste_von_sdl(e.key.keysym.sym), unten = e.type == SDL_KEYDOWN;
                if (t == T_SELECT) select_gedrueckt = unten;
                if (t == T_START) start_gedrueckt = unten;
                if (select_gedrueckt && start_gedrueckt) laeuft = 0;   /* Notausgang */
                else if (unten && t) taste(t);
            }
        }
        fernbedienung(ordner);
        jb_tick();                                   /* DOS-Musik: nächster Titel */
        Uint32 jetzt = SDL_GetTicks();
        if (spiel_von_aussen) {          /* z. B. vom Handy gestartet: Bildschirm freigeben */
            spiel_von_aussen = 0;
            spiel_abwarten();
        }
        if (time(NULL) / 60 != letzte_minute) { letzte_minute = time(NULL) / 60; neu_zeichnen = 1; }
        if (jetzt - letzter_akku > 2000) {           /* Kabel ein/aus: Akkuanzeige gleich neu */
            int a, l;
            akku_lesen(&a, &l);
            if (a != akku_alt || l != laedt_alt) { akku_alt = a; laedt_alt = l; neu_zeichnen = 1; }
            letzter_akku = jetzt;
        }
        if (meldung_bis && jetzt > meldung_bis) { meldung_bis = 0; neu_zeichnen = 1; }
        if (neu_zeichnen) {
            neu_zeichnen = 0;
            schreibtisch();
            if (info.offen) info_zeichnen();
            if (menue_offen) menue_zeichnen();
            if (frage_offen) frage_zeichnen();
            if (meldung_bis) {
                int w = text_breite(f_text, meldung) + 40;
                if (w > BREITE - 20) w = BREITE - 20;
                char kurz[300];
                rund((BREITE - w) / 2, HOEHE - 96, w, 40, 8, F_SCHWARZ, 220);
                rund_rahmen((BREITE - w) / 2, HOEHE - 96, w, 40, 8, 2, F_ORANGE, 255);
                text(f_text, text_kuerzen(f_text, meldung, w - 30, kurz, sizeof kurz), BREITE / 2, HOEHE - 86,
                     F_WEISS, MITTE);
            }
            grafik_zeigen();
            letzter_lauf = SDL_GetTicks();
        } else if (!info.offen && !menue_offen && !frage_offen && !meldung_bis && jetzt - letzter_lauf >= 50) {
            /* nur der Lauftext bewegt sich: nur sein Streifen wird neu ausgegeben (20 Bilder/s) */
            letzter_lauf = jetzt;
            if (lauf_zeichnen()) grafik_zeigen_streifen(HOEHE - 33, 28);
        }
        SDL_Delay(16);
    }
    laeuft = 0;
    musik_aus();
    pthread_join(lader, NULL);
    pthread_join(titel, NULL);
    pthread_join(waechter, NULL);
    TTF_Quit();
    SDL_Quit();
    return 0;
}
