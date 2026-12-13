#!/bin/bash
# Baut DOSBox 0.74-3 für den Miyoo Mini Plus (WSL-Ubuntu als root, Miyoo-Toolchain).
# Ergebnis: paket/DaveOS/dosbox/dosbox  (-> /mnt/SDCARD/DaveOS/dosbox)
# Aufruf: bash bauen.sh <ordner-mit-den-quellarchiven>
set -e
QUELLEN="$(realpath "${1:?Ordner mit den Quellarchiven angeben}")"
HIER="$(cd "$(dirname "$0")" && pwd)"
VER=0.74-3
TC=/opt/miyoomini-toolchain
export PATH="$TC/bin:$PATH"
HOST=arm-linux-gnueabihf
SYSROOT=$TC/arm-linux-gnueabihf/libc
BAU=/root/bau-dosbox
J=$(nproc)

mkdir -p $BAU && cd $BAU
rm -rf dosbox-$VER && tar xzf "$QUELLEN/dosbox-$VER.tar.gz"
python3 "$HIER/anpassen.py" dosbox-$VER
cd dosbox-$VER

export CC=$HOST-gcc CXX=$HOST-g++
export CFLAGS="-O3 -marm -mcpu=cortex-a7 -mfpu=neon-vfpv4 -mfloat-abi=hard -fomit-frame-pointer -fno-strict-aliasing -I$SYSROOT/usr/include"
export CXXFLAGS="$CFLAGS -fpermissive -Wno-narrowing"
export LDFLAGS="-L$SYSROOT/usr/lib"
export SDL_CONFIG=$SYSROOT/usr/bin/sdl-config
[ -x "$SDL_CONFIG" ] || SDL_CONFIG=""
./configure --host=$HOST --prefix=/mnt/SDCARD/DaveOS/dosbox \
    --with-sdl-prefix=$SYSROOT/usr --disable-opengl --disable-alsa-midi \
    --enable-core-inline --enable-dynrec --enable-unaligned-memory > $BAU/configure.log 2>&1 \
    || { tail -30 $BAU/configure.log; exit 1; }
# Das Configure von 0.74-3 kennt ARM nicht – der ARM-Übersetzer (dynrec) ist aber im Code:
sed -i 's|^#define C_TARGETCPU .*|#define C_TARGETCPU ARMV4LE|; s|^/\* #undef C_DYNREC \*/|#define C_DYNREC 1|; s|^/\* #undef C_UNALIGNED_MEMORY \*/|#define C_UNALIGNED_MEMORY 1|' config.h
# reiner ARM-Code statt Thumb (Cortex-A7 kann beides; ARM ist am einfachsten zu prüfen)
sed -i 's|^#include "risc_armv4le-thumb-niw.h"|//#include "risc_armv4le-thumb-niw.h"|; s|^//#include "risc_armv4le-o3.h"|#include "risc_armv4le-o3.h"|' src/cpu/core_dynrec/risc_armv4le.h
grep -E "C_TARGETCPU|C_DYNREC|C_DYNAMIC_X86|C_FPU|C_UNALIGNED" config.h || true
make -j$J > $BAU/make.log 2>&1 || { grep -E "error" $BAU/make.log | head -30; exit 1; }
cp src/dosbox "$BAU/dosbox.mit_symbolen"   # zum Auswerten von Profilen
$HOST-strip src/dosbox

Z=$BAU/paket/DaveOS/dosbox
rm -rf $BAU/paket && mkdir -p $Z
cp src/dosbox $Z/
cp COPYING $Z/LIZENZ-GPL2.txt
cp "$HIER/dosbox-miyoo.conf" "$HIER/dosbox_start.sh" $Z/ && chmod +x $Z/dosbox_start.sh
mkdir -p $Z/dos32a && cp "$HIER"/dos32a/* $Z/dos32a/
file $Z/dosbox
$HOST-readelf -d $Z/dosbox | grep NEEDED
rm -rf "$HIER/paket" && cp -a $BAU/paket "$HIER/paket"
