/* Dave OS – weitere Funktionen wie in der großen Dave Box (wird in main.c eingebunden).
   Handbuch (PDF-Scans, Bilder, Texte), Technik, Spiel-Menü „Mehr …“, Ton & Musik. */

/* --- kleine Helfer ---------------------------------------------------------- */
static void url_kod(char *ziel, size_t n, const char *q)
{
    static const char *hex = "0123456789ABCDEF";
    size_t k = 0;
    for (const unsigned char *p = (const unsigned char *)q; *p && k + 4 < n; p++) {
        if (isalnum(*p) || strchr("-_.~", *p)) ziel[k++] = *p;
        else { ziel[k++] = '%'; ziel[k++] = hex[*p >> 4]; ziel[k++] = hex[*p & 15]; }
    }
    ziel[k] = 0;
}

/* Spieleintrag frisch vom Server. *liste freigeben mit json_frei. */
static JWert *eintrag_holen(const char *id, JWert **liste)
{
    char *t = netz_holen("/api/spiele", NULL, NULL, 15);
    *liste = json_lesen(t);
    free(t);
    if (!*liste || (*liste)->typ != J_LISTE) return NULL;
    for (JWert *e = (*liste)->kind; e; e = e->naechstes)
        if (!strcmp(json_text(e, "id", ""), id)) return e;
    return NULL;
}

static void dauer_text(double sek, char *ziel, size_t n)
{
    int min = (int)(sek / 60 + 0.5);
    if (min < 1) snprintf(ziel, n, "%s", T("unter einer Minute"));
    else if (min < 60) snprintf(ziel, n, T("%d Min."), min);
    else snprintf(ziel, n, T("%d Std. %d Min."), min / 60, min % 60);
}

static void zuletzt_text(double wann, char *ziel, size_t n)
{
    double d = difftime(time(NULL), (time_t)wann);
    int tage = (int)(d / 86400);
    if (d < 3600) snprintf(ziel, n, "%s", T("gerade eben"));
    else if (tage < 1) snprintf(ziel, n, "%s", T("heute"));
    else if (tage == 1) snprintf(ziel, n, "%s", T("gestern"));
    else snprintf(ziel, n, T("vor %d Tagen"), tage);
}

/* --- Leser: langer Text, Zeile für Zeile (Text-Handbücher, Technik) ---------- */
typedef struct {
    const char *titel;
    char **zeilen;
    int anzahl, ab, sichtbar;
} Leser;
static Leser *le;
static TTF_Font *f_mono;

static void leser_zeichnen(void)
{
    rechteck(0, 0, BREITE, HOEHE, F_NACHT, 255);
    int x = 6, y = 4, w = BREITE - 12, h = HOEHE - 8;
    fenster(x, y, w, h, le->titel);
    TTF_Font *f = f_mono ? f_mono : f_klein;
    int zh = TTF_FontLineSkip(f), oy = y + 42;
    le->sichtbar = (h - 72) / zh;
    for (int i = 0; i < le->sichtbar && le->ab + i < le->anzahl; i++)
        text(f, le->zeilen[le->ab + i], x + 16, oy + i * zh, F_GRAU_HELL, LINKS);
    if (le->anzahl > le->sichtbar) {
        int lh = le->sichtbar * zh, gh = lh * le->sichtbar / le->anzahl;
        int ende = le->anzahl - le->sichtbar;
        int gy = oy + (lh - gh) * le->ab / (ende > 0 ? ende : 1);
        rechteck(x + w - 16, oy, 4, lh, F_PETROL, 255);
        rechteck(x + w - 16, gy, 4, gh < 8 ? 8 : gh, F_GELB, 255);
    }
    char hilfe[160];
    snprintf(hilfe, sizeof hilfe, T("Zeile %d von %d · ▲▼ blättern · L/R seitenweise · B zurück"),
             le->ab + 1, le->anzahl);
    tastenhilfe(x + 16, y + h - 24, w - 32, hilfe);
}

