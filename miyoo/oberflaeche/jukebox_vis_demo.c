/* Dave OS – „Dave-Box-Demo“ für „DOS-Musik“ (1:1 wie web/jukebox_vis_demo.js am PC)
   Angemeldet wie am PC (jbVisAnmelden):
     id   "demo"
     name "Dave-Box-Demo"
     text "Die ganze DOS-Demoszene im Takt – mit Dave-Box-Logo"
   Eine richtige DOS-Demo wie 1993, im Takt der Musik. Erst bootet der Textmodus (C:\DAVEBOX>demo.exe),
   dann laufen die großen Effekte der Demoszene nacheinander, Szenenwechsel auf dem Bass mit Blitz:
     Copper-Balken mit Sinus-Laufschrift · Achterbahn-Fahrt (Ich-Sicht, Steilkurven, Schraubenrollen) ·
     Glenz-Stern (durchsichtiger 3D-Vektorkörper, wächst im Bass) · Rotozoomer mit Dave-Box-Kacheln ·
     Twister vor Moiré-Ringen · Voxel-Landschaft (Sturzflug durch Täler) · Metaballs mit Palettenrotation ·
     Shadebobs im Kaleidoskop · Wasser-Wellen über dem Logo ·
     Lebensbaum (wächst vom Keim zum blühenden Baum, Schub bei jedem Bassschlag)
   Zwischen den Szenen kommt das Dave-Box-Logo herein: gezoomt, wackelnd oder aus Pixeln, die explodieren.
   Gerechnet wird in halber Auflösung (160×100 im Vollbild, 160×45 im Player) und groß gezogen,
   Logo und Laufschrift in voller Auflösung – pixelig wie VGA.

   Was am PC der Canvas erledigt (gefüllte Dreiecke, dicke Linien mit runden Enden, Kreise, Verläufe,
   weich skaliertes und gedrehtes drawImage), steht hier als kleine Malhilfen mit Kantenglättung
   (Abdeckung über 4 Teilzeilen je Pixelzeile). Schrift kommt über jb_text_fn (DejaVu Sans Bold wie am PC);
   ist sie NULL, fehlt nur der Text. Wird nach jukebox_vis_basis.c eingebunden (eine Übersetzungseinheit). */

#define JBDEMO_ID "demo"
#define JBDEMO_NAME "Dave-Box-Demo"
#define JBDEMO_TEXT "Die ganze DOS-Demoszene im Takt \xE2\x80\x93 mit Dave-Box-Logo"

#define JBDEMO_PI 3.14159265358979323846
static const float JBDEMO_GELB[3] = {255, 210, 63}, JBDEMO_ROT[3] = {226, 70, 43},
                   JBDEMO_DUNKELROT[3] = {107, 26, 16}, JBDEMO_NACHT[3] = {11, 22, 38};

/* JS-Hilfen: rgb() schneidet ab („& 255“), kl() klemmt; CSS-Farben ("rgb(…)" als Text) werden gerundet */
static inline float jbdemo_kl(float v) { return v < 0 ? 0 : v > 255 ? 255 : v; }
static inline uint32_t jbdemo_rgb(float r, float g, float b)
{
    return (uint32_t)((int)r & 255) << 16 | (uint32_t)((int)g & 255) << 8 | (uint32_t)((int)b & 255);
}
static inline uint32_t jbdemo_css(float r, float g, float b)
{
    return jb_rgb((int)lrintf(r), (int)lrintf(g), (int)lrintf(b));
}
static inline float jbdemo_max(float a, float b) { return a > b ? a : b; }
static inline float jbdemo_min(float a, float b) { return a < b ? a : b; }
static inline float jbdemo_rund(float v) { return floorf(v + 0.5f); }           /* Math.round */
#define JBD_R(c) ((int)((c) >> 16 & 255))
#define JBD_G(c) ((int)((c) >> 8 & 255))
#define JBD_B(c) ((int)((c) & 255))

/* Farbverlauf aus Stützpunkten {pos 0..255, r, g, b} -> 256 Farben */
static void jbdemo_verlauf(const float (*st)[4], int n, uint32_t *p)
{
    for (int i = 0; i < 256; i++) {
        int k = 0;
        while (k < n - 2 && st[k + 1][0] < i) k++;
        const float *a = st[k], *b = st[k + 1];
        float t = (i - a[0]) / jbdemo_max(1, b[0] - a[0]);
        t = t < 0 ? 0 : t > 1 ? 1 : t;
        p[i] = jbdemo_rgb(a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t, a[3] + (b[3] - a[3]) * t);
    }
}
static uint32_t jbdemo_PAL_BOB[256], jbdemo_PAL_META[256];
static int jbdemo_paletten_fertig;
static void jbdemo_paletten(void)
{
    if (jbdemo_paletten_fertig) return;
    static const float bob[5][4] = {{0, 0, 0, 0}, {60, 10, 20, 90}, {130, 200, 40, 160}, {200, 255, 210, 63}, {255, 255, 255, 255}};
    jbdemo_verlauf(bob, 5, jbdemo_PAL_BOB);
    for (int i = 0; i < 256; i++) {
        double a = i / 256.0 * JBDEMO_PI * 2;
        jbdemo_PAL_META[i] = jbdemo_rgb((float)(128 + 127 * sin(a)), (float)(128 + 127 * sin(a + 2.1)), (float)(128 + 127 * sin(a + 4.2)));
    }
    jbdemo_paletten_fertig = 1;
}

/* ================================================================ Malhilfen (statt Canvas) */

/* Abdeckungsmaske: Formen addieren ihre Abdeckung (0..1, kantengeglättet), dann wird einmal in einer Farbe
   gemalt. Mehrere Formen in einer Maske verhalten sich wie ein Pfad mit mehreren Teilen (eine Füllung). */
typedef struct { float *m; int w, h, x0, y0, x1, y1; } JbdemoMaske;

static void jbdemo_m_start(JbdemoMaske *M, float *puf, int w, int h)
{
    M->m = puf; M->w = w; M->h = h; M->x0 = w; M->y0 = h; M->x1 = -1; M->y1 = -1;
}

static inline void jbdemo_m_spanne(JbdemoMaske *M, int y, float xl, float xr, float wt)
{
    if (xl < 0) xl = 0;
    if (xr > M->w) xr = (float)M->w;
    if (!(xl < xr)) return;
    int i0 = (int)xl, i1 = (int)xr;
    float *z = M->m + y * M->w;
    if (i0 == i1) z[i0] += (xr - xl) * wt;
    else {
        z[i0] += (i0 + 1 - xl) * wt;
        for (int i = i0 + 1; i < i1; i++) z[i] += wt;
        if (i1 < M->w) z[i1] += (xr - i1) * wt;
    }
    if (i1 >= M->w) i1 = M->w - 1;
    if (i0 < M->x0) M->x0 = i0;
    if (i1 > M->x1) M->x1 = i1;
    if (y < M->y0) M->y0 = y;
    if (y > M->y1) M->y1 = y;
}

/* konvexes Vieleck (x,y-Paare) */
static void jbdemo_m_vieleck(JbdemoMaske *M, const float *p, int n)
{
    float ymin = p[1], ymax = p[1];
    for (int i = 1; i < n; i++) { if (p[i * 2 + 1] < ymin) ymin = p[i * 2 + 1]; if (p[i * 2 + 1] > ymax) ymax = p[i * 2 + 1]; }
    if (!(ymax > ymin)) return;
    int ya = (int)floorf(ymin), yb = (int)ceilf(ymax);
    if (ya < 0) ya = 0;
    if (yb > M->h) yb = M->h;
    for (int y = ya; y < yb; y++)
        for (int k = 0; k < 4; k++) {
            float ys = y + (k + 0.5f) * 0.25f, xl = 1e30f, xr = -1e30f;
            for (int e = 0; e < n; e++) {
                const float *a = p + e * 2, *b = p + ((e + 1) % n) * 2;
                if ((a[1] <= ys && ys < b[1]) || (b[1] <= ys && ys < a[1])) {
                    float x = a[0] + (ys - a[1]) * (b[0] - a[0]) / (b[1] - a[1]);
                    if (x < xl) xl = x;
                    if (x > xr) xr = x;
                }
            }
            if (xl < xr) jbdemo_m_spanne(M, y, xl, xr, 0.25f);
        }
}

static void jbdemo_m_rechteck(JbdemoMaske *M, float x, float y, float w, float h)
{
    float p[8] = {x, y, x + w, y, x + w, y + h, x, y + h};
    jbdemo_m_vieleck(M, p, 4);
}

/* Ellipse als Vieleck mit gleicher Fläche (Ecken aus einer Tabelle je Eckenzahl) */
static float jbdemo_kreis_tab[49][48][2];
static void jbdemo_m_ellipse(JbdemoMaske *M, float cx, float cy, float rx, float ry)
{
    float r = rx > ry ? rx : ry;
    int n = (int)(r * 3) + 8;
    if (n > 48) n = 48;
    float (*t)[2] = jbdemo_kreis_tab[n];
    if (t[0][0] == 0) {
        float k = sqrtf(2 * (float)JBDEMO_PI / (n * sinf(2 * (float)JBDEMO_PI / n)));
        for (int i = 0; i < n; i++) { float a = i * 2 * (float)JBDEMO_PI / n; t[i][0] = cosf(a) * k; t[i][1] = sinf(a) * k; }
    }
    float p[96];
    for (int i = 0; i < n; i++) { p[i * 2] = cx + t[i][0] * rx; p[i * 2 + 1] = cy + t[i][1] * ry; }
    jbdemo_m_vieleck(M, p, n);
}

/* Linie mit Breite lw und runden Enden (lineCap "round") */
static void jbdemo_m_linie(JbdemoMaske *M, float x0, float y0, float x1, float y1, float lw)
{
    float dx = x1 - x0, dy = y1 - y0, l = sqrtf(dx * dx + dy * dy), r = lw / 2;
    if (l > 1e-6f) {
        float nx = -dy / l * r, ny = dx / l * r;
        float p[8] = {x0 + nx, y0 + ny, x1 + nx, y1 + ny, x1 - nx, y1 - ny, x0 - nx, y0 - ny};
        jbdemo_m_vieleck(M, p, 4);
        jbdemo_m_ellipse(M, x1, y1, r, r);
    }
    jbdemo_m_ellipse(M, x0, y0, r, r);
}

/* Maske in einer Farbe auf deckende Pixel malen (Deckkraft alpha), Maske dabei leeren */
static void jbdemo_m_malen(JbdemoMaske *M, uint32_t *px, uint32_t farbe, float alpha)
{
    if (M->x1 >= M->x0) {
        int fr = farbe >> 16 & 255, fg = farbe >> 8 & 255, fb = farbe & 255;
        for (int y = M->y0; y <= M->y1; y++) {
            float *z = M->m + y * M->w;
            uint32_t *q = px + y * M->w;
            for (int x = M->x0; x <= M->x1; x++) {
                float a = z[x];
                if (a <= 0) continue;
                z[x] = 0;
                if (a > 1) a = 1;
                int k = (int)(a * alpha * 256 + 0.5f);
                if (k >= 256) { q[x] = farbe; continue; }
                uint32_t c = q[x];
                int r = c >> 16 & 255, g = c >> 8 & 255, b = c & 255;
                q[x] = (uint32_t)(r + ((fr - r) * k >> 8)) << 16 | (uint32_t)(g + ((fg - g) * k >> 8)) << 8 | (uint32_t)(b + ((fb - b) * k >> 8));
            }
        }
    }
    M->x0 = M->w; M->y0 = M->h; M->x1 = -1; M->y1 = -1;
}

/* Bild mit Deckkraft (RGBA, vormultipliert) – wie eine Canvas mit durchsichtigem Grund */
typedef struct { int w, h; uint8_t *p; } JbdemoBild;

static void jbdemo_m_malen_bild(JbdemoMaske *M, JbdemoBild *B, uint32_t farbe)
{
    if (M->x1 >= M->x0) {
        float fr = farbe >> 16 & 255, fg = farbe >> 8 & 255, fb = farbe & 255;
        for (int y = M->y0; y <= M->y1; y++) {
            float *z = M->m + y * M->w;
            uint8_t *q = B->p + (size_t)y * B->w * 4;
            for (int x = M->x0; x <= M->x1; x++) {
                float a = z[x];
                if (a <= 0) continue;
                z[x] = 0;
                if (a > 1) a = 1;
                uint8_t *d = q + x * 4;
                d[0] = (uint8_t)lrintf(fr * a + d[0] * (1 - a));
                d[1] = (uint8_t)lrintf(fg * a + d[1] * (1 - a));
                d[2] = (uint8_t)lrintf(fb * a + d[2] * (1 - a));
                d[3] = (uint8_t)lrintf(255 * a + d[3] * (1 - a));
            }
        }
    }
    M->x0 = M->w; M->y0 = M->h; M->x1 = -1; M->y1 = -1;
}

static void jbdemo_bild_frei(JbdemoBild *B) { free(B->p); B->p = NULL; B->w = B->h = 0; }

