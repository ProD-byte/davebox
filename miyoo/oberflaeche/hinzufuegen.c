/* Dave OS – Spiele hinzufügen (wird in main.c eingebunden, nach funktionen.c).
   Wie in der großen Dave Box: aus dem Internet (Archive.org, MyAbandonware, Freeware, Demoszene)
   oder vom Ordner „Eingang“ auf der SD-Karte; danach Vorschlag, Hinzufügen und ggf. Installation. */

static const char *GENRE_LISTE[] = {"Neu", "Action", "Strategie", "Abenteuer", "Jump & Run", "Knobeln", "Rennen",
                                    "Simulation", "Rollenspiel", "Sport", "Lernen"};
#define GENRE_ANZAHL 11

/* --- Fortschritt einer Server-Aufgabe ------------------------------------------------ */
static const char *fs_titel;
static char fs_text[300];
static int fs_prozent;
static void fortschritt_zeichnen(void)
{
    schreibtisch();
    int x = 60, y = 140, w = BREITE - 120, h = 190;
    fenster(x, y, w, h, fs_titel);
    text_kasten(f_text, fs_text, x + 24, y + 50, w - 48, 3, 0, F_GRAU_HELL);
    int bx = x + 24, by = y + 120, bw = w - 48;
    rund(bx, by, bw, 18, 6, F_PETROL, 255);
    if (fs_prozent > 0) rund(bx, by, bw * fs_prozent / 100 < 12 ? 12 : bw * fs_prozent / 100, 18, 6, F_ORANGE, 255);
    char p[16];
    snprintf(p, sizeof p, "%d %%", fs_prozent);
    text(f_klein, p, x + w - 24, y + h - 30, F_GRAU, RECHTS);
}

/* Wartet, bis die Aufgabe fertig ist. Rückgabe: die fertige Aufgabe (json_frei!) oder NULL (Fehler gezeigt). */
static JWert *aufgabe_abwarten(JWert *a, const char *titel)
{
    char id[64];
    kopiere(id, sizeof id, json_text(a, "id", ""));
    fs_titel = titel;
    void (*bild_vorher)(void) = modal_bild;
    modal_bild = fortschritt_zeichnen;
    JWert *jetzt = a;
    for (;;) {
        fs_prozent = (int)json_zahl(jetzt, "prozent", 0);
        kopiere(fs_text, sizeof fs_text, json_text(jetzt, "text", T("Bitte warten …")));
        if (json_wahr(jetzt, "fertig")) break;
        fortschritt_zeichnen();
        grafik_zeigen();
        for (int i = 0; i < 8; i++) {           /* ~0,4 s, Fotos/Fernbedienung bleiben bedienbar */
            SDL_Event e;
            while (SDL_PollEvent(&e)) {}
            SDL_Delay(50);
        }
        char pfad[120];
        snprintf(pfad, sizeof pfad, "/api/aufgabe?id=%s", id);
        char *t = netz_holen(pfad, NULL, NULL, 15);
        JWert *n = json_lesen(t);
        free(t);
        if (!n) continue;
        if (jetzt != a) json_frei(jetzt);
        jetzt = n;
    }
    modal_bild = bild_vorher;
    neu_zeichnen = 1;
    const char *f = json_text(jetzt, "fehler", NULL);
    if (f) {
        hinweis(titel, f, "OK");
        if (jetzt != a) json_frei(jetzt);
        return NULL;
    }
    if (jetzt == a) {                            /* schon fertig: Kopie, damit der Aufrufer frei entscheiden kann */
        char pfad[120];
        snprintf(pfad, sizeof pfad, "/api/aufgabe?id=%s", id);
        char *t = netz_holen(pfad, NULL, NULL, 15);
        jetzt = json_lesen(t);
        free(t);
    }
    return jetzt;
}

/* POST mit Fehlermeldung als Hinweis. Rückgabe: Antwort (json_frei!) oder NULL. */
static JWert *senden_mit_fehler(const char *pfad, const char *json, const char *titel, int wartezeit)
{
    int st;
    char *t = netz_senden(pfad, json, &st, wartezeit);
    JWert *a = json_lesen(t);
    free(t);
    const char *f = json_text(a, "fehler", NULL);
    if (st != 200 || f || !a) {
        hinweis(titel, f ? f : T("Das hat nicht geklappt. Ist der Dave-Box-Dienst noch da?"), "OK");
        json_frei(a);
        return NULL;
    }
    return a;
}