/* Text umbrechen (feste Zeichenbreite) und anzeigen */
static void text_lesen_fenster(const char *titel, const char *t)
{
    TTF_Font *f = f_mono ? f_mono : f_klein;
    int zeichen = (BREITE - 52) / (text_breite(f, "M") > 0 ? text_breite(f, "M") : 7);
    int platz = 256, anzahl = 0;
    char **zeilen = malloc(platz * sizeof *zeilen);
    const char *p = t ? t : "";
    while (*p || anzahl == 0) {
        const char *ende = strchr(p, '\n');
        size_t laenge = ende ? (size_t)(ende - p) : strlen(p);
        /* lange Zeilen an Leerzeichen umbrechen (UTF-8: Bytes grob als Zeichen gezählt) */
        do {
            size_t n = laenge;
            if ((int)n > zeichen) {
                n = zeichen;
                size_t l = n;
                while (l > zeichen / 2 && p[l] != ' ') l--;
                if (p[l] == ' ') n = l;
                while (n > 0 && (p[n] & 0xC0) == 0x80) n--;     /* nicht mitten im UTF-8-Zeichen */
            }
            if (anzahl == platz) { platz *= 2; zeilen = realloc(zeilen, platz * sizeof *zeilen); }
            char *z = malloc(n + 1);
            memcpy(z, p, n);
            z[n] = 0;
            for (char *c = z; *c; c++) if (*c == '\t' || *c == '\r') *c = ' ';
            zeilen[anzahl++] = z;
            p += n;
            laenge -= n;
            if (laenge && *p == ' ') { p++; laenge--; }
        } while (laenge > 0);
        if (!ende) break;
        p = ende + 1;
    }
    Leser l = {titel, zeilen, anzahl, 0, 10};
    le = &l;
    void (*bild_vorher)(void) = modal_bild;
    modal_bild = leser_zeichnen;
    for (;;) {
        leser_zeichnen();
        grafik_zeigen();
        int k = modal_taste(), ende = l.anzahl - l.sichtbar > 0 ? l.anzahl - l.sichtbar : 0;
        if (k == T_RUNTER && l.ab < ende) l.ab++;
        else if (k == T_HOCH && l.ab > 0) l.ab--;
        else if (k == T_R || k == T_RECHTS || k == T_R2) l.ab = l.ab + l.sichtbar < ende ? l.ab + l.sichtbar : ende;
        else if (k == T_L || k == T_LINKS || k == T_L2) l.ab = l.ab > l.sichtbar ? l.ab - l.sichtbar : 0;
        else if (k == T_B || k == T_A || k == T_SELECT || k == T_MENUE || k == T_START) break;
    }
    modal_bild = bild_vorher;
    for (int i = 0; i < anzahl; i++) free(zeilen[i]);
    free(zeilen);
    neu_zeichnen = 1;
}

/* HTML grob zu Text (alte Anleitungen) */
static void html_zu_text(char *t)
{
    char *s = t, *d = t;
    int im_tag = 0;
    while (*s) {
        if (*s == '<') {
            if (!strncasecmp(s, "<br", 3) || !strncasecmp(s, "<p", 2) || !strncasecmp(s, "</p", 3) ||
                !strncasecmp(s, "<h", 2) || !strncasecmp(s, "<li", 3) || !strncasecmp(s, "<tr", 3)) *d++ = '\n';
            im_tag = 1;
        } else if (*s == '>' && im_tag) im_tag = 0;
        else if (!im_tag) {
            if (!strncmp(s, "&amp;", 5)) { *d++ = '&'; s += 4; }
            else if (!strncmp(s, "&lt;", 4)) { *d++ = '<'; s += 3; }
            else if (!strncmp(s, "&gt;", 4)) { *d++ = '>'; s += 3; }
            else if (!strncmp(s, "&nbsp;", 6)) { *d++ = ' '; s += 5; }
            else *d++ = *s;
        }
        s++;
    }
    *d = 0;
}

/* --- Blätterer: Handbuch-Seiten als Bild (PDF-Scans und Bilder-Ordner) ---------- */
typedef struct {
    const char *titel, *id, *name;
    int seiten, nr, lupe, px, py, laedt;
    SDL_Surface *bild;
} Blatt;
static Blatt *bl;

