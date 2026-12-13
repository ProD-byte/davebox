"""Ersteinrichtung der Dave Box am Bildschirm (fuer das fertige SD-Image).

Ein frisch geschriebenes Image enthaelt <DATEN>/ersteinrichtung.json mit {"fertig": false}
(geschrieben von werkzeuge/pi/image/verallgemeinern.sh). Solange das so ist, zeigt die
Oberflaeche statt des Schreibtischs den Assistenten: Bildschirm -> Sprache -> Name -> Netz
(WLAN oder LAN-Kabel) -> Herunterladen -> fertig. Fehlt die Datei (z. B. auf einer selbst eingerichteten Box), gilt die
Ersteinrichtung als erledigt – so taucht der Assistent nach einem Update nie ungefragt auf.

WLAN-Land: Der Funkchip darf nur die Kanaele des eingestellten Landes benutzen. Gesetzt wird es
von /usr/local/sbin/davebox-wlan-land (root, per sudo-Regel aus einrichten.sh freigegeben);
gespeichert in /etc/davebox/wlan-land, beim Start gelesen von davebox-wlan-an.service.
"""
import json
import os
import re
import subprocess
import threading
from pathlib import Path

# Laender mit eigener WLAN-Regel (ISO 3166). Reihenfolge = Anzeige; Deutschland zuerst.
LAENDER = [
    ("DE", "Deutschland"), ("AT", "Österreich"), ("CH", "Schweiz"), ("LU", "Luxemburg"),
    ("LI", "Liechtenstein"), ("NL", "Niederlande"), ("BE", "Belgien"), ("FR", "Frankreich"),
    ("IT", "Italien"), ("ES", "Spanien"), ("PT", "Portugal"), ("PL", "Polen"),
    ("CZ", "Tschechien"), ("DK", "Dänemark"), ("SE", "Schweden"), ("NO", "Norwegen"),
    ("FI", "Finnland"), ("GB", "Großbritannien"), ("IE", "Irland"), ("US", "USA"),
    ("CA", "Kanada"), ("AU", "Australien"),
]
CODES = {c for c, _ in LAENDER}
LAND_DATEI = Path("/etc/davebox/wlan-land")
LAND_HELFER = "/usr/local/sbin/davebox-wlan-land"
NETZ_AN = "/usr/local/sbin/davebox-netz-an"


