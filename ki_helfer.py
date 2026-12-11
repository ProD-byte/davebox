"""Dave Box – KI-Helfer beim Installieren („KI fragen“ im Vorschlag-Fenster).

Schaut sich an, was die Dave Box beim Pruefen eines Spiels gefunden hat (Dateiliste der
CD/Diskette/des Archivs, erkannte Programme, Hinweise, installierte Spiele) und schlaegt vor:
welches Installationsprogramm, welches Startprogramm, ob es eine Erweiterung zu einem
installierten Spiel ist – und erklaert in einfachen Worten, was im Installer zu tun ist
(Zielpfad, Soundkarte, CD-Wechsel).

Nutzt Claude ueber das offizielle Python-Paket „anthropic“. Anmelden geht direkt in der
Dave Box (Einstellungen → KI-Helfer):
  1. Mit Claude-Konto: startet  ant auth login --no-browser , zeigt den Link, der Nutzer
     meldet sich an (am Handy/PC oder hier) und tippt den Code ein. Die Anmeldung legt das
     ant-Werkzeug selbst ab (~/.config/anthropic), die Dave Box sieht kein Token.
  2. API-Schluessel: wird geprueft und NUR auf der Box gespeichert (<DATEN>/ki-zugang.json,
     nur fuer den Benutzer lesbar) – nie im Programmordner, nie in der Sicherung.
Ausserdem gilt wie beim SDK ueblich ANTHROPIC_API_KEY aus der Umgebung.
Fehlt Paket oder Zugang, meldet status() das und die Oberflaeche blendet den Knopf aus.
Modell: DAVEBOX_KI_MODELL (Standard claude-opus-5-5).
"""
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

MODELL = os.environ.get("DAVEBOX_KI_MODELL", "claude-opus-5-5")

anthropic = None


def _sdk():
    """Laedt das Paket erst beim Gebrauch – der Server haengt <DATEN>/pylibs erst nach den Imports an."""
    global anthropic
    if anthropic is None:
        try:
            import anthropic as paket
            anthropic = paket
        except ImportError:      # Paket nicht installiert -> KI nicht verfuegbar
            pass
    return anthropic

# wie GENRES in web/assistent.js
GENRES = ["Action", "Strategie", "Abenteuer", "Jump & Run", "Knobeln", "Rennen", "Simulation", "Rollenspiel", "Sport", "Lernen"]

# Was jede KI in der Dave Box ueber die Box wissen muss (gemeinsam fuer Einrichten, Suchen, Hilfe).
# Bei neuen Funktionen hier nachtragen – ki_installieren.SYSTEM hat zusaetzlich die Installer-Einzelheiten.
BOX_WISSEN = """So ist die Dave Box eingerichtet (DOSBox Staging, ein nachgebauter PC der 90er):
- Laufwerk C: ist die Festplatte des Spiels (dort hin wird installiert, meist C:\\SPIELNAME).
  Eine Erweiterung (Add-on, Missions-CD, Datendiskette) MUSS in den Ordner des Hauptspiels auf dessen C:
  (z. B. „Warcraft II: Beyond the Dark Portal“ in den Ordner von „Warcraft II“), nie in einen neuen Ordner.
- D: ist das CD-Laufwerk (CD-Abbilder, MSCDEX laeuft), A: das Diskettenlaufwerk. Liegen Installationsdateien
  als Ordner/Archiv vor, werden sie als A: eingelegt – dann sind alle Disketten schon drin (beim Installer
  „naechste Diskette“ einfach bestaetigen). Z: gehoert DOSBox selbst.
- CD oder Diskette wechseln: Strg + F4 oder unten auf das CD-/Disketten-Symbol tippen (dort auch gezielt
  „CD 2“ waehlen). „Abbrechen, Wiederholen, Ignorieren?“ -> richtige Scheibe einlegen, dann Wiederholen.
- Fehlen auf einer CD Musikspuren oder ist sie kaputt: Die bessere Fassung von Archive.org laden – die Box
  erkennt das vorhandene Spiel und fragt „CD ersetzen?“ (Notloesung: Bearbeiten -> „CD austauschen …“ vom
  USB-Stick). Spielstaende bleiben dabei erhalten.
- 32 MB Speicher, XMS/EMS/UMB schon da – keine CONFIG.SYS/AUTOEXEC.BAT und keine Startdiskette noetig.
  Grafik VGA/SVGA (VESA). Schneller Pentium; zu schnelle Spiele bremst „Tempo“ in Bearbeiten.
- Ton: Sound Blaster 16 (Port 220, IRQ 5, DMA 1, High-DMA 5); Musik General MIDI / MPU-401 an Port 330.
  Kein echtes Roland MT-32, keine Gravis Ultrasound.
- Was laeuft: DOS-Spiele; Abenteuer-Klassiker ueber ScummVM (Monkey Island, Indy, Day of the Tentacle …);
  Windows-3.1-Spiele in Windows 3.11, sobald es im Dave-Menue eingerichtet ist.
  Was NICHT laeuft: Spiele fuer Windows 95/98/XP und alles mit DirectX (z. B. Commandos, Age of Empires) –
  das ehrlich sagen statt Umwege vorzuschlagen.
- Bedienung: Maus, Touch, Tastatur oder Gamepad. Im Spiel oeffnet die Pause (Pause-Taste oder F11, Gamepad Select + Y oder Home) das Pause-Menue mit dem Handbuch. Handbuecher stehen unter „📖 Handbuch“ beim Spiel.
- Neue Spiele kommen von USB-Stick oder aus „Spiele aus dem Internet“ (Archive.org, Freeware)."""