static void blatt_zeichnen(void)
{
    rechteck(0, 0, BREITE, HOEHE, FARBE(0x101010), 255);
    if (bl->bild) {
        int bw = bl->bild->w, bh = bl->bild->h;
        if (!bl->lupe) bild_zeichnen(bl->bild, (BREITE - bw) / 2, (HOEHE - 30 - bh) / 2, 255);
        else {
            SDL_Rect q = {bl->px, bl->py, BREITE, HOEHE - 30}, z = {0, 0, 0, 0};
            SDL_BlitSurface(bl->bild, &q, leinwand, &z);
        }
    } else {
        text(f_text, bl->laedt ? T("Seite wird geladen …") : T("Diese Seite ließ sich nicht laden."),
             BREITE / 2, HOEHE / 2 - 10, F_GRAU, MITTE);
    }
    rechteck(0, HOEHE - 30, BREITE, 30, F_NACHT, 235);
    char z[200], kurz[120], seite[40];
    const char *hilfe = bl->lupe ? T("◀▶▲▼ schieben · L/R blättern · A Lupe aus · B zurück")
                                 : T("◀▶ blättern · A Lupe · B zurück");
    int hb = text(f_klein, hilfe, BREITE - 10, HOEHE - 23, F_GRAU, RECHTS);
    snprintf(seite, sizeof seite, T(" · Seite %d / %d"), bl->nr + 1, bl->seiten);
    int platz = BREITE - 30 - hb - text_breite(f_klein, seite);
    snprintf(z, sizeof z, "%s%s", text_kuerzen(f_klein, bl->titel, platz > 40 ? platz : 40, kurz, sizeof kurz), seite);
    text(f_klein, z, 10, HOEHE - 23, F_GELB, LINKS);
}

static void blatt_laden(void)
{
    if (bl->bild) SDL_FreeSurface(bl->bild);
    bl->bild = NULL;
    bl->laedt = 1;
    blatt_zeichnen();
    grafik_zeigen();
    char idk[120], nk[600], pfad[900];
    url_kod(idk, sizeof idk, bl->id);
    url_kod(nk, sizeof nk, bl->name);
    int w = bl->lupe ? 1240 : BREITE, h = bl->lupe ? 1754 : HOEHE - 30;
    snprintf(pfad, sizeof pfad, "/api/handbuch/seite?id=%s&name=%s&nr=%d&w=%d&h=%d", idk, nk, bl->nr, w, h);
    bl->bild = bild_holen(pfad, w, h);
    bl->laedt = 0;
    bl->px = bl->py = 0;
    if (bl->bild && bl->lupe && bl->bild->w > BREITE) bl->px = (bl->bild->w - BREITE) / 2 * 0;   /* links oben anfangen */
}

static void seiten_blaettern(const char *titel, const char *id, const char *name, int seiten)
{
    Blatt b = {titel, id, name, seiten, 0, 0, 0, 0, 0, NULL};
    bl = &b;
    void (*bild_vorher)(void) = modal_bild;
    modal_bild = blatt_zeichnen;
    blatt_laden();
    for (;;) {
        blatt_zeichnen();
        grafik_zeigen();
        int k = modal_taste();
        int max_x = b.bild && b.bild->w > BREITE ? b.bild->w - BREITE : 0;
        int max_y = b.bild && b.bild->h > HOEHE - 30 ? b.bild->h - (HOEHE - 30) : 0;
        int vor = b.lupe ? (k == T_R || k == T_R2) : (k == T_RECHTS || k == T_R || k == T_R2 || k == T_RUNTER);
        int zurueck = b.lupe ? (k == T_L || k == T_L2) : (k == T_LINKS || k == T_L || k == T_L2 || k == T_HOCH);
        if (vor && b.nr + 1 < b.seiten) { b.nr++; blatt_laden(); }
        else if (zurueck && b.nr > 0) { b.nr--; blatt_laden(); }
        else if (k == T_A || k == T_Y) { b.lupe = !b.lupe; blatt_laden(); }
        else if (b.lupe && k == T_RUNTER) {
            if (b.py < max_y) b.py = b.py + 120 < max_y ? b.py + 120 : max_y;
            else if (b.px < max_x) { b.py = 0; b.px = max_x; }           /* rechte Spalte */
        }
        else if (b.lupe && k == T_HOCH) b.py = b.py > 120 ? b.py - 120 : 0;
        else if (b.lupe && k == T_RECHTS) b.px = b.px + 120 < max_x ? b.px + 120 : max_x;
        else if (b.lupe && k == T_LINKS) b.px = b.px > 120 ? b.px - 120 : 0;
        else if (k == T_B || k == T_SELECT || k == T_MENUE) break;
    }
    if (b.bild) SDL_FreeSurface(b.bild);
    modal_bild = bild_vorher;
    neu_zeichnen = 1;
}

