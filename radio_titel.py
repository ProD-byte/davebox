"""Was laeuft gerade im Retro-Internetradio? (fuer den Lauftext in der Taskleiste)

Der Browser kann die Titel aus einem Radiostream nicht lesen – darum fragt der Server:
 - ICY-Metadaten ("StreamTitle") direkt aus dem Stream (SLAY, Nectarine, CVGM)
 - Icecast-Statusseite (Kohina, Ogg-Stream ohne ICY)
 - eigene Schnittstelle (Rainwave)
Nur die hier eingetragenen Sender (Kurznamen wie in web/radio.js), Ergebnis 20 s zwischengespeichert.
"""
import json
import re
import threading
import time
import urllib.request

KOPF = {"User-Agent": "DaveBox/0.1 (DOS-Spielkiste)"}
SENDER = {
    "slay": ("icy", "http://relay3.slayradio.org:8000/"),
    "nectarine": ("icy", "http://necta.burn.net:8000/nectarine"),
    "cvgm": ("icy", "https://slacker.cvgm.net/cvgm192"),
    "kohina": ("icecast", "https://kohina.brona.dk/icecast/status-json.xsl"),
    "rainwave": ("rainwave", "https://rainwave.cc/api4/info?sid=4"),
}
_CACHE = {}
_SPERRE = threading.Lock()


def _icy(url):
    req = urllib.request.Request(url, headers={**KOPF, "Icy-MetaData": "1"})
    with urllib.request.urlopen(req, timeout=8) as r:
        n = int(r.headers.get("icy-metaint") or 0)
        if not n:
            return ""
        for _ in range(3):                       # manchmal ist der erste Block leer
            r.read(n)
            laenge = r.read(1)[0] * 16
            m = r.read(laenge).decode("utf-8", "replace") if laenge else ""
            t = re.search(r"StreamTitle='(.*?)';", m, re.S)
            if t and t.group(1).strip():
                return t.group(1).strip()
    return ""


def _json(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=KOPF), timeout=8) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def _icecast(url):
    q = _json(url)["icestats"].get("source") or []
    q = q if isinstance(q, list) else [q]
    titel = [s.get("title") for s in q if s.get("title")]
    return titel[0] if titel else ""


def _rainwave(url):
    s = _json(url)["sched_current"]["songs"][0]
    kuenstler = ", ".join(a["name"] for a in s.get("artists") or [])
    album = (s.get("albums") or [{}])[0].get("name", "")
    return " – ".join(x for x in (kuenstler, s.get("title", ""), f"({album})" if album else "") if x)


def titel(k):
    """-> {"titel": "Kuenstler - Stueck" oder ""} fuer den Sender k (unbekannt -> ValueError)."""
    if k not in SENDER:
        raise ValueError("Unbekannter Sender.")
    with _SPERRE:
        alt = _CACHE.get(k)
        if alt and time.time() - alt[0] < 20:
            return {"titel": alt[1]}
    art, url = SENDER[k]
    try:
        t = {"icy": _icy, "icecast": _icecast, "rainwave": _rainwave}[art](url)
    except Exception:
        t = alt[1] if alt else ""
    t = re.sub(r"\s+", " ", t or "").strip()[:200]
    with _SPERRE:
        _CACHE[k] = (time.time(), t)
    return {"titel": t}