/* Mip-Stufen (je halbe Größe), damit verkleinertes drawImage nicht flimmert (wie Skia „medium“) */
static int jbdemo_mips(JbdemoBild *mip, int max)
{
    int n = 1;
    while (n < max && (mip[n - 1].w > 1 || mip[n - 1].h > 1)) {
        JbdemoBild *a = &mip[n - 1], *b = &mip[n];
        b->w = (a->w + 1) / 2; b->h = (a->h + 1) / 2;
        b->p = malloc((size_t)b->w * b->h * 4);
        for (int y = 0; y < b->h; y++)
            for (int x = 0; x < b->w; x++) {
                int x0 = x * 2, y0 = y * 2, x1 = x0 + 1 < a->w ? x0 + 1 : x0, y1 = y0 + 1 < a->h ? y0 + 1 : y0;
                for (int k = 0; k < 4; k++)
                    b->p[(y * b->w + x) * 4 + k] = (uint8_t)((a->p[(y0 * a->w + x0) * 4 + k] + a->p[(y0 * a->w + x1) * 4 + k] +
                                                             a->p[(y1 * a->w + x0) * 4 + k] + a->p[(y1 * a->w + x1) * 4 + k] + 2) >> 2);
            }
        n++;
    }
    return n;
}

/* drawImage mit Glättung und beliebiger Lage: für jeden Zielpixel (Mitte X+0.5, Y+0.5) die Bildstelle
   u = ma*X + mb*Y + mc, v = md*X + me*Y + mf (in Pixeln von Stufe 0); nur innerhalb [su0,su1)×[sv0,sv1).
   skala = Verkleinerung (Ziel/Bild) für die Wahl der Mip-Stufe; zb = Zielrahmen. */
static void jbdemo_bild_malen(uint32_t *px, int w, int h, const JbdemoBild *mip, int nmip, float skala,
                              float ma, float mb, float mc, float md, float me, float mf,
                              float zx0, float zy0, float zx1, float zy1,
                              float su0, float sv0, float su1, float sv1)
{
    int L = 0;
    while (L + 1 < nmip && skala * (float)(1 << (L + 1)) <= 1.0f) L++;
    const JbdemoBild *B = &mip[L];
    float s = 1.0f / (1 << L);
    int iu0 = (int)floorf(su0 * s), iv0 = (int)floorf(sv0 * s), iu1 = (int)ceilf(su1 * s) - 1, iv1 = (int)ceilf(sv1 * s) - 1;
    if (iu1 >= B->w) iu1 = B->w - 1;
    if (iv1 >= B->h) iv1 = B->h - 1;
    if (iu0 < 0) iu0 = 0;
    if (iv0 < 0) iv0 = 0;
    int X0 = (int)floorf(zx0), Y0 = (int)floorf(zy0), X1 = (int)ceilf(zx1), Y1 = (int)ceilf(zy1);
    if (X0 < 0) X0 = 0;
    if (Y0 < 0) Y0 = 0;
    if (X1 > w) X1 = w;
    if (Y1 > h) Y1 = h;
    for (int Y = Y0; Y < Y1; Y++) {
        uint32_t *z = px + Y * w;
        float yc = Y + 0.5f;
        for (int X = X0; X < X1; X++) {
            float xc = X + 0.5f, u = ma * xc + mb * yc + mc, v = md * xc + me * yc + mf;
            if (u < su0 || u >= su1 || v < sv0 || v >= sv1) continue;
            float uu = u * s - 0.5f, vv = v * s - 0.5f;
            int i = (int)floorf(uu), j = (int)floorf(vv);
            float fx = uu - i, fy = vv - j;
            int i1 = i + 1, j1 = j + 1;
            i = i < iu0 ? iu0 : i > iu1 ? iu1 : i; i1 = i1 < iu0 ? iu0 : i1 > iu1 ? iu1 : i1;
            j = j < iv0 ? iv0 : j > iv1 ? iv1 : j; j1 = j1 < iv0 ? iv0 : j1 > iv1 ? iv1 : j1;
            const uint8_t *a = B->p + (j * B->w + i) * 4, *b = B->p + (j * B->w + i1) * 4,
                          *c = B->p + (j1 * B->w + i) * 4, *d = B->p + (j1 * B->w + i1) * 4;
            float w00 = (1 - fx) * (1 - fy), w10 = fx * (1 - fy), w01 = (1 - fx) * fy, w11 = fx * fy;
            float A = a[3] * w00 + b[3] * w10 + c[3] * w01 + d[3] * w11;
            if (A < 0.5f) continue;
            float R = a[0] * w00 + b[0] * w10 + c[0] * w01 + d[0] * w11;
            float G = a[1] * w00 + b[1] * w10 + c[1] * w01 + d[1] * w11;
            float Bl = a[2] * w00 + b[2] * w10 + c[2] * w01 + d[2] * w11;
            float k = 1 - A / 255;
            uint32_t q = z[X];
            z[X] = jb_rgb((int)(R + JBD_R(q) * k + 0.5f), (int)(G + JBD_G(q) * k + 0.5f), (int)(Bl + JBD_B(q) * k + 0.5f));
        }
    }
}

/* ---- Schrift über jb_text_fn: in eine Maske schreiben (weiß auf schwarz, Helligkeit = Abdeckung) */
#define JBDEMO_ASZ 0.928223f   /* DejaVu: Oberlänge (hhea 1901/2048), danach legt SDL_ttf die Oberkante der Zeile */
#define JBDEMO_EM_O 0.759766f  /* Oberkante des Geviert (OS/2 1556/2048): textBaseline "top" am PC */
#define JBDEMO_EM_M 0.259766f  /* Mitte des Geviert über der Grundlinie ((1556-492)/2/2048): textBaseline "middle" */
/* textBaseline "middle" bei y -> obere Kante der Zeile, wie SDL_ttf sie zeichnet (am PC nachgemessen) */
static inline float jbdemo_oben_mitte(float y, int fs) { return y + JBDEMO_EM_M * fs - ceilf(JBDEMO_ASZ * fs); }
/* textBaseline "top" bei y -> obere Kante der Zeile */
static inline float jbdemo_oben_top(float y, int fs) { return y + JBDEMO_EM_O * fs - ceilf(JBDEMO_ASZ * fs); }

static float jbdemo_breite(const char *t, int fs)
{
    if (jb_textbreite_fn) return (float)jb_textbreite_fn(t, fs, 1);
    int n = 0;                                          /* ohne Schrift grob schätzen */
    for (const unsigned char *s = (const unsigned char *)t; *s; s++) if ((*s & 0xC0) != 0x80) n++;
    return n * 0.72f * fs;
}

static void jbdemo_text_maske(JbdemoMaske *M, const char *t, int fs, float x, float yoben, int ausrichtung)
{
    if (!jb_text_fn || !t || !*t) return;
    size_t n = (size_t)M->w * M->h;
    uint32_t *tmp = calloc(n, 4);
    if (!tmp) return;
    jb_text_fn(tmp, M->w, M->h, t, (int)lrintf(x), (int)lrintf(yoben), fs, 1, ausrichtung, 0xffffff, 255);
    for (int y = 0; y < M->h; y++)
        for (int xx = 0; xx < M->w; xx++) {
            uint32_t c = tmp[(size_t)y * M->w + xx];
            if (!c) continue;
            int v = JBD_R(c) > JBD_G(c) ? JBD_R(c) : JBD_G(c);
            if (JBD_B(c) > v) v = JBD_B(c);
            M->m[(size_t)y * M->w + xx] += v / 255.0f;
            if (xx < M->x0) M->x0 = xx;
            if (xx > M->x1) M->x1 = xx;
            if (y < M->y0) M->y0 = y;
            if (y > M->y1) M->y1 = y;
        }
    free(tmp);
}

/* ================================================================ Klang und Ablauf (einmal pro Bild) */
#define JBDEMO_INTRO 5.0f
#define JBDEMO_LOGO_DAUER 3.3f
#define JBDEMO_SZENEN 10
static const float JBDEMO_BAENDER[6][2] = {{0, 0.01f}, {0.01f, 0.03f}, {0.03f, 0.07f}, {0.07f, 0.15f}, {0.15f, 0.3f}, {0.3f, 0.6f}};

static struct {
    float letzt, zeit;
    double t;
    float bass, mittel, schlag, hoch;
    int neu;
    float baender[6];
    float intro, szT;
    int szene;
    int logoAn, logoArt, logoNr;                       /* Logo: 0 zoom, 1 wackeln, 2 explosion */
    float logoT, blitz;
    double camX, camY, winkel, bahnS;
    float camH, vy, baum;
    float spitzen[6], mittelB[6];
    int anzahl;
    float flussLog;
    unsigned char vorher[JB_BINS];
    float fluss, flussH, seit, kick, funkeln;
    int hiNeu;
    double dreh, farbe;
    int bereit;
} jbdemo_S;

static const struct { const char *name; int ohneLogo; float min, max; } JBDEMO_ABLAUF[JBDEMO_SZENEN] = {
    {"Copper", 0, 9, 14}, {"Achterbahn", 0, 9, 14}, {"Glenz", 0, 9, 14}, {"Rotozoomer", 0, 9, 14}, {"Twister", 0, 9, 14},
    {"Voxel", 0, 9, 14}, {"Metaballs", 0, 9, 14}, {"Kaleidoskop", 0, 9, 14}, {"Wasser", 1, 9, 14}, {"Lebensbaum", 0, 18, 26},
};

static void jbdemo_wechsel(int i)
{
    jbdemo_S.szene = ((i % JBDEMO_SZENEN) + JBDEMO_SZENEN) % JBDEMO_SZENEN;
    jbdemo_S.szT = 0; jbdemo_S.blitz = 1; jbdemo_S.baum = 0;
    if (JBDEMO_ABLAUF[jbdemo_S.szene].ohneLogo) jbdemo_S.logoAn = 0;
    else { jbdemo_S.logoAn = 1; jbdemo_S.logoArt = jbdemo_S.logoNr++ % 3; jbdemo_S.logoT = 0; }
}

/* Achterbahn: die Schiene ist eine Kurve im Raum */
static void jbdemo_bahn(double u, double *p)
{
    p[0] = 70 * sin(u * 0.011) + 30 * sin(u * 0.027 + 2);
    p[1] = 24 * sin(u * 0.018) + 13 * sin(u * 0.043 + 1) + 6 * sin(u * 0.09);
    p[2] = u;
}