/* --- Handbuch ------------------------------------------------------------------ */
static void handbuch_zeigen(const char *id, const char *spielname)
{
    char pfad[1000], idk[120];
    url_kod(idk, sizeof idk, id);
    snprintf(pfad, sizeof pfad, "/api/handbuecher?id=%s", idk);
    bitte_warten(T("Handbuch"), T("Ich suche die Handbücher …"));
    char *t = netz_holen(pfad, NULL, NULL, 20);
    JWert *liste = json_lesen(t);
    free(t);
    int n = liste && liste->typ == J_LISTE ? json_anzahl(liste) : 0;
    if (!n) {
        hinweis(T("Handbuch"), T("Zu diesem Spiel ist (noch) kein Handbuch da."), "OK");
        json_frei(liste);
        return;
    }
    const char **namen = calloc(n, sizeof *namen), **arten = calloc(n, sizeof *arten);
    JWert **e = calloc(n, sizeof *e);
    int i = 0;
    for (JWert *x = liste->kind; x && i < n; x = x->naechstes, i++) {
        e[i] = x;
        namen[i] = json_text(x, "titel", json_text(x, "name", "?"));
        const char *art = json_text(x, "art", "");
        arten[i] = !strcmp(art, "pdf") ? "PDF" : !strcmp(art, "bilder") ? T("Bilder") : !strcmp(art, "html") ? T("Seite") : "Text";
    }
    int wahl = 0;
    char titel[200];
    snprintf(titel, sizeof titel, T("Handbuch – %s"), spielname);
    for (;;) {
        if (n > 1) {
            wahl = auswahl(titel, NULL, namen, arten, n, wahl);
            if (wahl < 0) break;
        }
        const char *name = json_text(e[wahl], "name", ""), *art = json_text(e[wahl], "art", "");
        if (!strcmp(art, "pdf") || !strcmp(art, "bilder")) {
            char nk[600];
            url_kod(nk, sizeof nk, name);
            snprintf(pfad, sizeof pfad, "/api/handbuch/seiten?id=%s&name=%s", idk, nk);
            bitte_warten(T("Handbuch"), T("Ich schlage das Handbuch auf …"));
            char *s = netz_holen(pfad, NULL, NULL, 60);
            JWert *a = json_lesen(s);
            free(s);
            int seiten = (int)json_zahl(a, "seiten", 0);
            json_frei(a);
            if (seiten > 0) seiten_blaettern(namen[wahl], id, name, seiten);
            else hinweis(T("Handbuch"), T("Dieses PDF enthält keine eingescannten Seiten, die der Miyoo zeigen kann. "
                                          "Am PC oder Pi öffnet es die Dave Box ganz normal."), "OK");
        } else {
            char pk[900], nk[600];
            url_kod(nk, sizeof nk, name);
            for (char *c = nk; (c = strstr(c, "%2F")); ) { *c = '/'; memmove(c + 1, c + 3, strlen(c + 3) + 1); }
            snprintf(pk, sizeof pk, "/handbuch/%s/%s", idk, nk);
            bitte_warten(T("Handbuch"), T("Ich lade den Text …"));
            char *s = netz_holen(pk, NULL, NULL, 30);
            if (s && !strcmp(art, "html")) html_zu_text(s);
            text_lesen_fenster(namen[wahl], s ? s : T("Konnte die Datei nicht lesen."));
            free(s);
        }
        if (n == 1) break;
    }
    free(namen); free(arten); free(e);
    json_frei(liste);
}

