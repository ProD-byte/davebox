/* Dave OS – „♫ DOS-Musik“, der Musik-Player wie am PC (web/jukebox.js), mit Tasten bedient.
   Links: Quellen (Zophar · Archive · Spiele · Eigene), Suche, Alben. Rechts: Cover, Album, Titel,
   ⏮ ▶/⏸ ⏭, Spulleiste mit Zeit, Visualisierung (wie am PC, auch im Vollbild) und die Titel.
   Spielt weiter, wenn das Fenster zu ist (Lauftext unten); startet ein Spiel, hört sie auf.
   Wiedergabe: jukebox_kern.c, Visualisierungen: jukebox_vis.c. */
#include "jukebox_vis.c"

/* ---------------- Visualisierung an die Oberfläche anschließen ---------------- */
#define JBV_MAX_GROESSEN 8
static TTF_Font *jbv_schriften[2][64];

static TTF_Font *jbv_schrift(int groesse, int fett)
{
    if (groesse < 6) groesse = 6;
    if (groesse > 63) groesse = 63;
    if (!jbv_schriften[fett][groesse])
        jbv_schriften[fett][groesse] = schrift(ui_ordner, fett ? "DejaVuSans-Bold.ttf" : "DejaVuSans.ttf", groesse);
    return jbv_schriften[fett][groesse];
}

static int jbv_textbreite(const char *t, int groesse, int fett)
{
    int w = 0, h = 0;
    TTF_SizeUTF8(jbv_schrift(groesse, fett), t, &w, &h);
    return w;
}

/* Text in einen Ansichts-Puffer (für Demo und Synthwave): weich über den Inhalt geblendet */
static int jbv_text(uint32_t *px, int w, int h, const char *t, int x, int y, int groesse, int fett, int ausrichtung,
                    uint32_t rgb, int alpha)
{
    SDL_Color f = {rgb >> 16 & 255, rgb >> 8 & 255, rgb & 255, 0};
    SDL_Surface *s = TTF_RenderUTF8_Blended(jbv_schrift(groesse, fett), t, f);
    if (!s) return 0;
    int bw = s->w;
    if (ausrichtung == 1) x -= bw / 2; else if (ausrichtung == 2) x -= bw;
    SDL_LockSurface(s);
    SDL_PixelFormat *fm = s->format;
    for (int j = 0; j < s->h; j++) {
        int yy = y + j;
        if (yy < 0 || yy >= h) continue;
        Uint32 *q = (Uint32 *)((Uint8 *)s->pixels + j * s->pitch);
        for (int i = 0; i < s->w; i++) {
            int xx = x + i;
            if (xx < 0 || xx >= w) continue;
            int a = ((q[i] & fm->Amask) >> fm->Ashift) * alpha / 255;
            if (!a) continue;
            uint32_t z = px[yy * w + xx];
            int r = z >> 16 & 255, g = z >> 8 & 255, b = z & 255;
            px[yy * w + xx] = jb_rgb(r + ((f.r - r) * a >> 8), g + ((f.g - g) * a >> 8), b + ((f.b - b) * a >> 8));
        }
    }
    SDL_UnlockSurface(s);
    SDL_FreeSurface(s);
    return bw;
}

static int jbv_ansicht;                         /* gewählte Ansicht (gemerkt wie localStorage am PC) */
static JbLeinwand jbv_player = {320, 90, NULL, NULL}, jbv_voll = {320, 200, NULL, NULL};
static uint32_t *jbv_px_player, *jbv_px_voll;
static Uint32 jbv_zuletzt;

static void jbv_ansicht_laden(void)
{
    static int geladen;
    if (geladen) return;
    geladen = 1;
    jb_text_fn = jbv_text;
    jb_textbreite_fn = jbv_textbreite;
    char p[512], id[32] = "";
    snprintf(p, sizeof p, "%s/../daten/jb_ansicht", ui_ordner);
    FILE *f = fopen(p, "r");
    if (f) { if (fscanf(f, "%31s", id) != 1) id[0] = 0; fclose(f); }
    for (int i = 0; i < JB_ANSICHTEN_ANZAHL; i++) if (!strcmp(id, JB_ANSICHTEN[i].id)) jbv_ansicht = i;
    jbv_px_player = calloc(320 * 90, 4);
    jbv_px_voll = calloc(320 * 200, 4);
}

static void jbv_leinwand_leeren(JbLeinwand *c, uint32_t *px)
{
    if (c->zustand && c->frei) c->frei(c->zustand);
    c->zustand = NULL; c->frei = NULL;
    memset(px, 0, c->w * c->h * 4);
}

static void jbv_setzen(int i)
{
    jbv_ansicht = (i + JB_ANSICHTEN_ANZAHL) % JB_ANSICHTEN_ANZAHL;
    jbv_leinwand_leeren(&jbv_player, jbv_px_player);
    jbv_leinwand_leeren(&jbv_voll, jbv_px_voll);
    char p[512];
    snprintf(p, sizeof p, "%s/../daten/jb_ansicht", ui_ordner);
    FILE *f = fopen(p, "w");
    if (f) { fprintf(f, "%s\n", JB_ANSICHTEN[jbv_ansicht].id); fclose(f); }
}

