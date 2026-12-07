#!/bin/bash
# Dave Box – WLAN-Land setzen (aus der Ersteinrichtung, per sudo-Regel aus einrichten.sh).
# Installiert als /usr/local/sbin/davebox-wlan-land (root). Aufruf: davebox-wlan-land DE
# Speichert das Land in /etc/davebox/wlan-land (gelesen von davebox-netz-an bei jedem Start),
# setzt es sofort und traegt es in die Kernel-Kommandozeile ein.
set -eu
LAND="${1:-}"
[[ "$LAND" =~ ^[A-Z]{2}$ ]] || { echo "Ungueltiges Land: $LAND" >&2; exit 2; }
install -d -m 755 /etc/davebox
echo "$LAND" > /etc/davebox/wlan-land
/usr/sbin/iw reg set "$LAND" || true
CMD=/boot/firmware/cmdline.txt
if [ -f "$CMD" ]; then
  if grep -q "cfg80211.ieee80211_regdom=" "$CMD"; then
    sed -i "s/cfg80211.ieee80211_regdom=[A-Z]*/cfg80211.ieee80211_regdom=$LAND/" "$CMD"
  else
    sed -i "1 s/\$/ cfg80211.ieee80211_regdom=$LAND/" "$CMD"
  fi
fi
# Funk nach dem Landwechsel sicher an
/usr/sbin/rfkill unblock wifi 2>/dev/null || true
/usr/bin/nmcli radio wifi on 2>/dev/null || true
echo "WLAN-Land: $LAND"
