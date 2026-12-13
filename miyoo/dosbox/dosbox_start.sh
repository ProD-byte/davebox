#!/bin/sh
# Startet DOSBox auf dem Miyoo: dosbox_start.sh <spiel.conf>
# Liegt auf der SD-Karte unter /mnt/SDCARD/DaveOS/dosbox/dosbox_start.sh
HIER=/mnt/SDCARD/DaveOS/dosbox
export LD_LIBRARY_PATH=/customer/lib:/config/lib:/lib
# Unter Onion: Ton läuft über dessen audioserver (OSS-Nachbildung libpadsp)
if pidof audioserver >/dev/null 2>&1 && [ -f /mnt/SDCARD/miyoo/lib/libpadsp.so ]; then
    export LD_PRELOAD=/mnt/SDCARD/miyoo/lib/libpadsp.so
fi
# Onions Tastenwächter beendet Programme bei der Menü-Taste: solange anhalten
killall -STOP keymon 2>/dev/null
cd $HIER
./dosbox -conf $HIER/dosbox-miyoo.conf -conf "$1" > /mnt/SDCARD/DaveOS/dosbox.log 2>&1
killall -CONT keymon 2>/dev/null
