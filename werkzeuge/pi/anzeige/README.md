# Dave Box – Bildschirm & Touch (Raspberry Pi 5)

Baustein für das spätere SD-Image (Raspberry Pi OS Bookworm arm64, KMS-Grafik).
Er erkennt den angeschlossenen Bildschirm und Touchscreen, setzt die nötigen Overlays
und richtet Drehung und Touch-Kalibrierung ein. In der Dave Box bedient man das unter
**Einstellungen → Bildschirm**.

| Datei | Zweck |
|---|---|
| `displays.json` | Displaydatenbank: Anschluss, Overlay, Touch-Controller/Treiber, Drehung, Hinweise, Quelle |
| `davebox_anzeige.py` | Erkennung + Einrichtung (nur Python-Standardbibliothek) |
| `installieren.sh` | Beim Image-Bau als root: Befehl `/usr/local/sbin/davebox-anzeige`, sudoers-Eintrag, Boot-Dienst |
| `davebox-anzeige.service` | richtet beim Start einmal automatisch ein |
| `testsystem_bauen.py` | baut ein nachgebautes Pi-Dateisystem für Tests und die Vorschau am PC |

## Unterstützte Displays

| Display | Anschluss | `config.txt` | Touch (Treiber) |
|---|---|---|---|
| Raspberry Pi Touch Display 1 (7″, 800×480) | DSI | wird an DISP1 automatisch erkannt; sonst `dtoverlay=vc4-kms-dsi-7inch[,dsi0]` | FT5406 (`edt_ft5x06`), I²C |
| Raspberry Pi Touch Display 2 (7″ / 5″, 720×1280 hochkant) | DSI | `dtoverlay=vc4-kms-dsi-ili9881-7inch[,dsi0]` bzw. `…-5inch` – **nicht** automatisch erkannt | GT911 (`goodix_ts`), I²C |
| Waveshare 5″ DSI (C) | DSI | `dtoverlay=vc4-kms-dsi-waveshare-panel,5_0_inch[,dsi0]` | GT911 / FT5x06 |
| Waveshare 7″ DSI (C) 1024×600 | DSI | `dtoverlay=vc4-kms-dsi-waveshare-panel,7_0_inchC[,dsi0]` | GT911 |
| Waveshare 7″ DSI 800×480 | DSI | wie Touch Display 1 | FT5x06 |
| Waveshare 10.1″ DSI (C) 1280×800 | DSI | `dtoverlay=vc4-kms-dsi-waveshare-panel,10_1_inch[,dsi0]` | GT911 / FT5x06 |
| Waveshare 7″ HDMI (C) 1024×600 | HDMI + USB | nichts (EDID); notfalls `video=HDMI-A-1:1024x600M@60` in `cmdline.txt` | USB, `hid_multitouch` (0eef:0005) |
| Waveshare 5″ HDMI (B) / 10.1″ HDMI | HDMI + USB | nichts | USB, `hid_multitouch` |
| HDMI-Monitor mit USB-Touch (ILITEK, eGalax/EETI, Goodix, FocalTech, Elo, 3M, GeneralTouch …) | HDMI + USB | nichts | USB, `hid_multitouch` (ältere resistive eGalax: `usbtouchscreen`) |
| Raspberry Pi Monitor 15,6″ | HDMI | nichts | kein Touch |
| 3,5″ SPI-Display (ILI9486 + XPT2046) | SPI | `dtoverlay=piscreen,…` | `ads7846` – **nicht empfohlen**, zu langsam für Spiele |

Waveshare hat bei den DSI-Displays mehrere Generationen; neuere „DSI-TOUCH“-Modelle nutzen
`vc4-kms-dsi-waveshare-panel-v2` mit eigenen Größennamen. Im Zweifel die Zeile von der
Wiki-Seite des genauen Modells übernehmen und in `displays.json` ergänzen.

**DISP0/DISP1:** Der Pi 5 hat zwei MIPI-Buchsen. Ohne Zusatz gilt DISP1; für DISP0 hängt
das Skript `,dsi0` an und schaltet `display_auto_detect` ab (wird beim Entfernen wieder eingeschaltet).

## Wie es arbeitet

1. **Erkennen** – `/sys/class/drm/card*-DSI-*/HDMI-A-*` (Status, Modi, EDID: Hersteller,
   Name, bevorzugter Modus), `/proc/bus/input/devices` (Touch = `INPUT_PROP_DIRECT` +
   `ABS_MT_POSITION_X/Y` bzw. `ABS_X/Y`+`BTN_TOUCH`), `/sys/bus/usb/devices` (Touch-Controller
   ohne geladenen Treiber). Treffer in `displays.json` werden nach Punkten sortiert.
   Ein DSI-Display, dessen Overlay fehlt, ist für Linux unsichtbar – deshalb kann man das
   Modell in den Einstellungen wählen (`--modell`).