/* Klangdaten holen (einmal je Bild) */
static float jbv_dt(void)
{
    Uint32 jetzt = SDL_GetTicks();
    float dt = jbv_zuletzt ? (jetzt - jbv_zuletzt) / 1000.0f : 0.033f;
    jbv_zuletzt = jetzt;
    if (dt > 0.1f) dt = 0.1f;                         /* wie am PC */
    static float samples[JB_FFT];
    int spielt = jb_laeuft() && !jb_pausiert;
    if (spielt) {
        int16_t roh[JB_FFT];
        FILE *f = fopen("/tmp/davemusik_vis", "r");
        if (f && fread(roh, 2, JB_FFT, f) == JB_FFT) for (int i = 0; i < JB_FFT; i++) samples[i] = roh[i] / 32768.0f;
        else spielt = 0;
        if (f) fclose(f);
    }
    jb_analyse(samples, spielt, dt);
    return dt;
}

/* Ansicht in ihren Puffer malen und auf die Leinwand bringen (x, y, Zielgröße) */
static void jbv_malen(JbLeinwand *c, uint32_t *px, float dt, int x, int y, int zw, int zh)
{
    JB_ANSICHTEN[jbv_ansicht].zeichnen(px, c->w, c->h, dt, c);
    SDL_PixelFormat *f = leinwand->format;
    SDL_LockSurface(leinwand);
    for (int j = 0; j < zh; j++) {
        int yy = y + j;
        if (yy < 0 || yy >= HOEHE) continue;
        const uint32_t *q = px + (j * c->h / zh) * c->w;
        Uint32 *z = (Uint32 *)((Uint8 *)leinwand->pixels + yy * leinwand->pitch);
        for (int i = 0; i < zw; i++) {
            int xx = x + i;
            if (xx < 0 || xx >= BREITE) continue;
            uint32_t v = q[i * c->w / zw];
            z[xx] = (v >> 16 & 255) << f->Rshift | (v >> 8 & 255) << f->Gshift | (v & 255) << f->Bshift;
        }
    }
    SDL_UnlockSurface(leinwand);
}

/* ---------------- Fenster ---------------- */
static const char *JB_Q[4] = {"internet", "archiv", "spiele", "eigen"};
static const char *JB_Q_NAME[4] = {"Zophar", "Archive", "Spiele", "Eigene"};
static int jb_q = 0;                            /* Quelle (wie jukebox.quelle am PC) */

typedef struct {
    JWert *daten;                               /* Antwort von /api/jukebox */
    JWert *alben[1024];
    int n_alle, n;                              /* alle / nach Suche gefiltert */
    int *sicht;                                 /* gefilterte Indizes */
    char suche[80], hinweis[300];
    JWert *gezeigt;                             /* Album rechts (JSON von /api/jukebox/album) */
    char gezeigt_q[16], gezeigt_id[200];
    SDL_Surface *cover;
    char cover_url[300];
    int fokus, wahl_alben, ab_alben, wahl_spuren, ab_spuren, wahl_steuer;
    char ordner[300];
} JbFenster;
static JbFenster jf;

enum { JF_REITER, JF_ALBEN, JF_STEUER, JF_VIS, JF_SPUREN };

#define JF_X 8
#define JF_Y 6
#define JF_W (BREITE - 16)
#define JF_H (HOEHE - 50)
#define JF_LX (JF_X + 16)
#define JF_LW 214
#define JF_RX (JF_X + 244)
#define JF_RW (JF_W - 244 - 16)
#define JF_ZEILE 23
#define JF_STEUER_Y (JF_Y + 124)
#define JF_VIS_Y (JF_STEUER_Y + 34)
#define JF_VIS_H 90
#define JF_SPUREN_Y (JF_VIS_Y + JF_VIS_H + 10)
#define JF_SPUREN_ZEILEN 5
#define JF_ALBEN_Y (JF_Y + 98)
#define JF_ALBEN_ZEILEN 11

static int jf_gezeigt_laeuft(void)
{
    return jf.gezeigt && jb_nr >= 0 && !strcmp(jf.gezeigt_q, jb_quelle) && !strcmp(jf.gezeigt_id, jb_id);
}

static void jf_filtern(void)
{
    jf.n = 0;
    for (int i = 0; i < jf.n_alle; i++) {
        const char *name = json_text(jf.alben[i], "name", "");
        if (jb_q != 1 && jf.suche[0] && !strcasestr(name, jf.suche)) continue;   /* Archive sucht der Server */
        jf.sicht[jf.n++] = i;
    }
    if (jf.wahl_alben >= jf.n) jf.wahl_alben = jf.n ? jf.n - 1 : 0;
}

