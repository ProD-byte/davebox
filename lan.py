"""Dave Box – LAN-Party.

Alte DOS-Spiele spielen im Netzwerk ueber IPX. DOSBox Staging tunnelt IPX ueber
UDP: eine Dave Box ist Server ("ipxnet startserver"), die anderen verbinden sich
("ipxnet connect"). Damit man keine IP-Adressen tippen muss, ruft eine Dave Box,
die ein Spiel eroeffnet hat, alle 2 Sekunden per UDP-Rundruf ins Heimnetz:
"Hier laeuft Warcraft II, kommt mit!" Die anderen Dave Boxen hoeren zu und zeigen
die offenen Spiele an.

Am PC (Attrappe) laeuft alles nur ueber 127.0.0.1 – so kann man mit zwei
Dave-Box-Servern auf einem Rechner testen, ohne Firewall-Freigaben.
"""
import json
import re
import socket
import struct
import threading
import time
import uuid

IPX_PORT = 21213        # DOSBox-IPX-Server (nicht 213: auf dem Pi duerfte das nur root)
RUF_PORT = 21214        # Rundruf "hier laeuft ein Spiel"
GRUPPE = "239.255.42.99"  # nur am PC: Multicast ueber 127.0.0.1
ABLAUF = 7              # Sekunden ohne Rundruf -> Spiel gilt als geschlossen


def normal(name):
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())


