/* Zeichnen für Dave OS: Formen, Text, Bilder, 180°-Ausgabe (Teil der Dave Box, GPL-3.0) */
#include "grafik.h"
#include <math.h>
#include <string.h>

#define STB_IMAGE_IMPLEMENTATION
#define STBI_ONLY_JPEG
#define STBI_ONLY_PNG
#define STBI_NO_STDIO
#include "fremd/stb_image.h"

SDL_Surface *leinwand;
static SDL_Surface *bildschirm;

int grafik_start(void)
{
    bildschirm = SDL_SetVideoMode(BREITE, HOEHE, 32, SDL_SWSURFACE);
    if (!bildschirm) return 0;
    SDL_PixelFormat *f = bildschirm->format;
    if (leinwand) SDL_FreeSurface(leinwand);      /* nach einem Spiel neu anlegen */
    leinwand = SDL_CreateRGBSurface(SDL_SWSURFACE, BREITE, HOEHE, 32, f->Rmask, f->Gmask, f->Bmask, 0);
    return leinwand != NULL;
}

void grafik_ende(void)
{
    if (leinwand) SDL_FreeSurface(leinwand);
    leinwand = NULL;
}

/* Der Bildschirm ist im Miyoo um 180 Grad gedreht eingebaut. */
static int voll_noch = 2;        /* beide Puffer brauchen erst das ganze Bild */

static void zeilen_kopieren(int y0, int y1)
{
    SDL_LockSurface(bildschirm);
    for (int y = y0; y < y1; y++) {
        Uint32 *q = (Uint32 *)((Uint8 *)leinwand->pixels + y * leinwand->pitch);
        Uint32 *z = (Uint32 *)((Uint8 *)bildschirm->pixels + (HOEHE - 1 - y) * bildschirm->pitch) + (BREITE - 1);
        for (int x = 0; x < BREITE; x++) *z-- = *q++;
    }
    SDL_UnlockSurface(bildschirm);
}

void grafik_zeigen(void)
{
    zeilen_kopieren(0, HOEHE);
    SDL_Flip(bildschirm);
    voll_noch = 0;
}

/* Nur ein Streifen hat sich geändert (Lauftext): spart das Drehen des ganzen Bildes */
void grafik_zeigen_streifen(int y, int h)
{
    if (y < 0) y = 0;
    if (y + h > HOEHE) h = HOEHE - y;
    if (voll_noch > 0) { voll_noch = 0; grafik_zeigen(); voll_noch = 0; return; }
    zeilen_kopieren(y, y + h);
    SDL_UpdateRect(bildschirm, 0, HOEHE - y - h, BREITE, h);    /* gedreht: Streifen liegt gespiegelt */
}

int grafik_foto(const char *pfad) { return SDL_SaveBMP(leinwand, pfad) == 0; }

/* --- Pixel --------------------------------------------------------------- */

static inline Uint32 mischen(Uint32 alt, Farbe f, int a, const SDL_PixelFormat *fm)
{
    if (a >= 255) return SDL_MapRGB((SDL_PixelFormat *)fm, f.r, f.g, f.b);
    Uint8 r = (alt & fm->Rmask) >> fm->Rshift, g = (alt & fm->Gmask) >> fm->Gshift,
          b = (alt & fm->Bmask) >> fm->Bshift;
    r += ((f.r - r) * a) >> 8;
    g += ((f.g - g) * a) >> 8;
    b += ((f.b - b) * a) >> 8;
    return ((Uint32)r << fm->Rshift) | ((Uint32)g << fm->Gshift) | ((Uint32)b << fm->Bshift);
}

static void spanne(int x0, int x1, int y, Farbe f, int alpha)
{
    if (y < 0 || y >= HOEHE) return;
    if (x0 < 0) x0 = 0;
    if (x1 > BREITE) x1 = BREITE;
    if (x0 >= x1 || alpha <= 0) return;
    Uint32 *p = (Uint32 *)((Uint8 *)leinwand->pixels + y * leinwand->pitch);
    const SDL_PixelFormat *fm = leinwand->format;
    if (alpha >= 255) {
        Uint32 c = SDL_MapRGB((SDL_PixelFormat *)fm, f.r, f.g, f.b);
        for (int x = x0; x < x1; x++) p[x] = c;
    } else {
        for (int x = x0; x < x1; x++) p[x] = mischen(p[x], f, alpha, fm);
    }
}

void rechteck(int x, int y, int w, int h, Farbe f, int alpha)
{
    for (int j = y; j < y + h; j++) spanne(x, x + w, j, f, alpha);
}