static void jbdemo_klang(float dt)
{
    if (!jbdemo_S.bereit) {
        memset(&jbdemo_S, 0, sizeof jbdemo_S);
        jbdemo_S.letzt = -9; jbdemo_S.zeit = -1; jbdemo_S.mittel = 0.15f;
        jbdemo_S.camX = 60; jbdemo_S.camY = 60; jbdemo_S.camH = 120; jbdemo_S.seit = 9;
        for (int k = 0; k < 6; k++) jbdemo_S.spitzen[k] = 0.2f;
        jbdemo_S.bereit = 1;
    }
    if (jbdemo_S.zeit == jbv.t) return;
    if (jbv.t - jbdemo_S.letzt > 0.6f || jbv.t < jbdemo_S.letzt) {
        jbdemo_S.intro = 0; jbdemo_S.szene = 0; jbdemo_S.szT = 0; jbdemo_S.logoAn = 0; jbdemo_S.logoNr = 0;
    }
    jbdemo_S.letzt = jbdemo_S.zeit = jbv.t;
    jbdemo_S.t += dt;
    /* Genaue Klanganalyse: jedes Band regelt seinen Pegel selbst nach, Schläge erkennt der spektrale Fluss */
    const unsigned char *f = jbv.freq;
    float fluss = 0, flussHoch = 0;
    {
        unsigned char *vb = jbdemo_S.vorher;
        int nb = (int)(JB_BINS * 0.03f), h0 = (int)(JB_BINS * 0.2f), h1 = (int)(JB_BINS * 0.5f);
        if (nb < 2) nb = 2;
        for (int i = 0; i < nb; i++) { int d = f[i] - vb[i]; if (d > 0) fluss += d; }
        for (int i = h0; i < h1; i++) { int d = f[i] - vb[i]; if (d > 0) flussHoch += d; }
        fluss /= nb * 255.0f; flussHoch /= (h1 - h0) * 255.0f;
        memcpy(vb, f, JB_BINS);
    }
    for (int k = 0; k < 6; k++) {
        float roh = jb_energie(JBDEMO_BAENDER[k][0], JBDEMO_BAENDER[k][1]);
        jbdemo_S.spitzen[k] = jbdemo_max(jbdemo_max(roh, jbdemo_S.spitzen[k] - dt * 0.12f), 0.1f);
        jbdemo_S.mittelB[k] += (roh - jbdemo_S.mittelB[k]) * jbdemo_min(1, dt * 1.2f);   /* Grundpegel */
        float boden = jbdemo_S.mittelB[k] * 0.92f;
        float n = jbdemo_min(1, powf(jbdemo_max(0, roh - boden) / jbdemo_max(0.04f, jbdemo_S.spitzen[k] - boden), 1.2f));
        jbdemo_S.baender[k] = n > jbdemo_S.baender[k] ? n : jbdemo_max(n, jbdemo_S.baender[k] - dt * 4);
    }
    float bass = jbdemo_max(jbdemo_S.baender[0], jbdemo_S.baender[1]), hoch = (jbdemo_S.baender[4] + jbdemo_S.baender[5]) / 2;
    jbdemo_S.bass = bass > jbdemo_S.bass ? bass : jbdemo_max(bass, jbdemo_S.bass - dt * 3.5f);
    jbdemo_S.hoch = hoch > jbdemo_S.hoch ? hoch : jbdemo_max(hoch, jbdemo_S.hoch - dt * 5);
    jbdemo_S.flussLog = fluss;
    jbdemo_S.fluss += (fluss - jbdemo_S.fluss) * jbdemo_min(1, dt * 2.5f);
    jbdemo_S.flussH += (flussHoch - jbdemo_S.flussH) * jbdemo_min(1, dt * 2.5f);
    jbdemo_S.seit += dt;
    jbdemo_S.neu = 0; jbdemo_S.hiNeu = 0;
    if (fluss > jbdemo_S.fluss * 1.5f + 0.012f && jbdemo_S.bass > 0.35f && jbdemo_S.seit > 0.16f) {
        jbdemo_S.schlag = 1; jbdemo_S.kick = 1; jbdemo_S.neu = 1; jbdemo_S.seit = 0; jbdemo_S.anzahl++;
    }
    if (flussHoch > jbdemo_S.flussH * 1.6f + 0.008f && jbdemo_S.hoch > 0.3f) { jbdemo_S.hiNeu = 1; jbdemo_S.funkeln = 1; }
    jbdemo_S.schlag = jbdemo_max(0, jbdemo_S.schlag - dt * 3.2f);
    jbdemo_S.kick = jbdemo_max(0, jbdemo_S.kick - dt * 6);
    jbdemo_S.funkeln = jbdemo_max(0, jbdemo_S.funkeln - dt * 8);
    jbdemo_S.dreh += dt * (0.5f + jbdemo_S.bass * 2.5f + jbdemo_S.kick * 3);            /* Drehtempo folgt der Musik */
    jbdemo_S.farbe += dt * (30 + jbdemo_S.bass * 260 + jbdemo_S.kick * 300);
    /* Ablauf: Textmodus-Start, dann Szenen; gewechselt wird auf einem Bassschlag (spätestens nach 14 s) */
    if (jbdemo_S.intro < JBDEMO_INTRO) { jbdemo_S.intro += dt; if (jbdemo_S.intro >= JBDEMO_INTRO) jbdemo_wechsel(0); }
    else {
        jbdemo_S.szT += dt;
        if ((jbdemo_S.szT > JBDEMO_ABLAUF[jbdemo_S.szene].min && jbdemo_S.neu) || jbdemo_S.szT > JBDEMO_ABLAUF[jbdemo_S.szene].max)
            jbdemo_wechsel(jbdemo_S.szene + 1);
    }
    jbdemo_S.baum = jbdemo_min(1, jbdemo_S.baum + dt * (0.02f + jbdemo_S.bass * 0.04f) + (jbdemo_S.neu ? 0.022f : 0));
    if (jbdemo_S.logoAn && (jbdemo_S.logoT += dt) > JBDEMO_LOGO_DAUER) jbdemo_S.logoAn = 0;
    jbdemo_S.blitz = jbdemo_max(0, jbdemo_S.blitz - dt * 2.6f);
    if (jbdemo_S.neu) jbdemo_S.blitz = jbdemo_max(jbdemo_S.blitz, 0.25f);
    if (jbdemo_S.hiNeu) jbdemo_S.blitz = jbdemo_max(jbdemo_S.blitz, 0.07f);
    /* Kamera der Voxel-Landschaft */
    jbdemo_S.winkel = sin(jbdemo_S.t * 0.11) * 1.3 + jbdemo_S.t * 0.05;
    double v = 18 + jbdemo_S.bass * 110 + jbdemo_S.kick * 60;
    jbdemo_S.camX += cos(jbdemo_S.winkel) * v * dt; jbdemo_S.camY += sin(jbdemo_S.winkel) * v * dt;
    /* Achterbahn: oben langsam, unten schnell (wie echt), der Bass schiebt an */
    double p[3];
    jbdemo_bahn(jbdemo_S.bahnS, p);
    jbdemo_S.bahnS += dt * (10 + sqrt(p[1] < 44 ? 44 - p[1] : 0) * 4.2 + jbdemo_S.bass * 30 + jbdemo_S.kick * 30);
}

/* ================================================================ Puffer je Leinwand */
typedef struct { float x, y, v, p; uint32_t f; } JbdemoBluete;
typedef struct {
    int w, h, pw, ph;
    uint32_t *pix;                  /* pw×ph, halbe Auflösung */
    float *maske;                   /* w×h, für beide Auflösungen */
    JbdemoMaske M;
    int *spalte;
    float scroll;
    int laufFs, laufTw, laufText; JbdemoBild lauf;
    int sterneOk; float sterne[140][3];
    uint32_t *vhimmel;
    uint8_t *bob;
    int16_t *welle, *welle2; uint32_t *wgrund; int wgrundText;
    int hsOk, hsx[50], hsy[50]; float hsk[50];
    JbdemoBluete *fallen; int nfallen;
} JbdemoLeinwand;

static void jbdemo_frei(void *p)
{
    JbdemoLeinwand *P = p;
    if (!P) return;
    free(P->pix); free(P->maske); free(P->spalte); jbdemo_bild_frei(&P->lauf); free(P->vhimmel); free(P->bob);
    free(P->welle); free(P->welle2); free(P->wgrund); free(P->fallen); free(P);
}

static JbdemoLeinwand *jbdemo_vorbereiten(JbLeinwand *c, int w, int h)
{
    int pw = (w + 1) / 2, ph = (h + 1) / 2;
    JbdemoLeinwand *P = c->zustand;
    if (P && c->frei == jbdemo_frei && P->w == w && P->h == h) return P;
    if (c->zustand && c->frei) c->frei(c->zustand);
    P = c->zustand = calloc(1, sizeof *P);
    c->frei = jbdemo_frei;
    P->w = w; P->h = h; P->pw = pw; P->ph = ph;
    P->pix = calloc((size_t)pw * ph, 4);
    P->maske = calloc((size_t)w * h, sizeof(float));
    P->spalte = malloc(sizeof(int) * w);
    return P;
}

/* ================================================================ Dave-Box-Logo (wie im Startbild) */
typedef struct { float x, y, dx, dy, sx, sy, v; int f; } JbdemoTeil;
static struct {
    int bereit, mitText, nmip, nteile, schritt;
    JbdemoBild mip[8];
    JbdemoTeil *teile;
} jbdemo_L;

static void jbdemo_logo_bauen(void)
{
    for (int i = 0; i < jbdemo_L.nmip; i++) jbdemo_bild_frei(&jbdemo_L.mip[i]);
    free(jbdemo_L.teile);
    const double fs = 96;
    double wD = jbdemo_breite("DAVE", 96), wB = jbdemo_breite("BOX", 96);
    double pad = fs * 0.2, gap = fs * 0.16, boxW = wB + fs * 0.3, boxH = fs * 1.0;
    int W = (int)ceil(pad * 2 + wD + gap + boxW + fs * 0.12), H = (int)ceil(boxH + pad * 2 + fs * 0.1);
    JbdemoBild *B = &jbdemo_L.mip[0];
    B->w = W; B->h = H; B->p = calloc((size_t)W * H, 4);
    float *mb = calloc((size_t)W * H, sizeof(float));
    JbdemoMaske M;
    jbdemo_m_start(&M, mb, W, H);
    float my = H / 2.0f;
    jbdemo_text_maske(&M, "DAVE", 96, (float)(pad + fs * 0.07), jbdemo_oben_mitte(my + (float)(fs * 0.07), 96), 0);
    jbdemo_m_malen_bild(&M, B, 0x6b1a10);
    jbdemo_text_maske(&M, "DAVE", 96, (float)(pad + fs * 0.035), jbdemo_oben_mitte(my + (float)(fs * 0.035), 96), 0);
    jbdemo_m_malen_bild(&M, B, 0xe2462b);
    jbdemo_text_maske(&M, "DAVE", 96, (float)pad, jbdemo_oben_mitte(my, 96), 0);
    jbdemo_m_malen_bild(&M, B, 0xffd23f);
    /* Kasten, um -3° gedreht */
    float bx = (float)(pad + wD + gap + boxW / 2), wi = -3 * (float)JBDEMO_PI / 180, cw = cosf(wi), sw = sinf(wi);
    float bw = (float)boxW, bh = (float)boxH;
    for (int k = 0; k < 2; k++) {
        float o = k ? 0 : (float)(fs * 0.07), q[8];
        float lx[4] = {-bw / 2 + o, bw / 2 + o, bw / 2 + o, -bw / 2 + o}, ly[4] = {-bh / 2 + o, -bh / 2 + o, bh / 2 + o, bh / 2 + o};
        for (int i = 0; i < 4; i++) { q[i * 2] = bx + lx[i] * cw - ly[i] * sw; q[i * 2 + 1] = my + lx[i] * sw + ly[i] * cw; }
        jbdemo_m_vieleck(&M, q, 4);
        jbdemo_m_malen_bild(&M, B, k ? 0xffd23f : 0xe2462b);
    }
    /* „BOX“ aufrecht in eine eigene Maske schreiben und gedreht übernehmen */
    if (jb_text_fn) {
        int tw = (int)ceil(wB) + 40, th = (int)(fs * 1.6);
        float *tb = calloc((size_t)tw * th, sizeof(float));
        JbdemoMaske T;
        jbdemo_m_start(&T, tb, tw, th);
        jbdemo_text_maske(&T, "BOX", 96, tw / 2.0f, jbdemo_oben_mitte(th / 2.0f + (float)(fs * 0.05), 96), 1);
        for (int y = 0; y < H; y++)
            for (int x = 0; x < W; x++) {
                float dx = x + 0.5f - bx, dy = y + 0.5f - my;
                float lx = dx * cw + dy * sw, ly = -dx * sw + dy * cw;          /* zurückdrehen */
                float u = lx + tw / 2.0f - 0.5f, v = ly + th / 2.0f - 0.5f;
                int i = (int)floorf(u), j = (int)floorf(v);
                if (i < 0 || j < 0 || i + 1 >= tw || j + 1 >= th) continue;
                float fx = u - i, fy = v - j;
                float a = tb[j * tw + i] * (1 - fx) * (1 - fy) + tb[j * tw + i + 1] * fx * (1 - fy) +
                          tb[(j + 1) * tw + i] * (1 - fx) * fy + tb[(j + 1) * tw + i + 1] * fx * fy;
                if (a <= 0.001f) continue;
                mb[y * W + x] = a;
                if (x < M.x0) M.x0 = x;
                if (x > M.x1) M.x1 = x;
                if (y < M.y0) M.y0 = y;
                if (y > M.y1) M.y1 = y;
            }
        jbdemo_m_malen_bild(&M, B, 0x0b1626);
        free(tb);
    }
    free(mb);
    jbdemo_L.nmip = jbdemo_mips(jbdemo_L.mip, 8);
    /* Pixel für die Explosion: nach Farbe sortiert */
    const float *farben[4] = {JBDEMO_GELB, JBDEMO_ROT, JBDEMO_DUNKELROT, JBDEMO_NACHT};
    int schritt = jbdemo_L.schritt = 5, n = 0;
    JbdemoTeil *roh = malloc(sizeof(JbdemoTeil) * ((W / schritt + 1) * (H / schritt + 1)));
    for (int y = 0; y < H; y += schritt)
        for (int xx = 0; xx < W; xx += schritt) {
            const uint8_t *d = B->p + ((size_t)y * W + xx) * 4;
            if (d[3] < 128) continue;
            float r = d[0] * 255.0f / d[3], g = d[1] * 255.0f / d[3], b = d[2] * 255.0f / d[3];   /* getImageData: nicht vormultipliziert */
            int best = 0;
            float bd = 1e9f;
            for (int i = 0; i < 4; i++) {
                float e = (farben[i][0] - r) * (farben[i][0] - r) + (farben[i][1] - g) * (farben[i][1] - g) + (farben[i][2] - b) * (farben[i][2] - b);
                if (e < bd) { bd = e; best = i; }
            }
            float a = jb_zufall() * (float)JBDEMO_PI * 2, v = 0.6f + jb_zufall() * 1.4f;
            JbdemoTeil *t = &roh[n++];
            t->x = xx - W / 2.0f; t->y = y - H / 2.0f; t->f = best; t->dx = cosf(a) * v; t->dy = sinf(a) * v - 0.4f;
            t->sx = (jb_zufall() - 0.5f) * W * 3;
            t->sy = (jb_zufall() - 0.5f) * H * 6;
            t->v = jb_zufall() * 0.35f;
        }
    jbdemo_L.teile = malloc(sizeof(JbdemoTeil) * (n ? n : 1));
    int k = 0;
    for (int f = 0; f < 4; f++) for (int i = 0; i < n; i++) if (roh[i].f == f) jbdemo_L.teile[k++] = roh[i];   /* stabil sortiert */
    free(roh);
    jbdemo_L.nteile = n;
    jbdemo_L.mitText = jb_text_fn != NULL;
    jbdemo_L.bereit = 1;
}

static void jbdemo_logo(void)
{
    if (!jbdemo_L.bereit || (!jbdemo_L.mitText && jb_text_fn)) jbdemo_logo_bauen();
}

/* Logo (Stufe 0: lw×lh Pixel) mit Faktor s an (x, y) malen, wahlweise nur die Bildzeilen [v0, v1) */
static void jbdemo_logo_hin(uint32_t *px, int w, int h, float x, float y, float sx, float sy, float v0, float v1)
{
    const JbdemoBild *B = &jbdemo_L.mip[0];
    float zh = (v1 - v0) * sy;
    jbdemo_bild_malen(px, w, h, jbdemo_L.mip, jbdemo_L.nmip, sx < sy ? sx : sy,
                      1 / sx, 0, -x / sx, 0, 1 / sy, v0 - y / sy, x, y, x + B->w * sx, y + zh, 0, v0, (float)B->w, v1);
}

