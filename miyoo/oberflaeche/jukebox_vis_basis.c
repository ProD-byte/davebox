/* Dave OS – Grundlage der Visualisierungen für „DOS-Musik“ (1:1 wie web/jukebox_vis.js am PC).
   Reines C ohne SDL: die Ansichten malen in einen Puffer aus Uint32-Pixeln 0x00RRGGBB.
   Leinwände wie am PC: 320×90 im Player, 320×200 im Vollbild.

   Klangdaten wie die Web-Audio-AnalyserNode am PC (fftSize 2048, smoothingTimeConstant 0,72,
   minDecibels -100, maxDecibels -30, Blackman-Fenster):
     jbv.freq[1024]  – getByteFrequencyData (0..255)
     jbv.welle[2048] – getByteTimeDomainData (128 = Stille)
     jbv.t           – laufende Zeit in Sekunden (wie jbVis.t)
   Eine Ansicht: void zeichnen(Uint32 *px, int w, int h, float dt, JbLeinwand *c)
     c->zustand: eigener Speicher je Leinwand (wie c._puffer am PC), beim ersten Aufruf NULL. */
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>

#define JB_FFT 2048
#define JB_BINS (JB_FFT / 2)

typedef struct {
    float t;
    unsigned char freq[JB_BINS];
    unsigned char welle[JB_FFT];
    float glatt[JB_BINS];             /* geglättete Beträge (wie AnalyserNode) */
} JbVis;
static JbVis jbv;

typedef struct {
    int w, h;
    void *zustand;                    /* gehört der Ansicht */
    void (*frei)(void *);             /* gibt zustand frei (beim Ansichtswechsel), darf NULL sein */
} JbLeinwand;

/* Text für Ansichten, die Schrift brauchen (die Oberfläche setzt das; im Test darf es NULL bleiben):
   schreibt t in den Puffer, groesse in Pixeln, fett 0/1, ausrichtung 0 links / 1 mitte / 2 rechts,
   rgb 0x00RRGGBB, alpha 0..255. Rückgabe: Breite in Pixeln. */
static int (*jb_text_fn)(uint32_t *px, int w, int h, const char *t, int x, int y, int groesse, int fett,
                         int ausrichtung, uint32_t rgb, int alpha);
/* Textbreite ohne zu malen */
static int (*jb_textbreite_fn)(const char *t, int groesse, int fett);

static inline uint32_t jb_rgb(int r, int g, int b)
{
    r = r < 0 ? 0 : r > 255 ? 255 : r; g = g < 0 ? 0 : g > 255 ? 255 : g; b = b < 0 ? 0 : b > 255 ? 255 : b;
    return (uint32_t)r << 16 | (uint32_t)g << 8 | (uint32_t)b;
}
static inline float jb_zufall(void) { return (float)rand() / ((float)RAND_MAX + 1.0f); }   /* Math.random() */

/* fillRect mit Deckkraft a (0..1) wie Canvas-fillStyle "rgba(...)" */
static void jb_rechteck(uint32_t *px, int w, int h, int x, int y, int rw, int rh, uint32_t farbe, float a)
{
    if (x < 0) { rw += x; x = 0; }
    if (y < 0) { rh += y; y = 0; }
    if (x + rw > w) rw = w - x;
    if (y + rh > h) rh = h - y;
    if (rw <= 0 || rh <= 0) return;
    int fr = farbe >> 16 & 255, fg = farbe >> 8 & 255, fb = farbe & 255, k = (int)(a * 256 + 0.5f);
    for (int j = y; j < y + rh; j++) {
        uint32_t *z = px + j * w + x;
        if (k >= 256) for (int i = 0; i < rw; i++) z[i] = farbe;
        else for (int i = 0; i < rw; i++) {
            uint32_t q = z[i];
            int r = q >> 16 & 255, g = q >> 8 & 255, b = q & 255;
            z[i] = jb_rgb(r + ((fr - r) * k >> 8), g + ((fg - g) * k >> 8), b + ((fb - b) * k >> 8));
        }
    }
}

