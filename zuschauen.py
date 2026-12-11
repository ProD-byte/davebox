"""Dave Box – Freunde schauen live zu.

Schaltet man „Freunde schauen zu“ ein, oeffnet die Box einen kleinen Zuschau-Dienst (Port 21216).
Freunde im Heimnetz oder im Freunde-Netz (ZeroTier) oeffnen den Link im Browser und sehen das laufende
Spiel als Live-Bild (MJPEG) mit Ton (rohes PCM, siehe zuschau_ton.py). Bedienen koennen sie nichts.

- Zugang nur mit dem Geheimcode im Link (neu bei jedem Einschalten) und nur aus privaten Netzen
  (Heimnetz, Freunde-Netz) – nie aus dem offenen Internet.
- Es wird nur das Spiel gezeigt, nie der restliche Bildschirm: Windows fotografiert nur das Spielfenster
  (pause.fenster_pil), der Pi den Bildschirm per grim, waehrend ein Spiel vorn ist. Laeuft kein Spiel
  oder ist es pausiert, sehen die Zuschauer eine Warte-Tafel.
- Ton: Windows nimmt nur den Ton des Spiel-Prozesses ab, der Pi den Ton der Box. Gesendet wird nur,
  waehrend ein Spiel laeuft und nicht pausiert ist.
- Fotografiert und aufgenommen wird nur, solange jemand zuschaut bzw. zuhoert.
"""
import collections
import io
import ipaddress
import json
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import pause
import zuschau_steuern
import zuschau_ton

PORT = 21216
BREITE = 960            # groesser wird das Bild nicht verschickt
QUALITAET = 65
BILDER_JE_SEKUNDE = 12 if sys.platform == "win32" else 8
MAX_ZUSCHAUER = 8