/* --- Technik -------------------------------------------------------------------- */
static int technik_zeile(char *ziel, size_t n, const char *k, const char *v)
{
    int zeichen = 0;
    for (const char *c = k; *c; c++) zeichen += (*c & 0xC0) != 0x80;     /* UTF-8-Zeichen zählen */
    int luecke = 13 - zeichen;
    return snprintf(ziel, n, "%s%*s%s\n", k, luecke > 1 ? luecke : 1, "", v);
}
static void technik_zeigen(const char *id)
{
    JWert *liste;
    JWert *s = eintrag_holen(id, &liste);
    if (!s) { json_frei(liste); melde(T("Spiel nicht gefunden.")); return; }
    char t[3000], z[300];
    int n = 0;
    t[0] = 0;
#define ZEILE(k, v) do { const char *w_ = (v); if (w_ && *w_ && n < (int)sizeof t) n += technik_zeile(t + n, sizeof t - n, T(k), w_); } while (0)
    ZEILE("Erschienen", json_text(s, "jahr", ""));
    ZEILE("Art", json_text(s, "genre", ""));
    const char *eng = json_text(s, "engine", "");
    ZEILE("Läuft mit", !strcmp(eng, "scummvm") ? "ScummVM" : !strcmp(eng, "devilutionx") ? "DevilutionX" :
                       json_wahr(s, "eduke32") ? "EDuke32" : json_wahr(s, "windows") ? "DOSBox + Windows 3.11" : "DOSBox");
    ZEILE("Steuerung", json_wahr(s, "maus") ? T("Maus + Tastatur (Steuerkreuz als Maus)") : T("Tastatur / Gamepad"));
    snprintf(z, sizeof z, "%s", json_text(s, "ordner", ""));
    ZEILE("Ordner", z);
    ZEILE("Start", json_text(s, "start", ""));
    ZEILE("Setup", json_text(s, "setup", ""));
    ZEILE("Tempo", json_text(s, "tempo", ""));
    JWert *cds = json_feld(s, "cds");
    if (cds && json_anzahl(cds)) { snprintf(z, sizeof z, "%d", json_anzahl(cds)); ZEILE("CDs", z); }
    double sz = json_zahl(s, "spielzeit", 0), zu = json_zahl(s, "zuletzt", 0);
    if (zu > 0) {
        char a[64], b[64];
        zuletzt_text(zu, a, sizeof a);
        dauer_text(sz, b, sizeof b);
        snprintf(z, sizeof z, T("zuletzt %s · insgesamt %s"), a, b);
        ZEILE("Gespielt", z);
    }
    ZEILE("Kennung", json_text(s, "id", ""));
#undef ZEILE
    char titel[200];
    snprintf(titel, sizeof titel, T("Technik – %s"), json_text(s, "name", id));
    text_lesen_fenster(titel, t);
    json_frei(liste);
}

/* --- Spiel-Menü „Mehr …“ ---------------------------------------------------------- */
static void spiel_starten_modus(const char *id, const char *modus);

