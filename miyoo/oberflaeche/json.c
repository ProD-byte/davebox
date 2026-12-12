/* Kleiner JSON-Leser für Dave OS (Teil der Dave Box, GPL-3.0) */
#include "json.h"
#include <stdlib.h>
#include <string.h>

typedef struct { const char *p; } Leser;

static void leer(Leser *l)
{
    while (*l->p == ' ' || *l->p == '\n' || *l->p == '\r' || *l->p == '\t') l->p++;
}

static JWert *neu(JTyp t)
{
    JWert *w = calloc(1, sizeof *w);
    if (w) w->typ = t;
    return w;
}

static int hex4(const char *s, unsigned *wert)
{
    unsigned v = 0;
    for (int i = 0; i < 4; i++) {
        char c = s[i];
        v <<= 4;
        if (c >= '0' && c <= '9') v |= c - '0';
        else if (c >= 'a' && c <= 'f') v |= c - 'a' + 10;
        else if (c >= 'A' && c <= 'F') v |= c - 'A' + 10;
        else return 0;
    }
    *wert = v;
    return 1;
}

static int utf8(char *z, unsigned cp)
{
    if (cp < 0x80) { z[0] = cp; return 1; }
    if (cp < 0x800) { z[0] = 0xC0 | (cp >> 6); z[1] = 0x80 | (cp & 63); return 2; }
    if (cp < 0x10000) {
        z[0] = 0xE0 | (cp >> 12); z[1] = 0x80 | ((cp >> 6) & 63); z[2] = 0x80 | (cp & 63);
        return 3;
    }
    z[0] = 0xF0 | (cp >> 18); z[1] = 0x80 | ((cp >> 12) & 63);
    z[2] = 0x80 | ((cp >> 6) & 63); z[3] = 0x80 | (cp & 63);
    return 4;
}

static char *text_lesen(Leser *l)
{
    if (*l->p != '"') return NULL;
    l->p++;
    const char *start = l->p;
    size_t laenge = 0;
    while (*l->p && *l->p != '"') {          /* Obergrenze für den Puffer */
        if (*l->p == '\\' && l->p[1]) l->p++;
        l->p++;
        laenge++;
    }
    if (*l->p != '"') return NULL;
    char *aus = malloc(laenge * 4 + 1), *z = aus;
    if (!aus) return NULL;
    for (const char *s = start; s < l->p; s++) {
        if (*s != '\\') { *z++ = *s; continue; }
        s++;
        switch (*s) {
        case 'n': *z++ = '\n'; break;
        case 't': *z++ = '\t'; break;
        case 'r': *z++ = '\r'; break;
        case 'b': *z++ = '\b'; break;
        case 'f': *z++ = '\f'; break;
        case 'u': {
            unsigned cp;
            if (s + 4 < l->p + 1 && hex4(s + 1, &cp)) {
                s += 4;
                if (cp >= 0xD800 && cp < 0xDC00 && s[1] == '\\' && s[2] == 'u') {
                    unsigned lo;
                    if (hex4(s + 3, &lo) && lo >= 0xDC00 && lo < 0xE000) {
                        cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                        s += 6;
                    }
                }
                z += utf8(z, cp);
            }
            break;
        }
        default: *z++ = *s;
        }
    }
    *z = 0;
    l->p++;
    return aus;
}

static JWert *wert_lesen(Leser *l, int tiefe);

static JWert *sammlung_lesen(Leser *l, int objekt, int tiefe)
{
    JWert *w = neu(objekt ? J_OBJEKT : J_LISTE), *letztes = NULL;
    char zu = objekt ? '}' : ']';
    l->p++;
    leer(l);
    if (*l->p == zu) { l->p++; return w; }
    for (;;) {
        char *name = NULL;
        if (objekt) {
            leer(l);
            name = text_lesen(l);
            leer(l);
            if (!name || *l->p != ':') { free(name); json_frei(w); return NULL; }
            l->p++;
        }
        JWert *k = wert_lesen(l, tiefe + 1);
        if (!k) { free(name); json_frei(w); return NULL; }
        k->schluessel = name;
        if (letztes) letztes->naechstes = k; else w->kind = k;
        letztes = k;
        leer(l);
        if (*l->p == ',') { l->p++; continue; }
        if (*l->p == zu) { l->p++; return w; }
        json_frei(w);
        return NULL;
    }
}

static JWert *wert_lesen(Leser *l, int tiefe)
{
    if (tiefe > 64) return NULL;
    leer(l);
    char c = *l->p;
    if (c == '{') return sammlung_lesen(l, 1, tiefe);
    if (c == '[') return sammlung_lesen(l, 0, tiefe);
    if (c == '"') {
        char *t = text_lesen(l);
        if (!t) return NULL;
        JWert *w = neu(J_TEXT);
        w->text = t;
        return w;
    }
    if (!strncmp(l->p, "true", 4)) { l->p += 4; return neu(J_WAHR); }
    if (!strncmp(l->p, "false", 5)) { l->p += 5; return neu(J_FALSCH); }
    if (!strncmp(l->p, "null", 4)) { l->p += 4; return neu(J_NULL); }
    if (c == '-' || (c >= '0' && c <= '9')) {
        char *ende;
        double d = strtod(l->p, &ende);
        if (ende == l->p) return NULL;
        l->p = ende;
        JWert *w = neu(J_ZAHL);
        w->zahl = d;
        return w;
    }
    return NULL;
}

JWert *json_lesen(const char *text)
{
    if (!text) return NULL;
    Leser l = {text};
    return wert_lesen(&l, 0);
}

void json_frei(JWert *w)
{
    while (w) {
        JWert *n = w->naechstes;
        json_frei(w->kind);
        free(w->schluessel);
        free(w->text);
        free(w);
        w = n;
    }
}

JWert *json_feld(const JWert *obj, const char *name)
{
    if (!obj || obj->typ != J_OBJEKT) return NULL;
    for (JWert *k = obj->kind; k; k = k->naechstes)
        if (k->schluessel && !strcmp(k->schluessel, name)) return k;
    return NULL;
}

const char *json_text(const JWert *obj, const char *name, const char *ersatz)
{
    JWert *w = json_feld(obj, name);
    return w && w->typ == J_TEXT ? w->text : ersatz;
}

double json_zahl(const JWert *obj, const char *name, double ersatz)
{
    JWert *w = json_feld(obj, name);
    return w && w->typ == J_ZAHL ? w->zahl : ersatz;
}

int json_wahr(const JWert *obj, const char *name)
{
    JWert *w = json_feld(obj, name);
    return w && (w->typ == J_WAHR || (w->typ == J_ZAHL && w->zahl != 0));
}

int json_anzahl(const JWert *liste)
{
    int n = 0;
    if (liste) for (JWert *k = liste->kind; k; k = k->naechstes) n++;
    return n;
}
