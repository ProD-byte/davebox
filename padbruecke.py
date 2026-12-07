"""Dave Box – Gamepad-Bruecke zur Oberflaeche.

Die Oberflaeche liest Gamepads normalerweise selbst (navigator.getGamepads). Nicht jeder
Kiosk-Browser reicht Gamepads an die Seite weiter (WPE/cog je nach Bauart nicht) – dann waere
die Box mit dem Controller nicht bedienbar, auch nicht die Ersteinrichtung. Darum liest der
Server die Gamepads auf dem Pi zusaetzlich per evdev und schickt den Knopf-Zustand als
Server-Sent Events an /api/pad/strom. app.js nimmt ihn nur, wenn der Browser selbst kein
Gamepad meldet – so gibt es nie doppelte Eingaben.

Gelesen wird nur, solange mindestens eine Seite zuhoert. Braucht python3-evdev und die Gruppe
"input" (beides aus werkzeuge/pi/controller/installieren.sh, im Image schon drin – kein Internet).

Knopf-Namen wie in app.js: a b x y lb rb start select links rechts hoch runter.
Belegung nach Kernel-Bedeutung (wie notausgang.py): BTN_SOUTH=A, BTN_EAST=B, BTN_WEST=X, BTN_NORTH=Y.
"""
import threading
import time

TAKT = 0.016           # 60 mal pro Sekunde
LISTE_NEU = 3.0        # Geraete neu suchen (Bluetooth-Pad verbindet sich spaeter)


class PadBruecke:
    def __init__(self, aktiv=True):
        self.aktiv = aktiv
        self.zustand = {}
        self.version = 0
        self.hoerer = 0
        self.sperre = threading.Condition()
        self._faden = None
        self.attrappe_zustand = None          # am PC: Zustand von Hand setzen (Test)

    # ------------------------------------------------------------ fuer den Server
    def setzen(self, z):
        """Zustand setzen (Attrappe/Test oder vom Lesefaden)."""
        z = {k: True for k, v in (z or {}).items() if v}
        with self.sperre:
            if z != self.zustand:
                self.zustand = z
                self.version += 1
                self.sperre.notify_all()

    def strom(self, schreiben, laeuft=lambda: True):
        """Fuer einen Zuhoerer: schreibt bei jeder Aenderung den Zustand (blockiert bis Abbruch)."""
        with self.sperre:
            self.hoerer += 1
            self._starten()
        try:
            gesehen = -1
            letzte = time.time()
            while laeuft():
                with self.sperre:
                    if self.version == gesehen:
                        self.sperre.wait(15)
                    v, z = self.version, dict(self.zustand)
                if v != gesehen:
                    gesehen = v
                    schreiben(z)
                    letzte = time.time()
                elif time.time() - letzte > 14:
                    schreiben(None)            # Lebenszeichen, damit tote Verbindungen auffallen
                    letzte = time.time()
        finally:
            with self.sperre:
                self.hoerer -= 1

    # ------------------------------------------------------------ Lesen (Linux)
    def _starten(self):
        if not self.aktiv or (self._faden and self._faden.is_alive()):
            return
        self._faden = threading.Thread(target=self._lesen, daemon=True)
        self._faden.start()

    def _lesen(self):
        try:
            import evdev
            from evdev import ecodes as e
        except ImportError:
            return
        KNOEPFE = {e.BTN_SOUTH: "a", e.BTN_EAST: "b", e.BTN_WEST: "x", e.BTN_NORTH: "y",
                   e.BTN_TL: "lb", e.BTN_TR: "rb", e.BTN_START: "start", e.BTN_SELECT: "select",
                   e.BTN_DPAD_LEFT: "links", e.BTN_DPAD_RIGHT: "rechts", e.BTN_DPAD_UP: "hoch", e.BTN_DPAD_DOWN: "runter"}
        geraete, gesucht, achsen_von = [], 0, {}

        def suchen():
            for g in geraete:
                try:
                    g.close()
                except Exception:
                    pass
            neu = []
            for pfad in evdev.list_devices():
                try:
                    g = evdev.InputDevice(pfad)
                    if "Dave Box" in (g.name or ""):            # eigene virtuelle Maus/Tastatur
                        g.close(); continue
                    tasten = g.capabilities().get(e.EV_KEY, [])
                    if e.BTN_SOUTH in tasten or e.BTN_GAMEPAD in tasten:
                        achsen = {}
                        for code, info in g.capabilities(absinfo=True).get(e.EV_ABS, []):
                            achsen[code] = info
                        neu.append((g, achsen))
                    else:
                        g.close()
                except Exception:
                    pass
            return neu

        def norm(info, wert):
            mitte = (info.max + info.min) / 2
            halb = max(1, (info.max - info.min) / 2)
            return (wert - mitte) / halb

        while True:
            with self.sperre:
                if self.hoerer <= 0:
                    break
            if time.time() - gesucht > LISTE_NEU:
                paare = suchen()
                geraete = [g for g, _ in paare]
                achsen_von = {g.path: a for g, a in paare}
                gesucht = time.time()
            z = {}
            for g in geraete:
                try:
                    for code in g.active_keys():
                        if code in KNOEPFE:
                            z[KNOEPFE[code]] = True
                    a = achsen_von.get(g.path, {})
                    for code, info in a.items():
                        if code not in (e.ABS_X, e.ABS_Y, e.ABS_HAT0X, e.ABS_HAT0Y):
                            continue
                        w = g.absinfo(code).value
                        if code == e.ABS_HAT0X:
                            if w < 0: z["links"] = True
                            elif w > 0: z["rechts"] = True
                        elif code == e.ABS_HAT0Y:
                            if w < 0: z["hoch"] = True
                            elif w > 0: z["runter"] = True
                        else:
                            n = norm(info, w)
                            if code == e.ABS_X and n < -0.6: z["links"] = True
                            if code == e.ABS_X and n > 0.6: z["rechts"] = True
                            if code == e.ABS_Y and n < -0.6: z["hoch"] = True
                            if code == e.ABS_Y and n > 0.6: z["runter"] = True
                except OSError:
                    gesucht = 0                       # Geraet weg (Akku leer, getrennt) -> neu suchen
            self.setzen(z)
            time.sleep(TAKT)
        for g in geraete:
            try:
                g.close()
            except Exception:
                pass
        self.setzen({})
