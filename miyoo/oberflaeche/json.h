/* Kleiner JSON-Leser für Dave OS (Teil der Dave Box, GPL-3.0) */
#ifndef DAVE_JSON_H
#define DAVE_JSON_H

typedef enum { J_NULL, J_FALSCH, J_WAHR, J_ZAHL, J_TEXT, J_LISTE, J_OBJEKT } JTyp;

typedef struct JWert {
    JTyp typ;
    char *schluessel;        /* Name, wenn Teil eines Objekts */
    char *text;              /* bei J_TEXT */
    double zahl;             /* bei J_ZAHL */
    struct JWert *kind;      /* erstes Element bei Liste/Objekt */
    struct JWert *naechstes; /* Geschwister */
} JWert;

JWert *json_lesen(const char *text);           /* NULL bei Fehler */
void json_frei(JWert *w);
JWert *json_feld(const JWert *obj, const char *name);
const char *json_text(const JWert *obj, const char *name, const char *ersatz);
double json_zahl(const JWert *obj, const char *name, double ersatz);
int json_wahr(const JWert *obj, const char *name);
int json_anzahl(const JWert *liste);

#endif
