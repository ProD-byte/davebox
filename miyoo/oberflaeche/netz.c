/* Verbindung zum Dave-Box-Server auf demselben Gerät (Teil der Dave Box, GPL-3.0) */
#include "netz.h"
#include <arpa/inet.h>
#include <netinet/in.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <unistd.h>

static int server_port = 8642;

void netz_port(int port) { server_port = port; }

static char *anfrage(const char *methode, const char *pfad, const char *inhalt,
                     size_t *laenge, int *status, int wartezeit_s)
{
    if (status) *status = 0;
    int s = socket(AF_INET, SOCK_STREAM, 0);
    if (s < 0) return NULL;
    struct timeval tv = {wartezeit_s > 0 ? wartezeit_s : 5, 0};
    setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof tv);
    setsockopt(s, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof tv);
    struct sockaddr_in a = {0};
    a.sin_family = AF_INET;
    a.sin_port = htons(server_port);
    a.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    if (connect(s, (struct sockaddr *)&a, sizeof a) < 0) { close(s); return NULL; }

    size_t n_inhalt = inhalt ? strlen(inhalt) : 0;
    char kopf[1024];
    int k = snprintf(kopf, sizeof kopf,
                     "%s %s HTTP/1.0\r\nHost: 127.0.0.1\r\nUser-Agent: DaveOS\r\n"
                     "Content-Type: application/json\r\nContent-Length: %zu\r\n\r\n",
                     methode, pfad, n_inhalt);
    if (send(s, kopf, k, 0) != k || (n_inhalt && send(s, inhalt, n_inhalt, 0) != (ssize_t)n_inhalt)) {
        close(s);
        return NULL;
    }

    size_t platz = 65536, n = 0;
    char *puf = malloc(platz + 1);
    for (;;) {
        if (n == platz) {
            platz *= 2;
            char *neu = realloc(puf, platz + 1);
            if (!neu) { free(puf); close(s); return NULL; }
            puf = neu;
        }
        ssize_t r = recv(s, puf + n, platz - n, 0);
        if (r <= 0) break;
        n += r;
    }
    close(s);
    puf[n] = 0;

    char *koerper = strstr(puf, "\r\n\r\n");
    if (!koerper) { free(puf); return NULL; }
    if (status) sscanf(puf, "HTTP/%*s %d", status);
    koerper += 4;
    size_t lk = n - (koerper - puf);
    memmove(puf, koerper, lk);
    puf[lk] = 0;
    if (laenge) *laenge = lk;
    return puf;
}

char *netz_holen(const char *pfad, size_t *laenge, int *status, int wartezeit_s)
{
    return anfrage("GET", pfad, NULL, laenge, status, wartezeit_s);
}

char *netz_senden(const char *pfad, const char *json, int *status, int wartezeit_s)
{
    return anfrage("POST", pfad, json ? json : "{}", NULL, status, wartezeit_s);
}

void netz_json_text(char *ziel, size_t groesse, const char *text)
{
    size_t i = 0;
    if (groesse < 3) return;
    ziel[i++] = '"';
    for (const unsigned char *s = (const unsigned char *)text; *s && i + 7 < groesse; s++) {
        if (*s == '"' || *s == '\\') { ziel[i++] = '\\'; ziel[i++] = *s; }
        else if (*s < 0x20) i += snprintf(ziel + i, groesse - i, "\\u%04x", *s);
        else ziel[i++] = *s;
    }
    ziel[i++] = '"';
    ziel[i] = 0;
}