/* --- Nach der Installation: womit startet das Spiel? ------------------------------------ */
static void startprogramm_waehlen(const char *id, int nach_install)
{
    char pfad[200], idk[120];
    url_kod(idk, sizeof idk, id);
    snprintf(pfad, sizeof pfad, "/api/programme?id=%s", idk);
    char *t = netz_holen(pfad, NULL, NULL, 30);
    JWert *d = json_lesen(t);
    free(t);
    JWert *progs = json_feld(d, "programme");
    int n = json_anzahl(progs);
    if (!n) {
        hinweis(T("Installation"), T("Auf der Spiel-Festplatte ist nichts angekommen – die Installation hat offenbar nicht "
                                     "geklappt. Über „Mehr …“ → „Entfernen“ kannst du es wieder löschen."), "OK");
        json_frei(d);
        return;
    }
    const char **e = calloc(n, sizeof *e);
    int i = 0, start = 0;
    const char *jetzt = json_text(json_feld(d, "spiel"), "start", "");
    for (JWert *p = progs->kind; p && i < n; p = p->naechstes, i++) {
        e[i] = json_text(p, "pfad", "?");
        const char *b = strrchr(e[i], '/');
        if (jetzt[0] && !strcasecmp(b ? b + 1 : e[i], jetzt)) start = i;
    }
    int w = auswahl(T("Startprogramm"), nach_install ? T("Installation beendet. Womit startet das Spiel?")
                                                     : T("Womit startet das Spiel?"), e, NULL, n, start);
    if (w >= 0) {
        char idj[100], pj[400], json[600];
        netz_json_text(idj, sizeof idj, id);
        netz_json_text(pj, sizeof pj, e[w]);
        snprintf(json, sizeof json, "{\"id\": %s, \"start\": %s}", idj, pj);
        JWert *a = senden_mit_fehler("/api/spiel", json, T("Startprogramm"), 15);
        json_frei(a);
        spiele_laden();
        melde(T("Fertig! Das Spiel steht jetzt im Menü."));
    }
    free(e);
    json_frei(d);
}

/* --- Vorschlag nach der Prüfung (wie vorschlagFenster am PC) ------------------------------ */
static int prog_rolle(JWert *p, const char *a, const char *b)
{
    const char *r = json_text(p, "rolle", "");
    return !strcmp(r, a) || (b && !strcmp(r, b));
}

static void prog_text(JWert *p, char *ziel, size_t n)
{
    const char *ort = json_text(p, "ort", "");
    snprintf(ziel, n, "%s%s", !strcmp(ort, "cd") ? "CD: " : !strcmp(ort, "diskette") ? T("Diskette: ") : "",
             json_text(p, "pfad", "?"));
}

static JWert *prog_waehlen(const char *titel, JWert *programme, const char *rolle1, const char *rolle2, JWert *jetzt)
{
    int n = 0;
    for (JWert *p = programme ? programme->kind : NULL; p; p = p->naechstes) n += prog_rolle(p, rolle1, rolle2);
    if (!n) for (JWert *p = programme ? programme->kind : NULL; p; p = p->naechstes) n++;
    if (!n) return jetzt;
    const char **e = calloc(n, sizeof *e);
    JWert **z = calloc(n, sizeof *z);
    char (*puf)[200] = calloc(n, sizeof *puf);
    int i = 0, start = 0, alle = 0;
    for (JWert *p = programme->kind; p; p = p->naechstes) alle += prog_rolle(p, rolle1, rolle2);
    for (JWert *p = programme->kind; p && i < n; p = p->naechstes) {
        if (alle && !prog_rolle(p, rolle1, rolle2)) continue;
        prog_text(p, puf[i], sizeof puf[i]);
        e[i] = puf[i];
        z[i] = p;
        if (p == jetzt) start = i;
        i++;
    }
    int w = auswahl(titel, NULL, e, NULL, i, start);
    JWert *aus = w >= 0 ? z[w] : jetzt;
    free(e); free(z); free(puf);
    return aus;
}

static JWert *prog_finden(JWert *programme, JWert *muster)
{
    if (!muster || muster->typ != J_OBJEKT) return NULL;
    for (JWert *p = programme ? programme->kind : NULL; p; p = p->naechstes)
        if (!strcmp(json_text(p, "pfad", ""), json_text(muster, "pfad", "-")) &&
            !strcmp(json_text(p, "ort", ""), json_text(muster, "ort", "-")))
            return p;
    return NULL;
}

static void prog_json(JWert *p, char *ziel, size_t n)
{
    if (!p) { snprintf(ziel, n, "null"); return; }
    char pf[400], o[40];
    netz_json_text(pf, sizeof pf, json_text(p, "pfad", ""));
    netz_json_text(o, sizeof o, json_text(p, "ort", ""));
    snprintf(ziel, n, "{\"pfad\": %s, \"ort\": %s}", pf, o);
}

