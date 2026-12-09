"""Gemeinsame Teile der Bauskripte: welche Dateien der Dave Box ins Paket kommen.

Ins Paket kommt nur Programm, nie Benutzerdaten: kein dev/, keine Spiele, keine Schluessel,
keine persoenlichen SSH-Dateien (werkzeuge/ bleibt ganz draussen).
"""
import datetime
import fnmatch
import re
import shutil
import subprocess
from pathlib import Path

PAKET = Path(__file__).resolve().parent
QUELLE = PAKET.parent                     # das Repo davebox/

# Python-Pakete, die der Server nachlaedt (ki_helfer: anthropic, Bilder: Pillow)
PYTHON_PAKETE = ["anthropic", "pillow", "certifi"]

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
    for f in ("LICENSE", "README.md", "ki_wissen.md", "mya_dos.json"):  # ki_wissen.md: Bedienwissen der KI; mya_dos.json: Katalog MyAbandonware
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