/* Linie (Canvas stroke, lineWidth 1 oder 2) */
static void jb_linie(uint32_t *px, int w, int h, float x0, float y0, float x1, float y1, uint32_t farbe, int breite)
{
    float dx = x1 - x0, dy = y1 - y0;
    int n = (int)(fabsf(dx) > fabsf(dy) ? fabsf(dx) : fabsf(dy)) + 1;
    for (int i = 0; i <= n; i++) {
        int x = (int)(x0 + dx * i / n), y = (int)(y0 + dy * i / n);
        for (int a = 0; a < breite; a++)
            for (int b = 0; b < breite; b++) {
                int xx = x + a - breite / 2, yy = y + b - breite / 2;
                if (xx >= 0 && xx < w && yy >= 0 && yy < h) px[yy * w + xx] = farbe;
            }
    }
}

/* Kleinen Puffer (sw×sh) pixelig auf w×h ziehen (drawImage mit imageSmoothingEnabled = false) */
static void jb_hochziehen(const uint32_t *q, int sw, int sh, uint32_t *px, int w, int h)
{
    for (int y = 0; y < h; y++) {
        const uint32_t *zq = q + (y * sh / h) * sw;
        uint32_t *z = px + y * w;
        for (int x = 0; x < w; x++) z[x] = zq[x * sw / w];
    }
}

/* Energie im Frequenzbereich (Bruchteile 0..1 des Spektrums) -> 0..1, wie jbEnergie am PC */
static float jb_energie(float von, float bis)
{
    int a = (int)floorf(von * JB_BINS), b = (int)floorf(bis * JB_BINS);
    if (b < a + 1) b = a + 1;
    float s = 0;
    for (int i = a; i < b; i++) s += jbv.freq[i];
    return s / (b - a) / 255.0f;
}

/* Aus den letzten 2048 Samples (mono, -1..1) die Werte wie die AnalyserNode rechnen; spielt = 0: Stille */
static void jb_analyse(const float *samples, int spielt, float dt)
{
    jbv.t += dt;
    if (!spielt) { memset(jbv.freq, 0, sizeof jbv.freq); memset(jbv.welle, 128, sizeof jbv.welle); memset(jbv.glatt, 0, sizeof jbv.glatt); return; }
    static float re[JB_FFT], im[JB_FFT], fenster[JB_FFT];
    static int bereit;
    if (!bereit) {
        for (int i = 0; i < JB_FFT; i++) {             /* Blackman (alpha 0,16) wie im Web-Audio-Standard */
            float x = (float)i / JB_FFT;
            fenster[i] = 0.42f - 0.5f * cosf(2 * (float)M_PI * x) + 0.08f * cosf(4 * (float)M_PI * x);
        }
        bereit = 1;
    }
    for (int i = 0; i < JB_FFT; i++) {
        float v = samples[i];
        int b = (int)(128 * (v + 1));
        jbv.welle[i] = b < 0 ? 0 : b > 255 ? 255 : b;
        re[i] = v * fenster[i]; im[i] = 0;
    }
    for (int i = 1, j = 0; i < JB_FFT; i++) {          /* Bit-Umkehr */
        int bit = JB_FFT >> 1;
        for (; j & bit; bit >>= 1) j ^= bit;
        j ^= bit;
        if (i < j) { float t = re[i]; re[i] = re[j]; re[j] = t; }
    }
    for (int len = 2; len <= JB_FFT; len <<= 1) {
        float wl = -2 * (float)M_PI / len;
        float wr = cosf(wl), wi = sinf(wl);
        for (int i = 0; i < JB_FFT; i += len) {
            float cr = 1, ci = 0;
            for (int k = 0; k < len / 2; k++) {
                int a = i + k, b = a + len / 2;
                float xr = re[b] * cr - im[b] * ci, xi = re[b] * ci + im[b] * cr;
                re[b] = re[a] - xr; im[b] = im[a] - xi;
                re[a] += xr; im[a] += xi;
                float t = cr * wr - ci * wi; ci = cr * wi + ci * wr; cr = t;
            }
        }
    }
    for (int i = 0; i < JB_BINS; i++) {
        float betrag = sqrtf(re[i] * re[i] + im[i] * im[i]) / JB_FFT;
        jbv.glatt[i] = 0.72f * jbv.glatt[i] + 0.28f * betrag;
        float db = 20 * log10f(jbv.glatt[i] + 1e-12f);
        float v = 255 * (db + 100) / 70;                /* minDecibels -100 .. maxDecibels -30 */
        jbv.freq[i] = v < 0 ? 0 : v > 255 ? 255 : (unsigned char)v;
    }
}
