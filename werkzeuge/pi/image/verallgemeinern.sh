#!/bin/bash
# Dave Box – eine fertig eingerichtete Karte "wie neu" machen, bevor sie zum SD-Image wird.
#
# Auf der Bau-Karte (NIE auf der eigenen Entwicklungskarte!), als root:
#   sudo bash /opt/davebox/werkzeuge/pi/image/verallgemeinern.sh --wirklich
# Danach faehrt der Pi herunter; die Karte wird mit image-packen.sh zur .img.xz.
#
# Entfernt alles Persoenliche: WLAN-Profile (auch die Kopien von Imager/cloud-init/netplan),
# SSH-Schluessel und Host-Keys, Kennwort des Benutzers, KI-Zugaenge, Spiele und Daten, Protokolle,
# Verlauf, Browser-Daten, machine-id. Behalten wird alles Gebaute: Pakete, DOSBox Staging, Code,
# Python-Pakete (pylibs) und der Offline-Uebersetzer (uebersetzer).
# Beim ersten Start der neuen Karte: Dateisystem auf Kartengroesse, neue SSH-Host-Keys und
# machine-id, dann zeigt die Oberflaeche die Ersteinrichtung (Sprache, Netz, Herunterladen …).
set -u
[ "$(id -u)" -eq 0 ] || { echo "Bitte als root: sudo bash $0 --wirklich" >&2; exit 1; }
[ "${1:-}" = "--wirklich" ] || { echo "Loescht alle persoenlichen Daten dieser Karte. Zum Ausfuehren: $0 --wirklich" >&2; exit 1; }
BENUTZER="${DAVEBOX_BENUTZER:-dave}"
HEIM="$(getent passwd "$BENUTZER" | cut -d: -f6)"
UID_B="$(id -u "$BENUTZER")"
DATEN="$HEIM/davebox"
CODE=/opt/davebox
BOOT=/boot/firmware
say() { echo "=== [verallgemeinern] $*"; }

say "Dienste anhalten"
sudo -u "$BENUTZER" XDG_RUNTIME_DIR="/run/user/$UID_B" systemctl --user stop davebox.service davebox-fern-vnc.service davebox-fern-web.service 2>/dev/null
systemctl disable --now davebox-netzbericht.timer 2>/dev/null       # Diagnose schrieb SSIDs auf die Bootpartition
systemctl disable davebox-erststart.service 2>/dev/null

say "Code auf den Stand von GitHub (main), oeffentliche Adresse"
sudo -u "$BENUTZER" git -C "$CODE" remote set-url origin https://github.com/ProD-byte/davebox.git
sudo -u "$BENUTZER" git -C "$CODE" config core.fileMode false      # chmod +x aus einrichten.sh ist keine Aenderung
# Immer Zweig main (auch wenn die Bau-Karte mit DAVEBOX_ZWEIG=test eingerichtet wurde): fertige Boxen holen Updates von main
sudo -u "$BENUTZER" git -C "$CODE" fetch --quiet origin main \
  && sudo -u "$BENUTZER" git -C "$CODE" checkout --quiet -B main origin/main \
  && sudo -u "$BENUTZER" git -C "$CODE" branch --quiet --set-upstream-to=origin/main main \
  || echo "!!! Code nicht auf origin/main gestellt (lokale Aenderungen?) – bitte pruefen: git -C $CODE status"
echo "  Code: Zweig $(sudo -u "$BENUTZER" git -C "$CODE" rev-parse --abbrev-ref HEAD), $(sudo -u "$BENUTZER" git -C "$CODE" log -1 --format='%h %s')"
[ -z "$(sudo -u "$BENUTZER" git -C "$CODE" status --porcelain --untracked-files=no)" ] || echo "!!! $CODE hat lokale Aenderungen"

say "Daten leeren (pylibs und uebersetzer bleiben), Ersteinrichtung scharf schalten"
find "$DATEN" -mindepth 1 -maxdepth 1 ! -name pylibs ! -name uebersetzer -exec rm -rf {} +
printf '{"fertig": false}\n' > "$DATEN/ersteinrichtung.json"
chown -R "$BENUTZER:$BENUTZER" "$DATEN"