/* Abstand der Ecke für Zeile j in einem abgerundeten Kasten */
static int einzug(int j, int h, int r)
{
    int d = -1;
    if (j < r) d = r - 1 - j;
    else if (j >= h - r) d = j - (h - r);
    if (d < 0) return 0;
    double rest = (double)r - sqrt((double)r * r - (double)(d + 0.5) * (d + 0.5));
    return (int)(rest + 0.5);
}

void rund(int x, int y, int w, int h, int r, Farbe f, int alpha)
{
    if (r * 2 > h) r = h / 2;
    if (r * 2 > w) r = w / 2;
    for (int j = 0; j < h; j++) {
        int e = einzug(j, h, r);
        spanne(x + e, x + w - e, y + j, f, alpha);
    }
}

void rund_rahmen(int x, int y, int w, int h, int r, int dicke, Farbe f, int alpha)
{
    if (r * 2 > h) r = h / 2;
    for (int j = 0; j < h; j++) {
        int e = einzug(j, h, r);
        if (j < dicke || j >= h - dicke) {
            spanne(x + e, x + w - e, y + j, f, alpha);
            continue;
        }
        int ri = r - dicke > 0 ? r - dicke : 0;
        int ei = (j - dicke >= 0 && j - dicke < h - 2 * dicke) ? einzug(j - dicke, h - 2 * dicke, ri) + dicke : dicke;
        if (ei < e + dicke) ei = e + dicke;
        spanne(x + e, x + ei, y + j, f, alpha);
        spanne(x + w - ei, x + w - e, y + j, f, alpha);
    }
}

void verlauf(int x, int y, int w, int h, Farbe o, Farbe u, int alpha)
{
    for (int j = 0; j < h; j++) {
        int t = h > 1 ? j * 256 / (h - 1) : 0;
        Farbe f = {o.r + ((u.r - o.r) * t >> 8), o.g + ((u.g - o.g) * t >> 8), o.b + ((u.b - o.b) * t >> 8)};
        spanne(x, x + w, y + j, f, alpha);
    }
}

void verlauf_quer(int x, int y, int w, int h, Farbe l, Farbe r, int alpha)
{
    for (int i = 0; i < w; i++) {
        int t = w > 1 ? i * 256 / (w - 1) : 0;
        Farbe f = {l.r + ((r.r - l.r) * t >> 8), l.g + ((r.g - l.g) * t >> 8), l.b + ((r.b - l.b) * t >> 8)};
        rechteck(x + i, y, 1, h, f, alpha);
    }
}

void kreis(int cx, int cy, int r, Farbe f, int alpha)
{
    for (int j = -r; j <= r; j++) {
        int d = (int)(sqrt((double)r * r - (double)j * j) + 0.5);
        spanne(cx - d, cx + d, cy + j, f, alpha);
    }
}

/* --- Text ---------------------------------------------------------------- */

int text_breite(TTF_Font *s, const char *t)
{
    int w = 0, h = 0;
    if (t && *t) TTF_SizeUTF8(s, t, &w, &h);
    return w;
}

int text(TTF_Font *s, const char *t, int x, int y, Farbe f, int ausrichtung)
{
    if (!t || !*t) return 0;
    SDL_Color c = {f.r, f.g, f.b, 0};
    SDL_Surface *b = TTF_RenderUTF8_Blended(s, t, c);
    if (!b) return 0;
    if (ausrichtung == MITTE) x -= b->w / 2;
    else if (ausrichtung == RECHTS) x -= b->w;
    SDL_Rect r = {x, y, 0, 0};
    SDL_BlitSurface(b, NULL, leinwand, &r);
    int w = b->w;
    SDL_FreeSurface(b);
    return w;
}

const char *text_kuerzen(TTF_Font *s, const char *t, int w, char *puf, size_t groesse)
{
    if (text_breite(s, t) <= w) return t;
    size_t n = strlen(t);
    if (n + 4 > groesse) n = groesse - 4;
    while (n > 0) {
        n--;
        while (n > 0 && ((unsigned char)t[n] & 0xC0) == 0x80) n--;   /* UTF-8 nicht zerschneiden */
        memcpy(puf, t, n);
        strcpy(puf + n, "\xE2\x80\xA6");
        if (text_breite(s, puf) <= w) return puf;
    }
    return "";
}