2. **`config.txt`** – nur ein eigener Block
   `# >>> davebox-anzeige … # <<< davebox-anzeige` am Ende; vor jeder Änderung eine Kopie
   `config.txt.davebox-JJJJMMTT-hhmmss`. Gleicher Inhalt → keine Änderung (idempotent).
3. **Drehung** – einheitlich über den Compositor: `/etc/davebox/anzeige-sitzung.sh` ruft
   `wlr-randr --transform` (Wayland/labwc/cage) oder `xrandr --rotate` (X11) auf.
   **Der Kiosk-Start muss das Skript vor Chromium aufrufen.**
4. **Touch** – udev-Regel `/etc/udev/rules.d/99-davebox-touch.rules` setzt
   `LIBINPUT_CALIBRATION_MATRIX` für alle Touchscreens = Drehmatrix × Kalibrierung.
   Das wirkt für Chromium, DOSBox und ScummVM gleichermaßen (libinput unter Wayland und X11).
5. **Kalibrierung** – in der Oberfläche vier Kreuze antippen; die Seite berechnet eine
   affine Korrektur (kleinste Quadrate) im Bildschirmraum. Das Skript rechnet sie in den
   Rohraum des Panels um (`K' = R⁻¹·C·R·K`), damit sie beim späteren Drehen gültig bleibt.

Drehung, Kalibrierung und Overlays wirken nach einem Neustart der Dave Box
(die Seite bietet „Jetzt neu starten“ an).

Die Drehrichtung von `wlr-randr` und der libinput-Matrix ist auf echter Hardware noch
nicht geprüft. Falls Bild und Finger nach dem Drehen nicht zusammenpassen, gleicht die
Kalibrierung das aus – sie erfasst auch Spiegelung und Vertauschung.

## Befehle

```sh
sudo davebox-anzeige status                         # Erkennung + Zustand (JSON)
sudo davebox-anzeige einrichten                     # automatisch
sudo davebox-anzeige einrichten --modell rpi-touch-display-2-7 --port dsi1
sudo davebox-anzeige einrichten --trocken           # nur zeigen, wie config.txt würde
sudo davebox-anzeige drehen 90                      # 0|90|180|270, im Uhrzeigersinn
sudo davebox-anzeige kalibrieren "1.02 0 -0.01 0 0.98 0.01"
sudo davebox-anzeige kalibrieren --zuruecksetzen
davebox-anzeige modelle                             # Datenbank auflisten
```

Testen ohne Pi:

```sh
python testsystem_bauen.py D:/Projekte/_temp/anzeige-test
python davebox_anzeige.py --wurzel D:/Projekte/_temp/anzeige-test einrichten --port dsi0
```

## Touch in der Dave Box

- `web/touch.js`: Tippen = Klick, zweimal tippen = Doppelklick (Spiel starten, WLAN
  verbinden), **lange drücken = Kontextmenü** (statt Rechtsklick), waagerecht wischen =
  Seite blättern. Die Fenster lassen sich an der Titelleiste mit dem Finger ziehen.
- Bei Touch-Bedienung (`html.touch`) sind Schließen-Kreuz, Knöpfe und Listen größer und
  das „klebende“ Hover ist abgeschaltet. Zoomen per Geste ist gesperrt (Kiosk).
- **DOSBox Staging:** Ist ein Touchscreen da, schreibt der Server `mouse_capture=seamless`
  statt `onclick` – der Finger zeigt direkt auf die Stelle, die DOS-Maus folgt. SDL macht
  aus Touch Mausereignisse (Tippen = linke Taste). Spiele mit eigener, relativer
  Maussteuerung können ungenau sein; Rechtsklick gibt es dort nicht per Touch.
- **ScummVM:** Die SDL-Version setzt Touch ebenfalls in Mausklicks um (Finger = Zeiger).
  Für Rechtsklick/Menüs (z. B. Verben in Monkey Island) ist eine Maus oder das Gamepad
  bequemer.

## Für das Image (noch offen)

- `installieren.sh` im Image-Bau aufrufen (braucht `wlr-randr`, `libinput-tools`,
  `evtest`, `i2c-tools` aus den Raspberry-Pi-OS-Paketquellen).
- Im Kiosk-Start `sh /etc/davebox/anzeige-sitzung.sh` vor Chromium aufrufen.
- Bei zwei Bildschirmen mit Touch (z. B. DSI + HDMI) muss der Touch dem richtigen
  Ausgang zugeordnet werden (labwc: `<touch deviceName="…" mapToOutput="DSI-1"/>`) –
  das macht das Skript noch nicht.

## Quellen

- Touch Display 1: https://www.raspberrypi.com/documentation/accessories/display.html
- Touch Display 2: https://www.raspberrypi.com/documentation/accessories/touch-display-2.html
- Waveshare-Wiki (je Modell): https://www.waveshare.com/wiki/7inch_DSI_LCD_(C) u. a.
- libinput-Kalibrierung: https://wayland.freedesktop.org/libinput/doc/latest/absolute-axes.html
- Overlay-README: https://github.com/raspberrypi/linux/blob/rpi-6.6.y/arch/arm/boot/dts/overlays/README
