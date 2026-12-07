#!/usr/bin/env python3
"""Dave Box als Desktop-Programm starten (Windows-Installer; laeuft auch unter Linux-Desktops).

Startet den Server der Dave Box (server.py) mit eigenem Datenordner im Benutzerprofil
und zeigt die Oberflaeche im Vollbild: Edge/Chrome/Chromium im App-Modus mit eigenem
Browser-Profil (Gamepad, Musik ohne Klick, keine Adressleiste) – so wie Chromium im Kiosk
auf dem Raspberry Pi. Schliesst man das Fenster, endet auch der Server; „Dave Box beenden“
im Dave-Menue beendet den Server, dann schliesst sich das Fenster.

Aufbau des installierten Programms:
    <programm>/app/server.py, web/, dosbox/, scummvm/, 7zip/ ...
    <programm>/app/davebox_start.py   (diese Datei)
    <programm>/python/                (eigenes Python)

Daten (Spiele, Spielstaende, Einstellungen, KI-Schluessel) liegen nie im Programmordner:
    Windows  %LOCALAPPDATA%\\DaveBox
    Linux    $XDG_DATA_HOME/davebox  (sonst ~/.local/share/davebox)
Mit DAVEBOX_DATEN laesst sich ein anderer Ordner waehlen.

Aufruf:  davebox_start.py [--fenster] [--port N] [--nur-server]
"""
import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

APP = Path(__file__).resolve().parent
if not (APP / "server.py").exists() and (APP.parent / "server.py").exists():
    APP = APP.parent                     # aus dem Quellordner (paket/) gestartet
WIN = sys.platform == "win32"


def daten_ordner():
    if os.environ.get("DAVEBOX_DATEN"):
        return Path(os.environ["DAVEBOX_DATEN"])
    if WIN:
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "DaveBox"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "davebox"


DATEN = daten_ordner()


def log(text):
    try:
        with open(DATEN / "start.log", "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + text + "\n")
    except OSError:
        pass


def fehler_zeigen(text):
    """Ohne Konsole (pythonw) sieht man print nicht – deshalb ein Meldungsfenster."""
    log("FEHLER: " + text)
    if WIN:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, "Dave Box", 0x10)
    else:
        for prog in (["zenity", "--error", "--title=Dave Box", f"--text={text}"],
                     ["kdialog", "--error", text, "--title", "Dave Box"],
                     ["notify-send", "Dave Box", text]):
            if shutil.which(prog[0]):
                subprocess.run(prog)
                break
        print(text, file=sys.stderr)


# ---------------------------------------------------------------- Server

def antwortet(port, zeit=1.5):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/status", timeout=zeit) as r:
            return r.status == 200
    except Exception:
        return False


def port_frei(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def freier_port(wunsch):
    for p in [wunsch, *range(8643, 8700)]:
        if port_frei(p):
            return p
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def python_fuer_server():
    """Server mit python(.exe) statt pythonw starten – aber ohne Konsolenfenster (siehe Popen)."""
    exe = Path(sys.executable)
    if WIN and exe.name.lower() == "pythonw.exe" and (exe.parent / "python.exe").exists():
        return str(exe.parent / "python.exe")
    return str(exe)


def server_starten(port):
    umgebung = dict(os.environ, DAVEBOX_DESKTOP="1", DAVEBOX_DATEN=str(DATEN), PYTHONIOENCODING="utf-8",
                    PYTHONDONTWRITEBYTECODE="1")
    umgebung.pop("DAVEBOX_ATTRAPPE", None)
    if not WIN and _zertifikate() and "SSL_CERT_FILE" not in umgebung:
        umgebung["SSL_CERT_FILE"] = _zertifikate()     # eigenes Python findet sonst evtl. keine Zertifikate
    datei = DATEN / "server.log"
    try:
        if datei.stat().st_size > 5_000_000:      # jede Anfrage steht im Log – nicht endlos wachsen lassen
            datei.replace(DATEN / "server.alt.log")
    except OSError:
        pass
    ausgabe = open(datei, "a", encoding="utf-8", errors="replace")
    ausgabe.write(f"\n===== {time.strftime('%Y-%m-%d %H:%M:%S')} Start auf Port {port}\n")
    ausgabe.flush()
    extra = {}
    if WIN:
        extra["creationflags"] = 0x08000000          # CREATE_NO_WINDOW
    return subprocess.Popen([python_fuer_server(), str(APP / "server.py"), "--port", str(port)],
                            cwd=str(APP), env=umgebung, stdout=ausgabe, stderr=subprocess.STDOUT,
                            stdin=subprocess.DEVNULL, **extra)


def _zertifikate():
    try:
        import certifi
        return certifi.where()
    except Exception:
        return None


# ---------------------------------------------------------------- Fenster

def _windows_programme():
    kandidaten = []
    for basis in filter(None, (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"),
                               os.environ.get("LOCALAPPDATA"))):
        kandidaten += [Path(basis) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
                       Path(basis) / "Google" / "Chrome" / "Application" / "chrome.exe",
                       Path(basis) / "Chromium" / "Application" / "chrome.exe",
                       Path(basis) / "BraveSoftware" / "Brave-Browser" / "Application" / "brave.exe"]
    try:
        import winreg
        for name in ("msedge.exe", "chrome.exe"):
            for wurzel in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
                try:
                    with winreg.OpenKey(wurzel, rf"Software\Microsoft\Windows\CurrentVersion\App Paths\{name}") as k:
                        kandidaten.append(Path(winreg.QueryValue(k, None)))
                except OSError:
                    pass
    except ImportError:
        pass
    return kandidaten


def browser_finden():
    """-> (art, programm): art 'chromium' (Edge/Chrome/Chromium/Brave) oder 'firefox'."""
    if os.environ.get("DAVEBOX_BROWSER"):
        p = os.environ["DAVEBOX_BROWSER"]
        return ("firefox" if "firefox" in p.lower() else "chromium"), p
    if WIN:
        for p in _windows_programme():
            if p.exists():
                return "chromium", str(p)
    else:
        for name in ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable",
                     "microsoft-edge", "microsoft-edge-stable", "brave-browser"):
            p = shutil.which(name)
            if p:
                return "chromium", p
    for name in ("firefox", "firefox-esr"):
        p = shutil.which(name)
        if p:
            return "firefox", p
    return None, None


