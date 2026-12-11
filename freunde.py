"""Dave Box – Freunde-Netz (ZeroTier).

ZeroTier verbindet die Dave Boxen von Freunden ueber das Internet zu einem
gemeinsamen virtuellen Heimnetz – auch bei DS-Lite/CGNAT, ohne Portfreigabe.
Die LAN-Party funktioniert darin wie zu Hause (inkl. automatischem Finden).

Einer aus der Freundesgruppe legt einmal kostenlos ein Netz auf
my.zerotier.com an; alle tragen die 16-stellige Netz-ID in der Dave Box ein,
und der Ersteller schaltet die Boxen dort frei.

Auf dem Pi spricht die Dave Box mit dem ZeroTier-Dienst ueber dessen lokale
Schnittstelle (http://127.0.0.1:9993, Schluessel aus authtoken.secret). Am PC
gibt es nur eine Attrappe zum Ausprobieren der Oberflaeche.
"""
import ipaddress
import sys
import threading
import json
import os
import re
import time
import urllib.request
from pathlib import Path

API = "http://127.0.0.1:9993"
SCHLUESSEL = [Path("/var/lib/zerotier-one/authtoken.secret"), Path.home() / ".zeroTierOneAuthToken",
              # Windows: die ZeroTier-App legt eine Kopie fuer den Benutzer an; das Original braucht Admin-Rechte
              Path(os.environ.get("LOCALAPPDATA", "")) / "ZeroTier" / "authtoken.secret",
              Path(os.environ.get("ProgramData", "C:/ProgramData")) / "ZeroTier" / "One" / "authtoken.secret"]


WIN_ORIGINAL = Path(os.environ.get("ProgramData", "C:/ProgramData")) / "ZeroTier" / "One" / "authtoken.secret"
WIN_KOPIE = Path(os.environ.get("LOCALAPPDATA", "")) / "ZeroTier" / "authtoken.secret"
WIN_INSTALLER = "https://download.zerotier.com/dist/ZeroTier%20One.msi"


def windows_grund():
    """Warum es unter Windows nicht klappt: 'fehlt' (ZeroTier nicht installiert) oder 'gesperrt'
    (installiert, aber der Schluessel ist nur fuer Administratoren lesbar)."""
    if not WIN_ORIGINAL.parent.exists():
        return "fehlt"
    return "gesperrt"


def id_gueltig(text):
    return bool(re.fullmatch(r"[0-9a-f]{16}", (text or "").strip().lower()))


