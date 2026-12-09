"""Dave Box – neuen Windows-Installer unter der FESTEN Adresse veroeffentlichen.

    python werkzeuge/windows_hochladen.py [DaveBox-Setup-xyz.exe]

Ohne Angabe nimmt es den neuesten Installer aus ../davebox-pakete. Er landet im GitHub-Release mit dem
Tag "windows" (Vorabversion: der Flasher und /releases/latest bleiben davon unberuehrt) als
DaveBox-Setup.exe und ersetzt den alten. Der Knopf auf daveslab.de/software zeigt immer auf
    https://github.com/ProD-byte/davebox/releases/download/windows/DaveBox-Setup.exe
und muss deshalb nicht geaendert werden. Bestehende Apps aktualisieren sich ohnehin selbst.
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = "ProD-byte/davebox"
TAG = "windows"
NAME = "DaveBox-Setup.exe"
HIER = Path(__file__).resolve().parent.parent


def gh(*a, pruefen=True):
    r = subprocess.run(["gh", *a, "-R", REPO], capture_output=True, text=True, encoding="utf-8")
    if pruefen and r.returncode:
        sys.exit(f"gh {' '.join(a)}: {r.stderr.strip()}")
    return r


def main():
    if len(sys.argv) > 1:
        setup = Path(sys.argv[1])
    else:
        liste = sorted((HIER.parent / "davebox-pakete").glob("DaveBox-Setup-*.exe"), key=lambda p: p.stat().st_mtime)
        if not liste:
            sys.exit("Kein Installer in davebox-pakete gefunden – erst python paket/windows/bauen.py")
        setup = liste[-1]
    print("Installer:", setup.name, f"({setup.stat().st_size / 1e6:.0f} MB)")
    stand = setup.stem.replace("DaveBox-Setup-", "")
    notiz = (f"Dave Box für Windows (Stand {stand}). Installieren ohne Administratorrechte; danach aktualisiert "
             "sich die App von selbst. Wer eine ältere Dave Box für Windows hat, installiert einfach drüber – "
             "Spiele, Spielstände und Einstellungen bleiben.")
    with tempfile.TemporaryDirectory() as t:
        ziel = Path(t) / NAME
        shutil.copy2(setup, ziel)
        if gh("release", "view", TAG, pruefen=False).returncode:
            gh("release", "create", TAG, str(ziel), "--prerelease", "--title", "Dave Box für Windows", "--notes", notiz)
        else:
            gh("release", "upload", TAG, str(ziel), "--clobber")
            gh("release", "edit", TAG, "--notes", notiz)
    print(f"Fertig: https://github.com/{REPO}/releases/download/{TAG}/{NAME}")


if __name__ == "__main__":
    main()