static float jbdemo_elastisch(float p) { return p >= 1 ? 1 : 1 - powf(2, -9 * p) * cosf(p * (float)JBDEMO_PI * 4.5f); }

static void jbdemo_logo_zeigen(uint32_t *px, int w, int h, JbdemoLeinwand *P)
{
    jbdemo_logo();
    const JbdemoBild *B = &jbdemo_L.mip[0];
    float t = jbdemo_S.logoT, St = (float)jbdemo_S.t;
    float s = jbdemo_min(w * 0.84f / B->w, h * 0.62f / B->h) * (1 + jbdemo_S.bass * 0.1f + jbdemo_S.kick * 0.18f);
    float lw = B->w * s, lh = B->h * s, cx = w / 2.0f, cy = h / 2.0f;
    float raus = jbdemo_max(0, (t - (JBDEMO_LOGO_DAUER - 0.5f)) / 0.5f);   /* 0..1 in der letzten halben Sekunde */
    if (jbdemo_S.logoArt == 0) {                       /* zoom: gedreht und elastisch heran */
        float k = jbdemo_elastisch(t / 0.9f) * (1 - raus * raus);
        if (k > 0.01f) {
            float a = (1 - jbdemo_min(1, t / 0.9f)) * -2.5f + raus * 3 + sinf(St * 3) * 0.04f * jbdemo_S.bass;
            float ca = cosf(a), sa = sinf(a), ks = k * s;
            /* Ziel = C + Dreh(a)·k·(q), q = Bildpunkt·s - (lw/2, lh/2)  ->  Bildpunkt = (Dreh(-a)(Z - C)/k + (lw/2, lh/2)) / s */
            float ma = ca / ks, mb = sa / ks, md = -sa / ks, me = ca / ks;
            float mc = -(ma * cx + mb * cy) + lw / 2 / s, mf = -(md * cx + me * cy) + lh / 2 / s;
            float r = sqrtf(lw * lw + lh * lh) / 2 * k;
            jbdemo_bild_malen(px, w, h, jbdemo_L.mip, jbdemo_L.nmip, ks, ma, mb, mc, md, me, mf,
                              cx - r, cy - r, cx + r, cy + r, 0, 0, (float)B->w, (float)B->h);
        }
    } else if (jbdemo_S.logoArt == 1) {                /* wackeln: Streifen schwingen seitlich */
        float y0 = cy - lh / 2 + (1 - jbdemo_elastisch(t / 0.8f)) * -h + raus * raus * h * 1.2f;
        float amp = (4 + jbdemo_S.bass * 20 + jbdemo_S.kick * 22) * w / 320;
        int streifen = (int)jbdemo_max(2, jbdemo_rund(h / 100.0f));
        for (float y = 0; y < lh; y += streifen) {
            float dx = sinf(y * 0.09f + St * 7) * amp;
            float v0 = y / s, v1 = jbdemo_min((float)B->h, (y + streifen) / s);
            if (v0 >= v1) continue;
            jbdemo_logo_hin(px, w, h, cx - lw / 2 + dx, y0 + y, s, s, v0, v1);
        }
    } else {                                           /* Explosion: Pixel fliegen zusammen und auseinander */
        float pxs = jbdemo_max(1, ceilf(jbdemo_L.schritt * s));
        JbdemoMaske *M = &P->M;
        jbdemo_m_start(M, P->maske, w, h);
        int farbe = -1;
        static const uint32_t FARBEN[4] = {0xffd23f, 0xe2462b, 0x6b1a10, 0x0b1626};
        for (int i = 0; i < jbdemo_L.nteile; i++) {
            const JbdemoTeil *p = &jbdemo_L.teile[i];
            float k = jbdemo_min(1, jbdemo_max(0, (t - p->v) / 0.9f)), e = 1 - powf(1 - k, 3);
            float x = p->sx + (p->x - p->sx) * e, y = p->sy + (p->y - p->sy) * e;
            if (raus > 0) { float r = raus * 1.5f; x += p->dx * r * B->w * 0.6f; y += (p->dy * r + r * r * 0.8f) * B->w * 0.3f; }
            if (p->f != farbe) { if (farbe >= 0) jbdemo_m_malen(M, px, FARBEN[farbe], 1); farbe = p->f; }
            float rx = cx + x * s, ry = cy + y * s + sinf(p->x * 0.05f + St * 6) * jbdemo_S.bass * 3;
            if (rx + pxs < 0 || ry + pxs < 0 || rx >= w || ry >= h) continue;
            jbdemo_m_rechteck(M, rx, ry, pxs, pxs);
        }
        if (farbe >= 0) jbdemo_m_malen(M, px, FARBEN[farbe], 1);
    }
}

/* ================================================================ 1. Copper-Balken + Sinus-Laufschrift */
static const float JBDEMO_BALKEN[7][3] = {{255, 60, 60}, {255, 160, 40}, {255, 230, 60}, {80, 230, 90}, {60, 170, 255}, {190, 90, 255}, {255, 90, 200}};
static const char JBDEMO_LAUFTEXT[] =
    "  ***  DAVE BOX PR\xC3\x84SENTIERT: DIE DOS-DEMO  ***  320\xC3\x97" "200 IN 256 FARBEN WIE 1993  ***  "
    "GR\xC3\x9CSSE AN ALLE MIT ADLIB, SOUND BLASTER UND GRAVIS ULTRASOUND  ***  KEIN MODEM, KEIN PROBLEM  ***  "
    "HIMEM.SYS GELADEN, 640 KB SIND GENUG  ***  ";

static void jbdemo_fuellen(uint32_t *p, int n, uint32_t c) { for (int i = 0; i < n; i++) p[i] = c; }

static void jbdemo_copper(JbdemoLeinwand *P, float dt)
{
    (void)dt;
    int pw = P->pw, ph = P->ph;
    uint32_t *pix = P->pix;
    for (int y = 0; y < ph; y++) jbdemo_fuellen(pix + y * pw, pw, jbdemo_rgb(0, 2, 14 + 34.0f * y / ph));
    int reihe[7];
    float a[7], ca[7];
    for (int i = 0; i < 7; i++) { a[i] = (float)(jbdemo_S.dreh * 1.6 + i * 0.62); ca[i] = cosf(a[i]); reihe[i] = i; }
    for (int i = 1; i < 7; i++) {                      /* stabil nach cos sortieren: hinten zuerst */
        int k = reihe[i], j = i - 1;
        while (j >= 0 && ca[reihe[j]] > ca[k]) { reihe[j + 1] = reihe[j]; j--; }
        reihe[j + 1] = k;
    }
    for (int n = 0; n < 7; n++) {
        int i = reihe[n];
        const float *f = JBDEMO_BALKEN[i];
        float yc = ph / 2.0f + sinf(a[i]) * ph * 0.34f * (0.5f + jbdemo_S.bass * 0.6f + jbdemo_S.kick * 0.3f);
        float hh = ph * (0.05f + 0.02f * ca[i]) * (0.5f + jbdemo_S.baender[i % 6] * 1.8f);
        int ya = (int)jbdemo_max(0, floorf(yc - hh)), yb = (int)jbdemo_min((float)ph, ceilf(yc + hh));
        for (int y = ya; y < yb; y++) {
            float k = 1 - fabsf(y + 0.5f - yc) / hh;
            if (k <= 0) continue;
            float sh = powf(k, 0.6f) * (0.65f + 0.35f * ca[i]), k2 = k * k, k4 = k2 * k2, gl = k4 * k4 * 200;
            jbdemo_fuellen(pix + y * pw, pw, jbdemo_rgb(jbdemo_kl(f[0] * sh + gl), jbdemo_kl(f[1] * sh + gl), jbdemo_kl(f[2] * sh + gl)));
        }
    }
}

static void jbdemo_laufschrift(uint32_t *px, int w, int h, JbdemoLeinwand *P, float dt)
{
    int fs = (int)jbdemo_rund(h * 0.2f);
    if (!P->lauf.p || P->laufFs != fs || (!P->laufText && jb_text_fn)) {
        jbdemo_bild_frei(&P->lauf);
        int tw = (int)ceilf(jbdemo_breite(JBDEMO_LAUFTEXT, fs));
        if (tw < 1) tw = 1;
        int W = tw + w, H = (int)ceilf(fs * 1.35f);
        P->lauf.w = W; P->lauf.h = H; P->lauf.p = calloc((size_t)W * H, 4);
        float *mb = calloc((size_t)W * H, sizeof(float));
        JbdemoMaske M;
        jbdemo_m_start(&M, mb, W, H);
        for (int k = 0; k < 2; k++) {
            float ox = k ? (float)tw : 0;
            jbdemo_text_maske(&M, JBDEMO_LAUFTEXT, fs, ox + fs * 0.08f, jbdemo_oben_mitte(H / 2.0f + fs * 0.08f, fs), 0);
            jbdemo_m_malen_bild(&M, &P->lauf, 0x6b1a10);
            jbdemo_text_maske(&M, JBDEMO_LAUFTEXT, fs, ox, jbdemo_oben_mitte(H / 2.0f, fs), 0);
            jbdemo_m_malen_bild(&M, &P->lauf, 0xffd23f);
        }
        free(mb);
        P->laufFs = fs; P->laufTw = tw; P->laufText = jb_text_fn != NULL;
    }
    const JbdemoBild *L = &P->lauf;
    int tw = P->laufTw;
    P->scroll = fmodf(P->scroll + dt * w * 0.32f * (0.8f + jbdemo_S.bass * 1.2f + jbdemo_S.kick), (float)tw);
    float amp = h * 0.2f * (0.35f + jbdemo_S.bass * 0.9f + jbdemo_S.kick * 0.5f), St = (float)jbdemo_S.t;
    for (int sx = 0; sx < w; sx += 4) {                /* Scheiben von 4 Pixeln, pixelig (ohne Glättung) */
        int src = (int)floorf(P->scroll + sx) % tw;
        float y = h / 2.0f - L->h / 2.0f + sinf(src * 0.018f + St * 2.4f) * amp;
        for (int Y = (int)ceilf(y - 0.5f); Y + 0.5f < y + L->h; Y++) {
            if (Y < 0 || Y >= h) continue;
            int zeile = (int)floorf(Y + 0.5f - y);
            if (zeile < 0 || zeile >= L->h) continue;
            const uint8_t *q = L->p + ((size_t)zeile * L->w + src) * 4;
            uint32_t *z = px + Y * w + sx;
            for (int i = 0; i < 4 && sx + i < w; i++, q += 4) {
                if (!q[3]) continue;
                int k = 255 - q[3];
                uint32_t c = z[i];
                z[i] = jb_rgb(q[0] + (JBD_R(c) * k + 127) / 255, q[1] + (JBD_G(c) * k + 127) / 255, q[2] + (JBD_B(c) * k + 127) / 255);
            }
        }
    }
}

/* ================================================================ 2. Glenz-Stern vor Sternenflug */
static void jbdemo_sternenflug(JbdemoLeinwand *P, float dt)
{
    int pw = P->pw, ph = P->ph;
    uint32_t *pix = P->pix;
    jbdemo_fuellen(pix, pw * ph, jbdemo_rgb(2, 4, 16));
    if (!P->sterneOk) {
        for (int i = 0; i < 140; i++) { P->sterne[i][0] = jb_zufall() * 2 - 1; P->sterne[i][1] = jb_zufall() * 2 - 1; P->sterne[i][2] = jb_zufall(); }
        P->sterneOk = 1;
    }
    float v = dt * (0.15f + jbdemo_S.bass * 1.6f + jbdemo_S.kick * 2.5f);
    for (int i = 0; i < 140; i++) {
        float *s = P->sterne[i];
        s[2] -= v;
        if (s[2] <= 0.02f) { s[2] = 1; s[0] = jb_zufall() * 2 - 1; s[1] = jb_zufall() * 2 - 1; }
        int x = (int)jbdemo_rund(pw / 2.0f + s[0] / s[2] * pw * 0.3f), y = (int)jbdemo_rund(ph / 2.0f + s[1] / s[2] * ph * 0.3f);
        if (x < 0 || y < 0 || x >= pw || y >= ph) continue;
        float k = jbdemo_kl(255 * (1 - s[2]) * 1.3f);
        pix[y * pw + x] = jbdemo_rgb(k, k, jbdemo_kl(k + 30));
    }
}

static const float JBDEMO_WUERFEL[8][3] = {{-1, -1, -1}, {1, -1, -1}, {1, 1, -1}, {-1, 1, -1}, {-1, -1, 1}, {1, -1, 1}, {1, 1, 1}, {-1, 1, 1}};
static const int JBDEMO_FLAECHEN[6][7] = {{0, 1, 2, 3, 0, 0, -1}, {5, 4, 7, 6, 0, 0, 1}, {4, 0, 3, 7, -1, 0, 0}, {1, 5, 6, 2, 1, 0, 0}, {4, 5, 1, 0, 0, -1, 0}, {3, 2, 6, 7, 0, 1, 0}};