static void spiel_nach_installation(const char *id);

/* r: Ergebnis der Prüfung (/api/analyse). Rückgabe 1 = hinzugefügt */
static int vorschlag(JWert *r)
{
    char name[160];
    kopiere(name, sizeof name, json_text(r, "name", "?"));
    int genre = 0, maus = json_wahr(r, "maus");
    int sv = json_feld(r, "scummvm") && json_feld(r, "scummvm")->typ == J_OBJEKT;
    int dx = json_feld(r, "diablo") && json_feld(r, "diablo")->typ == J_OBJEKT;
    JWert *progs = json_feld(r, "programme");
    JWert *start = prog_finden(progs, json_feld(r, "start"));
    JWert *inst = prog_finden(progs, json_feld(r, "installer"));
    int hat_inst = 0, hat_start = 0;
    for (JWert *p = progs ? progs->kind : NULL; p; p = p->naechstes) {
        hat_inst |= prog_rolle(p, "install", "setup");
        hat_start |= prog_rolle(p, "start", "andere");
    }
    hat_inst |= inst != NULL;
    int installieren = !strcmp(json_text(r, "empfehlung", ""), "installieren") && hat_inst;
    if (!hat_start && hat_inst) installieren = 1;
    int wahl = 0;
    for (;;) {
        char z_start[200] = "", z_inst[200] = "";
        if (start) prog_text(start, z_start, sizeof z_start);
        if (inst) prog_text(inst, z_inst, sizeof z_inst);
        const char *e[8], *re[8];
        int was[8], n = 0;
        e[n] = T("Name"); re[n] = name; was[n++] = 0;
        e[n] = T("Art"); re[n] = T(GENRE_LISTE[genre]); was[n++] = 1;
        if (!sv && !dx) {
            e[n] = T("So kommt es auf die Box"); re[n] = installieren ? T("erst installieren") : T("direkt spielbar"); was[n++] = 2;
            if (installieren) { e[n] = T("Installationsprogramm"); re[n] = z_inst[0] ? z_inst : "–"; was[n++] = 3; }
            else { e[n] = T("Startprogramm"); re[n] = z_start[0] ? z_start : "–"; was[n++] = 4; }
            e[n] = T("Braucht die Maus"); re[n] = maus ? T("ja") : T("nein"); was[n++] = 5;
        }
        e[n] = T("＋ Hinzufügen"); re[n] = sv ? "ScummVM" : dx ? "DevilutionX" : NULL; was[n++] = 6;
        if (json_text(r, "download", NULL)) { e[n] = T("Download löschen"); re[n] = NULL; was[n++] = 7; }
        /* Hinweise der Prüfung (z. B. „Windows-Spiel“) als Frage oben */
        char hinw[400] = "";
        JWert *h = json_feld(r, "hinweise");
        if (h && h->kind) kopiere(hinw, sizeof hinw, h->kind->typ == J_TEXT ? h->kind->text : "");
        wahl = auswahl(T("Spiel hinzufügen – Vorschlag"), hinw[0] ? hinw : NULL, e, re, n, wahl);
        if (wahl < 0) return 0;
        switch (was[wahl]) {
        case 0: eingabe(T("Name"), T("Wie soll das Spiel heißen?"), name, 40, 0); break;
        case 1: {
            const char *g[GENRE_ANZAHL];
            for (int i = 0; i < GENRE_ANZAHL; i++) g[i] = T(GENRE_LISTE[i]);
            int w = auswahl(T("Art"), NULL, g, NULL, GENRE_ANZAHL, genre);
            if (w >= 0) genre = w;
            break;
        }
        case 2:
            if (installieren && hat_start) installieren = 0;
            else if (!installieren && hat_inst) installieren = 1;
            else hinweis(T("Spiel hinzufügen"), installieren ? T("Ohne Installation gibt es hier kein Startprogramm.")
                                                             : T("Hier gibt es kein Installationsprogramm."), "OK");
            break;
        case 3: inst = prog_waehlen(T("Installationsprogramm"), progs, "install", "setup", inst); break;
        case 4: start = prog_waehlen(T("Startprogramm"), progs, "start", "andere", start); break;
        case 5: maus = !maus; break;
        case 7: {
            const char *jn[] = {T("Nein, behalten"), T("Ja, löschen")};
            if (auswahl(T("Download löschen"), T("Die geladenen Dateien kommen weg. Du kannst sie jederzeit neu laden."),
                        jn, NULL, 2, 0) != 1) break;
            char tj[120], json[200];
            netz_json_text(tj, sizeof tj, json_text(r, "token", ""));
            snprintf(json, sizeof json, "{\"token\": %s}", tj);
            json_frei(senden_mit_fehler("/api/download/loeschen", json, T("Download löschen"), 30));
            return 0;
        }
        case 6: {
            if (!sv && !dx && !installieren && !start) { hinweis(T("Hinzufügen"), T("Bitte ein Startprogramm auswählen."), "OK"); break; }
            char json[2400], tj[120], nj[200], gj[60], sj[500], ij[500];
            netz_json_text(tj, sizeof tj, json_text(r, "token", ""));
            netz_json_text(nj, sizeof nj, name);
            netz_json_text(gj, sizeof gj, GENRE_LISTE[genre]);
            prog_json(installieren ? NULL : start, sj, sizeof sj);
            prog_json(installieren ? inst : NULL, ij, sizeof ij);
            snprintf(json, sizeof json, "{\"token\": %s, \"name\": %s, \"genre\": %s, \"maus\": %s, \"modus\": \"%s\", "
                     "\"start\": %s, \"installer\": %s, \"setup\": null, \"addon_von\": null, \"jahr\": null}",
                     tj, nj, gj, maus ? "true" : "false",
                     dx ? "devilutionx" : sv ? "scummvm" : installieren ? "installieren" : "spielen", sj, ij);
            JWert *a = senden_mit_fehler("/api/hinzufuegen", json, T("Spiel hinzufügen"), 30);
            if (!a) break;
            char titel[200];
            snprintf(titel, sizeof titel, T("„%s“ kommt in die Dave Box …"), name);
            JWert *fertig = aufgabe_abwarten(a, titel);
            if (fertig != a) json_frei(a);
            if (!fertig) return 0;
            JWert *erg = json_feld(fertig, "ergebnis");
            char id[64];
            kopiere(id, sizeof id, json_text(erg, "id", ""));
            int inst_laeuft = json_wahr(erg, "installieren");
            json_frei(fertig);
            spiele_laden();
            if (inst_laeuft) spiel_nach_installation(id);
            else melde(T("Fertig! Das Spiel steht jetzt im Menü."));
            return 1;
        }
        }
    }
}

