"""Dave Box – Spiel-Erkennung.

Nimmt eine Quelle (Ordner, ZIP/7z, CD-Abbild, Disketten-Abbild) und findet heraus:
  - welches Programm das Spiel startet,
  - ob es ein Setup (Soundkarte) gibt,
  - ob erst ein Installationsprogramm laufen muss,
  - welche CD- oder Disketten-Abbilder dazugehoeren.
Alles ohne DOSBox, nur durch Lesen der Dateien.
"""
import os
import re
import shutil
import struct
import subprocess
import sys
import zipfile
from pathlib import Path

PROGRAMM_ENDUNGEN = (".exe", ".com", ".bat")
CD_ENDUNGEN = (".iso", ".cue", ".bin", ".img", ".mdf", ".nrg", ".ccd", ".toc")
ARCHIV_ENDUNGEN = (".zip", ".7z", ".rar", ".arj", ".lzh", ".lha", ".gz", ".tgz", ".tar")
DISKETTEN_GROESSEN = {163840, 184320, 327680, 368640, 737280, 1228800, 1474560, 1720320, 2949120}

# Namen, die fast nie das Spiel selbst starten
KEIN_SPIEL = {
    "INSTALL", "INSTALAR", "INSTALLR", "INST", "SETUP", "SETSOUND", "SOUND", "SNDSETUP", "SETSND",
    "CONFIG", "CONFIGUR", "SETMAIN", "UNINSTAL", "UNINST", "DEINST", "DEINSTAL", "README", "READ",
    "LIESMICH", "PKUNZIP", "PKZIP", "UNZIP", "LHA", "ARJ", "CATALOG", "ORDER", "HELP", "HILFE",
    "DOS4GW", "DOS32A", "CWSDPMI", "PMODEW", "IPXSETUP", "SERSETUP", "MODEM", "INFO", "VESA",
    "UNIVBE", "UVCONFIG", "MOUSE", "CTMOUSE", "LOADFIX", "DEBUG", "FIXDISK", "CHKDSK", "MSCDEX",
    "SBCONFIG", "DIAGNOSE", "TEST", "MAKEBOOT", "BOOTDISK", "MEMCHECK", "UPDATE", "PATCH",
    "INTRO", "DEMO", "CREDITS", "DEICE", "EXTRACT", "DECOMP", "XCOPY", "RUNME", "VIEWER",
    "UNSTALL", "COMMIT", "AUTORUN", "ISDEL", "_ISDEL", "_INS5576", "SETUP32", "DXSETUP", "UNWISE", "QT16", "QT32",
}
SETUP_NAMEN = ["SETSOUND", "SETUP", "SNDSETUP", "SETSND", "SOUND", "CONFIG", "CONFIGUR", "SETMAIN", "SBCONFIG"]
INSTALL_NAMEN = ["INSTALL", "INSTALAR", "INSTALLR", "INST", "GOINST"]
START_BAT_NAMEN = {"START", "PLAY", "RUN", "GO", "SPIEL", "SPIELEN", "GAME", "LOS"}
# Hinweise auf gepackte Installationsdaten
GEPACKT = re.compile(r"(\.(lzh|arj|cab|z|pak|\d{3})$|_$|^disk\d|^install\.dat$)", re.I)


# ---------------------------------------------------------------- Abbilder lesen

def ist_diskette(pfad):
    p = Path(pfad)
    return p.suffix.lower() in (".img", ".ima", ".vfd", ".flp", ".dsk") and p.stat().st_size in DISKETTEN_GROESSEN


def fat12_dateien(pfad):
    """Liest das Stammverzeichnis eines FAT12-Disketten-Abbilds."""
    with open(pfad, "rb") as f:
        boot = f.read(512)
        bps = struct.unpack_from("<H", boot, 11)[0] or 512
        reserviert = struct.unpack_from("<H", boot, 14)[0] or 1
        fats = boot[16] or 2
        eintraege = struct.unpack_from("<H", boot, 17)[0] or 224
        spf = struct.unpack_from("<H", boot, 22)[0] or 9
        spc = boot[13] or 1
        if bps not in (512, 1024) or eintraege > 1024:
            return []
        f.seek((reserviert + fats * spf) * bps)
        roh = f.read(eintraege * 32)
        daten_start = (reserviert + fats * spf) * bps + eintraege * 32
    dateien = []
    for i in range(0, len(roh), 32):
        e = roh[i:i + 32]
        if not e or e[0] == 0:
            break
        if e[0] == 0xE5 or e[11] & 0x08 or e[11] == 0x0F:
            continue
        name = e[0:8].decode("cp437").strip()
        endung = e[8:11].decode("cp437").strip()
        voll = name + ("." + endung if endung else "")
        if voll in (".", ".."):
            continue
        dateien.append({"pfad": voll, "groesse": struct.unpack_from("<I", e, 28)[0], "ordner": bool(e[11] & 0x10),
                        "versatz": daten_start + (struct.unpack_from("<H", e, 26)[0] - 2) * spc * bps})
    return dateien


def fat12_auspacken(pfad, ziel):
    """Kopiert alle Dateien eines FAT12-Disketten-Abbilds (auch Unterordner) nach ziel.

    Folgt der FAT-Kette, funktioniert also auch mit zerstueckelten Dateien und
    DMF-Disketten (1,68 MB, wie bei Windows 3.11). Gibt die Anzahl Dateien zurueck.
    """
    roh = Path(pfad).read_bytes()
    bps = struct.unpack_from("<H", roh, 11)[0] or 512
    spc = roh[13] or 1
    reserviert = struct.unpack_from("<H", roh, 14)[0] or 1
    fats = roh[16] or 2
    eintraege = struct.unpack_from("<H", roh, 17)[0] or 224
    spf = struct.unpack_from("<H", roh, 22)[0] or 9
    fat = roh[reserviert * bps:(reserviert + spf) * bps]
    wurzel_start = (reserviert + fats * spf) * bps
    daten_start = wurzel_start + eintraege * 32
    cluster_groesse = spc * bps

    def naechster(c):
        i = c * 3 // 2
        w = fat[i] | (fat[i + 1] << 8)
        return (w >> 4) if c & 1 else (w & 0xFFF)

    def kette(start):
        teile, c, schutz = [], start, 0
        while 2 <= c < 0xFF0 and schutz < 4096:
            o = daten_start + (c - 2) * cluster_groesse
            teile.append(roh[o:o + cluster_groesse])
            c = naechster(c)
            schutz += 1
        return b"".join(teile)

    anzahl = 0

    def verzeichnis(daten, ordner):
        nonlocal anzahl
        ordner.mkdir(parents=True, exist_ok=True)
        for i in range(0, len(daten), 32):
            e = daten[i:i + 32]
            if len(e) < 32 or e[0] == 0:
                break
            if e[0] == 0xE5 or e[11] & 0x08 or e[11] == 0x0F:
                continue
            name = e[0:8].decode("cp437").strip()
            endung = e[8:11].decode("cp437").strip()
            voll = name + ("." + endung if endung else "")
            if voll in (".", "..") or not re.fullmatch(r"[\w$~!#%&\-{}()@'`^.]+", voll):
                continue
            start = struct.unpack_from("<H", e, 26)[0]
            if e[11] & 0x10:
                verzeichnis(kette(start), ordner / voll)
            else:
                (ordner / voll).write_bytes(kette(start)[:struct.unpack_from("<I", e, 28)[0]])
                anzahl += 1

    verzeichnis(roh[wurzel_start:daten_start], Path(ziel))
    return anzahl


