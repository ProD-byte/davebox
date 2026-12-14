"""Dave OS (Miyoo Mini Plus) – neues Paket fuer den Dave-Box-Flasher veroeffentlichen.

    python werkzeuge/miyoo_hochladen.py [DaveOS-Miyoo-xyz.zip]

Ohne Angabe nimmt es das neueste Paket aus ../davebox-pakete (gebaut mit python miyoo/system/paket_bauen.py).
Es landet im GitHub-Release mit dem Tag "miyoo" (Vorabversion, wie "windows": /releases/latest bleibt davon
unberuehrt) als DaveOS-Miyoo.zip mit DaveOS-Miyoo.zip.sha256 und ersetzt das alte. Der Flasher sucht genau dort
(MiyooQuelle in paket/flasher/Miyoo.cs).
"""
import hashlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = "ProD-byte/davebox"
TAG = "miyoo"
NAME = "DaveOS-Miyoo.zip"
HIER = Path(__file__).resolve().parent.parent


def gh(*a, pruefen=True):
    r = subprocess.run(["gh", *a, "-R", REPO], capture_output=True, text=True, encoding="utf-8")
    if pruefen and r.returncode:
        sys.exit(f"gh {' '.join(a)}: {r.stderr.strip()}")
    return r


def main():
    if len(sys.argv) > 1:
        paket = Path(sys.argv[1])
    else:
        liste = sorted((HIER.parent / "davebox-pakete").glob("DaveOS-Miyoo-*.zip"), key=lambda p: p.stat().st_mtime)
        if not liste:
            sys.exit("Kein Paket in davebox-pakete gefunden – erst python miyoo/system/paket_bauen.py")
        paket = liste[-1]
    print("Paket:", paket.name, f"({paket.stat().st_size / 1e6:.0f} MB)")
    stand = paket.stem.replace("DaveOS-Miyoo-", "")
    notiz = (f"Dave OS für den Miyoo Mini Plus (Stand {stand}). Nicht von Hand entpacken: Der Dave-Box-Flasher "
             "(in der Dave Box für Windows: Dave-Menü → „Dave OS auf SD-Karte“) lädt das Paket selbst, formatiert "
             "die SD-Karte als FAT32 und kopiert Dave OS darauf. Enthält Teile von Onion (GPL-3.0, "
             "github.com/OnionUI/Onion), ScummVM, DevilutionX und EDuke32 (je GPL) sowie Gerätedateien des Herstellers.")
    with tempfile.TemporaryDirectory(dir=r"D:\Projekte\_temp" if Path(r"D:\Projekte\_temp").exists() else None) as t:
        ziel = Path(t) / NAME
        shutil.copy2(paket, ziel)
        h = hashlib.sha256(ziel.read_bytes()).hexdigest()
        sha = Path(t) / (NAME + ".sha256")
        sha.write_text(f"{h}  {NAME}\n", encoding="utf-8")
        if gh("release", "view", TAG, pruefen=False).returncode:
            gh("release", "create", TAG, str(ziel), str(sha), "--prerelease", "--title", "Dave OS für Miyoo Mini Plus",
               "--notes", notiz)
        else:
            gh("release", "upload", TAG, str(ziel), str(sha), "--clobber")
            gh("release", "edit", TAG, "--notes", notiz)
    print(f"Fertig: https://github.com/{REPO}/releases/download/{TAG}/{NAME}")


if __name__ == "__main__":
    main()
