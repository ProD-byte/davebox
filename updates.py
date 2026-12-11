"""Updates der Dave Box: Kanal (stabil/test), neuen Code per git holen, System nachruesten.

Kanaele (Zweige auf GitHub):
  stabil -> main   alle Boxen; hier landet nur, was vorher auf einer Test-Box lief
  test   -> test   Box des Entwicklers; Datei <DATEN>/update-kanal mit dem Inhalt "test"
                   (oder Einstellungen -> Updates -> Kanal)

Nachruesten: Aenderungen ausserhalb des Python/Web-Codes (Pakete, Dienste, Regeln) stehen als
nummerierte Schritte in werkzeuge/pi/nachruesten/schritte/. Der root-Dienst
davebox-nachruesten.service fuehrt die offenen Schritte aus; der Server stoesst ihn nur an
(sudo-Regel: genau dieser eine Befehl) und liest den Stand aus /var/lib/davebox-nachruesten.
"""
import json
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

KANAELE = {"stabil": "main", "test": "test"}
NR_DIENST = "davebox-nachruesten.service"
NR_STARTER = Path("/usr/local/sbin/davebox-nachruesten")
PRUEF_ABSTAND = 3600              # so oft im Hintergrund bei GitHub nachsehen (stuendlich; GitHub-Grenze 60/h)
WARTE_ABSTAND = 15 * 60           # so oft das Nachruesten erneut anstossen, solange es auf Internet wartet


