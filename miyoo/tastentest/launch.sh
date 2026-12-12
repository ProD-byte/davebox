#!/bin/sh
# Startet den Dave-OS-Tastentest (als App unter OnionOS oder von Dave OS aus)
cd "$(dirname "$0")"
HIER="$(pwd)"
export LD_LIBRARY_PATH="$HIER/lib:/customer/lib:/config/lib:/mnt/SDCARD/miyoo/lib:$LD_LIBRARY_PATH"
./tastentest "$HIER"
