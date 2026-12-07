# Sitzungs-Dateien der Box auf den Stand des Repos bringen:
# labwc (Tastenkuerzel, Autostart, Umgebung) und die systemd-user-Dienste (Server, Fernbedienung).
# Wirkt beim naechsten Start der Sitzung -> nur dann "Neustart noetig", wenn sich etwas geaendert hat.
B="$NR_BENUTZER"
GEAENDERT=0
for f in rc.xml autostart environment; do
  datei "werkzeuge/pi/image/labwc/$f" "$NR_HEIM/.config/labwc/$f" 644 "$B"
done
SITZUNG=$GEAENDERT
GEAENDERT=0
datei werkzeuge/pi/image/davebox.service "$NR_HEIM/.config/systemd/user/davebox.service" 644 "$B"
for f in davebox-fern-vnc.service davebox-fern-web.service; do
  datei "werkzeuge/pi/image/fern/$f" "$NR_HEIM/.config/systemd/user/$f" 644 "$B"
done
if [ "$GEAENDERT" = 1 ]; then
  als_benutzer systemctl --user daemon-reload || true
  SITZUNG=1
fi
chown "$B:$B" "$NR_HEIM/.config" "$NR_HEIM/.config/labwc" "$NR_HEIM/.config/systemd" "$NR_HEIM/.config/systemd/user"
if [ "$SITZUNG" = 1 ]; then neustart_noetig; fi
