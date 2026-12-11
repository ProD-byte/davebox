"""Dave Box – „KI installiert für mich“.

Klappt die Installation oder der erste Start eines DOS-Spiels nicht, bedient die gewaehlte KI
(Claude, ChatGPT oder Gemini) das Installationsprogramm selbst – NUR in der DOSBox dieses Spiels –
und arbeitet, bis das Spiel startet. Grenzen: MAX_SCHRITTE Schritte, MAX_SEKUNDEN Sekunden,
jederzeit „Stopp“ (Knopf oder Notausgang F12).

So bedient die Box DOSBox Staging von aussen (alles nur ueber 127.0.0.1):
  * HTTP-API von DOSBox Staging (ab 0.83, Abschnitt [webserver], zufaelliger freier Port):
      - Textbildschirm lesen: BIOS-Datenbereich (Videomodus, Spalten, Zeilen, Cursor) und
        Bildspeicher B800 – die KI bekommt im Textmodus den genauen Text samt Markierung.
      - Tasten: direkt in den BIOS-Tastaturpuffer (0040:001E) schreiben und den Ende-Zeiger per
        Vergleichen-und-Tauschen weitersetzen. Unabhaengig von Tastaturlayout und Fensterfokus.
  * Bild: DOSBox-Taste Strg+F5 (Screenshot, Rohbild z. B. 720x400 oder 320x200) in einen eigenen
    Aufnahme-Ordner. Die Taste schickt die Box als echten Tastendruck (Notausgang.tasten: am PC
    per keybd_event, auf dem Pi per uinput) – genauso wie Strg+F4 beim CD-Wechsel.
  * Liest ein Programm die Tastatur an BIOS vorbei (eigener INT-9-Handler), bleibt der Puffer voll.
    Dann leert die Box ihn wieder und schickt dieselben Tasten als echte Tastendruecke.

Was die KI darf: Tasten druecken und Text tippen, warten, CD wechseln, das Installationsprogramm oder
eine DOS-Eingabe (C:) neu starten, das Startprogramm nennen. Befehle, die Dateien loeschen, Laufwerke
einbinden oder DOSBox umstellen (DEL, FORMAT, MOUNT, CONFIG …), lehnt die Box ab.

Am PC ohne KI zeigt eine Probe mit festen Schritten, dass Bild und Text ankommen. Zum Entwickeln kann
DAVEBOX_KI_POSTFACH auf einen Ordner zeigen (oder es gibt den Ordner <DATEN>/ki_postfach): Dann liegen dort frage.txt + bild.png, und die Antwort
(antwort.json im Antwortformat unten) schreibt jemand anderes – z. B. Claude Code beim Testen.
"""
import base64
import io
import json
import os
import re
import shutil
import socket
import struct
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import pause

MAX_SCHRITTE = 40
MAX_SEKUNDEN = 600

SRV = None          # das server-Modul (setzt einrichten)


def einrichten(srv):
    global SRV
    SRV = srv


def postfach():
    """Nur zum Entwickeln am PC: DAVEBOX_KI_POSTFACH oder ein Ordner <DATEN>/ki_postfach."""
    if os.environ.get("DAVEBOX_KI_POSTFACH"):
        return Path(os.environ["DAVEBOX_KI_POSTFACH"])
    p = SRV.DATEN / "ki_postfach"
    return p if SRV.ENTWICKLUNG and p.is_dir() else None


class Stopp(Exception):
    pass


# ================================================================ DOSBox fernbedienen

def freier_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


# Tastennamen der KI -> interner Name (wie in notausgang.tasten)
TASTEN_NAMEN = {
    "enter": "enter", "eingabe": "enter", "return": "enter", "esc": "esc", "escape": "esc", "tab": "tab",
    "leertaste": "leer", "leer": "leer", "space": "leer", "rücktaste": "rueck", "ruecktaste": "rueck",
    "backspace": "rueck", "hoch": "hoch", "oben": "hoch", "up": "hoch", "runter": "runter", "unten": "runter",
    "down": "runter", "links": "links", "left": "links", "rechts": "rechts", "right": "rechts", "pos1": "pos1",
    "home": "pos1", "ende": "ende", "end": "ende", "bildhoch": "bildhoch", "pageup": "bildhoch",
    "bildrunter": "bildrunter", "pagedown": "bildrunter", "einfg": "einfg", "insert": "einfg", "entf": "entf",
    "delete": "entf", "del": "entf", "strg": "strg", "ctrl": "strg", "alt": "alt", "umschalt": "umschalt",
    "shift": "umschalt", **{f"f{i}": f"f{i}" for i in range(1, 13)}}

# BIOS-Tastaturpuffer: (Zeichen, Scancode)
BIOS = {"enter": (13, 0x1C), "esc": (27, 0x01), "tab": (9, 0x0F), "leer": (32, 0x39), "rueck": (8, 0x0E),
        "hoch": (0, 0x48), "runter": (0, 0x50), "links": (0, 0x4B), "rechts": (0, 0x4D), "pos1": (0, 0x47),
        "ende": (0, 0x4F), "bildhoch": (0, 0x49), "bildrunter": (0, 0x51), "einfg": (0, 0x52), "entf": (0, 0x53),
        **{f"f{i}": (0, 0x3A + i) for i in range(1, 11)}, "f11": (0, 0x85), "f12": (0, 0x86)}
_US = {}
for _i, _c in enumerate("1234567890-="):
    _US[_c] = 0x02 + _i
for _i, _c in enumerate("qwertyuiop[]"):
    _US[_c] = 0x10 + _i
for _i, _c in enumerate("asdfghjkl;'`"):
    _US[_c] = 0x1E + _i
for _i, _c in enumerate("zxcvbnm,./"):
    _US[_c] = 0x2C + _i
_US["\\"], _US[" "] = 0x2B, 0x39
_UMSCHALT = dict(zip('!@#$%^&*()_+{}:"~|<>?', "1234567890-=[];'`\\,./"))


def bios_zeichen(ch):
    """Zeichen -> (Code, Scancode) fuer den BIOS-Puffer (Code in Codepage 437)."""
    try:
        code = ch.encode("cp437")[0]
    except (UnicodeEncodeError, IndexError):
        return None
    basis = _UMSCHALT.get(ch, ch.lower())
    return code, _US.get(basis, 0)


def kombi_bios(teile):
    """["alt", "x"] / ["umschalt", "tab"] / ["strg", "c"] -> (Code, Scancode) oder None."""
    *mods, t = teile
    mods = set(mods)
    if not mods:
        if t in BIOS:
            return BIOS[t]
        return bios_zeichen(t) if len(t) == 1 else None
    if mods == {"umschalt"} and t == "tab":
        return 0, 0x0F
    fn = re.fullmatch(r"f(\d+)", t)
    if fn and int(fn.group(1)) <= 10:
        n = int(fn.group(1)) - 1
        return {frozenset({"alt"}): (0, 0x68 + n), frozenset({"strg"}): (0, 0x5E + n),
                frozenset({"umschalt"}): (0, 0x54 + n)}.get(frozenset(mods))
    if len(t) == 1 and t.isalpha() and t.isascii():
        if mods == {"alt"}:
            return 0, _US[t]
        if mods == {"strg"}:
            return ord(t) - 96, _US[t]
    return None


