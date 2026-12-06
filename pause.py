"""Dave Box – laufendes Spiel anhalten und wieder aufnehmen.

Pause heisst: der Spielprozess (DOSBox/ScummVM) wird eingefroren (er rechnet,
spielt und zaehlt nichts mehr) und sein Fenster verschwindet, damit die
Oberflaeche der Dave Box zu sehen ist (Handbuch lesen, Downloads ...).
Weiterspielen holt das Fenster zurueck und taut den Prozess auf.

Windows (Entwicklung): NtSuspendProcess/NtResumeProcess, Fenster minimieren.
Linux (Pi): SIGSTOP/SIGCONT; Fenster per wlrctl (Wayland/labwc) oder xdotool (X11).
"""
import os
import shutil
import signal
import subprocess
import sys
import time


# ---------------------------------------------------------------- Prozess
def anhalten(pid):
    if sys.platform == "win32":
        return _nt(pid, "NtSuspendProcess")
    try:
        os.kill(pid, signal.SIGSTOP)
        return True
    except OSError:
        return False


def fortsetzen(pid):
    if sys.platform == "win32":
        return _nt(pid, "NtResumeProcess")
    try:
        os.kill(pid, signal.SIGCONT)
        return True
    except OSError:
        return False


def _nt(pid, funktion):
    import ctypes
    kernel32, ntdll = ctypes.windll.kernel32, ctypes.windll.ntdll
    PROCESS_SUSPEND_RESUME = 0x0800
    h = kernel32.OpenProcess(PROCESS_SUSPEND_RESUME, False, pid)
    if not h:
        return False
    try:
        return getattr(ntdll, funktion)(h) == 0
    finally:
        kernel32.CloseHandle(h)


# ---------------------------------------------------------------- Fenster
def _fenster_windows(pid):
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    gefunden = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def jedes(h, _):
        p = wintypes.DWORD()
        user32.GetWindowThreadProcessId(h, ctypes.byref(p))
        # nur Hauptfenster; keine Funktion, die dem (evtl. eingefrorenen) Fenster eine Nachricht schickt
        if p.value == pid and user32.IsWindowVisible(h) and not user32.GetWindow(h, 4):   # GW_OWNER

            gefunden.append(h)
        return True
    user32.EnumWindows(jedes, 0)
    return user32, gefunden


def _linux_befehl(*args):
    try:
        return subprocess.run(args, capture_output=True, timeout=3).returncode == 0
    except Exception:
        return False


APP_IDS = ("dosbox", "dosbox-staging", "scummvm")
# Fenster der Oberflaeche: cog (WPE WebKit, Standard auf dem Pi) oder Chromium
OBERFLAECHE_IDS = ("com.igalia.Cog", "chromium")


def _wlrctl():
    return sys.platform != "win32" and shutil.which("wlrctl")


def oberflaeche_vorn():
    """Die Dave-Box-Oberflaeche nach vorn holen (Pi/Wayland)."""
    return bool(_wlrctl()) and any(
        _linux_befehl("wlrctl", "toplevel", "focus", f"app_id:{a}") for a in OBERFLAECHE_IDS)


def spiel_vorn():
    """Das Spielfenster nach vorn holen (Pi/Wayland), ohne es wiederherzustellen."""
    return bool(_wlrctl()) and any(
        _linux_befehl("wlrctl", "toplevel", "focus", f"app_id:{a}") for a in APP_IDS)


class KurzVorn:
    """Spielfenster nur fuer einen echten Tastendruck nach vorn, danach wieder die Oberflaeche.
    Echte Tasten (uinput) gehen immer an das Fenster im Vordergrund. Am PC wirkungslos."""

    def __enter__(self):
        self.aktiv = spiel_vorn()
        if self.aktiv:
            time.sleep(0.2)              # labwc den Fokus wechseln lassen
        return self

    def __exit__(self, *_):
        if self.aktiv:
            time.sleep(0.1)
            oberflaeche_vorn()
        return False


def fenster_weg(pid):
    """Spielfenster aus dem Weg (minimieren), damit die Oberflaeche sichtbar wird."""
    if sys.platform == "win32":
        user32, fenster = _fenster_windows(pid)
        for h in fenster:
            user32.ShowWindowAsync(h, 6)                # SW_MINIMIZE (async: Fenster kann gleich eingefroren sein)
        return bool(fenster)
    if shutil.which("wlrctl"):
        ok = any(_linux_befehl("wlrctl", "toplevel", "minimize", f"app_id:{a}") for a in APP_IDS)
        oberflaeche_vorn()
        return ok
    if shutil.which("xdotool"):
        return _linux_befehl("xdotool", "search", "--pid", str(pid), "windowminimize")
    return False


def fenster_her(pid):
    """Spielfenster wieder nach vorne holen."""
    if sys.platform == "win32":
        user32, fenster = _fenster_windows(pid)
        for h in fenster:
            user32.ShowWindowAsync(h, 9)                # SW_RESTORE
            # Windows laesst Hintergrundprozesse nur nach vorne, wenn kurz Alt "gedrueckt" ist
            user32.keybd_event(0x12, 0, 0, 0)
            user32.SetForegroundWindow(h)
            user32.keybd_event(0x12, 0, 2, 0)
        return bool(fenster)
    if shutil.which("wlrctl"):
        return any(_linux_befehl("wlrctl", "toplevel", "focus", f"app_id:{a}") for a in APP_IDS)
    if shutil.which("xdotool"):
        return _linux_befehl("xdotool", "search", "--pid", str(pid), "windowactivate")
    return False