say "Netz: WLAN-Profile und alle Kopien von Kennwoertern weg, Funk an, Land DE"
rm -f /etc/NetworkManager/system-connections/*
rm -f /etc/netplan/*cloud-init* /etc/netplan/*wlan* 2>/dev/null
rm -f /run/NetworkManager/system-connections/* 2>/dev/null
rm -f $BOOT/user-data $BOOT/network-config $BOOT/meta-data $BOOT/custom.toml $BOOT/firstrun.sh \
      $BOOT/davebox-wlan*.txt $BOOT/davebox-netz*.txt $BOOT/*.log 2>/dev/null
install -d /etc/cloud && touch /etc/cloud/cloud-init.disabled     # sonst richtet cloud-init beim 1. Start neu ein
rm -rf /var/lib/cloud
/usr/local/sbin/davebox-netz-an vor 2>/dev/null
echo DE > /etc/davebox/wlan-land

say "SSH: Schluessel und Host-Keys weg, SSH nur noch mit Schluessel"
rm -rf "$HEIM/.ssh" /root/.ssh
rm -f /etc/ssh/ssh_host_*
# SSH bleibt an – fuer "Fernsteuern" (koppeln.py: die Windows-App koppelt sich nach Bestaetigung am
# Bildschirm und bekommt einen eingeschraenkten Schluessel, nur Port-Weiterleitung). Ohne Schluessel
# kommt niemand herein: keine Kennwoerter (dazu gesperrt), kein root. Weiterleitung bleibt erlaubt.
mkdir -p /etc/ssh/sshd_config.d
cat > /etc/ssh/sshd_config.d/01-davebox.conf <<'EOF'   # 01: die erste Angabe gilt
# Dave Box (SD-Image): nur Schluessel, kein Kennwort, kein root. Port-Weiterleitung bleibt erlaubt
# (Fernsteuern; was ein Schluessel darf, steht in authorized_keys). Erzeugt von verallgemeinern.sh.
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin no
EOF
rm -f /etc/ssh/sshd_config.d/rename_user.conf /etc/ssh/sshd_config.d/50-cloud-init.conf /etc/ssh/sshd_config.d/davebox.conf
install -d -m 700 -o "$BENUTZER" -g "$BENUTZER" "$HEIM/.ssh"
systemctl enable ssh.service 2>/dev/null
passwd -l "$BENUTZER" >/dev/null                                    # Kennwort aus dem Imager ungueltig machen
passwd -l root >/dev/null 2>&1

say "Zugaenge, Verlauf, Browser- und Programmdaten weg"
rm -rf "$HEIM/.git-credentials" "$HEIM/.config/anthropic" "$HEIM/.config/ant" "$HEIM/.ant" \
       "$HEIM/.config/davebox-chromium" "$HEIM/.local/share/cog" "$HEIM/.cache/"* \
       "$HEIM/.local/share/webkitgtk" "$HEIM/.local/share/wpe" "$HEIM/.bash_history" /root/.bash_history \
       "$HEIM/.lesshst" "$HEIM/.python_history" "$HEIM/.wget-hsts" "$HEIM/.local/state/wireplumber" 2>/dev/null
bluetoothctl -- devices 2>/dev/null | awk '{print $2}' | while read -r m; do bluetoothctl -- remove "$m" >/dev/null 2>&1; done
rm -rf /var/lib/bluetooth/*/* 2>/dev/null

say "Einmal-Dienst fuer den ersten Start der neuen Karte"
cat > /usr/local/sbin/davebox-image-erststart <<'SH'
#!/bin/bash
# Dave Box (SD-Image) – erster Start: Dateisystem auf Kartengroesse, neue SSH-Host-Keys.
set +e
ROOT="$(findmnt -no SOURCE /)"
DISK="/dev/$(lsblk -no PKNAME "$ROOT")"
NR="$(cat /sys/class/block/$(basename "$ROOT")/partition)"
growpart "$DISK" "$NR" && resize2fs "$ROOT"
ssh-keygen -A
systemctl disable davebox-image-erststart.service
SH
chmod 755 /usr/local/sbin/davebox-image-erststart
cat > /etc/systemd/system/davebox-image-erststart.service <<'UNIT'
[Unit]
Description=Dave Box (SD-Image): erster Start – Speicher vergroessern, Schluessel erzeugen
After=local-fs.target
Before=ssh.service
[Service]
Type=oneshot
ExecStart=/usr/local/sbin/davebox-image-erststart
[Install]
WantedBy=multi-user.target
UNIT
systemctl enable davebox-image-erststart.service >/dev/null 2>&1
command -v growpart >/dev/null || apt-get install -y --no-install-recommends cloud-guest-utils >/dev/null 2>&1 \
  || echo "!!! growpart fehlt (Paket cloud-guest-utils) – Dateisystem waechst sonst nicht mit"

say "Protokolle und Paket-Zwischenspeicher leeren"
apt-get clean
journalctl --rotate >/dev/null 2>&1; journalctl --vacuum-time=1s >/dev/null 2>&1
rm -rf /var/log/journal/*/* /var/log/*.log /var/log/*.gz /var/log/*.[0-9] /var/tmp/* /tmp/* 2>/dev/null
truncate -s 0 /var/log/wtmp /var/log/btmp /var/log/lastlog 2>/dev/null

say "machine-id leeren (wird beim ersten Start neu erzeugt)"
truncate -s 0 /etc/machine-id
rm -f /var/lib/dbus/machine-id && ln -s /etc/machine-id /var/lib/dbus/machine-id

say "Pruefung"
rest=0
for p in /etc/NetworkManager/system-connections "$HEIM/.ssh" "$DATEN/ki-zugang.json" "$DATEN/ki-openai.json" "$DATEN/ki-gemini.json"; do
  if [ -e "$p" ] && [ -n "$(ls -A "$p" 2>/dev/null)" ]; then echo "  NOCH DA: $p"; rest=1; fi
done
spur="$(grep -rIl "psk=" /etc/NetworkManager /etc/netplan $BOOT 2>/dev/null)"
[ -n "$spur" ] && { echo "$spur" | sed 's/^/  KENNWORT-SPUR: /'; rest=1; }
grep -qE '^\s*PasswordAuthentication\s+yes' /etc/ssh/sshd_config /etc/ssh/sshd_config.d/*.conf 2>/dev/null \
  && { echo "  SSH ERLAUBT KENNWOERTER – bitte pruefen"; rest=1; }
[ $rest = 0 ] && echo "  ok – keine persoenlichen Daten gefunden"
sync
if [ "${DAVEBOX_KEIN_AUS:-0}" != "1" ]; then say "Fahre herunter – Karte jetzt auslesen (image-packen.sh)"; poweroff; fi
