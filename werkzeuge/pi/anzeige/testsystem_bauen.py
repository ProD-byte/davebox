#!/usr/bin/env python3
"""Baut ein kleines nachgebautes Pi-5-Dateisystem fuer Tests und die Vorschau am PC.

  python testsystem_bauen.py ZIELORDNER

Inhalt: Touch Display 2 (7") an DSI mit Goodix-Touch, Waveshare 7" HDMI (C) an HDMI-A-1
mit USB-Touch (0eef:0005), HDMI-A-2 frei, eine USB-Tastatur (kein Touch),
config.txt/cmdline.txt wie frisch von Raspberry Pi OS Bookworm.
"""
import sys
from pathlib import Path


def edid(hersteller, produkt, name, h, v):
    b = bytearray(128)
    b[0:8] = b"\x00\xff\xff\xff\xff\xff\xff\x00"
    w = sum((ord(c) - 64) << s for c, s in zip(hersteller, (10, 5, 0)))
    b[8], b[9] = w >> 8, w & 0xFF
    b[10], b[11] = produkt & 0xFF, produkt >> 8
    b[18], b[19], b[21], b[22] = 1, 3, 15, 9
    t = bytearray(18)                         # Detailed Timing (nur Groesse wichtig)
    t[0], t[1] = 0x64, 0x19
    t[2], t[4] = h & 0xFF, (h >> 8) << 4
    t[5], t[7] = v & 0xFF, (v >> 8) << 4
    b[54:72] = t
    n = bytearray(18)
    n[3] = 0xFC
    n[5:18] = (name.encode() + b"\n").ljust(13, b" ")[:13]
    b[72:90] = n
    for o in (90, 108):
        b[o + 3] = 0x10
    b[127] = (-sum(b[:127])) & 0xFF
    return bytes(b)


GERAETE = """I: Bus=0018 Vendor=0000 Product=0000 Version=0000
N: Name="Goodix Capacitive TouchScreen"
P: Phys=input/ts
S: Sysfs=/devices/platform/axi/1000120000.pcie/1f00088000.i2c/i2c-6/6-005d/input/input0
U: Uniq=
H: Handlers=mouse0 event0
B: PROP=2
B: EV=b
B: KEY=400 0 0 0 0 0 0 0 0 0 0
B: ABS=265800000000003

I: Bus=0003 Vendor=0eef Product=0005 Version=0111
N: Name="WaveShare WS170120"
P: Phys=usb-xhci-hcd.0-1/input0
S: Sysfs=/devices/platform/axi/1000120000.pcie/1f00200000.usb/xhci-hcd.0/usb1/1-1/1-1:1.0/0003:0EEF:0005.0001/input/input1
U: Uniq=
H: Handlers=mouse1 event1
B: PROP=2
B: EV=1b
B: KEY=400 0 0 0 0 0 0 0 0 0 0
B: ABS=260800000000003
B: MSC=10

I: Bus=0003 Vendor=046d Product=c31c Version=0110
N: Name="Logitech USB Keyboard"
P: Phys=usb-xhci-hcd.1-1/input0
H: Handlers=sysrq kbd leds event2
B: PROP=0
B: EV=120013
B: KEY=1000000000007 ff9f207ac14057ff febeffdfffefffff fffffffffffffffe
B: MSC=10
B: LED=7

"""

CONFIG = """# For more options and information see
# http://rptl.io/configtxt
# Some settings may impact device functionality. See link above for details

# Uncomment some or all of these to enable the optional hardware interfaces
#dtparam=i2c_arm=on
#dtparam=i2s=on
#dtparam=spi=on

# Enable audio (loads snd_bcm2835)
dtparam=audio=on

# Automatically load overlays for detected cameras
camera_auto_detect=1

# Automatically load overlays for detected DSI displays
display_auto_detect=1

# Automatically load initramfs files, if found
auto_initramfs=1

# Enable DRM VC4 V3D driver
dtoverlay=vc4-kms-v3d
max_framebuffers=2

# Don't have the firmware create an initial video= setting in cmdline.txt.
# Use the kernel's default instead.
disable_fw_kms_setup=1

# Run in 64-bit mode
arm_64bit=1

# Disable compensation for displays with overscan
disable_overscan=1

# Run as fast as firmware / board allows
arm_boost=1

[cm4]
# Enable host mode on the 2711 built-in XHCI USB controller.
otg_mode=1

[cm5]
dtoverlay=dwc2,dr_mode=host

[all]
"""


def bauen(ziel):
    z = Path(ziel)
    def datei(rel, inhalt):
        p = z / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        (p.write_bytes if isinstance(inhalt, bytes) else lambda t: p.write_text(t, encoding="utf-8"))(inhalt)
    datei("sys/class/drm/card1-DSI-1/status", "connected\n")
    datei("sys/class/drm/card1-DSI-1/modes", "720x1280\n")
    datei("sys/class/drm/card1-DSI-1/edid", b"")
    datei("sys/class/drm/card2-HDMI-A-1/status", "connected\n")
    datei("sys/class/drm/card2-HDMI-A-1/modes", "1024x600\n800x480\n640x480\n")
    datei("sys/class/drm/card2-HDMI-A-1/edid", edid("WSP", 0x0170, "7inch HDMI", 1024, 600))
    datei("sys/class/drm/card2-HDMI-A-2/status", "disconnected\n")
    datei("sys/class/drm/card2-HDMI-A-2/modes", "")
    datei("sys/class/drm/card2-Writeback-1/status", "unknown\n")
    datei("proc/bus/input/devices", GERAETE)
    datei("sys/bus/usb/devices/1-1/idVendor", "0eef\n")
    datei("sys/bus/usb/devices/1-1/idProduct", "0005\n")
    datei("sys/bus/usb/devices/1-1/product", "WaveShare WS170120\n")
    datei("boot/firmware/config.txt", CONFIG)
    datei("boot/firmware/cmdline.txt", "console=serial0,115200 console=tty1 root=PARTUUID=4e639091-02 rootfstype=ext4 fsck.repair=yes rootwait quiet splash\n")


if __name__ == "__main__":
    bauen(sys.argv[1] if len(sys.argv) > 1 else "testsystem")
