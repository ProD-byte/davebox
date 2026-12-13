"""Gemeinsame Teile der Bauskripte: welche Dateien der Dave Box ins Paket kommen.

Ins Paket kommt nur Programm, nie Benutzerdaten: kein dev/, keine Spiele, keine Schluessel,
keine persoenlichen SSH-Dateien (werkzeuge/ bleibt ganz draussen).
"""
import datetime
import fnmatch
import re
import shutil
import subprocess
import sys
from pathlib import Path

PAKET = Path(__file__).resolve().parent
QUELLE = PAKET.parent                     # das Repo davebox/

# Python-Pakete, die der Server nachlaedt (ki_helfer: anthropic, Bilder: Pillow)
PYTHON_PAKETE = ["anthropic", "pillow", "certifi", "ctranslate2", "sentencepiece"]   # KI-Helfer, Bilder, Offline-Uebersetzer

# nie ins Paket, auch wenn es im Ordner liegt
SPERRE = ["dev", "Spiele", "status", "website", "werkzeuge", "paket", ".git", "__pycache__", "*.pyc",
          "*.key", "*.pem", "id_*", ".env", "authorized_keys", "AKDB.txt", "*.log", "dosbox_with_debugger*",
          "ki_postfach", "spiele.json", "einstellungen.json"]


def gesperrt(name):
    return any(fnmatch.fnmatch(name, m) for m in SPERRE)


def version():
    """Version = Datum + Commit (z. B. 2026.12.07+02a1145)."""
    try:
        h = subprocess.run(["git", "-C", str(QUELLE), "log", "-1", "--format=%h|%cs"], capture_output=True,
                           text=True, check=True).stdout.strip()
        commit, tag = h.split("|")
        return tag.replace("-", "."), commit
    except Exception:
        return datetime.date.today().strftime("%Y.%m.%d"), "lokal"


def app_kopieren(ziel, plattform):
    """Server + Oberflaeche + mitgelieferte Programme der Plattform nach <ziel> (= <programm>/app)."""
    ziel = Path(ziel)
    if ziel.exists():
        shutil.rmtree(ziel)
    ziel.mkdir(parents=True)
    for p in sorted(QUELLE.glob("*.py")):
        if not gesperrt(p.name):
            shutil.copy2(p, ziel / p.name)
    shutil.copy2(PAKET / "davebox_start.py", ziel / "davebox_start.py")
    for f in ("LICENSE", "README.md", "ki_wissen.md", "mya_dos.json", "neuigkeiten.json"):  # ki_wissen.md: Bedienwissen der KI; mya_dos.json: Katalog MyAbandonware
        shutil.copy2(QUELLE / f, ziel / f)
    ignor = lambda _o, namen: [n for n in namen if gesperrt(n)]
    shutil.copytree(QUELLE / "web", ziel / "web", ignore=ignor)
    for prog in ("dosbox", "scummvm", "7zip"):
        q = QUELLE / prog / plattform
        if q.is_dir():
            shutil.copytree(q, ziel / prog / plattform, ignore=ignor, symlinks=True)
        else:
            print(f"  Hinweis: {prog}/{plattform} fehlt – das Paket nimmt dann das {prog} des Systems")
    v, c = version()
    (ziel / "VERSION.txt").write_text(f"{v}+{c}\n", encoding="utf-8")
    (ziel / "QUELLTEXT.txt").write_text(
        "Dave Box – GPL-3.0. Quelltext: https://github.com/ProD-byte/davebox\n"
        "Mitgeliefert (eigene Lizenzen, Texte in den Ordnern):\n"
        "  DOSBox Staging (GPL-2.0+): https://github.com/dosbox-staging/dosbox-staging\n"
        "  ScummVM (GPL-3.0+):        https://github.com/scummvm/scummvm\n"
        "  7-Zip (LGPL/BSD):          https://www.7-zip.org/\n"
        "  DevilutionX (Sustainable Use License, nicht-kommerziell): https://github.com/diasurgical/devilutionX\n"
        "  EDuke32 (GPL-2.0 + BUILD-Lizenz, nicht-kommerziell): https://www.eduke32.com\n"
        "  Argos-Translate-Modelle (OPUS-MT, CC BY 4.0): https://github.com/argosopentech/argos-translate\n"
        "  CTranslate2 (MIT), SentencePiece (Apache-2.0)\n"
        "  Python (PSF):              https://www.python.org/\n", encoding="utf-8")
    pruefen(ziel)
    return ziel


