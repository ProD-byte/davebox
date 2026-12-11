"""Dave Box – KI-Assistent (Knopf „KI“ unten in der Leiste).

Der Nutzer fragt im Chat-Fenster, die KI antwortet kurz und darf die Box ueber eine FESTE Liste
geprueften Aktionen bedienen (Spiel starten, Fenster oeffnen, im Archiv suchen, CD wechseln …).
Die KI liefert nur JSON nach SCHEMA; pruefen() laesst nur Aktionen durch, deren Ziel es wirklich
gibt, und haengt an, ob die Oberflaeche vorher nachfragen muss. Ausgefuehrt wird im Browser
(web/ki_chat.js) ueber die vorhandenen Server-APIs – kein Shell-Zugriff, keine freien Befehle.

Wissen: ki_helfer.BOX_WISSEN (Technik), ki_wissen.md (Bedienung, Fehlerhilfe – kommt mit jedem
Update), absturz.BEKANNT (bekannte Fehler), die letzten Neuerungen aus git log und die Lage der Box
(Spiele, laufendes Spiel, Downloads, WLAN, Version), die server.py zusammenstellt.
"""
import json
import re
import subprocess
from pathlib import Path

import absturz
import ki_helfer

HIER = Path(__file__).resolve().parent

# Fenster, die die KI oeffnen darf (Schluessel -> Name fuer die Anzeige)
FENSTER = {
    "einstellungen": "die Einstellungen", "wlan": "die WLAN-Einstellungen", "bluetooth": "die Bluetooth-Einstellungen",
    "archiv": "„Spiele aus dem Internet“", "hinzufuegen": "„Spiel hinzufügen“", "lautstaerke": "die Lautstärke",
    "updates": "die Updates", "bildschirm": "die Bildschirm-Einstellungen", "sprache": "die Sprach-Einstellung",
    "ki_helfer": "die KI-Helfer-Einstellungen", "lan": "die LAN-Party", "freunde": "das Freunde-Netz", "zuschauen": "„Freunde schauen zu“",
    "demoszene": "die Demoszene", "ueber": "„Über Dave Box“",
}
WLAN = {"an": "WLAN einschalten", "aus": "WLAN ausschalten", "trennen": "die WLAN-Verbindung trennen"}
LOESUNGEN = {"langsamer": "mit gebremstem Tempo starten", "loadfix": "den Speicher-Trick (LOADFIX) einschalten",
             "setup": "das Setup des Spiels starten"}

# art -> braucht Bestaetigung?  (alles, was Daten veraendert oder schwer rueckgaengig ist: True)
AKTIONEN = {
    "spiel_starten": False, "spiel_info": False, "handbuch": False, "bearbeiten": False, "fenster": False,
    "archiv_suchen": False, "cd_wechseln": False, "lautstaerke": False, "update_pruefen": False,
    "spiel_beenden": True, "spiel_entfernen": True, "cd_ersetzen": True, "wlan": True, "loesung": True,
    "update_einspielen": True, "neustart": True,
}

SCHEMA = {
    "type": "object",
    "properties": {
        "antwort": {"type": "string"},
        "aktionen": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "art": {"type": "string", "enum": list(AKTIONEN)},
                "spiel": {"anyOf": [{"type": "string"}, {"type": "null"}]},
                "was": {"anyOf": [{"type": "string", "enum": [*FENSTER, *WLAN, *LOESUNGEN]}, {"type": "null"}]},
                "text": {"anyOf": [{"type": "string"}, {"type": "null"}]},
                "zahl": {"anyOf": [{"type": "integer"}, {"type": "null"}]},
            },
            "required": ["art", "spiel", "was", "text", "zahl"],
            "additionalProperties": False,
        }},
    },
    "required": ["antwort", "aktionen"],
    "additionalProperties": False,
}

