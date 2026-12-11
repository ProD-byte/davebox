"""Dave Box – Sprechfunk: Mikrofon, Lautsprecher und Sprechtaste.

Ton: 16 kHz, Mono, 16 Bit. Ohne Zusatzpakete (kommt so ueber die normalen Programm-Updates mit):
- Windows: WASAPI per ctypes (Standard-Kommunikationsmikrofon, Standard-Lautsprecher)
- Pi: arecord / aplay (alsa-utils, ueber PipeWire)

Sprechtaste (Push-to-Talk) systemweit – also auch, waehrend das Spiel im Vordergrund ist:
- Windows: GetAsyncKeyState (Tastatur und Maustasten, auch die Seitentasten)
- Pi: Linux-Eingabegeraete /dev/input/event* (der Box-Benutzer ist in der Gruppe input)
"""
import os
import select
import shutil
import struct
import subprocess
import sys
import threading
import time
import uuid

RATE = 16000
BILD = 320                      # Samples je 20-ms-Paket
BYTES = BILD * 2


# ====================================================================== Windows: WASAPI
def _wasapi():
    import ctypes
    from ctypes import POINTER, Structure, WINFUNCTYPE, byref, c_long, c_ubyte, c_uint16, c_uint32, c_ulong, c_void_p

    class GUID(Structure):
        _fields_ = [("d1", c_uint32), ("d2", c_uint16), ("d3", c_uint16), ("d4", c_ubyte * 8)]

    def guid(t):
        return GUID.from_buffer_copy(uuid.UUID(t).bytes_le)

    class WAVEFORMATEX(Structure):
        _pack_ = 1
        _fields_ = [("tag", c_uint16), ("kanaele", c_uint16), ("rate", c_uint32), ("bytes_s", c_uint32),
                    ("block", c_uint16), ("bits", c_uint16), ("extra", c_uint16)]

    def methode(obj, nr, *argtypen):
        tabelle = ctypes.cast(obj, POINTER(POINTER(c_void_p)))[0]
        f = WINFUNCTYPE(c_long, c_void_p, *argtypen)(tabelle[nr])

        def aufruf(*a):
            hr = f(obj, *a)
            if hr < 0:
                raise OSError(f"WASAPI-Fehler 0x{hr & 0xFFFFFFFF:08X}")
            return hr
        return aufruf

    def freigeben(obj):
        if obj:
            tabelle = ctypes.cast(obj, POINTER(POINTER(c_void_p)))[0]
            WINFUNCTYPE(c_ulong, c_void_p)(tabelle[2])(obj)

    return {"ctypes": ctypes, "GUID": GUID, "guid": guid, "WAVEFORMATEX": WAVEFORMATEX, "methode": methode,
            "freigeben": freigeben, "c_void_p": c_void_p, "c_uint32": c_uint32, "byref": byref, "POINTER": POINTER}


