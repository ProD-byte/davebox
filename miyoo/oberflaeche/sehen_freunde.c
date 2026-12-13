/* Dave OS – „Sehen & Hören“ und „Mit Freunden“ (wird in main.c eingebunden, nach hinzufuegen.c).
   Demoszene, DOS-Musik (Jukebox), Nachrichten, KI-Assistent, LAN-Party, Sprechfunk, Zuschauen. */

/* --- Demoszene: Katalog der berühmtesten PC-Demos ---------------------------------------- */
static void demoszene_fenster(void)
{
    bitte_warten(T("Demoszene"), T("Ich lade die Liste …"));
    char *t = netz_holen("/api/demoszene", NULL, NULL, 30);
    JWert *l = json_lesen(t);
    free(t);
    int n = json_anzahl(l);
    if (!n) { hinweis(T("Demoszene"), T("Die Liste ließ sich nicht laden."), "OK"); json_frei(l); return; }
    const char **e = calloc(n, sizeof *e), **re = calloc(n, sizeof *re);
    char (*puf)[200] = calloc(n, sizeof *puf), (*neben)[80] = calloc(n, sizeof *neben);
    JWert **z = calloc(n, sizeof *z);
    int wahl = 0;
    for (;;) {
        int i = 0;
        for (JWert *x = l->kind; x && i < n; x = x->naechstes, i++) {
            int da = json_text(x, "spiel", NULL) != NULL;
            snprintf(puf[i], sizeof puf[i], "%s%s", da ? "✔ " : "", json_text(x, "titel", "?"));
            double j = json_zahl(x, "jahr", 0);
            snprintf(neben[i], sizeof neben[i], "%s%s%.0f", json_text(x, "gruppe", ""), j > 0 ? " · " : "", j > 0 ? j : 0);
            if (j <= 0) neben[i][strlen(neben[i]) - 1] = 0;
            e[i] = puf[i]; re[i] = neben[i]; z[i] = x;
        }
        wahl = auswahl(T("Demoszene – berühmte PC-Demos"), NULL, e, re, n, wahl);
        if (wahl < 0) break;
        const char *sp = json_text(z[wahl], "spiel", NULL);
        char frage_t[600];
        snprintf(frage_t, sizeof frage_t, "%s", json_text(z[wahl], "satz", ""));
        const char *w[2];
        w[0] = sp ? T("▶ Ansehen") : T("⬇ In die Dave Box holen");
        w[1] = T("Zurück");
        if (auswahl(json_text(z[wahl], "titel", ""), frage_t, w, NULL, 2, 0) != 0) continue;
        if (sp) { char id[64]; kopiere(id, sizeof id, sp); free(e); free(re); free(puf); free(neben); free(z); json_frei(l); spiel_starten(id); return; }
        demo_laden(z[wahl]);
        /* Liste neu, damit das Häkchen erscheint */
        json_frei(l);
        t = netz_holen("/api/demoszene", NULL, NULL, 30);
        l = json_lesen(t);
        free(t);
        if (json_anzahl(l) != n) break;
    }
    free(e); free(re); free(puf); free(neben); free(z);
    json_frei(l);
}