AUFTRAG = """Du bist der KI-Assistent der „Dave Box“, einer Spielkonsole fuer alte DOS-Spiele (Raspberry Pi 5
mit DOSBox Staging und ScummVM, auch als Windows-App). Der Nutzer tippt Fragen in ein kleines Chat-Fenster –
oft mit Gamepad oder Bildschirmtastatur, also: KURZ antworten (1–4 Saetze, hoechstens ~70 Woerter), freundlich,
ohne Fachjargon, ohne Markdown-Ueberschriften oder Tabellen.

Du hilfst NUR bei der Dave Box: Bedienung, Funktionen, Bedingungen (was laeuft, was nicht), installierte Spiele,
Fehler beheben, alte PC-Spiele auf der Box. Fragen, die damit nichts zu tun haben (Wetter, Hausaufgaben, Politik,
allgemeines Wissen …), beantwortest du nicht, sondern sagst freundlich, dass du hier nur bei der Dave Box hilfst.
Du baust nichts an der Box um: kein Code, keine Systemeingriffe, keine Befehle, keine anderen Programme.
Du tippst, speicherst oder fragst NIE Passwoerter, WLAN-Kennwoerter, API-Schluessel oder Codes ab – die gibt der
Nutzer selbst im passenden Fenster ein (du darfst das Fenster oeffnen). Erfinde keine Funktionen, Spiele oder
Dateien: Was nicht in deinem Wissen oder in der Lage steht, weisst du nicht – dann sag das ehrlich.

Du kannst die Box selbst bedienen – nur mit diesen Aktionen in „aktionen“ (hoechstens 3, meist 0 oder 1;
nur wenn der Nutzer das will oder es klar hilft; sonst leere Liste). Unbenutzte Felder sind null.
- spiel_starten {spiel}            Spiel starten (spiel = „id“ aus der Lage)
- spiel_info {spiel}               Info/Packungsrueckseite eines Spiels zeigen
- handbuch {spiel}                 Handbuch zeigen (nur wenn das Spiel eins hat)
- bearbeiten {spiel}               Fenster „Bearbeiten“ des Spiels oeffnen (Startprogramm, Tempo, CDs …)
- fenster {was}                    Fenster oeffnen: """ + ", ".join(FENSTER) + """
- archiv_suchen {text}             „Spiele aus dem Internet“ mit diesem Suchwort oeffnen (Originaltitel)
- cd_wechseln {zahl}               im laufenden Spiel CD Nummer zahl (1, 2 …) einlegen
- lautstaerke {zahl}               Lautstaerke 0–100 setzen
- update_pruefen                   nachsehen, ob es ein Update gibt (Ergebnis zeigt die Box)
Diese fragen den Nutzer vorher automatisch um Erlaubnis:
- spiel_beenden                    laufendes Spiel beenden (nicht gespeicherter Stand geht verloren)
- spiel_entfernen {spiel}          Spiel aus der Liste nehmen (Dateien und Spielstaende bleiben)
- cd_ersetzen {spiel, zahl}        Fenster zum Ersetzen von CD Nummer zahl vom USB-Stick oeffnen
- wlan {was: an|aus|trennen}       WLAN schalten/trennen (Verbinden mit Kennwort: fenster wlan)
- loesung {spiel, was: langsamer|loadfix|setup}  bekannte Absturz-Loesung auf ein Spiel anwenden
  („langsamer“ senkt das Tempo um eine Stufe, z.B. Pentium -> 486er -> 386er. Passt bei: Spiel friert ein oder
  stockt und laeuft nur kurz weiter, wenn man Alt+Tab/Alt+Esc drueckt oder das Fenster wechselt; Spiel viel zu
  schnell; Absturz mit „Divide error“/„Runtime error 200“. Danach das Spiel neu starten lassen.)
- update_einspielen                Update installieren (nur wenn eins da ist, kein Spiel und kein Download laeuft)
- neustart                         Dave Box neu starten
Schreib in „antwort“, was du tust („Ich öffne die WLAN-Einstellungen.“) bzw. vorschlaegst. Behaupte nie, etwas
sei schon erledigt – die Box fuehrt es erst danach aus. Bei Aktionen mit Erlaubnis: sag, dass der Nutzer
gleich bestaetigen muss. Wenn ein Wunsch mit diesen Aktionen nicht geht, erklaer, wie der Nutzer es selbst macht.

"""


def _datei_wissen():
    try:
        return (HIER / "ki_wissen.md").read_text(encoding="utf-8")
    except OSError:
        return ""


