"""MyAbandonware (myabandonware.com) als weitere Download-Quelle – nur DOS-Spiele.

Die Suche der Seite laeuft per JavaScript ueber einen Fremddienst; darum hat die Dave Box
einen eigenen Katalog aller DOS-Spiele (mya_dos.json, gebaut mit werkzeuge/mya_katalog.py aus
den oeffentlichen Listenseiten /browse/platform/dos/page/N/). Gesucht wird in diesem Katalog.

Die Dateien eines Spiels stehen auf seiner Seite /game/<slug> im Abschnitt "DOS version".
Ein Download-Link /download/<code> braucht die Sitzung (Cookie) der Spielseite und die
Spielseite als Herkunft; er leitet dann auf die eigentliche Datei weiter.

IDs in der Dave Box: "mya-<slug>", z.B. "mya-electroman-1ux".
"""
import html
import http.cookiejar
import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import unquote, urlparse

SEITE = "https://www.myabandonware.com"
PRAEFIX = "mya-"
KATALOG = Path(__file__).resolve().parent / "mya_dos.json"
KOPF = {"User-Agent": "DaveBox/0.1 (DOS-Spielkiste)"}

_KARTE = re.compile(r'<a href="/game/([\w-]+)" class="c-game-card__title">\s*(.*?)\s*</a>(.*?)(?=<div class="c-game-card c-game-card--|</main>|\Z)', re.S)
_JAHR = re.compile(r'c-game-card__date">\s*(\d{4})')
_BILD = re.compile(r'<img src="(/media/[^"]+)"')
_ABSCHNITT = re.compile(r'id="downloads_dos"(.*?)(?=id="downloads_|<template|</section>|\Z)', re.S)
_DATEI = re.compile(r'<div class="game-downloads__platform-title">(.*?)</div>\s*<a class="game-downloads__platform-download" '
                    r'href="/download/([\w-]+)"[^>]*data-file-size="(\d+)"(.*?)(?=<div class="game-downloads__platform o-col|\Z)', re.S)
_SPRACHE = re.compile(r'</?img[^>]*>\s*([^<]+?)\s*</div>')


def ist(aid):
    return (aid or "").startswith(PRAEFIX)


def slug(aid):
    s = (aid or "")[len(PRAEFIX):]
    if not re.fullmatch(r"[\w-]+", s):
        raise RuntimeError("Ungültiger Name.")
    return s


def liste_parsen(text):
    """Eine Listenseite -> [{slug, titel, jahr, bild}]."""
    spiele = []
    for s, titel, rest in _KARTE.findall(text):
        j = _JAHR.search(rest)
        b = _BILD.search(rest)
        spiele.append({"slug": s, "titel": html.unescape(re.sub(r"<[^>]+>", "", titel)).strip(),
                       "jahr": j.group(1) if j else "", "bild": b.group(1) if b else ""})
    return spiele


_katalog = (None, [])


def katalog():
    """Liste aus mya_dos.json; neu gelesen, wenn ein Update die Datei ersetzt hat."""
    global _katalog
    try:
        stand = KATALOG.stat().st_mtime
    except OSError:
        return []
    if _katalog[0] != stand:
        try:
            _katalog = (stand, json.loads(KATALOG.read_text(encoding="utf-8")))
        except Exception:
            return _katalog[1]
    return _katalog[1]


def _norm(t):
    return re.sub(r"[^a-z0-9 ]+", " ", (t or "").lower().replace("&", " and "))


def suche(text):
    woerter = _norm(text).split()
    treffer = []
    for s in katalog():
        t = " " + " ".join(_norm(s["titel"]).split()) + " "
        if all(f" {w}" in t for w in woerter):          # Wortanfang: "dune" findet Dune II, nicht "Fortune"
            genau = all(f" {w} " in t for w in woerter)
            treffer.append((not genau, len(s["titel"]), s["titel"].lower(), s))
    treffer.sort(key=lambda x: x[:3])
    return [x[3] for x in treffer]


def finde(aid):
    s = slug(aid)
    return next((x for x in katalog() if x["slug"] == s), None)