/* --- Nachrichten an Freunde ------------------------------------------------------------- */
static void nachrichten_mit(const char *ich, const char *box)
{
    char ik[160], anf[300];
    url_kod(ik, sizeof ik, ich);
    snprintf(anf, sizeof anf, "/api/chat?mit=%s", ik);
    for (;;) {
        char *t = netz_holen(anf, NULL, NULL, 15);
        JWert *d = json_lesen(t);
        free(t);
        size_t platz = 8192;
        char *verlauf = malloc(platz);
        verlauf[0] = 0;
        JWert *nl = json_feld(d, "nachrichten");
        for (JWert *x = nl ? nl->kind : NULL; x; x = x->naechstes) {
            char z[700];
            int ich_sende = !strcmp(json_text(x, "von", ""), "ich");
            time_t wann = (time_t)json_zahl(x, "zeit", 0);
            struct tm *tm = localtime(&wann);
            snprintf(z, sizeof z, "[%02d:%02d] %s: %s%s\n", tm ? tm->tm_hour : 0, tm ? tm->tm_min : 0,
                     ich_sende ? T("Ich") : box, json_text(x, "text", ""),
                     ich_sende && json_feld(x, "ok") && json_feld(x, "ok")->typ == J_FALSCH ? T(" (nicht angekommen)") : "");
            if (strlen(verlauf) + strlen(z) + 1 < platz) strcat(verlauf, z);
        }
        json_frei(d);
        if (!verlauf[0]) snprintf(verlauf, platz, "%s", T("Noch keine Nachrichten."));
        char titel[200];
        snprintf(titel, sizeof titel, T("Nachrichten mit %s"), box);
        const char *w[] = {T("✎ Schreiben"), T("Verlauf lesen"), T("Zurück")};
        int a = auswahl(titel, verlauf, w, NULL, 3, 0);
        if (a == 1) { text_lesen_fenster(titel, verlauf); free(verlauf); continue; }
        free(verlauf);
        if (a != 0) return;
        char text[300] = "";
        if (!eingabe(titel, T("Deine Nachricht:"), text, 200, 1) || !text[0]) continue;
        char ij[200], tj[700], json[1000];
        netz_json_text(ij, sizeof ij, ich);
        netz_json_text(tj, sizeof tj, text);
        snprintf(json, sizeof json, "{\"aktion\": \"senden\", \"an\": %s, \"text\": %s}", ij, tj);
        json_frei(senden_mit_fehler("/api/chat", json, T("Nachrichten"), 15));
    }
}

static void nachrichten_fenster(void)
{
    int wahl = 0;
    for (;;) {
        char *t = netz_holen("/api/chat", NULL, NULL, 15);
        JWert *d = json_lesen(t);
        free(t);
        JWert *fl = json_feld(d, "freunde");
        int n = json_anzahl(fl);
        if (!n) {
            hinweis(T("Nachrichten"), T("Gerade ist kein Freund online. Nachrichten gehen, wenn beide Dave Boxen an sind – "
                    "im selben WLAN finden sie sich von selbst. Freunde im Internet verbindest du an der großen Dave Box "
                    "(Dave-Menü → Freunde)."), "OK");
            json_frei(d);
            return;
        }
        const char **e = calloc(n, sizeof *e), **re = calloc(n, sizeof *re);
        char (*puf)[200] = calloc(n, sizeof *puf), (*neben)[60] = calloc(n, sizeof *neben);
        JWert **z = calloc(n, sizeof *z);
        int i = 0;
        for (JWert *x = fl->kind; x && i < n; x = x->naechstes, i++) {
            int u = (int)json_zahl(x, "ungelesen", 0);
            snprintf(puf[i], sizeof puf[i], "%s %s", json_wahr(x, "online") ? "●" : "○", json_text(x, "box", "?"));
            if (u) snprintf(neben[i], sizeof neben[i], T("%d neu"), u);
            else snprintf(neben[i], sizeof neben[i], "%s", json_wahr(x, "online") ? T("online") : T("offline"));
            e[i] = puf[i]; re[i] = neben[i]; z[i] = x;
        }
        wahl = auswahl(T("Nachrichten"), NULL, e, re, n, wahl);
        if (wahl >= 0) {
            char ich[100], box[100];
            kopiere(ich, sizeof ich, json_text(z[wahl], "ich", ""));
            kopiere(box, sizeof box, json_text(z[wahl], "box", ""));
            free(e); free(re); free(puf); free(neben); free(z); json_frei(d);
            nachrichten_mit(ich, box);
            continue;
        }
        free(e); free(re); free(puf); free(neben); free(z);
        json_frei(d);
        return;
    }
}

