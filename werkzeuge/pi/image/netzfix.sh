#!/bin/bash
# Dave Box - WLAN reparieren und Diagnose einrichten (einmalig per systemd.run, entfernt sich danach selbst).
# - schreibt auf, was beim letzten Start mit dem WLAN passiert ist (davebox-netz-vorher.txt)
# - hebt die WLAN-Sperre dauerhaft auf (gespeicherter rfkill-Zustand), Land DE
# - schreibt ab jetzt bei jedem Start ~90 s nach dem Hochfahren davebox-netz.txt auf die Bootpartition
# - groessere Konsolenschrift fuer kleine Bildschirme
set +e
BOOT=/boot/firmware
LOG=$BOOT/netzfix.log
exec >"$LOG" 2>&1
echo "netzfix start: $(date)"; sync

V=$BOOT/davebox-netz-vorher.txt
{
  echo "== letzter Start: NetworkManager / wpa_supplicant / rfkill"
  timeout 20 journalctl -b -1 --no-pager -u NetworkManager -u wpa_supplicant -u systemd-rfkill -u davebox-wlan-an 2>&1 | tail -n 150
  echo "== letzter Start: Kernel WLAN"
  timeout 20 journalctl -b -1 --no-pager -k 2>&1 | grep -i -E "brcmf|wlan|cfg80211|regdom" | tail -n 40
  echo "== gespeicherter rfkill-Zustand"
  for f in /var/lib/systemd/rfkill/*; do echo "$f: $(cat "$f")"; done
  echo "== NM-Verbindungen"
  ls -la /etc/NetworkManager/system-connections/
  echo "== journald Speicher"; ls -d /var/log/journal 2>&1
} > "$V" 2>&1
sync; echo "Bericht vorher geschrieben"; sync

# WLAN-Sperre dauerhaft aufheben: gespeicherte Zustaende auf 0 (= frei)
for f in /var/lib/systemd/rfkill/*wlan*; do [ -e "$f" ] && echo 0 > "$f"; done
# Land fuer WLAN im Kernel (Kommandozeile) und fuer raspi-config
grep -q "cfg80211.ieee80211_regdom" $BOOT/cmdline.txt || sed -i 's/$/ cfg80211.ieee80211_regdom=DE/' $BOOT/cmdline.txt
# (kein raspi-config: haengt in dieser fruehen Startphase)
echo 'WLAN-Sperre aufgehoben, Land DE'; sync

# Journal dauerhaft speichern (fuer spaetere Fehlersuche)
mkdir -p /var/log/journal

# Netz-Bericht bei jedem Start
cat > /usr/local/sbin/davebox-netzbericht <<'SH'
#!/bin/bash
B=/boot/firmware/davebox-netz.txt
{
  echo "Stand: $(date)"
  echo "== rfkill"; rfkill list
  echo "== nmcli"; nmcli -f DEVICE,TYPE,STATE,CONNECTION device; nmcli -t -f NAME,DEVICE connection show --active
  echo "== Adressen"; ip -br addr
  echo "== Land"; iw reg get 2>&1 | head -3
  echo "== WLANs in Reichweite"; nmcli -f SSID,CHAN,SIGNAL,SECURITY device wifi list 2>&1 | head -15
  echo "== NetworkManager (letzte Zeilen)"; journalctl -b --no-pager -u NetworkManager 2>&1 | tail -n 40
  echo "== Dave-Box-Einrichtung"; systemctl status davebox-erststart --no-pager 2>&1 | head -8; tail -n 15 /var/log/davebox-einrichten.log 2>/dev/null
} > "$B" 2>&1
sync
SH
chmod 755 /usr/local/sbin/davebox-netzbericht
cat > /etc/systemd/system/davebox-netzbericht.service <<'UNIT'
[Unit]
Description=Dave Box: Netz-Bericht auf die Bootpartition
[Service]
Type=oneshot
ExecStart=/usr/local/sbin/davebox-netzbericht
UNIT
cat > /etc/systemd/system/davebox-netzbericht.timer <<'UNIT'
[Unit]
Description=Dave Box: Netz-Bericht 90 s nach dem Start und dann alle 5 Minuten
[Timer]
OnBootSec=90
OnUnitActiveSec=300
[Install]
WantedBy=timers.target
UNIT
timeout 20 systemctl enable davebox-netzbericht.timer; sync

# grosse Konsolenschrift (kleiner Bildschirm)
if [ -f /etc/default/console-setup ]; then
  sed -i 's/^FONTFACE=.*/FONTFACE="Terminus"/; s/^FONTSIZE=.*/FONTSIZE="16x32"/' /etc/default/console-setup
fi

sed -i 's| systemd.run=[^ ]*||; s| systemd.run_success_action=[^ ]*||; s| systemd.unit=kernel-command-line.target||' $BOOT/cmdline.txt
rm -f $BOOT/netzfix.sh
echo "netzfix fertig: $(date)"
sync
exit 0