/* Die Installation läuft in DOSBox: Bildschirm freigeben, danach das Startprogramm wählen */
static void spiel_nach_installation(const char *id)
{
    hinweis(T("Installation"), T("Gleich startet das Installationsprogramm. Fragt es nach dem Ziel: einfach so lassen (C:\\…) "
                                 "und Start (Enter) drücken. Nächste Diskette oder CD: Select + Menü → „Nächste CD/Diskette“. "
                                 "Am Ende landest du wieder hier."), T("Los geht's"));
    int spiel = 0;
    for (int i = 0; i < 30 && !spiel; i++) { status_holen(&spiel); if (!spiel) usleep(200000); }
    if (spiel) spiel_abwarten();
    startprogramm_waehlen(id, 1);
}

/* Prüfen (Analyse) einer Datei aus einer Quelle und Vorschlag zeigen */
static void pruefen_und_vorschlagen(const char *quelle, const char *pfad)
{
    char qj[120], pj[600], json[800];
    netz_json_text(qj, sizeof qj, quelle);
    netz_json_text(pj, sizeof pj, pfad);
    snprintf(json, sizeof json, "{\"quelle\": %s, \"pfad\": %s}", qj, pj);
    JWert *a = senden_mit_fehler("/api/analyse", json, T("Spiel hinzufügen"), 30);
    if (!a) return;
    char titel[300];
    const char *kurz = strrchr(pfad, '/');
    snprintf(titel, sizeof titel, T("Ich schaue mir „%s“ an …"), kurz ? kurz + 1 : pfad);
    JWert *fertig = aufgabe_abwarten(a, titel);
    if (fertig != a) json_frei(a);
    if (!fertig) return;
    vorschlag(json_feld(fertig, "ergebnis"));
    json_frei(fertig);
}