class Fern:
    """Eine laufende DOSBox, bedient ueber ihre HTTP-API und Tastendruecke."""

    def __init__(self, ordner):
        self.port = freier_port()
        self.ordner = Path(ordner)
        self.ordner.mkdir(parents=True, exist_ok=True)
        for alt in self.ordner.glob("*.png"):
            alt.unlink(missing_ok=True)
        self.basis = f"http://127.0.0.1:{self.port}/api/v1"

    def conf(self):
        """Zusaetzliche Abschnitte fuer die dosbox.conf (nur localhost)."""
        return ["[webserver]", "webserver_enabled=on", "webserver_bind_address=127.0.0.1",
                f"webserver_port={self.port}",
                "[capture]", f"capture_dir={self.ordner}", "default_image_capture_formats=raw"]

    # ---------------------------------------------------------- HTTP
    def _get(self, pfad, zeit=3):
        with urllib.request.urlopen(self.basis + pfad, timeout=zeit) as r:
            return r.read()

    def _put(self, adresse, daten, vorher=None):
        kopf = {"Content-Type": "application/octet-stream"}
        if vorher is not None:
            kopf["If-Match"] = base64.b64encode(vorher).decode()
        req = urllib.request.Request(f"{self.basis}/memory/{hex(adresse)}", data=daten, method="PUT", headers=kopf)
        try:
            with urllib.request.urlopen(req, timeout=3):
                return True
        except urllib.error.HTTPError as e:
            if e.code == 412:            # jemand anderes (das Programm/die Tastatur) war schneller
                return False
            raise

    def bereit(self, warten=20):
        ende = time.time() + warten
        while time.time() < ende:
            try:
                self._get("/dosbox/info", 1)
                return True
            except Exception:
                time.sleep(0.3)
        return False

    # ---------------------------------------------------------- Bildschirm
    def bildschirm(self):
        """-> {"modus", "textmodus", "zeilen": [...], "markiert": [...], "cursor": [zeile, spalte]}"""
        b = self._get("/memory/0x400/0x100")
        modus = b[0x49]
        erg = {"modus": modus, "textmodus": modus in (0, 1, 2, 3, 7)}
        if not erg["textmodus"]:
            return erg
        spalten = b[0x4A] or 80
        zeilen = (b[0x84] or 24) + 1
        seite = struct.unpack_from("<H", b, 0x4E)[0]
        basis = 0xB0000 if modus == 7 else 0xB8000
        roh = self._get(f"/memory/{hex(basis + seite)}/{hex(spalten * zeilen * 2)}")
        zeichen = [c if c >= 32 else 32 for c in roh[0::2]]
        attr = roh[1::2]
        haeufig = max(set(attr), key=attr.count) if attr else 7
        text, markiert = [], []
        for z in range(zeilen):
            reihe = bytes(zeichen[z * spalten:(z + 1) * spalten]).decode("cp437", "replace")
            text.append(reihe.rstrip())
            # Stellen mit anderer Hintergrundfarbe (meist der gewaehlte Menuepunkt)
            lauf, start = None, 0
            for s in range(spalten + 1):
                a = attr[z * spalten + s] if s < spalten else None
                anders = a is not None and (a >> 4) != (haeufig >> 4)
                if anders and lauf is None:
                    lauf, start = True, s
                elif not anders and lauf:
                    stueck = reihe[start:s].strip()
                    if stueck and len(markiert) < 12:
                        markiert.append({"zeile": z + 1, "text": stueck})
                    lauf = None
        while text and not text[-1]:
            text.pop()
        erg.update(zeilen=text, markiert=markiert, cursor=[b[0x51] + 1, b[0x50] + 1])
        return erg

    def bild(self, notausgang):
        """Screenshot ueber DOSBox (Strg+F5) -> PNG-Bytes oder None."""
        # Windows: Fensterbild im Hintergrund holen – DOSBox springt dafuer nicht nach vorn
        daten = pause.fenster_bild(getattr(notausgang, "pid", None))
        if daten:
            return daten
        vorher = set(self.ordner.glob("*.png"))
        neu = []
        # auf dem Pi steht waehrenddessen die Oberflaeche vorn: DOSBox nur fuer Strg+F5 nach vorn holen
        with pause.KurzVorn():
            if not notausgang.tasten([("kombi", ["strg", "f5"])]):
                return None
            for _ in range(40):
                neu = [p for p in self.ordner.glob("*.png") if p not in vorher]
                if neu:
                    break
                time.sleep(0.1)
        if not neu:
            return None
        time.sleep(0.25)                      # fertig schreiben lassen
        daten = neu[0].read_bytes()
        for p in neu:
            p.unlink(missing_ok=True)
        return daten

    # ---------------------------------------------------------- Tastatur
    def _puffer(self):
        b = self._get("/memory/0x400/0x100")
        kopf, ende = struct.unpack_from("<HH", b, 0x1A)
        anfang, schluss = struct.unpack_from("<HH", b, 0x80)
        if not (0 < anfang < schluss <= 0x100):
            anfang, schluss = 0x1E, 0x3E
        return kopf, ende, anfang, schluss

    def puffer_leer(self):
        kopf, ende, _, _ = self._puffer()
        return kopf == ende

    def puffer_leeren(self):
        for _ in range(5):
            kopf, ende, _, _ = self._puffer()
            if kopf == ende or self._put(0x41C, struct.pack("<H", kopf), struct.pack("<H", ende)):
                return

    def taste(self, code, scan, warten=4.0):
        """Ein Zeichen in den BIOS-Puffer legen. False, wenn er voll bleibt (niemand liest)."""
        ende_zeit = time.time() + warten
        while time.time() < ende_zeit:
            kopf, ende, anfang, schluss = self._puffer()
            neu = ende + 2 if ende + 2 < schluss else anfang
            if neu == kopf:
                time.sleep(0.05)
                continue
            self._put(0x400 + ende, bytes([code, scan]))
            if self._put(0x41C, struct.pack("<H", neu), struct.pack("<H", ende)):
                return True
        return False

    def gelesen(self, warten=2.5):
        """Hat das Programm die Tasten abgeholt?"""
        ende = time.time() + warten
        while time.time() < ende:
            if self.puffer_leer():
                return True
            time.sleep(0.1)
        return False


# ================================================================ was die KI darf

VERBOTEN = {"del", "erase", "deltree", "format", "rd", "rmdir", "move", "ren", "rename", "attrib", "fdisk", "sys",
            "label", "mount", "imgmount", "boot", "config", "mixer", "serial", "ipxnet", "rescan", "loadrom",
            "keyb", "subst", "intro", "mousectl", "autotype", "exit", "edit", "debug", "copy",
            "xcopy", "replace", "recover", "choice"}


