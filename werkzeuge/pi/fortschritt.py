"""Dave Box - ungefaehre Prozentanzeige fuer die Einrichtung auf dem Pi.

Aufruf:  python fortschritt.py [ssh-ziel]     (Standard: davebox)
Fragt alle 15 s per SSH das Einrichtungs-Log ab und zeigt einen Balken.
Die Prozente sind geschaetzt (nach typischer Dauer der Schritte auf einem Pi 5 mit 1 GB).
"""
import subprocess
import sys
import time

ZIEL = sys.argv[1] if len(sys.argv) > 1 else "davebox"
LOG = "/var/log/davebox-einrichten.log"
BAU = "/var/tmp/davebox-dosbox-bau/bau.log"

# Schritt -> (Start-%, End-%)  -- grob nach Zeitbedarf gewichtet
SCHRITTE = [
    ("wird eingerichtet", 0, 1),
    ("Paketlisten und Updates", 1, 5),
    ("Pakete installieren", 5, 25),
    ("Dave-Box-Code", 25, 26),
    ("Datenordner", 26, 26),
    ("Gruppen und sudo", 26, 27),
    ("SSH", 27, 27),
    ("Gamepads", 27, 28),
    ("Bildschirm und Touch", 28, 29),
    ("DOSBox Staging", 29, 90),
    ("Python-Pakete", 90, 93),
    ("Autostart", 93, 95),
    ("Demoszene", 95, 98),
    ("Pruefung", 98, 99),
    ("FERTIG", 100, 100),
]

# Reihenfolge wie in image/einrichten.sh (wird einzeln installiert)
PAKETE = ("labwc wlrctl wlr-randr xwayland chromium fonts-dejavu fonts-noto-color-emoji "
          "pipewire pipewire-pulse pipewire-alsa wireplumber alsa-utils network-manager bluez "
          "openssh-server avahi-daemon git curl 7zip util-linux libinput-tools python3 python3-pip "
          "python3-venv python3-evdev python3-pil scummvm chromium-browser p7zip-full").split()

FERN = (
    f"S=$(systemctl is-active davebox-erststart 2>/dev/null); echo \"DIENST $S\"; "
    f"sudo grep -E '=== \\[davebox\\]' {LOG} | tail -1; "
    f"sudo grep -E '^\\[dosbox\\]' {LOG} | tail -1; "
    f"sudo awk '/=== \\[davebox\\] Pakete installieren/{{f=1}} /=== \\[davebox\\] Dave-Box-Code/{{f=0}} "
    f"f&&/newly installed/{{n+=$3}} f&&/^Setting up/{{s++}} END{{print \"APT\", n+0, s+0}}' {LOG}; "
    f"echo \"APTJETZT $(ps -o args= -C apt-get | tail -1)\"; "
    f"sudo tail -c 3000 {BAU} 2>/dev/null | grep -o '\\[[0-9]*/[0-9]*\\]' | tail -1 | sed 's/^/NINJA /'"
)


def abfragen():
    try:
        r = subprocess.run(["ssh", "-o", "ConnectTimeout=8", "-o", "BatchMode=yes", ZIEL, FERN],
                           capture_output=True, text=True, timeout=40)
        return r.stdout
    except Exception as e:  # noqa: BLE001
        return f"FEHLER {e}"


def auswerten(text):
    dienst, schritt, dosbox, apt, ninja, jetzt = "", "", "", (0, 0), None, ""
    for z in text.splitlines():
        if z.startswith("DIENST "):
            dienst = z[7:].strip()
        elif z.startswith("=== [davebox]"):
            schritt = z[14:].strip()
        elif z.startswith("[dosbox]"):
            dosbox = z[9:].strip()
        elif z.startswith("APT "):
            t = z.split()
            apt = (int(t[1]), int(t[2]))
        elif z.startswith("APTJETZT "):
            jetzt = z.split()[-1] if len(z.split()) > 1 else ""
        elif z.startswith("NINJA "):
            a, b = z[7:].strip("[]").split("/")
            ninja = (int(a), int(b))
    if not schritt:
        return None, dienst, "noch kein Log"
    lo, hi, name = 0, 0, schritt
    for k, a, b in SCHRITTE:
        if k in schritt:
            lo, hi = a, b
    teil = 0.0
    info = schritt
    if "Pakete installieren" in schritt and jetzt in PAKETE:
        i = PAKETE.index(jetzt)
        teil = i / len(PAKETE)
        info += f"  [{i + 1}/{len(PAKETE)}: {jetzt}]"
    if "DOSBox" in schritt:
        # 29-33 Bauwerkzeuge, 33-35 Quelltext, 35-88 Kompilieren, 88-90 Einbauen
        if "Einbauen" in dosbox:
            teil = 59 / 61
        elif ninja and ("Bauen" in dosbox or "Auslagerung" in dosbox):
            teil = (6 + 53 * ninja[0] / ninja[1]) / 61
            info += f"  [Kompilieren {ninja[0]}/{ninja[1]}]"
        elif "Quelltext" in dosbox or "Bauen" in dosbox or "Auslagerung" in dosbox:
            teil = 5 / 61
        if "vcpkg" in dosbox:
            info += "  (vcpkg - dauert laenger)"
    return lo + (hi - lo) * teil, dienst, info


def main():
    print(f"Dave-Box-Einrichtung auf {ZIEL} - Strg+C beendet nur diese Anzeige.\n")
    while True:
        p, dienst, info = auswerten(abfragen())
        uhr = time.strftime("%H:%M:%S")
        if p is None:
            print(f"\r{uhr}  {info} (Dienst: {dienst or '?'})".ljust(110), end="", flush=True)
        else:
            voll = int(p / 2.5)
            balken = "#" * voll + "-" * (40 - voll)
            print(f"\r{uhr}  [{balken}] {p:5.1f}%  {info}"[:140].ljust(140), end="", flush=True)
        if dienst and dienst not in ("activating", "active") and p is not None:
            print(f"\n\nEinrichtungsdienst ist jetzt: {dienst}. Ende der Anzeige.")
            break
        time.sleep(15)


if __name__ == "__main__":
    main()
