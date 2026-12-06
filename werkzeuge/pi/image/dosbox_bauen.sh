#!/bin/bash
# Dave Box – DOSBox Staging fuer den Pi (Linux arm64) aus dem Quelltext bauen.
#
#   sudo ./dosbox_bauen.sh [ZIELORDNER]      (Standard: /opt/davebox/dosbox/linux)
#
# Es gibt kein offizielles arm64-Paket von DOSBox Staging. Die Dave Box braucht
# Version 0.83.x, weil "KI installiert" deren eingebauten Webserver benutzt.
# Gebaut wird mit den Systembibliotheken (schnell). Klappt das nicht, weil eine
# Bibliothek fehlt, wird mit vcpkg gebaut (laedt die Bibliotheken selbst, dauert
# auf dem Pi 5 deutlich laenger).
# Ergebnis: ZIELORDNER/dosbox + ZIELORDNER/resources (+ Lizenzen). Beliebig oft
# aufrufbar: ist die richtige Version schon da, passiert nichts.
#
# DOSBox Staging: https://github.com/dosbox-staging/dosbox-staging (GPL-2.0-or-later)
set -euo pipefail

VERSION="${DOSBOX_VERSION:-v0.83.1}"
ZIEL="${1:-/opt/davebox/dosbox/linux}"
BAU="${DOSBOX_BAUORDNER:-/var/tmp/davebox-dosbox-bau}"
say() { echo "[dosbox] $*"; }

[ "$(id -u)" -eq 0 ] || { echo "Bitte als root starten (sudo)." >&2; exit 1; }

if [ -x "$ZIEL/dosbox" ] && "$ZIEL/dosbox" --version 2>/dev/null | grep -q "version ${VERSION#v}"; then
  say "DOSBox Staging ${VERSION#v} ist schon da ($ZIEL)."
  exit 0
fi

export DEBIAN_FRONTEND=noninteractive
# Werkzeuge + Bibliotheken. Namen, die es in dieser Debian-Version nicht gibt,
# werden einzeln uebersprungen (dann greift spaeter vcpkg).
WERKZEUGE=(build-essential cmake ninja-build pkg-config git curl zip unzip tar
           autoconf autoconf-archive automake bison libtool python3-venv)
BIBLIOTHEKEN=(libsdl2-dev libsdl2-image-dev libsdl2-net-dev libpng-dev libgl-dev libegl-dev
              libasound2-dev libfluidsynth-dev libmt32emu-dev libiir-dev libiir1-dev
              libspeexdsp-dev libopusfile-dev libz-ng-dev zlib1g-dev libslirp-dev
              libpipewire-0.3-dev libxkbcommon-dev libwayland-dev)
say "Pakete zum Bauen installieren …"
apt-get install -y --no-install-recommends "${WERKZEUGE[@]}"
for p in "${BIBLIOTHEKEN[@]}"; do
  apt-get install -y --no-install-recommends "$p" >/dev/null 2>&1 || say "  (Paket $p gibt es hier nicht – uebersprungen)"
done

say "Quelltext $VERSION holen …"
rm -rf "$BAU"; mkdir -p "$BAU"
git clone --depth 1 --branch "$VERSION" https://github.com/dosbox-staging/dosbox-staging.git "$BAU/src"
cd "$BAU/src"

JOBS="$(nproc)"
# Pi 5 mit 1–2 GB: wenige Compiler gleichzeitig und vorübergehend Auslagerungsdatei, sonst geht der Speicher aus
SPEICHER_MB="$(awk '/MemTotal/ {print int($2/1024)}' /proc/meminfo)"
SWAP_MB="$(awk '/SwapTotal/ {print int($2/1024)}' /proc/meminfo)"
if [ "$SPEICHER_MB" -lt 1500 ]; then JOBS=1
elif [ "$SPEICHER_MB" -lt 3000 ] && [ "$JOBS" -gt 2 ]; then JOBS=2; fi
HILFSSWAP=""
if [ "$SPEICHER_MB" -lt 3000 ] && [ "$SWAP_MB" -lt 2000 ]; then
  HILFSSWAP=/var/tmp/davebox-bau.swap
  say "Nur ${SPEICHER_MB} MB RAM – lege vorübergehend 2 GB Auslagerung an."
  fallocate -l 2G "$HILFSSWAP" && chmod 600 "$HILFSSWAP" && mkswap "$HILFSSWAP" >/dev/null && swapon "$HILFSSWAP" || HILFSSWAP=""
fi
aufraeumen() { if [ -n "$HILFSSWAP" ]; then swapoff "$HILFSSWAP" 2>/dev/null; rm -f "$HILFSSWAP"; fi; }
trap aufraeumen EXIT

AUSGABE=""
say "Bauen mit den Systembibliotheken ($JOBS Kerne, dauert einige Minuten) …"
if cmake --preset=release-linux -DOPT_TESTS=OFF >"$BAU/cmake.log" 2>&1 \
   && cmake --build --preset=release-linux -j "$JOBS" >"$BAU/bau.log" 2>&1; then
  AUSGABE="build/release-linux"
else
  say "Systembibliotheken reichen nicht (siehe $BAU/cmake.log / bau.log) – baue mit vcpkg."
  say "Das dauert auf dem Pi 5 gut eine Stunde."
  if [ ! -d "$BAU/vcpkg" ]; then
    git clone https://github.com/microsoft/vcpkg.git "$BAU/vcpkg"
    "$BAU/vcpkg/bootstrap-vcpkg.sh" -disableMetrics
  fi
  export VCPKG_ROOT="$BAU/vcpkg" VCPKG_FORCE_SYSTEM_BINARIES=1
  cmake --preset=release-linux-vcpkg -DOPT_TESTS=OFF
  cmake --build --preset=release-linux-vcpkg -j "$JOBS"
  AUSGABE="build/release-linux-vcpkg"
fi

[ -x "$AUSGABE/dosbox" ] || { echo "[dosbox] Bauen fehlgeschlagen – kein Programm in $AUSGABE." >&2; exit 1; }

say "Einbauen nach $ZIEL …"
mkdir -p "$ZIEL"
rm -rf "$ZIEL/resources"
cp "$AUSGABE/dosbox" "$ZIEL/dosbox"
cp -r "$AUSGABE/resources" "$ZIEL/resources"
mkdir -p "$ZIEL/licenses"; cp -r licenses/. "$ZIEL/licenses/" 2>/dev/null || true
cp LICENSE "$ZIEL/LICENSE" 2>/dev/null || true
echo "DOSBox Staging $VERSION, gebaut am $(date +%F) aus https://github.com/dosbox-staging/dosbox-staging ($AUSGABE)" > "$ZIEL/HERKUNFT.txt"
strip "$ZIEL/dosbox" 2>/dev/null || true

"$ZIEL/dosbox" --version | head -1
cd /; rm -rf "$BAU"
say "fertig."
