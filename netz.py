"""WLAN und Bluetooth fuer die Dave Box.

Auf dem Pi: NetworkManager (nmcli) und BlueZ (bluetoothctl).
Am PC (Attrappe): erfundene Netze und Geraete, damit die Oberflaeche getestet werden kann.

Kennwoerter werden nie von der Dave Box gespeichert oder protokolliert. Sie gehen nur an
NetworkManager, der sie wie jedes Betriebssystem fuer bekannte Netze verwahrt.
"""
import re
import subprocess
import threading
import time


def _lauf(befehl, timeout=15, eingabe=None):
    r = subprocess.run(befehl, capture_output=True, text=True, timeout=timeout, input=eingabe)
    return r.returncode, (r.stdout or ""), (r.stderr or "")


def _felder(zeile):
    """nmcli -t trennt mit ':' und schreibt ':' im Wert als '\\:'."""
    teile = re.split(r"(?<!\\):", zeile)
    return [t.replace("\\:", ":").replace("\\\\", "\\") for t in teile]


# ================================================================ WLAN

class Wlan:
    def __init__(self, attrappe):
        self.attrappe = attrappe
        self.sperre = threading.Lock()
        self._status = {"da": True, "an": False, "ssid": None, "signal": 0}
        self._status_zeit = 0
        # Attrappe
        self._a_an = True
        self._a_netze = [
            {"ssid": "Heimnetz", "signal": 84, "gesichert": True},
            {"ssid": "Nachbarn_5G", "signal": 52, "gesichert": True},
            {"ssid": "Telekom_FON", "signal": 31, "gesichert": False},
            {"ssid": "DIRECT-42-Drucker", "signal": 18, "gesichert": True},
        ]
        self._a_bekannt = {"Heimnetz"}
        self._a_verbunden = "Heimnetz"

    # ---------------------------------------------------------- Pi
    def _geraet(self):
        _, aus, _ = _lauf(["nmcli", "-t", "-f", "DEVICE,TYPE", "device"], 5)
        for z in aus.splitlines():
            f = _felder(z)
            if len(f) >= 2 and f[1] == "wifi":
                return f[0]
        return None

    def _profile(self):
        """SSID -> Namen der gespeicherten WLAN-Profile. Der Profilname ist oft nicht die SSID
        (z. B. "davebox-wlan" aus der Ersteinrichtung oder "Heimnetz 1")."""
        _, aus, _ = _lauf(["nmcli", "-t", "-f", "NAME,TYPE", "connection", "show"], 5)
        profile = {}
        for f in map(_felder, aus.splitlines()):
            if len(f) >= 2 and f[1] == "802-11-wireless":
                _, ssid, _ = _lauf(["nmcli", "-g", "802-11-wireless.ssid", "connection", "show", "id", f[0]], 5)
                profile.setdefault(ssid.strip() or f[0], []).append(f[0])
        return profile

    def _bekannte(self):
        return set(self._profile())

    def _aktiv(self):
        """Name des gerade aktiven WLAN-Profils (oder None)."""
        _, aus, _ = _lauf(["nmcli", "-t", "-f", "NAME,TYPE", "connection", "show", "--active"], 5)
        return next((f[0] for f in map(_felder, aus.splitlines()) if len(f) >= 2 and f[1] == "802-11-wireless"), None)

    # ---------------------------------------------------------- Status (fuer die Leiste, gepuffert)
    def status(self):
        if self.attrappe:
            sig = next((n["signal"] for n in self._a_netze if n["ssid"] == self._a_verbunden), 0)
            return {"da": True, "an": self._a_an, "ssid": self._a_verbunden if self._a_an else None, "signal": sig}
        if time.time() - self._status_zeit > 5 and self.sperre.acquire(blocking=False):
            threading.Thread(target=self._auffrischen, daemon=True).start()
        return self._status

    def _auffrischen(self):
            try:
                st = {"da": False, "an": False, "ssid": None, "signal": 0}
                if self._geraet():
                    st["da"] = True
                    _, aus, _ = _lauf(["nmcli", "radio", "wifi"], 5)
                    st["an"] = aus.strip() == "enabled"
                    if st["an"]:
                        _, aus, _ = _lauf(["nmcli", "-t", "-f", "IN-USE,SSID,SIGNAL", "device", "wifi", "list", "--rescan", "no"], 8)
                        for f in map(_felder, aus.splitlines()):
                            if len(f) >= 3 and f[0] == "*":
                                st["ssid"], st["signal"] = f[1], int(f[2] or 0)
                self._status = st
            except Exception:
                pass
            finally:
                self._status_zeit = time.time()
                self.sperre.release()

    def _neu(self):
        self._status_zeit = 0

    def _jetzt(self):
        """Status sofort neu lesen (nach Schalten/Verbinden)."""
        with self.sperre:
            pass
        if self.sperre.acquire(blocking=False):
            self._auffrischen()
        return self._status

    # ---------------------------------------------------------- Netze
    def netze(self, neu_suchen=False):
        if self.attrappe:
            if not self._a_an:
                return {"an": False, "netze": []}
            if neu_suchen:
                time.sleep(1.2)
            liste = [dict(n, bekannt=n["ssid"] in self._a_bekannt, verbunden=n["ssid"] == self._a_verbunden)
                     for n in self._a_netze]
            return {"an": True, "netze": sorted(liste, key=lambda n: (not n["verbunden"], -n["signal"]))}
        st = self._jetzt()
        if not st["da"]:
            return {"an": False, "da": False, "netze": []}
        _, aus, _ = _lauf(["nmcli", "radio", "wifi"], 5)
        if aus.strip() != "enabled":
            return {"an": False, "netze": []}
        _, aus, _ = _lauf(["nmcli", "-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY", "device", "wifi", "list",
                           "--rescan", "yes" if neu_suchen else "auto"], 25)
        bekannt = self._bekannte()
        netze = {}
        for f in map(_felder, aus.splitlines()):
            if len(f) < 4 or not f[1]:
                continue                        # verborgene Netze ohne Namen
            n = {"ssid": f[1], "signal": int(f[2] or 0), "gesichert": f[3] not in ("", "--"),
                 "bekannt": f[1] in bekannt, "verbunden": f[0] == "*"}
            alt = netze.get(n["ssid"])          # gleiches Netz auf 2,4 und 5 GHz nur einmal
            if not alt or n["verbunden"] or (n["signal"] > alt["signal"] and not alt["verbunden"]):
                netze[n["ssid"]] = n
        return {"an": True, "netze": sorted(netze.values(), key=lambda n: (not n["verbunden"], -n["signal"]))}

    def schalten(self, an):
        if self.attrappe:
            self._a_an = bool(an)
            if not an:
                pass
            return self.status()
        code, _, fehler = _lauf(["nmcli", "radio", "wifi", "on" if an else "off"], 10)
        if code:
            raise RuntimeError("WLAN ließ sich nicht schalten: " + fehler.strip())
        return self._jetzt()

    def verbinden(self, ssid, kennwort=None, verborgen=False):
        if not ssid:
            raise RuntimeError("Kein Netz gewählt.")
        if self.attrappe:
            time.sleep(1.5)
            netz = next((n for n in self._a_netze if n["ssid"] == ssid), None)
            if not netz and verborgen:
                netz = {"ssid": ssid, "signal": 60, "gesichert": bool(kennwort)}
                self._a_netze.append(netz)
            if not netz:
                raise RuntimeError("Das Netz ist nicht mehr zu sehen.")
            if netz["gesichert"] and ssid not in self._a_bekannt and len(kennwort or "") < 8:
                raise RuntimeError("Das Kennwort stimmt nicht.")
            self._a_bekannt.add(ssid)
            self._a_verbunden = ssid
            return self.status()
        profile = self._profile()
        vorher = self._aktiv()
        alte = profile.get(ssid, [])
        if alte and not kennwort:
            code, aus, fehler = _lauf(["nmcli", "connection", "up", "id", alte[0]], 45)
            if code:   # siehe unten: 5-GHz-Radarkanal -> auf 2,4 GHz festlegen und nochmal
                _, band, _ = _lauf(["nmcli", "-g", "802-11-wireless.band", "connection", "show", "id", alte[0]], 5)
                if not band.strip():
                    _lauf(["nmcli", "connection", "modify", "id", alte[0], "802-11-wireless.band", "bg"], 10)
                    code, aus, fehler = _lauf(["nmcli", "connection", "up", "id", alte[0]], 45)
            neu_name = None
        else:
            # Neues Profil unter eigenem Namen anlegen. Alte Profile (auch das laufende!) bleiben,
            # bis das neue wirklich verbunden ist - ein Tippfehler kappt so nie das Netz.
            neu_name = f"{ssid} (Dave Box)"
            if neu_name in alte:
                _lauf(["nmcli", "connection", "delete", "id", neu_name], 10)
                alte = [a for a in alte if a != neu_name]
            befehl = ["nmcli", "device", "wifi", "connect", ssid, "name", neu_name]
            if kennwort:
                befehl += ["password", kennwort]
            if verborgen:
                befehl += ["hidden", "yes"]
            code, aus, fehler = _lauf(befehl, 45)
            if code and "no network with ssid" not in (fehler or aus).lower():
                # Haeufig auf dem Pi: Router sendet dasselbe Netz auch auf 5-GHz-Radarkanaelen (DFS),
                # dort lehnt er den Pi-Chip ab - und nmcli meldet das als "secrets required".
                # Darum ein zweiter Versuch fest auf 2,4 GHz.
                _lauf(["nmcli", "connection", "delete", "id", neu_name], 10)
                anlegen = ["nmcli", "connection", "add", "type", "wifi", "con-name", neu_name, "ssid", ssid,
                           "802-11-wireless.band", "bg"]
                if kennwort:
                    anlegen += ["wifi-sec.key-mgmt", "wpa-psk", "wifi-sec.psk", kennwort]
                if verborgen:
                    anlegen += ["802-11-wireless.hidden", "yes"]
                c2, a2, f2 = _lauf(anlegen, 15)
                if not c2:
                    c2, a2, f2 = _lauf(["nmcli", "connection", "up", "id", neu_name], 45)
                if not c2:
                    code = 0
            if not code:
                for a in alte:                                   # erst jetzt die alten ersetzen
                    _lauf(["nmcli", "connection", "delete", "id", a], 10)
        self._neu()
        if code:
            if neu_name:                                         # misslungenes Profil weg, altes Netz zurueck
                _lauf(["nmcli", "connection", "delete", "id", neu_name], 10)
            if vorher:
                _lauf(["nmcli", "connection", "up", "id", vorher], 45)
            text = (fehler or aus).lower()
            if "not authorized" in text or "insufficient privileges" in text:
                raise RuntimeError("Die Dave Box darf das WLAN nicht ändern (Rechte fehlen – Einrichtung neu laufen lassen).")
            if "secrets were required" in text or "802-1x" in text or "password" in text:
                raise RuntimeError("Das Kennwort stimmt nicht.")
            if "no network with ssid" in text:
                raise RuntimeError("Das Netz ist nicht mehr zu sehen.")
            raise RuntimeError("Verbinden hat nicht geklappt.")
        return self.status()

    def trennen(self):
        if self.attrappe:
            self._a_verbunden = None
            return self.status()
        g = self._geraet()
        if g:
            _lauf(["nmcli", "device", "disconnect", g], 10)
        return self._jetzt()

    def vergessen(self, ssid):
        if self.attrappe:
            self._a_bekannt.discard(ssid)
            if self._a_verbunden == ssid:
                self._a_verbunden = None
            return self.status()
        for name in self._profile().get(ssid, [ssid]):
            _lauf(["nmcli", "connection", "delete", "id", name], 10)
        return self._jetzt()


