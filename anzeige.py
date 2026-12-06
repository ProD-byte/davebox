"""Dave Box – Bildschirm & Touch (Einstellungsseite „Bildschirm“).

Nutzt den Einrichtungs-Baustein werkzeuge/pi/anzeige/davebox_anzeige.py.

Auf dem Pi: Lesen geht direkt (als Benutzer), Schreiben (config.txt, udev-Regel)
ueber  sudo -n /usr/local/sbin/davebox-anzeige …  – das legt installieren.sh samt
sudoers-Eintrag an. Fehlt das, meldet die Seite „Einrichtung fehlt“.

Am Windows-PC (Attrappe): Demo auf einem nachgebauten Pi-Dateisystem in
<DATEN>/anzeige-demo – Erkennung und Schreiben laufen dort wirklich, nur eben
auf Spielzeug-Dateien. So laesst sich die Seite ohne Pi ausprobieren.
"""
import importlib.util
import json
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

HIER = Path(__file__).resolve().parent
BAUSTEIN = HIER / "werkzeuge" / "pi" / "anzeige"
SUDO_BEFEHL = "/usr/local/sbin/davebox-anzeige"


def _laden(name):
    spec = importlib.util.spec_from_file_location(name, BAUSTEIN / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Anzeige:
    def __init__(self, attrappe, daten):
        self.attrappe = attrappe
        self.linux = sys.platform.startswith("linux")
        self.sperre = threading.Lock()
        self._puffer, self._zeit = None, 0
        self.neustart_noetig = False
        try:
            self.mod = _laden("davebox_anzeige")
        except Exception:       # Baustein fehlt -> Seite zeigt „nicht verfuegbar“
            self.mod = None
        self.demo_wurzel = Path(daten) / "anzeige-demo"
        if self.mod and attrappe and not (self.demo_wurzel / "boot").exists():
            try:
                _laden("testsystem_bauen").bauen(self.demo_wurzel)
            except Exception:
                pass

    # ------------------------------------------------------------ intern
    def _system(self):
        return self.mod.System(self.demo_wurzel if self.attrappe else "/")

    def _verfuegbar(self):
        return bool(self.mod) and (self.attrappe or self.linux)

    def _schreiben(self, *argumente):
        """Fuehrt einen schreibenden Befehl aus (Pi: per sudo, Demo: direkt)."""
        if self.attrappe:
            sy = self._system()
            befehl, *rest = argumente
            if befehl == "einrichten":
                erg = self.mod.einrichten(sy, *rest)
            elif befehl == "drehen":
                erg = self.mod.drehen(sy, *rest)
            elif befehl == "rand":
                erg = self.mod.rand_setzen(sy, *rest)
            else:
                erg = self.mod.kalibrieren(sy, *rest)
        else:
            if not Path(SUDO_BEFEHL).exists():
                raise RuntimeError("Die Bildschirm-Einrichtung ist auf dieser Box nicht installiert "
                                   "(werkzeuge/pi/anzeige/installieren.sh).")
            cmd = ["sudo", "-n", SUDO_BEFEHL]
            befehl, *rest = argumente
            if befehl == "einrichten":
                cmd += ["einrichten"] + (["--modell", rest[0] or "auto"] if rest and rest[0] is not None else []) \
                       + (["--port", rest[1]] if len(rest) > 1 and rest[1] else [])
            elif befehl == "drehen":
                cmd += ["drehen", str(rest[0])]
            elif befehl == "rand":
                cmd += ["rand"] + [str(int(v)) for v in rest[0]]
            else:
                cmd += ["kalibrieren"] + ([" ".join(map(str, rest[0]))] if rest and rest[0] else ["--zuruecksetzen"])
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            try:
                erg = json.loads(r.stdout or "{}")
            except ValueError:
                erg = {"fehler": (r.stderr or r.stdout or "unbekannter Fehler").strip()[:300]}
            if r.returncode and not erg.get("fehler"):
                erg["fehler"] = (r.stderr or "").strip()[:300] or "Die Einrichtung ist fehlgeschlagen."
        if erg.get("fehler"):
            raise RuntimeError(erg["fehler"])
        self._puffer = None
        return erg

    def _sofort_drehen(self):
        """Laufende Sitzung gleich mitdrehen (der Server laeuft in der labwc-Sitzung)."""
        skript = Path("/etc/davebox/anzeige-sitzung.sh")
        if self.attrappe or not skript.exists():
            return
        try:
            subprocess.run(["sh", str(skript)], capture_output=True, timeout=15)
        except Exception:  # noqa: BLE001 - spaetestens beim naechsten Start wirkt es
            pass

    # ------------------------------------------------------------ oeffentlich
    def status(self, frisch=False):
        if not self._verfuegbar():
            return {"da": False}
        if self._puffer and not frisch and time.time() - self._zeit < 5:
            return self._puffer
        with self.sperre:
            try:
                st = self.mod.status(self._system())
            except Exception as e:
                return {"da": False, "fehler": str(e)}
            db = {e["id"]: e for e in self.mod.lade_db()}
            st.update({
                "da": True,
                "demo": self.attrappe,
                "installiert": self.attrappe or Path(SUDO_BEFEHL).exists(),
                "neustart_noetig": self.neustart_noetig,
                "modelle": [{"id": e["id"], "name": e["name"], "anschluss": e["anschluss"],
                             "zoll": e.get("zoll"), "nicht_empfohlen": e.get("nicht_empfohlen", False)}
                            for e in db.values()],
            })
            # Details zum erkannten Modell (Touch-Treiber, Hinweis) gleich mitliefern
            for a in st["anzeigen"]:
                m = a.get("modell") or {}
                e = db.get(m.get("id"))
                if e:
                    m.update({"touch": e.get("touch"), "hinweis": e.get("hinweis"), "quelle": e.get("quelle"),
                              "aufloesung": e.get("aufloesung")})
            self._puffer, self._zeit = st, time.time()
            return st

    def touch_da(self):
        """Gibt es einen Touchscreen? (fuer DOSBox: Maus dann 'seamless')"""
        try:
            st = self.status()
            return bool(st.get("da") and st.get("touch")) and not self.attrappe
        except Exception:
            return False

    def aktion(self, daten):
        if not self._verfuegbar():
            raise RuntimeError("Bildschirm-Einstellungen gibt es nur auf der Dave Box.")
        was = daten.get("aktion")
        if was == "modell":
            erg = self._schreiben("einrichten", daten.get("id") or "auto", daten.get("port"))
        elif was == "drehen":
            erg = self._schreiben("drehen", int(daten.get("grad", 0)))
            self._sofort_drehen()
        elif was == "rand":
            w = daten.get("rand")
            if not isinstance(w, list) or len(w) != 4:
                raise RuntimeError("Ungültige Bildlage.")
            erg = self._schreiben("rand", [int(v) for v in w])
        elif was == "kalibrieren":
            m = daten.get("matrix")
            if not isinstance(m, list) or len(m) != 6:
                raise RuntimeError("Ungültige Kalibrierung.")
            erg = self._schreiben("kalibrieren", [float(x) for x in m])
        elif was == "kalibrierung_weg":
            erg = self._schreiben("kalibrieren", None)
        elif was == "demo_zuruecksetzen" and self.attrappe:
            shutil.rmtree(self.demo_wurzel, ignore_errors=True)
            _laden("testsystem_bauen").bauen(self.demo_wurzel)
            self.neustart_noetig = False
            erg = {"ok": True}
        else:
            raise RuntimeError("Unbekannte Aktion.")
        if was not in ("demo_zuruecksetzen", "drehen"):
            # config.txt/cmdline.txt wirken erst nach dem Neustart (Drehung wirkt sofort)
            self.neustart_noetig = True
        st = self.status(frisch=True)
        st["ergebnis"] = erg
        return st