static void jf_quelle_waehlen(int q)
{
    jb_q = q;
    json_frei(jf.daten);
    jf.daten = NULL;
    jf.n_alle = jf.n = 0;
    jf.wahl_alben = jf.ab_alben = 0;
    char anf[300] = "", sk[200] = "";
    if (q == 1 && jf.suche[0]) { url_kod(sk, sizeof sk, jf.suche); }
    snprintf(anf, sizeof anf, "/api/jukebox?quelle=%s%s%s", JB_Q[q], sk[0] ? "&suche=" : "", sk);
    bitte_warten(T("♫ DOS-Musik"), T("Lade …"));
    char *t = netz_holen(anf, NULL, NULL, 90);
    jf.daten = json_lesen(t);
    free(t);
    JWert *al = json_feld(jf.daten, "alben");
    for (JWert *x = al ? al->kind : NULL; x && jf.n_alle < 1024; x = x->naechstes) jf.alben[jf.n_alle++] = x;
    kopiere(jf.ordner, sizeof jf.ordner, json_text(jf.daten, "ordner", "Daten/musik"));
    const char *fehler = json_text(jf.daten, "fehler", NULL);
    if (fehler) kopiere(jf.hinweis, sizeof jf.hinweis, fehler);
    else if (q == 0) snprintf(jf.hinweis, sizeof jf.hinweis, T("%d MS-DOS-Soundtracks von Zophar's Domain – braucht Internet."), jf.n_alle);
    else if (q == 1) snprintf(jf.hinweis, sizeof jf.hinweis, "%s", jf.suche[0] ? "" :
                              T("Soundtracks auf Archive.org – mit X suchen (z. B. „Monkey Island“). Braucht Internet."));
    else if (q == 2) kopiere(jf.hinweis, sizeof jf.hinweis, jf.n_alle ? T("CD-Musik und Musikdateien deiner Spiele.")
                             : T("Keins deiner Spiele hat Musik als CD-Spur oder Musikdatei."));
    else if (jf.n_alle) snprintf(jf.hinweis, sizeof jf.hinweis, T("Eigene Musik aus %s."), jf.ordner);
    else snprintf(jf.hinweis, sizeof jf.hinweis, T("Noch leer – MP3-Dateien in den Ordner „%s“ legen (Unterordner = Alben)."), jf.ordner);
    if (q == 1 && jf.suche[0] && !fehler) snprintf(jf.hinweis, sizeof jf.hinweis, T("%d Treffer auf Archive.org."), jf.n_alle);
    jf_filtern();
}

static void jf_album_zeigen(int q, const char *id, int starten)
{
    char ik[300], anf[400];
    url_kod(ik, sizeof ik, id);
    snprintf(anf, sizeof anf, "/api/jukebox/album?quelle=%s&id=%s", JB_Q[q], ik);
    bitte_warten(T("♫ DOS-Musik"), T("Lade die Titel …"));
    char *t = netz_holen(anf, NULL, NULL, 60);
    JWert *al = json_lesen(t);
    free(t);
    if (!al || json_text(al, "fehler", NULL)) {
        hinweis(T("♫ DOS-Musik"), json_text(al, "fehler", T("Das Album ließ sich nicht laden.")), "OK");
        json_frei(al);
        return;
    }
    json_frei(jf.gezeigt);
    jf.gezeigt = al;
    kopiere(jf.gezeigt_q, sizeof jf.gezeigt_q, JB_Q[q]);
    kopiere(jf.gezeigt_id, sizeof jf.gezeigt_id, id);
    jf.wahl_spuren = jf.ab_spuren = 0;
    const char *bild = json_text(al, "bild", "");
    if (strcmp(bild, jf.cover_url)) {
        if (jf.cover) SDL_FreeSurface(jf.cover);
        jf.cover = bild[0] == '/' ? bild_holen(bild, 70, 70) : NULL;
        kopiere(jf.cover_url, sizeof jf.cover_url, bild);
    }
    if (starten && json_anzahl(json_feld(al, "spuren"))) {
        jb_album_setzen(json_text(al, "name", ""), json_text(al, "unter", ""), bild, JB_Q[q], id, json_feld(al, "spuren"));
        jb_starten(0, 0);
    }
}

/* Titel i des gezeigten Albums spielen (dann gehört das Album dem Player) */
static void jf_spur_spielen(int i)
{
    if (!jf.gezeigt) return;
    if (!jf_gezeigt_laeuft() || jb_anzahl != json_anzahl(json_feld(jf.gezeigt, "spuren")))
        jb_album_setzen(json_text(jf.gezeigt, "name", ""), json_text(jf.gezeigt, "unter", ""), json_text(jf.gezeigt, "bild", ""),
                        jf.gezeigt_q, jf.gezeigt_id, json_feld(jf.gezeigt, "spuren"));
    jb_starten(i, 0);
}

static void jf_play_pause(void)
{
    if (jb_nr < 0 || !jb_laeuft()) {                /* noch nichts: gezeigtes Album von vorn */
        if (jf.gezeigt) jf_spur_spielen(jb_nr >= 0 && jf_gezeigt_laeuft() ? jb_nr : 0);
        return;
    }
    jb_pause_umschalten();
}

