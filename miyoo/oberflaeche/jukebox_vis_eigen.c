/* Dave OS – eigene Ansicht für „DOS-Musik“: Synthwave (1:1 wie web/jukebox_vis_eigen.js am PC)
   Angemeldet wie am PC (jbVisAnmelden):
     id   "synthwave"
     name "Synthwave"
     text "Neon-Sonne, Berge und Gitter im 80er-Stil"
   80er-Neon wie auf alten Plattenhüllen: eine gestreifte Sonne sinkt hinter Berge, die aus dem Spektrum
   wachsen (außen Bass, innen Höhen), ein Neon-Gitter fliegt auf einen zu und pumpt im Bass, Sterne
   funkeln mit den Höhen, und über allem liegen die Zeilen eines Röhrenmonitors.
   Gerechnet wird Pixel für Pixel in halber Auflösung (160×45 im Player, 160×100 im Vollbild) und groß
   gezogen – pixelig wie VGA. Wird nach jukebox_vis_basis.c eingebunden (eine Übersetzungseinheit). */

#define JBSW_ID "synthwave"
#define JBSW_NAME "Synthwave"
#define JBSW_TEXT "Neon-Sonne, Berge und Gitter im 80er-Stil"

/* Klangzustand: Player und Vollbild teilen ihn (wie S am PC) */
static struct {
    float zeit, bass, schlag, kick, hoehen, funkeln, fahrt, phase, streifen;
    float baender[6], spitzen[6], mittelB[6];
    unsigned char vorher[JB_BINS];
    float fluss, flussH, seit;
    int hiNeu;
    float bergSpitze, bergBoden, bergZeit;
    int bereit;
} jbsw_S;

static const float JBSW_BAENDER[6][2] = {{0, 0.01f}, {0.01f, 0.03f}, {0.03f, 0.07f}, {0.07f, 0.15f}, {0.15f, 0.3f}, {0.3f, 0.6f}};

/* JS: rgb(r,g,b) mit „& 255“ schneidet ab (ToInt32), klemm begrenzt auf 0..255 */
static inline float jbsw_klemm(float v) { return v < 0 ? 0 : v > 255 ? 255 : v; }
static inline uint32_t jbsw_rgb(float r, float g, float b)
{
    return (uint32_t)((int)r & 255) << 16 | (uint32_t)((int)g & 255) << 8 | (uint32_t)((int)b & 255);
}
static inline float jbsw_max(float a, float b) { return a > b ? a : b; }
static inline float jbsw_min(float a, float b) { return a < b ? a : b; }

/* Klang einmal pro Bild auswerten. Jedes Band regelt seinen Pegel selbst nach (leise Stücke schlagen genauso
   aus), schneller Anstieg, kurzes Abklingen; Schläge erkennt der spektrale Fluss (Energiezuwachs im Bass). */