class FreundeNetz:
    def __init__(self, attrappe=False):
        self.attrappe = attrappe
        self._netze = {}            # nur Attrappe: id -> {"seit": t}
        self.vorgang = None         # Installation: None / "laedt" / "installer_offen" / "installiert" / "fehler: …"

    # ------------------------------------------------------------ ZeroTier-Dienst
    def _token(self):
        for p in SCHLUESSEL:
            try:
                return p.read_text().strip()
            except OSError:
                continue
        return None

    def _api(self, pfad, methode="GET", daten=None):
        token = self._token()
        if not token:
            if sys.platform == "win32" and windows_grund() == "fehlt":
                raise RuntimeError("Auf diesem PC ist ZeroTier One noch nicht installiert. "
                                   "Im Fenster „Freunde-Netz“ auf „ZeroTier One herunterladen“ klicken, installieren, dann nochmal.")
            if sys.platform == "win32":
                raise RuntimeError("Die Dave Box darf ZeroTier noch nicht steuern. "
                                   "Im Fenster „Freunde-Netz“ einmal auf „Freischalten“ klicken und bei Windows bestätigen.")
            raise RuntimeError("Auf dieser Dave Box fehlt ZeroTier noch. Im Fenster „Freunde-Netz“ auf „Jetzt installieren“ klicken.")
        req = urllib.request.Request(API + pfad, method=methode, headers={"X-ZT1-Auth": token},
                                     data=json.dumps(daten).encode() if daten is not None else None)
        with urllib.request.urlopen(req, timeout=4) as r:
            roh = r.read()
        return json.loads(roh) if roh else {}

    # ------------------------------------------------------------ Attrappe
    def _attrappe_netze(self):
        aus = []
        for nid, n in self._netze.items():
            alter = time.time() - n["seit"]
            if alter < 3:
                aus.append({"id": nid, "name": "", "status": "REQUESTING_CONFIGURATION", "adressen": []})
            elif alter < 12:
                aus.append({"id": nid, "name": "Daves Freunde", "status": "ACCESS_DENIED", "adressen": []})
            else:
                aus.append({"id": nid, "name": "Daves Freunde", "status": "OK", "adressen": ["10.147.17.23/24"]})
        return aus

    # ------------------------------------------------------------ Schnittstelle
    def status(self):
        if self.attrappe:
            return {"da": True, "online": True, "adresse": "a1b2c3d4e5", "netze": self._attrappe_netze()}
        try:
            info = self._api("/status")
            netze = [{"id": n.get("id") or n.get("nwid"), "name": n.get("name", ""), "status": n.get("status", ""),
                      "adressen": n.get("assignedAddresses", [])} for n in self._api("/network")]
            return {"da": True, "online": bool(info.get("online")), "adresse": info.get("address"), "netze": netze}
        except Exception as e:
            aus = {"da": False, "fehler": str(e), "netze": []}
            if sys.platform == "win32":
                aus["grund"] = windows_grund() if not self._token() else "aus"
            else:
                aus["grund"] = "fehlt" if not self._token() else "aus"
            if self.vorgang:
                aus["vorgang"] = self.vorgang
            return aus

    def windows_freischalten(self):
        """Kopiert den ZeroTier-Schluessel einmal (mit Windows-Abfrage nach Admin-Rechten) in den
        Benutzerordner – so wie es die ZeroTier-App selbst macht. Danach darf die Dave Box ZeroTier steuern."""
        if sys.platform != "win32":
            raise RuntimeError("Nur in der Windows-App.")
        if windows_grund() == "fehlt":
            raise RuntimeError("ZeroTier One ist auf diesem PC noch nicht installiert.")
        if not self._token():
            import ctypes
            WIN_KOPIE.parent.mkdir(parents=True, exist_ok=True)
            befehl = f'/c copy /Y "{WIN_ORIGINAL}" "{WIN_KOPIE}"'
            r = ctypes.windll.shell32.ShellExecuteW(None, "runas", "cmd.exe", befehl, None, 0)
            if r <= 32:
                raise RuntimeError("Das Freischalten wurde nicht erlaubt.")
            for _ in range(60):
                if self._token():
                    break
                time.sleep(0.5)
            else:
                raise RuntimeError("Das Freischalten hat nicht geklappt. Bitte nochmal versuchen und bei Windows „Ja“ klicken.")
        return self.status()

    def windows_laden(self, ordner):
        """ZeroTier One (offizielles MSI) herunterladen und den Installer oeffnen – durchklicken und die
        Windows-Abfrage bestaetigt der Nutzer selbst."""
        if sys.platform != "win32":
            raise RuntimeError("Nur in der Windows-App.")
        if self.vorgang == "laedt":
            return self.status()
        self.vorgang = "laedt"

        def laden():
            try:
                ziel = Path(ordner) / "ZeroTierOne.msi"
                ziel.parent.mkdir(parents=True, exist_ok=True)
                teil = ziel.with_suffix(".teil")
                req = urllib.request.Request(WIN_INSTALLER, headers={"User-Agent": "DaveBox"})
                with urllib.request.urlopen(req, timeout=60) as r, open(teil, "wb") as f:
                    while True:
                        b = r.read(1 << 16)
                        if not b:
                            break
                        f.write(b)
                if teil.stat().st_size < 1_000_000:
                    raise RuntimeError("Download unvollständig")
                os.replace(teil, ziel)
                os.startfile(str(ziel))
                self.vorgang = "installer_offen"
            except Exception as e:
                self.vorgang = f"fehler: Der Download hat nicht geklappt ({e}). Bitte nochmal versuchen."
        threading.Thread(target=laden, daemon=True).start()
        return self.status()

    def pi_installieren(self, anstossen):
        """Pi: den Nachruest-Schritt (ZeroTier aus der offiziellen Paketquelle) anstossen."""
        if sys.platform == "win32":
            raise RuntimeError("Nur auf dem Pi.")
        if not anstossen():
            raise RuntimeError("Das Installieren ließ sich nicht starten. Bitte erst das neueste Update einspielen "
                               "(Einstellungen → Updates) und dann nochmal.")
        self.vorgang = "installiert"
        return self.status()

    def beitreten(self, nid):
        nid = (nid or "").strip().lower()
        if not id_gueltig(nid):
            raise RuntimeError("Die Netz-ID hat 16 Zeichen (Ziffern 0–9 und Buchstaben a–f), z.B. a0b1c2d3e4f56789.")
        if self.attrappe:
            self._netze.setdefault(nid, {"seit": time.time()})
        else:
            self._api(f"/network/{nid}", "POST", {"allowManaged": True})
        return self.status()

    def verlassen(self, nid):
        nid = (nid or "").strip().lower()
        if not id_gueltig(nid):
            raise RuntimeError("Ungültige Netz-ID.")
        if self.attrappe:
            self._netze.pop(nid, None)
        else:
            self._api(f"/network/{nid}", "DELETE")
        return self.status()

    def rundruf_ziele(self):
        """Broadcast-Adressen aller verbundenen Freunde-Netze (fuer die LAN-Party)."""
        if self.attrappe:
            return []
        ziele = []
        for n in self.status().get("netze", []):
            if n.get("status") != "OK":
                continue
            for a in n.get("adressen", []):
                try:
                    netz = ipaddress.ip_interface(a).network
                    if netz.version == 4:
                        ziele.append(str(netz.broadcast_address))
                except ValueError:
                    pass
        return ziele

    def eigene_adressen(self):
        """Eigene IPv4-Adressen in verbundenen Freunde-Netzen (fuer die Zuschau-Links)."""
        if self.attrappe:
            return []
        aus = []
        for n in self.status().get("netze", []):
            if n.get("status") != "OK":
                continue
            for a in n.get("adressen", []):
                try:
                    i = ipaddress.ip_interface(a)
                    if i.version == 4:
                        aus.append(str(i.ip))
                except ValueError:
                    pass
        return aus

    def ist_freunde_ip(self, ip):
        try:
            adr = ipaddress.ip_address(ip)
        except ValueError:
            return False
        for n in self.status().get("netze", []):
            for a in n.get("adressen", []):
                try:
                    if adr in ipaddress.ip_interface(a).network:
                        return True
                except ValueError:
                    pass
        return False