def eigene_adressen():
    """IPv4-Adressen der Box (erste = Standardroute), ohne 127.x."""
    liste = []
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.5)
        s.connect(("192.0.2.1", 9))
        liste.append(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            a = info[4][0]
            if not a.startswith("127.") and a not in liste:
                liste.append(a)
    except OSError:
        pass
    if sys.platform != "win32" and shutil.which("hostname"):
        try:
            aus = subprocess.run(["hostname", "-I"], capture_output=True, text=True, timeout=3).stdout
            liste += [a for a in aus.split() if "." in a and not a.startswith("127.") and a not in liste]
        except Exception:
            pass
    return liste


def _privat(ip):
    try:
        a = ipaddress.ip_address(ip.split("%")[0])
        if a.version == 6 and a.ipv4_mapped:
            a = a.ipv4_mapped
        return a.is_private or a.is_loopback or a.is_link_local
    except ValueError:
        return False


def _schrift(groesse):
    """Schrift mit Umlauten (die eingebaute PIL-Schrift kann kein ä/ö/ü)."""
    from PIL import ImageFont
    for name in ("segoeui.ttf", "arial.ttf", "DejaVuSans.ttf",
                 "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/TTF/DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, groesse)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=groesse)
    except Exception:
        return None


class Zuschauen:
    def __init__(self, spiel, bind="0.0.0.0", port=PORT, erlaubt=None, freunde_adressen=None):
        """spiel() -> (name, pid, pausiert) oder None, wenn kein Spiel laeuft.
        erlaubt(ip) -> True fuer zusaetzlich erlaubte Adressen (z. B. Freunde-Netz)."""
        self.spiel = spiel
        self.bind, self.port = bind, port
        self.erlaubt = erlaubt or (lambda ip: False)
        self.freunde_adressen = freunde_adressen or (lambda: [])     # eigene Adressen in Freunde-Netzen
        self.sperre = threading.Lock()
        self.neu = threading.Condition()
        self.server = None
        self.code = None
        self.zuschauer = {}            # Verbindungs-Nr -> IP
        self._nr = 0
        self.bild, self.bild_nr, self.zustand = None, 0, "warten"
        self._tafeln = {}
        self._fotograf = None
        self.hoerer = {}               # Verbindungs-Nr -> IP (Ton)
        self.ton_neu = threading.Condition()
        self.ton_teile = collections.deque(maxlen=60)
        self.ton_nr = 0
        self._tonmann = None
        self.steuern = None            # {"s": Geheimnis, "ip": Helfer, "box": Name, "bis": Zeit} – nur nach Erlaubnis

    # ------------------------------------------------------------ an / aus
    def an(self):
        with self.sperre:
            if self.server:
                return self.status()
            self.code = secrets.token_urlsafe(6)
            zs = self

            class Handler(_Handler):
                z = zs
            self.server = ThreadingHTTPServer((self.bind, self.port), Handler)
            self.server.daemon_threads = True
            threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return self.status()

    # ------------------------------------------------------------ Fernsteuern zum Helfen
    def steuern_erlauben(self, ip, box, minuten=30):
        self.steuern = {"s": secrets.token_urlsafe(12), "ip": ip, "box": box, "bis": time.time() + minuten * 60}
        return self.steuern["s"]

    def steuern_beenden(self):
        self.steuern = None

    def steuern_aktiv(self):
        st = self.steuern
        if st and (time.time() > st["bis"] or not self.server):
            self.steuern = st = None
        return st

    def aus(self):
        self.steuern = None
        with self.sperre:
            s, self.server, self.code = self.server, None, None
        if s:
            s.shutdown()
            s.server_close()
        with self.neu:
            self.neu.notify_all()          # offene Stroeme beenden sich
        with self.ton_neu:
            self.ton_neu.notify_all()
        return self.status()

    def status(self):
        an = bool(self.server)
        adressen = eigene_adressen() if an else []
        freunde = []
        if an and not self.bind.startswith("127."):
            try:
                freunde = [a for a in self.freunde_adressen() if a]
            except Exception:
                freunde = []
        if an and self.bind.startswith("127."):
            adressen = ["127.0.0.1"]
        heim = [a for a in adressen if a not in freunde]
        url = lambda a: f"http://{a}:{self.port}/?k={self.code}"
        return {"an": an, "port": self.port, "code": self.code,
                "links": [url(a) for a in freunde + heim],
                "linkarten": [{"url": url(a), "art": "freunde"} for a in freunde] + [{"url": url(a), "art": "heim"} for a in heim],
                "zuschauer": len(set(self.zuschauer.values())), "verbindungen": len(self.zuschauer),
                "ton": zuschau_ton.moeglich(),
                "steuert": (self.steuern_aktiv() or {}).get("box")}

    # ------------------------------------------------------------ Bilder
    def _tafel(self, art, name=""):
        """Warte-Tafel, wenn gerade nichts zu sehen ist."""
        schluessel = (art, name)
        if schluessel in self._tafeln:
            return self._tafeln[schluessel]
        from PIL import Image, ImageDraw
        b = Image.new("RGB", (640, 400), (18, 22, 40))
        d = ImageDraw.Draw(b)
        for y in range(0, 400, 4):
            d.line([(0, y), (640, y)], fill=(14, 17, 32))
        zeilen = {"warten": ["Gerade läuft kein Spiel.", "Gleich geht's los …"],
                  "pause": ["Pause", name]}[art]
        gross, klein = _schrift(34), _schrift(22)
        d.text((320, 170), zeilen[0], fill=(255, 210, 90), font=gross, anchor="mm")
        if zeilen[1]:
            d.text((320, 225), zeilen[1], fill=(170, 180, 220), font=klein, anchor="mm")
        d.text((320, 370), "DAVE BOX · LIVE", fill=(80, 90, 140), font=klein, anchor="mm")
        self._tafeln[schluessel] = self._jpeg(b)
        return self._tafeln[schluessel]

    @staticmethod
    def _jpeg(bild):
        if bild.width > BREITE:
            bild = bild.resize((BREITE, round(bild.height * BREITE / bild.width)))
        elif bild.width < 480:        # 320x200-Spiele vergroessern, damit es im Browser nicht verwaschen wirkt
            f = 2 if bild.width * 2 <= BREITE else 1
            bild = bild.resize((bild.width * f, bild.height * f), 0)
        aus = io.BytesIO()
        bild.convert("RGB").save(aus, "JPEG", quality=QUALITAET)
        return aus.getvalue()

    def _foto(self, pid):
        if sys.platform == "win32":
            b = pause.fenster_pil(pid)
            return self._jpeg(b) if b is not None else None
        if not shutil.which("grim"):
            return None
        try:   # Pi (labwc): ganzer Bildschirm – das Spiel steht im Vollbild vorn
            r = subprocess.run(["grim", "-t", "ppm", "-"], capture_output=True, timeout=3)
            if r.returncode or not r.stdout:
                return None
            from PIL import Image
            return self._jpeg(Image.open(io.BytesIO(r.stdout)))
        except Exception:
            return None

    def _fotografieren(self):
        while self.server and self.zuschauer:
            t0 = time.time()
            s = None
            try:
                s = self.spiel()
            except Exception:
                pass
            if not s:
                bild, zustand = self._tafel("warten"), "warten"
            elif s[2]:
                bild, zustand = self._tafel("pause", s[0]), "pause"
            else:
                bild = self._foto(s[1])
                zustand = "spiel"
                if bild is None:              # Fenster gerade nicht greifbar: letztes Bild stehen lassen
                    bild = self.bild if self.zustand == "spiel" and self.bild else self._tafel("warten")
            with self.neu:
                if bild is not self.bild:             # gleiche Tafel nicht dauernd neu schicken
                    self.bild, self.zustand = bild, zustand
                    self.bild_nr += 1
                    self.neu.notify_all()
            time.sleep(max(0.02, 1 / BILDER_JE_SEKUNDE - (time.time() - t0)))
        self._fotograf = None

    def _dazu(self, ip):
        with self.sperre:
            self._nr += 1
            nr = self._nr
            self.zuschauer[nr] = ip
            if not self._fotograf:
                self._fotograf = threading.Thread(target=self._fotografieren, daemon=True)
                self._fotograf.start()
        return nr

    def _weg(self, nr):
        with self.sperre:
            self.zuschauer.pop(nr, None)

    # ------------------------------------------------------------ Ton
    def _ton_raus(self, d):
        with self.ton_neu:
            self.ton_nr += 1
            self.ton_teile.append((self.ton_nr, d))
            self.ton_neu.notify_all()

    def _ton_spiel(self):
        """Prozess-Nr. des laufenden, nicht pausierten Spiels (Windows) bzw. True (Pi) oder None."""
        try:
            s = self.spiel()
        except Exception:
            return None
        if not s or s[2]:
            return None
        return s[1] if sys.platform == "win32" else True

    def _ton_holen(self):
        while self.server and self.hoerer:
            ziel = self._ton_spiel()
            if not ziel:
                time.sleep(0.3)
                continue
            letzte = [time.time()]

            def weiter():
                if not (self.server and self.hoerer):
                    return False
                if time.time() - letzte[0] > 0.5:      # Spiel gewechselt, beendet oder pausiert?
                    letzte[0] = time.time()
                    return self._ton_spiel() == ziel
                return True
            try:
                if sys.platform == "win32":
                    zuschau_ton.windows_aufnahme(ziel, weiter, self._ton_raus)
                else:
                    zuschau_ton.pi_aufnahme(weiter, self._ton_raus)
            except Exception as e:
                print("Zuschauen: Ton-Abgriff klappt nicht:", e, file=sys.stderr)
                time.sleep(3)
        self._tonmann = None

    def _hoerer_dazu(self, ip):
        with self.sperre:
            self._nr += 1
            nr = self._nr
            self.hoerer[nr] = ip
            if not self._tonmann:
                self._tonmann = threading.Thread(target=self._ton_holen, daemon=True)
                self._tonmann.start()
        return nr

    def _hoerer_weg(self, nr):
        with self.sperre:
            self.hoerer.pop(nr, None)


class _Handler(BaseHTTPRequestHandler):
    z = None
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _antwort(self, code, art, daten, extra=None):
        self.send_response(code)
        self.send_header("Content-Type", art)
        self.send_header("Content-Length", str(len(daten)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(daten)

    def do_GET(self):
        z = self.z
        ip = self.client_address[0]
        url = urlparse(self.path)
        k = parse_qs(url.query).get("k", [""])[0]
        if not (_privat(ip) or z.erlaubt(ip)):
            return self._antwort(403, "text/plain; charset=utf-8", "Nur im Heimnetz oder Freunde-Netz.".encode())
        if not z.code or not secrets.compare_digest(k, z.code):
            return self._antwort(403, "text/html; charset=utf-8", SEITE_FALSCH.encode())
        if url.path == "/":
            return self._antwort(200, "text/html; charset=utf-8", SEITE.encode())
        if url.path == "/info":
            s = None
            try:
                s = z.spiel()
            except Exception:
                pass
            return self._antwort(200, "application/json", json.dumps(
                {"spiel": s[0] if s else None, "pause": bool(s and s[2]), "ton": zuschau_ton.moeglich(),
                 "zuschauer": len(set(z.zuschauer.values()))}).encode())
        if url.path == "/strom":
            return self._strom(ip)
        if url.path == "/ton":
            return self._ton(ip)
        self._antwort(404, "text/plain", b"?")

    def _strom(self, ip):
        z = self.z
        if len(z.zuschauer) >= MAX_ZUSCHAUER:
            return self._antwort(503, "text/plain; charset=utf-8", "Zu viele Zuschauer.".encode())
        nr = z._dazu(ip)
        try:
            self.send_response(200)
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=davebox")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            gesehen = -1
            while z.server:
                with z.neu:
                    if z.bild_nr == gesehen:
                        z.neu.wait(2)
                    bild, gesehen = z.bild, z.bild_nr
                if not z.server:
                    break
                if bild is None:
                    continue
                self.wfile.write(b"--davebox\r\nContent-Type: image/jpeg\r\nContent-Length: "
                                 + str(len(bild)).encode() + b"\r\n\r\n" + bild + b"\r\n")
                self.wfile.flush()
        except (ConnectionError, OSError):
            pass
        finally:
            z._weg(nr)
            self.close_connection = True


    def do_POST(self):
        z = self.z
        ip = self.client_address[0]
        url = urlparse(self.path)
        q = parse_qs(url.query)
        k, s = q.get("k", [""])[0], q.get("s", [""])[0]
        st = z.steuern_aktiv()
        if (url.path != "/taste" or not (_privat(ip) or z.erlaubt(ip)) or not z.code
                or not secrets.compare_digest(k, z.code) or not st or st["ip"] != ip
                or not secrets.compare_digest(s, st["s"])):
            return self._antwort(403, "text/plain; charset=utf-8", "Fernsteuern nicht erlaubt.".encode())
        try:
            n = min(int(self.headers.get("Content-Length") or 0), 2000)
            tasten = json.loads(self.rfile.read(n) or b"[]")
        except (ValueError, OSError):
            return self._antwort(400, "text/plain", b"?")
        spiel = None
        try:
            spiel = z.spiel()
        except Exception:
            pass
        an = 0
        if spiel and not spiel[2]:
            for t in tasten[:20] if isinstance(tasten, list) else []:
                if isinstance(t, dict) and zuschau_steuern.taste(spiel[1] if sys.platform == "win32" else True,
                                                                str(t.get("c", "")), bool(t.get("d"))):
                    an += 1
        self._antwort(200, "application/json", json.dumps({"an": an, "spiel": bool(spiel)}).encode())

    def _ton(self, ip):
        z = self.z
        if len(z.hoerer) >= MAX_ZUSCHAUER or not zuschau_ton.moeglich():
            return self._antwort(503, "text/plain; charset=utf-8", "Kein Ton.".encode())
        nr = z._hoerer_dazu(ip)
        try:
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Ton", f"s16le;{zuschau_ton.RATE};{zuschau_ton.KANAELE}")
            self.send_header("Connection", "close")
            self.end_headers()
            with z.ton_neu:
                gesehen = z.ton_nr
            while z.server:
                with z.ton_neu:
                    if z.ton_nr == gesehen:
                        z.ton_neu.wait(1)
                    neu = [d for n, d in z.ton_teile if n > gesehen]
                    gesehen = z.ton_nr
                if neu:
                    self.wfile.write(b"".join(neu))
                    self.wfile.flush()
        except (ConnectionError, OSError):
            pass
        finally:
            z._hoerer_weg(nr)
            self.close_connection = True


SEITE_FALSCH = """<!doctype html><meta charset="utf-8"><title>Dave Box</title>
<body style="background:#12162a;color:#ccd;font:18px system-ui;display:grid;place-items:center;height:90vh;text-align:center">
<div><b style="color:#ffd25a;font-size:26px">Dave Box · Live</b><br><br>
Dieser Zuschau-Link stimmt nicht (mehr).<br>Bitte den aktuellen Link vom Spieler holen.<br><br>
<small>This watch link is not valid (anymore). Ask the player for the current link.</small></div>"""

SEITE = """<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Dave Box · Live</title><style>
html,body{margin:0;height:100%;background:#0b0e1c;color:#ccd3f0;font:16px system-ui,sans-serif}
body{display:flex;flex-direction:column}
header{display:flex;align-items:center;gap:12px;padding:8px 14px;background:#151a33;border-bottom:2px solid #2a3260}
header b{color:#ffd25a;letter-spacing:1px}
.live{background:#d33;color:#fff;font-size:12px;font-weight:700;padding:2px 7px;border-radius:4px;animation:p 1.6s infinite}
@keyframes p{50%{opacity:.55}}
#spiel{flex:1;opacity:.9}#zahl{font-size:14px;opacity:.75}
main{flex:1;position:relative;min-height:0}
img{position:absolute;inset:8px;width:calc(100% - 16px);height:calc(100% - 16px);object-fit:contain;image-rendering:pixelated}
#weg{position:absolute;inset:0;place-items:center}
html:fullscreen header{display:none}html:fullscreen img{inset:0;width:100%;height:100%}html:fullscreen body{background:#000}
button{background:#2a3260;color:#ccd3f0;border:0;border-radius:6px;padding:6px 10px;font:inherit;cursor:pointer}
#weg{display:none;text-align:center}
#bild{cursor:zoom-in}html:fullscreen #bild{cursor:zoom-out}
#ton.an{background:#ffd25a;color:#1b1a17;font-weight:700}
#steuer{display:none;background:#2f8f4e;color:#fff;font-weight:700;padding:6px 10px;border-radius:6px;font-size:14px}
#steuer.aus{background:#8a3b2e}
#ton.wink{animation:w 1.2s infinite}@keyframes w{50%{background:#4a56a0}}
</style></head><body>
<header><span class="live">LIVE</span><b>DAVE BOX</b><span id="spiel"></span><span id="zahl"></span>
<span id="steuer"></span><button id="ton" class="wink">🔇 Ton an</button><button id="voll">⛶</button></header>
<main><img id="bild" alt=""><div id="weg"></div></main>
<script>
const en = !(navigator.language || "de").toLowerCase().startsWith("de");
const T = en ? {spielt: "is playing", kein: "No game running", pause: "Paused", zu: n => n == 1 ? "1 watching" : n + " watching",
  weg: "Connection lost – trying again …", tonAn: "🔇 Sound on", tonAus: "🔊 Sound"} :
  {spielt: "läuft", kein: "Gerade läuft kein Spiel", pause: "Pause", zu: n => n == 1 ? "1 schaut zu" : n + " schauen zu",
  weg: "Verbindung weg – ich versuche es wieder …", tonAn: "🔇 Ton an", tonAus: "🔊 Ton"};
const k = new URLSearchParams(location.search).get("k") || "";
const bild = document.getElementById("bild"), weg = document.getElementById("weg");
function starten() { bild.src = "strom?k=" + encodeURIComponent(k) + "&t=" + Date.now(); }
bild.onerror = () => { bild.style.display = "none"; weg.style.display = "block"; weg.textContent = T.weg; setTimeout(starten, 3000); };
bild.onload = () => { bild.style.display = ""; weg.style.display = "none"; };
starten();
async function info() {
  try {
    const r = await fetch("info?k=" + encodeURIComponent(k), {cache: "no-store"});
    if (r.status == 403) { location.reload(); return; }
    const i = await r.json();
    if (i.ton === false) tonKnopf.style.display = "none";
    document.getElementById("spiel").textContent = i.spiel ? (i.pause ? T.pause + ": " : "") + i.spiel : T.kein;
    document.getElementById("zahl").textContent = T.zu(i.zuschauer);
    document.title = (i.spiel ? i.spiel + " · " : "") + "Dave Box · Live";
  } catch (e) {}
  setTimeout(info, 3000);
}
info();
/* Ton: rohes PCM (16 Bit, Stereo) per fetch lesen und mit kleinem Puffer lueckenlos abspielen */
const tonKnopf = document.getElementById("ton");
tonKnopf.textContent = T.tonAn;
let ctx = null, lautst = null, tonAn = false, naechste = 0, rest = new Uint8Array(0), leser = null, rate = 32000, kanaele = 2;
window.tonPuffer = 0;
function abspielen(bytes) {
  const alle = new Uint8Array(rest.length + bytes.length); alle.set(rest); alle.set(bytes, rest.length);
  const block = 2 * kanaele, n = Math.floor(alle.length / block);
  rest = alle.slice(n * block);
  if (!n || !tonAn) return;
  const daten = new DataView(alle.buffer, 0, n * block);
  const puffer = ctx.createBuffer(kanaele, n, rate);
  for (let k = 0; k < kanaele; k++) {
    const aus = puffer.getChannelData(k);
    for (let i = 0; i < n; i++) aus[i] = daten.getInt16((i * kanaele + k) * 2, true) / 32768;
  }
  const jetzt = ctx.currentTime;
  if (naechste < jetzt + 0.03 || naechste > jetzt + 0.6) naechste = jetzt + 0.15;   // Luecke oder zu weit hinten: neu ansetzen
  const q = ctx.createBufferSource(); q.buffer = puffer; q.connect(lautst); q.start(naechste);
  naechste += puffer.duration;
  window.tonPuffer++;
}
async function tonHolen() {
  while (tonAn) {
    try {
      const r = await fetch("ton?k=" + encodeURIComponent(k) + "&t=" + Date.now(), {cache: "no-store"});
      if (r.status == 403) { location.reload(); return; }
      if (!r.ok || !r.body) throw new Error("kein Ton");
      const art = (r.headers.get("X-Ton") || "").split(";");
      if (art[1]) rate = +art[1]; if (art[2]) kanaele = +art[2];
      leser = r.body.getReader(); rest = new Uint8Array(0);
      for (;;) { const {done, value} = await leser.read(); if (done || !tonAn) break; abspielen(value); }
    } catch (e) {}
    leser = null;
    if (tonAn) await new Promise(r => setTimeout(r, 2000));
  }
}
tonKnopf.onclick = () => {
  tonKnopf.classList.remove("wink");
  if (!ctx) { ctx = new (window.AudioContext || window.webkitAudioContext)(); lautst = ctx.createGain(); lautst.connect(ctx.destination); window.tonLautst = lautst; }
  ctx.resume();
  tonAn = !tonAn;
  tonKnopf.classList.toggle("an", tonAn);
  tonKnopf.textContent = tonAn ? T.tonAus : T.tonAn;
  if (tonAn) tonHolen(); else if (leser) leser.cancel();
};
/* Fernsteuern (nur mit Erlaubnis des Spielers: Link enthaelt dann s=…): Tasten ans Spiel schicken */
const s = new URLSearchParams(location.search).get("s") || "";
if (s) {
  const leiste = document.getElementById("steuer"), gedrueckt = new Set();
  leiste.style.display = "inline-block";
  leiste.textContent = en ? "🎮 You are controlling – click the picture first" : "🎮 Du steuerst mit – erst ins Bild klicken";
  let schlange = [], unterwegs = false;
  async function senden() {
    if (unterwegs || !schlange.length) return;
    unterwegs = true;
    const teil = schlange.splice(0, 20);
    try {
      const r = await fetch("taste?k=" + encodeURIComponent(k) + "&s=" + encodeURIComponent(s), {method: "POST", body: JSON.stringify(teil)});
      if (r.status == 403) { leiste.classList.add("aus"); leiste.textContent = en ? "Control ended" : "Fernsteuern beendet"; schlange = []; }
    } catch (e) {}
    unterwegs = false;
    if (schlange.length) senden();
  }
  function taste(e, d) {
    if (leiste.classList.contains("aus")) return;
    e.preventDefault();
    if (d && e.repeat) return;
    if (d) gedrueckt.add(e.code); else gedrueckt.delete(e.code);
    schlange.push({c: e.code, d: d ? 1 : 0}); senden();
    leiste.textContent = en ? "🎮 You are controlling" : "🎮 Du steuerst mit";
  }
  addEventListener("keydown", e => taste(e, true));
  addEventListener("keyup", e => taste(e, false));
  addEventListener("blur", () => { for (const c of gedrueckt) schlange.push({c, d: 0}); gedrueckt.clear(); senden(); });
  document.body.tabIndex = 0; document.body.addEventListener("click", () => document.body.focus());
}
const vollUm = () => (document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen());
document.getElementById("voll").onclick = vollUm;
document.getElementById("bild").ondblclick = vollUm;          // Doppelklick aufs Bild: Vollbild an/aus
</script></body></html>"""
