"""Katalog der DOS-Spiele von myabandonware.com neu bauen -> mya_dos.json im Repo.

  python werkzeuge/mya_katalog.py            (dauert ~10 Minuten, eine Seite pro Sekunde)

Die Box sucht in dieser Datei (die Suche der Seite selbst laeuft nur per JavaScript).
Ab und zu neu bauen und mit einem Update verteilen.
"""
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import mya  # noqa: E402


def hole(url):
    for versuch in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=mya.KOPF), timeout=30) as r:
                return r.read()
        except Exception:
            if versuch == 2:
                raise
            import time
            time.sleep(5)


spiele = mya.katalog_bauen(hole, melden=lambda t: print(t, flush=True))
if len(spiele) < 1000:
    sys.exit(f"Nur {len(spiele)} Spiele gefunden – Seite geändert? Katalog bleibt wie er ist.")
spiele.sort(key=lambda s: s["titel"].lower())
mya.KATALOG.write_text(json.dumps(spiele, ensure_ascii=False, separators=(",", ":")).replace('},{', '},\n{'), encoding="utf-8")
print(f"{len(spiele)} DOS-Spiele -> {mya.KATALOG}")
