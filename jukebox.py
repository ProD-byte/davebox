"""Dave Box – DOS-Musik-Player („Jukebox“): Spielemusik aus drei Quellen.

 - internet: MS-DOS-Soundtracks von Zophar's Domain (zophar.net/music/ms-dos) – die Seite bietet die
   Stuecke als MP3 zum Anhoeren an; abgespielt wird direkt von dort (nichts wird gespeichert).
 - spiele:   Musik der eigenen Spiele: Audio-Spuren der CD-Abbilder (soundtrack.py) und Musikdateien
             (MP3/OGG/FLAC/WAV ab 400 KB) in den Ordnern installierter Spiele
 - eigen:    eigene Musik im Ordner <Daten>/musik (Unterordner = Alben)
"""
import html
import json
import re
import time
from pathlib import Path
from urllib.parse import quote, unquote

ZOPHAR = "https://www.zophar.net"
MUSIK = (".mp3", ".ogg", ".flac", ".wav", ".opus", ".m4a")
MIN_GROESSE = 400_000                 # kleinere WAVs sind meist Geraeusche, keine Musik
TYPEN = {".mp3": "audio/mpeg", ".ogg": "audio/ogg", ".opus": "audio/ogg", ".flac": "audio/flac",
         ".wav": "audio/wav", ".m4a": "audio/mp4"}


def _name(dateiname):
    """'01_Intro (Adlib).mp3' -> 'Intro (Adlib)'"""
    n = Path(unquote(dateiname)).stem
    n = re.sub(r"^\s*\d{1,3}\s*[-_.)]\s*", "", n).replace("_", " ")
    return n.strip() or Path(dateiname).stem


# ---------------------------------------------------------------- Internet (Zophar)
def _text(roh):
    """Zophar liefert teils Windows-1252 (Frédéric) statt UTF-8."""
    try:
        return roh.decode("utf-8")
    except UnicodeDecodeError:
        return roh.decode("cp1252", "replace")


def _cache(datei, alter, holen):
    datei = Path(datei)
    if datei.exists() and time.time() - datei.stat().st_mtime < alter:
        try:
            return json.loads(datei.read_text(encoding="utf-8"))
        except Exception:
            pass
    try:
        wert = holen()
    except Exception:
        if datei.exists():
            return json.loads(datei.read_text(encoding="utf-8"))
        raise
    datei.parent.mkdir(parents=True, exist_ok=True)
    datei.write_text(json.dumps(wert, ensure_ascii=False), encoding="utf-8")
    return wert


def internet_alben(hole, cache_ordner):
    def holen():
        t = _text(hole(f"{ZOPHAR}/music/ms-dos"))
        alben = {}
        for slug, titel in re.findall(r'href="/music/ms-dos/([a-z0-9-]+)"[^>]*>([^<]{2,120})</a>', t):
            alben.setdefault(slug, html.unescape(titel).strip())
        if len(alben) < 10:
            raise RuntimeError("Zophar-Liste leer")
        return [{"id": k, "name": v} for k, v in sorted(alben.items(), key=lambda x: x[1].lower())]
    return _cache(Path(cache_ordner) / "zophar_dos.json", 7 * 86400, holen)


def internet_album(hole, cache_ordner, slug):
    if not re.fullmatch(r"[a-z0-9-]{1,120}", slug or ""):
        raise ValueError("Unbekanntes Album.")

    def holen():
        t = _text(hole(f"{ZOPHAR}/music/ms-dos/{slug}"))
        info = t[t.find('id="music_info"'):][:3000]
        titel = re.search(r"<h2[^>]*>(.*?)</h2>", info, re.S)
        fakten = {html.unescape(k).strip(": "): re.sub(r"<[^>]+>", "", html.unescape(v)).strip()
                  for k, v in re.findall(r'class="infoname">(.*?)</span>\s*<span class="infodata">(.*?)</span></p>', info, re.S)}
        cover = t[t.find('id="music_cover"'):][:1500]
        bild = re.search(r'<img[^>]+src="([^"]+)"', cover)
        bild = bild and (bild.group(1) if bild.group(1).startswith("http") else ZOPHAR + bild.group(1))
        spuren, gesehen = [], set()
        for u in re.findall(r'href="(https://fi\.zophar\.net/soundfiles/ms-dos/[^"]+\.mp3)"', t, re.I):
            if u not in gesehen:
                gesehen.add(u)
                spuren.append({"name": _name(u.rsplit("/", 1)[1]), "url": u})
        return {"name": re.sub(r"<[^>]+>", "", html.unescape(titel.group(1))).strip() if titel else slug,
                "bild": bild or None, "spuren": spuren,
                "unter": " · ".join(x for x in (fakten.get("Publisher"), fakten.get("Composer")) if x),
                "quelle": f"{ZOPHAR}/music/ms-dos/{slug}"}
    return _cache(Path(cache_ordner) / "zophar" / f"{slug}.json", 7 * 86400, holen)


