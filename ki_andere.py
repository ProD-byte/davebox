"""Dave Box – KI-Helfer mit ChatGPT (OpenAI) oder Gemini (Google) statt Claude.

Gleiche Aufgabe wie ki_helfer.py (gleiche Anweisung, gleiches Antwortformat, gleiche Pruefung),
nur ein anderer Anbieter. Spricht die Web-Schnittstellen direkt mit der Python-Standardbibliothek
an – es muss kein weiteres Paket installiert werden.

Zugang: nur per API-Schluessel (ein ChatGPT-Abo enthaelt keinen API-Zugang; Schluessel gibt es
unter platform.openai.com bzw. aistudio.google.com). Er wird geprueft und NUR auf der Box
gespeichert: <DATEN>/ki-<anbieter>.json, nur fuer den Benutzer lesbar.
Das Modell waehlt die Box beim Speichern aus der Modellliste des Anbieters (aenderbar).
"""
import base64
import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path

import ki_helfer      # Anweisung, Antwortformat, Lagebild und Pruefung teilen wir

ANBIETER = {
    "openai": {"name": "ChatGPT", "firma": "OpenAI", "schluessel_seite": "platform.openai.com → API keys",
               "muster": r"sk-[A-Za-z0-9_\-]{20,}",
               "bevorzugt": ["gpt-6.1-terra", "gpt-6.2-sol", "gpt-6-terra", "gpt-5.6", "gpt-5.5", "gpt-5"]},
    "gemini": {"name": "Gemini", "firma": "Google", "schluessel_seite": "aistudio.google.com → Get API key",
               "muster": r"[A-Za-z0-9_\-]{30,}",
               "bevorzugt": ["gemini-3.8-flash", "gemini-4-argon", "gemini-3.6-flash", "gemini-2.5-flash"]},
}
DATEN = None


def einrichten(daten):
    global DATEN
    DATEN = Path(daten)


def _datei(anbieter):
    return DATEN / f"ki-{anbieter}.json"


def _lesen(anbieter):
    try:
        return json.loads(_datei(anbieter).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _schreiben(anbieter, daten):
    p = _datei(anbieter)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".neu")
    tmp.write_text(json.dumps(daten), encoding="utf-8")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    tmp.replace(p)


# ------------------------------------------------------------ HTTP

def _http(url, kopf, daten=None, zeit=90):
    req = urllib.request.Request(url, data=json.dumps(daten).encode() if daten is not None else None,
                                 headers={"Content-Type": "application/json", **kopf},
                                 method="POST" if daten is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=zeit) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            text = json.loads(e.read().decode("utf-8", "replace")).get("error", {})
            text = text.get("message", "") if isinstance(text, dict) else str(text)
        except Exception:
            text = ""
        raise _Fehler(e.code, text)
    except (urllib.error.URLError, TimeoutError, OSError):
        raise RuntimeError("Keine Verbindung – ist die Dave Box im Internet?")


class _Fehler(RuntimeError):
    def __init__(self, code, text):
        self.code, self.text = code, text
        super().__init__(f"Fehler {code}")


def _klartext(anbieter, e):
    name = ANBIETER[anbieter]["name"]
    if e.code in (401, 403) or (e.code == 400 and "API key" in e.text):
        return f"{name} kennt diesen Schlüssel nicht (oder er darf das nicht)."
    if e.code == 429:
        return f"{name}: Guthaben aufgebraucht oder zu viele Anfragen. Bitte später noch einmal."
    if e.code == 404:
        return f"{name} kennt das gewählte Modell nicht (mehr). Bitte in den Einstellungen ein anderes wählen."
    print(f"{name}-Fehler {e.code}: {e.text[:300]}", flush=True)
    return f"{name} hat mit einem Fehler geantwortet ({e.code})."


def _kopf(anbieter, schluessel):
    return {"Authorization": f"Bearer {schluessel}"} if anbieter == "openai" else {"x-goog-api-key": schluessel}


# ------------------------------------------------------------ Modelle

def _modelle_holen(anbieter, schluessel):
    if anbieter == "openai":
        liste = _http("https://api.openai.com/v1/models", _kopf(anbieter, schluessel), zeit=20).get("data", [])
        unpassend = ("audio", "realtime", "image", "tts", "transcribe", "search", "embedding", "moderation", "instruct")
        ids = [(m.get("created", 0), m["id"]) for m in liste
               if re.match(r"(gpt-|o\d)", m.get("id", "")) and not any(u in m["id"] for u in unpassend)]
        return [i for _, i in sorted(ids, reverse=True)]
    liste = _http("https://generativelanguage.googleapis.com/v1beta/models?pageSize=200",
                  _kopf(anbieter, schluessel), zeit=20).get("models", [])
    unpassend = ("embedding", "image", "tts", "audio", "live", "aqa", "robotics")
    return [m["name"].split("/", 1)[-1] for m in liste
            if "generateContent" in (m.get("supportedGenerationMethods") or [])
            and m.get("name", "").split("/", 1)[-1].startswith("gemini")
            and not any(u in m["name"] for u in unpassend)]


def _standard_modell(anbieter, modelle):
    for b in ANBIETER[anbieter]["bevorzugt"]:
        if b in modelle:
            return b
    return modelle[0] if modelle else None


# ------------------------------------------------------------ oeffentlich

def status(anbieter):
    d = _lesen(anbieter)
    s = d.get("schluessel")
    return {"name": ANBIETER[anbieter]["name"], "firma": ANBIETER[anbieter]["firma"],
            "schluessel_seite": ANBIETER[anbieter]["schluessel_seite"],
            "angemeldet": bool(s), "ende": s[-4:] if s else "",
            "modell": d.get("modell"), "modelle": d.get("modelle", [])[:40]}


