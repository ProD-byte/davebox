"""Dave Box (Windows-App) – eine Dave Box (Pi) im selben Netz fernsteuern.

Ablauf:
1. Suchen: davebox.local und das eigene /24-Netz nach dem Kopplungsdienst (Port 8650) abklopfen.
2. Koppeln (einmal): eigenen SSH-Schluessel erzeugen (ssh-keygen, im Datenordner der App – nie ins Repo),
   den oeffentlichen Teil an den Pi schicken. Am Pi-Bildschirm erscheint „Diesen PC zulassen?“ mit Code.
3. Verbinden: ssh.exe (in Windows eingebaut) baut einen Tunnel zu 127.0.0.1:8642 (Oberflaeche) und
   127.0.0.1:6080 (Live-Bild, noVNC) des Pi auf; die App zeigt beides an. Trennen beendet den Tunnel.
Der Pi oeffnet dafuer nichts weiter ins Netz; der Schluessel darf dort nur diese zwei Tunnel.
4. Kommandozeile (wahlweise): ein zweiter Schluessel (fern/id_konsole), am Pi gesondert zugelassen, meldet
   sich als dave an. Die App oeffnet dafuer Windows Terminal (sonst ein Konsolenfenster) mit ssh.exe.
"""
import concurrent.futures
import ipaddress
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

KOPPEL_PORT = 8650
BENUTZER = "dave"
OHNE_FENSTER = 0x08000000 if sys.platform == "win32" else 0     # CREATE_NO_WINDOW
NEUE_KONSOLE = 0x00000010 if sys.platform == "win32" else 0     # CREATE_NEW_CONSOLE


def _ssh(programm):
    if sys.platform == "win32":
        p = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "OpenSSH" / f"{programm}.exe"
        if p.exists():
            return str(p)
    return shutil.which(programm)


def _json(url, daten=None, zeit=3):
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


def _eigene_netze():
    """IPv4-Adressen dieses PCs im Heimnetz (ohne Loopback)."""
    adressen = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            adressen.add(info[4][0])
    except OSError:
        pass
    try:                                    # die Adresse, ueber die es ins Netz geht
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("192.0.2.1", 9))
        adressen.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    return [a for a in adressen if ipaddress.ip_address(a).is_private and not a.startswith("127.")]


def _probe(adresse):
    try:
        with socket.create_connection((adresse, KOPPEL_PORT), timeout=0.4):
            pass
        d = _json(f"http://{adresse}:{KOPPEL_PORT}/davebox", zeit=2)
        return {"adresse": adresse, "name": d.get("name") or adresse, "host": d.get("host")} if d.get("davebox") else None
    except Exception:
        return None


