"""Baut das Dave-OS-Paket für den Flasher: eine ZIP-Datei mit dem kompletten Karteninhalt.

Aufruf:  python miyoo/system/paket_bauen.py [--ausgabe ORDNER]

Inhalt wie bei karte_bauen.py (gleicher Plan), aber für alle:
  - ohne Spiele und Daten aus dev (frische Dave OS, die Bibliothek ist leer wie auf dem Pi)
  - vom Dave-Box-Code nur, was in Git steckt (nichts Persönliches aus dem Arbeitsordner)
  - Startskripte schon mit LF, leere Ordner als eigene Einträge
Ergebnis: ../davebox-pakete/DaveOS-Miyoo-<stand>.zip und daneben .sha256.
Der Dave-Box-Flasher (Auswahl „Miyoo Mini Plus“) formatiert die Karte FAT32 und packt das aus.
"""
import argparse
import hashlib
import subprocess
import sys
import time
import zipfile
from pathlib import Path, PurePosixPath

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER))
import karte_bauen  # noqa: E402

DAVEBOX = karte_bauen.DAVEBOX
# Dateien, die ohnehin gut gepackt sind (schneller bauen, kaum größer)
SCHON_GEPACKT = {".png", ".jpg", ".jpeg", ".gif", ".ogg", ".mp3", ".zip", ".7z", ".gz", ".xz", ".woff2", ".webp"}


def git_dateien():
    r = subprocess.run(["git", "-C", str(DAVEBOX), "ls-files", "-z"], capture_output=True, check=True)
    return {(DAVEBOX / n).resolve() for n in r.stdout.decode("utf-8").split("\0") if n}


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--ausgabe", default=str(DAVEBOX.parent / "davebox-pakete"))
    arg = a.parse_args()
    wurzel = Path("/__karte__")                 # Platzhalter: Pfade im Plan relativ dazu
    plan = karte_bauen.plan(wurzel, daten=False)
    in_git = git_dateien()
    code = wurzel / "DaveOS" / "davebox"
    eintraege, weg = [], 0
    for q, z, nur_lf in plan:
        rel = z.relative_to(wurzel)
        if z.is_relative_to(code) and z.name != "VERSION.txt" and q.resolve() not in in_git:
            weg += 1
            continue
        eintraege.append((q, PurePosixPath(*rel.parts), nur_lf))
    fehlt = [q for q, _, _ in eintraege if not q.exists()]
    if fehlt:
        sys.exit("Es fehlen Quellen:\n" + "\n".join(map(str, fehlt[:20])))

    commit = subprocess.run(["git", "-C", str(DAVEBOX), "log", "-1", "--format=%h"], capture_output=True,
                            text=True).stdout.strip() or "unbekannt"
    stand = f"{time.strftime('%Y.%m.%d')}+{commit}"
    ausgabe = Path(arg.ausgabe)
    ausgabe.mkdir(parents=True, exist_ok=True)
    ziel = ausgabe / f"DaveOS-Miyoo-{stand.replace('+', '-')}.zip"
    teil = ziel.with_suffix(".zip.teil")
    gesamt = sum(q.stat().st_size for q, _, _ in eintraege)
    print(f"Dave-OS-Paket {stand}: {len(eintraege)} Dateien, {gesamt / 2**20:.0f} MB "
          f"({weg} Code-Dateien ausserhalb von Git weggelassen)", flush=True)
    with zipfile.ZipFile(teil, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        ordner = set()
        for q, rel, nur_lf in sorted(eintraege, key=lambda e: str(e[1])):
            for o in list(rel.parents)[:-1]:
                ordner.add(str(o))
            info = zipfile.ZipInfo(str(rel), time.localtime(q.stat().st_mtime)[:6])
            info.external_attr = 0o755 << 16 if nur_lf else 0o644 << 16
            daten = q.read_bytes()
            if nur_lf:
                daten = daten.replace(b"\r\n", b"\n")
            art = zipfile.ZIP_STORED if q.suffix.lower() in SCHON_GEPACKT else zipfile.ZIP_DEFLATED
            z.writestr(info, daten, compress_type=art)
        for leer in karte_bauen.LEERE_ORDNER:
            p = PurePosixPath(leer)
            if str(p) not in ordner:
                z.writestr(zipfile.ZipInfo(str(p) + "/", time.localtime()[:6]), b"")
        for leer in karte_bauen.LEERE_DATEIEN:
            z.writestr(zipfile.ZipInfo(leer, time.localtime()[:6]), b"")
        z.comment = f"Dave OS fuer Miyoo Mini Plus {stand}".encode()
    if ziel.exists():
        ziel.unlink()
    teil.rename(ziel)
    h = hashlib.sha256()
    with open(ziel, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    (ziel.parent / (ziel.name + ".sha256")).write_text(f"{h.hexdigest()}  {ziel.name}\n", encoding="utf-8")
    print(f"fertig: {ziel} ({ziel.stat().st_size / 2**20:.0f} MB gepackt)")


if __name__ == "__main__":
    main()