def schluessel_setzen(anbieter, schluessel):
    """Prueft den Schluessel (Modellliste abrufen kostet nichts) und speichert ihn samt Modellwahl."""
    schluessel = (schluessel or "").strip()
    if not re.fullmatch(ANBIETER[anbieter]["muster"], schluessel):
        raise RuntimeError(f"Das sieht nicht wie ein {ANBIETER[anbieter]['name']}-API-Schlüssel aus.")
    try:
        modelle = _modelle_holen(anbieter, schluessel)
    except _Fehler as e:
        raise RuntimeError(_klartext(anbieter, e))
    if not modelle:
        raise RuntimeError(f"Mit diesem Schlüssel stehen bei {ANBIETER[anbieter]['name']} keine passenden Modelle zur Verfügung.")
    _schreiben(anbieter, {"schluessel": schluessel, "modelle": modelle, "modell": _standard_modell(anbieter, modelle)})
    return status(anbieter)


def modell_setzen(anbieter, modell):
    d = _lesen(anbieter)
    if not d.get("schluessel"):
        raise RuntimeError("Erst den Schlüssel eintragen.")
    if modell not in d.get("modelle", []):
        raise RuntimeError("Dieses Modell gibt es mit dem Schlüssel nicht.")
    d["modell"] = modell
    _schreiben(anbieter, d)
    return status(anbieter)


def abmelden(anbieter):
    _datei(anbieter).unlink(missing_ok=True)
    return status(anbieter)


def anfrage(anbieter, system, text, schema, bilder=None):
    """Eine Frage mit festem Antwortformat (JSON-Schema) an ChatGPT oder Gemini -> dict.
    bilder: [(mime, bytes)] – Bildeingabe (z. B. DOSBox-Bildschirm); das Modell muss Bilder koennen."""
    d = _lesen(anbieter)
    if not d.get("schluessel"):
        raise RuntimeError(f"Die Dave Box ist nicht bei {ANBIETER[anbieter]['name']} angemeldet.")
    try:
        roh = (_openai(d, system, text, schema, bilder) if anbieter == "openai"
               else _gemini(d, system, text, schema, bilder))
    except _Fehler as e:
        raise RuntimeError(_klartext(anbieter, e))
    try:
        return json.loads(roh)
    except ValueError:
        raise RuntimeError("Die Antwort der KI war nicht lesbar.")


def modell_name(anbieter):
    return f"{ANBIETER[anbieter]['name']} · {_lesen(anbieter).get('modell')}"


def fragen(anbieter, r, spiele, c_ordner_von, frage=""):
    v = anfrage(anbieter, ki_helfer.SYSTEM, ki_helfer.installier_text(r, spiele, c_ordner_von, frage), ki_helfer.SCHEMA)
    erg = ki_helfer.pruefen(v, r, spiele)
    erg["modell"] = modell_name(anbieter)
    return erg


def _b64(daten):
    return base64.b64encode(daten).decode("ascii")


def _openai(d, system, text, schema, bilder=None):
    bilder = ki_helfer.bilder_vorbereiten(bilder)
    inhalt = text if not bilder else [
        *({"type": "image_url", "image_url": {"url": f"data:{mime};base64,{_b64(daten)}"}} for mime, daten in bilder),
        {"type": "text", "text": text}]
    antwort = _http("https://api.openai.com/v1/chat/completions", _kopf("openai", d["schluessel"]), {
        "model": d["modell"],
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": inhalt}],
        "response_format": {"type": "json_schema",
                            "json_schema": {"name": "antwort", "strict": True, "schema": schema}},
        "max_completion_tokens": 8000,
    })
    wahl = (antwort.get("choices") or [{}])[0]
    if wahl.get("finish_reason") == "length":
        raise RuntimeError("Die Antwort war zu lang. Bitte noch einmal versuchen.")
    nachricht = wahl.get("message") or {}
    if nachricht.get("refusal"):
        raise RuntimeError("ChatGPT möchte dazu nichts sagen.")
    return nachricht.get("content") or ""


def _gemini(d, system, text, schema, bilder=None):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{d['modell']}:generateContent"
    bilder = ki_helfer.bilder_vorbereiten(bilder)
    teile = [{"inline_data": {"mime_type": mime, "data": _b64(daten)}} for mime, daten in (bilder or [])]
    koerper = {"systemInstruction": {"parts": [{"text": system}]},
               "contents": [{"role": "user", "parts": teile + [{"text": text}]}],
               "generationConfig": {"responseMimeType": "application/json", "responseJsonSchema": schema}}
    try:
        antwort = _http(url, _kopf("gemini", d["schluessel"]), koerper)
    except _Fehler as e:
        if e.code != 400 or "API key" in e.text:
            raise
        # aeltere Modelle kennen responseJsonSchema nicht: Format dann in der Anweisung beschreiben
        koerper["generationConfig"].pop("responseJsonSchema")
        koerper["contents"][0]["parts"][-1]["text"] += ("\n\nAntworte nur mit JSON nach diesem Schema:\n"
                                                       + json.dumps(schema, ensure_ascii=False))
        antwort = _http(url, _kopf("gemini", d["schluessel"]), koerper)
    kandidat = (antwort.get("candidates") or [{}])[0]
    if kandidat.get("finishReason") in ("SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST"):
        raise RuntimeError("Gemini möchte dazu nichts sagen.")
    if kandidat.get("finishReason") == "MAX_TOKENS":
        raise RuntimeError("Die Antwort war zu lang. Bitte noch einmal versuchen.")
    return "".join(p.get("text", "") for p in (kandidat.get("content") or {}).get("parts", []) if not p.get("thought"))
