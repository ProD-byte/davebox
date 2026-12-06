#!/usr/bin/env python3
"""Dave Box – Bildschirm- und Touch-Einrichtung fuer den Raspberry Pi 5.

Erkennt angeschlossene Anzeigen (DSI/HDMI ueber /sys/class/drm, EDID) und
Touch-Geraete (/proc/bus/input/devices, USB-IDs), ordnet sie der
Displaydatenbank (displays.json) zu und richtet ein:

  * Overlays in /boot/firmware/config.txt – nur in einem eigenen Block
    zwischen "# >>> davebox-anzeige" und "# <<< davebox-anzeige",
    mit Sicherungskopie und idempotent (gleicher Inhalt -> keine Aenderung).
  * Drehung: Sitzungsskript /etc/davebox/anzeige-sitzung.sh (wlr-randr bzw. xrandr),
    das der Kiosk beim Start aufruft.
  * Touch-Ausrichtung und Kalibrierung: udev-Regel mit
    LIBINPUT_CALIBRATION_MATRIX (/etc/udev/rules.d/99-davebox-touch.rules).

Aufruf (als root fuer alles, was schreibt):
  davebox_anzeige.py status                      Erkennung + Zustand als JSON
  davebox_anzeige.py einrichten [--modell ID] [--port dsi0|dsi1] [--trocken]
  davebox_anzeige.py drehen 0|90|180|270
  davebox_anzeige.py rand LINKS RECHTS OBEN UNTEN   Bildlage (HDMI-Rand in Pixeln, nach Neustart)
  davebox_anzeige.py kalibrieren "a b c d e f"   Korrektur (im Bildschirmraum gemessen)
  davebox_anzeige.py kalibrieren --zuruecksetzen
  davebox_anzeige.py modelle                     Datenbank kurz auflisten

--wurzel DIR  arbeitet auf einem nachgebauten Dateisystem (Tests, Vorschau am PC).
Nur Python-Standardbibliothek, laeuft mit dem python3 von Raspberry Pi OS Bookworm.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HIER = Path(__file__).resolve().parent
DB_DATEI = HIER / "displays.json"
BLOCK_AN = "# >>> davebox-anzeige (automatisch, nicht von Hand aendern)"
BLOCK_AUS = "# <<< davebox-anzeige"
UDEV_REGEL = "etc/udev/rules.d/99-davebox-touch.rules"
ZUSTAND = "etc/davebox/anzeige.json"
SITZUNG = "etc/davebox/anzeige-sitzung.sh"
CONFIG_TXT = "boot/firmware/config.txt"
CMDLINE_TXT = "boot/firmware/cmdline.txt"

# libinput-Matrix (3x3, letzte Zeile 0 0 1) fuer die Drehung im Uhrzeigersinn
DREH_MATRIX = {
    0: [1, 0, 0, 0, 1, 0],
    90: [0, -1, 1, 1, 0, 0],
    180: [-1, 0, 1, 0, -1, 1],
    270: [0, 1, 0, -1, 0, 1],
}
# Bildlage (HDMI): schwarzer Rand je Seite in Pixeln -> video=...,margin_left=... in cmdline.txt
RAND_SEITEN = ("links", "rechts", "oben", "unten")
RAND_KERNEL = {"links": "margin_left", "rechts": "margin_right", "oben": "margin_top", "unten": "margin_bottom"}
RAND_MAX = 400
# Der Rand wird so gespeichert, wie man das Bild sieht (gedreht). Der Kernel rechnet ungedreht:
# Seite im Bild -> Seite am Panel je Drehung (wlr-randr-Transform, gegen den Uhrzeigersinn).
RAND_PANEL = {
    0: {"links": "links", "rechts": "rechts", "oben": "oben", "unten": "unten"},
    90: {"oben": "links", "links": "unten", "unten": "rechts", "rechts": "oben"},
    180: {"links": "rechts", "rechts": "links", "oben": "unten", "unten": "oben"},
    270: {"oben": "rechts", "rechts": "unten", "unten": "links", "links": "oben"},
}

# Drehung -> Wayland-Transform (wlr-randr) und xrandr-Name
WLR = {0: "normal", 90: "90", 180: "180", 270: "270"}
XRANDR = {0: "normal", 90: "right", 180: "inverted", 270: "left"}


# ================================================================ Hilfen

class System:
    """Alle Dateizugriffe laufen ueber die Wurzel (echtes System: "/")."""

    def __init__(self, wurzel="/"):
        self.wurzel = Path(wurzel)

    def p(self, rel):
        return self.wurzel / rel.lstrip("/")

    def lesen(self, rel, binaer=False):
        try:
            d = self.p(rel)
            return d.read_bytes() if binaer else d.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return b"" if binaer else ""

    def schreiben(self, rel, text, sichern=False):
        """Schreibt nur bei Aenderung. Gibt True zurueck, wenn geschrieben wurde."""
        d = self.p(rel)
        alt = self.lesen(rel)
        if alt == text:
            return False
        d.parent.mkdir(parents=True, exist_ok=True)
        if sichern and d.exists():
            ziel = d.with_name(d.name + ".davebox-" + time.strftime("%Y%m%d-%H%M%S"))
            shutil.copy2(d, ziel)
        tmp = d.with_name(d.name + ".neu")
        tmp.write_text(text, encoding="utf-8", newline=chr(10))
        os.replace(tmp, d)
        return True

    @property
    def echt(self):
        return str(self.wurzel) == "/"


def lade_db():
    return json.loads(DB_DATEI.read_text(encoding="utf-8"))["displays"]


def mat_mal(a, b):
    """Produkt zweier affiner Matrizen in 6er-Form [a b c d e f]."""
    A = [a[0:3], a[3:6], [0, 0, 1]]
    B = [b[0:3], b[3:6], [0, 0, 1]]
    C = [[sum(A[i][k] * B[k][j] for k in range(3)) for j in range(3)] for i in range(2)]
    return C[0] + C[1]


def mat_inv(m):
    a, b, c, d, e, f = m
    det = a * e - b * d
    if abs(det) < 1e-9:
        raise ValueError("Matrix nicht umkehrbar")
    return [e / det, -b / det, (b * f - c * e) / det, -d / det, a / det, (c * d - a * f) / det]


def mat_text(m):
    return " ".join(("%.6f" % v).rstrip("0").rstrip(".") if abs(v) > 1e-9 else "0" for v in m)


# ================================================================ EDID

def edid_lesen(roh):
    if len(roh) < 128 or roh[:8] != b"\x00\xff\xff\xff\xff\xff\xff\x00":
        return None
    w = (roh[8] << 8) | roh[9]
    hersteller = "".join(chr(((w >> s) & 0x1F) + 64) for s in (10, 5, 0))
    info = {"hersteller": hersteller, "produkt": "%04x" % (roh[10] | (roh[11] << 8)),
            "name": None, "seriell": None, "breite_cm": roh[21], "hoehe_cm": roh[22], "bevorzugt": None}
    for i in range(4):
        o = 54 + 18 * i
        blk = roh[o:o + 18]
        if blk[0] or blk[1]:
            if i == 0:   # erster Detailed Timing = bevorzugter Modus
                h = blk[2] | ((blk[4] & 0xF0) << 4)
                v = blk[5] | ((blk[7] & 0xF0) << 4)
                info["bevorzugt"] = "%dx%d" % (h, v)
            continue
        text = blk[5:18].split(b"\n")[0].decode("latin-1").strip()
        if blk[3] == 0xFC:
            info["name"] = text
        elif blk[3] == 0xFF:
            info["seriell"] = text
    return info


# ================================================================ Erkennung

def anzeigen_finden(sy):
    erg = []
    drm = sy.p("sys/class/drm")
    if not drm.is_dir():
        return erg
    for d in sorted(drm.iterdir()):
        m = re.fullmatch(r"card\d+-(.+)", d.name)
        if not m:
            continue
        rel = "sys/class/drm/" + d.name
        status = sy.lesen(rel + "/status").strip()
        modi = [z.strip() for z in sy.lesen(rel + "/modes").splitlines() if z.strip()]
        con = m.group(1)
        art = "dsi" if con.startswith("DSI") else "hdmi" if con.startswith("HDMI") else \
              "spi" if con.startswith("SPI") else "composite" if con.startswith("Composite") else con.split("-")[0].lower()
        if art == "writeback" or con.startswith("Writeback"):
            continue
        erg.append({"anschluss": con, "art": art, "verbunden": status == "connected",
                    "modi": list(dict.fromkeys(modi)), "edid": edid_lesen(sy.lesen(rel + "/edid", True))})
    return erg


def _bits(text):
    """Bitmaske aus /proc/bus/input/devices (Hex-Woerter, hoechstes zuerst)."""
    try:
        return int("".join(w.rjust(16, "0") for w in text.split()), 16)
    except ValueError:
        return 0


def touch_finden(sy, db):
    usb_namen = {}
    for e in db:
        usb_namen.update((e.get("erkennung") or {}).get("usb_hersteller") or {})
    erg = []
    for blk in sy.lesen("proc/bus/input/devices").split("\n\n"):
        f = {}
        for z in blk.splitlines():
            if len(z) > 3 and z[1] == ":":
                f.setdefault(z[0], []).append(z[3:].strip())
        if "N" not in f:
            continue
        name = re.sub(r'^Name="(.*)"$', r"\1", f["N"][0])
        kopf = dict(re.findall(r"(\w+)=(\w+)", " ".join(f.get("I", []))))
        b = dict(z.split("=", 1) for z in f.get("B", []) if "=" in z)
        prop, absb = _bits(b.get("PROP", "0")), _bits(b.get("ABS", "0"))
        direkt = bool(prop & 0x2)                       # INPUT_PROP_DIRECT
        mt = bool(absb & (1 << 0x35)) and bool(absb & (1 << 0x36))
        einfach = bool(absb & 0x1) and bool(absb & 0x2) and bool(_bits(b.get("KEY", "0")) & (1 << 0x14a))  # BTN_TOUCH
        if not (mt or einfach):
            continue
        if not direkt and not re.search(r"(?i)touch|ft5x06|goodix|gt911|ads7846|xpt2046|egalax|ilitek", name):
            continue
        ev = re.search(r"\bevent\d+\b", " ".join(f.get("H", [])))
        bus = {"0003": "usb", "0018": "i2c", "001c": "i2c", "0019": "host", "001e": "spi"}.get(kopf.get("Bus", "").lower(), kopf.get("Bus"))
        vid, pid = kopf.get("Vendor", "0000").lower(), kopf.get("Product", "0000").lower()
        erg.append({"name": name, "event": ev.group(0) if ev else None, "bus": bus,
                    "usb_id": f"{vid}:{pid}" if bus == "usb" else None,
                    "hersteller": usb_namen.get(vid) if bus == "usb" else None,
                    "mehrfinger": mt})
    return erg


def usb_touch_ohne_treiber(sy, db, touch):
    """USB-Geraete eines bekannten Touch-Herstellers, die (noch) kein Eingabegeraet haben."""
    namen = {}
    for e in db:
        namen.update((e.get("erkennung") or {}).get("usb_hersteller") or {})
    bekannt = {t["usb_id"] for t in touch if t.get("usb_id")}
    erg = []
    basis = sy.p("sys/bus/usb/devices")
    if not basis.is_dir():
        return erg
    for d in sorted(basis.iterdir()):
        rel = "sys/bus/usb/devices/" + d.name
        vid = sy.lesen(rel + "/idVendor").strip().lower()
        pid = sy.lesen(rel + "/idProduct").strip().lower()
        if vid in namen and vid not in ("0b05", "03eb", "16c0") and f"{vid}:{pid}" not in bekannt:
            erg.append({"usb_id": f"{vid}:{pid}", "hersteller": namen[vid], "produkt": sy.lesen(rel + "/product").strip()})
    return erg


def _passt(e, a, touch):
    """Punkte, wie gut Datenbank-Eintrag e zur Anzeige a passt (0 = gar nicht)."""
    er = e.get("erkennung") or {}
    if e["anschluss"] != a["art"]:
        return 0
    p = 1
    if er.get("modi") and any(m in a["modi"] for m in er["modi"]):
        p += 3
    ed = a.get("edid") or {}
    if er.get("edid_name") and ed.get("name") and re.search(er["edid_name"], ed["name"]):
        p += 5
    if er.get("edid_hersteller") and ed.get("hersteller") == er["edid_hersteller"]:
        p += 4
    if er.get("touch_name") and any(re.search(er["touch_name"], t["name"], re.I) for t in touch if t["bus"] != "usb"):
        p += 2
    if er.get("usb") and any(t.get("usb_id") in er["usb"] for t in touch):
        p += 3
    if e["anschluss"] == "hdmi" and p < 4:
        return 0      # HDMI nur bei echtem Treffer, sonst "allgemeiner Monitor"
    return p


def erkennen(sy, db=None):
    db = db or lade_db()
    zustand = zustand_lesen(sy)
    anzeigen = anzeigen_finden(sy)
    touch = touch_finden(sy, db)
    for a in anzeigen:
        if not a["verbunden"]:
            continue
        wertung = sorted(((_passt(e, a, touch), e) for e in db), key=lambda x: -x[0])
        kand = [e for p, e in wertung if p > 0]
        if a["art"] == "dsi" and zustand.get("modell"):
            kand.sort(key=lambda e: e["id"] != zustand["modell"])
        a["kandidaten"] = [e["id"] for e in kand]
        a["modell"] = {"id": kand[0]["id"], "name": kand[0]["name"]} if kand else None
        if not kand and a["art"] == "hdmi":
            a["modell"] = {"id": None, "name": "HDMI-Monitor"}
    return {
        "anzeigen": anzeigen,
        "touch": touch,
        "usb_touch_ohne_treiber": usb_touch_ohne_treiber(sy, db, touch),
        "config": config_lesen(sy),
        "zustand": zustand,
    }


# ================================================================ config.txt

def config_lesen(sy):
    text = sy.lesen(CONFIG_TXT)
    block = re.search(re.escape(BLOCK_AN) + r"\n(.*?)" + re.escape(BLOCK_AUS), text, re.S)
    andere = [z.strip() for z in text.splitlines()
              if re.match(r"\s*(dtoverlay|display_auto_detect|dtparam=spi)", z) and (not block or z not in block.group(1))]
    return {"da": bool(text), "block": block.group(1).strip().splitlines() if block else [], "andere": andere}


def config_setzen(sy, zeilen, auto_erkennung_aus=False, trocken=False):
    text = sy.lesen(CONFIG_TXT)
    if not text:
        raise RuntimeError(f"{sy.p(CONFIG_TXT)} fehlt – ist das ein Raspberry Pi OS?")
    text = re.sub(r"\n*" + re.escape(BLOCK_AN) + r".*?" + re.escape(BLOCK_AUS) + r"\n?", "\n", text, flags=re.S)
    # display_auto_detect stoert ein fest gesetztes DSI-Overlay -> auskommentieren (und sonst wieder einschalten)
    if auto_erkennung_aus:
        text = re.sub(r"(?m)^display_auto_detect=1", "#davebox# display_auto_detect=1", text)
    else:
        text = re.sub(r"(?m)^#davebox# display_auto_detect=1", "display_auto_detect=1", text)
    text = text.rstrip("\n") + "\n"
    if zeilen:
        text += "\n" + BLOCK_AN + "\n[all]\n" + "\n".join(zeilen) + "\n" + BLOCK_AUS + "\n"
    if trocken:
        return text
    return sy.schreiben(CONFIG_TXT, text, sichern=True)


def cmdline_video(sy, wert, trocken=False):
    """Setzt/entfernt genau einen video=HDMI-...-Eintrag in cmdline.txt (eine Zeile!)."""
    alt = sy.lesen(CMDLINE_TXT)
    if not alt:
        return False
    teile = [t for t in alt.strip().split() if not t.startswith("video=HDMI-A-")]
    if wert:
        teile.append(wert)
    neu = " ".join(teile) + "\n"
    if trocken or neu == alt:
        return False
    return sy.schreiben(CMDLINE_TXT, neu, sichern=True)


# ================================================================ Zustand, udev, Sitzung

def zustand_lesen(sy):
    try:
        z = json.loads(sy.lesen(ZUSTAND) or "{}")
    except ValueError:
        z = {}
    z.setdefault("drehung", 0)
    z.setdefault("kalibrierung", DREH_MATRIX[0])
    z.setdefault("port", "dsi1")
    z.setdefault("modell", None)
    z.setdefault("rand", {})
    for k in RAND_SEITEN:
        z["rand"].setdefault(k, 0)
    return z


def endmatrix(z):
    return mat_mal(DREH_MATRIX[z["drehung"]], z["kalibrierung"])


def nachziehen(sy, z, erk=None):
    """Schreibt Zustand, udev-Regel und Sitzungsskript passend zum Zustand."""
    erk = erk or erkennen(sy)
    geaendert = sy.schreiben(ZUSTAND, json.dumps(z, indent=2, ensure_ascii=False) + "\n")
    m = mat_text(endmatrix(z))
    regel = ("# Dave Box: Touch-Ausrichtung (Drehung %d°, Kalibrierung) – erzeugt von davebox_anzeige.py\n"
             'ACTION=="add|change", KERNEL=="event[0-9]*", ENV{ID_INPUT_TOUCHSCREEN}=="1", '
             'ENV{LIBINPUT_CALIBRATION_MATRIX}="%s"\n') % (z["drehung"], m)
    if z["drehung"] == 0 and z["kalibrierung"] == DREH_MATRIX[0]:
        regel = "# Dave Box: keine Touch-Anpassung noetig (Drehung 0°, keine Kalibrierung)\n"
    geaendert |= sy.schreiben(UDEV_REGEL, regel)
    ausgang = z.get("ausgang") or next((a["anschluss"] for a in erk["anzeigen"] if a["verbunden"] and a["art"] == "dsi"), None) \
        or next((a["anschluss"] for a in erk["anzeigen"] if a["verbunden"]), "")
    skript = f"""#!/bin/sh
