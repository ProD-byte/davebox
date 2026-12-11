"""Dave Box – Sprechfunk mit Freunden (wie TeamSpeak/Discord, nur fuer das Heimnetz und die Freunde-Netze).

- Wer „Sprechfunk“ einschaltet, ist im gemeinsamen Funk aller Boxen, die ihn auch an haben (Meldung ueber
  lan.py: "funk": True). Gesprochen wird direkt von Box zu Box per UDP (Port PORT), kein Server dazwischen.
- Senden: Push-to-Talk (frei belegbare Taste, auch Maustaste, wirkt auch mitten im Spiel) oder dauerhaft mit
  Rauschsperre (sendet nur, wenn man wirklich spricht).
- Ton: 16 kHz Mono, mu-law (8 Bit) in 20-ms-Paketen = 64 kbit/s je Sprecher. Empfang mit kleinem Puffer,
  alle Sprecher werden gemischt.
- Angenommen werden nur Pakete aus privaten Netzen bzw. den Freunde-Netzen und nur von Boxen, die gerade im
  Funk sind.
"""
import array
import collections
import ipaddress
import math
import socket
import struct
import sys
import threading
import time

import funk_geraet as geraet

PORT = 21217
KENNUNG = b"DVF1"
QUITTUNG = b"DVFQ"              # „ich hoere dich“: kurz zurueck an den Sprecher (4 + 12 Bytes)
ZIEL_PEGEL = 3500               # automatische Lautstaerke: Sprache wird ungefaehr auf diesen Pegel gebracht
MAX_VERSTAERKUNG = 8
SCHWELLE = 900                  # Rauschsperre (Dauersenden): ab diesem Pegel wird gesendet
NACHLAUF = 0.4                  # so lange nach dem letzten lauten Stueck weitersenden


# ---------------------------------------------------------------- mu-law
def _ulaw_kodieren(s):
    s = max(-32635, min(32635, s))
    vz = 0x80 if s < 0 else 0
    s = abs(s) + 0x84
    exp = 7
    m = 0x4000
    while exp > 0 and not (s & m):
        exp -= 1
        m >>= 1
    mant = (s >> (exp + 3)) & 0x0F
    return ~(vz | (exp << 4) | mant) & 0xFF


def _ulaw_dekodieren(u):
    u = ~u & 0xFF
    vz, exp, mant = u & 0x80, (u >> 4) & 0x07, u & 0x0F
    s = ((mant << 3) + 0x84) << exp
    s -= 0x84
    return -s if vz else s


KOD = bytes(_ulaw_kodieren(s - 65536 if s >= 32768 else s) for s in range(65536))
DEKOD = array.array("h", [_ulaw_dekodieren(u) for u in range(256)])


def kodieren(pcm):
    a = array.array("h", pcm)
    if sys.byteorder != "little":
        a.byteswap()
    return bytes(KOD[s & 0xFFFF] for s in a)


def dekodieren(roh):
    return array.array("h", (DEKOD[b] for b in roh))


class _Puffer(collections.deque):
    """Empfangspuffer eines Sprechers; laeuft = er wird gerade abgespielt."""
    laeuft = False


def _privat(ip):
    try:
        return ipaddress.ip_address(ip).is_private
    except ValueError:
        return False


