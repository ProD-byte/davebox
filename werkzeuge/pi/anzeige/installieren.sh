#!/bin/sh
# Dave Box: Bildschirm- und Touch-Einrichtung ins System bringen (beim Bau des SD-Images, als root).
#
#   sudo sh installieren.sh [BENUTZER]     (Standard: dave)
#
# - kopiert davebox_anzeige.py + displays.json nach /usr/local/lib/davebox-anzeige
# - Befehl /usr/local/sbin/davebox-anzeige (root-eigen, nicht beschreibbar fuer den Benutzer)
# - sudoers: der Dave-Box-Benutzer darf genau diesen Befehl ohne Passwort ausfuehren
# - systemd-Dienst davebox-anzeige.service: richtet beim Start einmal automatisch ein
#   (neu erkanntes Display -> Overlay setzen; wirkt dann ab dem naechsten Neustart)
set -eu
BENUTZER="${1:-dave}"
HIER="$(cd "$(dirname "$0")" && pwd)"
ZIEL=/usr/local/lib/davebox-anzeige

[ "$(id -u)" = 0 ] || { echo "Bitte mit sudo ausfuehren." >&2; exit 1; }

install -d -m 755 "$ZIEL" /etc/davebox
install -m 644 "$HIER/davebox_anzeige.py" "$HIER/displays.json" "$ZIEL/"
cat > /usr/local/sbin/davebox-anzeige <<EOS
#!/bin/sh
exec /usr/bin/python3 -I $ZIEL/davebox_anzeige.py "\$@"
EOS
chmod 755 /usr/local/sbin/davebox-anzeige

# Nur dieser eine Befehl, ohne Passwort
SUDO=/etc/sudoers.d/davebox-anzeige
echo "$BENUTZER ALL=(root) NOPASSWD: /usr/local/sbin/davebox-anzeige" > "$SUDO.neu"
chmod 440 "$SUDO.neu"
visudo -cf "$SUDO.neu" >/dev/null && mv "$SUDO.neu" "$SUDO"

# Werkzeuge fuer Drehung (Wayland/X11) und Touch-Diagnose
if command -v apt-get >/dev/null 2>&1; then
  apt-get install -y --no-install-recommends wlr-randr libinput-tools evtest i2c-tools >/dev/null || \
    echo "Hinweis: Zusatzpakete konnten nicht installiert werden (offline?)." >&2
fi

install -m 644 "$HIER/davebox-anzeige.service" /etc/systemd/system/
systemctl daemon-reload
systemctl enable davebox-anzeige.service >/dev/null

/usr/local/sbin/davebox-anzeige einrichten >/dev/null || true
echo "Bildschirm-Einrichtung installiert (Benutzer: $BENUTZER)."
echo "Kiosk-Start: vor Chromium  sh /etc/davebox/anzeige-sitzung.sh  aufrufen."