static void jbsw_klang(float dt)
{
    if (!jbsw_S.bereit) {
        memset(&jbsw_S, 0, sizeof jbsw_S);
        jbsw_S.zeit = -1; jbsw_S.seit = 9; jbsw_S.bergSpitze = 0.3f; jbsw_S.bergBoden = 0.1f; jbsw_S.bergZeit = -1;
        for (int k = 0; k < 6; k++) jbsw_S.spitzen[k] = 0.2f;
        jbsw_S.bereit = 1;
    }
    if (jbsw_S.zeit == jbv.t) return;
    jbsw_S.zeit = jbv.t;
    const unsigned char *f = jbv.freq;
    float fluss = 0, flussHoch = 0;
    {
        unsigned char *vb = jbsw_S.vorher;
        int nb = (int)(JB_BINS * 0.03f), h0 = (int)(JB_BINS * 0.2f), h1 = (int)(JB_BINS * 0.5f);
        if (nb < 2) nb = 2;
        for (int i = 0; i < nb; i++) { int d = f[i] - vb[i]; if (d > 0) fluss += d; }
        for (int i = h0; i < h1; i++) { int d = f[i] - vb[i]; if (d > 0) flussHoch += d; }
        fluss /= nb * 255.0f; flussHoch /= (h1 - h0) * 255.0f;
        memcpy(vb, f, JB_BINS);
    }
    for (int k = 0; k < 6; k++) {
        float roh = jb_energie(JBSW_BAENDER[k][0], JBSW_BAENDER[k][1]);
        jbsw_S.spitzen[k] = jbsw_max(jbsw_max(roh, jbsw_S.spitzen[k] - dt * 0.12f), 0.1f);
        jbsw_S.mittelB[k] += (roh - jbsw_S.mittelB[k]) * jbsw_min(1, dt * 1.2f);
        float boden = jbsw_S.mittelB[k] * 0.92f;
        float n = jbsw_min(1, powf(jbsw_max(0, roh - boden) / jbsw_max(0.04f, jbsw_S.spitzen[k] - boden), 1.2f));
        jbsw_S.baender[k] = n > jbsw_S.baender[k] ? n : jbsw_max(n, jbsw_S.baender[k] - dt * 4);
    }
    float bass = jbsw_max(jbsw_S.baender[0], jbsw_S.baender[1]), hoch = (jbsw_S.baender[4] + jbsw_S.baender[5]) / 2;
    jbsw_S.bass = bass > jbsw_S.bass ? bass : jbsw_max(bass, jbsw_S.bass - dt * 3.5f);
    jbsw_S.hoehen = hoch > jbsw_S.hoehen ? hoch : jbsw_max(hoch, jbsw_S.hoehen - dt * 5);
    jbsw_S.fluss += (fluss - jbsw_S.fluss) * jbsw_min(1, dt * 2.5f);
    jbsw_S.flussH += (flussHoch - jbsw_S.flussH) * jbsw_min(1, dt * 2.5f);
    jbsw_S.seit += dt; jbsw_S.hiNeu = 0;
    if (fluss > jbsw_S.fluss * 1.5f + 0.012f && jbsw_S.bass > 0.35f && jbsw_S.seit > 0.16f) { jbsw_S.schlag = 1; jbsw_S.kick = 1; jbsw_S.seit = 0; }
    if (flussHoch > jbsw_S.flussH * 1.6f + 0.008f && jbsw_S.hoehen > 0.3f) { jbsw_S.hiNeu = 1; jbsw_S.funkeln = 1; }
    jbsw_S.schlag = jbsw_max(0, jbsw_S.schlag - dt * 3.2f);
    jbsw_S.kick = jbsw_max(0, jbsw_S.kick - dt * 6);
    jbsw_S.funkeln = jbsw_max(0, jbsw_S.funkeln - dt * 8);
    jbsw_S.fahrt += dt * (0.7f + jbsw_S.bass * 5 + jbsw_S.kick * 6);
    jbsw_S.streifen += dt * (0.2f + jbsw_S.bass * 1.5f + jbsw_S.kick * 2);
    jbsw_S.phase += dt;
}

/* Puffer je Leinwand (wie c._sw am PC) */
typedef struct { int x, y; float h, p; } JbswStern;
typedef struct {
    int w, h, pw, ph, hy, nsterne;
    uint32_t *pix;              /* pw×ph */
    float *himmel;              /* hy×3 */
    JbswStern *sterne;
    float *gestalt, *berge, *roh;
    uint16_t *zeilen;           /* w×h: Helligkeit 0..256 nach Röhrenzeilen und Randabdunklung */
    int *spalte;                /* Hilfstabelle fürs Großziehen */
} JbswLeinwand;

static void jbsw_frei(void *p)
{
    JbswLeinwand *P = p;
    if (!P) return;
    free(P->pix); free(P->himmel); free(P->sterne); free(P->gestalt); free(P->berge); free(P->roh);
    free(P->zeilen); free(P->spalte); free(P);
}

