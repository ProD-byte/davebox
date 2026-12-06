#!/bin/sh
# Dave Box – Oberflaeche im Vollbild zeigen (wird aus labwc/autostart gestartet).
# Wartet auf den Server und startet Chromium neu, falls es sich beendet.
ADRESSE="http://127.0.0.1:8642/"

BROWSER="$(command -v chromium || command -v chromium-browser)"
[ -n "$BROWSER" ] || { echo "[kiosk] Chromium fehlt." >&2; exit 1; }

# bis zu 60 s auf den Server warten (die Oberflaeche hat einen eigenen Startbildschirm)
i=0
while [ $i -lt 120 ]; do
  python3 -c "import urllib.request; urllib.request.urlopen('$ADRESSE', timeout=1)" 2>/dev/null && break
  sleep 0.5; i=$((i + 1))
done

PROFIL="$HOME/.config/davebox-chromium"
# wenig Arbeitsspeicher (Pi mit 1-2 GB): Chromium sparsam, sonst friert der Pi beim Entpacken ein
SPAR=()
if [ "$(awk '/MemTotal/ {print int($2/1024)}' /proc/meminfo)" -lt 2500 ]; then
  SPAR=(--enable-low-end-device-mode --renderer-process-limit=2 --disk-cache-size=33554432)
fi
while true; do
  # nach einem Absturz keine "Wiederherstellen?"-Leiste zeigen
  sed -i 's/"exited_cleanly":false/"exited_cleanly":true/; s/"exit_type":"[^"]*"/"exit_type":"Normal"/' \
    "$PROFIL/Default/Preferences" 2>/dev/null
  "$BROWSER" --ozone-platform=wayland --kiosk --app="$ADRESSE" \
    --user-data-dir="$PROFIL" --password-store=basic \
    --noerrdialogs --disable-infobars --no-first-run --no-default-browser-check \
    --disable-session-crashed-bubble --disable-features=Translate,TranslateUI \
    --autoplay-policy=no-user-gesture-required --touch-events=enabled \
    --overscroll-history-navigation=0 --check-for-update-interval=31536000 \
    >/dev/null 2>&1
  sleep 2
done
