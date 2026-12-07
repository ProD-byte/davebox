# Dave Box

Eine eigene Spielkonsolen-Oberfläche für DOS-Klassiker – mausbedienbar wie ein Desktop, mit Gamepad, Touch und Röhren-Look. Läuft als eigenes SD-Karten-Image auf dem Raspberry Pi 5 und startet die Spiele in DOSBox Staging bzw. ScummVM. Deutsch und Englisch.

- Spiele hinzufügen ohne Gefummel: ZIP, Ordner, ISO/CUE/BIN, Disketten-Abbilder – die Box findet Start, Setup und CDs selbst
- echte Cover, Originalnamen und eine „Rückseite der Packung“ mit Beschreibung (LaunchBox, Wikipedia)
- Pause mit Handbuch, Gamepad als Maus, LAN-Party und Freunde-Netz
- Updates direkt aus diesem Repo (Einstellungen → Updates), erst über einen Test-Kanal, Systemteile werden nachgerüstet

## Aufbau

- `server.py` – Python-Server (nur Standardbibliothek) mit API: startet Spiele, Downloads, Cover, Spielinfos, Updates
- `assistent.py` – erkennt Spiele beim Hinzufügen
- `web/` – Oberfläche (HTML/JS/CSS); `web/i18n.js` + `web/sprachen/` – Sprachen
- `werkzeuge/` – Hilfsskripte, `werkzeuge/pi/` – Einrichtung auf dem Pi (Anzeige, Controller, SSH, Updates)

Am PC ausprobieren (Attrappen-Modus, ohne echten Emulator): `python server.py --port 8642` → http://127.0.0.1:8642/

Nicht im Repo (kommen beim Image-Bau dazu): `dosbox/` (DOSBox Staging), `scummvm/` (eigener ScummVM-Fork „Dave VM“), `7zip/`, Testdaten `dev/`.

## Mitmachen

Neue oder geänderte Funktionen in `ki_wissen.md` kurz beschreiben – daraus weiß der KI-Assistent (Knopf „KI“ in der Leiste), wie die Box funktioniert; die Commit-Titel der letzten Updates bekommt er automatisch dazu. Neue Aktionen, die die KI ausführen darf, stehen fest in `ki_chat.py` (`AKTIONEN`) und `web/ki_chat.js` (`kiAktion`).

Neue deutsche Oberflächentexte auch ins Wörterbuch `web/sprachen/teile/` eintragen und `python werkzeuge/sprachen_zusammenfuegen.py` ausführen. Weitere Sprachen: eine neue Datei `web/sprachen/teile/<code>-*.json` anlegen.

## Updates

Jede Box ist ein Git-Klon dieses Repos unter `/opt/davebox`. Einstellungen → Updates holt den neuen Stand
(`git` nur vorwärts), danach startet der Server neu. Die Box sieht alle 6 Stunden selbst nach und zeigt Neues nur
mit einem kleinen Punkt am Dave-Knopf an, nie mit einem Fenster; nach dem Öffnen von „Updates“ ist er weg.

### Kanäle: erst testen, dann für alle

| Kanal | Zweig | wer |
|---|---|---|
| Stabil | `main` | alle Boxen (Standard) |
| Test | `test` | die Box des Entwicklers |

Niemals direkt nach `main` pushen: alles geht erst nach `test`, läuft auf dem echten Pi und wird dann freigegeben.

1. Die eigene Box einmal auf „Test“ stellen: Einstellungen → Updates → Update-Kanal → *Test (Entwickler)*
   (oder auf der Box: `echo test > ~/davebox/update-kanal`).
2. Committen, dann `python werkzeuge/update_kanal.py test`. Das schiebt `HEAD` nach `test`, die Test-Box
   holt das Update und wartet, bis das Nachrüsten (unten) durch ist, und meldet das Ergebnis.
3. Auf der Box ausprobieren (auch Fehlerfälle). Klappt etwas nicht: beheben, wieder Schritt 2.
   `test` darf dabei auch neu geschrieben werden; die Test-Box springt dann auf den neuen Stand.
4. `python werkzeuge/update_kanal.py freigeben` prüft, ob die Box genau den Stand von `test` hat und das
   Nachrüsten fehlerfrei war, fragt nach und schiebt `test` nach `main` (nur vorwärts, nie `--force`).
   Ab dann bekommen alle Boxen das Update.

