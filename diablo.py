"""Diablo und Hellfire mit DevilutionX (dritte Engine neben DOSBox und ScummVM).

Diablo (1996) ist ein Windows-95-Spiel – DOSBox und Windows 3.11 schaffen es nicht.
DevilutionX ist ein freier Nachbau des Spielprogramms (github.com/diasurgical/devilutionX,
Sustainable Use License: nicht-kommerziell erlaubt). Es braucht nur die Spieldaten der
Original-CD: DIABDAT.MPQ (Diablo) bzw. zusaetzlich hellfire.mpq + hf*.mpq (Hellfire).
Die Shareware-Fassung (spawn.mpq) geht auch. Deutsch: DevilutionX hat eine deutsche
Uebersetzung eingebaut (--lang de); ein Sprachpaket "de.mpq" (z. B. deutsche Sprachausgabe
aus einem German Patch) und weitere .mpq-Dateien kommen einfach mit in den Datenordner.

Pi: Paket aus werkzeuge/pi/nachruesten/schritte/0002-devilutionx.sh (/usr/bin/devilutionx).
Windows: wird beim ersten Diablo von GitHub geladen (Pruefsumme fest), nach DATEN/programme.
"""
import hashlib
import io
import os
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

import assistent

VERSION = "1.5.5"
WIN_URL = f"https://github.com/diasurgical/devilutionX/releases/download/{VERSION}/devilutionx-windows-x86_64.zip"
WIN_SHA256 = "a20cfb62cd611f76aac78f9bf09a28f57794fbfe63ae6da9245deca446680b2b"

DIABLO = "diabdat.mpq"
SPAWN = "spawn.mpq"
HELLFIRE = ("hellfire.mpq", "hfmonk.mpq", "hfmusic.mpq", "hfvoice.mpq")      # Pflicht fuer Hellfire
HELLFIRE_EXTRA = ("hfbard.mpq", "hfbarb.mpq", "hfopt1.mpq", "hfopt2.mpq")    # gibt es nicht ueberall
EIGENE = ("devilutionx.mpq", "fonts.mpq")    # gehoeren zum Programm, nicht zu den Spieldaten


def programm(daten, suchen):
    """Pfad zu DevilutionX oder None. suchen(name) = programm_suchen des Servers."""
    if os.environ.get("DAVEBOX_MIYOO") == "1":   # Miyoo: offizielle Miyoo-Mini-Fassung über ein Startskript
        skript = Path(__file__).resolve().parent.parent / "devilutionx" / "diablo_start.sh"
        return str(skript) if skript.exists() else None
    if sys.platform == "win32":
        for exe in (Path(__file__).resolve().parent / "devilutionx" / "devilutionx.exe",   # mitgeliefert
                    Path(daten) / "programme" / "devilutionx" / "devilutionx.exe"):       # nachgeladen
            if exe.exists():
                return str(exe)
        return None
    return suchen("devilutionx")


def herunterladen(daten, a=None):
    """Windows: DevilutionX von GitHub holen (nur das offizielle Paket, Pruefsumme fest)."""
    ziel = Path(daten) / "programme" / "devilutionx"
    schon = programm(daten, lambda n: None) if sys.platform == "win32" else None
    if schon:
        return schon
    if sys.platform != "win32":
        raise RuntimeError("DevilutionX fehlt in dieser Dave Box. Ein Update der Box richtet es ein "
                           "(Einstellungen → Updates).")
    if a:
        a.text = f"Lade DevilutionX {VERSION} (spielt Diablo) …"
    req = urllib.request.Request(WIN_URL, headers={"User-Agent": "DaveBox/0.1 (DOS-Spielkiste)"})
    with urllib.request.urlopen(req, timeout=120) as r:
        roh = r.read()
    if hashlib.sha256(roh).hexdigest() != WIN_SHA256:
        raise RuntimeError("DevilutionX kam beschädigt an (Prüfsumme falsch). Bitte später noch einmal versuchen.")
    neu = ziel.with_name("devilutionx.neu")
    shutil.rmtree(neu, ignore_errors=True)
    with zipfile.ZipFile(io.BytesIO(roh)) as z:
        for info in z.infolist():
            teile = [t for t in info.filename.split("/")[1:] if t not in ("", ".", "..")]
            if not teile or info.is_dir():
                continue
            ort = neu.joinpath(*teile)
            ort.parent.mkdir(parents=True, exist_ok=True)
            ort.write_bytes(z.read(info))
    shutil.rmtree(ziel, ignore_errors=True)
    neu.rename(ziel)
    return str(ziel / "devilutionx.exe")


# ---------------------------------------------------------------- Spieldaten finden

def _mpqs_im_ordner(ordner):
    """{name klein: Path} aller .mpq im Ordner (auch Unterordner)."""
    gefunden = {}
    for p in sorted(Path(ordner).rglob("*")):
        if p.is_file() and p.suffix.lower() == ".mpq":
            gefunden.setdefault(p.name.lower(), p)
    return gefunden


def _mpqs_auf_cd(cd):
    """{name klein: eintrag aus iso_dateien} aller .mpq auf einer CD."""
    gefunden = {}
    for e in assistent.iso_dateien(cd, max_tiefe=4, max_anzahl=20000):
        if not e["ordner"] and e["pfad"].lower().endswith(".mpq"):
            gefunden.setdefault(Path(e["pfad"]).name.lower(), e)
    return gefunden


def erkennen(mpqs):
    """Was laesst sich mit diesen MPQ-Namen spielen? -> {"diablo","hellfire","spawn"} (bool)"""
    n = set(mpqs)
    return {"diablo": DIABLO in n, "spawn": SPAWN in n and DIABLO not in n,
            "hellfire": all(h in n for h in HELLFIRE)}


