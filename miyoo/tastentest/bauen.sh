#!/bin/bash
# Baut den Tastentest in WSL mit der Miyoo-Toolchain und packt ihn nach paket/DaveTest
set -e
cd "$(dirname "$0")"
TC=/opt/miyoomini-toolchain
SYS=$TC/arm-linux-gnueabihf/libc
CC=$TC/bin/arm-linux-gnueabihf-gcc

$CC -O2 -marm -mtune=cortex-a7 -mfpu=neon-vfpv4 -mfloat-abi=hard -std=gnu99 \
    -I$SYS/usr/include -o tastentest main.c \
    -L$SYS/usr/lib -lSDL_ttf -lfreetype -lSDL -lpthread -lm

ZIEL=paket/DaveTest
rm -rf paket && mkdir -p $ZIEL/lib
cp tastentest launch.sh $ZIEL/
cp ../../web/fonts/PermanentMarker.ttf $ZIEL/
cp /usr/share/fonts/truetype/dejavu/DejaVuSans.ttf $ZIEL/
for l in libSDL_ttf-2.0.so.0 libfreetype.so.6 libpng16.so.16 libz.so.1; do
    cp -L $SYS/usr/lib/$l $ZIEL/lib/
done
cat > $ZIEL/config.json <<'EOF'
{
  "label": "Dave Test",
  "icon": "",
  "launch": "launch.sh",
  "description": "Dave OS: Tastentest"
}
EOF
chmod +x $ZIEL/launch.sh $ZIEL/tastentest
file tastentest
ls -la $ZIEL $ZIEL/lib