/* --- Ordner „Eingang“ (SD-Karte) und USB ------------------------------------------------- */
static void eingang_oeffnen(void)
{
    char *t = netz_holen("/api/quellen", NULL, NULL, 10);
    JWert *ql = json_lesen(t);
    free(t);
    int nq = json_anzahl(ql);
    if (!nq) {
        hinweis(T("Spiel hinzufügen"), T("Lege ZIP-Dateien, CD- oder Disketten-Abbilder in den Ordner „Eingang“ auf der "
                                         "SD-Karte (am PC über den Kartenleser oder per FTP) – dann stehen sie hier."), "OK");
        json_frei(ql);
        return;
    }
    char quelle[80];
    kopiere(quelle, sizeof quelle, json_text(ql->kind, "id", "eingang"));
    json_frei(ql);
    char pfad[600] = "";
    int wahl = 0;
    for (;;) {
        char qk[120], pk[900], anf[1200];
        url_kod(qk, sizeof qk, quelle);
        url_kod(pk, sizeof pk, pfad);
        snprintf(anf, sizeof anf, "/api/dateien?quelle=%s&pfad=%s", qk, pk);
        t = netz_holen(anf, NULL, NULL, 20);
        JWert *d = json_lesen(t);
        free(t);
        JWert *ee = json_feld(d, "eintraege");
        int n = json_anzahl(ee), m = 0;
        const char **e = calloc(n + 2, sizeof *e), **re = calloc(n + 2, sizeof *re);
        JWert **z = calloc(n + 2, sizeof *z);
        if (pfad[0]) { e[m] = T("◀ Zurück"); re[m] = NULL; z[m++] = NULL; }
        for (JWert *x = ee ? ee->kind : NULL; x; x = x->naechstes) {
            const char *art = json_text(x, "art", "");
            if (!strcmp(art, "datei")) continue;
            e[m] = json_text(x, "name", "?");
            re[m] = !strcmp(art, "ordner") ? T("Ordner") : !strcmp(art, "archiv") ? T("Archiv") : !strcmp(art, "cd") ? "CD" :
                    !strcmp(art, "diskette") ? T("Diskette") : !strcmp(art, "programm") ? T("Programm") : NULL;
            z[m++] = x;
        }
        if (!m) {
            hinweis(T("Eingang"), T("Der Ordner „Eingang“ auf der SD-Karte ist leer. Lege dort ZIP-Dateien, CD- oder "
                                    "Disketten-Abbilder ab (am PC über den Kartenleser oder per FTP)."), "OK");
            free(e); free(re); free(z); json_frei(d);
            return;
        }
        char titel[200];
        snprintf(titel, sizeof titel, "%s%s%s", T("Eingang"), pfad[0] ? " / " : "", pfad);
        wahl = auswahl(titel, NULL, e, re, m, wahl);
        if (wahl < 0) { free(e); free(re); free(z); json_frei(d); return; }
        if (!z[wahl]) {                                   /* eine Ebene hoch */
            char *s = strrchr(pfad, '/');
            if (s) *s = 0; else pfad[0] = 0;
            wahl = 0;
        } else {
            char neu[600];
            snprintf(neu, sizeof neu, "%s%s%s", pfad, pfad[0] ? "/" : "", json_text(z[wahl], "name", ""));
            const char *art = json_text(z[wahl], "art", "");
            int ordner = !strcmp(art, "ordner");
            const char *wie[] = {T("Als Spiel hinzufügen"), T("Ordner öffnen")};
            int w = ordner ? auswahl(json_text(z[wahl], "name", ""), NULL, wie, NULL, 2, 0) : 0;
            if (w == 1) { kopiere(pfad, sizeof pfad, neu); wahl = 0; }
            else if (w == 0) {
                free(e); free(re); free(z); json_frei(d);
                pruefen_und_vorschlagen(quelle, neu);
                return;
            }
        }
        free(e); free(re); free(z);
        json_frei(d);
    }
}

/* --- Spiele aus dem Internet ----------------------------------------------------------- */
static const char *QUELLE_K[] = {"davebox", "scummvm", "spiele", "mya", "demoszene", "software"};
static const char *QUELLE_T[] = {"Dave Box – eigene Spiele & Demos", "Freeware-Spiele (ScummVM, legal)",
                                 "DOS-Spiele (Archive.org)", "DOS-Abandonware (MyAbandonware)", "Demoszene (Archive.org)",
                                 "Überall suchen (ganz Archive.org)"};
#define QUELLEN_ANZAHL 6