static void jf_zurueck(void)
{
    if (jb_nr < 0) return;
    if (jb_pos > 3000 || jb_nr <= 0) jb_starten(jb_nr, 0); else jb_starten(jb_nr - 1, 0);
}
static void jf_vor(void) { if (jb_nr >= 0 && jb_nr + 1 < jb_anzahl) jb_starten(jb_nr + 1, 0); else if (jb_nr >= 0) jb_stopp(); }

static const char *jf_zeit(long ms, char *p, size_t n)
{
    if (ms < 0) snprintf(p, n, "–:––");
    else snprintf(p, n, "%ld:%02ld", ms / 60000, ms / 1000 % 60);
    return p;
}

/* Knopf im Stil der Dave Box (Kasten), an = markiert */
static void jf_knopf(int x, int y, int w, int h, int an, int gedrueckt)
{
    rund(x, y, w, h, 4, gedrueckt ? F_PETROL : an ? F_ORANGE : F_GRAU, 255);
    if (!an && !gedrueckt) rund_rahmen(x, y, w, h, 4, 1, F_GRAU_DUNKEL, 255);
}

/* Dreieck nach rechts (r = 1) oder links (r = -1), Mitte cx/cy, Höhe hh */
static void jf_dreieck(int cx, int cy, int hh, int r, Farbe f)
{
    for (int i = 0; i < hh; i++) {
        int halb = i < hh / 2 ? i : hh - 1 - i, len = halb * 2 * 7 / 10 + 1;
        int x0 = r > 0 ? cx - hh * 7 / 20 : cx + hh * 7 / 20 - len;
        rechteck(x0, cy - hh / 2 + i, len, 1, f, 255);
    }
}

/* Steuerzeile: ⏮ ▶/⏸ ⏭, Leiste, Zeit (wird jedes Bild neu gemalt) */
static void jf_steuer_zeichnen(void)
{
    int y = JF_STEUER_Y;
    rechteck(JF_RX - 2, y - 2, JF_RW + 4, 32, F_TIEF, 255);
    int f = jf.fokus == JF_STEUER;
    Farbe sym = F_SCHWARZ;
    int bx = JF_RX;
    for (int k = 0; k < 3; k++, bx += 44) {
        int an = f && jf.wahl_steuer == k;
        jf_knopf(bx, y, 40, 28, an, k == 1 && jb_laeuft() && !jb_pausiert);
        Farbe c = an || (k == 1 && jb_laeuft() && !jb_pausiert) ? F_WEISS : sym;
        if (k == 0) { rechteck(bx + 11, y + 8, 3, 12, c, 255); jf_dreieck(bx + 22, y + 14, 13, -1, c); }
        if (k == 2) { jf_dreieck(bx + 18, y + 14, 13, 1, c); rechteck(bx + 26, y + 8, 3, 12, c, 255); }
        if (k == 1) {
            if (jb_laeuft() && !jb_pausiert) { rechteck(bx + 14, y + 7, 4, 14, c, 255); rechteck(bx + 22, y + 7, 4, 14, c, 255); }
            else jf_dreieck(bx + 21, y + 14, 15, 1, c);
        }
    }
    /* Leiste */
    char a[16], b[16], zeit[40];
    snprintf(zeit, sizeof zeit, "%s / %s", jf_zeit(jb_nr >= 0 ? jb_pos : 0, a, sizeof a), jf_zeit(jb_nr >= 0 && jb_dauer > 0 ? jb_dauer : -1, b, sizeof b));
    int zw = 92, lx = bx + 4, lw = JF_RX + JF_RW - zw - lx - 6;
    int an = f && jf.wahl_steuer == 3;
    if (an) rund(lx - 4, y + 2, lw + 8, 24, 5, F_ORANGE, 255);
    rund(lx, y + 11, lw, 6, 3, F_SCHWARZ, 255);
    double anteil = jb_nr >= 0 && jb_dauer > 0 ? (double)jb_pos / jb_dauer : 0;
    if (anteil > 1) anteil = 1;
    rund(lx, y + 11, (int)(lw * anteil) + 1, 6, 3, FARBE(0xe8a33a), 255);
    kreis(lx + (int)(lw * anteil), y + 14, 7, an ? F_WEISS : FARBE(0xe8a33a), 255);
    text(f_text, zeit, JF_RX + JF_RW, y + 5, F_GRAU_HELL, RECHTS);
}

/* Visualisierung im Player (320×90 wie am PC, auf die Spaltenbreite gezogen) */
static void jf_vis_zeichnen(float dt)
{
    int y = JF_VIS_Y, f = jf.fokus == JF_VIS;
    rechteck(JF_RX - 3, y - 3, JF_RW + 6, JF_VIS_H + 6, f ? F_ORANGE : F_GRAU_DUNKEL, 255);
    jbv_malen(&jbv_player, jbv_px_player, dt, JF_RX, y, JF_RW, JF_VIS_H);
    char t[80];
    snprintf(t, sizeof t, "☰ %s ▾", T(JB_ANSICHTEN[jbv_ansicht].name));
    int w = text_breite(f_klein, t) + 14;
    rund(JF_RX + JF_RW - w - 4, y + 4, w, 20, 4, F_GRAU, 230);
    text(f_klein, t, JF_RX + JF_RW - 11, y + 7, F_SCHWARZ, RECHTS);
}

