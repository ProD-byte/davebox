"""Dave Box – Handbuecher, Anleitungen und Scans zu einem Spiel.

Alles, was zu einem Spiel an Lesestoff mitkommt, landet in handbuecher/<spiel-id>/:
  * PDF-Dateien                         -> werden im Browser angezeigt
  * Text-Anleitungen (MANUAL.TXT, README, LIESMICH, *.DOC aus DOS-Zeiten …)
                                         -> als Text (DOS-Zeichensatz wird umgewandelt)
  * Bilder-Sammlungen (Handbuch-Scans, Coverscans, Disketten-Etiketten)
                                         -> als Ordner, Seite fuer Seite zum Blaettern

Ein Eintrag in spiel["handbuecher"] ist ein Dateiname ("Handbuch.pdf") oder ein
Ordnername mit "/" am Ende ("Packung & Scans/").
"""
import os
import re
import shutil
from pathlib import Path

PDF = {".pdf"}
TEXT = {".txt", ".doc", ".me", ".1st", ".nfo", ".diz", ".wri", ".asc", ".hlp", ".htm", ".html", ".md", ".rtf"}
BILD = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
UMWANDELN = {".tif", ".tiff", ".bmp", ".pcx", ".tga"}   # kann kein Browser zeigen -> wird zu JPG
ANLEITUNG = re.compile(r"manual|handbuch|anleitu|instruc|guide|booklet|reference|refcard|readme|read\.?me|liesmich|"
                       r"lies_?mich|hilfe|help|docs?$|info$|hints?|tipps?|loesung|lösung|walkthr|quickstart|kurzanl", re.I)
SCAN_WORT = re.compile(r"cover|scan|box|front|back|disk|label|manual|handbuch|booklet|inlay|photo|foto|map|karte|poster", re.I)
MAX_GROESSE = 300 * 1024 * 1024


def ist_text(pfad, probe=4096):
    """Echte Textdatei? (Alte .DOC-Dateien sind oft reiner Text, neuere sind Word-Dateien.)"""
    try:
        roh = Path(pfad).read_bytes()[:probe]
    except OSError:
        return False
    if not roh or roh.count(b"\0") > 2:
        return False
    if roh.startswith((b"\xd0\xcf\x11\xe0", b"PK", b"{\\rtf")) and not str(pfad).lower().endswith(".rtf"):
        return False
    lesbar = sum(1 for b in roh if b in (9, 10, 12, 13, 26) or b >= 32)
    return lesbar / len(roh) > 0.95


def text_lesen(pfad):
    roh = Path(pfad).read_bytes()
    try:
        text = roh.decode("utf-8")
    except UnicodeDecodeError:
        text = roh.decode("cp437", errors="replace")      # DOS-Zeichensatz (Umlaute, Rahmen)
    return text.replace("\x1a", "").replace("\r\n", "\n")


def _art(name):
    if name.endswith("/"):
        return "bilder"
    e = Path(name).suffix.lower()
    if e in PDF:
        return "pdf"
    if e in (".htm", ".html"):
        return "html"
    return "text"


def _ziel_name(ziel, name):
    """Freien Namen im Zielordner finden (zwei README.TXT aus verschiedenen Ordnern)."""
    p = ziel / name
    if not p.exists():
        return p
    stamm, endung = Path(name).stem, Path(name).suffix
    for i in range(2, 100):
        p = ziel / f"{stamm} ({i}){endung}"
        if not p.exists():
            return p
    return p


def _gleich(a, b):
    try:
        return a.stat().st_size == b.stat().st_size
    except OSError:
        return False


