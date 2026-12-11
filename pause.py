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


def _oberflaeche_windows():
    """Fenster der Oberflaeche unter Windows: Edge im App-Modus heisst wie die Seite („Dave Box“),
    im normalen Browser „Dave Box - Microsoft Edge“ o. ae."""
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    gefunden = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def jedes(h, _):
        if user32.IsWindowVisible(h) and not user32.GetWindow(h, 4):     # GW_OWNER
            puffer = ctypes.create_unicode_buffer(256)
            user32.GetWindowTextW(h, puffer, 256)
            t = puffer.value
            if t == "Dave Box" or t.startswith(("Dave Box - ", "Dave Box – ")):
                gefunden.append(h)
        return True
    user32.EnumWindows(jedes, 0)
    return user32, gefunden


def oberflaeche_vorn():
    """Die Dave-Box-Oberflaeche nach vorn holen (Pi/Wayland; Windows: das Edge-Fenster)."""
    if sys.platform == "win32":
        try:
            user32, fenster = _oberflaeche_windows()
            if not fenster:
                return False
            h = fenster[0]
            if user32.GetForegroundWindow() != h:
                if user32.IsIconic(h):
                    user32.ShowWindowAsync(h, 9)        # SW_RESTORE
                # Windows laesst ein Fenster nur nach vorn, wenn kurz Alt "gedrueckt" ist
                user32.keybd_event(0x12, 0, 0, 0)
                user32.SetForegroundWindow(h)
                user32.keybd_event(0x12, 0, 2, 0)
            return True
        except Exception:
            return False
    return bool(_wlrctl()) and any(
        _linux_befehl("wlrctl", "toplevel", "focus", f"app_id:{a}") for a in OBERFLAECHE_IDS)


def spiel_vorn():
    """Das Spielfenster nach vorn holen (Pi/Wayland), ohne es wiederherzustellen."""
    return bool(_wlrctl()) and any(
        _linux_befehl("wlrctl", "toplevel", "focus", f"app_id:{a}") for a in APP_IDS)


class KurzVorn:
    """Spielfenster nur fuer einen echten Tastendruck nach vorn, danach wieder die Oberflaeche.
    Echte Tasten gehen immer an das Fenster im Vordergrund. Pi: hier vorholen (uinput);
    Windows: notausgang.tasten holt DOSBox selbst nach vorn, danach kommt die Oberflaeche zurueck."""

    def __enter__(self):
        if sys.platform == "win32":
            self.aktiv = bool(_oberflaeche_windows()[1])
            return self
        self.aktiv = spiel_vorn()
        if self.aktiv:
            time.sleep(0.2)              # labwc den Fokus wechseln lassen
        return self

    def __exit__(self, *_):
        if self.aktiv:
            time.sleep(0.1)
            oberflaeche_vorn()
        return False


def fenster_bild(pid):
    """Windows: Bild vom Spielfenster holen, auch wenn es hinter der Oberflaeche liegt
    (PrintWindow mit PW_RENDERFULLCONTENT) -> PNG-Bytes oder None. So muss DOSBox fuer die
    Fotos der KI nicht nach vorn springen."""
    bild = fenster_pil(pid)
    if bild is None:
        return None
    import io
    aus = io.BytesIO()
    bild.save(aus, "PNG")
    return aus.getvalue()


def fenster_pil(pid):
    """wie fenster_bild, aber als PIL-Bild (fuer den Zuschau-Strom) oder None."""
    if sys.platform != "win32" or not pid:
        return None
    try:
        import ctypes
        user32, fenster = _fenster_windows(pid)
        if not fenster:
            return None
        h = fenster[0]
        if user32.IsIconic(h):
            return None
        # Bei Bildschirm-Vergroesserung (125 %, 150 % …) meldet Windows einem nicht DPI-bewussten Programm
        # die verkleinerte Fenstergroesse – dann kaeme nur die linke obere Ecke des Spiels aufs Bild.
        # Fuer das Foto darum in echten Pixeln rechnen (Per-Monitor v2), danach zurueckstellen.
        dpi_alt = None
        try:
            user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
            user32.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
            dpi_alt = user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
        except (AttributeError, OSError):
            pass                                             # aelteres Windows: wie bisher
        try:
            return _fenster_foto(user32, h)
        finally:
            if dpi_alt:
                user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(dpi_alt))
    except Exception:
        return None


def _fenster_foto(user32, h):
    """Client-Bereich des Fensters h per PrintWindow als PIL-Bild (oder None)."""
    import ctypes
    from ctypes import wintypes
    from PIL import Image
    gdi32 = ctypes.windll.gdi32
    r = wintypes.RECT()
    user32.GetClientRect(h, ctypes.byref(r))
    b, hoch = r.right - r.left, r.bottom - r.top
    if b < 16 or hoch < 16:
        return None
    fdc = user32.GetDC(h)
    mdc = gdi32.CreateCompatibleDC(fdc)
    bmp = gdi32.CreateCompatibleBitmap(fdc, b, hoch)
    alt = gdi32.SelectObject(mdc, bmp)
    try:
        if not user32.PrintWindow(h, mdc, 3):          # PW_CLIENTONLY | PW_RENDERFULLCONTENT
            return None

        class BMI(ctypes.Structure):
            _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                        ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD),
                        ("biCompression", wintypes.DWORD), ("biSizeImage", wintypes.DWORD),
                        ("biXPelsPerMeter", wintypes.LONG), ("biYPelsPerMeter", wintypes.LONG),
                        ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]
        bmi = BMI(ctypes.sizeof(BMI), b, -hoch, 1, 32, 0, 0, 0, 0, 0, 0)
        puffer = ctypes.create_string_buffer(b * hoch * 4)
        if not gdi32.GetDIBits(mdc, bmp, 0, hoch, puffer, ctypes.byref(bmi), 0):
            return None
    finally:
        gdi32.SelectObject(mdc, alt)
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(mdc)
        user32.ReleaseDC(h, fdc)
    bild = Image.frombuffer("RGB", (b, hoch), puffer.raw, "raw", "BGRX", 0, 1)
    if bild.getextrema() == ((0, 0), (0, 0), (0, 0)):
        return None                                      # nichts erwischt (Grafik nicht greifbar)
    return bild.copy()                                   # frombuffer haengt am ctypes-Puffer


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