static void jf_zeichnen(float dt)
{
    schreibtisch();
    fenster(JF_X, JF_Y, JF_W, JF_H, T("♫ DOS-Musik"));
    char kurz[300];
    /* Reiter */
    int rw = (JF_LW - 3 * 4) / 4;
    for (int q = 0; q < 4; q++) {
        int x = JF_LX + q * (rw + 4), an = jf.fokus == JF_REITER && jb_q == q;
        jf_knopf(x, JF_Y + 44, rw, 24, an, !an && jb_q == q);
        text(f_klein, T(JB_Q_NAME[q]), x + rw / 2, JF_Y + 49, an || jb_q == q ? F_WEISS : F_SCHWARZ, MITTE);
    }
    /* Suche */
    rund(JF_LX, JF_Y + 72, JF_LW, 22, 4, F_GRAU_HELL, 255);
    if (jf.suche[0]) text(f_text, text_kuerzen(f_text, jf.suche, JF_LW - 16, kurz, sizeof kurz), JF_LX + 8, JF_Y + 74, F_SCHWARZ, LINKS);
    else text(f_text, T("X: Suchen …"), JF_LX + 8, JF_Y + 74, F_GRAU_DUNKEL, LINKS);
    /* Alben */
    if (jf.wahl_alben < jf.ab_alben) jf.ab_alben = jf.wahl_alben;
    if (jf.wahl_alben >= jf.ab_alben + JF_ALBEN_ZEILEN) jf.ab_alben = jf.wahl_alben - JF_ALBEN_ZEILEN + 1;
    for (int i = jf.ab_alben; i < jf.n && i < jf.ab_alben + JF_ALBEN_ZEILEN; i++) {
        JWert *a = jf.alben[jf.sicht[i]];
        int y = JF_ALBEN_Y + (i - jf.ab_alben) * JF_ZEILE, an = jf.fokus == JF_ALBEN && i == jf.wahl_alben;
        int ist = jf.gezeigt && !strcmp(jf.gezeigt_q, JB_Q[jb_q]) && !strcmp(jf.gezeigt_id, json_text(a, "id", ""));
        rund(JF_LX, y, JF_LW, JF_ZEILE - 2, 4, an ? F_ORANGE : F_GRAU, 255);
        if (ist && !an) rund_rahmen(JF_LX, y, JF_LW, JF_ZEILE - 2, 4, 2, FARBE(0xe8a33a), 255);
        double c = json_zahl(a, "anzahl", 0);
        char zahl[16] = "";
        if (c > 0) snprintf(zahl, sizeof zahl, "%d", (int)c);
        int zb = zahl[0] ? text_breite(f_klein, zahl) + 10 : 0;
        text(ist ? f_fett : f_text, text_kuerzen(ist ? f_fett : f_text, json_text(a, "name", "?"), JF_LW - 16 - zb, kurz, sizeof kurz),
             JF_LX + 7, y + 2, an ? F_WEISS : F_SCHWARZ, LINKS);
        if (zb) text(f_klein, zahl, JF_LX + JF_LW - 6, y + 4, an ? F_WEISS : F_GRAU_DUNKEL, RECHTS);
    }
    if (!jf.n) text(f_text, jf.n_alle ? T("Nichts gefunden.") : "", JF_LX + 4, JF_ALBEN_Y + 4, F_GRAU, LINKS);
    if (jf.ab_alben > 0) text(f_klein, "▲", JF_LX + JF_LW - 8, JF_ALBEN_Y - 13, F_GELB, MITTE);
    if (jf.ab_alben + JF_ALBEN_ZEILEN < jf.n) text(f_klein, "▼", JF_LX + JF_LW - 8, JF_ALBEN_Y + JF_ALBEN_ZEILEN * JF_ZEILE - 3, F_GELB, MITTE);
    text_kasten(f_klein, jf.hinweis, JF_LX, JF_ALBEN_Y + JF_ALBEN_ZEILEN * JF_ZEILE + 6, JF_LW, 2, 0, F_GRAU);

    /* Kopf rechts: Cover, Name, Untertitel, laufender Titel */
    int ky = JF_Y + 44;
    rechteck(JF_RX, ky, 74, 74, F_GRAU_DUNKEL, 255);
    rechteck(JF_RX + 2, ky + 2, 72, 72, F_GRAU_HELL, 255);
    rechteck(JF_RX + 2, ky + 2, 70, 70, FARBE(0x10160f), 255);
    if (jf.cover) bild_zeichnen(jf.cover, JF_RX + 2 + (70 - jf.cover->w) / 2, ky + 2 + (70 - jf.cover->h) / 2, 255);
    else text(f_marker, "♫", JF_RX + 37, ky + 18, FARBE(0xffb52e), MITTE);
    int tx = JF_RX + 86, tw = JF_RW - 86;
    text(f_fett, text_kuerzen(f_fett, jf.gezeigt ? json_text(jf.gezeigt, "name", "") : T("DOS-Musik"), tw, kurz, sizeof kurz), tx, ky + 2, F_WEISS, LINKS);
    text(f_klein, text_kuerzen(f_klein, jf.gezeigt ? json_text(jf.gezeigt, "unter", "") : T("Links ein Album wählen"), tw, kurz, sizeof kurz),
         tx, ky + 24, F_GRAU, LINKS);
    if (jb_nr >= 0 && jb_nr < jb_anzahl) {
        char z[400];
        snprintf(z, sizeof z, "%s %s%s%s", jb_laeuft() && !jb_pausiert ? "▶" : "‖", jb_name[jb_nr],
                 jf_gezeigt_laeuft() ? "" : "  –  ", jf_gezeigt_laeuft() ? "" : jb_album);
        text(f_fett, text_kuerzen(f_fett, z, tw, kurz, sizeof kurz), tx, ky + 46, FARBE(0xe8a33a), LINKS);
    }
    jf_steuer_zeichnen();
    jf_vis_zeichnen(dt);

    /* Titel */
    JWert *sp = jf.gezeigt ? json_feld(jf.gezeigt, "spuren") : NULL;
    int ns = json_anzahl(sp);
    if (jf.wahl_spuren < jf.ab_spuren) jf.ab_spuren = jf.wahl_spuren;
    if (jf.wahl_spuren >= jf.ab_spuren + JF_SPUREN_ZEILEN) jf.ab_spuren = jf.wahl_spuren - JF_SPUREN_ZEILEN + 1;
    int i = 0;
    for (JWert *x = sp ? sp->kind : NULL; x; x = x->naechstes, i++) {
        if (i < jf.ab_spuren || i >= jf.ab_spuren + JF_SPUREN_ZEILEN) continue;
        int y = JF_SPUREN_Y + (i - jf.ab_spuren) * JF_ZEILE, an = jf.fokus == JF_SPUREN && i == jf.wahl_spuren;
        int laeuft_hier = jf_gezeigt_laeuft() && i == jb_nr;
        rund(JF_RX, y, JF_RW, JF_ZEILE - 2, 4, an ? F_ORANGE : F_GRAU, 255);
        if (laeuft_hier && !an) rund_rahmen(JF_RX, y, JF_RW, JF_ZEILE - 2, 4, 2, FARBE(0xe8a33a), 255);
        char z[300];
        snprintf(z, sizeof z, "%d.  %s", i + 1, json_text(x, "name", "?"));
        text(laeuft_hier ? f_fett : f_text, text_kuerzen(laeuft_hier ? f_fett : f_text, z, JF_RW - 16, kurz, sizeof kurz),
             JF_RX + 8, y + 2, an ? F_WEISS : F_SCHWARZ, LINKS);
    }
    if (jf.gezeigt && !ns) text(f_text, T("In diesem Album sind keine Titel."), JF_RX + 4, JF_SPUREN_Y + 4, F_GRAU, LINKS);
    if (jf.ab_spuren > 0) text(f_klein, "▲", JF_RX + JF_RW - 8, JF_SPUREN_Y - 13, F_GELB, MITTE);
    if (jf.ab_spuren + JF_SPUREN_ZEILEN < ns) text(f_klein, "▼", JF_RX + JF_RW - 8, JF_SPUREN_Y + JF_SPUREN_ZEILEN * JF_ZEILE - 3, F_GELB, MITTE);
    const char *quelle = jf.gezeigt ? json_text(jf.gezeigt, "quelle", "") : "";
    char qz[300] = "";
    if (quelle[0]) snprintf(qz, sizeof qz, T("Quelle: %s"), quelle);
    int fy = JF_Y + JF_H - 34;
    if (qz[0]) text(f_klein, text_kuerzen(f_klein, qz, JF_RW, kurz, sizeof kurz), JF_RX, fy - 14, F_GRAU_DUNKEL, LINKS);
    tastenhilfe(JF_LX, fy + 4, JF_W - 32,
                T("A wählen · Start ▶/‖ · L/R Quelle · L2/R2 Titel · X Suche · Y Ansicht · Select Vollbild · Menü Stopp · B zu"));
}

