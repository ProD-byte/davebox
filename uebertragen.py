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
                "mb": s["fertig"] // 1_000_000, "gesamt_mb": s["gesamt"] // 1_000_000}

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

        # alle Dateien in einem Datenstrom (je Datei Kopfzeile + Bytes) – eine einzige Verbindung
        koepfe = [(rel, groesse, (json.dumps({"pfad": rel, "groesse": groesse}) + "\n").encode())
                  for rel, groesse in liste]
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

        ziel = urllib.parse.urlparse(url)
        verbindung = http.client.HTTPConnection(ziel.hostname, ziel.port, timeout=120)
        try:
            verbindung.request("POST", f"/api/empfang/paket?token={token}", body=strom(),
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
