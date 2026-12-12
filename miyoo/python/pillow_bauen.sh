#!/bin/bash
# Baut Pillow (PIL) mit libjpeg-turbo, zlib und freetype für das Miyoo-Python.
# Vorher: bauen.sh (Python). Läuft in WSL-Ubuntu als root.
# Aufruf: bash pillow_bauen.sh <ordner-mit-den-quellarchiven>
set -e
QUELLEN="$(realpath "${1:?Ordner mit den Quellarchiven angeben}")"
HIER="$(cd "$(dirname "$0")" && pwd)"
PIL_VER=13.0.0
JPEG_VER=3.2.1
ZIELPFAD=/mnt/SDCARD/DaveOS/python

TC=/opt/miyoomini-toolchain
export PATH="$TC/bin:$PATH"
HOST=arm-linux-gnueabihf
SYSROOT=$TC/arm-linux-gnueabihf/libc
BAU=/root/bau-python
DEPS=$BAU/deps
STAGE=$BAU/stage
P=$BAU/paket/DaveOS/python
J=$(nproc)
FLAGS="-O2 -marm -mtune=cortex-a7 -mfpu=neon-vfpv4 -mfloat-abi=hard"

[ -d $P ] || { echo "Erst bauen.sh laufen lassen"; exit 1; }
DEBIAN_FRONTEND=noninteractive apt-get install -y -qq cmake python3-venv >/dev/null

# --- Bauhelfer (nur hier in WSL) ---------------------------------------------
if [ ! -x /root/pyvenv/bin/python ]; then
    python3 -m venv /root/pyvenv
    /root/pyvenv/bin/pip install -q "setuptools>=77" pybind11 wheel
fi

# --- libjpeg-turbo -------------------------------------------------------------
if ! file -L $DEPS/lib/libjpeg.so 2>/dev/null | grep -q ARM; then
    cd $BAU && rm -rf libjpeg-turbo-$JPEG_VER && tar xzf "$QUELLEN/libjpeg-turbo-$JPEG_VER.tar.gz"
    mkdir -p libjpeg-turbo-$JPEG_VER/bau && cd libjpeg-turbo-$JPEG_VER/bau
    cmake .. -DCMAKE_SYSTEM_NAME=Linux -DCMAKE_SYSTEM_PROCESSOR=armv7l \
        -DCMAKE_C_COMPILER=$HOST-gcc -DCMAKE_C_FLAGS="$FLAGS" \
        -DCMAKE_INSTALL_PREFIX=$DEPS -DCMAKE_INSTALL_LIBDIR=lib \
        -DENABLE_STATIC=OFF -DWITH_TURBOJPEG=OFF -DWITH_TOOLS=OFF -DWITH_TESTS=OFF >/dev/null
    make -j$J >/dev/null && make install >/dev/null
    echo "libjpeg-turbo fertig"
fi

# --- Pillow --------------------------------------------------------------------
# Die Python-Header liegen im Bau unter $STAGE/mnt/SDCARD/...; sysconfig zeigt auf /mnt/SDCARD/...
if [ ! -e /mnt/SDCARD ]; then ln -s $STAGE/mnt/SDCARD /mnt/SDCARD; fi
SC=$BAU/sysconfig && mkdir -p $SC
cp $STAGE$ZIELPFAD/lib/python3.12/_sysconfigdata__linux_arm-linux-gnueabihf.py $SC/

cd $BAU && rm -rf pillow-$PIL_VER && tar xzf "$QUELLEN/pillow-$PIL_VER.tar.gz" && cd pillow-$PIL_VER
export _PYTHON_HOST_PLATFORM=linux-armv7l
export _PYTHON_SYSCONFIGDATA_NAME=_sysconfigdata__linux_arm-linux-gnueabihf
export PYTHONPATH=$SC
export CC=$HOST-gcc LDSHARED="$HOST-gcc -shared"
export CFLAGS="$FLAGS -I$DEPS/include -I$SYSROOT/usr/include/freetype2 -I$SYSROOT/usr/include"
export LDFLAGS="-L$DEPS/lib -L$SYSROOT/usr/lib -Wl,-rpath,$ZIELPFAD/lib"
export JPEG_ROOT=$DEPS ZLIB_ROOT=$SYSROOT/usr FREETYPE_ROOT=$SYSROOT/usr
/root/pyvenv/bin/python setup.py build_clib build_ext --disable-platform-guessing \
    --disable-tiff --disable-webp --disable-lcms --disable-jpeg2000 --disable-imagequant \
    --disable-xcb --disable-avif --disable-raqm build > $BAU/pillow.log 2>&1 || { tail -40 $BAU/pillow.log; exit 1; }
grep -A30 "^PIL SETUP SUMMARY" $BAU/pillow.log | head -30 || true

ZIEL=$P/lib/python3.12/site-packages
rm -rf $ZIEL/PIL && mkdir -p $ZIEL
cp -r build/lib.linux-armv7l-cpython-312/PIL $ZIEL/
find $ZIEL/PIL -name __pycache__ -type d -prune -exec rm -rf {} +
$HOST-strip --strip-unneeded $ZIEL/PIL/*.so
# Bibliotheken dazu (FAT32: echte Dateien, keine Verknüpfungen)
cp -L $DEPS/lib/libjpeg.so.62 $P/lib/
for l in libfreetype.so.6 libpng16.so.16 libz.so.1 libbz2.so.1.0; do
    [ -e $SYSROOT/usr/lib/$l ] && cp -L $SYSROOT/usr/lib/$l $P/lib/ || true
done
ls $ZIEL/PIL/*.so
du -sh $P
rm -rf "$HIER/paket" && cp -a $BAU/paket "$HIER/paket"