/* Puffer, Himmelsfarben, Sterne und Röhrenzeilen je Leinwandgröße einmal anlegen */
static JbswLeinwand *jbsw_vorbereiten(JbLeinwand *c, int w, int h)
{
    int pw = (w + 1) / 2, ph = (h + 1) / 2;
    JbswLeinwand *P = c->zustand;
    if (P && c->frei == jbsw_frei && P->pw == pw && P->ph == ph && P->w == w && P->h == h) return P;
    if (c->zustand && c->frei) c->frei(c->zustand);
    P = c->zustand = calloc(1, sizeof *P);
    c->frei = jbsw_frei;
    P->w = w; P->h = h; P->pw = pw; P->ph = ph;
    int hy = P->hy = (int)roundf(ph * 0.6f);                      /* Horizont */
    P->pix = calloc((size_t)pw * ph, 4);
    P->himmel = malloc(sizeof(float) * 3 * (hy > 0 ? hy : 1));
    for (int y = 0; y < hy; y++) {
        float t = (float)y / hy, glut = powf(t, 5);
        P->himmel[y * 3] = 8 + 90 * t + 150 * glut;
        P->himmel[y * 3 + 1] = 2 + 14 * t + 40 * glut;
        P->himmel[y * 3 + 2] = 28 + 70 * t + 40 * glut;
    }
    int64_t s = 7;                                                 /* feste Zufallsfolge wie am PC */
    #define JBSW_ZUFALL() ((double)(s = (s * 16807) % 2147483647) / 2147483647.0)
    int n = 0;
    while (n < (double)pw * hy / 55) n++;
    P->nsterne = n;
    P->sterne = malloc(sizeof(JbswStern) * (n ? n : 1));
    for (int i = 0; i < n; i++) {
        JbswStern *st = &P->sterne[i];
        st->x = (int)floor(JBSW_ZUFALL() * pw);
        st->y = (int)floor(JBSW_ZUFALL() * hy * 0.8);
        st->h = (float)(0.3 + JBSW_ZUFALL() * 0.7);
        st->p = (float)(JBSW_ZUFALL() * 6.3);
    }
    #undef JBSW_ZUFALL
    P->gestalt = malloc(sizeof(float) * pw);                       /* feste Bergform, spiegelgleich */
    for (int x = 0; x < pw; x++) {
        float d = fabsf(x - pw / 2.0f) / (pw / 2.0f);
        P->gestalt[x] = 0.55f + 0.25f * sinf(d * 23) + 0.2f * sinf(d * 57 + 1);
    }
    P->berge = calloc(pw, sizeof(float));
    P->roh = calloc(pw, sizeof(float));
    /* Röhrenzeilen: jede zweite Zeile rgba(0,0,0,0.32), darüber Randabdunklung (radialer Verlauf 0 -> 0.55) */
    P->zeilen = malloc(sizeof(uint16_t) * w * h);
    float r0 = (w < h ? w : h) * 0.35f, r1 = (w > h ? w : h) * 0.62f;
    for (int y = 0; y < h; y++)
        for (int x = 0; x < w; x++) {
            float a1 = (y & 1) ? roundf(0.32f * 255) / 255 : 0;  /* Canvas speichert 8 Bit Deckkraft */
            float d = hypotf(x + 0.5f - w / 2.0f, y + 0.5f - h / 2.0f), t = (d - r0) / (r1 - r0);
            t = t < 0 ? 0 : t > 1 ? 1 : t;
            float a2 = roundf(0.55f * t * 255) / 255;
            float a = a1 + a2 * (1 - a1);
            P->zeilen[y * w + x] = (uint16_t)lrintf((1 - a) * 256);
        }
    P->spalte = malloc(sizeof(int) * w);
    return P;
}