/* Ansicht aus der Liste wählen (wie ☰ am PC) */
static void jf_ansicht_liste(void)
{
    const char *e[JB_ANSICHTEN_ANZAHL], *r[JB_ANSICHTEN_ANZAHL];
    for (int i = 0; i < JB_ANSICHTEN_ANZAHL; i++) { e[i] = T(JB_ANSICHTEN[i].name); r[i] = T(JB_ANSICHTEN[i].text); }
    int w = auswahl(T("Visualisierung wählen"), NULL, e, r, JB_ANSICHTEN_ANZAHL, jbv_ansicht);
    if (w >= 0) jbv_setzen(w);
}

/* Taste mit Zeitlimit (0 = keine), wie modal_taste, nur ohne zu blockieren */
static int jf_taste(int ms)
{
    Uint32 ende = SDL_GetTicks() + ms;
    do {
        SDL_Event e;
        while (SDL_PollEvent(&e)) {
            if (e.type == SDL_QUIT) { laeuft = 0; return T_B; }
            if (e.type == SDL_KEYDOWN) { int t = taste_von_sdl(e.key.keysym.sym); if (t) return t; }
        }
        if (fern_pos < fern_anzahl) return fern_puffer[fern_pos++];
        FILE *f = fopen("/tmp/daveos_tasten", "r");
        if (f) {
            char w[32];
            fern_anzahl = fern_pos = 0;
            while (fern_anzahl < 64 && fscanf(f, "%31s", w) == 1) { int t = taste_von_name(w); if (t) fern_puffer[fern_anzahl++] = t; }
            fclose(f);
            unlink("/tmp/daveos_tasten");
            continue;
        }
        if (access("/tmp/daveos_foto", F_OK) == 0) {
            char p[512];
            snprintf(p, sizeof p, "%s/../foto.bmp", ui_ordner);
            unlink("/tmp/daveos_foto");
            grafik_foto(p);
        }
        if (!laeuft) return T_B;
        SDL_Delay(5);
    } while (SDL_GetTicks() < ende);
    return 0;
}