class Fernsteuerung:
    def __init__(self, daten):
        self.ordner = Path(daten) / "fern"
        self.schluessel = self.ordner / "id_ed25519"
        self.konsole = self.ordner / "id_konsole"
        self.sperre = threading.Lock()
        self.tunnel = None                  # {prozess, adresse, name, ui, bild}
        self.kopplungen = {}                # "art:adresse" -> {id, code}

    # ------------------------------------------------------------ suchen
    def suchen(self, weitere=()):
        """weitere: Adressen anderer Dave Boxen (z. B. aus dem Freunde-Netz, das groesser als /24 ist)."""
        kandidaten = [a for a in weitere if a]
        try:
            kandidaten.append(socket.gethostbyname("davebox.local"))
        except OSError:
            pass
        for eigene in _eigene_netze():
            netz = ipaddress.ip_network(eigene + "/24", strict=False)
            kandidaten += [str(h) for h in netz.hosts() if str(h) != eigene]
        gefunden = {}
        with concurrent.futures.ThreadPoolExecutor(64) as pool:
            for r in pool.map(_probe, dict.fromkeys(kandidaten)):
                if r and r["adresse"] not in gefunden:
                    gefunden[r["adresse"]] = r
        bekannt, konsole = self._bekannt(), self._bekannt("konsole")
        boxen = []
        for r in gefunden.values():
            r["gekoppelt"] = r["adresse"] in bekannt or (r.get("host") in bekannt)
            r["konsole"] = r["adresse"] in konsole
            boxen.append(r)
        return {"boxen": sorted(boxen, key=lambda b: b["name"].lower()), "verbunden": self.zustand()}

    # ------------------------------------------------------------ koppeln
    def _datei(self, art):
        return self.konsole if art == "konsole" else self.schluessel

    def _schluessel_da(self, art="fern"):
        datei = self._datei(art)
        if datei.exists():
            return datei
        keygen = _ssh("ssh-keygen")
        if not keygen:
            raise RuntimeError("ssh-keygen fehlt (Windows-Funktion „OpenSSH-Client“).")
        self.ordner.mkdir(parents=True, exist_ok=True)
        subprocess.run([keygen, "-q", "-t", "ed25519", "-N", "", "-C", f"davebox-app-{art}", "-f", str(datei)],
                       check=True, capture_output=True, creationflags=OHNE_FENSTER)
        return datei

    def koppeln(self, adresse, art="fern"):
        art = "konsole" if art == "konsole" else "fern"
        oeffentlich = self._schluessel_da(art).with_suffix(".pub").read_text(encoding="ascii").strip()
        r = _json(f"http://{adresse}:{KOPPEL_PORT}/koppeln",
                  {"name": socket.gethostname(), "schluessel": oeffentlich, "art": art}, zeit=5)
        self.kopplungen[f"{art}:{adresse}"] = r
        if r.get("schon"):
            self._merken(adresse, art)
        return r

    def koppel_stand(self, adresse, art="fern"):
        art = "konsole" if art == "konsole" else "fern"
        k = self.kopplungen.get(f"{art}:{adresse}")
        if not k:
            return {"stand": "abgelaufen"}
        stand = _json(f"http://{adresse}:{KOPPEL_PORT}/koppeln/{k['id']}").get("stand")
        if stand == "zugelassen":
            self._merken(adresse, art)
        return {"stand": stand, "code": k.get("code")}

    def _liste(self, art):
        return self.ordner / ("konsole.json" if art == "konsole" else "boxen.json")

    def _bekannt(self, art="fern"):
        try:
            return json.loads(self._liste(art).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []

    def _merken(self, adresse, art="fern", weg=False):
        b = self._bekannt(art)
        if (adresse in b) == weg:
            b = [x for x in b if x != adresse] if weg else b + [adresse]
            self.ordner.mkdir(parents=True, exist_ok=True)
            self._liste(art).write_text(json.dumps(b), encoding="utf-8")

    # ------------------------------------------------------------ Kommandozeile
    def _ssh_konsole(self, ssh, adresse):
        return [ssh, "-i", str(self.konsole), "-o", "IdentitiesOnly=yes", "-o", "StrictHostKeyChecking=accept-new",
                "-o", f"UserKnownHostsFile={self.ordner / 'known_hosts'}", "-o", "ServerAliveInterval=30",
                f"{BENUTZER}@{adresse}"]

    def konsole_oeffnen(self, adresse, name=""):
        """Oeffnet eine Kommandozeile auf dem Pi (Windows Terminal oder Konsolenfenster)."""
        ssh = _ssh("ssh")
        if not ssh:
            raise RuntimeError("ssh.exe fehlt (Windows-Funktion „OpenSSH-Client“).")
        if not self.konsole.exists() or adresse not in self._bekannt("konsole"):
            raise RuntimeError("Für die Kommandozeile ist diese Dave Box noch nicht zugelassen.")
        # erst still pruefen, ob der Pi den Schluessel (noch) annimmt – sonst schliesst sich das Fenster sofort
        befehl = self._ssh_konsole(ssh, adresse)
        try:
            p = subprocess.run(befehl[:-1] + ["-o", "BatchMode=yes", "-o", "ConnectTimeout=6", befehl[-1], "true"],
                               stdin=subprocess.DEVNULL, capture_output=True, timeout=15, creationflags=OHNE_FENSTER)
        except subprocess.TimeoutExpired:
            raise RuntimeError("Der Pi antwortet nicht.")
        if p.returncode != 0:
            fehler = (p.stderr or b"").decode(errors="replace")
            if "Permission denied" in fehler:
                self._merken(adresse, "konsole", weg=True)
                raise RuntimeError("Der Pi lässt die Kommandozeile nicht mehr zu – bitte neu zulassen.")
            if "refused" in fehler or "timed out" in fehler:
                raise RuntimeError("Am Pi ist die Kommandozeile (SSH) nicht erreichbar.")
            raise RuntimeError("Verbindung zum Pi ging nicht. " + (fehler.strip().splitlines() or [""])[-1])
        wt = shutil.which("wt") if sys.platform == "win32" else None
        titel = f"Dave Box – {name or adresse}"
        if wt:
            subprocess.Popen([wt, "-w", "new", "new-tab", "--title", titel] + befehl, creationflags=OHNE_FENSTER)
        else:
            subprocess.Popen(befehl, creationflags=NEUE_KONSOLE)
        return {"ok": True, "terminal": "wt" if wt else "konsole"}

    # ------------------------------------------------------------ verbinden
    @staticmethod
    def _freier_port():
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        p = s.getsockname()[1]
        s.close()
        return p

    def verbinden(self, adresse, name=""):
        self.trennen()
        ssh = _ssh("ssh")
        if not ssh:
            raise RuntimeError("ssh.exe fehlt (Windows-Funktion „OpenSSH-Client“).")
        if not self.schluessel.exists():
            raise RuntimeError("Diese Dave Box ist noch nicht gekoppelt.")
        ui, bild = self._freier_port(), self._freier_port()
        befehl = [ssh, "-N", "-T", "-i", str(self.schluessel), "-o", "IdentitiesOnly=yes",
                  "-o", "BatchMode=yes", "-o", "ExitOnForwardFailure=yes", "-o", "ServerAliveInterval=15",
                  "-o", "StrictHostKeyChecking=accept-new",
                  "-o", f"UserKnownHostsFile={self.ordner / 'known_hosts'}",
                  "-L", f"{ui}:127.0.0.1:8642", "-L", f"{bild}:127.0.0.1:6080", f"{BENUTZER}@{adresse}"]
        p = subprocess.Popen(befehl, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                             creationflags=OHNE_FENSTER)
        # warten, bis der Tunnel steht (Oberflaeche antwortet) oder ssh aufgibt
        for _ in range(60):
            if p.poll() is not None:
                fehler = (p.stderr.read() or b"").decode(errors="replace").strip().splitlines()
                hinweis = fehler[-1] if fehler else ""
                if "Permission denied" in hinweis:
                    raise RuntimeError("Der Pi kennt diesen PC (noch) nicht – bitte neu koppeln.")
                raise RuntimeError("Verbindung zum Pi ging nicht. " + hinweis)
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{ui}/api/status", timeout=1).read()
                break
            except Exception:
                time.sleep(0.25)
        else:
            p.kill()
            raise RuntimeError("Der Pi antwortet nicht.")
        with self.sperre:
            self.tunnel = {"prozess": p, "adresse": adresse, "name": name or adresse, "ui": ui, "bild": bild}
        return self.zustand()

    def zustand(self):
        with self.sperre:
            t = self.tunnel
            if t and t["prozess"].poll() is not None:
                self.tunnel = t = None
            if not t:
                return None
            return {"adresse": t["adresse"], "name": t["name"],
                    "ui": f"http://127.0.0.1:{t['ui']}/",
                    "bild": f"http://127.0.0.1:{t['bild']}/vnc.html?autoconnect=1&resize=scale&reconnect=1"}

    def trennen(self):
        with self.sperre:
            t, self.tunnel = self.tunnel, None
        if t and t["prozess"].poll() is None:
            t["prozess"].terminate()
            try:
                t["prozess"].wait(3)
            except subprocess.TimeoutExpired:
                t["prozess"].kill()
        return {"ok": True}
