#!/bin/bash
# Dave Box – SSH-Fernwartung einrichten (Raspberry Pi OS / Debian Bookworm, arm64)
#
# Laeuft als root, beliebig oft (idempotent). Baustein fuer den spaeteren Image-Bau.
#   sudo ./pi_ssh_einrichten.sh [benutzer]        (Standard: dave)
#
# Was passiert:
#   - openssh-server und avahi-daemon installieren und einschalten
#   - Anmeldung NUR mit Schluessel: keine Passwoerter, kein root-Login
#   - oeffentliche Schluessel aus pi/authorized_keys beim Dave-Box-Benutzer eintragen
#   - Hostname "davebox" setzen -> im Heimnetz als davebox.local erreichbar
#
# In pi/authorized_keys stehen ausschliesslich OEFFENTLICHE Schluessel (*.pub).
set -euo pipefail

BENUTZER="${1:-${DAVEBOX_BENUTZER:-dave}}"
HOSTNAME_NEU="davebox"
HIER="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCHLUESSEL="$HIER/pi/authorized_keys"

say() { echo "[ssh] $*"; }

[ "$(id -u)" -eq 0 ] || { echo "Bitte als root starten (sudo)." >&2; exit 1; }
id "$BENUTZER" >/dev/null 2>&1 || { echo "Benutzer '$BENUTZER' gibt es nicht." >&2; exit 1; }
# pi/authorized_keys ist persoenlich und steht NICHT im oeffentlichen Repo (Vorlage: authorized_keys.beispiel).
# Fehlt sie, wird SSH trotzdem abgesichert eingerichtet – anmelden kann sich dann aber noch niemand.
if [ ! -f "$SCHLUESSEL" ]; then
  echo "[ssh] Hinweis: $SCHLUESSEL fehlt – es wird kein Schluessel eingetragen (siehe authorized_keys.beispiel)." >&2
  SCHLUESSEL=/dev/null
fi
if grep -q "PRIVATE KEY" "$SCHLUESSEL"; then
  echo "FEHLER: $SCHLUESSEL enthaelt einen PRIVATEN Schluessel. Abbruch." >&2; exit 1
fi

# ---------------------------------------------------------------- Pakete
FEHLT=()
for p in openssh-server avahi-daemon; do
  dpkg -s "$p" >/dev/null 2>&1 || FEHLT+=("$p")
done
if [ ${#FEHLT[@]} -gt 0 ]; then
  say "installiere ${FEHLT[*]}"
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -qq
  apt-get install -y -qq "${FEHLT[@]}"
fi

# ---------------------------------------------------------------- sshd: nur Schluessel
# Drop-ins in sshd_config.d werden vor dem Rest gelesen; der erste Wert gewinnt.
install -d -m 755 /etc/ssh/sshd_config.d
cat > /etc/ssh/sshd_config.d/davebox.conf <<'EOF'
# Dave Box: Anmeldung nur mit Schluessel (eingerichtet von pi_ssh_einrichten.sh)
PubkeyAuthentication yes
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin no
PermitEmptyPasswords no
X11Forwarding no
EOF
chmod 644 /etc/ssh/sshd_config.d/davebox.conf
# Andere Drop-ins (z. B. 50-cloud-init.conf vom Imager) werden alphabetisch VOR
# davebox.conf gelesen und wuerden Passwoerter wieder erlauben – darum entschaerfen.
for f in /etc/ssh/sshd_config.d/*.conf; do
  [ "$f" = /etc/ssh/sshd_config.d/davebox.conf ] && continue
  [ -f "$f" ] || continue
  if grep -qiE '^\s*(PasswordAuthentication|KbdInteractiveAuthentication|PermitRootLogin)\s+yes' "$f"; then
    say "entschaerfe $f"
    sed -i -E 's/^\s*((PasswordAuthentication|KbdInteractiveAuthentication|PermitRootLogin)\s+yes)/# davebox: \1/I' "$f"
  fi
done
# Hauptdatei muss die Drop-ins einlesen (Bookworm tut das von Haus aus)
grep -qE '^\s*Include\s+/etc/ssh/sshd_config\.d/\*\.conf' /etc/ssh/sshd_config || \
  sed -i '1i Include /etc/ssh/sshd_config.d/*.conf' /etc/ssh/sshd_config
# Host-Schluessel erzeugen, falls (z. B. im frischen Image) noch keine da sind
ssh-keygen -A >/dev/null
sshd -t   # Konfiguration pruefen, bevor der Dienst neu startet

# ---------------------------------------------------------------- authorized_keys
HEIM="$(getent passwd "$BENUTZER" | cut -d: -f6)"
GRUPPE="$(id -gn "$BENUTZER")"
install -d -m 700 -o "$BENUTZER" -g "$GRUPPE" "$HEIM/.ssh"
ZIEL="$HEIM/.ssh/authorized_keys"
touch "$ZIEL"
NEU=0
while IFS= read -r zeile || [ -n "$zeile" ]; do
  zeile="${zeile%$'\r'}"                       # Windows-Zeilenenden
  case "$zeile" in ''|'#'*) continue ;; esac
  schluessel="$(echo "$zeile" | awk '{print $2}')"
  if ! grep -qF "$schluessel" "$ZIEL"; then
    echo "$zeile" >> "$ZIEL"; NEU=$((NEU + 1))
  fi
done < "$SCHLUESSEL"
chown "$BENUTZER:$GRUPPE" "$ZIEL"
chmod 600 "$ZIEL"
say "$NEU neue(r) Schluessel fuer $BENUTZER eingetragen ($(grep -c . "$ZIEL") insgesamt)"

# ---------------------------------------------------------------- Hostname + avahi
ALT="$(hostname)"
if [ "$ALT" != "$HOSTNAME_NEU" ]; then
  say "Hostname $ALT -> $HOSTNAME_NEU"
  echo "$HOSTNAME_NEU" > /etc/hostname
  hostnamectl set-hostname "$HOSTNAME_NEU" 2>/dev/null || hostname "$HOSTNAME_NEU"
fi
if grep -qE '^127\.0\.1\.1\s' /etc/hosts; then
  sed -i -E "s/^127\.0\.1\.1\s.*/127.0.1.1\t$HOSTNAME_NEU/" /etc/hosts
else
  printf '127.0.1.1\t%s\n' "$HOSTNAME_NEU" >> /etc/hosts
fi

# ---------------------------------------------------------------- Dienste
# Im Image-Bau (chroot) laeuft kein systemd: dann nur einschalten, nicht starten.
if [ -d /run/systemd/system ]; then
  systemctl enable --now ssh avahi-daemon
  systemctl restart ssh
  systemctl restart avahi-daemon || true
else
  systemctl enable ssh avahi-daemon
  say "(kein laufendes systemd – Dienste starten beim naechsten Booten)"
fi
# Raspberry Pi OS: Marker, damit sshswitch den Dienst nicht wieder abschaltet
[ -d /boot/firmware ] && touch /boot/firmware/ssh 2>/dev/null || true

say "fertig: ssh $BENUTZER@$HOSTNAME_NEU.local  (nur mit Schluessel)"
