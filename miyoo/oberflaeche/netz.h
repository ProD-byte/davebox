/* Verbindung zum Dave-Box-Server auf demselben Gerät (Teil der Dave Box, GPL-3.0) */
#ifndef DAVE_NETZ_H
#define DAVE_NETZ_H
#include <stddef.h>

void netz_port(int port);
/* Holt einen Pfad (z. B. "/api/spiele"). Rückgabe: Inhalt (mit 0 am Ende, freigeben mit free),
   NULL bei Fehler. *laenge bekommt die Länge, *status den HTTP-Status (beides darf NULL sein). */
char *netz_holen(const char *pfad, size_t *laenge, int *status, int wartezeit_s);
/* Schickt JSON per POST. */
char *netz_senden(const char *pfad, const char *json, int *status, int wartezeit_s);
/* Setzt einen Text als JSON-Text (mit Anführungszeichen, maskiert) in ziel ein. */
void netz_json_text(char *ziel, size_t groesse, const char *text);

#endif