static void jbdemo_glenz(JbdemoLeinwand *P)
{
    int pw = P->pw, ph = P->ph;
    float t = (float)jbdemo_S.dreh;
    float spitze = 0.1f + jbdemo_S.bass * 1.2f + jbdemo_S.kick * 0.7f;
    float ax = t * 0.7f, ay = t * 0.93f + jbdemo_S.bass * 0.5f, az = t * 0.31f;
    float cx_ = cosf(ax), sx_ = sinf(ax), cy_ = cosf(ay), sy_ = sinf(ay), cz_ = cosf(az), sz_ = sinf(az);
#define JBDEMO_DREH(px_, py_, pz_, o) do { \
        float y1 = (py_) * cx_ - (pz_) * sx_, z1 = (py_) * sx_ + (pz_) * cx_; \
        float x2 = (px_) * cy_ + z1 * sy_, z2 = -(px_) * sy_ + z1 * cy_; \
        (o)[0] = x2 * cz_ - y1 * sz_; (o)[1] = x2 * sz_ + y1 * cz_; (o)[2] = z2; } while (0)
    float sk = jbdemo_min((float)pw, ph * 1.6f) * 0.15f * (1 + jbdemo_S.bass * 0.15f + jbdemo_S.kick * 0.2f);
    float ecken[8][3];
    for (int i = 0; i < 8; i++) JBDEMO_DREH(JBDEMO_WUERFEL[i][0], JBDEMO_WUERFEL[i][1], JBDEMO_WUERFEL[i][2], ecken[i]);
    struct { float p[3][2], z, licht; int i; } d[24];
    int n = 0;
    for (int fl = 0; fl < 6; fl++) {
        const int *F = JBDEMO_FLAECHEN[fl];
        float m[3], e = 1 + spitze;
        JBDEMO_DREH(F[4] * e, F[5] * e, F[6] * e, m);
        for (int k = 0; k < 4; k++) {
            const float *A = ecken[F[k]], *Bp = ecken[F[(k + 1) % 4]], *C = m;
            float ux = Bp[0] - A[0], uy = Bp[1] - A[1], uz = Bp[2] - A[2], vx = C[0] - A[0], vy = C[1] - A[1], vz = C[2] - A[2];
            float nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx, nl = sqrtf(nx * nx + ny * ny + nz * nz);
            if (nl == 0) nl = 1;
            const float *ps[3] = {A, Bp, C};
            for (int j = 0; j < 3; j++) {
                float f = 4.5f / (4.5f + ps[j][2]);
                d[n].p[j][0] = pw / 2.0f + ps[j][0] * sk * f; d[n].p[j][1] = ph / 2.0f + ps[j][1] * sk * f;
            }
            d[n].z = (A[2] + Bp[2] + C[2]) / 3; d[n].licht = fabsf(nz / nl); d[n].i = n;
            n++;
        }
    }
#undef JBDEMO_DREH
    int reihe[24];
    for (int i = 0; i < 24; i++) reihe[i] = i;
    for (int i = 1; i < 24; i++) {                     /* stabil nach z absteigend (hinten zuerst) */
        int k = reihe[i], j = i - 1;
        while (j >= 0 && d[reihe[j]].z < d[k].z) { reihe[j + 1] = reihe[j]; j--; }
        reihe[j + 1] = k;
    }
    JbdemoMaske *M = &P->M;
    jbdemo_m_start(M, P->maske, pw, ph);
    for (int r = 0; r < 24; r++) {
        int k = reihe[r];
        const float *f = d[k].i % 2 ? JBDEMO_GELB : JBDEMO_ROT;
        float l = 0.35f + 0.65f * d[k].licht, kk = jbdemo_S.kick;
        float q[6] = {d[k].p[0][0], d[k].p[0][1], d[k].p[1][0], d[k].p[1][1], d[k].p[2][0], d[k].p[2][1]};
        jbdemo_m_vieleck(M, q, 3);
        jbdemo_m_malen(M, P->pix, jbdemo_css(jbdemo_kl(f[0] * l + 90 * kk), jbdemo_kl(f[1] * l + 90 * kk), jbdemo_kl(f[2] * l + 120 * kk)), 0.55f);
    }
}

/* ================================================================ 3. Rotozoomer mit Dave-Box-Kacheln */
static uint32_t jbdemo_KACHEL[64 * 64];
static int jbdemo_kachel_bereit, jbdemo_kachel_text;
static void jbdemo_kachel_bauen(void)
{
    uint32_t *k = jbdemo_KACHEL;
    jbdemo_fuellen(k, 64 * 64, 0x0b1626);
    jb_rechteck(k, 64, 64, 0, 0, 64, 2, 0x16305a, 1); jb_rechteck(k, 64, 64, 0, 0, 2, 64, 0x16305a, 1);
    jb_rechteck(k, 64, 64, 16, 16, 38, 38, 0xe2462b, 1);
    jb_rechteck(k, 64, 64, 12, 12, 38, 38, 0xffd23f, 1);
    if (jb_text_fn) {
        float mb[64 * 64] = {0};
        JbdemoMaske M;
        jbdemo_m_start(&M, mb, 64, 64);
        jbdemo_text_maske(&M, "D", 32, 31, jbdemo_oben_mitte(33, 32), 1);
        jbdemo_m_malen(&M, k, 0x0b1626, 1);
    }
    jbdemo_kachel_bereit = 1; jbdemo_kachel_text = jb_text_fn != NULL;
}

static void jbdemo_rotozoom(JbdemoLeinwand *P, float dt)
{
    (void)dt;
    if (!jbdemo_kachel_bereit || (!jbdemo_kachel_text && jb_text_fn)) jbdemo_kachel_bauen();
    int pw = P->pw, ph = P->ph;
    uint32_t *pix = P->pix;
    double t = jbdemo_S.t;
    float zoom = jbdemo_max(0.3f, (float)((1.15 + 0.85 * sin(t * 0.37)) * (1 - jbdemo_S.bass * 0.45f - jbdemo_S.kick * 0.3f)));
    float a = (float)(jbdemo_S.dreh * 0.6 + sin(t * 0.2) * 1.5), ca = cosf(a) * zoom, sa = sinf(a) * zoom;
    float ox = (float)fmod(t * 22, 64 * 4096.0), oy = (float)fmod(t * 13, 64 * 4096.0);   /* Vielfache von 64: gleiches Muster */
    float cx = pw / 2.0f, cy = ph / 2.0f;
    int hell = jbdemo_S.kick > 0.35f;
    for (int y = 0; y < ph; y++) {
        float u = (0 - cx) * ca - (y - cy) * sa + ox, v = (0 - cx) * sa + (y - cy) * ca + oy;
        uint32_t *z = pix + y * pw;
        for (int x = 0; x < pw; x++) {
            uint32_t c = jbdemo_KACHEL[(((int)v & 63) << 6) | ((int)u & 63)];
            z[x] = hell ? jb_rgb(JBD_R(c) + 50, JBD_G(c) + 50, JBD_B(c) + 70) : c;
            u += ca; v += sa;
        }
    }
}

/* ================================================================ 4. Twister vor Moiré-Ringen */
static void jbdemo_twister(JbdemoLeinwand *P, float dt)
{
    (void)dt;
    static const float FARBEN[4][3] = {{255, 210, 63}, {226, 70, 43}, {235, 235, 225}, {60, 120, 230}};
    int pw = P->pw, ph = P->ph;
    uint32_t *pix = P->pix;
    float t = (float)jbdemo_S.t;
    float ax = pw / 2.0f + sinf(t * 0.7f) * pw * 0.3f, ay = ph / 2.0f + cosf(t * 0.9f) * ph * 0.3f;
    float bx = pw / 2.0f + sinf(t * 0.53f + 2) * pw * 0.3f, by = ph / 2.0f + cosf(t * 0.61f + 1) * ph * 0.3f;
    float ring = 0.42f * 100 / jbdemo_max(45, (float)ph) * (1 + jbdemo_S.bass * 0.7f + jbdemo_S.kick * 0.5f);
    uint32_t c0 = jbdemo_rgb(8, 14, 40), c1 = jbdemo_rgb(22, 40, 90);
    for (int y = 0; y < ph; y++) {
        uint32_t *z = pix + y * pw;
        float dya = (y - ay) * (y - ay), dyb = (y - by) * (y - by);
        for (int x = 0; x < pw; x++) {
            float d1 = sqrtf((x - ax) * (x - ax) + dya) * ring, d2 = sqrtf((x - bx) * (x - bx) + dyb) * ring;
            z[x] = (((int)d1 ^ (int)d2) & 1) ? c1 : c0;
        }
    }
    float R = pw * 0.11f * (0.8f + jbdemo_S.bass * 0.7f + jbdemo_S.kick * 0.4f), xs[4];
    float dreh = (float)(jbdemo_S.dreh * 1.6);
    for (int y = 0; y < ph; y++) {
        float yn = (float)y / ph;
        float a = dreh + sinf(yn * 3 + t * 1.1f) * (0.8f + jbdemo_S.bass * 3.5f + jbdemo_S.kick * 2);
        float mx = pw / 2.0f + sinf(yn * 2.2f + t * 0.8f) * pw * 0.14f;
        for (int k = 0; k < 4; k++) xs[k] = mx + sinf(a + k * (float)JBDEMO_PI / 2) * R;
        uint32_t *z = pix + y * pw;
        for (int k = 0; k < 4; k++) {
            float x1 = xs[k], x2 = xs[(k + 1) & 3];
            if (x2 <= x1) continue;
            float l = 0.3f + 0.7f * (x2 - x1) / (R * 1.42f);
            const float *f = FARBEN[k];
            uint32_t c = jbdemo_rgb(jbdemo_kl(f[0] * l), jbdemo_kl(f[1] * l), jbdemo_kl(f[2] * l));
            uint32_t kante = jbdemo_rgb(jbdemo_kl(f[0] * l * 0.5f), jbdemo_kl(f[1] * l * 0.5f), jbdemo_kl(f[2] * l * 0.5f));
            int a1 = (int)jbdemo_max(0, ceilf(x1)), a2 = (int)jbdemo_min((float)pw, ceilf(x2));
            for (int x = a1; x < a2; x++) z[x] = (x == a1 || x == a2 - 1) ? kante : c;
        }
    }
}

/* ================================================================ 5. Voxel-Landschaft */
static struct { int bereit; uint8_t H[65536], CR[65536], CG[65536], CB[65536]; int nz; float z[256], n[256]; } *jbdemo_K;

static void jbdemo_karte_bauen(void)
{
    jbdemo_K = calloc(1, sizeof *jbdemo_K);
    const int N = 256;
    double W = JBDEMO_PI * 2 / N;
    float *roh = malloc(sizeof(float) * N * N);
    int64_t s = 3;
    for (int y = 0; y < N; y++)
        for (int x = 0; x < N; x++) {
            s = (s * 16807) % 2147483647;
            roh[y * N + x] = (float)(0.5 + 0.24 * sin(x * W * 3 + sin(y * W * 2) * 1.6) + 0.16 * sin(y * W * 5 + x * W * 2)
                                     + 0.09 * sin((x + y) * W * 7) + ((double)s / 2147483647 - 0.5) * 0.012);
        }
    const float WASSER = 0.33f;
    for (int y = 0; y < N; y++)
        for (int x = 0; x < N; x++) {
            int i = y * N + x;
            float v = roh[i], hang = (roh[y * N + ((x + 1) & 255)] - v) * 10;
            float lv = jbdemo_max(v, WASSER);
            jbdemo_K->H[i] = (uint8_t)jbdemo_rund(jbdemo_min(1, lv) * 255);
            float f[3];
            if (v < WASSER) { f[0] = 30; f[1] = 70 + 40 * (v / WASSER); f[2] = 160; }
            else if (v < 0.37f) { f[0] = 200; f[1] = 180; f[2] = 110; }
            else if (v < 0.6f) { if (v < 0.48f) { f[0] = 50; f[1] = 140; f[2] = 45; } else { f[0] = 35; f[1] = 105; f[2] = 40; } }
            else if (v < 0.86f) { f[0] = 120; f[1] = 95; f[2] = 70; }
            else { f[0] = 235; f[1] = 235; f[2] = 245; }      /* Schnee */
            float l = v < WASSER ? 1 : jbdemo_max(0.45f, jbdemo_min(1.4f, 1 - hang));
            jbdemo_K->CR[i] = (uint8_t)jbdemo_kl(f[0] * l); jbdemo_K->CG[i] = (uint8_t)jbdemo_kl(f[1] * l); jbdemo_K->CB[i] = (uint8_t)jbdemo_kl(f[2] * l);
        }
    free(roh);
    /* Strahlschritte sind in jeder Spalte gleich: einmal vorab (z und Nebel) */
    double z = 2, dz = 0.5;
    int n = 0;
    while (z < 260 && n < 256) { jbdemo_K->z[n] = (float)z; jbdemo_K->n[n] = (float)pow(z / 260, 1.4); n++; z += dz; dz *= 1.024; }
    jbdemo_K->nz = n;
    jbdemo_K->bereit = 1;
}

