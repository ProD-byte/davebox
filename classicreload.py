"""ClassicReload (classicreload.com) als Quelle fuer die Info-Seite eines Spiels:
Bildschirmfoto, Cover und ein (englischer) Beschreibungstext.

Gefunden wird ein Spiel ueber die Sitemap der Seite (eine Abfrage fuer alle ~7500 Seiten,
eine Woche zwischengespeichert) – die Suche der Seite ist laut robots.txt gesperrt und
wird nicht benutzt. Spielseiten heissen /<name>.html; DOS-Spiele ohne Vorsilbe oder mit
"dos-"/"dosx-", Windows 3.x mit "win3x-". Andere Plattformen (genesis-, c64-, amiga- ...)
bleiben aussen vor.
"""
import html
import json
import re
import time
from pathlib import Path

SEITE = "https://classicreload.com"
VORSILBEN = ("", "dos-", "dosx-", "win3x-")
FREMD = re.compile(r"^(genesis|c64|zx|cpc|apple2|colecovision|sms|mac|atari|a8b|amiga|nes|snes|gb|gbc|gba|"
                   r"arcade|msx|ti99|intellivision|vic20|bbc|coco|pce|ngp|lynx|n64|psx|sega|gg|vb|wsc|"
                   r"jaguar|3do|odyssey|vectrex|channelf|astrocade|pet|oric|dragon|tandy)-")


def _slug(name):
    n = (name or "").lower().replace("&", " and ").replace("'", "").replace("’", "")
    return re.sub(r"[^a-z0-9]+", "-", n).strip("-")


def sitemap(hole, cache):
    """-> Liste der Seitennamen ohne .html (nur DOS/Windows-3.x-Kandidaten)."""
    cache = Path(cache)
    if cache.exists() and time.time() - cache.stat().st_mtime < 7 * 86400:
        try:
            return json.loads(cache.read_text(encoding="utf-8"))
        except Exception:
            pass
    try:
        text = hole(f"{SEITE}/sitemap.xml").decode("utf-8", "replace")
    except Exception:
        if cache.exists():
            return json.loads(cache.read_text(encoding="utf-8"))
        raise
    namen = sorted({m for m in re.findall(r"<loc>https://classicreload\.com/([a-z0-9-]+)\.html</loc>", text)
                    if not FREMD.match(m)})
    if namen:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(namen), encoding="utf-8")
    return namen


def finden(namen, seiten):
    """Bester Seitenname fuer einen der Spielnamen (genau, sonst Anfang) oder None."""
    menge = set(seiten)
    for name in namen:
        s = _slug(name)
        if len(s) < 2:
            continue
        for v in VORSILBEN:
            if v + s in menge:
                return v + s
    # "Dune II" -> "dune-ii-the-battle-for-arrakis": Seitenname beginnt mit dem Spielnamen
    for name in namen:
        s = _slug(name)
        if len(s) < 4:
            continue
        treffer = [x for x in seiten if any(x == v + s or x.startswith(v + s + "-") for v in VORSILBEN)
                   and not re.search(r"-(demo|mod|xmas|editor|level|levels|pack)\b", x[len(s):])]
        if treffer:
            return min(treffer, key=len)
    return None


def _text(roh):
    roh = re.sub(r"<(script|style)\b.*?</\1>", " ", roh, flags=re.S)
    roh = re.sub(r"<br\s*/?>", "\n", roh)
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", roh))).strip()


def seite(hole, name):
    """Spielseite lesen -> {titel, plattform, jahr, bild, cover, text, url} (Bild-Adressen absolut)."""
    url = f"{SEITE}/{name}.html"
    t = hole(url).decode("utf-8", "replace")
    titel = re.search(r'<h1 class="game-title">(.*?)</h1>', t, re.S)
    plattform = re.findall(r'<a href="/platform/([^"]+)">', t)
    jahr = re.search(r'class="fact-year"[^>]*>(\d{4})<', t)
    bild = re.search(r'<img class="play-cover" src="([^"]+)"', t)
    cover = re.search(r'field-additional-game-images.*?<img[^>]+src="([^"]+)"', t, re.S)
    absatz = []
    teil = re.search(r'field-name-field-game-description.*?<div class="field-items">(.*?)</section>', t, re.S)
    if teil:
        for p in re.findall(r"<p\b[^>]*>(.*?)</p>", teil.group(1), re.S):
            p = _text(p)
            if len(p) > 40:
                absatz.append(p)
            if sum(map(len, absatz)) > 1800:
                break
    # ganzer Artikel fuer die Seite "Mehr Infos": Ueberschriften ("## "), Aufzaehlungen ("• ") und Absaetze
    artikel = []
    if teil:
        for tag, inhalt in re.findall(r"<(h[1-4]|p|li)\b[^>]*>(.*?)</\1>", teil.group(1), re.S):
            x = _text(inhalt)
            if len(x) < 3:
                continue
            artikel.append(("## " + x) if tag.startswith("h") else ("• " + x) if tag == "li" else x)
            if sum(map(len, artikel)) > 12000:
                break
    absolut = lambda u: (SEITE + u if u.startswith("/") else u) if u else None
    # Cover als Vorschaubild ("styles/thumbnail/") -> Original-Groesse
    c = absolut(cover.group(1)) if cover else None
    if c:
        c = re.sub(r"/styles/[^/]+/public/", "/", c).split("?")[0]
    return {"titel": _text(titel.group(1)) if titel else name, "url": url,
            "plattform": [html.unescape(p).replace("%20", " ") for p in plattform[:1]],
            "jahr": jahr.group(1) if jahr else None, "bild": absolut(bild.group(1)) if bild else None,
            "cover": c, "text": "\n\n".join(absatz), "artikel": "\n\n".join(artikel)}