def _cue_daten(cue):
    """Gibt (Datei, Sektorgroesse, Datenversatz) der ersten Datenspur einer CUE zurueck."""
    datei = None
    for zeile in Path(cue).read_text(errors="replace").splitlines():
        z = zeile.strip()
        m = re.match(r'FILE\s+"?(.+?)"?\s+\w+$', z, re.I)
        if m:
            datei = Path(cue).parent / m.group(1)
            if not datei.exists():  # Gross/Klein egal
                treffer = [p for p in Path(cue).parent.iterdir() if p.name.lower() == m.group(1).lower()]
                datei = treffer[0] if treffer else datei
        m = re.match(r"TRACK\s+\d+\s+(\S+)", z, re.I)
        if m and datei:
            art = m.group(1).upper()
            if art == "AUDIO":
                continue
            if art.endswith("/2048"):
                return datei, 2048, 0
            if art.endswith("/2336"):        # MODE2/2336, CDI/2336: 8 Byte Unterkopf, dann die Daten
                return datei, 2336, 8
            return datei, 2352, 24 if art.startswith("MODE2") else 16
    return None, 0, 0


def cue_dateien(cue):
    """Alle Dateien, auf die eine CUE verweist (die muessen mitkopiert werden)."""
    namen = []
    for zeile in Path(cue).read_text(errors="replace").splitlines():
        m = re.match(r'\s*FILE\s+"?(.+?)"?\s+\w+\s*$', zeile, re.I)
        if m:
            namen.append(m.group(1))
    return namen


def _rohformat(pfad):
    """Erkennt Sektorgroesse eines Roh-CD-Abbilds (.bin/.img/.mdf)."""
    with open(pfad, "rb") as f:
        kopf = f.read(16)
        sync = b"\x00" + b"\xff" * 10 + b"\x00"
        if kopf[:12] == sync:
            f.seek(2352)
            zweiter = f.read(12)
            groesse = 2352 if zweiter == sync else 2448
            return groesse, 24 if kopf[15] == 2 else 16
        # ohne Sync-Kopf: 2048 (normales ISO) oder 2336 (MODE2 ohne Sync, oft faelschlich .iso genannt)
        for groesse, versatz in ((2048, 0), (2336, 8)):
            f.seek(16 * groesse + versatz)
            if f.read(6)[1:6] == b"CD001":
                return groesse, versatz
    return 2048, 0


# Nero (.nrg): Spurart -> Sektorgroesse (fuer TAO-Eintraege ohne eigene Groessenangabe)
_NRG_SEKTOR = {0x00: 2048, 0x02: 2048, 0x03: 2336, 0x05: 2352, 0x06: 2352, 0x07: 2352,
               0x0F: 2448, 0x10: 2448, 0x11: 2448}
_SYNC = b"\x00" + b"\xff" * 10 + b"\x00"


