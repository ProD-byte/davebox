#!/bin/bash
# Dave Box - einmalige Ersteinrichtung beim ersten Start (laeuft als root, entfernt sich danach selbst).
# Legt den Benutzer an, stellt Netz/Sprache ein und richtet einen Dienst ein, der nach dem
# Neustart mit Internet die eigentliche Dave-Box-Einrichtung (einrichten.sh von GitHub) startet.
set +e
BOOT=/boot/firmware
LOG=$BOOT/firstrun.log
exec >"$LOG" 2>&1
echo "firstrun start: $(date)"

# Benutzer dave (ohne Passwort, Anmeldung nur mit SSH-Schluessel; sudo ohne Passwort)
if ! id dave >/dev/null 2>&1; then
  useradd -m -s /bin/bash -c "Dave Box" dave
fi
for g in sudo adm audio video plugdev input render users netdev dialout gpio bluetooth; do
  getent group "$g" >/dev/null && usermod -aG "$g" dave
done
passwd -l dave
echo "dave ALL=(ALL) NOPASSWD:ALL" > /etc/sudoers.d/010_dave-nopasswd
chmod 440 /etc/sudoers.d/010_dave-nopasswd

install -d -m 700 -o dave -g dave /home/dave/.ssh
cat > /home/dave/.ssh/authorized_keys <<'KEY'
__SSH_KEY__
KEY
chown dave:dave /home/dave/.ssh/authorized_keys
chmod 600 /home/dave/.ssh/authorized_keys

# Ersteinrichtungs-Assistent des Pi abschalten (es gibt jetzt einen Benutzer)
systemctl disable userconfig.service 2>/dev/null
rm -f /etc/ssh/sshd_config.d/rename_user.conf

# Hostname
echo davebox > /etc/hostname
sed -i 's/127\.0\.1\.1.*/127.0.1.1\tdavebox/' /etc/hosts
grep -q davebox /etc/hosts || echo -e "127.0.1.1\tdavebox" >> /etc/hosts

# Zeitzone, Tastatur
ln -sf /usr/share/zoneinfo/Europe/Berlin /etc/localtime
echo Europe/Berlin > /etc/timezone
cat > /etc/default/keyboard <<'KBD'
XKBMODEL="pc105"
XKBLAYOUT="de"
XKBVARIANT=""
XKBOPTIONS=""
BACKSPACE="guess"
KBD

# WLAN: Zugangsdaten nur, wenn der Nutzer sie selbst in davebox-wlan.txt eingetragen hat
WLANDATEI=$BOOT/davebox-wlan.txt
if [ -f "$WLANDATEI" ]; then
  SSID="$(sed -n 's/^WLAN_NAME=//p' "$WLANDATEI" | tr -d '\r' | head -1)"
  PSK="$(sed -n 's/^WLAN_PASSWORT=//p' "$WLANDATEI" | tr -d '\r' | head -1)"
  if [ -n "$SSID" ] && [ -n "$PSK" ]; then
    install -d -m 700 /etc/NetworkManager/system-connections
    cat > /etc/NetworkManager/system-connections/davebox-wlan.nmconnection <<NM
[connection]
id=davebox-wlan
type=wifi
autoconnect=true

[wifi]
mode=infrastructure
ssid=$SSID
# 2,4 GHz fest: 5-GHz-Radarkanaele (DFS) lehnt der Pi-Chip an vielen Routern ab
band=bg

[wifi-security]
key-mgmt=wpa-psk
psk=$PSK

[ipv4]
method=auto

[ipv6]
method=auto
NM
    chmod 600 /etc/NetworkManager/system-connections/davebox-wlan.nmconnection
    echo "WLAN eingetragen: $SSID"
  else
    echo "WLAN: davebox-wlan.txt nicht ausgefuellt - nur LAN-Kabel"
  fi
  # Datei mit Passwort sofort wieder loeschen (liegt auf der FAT-Partition)
  shred -u "$WLANDATEI" 2>/dev/null || rm -f "$WLANDATEI"
fi
# WLAN einschalten: Pi OS liefert NetworkManager mit "WLAN aus" aus und stellt die rfkill-Sperre wieder her
install -d /var/lib/NetworkManager
printf '[main]
NetworkingEnabled=true
WirelessEnabled=true
WWANEnabled=true
' > /var/lib/NetworkManager/NetworkManager.state
for f in /var/lib/systemd/rfkill/*wlan*; do [ -e "$f" ] && echo 0 > "$f"; done
grep -q "cfg80211.ieee80211_regdom" $BOOT/cmdline.txt || sed -i 's/$/ cfg80211.ieee80211_regdom=DE/' $BOOT/cmdline.txt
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
systemctl enable davebox-wlan-an.service

# SSH dauerhaft an
systemctl enable ssh

# Dave-Box-Einrichtung beim naechsten Start (mit Internet), einmalig; Log: /var/log/davebox-einrichten.log
cat > /etc/systemd/system/davebox-erststart.service <<'UNIT'
[Unit]
Description=Dave Box: Einrichtung von GitHub (einmalig)
Wants=network-online.target
After=network-online.target time-sync.target
ConditionPathExists=!/var/lib/davebox-eingerichtet

[Service]
Type=oneshot
TimeoutStartSec=infinity
ExecStart=/bin/bash -c 'for i in $(seq 1 60); do curl -fsSL https://raw.githubusercontent.com/ProD-byte/davebox/main/werkzeuge/pi/image/einrichten.sh -o /root/einrichten.sh && break; sleep 10; done; bash /root/einrichten.sh && touch /var/lib/davebox-eingerichtet && systemctl disable davebox-erststart.service && systemctl reboot'

[Install]
WantedBy=multi-user.target
UNIT
systemctl enable systemd-time-wait-sync.service
systemctl enable davebox-erststart.service

# Sich selbst aus der Kernel-Kommandozeile entfernen
sed -i 's| systemd.run=[^ ]*||; s| systemd.run_success_action=[^ ]*||; s| systemd.unit=kernel-command-line.target||' $BOOT/cmdline.txt
rm -f $BOOT/firstrun.sh
echo "firstrun fertig: $(date)"
sync
exit 0