def pruefen(ziel):
    """Sicherheitsnetz: keine Schluessel, Spieldaten oder persoenlichen Pfade im Paket."""
    import getpass
    # Schluessel, private SSH-Schluessel und Pfade mit dem Benutzernamen dessen, der gerade baut
    muster = re.compile(r"sk-ant-[A-Za-z0-9_\-]{20,}|BEGIN OPENSSH PRIVATE|[\\/]" + re.escape(getpass.getuser()) + r"[\\/]",
                        re.I)
    schlecht = []
    for p in Path(ziel).rglob("*"):
        if gesperrt(p.name):
            schlecht.append(p)
        elif p.is_file() and p.suffix in (".py", ".js", ".json", ".html", ".txt", ".md", ".css", ".ini", ".conf") \
                and p.stat().st_size < 3_000_000:
            t = p.read_text(encoding="utf-8", errors="ignore")
            if muster.search(t):
                schlecht.append(p)
    if schlecht:
        raise SystemExit("Persoenliches im Paket gefunden – Abbruch:\n  " + "\n  ".join(map(str, schlecht)))


# ---- Mitgebracht ab dem ersten Start (ausser Spielen soll nichts erst nachgeladen werden) ----
# Offline-Uebersetzer: freie Argos-Translate-Modelle (OPUS-MT, CTranslate2), Pruefsummen fest
UEBERSETZER_MODELLE = {
    "en-de": ("https://argos-net.com/v1/translate-en_de-1_3.argosmodel",
              "6cd847f0c06c9c66013e6b0932e07fd54a6d90894659c02bf6c5247b72fb25b1"),
    "de-en": ("https://argos-net.com/v1/translate-de_en-1_3.argosmodel",
              "becc2b0011f8249fcb89be9ecb75ba0d876b1fab93c28ee6ff0420936897d637"),
}


def _laden_geprueft(url, sha, cache):
    import hashlib
    import urllib.request
    cache = Path(cache)
    cache.mkdir(parents=True, exist_ok=True)
    datei = cache / url.rsplit("/", 1)[1]
    if not datei.exists() or hashlib.sha256(datei.read_bytes()).hexdigest() != sha:
        print("  lade", url)
        req = urllib.request.Request(url, headers={"User-Agent": "DaveBox-Paketbau"})
        with urllib.request.urlopen(req, timeout=600) as r:
            datei.write_bytes(r.read())
        if hashlib.sha256(datei.read_bytes()).hexdigest() != sha:
            datei.unlink()
            raise SystemExit(f"Pruefsumme falsch: {url}")
    return datei


def uebersetzer_beilegen(app, cache):
    """Modelle nach <app>/uebersetzer/<von>-<nach>/ (nur model/, sentencepiece.model, metadata.json)."""
    import zipfile
    for paar, (url, sha) in UEBERSETZER_MODELLE.items():
        ziel = Path(app) / "uebersetzer" / paar
        shutil.rmtree(ziel, ignore_errors=True)
        with zipfile.ZipFile(_laden_geprueft(url, sha, cache)) as z:
            for n in z.namelist():
                rest = n.split("/", 1)[1] if "/" in n else ""
                if not rest or n.endswith("/") or not (rest.startswith("model/") or rest in ("sentencepiece.model", "metadata.json")):
                    continue
                (ziel / rest).parent.mkdir(parents=True, exist_ok=True)
                (ziel / rest).write_bytes(z.read(n))


def eduke32_beilegen(app, cache):
    """Windows: EDuke32 (Duke Nukem 3D mit Original-Daten) nach <app>/eduke32/ (nur das Spielprogramm)."""
    sys.path.insert(0, str(QUELLE))
    import duke
    ziel = Path(app) / "eduke32"
    shutil.rmtree(ziel, ignore_errors=True)
    ziel.mkdir(parents=True)
    archiv = _laden_geprueft(duke.WIN_URL, duke.WIN_SHA256, cache)
    sieben = QUELLE / "7zip" / "windows" / "7z.exe"
    subprocess.run([str(sieben), "x", "-y", f"-o{ziel}", str(archiv), "eduke32.exe", "buildlic.txt", "gpl-2.0.txt",
                    "gamecontrollerdb.txt"], check=True, stdout=subprocess.DEVNULL)
    if not (ziel / "eduke32.exe").exists():
        raise SystemExit("eduke32.exe fehlt im Archiv")


def devilutionx_beilegen(app, cache):
    """Windows: DevilutionX (Diablo/Hellfire mit Original-Daten) nach <app>/devilutionx/."""
    import zipfile
    sys.path.insert(0, str(QUELLE))
    import diablo
    ziel = Path(app) / "devilutionx"
    shutil.rmtree(ziel, ignore_errors=True)
    with zipfile.ZipFile(_laden_geprueft(diablo.WIN_URL, diablo.WIN_SHA256, cache)) as z:
        z.extractall(ziel)
    # Zip mit Unterordner? -> flach machen
    exe = next(ziel.rglob("devilutionx.exe"))
    if exe.parent != ziel:
        unter = exe.parent
        for x in list(unter.iterdir()):
            shutil.move(str(x), str(ziel / (x.name + ".neu" if x.name == unter.name else x.name)))
        unter.rmdir()
        for x in ziel.glob("*.neu"):
            x.rename(ziel / x.stem)