class Funk:
    def __init__(self, lan, ich, einstellungen, erlaubt=None, port=PORT):
        """lan: LanParty (online-Liste), ich: eigene Kennung (12 Zeichen),
        einstellungen(): {"funk_modus": "ptt"/"dauer", "funk_taste": {...}, "funk_lautst": 0-150}"""
        self.lan, self.ich = lan, ich.encode("ascii")[:12].ljust(12, b"_")
        self.einstellungen = einstellungen
        self.port = port
        self.erlaubt = erlaubt or (lambda ip: False)
        self.an = False
        self.stumm = False
        self.taste = geraet.Sprechtaste()
        self.sock = None
        self.sperre = threading.Lock()
        self.puffer = {}                # ich -> deque von Paketen (array h)
        self.sprecher = {}              # ich -> letzte Zeit, in der Ton kam
        self.namen = {}
        self.sendet = False
        self.pegel = 0
        self.fehler = ""
        self._nr = 0
        self._laut_bis = 0
        self._sprachpegel = float(ZIEL_PEGEL)   # gleitender Pegel beim Sprechen (fuer die automatische Lautstaerke)
        self._gesendet = 0.0                    # wann zuletzt Ton rausging
        self._gesendet_seit = 0.0               # seit wann ununterbrochen gesendet wird
        self.hoert = {}                         # ich -> wann diese Box zuletzt „ich hoere dich“ gemeldet hat
        self._quittiert = {}                    # ich -> wann wir ihr zuletzt quittiert haben
        self._mix_rest = array.array("h")
        self._lauf = 0                  # Durchgang: aus und gleich wieder an -> alte Threads hoeren sicher auf
        self._e = ({}, 0.0)             # Einstellungen, kurz zwischengespeichert (sonst 100-mal pro Sekunde gelesen)

    # ------------------------------------------------------------ an / aus
    def einschalten(self):
        if self.an:
            return
        self.fehler = ""
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            self.sock.bind(("0.0.0.0", self.port))
        except OSError:
            self.sock.close()
            self.sock = None
            raise RuntimeError("Der Sprechfunk lässt sich nicht starten (Port belegt?).")
        self._lauf += 1
        self._mix_rest = array.array("h")
        self.an = True
        self.taste.taste = (self.einstellungen().get("funk_taste") or None)
        for ziel in (self._empfangen, self._aufnehmen, self._abspielen):
            threading.Thread(target=ziel, args=(self._lauf,), daemon=True).start()

    def _laeuft(self, lauf):
        return self.an and lauf == self._lauf

    def _einst(self):
        e, zeit = self._e
        if time.time() - zeit > 1:
            e = self.einstellungen()
            self._e = (e, time.time())
        return e

    def ausschalten(self):
        self.an = False
        self.sendet = False
        s, self.sock = self.sock, None
        if s:
            try:
                s.close()
            except OSError:
                pass
        with self.sperre:
            self.puffer.clear()
            self.sprecher.clear()
        self.hoert.clear()

    # ------------------------------------------------------------ wer ist im Funk
    def teilnehmer(self):
        return [b for b in self.lan.online() if b.get("funk")]

    def status(self):
        jetzt = time.time()
        e = self.einstellungen()
        leute = []
        # gerade laenger als 2,5 s gesprochen: dann wissen wir, ob es bei den anderen ankommt
        frisch = jetzt - self._gesendet < 4 and self._gesendet - self._gesendet_seit > 2.5
        for b in self.teilnehmer():
            hoert = jetzt - self.hoert.get(b["ich"], 0) < 4
            leute.append({"box": b["box"], "ich": b["ich"], "freunde": b.get("freunde"),
                          "spricht": jetzt - self.sprecher.get(b["ich"], 0) < 0.35,
                          # True = hoert dich, False = du sprichst, aber dort kommt nichts an, None = weiss nicht
                          "hoert": True if hoert else (False if frisch else None)})
        return {"an": self.an, "sendet": self.an and self.sendet, "stumm": self.stumm, "pegel": self.pegel,
                "modus": e.get("funk_modus", "ptt"), "taste": e.get("funk_taste"), "lautst": e.get("funk_lautst", 100),
                "leute": leute, "fehler": self.fehler}

    # ------------------------------------------------------------ Mikrofon -> Netz
    def _darf_senden(self, pcm):
        a = array.array("h", pcm)
        pegel = int(math.sqrt(sum(x * x for x in a[::4]) / max(1, len(a) // 4))) if a else 0
        self.pegel = pegel
        if self.stumm:
            return False
        if self._einst().get("funk_modus", "ptt") == "dauer":
            if pegel > SCHWELLE:
                self._laut_bis = time.time() + NACHLAUF
            return time.time() < self._laut_bis
        return self.taste.unten()

    def _aufnehmen(self, lauf):
        rest = b""
        while self._laeuft(lauf):
            def stueck(d):
                nonlocal rest
                rest += d
                while len(rest) >= geraet.BYTES:
                    pcm, rest = rest[:geraet.BYTES], rest[geraet.BYTES:]
                    self._senden(pcm)
            try:
                geraet.strom(True, lambda: self._laeuft(lauf), stueck)
            except Exception as e:
                self.fehler = str(e)
                self.pegel = 0
                time.sleep(3)

    def _lauter(self, pcm):
        """Automatische Lautstaerke: leise Mikrofone (Laptop, weit weg) auf Sprachpegel bringen, laute nicht."""
        if self.pegel > 250:                                    # nur echte Sprache zaehlt, nicht Rauschen
            self._sprachpegel = self._sprachpegel * 0.97 + self.pegel * 0.03
        faktor = max(1.0, min(MAX_VERSTAERKUNG, ZIEL_PEGEL / max(1.0, self._sprachpegel)))
        if faktor < 1.05:
            return pcm
        return array.array("h", (max(-32768, min(32767, int(x * faktor))) for x in array.array("h", pcm))).tobytes()

    def _senden(self, pcm):
        war = self.sendet
        self.sendet = self._darf_senden(pcm)
        if not self.sendet or not self.sock:
            return
        jetzt = time.time()
        if not war:
            self._gesendet_seit = jetzt
        self._gesendet = jetzt
        self._nr = (self._nr + 1) & 0xFFFFFFFF
        paket = KENNUNG + self.ich + struct.pack("<I", self._nr) + kodieren(self._lauter(pcm))
        for b in self.teilnehmer():
            try:
                self.sock.sendto(paket, (b["ip"], int(b.get("funk_port") or PORT)))
            except (OSError, ValueError):
                pass

    # ------------------------------------------------------------ Netz -> Puffer
    def _empfangen(self, lauf):
        while self._laeuft(lauf):
            s = self.sock
            if not s:
                break
            try:
                roh, (ip, port) = s.recvfrom(2048)
            except OSError:
                break
            if not (_privat(ip) or self.erlaubt(ip)):
                continue
            if len(roh) == 16 and roh[:4] == QUITTUNG:          # eine andere Box hoert uns
                self.hoert[roh[4:16].decode("ascii", "replace").rstrip("_")] = time.time()
                continue
            if len(roh) != 20 + geraet.BILD or roh[:4] != KENNUNG:
                continue
            wer = roh[4:16].decode("ascii", "replace").rstrip("_")
            if not any(b["ich"] == wer for b in self.teilnehmer()):
                continue
            if time.time() - self._quittiert.get(wer, 0) > 0.5:  # dem Sprecher sagen, dass es ankommt
                self._quittiert[wer] = time.time()
                try:
                    s.sendto(QUITTUNG + self.ich, (ip, port))
                except OSError:
                    pass
            with self.sperre:
                q = self.puffer.setdefault(wer, _Puffer())
                q.append(dekodieren(roh[20:]))
                while len(q) > 12:                     # zu weit hinten: Altes verwerfen
                    q.popleft()
                self.sprecher[wer] = time.time()

    # ------------------------------------------------------------ Puffer -> Lautsprecher
    def _mischen(self):
        """Ein 20-ms-Stueck aus allen Sprechern (Stille, wenn niemand spricht)."""
        summe = None
        with self.sperre:
            for wer, q in list(self.puffer.items()):
                if not q:
                    continue
                if not q.laeuft:
                    if len(q) < 3:                     # erst etwas Vorrat (60 ms) gegen Ruckeln
                        continue
                    q.laeuft = True
                stueck = q.popleft()
                if not q:
                    q.laeuft = False
                if summe is None:
                    summe = array.array("i", stueck)
                else:
                    for i, x in enumerate(stueck):
                        summe[i] += x
        if summe is None:
            return array.array("h", bytes(geraet.BYTES))
        faktor = max(0, min(150, int(self._einst().get("funk_lautst", 100)))) / 100
        return array.array("h", (max(-32768, min(32767, int(x * faktor))) for x in summe))

    def _abspielen(self, lauf):
        while self._laeuft(lauf):
            def daten(n):
                while len(self._mix_rest) < n:
                    self._mix_rest.extend(self._mischen())
                aus, self._mix_rest = self._mix_rest[:n], self._mix_rest[n:]
                return aus.tobytes()
            try:
                geraet.strom(False, lambda: self._laeuft(lauf), daten)
            except Exception as e:
                self.fehler = str(e)
                time.sleep(3)

