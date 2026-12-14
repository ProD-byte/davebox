"""Baut eine frische Dave-OS-SD-Karte für den Miyoo Mini Plus (ohne Onion).

Aufruf (Windows):  python karte_bauen.py E: --loeschen
  --loeschen   löscht vorher ALLES auf der Karte (sonst wird nur ergänzt/überschrieben)

Quellen:
  davebox/miyoo/*/paket      selbst gebaute Teile (Python, Oberfläche, DOSBox)
  davebox/miyoo/system       Start von Dave OS (updater, boot.sh)
  davebox (Code)             der Dave-Box-Server
  davebox/dev                die Spiele aus der Dave Box auf dem PC
  GERAETEDATEIEN             Herstellerdateien (miyoo/, WLAN-Treiber) und die Onion-Helfer
                             (keymon, batmon, dropbear, bftpd ...), von einer Onion-Karte gesichert
"""
import argparse
import os
import shutil
import stat
import sys
import time
from pathlib import Path

HIER = Path(__file__).resolve().parent
DAVEBOX = HIER.parent.parent
GERAETEDATEIEN = Path(r"D:\Projekte\Miyoo Mini Plus\geraetedateien")
ONION = GERAETEDATEIEN / "onion-tmp_update"
DEVILUTIONX_PAKET = Path(r"D:\Projekte\Miyoo Mini Plus\werkzeuge\download\devilutionx\auspack\Roms\PORTS\Games\Diablo (DevilutionX)")
EDUKE32_PAKET = Path(r"D:\Projekte\Miyoo Mini Plus\werkzeuge\download\eduke32\miyoo\Roms\PORTS\Games\Duke nukem 3D (eduke32)")
SCUMMVM_PAKET = Path(r"D:\Projekte\Miyoo Mini Plus\werkzeuge\download\scummvm\auspack\App\scummvm")

# Onion-Helfer, die Dave OS (noch) mitbenutzt
HELFER_BIN = ["keymon", "batmon", "shutdown", "dropbear", "bftpd", "bftpdutmp", "ntpdate", "axp", "read_uuid", "iw", "cpuclock"]
HELFER_LIB = ["libshmvar.so", "libsqlite3.so", "libsqlite3.so.0", "libcrypt.so.1", "libutil.so.1",
              "libnl-3.so.200", "libnl-genl-3.so.200"]          # libnl: für iw (WLAN-Stromsparen aus)
HELFER_CONF = ["passwd", "group", "bftpd.conf", "keymap.json"]

# Dave-Box-Code: alles außer diesen Ordnern
CODE_WEG = {"dev", "dosbox", "scummvm", "miyoo", "paket", "website", "werkzeuge", "status", "__pycache__",
            ".git", "7zip", ".claude"}
# Spieldaten aus dev: nur diese (nichts Persönliches wie ki-zugang.json, keine PC-Zwischenspeicher)
DATEN_MIT = ["spiele.json", "spielzeit.json", "einstellungen.json", "scummvm_freeware.json", "cover", "icons",
             "bildcache", "laufwerke", "cd", "disketten", "handbuecher", "installquellen", "scummvm",
             "spielstaende", "devilutionx"]


# leer anzulegen (relativ zur Kartenwurzel)
LEERE_ORDNER = [".tmp_update/etc/dropbear", ".tmp_update/logs", "DaveOS/daten"]
LEERE_DATEIEN = [".tmp_update/config/.noGameSwitcher"]