int text_kasten(TTF_Font *s, const char *t, int x, int y, int w, int zeilen, int ab, Farbe f)
{
    int zh = TTF_FontLineSkip(s), zeile = 0;
    char z[1024];
    const char *p = t;
    while (p && *p) {
        /* Eine Zeile zusammenstellen: Wort für Wort, bis sie zu breit wird oder ein Umbruch kommt */
        size_t n = 0, letzte_luecke = 0;
        const char *q = p;
        while (*q && *q != '\n' && n < sizeof z - 1) {
            z[n] = *q;
            z[n + 1] = 0;
            if (*q == ' ') {
                z[n] = 0;
                if (text_breite(s, z) > w) break;
                letzte_luecke = n;
                z[n] = ' ';
            }
            n++;
            q++;
        }
        z[n] = 0;
        if (*q && *q != '\n' && text_breite(s, z) > w && letzte_luecke > 0) {
            n = letzte_luecke;
            z[n] = 0;
            q = p + n + 1;
        } else if (*q == '\n') {
            q++;
        }
        if (zeile >= ab && zeile < ab + zeilen) text(s, z, x, y + (zeile - ab) * zh, f, LINKS);
        zeile++;
        p = q;
    }
    return zeile;
}

/* --- Bilder -------------------------------------------------------------- */

SDL_Surface *bild_aus_speicher(const void *daten, size_t laenge)
{
    int w, h, k;
    unsigned char *px = stbi_load_from_memory(daten, (int)laenge, &w, &h, &k, 4);
    if (!px) return NULL;
    SDL_PixelFormat *fm = leinwand->format;
    SDL_Surface *b = SDL_CreateRGBSurface(SDL_SWSURFACE, w, h, 32, fm->Rmask, fm->Gmask, fm->Bmask, 0);
    if (b) {
        for (int y = 0; y < h; y++) {
            Uint32 *z = (Uint32 *)((Uint8 *)b->pixels + y * b->pitch);
            unsigned char *q = px + (size_t)y * w * 4;
            for (int x = 0; x < w; x++, q += 4) {
                /* durchsichtige Stellen auf Nachtblau legen */
                int a = q[3];
                Uint8 r = (q[0] * a + 0x0b * (255 - a)) / 255, g = (q[1] * a + 0x16 * (255 - a)) / 255,
                      bl = (q[2] * a + 0x26 * (255 - a)) / 255;
                z[x] = SDL_MapRGB(fm, r, g, bl);
            }
        }
    }
    stbi_image_free(px);
    return b;
}

/* Verkleinern mit Flächenmittel (sieht bei Covern deutlich besser aus als nächster Nachbar) */
SDL_Surface *bild_einpassen(SDL_Surface *q, int max_w, int max_h)
{
    if (!q) return NULL;
    double s = fmin((double)max_w / q->w, (double)max_h / q->h);
    int w = (int)(q->w * s + 0.5), h = (int)(q->h * s + 0.5);
    if (w < 1) w = 1;
    if (h < 1) h = 1;
    SDL_PixelFormat *fm = q->format;
    SDL_Surface *z = SDL_CreateRGBSurface(SDL_SWSURFACE, w, h, 32, fm->Rmask, fm->Gmask, fm->Bmask, 0);
    if (!z) return NULL;
    for (int y = 0; y < h; y++) {
        int y0 = y * q->h / h, y1 = (y + 1) * q->h / h;
        if (y1 <= y0) y1 = y0 + 1;
        Uint32 *zz = (Uint32 *)((Uint8 *)z->pixels + y * z->pitch);
        for (int x = 0; x < w; x++) {
            int x0 = x * q->w / w, x1 = (x + 1) * q->w / w;
            if (x1 <= x0) x1 = x0 + 1;
            unsigned r = 0, g = 0, b = 0, n = 0;
            for (int yy = y0; yy < y1; yy++) {
                Uint32 *qq = (Uint32 *)((Uint8 *)q->pixels + yy * q->pitch);
                for (int xx = x0; xx < x1; xx++) {
                    Uint32 p = qq[xx];
                    r += (p & fm->Rmask) >> fm->Rshift;
                    g += (p & fm->Gmask) >> fm->Gshift;
                    b += (p & fm->Bmask) >> fm->Bshift;
                    n++;
                }
            }
            zz[x] = SDL_MapRGB(fm, r / n, g / n, b / n);
        }
    }
    return z;
}

void bild_zeichnen(SDL_Surface *b, int x, int y, int alpha)
{
    if (!b) return;
    SDL_Rect r = {x, y, 0, 0};
    if (alpha >= 255) {
        SDL_SetAlpha(b, 0, 255);
    } else {
        SDL_SetAlpha(b, SDL_SRCALPHA, alpha);
    }
    SDL_BlitSurface(b, NULL, leinwand, &r);
}