def windows_strom(aufnahme, weiter, daten):
    """aufnahme=True: Mikrofon -> daten(bytes); False: Lautsprecher <- daten(anzahl_samples) -> bytes.
    Laeuft, bis weiter() False liefert."""
    w = _wasapi()
    ctypes, guid, methode, freigeben = w["ctypes"], w["guid"], w["methode"], w["freigeben"]
    c_void_p, c_uint32, byref, POINTER, GUID = w["c_void_p"], w["c_uint32"], w["byref"], w["POINTER"], w["GUID"]
    ole32, kernel32 = ctypes.windll.ole32, ctypes.windll.kernel32
    kernel32.CreateEventW.restype = c_void_p
    kernel32.WaitForSingleObject.argtypes = [c_void_p, ctypes.c_uint32]
    kernel32.CloseHandle.argtypes = [c_void_p]
    ole32.CoInitializeEx(None, 0)
    aufzaehler = geraet = client = dienst = ereignis = None
    try:
        aufzaehler = c_void_p()
        ole32.CoCreateInstance.argtypes = [POINTER(GUID), c_void_p, ctypes.c_uint32, POINTER(GUID), POINTER(c_void_p)]
        hr = ole32.CoCreateInstance(byref(guid("BCDE0395-E52F-467C-8E3D-C4579291692E")), None, 1,
                                    byref(guid("A95664D2-9614-4F35-A746-DE8DB63617E6")), byref(aufzaehler))
        if hr < 0:
            raise OSError("Kein Audiogeraet")
        geraet = c_void_p()
        try:          # Mikro: Standard-Kommunikationsgeraet (Headset); Lautsprecher: Standardgeraet
            methode(aufzaehler, 4, ctypes.c_int, ctypes.c_int, POINTER(c_void_p))(
                1 if aufnahme else 0, 2 if aufnahme else 0, byref(geraet))
        except OSError:
            raise OSError("Kein Mikrofon gefunden" if aufnahme else "Kein Lautsprecher gefunden")
        client = c_void_p()
        methode(geraet, 3, POINTER(GUID), ctypes.c_uint32, c_void_p, POINTER(c_void_p))(
            byref(guid("1CB9AD4C-DBFA-4c32-B178-C2F568A703B2")), 23, None, byref(client))
        fmt = w["WAVEFORMATEX"](1, 1, RATE, RATE * 2, 2, 16, 0)
        flags = 0x00040000 | 0x80000000 | 0x08000000          # EVENTCALLBACK, AUTOCONVERTPCM, SRC_DEFAULT_QUALITY
        methode(client, 3, ctypes.c_int, ctypes.c_uint32, ctypes.c_int64, ctypes.c_int64, POINTER(w["WAVEFORMATEX"]), c_void_p)(
            0, flags, 800_000, 0, byref(fmt), None)            # 80 ms Puffer
        ereignis = kernel32.CreateEventW(None, False, False, None)
        methode(client, 13, c_void_p)(ereignis)
        groesse = c_uint32()
        methode(client, 4, POINTER(c_uint32))(byref(groesse))
        iid = "C8ADBD64-E71E-48a0-A4DE-185C395CD317" if aufnahme else "F294ACFC-3146-4483-A7BF-ADDCA7C260E2"
        dienst = c_void_p()
        methode(client, 14, POINTER(GUID), POINTER(c_void_p))(byref(guid(iid)), byref(dienst))
        methode(client, 10)()
        if aufnahme:
            naechstes = methode(dienst, 5, POINTER(c_uint32))
            holen = methode(dienst, 3, POINTER(c_void_p), POINTER(c_uint32), POINTER(c_uint32), c_void_p, c_void_p)
            zurueck = methode(dienst, 4, c_uint32)
            n, ptr, anz, fl = c_uint32(), c_void_p(), c_uint32(), c_uint32()
            while weiter():
                kernel32.WaitForSingleObject(ereignis, 200)
                while True:
                    naechstes(byref(n))
                    if not n.value:
                        break
                    holen(byref(ptr), byref(anz), byref(fl), None, None)
                    stueck = bytes(anz.value * 2) if (fl.value & 2 or not ptr) else ctypes.string_at(ptr, anz.value * 2)
                    zurueck(anz)
                    daten(stueck)
        else:
            fuellstand = methode(client, 6, POINTER(c_uint32))
            holen = methode(dienst, 3, c_uint32, POINTER(c_void_p))
            zurueck = methode(dienst, 4, c_uint32, ctypes.c_uint32)
            pad, ptr = c_uint32(), c_void_p()
            while weiter():
                kernel32.WaitForSingleObject(ereignis, 200)
                fuellstand(byref(pad))
                frei = groesse.value - pad.value
                if frei <= 0:
                    continue
                stueck = daten(frei)
                holen(frei, byref(ptr))
                ctypes.memmove(ptr, stueck, frei * 2)
                zurueck(frei, 0)
        try:
            methode(client, 11)()
        except OSError:
            pass
    finally:
        for o in (dienst, client, geraet, aufzaehler):
            freigeben(o)
        if ereignis:
            kernel32.CloseHandle(ereignis)
        ole32.CoUninitialize()


