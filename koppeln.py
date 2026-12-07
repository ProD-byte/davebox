"""Dave Box (Pi) – einen PC zum Fernsteuern zulassen.

Die Windows-App der Dave Box kann eine Dave Box im selben Netz fernsteuern. Dafuer braucht sie einen
SSH-Schluessel, der auf dem Pi eingetragen ist. Statt eines Passworts gilt: Am Pi-Bildschirm erscheint
„Diesen PC zulassen? Code 1234“ – erst wenn dort jemand „Zulassen“ drueckt, kommt der Schluessel in
~/.ssh/authorized_keys.

Sicherheit:
- Dieser kleine Dienst (Port 8650 im Heimnetz) kann nur eine Anfrage stellen und den Stand abfragen.
  Er gibt nichts preis und aendert nichts ohne Bestaetigung am Bildschirm. Immer nur eine Anfrage zur
  Zeit, sie verfaellt nach 2 Minuten; Absagen bremsen weitere Anfragen.
- Der eingetragene Schluessel darf nur Tunnel zu 127.0.0.1:8642 (Oberflaeche) und 127.0.0.1:6080
  (Live-Bild) aufbauen: keine Shell, keine Befehle, keine anderen Ziele.
- Kommandozeile (art "konsole"): ein ZWEITER, eigener Schluessel der App, den man am Bildschirm
  gesondert zulassen muss (mit Warnung). Er darf sich als dave anmelden, mehr nicht (kein Root-Login,
  keine Passwoerter). Getrennte Schluessel, weil sshd fuer einen Schluessel nur die erste Zeile nimmt.
- Server, Live-Bild und VNC bleiben weiter nur auf 127.0.0.1 erreichbar.
"""
import json
import re
import secrets
import socket
import threading
import time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path

PORT = 8650
GUELTIG = 120                       # Sekunden, die eine Anfrage am Bildschirm steht
ZIELE = ("127.0.0.1:8642", "127.0.0.1:6080")
MARKE = "davebox-fern"              # Kommentar am Schluessel: so erkennt die Box ihre Eintraege wieder
MARKE_KONSOLE = "davebox-konsole"
ARTEN = ("fern", "konsole")
_SCHLUESSEL = re.compile(r"^ssh-ed25519 [A-Za-z0-9+/=]{60,100}$")


def _name_sauber(text):
    return re.sub(r"[^\w .\-äöüÄÖÜß()]", "", str(text or ""))[:40].strip() or "PC"


