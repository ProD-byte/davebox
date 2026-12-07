"""Dave Box – ein Spiel 1:1 von der Windows-App auf eine Dave Box (Pi) uebertragen.

Rechtsklick auf ein Spiel -> „Auf Dave Box übertragen …“. Uebertragen wird alles, was zum Spiel gehoert,
genau so, wie es am PC liegt: der Eintrag aus spiele.json und die Ordner/Dateien darunter – Laufwerk C:
(mit allem, was installiert ist), eingelegte CD-Abbilder, Disketten, Installationsdateien, ScummVM-Ordner,
Spielstaende, Handbuecher, Kachelbild. Auf dem Pi ist das Spiel danach genau wie am PC.

Weg: ueber den SSH-Tunnel der Fernsteuerung (fernsteuern.py) zur Oberflaeche des Pi (127.0.0.1:8642 dort).
Der gekoppelte Schluessel darf ohnehin nur diesen Tunnel – es braucht also keine neue Freigabe am Pi.
  1. POST /api/empfang/start   {eintrag, teile, gesamt}  -> {token}   (Platz pruefen, Arbeitsordner)
  2. POST /api/empfang/datei?token=..&pfad=..  (rohe Bytes, Datei fuer Datei)
  3. POST /api/empfang/fertig  {token}  -> Ordner an ihren Platz, Eintrag in spiele.json (ersetzt gleiche id)
Der Empfang schreibt nur unter die erlaubten Ordner des Datenordners (keine „..“, keine absoluten Pfade).
"""
import http.client
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path, PurePosixPath

# Ordner im Datenordner, die zu einem Spiel gehoeren koennen (nur dorthin darf der Empfang schreiben)
ORDNER = ("laufwerke", "cd", "disketten", "installquellen", "scummvm", "spielstaende", "handbuecher", "icons")
RESERVE = 300 << 20            # so viel muss auf dem Pi nach der Uebertragung noch frei bleiben


# ---------------------------------------------------------------- was gehoert zum Spiel?

def teile(daten, s):
    """Ordner und Dateien (relativ zum Datenordner, mit /), die zu Spiel s gehoeren."""
    daten = Path(daten)
    sid = s["id"]
    erg = []

    def dazu(rel):
        if rel not in erg and (daten / rel).exists():
            erg.append(rel)

    if s.get("c_ordner"):
        dazu(f"laufwerke/{s.get('c_von') or s['c_ordner']}")   # Add-on: C: des Hauptspiels
        dazu(f"laufwerke/{s['c_ordner']}")
    for feld, ordner in (("cds", "cd"), ("disketten", "disketten")):
        for x in s.get(feld) or []:
            if "/" in x:
                dazu(f"{ordner}/{x.split('/')[0]}")
            else:                                   # Datei direkt im Ordner (aeltere Eintraege)
                dazu(f"{ordner}/{x}")
                if x.lower().endswith(".cue"):
                    try:
                        import assistent
                        for n in assistent.cue_dateien(daten / ordner / x):
                            dazu(f"{ordner}/{n}")
                    except Exception:
                        pass
    if s.get("installquelle"):
        dazu(f"installquellen/{s['installquelle']}")
    if s.get("s_ordner"):
        dazu(f"scummvm/{s['s_ordner']}")
    dazu(f"spielstaende/{sid}")
    dazu(f"handbuecher/{sid}")
    for endung in (".png", ".jpg"):
        dazu(f"icons/{sid}{endung}")
    dazu(f"icons/scheiben/{sid}")
    return erg


def dateien(daten, teile_liste):
    """Alle einzelnen Dateien der Teile -> [(relativer Pfad, Groesse)]."""
    daten = Path(daten)
    erg = []
    for t in teile_liste:
        p = daten / t
        if p.is_file():
            erg.append((t, p.stat().st_size))
        else:
            for d in sorted(p.rglob("*")):
                if d.is_file():
                    erg.append((d.relative_to(daten).as_posix(), d.stat().st_size))
    return erg