def _fehler_wissen():
    return "Bekannte Fehler beim Spielstart (die Box erkennt sie am letzten DOS-Bildschirm):\n" + "\n".join(
        f"- {grund} -> {rat}" for _, grund, rat, _ in absturz.BEKANNT)


_NEUES = {"kopf": None, "text": ""}


def neuerungen():
    """Die letzten Aenderungen (Commit-Titel) – damit die KI nach einem Update weiss, was neu ist."""
    try:
        kopf = subprocess.run(["git", "-C", str(HIER), "rev-parse", "HEAD"], capture_output=True, text=True,
                              timeout=5).stdout.strip()
        if kopf and kopf != _NEUES["kopf"]:
            log = subprocess.run(["git", "-C", str(HIER), "log", "-25", "--no-merges", "--format=%cs %s"],
                                 capture_output=True, text=True, timeout=5, encoding="utf-8", errors="replace").stdout
            _NEUES.update(kopf=kopf, text=log.strip())
    except (OSError, subprocess.SubprocessError):
        pass
    return _NEUES["text"]


def system(sprache="de"):
    s = AUFTRAG + ki_helfer.BOX_WISSEN + "\n\n" + _datei_wissen() + "\n\n" + _fehler_wissen()
    neu = neuerungen()
    if neu:
        s += "\n\nLetzte Aenderungen an der Dave Box (Datum, Titel – neueste zuerst):\n" + neu
    if sprache == "en":
        s += ("\n\nThe user has set the Dave Box to ENGLISH: write „antwort“ in English. The screen labels are shown "
              "in English then (e.g. Einstellungen = Settings, Spiele aus dem Internet = Games from the internet, "
              "Bearbeiten = Edit, Handbuch = Manual).")
    return s


# ------------------------------------------------------------------ Lage

def _worte(t):
    return {w for w in re.findall(r"[a-z0-9äöüß]{3,}", (t or "").lower())}


def lage_text(lage, frage, verlauf):
    return ("Lage der Dave Box jetzt:\n" + json.dumps(lage, ensure_ascii=False, separators=(",", ":"))
            + "\n\nBisheriges Gespraech:\n"
            + ("\n".join(f"{'Nutzer' if v['rolle'] == 'nutzer' else 'Du'}: {v['text']}" for v in verlauf) or "(neu)")
            + "\n\nNeue Frage des Nutzers: " + frage)


def verlauf_saeubern(v):
    aus = []
    for x in (v or [])[-12:]:
        if isinstance(x, dict) and x.get("rolle") in ("nutzer", "ki") and isinstance(x.get("text"), str):
            aus.append({"rolle": x["rolle"], "text": x["text"].strip()[:600]})
    return aus


def spiele_kurz(spiele, frage, verlauf, laeuft_id):
    """Alle Spiele knapp; die, um die es gerade geht (genannt oder laufend), ausfuehrlich."""
    worte = _worte(frage + " " + " ".join(v["text"] for v in verlauf[-4:]))
    kurz, genau = [], []
    for s in spiele:
        if not s.get("id"):
            continue
        k = {"id": s["id"], "name": s["name"]}
        if s.get("genre"):
            k["art"] = s["genre"]
        if s.get("status") == "installieren":
            k["halb_fertig"] = True
        kurz.append(k)
        if s["id"] == laeuft_id or (worte & _worte(s["name"])):
            genau.append(s["id"])
    return kurz[:400], genau[:6]


def spiel_genau(s, extra):
    """Ausfuehrliches Bild eines Spiels (wo es liegt, womit es startet, CDs, Handbuch …)."""
    d = {k: s.get(k) for k in ("id", "name", "genre", "jahr", "engine", "start", "setup", "tempo", "loadfix",
                               "c_ordner", "status", "archiv_id") if s.get(k) not in (None, "", False)}
    d.update({k: v for k, v in extra.items() if v})
    return d


# ------------------------------------------------------------------ Pruefen

def _txt(x, n):
    return re.sub(r"\s+", " ", str(x or "")).strip()[:n]


