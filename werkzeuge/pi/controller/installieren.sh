#!/bin/bash
# Dave Box – Gamepads (Xbox, PlayStation, 8BitDo ...) ins System bringen.
# Baustein fuer den Image-Bau, laeuft als root, beliebig oft (idempotent).
#
#   sudo ./installieren.sh [BENUTZER]        (Standard: dave)
#
# Was passiert:
#   - python3-evdev: die Dave Box liest Gamepads (Notausgang, Gamepad als Maus)
#   - Benutzer in die Gruppe "input", /dev/uinput fuer diese Gruppe beschreibbar
#     (virtuelle Maus "Dave Box Maus" und Tasten fuer den CD-Wechsel)
#   - Bluetooth: schnelles Wiederverbinden, Neu-Koppeln ohne Rueckfrage
#   - xpadneo: Treiber fuer Xbox-One-/Series-Controller ueber Bluetooth
#     (ohne ihn sind dort Tasten und Sticks oft falsch belegt)
#
# Ohne zusaetzliche Treiber laufen schon: Xbox ueber USB (xpad), PS4/PS5 ueber
# USB und Bluetooth (hid-playstation), 8BitDo, Switch Pro (hid-nintendo).
#
# xpadneo wird beim Image-Bau aus dem offiziellen Repository geladen
# (https://github.com/atar-axis/xpadneo, GPL-3.0) und per DKMS gebaut.
# Ohne Internet: Schritt wird uebersprungen, der Rest funktioniert trotzdem.
# Mit XPADNEO_QUELLE=/pfad/zu/xpadneo kann ein vorhandener Quellordner benutzt werden.
set -euo pipefail

BENUTZER="${1:-${DAVEBOX_BENUTZER:-dave}}"
say() { echo "[controller] $*"; }

[ "$(id -u)" -eq 0 ] || { echo "Bitte als root starten (sudo)." >&2; exit 1; }
id "$BENUTZER" >/dev/null 2>&1 || { echo "Benutzer '$BENUTZER' gibt es nicht." >&2; exit 1; }

# ---------------------------------------------------------------- Pakete
# Kopfdateien zum laufenden Kernel (Pi 5: linux-headers-rpi-2712, sonst -v8)
case "$(uname -r)" in
  *2712*) KOPF=linux-headers-rpi-2712 ;;
  *)      KOPF=linux-headers-rpi-v8 ;;
esac
FEHLT=()
for p in python3-evdev bluez dkms git "$KOPF"; do
  dpkg -s "$p" >/dev/null 2>&1 || FEHLT+=("$p")
done
if [ ${#FEHLT[@]} -gt 0 ]; then
  say "installiere ${FEHLT[*]}"
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -qq
  apt-get install -y -qq "${FEHLT[@]}" || say "WARNUNG: nicht alle Pakete installierbar"
fi

# ---------------------------------------------------------------- Rechte
usermod -aG input "$BENUTZER"
echo uinput > /etc/modules-load.d/davebox-uinput.conf
cat > /etc/udev/rules.d/60-davebox-uinput.rules <<'EOF'
# Dave Box: virtuelle Maus/Tasten (Gamepad als Maus, CD-Wechsel per Gamepad)
KERNEL=="uinput", SUBSYSTEM=="misc", GROUP="input", MODE="0660", OPTIONS+="static_node=uinput"
EOF
modprobe uinput 2>/dev/null || true
udevadm control --reload-rules 2>/dev/null || true
udevadm trigger --subsystem-match=misc 2>/dev/null || true
say "Rechte fuer $BENUTZER: Gruppe input, /dev/uinput"

# ---------------------------------------------------------------- Bluetooth
BT=/etc/bluetooth/main.conf
if [ -f "$BT" ]; then
  setze() {  # setze SCHLUESSEL WERT  (in [General], auskommentierte Zeile ersetzen oder anhaengen)
    if grep -qE "^#?\s*$1\s*=" "$BT"; then
      sed -i -E "s|^#?\s*$1\s*=.*|$1 = $2|" "$BT"
    else
      sed -i -E "0,/^\[General\]/s||[General]\n$1 = $2|" "$BT"
    fi
  }
  setze FastConnectable true          # Controller verbindet sich nach dem Einschalten sofort
  setze JustWorksRepairing always     # erneutes Koppeln ohne Rueckfrage
  setze Privacy device                # Xbox-Series-Controller (BLE) mögen das
  say "Bluetooth eingestellt"
fi

# ---------------------------------------------------------------- xpadneo
if dkms status 2>/dev/null | grep -i xpadneo | grep -q installed; then
  say "xpadneo ist schon installiert"
else
  # halb fertige Eintraege aus einem abgebrochenen Versuch entfernen
  dkms status 2>/dev/null | grep -i xpadneo | cut -d, -f1 | sort -u | while read -r e; do
    dkms remove "$e" --all >/dev/null 2>&1 || true
  done || true
  QUELLE="${XPADNEO_QUELLE:-}"
  if [ -z "$QUELLE" ]; then
    QUELLE="$(mktemp -d)/xpadneo"
    # install.sh braucht einen Versions-Tag (git describe) -> neueste Version mit Tag holen
    TAG="$(git ls-remote --tags --refs --sort=-v:refname https://github.com/atar-axis/xpadneo.git 'v*' 2>/dev/null            | grep -vE -- '-(pre|rc|beta)' | head -1 | sed 's|.*refs/tags/||' || true)"
    if ! git clone --depth 1 ${TAG:+--branch "$TAG"} https://github.com/atar-axis/xpadneo.git "$QUELLE" 2>/dev/null; then
      say "WARNUNG: xpadneo nicht ladbar (kein Internet?) - Xbox per Bluetooth evtl. falsch belegt"
      QUELLE=""
    fi
  fi
  if [ -n "$QUELLE" ] && [ -x "$QUELLE/install.sh" ]; then
    git config --global --add safe.directory "$QUELLE" 2>/dev/null || true
    ( cd "$QUELLE" && ./install.sh ) && say "xpadneo installiert" \
      || say "WARNUNG: xpadneo-Bau fehlgeschlagen (Kernel-Kopfdateien passend?)"
  fi
fi

say "fertig. Wirkt nach einem Neustart (Gruppe input, Bluetooth, Treiber)."
