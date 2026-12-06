#!/bin/bash
# Dave Box - WLAN dauerhaft einschalten (einmalig per systemd.run, entfernt sich danach selbst).
# Pi OS liefert NetworkManager mit "WLAN aus" in seiner Zustandsdatei aus (bis ein Land gesetzt
# ist) und stellt ausserdem die rfkill-Sperre wieder her. Beides wird hier auf "an" gesetzt, und
# ein Dienst schaltet das WLAN bei jedem Start ein, nachdem NetworkManager laeuft.
set +e
BOOT=/boot/firmware
LOG=$BOOT/wlanfix.log
exec >"$LOG" 2>&1
echo "wlanfix start: $(date)"; sync

# 1. NetworkManager-Zustand: WLAN an
install -d /var/lib/NetworkManager
cat > /var/lib/NetworkManager/NetworkManager.state <<'EOF'
[main]
NetworkingEnabled=true
WirelessEnabled=true
WWANEnabled=true
EOF
echo "NetworkManager.state: WLAN an"

# 2. gespeicherte rfkill-Sperre aufheben
for f in /var/lib/systemd/rfkill/*wlan*; do [ -e "$f" ] && echo 0 > "$f" && echo "rfkill frei: $f"; done

# 3. bei jedem Start: nach NetworkManager WLAN einschalten
cat > /etc/systemd/system/davebox-wlan-an.service <<'UNIT'
[Unit]
Description=Dave Box: WLAN einschalten (Land DE)
After=NetworkManager.service
Wants=NetworkManager.service
[Service]
Type=oneshot
ExecStart=-/usr/sbin/rfkill unblock wifi
ExecStart=-/usr/sbin/iw reg set DE
ExecStart=-/usr/bin/nmcli radio wifi on
[Install]
WantedBy=multi-user.target
UNIT
timeout 20 systemctl enable davebox-wlan-an.service
echo "Dienst davebox-wlan-an: nach NetworkManager"; sync

sed -i 's| systemd.run=[^ ]*||; s| systemd.run_success_action=[^ ]*||; s| systemd.unit=kernel-command-line.target||' $BOOT/cmdline.txt
rm -f $BOOT/wlanfix.sh
echo "wlanfix fertig: $(date)"
sync
exit 0