def text_erlaubt(text):
    """Nichts tippen, was Dateien loescht, Laufwerke einbindet oder DOSBox umstellt."""
    t = text.strip().lower()
    if not t:
        return True
    erstes = re.split(r"[\s/]", t)[0]
    if erstes.startswith("z:"):
        return False                 # Z: = DOSBox-eigene Werkzeuge
    name = erstes.split("\\")[-1].split(":")[-1].split(".")[0]
    if name in VERBOTEN:
        return False
    if ">" in t or "|" in t:
        return False                 # keine Umleitungen in Dateien
    return True


SYSTEM = """Du bedienst in der „Dave Box“ (einer Spielkonsole fuer alte DOS-Spiele, Raspberry Pi mit DOSBox)
selbst das Installationsprogramm eines DOS-Spiels, bis das Spiel startet. Bei jedem Schritt bekommst du ein
Bild vom DOSBox-Bildschirm (im Textmodus zusaetzlich den genauen Text) und entscheidest die NAECHSTE Eingabe.
Du arbeitest Schritt fuer Schritt: eine kleine Handlung, dann siehst du das Ergebnis.

So ist die Dave Box eingerichtet (DOSBox Staging – ein nachgebauter PC, du kennst ihn genau):

Laufwerke
- C: ist die Festplatte des Spiels (ein Ordner auf der Box, bleibt erhalten). Installiere immer nach C:,
  meist C:\\SPIELNAME – den Vorschlag des Installers uebernehmen. DOS-Namen: hoechstens 8 Zeichen + 3 Endung,
  keine Leerzeichen.
- D: ist das CD-Laufwerk (CD-Abbilder, MSCDEX laeuft schon). Fragt ein Installer nach dem CD-Laufwerk: D.
- A: ist das Diskettenlaufwerk mit den Disketten-Abbildern des Spiels (siehe „disketten“ und
  „diskette_im_laufwerk“ in der Lage). Ist A: stattdessen ein Ordner mit allen Installationsdateien
  („disketten“ = 0), liegen die Dateien ALLER Disketten schon darin: Fragt der Installer nach der naechsten
  Diskette, einfach bestaetigen (Enter), nichts wechseln.
- Z: gehoert DOSBox selbst (Werkzeuge) – nicht benutzen.

Erweiterungen (Add-ons, Missions-CDs, Datendisketten)
- Steht in der Lage „erweiterung_von“, ist das ein Add-on zu einem Spiel, das schon auf diesem C: liegt
  (z. B. „Warcraft II: Beyond the Dark Portal“ zu „Warcraft II“). Es MUSS in den Ordner des Hauptspiels:
  Fragt der Installer nach dem Ziel, genau diesen Ordner eintragen (steht in „erweiterung_von“ und in
  „auf_laufwerk_c“), nie einen neuen Ordner anlegen. Viele Add-ons pruefen, ob das Hauptspiel dort liegt –
  „nicht gefunden“ heisst fast immer: falscher Ordner.
- Gestartet wird danach meist das Programm im Ordner des Hauptspiels (oft ein eigenes, z. B. fuer die
  Erweiterung, sonst das des Hauptspiels mit Auswahl im Menue).
- Steht dort KEIN „erweiterung_von“, aber das Spiel ist erkennbar eine Erweiterung (Name, Installer fragt
  nach dem Hauptspiel, „Hauptspiel nicht gefunden“, Installer liegt in einem Ordner wie KEEPER\\DOSSETUP)
  und das Hauptspiel steht in „moegliche_hauptspiele“: sofort Aktion „hauptspiel“ mit dessen id. Die Box
  legt die Erweiterung dann auf das C: des Hauptspiels und startet den Installer dort neu. Bist du
  unsicher, ob oder zu welchem Spiel es eine Erweiterung ist: erst „netzsuche“, dann entscheiden.

Nicht aufgeben
- Kommst du nicht weiter (Fehlermeldung, unbekannter Installer, Spiel startet nicht), such im Internet
  nach einer Loesung: Aktion „netzsuche“ mit einer genauen Suchfrage (Spielname, Fehlermeldung, „DOSBox“).
  Das Ergebnis steht im naechsten Schritt unter „Ergebnis des letzten Schritts“ – dann probier es aus.
- „gescheitert“ nimmt die Box erst nach mindestens einer Netzsuche an, und nur, wenn es wirklich nicht geht
  (z. B. braucht Windows 95, Dateien fehlen auf der CD).

Disketten und CDs wechseln
- Wechseln geht NUR ueber die Aktionen „diskette“ bzw. „cd“ – nie selbst Strg+F4 druecken.
- Ablauf: Der Installer meldet „Bitte Diskette 2 einlegen …“ -> Aktion „diskette“ mit diskette_nummer 2 ->
  im naechsten Schritt die Meldung bestaetigen (meist Enter). Danach kurz „warten“, waehrend er kopiert.
- „Abort, Retry, Fail?“ / „Nicht bereit beim Lesen von Laufwerk A“: richtige Diskette/CD einlegen, dann R
  (Retry/Wiederholen). Nie F oder A, solange es noch eine Diskette gibt, die passen koennte.
- Meldet der Installer weiter eine falsche Diskette, schau auf „diskette_im_laufwerk“ – vielleicht hat er
  schon selbst weitergezaehlt.

Speicher und System
- 32 MB Arbeitsspeicher, XMS, EMS und UMB sind schon da (HIMEM/EMM386 braucht es nicht). Es gibt keine
  CONFIG.SYS/AUTOEXEC.BAT, die man aendern muesste: Will der Installer sie aendern oder eine Startdiskette
  (Boot-Diskette) anlegen, das ablehnen bzw. ueberspringen („Nein“, „Skip“, Esc).
- Schneller Pentium. Grafik: VGA bzw. SVGA (S3 Trio64, VESA 2.0, 4 MB). Wird gefragt: VGA/MCGA oder
  SVGA/VESA waehlen, nicht EGA/CGA/Tandy/Hercules.
- Nur Tastatur, keine Maus.

Ton (immer so einstellen, wenn gefragt)
- Soundeffekte (Digital/Sound FX): Sound Blaster 16 (sonst Sound Blaster Pro/Sound Blaster), Port 220,
  IRQ 5, DMA 1, High-DMA 5. Die Umgebungsvariable BLASTER ist gesetzt – „Autodetect“ klappt meist auch.
- Musik: General MIDI / MPU-401 an Port 330 (auch „Roland Sound Canvas“, „SC-55“, „General MIDI“).
  Ein echtes Roland MT-32/LAPC-1 gibt es NICHT. Gibt es kein General MIDI, dann Sound Blaster / AdLib.
- Keine Gravis Ultrasound, kein Pro Audio Spectrum, keine Tandy-/PC-Speaker-Wahl, wenn es Besseres gibt.

Typische Installer
- „Install to hard disk“ / „Auf Festplatte installieren“ waehlen, vollstaendige Installation (Platz ist
  genug). Kopierbestaetigungen mit Enter/Ja. Am Ende oft ein Sound-Setup (SETUP.EXE, SETSOUND, INSTALL):
  Werte wie oben.
- Fragt der Installer nach der Quelle: A: bei Disketten, D: bei CD.
- Nach dem Installer steht DOSBox an der DOS-Eingabe (C:\\>). Mit DIR im Spielordner das Startprogramm
  (.EXE/.COM/.BAT) finden und „fertig“ melden.
- Kopierschutz-Abfragen im Spiel (Wort aus dem Handbuch, Codescheibe) kannst du nicht loesen – dann „fertig“
  melden, sobald Titelbild/Menue laeuft, und es im „schritt“ erwaehnen.

Antwortformat (aktion):
- „eingabe“: Tasten druecken / Text tippen. „eingaben“ ist eine Liste, je Eintrag {"art":"text","wert":"C:\\\\KEEPER"}
  (tippt genau diese Zeichen, OHNE Enter) oder {"art":"taste","wert":"Enter"}. Tasten: Enter, Esc, Tab, Leertaste,
  Rücktaste, Hoch, Runter, Links, Rechts, Pos1, Ende, BildHoch, BildRunter, Einfg, Entf, F1–F12 und Kombinationen
  wie Alt+X, Strg+C, Umschalt+Tab. Hoechstens 20 Eintraege; lieber wenige und dann schauen, was passiert.
- „warten“: das Programm arbeitet (kopiert, laedt) – „warten_sekunden“ 2 bis 30.
- „cd“: andere CD einlegen („cd_nummer“ ab 1), wenn das Programm danach fragt.
- „diskette“: andere Diskette in A: einlegen („diskette_nummer“ ab 1), wenn das Programm nach der naechsten
  Diskette fragt. Erst einlegen, DANN die Meldung des Programms (meist mit Enter) bestaetigen. Welche Diskette
  gerade drin ist, steht in der Lage unter „diskette_im_laufwerk“.
- „installer“: Installationsprogramm neu starten (z. B. nach einem Fehler).
- „dos“: DOSBox neu starten mit der DOS-Eingabe auf C: (CDs eingelegt). Dort kannst du DIR, CD, ein Setup des
  Spiels (SETUP, SETSOUND, INSTALL …) oder das Spiel selbst aufrufen.
- „fertig“: Die Installation ist erledigt. „start_pfad“ = vollstaendiger DOS-Pfad des Spielprogramms auf C:
  (z. B. C:\\KEEPER\\DEEPER.EXE), „setup_pfad“ optional das Sound-Setup. Die Box probiert das Spiel dann
  unsichtbar aus und zeigt es dir danach laufend: Laeuft es richtig (Titelbild, Vorspann, Menue), antworte
  noch einmal „fertig“. Steht dort ein Fehler, behebe ihn (z. B. mit „dos“ und dem Setup).
- „hauptspiel“: Das Spiel ist eine Erweiterung zu einem installierten Spiel – „hauptspiel_id“ = dessen id
  aus „moegliche_hauptspiele“. Danach laeuft der Installer auf dem C: des Hauptspiels.
- „netzsuche“: Im Internet nach einer Loesung suchen – „suchfrage“ = was du wissen willst (deutsch oder
  englisch, mit Spielname und genauer Meldung).
- „gescheitert“: Es geht wirklich nicht (z. B. braucht Windows, Datei fehlt) – „grund“ in einfachen Worten.

Wenn das Installationsprogramm fertig ist, bleibt DOSBox an der DOS-Eingabe stehen (kein Neustart noetig).
Erlaubt ist nur, was ein Spieler im Installer und an der DOS-Eingabe fuer dieses Spiel tun wuerde. Befehle,
die Dateien loeschen/verschieben/kopieren, Laufwerke einbinden oder DOSBox umstellen (DEL, FORMAT, MOUNT,
CONFIG, COPY, Umleitungen mit > …), lehnt die Box ab. Du bist nur Helfer fuer diese Dave Box: keine
Downloads, nichts ausserhalb dieser DOSBox, nichts an der Dave Box selbst aendern.

„schritt“ ist EIN kurzer Satz fuer einen Laien auf Deutsch, was du gerade tust (z. B. „Ich waehle Deutsch
als Sprache.“). „notiz“ ist deine eigene kurze Gedaechtnisstuetze fuer die naechsten Schritte (was schon
erledigt ist, was als Naechstes kommt). Erfinde nichts, was nicht auf dem Bildschirm steht."""

