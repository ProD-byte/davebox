#!/bin/bash
# Baut DOSBox Pure (libretro-Kern) und das Startprogramm davepure für den Miyoo Mini Plus (WSL).
# Aufruf: bash bauen.sh <ordner mit dosbox-pure-1.0-preview8.tar.gz>
# Ergebnis: paket/DaveOS/pure/{davepure, dosbox_pure_libretro.so, LIZENZ-DOSBOX-PURE.txt}
set -e
HIER="$(cd "$(dirname "$0")" && pwd)"
QUELLE="${1:-/mnt/d/Projekte/Miyoo Mini Plus/werkzeuge/download/dosbox-pure}"
TC=/opt/miyoomini-toolchain/bin/arm-linux-gnueabihf
SYS=/opt/miyoomini-toolchain/arm-linux-gnueabihf/libc/usr
BAU=/root/bau-pure
Z="$HIER/paket/DaveOS/pure"
mkdir -p "$BAU" "$Z"
if [ ! -f "$BAU/dosbox-pure/dosbox_pure_libretro.so" ]; then
    rm -rf "$BAU/dosbox-pure"
    tar xzf "$QUELLE/dosbox-pure-1.0-preview8.tar.gz" -C "$BAU"
    # CORTEX_A7 + Neon + hardfloat: Pure wählt damit seinen ARMv7-Rekompilierer
    make -C "$BAU/dosbox-pure" -j$(nproc) CXX=$TC-g++ STRIP=$TC-strip CORTEX_A7=1 ARM_NEON=1 ARM_HARDFLOAT=1 > "$BAU/make.log" 2>&1 \
        || { grep error "$BAU/make.log" | head; exit 1; }
fi
cp "$BAU/dosbox-pure/dosbox_pure_libretro.so" "$Z/"
cp "$BAU/dosbox-pure/LICENSE" "$Z/LIZENZ-DOSBOX-PURE.txt"
$TC-gcc -O2 -marm -mcpu=cortex-a7 -mfpu=neon-vfpv4 -mfloat-abi=hard -Wall \
    -I$SYS/include -I"$BAU/dosbox-pure/libretro-common/include" \
    -o "$Z/davepure" "$HIER/davepure.c" -L$SYS/lib -lSDL -ldl -lpthread
$TC-strip "$Z/davepure"
ls -l "$Z"