def _sicher(rel):
    """Relativer Pfad unter einem erlaubten Ordner? Sonst Fehler."""
    p = PurePosixPath(rel.replace("\\", "/"))
    if p.is_absolute() or not p.parts or p.parts[0] not in ORDNER or any(t in ("", ".", "..") for t in p.parts) \
            or ":" in rel or len(p.parts) < 2:
        raise RuntimeError(f"Ungültiger Pfad: {rel}")
    return p


# ---------------------------------------------------------------- Empfang (auf der Dave Box)

class Empfang:
    def __init__(self, daten, lade_spiele, speichere_spiele, laeuft):
        self.daten = Path(daten)
        self.arbeit = self.daten / "arbeit" / "empfang"
        self.lade, self.speichere, self.laeuft = lade_spiele, speichere_spiele, laeuft
        self.offen = {}                 # token -> {eintrag, teile, zeit}
        self.sperre = threading.Lock()
        self.stand = None               # fuer die Anzeige auf der Box: was kommt gerade an?

    def status(self):
        """Laufende (oder gerade beendete) Uebertragung fuer /api/status -> Fenster auf der Box."""
        s = self.stand
        if not s:
            return None
        alter = time.time() - s["zeit"]
        if (s["zustand"] == "laeuft" and alter > 120) or (s["zustand"] != "laeuft" and alter > 20):
            return None                 # Sender weg oder schon eine Weile fertig
        return {"id": s["token"], "name": s["name"], "von": s["von"], "zustand": s["zustand"],
                "prozent": min(100, s["fertig"] * 100 // max(s["gesamt"], 1)) if s["zustand"] == "laeuft" else 100,
                "mb": s["fertig"] // 1_000_000, "gesamt_mb": s["gesamt"] // 1_000_000, "lan": bool(s.get("lan"))}

    def start(self, eintrag, teile_liste, gesamt, ersetzen=False, von=""):
        if not isinstance(eintrag, dict) or not eintrag.get("id") or not eintrag.get("name"):
            raise RuntimeError("Kein gültiges Spiel.")
        for t in teile_liste:
            _sicher(t)
        if any(s["id"] == eintrag["id"] for s in self.lade()) and not ersetzen:
            return {"token": None, "vorhanden": True}      # erst nachfragen: dort koennen Spielstaende liegen
        l = self.laeuft()
        if l and l.get("id") == eintrag["id"]:
            raise RuntimeError("Das Spiel läuft gerade auf der Dave Box – erst beenden.")
        frei = shutil.disk_usage(self.daten).free
        if int(gesamt) + RESERVE > frei:
            raise RuntimeError(f"Auf der Dave Box ist zu wenig Platz: {int(gesamt) >> 20} MB nötig, "
                               f"{max(0, frei - RESERVE) >> 20} MB frei.")
        # alte, abgebrochene Uebertragungen wegraeumen
        with self.sperre:
            for tok, o in list(self.offen.items()):
                if time.time() - o["zeit"] > 6 * 3600:
                    self.offen.pop(tok)
                    shutil.rmtree(self.arbeit / tok, ignore_errors=True)
            token = secrets.token_hex(8)
            self.offen[token] = {"eintrag": eintrag, "teile": list(teile_liste), "zeit": time.time()}
        (self.arbeit / token).mkdir(parents=True, exist_ok=True)
        self.stand = {"token": token, "name": eintrag["name"], "von": str(von or "")[:60], "gesamt": int(gesamt),
                      "fertig": 0, "zustand": "laeuft", "zeit": time.time()}
        vorhanden = any(s["id"] == eintrag["id"] for s in self.lade())
        return {"token": token, "vorhanden": vorhanden}

    def datei(self, token, rel, laenge, lesen):
        """Eine Datei empfangen; lesen(n) liefert die naechsten Bytes des Rumpfs."""
        o = self.offen.get(token)
        if not o:
            raise RuntimeError("Die Übertragung ist abgelaufen.")
        p = _sicher(rel)
        if not any(p.as_posix() == t or p.as_posix().startswith(t + "/") for t in o["teile"]):
            raise RuntimeError(f"Diese Datei gehört nicht zum Spiel: {rel}")
        ziel = self.arbeit / token / Path(*p.parts)
        ziel.parent.mkdir(parents=True, exist_ok=True)
        rest = laenge
        with open(ziel, "wb") as f:
            while rest > 0:
                block = lesen(min(rest, 1 << 20))
                if not block:
                    raise RuntimeError("Die Verbindung ist abgebrochen.")
                f.write(block)
                rest -= len(block)
                if self.stand and self.stand["token"] == token:
                    self.stand["fertig"] += len(block)
                    self.stand["zeit"] = time.time()
        o["zeit"] = time.time()
        return {"ok": True}

    def paket(self, token, laenge, rfile):
        """Alle Dateien in EINEM Datenstrom: je Datei eine Kopfzeile {"pfad","groesse"} + die Bytes.
        Eine Verbindung statt hunderter – durch den SSH-Tunnel viel zuverlaessiger (Spiele mit 800+ Dateien)."""
        rest, anzahl = laenge, 0
        while rest > 0:
            zeile = rfile.readline(8192)
            if not zeile.endswith(b"\n"):
                raise RuntimeError("Die Verbindung ist abgebrochen.")
            rest -= len(zeile)
            kopf = json.loads(zeile)
            groesse = int(kopf["groesse"])
            if groesse < 0 or groesse > rest:
                raise RuntimeError("Ungültige Dateigröße.")
            self.datei(token, kopf["pfad"], groesse, rfile.read)
            rest -= groesse
            anzahl += 1
        return {"ok": True, "dateien": anzahl}

    def fertig(self, token):
        with self.sperre:
            o = self.offen.pop(token, None)
        if not o:
            raise RuntimeError("Die Übertragung ist abgelaufen.")
        quelle = self.arbeit / token
        try:
            for t in o["teile"]:
                von = quelle / Path(*PurePosixPath(t).parts)
                nach = self.daten / Path(*PurePosixPath(t).parts)
                if nach.is_dir():
                    shutil.rmtree(nach)          # 1:1 – alter Stand des Spiels kommt weg
                elif nach.exists():
                    nach.unlink()
                nach.parent.mkdir(parents=True, exist_ok=True)
                if von.exists():
                    shutil.move(str(von), str(nach))
                else:                            # leerer Ordner (z. B. frisches C:)
                    nach.mkdir(parents=True, exist_ok=True)
            eintrag = dict(o["eintrag"])
            eintrag["neu"] = True
            spiele = self.lade()
            i = next((n for n, s in enumerate(spiele) if s["id"] == eintrag["id"]), None)
            if i is None:
                spiele.append(eintrag)
            else:
                spiele[i] = eintrag
            self.speichere(spiele)
            if self.stand and self.stand["token"] == token:
                self.stand.update(zustand="fertig", zeit=time.time())
        finally:
            shutil.rmtree(quelle, ignore_errors=True)
        return {"ok": True, "id": o["eintrag"]["id"]}

    def abbrechen(self, token):
        with self.sperre:
            self.offen.pop(token, None)
        if self.stand and self.stand["token"] == token:
            self.stand.update(zustand="abgebrochen", zeit=time.time())
        shutil.rmtree(self.arbeit / token, ignore_errors=True)
        return {"ok": True}


# ---------------------------------------------------------------- Senden (Windows-App)

def _json(url, daten=None, zeit=30):
    req = urllib.request.Request(url, data=json.dumps(daten).encode() if daten is not None else None,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=zeit) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            raise RuntimeError(json.loads(e.read()).get("fehler") or str(e))
        except ValueError:
            raise RuntimeError(str(e))


def _tunnel(fern, adresse):
    """Basis-URL zur Oberflaeche des Pi -> (url, prozess_oder_None).
    Steht die Fernsteuerung schon zu genau dieser Box, wird deren Tunnel benutzt, sonst ein eigener."""
    direkt = os.environ.get("DAVEBOX_UEBERTRAG_DIREKT")      # nur zum Testen am PC: http://127.0.0.1:8660
    if direkt:
        return direkt.rstrip("/"), None
    z = fern.zustand() if fern else None
    if z and z["adresse"] == adresse:
        return z["ui"].rstrip("/"), None
    if not fern or not fern.schluessel.exists() or adresse not in fern._bekannt():
        raise RuntimeError("Diese Dave Box ist noch nicht gekoppelt. Erst im Dave-Menü unter "
                           "„Dave Box fernsteuern“ koppeln.")
    import fernsteuern
    ssh = fernsteuern._ssh("ssh")
    if not ssh:
        raise RuntimeError("ssh.exe fehlt (Windows-Funktion „OpenSSH-Client“).")
    port = fern._freier_port()
    p = subprocess.Popen([ssh, "-N", "-T", "-i", str(fern.schluessel), "-o", "IdentitiesOnly=yes",
                          "-o", "BatchMode=yes", "-o", "ExitOnForwardFailure=yes", "-o", "ServerAliveInterval=15",
                          "-o", "StrictHostKeyChecking=accept-new",
                          "-o", f"UserKnownHostsFile={fern.ordner / 'known_hosts'}",
                          "-L", f"{port}:127.0.0.1:8642", f"{fernsteuern.BENUTZER}@{adresse}"],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                         creationflags=fernsteuern.OHNE_FENSTER)
    url = f"http://127.0.0.1:{port}"
    for _ in range(60):
        if p.poll() is not None:
            fehler = (p.stderr.read() or b"").decode(errors="replace").strip().splitlines()
            hinweis = fehler[-1] if fehler else ""
            if "Permission denied" in hinweis:
                raise RuntimeError("Der Pi kennt diesen PC (noch) nicht – bitte unter „Dave Box fernsteuern“ neu koppeln.")
            if "IDENTIFICATION HAS CHANGED" in "\n".join(fehler) or "verification failed" in hinweis:
                raise RuntimeError("Der Pi hat sich verändert (neu eingerichtet?). Bitte unter „Dave Box fernsteuern“ neu koppeln.")
            raise RuntimeError("Verbindung zum Pi ging nicht. " + hinweis)
        try:
            urllib.request.urlopen(url + "/api/status", timeout=1).read()
            return url, p
        except Exception:
            time.sleep(0.25)
    p.kill()
    raise RuntimeError("Der Pi antwortet nicht.")


def info(daten, s):
    """Was wuerde uebertragen? -> {mb, dateien, teile} fuer die Anzeige vorher."""
    t = teile(daten, s)
    liste = dateien(daten, t)
    return {"mb": sum(g for _, g in liste) // 1_000_000, "dateien": len(liste), "teile": t}


def paket_strom(daten, liste, melden):
    """Alle Dateien als ein Datenstrom (je Datei eine Kopfzeile {"pfad","groesse"} + die Bytes).
    -> (Gesamtlaenge, Erzeuger der Bloecke, {"datei": gerade dran})"""
    koepfe = [(rel, groesse, (json.dumps({"pfad": rel, "groesse": groesse}) + "\n").encode()) for rel, groesse in liste]
    laenge = sum(len(k) + g for _, g, k in koepfe)
    aktuell = {"datei": ""}

    def strom():
        for rel, groesse, kopf in koepfe:
            aktuell["datei"] = rel
            yield kopf
            rest = groesse
            with open(Path(daten) / rel, "rb") as f:
                while rest > 0:
                    block = f.read(min(rest, 1 << 20))
                    if not block:
                        raise RuntimeError(f"Die Datei {rel} hat sich während des Übertragens verändert.")
                    rest -= len(block)
                    melden(len(block))
                    yield block
    return laenge, strom(), aktuell


def senden(daten, s, fern, adresse, aufgabe, ersetzen=False):
    """Spiel s an die Dave Box unter adresse schicken. aufgabe: .text/.prozent fuer die Anzeige."""
    if s.get("windows"):
        raise RuntimeError("Windows-Spiele lassen sich (noch) nicht übertragen.")
    t = teile(daten, s)
    liste = dateien(daten, t)
    gesamt = sum(g for _, g in liste)
    aufgabe.text = "Verbinde mit der Dave Box …"
    url, tunnel = _tunnel(fern, adresse)
    token = None
    try:
        eintrag = {k: v for k, v in s.items() if k not in ("neu",)}
        r = _json(url + "/api/empfang/start", {"eintrag": eintrag, "teile": t, "gesamt": gesamt,
                                                "ersetzen": ersetzen, "von": socket.gethostname()})
        if not r.get("token"):
            return {"frage": "vorhanden"}
        token = r["token"]
        fertig, start = 0, time.time()

        def melden(n):
            nonlocal fertig
            fertig += n
            aufgabe.prozent = min(99, fertig * 100 // max(gesamt, 1))
            mbs = fertig / max(time.time() - start, 0.5) / 1e6
            aufgabe.text = (f"Übertrage „{s['name']}“ … {fertig // 1_000_000} von {gesamt // 1_000_000} MB"
                            + (f" ({mbs:.1f} MB/s)" if fertig > 5_000_000 else ""))

        laenge, strom, aktuell = paket_strom(daten, liste, melden)

        ziel = urllib.parse.urlparse(url)
        verbindung = http.client.HTTPConnection(ziel.hostname, ziel.port, timeout=120)
        try:
            verbindung.request("POST", f"/api/empfang/paket?token={token}", body=strom,
                               headers={"Content-Type": "application/octet-stream", "Content-Length": str(laenge)})
            antwort = verbindung.getresponse()
            inhalt = antwort.read()
        except (OSError, http.client.HTTPException) as e:
            print(f"Übertragen: bei {aktuell['datei']}: {e!r}", file=sys.stderr, flush=True)
            raise RuntimeError("Die Verbindung zur Dave Box ist abgebrochen.")
        finally:
            verbindung.close()
        if antwort.status != 200:
            try:
                raise RuntimeError(json.loads(inhalt).get("fehler") or f"Fehler {antwort.status}")
            except ValueError:
                raise RuntimeError(f"Fehler {antwort.status}")
        aufgabe.text = "Lege das Spiel auf der Dave Box ab …"
        _json(url + "/api/empfang/fertig", {"token": token}, zeit=600)
        token = None
        return {"ok": True, "mb": gesamt // 1_000_000, "dateien": len(liste), "ersetzt": r.get("vorhanden")}
    finally:
        if token:
            try:
                _json(url + "/api/empfang/abbrechen", {"token": token}, zeit=10)
            except Exception:
                pass
        if tunnel and tunnel.poll() is None:
            tunnel.terminate()


# ---------------------------------------------------------------- LAN-Party: Spiel vom Gastgeber holen
# Wer ein Spiel zur LAN-Party eroeffnet, gibt genau dieses Spiel im Heimnetz zum Holen frei – nur lesend,
# nur solange die Party offen ist, nur mit dem Schluessel aus dem Rundruf. Fehlt einer Box das Spiel
# (oder hat sie eine andere Fassung), holt sie es sich dort und spielt dann gleich mit.
FREIGABE_PORT = 21215


class Freigabe:
    """Nur-lesender Abholdienst im Heimnetz. Jedes Angebot hat einen eigenen Schluessel:
    das Spiel der LAN-Party (solange sie offen ist) und Spiele, die man einer anderen Box schickt."""

    def __init__(self, daten):
        self.daten = Path(daten)
        self.server = None
        self.port = None
        self.angebot = None          # das der LAN-Party: {"token", "eintrag", "liste", "teile", "gesamt"}
        self.angebote = {}           # token -> Angebot (LAN-Party und geschickte Spiele)
        self.sperre = threading.Lock()

    def _angebot(self, eintrag):
        t = teile(self.daten, eintrag)
        liste = dateien(self.daten, t)
        if not liste:
            return None
        return {"token": secrets.token_hex(12), "eintrag": {k: v for k, v in eintrag.items() if k != "neu"},
                "teile": t, "liste": liste, "gesamt": sum(g for _, g in liste),
                "zeit": time.time(), "zustand": "wartet", "gesendet": 0}

    def _server(self, port, host):
        if self.server:
            return True
        from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
        freigabe = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _json(self, d, code=200):
                roh = json.dumps(d, ensure_ascii=False).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(roh)))
                self.end_headers()
                self.wfile.write(roh)

            def do_GET(self):
                u = urllib.parse.urlparse(self.path)
                q = dict(urllib.parse.parse_qsl(u.query))
                a = freigabe.finden(q.get("t", ""))
                if a and a is not freigabe.angebot and (a["zustand"] in ("abgelehnt", "zurueckgezogen", "fertig")
                                                        or time.time() - a["zeit"] > 3600):
                    a = None                 # geschicktes Spiel: nur einmal und nur, solange das Angebot gilt
                if not a:
                    return self._json({"fehler": "Das Angebot gilt nicht mehr."}, 403)
                if u.path == "/dave/info":
                    if a["zustand"] == "wartet":
                        a["zustand"] = "angenommen"
                    return self._json({"eintrag": a["eintrag"], "teile": a["teile"], "gesamt": a["gesamt"],
                                       "dateien": len(a["liste"])})
                if u.path == "/dave/paket":
                    a["gesendet"] = 0

                    def melden(n):
                        a["gesendet"] += n
                        a["zeit"] = time.time()
                    laenge, strom, _ = paket_strom(freigabe.daten, a["liste"], melden)
                    a["zustand"] = "laeuft"
                    self.send_response(200)
                    self.send_header("Content-Type", "application/octet-stream")
                    self.send_header("Content-Length", str(laenge))
                    self.end_headers()
                    try:
                        for block in strom:
                            self.wfile.write(block)
                        a["zustand"] = "fertig"
                        a["gesendet"] = a["gesamt"]
                    except (OSError, RuntimeError):
                        a["zustand"] = "abgebrochen"
                        self.close_connection = True
                    a["zeit"] = time.time()
                    return
                return self._json({"fehler": "Unbekannt."}, 404)

        try:
            self.server = ThreadingHTTPServer((host, port), H)
        except OSError:
            return False
        self.port = port
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return True

    def finden(self, token):
        with self.sperre:
            for tok, a in self.angebote.items():
                if secrets.compare_digest(str(token), tok):
                    return a
        return None

    def starten(self, eintrag, port=FREIGABE_PORT, host="0.0.0.0"):
        """LAN-Party: genau das eroeffnete Spiel zum Holen anbieten (ersetzt das vorige Party-Angebot)."""
        self.stoppen()
        if eintrag.get("windows") or eintrag.get("engine") == "scummvm":
            return None
        a = self._angebot(eintrag)
        if not a or not self._server(port, host):
            return None
        with self.sperre:
            self.angebote[a["token"]] = a
        self.angebot = a
        return {"port": self.port, "t": a["token"]}

    def anbieten(self, eintrag, port=FREIGABE_PORT, host="0.0.0.0"):
        """Spiel schicken: Angebot fuer eine andere Box -> Angebot (mit "token") oder None."""
        a = self._angebot(eintrag)
        if not a:
            raise RuntimeError("Zu diesem Spiel gibt es keine Dateien zum Schicken.")
        if not self._server(port, host):
            raise RuntimeError(f"Der Port {port} ist belegt – das Schicken geht gerade nicht.")
        with self.sperre:
            # alte Angebote wegraeumen (erledigt oder eine Stunde unbeantwortet)
            for tok, x in list(self.angebote.items()):
                if x is not self.angebot and time.time() - x["zeit"] > (600 if x["zustand"] in ("fertig", "abgelehnt", "abgebrochen") else 3600):
                    self.angebote.pop(tok)
            self.angebote[a["token"]] = a
        return a

    def zurueckziehen(self, token, zustand="zurueckgezogen"):
        a = self.finden(token)
        if a and a["zustand"] in ("wartet", "angenommen"):
            a["zustand"] = zustand
            a["zeit"] = time.time()
        return a

    def offen(self):
        """True, solange ein Angebot noch abgeholt werden koennte (dann kein Update einspielen)."""
        with self.sperre:
            return any(a["zustand"] in ("wartet", "angenommen", "laeuft") and time.time() - a["zeit"] < 3600
                       for a in self.angebote.values())

    def stoppen(self):
        """LAN-Party zu: deren Angebot zurueckziehen; der Dienst laeuft weiter, solange andere Angebote offen sind."""
        a, self.angebot = self.angebot, None
        if a:
            with self.sperre:
                self.angebote.pop(a["token"], None)
        with self.sperre:
            leer = not self.angebote
        if leer and self.server:
            s, self.server, self.port = self.server, None, None
            threading.Thread(target=lambda: (s.shutdown(), s.server_close()), daemon=True).start()


def holen(empfang, ip, port, schluessel, box, aufgabe, ersetzen=False):
    """Spiel vom Gastgeber (ip:port, Schluessel aus dem Rundruf) holen und wie eine Uebertragung ablegen.
    Rueckgabe: {"ok", "id"} oder {"frage": "vorhanden"}."""
    basis = f"http://{ip}:{int(port)}"
    aufgabe.text = f"Frage bei {box} nach …"
    try:
        info = _json(f"{basis}/dave/info?t={urllib.parse.quote(schluessel)}", zeit=10)
    except (OSError, urllib.error.URLError) as e:
        if isinstance(e, urllib.error.HTTPError):
            raise
        raise RuntimeError(f"{box} ist nicht erreichbar. Ist die Party noch offen? Läuft der Gastgeber unter Windows, "
                           "muss er die LAN-Party einmal in der Windows-Firewall freigeben (Knopf im LAN-Party-Fenster).")
    r = empfang.start(info["eintrag"], info["teile"], info["gesamt"], ersetzen=ersetzen, von=box)
    if not r.get("token"):
        return {"frage": "vorhanden"}
    token = r["token"]
    empfang.stand["lan"] = True
    try:
        verbindung = http.client.HTTPConnection(ip, int(port), timeout=120)
        try:
            verbindung.request("GET", f"/dave/paket?t={urllib.parse.quote(schluessel)}")
            antwort = verbindung.getresponse()
            if antwort.status != 200:
                raise RuntimeError(json.loads(antwort.read() or b"{}").get("fehler") or f"Fehler {antwort.status}")
            laenge = int(antwort.getheader("Content-Length") or 0)

            def stand():
                s = empfang.stand or {}
                aufgabe.prozent = min(99, s.get("fertig", 0) * 100 // max(info["gesamt"], 1))
                aufgabe.text = f"Hole „{info['eintrag']['name']}“ von {box} … {s.get('fertig', 0) // 1_000_000} von {info['gesamt'] // 1_000_000} MB"

            class Mitzaehlen:            # liest die Antwort und aktualisiert dabei die Anzeige
                def read(self, n=-1):
                    b = antwort.read(n)
                    stand()
                    return b

                def readline(self, n=-1):
                    return antwort.readline(n)
            empfang.paket(token, laenge, Mitzaehlen())
        except (OSError, http.client.HTTPException):
            raise RuntimeError(f"Die Verbindung zu {box} ist abgebrochen.")
        finally:
            verbindung.close()
        aufgabe.text = "Lege das Spiel ab …"
        empfang.fertig(token)
        token = None
        return {"ok": True, "id": info["eintrag"]["id"]}
    finally:
        if token:
            empfang.abbrechen(token)
