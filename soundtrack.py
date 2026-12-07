"""Dave Box – Soundtrack der Spiel-CD anhoeren.

Viele CD-Spiele der 90er haben ihre Musik als normale Audio-Spuren auf der CD (Mixed Mode):
Spur 1 sind die Daten, ab Spur 2 kommt Musik wie auf einer Musik-CD. Die Dave Box liest dafuer die
CUE-Datei der CD und spielt die Audio-Spuren in der Oberflaeche ab – ohne das Spiel zu starten.

- BINARY/MOTOROLA (rohe CD-Sektoren, 44,1 kHz, 16 Bit, Stereo): wird als WAV ausgeliefert
  (44-Byte-Kopf + PCM), mit HTTP-Range, damit man im Titel springen kann.
- WAVE/MP3/OGG/FLAC-Dateien in der CUE: werden so ausgeliefert, wie sie sind.
CDs ohne Audio-Spuren (.iso, reine Daten-CUE) haben keinen Soundtrack.
"""
import re
import struct
from pathlib import Path

SEKTOR = 2352                      # Bytes je CD-Sektor (Audio)
BYTE_JE_SEKUNDE = 44100 * 2 * 2    # 176400
MIN_SEKUNDEN = 3                   # kuerzere Spuren (Stille, Klick) nicht anzeigen

TYPEN = {".wav": "audio/wav", ".mp3": "audio/mpeg", ".ogg": "audio/ogg", ".flac": "audio/flac",
         ".opus": "audio/ogg"}


def _zeit(text):
    """mm:ss:ff -> Sektoren (75 je Sekunde)."""
    m, s, f = (int(x) for x in text.split(":"))
    return (m * 60 + s) * 75 + f


def _datei(cue, name):
    p = cue.parent / name
    if p.exists():
        return p
    treffer = [x for x in cue.parent.iterdir() if x.name.lower() == name.lower()]
    return treffer[0] if treffer else None


