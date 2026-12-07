#!/bin/bash
# Dave Box – Netz (LAN und WLAN) unter allen Umstaenden einschalten.
# Installiert als /usr/local/sbin/davebox-netz-an (root), aufgerufen von:
#   davebox-netz-vor.service   "vor"   – vor NetworkManager: gespeicherte Sperren aufheben
#   davebox-wlan-an.service    "nach"  – nach NetworkManager: Funk an, Land setzen, LAN verbinden
#   der Ersteinrichtung        "nach"  – per sudo-Regel (einrichten.sh), falls das WLAN aus ist
# Pi OS liefert NetworkManager mit "WLAN aus" aus (bis ein Land gesetzt ist) und stellt die
# rfkill-Sperre bei jedem Start wieder her. Beides wird hier jedes Mal aufgehoben.
set -u
LAND="$(tr -cd 'A-Z' < /etc/davebox/wlan-land 2>/dev/null | head -c 2)"
[ ${#LAND} -eq 2 ] || LAND=DE

case "${1:-nach}" in
  vor)
    install -d /var/lib/NetworkManager
    printf '[main]\nNetworkingEnabled=true\nWirelessEnabled=true\nWWANEnabled=true\n' > /var/lib/NetworkManager/NetworkManager.state
    for f in /var/lib/systemd/rfkill/*wlan* /var/lib/systemd/rfkill/*bluetooth*; do
      [ -e "$f" ] && echo 0 > "$f"
    done
    # NetworkManager soll LAN-Anschluesse ohne Profil selbst verbinden ("Kabelgebundene Verbindung 1")
    rm -f /etc/NetworkManager/conf.d/*no-auto-default* 2>/dev/null
    exit 0
    ;;
  nach)
    /usr/sbin/rfkill unblock wifi 2>/dev/null
    /usr/sbin/rfkill unblock bluetooth 2>/dev/null
    /usr/sbin/iw reg set "$LAND" 2>/dev/null
    /usr/bin/nmcli networking on 2>/dev/null
    /usr/bin/nmcli radio wifi on 2>/dev/null
    # LAN: steckt ein Kabel, ist aber nicht verbunden (z. B. Profil auf "manuell"), dann verbinden
    for i in 1 2 3 4 5 6 7 8 9 10; do
      /usr/bin/nmcli -t -f DEVICE,TYPE,STATE device 2>/dev/null | grep -q ':ethernet:' && break
      sleep 1
    done
    /usr/bin/nmcli -t -f DEVICE,TYPE,STATE device 2>/dev/null | while IFS=: read -r dev typ zustand; do
      if [ "$typ" = ethernet ] && [ "$zustand" = disconnected ] && [ "$(cat /sys/class/net/"$dev"/carrier 2>/dev/null)" = 1 ]; then
        /usr/bin/nmcli device set "$dev" autoconnect yes 2>/dev/null
        /usr/bin/nmcli device connect "$dev" 2>/dev/null
      fi
    done
    exit 0
    ;;
  *)
    echo "Aufruf: $0 vor|nach" >&2; exit 2 ;;
esac
