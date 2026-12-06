# Dave Box auf eine SD-Karte bringen

Die Dave Box wird nicht als fertige Image-Datei gebaut, sondern **auf dem Pi selbst eingerichtet**.
Ein frisches Raspberry Pi OS wird per Skript zur Dave Box. Das hat drei Gründe:
- DOSBox Staging gibt es nicht fertig für arm64, es muss ohnehin auf einem arm64-System gebaut werden.
- Unter Windows braucht man so kein Linux-Werkzeug.
- Dieselbe Anleitung funktioniert für jede Box.

Später lässt sich eine fertig eingerichtete Karte als Image-Datei sichern und weitergeben.

## Ohne Imager-Einstellungen: firstrun.sh

Bei manchen Karten übernimmt Pi OS die Einstellungen aus dem Imager nicht (cloud-init). Dann:
1. Das Abbild ohne Anpassungen schreiben.
2. `firstrun.sh` auf die Bootpartition kopieren und `__SSH_KEY__` durch den öffentlichen Schlüssel ersetzen.
3. An `cmdline.txt` (eine Zeile) anhängen: `systemd.run=/boot/firmware/firstrun.sh systemd.run_success_action=reboot systemd.unit=kernel-command-line.target`
4. Optional `davebox-wlan.txt` mit `WLAN_NAME=` und `WLAN_PASSWORT=` auf die Bootpartition legen. Die Datei wird beim Start sofort gelöscht.

Beim ersten Start legt firstrun.sh den Benutzer `dave` an (nur SSH-Schlüssel) und setzt den Hostnamen `davebox`. Außerdem richtet es einen einmaligen Dienst ein, der nach dem Neustart `einrichten.sh` von GitHub holt und ausführt und danach neu startet. **Danach läuft alles ohne Zutun.**

## 1. Karte schreiben (Raspberry Pi Imager, am PC)

1. **Gerät:** Raspberry Pi 5 · **Betriebssystem:** *Raspberry Pi OS (other) → Raspberry Pi OS Lite (64-bit)* (Trixie) · **Speicher:** die SD-Karte
2. **Einstellungen anpassen** (Zahnrad / „Edit settings“):
   - Hostname: `davebox`
   - Benutzer: `dave`, das Passwort wählst du selbst
   - WLAN: Name und Passwort deines Netzes (oder später ein LAN-Kabel)
   - Gebietsschema: Europe/Berlin, Tastatur `de`
   - **Dienste → SSH aktivieren → „Nur Public-Key-Authentifizierung“** und den öffentlichen Schlüssel des PCs eintragen. Das ist der Inhalt von `%USERPROFILE%\.ssh\id_ed25519.pub`, er beginnt mit `ssh-ed25519`.
3. Schreiben, Karte in den Pi stecken, Bildschirm und Netz anschließen, einschalten. Der erste Start dauert 1–2 Minuten.

## 2. Einrichten (per SSH vom PC)

```
ssh dave@davebox.local
```
(Klappt `.local` nicht, nimm die IP-Adresse aus der FRITZ!Box.) Dann auf dem Pi:

```
curl -fsSL https://raw.githubusercontent.com/ProD-byte/davebox/main/werkzeuge/pi/image/einrichten.sh -o einrichten.sh
sudo bash einrichten.sh
```

Das dauert 20–40 Minuten. Am längsten dauert es, DOSBox Staging zu bauen. Am Ende zeigt das Skript eine Prüfliste mit „ok“ bzw. „FEHLT“. Danach:

```
sudo reboot
```

Nach dem Neustart meldet sich die Box selbst an, und die Dave-Box-Oberfläche erscheint im Vollbild.

## Was das Skript macht

| Schritt | Ergebnis |
|---|---|
| Pakete | labwc (Kiosk), Chromium, pipewire, NetworkManager, bluez, 7-Zip, git, python3-evdev/-pil, ScummVM |
| Code | `/opt/davebox` als git-Kopie von GitHub (`main`), gehört `dave`; Updates kommen dann über *Einstellungen → Updates* |
| Daten | `/home/dave/davebox` (Spiele, Spielstände, Einstellungen, Schlüssel), getrennt vom Code |
| Rechte | Gruppen `video render input audio …`; sudo ohne Passwort **nur** für USB-Sticks einbinden, Neustart, Ausschalten |
| Bausteine | SSH (nur Schlüssel), Gamepads (evdev, uinput, xpadneo), Bildschirm und Touch |
| DOSBox Staging 0.83.1 | aus dem Quelltext gebaut nach `/opt/davebox/dosbox/linux` (`dosbox_bauen.sh`) |
| KI-Helfer | Python-Paket `anthropic` nach `/home/dave/davebox/pylibs` |
| Start | Autologin auf tty1 → `labwc` → `labwc/autostart`: Drehung/Touch, Server als Benutzerdienst `davebox.service`, `kiosk.sh` (Chromium im Vollbild) |
| Demoszene | Die Demoszene-Klassiker werden einmal eingebunden |

Das Skript lässt sich beliebig oft starten, zum Beispiel nach einem Fehler oder um Bausteine zu erneuern. Das Log steht in `/var/log/davebox-einrichten.log`.

## Nachsehen, wenn etwas nicht geht

```
journalctl --user -u davebox -f        # Log des Dave-Box-Servers
cat ~/.cache/labwc.log                 # Log der Bildschirm-Sitzung
systemctl --user restart davebox       # Server neu starten (nur wenn kein Spiel läuft)
```
Zurück zur Konsole statt Oberfläche: Mit `Strg+Alt+F2` auf ein anderes Terminal wechseln.

## Warum labwc und nicht cage?

cage zeigt immer nur das zuletzt geöffnete Fenster. Die Dave Box muss aber DOSBox minimieren und wieder nach vorn holen können, für die Pause, die Tastatur im Spiel und „KI installiert“. labwc kann das (gesteuert mit `wlrctl`), außerdem den Bildschirm drehen (`wlr-randr`). Es ist auch der Standard-Compositor von Raspberry Pi OS.
