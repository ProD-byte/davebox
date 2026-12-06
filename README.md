# Dave Box

Eine eigene Spielkonsolen-Oberfläche für DOS-Klassiker – mausbedienbar wie ein Desktop, mit Gamepad, Touch und Röhren-Look. Läuft als eigenes SD-Karten-Image auf dem Raspberry Pi 5 und startet die Spiele in DOSBox Staging bzw. ScummVM. Deutsch und Englisch.

- Spiele hinzufügen ohne Gefummel: ZIP, Ordner, ISO/CUE/BIN, Disketten-Abbilder – die Box findet Start, Setup und CDs selbst
- echte Cover, Originalnamen und eine „Rückseite der Packung“ mit Beschreibung (LaunchBox, Wikipedia)
- Pause mit Handbuch, Gamepad als Maus, LAN-Party und Freunde-Netz
- Updates direkt aus diesem Repo (Einstellungen → Updates)

## Aufbau

- `server.py` – Python-Server (nur Standardbibliothek) mit API: startet Spiele, Downloads, Cover, Spielinfos, Updates
- `assistent.py` – erkennt Spiele beim Hinzufügen
- `web/` – Oberfläche (HTML/JS/CSS); `web/i18n.js` + `web/sprachen/` – Sprachen
- `werkzeuge/` – Hilfsskripte, `werkzeuge/pi/` – Einrichtung auf dem Pi (Anzeige, Controller, SSH, Updates)

Am PC ausprobieren (Attrappen-Modus, ohne echten Emulator): `python server.py --port 8642` → http://127.0.0.1:8642/

Nicht im Repo (kommen beim Image-Bau dazu): `dosbox/` (DOSBox Staging), `scummvm/` (eigener ScummVM-Fork „Dave VM“), `7zip/`, Testdaten `dev/`.

## Mitmachen

Neue deutsche Oberflächentexte auch ins Wörterbuch `web/sprachen/teile/` eintragen und `python werkzeuge/sprachen_zusammenfuegen.py` ausführen. Weitere Sprachen: eine neue Datei `web/sprachen/teile/<code>-*.json` anlegen.

## Spiele und Rechte

Die Dave Box enthält keine Spiele. Kopien von Originalspielen ohne Lizenz sind illegal – bitte nur eigene Spiele, Shareware, Freeware oder freigegebene Titel verwenden.

## Lizenz

GNU General Public License v3.0 – siehe [LICENSE](LICENSE). Mitgelieferte Schrift „Permanent Marker“: Apache License 2.0 (`web/fonts/`). DOSBox Staging und ScummVM stehen unter der GPL; ihr Quelltext liegt dem Image bei.