`python werkzeuge/update_kanal.py status` zeigt, was auf `test` wartet und wie es auf der Box aussieht.
Eine Box auf „Stabil“, die schon einen neueren Test-Stand hat, bleibt dabei, bis er freigegeben ist.

### Versionen

Die erste Veröffentlichung ist **Dave Box 1.0.00 Beta**, vorher gibt es keine Nummer. Danach wird weitergezählt:
kleine Updates hinten (`1.0.01`), größere in der Mitte (`1.1.00`), sehr große vorne (`2.0.00`).
Die Nummer steht in der Datei `VERSION` im Repo (eine Zeile, z. B. `1.0.00 Beta`) und wird zusammen mit der
Änderung auf `test` erhöht. `update_kanal.py freigeben` setzt dann den Release-Tag (`v1.0.00-beta`). Image-Name,
Windows-Installer und Einstellungen → Updates lesen die Nummer aus `VERSION`.

### Systemänderungen nachrüsten

Was nicht Python/Web-Code ist (neue Pakete, systemd-Dienste, sudo/polkit-Regeln, labwc-Konfiguration,
Bibliotheken), kommt per `git` nicht an. Dafür gibt es nummerierte Schritte in
`werkzeuge/pi/nachruesten/schritte/NNNN-name.sh`:

- Der root-Dienst `davebox-nachruesten.service` führt jeden Schritt **einmal** aus, der Reihe nach, und merkt sich
  erledigte in `/var/lib/davebox-nachruesten/erledigt/`. Er läuft nach jedem Update und bei jedem Start; die Box
  bleibt dabei ganz normal benutzbar.
- **Idempotent schreiben:** Bricht der Strom mittendrin ab, läuft der Schritt beim nächsten Start noch einmal von
  vorn (ein unterbrochenes `dpkg` wird vorher repariert).
- Schlägt ein Schritt fehl, stoppt die Reihe. Die Box zeigt den Fehler unter Updates (Punkt am Dave-Knopf) und
  versucht es beim nächsten Start oder per „Nochmal versuchen“ wieder. Ohne Internet wartet sie und holt es nach.
- Hilfen (`hilfen.sh`): `pakete a b` installiert Fehlendes, `datei <im Repo> <Ziel> [modus] [besitzer]` kopiert nur
  bei Änderung (setzt `GEAENDERT=1`), `sudo_regel`, `als_benutzer`, `neustart_noetig` (die Box zeigt dann
  „Neustart nötig“ und startet nie von selbst neu). Dateien immer aus `$NR_BAUM` nehmen, nie aus `/opt/davebox`.
- Neue Boxen: `einrichten.sh` richtet das Nachrüsten ein und lässt es einmal laufen. Eine Systemänderung gehört
  deshalb als Schritt nach `nachruesten/schritte/`; `einrichten.sh` braucht sie nur, wenn sie schon vor dem ersten
  Start da sein muss.
- Sicherheit: Der Server (Benutzer `dave`) darf per sudo nur `systemctl start --no-block davebox-nachruesten.service`.
  Der Dienst führt nichts aus `/opt/davebox` aus (das gehört `dave`). Er liest nur die Commit-Kennung und nimmt die
  Schritte aus einer root-eigenen Kopie des GitHub-Repos. Ein Commit, den es auf GitHub nicht gibt, läuft nie als root.
- Von Hand: `sudo systemctl start davebox-nachruesten`, Protokoll `journalctl -u davebox-nachruesten` bzw.
  `/var/lib/davebox-nachruesten/protokoll.log`. Eine ältere Box ohne Nachrüsten einmal einrichten:
  `sudo bash /opt/davebox/werkzeuge/pi/nachruesten/installieren.sh`.

## Spiele und Rechte

Die Dave Box enthält keine Spiele. Kopien von Originalspielen ohne Lizenz sind illegal – bitte nur eigene Spiele, Shareware, Freeware oder freigegebene Titel verwenden.

## Lizenz

GNU General Public License v3.0 – siehe [LICENSE](LICENSE). Mitgelieferte Schrift „Permanent Marker“: Apache License 2.0 (`web/fonts/`). DOSBox Staging und ScummVM stehen unter der GPL; ihr Quelltext liegt dem Image bei.
