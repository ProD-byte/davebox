"""Dave Box – Komplettloesungen fuer Point-and-Click-Adventures.

Alte Adventures haben oft Raetsel, an denen man ohne Hilfe nicht weiterkommt. Die Dave Box sucht deshalb zu
jedem Adventure (Art „Abenteuer“ oder ScummVM-Spiel) eine Komplettloesung auf Archive.org – dort liegen
Loesungshefte aus Spielezeitschriften (ASM, Hint Shop …), offizielle „Hint Books“ und Text-Loesungen.
Bevorzugt in der Sprache der Box, sonst in der anderen. Die Loesung landet bei den Handbuechern des Spiels
(auch im Pause-Menue im Spiel) als „Komplettlösung (Deutsch) – <Titel>“.

Streng beim Zuordnen: Alle Woerter des Spielnamens muessen im Titel stehen, Fortsetzungsnummern muessen
passen („Monkey Island 2“ ist nicht „Monkey Island“).
"""
import json
import re
import urllib.parse

WORTE = ("lösung", "loesung", "losung", "komplettlösung", "komplettloesung", "lösungsbuch", "lösungsheft",
         "walkthrough", "solution", "solutions", "hints", "hint", "hintbook", "tipps", "cluebook")
WORT = re.compile(r"\b(komplett)?(l[öo]e?sung\w*|walkthrough|solutions?|hint\s?books?|hintbook|hints|tipps|cluebook)\b", re.I)
DEUTSCH = re.compile(r"\b(komplett)?l[öo]e?sung|\btipps\b|\bdeutsch|\bgerman\b|\(de\)|\[de\]", re.I)
ENDUNGEN_TEXT = (".pdf", ".txt", ".doc", ".rtf", ".htm", ".html")
ENDUNGEN_ARCHIV = (".zip", ".7z", ".rar")
MAX = 120_000_000
NICHT = re.compile(r"werbung|advert|reader 64|\bc64\b|commodore|\bamiga\b|\b(ital|italian|italiano|fran[cç]ais|"
                   r"french|spanish|espa[nñ]ol|polski|russian)\b", re.I)
FUELL = {"the", "der", "die", "das", "of", "and", "und", "a", "an", "von", "im", "in", "dos", "pc"}


def ist_adventure(s):
    return s.get("engine") == "scummvm" or s.get("genre") == "Abenteuer"


def _sprache(titel, sprache_feld):
    sp = (sprache_feld[0] if isinstance(sprache_feld, list) and sprache_feld else sprache_feld) or ""
    sp = str(sp).lower()
    if sp.startswith(("ger", "deu", "de")):
        return "de"
    if sp.startswith(("eng", "en")):
        return "en"
    return "de" if DEUTSCH.search(titel or "") else "en"


def passt(normal, zahlen, titel, cover_normal, cover_zahlen):
    """Gehoert der Archive.org-Titel zu diesem Spiel (normal = cover_normal(Spielname))?"""
    if not WORT.search(titel):
        return False
    t = cover_normal(titel)
    woerter = [w for w in normal.split() if w not in FUELL]
    if not woerter or not set(woerter) <= set(t.split()):
        return False
    tz = cover_zahlen(t)
    if zahlen and not zahlen <= tz:                   # "Baphomets Fluch 2" braucht eine 2 im Titel
        return False
    if not zahlen and re.search(r"\b" + re.escape(normal) + r" ([2-9])\b", t):
        return False                                 # "Monkey Island 2 …" ist nicht "Monkey Island"
    if NICHT.search(titel):
        return False                                 # Werbung, C64-Programme, Loesungen in fremden Sprachen
    if len(woerter) < 3:
        # kurzer Name: er muss als Ganzes dastehen, danach nur Loesungswort, Zahl oder Jahr –
        # sonst ist es ein anderer Teil ("Broken Sword: The Sleeping Dragon …" ist nicht "Broken Sword")
        rest = re.sub(r"^((komplett)?l[oe]+sung\w*|hint ?books?|hints|walkthrough|solution) ", "", t)
        if not rest.startswith(normal):
            return False
        weiter = rest[len(normal):].split()
        if weiter and not (WORT.search(weiter[0]) or
                           re.fullmatch(r"\d+|komplett\w*|und|dos|pc|plus|cd", weiter[0])):
            return False
    return True