/* --- KI-Assistent ------------------------------------------------------------------------- */
static void ki_fenster(void)
{
    char *t = netz_holen("/api/ki", NULL, NULL, 15);
    JWert *st = json_lesen(t);
    free(t);
    int da = json_wahr(st, "aktiv");                  /* „demo“ ist nur die Probe am PC */
    json_frei(st);
    if (!da) {
        hinweis(T("KI-Assistent"), T("Auf dieser Dave Box ist noch keine KI eingerichtet. Das geht an der großen Dave Box "
                "(Einstellungen → KI) – oder ein Freund teilt seine KI mit dir. Danach hilft sie dir hier mit Fragen "
                "zur Dave Box und zu deinen Spielen."), "OK");
        return;
    }
    char verlauf[6000] = "";
    for (;;) {
        char frage_t[300] = "";
        if (!eingabe(T("KI-Assistent"), T("Was möchtest du wissen?"), frage_t, 200, 1) || !frage_t[0]) return;
        char fj[700], json[1000];
        netz_json_text(fj, sizeof fj, frage_t);
        snprintf(json, sizeof json, "{\"chat\": %s, \"verlauf\": [], \"fenster\": \"miyoo\"}", fj);
        JWert *a = senden_mit_fehler("/api/ki", json, T("KI-Assistent"), 30);
        if (!a) return;
        JWert *f = aufgabe_abwarten(a, T("Die KI überlegt …"));
        if (f != a) json_frei(a);
        if (!f) return;
        JWert *erg = json_feld(f, "ergebnis");
        const char *antwort = erg && erg->typ == J_TEXT ? erg->text : json_text(erg, "antwort", json_text(erg, "text", "…"));
        char z[2600];
        snprintf(z, sizeof z, "%s: %s\n\nKI: %s\n\n", T("Du"), frage_t, antwort);
        if (strlen(verlauf) + strlen(z) + 1 < sizeof verlauf) memmove(verlauf + strlen(z), verlauf, strlen(verlauf) + 1), memcpy(verlauf, z, strlen(z));
        json_frei(f);
        text_lesen_fenster(T("KI-Assistent"), verlauf);
    }
}

/* --- LAN-Party, Sprechfunk, Zuschauen --------------------------------------------------- */
/* --- LAN-Party (wie lanFenster am PC): offene Spiele im Netz, mitspielen, holen, selbst eröffnen ---
   IPX über das WLAN: eine Box eröffnet (ipxnet startserver), die anderen verbinden sich. */
static void lan_starten(const char *pfad, const char *json)
{
    /* wie beim normalen Start: Musik vorher aus, sonst findet DOSBox den Tonchip belegt und hängt */
    im_spiel = 1;
    musik_aus();
    JWert *a = senden_mit_fehler(pfad, json, T("LAN-Party"), 30);
    if (!a) { musik_an(); im_spiel = 0; return; }
    json_frei(a);
    spiel_laeuft_abwarten();
    absturz_zeigen();
}

static void lan_mitspielen(const char *sid, const char *ip, int port, const char *box)
{
    char j[600], a[120], b[100], c[200];
    netz_json_text(a, sizeof a, sid); netz_json_text(b, sizeof b, ip); netz_json_text(c, sizeof c, box);
    snprintf(j, sizeof j, "{\"id\": %s, \"ip\": %s, \"port\": %d, \"box\": %s}", a, b, port, c);
    lan_starten("/api/lan/mitspielen", j);
}

