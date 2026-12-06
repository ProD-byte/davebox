# Gamepads in der Dave Box

Xbox-, PlayStation- und andere Controller werden von selbst erkannt – per USB-Kabel
sofort, per Bluetooth nach einmaligem Koppeln (Einstellungen → Bluetooth).

| Controller | USB | Bluetooth | Treiber |
|---|---|---|---|
| Xbox 360 / One / Series | ja | ja | `xpad` (USB), `xpadneo` (Bluetooth, wird hier installiert) |
| PlayStation 4 (DualShock 4) | ja | ja | `hid-playstation` (im Kernel) |
| PlayStation 5 (DualSense) | ja | ja | `hid-playstation` (im Kernel) |
| 8BitDo, Switch Pro, übliche USB-Pads | ja | meist | `hid-generic`, `hid-nintendo` |

## Belegung

**Im Menü der Dave Box:** Steuerkreuz/Stick wählen, A öffnet die Info zum Spiel
(„Rückseite der Packung“), **Start startet das Spiel**, B zurück, LB/RB blättern,
Select öffnet das Dave-Menü.

**In Spielen:**
- DOS-Spiele mit Tastatur/Joystick: der Controller ist der DOS-Joystick (`joysticktype=auto`).
- DOS- und Windows-3.11-Spiele mit Maus: der Controller ist die Maus (`padmaus.py`):
  linker Stick bewegt den Zeiger, rechter Stick langsam und genau, A = linke, B = rechte Maustaste.
  Pro Spiel abschaltbar mit `"padmaus": false` im Spieleintrag.
- ScummVM-Spiele (Löwenzahn, Monkey Island …): ScummVM steuert die Maus selbst –
  linker Stick Zeiger, A Linksklick, B Rechtsklick.
- Immer: Select + Start zwei Sekunden halten = Spiel beenden, Select + R1 = nächste CD.

Bei PlayStation-Controllern ist A = Kreuz und B = Kreis.

## Einrichtung im Image

```
sudo ./installieren.sh dave
```

Installiert `python3-evdev`, gibt dem Benutzer die Gruppe `input` und Schreibrecht auf
`/dev/uinput` (für die virtuelle „Dave Box Maus“), stellt Bluetooth auf schnelles
Wiederverbinden und baut `xpadneo` (GPL-3.0, aus dem offiziellen GitHub-Repository) per DKMS.
Ohne Internet wird `xpadneo` übersprungen; mit `XPADNEO_QUELLE=/pfad` lässt sich ein
vorhandener Quellordner nutzen. Noch nicht auf echter Pi-Hardware getestet.
