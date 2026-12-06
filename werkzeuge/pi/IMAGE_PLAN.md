# Plan für das erste SD-Image der Dave Box

Zusammengefasst aus der Durchsicht vom 06.12.2026 (vier Berichte: Server/Sprache/Updates, SSH/ScummVM, Bildschirm/Touch, KI/Tastatur).
Auf einem echten Pi wurde bisher **nichts** getestet. Das erste Image ist deshalb ein **Test-Image**: Es soll starten, per SSH erreichbar sein und Fehler zeigen.

**Umsetzung:** [`werkzeuge/pi/image/`](image/README.md). Die Box wird auf dem Pi eingerichtet, statt eine Image-Datei zu bauen: frisches Pi OS Lite (Trixie) mit dem Imager schreiben, dann `einrichten.sh`.

## Entscheidungen

| Frage | Entscheidung | Warum |
|---|---|---|
| Grundsystem | **Raspberry Pi OS Lite (64 bit) auf Trixie-Basis** | neueres wlroots, wlr-randr für die Drehung |
| Kiosk-Compositor | **labwc statt cage** | Pause, Tastatur im Spiel und das KI-Bild müssen DOSBox nach vorn holen bzw. minimieren. cage zeigt nur das neueste Fenster und kann das nicht. labwc ist der Standard-Compositor von Pi OS, kann `wlr-output-management` (Drehung mit wlr-randr), Touch einem Ausgang zuordnen (`mapToOutput`) und wird mit `wlrctl` gesteuert. Kiosk-Verhalten: keine Rahmen, Chromium im Vollbild, kein Panel. |
| Ton | pipewire + wireplumber in der Benutzersitzung | `wpctl` für die Lautstärke; Chromium, DOSBox und ScummVM spielen darüber |
| Start | Autologin von `dave` auf tty1 → labwc → Chromium `--kiosk` | logind-Sitzung, deshalb kein seatd nötig |
| Code im Image | git-Kopie von `https://github.com/ProD-byte/davebox` (main) | sonst funktionieren die Updates nicht |
| Daten | `/home/dave/davebox` (Spiele, Saves, Einstellungen, Schlüssel), getrennt vom Code | Updates überschreiben nichts; `dev/` vom PC kommt **nie** ins Image |

## Muss ins erste Image

1. **Bauskript** (`werkzeuge/pi/image/`): richtet ein frisches Pi OS Lite ein. Es läuft entweder im chroot (Image-Datei) oder beim ersten Start. Es ruft die vorhandenen Bausteine auf:
   - `pi_ssh_einrichten.sh`
   - `anzeige/installieren.sh` (vorher chroot-fest machen: `apt-get` raus, `daemon-reload` absichern)
   - `controller/installieren.sh`
2. **Pakete:**
   - Oberfläche: `labwc wlrctl wlr-randr chromium`
   - Ton: `pipewire wireplumber pipewire-pulse`
   - Netz: `network-manager bluez`
   - Werkzeuge: `git 7zip util-linux libinput-tools`
   - Python: `python3 python3-evdev python3-pil`
   - SSH: `openssh-server avahi-daemon`
   - Optional zur Diagnose: `evtest i2c-tools`
3. **DOSBox Staging für arm64**, selbst gebaut mit meson, **mit Webserver** (für „KI installiert“), SDL2 mit Dummy-Treiber. Es kommt nach `dosbox/linux/dosbox`, die Mapperdateien nach `resources/mapperfiles/xbox/`. Vorher prüfen, ob Trixie ein passendes Paket `dosbox-staging` hat.
4. **ScummVM:** fürs erste Image das Paket aus Trixie (Engines scumm, sword1/2, sky, queen, sci, agi, director, dazu MP3/FLAC/Vorbis). Die eigene Dave VM (Löwenzahn) kommt später, mit GPL-Quelltext.
5. **Benutzer und Rechte:**
   - Benutzer `dave` in den Gruppen `video render input audio`
   - udev-Regel `KERNEL=="uinput", GROUP="input", MODE="0660"`, dazu `uinput` in `/etc/modules-load.d`
   - eine sudoers-Datei, NOPASSWD nur für: `mkdir`/`mount`/`umount` (USB-Sticks), `systemctl reboot`, `systemctl poweroff` und `/usr/local/sbin/davebox-anzeige`
6. **Dienste:**
   - `davebox.service`: `server.py` als `dave`, `Restart=always`, Log ins journald
   - `davebox-anzeige.service`
   - ssh und avahi
7. **Kiosk-Start in labwc** (`~/.config/labwc/autostart`):
   - zuerst `anzeige-sitzung.sh` (Drehung, Touch)
   - dann `chromium --ozone-platform=wayland --kiosk --touch-events=enabled --autoplay-policy=no-user-gesture-required http://127.0.0.1:8642/`
   - `rc.xml` ohne Rahmen, DOSBox und ScummVM im Vollbild
8. **Python-Pakete für arm64** beim Bauen nach `/home/dave/davebox/pylibs`: `anthropic`. Optional `ctranslate2 sentencepiece` plus Übersetzer-Modelle (je etwa 157 MB, erst nach Rückfrage laden).
9. **pause.py und notausgang.py an labwc anpassen** (wlrctl: DOSBox nach vorn bzw. minimieren). Laut KI-Bericht ist wlrctl schon vorgesehen; unter labwc prüfen.

## Darf nach dem ersten Image kommen

- Dave VM (eigene ScummVM-Fassung) für arm64 mit GPL-Quelltext im Image
- Offline-Übersetzer fest im Image
- Bildschirm beim ersten Start wählen, wenn ein DSI-Panel nicht erkannt wird (Touch Display 2, Waveshare). Bis dahin per HDMI einrichten.
- `anzeige-sitzung.sh`: richtigen Ausgang wählen, wenn HDMI und DSI gleichzeitig angeschlossen sind
- Bildschirmfoto für die KI per `grim` statt Strg+F5 (geht ohne Fokus)
- Musik bei zu hoher Last auf dem Pi mit weniger Stimmen spielen

## Prüfliste für den ersten Pi-Start

1. Bootet bis zur Oberfläche, und `ssh davebox` klappt ohne Passwort
2. Ton: Menümusik, Lautstärke-Regler (wpctl)
3. Duke Nukem 2 (Shareware) hinzufügen und spielen; Notausgang, Pause, Weiterspielen
4. Gamepad: Belegung, X/Y vertauscht?, Select+X (Tastatur im Spiel), Gamepad als Maus
5. USB-Stick: erkennen, einbinden, Spiel davon hinzufügen
6. WLAN und Bluetooth über die Einstellungen
7. Bildschirm: HDMI, falls vorhanden DSI-Touch; Drehung um 90° (Bild und Finger gleich?), Kalibrierung
8. Update aus GitHub, Neustart und Ausschalten aus dem Menü
9. Last messen: Musik, Startprobe, Info-Fenster mit Video
10. ScummVM-Spiel (Freeware, z. B. Beneath a Steel Sky)
11. KI-Helfer / „KI installiert“ (nur mit einem Schlüssel des Nutzers, den er selbst einträgt)
