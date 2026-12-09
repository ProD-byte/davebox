"""Dave Box – Ton fuer „Freunde schauen zu“.

Liefert den Ton des laufenden Spiels als rohe PCM-Daten (16 Bit, Stereo, RATE Hz) in kleinen Stuecken.

- Windows (ab Windows 10 Build 20348 / Windows 11): nur der Ton des Spiel-Prozesses (samt Kind-Prozessen)
  ueber die Prozess-Loopback-Schnittstelle von WASAPI – Discord, Musik oder andere Programme bleiben draussen.
  Rein mit ctypes, damit es ueber die normalen Programm-Updates mitkommt (kein Helfer-Programm noetig).
- Pi: der Ton der Box (Monitor des Standard-Ausgangs) per parec oder pw-record. Auf der Box klingt ohnehin
  nur das Spiel.
"""
import shutil
import subprocess
import sys
import threading
import uuid

RATE = 32000
KANAELE = 2
BYTES_JE_BILD = 4             # 16 Bit x 2 Kanaele


# ====================================================================== Windows
def windows_moeglich():
    if sys.platform != "win32":
        return False
    try:
        return sys.getwindowsversion().build >= 20348
    except Exception:
        return False


def windows_aufnahme(pid, weiter, raus):
    """Nimmt den Ton von Prozess pid (mit Kind-Prozessen) auf, bis weiter() False liefert.
    raus(bytes) bekommt die PCM-Stuecke. Wirft OSError, wenn es nicht klappt."""
    import ctypes
    from ctypes import POINTER, Structure, WINFUNCTYPE, byref, c_long, c_ubyte, c_uint16, c_uint32, c_ulong, c_void_p

    class GUID(Structure):
        _fields_ = [("d1", c_uint32), ("d2", c_uint16), ("d3", c_uint16), ("d4", c_ubyte * 8)]

    def guid(text):
        return GUID.from_buffer_copy(uuid.UUID(text).bytes_le)

    IID_UNKNOWN = guid("00000000-0000-0000-C000-000000000046")
    IID_AGILE = guid("94ea2b94-e9cc-49e0-c0ff-ee64ca8f5b90")
    IID_HANDLER = guid("41D949AB-9862-444A-80F6-C261334DA5EB")
    IID_AUDIOCLIENT = guid("1CB9AD4C-DBFA-4c32-B178-C2F568A703B2")
    IID_CAPTURE = guid("C8ADBD64-E71E-48a0-A4DE-185C395CD317")

    class PARAMS(Structure):           # AUDIOCLIENT_ACTIVATION_PARAMS
        _fields_ = [("typ", c_uint32), ("pid", c_uint32), ("modus", c_uint32)]

    class BLOB(Structure):
        _fields_ = [("groesse", c_ulong), ("daten", c_void_p)]

    class PROPVARIANT(Structure):
        _fields_ = [("vt", c_uint16), ("r1", c_uint16), ("r2", c_uint16), ("r3", c_uint16), ("blob", BLOB)]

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

    ole32 = ctypes.windll.ole32
    kernel32 = ctypes.windll.kernel32
    kernel32.CreateEventW.restype = c_void_p
    kernel32.WaitForSingleObject.argtypes = [c_void_p, c_uint32]
    kernel32.CloseHandle.argtypes = [c_void_p]
    ole32.CoInitializeEx(None, 0)                     # COINIT_MULTITHREADED

    # --- Abschluss-Melder (IActivateAudioInterfaceCompletionHandler) als kleines COM-Objekt
    fertig = threading.Event()
    QI = WINFUNCTYPE(c_long, c_void_p, POINTER(GUID), POINTER(c_void_p))
    REF = WINFUNCTYPE(c_ulong, c_void_p)
    DONE = WINFUNCTYPE(c_long, c_void_p, c_void_p)

    def qi(this, iid, aus):
        g = bytes(iid.contents)
        if g in (bytes(IID_UNKNOWN), bytes(IID_AGILE), bytes(IID_HANDLER)):
            aus[0] = this
            return 0
        aus[0] = None
        return -2147467262                             # E_NOINTERFACE

    def done(this, op):
        fertig.set()
        return 0

    rueckrufe = (QI(qi), REF(lambda this: 1), REF(lambda this: 1), DONE(done))

    class VTABELLE(Structure):
        _fields_ = [("qi", QI), ("addref", REF), ("release", REF), ("done", DONE)]

    class MELDER(Structure):
        _fields_ = [("vt", POINTER(VTABELLE))]

    vt = VTABELLE(*rueckrufe)
    melder = MELDER(ctypes.pointer(vt))

    params = PARAMS(1, int(pid), 0)                    # PROCESS_LOOPBACK, INCLUDE_TARGET_PROCESS_TREE
    pv = PROPVARIANT(65, 0, 0, 0, BLOB(ctypes.sizeof(params), ctypes.cast(byref(params), c_void_p)))
    aktivieren = ctypes.windll.mmdevapi.ActivateAudioInterfaceAsync
    aktivieren.argtypes = [ctypes.c_wchar_p, POINTER(GUID), POINTER(PROPVARIANT), c_void_p, POINTER(c_void_p)]
    aktivieren.restype = c_long
    op = c_void_p()
    client = capture = ereignis = None
    try:
        hr = aktivieren("VAD\\Process_Loopback", byref(IID_AUDIOCLIENT), byref(pv), ctypes.addressof(melder), byref(op))
        if hr < 0:
            raise OSError(f"Ton-Abgriff nicht moeglich (0x{hr & 0xFFFFFFFF:08X})")
        if not fertig.wait(5):
            raise OSError("Ton-Abgriff antwortet nicht")
        ergebnis, punk = c_long(), c_void_p()
        methode(op, 3, POINTER(c_long), POINTER(c_void_p))(byref(ergebnis), byref(punk))
        if ergebnis.value < 0 or not punk:
            raise OSError(f"Ton-Abgriff abgelehnt (0x{ergebnis.value & 0xFFFFFFFF:08X})")
        client = punk
        fmt = WAVEFORMATEX(1, KANAELE, RATE, RATE * BYTES_JE_BILD, BYTES_JE_BILD, 16, 0)
        flags = 0x00020000 | 0x00040000 | 0x80000000 | 0x08000000   # LOOPBACK, EVENTCALLBACK, AUTOCONVERTPCM, SRC_DEFAULT_QUALITY
        methode(client, 3, ctypes.c_int, c_uint32, ctypes.c_int64, ctypes.c_int64, POINTER(WAVEFORMATEX), c_void_p)(
            0, flags, 2_000_000, 0, byref(fmt), None)
        ereignis = kernel32.CreateEventW(None, False, False, None)
        methode(client, 13, c_void_p)(ereignis)
        cap = c_void_p()
        methode(client, 14, POINTER(GUID), POINTER(c_void_p))(byref(IID_CAPTURE), byref(cap))
        capture = cap
        naechstes = methode(capture, 5, POINTER(c_uint32))
        holen = methode(capture, 3, POINTER(c_void_p), POINTER(c_uint32), POINTER(c_uint32), c_void_p, c_void_p)
        zurueck = methode(capture, 4, c_uint32)
        methode(client, 10)()                          # Start
        n, daten, bilder, fl = c_uint32(), c_void_p(), c_uint32(), c_uint32()
        while weiter():
            kernel32.WaitForSingleObject(ereignis, 200)
            stueck = bytearray()
            while True:
                naechstes(byref(n))
                if not n.value:
                    break
                holen(byref(daten), byref(bilder), byref(fl), None, None)
                laenge = bilder.value * BYTES_JE_BILD
                if fl.value & 2 or not daten:          # AUDCLNT_BUFFERFLAGS_SILENT
                    stueck += bytes(laenge)
                else:
                    stueck += ctypes.string_at(daten, laenge)
                zurueck(bilder)
            if stueck:
                raus(bytes(stueck))
        try:
            methode(client, 11)()                      # Stop
        except OSError:
            pass
    finally:
        freigeben(capture)
        freigeben(client)
        freigeben(op)
        if ereignis:
            kernel32.CloseHandle(ereignis)
        ole32.CoUninitialize()