_TEXT_ODER_NULL = {"anyOf": [{"type": "string"}, {"type": "null"}]}
SCHEMA = {
    "type": "object",
    "properties": {
        "schritt": {"type": "string"},
        "notiz": {"type": "string"},
        "aktion": {"type": "string", "enum": ["eingabe", "warten", "cd", "diskette", "installer", "dos", "hauptspiel", "netzsuche",
                                              "fertig", "gescheitert"]},
        "eingaben": {"type": "array", "items": {
            "type": "object",
            "properties": {"art": {"type": "string", "enum": ["text", "taste"]}, "wert": {"type": "string"}},
            "required": ["art", "wert"], "additionalProperties": False}},
        "warten_sekunden": {"anyOf": [{"type": "integer"}, {"type": "null"}]},
        "cd_nummer": {"anyOf": [{"type": "integer"}, {"type": "null"}]},
        "diskette_nummer": {"anyOf": [{"type": "integer"}, {"type": "null"}]},
        "start_pfad": _TEXT_ODER_NULL,
        "setup_pfad": _TEXT_ODER_NULL,
        "grund": _TEXT_ODER_NULL,
        "hauptspiel_id": _TEXT_ODER_NULL,
        "suchfrage": _TEXT_ODER_NULL,
    },
    "required": ["schritt", "notiz", "aktion", "eingaben", "warten_sekunden", "cd_nummer", "diskette_nummer", "start_pfad",
                 "setup_pfad", "grund", "hauptspiel_id", "suchfrage"],
    "additionalProperties": False,
}

SYSTEM_NETZ = """Du hilfst der „Dave Box“ (DOSBox Staging auf einem Raspberry Pi bzw. Windows-PC), ein altes
DOS-Spiel zu installieren und zum Laufen zu bringen. Such im Internet nach einer Loesung fuer die Frage
(Foren, Wikis wie PCGamingWiki, DOSBox-Kompatibilitaetslisten, Anleitungen, Handbuecher). Antworte knapp
und praktisch auf Deutsch: welche Tasten/Eingaben im Installer, welcher Ordner, welches Startprogramm,
welche Einstellung – so, dass man es an der DOS-Eingabe bzw. im Installer direkt umsetzen kann.
Die Laufwerke bindet die Box selbst ein (C: = Festplatte des Spiels, D: = CD, A: = Disketten): keine
MOUNT-/IMGMOUNT-Befehle, keine No-CD-Patches oder Downloads vorschlagen.
Erfinde nichts; wenn die Quellen sich widersprechen, nenne die wahrscheinlichste Loesung zuerst."""

SCHEMA_NETZ = {
    "type": "object",
    "properties": {"loesung": {"type": "string"}, "quellen": {"type": "array", "items": {"type": "string"}}},
    "required": ["loesung", "quellen"],
    "additionalProperties": False,
}