static void jbdemo_voxel(JbdemoLeinwand *P, float dt)
{
    (void)dt;
    if (!jbdemo_K) jbdemo_karte_bauen();
    int pw = P->pw, ph = P->ph;
    uint32_t *pix = P->pix;
    const uint8_t *H = jbdemo_K->H, *CR = jbdemo_K->CR, *CG = jbdemo_K->CG, *CB = jbdemo_K->CB;
    int hor = (int)jbdemo_rund(ph * 0.4f);
    const float himmelR = 240, himmelG = 130, himmelB = 110;
    if (!P->vhimmel) {
        P->vhimmel = malloc(sizeof(uint32_t) * ph * 2);
        for (int y = 0; y < ph * 2; y++) {
            float t = jbdemo_min(1, y / (hor + ph * 0.1f + ph * 0.5f)), e = t * t;
            P->vhimmel[y] = jbdemo_rgb(10 + (himmelR - 10) * e, 10 + (himmelG - 10) * e, 50 + (himmelB - 50) * e);
        }
    }
    int kipp = (int)jbdemo_rund(ph * 0.5f + jbdemo_S.vy * ph * 0.35f);    /* Himmel kippt mit */
    for (int y = 0; y < ph; y++) {
        int i = y + kipp;
        jbdemo_fuellen(pix + y * pw, pw, P->vhimmel[i < 0 ? 0 : i > ph * 2 - 1 ? ph * 2 - 1 : i]);
    }
    float hm = 0.45f * (1 + jbdemo_S.bass * 0.6f + jbdemo_S.kick * 0.3f);
    float boden = H[(((int64_t)jbdemo_S.camY & 255) << 8) | ((int64_t)jbdemo_S.camX & 255)] * hm;
    float ziel = jbdemo_max(boden + 30, 95 + (float)sin(jbdemo_S.t * 0.45) * 45) + jbdemo_S.kick * 25;   /* Sturzflug durch die Täler */
    float alt = jbdemo_S.camH;
    jbdemo_S.camH += (ziel - jbdemo_S.camH) * 0.06f;
    jbdemo_S.vy += ((jbdemo_S.camH - alt) - jbdemo_S.vy) * 0.2f;
    float k = ph * 0.7f, fov = 1.1f, versatz = hor + jbdemo_S.vy * ph * 0.35f, camH = jbdemo_S.camH;
    double camX = jbdemo_S.camX, camY = jbdemo_S.camY;
    for (int i = 0; i < pw; i++) {
        float q = ((float)i / pw - 0.5f) * fov;
        double a = jbdemo_S.winkel + q, dx = cos(a), dy = sin(a);
        float korr = 1 / cosf(q);
        int ybuf = ph;
        for (int s = 0; s < jbdemo_K->nz && ybuf > 0; s++) {
            float z = jbdemo_K->z[s], zz = z * korr;
            int mx = (int)((int64_t)(camX + dx * zz) & 255), my = (int)((int64_t)(camY + dy * zz) & 255), idx = (my << 8) | mx;
            int ys = (int)floorf((camH - H[idx] * hm) / z * k + versatz);
            if (ys < ybuf) {
                float n = jbdemo_K->n[s];
                uint32_t c = jbdemo_rgb(CR[idx] + (himmelR - CR[idx]) * n, CG[idx] + (himmelG - CG[idx]) * n, CB[idx] + (himmelB - CB[idx]) * n);
                for (int y = ys < 0 ? 0 : ys; y < ybuf; y++) pix[y * pw + i] = c;
                ybuf = ys < 0 ? 0 : ys;
            }
        }
    }
}

/* ================================================================ 6. Metaballs mit Palettenrotation */
static void jbdemo_metaballs(JbdemoLeinwand *P, float dt)
{
    (void)dt;
    int pw = P->pw, ph = P->ph;
    uint32_t *pix = P->pix;
    float t = (float)jbdemo_S.t, kugeln[15];
    for (int i = 0; i < 5; i++) {
        float r = ph * (0.05f + jbdemo_S.baender[i] * 0.16f);
        kugeln[i * 3] = pw / 2.0f + sinf(t * (0.5f + i * 0.17f) + i * 1.3f) * pw * 0.36f;
        kugeln[i * 3 + 1] = ph / 2.0f + cosf(t * (0.63f + i * 0.11f) + i) * ph * 0.34f;
        kugeln[i * 3 + 2] = r * r;
    }
    int dreh = (int)(int64_t)jbdemo_S.farbe;
    uint32_t bg = jbdemo_rgb(4, 2, 18), kern = jbdemo_PAL_META[(112 + dreh) & 255];
    for (int y = 0; y < ph; y++) {
        uint32_t *z = pix + y * pw;
        float dy2[5];
        for (int k = 0; k < 5; k++) dy2[k] = (y - kugeln[k * 3 + 1]) * (y - kugeln[k * 3 + 1]) + 1;
        for (int x = 0; x < pw; x++) {
            float f = 0;
            for (int k = 0; k < 5; k++) { float dx = x - kugeln[k * 3]; f += kugeln[k * 3 + 2] / (dx * dx + dy2[k]); }
            if (f < 0.35f) { z[x] = bg; continue; }
            uint32_t c = jbdemo_PAL_META[(int)(jbdemo_min(f, 1.6f) * 70 + dreh) & 255];
            if (f < 1) { float l = (f - 0.35f) / 0.65f * 0.7f; z[x] = jbdemo_rgb(JBD_R(c) * l, JBD_G(c) * l, JBD_B(c) * l); }
            else if (f < 1.6f) z[x] = c;
            else { float l = jbdemo_min(1, (f - 1.6f) * 1.5f) * 120; z[x] = jbdemo_rgb(jbdemo_kl(JBD_R(kern) + l), jbdemo_kl(JBD_G(kern) + l), jbdemo_kl(JBD_B(kern) + l)); }
        }
    }
}

/* ================================================================ 7. Shadebobs im Kaleidoskop */
static void jbdemo_shadebobs(JbdemoLeinwand *P, float dt)
{
    (void)dt;
    int pw = P->pw, ph = P->ph, qw = (pw + 1) / 2, qh = (ph + 1) / 2;
    uint32_t *pix = P->pix;
    if (!P->bob) P->bob = calloc((size_t)qw * qh, 1);
    uint8_t *b = P->bob;
    float t = (float)(jbdemo_S.dreh * 1.3);
    for (int i = 0; i < qw * qh; i++) b[i] = b[i] > 4 ? b[i] - 4 : 0;
    int r = (int)jbdemo_max(3, jbdemo_rund(qh * 0.22f));
    float staerke = 3 + jbdemo_S.bass * 24 + jbdemo_S.kick * 20;
    for (int n = 0; n < 6; n++) {
        int bx = (int)jbdemo_rund(qw * (0.5f + 0.5f * sinf(t * (0.9f + n * 0.23f) + n * 2)));
        int by = (int)jbdemo_rund(qh * (0.5f + 0.5f * cosf(t * (1.1f + n * 0.19f) + n)));
        for (int y = -r; y <= r; y++) {
            int yy = by + y;
            if (yy < 0 || yy >= qh) continue;
            int wx = (int)floorf(sqrtf((float)(r * r - y * y)));
            for (int x = -wx; x <= wx; x++) {
                int xx = bx + x;
                if (xx < 0 || xx >= qw) continue;
                int i = yy * qw + xx;
                b[i] = (uint8_t)(int)jbdemo_min(255, b[i] + staerke);
            }
        }
    }
    for (int y = 0; y < ph; y++) {                     /* viermal gespiegelt = Kaleidoskop */
        int qy = y < qh ? y : ph - 1 - y;
        const uint8_t *q = b + qy * qw;
        uint32_t *z = pix + y * pw;
        for (int x = 0; x < pw; x++) z[x] = jbdemo_PAL_BOB[q[x < qw ? x : pw - 1 - x]];
    }
}

/* ================================================================ 8. Wasser-Wellen über dem Logo */
static void jbdemo_wasser_grund(JbdemoLeinwand *P)
{
    int pw = P->pw, ph = P->ph;
    jbdemo_logo();
    uint32_t *g = P->wgrund;
    for (int y = 0; y < ph; y++) {                     /* Verlauf #0b1626 -> #173a6e */
        float t = (y + 0.5f) / ph;
        jbdemo_fuellen(g + y * pw, pw, jb_rgb((int)lrintf(11 + 12 * t), (int)lrintf(22 + 36 * t), (int)lrintf(38 + 72 * t)));
    }
    for (int i = 0; i < pw; i += 8) jb_rechteck(g, pw, ph, i, 0, 1, ph, jb_rgb(90, 150, 255), 0.25f);
    for (int i = 0; i < ph; i += 8) jb_rechteck(g, pw, ph, 0, i, pw, 1, jb_rgb(90, 150, 255), 0.25f);
    const JbdemoBild *B = &jbdemo_L.mip[0];
    float s = jbdemo_min(pw * 0.86f / B->w, ph * 0.66f / B->h);
    jbdemo_logo_hin(g, pw, ph, (pw - B->w * s) / 2, (ph - B->h * s) / 2, s, s, 0, (float)B->h);
    P->wgrundText = jbdemo_L.mitText;
}

static void jbdemo_tropfen(JbdemoLeinwand *P, int16_t *a, int tx, int ty, float st, int r)
{
    int pw = P->pw, ph = P->ph;
    for (int y = -r; y <= r; y++)
        for (int x = -r; x <= r; x++) {
            int xx = tx + x, yy = ty + y;
            if (xx > 0 && yy > 0 && xx < pw - 1 && yy < ph - 1 && x * x + y * y <= r * r) a[yy * pw + xx] = (int16_t)(int)st;
        }
}

static void jbdemo_wasser(JbdemoLeinwand *P, float dt)
{
    (void)dt;
    int pw = P->pw, ph = P->ph, n = pw * ph;
    uint32_t *pix = P->pix;
    if (!P->welle) {
        P->welle = calloc(n, sizeof(int16_t)); P->welle2 = calloc(n, sizeof(int16_t));
        P->wgrund = malloc(sizeof(uint32_t) * n);
        jbdemo_wasser_grund(P);
    } else if (!P->wgrundText && jb_text_fn) jbdemo_wasser_grund(P);
    int16_t *a = P->welle, *b = P->welle2;
    if (jbdemo_S.neu) { int x = (int)(jb_zufall() * pw), y = (int)(jb_zufall() * ph); jbdemo_tropfen(P, a, x, y, 950, 3); }
    if (jbdemo_S.hiNeu) { int x = (int)(jb_zufall() * pw), y = (int)(jb_zufall() * ph); jbdemo_tropfen(P, a, x, y, 320, 1); }
    if (jb_zufall() < 0.05f) { int x = (int)(jb_zufall() * pw), y = (int)(jb_zufall() * ph); jbdemo_tropfen(P, a, x, y, 220, 2); }
    float t = (float)jbdemo_S.t;                       /* ein „Boot“ zieht Kreise, kräftiger im Bass */
    jbdemo_tropfen(P, a, (int)(pw / 2.0f + sinf(t * 0.8f) * pw * 0.4f), (int)(ph / 2.0f + sinf(t * 1.3f) * ph * 0.35f), 20 + jbdemo_S.bass * 200, 2);
    for (int y = 1; y < ph - 1; y++)
        for (int x = 1, i = y * pw + 1; x < pw - 1; x++, i++) {
            int v = ((a[i - 1] + a[i + 1] + a[i - pw] + a[i + pw]) >> 1) - b[i];
            b[i] = (int16_t)(v - (v >> 4));
        }
    P->welle = b; P->welle2 = a;
    const uint32_t *gr = P->wgrund;
    for (int y = 0; y < ph; y++)
        for (int x = 0, i = y * pw; x < pw; x++, i++) {
            if (y == 0 || x == 0 || y == ph - 1 || x == pw - 1) { pix[i] = gr[i]; continue; }
            int dx = b[i - 1] - b[i + 1], dy = b[i - pw] - b[i + pw];
            int sx = x + (dx >> 4), sy = y + (dy >> 4);
            sx = sx < 0 ? 0 : sx >= pw ? pw - 1 : sx; sy = sy < 0 ? 0 : sy >= ph ? ph - 1 : sy;
            uint32_t c = gr[sy * pw + sx];
            int l = dx >> 3;
            pix[i] = jb_rgb(JBD_R(c) + l, JBD_G(c) + l, JBD_B(c) + l);
        }
}

/* ================================================================ 9. Achterbahn (Fahrt in Ich-Sicht) */
/* Die Kamera sitzt im Wagen, kippt in Steilkurven und Schraubenrollen mit. */
static double jbdemo_neigung(double u)                  /* Querneigung: Kurven + Schraube alle 520 Einheiten */
{
    double krumm = -70 * 0.000121 * sin(u * 0.011) - 30 * 0.000729 * sin(u * 0.027 + 2);
    double r = krumm * 28;
    double c = fmod(fmod(u, 520) + 520, 520);
    if (c < 90) { double k = c / 90; r += JBDEMO_PI * 2 * k * k * (3 - 2 * k); }
    return r;
}

typedef struct { double p[3], f[3], r[3], u[3]; } JbdemoBasis;
static void jbdemo_basis(double u, JbdemoBasis *B)
{
    double q[3];
    jbdemo_bahn(u, B->p); jbdemo_bahn(u + 3, q);
    double fx = q[0] - B->p[0], fy = q[1] - B->p[1], fz = q[2] - B->p[2];
    double fl = sqrt(fx * fx + fy * fy + fz * fz); fx /= fl; fy /= fl; fz /= fl;
    double rx = fz, rz = -fx, rl = sqrt(rx * rx + rz * rz);
    if (rl == 0) rl = 1;
    rx /= rl; rz /= rl;                                /* rechts = f × oben(Welt) */
    double ux = rz * fy, uy = rx * fz - rz * fx, uz = -rx * fy;   /* oben = f × rechts */
    double n = jbdemo_neigung(u), c = cos(n), s = sin(n);
    B->f[0] = fx; B->f[1] = fy; B->f[2] = fz;
    B->r[0] = rx * c + ux * s; B->r[1] = uy * s; B->r[2] = rz * c + uz * s;
    B->u[0] = ux * c - rx * s; B->u[1] = uy * c; B->u[2] = uz * c - rz * s;
}
#define JBDEMO_BODEN (-48.0f)