def pruefen(v, spiele, laeuft):
    """Nur echte, erlaubte Aktionen durchlassen; Beschreibung + Bestaetigung anhaengen."""
    nach_id = {s["id"]: s for s in spiele if s.get("id")}
    antwort = str(v.get("antwort") or "").strip()[:1200]
    aktionen, verworfen = [], 0
    for a in (v.get("aktionen") or [])[:3]:
        if not isinstance(a, dict) or a.get("art") not in AKTIONEN:
            verworfen += 1
            continue
        art = a["art"]
        s = nach_id.get(a.get("spiel")) if a.get("spiel") else None
        if not s and isinstance(a.get("spiel"), str):   # KI hat den Namen statt der id geschickt
            s = next((x for x in spiele if x.get("name", "").lower() == a["spiel"].strip().lower()), None)
        was, zahl, text = a.get("was"), a.get("zahl"), _txt(a.get("text"), 60)
        erg = {"art": art, "bestaetigen": AKTIONEN[art]}
        if art in ("spiel_starten", "spiel_info", "handbuch", "bearbeiten", "spiel_entfernen", "cd_ersetzen", "loesung"):
            if not s:
                verworfen += 1
                continue
            erg.update(spiel=s["id"], name=s["name"])
        if art == "spiel_starten":
            erg["text"] = f"Ich starte „{s['name']}“ …"
        elif art == "spiel_info":
            erg["text"] = f"Ich zeige die Info zu „{s['name']}“ …"
        elif art == "handbuch":
            if not s.get("handbuecher"):
                verworfen += 1
                continue
            erg["text"] = f"Ich öffne das Handbuch von „{s['name']}“ …"
        elif art == "bearbeiten":
            erg["text"] = f"Ich öffne „Bearbeiten“ für „{s['name']}“ …"
        elif art == "fenster":
            if was not in FENSTER:
                verworfen += 1
                continue
            erg.update(was=was, text=f"Ich öffne {FENSTER[was]} …")
        elif art == "archiv_suchen":
            if not text:
                verworfen += 1
                continue
            erg.update(suche=text, text=f"Ich suche „{text}“ in den Spielen aus dem Internet …")
        elif art == "cd_wechseln":
            n = len((laeuft or {}).get("cds") or [])
            if not isinstance(zahl, int) or not 1 <= zahl <= n:
                verworfen += 1
                continue
            erg.update(nr=zahl - 1, text=f"Ich lege CD {zahl} ein …")
        elif art == "lautstaerke":
            if not isinstance(zahl, int):
                verworfen += 1
                continue
            wert = max(0, min(100, round(zahl / 5) * 5))
            erg.update(wert=wert, text=f"Ich stelle die Lautstärke auf {wert} % …")
        elif art == "update_pruefen":
            erg["text"] = "Ich schaue nach, ob es ein Update gibt …"
        elif art == "spiel_beenden":
            if not laeuft:
                verworfen += 1
                continue
            erg.update(frage=f"„{laeuft.get('name')}“ beenden? Was nicht gespeichert ist, geht verloren.",
                       text=f"Ich beende „{laeuft.get('name')}“ …")
        elif art == "spiel_entfernen":
            erg.update(frage=f"„{s['name']}“ aus der Dave Box entfernen? Die Dateien und Spielstände bleiben erhalten.",
                       text=f"Ich entferne „{s['name']}“ aus der Liste …")
        elif art == "cd_ersetzen":
            n = len(s.get("cds") or [])
            if not n:
                verworfen += 1
                continue
            nr = zahl - 1 if isinstance(zahl, int) and 1 <= zahl <= n else 0
            erg.update(nr=nr, frage=f"Eine CD von „{s['name']}“ durch eine andere Fassung vom USB-Stick ersetzen?",
                       text="Ich öffne „CD austauschen“ …")
        elif art == "wlan":
            if was not in WLAN:
                verworfen += 1
                continue
            erg.update(was=was, frage=WLAN[was][0].upper() + WLAN[was][1:] + "?", text=f"Ich werde {WLAN[was]} …")
        elif art == "loesung":
            if was not in LOESUNGEN:
                verworfen += 1
                continue
            erg.update(was=was, frage=f"Für „{s['name']}“ {LOESUNGEN[was]}?",
                       text=f"Ich wende die Lösung auf „{s['name']}“ an …")
        elif art == "update_einspielen":
            erg.update(frage="Das Update jetzt einspielen? Die Dave Box startet danach die Oberfläche neu.",
                       text="Ich spiele das Update ein …")
        elif art == "neustart":
            erg.update(frage="Die Dave Box jetzt neu starten?", text="Ich starte die Dave Box neu …")
        aktionen.append(erg)
    return {"antwort": antwort, "aktionen": aktionen, "verworfen": verworfen}


