#!/bin/bash
# Baut davemusik (Radio für Dave OS) mit der Miyoo-Toolchain (WSL). Ergebnis: paket/DaveOS/musik/davemusik
set -e
HIER="$(cd "$(dirname "$0")" && pwd)"
TC=/opt/miyoomini-toolchain
SYS=$TC/arm-linux-gnueabihf/libc/usr
mkdir -p "$HIER/paket/DaveOS/musik"
$TC/bin/arm-linux-gnueabihf-gcc -O2 -marm -mtune=cortex-a7 -mfpu=neon-vfpv4 -mfloat-abi=hard -Wall \
    -I$SYS/include -o "$HIER/paket/DaveOS/musik/davemusik" "$HIER/davemusik.c" -L$SYS/lib -lSDL_mixer -lSDL -lpthread
$TC/bin/arm-linux-gnueabihf-strip "$HIER/paket/DaveOS/musik/davemusik"
ls -l "$HIER/paket/DaveOS/musik/davemusik"
