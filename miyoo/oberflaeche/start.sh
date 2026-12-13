#!/bin/sh
# Startet Dave OS: Dave-Box-Server (Python) + Oberfläche.
# Liegt auf der SD-Karte unter /mnt/SDCARD/DaveOS/oberflaeche/start.sh
DAVEOS=/mnt/SDCARD/DaveOS
HIER=$DAVEOS/oberflaeche
PY=$DAVEOS/python

export TZ="CET-1CEST,M3.5.0,M10.5.0/3"          # deutsche Zeit (Sommerzeit inklusive)
export SSL_CERT_FILE=$PY/ssl/cert.pem
export DAVEBOX_DATEN=$DAVEOS/daten
export DAVEBOX_ATTRAPPE=1                       # kein Pi-Zubehör (WLAN-, Bluetooth-, Anzeige-Steuerung)
export DAVEBOX_MIYOO=1                          # aber echtes DOSBox (DaveOS/dosbox)
export HOME=$DAVEOS/daten
# Spiele zum Hinzufügen: Ordner „Eingang“ ganz oben auf der SD-Karte (am PC leicht zu finden)
export DAVEBOX_EINGANG=/mnt/SDCARD/Eingang
mkdir -p "$DAVEBOX_DATEN" "$DAVEBOX_EINGANG"

# Uhr stellen: ohne richtige Zeit lehnt HTTPS jedes Zertifikat ab
if [ "$(date +%Y)" -lt 2025 ]; then
    for z in pool.ntp.org time.cloudflare.com; do
        ntpd -n -q -p $z >/dev/null 2>&1 && break
        /mnt/SDCARD/.tmp_update/bin/ntpdate -u $z >/dev/null 2>&1 && break
    done &
fi

# Server starten, falls er nicht schon läuft
if ! wget -q -O /dev/null http://127.0.0.1:8642/api/status 2>/dev/null; then
    cd $DAVEOS/davebox
    # losgelöst (Elternprozess init), siehe unten
    ( $PY/bin/python3 server.py --port 8642 > $DAVEOS/server.log 2>&1 & echo $! > /tmp/daveos_server.pid )
fi

cd $HIER
export LD_LIBRARY_PATH="$HIER/lib:/customer/lib:/config/lib:$LD_LIBRARY_PATH"
# Onions Tastenwächter (keymon) beendet bei der Menü-Taste das unterste Programm unter
# cmd_to_run.sh (/customer/kill_apps.sh). Deshalb läuft die Oberfläche losgelöst, und hier
# wartet nur eine Schleife, deren "sleep" die Menü-Taste gefahrlos treffen darf.
( ./daveui "$HIER" > $DAVEOS/oberflaeche.log 2>&1 & echo $! > /tmp/daveos_ui.pid )
UI=$(cat /tmp/daveos_ui.pid)
trap 'kill $UI 2>/dev/null' TERM INT
while kill -0 "$UI" 2>/dev/null; do
    sleep 1
done
rm -f /tmp/daveos_ui.pid

# Unter Onion: beim Verlassen auch den Server beenden (spart Speicher)
if [ -f /tmp/daveos_server.pid ]; then
    kill "$(cat /tmp/daveos_server.pid)" 2>/dev/null
    rm -f /tmp/daveos_server.pid
fi