typedef struct { float cam[3], f[3], r[3], up[3], fl, cx, cy; } JbdemoKamera;
static int jbdemo_proj(const JbdemoKamera *K, double px, double py, double pz, float *o)
{
    float ax = (float)(px - K->cam[0]), ay = (float)(py - K->cam[1]), az = (float)(pz - K->cam[2]);
    float z = ax * K->f[0] + ay * K->f[1] + az * K->f[2];
    if (z < 0.4f) return 0;
    o[0] = K->cx + (ax * K->r[0] + ay * K->r[1] + az * K->r[2]) / z * K->fl;
    o[1] = K->cy - (ax * K->up[0] + ay * K->up[1] + az * K->up[2]) / z * K->fl;
    o[2] = z;
    return 1;
}

static void jbdemo_achterbahn(JbdemoLeinwand *P, float dt)
{
    (void)dt;
    int pw = P->pw, ph = P->ph;
    uint32_t *pix = P->pix;
    JbdemoBasis B;
    jbdemo_basis(jbdemo_S.bahnS, &B);
    JbdemoKamera K;
    double camd[3];
    for (int i = 0; i < 3; i++) {
        camd[i] = B.p[i] + B.u[i] * 1.7;
        K.cam[i] = (float)camd[i]; K.f[i] = (float)B.f[i]; K.r[i] = (float)B.r[i]; K.up[i] = (float)B.u[i];
    }
    /* Kamera relativ rechnen (die Bahn läuft in z immer weiter) */
    K.cam[2] = 0;
    double z0 = camd[2];
    K.fl = pw * 0.55f; K.cx = pw / 2.0f; K.cy = ph / 2.0f;
    const float *f = K.f, *r = K.r, *up = K.up;
    /* Himmel und Boden per Strahl: kippt mit dem Wagen */
    const float nebelR = 255, nebelG = 90, nebelB = 170;
    float gz0 = (float)fmod(z0, 18.0);                 /* Schachbrett wiederholt sich alle 18 Einheiten */
    for (int y = 0; y < ph; y++) {
        float sy = -(y + 0.5f - K.cy) / K.fl;
        uint32_t *z = pix + y * pw;
        for (int xx = 0; xx < pw; xx++) {
            float sx = (xx + 0.5f - K.cx) / K.fl;
            float dx = f[0] + r[0] * sx + up[0] * sy, dy = f[1] + r[1] * sx + up[1] * sy, dz = f[2] + r[2] * sx + up[2] * sy;
            float dl = sqrtf(dx * dx + dy * dy + dz * dz), ny = dy / dl;
            if (ny >= -0.004f) {                       /* Himmel: oben Nacht, unten Glut */
                float t = jbdemo_min(1, ny * 3), e = 1 - t, e3 = e * e * e;
                z[xx] = jbdemo_rgb(10 + 230 * e3, 6 + 70 * e3, 40 + 110 * e * e);
            } else {
                float tt = (JBDEMO_BODEN - K.cam[1]) / dy, gx = K.cam[0] + dx * tt, gz = gz0 + dz * tt;
                int feld = ((int)floorf(gx / 9) + (int)floorf(gz / 9)) & 1;
                float n = jbdemo_min(1, tt * dl / 260), n2 = n * n;
                float bR = feld ? 70 : 20, bG = feld ? 10 : 4, bB = feld ? 110 : 45;
                z[xx] = jbdemo_rgb(bR + (nebelR - bR) * n2, bG + (nebelG - bG) * n2, bB + (nebelB - bB) * n2);
            }
        }
    }
    /* Schienen, Schwellen und Stützen der nächsten 160 Einheiten (hinten zuerst) */
    float glanz = 0.45f + 0.8f * jbdemo_S.kick + 0.4f * jbdemo_S.bass;
    float links[3], rechts[3];
    int hatL = 0;
    JbdemoMaske *M = &P->M;
    jbdemo_m_start(M, P->maske, pw, ph);
    for (int d = 160; d >= 1; d -= 2) {
        double u = jbdemo_S.bahnS + d;
        JbdemoBasis b;
        jbdemo_basis(u, &b);
        double p0 = b.p[0], p1 = b.p[1], p2 = b.p[2] - z0;
        float a[3], c[3];
        int okA = jbdemo_proj(&K, p0 - b.r[0] * 1.3, p1 - b.r[1] * 1.3, p2 - b.r[2] * 1.3, a);
        int okC = jbdemo_proj(&K, p0 + b.r[0] * 1.3, p1 + b.r[1] * 1.3, p2 + b.r[2] * 1.3, c);
        if (okA && okC) {
            float z = (a[2] + c[2]) / 2, nebel = jbdemo_min(1, z / 160), lw = jbdemo_max(0.6f, 3.2f / z * pw / 160);
            if ((int64_t)floor(u + 0.5) % 12 < 2) {   /* Stütze zum Boden */
                float m[3], o[3];
                if (jbdemo_proj(&K, p0, JBDEMO_BODEN, p2, m) && jbdemo_proj(&K, p0, p1 - 0.3, p2, o)) {
                    jbdemo_m_linie(M, o[0], o[1], m[0], m[1], lw * 0.8f);
                    jbdemo_m_malen(M, pix, jb_rgb(120, 140, 200), jbdemo_max(0, 0.8f - nebel * 0.6f));
                }
            }
            jbdemo_m_linie(M, a[0], a[1], c[0], c[1], lw);
            jbdemo_m_malen(M, pix, jbdemo_css(jbdemo_kl(255 * glanz), jbdemo_kl(200 * glanz), 60), 1 - nebel * 0.8f);
            if (hatL) {
                jbdemo_m_linie(M, links[0], links[1], a[0], a[1], lw * 0.9f);
                jbdemo_m_linie(M, rechts[0], rechts[1], c[0], c[1], lw * 0.9f);
                jbdemo_m_malen(M, pix, jbdemo_css(80, jbdemo_kl(230 * glanz), 255), 1 - nebel * 0.7f);
            }
        }
        hatL = okA && okC;
        if (hatL) { memcpy(links, a, sizeof a); memcpy(rechts, c, sizeof c); }
    }
}

static void jbdemo_wagen(uint32_t *px, int w, int h, JbdemoLeinwand *P, float dt)
{
    (void)dt;
    jbdemo_logo();
    float wh = h * 0.16f, ob = h - wh, ruck = (float)sin(jbdemo_S.t * 23) * (jbdemo_S.bass * 0.006f + jbdemo_S.kick * 0.02f) * h;
    JbdemoMaske *M = &P->M;
    jbdemo_m_start(M, P->maske, w, h);
    float a[8] = {w * 0.08f, h + 2 + ruck, w * 0.2f, ob + ruck, w * 0.8f, ob + ruck, w * 0.92f, h + 2 + ruck};
    jbdemo_m_vieleck(M, a, 4);
    jbdemo_m_malen(M, px, 0x6b1a10, 1);
    float b[8] = {w * 0.12f, h + 2 + ruck, w * 0.22f, ob + wh * 0.18f + ruck, w * 0.78f, ob + wh * 0.18f + ruck, w * 0.88f, h + 2 + ruck};
    jbdemo_m_vieleck(M, b, 4);
    jbdemo_m_malen(M, px, 0xe2462b, 1);
    jbdemo_m_rechteck(M, w * 0.2f, ob + ruck, w * 0.6f, jbdemo_max(1, wh * 0.1f));
    jbdemo_m_malen(M, px, 0xffd23f, 1);
    const JbdemoBild *L = &jbdemo_L.mip[0];
    float s = wh * 0.6f / L->h;
    jbdemo_logo_hin(px, w, h, w / 2.0f - L->w * s / 2, ob + wh * 0.28f + ruck, s, s, 0, (float)L->h);
}

/* ================================================================ 10. Lebensbaum: vom Keim zum blühenden Baum */
/* Wächst im Takt: jeder Bassschlag gibt einen Schub, die Äste wiegen sich zur Musik, am Ende blüht er,
   und bei Bässen fallen Blüten. Die Äste werden je Tiefe gesammelt und in einem Zug gemalt. */
#define JBDEMO_BAUM_TIEFE 9
static double jbdemo_bzufall_roh(double n) { double v = sin(n * 127.1 + 311.7) * 43758.5453; return v - floor(v); }
/* Die Zweig-Nummern sind immer dieselben: Werte einmal rechnen und merken (sin in double ist auf dem Miyoo teuer) */
#define JBDEMO_ZMERK 65536
static double *jbdemo_zmerk;
static double jbdemo_bzufall(int n)
{
    if (n < 0 || n >= JBDEMO_ZMERK) return jbdemo_bzufall_roh(n);
    if (!jbdemo_zmerk) { jbdemo_zmerk = malloc(sizeof(double) * JBDEMO_ZMERK); for (int i = 0; i < JBDEMO_ZMERK; i++) jbdemo_zmerk[i] = -1; }
    if (jbdemo_zmerk[n] < 0) jbdemo_zmerk[n] = jbdemo_bzufall_roh(n);
    return jbdemo_zmerk[n];
}
static const uint32_t JBDEMO_BLUETEN[4] = {0xffd23f, 0xe2462b, 0xff7ac8, 0xfff4c0};

typedef struct { float *p; int n, cap; } JbdemoListe;
static JbdemoListe jbdemo_segs[JBDEMO_BAUM_TIEFE], jbdemo_spitzen;
static inline void jbdemo_dazu(JbdemoListe *l, float a, float b, float c, float d, int k)
{
    if (l->n + k > l->cap) { l->cap = l->cap ? l->cap * 2 : 1024; l->p = realloc(l->p, sizeof(float) * l->cap); }
    l->p[l->n++] = a; l->p[l->n++] = b; l->p[l->n++] = c;
    if (k == 4) l->p[l->n++] = d;
}

static float jbdemo_wachs, jbdemo_wiegen, jbdemo_wphase;
static void jbdemo_zweig(float x0, float y0, float w, float len, int tiefe, int id)
{
    float lv = jbdemo_min(1, jbdemo_wachs - tiefe);
    if (lv <= 0) return;
    float sw = sinf(jbdemo_wphase + tiefe * 0.8f + (float)jbdemo_bzufall(id) * 3) * jbdemo_wiegen * (tiefe + 1) * 0.35f;
    float ww = w + sw, l = len * lv;
    float x1 = x0 + sinf(ww) * l, y1 = y0 - cosf(ww) * l;
    jbdemo_dazu(&jbdemo_segs[tiefe], x0, y0, x1, y1, 4);
    if (lv < 1 || tiefe == JBDEMO_BAUM_TIEFE - 1) { jbdemo_dazu(&jbdemo_spitzen, x1, y1, (float)id, 0, 3); return; }
    int n = jbdemo_bzufall(id * 3 + 1) < 0.25 ? 3 : 2;
    for (int k = 0; k < n; k++) {
        int kid = id * 3 + k + 1;
        float spreiz = (n == 2 ? (k ? 1 : -1) : (k - 1)) * (0.38f + (float)jbdemo_bzufall(kid) * 0.32f);
        jbdemo_zweig(x1, y1, ww + spreiz, len * (0.7f + (float)jbdemo_bzufall(kid + 5) * 0.12f), tiefe + 1, kid);
    }
}