/* Spiel fehlt (oder andere Fassung): beim Gastgeber holen, danach gleich mitspielen */
static void lan_holen(JWert *o, int ersetzen)
{
    JWert *h = json_feld(o, "holen");
    char j[700], ip[100], t[200], box[200];
    netz_json_text(ip, sizeof ip, json_text(o, "ip", ""));
    netz_json_text(t, sizeof t, json_text(h, "t", ""));
    netz_json_text(box, sizeof box, json_text(o, "box", ""));
    snprintf(j, sizeof j, "{\"ip\": %s, \"port\": %d, \"t\": %s, \"box\": %s, \"ersetzen\": %s}", ip,
             (int)json_zahl(h, "port", 0), t, box, ersetzen ? "true" : "false");
    JWert *a = senden_mit_fehler("/api/lan/holen", j, T("LAN-Party"), 30);
    if (!a) return;
    char titel[300];
    snprintf(titel, sizeof titel, T("„%s“ von %s holen"), json_text(o, "spiel", "?"), json_text(o, "box", "?"));
    JWert *r = aufgabe_abwarten(a, titel);
    json_frei(a);
    if (!r) return;
    if (!strcmp(json_text(r, "frage", ""), "vorhanden")) {
        json_frei(r);
        char f[500];
        snprintf(f, sizeof f, T("„%s“ ist schon in deiner Dave Box. Durch die Fassung von %s ersetzen? Spielstände, die nur "
                                "bei dir liegen, gehen dabei verloren."), json_text(o, "spiel", "?"), json_text(o, "box", "?"));
        const char *e[] = {T("Ersetzen"), T("Abbrechen")};
        if (auswahl(T("Gibt es schon"), f, e, NULL, 2, 1) == 0) lan_holen(o, 1);
        return;
    }
    char id[64];
    kopiere(id, sizeof id, json_text(r, "id", ""));
    json_frei(r);
    spiele_laden();
    if (id[0]) lan_mitspielen(id, json_text(o, "ip", ""), (int)json_zahl(o, "port", 21213), json_text(o, "box", ""));
}

static void lan_party_waehlen(JWert *o)
{
    const char *sid = json_text(o, "spiel_id", NULL), *spiel = json_text(o, "spiel", "?"), *box = json_text(o, "box", "?");
    const char *ip = json_text(o, "ip", "");
    int port = (int)json_zahl(o, "port", 21213), gleich = -1;
    JWert *g = json_feld(o, "gleich");
    if (g && json_wahr(o, "gleich")) gleich = 1;
    else if (g && g->typ == J_FALSCH) gleich = 0;
    int holen = json_feld(o, "holen") && json_feld(o, "holen")->typ == J_OBJEKT;
    char f[600];
    if (sid && gleich == 0) {
        snprintf(f, sizeof f, T("Dein „%s“ ist nicht dieselbe Fassung wie bei %s (andere Version oder anderer Patch). Im Netz finden "
                                "sich verschiedene Fassungen meist nicht oder laufen auseinander."), spiel, box);
        const char *e[3]; int was[3], n = 0;
        if (holen) { e[n] = T("⬇ Fassung vom Gastgeber holen"); was[n++] = 0; }
        e[n] = T("Trotzdem versuchen"); was[n++] = 1;
        e[n] = T("Abbrechen"); was[n++] = 2;
        int w = auswahl(T("Andere Fassung"), f, e, NULL, n, 0);
        if (w < 0 || was[w] == 2) return;
        if (was[w] == 0) lan_holen(o, 1); else lan_mitspielen(sid, ip, port, box);
    } else if (sid) lan_mitspielen(sid, ip, port, box);
    else if (holen) {
        snprintf(f, sizeof f, T("„%s“ fehlt dir – die Dave Box holt es von %s und startet es dann."), spiel, box);
        const char *e[] = {T("⬇ Holen & mitspielen"), T("Abbrechen")};
        if (auswahl(T("LAN-Party"), f, e, NULL, 2, 0) == 0) lan_holen(o, 0);
    } else hinweis(T("LAN-Party"), T("Dieses Spiel ist in deiner Dave Box nicht drin."), "OK");
}