class LanParty:
    def __init__(self, nur_lokal=False):
        self.nur_lokal = nur_lokal
        self.ich = uuid.uuid4().hex[:12]                 # um eigene Rundrufe zu erkennen
        self.box_name = "Dave Box " + (socket.gethostname().split(".")[0][:20] or "")
        self.offen = {}                                  # schluessel -> {daten, ip, zuletzt}
        self.eroeffnet = None                            # {"spiel","archiv","seit"} solange wir Server sind
        self.sperre = threading.Lock()
        self._gestartet = False
        self.weitere_ziele = lambda: []                  # z.B. Broadcast-Adressen der Freunde-Netze
        self.ist_freunde = lambda ip: False
        self.version = None                              # Stand der eigenen Box (Commit) – andere sehen, ob er passt
        self.desktop = False                             # Windows-App (fuer die Anzeige bei anderen)
        self.boxen = {}                                  # ich -> andere Dave Box, die auf "wer?" geantwortet hat
        self.bei_angebot = lambda angebot, ip, ich: None # Spiel wird uns angeboten (server.py)
        self.bei_antwort = lambda d: None                # Empfaenger hat abgelehnt
        self.live_angebot = lambda: None                 # {"spiel","port","k","pause"} solange man zuschauen darf
        self.live = {}                                   # ich -> Box, die gerade live spielt (Freunde schauen zu)
        self.bei_hilfe = lambda d, ip: None              # Fernsteuern zum Helfen: Frage / Antwort (server.py)
        self.bei_chat = lambda d, ip: None               # Chat-Nachricht von einem Freund (server.py)
        self._chat_ok = set()                            # bestaetigte Chat-Nachrichten (ids)
        self._chat_warte = set()                         # ids, auf deren Bestaetigung wir gerade warten
        self.praesenz = lambda: {}                       # Zusatz zur „ich bin da“-Meldung (z. B. Sprechfunk)

    # ------------------------------------------------------------ Hintergrund
    def starten(self):
        if self._gestartet:
            return
        self._gestartet = True
        threading.Thread(target=self._zuhoeren, daemon=True).start()
        threading.Thread(target=self._rufen, daemon=True).start()

    def _socket(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        return s

    def _zuhoeren(self):
        while True:
            try:
                s = self._socket()
                if self.nur_lokal:
                    s.bind(("127.0.0.1", RUF_PORT))
                    s.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP,
                                 struct.pack("4s4s", socket.inet_aton(GRUPPE), socket.inet_aton("127.0.0.1")))
                else:
                    s.bind(("", RUF_PORT))
                while True:
                    roh, (ip, _) = s.recvfrom(4096)
                    try:
                        d = json.loads(roh.decode("utf-8"))
                    except Exception:
                        continue
                    if d.get("dave") == 2 and d.get("ich") != self.ich:
                        self._nachricht(d, ip)       # Box-Suche, Spiel schicken (eigene Nachrichtenart)
                        continue
                    if d.get("dave") != 1 or d.get("ich") == self.ich:
                        continue
                    with self.sperre:
                        if d.get("zu"):
                            self.offen.pop(d.get("ich"), None)
                        else:
                            self.offen[d["ich"]] = {"daten": d, "ip": ip, "zuletzt": time.time()}
            except OSError:
                time.sleep(3)                          # Netz weg / Port belegt: spaeter nochmal

    def _senden(self, nachricht, an_ip=None):
        """Rundruf ins Netz (und in die Freunde-Netze) – oder gezielt an eine Box (an_ip)."""
        roh = json.dumps(nachricht).encode("utf-8")
        if self.nur_lokal:
            ziele = [GRUPPE]               # am PC hoeren alle Test-Server auf derselben Gruppe
        elif an_ip:
            ziele = [an_ip]
        else:
            ziele = ["255.255.255.255"]
            try:
                ziele += [z for z in self.weitere_ziele() if z not in ziele]
            except Exception:
                pass
        s = self._socket()
        if self.nur_lokal:
            s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton("127.0.0.1"))
            s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_LOOP, 1)
        try:
            for z in ziele:
                try:
                    s.sendto(roh, (z, RUF_PORT))
                except OSError:
                    pass
        finally:
            s.close()

    def _rufen(self):
        runde = 0
        while True:
            runde += 1
            if runde % 2 == 0:                           # alle 4 s „ich bin da“ (Freunde sehen, wer online ist)
                try:
                    extra = self.praesenz() or {}
                except Exception:
                    extra = {}
                self._senden({"dave": 2, "ich": self.ich, "box": self.box_name, "da": 1, "melden": 1,
                              "version": self.version, "desktop": self.desktop, **extra})
            e = self.eroeffnet
            if e:
                self._senden({"dave": 1, "ich": self.ich, "box": self.box_name, "spiel": e["spiel"],
                              "archiv": e.get("archiv"), "port": IPX_PORT, "seit": e["seit"],
                              "fassung": e.get("fassung"), "holen": e.get("holen"),
                              "version": self.version})
            try:
                live = self.live_angebot()
            except Exception:
                live = None
            if live:
                self._senden({"dave": 2, "ich": self.ich, "box": self.box_name, "live": live})
            time.sleep(2)

    # ------------------------------------------------------------ Andere Boxen finden, Spiele schicken
    # Eigene Nachrichtenart ("dave": 2), damit aeltere Boxen sie nicht fuer offene Spiele halten:
    #   {"frage": "wer"}              -> jede Box antwortet {"da": 1, "box": Name, "an": Fragender}
    #   {"angebot": {...}, "an": ich} -> „Box X moechte dir ein Spiel schicken“ (nur die gemeinte Box)
    #   {"antwort": "nein", "t": ..}  -> der Empfaenger hat abgelehnt
    def _nachricht(self, d, ip):
        if d.get("an") and d.get("an") != self.ich:
            return
        if d.get("frage") == "wer":
            try:
                extra = self.praesenz() or {}
            except Exception:
                extra = {}
            self._senden({"dave": 2, "ich": self.ich, "box": self.box_name, "da": 1, "an": d.get("ich"),
                          "version": self.version, "desktop": self.desktop, **extra}, ip)
        if d.get("da") or d.get("frage") == "wer":
            with self.sperre:
                self.boxen[d["ich"]] = {"ich": d["ich"], "box": str(d.get("box") or ip)[:60], "ip": ip,
                                        "desktop": bool(d.get("desktop")), "zuletzt": time.time(),
                                        "freunde": bool(self.ist_freunde(ip)),
                                        "funk": bool(d.get("funk")), "funk_port": d.get("funk_port"),
                                        "ki_teilt": bool(d.get("ki_teilt")), "ki_port": d.get("ki_port"),
                                        "ki_name": str(d.get("ki_name") or "")[:30]}
        if isinstance(d.get("live"), dict):
            l = d["live"]
            try:
                port = int(l.get("port"))
            except (TypeError, ValueError):
                port = 0
            if 0 < port < 65536 and re.fullmatch(r"[A-Za-z0-9_-]{4,40}", str(l.get("k") or "")):
                with self.sperre:
                    self.live[d["ich"]] = {"ich": d["ich"], "box": str(d.get("box") or ip)[:60], "ip": ip,
                                           "spiel": str(l.get("spiel") or "")[:80], "pause": bool(l.get("pause")),
                                           "port": port, "k": l["k"], "zuletzt": time.time(),
                                           "freunde": bool(self.ist_freunde(ip))}
        if d.get("hilfe") in ("frage", "ja", "nein", "ende") and d.get("an") == self.ich:
            try:
                self.bei_hilfe(d, ip)
            except Exception:
                pass
        if isinstance(d.get("chat"), dict) and d.get("an") == self.ich:
            c = d["chat"]
            if re.fullmatch(r"[A-Za-z0-9]{6,20}", str(c.get("id") or "")) and isinstance(c.get("text"), str):
                self._senden({"dave": 2, "ich": self.ich, "box": self.box_name, "an": d.get("ich"),
                              "chat_ok": c["id"]}, ip)           # Empfang bestaetigen
                try:
                    self.bei_chat(d, ip)
                except Exception:
                    pass
        if d.get("chat_ok") and d.get("an") == self.ich:
            with self.sperre:                    # nur erwartete Bestaetigungen merken (sonst waechst die Menge)
                if str(d["chat_ok"]) in self._chat_warte:
                    self._chat_ok.add(str(d["chat_ok"]))
        if isinstance(d.get("angebot"), dict) and d.get("an") == self.ich:
            try:
                self.bei_angebot(d["angebot"], ip, d["ich"])
            except Exception:
                pass
        if d.get("antwort") and d.get("an") == self.ich:
            try:
                self.bei_antwort(d)
            except Exception:
                pass

    def boxen_suchen(self, warten=1.5):
        """Andere Dave Boxen im Netz (und in den Freunde-Netzen) -> [{"ich","box","ip",...}]"""
        self.starten()
        frage = {"dave": 2, "ich": self.ich, "box": self.box_name, "frage": "wer",
                 "version": self.version, "desktop": self.desktop}
        self._senden(frage)
        time.sleep(warten / 2)
        self._senden(frage)                 # UDP kann verloren gehen
        time.sleep(warten / 2)
        with self.sperre:
            jetzt = time.time()
            return sorted((dict(b) for b in self.boxen.values() if jetzt - b["zuletzt"] < 30),
                          key=lambda b: b["box"].lower())

    def online(self, sekunden=15):
        """Andere Dave Boxen, die sich zuletzt gemeldet haben (Heimnetz und Freunde-Netze)."""
        jetzt = time.time()
        with self.sperre:
            return sorted((dict(b) for b in self.boxen.values() if jetzt - b["zuletzt"] < sekunden),
                          key=lambda b: b["box"].lower())

    def live_liste(self):
        """Boxen, die gerade live spielen und uns zuschauen lassen."""
        jetzt = time.time()
        with self.sperre:
            for k in [k for k, v in self.live.items() if jetzt - v["zuletzt"] > ABLAUF]:
                del self.live[k]
            return sorted((dict(v) for v in self.live.values()), key=lambda v: v["box"].lower())

    def hilfe_senden(self, an, ip, **felder):
        """Nachricht rund ums Fernsteuern an genau eine Box (dreimal, falls ein Paket verloren geht)."""
        for _ in range(3):
            self._senden({"dave": 2, "ich": self.ich, "box": self.box_name, "an": an, **felder}, ip)
            time.sleep(0.15)

    def chat_senden(self, an, ip, text, mid, extra=None):
        """Chat-Nachricht an genau eine Box; wiederholt, bis sie den Empfang bestaetigt -> True/False.
        extra: weitere Felder im chat-Teil (z. B. "ki": Angebot, die KI zu teilen)."""
        paket = {"dave": 2, "ich": self.ich, "box": self.box_name, "an": an,
                 "chat": {"id": mid, "text": text, "zeit": int(time.time()), **(extra or {})}}
        with self.sperre:
            self._chat_warte.add(mid)
        try:
            for _ in range(5):
                self._senden(paket, ip)
                ende = time.time() + 0.7
                while time.time() < ende:
                    with self.sperre:
                        if mid in self._chat_ok:
                            return True
                    time.sleep(0.05)
            return False
        finally:
            with self.sperre:
                self._chat_warte.discard(mid)
                self._chat_ok.discard(mid)

    def anbieten(self, an, ip, angebot):
        """Angebot an genau eine Box (dreimal, falls ein Paket verloren geht)."""
        for _ in range(3):
            self._senden({"dave": 2, "ich": self.ich, "box": self.box_name, "an": an, "angebot": angebot}, ip)
            time.sleep(0.2)

    def antworten(self, an, ip, t, antwort):
        self._senden({"dave": 2, "ich": self.ich, "box": self.box_name, "an": an, "antwort": antwort, "t": t}, ip)

    # ------------------------------------------------------------ Steuerung
    def eroeffnen(self, eintrag, fassung=None, holen=None):
        """holen: {"port","t"} – hier koennen andere Boxen das Spiel holen, wenn es ihnen fehlt."""
        self.eroeffnet = {"spiel": eintrag.get("name"), "archiv": eintrag.get("archiv"), "seit": time.time(),
                          "fassung": fassung, "holen": holen}

    def schliessen(self):
        if self.eroeffnet:
            self.eroeffnet = None
            self._senden({"dave": 1, "ich": self.ich, "zu": True})

    def liste(self, spiele, fassung_von=None):
        """Offene Spiele im Netz; 'spiel_id' ist das passende eigene Spiel (oder None).
        'gleich': True/False = gleiche/andere Fassung als beim Gastgeber, None = unbekannt."""
        jetzt = time.time()
        with self.sperre:
            for k in [k for k, v in self.offen.items() if jetzt - v["zuletzt"] > ABLAUF]:
                del self.offen[k]
            eintraege = list(self.offen.values())
        aus = []
        for v in eintraege:
            d = v["daten"]
            kandidaten = [s for s in spiele if d.get("archiv") and s.get("archiv") == d.get("archiv")] \
                + [s for s in spiele if normal(s.get("name")) == normal(d.get("spiel"))]
            passend = kandidaten[0] if kandidaten else None
            if len(kandidaten) > 1 and d.get("fassung") and fassung_von:
                # mehrere Fassungen da (z. B. die vom Gastgeber geholte): die passende nehmen
                for s in kandidaten:
                    try:
                        if fassung_von(s) == d["fassung"]:
                            passend = s
                            break
                    except Exception:
                        pass
            gleich = None
            if passend and d.get("fassung") and fassung_von:
                try:
                    eigene = fassung_von(passend)
                    gleich = None if not eigene else eigene == d["fassung"]
                except Exception:
                    gleich = None
            aus.append({"box": d.get("box"), "spiel": d.get("spiel"), "ip": v["ip"], "port": d.get("port", IPX_PORT),
                        "seit": d.get("seit"), "spiel_id": passend["id"] if passend else None, "gleich": gleich,
                        "freunde": bool(self.ist_freunde(v["ip"])),
                        "holen": d.get("holen") if isinstance(d.get("holen"), dict) else None,
                        "box_gleich": None if not (d.get("version") and self.version) else d["version"] == self.version})
        aus.sort(key=lambda x: x.get("seit") or 0)
        return {"offen": aus, "ich": self.box_name, "eroeffnet": self.eroeffnet}


def ip_gueltig(text):
    try:
        socket.inet_aton(text)
        return text.count(".") == 3
    except OSError:
        return False