PROBE = [  # am PC ohne KI: zeigt nur, dass Bild und Text ankommen – drueckt keine Tasten
    {"schritt": "Probe ohne KI: Ich hole ein Bild vom DOSBox-Bildschirm.", "aktion": "warten", "warten_sekunden": 2},
    {"schritt": "", "aktion": "warten", "warten_sekunden": 2},
    {"schritt": "Probe beendet – hier ist keine KI angemeldet. Mit einer KI ginge es jetzt selbstständig weiter.",
     "aktion": "gescheitert", "grund": "Probe ohne KI (Einstellungen → KI-Helfer)."},
]


# ================================================================ die Schleife

class KiInstallation:
    def __init__(self):
        self.z = None
        self.bild = None              # letztes Bild (PNG) fuer die Oberflaeche
        self._stopp = threading.Event()
        self._sperre = threading.Lock()

    # ---------------------------------------------------------- fuer die Oberflaeche
    def zustand(self):
        z = self.z
        if not z:
            return None
        return dict(z, schritte=z["schritte"][-60:], sekunden=int((z.get("ende") or time.time()) - z["beginn"]))

    def laeuft(self):
        return bool(self.z and self.z["status"] == "laeuft")

    def wegklicken(self):
        if not self.laeuft():
            self.z = None

    def starten(self, sid):
        with self._sperre:
            if self.laeuft():
                raise RuntimeError("Die KI installiert gerade schon ein Spiel.")
            if SRV.STARTER.status():
                raise RuntimeError("Es läuft gerade ein Spiel. Bitte erst beenden.")
            s = next((x for x in SRV.lade_spiele() if x["id"] == sid), None)
            if not s:
                raise RuntimeError("Spiel nicht gefunden.")
            if s.get("engine") == "scummvm" or s.get("windows"):
                raise RuntimeError("Das kann die KI nur bei DOS-Spielen.")
            if not (s.get("installer") or s.get("start")):
                raise RuntimeError("Für dieses Spiel kennt die Dave Box weder Installer noch Startprogramm.")
            if not SRV.dosbox_programm() or SRV.SIMULIERT:
                raise RuntimeError("Dafür braucht die Dave Box DOSBox.")
            st = SRV.ki_status()
            demo = not st.get("aktiv")
            fach = demo and postfach()
            if demo and not SRV.ENTWICKLUNG:
                raise RuntimeError("Die Dave Box ist bei keiner KI angemeldet (Einstellungen → KI-Helfer).")
            self._stopp.clear()
            self.bild = None
            self.z = {"id": sid, "name": s["name"], "status": "laeuft", "text": "Die KI legt los …",
                      "schritte": [], "nr": 0, "max": MAX_SCHRITTE, "beginn": time.time(),
                      "grenze": 3600 if fach else MAX_SEKUNDEN,
                      "ki": "Postfach (Test)" if fach else ("Probe ohne KI" if demo else st.get("aktiv_name")),
                      "demo": bool(demo and not fach), "bild_nr": 0, "grund": None,
                      "netzsuchen": 0, "aufgeben": 0}
            threading.Thread(target=self._arbeit, args=(sid, s), daemon=True).start()
            return self.zustand()

    def stoppen(self):
        if self.laeuft():
            self._stopp.set()
            self.z["text"] = "Wird gestoppt …"
            if (SRV.STARTER.laeuft or {}).get("ki"):
                SRV.STARTER.beenden()
        return self.zustand()

    # ---------------------------------------------------------- intern
    def _melden(self, text, fuer_nutzer=True):
        self.z["text"] = text
        if fuer_nutzer and text:
            self.z["schritte"].append({"nr": self.z["nr"], "text": text, "zeit": time.strftime("%H:%M:%S")})

    def _pruefen(self):
        if self._stopp.is_set():
            raise Stopp("Gestoppt.")
        if time.time() - self.z["beginn"] > self.z["grenze"]:
            raise Stopp(f"Zeitgrenze erreicht ({self.z['grenze'] // 60} Minuten).")

    def _schlafen(self, sekunden):
        ende = time.time() + sekunden
        while time.time() < ende:
            self._pruefen()
            time.sleep(0.2)

    def _arbeit(self, sid, original):
        erfolg = False
        try:
            erfolg = self._schleife(sid)
        except Stopp as e:
            self.z.update(status="gestoppt", grund=str(e))
            self._melden(f"Angehalten: {e}")
        except Exception as e:
            self.z.update(status="fehler", grund=str(e))
            self._melden(f"Fehler: {e}")
        finally:
            if (SRV.STARTER.laeuft or {}).get("ki"):
                SRV.STARTER.beenden()
            if not erfolg:
                self._wiederherstellen(sid, original)
            self.z["ende"] = time.time()

    def _wiederherstellen(self, sid, original):
        """Ohne Erfolg: den Eintrag so lassen, wie er vorher war (die Dateien auf C: bleiben)."""
        spiele = SRV.lade_spiele()
        for i, x in enumerate(spiele):
            if x["id"] == sid and x != original:
                if x.get("c_von") and not original.get("c_von"):
                    # erkannt: Erweiterung zum Hauptspiel – das bleibt richtig, auch wenn es noch nicht klappte
                    original = dict(original, **{k: x[k] for k in ("c_von", "erweiterung_von", "genre") if k in x})
                spiele[i] = original
                SRV.speichere_spiele(spiele)
                break

    def _eintrag(self, sid):
        return next(x for x in SRV.lade_spiele() if x["id"] == sid)

    # ---------------------------------------------------------- DOSBox starten
    def _dosbox(self, lauf, befehl, fern):
        if SRV.STARTER.status():
            SRV.STARTER.beenden()
            time.sleep(0.5)
        SRV.STARTER.starte(lauf, befehl, fern=fern)
        if not fern.bereit():
            raise RuntimeError("DOSBox meldet sich nicht (HTTP-Schnittstelle). Ist DOSBox Staging 0.83 oder neuer da?")
        self._schlafen(2.5)
        # Pi: die Oberflaeche mit Live-Bild und Schritten vorn lassen, DOSBox arbeitet dahinter
        pause.oberflaeche_vorn()

    def _installer_starten(self, sid, fern):
        s = self._eintrag(sid)
        installer = s.get("installer")
        if not installer:
            raise RuntimeError("Für dieses Spiel gibt es kein Installationsprogramm.")
        lauf = dict(s, status="installieren")
        lauf.pop("start_cd", None)
        lauf.pop("parameter", None)
        lauf.update(installer)
        self._dosbox(lauf, lauf["start"], fern)

    def _dos_starten(self, sid, fern):
        s = self._eintrag(sid)
        lauf = {k: v for k, v in s.items() if k not in ("status", "parameter", "loadfix")}
        lauf.update(laufwerk="C", ordner="")
        self._dosbox(lauf, "", fern)

    # ---------------------------------------------------------- Startprogramm uebernehmen
    def _datei_auf_c(self, s, pfad):
        """C:\\KEEPER\\DEEPER.EXE -> (["KEEPER"], "DEEPER.EXE") wenn es die Datei gibt (Gross/Klein egal)."""
        m = re.fullmatch(r"\s*[cC]:\\?(.+?)\s*", (pfad or "").replace("/", "\\"))
        if not m:
            return None
        teile = [t for t in m.group(1).split("\\") if t]
        ort = SRV.c_wurzel(s)
        echt = []
        for t in teile:
            treffer = [p for p in ort.iterdir() if p.name.upper() == t.upper()] if ort.is_dir() else []
            if not treffer:
                return None
            ort = treffer[0]
            echt.append(ort.name.upper())
        if not ort.is_file() or ort.suffix.lower() not in (".exe", ".com", ".bat"):
            return None
        return echt[:-1], echt[-1]

    def _start_setzen(self, sid, start_pfad, setup_pfad):
        spiele = SRV.lade_spiele()
        s = next(x for x in spiele if x["id"] == sid)
        st = self._datei_auf_c(s, start_pfad)
        if not st:
            return f"„{start_pfad}“ gibt es auf C: nicht (oder es ist kein Programm)."
        ordner, datei = st
        s.update(laufwerk="C", ordner="\\".join(ordner), start=datei)
        s.pop("status", None)
        s.pop("start_cd", None)
        se = self._datei_auf_c(s, setup_pfad) if setup_pfad else None
        if se:
            s["setup"] = "C:\\" + "\\".join(se[0] + [se[1]])
        SRV.speichere_spiele(spiele)
        return None

    # ---------------------------------------------------------- KI fragen
    def _lage(self, s, phase, schirm, verlauf, hinweis, dosbox_an):
        c = SRV.c_wurzel(s)
        auf_c = []
        if c.is_dir():
            for d in sorted(c.iterdir()):
                if d.is_dir():
                    progs = sorted(p.name.upper() for p in d.iterdir()
                                   if p.is_file() and p.suffix.lower() in (".exe", ".com", ".bat"))[:15]
                    auf_c.append(f"{d.name.upper()}\\ ({', '.join(progs) or 'keine Programme direkt darin'})")
                elif d.suffix.lower() in (".exe", ".com", ".bat"):
                    auf_c.append(d.name.upper())
        haupt = None
        if s.get("c_von"):
            haupt = next((x for x in SRV.lade_spiele() if x.get("c_ordner") == s["c_von"] and x["id"] != s["id"]), None)
        inst = s.get("installer") or {}
        z = self.z
        lage = {
            "spiel": s["name"],
            "erweiterung_von": (f"{haupt['name']} (liegt auf demselben C: in C:\\{haupt.get('ordner') or '?'})"
                                if haupt else None),
            "installationsprogramm": (f"{inst.get('laufwerk', 'C')}:\\{inst.get('ordner') + chr(92) if inst.get('ordner') else ''}"
                                      f"{inst.get('start')}" if inst else None),
            "startprogramm_bisher": (f"{s.get('laufwerk', 'C')}:\\{s.get('ordner') + chr(92) if s.get('ordner') else ''}{s['start']}"
                                     if s.get("start") and s.get("status") != "installieren" else None),
            "cds": len(s.get("cds") or []),
            "cd_im_laufwerk": ((SRV.STARTER.laeuft or {}).get("cd_reihe") or [None])[(SRV.STARTER.laeuft or {}).get("cd_pos", 0)]
                              if (SRV.STARTER.laeuft or {}).get("cd_reihe") else None,
            "disketten": len(s.get("disketten") or []),
            "diskette_im_laufwerk": ((SRV.STARTER.laeuft or {}).get("disk_pos", 0) + 1
                                     if (SRV.STARTER.laeuft or {}).get("disketten") else None),
            "phase": {"installieren": "Installationsprogramm läuft", "dos": "DOS-Eingabe auf C:",
                      "spieltest": "Das Spiel wurde sichtbar gestartet – läuft es richtig?"}[phase],
            "dosbox_laeuft": dosbox_an,
            "auf_laufwerk_c": auf_c[:40],
            "netzsuchen_bisher": z.get("netzsuchen", 0),
            "schritt": f"{z['nr'] + 1} von {z['max']}",
            "noch_sekunden": int(z["grenze"] - (time.time() - z["beginn"])),
        }
        if lage["cd_im_laufwerk"] is not None:
            lage["cd_im_laufwerk"] += 1
        if not s.get("c_von"):
            try:
                kand = SRV.hauptspiel_kandidaten(s)
            except Exception:
                kand = []
            if kand:
                lage["moegliche_hauptspiele"] = kand
        text = "Lage:\n" + json.dumps(lage, ensure_ascii=False, indent=1)
        if verlauf:
            text += "\n\nBisher (die letzten Schritte):\n" + "\n".join(verlauf[-15:])
        if hinweis:
            text += "\n\nWICHTIG – Ergebnis des letzten Schritts: " + hinweis
        if schirm and schirm.get("textmodus"):
            text += ("\n\nBildschirm (Textmodus, Zeilen nummeriert):\n"
                     + "\n".join(f"{i + 1:2}|{z_}" for i, z_ in enumerate(schirm["zeilen"]))
                     + f"\nCursor: Zeile {schirm['cursor'][0]}, Spalte {schirm['cursor'][1]}")
            if schirm["markiert"]:
                text += "\nFarbig hervorgehoben: " + "; ".join(f"Z{m['zeile']}: {m['text']}" for m in schirm["markiert"])
        elif schirm:
            text += f"\n\nBildschirm: Grafikmodus (Videomodus {schirm['modus']:#x}) – siehe Bild."
        elif not dosbox_an:
            text += "\n\nDOSBox läuft gerade nicht (kein Bild). Mit „installer“ oder „dos“ geht es weiter."
        return text

    def _fragen(self, text, bild):
        bilder = [("image/png", bild)] if bild else []
        if not self.z.get("ki") or self.z["ki"] in ("Probe ohne KI", "Postfach (Test)"):
            if self.z["ki"] == "Postfach (Test)":
                return self._postfach(text, bild)
            i = min(self.z["nr"], len(PROBE) - 1)
            v = dict(PROBE[i])
            if i == 1:
                erste = next((l.split("|", 1)[1].strip() for l in text.splitlines()
                              if re.match(r"\s*\d+\|\S", l)), None)
                v["schritt"] = (f"Probe: Auf dem Bildschirm steht „{erste[:60]}“." if erste
                                else "Probe: Der Bildschirm zeigt Grafik – das Bild ist oben zu sehen.")
            time.sleep(1)
            return {"eingaben": [], "warten_sekunden": None, "cd_nummer": None, "diskette_nummer": None, "start_pfad": None,
                    "setup_pfad": None, "grund": None, "notiz": "", **v}
        return SRV.ki_anfrage(SYSTEM, text, SCHEMA, bilder=bilder, effort="low")

    def _netzsuche(self, frage, s):
        """Loesung im Internet suchen (Claude-Websuche) -> Ergebnis-Text fuer den naechsten Schritt."""
        frage = (frage or "").strip()[:400]
        if not frage:
            return "Keine Suchfrage angegeben."
        if self.z["netzsuchen"] >= 6:
            return "Schon 6 Netzsuchen – jetzt das Gefundene ausprobieren."
        self.z["netzsuchen"] += 1
        self._melden(f"Ich suche im Internet: „{frage[:120]}“")
        self.z["text"] = "Die KI sucht im Internet …"
        if self.z["ki"] in ("Probe ohne KI", "Postfach (Test)"):
            return "Netzsuche: (Probe ohne KI – keine Suche.)"
        text = (f"Spiel: {s['name']}\nFrage: {frage}\n\n"
                f"Lage: Installer {json.dumps(s.get('installer') or {}, ensure_ascii=False)}, "
                f"CDs {len(s.get('cds') or [])}, Disketten {len(s.get('disketten') or [])}")
        try:
            v = SRV.ki_anfrage(SYSTEM_NETZ, text, SCHEMA_NETZ, effort="medium", netz=True) or {}
        except Exception as e:
            return f"Netzsuche ging nicht ({e}). Versuch es mit deinem eigenen Wissen weiter."
        loesung = (v.get("loesung") or "").strip()[:1500]
        if not loesung:
            return "Die Netzsuche hat nichts Brauchbares gefunden. Probier einen anderen Weg."
        self._melden("Gefunden: " + loesung[:200] + ("…" if len(loesung) > 200 else ""))
        quellen = ", ".join((v.get("quellen") or [])[:3])
        return "Ergebnis der Netzsuche: " + loesung + (f" (Quellen: {quellen})" if quellen else "")

    def _postfach(self, text, bild):
        p = postfach()
        p.mkdir(parents=True, exist_ok=True)
        (p / "antwort.json").unlink(missing_ok=True)
        if bild:
            (p / "bild.png").write_bytes(bild)
        else:
            (p / "bild.png").unlink(missing_ok=True)
        (p / "frage.txt").write_text(text, encoding="utf-8")
        while True:
            self._pruefen()
            a = p / "antwort.json"
            if a.exists():
                time.sleep(0.2)
                try:
                    v = json.loads(a.read_text(encoding="utf-8"))
                except ValueError:
                    time.sleep(0.5)
                    continue
                a.unlink(missing_ok=True)
                (p / "frage.txt").unlink(missing_ok=True)
                return {k: v.get(k) for k in SCHEMA["properties"]} | {"eingaben": v.get("eingaben") or []}
            time.sleep(0.5)

    # ---------------------------------------------------------- Eingaben ausfuehren
    def _eingeben(self, fern, eingaben):
        """-> kurzer Bericht fuer die KI"""
        bios, echt = [], []        # gleiche Eingaben zweimal: fuer den BIOS-Puffer und als echte Tasten
        for e in (eingaben or [])[:20]:
            art, wert = e.get("art"), str(e.get("wert") or "")
            if art == "text":
                if not text_erlaubt(wert):
                    return f"Abgelehnt: „{wert}“ ist in der Dave Box nicht erlaubt. Nichts getippt."
                for ch in wert:
                    b = bios_zeichen(ch)
                    if not b:
                        return f"Abgelehnt: Das Zeichen „{ch}“ kann ich nicht tippen. Nichts getippt."
                    bios.append(b)
                    echt.append(("zeichen", ch))
            else:
                teile = [TASTEN_NAMEN.get(t.strip().lower(), t.strip().lower())
                         for t in re.split(r"\s*\+\s*", wert.replace(" ", "").lower()) if t.strip()]
                if not teile:
                    continue
                if "strg" in teile and any(re.fullmatch(r"f\d+", t) for t in teile) or teile == ["alt", "enter"]:
                    return f"Abgelehnt: „{wert}“ ist eine DOSBox-Taste. Zum CD-Wechsel „cd“ nehmen. Nichts getippt."
                b = kombi_bios(teile)
                if not b:
                    return f"Abgelehnt: Die Taste „{wert}“ kenne ich nicht. Nichts getippt."
                bios.append(b)
                echt.append(("kombi", teile))
        if not bios:
            return "Keine Eingabe."
        for code, scan in bios:
            if not fern.taste(code, scan):
                break
            time.sleep(0.03)
        else:
            if fern.gelesen():
                return "Getippt."
        # Das Programm holt die Tasten nicht aus dem BIOS-Puffer: als echte Tastendruecke schicken
        fern.puffer_leeren()
        with pause.KurzVorn():
            ok = SRV.STARTER.notausgang.tasten(echt)
        if ok:
            return "Getippt (als echte Tastendrücke, das Programm liest den Tastaturpuffer nicht)."
        return "Das Programm hat die Tasten nicht angenommen (vielleicht beschäftigt – erst warten)."

    # ---------------------------------------------------------- Hauptschleife
    def _schleife(self, sid):
        s = self._eintrag(sid)
        fern = Fern(SRV.DATEN / "ki_bilder")
        verlauf, hinweis = [], None
        if s.get("installer") and (s.get("status") == "installieren" or not s.get("start")):
            phase = "installieren"
            self._melden("Ich starte das Installationsprogramm.")
            self._installer_starten(sid, fern)
        else:
            phase = "dos"
            self._melden("Ich öffne die DOS-Eingabe des Spiels.")
            self._dos_starten(sid, fern)
        while True:
            self._pruefen()
            if self.z["nr"] >= self.z["max"]:
                raise Stopp(f"Schrittgrenze erreicht ({self.z['max']} Schritte).")
            an = bool((SRV.STARTER.status() or {}).get("ki"))
            if not an and time.time() - (getattr(SRV.STARTER, "notaus_zeit", 0) or 0) < 30:
                raise Stopp("Mit dem Notausgang beendet.")
            schirm = bild = None
            if an:
                self.z["text"] = "Ich schaue auf den Bildschirm …"
                try:
                    schirm = fern.bildschirm()
                except Exception:
                    schirm = None
                bild = fern.bild(SRV.STARTER.notausgang)
                if bild:
                    bild = _vergroessern(bild)
                    self.bild = bild
                    self.z["bild_nr"] += 1
            self.z["text"] = "Die KI überlegt …"
            frage = self._lage(self._eintrag(sid), phase, schirm, verlauf, hinweis, an)
            try:
                v = self._fragen(frage, bild)
            except RuntimeError as e:
                # einmal ausrutschen (Netz, Ueberlastung, ein Bild, das die KI nicht nimmt) ist kein Grund
                # aufzugeben: kurz warten und dieselbe Frage noch einmal stellen – ohne Bild
                if "angemeldet" in str(e) or "abgelehnt" in str(e):
                    raise
                self._melden(f"Die KI hatte einen Aussetzer ({e}). Ich frage noch einmal.")
                self._schlafen(5)
                self._pruefen()
                v = self._fragen(frage + "\n\n(Das Bildschirmfoto ging diesmal nicht mit.)", None)
            self._pruefen()
            hinweis = None
            self.z["nr"] += 1
            aktion = v.get("aktion")
            if v.get("schritt"):
                self._melden(v["schritt"])
            ergebnis = ""
            if aktion == "eingabe":
                ergebnis = self._eingeben(fern, v.get("eingaben")) if an else "DOSBox läuft nicht – nichts getippt."
                self._schlafen(1.5)
            elif aktion == "warten":
                self._schlafen(min(max(int(v.get("warten_sekunden") or 3), 1), 30))
                ergebnis = "Gewartet."
            elif aktion == "cd":
                try:
                    with pause.KurzVorn():        # Strg+F4 muss bei DOSBox ankommen
                        SRV.STARTER.cd_wechseln(int(v.get("cd_nummer") or 1) - 1)
                    ergebnis = f"CD {v.get('cd_nummer')} eingelegt."
                except Exception as e:
                    ergebnis = f"CD-Wechsel ging nicht: {e}"
                self._schlafen(1.5)
            elif aktion == "diskette":
                try:
                    with pause.KurzVorn():
                        SRV.STARTER.diskette_wechseln(int(v.get("diskette_nummer") or 1) - 1)
                    ergebnis = (f"Diskette {v.get('diskette_nummer')} liegt jetzt in A:. "
                                "Jetzt die Meldung des Programms bestätigen.")
                except Exception as e:
                    ergebnis = f"Diskettenwechsel ging nicht: {e}"
                self._schlafen(1.5)
            elif aktion == "installer":
                phase = "installieren"
                self._installer_starten(sid, fern)
                ergebnis = "Installationsprogramm neu gestartet."
            elif aktion == "dos":
                phase = "dos"
                self._dos_starten(sid, fern)
                ergebnis = "DOSBox mit DOS-Eingabe auf C: gestartet."
            elif aktion == "hauptspiel":
                try:
                    haupt = SRV.addon_zuordnen(sid, v.get("hauptspiel_id") or "")
                    self._melden(f"Das ist eine Erweiterung zu „{haupt['name']}“ – sie kommt in dessen Ordner.")
                    if self._eintrag(sid).get("installer"):
                        phase = "installieren"
                        self._installer_starten(sid, fern)
                        ergebnis = (f"Zugeordnet zu {haupt['name']}. Installer läuft jetzt auf dessen C: "
                                    "(siehe auf_laufwerk_c / erweiterung_von).")
                    else:
                        phase = "dos"
                        self._dos_starten(sid, fern)
                        ergebnis = f"Zugeordnet zu {haupt['name']}. DOS-Eingabe auf dessen C: gestartet."
                except RuntimeError as e:
                    ergebnis = f"Zuordnung ging nicht: {e}"
            elif aktion == "netzsuche":
                ergebnis = self._netzsuche(v.get("suchfrage") or v.get("schritt") or "", s)
            elif aktion == "fertig" and phase == "spieltest":
                SRV.STARTER.beenden()
                self.z.update(status="fertig", text="Fertig – das Spiel läuft!")
                self._melden("Geschafft: Das Spiel startet. Viel Spaß!")
                return True
            elif aktion == "fertig":
                fehler = self._start_setzen(sid, v.get("start_pfad"), v.get("setup_pfad"))
                if fehler:
                    hinweis = ergebnis = fehler + " Bitte den richtigen Pfad nennen."
                else:
                    SRV.STARTER.beenden()
                    time.sleep(0.8)
                    self._melden("Ich probiere das Spiel kurz unsichtbar aus …")
                    probe = SRV.startprobe(sid)
                    self._pruefen()
                    if probe and not probe.get("ok"):
                        hinweis = ergebnis = ("Startprobe NICHT bestanden: " + (probe.get("grund") or "") + " "
                                              + (probe.get("rat") or "") + " Bildschirm danach: "
                                              + " / ".join(probe.get("bildschirm") or [])[:600]
                                              + " – DOSBox ist jetzt an der DOS-Eingabe auf C:.")
                        self._melden("Das Spiel bricht noch ab – die KI sucht weiter.")
                        phase = "dos"
                        self._dos_starten(sid, fern)
                    else:
                        if probe and probe.get("angepasst"):
                            self._melden("Die Dave Box hat dabei angepasst: " + ", ".join(probe["angepasst"]))
                        self._melden("Ich starte das Spiel jetzt sichtbar und schaue nach.")
                        phase = "spieltest"
                        s = self._eintrag(sid)
                        self._dosbox(s, s["start"], fern)
                        self._schlafen(6)
                        ergebnis = ("Startprobe bestanden (lief 12 s ohne Abbruch). Das Spiel läuft jetzt sichtbar – "
                                    "läuft es richtig? Dann „fertig“.")
                        hinweis = ergebnis
            elif aktion == "gescheitert" and not self.z.get("demo") and self.z["ki"] != "Postfach (Test)" \
                    and (self.z["netzsuchen"] == 0 or self.z["aufgeben"] < 2):
                # Aufgeben gibt es nicht: erst im Netz suchen und das Gefundene ausprobieren
                self.z["aufgeben"] += 1
                if self.z["netzsuchen"] == 0:
                    self._melden("Noch nicht aufgeben – ich suche im Internet nach einer Lösung.")
                    ergebnis = self._netzsuche(f"{s['name']} DOS installieren / starten in DOSBox: "
                                               f"{v.get('grund') or 'Problem'}", s)
                else:
                    ergebnis = ("Nicht aufgeben: Probier zuerst die Lösung aus der Netzsuche aus "
                                "(oder such gezielter mit „netzsuche“).")
                hinweis = ergebnis
            elif aktion == "gescheitert":
                grund = v.get("grund") or "Die KI kommt nicht weiter."
                if self.z.get("demo"):
                    self.z.update(status="probe", grund=grund)     # Probe am PC ohne KI: kein Misserfolg
                    return False
                self.z.update(status="gescheitert", grund=grund)
                self._melden("Leider nicht geschafft: " + grund)
                return False
            else:
                ergebnis = "Unbekannte Aktion."
            if ergebnis and ergebnis not in ("Getippt.", "Gewartet."):
                hinweis = hinweis or ergebnis
            eing = ", ".join(f"{'„' + e['wert'] + '“' if e.get('art') == 'text' else e.get('wert')}"
                             for e in (v.get("eingaben") or [])) if aktion == "eingabe" else ""
            verlauf.append(f"{self.z['nr']}. {aktion}{' ' + eing if eing else ''} – {v.get('schritt', '')}"
                           f" → {ergebnis}{(' | Notiz: ' + v['notiz']) if v.get('notiz') else ''}")


def _vergroessern(png):
    """Kleine Rohbilder (320x200) doppelt so gross – die KI erkennt Schrift dann besser."""
    try:
        from PIL import Image
    except ImportError:
        return png
    try:
        b = Image.open(io.BytesIO(png))
        if b.width >= 600:
            return png
        b = b.convert("RGB").resize((b.width * 2, b.height * 2), Image.NEAREST)
        aus = io.BytesIO()
        b.save(aus, "PNG")
        return aus.getvalue()
    except Exception:
        return png


KI = KiInstallation()
