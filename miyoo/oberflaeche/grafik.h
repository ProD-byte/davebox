/* Zeichnen für Dave OS: Formen, Text, Bilder, 180°-Ausgabe (Teil der Dave Box, GPL-3.0) */
#ifndef DAVE_GRAFIK_H
#define DAVE_GRAFIK_H
#include <SDL/SDL.h>
#include <SDL/SDL_ttf.h>

#define BREITE 640
#define HOEHE 480

typedef struct { Uint8 r, g, b; } Farbe;
#define FARBE(hex) ((Farbe){((hex) >> 16) & 255, ((hex) >> 8) & 255, (hex) & 255})

/* Farben der Dave Box (web/style.css) */
#define F_NACHT     FARBE(0x0b1626)
#define F_TIEF      FARBE(0x10263d)
#define F_PETROL    FARBE(0x14506a)
#define F_ORANGE    FARBE(0xff8a1f)
#define F_ROT       FARBE(0xe2462b)
#define F_GELB      FARBE(0xffd23f)
#define F_GRAU      FARBE(0xd8d2c4)
#define F_GRAU_HELL FARBE(0xf4f0e6)
#define F_GRAU_DUNKEL FARBE(0x8b8475)
#define F_SCHWARZ   FARBE(0x1b1a17)
#define F_WEISS     FARBE(0xffffff)

enum { LINKS, MITTE, RECHTS };

extern SDL_Surface *leinwand;   /* hierhin wird gezeichnet (aufrecht) */

int  grafik_start(void);
void grafik_ende(void);
void grafik_zeigen(void);                       /* Leinwand gedreht auf den Bildschirm */
void grafik_zeigen_streifen(int y, int h);      /* nur diese Zeilen (der Rest ist unverändert) */
int  grafik_foto(const char *pfad);             /* Leinwand als BMP speichern */

void rechteck(int x, int y, int w, int h, Farbe f, int alpha);
void rund(int x, int y, int w, int h, int r, Farbe f, int alpha);
void rund_rahmen(int x, int y, int w, int h, int r, int dicke, Farbe f, int alpha);
void verlauf(int x, int y, int w, int h, Farbe oben, Farbe unten, int alpha);
void verlauf_quer(int x, int y, int w, int h, Farbe links, Farbe rechts, int alpha);
void kreis(int cx, int cy, int r, Farbe f, int alpha);

int  text(TTF_Font *s, const char *t, int x, int y, Farbe f, int ausrichtung);
int  text_breite(TTF_Font *s, const char *t);
/* Text mit Zeilenumbruch in einem Kasten. Ab Zeile "ab" zeichnen, höchstens "zeilen" Zeilen.
   Rückgabe: Gesamtzahl der Zeilen. */
int  text_kasten(TTF_Font *s, const char *t, int x, int y, int w, int zeilen, int ab, Farbe f);
/* Kürzt einen Text mit "…", damit er in w Pixel passt (Ergebnis in puf). */
const char *text_kuerzen(TTF_Font *s, const char *t, int w, char *puf, size_t groesse);

SDL_Surface *bild_aus_speicher(const void *daten, size_t laenge);
SDL_Surface *bild_einpassen(SDL_Surface *quelle, int w, int h);  /* Seitenverhältnis bleibt */
void bild_zeichnen(SDL_Surface *b, int x, int y, int alpha);

#endif
