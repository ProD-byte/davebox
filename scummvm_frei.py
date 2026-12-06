"""Die Freeware-Spiele von scummvm.org als zweite Download-Quelle.

Die Hersteller dieser Spiele (Beneath a Steel Sky, Flight of the Amazon Queen,
Lure of the Temptress, DreamWeb ...) haben sie verschenkt; scummvm.org bietet
sie mit Erlaubnis zum Download an. Die Liste kommt von
https://www.scummvm.org/games/ und wird einen Tag lang zwischengespeichert.

IDs in der Dave Box: "svfrei-<spiel>", z.B. "svfrei-sky".
"""
import html
import json
import re
import time
from pathlib import Path
from urllib.parse import quote, unquote

SEITE = "https://www.scummvm.org/games/"
PRAEFIX = "svfrei-"
DOWNLOAD = "https://downloads.scummvm.org/frs/extras/"

_EINTRAG = re.compile(r'<div class="subhead" id="games-([\w-]+):([\w-]+)">([^<]+)</div>(.*?)(?=<div class="subhead"|\Z)', re.S)
_DATEI = re.compile(r'<a href="(https://downloads\.scummvm\.org/frs/extras/[^"]+)">([^<]+)</a>\s*'
                    r'<span class="download-extras">\(([\d.]+) (B|KiB|MiB|GiB) \.(\w+)', re.S)
_EINHEIT = {"B": 1, "KiB": 1024, "MiB": 1024 ** 2, "GiB": 1024 ** 3}

# Jahr der Erstveroeffentlichung (fuer Anzeige und Handbuch-Suche)
JAHRE = {"sky": "1994", "sword25": "2009", "drascula": "1996", "dreamweb": "1994", "queen": "1992",
         "got": "1993", "griffon": "2005", "lure": "1992", "hires1": "1980", "nippon": "1992",
         "sfinx": "1994", "soltys": "1995", "helga": "2010", "wage": "1987"}


def _sprache(text, datei):
    t, d = text.lower(), datei.lower()
    if "german" in t or "deutsch" in t or re.search(r"(^|[-_])(de|ger)([-_.]|$)", d):
        return "de"
    if "english" in t:
        return "en"
    for code, wort in (("fr", "french"), ("it", "italian"), ("es", "spanish"), ("he", "hebrew"), ("pl", "polish"), ("ru", "russian")):
        if wort in t or re.search(rf"(^|[-_]){code}([-_.]|$)", d):
            return code
    return "en"


def _art(text, datei):
    t, d = text.lower(), datei.lower()
    if re.search(r"manual|handbuch|booklet|guide", t + " " + d):
        return "handbuch"
    if re.search(r"audio|music|soundtrack|translation|addon|patch", t) or not d.endswith((".zip", ".7z", ".rar")):
        return "zusatz"
    return "spiel"


def parsen(text):
    spiele = {}
    for _engine, kurz, titel, rest in _EINTRAG.findall(text):
        dateien = []
        for url, name, zahl, einheit, _endung in _DATEI.findall(rest):
            datei = unquote(url.rsplit("/", 1)[1])
            name = html.unescape(name).strip()
            dateien.append({"name": datei, "anzeige": name, "url": url, "groesse": int(float(zahl) * _EINHEIT[einheit]),
                            "sprache": _sprache(name, datei), "art": _art(name, datei)})
        if any(d["art"] == "spiel" for d in dateien):
            spiele[kurz] = {"id": PRAEFIX + kurz, "kurz": kurz, "titel": html.unescape(titel).strip(),
                            "jahr": JAHRE.get(kurz, ""), "dateien": dateien}
    return spiele


def katalog(hole, cache):
    """-> {kurz: spiel}. hole(url) liefert Bytes; cache ist eine JSON-Datei."""
    cache = Path(cache)
    if cache.exists() and time.time() - cache.stat().st_mtime < 86400:
        try:
            return json.loads(cache.read_text(encoding="utf-8"))
        except Exception:
            pass
    try:
        spiele = parsen(hole(SEITE).decode("utf-8", "replace"))
    except Exception:
        if cache.exists():                     # offline: alte Liste nehmen
            return json.loads(cache.read_text(encoding="utf-8"))
        raise
    if spiele:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(spiele, ensure_ascii=False, indent=1), encoding="utf-8")
    return spiele


def suche(spiele, text):
    woerter = [w for w in re.split(r"\s+", (text or "").lower()) if w]
    treffer = [s for s in spiele.values() if all(w in s["titel"].lower() for w in woerter)]
    treffer.sort(key=lambda s: s["titel"].lower())
    return treffer


def _rang(d):
    """Deutsch zuerst, dann Englisch; CD-/Sprachausgabe vor Disketten-Fassung."""
    sprache = {"de": 0, "en": 1}.get(d["sprache"], 2)
    text = (d["anzeige"] + " " + d["name"]).lower()
    cd = 0 if re.search(r"\bcd\b|talkie|-cd-", text) else 1
    andere = 1 if re.search(r"amiga|\bmac\b|linux|disk images|alternative|beta", text) else 0
    return (sprache, andere, cd, -d["groesse"])


def dateien(spiel):
    """Im Format von archiv_dateien: {titel, dateien, handbuecher, sonstige}."""
    spiele_d = [d for d in spiel["dateien"] if d["art"] != "handbuch"]
    spiele_d.sort(key=lambda d: (d["art"] != "spiel",) + _rang(d))
    liste = []
    def kurz(text):   # "Flight of the Amazon Queen - Freeware CD Version (German)" -> "Freeware CD Version (German)"
        return text[len(spiel["titel"]) + 3:] if text.startswith(spiel["titel"] + " - ") else text

    for d in spiele_d:
        liste.append({"name": d["name"], "anzeige": kurz(d["anzeige"]), "groesse": d["groesse"], "original": True,
                      "hinweis": "zusatz" if d["art"] == "zusatz" else ("deutsch" if d["sprache"] == "de" else "")})
    hb = [d for d in spiel["dateien"] if d["art"] == "handbuch"]
    # bei mehreren Fassungen (hochaufloesend/klein) nur die kleinere
    if len(hb) > 1 and any("lores" in d["name"].lower() for d in hb):
        hb = [d for d in hb if "highres" not in d["name"].lower()]
    handbuecher = [{"name": d["name"], "anzeige": d["anzeige"], "groesse": d["groesse"], "original": True} for d in hb]
    # Vorauswahl: die beste Fassung; ist die deutsche nur ein Sprachpaket, kommt es dazu
    vorauswahl = [liste[0]["name"]] if liste else []
    if liste and liste[0]["hinweis"] != "deutsch":
        de = [d for d in spiele_d if d["art"] == "zusatz" and d["sprache"] == "de"]
        if de:
            vorauswahl.append(sorted(de, key=lambda d: d["name"])[-1]["name"])   # neueste Fassung
    titel = spiel["titel"] + (f" ({spiel['jahr']})" if spiel.get("jahr") else "")
    return {"id": spiel["id"], "titel": titel, "dateien": liste, "handbuecher": handbuecher, "sonstige": [],
            "vorauswahl": vorauswahl, "quelle": "scummvm"}


def url(spiel, name):
    """Download-Adresse einer Datei – nur, was wirklich im Katalog steht."""
    for d in spiel["dateien"]:
        if d["name"] == name:
            if not d["url"].startswith(DOWNLOAD):
                break
            return DOWNLOAD + quote(unquote(d["url"][len(DOWNLOAD):]))
    raise RuntimeError(f"„{name}“ gibt es bei scummvm.org nicht.")
