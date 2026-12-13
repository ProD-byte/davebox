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


# ---------------------------------------------------------------- Seiten als Bild (für den Miyoo)
# Der Miyoo hat keinen PDF-Betrachter. Handbuch-PDFs sind fast immer Scans: je Seite ein
# JPEG-Bild (DCTDecode). Die holen wir direkt aus der Datei – in Seitenreihenfolge über den
# Seitenbaum, sonst in der Reihenfolge in der Datei – und verkleinern sie mit PIL.
_PDF_CACHE = {}


def _pdf_bilder(pfad):
    """Liste (start, ende) der JPEG-Seitenbilder einer PDF-Datei."""
    import mmap
    schluessel = (str(pfad), Path(pfad).stat().st_mtime)
    if schluessel in _PDF_CACHE:
        return _PDF_CACHE[schluessel]
    with open(pfad, "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as d:
        objekte = {}                                        # nr -> Anfang des Objekts
        for m in re.finditer(rb"(\d+)\s+0\s+obj\b", d):
            objekte[int(m.group(1))] = m.end()
        bilder = {}                                         # nr -> (start, ende)
        for nr, a in objekte.items():
            kopf = d[a:a + 1500]
            s = kopf.find(b"stream")
            if s < 0 or b"/DCTDecode" not in kopf[:s] or b"/Image" not in kopf[:s]:
                continue
            start = a + s + 6
            while d[start:start + 1] in (b"\r", b"\n"):
                start += 1
            ende = d.find(b"endstream", start)
            if ende < 0:
                continue
            e = d.rfind(b"\xff\xd9", start, ende)
            bilder[nr] = (start, e + 2 if e > 0 else ende)

        def dict_von(nr):
            a = objekte.get(nr)
            if a is None:
                return b""
            e = d.find(b"endobj", a)
            return d[a:e if 0 < e - a < 20000 else a + 20000]

        # Seitenbaum: Wurzel ist der /Pages-Knoten ohne /Parent
        reihe = []
        try:
            wurzel = next(nr for nr in objekte if re.search(rb"/Type\s*/Pages\b", dict_von(nr)[:3000])
                          and b"/Parent" not in dict_von(nr)[:3000])

            def kinder(nr, tiefe=0):
                t = dict_von(nr)
                k = re.search(rb"/Kids\s*\[([^\]]*)\]", t)
                if k and re.search(rb"/Type\s*/Pages\b", t) and tiefe < 20:
                    for r in re.findall(rb"(\d+)\s+0\s+R", k.group(1)):
                        kinder(int(r), tiefe + 1)
                else:
                    reihe.append(nr)

            kinder(wurzel)
        except StopIteration:
            pass

        def bilder_der_seite(nr):
            t = dict_von(nr)
            gesehen, aus, offen = set(), [], [t]
            while offen and len(gesehen) < 30:             # Ressourcen können indirekt sein
                for r in re.findall(rb"(\d+)\s+0\s+R", offen.pop()):
                    r = int(r)
                    if r in gesehen or r == nr:
                        continue
                    gesehen.add(r)
                    if r in bilder:
                        aus.append(r)
                    else:
                        u = dict_von(r)[:3000]
                        if b"/XObject" in u or b"/Resources" in u or re.match(rb"\s*<<\s*/Im", u):
                            offen.append(u)
            return aus

        seiten = []
        for s in reihe:
            b = bilder_der_seite(s)
            if b:
                seiten.append(bilder[max(b, key=lambda x: bilder[x][1] - bilder[x][0])])   # größtes Bild = Scan
        if len(seiten) < len(bilder) // 2:                   # Seitenbaum nicht lesbar -> Dateireihenfolge
            seiten = sorted(bilder.values())
    _PDF_CACHE[schluessel] = seiten
    return seiten


def _bild_pfade(ordner, name):
    """Seiten eines Eintrags: PDF -> [(datei, start, ende)], Bildordner -> [(datei, None, None)]."""
    p = Path(ordner) / name
    if name.endswith("/"):
        return [(b, None, None) for b in sorted((x for x in p.iterdir() if x.suffix.lower() in BILD),
                                                 key=_seiten_schluessel)]
    if p.suffix.lower() in PDF:
        return [(p, a, e) for a, e in _pdf_bilder(p)]
    return []


def seiten_anzahl(ordner, name):
    return len(_bild_pfade(ordner, name))


def seite_als_jpeg(ordner, name, nr, breite=640, hoehe=480, art="JPEG"):
    """Seite nr als verkleinertes JPEG (bytes); art="BMP" für die Pause in DOSBox (Miyoo)."""
    import io
    from PIL import Image
    seiten = _bild_pfade(ordner, name)
    if not 0 <= nr < len(seiten):
        raise RuntimeError("Diese Seite gibt es nicht.")
    datei, a, e = seiten[nr]
    if a is None:
        quelle = open(datei, "rb")
    else:
        with open(datei, "rb") as f:
            f.seek(a)
            quelle = io.BytesIO(f.read(e - a))
    with quelle, Image.open(quelle) as b:
        b.draft("RGB", (breite, hoehe))                    # JPEG schon beim Lesen verkleinern (spart Speicher)
        b = b.convert("RGB")
        b.thumbnail((breite, hoehe))
        aus = io.BytesIO()
        b.save(aus, art, **({"quality": 85} if art == "JPEG" else {}))
        return aus.getvalue()


def erstes_bilderbuch(ordner, sprache="de"):
    """Name des Handbuchs mit Seiten-Bildern (PDF-Scan oder Bilder-Ordner) oder None.
    Gibt es mehrere, kommt das in der Sprache der Box zuerst (am Namen erkannt: „Handbuch“/„deutsch“ bzw. „Manual“)."""
    kandidaten = [e["name"] for e in (liste(ordner) if Path(ordner).is_dir() else []) if e.get("art") in ("pdf", "bilder")]

    def passt(name):
        n = name.lower()
        if sprache == "en":
            return any(w in n for w in ("manual", "english", "_en", "(en)"))
        return any(w in n for w in ("handbuch", "anleitung", "deutsch", "german", "_de", "(de)"))
    for name in sorted(kandidaten, key=lambda n: not passt(n)):
        try:
            if seiten_anzahl(ordner, name):
                return name
        except Exception:
            pass
    return None
