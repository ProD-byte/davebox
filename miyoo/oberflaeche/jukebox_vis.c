/* Dave OS – Visualisierungen für „DOS-Musik“, 1:1 wie web/jukebox_vis.js am PC:
     balken  – Spektrum-Balken mit fallenden Spitzen (grün/gelb/rot)
     plasma  – Farbwabern der Demoszene, pulsiert mit dem Bass
     feuer   – der VGA-Feuereffekt, schlägt bei Bässen hoch
     tunnel  – der Demo-Tunnel mit Schachbrett, pulsiert im Takt
     sterne  – Sternenfeld-Flug, schneller bei Bässen
   dazu Synthwave (jukebox_vis_eigen.c) und die Dave-Box-Demo (jukebox_vis_demo.c), wie am PC angemeldet.
   Die Grundlage (Klanganalyse wie Web Audio, Malhilfen) steht in jukebox_vis_basis.c. */
#include "jukebox_vis_basis.c"

/* ---- 1. Spektrum-Balken (Cubic Player) ---- */
typedef struct { int n; float balken[32], spitzen[32]; } JbBalken;
static void jb_balken_zeichnen(uint32_t *px, int w, int h, float dt, JbLeinwand *c)
{
    int n = w >= 300 ? 32 : 24;
    jb_rechteck(px, w, h, 0, 0, w, h, 0x000000, 1);
    int bw = w / n, seg = h >= 150 ? 5 : 4, segs = (h - 4) / seg;
    JbBalken *z = c->zustand;
    if (!z || z->n != n) { free(z); z = c->zustand = calloc(1, sizeof *z); z->n = n; c->frei = free; }
    const float laenge = JB_BINS;
    for (int i = 0; i < n; i++) {                      /* logarithmisch verteilt: links Bass, rechts Höhen */
        int a = (int)floorf(2 * powf(laenge / 4, (float)i / n));
        int b = (int)floorf(2 * powf(laenge / 4, (float)(i + 1) / n));
        if (b < a + 1) b = a + 1;
        float v = 0;
        for (int k = a; k < b; k++) if (jbv.freq[k] > v) v = jbv.freq[k];
        float roh = v / 255 - 0.18f;
        v = powf(roh > 0 ? roh / 0.82f : 0, 1.35f) * (1 + (float)i / n * 0.5f);
        if (v > 1) v = 1;
        float fall = z->balken[i] - dt * 2.2f;
        z->balken[i] = v > fall ? v : fall;
        if (z->balken[i] >= z->spitzen[i]) z->spitzen[i] = z->balken[i];
        else { z->spitzen[i] -= dt * 0.45f; if (z->spitzen[i] < 0) z->spitzen[i] = 0; }
        int an = (int)roundf(z->balken[i] * segs), x = i * bw + 1;
        for (int s = 0; s < an; s++) {
            float anteil = (float)s / segs;
            uint32_t f = anteil > 0.82f ? 0xff3b2f : anteil > 0.6f ? 0xffd23a : 0x3be04a;
            jb_rechteck(px, w, h, x, h - 2 - (s + 1) * seg, bw - 2, seg - 1, f, 1);
        }
        int sp = (int)roundf(z->spitzen[i] * segs);
        if (sp > 0) jb_rechteck(px, w, h, x, h - 2 - (sp + 1) * seg, bw - 2, 2, 0xffffff, 1);
    }
}

/* Uint8ClampedArray-Zuweisung: runden und klemmen */
static inline int jb_klemm8(float v) { return v <= 0 ? 0 : v >= 255 ? 255 : (int)lrintf(v); }