static void archiv_laden_fenster(JWert *treffer)
{
    char idk[300], anf[400];
    url_kod(idk, sizeof idk, json_text(treffer, "id", ""));
    snprintf(anf, sizeof anf, "/api/archiv/dateien?id=%s", idk);
    bitte_warten(T("Spiele aus dem Internet"), T("Ich sehe nach, welche Dateien es gibt …"));
    char *t = netz_holen(anf, NULL, NULL, 60);
    JWert *info = json_lesen(t);
    free(t);
    if (!info || json_text(info, "fehler", NULL)) {
        hinweis(T("Spiele aus dem Internet"), json_text(info, "fehler", T("Keine Verbindung.")), "OK");
        json_frei(info);
        return;
    }
    JWert *dat = json_feld(info, "dateien"), *hb = json_feld(info, "handbuecher"), *vor = json_feld(info, "vorauswahl");
    int nd = json_anzahl(dat), nh = json_anzahl(hb), n = nd + nh;
    if (!nd) {
        hinweis(T("Spiele aus dem Internet"), T("In diesem Eintrag gibt es keine Datei, die die Dave Box verwenden kann "
                                                "(ZIP, CD- oder Disketten-Abbild)."), "OK");
        json_frei(info);
        return;
    }
    JWert **z = calloc(n, sizeof *z);
    int *an = calloc(n, sizeof *an), i = 0;
    for (JWert *x = dat->kind; x; x = x->naechstes, i++) {
        z[i] = x;
        if (vor && vor->typ == J_LISTE) {
            for (JWert *v = vor->kind; v; v = v->naechstes)
                if (v->typ == J_TEXT && !strcmp(v->text, json_text(x, "name", ""))) an[i] = 1;
        } else an[i] = i == 0;
    }
    for (JWert *x = hb ? hb->kind : NULL; x; x = x->naechstes, i++) { z[i] = x; an[i] = 1; }
    const char **e = calloc(n + 1, sizeof *e), **re = calloc(n + 1, sizeof *re);
    char (*puf)[220] = calloc(n + 1, sizeof *puf), (*gr)[40] = calloc(n + 1, sizeof *gr);
    int wahl = 0;
    for (;;) {
        double summe = 0;
        int anzahl = 0;
        for (i = 0; i < n; i++) {
            snprintf(puf[i], sizeof puf[i], "%s %s%s", an[i] ? "☑" : "☐", i >= nd ? T("Handbuch: ") : "",
                     json_text(z[i], "anzeige", json_text(z[i], "name", "?")));
            double g = json_zahl(z[i], "groesse", 0);
            snprintf(gr[i], sizeof gr[i], "%.1f MB", g / 1e6);
            e[i] = puf[i];
            re[i] = gr[i];
            if (an[i] && i < nd) { summe += g; anzahl++; }
        }
        snprintf(puf[n], sizeof puf[n], T("⬇ Laden (%d · %.0f MB)"), anzahl, summe / 1e6);
        e[n] = puf[n];
        re[n] = NULL;
        wahl = auswahl(json_text(info, "titel", T("Herunterladen")), T("A hakt an oder ab. Ganz unten: Laden."), e, re, n + 1, wahl);
        if (wahl < 0) break;
        if (wahl < n) { an[wahl] = !an[wahl]; continue; }
        if (!anzahl) { hinweis(T("Herunterladen"), T("Bitte mindestens eine Datei anhaken."), "OK"); continue; }
        /* {id, titel, dateien: [...], handbuecher: [...]} */
        size_t platz = 1024;
        for (i = 0; i < n; i++) platz += strlen(json_text(z[i], "name", "")) * 2 + 16;
        char *json = malloc(platz), w[600];
        int k = 0;
        netz_json_text(w, sizeof w, json_text(treffer, "id", ""));
        k += snprintf(json + k, platz - k, "{\"id\": %s, ", w);
        netz_json_text(w, sizeof w, json_text(treffer, "titel", ""));
        k += snprintf(json + k, platz - k, "\"titel\": %s, \"dateien\": [", w);
        int erst = 1;
        for (i = 0; i < nd; i++) if (an[i]) {
            netz_json_text(w, sizeof w, json_text(z[i], "name", ""));
            k += snprintf(json + k, platz - k, "%s%s", erst ? "" : ", ", w); erst = 0;
        }
        k += snprintf(json + k, platz - k, "], \"handbuecher\": [");
        erst = 1;
        for (i = nd; i < n; i++) if (an[i]) {
            netz_json_text(w, sizeof w, json_text(z[i], "name", ""));
            k += snprintf(json + k, platz - k, "%s%s", erst ? "" : ", ", w); erst = 0;
        }
        snprintf(json + k, platz - k, "]}");
        JWert *a = senden_mit_fehler("/api/archiv/laden", json, T("Herunterladen"), 30);
        free(json);
        if (a) {
            char m[300];
            snprintf(m, sizeof m, T("„%s“ lädt jetzt im Hintergrund. Ist es fertig, findest du es unter „Spiel hinzufügen“ "
                                    "(erste Kachel) – dort einrichten."), json_text(treffer, "titel", ""));
            hinweis(T("Herunterladen"), m, "OK");
            json_frei(a);
        }
        break;
    }
    free(z); free(an); free(e); free(re); free(puf); free(gr);
    json_frei(info);
}

