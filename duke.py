"""Duke Nukem 3D mit EDuke32 (vierte Engine neben DOSBox, ScummVM und DevilutionX).

Duke Nukem 3D (1996) laeuft in DOSBox nur auf schnellen Rechnern flüssig – auf dem Miyoo Mini
gar nicht. EDuke32 ist ein Nachbau der Build-Engine (https://www.eduke32.com, GPL-2.0 + BUILD-
Lizenz von Ken Silverman, nicht-kommerziell) und spielt die Original-Daten direkt: DUKE3D.GRP
(+ DUKE.RTS). Die Dave Box installiert Duke 3D wie jedes DOS-Spiel; liegt im Spiel eine DUKE3D.GRP
und ist EDuke32 da, startet sie es damit statt mit DOSBox – egal, woher das Spiel kam.

Windows: wird mitgeliefert (paket/gemeinsam.py, eduke32_beilegen) nach <app>/eduke32/.
Pi: /usr/bin/eduke32 (selbst gebaut, werkzeuge/pi/nachruesten).
Miyoo: Miyoo-Mini-Fassung aus der Onion-Ports-Sammlung, gestartet ueber miyoo/eduke32/eduke32_start.sh.
"""
import os
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
WIN_URL = "https://dukeworld.com/eduke32/synthesis/latest/eduke32_win64_20261211-10676-1ca05156a.7z"
WIN_SHA256 = "972e88d9d2f304ba67189e50afe3f1821b1336e56fbad0768b39c811a57432b3"
MIYOO = os.environ.get("DAVEBOX_MIYOO") == "1"


def programm(suchen):
    """Pfad zu EDuke32 (Miyoo: Startskript) oder None. suchen(name) = programm_suchen des Servers."""
    if MIYOO:
        skript = HIER.parent / "eduke32" / "eduke32_start.sh"
        return str(skript) if skript.exists() else None
    if sys.platform == "win32":
        exe = HIER / "eduke32" / "eduke32.exe"
        return str(exe) if exe.exists() else None
    return suchen("eduke32")


def grp_finden(wurzel):
    """DUKE3D.GRP im Laufwerk C: eines Spiels (Gross-/Kleinschreibung egal) oder None."""
    wurzel = Path(wurzel)
    if not wurzel.is_dir():
        return None
    for tiefe, muster in enumerate(("*", "*/*", "*/*/*")):
        for p in wurzel.glob(muster):
            if p.name.lower() == "duke3d.grp" and p.is_file():
                return p
    return None


def befehl(prog, grp, spielordner):
    """Startbefehl. spielordner: Einstellungen und Spielstaende dieses Spiels."""
    grp = Path(grp)
    args = ["-j", str(grp.parent), "-gamegrp", grp.name, "-nosetup"]
    if MIYOO:   # das Skript legt die Miyoo-Einstellungen an und startet mit -usecwd darin
        return ["sh", prog, str(spielordner)] + args
    return [prog, "-usecwd"] + args