# ------------------------------------------------------------------ Probe am PC (ohne KI)

def probe(frage, spiele, laeuft):
    """Einfache Regeln statt KI – nur am Entwicklungs-PC, damit man das Fenster testen kann."""
    f = frage.lower()
    vor = "(Probe am PC – keine KI eingerichtet.) "
    if "fehlertest" in f:
        raise RuntimeError("Keine Verbindung zu Claude – ist die Dave Box im Internet?")
    if any(w in f for w in ("wetter", "hausaufgabe", "witz", "politik")):
        return {"antwort": vor + "Dabei kann ich nicht helfen – ich kenne mich nur mit deiner Dave Box aus.", "aktionen": []}
    a = lambda art, **k: {"art": art, "spiel": k.get("spiel"), "was": k.get("was"), "text": k.get("text"), "zahl": k.get("zahl")}
    treffer = next((s for s in spiele if s.get("id") and _worte(s["name"]) & _worte(f)), None)
    if "wlan" in f and ("aus" in f.split() or "trenn" in f):
        return {"antwort": vor + "Das WLAN trennen – bitte gleich bestätigen.", "aktionen": [a("wlan", was="trennen")]}
    if "wlan" in f or "internet" in f and "verbind" in f:
        return {"antwort": vor + "Ich öffne die WLAN-Einstellungen. Das Kennwort tippst du selbst ein.",
                "aktionen": [a("fenster", was="wlan")]}
    if "update" in f and "einspiel" in f:
        return {"antwort": vor + "Ich spiele das Update ein, wenn du bestätigst.", "aktionen": [a("update_einspielen")]}
    if "update" in f:
        return {"antwort": vor + "Ich schaue nach.", "aktionen": [a("update_pruefen")]}
    if "einstellung" in f:
        return {"antwort": vor + "Ich öffne die Einstellungen.", "aktionen": [a("fenster", was="einstellungen")]}
    if "lauter" in f or "leiser" in f:
        return {"antwort": vor + "Gern.", "aktionen": [a("lautstaerke", zahl=80 if "lauter" in f else 20)]}
    if "neustart" in f or "neu starten" in f:
        return {"antwort": vor + "Neustart – bitte bestätigen.", "aktionen": [a("neustart")]}
    if "suche" in f or "archiv" in f:
        return {"antwort": vor + "Ich suche im Internet-Archiv.", "aktionen": [a("archiv_suchen", text="Lemmings")]}
    if "cd" in f and laeuft:
        return {"antwort": vor + "Ich lege CD 2 ein.", "aktionen": [a("cd_wechseln", zahl=2)]}
    if treffer and "entfern" in f:
        return {"antwort": vor + f"„{treffer['name']}“ entfernen – bitte bestätigen.",
                "aktionen": [a("spiel_entfernen", spiel=treffer["id"])]}
    if treffer and "bearbeit" in f:
        return {"antwort": vor + "Ich öffne Bearbeiten.", "aktionen": [a("bearbeiten", spiel=treffer["id"])]}
    if treffer and "handbuch" in f:
        return {"antwort": vor + "Hier das Handbuch.", "aktionen": [a("handbuch", spiel=treffer["id"])]}
    if treffer and "unbekannt" in f:
        return {"antwort": vor + "Test: ungültige Aktion.", "aktionen": [a("spiel_starten", spiel="gibtsnicht")]}
    if treffer:
        return {"antwort": vor + f"Ich starte „{treffer['name']}“.", "aktionen": [a("spiel_starten", spiel=treffer["id"])]}
    return {"antwort": vor + "Frag mich zur Dave Box – z. B. „WLAN einrichten“, „Gibt es ein Update?“ "
                             "oder „Starte <Spielname>“.", "aktionen": []}