static void demo_laden(JWert *treffer)
{
    char w[300], json[400];
    netz_json_text(w, sizeof w, json_text(treffer, "id", ""));
    snprintf(json, sizeof json, "{\"ids\": [%s]}", w);
    JWert *a = senden_mit_fehler("/api/demoszene", json, T("Demoszene"), 30);
    if (!a) return;
    JWert *f = aufgabe_abwarten(a, T("Demoszene"));
    if (f != a) json_frei(a);
    if (!f) return;
    json_frei(f);
    spiele_laden();
    melde(T("Fertig! Die Demo steht jetzt im Menü."));
}

static void internet_fenster(void)
{
    char merker[600];
    snprintf(merker, sizeof merker, "%s/../daten/archiv_hinweis_gelesen", ui_ordner);
    if (access(merker, F_OK) != 0) {
        if (!hinweis(T("Bevor es losgeht"), T("Auf archive.org liegen auch Kopien von Originalspielen. Solche Kopien "
                     "herunterzuladen ist ohne eigene Lizenz illegal. Erlaubt sind z. B. Shareware, Freeware und Demos. "
                     "Die Dave Box zeigt nur, was archive.org anbietet – was du herunterlädst, verantwortest du selbst."),
                     T("Verstanden")))
            return;
        FILE *f = fopen(merker, "w");
        if (f) fclose(f);
    }
    static int quelle = 1;
    static char suchwort[80];
    for (;;) {
        const char *q[QUELLEN_ANZAHL];
        for (int i = 0; i < QUELLEN_ANZAHL; i++) q[i] = T(QUELLE_T[i]);
        int w = auswahl(T("Spiele aus dem Internet"), T("Wo soll ich suchen?"), q, NULL, QUELLEN_ANZAHL, quelle);
        if (w < 0) return;
        quelle = w;
        int alle = quelle <= 1;                  /* Dave Box und Freeware: gleich alles zeigen */
        if (!alle && !eingabe(T("Suchen"), T("Wie heißt das Spiel? (z. B. Lemmings)"), suchwort, 60, 1)) continue;
        if (!alle && !suchwort[0]) continue;
        const char *sammlung = QUELLE_K[quelle];
        int seite = 1, wahl = 0;
        JWert *treffer_alle[400];
        int nt = 0, gesamt = 0;
        JWert *antworten[20];
        int na = 0;
        for (;;) {
            if (na < 20 && (seite == 1 || nt < gesamt)) {
                char sk[200], anf[400];
                url_kod(sk, sizeof sk, alle ? "" : suchwort);
                snprintf(anf, sizeof anf, "/api/archiv/suche?text=%s&sammlung=%s&seite=%d", sk, sammlung, seite);
                bitte_warten(T("Spiele aus dem Internet"), T("Suche …"));
                char *t = netz_holen(anf, NULL, NULL, 60);
                JWert *erg = json_lesen(t);
                free(t);
                if (!erg || json_text(erg, "fehler", NULL)) {
                    hinweis(T("Spiele aus dem Internet"), json_text(erg, "fehler", T("Keine Verbindung zum Internet.")), "OK");
                    json_frei(erg);
                    break;
                }
                /* nichts gefunden: eine Stufe weiter (wie am PC) */
                if (seite == 1 && !json_anzahl(json_feld(erg, "treffer")) && !alle) {
                    const char *weiter = !strcmp(sammlung, "mya") ? "spiele" : !strcmp(sammlung, "spiele") ? "software" :
                                         !strcmp(sammlung, "software") ? "archiv" : NULL;
                    if (weiter) { json_frei(erg); sammlung = weiter; continue; }
                }
                antworten[na++] = erg;
                gesamt = (int)json_zahl(erg, "anzahl", 0);
                for (JWert *x = json_feld(erg, "treffer") ? json_feld(erg, "treffer")->kind : NULL; x && nt < 400; x = x->naechstes)
                    treffer_alle[nt++] = x;
                if (gesamt < nt) gesamt = nt;
            }
            if (!nt) { hinweis(T("Spiele aus dem Internet"), T("Nichts gefunden. Probier ein anderes Wort."), "OK"); break; }
            const char **e = calloc(nt + 1, sizeof *e), **re = calloc(nt + 1, sizeof *re);
            char (*neben)[60] = calloc(nt + 1, sizeof *neben);
            for (int i = 0; i < nt; i++) {
                e[i] = json_text(treffer_alle[i], "titel", "?");
                double j = json_zahl(treffer_alle[i], "jahr", 0);
                if (j > 0) snprintf(neben[i], sizeof neben[i], "%d", (int)j);
                re[i] = neben[i][0] ? neben[i] : NULL;
            }
            int mehr = nt < gesamt && na < 20;
            if (mehr) { e[nt] = T("+ Mehr zeigen"); re[nt] = NULL; }
            char titel[160];
            snprintf(titel, sizeof titel, T("%d von %d Treffern"), nt, gesamt);
            wahl = auswahl(titel, NULL, e, re, nt + mehr, wahl);
            free(e); free(re); free(neben);
            if (wahl < 0) break;
            if (wahl == nt) { seite++; continue; }
            JWert *t = treffer_alle[wahl];
            if (json_wahr(t, "demo") || !strcmp(sammlung, "demoszene")) demo_laden(t);
            else archiv_laden_fenster(t);
        }
        for (int i = 0; i < na; i++) json_frei(antworten[i]);
    }
}

