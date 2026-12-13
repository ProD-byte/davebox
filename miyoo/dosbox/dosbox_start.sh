#!/bin/sh
# Startet DOSBox auf dem Miyoo: dosbox_start.sh <spiel.conf>
# Liegt auf der SD-Karte unter /mnt/SDCARD/DaveOS/dosbox/dosbox_start.sh
HIER=/mnt/SDCARD/DaveOS/dosbox
export LD_LIBRARY_PATH=/customer/lib:/config/lib:/lib
# Ton: Unter Dave OS (eigener Start) hält das Skript den audioserver des Herstellers an,
# damit DOSBox den Tonchip direkt anspricht (ohne die grobe Umrechnung in libpadsp).
# Unter Onion bleibt es beim Weg über audioserver + libpadsp.
AUDIO_NEU=""
if pidof audioserver >/dev/null 2>&1; then
    if [ -f /tmp/daveos_eigener_start ]; then
        A=$(pidof audioserver)
        # echter Programmpfad statt argv[0] (der kann relativ sein, z. B. "./audioserver")
        AUDIO_NEU="$(readlink /proc/$A/exe) $(tr '\0' ' ' < /proc/$A/cmdline | cut -d' ' -f2-)"
        killall audioserver; sleep 0.3
    elif [ -f /mnt/SDCARD/miyoo/lib/libpadsp.so ]; then
        export LD_PRELOAD=/mnt/SDCARD/miyoo/lib/libpadsp.so
    fi
fi
# Der Tastenwächter keymon (regelt auch Lautstärke und Power) ruft bei der Menü-Taste
# /customer/kill_apps.sh auf: das beendet das unterste Programm unter /tmp/cmd_to_run.sh.
# Deshalb läuft DOSBox losgelöst (doppelter Start, Elternprozess wird init; setsid geht nicht,
# dann fehlt SDL das Terminal für den Bildschirmwechsel). Hier wartet nur eine
# Schleife, deren "sleep" das Menü gefahrlos treffen darf.
# Volle Leistung während des Spiels (sonst taktet "ondemand" hin und her und der Ton kratzt)
GOV=/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor
ALT=$(cat $GOV 2>/dev/null)
echo performance > $GOV 2>/dev/null
# Übertakten für das Spiel: 1,6 GHz (wie Onion OS es selbst nutzt), danach zurück auf 1,2 GHz.
TAKT=/mnt/SDCARD/.tmp_update/bin/cpuclock
[ -x $TAKT ] && LD_LIBRARY_PATH=/lib:/config/lib:/mnt/SDCARD/.tmp_update/lib $TAKT 1600 >/dev/null 2>&1
cd $HIER
( ./dosbox -conf "$1" -conf $HIER/dosbox-miyoo.conf > /mnt/SDCARD/DaveOS/dosbox.log 2>&1 & )
sleep 1
D=$(pidof dosbox)
# "Beenden" der Dave Box trifft dieses Skript: DOSBox mitnehmen
trap 'kill $D 2>/dev/null; sleep 1; kill -9 $D 2>/dev/null' TERM INT
while [ -n "$D" ] && kill -0 $D 2>/dev/null; do
    sleep 1
done
[ -x $TAKT ] && LD_LIBRARY_PATH=/lib:/config/lib:/mnt/SDCARD/.tmp_update/lib $TAKT 1200 >/dev/null 2>&1
[ -n "$ALT" ] && echo "$ALT" > $GOV 2>/dev/null
# Tonprogramm wieder starten
[ -n "$AUDIO_NEU" ] && ( LD_LIBRARY_PATH=/lib:/config/lib:/mnt/SDCARD/miyoo/lib $AUDIO_NEU >/dev/null 2>&1 & )