static void lan_eroeffnen(void)
{
    char *t = netz_holen("/api/spiele", NULL, NULL, 15);
    JWert *d = json_lesen(t);
    free(t);
    JWert *liste = json_feld(d, "spiele") ? json_feld(d, "spiele") : d;
    const char *e[300], *ids[300];
    int n = 0;
    for (JWert *s = liste ? liste->kind : NULL; s && n < 300; s = s->naechstes) {
        const char *eng = json_text(s, "engine", "");
        if (!strcmp(eng, "scummvm") || !strcmp(eng, "devilutionx") || !strcmp(eng, "eduke32")) continue;
        if (!strcmp(json_text(s, "genre", ""), "Demoszene") || !json_text(s, "start", NULL)) continue;
        if (!strcmp(json_text(s, "status", ""), "installieren")) continue;
        e[n] = json_text(s, "name", "?"); ids[n++] = json_text(s, "id", "");
    }
    if (!n) { hinweis(T("LAN-Party"), T("Noch keine DOS-Spiele in der Dave Box."), "OK"); json_frei(d); return; }
    int w = auswahl(T("Selbst ein Spiel eröffnen"), T("Andere Dave Boxen im Netz sehen das Spiel und können mitspielen. Im Spiel "
                    "dann „Mehrspieler“ → „IPX“ bzw. „Netzwerk“ wählen."), e, NULL, n, 0);
    if (w >= 0) {
        char j[200], a[120];
        netz_json_text(a, sizeof a, ids[w]);
        snprintf(j, sizeof j, "{\"id\": %s}", a);
        json_frei(d);
        lan_starten("/api/lan/eroeffnen", j);
        return;
    }
    json_frei(d);
}

static void lan_fenster(void)
{
    int wahl = 0;
    for (;;) {
        char *t = netz_holen("/api/lan", NULL, NULL, 15);
        JWert *d = json_lesen(t);
        free(t);
        JWert *of = json_feld(d, "offen");
        const char *e[40], *r[40];
        char zeilen[40][300];
        JWert *party[40];
        int n = 0;
        for (JWert *x = of ? of->kind : NULL; x && n < 36; x = x->naechstes, n++) {
            party[n] = x;
            const char *knopf = json_text(x, "spiel_id", NULL) ? (json_feld(x, "gleich") && json_feld(x, "gleich")->typ == J_FALSCH
                                ? T("⚠ Andere Fassung") : T("▶ Mitspielen"))
                                : json_feld(x, "holen") ? T("⬇ Holen") : T("Spiel fehlt");
            snprintf(zeilen[n], sizeof zeilen[n], "%s  ·  %s", json_text(x, "spiel", "?"), json_text(x, "box", ""));
            e[n] = zeilen[n]; r[n] = knopf;
        }
        int offen_n = n;
        e[n] = T("Selbst ein Spiel eröffnen …"); r[n++] = NULL;
        e[n] = T("Nochmal suchen"); r[n++] = NULL;
        int w = auswahl(T("LAN-Party"), offen_n ? T("Offene Spiele im Netz – A: mitspielen. Im Spiel „Mehrspieler → IPX/Netzwerk“ wählen.")
                        : T("Gerade hat niemand im Netz ein Spiel eröffnet. Alle Dave Boxen im selben WLAN finden sich von selbst."),
                        e, r, n, wahl < n ? wahl : 0);
        if (w < 0) { json_frei(d); return; }
        wahl = w;
        if (w < offen_n) { lan_party_waehlen(party[w]); json_frei(d); return; }
        json_frei(d);
        if (w == offen_n) { lan_eroeffnen(); return; }
    }
}

static void sprechfunk_fenster(void)
{
    hinweis(T("Sprechfunk"), T("Der Miyoo Mini Plus hat kein Mikrofon – Sprechfunk geht deshalb nur an der großen Dave Box, "
                               "am Pi oder am PC mit Headset."), "OK");
}

static void zuschauen_fenster(void)
{
    hinweis(T("Freunde schauen zu"), T("Zuschauen geht an der großen Dave Box und in der Windows-App: Dort siehst du, was deine "
                                       "Freunde gerade spielen. Der Miyoo kann sein Bild dafür noch nicht übertragen."), "OK");
}
