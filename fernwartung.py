"""Dave Box – Fernwartung per SSH.

Zeigt nur an, ob der SSH-Dienst laeuft und unter welcher Adresse die Box
erreichbar ist. Eingerichtet wird SSH einmalig beim Bau des SD-Images mit
werkzeuge/pi_ssh_einrichten.sh (nur Schluessel-Anmeldung, kein Passwort).

Am Windows-PC (Entwicklung) gibt es keinen sshd: dann meldet status()
einfach da=False, und die Oberflaeche zeigt „nicht verfuegbar“.
"""
import getpass
import socket
import subprocess
import sys
import time


def _lauf(befehl, timeout=4):
    try:
        r = subprocess.run(befehl, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout or "").strip()
    except (OSError, subprocess.SubprocessError):
        return -1, ""


def _sshd_laeuft():
    # Debian/Raspberry Pi OS nennt den Dienst "ssh", andere Systeme "sshd"
    for dienst in ("ssh", "sshd"):
        code, aus = _lauf(["systemctl", "is-active", dienst])
        if aus == "active":
            return True
    return False


def _adressen():
    """IPv4-Adressen der Box (ohne 127.x); die erste ist die mit der Standardroute."""
    liste = []
    try:   # Trick: UDP-"Verbindung" verschickt nichts, verraet aber die ausgehende Adresse
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.5)
        s.connect(("192.0.2.1", 9))
        liste.append(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    _, aus = _lauf(["hostname", "-I"])
    for a in aus.split():
        if "." in a and not a.startswith("127.") and a not in liste:
            liste.append(a)
    return liste


class Fernwartung:
    def __init__(self):
        self.da = sys.platform.startswith("linux")
        self._puffer = None
        self._zeit = 0

    def status(self):
        if not self.da:
            return {"da": False}
        if self._puffer and time.time() - self._zeit < 3:
            return self._puffer
        adressen = _adressen()
        self._puffer = {
            "da": True,
            "laeuft": _sshd_laeuft(),
            "benutzer": getpass.getuser(),
            "name": socket.gethostname(),
            "adressen": adressen,
            "ip": adressen[0] if adressen else None,
        }
        self._zeit = time.time()
        return self._puffer
