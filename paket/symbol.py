"""Programmsymbol der Dave Box zeichnen (PNG 512 px fuer Linux + Windows-.ico).

Aufruf: python paket/symbol.py <zielordner>   (braucht Pillow)
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HIER = Path(__file__).resolve().parent
SCHRIFT = HIER.parent / "web" / "fonts" / "PermanentMarker.ttf"


def zeichnen(g=512):
    s = g / 512
    bild = Image.new("RGBA", (g, g), (0, 0, 0, 0))
    d = ImageDraw.Draw(bild)
    # Gehaeuse: beige Roehrenmonitor auf dunklem Grund
    d.rounded_rectangle([16 * s, 16 * s, 496 * s, 496 * s], radius=96 * s, fill=(26, 32, 64, 255))
    d.rounded_rectangle([60 * s, 70 * s, 452 * s, 400 * s], radius=44 * s, fill=(222, 210, 180, 255))
    d.rounded_rectangle([96 * s, 104 * s, 416 * s, 350 * s], radius=30 * s, fill=(10, 24, 16, 255))
    # gruenes Leuchten auf dem Schirm
    glanz = Image.new("RGBA", (g, g), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glanz)
    gd.rounded_rectangle([110 * s, 118 * s, 402 * s, 336 * s], radius=24 * s, fill=(40, 200, 90, 70))
    bild.alpha_composite(glanz.filter(ImageFilter.GaussianBlur(18 * s)))
    try:
        schrift = ImageFont.truetype(str(SCHRIFT), int(118 * s))
    except OSError:
        schrift = ImageFont.load_default()
    text = "DAVE"
    b = d.textbbox((0, 0), text, font=schrift)
    x, y = 256 * s - (b[2] - b[0]) / 2 - b[0], 228 * s - (b[3] - b[1]) / 2 - b[1]
    leuchten = Image.new("RGBA", (g, g), (0, 0, 0, 0))
    ImageDraw.Draw(leuchten).text((x, y), text, font=schrift, fill=(90, 255, 140, 255))
    bild.alpha_composite(leuchten.filter(ImageFilter.GaussianBlur(7 * s)))
    d = ImageDraw.Draw(bild)
    d.text((x, y), text, font=schrift, fill=(170, 255, 190, 255))
    # Fuss + Diskettenschlitz + Lampe
    d.rounded_rectangle([170 * s, 400 * s, 342 * s, 440 * s], radius=10 * s, fill=(190, 178, 150, 255))
    d.rounded_rectangle([130 * s, 366 * s, 300 * s, 380 * s], radius=6 * s, fill=(120, 110, 90, 255))
    d.ellipse([400 * s, 362 * s, 422 * s, 384 * s], fill=(255, 80, 60, 255))
    return bild


def main():
    ziel = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
    ziel.mkdir(parents=True, exist_ok=True)
    gross = zeichnen(512)
    gross.save(ziel / "davebox.png")
    zeichnen(256).save(ziel / "davebox.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("Symbol in", ziel)


if __name__ == "__main__":
    main()
