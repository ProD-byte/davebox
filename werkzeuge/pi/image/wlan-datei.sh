#!/bin/bash
# Dave Box - WLAN aus der Datei davebox-wlan.txt auf der Bootpartition uebernehmen.
#
# Rettungsweg ohne Bildschirm: SD-Karte in einen PC stecken, auf der Partition "bootfs"
# eine Datei davebox-wlan.txt anlegen mit
#     WLAN_NAME=MeinNetz
#     WLAN_PASSWORT=geheim
#     WLAN_LAND=DE          (optional: WLAN-Land, zwei Buchstaben - schreibt auch der Dave-Box-Flasher)
# und die Karte zurueck in den Pi. Beim Start (vor NetworkManager) wird daraus das Profil
# "davebox-wlan" geschrieben; andere Profile fuer dasselbe Netz werden entfernt, damit kein
# altes, falsches Kennwort dazwischenfunkt. Die Datei wird danach sofort geloescht.
set -u
BOOT=/boot/firmware
DATEI=$BOOT/davebox-wlan.txt
NMDIR=/etc/NetworkManager/system-connections
[ -f "$DATEI" ] || exit 0

# BOM am Anfang (Windows-Editor) und CR-Zeilenenden vertragen
INHALT="$(sed '1s/^\xEF\xBB\xBF//' "$DATEI" | tr -d '\r')"
SSID="$(printf '%s\n' "$INHALT" | sed -n 's/^WLAN_NAME=//p' | head -1)"
PSK="$(printf '%s\n' "$INHALT" | sed -n 's/^WLAN_PASSWORT=//p' | head -1)"
LAND="$(printf '%s\n' "$INHALT" | sed -n 's/^WLAN_LAND=//p' | head -1 | tr 'a-z' 'A-Z' | tr -d ' ')"
INHALT=""
# Datei mit Kennwort sofort loeschen (FAT-Partition, fuer jeden lesbar)
shred -u "$DATEI" 2>/dev/null || rm -f "$DATEI"
sync

# WLAN-Land (gilt auch ohne WLAN_NAME) - derselbe Weg wie in der Ersteinrichtung
if [[ "$LAND" =~ ^[A-Z]{2}$ ]] && [ -x /usr/local/sbin/davebox-wlan-land ]; then
  /usr/local/sbin/davebox-wlan-land "$LAND" >/dev/null 2>&1 || true
fi

if [ -z "$SSID" ]; then
  echo "davebox-wlan.txt ohne WLAN_NAME - nichts geaendert" > $BOOT/davebox-wlan-ergebnis.txt
  exit 0
fi
install -d -m 700 "$NMDIR"
# andere Profile fuer dieses Netz weg (z. B. mit altem Kennwort)
for f in "$NMDIR"/*.nmconnection; do
  [ -f "$f" ] || continue
  if grep -qx "ssid=$SSID" "$f"; then rm -f "$f"; fi
done
{
  echo "[connection]"; echo "id=davebox-wlan"; echo "type=wifi"; echo "autoconnect=true"
  echo "autoconnect-priority=10"; echo
  echo "[wifi]"; echo "mode=infrastructure"; echo "ssid=$SSID"
  # 2,4 GHz fest: 5-GHz-Radarkanaele (DFS) lehnt der Pi-Chip an vielen Routern ab
  echo "band=bg"; echo
  if [ -n "$PSK" ]; then echo "[wifi-security]"; echo "key-mgmt=wpa-psk"; echo "psk=$PSK"; echo; fi
  echo "[ipv4]"; echo "method=auto"; echo
  echo "[ipv6]"; echo "method=auto"
} > "$NMDIR/davebox-wlan.nmconnection"
chmod 600 "$NMDIR/davebox-wlan.nmconnection"
# WLAN sicher einschalten (Pi OS liefert es teils "aus")
install -d /var/lib/NetworkManager
printf '[main]\nNetworkingEnabled=true\nWirelessEnabled=true\nWWANEnabled=true\n' > /var/lib/NetworkManager/NetworkManager.state
for f in /var/lib/systemd/rfkill/*wlan*; do [ -e "$f" ] && echo 0 > "$f"; done
echo "WLAN \"$SSID\" eingetragen: $(date)" > $BOOT/davebox-wlan-ergebnis.txt
sync