def spuren(cue):
    """Audio-Spuren einer CUE -> Liste {nr, datei, art ("pcm"|"datei"), start, laenge, motorola, sekunden}."""
    cue = Path(cue)
    if cue.suffix.lower() != ".cue" or not cue.is_file():
        return []
    try:
        zeilen = cue.read_text(errors="replace").splitlines()
    except OSError:
        return []
    # erst alles einsammeln: je Datei die Spuren mit Art und INDEX 00/01
    dateien = []                      # [{name, typ, spuren: [{nr, art, i0, i1}]}]
    for zeile in zeilen:
        z = zeile.strip()
        m = re.match(r'FILE\s+"?(.+?)"?\s+(\w+)$', z, re.I)
        if m:
            dateien.append({"name": m.group(1), "typ": m.group(2).upper(), "spuren": []})
            continue
        m = re.match(r"TRACK\s+(\d+)\s+(\S+)", z, re.I)
        if m and dateien:
            dateien[-1]["spuren"].append({"nr": int(m.group(1)), "art": m.group(2).upper(), "i0": None, "i1": None})
            continue
        m = re.match(r"INDEX\s+(\d+)\s+(\d+:\d+:\d+)", z, re.I)
        if m and dateien and dateien[-1]["spuren"]:
            sp = dateien[-1]["spuren"][-1]
            sp["i0" if int(m.group(1)) == 0 else "i1" if int(m.group(1)) == 1 else "_"] = _zeit(m.group(2))
    aus = []
    for d in dateien:
        pfad = _datei(cue, d["name"])
        if not pfad:
            continue
        roh = d["typ"] in ("BINARY", "MOTOROLA")
        groesse = pfad.stat().st_size
        for i, sp in enumerate(d["spuren"]):
            if sp["art"] != "AUDIO":
                continue
            if not roh:
                # eigene Audiodatei (WAVE/MP3/...): nur die erste Spur je Datei, ganze Datei
                if pfad.suffix.lower() in TYPEN and i == 0:
                    aus.append({"nr": sp["nr"], "datei": pfad, "art": "datei", "start": 0, "laenge": groesse,
                                "motorola": False, "sekunden": None})
                continue
            start = (sp["i1"] if sp["i1"] is not None else sp["i0"] or 0) * SEKTOR
            ende = groesse
            if i + 1 < len(d["spuren"]):
                n = d["spuren"][i + 1]
                naechst = n["i0"] if n["i0"] is not None else n["i1"]
                if naechst is not None:
                    ende = min(groesse, naechst * SEKTOR)
            laenge = (max(0, ende - start) // 4) * 4          # ganze Stereo-Samples
            if laenge < MIN_SEKUNDEN * BYTE_JE_SEKUNDE:
                continue
            aus.append({"nr": sp["nr"], "datei": pfad, "art": "pcm", "start": start, "laenge": laenge,
                        "motorola": d["typ"] == "MOTOROLA", "sekunden": round(laenge / BYTE_JE_SEKUNDE)})
    return aus


def liste(cd_pfade):
    """Alle Audio-Spuren aller CDs eines Spiels -> [{cd, nr, sekunden}] (cd = Index in eintrag["cds"])."""
    aus = []
    for cd, pfad in enumerate(cd_pfade):
        for sp in spuren(pfad):
            aus.append({"cd": cd, "nr": sp["nr"], "sekunden": sp["sekunden"]})
    return aus


def anzahl(cd_pfade):
    try:
        return len(liste(cd_pfade))
    except Exception:
        return 0


def _wav_kopf(laenge):
    return (b"RIFF" + struct.pack("<I", 36 + laenge) + b"WAVEfmt " +
            struct.pack("<IHHIIHH", 16, 1, 2, 44100, BYTE_JE_SEKUNDE, 4, 16) + b"data" + struct.pack("<I", laenge))


def senden(handler, cd_pfad, nr):
    """Eine Spur an den Browser (BaseHTTPRequestHandler), mit Range-Unterstuetzung."""
    sp = next((x for x in spuren(cd_pfad) if x["nr"] == nr), None)
    if not sp:
        handler.send_error(404)
        return
    if sp["art"] == "pcm":
        kopf = _wav_kopf(sp["laenge"])
        gesamt, typ = len(kopf) + sp["laenge"], "audio/wav"
    else:
        kopf, gesamt, typ = b"", sp["laenge"], TYPEN.get(sp["datei"].suffix.lower(), "application/octet-stream")
    von, bis = 0, gesamt - 1
    m = re.match(r"bytes=(\d*)-(\d*)", handler.headers.get("Range") or "")
    teil = bool(m and (m.group(1) or m.group(2)))
    if teil:
        if m.group(1):
            von = int(m.group(1))
            bis = min(int(m.group(2)), gesamt - 1) if m.group(2) else gesamt - 1
        else:                                           # bytes=-N: die letzten N Bytes
            von = max(0, gesamt - int(m.group(2)))
        if von > bis or von >= gesamt:
            handler.send_response(416)
            handler.send_header("Content-Range", f"bytes */{gesamt}")
            handler.end_headers()
            return
    handler.send_response(206 if teil else 200)
    handler.send_header("Content-Type", typ)
    handler.send_header("Accept-Ranges", "bytes")
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("Content-Length", str(bis - von + 1))
    if teil:
        handler.send_header("Content-Range", f"bytes {von}-{bis}/{gesamt}")
    handler.end_headers()
    pos, rest = von, bis - von + 1
    if pos < len(kopf):
        stueck = kopf[pos:pos + rest]
        handler.wfile.write(stueck)
        pos += len(stueck)
        rest -= len(stueck)
    if rest <= 0:
        return
    daten_pos = pos - len(kopf)                          # Position innerhalb der Spur
    with open(sp["datei"], "rb") as f:
        if sp["motorola"]:
            # Big-Endian-Samples: auf gerade Grenze lesen, Bytes tauschen, zurechtschneiden
            gerade = daten_pos - (daten_pos % 2)
            f.seek(sp["start"] + gerade)
            ueber = daten_pos - gerade
            while rest > 0:
                block = f.read(min(256 * 1024, rest + ueber + 1) & ~1)
                if not block:
                    break
                getauscht = bytearray(len(block))
                getauscht[0::2], getauscht[1::2] = block[1::2], block[0::2]
                stueck = bytes(getauscht[ueber:ueber + rest])
                ueber = 0
                handler.wfile.write(stueck)
                rest -= len(stueck)
        else:
            f.seek(sp["start"] + daten_pos)
            while rest > 0:
                block = f.read(min(256 * 1024, rest))
                if not block:
                    break
                handler.wfile.write(block)
                rest -= len(block)