/* Vollbild: Visualisierung über den ganzen Schirm, unten Album und Titel (wie jbVisVollbild am PC) */
static void jf_vollbild(void)
{
    for (;;) {
        jb_tick();
        float dt = jbv_dt();
        jbv_malen(&jbv_voll, jbv_px_voll, dt, 0, 0, BREITE, HOEHE);
        char z[400], kurz[400];
        if (jb_nr >= 0 && jb_nr < jb_anzahl && jb_laeuft() && !jb_pausiert) snprintf(z, sizeof z, "♫ %s  ·  %s", jb_album, jb_name[jb_nr]);
        else snprintf(z, sizeof z, "♫ %s", T("DOS-Musik"));
        /* wie .jbv-titel am PC: fett, Bernstein, Schatten, halbdunkles Band */
        TTF_Font *ft = jbv_schrift(18, 1);
        const char *k = text_kuerzen(ft, z, BREITE - 40, kurz, sizeof kurz);
        rechteck(0, HOEHE - 66, BREITE, 32, F_SCHWARZ, 140);
        text(ft, k, BREITE / 2 + 2, HOEHE - 61, F_SCHWARZ, MITTE);
        text(ft, k, BREITE / 2, HOEHE - 63, FARBE(0xffb52e), MITTE);
        const char *h = T("Taste: zurück  ·  ◀ ▶ andere Ansicht  ·  ▲▼/A Liste");
        text(f_klein, h, BREITE / 2 + 1, HOEHE - 23, F_SCHWARZ, MITTE);
        text(f_klein, h, BREITE / 2, HOEHE - 24, FARBE(0xaaaaaa), MITTE);
        char n[80];
        snprintf(n, sizeof n, "☰ %s", T(JB_ANSICHTEN[jbv_ansicht].name));
        int w = text_breite(f_text, n) + 20;
        rund(BREITE - w - 10, 10, w, 26, 5, F_GRAU, 230);
        text(f_text, n, BREITE - 20, 14, F_SCHWARZ, RECHTS);
        grafik_zeigen();
        int t = jf_taste(28);
        if (!t) continue;
        if (t == T_RECHTS) jbv_setzen(jbv_ansicht + 1);
        else if (t == T_LINKS) jbv_setzen(jbv_ansicht - 1);
        else if (t == T_HOCH || t == T_RUNTER || t == T_A) jf_ansicht_liste();
        else if (t == T_START) jf_play_pause();
        else if (t == T_L2) jf_zurueck();
        else if (t == T_R2) jf_vor();
        else break;
    }
    jbv_zuletzt = 0;
}

