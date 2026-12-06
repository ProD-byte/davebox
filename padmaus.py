"""Dave Box – Gamepad als Maus.

DOS-Spiele mit Maussteuerung (Zeige-und-Klick-Abenteuer, Lernspiele) lassen
sich so ganz ohne Maus spielen:
  - linker Stick:  Mauszeiger bewegen (je weiter gedrueckt, desto schneller)
  - rechter Stick: Mauszeiger langsam und genau bewegen
  - A (PS: Kreuz):  linke Maustaste
  - B (PS: Kreis):  rechte Maustaste

ScummVM-Spiele brauchen das nicht: ScummVM macht es mit --joystick selbst.

Am PC (Windows) per XInput + SendInput (nur Xbox-kompatible Pads), auf dem Pi
per evdev + uinput (Xbox, PlayStation, 8BitDo ...; der Dave-Box-Benutzer muss
in der Gruppe "input" sein und auf /dev/uinput schreiben duerfen).
"""
import sys
import threading
import time

TAKT = 0.01          # Sekunden je Schritt (100 Hz)
TOTZONE = 0.18       # Stick-Ruhebereich (Anteil vom Vollausschlag)
SCHNELL = 9.0        # Pixel je Schritt bei Vollausschlag, linker Stick
LANGSAM = 3.0        # Pixel je Schritt bei Vollausschlag, rechter Stick


def kurve(wert, hoechst):
    """Stickwert -1..1 -> Pixel je Schritt; fein am Anfang, schnell am Ende."""
    betrag = abs(wert)
    if betrag < TOTZONE:
        return 0.0
    anteil = (betrag - TOTZONE) / (1 - TOTZONE)
    return (anteil ** 2) * hoechst * (1 if wert > 0 else -1)