# Dave Box: Bildschirm-Drehung fuer die Kiosk-Sitzung – erzeugt von davebox_anzeige.py.
# Der Kiosk-Start ruft das auf, bevor Chromium startet, der Server nach jeder Aenderung
# (dann sofort wirksam). Bei 0 Grad wird ausdruecklich zurueckgestellt. Nicht von Hand aendern.
AUSGANG="{ausgang}"
DREHUNG={z["drehung"]}
if [ -n "$WAYLAND_DISPLAY" ] && command -v wlr-randr >/dev/null 2>&1; then
  [ -n "$AUSGANG" ] || AUSGANG=$(wlr-randr | awk 'NR==1{{print $1}}')
  wlr-randr --output "$AUSGANG" --transform {WLR[z["drehung"]]}
elif [ -n "$DISPLAY" ] && command -v xrandr >/dev/null 2>&1; then
  X=$(xrandr | awk '/ connected/{{print $1; exit}}')
  xrandr --output "$X" --rotate {XRANDR[z["drehung"]]}
fi
"""
    geaendert |= sy.schreiben(SITZUNG, skript)
    if geaendert and sy.echt:
        os.chmod(sy.p(SITZUNG), 0o755)
        subprocess.run(["udevadm", "control", "--reload"], check=False)
        subprocess.run(["udevadm", "trigger", "--subsystem-match=input", "--action=change"], check=False)
    return geaendert


# ================================================================ Befehle

def einrichten(sy, modell=None, port=None, trocken=False):
    db = {e["id"]: e for e in lade_db()}
    z = zustand_lesen(sy)
    if modell is not None:
        if modell not in ("", "auto") and modell not in db:
            raise RuntimeError(f"Unbekanntes Modell: {modell}")
        z["modell"] = modell if modell not in ("", "auto") else None
    if port:
        if port not in ("dsi0", "dsi1"):
            raise RuntimeError("Port muss dsi0 oder dsi1 sein.")
        z["port"] = port
    erk = erkennen(sy)
    e = db.get(z["modell"]) if z["modell"] else None
    if not e:   # automatisch: erstes verbundenes DSI-Display mit Treffer
        a = next((a for a in erk["anzeigen"] if a["verbunden"] and a["art"] == "dsi" and a.get("modell")), None)
        e = db.get(a["modell"]["id"]) if a else None
    zeilen, cmd = [], None
    if e and e["anschluss"] in ("dsi", "spi"):
        suff = ",dsi0" if z["port"] == "dsi0" else ""
        zeilen = [l.replace("{dsi}", suff) for l in e.get("overlay", [])]
    if e and e["anschluss"] == "hdmi" and e.get("cmdline_falls_ohne_edid"):
        hd = next((a for a in erk["anzeigen"] if a["art"] == "hdmi" and a["verbunden"]), None)
        if hd and not hd["edid"]:
            cmd = e["cmdline_falls_ohne_edid"]
    aus = bool(zeilen) and any(l.startswith("dtoverlay=vc4-kms-dsi") for l in zeilen)
    if trocken:
        return {"config_txt": config_setzen(sy, zeilen, aus, trocken=True), "modell": e and e["id"], "cmdline": cmd}
    neu_boot = config_setzen(sy, zeilen, aus)
    neu_boot |= cmdline_video(sy, video_mit_rand(z, erk, cmd))
    nachziehen(sy, z, erk)
    return {"ok": True, "modell": e and e["id"], "overlays": zeilen, "neustart_noetig": neu_boot}


def video_mit_rand(z, erk, cmd):
    """Haengt die Raender an den video=-Eintrag des HDMI-Ausgangs (oder legt ihn an)."""
    abb = RAND_PANEL.get(z.get("drehung", 0), RAND_PANEL[0])
    rand = {abb[k]: int(z["rand"].get(k, 0)) for k in RAND_SEITEN}
    rand = {k: rand[k] for k in RAND_SEITEN}
    if not any(rand.values()):
        return cmd
    zusatz = ",".join(f"{RAND_KERNEL[k]}={v}" for k, v in rand.items() if v)
    if cmd:
        return cmd + "," + zusatz
    hd = next((a for a in erk["anzeigen"] if a["art"] == "hdmi" and a["verbunden"]), None)
    if not hd:
        return None
    modus = (hd.get("modi") or [None])[0] or (hd.get("edid") or {}).get("bevorzugt")
    if not modus:
        return None
    return f"video={hd['anschluss']}:{modus}," + zusatz


def rand_setzen(sy, werte):
    """werte: links rechts oben unten (Pixel). Wirkt nach einem Neustart."""
    w = [int(x) for x in werte]
    if len(w) != 4 or any(v < 0 or v > RAND_MAX for v in w):
        raise RuntimeError(f"Der Rand muss je Seite zwischen 0 und {RAND_MAX} Pixeln liegen.")
    z = zustand_lesen(sy)
    z["rand"] = dict(zip(RAND_SEITEN, w))
    nachziehen(sy, z)
    erg = einrichten(sy)
    erg["rand"] = z["rand"]
    return erg


def drehen(sy, grad):
    grad = int(grad)
    if grad not in DREH_MATRIX:
        raise RuntimeError("Drehung muss 0, 90, 180 oder 270 sein.")
    z = zustand_lesen(sy)
    # Kalibrierung liegt im Rohraum des Touch-Panels und bleibt beim Drehen gueltig
    z["drehung"] = grad
    nachziehen(sy, z)
    neu = False
    if any(z["rand"].values()):   # Rand haengt an der Drehung -> Startzeile anpassen
        neu = einrichten(sy).get("neustart_noetig", False)
    return {"ok": True, "drehung": grad, "matrix": mat_text(endmatrix(z)), "neustart_noetig": neu}


def kalibrieren(sy, korrektur=None):
    z = zustand_lesen(sy)
    if korrektur is None:
        z["kalibrierung"] = DREH_MATRIX[0]
    else:
        c = [float(x) for x in korrektur]
        if len(c) != 6:
            raise RuntimeError("Die Kalibrierung braucht 6 Zahlen.")
        R = DREH_MATRIX[z["drehung"]]
        # gemessen wurde im Bildschirmraum: F' = C*R*K = R*K'  ->  K' = R^-1 * C * R * K
        k = mat_mal(mat_mal(mat_mal(mat_inv(R), c), R), z["kalibrierung"])
        if any(abs(v) > 4 for v in k):
            raise RuntimeError("Die Messpunkte passen nicht zusammen – bitte nochmal genau tippen.")
        z["kalibrierung"] = [round(v, 6) for v in k]
    nachziehen(sy, z)
    return {"ok": True, "matrix": mat_text(endmatrix(z))}


def status(sy):
    erk = erkennen(sy)
    erk["matrix"] = mat_text(endmatrix(erk["zustand"]))
    erk["neustart_noetig"] = False
    erk["rand_aktiv"] = rand_aktiv(sy)
    return erk


def rand_aktiv(sy):
    """Rand, mit dem der Pi gerade gestartet ist (aus /proc/cmdline, nicht aus der gespeicherten Datei)."""
    panel = {k: 0 for k in RAND_SEITEN}
    for t in (sy.lesen("proc/cmdline") or "").split():
        if t.startswith("video=HDMI-A-"):
            for teil in t.split(",")[1:]:
                name, _, wert = teil.partition("=")
                for k, kern in RAND_KERNEL.items():
                    if name == kern and wert.isdigit():
                        panel[k] = int(wert)
    abb = RAND_PANEL.get(zustand_lesen(sy).get("drehung", 0), RAND_PANEL[0])
    return {k: panel[abb[k]] for k in RAND_SEITEN}   # so, wie man das Bild sieht


def main(argv=None):
    ap = argparse.ArgumentParser(description="Dave Box: Bildschirm & Touch einrichten")
    ap.add_argument("--wurzel", default="/", help="Dateisystem-Wurzel (Tests)")
    sub = ap.add_subparsers(dest="befehl", required=True)
    sub.add_parser("status")
    sub.add_parser("modelle")
    e = sub.add_parser("einrichten")
    e.add_argument("--modell")
    e.add_argument("--port", choices=["dsi0", "dsi1"])
    e.add_argument("--trocken", action="store_true", help="nur zeigen, nichts schreiben")
    d = sub.add_parser("drehen")
    d.add_argument("grad", type=int, choices=[0, 90, 180, 270])
    r = sub.add_parser("rand", help="Bildlage: Rand links rechts oben unten in Pixeln")
    r.add_argument("werte", nargs=4, type=int)
    k = sub.add_parser("kalibrieren")
    k.add_argument("matrix", nargs="?")
    k.add_argument("--zuruecksetzen", action="store_true")
    a = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sy = System(a.wurzel)
    try:
        if a.befehl == "status":
            erg = status(sy)
        elif a.befehl == "modelle":
            for x in lade_db():
                print(f"{x['id']:28} {x['anschluss']:5} {x['name']}")
            return 0
        elif a.befehl == "einrichten":
            erg = einrichten(sy, a.modell, a.port, a.trocken)
            if a.trocken:
                print(erg["config_txt"])
                return 0
        elif a.befehl == "drehen":
            erg = drehen(sy, a.grad)
        elif a.befehl == "rand":
            erg = rand_setzen(sy, a.werte)
        else:
            if not a.zuruecksetzen and not a.matrix:
                ap.error("Matrix oder --zuruecksetzen angeben")
            erg = kalibrieren(sy, None if a.zuruecksetzen else a.matrix.replace(",", " ").split())
    except (RuntimeError, ValueError, PermissionError) as fehler:
        print(json.dumps({"fehler": str(fehler)}, ensure_ascii=False))
        return 1
    print(json.dumps(erg, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