def nrg_spuren(pfad):
    """Spuren eines Nero-Abbilds (.nrg). Nero schreibt die Spuren hintereinander und haengt am Ende ein
    Inhaltsverzeichnis an (Bloecke DAOI/DAOX bzw. ETNF/ETN2, Zeiger darauf in den letzten 8/12 Byte).
    -> [{"nr", "art": "daten"|"audio", "sektor", "versatz" (Datenanfang im Sektor), "vor" (Index 0),
         "start" (Index 1), "ende"}] mit Byte-Positionen in der Datei."""
    spuren = []
    with open(pfad, "rb") as f:
        f.seek(0, 2)
        groesse = f.tell()
        if groesse < 64 * 1024:
            return []
        f.seek(groesse - 12)
        fuss = f.read(12)
        if fuss[:4] == b"NER5":
            anfang = struct.unpack(">Q", fuss[4:])[0]
        elif fuss[4:8] == b"NERO":
            anfang = struct.unpack(">I", fuss[8:])[0]
        else:
            anfang = 0
        if 0 < anfang < groesse:
            f.seek(anfang)
            bloecke = f.read(min(groesse - anfang, 1 << 20))
            i = 0
            while i + 8 <= len(bloecke):
                kenn = bloecke[i:i + 4]
                laenge = struct.unpack_from(">I", bloecke, i + 4)[0]
                d = bloecke[i + 8:i + 8 + laenge]
                i += 8 + laenge
                if kenn in (b"DAOI", b"DAOX"):          # Disc-at-once: 22 Byte Kopf, dann je Spur ein Eintrag
                    w = 8 if kenn == b"DAOX" else 4
                    fmt, gross = (">Q" if w == 8 else ">I"), 18 + 3 * w
                    for k in range((len(d) - 22) // gross):
                        e = d[22 + k * gross:22 + (k + 1) * gross]
                        modus = e[14]
                        vor, start, ende = (struct.unpack_from(fmt, e, 18 + j * w)[0] for j in range(3))
                        spuren.append({"modus": modus, "sektor": struct.unpack_from(">H", e, 12)[0]
                                       or _NRG_SEKTOR.get(modus, 2048), "vor": vor, "start": start, "ende": ende})
                elif kenn in (b"ETNF", b"ETN2"):        # Track-at-once: Position, Laenge, Spurart je Spur
                    w = 8 if kenn == b"ETN2" else 4
                    fmt, gross = (">Q" if w == 8 else ">I"), (32 if w == 8 else 20)
                    for k in range(len(d) // gross):
                        e = d[k * gross:(k + 1) * gross]
                        start, laenge_s = struct.unpack_from(fmt, e, 0)[0], struct.unpack_from(fmt, e, w)[0]
                        modus = e[2 * w + 3]
                        spuren.append({"modus": modus, "sektor": _NRG_SEKTOR.get(modus, 2048),
                                       "vor": start, "start": start, "ende": start + laenge_s})
                elif kenn == b"END!":
                    break
        spuren = [s for s in spuren if s["vor"] <= s["start"] < s["ende"] <= groesse
                  and s["sektor"] in (2048, 2336, 2352, 2448)]
        for nr, s in enumerate(spuren, 1):
            s["nr"] = nr
            f.seek(s["start"])
            kopf = f.read(16)
            if s["sektor"] in (2352, 2448):
                if kopf[:12] == _SYNC and s["modus"] not in (0x07, 0x10):
                    s["art"], s["versatz"] = "daten", (24 if kopf[15] == 2 else 16)
                else:
                    s["art"], s["versatz"] = "audio", 0
            else:
                s["art"], s["versatz"] = "daten", (8 if s["sektor"] == 2336 else 0)
        if not spuren:
            # kein lesbares Inhaltsverzeichnis: die CD dort suchen, wo Nero sie meist ablegt
            for basis in (307200, 0):
                for sektor, versatz in ((2048, 0), (2352, 16), (2352, 24), (2336, 8)):
                    f.seek(basis + 16 * sektor + versatz)
                    if f.read(6)[1:6] == b"CD001":
                        ende = anfang if 0 < anfang < groesse else groesse
                        ende = basis + (ende - basis) // sektor * sektor
                        return [{"nr": 1, "art": "daten", "modus": 0, "sektor": sektor, "versatz": versatz,
                                 "vor": basis, "start": basis, "ende": ende}]
    return spuren


def _daten_quelle(pfad):
    """(Datei, Sektorgroesse, Versatz) der Datenspur eines CD-Abbilds: Sektor n beginnt in der Datei
    bei n * Sektorgroesse + Versatz. Fuer .cue, .nrg und Rohabbilder (.iso/.bin/.img/.mdf)."""
    pfad = Path(pfad)
    s = pfad.suffix.lower()
    if s == ".cue":
        return _cue_daten(pfad)
    if s == ".nrg":
        d = next((x for x in nrg_spuren(pfad) if x["art"] == "daten"), None)
        return (pfad, d["sektor"], d["start"] + d["versatz"]) if d else (None, 0, 0)
    return (pfad, *_rohformat(pfad))


def _teil_kopieren(q, ziel, von, bis, sektor=2048, fortschritt=None, fertig=0, gesamt=1):
    """Bytes von..bis aus der offenen Datei q nach ziel; 2448er-Sektoren verlieren den Subkanal.
    fortschritt(prozent) bekommt den Gesamtstand (fertig/gesamt Bytes). Gibt das neue `fertig` zurueck."""
    q.seek(von)
    rest = bis - von
    with open(ziel, "wb") as z:
        while rest > 0:
            block = q.read(min(rest, sektor * 512))
            if not block:
                break
            rest -= len(block)
            fertig += len(block)
            if sektor == 2448:
                block = b"".join(block[i:i + 2352] for i in range(0, len(block), 2448))
            z.write(block)
            if fortschritt:
                fortschritt(min(99, 100 * fertig // max(gesamt, 1)))
    return fertig


def _msf(sektoren):
    return f"{sektoren // 4500:02d}:{sektoren // 75 % 60:02d}:{sektoren % 75:02d}"


def nrg_umwandeln(abbild, ziel_ordner, fortschritt=None):
    """Nero-Abbild -> was DOSBox einlegen kann: eine reine Daten-CD wird eine .iso, eine CD mit
    Musikspuren eine .cue mit einer Datei je Spur (.iso fuer Daten, .bin fuer Musik).
    Gibt den Namen der einzulegenden Datei zurueck."""
    abbild, ziel_ordner = Path(abbild), Path(ziel_ordner)
    spuren = nrg_spuren(abbild)
    if not any(s["art"] == "daten" for s in spuren):
        raise RuntimeError(f"Das Nero-Abbild „{abbild.name}“ ließ sich nicht lesen.")
    ziel_ordner.mkdir(parents=True, exist_ok=True)
    stamm = abbild.stem
    gesamt = sum(s["ende"] - (s["vor"] if s["nr"] > 1 else s["start"]) for s in spuren)
    fertig = 0
    with open(abbild, "rb") as q:
        if len(spuren) == 1 and spuren[0]["sektor"] == 2048:
            s = spuren[0]
            _teil_kopieren(q, ziel_ordner / (stamm + ".iso"), s["start"], s["ende"], 2048, fortschritt, 0, gesamt)
            return stamm + ".iso"
        cue, vorher = [], None
        for s in spuren:
            endung = ".iso" if s["sektor"] == 2048 else ".bin"
            name = f"{stamm} - Spur {s['nr']:02d}{endung}"
            von = s["vor"] if s["nr"] > 1 else s["start"]   # Spur 1: Nero-Vorlauf (300 KB) weglassen
            fertig = _teil_kopieren(q, ziel_ordner / name, von, s["ende"], s["sektor"], fortschritt, fertig, gesamt)
            if s["art"] == "audio":
                modus = "AUDIO"
            elif s["sektor"] == 2048:
                modus = "MODE1/2048"
            elif s["sektor"] == 2336:
                modus = "MODE2/2336"
            else:
                modus = "MODE2/2352" if s["versatz"] == 24 else "MODE1/2352"
            cue += [f'FILE "{name}" BINARY', f"  TRACK {s['nr']:02d} {modus}"]
            if von < s["start"]:
                cue += ["    INDEX 00 00:00:00", f"    INDEX 01 {_msf((s['start'] - von) // s['sektor'])}"]
            else:
                if vorher == "daten" and s["art"] == "audio":
                    cue.append("    PREGAP 00:02:00")          # Pause zwischen Daten- und Musikteil
                cue.append("    INDEX 01 00:00:00")
            vorher = s["art"]
    (ziel_ordner / (stamm + ".cue")).write_text("\n".join(cue) + "\n", encoding="utf-8")
    if fortschritt:
        fortschritt(100)
    return stamm + ".cue"


def iso_dateien(pfad, max_tiefe=3, max_anzahl=3000):
    """Liest das Dateiverzeichnis einer CD (ISO 9660) aus .iso/.cue/.bin/.img/.mdf."""
    pfad = Path(pfad)
    datei, sektor, versatz = _daten_quelle(pfad)
    if not datei or not Path(datei).exists():
        return []

    ergebnis = []
    with open(datei, "rb") as f:
        def lies(lba, laenge):
            daten = b""
            while len(daten) < laenge:
                f.seek(lba * sektor + versatz)
                stueck = f.read(2048)
                if not stueck:          # Abbild zu kurz (abgebrochener Download)
                    break
                daten += stueck
                lba += 1
            return daten[:laenge]

        pvd = lies(16, 2048)
        if pvd[1:6] != b"CD001":
            return []
        wurzel = pvd[156:190]

        def verzeichnis(lba, groesse, praefix, tiefe):
            daten = lies(lba, groesse)
            i = 0
            while i < len(daten) and len(ergebnis) < max_anzahl:
                laenge = daten[i]
                if laenge == 0:
                    i = (i // 2048 + 1) * 2048
                    continue
                rec = daten[i:i + laenge]
                i += laenge
                nl = rec[32]
                name = rec[33:33 + nl]
                if name in (b"\x00", b"\x01"):
                    continue
                if rec[25] & 0x04:
                    # "zugehoerige Datei" = Mac-Ressourcenzweig auf Hybrid-CDs, nicht die Datei selbst
                    continue
                name = name.decode("latin-1").split(";")[0].rstrip(".")
                ist_ordner = bool(rec[25] & 2)
                voll = praefix + name
                if any(e["pfad"] == voll for e in ergebnis[-4:]):
                    continue
                lba_e = struct.unpack_from("<I", rec, 2)[0]
                eintrag = {"pfad": voll, "groesse": struct.unpack_from("<I", rec, 10)[0], "ordner": ist_ordner, "lba": lba_e}
                if not ist_ordner and voll.lower().endswith(".exe"):
                    try:
                        kopf = lies(lba_e, 4096)
                        weit = struct.unpack_from("<I", kopf, 0x3C)[0] if len(kopf) >= 0x40 else 0
                        if kopf[:2] == b"MZ" and 4096 <= weit < min(eintrag["groesse"], 1 << 20):
                            kopf = lies(lba_e, weit + 4)     # PE-Kopf liegt hinter einem grossen DOS-Stub
                        eintrag["typ"] = exe_typ(kopf)
                    except Exception:
                        pass
                ergebnis.append(eintrag)
                if ist_ordner and tiefe < max_tiefe:
                    verzeichnis(struct.unpack_from("<I", rec, 2)[0], struct.unpack_from("<I", rec, 10)[0],
                                voll + "/", tiefe + 1)

        verzeichnis(struct.unpack_from("<I", wurzel, 2)[0], struct.unpack_from("<I", wurzel, 10)[0], "", 0)
    return ergebnis


def iso_kleine_dateien(pfad, max_groesse=2 << 20, max_tiefe=2, gesamt=24 << 20, endungen=None):
    """Liest kleine Dateien einer CD -> [(pfad, bytes)], z. B. Installationsdaten zum Durchsuchen.
    Hoechstens `gesamt` Bytes insgesamt; nur Dateien mit diesen Endungen (None = alle)."""
    pfad = Path(pfad)
    datei, sektor, versatz = _daten_quelle(pfad)
    if not datei or not Path(datei).exists():
        return []
    liste = [e for e in iso_dateien(pfad, max_tiefe=max_tiefe) if not e["ordner"] and 0 < e["groesse"] <= max_groesse
             and (endungen is None or Path(e["pfad"]).suffix.lower() in endungen)]
    liste.sort(key=lambda e: (e["pfad"].count("/"), e["groesse"]))
    erg, summe = [], 0
    with open(datei, "rb") as f:
        for e in liste:
            if summe + e["groesse"] > gesamt:
                break
            if sektor == 2048:
                f.seek(e["lba"] * 2048 + versatz)
                daten = f.read(e["groesse"])
            else:
                teile, lba = [], e["lba"]
                for _ in range((e["groesse"] + 2047) // 2048):
                    f.seek(lba * sektor + versatz)
                    teile.append(f.read(2048))
                    lba += 1
                daten = b"".join(teile)[:e["groesse"]]
            erg.append((e["pfad"], daten))
            summe += e["groesse"]
    return erg


def iso_auspacken(pfad, ziel, fortschritt=None):
    """Kopiert alle Dateien einer CD (ISO 9660) in einen Ordner – fuer ScummVM,
    das Spiele als Ordner braucht. fortschritt(prozent) wird zwischendurch gerufen."""
    pfad, ziel = Path(pfad), Path(ziel)
    datei, sektor, versatz = _daten_quelle(pfad)
    liste = iso_dateien(pfad, max_tiefe=12, max_anzahl=100000)
    if not liste:
        raise RuntimeError("Die CD ließ sich nicht lesen.")
    gesamt = sum(e["groesse"] for e in liste if not e["ordner"]) or 1
    fertig = 0
    with open(datei, "rb") as f:
        for e in liste:
            teile = [t for t in e["pfad"].split("/") if t not in ("", ".", "..")]
            ort = ziel.joinpath(*teile)
            if e["ordner"]:
                ort.mkdir(parents=True, exist_ok=True)
                continue
            ort.parent.mkdir(parents=True, exist_ok=True)
            rest, lba = e["groesse"], e["lba"]
            with open(ort, "wb") as w:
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
            fertig += e["groesse"]
            if fortschritt:
                fortschritt(100 * fertig // gesamt)
    return len(liste)


def _sparse(datei):
    """Windows/NTFS: Datei als 'sparse' markieren, damit die leere Mitte nicht mit Nullen
    vollgeschrieben wird. Unter Linux (ext4) passiert das von selbst."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        import msvcrt
        zurueck = ctypes.c_ulong(0)
        ctypes.windll.kernel32.DeviceIoControl(ctypes.c_void_p(msvcrt.get_osfhandle(datei.fileno())), 0x900C4,
                                               None, 0, None, 0, ctypes.byref(zurueck), None)
    except Exception:
        pass


def iso_skelett(pfad, ziel, kopf=1 << 20, schwanz=64 << 10):
    """Baut ein 'Skelett' der CD fuer die ScummVM-Erkennung: jede Datei mit echtem Namen und
    echter Groesse, aber nur Anfang und Ende mit Inhalt (die Mitte bleibt leer bzw. sparse).
    ScummVM erkennt Spiele an Dateinamen, Groessen und Pruefsummen von Anfang/Ende – so geht
    das in Sekunden statt eine ganze CD auszupacken. Kleine Dateien kommen komplett."""
    pfad, ziel = Path(pfad), Path(ziel)
    datei, sektor, versatz = _daten_quelle(pfad)
    liste = iso_dateien(pfad, max_tiefe=12, max_anzahl=100000)
    if not liste:
        return 0
    with open(datei, "rb") as f:
        def lies(lba, start, laenge):
            """laenge Bytes ab Byte `start` der Datei, die bei Sektor lba beginnt."""
            if sektor == 2048:
                f.seek(lba * 2048 + versatz + start)
                return f.read(laenge)
            daten, s = b"", lba + start // 2048
            weg = start % 2048
            while len(daten) < laenge + weg:
                f.seek(s * sektor + versatz)
                block = f.read(2048)
                if not block:
                    break
                daten += block
                s += 1
            return daten[weg:weg + laenge]

        for e in liste:
            teile = [t for t in e["pfad"].split("/") if t not in ("", ".", "..")]
            ort = ziel.joinpath(*teile)
            if e["ordner"]:
                ort.mkdir(parents=True, exist_ok=True)
                continue
            ort.parent.mkdir(parents=True, exist_ok=True)
            g = e["groesse"]
            with open(ort, "wb") as w:
                if g <= kopf + schwanz:
                    w.write(lies(e["lba"], 0, g))
                else:
                    _sparse(w)
                    w.write(lies(e["lba"], 0, kopf))
                    w.seek(g - schwanz)
                    w.write(lies(e["lba"], g - schwanz, schwanz))
                w.truncate(g)
    return len(liste)


def exe_typ(pfad_oder_bytes):
    """'dos', 'windows' (PE/NE = Windows-Programm) oder 'dos-extender' (LE/LX, z.B. DOS4GW)."""
    try:
        if isinstance(pfad_oder_bytes, (bytes, bytearray)):
            kopf = bytes(pfad_oder_bytes)
        else:
            with open(pfad_oder_bytes, "rb") as f:
                kopf = f.read(4096)
                if len(kopf) >= 0x40 and kopf[:2] == b"MZ":
                    weit = struct.unpack_from("<I", kopf, 0x3C)[0]
                    if 4096 <= weit < (1 << 20):
                        f.seek(0)
                        kopf = f.read(weit + 4)
        if kopf[:2] not in (b"MZ", b"ZM") or len(kopf) < 0x40:
            return "dos"
        neu = struct.unpack_from("<I", kopf, 0x3C)[0]
        if neu + 2 > len(kopf) or neu < 0x40:
            return "dos"
        sig = kopf[neu:neu + 2]
        if sig == b"PE" or sig == b"NE":
            return "windows"
        if sig in (b"LE", b"LX"):
            return "dos-extender"
    except Exception:
        pass
    return "dos"


def cd_pruefen(cue):
    """Prueft eine CUE: fehlende Dateien, zu kurze Abbilder. Liefert Liste von Warnungen."""
    warnungen = []
    cue = Path(cue)
    for name in cue_dateien(cue):
        p = cue.parent / name
        if not p.exists() and not any(x.name.lower() == name.lower() for x in cue.parent.iterdir()):
            warnungen.append(f"Zur CD fehlt die Datei „{name}“. Das Abbild ist unvollständig.")
    text = cue.read_text(errors="replace")
    spuren = re.findall(r"TRACK\s+(\d+)", text, re.I)
    if len(cue_dateien(cue)) == 1 and spuren:
        # letzte INDEX-Position muss innerhalb der Datei liegen
        datei = cue.parent / cue_dateien(cue)[0]
        if datei.exists():
            indizes = re.findall(r"INDEX\s+01\s+(\d+):(\d+):(\d+)", text, re.I)
            if indizes:
                m, s, fr = map(int, indizes[-1])
                sektor = (m * 60 + s) * 75 + fr
                groesse = _cue_daten(cue)[1] or 2352
                if sektor * groesse > datei.stat().st_size:
                    warnungen.append("Das CD-Abbild ist kürzer als in der CUE angegeben – es fehlen Spuren.")
    return warnungen


def cd_vorbereiten(abbild, ziel_ordner, fortschritt=None):
    """Macht aus einem CD-Abbild etwas, das DOSBox sicher einlegen kann.

    - .iso / .cue: unveraendert (CUE samt BIN-Dateien kopieren)
    - .nrg (Nero): in .iso bzw. .cue + Spurdateien umwandeln
    - .mdf mit 2448-Byte-Sektoren: Subkanal entfernen -> .bin + .cue
    - .bin/.img ohne CUE: CUE dazu erzeugen
    Gibt den Namen der Datei zurueck, die eingelegt werden soll. fortschritt(prozent) meldet den
    Stand beim Kopieren und Umwandeln.
    """
    abbild, ziel_ordner = Path(abbild), Path(ziel_ordner)
    ziel_ordner.mkdir(parents=True, exist_ok=True)
    s = abbild.suffix.lower()
    if s == ".nrg":
        return nrg_umwandeln(abbild, ziel_ordner, fortschritt)
    stand = {"fertig": 0, "gesamt": abbild.stat().st_size or 1}
    if s == ".cue":
        stand["gesamt"] = sum((abbild.parent / n).stat().st_size for n in cue_dateien(abbild)
                              if (abbild.parent / n).exists()) or 1

    def copy2(q, z):
        """wie shutil.copy2, meldet aber den Fortschritt"""
        if not fortschritt or Path(q).suffix.lower() == ".cue":
            return shutil.copy2(q, z)
        with open(q, "rb") as qf:
            stand["fertig"] = _teil_kopieren(qf, z, 0, Path(q).stat().st_size, 2048, fortschritt,
                                             stand["fertig"], stand["gesamt"])
        shutil.copystat(q, z)
    if s == ".iso" and _rohformat(abbild)[0] == 2048:
        copy2(abbild, ziel_ordner / abbild.name)
        return abbild.name
    if s == ".cue":
        for name in cue_dateien(abbild):
            q = abbild.parent / name
            if not q.exists():
                treffer = [x for x in abbild.parent.iterdir() if x.name.lower() == name.lower()]
                q = treffer[0] if treffer else q
            if q.exists():
                copy2(q, ziel_ordner / name)
        copy2(abbild, ziel_ordner / abbild.name)
        return abbild.name
    # Rohabbild: Sektorgroesse bestimmen
    sektor, versatz = _rohformat(abbild)
    stamm = abbild.stem
    if sektor == 2048:
        copy2(abbild, ziel_ordner / (stamm + ".iso"))
        return stamm + ".iso"
    modus = "MODE2/2336" if sektor == 2336 else "MODE2/2352" if versatz == 24 else "MODE1/2352"
    if sektor == 2336 and s == ".iso":
        # „ISO“, das eigentlich ein 2336-Byte-Abbild ist: Datei behalten, passende CUE dazu
        copy2(abbild, ziel_ordner / abbild.name)
        (ziel_ordner / (stamm + ".cue")).write_text(
            f'FILE "{abbild.name}" BINARY\n  TRACK 01 {modus}\n    INDEX 01 00:00:00\n', encoding="utf-8")
        return stamm + ".cue"
    if sektor == 2448:
        # Subkanal (96 Byte je Sektor) abschneiden
        with open(abbild, "rb") as q, open(ziel_ordner / (stamm + ".bin"), "wb") as z:
            while True:
                block = q.read(2448 * 512)
                if not block:
                    break
                z.write(b"".join(block[i:i + 2352] for i in range(0, len(block), 2448)))
    else:
        copy2(abbild, ziel_ordner / (stamm + ".bin"))
    (ziel_ordner / (stamm + ".cue")).write_text(
        f'FILE "{stamm}.bin" BINARY\n  TRACK 01 {modus}\n    INDEX 01 00:00:00\n', encoding="ascii")
    return stamm + ".cue"


# ---------------------------------------------------------------- Auspacken

def sieben_zip():
    """Die Dave Box bringt 7-Zip mit (Ordner 7zip/): packt 7z, RAR, CAB, ZIP, ARJ, LZH ... aus."""
    hier = Path(__file__).resolve().parent / "7zip"
    if sys.platform == "win32":
        mitgeliefert = hier / "windows" / "7z.exe"
    else:
        mitgeliefert = hier / "linux" / "7zz"
        if mitgeliefert.exists() and not os.access(mitgeliefert, os.X_OK):
            try:
                mitgeliefert.chmod(0o755)
            except OSError:
                pass
    if mitgeliefert.exists():
        return str(mitgeliefert)
    return shutil.which("7zz") or shutil.which("7z") or shutil.which("7za")


def entpacken(archiv, ziel):
    archiv, ziel = Path(archiv), Path(ziel)
    ziel.mkdir(parents=True, exist_ok=True)
    if archiv.suffix.lower() == ".zip":
        try:
            with zipfile.ZipFile(archiv) as z:
                for info in z.infolist():
                    # keine Pfade ausserhalb des Ziels
                    teil = Path(info.filename)
                    if teil.is_absolute() or ".." in teil.parts:
                        continue
                    z.extract(info, ziel)
            return
        except (NotImplementedError, zipfile.BadZipFile, RuntimeError):
            # alte PKZIP-Verfahren (Implode, Deflate64) kann nur 7-Zip
            shutil.rmtree(ziel, ignore_errors=True)
            ziel.mkdir(parents=True, exist_ok=True)
    programm = sieben_zip()
    if not programm:
        raise RuntimeError(f"Zum Auspacken von {archiv.suffix}-Dateien fehlt das Programm 7-Zip.")
    # -p- : nie nach einem Passwort fragen (sonst haengt es bei verschluesselten Archiven)
    # wenig Arbeitsspeicher (Pi mit 1-2 GB): nur ein Entpack-Thread, sonst friert der Pi ein
    sparsam = ["-mmt1"] if _ram_mb() < 3000 else []
    r = subprocess.run([programm, "x", "-y", "-p-", *sparsam, f"-o{ziel}", str(archiv)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError("Auspacken fehlgeschlagen: " + (r.stderr or r.stdout)[-300:])


def _ram_mb():
    try:
        with open("/proc/meminfo") as f:
            return int(f.readline().split()[1]) // 1024
    except (OSError, ValueError, IndexError):
        return 1 << 20   # Windows/unbekannt: genug


def wurzel_ordner(ordner):
    """Steigt in einzelne Unterordner ab (ZIP mit nur einem Ordner darin)."""
    ordner = Path(ordner)
    while True:
        inhalt = [p for p in ordner.iterdir() if not p.name.startswith(".") and p.name != "__MACOSX"]
        if len(inhalt) == 1 and inhalt[0].is_dir():
            ordner = inhalt[0]
        else:
            return ordner


# ---------------------------------------------------------------- Bewerten

def name_vorschlag(text):
    t = Path(text).stem if Path(text).suffix.lower() in ARCHIV_ENDUNGEN + CD_ENDUNGEN else text
    t = re.sub(r"^\d{4,}[_ -]+", "", t)                  # 001014_...
    t = re.sub(r"[\[(].*?[\])]", " ", t)                  # (1993) [!] (De)
    t = re.sub(r"[_\-.]+", " ", t)
    t = re.sub(r"\b\d{5,}\b", " ", t)                     # 202011
    t = re.sub(r"\b(v|ver)?\d+(\.\d+)+\b", " ", t, flags=re.I)
    t = re.sub(r"\s+", " ", t).strip()
    # "Spiel Disk 1" -> "Spiel"; eine Zahl ohne "Disk/CD" davor gehoert zum Namen ("Doom 2")
    t = re.sub(r"\s*\b(disk|disc|diskette|cd)\s*\d+$", "", t, flags=re.I).strip() or t
    if not t:
        return "Neues Spiel"
    woerter = []
    for w in t.split(" "):
        if w.isupper() and len(w) <= 3 and w not in ("THE", "DIE", "DER", "DAS"):
            woerter.append(w)                              # II, 3D
        else:
            woerter.append(w[:1].upper() + w[1:].lower())
    return " ".join(woerter)


def _bat_ruft(bat):
    """Welche Programme eine (kleine) Batch-Datei mit Parametern aufruft, z.B. "duneprg GER VGA SDB2205"."""
    try:
        if bat.stat().st_size > 4000:
            return set()
        text = bat.read_text(encoding="latin-1", errors="replace")
    except OSError:
        return set()
    gerufen = set()
    for zeile in text.splitlines():
        teile = zeile.strip().lstrip("@").split()
        if len(teile) >= 2 and not teile[0].lower() in ("echo", "rem", "set", "if", "cd", "goto", "call"):
            gerufen.add(Path(teile[0].replace("\\", "/")).stem.upper())
        elif len(teile) >= 3 and teile[0].lower() == "call":
            gerufen.add(Path(teile[1].replace("\\", "/")).stem.upper())
    return gerufen


def bewerte(programme, spielname, wurzel=None):
    """Gibt jedem Programm Punkte und eine Rolle (start/setup/install/andere)."""
    schluessel = re.sub(r"[^A-Z0-9]", "", spielname.upper())
    groesste = max((p["groesse"] for p in programme if p["pfad"].lower().endswith(".exe")), default=0)
    for p in programme:
        stamm = Path(p["pfad"]).stem.upper()
        endung = Path(p["pfad"]).suffix.lower()
        tiefe = p["pfad"].count("/")
        punkte = 10 - 3 * tiefe
        if stamm in INSTALL_NAMEN:
            rolle = "install"
        elif stamm in SETUP_NAMEN:
            rolle = "setup"
        elif stamm in KEIN_SPIEL or stamm.startswith("_") or re.match(r"^(SET|CFG|INST|UNIN)", stamm) or stamm.endswith("CFG"):
            rolle = "andere"
        else:
            rolle = "start"
        if rolle == "start":
            if schluessel and (stamm[:4] in schluessel or schluessel[:4] in stamm):
                punkte += 8
            if endung == ".bat" and stamm in START_BAT_NAMEN:
                punkte += 6
            if endung == ".exe" and p["groesse"] == groesste and groesste > 0:
                punkte += 5
            if endung == ".exe" and p["groesse"] > 100_000:
                punkte += 2
            if endung == ".com" and p["groesse"] < 5000:
                punkte -= 3
        else:
            punkte -= 50
        if p.get("typ") == "windows":
            punkte -= 40
        p["punkte"] = punkte
        p["rolle"] = rolle
    if wurzel is not None:
        # Ruft eine Batch-Datei das Spiel MIT Parametern auf (die schreibt oft der Installer,
        # z.B. Sprache/Grafik/Soundkarte), muss das Spiel ueber diese Batch-Datei starten.
        for bat in [p for p in programme if p["pfad"].lower().endswith(".bat") and p["rolle"] == "start"]:
            ordner = str(Path(bat["pfad"]).parent)
            gerufen = _bat_ruft(Path(wurzel) / bat["pfad"])
            for p in programme:
                if p is not bat and p["rolle"] == "start" and str(Path(p["pfad"]).parent) == ordner \
                        and Path(p["pfad"]).stem.upper() in gerufen:
                    bat["punkte"] = max(bat["punkte"], p["punkte"] + 1)
                    bat["hinweis"] = f"startet {Path(p['pfad']).name} mit den Einstellungen aus der Installation"
    programme.sort(key=lambda p: -p["punkte"])
    return programme


def programme_im_ordner(ordner, ort="dateien", max_tiefe=3):
    ordner = Path(ordner)
    liste = []
    for wurzel, dirs, dateien in os.walk(ordner):
        tiefe = len(Path(wurzel).relative_to(ordner).parts)
        if tiefe >= max_tiefe:
            dirs[:] = []
        for d in dateien:
            if d.lower().endswith(PROGRAMM_ENDUNGEN):
                voll = Path(wurzel) / d
                liste.append({"pfad": voll.relative_to(ordner).as_posix(), "groesse": voll.stat().st_size, "ort": ort})
    return liste


def alle_dateien(ordner):
    ordner = Path(ordner)
    return [p for p in ordner.rglob("*") if p.is_file()]


def dos_installer_suchen(programme, installer):
    """Viele CDs aus der Windows-95-Zeit haben oben ein SETUP.EXE/INSTALL.EXE fuer Windows
    und das DOS-Installationsprogramm in einem Unterordner (z.B. KEEPER\\DOSSETUP\\SETUP.EXE).
    Rueckgabe: (Name des Windows-Starters, DOS-Installer) oder None."""
    auf_traeger = [p for p in programme if p["ort"] in ("cd", "diskette")]
    namen = set(INSTALL_NAMEN) | {"SETUP", "DOSSETUP", "DOSINST", "INSTDOS"}
    win = [p for p in auf_traeger if Path(p["pfad"]).stem.upper() in namen and p.get("typ") == "windows"]
    if installer and installer.get("typ") != "windows":
        return None
    if not win and not installer:
        return None
    kandidaten = [p for p in auf_traeger if Path(p["pfad"]).suffix.lower() in (".exe", ".com", ".bat")
                  and Path(p["pfad"]).stem.upper() in namen and p.get("typ") != "windows"]
    if not kandidaten:
        return None

    def rang(p):
        teile = p["pfad"].upper().split("/")
        return (0 if any("DOS" in t for t in teile) else 1,
                0 if Path(p["pfad"]).stem.upper() in INSTALL_NAMEN else 1,
                len(teile))
    kandidaten.sort(key=rang)
    win.sort(key=lambda p: p["pfad"].count("/"))
    alt = (win[0] if win else installer)["pfad"].replace("/", "\\")
    return alt, kandidaten[0]


def analysiere(quelle, arbeit):
    """Hauptfunktion. quelle = Datei oder Ordner, arbeit = leerer Arbeitsordner.

    Rueckgabe: dict mit name, art, programme, cds, disketten, empfehlung, start, setup, installer, hinweise.
    """
    quelle = Path(quelle)
    arbeit = Path(arbeit)
    hinweise = []
    dateien_ordner = None
    cds, disketten = [], []

    if quelle.is_dir():
        dateien_ordner = wurzel_ordner(quelle)
        art = "ordner"
    elif quelle.suffix.lower() in ARCHIV_ENDUNGEN:
        entpacken(quelle, arbeit / "dateien")
        dateien_ordner = wurzel_ordner(arbeit / "dateien")
        art = "archiv"
    elif quelle.suffix.lower() in PROGRAMM_ENDUNGEN:
        dateien_ordner = quelle.parent
        art = "ordner"
    elif ist_diskette(quelle):
        disketten = [quelle]
        # weitere Disketten daneben (disk1.img, disk2.img ...) mitnehmen
        geschwister = sorted(p for p in quelle.parent.iterdir() if p.is_file() and p != quelle and ist_diskette(p))
        disketten += geschwister
        disketten.sort(key=lambda p: p.name.lower())
        art = "diskette"
    elif quelle.suffix.lower() in CD_ENDUNGEN:
        cds = [quelle]
        art = "cd"
    else:
        raise RuntimeError("Diese Datei kann die Dave Box nicht verwenden. Erlaubt sind Ordner, ZIP/7z, CD- und Disketten-Abbilder.")

    # In Ordnern/Archiven nach Abbildern suchen
    if dateien_ordner is not None:
        abbilder = [p for p in alle_dateien(dateien_ordner)]
        cues = [p for p in abbilder if p.suffix.lower() == ".cue"]
        zu_cue = {n.lower() for c in cues for n in cue_dateien(c)}
        for p in abbilder:
            s = p.suffix.lower()
            if s == ".cue" or (s in (".iso", ".mdf", ".nrg") and p.name.lower() not in zu_cue):
                cds.append(p)
            # alle Disketten-Endungen (ZIP mit disk1.ima ... disk4.ima, z. B. Dune II von Archive.org)
            elif s in (".bin", ".img", ".ima", ".vfd", ".flp", ".dsk") and p.name.lower() not in zu_cue:
                if ist_diskette(p):
                    disketten.append(p)
                elif p.stat().st_size > 10_000_000:
                    cds.append(p)
        disketten.sort(key=lambda p: p.name.lower())
        cds.sort(key=lambda p: p.name.lower())

    name = name_vorschlag(quelle.name if art != "ordner" or quelle.is_dir() else quelle.parent.name)

    programme = []
    if dateien_ordner is not None:
        programme += programme_im_ordner(dateien_ordner)
        for p in programme:
            if p["pfad"].lower().endswith(".exe"):
                p["typ"] = exe_typ(dateien_ordner / p["pfad"])
    for c in cds:
        if c.suffix.lower() == ".cue":
            hinweise += cd_pruefen(c)
    if any(c.suffix.lower() == ".nrg" for c in cds):
        hinweise.append("Das ist ein Nero-Abbild (NRG). Die Dave Box wandelt es beim Hinzufügen selbst in ein "
                        "normales CD-Abbild um – das dauert je nach Größe ein bis zwei Minuten.")
    if cds:
        try:
            cd_liste = iso_dateien(cds[0])
            if not cd_liste:
                hinweise.append("Das CD-Abbild ließ sich nicht lesen. Es wird trotzdem eingelegt.")
            programme += [{"pfad": d["pfad"], "groesse": d["groesse"], "ort": "cd", "typ": d.get("typ")}
                          for d in cd_liste if not d["ordner"] and d["pfad"].lower().endswith(PROGRAMM_ENDUNGEN)]
        except Exception as e:
            hinweise.append(f"CD konnte nicht gelesen werden ({e}).")
    if disketten:
        try:
            with open(disketten[0], "rb") as f:
                for d in fat12_dateien(disketten[0]):
                    if d["pfad"].lower().endswith(PROGRAMM_ENDUNGEN):
                        f.seek(d["versatz"])
                        programme.append({"pfad": d["pfad"], "groesse": d["groesse"], "ort": "diskette",
                                          "typ": exe_typ(f.read(4096)) if d["pfad"].lower().endswith(".exe") else None})
        except Exception:
            hinweise.append("Die Diskette ließ sich nicht lesen.")

    bewerte(programme, name)

    installer = next((p for p in programme if p["rolle"] == "install" and p["pfad"].count("/") == 0), None) \
        or next((p for p in programme if p["rolle"] == "install"), None)
    dos_inst = dos_installer_suchen(programme, installer)
    if dos_inst:
        alt, installer = dos_inst
        installer["rolle"] = "install"
        hinweise.append(f"{alt} auf der {'CD' if installer['ort'] == 'cd' else 'Diskette'} ist ein Windows-Programm. "
                        f"Die Dave Box nimmt stattdessen das DOS-Installationsprogramm "
                        f"{installer['pfad'].replace('/', chr(92))}.")
    starts = [p for p in programme if p["rolle"] == "start" and p["ort"] == "dateien"]
    setup = next((p for p in programme if p["rolle"] == "setup" and p["ort"] == "dateien"), None)

    # Muss installiert werden?
    gepackt = dateien_ordner is not None and any(GEPACKT.search(p.name) for p in dateien_ordner.iterdir())
    if art in ("cd", "diskette") and installer:
        empfehlung = "installieren"
    elif installer and (not starts or gepackt):
        empfehlung = "installieren"
    elif starts:
        empfehlung = "spielen"
    elif installer:
        empfehlung = "installieren"
    else:
        # z.B. CD, die direkt von der Scheibe laeuft
        cd_starts = [p for p in programme if p["rolle"] == "start"]
        empfehlung = "spielen" if cd_starts else "unklar"
        starts = cd_starts

    exes = [p for p in programme if p["pfad"].lower().endswith(".exe") and p.get("typ")]
    nur_windows = exes and sum(p["typ"] == "windows" for p in exes) > len(exes) / 2
    if dos_inst:
        pass    # Windows-Starter, aber DOS-Installer gefunden – kein Windows-Spiel
    elif (starts and starts[0].get("typ") == "windows") or (nur_windows and not (starts and starts[0].get("typ") != "windows")):
        hinweise.append("Das sieht nach einem Windows-Spiel aus. Die Dave Box ist für DOS-Spiele gemacht – es startet wahrscheinlich nicht.")
    if len(cds) > 1:
        hinweise.append(f"{len(cds)} CDs gefunden. Im Spiel wechselt Strg + F4 zur nächsten CD.")
    if empfehlung == "installieren":
        hinweise.append("Das Spiel muss erst installiert werden. Die Dave Box startet dafür das Installationsprogramm.")
    if empfehlung == "unklar":
        hinweise.append("Kein Startprogramm gefunden. Bitte selbst eins auswählen.")
    if len(disketten) > 1:
        hinweise.append(f"{len(disketten)} Disketten gefunden. Wenn das Installationsprogramm nach der nächsten fragt: Strg + F4 drücken.")

    return {
        "name": name,
        "art": art,
        "dateien_ordner": str(dateien_ordner) if dateien_ordner else None,
        "programme": programme,
        "cds": [str(p) for p in cds],
        "disketten": [str(p) for p in disketten],
        "empfehlung": empfehlung,
        "start": starts[0] if starts else None,
        "setup": setup,
        "installer": installer,
        "hinweise": hinweise,
    }


# ---------------------------------------------------------------- CDs erkennen (Name + Inhalt)

FILM_ENDUNGEN = (".smk", ".avi", ".mve", ".vqa", ".fli", ".flc", ".mpg", ".mov", ".san", ".rbt", ".dxa", ".bik")


def cd_name(pfad):
    """Datentraeger-Name (Volume Label) eines CD-Abbilds, z.B. 'WAR2_CD1'."""
    pfad = Path(pfad)
    try:
        datei, sektor, versatz = _daten_quelle(pfad)
        with open(datei, "rb") as f:
            f.seek(16 * sektor + versatz)
            pvd = f.read(2048)
        if pvd[1:6] == b"CD001":
            return pvd[40:72].decode("latin-1").strip()
    except Exception:
        pass
    return ""


def cd_info(pfad, nr, installer=None):
    """Was liegt auf der CD? -> {"label", "titel", "rolle", "installer"}.
    rolle: installation | spiel | filme | daten."""
    label = cd_name(pfad)
    try:
        liste = iso_dateien(pfad, max_tiefe=2, max_anzahl=4000)
    except Exception:
        liste = []
    wurzel = {e["pfad"].upper() for e in liste if "/" not in e["pfad"] and not e["ordner"]}
    inst = None
    for kandidat in ([installer.upper()] if installer else []) + ["INSTALL.EXE", "INSTALL.BAT", "SETUP.EXE", "INSTALAR.EXE"]:
        if kandidat in wurzel:
            inst = kandidat
            break
    filme = sum(e["groesse"] for e in liste if e["pfad"].lower().endswith(FILM_ENDUNGEN))
    gesamt = sum(e["groesse"] for e in liste if not e["ordner"]) or 1
    if inst:
        rolle = "installation"
    elif filme / gesamt > 0.5:
        rolle = "filme"
    elif any(e["pfad"].lower().endswith((".exe", ".com", ".bat")) for e in liste):
        rolle = "spiel"
    else:
        rolle = "daten"
    schoen = re.sub(r"[_\s]+", " ", label).strip().title() if label else ""
    schoen = re.sub(r"\s*(CD|DISC|DISK|CDROM)\s*0*\d+$", "", schoen, flags=re.I).strip()
    titel = f"CD {nr}" + (f" – {schoen}" if schoen else "")
    return {"label": label, "titel": titel, "rolle": rolle, "installer": inst}
