#!/usr/bin/env python3
"""Dave Box - Server.

Liefert die Oberflaeche (web/) aus und bietet eine kleine JSON-API:
Spieleliste, Spiele starten (DOSBox), USB-Sticks, Lautstaerke, Ausschalten.

Auf dem Raspberry Pi steuert er echte Programme. Auf dem Entwicklungs-PC
(Windows oder DAVEBOX_ATTRAPPE=1) laeuft alles als Attrappe, damit die
Oberflaeche in der Vorschau getestet werden kann.

Start:  python server.py [--port 8642]
"""
import argparse
import hashlib
import re
import json
import os
import shutil
import subprocess
import sys
import threading
import ipaddress
import secrets
import uuid
import time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, parse_qs, unquote

import zertifikate  # noqa: F401  – zuerst: HTTPS auch auf frisch installiertem Windows

import assistent
import netz
import demoszene
import lan
import freunde
import fernwartung
import absturz
import anzeige
import ersteinrichtung
import padbruecke
import ki_helfer
import ki_andere
import ki_installieren
import ki_chat
import handbuch
import scummvm_frei
import eigene as eigene_quelle
import mya
import diablo
import duke
import classicreload
import radio_titel
import jukebox
import soundtrack
import koppeln
import fernsteuern
import uebertragen
import loesungen
import updates
import zuschauen
import zuschau_steuern
import funk
import ki_teilen
from notausgang import Notausgang
from padmaus import PadMaus
import pause

HIER = Path(__file__).resolve().parent
WEB = HIER / "web"
# Desktop-Programm (installierte Dave Box unter Windows/Linux, gestartet von davebox_start.py):
# Spiele laufen echt im Vollbild, KI echt – aber WLAN, Bluetooth, Bildschirm, Ausschalten usw.
# gehoeren dem Betriebssystem und bleiben Attrappe bzw. ausgeblendet.
DESKTOP = os.environ.get("DAVEBOX_DESKTOP") == "1"
# Test-/Entwicklungsserver am PC spielen keine Musik und keine Klaenge (sonst dudelt jede offene
# Testseite). DAVEBOX_STUMM=1 erzwingt Stille (z. B. Test-Installation der Windows-App), =0 erlaubt Ton.
STUMM = os.environ.get("DAVEBOX_STUMM", "1" if sys.platform == "win32" and not DESKTOP else "0") == "1"
ATTRAPPE = DESKTOP or os.environ.get("DAVEBOX_ATTRAPPE") == "1" or sys.platform == "win32"
ENTWICKLUNG = ATTRAPPE and not DESKTOP     # Entwicklungs-PC: Probe-Antworten statt KI, Spiele im Fenster
# Dave OS auf dem Miyoo Mini Plus (Handheld): sonst wie die Attrappe (kein Pi-Zubehoer), aber mit
# echtem DOSBox 0.74-3 (miyoo/dosbox) – Start ueber dessen dosbox_start.sh
MIYOO = os.environ.get("DAVEBOX_MIYOO") == "1"
VOLLBILD = not ENTWICKLUNG
# Netz nur auf dem eigenen Rechner (Entwicklungs-PC). Der Miyoo laeuft zwar als Attrappe, gehoert aber ins
# Heimnetz: LAN-Party und Spiele holen muessen ihn sehen.
NUR_LOKAL = ENTWICKLUNG and not MIYOO

# Datenordner: auf dem Pi /home/dave/davebox, am PC der Ordner dev/
DATEN = Path(os.environ.get("DAVEBOX_DATEN", HIER / "dev" if ATTRAPPE else "/home/dave/davebox"))
SPIELE_JSON = DATEN / "spiele.json"
# Zusatz-Pakete (z.B. der Offline-Uebersetzer ctranslate2/sentencepiece) duerfen im Datenordner liegen
# vorn einreihen: sonst gewinnen Debians aeltere Pakete (z. B. typing_extensions ohne "Sentinel")
# und "anthropic" laesst sich nicht laden
if (DATEN / "pylibs").is_dir():
    sys.path.insert(1, str(DATEN / "pylibs"))
LAUFWERK_D = DATEN / "laufwerk_d"      # entspricht D: des alten DOS-PCs
LAUFWERK_C = DATEN / "laufwerk_c"      # kleines C: fuer DOS-Werkzeuge
CD_ORDNER = DATEN / "cd"
DISKETTEN = DATEN / "disketten"
LAUFWERKE = DATEN / "laufwerke"       # je neues Spiel ein eigenes C:
ARBEIT = DATEN / "arbeit"
INSTALLQ = DATEN / "installquellen"   # Installationsdateien, beim Installieren als A: eingelegt
EINGANG = Path(os.environ.get("DAVEBOX_EINGANG", HIER.parent / "Spiele" if ENTWICKLUNG else DATEN / "eingang"))
ICONS = DATEN / "icons"
SCUMMVM_SPIELE = DATEN / "scummvm"     # je ScummVM-Spiel ein Ordner (z.B. Löwenzahn)
DIABLO_SPIELE = DATEN / "devilutionx"  # Spieldaten (MPQ) fuer Diablo/Hellfire, je Spiel ein Ordner
SPIELSTAENDE = DATEN / "spielstaende"
WINDOWS_C = DATEN / "windows"        # gemeinsames C: mit Windows 3.11 fuer alle Windows-Spiele
WINDOWS_QUELLE = INSTALLQ / "_windows"
USB_WURZEL = Path("/media/davebox")


def lade_spiele():
    try:
        with open(SPIELE_JSON, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return []


def speichere_spiele(spiele):
    tmp = SPIELE_JSON.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(spiele, f, ensure_ascii=False, indent=2)
    os.replace(tmp, SPIELE_JSON)


def dos_name(text):
    """Macht aus einem Namen einen 8-Zeichen-DOS-Ordnernamen."""
    erlaubt = "".join(c for c in text.upper() if c.isascii() and c.isalnum())
    return (erlaubt or "SPIEL")[:8]


# ---------------------------------------------------------------- DOSBox

class Spielstarter:
    """Startet genau ein Spiel gleichzeitig und merkt sich, was laeuft."""

    def __init__(self):
        self.prozess = None
        self.laeuft = None          # {"id":..., "name":..., "seit":...}
        self.sperre = threading.Lock()
        self.notausgang = Notausgang(self.notbeenden, self._cd_gewechselt, self._cd_naechste, self.pause_umschalten,
                                     self.tastatur_oeffnen)
        self.padmaus = PadMaus()    # Gamepad steuert die Maus (DOS-/Windows-Spiele mit Maus)
        self.letzte_meldung = None  # wird einmal an die Oberflaeche gemeldet
        self.auswurf = None         # nach Spielende einmal melden: CD ausgeworfen / Stick frei
        self.absturz = None         # Spiel gleich nach dem Start abgebrochen: einmal melden (mit Grund)
        self.notaus_zeit = 0        # wann zuletzt der Notausgang benutzt wurde

    def _ende(self, von_selbst=False):
        """Spiel ist vorbei: CD 'auswerfen' und melden (Prozess ist weg = Abbilder sind frei).
        von_selbst: DOSBox hat sich selbst beendet (nicht ueber "Spiel beenden"/Notausgang)."""
        l = self.laeuft
        self.laeuft = None
        LAN.schliessen()
        FREIGABE.stoppen()
        if l:
            jetzt = time.time()
            dauer = jetzt - l.get("seit", jetzt) - l.get("pause_summe", 0) - \
                (jetzt - l["pausiert"] if l.get("pausiert") else 0)
            if l.get("modus") == "spiel":
                spielzeit_merken(l.get("id"), dauer)
            if von_selbst and l.get("schirm") and l.get("modus") == "spiel" and dauer < absturz.KURZ:
                self.absturz = absturz_bericht(l, dauer)
        if l and (l.get("cds") or l.get("stick") or l.get("disketten")):
            cd = l["cds"][l["cd_reihe"][l["cd_pos"]]] if l.get("cds") else None
            disk = l["disketten"][l["disk_pos"]] if l.get("disketten") else None
            self.auswurf = {"cd": cd, "diskette": disk, "stick": l.get("stick"), "name": l.get("name")}

    def status(self):
        with self.sperre:
            if self.prozess is not None and self.prozess.poll() is not None:
                self.prozess = None
                self._ende(von_selbst=True)
            if SIMULIERT and self.laeuft and not self.laeuft.get("pausiert") and time.time() > self.laeuft.get("ende", 0):
                self._ende()
            if self.laeuft is None:
                self.notausgang.stop()
                self.padmaus.stop()
            return self.laeuft

    def meldung_abholen(self):
        m, self.letzte_meldung = self.letzte_meldung, None
        return m

    def auswurf_abholen(self):
        a, self.auswurf = self.auswurf, None
        return a

    def absturz_abholen(self):
        a, self.absturz = self.absturz, None
        return a

    # ---------------------------------------------------------- CD-Wechsel
    def _weiterzaehlen(self, l, schritte):
        """DOSBox wechselt mit jedem Strg+F4 CD und Diskette um eins weiter – beides mitzaehlen."""
        jetzt = time.time()
        if l.get("cds") and len(l["cds"]) > 1 and schritte % len(l["cds"]):
            l["cd_pos"] = (l["cd_pos"] + schritte) % len(l["cds"])
            l["cd_wechsel"] = jetzt
        if l.get("disketten") and len(l["disketten"]) > 1 and schritte % len(l["disketten"]):
            l["disk_pos"] = (l["disk_pos"] + schritte) % len(l["disketten"])
            l["disk_wechsel"] = jetzt

    def _cd_gewechselt(self):
        """Strg+F4 auf der Tastatur: DOSBox hat selbst gewechselt, wir zaehlen mit."""
        l = self.laeuft
        if l:
            self._weiterzaehlen(l, 1)

    def _cd_naechste(self):
        """Gamepad Select + R1: naechste CD (oder Diskette, wenn das Spiel keine CDs hat)."""
        l = self.laeuft
        if l and l.get("cds") and len(l["cds"]) > 1:
            self.cd_wechseln(l["cd_reihe"][(l["cd_pos"] + 1) % len(l["cds"])])
        elif l and l.get("disketten") and len(l["disketten"]) > 1:
            self.diskette_wechseln((l["disk_pos"] + 1) % len(l["disketten"]))

    def _strg_f4(self, l, schritte, was):
        if schritte and not SIMULIERT:
            if not self.notausgang.strg_f4(schritte):
                raise RuntimeError(f"Die {was} ließ sich nicht wechseln. Im Spiel geht es auch mit Strg + F4.")
        self._weiterzaehlen(l, schritte)

    def diskette_wechseln(self, nr):
        """Legt Diskette nr ein (DOSBox: Strg+F4 schaltet reihum 1 -> 2 -> 3 -> 1)."""
        l = self.laeuft
        if not l or not l.get("disketten"):
            raise RuntimeError("Gerade ist keine Diskette eingelegt.")
        n = len(l["disketten"])
        if not 0 <= int(nr) < n:
            raise RuntimeError("Diese Diskette gibt es nicht.")
        schritte = (int(nr) - l["disk_pos"]) % n
        self._strg_f4(l, schritte, "Diskette")
        l["disk_pos"] = int(nr)
        l["disk_wechsel"] = time.time()
        return l

    def cd_wechseln(self, nr):
        """Legt CD nr (Index in eintrag["cds"]) ein, indem DOSBox oft genug Strg+F4 bekommt."""
        l = self.laeuft
        if not l or not l.get("cds"):
            raise RuntimeError("Gerade ist keine CD eingelegt.")
        n = len(l["cds"])
        if not 0 <= int(nr) < n:
            raise RuntimeError("Diese CD gibt es nicht.")
        ziel = l["cd_reihe"].index(int(nr))
        schritte = (ziel - l["cd_pos"]) % n
        self._strg_f4(l, schritte, "CD")
        l["cd_pos"] = ziel
        l["cd_wechsel"] = time.time()
        return l

    # ---------------------------------------------------------- Pause
    def pausieren(self):
        """Spiel einfrieren und Fenster wegschieben: die Oberflaeche ist zu sehen
        (Handbuch, Downloads). Ein anderes Spiel kann solange nicht starten."""
        with self.sperre:
            l = self.laeuft
            if not l or l.get("pausiert"):
                return l
            self.padmaus.stop()
            if self.prozess is not None:
                pause.fenster_weg(self.prozess.pid)
                time.sleep(0.15)                         # Fenster erst minimieren, dann einfrieren
                pause.anhalten(self.prozess.pid)
            l["pausiert"] = time.time()
            return l

    def weiterspielen(self):
        with self.sperre:
            l = self.laeuft
            if not l or not l.get("pausiert"):
                return l
            if SIMULIERT and l.get("ende"):
                l["ende"] += time.time() - l["pausiert"]  # Vorschau: die Pause zaehlt nicht mit
            l["pause_summe"] = l.get("pause_summe", 0) + time.time() - l["pausiert"]   # zaehlt nicht als Spielzeit
            l.pop("pausiert", None)
            if self.prozess is not None:
                pause.fortsetzen(self.prozess.pid)
                pause.fenster_her(self.prozess.pid)
            if l.get("padmaus"):
                self.padmaus.start()
            return l

    # ---------------------------------------------------------- Bildschirmtastatur im Spiel
    def tastatur_oeffnen(self):
        """Gamepad Select + X (oder Knopf in der Pause): Spiel anhalten, die Oberflaeche zeigt die Tastatur."""
        l = self.laeuft
        if not l or l.get("ki"):
            return l
        l["tastatur"] = time.time()                      # erst merken, dann anhalten (die Oberflaeche sieht beides zusammen)
        return self.pausieren()

    def tastatur_senden(self, text="", taste=None, enter=False):
        """Weiterspielen und den Text (und danach eine Sondertaste oder Enter) als echte Tastendruecke schicken."""
        l = self.laeuft
        if not l:
            raise RuntimeError("Es läuft kein Spiel.")
        text = str(text or "")[:200]
        folge = [("zeichen", c) for c in text if c.isprintable()]
        erlaubt = set(Notausgang._VK) - {"strg", "alt", "umschalt"}
        if taste:
            if taste not in erlaubt:
                raise RuntimeError("Unbekannte Taste.")
            folge.append(("kombi", [taste]))
        elif enter:
            folge.append(("kombi", ["enter"]))
        l.pop("tastatur", None)
        self.weiterspielen()
        if not folge or self.prozess is None:
            return {"ok": True, "gesendet": 0}
        time.sleep(0.6)                                  # das Spiel muss erst wieder vorne sein und laufen
        ok = self.notausgang.tasten(folge)
        if not ok:
            raise RuntimeError("Die Tasten ließen sich nicht ans Spiel schicken.")
        return {"ok": True, "gesendet": len(folge)}

    def tastatur_zu(self):
        """Tastatur ohne Senden schliessen: einfach weiterspielen."""
        if self.laeuft:
            self.laeuft.pop("tastatur", None)
        return self.weiterspielen()

    def pause_umschalten(self):
        """Pause-Taste (Pause/F11, Gamepad Select + Y oder Home)."""
        l = self.laeuft
        if l and l.get("pausiert"):
            self.weiterspielen()
        elif l:
            self.pausieren()

    def beenden(self):
        """Beendet das laufende Spiel: erst freundlich, nach 3 s hart."""
        self.notausgang.stop()
        self.padmaus.stop()
        with self.sperre:
            p = self.prozess
            if p is not None and self.laeuft and self.laeuft.get("pausiert"):
                pause.fortsetzen(p.pid)                  # eingefroren laesst er sich nicht beenden
            self.prozess = None
            self._ende()
        if p is not None and p.poll() is None:
            p.terminate()
            try:
                p.wait(timeout=3)
            except subprocess.TimeoutExpired:
                p.kill()

    def notbeenden(self):
        name = (self.laeuft or {}).get("name", "Das Spiel")
        self.notaus_zeit = time.time()      # die KI-Installation hoert dann auch auf
        self.beenden()
        self.letzte_meldung = f"{name} wurde mit dem Notausgang beendet."

    def starte(self, eintrag, befehl, mounts_extra=None, desktop=False, lan_rolle=None, fern=None):
        """desktop=True (nur Windows-Spiele): Windows mit Programm-Manager starten und
        befehl darin ausfuehren (fuer Installationsprogramme). Sonst ist das Spiel
        selbst die Windows-Oberflaeche und Windows endet mit dem Spiel."""
        if self.status():
            l = self.laeuft or {}
            raise RuntimeError(f"„{l.get('name', 'Ein Spiel')}“ ist nur pausiert. Bitte erst weiterspielen oder beenden."
                               if l.get("pausiert") else "Es läuft schon ein Spiel.")
        if eintrag.get("engine") == "scummvm":
            return self._starte_scummvm(eintrag)
        if eintrag.get("engine") == "devilutionx":
            return self._starte_devilutionx(eintrag)
        # Duke Nukem 3D: egal woher installiert – mit EDuke32 statt DOSBox (flüssig, auch auf dem Miyoo)
        if not eintrag.get("windows") and eintrag.get("c_ordner") and befehl == eintrag.get("start") \
                and not (mounts_extra or lan_rolle or fern or desktop) and eintrag.get("status") != "installieren" \
                and einstellungen().get("eduke32", True):
            grp = duke.grp_finden(c_wurzel(eintrag))
            prog = duke.programm(programm_suchen) if grp else None
            if prog:
                return self._starte_eduke32(eintrag, prog, grp)
        if eintrag.get("windows"):
            if not windows_bereit():
                raise RuntimeError("Für dieses Spiel braucht die Dave Box Windows 3.11. "
                                   "Bitte zuerst im Dave-Menü „Windows 3.11 einrichten“ wählen.")
            if desktop:
                windows_shell("progman.exe")
            else:
                windows_shell(befehl)
                befehl = None
        if MIYOO:
            miyoo_dateien_pruefen(eintrag)
        # Die passende CD zuerst einlegen, die anderen dahinter (Strg+F4 wechselt reihum)
        cds = eintrag.get("cds") or []
        infos = cd_infos(eintrag) if cds else []
        start = start_cd(eintrag, befehl, infos) if cds else 0
        reihe = list(range(start, len(cds))) + list(range(0, start))
        laufend = dict(eintrag, cds=[cds[i] for i in reihe]) if cds else dict(eintrag)
        if lan_rolle:
            laufend["_lan"] = lan_rolle
        # DOS-Spiele: nach dem Spiel den Textbildschirm sichern (fuer die Absturz-Meldung)
        dos = not (eintrag.get("windows") or eintrag.get("windows_setup"))
        schirm = absturz.schirm_ordner(DATEN / "schirm") if dos and not SIMULIERT and not fern else None
        conf = baue_dosbox_conf(laufend, befehl, mounts_extra, schirm=schirm, fern=fern)
        if MIYOO:
            conf = conf_fuer_miyoo(conf)
        soundkarte_angleichen(eintrag)
        stick = any(str(o).startswith(u["pfad"]) for o in (mounts_extra or {}).values() for u in usb_sticks())
        with self.sperre:
            self.auswurf = None
            self.laeuft = {"id": eintrag.get("id"), "name": eintrag.get("name"), "seit": time.time(),
                           "cds": [i["titel"] for i in infos], "cd_rollen": [i["rolle"] for i in infos],
                           "cd_reihe": reihe, "cd_pos": 0, "stick": stick,
                           "disketten": [f"Diskette {i + 1}" for i in range(len(eintrag["disketten"]))]
                           if braucht_disketten(eintrag) and not (eintrag.get("installquelle") and eintrag.get("status") == "installieren")
                           else [],
                           "disk_pos": 0,
                           # "spiel" = das Spiel selbst (nicht Setup/Installation): nur das zaehlt als Spielzeit
                           "modus": "spiel" if befehl and befehl == eintrag.get("start") and
                           eintrag.get("status") != "installieren" and not str(eintrag.get("id", "")).startswith("_")
                           else "anderes",
                           "schirm": str(schirm) if schirm else None}
            if lan_rolle:
                self.laeuft["lan"] = lan_rolle
            if fern:
                self.laeuft["ki"] = True        # die KI bedient diese DOSBox (KI installiert für mich)
            pfad = DATEN / "letzte.conf"
            pfad.write_text(conf, encoding="utf-8")
            if SIMULIERT:
                # Ohne DOSBox "laeuft" das Spiel in der Vorschau 8 Sekunden.
                self.laeuft["ende"] = time.time() + 8
            else:
                log = open(DATEN / "dosbox.log", "w", encoding="utf-8", errors="replace")
                befehl_dosbox = (["sh", dosbox_programm(), str(pfad)] if MIYOO else
                                 [dosbox_programm(), "-noprimaryconf", "-nolocalconf", "-conf", str(pfad)])
                # Miyoo: Maus-Spiele bekommen den Mausmodus von DOSBox (Steuerkreuz = Mauszeiger, A/B = Tasten)
                umgebung = None
                if MIYOO:   # Pause-Menü (Select + Menü) braucht Spiel und Sprache (Handbuch, Texte)
                    umgebung = dict(os.environ, DAVEOS_SPIEL=str(eintrag.get("id", "")),
                                    DAVEOS_EN="1" if einstellungen().get("sprache") == "en" else "0")
                    if braucht_padmaus(eintrag):
                        umgebung["DAVEOS_MAUS"] = "1"
                self.prozess = subprocess.Popen(befehl_dosbox, stdout=log, stderr=subprocess.STDOUT, cwd=str(DATEN),
                                                env=umgebung)
        self.notausgang.start(self.prozess.pid if self.prozess else None)
        if braucht_padmaus(eintrag) and not SIMULIERT and not MIYOO:
            # ScummVM macht das selbst (--joystick); DOSBox bekommt dafuer joysticktype=none
            self.padmaus.start()
            self.laeuft["padmaus"] = True

    def _starte_scummvm(self, eintrag):
        prog = scummvm_programm()
        if not prog:
            raise RuntimeError("ScummVM fehlt in dieser Dave Box.")
        ordner = SCUMMVM_SPIELE / eintrag["s_ordner"]
        if not ordner.exists():
            raise RuntimeError("Die Spieldateien fehlen.")
        spielstand = SPIELSTAENDE / eintrag["id"]
        spielstand.mkdir(parents=True, exist_ok=True)
        befehl = [prog, f"--config={scummvm_ini()}", f"--path={ordner}", f"--savepath={spielstand}",
                  "--fullscreen" if VOLLBILD else "--no-fullscreen", "--joystick=0",
                  eintrag["scummvm_id"].split(":")[-1]]
        if MIYOO:   # Bildschirm, Tasten und Maus regelt die Miyoo-Fassung selbst
            befehl = ["sh", prog] + [b for b in befehl[1:-1] if b not in ("--fullscreen", "--no-fullscreen", "--joystick=0")]
            befehl.append(eintrag["scummvm_id"])   # ScummVM 2.9 will „engine:spiel“ (z. B. sword1:sword1)
        with self.sperre:
            self.laeuft = {"id": eintrag.get("id"), "name": eintrag.get("name"), "seit": time.time(), "modus": "spiel"}
            log = open(DATEN / "scummvm.log", "w", encoding="utf-8", errors="replace")
            self.prozess = subprocess.Popen(befehl, stdout=log, stderr=subprocess.STDOUT, cwd=str(DATEN))
        self.notausgang.start()


    def _starte_eduke32(self, eintrag, prog, grp):
        spielordner = SPIELSTAENDE / eintrag["id"] / "eduke32"   # Einstellungen + Spielstände
        spielordner.mkdir(parents=True, exist_ok=True)
        cfg = spielordner / "eduke32.cfg"
        if not MIYOO and not cfg.exists():                       # Grundeinstellung: Vollbild, Fensterauflösung
            cfg.write_text("[Screen Setup]\n"
                           f"ScreenMode = {1 if VOLLBILD else 0}\n"
                           "ScreenWidth = 1280\nScreenHeight = 720\nScreenBPP = 32\n", encoding="utf-8")
        befehl = duke.befehl(prog, grp, spielordner)
        with self.sperre:
            self.laeuft = {"id": eintrag.get("id"), "name": eintrag.get("name"), "seit": time.time(), "modus": "spiel",
                           "engine": "eduke32"}
            log = open(DATEN / "eduke32.log", "w", encoding="utf-8", errors="replace")
            self.prozess = subprocess.Popen(befehl, stdout=log, stderr=subprocess.STDOUT, cwd=str(spielordner))
        self.notausgang.start()

    def _starte_devilutionx(self, eintrag):
        prog = diablo.programm(DATEN, programm_suchen)
        if not prog:
            raise RuntimeError("DevilutionX (spielt Diablo) fehlt noch. Unter Windows lädt die Dave Box es beim "
                               "Hinzufügen von Diablo; auf dem Pi kommt es mit dem nächsten Update.")
        ordner = DIABLO_SPIELE / eintrag["d_ordner"]
        if not ordner.exists():
            raise RuntimeError("Die Spieldaten fehlen.")
        spielstand = SPIELSTAENDE / eintrag["id"]
        spielstand.mkdir(parents=True, exist_ok=True)
        konfig = diablo.konfig_anlegen(DATEN / "devilutionx-einstellungen", VOLLBILD)
        befehl = diablo.befehl(prog, ordner, spielstand, konfig, eintrag.get("diablo_art", "diablo"),
                               einstellungen().get("sprache") or "de")
        if MIYOO:   # Startskript (Ton, Takt, losgelöst); Bild und Tasten regelt die Miyoo-Fassung
            befehl = ["sh"] + befehl
        with self.sperre:
            self.laeuft = {"id": eintrag.get("id"), "name": eintrag.get("name"), "seit": time.time(), "modus": "spiel"}
            log = open(DATEN / "devilutionx.log", "w", encoding="utf-8", errors="replace")
            self.prozess = subprocess.Popen(befehl, stdout=log, stderr=subprocess.STDOUT, cwd=str(Path(prog).parent))
        self.notausgang.start()


# ---------------------------------------------------------------- ScummVM
# Zweite Engine neben DOSBox: spielt Director-Spiele wie Löwenzahn (ohne Windows)
# und alle anderen Spiele, die ScummVM kennt (Monkey Island, Indiana Jones ...).

DIRECTOR_ENDUNGEN = (".dxr", ".dir", ".dcr", ".cxt", ".cst", ".cct")


def scummvm_programm():
    if MIYOO:   # offizielle Miyoo-Mini-Fassung, gestartet über ein Skript (Ton, Takt, losgelöst)
        skript = HIER.parent / "scummvm" / "scummvm_start.sh"
        return str(skript) if skript.exists() else None
    mitgeliefert = HIER / "scummvm" / ("windows/scummvm.exe" if sys.platform == "win32" else "linux/scummvm")
    if mitgeliefert.exists():
        return str(mitgeliefert)
    return programm_suchen("scummvm")


# Debian legt Spiele-Programme (scummvm, dosbox) nach /usr/games – das steht nicht im Suchpfad des
# Dienstes davebox.service. Deshalb dort zusaetzlich nachsehen.
SUCHPFAD_EXTRA = os.pathsep.join(["/usr/games", "/usr/local/games"]) if sys.platform != "win32" else ""


def programm_suchen(name):
    pfad = os.environ.get("PATH", "") + (os.pathsep + SUCHPFAD_EXTRA if SUCHPFAD_EXTRA else "")
    return shutil.which(name, path=pfad)


def scummvm_ini():
    """Grundeinstellungen der Dave Box fuer ScummVM (einmal anlegen)."""
    ini = DATEN / "scummvm.ini"
    if not ini.exists():
        ini.write_text("[scummvm]\n"
                       "gui_language=de\n"
                       "enable_unsupported_game_warning=false\n"
                       "confirm_exit=false\n"
                       "gui_return_to_launcher_at_exit=false\n"
                       "subtitles=true\n"
                       "aspect_ratio=true\n"
                       "stretch_mode=fit\n", encoding="utf-8")
    return ini


def scummvm_erkennen(ordner):
    """Fragt ScummVM, ob es das Spiel im Ordner kennt. -> {id, titel, unbekannt} oder None"""
    prog = scummvm_programm()
    if not prog:
        return None
    # Zweiter Versuch mit schlanker Umgebung: ScummVM ist unter Windows schon mit
    # einer Heap-Beschaedigung (0xC0000374) abgestuerzt, wenn es aus dem Server heraus lief.
    schlank = {k: v for k, v in os.environ.items()
               if k.upper() in ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "USERPROFILE", "APPDATA",
                                "LOCALAPPDATA", "HOME", "LANG", "XDG_RUNTIME_DIR", "COMSPEC", "SYSTEMDRIVE")}
    for nr, umgebung in enumerate((None, schlank)):
        try:
            r = subprocess.run([prog, f"--config={DATEN / 'scummvm-erkennung.ini'}", "--detect", f"--path={ordner}"],
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180,
                               stdin=subprocess.DEVNULL, env=umgebung)
        except Exception:
            return None
        for zeile in r.stdout.splitlines():
            m = re.match(r"^(\w+:[\w\-]+)\s{2,}(.+?)\s{2,}\S", zeile)
            if m:
                if nr:
                    print("ScummVM-Erkennung klappte erst mit schlanker Umgebung", file=sys.stderr, flush=True)
                return {"id": m.group(1), "titel": m.group(2).strip(), "unbekannt": "unknown game variant" in r.stdout}
        print(f"ScummVM kennt {ordner} nicht (Versuch {nr + 1}, Code {r.returncode}): {(r.stdout + r.stderr)[-300:]}",
              file=sys.stderr, flush=True)
        if r.returncode == 0:
            break                  # sauber gelaufen, kennt das Spiel nur nicht
    return None


def natuerlich(name):
    """Sortierschluessel mit Zahlen als Zahlen: 'Disc 2' vor 'Disc 10'."""
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", name.lower())]


def scummvm_name(titel):
    """'Löwenzahn 1 (Windows/German)' -> 'Löwenzahn 1'"""
    return re.sub(r"\s*\([^)]*\)\s*$", "", titel).strip() or titel


def _namen_passen(a, b):
    """Haben zwei Spielnamen ein gemeinsames Wort (ab 4 Buchstaben)?"""
    wa = {w for w in re.findall(r"\w+", a.lower()) if len(w) >= 4}
    wb = {w for w in re.findall(r"\w+", b.lower()) if len(w) >= 4}
    return bool(wa & wb)


def diablo_pruefen(r, a):
    """Diablo/Hellfire-Spieldaten (MPQ) dabei? Dann spielt DevilutionX statt DOSBox/ScummVM."""
    a.text = "Suche Diablo-Spieldaten …"
    try:
        diablo.pruefen(r)
    except Exception as e:
        print("Diablo-Prüfung fehlgeschlagen:", e, file=sys.stderr, flush=True)
        return
    if r.get("diablo") and r.get("scummvm"):
        if r["scummvm"].get("ordner") and Path(r["scummvm"]["ordner"]) != Path(r.get("dateien_ordner") or ""):
            shutil.rmtree(r["scummvm"]["ordner"], ignore_errors=True)
        r.pop("scummvm", None)


def scummvm_pruefen(r, ordner, a):
    """Ergaenzt das Pruefergebnis, wenn ScummVM das Spiel kennt.
    Gefragt wird bei JEDER Quelle – Ordner, Archiv, CD, Disketten –, denn ScummVM spielt viele
    DOS-Klassiker (Monkey Island, Indiana Jones, Sierra-Spiele ...) besser als DOSBox."""
    a.text = "Frage ScummVM …"
    sv, quelle_sv = None, None
    # 1. Ordner/Archiv: direkt fragen
    if r["dateien_ordner"]:
        quelle_sv = Path(r["dateien_ordner"])
        sv = scummvm_erkennen(quelle_sv)
    # 2. CD: erst ein schnelles Skelett fragen, nur bei Treffer die ganze CD auspacken
    if not sv and r["cds"]:
        skelett = ordner / "cd-skelett"
        try:
            assistent.iso_skelett(r["cds"][0], skelett)
            sv = scummvm_erkennen(skelett) if any(skelett.iterdir()) else None
        except Exception as e:
            print("CD-Skelett fehlgeschlagen:", e, file=sys.stderr, flush=True)
        shutil.rmtree(skelett, ignore_errors=True)
        if sv:
            a.text = "Lese die CD für ScummVM …"
            quelle_sv = ordner / "cd"
            assistent.iso_auspacken(r["cds"][0], quelle_sv,
                                    lambda p: setattr(a, "prozent", 25 + p * 60 // 100))
            sv2 = scummvm_erkennen(quelle_sv)      # mit den echten Dateien bestaetigen
            if not sv2:
                shutil.rmtree(quelle_sv, ignore_errors=True)
            sv = sv2
    # 3. Disketten: alle in einen Ordner auspacken (sind klein) und fragen
    if not sv and r["disketten"]:
        quelle_sv = ordner / "disketten"
        try:
            for d in r["disketten"]:
                assistent.fat12_auspacken(d, quelle_sv)
            sv = scummvm_erkennen(quelle_sv)
        except Exception as e:
            print("Disketten auspacken fehlgeschlagen:", e, file=sys.stderr, flush=True)
        if not sv:
            shutil.rmtree(quelle_sv, ignore_errors=True)
    if not sv:
        return
    if sv["unbekannt"] and r.get("start") and not _namen_passen(scummvm_name(sv["titel"]), r.get("name") or ""):
        # unsichere Erkennung, die nicht zum Spiel passt (z. B. Duke Nukem II -> „Origin Systems
        # Product Catalog“): lieber DOSBox mit dem gefundenen Startprogramm
        print(f"ScummVM-Vermutung „{sv['titel']}“ passt nicht zu „{r.get('name')}“ – bleibe bei DOSBox",
              file=sys.stderr, flush=True)
        if quelle_sv and quelle_sv != Path(r["dateien_ordner"] or ""):
            shutil.rmtree(quelle_sv, ignore_errors=True)
        return
    sv["ordner"] = str(quelle_sv)
    r["scummvm"] = sv
    r["name"] = scummvm_name(sv["titel"])
    r["empfehlung"] = "scummvm"
    r["hinweise"] = [h for h in r["hinweise"] if "Windows-Spiel" not in h and "installiert werden" not in h]
    r["hinweise"].insert(0, f"Erkannt: {sv['titel']}. Läuft mit ScummVM – ohne Windows und ohne Installation.")
    if sv["unbekannt"]:
        r["hinweise"].insert(1, "ScummVM kennt diese Ausgabe noch nicht genau. Es kann sein, dass sie (noch) nicht startet.")


# Dateien, die auf jeder CD gleich heissen, aber verschieden sind: ScummVM erwartet sie
# nummeriert (SPEECH.CLU von CD 1 -> SPEECH1.CLU, von CD 2 -> SPEECH2.CLU; Baphomets Fluch u.a.)
JE_CD_NUMMERIERT = re.compile(r"^(speech|music)\.(clu|clf|clv|cl3|tab|dat|inf|lis)$", re.I)


def scummvm_cds_zusammenfuehren(ziel, weitere_cds, arbeit_ordner, a=None):
    """Packt CD 2, 3 ... eines ScummVM-Spiels aus und legt sie zu CD 1 in den Spielordner.
    Neue Dateien kommen dazu; was es schon gleich gibt, bleibt; Sprach-/Musikdateien, die auf
    jeder CD anders sind, werden nach CD nummeriert. Gibt die Anzahl neuer Dateien zurueck."""
    ziel, neu = Path(ziel), 0
    for nr, cd in enumerate(weitere_cds, start=2):
        tmp = Path(arbeit_ordner) / f"cd{nr}"
        if a:
            a.text = f"Lese CD {nr} für ScummVM …"
        shutil.rmtree(tmp, ignore_errors=True)
        assistent.iso_auspacken(cd, tmp, (lambda p: setattr(a, "prozent", min(99, 60 + p * 35 // 100))) if a else (lambda p: None))
        for datei in sorted(p for p in tmp.rglob("*") if p.is_file()):
            rel = datei.relative_to(tmp)
            # Ordner der CD 1 mit gleicher Schreibweise wiederverwenden (SMACKSHI vs smackshi)
            teile, ort = list(rel.parts), ziel
            for t in teile[:-1]:
                da = next((d for d in ort.iterdir() if d.is_dir() and d.name.lower() == t.lower()), None) if ort.is_dir() else None
                ort = da or ort / t
            vorhanden = next((f for f in ort.iterdir() if f.is_file() and f.name.lower() == datei.name.lower()), None) \
                if ort.is_dir() else None
            if vorhanden is None:
                ort.mkdir(parents=True, exist_ok=True)
                shutil.move(str(datei), str(ort / datei.name))
                neu += 1
                continue
            if vorhanden.stat().st_size == datei.stat().st_size or not JE_CD_NUMMERIERT.match(datei.name):
                continue          # gleiche Datei (oder unwichtig): die von CD 1 behalten
            m = JE_CD_NUMMERIERT.match(datei.name)
            erste = ort / f"{m.group(1)}1.{m.group(2)}".upper()
            if not erste.exists():
                vorhanden.rename(erste)                       # SPEECH.CLU (CD 1) -> SPEECH1.CLU
            shutil.move(str(datei), str(ort / f"{m.group(1)}{nr}.{m.group(2)}".upper()))
            neu += 1
        shutil.rmtree(tmp, ignore_errors=True)
    # Nur eine CD hatte die Datei? Dann bleibt sie, wie sie ist.
    return neu


def dosbox_programm():
    """Die Dave Box bringt ihr eigenes DOSBox Staging mit (Ordner dosbox/)."""
    if MIYOO:
        start = HIER.parent / "dosbox" / "dosbox_start.sh"
        return str(start) if start.exists() else None
    mitgeliefert = HIER / "dosbox" / ("windows/dosbox.exe" if sys.platform == "win32" else "linux/dosbox")
    if mitgeliefert.exists():
        return str(mitgeliefert)
    for name in ("dosbox-staging", "dosbox"):
        p = programm_suchen(name)
        if p:
            return p
    return None


# ---------------------------------------------------------------- CDs

def cd_infos(eintrag):
    """Name und Inhalt jeder CD eines Spiels (wird einmal ermittelt und gemerkt)."""
    cds = eintrag.get("cds") or []
    infos = eintrag.get("cd_info")
    if infos and len(infos) == len(cds):
        return infos
    infos = [assistent.cd_info(CD_ORDNER / c, i + 1) for i, c in enumerate(cds)]
    if eintrag.get("id") and eintrag["id"] != "direkt":
        spiele = lade_spiele()
        for s in spiele:
            if s["id"] == eintrag["id"]:
                s["cd_info"] = infos
                speichere_spiele(spiele)
                break
        eintrag["cd_info"] = infos
    return infos


def start_cd(eintrag, befehl, infos):
    """Welche CD liegt beim Start im Laufwerk?
    Installationsprogramm von der CD -> die CD, auf der es liegt. Sonst die in „Bearbeiten“
    gewaehlte CD, sonst CD 1."""
    if (eintrag.get("laufwerk") == "D" and befehl and not eintrag.get("ordner")) or eintrag.get("status") == "installieren":
        name = (befehl or "").upper()
        for i, info in enumerate(infos):
            if info.get("installer") == name:
                return i
        for i, info in enumerate(infos):
            if info.get("rolle") == "installation":
                return i
    nr = eintrag.get("start_cd")
    return nr if isinstance(nr, int) and 0 <= nr < len(infos) else 0


# Am PC: echtes DOSBox (im Fenster), sonst nur simuliert
ECHTES_DOSBOX = dosbox_programm() is not None
SIMULIERT = ATTRAPPE and not ECHTES_DOSBOX


TEMPO = {"xt": "300", "langsam": "3000", "286": "8000", "386": "20000", "486": "60000", "pentium": "max"}
# Spiele, die bei voller Geschwindigkeit haengen oder viel zu schnell laufen (Lemmings friert nach der
# Auswahl am Anfang ein und laeuft nur weiter, wenn DOSBox den Fokus verliert). Gilt, solange man das
# Tempo nicht selbst einstellt.
TEMPO_BEKANNT = [(re.compile(r"lemming", re.I), "386", "friert bei voller Geschwindigkeit ein")]
try:                                   # recherchierte Liste (tempo_daten.py): welches Spiel welche CPU braucht
    import tempo_daten
    _liste = []
    for _m, _stufe, _grund in tempo_daten.SPIELE:
        try:
            if _stufe in TEMPO:
                _liste.append((re.compile(_m, re.I), _stufe, _grund))
        except re.error:
            pass                       # ein kaputter Eintrag soll den Rest nicht verhindern
    TEMPO_BEKANNT = _liste + TEMPO_BEKANNT
except Exception as _e:                # fehlt oder kaputt: dann nur die eingebauten Vorgaben
    print("Tempo-Liste:", _e, flush=True)


def tempo_von(eintrag):
    """Tempo eines Spiels: selbst gewaehlt > Liste (tempo_daten.py) > vor 1989: 386er > eingetragen > Pentium."""
    if not eintrag.get("tempo") and eintrag.get("zyklen"):
        return ""                      # eigene Zyklen (cpu_cycles) – baue_dosbox_conf nimmt dann „zyklen“
    tempo = eintrag.get("tempo") or "pentium"
    if not eintrag.get("tempo_gewaehlt") and tempo == "pentium":
        name = eintrag.get("name", "")
        for muster, vorgabe, _grund in TEMPO_BEKANNT:
            if muster.search(name):
                return vorgabe
        # Nicht in der Liste, aber sehr alt: vorsichtshalber gebremst – alte Spiele messen die Zeit oft
        # noch an der CPU (Recherche Vogons-Liste: bis ~1989 meist hoechstens 386er-Tempo)
        jahr = str(eintrag.get("jahr") or "")[:4]
        if jahr.isdigit() and 1980 <= int(jahr) < 1989:
            return "386"
    return tempo


# Roehrenmonitor-Look: Stufe -> Shader von DOSBox Staging
ROEHRE = {"aus": "sharp", "echt": "crt-auto", "kraeftig": "crt/crt-hyllian:arcade-1080p"}
EINSTELLUNGEN_DATEI = DATEN / "einstellungen.json"
EINSTELLUNGEN_STANDARD = {"roehre": "echt", "sprache": "de", "rahmen": "auto", "musik": True, "radio": "zufall", "musik_lautstaerke": 50, "favoriten": [],
                          "zuschauen_auto": True, "funk_an": False, "funk_modus": "ptt", "funk_taste": None,
                          "funk_lautst": 100}
# Erst Deutsch und Englisch; weitere Sprachen folgen (Texte suchen/uebersetzen koennen schon mehr)
SPRACHEN = {"de": "Deutsch", "en": "English"}


def sprache():
    """Sprache, in der die Dave Box gerade laeuft (Texte wie Spielbeschreibungen kommen in dieser Sprache)."""
    s = einstellungen().get("sprache", "de")
    return s if s in SPRACHEN else "de"


def einstellungen():
    try:
        return {**EINSTELLUNGEN_STANDARD, **json.loads(EINSTELLUNGEN_DATEI.read_text(encoding="utf-8"))}
    except Exception:
        return dict(EINSTELLUNGEN_STANDARD)


def einstellungen_setzen(daten):
    e = einstellungen()
    if daten.get("roehre") in ROEHRE:
        e["roehre"] = daten["roehre"]
    if daten.get("sprache") in SPRACHEN:
        e["sprache"] = daten["sprache"]
    if daten.get("rahmen") in ("auto", "an", "aus"):
        e["rahmen"] = daten["rahmen"]     # Monitor-Gehaeuse um die Oberflaeche
    if isinstance(daten.get("musik"), bool):
        e["musik"] = daten["musik"]       # leise Chiptune-Musik auf dem Schreibtisch
    if isinstance(daten.get("musik_lautstaerke"), (int, float)) and not isinstance(daten.get("musik_lautstaerke"), bool):
        e["musik_lautstaerke"] = max(0, min(100, int(daten["musik_lautstaerke"])))   # eigener Regler der Musik
    if isinstance(daten.get("lautstaerke_effekte"), (int, float)) and not isinstance(daten.get("lautstaerke_effekte"), bool):
        e["lautstaerke_effekte"] = max(0, min(100, int(daten["lautstaerke_effekte"])))   # CD-Laufwerk, Klicks (Miyoo)
    if isinstance(daten.get("radio"), str) and re.fullmatch(r"[a-z0-9]{0,20}", daten["radio"]):
        e["radio"] = daten["radio"]       # Retro-Internetradio ("zufall" = je Start ein Sender, "" = eingebaute Musik; Sender: web/radio.js)
    if isinstance(daten.get("name"), str):   # eigener Name (Ersteinrichtung; auch Name der Box für Freunde)
        e["name"] = re.sub(r"[\x00-\x1f]", "", daten["name"]).strip()[:24]
        try:
            LAN.box_name = e["name"] or LAN.box_name
        except NameError:
            pass
    if isinstance(daten.get("favoriten"), list):   # gemerkte Suchen im Fenster „Spiele aus dem Internet“
        fav, gesehen = [], set()
        for f in daten["favoriten"][:40]:
            if not isinstance(f, dict):
                continue
            text, sml = str(f.get("text") or "").strip()[:80], str(f.get("sammlung") or "")
            if sml not in ("davebox", "scummvm", "spiele", "mya", "demoszene", "software", "alle", "archiv") or (sml, text.lower()) in gesehen:
                continue
            if not text and sml not in ("scummvm", "davebox"):
                continue
            gesehen.add((sml, text.lower()))
            fav.append({"text": text, "sammlung": sml})
        e["favoriten"] = fav
    EINSTELLUNGEN_DATEI.parent.mkdir(parents=True, exist_ok=True)
    _einstellungen_schreiben(e)
    return e


def braucht_disketten(eintrag):
    """Disketten nur einlegen, wenn sie gebraucht werden: beim Installieren oder wenn das
    Spiel von Diskette laeuft. Installierte Spiele (Start auf C:) spielen ohne Disketten."""
    if not eintrag.get("disketten"):
        return False
    return (eintrag.get("status") == "installieren" or eintrag.get("laufwerk") == "A"
            or bool(eintrag.get("disketten_immer")))


def braucht_padmaus(eintrag):
    """Maus-Spiele (und Windows-3.11-Spiele): das Gamepad bewegt den Mauszeiger statt
    eines DOS-Joysticks. Mit "padmaus": false im Eintrag abschaltbar."""
    if "padmaus" in eintrag:
        return bool(eintrag["padmaus"])
    return bool(eintrag.get("maus") or eintrag.get("windows"))


# Soundkarte, wie DOSBox sie einstellt (siehe [sblaster] unten): Sound Blaster 16 auf 220h,
# IRQ 5, DMA 1, HDMA 5, MIDI (MPU-401) auf 330h. Viele Spiele merken sich die Karte in einer
# Datei – stammt die von einem anderen PC (z.B. IRQ 7 oder Port 240h), gibt es keinen Ton
# oder das Spiel bricht gleich ab (Duke Nukem 3D: "Playback failed ... conflicting IRQ").
# Die meisten Leute wissen nicht, was dort stehen muss – darum gleicht die Dave Box das vor
# jedem Start selbst an, fuer alle Formate, deren richtige Werte bekannt sind.
SB = {"port": 0x220, "irq": 5, "dma": 1, "hdma": 5, "midi": 0x330}
_Z = r"[ \t]"   # Leerraum innerhalb einer Zeile (Zeilenenden bleiben, wie sie sind)


def _werte_setzen(text, muster, wert, nur_wenn=None):
    """Alle Zeilen `muster` (Gruppe 1 = alles vor dem Wert, Gruppe 2 = Wert) auf `wert` setzen."""
    def ersetzen(m):
        if nur_wenn and not nur_wenn(m.group(2)):
            return m.group(0)
        return m.group(1) + wert
    return re.sub(muster, ersetzen, text, flags=re.M | re.I)


def _sb_build(text):
    """Build-Engine (Duke Nukem 3D, Blood, Shadow Warrior, Redneck Rampage ...): "BlasterInterrupt = 7" """
    for schluessel, wert in (("BlasterAddress", f"0x{SB['port']:x}"), ("BlasterInterrupt", SB["irq"]),
                             ("BlasterDma8", SB["dma"]), ("BlasterDma16", SB["hdma"]), ("MidiPort", f"0x{SB['midi']:x}")):
        text = _werte_setzen(text, rf"^({_Z}*{schluessel}{_Z}*={_Z}*)([^\s;]*)", str(wert))
    return text


def _sb_dmx(text):
    """Doom-Engine (Doom, Doom II, Heretic, Hexen, Strife): "snd_sbirq 7", Ports dezimal (544 = 220h)"""
    for schluessel, wert in (("snd_sbport", SB["port"]), ("snd_sbirq", SB["irq"]), ("snd_sbdma", SB["dma"])):
        text = _werte_setzen(text, rf"^({_Z}*{schluessel}{_Z}+)(-?\d+)", str(wert))
    # MIDI-Port nur, wenn ueberhaupt einer eingestellt ist (-1 = keine MIDI-Musik)
    return _werte_setzen(text, rf"^({_Z}*snd_mport{_Z}+)(-?\d+)", str(SB["midi"]), nur_wenn=lambda v: v != "-1")


def _sb_miles(text):
    """Miles Sound System (DRIVERS/DIG.INI / MDI.INI, z.B. Warcraft II, Siedler II): "IRQ 7".
    -1 heisst "selbst suchen" (findet die Karte ueber BLASTER) und bleibt stehen."""
    treiber = re.search(rf"^{_Z}*DRIVER{_Z}+(\S+)", text, re.M | re.I)
    treiber = treiber.group(1).upper() if treiber else ""
    if treiber.startswith(("SB", "SBLASTER", "SBPRO", "SB16", "SBAWE")):
        text = _werte_setzen(text, rf"^({_Z}*IO_ADDR{_Z}+)(\S+)", f"{SB['port']:X}h", nur_wenn=lambda v: v != "-1")
        for schluessel, wert in (("IRQ", SB["irq"]), ("DMA_8_BIT", SB["dma"]), ("DMA_16_BIT", SB["hdma"])):
            text = _werte_setzen(text, rf"^({_Z}*{schluessel}{_Z}+)(-?\d+)", str(wert), nur_wenn=lambda v: v != "-1")
    elif treiber.startswith("MPU"):
        text = _werte_setzen(text, rf"^({_Z}*IO_ADDR{_Z}+)(\S+)", f"{SB['midi']:X}h", nur_wenn=lambda v: v != "-1")
    return text


def _sb_format(pfad, roh):
    """Welches bekannte Format hat diese Datei? -> Anpass-Funktion oder None"""
    name, endung = pfad.name.upper(), pfad.suffix.lower()
    if endung == ".cfg" and b"BlasterInterrupt" in roh:
        return _sb_build
    if endung == ".cfg" and re.search(rb"(?im)^\s*snd_sbirq\s", roh):
        return _sb_dmx
    if name in ("DIG.INI", "MDI.INI") and re.search(rb"(?im)^\s*DRIVER\s", roh):
        return _sb_miles
    return None


_DUKE_GRP = {}


def duke_spiel(eintrag):
    """Liegt im C: des Spiels eine DUKE3D.GRP? (gemerkt je Ordner – die Suche kostet auf der SD-Karte Zeit)"""
    if eintrag.get("windows") or not eintrag.get("c_ordner") or eintrag.get("engine"):
        return False
    c = eintrag.get("c_von") or eintrag["c_ordner"]
    if c not in _DUKE_GRP:
        _DUKE_GRP[c] = duke.grp_finden(LAUFWERKE / c) is not None
    return _DUKE_GRP[c]


def c_wurzel(eintrag):
    """Laufwerk C: eines Spiels. Add-ons (z. B. Dungeon Keeper: Deeper Dungeons) nutzen mit
    "c_von" das C: des Hauptspiels, behalten aber ihren eigenen c_ordner fuer CDs usw. –
    so loescht "Entfernen mit Dateien" beim Add-on nie das Hauptspiel."""
    return LAUFWERKE / (eintrag.get("c_von") or eintrag["c_ordner"])


# Ordnernamen, die zu allgemein sind, um daran ein Hauptspiel zu erkennen
ALLGEMEINE_ORDNER = {"DATA", "SOUND", "SOUNDS", "MUSIC", "SAVE", "SAVES", "SAVEGAME", "GAMES", "GAME", "DOS",
                     "WINDOWS", "WIN", "SETUP", "INSTALL", "DRIVERS", "DRIVER", "MOVIES", "VIDEO", "GFX",
                     "UTILS", "TOOLS", "DOCS", "MANUAL", "README", "EXTRAS", "BONUS", "DEMO", "DEMOS",
                     "DIRECTX", "DX", "SYSTEM", "TEMP", "TMP", "CD", "CDROM", "MAPS", "LEVELS"}


def addon_suchen(r):
    """Ist das neue Spiel eine Erweiterung (Add-on) zu einem schon installierten Spiel?
    Erkennung: ein Ordner oben auf der CD/Diskette/im Archiv heisst genauso wie ein Ordner
    auf C: eines installierten DOS-Spiels (Deeper Dungeons: KEEPER -> C:\\KEEPER).
    Rueckgabe {"id","name","c","ordner"} oder None."""
    oben = set()
    for p in r.get("programme") or []:
        teile = p["pfad"].upper().split("/")
        if len(teile) > 1:
            oben.add(teile[0])
    if r.get("dateien_ordner") and Path(r["dateien_ordner"]).is_dir():
        oben |= {d.name.upper() for d in Path(r["dateien_ordner"]).iterdir() if d.is_dir()}
    oben = {o for o in oben if len(o) >= 3 and o not in ALLGEMEINE_ORDNER}
    eigener = assistent.name_vorschlag(r.get("name") or "").lower()
    for s in lade_spiele():
        if not s.get("c_ordner") or s.get("status") == "installieren" or s.get("engine") == "scummvm":
            continue
        if assistent.name_vorschlag(s["name"]).lower() == eigener:
            continue        # dasselbe Spiel noch einmal, keine Erweiterung
        c = c_wurzel(s)
        if not c.is_dir():
            continue
        auf_c = {d.name.upper() for d in c.iterdir() if d.is_dir()}
        treffer = sorted(oben & auf_c)
        if treffer:
            return {"id": s["id"], "name": s["name"], "c": s.get("c_von") or s["c_ordner"], "ordner": treffer[0]}
    return addon_nach_inhalt(r.get("name") or "", r.get("cds") or [], r.get("dateien_ordner"))


# Startprogramme, die zu allgemein sind, um daran ein Hauptspiel zu erkennen
ALLGEMEINE_PROGRAMME = {"INSTALL", "SETUP", "START", "GAME", "PLAY", "RUN", "GO", "MAIN", "MENU", "LOADER",
                        "LOAD", "INTRO", "CONFIG", "SOUND", "SNDSETUP", "DOS4GW", "README", "HELP"}
# Dateien, in denen ein Installer das Hauptspiel nennt (z. B. "WAR2.EXE fehlt")
ERWEITERUNG_WORT = re.compile(r"(?i)\b(beyond|expansion|erweiterung|add-?on|zusatz|mission ?(pack|disk)|data ?disk|"
                              r"scenario|szenari\w*|level ?pack|deeper dungeons)\b")
_ADDON_ENDUNGEN = {".exe", ".com", ".ins", ".inf", ".dat", ".ini", ".cfg", ".bat", ".txt", ".scr", ".lst", ".msg"}


def _name_woerter(name):
    return {w[:5] for w in re.findall(r"[a-zäöüß]{4,}", assistent.name_vorschlag(name).lower())}


def addon_nach_inhalt(name, cds, dateien_ordner=None):
    """Erweiterungs-CDs ohne eigenen Spielordner (Warcraft II: Beyond the Dark Portal) erkennt man
    daran, dass ihr Installer das Startprogramm des Hauptspiels nennt ("WAR2.EXE fehlt …").
    Zur Sicherheit muessen die Namen ein Wort gemeinsam haben (Warcraft / Dungeon).
    Rueckgabe wie addon_suchen oder None."""
    eigener = assistent.name_vorschlag(name).lower()
    woerter = _name_woerter(name)
    kandidaten = []
    for s in lade_spiele():
        if not s.get("c_ordner") or s.get("status") == "installieren" or s.get("engine") == "scummvm" \
                or s.get("windows") or not s.get("start"):
            continue
        if assistent.name_vorschlag(s["name"]).lower() == eigener or not (woerter & _name_woerter(s["name"])):
            continue
        if woerter <= _name_woerter(s["name"]):
            continue        # "Warcraft II" neben "Warcraft II: Tides of Darkness": dasselbe Spiel
        if s.get("c_von") or ERWEITERUNG_WORT.search(s["name"]):
            continue        # selbst eine Erweiterung, kein Hauptspiel
        prog = s["start"].upper()
        if Path(prog).stem in ALLGEMEINE_PROGRAMME or len(Path(prog).stem) < 3:
            continue
        c = c_wurzel(s)
        if c.is_dir() and any(c.iterdir()):
            kandidaten.append((s, prog.encode("ascii", "ignore").lower()))
    if not kandidaten:
        return None
    dateien = []
    for cd in cds:
        try:
            dateien += assistent.iso_kleine_dateien(cd, endungen=_ADDON_ENDUNGEN)
        except Exception:
            continue
    if dateien_ordner and Path(dateien_ordner).is_dir():
        wurzel = Path(dateien_ordner)
        for p in sorted(wurzel.rglob("*"), key=lambda p: len(p.parts))[:400]:
            try:
                if p.is_file() and p.suffix.lower() in _ADDON_ENDUNGEN and p.stat().st_size <= 2 << 20 \
                        and len(p.relative_to(wurzel).parts) <= 2:
                    dateien.append((p.relative_to(wurzel).as_posix(), p.read_bytes()))
            except OSError:
                continue
    namen = {Path(p).name.upper() for p, _ in dateien}
    for s, nadel in kandidaten:
        if nadel.decode().upper() in namen:
            continue        # die Quelle bringt das Programm selbst mit: eher das Spiel selbst
        if any(nadel in daten.lower() for _, daten in dateien):
            ordner = (s.get("ordner") or "").split("\\")[0].upper()
            return {"id": s["id"], "name": s["name"], "c": s.get("c_von") or s["c_ordner"],
                    "ordner": ordner or s["start"].upper()}
    return None


def erweiterung_einordnen(eintrag, addon):
    """Erweiterung merkt sich ihr Hauptspiel (die Oberflaeche zeigt sie direkt dahinter)
    und uebernimmt dessen Art, solange sie noch keine eigene hat."""
    eintrag["erweiterung_von"] = addon["id"]
    if eintrag.get("genre") in (None, "", "Neu"):
        haupt = next((x for x in lade_spiele() if x["id"] == addon["id"]), None)
        if haupt and haupt.get("genre"):
            eintrag["genre"] = haupt["genre"]


def _addon_nach_ordner(eintrag):
    """Erweiterung am Ordner erkennen: Liegt ihr Installer in einem Ordner, den es auf dem C: eines
    installierten Spiels schon gibt (Deeper Dungeons: KEEPER\\DOSSETUP -> C:\\KEEPER von Dungeon Keeper)."""
    oben = set()
    for pfad in ((eintrag.get("installer") or {}).get("ordner"), eintrag.get("ordner")):
        teil = (pfad or "").replace("/", "\\").split("\\")[0].upper()
        if len(teil) >= 3 and teil not in ALLGEMEINE_ORDNER:
            oben.add(teil)
    if not oben:
        return None
    return _addon_kandidat(eintrag, lambda c: sorted(oben & {d.name.upper() for d in c.iterdir() if d.is_dir()}))


def _addon_nach_name(eintrag):
    """Letzter Versuch: Der Name sagt „Erweiterung“ (Deeper Dungeons, Beyond the Dark Portal, Mission Pack …)
    und genau EIN installiertes Spiel teilt sich mit ihm den Reihennamen (Dungeon Keeper, Warcraft)."""
    if not ERWEITERUNG_WORT.search(eintrag.get("name") or ""):
        return None
    woerter = _name_woerter(eintrag.get("name") or "")
    passend = [(s, c) for s, c in _hauptspiele(eintrag)
               if woerter & _name_woerter(s["name"]) and not ERWEITERUNG_WORT.search(s["name"])]
    if len(passend) != 1:
        return None            # keins oder mehrere: lieber nicht raten (die KI fragt dann nach)
    s, c = passend[0]
    ordner = (s.get("ordner") or "").split("\\")[0].upper() or next((d.name.upper() for d in c.iterdir() if d.is_dir()), "")
    return {"id": s["id"], "name": s["name"], "c": s.get("c_von") or s["c_ordner"], "ordner": ordner}


def _hauptspiele(eintrag):
    """Installierte DOS-Spiele, die Hauptspiel der Erweiterung eintrag sein koennen: [(spiel, C:-Ordner)]."""
    eigener = assistent.name_vorschlag(eintrag.get("name") or "").lower()
    erg = []
    for s in lade_spiele():
        if s.get("id") == eintrag.get("id") or not s.get("c_ordner") or s.get("status") == "installieren" \
                or s.get("engine") == "scummvm" or s.get("windows") or s.get("c_von"):
            continue
        if assistent.name_vorschlag(s["name"]).lower() == eigener:
            continue
        c = c_wurzel(s)
        if c.is_dir() and any(c.iterdir()):
            erg.append((s, c))
    return erg


def _addon_kandidat(eintrag, pruefe):
    """Erstes installiertes Hauptspiel, auf dessen C: pruefe(c) passende Ordner findet."""
    for s, c in _hauptspiele(eintrag):
        treffer = pruefe(c)
        if treffer:
            return {"id": s["id"], "name": s["name"], "c": s.get("c_von") or s["c_ordner"], "ordner": treffer[0]}
    return None


def _c_ohne_spiel(c):
    """C: ist leer oder enthaelt nur Reste eines abgebrochenen Installers (kein Programm)."""
    if not c.is_dir():
        return True
    try:
        return not any(p.suffix.lower() in (".exe", ".com") for p in c.rglob("*") if p.is_file())
    except OSError:
        return False


def addon_nachtragen(eintrag):
    """Erweiterung, die als eigenes Spiel angelegt wurde (das Hauptspiel war da noch nicht installiert
    oder wurde nicht erkannt): Vor dem Installieren bekommt sie das C: des Hauptspiels (c_von, gespeichert).
    Erkennung: Ordner des Installers, dann Inhalt der CD, dann Name („Deeper Dungeons“ + „Dungeon Keeper“)."""
    if eintrag.get("c_von") or eintrag.get("status") != "installieren":
        return None
    if not _c_ohne_spiel(LAUFWERKE / eintrag["c_ordner"]):
        return None
    addon = _addon_nach_ordner(eintrag)
    if not addon and eintrag.get("cds"):
        try:
            addon = addon_nach_inhalt(eintrag.get("name") or "", [str(CD_ORDNER / x) for x in eintrag["cds"]])
        except Exception as e:
            sys.stderr.write(f"Erweiterung pruefen ({eintrag.get('id')}): {e}\n")
    if not addon:
        addon = _addon_nach_name(eintrag)
    if not addon or not (LAUFWERKE / addon["c"]).is_dir():
        return None
    eintrag["c_von"] = addon["c"]
    erweiterung_einordnen(eintrag, addon)
    spiele = lade_spiele()
    for s in spiele:
        if s["id"] == eintrag.get("id"):
            s.update({k: eintrag[k] for k in ("c_von", "erweiterung_von", "genre") if k in eintrag})
    speichere_spiele(spiele)
    sys.stderr.write(f"Erweiterung erkannt: {eintrag.get('id')} nutzt C: von {addon['name']}\n")
    return addon


def hauptspiel_kandidaten(eintrag):
    """Fuer die Installations-KI: installierte Spiele, zu denen eintrag eine Erweiterung sein koennte."""
    erg = []
    for s, c in _hauptspiele(eintrag):
        ordner = sorted(d.name.upper() for d in c.iterdir() if d.is_dir())[:6]
        erg.append({"id": s["id"], "name": s["name"], "ordner_auf_c": ordner})
    return erg[:60]


def addon_zuordnen(sid, haupt_id):
    """Die KI hat erkannt: sid ist eine Erweiterung zu haupt_id -> sid nutzt ab jetzt dessen C: (gespeichert)."""
    spiele = lade_spiele()
    s = next((x for x in spiele if x["id"] == sid), None)
    if not s:
        raise RuntimeError("Spiel nicht gefunden.")
    haupt = next((h for h, _c in _hauptspiele(s) if h["id"] == haupt_id), None)
    if not haupt:
        raise RuntimeError(f"„{haupt_id}“ ist kein installiertes Hauptspiel (siehe „moegliche_hauptspiele“).")
    s["c_von"] = haupt.get("c_von") or haupt["c_ordner"]
    erweiterung_einordnen(s, {"id": haupt["id"]})
    speichere_spiele(spiele)
    sys.stderr.write(f"Erweiterung zugeordnet (KI): {sid} nutzt C: von {haupt['name']}\n")
    return haupt


def soundkarte_angleichen(eintrag):
    """Soundkarten-Einstellungen in den Dateien des Spiels an DOSBox anpassen -> Liste geaenderter Dateien"""
    if not eintrag.get("c_ordner"):
        return []
    wurzel = c_wurzel(eintrag)
    if not wurzel.is_dir():
        return []
    geaendert = []
    for datei in wurzel.rglob("*"):
        try:
            if datei.suffix.lower() not in (".cfg", ".ini") or not datei.is_file() or datei.stat().st_size > 65536:
                continue
            roh = datei.read_bytes()
            anpassen = _sb_format(datei, roh)
            if not anpassen:
                continue
            text = roh.decode("latin-1")
            neu = anpassen(text)
            if neu != text:
                datei.write_bytes(neu.encode("latin-1"))
                geaendert.append(str(datei.relative_to(wurzel)))
        except OSError:
            continue
    if geaendert:
        sys.stderr.write(f"Soundkarte angeglichen ({eintrag.get('id')}): {', '.join(geaendert)}\n")
    return geaendert


# ---------------------------------------------------------------- Gamepad-Belegung
# DOSBox Staging bringt fuer viele Tastatur-Spiele fertige Belegungen fuer einen Xbox-Controller
# mit (resources/mapperfiles/xbox/*.map). Die meisten wissen nicht, wie man so etwas einrichtet –
# darum waehlt die Dave Box die passende Belegung selbst, wenn sie das Spiel kennt.
GAMEPAD_KARTEN = {
    "doom": ["Doom", "The Ultimate Doom", "Ultimate Doom"], "doom2": ["Doom II", "Doom II: Hell on Earth"],
    "heretic": ["Heretic"], "hexen": ["Hexen", "Hexen: Beyond Heretic"], "strife": ["Strife"],
    "duke3d": ["Duke Nukem 3D"], "dnukem": ["Duke Nukem"], "dnukem2": ["Duke Nukem II"],
    "blood": ["Blood"], "quake": ["Quake"], "wolf3d": ["Wolfenstein 3D"], "spearod": ["Spear of Destiny"],
    "rott": ["Rise of the Triad", "Rise of the Triad: Dark War"], "shadoww": ["Shadow Warrior"],
    "redneck": ["Redneck Rampage"], "redneck2": ["Redneck Rampage Rides Again"],
    "exhumed": ["PowerSlave", "Exhumed"], "whaven": ["Witchaven"], "whaven2": ["Witchaven II"],
    "bstone": ["Blake Stone: Aliens of Gold", "Blake Stone"], "bstone2": ["Blake Stone: Planet Strike"],
    "cataco3d": ["Catacomb 3-D", "Catacomb 3D"], "catapoc": ["Catacomb Apocalypse"],
    "descent": ["Descent"], "descent2": ["Descent II"], "ckeen1": ["Commander Keen"],
    "jazz": ["Jazz Jackrabbit"], "pop": ["Prince of Persia"], "pop2": ["Prince of Persia 2"],
    "lostv": ["The Lost Vikings", "Lost Vikings"], "lostv2": ["The Lost Vikings 2", "Lost Vikings 2"],
    "aladdin": ["Aladdin", "Disney's Aladdin"], "lionking": ["The Lion King", "Der König der Löwen"],
    "jungbook": ["The Jungle Book", "Das Dschungelbuch"], "coolspot": ["Cool Spot"],
    "ewj": ["Earthworm Jim"], "ewj2": ["Earthworm Jim 2"], "rayman": ["Rayman"],
    "raptor": ["Raptor: Call of the Shadows", "Raptor"], "tyrian": ["Tyrian", "Tyrian 2000"],
    "xenon2": ["Xenon 2: Megablast", "Xenon 2"], "mk1": ["Mortal Kombat"], "mk2": ["Mortal Kombat II"],
    "mk3": ["Mortal Kombat 3"], "sf2": ["Street Fighter II"], "ssf2t": ["Super Street Fighter II Turbo"],
    "omf2097": ["One Must Fall: 2097", "One Must Fall 2097"], "hioctane": ["Hi-Octane"],
    "wipeout": ["Wipeout", "WipEout"], "nfsse": ["The Need for Speed", "Need for Speed"],
    "screamr": ["Screamer"], "screamr2": ["Screamer 2"], "drally": ["Death Rally"],
    "lba": ["Little Big Adventure", "Relentless: Twinsen's Adventure"], "lba2": ["Little Big Adventure 2"],
    "aitd": ["Alone in the Dark"], "aitd2": ["Alone in the Dark 2"], "aitd3": ["Alone in the Dark 3"],
    "another": ["Another World", "Out of This World"], "fb": ["Flashback", "Flashback: The Quest for Identity"],
    "gods": ["Gods"], "tbraider": ["Tomb Raider"], "mdk": ["MDK"], "dderby": ["Destruction Derby"],
    "dderby2": ["Destruction Derby 2"], "gta": ["Grand Theft Auto", "GTA"], "turric2": ["Turrican II"],
    "pushover": ["Pushover"], "lollypop": ["Lollypop"], "magicp": ["Magic Pockets"], "menace": ["Menace"],
    "termfs": ["Terminator: Future Shock"], "skynet": ["SkyNET"], "cyberm": ["CyberMage"],
    "primrage": ["Primal Rage"], "pitfghtr": ["Pit-Fighter"], "fifa": ["FIFA International Soccer"],
    "fifa96": ["FIFA 96"], "fifa97": ["FIFA 97"], "goldnaxe": ["Golden Axe"], "superc": ["Super Cars"],
    "ddragon": ["Double Dragon"], "ddragon2": ["Double Dragon II"], "tmnt": ["Teenage Mutant Ninja Turtles"],
}


def _mapper_ordner():
    prog = dosbox_programm()
    if not prog:
        return None
    for o in (Path(prog).parent / "resources" / "mapperfiles" / "xbox",
              Path("/usr/share/dosbox-staging/mapperfiles/xbox"), Path("/usr/local/share/dosbox-staging/mapperfiles/xbox")):
        if o.is_dir():
            return o
    return None


def gamepad_belegung(eintrag):
    """Fertige Gamepad-Belegung (z.B. "xbox/duke3d.map") fuer dieses Spiel oder None.
    Im Eintrag abschaltbar mit "gamepad_karte": false, oder fest waehlbar mit "gamepad_karte": "doom"."""
    wahl = eintrag.get("gamepad_karte")
    if wahl is False or braucht_padmaus(eintrag) or eintrag.get("engine") in ("scummvm", "devilutionx") or eintrag.get("windows"):
        return None
    ordner = _mapper_ordner()
    if not ordner:
        return None
    if isinstance(wahl, str):
        return f"xbox/{wahl}.map" if (ordner / f"{wahl}.map").exists() else None
    namen = {cover_normal(v) for v in namen_varianten(eintrag.get("name", ""))} - {""}
    for karte, titel in GAMEPAD_KARTEN.items():
        if any(cover_normal(t) in namen for t in titel) and (ordner / f"{karte}.map").exists():
            return f"xbox/{karte}.map"
    return None


def baue_dosbox_conf(eintrag, befehl, mounts_extra=None, nach_ende=None, schirm=None, fern=None):
    """Erzeugt eine DOSBox-Konfiguration fuer ein Spiel.

    Neue Spiele (c_ordner) bekommen ein eigenes C: und ihre CDs immer als D:,
    Disketten als A:. Alte Spiele vom 86Box-PC nutzen das gemeinsame D:.
    schirm: Ordner fuer Laufwerk W: – nach dem Spiel sichert SCHIRM.COM dort den Textbildschirm.
    fern: ki_installieren.Fern – die KI bedient diese DOSBox (HTTP-API an, Screenshots in ihren Ordner);
    danach bleibt DOSBox an der DOS-Eingabe stehen. befehl "" = gleich die DOS-Eingabe.
    """
    zyklen = TEMPO.get(tempo_von(eintrag), eintrag.get("zyklen", "max"))
    if eintrag.get("windows"):
        zyklen = "max"
    # Windows mit KI am Werk (fern): DOSBox im Fenster hinter der Oberflaeche – ein Vollbild-Fenster
    # wuerde sich beim Fokusverlust minimieren, dann gaebe es kein Bild fuer die KI-Ansicht
    vollbild = VOLLBILD and not (fern and sys.platform == "win32")
    zeilen = [
        # Am PC im Fenster (zum Zuschauen), auf der Dave Box im Vollbild
        "[sdl]", f"fullscreen={'true' if vollbild else 'false'}", "window_size=1024x768",
        "[render]", f"shader={ROEHRE.get(eintrag.get('roehre') or einstellungen()['roehre'], 'crt-auto')}",
        # Touchscreen: Finger zeigt direkt auf die Stelle (seamless), sonst Maus einfangen
        "[mouse]", f"mouse_capture={'seamless' if ANZEIGE.touch_da() else 'onclick'}",
        "[dosbox]", "machine=svga_s3", "memsize=32",
        "[cpu]", "core=auto", "cputype=pentium", f"cpu_cycles={zyklen}",
        "[sblaster]", "sbtype=sb16", "sbbase=220", "irq=5", "dma=1", "hdma=5",
        "[midi]", "mpu401=intelligent", "mididevice=fluidsynth",
        "[joystick]", f"joysticktype={'none' if braucht_padmaus(eintrag) else 'auto'}",
        "[dos]", "keyboard_layout=gr",
        "[autoexec]", "@echo off",
    ]
    if fern:
        i = zeilen.index("[autoexec]")
        zeilen[i:i] = fern.conf()
    karte = gamepad_belegung(eintrag) if befehl == eintrag.get("start") else None
    if karte:
        # Gamepad tippt die Tasten; das Spiel selbst sieht keinen Joystick (sonst doppelt)
        zeilen.insert(zeilen.index("[render]"), f"mapperfile={karte}")
        zeilen[zeilen.index("[joystick]") + 1] = "joysticktype=hidden"
    if eintrag.get("_lan"):
        rolle = eintrag["_lan"]
        i = zeilen.index("[autoexec]")
        zeilen[i:i] = ["[ipx]", "ipx=true"]
        if rolle.get("rolle") == "server":
            zeilen.append(f"ipxnet startserver {lan.IPX_PORT}")
        else:
            zeilen.append(f"ipxnet connect {rolle['ip']} {rolle.get('port', lan.IPX_PORT)}")
    sf2 = Path("/usr/share/sounds/sf2/TimGM6mb.sf2")
    if sf2.exists():
        i = zeilen.index("[joystick]")
        zeilen[i:i] = ["[fluidsynth]", f"soundfont={sf2}"]
    if eintrag.get("genre") == "Demoszene":
        # Demos klingen am schoensten mit der Gravis Ultrasound (eigene IRQ, damit sie
        # sich nicht mit dem Sound Blaster streitet)
        i = zeilen.index("[joystick]")
        zeilen[i:i] = ["[gus]", "gus=true", "gusbase=240", "gusirq=7", "gusdma=3"]
    if eintrag.get("windows") or eintrag.get("windows_setup"):
        # Windows-3.11-Spiele teilen sich ein C: mit Windows darauf
        WINDOWS_C.mkdir(parents=True, exist_ok=True)
        zeilen.append(f'mount c "{WINDOWS_C}"')
        if eintrag.get("windows_setup"):
            zeilen += [f'mount a "{WINDOWS_QUELLE}"', "A:", "call SETUP.EXE", "exit"]
            return "\n".join(zeilen) + "\n"
        if eintrag.get("cds"):
            dateien = " ".join(f'"{CD_ORDNER / c}"' for c in eintrag["cds"])
            zeilen.append(f"imgmount d {dateien} -t iso")
        if WINDOWS_QUELLE.exists():
            zeilen.append(f'mount a "{WINDOWS_QUELLE}"')
        # Das Spiel wird als Windows-"Shell" eingetragen (siehe windows_shell):
        # Endet das Spiel, endet Windows und damit DOSBox.
        zeilen += ["C:", "cd \\WINDOWS", "call WIN.COM" + (f" {befehl}" if befehl else ""), "exit"]
        return "\n".join(zeilen) + "\n"
    if schirm:
        zeilen.append(f'mount {absturz.LAUFWERK} "{schirm}" > NUL')
    if eintrag.get("c_ordner"):
        addon_nachtragen(eintrag)          # Erweiterung auf leerem C:? Dann das C: des Hauptspiels
        c = c_wurzel(eintrag)
        c.mkdir(parents=True, exist_ok=True)
        zeilen.append(f'mount c "{c}"')
    else:
        zeilen.append(f'mount c "{LAUFWERK_C}"')
        zeilen.append(f'mount d "{LAUFWERK_D}"')
    if eintrag.get("cds"):
        dateien = " ".join(f'"{CD_ORDNER / c}"' for c in eintrag["cds"])
        zeilen.append(f"imgmount d {dateien} -t iso")
    for buchstabe, abbild in sorted((eintrag.get("cd") or {}).items()):
        zeilen.append(f'imgmount {buchstabe} "{CD_ORDNER / abbild}" -t iso')
    if eintrag.get("installquelle") and eintrag.get("status") == "installieren":
        zeilen.append(f'mount a "{INSTALLQ / eintrag["installquelle"]}"')
    elif braucht_disketten(eintrag):
        dateien = " ".join(f'"{DISKETTEN / d}"' for d in eintrag["disketten"])
        zeilen.append(f"imgmount a {dateien} -t floppy")
    for buchstabe, ordner in (mounts_extra or {}).items():
        zeilen.append(f'mount {buchstabe} "{ordner}"')
    laufwerk = eintrag.get("laufwerk", "C" if eintrag.get("c_ordner") else "D")
    zeilen.append(f"{laufwerk}:")
    if eintrag.get("ordner"):
        zeilen.append("cd \\" + eintrag["ordner"])
    param = (" " + eintrag["parameter"]) if eintrag.get("parameter") else ""
    if schirm:
        zeilen.append("cls")     # danach steht auf dem Bildschirm nur, was das Spiel selbst schreibt
    if fern and not befehl:
        zeilen.append("echo on")       # nur die DOS-Eingabe (fuer die KI)
        return "\n".join(zeilen) + "\n"
    if eintrag.get("status") == "installieren" and not befehl.lower().endswith(".bat"):
        # Manche alten Installer (z.B. Dune 1992) verrechnen sich, wenn mehr als ~600 KB
        # frei sind, und kopieren dann gar nichts. 64 KB weniger wie bei einem echten PC.
        zeilen.append(f"loadfix -64 {befehl}{param}")
    elif eintrag.get("loadfix") and not befehl.lower().endswith(".bat"):
        # "Packed file is corrupt" / zu wenig Speicher: der Speicher-Trick (von der Absturz-Hilfe gesetzt)
        zeilen.append(f"loadfix {befehl}{param}")
    elif MIYOO and dos4gw_spiel(eintrag, befehl):
        # Miyoo: DOS/4GW-Spiele ueber DOS/32A starten. DOS/4GW wechselt bei jedem Interrupt den
        # Prozessormodus, DOSBox 0.74 baut dabei jedes Mal die Seitentabelle neu auf (halbe Leistung).
        zeilen.append(f'mount y "{DOS32A_ORDNER}" > NUL')
        zeilen.append(f"call Y:\\DOS32A.EXE {befehl}{param}")
    else:
        zeilen.append(f"call {befehl}{param}")
    if nach_ende:
        zeilen += nach_ende
    if fern:
        # DOSBox bleibt offen: die KI sieht, was passiert ist, und kann weitermachen
        zeilen += ["echo.", "echo *** Das Programm ist beendet. (Dave Box) ***", "echo on"]
        return "\n".join(zeilen) + "\n"
    if schirm:
        zeilen.append(f"{absturz.LAUFWERK}:\\SCHIRM.COM")
    zeilen.append("exit")
    return "\n".join(zeilen) + "\n"


def miyoo_dateien_pruefen(eintrag):
    """Auf dem Handheld liegen nicht unbedingt alle Spiele mit Dateien (nur die Liste wird
    mitgenommen): dann klar sagen, was fehlt, statt DOSBox mit leerem C: zu starten."""
    if eintrag.get("status") == "installieren" or eintrag.get("windows") or eintrag.get("windows_setup"):
        return
    fehlt = []
    if eintrag.get("c_ordner"):
        c = c_wurzel(eintrag)
        if not c.is_dir() or not any(c.iterdir()):
            fehlt.append("die Spieldateien")
    if any(not (CD_ORDNER / cd).exists() for cd in eintrag.get("cds") or []):
        fehlt.append("die CD")
    if fehlt:
        raise RuntimeError(f"Auf diesem Gerät fehlen {' und '.join(fehlt)} von „{eintrag.get('name', 'diesem Spiel')}“. "
                           "Bitte das Spiel noch auf die SD-Karte kopieren.")


# DOSBox Staging -> DOSBox 0.74-3 (Miyoo): umbenannte Schluessel und Werte; was 0.74 nicht kennt, faellt weg
_MIYOO_UMBENANNT = {"cpu_cycles": "cycles", "keyboard_layout": "keyboardlayout"}
_MIYOO_WERTE = {("core", "auto"): "dynamic", ("cputype", "pentium"): "pentium_slow"}
_MIYOO_WEG = {"window_size", "shader", "mouse_capture", "mididevice", "soundfont", "mapperfile"}


DOS32A_ORDNER = HIER.parent / "dosbox" / "dos32a"     # Miyoo: freier Ersatz fuer DOS/4GW


def dos4gw_spiel(eintrag, befehl):
    """Startet das Spiel ueber DOS/4GW (in der EXE eingebunden)? Nur auf C: geprueft."""
    if not (DOS32A_ORDNER / "DOS32A.EXE").exists() or not befehl:
        return False
    try:
        wurzel = c_wurzel(eintrag) if eintrag.get("c_ordner") else LAUFWERK_C
        exe = wurzel / (eintrag.get("ordner") or "") / befehl.split()[0].lstrip("\\")
        if not exe.is_file() or exe.suffix.upper() != ".EXE":
            return False
        with open(exe, "rb") as f:
            return b"DOS/4G" in f.read(2_000_000)
    except Exception:
        return False


def conf_fuer_miyoo(conf):
    """Eine fuer Staging gebaute Konfiguration auf DOSBox 0.74-3 umschreiben. Bild, Ton und
    Tempo-Grenzen des Geraets stehen in dosbox-miyoo.conf (wird danach geladen)."""
    raus, im_autoexec = [], False
    for z in conf.splitlines():
        if z.startswith("["):
            im_autoexec = z.strip().lower() == "[autoexec]"
            if z.strip().lower() == "[fluidsynth]":
                continue
        elif not im_autoexec and "=" in z:
            k, v = (t.strip() for t in z.split("=", 1))
            if k in _MIYOO_WEG:
                continue
            k = _MIYOO_UMBENANNT.get(k, k)
            v = _MIYOO_WERTE.get((k, v), v)
            if k == "memsize" and v.isdigit() and int(v) > 32:
                v = "32"          # der Miyoo hat nur ~100 MB; DOSBox braucht den Speicher selbst auch
            z = f"{k}={v}"
        raus.append(z)
    # SVGA-Spiele (z. B. Warcraft II in 640x480): nur jedes zweite Bild zeichnen, das spart
    # IPX (LAN-Party): erst nach den Laufwerken starten – ganz vorn im Autostart lief "ipxnet" beim echten
    # Spielstart auf dem Miyoo nicht an (der Server kam nie hoch), direkt vor dem Spiel klappt es
    ipx = [z for z in raus if z.strip().lower().startswith("ipxnet ")]
    if ipx:
        raus = [z for z in raus if z not in ipx]
        stelle = max((i for i, z in enumerate(raus) if z.strip().lower().startswith("mount ")), default=None)
        if stelle is not None:
            raus[stelle + 1:stelle + 1] = ipx
        else:
            raus.extend(ipx)
    # dem schwachen Prozessor viel Arbeit fuer das eigentliche Spiel
    klein = conf.lower()
    if "machine=svga" in klein.replace(" ", "") and "frameskip" not in klein:
        stelle = next((i for i, z in enumerate(raus) if z.strip().lower() == "[autoexec]"), len(raus))
        raus[stelle:stelle] = ["[render]", "frameskip=1", ""]
    return "\n".join(raus) + "\n"


# ---------------------------------------------------------------- Spielzeit
SPIELZEIT = DATEN / "spielzeit.json"
_SPIELZEIT_SPERRE = threading.Lock()


def spielzeit_laden():
    try:
        return json.loads(SPIELZEIT.read_text(encoding="utf-8"))
    except Exception:
        return {}


def spielzeit_merken(sid, sekunden):
    """Nach dem Spielen: Gesamtzeit, Anzahl und wann zuletzt (unter einer halben Minute zaehlt nicht)."""
    if not sid or sekunden < 30:
        return
    with _SPIELZEIT_SPERRE:
        alle = spielzeit_laden()
        z = alle.setdefault(sid, {"sekunden": 0, "starts": 0})
        z["sekunden"] = int(z.get("sekunden", 0) + sekunden)
        z["starts"] = z.get("starts", 0) + 1
        z["zuletzt"] = int(time.time())
        tmp = SPIELZEIT.with_suffix(".tmp")
        tmp.write_text(json.dumps(alle, indent=1), encoding="utf-8")
        os.replace(tmp, SPIELZEIT)


# ---------------------------------------------------------------- Absturz-Hilfe
TEMPO_REIHE = ["pentium", "486", "386", "286", "langsam", "xt"]


def absturz_bericht(l, dauer):
    """Was stand auf dem Bildschirm, als das Spiel nach wenigen Sekunden aufgehoert hat? -> dict oder None"""
    zeilen = absturz.schirm_lesen(l["schirm"])
    d = absturz.diagnose(zeilen)
    if not d and (dauer >= 6 or not zeilen):
        return None    # nichts Auffaelliges (z.B. schnell selbst beendet)
    s = next((x for x in lade_spiele() if x["id"] == l.get("id")), {})
    if not d:
        d = {"grund": "Das Spiel hat sich gleich nach dem Start wieder beendet.",
             "rat": "Oft hilft es, einmal das Setup des Spiels zu starten." if s.get("setup")
             else "Unter „Technik“ eine andere Startdatei probieren.",
             "loesung": "setup" if s.get("setup") else None, "meldung": ""}
    if d["loesung"] == "setup" and not s.get("setup"):
        d["loesung"] = None
    if d["loesung"] == "langsamer" and tempo_von(s) == TEMPO_REIHE[-1]:
        d["loesung"] = None
    return {"id": l.get("id"), "name": l.get("name"), "sekunden": round(dauer, 1),
            "bildschirm": absturz.letzte_zeilen(zeilen), **d}


def loesung_anwenden(s, loesung):
    """Eine Loesung in den Spiel-Eintrag schreiben (ohne zu speichern) -> Beschreibung oder None"""
    if loesung == "langsamer":
        jetzt = tempo_von(s)
        i = TEMPO_REIHE.index(jetzt) if jetzt in TEMPO_REIHE else 0
        if i + 1 >= len(TEMPO_REIHE):
            return None
        s["tempo"] = TEMPO_REIHE[i + 1]
        s["tempo_gewaehlt"] = True
        return f"Tempo „{TEMPO_REIHE[i + 1]}“"
    if loesung == "loadfix" and not s.get("loadfix"):
        s["loadfix"] = True
        return "Speicher-Trick (LOADFIX)"
    return None


def hilfe_anwenden(sid, loesung):
    """Knopf im Absturz-Fenster: Loesung speichern und das Spiel gleich noch einmal starten."""
    spiele = lade_spiele()
    s = next((x for x in spiele if x["id"] == sid), None)
    if not s:
        raise RuntimeError("Spiel nicht gefunden.")
    was = loesung_anwenden(s, loesung)
    if not was:
        raise RuntimeError("Dafür kenne ich leider keine weitere Lösung.")
    speichere_spiele(spiele)
    STARTER.starte(s, s["start"])
    return {"ok": True, "was": was}


PROBE_SEKUNDEN = 12


def _probe_lauf(s):
    """Spiel einmal unsichtbar starten -> None (laeuft), "kaputt" (DOSBox selbst ging nicht)
    oder (zeilen, diagnose) bei Abbruch."""
    ordner = absturz.schirm_ordner(DATEN / "schirm_probe")
    soundkarte_angleichen(s)
    pfad = DATEN / "probe.conf"
    # unsichtbar heisst: nie Vollbild – DOSBox bricht mit fullscreen=true unter SDL "dummy" sofort ab
    # ("Error putting the mouse into relative mode")
    conf = baue_dosbox_conf(s, s["start"], schirm=ordner).replace("fullscreen=true", "fullscreen=false", 1)
    pfad.write_text(conf, encoding="utf-8")
    # kein Fenster, kein Ton: SDL-Treiber "dummy"
    umgebung = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
    beginn = time.time()
    p = subprocess.Popen([dosbox_programm(), "-noprimaryconf", "-nolocalconf", "-conf", str(pfad)],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=str(DATEN), env=umgebung)
    try:
        p.wait(timeout=PROBE_SEKUNDEN)
    except subprocess.TimeoutExpired:
        p.kill()
        p.wait()
        return None
    zeilen = absturz.schirm_lesen(ordner)
    if not zeilen and time.time() - beginn < 2:
        return "kaputt"
    return zeilen, absturz.diagnose(zeilen)


def startprobe(sid, aufgabe=None):
    """Neues Spiel einmal unsichtbar ausprobieren. Bricht es ab, probiert die Dave Box bekannte
    Loesungen (langsameres Tempo, Speicher-Trick) gleich selbst aus und behaelt die, die hilft.
    -> {"ok": True, "angepasst": [...]} / {"ok": False, ...Absturz-Bericht} / None (nicht geprueft)"""
    # Miyoo: kein unsichtbarer Probelauf (SDL "dummy" gibt es dort nicht; dosbox_programm() ist das Startskript,
    # das mit den PC-Angaben DOSBox ohne Spiel-Konfiguration sichtbar startete und nach dem Abbruch haengen liess)
    if SIMULIERT or MIYOO or STARTER.status() or not dosbox_programm():
        return None
    spiele = lade_spiele()
    s = next((x for x in spiele if x["id"] == sid), None)
    if not s or s.get("engine") in ("scummvm", "devilutionx") or s.get("windows") or s.get("status") == "installieren" \
            or not s.get("start") or str(s.get("start", "")).lower().endswith(".bat"):
        return None
    probe = dict(s)
    angepasst = []
    letzter = None
    for _runde in range(4):
        if aufgabe:
            aufgabe.text = "Probiere das Spiel kurz aus …" if not angepasst else "Probiere eine Lösung aus …"
        try:
            erg = _probe_lauf(probe)
        except Exception:
            return None
        if erg == "kaputt":
            return None
        if erg is None:                       # laeuft nach 12 s noch: gut
            if angepasst:
                for k in ("tempo", "loadfix"):
                    if k in probe:
                        s[k] = probe[k]
                speichere_spiele(spiele)
            return {"ok": True, "angepasst": angepasst}
        zeilen, d = erg
        l = {"id": sid, "name": s["name"], "schirm": str(DATEN / "schirm_probe")}
        letzter = absturz_bericht(l, 0) or {"id": sid, "name": s["name"], "grund": "Das Spiel hat sich gleich wieder beendet.",
                                            "rat": "", "loesung": None, "meldung": "", "bildschirm": zeilen}
        # hoechstens zwei Stufen langsamer (486, 386) – noch langsamer hilft selten
        darf = d and (d["loesung"] == "loadfix" or (d["loesung"] == "langsamer" and len(angepasst) < 2))
        was = loesung_anwenden(probe, d["loesung"]) if darf else None
        if not was:
            break
        angepasst.append(was)
    if not letzter:
        return None
    # nichts hat geholfen: die probierten Loesungen NICHT behalten, Grund melden
    if angepasst and letzter.get("loesung") in ("langsamer", "loadfix"):
        letzter = dict(letzter, loesung=None, rat="Die üblichen Lösungen (" + ", ".join(angepasst) +
                       ") habe ich schon ausprobiert – leider ohne Erfolg.")
    return {"ok": False, "probiert": angepasst, **letzter}


STARTER = Spielstarter()
ki_installieren.einrichten(sys.modules[__name__])
LAN = lan.LanParty(nur_lokal=NUR_LOKAL)
if einstellungen().get("name"):              # eigener Name aus der Ersteinrichtung
    LAN.box_name = einstellungen()["name"]
FREUNDE = freunde.FreundeNetz(ENTWICKLUNG)
# Fernsteuern: der Pi laesst PCs nach Bestaetigung am Bildschirm zu, die Windows-App steuert Pis fern
KOPPLUNG = None if ATTRAPPE else koppeln.Kopplung()
FERN = fernsteuern.Fernsteuerung(DATEN) if sys.platform == "win32" else None
# Spiele 1:1 von der Windows-App auf eine Dave Box uebertragen (Empfang laeuft auf jeder Box)
EMPFANG = uebertragen.Empfang(DATEN, lade_spiele, speichere_spiele, lambda: STARTER.status())
# LAN-Party: das eroeffnete Spiel koennen andere Boxen holen, wenn es ihnen fehlt (nur solange die Party offen ist)
FREIGABE = uebertragen.Freigabe(DATEN)
FREIGABE_PORT = int(os.environ.get("DAVEBOX_FREIGABE_PORT") or uebertragen.FREIGABE_PORT)


def _zuschau_spiel():
    """(Name, Prozess-Nr., pausiert) des laufenden Spiels fuer den Zuschau-Strom – ohne Sperre, nur lesen."""
    l, p = STARTER.laeuft, STARTER.prozess
    if not l:
        return None
    return (l.get("name") or "", p.pid if p is not None else None, bool(l.get("pausiert")))


# Freunde schauen live zu (nur Bild, nur das Spiel, Link mit Geheimcode; am Entwicklungs-PC nur lokal)
ZUSCHAUEN = zuschauen.Zuschauen(_zuschau_spiel, "127.0.0.1" if ENTWICKLUNG else "0.0.0.0",
                                int(os.environ.get("DAVEBOX_ZUSCHAU_PORT") or zuschauen.PORT), FREUNDE.ist_freunde_ip,
                                FREUNDE.eigene_adressen)


def lan_holen(ip, port, schluessel, box, ersetzen=False):
    """Fehlendes (oder anderes) Spiel vom LAN-Gastgeber holen (Hintergrund-Aufgabe) – danach mitspielen."""
    if not lan.ip_gueltig(ip or "") or not schluessel:
        raise RuntimeError("Der Gastgeber bietet das Spiel nicht zum Holen an.")
    return Aufgabe("Spiel vom Gastgeber holen",
                   lambda a: uebertragen.holen(EMPFANG, ip, int(port), str(schluessel), box or ip, a, ersetzen)).als_dict()


# Windows-Firewall: ohne Freigabe kommen Rundruf, IPX und das Holen bei der Windows-App nicht an.
FIREWALL_REGEL = "Dave Box LAN-Party"


def firewall_frei():
    """True = Regel da, False = fehlt, None = kein Windows (dort gibt es nichts freizugeben)."""
    if sys.platform != "win32" or ENTWICKLUNG:
        return None
    if _FIREWALL.get("zeit", 0) > time.time() - 30:
        return _FIREWALL["frei"]
    try:
        r = subprocess.run(["netsh", "advfirewall", "firewall", "show", "rule", f"name={FIREWALL_REGEL}"],
                           capture_output=True, timeout=10, creationflags=0x08000000)
        aus = r.stdout.decode("utf-8", "replace")
        frei = r.returncode == 0 and all(str(p) in aus for p in (zuschauen.PORT, funk.PORT, ki_teilen.PORT))
    except Exception:
        frei = None
    _FIREWALL.update(zeit=time.time(), frei=frei)
    return frei


_FIREWALL = {}


def firewall_freigeben():
    """Regeln anlegen (fragt einmal per Windows-Abfrage nach Admin-Rechten). Nur Heimnetz (LocalSubnet).
    Raeumt dabei Sperr-Regeln weg, die Windows anlegt, wenn man die Firewall-Abfrage fuer Python/DOSBox wegklickt."""
    if sys.platform != "win32":
        raise RuntimeError("Nur in der Windows-App.")
    import ctypes
    befehle = [f'netsh advfirewall firewall delete rule name="{FIREWALL_REGEL}"']
    for prog in {sys.executable, str(Path(sys.executable).with_name("python.exe")),
                 str(Path(sys.executable).with_name("pythonw.exe")), dosbox_programm() or ""}:
        if prog and Path(prog).exists():
            befehle.append(f'netsh advfirewall firewall delete rule name=all dir=in program="{prog}"')
    befehle += [
        f'netsh advfirewall firewall add rule name="{FIREWALL_REGEL}" dir=in action=allow protocol=UDP '
        f'localport={lan.IPX_PORT},{lan.RUF_PORT},{funk.PORT} remoteip=LocalSubnet profile=any',
        f'netsh advfirewall firewall add rule name="{FIREWALL_REGEL}" dir=in action=allow protocol=TCP '
        f'localport={uebertragen.FREIGABE_PORT},{zuschauen.PORT},{ki_teilen.PORT} remoteip=LocalSubnet profile=any']
    r = ctypes.windll.shell32.ShellExecuteW(None, "runas", "cmd.exe", "/c " + " & ".join(befehle), None, 0)
    if r <= 32:
        raise RuntimeError("Die Freigabe wurde nicht erlaubt.")
    for _ in range(60):
        time.sleep(0.5)
        _FIREWALL.clear()
        if firewall_frei():
            return {"ok": True}
    raise RuntimeError("Die Freigabe hat nicht geklappt (Windows-Abfrage abgelehnt?).")


def spiel_uebertragen(sid, adresse, ersetzen=False):
    """Windows-App: Spiel sid an die gekoppelte Dave Box unter adresse schicken (Hintergrund-Aufgabe)."""
    if not FERN and not os.environ.get("DAVEBOX_UEBERTRAG_DIREKT"):
        raise RuntimeError("Übertragen geht nur von der Windows-App aus.")
    s = next((x for x in lade_spiele() if x["id"] == sid), None)
    if not s:
        raise RuntimeError("Spiel nicht gefunden.")
    l = STARTER.status()
    if l and l.get("id") == sid:
        raise RuntimeError("Das Spiel läuft gerade – erst beenden.")
    return Aufgabe("Auf Dave Box übertragen", lambda a: uebertragen.senden(DATEN, s, FERN, adresse, a, ersetzen)).als_dict()


def uebertragen_info(sid):
    s = next((x for x in lade_spiele() if x["id"] == sid), None)
    if not s:
        raise RuntimeError("Spiel nicht gefunden.")
    return uebertragen.info(DATEN, s)


# ---- Spiel an eine andere Dave Box im Netz schicken – kommt nur an, wenn die andere Box annimmt.
# Ablauf: Wir bieten das Spiel in der Freigabe an (eigener Schluessel) und sagen der Box per Rundruf
# Bescheid. Dort erscheint „X möchte dir … schicken“. Nimmt sie an, holt sie es sich (wie bei der LAN-Party).
ANGEBOTE = {}      # an uns: t -> {"t","ip","port","ich","box","spiel","id","mb","zeit"}
GESCHICKT = {}     # von uns: t -> {"an","ip","box","id","name","zeit"}


def schicken_suchen():
    return {"boxen": LAN.boxen_suchen(), "ich": LAN.box_name, "firewall": firewall_frei()}


def spiel_schicken(sid, an, ip, box=None):
    s = next((x for x in lade_spiele() if x["id"] == sid), None)
    if not s:
        raise RuntimeError("Spiel nicht gefunden.")
    if s.get("windows"):
        raise RuntimeError("Spiele für Windows 3.11 lassen sich noch nicht schicken.")
    if s.get("engine") == "devilutionx":
        raise RuntimeError("Diablo lässt sich noch nicht schicken.")
    if not an or not lan.ip_gueltig(ip or ""):
        raise RuntimeError("Diese Dave Box ist nicht mehr erreichbar – bitte neu suchen.")
    a = FREIGABE.anbieten(s, FREIGABE_PORT, "127.0.0.1" if NUR_LOKAL else "0.0.0.0")
    GESCHICKT[a["token"]] = {"an": an, "ip": ip, "box": str(box or ip)[:60], "id": sid, "name": s["name"],
                             "zeit": time.time()}
    LAN.anbieten(an, ip, {"t": a["token"], "port": FREIGABE.port, "box": LAN.box_name, "spiel": s["name"],
                          "id": sid, "engine": s.get("engine", "dos"), "mb": a["gesamt"] // 1_000_000,
                          "dateien": len(a["liste"])})
    return {"t": a["token"]}


def geschickt_liste():
    aus = []
    for t, g in sorted(GESCHICKT.items(), key=lambda x: -x[1]["zeit"]):
        a = FREIGABE.finden(t)
        if not a and time.time() - g["zeit"] > 3600:
            GESCHICKT.pop(t, None)
            continue
        zustand = a["zustand"] if a else "abgelaufen"
        prozent = min(100, a["gesendet"] * 100 // max(a["gesamt"], 1)) if a else 0
        aus.append({"t": t, "box": g["box"], "name": g["name"], "zustand": zustand, "prozent": prozent,
                    "mb": a["gesamt"] // 1_000_000 if a else 0})
    return aus


def schicken_zurueckziehen(t):
    g = GESCHICKT.get(t)
    a = FREIGABE.zurueckziehen(t)
    if g:
        LAN.antworten(g["an"], g["ip"], t, "weg")
    return {"ok": bool(a)}


def _bei_angebot(angebot, ip, ich):
    """Rundruf: eine andere Box moechte uns ein Spiel schicken (wird in /api/status angezeigt)."""
    t = str(angebot.get("t") or "")
    if not re.fullmatch(r"[0-9a-f]{8,64}", t) or not str(angebot.get("spiel") or "").strip():
        return
    try:
        port = int(angebot.get("port"))
    except (TypeError, ValueError):
        return
    if not 1 <= port <= 65535:
        return
    if t not in ANGEBOTE:
        if len(ANGEBOTE) >= 10:                     # nicht vollmuellen lassen
            return
        ANGEBOTE[t] = {"t": t, "ip": ip, "port": port, "ich": ich, "box": str(angebot.get("box") or ip)[:60],
                       "spiel": str(angebot["spiel"])[:120], "id": str(angebot.get("id") or "")[:60],
                       "engine": str(angebot.get("engine") or "dos")[:20],
                       "mb": int(angebot.get("mb") or 0), "zeit": time.time()}


def _bei_antwort(d):
    t = str(d.get("t") or "")
    if d.get("antwort") == "nein" and t in GESCHICKT and GESCHICKT[t]["an"] == d.get("ich"):
        FREIGABE.zurueckziehen(t, "abgelehnt")
    if d.get("antwort") == "weg" and t in ANGEBOTE and ANGEBOTE[t]["ich"] == d.get("ich"):
        ANGEBOTE.pop(t, None)


LAN.bei_angebot = _bei_angebot
LAN.bei_antwort = _bei_antwort
LAN.desktop = DESKTOP


def angebote_status():
    """Angebote an uns, die noch eine Antwort brauchen (Fenster „Annehmen?“)."""
    for t in [t for t, o in ANGEBOTE.items() if time.time() - o["zeit"] > 3600]:
        ANGEBOTE.pop(t, None)
    vorhanden = {s["id"] for s in lade_spiele()} if ANGEBOTE else set()
    return [{"t": o["t"], "box": o["box"], "spiel": o["spiel"], "mb": o["mb"], "vorhanden": o["id"] in vorhanden,
             "holen": bool(o.get("holen"))} for o in sorted(ANGEBOTE.values(), key=lambda o: o["zeit"])]


def angebot_antworten(t, annehmen, ersetzen=False):
    o = ANGEBOTE.get(t)
    if not o:
        raise RuntimeError("Das Angebot gibt es nicht mehr.")
    if not annehmen:
        ANGEBOTE.pop(t, None)
        LAN.antworten(o["ich"], o["ip"], t, "nein")
        return {"ok": True}
    l = STARTER.status()
    if l and l.get("id") == o["id"]:
        raise RuntimeError("Das Spiel läuft gerade – erst beenden.")

    def annehmen_lauf(a):
        o["holen"] = True
        try:
            r = uebertragen.holen(EMPFANG, o["ip"], o["port"], t, o["box"], a, ersetzen)
        finally:
            o["holen"] = False
        if r.get("ok"):
            ANGEBOTE.pop(t, None)
        return r
    return Aufgabe("Spiel annehmen", annehmen_lauf).als_dict()
LAN.weitere_ziele = FREUNDE.rundruf_ziele
LAN.ist_freunde = FREUNDE.ist_freunde_ip


# ---------------------------------------------------------------- Freunde schauen automatisch zu
# Laeuft ein Spiel und ist ein Freunde-Netz verbunden (Einstellung „zuschauen_auto“, Standard an), schaltet
# die Box Zuschauen von selbst ein und ruft alle 2 s „Box X spielt gerade Y“ ins Heimnetz und in die
# Freunde-Netze (mit Zuschau-Code). Dort erscheint ein Hinweis mit „Zuschauen“ – ohne Link verschicken.
_ZUSCHAU_AUTO = {"an": False, "seit_ende": None}


def _zuschau_live():
    if not ZUSCHAUEN.server or not ZUSCHAUEN.code:
        return None
    s = _zuschau_spiel()
    if not s:
        return None
    if not _ZUSCHAU_AUTO["an"] and not einstellungen().get("zuschauen_auto", True):
        return None                     # von Hand eingeschaltet, aber nicht im Netz ankuendigen
    return {"spiel": s[0], "pause": s[2], "port": ZUSCHAUEN.port, "k": ZUSCHAUEN.code}


def _zuschau_auto_schleife():
    while True:
        time.sleep(2)
        try:
            spielt = bool(_zuschau_spiel())
            auto = einstellungen().get("zuschauen_auto", True)
            if spielt and auto and not ZUSCHAUEN.server and (ENTWICKLUNG or FREUNDE.rundruf_ziele()):
                ZUSCHAUEN.an()
                _ZUSCHAU_AUTO.update(an=True, seit_ende=None)
            elif _ZUSCHAU_AUTO["an"] and ZUSCHAUEN.server:
                if spielt and auto:
                    _ZUSCHAU_AUTO["seit_ende"] = None
                elif not auto:
                    ZUSCHAUEN.aus()
                    _ZUSCHAU_AUTO["an"] = False
                else:                          # Spiel vorbei: noch kurz offen lassen (naechstes Spiel)
                    _ZUSCHAU_AUTO["seit_ende"] = _ZUSCHAU_AUTO["seit_ende"] or time.time()
                    if time.time() - _ZUSCHAU_AUTO["seit_ende"] > 60:
                        ZUSCHAUEN.aus()
                        _ZUSCHAU_AUTO.update(an=False, seit_ende=None)
            elif not ZUSCHAUEN.server:
                _ZUSCHAU_AUTO["an"] = False
        except Exception as e:
            print("Zuschauen automatisch:", e, flush=True)


LAN.live_angebot = _zuschau_live

# ---------------------------------------------------------------- Sprechfunk (funk.py)
FUNK = funk.Funk(LAN, LAN.ich, einstellungen, FREUNDE.ist_freunde_ip)

# ---------------------------------------------------------------- Chat mit Freunden
# Nachrichten gehen direkt von Box zu Box (lan.py, mit Empfangsbestaetigung). Verlauf je Freund in chat.json.
CHAT_DATEI = DATEN / "chat.json"
CHAT_SPERRE = threading.Lock()
CHAT_MAX = 300                         # so viele Nachrichten je Freund aufheben


def _chat_laden():
    try:
        return json.loads(CHAT_DATEI.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _chat_speichern(c):
    tmp = CHAT_DATEI.with_suffix(".tmp")
    tmp.write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
    tmp.replace(CHAT_DATEI)


def _chat_text(text):
    text = re.sub(r"[\x00-\x09\x0b-\x1f\x7f]", "", str(text or "")).strip()
    return text[:500]


def _chat_rein(d, ip):
    if not (ipaddress.ip_address(ip).is_private or FREUNDE.ist_freunde_ip(ip)):
        return
    c, wer = d["chat"], str(d.get("ich") or "")[:20]
    if isinstance(c.get("ki"), dict):
        _ki_angebot_rein(wer, str(d.get("box") or ip)[:60], c["ki"])
        return
    if wer not in {b["ich"] for b in LAN.online()}:
        return                         # nur von Boxen, die sich gemeldet haben (gegen Muell-Pakete)
    text = _chat_text(c.get("text"))
    if not wer or not text:
        return
    with CHAT_SPERRE:
        alle = _chat_laden()
        f = alle.setdefault(wer, {"box": "", "nachrichten": [], "ungelesen": 0})
        f["box"] = str(d.get("box") or ip)[:60]
        if any(n["id"] == c["id"] for n in f["nachrichten"][-50:]):
            return                     # Wiederholung eines schon angekommenen Pakets
        f["nachrichten"].append({"id": c["id"], "von": "du", "text": text, "zeit": int(time.time())})
        f["nachrichten"] = f["nachrichten"][-CHAT_MAX:]
        f["ungelesen"] = f.get("ungelesen", 0) + 1
        _chat_speichern(alle)


LAN.bei_chat = _chat_rein

# KI-Angebote von Freunden (ki_teilen.py): {ich_des_besitzers: {"box", "name", "token", "angenommen"}}
KI_FREUNDE_DATEI = DATEN / "ki-freunde.json"


def _ki_freunde_laden():
    try:
        d = json.loads(KI_FREUNDE_DATEI.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _ki_freunde_speichern(d):
    tmp = KI_FREUNDE_DATEI.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    tmp.replace(KI_FREUNDE_DATEI)


def _ki_angebot_rein(wer, box, k):
    """Ein Freund bietet seine KI an. Erst wenn hier jemand „Annehmen“ drueckt, gehen Fragen dorthin –
    sonst koennte sich jedes Geraet im Netz als „KI“ ausgeben und alle Fragen mitlesen."""
    token = str(k.get("token") or "")
    if not wer or not 16 <= len(token) <= 80:
        return
    with CHAT_SPERRE:
        alle = _ki_freunde_laden()
        alt = alle.get(wer) or {}
        alle[wer] = {"box": box, "name": str(k.get("name") or "KI")[:30], "token": token,
                     "angenommen": bool(alt.get("angenommen") and alt.get("token") == token)}
        _ki_freunde_speichern(alle)


def chat_status(mit=None):
    online = {b["ich"]: b for b in LAN.online()}
    with CHAT_SPERRE:
        alle = _chat_laden()
        if mit and mit in alle and alle[mit].get("ungelesen"):
            alle[mit]["ungelesen"] = 0
            _chat_speichern(alle)
    freunde = {}
    for wer, f in alle.items():
        letzte = (f.get("nachrichten") or [{}])[-1]
        freunde[wer] = {"ich": wer, "box": f.get("box") or wer, "online": wer in online,
                        "ungelesen": f.get("ungelesen", 0), "letzte": letzte.get("text", ""), "zeit": letzte.get("zeit", 0)}
    for wer, b in online.items():
        freunde.setdefault(wer, {"ich": wer, "box": b["box"], "ungelesen": 0, "letzte": "", "zeit": 0})
        freunde[wer].update(online=True, box=b["box"], freunde=b.get("freunde"))
    liste = sorted(freunde.values(), key=lambda x: (not x["online"], -x["zeit"], x["box"].lower()))
    neueste = max((dict(n, wer=w, box=f.get("box")) for w, f in alle.items() for n in f.get("nachrichten", [])[-1:]
                   if n.get("von") == "du"), key=lambda n: n["zeit"], default=None)
    antwort = {"freunde": liste, "ungelesen": sum(x["ungelesen"] for x in liste), "neueste": neueste,
               "ki_angebote": [{"ich": w, "box": a.get("box"), "name": a.get("name")}
                               for w, a in _ki_freunde_laden().items() if not a.get("angenommen")]}
    if mit:
        antwort["nachrichten"] = (alle.get(mit) or {}).get("nachrichten", [])[-100:]
    return antwort


def chat_aktion(daten):
    a = daten.get("aktion")
    if a == "senden":
        wer, text = str(daten.get("an") or ""), _chat_text(daten.get("text"))
        if not text:
            raise RuntimeError("Die Nachricht ist leer.")
        box = next((b for b in LAN.online() if b["ich"] == wer), None)
        if not box:
            raise RuntimeError("Dieser Freund ist gerade nicht online – Nachrichten gehen nur, wenn beide Boxen an sind.")
        mid = uuid.uuid4().hex[:12]
        with CHAT_SPERRE:
            alle = _chat_laden()
            f = alle.setdefault(wer, {"box": box["box"], "nachrichten": [], "ungelesen": 0})
            f["box"] = box["box"]
            f["nachrichten"].append({"id": mid, "von": "ich", "text": text, "zeit": int(time.time()), "ok": None})
            f["nachrichten"] = f["nachrichten"][-CHAT_MAX:]
            _chat_speichern(alle)

        def schicken():
            ok = LAN.chat_senden(wer, box["ip"], text, mid)
            with CHAT_SPERRE:
                alle = _chat_laden()
                for n in (alle.get(wer) or {}).get("nachrichten", [])[::-1]:
                    if n["id"] == mid:
                        n["ok"] = ok
                        break
                _chat_speichern(alle)
        threading.Thread(target=schicken, daemon=True).start()
        return chat_status(wer)
    if a == "leeren":
        wer = str(daten.get("mit") or "")
        with CHAT_SPERRE:
            alle = _chat_laden()
            alle.pop(wer, None)
            _chat_speichern(alle)
        return chat_status()
    raise RuntimeError("Unbekannte Aktion.")
def _praesenz():
    """Was diese Box bei ihrer Online-Meldung mitschickt: Sprechfunk an? KI fuer welche Freunde?"""
    d = {"funk": True, "funk_port": FUNK.port} if FUNK.an else {}
    if KI_TEILEN.server:               # wer mitbenutzen darf, steht NICHT drin – das weiss nur der Freund selbst
        d.update(ki_teilt=True, ki_port=KI_TEILEN.port, ki_name=_KI_NAME.get("name") or "KI")
    return d


_KI_NAME = {}                          # Name der eigenen KI, von _ki_teilen_schleife nachgefuehrt


LAN.praesenz = _praesenz


def _einstellung(**werte):
    e = einstellungen()
    e.update(werte)
    _einstellungen_schreiben(e)


def _einstellungen_schreiben(e):
    """Erst ganz schreiben, dann tauschen – wer gleichzeitig liest (z. B. der Sprechfunk), sieht nie eine halbe Datei."""
    tmp = EINSTELLUNGEN_DATEI.with_suffix(".tmp")
    tmp.write_text(json.dumps(e, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(EINSTELLUNGEN_DATEI)


def funk_status():
    return {**FUNK.status(), "firewall": firewall_frei(), "online": _online_liste()}


def _online_liste():
    live = {v["ich"]: v for v in LAN.live_liste()}
    return [{"ich": b["ich"], "box": b["box"], "freunde": b.get("freunde"), "funk": b.get("funk"),
             "spiel": (live.get(b["ich"]) or {}).get("spiel")} for b in LAN.online()]


def funk_aktion(daten):
    a = daten.get("aktion")
    if a == "an":
        FUNK.einschalten()
        _einstellung(funk_an=True)
    elif a == "aus":
        FUNK.ausschalten()
        _einstellung(funk_an=False)
    elif a == "stumm":
        FUNK.stumm = bool(daten.get("wert"))
    elif a == "modus" and daten.get("wert") in ("ptt", "dauer"):
        _einstellung(funk_modus=daten["wert"])
    elif a == "lautst" and isinstance(daten.get("wert"), (int, float)):
        _einstellung(funk_lautst=max(0, min(150, int(daten["wert"]))))
    elif a == "taste_lernen":
        t = FUNK.taste.lernen(10)
        if not t:
            raise RuntimeError("Keine Taste gedrückt – bitte nochmal.")
        FUNK.taste.taste = t
        _einstellung(funk_taste=t, funk_modus="ptt")
    else:
        raise RuntimeError("Unbekannte Aktion.")
    return funk_status()

# ---------------------------------------------------------------- Fernsteuern zum Helfen
# Helfer: „Fernsteuern anfragen“ im Zuschau-Fenster -> Nachricht an die Box des Spielers. Dort erscheint
# „X moechte deine Box fernsteuern – Erlauben?“. Nur bei „Erlauben“ bekommt der Helfer ein Geheimnis, mit dem
# er Tasten ans laufende Spiel schicken darf (zuschau_steuern.py). Der Spieler kann es jederzeit beenden.
HILFE = {"frage": None, "antworten": {}}   # frage: {"ich","box","ip","t"}; antworten: ich -> {"s"} / {"nein"} / {"wartet"}


def _hilfe_nachricht(d, ip):
    art = d.get("hilfe")
    if art == "frage":
        if ZUSCHAUEN.server and _zuschau_spiel() and not ZUSCHAUEN.steuern_aktiv():
            HILFE["frage"] = {"ich": d["ich"], "box": str(d.get("box") or ip)[:60], "ip": ip, "t": time.time()}
        else:
            LAN.hilfe_senden(d["ich"], ip, hilfe="nein", grund="kein Spiel")
    elif art == "ja" and isinstance(d.get("s"), str):
        HILFE["antworten"][d["ich"]] = {"s": d["s"][:40], "t": time.time()}
    elif art == "nein":
        HILFE["antworten"][d["ich"]] = {"nein": True, "t": time.time()}
    elif art == "ende":
        HILFE["antworten"][d["ich"]] = {"ende": True, "t": time.time()}


LAN.bei_hilfe = _hilfe_nachricht


def hilfe_aktion(daten):
    a = daten.get("aktion")
    if a == "hilfe_anfragen":                       # Helfer
        v = next((x for x in LAN.live_liste() if x["ich"] == daten.get("ich")), None)
        if not v:
            raise RuntimeError("Diese Box spielt gerade nicht mehr.")
        HILFE["antworten"][v["ich"]] = {"wartet": True, "t": time.time()}
        threading.Thread(target=LAN.hilfe_senden, args=(v["ich"], v["ip"]), kwargs={"hilfe": "frage"}, daemon=True).start()
    elif a == "hilfe_antwort":                      # Spieler
        f = HILFE["frage"]
        HILFE["frage"] = None
        if f:
            if daten.get("ja") is True:
                s = ZUSCHAUEN.steuern_erlauben(f["ip"], f["box"])
                HILFE["helfer"] = f
                LAN.hilfe_senden(f["ich"], f["ip"], hilfe="ja", s=s)
            else:
                LAN.hilfe_senden(f["ich"], f["ip"], hilfe="nein")
    elif a == "hilfe_beenden":                      # Spieler
        st = ZUSCHAUEN.steuern_aktiv()
        ZUSCHAUEN.steuern_beenden()
        h = HILFE.get("helfer")
        if st and h:
            threading.Thread(target=LAN.hilfe_senden, args=(h["ich"], h["ip"]), kwargs={"hilfe": "ende"}, daemon=True).start()
    else:
        raise RuntimeError("Unbekannte Aktion.")
    return _zuschau_antwort()
threading.Thread(target=_zuschau_auto_schleife, daemon=True).start()


def _zuschau_antwort():
    e = einstellungen()
    live = []
    for v in LAN.live_liste():
        h = HILFE["antworten"].get(v["ich"]) or {}
        if h and time.time() - h.get("t", 0) > (1800 if h.get("s") else 60):
            h = {}
        url = f"http://{v['ip']}:{v['port']}/?k={v['k']}"
        live.append(dict(v, url=url + (f"&s={h['s']}" if h.get("s") else ""), steuern=bool(h.get("s")),
                         hilfe="wartet" if h.get("wartet") else "nein" if h.get("nein") else "ende" if h.get("ende") else ""))
    f = HILFE["frage"]
    if f and time.time() - f["t"] > 60:
        HILFE["frage"] = f = None
    st = ZUSCHAUEN.steuern_aktiv()
    return {**ZUSCHAUEN.status(), "firewall": firewall_frei(), "auto": bool(e.get("zuschauen_auto", True)),
            "online": _online_liste(), "funk": {"an": FUNK.an, "sendet": FUNK.an and FUNK.sendet,
                                                "spricht": [x["box"] for x in FUNK.status()["leute"] if x["spricht"]] if FUNK.an else []},
            "automatisch": _ZUSCHAU_AUTO["an"], "live": live,
            "hilfe_frage": {"box": f["box"]} if f else None, "steuert": st["box"] if st else None,
            "steuern_moeglich": zuschau_steuern.moeglich()}


# Fassung eines Spiels fuer die LAN-Party: Im Netz spielen geht nur, wenn beide Boxen dieselbe Fassung
# haben (gleiche Version, gleiche Patches) – sonst laufen die Spiele auseinander oder finden sich nicht.
# Fingerabdruck aus den Programmdateien (Name, Groesse, Anfang + Ende des Inhalts); Spielstaende und
# Einstellungen zaehlen nicht mit.
FASSUNG_ENDUNGEN = (".exe", ".com", ".ovl", ".ovr", ".dll", ".drv", ".386")
_FASSUNGEN = {}             # id -> (zeit, fassung)


def _ordner_finden(wurzel, ordner):
    """ordner (DOS-Pfad, Trenner Backslash) unter wurzel – Gross/Klein egal (auf dem Pi zaehlt das)."""
    p = Path(wurzel)
    for teil in [x for x in (ordner or "").replace("/", "\\").split("\\") if x]:
        q = p / teil
        if not q.exists() and p.is_dir():
            q = next((x for x in p.iterdir() if x.name.lower() == teil.lower()), q)
        p = q
    return p


def spiel_fassung(eintrag):
    """Kurzer Fingerabdruck der Spielfassung oder None (nichts gefunden)."""
    sid = eintrag["id"]
    alt = _FASSUNGEN.get(sid)
    if alt and time.time() - alt[0] < 60:
        return alt[1]
    teile = []
    laufwerk = eintrag.get("laufwerk") or ("C" if eintrag.get("c_ordner") else "D")
    if laufwerk == "D" and eintrag.get("cds"):
        # Spiel laeuft von der CD: deren Programmdateien
        try:
            teile = [(d["pfad"].upper(), d["groesse"]) for d in assistent.iso_dateien(CD_ORDNER / eintrag["cds"][0], max_tiefe=6)
                     if not d["ordner"] and d["pfad"].lower().endswith(FASSUNG_ENDUNGEN)]
        except Exception:
            teile = []
    else:
        if laufwerk == "C" and eintrag.get("c_ordner"):
            wurzel = c_wurzel(eintrag)
        elif laufwerk == "A" and eintrag.get("installquelle"):
            wurzel = INSTALLQ / eintrag["installquelle"]
        else:
            wurzel = LAUFWERK_D
        basis = _ordner_finden(wurzel, eintrag.get("ordner"))
        if basis.is_dir():
            for d in sorted(basis.rglob("*"))[:5000]:
                if d.is_file() and d.suffix.lower() in FASSUNG_ENDUNGEN:
                    try:
                        g = d.stat().st_size
                        with open(d, "rb") as f:
                            probe = f.read(65536)
                            if g > 131072:
                                f.seek(g - 65536)
                                probe += f.read(65536)
                        teile.append((d.relative_to(basis).as_posix().upper(), g, hashlib.sha1(probe).hexdigest()[:16]))
                    except OSError:
                        pass
    fassung = hashlib.sha1(json.dumps(sorted(teile)).encode()).hexdigest()[:12] if teile else None
    _FASSUNGEN[sid] = (time.time(), fassung)
    return fassung


def lan_eroeffnen(sid):
    eintrag = next((s for s in lade_spiele() if s["id"] == sid), None)
    if not eintrag or not eintrag.get("start"):
        raise RuntimeError("Spiel nicht gefunden.")
    if eintrag.get("engine") == "scummvm":
        raise RuntimeError("ScummVM-Spiele haben keinen Netzwerk-Modus.")
    if eintrag.get("engine") == "devilutionx":
        raise RuntimeError("Diablo hat seinen eigenen Mehrspieler-Modus (im Spiel unter „Mehrspieler“).")
    STARTER.starte(eintrag, eintrag["start"], lan_rolle={"rolle": "server", "port": lan.IPX_PORT})

    def ankuendigen():
        # Freigabe packen und Fassung berechnen dauert (auf dem Miyoo viele Sekunden): im Hintergrund,
        # sonst wartet die Oberfläche auf die Antwort, hält den Bildschirm fest und DOSBox kommt nicht hoch
        try:
            holen = FREIGABE.starten(eintrag, FREIGABE_PORT, "127.0.0.1" if NUR_LOKAL else "0.0.0.0")
        except Exception as e:
            print("LAN-Freigabe:", e, file=sys.stderr)
            holen = None
        if STARTER.status():
            LAN.eroeffnen(eintrag, spiel_fassung(eintrag), holen)

    threading.Thread(target=ankuendigen, daemon=True).start()
    return STARTER.laeuft


def lan_mitspielen(sid, ip, port=None, box=None):
    eintrag = next((s for s in lade_spiele() if s["id"] == sid), None)
    if not eintrag or not eintrag.get("start"):
        raise RuntimeError("Dieses Spiel gibt es in deiner Dave Box nicht.")
    if not lan.ip_gueltig(ip or ""):
        raise RuntimeError("Das ist keine gültige IP-Adresse (Beispiel: 192.168.178.42).")
    STARTER.starte(eintrag, eintrag["start"],
                   lan_rolle={"rolle": "gast", "ip": ip, "port": int(port or lan.IPX_PORT), "box": box or ip})
    return STARTER.laeuft
WLAN = netz.Wlan(ATTRAPPE)
BT = netz.Bluetooth(ATTRAPPE)
FERNWARTUNG = fernwartung.Fernwartung()
ANZEIGE = anzeige.Anzeige(ATTRAPPE, DATEN)
ERSTEINRICHTUNG = ersteinrichtung.Ersteinrichtung(ATTRAPPE, DATEN, WLAN)
PAD = padbruecke.PadBruecke(aktiv=not ATTRAPPE and sys.platform.startswith("linux"))   # Gamepad -> Oberflaeche
ki_helfer.einrichten(DATEN)
ki_andere.einrichten(DATEN)
KI_WAHL = DATEN / "ki-wahl.json"     # welche KI hilft: claude | openai | gemini


# ---------------------------------------------------------------- Windows 3.11
# Windows selbst bringt die Dave Box NICHT mit (nicht lizenzfrei). Der Nutzer
# richtet es einmal aus seinen eigenen Disketten ein; danach laufen alle
# Windows-3.1-Spiele auf diesem gemeinsamen C:.

def windows_bereit():
    return (WINDOWS_C / "WINDOWS" / "WIN.COM").exists()


def windows_ini(name):
    ordner = WINDOWS_C / "WINDOWS"
    return next((p for p in ordner.iterdir() if p.name.upper() == name), ordner / name) if ordner.exists() else ordner / name


def windows_shell(programm):
    """Traegt in SYSTEM.INI ein, was Windows als Oberflaeche startet."""
    ini = windows_ini("SYSTEM.INI")
    text = ini.read_text(encoding="cp1252", errors="replace")
    if re.search(r"(?im)^shell\s*=", text):
        text = re.sub(r"(?im)^shell\s*=.*$", lambda m: "shell=" + programm, text, count=1)
    else:
        text = re.sub(r"(?im)^\[boot\]\s*$", lambda m: "[boot]\nshell=" + programm, text, count=1)
    with open(ini, "w", encoding="cp1252", errors="replace", newline="\r\n") as f:
        f.write(text)


def windows_info():
    """Was ist eingerichtet? Fuer die Oberflaeche."""
    if not windows_bereit():
        return {"bereit": False}
    system = WINDOWS_C / "WINDOWS" / "SYSTEM"
    namen = {p.name.upper() for p in system.iterdir()} if system.exists() else set()
    return {"bereit": True, "quicktime": "QTIM.DLL" in namen or "QTW.DLL" in namen}


def windows_einrichten_starten(qid, relativ):
    """Packt die Windows-Disketten aus und startet Setup in DOSBox."""
    q = finde_quelle(qid)
    quelle = sicherer_pfad(q["pfad"], relativ)

    def arbeit(a):
        if windows_bereit():
            raise RuntimeError("Windows 3.11 ist schon eingerichtet.")
        shutil.rmtree(WINDOWS_QUELLE, ignore_errors=True)
        WINDOWS_QUELLE.mkdir(parents=True)
        if quelle.is_dir():
            disketten = sorted((p for p in quelle.iterdir() if p.is_file() and assistent.ist_diskette(p)),
                               key=lambda p: p.name.lower())
            if not disketten:
                kopieren(quelle, WINDOWS_QUELLE, a, "Kopiere Windows-Dateien")
        elif assistent.ist_diskette(quelle):
            disketten = sorted((p for p in quelle.parent.iterdir() if p.is_file() and assistent.ist_diskette(p)),
                               key=lambda p: p.name.lower())
        elif quelle.suffix.lower() in assistent.ARCHIV_ENDUNGEN:
            a.text = "Packe aus …"
            assistent.entpacken(quelle, WINDOWS_QUELLE)
            innen = assistent.wurzel_ordner(WINDOWS_QUELLE)
            disketten = sorted((p for p in innen.rglob("*") if p.is_file() and assistent.ist_diskette(p)),
                               key=lambda p: p.name.lower())
        else:
            raise RuntimeError("Bitte die Windows-Disketten (Abbilder) oder einen Ordner mit den Windows-Dateien wählen.")
        for i, d in enumerate(disketten):
            a.text = f"Lese Diskette {i + 1} von {len(disketten)} …"
            a.prozent = 10 + 70 * i // max(1, len(disketten))
            assistent.fat12_auspacken(d, WINDOWS_QUELLE)
            if d.parent == WINDOWS_QUELLE or WINDOWS_QUELLE in d.parents:
                d.unlink()
        # Setup kann in einem Unterordner liegen (z.B. aus einer ZIP)
        setup = next((p for p in WINDOWS_QUELLE.rglob("*") if p.name.upper() == "SETUP.EXE"), None)
        if not setup:
            raise RuntimeError("In den Dateien ist kein Windows-Setup (SETUP.EXE). Sind das die Windows-3.11-Disketten?")
        if setup.parent != WINDOWS_QUELLE:
            for p in list(setup.parent.iterdir()):
                shutil.move(str(p), WINDOWS_QUELLE / p.name)
        a.text = "Starte Windows-Setup …"
        a.prozent = 95
        STARTER.starte({"id": "_windows", "name": "Windows 3.11 einrichten", "windows_setup": True}, None)
        return {"setup": True}

    return Aufgabe("Windows 3.11 einrichten", arbeit)


# Die ausgepackten Disketten bleiben liegen (ca. 10 MB): Windows fragt danach,
# wenn spaeter Treiber oder Zubehoer nachinstalliert werden. Bei Windows-Spielen
# im Desktop-Modus liegen sie deshalb auf A:.


# ---------------------------------------------------------------- USB

def usb_sticks():
    """Liste eingesteckter USB-Datentraeger: [{geraet, name, pfad, groesse}]."""
    if DESKTOP:
        return desktop_laufwerke()
    if ATTRAPPE:
        stick = DATEN / "usb-stick"
        if (DATEN / "usb-stick.ein").exists() and stick.exists():
            return [{"geraet": "sda1", "name": "SPIELE-STICK", "pfad": str(stick), "groesse": "16 GB"}]
        return []
    try:
        aus = subprocess.run(["lsblk", "-J", "-o", "NAME,LABEL,RM,TRAN,MOUNTPOINT,FSTYPE,SIZE,TYPE"],
                             capture_output=True, text=True, timeout=5).stdout
        daten = json.loads(aus)
    except Exception:
        return []
    ergebnis = []

    def durchlaufe(geraete, usb):
        for g in geraete:
            ist_usb = usb or g.get("tran") == "usb"
            if ist_usb and g.get("type") == "part" and g.get("fstype"):
                mp = g.get("mountpoint") or einhaengen(g["name"])
                if mp:
                    ergebnis.append({"geraet": g["name"], "name": g.get("label") or g["name"],
                                     "pfad": mp, "groesse": g.get("size", "")})
            durchlaufe(g.get("children", []), ist_usb)

    durchlaufe(daten.get("blockdevices", []), False)
    return ergebnis


def desktop_laufwerke():
    """Desktop-Programm: Wechseldatentraeger und CD/DVD-Laufwerke, die das System schon eingehaengt hat."""
    erg = []

    def groesse(pfad):
        try:
            return f"{shutil.disk_usage(pfad).total / 1e9:.0f} GB"
        except OSError:
            return ""
    if sys.platform == "win32":
        import ctypes
        k = ctypes.windll.kernel32
        k.SetErrorMode(0x0001 | 0x8000)          # kein „Bitte Datentraeger einlegen“-Fenster
        maske = k.GetLogicalDrives()
        for i in range(26):
            if not maske >> i & 1:
                continue
            b = chr(65 + i)
            wurzel = f"{b}:\\"
            if k.GetDriveTypeW(wurzel) not in (2, 5):     # 2 = Wechseldatentraeger, 5 = CD/DVD
                continue
            name = ctypes.create_unicode_buffer(261)
            if not k.GetVolumeInformationW(wurzel, name, 261, None, None, None, None, 0):
                continue                                 # kein Medium eingelegt
            erg.append({"geraet": b.lower(), "name": name.value or f"{b}:", "pfad": wurzel, "groesse": groesse(wurzel)})
        return erg
    nutzer = os.environ.get("USER") or ""
    wurzeln = [Path("/media") / nutzer, Path("/run/media") / nutzer, Path("/media")]
    gesehen = set()
    for w in wurzeln:
        try:
            kinder = sorted(w.iterdir())
        except OSError:
            continue
        for p in kinder:
            try:
                if not p.is_dir() or not os.path.ismount(p) or p.resolve() == Path("/") or p in gesehen:
                    continue
            except OSError:
                continue
            gesehen.add(p)
            erg.append({"geraet": re.sub(r"[^\w.-]", "_", p.name), "name": p.name, "pfad": str(p), "groesse": groesse(p)})
    return erg


def einhaengen(name):
    ziel = USB_WURZEL / name
    try:
        subprocess.run(["sudo", "mkdir", "-p", str(ziel)], check=True, timeout=10)
        subprocess.run(["sudo", "mount", "-o", f"uid={os.getuid()},gid={os.getgid()}",
                        f"/dev/{name}", str(ziel)], check=True, timeout=20)
        return str(ziel)
    except Exception:
        return None


def finde_stick(geraet):
    for s in usb_sticks():
        if s["geraet"] == geraet:
            return s
    raise RuntimeError("USB-Stick nicht gefunden.")


def sicherer_pfad(wurzel, relativ):
    voll = (Path(wurzel) / (relativ or "")).resolve()
    if Path(wurzel).resolve() not in [voll, *voll.parents]:
        raise RuntimeError("Ungültiger Pfad.")
    return voll


# ---------------------------------------------------------------- Quellen (Eingang + USB)

STARTBAR = (".exe", ".com", ".bat")
SPIELDATEI = assistent.ARCHIV_ENDUNGEN + assistent.CD_ENDUNGEN + (".ima", ".vfd", ".flp", ".dsk")


def quellen():
    """Orte, von denen Spiele kommen koennen: Eingangsordner (Netzwerk) und USB-Sticks."""
    liste = []
    if EINGANG.exists():
        liste.append({"id": "eingang", "name": "Eingang", "pfad": str(EINGANG), "art": "eingang"})
    if DESKTOP and (Path.home() / "Downloads").is_dir():
        liste.append({"id": "downloads", "name": "Downloads", "pfad": str(Path.home() / "Downloads"), "art": "eingang"})
    for st in usb_sticks():
        liste.append({"id": "usb:" + st["geraet"], "name": st["name"], "pfad": st["pfad"], "art": "usb",
                      "groesse": st["groesse"]})
    return liste


def finde_quelle(qid):
    for q in quellen():
        if q["id"] == qid:
            return q
    raise RuntimeError("Dieser Speicherort ist nicht mehr da (USB-Stick abgezogen?).")


def datei_liste(qid, relativ):
    q = finde_quelle(qid)
    ordner = sicherer_pfad(q["pfad"], relativ)
    eintraege = []
    for p in sorted(ordner.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower())):
        if p.name.startswith(".") or p.name in ("System Volume Information", "$RECYCLE.BIN"):
            continue
        s = p.suffix.lower()
        if p.is_dir():
            art = "ordner"
        elif s in STARTBAR:
            art = "programm"
        elif s in assistent.ARCHIV_ENDUNGEN:
            art = "archiv"
        elif s in assistent.CD_ENDUNGEN or s in SPIELDATEI:
            art = "diskette" if assistent.ist_diskette(p) else "cd"
        else:
            art = "datei"
        groesse = p.stat().st_size if p.is_file() else None
        eintraege.append({"name": p.name, "art": art, "groesse": groesse})
    return {"quelle": q, "pfad": relativ or "", "eintraege": eintraege}


def datei_loeschen(qid, pfade):
    """Dateien/Ordner im Eingang bzw. auf einem USB-Stick loeschen (endgueltig, kein Papierkorb).
    pfade: ein relativer Pfad oder eine Liste davon. Erst wird alles geprueft, dann geloescht."""
    q = finde_quelle(qid)
    if isinstance(pfade, str):
        pfade = [pfade]
    if not pfade:
        raise RuntimeError("Nichts ausgewählt.")
    l = STARTER.laeuft
    if l and l.get("id") == "direkt":
        raise RuntimeError("Gerade läuft ein Programm von hier. Bitte erst beenden.")
    wurzel = Path(q["pfad"]).resolve()
    ziele = []
    for relativ in pfade:
        ziel = sicherer_pfad(q["pfad"], relativ)
        if ziel == wurzel:
            raise RuntimeError("Der ganze Speicherort lässt sich nicht löschen.")
        ziele.append(ziel)
    fehler, geloescht = [], 0
    for ziel in ziele:
        if not ziel.exists() and not ziel.is_symlink():
            continue                                     # schon weg (z. B. Ordner darueber mitgeloescht)
        try:
            if ziel.is_dir() and not ziel.is_symlink():
                shutil.rmtree(ziel)
            else:
                ziel.unlink()
            geloescht += 1
        except PermissionError:
            fehler.append(f"„{ziel.name}“: nicht erlaubt (Stick schreibgeschützt oder Datei in Benutzung?)")
        except OSError as e:
            fehler.append(f"„{ziel.name}“: {e.strerror or e}")
    if fehler and not geloescht:
        raise RuntimeError("Löschen ging nicht. " + " ".join(fehler))
    return {"ok": not fehler, "geloescht": geloescht, "probleme": fehler}   # nicht "fehler": das hielte api() fuer einen Fehlschlag


def direkt_starten(qid, relativ):
    q = finde_quelle(qid)
    datei = sicherer_pfad(q["pfad"], relativ)
    ordner = datei.parent.relative_to(Path(q["pfad"]).resolve()).as_posix().replace("/", "\\").strip(".")
    eintrag = {"id": "direkt", "name": datei.stem.upper(), "laufwerk": "E", "ordner": ordner}
    STARTER.starte(eintrag, datei.name, {"E": q["pfad"]})


_SEITEN = {}            # Seiten-ID -> (zuletzt gemeldet, letzte Eingabe, zuerst gesehen)
_SEITEN_SPERRE = threading.Lock()


def musik_hier(seite, eingabe):
    """Sind mehrere Oberflaechen offen (Tabs, Vorschau-Fenster), spielt nur die
    zuletzt bediente Musik – sonst laeuft sie doppelt."""
    if not seite:
        return True
    jetzt = time.time()
    with _SEITEN_SPERRE:
        try:
            eingabe = float(eingabe or 0)
        except ValueError:
            eingabe = 0.0
        _SEITEN[seite] = (jetzt, eingabe, _SEITEN.get(seite, (0, 0, jetzt))[2])
        for k in [k for k, (z, _, _e) in _SEITEN.items() if jetzt - z > 15]:
            del _SEITEN[k]
        chef = max(((k, v) for k, v in _SEITEN.items() if jetzt - v[0] <= 5), key=lambda kv: kv[1][1])[0]
    return chef == seite


def freier_platz():
    try:
        DATEN.mkdir(parents=True, exist_ok=True)
        return shutil.disk_usage(DATEN).free
    except Exception:
        return None


# ---------------------------------------------------------------- Aufgaben (laufen im Hintergrund)

class Aufgabe:
    alle = {}
    zaehler = 0

    def __init__(self, titel, arbeit):
        Aufgabe.zaehler += 1
        self.id = str(Aufgabe.zaehler)
        self.titel, self.text, self.prozent = titel, "Bitte warten …", 0
        self.fertig, self.ergebnis, self.fehler = False, None, None
        self.download = None        # bei Downloads: {"name", "bild"} -> Kachel im Menue
        self.abgeholt = False       # Download ist zum Spiel geworden (oder weggeklickt)
        Aufgabe.alle[self.id] = self
        threading.Thread(target=self._laufen, args=(arbeit,), daemon=True).start()

    def _laufen(self, arbeit):
        try:
            self.ergebnis = arbeit(self)
        except Exception as e:
            self.fehler = str(e)
        self.prozent, self.fertig = 100, True

    def als_dict(self):
        return {"id": self.id, "titel": self.titel, "text": self.text, "prozent": self.prozent,
                "fertig": self.fertig, "ergebnis": self.ergebnis, "fehler": self.fehler}

    @staticmethod
    def downloads():
        """Laufende und fertige Downloads, die noch kein Spiel sind (fuer die Kacheln)."""
        return [{"id": a.id, "name": a.download["name"], "bild": a.download["bild"], "text": a.text,
                 "prozent": a.prozent, "fertig": a.fertig, "fehler": a.fehler}
                for a in Aufgabe.alle.values() if a.download and not a.abgeholt]

    @staticmethod
    def download_abholen(token=None, aid=None):
        for a in Aufgabe.alle.values():
            if a.download and (a.id == aid or (token and isinstance(a.ergebnis, dict) and a.ergebnis.get("token") == token)):
                a.abgeholt = True


def download_loeschen(token=None, aid=None):
    """Fertigen Download wegwerfen (z. B. Spiel laesst sich nicht installieren): Kachel weg, Dateien geloescht."""
    r = ANALYSEN.get(token) if token else None
    for a in list(Aufgabe.alle.values()):
        if not a.download:
            continue
        erg = a.ergebnis if isinstance(a.ergebnis, dict) else {}
        if (aid and a.id == str(aid)) or (token and erg.get("token") == token):
            r = r or erg
            a.abgeholt = True
            if getattr(a, "ordner", None):
                (a.ordner / "_auftrag.json").unlink(missing_ok=True)
    if not r:
        raise RuntimeError("Diesen Download gibt es nicht mehr.")
    frei = 0
    ordner = Path(r["download"]) if r.get("download") else None
    if ordner and ordner.resolve().is_relative_to(DOWNLOADS.resolve()) and ordner.is_dir():
        frei = sum(p.stat().st_size for p in ordner.rglob("*") if p.is_file())
        shutil.rmtree(ordner, ignore_errors=True)
    if r.get("token"):
        shutil.rmtree(ARBEIT / r["token"], ignore_errors=True)
        ANALYSEN.pop(r["token"], None)
    return {"ok": True, "frei_mb": frei // 1_000_000}


BILD_ENDUNGEN = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tif", ".tiff"}


def kopieren(quelle, ziel, aufgabe, text, auslassen=()):
    """Kopiert Datei oder Ordner und meldet den Fortschritt (Dateien in `auslassen` nicht)."""
    quelle, ziel = Path(quelle), Path(ziel)
    weg = {Path(p).resolve() for p in auslassen}
    dateien = [quelle] if quelle.is_file() else [p for p in quelle.rglob("*") if p.is_file() and p.resolve() not in weg]
    if not dateien:
        return
    gesamt = sum(p.stat().st_size for p in dateien) or 1
    fertig = 0
    for d in dateien:
        z = ziel if quelle.is_file() else ziel / d.relative_to(quelle)
        z.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(d, z)
        fertig += d.stat().st_size
        aufgabe.prozent = round(fertig * 100 / gesamt)
        aufgabe.text = f"{text} ({fertig // 1_000_000} von {gesamt // 1_000_000} MB)"


# Analysen merken wir uns, bis das Spiel hinzugefuegt ist
ANALYSEN = {}


def analyse_starten(qid, relativ):
    q = finde_quelle(qid)
    quelle = sicherer_pfad(q["pfad"], relativ)

    def arbeit(a):
        token = f"{int(time.time())}{a.id}"
        ordner = ARBEIT / token
        shutil.rmtree(ordner, ignore_errors=True)
        ordner.mkdir(parents=True)
        a.text = "Packe aus …" if quelle.suffix.lower() in assistent.ARCHIV_ENDUNGEN else "Schaue mir die Dateien an …"
        a.prozent = 20
        r = assistent.analysiere(quelle, ordner)
        r["token"] = token
        r["quelle"] = str(quelle)
        scummvm_pruefen(r, ordner, a)
        diablo_pruefen(r, a)
        a.text = "Schaue nach dem Originaltitel …"
        name_berichtigen(r)
        # Doppelt?
        for s in lade_spiele():
            if assistent.name_vorschlag(s["name"]).lower() == r["name"].lower():
                r["hinweise"].insert(0, f"„{s['name']}“ gibt es schon in der Dave Box.")
                r["gleich"] = {"id": s["id"], "name": s["name"], "cds": len(s.get("cds") or [])}
                break
        if not r.get("scummvm") and not r.get("diablo"):
            try:
                r["addon_von"] = addon_suchen(r)
            except Exception:
                r["addon_von"] = None
            if r["addon_von"]:
                av = r["addon_von"]
                r["hinweise"].insert(0, f"Das sieht nach einer Erweiterung für „{av['name']}“ aus (Ordner {av['ordner']}). "
                                        f"Sie wird auf dasselbe Laufwerk C: installiert wie das Hauptspiel.")
        if r.get("scummvm"):
            groesse = sum(p.stat().st_size for p in Path(r["scummvm"]["ordner"]).rglob("*") if p.is_file())
        else:
            groesse = sum(p.stat().st_size for p in Path(r["dateien_ordner"]).rglob("*") if p.is_file()) if r["dateien_ordner"] else 0
            groesse += sum(Path(c).stat().st_size for c in r["cds"] + r["disketten"])
        r["groesse"] = groesse
        r["frei"] = freier_platz()
        if r["frei"] is not None and groesse * 1.2 > r["frei"]:
            r["hinweise"].insert(0, "Achtung: Auf der Dave Box ist dafür kaum noch Platz.")
        ANALYSEN[token] = r
        return r

    return Aufgabe("Spiel prüfen", arbeit)


DAVE_PAKET_BILD = (".png", ".jpg", ".jpeg")


def dave_paket_uebernehmen(r, sid, eintrag):
    """Eigene Spiele/Demos (Reiter „Dave Box“) bringen im Download einen Ordner DAVEBOX mit:
    vorne.png (Front-Cover), hinten.png (Rückseite), info.json (Name, Genre, Jahr, Beschreibung …),
    bild1.png … bild4.png (Bildschirmfotos) und Anleitungen/Lösung (PDF, TXT, MD).
    Das wird hier beim Spiel abgelegt und der Ordner aus den Spieldateien genommen."""
    basis = Path(r.get("dateien_ordner") or "")
    if not basis.is_dir():
        return
    paket = next((x for x in [basis, *basis.iterdir(), *[y for x in basis.iterdir() if x.is_dir() for y in x.iterdir()]]
                  if x.is_dir() and x.name.lower() == "davebox"), None)
    if not paket:
        return
    from PIL import Image
    datei = lambda stamm: next((x for x in paket.iterdir() if x.is_file() and x.stem.lower() == stamm
                                and x.suffix.lower() in DAVE_PAKET_BILD), None)
    try:
        meta = json.loads((paket / "info.json").read_text(encoding="utf-8"))
        if not isinstance(meta, dict):
            meta = {}
    except Exception:
        meta = {}
    # Kachel: Gruppe „Dave Box“ (keine Cover-Suche im Netz), Genre/Jahr aus dem Paket
    eintrag["gruppe"] = "Dave Box"
    if isinstance(meta.get("genre"), str) and 0 < len(meta["genre"].strip()) <= 20:
        eintrag["genre"] = meta["genre"].strip()
    if re.fullmatch(r"(19|20)\d\d", str(meta.get("jahr") or "")):
        eintrag["jahr"] = str(meta["jahr"])
    vorne = datei("vorne") or datei("cover")
    if vorne:
        ICONS.mkdir(parents=True, exist_ok=True)
        for alt in ("png", "jpg"):
            (ICONS / f"{sid}.{alt}").unlink(missing_ok=True)
        with Image.open(vorne) as b:
            b = b.convert("RGB")
            b.thumbnail((1000, 1000))
            b.save(ICONS / f"{sid}.png")
    # Info-Fenster („Rückseite der Packung“)
    ordner = INFO / sid
    shutil.rmtree(ordner, ignore_errors=True)
    ordner.mkdir(parents=True, exist_ok=True)
    info = {"fuer_name": eintrag.get("name"), "sprache": sprache(), "eigen": True,
            "text": str(meta.get("beschreibung") or "").strip(), "text_quelle": "Dave Box", "text_url": None,
            "jahr": eintrag.get("jahr"), "entwickler": [str(meta.get("von") or "Dave")], "verlag": ["Dave Box"],
            "genres": [eintrag["genre"]] if eintrag.get("genre") not in (None, "", "Neu") else [],
            "spieler": meta.get("spieler") if isinstance(meta.get("spieler"), int) else None,
            "bilder": [], "rueckseite": None, "video": None, "stand": INFO_STAND}
    for name, quelle, gross in [("rueckseite", datei("hinten") or datei("rueckseite"), 1400)] + \
            [(f"bild{i}", datei(f"bild{i}"), 640) for i in range(1, 5)]:
        if not quelle:
            continue
        try:
            with Image.open(quelle) as b:
                b = b.convert("RGB")
                b.thumbnail((gross, gross))
                b.save(ordner / f"{name}.jpg", "JPEG", quality=88)
        except Exception as e:
            print("Dave-Paket: Bild nicht lesbar:", quelle.name, e)
            continue
        web = f"/icons/info/{quote(sid)}/{name}.jpg"
        if name == "rueckseite":
            info["rueckseite"] = web
        else:
            info["bilder"].append(web)
    (ordner / "info.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    # Anleitung, Lösung usw. als Handbücher
    texte = [x for x in paket.iterdir() if x.is_file() and x.suffix.lower() in (".pdf", ".txt", ".md", ".htm", ".html")]
    if texte:
        handbuch.sammeln(texte, HANDBUECHER / sid, mit_bildern=False, alle_texte=True)
        loesung = next((x.name for x in texte if re.search(r"l(oe|ö)sung|walkthrough|komplett", x.stem, re.I)), None)
        if loesung:
            eintrag["loesung"] = {"geprueft": time.time(), "stand": LOESUNG_STAND, "datei": loesung, "quelle": "Dave Box"}
    shutil.rmtree(paket, ignore_errors=True)       # gehoert nicht zu den Spieldateien


def handbuecher_uebernehmen(r, sid, eintrag):
    """Mitgeladene Handbuecher, Anleitungen und Scans beim Spiel ablegen."""
    ziel = HANDBUECHER / sid
    # 1) ausdruecklich als Handbuch geladene Dateien (Archive.org); Scan-Archive auspacken
    for h in r.get("handbuecher") or []:
        h = Path(h)
        if not h.exists():
            continue
        if h.suffix.lower() in assistent.ARCHIV_ENDUNGEN:
            ausgepackt = h.parent / ("_" + h.stem)
            try:
                assistent.entpacken(h, ausgepackt)
                handbuch.sammeln([ausgepackt], ziel, mit_bildern=True, alle_texte=True)
            except Exception as e:
                print("Handbuch-Archiv nicht lesbar:", h.name, e)
        else:
            handbuch.sammeln([h], ziel, mit_bildern=True, alle_texte=True)
    # 2) was sonst noch in den Spieldateien steckt (PDFs, MANUAL.TXT, Coverscans …)
    if r.get("dateien_ordner") and Path(r["dateien_ordner"]).exists():
        try:
            handbuch.sammeln([r["dateien_ordner"]], ziel, mit_bildern=True)
        except Exception as e:
            print("Handbuecher suchen:", e)
        # gepackte Scans/Handbuecher in den Spieldateien (ZIP im ZIP) ebenfalls auspacken
        for z in Path(r["dateien_ordner"]).rglob("*"):
            if z.is_file() and z.suffix.lower() in assistent.ARCHIV_ENDUNGEN and SCAN_ARCHIV.search(z.stem):
                ausgepackt = ARBEIT / f"_hb_{sid}" / z.stem
                try:
                    assistent.entpacken(z, ausgepackt)
                    handbuch.sammeln([ausgepackt], ziel, mit_bildern=True, alle_texte=True)
                except Exception as e:
                    print("Handbuch-Archiv nicht lesbar:", z.name, e)
        shutil.rmtree(ARBEIT / f"_hb_{sid}", ignore_errors=True)
    namen = handbuch.eintraege(ziel)
    if namen:
        eintrag["handbuecher"] = namen


def handbuch_entfernen(sid, name):
    """Ein Handbuch bzw. eine Bilder-Sammlung eines Spiels loeschen."""
    if not re.fullmatch(r"[a-z0-9_\-]+", sid or "") or not name or "/" in name.rstrip("/") or ".." in name:
        raise RuntimeError("Ungültiger Name.")
    pfad = sicherer_pfad(HANDBUECHER / sid, name.rstrip("/"))
    if pfad.is_dir():
        shutil.rmtree(pfad)
    elif pfad.is_file():
        pfad.unlink()
    spiele = lade_spiele()
    for s in spiele:
        if s["id"] == sid:
            namen = handbuch.eintraege(HANDBUECHER / sid)
            if namen:
                s["handbuecher"] = namen
            else:
                s.pop("handbuecher", None)
    speichere_spiele(spiele)
    return handbuch.liste(HANDBUECHER / sid)


def handbuecher_auffrischen(s):
    """Nach einer Installation: Anleitungen im installierten Spielordner dazunehmen."""
    if s.get("engine") == "scummvm":
        ordner = SCUMMVM_SPIELE / s.get("s_ordner", s["id"])
    elif s.get("c_ordner"):
        ordner = c_wurzel(s)
    else:
        return
    if not ordner.exists():
        return
    try:
        handbuch.sammeln([ordner], HANDBUECHER / s["id"], mit_bildern=False)
    except Exception as e:
        print("Handbuecher suchen:", e)
    namen = handbuch.eintraege(HANDBUECHER / s["id"])
    if namen:
        s["handbuecher"] = namen
    else:
        s.pop("handbuecher", None)


def neue_id(name):
    klein = name.lower().translate(str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"}))
    basis = re.sub(r"[^a-z0-9]", "", klein)[:16] or "spiel"
    vorhanden = {s["id"] for s in lade_spiele()}
    i, n = basis, 1
    while i in vorhanden or (LAUFWERKE / i).exists():
        n += 1
        i = f"{basis}{n}"
    return i


FARBEN = ["#b02a1e", "#c98a12", "#3c6e2a", "#2f5d8a", "#5a2a7a", "#2a7a8a", "#d0569a", "#7a8a1c", "#8a5a2a", "#555c66"]


def _ki_eigen():
    """Die eigene KI dieser Box (ohne die geteilte eines Freundes) -> (id oder None, Name)."""
    st = ki_helfer.status()
    andere = {a: ki_andere.status(a) for a in ki_andere.ANBIETER}
    try:
        wahl = json.loads(KI_WAHL.read_text(encoding="utf-8")).get("aktiv")
    except (OSError, ValueError):
        wahl = None
    bereit = {"claude": st["da"], **{a: x["angemeldet"] for a, x in andere.items()}}
    aktiv = wahl if bereit.get(wahl) else next((a for a in ("claude", "openai", "gemini") if bereit[a]), None)
    return aktiv, {"claude": "Claude"}.get(aktiv) or (andere.get(aktiv) or {}).get("name")


def _ki_freund():
    """Eine Box im Netz, deren KI-Angebot hier angenommen wurde und die gerade online ist und teilt
    -> Eintrag aus LAN.online() mit "token", oder None."""
    angenommen = {w: a for w, a in _ki_freunde_laden().items() if a.get("angenommen")}
    b = next((b for b in LAN.online() if b.get("ki_teilt") and b["ich"] in angenommen), None)
    return dict(b, token=angenommen[b["ich"]]["token"]) if b else None


def ki_status():
    """Claude-Zustand (wie bisher oben im dict) + ChatGPT/Gemini unter "andere" + gewaehlte KI."""
    st = ki_helfer.status()
    st["claude_da"] = st["da"]
    st["andere"] = {a: ki_andere.status(a) for a in ki_andere.ANBIETER}
    try:
        wahl = json.loads(KI_WAHL.read_text(encoding="utf-8")).get("aktiv")
    except (OSError, ValueError):
        wahl = None
    bereit = {"claude": st["claude_da"], **{a: x["angemeldet"] for a, x in st["andere"].items()}}
    st["wahl"] = wahl
    st["aktiv"] = wahl if bereit.get(wahl) else next((a for a in ("claude", "openai", "gemini") if bereit[a]), None)
    st["angemeldet"] = st["da"] = bool(st["aktiv"])
    st["aktiv_name"] = {"claude": "Claude"}.get(st["aktiv"]) or (st["andere"].get(st["aktiv"]) or {}).get("name")
    st["freund"] = None
    if not st["aktiv"]:
        fr = _ki_freund()
        if fr:                         # keine eigene KI, aber ein Freund teilt seine
            st.update(aktiv="freund", angemeldet=True, da=True, aktiv_name=f"{fr.get('ki_name') or 'KI'} von {fr['box']}",
                      freund={"box": fr["box"], "ich": fr["ich"], "ki": fr.get("ki_name")})
    if not st["da"] and ENTWICKLUNG:
        st.update({"da": True, "demo": True})     # am PC: Probe-Antwort aus den Regeln zeigen
    return st


def ki_konto(daten):
    """Einstellungen → KI-Helfer: anmelden (Konto oder Schluessel), abmelden, KI waehlen."""
    was, anbieter = daten.get("aktion"), daten.get("anbieter") or "claude"
    if anbieter not in ("claude", *ki_andere.ANBIETER):
        raise RuntimeError("Unbekannte KI.")
    if was == "waehlen":
        KI_WAHL.write_text(json.dumps({"aktiv": anbieter}), encoding="utf-8")
    elif anbieter != "claude":
        if was == "schluessel":
            ki_andere.schluessel_setzen(anbieter, daten.get("schluessel"))
            KI_WAHL.write_text(json.dumps({"aktiv": anbieter}), encoding="utf-8")   # gerade eingerichtet -> benutzen
        elif was == "modell":
            ki_andere.modell_setzen(anbieter, daten.get("modell"))
        elif was == "abmelden":
            ki_andere.abmelden(anbieter)
        else:
            raise RuntimeError("Unbekannte Aktion.")
    elif was == "anmelden":
        ki_helfer.LOGIN.starten()
    elif was == "code":
        ki_helfer.LOGIN.code_senden(daten.get("code"))
    elif was == "abbrechen":
        ki_helfer.LOGIN.abbrechen()
    elif was == "schluessel":
        ki_helfer.schluessel_setzen(daten.get("schluessel"))
    elif was == "abmelden":
        ki_helfer.abmelden()
    else:
        raise RuntimeError("Unbekannte Aktion.")
    return ki_status()


def ki_anfrage(system, text, schema, bilder=None, effort=None, netz=False, freund_ok=True):
    """Frage an die gewaehlte KI (Claude, ChatGPT oder Gemini) -> dict, oder None am PC ohne KI (Probe).
    bilder: [(mime, bytes)] – z. B. der DOSBox-Bildschirm fuer „KI installiert für mich“.
    netz: Claude darf dabei im Internet suchen (Websuche)."""
    st = ki_status()
    aktiv = st["aktiv"]
    if aktiv == "freund":
        if not freund_ok:
            return None                # Nebenbei-Arbeit (z. B. Uebersetzen) nicht auf Kosten des Freundes
        fr = _ki_freund()
        if not fr:
            raise RuntimeError("Der Freund, der seine KI teilt, ist gerade nicht online.")
        return ki_teilen.fragen(fr["ip"], fr.get("ki_port"), LAN.ich, fr["token"], system, text, schema,
                                bilder=bilder, effort=effort, netz=netz)
    if aktiv == "claude":
        return ki_helfer.anfrage(system, text, schema, bilder=bilder, effort=effort or "medium", netz=netz)
    if aktiv:
        return ki_andere.anfrage(aktiv, system, text, schema, bilder=bilder)
    if ENTWICKLUNG:
        return None
    raise RuntimeError("Die Dave Box ist bei keiner KI angemeldet (Einstellungen → KI-Helfer).")


# ---------------------------------------------------------------- KI mit Freunden teilen (ki_teilen.py)
def _ki_fuer_freund(system, text, schema, bilder, effort, netz):
    """Frage eines Freundes mit der EIGENEN KI beantworten (nie weiter an einen dritten Freund)."""
    aktiv, _ = _ki_eigen()
    if aktiv == "claude":
        return ki_helfer.anfrage(system, text, schema, bilder=bilder, effort=effort or "medium", netz=netz)
    if aktiv:
        return ki_andere.anfrage(aktiv, system, text, schema, bilder=bilder)
    raise RuntimeError("Die Box deines Freundes ist gerade bei keiner KI angemeldet.")


KI_TEILEN = ki_teilen.Teilen(LAN, lambda: einstellungen().get("ki_teilen") or {}, _ki_fuer_freund,
                             FREUNDE.ist_freunde_ip, DATEN / "ki-teilen.json",
                             bind="127.0.0.1" if ENTWICKLUNG else "0.0.0.0")


def _ki_angebot_schicken(ich):
    """Dem Freund den geheimen Schluessel direkt schicken (mit Empfangsbestaetigung, wie eine Chat-Nachricht)."""
    f = (einstellungen().get("ki_teilen") or {}).get(ich)
    box = next((b for b in LAN.online() if b["ich"] == ich), None)
    if not f or not box or not f.get("token"):
        return
    ok = LAN.chat_senden(ich, box["ip"], "", uuid.uuid4().hex[:12],
                         extra={"ki": {"token": f["token"], "name": _KI_NAME.get("name") or "KI"}})
    if ok:
        frei = dict(einstellungen().get("ki_teilen") or {})
        if ich in frei and frei[ich].get("token") == f["token"]:
            frei[ich] = dict(frei[ich], zugestellt=True)
            _einstellung(ki_teilen=frei)


def _ki_teilen_schleife():
    while True:
        try:
            eigen, name = _ki_eigen()
            _KI_NAME["name"] = name
            KI_TEILEN.abgleichen(eigen)
            if KI_TEILEN.server:       # noch nicht angekommene Angebote nachschicken
                online = {b["ich"] for b in LAN.online()}
                for ich, f in (einstellungen().get("ki_teilen") or {}).items():
                    if not f.get("zugestellt") and ich in online:
                        _ki_angebot_schicken(ich)
        except Exception as e:
            print("KI teilen:", e, flush=True)
        time.sleep(10)


def ki_teilen_status():
    frei = einstellungen().get("ki_teilen") or {}
    online = {b["ich"]: b for b in LAN.online()}
    heute = KI_TEILEN.heute()
    leute = {}
    for ich, f in frei.items():
        leute[ich] = {"ich": ich, "box": f.get("box") or ich, "frei": True, "limit": int(f.get("limit") or 20),
                      "heute": heute.get(ich, 0), "online": ich in online, "zugestellt": bool(f.get("zugestellt"))}
    for ich, b in online.items():
        leute.setdefault(ich, {"ich": ich, "box": b["box"], "frei": False, "limit": 20, "heute": 0})
        leute[ich].update(online=True, box=b["box"], freunde=b.get("freunde"))
    eigen, name = _ki_eigen()
    return {"eigene_ki": bool(eigen), "ki_name": name, "laeuft": bool(KI_TEILEN.server),
            "leute": sorted(leute.values(), key=lambda x: (not x["frei"], not x["online"], x["box"].lower())),
            "firewall": firewall_frei(), "freund": (ki_status().get("freund"))}


def ki_teilen_aktion(daten):
    ich = str(daten.get("ich") or "")[:20]
    e = einstellungen()
    frei = dict(e.get("ki_teilen") or {})
    if daten.get("aktion") == "frei":
        if daten.get("an"):
            box = next((b for b in LAN.online() if b["ich"] == ich), None)
            if not box and ich not in frei:
                raise RuntimeError("Diese Box ist gerade nicht online.")
            limit = max(1, min(200, int(daten.get("limit") or (frei.get(ich) or {}).get("limit") or 20)))
            alt = frei.get(ich) or {}
            frei[ich] = {**alt, "box": (box or {}).get("box") or alt.get("box") or ich, "limit": limit,
                         "token": alt.get("token") or secrets.token_urlsafe(24)}
            _einstellung(ki_teilen=frei)
            KI_TEILEN.abgleichen(_ki_eigen()[0])
            if not alt.get("zugestellt"):
                threading.Thread(target=_ki_angebot_schicken, args=(ich,), daemon=True).start()
            return ki_teilen_status()
        frei.pop(ich, None)
    elif daten.get("aktion") == "annehmen":          # als Freund: Angebot annehmen oder ablehnen/beenden
        von = str(daten.get("von") or "")[:20]
        with CHAT_SPERRE:
            alle = _ki_freunde_laden()
            if von in alle and daten.get("ja"):
                alle[von]["angenommen"] = True
            else:
                alle.pop(von, None)
            _ki_freunde_speichern(alle)
        return ki_teilen_status()
    else:
        raise RuntimeError("Unbekannte Aktion.")
    _einstellung(ki_teilen=frei)
    KI_TEILEN.abgleichen(_ki_eigen()[0])
    return ki_teilen_status()


def ki_aufgabe(daten):
    """KI hilft beim Suchen: „eigene“ = welches meiner Spiele ist gemeint, „archiv“ = was suche ich im Archiv."""
    art, text = daten.get("aufgabe"), (daten.get("text") or "").strip()
    if not text:
        raise RuntimeError("Bitte erst beschreiben, was du suchst.")
    if art not in ("eigene", "archiv"):
        raise RuntimeError("Unbekannte Aufgabe.")

    def arbeit(a):
        a.text = "Die KI denkt nach …"
        if art == "eigene":
            spiele = lade_spiele()
            v = ki_anfrage(ki_helfer.SYSTEM_SUCHE, ki_helfer.such_text(text, spiele), ki_helfer.SCHEMA_SUCHE)
            if v is None:       # Probe am PC: einfache Wortsuche
                time.sleep(1)
                worte = [w for w in re.findall(r"\w{3,}", text.lower())]
                v = {"erklaerung": "(Probe-Antwort am PC – hier ist keine KI eingerichtet.)",
                     "ids": [s["id"] for s in spiele if any(w in s["name"].lower() for w in worte)]}
            return ki_helfer.such_pruefen(v, spiele)
        v = ki_anfrage(ki_helfer.SYSTEM_ARCHIV, ki_helfer.archiv_text(text), ki_helfer.SCHEMA_ARCHIV)
        if v is None:
            time.sleep(1)
            v = {"erklaerung": "(Probe-Antwort am PC – hier ist keine KI eingerichtet.) Vielleicht meinst du eins davon:",
                 "titel": ["Lemmings", "The Lost Vikings"], "suchbegriffe": ["Lemmings", "Lost Vikings"]}
        return ki_helfer.archiv_pruefen(v)

    return Aufgabe("KI hilft suchen", arbeit)


def ki_starten(daten):
    """„KI fragen“ im Vorschlag-Fenster -> Aufgabe mit dem geprueften Vorschlag."""
    r = ANALYSEN.get(daten.get("token"))
    if not r:
        raise RuntimeError("Die Prüfung ist abgelaufen. Bitte das Spiel noch einmal auswählen.")

    def arbeit(a):
        a.text = "Die KI schaut sich das Spiel an …"
        a.prozent = 30
        spiele = lade_spiele()
        def ordner_auf_c(s):
            c = c_wurzel(s)
            return sorted(d.name for d in c.iterdir() if d.is_dir()) if c.is_dir() else []
        aktiv = ki_status()["aktiv"]
        if aktiv == "freund":
            return ki_helfer.pruefen(ki_anfrage(ki_helfer.SYSTEM, ki_helfer.installier_text(
                r, spiele, ordner_auf_c, daten.get("frage") or ""), ki_helfer.SCHEMA), r, spiele)
        if aktiv == "claude":
            return ki_helfer.fragen(r, spiele, ordner_auf_c, daten.get("frage") or "")
        if aktiv:
            return ki_andere.fragen(aktiv, r, spiele, ordner_auf_c, daten.get("frage") or "")
        if not ENTWICKLUNG:
            raise RuntimeError("Die Dave Box ist bei keiner KI angemeldet (Einstellungen → KI-Helfer).")
        time.sleep(1.5)
        av = r.get("addon_von")
        return ki_helfer.pruefen({
            "erklaerung": "(Probe-Antwort am PC – hier ist keine KI eingerichtet.) "
                          + (f"Das ist eine Erweiterung für „{av['name']}“. " if av else "")
                          + ("Starte das Installationsprogramm und lass den vorgeschlagenen Zielordner auf C: stehen."
                             if r.get("installer") else "Das Spiel lässt sich direkt starten."),
            "modus": r.get("empfehlung"), "installer_pfad": (r.get("installer") or {}).get("pfad"),
            "installer_ort": (r.get("installer") or {}).get("ort"), "start_pfad": (r.get("start") or {}).get("pfad"),
            "start_ort": (r.get("start") or {}).get("ort"), "erweiterung_von": av and av["id"], "windows_spiel": False,
            "schritte": ["Zielpfad so lassen (C:\…) und Enter drücken.",
                         "Soundkarte: Sound Blaster 16, Port 220, IRQ 5, DMA 1.",
                         "Fragt das Programm nach der nächsten CD/Diskette: Strg + F4."]}, r, spiele) | {"demo": True}

    return Aufgabe("KI fragen", arbeit)


def ki_chat_starten(daten):
    """KI-Assistent (Knopf „KI“ in der Leiste): Frage + Verlauf -> Antwort und gepruefte Aktionen.
    Die Aktionen fuehrt die Oberflaeche aus (web/ki_chat.js), nach Rueckfrage, wo noetig."""
    frage = re.sub(r"\s+", " ", str(daten.get("chat") or "")).strip()[:500]
    if not frage:
        raise RuntimeError("Bitte erst eine Frage eintippen.")
    verlauf = ki_chat.verlauf_saeubern(daten.get("verlauf"))

    def arbeit(a):
        a.text = "Die KI denkt nach …"
        spiele = lade_spiele()
        laeuft = STARTER.status()
        kurz, genau = ki_chat.spiele_kurz(spiele, frage, verlauf, (laeuft or {}).get("id"))
        zeiten = spielzeit_laden()
        details = []
        for s in spiele:
            if s.get("id") not in genau:
                continue
            extra = {"cds": s.get("cds"), "disketten": s.get("disketten"), "handbuecher": s.get("handbuecher"),
                     "spielzeit_minuten": round((zeiten.get(s["id"]) or {}).get("sekunden", 0) / 60)}
            if s.get("c_ordner") and s.get("engine") != "scummvm":
                c = c_wurzel(s)
                extra["festplatte_c"] = str(c)
                try:
                    extra["ordner_auf_c"] = sorted(d.name for d in c.iterdir() if d.is_dir())[:12]
                except OSError:
                    pass
            details.append(ki_chat.spiel_genau({**s, "tempo": tempo_von(s)}, extra))
        try:
            upd = update_status(pruefen=False)
            upd = {"version": upd.get("version"), "neu_verfuegbar": len(upd.get("neu") or []), "kanal": upd.get("kanal")}                 if upd.get("da") else {"geht_nicht": upd.get("grund")}
        except Exception:
            upd = {}
        wlan = {"da": False} if DESKTOP else WLAN.status()
        frei = freier_platz()
        lage = {
            "geraet": "Windows-App" if DESKTOP else ("Entwicklungs-PC (Probe)" if ATTRAPPE else "Dave Box (Raspberry Pi)"),
            "version": upd, "datenordner": str(DATEN),
            "laufendes_spiel": {k: laeuft.get(k) for k in ("id", "name", "pausiert", "cds", "cd_pos", "disketten")
                                if laeuft.get(k) is not None} if laeuft else None,
            "spiele_anzahl": len(kurz), "spiele": kurz, "spiele_genau": details,
            "downloads": [{"name": d["name"], "prozent": d["prozent"], "fertig": d["fertig"], "fehler": d["fehler"]}
                          for d in Aufgabe.downloads()],
            "wlan": {"an": wlan.get("an"), "verbunden_mit": wlan.get("ssid")} if wlan.get("da") else "nicht vorhanden",
            "lautstaerke": Lautstaerke.lesen(), "frei_gb": round(frei / 1e9, 1) if frei else None,
            "usb_sticks": [x.get("name") for x in usb_sticks()],
            "ki": ki_status().get("aktiv_name"),
            "offenes_fenster": str(daten.get("fenster") or "")[:60] or None,
            "letzter_absturz": {k: str(v)[:300] for k, v in daten["absturz"].items()
                                if k in ("name", "grund", "rat", "meldung", "loesung") and v}
                               if isinstance(daten.get("absturz"), dict) else None,
        }
        text = ki_chat.lage_text(lage, frage, verlauf)
        v = ki_anfrage(ki_chat.system(einstellungen().get("sprache") or "de"), text, ki_chat.SCHEMA)
        if v is None:          # Entwicklungs-PC ohne KI: Regeln statt KI
            time.sleep(0.8)
            v = ki_chat.probe(frage, spiele, laeuft)
        return ki_chat.pruefen(v, spiele, laeuft)

    return Aufgabe("KI-Assistent", arbeit)


def hinzufuegen_starten(daten):
    r = ANALYSEN.get(daten.get("token"))
    if not r:
        raise RuntimeError("Die Prüfung ist abgelaufen. Bitte das Spiel noch einmal auswählen.")
    Aufgabe.download_abholen(token=daten.get("token"))
    name = (daten.get("name") or r["name"]).strip()
    modus = daten.get("modus") or r["empfehlung"]
    start = daten.get("start")          # {"pfad","ort"} oder None
    setup = daten.get("setup")
    installer = daten.get("installer") or r.get("installer")

    def scummvm_hinzufuegen(a):
        sid = neue_id(name)
        sv = r["scummvm"]
        quelle_sv = Path(sv["ordner"])
        ziel = SCUMMVM_SPIELE / sid
        SCUMMVM_SPIELE.mkdir(parents=True, exist_ok=True)
        if ARBEIT in quelle_sv.parents:
            a.text = "Lege die Spieldateien ab …"
            shutil.move(str(quelle_sv), str(ziel))       # schon ausgepackt: nur verschieben
        else:
            kopieren(quelle_sv, ziel, a, "Kopiere Spieldateien")   # Ordner des Nutzers: kopieren
        if quelle_sv.name == "cd" and len(r.get("cds") or []) > 1:
            # Spiele auf mehreren CDs (z.B. Baphomets Fluch): ScummVM braucht alle CDs in einem Ordner
            scummvm_cds_zusammenfuehren(ziel, r["cds"][1:], ARBEIT / r["token"], a)
        eintrag = {"id": sid, "name": name, "genre": daten.get("genre") or "Neu", "engine": "scummvm",
                   "scummvm_id": sv["id"], "s_ordner": sid, "start": "ScummVM",
                   "farbe": FARBEN[sum(map(ord, name)) % len(FARBEN)], "maus": True, "neu": True,
                   "name_geprueft": True}       # Vorschlag war schon berichtigt (oder selbst getippt)
        handbuecher_uebernehmen(r, sid, eintrag)
        if r.get("archiv_id"):
            eintrag["archiv_id"] = r["archiv_id"]
        spiele = lade_spiele()
        spiele.append(eintrag)
        speichere_spiele(spiele)
        auto_cover(a, sid, r.get("vorschaubild"))
        if r.get("download"):
            shutil.rmtree(r["download"], ignore_errors=True)
        shutil.rmtree(ARBEIT / r["token"], ignore_errors=True)
        ANALYSEN.pop(r["token"], None)
        return {"id": sid, "installieren": False}

    def diablo_hinzufuegen(a):
        d = r["diablo"]
        spiele = lade_spiele()
        neu = []
        ziel_id = None
        if not d["diablo"] and not d["spawn"]:
            # nur Hellfire: Spieldaten von einem vorhandenen Diablo dazunehmen
            haupt = next((s for s in spiele if s.get("engine") == "devilutionx" and s.get("diablo_art") == "diablo"), None)
            if not haupt:
                raise RuntimeError("Hellfire braucht die Spieldaten von Diablo (DIABDAT.MPQ). Bitte zuerst Diablo "
                                   "hinzufügen – oder beide CDs zusammen.")
            ziel_id = haupt["d_ordner"]
        a.text = "Lade DevilutionX …"
        try:
            diablo.herunterladen(DATEN, a)       # Windows: einmal holen; Pi: kommt per Nachruesten
        except RuntimeError:
            if sys.platform == "win32":
                raise
        sid = neue_id(name)
        ordner = DIABLO_SPIELE / (ziel_id or sid)
        diablo.kopieren(r, ordner, a)
        arten = [("diablo", name if d["diablo"] else None), ("spawn", name if d["spawn"] else None),
                 ("hellfire", "Diablo: Hellfire" if (d["diablo"] or d["spawn"]) else name)]
        for art, titel in arten:
            if not titel or (art == "hellfire" and not d["hellfire"]):
                continue
            eid = sid if not neu else neue_id(titel)
            eintrag = {"id": eid, "name": titel, "genre": daten.get("genre") or "Neu", "engine": "devilutionx",
                       "diablo_art": art, "d_ordner": ziel_id or sid, "start": "DevilutionX",
                       "farbe": FARBEN[sum(map(ord, titel)) % len(FARBEN)], "maus": True, "neu": True,
                       "jahr": 1997 if art == "hellfire" else 1996, "name_geprueft": True}
            if r.get("archiv_id"):
                eintrag["archiv_id"] = r["archiv_id"]
            if not neu:
                handbuecher_uebernehmen(r, eid, eintrag)
            spiele.append(eintrag)
            neu.append(eintrag)
        speichere_spiele(spiele)
        for e in neu:
            auto_cover(a, e["id"], r.get("vorschaubild") if e is neu[0] else None)
        if r.get("download"):
            shutil.rmtree(r["download"], ignore_errors=True)
        shutil.rmtree(ARBEIT / r["token"], ignore_errors=True)
        ANALYSEN.pop(r["token"], None)
        return {"id": neu[0]["id"], "installieren": False}

    def arbeit(a):
        if modus == "devilutionx" and r.get("diablo"):
            return diablo_hinzufuegen(a)
        if modus == "scummvm" and r.get("scummvm"):
            return scummvm_hinzufuegen(a)
        sid = neue_id(name)
        eintrag = {"id": sid, "name": name, "genre": daten.get("genre") or "Neu", "c_ordner": sid,
                   "farbe": FARBEN[sum(map(ord, name)) % len(FARBEN)], "maus": bool(daten.get("maus")),
                   "tempo": daten.get("tempo") or "pentium", "neu": True,
                   **({"jahr": daten["jahr"]} if isinstance(daten.get("jahr"), int) and 1975 <= daten["jahr"] <= 2010 else {}),
                   "name_geprueft": True}       # Vorschlag war schon berichtigt (oder selbst getippt)
        addon = daten["addon_von"] if "addon_von" in daten else r.get("addon_von")
        if addon and (LAUFWERKE / addon["c"]).is_dir():
            eintrag["c_von"] = addon["c"]          # Erweiterung: C: des Hauptspiels mitbenutzen
            erweiterung_einordnen(eintrag, addon)
        c = c_wurzel(eintrag)
        c.mkdir(parents=True, exist_ok=True)

        try:
            dave_paket_uebernehmen(r, sid, eintrag)
        except Exception as e:
            print("Dave-Paket:", e)
        handbuecher_uebernehmen(r, sid, eintrag)
        if r.get("archiv_id"):
            eintrag["archiv_id"] = r["archiv_id"]   # fuer "Download-Seite" im Rechtsklick-Menue

        def aufraeumen():
            if r.get("download"):
                shutil.rmtree(r["download"], ignore_errors=True)
        ordner_name = dos_name(name)
        if r["cds"]:
            eintrag["cds"] = []
            for i, cd in enumerate(r["cds"]):
                a.text = f"Kopiere CD {i + 1} …"
                if Path(cd).suffix.lower() == ".nrg":
                    text = f"Wandle Nero-Abbild (CD {i + 1}) in ein CD-Abbild um …"
                    a.text, a.prozent = text, 0

                    def melden(pz, text=text):
                        a.prozent, a.text = pz, f"{text} {pz} %"
                    datei = assistent.cd_vorbereiten(cd, CD_ORDNER / sid, melden)
                else:
                    datei = assistent.cd_vorbereiten(cd, CD_ORDNER / sid)
                eintrag["cds"].append(f"{sid}/{datei}")
        if r["disketten"]:
            eintrag["disketten"] = []
            (DISKETTEN / sid).mkdir(parents=True, exist_ok=True)
            for d in r["disketten"]:
                shutil.copy2(d, DISKETTEN / sid / Path(d).name)
                eintrag["disketten"].append(f"{sid}/{Path(d).name}")
        installieren = modus == "installieren" and installer
        if r["dateien_ordner"]:
            if installieren and installer["ort"] == "dateien":
                # Installationsdateien NICHT nach C:, sondern als A: einlegen –
                # so findet der Installer sie wie auf Diskette und C: bleibt frei.
                kopieren(r["dateien_ordner"], INSTALLQ / sid, a, "Kopiere Installationsdateien")
                eintrag["installquelle"] = sid
            else:
                # Disketten-/CD-Abbilder liegen schon in ihren eigenen Ordnern; Coverscans
                # gehoeren nicht auf die Spiel-Festplatte, wenn ohnehin installiert wird.
                weg = list(r["disketten"]) + list(r["cds"])
                if installieren:
                    weg += [p for p in Path(r["dateien_ordner"]).rglob("*") if p.suffix.lower() in BILD_ENDUNGEN]
                kopieren(r["dateien_ordner"], c / ordner_name, a, "Kopiere Spieldateien", auslassen=weg)
                # Soundkarten-Einstellungen vom alten PC gleich passend machen (auch vor jedem Start)
                soundkarte_angleichen(eintrag)

        def setze_programm(feld, prog):
            if not prog:
                return
            teile = prog["pfad"].split("/")
            if prog["ort"] == "cd":
                eintrag["laufwerk"] = "D"
                eintrag["ordner"] = "\\".join(teile[:-1])
            elif prog["ort"] == "diskette":
                eintrag["laufwerk"] = "A"
                eintrag["ordner"] = ""
            elif eintrag.get("installquelle"):
                eintrag["laufwerk"] = "A"
                eintrag["ordner"] = "\\".join(teile[:-1])
            else:
                eintrag["ordner"] = "\\".join([ordner_name] + teile[:-1])
            eintrag[feld] = teile[-1]

        if installieren:
            eintrag["status"] = "installieren"
            inst = dict(eintrag)
            setze_programm("start", installer)
            inst.update({k: eintrag[k] for k in ("laufwerk", "ordner", "start") if k in eintrag})
            eintrag["installer"] = {k: eintrag[k] for k in ("laufwerk", "ordner", "start") if k in eintrag}
            for k in ("laufwerk", "ordner", "start"):
                eintrag.pop(k, None)
            spiele = lade_spiele()
            spiele.append(eintrag)
            speichere_spiele(spiele)
            auto_cover(a, sid, r.get("vorschaubild"))
            aufraeumen()
            a.text = "Starte das Installationsprogramm …"
            if SIMULIERT:
                # In der Vorschau tun wir so, als haette der Installer nach C:\NAME installiert
                ziel = c / (addon["ordner"] if eintrag.get("c_von") else ordner_name)
                ziel.mkdir(exist_ok=True)
                for datei, groesse in ((f"{ordner_name}.EXE", 200_000), ("SETUP.EXE", 1000)):
                    if not (ziel / datei).exists():     # beim Add-on nichts vom Hauptspiel ueberschreiben
                        (ziel / datei).write_bytes(b"MZ" + b"\0" * groesse)
            vorlage = bool(STARTER.status())   # Spiel laeuft/pausiert: Installer spaeter
            if not vorlage and daten.get("ki"):
                pass                            # „KI installiert für mich“: die KI startet den Installer selbst
            elif not vorlage:
                STARTER.starte(inst, inst["start"])
            shutil.rmtree(ARBEIT / r["token"], ignore_errors=True)   # Disketten/Handbuecher sind kopiert
            ANALYSEN.pop(r["token"], None)
            return {"id": sid, "installieren": True, "vorlage": vorlage, "ki": bool(daten.get("ki")) and not vorlage}

        setze_programm("start", start)
        if setup and setup.get("ort", "dateien") == "dateien" and eintrag.get("ordner", "").startswith(ordner_name):
            # Setup muss im selben Ordner liegen, sonst mit Pfad
            s_teile = setup["pfad"].split("/")
            start_ordner = eintrag["ordner"].split("\\")[1:]
            if s_teile[:-1] == start_ordner:
                eintrag["setup"] = s_teile[-1]
            else:
                eintrag["setup"] = "\\" + "\\".join([ordner_name] + s_teile)
        spiele = lade_spiele()
        spiele.append(eintrag)
        speichere_spiele(spiele)
        auto_cover(a, sid, r.get("vorschaubild"))
        aufraeumen()
        shutil.rmtree(ARBEIT / r["token"], ignore_errors=True)
        ANALYSEN.pop(r["token"], None)
        # Einmal unsichtbar ausprobieren – bricht es ab, gleich bekannte Loesungen versuchen
        a.prozent = 95
        probe = startprobe(sid, a)
        return {"id": sid, "installieren": False, "probe": probe}

    return Aufgabe("Spiel hinzufügen", arbeit)


def nochmal_installieren(sid):
    """Startet das Installationsprogramm eines Spiels noch einmal (z.B. wenn etwas schiefging)."""
    spiele = lade_spiele()
    s = next((x for x in spiele if x["id"] == sid), None)
    if not s:
        raise RuntimeError("Spiel nicht gefunden.")
    if STARTER.status():
        raise RuntimeError("Es läuft gerade schon ein Spiel.")
    installer = s.get("installer")
    if not installer and s.get("disketten"):
        # aeltere Eintraege: Installer auf der ersten Diskette suchen
        installer = {"laufwerk": "A", "ordner": "", "start": "INSTALL.EXE"}
    if not installer:
        raise RuntimeError("Für dieses Spiel kennt die Dave Box kein Installationsprogramm.")
    if installer.get("laufwerk") == "A" and not s.get("disketten") and not (
            s.get("installquelle") and (INSTALLQ / s["installquelle"]).exists()):
        raise RuntimeError("Die Installationsdateien sind nicht mehr da. Bitte das Spiel entfernen und neu hinzufügen.")
    s["status"] = "installieren"
    speichere_spiele(spiele)
    inst = dict(s)
    inst.pop("start_cd", None)
    inst.pop("parameter", None)       # Startparameter gehoeren zum Spiel, nicht zum Installer
    inst.update(installer)
    STARTER.starte(inst, inst["start"])
    return {"id": sid, "installieren": True}


def programme_von(sid):
    """Alle startbaren Programme eines Spiels (fuer Bearbeiten / nach der Installation)."""
    s = next((x for x in lade_spiele() if x["id"] == sid), None)
    if not s:
        raise RuntimeError("Spiel nicht gefunden.")
    if s.get("engine") in ("scummvm", "devilutionx"):
        return {"spiel": {**s, "tempo": tempo_von(s)}, "programme": [], "wurzel_ist_c": False}
    if s.get("c_ordner"):
        wurzel = c_wurzel(s)
    else:
        wurzel = LAUFWERK_D / Path(*(s.get("ordner") or "").split("\\"))
    liste = assistent.programme_im_ordner(wurzel, max_tiefe=4) if wurzel.exists() else []
    for p in liste:
        if p["pfad"].lower().endswith(".exe"):
            p["typ"] = assistent.exe_typ(wurzel / p["pfad"])
    assistent.bewerte(liste, s["name"], wurzel)
    if s.get("c_von"):
        # Erweiterung: das Startprogramm des Hauptspiels ist hier die falsche Wahl
        haupt = next((x for x in lade_spiele() if x.get("c_ordner") == s["c_von"]), None)
        if haupt and haupt.get("start"):
            for p in liste:
                if Path(p["pfad"]).name.upper() == haupt["start"].upper():
                    p["punkte"] -= 20
                    p["hinweis"] = f"startet das Hauptspiel „{haupt['name']}“"
            liste.sort(key=lambda p: -p["punkte"])
    cds = cd_infos(s) if s.get("cds") else []
    return {"spiel": {**s, "tempo": tempo_von(s)}, "programme": liste, "wurzel_ist_c": bool(s.get("c_ordner")), "cds": cds}


def spiel_speichern(daten):
    spiele = lade_spiele()
    s = next((x for x in spiele if x["id"] == daten.get("id")), None)
    if not s:
        raise RuntimeError("Spiel nicht gefunden.")
    if "tempo" in daten and daten["tempo"] != tempo_von(s):
        s["tempo_gewaehlt"] = True         # selbst geaendert: keine Vorgabe mehr fuer dieses Spiel
    for feld in ("name", "genre", "tempo", "parameter", "maus", "jahr", "start_cd"):
        if feld in daten:
            s[feld] = daten[feld]
    if "name" in daten:
        s["name_geprueft"] = True          # selbst umbenannt: die Dave Box aendert den Namen nicht mehr
    if "roehre" in daten:
        if daten["roehre"] in ROEHRE:
            s["roehre"] = daten["roehre"]
        else:
            s.pop("roehre", None)              # wie in den Einstellungen
    for feld in ("start", "setup"):
        if feld in daten:
            wert = daten[feld]
            if not wert:
                s.pop(feld, None)
                continue
            teile = wert.split("/")
            if feld == "start":
                if s.get("c_ordner"):
                    s["laufwerk"] = "C"
                    s["ordner"] = "\\".join(teile[:-1])
                elif len(teile) > 1:
                    s["ordner"] = s.get("ordner", "") + "\\" + "\\".join(teile[:-1])
                s["start"] = teile[-1]
            else:
                if s.get("c_ordner"):
                    s["setup"] = "C:\\" + "\\".join(teile) if len(teile) > 1 else teile[-1]
                else:
                    s["setup"] = "\\".join(teile)
    if s.pop("status", None) == "installieren" and s.get("installquelle"):
        shutil.rmtree(INSTALLQ / s.pop("installquelle"), ignore_errors=True)
    handbuecher_auffrischen(s)
    speichere_spiele(spiele)
    return s


def _cd_spiel(sid, nr, dazu=False):
    """Spiel und CD-Nummer pruefen, bevor eine CD ersetzt wird. dazu=True: nr darf auch die
    naechste freie Nummer sein (CD dazulegen, z. B. bei einem Spiel, das noch gar keine CD hat)."""
    l = STARTER.status()
    if l and l.get("id") == sid:
        raise RuntimeError("Das Spiel läuft gerade – erst beenden.")
    spiele = lade_spiele()
    s = next((x for x in spiele if x["id"] == sid), None)
    if not s:
        raise RuntimeError("Spiel nicht gefunden.")
    if not s.get("cds") and not dazu:
        raise RuntimeError("Dieses Spiel hat keine CD.")
    if s.get("engine") in ("scummvm", "devilutionx"):
        raise RuntimeError("Bei ScummVM- und Diablo-Spielen kann keine CD eingelegt werden.")
    nr = int(nr or 0)
    if not 0 <= nr < len(s.get("cds") or []) + (1 if dazu else 0):
        raise RuntimeError("Diese CD gibt es nicht.")
    return spiele, s, nr


def cd_ersetzen(sid, nr, qid, relativ):
    """Ein CD-Abbild eines Spiels durch ein anderes ersetzen (z. B. eine vollstaendige Fassung mit allen
    Musikspuren statt einer lueckenhaften Kopie). Die neue CD kommt aus einer Quelle (Downloads, USB);
    die Dateien der alten CD werden geloescht."""
    _cd_spiel(sid, nr, dazu=True)
    quelle = sicherer_pfad(finde_quelle(qid)["pfad"], relativ)
    if not quelle.is_file() or quelle.suffix.lower() not in (".cue", ".iso", ".bin", ".img", ".mdf", ".nrg"):
        raise RuntimeError("Das ist kein CD-Abbild (CUE, ISO, BIN, NRG …).")
    nrg = quelle.suffix.lower() == ".nrg"

    def arbeit(a):
        spiele, s, n = _cd_spiel(sid, nr, dazu=True)     # frisch laden: Liste kann sich geaendert haben
        text = "Wandle das Nero-Abbild (NRG) in ein CD-Abbild um …" if nrg else "Kopiere die CD …"
        a.text = text

        def melden(pz):
            a.prozent, a.text = pz, f"{text} {pz} %"
        _cd_einlegen(s, n, quelle, melden)
        speichere_spiele(spiele)
        return {"ok": True, "cd": s["cds"][n], "nrg": nrg,
                "soundtrack": soundtrack.anzahl([CD_ORDNER / c for c in s["cds"]])}
    return Aufgabe("CD einlegen", arbeit).als_dict()


def cd_aus_vorlage(sid, token):
    """Ein fertig geladenes Spiel (Vorlage aus Archive.org) gibt es schon: statt eines zweiten Spiels nur
    seine CDs in das vorhandene Spiel einlegen – CD 1 ersetzt CD 1 usw. Danach ist die Vorlage weg."""
    r = ANALYSEN.get(token or "")
    if not r or not r.get("cds"):
        raise RuntimeError("In diesem Download ist keine CD – oder er ist nicht mehr da.")
    spiele, s, _ = _cd_spiel(sid, 0)
    neu = [Path(c) for c in r["cds"]][:len(s["cds"])]
    for i, quelle in enumerate(neu):
        if not quelle.is_file():
            raise RuntimeError(f"Die Datei {quelle.name} fehlt – bitte noch einmal laden.")
        _cd_einlegen(s, i, quelle)
        speichere_spiele(spiele)
    if r.get("download"):
        shutil.rmtree(r["download"], ignore_errors=True)
    shutil.rmtree(ARBEIT / token, ignore_errors=True)
    ANALYSEN.pop(token, None)
    Aufgabe.download_abholen(token=token)          # Download-Kachel aus dem Menue nehmen
    return {"ok": True, "ersetzt": len(neu), "uebrig": len(r["cds"]) - len(neu),
            "soundtrack": soundtrack.anzahl([CD_ORDNER / c for c in s["cds"]])}


def _cd_einlegen(s, nr, quelle, fortschritt=None):
    """CD nr des Spiels s durch das Abbild quelle ersetzen (alte Dateien weg); speichert nicht.
    nr == Anzahl CDs: die CD kommt dazu."""
    s.setdefault("cds", [])
    alte_dateien = []
    if nr < len(s["cds"]):
        alt = s["cds"][nr]
        ordner = alt.split("/")[0] if "/" in alt else (s.get("c_ordner") or s["id"])
        alt_pfad = CD_ORDNER / alt
        if alt_pfad.suffix.lower() == ".cue" and alt_pfad.exists():
            alte_dateien = [alt_pfad.parent / n for n in assistent.cue_dateien(alt_pfad)]
        alte_dateien.append(alt_pfad)
    else:
        ordner = next((c.split("/")[0] for c in s["cds"] if "/" in c), None) or s["id"]
        s["cds"].append(None)
    neu = assistent.cd_vorbereiten(quelle, CD_ORDNER / ordner, fortschritt)
    neu_pfad = CD_ORDNER / ordner / neu
    behalten = {neu_pfad.resolve()}
    if neu_pfad.suffix.lower() == ".cue":
        behalten |= {(neu_pfad.parent / n).resolve() for n in assistent.cue_dateien(neu_pfad)}
    for p in alte_dateien:
        if p.exists() and p.resolve() not in behalten:
            p.unlink()
    s["cds"][nr] = f"{ordner}/{neu}"


def als_gesehen(sid):
    """Die Marke "NEU" eines Spiels entfernen (angeklickt oder gestartet)."""
    spiele = lade_spiele()
    s = next((x for x in spiele if x["id"] == sid), None)
    if s and s.pop("neu", None):
        speichere_spiele(spiele)
    return {"ok": True}


def spiel_entfernen(sid, dateien):
    spiele = lade_spiele()
    s = next((x for x in spiele if x["id"] == sid), None)
    if not s:
        raise RuntimeError("Spiel nicht gefunden.")
    spiele.remove(s)
    speichere_spiele(spiele)
    for endung in (".png", ".jpg"):  # Kachelbild gehoert zum Eintrag
        (ICONS / (sid + endung)).unlink(missing_ok=True)
    shutil.rmtree(HANDBUECHER / sid, ignore_errors=True)
    shutil.rmtree(ICONS / "scheiben" / sid, ignore_errors=True)   # CD-/Disketten-Fotos
    if dateien and s.get("d_ordner") and not any(x.get("d_ordner") == s["d_ordner"] for x in spiele):
        shutil.rmtree(DIABLO_SPIELE / s["d_ordner"], ignore_errors=True)
        shutil.rmtree(SPIELSTAENDE / sid, ignore_errors=True)
    if dateien and s.get("s_ordner"):
        shutil.rmtree(SCUMMVM_SPIELE / s["s_ordner"], ignore_errors=True)
        shutil.rmtree(SPIELSTAENDE / sid, ignore_errors=True)
    if dateien and s.get("c_ordner"):
        for o in (LAUFWERKE / s["c_ordner"], CD_ORDNER / s["c_ordner"], DISKETTEN / s["c_ordner"], INSTALLQ / s["c_ordner"]):
            shutil.rmtree(o, ignore_errors=True)


# ---------------------------------------------------------------- Archive.org

import urllib.request
import urllib.error
from urllib.parse import quote, urlencode

ARCHIV_SAMMLUNGEN = {
    "software": None,   # gesamte Software auf archive.org (mediatype:software) – Standard
    "alle": "softwarelibrary_msdos",
    "spiele": "softwarelibrary_msdos_games",
    "demoszene": demoszene.SAMMLUNG,
    "archiv": None,     # ganz archive.org, ohne jeden Filter
    "scummvm": None,    # Freeware-Spiele von scummvm.org (eigene Quelle)
    "mya": None,        # DOS-Spiele von myabandonware.com (eigene Quelle, Katalog mya_dos.json)
}
DOWNLOADS = DATEN / "downloads"
KOPF = {"User-Agent": "DaveBox/0.1 (DOS-Spielkiste)"}


def _hole(url, timeout=20):
    with urllib.request.urlopen(urllib.request.Request(url, headers=KOPF), timeout=timeout) as r:
        return r.read()


_ROEMISCH = {"1": "i", "2": "ii", "3": "iii", "4": "iv", "5": "v", "6": "vi", "7": "vii", "8": "viii", "9": "ix", "10": "x"}


def _archiv_wort(w, genau=False):
    """Suchwort fuer archive.org: Zahlen genau (2 auch als II), sonst ganzes Wort bzw. Wortanfang."""
    w = re.sub(r'[\\"()*:]', "", w).lower()
    if not w:
        return "*:*"
    roem = {v: k for k, v in _ROEMISCH.items()}
    if w in _ROEMISCH or w in roem:
        zahl = w if w in _ROEMISCH else roem[w]
        return f"title:({zahl} OR {_ROEMISCH[zahl]})"
    if w.isdigit() or genau:
        return f"title:({w})"
    return f"title:({w}*)"


# Abkuerzungen, die man so tippt, im Titel aber ausgeschrieben stehen
_ARCHIV_KUERZEL = {"c&c": "command conquer", "cnc": "command conquer", "gta": "grand theft auto",
                   "x-com": "x com", "ufo": "ufo"}
# Fuellwoerter, die im Titel oft als Zeichen („&“) oder gar nicht vorkommen
_ARCHIV_FUELL = {"and", "und", "the", "&", "-", "+", "vs", "von", "of", "deutsch", "deutsche", "german", "dt"}
_SPRACH_CODES = {"de": "(ger OR german OR deu OR deutsch)", "en": "(eng OR english)", "fr": "(fre OR fra OR french)",
                 "es": "(spa OR spanish)", "it": "(ita OR italian)", "nl": "(dut OR nld OR dutch)", "pl": "(pol OR polish)"}


def _archiv_woerter(text, anzahl):
    """Suchtext in Woerter: Abkuerzungen ausschreiben, Sonderzeichen und Fuellwoerter weg."""
    text = " " + text.lower() + " "
    if text.strip() == "tie":
        text = " tie fighter "
    for k, v in _ARCHIV_KUERZEL.items():
        text = re.sub(r"(?<![\w&])" + re.escape(k) + r"(?![\w&])", " " + v + " ", text)
    woerter = [w for w in re.split(r"[^\w]+", text) if w and w not in _ARCHIV_FUELL]
    return woerter[:anzahl]


def _archiv_abfrage(q, seite, sortieren=True):
    parameter = [("q", q), ("rows", "40"), ("page", str(max(1, int(seite or 1)))), ("output", "json")] \
        + ([("sort[]", "downloads desc")] if sortieren else []) \
        + [("fl[]", f) for f in ("identifier", "title", "year", "downloads", "creator", "mediatype")]
    antwort = json.loads(_hole("https://archive.org/advancedsearch.php?" + urlencode(parameter))).get("response", {})
    return antwort.get("numFound", 0), antwort.get("docs", [])


def sv_katalog():
    return scummvm_frei.katalog(_hole, DATEN / "scummvm_freeware.json")


def sv_spiel(aid):
    spiel = sv_katalog().get((aid or "")[len(scummvm_frei.PRAEFIX):])
    if not spiel:
        raise RuntimeError("Dieses Spiel gibt es bei scummvm.org nicht (mehr).")
    return spiel


def ist_sv(aid):
    return (aid or "").startswith(scummvm_frei.PRAEFIX)


def eigene_katalog():
    """Eigene Spiele und Demos (Reiter „Dave Box“), Liste aus dem davebox-Repo auf GitHub."""
    return eigene_quelle.katalog(_hole, DATEN / "eigene_spiele.json", HIER / "eigene_spiele.json")


def eigenes_spiel(aid):
    spiel = eigene_katalog().get((aid or "")[len(eigene_quelle.PRAEFIX):])
    if not spiel:
        raise RuntimeError("Dieses Spiel gibt es in der Dave-Box-Liste nicht (mehr).")
    return spiel


def download_url(aid, name):
    """Adresse einer Datei: Archive.org oder (bei "svfrei-…") scummvm.org."""
    q_aid, name = _teile(aid, name)
    if ist_sv(q_aid):
        return scummvm_frei.url(sv_spiel(q_aid), name)
    if eigene_quelle.ist(q_aid):
        return eigene_quelle.url(eigenes_spiel(q_aid), name)
    if mya.ist(q_aid):
        return mya.aufloesen(q_aid, name)[0]
    return f"https://archive.org/download/{quote(q_aid)}/{quote(name)}"


def vorschau_holen(aid, gross=False):
    if mya.ist(aid):
        u = mya.bild_url(aid, gross)
        if not u:
            raise RuntimeError("Kein Bild")
        try:
            return _hole(u, timeout=15)
        except Exception:
            if not gross:
                raise
            return _hole(mya.bild_url(aid), timeout=15)
    if eigene_quelle.ist(aid):
        u = eigene_quelle.bild_url(eigenes_spiel(aid))
        if not u:
            raise RuntimeError("Kein Bild")
        return _hole(u, timeout=15)
    if ist_sv(aid):
        spiel = sv_spiel(aid)
        c = cover_suchen(spiel["titel"], "scummvm")
        if not c:
            raise RuntimeError("Kein Bild")
        return _hole(c["url"], timeout=15)
    if gross:
        # Titelbild (Bildschirmfoto) statt kleinem Vorschaubild
        try:
            return _hole(f"https://archive.org/download/{quote(aid)}/00_coverscreenshot.jpg", timeout=10)
        except Exception:
            pass
    return _hole(f"https://archive.org/services/img/{quote(aid)}", timeout=10)


def archiv_suche(text, sammlung, seite):
    if sammlung == "davebox":
        treffer = eigene_quelle.suche(eigene_katalog(), text)
        return {"anzahl": len(treffer), "treffer": [
            {"id": s["id"], "titel": s["titel"], "jahr": s.get("jahr", ""), "downloads": 0,
             "bild": "/api/archiv/bild?id=" + quote(s["id"]),
             "gruppe": "Demo von Dave" if s.get("art") == "demo" else "Spiel von Dave",
             "text": s.get("text", ""), "demo": False, "art": "software", "quelle": "davebox"} for s in treffer]}
    if sammlung == "scummvm":
        treffer = scummvm_frei.suche(sv_katalog(), text)
        return {"anzahl": len(treffer), "treffer": [
            {"id": s["id"], "titel": s["titel"], "jahr": s.get("jahr", ""), "downloads": 0,
             "bild": "/api/archiv/bild?id=" + quote(s["id"]),
             "gruppe": "Freeware von scummvm.org" + (" · auch auf Deutsch" if any(d["sprache"] == "de" for d in s["dateien"]) else ""),
             "demo": False, "art": "software", "quelle": "scummvm"} for s in treffer]}
    if sammlung == "mya":
        treffer = mya.suche(text)
        seite = max(1, int(seite or 1))
        return {"anzahl": len(treffer), "treffer": [
            {"id": mya.PRAEFIX + s["slug"], "titel": s["titel"], "jahr": s.get("jahr", ""), "downloads": 0,
             "bild": "/api/archiv/bild?id=" + quote(mya.PRAEFIX + s["slug"]), "gruppe": "MyAbandonware",
             "demo": False, "art": "software", "quelle": "mya"} for s in treffer[(seite - 1) * 40:seite * 40]]}
    if sammlung not in ARCHIV_SAMMLUNGEN:
        sammlung = "software"
    seite = max(1, int(seite or 1))
    if sammlung == "archiv":
        # ganz archive.org: Woerter in allen Feldern suchen, nicht nur im Titel
        woerter = _archiv_woerter(text, 6)
        anzahl, docs = _archiv_abfrage(" AND ".join(woerter) if woerter else "mediatype:(software)", seite, sortieren=not woerter)
    else:
        basis = "mediatype:(software)" if sammlung == "software" else f"collection:({ARCHIV_SAMMLUNGEN[sammlung]})"
        teile = _archiv_woerter(text, 5)

        def abfrage(genau):
            woerter = " AND ".join(_archiv_wort(w, genau) for w in teile)
            if sammlung == "demoszene":
                # Demos sucht man auch nach der Gruppe (z.B. "Future Crew")
                gruppe = " AND ".join(_archiv_wort(w, genau).replace("title:", "creator:") for w in teile)
                woerter = f"(({woerter}) OR ({gruppe}))"
            return f"{basis} AND {woerter}"

        if not teile:
            anzahl, docs = _archiv_abfrage(basis, seite)
        else:
            # Erst ganze Woerter ("dune" findet Dune, nicht "Dunex"), beliebteste zuerst.
            # Reicht das nicht fuer eine volle Seite, kommen Treffer mit Wortanfang dahinter.
            anzahl, docs = _archiv_abfrage(abfrage(True), seite)
            if len(docs) < 40:
                n2, docs2 = _archiv_abfrage(abfrage(False), 1 if seite == 1 and not docs else seite)
                if seite == 1 or not docs:
                    bekannt = {d["identifier"] for d in docs}
                    docs += [d for d in docs2 if d["identifier"] not in bekannt][:40 - len(docs)]
                    anzahl = max(anzahl, n2)
            # Versionen in der eigenen Sprache (z.B. deutsche Fassung) nach oben – sonst gehen sie zwischen den
            # meistgeladenen englischen Fassungen unter
            sprache = _SPRACH_CODES.get(einstellungen().get("sprache", "de"))
            if seite == 1 and sprache and sammlung == "software":
                try:
                    _, eigene = _archiv_abfrage(f"{abfrage(True)} AND language:{sprache}", 1)
                except Exception:
                    eigene = []
                eigene = eigene[:6]
                ids = {d["identifier"] for d in eigene}
                docs = eigene + [d for d in docs if d["identifier"] not in ids]
    return {"anzahl": anzahl, "treffer": [
        {"id": d["identifier"], "titel": d.get("title", d["identifier"]), "jahr": str(d.get("year", ""))[:4],
         "downloads": d.get("downloads", 0), "bild": "/api/archiv/bild?id=" + quote(d["identifier"]),
         "gruppe": (d.get("creator")[0] if isinstance(d.get("creator"), list) else d.get("creator")) or "",
         "demo": sammlung == "demoszene", "art": d.get("mediatype", "")}
        for d in docs]}


NUTZBAR = (".zip", ".7z", ".iso", ".cue", ".img", ".ima", ".rar", ".nrg")
HANDBUCH_WORT = re.compile(r"manual|handbuch|anleitung|instruction|guide|booklet|reference|refcard|docs?\b", re.I)


SCAN_ARCHIV = re.compile(r"manual|handbuch|anleitung|booklet|instruction|refcard|map\b|karte", re.I)


def ist_handbuch(name, groesse=0):
    n = name.lower()
    if n.endswith(".pdf"):
        return True
    if n.endswith((".zip", ".7z", ".rar")) and SCAN_ARCHIV.search(Path(n).stem) and 0 < groesse < 40_000_000 \
            and not re.search(r"(^|[_\-\s\[(])(img|ima|disk|disks|iso|cd|raw|kryoflux)([_\-\s\])]|\.|$)", n):
        return True                      # z.B. "Coverscans_300dpi.zip", "Manual.zip" (kleine Ausgabe)
    return n.endswith((".txt", ".doc", ".rtf", ".htm", ".html")) and bool(HANDBUCH_WORT.search(Path(n).stem))


# Was eine Datei in einem archive.org-Eintrag vermutlich ist (fuer die Vorauswahl beim Laden)
_NEBEN = re.compile(r"cover|scan|photo|foto|box[ _-]?(art|scan|front|back)|manual|handbuch|artwork|label|poster|map\b|karte", re.I)
_ROH = re.compile(r"(^|[_\-\s\[(])(raw|kryoflux|kfraw|kfx|flux|scp|stream)([_\-\s\])]|\.|$)", re.I)
_ABBILD = re.compile(r"(^|[_\-\s\[(])(img|ima|disk|disks|images?|dsk|floppy)([_\-\s\])]|\.|$)", re.I)
DATEI_RANG = {"abbild": 0, "": 1, "roh": 2, "neben": 3}


def datei_hinweis(name):
    stamm = Path(name).name
    if _NEBEN.search(stamm):
        return "neben"           # Coverscans, Fotos, Karten – kein Spiel
    if _ROH.search(stamm):
        return "roh"             # Magnet-Rohdaten (KryoFlux o.ae.), nur fuer Spezialisten
    if _ABBILD.search(stamm):
        return "abbild"          # fertige Disketten-/CD-Abbilder
    return ""


HANDBUCH_WOERTER = r"(deutsche\s+)?(manual|handbuch|anleitung|spielanleitung|instructions?|booklet)"


def handbuecher_finden(titel, jahr=None, ohne=()):
    """Sucht auf Archive.org Handbuch-Eintraege zu einem Spiel, z.B. zu "Dune (1992)[3.5][de]"
    die Eintraege "Dune (1992) Handbuch" und "Dune (1992) Manual". Streng: Der Titel muss mit
    dem Spielnamen (und Jahr) beginnen, damit "Dune II" o.ae. nicht mitkommt."""
    m = re.match(r"^\s*(.+?)\s*\((\d{4})\)", titel or "")
    if m:
        name, jahr = m.group(1).strip(), m.group(2)
    else:
        name = assistent.name_vorschlag(titel or "")
    if len(name) < 2 or name == "Neues Spiel":
        return []
    q = f'mediatype:(texts) AND title:("{name}") AND title:(manual OR handbuch OR anleitung OR spielanleitung OR instructions OR booklet)'
    if jahr:
        q += f" AND title:({jahr})"
    try:
        docs = json.loads(_hole("https://archive.org/advancedsearch.php?" + urlencode(
            [("q", q), ("rows", "12"), ("output", "json"), ("fl[]", "identifier"), ("fl[]", "title")])))["response"]["docs"]
    except Exception:
        return []
    muster = re.compile(r"^" + re.escape(name) + (r"\s*\(" + jahr + r"\)" if jahr else "") + r"\s*[-:–]?\s*" + HANDBUCH_WOERTER + r"\b", re.I)
    gefunden = []
    for d in docs:
        t = d.get("title") or ""
        t = t[0] if isinstance(t, list) else t
        if d["identifier"] in ohne or not muster.match(t):
            continue
        try:
            dateien = json.loads(_hole(f"https://archive.org/metadata/{quote(d['identifier'])}")).get("files", [])
        except Exception:
            continue
        pdfs = [f for f in dateien if f.get("name", "").lower().endswith(".pdf") and int(f.get("size") or 0) < 150_000_000]
        # das eingescannte Original bevorzugen, sonst die Textfassung
        pdfs.sort(key=lambda f: (f["name"].lower().endswith("_text.pdf"), f.get("source") != "original"))
        if pdfs:
            f = pdfs[0]
            gefunden.append({"name": f"{d['identifier']}@@{f['name']}", "anzeige": t + ".pdf",
                             "groesse": int(f.get("size") or 0), "original": True, "aus": d["identifier"]})
        if len(gefunden) >= 4:
            break
    return gefunden


def _teile(aid, name):
    """ "anderer-eintrag@@Datei.pdf" -> (anderer-eintrag, Datei.pdf); sonst (aid, name)."""
    if "@@" in name:
        a, n = name.split("@@", 1)
        if re.fullmatch(r"[A-Za-z0-9._\-]+", a):
            return a, n
    return aid, name


def _cue_zusammenfassen(aid, dateien, sonstige):
    """CUE + BIN als ein Eintrag zeigen: Die CUE selbst ist winzig (ein paar hundert Byte), die CD steckt in
    den BIN/IMG-Dateien, die beim Laden ohnehin mitkommen. Der CUE-Eintrag bekommt deren Groesse und einen
    Namen wie „Spiel.cue + .bin“; die Teile verschwinden aus den Listen. Eine BIN ohne CUE wird selbst
    als CD-Abbild angeboten."""
    alle = {x["name"]: x for x in dateien + sonstige}
    weg = set()
    for cue in [x for x in dateien if x["name"].lower().endswith(".cue")]:
        ordner = cue["name"].rsplit("/", 1)[0] + "/" if "/" in cue["name"] else ""
        teile = []
        try:                                     # die CUE ist klein: genau nachsehen, worauf sie zeigt
            text = _hole(f"https://archive.org/download/{quote(aid)}/{quote(cue['name'])}", timeout=10)
            for z in text.decode("latin-1").splitlines():
                m = re.match(r'\s*FILE\s+"?(.+?)"?\s+\w+\s*$', z, re.I)
                if m:
                    teile.append(ordner + m.group(1))
        except Exception:                        # sonst: gleicher Name mit .bin/.img
            stamm = cue["name"][:-4]
            teile = [stamm + e for e in (".bin", ".img", ".BIN", ".IMG")]
        gefunden = []
        for t in teile:
            x = alle.get(t) or next((v for k, v in alle.items() if k.lower() == t.lower()), None)
            if x and x is not cue and x["name"] not in weg:
                gefunden.append(x)
        if not gefunden:
            continue
        weg.update(x["name"] for x in gefunden)
        cue["groesse"] += sum(x["groesse"] for x in gefunden)
        endungen = sorted({Path(x["name"]).suffix.lower() for x in gefunden})
        cue["anzeige"] = Path(cue["name"]).name + (f" + {len(gefunden)} Spuren" if len(gefunden) > 1
                                                   else " + " + "/".join(endungen))
    dateien[:] = [x for x in dateien if x["name"] not in weg]
    sonstige[:] = [x for x in sonstige if x["name"] not in weg]
    # BIN/MDF ohne CUE: selbst ein CD-Abbild (die Box legt beim Einrichten eine CUE dazu)
    for x in [x for x in sonstige if x["name"].lower().endswith((".bin", ".mdf", ".nrg")) and x["groesse"] > 10_000_000]:
        sonstige.remove(x)
        dateien.append(x)


def archiv_dateien(aid):
    if eigene_quelle.ist(aid):
        return eigene_quelle.dateien(eigenes_spiel(aid))
    if mya.ist(aid):
        info = mya.dateien(aid)
        info["handbuecher"] = handbuecher_finden(info["titel"])
        return info
    if ist_sv(aid):
        spiel = sv_spiel(aid)
        info = scummvm_frei.dateien(spiel)
        if not info["handbuecher"]:
            info["handbuecher"] = handbuecher_finden(spiel["titel"] + (f" ({spiel['jahr']})" if spiel.get("jahr") else ""),
                                                     spiel.get("jahr") or None)
        return info
    meta = json.loads(_hole(f"https://archive.org/metadata/{quote(aid)}"))
    dateien, handbuecher, sonstige = [], [], []
    for f in meta.get("files", []):
        name = f.get("name", "")
        if "/" in name and name.lower().startswith("__"):
            continue
        eintrag = {"name": name, "groesse": int(f.get("size") or 0), "original": f.get("source") == "original"}
        if name.lower().endswith(("_jp2.zip", "_jp2.tar")):
            continue                      # Seitenscans von archive.org, kein Spiel
        if eintrag["original"] and ist_handbuch(name, eintrag["groesse"]):
            handbuecher.append(eintrag)
        elif name.lower().endswith(NUTZBAR):
            dateien.append(eintrag)
        elif eintrag["original"] and not re.search(r"(_meta\.xml|_files\.xml|_meta\.sqlite|_reviews\.xml|\.torrent|__ia_thumb\.jpg)$", name.lower()):
            sonstige.append(eintrag)
    _cue_zusammenfassen(aid, dateien, sonstige)
    for d in dateien:
        d["hinweis"] = datei_hinweis(d["name"])
    dateien.sort(key=lambda d: (DATEI_RANG.get(d["hinweis"], 1), not d["original"],
                                not d["name"].lower().endswith(".zip"), -d["groesse"]))
    handbuecher.sort(key=lambda d: d["name"].lower())
    titel = meta.get("metadata", {}).get("title", aid)
    if isinstance(titel, list):
        titel = titel[0]
    sonstige.sort(key=lambda d: d["name"].lower())
    # Handbuecher aus eigenen Archive.org-Eintraegen automatisch dazu (nur wenn hier keine PDF dabei ist)
    if dateien and not any(h["name"].lower().endswith(".pdf") for h in handbuecher):
        jahr = str(meta.get("metadata", {}).get("year", "") or meta.get("metadata", {}).get("date", ""))[:4]
        handbuecher += handbuecher_finden(titel, jahr if jahr.isdigit() else None, ohne=(aid,))
    start = meta.get("metadata", {}).get("emulator_start")
    return {"id": aid, "titel": titel, "dateien": dateien, "handbuecher": handbuecher, "sonstige": sonstige,
            "emulator_start": start[0] if isinstance(start, list) else start}


def archiv_dazu(sid, aid, auswahl):
    """Weitere Dateien eines Archive.org-Eintrags zu einem vorhandenen Spiel laden
    (Handbuecher, Scans, Karten, Texte …) – sie landen unter "Handbuch"."""
    if isinstance(auswahl, str):
        auswahl = [auswahl]
    auswahl = [d for d in (auswahl or []) if d and ".." not in d]
    if not auswahl or not re.fullmatch(r"[A-Za-z0-9._\-]+", aid or ""):
        raise RuntimeError("Bitte mindestens eine Datei auswählen.")
    s = next((x for x in lade_spiele() if x["id"] == sid), None)
    if not s:
        raise RuntimeError("Spiel nicht gefunden.")

    def arbeit(a):
        ordner = ARBEIT / f"_dazu_{sid}"
        shutil.rmtree(ordner, ignore_errors=True)
        ordner.mkdir(parents=True)
        geladen = []
        for i, name in enumerate(auswahl):
            url = download_url(aid, name)
            name = _teile(aid, name)[1]
            ziel = ordner / Path(name).name
            with urllib.request.urlopen(urllib.request.Request(url, headers=KOPF), timeout=60) as r, open(ziel, "wb") as z:
                gesamt = int(r.headers.get("Content-Length") or 0)
                fertig = 0
                while True:
                    block = r.read(256 * 1024)
                    if not block:
                        break
                    z.write(block)
                    fertig += len(block)
                    a.prozent = round((i + (fertig / gesamt if gesamt else 0)) * 90 / len(auswahl))
                    a.text = (f"Lade {Path(name).name}" + (f" ({i + 1} von {len(auswahl)})" if len(auswahl) > 1 else "")
                              + f" … {fertig // 1_000_000} MB" + (f" von {gesamt // 1_000_000} MB" if gesamt else ""))
            geladen.append(ziel)
        a.text = "Packe aus und sortiere ein …"
        a.prozent = 94
        vorher = set(handbuch.eintraege(HANDBUECHER / sid))
        eintrag = {}
        handbuecher_uebernehmen({"handbuecher": [str(p) for p in geladen]}, sid, eintrag)
        shutil.rmtree(ordner, ignore_errors=True)
        spiele = lade_spiele()
        for x in spiele:
            if x["id"] == sid:
                if eintrag.get("handbuecher"):
                    x["handbuecher"] = eintrag["handbuecher"]
                x.setdefault("archiv_id", aid)   # die Download-Seite des Spiels bleibt
        speichere_spiele(spiele)
        neu = [n for n in eintrag.get("handbuecher", []) if n not in vorher]
        return {"neu": neu, "alle": eintrag.get("handbuecher", [])}

    return Aufgabe("Zum Spiel dazuladen", arbeit)


def archiv_start_uebernehmen(r, emulator_start):
    """Archive.org kennt oft das richtige Startprogramm (so startet es das Spiel im Browser).
    Das hat Vorrang vor der eigenen Schaetzung – z.B. Siedler 2: S2.EXE statt SIEDLER2.EXE."""
    name = (_start_aus_meta(emulator_start or "") or "").lower()
    if not name or r.get("empfehlung") == "scummvm":
        return
    treffer = [p for p in r.get("programme", []) if p.get("ort") == "dateien" and Path(p["pfad"]).name.lower() == name]
    if not treffer:
        return
    p = min(treffer, key=lambda p: p["pfad"].count("/"))
    if r.get("start") and r["start"]["pfad"] == p["pfad"]:
        return
    p["rolle"] = "start"
    r["start"] = p
    if r.get("empfehlung") in ("unklar", "installieren") and not r.get("cds") and not r.get("disketten"):
        r["empfehlung"] = "spielen"
    r.setdefault("hinweise", []).insert(0, f"Startprogramm von Archive.org übernommen: {Path(p['pfad']).name}")


def archiv_laden(aid, auswahl, titel=None, handbuecher_wahl=None):
    """Laedt die gewaehlten Dateien (eine oder mehrere) und die Handbuecher des Eintrags
    (handbuecher_wahl: Liste der gewuenschten Namen; None = alle)."""
    if isinstance(auswahl, str):
        auswahl = [auswahl]
    auswahl = [d for d in (auswahl or []) if d]
    if not auswahl or "/" in aid or ".." in aid or any(".." in d for d in auswahl):
        raise RuntimeError("Ungültiger Name.")
    ziel_ordner = DOWNLOADS / aid
    hb_ordner = ziel_ordner / "_handbuch"

    def lade(a, name, ziel, schritt, anzahl):
        """-> Pfad der geladenen Datei (bei MyAbandonware steht der Dateiname erst nach der Weiterleitung fest)."""
        if mya.ist(aid) and "@@" not in name:
            url, echt = mya.aufloesen(aid, name)
            ziel = ziel.with_name(echt)
            name = echt
        else:
            url = download_url(aid, name)
            name = _teile(aid, name)[1]
        # schon angefangen (Server war zwischendurch aus)? -> ab dort weiterladen
        schon = ziel.stat().st_size if ziel.is_file() else 0
        if schon and eigene_quelle.ist(aid):
            schon = 0          # „neueste Fassung“: ein alter Rest koennte von einer frueheren Fassung sein
        kopf = dict(KOPF, Range=f"bytes={schon}-") if schon else KOPF
        try:
            antwort = urllib.request.urlopen(urllib.request.Request(url, headers=kopf), timeout=60)
        except urllib.error.HTTPError as e:
            if e.code != 416:          # 416 = Datei ist schon komplett da
                raise
            return ziel
        weiter = schon and antwort.status == 206
        with antwort as r, open(ziel, "ab" if weiter else "wb") as z:
            geladen = schon if weiter else 0
            gesamt = int(r.headers.get("Content-Length") or 0) + geladen
            while True:
                block = r.read(256 * 1024)
                if not block:
                    break
                z.write(block)
                geladen += len(block)
                anteil = geladen / gesamt if gesamt else 0
                a.prozent = round((schritt + anteil) * 90 / anzahl)
                a.text = (f"Lade {Path(name).name} herunter" + (f" ({schritt + 1} von {anzahl})" if anzahl > 1 else "")
                          + f" … {geladen // 1_000_000} MB" + (f" von {gesamt // 1_000_000} MB" if gesamt else ""))
        return ziel

    def arbeit(a):
        ziel_ordner.mkdir(parents=True, exist_ok=True)
        # Auftrag merken: startet der Server neu, geht der Download dort weiter, statt verloren zu sein
        (ziel_ordner / "_auftrag.json").write_text(
            json.dumps({"aid": aid, "auswahl": auswahl, "titel": titel, "handbuecher": handbuecher_wahl}, ensure_ascii=False), encoding="utf-8")
        try:
            info = archiv_dateien(aid)
        except Exception:
            info = {"titel": aid, "handbuecher": []}
        namen = list(auswahl)
        handbuecher = [h["name"] for h in info.get("handbuecher", []) if h["name"] not in namen
                       and (handbuecher_wahl is None or h["name"] in handbuecher_wahl)]
        geladen = []
        i = 0
        while i < len(namen):
            name = namen[i]
            ziel = ziel_ordner / Path(name).name
            ziel = lade(a, name, ziel, i, len(namen) + len(handbuecher))
            geladen.append(ziel)
            if name.lower().endswith(".cue"):
                # zur CUE gehoerende BIN-Dateien nachladen
                ordner = str(Path(name).parent).replace("\\", "/")
                for teil in assistent.cue_dateien(ziel):
                    voll = teil if ordner in ("", ".") else ordner + "/" + teil
                    if voll not in namen:
                        namen.append(voll)
            i += 1
        hb_dateien = []
        for j, name in enumerate(handbuecher):
            hb_ordner.mkdir(exist_ok=True)
            ziel = hb_ordner / Path(_teile(aid, name)[1]).name
            try:
                ziel = lade(a, name, ziel, len(namen) + j, len(namen) + len(handbuecher))
                hb_dateien.append(ziel)
            except Exception:
                ziel.unlink(missing_ok=True)   # Handbuch ist nett, aber kein Muss
        try:
            (ziel_ordner / "_vorschau.jpg").write_bytes(vorschau_holen(aid))
        except Exception:
            pass
        a.text = "Schaue mir die Dateien an …"
        a.prozent = 92
        return info, geladen, hb_dateien

    def gesamt(a):
        info, geladen, hb_dateien = arbeit(a)
        token = f"{int(time.time())}{a.id}"
        ordner = ARBEIT / token
        ordner.mkdir(parents=True, exist_ok=True)
        # BIN-Dateien einer CUE nicht einzeln zaehlen
        haupt = [p for p in geladen if not any(p.name.lower() in {n.lower() for n in assistent.cue_dateien(c)}
                                               for c in geladen if c.suffix.lower() == ".cue")]
        archive = [p for p in haupt if p.suffix.lower() in assistent.ARCHIV_ENDUNGEN]
        # Abbilder nach CD-Nummer, nicht nach Download-Reihenfolge: ScummVM erkennt viele Spiele nur
        # an CD 1, und CD 2, 3 … werden spaeter in dieser Reihenfolge dazugelegt (Baphomets Fluch II)
        abbilder = sorted((p for p in haupt if p not in archive), key=lambda p: natuerlich(p.name))
        if len(haupt) == 1:
            r = assistent.analysiere(haupt[0], ordner)
        elif archive:
            # mehrere Dateien: alle Archive zusammen auspacken, Abbilder kommen dazu
            sammel = ordner / "sammel"
            for z in archive:
                a.text = f"Packe {z.name} aus …"
                assistent.entpacken(z, sammel)
            r = assistent.analysiere(sammel, ordner)
        else:
            r = assistent.analysiere(abbilder[0], ordner)
        # weitere Abbilder VOR der ScummVM-Frage dazunehmen (die fragt CD 1)
        if len(haupt) > 1:
            for p in abbilder:
                if str(p) in map(str, r["cds"] + r["disketten"]):
                    continue
                # als Text ablegen: das Ergebnis geht als JSON an die Oberflaeche
                if p.suffix.lower() in (".img", ".ima") and assistent.ist_diskette(p):
                    r["disketten"].append(str(p))
                else:
                    r["cds"].append(str(p))
            r["disketten"].sort(key=lambda p: natuerlich(Path(p).name))
            r["cds"].sort(key=lambda p: natuerlich(Path(p).name))
        scummvm_pruefen(r, ordner, a)
        diablo_pruefen(r, a)
        archiv_start_uebernehmen(r, info.get("emulator_start"))
        r.update({"token": token, "quelle": str(haupt[0]), "download": str(ziel_ordner),
                  "groesse": sum(p.stat().st_size for p in ziel_ordner.rglob("*") if p.is_file()), "frei": freier_platz()})
        r["name"] = assistent.name_vorschlag(info["titel"]) if info.get("titel") else r["name"]
        r["archiv_id"] = aid
        if hb_dateien:
            r["handbuecher"] = [str(p) for p in hb_dateien]
        vorschau = ziel_ordner / "_vorschau.jpg"
        if vorschau.exists():
            r["vorschaubild"] = str(vorschau)
        name_berichtigen(r)
        for sp in lade_spiele():
            if sp["name"].lower() == r["name"].lower() or (aid and sp.get("archiv_id") == aid):
                r["hinweise"].insert(0, f"„{sp['name']}“ gibt es schon in der Dave Box.")
                r["gleich"] = {"id": sp["id"], "name": sp["name"], "cds": len(sp.get("cds") or [])}
                break
        ANALYSEN[token] = r
        return r

    aufgabe = Aufgabe("Von scummvm.org laden" if ist_sv(aid) else "Von MyAbandonware laden" if mya.ist(aid)
                      else "Von Archive.org laden", gesamt)
    aufgabe.download = {"name": titel or aid, "bild": "/api/archiv/bild?id=" + quote(aid)}
    aufgabe.ordner = ziel_ordner
    return aufgabe


def downloads_fortsetzen():
    """Beim Start: Downloads, die beim letzten Lauf noch nicht abgeholt waren, wieder aufnehmen
    (angefangene Dateien werden ab der Stelle weitergeladen). Alles andere ist Rest und kommt weg."""
    if not DOWNLOADS.is_dir():
        return
    for ordner in DOWNLOADS.iterdir():
        auftrag = ordner / "_auftrag.json"
        try:
            d = json.loads(auftrag.read_text(encoding="utf-8"))
            archiv_laden(d["aid"], d["auswahl"], d.get("titel"), d.get("handbuecher"))
            print("Download wird fortgesetzt:", d.get("titel") or d["aid"], flush=True)
        except Exception:
            shutil.rmtree(ordner, ignore_errors=True)


# ---------------------------------------------------------------- Demoszene
# Demos aus der archive.org-Sammlung "MS-DOS demoscene" sind dort schon
# lauffaehig eingerichtet: die Metadaten nennen das Startprogramm
# (emulator_start). Darum geht das Einbinden ganz ohne Fragen.

def _start_aus_meta(text):
    """Aus emulator_start (z.B. "SECOND.EXE", "cd x && demo.exe -s") das Programm holen."""
    for wort in re.split(r"[\s&;]+", text or ""):
        if wort.lower().endswith((".exe", ".com", ".bat")):
            return wort.replace("/", "\\").split("\\")[-1]
    return None


def demo_einbinden(aid, a, teil=0, von=1):
    """Laedt eine Demo von archive.org und traegt sie fertig ein. Gibt die Spiel-ID zurueck."""
    if not re.fullmatch(r"[\w.\-]+", aid or ""):
        raise RuntimeError("Ungültiger Name.")
    for s in lade_spiele():
        if s.get("archiv") == aid:
            return s["id"]                          # gibt es schon
    vor = f"({teil + 1} von {von}) " if von > 1 else ""
    meta = json.loads(_hole(f"https://archive.org/metadata/{quote(aid)}"))
    m = meta.get("metadata", {})
    erst = lambda w: (w[0] if isinstance(w, list) else w) or ""
    bekannt = demoszene.finde(aid)
    titel = bekannt[1] if bekannt else erst(m.get("title")) or aid
    gruppe = bekannt[2] if bekannt else erst(m.get("creator"))
    jahr = str(bekannt[3] if bekannt else erst(m.get("year")) or erst(m.get("date"))[:4])
    archive = [f for f in meta.get("files", []) if f.get("source") == "original"
               and f.get("name", "").lower().endswith((".zip", ".7z", ".rar", ".lha", ".lzh", ".arj"))
               and "/" not in f.get("name", "")]
    if not archive:
        raise RuntimeError(f"„{titel}“: keine ladbare Datei gefunden.")
    datei = max(archive, key=lambda f: int(f.get("size") or 0))["name"]
    ziel_ordner = DOWNLOADS / aid
    ziel_ordner.mkdir(parents=True, exist_ok=True)
    zip_pfad = ziel_ordner / datei
    a.text = f"{vor}Lade „{titel}“ …"
    with urllib.request.urlopen(urllib.request.Request(
            f"https://archive.org/download/{quote(aid)}/{quote(datei)}", headers=KOPF), timeout=60) as r, \
            open(zip_pfad, "wb") as z:
        shutil.copyfileobj(r, z)
    sid = neue_id(titel)
    ordner_name = dos_name(titel)
    c = LAUFWERKE / sid
    try:
        a.text = f"{vor}Packe „{titel}“ aus …"
        assistent.entpacken(zip_pfad, c / ordner_name)
        # Startprogramm suchen (Gross-/Kleinschreibung egal, auch in Unterordnern)
        gesucht = (_start_aus_meta(erst(m.get("emulator_start"))) or "").lower()
        programme = sorted((p for p in (c / ordner_name).rglob("*")
                            if p.is_file() and p.suffix.lower() in (".exe", ".com", ".bat")),
                           key=lambda p: (len(p.relative_to(c).parts), p.name.lower()))
        start = next((p for p in programme if p.name.lower() == gesucht), None) or (programme[0] if programme else None)
        if not start:
            raise RuntimeError(f"„{titel}“: kein Startprogramm gefunden.")
        teile = start.relative_to(c).parts
        eintrag = {"id": sid, "name": titel, "genre": "Demoszene", "c_ordner": sid,
                   "ordner": "\\".join(teile[:-1]), "start": teile[-1],
                   "farbe": FARBEN[sum(map(ord, titel)) % len(FARBEN)], "maus": False,
                   "tempo": "pentium", "neu": True, "archiv": aid, "gruppe": gruppe}
        if jahr.isdigit():
            eintrag["jahr"] = jahr
        # Bild: Titelbild von archive.org (Bildschirmfoto der Demo)
        namen = {f.get("name") for f in meta.get("files", [])}
        for bildname in ("00_coverscreenshot.jpg", "screenshot_00.jpg", None):
            try:
                url = (f"https://archive.org/download/{quote(aid)}/{bildname}" if bildname
                       else f"https://archive.org/services/img/{quote(aid)}")
                if bildname and bildname not in namen:
                    continue
                ICONS.mkdir(parents=True, exist_ok=True)
                (ICONS / f"{sid}.jpg").write_bytes(_hole(url))
                break
            except Exception:
                continue
        spiele = lade_spiele()
        spiele.append(eintrag)
        speichere_spiele(spiele)
        return sid
    except Exception:
        shutil.rmtree(c, ignore_errors=True)
        raise
    finally:
        shutil.rmtree(ziel_ordner, ignore_errors=True)


def demos_starten(ids):
    ids = [i for i in (ids or []) if i]
    if not ids:
        raise RuntimeError("Keine Demo gewählt.")

    def arbeit(a):
        fertig, fehler = [], []
        for n, aid in enumerate(ids):
            a.prozent = round(n * 100 / len(ids))
            try:
                fertig.append(demo_einbinden(aid, a, n, len(ids)))
            except Exception as e:
                fehler.append(str(e))
        a.prozent = 100
        return {"ids": fertig, "fehler": fehler}

    return Aufgabe("Demoszene einbinden", arbeit)


def demoszene_liste():
    vorhanden = {s.get("archiv"): s["id"] for s in lade_spiele() if s.get("archiv")}
    liste = demoszene.als_liste()
    for d in liste:
        d["spiel"] = vorhanden.get(d["id"])
    return liste


# ---------------------------------------------------------------- System

# ---------------------------------------------------------------- Cover
# 1. libretro-thumbnails (freie Cover-Sammlung auf GitHub, ohne Konto/Schluessel)
# 2. Archive.org (Vorschaubild des passendsten Eintrags)
import difflib

COVER = DATEN / "cover"
HANDBUECHER = DATEN / "handbuecher"
COVER_SAMMLUNGEN = {"dos": ["DOS", "ScummVM"], "scummvm": ["ScummVM", "DOS"]}


def cover_normal(text):
    t = text.lower().translate(str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss", "_": " "}))
    t = re.sub(r"\.(png|jpg)$", "", t)
    t = re.sub(r"[\[(].*?[\])]", " ", t)                 # (1993) (Demo) [!]
    t = re.sub(r"^(.*), (the|der|die|das)\b", r"\2 \1", t)  # "Incredible Machine, The"
    t = re.sub(r"\b(the|der|die|das)\b", " ", t)
    t = re.sub(r"[^a-z0-9]+", " ", t)
    roemisch = {"ii": "2", "iii": "3", "iv": "4", "vi": "6", "vii": "7", "viii": "8"}
    t = " ".join(roemisch.get(w, w) for w in t.split())
    return re.sub(r"\s+", " ", t).strip()


def cover_zahlen(normal):
    """Woerter mit Ziffern ("2", "3d", "2000") muessen bei Spiel und Cover gleich sein."""
    return {w for w in normal.split() if any(c.isdigit() for c in w) and not re.fullmatch(r"19\d\d", w)}


def cover_index(sammlung):
    """Dateiliste einer libretro-Sammlung, 30 Tage zwischengespeichert."""
    datei = COVER / f"index-{sammlung}.json"
    if datei.exists() and time.time() - datei.stat().st_mtime < 30 * 86400:
        return json.loads(datei.read_text(encoding="utf-8"))
    roh = json.loads(_hole(f"https://api.github.com/repos/libretro-thumbnails/{quote(sammlung)}/git/trees/master?recursive=1", timeout=30))
    namen = [x["path"][len("Named_Boxarts/"):] for x in roh.get("tree", [])
             if x["path"].startswith("Named_Boxarts/") and x["path"].endswith(".png")]
    COVER.mkdir(parents=True, exist_ok=True)
    datei.write_text(json.dumps(namen, ensure_ascii=False), encoding="utf-8")
    return namen


EDITIONEN = re.compile(r"\b(gold|edition|deluxe|cd|cd rom|collectors|special|classic|enhanced|version|vollversion)\b")


def _libretro_suchen(name, engine):
    ziel = cover_normal(name)
    if not ziel:
        return None
    zahlen = cover_zahlen(ziel)
    bester = (0, None, None)
    for sammlung in COVER_SAMMLUNGEN.get(engine, COVER_SAMMLUNGEN["dos"]):
        try:
            namen = cover_index(sammlung)
        except Exception:
            continue
        for n in namen:
            kandidat = cover_normal(n)
            if not kandidat or cover_zahlen(kandidat) != zahlen:
                continue
            wert = 1.0 if kandidat == ziel else difflib.SequenceMatcher(None, ziel, kandidat).ratio()
            if wert < 0.8:
                continue
            if re.search(r"\((demo|beta|prototype)", n, re.I):
                wert -= 0.1
            if wert > bester[0]:
                bester = (wert, sammlung, n)
    if bester[0] >= 0.88:
        sammlung, n = bester[1], bester[2]
        return {"url": f"https://raw.githubusercontent.com/libretro-thumbnails/{quote(sammlung)}/master/Named_Boxarts/{quote(n)}",
                "titel": n[:-4], "quelle": "libretro"}
    return None


def _archiv_cover_suchen(name):
    """Archive.org, alle Software (nicht nur DOS – z.B. Windows-Lernspiele wie Löwenzahn)."""
    ziel = cover_normal(name)
    if not ziel:
        return None
    zahlen = cover_zahlen(ziel)
    try:
        woerter = " AND ".join(f'title:({w.replace(chr(34), "")})' for w in name.split()[:5])
        parameter = [("q", f"mediatype:software AND {woerter}"), ("rows", "15"), ("output", "json"),
                     ("sort[]", "downloads desc"), ("fl[]", "identifier"), ("fl[]", "title")]
        docs = json.loads(_hole("https://archive.org/advancedsearch.php?" + urlencode(parameter))).get("response", {}).get("docs", [])
    except Exception:
        return None
    for d in docs:
        titel = cover_normal(str(d.get("title", "")))
        if cover_zahlen(titel) == zahlen and difflib.SequenceMatcher(None, ziel, titel).ratio() >= 0.85:
            return {"url": _archiv_cover_datei(d["identifier"]), "titel": d.get("title"), "quelle": "archive.org"}
    return None


def _archiv_cover_datei(aid):
    """Der grosse Cover-Scan im Eintrag ("Cover.jpg", "front.png" …), sonst das kleine Vorschaubild."""
    try:
        dateien = json.loads(_hole(f"https://archive.org/metadata/{quote(aid)}/files", timeout=10)).get("result", [])
    except Exception:
        dateien = []
    kandidaten = []
    for f in dateien:
        n = f.get("name", "")
        if not re.search(r"\.(jpe?g|png)$", n, re.I) or re.search(r"thumb|back|rueck|rück|inlay|disc|cd\d|label", n, re.I):
            continue
        if re.search(r"cover|front|box", n, re.I):
            groesse = int(f.get("size") or 0)
            if 30_000 < groesse < 15_000_000:
                kandidaten.append((0 if re.search(r"front", n, re.I) else 1, -groesse, n))
    if kandidaten:
        return f"https://archive.org/download/{quote(aid)}/{quote(sorted(kandidaten)[0][2])}"
    return f"https://archive.org/services/img/{quote(aid)}"


def englische_titel(name):
    """Englische Titel zu einem (deutschen) Spielnamen ueber Wikidata – nur Eintraege, die Spiele sind."""
    # Antworten merken: Wikidata sperrt bei zu vielen Anfragen kurzzeitig (HTTP 429)
    cache_datei = COVER / "wikidata.json"
    try:
        cache = json.loads(cache_datei.read_text(encoding="utf-8"))
    except Exception:
        cache = {}
    if name in cache:
        return cache[name]
    titel = []
    fehler = False
    ohne = re.sub(r"\s+", " ", EDITIONEN.sub(" ", name.lower())).strip()
    for suche in dict.fromkeys([name, ohne]):
        if not suche:
            continue
        ziel = cover_normal(suche)
        try:
            parameter = [("action", "wbsearchentities"), ("search", suche), ("language", "de"), ("uselang", "en"),
                         ("type", "item"), ("limit", "10"), ("format", "json")]
            treffer = json.loads(_hole("https://www.wikidata.org/w/api.php?" + urlencode(parameter), timeout=10)).get("search", [])
        except Exception:
            fehler = True
            continue
        # Treffer ueber den Haupttitel vor Treffern ueber Nebennamen (Alias)
        treffer.sort(key=lambda t: (t.get("match") or {}).get("type") != "label")
        for t in treffer:
            beschreibung = (t.get("description") or "").lower()
            label = t.get("label") or ""
            # Der deutsche Name, ueber den Wikidata den Eintrag gefunden hat, muss wirklich passen
            gefunden = cover_normal((t.get("match") or {}).get("text", ""))
            passt = gefunden and cover_zahlen(gefunden) == cover_zahlen(ziel) and \
                difflib.SequenceMatcher(None, ziel, gefunden).ratio() >= 0.85
            if label and passt and "game" in beschreibung and label.lower() != name.lower() and label not in titel:
                titel.append(label)
    titel = titel[:4]
    if not fehler:   # nur sichere Antworten merken, nicht die einer Sperre
        cache[name] = titel
        COVER.mkdir(parents=True, exist_ok=True)
        cache_datei.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
    return titel


# LaunchBox Games Database – online durchsucht (keine Datenbank in der Dave Box).
# Laut robots.txt erlaubt: "Content-Signal: search=yes ... use=reference".
LAUNCHBOX = "https://gamesdb.launchbox-app.com"
DEUTSCH = {"Germany", "Austria", "Switzerland"}
LB_PLATTFORMEN = {"MS-DOS": 0, "Windows 3.X": 1, "ScummVM": 2, "Windows": 3}


def _lb_text(html_text):
    import html as html_modul
    return html_modul.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " | ", html_text)))


def _lb_suche(name):
    """Suchergebnisse: [(id, titel, plattform)] – die Suche findet auch deutsche Nebennamen."""
    import html as html_modul
    seite = _hole(f"{LAUNCHBOX}/games/results/{quote(name)}", timeout=15).decode("utf-8", "replace")
    karten = []
    for m in re.finditer(r'href="/games/details/(\d+)-[^"]*".*?<h3[^>]*>(.*?)</h3>\s*<p[^>]*>(.*?)</p>', seite, re.S):
        karten.append((m.group(1), html_modul.unescape(m.group(2)).strip(), html_modul.unescape(m.group(3)).strip()))
    return karten


def _lb_nebennamen(gid):
    """Nebennamen eines Spiels (z.B. 'Baphomets Fluch' / Germany) von der Detailseite."""
    seite = _hole(f"{LAUNCHBOX}/games/details/{gid}", timeout=15).decode("utf-8", "replace")
    i = seite.find("Alternate Names")
    if i < 0:
        return []
    teile = [t.strip() for t in _lb_text(seite[i:i + 4000]).split("|") if t.strip()]
    return teile[1:40]


def _lb_cover(gid):
    """Frontcover eines Spiels: [(url, region)]"""
    seite = _hole(f"{LAUNCHBOX}/games/images/{gid}", timeout=15).decode("utf-8", "replace")
    cover = []
    for m in re.finditer(r'href="(https://images\.launchbox-app\.com/[^"]+)"[^>]*data-title="([^"]*)"', seite):
        titel = m.group(2)
        if " - Box - Front Image" not in titel and " - Box - Front - Reconstructed Image" not in titel:
            continue
        region = re.search(r"\(([^()]*)\)\s*$", titel)
        cover.append((m.group(1), region.group(1) if region else "", "Reconstructed" in titel))
    cover.sort(key=lambda c: c[2])               # echte Scans vor nachgebauten
    return [(u, r) for u, r, _ in cover]


def _passt(ziel, kandidat):
    """Wie gut passt ein Titel? Zahlen muessen gleich sein; auch ohne Untertitel probieren."""
    werte = []
    for k in {kandidat, re.split(r"\s*(?::| - | – )\s*", kandidat)[0]}:
        n = cover_normal(k)
        if n and cover_zahlen(n) == cover_zahlen(ziel):
            werte.append((1.0 if n == ziel else difflib.SequenceMatcher(None, ziel, n).ratio()) - (0 if k == kandidat else 0.02))
    return max(werte, default=0)


def _lb_spiel(name):
    """Passender LaunchBox-Eintrag (id, titel, plattform) zu einem Spielnamen oder None."""
    ziel = cover_normal(name)
    if not ziel:
        return None
    try:
        karten = [k for k in _lb_suche(name) if k[2] in LB_PLATTFORMEN]
    except Exception:
        return None
    # Neuauflagen ("Remastered", "Remake") haben ein anderes Cover als das alte Spiel
    neu_auflage = re.compile(r"\b(remaster\w*|remake)\b", re.I)
    if not neu_auflage.search(name):
        karten = [k for k in karten if not neu_auflage.search(k[1])]
    karten.sort(key=lambda k: LB_PLATTFORMEN[k[2]])
    # 1. Titel passt direkt (bei Gleichstand: DOS vor Windows)
    bewertet = sorted(((_passt(ziel, k[1]), -LB_PLATTFORMEN[k[2]], k) for k in karten), reverse=True)
    gewaehlt = bewertet[0][2] if bewertet and bewertet[0][0] >= 0.88 else None
    # 2. sonst: deutscher Nebenname auf der Detailseite (z.B. "Baphomets Fluch" -> "Circle of Blood")
    if not gewaehlt:
        for k in karten[:5]:
            try:
                if any(_passt(ziel, n) >= 0.88 for n in _lb_nebennamen(k[0])):
                    gewaehlt = k
                    break
            except Exception:
                continue
    return gewaehlt


def _launchbox_suchen(name):
    """-> Cover aus der LaunchBox-Datenbank (online), deutsches Cover bevorzugt."""
    gewaehlt = _lb_spiel(name)
    if not gewaehlt:
        return None
    try:
        cover = _lb_cover(gewaehlt[0])
    except Exception:
        return None
    if not cover:
        return None
    rang = lambda c: 0 if c[1] in DEUTSCH else 1 if c[1] in ("Europe", "World", "") else 2
    url, region = sorted(cover, key=rang)[0]
    return {"url": url, "titel": gewaehlt[1], "quelle": "LaunchBox", "englisch": region not in DEUTSCH, "lb_id": gewaehlt[0]}


# ---------------------------------------------------------------- CD-/Disketten-Scans
# LaunchBox hat bei vielen Spielen Fotos der echten Datentraeger ("Disc Image"):
# die bedruckte CD oder die Diskette mit Etikett. Die Dave Box zeigt sie in der
# Einlege-Animation. Ob CD oder Diskette, erkennt sie am Bild (rund oder eckig).
SCHEIBEN = ICONS / "scheiben"


def _lb_scheiben(gid):
    """Fotos der Datentraeger: [(url, region)], deutsche zuerst."""
    seite = _hole(f"{LAUNCHBOX}/games/images/{gid}", timeout=15).decode("utf-8", "replace")
    funde = []
    for m in re.finditer(r'href="(https://images\.launchbox-app\.com/[^"]+)"[^>]*data-title="([^"]*)"', seite):
        if " - Disc Image" not in m.group(2):
            continue
        region = re.search(r"\(([^()]*)\)\s*$", m.group(2))
        funde.append((m.group(1), region.group(1) if region else ""))
    rang = lambda f: 0 if f[1] in DEUTSCH else 1 if f[1] in ("Europe", "World", "") else 2
    funde.sort(key=rang)
    # nur eine Region nehmen (sonst mischen sich z.B. deutsche und amerikanische Disketten)
    return [f for f in funde if f[1] == funde[0][1]] if funde else []


def _scheibe_art(bild):
    """'cd', wenn das Foto eine runde Scheibe zeigt (Ecken und Loch = Hintergrund), sonst 'diskette'."""
    from PIL import Image
    if bild.mode in ("RGBA", "LA", "P"):
        bild = bild.convert("RGBA")
        weiss = Image.new("RGBA", bild.size, (255, 255, 255, 255))
        weiss.alpha_composite(bild)
        bild = weiss
    px = bild.convert("RGB").resize((100, 100))
    f = px.getpixel
    nah = lambda a, b, t=60: sum(abs(i - j) for i, j in zip(a, b)) < t
    ecken = [f((2, 2)), f((97, 2)), f((2, 97)), f((97, 97))]
    aussen = [f((11, 11)), f((88, 11)), f((11, 88)), f((88, 88))]
    rund = (all(nah(e, ecken[0]) for e in ecken) and all(nah(a, e) for a, e in zip(aussen, ecken))
            and nah(f((50, 50)), ecken[0], 90))
    if rund:
        return "cd"
    # Diskette: Etikett (hell) oben, Schieber unten? So fotografieren die meisten.
    # Dann wird das Foto in der Animation gedreht, damit der Schieber zuerst hineingeht.
    from PIL import ImageStat
    w, h = bild.size
    grau = bild.convert("L")
    oben = ImageStat.Stat(grau.crop((int(w * .2), int(h * .12), int(w * .8), int(h * .45)))).mean[0]
    unten = ImageStat.Stat(grau.crop((int(w * .2), int(h * .6), int(w * .8), int(h * .92)))).mean[0]
    return "diskette-stehend" if oben > unten else "diskette"


def scheiben_liste(sid):
    ordner = SCHEIBEN / sid
    if not ordner.is_dir():
        return []
    liste = []
    for p in sorted(ordner.glob("*.jpg"), key=lambda p: int(p.stem.split("-")[0])):
        m = re.fullmatch(r"(\d+)-(cd|diskette)(-stehend)?", p.stem)
        if m:
            liste.append({"art": m.group(2), "stehend": bool(m.group(3)),
                          "url": f"/icons/scheiben/{sid}/{p.name}?v={int(p.stat().st_mtime)}"})
    return liste


def scheiben_holen(sid, name=None, lb_id=None, ueberschreiben=False):
    """Laedt die Fotos der echten CDs/Disketten eines Spiels. -> Anzahl"""
    ordner = SCHEIBEN / sid
    if (ordner / ".gesucht").exists() and not ueberschreiben:
        return len(scheiben_liste(sid))
    if name is None:
        s = next((x for x in lade_spiele() if x["id"] == sid), None)
        name = s["name"] if s else sid
    if not lb_id:
        k = _lb_spiel(name)
        lb_id = k[0] if k else None
    funde = _lb_scheiben(lb_id) if lb_id else []
    from PIL import Image
    import io
    shutil.rmtree(ordner, ignore_errors=True)
    ordner.mkdir(parents=True, exist_ok=True)
    n = 0
    for url, _region in funde[:8]:
        try:
            with Image.open(io.BytesIO(_hole(url, timeout=20))) as bild:
                art = _scheibe_art(bild)
                bild = bild.convert("RGB")
                bild.thumbnail((640, 640))
                n += 1
                bild.save(ordner / f"{n}-{art}.jpg", "JPEG", quality=88)
        except Exception:
            continue
    (ordner / ".gesucht").write_text(str(lb_id or ""), encoding="utf-8")
    return n


# ---------------------------------------------------------------- Spiel-Info ("Rueckseite der Packung")
# Worum geht es, wer hat es gemacht, wie sieht es aus: LaunchBox (Daten, Bildschirmfotos,
# Scan der echten Rueckseite) und die deutsche Wikipedia (Beschreibung, mit Quellenangabe).
INFO = ICONS / "info"
LB_FELDER = ("Release Date", "Game Type", "Max Players", "Cooperative", "ESRB", "Platform", "Developers",
             "Publishers", "Genre", "Alternate Names", "Wikipedia", "Video", "Overview", "Share", "Rating")


def _lb_details(gid):
    """Felder der LaunchBox-Detailseite: {"Release Date": [...], "Developers": [...], ..., "Overview": "..."}"""
    seite = _hole(f"{LAUNCHBOX}/games/details/{gid}", timeout=15).decode("utf-8", "replace")
    teile = [t.strip() for t in _lb_text(seite).split("|") if t.strip()]
    felder, aktuell = {}, None
    for t in teile:
        if t in LB_FELDER:
            aktuell = t
            felder.setdefault(t, [])
        elif aktuell and t not in ("Edit", "No information available") and not t.startswith("<"):
            felder[aktuell].append(t)
    ueber = next((t for t in felder.get("Overview", []) if len(t) > 60), "")
    felder["Overview"] = ueber
    return felder


def _lb_bilder(gid, art):
    """Bilder einer Art ("Screenshot - Gameplay", "Box - Back") von der Bilderseite: [(url, region)]"""
    seite = _hole(f"{LAUNCHBOX}/games/images/{gid}", timeout=15).decode("utf-8", "replace")
    funde = []
    for m in re.finditer(r'href="(https://images\.launchbox-app\.com/[^"]+)"[^>]*data-title="([^"]*)"', seite):
        if f" - {art} Image" in m.group(2) or f" - {art} (" in m.group(2):
            region = re.search(r"\(([^()]*)\)\s*$", m.group(2))
            funde.append((m.group(1), region.group(1) if region else ""))
    rang = lambda f: 0 if f[1] in DEUTSCH else 1 if f[1] in ("Europe", "World", "") else 2
    return sorted(funde, key=rang)


WP_CACHE = COVER / "wikipedia"


def _wp_api(lang, **p):
    """Wikipedia-Abfrage mit Zwischenspeicher (30 Tage) und Geduld bei "zu viele Anfragen" (HTTP 429)."""
    import hashlib
    url = f"https://{lang}.wikipedia.org/w/api.php?" + urlencode({**p, "format": "json"})
    datei = WP_CACHE / (hashlib.sha1(url.encode()).hexdigest() + ".json")
    if datei.exists() and time.time() - datei.stat().st_mtime < 30 * 86400:
        return json.loads(datei.read_text(encoding="utf-8"))
    for versuch in range(3):
        try:
            roh = _hole(url, timeout=10)
            break
        except urllib.error.HTTPError as e:
            if e.code != 429 or versuch == 2:
                raise
            warte = e.headers.get("Retry-After")
            time.sleep(min(10, int(warte)) if warte and warte.isdigit() else 2 + 3 * versuch)
    WP_CACHE.mkdir(parents=True, exist_ok=True)
    datei.write_bytes(roh)
    return json.loads(roh)


def _wp_einleitung(lang, titel, saetze=None):
    p = {"action": "query", "prop": "extracts", "exintro": "1", "explaintext": "1", "redirects": "1", "titles": titel}
    if saetze:
        p["exsentences"] = str(saetze)
    seiten = _wp_api(lang, **p).get("query", {}).get("pages", {})
    return (next((x.get("extract") for x in seiten.values() if x.get("extract")), "") or "").strip()


def _wp_url(lang, titel):
    return f"https://{lang}.wikipedia.org/wiki/" + quote(titel.replace(" ", "_"))


def _wikipedia_ueber_link(en_url, lang):
    """Artikel in Sprache `lang` zum englischen Artikel (Link von LaunchBox) -> (text, url) oder (None, None)"""
    m = re.search(r"en\.wikipedia\.org/wiki/([^?#]+)", en_url or "")
    if not m:
        return None, None
    from urllib.parse import unquote
    en_titel = unquote(m.group(1)).replace("_", " ")
    if lang == "en":
        text = _wp_einleitung("en", en_titel)
        return (text, _wp_url("en", en_titel)) if text else (None, None)
    p = [("action", "wbgetentities"), ("sites", "enwiki"), ("titles", en_titel), ("props", "sitelinks"),
         ("sitefilter", f"{lang}wiki"), ("format", "json")]
    ents = json.loads(_hole("https://www.wikidata.org/w/api.php?" + urlencode(p), timeout=10)).get("entities", {})
    titel = next((e.get("sitelinks", {}).get(f"{lang}wiki", {}).get("title") for e in ents.values()
                  if e.get("sitelinks", {}).get(f"{lang}wiki")), None)
    if not titel:
        return None, None
    text = _wp_einleitung(lang, titel)
    return (text, _wp_url(lang, titel)) if text else (None, None)


def _wp_html_text(h):
    import html as html_modul
    h = re.sub(r"<sup.*?</sup>", "", h, flags=re.S)
    h = re.sub(r"<(style|table|ol class=\"references\").*?</\1>", "", h, flags=re.S)
    h = re.sub(r"</(p|li|h\d)>", "\n", h)
    t = html_modul.unescape(re.sub(r"<[^>]+>", "", h))
    zeilen = [z.strip() for z in t.split("\n")]
    return [z for z in zeilen if z and not z.startswith("↑") and "Bearbeiten | Quelltext" not in z and "edit]" not in z]


SPIEL_ZUSATZ = r"Computerspiel|Videospiel|Spiel|video game|computer game|game|jeu vidéo|videojuego|videogioco|computerspel|gra komputerowa"
SPIEL_WORT = r"spiel|game|jeu|juego|gioco|spel|gra\b|adventure|shooter|simulation"
SPIELE_ABSCHNITT = r"computerspiel|videospiel|pc-spiel|cd-rom|software|video game|computer game|games|jeux|videojuegos|videogiochi|computerspellen|gry"


def _wikipedia_direkt(name, lang):
    """Artikel in Sprache `lang`, der genau dieses Spiel ist (z.B. "Name (Computerspiel)") -> (text, url)"""
    treffer = _wp_api(lang, action="query", list="search", srsearch=name, srlimit="5").get("query", {}).get("search", [])
    ziel = cover_normal(name)
    for t in treffer:
        titel = t["title"]
        if cover_normal(re.sub(r"\s*\((" + SPIEL_ZUSATZ + r")[^)]*\)$", "", titel, flags=re.I)) != ziel:
            continue
        text = _wp_einleitung(lang, titel)
        if re.search(SPIEL_WORT, text[:400], re.I):
            return text, _wp_url(lang, titel)
    return None, None


def _wikipedia_reihe(name, lang):
    """Kein eigener Artikel? Dann der Spiele-Abschnitt im Artikel zur Reihe/Sendung
    (z.B. "Löwenzahn (Fernsehsendung)" -> Löwenzahn 1 mit seinen Themen) -> (text, url)"""
    stamm = re.sub(r"\s*\b(\d+|[IVX]+)\b.*$", "", name).strip() or name
    muster = re.compile(r"(?<![\w])" + re.escape(name) + r"(?![\w\d])", re.I)
    treffer = _wp_api(lang, action="query", list="search", srsearch=stamm, srlimit="4").get("query", {}).get("search", [])
    for t in treffer:
        titel = t["title"]
        if not cover_normal(titel).startswith(cover_normal(stamm)):
            continue
        abschnitte = _wp_api(lang, action="parse", page=titel, prop="sections").get("parse", {}).get("sections", [])
        for a in abschnitte:
            if not re.search(SPIELE_ABSCHNITT, a.get("line", ""), re.I):
                continue
            h = _wp_api(lang, action="parse", page=titel, section=a["index"], prop="text", disabletoc="1")
            zeilen = _wp_html_text(h.get("parse", {}).get("text", {}).get("*", ""))[1:]   # ohne Ueberschrift
            spiel = next((z for z in zeilen if muster.search(z)), None)
            if not spiel:
                continue
            einleitung = next((z for z in zeilen if len(z) > 60 and z != spiel), "")
            intro = _wp_einleitung(lang, titel, saetze=2)
            if lang == "de":
                spiel = re.sub(r"^\s*" + re.escape(name) + r"\s*\(Themen:\s*(.*?)\)\s*\((\d{4})\)",
                               lambda m: f"„{name}“ erschien {m.group(2)}. Themen: {m.group(1)}.", spiel)
            text = "\n\n".join(x for x in (intro, einleitung, spiel) if x)
            return text, _wp_url(lang, titel)
    return None, None


# Haeufige kleine Woerter je Sprache – reicht, um die Sprache eines Textes zu erkennen
SPRACH_WOERTER = {
    "de": r"und|der|die|das|ist|mit|ein|eine|für|auf|nicht|aus|von|sich|dem",
    "en": r"the|and|is|of|to|with|in|for|you|this|that|are|from",
    "fr": r"le|la|les|et|est|des|une|dans|pour|avec|du|qui",
    "es": r"el|la|los|las|y|es|de|una|para|con|del|que",
    "it": r"il|la|gli|e|è|di|una|per|con|del|che|nel",
    "nl": r"de|het|een|en|is|van|met|voor|op|dat|niet",
    "pl": r"i|w|na|jest|się|z|do|nie|to|że|od",
}


def sprache_erkennen(text):
    """-> Sprachkuerzel des Textes (oder None, wenn zu kurz)"""
    if len(text) < 80:
        return None
    zaehl = {l: len(re.findall(r"\b(" + w + r")\b", text, re.I)) for l, w in SPRACH_WOERTER.items()}
    l = max(zaehl, key=zaehl.get)
    return l if zaehl[l] >= 4 else None


def _archiv_beschreibung(aid):
    """Beschreibung des archive.org-Eintrags -> (text, sprache) oder (None, None)"""
    if not aid:
        return None, None
    m = json.loads(_hole(f"https://archive.org/metadata/{quote(aid)}/metadata", timeout=10)).get("result", {})
    roh = m.get("description") or ""
    if isinstance(roh, list):
        roh = "\n".join(roh)
    text = "\n".join(_wp_html_text(roh)) if "<" in roh else roh
    if len(text) < 120:
        return None, None
    # Hinweise zum Hochladen ("scanned in 600dpi", "kryoflux", "Disc Images") sind keine Spielbeschreibung
    if len(re.findall(r"\bdpi\b|scann|kryoflux|\.img\b|\.pdf|\.iso\b|upload|source files|disc images|rip(ped)?\b|"
                      r"dump(ed)?\b|floppy release|archiv(ed|iert)", text, re.I)) >= 2:
        return None, None
    return text, sprache_erkennen(text)


# ---- Uebersetzen (nur, wenn es den Text wirklich nicht in der Sprache der Dave Box gibt)
# Offline mit CTranslate2 + SentencePiece und einem freien Argos-Translate-Modell je Sprachpaar
# (Ordner uebersetzer/<von>-<nach>/ mit model/ und sentencepiece.model). Kein Konto, nichts verlaesst die Box.
UEBERSETZER = DATEN / "uebersetzer"
UEBERSETZER_MIT = HIER / "uebersetzer"      # im Windows-Paket mitgeliefert (Programmordner, nur lesen)


def _uebersetzer_ordner(von, nach):
    for basis in (UEBERSETZER, UEBERSETZER_MIT):
        o = basis / f"{von}-{nach}"
        if (o / "model").is_dir() and (o / "sentencepiece.model").exists():
            return o
    return None


def uebersetzer_bereit(von, nach):
    try:
        import ctranslate2  # noqa: F401
        import sentencepiece  # noqa: F401
    except Exception:
        return False
    return _uebersetzer_ordner(von, nach) is not None


_UEBERSETZER_CACHE = {}


def uebersetzen(text, von, nach, namen=()):
    """Text von `von` nach `nach` uebersetzen -> uebersetzter Text oder None (kein Modell da)
    namen: Eigennamen, die nicht uebersetzt werden duerfen (Spielname, Reihe: "Löwenzahn" bleibt "Löwenzahn")."""
    if von == nach:
        return text
    if not uebersetzer_bereit(von, nach):
        return None
    platz = {}
    for i, n in enumerate(sorted({n for n in namen if n and len(n) > 2}, key=len, reverse=True)):
        zeichen = f"QX{i}Z"
        if re.search(re.escape(n), text, re.I):
            text = re.sub(re.escape(n), zeichen, text, flags=re.I)
            platz[zeichen] = n
    erg = _uebersetzen_roh(text, von, nach)
    for zeichen, n in platz.items():
        erg = re.sub(re.escape(zeichen), n, erg, flags=re.I)
    return erg


def _uebersetzen_roh(text, von, nach):
    import ctranslate2
    import sentencepiece
    o = _uebersetzer_ordner(von, nach)
    if o not in _UEBERSETZER_CACHE:
        _UEBERSETZER_CACHE[o] = (ctranslate2.Translator(str(o / "model"), device="cpu"),
                                 sentencepiece.SentencePieceProcessor(model_file=str(o / "sentencepiece.model")))
    uebersetzer, sp = _UEBERSETZER_CACHE[o]
    absaetze = []
    for absatz in text.split("\n"):
        saetze = [x for x in re.split(r"(?<=[.!?])\s+", absatz.strip()) if x]
        if not saetze:
            continue
        stuecke = [sp.encode(x, out_type=str) for x in saetze]
        erg = uebersetzer.translate_batch(stuecke, beam_size=2)
        absaetze.append(" ".join(sp.decode(r.hypotheses[0]).replace("▁", " ").strip() for r in erg))
    return "\n\n".join(absaetze)


def _kurz(text, grenze=1100):
    """Text auf ganze Saetze kuerzen."""
    text = re.sub(r"\n{2,}", "\n\n", text.strip())
    if len(text) <= grenze:
        return text
    stueck = text[:grenze]
    ende = max(stueck.rfind(". "), stueck.rfind(".\n"))
    return (stueck[:ende + 1] if ende > 200 else stueck.rstrip() + " …")


def _fakten_satz(name, info, lang):
    """Letzter Ausweg: ein Satz aus Genre, Entwickler und Jahr (in der Sprache der Dave Box)."""
    if lang != "de":
        teile = [x for x in (info["jahr"], ", ".join(info["entwickler"])) if x]
        return f"{name}" + (f" ({' · '.join(teile)})" if teile else "")
    art = {"Shooter": "ein Shooter", "Strategy": "ein Strategiespiel", "Adventure": "ein Adventure",
           "Education": "ein Lernspiel", "Puzzle": "ein Knobelspiel", "Role-Playing": "ein Rollenspiel",
           "Racing": "ein Rennspiel", "Sports": "ein Sportspiel", "Simulation": "eine Simulation",
           "Platform": "ein Jump ’n’ Run", "Action": "ein Actionspiel"}
    was = next((art[g] for g in info["genres"] if g in art), "ein Spiel")
    von = f" von {', '.join(info['entwickler'])}" if info["entwickler"] else ""
    wann = f" aus dem Jahr {info['jahr']}" if info["jahr"] else ""
    return f"„{name}“ ist {was}{von}{wann}."


INFO_STAND = 3          # hoeher setzen, wenn info.json neue Felder bekommt (dann wird neu geholt)


def youtube_video(link):
    """YouTube-Link -> {"id", "titel", "kanal"} oder None (kein YouTube, geloescht oder Einbetten verboten)."""
    m = re.search(r"(?:youtube\.com/(?:watch\?(?:.*&)?v=|embed/|shorts/)|youtu\.be/)([\w-]{11})", link or "")
    if not m:
        return None
    vid = m.group(1)
    try:   # oEmbed antwortet mit 401/404, wenn das Video nicht eingebettet werden darf oder weg ist
        o = json.loads(_hole("https://www.youtube.com/oembed?" + urlencode(
            {"url": f"https://www.youtube.com/watch?v={vid}", "format": "json"}), timeout=10))
    except Exception:
        return None
    return {"id": vid, "titel": o.get("title") or "", "kanal": o.get("author_name") or ""}


LANG_VIDEO = re.compile(r"longplay|full game|playthrough|walkthrough|komplettl|all levels|100%", re.I)


def _sekunden(text):
    s = 0
    for teil in (text or "").split(":"):
        s = s * 60 + int(teil) if teil.isdigit() else s
    return s


def youtube_suchen(name):
    """Kurzes Gameplay-Video zum Spiel auf YouTube suchen (ohne Konto/Schluessel) -> wie youtube_video()"""
    seite = _hole("https://www.youtube.com/results?" + urlencode(
        {"search_query": f"{name} DOS gameplay", "hl": "en", "gl": "US"}), timeout=15).decode("utf-8", "replace")
    ziel = cover_normal(re.sub(r"\s*[–:-].*$", "", name)) or cover_normal(name)
    kandidaten = []
    for rang, teil in enumerate(seite.split('"videoRenderer":{"videoId":"')[1:15]):
        vid = teil[:11]
        laenge = re.search(r'"lengthText":\{.*?"simpleText":"([\d:]+)"', teil[:8000])
        titel = re.search(r'"title":\{"runs":\[\{"text":"(.*?)"\}', teil[:4000])
        titel = titel.group(1) if titel else ""
        sek = _sekunden(laenge.group(1)) if laenge else 0
        if not sek or ziel not in cover_normal(titel):
            continue          # Live-Streams/Playlists und Videos zu anderen Spielen auslassen
        # am liebsten 2–30 Minuten und "Gameplay" im Titel, keine stundenlangen Komplettdurchlaeufe
        strafe = (0 if 120 <= sek <= 1800 else 1 if sek <= 3600 else 2) + (2 if LANG_VIDEO.search(titel) else 0)
        spielszenen = 0 if re.search(r"gameplay|game play|let'?s play|spielt|review|retrospective|rückblick", titel, re.I) else 1
        kandidaten.append((strafe, spielszenen, rang, vid, sek))
    for *_rang, vid, sek in sorted(kandidaten)[:5]:
        v = youtube_video(f"https://youtu.be/{vid}")
        if v:
            # Vorspann/Startbildschirme ueberspringen: etwa bei 8 % einsetzen, hoechstens nach 90 s
            v["start"] = int(min(90, sek * 0.08)) if sek > 180 else 0
            return v
    return None


_INFO_SPERREN = {}
_INFO_SPERRE = threading.Lock()


def spiel_info(sid, neu=False):
    """Infos fuer das Info-Fenster. Pro Spiel immer nur eine Abfrage gleichzeitig – sonst raeumt
    die zweite den Bilderordner leer, waehrend die erste noch hineinschreibt."""
    with _INFO_SPERRE:
        sperre = _INFO_SPERREN.setdefault(sid, threading.Lock())
    with sperre:
        return _spiel_info(sid, neu)


def _spiel_info(sid, neu=False):
    """Infos fuer das Info-Fenster (zwischengespeichert in icons/info/<id>/info.json)."""
    s = next((x for x in lade_spiele() if x["id"] == sid), None)
    if not s:
        raise RuntimeError("Spiel nicht gefunden.")
    lang = sprache()
    ordner = INFO / sid
    datei = ordner / "info.json"
    if datei.exists():
        try:
            eigen = json.loads(datei.read_text(encoding="utf-8"))
            if eigen.get("eigen"):
                return eigen                       # aus dem Dave-Paket – nicht im Netz suchen
        except Exception:
            pass
    if datei.exists() and not neu:
        info = json.loads(datei.read_text(encoding="utf-8"))
        offen = info.get("uebersetzung_offen")
        # Nur der Notbehelfs-Satz ("ist ein Shooter von ...") stand drin? Dann war vermutlich das
        # Internet weg – nach einer Stunde noch einmal richtig suchen statt ihn ewig zu behalten.
        notbehelf = info.get("text_quelle") == "Dave Box" and time.time() - datei.stat().st_mtime > 3600
        if info.get("fuer_name") == s["name"] and info.get("sprache") == lang and \
                not (offen and uebersetzer_bereit(offen, lang)) and not notbehelf and \
                info.get("stand", 1) >= INFO_STAND:
            return info
    info = {"fuer_name": s["name"], "sprache": lang, "text": "", "text_quelle": None, "text_url": None, "jahr": None,
            "entwickler": [], "verlag": [], "genres": [], "spieler": None, "bilder": [], "rueckseite": None,
            "video": None, "stand": INFO_STAND}
    video_link = None
    k = None
    suche = such_name(s["name"])   # ohne "Deutsch" usw.
    for n in namen_varianten(s["name"]):
        k = _lb_spiel(n)
        if k:
            break
    wiki_en, ueberblick_en = None, None
    if k:
        gid = k[0]
        try:
            f = _lb_details(gid)
            datum = " ".join(f.get("Release Date", [])[:1])
            j = re.search(r"\b(19|20)\d\d\b", datum)
            info["jahr"] = j.group(0) if j else None
            info["entwickler"] = f.get("Developers", [])[:3]
            info["verlag"] = [v for v in f.get("Publishers", []) if v][:3]
            info["genres"] = f.get("Genre", [])[:4]
            sp = (f.get("Max Players") or [None])[0]
            info["spieler"] = int(sp) if sp and sp.isdigit() else None
            wiki_en = (f.get("Wikipedia") or [None])[0]
            ueberblick_en = f.get("Overview") or None
            video_link = (f.get("Video") or [None])[0]
        except Exception:
            pass
        # Bildschirmfotos und Scan der echten Rueckseite verkleinert ablegen
        from PIL import Image
        import io
        shutil.rmtree(ordner, ignore_errors=True)
        ordner.mkdir(parents=True, exist_ok=True)
        try:
            shots = _lb_bilder(gid, "Screenshot - Gameplay")[:4]
        except Exception:
            shots = []
        try:
            hinten = _lb_bilder(gid, "Box - Back")[:1]
        except Exception:
            hinten = []
        for name, (url, _r), gross in [(f"bild{i + 1}", x, 640) for i, x in enumerate(shots)] + \
                                      [("rueckseite", x, 1400) for x in hinten]:
            try:
                with Image.open(io.BytesIO(_hole(url, timeout=20))) as b:
                    b = b.convert("RGB")
                    b.thumbnail((gross, gross))
                    b.save(ordner / f"{name}.jpg", "JPEG", quality=86)
                web = f"/icons/info/{quote(sid)}/{name}.jpg"
                if name == "rueckseite":
                    info["rueckseite"] = web
                else:
                    info["bilder"].append(web)
            except Exception:
                continue

    # ClassicReload: Bildschirmfoto (wenn LaunchBox keine 4 hat), fehlende Fakten, englischer Text fuer unten
    cr = None
    try:
        seiten = classicreload.sitemap(_hole, COVER / "classicreload.json")
        cr_name = classicreload.finden([s["name"], *namen_varianten(s["name"])], seiten)
        if cr_name:
            cr = classicreload.seite(_hole, cr_name)
            if cr["plattform"] and not any(p in ("DOS", "Windows 3.x") for p in cr["plattform"]):
                cr = None
            elif cr and info["jahr"] and cr["jahr"] and abs(int(info["jahr"]) - int(cr["jahr"])) > 1:
                cr = None                            # anderes Spiel gleichen Namens (Hugo 3 ≠ Hugo III 1992)
    except Exception:
        cr = None
    if cr:
        info["jahr"] = info["jahr"] or cr["jahr"]
        if not k:                                    # LaunchBox kennt das Spiel nicht: alte Bilder weg
            shutil.rmtree(ordner, ignore_errors=True)
        if cr["bild"] and len(info["bilder"]) < 4:
            try:
                from PIL import Image
                import io
                ordner.mkdir(parents=True, exist_ok=True)
                with Image.open(io.BytesIO(_hole(cr["bild"], timeout=20))) as b:
                    b = b.convert("RGB")
                    b.thumbnail((640, 640))
                    b.save(ordner / "classicreload.jpg", "JPEG", quality=86)
                info["bilder"].append(f"/icons/info/{quote(sid)}/classicreload.jpg")
            except Exception:
                pass
        if len(cr.get("artikel") or "") > 300:
            # ganzer Artikel fuer die Seite "Mehr Infos" (uebersetzt wird erst beim Oeffnen, s. mehr_info)
            ordner.mkdir(parents=True, exist_ok=True)
            (ordner / "mehr_quelle.json").write_text(json.dumps(
                {"titel": cr["titel"], "url": cr["url"], "artikel": cr["artikel"], "sprache": "en"},
                ensure_ascii=False), encoding="utf-8")
            info["mehr"] = {"quelle": "ClassicReload", "url": cr["url"]}

    # Video (YouTube-Link von LaunchBox): nur, wenn YouTube das Einbetten erlaubt; Vorschaubild lokal
    try:
        v = youtube_video(video_link)
        if v and LANG_VIDEO.search(v["titel"]):
            v = None          # stundenlanger Durchlauf: lieber ein kurzes Gameplay-Video suchen
        if not v:
            try:
                v = youtube_suchen(suche)
            except Exception:
                v = None
            if not v:
                v = youtube_video(video_link)   # dann doch der lange von LaunchBox
        if v:
            from PIL import Image
            import io
            ordner.mkdir(parents=True, exist_ok=True)
            with Image.open(io.BytesIO(_hole(f"https://i.ytimg.com/vi/{v['id']}/hqdefault.jpg", timeout=15))) as b:
                b = b.convert("RGB")
                b.thumbnail((640, 640))
                b.save(ordner / "video.jpg", "JPEG", quality=86)
            info["video"] = {**v, "bild": f"/icons/info/{quote(sid)}/video.jpg"}
    except Exception:
        pass

    def versuch(weg):
        try:
            return weg()
        except Exception:
            return None, None

    # 1. Text in der Sprache der Dave Box: Wikipedia (ueber LaunchBox-Link, direkt, Abschnitt der Reihe)
    for weg in (lambda: _wikipedia_ueber_link(wiki_en, lang), lambda: _wikipedia_direkt(suche, lang),
                lambda: _wikipedia_reihe(suche, lang)):
        text, url = versuch(weg)
        if text:
            info.update(text=_kurz(text), text_quelle="Wikipedia (CC BY-SA 4.0)", text_url=url)
            break
    archiv_text, archiv_lang = versuch(lambda: _archiv_beschreibung(s.get("archiv_id")))
    if not info["text"] and archiv_text and archiv_lang == lang:
        info.update(text=_kurz(archiv_text), text_quelle="Archive.org",
                    text_url=f"https://archive.org/details/{quote(s['archiv_id'])}")
    if not info["text"] and cr and cr["text"] and lang == "en":
        info.update(text=_kurz(cr["text"]), text_quelle="ClassicReload", text_url=cr["url"])
    # 2. Gibt es ihn wirklich nicht in dieser Sprache: einen anderen Text uebersetzen
    if not info["text"]:
        fremd = []
        # zuerst die Wikipedia in den anderen Sprachen der Dave Box (z.B. Löwenzahn gibt es nur deutsch)
        for andere in [x for x in ("en", *SPRACHEN) if x != lang]:
            if any(f[1] == andere for f in fremd):
                continue
            for weg in (lambda: _wikipedia_ueber_link(wiki_en, andere), lambda: _wikipedia_direkt(suche, andere),
                        lambda: _wikipedia_reihe(suche, andere)):
                text, url = versuch(weg)
                if text:
                    fremd.append((text, andere, "Wikipedia (CC BY-SA 4.0)", url))
                    break
        if archiv_text and archiv_lang and archiv_lang != lang:
            fremd.append((archiv_text, archiv_lang, "Archive.org", f"https://archive.org/details/{quote(s['archiv_id'])}"))
        if cr and cr["text"] and lang != "en":
            fremd.append((cr["text"], "en", "ClassicReload", cr["url"]))
        if ueberblick_en and lang != "en":
            fremd.append((ueberblick_en, "en", "LaunchBox", f"{LAUNCHBOX}/games/details/{k[0]}" if k else None))
        for text, von, quelle, url in fremd:
            try:
                stamm = re.sub(r"\s*\b(\d+|[IVX]+)\b.*$", "", suche).strip()
                namen = [s["name"], suche, s.get("name_vorher"), stamm, *info["entwickler"], *info["verlag"]]
                uebersetzt = uebersetzen(_kurz(text, 1400), von, lang, namen=namen)
            except Exception:
                uebersetzt = None
            if uebersetzt:
                hinweis = {"de": "maschinell übersetzt"}.get(lang, "machine translation")
                info.update(text=_kurz(uebersetzt), text_quelle=f"{quelle}, {hinweis}", text_url=url)
                break
        else:
            if fremd:
                info["uebersetzung_offen"] = fremd[0][1]   # sobald ein Uebersetzer da ist: neu holen
    # 3. Letzter Ausweg: ein Satz aus den Fakten (nie ein Text in fremder Sprache)
    if not info["text"]:
        info.update(text=_fakten_satz(suche, info, lang), text_quelle="Dave Box", text_url=None)
    ordner.mkdir(parents=True, exist_ok=True)
    datei.write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    return info


SYSTEM_MEHR = """Du übersetzt einen Artikel über ein altes Computerspiel in die Sprache {sprache}.
Regeln:
- Vollständig und genau übersetzen, nichts weglassen, nichts zusammenfassen, nichts dazuerfinden.
- Spielnamen, Firmen- und Personennamen bleiben wie im Original.
- Zeilen, die mit "## " (Überschrift) oder "• " (Aufzählung) beginnen, behalten dieses Zeichen am Anfang.
- Leerzeilen zwischen den Absätzen genau so beibehalten.
- Antworte nur mit dem übersetzten Text im Feld "text"."""
SPRACH_NAME = {"de": "Deutsch", "en": "Englisch"}
_MEHR_SPERRE = threading.Lock()


def mehr_info(sid):
    """Seite "Mehr Infos" (ganzer ClassicReload-Artikel), in der Sprache der Box.
    Fremdsprachig -> beim ersten Oeffnen uebersetzen (KI-Helfer, sonst Offline-Uebersetzer) und ablegen."""
    s = next((x for x in lade_spiele() if x["id"] == sid), None)
    if not s:
        raise RuntimeError("Spiel nicht gefunden.")
    ordner = INFO / sid
    quelle = ordner / "mehr_quelle.json"
    if not quelle.exists():
        spiel_info(sid)
    if not quelle.exists():
        raise RuntimeError("Zu diesem Spiel gibt es keine weiteren Infos.")
    q = json.loads(quelle.read_text(encoding="utf-8"))
    lang = sprache()
    aus = {"titel": q["titel"], "quelle": "ClassicReload", "url": q["url"], "text": q["artikel"], "uebersetzt": None}
    if q.get("sprache", "en") == lang:
        return aus
    fertig = ordner / f"mehr_{lang}.json"
    with _MEHR_SPERRE:
        if fertig.exists():
            return json.loads(fertig.read_text(encoding="utf-8"))
        # erst der Offline-Uebersetzer (kostenlos), den KI-Helfer nur, wenn der fehlt (kostet Geld)
        von = q.get("sprache", "en")
        offline = uebersetzer_bereit(von, lang)
        mit_ki = not offline and ki_status()["aktiv"] is not None
        if not offline and not mit_ki:
            aus["hinweis"] = "Noch nicht übersetzt – dafür braucht die Dave Box den Offline-Übersetzer oder den KI-Helfer."
            return aus
        teile = []
        for stueck in _stuecke(q["artikel"], UEBERSETZ_STUECK):
            if offline:
                absaetze = []
                for absatz in stueck.split("\n\n"):
                    vorn = next((z for z in ("## ", "• ") if absatz.startswith(z)), "")
                    absaetze.append(vorn + (uebersetzen(absatz[len(vorn):], von, lang, namen=[s["name"], q["titel"]])
                                            or absatz[len(vorn):]))
                teile.append("\n\n".join(absaetze))
                continue
            v = ki_anfrage(SYSTEM_MEHR.format(sprache=SPRACH_NAME.get(lang, lang)), f"Spiel: {s['name']}\n\nText:\n{stueck}",
                           SCHEMA_LOESUNG, effort="low")
            if v is None:
                aus["hinweis"] = "Noch nicht übersetzt – der KI-Helfer hat gerade nicht geantwortet."
                return aus
            teile.append(v["text"])
        aus.update(text="\n\n".join(x.strip() for x in teile),
                   uebersetzt={"de": "automatisch übersetzt"}.get(lang, "machine translation")
                   + (" (KI-Helfer)" if mit_ki else ""))
        fertig.write_text(json.dumps(aus, ensure_ascii=False), encoding="utf-8")
        return aus


# ---- DOS-Musik-Player (web/jukebox.js): Internet (Zophar), Musik der eigenen Spiele, eigene Musik
MUSIK_ORDNER = DATEN / "musik"
_JUKEBOX_SPIELE = {"zeit": 0, "alben": []}


def _jukebox_spiel_ordner(s):
    if s.get("c_ordner") and s.get("status") != "installieren":
        return c_wurzel(s)
    if s.get("engine") == "scummvm" and s.get("s_ordner"):
        return SCUMMVM_SPIELE / s["s_ordner"]
    return None


def _jukebox_spiel(s):
    """Musik eines Spiels -> Liste {name, url}: CD-Audiospuren und Musikdateien im Spielordner."""
    spuren = []
    cds = [CD_ORDNER / c for c in s.get("cds") or []]
    try:
        cd_spuren = soundtrack.liste(cds)
    except Exception:
        cd_spuren = []
    mehrere = len({x["cd"] for x in cd_spuren}) > 1
    for i, sp in enumerate(cd_spuren):
        spuren.append({"name": f"CD-Titel {i + 1}" + (f" (CD {sp['cd'] + 1})" if mehrere else ""),
                       "url": f"/api/soundtrack/spur?id={quote(s['id'])}&cd={sp['cd']}&nr={sp['nr']}"})
    ordner = _jukebox_spiel_ordner(s)
    if ordner and ordner.is_dir():
        for p in jukebox.musik_dateien(ordner)[:200]:
            rel = str(p.relative_to(ordner)).replace("\\", "/")
            spuren.append({"name": jukebox._name(p.name), "url": jukebox.datei_url("spiele", s["id"], rel)})
    return spuren


def jukebox_alben(quelle, suche=""):
    if quelle == "internet":
        return {"alben": jukebox.internet_alben(_hole, COVER)}
    if quelle == "archiv":
        return {"alben": jukebox.archiv_alben(_hole, suche)}
    if quelle == "eigen":
        MUSIK_ORDNER.mkdir(parents=True, exist_ok=True)
        return {"alben": jukebox.eigene_alben(MUSIK_ORDNER), "ordner": str(MUSIK_ORDNER)}
    if quelle == "spiele":
        if time.time() - _JUKEBOX_SPIELE["zeit"] > 60:
            alben = []
            for s in lade_spiele():
                if s.get("pseudo"):
                    continue
                n = len(_jukebox_spiel(s))
                if n:
                    alben.append({"id": s["id"], "name": s["name"], "anzahl": n,
                                  "icon": s.get("icon")})
            _JUKEBOX_SPIELE.update(zeit=time.time(), alben=sorted(alben, key=lambda x: x["name"].lower()))
        return {"alben": _JUKEBOX_SPIELE["alben"]}
    raise ValueError("Unbekannte Quelle.")


def _jukebox_durchreichen(a):
    """Internet-Stuecke ueber den eigenen Server abspielen (sonst hat die Visualisierung keine Klangdaten)."""
    for sp in a.get("spuren", []):
        if jukebox.strom_erlaubt(sp.get("url", "")):
            sp["url"] = jukebox.strom_url(sp["url"])
    return a


def jukebox_album(quelle, aid):
    if quelle == "internet":
        return _jukebox_durchreichen(dict(jukebox.internet_album(_hole, COVER, aid)))
    if quelle == "archiv":
        return _jukebox_durchreichen(jukebox.archiv_album(_hole, aid))
    if quelle == "eigen":
        a = jukebox.eigenes_album(MUSIK_ORDNER, aid)
        a["spuren"] = [{"name": x["name"], "url": jukebox.datei_url("eigen", aid, x["rel"])} for x in a["spuren"]]
        return a
    if quelle == "spiele":
        s = next((x for x in lade_spiele() if x["id"] == aid), None)
        if not s:
            raise ValueError("Spiel nicht gefunden.")
        return {"name": s["name"], "unter": "Musik aus dem Spiel", "spuren": _jukebox_spiel(s)}
    raise ValueError("Unbekannte Quelle.")


def jukebox_datei_pfad(quelle, aid, rel):
    if quelle == "eigen":
        return jukebox.sicherer_pfad(MUSIK_ORDNER, rel)
    if quelle == "spiele":
        s = next((x for x in lade_spiele() if x["id"] == aid), None)
        o = s and _jukebox_spiel_ordner(s)
        return jukebox.sicherer_pfad(o, rel) if o else None
    return None


# Sprachzusaetze aus Archive.org-Titeln ("Warcraft II Deutsch", "Doom (German)", "[DE]") – mit ihnen
# findet weder LaunchBox noch Wikipedia oder YouTube das Spiel
SPRACH_ZUSATZ = re.compile(r"[\s\-–_,]*[(\[]?\b(deutsche version|deutsch|german version|german|ger|dt\.?|de|"
                           r"englisch|english|eng|en|multi\d*|multilanguage|multilingual)\b\.?[)\]]?\s*$", re.I)


def such_name(n):
    """Spielname ohne angehaengte Sprachangabe, zum Suchen nach Infos, Bildern und Videos."""
    alt = None
    while n and n != alt:
        alt, n = n, SPRACH_ZUSATZ.sub("", n).strip(" -–_,")
    return n or alt


ROEMISCH = {"2": "II", "3": "III", "4": "IV", "5": "V", "6": "VI", "7": "VII", "8": "VIII"}


def namen_varianten(n):
    """Suchvarianten eines Spielnamens: wie er ist, ohne "Gold Edition" usw., mit roemischer Zahl."""
    ohne_sprache = such_name(n)
    liste = [n] + ([ohne_sprache] if ohne_sprache != n else [])
    ohne = re.sub(r"\s+", " ", EDITIONEN.sub(" ", ohne_sprache.lower())).strip()
    liste += [ohne] if ohne and ohne not in (x.lower() for x in liste) else []
    # LaunchBox kennt viele Spiele nur mit roemischer Zahl ("Die Siedler II", nicht "Die Siedler 2")
    for v in list(liste):
        r = re.sub(r"\b([2-8])\b", lambda m: ROEMISCH[m.group(1)], v)
        r = re.sub(r"\s+[–-]\s+", " ", r)
        if r != v and r not in liste:
            liste.append(r)
    # Untertitel ohne Trennzeichen weglassen: "Baphomets Fluch II Die Spiegel der Finsternis" -> "Baphomets Fluch II"
    for v in list(liste):
        m = re.match(r"^(.+?\b(?:[2-9]|II|III|IV|V|VI|VII|VIII))\b\s*[:–-]?\s+\S", v)
        if m and m.group(1) not in liste:
            liste.append(m.group(1))
    return liste


# ---------------------------------------------------------------- Originalnamen
REGIONEN = DEUTSCH | {"United States", "North America", "Europe", "World", "United Kingdom", "France", "Spain",
                      "Italy", "Japan", "Netherlands", "Sweden", "Poland", "Russia", "Brazil", "Australia",
                      "Korea", "China", "Canada", "Denmark", "Finland", "Norway", "Portugal", "Czech Republic"}


def _titel_schoen(t):
    """LaunchBox-Schreibweise lesbar machen: "(Gold Edition)" -> "– Gold Edition", "DOOM" -> "Doom"."""
    t = re.sub(r"[®™]", "", t)
    t = re.sub(r"\s*\(([^()]*(?:Edition|Version|Collection))\)\s*$", r" – \1", t)
    woerter = [w[:1] + w[1:].lower() if len(w) > 3 and w.isupper() and not re.fullmatch(r"[IVX]+", w) else w
               for w in t.split(" ")]
    return re.sub(r"\s+", " ", " ".join(woerter)).strip()


def _lb_deutscher_name(gid):
    """Deutscher Nebenname eines LaunchBox-Spiels (Region Germany/Austria/Switzerland) oder None."""
    teile = []
    for t in _lb_nebennamen(gid):
        if t in ("Wikipedia", "Video", "No information available") or t.startswith("<"):
            break
        teile.append(t)
    for i, t in enumerate(teile):
        if t in DEUTSCH:
            j = i - 1
            while j >= 0 and teile[j] in REGIONEN:     # "Name | Austria | Germany"
                j -= 1
            if j >= 0:
                return teile[j]
    return None


def originalname(name):
    """Originaltitel eines Spiels (deutsch, wenn es einen gibt) ueber LaunchBox -> Name oder None.
    Nur bei sicherem Treffer; passt nur ein Nebenname und gibt es keinen deutschen Titel,
    bleibt der Name, wie er ist (sonst wuerde aus einem deutschen Namen ein englischer)."""
    for n in namen_varianten(name):
        k = _lb_spiel(n)
        if not k:
            continue
        try:
            deutsch = _lb_deutscher_name(k[0])
        except Exception:
            deutsch = None
        if deutsch:
            return _titel_schoen(deutsch)
        if _passt(cover_normal(n), k[1]) >= 0.88:
            return _titel_schoen(k[1])
        break
    # LaunchBox kennt das Spiel nicht (oder nur als Neuauflage): deutscher Titel aus Wikidata
    return _wikidata_deutscher_titel(name)


def _wikidata_deutscher_titel(name):
    """Deutscher Titel eines Spiels aus Wikidata -> Name oder None (nur bei sicherem Treffer).
    Roemische Zahlen aus dem eigenen Namen bleiben ("Baphomets Fluch II", nicht "2")."""
    ziel = cover_normal(name)
    if not ziel:
        return None
    for n in namen_varianten(name):
        try:
            parameter = [("action", "wbsearchentities"), ("search", n), ("language", "de"), ("uselang", "de"),
                         ("type", "item"), ("limit", "10"), ("format", "json")]
            treffer = json.loads(_hole("https://www.wikidata.org/w/api.php?" + urlencode(parameter), timeout=10)).get("search", [])
        except Exception:
            raise                         # kein Netz: spaeter noch einmal pruefen
        for t in treffer:
            label = t.get("label") or ""
            beschreibung = (t.get("description") or "").lower()
            if not label or "spiel" not in beschreibung:
                continue
            titel = cover_normal(label)
            if cover_zahlen(titel) != cover_zahlen(ziel):
                continue
            # alle Woerter des eigenen Namens stecken im Titel, oder beide sind fast gleich
            if not (set(ziel.split()) <= set(titel.split()) or difflib.SequenceMatcher(None, ziel, titel).ratio() >= 0.9):
                continue
            if re.search(r"\b(II|III|IV|VI|VII|VIII)\b", name):
                label = re.sub(r"\b([2-8])\b", lambda m: ROEMISCH[m.group(1)], label)
            return _titel_schoen(label)
    return None


def name_berichtigen(r):
    """Im Vorschlag beim Hinzufuegen: falsch geschriebenen Namen durch den Originaltitel ersetzen."""
    try:
        neu = originalname(r["name"])
    except Exception:
        neu = None
    if neu and neu != r["name"]:
        r["name_vorher"] = r["name"]
        r["name"] = neu


def cover_kandidaten(name, engine="dos"):
    """Moegliche Cover in sinnvoller Reihenfolge (Generator): {"url", "titel", "quelle", ...}

    Zuerst unter dem Namen in der Dave Box (deutsches Cover, wenn es eins gibt),
    sonst ersatzweise das englische Cover (englischer Titel ueber Wikidata)."""
    varianten = namen_varianten

    gesehen = set()

    def neu(c):
        if c and c["url"] not in gesehen:
            gesehen.add(c["url"])
            return True
        return False

    # 1. LaunchBox: kennt deutsche Titel und deutsche Cover
    for n in varianten(name):
        c = _launchbox_suchen(n)
        if neu(c):
            yield c
    for n in varianten(name):
        c = _libretro_suchen(n, engine)
        if neu(c):
            yield c
    c = _archiv_cover_suchen(name)
    if neu(c):
        yield c
    englisch = []
    for n in varianten(name):                     # Langname zuerst, sonst die Kurzform ohne Untertitel
        englisch = englische_titel(n)
        if englisch:
            break
    for en in englisch:
        for n in varianten(en):
            for c in (_libretro_suchen(n, engine), _archiv_cover_suchen(n)):
                if neu(c):
                    c["englisch"] = True
                    yield c


def cover_suchen(name, engine="dos"):
    """-> erster Kandidat {"url", "titel", "quelle"} oder None (ungeprueft)"""
    return next(cover_kandidaten(name, engine), None)


def ist_archiv_platzhalter(pfad):
    """Das Saeulen-Logo, das archive.org liefert, wenn ein Eintrag kein eigenes Bild hat:
    fast nur Schwarz und Weiss, ueberwiegend schwarz – und klein (etwa 160×110).
    Grosse Bilder sind nie das Logo: manche echten Cover sind selbst schwarz-weiss (Beneath a Steel Sky)."""
    try:
        from PIL import Image
        with Image.open(pfad) as b:
            if b.size[0] > 400 or b.size[1] > 400:
                return False
            px = list(b.convert("RGB").resize((64, 64)).getdata())
    except Exception:
        return False
    bunt = sum(1 for r, g, b_ in px if max(r, g, b_) - min(r, g, b_) > 24)
    dunkel = sum(1 for r, g, b_ in px if max(r, g, b_) < 30)
    return bunt < len(px) * 0.02 and dunkel > len(px) * 0.6


def cover_bewerten(pfad):
    """Sieht das Bild wie ein echtes Front-Cover aus? -> (ok, grund)
    Falsch sind: das archive.org-Logo, Bildschirmfotos/Titelbilder (Querformat),
    Produktfotos einer Schachtel (heller, einfarbiger Hintergrund rundum) und Briefmarken-Bildchen."""
    try:
        from PIL import Image
        with Image.open(pfad) as b:
            b = b.convert("RGB")
            w, h = b.size
            px = b.resize((100, 100)).load()
    except Exception:
        return False, "kein lesbares Bild"
    if ist_archiv_platzhalter(pfad):
        return False, "archive.org-Platzhalter"
    if h / w < 0.9:
        return False, "Querformat (Bildschirmfoto oder Titelbild)"
    if w < 120 or h < 120:
        return False, "zu klein"

    def seite(punkte):
        """Anteil heller, fast grauer Pixel an einer Bildkante (Fotohintergrund)."""
        hell = sum(1 for x, y in punkte if min(px[x, y]) > 190 and max(px[x, y]) - min(px[x, y]) < 30)
        return hell / len(punkte)
    kanten = [seite([(x, y) for x in range(100) for y in range(3)]),           # oben
              seite([(x, y) for x in range(100) for y in range(97, 100)]),     # unten
              seite([(x, y) for x in range(3) for y in range(100)]),           # links
              seite([(x, y) for x in range(97, 100) for y in range(100)])]     # rechts
    if sum(1 for k in kanten if k > 0.5) >= 3:
        return False, "Foto einer Schachtel statt Cover"
    return True, ""


COVER_SCHARF = 400     # ab dieser Breite (Pixel) ist ein Cover gross genug fuer Kachel und Info-Fenster
COVER_KLEIN = 300      # darunter wirkt es aufgezogen unscharf: die Box sucht selbst ein groesseres


def _bild_breite(pfad):
    try:
        from PIL import Image
        with Image.open(pfad) as b:
            return b.size[0]
    except Exception:
        return 0


def cover_holen(sid, ueberschreiben=False, mindest_breite=0):
    """Sucht und speichert das Cover eines Spiels. -> Ergebnis oder None
    Jeder Kandidat wird geladen und geprueft (cover_bewerten). Ein grosses, echtes Front-Cover
    gewinnt sofort; sonst das groesste brauchbare. mindest_breite: nur ersetzen, wenn breiter
    (zum Verbessern eines zu kleinen, aber richtigen Covers)."""
    s = next((x for x in lade_spiele() if x["id"] == sid), None)
    if not s:
        raise RuntimeError("Spiel nicht gefunden.")
    vorhanden = [ICONS / f"{sid}.{e}" for e in ("png", "jpg") if (ICONS / f"{sid}.{e}").exists()]
    if vorhanden and not ueberschreiben:
        return None
    COVER.mkdir(parents=True, exist_ok=True)
    bestes = None                                   # (breite, probe, kandidat)
    for i, c in enumerate(cover_kandidaten(s["name"], s.get("engine", "dos"))):
        if i >= 8:
            break
        try:
            daten = _hole(c["url"], timeout=30)
            # libretro-thumbnails: manche Cover sind Git-Verweise (Text mit dem Namen der echten Datei)
            if len(daten) < 300 and daten.strip().endswith(b".png") and "/libretro-thumbnails/" in c["url"]:
                ziel = daten.strip().decode("utf-8", "replace").split("/")[-1]
                c["url"] = c["url"].rsplit("/", 1)[0] + "/" + quote(ziel)
                daten = _hole(c["url"], timeout=30)
        except Exception:
            continue
        endung = "png" if daten[:4] == b"\x89PNG" else "jpg" if daten[:2] == b"\xff\xd8" else None
        if not endung or len(daten) < 1000:
            continue
        probe = COVER / f"_probe-{sid}-{i}.{endung}"
        probe.write_bytes(daten)
        ok, grund = cover_bewerten(probe)
        breite = _bild_breite(probe)
        if not ok or breite <= mindest_breite:
            probe.unlink(missing_ok=True)
            if not ok:
                print(f"Cover für {s['name']} verworfen ({c['quelle']}: {grund})", flush=True)
            continue
        if bestes is None or breite > bestes[0]:
            if bestes:
                bestes[1].unlink(missing_ok=True)
            bestes = (breite, probe, c)
        else:
            probe.unlink(missing_ok=True)
        if breite >= COVER_SCHARF:
            break
    if not bestes:
        return None
    _breite, probe, c = bestes
    for p in vorhanden:
        p.unlink(missing_ok=True)
    ICONS.mkdir(parents=True, exist_ok=True)
    ziel = ICONS / f"{sid}{probe.suffix}"
    if max(_bild_breite(probe), 0) > 1600:                # riesige Scans fuer die Kachel verkleinern
        from PIL import Image
        with Image.open(probe) as b:
            b = b.convert("RGB")
            b.thumbnail((1200, 1600))
            ziel = ICONS / f"{sid}.jpg"
            b.save(ziel, "JPEG", quality=90)
        probe.unlink(missing_ok=True)
    else:
        shutil.move(str(probe), str(ziel))
    _cover_geprueft_merken(sid)
    try:
        c["scheiben"] = scheiben_holen(sid, s["name"], c.get("lb_id"), ueberschreiben=True)
    except Exception:
        pass
    return c


# ---- Pruefung aller Cover (beim Start und bei "Cover suchen")
COVER_PRUEFUNG = COVER / "geprueft.json"


def _cover_bild(sid):
    return next((ICONS / f"{sid}.{e}" for e in ("png", "jpg") if (ICONS / f"{sid}.{e}").exists()), None)


def _cover_geprueft_merken(sid):
    bild = _cover_bild(sid)
    try:
        daten = json.loads(COVER_PRUEFUNG.read_text(encoding="utf-8"))
    except Exception:
        daten = {}
    if bild:
        daten[sid] = int(bild.stat().st_mtime)
    COVER.mkdir(parents=True, exist_ok=True)
    COVER_PRUEFUNG.write_text(json.dumps(daten, indent=1), encoding="utf-8")


def cover_braucht_pruefung(s):
    """Hat das Spiel ein Bild, das noch nicht (in dieser Fassung) geprueft wurde? Demos zeigen Screenshots."""
    if s.get("genre") == "Demoszene" or s.get("gruppe"):
        return False
    bild = _cover_bild(s["id"])
    if not bild:
        return False
    try:
        daten = json.loads(COVER_PRUEFUNG.read_text(encoding="utf-8"))
    except Exception:
        daten = {}
    return daten.get(s["id"]) != int(bild.stat().st_mtime)


def cover_pruefen(s):
    """Prueft das Bild eines Spiels; ist es kein echtes Cover, wird ein besseres gesucht.
    Findet sich keins, kommt das falsche Bild weg (lieber das Pixel-Symbol als ein falsches Cover).
    Ist es richtig, aber zu klein (unscharf), sucht die Box ein groesseres und behaelt sonst das alte.
    -> "ok" | "verbessert" | "ersetzt" | "entfernt" """
    try:
        import PIL.Image  # noqa: F401  – ohne Bildbibliothek nichts bewerten (sonst gilt jedes Cover als unlesbar und wird geloescht)
    except ImportError:
        return "ok"       # nicht als geprueft merken: sobald PIL da ist, wird nachgeholt
    bild = _cover_bild(s["id"])
    ok, grund = cover_bewerten(bild)
    if ok:
        breite = _bild_breite(bild)
        if breite < COVER_KLEIN:
            print(f"Cover von {s['name']} ist klein ({breite} Pixel) – suche ein größeres …", flush=True)
            try:
                if cover_holen(s["id"], ueberschreiben=True, mindest_breite=breite):
                    return "verbessert"
            except Exception:
                pass
        _cover_geprueft_merken(s["id"])
        return "ok"
    print(f"Cover von {s['name']} passt nicht ({grund}) – suche ein besseres …", flush=True)
    try:
        if cover_holen(s["id"], ueberschreiben=True):
            return "ersetzt"
    except Exception:
        pass
    bild.unlink(missing_ok=True)
    return "entfernt"


def namen_pruefen():
    """Einmal je Spiel: falsch geschriebenen Namen durch den Originaltitel ersetzen.
    Danach (und nach eigenem Umbenennen) bleibt der Name, wie er ist."""
    for s in lade_spiele():
        if s.get("name_geprueft") or s.get("genre") == "Demoszene" or s.get("gruppe"):
            continue
        try:
            neu = originalname(s["name"])
        except Exception:
            continue                      # kein Netz: beim naechsten Start noch einmal
        spiele = lade_spiele()
        x = next((y for y in spiele if y["id"] == s["id"]), None)
        if not x:
            continue
        if neu and neu != x["name"]:
            print(f"Name berichtigt: {x['name']} -> {neu}", flush=True)
            x["name_vorher"] = x["name"]
            x["name"] = neu
        x["name_geprueft"] = True
        speichere_spiele(spiele)


GENRE_ZUORDNUNG = [   # LaunchBox-Genre -> Dave-Box-Genre (erste passende Zeile gewinnt)
    ("Education", "Lernen"), ("Platform", "Jump & Run"), ("Racing", "Rennen"), ("Driving", "Rennen"),
    ("Role-Playing", "Rollenspiel"), ("Sports", "Sport"), ("Puzzle", "Knobeln"), ("Strategy", "Strategie"),
    ("Construction and Management", "Strategie"), ("Flight", "Simulation"), ("Simulation", "Simulation"),
    ("Adventure", "Abenteuer"), ("Shooter", "Action"), ("Action", "Action"), ("Beat 'em Up", "Action"),
    ("Fighting", "Action"), ("Board Game", "Knobeln"), ("Casino", "Knobeln"),
]


def genre_raten(name):
    """Passendes Dave-Box-Genre (Lernen, Action, …) aus LaunchBox -> str oder None"""
    for n in namen_varianten(name):
        k = _lb_spiel(n)
        if k:
            lb = _lb_details(k[0]).get("Genre", [])
            for muster, genre in GENRE_ZUORDNUNG:
                if any(muster.lower() in g.lower() for g in lb):
                    return genre
            return None
    return None


def genre_setzen(sid):
    """Spiel mit Platzhalter-Genre "Neu" bekommt sein echtes Genre (bleibt, wenn man es selbst gewaehlt hat)."""
    s = next((x for x in lade_spiele() if x["id"] == sid), None)
    if not s or s.get("genre") not in (None, "", "Neu"):
        return
    try:
        g = genre_raten(s["name"])
    except Exception:
        return                                # kein Netz: beim naechsten Start noch einmal
    if g:
        spiele = lade_spiele()
        x = next((y for y in spiele if y["id"] == sid), None)
        if x and x.get("genre") in (None, "", "Neu"):
            x["genre"] = g
            speichere_spiele(spiele)
            print(f"Genre gesetzt: {x['name']} -> {g}", flush=True)


def cover_pruefung_starten():
    """Beim Start im Hintergrund: alle noch ungeprueften Cover ansehen (ohne Fenster in der Oberflaeche)."""
    def laufen():
        time.sleep(5)
        namen_pruefen()
        for s in lade_spiele():
            genre_setzen(s["id"])
        for s in lade_spiele():
            try:
                if cover_braucht_pruefung(s):
                    cover_pruefen(s)
            except Exception:
                pass
        cover_fehlende_nachholen()
        loesungen_nachholen()
    threading.Thread(target=laufen, daemon=True).start()


COVER_SUCHE_STAND = 2      # hochzaehlen, wenn die Cover-Suche besser wird: Spiele ohne Cover werden dann neu versucht
COVER_FEHLT = COVER / "fehlt.json"


def cover_fehlende_nachholen():
    """Spiele ohne Cover: einmal je Stand der Cover-Suche noch einmal suchen (z.B. nach einer Verbesserung)."""
    try:
        daten = json.loads(COVER_FEHLT.read_text(encoding="utf-8"))
    except Exception:
        daten = {}
    for s in lade_spiele():
        if s.get("genre") == "Demoszene" or s.get("gruppe") or s.get("status") == "laedt" or _cover_bild(s["id"]):
            continue
        if daten.get(s["id"], 0) >= COVER_SUCHE_STAND:
            continue
        try:
            c = cover_holen(s["id"])
        except Exception:
            continue                          # kein Netz: beim naechsten Start noch einmal
        print(f"Fehlendes Cover für {s['name']}: {'gefunden (' + c['quelle'] + ')' if c else 'keins gefunden'}", flush=True)
        daten[s["id"]] = COVER_SUCHE_STAND
        COVER.mkdir(parents=True, exist_ok=True)
        COVER_FEHLT.write_text(json.dumps(daten, indent=1), encoding="utf-8")


def auto_cover(a, sid, notbild=None):
    """Beim Hinzufuegen: Cover suchen, wenn noch kein Bild da ist. Fehler sind egal.
    notbild: Vorschaubild von archive.org – nur, wenn keine Suche ein echtes Cover findet
    und es selbst die Pruefung besteht (oft ist es ein Bildschirmfoto, Schachtelfoto oder Logo)."""
    genre_setzen(sid)                 # "Neu" ist nur Platzhalter -> echtes Genre (Lernen, Action, …)
    a.text = "Suche ein Cover …"
    try:
        cover_holen(sid)
    except Exception:
        pass
    if not _cover_bild(sid) and notbild and Path(notbild).exists() and cover_bewerten(notbild)[0]:
        ICONS.mkdir(parents=True, exist_ok=True)
        shutil.copy2(notbild, ICONS / f"{sid}.jpg")
        _cover_geprueft_merken(sid)
    try:
        scheiben_holen(sid)              # CD-/Disketten-Fotos, falls das Cover schon da war
    except Exception:
        pass
    # Adventures: Komplettloesung im Hintergrund dazu (kann ein grosses PDF sein – nicht aufs Hinzufuegen warten)
    threading.Thread(target=lambda: _loesung_versuchen(sid), daemon=True).start()


# ---------------------------------------------------------------- Komplettloesungen (Adventures)
LOESUNG_SPERRE = threading.Lock()
LOESUNG_WIEDER = 30 * 86400          # nichts gefunden: nach 30 Tagen noch einmal suchen
LOESUNG_STAND = 2           # hochzaehlen bei neuer Quelle: Spiele ohne Loesung werden dann gleich neu versucht


def _loesung_versuchen(sid):
    try:
        loesung_holen(sid)
    except Exception as e:
        print("Komplettlösung:", e, flush=True)


def _ak_liste():
    """Uebersicht von adventures-kompakt.de, 30 Tage zwischengespeichert."""
    datei = COVER / "loesungen-ak.json"
    if datei.exists() and time.time() - datei.stat().st_mtime < 30 * 86400:
        return json.loads(datei.read_text(encoding="utf-8"))
    liste = loesungen.ak_liste(_hole)
    if liste:
        COVER.mkdir(parents=True, exist_ok=True)
        datei.write_text(json.dumps(liste, ensure_ascii=False), encoding="utf-8")
    return liste


def _bigell_liste():
    """Uebersicht von bigell.de, 30 Tage zwischengespeichert."""
    datei = COVER / "loesungen-bigell.json"
    if datei.exists() and time.time() - datei.stat().st_mtime < 30 * 86400:
        return json.loads(datei.read_text(encoding="utf-8"))
    liste = loesungen.bigell_liste(_hole)
    if liste:
        COVER.mkdir(parents=True, exist_ok=True)
        datei.write_text(json.dumps(liste, ensure_ascii=False), encoding="utf-8")
    return liste


def _loesung_merken(sid, **werte):
    spiele = lade_spiele()
    for x in spiele:
        if x["id"] == sid:
            x["loesung"] = {"geprueft": time.time(), "stand": LOESUNG_STAND, **werte}
            namen = handbuch.eintraege(HANDBUECHER / sid)
            if namen:
                x["handbuecher"] = namen
    speichere_spiele(spiele)


def loesung_holen(sid, nochmal=False):
    """Komplettloesung zu einem Adventure suchen und bei den Handbuechern ablegen.
    Reihenfolge: deutsche Web-Loesung (adventures-kompakt.de, sonst bigell.de), dann Archive.org in der Sprache der Box,
    dann in der anderen Sprache. -> Name der Datei oder None"""
    s = next((x for x in lade_spiele() if x["id"] == sid), None)
    if not s or not loesungen.ist_adventure(s):
        return None
    alt = s.get("loesung") or {}
    if not nochmal and (alt.get("datei") or (time.time() - alt.get("geprueft", 0) < LOESUNG_WIEDER
                                             and alt.get("stand", 1) >= LOESUNG_STAND)):
        return alt.get("datei")
    with LOESUNG_SPERRE:
        namen = list(dict.fromkeys(namen_varianten(s["name"])))
        try:
            for n in list(namen):
                for en in englische_titel(n)[:2]:
                    if en not in namen:
                        namen.append(en)
        except Exception:
            pass
        ordner = HANDBUECHER / sid
        sp = sprache()
        # 1. deutsch aus dem Netz (nur wenn die Box deutsch laeuft – sonst erst die englischen Hint Books)
        def deutsch_web():
            try:
                treffer = loesungen.ak_finden(namen, _ak_liste(), cover_normal, cover_zahlen)
            except Exception:
                treffer = None
            if not treffer:
                return None
            seite = loesungen.ak_holen(treffer[1], treffer[0], _hole)
            if not seite:
                return None
            ordner.mkdir(parents=True, exist_ok=True)
            titel = re.sub(r"[^\w .,!&()+-]", " ", treffer[0]).strip()
            name = f"Komplettlösung (Deutsch) – {titel}.html"
            (ordner / name).write_text(seite, encoding="utf-8")
            return name, treffer[1]
        # 1b. deutsch als Word-Datei von bigell.de (alte Adventures, die adventures-kompakt nicht hat)
        def deutsch_bigell():
            try:
                treffer = loesungen.bigell_finden(namen, _bigell_liste(), cover_normal, cover_zahlen)
                seite = treffer and loesungen.bigell_holen(treffer[1], treffer[0], _hole)
            except Exception as e:
                print("Komplettlösung bigell.de:", e, flush=True)
                return None
            if not seite:
                return None
            ordner.mkdir(parents=True, exist_ok=True)
            titel = re.sub(r"[^\w .,!&()+-]", " ", treffer[0]).strip()
            name = f"Komplettlösung (Deutsch) – {titel}.html"
            (ordner / name).write_text(seite, encoding="utf-8")
            return name, treffer[1]
        ergebnis = (deutsch_web() or deutsch_bigell()) if sp == "de" else None
        # 2. Archive.org (Loesungshefte, Hint Books, Text-Loesungen)
        if not ergebnis:
            try:
                funde = loesungen.suchen(namen, _hole, cover_normal, cover_zahlen, sp)
            except Exception as e:
                print("Komplettlösung suchen:", e, flush=True)
                return None                       # kein Netz: beim naechsten Mal noch einmal
            for f in funde[:4]:
                try:
                    ergebnis = _loesung_archiv(sid, f)
                except Exception as e:
                    print("Komplettlösung laden:", f["id"], e, flush=True)
                    ergebnis = None
                if ergebnis:
                    break
        if not ergebnis and sp != "de":
            ergebnis = deutsch_web() or deutsch_bigell()
        if not ergebnis:
            _loesung_merken(sid, datei=None)
            print(f"Keine Komplettlösung gefunden: {s['name']}", flush=True)
            return None
        _loesung_merken(sid, datei=ergebnis[0], quelle=ergebnis[1])
        if loesung_braucht_uebersetzung(next((x for x in lade_spiele() if x["id"] == sid), {})):
            threading.Thread(target=loesung_uebersetzen, args=(sid,), daemon=True).start()
        print(f"Komplettlösung für {s['name']}: {ergebnis[0]}", flush=True)
        return ergebnis[0]


# ---- Fremdsprachige Komplettloesung in die Sprache der Box uebersetzen (KI-Helfer, sonst Offline-Uebersetzer)
UEBERSETZ_SPERRE = threading.Lock()
UEBERSETZ_STUECK = 5000          # Zeichen je KI-Anfrage
UEBERSETZ_MAX = 400_000          # laengere Texte (ganze Buecher) nicht uebersetzen
SYSTEM_LOESUNG = """Du übersetzt die Komplettlösung eines alten Computerspiels ins Deutsche.
Regeln:
- Vollständig und genau übersetzen, nichts weglassen, nichts zusammenfassen, nichts dazuerfinden.
- Spielnamen, Orts- und Figurennamen, Befehle zum Eintippen und Codes bleiben wie im Original.
- Verben aus Point-and-Click-Spielen natürlich übersetzen (Use = Benutze, Pick up = Nimm, Talk to = Rede mit,
  Look at = Schau an, Open = Öffne, Give = Gib, Push = Drücke, Pull = Ziehe), außer es sind feste Befehle eines Textparsers.
- Zeilenumbrüche, Leerzeilen, Aufzählungen und Überschriften-Zeilen genau so beibehalten.
- Antworte nur mit dem übersetzten Text im Feld "text"."""
SCHEMA_LOESUNG = {"type": "object", "properties": {"text": {"type": "string"}},
                  "required": ["text"], "additionalProperties": False}


def loesung_braucht_uebersetzung(s):
    l = s.get("loesung") or {}
    return bool(sprache() == "de" and l.get("datei") and "(Englisch)" in l["datei"] and not l.get("uebersetzt")
                and Path(l["datei"]).suffix.lower() in (".txt", ".htm", ".html"))


def _loesung_text(pfad):
    """Text einer Loesungs-Datei (TXT oder HTML) mit Zeilenumbruechen."""
    if pfad.suffix.lower() == ".txt":
        return handbuch.text_lesen(pfad)
    roh = pfad.read_text(encoding="utf-8", errors="replace")
    roh = re.sub(r"(?is)<(head|script|style)[^>]*>.*?</\1>", "", roh)
    roh = re.sub(r'(?is)<p class="quelle">.*?</p>', "", roh)
    roh = re.sub(r"(?i)<br\s*/?>|</p>|</h\d>|</li>|</tr>|</div>", "\n", roh)
    roh = re.sub(r"(?i)<h\d[^>]*>", "\n\n", roh)
    import html as h
    return re.sub(r"\n{3,}", "\n\n", h.unescape(re.sub(r"<[^>]+>", "", roh))).strip()


def _stuecke(text, groesse):
    """Text an Absatzgrenzen in Stuecke von hoechstens `groesse` Zeichen teilen."""
    stuecke, jetzt = [], ""
    for absatz in re.split(r"(\n\s*\n)", text):
        while len(absatz) > groesse:                       # Riesen-Absatz: an Zeilen bzw. hart teilen
            schnitt = absatz.rfind("\n", 0, groesse)
            schnitt = schnitt if schnitt > groesse // 2 else groesse
            if jetzt:
                stuecke.append(jetzt)
                jetzt = ""
            stuecke.append(absatz[:schnitt])
            absatz = absatz[schnitt:]
        if len(jetzt) + len(absatz) > groesse and jetzt:
            stuecke.append(jetzt)
            jetzt = ""
        jetzt += absatz
    if jetzt.strip():
        stuecke.append(jetzt)
    return [x for x in stuecke if x.strip()]


def loesung_uebersetzen(sid):
    """Englische Komplettloesung ins Deutsche uebersetzen und zusaetzlich ablegen -> Dateiname oder None.
    Ohne KI-Helfer und ohne Offline-Uebersetzer bleibt es beim Original (spaeter noch einmal, s. loesungen_nachholen)."""
    with UEBERSETZ_SPERRE:
        s = next((x for x in lade_spiele() if x["id"] == sid), None)
        if not s or not loesung_braucht_uebersetzung(s):
            return None
        quelle = HANDBUECHER / sid / s["loesung"]["datei"]
        if not quelle.exists():
            return None
        text = _loesung_text(quelle)
        if len(text) < 300 or len(text) > UEBERSETZ_MAX:
            return None
        offline = uebersetzer_bereit("en", "de")          # erst offline (kostenlos), KI nur ohne Offline-Uebersetzer
        mit_ki = not offline and ki_status()["aktiv"] is not None
        if not mit_ki and not offline:
            print(f"Komplettlösung {s['name']}: keine KI und kein Übersetzer – bleibt vorerst englisch", flush=True)
            return None
        teile = []
        try:
            for i, stueck in enumerate(_stuecke(text, UEBERSETZ_STUECK)):
                if mit_ki:
                    v = ki_anfrage(SYSTEM_LOESUNG, f"Spiel: {s['name']}\n\nText:\n{stueck}", SCHEMA_LOESUNG, effort="low",
                                   freund_ok=False)
                    if v is None:                                  # am PC ohne KI (Probe)
                        return None
                    teile.append(v["text"])
                else:
                    teile.append(uebersetzen(stueck, "en", "de", namen=[s["name"]]) or stueck)
        except Exception as e:
            print(f"Komplettlösung {s['name']} übersetzen:", e, flush=True)
            return None                                            # z. B. kein Netz: beim naechsten Start noch einmal
        titel = re.sub(r"^Komplettlösung \(Englisch\) – ", "", Path(s["loesung"]["datei"]).stem)
        name = f"Komplettlösung (Deutsch, übersetzt) – {titel}.html"
        import html as h
        hinweis = (f"<p><i>Automatisch aus dem Englischen übersetzt ({'KI-Helfer' if mit_ki else 'Offline-Übersetzer'}). "
                   f"Das Original liegt daneben als „{h.escape(quelle.name)}“.</i></p>\n")
        seite = loesungen._seite(h.escape(f"{s['name']} – Komplettlösung"),
                                 hinweis + loesungen._text_als_html("\n\n".join(teile)),
                                 "übersetzt aus", s["loesung"].get("quelle") or quelle.name)
        (HANDBUECHER / sid / name).write_text(seite, encoding="utf-8")
        spiele = lade_spiele()
        for x in spiele:
            if x["id"] == sid and x.get("loesung"):
                x["loesung"]["uebersetzt"] = name
                namen = handbuch.eintraege(HANDBUECHER / sid)
                if namen:                                          # die deutsche Fassung zuerst
                    x["handbuecher"] = sorted(namen, key=lambda n: n != name)
        speichere_spiele(spiele)
        print(f"Komplettlösung für {s['name']} übersetzt: {name}", flush=True)
        return name


def _loesung_archiv(sid, fund):
    """Loesungs-Datei(en) eines Archive.org-Eintrags laden und mit klarem Namen ablegen -> (name, quelle) oder None"""
    dateien = loesungen.dateien(fund["id"], _hole)
    if not dateien:
        return None
    ordner = HANDBUECHER / sid
    arbeit = ARBEIT / f"_loesung_{sid}"
    shutil.rmtree(arbeit, ignore_errors=True)
    arbeit.mkdir(parents=True)
    anzeige = loesungen.anzeige_name(fund)
    gespeichert = None
    try:
        for name, _groesse in dateien:
            ziel = arbeit / Path(name).name
            with urllib.request.urlopen(urllib.request.Request(download_url(fund["id"], name), headers=KOPF),
                                        timeout=60) as r, open(ziel, "wb") as z:
                shutil.copyfileobj(r, z, 1 << 20)
        geladen = sorted(p for p in arbeit.iterdir() if p.is_file())
        # Archiv (z. B. DOTTSOLV.ZIP): auspacken, Texte/PDFs darin nehmen
        if len(geladen) == 1 and geladen[0].suffix.lower() in assistent.ARCHIV_ENDUNGEN:
            aus = arbeit / "_aus"
            assistent.entpacken(geladen[0], aus)
            geladen = sorted(p for p in aus.rglob("*") if p.is_file() and (
                p.suffix.lower() in (".pdf", ".htm", ".html") or handbuch.ist_text(p)))
        geladen = [p for p in geladen if p.suffix.lower() in (".pdf", ".htm", ".html") or handbuch.ist_text(p)]
        if not geladen:
            return None
        ordner.mkdir(parents=True, exist_ok=True)
        for i, p in enumerate(geladen[:6]):
            endung = p.suffix.lower() if p.suffix.lower() in (".pdf", ".htm", ".html") else ".txt"
            ziel = ordner / (anzeige + (f" ({i + 1})" if len(geladen) > 1 else "") + endung)
            if endung == ".txt":
                ziel.write_text(handbuch.text_lesen(p), encoding="utf-8")
            else:
                shutil.copy2(p, ziel)
            gespeichert = gespeichert or ziel.name
    finally:
        shutil.rmtree(arbeit, ignore_errors=True)
    return (gespeichert, f"https://archive.org/details/{fund['id']}") if gespeichert else None


def loesungen_nachholen():
    """Beim Start im Hintergrund: Adventures ohne Komplettloesung nachholen (je Spiel einmal, nichts gefunden:
    nach 30 Tagen noch einmal)."""
    for s in lade_spiele():
        if loesungen.ist_adventure(s) and not (s.get("loesung") or {}).get("datei"):
            alt = s.get("loesung") or {}
            if time.time() - alt.get("geprueft", 0) < LOESUNG_WIEDER and alt.get("stand", 1) >= LOESUNG_STAND:
                continue
            _loesung_versuchen(s["id"])
            time.sleep(3)                     # die Quellen nicht bedraengen
    for s in lade_spiele():                   # englische Loesungen nachtraeglich uebersetzen
        if loesungen.ist_adventure(s) and loesung_braucht_uebersetzung(s):
            try:
                loesung_uebersetzen(s["id"])
            except Exception as e:
                print("Komplettlösung übersetzen:", e, flush=True)


def cover_alle_starten():
    """Sucht Cover fuer alle Spiele ohne (richtiges) Bild und prueft alle vorhandenen (Hintergrund-Aufgabe)."""
    def arbeit(a):
        spiele = lade_spiele()
        gefunden = ersetzt = 0
        # 1. vorhandene Bilder pruefen
        for i, s in enumerate(spiele):
            if s.get("genre") == "Demoszene" or s.get("gruppe") or not _cover_bild(s["id"]):
                continue
            a.text = f"Prüfe das Cover von „{s['name']}“ …"
            a.prozent = 50 * i // max(1, len(spiele))
            try:
                r = cover_pruefen(s)
                ersetzt += r == "ersetzt"
            except Exception:
                pass
        # 2. fehlende Bilder, CDs und Disketten suchen
        ohne = [s for s in spiele if not _cover_bild(s["id"]) or not (SCHEIBEN / s["id"] / ".gesucht").exists()]
        for i, s in enumerate(ohne):
            a.text = f"Suche Cover, CDs und Disketten für „{s['name']}“ …"
            a.prozent = 50 + 50 * i // max(1, len(ohne))
            try:
                if cover_holen(s["id"]):
                    gefunden += 1
                else:
                    scheiben_holen(s["id"], s["name"])
            except Exception:
                pass
        return {"gefunden": gefunden, "gesucht": len(ohne), "ersetzt": ersetzt}
    return Aufgabe("Cover suchen", arbeit)


class Lautstaerke:
    wert = 50

    @classmethod
    def lesen(cls):
        if ATTRAPPE:
            return cls.wert
        try:
            aus = subprocess.run(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"],
                                 capture_output=True, text=True, timeout=3).stdout
            cls.wert = round(float(aus.split()[1]) * 100)
        except Exception:
            pass
        return cls.wert

    @classmethod
    def setzen(cls, wert):
        cls.wert = max(0, min(100, int(wert)))
        if not ATTRAPPE:
            subprocess.run(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{cls.wert}%"], timeout=3)
        return cls.wert


def flasher_starten(sprache="de", geraet="pi"):
    """Windows-Programm: Dave-Box-Flasher starten (SD-Karte fuer den Pi schreiben; geraet="miyoo":
    gleich mit „Miyoo Mini Plus“ – Karte FAT32 formatieren und Dave OS draufkopieren).
    Der Flasher fragt selbst per UAC nach Admin-Rechten – die bestaetigt der Nutzer."""
    if not (DESKTOP and os.name == "nt"):
        raise RuntimeError("Nur im Windows-Programm.")
    hier = Path(__file__).resolve().parent
    for exe in (hier.parent / "DaveBox-Flasher.exe",                        # installiert: {app}\DaveBox-Flasher.exe
                hier.parent / "davebox-pakete" / "DaveBox-Flasher.exe"):    # Entwicklung
        if exe.exists():
            import ctypes
            # ShellExecute "runas": UAC-Abfrage, die der Nutzer selbst bestaetigt. Sie wartet auf die
            # Antwort – deshalb im eigenen Thread, damit die Oberflaeche sofort weiterlaeuft.
            argumente = "--sprache " + ("en" if sprache == "en" else "de") + (" --miyoo" if geraet == "miyoo" else "")
            threading.Thread(target=lambda: ctypes.windll.shell32.ShellExecuteW(None, "runas", str(exe), argumente, str(exe.parent), 1),
                             daemon=True).start()
            return
    raise RuntimeError("Der Dave-Box-Flasher fehlt – bitte die Dave Box neu installieren.")


def system_aktion(aktion):
    befehle = {"neustart": ["sudo", "systemctl", "reboot"], "aus": ["sudo", "systemctl", "poweroff"]}
    if aktion not in befehle:
        raise RuntimeError("Unbekannte Aktion.")
    if DESKTOP:
        # Desktop-Programm: „Ausschalten“ beendet die Dave Box, „Neu starten“ nur den Server.
        # davebox_start.py schliesst dann das Fenster bzw. startet den Server neu (Rueckgabe 3).
        def ende():
            time.sleep(0.6)
            os._exit(0 if aktion == "aus" else 3)
        threading.Thread(target=ende, daemon=True).start()
        return
    if not ATTRAPPE:
        subprocess.Popen(befehle[aktion])


# ---------------------------------------------------------------- Updates aus GitHub
# Der Code der Box ist ein Git-Klon von github.com/ProD-byte/davebox. Kanal "stabil" = Zweig main
# (alle Boxen), Kanal "test" = Zweig test (Box des Entwicklers, Datei <DATEN>/update-kanal).
# Nach dem Update startet der Server neu; Systemaenderungen (Pakete, Dienste …) holt der
# root-Dienst davebox-nachruesten nach. Ablauf fuer Entwickler: README, Abschnitt "Updates".
# Am PC (Attrappe = Entwicklungsordner) wird nur angezeigt.

# Windows-App: kein Git-Klon, holt den Code als ZIP von GitHub (updates.AppUpdates)
UPDATES = updates.AppUpdates(HIER, DATEN) if DESKTOP else updates.Updates(HIER, DATEN, ATTRAPPE)
UPDATE_LOCK = UPDATES.lock
UPDATE_ZWEIG = UPDATES.zweig()          # (wird beim Kanalwechsel nachgefuehrt)


def _git(*args, timeout=60):
    return UPDATES.git(*args, timeout=timeout)


def _version():
    return UPDATES.version()


def update_status(pruefen=True):
    """Installierte Version, Kanal, ob auf GitHub etwas Neues liegt, Stand des Nachruestens.
    pruefen=False fragt GitHub nicht, sondern nimmt das zuletzt Gemerkte (Hintergrund-Pruefung)."""
    if not UPDATES.ist_klon():
        return {"da": False, "grund": "Diese Dave Box ist kein Git-Klon – Updates gehen hier nicht."}
    g = UPDATES.pruefen() if pruefen else UPDATES.gemerkt()
    st = {"da": True, "version": _version(), "neu": g["neu"], "geprueft": pruefen and not g.get("fehler"),
          "am_pc": ENTWICKLUNG, "app": DESKTOP, "auto": UPDATES.auto(), "eigene_aenderungen": UPDATES.eigene_aenderungen(),
          "kanal": UPDATES.kanal(), "zweig": UPDATES.zweig(), "weiter": bool(g.get("weiter")),
          "nachruesten": UPDATES.nr_status(), "hinweis": UPDATES.hinweis(), "neue_nummer": g.get("nummer"),
          "auto_fehler": UPDATE_AUTO_FEHLER["text"] if g["neu"] else None}
    if pruefen and g.get("fehler"):
        st["fehler"] = g["fehler"]
    return st


UPDATE_LAEUFT = {"seit": 0}               # die Oberflaeche zeigt dann „Neues Update wird installiert …“
UPDATE_AUTO_FEHLER = {"text": None}       # letzter Grund, warum das automatische Update nicht ging (fuer die Anzeige)


def _neuigkeiten():
    """Kurze Neuigkeiten in Alltagssprache (neuigkeiten.json im Programm) -> Liste Texte, neueste zuerst."""
    try:
        return [str(x["text"]) for x in json.loads((HIER / "neuigkeiten.json").read_text(encoding="utf-8"))]
    except Exception:
        return []


def update_einspielen(automatisch=False):
    """Neuen Stand holen und den Server neu starten – nur wenn gerade nichts laeuft."""
    UPDATE_LAEUFT["seit"] = time.time()
    try:
        return _update_einspielen(automatisch)
    except Exception:
        UPDATE_LAEUFT["seit"] = 0
        raise


def _update_einspielen(automatisch):
    if ENTWICKLUNG or (ATTRAPPE and not DESKTOP):
        raise RuntimeError("Am PC wird nicht aktualisiert – das ist der Entwicklungsordner.")
    if STARTER.status():
        raise RuntimeError("Erst das Spiel beenden, dann aktualisieren.")
    if any(not d["fertig"] for d in Aufgabe.downloads()):
        raise RuntimeError("Erst warten, bis die Downloads fertig sind.")
    vorher = VERSION_JETZT
    alt_neu = set(_neuigkeiten())
    titel_neu = [c.get("titel", "") for c in (UPDATES.gemerkt().get("neu") or [])]
    nachher = UPDATES.einspielen()       # stoesst danach auch das Nachruesten an
    if not nachher:
        UPDATE_LAEUFT["seit"] = 0
        return {"ok": True, "neustart": False, "version": _version()}
    # Was ist neu? Die neuen Eintraege aus neuigkeiten.json; gibt es keine, die Titel der Aenderungen
    neu = [x for x in _neuigkeiten() if x not in alt_neu][:8] or [x for x in titel_neu if x][:6]
    try:                                 # nach dem Neustart einmal zeigen: „Die Dave Box ist jetzt aktuell“
        (DATEN / "update-meldung.json").write_text(json.dumps(
            {"von": vorher, "nach": nachher.get("commit"), "titel": nachher.get("titel"), "zeit": time.time(),
             "automatisch": automatisch, "neu": neu, "nummer": nachher.get("nummer")}, ensure_ascii=False),
            encoding="utf-8")
    except OSError:
        pass

    def neu_starten():
        time.sleep(1.5)                          # Antwort noch rausschicken
        if DESKTOP:
            os._exit(3)                          # davebox_start.py startet den Server mit dem neuen Code neu
        os.execv(sys.executable, [sys.executable] + sys.argv)
    threading.Thread(target=neu_starten, daemon=True).start()
    return {"ok": True, "neustart": True, "version": nachher}


try:
    VERSION_JETZT = (_version() or {}).get("commit") if UPDATES.ist_klon() else None
except Exception:
    VERSION_JETZT = None
if MIYOO and not VERSION_JETZT:          # Miyoo: kein Git – Stand aus VERSION.txt („2026.12.13+6579088“, vom Kartenbau)
    try:
        VERSION_JETZT = (HIER / "VERSION.txt").read_text(encoding="utf-8").strip() or None
    except OSError:
        pass
SERVER_START = time.time()
LAN.version = VERSION_JETZT
AUTO_RUHE = 5 * 60                       # so lange niemand an der Box: dann darf das Update kommen


def update_meldung():
    """Nach einem Update (10 Minuten lang) – die Oberflaeche zeigt es einmal an."""
    try:
        m = json.loads((DATEN / "update-meldung.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if time.time() - m.get("zeit", 0) > 600 or m.get("nach") != VERSION_JETZT:
        return None
    return m


def ui_ruhe():
    """Sekunden seit der letzten Bedienung an einer offenen Oberflaeche (None = keine offen)."""
    jetzt = time.time()
    with _SEITEN_SPERRE:
        offen = [(z, e, erst) for z, e, erst in _SEITEN.values() if jetzt - z < 15]
    if not offen:
        return None
    return min(jetzt - max(e, erst) for _, e, erst in offen)


def update_auto_versuch():
    """Hintergrund: Update liegt bereit – einspielen, wenn die Box gerade frei ist. Alle Boxen sollen gleich
    aktuell sein (LAN-Party, Spiel holen, Uebertragen haengen an derselben Version)."""
    if STARTER.status() or any(not d["fertig"] for d in Aufgabe.downloads()):
        return
    if any(not a.fertig for a in list(Aufgabe.alle.values())):
        return                                   # Installation, Uebertragung, Holen … laeuft
    if (EMPFANG.stand or {}).get("zustand") == "laeuft" or FREIGABE.angebot or FREIGABE.offen() or LAN.eroeffnet:
        return
    ruhe = ui_ruhe()
    gerade_an = time.time() - SERVER_START < 180 and ruhe is not None and \
        all(e == 0 for z, e, erst in list(_SEITEN.values()))   # Box eben eingeschaltet, noch nichts bedient
    if ruhe is not None and ruhe < AUTO_RUHE and not gerade_an:
        return
    try:
        r = update_einspielen(automatisch=True)
        UPDATE_AUTO_FEHLER["text"] = None
        print("Automatisches Update:", r.get("version"), flush=True)
    except Exception as e:
        UPDATE_AUTO_FEHLER["text"] = str(e)[:300]
        print("Automatisches Update geht gerade nicht:", e, flush=True)


def update_aktion(daten):
    """POST /api/update/aktion: Kanal wechseln oder Nachruesten erneut anstossen."""
    global UPDATE_ZWEIG
    a = daten.get("aktion")
    if a == "kanal":
        UPDATES.kanal_setzen(daten.get("kanal"))
        UPDATE_ZWEIG = UPDATES.zweig()
        return update_status(pruefen=True)
    if a == "auto":
        UPDATES.auto_setzen(bool(daten.get("an")))
        return update_status(pruefen=False)
    if a == "nachruesten":
        if not UPDATES.nr_anstossen():
            raise RuntimeError("Das Nachrüsten ist auf dieser Box nicht eingerichtet.")
        return {"ok": True}
    raise RuntimeError("Unbekannte Aktion.")


# ---------------------------------------------------------------- Ersteinrichtung: nachladen
# Schritt "Herunterladen" im Assistenten (fertiges SD-Image): nach dem Netz holt die Box den
# neuesten Code und das KI-Paket – mit Fortschritt je Teil (Demoszene holt sich jeder selbst).
ERST_NEUSTART = {"noetig": False}


def _erst_attrappe(t, text):
    for i in range(1, 6):
        t.prozent, t.text = i * 20, f"{text} ({i} von 5, PC-Test)"
        time.sleep(0.5)
    t.text = "Fertig (PC-Test)"


def _erst_update(t):
    if ATTRAPPE:
        return _erst_attrappe(t, "Schaue auf GitHub nach …")
    t.prozent, t.text = 10, "Schaue auf GitHub nach …"
    st = update_status(pruefen=True)
    if not st.get("da"):
        t.text = st.get("grund") or "Updates gehen hier nicht."
        return
    if st.get("fehler"):
        raise RuntimeError(st["fehler"])
    if not st["neu"]:
        t.text = "Schon auf dem neuesten Stand."
        return
    if st.get("eigene_aenderungen"):
        raise RuntimeError("Auf der Box wurde am Code etwas geändert – Update übersprungen.")
    t.prozent, t.text = 40, f"Lade {len(st['neu'])} Neuerung(en) …"
    with UPDATE_LOCK:
        _git("pull", "--ff-only", "--quiet", "origin", UPDATE_ZWEIG, timeout=300)
    ERST_NEUSTART["noetig"] = True
    t.text = f"{len(st['neu'])} Neuerung(en) geladen."


# Demoszene laedt die Einrichtung bewusst NICHT: die holt sich jeder selbst (Menue "Demoszene").


def _erst_ki(t):
    pylibs = DATEN / "pylibs"
    if (pylibs / "anthropic").is_dir():
        t.text = "Schon da."
        return
    if ATTRAPPE:
        return _erst_attrappe(t, "Lade das Paket „anthropic“ …")
    t.prozent, t.text = 20, "Lade das Paket „anthropic“ …"
    r = subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--upgrade", "--target", str(pylibs),
                        "--break-system-packages", "anthropic"], capture_output=True, text=True, timeout=900)
    if r.returncode:
        raise RuntimeError("Das KI-Paket ließ sich nicht laden: " + ((r.stderr or r.stdout).strip().splitlines() or ["?"])[-1])
    t.text = "Installiert."


def _erst_nach_allem():
    ERSTEINRICHTUNG.merken(geladen=True)
    if ERST_NEUSTART["noetig"] and not STARTER.status():
        time.sleep(1)
        os.execv(sys.executable, [sys.executable] + sys.argv)   # neuer Code: Server neu starten


ERSTEINRICHTUNG.laden.teile_bauen = lambda: [
    ("update", "Dave-Box-Update", _erst_update),
    ("ki", "KI-Helfer (Python-Paket)", _erst_ki),
]
ERSTEINRICHTUNG.laden.nach_allem = _erst_nach_allem


def _erst_pads_koppeln():
    """Solange die Ersteinrichtung offen ist: Bluetooth-Gamepads im Kopplungsmodus von selbst koppeln.
    Wer nur ein Bluetooth-Pad hat, kann sonst nichts bedienen (Kopplungen sind im Image geloescht).
    Nur Geraete, die sich als Gamepad melden (Icon input-gaming) – die brauchen keine PIN."""
    time.sleep(8)
    while ERSTEINRICHTUNG.offen():
        try:
            st = BT._jetzt()
            if not st.get("da"):
                time.sleep(60)
                continue
            if not st.get("an"):
                BT.schalten(True)
            for g in BT.geraete(suchen=True).get("geraete", []):
                if g.get("art") == "gamepad" and not g.get("gekoppelt"):
                    try:
                        BT.koppeln(g["mac"])
                        ERSTEINRICHTUNG.pad_gekoppelt = g.get("name") or g["mac"]
                        print("Ersteinrichtung: Gamepad gekoppelt:", g.get("name"), flush=True)
                    except Exception as e:
                        print("Ersteinrichtung: Gamepad koppeln:", e, flush=True)
        except Exception as e:
            print("Ersteinrichtung, Bluetooth:", e, flush=True)
        time.sleep(4)


if not ATTRAPPE and ERSTEINRICHTUNG.offen():
    threading.Thread(target=_erst_pads_koppeln, daemon=True).start()


# ---------------------------------------------------------------- HTTP

TYPEN = {".html": "text/html; charset=utf-8", ".css": "text/css", ".js": "text/javascript",
         ".png": "image/png", ".jpg": "image/jpeg", ".svg": "image/svg+xml", ".json": "application/json",
         ".wav": "audio/wav", ".ico": "image/x-icon", ".woff2": "font/woff2", ".ttf": "font/ttf",
         ".pdf": "application/pdf", ".txt": "text/plain; charset=utf-8", ".htm": "text/html; charset=utf-8",
         ".doc": "application/msword", ".rtf": "application/rtf", ".jpeg": "image/jpeg", ".gif": "image/gif",
         ".webp": "image/webp"}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        if "/api/status" not in (str(args[0]) if args else ""):
            sys.stderr.write("%s\n" % (fmt % args))

    def antwort(self, daten, code=200):
        # default: Pfade (Path) u.ae. als Text – ein vergessenes str() darf nie eine Antwort blockieren
        roh = json.dumps(daten, ensure_ascii=False, default=str).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(roh)))
        self.end_headers()
        self.wfile.write(roh)

    def datei(self, pfad):
        if not pfad.is_file():
            self.send_error(404)
            return
        # stueckweise senden: Handbuch-PDFs koennen 100 MB+ haben, der Pi hat evtl. nur 1 GB RAM
        groesse = pfad.stat().st_size
        self.send_response(200)
        self.send_header("Content-Type", TYPEN.get(pfad.suffix.lower(), "application/octet-stream"))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(groesse))
        self.end_headers()
        with open(pfad, "rb") as f:
            shutil.copyfileobj(f, self.wfile, 256 * 1024)

    def pad_strom(self):
        """Gamepad-Zustand als Server-Sent Events (padbruecke.py) – laeuft, bis die Seite geht."""
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        offen = [True]
        ENDE_EREIGNIS = chr(10) * 2              # Leerzeile beendet ein Ereignis

        def schreiben(z):
            try:
                self.wfile.write(((": da" if z is None else "data: " + json.dumps(z)) + ENDE_EREIGNIS).encode())
                self.wfile.flush()
            except OSError:
                offen[0] = False
        PAD.strom(schreiben, lambda: offen[0])
        self.close_connection = True

    def do_GET(self):
        url = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        try:
            if url.path == "/api/spiele":
                spiele = lade_spiele()
                for s in spiele:
                    for endung in ("png", "jpg"):
                        bild = ICONS / f"{s['id']}.{endung}"
                        if bild.exists():
                            s["icon"] = f"/icons/{s['id']}.{endung}"
                            s["icon_zeit"] = int(bild.stat().st_mtime)
                    sch = scheiben_liste(s["id"])
                    if sch:
                        s["scheiben"] = sch
                    if s.get("cds"):                     # Musik-Spuren auf der CD -> „♫ Soundtrack“
                        n = soundtrack.anzahl([CD_ORDNER / c for c in s["cds"]])
                        if n:
                            s["soundtrack"] = n
                zeiten = spielzeit_laden()
                for s in spiele:
                    z = zeiten.get(s["id"])
                    if z:
                        s["spielzeit"], s["zuletzt"] = z.get("sekunden", 0), z.get("zuletzt")
                    if gamepad_belegung(s):
                        s["gamepad_fertig"] = True
                    if duke_spiel(s):                    # startet mit EDuke32 statt DOSBox (Technik-Anzeige)
                        s["eduke32"] = True
                return self.antwort(spiele)
            if url.path == "/api/status":
                return self.antwort({"laeuft": STARTER.status(), "meldung": STARTER.meldung_abholen(),
                                     "absturz": STARTER.absturz_abholen(),
                                     "auswurf": STARTER.auswurf_abholen(), "usb": usb_sticks(), "frei": freier_platz(),
                                     "lautstaerke": Lautstaerke.lesen(), "attrappe": SIMULIERT, "desktop": DESKTOP, "stumm": STUMM,
                                     "wlan": {"da": False} if DESKTOP else WLAN.status(),
                                     "bt": {"da": False} if DESKTOP else BT.status(), "downloads": Aufgabe.downloads(),
                                     "ki_install": ki_installieren.KI.zustand(),
                                     "kopplung": KOPPLUNG.status() if KOPPLUNG else None,
                                     "empfang": EMPFANG.status(),
                                     "angebote": angebote_status(),
                                     "musik_hier": musik_hier(q.get("seite"), q.get("eingabe")),
                                     "version": VERSION_JETZT, "aktualisiert": update_meldung(),
                                     "update_laeuft": time.time() - UPDATE_LAEUFT["seit"] < 600})
            if url.path == "/api/ki-installieren/bild":
                bild = ki_installieren.KI.bild
                if not bild:
                    return self.antwort({"fehler": "Noch kein Bild."}, 404)
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(bild)))
                self.end_headers()
                return self.wfile.write(bild)
            if url.path in ("/api/soundtrack", "/api/soundtrack/spur"):
                s = next((x for x in lade_spiele() if x["id"] == q.get("id")), None)
                cds = [CD_ORDNER / c for c in (s or {}).get("cds") or []]
                if url.path == "/api/soundtrack":
                    return self.antwort({"spuren": soundtrack.liste(cds)})
                cd = int(q.get("cd") or 0)
                if not 0 <= cd < len(cds):
                    return self.antwort({"fehler": "Diese CD gibt es nicht."}, 404)
                return soundtrack.senden(self, cds[cd], int(q.get("nr") or 0))
            if url.path == "/api/wlan":
                return self.antwort(WLAN.netze(q.get("neu") == "1"))
            if url.path == "/api/bluetooth":
                return self.antwort(BT.geraete(q.get("suchen") == "1"))
            if url.path == "/api/spielinfo":
                return self.antwort(spiel_info(q.get("id", ""), neu=q.get("neu") == "1"))
            if url.path == "/api/jukebox":
                return self.antwort(jukebox_alben(q.get("quelle", ""), q.get("suche", "")))
            if url.path == "/api/jukebox/album":
                return self.antwort(jukebox_album(q.get("quelle", ""), q.get("id", "")))
            if url.path == "/api/jukebox/datei":
                pfad = jukebox_datei_pfad(q.get("quelle", ""), q.get("id", ""), q.get("pfad", ""))
                if not pfad:
                    return self.antwort({"fehler": "Datei nicht gefunden."}, 404)
                return jukebox.senden(self, pfad)
            if url.path == "/api/jukebox/strom":
                return jukebox.strom(self, q.get("url", ""))
            if url.path == "/api/radio/titel":
                return self.antwort(radio_titel.titel(q.get("sender", "")))
            if url.path == "/api/spielinfo/mehr":
                return self.antwort(mehr_info(q.get("id", "")))
            if url.path == "/api/quellen":
                return self.antwort(quellen())
            if url.path == "/api/dateien":
                return self.antwort(datei_liste(q.get("quelle"), q.get("pfad", "")))
            if url.path == "/api/aufgabe":
                a = Aufgabe.alle.get(q.get("id"))
                return self.antwort(a.als_dict() if a else {"fehler": "Unbekannte Aufgabe"})
            if url.path == "/api/archiv/suche":
                return self.antwort(archiv_suche(q.get("text", ""), q.get("sammlung"), q.get("seite")))
            if url.path == "/api/archiv/bild":
                aid = q.get("id", "")
                if not re.fullmatch(r"[\w.\-]+", aid):
                    raise RuntimeError("Ungültig")
                gross = q.get("gross") == "1"
                cache = DATEN / "bildcache" / f"{aid}{'_gross' if gross else ''}.jpg"
                if not cache.exists():
                    cache.parent.mkdir(parents=True, exist_ok=True)
                    cache.write_bytes(vorschau_holen(aid, gross))
                return self.datei(cache)
            if url.path == "/api/update":
                return self.antwort(update_status(pruefen=q.get("pruefen", "1") == "1"))
            if url.path == "/api/archiv/dateien":
                return self.antwort(archiv_dateien(q.get("id")))
            if url.path == "/api/demoszene":
                return self.antwort(demoszene_liste())
            if url.path == "/api/einstellungen":
                return self.antwort(einstellungen())
            if url.path == "/api/lan":
                return self.antwort({**LAN.liste(lade_spiele(), spiel_fassung), "firewall": firewall_frei()})
            if url.path == "/api/fern":
                if not FERN:
                    return self.antwort({"fehler": "Fernsteuern gibt es nur in der Windows-App."}, 400)
                if q.get("stand"):
                    return self.antwort(FERN.koppel_stand(q["stand"], q.get("art") or "fern"))
                return self.antwort(FERN.suchen([b["ip"] for b in LAN.boxen_suchen() if not b.get("desktop")]) if q.get("suchen") == "1" else {"verbunden": FERN.zustand()})
            if url.path == "/api/freunde":
                return self.antwort(FREUNDE.status())
            if url.path == "/api/zuschauen":
                return self.antwort(_zuschau_antwort())
            if url.path == "/api/funk":
                return self.antwort(funk_status())
            if url.path == "/api/chat":
                return self.antwort(chat_status(q.get("mit")))
            if url.path == "/api/ki/teilen":
                return self.antwort(ki_teilen_status())
            if url.path == "/api/anzeige":
                return self.antwort(ANZEIGE.status(q.get("neu") == "1"))
            if url.path == "/api/ersteinrichtung":
                return self.antwort(ERSTEINRICHTUNG.status())
            if url.path == "/api/miyoo/wlan" and MIYOO:     # Dave OS: WLAN-Status, mit ?suchen=1 die Netze
                import miyoo_wlan
                q = parse_qs(url.query)
                return self.antwort({**miyoo_wlan.status(), "netze": miyoo_wlan.netze() if q.get("suchen") else []})
            if url.path == "/api/pad/strom":
                return self.pad_strom()
            if url.path == "/api/ki":
                return self.antwort(ki_status())
            if url.path == "/api/fernwartung":
                return self.antwort(FERNWARTUNG.status())
            if url.path == "/api/uebertragen":
                return self.antwort(uebertragen_info(q.get("id")))
            if url.path == "/api/schicken":
                if q.get("suchen") == "1":
                    return self.antwort(schicken_suchen())
                return self.antwort({"geschickt": geschickt_liste()})
            if url.path == "/api/programme":
                return self.antwort(programme_von(q.get("id")))
            if url.path == "/api/handbuecher":
                sid = q.get("id", "")
                if not re.fullmatch(r"[a-z0-9_\-]+", sid):
                    raise RuntimeError("Ungültige Spiel-ID.")
                return self.antwort(handbuch.liste(HANDBUECHER / sid))
            if url.path == "/api/handbuch/spielseite":       # Pause in DOSBox (Miyoo): erstes Handbuch als BMP
                sid = q.get("id", "")
                if not re.fullmatch(r"[a-z0-9_\-]+", sid):
                    raise RuntimeError("Ungültige Spiel-ID.")
                name = handbuch.erstes_bilderbuch(HANDBUECHER / sid, "en" if q.get("en") == "1" else "de")
                if not name:
                    return self.antwort({"fehler": "Kein Handbuch."}, 404)
                roh = handbuch.seite_als_jpeg(HANDBUECHER / sid, name, int(q.get("nr") or 0),
                                              min(int(q.get("w") or 640), 1600), min(int(q.get("h") or 454), 1800), "BMP")
                self.send_response(200)
                self.send_header("Content-Type", "image/bmp")
                self.send_header("Content-Length", str(len(roh)))
                self.send_header("X-Seiten", str(handbuch.seiten_anzahl(HANDBUECHER / sid, name)))
                self.end_headers()
                self.wfile.write(roh)
                return
            if url.path in ("/api/handbuch/seiten", "/api/handbuch/seite"):   # Seiten als Bild (Miyoo)
                sid = q.get("id", "")
                if not re.fullmatch(r"[a-z0-9_\-]+", sid):
                    raise RuntimeError("Ungültige Spiel-ID.")
                name = q.get("name", "")
                sicherer_pfad(HANDBUECHER / sid, name.rstrip("/") or ".")
                if url.path.endswith("seiten"):
                    return self.antwort({"seiten": handbuch.seiten_anzahl(HANDBUECHER / sid, name)})
                roh = handbuch.seite_als_jpeg(HANDBUECHER / sid, name, int(q.get("nr") or 0),
                                              min(int(q.get("w") or 640), 1600), min(int(q.get("h") or 480), 1600))
                self.send_response(200)
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Content-Length", str(len(roh)))
                self.end_headers()
                self.wfile.write(roh)
                return
            if url.path.startswith("/handbuch/"):
                pfad = sicherer_pfad(HANDBUECHER, unquote(url.path[10:]))
                e = pfad.suffix.lower()
                if pfad.is_file() and e not in handbuch.PDF | handbuch.BILD | {".htm", ".html"}:
                    roh = handbuch.text_lesen(pfad).encode("utf-8")   # DOS-Zeichensatz -> UTF-8
                    self.send_response(200)
                    self.send_header("Content-Type", "text/plain; charset=utf-8")
                    self.send_header("Content-Length", str(len(roh)))
                    self.end_headers()
                    self.wfile.write(roh)
                    return
                return self.datei(pfad)
            if url.path.startswith("/icons/"):
                return self.datei(sicherer_pfad(ICONS, unquote(url.path[7:])))
            rel = unquote(url.path.lstrip("/")) or "index.html"
            return self.datei(sicherer_pfad(WEB, rel))
        except Exception as e:
            return self.antwort({"fehler": str(e)}, 400)

    def do_POST(self):
        url = urlparse(self.path)
        laenge = int(self.headers.get("Content-Length") or 0)
        if url.path == "/api/empfang/paket":           # alle Dateien eines Spiels in einem Strom
            q = {k: v[0] for k, v in parse_qs(url.query).items()}
            try:
                return self.antwort(EMPFANG.paket(q.get("token"), laenge, self.rfile))
            except Exception as e:
                self.close_connection = True
                return self.antwort({"fehler": str(e)}, 400)
        if url.path == "/api/empfang/datei":           # grosse Datei: direkt auf die Platte, nicht in den Speicher
            q = {k: v[0] for k, v in parse_qs(url.query).items()}
            try:
                return self.antwort(EMPFANG.datei(q.get("token"), q.get("pfad", ""), laenge, self.rfile.read))
            except Exception as e:
                self.close_connection = True
                return self.antwort({"fehler": str(e)}, 400)
        try:
            daten = json.loads(self.rfile.read(laenge) or b"{}")
            if url.path == "/api/empfang/start":
                return self.antwort(EMPFANG.start(daten.get("eintrag"), daten.get("teile") or [], daten.get("gesamt") or 0,
                                                 bool(daten.get("ersetzen")), daten.get("von") or ""))
            if url.path == "/api/empfang/fertig":
                return self.antwort(EMPFANG.fertig(daten.get("token")))
            if url.path == "/api/empfang/abbrechen":
                return self.antwort(EMPFANG.abbrechen(daten.get("token")))
            if url.path == "/api/schicken":
                if daten.get("zurueck"):
                    return self.antwort(schicken_zurueckziehen(str(daten["zurueck"])))
                return self.antwort(spiel_schicken(daten.get("id"), str(daten.get("an") or ""),
                                                   str(daten.get("ip") or ""), daten.get("box")))
            if url.path == "/api/angebot":
                return self.antwort(angebot_antworten(str(daten.get("t") or ""), bool(daten.get("annehmen")),
                                                      bool(daten.get("ersetzen"))))
            if url.path == "/api/uebertragen":
                return self.antwort(spiel_uebertragen(daten.get("id"), daten.get("adresse", ""), bool(daten.get("ersetzen"))))
            if url.path == "/api/gesehen":
                return self.antwort(als_gesehen(daten.get("id")))
            if url.path == "/api/start":
                eintrag = next((s for s in lade_spiele() if s["id"] == daten.get("id")), None)
                if not eintrag:
                    raise RuntimeError("Spiel nicht gefunden.")
                if eintrag.get("neu"):
                    als_gesehen(eintrag["id"])
                befehl = eintrag.get("setup") if daten.get("modus") == "setup" else eintrag.get("start")
                if not befehl:
                    raise RuntimeError("Für dieses Spiel gibt es kein Setup.")
                STARTER.starte(eintrag, befehl)
                return self.antwort(STARTER.laeuft or {"ok": True})
            if url.path == "/api/hilfe":
                return self.antwort(hilfe_anwenden(daten.get("id"), daten.get("loesung")))
            if url.path == "/api/probe":
                return self.antwort(startprobe(daten.get("id")) or {"ok": None})
            if url.path == "/api/cd":
                return self.antwort(STARTER.cd_wechseln(daten.get("nr", 0)))
            if url.path == "/api/cd/ersetzen":
                return self.antwort(cd_ersetzen(daten.get("id"), daten.get("nr", 0), daten.get("quelle"),
                                                daten.get("pfad", "")))
            if url.path == "/api/cd/vorlage":
                return self.antwort(cd_aus_vorlage(daten.get("id"), daten.get("token")))
            if url.path == "/api/diskette":
                return self.antwort(STARTER.diskette_wechseln(daten.get("nr", 0)))
            if url.path == "/api/pause":
                return self.antwort(STARTER.pausieren() or {"ok": False})
            if url.path == "/api/weiter":
                return self.antwort(STARTER.weiterspielen() or {"ok": False})
            if url.path == "/api/spieltastatur":       # Bildschirmtastatur fuers laufende Spiel
                aktion = daten.get("aktion")
                if aktion == "auf":
                    return self.antwort(STARTER.tastatur_oeffnen() or {"ok": False})
                if aktion == "senden":
                    return self.antwort(STARTER.tastatur_senden(daten.get("text"), daten.get("taste"), bool(daten.get("enter"))))
                if aktion == "zu":
                    return self.antwort(STARTER.tastatur_zu() or {"ok": False})
                raise RuntimeError("Unbekannte Aktion.")
            if url.path == "/api/beenden":
                STARTER.beenden()
                return self.antwort({"ok": True})
            if url.path == "/api/wlan":
                aktion = daten.get("aktion")
                if aktion == "schalten":
                    return self.antwort(WLAN.schalten(bool(daten.get("an"))))
                if aktion == "verbinden":
                    return self.antwort(WLAN.verbinden(daten.get("ssid"), daten.get("kennwort") or None, bool(daten.get("verborgen"))))
                if aktion == "trennen":
                    return self.antwort(WLAN.trennen())
                if aktion == "vergessen":
                    return self.antwort(WLAN.vergessen(daten.get("ssid")))
                raise RuntimeError("Unbekannte Aktion.")
            if url.path == "/api/bluetooth":
                aktion, mac = daten.get("aktion"), daten.get("mac")
                if aktion == "schalten":
                    return self.antwort(BT.schalten(bool(daten.get("an"))))
                if aktion in ("koppeln", "verbinden"):
                    return self.antwort(BT.koppeln(mac))
                if aktion == "trennen":
                    return self.antwort(BT.trennen(mac))
                if aktion == "entfernen":
                    return self.antwort(BT.entfernen(mac))
                raise RuntimeError("Unbekannte Aktion.")
            if url.path == "/api/einstellungen":
                return self.antwort(einstellungen_setzen(daten))
            if url.path == "/api/ersteinrichtung":
                return self.antwort(ERSTEINRICHTUNG.aktion(daten))
            if url.path == "/api/miyoo/wlan" and MIYOO:     # Dave OS: mit einem Netz verbinden
                import miyoo_wlan
                return self.antwort(miyoo_wlan.verbinden(daten.get("ssid"), daten.get("kennwort")))
            if url.path == "/api/pad/attrappe" and ATTRAPPE:     # nur am PC: Gamepad-Knoepfe spielen (Test)
                PAD.setzen(daten.get("zustand"))
                return self.antwort({"ok": True})
            if url.path == "/api/update":
                return self.antwort(update_einspielen())
            if url.path == "/api/update/aktion":
                return self.antwort(update_aktion(daten))
            if url.path == "/api/funk":
                return self.antwort(funk_aktion(daten))
            if url.path == "/api/chat":
                return self.antwort(chat_aktion(daten))
            if url.path == "/api/ki/teilen":
                return self.antwort(ki_teilen_aktion(daten))
            if url.path == "/api/zuschauen":
                if daten.get("aktion") == "an":
                    try:
                        ZUSCHAUEN.an()
                    except OSError:
                        raise RuntimeError("Der Zuschau-Dienst ließ sich nicht starten (Port belegt?).")
                elif daten.get("aktion") == "aus":
                    ZUSCHAUEN.aus()
                    _ZUSCHAU_AUTO.update(an=False, seit_ende=None)
                elif str(daten.get("aktion", "")).startswith("hilfe_"):
                    return self.antwort(hilfe_aktion(daten))
                elif daten.get("aktion") == "auto" and isinstance(daten.get("wert"), bool):
                    e = einstellungen()
                    e["zuschauen_auto"] = daten["wert"]
                    _einstellungen_schreiben(e)
                else:
                    raise RuntimeError("Unbekannte Aktion.")
                return self.antwort(_zuschau_antwort())
            if url.path == "/api/freunde":
                if daten.get("aktion") == "beitreten":
                    return self.antwort(FREUNDE.beitreten(daten.get("id")))
                if daten.get("aktion") == "verlassen":
                    return self.antwort(FREUNDE.verlassen(daten.get("id")))
                if daten.get("aktion") == "freischalten":
                    return self.antwort(FREUNDE.windows_freischalten())
                if daten.get("aktion") == "zerotier_laden":
                    if sys.platform == "win32":
                        return self.antwort(FREUNDE.windows_laden(DATEN / "downloads"))
                    return self.antwort(FREUNDE.pi_installieren(lambda: UPDATES.nr_bei_bedarf(auch_nach_fehler=True)))
                raise RuntimeError("Unbekannte Aktion.")
            if url.path == "/api/fern":
                if not FERN:
                    return self.antwort({"fehler": "Fernsteuern gibt es nur in der Windows-App."}, 400)
                aktion = daten.get("aktion")
                if aktion == "koppeln":
                    return self.antwort(FERN.koppeln(daten.get("adresse", ""), daten.get("art") or "fern"))
                if aktion == "konsole":
                    return self.antwort(FERN.konsole_oeffnen(daten.get("adresse", ""), daten.get("name", "")))
                if aktion == "verbinden":
                    return self.antwort(FERN.verbinden(daten.get("adresse", ""), daten.get("name", "")))
                return self.antwort(FERN.trennen())
            if url.path == "/api/kopplung":
                if not KOPPLUNG:
                    return self.antwort({"fehler": "Nur auf der Dave Box."}, 400)
                return self.antwort(KOPPLUNG.antworten(daten.get("id"), bool(daten.get("zulassen"))))
            if url.path == "/api/lan/eroeffnen":
                return self.antwort(lan_eroeffnen(daten.get("id")))
            if url.path == "/api/lan/holen":
                return self.antwort(lan_holen(daten.get("ip"), daten.get("port"), daten.get("t"), daten.get("box"),
                                              bool(daten.get("ersetzen"))))
            if url.path == "/api/lan/firewall":
                return self.antwort(firewall_freigeben())
            if url.path == "/api/lan/mitspielen":
                return self.antwort(lan_mitspielen(daten.get("id"), daten.get("ip"), daten.get("port"), daten.get("box")))
            if url.path == "/api/lautstaerke":
                return self.antwort({"lautstaerke": Lautstaerke.setzen(daten.get("wert", 50))})
            if url.path == "/api/dateien/loeschen":
                return self.antwort(datei_loeschen(daten.get("quelle"), daten.get("pfade") or daten.get("pfad")))
            if url.path == "/api/direkt":
                direkt_starten(daten.get("quelle"), daten.get("pfad"))
                return self.antwort({"ok": True})
            if url.path == "/api/analyse":
                return self.antwort(analyse_starten(daten.get("quelle"), daten.get("pfad")).als_dict())
            if url.path == "/api/archiv/laden":
                hb = daten.get("handbuecher")
                return self.antwort(archiv_laden(daten.get("id"), daten.get("dateien") or daten.get("datei"),
                                                 daten.get("titel"), hb if isinstance(hb, list) else None).als_dict())
            if url.path == "/api/download/loeschen":
                return self.antwort(download_loeschen(daten.get("token"), daten.get("id")))
            if url.path == "/api/download/weg":
                Aufgabe.download_abholen(aid=daten.get("id"))
                a = Aufgabe.alle.get(str(daten.get("id")))
                if a and getattr(a, "ordner", None):
                    (a.ordner / "_auftrag.json").unlink(missing_ok=True)   # weggeklickt -> nicht wieder aufnehmen
                return self.antwort({"ok": True})
            if url.path == "/api/demoszene":
                return self.antwort(demos_starten(daten.get("ids") or [daten.get("id")]).als_dict())
            if url.path == "/api/handbuch/entfernen":
                return self.antwort(handbuch_entfernen(daten.get("id"), daten.get("name")))
            if url.path == "/api/archiv/dazu":
                return self.antwort(archiv_dazu(daten.get("spiel"), daten.get("id"), daten.get("dateien")).als_dict())
            if url.path == "/api/hinzufuegen":
                return self.antwort(hinzufuegen_starten(daten).als_dict())
            if url.path == "/api/ki-installieren":
                was = daten.get("aktion")
                if was == "start":
                    return self.antwort(ki_installieren.KI.starten(daten.get("id")))
                if was == "stopp":
                    return self.antwort(ki_installieren.KI.stoppen())
                if was == "weg":
                    ki_installieren.KI.wegklicken()
                    return self.antwort({"ok": True})
                raise RuntimeError("Unbekannte Aktion.")
            if url.path == "/api/installieren":
                return self.antwort(nochmal_installieren(daten.get("id")))
            if url.path == "/api/spiel":
                return self.antwort(spiel_speichern(daten))
            if url.path == "/api/entfernen":
                spiel_entfernen(daten.get("id"), bool(daten.get("dateien")))
                return self.antwort({"ok": True})
            if url.path == "/api/cover":
                if daten.get("alle"):
                    return self.antwort(cover_alle_starten().als_dict())
                c = cover_holen(daten.get("id"), ueberschreiben=True)
                if not c:
                    raise RuntimeError("Kein passendes Cover gefunden.")
                return self.antwort(c)
            if url.path == "/api/anzeige":
                return self.antwort(ANZEIGE.aktion(daten))
            if url.path == "/api/ki":
                if "chat" in daten:
                    return self.antwort(ki_chat_starten(daten).als_dict())
                if daten.get("aktion"):
                    return self.antwort(ki_konto(daten))
                if daten.get("aufgabe"):
                    return self.antwort(ki_aufgabe(daten).als_dict())
                return self.antwort(ki_starten(daten).als_dict())
            if url.path == "/api/system":
                system_aktion(daten.get("aktion"))
                return self.antwort({"ok": True})
            if url.path == "/api/flasher":
                flasher_starten(daten.get("sprache", "de"), daten.get("geraet", "pi"))
                return self.antwort({"ok": True})
            if url.path == "/api/attrappe/usb" and ATTRAPPE:
                marke = DATEN / "usb-stick.ein"
                marke.unlink() if marke.exists() else marke.touch()
                return self.antwort({"ok": True})
            self.send_error(404)
        except Exception as e:
            return self.antwort({"fehler": str(e)}, 400)


_SPERRE = None


def einziger_server(port):
    """Nur ein Dave-Box-Server pro Datenordner.

    Zwei Server auf denselben Daten raeumen sich gegenseitig den Arbeitsordner weg und
    setzen dieselben Downloads doppelt fort (beide haengen an dieselbe Datei an -> kaputt).
    Die Sperre haelt das Betriebssystem; stirbt der Server, ist sie sofort wieder frei."""
    global _SPERRE
    DATEN.mkdir(parents=True, exist_ok=True)
    f = open(DATEN / "server.sperre", "a+b")
    try:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        try:
            wer = (DATEN / "server.info").read_text(encoding="utf-8").strip()
        except OSError:
            wer = "unbekannt"
        print(f"Dave Box laeuft schon auf diesen Daten ({wer}). Dieser Start wird abgebrochen. "
              f"Erst den laufenden Server beenden.", file=sys.stderr, flush=True)
        sys.exit(3)
    _SPERRE = f
    (DATEN / "server.info").write_text(f"PID {os.getpid()}, Port {port}, seit {time.strftime('%d.%m. %H:%M')}",
                                       encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8642)))
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--demoszene", action="store_true", help="Demoszene-Klassiker einbinden und beenden (fürs SD-Image)")
    a = ap.parse_args()
    einziger_server(a.port)          # vor allem anderen: raeumt sonst die Arbeit des laufenden Servers weg
    if a.demoszene:
        class Zeile:
            prozent = 0
            def __setattr__(self, k, v):
                object.__setattr__(self, k, v)
                if k == "text":
                    print(v, flush=True)
        for t in demoszene.KLASSIKER + demoszene.TRACKER:
            try:
                demo_einbinden(t[0], Zeile())
            except Exception as e:
                print("Fehler:", e, flush=True)
        return
    # Reste abgebrochener Pruefungen wegraeumen; Downloads gehen weiter, wo sie aufgehoert haben
    shutil.rmtree(ARBEIT, ignore_errors=True)
    downloads_fortsetzen()
    LAN.starten()
    threading.Thread(target=_ki_teilen_schleife, daemon=True).start()
    if einstellungen().get("funk_an"):
        try:
            FUNK.einschalten()
        except Exception as e:
            print("Sprechfunk:", e, flush=True)
    if KOPPLUNG:
        koppeln.dienst_starten(KOPPLUNG)     # Port 8650: PCs bitten hier ums Fernsteuern
    if FERN:
        import atexit
        atexit.register(FERN.trennen)
    UPDATES.hintergrund_starten(lambda: bool(STARTER.status()), update_auto_versuch)   # Updates pruefen, System nachruesten
    cover_pruefung_starten()        # falsche Cover (Screenshot, Logo, Schachtelfoto) im Hintergrund ersetzen
    print(f"Dave Box {'(Attrappe) ' if ATTRAPPE else ''}auf http://{a.host}:{a.port}/  Daten: {DATEN}", flush=True)
    ThreadingHTTPServer((a.host, a.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