def plan(ziel, daten=True):
    """-> Liste (quelle, ziel, nur_lf). daten=False: ohne Spiele/Daten aus dev (frische Karte, Flasher-Paket)"""
    p = []

    def ordner(q, z, weg=()):
        for d in sorted(q.rglob("*")):
            if d.is_file() and not any(t in weg for t in d.relative_to(q).parts):
                p.append((d, z / d.relative_to(q), d.suffix == ".sh"))

    t = ziel / ".tmp_update"
    p.append((HIER / "updater", t / "updater", True))
    for n in HELFER_BIN:
        p.append((ONION / "bin" / n, t / "bin" / n, n == "shutdown"))
    for n in HELFER_LIB:
        p.append((ONION / "lib" / n, t / "lib" / n, False))
    for n in HELFER_CONF:
        p.append((ONION / "config" / n, t / "config" / n, n in ("passwd", "group", "bftpd.conf")))
    ordner(GERAETEDATEIEN / "miyoo", ziel / "miyoo")
    p.append((GERAETEDATEIEN / "8188fu.ko", ziel / "8188fu.ko", False))

    d = ziel / "DaveOS"
    p.append((HIER / "boot.sh", d / "system" / "boot.sh", True))
    ordner(DAVEBOX / "miyoo" / "python" / "paket" / "DaveOS" / "python", d / "python")
    ordner(DAVEBOX / "miyoo" / "oberflaeche" / "paket" / "DaveOS" / "oberflaeche", d / "oberflaeche")
    ordner(DAVEBOX / "miyoo" / "dosbox" / "paket" / "DaveOS" / "dosbox", d / "dosbox")
    ordner(DAVEBOX / "miyoo" / "musik" / "paket" / "DaveOS" / "musik", d / "musik")
    ordner(DAVEBOX / "web" / "klang", d / "klang")                    # Geräusche (CD-Laufwerk)
    # ScummVM: offizielle Miyoo-Mini-Fassung (scummvm.org, GPL), dazu unser Startskript
    ordner(SCUMMVM_PAKET, d / "scummvm")
    p.append((DAVEBOX / "miyoo" / "scummvm" / "scummvm_start.sh", d / "scummvm" / "scummvm_start.sh", True))
    # Diablo: offizielle Miyoo-Mini-Fassung von DevilutionX (github.com/diasurgical/DevilutionX), dazu unser Startskript
    ordner(DEVILUTIONX_PAKET, d / "devilutionx")
    p.append((DAVEBOX / "miyoo" / "devilutionx" / "diablo_start.sh", d / "devilutionx" / "diablo_start.sh", True))
    # Duke Nukem 3D: EDuke32 aus der Onion-Ports-Sammlung (github.com/OnionUI/Ports-Collection), dazu unser Startskript
    ordner(EDUKE32_PAKET, d / "eduke32", weg={"_required_files.txt"})
    p.append((DAVEBOX / "miyoo" / "eduke32" / "eduke32_start.sh", d / "eduke32" / "eduke32_start.sh", True))
    for e in sorted(DAVEBOX.iterdir()):
        if e.name in CODE_WEG or e.name.startswith("."):
            continue
        if e.is_dir():
            ordner(e, d / "davebox" / e.name, weg={"__pycache__"})
        elif e.suffix not in (".pyc", ".log"):
            p.append((e, d / "davebox" / e.name, False))
    # Stand fürs „Über“-Fenster (der Miyoo hat kein Git): „2026.12.13+6579088“
    import subprocess, time
    commit = subprocess.run(["git", "-C", str(DAVEBOX), "log", "-1", "--format=%h"], capture_output=True,
                            text=True).stdout.strip() or "unbekannt"
    stand = Path(r"D:\Projekte\_temp\davebox-miyoo-VERSION.txt")
    stand.write_text(f"{time.strftime('%Y.%m.%d')}+{commit}\n", encoding="utf-8")
    p.append((stand, d / "davebox" / "VERSION.txt", False))
    for n in (DATEN_MIT if daten else []):
        q = DAVEBOX / "dev" / n
        if q.is_dir():
            ordner(q, d / "daten" / n)
        elif q.exists():
            p.append((q, d / "daten" / n, False))
    return p


def loeschen(ziel):
    def schreibbar(f, pfad, _):
        os.chmod(pfad, stat.S_IWRITE)
        f(pfad)
    for e in ziel.iterdir():
        if e.name == "System Volume Information":
            continue
        print(f"  lösche {e.name}", flush=True)
        if e.is_dir():
            shutil.rmtree(e, onerror=schreibbar)
        else:
            os.chmod(e, stat.S_IWRITE)
            e.unlink()


def main():
    a = argparse.ArgumentParser()
    a.add_argument("laufwerk")
    a.add_argument("--loeschen", action="store_true")
    arg = a.parse_args()
    ziel = Path(arg.laufwerk.rstrip("\\/") + "\\")
    if not ziel.exists() or ziel.drive.upper() in ("C:", "D:"):
        sys.exit(f"{ziel} ist keine SD-Karte.")
    p = plan(ziel)
    fehlt = [q for q, _, _ in p if not q.exists()]
    if fehlt:
        sys.exit("Es fehlen Quellen:\n" + "\n".join(map(str, fehlt[:20])))
    gesamt = sum(q.stat().st_size for q, _, _ in p)
    print(f"Dave OS auf {ziel}: {len(p)} Dateien, {gesamt / 2**30:.2f} GB", flush=True)
    if arg.loeschen:
        print("Lösche die Karte ...", flush=True)
        loeschen(ziel)
    fertig, start, letzte = 0, time.time(), 0
    for q, z, nur_lf in p:
        z.parent.mkdir(parents=True, exist_ok=True)
        if nur_lf:
            z.write_bytes(q.read_bytes().replace(b"\r\n", b"\n"))
        else:
            shutil.copyfile(q, z)
        fertig += q.stat().st_size
        if time.time() - letzte > 5:
            letzte = time.time()
            rate = fertig / max(letzte - start, 1)
            pz = fertig / gesamt * 100
            balken = "#" * int(pz / 2.5) + "-" * (40 - int(pz / 2.5))
            print(f"{time.strftime('%H:%M:%S')}  [{balken}] {pz:5.1f} %  {fertig / 2**30:.2f} von "
                  f"{gesamt / 2**30:.2f} GB, noch etwa {int((gesamt - fertig) / max(rate, 1) / 60)} min", flush=True)
    for leer in LEERE_ORDNER:
        (ziel / leer).mkdir(parents=True, exist_ok=True)
    for leer in LEERE_DATEIEN:
        (ziel / leer).write_bytes(b"")
    print(f"Fertig: 100 % in {int((time.time() - start) / 60)} min. Karte jetzt sicher auswerfen.", flush=True)


if __name__ == "__main__":
    main()
