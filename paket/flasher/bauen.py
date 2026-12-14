"""Dave-Box-Flasher bauen: ein einzelnes kleines DaveBox-Flasher.exe fuer Windows 10/11.

    python paket/flasher/bauen.py [--ausgabe ORDNER] [--test]

Kompiliert mit dem C#-Compiler, der in jedem Windows steckt (.NET Framework 4.8, csc.exe) –
keine Downloads, keine Zusatzinstallationen beim Nutzer. Eingebettet: Symbol (aus paket/symbol.py,
braucht Pillow) und die Schrift Permanent Marker (Apache 2.0, aus web/fonts).
--test baut ohne UAC-Abfrage (asInvoker) als DaveBox-Flasher-test.exe: Oberflaeche ansehen,
Schreiben in Dateien (--schreiben BILD --datei Z); echte Karten gehen damit nicht.
"""
import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent))
import gemeinsam  # noqa: E402

CSC = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Microsoft.NET" / "Framework64" / "v4.0.30319" / "csc.exe"
QUELLEN = ["Programm.cs", "Oberflaeche.cs", "Datentraeger.cs", "Laden.cs", "Bau.cs", "Xz.cs", "Texte.cs", "Miyoo.cs"]


def symbol(ziel):
    """Dave-Box-Symbol mit einer SD-Karte unten rechts."""
    from PIL import Image, ImageDraw
    import symbol as sym

    def mit_karte(g):
        bild = sym.zeichnen(g)
        d = ImageDraw.Draw(bild)
        s = g / 256
        x0, y0, w, h = 150 * s, 120 * s, 96 * s, 124 * s
        k = 30 * s
        d.polygon([(x0 + k, y0), (x0 + w, y0), (x0 + w, y0 + h), (x0, y0 + h), (x0, y0 + k)], fill=(27, 26, 23, 255))
        i = 6 * s
        d.polygon([(x0 + k + i * .6, y0 + i), (x0 + w - i, y0 + i), (x0 + w - i, y0 + h - i), (x0 + i, y0 + h - i), (x0 + i, y0 + k + i * .6)],
                  fill=(255, 210, 63, 255))
        for n in range(4):
            d.rectangle([x0 + (36 + n * 14) * s, y0 + 12 * s, x0 + (44 + n * 14) * s, y0 + 34 * s], fill=(226, 70, 43, 255))
        return bild

    mit_karte(256).save(ziel, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ausgabe", default=str(gemeinsam.QUELLE.parent / "davebox-pakete"))
    ap.add_argument("--test", action="store_true", help="ohne UAC (asInvoker) fuer Oberflaechen-Tests")
    a = ap.parse_args()
    if not CSC.exists():
        raise SystemExit(f"C#-Compiler nicht gefunden: {CSC} (.NET Framework 4.8)")
    version, commit = gemeinsam.version()
    ausgabe = Path(a.ausgabe)
    ausgabe.mkdir(parents=True, exist_ok=True)
    name = "DaveBox-Flasher-test.exe" if a.test else "DaveBox-Flasher.exe"
    with tempfile.TemporaryDirectory(dir=r"D:\Projekte\_temp" if Path(r"D:\Projekte\_temp").exists() else None) as tmp:
        tmp = Path(tmp)
        ico = tmp / "flasher.ico"
        symbol(ico)
        manifest = (HIER / "app.manifest").read_text(encoding="utf-8").replace(
            "__EBENE__", "asInvoker" if a.test else "requireAdministrator")
        (tmp / "app.manifest").write_text(manifest, encoding="utf-8")
        nummer = ".".join(str(int(x)) for x in version.split(".")[:3]) + ".0" if version.count(".") >= 2 else "1.0.0.0"
        (tmp / "Version.cs").write_text(
            "using System.Reflection;\n"
            f'[assembly: AssemblyTitle("Dave-Box-Flasher")]\n[assembly: AssemblyProduct("Dave Box")]\n'
            f'[assembly: AssemblyDescription("Dave Box (Raspberry Pi) oder Dave OS (Miyoo Mini Plus) auf SD-Karte schreiben")]\n'
            f'[assembly: AssemblyVersion("{nummer}")]\n[assembly: AssemblyFileVersion("{nummer}")]\n'
            f'[assembly: AssemblyInformationalVersion("{version}+{commit}")]\n', encoding="utf-8")
        schrift = gemeinsam.QUELLE / "web" / "fonts" / "PermanentMarker.ttf"
        ziel = ausgabe / name
        befehl = [str(CSC), "/nologo", "/target:winexe", "/optimize+", "/platform:anycpu", "/codepage:65001",
                  f"/out:{ziel}", f"/win32icon:{ico}", f"/win32manifest:{tmp / 'app.manifest'}",
                  f"/resource:{schrift},DaveBoxFlasher.PermanentMarker.ttf",
                  "/r:System.dll", "/r:System.Core.dll", "/r:System.Drawing.dll", "/r:System.Windows.Forms.dll",
                  "/r:System.Management.dll", "/r:System.Web.Extensions.dll",
                  "/r:System.IO.Compression.dll", "/r:System.IO.Compression.FileSystem.dll",
                  str(tmp / "Version.cs"), *[str(HIER / q) for q in QUELLEN]]
        r = subprocess.run(befehl, capture_output=True, text=True, encoding="cp850", errors="replace")
        print(r.stdout.strip())
        if r.returncode != 0:
            raise SystemExit("Kompilieren fehlgeschlagen")
    print(f"fertig: {ziel} ({ziel.stat().st_size / 1024:.0f} KB, Version {version}+{commit})")


if __name__ == "__main__":
    main()