def pruefen(r):
    """Ergaenzt das Pruefergebnis des Assistenten, wenn Diablo-Spieldaten dabei sind.
    Quelle: Ordner/Archiv (r["dateien_ordner"]) und alle CDs."""
    quellen = []       # (name, ("datei", Path) | ("cd", cd, eintrag))
    if r.get("dateien_ordner"):
        for name, p in _mpqs_im_ordner(r["dateien_ordner"]).items():
            quellen.append((name, ("datei", str(p))))
    for cd in r.get("cds") or []:
        try:
            for name, e in _mpqs_auf_cd(cd).items():
                quellen.append((name, ("cd", str(cd), e["pfad"], e["lba"], e["groesse"])))
        except Exception:
            pass
    mpqs = {}
    for name, q in quellen:
        if name not in EIGENE:
            mpqs.setdefault(name, q)
    was = erkennen(mpqs)
    if not (was["diablo"] or was["spawn"] or was["hellfire"]):
        return
    r["diablo"] = {"mpqs": mpqs, **was}
    r["empfehlung"] = "devilutionx"
    teile = (["Diablo"] if was["diablo"] else ["Diablo (Shareware)"] if was["spawn"] else []) \
        + (["Hellfire"] if was["hellfire"] else [])
    r["name"] = "Diablo: Hellfire" if teile == ["Hellfire"] else "Diablo (Shareware)" if was["spawn"] else "Diablo"
    r["hinweise"] = [h for h in r["hinweise"] if "Windows" not in h and "installiert werden" not in h
                     and "Startprogramm" not in h]
    r["hinweise"].insert(0, f"Erkannt: {' + '.join(teile)}. Läuft mit DevilutionX – ohne Windows und ohne "
                            "Installation, auf Deutsch.")
    if was["hellfire"] and was["diablo"]:
        r["hinweise"].insert(1, "Diablo und Hellfire kommen als zwei Kacheln ins Menü (gleiche Spieldaten).")
    elif was["hellfire"]:
        r["hinweise"].insert(1, "Hellfire braucht die Spieldaten von Diablo. Ist Diablo schon in der Dave Box, "
                                "nimmt Hellfire sie von dort.")
    andere = sorted(n for n in mpqs if n not in (DIABLO, SPAWN) + HELLFIRE + HELLFIRE_EXTRA)
    if andere:
        r["hinweise"].append("Zusätzlich übernommen: " + ", ".join(andere) + " (z. B. Sprachpaket oder Patch).")


def kopieren(r, ziel, a=None):
    """Die gefundenen MPQ-Dateien nach ziel kopieren (von der Festplatte oder aus dem CD-Abbild)."""
    ziel = Path(ziel)
    ziel.mkdir(parents=True, exist_ok=True)
    mpqs = r["diablo"]["mpqs"]
    gesamt = sum((Path(q[1]).stat().st_size if q[0] == "datei" else q[4]) for q in mpqs.values()) or 1
    fertig = 0
    for name, q in sorted(mpqs.items()):
        # DIABDAT.MPQ gross wie auf der CD; DevilutionX sucht beide Schreibweisen
        ort = ziel / (name.upper() if name == DIABLO else name)
        if a:
            a.text = f"Kopiere {ort.name} …"
        if q[0] == "datei":
            with open(q[1], "rb") as quelle, open(ort, "wb") as w:
                while block := quelle.read(1 << 20):
                    w.write(block)
                    fertig += len(block)
                    if a:
                        a.prozent = min(95, 100 * fertig // gesamt)
        else:
            _cd_datei(q[1], q[3], q[4], ort)
            fertig += q[4]
            if a:
                a.prozent = min(95, 100 * fertig // gesamt)
    return ziel


def _cd_datei(cd, lba, groesse, ort):
    datei, sektor, versatz = assistent._daten_quelle(Path(cd))
    rest = groesse
    with open(datei, "rb") as f, open(ort, "wb") as w:
        if sektor == 2048:
            f.seek(lba * 2048 + versatz)
            while rest > 0:
                block = f.read(min(rest, 1 << 20))
                if not block:
                    break
                w.write(block)
                rest -= len(block)
        else:
            while rest > 0:
                f.seek(lba * sektor + versatz)
                block = f.read(min(rest, 2048))
                if not block:
                    break
                w.write(block)
                rest -= len(block)
                lba += 1
    if rest > 0:
        raise RuntimeError(f"{ort.name} ist im CD-Abbild unvollständig (Download abgebrochen?).")


def befehl(prog, daten_ordner, spielstand, konfig, art, sprache="de"):
    """Startbefehl. art: "diablo", "hellfire" oder "spawn"."""
    return [prog, "--data-dir", str(daten_ordner), "--save-dir", str(spielstand),
            "--config-dir", str(konfig), "--lang", sprache or "de", f"--{art}"]


def konfig_anlegen(ordner, vollbild=True):
    """diablo.ini mit Grundeinstellungen der Dave Box (einmal; danach gilt, was im Spiel eingestellt wird)."""
    ordner = Path(ordner)
    ordner.mkdir(parents=True, exist_ok=True)
    ini = ordner / "diablo.ini"
    if not ini.exists():
        ini.write_text("[Graphics]\n"
                       f"Fullscreen={1 if vollbild else 0}\n"
                       "Fit to Screen=1\n"
                       "[Game]\n"
                       "Run in Town=1\n"
                       "Auto Gold Pickup=1\n", encoding="utf-8")
    return ordner