static int spiel_mehr(const char *id)          /* 1 = Info schließen (Spiel weg/gestartet) */
{
    JWert *liste;
    JWert *s = eintrag_holen(id, &liste);
    if (!s) { json_frei(liste); return 0; }
    char name[160];
    kopiere(name, sizeof name, json_text(s, "name", id));
    int setup = json_text(s, "setup", NULL) != NULL;
    json_frei(liste);
    const char *e[6];
    int was[6], n = 0;
    e[n] = T("Technik"); was[n++] = 0;
    if (setup) { e[n] = T("Einstellungen des Spiels (Setup)"); was[n++] = 1; }
    e[n] = T("Umbenennen"); was[n++] = 2;
    e[n] = T("Neues Cover suchen"); was[n++] = 3;
    e[n] = T("Entfernen"); was[n++] = 4;
    int w = auswahl(name, NULL, e, NULL, n, 0);
    if (w < 0) return 0;
    char idj[100], json[400];
    netz_json_text(idj, sizeof idj, id);
    switch (was[w]) {
    case 0: technik_zeigen(id); return 0;
    case 1: info_schliessen(); spiel_starten_modus(id, "setup"); return 1;
    case 2: {
        char neu[160];
        kopiere(neu, sizeof neu, name);
        if (!eingabe(T("Umbenennen"), T("Wie soll das Spiel heißen?"), neu, 60, 0) || !neu[0]) return 0;
        char nj[200];
        netz_json_text(nj, sizeof nj, neu);
        snprintf(json, sizeof json, "{\"id\": %s, \"name\": %s}", idj, nj);
        free(netz_senden("/api/spiel", json, NULL, 10));
        spiele_laden();
        pthread_mutex_lock(&sperre);
        kopiere(info.name, sizeof info.name, neu);
        pthread_mutex_unlock(&sperre);
        return 0;
    }
    case 3: {
        bitte_warten(T("Cover"), T("Ich suche ein neues Cover …"));
        snprintf(json, sizeof json, "{\"id\": %s}", idj);
        int st;
        char *t = netz_senden("/api/cover", json, &st, 90);
        JWert *a = json_lesen(t);
        free(t);
        const char *f = json_text(a, "fehler", NULL);
        if (st != 200 || f) hinweis(T("Cover"), f ? f : T("Ich habe kein Cover gefunden."), "OK");
        json_frei(a);
        spiele_laden();
        info_schliessen();
        return 1;
    }
    case 4: {
        char frage_t[300];
        snprintf(frage_t, sizeof frage_t, T("„%s“ von der Dave Box entfernen? Die installierten Dateien und "
                                           "Spielstände werden dabei gelöscht."), name);
        const char *jn[] = {T("Nein, behalten"), T("Ja, entfernen")};
        if (auswahl(T("Entfernen"), frage_t, jn, NULL, 2, 0) != 1) return 0;
        snprintf(json, sizeof json, "{\"id\": %s, \"dateien\": true}", idj);
        int st;
        char *t = netz_senden("/api/entfernen", json, &st, 60);
        JWert *a = json_lesen(t);
        free(t);
        if (st != 200) hinweis(T("Entfernen"), json_text(a, "fehler", T("Das hat nicht geklappt.")), "OK");
        json_frei(a);
        info_schliessen();
        spiele_laden();
        return 1;
    }
    }
    return 0;
}

/* --- Ton & Musik ------------------------------------------------------------------ */
static int rg_wert;
static const char *rg_titel, *rg_frage;
static void regler_zeichnen(void)
{
    schreibtisch();
    int x = 70, y = 120, w = BREITE - 140, h = 220;
    fenster(x, y, w, h, rg_titel);
    if (rg_frage) text_kasten(f_text, rg_frage, x + 24, y + 48, w - 48, 2, 0, F_GRAU_HELL);
    int bx = x + 40, by = y + 120, bw = w - 140;
    rund(bx, by, bw, 14, 7, F_PETROL, 255);
    rund(bx, by, bw * rg_wert / 100 < 14 ? 14 : bw * rg_wert / 100, 14, 7, F_ORANGE, 255);
    kreis(bx + bw * rg_wert / 100, by + 7, 12, F_GELB, 255);
    char z[16];
    snprintf(z, sizeof z, "%d %%", rg_wert);
    text(f_fett_gross, z, x + w - 30, by - 6, F_WEISS, RECHTS);
    tastenhilfe(x + 24, y + h - 26, w - 48, T("◀▶ einstellen · A fertig · B abbrechen"));
}
static int regler(const char *titel, const char *frage, int wert)
{
    int alt = wert;
    rg_titel = titel; rg_frage = frage; rg_wert = wert;
    void (*bild_vorher)(void) = modal_bild;
    modal_bild = regler_zeichnen;
    for (;;) {
        regler_zeichnen();
        grafik_zeigen();
        int k = modal_taste();
        if (k == T_RECHTS || k == T_R) rg_wert = rg_wert + 5 > 100 ? 100 : rg_wert + 5;
        else if (k == T_LINKS || k == T_L) rg_wert = rg_wert - 5 < 0 ? 0 : rg_wert - 5;
        else if (k == T_A || k == T_START) break;
        else if (k == T_B || k == T_SELECT || k == T_MENUE) { rg_wert = alt; break; }
    }
    modal_bild = bild_vorher;
    neu_zeichnen = 1;
    return rg_wert;
}

