# Tasten des Miyoo Mini Plus

Gemessen am 12.12.2026 mit `tastentest` auf dem echten Gerät (OnionOS 4.3.1-1, Kern 4.9.84).
Alle Tasten kommen über **ein** Eingabegerät: `/dev/input/event0` („soc:gpio_keys“).
Die Grafik-SDL des Geräts (`/customer/lib/libSDL-1.2.so.0`, MI_GFX) meldet sie als Tastatur.

| Taste | SDL-Taste | SDL-Code | Linux-Code (`KEY_…`) |
|---|---|---|---|
| Hoch | SDLK_UP | 273 | 103 (UP) |
| Runter | SDLK_DOWN | 274 | 108 (DOWN) |
| Links | SDLK_LEFT | 276 | 105 (LEFT) |
| Rechts | SDLK_RIGHT | 275 | 106 (RIGHT) |
| A | SDLK_SPACE | 32 | 57 (SPACE) |
| B | SDLK_LCTRL | 306 | 29 (LEFTCTRL) |
| X | SDLK_LSHIFT | 304 | 42 (LEFTSHIFT) |
| Y | SDLK_LALT | 308 | 56 (LEFTALT) |
| L | SDLK_e | 101 | 18 (E) |
| L2 | SDLK_TAB | 9 | 15 (TAB) |
| R | SDLK_t | 116 | 20 (T) |
| R2 | SDLK_BACKSPACE | 8 | 14 (BACKSPACE) |
| Select | SDLK_RCTRL | 305 | 97 (RIGHTCTRL) |
| Start | SDLK_RETURN | 13 | 28 (ENTER) |
| Menü | SDLK_ESCAPE | 27 | 1 (ESC) |
| Lautstärke − | SDLK_RSUPER | 312 | 114 (VOLUMEDOWN) |
| Lautstärke + | SDLK_LSUPER | 311 | 115 (VOLUMEUP) |
| Power | SDLK_POWER | 320 | 116 (POWER) |

## Bildschirm
- Nur über die Geräte-SDL (MI_GFX, `/dev/mi_gfx`) zeichnen; die SDL aus der Toolchain nimmt fbcon und hängt.
- Eine Vollbild-App muss den Bildschirm-Terminal (VT) bekommen: unter Onion über `/tmp/cmd_to_run.sh`
  + MainUI beenden starten, nicht MainUI per SIGSTOP anhalten (dann hängt SDL in VT_WAITACTIVE).
- 640×480, 32 Bit, kein Doppelpuffer.

## Speicher
- 103 MB für Linux sichtbar; bei laufendem Onion-Menü ~12 MB frei (+ 128 MB Auslagerungsdatei `cachefile`).
