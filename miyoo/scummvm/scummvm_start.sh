#!/bin/sh
# Startet ScummVM auf dem Miyoo: scummvm_start.sh <scummvm-argumente ...>
# Liegt auf der SD-Karte unter /mnt/SDCARD/DaveOS/scummvm/scummvm_start.sh
# ScummVM selbst ist die offizielle Fassung für den Miyoo Mini (scummvm.org, GPL).
HIER=/mnt/SDCARD/DaveOS/scummvm
export LD_LIBRARY_PATH=$HIER:/customer/lib:/config/lib:/mnt/SDCARD/miyoo/lib:/lib
export HOME=/mnt/SDCARD/DaveOS/daten/scummvm-home
mkdir -p "$HOME"
# Ton wie bei DOSBox: unter Dave OS (eigener Start) den audioserver anhalten, damit ScummVM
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
# Volle Leistung und 1,6 GHz während des Spiels (Director- und 3D-Spiele brauchen das)
GOV=/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor
ALT=$(cat $GOV 2>/dev/null)
echo performance > $GOV 2>/dev/null
TAKT=/mnt/SDCARD/.tmp_update/bin/cpuclock
[ -x $TAKT ] && LD_LIBRARY_PATH=/lib:/config/lib:/mnt/SDCARD/.tmp_update/lib $TAKT 1600 >/dev/null 2>&1
cd $HIER
# losgelöst wie DOSBox (die Menü-Taste trifft sonst das unterste Programm)
( ./scummvm "$@" > /mnt/SDCARD/DaveOS/scummvm.log 2>&1 & )
sleep 1
S=$(pidof scummvm)
trap 'kill $S 2>/dev/null; sleep 1; kill -9 $S 2>/dev/null' TERM INT
while [ -n "$S" ] && kill -0 $S 2>/dev/null; do
    sleep 1
done
[ -x $TAKT ] && LD_LIBRARY_PATH=/lib:/config/lib:/mnt/SDCARD/.tmp_update/lib $TAKT 1200 >/dev/null 2>&1
[ -n "$ALT" ] && echo "$ALT" > $GOV 2>/dev/null
[ -n "$AUDIO_NEU" ] && ( LD_LIBRARY_PATH=/lib:/config/lib:/mnt/SDCARD/miyoo/lib $AUDIO_NEU >/dev/null 2>&1 & )
