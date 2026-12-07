#!/bin/bash
# Dave Box – Nachruesten einrichten (einmalig als root; einrichten.sh ruft das auf).
#   sudo bash /opt/davebox/werkzeuge/pi/nachruesten/installieren.sh [benutzer]
# Legt an: /usr/local/sbin/davebox-nachruesten (Starter, root), davebox-nachruesten.service,
# sudo-Regel: der Benutzer darf NUR diesen Dienst anstossen (keine Argumente, kein Skript aus /opt).
# Beliebig oft aufrufbar.
set -eu
[ "$(id -u)" = 0 ] || { echo "Bitte mit sudo starten." >&2; exit 1; }
HIER="$(cd "$(dirname "$0")" && pwd)"
BENUTZER="${1:-${DAVEBOX_BENUTZER:-dave}}"
SYSCTL="$(command -v systemctl)"

install -m 755 -o root -g root "$HIER/starter.sh" /usr/local/sbin/davebox-nachruesten
install -m 644 -o root -g root "$HIER/davebox-nachruesten.service" /etc/systemd/system/davebox-nachruesten.service
install -d -m 755 /var/lib/davebox-nachruesten /var/lib/davebox-nachruesten/erledigt

T="$(mktemp)"
cat > "$T" <<EOF
# Dave Box: Server darf das System-Nachruesten anstossen (nur genau dieser Befehl)
$BENUTZER ALL=(root) NOPASSWD: $SYSCTL start --no-block davebox-nachruesten.service
EOF
if visudo -cf "$T" >/dev/null; then
  install -m 440 -o root -g root "$T" /etc/sudoers.d/davebox-nachruesten
else
  echo "sudo-Regel fehlerhaft – nicht gesetzt." >&2
fi
rm -f "$T"

systemctl daemon-reload
systemctl enable davebox-nachruesten.service >/dev/null 2>&1
echo "Nachrüsten eingerichtet (Benutzer $BENUTZER)."
