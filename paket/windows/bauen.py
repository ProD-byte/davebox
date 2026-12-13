"""Windows-Installer der Dave Box bauen (Inno Setup 6).

    python paket/windows/bauen.py [--ausgabe ORDNER] [--arbeit ORDNER]

Ablauf:
 1. eingebettetes Python 3.12 (python.org, amd64) entpacken und fuer app/ einrichten
 2. anthropic, Pillow, certifi, ctranslate2, sentencepiece als Windows-Wheels hineinlegen (pip --target, keine Kompilierung)
 3. Server, web/, DOSBox Staging (dosbox/windows), ScummVM (scummvm/windows), 7-Zip,
    DevilutionX und der Offline-Uebersetzer (Argos-Modelle en<->de) dazu
 4. Symbol zeichnen, Inno Setup (ISCC.exe) aufrufen -> DaveBox-Setup-<version>.exe

Version: steht im Repo eine Datei VERSION („1.0.00 Beta“), gilt diese Nummer (Dateiname
DaveBox-Setup-1.0.00-Beta.exe, Dateiversion 1.0.0.0). Ohne VERSION: Datum + Commit wie bisher.

Installiert wird pro Benutzer (keine Admin-Rechte) nach %LOCALAPPDATA%\\Programs\\DaveBox,
die Daten kommen beim ersten Start nach %LOCALAPPDATA%\\DaveBox (davebox_start.py).
"""
import argparse
import os
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent))
import gemeinsam  # noqa: E402

def versionsnummer():
    """(anzeige, numerisch, fuer_dateiname) aus VERSION – oder None, solange es keine Nummer gibt."""
    sys.path.insert(0, str(gemeinsam.QUELLE))
    try:
        import updates
        n = updates.versionsnummer(gemeinsam.QUELLE)
    except Exception:
        return None
    if not n:
        return None
    zahlen = [str(int(x)) for x in n.split()[0].split(".") if x.isdigit()][:4]
    return n, ".".join(zahlen + ["0"] * (4 - len(zahlen))), n.replace(" ", "-")


PY_VERSION = "3.12.10"
PY_URL = f"https://www.python.org/ftp/python/{PY_VERSION}/python-{PY_VERSION}-embed-amd64.zip"


def iscc_finden():
    for basis in (os.environ.get("LOCALAPPDATA", ""), os.environ.get("ProgramFiles(x86)", ""), os.environ.get("ProgramFiles", "")):
        for unter in ("Programs/Inno Setup 6", "Inno Setup 6"):
            p = Path(basis) / unter / "ISCC.exe"
            if p.exists():
                return p
    return shutil.which("iscc")


def laden(url, ziel):
    if not ziel.exists():
        print("  lade", url)
        ziel.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(url, ziel)
    return ziel


def python_einrichten(ordner, cache):
    zip_ = laden(PY_URL, cache / Path(PY_URL).name)
    with zipfile.ZipFile(zip_) as z:
        z.extractall(ordner)
    # ._pth: app/ und Lib/site-packages in den Suchpfad, site einschalten
    pth = next(ordner.glob("python*._pth"))
    stdlib_zip = next(ordner.glob("python3*.zip")).name
    pth.write_text(f"{stdlib_zip}\n.\nLib\\site-packages\n..\\app\nimport site\n", encoding="ascii")
    ziel = ordner / "Lib" / "site-packages"
    ziel.mkdir(parents=True, exist_ok=True)
    kurz = PY_VERSION.rsplit(".", 1)[0]
    subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check",
                    "--target", str(ziel), "--platform", "win_amd64", "--python-version", kurz,
                    "--implementation", "cp", "--only-binary=:all:", *gemeinsam.PYTHON_PAKETE], check=True)
    shutil.rmtree(ziel / "bin", ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--arbeit", default=r"D:\Projekte\_temp\davebox-paket\windows")
    ap.add_argument("--ausgabe", default=str(gemeinsam.QUELLE.parent / "davebox-pakete"))
    a = ap.parse_args()
    arbeit, ausgabe = Path(a.arbeit), Path(a.ausgabe)
    stamm = arbeit / "DaveBox"
    if stamm.exists():
        shutil.rmtree(stamm)
    stamm.mkdir(parents=True)
    version, commit = gemeinsam.version()
    numerisch, dateiname = version, version
    nummer = versionsnummer()
    if nummer:
        version, numerisch, dateiname = nummer
    print(f"Dave Box {version}+{commit} für Windows")

    print("1/4 Python")
    python_einrichten(stamm / "python", arbeit.parent / "dl")
    print("2/4 Programm")
    gemeinsam.app_kopieren(stamm / "app", "windows")
    gemeinsam.uebersetzer_beilegen(stamm / "app", arbeit.parent / "dl")       # Offline-Uebersetzer en<->de
    gemeinsam.devilutionx_beilegen(stamm / "app", arbeit.parent / "dl")      # Diablo / Hellfire
    gemeinsam.eduke32_beilegen(stamm / "app", arbeit.parent / "dl")         # Duke Nukem 3D
    if not (stamm / "app" / "dosbox" / "windows" / "dosbox.exe").exists():
        raise SystemExit("dosbox/windows/dosbox.exe fehlt (DOSBox Staging >= 0.83 mit Webserver hineinlegen)")
    subprocess.run([str(stamm / "python" / "python.exe"), "-m", "compileall", "-q", "-j", "0", str(stamm / "app"),
                    str(stamm / "python" / "Lib")], check=False)
    print("3/4 Symbol")
    subprocess.run([sys.executable, str(HIER.parent / "symbol.py"), str(stamm)], check=True)
    for weg in ("davebox.png",):
        (stamm / weg).unlink(missing_ok=True)
    # Dave-Box-Flasher (SD-Karte fuer den Pi schreiben) – eigenes kleines Programm, fragt beim Start per UAC
    subprocess.run([sys.executable, str(HIER.parent / "flasher" / "bauen.py"), "--ausgabe", str(stamm)], check=True)

    print("4/4 Inno Setup")
    iscc = iscc_finden()
    if not iscc:
        raise SystemExit("Inno Setup 6 (ISCC.exe) nicht gefunden – https://jrsoftware.org/isdl.php")
    ausgabe.mkdir(parents=True, exist_ok=True)
    subprocess.run([str(iscc), "/Q", f"/DQuelle={stamm}", f"/DVersion={version}", f"/DCommit={commit}",
                    f"/DVersionNum={numerisch}", f"/DDateiVersion={dateiname}",
                    f"/O{ausgabe}", str(HIER / "davebox.iss")], check=True)
    setup = ausgabe / f"DaveBox-Setup-{dateiname}.exe"
    print("fertig:", setup, f"({setup.stat().st_size / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