def fenster_starten(port, im_fenster):
    url = f"http://127.0.0.1:{port}/"
    art, prog = browser_finden()
    if not prog:
        log("Kein Chromium/Edge/Chrome/Firefox gefunden – Standardbrowser")
        import webbrowser
        webbrowser.open(url)
        return None
    profil = DATEN / "fenster" / art
    profil.mkdir(parents=True, exist_ok=True)
    if art == "firefox":
        befehl = [prog, "--profile", str(profil), "--no-remote", *([] if im_fenster else ["--kiosk"]), url]
    else:
        befehl = [prog, f"--user-data-dir={profil}", f"--app={url}",
                  "--no-first-run", "--no-default-browser-check", "--disable-sync",
                  "--autoplay-policy=no-user-gesture-required",   # Musik der Oberflaeche ohne ersten Klick
                  "--disable-features=Translate,msEdgeTranslate,EdgeCollections,msUndersideButton",
                  "--disable-pinch", "--overscroll-history-navigation=0",
                  "--hide-crash-restore-bubble", "--noerrdialogs",
                  "--window-size=1280,800"]
        if not im_fenster:
            befehl.insert(3, "--start-fullscreen")
    log("Fenster: " + " ".join(befehl))
    return subprocess.Popen(befehl, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def beenden(proz):
    if proz and proz.poll() is None:
        proz.terminate()
        try:
            proz.wait(5)
        except subprocess.TimeoutExpired:
            proz.kill()


# ---------------------------------------------------------------- Ablauf

def main():
    ap = argparse.ArgumentParser(description="Dave Box starten")
    ap.add_argument("--fenster", action="store_true", help="im Fenster statt im Vollbild")
    ap.add_argument("--port", type=int, default=int(os.environ.get("DAVEBOX_PORT", 8642)))
    ap.add_argument("--nur-server", action="store_true", help="nur den Server starten (kein Fenster)")
    a = ap.parse_args()
    DATEN.mkdir(parents=True, exist_ok=True)

    # Laeuft die Dave Box schon? Dann nur ein weiteres Fenster zeigen.
    lauf = DATEN / "laeuft.json"
    try:
        alt = json.loads(lauf.read_text(encoding="utf-8"))
        if antwortet(alt["port"]):
            log(f"Server laeuft schon auf Port {alt['port']}")
            if not a.nur_server:
                fenster_starten(alt["port"], a.fenster)
            return 0
    except Exception:
        pass

    port = freier_port(a.port)
    server = server_starten(port)
    lauf.write_text(json.dumps({"port": port, "pid": server.pid}), encoding="utf-8")
    for _ in range(300):
        if antwortet(port, 0.5):
            break
        if server.poll() is not None:
            fehler_zeigen(f"Der Server der Dave Box ist beim Start abgestürzt.\nNäheres in {DATEN / 'server.log'}")
            return 1
        time.sleep(0.1)
    else:
        fehler_zeigen(f"Der Server der Dave Box antwortet nicht.\nNäheres in {DATEN / 'server.log'}")
        beenden(server)
        return 1
    log(f"Server auf Port {port} (pid {server.pid})")

    fenster = None if a.nur_server else fenster_starten(port, a.fenster)
    try:
        while True:
            time.sleep(0.5)
            code = server.poll()
            if code == 3:                            # „Neu starten“ im Dave-Menue: nur den Server
                log("Server-Neustart")
                server = server_starten(port)
                lauf.write_text(json.dumps({"port": port, "pid": server.pid}), encoding="utf-8")
                continue
            if code is not None:
                log(f"Server beendet ({code})")
                break
            if fenster is not None and fenster.poll() is not None:
                log("Fenster geschlossen")
                break
    except KeyboardInterrupt:
        pass
    finally:
        beenden(fenster)
        beenden(server)
        try:
            lauf.unlink()
        except OSError:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