/* ---- 2. Plasma ---- */
typedef struct { int pw, ph; float schub; uint32_t *bild; float *abstand, *sx, *sxy; unsigned char pal[256 * 3]; } JbPlasma;
static void jb_plasma_frei(void *p) { JbPlasma *z = p; if (!z) return; free(z->bild); free(z->abstand); free(z->sx); free(z->sxy); free(z); }
static void jb_plasma_zeichnen(uint32_t *px, int w, int h, float dt, JbLeinwand *c)
{
    int pw = (w + 1) / 2, ph = (h + 1) / 2;
    JbPlasma *z = c->zustand;
    if (!z || z->pw != pw || z->ph != ph) {
        jb_plasma_frei(z);
        z = c->zustand = calloc(1, sizeof *z);
        c->frei = jb_plasma_frei;
        z->pw = pw; z->ph = ph;
        z->bild = malloc(pw * ph * 4);
        z->abstand = malloc(pw * ph * sizeof(float));
        z->sx = malloc(pw * sizeof(float));
        z->sxy = malloc((pw + ph) * sizeof(float));
        for (int y = 0; y < ph; y++)
            for (int x = 0; x < pw; x++) z->abstand[y * pw + x] = hypotf(x - pw / 2.0f, y - ph / 2.0f) / 7;
        for (int i = 0; i < 256; i++) {
            float a = i / 256.0f * (float)M_PI * 2;
            z->pal[i * 3] = (unsigned char)(128 + 127 * sinf(a));          /* Uint8Array: abschneiden */
            z->pal[i * 3 + 1] = (unsigned char)(128 + 127 * sinf(a + 2.1f));
            z->pal[i * 3 + 2] = (unsigned char)(128 + 127 * sinf(a + 4.2f));
        }
    }
    float bass = jb_energie(0, 0.04f), t = jbv.t * (1 + bass * 1.5f);
    z->schub += dt * (20 + bass * 160);
    float helle = 0.45f + bass * 0.7f;
    for (int x = 0; x < pw; x++) z->sx[x] = sinf(x / 11.0f + t);
    for (int i = 0; i < pw + ph; i++) z->sxy[i] = sinf(i / 14.0f + t * 0.6f);
    for (int y = 0; y < ph; y++) {
        float sy = sinf(y / 9.0f + t * 0.9f);
        for (int x = 0; x < pw; x++) {
            float v = z->sx[x] + sy + z->sxy[x + y] + sinf(z->abstand[y * pw + x] - t * 1.4f);
            int idx = ((int)(v * 32 + z->schub) & 255) * 3;
            z->bild[y * pw + x] = jb_rgb(jb_klemm8(z->pal[idx] * helle), jb_klemm8(z->pal[idx + 1] * helle),
                                         jb_klemm8(z->pal[idx + 2] * helle));
        }
    }
    jb_hochziehen(z->bild, pw, ph, px, w, h);
}

/* ---- 3. Feuer (VGA-Klassiker) ---- */
typedef struct { int fw, fh; unsigned char *f; uint32_t *bild; uint32_t pal[256]; } JbFeuer;
static void jb_feuer_frei(void *p) { JbFeuer *z = p; if (!z) return; free(z->f); free(z->bild); free(z); }
static void jb_feuer_zeichnen(uint32_t *px, int w, int h, float dt, JbLeinwand *c)
{
    (void)dt;
    int fw = (w + 1) / 2, fh = (h + 1) / 2;
    JbFeuer *z = c->zustand;
    if (!z || z->fw != fw || z->fh != fh) {
        jb_feuer_frei(z);
        z = c->zustand = calloc(1, sizeof *z);
        c->frei = jb_feuer_frei;
        z->fw = fw; z->fh = fh;
        z->f = calloc(fw * fh, 1);
        z->bild = malloc(fw * fh * 4);
        for (int i = 0; i < 256; i++) {                /* schwarz -> rot -> gelb -> weiß */
            int r = i * 3, g = (i - 85) * 3, b = (i - 170) * 3;
            z->pal[i] = jb_rgb(r > 255 ? 255 : r, g < 0 ? 0 : g > 255 ? 255 : g, b < 0 ? 0 : b > 255 ? 255 : b);
        }
    }
    unsigned char *f = z->f;
    float bass = jb_energie(0, 0.05f), mitte = jb_energie(0.05f, 0.3f);
    float glut = 120 + bass * 135;
    for (int x = 0; x < fw; x++)
        f[(fh - 1) * fw + x] = jb_zufall() < 0.35f + bass * 0.6f ? (unsigned char)(glut + jb_zufall() * (255 - glut)) : 0;
    float m = bass * 6 + mitte * 3;
    float abkuehlen = (10 - (m < 6.5f ? m : 6.5f)) * 100 / fh;   /* laute Stellen: höhere Flammen */
    for (int y = 0; y < fh - 1; y++) {
        int u = (y + 1) * fw, u2 = (y + 2 < fh ? y + 2 : fh - 1) * fw;
        for (int x = 0; x < fw; x++) {
            int l = x > 0 ? x - 1 : x, r = x < fw - 1 ? x + 1 : x;
            float s = (f[u + l] + f[u + x] + f[u + r] + f[u2 + x]) / 4.0f - abkuehlen * jb_zufall();
            f[y * fw + x] = s > 0 ? (unsigned char)s : 0;
        }
    }
    for (int i = 0; i < fw * fh; i++) z->bild[i] = z->pal[f[i]];
    jb_hochziehen(z->bild, fw, fh, px, w, h);
}