def sammeln(quellen, ziel, mit_bildern=True, alle_texte=False):
    """Sucht in Dateien/Ordnern nach Lesestoff und kopiert ihn nach `ziel`.

    mit_bildern: Bilder-Sammlungen uebernehmen (nicht in installierten Spielordnern –
                 dort sind Bilder meist Spieldaten).
    alle_texte:  jede Textdatei nehmen (fuer ausdruecklich als Handbuch geladene Ordner).
    Gibt die Liste der neuen Eintraege zurueck.
    """
    ziel = Path(ziel)
    neu = []
    vorhanden = list(ziel.rglob("*")) if ziel.exists() else []
    bilder = {}                                            # Ordner -> [Bilder]

    def schon_da(p):
        if p.suffix.lower() in UMWANDELN:
            # umgewandelte Bilder: gleicher JPG-Name in einer Sammlung desselben Ursprungs gilt als vorhanden
            return False
        return any(v.is_file() and v.name.lower() == p.name.lower() and _gleich(v, p) for v in vorhanden)

    def nimm(p):
        if schon_da(p):
            return
        ziel.mkdir(parents=True, exist_ok=True)
        z = _ziel_name(ziel, p.name)
        shutil.copy2(p, z)
        vorhanden.append(z)
        neu.append(z.name)

    dateien = []
    for q in quellen:
        q = Path(q)
        if q.is_file():
            dateien.append((q, q.parent))
        elif q.is_dir():
            for wurzel, dirs, namen in os.walk(q):
                tiefe = len(Path(wurzel).relative_to(q).parts)
                dirs[:] = [d for d in dirs if not d.startswith((".", "__MACOSX"))] if tiefe < 6 else []
                dateien += [(Path(wurzel) / n, q) for n in namen]

    for p, basis in dateien:
        try:
            groesse = p.stat().st_size
        except OSError:
            continue
        if groesse == 0 or groesse > MAX_GROESSE:
            continue
        e = p.suffix.lower()
        stamm = p.stem
        im_doku_ordner = any(ANLEITUNG.search(t) for t in p.relative_to(basis).parts[:-1])
        if e in PDF:
            nimm(p)
        elif e in TEXT or p.name.upper() in ("README", "LIESMICH", "READ.ME", "FILE_ID.DIZ"):
            if (alle_texte or im_doku_ordner or ANLEITUNG.search(stamm) or ANLEITUNG.search(p.name)) \
                    and groesse < 5_000_000 and (e in (".htm", ".html") or ist_text(p)):
                nimm(p)
        elif mit_bildern and (e in BILD or e in UMWANDELN) and groesse >= 30_000:
            bilder.setdefault(p.parent, (basis, []))[1].append(p)

    for ordner, (basis, liste) in bilder.items():
        woerter = " ".join([ordner.name, basis.name] + [b.stem for b in liste])
        if len(liste) < 2 and not SCAN_WORT.search(woerter) and not alle_texte:
            continue                                       # einzelnes Bild ohne Hinweis: eher Spieldaten
        # schon vorhandene Bilder (gleicher Name UND gleiche Groesse) nicht doppelt nehmen
        liste = [b for b in liste if not schon_da(b)]
        if not liste:
            continue
        titel = _sammlung_titel(ordner, basis, woerter)
        # schon einmal umgewandelt (gleiche Sammlung, gleicher JPG-Name)? Dann nicht noch mal.
        liste = [b for b in liste if not (b.suffix.lower() in UMWANDELN and (ziel / titel / _ziel_bildname(b)).exists())]
        if not liste:
            continue
        z = ziel / titel
        n = 2
        while z.exists() and any((z / _ziel_bildname(b)).exists() for b in liste):
            z = ziel / f"{titel} ({n})"                    # gleiche Namen, andere Bilder: eigene Sammlung
            n += 1
        dazu = False
        for b in sorted(liste, key=_seiten_schluessel):
            fertig = _bild_ablegen(b, z)
            if fertig:
                vorhanden.append(fertig)
                dazu = True
        if dazu and z.name + "/" not in neu:
            neu.append(z.name + "/")
    return neu


def _ziel_bildname(b):
    b = Path(b)
    return b.stem + ".jpg" if b.suffix.lower() in UMWANDELN else b.name


