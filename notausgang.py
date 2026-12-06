"""Dave Box – Notausgang und CD-Wechsel.

Solange ein Spiel laeuft, achtet die Dave Box selbst (nicht DOSBox) auf:
  - Tastatur: F12 zwei Sekunden gedrueckt halten  -> Spiel beenden
  - Gamepad:  Select + Start zwei Sekunden halten -> Spiel beenden
  - Tastatur: Strg + F4 (DOSBox wechselt die CD selbst) -> Dave Box zaehlt mit
  - Gamepad:  Select + R1 -> Dave Box schickt DOSBox Strg + F4 (naechste CD)
  - Tastatur: Pause oder F11, Gamepad: Select + Y oder Home -> Pause (Oberflaeche,
    Handbuch lesen), nochmal druecken -> weiterspielen
  - Gamepad:  Select + X -> Bildschirmtastatur (Spiel haelt an, der Text geht danach als
    echte Tastendruecke ans Spiel)
Dann wird das Spiel beendet - auch wenn DOSBox haengt.

Am PC (Windows) per GetAsyncKeyState/XInput, auf dem Pi per evdev
(der Dave-Box-Benutzer muss in der Gruppe "input" sein; zum Senden von Tasten
braucht er Schreibrecht auf /dev/uinput).
"""
import sys
import threading
import time

HALTEN = 2.0  # Sekunden


