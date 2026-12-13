#!/bin/bash
# Baut davemusik (Radio für Dave OS) mit der Miyoo-Toolchain (WSL). Ergebnis: paket/DaveOS/musik/davemusik
# Braucht: libmad0-dev in WSL (nur für mad.h) und die libmad des Geräts (Sicherung der Gerätedateien).
set -e
HIER="$(cd "$(dirname "$0")" && pwd)"
TC=/opt/miyoomini-toolchain
SYS=$TC/arm-linux-gnueabihf/libc/usr
GERAET="/mnt/d/Projekte/Miyoo Mini Plus/geraetedateien/miyoo/lib"
BAU="$HIER/paket/bau"
mkdir -p "$HIER/paket/DaveOS/musik" "$BAU"
# mad.h aus Ubuntu ist für 64 Bit erzeugt: auf 32-Bit-ARM umstellen
[ -f /usr/include/mad.h ] || DEBIAN_FRONTEND=noninteractive apt-get install -y libmad0-dev >/dev/null
sed -e 's/# define FPM_64BIT/# define FPM_DEFAULT/' -e 's/# define SIZEOF_LONG 8/# define SIZEOF_LONG 4/' /usr/include/mad.h > "$BAU/mad.h"
$TC/bin/arm-linux-gnueabihf-gcc -O2 -marm -mtune=cortex-a7 -mfpu=neon-vfpv4 -mfloat-abi=hard -Wall \
    -I$SYS/include -I"$BAU" -o "$HIER/paket/DaveOS/musik/davemusik" "$HIER/davemusik.c" \
    -L$SYS/lib "$GERAET/libmad.so.0" -lSDL -lpthread -lm
$TC/bin/arm-linux-gnueabihf-strip "$HIER/paket/DaveOS/musik/davemusik"
ls -l "$HIER/paket/DaveOS/musik/davemusik"