# ================================================================ Bluetooth

ARTEN = {"input-gaming": "gamepad", "audio-headset": "kopfhoerer", "audio-headphones": "kopfhoerer",
         "audio-card": "lautsprecher", "input-keyboard": "tastatur", "input-mouse": "maus",
         "input-tablet": "maus", "phone": "telefon", "computer": "computer"}


class Bluetooth:
    def __init__(self, attrappe):
        self.attrappe = attrappe
        self.sperre = threading.Lock()
        self._status = {"da": False, "an": False, "verbunden": 0}
        self._status_zeit = 0
        self._a_an = True
        self._a_geraete = [
            {"mac": "E4:17:D8:00:00:01", "name": "8BitDo SN30 Pro", "art": "gamepad", "gekoppelt": False, "verbunden": False},
            {"mac": "74:45:CE:00:00:02", "name": "JBL Tune 510BT", "art": "kopfhoerer", "gekoppelt": False, "verbunden": False},
            {"mac": "34:88:5D:00:00:03", "name": "Logitech K380", "art": "tastatur", "gekoppelt": False, "verbunden": False},
            {"mac": "5C:F3:70:00:00:04", "name": "Unbekanntes Gerät", "art": "", "gekoppelt": False, "verbunden": False},
        ]

    def _bt(self, *befehl, timeout=15):
        return _lauf(["bluetoothctl", *befehl], timeout)

    def _info(self, mac):
        _, aus, _ = self._bt("info", mac, timeout=5)
        werte = dict(re.findall(r"^\s*(\w[\w ]*):\s*(.*)$", aus, re.M))
        return {"gekoppelt": werte.get("Paired") == "yes", "verbunden": werte.get("Connected") == "yes",
                "art": ARTEN.get(werte.get("Icon", ""), ""), "name": werte.get("Alias") or werte.get("Name") or mac}

    def status(self):
        if self.attrappe:
            return {"da": True, "an": self._a_an, "verbunden": sum(g["verbunden"] for g in self._a_geraete) if self._a_an else 0}
        if time.time() - self._status_zeit > 5 and self.sperre.acquire(blocking=False):
            threading.Thread(target=self._auffrischen, daemon=True).start()
        return self._status

    def _auffrischen(self):
            try:
                code, aus, _ = self._bt("show", timeout=5)
                st = {"da": code == 0 and "Controller" in aus, "an": "Powered: yes" in aus, "verbunden": 0}
                if st["an"]:
                    _, aus, _ = self._bt("devices", "Connected", timeout=5)
                    st["verbunden"] = len(re.findall(r"^Device ", aus, re.M))
                self._status = st
            except Exception:
                self._status = {"da": False, "an": False, "verbunden": 0}
            finally:
                self._status_zeit = time.time()
                self.sperre.release()

    def _neu(self):
        self._status_zeit = 0

    def _jetzt(self):
        with self.sperre:
            pass
        if self.sperre.acquire(blocking=False):
            self._auffrischen()
        return self._status

    def geraete(self, suchen=False):
        if self.attrappe:
            if not self._a_an:
                return {"an": False, "geraete": []}
            if suchen:
                time.sleep(3)
            return {"an": True, "geraete": sorted((dict(g) for g in self._a_geraete),
                                                  key=lambda g: (not g["verbunden"], not g["gekoppelt"], g["name"].lower()))}
        st = self._jetzt()
        if not st["da"] or not st["an"]:
            return {"an": False, "da": st["da"], "geraete": []}
        if suchen:
            self._bt("--timeout", "8", "scan", "on", timeout=15)
        _, aus, _ = self._bt("devices", timeout=5)
        liste = []
        for mac, name in re.findall(r"^Device ([0-9A-F:]{17}) (.*)$", aus, re.M):
            g = {"mac": mac, **self._info(mac)}
            if re.fullmatch(r"[0-9A-F-]{17}", g["name"]):     # Geraete ohne Namen sind fast immer uninteressant
                if not g["gekoppelt"]:
                    continue
            liste.append(g)
        liste.sort(key=lambda g: (not g["verbunden"], not g["gekoppelt"], g["name"].lower()))
        return {"an": True, "geraete": liste}

    def schalten(self, an):
        if self.attrappe:
            self._a_an = bool(an)
            return self.status()
        code, _, fehler = self._bt("power", "on" if an else "off", timeout=10)
        if code:
            raise RuntimeError("Bluetooth ließ sich nicht schalten: " + fehler.strip())
        return self._jetzt()

    def koppeln(self, mac, fortschritt=lambda text: None):
        """Koppeln, vertrauen und verbinden – fuer Gamepads/Kopfhoerer ohne PIN."""
        if not re.fullmatch(r"[0-9A-F:]{17}", mac or ""):
            raise RuntimeError("Ungültiges Gerät.")
        if self.attrappe:
            g = next((x for x in self._a_geraete if x["mac"] == mac), None)
            if not g:
                raise RuntimeError("Gerät nicht gefunden.")
            fortschritt("Kopple …"); time.sleep(1.5)
            if g["art"] == "":
                raise RuntimeError("Das Gerät hat das Koppeln abgelehnt. Ist es im Kopplungsmodus?")
            fortschritt("Verbinde …"); time.sleep(1)
            g["gekoppelt"] = g["verbunden"] = True
            return g
        info = self._info(mac)
        if not info["gekoppelt"]:
            fortschritt("Kopple …")
            # Eigene bluetoothctl-Sitzung: Agent ohne PIN-Abfrage, Suche laeuft waehrend des Koppelns weiter
            p = subprocess.Popen(["bluetoothctl"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True)
            try:
                ausgabe = []
                leser = threading.Thread(target=lambda: ausgabe.extend(iter(p.stdout.readline, "")), daemon=True)
                leser.start()
                for z in ("agent NoInputNoOutput", "default-agent", "scan on"):
                    p.stdin.write(z + "\n"); p.stdin.flush()
                time.sleep(4)
                p.stdin.write(f"pair {mac}\n"); p.stdin.flush()
                ende = time.time() + 25
                while time.time() < ende:
                    text = "".join(ausgabe)
                    if "Pairing successful" in text or "AlreadyExists" in text:
                        break
                    if "Failed to pair" in text:
                        raise RuntimeError("Das Gerät hat das Koppeln abgelehnt. Ist es im Kopplungsmodus?")
                    time.sleep(0.3)
                else:
                    raise RuntimeError("Das Gerät hat nicht geantwortet. Ist es im Kopplungsmodus?")
                p.stdin.write("scan off\nquit\n"); p.stdin.flush()
            finally:
                try:
                    p.wait(timeout=5)
                except Exception:
                    p.kill()
        self._bt("trust", mac, timeout=10)
        fortschritt("Verbinde …")
        code, aus, _ = self._bt("connect", mac, timeout=20)
        self._neu()
        if "Connection successful" not in aus:
            raise RuntimeError("Gekoppelt, aber die Verbindung klappt noch nicht. Gerät einmal aus- und einschalten.")
        return {"mac": mac, **self._info(mac)}

    def verbinden(self, mac):
        return self.koppeln(mac)

    def trennen(self, mac):
        if self.attrappe:
            for g in self._a_geraete:
                if g["mac"] == mac:
                    g["verbunden"] = False
            return self.status()
        self._bt("disconnect", mac, timeout=10)
        return self._jetzt()

    def entfernen(self, mac):
        if self.attrappe:
            for g in self._a_geraete:
                if g["mac"] == mac:
                    g["verbunden"] = g["gekoppelt"] = False
            return self.status()
        self._bt("remove", mac, timeout=10)
        return self._jetzt()