static void jukebox_fenster(void)
{
    jbv_ansicht_laden();
    if (!jf.sicht) jf.sicht = malloc(1024 * sizeof(int));
    /* läuft schon etwas: das Album zeigen (wie am PC) */
    if (jb_nr >= 0 && jb_id[0]) {
        for (int q = 0; q < 4; q++) if (!strcmp(JB_Q[q], jb_quelle)) jb_q = q;
        if (!jf.gezeigt || !jf_gezeigt_laeuft()) jf_album_zeigen(jb_q, jb_id, 0);
    }
    jf_quelle_waehlen(jb_q);
    jf.fokus = jf.n ? JF_ALBEN : JF_REITER;
    if (jf.gezeigt && jf_gezeigt_laeuft()) { jf.fokus = JF_SPUREN; jf.wahl_spuren = jb_nr; }
    void (*bild_vorher)(void) = modal_bild;
    modal_bild = NULL;
    int voll_neu = 1;
    Uint32 letzt_voll = 0, letzt_lauf = 0;
    jbv_zuletzt = 0;
    for (;;) {
        jb_tick();
        float dt = jbv_dt();
        Uint32 jetzt = SDL_GetTicks();
        if (voll_neu || jetzt - letzt_voll > 1000) {   /* einmal je Sekunde alles (Titelwechsel, Zeit) */
            jf_zeichnen(dt);
            lauf_zeichnen();
            grafik_zeigen();
            voll_neu = 0;
            letzt_voll = letzt_lauf = jetzt;
        } else {                                       /* sonst nur Steuerzeile + Visualisierung (30 Bilder/s) */
            jf_steuer_zeichnen();
            jf_vis_zeichnen(dt);
            grafik_zeigen_streifen(JF_STEUER_Y - 2, JF_VIS_Y + JF_VIS_H + 4 - (JF_STEUER_Y - 2));
            if (jetzt - letzt_lauf >= 50) { letzt_lauf = jetzt; if (lauf_zeichnen()) grafik_zeigen_streifen(HOEHE - 33, 28); }
        }
        int t = jf_taste(30);
        if (!t) continue;
        voll_neu = 1;
        JWert *sp = jf.gezeigt ? json_feld(jf.gezeigt, "spuren") : NULL;
        int ns = json_anzahl(sp);
        /* überall gültig */
        if (t == T_B) break;
        if (t == T_START) { jf_play_pause(); continue; }
        if (t == T_L || t == T_R) { jf.suche[0] = 0; jf_quelle_waehlen((jb_q + (t == T_R ? 1 : 3)) % 4); jf.fokus = jf.n ? JF_ALBEN : JF_REITER; continue; }
        if (t == T_L2) { jf_zurueck(); continue; }
        if (t == T_R2) { jf_vor(); continue; }
        if (t == T_MENUE) { jb_stopp(); continue; }            /* ⏹ Stopp */
        if (t == T_Y) { jf_ansicht_liste(); continue; }
        if (t == T_SELECT) { jf_vollbild(); continue; }
        if (t == T_X) {
            char s[80];
            kopiere(s, sizeof s, jf.suche);
            if (eingabe(T("Suchen"), jb_q == 1 ? T("Soundtracks auf Archive.org suchen:") : T("Album suchen:"), s, 60, 1)) {
                kopiere(jf.suche, sizeof jf.suche, s);
                if (jb_q == 1) jf_quelle_waehlen(1); else { jf.wahl_alben = jf.ab_alben = 0; jf_filtern(); }
                jf.fokus = jf.n ? JF_ALBEN : JF_REITER;
            }
            continue;
        }
        switch (jf.fokus) {
        case JF_REITER:
            if (t == T_LINKS || t == T_RECHTS) { jf.suche[0] = 0; jf_quelle_waehlen((jb_q + (t == T_RECHTS ? 1 : 3)) % 4); }
            else if (t == T_RUNTER && jf.n) jf.fokus = JF_ALBEN;
            else if (t == T_RECHTS) jf.fokus = JF_STEUER;
            break;
        case JF_ALBEN:
            if (t == T_HOCH) { if (jf.wahl_alben > 0) jf.wahl_alben--; else jf.fokus = JF_REITER; }
            else if (t == T_RUNTER && jf.wahl_alben + 1 < jf.n) jf.wahl_alben++;
            else if (t == T_RECHTS) jf.fokus = ns ? JF_SPUREN : JF_STEUER;
            else if (t == T_A && jf.n) {
                char id[200];
                kopiere(id, sizeof id, json_text(jf.alben[jf.sicht[jf.wahl_alben]], "id", ""));
                jf_album_zeigen(jb_q, id, 1);
                jf.fokus = JF_SPUREN;
                jf.wahl_spuren = 0;
            }
            break;
        case JF_STEUER:
            if (t == T_LINKS) {
                if (jf.wahl_steuer == 3) jb_spulen(-10);
                else if (jf.wahl_steuer > 0) jf.wahl_steuer--;
                else jf.fokus = JF_ALBEN;
            } else if (t == T_RECHTS) {
                if (jf.wahl_steuer == 3) jb_spulen(10);
                else jf.wahl_steuer++;
            } else if (t == T_RUNTER) jf.fokus = JF_VIS;
            else if (t == T_HOCH) jf.fokus = JF_REITER;
            else if (t == T_A) {
                if (jf.wahl_steuer == 0) jf_zurueck();
                else if (jf.wahl_steuer == 1) jf_play_pause();
                else if (jf.wahl_steuer == 2) jf_vor();
            }
            break;
        case JF_VIS:
            if (t == T_HOCH) jf.fokus = JF_STEUER;
            else if (t == T_RUNTER) jf.fokus = ns ? JF_SPUREN : JF_VIS;
            else if (t == T_LINKS) jbv_setzen(jbv_ansicht - 1);
            else if (t == T_RECHTS) jbv_setzen(jbv_ansicht + 1);
            else if (t == T_A) jf_vollbild();
            break;
        case JF_SPUREN:
            if (t == T_HOCH) { if (jf.wahl_spuren > 0) jf.wahl_spuren--; else jf.fokus = JF_VIS; }
            else if (t == T_RUNTER && jf.wahl_spuren + 1 < ns) jf.wahl_spuren++;
            else if (t == T_LINKS) jf.fokus = jf.n ? JF_ALBEN : JF_REITER;
            else if (t == T_A && ns) jf_spur_spielen(jf.wahl_spuren);
            break;
        }
    }
    modal_bild = bild_vorher;
    neu_zeichnen = 1;
}
