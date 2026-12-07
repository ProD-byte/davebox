# Dave Box als Windows-Programm

Der Pi bekommt die Dave Box über das SD-Image bzw. `werkzeuge/pi/image/einrichten.sh`.
Für Windows gibt es einen Installer.

## Bauen

```
python paket/windows/bauen.py
```

Braucht: Windows, Python 3.12 mit pip, Inno Setup 6, `dosbox/windows` (DOSBox Staging ≥ 0.83
mit Webserver), `scummvm/windows`, `7zip/windows`. Ergebnis: `../davebox-pakete/DaveBox-Setup-<datum>.exe`.

Das Skript holt das eingebettete Python 3.12 von python.org, legt anthropic, Pillow und certifi
als fertige Wheels hinein, kopiert Server, `web/` und die Programme und ruft Inno Setup auf.
`gemeinsam.py` bestimmt, was ins Paket darf: kein `dev/`, keine Spiele, keine Schlüssel, nichts
aus `werkzeuge/`. Eine Prüfung bricht ab, wenn Schlüssel oder Pfade mit dem eigenen Benutzernamen
im Paket landen würden.

## Was installiert wird

- Programm: `%LOCALAPPDATA%\Programs\DaveBox` (pro Benutzer, ohne Admin)
- Daten: `%LOCALAPPDATA%\DaveBox` (bleiben beim Deinstallieren erhalten)
- Startmenü: Ordner „Dave Box“ (Vollbild, im Fenster, Datenordner)

## Start

`davebox_start.py` startet den Server mit `DAVEBOX_DESKTOP=1` und zeigt die Oberfläche in Edge
(oder Chrome) im App-Vollbild mit eigenem Profil – wie Chromium im Kiosk auf dem Pi.
Fenster zu = Dave Box aus; „Dave Box beenden“ im Dave-Menü schließt das Fenster.
`--fenster` startet im Fenster. Logs: `server.log` und `start.log` im Datenordner.

Desktop-Modus im Server: Spiele laufen echt im Vollbild, die KI ist echt (keine Probe-Antworten),
Quellen sind der Downloads-Ordner und eingesteckte USB-Sticks/CDs. WLAN, Bluetooth, Bildschirm,
Fernwartung und Updates sind ausgeblendet (regelt Windows bzw. ein neuer Installer).