/* ---- 5. Sternenfeld ---- */
typedef struct { float s[220][3]; } JbSterne;
static void jb_sterne_zeichnen(uint32_t *px, int w, int h, float dt, JbLeinwand *c)
{
    JbSterne *z = c->zustand;
    if (!z) {
        z = c->zustand = malloc(sizeof *z);
        c->frei = free;
        for (int i = 0; i < 220; i++) { z->s[i][0] = jb_zufall() * 2 - 1; z->s[i][1] = jb_zufall() * 2 - 1; z->s[i][2] = jb_zufall(); }
    }
    float bass = jb_energie(0, 0.05f), tempo = 0.12f + bass * 1.1f;
    jb_rechteck(px, w, h, 0, 0, w, h, 0x000008, 0.45f);
    for (int i = 0; i < 220; i++) {
        float *s = z->s[i], z0 = s[2];
        s[2] -= dt * tempo;
        if (s[2] <= 0.02f) { s[0] = jb_zufall() * 2 - 1; s[1] = jb_zufall() * 2 - 1; s[2] = 1; continue; }
        float x = w / 2.0f + s[0] / s[2] * w / 2, y = h / 2.0f + s[1] / s[2] * h / 2;
        float x0 = w / 2.0f + s[0] / z0 * w / 2, y0 = h / 2.0f + s[1] / z0 * h / 2;
        if (x < 0 || x >= w || y < 0 || y >= h) { s[2] = 0; continue; }
        int hell = (int)roundf((1 - s[2]) * 300);
        if (hell > 255) hell = 255;
        jb_linie(px, w, h, x0, y0, x, y, jb_rgb(hell, hell, hell + 40 > 255 ? 255 : hell + 40), s[2] < 0.3f ? 2 : 1);
    }
}

/* ---- 4. Tunnel ---- */
typedef struct { int tw, th; float *ab, *wi, tiefe, dreh; uint32_t *bild; } JbTunnel;
static void jb_tunnel_frei(void *p) { JbTunnel *z = p; if (!z) return; free(z->ab); free(z->wi); free(z->bild); free(z); }
static void jb_tunnel_zeichnen(uint32_t *px, int w, int h, float dt, JbLeinwand *c)
{
    int tw = (w + 1) / 2, th = (h + 1) / 2;
    JbTunnel *z = c->zustand;
    if (!z || z->tw != tw || z->th != th) {
        jb_tunnel_frei(z);
        z = c->zustand = calloc(1, sizeof *z);
        c->frei = jb_tunnel_frei;
        z->tw = tw; z->th = th;
        z->ab = malloc(tw * th * sizeof(float));
        z->wi = malloc(tw * th * sizeof(float));
        z->bild = malloc(tw * th * 4);
        for (int y = 0; y < th; y++)
            for (int x = 0; x < tw; x++) {
                float dx = x - tw / 2.0f, dy = (y - th / 2.0f) * 1.6f, d = hypotf(dx, dy);
                if (d == 0) d = 0.5f;
                z->ab[y * tw + x] = 24.0f * th / d;               /* Tiefe */
                z->wi[y * tw + x] = atan2f(dy, dx) / (float)M_PI;  /* -1..1 rundherum */
            }
    }
    float bass = jb_energie(0, 0.05f), hoch = jb_energie(0.2f, 0.5f);
    z->tiefe += dt * (0.6f + bass * 3);
    z->dreh += dt * (0.08f + hoch * 0.5f);
    for (int i = 0; i < tw * th; i++) {
        int u = (int)floorf(z->ab[i] / 8 + z->tiefe * 8), v = (int)floorf((z->wi[i] + z->dreh) * 8);
        int feld = (u ^ v) & 1;
        float nebel = 6 / z->ab[i] * 4;
        if (nebel > 1) nebel = 1;
        z->bild[i] = jb_rgb(jb_klemm8((feld ? 40 + bass * 200 : 10) * nebel), jb_klemm8((feld ? 90 : 30 + hoch * 120) * nebel),
                            jb_klemm8((feld ? 220 : 90) * nebel));
    }
    jb_hochziehen(z->bild, tw, th, px, w, h);
}

/* ---- weitere Ansichten (wie am PC über jbVisAnmelden) ---- */
#if __has_include("jukebox_vis_eigen.c")
#include "jukebox_vis_eigen.c"
#define JB_HAT_SYNTHWAVE 1
#endif
#if __has_include("jukebox_vis_demo.c")
#include "jukebox_vis_demo.c"
#define JB_HAT_DEMO 1
#endif

typedef struct {
    const char *id, *name, *text;
    void (*zeichnen)(uint32_t *, int, int, float, JbLeinwand *);
} JbAnsicht;
static const JbAnsicht JB_ANSICHTEN[] = {           /* Reihenfolge wie am PC */
    {"balken", "Spektrum", "Balken wie im Cubic Player", jb_balken_zeichnen},
    {"plasma", "Plasma", "Farbwabern der Demoszene", jb_plasma_zeichnen},
    {"feuer", "Feuer", "VGA-Flammen im Takt", jb_feuer_zeichnen},
    {"tunnel", "Tunnel", "Flug durch den Demo-Tunnel", jb_tunnel_zeichnen},
    {"sterne", "Sternenfeld", "Flug durchs All", jb_sterne_zeichnen},
#ifdef JB_HAT_SYNTHWAVE
    {JBSW_ID, JBSW_NAME, JBSW_TEXT, jb_synthwave_zeichnen},
#endif
#ifdef JB_HAT_DEMO
    {JBDEMO_ID, JBDEMO_NAME, JBDEMO_TEXT, jb_demo_zeichnen},
#endif
};
#define JB_ANSICHTEN_ANZAHL ((int)(sizeof JB_ANSICHTEN / sizeof *JB_ANSICHTEN))