# ---------------------------------------------------------------- Dateien auf der Box
def musik_dateien(ordner, rekursiv=True, mindest=MIN_GROESSE):
    ordner = Path(ordner)
    if not ordner.is_dir():
        return []
    gen = ordner.rglob("*") if rekursiv else ordner.iterdir()
    aus = []
    for p in gen:
        try:
            if p.is_file() and p.suffix.lower() in MUSIK and p.stat().st_size >= mindest:
                aus.append(p)
        except OSError:
            pass
    return sorted(aus, key=lambda p: str(p).lower())


def eigene_alben(musik_ordner):
    """Unterordner von <Daten>/musik = Alben; Dateien direkt darin = Album "Meine Musik"."""
    m = Path(musik_ordner)
    alben = []
    if musik_dateien(m, rekursiv=False, mindest=1):
        alben.append({"id": ".", "name": "Meine Musik"})
    if m.is_dir():
        for o in sorted((x for x in m.iterdir() if x.is_dir()), key=lambda x: x.name.lower()):
            if musik_dateien(o, mindest=1):
                alben.append({"id": o.name, "name": o.name})
    return alben


def eigenes_album(musik_ordner, aid):
    m = Path(musik_ordner).resolve()
    o = (m / aid).resolve() if aid != "." else m
    if o != m and m not in o.parents:
        raise ValueError("Unbekanntes Album.")
    dateien = musik_dateien(o, rekursiv=aid != ".", mindest=1)
    return {"name": "Meine Musik" if aid == "." else o.name,
            "spuren": [{"name": _name(p.name), "rel": str(p.relative_to(m)).replace("\\", "/")} for p in dateien]}


def sicherer_pfad(basis, rel):
    """rel unterhalb von basis -> Path, sonst None."""
    basis = Path(basis).resolve()
    p = (basis / rel).resolve()
    return p if (basis in p.parents and p.is_file() and p.suffix.lower() in MUSIK) else None


def senden(handler, pfad):
    """Datei mit HTTP-Range an den Browser (zum Springen im Stueck)."""
    pfad = Path(pfad)
    gesamt = pfad.stat().st_size
    von, bis = 0, gesamt - 1
    m = re.match(r"bytes=(\d*)-(\d*)", handler.headers.get("Range") or "")
    teil = bool(m and (m.group(1) or m.group(2)))
    if teil:
        if m.group(1):
            von = int(m.group(1))
            bis = min(int(m.group(2)), gesamt - 1) if m.group(2) else gesamt - 1
        else:
            von = max(0, gesamt - int(m.group(2)))
        if von > bis or von >= gesamt:
            handler.send_response(416)
            handler.send_header("Content-Range", f"bytes */{gesamt}")
            handler.end_headers()
            return
    handler.send_response(206 if teil else 200)
    handler.send_header("Content-Type", TYPEN.get(pfad.suffix.lower(), "application/octet-stream"))
    handler.send_header("Accept-Ranges", "bytes")
    handler.send_header("Content-Length", str(bis - von + 1))
    if teil:
        handler.send_header("Content-Range", f"bytes {von}-{bis}/{gesamt}")
    handler.end_headers()
    with open(pfad, "rb") as f:
        f.seek(von)
        rest = bis - von + 1
        try:
            while rest > 0:
                stueck = f.read(min(256 * 1024, rest))
                if not stueck:
                    break
                handler.wfile.write(stueck)
                rest -= len(stueck)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass


def datei_url(quelle, aid, rel):
    return f"/api/jukebox/datei?quelle={quote(quelle)}&id={quote(aid)}&pfad={quote(rel)}"


# ---------------------------------------------------------------- Archive.org
ARCHIV_GRUND = ('mediatype:audio AND title:(soundtrack OR OST OR "music pack" OR "game music" OR midi OR music) '
                'AND NOT title:(podcast OR "pixelated audio" OR zonacast OR "legacy music hour" OR "era dos mortos" '
                'OR "sexo na" OR "dos puertas")')
ARCHIV_DOS = ('(subject:(dos OR "ms-dos" OR msdos OR adlib OR "sound blaster" OR "mt-32" OR "pc game" OR "sc-55") '
              'OR title:("ms-dos" OR adlib OR "sound blaster" OR "mt-32" OR "sc-55" OR roland))')
ARCHIV_FORMATE = ("VBR MP3", "MP3", "128Kbps MP3", "64Kbps MP3", "Ogg Vorbis", "Flac")