class PadMaus:
    def __init__(self):
        self._stop = threading.Event()
        self._faden = None

    @property
    def aktiv(self):
        return self._faden is not None and self._faden.is_alive()

    def start(self):
        self.stop()
        self._stop = threading.Event()
        ziel = self._windows if sys.platform == "win32" else self._linux
        self._faden = threading.Thread(target=ziel, args=(self._stop,), daemon=True)
        self._faden.start()

    def stop(self):
        self._stop.set()
        self._faden = None

    # -------------------------------------------------------------- gemeinsam
    def _schleife(self, stop, lesen, bewegen, taste):
        """lesen() -> (lx, ly, rx, ry, a, b) mit Sticks -1..1 (y nach unten positiv) oder None."""
        rest_x = rest_y = 0.0
        vorher_a = vorher_b = False
        while not stop.is_set():
            z = lesen()
            if z:
                lx, ly, rx, ry, a, b = z
                dx = kurve(lx, SCHNELL) + kurve(rx, LANGSAM) + rest_x
                dy = kurve(ly, SCHNELL) + kurve(ry, LANGSAM) + rest_y
                schritt_x, schritt_y = int(dx), int(dy)
                rest_x, rest_y = dx - schritt_x, dy - schritt_y   # Bruchteile mitnehmen
                if schritt_x or schritt_y:
                    bewegen(schritt_x, schritt_y)
                if a != vorher_a:
                    taste("links", a)
                if b != vorher_b:
                    taste("rechts", b)
                vorher_a, vorher_b = a, b
            else:
                if vorher_a:
                    taste("links", False)
                if vorher_b:
                    taste("rechts", False)
                vorher_a = vorher_b = False
            time.sleep(TAKT)
        if vorher_a:
            taste("links", False)
        if vorher_b:
            taste("rechts", False)

    # -------------------------------------------------------------- Windows
    def _windows(self, stop):
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32

        class XINPUT_STATE(ctypes.Structure):
            _fields_ = [("paket", wintypes.DWORD), ("knoepfe", wintypes.WORD),
                        ("lt", ctypes.c_ubyte), ("rt", ctypes.c_ubyte),
                        ("lx", ctypes.c_short), ("ly", ctypes.c_short),
                        ("rx", ctypes.c_short), ("ry", ctypes.c_short)]
        try:
            xinput = ctypes.windll.xinput1_4
        except OSError:
            return
        KNOPF_A, KNOPF_B = 0x1000, 0x2000

        class MOUSEINPUT(ctypes.Structure):
            _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                        ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                        ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]

        class INPUT(ctypes.Structure):
            class _U(ctypes.Union):
                _fields_ = [("mi", MOUSEINPUT), ("_platz", ctypes.c_byte * 32)]
            _anonymous_ = ("u",)
            _fields_ = [("type", wintypes.DWORD), ("u", _U)]

        def senden(dx, dy, flags):
            ein = INPUT(type=0)
            ein.mi = MOUSEINPUT(dx, dy, 0, flags, 0, None)
            user32.SendInput(1, ctypes.byref(ein), ctypes.sizeof(INPUT))

        def lesen():
            for i in range(4):
                s = XINPUT_STATE()
                if xinput.XInputGetState(i, ctypes.byref(s)) == 0:
                    return (s.lx / 32768, -s.ly / 32768, s.rx / 32768, -s.ry / 32768,
                            bool(s.knoepfe & KNOPF_A), bool(s.knoepfe & KNOPF_B))
            return None

        def bewegen(dx, dy):
            senden(dx, dy, 0x0001)                     # MOUSEEVENTF_MOVE (relativ)

        def taste(welche, gedrueckt):
            flags = {("links", True): 0x0002, ("links", False): 0x0004,
                     ("rechts", True): 0x0008, ("rechts", False): 0x0010}[(welche, gedrueckt)]
            senden(0, 0, flags)

        self._schleife(stop, lesen, bewegen, taste)

    # -------------------------------------------------------------- Linux / Pi
    def _linux(self, stop):
        try:
            import evdev
            from evdev import UInput, ecodes as e
        except ImportError:
            return
        pads = []
        for pfad in evdev.list_devices():
            try:
                g = evdev.InputDevice(pfad)
                if "Dave Box" in (g.name or ""):
                    continue                           # unsere eigenen virtuellen Geraete
                faehig = g.capabilities()
                if e.BTN_SOUTH in faehig.get(e.EV_KEY, []) and e.ABS_X in dict(faehig.get(e.EV_ABS, [])):
                    pads.append(g)
                else:
                    g.close()
            except Exception:
                pass
        if not pads:
            return

        def achse(g, code):
            try:
                info = g.absinfo(code)
            except Exception:
                return 0.0
            mitte = (info.max + info.min) / 2
            halb = (info.max - info.min) / 2 or 1
            return max(-1.0, min(1.0, (info.value - mitte) / halb))

        def lesen():
            for g in pads:
                try:
                    tasten = set(g.active_keys())
                    return (achse(g, e.ABS_X), achse(g, e.ABS_Y), achse(g, e.ABS_RX), achse(g, e.ABS_RY),
                            e.BTN_SOUTH in tasten, e.BTN_EAST in tasten)
                except OSError:
                    continue                           # Pad wurde abgezogen
            return None

        try:
            maus = UInput({e.EV_REL: [e.REL_X, e.REL_Y], e.EV_KEY: [e.BTN_LEFT, e.BTN_RIGHT]},
                          name="Dave Box Maus")
        except Exception:
            return                                     # kein Schreibrecht auf /dev/uinput

        def bewegen(dx, dy):
            maus.write(e.EV_REL, e.REL_X, dx)
            maus.write(e.EV_REL, e.REL_Y, dy)
            maus.syn()

        def taste(welche, gedrueckt):
            maus.write(e.EV_KEY, e.BTN_LEFT if welche == "links" else e.BTN_RIGHT, 1 if gedrueckt else 0)
            maus.syn()

        try:
            self._schleife(stop, lesen, bewegen, taste)
        finally:
            maus.close()
            for g in pads:
                try:
                    g.close()
                except Exception:
                    pass