static void ton_fenster(void)
{
    int wahl = 0;
    for (;;) {
        char *t = netz_holen("/api/einstellungen", NULL, NULL, 5);
        JWert *e = json_lesen(t);
        free(t);
        JWert *m = json_feld(e, "musik");
        int an = !(m && m->typ == J_FALSCH);
        int ml = (int)json_zahl(e, "musik_lautstaerke", 50);
        int gl = (int)json_zahl(e, "lautstaerke_effekte", ml);
        char sender[32];
        kopiere(sender, sizeof sender, json_text(e, "radio", "zufall"));
        json_frei(e);
        int si = -1;
        for (int i = 0; i < SENDER_ANZAHL; i++) if (!strcmp(sender, SENDER[i][0])) si = i;
        char r1[16], r2[16];
        snprintf(r1, sizeof r1, "%d %%", ml);
        snprintf(r2, sizeof r2, "%d %%", gl);
        const char *ein[] = {T("Musik im Menü"), T("Musik-Lautstärke"), T("Sender"), T("Geräusche (CD, Klicks)"),
                             T("Lautstärke des Geräts")};
        const char *re[] = {an ? T("an") : T("aus"), r1, si >= 0 ? SENDER_NAME[si][0] : T("Zufällig"), r2,
                            T("Tasten an der Seite")};
        wahl = auswahl(T("Ton & Musik"), NULL, ein, re, 5, wahl);
        if (wahl < 0) return;
        char z[32];
        if (wahl == 0) einstellung_senden("musik", an ? "false" : "true");
        else if (wahl == 1) {
            int v = regler(T("Musik-Lautstärke"), T("Wie laut soll die Musik im Menü sein?"), ml);
            snprintf(z, sizeof z, "%d", v);
            einstellung_senden("musik_lautstaerke", z);
        } else if (wahl == 2) {
            const char *s[SENDER_ANZAHL + 1], *info_r[SENDER_ANZAHL + 1];
            s[0] = T("Zufälliger Retro-Sender (bei jedem Start)"); info_r[0] = NULL;
            for (int i = 0; i < SENDER_ANZAHL; i++) { s[i + 1] = SENDER_NAME[i][0]; info_r[i + 1] = T(SENDER_NAME[i][1]); }
            int w = auswahl(T("Sender"), T("Internetradio – braucht WLAN."), s, info_r, SENDER_ANZAHL + 1, si + 1);
            if (w >= 0) {
                char j[48];
                snprintf(j, sizeof j, "\"%s\"", w == 0 ? "zufall" : SENDER[w - 1][0]);
                einstellung_senden("radio", j);
                if (!an) einstellung_senden("musik", "true");
            }
        } else if (wahl == 3) {
            int v = regler(T("Geräusche"), T("Wie laut sollen CD-Laufwerk und Klicks sein?"), gl);
            snprintf(z, sizeof z, "%d", v);
            einstellung_senden("lautstaerke_effekte", z);
            geraeusch("cd_ein.wav");
        } else {
            hinweis(T("Lautstärke des Geräts"), T("Die Gesamtlautstärke stellst du mit den beiden Tasten an der Seite des "
                                                   "Miyoo ein – im Menü und in jedem Spiel."), "OK");
        }
        if (wahl <= 2) { musik_aus(); musik_an(); }
    }
}

static JWert *senden_mit_fehler_kurz(const char *pfad, const char *json, const char *titel)
{
    int st;
    char *t = netz_senden(pfad, json, &st, 30);
    JWert *a = json_lesen(t);
    free(t);
    const char *f = json_text(a, "fehler", NULL);
    if (st != 200 || f || !a) { hinweis(titel, f ? f : T("Das hat nicht geklappt."), "OK"); json_frei(a); return NULL; }
    return a;
}

/* --- Absturz-Hilfe (wie absturzFenster am PC) ------------------------------------------ */
static void spiel_laeuft_abwarten(void)
{
    im_spiel = 1;
    musik_aus();
    int spiel = 0;
    for (int i = 0; i < 30 && !spiel; i++) { status_holen(&spiel); if (!spiel) usleep(200000); }
    if (spiel) spiel_abwarten();
    else { musik_an(); im_spiel = 0; }
}