def _sitzung():
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def _seite(opener, s, timeout=20):
    req = urllib.request.Request(f"{SEITE}/game/{s}", headers=KOPF)
    with opener.open(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace"), r.geturl()


def dateien(aid):
    """Im Format von archiv_dateien: {titel, dateien, handbuecher, sonstige}.
    name ist "<code>.mya" (der echte Dateiname steht erst nach der Weiterleitung fest)."""
    s = slug(aid)
    text, _ = _seite(_sitzung(), s)
    eintrag = finde(aid) or {}
    t = re.search(r'<h1[^>]*>\s*(.*?)\s*</h1>', text, re.S)
    titel = html.unescape(re.sub(r"<[^>]+>", "", t.group(1))).strip() if t else eintrag.get("titel", s)
    abschnitt = _ABSCHNITT.search(text)
    liste = []
    for art, code, groesse, rest in _DATEI.findall(abschnitt.group(1) if abschnitt else ""):
        art = html.unescape(re.sub(r"<[^>]+>", "", art)).strip() or "Datei"
        sp = _SPRACHE.search(rest)
        sprache = html.unescape(sp.group(1)).strip() if sp else ""
        liste.append({"name": code + ".mya", "anzeige": art + (f" ({sprache})" if sprache else ""),
                      "groesse": int(groesse), "original": True,
                      "hinweis": "deutsch" if "german" in sprache.lower() or "deutsch" in sprache.lower() else ""})
    if not liste:
        raise RuntimeError(f"Bei MyAbandonware gibt es zu „{titel}“ keine DOS-Datei zum Laden.")
    # Spieldatei (nicht ISO/Patch/Extras) zuerst, deutsche Fassung vor anderen
    liste.sort(key=lambda d: (not d["anzeige"].lower().startswith("game file"), d["hinweis"] != "deutsch"))
    return {"titel": f"{titel} ({eintrag['jahr']})" if eintrag.get("jahr") else titel,
            "dateien": liste, "handbuecher": [], "sonstige": []}


def aufloesen(aid, name):
    """Datei-Adresse holen: Spielseite (Cookie), dann /download/<code> mit Herkunft -> Weiterleitung.
    -> (url, echter Dateiname)."""
    s = slug(aid)
    code = name[:-4] if name.endswith(".mya") else name
    if not re.fullmatch(r"[\w-]+", code):
        raise RuntimeError("Ungültiger Name.")
    dose = http.cookiejar.CookieJar()
    _, seite_url = _seite(urllib.request.build_opener(urllib.request.HTTPCookieProcessor(dose)), s)

    class _Halt(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None                              # Weiterleitung selbst auswerten

    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(dose), _Halt)
    req = urllib.request.Request(f"{SEITE}/download/{code}", headers=dict(KOPF, Referer=seite_url))
    ziel = None
    try:
        with op.open(req, timeout=20) as r:
            text = r.read().decode("utf-8", "replace")
            m = re.search(r"url='(https://[^']+)'", text)
            ziel = m.group(1) if m else None
    except urllib.error.HTTPError as e:
        if e.code in (301, 302, 303, 307, 308):
            ziel = e.headers.get("Location")
        else:
            raise
    if not ziel or "/game/" in ziel or not urlparse(ziel).hostname.endswith("myabandonware.com"):
        raise RuntimeError("MyAbandonware hat den Download nicht freigegeben. Bitte später noch einmal versuchen.")
    datei = unquote(urlparse(ziel).path.rsplit("/", 1)[-1]) or code + ".zip"
    datei = re.sub(r'[\\/:*?"<>|]', "_", datei)
    return ziel, datei


def bild_url(aid, gross=False):
    e = finde(aid)
    if not e or not e.get("bild"):
        return None
    b = e["bild"].replace("/thumbs/", "/") if gross else e["bild"]
    return SEITE + b


def katalog_bauen(hole, pause=1.0, melden=print):
    """Alle Seiten /browse/platform/dos/page/N/ lesen -> Liste (fuer werkzeuge/mya_katalog.py)."""
    spiele, gesehen, n = [], set(), 1
    while True:
        url = f"{SEITE}/browse/platform/dos/" + (f"page/{n}/" if n > 1 else "")
        text = hole(url).decode("utf-8", "replace")
        neu = [s for s in liste_parsen(text) if s["slug"] not in gesehen]
        if not neu:
            break
        for s in neu:
            gesehen.add(s["slug"])
        spiele += neu
        if n % 25 == 0:
            melden(f"Seite {n}: {len(spiele)} Spiele")
        if f"/browse/platform/dos/page/{n + 1}/" not in text:
            break
        n += 1
        time.sleep(pause)
    return spiele
