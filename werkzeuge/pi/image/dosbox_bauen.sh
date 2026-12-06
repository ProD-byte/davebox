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

# Selbst gebaute Bibliotheken (FluidSynth 2.5, munt, zlib-ng) neben DOSBox legen: das Programm
# sucht sie per RUNPATH zuerst in $ZIEL/lib. Sonst laedt es Debians aeltere libfluidsynth.so.3
# (gleicher Name, Version 2.4) und bricht beim Spielstart mit "undefined symbol" ab.
libs_einbauen() {
  mkdir -p "$ZIEL/lib"
  for l in libfluidsynth.so.3 libmt32emu.so.2 libz-ng.so.2; do
    [ -e "/usr/local/lib/$l" ] && cp -L "/usr/local/lib/$l" "$ZIEL/lib/$l"
  done
  return 0
}
# laeuft DOSBox wirklich? LD_BIND_NOW loest alle Symbole sofort auf (findet falsche Bibliotheken)
dosbox_ok() {
  [ -x "$ZIEL/dosbox" ] && LD_BIND_NOW=1 "$ZIEL/dosbox" --version 2>/dev/null | grep -q "version ${VERSION#v}"
}

if [ -x "$ZIEL/dosbox" ]; then
  libs_einbauen
  if dosbox_ok; then
    say "DOSBox Staging ${VERSION#v} ist schon da ($ZIEL)."
    exit 0
  fi
fi

export DEBIAN_FRONTEND=noninteractive
# Werkzeuge + Bibliotheken. Namen, die es in dieser Debian-Version nicht gibt,
# werden einzeln uebersprungen (dann greift spaeter vcpkg).
WERKZEUGE=(build-essential cmake ninja-build pkg-config git curl zip unzip tar
           autoconf autoconf-archive automake bison libtool python3-venv)
BIBLIOTHEKEN=(libasio-dev libsdl2-dev libsdl2-image-dev libsdl2-net-dev libpng-dev libgl-dev libegl-dev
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

# Debian Trixie hat kein libmt32emu und kein zlib-ng, und libiir-dev verweist auf eine
# fehlende statische Bibliothek. Die zwei fehlenden werden klein selbst gebaut
# (nach /usr/local), fuer iir gibt es eine bereinigte CMake-Konfiguration.
EXTRA=()
klein_bauen() {   # klein_bauen <name> <git-url> <tag> <unterordner> [cmake-optionen...]
  local name="$1" url="$2" tag="$3" sub="$4"; shift 4
  say "$name $tag bauen …"
  rm -rf "$BAU/$name"
  git clone --depth 1 --branch "$tag" "$url" "$BAU/$name" >/dev/null 2>&1 \
    && cmake -S "$BAU/$name/$sub" -B "$BAU/$name/bau" -G Ninja -DCMAKE_BUILD_TYPE=Release \
         -DCMAKE_INSTALL_PREFIX=/usr/local "$@" >"$BAU/$name.log" 2>&1 \
    && cmake --build "$BAU/$name/bau" -j "$JOBS" >>"$BAU/$name.log" 2>&1 \
    && cmake --install "$BAU/$name/bau" >>"$BAU/$name.log" 2>&1 \
    || { say "  $name liess sich nicht bauen (siehe $BAU/$name.log)"; return 1; }
}
if ! pkg-config --exists zlib-ng 2>/dev/null; then
  klein_bauen zlib-ng https://github.com/zlib-ng/zlib-ng.git 2.2.5 . \
    -DZLIB_COMPAT=OFF -DZLIB_ENABLE_TESTS=OFF -DWITH_GTEST=OFF -DBUILD_SHARED_LIBS=ON || true
fi
if ! ls /usr/local/lib/cmake/MT32Emu* /usr/lib/*/cmake/MT32Emu* >/dev/null 2>&1; then
  klein_bauen munt https://github.com/munt/munt.git libmt32emu_2_8_6 mt32emu \
    -Dlibmt32emu_SHARED=ON || true
fi
# DOSBox 0.83 braucht FluidSynth >= 2.5 (Portamento-Zeitmodus); Trixie hat 2.4
if ! pkg-config --atleast-version=2.5 fluidsynth 2>/dev/null \
   && [ ! -f /usr/local/lib/cmake/fluidsynth/FluidSynthConfig.cmake ]; then
  klein_bauen fluidsynth https://github.com/FluidSynth/fluidsynth.git v2.5.7 . \
    -Dosal=cpp11 -Denable-pulseaudio=off -Denable-jack=off -Denable-pipewire=off -Denable-sdl3=off \
    -Denable-sdl2=off -Denable-readline=off -Denable-dbus=off -Denable-ladspa=off \
    -Denable-libinstpatch=off -Denable-systemd=off || true
fi
[ -f /usr/local/lib/cmake/fluidsynth/FluidSynthConfig.cmake ] && EXTRA+=("-DFluidSynth_DIR=/usr/local/lib/cmake/fluidsynth")
ldconfig
IIR=/usr/lib/$(gcc -dumpmachine)/cmake/iir
if [ -f "$IIR/iirTargets.cmake" ] && grep -q libiir_static "$IIR"/iirTargets-*.cmake 2>/dev/null \
   && [ ! -e "/usr/lib/$(gcc -dumpmachine)/libiir_static.a" ]; then
  rm -rf "$BAU/iir-cmake"; cp -r "$IIR" "$BAU/iir-cmake"
  # Pfad fest auf das echte Verzeichnis, Pruefung der fehlenden .a-Datei entfernen
  sed -i "s|get_filename_component(_IMPORT_PREFIX \"\${CMAKE_CURRENT_LIST_FILE}\" PATH)|set(_IMPORT_PREFIX \"$IIR\")|" "$BAU/iir-cmake/iirTargets.cmake"
  sed -i '/_cmake_import_check_targets iir::iir_static/d; /_cmake_import_check_files_for_iir::iir_static/d' "$BAU"/iir-cmake/iirTargets-*.cmake
  EXTRA+=("-Diir_DIR=$BAU/iir-cmake")
fi
export PKG_CONFIG_PATH="/usr/local/lib/pkgconfig:/usr/local/lib/$(gcc -dumpmachine)/pkgconfig${PKG_CONFIG_PATH:+:$PKG_CONFIG_PATH}"

AUSGABE=""
say "Bauen mit den Systembibliotheken ($JOBS Kerne, dauert einige Minuten) …"
if cmake --preset=release-linux -DOPT_TESTS=OFF "${EXTRA[@]}" >"$BAU/cmake.log" 2>&1 \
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
libs_einbauen

dosbox_ok || { say "FEHLER: DOSBox startet nicht (Bibliotheken?):"; LD_BIND_NOW=1 "$ZIEL/dosbox" --version; exit 1; }
"$ZIEL/dosbox" --version | head -1
cd /; rm -rf "$BAU"
say "fertig."
