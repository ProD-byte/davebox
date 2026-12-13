/* Dave OS – Wiedergabe der „DOS-Musik“ (wird in main.c nach den Musik-Funktionen eingebunden).
   Wie am PC (web/jukebox.js): ein Album, Titel nacheinander; Pause, Springen, Spulen. Läuft weiter,
   wenn das Fenster zu ist (Lauftext unten). Startet ein Spiel, hört die Musik auf (musik_aus).
   Spielt davemusik -j <laut> <url> [ab]: es meldet Zeit/Länge in /tmp/davemusik_status und das
   Spektrum (32 Bänder) in /tmp/davemusik_vis; SIGUSR1 = Pause an/aus. */

static char jb_unter[200], jb_bild[300], jb_quelle[16], jb_id[200];
static int jb_pausiert;
static long jb_pos, jb_dauer;                 /* ms, aus dem Status */
static Uint32 jb_fehler_bis;                  /* Titel ging nicht: kurz warten, dann der nächste */

static int jb_laeuft(void) { return jb_pid > 0 && musik_pid == jb_pid; }

/* Album übernehmen (spuren: JSON-Liste mit name/url) */
static void jb_album_setzen(const char *name, const char *unter, const char *bild, const char *quelle, const char *id,
                            JWert *spuren)
{
    pthread_mutex_lock(&lauf_sperre);
    for (int j = 0; j < jb_anzahl; j++) { free(jb_url[j]); free(jb_name[j]); }
    jb_anzahl = 0;
    for (JWert *x = spuren ? spuren->kind : NULL; x && jb_anzahl < JB_MAX; x = x->naechstes) {
        const char *u = json_text(x, "url", "");
        char *voll = malloc(strlen(u) + 40);
        if (u[0] == '/') sprintf(voll, "http://127.0.0.1:8642%s", u);
        else strcpy(voll, u);
        jb_url[jb_anzahl] = voll;
        jb_name[jb_anzahl] = strdup(json_text(x, "name", "?"));
        jb_anzahl++;
    }
    kopiere(jb_album, sizeof jb_album, name);
    pthread_mutex_unlock(&lauf_sperre);
    kopiere(jb_unter, sizeof jb_unter, unter);
    kopiere(jb_bild, sizeof jb_bild, bild);
    kopiere(jb_quelle, sizeof jb_quelle, quelle);
    kopiere(jb_id, sizeof jb_id, id);
}

static int jb_lautstaerke(void)
{
    char *t = netz_holen("/api/einstellungen", NULL, NULL, 5);
    JWert *e = json_lesen(t);
    free(t);
    double regler = json_zahl(e, "musik_lautstaerke", 50);
    json_frei(e);
    int laut = (int)(128 * 0.8 * regler / 80);          /* wie am PC: 0,8 × Musikregler */
    return laut < 0 ? 0 : laut > 128 ? 128 : laut;
}

/* Titel nr ab Sekunde ab spielen */
static void jb_starten(int nr, double ab)
{
    if (nr < 0 || nr >= jb_anzahl) return;
    musik_aus();                                       /* Radio oder vorheriger Titel */
    jb_nr = nr;
    jb_pausiert = 0;
    jb_pos = (long)(ab * 1000);
    jb_dauer = 0;
    jb_fehler_bis = 0;
    char l[8], a[24];
    snprintf(l, sizeof l, "%d", jb_lautstaerke());
    snprintf(a, sizeof a, "%.1f", ab);
    FILE *f = fopen("/tmp/davemusik_jetzt", "w");      /* für den Lauftext */
    if (f) { fprintf(f, "%s\n", jb_url[nr]); fclose(f); }
    unlink("/tmp/davemusik_status");
    pid_t p = fork();
    if (p == 0) {
        setenv("LD_LIBRARY_PATH", "/mnt/SDCARD/miyoo/lib:/customer/lib:/config/lib:/lib", 1);
        if (access("/mnt/SDCARD/miyoo/lib/libpadsp.so", F_OK) == 0)
            setenv("LD_PRELOAD", "/mnt/SDCARD/miyoo/lib/libpadsp.so", 1);
        freopen("/tmp/davemusik.log", "w", stderr);
        execl("/mnt/SDCARD/DaveOS/musik/davemusik", "davemusik", "-j", l, jb_url[nr], a, (char *)NULL);
        _exit(3);
    }
    musik_pid = jb_pid = p > 0 ? p : 0;
}

/* ⏹ Stopp: Musik aus, Hintergrundradio wieder an */
static void jb_stopp(void)
{
    if (jb_laeuft()) musik_aus();
    jb_pid = 0;
    jb_fehler_bis = 0;
    jb_nr = -1;
    jb_pausiert = 0;
    unlink("/tmp/davemusik_jetzt");
    musik_an();
}

static void jb_pause_umschalten(void)
{
    if (!jb_laeuft()) return;
    kill(jb_pid, SIGUSR1);
    jb_pausiert = !jb_pausiert;
}

/* Spulen um sek Sekunden (davemusik springt per HTTP-Range) */
static void jb_spulen(double sek)
{
    if (jb_nr < 0) return;
    double ab = jb_pos / 1000.0 + sek;
    if (ab < 0) ab = 0;
    if (jb_dauer > 0 && ab * 1000 > jb_dauer - 1000) ab = jb_dauer / 1000.0 - 1;
    int pause = jb_pausiert;
    jb_starten(jb_nr, ab);
    if (pause) { usleep(300000); jb_pause_umschalten(); }
}

static void jb_status_lesen(void)
{
    FILE *f = fopen("/tmp/davemusik_status", "r");
    if (!f) return;
    long p, d;
    int z;
    if (fscanf(f, "%ld %ld %d", &p, &d, &z) == 3) { jb_pos = p; if (d > 0) jb_dauer = d; }
    fclose(f);
}

/* Regelmäßig aufrufen (Hauptschleife, Dialoge): Titelende -> nächster Titel */
static void jb_tick(void)
{
    if (jb_fehler_bis) {                               /* Titel ging nicht: nach kurzer Pause der nächste */
        if (SDL_GetTicks() < jb_fehler_bis) return;
        jb_fehler_bis = 0;
        if (jb_nr >= 0 && jb_nr + 1 < jb_anzahl) jb_starten(jb_nr + 1, 0); else jb_stopp();
        return;
    }
    if (jb_pid <= 0) return;
    if (musik_pid != jb_pid) { jb_pid = 0; jb_nr = -1; return; }   /* z. B. ein Spiel hat die Musik beendet */
    jb_status_lesen();
    int st;
    if (waitpid(jb_pid, &st, WNOHANG) != jb_pid) return;
    musik_pid = 0;
    jb_pid = 0;
    int ok = WIFEXITED(st) && WEXITSTATUS(st) == 0;
    if (!ok) { jb_fehler_bis = SDL_GetTicks() + 1500; return; }
    if (jb_nr + 1 < jb_anzahl) jb_starten(jb_nr + 1, 0);
    else jb_stopp();                                   /* Album zu Ende: wie am PC aufhören */
}