def _bild_ablegen(b, z):
    """Bild in die Sammlung legen; TIFF/BMP & Co. dabei in ein gutes JPG umwandeln."""
    z.mkdir(parents=True, exist_ok=True)
    ziel = z / _ziel_bildname(b)
    if Path(b).suffix.lower() not in UMWANDELN:
        shutil.copy2(b, ziel)
        return ziel
    try:
        from PIL import Image
    except ImportError:
        print("Pillow fehlt – kann", Path(b).name, "nicht umwandeln")
        return None
    try:
        Image.MAX_IMAGE_PIXELS = 300_000_000            # 600-dpi-Scans sind riesig, aber harmlos
        with Image.open(b) as bild:
            if bild.mode in ("I;16", "I;16B", "I;16L", "I"):
                bild = bild.point(lambda v: v / 256).convert("L")
            if bild.mode not in ("RGB", "L"):
                bild = bild.convert("RGB")
            bild.save(ziel, "JPEG", quality=90, optimize=True, progressive=True)
        return ziel
    except Exception as e:
        print("Bild nicht lesbar:", Path(b).name, e)
        if ziel.exists():
            ziel.unlink()
        return None


_ALLGEMEIN = re.compile(r"^(sammel|inhalt|daten|files?|images?|bilder|scans?|\d+|_hb_.*)$", re.I)


def _schoen(name):
    """ "_Dune (1992)[3.5][eu] Coverscans_600dpi" -> "Dune Coverscans 600dpi" """
    n = re.sub(r"[\[(][^\])]*[\])]", " ", name.lstrip("_"))
    n = re.sub(r"[_]+", " ", n)
    return re.sub(r"\s+", " ", n).strip(" -.")[:60]


def _sammlung_titel(ordner, basis, woerter):
    """Name einer Bilder-Sammlung: moeglichst nach ihrer Herkunft (Archiv-/Ordnername)."""
    for kandidat in ([ordner.name] if ordner != basis else []) + [basis.name]:
        t = _schoen(kandidat)
        if t and not _ALLGEMEIN.match(t) and not _ALLGEMEIN.match(kandidat.lstrip("_")):
            return t
    if re.search(r"manual|handbuch|booklet|anleitu", woerter, re.I):
        return "Handbuch (Scans)"
    return "Packung & Scans"


# Coverscans in sinnvoller Reihenfolge: Vorderseite, Rueckseite, Seiten, dann der Rest
_REIHE = ["front", "vorder", "back", "rueck", "rück", "left", "right", "top", "bottom", "spine", "inlay", "disk", "label"]


def _seiten_schluessel(p):
    n = Path(p).stem.lower()
    rang = next((i for i, w in enumerate(_REIHE) if w in n), len(_REIHE))
    zahlen = [int(z) for z in re.findall(r"\d+", n)] or [0]
    return (rang, zahlen, n)


def eintraege(ordner):
    """Alle Handbuch-Eintraege eines Spiels (fuer spiel["handbuecher"])."""
    ordner = Path(ordner)
    if not ordner.exists():
        return []
    aus = []
    for p in sorted(ordner.iterdir(), key=lambda x: (x.is_dir(), x.name.lower())):
        if p.is_dir():
            if any(b.suffix.lower() in BILD for b in p.iterdir()):
                aus.append(p.name + "/")
        elif p.suffix.lower() in PDF | TEXT or p.name.upper() in ("README", "LIESMICH", "READ.ME", "FILE_ID.DIZ"):
            aus.append(p.name)
    # PDFs zuerst, dann Scans, dann Texte
    return sorted(aus, key=lambda n: ({"pdf": 0, "bilder": 1, "html": 2, "text": 3}[_art(n)], n.lower()))


def liste(ordner):
    """Beschreibung fuer die Oberflaeche: Art, Seiten (bei Bildern), Groesse."""
    ordner = Path(ordner)
    aus = []
    for name in eintraege(ordner):
        art = _art(name)
        titel = name.rstrip("/") if art == "bilder" else re.sub(r"^\d{3,}_", "", Path(name).stem)
        e = {"name": name, "titel": titel, "art": art}
        if art == "bilder":
            e["seiten"] = [b.name for b in sorted((ordner / name).iterdir(), key=_seiten_schluessel)
                           if b.suffix.lower() in BILD]
        else:
            e["groesse"] = (ordner / name).stat().st_size
        aus.append(e)
    return aus
