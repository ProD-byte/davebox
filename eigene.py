"""Quelle „Dave Box“ unter „Spiele aus dem Internet“: eigene Spiele und Demos, die auf GitHub liegen.

Die Liste steht in eigene_spiele.json im davebox-Repo. Die Box holt sie von GitHub (so erscheinen neue
Spiele ohne App-Update) und nimmt die mitgelieferte Datei, wenn sie offline ist. Geladen wird immer
die neueste Fassung aus dem Release des jeweiligen Repos (…/releases/latest/download/<datei>).
"""
import json
import re
import time
from pathlib import Path
from urllib.parse import quote

PRAEFIX = "dave-"
LISTE_URL = "https://raw.githubusercontent.com/ProD-byte/davebox/main/eigene_spiele.json"
_REPO = re.compile(r"^ProD-byte/[\w.-]+$")
_DATEI = re.compile(r"^[\w.-]+\.(zip|7z|iso|img)$", re.I)
_BILD = ("https://raw.githubusercontent.com/ProD-byte/", "https://github.com/ProD-byte/")


def _gueltig(e):
    return (isinstance(e, dict) and re.match(r"^[a-z0-9-]+$", str(e.get("kurz", "")))
            and e.get("titel") and _REPO.match(str(e.get("repo", ""))) and _DATEI.match(str(e.get("datei", ""))))


def katalog(hole, cache, mitgeliefert):
    """-> {kurz: eintrag}. Frisch von GitHub (höchstens stündlich), sonst Cache, sonst mitgelieferte Liste."""
    cache, mitgeliefert = Path(cache), Path(mitgeliefert)
    roh = None
    if cache.exists() and time.time() - cache.stat().st_mtime < 3600:
        try:
            roh = json.loads(cache.read_text(encoding="utf-8"))
        except Exception:
            roh = None
    if roh is None:
        try:
            roh = json.loads(hole(LISTE_URL).decode("utf-8"))
            cache.parent.mkdir(parents=True, exist_ok=True)
            tmp = cache.with_suffix(".tmp")
            tmp.write_text(json.dumps(roh, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(cache)
        except Exception:
            for p in (cache, mitgeliefert):
                try:
                    roh = json.loads(p.read_text(encoding="utf-8"))
                    break
                except Exception:
                    continue
    spiele = {}
    for e in (roh or {}).get("spiele", []):
        if _gueltig(e):
            spiele[e["kurz"]] = dict(e, id=PRAEFIX + e["kurz"])
    return spiele


def ist(aid):
    return str(aid or "").startswith(PRAEFIX)


def suche(spiele, text):
    woerter = [w for w in re.split(r"\s+", (text or "").lower()) if w]
    treffer = [s for s in spiele.values()
               if all(w in (s["titel"] + " " + s.get("text", "") + " " + s.get("art", "")).lower() for w in woerter)]
    treffer.sort(key=lambda s: (s.get("art") == "demo", s["titel"].lower()))
    return treffer


def url(spiel, name):
    """Download-Adresse – nur die Datei, die im Katalog steht, immer aus dem neuesten Release."""
    if name != spiel["datei"]:
        raise RuntimeError(f"„{name}“ gibt es bei „{spiel['titel']}“ nicht.")
    return f"https://github.com/{spiel['repo']}/releases/latest/download/{quote(spiel['datei'])}"


def bild_url(spiel):
    b = str(spiel.get("bild") or "")
    return b if b.startswith(_BILD) else None


def dateien(spiel):
    """Im Format von archiv_dateien."""
    titel = spiel["titel"] + (f" ({spiel['jahr']})" if spiel.get("jahr") else "")
    d = {"name": spiel["datei"], "anzeige": spiel["datei"], "groesse": int(spiel.get("groesse") or 0),
         "original": True, "hinweis": ""}
    return {"id": spiel["id"], "titel": titel, "dateien": [d], "handbuecher": [], "sonstige": [],
            "vorauswahl": [spiel["datei"]], "quelle": "davebox"}