# ====================================================================== Pi: arecord / aplay
def pi_strom(aufnahme, weiter, daten):
    prog = shutil.which("arecord" if aufnahme else "aplay")
    if not prog:
        raise OSError("alsa-utils fehlen")
    befehl = [prog, "-q", "-t", "raw", "-f", "S16_LE", "-r", str(RATE), "-c", "1"]
    if aufnahme:
        p = subprocess.Popen(befehl, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        try:
            while weiter():
                d = p.stdout.read(BYTES)
                if not d:
                    raise OSError("Kein Mikrofon gefunden")
                daten(d)
        finally:
            p.kill()
            p.wait()
    else:
        p = subprocess.Popen(befehl + ["--buffer-time=120000"], stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
        try:
            naechste = time.monotonic()
            while weiter():
                p.stdin.write(daten(BILD))
                p.stdin.flush()
                naechste += BILD / RATE
                pause = naechste - time.monotonic()
                if pause > 0:
                    time.sleep(pause)
                elif pause < -0.5:
                    naechste = time.monotonic()
        finally:
            p.kill()
            p.wait()


def strom(aufnahme, weiter, daten):
    (windows_strom if sys.platform == "win32" else pi_strom)(aufnahme, weiter, daten)


# ====================================================================== Sprechtaste
MAUS_NAMEN = {1: "Linke Maustaste", 2: "Rechte Maustaste", 4: "Mittlere Maustaste",
              5: "Maus-Seitentaste 1", 6: "Maus-Seitentaste 2"}
LINUX_NAMEN = {29: "Strg links", 97: "Strg rechts", 42: "Umschalt links", 54: "Umschalt rechts", 56: "Alt",
               100: "AltGr", 57: "Leertaste", 58: "Feststelltaste", 15: "Tab", 41: "Zirkumflex (^)",
               272: "Linke Maustaste", 273: "Rechte Maustaste", 274: "Mittlere Maustaste",
               275: "Maus-Seitentaste 1", 276: "Maus-Seitentaste 2", 277: "Maus-Taste vor", 278: "Maus-Taste zurück"}
for _i in range(1, 11):
    LINUX_NAMEN[58 + _i] = f"F{_i}"
LINUX_NAMEN.update({87: "F11", 88: "F12"})
for _c, _b in zip(range(16, 26), "QWERTZUIOP"):
    LINUX_NAMEN[_c] = _b
for _c, _b in zip(range(30, 39), "ASDFGHJKL"):
    LINUX_NAMEN[_c] = _b
for _c, _b in zip(range(44, 51), "YXCVBNM"):
    LINUX_NAMEN[_c] = _b


def _win_name(vk):
    if vk in MAUS_NAMEN:
        return MAUS_NAMEN[vk]
    import ctypes
    sc = ctypes.windll.user32.MapVirtualKeyW(vk, 0)
    if vk in (0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x2E, 0xA3, 0xA5):
        sc |= 0x100
    puffer = ctypes.create_unicode_buffer(64)
    if ctypes.windll.user32.GetKeyNameTextW(sc << 16, puffer, 64):
        return puffer.value
    return f"Taste {vk}"


class Sprechtaste:
    """Fragt die gewaehlte Taste systemweit ab. taste: {"art": "win"/"linux", "code": n, "name": "..."}"""

    def __init__(self):
        self.taste = None
        self.gedrueckt = False
        self._lernen = None                 # Callback, solange „Taste druecken …“ laeuft
        self._linux_unten = set()
        if sys.platform != "win32":
            threading.Thread(target=self._linux_lesen, daemon=True).start()

    def unten(self):
        t = self.taste
        if not t:
            return False
        if sys.platform == "win32":
            import ctypes
            return t.get("art") == "win" and bool(ctypes.windll.user32.GetAsyncKeyState(int(t["code"])) & 0x8000)
        return t.get("art") == "linux" and int(t["code"]) in self._linux_unten

    def lernen(self, sekunden=10):
        """Wartet auf die naechste gedrueckte Taste und liefert sie (oder None)."""
        ende = time.time() + sekunden
        if sys.platform == "win32":
            import ctypes
            gs = ctypes.windll.user32.GetAsyncKeyState
            schon = {vk for vk in range(1, 255) if gs(vk) & 0x8000}
            time.sleep(0.25)
            while time.time() < ende:
                for vk in range(1, 255):
                    if vk in (0x10, 0x11, 0x12):          # allgemeine Umschalt/Strg/Alt: die genaue (links/rechts) nehmen
                        continue
                    if gs(vk) & 0x8000 and vk not in schon:
                        if vk == 1:                       # linke Maustaste waere ungeschickt (Klick auf den Knopf)
                            continue
                        return {"art": "win", "code": vk, "name": _win_name(vk)}
                schon = {vk for vk in schon if gs(vk) & 0x8000}
                time.sleep(0.02)
            return None
        ergebnis = []
        ereignis = threading.Event()

        def gefunden(code):
            if code != 272:
                ergebnis.append(code)
                ereignis.set()
        self._lernen = gefunden
        try:
            ereignis.wait(sekunden)
        finally:
            self._lernen = None
        if not ergebnis:
            return None
        c = ergebnis[0]
        return {"art": "linux", "code": c, "name": LINUX_NAMEN.get(c, f"Taste {c}")}

    def _linux_lesen(self):
        fmt = "llHHi"
        groesse = struct.calcsize(fmt)
        offen = {}
        while True:
            try:
                da = set(os.listdir("/dev/input"))
                for k in [k for k, v in offen.items() if v is None or k not in da]:
                    if offen[k] is not None:
                        try:
                            os.close(offen[k])
                        except OSError:
                            pass
                    del offen[k]                       # beim naechsten Mal neu versuchen (Rechte kommen oft spaeter)
                for n in da:
                    if n.startswith("event") and n not in offen:
                        try:
                            offen[n] = os.open("/dev/input/" + n, os.O_RDONLY | os.O_NONBLOCK)
                        except OSError:
                            offen[n] = None
                fds = [f for f in offen.values() if f is not None]
                if not fds:
                    time.sleep(5)
                    continue
                bereit, _, _ = select.select(fds, [], [], 5)
                for f in bereit:
                    try:
                        roh = os.read(f, groesse * 32)
                    except OSError:
                        for k, v in list(offen.items()):
                            if v == f:
                                os.close(f)
                                del offen[k]
                        continue
                    for i in range(0, len(roh) - groesse + 1, groesse):
                        _, _, typ, code, wert = struct.unpack_from(fmt, roh, i)
                        if typ != 1:                           # EV_KEY
                            continue
                        if wert == 1:
                            self._linux_unten.add(code)
                            if self._lernen:
                                self._lernen(code)
                        elif wert == 0:
                            self._linux_unten.discard(code)
            except Exception:
                time.sleep(5)
