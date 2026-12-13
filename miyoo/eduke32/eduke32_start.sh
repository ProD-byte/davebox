#!/bin/sh
# Startet Duke Nukem 3D (EDuke32) auf dem Miyoo: eduke32_start.sh <spielordner> <eduke32-argumente ...>
# <spielordner>: Einstellungen und Spielstände dieses Spiels (EDuke32 läuft mit -usecwd darin)
# Liegt auf der SD-Karte unter /mnt/SDCARD/DaveOS/eduke32/eduke32_start.sh
# EDuke32 ist die Miyoo-Mini-Fassung aus der Onion-Ports-Sammlung (github.com/OnionUI/Ports-Collection;
# GPL-2.0 + BUILD-Lizenz von Ken Silverman, nicht-kommerziell).
HIER=/mnt/SDCARD/DaveOS/eduke32
export LD_LIBRARY_PATH=$HIER/lib:$HIER:/customer/lib:/config/lib:/mnt/SDCARD/miyoo/lib:/lib
SPIEL="$1"; shift
mkdir -p "$SPIEL"
# Tasten und Bildschirm des Miyoo (aus dem Onion-Paket) beim ersten Start übernehmen
for c in eduke32.cfg settings.cfg; do [ -f "$SPIEL/$c" ] || cp "$HIER/$c" "$SPIEL/$c"; done
export HOME="$SPIEL"
export SDL_HIDE_BATTERY=1
mkdir -p "$HOME"
# Ton wie bei DOSBox: unter Dave OS (eigener Start) den audioserver anhalten, damit EDuke32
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
# Volle Leistung und 1,6 GHz während des Spiels (die Build-Engine rechnet alles selbst)
GOV=/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor
ALT=$(cat $GOV 2>/dev/null)
echo performance > $GOV 2>/dev/null
TAKT=/mnt/SDCARD/.tmp_update/bin/cpuclock
[ -x $TAKT ] && LD_LIBRARY_PATH=/lib:/config/lib:/mnt/SDCARD/.tmp_update/lib $TAKT 1600 >/dev/null 2>&1
cd "$SPIEL"
# losgelöst wie DOSBox (die Menü-Taste trifft sonst das unterste Programm)
( $HIER/eduke32 -usecwd "$@" > /mnt/SDCARD/DaveOS/eduke32.log 2>&1 & )
sleep 1
S=$(pidof eduke32)
trap 'kill $S 2>/dev/null; sleep 1; kill -9 $S 2>/dev/null' TERM INT
while [ -n "$S" ] && kill -0 $S 2>/dev/null; do
    sleep 1
done
[ -x $TAKT ] && LD_LIBRARY_PATH=/lib:/config/lib:/mnt/SDCARD/.tmp_update/lib $TAKT 1200 >/dev/null 2>&1
[ -n "$ALT" ] && echo "$ALT" > $GOV 2>/dev/null
[ -n "$AUDIO_NEU" ] && ( LD_LIBRARY_PATH=/lib:/config/lib:/mnt/SDCARD/miyoo/lib $AUDIO_NEU >/dev/null 2>&1 & )