def archiv_alben(hole, suche=""):
    """Alben auf Archive.org: ohne Suche eine Auswahl von DOS-/PC-Soundtracks, mit Suche frei."""
    import urllib.parse
    woerter = [re.sub(r'[\\"()*:]', "", w) for w in (suche or "").split()][:6]
    woerter = [w for w in woerter if w]
    q = ARCHIV_GRUND + " AND " + (" AND ".join(f"title:({w}*)" if len(w) > 2 else f"title:({w})" for w in woerter)
                                  if woerter else ARCHIV_DOS)
    url = "https://archive.org/advancedsearch.php?" + urllib.parse.urlencode(
        {"q": q, "fl[]": "identifier", "rows": "120", "output": "json", "sort[]": "downloads desc"}) + "&fl[]=title"
    d = json.loads(hole(url))["response"]["docs"]
    return [{"id": x["identifier"], "name": re.sub(r"\s+", " ", str(x.get("title") or x["identifier"]))[:120]} for x in d]


def archiv_album(hole, aid):
    from urllib.parse import quote as q
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,120}", aid or ""):
        raise ValueError("Unbekanntes Album.")
    m = json.loads(hole(f"https://archive.org/metadata/{aid}"))
    dateien = m.get("files") or []
    for fmt in ARCHIV_FORMATE:                      # ein Format fuer alle Titel (MP3 bevorzugt)
        wahl = [f for f in dateien if f.get("format") == fmt]
        if wahl:
            break
    else:
        wahl = []

    def nummer(f):
        t = re.match(r"\d+", str(f.get("track") or ""))
        return (int(t.group()) if t else 9999, f["name"].lower())
    wahl.sort(key=nummer)
    md = m.get("metadata") or {}
    kuenstler = md.get("creator")
    kuenstler = ", ".join(kuenstler) if isinstance(kuenstler, list) else (kuenstler or "")
    titel = md.get("title")
    titel = titel[0] if isinstance(titel, list) else titel
    return {"name": titel or aid, "unter": kuenstler, "bild": f"https://archive.org/services/img/{aid}",
            "quelle": f"https://archive.org/details/{aid}",
            "spuren": [{"name": re.sub(r"^\s*\d{1,3}\s*[-_.)]?\s*", "", str(f.get("title") or "")).strip() or _name(f["name"]),
                        "url": f"https://archive.org/download/{q(aid)}/{q(f['name'])}"} for f in wahl[:300]]}


# ---------------------------------------------------------------- Internet-Musik durchreichen
# Der Browser gibt die Klangdaten fuer die Visualisierung (Web Audio) nur frei, wenn die Musik von der
# eigenen Seite kommt oder der fremde Server es erlaubt (CORS). Deshalb laufen Zophar- und Archive-Stuecke
# ueber den Dave-Box-Server. Nur diese Seiten, nur https – kein offener Proxy.
STROM_ERLAUBT = re.compile(r"^(fi\.zophar\.net|www\.zophar\.net|archive\.org|[a-z0-9-]+\.(us\.|ca\.|eu\.)?archive\.org)$")


def strom_erlaubt(url):
    from urllib.parse import urlsplit
    try:
        u = urlsplit(url)
    except ValueError:
        return False
    return u.scheme == "https" and bool(STROM_ERLAUBT.match(u.hostname or ""))


def strom_url(url):
    return "/api/jukebox/strom?url=" + quote(url, safe="")


def strom(handler, url, kennung="DaveBox-Musik"):
    """Stueck von einer erlaubten Seite holen und mit Range an den Browser weitergeben."""
    import urllib.error
    import urllib.request
    if not strom_erlaubt(url):
        handler.send_response(403)
        handler.end_headers()
        return
    kopf = {"User-Agent": kennung}
    if handler.headers.get("Range"):
        kopf["Range"] = handler.headers["Range"]
    try:
        r = urllib.request.urlopen(urllib.request.Request(url, headers=kopf), timeout=30)
    except urllib.error.HTTPError as e:
        r = e
    except Exception:
        handler.send_response(502)
        handler.end_headers()
        return
    try:
        if not strom_erlaubt(r.geturl()):           # Weiterleitung woandershin: nicht mitmachen
            handler.send_response(403)
            handler.end_headers()
            return
        handler.send_response(r.status)
        for k in ("Content-Type", "Content-Length", "Content-Range", "Accept-Ranges"):
            if r.headers.get(k):
                handler.send_header(k, r.headers[k])
        handler.end_headers()
        if handler.command == "HEAD":
            return
        while True:
            stueck = r.read(64 * 1024)
            if not stueck:
                break
            handler.wfile.write(stueck)
    except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, TimeoutError, OSError):
        pass
    finally:
        r.close()
