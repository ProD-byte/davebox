#!/bin/sh
# Startet Diablo (DevilutionX) auf dem Miyoo: diablo_start.sh <devilutionx-argumente ...>
# Liegt auf der SD-Karte unter /mnt/SDCARD/DaveOS/devilutionx/diablo_start.sh
# DevilutionX ist die offizielle Miyoo-Mini-Fassung (github.com/diasurgical/DevilutionX, Sustainable Use License).
HIER=/mnt/SDCARD/DaveOS/devilutionx
export LD_LIBRARY_PATH=$HIER/lib:$HIER:/customer/lib:/config/lib:/mnt/SDCARD/miyoo/lib:/lib
export HOME=/mnt/SDCARD/DaveOS/daten/devilutionx-home
export SDL_HIDE_BATTERY=1
mkdir -p "$HOME"
# Ton wie bei DOSBox: unter Dave OS (eigener Start) den audioserver anhalten, damit DevilutionX
# den Tonchip direkt anspricht; unter Onion über audioserver + libpadsp.
AUDIO_NEU=""
if pidof audioserver >/dev/null 2>&1; then
    if [ -f /tmp/daveos_eigener_start ]; then
        AUDIO_NEU=$(tr '\0' ' ' < /proc/$(pidof audioserver)/cmdline)
        killall audioserver; sleep 0.3
    elif [ -f /mnt/SDCARD/miyoo/lib/libpadsp.so ]; then
        export LD_PRELOAD=/mnt/SDCARD/miyoo/lib/libpadsp.so
    fi
fi
# Volle Leistung und 1,6 GHz während des Spiels (Diablo braucht das in vollen Dungeons)
GOV=/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor
ALT=$(cat $GOV 2>/dev/null)
echo performance > $GOV 2>/dev/null
TAKT=/mnt/SDCARD/.tmp_update/bin/cpuclock
[ -x $TAKT ] && LD_LIBRARY_PATH=/lib:/config/lib:/mnt/SDCARD/.tmp_update/lib $TAKT 1600 >/dev/null 2>&1
cd $HIER
# losgelöst wie DOSBox (die Menü-Taste trifft sonst das unterste Programm)
( ./devilutionx "$@" > /mnt/SDCARD/DaveOS/devilutionx.log 2>&1 & )
sleep 1
S=$(pidof devilutionx)
trap 'kill $S 2>/dev/null; sleep 1; kill -9 $S 2>/dev/null' TERM INT
while [ -n "$S" ] && kill -0 $S 2>/dev/null; do
    sleep 1
done
[ -x $TAKT ] && LD_LIBRARY_PATH=/lib:/config/lib:/mnt/SDCARD/.tmp_update/lib $TAKT 1200 >/dev/null 2>&1
[ -n "$ALT" ] && echo "$ALT" > $GOV 2>/dev/null
[ -n "$AUDIO_NEU" ] && ( LD_LIBRARY_PATH=/lib:/config/lib:/mnt/SDCARD/miyoo/lib $AUDIO_NEU >/dev/null 2>&1 & )
