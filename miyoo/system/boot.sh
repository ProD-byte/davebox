#!/bin/sh
# Dave OS – Start auf dem Miyoo Mini Plus (ohne Onion).
# Kern und Treiber kommen aus dem Flash des Geräts, alles andere von der SD-Karte.
# Einige kleine Helfer von Onion (Tasten-/Akkuwächter, SSH, FTP) liegen in .tmp_update,
# weil sie fest dorthin schauen.
SD=/mnt/SDCARD
DAVEOS=$SD/DaveOS
SYS=$SD/.tmp_update
export PATH="$SYS/bin:$PATH"
export LD_LIBRARY_PATH="/lib:/config/lib:$SD/miyoo/lib:$SYS/lib"
LOG=$DAVEOS/start.log
echo "Dave OS Start $(date)" > $LOG
touch /tmp/daveos_eigener_start          # Kennung: Dave OS läuft ohne Onion

# Gerät erkennen (die Helfer lesen das)
axp 0 >/dev/null 2>&1 && echo -n 354 > /tmp/deviceModel || echo -n 283 > /tmp/deviceModel
read_uuid > /tmp/deviceSN 2>/dev/null

# Panel einrichten: Lesen von /proc/ls bringt die Firmware dazu, das LCD richtig zu
# initialisieren (wie bei Onion/MinUI; ohne steht das Bild seitlich verschoben)
cat /proc/ls >/dev/null 2>&1
sleep 0.25

# Bildspeicher wie die Firmware-Oberfläche: 640x480, doppelt hoch (sonst steht das Bild
# um ein Stück nach links verschoben und taucht rechts wieder auf)
fbset -g 640 480 640 960 32

# Uhr: letzte bekannte Zeit wiederherstellen (ohne Netz stünde sie auf 1970)
[ -s $DAVEOS/daten/uhrzeit.txt ] && date +%s -s @"$(cat $DAVEOS/daten/uhrzeit.txt)" >/dev/null 2>&1

# Auslagerungsdatei: der Miyoo hat nur ~100 MB Speicher
[ -e $SD/cachefile ] || { dd if=/dev/zero of=$SD/cachefile bs=1M count=128 && mkswap $SD/cachefile; } >>$LOG 2>&1
swapon $SD/cachefile >>$LOG 2>&1

ip addr add 127.0.0.1/8 dev lo 2>/dev/null; ifconfig lo up

# Benutzer root ohne Passwort (für SSH/FTP im Heimnetz, wie bei Onion)
mount -o bind $SYS/config/passwd /etc/passwd
mount -o bind $SYS/config/group /etc/group

# Gespeicherte Einstellungen: keymon (Onion) merkt Lautstärke und Helligkeit in /mnt/SDCARD/system.json.
# Hartes Ausschalten kann die Datei auf der FAT-Karte zerstören -> Sicherheitskopie in DaveOS/daten.
SICHER=$SD/DaveOS/daten/system.json.sicher
if grep -q '"vol"' $SD/system.json 2>/dev/null; then
    cp $SD/system.json $SICHER.neu 2>/dev/null && mv $SICHER.neu $SICHER
elif [ -f $SICHER ]; then
    cp $SICHER $SD/system.json
fi
einstellung() { sed -n "s/^[[:space:]]*\"$1\":[[:space:]]*\([0-9-]*\).*/\1/p" $SD/system.json 2>/dev/null | head -1; }

# Ton: Tonprogramm des Herstellers mit der gespeicherten Lautstärke (stumm geschaltet: 0)
vol=$(einstellung vol); [ -z "$vol" ] && vol=10
[ "$(einstellung mute)" = "1" ] && vol=0
defvol=$(echo $vol | awk '{ printf "%.0f\n", 48 * (log(1 + $1) / log(10)) - 60 }')
$SD/miyoo/app/audioserver $defvol >/dev/null 2>&1 &

