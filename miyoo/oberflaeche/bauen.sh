#!/bin/bash
# Baut die Dave-OS-Oberfläche in WSL mit der Miyoo-Toolchain.
# Ergebnis: paket/DaveOS/oberflaeche  (-> /mnt/SDCARD/DaveOS/oberflaeche)
#           paket/App/DaveBox        (Eintrag im Onion-Menü, solange Onion noch da ist)
set -e
cd "$(dirname "$0")"
TC=/opt/miyoomini-toolchain
SYS=$TC/arm-linux-gnueabihf/libc
CC=$TC/bin/arm-linux-gnueabihf-gcc

$CC -O2 -marm -mtune=cortex-a7 -mfpu=neon-vfpv4 -mfloat-abi=hard -std=gnu99 -Wall -Wno-unused-result \
    -I$SYS/usr/include -o daveui main.c grafik.c json.c netz.c \
    -L$SYS/usr/lib -lSDL_ttf -lfreetype -lSDL -lpthread -lm
$TC/bin/arm-linux-gnueabihf-strip daveui

Z=paket/DaveOS/oberflaeche
rm -rf paket && mkdir -p $Z/lib $Z/schriften paket/App/DaveBox
cp daveui start.sh $Z/
cp ../../web/fonts/PermanentMarker.ttf $Z/schriften/
cp /usr/share/fonts/truetype/dejavu/DejaVuSans.ttf /usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf /usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf $Z/schriften/
# SDL selbst kommt vom Gerät (/customer/lib, mit Miyoo-Grafiktreiber), der Rest von uns
for l in libSDL_ttf-2.0.so.0 libfreetype.so.6 libpng16.so.16 libz.so.1; do cp -L $SYS/usr/lib/$l $Z/lib/; done
chmod +x $Z/daveui $Z/start.sh

cat > paket/App/DaveBox/config.json <<'EOF'
{
  "label": "Dave Box",
  "icon": "",
  "launch": "launch.sh",
  "description": "Dave OS – die Dave Box"
}
EOF
printf '#!/bin/sh\nexec sh /mnt/SDCARD/DaveOS/oberflaeche/start.sh\n' > paket/App/DaveBox/launch.sh
ls -la $Z
