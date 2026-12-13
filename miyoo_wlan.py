"""WLAN auf dem Miyoo Mini Plus (Dave OS): Netze suchen und verbinden über wpa_cli.

Das Gerät hat kein NetworkManager; boot.sh startet wpa_supplicant mit
/appconfigs/wpa_supplicant.conf (dort speichert auch die Original-Firmware ihre Netze).
"""
import os
import subprocess
import time
from pathlib import Path

KONF = Path("/appconfigs/wpa_supplicant.conf")
STEUER = "/var/run/wpa_supplicant"
WPA_CLI = next((p for p in ("/customer/app/wpa_cli", "/mnt/SDCARD/miyoo/app/wpa_cli") if os.path.exists(p)), "wpa_cli")
SUPPLICANT = next((p for p in ("/mnt/SDCARD/miyoo/app/wpa_supplicant", "/customer/app/wpa_supplicant")
                   if os.path.exists(p)), "wpa_supplicant")
# Die Gerätewerkzeuge brauchen die Gerätebibliotheken, nicht die unseres Pythons
UMGEBUNG = dict(os.environ, LD_LIBRARY_PATH="/lib:/config/lib:/customer/lib:/mnt/SDCARD/miyoo/lib")


def _lauf(*befehl, timeout=10):
    try:
        r = subprocess.run(list(befehl), capture_output=True, text=True, timeout=timeout, env=UMGEBUNG)
        return r.stdout or ""
    except Exception:
        return ""


def _wpa(*args, timeout=10):
    return _lauf(WPA_CLI, "-p", STEUER, "-i", "wlan0", *args, timeout=timeout).strip()


def _laeuft():
    return "wpa_state=" in _wpa("status", timeout=4)


def _starten():
    """wpa_supplicant starten, falls boot.sh es mangels Konfiguration nicht getan hat."""
    if _laeuft():
        return
    if not KONF.exists():
        KONF.parent.mkdir(parents=True, exist_ok=True)
        KONF.write_text(f"ctrl_interface={STEUER}\nupdate_config=1\n")
    _lauf("/customer/app/axp_test", "wifion")
    time.sleep(2)
    _lauf("ifconfig", "wlan0", "up")
    _lauf(SUPPLICANT, "-B", "-D", "nl80211", "-iwlan0", f"-c{KONF}")
    for _ in range(20):
        if _laeuft():
            break
        time.sleep(0.25)


def status():
    werte = {}
    for z in _wpa("status", timeout=4).splitlines():
        if "=" in z:
            k, v = z.split("=", 1)
            werte[k] = v
    verbunden = werte.get("wpa_state") == "COMPLETED"
    return {"verbunden": verbunden, "ssid": werte.get("ssid") if verbunden else None,
            "ip": werte.get("ip_address"), "zustand": werte.get("wpa_state")}


def netze():
    """Sichtbare Netze, stärkstes zuerst (jede SSID nur einmal)."""
    _starten()
    _wpa("scan")
    time.sleep(3.5)
    beste = {}
    for z in _wpa("scan_results").splitlines()[1:]:
        teile = z.split("\t")
        if len(teile) < 5 or not teile[4] or teile[4].startswith("\\x00"):
            continue
        ssid, signal, flags = teile[4], int(teile[2] or -100), teile[3]
        if ssid not in beste or signal > beste[ssid]["signal"]:
            beste[ssid] = {"ssid": ssid, "signal": signal,
                           "gesichert": any(w in flags for w in ("WPA", "WEP", "SAE")),
                           "staerke": max(0, min(4, (signal + 95) // 10))}
    return sorted(beste.values(), key=lambda n: -n["signal"])


def verbinden(ssid, kennwort):
    ssid, kennwort = (ssid or "").strip(), kennwort or ""
    if not ssid:
        raise RuntimeError("Kein Netz gewählt.")
    if kennwort and not 8 <= len(kennwort) <= 63:
        raise RuntimeError("Ein WLAN-Kennwort hat 8 bis 63 Zeichen.")
    _starten()
    # ein altes Profil mit demselben Namen ersetzen
    for z in _wpa("list_networks").splitlines()[1:]:
        t = z.split("\t")
        if len(t) > 1 and t[1] == ssid:
            _wpa("remove_network", t[0])
    nid = _wpa("add_network").splitlines()[-1].strip()
    if not nid.isdigit():
        raise RuntimeError("Das WLAN des Geräts antwortet nicht.")
    _wpa("set_network", nid, "ssid", ssid.encode("utf-8").hex())     # hex: auch Umlaute und Anführungszeichen
    if kennwort:
        _wpa("set_network", nid, "psk", '"' + kennwort + '"')
    else:
        _wpa("set_network", nid, "key_mgmt", "NONE")
    _wpa("select_network", nid)
    ok = False
    for _ in range(40):                          # bis zu 20 s auf die Anmeldung warten
        time.sleep(0.5)
        if status()["zustand"] == "COMPLETED":
            ok = True
            break
    # die anderen gespeicherten Netze wieder erlauben (select_network hat sie abgeschaltet)
    for z in _wpa("list_networks").splitlines()[1:]:
        t = z.split("\t")
        if t and t[0].isdigit() and t[0] != nid:
            _wpa("enable_network", t[0])
    if not ok:
        _wpa("remove_network", nid)
        _wpa("reassociate")
        _wpa("save_config")
        raise RuntimeError("Die Verbindung klappte nicht – stimmt das Kennwort?")
    _wpa("save_config")
    _lauf("udhcpc", "-i", "wlan0", "-s", "/etc/init.d/udhcpc.script", "-n", "-q", "-t", "6", timeout=25)
    return status()
