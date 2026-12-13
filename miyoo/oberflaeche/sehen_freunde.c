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
static void lan_fenster(void)
{
    char *t = netz_holen("/api/lan", NULL, NULL, 15);
    JWert *d = json_lesen(t);
    free(t);
    JWert *of = json_feld(d, "offen");
    int n = json_anzahl(of);
    char text_t[1600];
    int k = snprintf(text_t, sizeof text_t, "%s", n ? T("Gerade offene LAN-Partys:\n") : T("Gerade hat niemand eine LAN-Party eröffnet.\n"));
    for (JWert *x = of ? of->kind : NULL; x && k < (int)sizeof text_t - 200; x = x->naechstes)
        k += snprintf(text_t + k, sizeof text_t - k, "• %s – %s\n", json_text(x, "name", json_text(x, "spiel", "?")),
                      json_text(x, "box", ""));
    snprintf(text_t + k, sizeof text_t - k, "%s",
             T("\nMitspielen kann der Miyoo noch nicht: Sein DOSBox hat noch kein Netzwerk (IPX). Das kommt in einem "
               "der nächsten Schritte. Bis dahin: an der großen Dave Box oder am PC mitspielen."));
    json_frei(d);
    hinweis(T("LAN-Party"), text_t, "OK");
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