# Helligkeit
hell=$(einstellung brightness); [ -z "$hell" ] && hell=7
roh=$(awk "BEGIN { print int(3 * exp(0.350656 * $hell) + 0.5) }")
echo 0 > /sys/class/pwm/pwmchip0/export 2>/dev/null
echo 800 > /sys/class/pwm/pwmchip0/pwm0/period
echo $roh > /sys/class/pwm/pwmchip0/pwm0/duty_cycle
echo 1 > /sys/class/pwm/pwmchip0/pwm0/enable

# Akku (schreibt /tmp/percBat) und Tasten (Lautstärke, Helligkeit, Power)
cd $SYS
batmon >/dev/null 2>&1 &
keymon >/dev/null 2>&1 &

# WLAN vom Dave-Box-Flasher (wlan-vorab.conf: fertiger network-Block mit berechnetem Schlüssel)
# einmal in die Gerätedatei übernehmen, dann löschen
VORAB=$DAVEOS/daten/wlan-vorab.conf
if [ -f $VORAB ]; then
    [ -f /appconfigs/wpa_supplicant.conf ] || printf 'ctrl_interface=/var/run/wpa_supplicant\nupdate_config=1\n' > /appconfigs/wpa_supplicant.conf
    printf '\n' >> /appconfigs/wpa_supplicant.conf
    tr -d '\r' < $VORAB >> /appconfigs/wpa_supplicant.conf && rm -f $VORAB
    sync
    echo "WLAN vom Flasher übernommen" >> $LOG
fi

# WLAN mit den im Gerät gespeicherten Zugangsdaten, danach SSH, FTP und Uhrzeit
(
    [ -f /appconfigs/wpa_supplicant.conf ] || exit 0
    /customer/app/axp_test wifion >/dev/null 2>&1
    sleep 2
    ifconfig wlan0 up
    $SD/miyoo/app/wpa_supplicant -B -D nl80211 -iwlan0 -c /appconfigs/wpa_supplicant.conf
    udhcpc -i wlan0 -s /etc/init.d/udhcpc.script >/dev/null 2>&1 &
    # WLAN-Stromsparen aus (sonst kommen Radio und Downloads nur stoßweise);
    # iw braucht libnl (Helfer-lib) und OpenSSL (aus unserem Python); nach der Verbindung noch einmal
    IWLIB=$LD_LIBRARY_PATH:/mnt/SDCARD/DaveOS/python/lib
    LD_LIBRARY_PATH=$IWLIB iw dev wlan0 set power_save off 2>/dev/null
    ( sleep 15; LD_LIBRARY_PATH=$IWLIB iw dev wlan0 set power_save off 2>/dev/null ) &
    mkdir -p $SYS/etc/dropbear
    dropbear -R -B
    bftpd -d -c $SYS/config/bftpd.conf
    for i in 1 2 3 4 5 6 7 8 9 10; do
        ntpdate -u pool.ntp.org >/dev/null 2>&1 && break
        sleep 3
    done
) >>$LOG 2>&1 &

# Uhrzeit regelmäßig merken
( while true; do sleep 60; date +%s > $DAVEOS/daten/uhrzeit.txt; done ) &

# Dave OS: Server + Oberfläche. Endet die Oberfläche, kommt sie wieder –
# außer bei „Ausschalten“ (oder der Power-Taste: keymon legt dann .offOrder an).
while true; do
    sh $DAVEOS/oberflaeche/start.sh >>$LOG 2>&1
    if [ -f /tmp/daveos_neustart ]; then          # Einstellungen → „Neu starten“
        date +%s > $DAVEOS/daten/uhrzeit.txt
        sync
        reboot
        sleep 30
    fi
    if [ -f /tmp/daveos_aus ] || [ -f /tmp/.offOrder ]; then
        date +%s > $DAVEOS/daten/uhrzeit.txt
        sync
        shutdown
        sleep 30
    fi
    sleep 1
done