class Updates:
    def __init__(self, hier, daten, attrappe):
        self.hier, self.daten, self.attrappe = Path(hier), Path(daten), attrappe
        self.lock = threading.Lock()
        self.nr_stand = Path(os.environ.get("DAVEBOX_NACHRUESTEN_STAND", "/var/lib/davebox-nachruesten"))
        self._gemerkt = {"neu": [], "fehler": None, "fuer": None, "zeit": 0}

    # ------------------------------------------------------------ git
    def git(self, *args, timeout=60):
        r = subprocess.run(["git", "-C", str(self.hier), *args], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout)
        if r.returncode != 0:
            t = (r.stderr or r.stdout).strip()
            raise RuntimeError(t.splitlines()[-1] if t else "git-Fehler")
        return r.stdout.strip()

    def _ist_vorfahr(self, a, b):
        return subprocess.run(["git", "-C", str(self.hier), "merge-base", "--is-ancestor", a, b],
                              capture_output=True, timeout=30).returncode == 0

    def ist_klon(self):
        return (self.hier / ".git").exists() and bool(shutil.which("git"))

    def version(self):
        h, datum, titel = self.git("log", "-1", "--format=%h|%cI|%s").split("|", 2)
        return {"commit": h, "datum": datum, "titel": titel, "nummer": versionsnummer(self.hier)}

    def _nummer_von(self, ref):
        """Versionsnummer (Datei VERSION) eines anderen Stands, z. B. des Kanals auf GitHub."""
        try:
            return _nummer_pruefen(self.git("show", f"{ref}:VERSION"))
        except Exception:
            return None

    def eigene_aenderungen(self):
        return bool(self.git("status", "--porcelain", "--untracked-files=no"))

    # ------------------------------------------------------------ Kanal
    def kanal(self):
        try:
            k = (self.daten / "update-kanal").read_text(encoding="utf-8").strip().lower()
        except OSError:
            k = ""
        return k if k in KANAELE else "stabil"

    def zweig(self):
        return KANAELE[self.kanal()]

    def kanal_setzen(self, kanal):
        if kanal not in KANAELE:
            raise RuntimeError("Unbekannter Kanal.")
        p = self.daten / "update-kanal"
        if kanal == "stabil":
            p.unlink(missing_ok=True)
        else:
            p.write_text(kanal + "\n", encoding="utf-8")
        self._gemerkt.update(neu=[], fehler=None, fuer=None)
        return self.kanal()

    # ------------------------------------------------------------ Pruefen / Einspielen
    def _holen(self, timeout=40):
        z = self.zweig()
        self.git("fetch", "--quiet", "origin", f"+refs/heads/{z}:refs/remotes/origin/{z}", timeout=timeout)
        return f"origin/{z}"

    def pruefen(self):
        """Bei GitHub nachsehen. Ergebnis wird gemerkt (fuer den Hinweis-Punkt)."""
        kopf = self.git("rev-parse", "HEAD")
        try:
            ref = self._holen()
            neu = [dict(zip(("commit", "datum", "titel"), z.split("|", 2)))
                   for z in self.git("log", f"HEAD..{ref}", "--format=%h|%cI|%s").splitlines() if z]
            # Box ist weiter als der Kanal (Test-Stand, noch nicht freigegeben): nichts zu tun
            weiter = not neu and not self._ist_vorfahr(kopf, ref)
            self._gemerkt.update(neu=neu, fehler=None, fuer=(self.kanal(), kopf), zeit=time.time(),
                                 weiter=weiter, nummer=self._nummer_von(ref) if neu else None)
        except Exception as e:
            self._gemerkt.update(fehler=_fehlertext(e), zeit=time.time())
        return self._gemerkt

    def gemerkt(self):
        """Letztes Pruef-Ergebnis, aber nur, wenn es noch zum installierten Stand passt."""
        g = self._gemerkt
        try:
            if g["fuer"] != (self.kanal(), self.git("rev-parse", "HEAD")):
                return {"neu": [], "fehler": g["fehler"], "weiter": False}
        except Exception:
            return {"neu": [], "fehler": None, "weiter": False}
        return g

    def einspielen(self):
        """Neuen Stand holen. Rueckgabe: neue Version oder None, wenn nichts kam."""
        if not self.lock.acquire(blocking=False):
            raise RuntimeError("Das Update läuft schon.")
        try:
            vorher = self.git("rev-parse", "HEAD")
            if self.eigene_aenderungen():
                raise RuntimeError("Auf der Box wurde am Code etwas geändert – Update abgebrochen, damit nichts verloren geht.")
            try:
                ref = self._holen(timeout=120)
            except Exception as e:
                raise RuntimeError(_fehlertext(e) + " Es wurde nichts verändert.")
            ziel = self.git("rev-parse", ref)
            if self._ist_vorfahr(vorher, ziel):
                self.git("merge", "--ff-only", "--quiet", ref, timeout=120)
            elif self._ist_vorfahr(ziel, vorher):
                pass                                   # Box ist schon weiter (Test-Stand) – bleibt so
            else:
                # Kanal gewechselt oder Test-Zweig neu geschrieben: auf den Stand des Kanals gehen.
                # --keep bricht ab, statt lokale Aenderungen zu ueberschreiben.
                self.git("reset", "--keep", ref, timeout=120)
            nachher = self.git("rev-parse", "HEAD")
        finally:
            self.lock.release()
        self._gemerkt.update(neu=[], fuer=None)
        if nachher == vorher:
            return None
        self.nr_anstossen()
        return self.version()

    # ------------------------------------------------------------ Nachruesten
    def nr_schritte(self):
        d = self.hier / "werkzeuge" / "pi" / "nachruesten" / "schritte"
        return sorted(p.stem for p in d.glob("*.sh") if re.fullmatch(r"\d{4}-[\w.-]+", p.stem)) if d.is_dir() else []

    def nr_status(self):
        """Stand des Nachruestens fuer die Anzeige."""
        if self.attrappe:
            return {"da": False}
        eingerichtet = NR_STARTER.exists()
        try:
            erledigt = {p.name for p in (self.nr_stand / "erledigt").iterdir() if not p.name.startswith(".")}
        except OSError:
            erledigt = set()
        offen = [s for s in self.nr_schritte() if s not in erledigt]
        try:
            st = json.loads((self.nr_stand / "status.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            st = {}
        boot = _boot_id()
        zustand = st.get("zustand") or ("offen" if offen else "ok")
        if zustand in ("laeuft", "hole") and st.get("boot") != boot:
            zustand = "unterbrochen"                   # Strom weg mittendrin -> wird nachgeholt
        if zustand == "ok" and offen:
            zustand = "offen"                          # neuer Code ist da, Dienst lief noch nicht
        try:
            neustart = (self.nr_stand / "neustart").read_text().strip() == boot
        except OSError:
            neustart = False
        return {"da": True, "eingerichtet": eingerichtet, "zustand": zustand, "offen": offen,
                "meldung": st.get("meldung", ""), "schritt": st.get("schritt", ""),
                "zeit": st.get("zeit"), "neustart": neustart}

    def nr_anstossen(self):
        """Den root-Dienst anstossen (kehrt sofort zurueck; er laeuft unabhaengig vom Server)."""
        if self.attrappe or not NR_STARTER.exists():
            return False
        r = subprocess.run(["sudo", "-n", "systemctl", "start", "--no-block", NR_DIENST],
                           capture_output=True, text=True, timeout=20)
        if r.returncode:
            print("Nachrüsten ließ sich nicht anstoßen:", (r.stderr or r.stdout).strip(), flush=True)
        return r.returncode == 0

    def nr_bei_bedarf(self, auch_nach_fehler=False):
        st = self.nr_status()
        if not st.get("da") or not st["eingerichtet"] or not st["offen"]:
            return False
        if st["zustand"] in ("laeuft", "hole"):
            return False
        if st["zustand"] == "fehler" and not auch_nach_fehler:
            return False
        return self.nr_anstossen()

    # ------------------------------------------------------------ Hinweis (Punkt am Knopf)
    def hinweis(self):
        """Was der Nutzer selbst tun sollte – ohne Netz, nur aus Gemerktem."""
        h = {"update": 0, "commit": None, "nachruesten": None}
        if not self.ist_klon():
            return h
        g = self.gemerkt()
        if g["neu"]:
            h["update"], h["commit"] = len(g["neu"]), g["neu"][0]["commit"]
        nr = self.nr_status()
        if nr.get("da"):
            if nr["zustand"] == "fehler":
                h["nachruesten"] = "fehler"
            elif nr["neustart"]:
                h["nachruesten"] = "neustart"
        return h

    # ------------------------------------------------------------ Automatisch
    def auto(self):
        """Updates automatisch einspielen? (Standard: ja – alle Boxen sollen gleich aktuell sein,
        sonst klappt z. B. die LAN-Party zwischen ihnen nicht.) Abschalten: Datei update-auto = "aus"."""
        try:
            return (self.daten / "update-auto").read_text(encoding="utf-8").strip().lower() != "aus"
        except OSError:
            return True

    def auto_setzen(self, an):
        p = self.daten / "update-auto"
        if an:
            p.unlink(missing_ok=True)
        else:
            p.write_text("aus\n", encoding="utf-8")
        return self.auto()

    # ------------------------------------------------------------ Hintergrund
    def hintergrund_starten(self, beschaeftigt, auto_versuch=None):
        """beschaeftigt(): True, solange ein Spiel laeuft (dann nicht stoeren).
        auto_versuch(): wird aufgerufen, solange ein Update bereitliegt – spielt es ein, wenn die Box frei ist."""
        if self.attrappe or not self.ist_klon():
            return

        def schleife():
            time.sleep(20)                             # Netz und Sitzung erst hochkommen lassen
            # Beim Start: Offenes (auch nach Fehler oder Stromausfall) einmal neu versuchen
            try:
                self.nr_bei_bedarf(auch_nach_fehler=True)
            except Exception as e:
                print("Nachrüsten:", e, flush=True)
            letzte_pruefung = letztes_nr = 0
            while True:
                try:
                    if time.time() - letzte_pruefung > PRUEF_ABSTAND and not beschaeftigt():
                        letzte_pruefung = time.time()
                        if self.pruefen().get("fehler"):
                            # z. B. WLAN nach dem Start noch nicht da: in 2 Minuten nochmal, nicht erst in 6 Stunden
                            letzte_pruefung = time.time() - PRUEF_ABSTAND + 120
                    if auto_versuch and self.auto() and self.gemerkt().get("neu"):
                        auto_versuch()
                    if time.time() - letztes_nr > WARTE_ABSTAND:
                        letztes_nr = time.time()
                        if self.nr_status().get("zustand") in ("wartet", "unterbrochen", "offen"):
                            self.nr_bei_bedarf()
                except Exception as e:
                    print("Update-Hintergrund:", e, flush=True)
                time.sleep(60)

        threading.Thread(target=schleife, daemon=True, name="updates").start()


# ---------------------------------------------------------------- Windows-App (kein Git)
# Die Windows-App ist kein Git-Klon: Sie holt den Code (Server *.py, web/, davebox_start.py) des
# Kanals als ZIP von GitHub (Repo ist oeffentlich) und tauscht ihn im Programmordner aus. Mitgelieferte
# Programme (DOSBox, ScummVM, 7-Zip, Python) bleiben – die kommen nur mit einem neuen Installer.
REPO = "ProD-byte/davebox"
APP_SPERRE = ("dev", "__pycache__", "*.pyc", "*.key", "*.pem", "id_*", ".env", "*.log", "spiele.json",
              "einstellungen.json")


def _github(url, zeit=30):
    import urllib.request
    anf = urllib.request.Request(url, headers={"User-Agent": "DaveBox-Update", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(anf, timeout=zeit) as r:
        return r.read()


class AppUpdates(Updates):
    def __init__(self, hier, daten):
        super().__init__(hier, daten, attrappe=False)
        self._ziel = None                              # sha des Kanals, wenn neuer als die App

    def git(self, *args, timeout=60):
        raise RuntimeError("Die Windows-App ist kein Git-Klon.")

    def _stand(self):
        """(datum, commit) aus VERSION.txt („2026.12.07+6c20771“, vom Installer bzw. letzten Update)."""
        try:
            d, c = (self.hier / "VERSION.txt").read_text(encoding="utf-8").strip().split("+", 1)
            return d, c
        except (OSError, ValueError):
            return None, None

    def ist_klon(self):
        _, c = self._stand()
        return bool(c and re.fullmatch(r"[0-9a-f]{7,40}", c))

    def version(self):
        d, c = self._stand()
        try:
            extra = json.loads((self.hier / "VERSION.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            extra = {}
        if extra.get("commit") != c:
            extra = {}
        return {"commit": c, "datum": extra.get("datum") or (d or "").replace(".", "-"),
                "titel": extra.get("titel") or "", "nummer": versionsnummer(self.hier)}

    def eigene_aenderungen(self):
        return False

    def nr_status(self):
        return {"da": False}

    def nr_anstossen(self):
        return False

    def pruefen(self):
        _, kopf = self._stand()
        try:
            v = json.loads(_github(f"https://api.github.com/repos/{REPO}/compare/{kopf}...{self.zweig()}"))
            liste = v.get("commits") or []
            neu = [{"commit": c["sha"][:7], "datum": c["commit"]["committer"]["date"],
                    "titel": c["commit"]["message"].splitlines()[0]} for c in reversed(liste)] \
                if v.get("status") in ("ahead", "diverged") else []
            self._ziel = liste[-1]["sha"] if neu else None
            nummer = None
            if neu:
                try:
                    nummer = _nummer_pruefen(_github(f"https://raw.githubusercontent.com/{REPO}/{self._ziel}/VERSION",
                                                     10).decode("utf-8", "replace"))
                except Exception:
                    pass
            self._gemerkt.update(neu=neu, fehler=None, fuer=(self.kanal(), kopf), zeit=time.time(),
                                 weiter=v.get("status") == "behind", nummer=nummer)
        except Exception as e:
            self._gemerkt.update(fehler=_fehlertext(e), zeit=time.time())
        return self._gemerkt

    def gemerkt(self):
        g = self._gemerkt
        if g["fuer"] != (self.kanal(), self._stand()[1]):
            return {"neu": [], "fehler": g["fehler"], "weiter": False}
        return g

    def einspielen(self):
        import io
        import zipfile
        import fnmatch
        if not self.lock.acquire(blocking=False):
            raise RuntimeError("Das Update läuft schon.")
        try:
            if not self._ziel:
                self.pruefen()
                if self._gemerkt.get("fehler"):
                    raise RuntimeError(self._gemerkt["fehler"] + " Es wurde nichts verändert.")
            if not self._ziel:
                return None
            probe = self.hier / ".schreibprobe"
            try:
                probe.write_text("x", encoding="utf-8")
                probe.unlink()
            except OSError:
                raise RuntimeError("Der Programmordner ist schreibgeschützt (vermutlich „für alle Benutzer“ installiert). "
                                   "Bitte die Dave Box einmal neu von daveslab.de installieren – Spiele und Spielstände bleiben.")
            ziel, neu = self._ziel, self._gemerkt.get("neu") or []
            try:
                roh = _github(f"https://codeload.github.com/{REPO}/zip/{ziel}", 180)
            except Exception as e:
                raise RuntimeError(_fehlertext(e) + " Es wurde nichts verändert.")
            gesperrt = lambda n: any(fnmatch.fnmatch(n, m) for m in APP_SPERRE)
            dateien = {}                               # Ziel (relativ zu app/) -> Bytes
            with zipfile.ZipFile(io.BytesIO(roh)) as z:
                for name in z.namelist():
                    teile = name.split("/")[1:]       # erster Teil: davebox-<sha>/
                    if not teile or not teile[-1] or any(gesperrt(x) for x in teile):
                        continue
                    if len(teile) == 1 and (teile[0].endswith(".py") or teile[0] in ("ki_wissen.md", "mya_dos.json", "neuigkeiten.json")):
                        dateien[teile[0]] = z.read(name)       # ki_wissen.md: Wissen der KI, mya_dos.json: Katalog MyAbandonware
                    elif teile[0] == "web":
                        dateien["/".join(teile)] = z.read(name)
                    elif teile == ["paket", "davebox_start.py"]:
                        dateien["davebox_start.py"] = z.read(name)
                    elif teile == ["VERSION"]:
                        dateien["VERSION"] = z.read(name)
            if "server.py" not in dateien or "web/index.html" not in dateien:
                raise RuntimeError("Das Update von GitHub ist unvollständig. Es wurde nichts verändert.")
            # erst alles daneben ablegen, dann tauschen (web/ als Ganzes, damit nichts Altes uebrig bleibt)
            neu_web = self.hier / "web.neu"
            alt_web = self.hier / "web.alt"
            shutil.rmtree(neu_web, ignore_errors=True)
            shutil.rmtree(alt_web, ignore_errors=True)
            for rel, b in dateien.items():
                if rel.startswith("web/"):
                    q = neu_web / rel[4:]
                    q.parent.mkdir(parents=True, exist_ok=True)
                    q.write_bytes(b)
            (self.hier / "web").rename(alt_web)
            try:
                neu_web.rename(self.hier / "web")
            except OSError:
                alt_web.rename(self.hier / "web")
                raise RuntimeError("Der Programmordner ließ sich nicht ändern. Es wurde nichts verändert.")
            for rel, b in dateien.items():
                if not rel.startswith("web/"):
                    tmp = self.hier / (rel + ".neu")
                    tmp.write_bytes(b)
                    os.replace(tmp, self.hier / rel)
            if "VERSION" not in dateien:
                (self.hier / "VERSION").unlink(missing_ok=True)
            shutil.rmtree(alt_web, ignore_errors=True)
            datum = neu[0]["datum"] if neu else time.strftime("%Y-%m-%dT%H:%M:%S")
            (self.hier / "VERSION.txt").write_text(f"{datum[:10].replace('-', '.')}+{ziel[:7]}\n", encoding="utf-8")
            (self.hier / "VERSION.json").write_text(json.dumps(
                {"commit": ziel[:7], "datum": datum, "titel": neu[0]["titel"] if neu else ""}, ensure_ascii=False),
                encoding="utf-8")
        finally:
            self.lock.release()
        self._ziel = None
        self._gemerkt.update(neu=[], fuer=None)
        return self.version()


# Versionsschema (Nutzer, 07.12.2026): erste Veroeffentlichung "1.0.00 Beta"; kleine Updates
# zaehlen hinten (1.0.01), groessere in der Mitte (1.1.00), sehr grosse vorne (2.0.00).
# Die Nummer steht in der Datei VERSION im Repo (eine Zeile). Fehlt sie: noch keine Version.
VERSION_MUSTER = re.compile(r"\d+\.\d+\.\d{2}( [A-Za-z]+)?")


def _nummer_pruefen(text):
    t = (text or "").strip().splitlines()[0].strip() if (text or "").strip() else ""
    return t if VERSION_MUSTER.fullmatch(t) else None


def versionsnummer(hier):
    try:
        return _nummer_pruefen((Path(hier) / "VERSION").read_text(encoding="utf-8"))
    except OSError:
        return None


def version_tag(nummer):
    """'1.0.00 Beta' -> 'v1.0.00-beta' (Release-Tag auf GitHub)."""
    return "v" + nummer.strip().replace(" ", "-").lower()


def _fehlertext(e):
    s = str(e).lower()
    if "resolve" in s or "connect" in s or "timed out" in s or "timeout" in s:
        return "GitHub ist gerade nicht erreichbar."
    if "couldn't find remote ref" in s:
        return "Den Kanal gibt es auf GitHub (noch) nicht."
    return str(e)


def _boot_id():
    try:
        return Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    except OSError:
        return ""