# ====================================================================== Pi
def pi_befehl():
    """Aufnahme-Befehl fuer den Ton der Box (Monitor des Standard-Ausgangs) oder None."""
    if sys.platform == "win32":
        return None
    if shutil.which("parec"):
        return ["parec", "--device=@DEFAULT_MONITOR@", "--format=s16le", f"--rate={RATE}",
                f"--channels={KANAELE}", "--raw", "--latency-msec=40"]
    if shutil.which("pw-record"):
        return ["pw-record", "--raw", "--rate", str(RATE), "--channels", str(KANAELE), "--format", "s16",
                "-P", "{ stream.capture.sink = true }", "-"]
    if shutil.which("gst-launch-1.0"):
        return ["gst-launch-1.0", "-q", "pulsesrc", "device=@DEFAULT_MONITOR@", "!", "audioconvert", "!",
                "audioresample", "!", f"audio/x-raw,format=S16LE,rate={RATE},channels={KANAELE}", "!", "fdsink", "fd=1"]
    return None


def pi_aufnahme(weiter, raus):
    """Ton der Box aufnehmen, bis weiter() False liefert."""
    befehl = pi_befehl()
    if not befehl:
        raise OSError("Kein Ton-Aufnahme-Programm gefunden")
    p = subprocess.Popen(befehl, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        stueck = RATE * BYTES_JE_BILD // 25            # 40 ms
        while weiter():
            d = p.stdout.read1(stueck) if hasattr(p.stdout, "read1") else p.stdout.read(stueck)
            if not d:
                raise OSError("Ton-Aufnahme beendet")
            raus(d)
    finally:
        p.kill()
        p.wait()


def moeglich():
    return windows_moeglich() or bool(pi_befehl())