class Kopplung:
    def __init__(self, ssh_ordner=None):
        self.ordner = Path(ssh_ordner or Path.home() / ".ssh")
        self.sperre = threading.Lock()
        self.anfrage = None               # {id, name, code, schluessel, seit}
        self.ergebnisse = {}              # id -> "zugelassen" | "abgelehnt" | "abgelaufen"
        self.gesperrt_bis = 0

    # ------------------------------------------------------------ fuer die Oberflaeche am Pi
    def status(self):
        """Was am Pi-Bildschirm stehen soll (oder None)."""
        with self.sperre:
            a = self._aktuell()
            return {"id": a["id"], "name": a["name"], "code": a["code"], "art": a["art"],
                    "rest": max(0, int(a["seit"] + GUELTIG - time.time()))} if a else None

    def antworten(self, aid, zulassen):
        with self.sperre:
            a = self._aktuell()
            if not a or a["id"] != aid:
                raise RuntimeError("Diese Anfrage gibt es nicht mehr.")
            self.anfrage = None
            if zulassen:
                self._eintragen(a)
                self.ergebnisse[aid] = "zugelassen"
            else:
                self.ergebnisse[aid] = "abgelehnt"
                self.gesperrt_bis = time.time() + 30
            return {"ok": True}

    def geraete(self):
        """Zugelassene PCs (Name aus dem Kommentar)."""
        aus = []
        for z in self._zeilen():
            m = re.search(r"(" + MARKE + "|" + MARKE_KONSOLE + r"):(.+)$", z)
            if m:
                aus.append({"name": m.group(2).strip(), "konsole": m.group(1) == MARKE_KONSOLE})
        return aus

    def entfernen(self, name):
        zeilen = [z for z in self._zeilen()
                  if not re.search(r"(" + MARKE + "|" + MARKE_KONSOLE + "):" + re.escape(name) + r"\s*$", z)]
        self._schreiben(zeilen)

    # ------------------------------------------------------------ fuer die App im Netz
    def anfragen(self, name, schluessel, art="fern"):
        schluessel = " ".join(str(schluessel or "").split()[:2])
        if not _SCHLUESSEL.match(schluessel):
            raise ValueError("Ungueltiger Schluessel.")
        art = art if art in ARTEN else "fern"
        with self.sperre:
            if time.time() < self.gesperrt_bis:
                raise PermissionError("Gerade abgelehnt – bitte gleich noch einmal versuchen.")
            marke = MARKE_KONSOLE if art == "konsole" else MARKE
            if any(schluessel in z and marke + ":" in z for z in self._zeilen()):
                aid = secrets.token_hex(8)
                self.ergebnisse[aid] = "zugelassen"          # schon gekoppelt
                return {"id": aid, "code": None, "schon": True}
            if self._aktuell():
                raise PermissionError("Am Bildschirm wartet schon eine Anfrage.")
            a = {"id": secrets.token_hex(8), "name": _name_sauber(name), "code": f"{secrets.randbelow(10000):04d}",
                 "schluessel": schluessel, "art": art, "seit": time.time()}
            self.anfrage = a
            return {"id": a["id"], "code": a["code"]}

    def ergebnis(self, aid):
        with self.sperre:
            a = self._aktuell()
            if a and a["id"] == aid:
                return "wartet"
            return self.ergebnisse.get(aid, "abgelaufen")

    # ------------------------------------------------------------ intern
    def _aktuell(self):
        a = self.anfrage
        if a and time.time() > a["seit"] + GUELTIG:
            self.ergebnisse[a["id"]] = "abgelaufen"
            self.anfrage = a = None
        return a

    def _zeilen(self):
        try:
            return (self.ordner / "authorized_keys").read_text(encoding="utf-8").splitlines()
        except OSError:
            return []

    def _schreiben(self, zeilen):
        self.ordner.mkdir(mode=0o700, parents=True, exist_ok=True)
        p = self.ordner / "authorized_keys"
        neu = p.with_suffix(".neu")
        neu.write_text("\n".join(zeilen) + "\n", encoding="utf-8")
        try:
            neu.chmod(0o600)
        except OSError:
            pass
        neu.replace(p)

    def _eintragen(self, a):
        if a["art"] == "konsole":
            zeile = f"{a['schluessel']} {MARKE_KONSOLE}:{a['name']}"          # Anmeldung als dave
        else:
            rechte = "restrict,port-forwarding," + ",".join(f'permitopen="{z}"' for z in ZIELE) + ',command="/bin/false"'
            zeile = f"{rechte} {a['schluessel']} {MARKE}:{a['name']}"
        self._schreiben([z for z in self._zeilen() if a["schluessel"] not in z] + [zeile])


def _boxname():
    return socket.gethostname()


def dienst_starten(kopplung, info=None):
    """Startet den Kopplungsdienst im Heimnetz (Port 8650) in einem eigenen Faden."""
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def _antwort(self, daten, code=200):
            roh = json.dumps(daten, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(roh)))
            self.end_headers()
            self.wfile.write(roh)

        def do_GET(self):
            if self.path == "/davebox":                  # Erkennung bei der Suche im Netz
                return self._antwort({"davebox": True, "name": (info or {}).get("name") or _boxname(),
                                      "host": _boxname()})
            m = re.fullmatch(r"/koppeln/([0-9a-f]{16})", self.path)
            if m:
                return self._antwort({"stand": kopplung.ergebnis(m.group(1))})
            self._antwort({"fehler": "?"}, 404)

        def do_POST(self):
            if self.path != "/koppeln":
                return self._antwort({"fehler": "?"}, 404)
            try:
                laenge = min(int(self.headers.get("Content-Length") or 0), 4096)
                d = json.loads(self.rfile.read(laenge) or b"{}")
                return self._antwort(kopplung.anfragen(d.get("name"), d.get("schluessel"), d.get("art") or "fern"))
            except PermissionError as e:
                return self._antwort({"fehler": str(e)}, 429)
            except Exception as e:
                return self._antwort({"fehler": str(e)}, 400)

    def laufen():
        try:
            ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
        except OSError as e:
            print("Kopplungsdienst nicht gestartet:", e, flush=True)
    threading.Thread(target=laufen, daemon=True, name="koppeln").start()
