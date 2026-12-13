#!/bin/bash
# Baut Python 3.12 (mit OpenSSL und libffi) für den Miyoo Mini Plus.
# Läuft in WSL-Ubuntu 24.04 als root, mit der Miyoo-Toolchain in /opt/miyoomini-toolchain.
# Ergebnis: paket/DaveOS/python  ->  auf die SD-Karte nach /mnt/SDCARD/DaveOS/python
#
# Aufruf: bash bauen.sh <ordner-mit-den-quellarchiven>
set -e
QUELLEN="$(realpath "${1:?Ordner mit den Quellarchiven angeben}")"
HIER="$(cd "$(dirname "$0")" && pwd)"

PY_VER=3.12.16
SSL_VER=3.5.10
FFI_VER=3.8.3
ZIELPFAD=/mnt/SDCARD/DaveOS/python      # fester Ort auf dem Miyoo

TC=/opt/miyoomini-toolchain
export PATH="$TC/bin:$PATH"
HOST=arm-linux-gnueabihf
SYSROOT=$TC/arm-linux-gnueabihf/libc
BAU=/root/bau-python                     # im Linux-Dateisystem (schneller als /mnt/d)
DEPS=$BAU/deps                           # libffi + OpenSSL
STAGE=$BAU/stage                         # "make install" landet hier
export CFLAGS="-O2 -marm -mtune=cortex-a7 -mfpu=neon-vfpv4 -mfloat-abi=hard"
J=$(nproc)
export CC=$HOST-gcc CXX=$HOST-g++ AR=$HOST-ar RANLIB=$HOST-ranlib STRIP=$HOST-strip READELF=$HOST-readelf

DEBIAN_FRONTEND=noninteractive apt-get install -y -qq build-essential pkg-config perl >/dev/null
mkdir -p $BAU $DEPS

# --- libffi -----------------------------------------------------------------
if [ ! -f $DEPS/lib/libffi.so ] || ! file -L $DEPS/lib/libffi.so | grep -q ARM; then
    cd $BAU && rm -rf libffi-$FFI_VER && tar xzf "$QUELLEN/libffi-$FFI_VER.tar.gz" && cd libffi-$FFI_VER
    ./configure --host=$HOST --prefix=$DEPS --disable-static --disable-docs >/dev/null
    make -j$J >/dev/null && make install >/dev/null
    echo "libffi fertig"
fi

# --- OpenSSL ----------------------------------------------------------------
if [ ! -f $DEPS/lib/libssl.so ] || ! file -L $DEPS/lib/libssl.so | grep -q ARM; then
    cd $BAU && rm -rf openssl-$SSL_VER && tar xzf "$QUELLEN/openssl-$SSL_VER.tar.gz" && cd openssl-$SSL_VER
    ./Configure linux-armv4 --prefix=$DEPS --libdir=lib --openssldir=$ZIELPFAD/ssl \
        shared no-tests no-docs no-apps -march=armv7-a $CFLAGS >/dev/null
    make -j$J >/dev/null && make install_sw >/dev/null
    echo "OpenSSL fertig"
fi

# --- Python -----------------------------------------------------------------
cd $BAU && rm -rf Python-$PY_VER && tar xJf "$QUELLEN/Python-$PY_VER.tar.xz" && cd Python-$PY_VER
cat > config.site <<'EOF'
ac_cv_file__dev_ptmx=yes
ac_cv_file__dev_ptc=no
ac_cv_buggy_getaddrinfo=no
EOF
CONFIG_SITE=config.site \
CPPFLAGS="-I$DEPS/include" \
LDFLAGS="-L$DEPS/lib -Wl,-rpath,$ZIELPFAD/lib" \
PKG_CONFIG_PATH="$DEPS/lib/pkgconfig" PKG_CONFIG_LIBDIR="$DEPS/lib/pkgconfig" \
./configure --host=$HOST --build=x86_64-linux-gnu --prefix=$ZIELPFAD \
    --with-build-python=python3 --with-openssl=$DEPS --enable-shared \
    --without-ensurepip --disable-test-modules >/dev/null
make -j$J >$BAU/python-make.log 2>&1 || { tail -40 $BAU/python-make.log; exit 1; }
rm -rf $STAGE && make install DESTDIR=$STAGE >/dev/null 2>&1

# --- Paket zusammenstellen ---------------------------------------------------
P=$BAU/paket/DaveOS/python               # ohne Leerzeichen im Pfad bauen
rm -rf $BAU/paket && mkdir -p $P
cp -a $STAGE$ZIELPFAD/. $P/
cp -a $DEPS/lib/libffi.so* $DEPS/lib/libssl.so* $DEPS/lib/libcrypto.so* $P/lib/
# OpenSSL braucht libatomic – die Firmware hat sie nicht (unter Onion lag sie zufällig in dessen lib/)
cp -L $TC/arm-linux-gnueabihf/libc/lib/libatomic.so.1 $P/lib/
# Ballast weg: Tests, Lehrmaterial, Bytecode, Header, statische Teile
L=$P/lib/python3.12
rm -rf $L/test $L/idlelib $L/tkinter $L/turtledemo $L/ensurepip $L/lib2to3 $L/config-3.12-* \
       $P/include $P/share $P/lib/pkgconfig
find $P -name __pycache__ -type d -prune -exec rm -rf {} +
# Die SD-Karte ist FAT32: keine Verknüpfungen (Symlinks/Hardlinks) möglich.
# Unnötige Verknüpfungen weg, die übrigen durch echte Dateien ersetzen.
find $P -type l | while read -r l; do cp --remove-destination "$(readlink -f "$l")" "$l"; done
rm -f $P/bin/2to3* $P/bin/idle3* $P/bin/pydoc3* $P/bin/python3*-config $P/bin/python3.12 \
      $P/lib/libssl.so $P/lib/libcrypto.so $P/lib/libffi.so $P/lib/libpython3.12.so $P/lib/libffi.so.8.5.3
$HOST-strip --strip-unneeded $P/bin/python3 $P/lib/*.so* $L/lib-dynload/*.so 2>/dev/null || true
# Zertifikate für HTTPS (Mozilla-Liste aus Ubuntu)
mkdir -p $P/ssl && cp /etc/ssl/certs/ca-certificates.crt $P/ssl/cert.pem

echo "--- fehlende Module laut Bau:"
grep -A3 "necessary bits to build these optional modules were not found" $BAU/python-make.log || true
grep -A3 "Failed to build these modules" $BAU/python-make.log || true
file $P/bin/python3
du -sh $P
rm -rf "$HIER/paket" && cp -a $BAU/paket "$HIER/paket"
