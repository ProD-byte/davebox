"""Dave Box – Fernsteuern zum Helfen (Freunde schauen zu).

Ein Freund darf – nur nach ausdruecklicher Erlaubnis am Bildschirm – im laufenden Spiel Tasten druecken.
Die Tasten kommen als KeyboardEvent.code aus dem Browser des Helfers und werden hier eingespeist:

- Windows: SendInput mit Scancodes, aber NUR wenn das Fenster im Vordergrund zum Spiel-Prozess (oder einem
  seiner Kind-Prozesse) gehoert. Sonst wird die Taste verworfen – andere Programme am PC bleiben unberuehrt.
- Pi: wtype (virtuelle Tastatur unter Wayland); dort steht das Spiel ohnehin im Vollbild vorn.
"""
import shutil
import subprocess
import sys

# KeyboardEvent.code -> (PC-Scancode Satz 1, erweitert?, xkb-Name fuer wtype)
TASTEN = {
    "Escape": (0x01, False, "Escape"), "Backspace": (0x0E, False, "BackSpace"), "Tab": (0x0F, False, "Tab"),
    "Enter": (0x1C, False, "Return"), "NumpadEnter": (0x1C, True, "KP_Enter"), "Space": (0x39, False, "space"),
    "ShiftLeft": (0x2A, False, "Shift_L"), "ShiftRight": (0x36, False, "Shift_R"),
    "ControlLeft": (0x1D, False, "Control_L"), "ControlRight": (0x1D, True, "Control_R"),
    "AltLeft": (0x38, False, "Alt_L"), "AltRight": (0x38, True, "Alt_R"), "CapsLock": (0x3A, False, "Caps_Lock"),
    "ArrowUp": (0x48, True, "Up"), "ArrowDown": (0x50, True, "Down"), "ArrowLeft": (0x4B, True, "Left"),
    "ArrowRight": (0x4D, True, "Right"), "Insert": (0x52, True, "Insert"), "Delete": (0x53, True, "Delete"),
    "Home": (0x47, True, "Home"), "End": (0x4F, True, "End"), "PageUp": (0x49, True, "Prior"),
    "PageDown": (0x51, True, "Next"),
    "Minus": (0x0C, False, "minus"), "Equal": (0x0D, False, "equal"), "BracketLeft": (0x1A, False, "bracketleft"),
    "BracketRight": (0x1B, False, "bracketright"), "Semicolon": (0x27, False, "semicolon"),
    "Quote": (0x28, False, "apostrophe"), "Backquote": (0x29, False, "grave"), "Backslash": (0x2B, False, "backslash"),
    "Comma": (0x33, False, "comma"), "Period": (0x34, False, "period"), "Slash": (0x35, False, "slash"),
    "IntlBackslash": (0x56, False, "less"),
    "NumpadMultiply": (0x37, False, "KP_Multiply"), "NumpadSubtract": (0x4A, False, "KP_Subtract"),
    "NumpadAdd": (0x4E, False, "KP_Add"), "NumpadDecimal": (0x53, False, "KP_Decimal"),
    "NumpadDivide": (0x35, True, "KP_Divide"),
}
for _i, _b in enumerate("1234567890"):
    TASTEN[f"Digit{_b}"] = (0x02 + _i, False, _b)
for _code, _b in zip([0x10, 0x11, 0x12, 0x13, 0x14, 0x15, 0x16, 0x17, 0x18, 0x19,
                      0x1E, 0x1F, 0x20, 0x21, 0x22, 0x23, 0x24, 0x25, 0x26,
                      0x2C, 0x2D, 0x2E, 0x2F, 0x30, 0x31, 0x32], "qwertyuiopasdfghjklzxcvbnm"):
    TASTEN[f"Key{_b.upper()}"] = (_code, False, _b)
for _i in range(10):
    TASTEN[f"F{_i + 1}"] = (0x3B + _i, False, f"F{_i + 1}")
TASTEN["F11"], TASTEN["F12"] = (0x57, False, "F11"), (0x58, False, "F12")
for _code, _n in zip([0x52, 0x4F, 0x50, 0x51, 0x4B, 0x4C, 0x4D, 0x47, 0x48, 0x49], range(10)):
    TASTEN[f"Numpad{_n}"] = (_code, False, f"KP_{_n}")


def moeglich():
    if sys.platform == "win32":
        return True
    return bool(shutil.which("wtype"))


# ====================================================================== Windows
def _vorn_ist_spiel(pid):
    """True, wenn das Vordergrundfenster dem Prozess pid oder einem seiner Nachfahren gehoert."""
    import ctypes
    from ctypes import wintypes
    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    fenster = user32.GetForegroundWindow()
    if not fenster:
        return False
    vorn = wintypes.DWORD()
    user32.GetWindowThreadProcessId(fenster, ctypes.byref(vorn))
    if vorn.value == pid:
        return True

    class PE(ctypes.Structure):     # PROCESSENTRY32W
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_void_p), ("th32ModuleID", wintypes.DWORD),
                    ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260)]
    kernel32.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
    kernel32.Process32FirstW.argtypes = kernel32.Process32NextW.argtypes = [ctypes.c_void_p, ctypes.POINTER(PE)]
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    schnapp = kernel32.CreateToolhelp32Snapshot(2, 0)          # TH32CS_SNAPPROCESS
    eltern = {}
    try:
        e = PE()
        e.dwSize = ctypes.sizeof(PE)
        ok = kernel32.Process32FirstW(schnapp, ctypes.byref(e))
        while ok:
            eltern[e.th32ProcessID] = e.th32ParentProcessID
            ok = kernel32.Process32NextW(schnapp, ctypes.byref(e))
    finally:
        kernel32.CloseHandle(schnapp)
    p, schritte = vorn.value, 0
    while p and schritte < 10:
        p = eltern.get(p)
        schritte += 1
        if p == pid:
            return True
    return False


def _windows_taste(pid, scancode, erweitert, unten):
    import ctypes
    from ctypes import wintypes

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]

    class INPUT(ctypes.Structure):
        class _U(ctypes.Union):
            _fields_ = [("ki", KEYBDINPUT), ("_platz", ctypes.c_byte * 32)]
        _anonymous_ = ("u",)
        _fields_ = [("type", wintypes.DWORD), ("u", _U)]

    if not _vorn_ist_spiel(pid):
        return False
    flags = 0x0008 | (0x0001 if erweitert else 0) | (0 if unten else 0x0002)   # SCANCODE, EXTENDEDKEY, KEYUP
    i = INPUT(type=1)
    i.ki = KEYBDINPUT(0, scancode, flags, 0, 0)
    return ctypes.windll.user32.SendInput(1, ctypes.byref(i), ctypes.sizeof(INPUT)) == 1


# ====================================================================== Schnittstelle
def taste(pid, code, unten):
    """Taste code (KeyboardEvent.code) druecken/loslassen. True, wenn sie beim Spiel angekommen ist."""
    t = TASTEN.get(code)
    if not t or not pid:
        return False
    if sys.platform == "win32":
        return _windows_taste(pid, t[0], t[1], unten)
    wtype = shutil.which("wtype")
    if not wtype:
        return False
    try:
        subprocess.run([wtype, "-P" if unten else "-p", t[2]], timeout=2,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except Exception:
        return False