/* --- „Spiel hinzufügen“ (erste Kachel und Dave-Menü) ------------------------------------- */
static void downloads_lesen(JWert **liste, JWert **status)
{
    char *t = netz_holen("/api/status", NULL, NULL, 10);
    *status = json_lesen(t);
    free(t);
    *liste = json_feld(*status, "downloads");
}

static void spiel_hinzufuegen_fenster(void)
{
    int wahl = 0;
    for (;;) {
        JWert *st, *dl;
        downloads_lesen(&dl, &st);
        int nd = json_anzahl(dl), n = 0;
        const char **e = calloc(nd + 3, sizeof *e), **re = calloc(nd + 3, sizeof *re);
        char (*z)[40] = calloc(nd + 3, sizeof *z);
        JWert **d = calloc(nd + 3, sizeof *d);
        for (JWert *x = dl ? dl->kind : NULL; x; x = x->naechstes) {
            e[n] = json_text(x, "name", "?");
            if (json_text(x, "fehler", NULL)) snprintf(z[n], sizeof z[n], "%s", T("Fehler"));
            else if (json_wahr(x, "fertig")) snprintf(z[n], sizeof z[n], "%s", T("✔ bereit – einrichten"));
            else snprintf(z[n], sizeof z[n], T("⬇ lädt … %d %%"), (int)json_zahl(x, "prozent", 0));
            re[n] = z[n];
            d[n++] = x;
        }
        e[n] = T("Spiele aus dem Internet"); re[n] = "Archive.org · MyAbandonware"; d[n++] = NULL;
        e[n] = T("Vom Ordner „Eingang“ (SD-Karte)"); re[n] = "ZIP · CD · Diskette"; d[n++] = NULL;
        wahl = auswahl(T("Spiel hinzufügen"), nd ? T("Oben stehen deine Downloads.") : NULL, e, re, n, wahl);
        if (wahl < 0) { free(e); free(re); free(z); free(d); json_frei(st); return; }
        if (wahl == n - 2) internet_fenster();
        else if (wahl == n - 1) eingang_oeffnen();
        else {
            JWert *x = d[wahl];
            char aid[64];
            kopiere(aid, sizeof aid, json_text(x, "id", ""));
            if (json_text(x, "fehler", NULL)) {
                char m[400];
                snprintf(m, sizeof m, T("„%s“ konnte nicht geladen werden: %s – Eintrag entfernen?"),
                         json_text(x, "name", ""), json_text(x, "fehler", ""));
                const char *jn[] = {T("Nein"), T("Ja, entfernen")};
                if (auswahl(T("Download"), m, jn, NULL, 2, 0) == 1) {
                    char aj[100], json[160];
                    netz_json_text(aj, sizeof aj, aid);
                    snprintf(json, sizeof json, "{\"id\": %s}", aj);
                    json_frei(senden_mit_fehler("/api/download/weg", json, T("Download"), 15));
                }
            } else if (!json_wahr(x, "fertig")) {
                char m[300];
                snprintf(m, sizeof m, T("„%s“ wird noch geladen (%d %%). Du kannst solange weiter stöbern oder spielen."),
                         json_text(x, "name", ""), (int)json_zahl(x, "prozent", 0));
                hinweis(T("Download läuft"), m, "OK");
            } else {
                char anf[120];
                snprintf(anf, sizeof anf, "/api/aufgabe?id=%s", aid);
                char *t = netz_holen(anf, NULL, NULL, 15);
                JWert *a = json_lesen(t);
                free(t);
                if (a && json_feld(a, "ergebnis") && json_feld(a, "ergebnis")->typ == J_OBJEKT)
                    vorschlag(json_feld(a, "ergebnis"));
                else hinweis(T("Download"), T("Die Daten sind nicht mehr da. Bitte noch einmal laden."), "OK");
                json_frei(a);
            }
        }
        free(e); free(re); free(z); free(d);
        json_frei(st);
    }
}
