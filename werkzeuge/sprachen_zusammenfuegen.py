"""Fuegt die Woerterbuch-Teile web/sprachen/teile/<lang>-*.json zu web/sprachen/<lang>.json zusammen.
Aufruf: python werkzeuge/sprachen_zusammenfuegen.py
Bei doppelten Eintraegen mit verschiedener Uebersetzung wird gewarnt (der erste gewinnt)."""
import json
import re
import sys
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web" / "sprachen"


def main():
    sprachen = {}
    for teil in sorted((WEB / "teile").glob("*-*.json")):
        lang = teil.name.split("-")[0]
        w = json.loads(teil.read_text(encoding="utf-8"))
        ziel = sprachen.setdefault(lang, {"texte": {}, "muster": []})
        for de, x in w.get("texte", {}).items():
            de = re.sub(r"\s+", " ", de).strip()
            if de in ziel["texte"] and ziel["texte"][de] != x:
                print(f"  doppelt ({teil.name}): {de!r}: {ziel['texte'][de]!r} / {x!r}")
                continue
            ziel["texte"][de] = x
        for q, z in w.get("muster", []):
            re.compile(q)
            if [q, z] not in ziel["muster"]:
                ziel["muster"].append([q, z])
    for lang, w in sprachen.items():
        # laengere (speziellere) Muster zuerst
        w["muster"].sort(key=lambda m: -len(m[0]))
        (WEB / f"{lang}.json").write_text(json.dumps(w, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{lang}: {len(w['texte'])} Texte, {len(w['muster'])} Muster")


if __name__ == "__main__":
    sys.exit(main())