def suchen(namen, hole, cover_normal, cover_zahlen, sprache="de", ohne=()):
    """namen: Suchnamen (deutscher Name, Kurzform, englischer Titel …) -> Treffer, beste zuerst:
    [{"id", "titel", "sprache"}]"""
    treffer, gesehen = [], set(ohne)
    for name in namen:
        normal = cover_normal(name)
        if len(normal) < 3:
            continue
        zahlen = cover_zahlen(normal)
        such = re.sub(r'["()\[\]:]', " ", name).strip()
        q = f'title:("{such}") AND title:(' + " OR ".join(WORTE) + ' OR "hint book")'
        try:
            docs = json.loads(hole("https://archive.org/advancedsearch.php?" + urllib.parse.urlencode(
                [("q", q), ("rows", "25"), ("output", "json"), ("fl[]", "identifier"), ("fl[]", "title"),
                 ("fl[]", "language"), ("fl[]", "mediatype")])))["response"]["docs"]
        except Exception:
            raise
        for d in docs:
            titel = d.get("title") or ""
            titel = titel[0] if isinstance(titel, list) else titel
            if d["identifier"] in gesehen or d.get("mediatype") in ("movies", "audio", "image"):
                continue
            if passt(normal, zahlen, titel, cover_normal, cover_zahlen):
                gesehen.add(d["identifier"])
                treffer.append({"id": d["identifier"], "titel": titel, "sprache": _sprache(titel, d.get("language"))})
    treffer.sort(key=lambda t: t["sprache"] != sprache)
    return treffer


def dateien(aid, hole):
    """Die Loesungs-Dateien eines Archive.org-Eintrags: [(name, groesse)] – eine PDF (das Original, nicht die
    automatische Textfassung), sonst Texte/HTML, sonst ein kleines Archiv."""
    meta = json.loads(hole(f"https://archive.org/metadata/{urllib.parse.quote(aid)}"))
    orig = [(f.get("name", ""), int(f.get("size") or 0)) for f in meta.get("files", [])
            if f.get("source") == "original" and 0 < int(f.get("size") or 0) < MAX and "/__" not in f.get("name", "")
            and not NICHT.search(f.get("name", ""))]
    pdf = [x for x in orig if x[0].lower().endswith(".pdf") and not x[0].lower().endswith("_text.pdf")]
    if pdf:
        # mehrere PDFs (Handbuch + Loesung + Karten …): die mit Loesungswort im Namen, sonst die groesste
        return sorted(pdf, key=lambda x: (not WORT.search(x[0].replace("_", " ")), -x[1]))[:1]
    text = [x for x in orig if x[0].lower().endswith(ENDUNGEN_TEXT)]
    if text:
        return text[:6]
    archiv = [x for x in orig if x[0].lower().endswith(ENDUNGEN_ARCHIV) and x[1] < 40_000_000]
    return archiv[:1]


def anzeige_name(treffer):
    """Dateiname fuer die Handbuch-Liste: "Komplettlösung (Deutsch) – ASM Special 17"."""
    titel = re.sub(r"[\\/:*?\"<>|]+", " ", treffer["titel"])
    titel = re.sub(r"\s+", " ", titel).strip()[:80]
    sp = "Deutsch" if treffer["sprache"] == "de" else "Englisch"
    return f"Komplettlösung ({sp}) – {titel}"


# ---------------------------------------------------------------- adventures-kompakt.de (deutsche Web-Loesungen)
# Uebersicht aller Loesungen (laut robots.txt erlaubt), je Spiel eine Seite mit dem Text in <div class="inhalt">.
# Die Box holt nur die Loesung zu einem eigenen Spiel, einmal, und legt sie mit Quellenangabe beim Spiel ab.
AK_BASIS = "https://www.adventures-kompakt.de"
AK_LISTE = AK_BASIS + "/web-loesungen/loesungen-uebersicht.html"
ERLAUBT = {"h1", "h2", "h3", "h4", "p", "br", "ul", "ol", "li", "b", "strong", "i", "em", "u", "table", "tr", "td",
           "th", "thead", "tbody", "hr", "blockquote", "pre", "span", "div", "sup", "sub"}