def _lauf(befehl, timeout=10):
    try:
        r = subprocess.run(befehl, capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout or "", r.stderr or ""
    except Exception as e:                       # nmcli fehlt, Zeitueberschreitung …
        return 1, "", str(e)


class Teil:
    """Ein Download-Teil im Schritt "Herunterladen". Die Arbeit setzt text und prozent."""
    def __init__(self, tid, name, arbeit):
        self.id, self.name, self.arbeit = tid, name, arbeit
        self.text, self.prozent = "wartet …", 0
        self.fertig, self.fehler, self.laeuft = False, None, False

    def als_dict(self):
        return {"id": self.id, "name": self.name, "text": self.text, "prozent": self.prozent,
                "fertig": self.fertig, "fehler": self.fehler, "laeuft": self.laeuft}


class Laden:
    """Nach dem Netz laedt die Box alles Wichtige nach – nacheinander, mit Fortschritt je Teil.
    teile_bauen() liefert [(id, name, arbeit(teil))]; nach_allem() laeuft am Ende (z. B. Neustart
    nach einem Code-Update)."""
    def __init__(self):
        self.teile, self.gestartet, self.fertig = [], False, False
        self.teile_bauen = lambda: []
        self.nach_allem = lambda: None
        self.sperre = threading.Lock()

    def starten(self):
        with self.sperre:
            if self.gestartet and not self.fertig:
                return
            self.teile = [Teil(*t) for t in self.teile_bauen()]
            self.gestartet, self.fertig = True, False
        threading.Thread(target=self._laufen, daemon=True).start()

    def _laufen(self):
        for t in self.teile:
            t.laeuft, t.text = True, "beginnt …"
            try:
                t.arbeit(t)
            except Exception as e:
                t.fehler = str(e) or "Hat nicht geklappt."
            t.laeuft, t.fertig, t.prozent = False, True, 100
        self.fertig = True
        try:
            self.nach_allem()
        except Exception:
            pass

    def status(self):
        return {"gestartet": self.gestartet, "fertig": self.fertig, "teile": [t.als_dict() for t in self.teile]}


class Ersteinrichtung:
    def __init__(self, attrappe, daten, wlan):
        self.attrappe = attrappe
        self.datei = Path(daten) / "ersteinrichtung.json"
        self.wlan = wlan
        self.laden = Laden()
        self._a_lan = False                      # Attrappe: LAN-Kabel steckt?
        self.pad_gekoppelt = None                # Name des zuletzt von selbst gekoppelten Bluetooth-Gamepads

    # ---------------------------------------------------------- Merker
    def _lesen(self):
        """Merker lesen. Fehlt die Datei: Ersteinrichtung erledigt ({}). Ist sie da, aber kaputt
        (z. B. Strom weg beim Schreiben): lieber den Assistenten zeigen als ihn zu verlieren."""
        if not self.datei.exists():
            return {}
        try:
            d = json.loads(self.datei.read_text(encoding="utf-8"))
            return d if isinstance(d, dict) else {"fertig": False}
        except Exception:
            return {"fertig": False}

    def _schreiben(self, d):
        # atomar und auf die Karte gebracht: Strom weg mittendrin laesst alte ODER neue Datei zurueck
        self.datei.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.datei.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(json.dumps(d, indent=1, ensure_ascii=False))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.datei)
        try:
            fd = os.open(self.datei.parent, os.O_RDONLY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        except OSError:
            pass                                 # Windows: Ordner lassen sich nicht fsyncen

    def merken(self, **werte):
        d = self._lesen()
        d.update(werte)
        self._schreiben(d)

    def offen(self):
        return self._lesen().get("fertig") is False

    # ---------------------------------------------------------- Netz
    def lan(self):
        """Steckt ein LAN-Kabel mit Verbindung?"""
        if self.attrappe:
            return self._a_lan
        _, aus, _ = _lauf(["nmcli", "-t", "-f", "TYPE,STATE", "device"], 5)
        return any(z.split(":")[0] == "ethernet" and z.split(":")[1].startswith("connected")
                   for z in aus.splitlines() if ":" in z)

    def internet(self):
        if self.attrappe:
            return self._a_lan or bool(self.wlan.status().get("ssid"))
        _, aus, _ = _lauf(["nmcli", "networking", "connectivity", "check"], 10)
        return aus.strip() in ("full", "limited")

    def netz(self):
        w = self.wlan.status()
        lan = self.lan()
        return {"lan": lan, "wlan": w, "verbunden": lan or bool(w.get("ssid"))}

    # ---------------------------------------------------------- WLAN-Land
    def land(self):
        if not self.attrappe:
            try:
                c = LAND_DATEI.read_text().strip().upper()
                if re.fullmatch(r"[A-Z]{2}", c):          # auch Laender ausserhalb der Liste (z. B. vom Flasher)
                    return c
            except OSError:
                pass
        return self._lesen().get("land") or "DE"

    def land_setzen(self, land):
        land = (land or "").upper()
        if land not in CODES or not re.fullmatch(r"[A-Z]{2}", land):
            raise RuntimeError("Unbekanntes Land.")
        if not self.attrappe:
            code, _, fehler = _lauf(["sudo", "-n", LAND_HELFER, land], 15)
            if code:
                raise RuntimeError("Das WLAN-Land ließ sich nicht setzen (Rechte fehlen – Einrichtung neu laufen lassen).")
        d = self._lesen()
        d["land"] = land
        self._schreiben(d)
        return self.status()

    # ---------------------------------------------------------- Ablauf
    def status(self):
        return {"offen": self.offen(), "land": self.land(), "laender": LAENDER, "netz": self.netz(),
                "laden": self.laden.status(), "geladen": bool(self._lesen().get("geladen")),
                "schritt": int(self._lesen().get("schritt") or 0), "attrappe": self.attrappe,
                "pad": self.pad_gekoppelt}

    def aktion(self, daten):
        a = daten.get("aktion")
        if a == "land":
            return self.land_setzen(daten.get("land"))
        if a == "fertig":
            d = self._lesen()
            d["fertig"] = True
            self._schreiben(d)
            return self.status()
        if a == "wiederholen":
            d = self._lesen()
            d["fertig"], d["schritt"] = False, 0
            self._schreiben(d)
            return self.status()
        if a == "schritt":                       # Stand merken (ueberlebt Stromausfall und Neustart)
            self.merken(schritt=max(0, min(5, int(daten.get("schritt") or 0))))
            return {"ok": True}
        if a == "laden":                         # Schritt "Herunterladen" starten (laeuft im Hintergrund)
            self.laden.starten()
            return self.status()
        if a == "netz_an":                       # LAN und WLAN sicher einschalten (rfkill, Funk, Land)
            if not self.attrappe:
                _lauf(["sudo", "-n", NETZ_AN, "nach"], 40)
            return self.status()
        if a == "internet":
            return {"internet": self.internet()}
        if a == "lan_attrappe" and self.attrappe:   # nur am PC: LAN-Kabel ein-/ausstecken
            self._a_lan = not self._a_lan
            return self.status()
        raise RuntimeError("Unbekannte Aktion.")