static void jbdemo_baum(JbdemoLeinwand *P, float dt)
{
    int pw = P->pw, ph = P->ph;
    uint32_t *pix = P->pix;
    int boden = (int)jbdemo_rund(ph * 0.86f);
    for (int y = 0; y < ph; y++) {                     /* Nachthimmel, Hügel */
        float t = (float)y / ph;
        uint32_t c = y < boden ? jbdemo_rgb(6 + 40 * t * t, 8 + 20 * t * t, 30 + 60 * t) : jbdemo_rgb(14, 30 - 10.0f * (y - boden) / (ph - boden), 18);
        jbdemo_fuellen(pix + y * pw, pw, c);
    }
    if (!P->hsOk) {
        for (int i = 0; i < 50; i++) {
            P->hsx[i] = (int)(jbdemo_bzufall(i) * pw); P->hsy[i] = (int)(jbdemo_bzufall(i + 99) * boden * 0.8); P->hsk[i] = (float)jbdemo_bzufall(i + 7);
        }
        P->hsOk = 1;
    }
    float St = (float)jbdemo_S.t;
    for (int i = 0; i < 50; i++) {
        float k = P->hsk[i];
        float v = jbdemo_kl(80 + 175 * k * (0.5f + 0.5f * sinf(St * 2 + k * 9)) * (0.4f + jbdemo_S.hoch * 1.2f + jbdemo_S.funkeln));
        pix[P->hsy[i] * pw + P->hsx[i]] = jbdemo_rgb(v, v, jbdemo_kl(v + 30));
    }

    float g = jbdemo_S.baum, sk = ph / 100.0f, cx = pw / 2.0f;
    /* Keim: leuchtet in der Erde, platzt auf (radialer Verlauf in einem Rechteck) */
    float keim = jbdemo_min(1, g / 0.07f);
    float glut = (0.4f + jbdemo_S.bass * 0.6f) * (1 - jbdemo_max(0, (g - 0.3f) * 2));
    if (glut > 0) {
        float R = 14 * sk * (0.6f + keim), rx0 = cx - 20 * sk, ry0 = boden - 20 * sk, rx1 = rx0 + 40 * sk, ry1 = ry0 + 40 * sk;
        float a0 = roundf(0.8f * glut * 255) / 255;
        for (int y = (int)floorf(ry0); y < (int)ceilf(ry1); y++) {
            if (y < 0 || y >= ph) continue;
            float dy = y + 0.5f - boden, oy = jbdemo_min(y + 1.0f, ry1) - jbdemo_max((float)y, ry0);
            for (int x = (int)floorf(rx0); x < (int)ceilf(rx1); x++) {
                if (x < 0 || x >= pw) continue;
                float dx = x + 0.5f - cx, d = sqrtf(dx * dx + dy * dy);
                if (d >= R) continue;
                float t = d / R, a = a0 * (1 - t) * oy * (jbdemo_min(x + 1.0f, rx1) - jbdemo_max((float)x, rx0));
                uint32_t q = pix[y * pw + x];
                float cr = 255, cg = 230 + (200 - 230) * t, cb = 120 + (60 - 120) * t;
                pix[y * pw + x] = jb_rgb((int)(JBD_R(q) + (cr - JBD_R(q)) * a + 0.5f), (int)(JBD_G(q) + (cg - JBD_G(q)) * a + 0.5f),
                                         (int)(JBD_B(q) + (cb - JBD_B(q)) * a + 0.5f));
            }
        }
    }
    JbdemoMaske *M = &P->M;
    jbdemo_m_start(M, P->maske, pw, ph);
    jbdemo_m_ellipse(M, cx, boden + 1.5f * sk, 3 * sk, 2 * sk);
    jbdemo_m_malen(M, pix, 0xc98a3a, 1);
    /* Äste */
    jbdemo_wachs = jbdemo_max(0, (g - 0.04f) / 0.96f) * JBDEMO_BAUM_TIEFE;
    jbdemo_wiegen = 0.02f + jbdemo_S.bass * 0.22f + jbdemo_S.kick * 0.12f;
    jbdemo_wphase = (float)fmod(jbdemo_S.t * 1.7, 2 * JBDEMO_PI);
    for (int t = 0; t < JBDEMO_BAUM_TIEFE; t++) jbdemo_segs[t].n = 0;
    jbdemo_spitzen.n = 0;
    jbdemo_zweig(cx, (float)boden, 0, ph * 0.2f, 0, 1);
    for (int t = 0; t < JBDEMO_BAUM_TIEFE; t++) {
        const JbdemoListe *s = &jbdemo_segs[t];
        if (!s->n) continue;
        float k = (float)t / (JBDEMO_BAUM_TIEFE - 1);
        float lw = jbdemo_max(0.5f, powf((float)(JBDEMO_BAUM_TIEFE - t), 1.35f) * 0.32f * sk);
        for (int i = 0; i < s->n; i += 4) jbdemo_m_linie(M, s->p[i], s->p[i + 1], s->p[i + 2], s->p[i + 3], lw);
        jbdemo_m_malen(M, pix, jbdemo_css(jbdemo_kl(110 - 50 * k), jbdemo_kl(70 + 110 * k), jbdemo_kl(40 + 20 * k)), 1);
    }
    const float *sp = jbdemo_spitzen.p;
    int nsp = jbdemo_spitzen.n;
    /* Blüten an den Spitzen, pulsieren mit den Höhen */
    if (g > 0.78f) {
        float bl = jbdemo_min(1, (g - 0.78f) / 0.15f), r = jbdemo_max(0.8f, (0.9f + jbdemo_S.hoch * 2 + jbdemo_S.kick * 1.4f) * bl * sk);
        for (int f = 0; f < 4; f++) {
            for (int i = 0; i < nsp; i += 3) if (((int)sp[i + 2] & 3) == f) jbdemo_m_ellipse(M, sp[i], sp[i + 1], r, r);
            jbdemo_m_malen(M, pix, JBDEMO_BLUETEN[f], 1);
        }
    }
    /* fallende Blüten bei Bässen */
    if (g > 0.85f && jbdemo_S.neu)
        for (int i = 0; i < 8 && nsp; i++) {
            int j = (int)(jb_zufall() * nsp / 3) * 3;
            if (P->nfallen % 256 == 0) P->fallen = realloc(P->fallen, sizeof(JbdemoBluete) * (P->nfallen + 256));
            JbdemoBluete *b = &P->fallen[P->nfallen++];
            b->x = sp[j]; b->y = sp[j + 1]; b->v = 6 + jb_zufall() * 8; b->f = JBDEMO_BLUETEN[(int)sp[j + 2] & 3]; b->p = jb_zufall() * 6;
        }
    int m = 0;
    for (int i = 0; i < P->nfallen; i++) {
        JbdemoBluete *b = &P->fallen[i];
        if ((b->y += b->v * dt * sk) < boden) P->fallen[m++] = *b;
    }
    P->nfallen = m;
    float gr = jbdemo_max(1, sk);
    for (int i = 0; i < m; i++) {
        const JbdemoBluete *b = &P->fallen[i];
        jbdemo_m_rechteck(M, b->x + sinf(St * 3 + b->p) * 3 * sk, b->y, gr, gr);
        jbdemo_m_malen(M, pix, b->f, 1);
    }
}

/* ================================================================ Textmodus-Start */
static const char *const JBDEMO_BOOT[9][2] = {
    {"C:\\>", "cd davebox"}, {"C:\\DAVEBOX>", "demo.exe /vga /adlib"}, {"", ""},
    {"#", "DAVE BOX DEMO   Version 1.0"}, {"#", "VGA 320\xC3\x97" "200, 256 Farben ....... OK"},
    {"#", "Sound Blaster an Port 220h .... OK"}, {"#", "Speicher: 640 KB, 1 frei ...... OK"}, {"", ""}, {"#", "Lade Effekte ..."},
};

static int jbdemo_zeichen(const char *t)               /* Länge in Zeichen (wie text.length) */
{
    int n = 0;
    for (const unsigned char *s = (const unsigned char *)t; *s; s++) if ((*s & 0xC0) != 0x80) n++;
    return n;
}

static void jbdemo_boot(uint32_t *px, int w, int h, JbdemoLeinwand *P)
{
    jbdemo_fuellen(px, w * h, 0);
    int fs = (int)jbdemo_max(7, jbdemo_rund(h / 13.0f)), zh = (int)jbdemo_rund(fs * 1.25f), mx = (int)jbdemo_rund(fs * 0.6f);
    int oben = h < 150 ? (int)jbdemo_rund(h * 0.24f) : (int)jbdemo_rund(fs * 0.5f);   /* im Player unter dem Auswahlknopf */
    int passt = (h - oben) / zh;
    if (passt < 1) passt = 1;
    float zeit = jbdemo_S.intro * 30;                  /* 30 Zeichen pro Sekunde */
    struct { char text[80]; uint32_t farbe; } zeilen[9];
    int nz = 0, cursor = 1;
    for (int b = 0; b < 9; b++) {
        if (zeit <= 0) break;
        const char *vor = JBDEMO_BOOT[b][0], *text = JBDEMO_BOOT[b][1];
        int tippen = strcmp(vor, "#") != 0, laenge = jbdemo_zeichen(text);
        int n = tippen ? (laenge < (int)floorf(zeit) ? laenge : (int)floorf(zeit)) : laenge;
        char *z = zeilen[nz].text;
        z[0] = 0;
        if (tippen) strcpy(z, vor);
        const char *s = text;                          /* die ersten n Zeichen */
        for (int k = 0; k < n && *s; k++) { do s++; while ((*s & 0xC0) == 0x80); }
        strncat(z, text, (size_t)(s - text));
        zeilen[nz].farbe = tippen ? 0xaaaaaa : 0x55ffff;
        nz++;
        if (tippen && n < laenge) { cursor = 1; zeit = 0; break; }
        zeit -= tippen ? laenge + 7 : 9;
        cursor = zeit > 0;
        if (cursor && nz == 9) break;
    }
    /* Schrift wie am PC fett und gleich breit („DejaVu Sans Mono“): jedes Zeichen in seiner Zelle */
    float zelle = fs * 0.602f;
    int erste = nz > passt ? nz - passt : 0;
    for (int i = erste; i < nz; i++) {
        if (!jb_text_fn) break;
        const char *s = zeilen[i].text;
        int k = 0;
        while (*s) {
            char ein[5] = {0};
            int l = 1;
            while (l < 4 && (s[l] & 0xC0) == 0x80) l++;
            memcpy(ein, s, l);
            s += l;
            if (ein[0] != ' ')
                jb_text_fn(px, w, h, ein, (int)lrintf(mx + (k + 0.5f) * zelle), (int)lrintf(jbdemo_oben_top((float)(oben + (i - erste) * zh), fs)),
                           fs, 1, 1, zeilen[i].farbe, 255);
            k++;
        }
    }
    JbdemoMaske *M = &P->M;
    jbdemo_m_start(M, P->maske, w, h);
    if (cursor && ((int)(jbdemo_S.t * 3) % 2) && nz > erste) {
        int n = jbdemo_zeichen(zeilen[nz - 1].text);
        jbdemo_m_rechteck(M, mx + n * zelle, oben + (nz - 1 - erste) * zh + fs * 0.8f, fs * 0.6f, fs * 0.18f);
        jbdemo_m_malen(M, px, 0xaaaaaa, 1);
    }
    float aus = jbdemo_max(0, (jbdemo_S.intro - (JBDEMO_INTRO - 0.35f)) / 0.35f);   /* am Ende: Bild fällt zu einem Strich zusammen */
    if (aus > 0) {
        jbdemo_fuellen(px, w * h, 0);
        float sh = jbdemo_max(2, h * (1 - aus) * 0.5f);
        jbdemo_m_rechteck(M, w * aus * 0.3f, h / 2.0f - sh / 2, w * (1 - aus * 0.6f), sh);
        jbdemo_m_malen(M, px, 0xffffff, jbdemo_max(0, 1 - aus * 0.5f));
    }
}

/* ================================================================ Ablaufliste */
typedef void (*JbdemoPixel)(JbdemoLeinwand *, float);
typedef void (*JbdemoOben)(uint32_t *, int, int, JbdemoLeinwand *, float);
static const struct { JbdemoPixel pixel; int vektor; JbdemoOben oben; } JBDEMO_SZ[JBDEMO_SZENEN] = {
    {jbdemo_copper, 0, jbdemo_laufschrift}, {jbdemo_achterbahn, 0, jbdemo_wagen}, {jbdemo_sternenflug, 1, NULL},
    {jbdemo_rotozoom, 0, NULL}, {jbdemo_twister, 0, NULL}, {jbdemo_voxel, 0, NULL}, {jbdemo_metaballs, 0, NULL},
    {jbdemo_shadebobs, 0, NULL}, {jbdemo_wasser, 0, NULL}, {jbdemo_baum, 0, NULL},
};

static void jb_demo_zeichnen(uint32_t *px, int w, int h, float dt, JbLeinwand *c)
{
    jbdemo_paletten();
    jbdemo_klang(dt);
    JbdemoLeinwand *P = jbdemo_vorbereiten(c, w, h);
    if (jbdemo_S.intro < JBDEMO_INTRO) jbdemo_boot(px, w, h, P);
    else {
        int nr = jbdemo_S.szene;
        JBDEMO_SZ[nr].pixel(P, dt);
        if (JBDEMO_SZ[nr].vektor) jbdemo_glenz(P);
        /* groß ziehen (pixelig), Stoß im Takt: Bild springt kurz heran und wackelt */
        int pw = P->pw, ph = P->ph;
        float z = 1 + jbdemo_S.kick * 0.1f + jbdemo_S.bass * 0.025f;
        float rx = (jb_zufall() - 0.5f) * jbdemo_S.kick * w * 0.035f;
        float ry = (jb_zufall() - 0.5f) * jbdemo_S.kick * h * 0.035f;
        float ox = (w - w * z) / 2 + rx, oy = (h - h * z) / 2 + ry, sxk = pw / (w * z), syk = ph / (h * z);
        int *spalte = P->spalte;
        for (int x = 0; x < w; x++) {
            int q = (int)floorf((x + 0.5f - ox) * sxk);
            spalte[x] = q < 0 ? 0 : q >= pw ? pw - 1 : q;
        }
        for (int y = 0; y < h; y++) {
            int q = (int)floorf((y + 0.5f - oy) * syk);
            q = q < 0 ? 0 : q >= ph ? ph - 1 : q;
            const uint32_t *zq = P->pix + q * pw;
            uint32_t *zz = px + y * w;
            for (int x = 0; x < w; x++) zz[x] = zq[spalte[x]];
        }
        if (JBDEMO_SZ[nr].oben) JBDEMO_SZ[nr].oben(px, w, h, P, dt);
        if (jbdemo_S.logoAn) jbdemo_logo_zeigen(px, w, h, P);
        if (jbdemo_S.blitz > 0.01f) jb_rechteck(px, w, h, 0, 0, w, h, 0xffffff, jbdemo_min(1, jbdemo_S.blitz));
    }
    /* Röhrenzeilen: jede zweite Zeile rgba(0,0,0,0.24) */
    for (int y = 1; y < h; y += 2) {
        uint32_t *z = px + y * w;
        for (int x = 0; x < w; x++) {
            uint32_t q = z[x];
            z[x] = ((q >> 16 & 255) * 194 / 255) << 16 | ((q >> 8 & 255) * 194 / 255) << 8 | ((q & 255) * 194 / 255);
        }
    }
}