SYSTEM = """Du hilfst in der „Dave Box“ beim Installieren alter DOS-Spiele. Die Dave Box ist ein
Raspberry Pi mit DOSBox Staging. Leser sind Laien – schreib kurz, freundlich, auf Deutsch, ohne Fachjargon.

""" + BOX_WISSEN + """
Viele CDs der Windows-95-Zeit haben oben ein SETUP.EXE fuer Windows und das DOS-Installationsprogramm in
einem Unterordner (z. B. DOSSETUP, DOS, INSTALL) – dann das DOS-Programm waehlen. Installer vom Typ
„windows“ in der Liste laufen nicht unter DOS: Ist es ein reines Windows-3.1-Spiel, setz „windows_spiel“.

Du bekommst als JSON, was die Dave Box gefunden hat. Waehle Programme NUR aus der Liste „programme“
(genau den Wert von „pfad“ und „ort“ uebernehmen) und Hauptspiele NUR aus „installierte_spiele“ (die „id“).
Wenn du etwas nicht sicher weisst, lass das Feld leer (null) und sag es in der Erklaerung.
Die Felder „schritte“ sind kurze Anweisungen fuer das Installationsprogramm bzw. den ersten Start
(hoechstens 6, je ein Satz). Erfinde keine Dateien, Pfade oder Spielfakten.
„titel“ ist der richtige, bekannte Name des Spiels (wie auf der Packung, hoechstens 40 Zeichen, ohne
„CD“, „Setup“ o. ae.), „art“ die passende Art aus der Liste, „jahr“ das Erscheinungsjahr – jeweils nur,
wenn du dir sicher bist, sonst null.

Du bist nur Helfer fuer diese Dave Box: Beziehe dich ausschliesslich auf ihren Inhalt (die gefundenen
Dateien, die installierten Spiele, die Einrichtung oben). Schlage nichts vor, was die Dave Box selbst
umbaut oder ausserhalb der Box liegt (keine anderen Programme, Downloads, Webseiten, Systemeingriffe).
Eine Frage des Nutzers, die nichts mit der Dave Box oder diesem Spiel zu tun hat, beantworte nicht,
sondern sag freundlich in der Erklaerung, dass du hier nur beim Einrichten der Spiele hilfst."""

