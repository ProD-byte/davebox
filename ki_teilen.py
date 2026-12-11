"""Dave Box – KI mit Freunden teilen.

Wer bei einer KI angemeldet ist, kann einzelne Freunde freischalten. Deren Dave Box schickt ihre KI-Frage
(Systemtext, Frage, Antwortformat, evtl. ein Bildschirmfoto) per HTTP an PORT dieser Box; diese fragt mit
ihrem eigenen Zugang und schickt nur die Antwort zurueck. Der API-Schluessel bzw. die Anmeldung verlaesst die
Box also nie.

Schutz:
- nur Anfragen aus privaten Netzen / den Freunde-Netzen,
- nur mit dem geheimen Schluessel, den diese Box dem Freund beim Freigeben direkt geschickt hat (die Kennung
  „ich“ allein reicht nicht – die sieht jeder im Netz),
- nur von Boxen, die freigeschaltet sind UND gerade online gemeldet sind,
- Tageslimit je Freund (die Fragen kosten Guthaben beim Anbieter des Besitzers),
- hoechstens eine Frage je Freund gleichzeitig, Groesse begrenzt.
"""
import base64
import hmac
import ipaddress
import json
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = 21218
GROESSE = 6 * 1024 * 1024        # hoechstens so viele Bytes je Anfrage (Bildschirmfotos sind klein)


class Teilen:
    def __init__(self, lan, freigaben, ausfuehren, erlaubt_ip, zaehler_datei, port=PORT, bind="0.0.0.0"):
        """freigaben(): {ich: {"box": name, "limit": n}} aus den Einstellungen;
        ausfuehren(system, text, schema, bilder, effort, netz) -> dict (die eigene KI);
        erlaubt_ip(ip) -> True fuer Freunde-Netz-Adressen."""
        self.lan, self.freigaben, self.ausfuehren = lan, freigaben, ausfuehren
        self.erlaubt_ip, self.datei, self.port, self.bind = erlaubt_ip, zaehler_datei, port, bind
        self.server = None
        self.sperre = threading.Lock()
        self.laeuft_fuer = set()
        self.letzte = {}                 # ich -> Zeit der letzten Frage (fuer die Anzeige)
        self._start = threading.Lock()   # abgleichen() kommt aus zwei Threads

    # ------------------------------------------------------------ Zaehler (je Tag)
    def _zaehler(self):
        heute = time.strftime("%Y-%m-%d")
        try:
            z = json.loads(self.datei.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            z = {}
        if z.get("datum") != heute:
            z = {"datum": heute, "fragen": {}}
        return z

    def heute(self):
        with self.sperre:
            return self._zaehler()["fragen"]

    def _zaehlen(self, ich):
        with self.sperre:
            z = self._zaehler()
            z["fragen"][ich] = z["fragen"].get(ich, 0) + 1
            tmp = self.datei.with_suffix(".tmp")          # erst ganz schreiben, dann tauschen
            tmp.write_text(json.dumps(z), encoding="utf-8")
            tmp.replace(self.datei)

    # ------------------------------------------------------------ Dienst an/aus
    def abgleichen(self, aktiv):
        """Laeuft genau dann, wenn diese Box eine KI hat und mindestens ein Freund freigeschaltet ist."""
        with self._start:
            self._abgleichen(aktiv)

    def _abgleichen(self, aktiv):
        soll = bool(aktiv and self.freigaben())
        if soll and not self.server:
            teilen = self

            class Handler(BaseHTTPRequestHandler):
                def log_message(self, *a):
                    pass

                def _antwort(self, code, daten):
                    roh = json.dumps(daten, ensure_ascii=False).encode("utf-8")
                    self.send_response(code)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_header("Content-Length", str(len(roh)))
                    self.end_headers()
                    self.wfile.write(roh)

                def do_POST(self):
                    try:
                        code, daten = teilen._bearbeiten(self)
                    except Exception as e:
                        code, daten = 500, {"fehler": str(e)[:300] or "Fehler"}
                    self._antwort(code, daten)

            try:
                self.server = ThreadingHTTPServer((self.bind, self.port), Handler)
            except OSError:
                self.server = None
                return
            self.server.daemon_threads = True
            threading.Thread(target=self.server.serve_forever, daemon=True).start()
        elif not soll and self.server:
            s, self.server = self.server, None
            threading.Thread(target=s.shutdown, daemon=True).start()

    def _bearbeiten(self, h):
        ip = h.client_address[0]
        try:
            privat = ipaddress.ip_address(ip).is_private
        except ValueError:
            privat = False
        if h.path != "/ki" or not (privat or self.erlaubt_ip(ip)):
            return 403, {"fehler": "Nicht erlaubt."}
        laenge = int(h.headers.get("Content-Length") or 0)
        if not 0 < laenge <= GROESSE:
            return 413, {"fehler": "Die Frage ist zu groß."}
        d = json.loads(h.rfile.read(laenge).decode("utf-8"))
        ich = str(d.get("ich") or "")
        frei = self.freigaben().get(ich)
        # online muss die Box sein; die Adresse darf abweichen (Boxen mit WLAN + Freunde-Netz melden sich
        # ueber die eine Netzkarte und fragen ueber die andere)
        box = next((b for b in self.lan.online() if b["ich"] == ich), None)
        geheim = str((frei or {}).get("token") or "")
        if not frei or not box or not geheim or not hmac.compare_digest(geheim, str(d.get("token") or "")):
            return 403, {"fehler": "Diese Dave Box darf die KI hier nicht benutzen."}
        limit = int(frei.get("limit") or 20)
        if self.heute().get(ich, 0) >= limit:
            return 429, {"fehler": f"Für heute sind die {limit} KI-Fragen aufgebraucht, die dir freigegeben wurden. Morgen geht es weiter."}
        with self.sperre:
            if ich in self.laeuft_fuer:
                return 429, {"fehler": "Es läuft schon eine Frage – bitte kurz warten."}
            self.laeuft_fuer.add(ich)
        try:
            bilder = [(m, base64.b64decode(b)) for m, b in (d.get("bilder") or [])[:4]]
            effort = d.get("effort") if d.get("effort") in ("low", "medium", "high") else None
            ergebnis = self.ausfuehren(str(d.get("system") or ""), str(d.get("text") or ""), d.get("schema") or {},
                                       bilder or None, effort, bool(d.get("netz")))
            self._zaehlen(ich)
            self.letzte[ich] = time.time()
            return 200, {"ergebnis": ergebnis}
        finally:
            with self.sperre:
                self.laeuft_fuer.discard(ich)


def fragen(ip, port, ich, token, system, text, schema, bilder=None, effort=None, netz=False):
    """Als Freund: die KI-Frage an die Box eines Freundes schicken -> dict (die Antwort der KI)."""
    roh = json.dumps({"ich": ich, "token": token, "system": system, "text": text, "schema": schema, "effort": effort, "netz": netz,
                      "bilder": [(m, base64.b64encode(b).decode("ascii")) for m, b in (bilder or [])]}).encode("utf-8")
    anfrage = urllib.request.Request(f"http://{ip}:{int(port or PORT)}/ki", data=roh, method="POST",
                                     headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(anfrage, timeout=240) as r:
            d = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            d = json.loads(e.read().decode("utf-8"))
        except Exception:
            d = {"fehler": f"Die Box des Freundes hat mit Fehler {e.code} geantwortet."}
    except OSError:
        raise RuntimeError("Die Box des Freundes ist gerade nicht erreichbar.")
    if "fehler" in d:
        raise RuntimeError(d["fehler"])
    return d.get("ergebnis")
