#!/bin/bash
# Baut DOSBox 0.74-3 für den Miyoo Mini Plus (WSL-Ubuntu als root, Miyoo-Toolchain).
# Mit SDL_net 1.2.8 (IPX für die LAN-Party).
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
# SDL_net (für IPX = LAN-Party), fest eingebaut: keine Zusatzdatei auf der Karte
NET=$BAU/sdlnet
if [ ! -f $NET/lib/libSDL_net.a ]; then
    rm -rf SDL_net-1.2.8 && tar xzf "$QUELLEN/SDL_net-1.2.8.tar.gz" && cd SDL_net-1.2.8
    CC=$HOST-gcc CFLAGS="-O2 -marm -mcpu=cortex-a7 -mfpu=neon-vfpv4 -mfloat-abi=hard -I$SYSROOT/usr/include/SDL" \
        ./configure --host=$HOST --prefix=$NET --disable-shared --enable-static --disable-gui \
        --with-sdl-prefix=$SYSROOT/usr > $BAU/sdlnet.log 2>&1 && make -j$J install >> $BAU/sdlnet.log 2>&1 \
        || { tail -30 $BAU/sdlnet.log; exit 1; }
    cd $BAU
fi
rm -rf dosbox-$VER && tar xzf "$QUELLEN/dosbox-$VER.tar.gz"
python3 "$HIER/anpassen.py" dosbox-$VER
cd dosbox-$VER

export CC=$HOST-gcc CXX=$HOST-g++
export CFLAGS="-O3 -marm -mcpu=cortex-a7 -mfpu=neon-vfpv4 -mfloat-abi=hard -fomit-frame-pointer -fno-strict-aliasing -I$SYSROOT/usr/include -I$NET/include/SDL -I$SYSROOT/usr/include/SDL"
export CXXFLAGS="$CFLAGS -fpermissive -Wno-narrowing"
export LDFLAGS="-L$NET/lib -L$SYSROOT/usr/lib"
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
grep -E "C_TARGETCPU|C_DYNREC|C_DYNAMIC_X86|C_FPU|C_UNALIGNED|C_IPX" config.h || true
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