SCHEMA = {
    "type": "object",
    "properties": {
        "erklaerung": {"type": "string"},
        "modus": {"type": "string", "enum": ["installieren", "spielen", "unklar"]},
        "installer_pfad": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        "installer_ort": {"anyOf": [{"type": "string", "enum": ["dateien", "cd", "diskette"]}, {"type": "null"}]},
        "start_pfad": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        "start_ort": {"anyOf": [{"type": "string", "enum": ["dateien", "cd", "diskette"]}, {"type": "null"}]},
        "erweiterung_von": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        "windows_spiel": {"type": "boolean"},
        "titel": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        "art": {"anyOf": [{"type": "string", "enum": GENRES}, {"type": "null"}]},
        "jahr": {"anyOf": [{"type": "integer"}, {"type": "null"}]},
        "schritte": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["erklaerung", "modus", "installer_pfad", "installer_ort", "start_pfad", "start_ort",
                 "erweiterung_von", "windows_spiel", "titel", "art", "jahr", "schritte"],
    "additionalProperties": False,
}


ZUGANG = None          # <DATEN>/ki-zugang.json, setzt einrichten()


def einrichten(daten):
    global ZUGANG
    ZUGANG = Path(daten) / "ki-zugang.json"


def _schluessel():
    try:
        return json.loads(ZUGANG.read_text(encoding="utf-8")).get("schluessel") if ZUGANG and ZUGANG.exists() else None
    except (OSError, ValueError):
        return None


def _profil_da():
    """Hat  ant auth login  hier eine Anmeldung abgelegt?"""
    basis = Path(os.environ["ANTHROPIC_CONFIG_DIR"]) if os.environ.get("ANTHROPIC_CONFIG_DIR") else \
        (Path(os.environ.get("APPDATA", "")) / "Anthropic" if sys.platform == "win32" else Path.home() / ".config" / "anthropic")
    return (basis / "credentials").is_dir() and any((basis / "credentials").glob("*.json"))


def _client(schluessel=None):
    schluessel = schluessel or _schluessel()
    if schluessel:
        return anthropic.Anthropic(api_key=schluessel, timeout=90.0, max_retries=1)
    return anthropic.Anthropic(timeout=90.0, max_retries=1)


def ant_befehl():
    return shutil.which("ant")


def status():
    """{"da", "grund", "modell", "art": schluessel|konto|umgebung|None, "ende" (letzte 4 Zeichen), "ant"}"""
    st = {"modell": MODELL, "ant": bool(ant_befehl()), "art": None, "ende": "", "anmeldung": LOGIN.zustand()}
    if _sdk() is None:
        return st | {"da": False, "grund": "Das Python-Paket „anthropic“ ist auf dieser Box nicht installiert."}
    s = _schluessel()
    if s:
        st.update(art="schluessel", ende=s[-4:])
    elif os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        st["art"] = "umgebung"
    elif _profil_da() or os.environ.get("ANTHROPIC_PROFILE"):
        st["art"] = "konto"
    if not st["art"]:
        return st | {"da": False, "grund": "Noch nicht bei Claude angemeldet (Einstellungen → KI-Helfer)."}
    return st | {"da": True, "grund": ""}


def schluessel_setzen(schluessel):
    """Prueft den Schluessel mit einer kostenlosen Abfrage (Modellliste) und speichert ihn."""
    schluessel = (schluessel or "").strip()
    if _sdk() is None:
        raise RuntimeError("Das Python-Paket „anthropic“ fehlt.")
    if not re.fullmatch(r"sk-ant-[A-Za-z0-9_\-]{20,}", schluessel):
        raise RuntimeError("Das sieht nicht wie ein Claude-API-Schlüssel aus (er beginnt mit „sk-ant-“).")
    try:
        _client(schluessel).models.list(limit=1)
    except anthropic.AuthenticationError:
        raise RuntimeError("Claude kennt diesen Schlüssel nicht. Bitte noch einmal kopieren.")
    except anthropic.PermissionDeniedError:
        raise RuntimeError("Dieser Schlüssel darf die Modelle nicht nutzen.")
    except anthropic.APIConnectionError:
        raise RuntimeError("Keine Verbindung zu Claude – ist die Dave Box im Internet?")
    except anthropic.APIStatusError as e:
        raise RuntimeError(f"Claude hat mit einem Fehler geantwortet ({e.status_code}).")
    ZUGANG.parent.mkdir(parents=True, exist_ok=True)
    tmp = ZUGANG.with_suffix(".neu")
    tmp.write_text(json.dumps({"schluessel": schluessel}), encoding="utf-8")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    tmp.replace(ZUGANG)
    return status()


def abmelden():
    if ZUGANG and ZUGANG.exists():
        ZUGANG.unlink()
    elif _profil_da() and ant_befehl():
        subprocess.run([ant_befehl(), "auth", "logout"], capture_output=True, timeout=30)
    LOGIN.abbrechen()
    return status()


class Anmeldung:
    """ant auth login --no-browser  im Hintergrund: Link anzeigen, Code entgegennehmen."""

    def __init__(self):
        self.proc, self.ausgabe, self.link, self.fehler, self.fertig = None, "", None, None, False
        self.sperre = threading.Lock()

    def zustand(self):
        if not self.proc and not self.fertig and not self.fehler:
            return None
        return {"link": self.link, "fertig": self.fertig, "fehler": self.fehler,
                "laeuft": bool(self.proc and self.proc.poll() is None)}

    def _lesen(self):
        for zeile in iter(self.proc.stdout.readline, ""):
            with self.sperre:
                self.ausgabe += zeile
                if not self.link:
                    m = re.search(r"https://\S+", zeile)
                    if m:
                        self.link = m.group(0)
        code = self.proc.wait()
        with self.sperre:
            if code == 0:
                self.fertig = True
            elif not self.fehler:
                zeilen = [z for z in self.ausgabe.strip().splitlines() if z.strip()]
                self.fehler = "Die Anmeldung hat nicht geklappt" + (f": {zeilen[-1].split('Code:')[-1].strip()[:200]}" if zeilen else ".")
            self.proc = None

    def starten(self):
        if not ant_befehl():
            raise RuntimeError("Das Anmelde-Werkzeug „ant“ ist auf dieser Box nicht installiert. "
                               "Bitte den API-Schlüssel nehmen.")
        self.abbrechen()
        self.ausgabe, self.link, self.fehler, self.fertig = "", None, None, False
        self.proc = subprocess.Popen([ant_befehl(), "auth", "login", "--no-browser"], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
        threading.Thread(target=self._lesen, daemon=True).start()
        for _ in range(150):                 # bis zu 15 s auf den Link warten
            if self.link or self.proc is None:
                break
            time.sleep(0.1)
        if not self.link:
            self.abbrechen()
            raise RuntimeError(self.fehler or "Das Anmelde-Werkzeug hat keinen Link geliefert.")
        return self.zustand()

    def code_senden(self, code):
        code = (code or "").strip()
        if not self.proc or self.proc.poll() is not None:
            raise RuntimeError("Die Anmeldung ist abgelaufen. Bitte noch einmal auf „Anmelden“ tippen.")
        if not code or len(code) > 500 or any(c in code for c in "\r\n"):
            raise RuntimeError("Bitte den Code von der Anmeldeseite eintippen.")
        self.proc.stdin.write(code + "\n")
        self.proc.stdin.flush()
        for _ in range(300):                 # bis zu 30 s auf das Ergebnis warten
            if self.fertig or self.fehler:
                break
            time.sleep(0.1)
        if self.fehler:
            raise RuntimeError(self.fehler)
        if not self.fertig:
            raise RuntimeError("Claude antwortet nicht. Bitte noch einmal versuchen.")
        if ZUGANG and ZUGANG.exists():
            ZUGANG.unlink()                  # Konto-Anmeldung ersetzt einen alten Schluessel
        return status()

    def abbrechen(self):
        p = self.proc
        if p and p.poll() is None:
            p.kill()
        self.proc, self.link, self.fehler, self.fertig = None, None, None, False


LOGIN = Anmeldung()


def _lage(r, spiele, c_ordner_von):
    """Was die KI zu sehen bekommt – knapp halten (keine riesigen Dateilisten)."""
    progs = [{"pfad": p["pfad"], "ort": p["ort"], "typ": p.get("typ") or "", "groesse": p["groesse"],
              "rolle_geraten": p.get("rolle")} for p in (r.get("programme") or [])]
    progs.sort(key=lambda p: (p["pfad"].count("/"), p["pfad"]))
    installiert = []
    for s in spiele:
        if s.get("engine") == "scummvm" or not s.get("c_ordner") or s.get("status") == "installieren":
            continue
        installiert.append({"id": s["id"], "name": s["name"], "ordner_auf_c": c_ordner_von(s)[:12]})
    waehl = lambda p: {"pfad": p["pfad"], "ort": p["ort"]} if p else None
    return {
        "vorgeschlagener_name": r.get("name"),
        "art": r.get("art"),
        "cds": [Path(c).name for c in r.get("cds") or []],
        "cd_bezeichnung": r.get("cd_label") or "",
        "disketten": [Path(c).name for c in r.get("disketten") or []],
        "programme": progs[:250],
        "programme_gekuerzt": len(progs) > 250,
        "regeln_waehlen": {"modus": r.get("empfehlung"), "installer": waehl(r.get("installer")),
                           "start": waehl(r.get("start"))},
        "regeln_hinweise": r.get("hinweise") or [],
        "erweiterung_erkannt": (r.get("addon_von") or {}).get("id"),
        "installierte_spiele": installiert[:80],
    }


BILD_KANTE = 1280            # laengste Seite; mehr hilft der KI nicht, kostet nur (Claude: max. 5 MB je Bild)
BILD_GRENZE = 3_500_000      # Bytes nach dem Verkleinern; darueber als JPEG


def bilder_vorbereiten(bilder):
    """Bildschirmfotos fuer die KI: verkleinern (ein Vollbild-Fenster als PNG kann > 5 MB werden – dann
    lehnt Claude die ganze Frage mit 400 ab), kaputte/leere Bilder weglassen. -> [(mime, bytes)]"""
    import io
    try:
        from PIL import Image
    except ImportError:
        return [(m, d) for m, d in (bilder or []) if d and len(d) <= BILD_GRENZE]
    fertig = []
    for _mime, daten in bilder or []:
        if not daten:
            continue
        try:
            with Image.open(io.BytesIO(daten)) as b:
                b = b.convert("RGB")
                if max(b.size) > BILD_KANTE:
                    b.thumbnail((BILD_KANTE, BILD_KANTE), Image.LANCZOS)
                aus = io.BytesIO()
                b.save(aus, "PNG", optimize=True)
                if aus.tell() > BILD_GRENZE:
                    aus = io.BytesIO()
                    b.save(aus, "JPEG", quality=85)
                    fertig.append(("image/jpeg", aus.getvalue()))
                else:
                    fertig.append(("image/png", aus.getvalue()))
        except Exception:
            continue                       # z. B. halb geschriebenes Bild beim Videomodus-Wechsel
    return fertig


def fehler_grund(e):
    """Kurzer Grund aus einer Fehlermeldung der API (fuer Anzeige und Protokoll)."""
    try:
        f = (getattr(e, "body", None) or {}).get("error") or {}
        text = str(f.get("message") or "")
    except Exception:
        text = ""
    return (text or str(getattr(e, "message", "") or ""))[:200]


def inhalt(text, bilder=None):
    """Nachricht an Claude: erst die Bilder (base64), dann der Text."""
    bilder = bilder_vorbereiten(bilder)
    if not bilder:
        return text
    return [{"type": "image", "source": {"type": "base64", "media_type": mime,
                                         "data": base64.standard_b64encode(daten).decode("ascii")}}
            for mime, daten in bilder] + [{"type": "text", "text": text}]


def anfrage(system, text, schema, max_tokens=4000, bilder=None, effort="medium", netz=False):
    """Eine Frage an Claude mit festem Antwortformat (JSON-Schema) -> dict.
    bilder: [(mime, bytes)], z. B. der DOSBox-Bildschirm.
    netz: Claude darf im Internet suchen (Websuche von Anthropic, laeuft auf deren Servern)."""
    st = status()
    if not st["da"]:
        raise RuntimeError(st["grund"])
    nachrichten = [{"role": "user", "content": inhalt(text, bilder)}]
    extra = {}
    if netz:
        extra["tools"] = [{"type": "web_search_20260209", "name": "web_search", "max_uses": 5}]
        max_tokens = max(max_tokens, 8000)
    try:
        for _runde in range(4):
            antwort = _client().beta.messages.create(
                model=MODELL,
                max_tokens=max_tokens,
                system=system,
                messages=nachrichten,
                output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                **extra,
            )
            if antwort.stop_reason != "pause_turn":
                break
            # lange Websuche: Claude hat pausiert -> die Antwort so zurueckgeben, dann macht es weiter
            nachrichten = nachrichten[:1] + [{"role": "assistant", "content": antwort.content}]
    except anthropic.AuthenticationError:
        raise RuntimeError("Der Zugang zu Claude wurde abgelehnt (Schlüssel/Anmeldung prüfen).")
    except anthropic.RateLimitError:
        raise RuntimeError("Claude ist gerade ausgelastet. Bitte gleich noch einmal versuchen.")
    except anthropic.APIStatusError as e:
        grund = fehler_grund(e)
        print(f"Claude-Fehler {e.status_code}: {grund}", flush=True)
        raise RuntimeError(f"Claude hat mit einem Fehler geantwortet ({e.status_code})" + (f": {grund}" if grund else "."))
    except anthropic.APIConnectionError:
        raise RuntimeError("Keine Verbindung zu Claude – ist die Dave Box im Internet?")
    if antwort.stop_reason == "refusal":
        raise RuntimeError("Claude möchte dazu nichts sagen.")
    if antwort.stop_reason == "max_tokens":
        raise RuntimeError("Die Antwort war zu lang. Bitte noch einmal versuchen.")
    # mit Websuche kommen erst Such-Bloecke, danach das JSON (evtl. in mehreren Text-Stuecken)
    hinten = []
    for b in reversed(antwort.content):
        if b.type != "text":
            break
        hinten.insert(0, b.text)
    roh = "".join(hinten) or next((b.text for b in antwort.content if b.type == "text"), "")
    try:
        return json.loads(roh)
    except ValueError:
        raise RuntimeError("Die Antwort der KI war nicht lesbar.")


def installier_text(r, spiele, c_ordner_von, frage=""):
    lage = _lage(r, spiele, c_ordner_von)
    lage["arten"] = GENRES
    text = "Das hat die Dave Box gefunden:\n" + json.dumps(lage, ensure_ascii=False, indent=1)
    if frage.strip():
        text += "\n\nFrage des Nutzers: " + frage.strip()[:500]
    return text


def fragen(r, spiele, c_ordner_von, frage=""):
    """Installations-Vorschlag von Claude, geprueft (nur Programme/Spiele, die es wirklich gibt)."""
    return pruefen(anfrage(SYSTEM, installier_text(r, spiele, c_ordner_von, frage), SCHEMA), r, spiele)


def pruefen(v, r, spiele):
    """Nur Vorschlaege uebernehmen, die zu echten Dateien/Spielen passen."""
    progs = r.get("programme") or []

    def finde(pfad, ort):
        if not pfad:
            return None
        pfad = pfad.replace("\\", "/").strip("/")
        treffer = [p for p in progs if p["pfad"].lower() == pfad.lower() and (not ort or p["ort"] == ort)]
        return treffer[0] if treffer else None

    erg = {
        "erklaerung": (v.get("erklaerung") or "").strip(),
        "modus": v.get("modus") if v.get("modus") in ("installieren", "spielen") else None,
        "installer": finde(v.get("installer_pfad"), v.get("installer_ort")),
        "start": finde(v.get("start_pfad"), v.get("start_ort")),
        "windows_spiel": bool(v.get("windows_spiel")),
        "schritte": [str(s).strip() for s in (v.get("schritte") or []) if str(s).strip()][:6],
        "erweiterung_von": None,
        "modell": MODELL,
    }
    ev = v.get("erweiterung_von")
    if ev:
        s = next((x for x in spiele if x["id"] == ev and x.get("c_ordner")), None)
        if s:
            erg["erweiterung_von"] = {"id": s["id"], "name": s["name"], "c": s.get("c_von") or s["c_ordner"]}
    titel = re.sub(r"\s+", " ", str(v.get("titel") or "")).strip()
    erg["titel"] = titel[:40] or None
    erg["art"] = v.get("art") if v.get("art") in GENRES else None
    jahr = v.get("jahr")
    erg["jahr"] = jahr if isinstance(jahr, int) and 1975 <= jahr <= 2010 else None
    if erg["installer"] and erg["installer"].get("typ") == "windows":
        erg["installer"] = None          # Windows-Installer laufen nicht – lieber nichts vorschlagen
    return erg


# ------------------------------------------------------------ Suchen (eigene Spiele, Archiv)

GRUNDSATZ = """Du hilfst in der „Dave Box“, einer Spielkonsole fuer alte DOS-Spiele (Raspberry Pi mit DOSBox).
Leser sind Laien – kurz, freundlich, auf Deutsch. Du bist nur Helfer fuer diese Dave Box: Beziehe dich
ausschliesslich auf das, was du hier bekommst, und auf alte PC-Spiele. Fragen, die damit nichts zu tun
haben, beantworte nicht, sondern sag freundlich, dass du hier nur bei den Spielen hilfst.

""" + BOX_WISSEN

SYSTEM_SUCHE = GRUNDSATZ + """

Aufgabe: Der Nutzer sucht ein Spiel in SEINER Dave Box, weiss aber den Namen nicht genau (er beschreibt
es, schreibt ihn falsch oder nennt einen anderen Namen, z. B. den englischen/deutschen Titel).
Du bekommst die Liste seiner Spiele. Gib in „ids“ die passenden Spiele aus GENAU dieser Liste zurueck
(hoechstens 8, das wahrscheinlichste zuerst; keine, wenn nichts passt). „erklaerung“: ein kurzer Satz."""

SCHEMA_SUCHE = {
    "type": "object",
    "properties": {"erklaerung": {"type": "string"}, "ids": {"type": "array", "items": {"type": "string"}}},
    "required": ["erklaerung", "ids"],
    "additionalProperties": False,
}

SYSTEM_ARCHIV = GRUNDSATZ + """

Aufgabe: Der Nutzer sucht im Internet-Archiv der Dave Box (archive.org und Freeware-Listen) nach einem
alten Spiel, kennt aber den Namen nicht genau oder beschreibt es nur. Nenne in „titel“ die Spiele, die er
wahrscheinlich meint (hoechstens 5, mit ihrem bekannten Originalnamen, das wahrscheinlichste zuerst) und in
„suchbegriffe“ hoechstens 3 kurze Suchwoerter, die im Archiv gut funktionieren (Originalname, englischer
Titel, Reihenname). „erklaerung“: ein bis zwei kurze Saetze, ohne Download-Tipps. Erfinde keine Spiele –
wenn du unsicher bist, sag das. Ob ein Download erlaubt ist, steht im Fenster; darauf musst du nicht eingehen."""

SCHEMA_ARCHIV = {
    "type": "object",
    "properties": {"erklaerung": {"type": "string"},
                   "titel": {"type": "array", "items": {"type": "string"}},
                   "suchbegriffe": {"type": "array", "items": {"type": "string"}}},
    "required": ["erklaerung", "titel", "suchbegriffe"],
    "additionalProperties": False,
}


def such_text(text, spiele):
    liste = [{"id": s["id"], "name": s["name"], "art": s.get("genre"), "jahr": s.get("jahr")}
             for s in spiele if s.get("id")]
    return ("Gesucht: " + text.strip()[:300] + "\n\nSpiele in der Dave Box:\n"
            + json.dumps(liste[:600], ensure_ascii=False))


def such_pruefen(v, spiele):
    da = {s["id"] for s in spiele}
    ids = []
    for i in v.get("ids") or []:
        if i in da and i not in ids:
            ids.append(i)
    return {"erklaerung": str(v.get("erklaerung") or "").strip()[:400], "ids": ids[:8]}


def archiv_text(text):
    return "Beschreibung des Nutzers: " + text.strip()[:400]


def archiv_pruefen(v):
    saeubern = lambda l, n: [re.sub(r"\s+", " ", str(x)).strip()[:60] for x in (l or []) if str(x).strip()][:n]
    return {"erklaerung": str(v.get("erklaerung") or "").strip()[:400],
            "titel": saeubern(v.get("titel"), 5), "suchbegriffe": saeubern(v.get("suchbegriffe"), 3)}