static void jb_synthwave_zeichnen(uint32_t *px, int w, int h, float dt, JbLeinwand *c)
{
    jbsw_klang(dt);
    JbswLeinwand *P = jbsw_vorbereiten(c, w, h);
    int pw = P->pw, ph = P->ph, hy = P->hy;
    uint32_t *pix = P->pix;
    float *berge = P->berge, *roh = P->roh, *gestalt = P->gestalt;
    const unsigned char *f = jbv.freq;
    float cx = pw / 2.0f, schlag = jbsw_S.kick;

    /* --- Berge aus dem Spektrum: außen Bass, zur Mitte hin Höhen, die Mitte bleibt frei für die Sonne */
    float maxH = hy * 0.62f;
    float fMax = 0, fSum = 0;                                     /* Pegel der Berge selbst nachregeln */
    for (int x = 0; x < pw; x++) {
        float d = fabsf(x + 0.5f - cx) / cx;
        float huelle = d < 0.18f ? 0 : jbsw_min(1, (d - 0.18f) / 0.5f);
        int i = (int)floorf(2 + powf(1 - d, 2.2f) * JB_BINS * 0.22f);
        float v = (f[i] + f[i + 1] + f[i + 2]) / 765.0f;
        fMax = jbsw_max(fMax, v); fSum += v;
        v = jbsw_min(1, jbsw_max(0, (v - jbsw_S.bergBoden) / jbsw_max(0.05f, jbsw_S.bergSpitze - jbsw_S.bergBoden)));
        roh[x] = (gestalt[x] * 0.25f + v * 1.0f) * huelle * maxH;
    }
    if (jbsw_S.bergZeit != jbv.t) {
        jbsw_S.bergZeit = jbv.t;
        jbsw_S.bergSpitze = jbsw_max(jbsw_max(fMax, jbsw_S.bergSpitze - dt * 0.1f), 0.12f);
        jbsw_S.bergBoden += (fSum / pw * 0.8f - jbsw_S.bergBoden) * jbsw_min(1, dt * 1.2f);
    }
    for (int x = 0; x < pw; x++) {                                /* etwas glätten, sonst zackt es zu sehr */
        float ziel = (roh[x > 0 ? x - 1 : x] + 2 * roh[x] + roh[x < pw - 1 ? x + 1 : x]) / 4;
        berge[x] = ziel > berge[x] ? berge[x] + (ziel - berge[x]) * 0.85f : jbsw_max(ziel, berge[x] - dt * maxH * 2.6f);
    }

    /* --- Himmel, Sonne, Berge */
    float r = ph * 0.32f * (0.92f + jbsw_S.bass * 0.16f + schlag * 0.14f), sy = hy - r * 0.15f;
    float glow = r * 1.9f, streifen = jbsw_S.streifen;
    float glowK = 0.35f + jbsw_S.bass * 0.5f + schlag * 0.6f;
    float kanteR = 60 + 195 * jbsw_max(jbsw_S.hoehen, jbsw_S.funkeln);
    for (int y = 0; y < hy; y++) {
        const float *hm = P->himmel + y * 3;
        float dy = (y - sy) / r;
        int o = y * pw;
        /* Sonnenstreifen: hängt nur an der Zeile */
        float sw = dy * 6 + streifen;
        int luecke = dy > -0.45f && (sw - floorf(sw)) < (dy + 0.45f) * 0.6f;
        float st = (dy + 1) / 2;
        for (int x = 0; x < pw; x++) {
            float R = hm[0], G = hm[1], B = hm[2];
            float dx = (x + 0.5f - cx) / r, dd = dx * dx + dy * dy;
            if (dd < 1) {                                         /* Sonne: gelb oben, pink unten, Streifen unten */
                if (!luecke) { R = 255; G = 225 - 190 * st; B = 70 + 90 * st; }
            } else {
                float e = sqrtf(dd) * r;
                if (e < glow) { float k = 1 - e / glow; float k2 = k * k * glowK; R += 255 * k2; G += 50 * k2; B += 120 * k2; }
            }
            float hoehe = hy - berge[x];
            if (y >= hoehe) {                                     /* Berg davor, mit Neonkante */
                if (y < hoehe + 1) { R = kanteR; G = 220; B = 255; }
                else { float t = (y - hoehe) / (berge[x] + 1); R = 40 - 25 * t; G = 6; B = 70 - 30 * t; }
            }
            pix[o + x] = jbsw_rgb(jbsw_klemm(R), jbsw_klemm(G), jbsw_klemm(B));
        }
    }
    for (int i = 0; i < P->nsterne; i++) {                        /* Sterne funkeln mit den Höhen */
        const JbswStern *s = &P->sterne[i];
        int o = s->y * pw + s->x;
        if (s->y >= hy - berge[s->x]) continue;
        float dx = (s->x - cx) / r, dy = (s->y - sy) / r;
        if (dx * dx + dy * dy < 1.4f) continue;
        float k = s->h * (0.35f + 0.65f * fabsf(sinf(jbsw_S.phase * (1.5f + s->h * 3) + s->p))) * (0.3f + jbsw_S.hoehen * 1.3f + jbsw_S.funkeln);
        float v = jbsw_klemm(255 * k);
        pix[o] = jbsw_rgb(v, v, jbsw_klemm(v + 40));
    }

    /* --- Horizontlinie und Neon-Gitter, das auf einen zufliegt (Linien weich gerechnet, sonst flimmert es) */
    float hell = 0.45f + 0.9f * schlag + 0.4f * jbsw_S.bass;
    if (hy < ph) {
        uint32_t hl = jbsw_rgb(255, jbsw_klemm(110 + 120 * schlag), 230);
        for (int x = 0; x < pw; x++) pix[hy * pw + x] = hl;
    }
    float tief = (float)(ph - hy), K = tief * 1.6f, fahrt = jbsw_S.fahrt, breit = K * 0.3f;
    float lR = 255 * hell, lG = (40 + 110 * schlag) * hell, lB = 215 * hell;
    float rs = r * 1.3f;
    for (int y = hy + 1; y < ph; y++) {
        float dz = (float)(y - hy), zA = K / (dz - 0.5f), zB = K / (dz + 0.5f), zm = K / dz;
        float nah = dz / tief, fern = 1 - nah;                    /* nah: 0 am Horizont .. 1 vorn */
        float u = zm + fahrt, uf = u - floorf(u);
        float quer = jbsw_max(0, 1 - jbsw_min(uf, 1 - uf) / jbsw_max(0.0001f, zA - zB));
        float schritt = zm / breit;                               /* Weltbreite je Pixel */
        float dicht = schritt > 0.28f ? jbsw_min(1, (schritt - 0.28f) * 1.8f) : 0;
        float sicht = 0.25f + 0.75f * jbsw_min(1, nah * 2.2f);
        float ff = fern * fern;
        float g0R = 14 + 40 * fern, g0G = 2 + 6 * fern, g0B = 32 + 30 * fern;
        int o = y * pw;
        for (int x = 0; x < pw; x++) {
            float wx = (x + 0.5f - cx) * schritt, wf = wx - floorf(wx);
            float senk = jbsw_max(0, 1 - jbsw_min(wf, 1 - wf) / schritt);
            senk += (0.45f - senk) * dicht;                       /* ganz hinten nur noch Schimmer */
            float a = jbsw_min(1, jbsw_max(quer, senk)) * sicht;
            float sx = (x + 0.5f - cx) / rs, spiegel = jbsw_max(0, 1 - sx * sx) * ff;
            float gR = g0R + 150 * spiegel, gG = g0G + 50 * spiegel, gB = g0B + 60 * spiegel;
            pix[o + x] = jbsw_rgb(jbsw_klemm(gR + (lR - gR) * a), jbsw_klemm(gG + (lG - gG) * a), jbsw_klemm(gB + (lB - gB) * a));
        }
    }

    /* --- groß ziehen (pixelig), Stoß im Takt: Bild springt kurz heran und wackelt */
    float z = 1 + jbsw_S.kick * 0.09f + jbsw_S.bass * 0.02f;
    float rx = (jb_zufall() - 0.5f) * jbsw_S.kick * w * 0.03f, ry = (jb_zufall() - 0.5f) * jbsw_S.kick * h * 0.03f;
    float ox = (w - w * z) / 2 + rx, oy = (h - h * z) / 2 + ry, sxk = pw / (w * z), syk = ph / (h * z);
    int *spalte = P->spalte;
    for (int x = 0; x < w; x++) {
        int q = (int)floorf((x + 0.5f - ox) * sxk);
        spalte[x] = q < 0 ? 0 : q >= pw ? pw - 1 : q;
    }
    for (int y = 0; y < h; y++) {
        int q = (int)floorf((y + 0.5f - oy) * syk);
        q = q < 0 ? 0 : q >= ph ? ph - 1 : q;
        const uint32_t *zq = pix + q * pw;
        uint32_t *zz = px + y * w;
        for (int x = 0; x < w; x++) zz[x] = zq[spalte[x]];
    }
    float blitz = jbsw_S.kick * 0.22f + jbsw_S.funkeln * 0.05f;
    if (blitz > 0.02f) jb_rechteck(px, w, h, 0, 0, w, h, 0xffbef0, blitz);
    /* Röhrenzeilen drüber */
    const uint16_t *zl = P->zeilen;
    for (int i = 0; i < w * h; i++) {
        uint32_t q = px[i], k = zl[i];
        px[i] = ((q >> 16 & 255) * k >> 8) << 16 | ((q >> 8 & 255) * k >> 8) << 8 | ((q & 255) * k >> 8);
    }
}
