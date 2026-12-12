#!/bin/sh
# Startet Dave OS: Dave-Box-Server (Python) + Oberfläche.
# Liegt auf der SD-Karte unter /mnt/SDCARD/DaveOS/oberflaeche/start.sh
DAVEOS=/mnt/SDCARD/DaveOS
HIER=$DAVEOS/oberflaeche
PY=$DAVEOS/python

export TZ="CET-1CEST,M3.5.0,M10.5.0/3"          # deutsche Zeit (Sommerzeit inklusive)
export SSL_CERT_FILE=$PY/ssl/cert.pem
export DAVEBOX_DATEN=$DAVEOS/daten
export DAVEBOX_ATTRAPPE=1                       # bis DOSBox für den Miyoo gebaut ist
export HOME=$DAVEOS/daten
mkdir -p "$DAVEBOX_DATEN"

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
    $PY/bin/python3 server.py --port 8642 > $DAVEOS/server.log 2>&1 &
    echo $! > /tmp/daveos_server.pid
fi

cd $HIER
export LD_LIBRARY_PATH="$HIER/lib:/customer/lib:/config/lib:$LD_LIBRARY_PATH"
./daveui "$HIER" > $DAVEOS/oberflaeche.log 2>&1

# Unter Onion: beim Verlassen auch den Server beenden (spart Speicher)
if [ -f /tmp/daveos_server.pid ]; then
    kill "$(cat /tmp/daveos_server.pid)" 2>/dev/null
    rm -f /tmp/daveos_server.pid
fi