def ak_liste(hole):
    """[(name, url)] aller Loesungen auf adventures-kompakt.de"""
    import html as h
    seite = hole(AK_LISTE).decode("utf-8", "replace")
    aus, gesehen = [], set()
    for href, text in re.findall(r'href="([^"]*/web-loesungen/[^"]+\.html)"[^>]*>\s*([^<]{2,100}?)\s*<', seite):
        if "uebersicht" in href:
            continue
        url = href if href.startswith("http") else AK_BASIS + href
        if url not in gesehen:
            gesehen.add(url)
            aus.append((h.unescape(text).strip(), url))
    return aus


def ak_finden(namen, liste, cover_normal, cover_zahlen):
    """Passende Loesungsseite zu einem Spiel -> (name, url) oder None.
    Linktexte sind kurz ("Monkey Island 1", "Baphomets Fluch 2"), die Adresse etwas laenger
    ("loesung-the-secret-of-monkey-island-1") – beides wird verglichen."""
    def ohne_eins(n):
        return re.sub(r" 1$", "", n)
    for name in namen:
        normal = cover_normal(name)
        if len(normal) < 3:
            continue
        zahlen = cover_zahlen(normal)
        woerter = [w for w in normal.split() if w not in FUELL]
        for text, url in liste:
            t = cover_normal(text)
            if ohne_eins(t) == ohne_eins(normal):
                return text, url
        if len(woerter) >= 3:
            for text, url in liste:
                slug = cover_normal(url.rsplit("/", 1)[-1].replace(".html", "").replace("-", " "))
                alle = set(slug.split()) | set(cover_normal(text).split())
                if set(woerter) <= alle and zahlen <= cover_zahlen(" ".join(alle)):
                    return text, url
    return None


def _div_ab(t, j):
    tiefe = 0
    for m in re.finditer(r"(?i)<div\b|</div\s*>", t[j:]):
        tiefe += 1 if m.group(0).lower().startswith("<div") else -1
        if tiefe == 0:
            return t[j:j + m.end()]
    return t[j:]


def bereinigen(roh):
    """Nur einfache Text-Tags ohne Attribute (keine Skripte, Bilder, Links, Formulare)."""
    roh = re.sub(r"(?is)<(script|style|form|iframe|object|noscript)[^>]*>.*?</\1\s*>", "", roh)
    roh = re.sub(r"(?s)<!--.*?-->", "", roh)

    def tag(m):
        zu, name = m.group(1), m.group(2).lower()
        if name not in ERLAUBT:
            return " "
        return f"<{zu}{name}>" if name != "br" else "<br>"
    return re.sub(r"<(/?)([a-zA-Z][a-zA-Z0-9]*)\b[^>]*>", tag, roh)


def ak_holen(url, titel, hole):
    """Loesungsseite laden -> fertige, eigenstaendige HTML-Seite (mit Quellenangabe) oder None."""
    import html as h
    seite = hole(url).decode("utf-8", "replace")
    m = re.search(r'<div[^>]*class\s*=\s*"inhalt"', seite)
    if not m:
        return None
    inhalt = bereinigen(_div_ab(seite, m.start()))
    if len(re.sub(r"<[^>]+>|\s+", "", inhalt)) < 300:
        return None                                   # zu wenig Text: keine echte Loesung
    kopf = re.search(r"<h1[^>]*>(.*?)</h1>", seite, re.S)
    ueberschrift = h.escape(h.unescape(re.sub(r"<[^>]+>", "", kopf.group(1))).strip()) if kopf else h.escape(titel)
    return f"""<!DOCTYPE html>
<html lang="de"><head><meta charset="utf-8"><title>{ueberschrift}</title>
<style>body{{font:18px/1.5 sans-serif;max-width:52em;margin:1em auto;padding:0 1em;color:#222;background:#fffdf6}}
h1{{font-size:1.5em}}h2{{font-size:1.25em;margin-top:1.4em;border-bottom:1px solid #ddd}}
.quelle{{margin-top:2em;padding-top:.6em;border-top:1px solid #ccc;font-size:.85em;color:#666}}</style></head>
<body><h1>{ueberschrift}</h1>
{inhalt}
<p class="quelle">Quelle: adventures-kompakt.de – {h.escape(url)}<br>
Die Lösung gehört ihren Autoren. Die Dave Box hat sie nur für dich zum Nachlesen geholt.</p>
</body></html>
"""