static void absturz_zeigen(void)
{
    for (int versuch = 0; versuch < 3 && !absturz.da; versuch++) { usleep(400000); status_holen(NULL); }
    pthread_mutex_lock(&absturz_sperre);
    if (!absturz.da) { pthread_mutex_unlock(&absturz_sperre); return; }
    Absturz a = absturz;
    absturz.da = 0;
    pthread_mutex_unlock(&absturz_sperre);
    char frage_t[900], titel[220];
    snprintf(frage_t, sizeof frage_t, "%s %s", a.grund, a.rat);
    snprintf(titel, sizeof titel, T("„%s“ hat sofort aufgehört"), a.name);
    const char *loes = !strcmp(a.loesung, "setup") ? T("Setup starten") : !strcmp(a.loesung, "langsamer") ? T("Langsamer starten") :
                       !strcmp(a.loesung, "loadfix") ? T("Mit Speicher-Trick starten") : NULL;
    for (;;) {
        const char *e[4];
        int was[4], n = 0;
        if (loes) { e[n] = loes; was[n++] = 0; }
        e[n] = T("Nochmal starten"); was[n++] = 1;
        if (a.schirm[0]) { e[n] = T("DOS-Bildschirm ansehen"); was[n++] = 2; }
        e[n] = T("Schließen"); was[n++] = 3;
        int w = auswahl(titel, frage_t, e, NULL, n, 0);
        if (w < 0 || was[w] == 3) return;
        if (was[w] == 2) { text_lesen_fenster(T("Das stand zuletzt auf dem DOS-Bildschirm"), a.schirm); continue; }
        if (was[w] == 1) { spiel_starten(a.id); return; }
        if (!strcmp(a.loesung, "setup")) { spiel_starten_modus(a.id, "setup"); return; }
        char idj[100], json[200];
        netz_json_text(idj, sizeof idj, a.id);
        snprintf(json, sizeof json, "{\"id\": %s, \"loesung\": \"%s\"}", idj, a.loesung);
        im_spiel = 1;                /* Musik vorher aus (sonst ist der Tonchip für DOSBox belegt) */
        musik_aus();
        JWert *r = senden_mit_fehler_kurz("/api/hilfe", json, a.name);
        if (!r) { musik_an(); im_spiel = 0; return; }
        json_frei(r);
        spiel_laeuft_abwarten();
        absturz_zeigen();
        return;
    }
}

/* --- Über, Neustart, Updates ------------------------------------------------------------- */
static void ueber_fenster(void)
{
    char t[1000], gruss[120] = "", ip[64] = "";
    FILE *p = popen("ip -4 addr show wlan0 2>/dev/null | awk '/inet /{print $2}' | cut -d/ -f1", "r");
    if (p) { if (fgets(ip, sizeof ip, p)) ip[strcspn(ip, "\n")] = 0; pclose(p); }
    status_holen(NULL);
    if (mein_name[0]) snprintf(gruss, sizeof gruss, T("Hallo, %s!\n\n"), mein_name);
    snprintf(t, sizeof t, T("%sDave Box %s · Dave OS für Miyoo Mini Plus\n\n%d Spiele · %.1f GB frei auf der SD-Karte\n"
                            "WLAN: %s%s%s\n\nDie Dave Box ist freie Software (GPL-3.0). Spiele laufen mit DOSBox, "
                            "ScummVM, DevilutionX und EDuke32."),
             gruss, version[0] ? version : T("(Version unbekannt)"), anzahl_spiele, frei_bytes / 1e9,
             wlan_da ? T("verbunden") : T("aus"), ip[0] ? " · IP " : "", ip);
    hinweis(T("Über"), t, "OK");
}

static void neustart(void)
{
    FILE *f = fopen("/tmp/daveos_neustart", "w"); if (f) fclose(f);
    laeuft = 0;
}

static void updates_fenster(void)
{
    char t[600];
    snprintf(t, sizeof t, T("Installiert: Dave Box %s.\n\nDave OS für den Miyoo ist noch nicht veröffentlicht. Bis dahin kommt "
                            "jede neue Fassung mit einer frisch gebauten SD-Karte bzw. direkt vom PC."),
             version[0] ? version : T("(Version unbekannt)"));
    hinweis(T("Updates"), t, "OK");
}