class Notausgang:
    def __init__(self, ausloesen, cd_gewechselt=None, cd_naechste=None, pause=None, tastatur=None):
        self.ausloesen = ausloesen           # Funktion, die das Spiel beendet
        self.cd_gewechselt = cd_gewechselt   # Strg+F4 wurde gedrueckt (DOSBox hat gewechselt)
        self.cd_naechste = cd_naechste       # Gamepad will die naechste CD
        self.pause = pause                   # Pause-Taste: anhalten / weiterspielen
        self.tastatur = tastatur             # Gamepad Select + X: Bildschirmtastatur fuers Spiel
        self._stop = threading.Event()
        self._faden = None
        self._sendet = 0                     # waehrend wir selbst Tasten schicken, nicht mitzaehlen
        self.pid = None                      # Prozess, dem wir Tasten schicken (Windows)

    def start(self, pid=None):
        self.stop()
        self.pid = pid
        self._stop.clear()
        ziel = self._windows if sys.platform == "win32" else self._linux
        self._faden = threading.Thread(target=ziel, daemon=True)
        self._faden.start()

    def stop(self):
        self._stop.set()
        self._faden = None

    # -------------------------------------------------------------- gemeinsam
    def _schleife(self, lesen):
        """lesen() -> {"not": bool, "ctrl_f4": bool, "pad_cd": bool}"""
        seit = None
        vorher = {"ctrl_f4": False, "pad_cd": False, "pause": True, "tastatur": True}   # schon gedrueckt beim Start zaehlt nicht
        while not self._stop.is_set():
            z = lesen()
            if z.get("not"):
                seit = seit or time.monotonic()
                if time.monotonic() - seit >= HALTEN:
                    self._stop.set()
                    self.ausloesen()
                    return
            else:
                seit = None
            if z.get("ctrl_f4") and not vorher["ctrl_f4"] and not self._sendet and self.cd_gewechselt:
                self.cd_gewechselt()
            if z.get("pad_cd") and not vorher["pad_cd"] and self.cd_naechste:
                threading.Thread(target=self.cd_naechste, daemon=True).start()
            if z.get("pause") and not vorher["pause"] and self.pause:
                threading.Thread(target=self.pause, daemon=True).start()
            if z.get("tastatur") and not vorher["tastatur"] and self.tastatur:
                threading.Thread(target=self.tastatur, daemon=True).start()
            vorher = {"ctrl_f4": bool(z.get("ctrl_f4")), "pad_cd": bool(z.get("pad_cd")), "pause": bool(z.get("pause")),
                      "tastatur": bool(z.get("tastatur"))}
            time.sleep(0.04)

    def strg_f4(self, anzahl=1):
        """Schickt DOSBox anzahl-mal Strg+F4 (= naechstes CD-Abbild). True, wenn es geklappt hat."""
        if anzahl <= 0:
            return True
        self._sendet += 1
        try:
            return self._senden_windows(anzahl) if sys.platform == "win32" else self._senden_linux(anzahl)
        finally:
            time.sleep(0.3)
            self._sendet -= 1

    # -------------------------------------------------------------- Windows
    def _windows(self):
        import ctypes
        user32 = ctypes.windll.user32
        VK_F12, VK_F4, VK_CTRL, VK_PAUSE, VK_F11 = 0x7B, 0x73, 0x11, 0x13, 0x7A

        class XINPUT_STATE(ctypes.Structure):
            _fields_ = [("paket", ctypes.c_uint32), ("knoepfe", ctypes.c_uint16),
                        ("rest", ctypes.c_byte * 10)]
        try:
            xinput = ctypes.windll.xinput1_4
        except OSError:
            xinput = None
        ZURUECK, START, R1, X, Y = 0x0020, 0x0010, 0x0200, 0x4000, 0x8000

        def lesen():
            z = {"not": bool(user32.GetAsyncKeyState(VK_F12) & 0x8000),
                 "ctrl_f4": bool(user32.GetAsyncKeyState(VK_CTRL) & 0x8000 and user32.GetAsyncKeyState(VK_F4) & 0x8000),
                 "pad_cd": False,
                 "pause": bool(user32.GetAsyncKeyState(VK_PAUSE) & 0x8000 or user32.GetAsyncKeyState(VK_F11) & 0x8000)}
            if xinput:
                for i in range(4):
                    s = XINPUT_STATE()
                    if xinput.XInputGetState(i, ctypes.byref(s)) == 0:
                        if (s.knoepfe & (ZURUECK | START)) == (ZURUECK | START):
                            z["not"] = True
                        if (s.knoepfe & (ZURUECK | R1)) == (ZURUECK | R1):
                            z["pad_cd"] = True
                        if (s.knoepfe & (ZURUECK | Y)) == (ZURUECK | Y):
                            z["pause"] = True
                        if (s.knoepfe & (ZURUECK | X)) == (ZURUECK | X):
                            z["tastatur"] = True
            return z

        self._schleife(lesen)

    def _senden_windows(self, anzahl):
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        fenster = []
        if self.pid:
            @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
            def jedes(h, _):
                pid = wintypes.DWORD()
                user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
                if pid.value == self.pid and user32.IsWindowVisible(h):
                    fenster.append(h)
                return True
            user32.EnumWindows(jedes, 0)
        if fenster:
            user32.ShowWindow(fenster[0], 9)
            user32.SetForegroundWindow(fenster[0])
            time.sleep(0.25)
        VK_CTRL, VK_F4 = 0x11, 0x73
        sc = lambda vk: user32.MapVirtualKeyW(vk, 0)
        for _ in range(anzahl):
            user32.keybd_event(VK_CTRL, sc(VK_CTRL), 0, 0); time.sleep(0.06)
            user32.keybd_event(VK_F4, sc(VK_F4), 0, 0); time.sleep(0.12)
            user32.keybd_event(VK_F4, sc(VK_F4), 2, 0); time.sleep(0.06)
            user32.keybd_event(VK_CTRL, sc(VK_CTRL), 2, 0); time.sleep(0.35)
        return bool(fenster)

    # -------------------------------------------------------------- beliebige Tasten (KI-Installation)
    def tasten(self, folge):
        """Schickt DOSBox echte Tastendruecke (wie eine Tastatur), z. B. Strg+F5 = Screenshot.
        folge: Liste aus ("kombi", ["strg", "f5"]) und ("zeichen", "a"). Tastennamen wie auf
        einer deutschen Tastatur (DOSBox laeuft mit keyboard_layout=gr). True, wenn gesendet."""
        if not folge:
            return True
        self._sendet += 1
        try:
            return self._tasten_windows(folge) if sys.platform == "win32" else self._tasten_linux(folge)
        except Exception:
            return False
        finally:
            time.sleep(0.15)
            self._sendet -= 1

    def _fenster_vorn(self):
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        fenster = []
        if self.pid:
            @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
            def jedes(h, _):
                pid = wintypes.DWORD()
                user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
                if pid.value == self.pid and user32.IsWindowVisible(h):
                    fenster.append(h)
                return True
            user32.EnumWindows(jedes, 0)
        if not fenster:
            return False
        if user32.GetForegroundWindow() != fenster[0]:
            user32.ShowWindow(fenster[0], 9)
            user32.keybd_event(0x12, 0, 0, 0)            # Windows erlaubt "nach vorn" nur mit kurz gedruecktem Alt
            user32.SetForegroundWindow(fenster[0])
            user32.keybd_event(0x12, 0, 2, 0)
            time.sleep(0.3)
        return True

    _VK = {"strg": 0x11, "alt": 0x12, "umschalt": 0x10, "enter": 0x0D, "esc": 0x1B, "tab": 0x09, "leer": 0x20,
           "rueck": 0x08, "hoch": 0x26, "runter": 0x28, "links": 0x25, "rechts": 0x27, "pos1": 0x24, "ende": 0x23,
           "bildhoch": 0x21, "bildrunter": 0x22, "einfg": 0x2D, "entf": 0x2E,
           **{f"f{i}": 0x6F + i for i in range(1, 13)}}
    _ERWEITERT = {"hoch", "runter", "links", "rechts", "pos1", "ende", "bildhoch", "bildrunter", "einfg", "entf"}

    def _tasten_windows(self, folge):
        import ctypes
        user32 = ctypes.windll.user32
        if not self._fenster_vorn():
            return False
        sc = lambda vk: user32.MapVirtualKeyW(vk, 0)

        def druecken(vks, erweitert=()):
            for vk in vks:
                user32.keybd_event(vk, sc(vk), 1 if vk in erweitert else 0, 0); time.sleep(0.05)
            time.sleep(0.06)
            for vk in reversed(vks):
                user32.keybd_event(vk, sc(vk), (1 if vk in erweitert else 0) | 2, 0); time.sleep(0.05)
            time.sleep(0.08)

        for art, wert in folge:
            if art == "kombi":
                vks = [self._VK.get(n) or (ord(n.upper()) if len(n) == 1 and n.isalnum() else None) for n in wert]
                if None in vks:
                    return False
                druecken(vks, {self._VK[n] for n in wert if n in self._ERWEITERT})
            else:
                r = user32.VkKeyScanW(ord(wert))
                if r == -1 or r == 0xFFFF:
                    return False
                vk, stand = r & 0xFF, (r >> 8) & 0xFF
                if stand & 6 == 6:
                    # AltGr (@ { [ ] } \ | ~ €): als echte rechte Alt-Taste schicken – Strg+Alt liest DOS
                    # sonst als Steuerzeichen (Strg+[ = Esc)
                    druecken(([0x10] if stand & 1 else []) + [0xA5, vk], {0xA5})
                    continue
                mods = ([0x10] if stand & 1 else []) + ([0x11] if stand & 2 else []) + ([0x12] if stand & 4 else [])
                druecken(mods + [vk])
        return True

    # deutsche Tastatur auf dem Pi: Zeichen -> (Taste, Umschalt, AltGr)
    _DE = {".": ("KEY_DOT", 0, 0), ",": ("KEY_COMMA", 0, 0), "-": ("KEY_SLASH", 0, 0), ":": ("KEY_DOT", 1, 0),
           "_": ("KEY_SLASH", 1, 0), "\\": ("KEY_MINUS", 0, 1), "/": ("KEY_7", 1, 0), " ": ("KEY_SPACE", 0, 0),
           "!": ("KEY_1", 1, 0), "?": ("KEY_MINUS", 1, 0), "+": ("KEY_RIGHTBRACE", 0, 0), "*": ("KEY_RIGHTBRACE", 1, 0),
           "=": ("KEY_0", 1, 0), "(": ("KEY_8", 1, 0), ")": ("KEY_9", 1, 0),
           "ä": ("KEY_APOSTROPHE", 0, 0), "ö": ("KEY_SEMICOLON", 0, 0), "ü": ("KEY_LEFTBRACE", 0, 0),
           "ß": ("KEY_MINUS", 0, 0), "#": ("KEY_BACKSLASH", 0, 0), "'": ("KEY_BACKSLASH", 1, 0),
           '"': ("KEY_2", 1, 0), "§": ("KEY_3", 1, 0), "$": ("KEY_4", 1, 0), "%": ("KEY_5", 1, 0),
           "&": ("KEY_6", 1, 0), ";": ("KEY_COMMA", 1, 0), "<": ("KEY_102ND", 0, 0), ">": ("KEY_102ND", 1, 0),
           "|": ("KEY_102ND", 0, 1), "@": ("KEY_Q", 0, 1), "€": ("KEY_E", 0, 1), "{": ("KEY_7", 0, 1),
           "[": ("KEY_8", 0, 1), "]": ("KEY_9", 0, 1), "}": ("KEY_0", 0, 1), "~": ("KEY_RIGHTBRACE", 0, 1),
           "^": ("KEY_GRAVE", 0, 0), "°": ("KEY_GRAVE", 1, 0)}
    _LX = {"strg": "KEY_LEFTCTRL", "alt": "KEY_LEFTALT", "umschalt": "KEY_LEFTSHIFT", "enter": "KEY_ENTER",
           "esc": "KEY_ESC", "tab": "KEY_TAB", "leer": "KEY_SPACE", "rueck": "KEY_BACKSPACE", "hoch": "KEY_UP",
           "runter": "KEY_DOWN", "links": "KEY_LEFT", "rechts": "KEY_RIGHT", "pos1": "KEY_HOME", "ende": "KEY_END",
           "bildhoch": "KEY_PAGEUP", "bildrunter": "KEY_PAGEDOWN", "einfg": "KEY_INSERT", "entf": "KEY_DELETE",
           **{f"f{i}": f"KEY_F{i}" for i in range(1, 13)}}

    def _linux_taste(self, n):
        """Tastenname (deutsche Beschriftung) -> evdev-Name (US-Lage: Z und Y sind vertauscht)."""
        if n in self._LX:
            return self._LX[n]
        if len(n) == 1 and n.isascii() and n.isalnum():
            return "KEY_" + {"z": "Y", "y": "Z"}.get(n.lower(), n.upper())
        return None

    def _tasten_linux(self, folge):
        from evdev import UInput, ecodes as e
        schritte = []                                  # Liste von Listen gleichzeitig gedrueckter Codes
        for art, wert in folge:
            if art == "kombi":
                namen = [self._linux_taste(n) for n in wert]
            else:
                if wert in self._DE:
                    taste, um, altgr = self._DE[wert]
                elif wert.lower() in self._DE and wert.isupper():          # Ä Ö Ü
                    taste, um, altgr = self._DE[wert.lower()][0], 1, 0
                else:
                    taste, um, altgr = self._linux_taste(wert.lower()), wert.isupper(), 0
                namen = (["KEY_LEFTSHIFT"] if um else []) + (["KEY_RIGHTALT"] if altgr else []) + [taste]
            if None in namen:
                return False
            schritte.append([getattr(e, n) for n in namen])
        alle = sorted({c for s in schritte for c in s})
        with UInput({e.EV_KEY: alle}, name="Dave Box Tasten") as ui:
            time.sleep(0.3)
            for codes in schritte:
                for c in codes:
                    ui.write(e.EV_KEY, c, 1); ui.syn(); time.sleep(0.04)
                time.sleep(0.05)
                for c in reversed(codes):
                    ui.write(e.EV_KEY, c, 0); ui.syn(); time.sleep(0.04)
                time.sleep(0.06)
        return True

    # -------------------------------------------------------------- Linux / Pi
    def _linux(self):
        try:
            import evdev
            from evdev import ecodes as e
        except ImportError:
            return  # ohne evdev kein Notausgang (DOSBox: Strg+F9 bleibt)
        geraete = []
        for pfad in evdev.list_devices():
            try:
                g = evdev.InputDevice(pfad)
                if "Dave Box" in (g.name or ""):
                    continue                       # unsere eigene virtuelle Tastatur
                tasten = g.capabilities().get(e.EV_KEY, [])
                if e.KEY_F12 in tasten or e.BTN_START in tasten or e.KEY_PAUSE in tasten:
                    geraete.append(g)
            except Exception:
                pass
        SELECT = {e.BTN_SELECT, getattr(e, "BTN_BACK", e.BTN_SELECT)}
        STRG = {e.KEY_LEFTCTRL, e.KEY_RIGHTCTRL}

        def lesen():
            z = {"not": False, "ctrl_f4": False, "pad_cd": False, "pause": False, "tastatur": False}
            for g in geraete:
                try:
                    aktiv = set(g.active_keys())
                except OSError:
                    continue
                if e.KEY_F12 in aktiv:
                    z["not"] = True
                if e.KEY_F4 in aktiv and aktiv & STRG:
                    z["ctrl_f4"] = True
                if e.KEY_PAUSE in aktiv or e.KEY_F11 in aktiv or e.BTN_MODE in aktiv:
                    z["pause"] = True
                if aktiv & SELECT:
                    if e.BTN_START in aktiv:
                        z["not"] = True
                    if e.BTN_TR in aktiv:
                        z["pad_cd"] = True
                    if e.BTN_NORTH in aktiv:
                        z["pause"] = True
                    if e.BTN_WEST in aktiv:
                        z["tastatur"] = True
            return z

        try:
            self._schleife(lesen)
        finally:
            for g in geraete:
                try:
                    g.close()
                except Exception:
                    pass

    def _senden_linux(self, anzahl):
        try:
            from evdev import UInput, ecodes as e
        except ImportError:
            return False
        try:
            with UInput({e.EV_KEY: [e.KEY_LEFTCTRL, e.KEY_F4]}, name="Dave Box Tasten") as ui:
                time.sleep(0.3)                    # das System muss das neue Geraet erst sehen
                for _ in range(anzahl):
                    for code, wert in ((e.KEY_LEFTCTRL, 1), (e.KEY_F4, 1), (e.KEY_F4, 0), (e.KEY_LEFTCTRL, 0)):
                        ui.write(e.EV_KEY, code, wert); ui.syn(); time.sleep(0.08)
                    time.sleep(0.35)
            return True
        except Exception:
            return False
