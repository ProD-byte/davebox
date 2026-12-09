"""Dave Box – Updates erst auf die Test-Box, dann fuer alle freigeben.

  python werkzeuge/update_kanal.py test       [--box davebox]   HEAD -> Zweig "test", Test-Box aktualisiert sich
  python werkzeuge/update_kanal.py status     [--box davebox]   was liegt auf test, was laeuft auf der Box
  python werkzeuge/update_kanal.py freigeben  [--box davebox]   test -> main (alle Boxen), nur wenn die Box ihn fehlerfrei hat

Die Test-Box steht auf Kanal "Test" (Einstellungen -> Updates -> Update-Kanal, oder auf der Box:
echo test > ~/davebox/update-kanal). --box ist ein SSH-Ziel aus ~/.ssh/config.

Version: Datei VERSION im Repo (z. B. "1.0.00 Beta"; klein hinten, groesser Mitte, sehr gross vorne).
Hat test eine hoehere Nummer als main, setzt "freigeben" zusaetzlich den Release-Tag (v1.0.00-beta).
"""
import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
import updates  # noqa: E402  (Versionsschema: VERSION-Datei, Tag-Name)


def nummer(ref):
    r = subprocess.run(["git", "-C", str(REPO), "show", f"{ref}:VERSION"], capture_output=True, text=True, encoding="utf-8")
    return updates._nummer_pruefen(r.stdout) if r.returncode == 0 else None


def git(*a, pruefen=True):
    r = subprocess.run(["git", "-C", str(REPO), *a], capture_output=True, text=True, encoding="utf-8")
    if pruefen and r.returncode:
        sys.exit(f"git {' '.join(a)}: {r.stderr.strip()}")
    return r.stdout.strip()


def box(ziel, befehl, timeout=30):
    r = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", ziel, befehl],
                       capture_output=True, text=True, encoding="utf-8", timeout=timeout)
    if r.returncode:
        raise RuntimeError((r.stderr or r.stdout).strip() or f"ssh-Fehler {r.returncode}")
    return r.stdout


def box_stand(ziel):
    roh = box(ziel, "curl -s --max-time 20 'http://127.0.0.1:8642/api/update?pruefen=0'; echo; "
                    "git -C /opt/davebox rev-parse HEAD")
    zeilen = roh.strip().splitlines()
    st = json.loads(zeilen[0]) if zeilen and zeilen[0].startswith("{") else {}
    return st, zeilen[-1].strip()


def zeigen(st, sha):
    nr = st.get("nachruesten") or {}
    print(f"  Box:          {sha[:7]}  Kanal: {st.get('kanal', '?')}")
    print(f"  Nachrüsten:   {nr.get('zustand', '?')}  offen: {', '.join(nr.get('offen') or []) or '–'}"
          f"{'  (Neustart nötig)' if nr.get('neustart') else ''}")
    if nr.get("zustand") == "fehler":
        print(f"  Meldung:      {nr.get('meldung')}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("was", choices=["test", "status", "freigeben"])
    ap.add_argument("--box", default="davebox", help="SSH-Ziel der Test-Box (Standard: davebox)")
    ap.add_argument("--ohne-box", action="store_true", help="Box nicht fragen (nur wenn sie wirklich nicht erreichbar ist)")
    ap.add_argument("--ohne-installer", action="store_true",
                    help="Windows-Installer nach der Freigabe nicht neu bauen/hochladen")
    a = ap.parse_args()

    git("fetch", "--quiet", "origin")
    if a.was == "test":
        if git("status", "--porcelain", "--untracked-files=no"):
            print("Hinweis: nicht committete Änderungen gehen nicht mit (nur Commits).")
        git("push", "--quiet", "origin", "HEAD:refs/heads/test")
        sha = git("rev-parse", "HEAD")
        print(f"Zweig test = {sha[:7]}  {git('log', '-1', '--format=%s')}")
        if a.ohne_box:
            return
        print("Test-Box holt das Update …")
        try:
            st, _ = box_stand(a.box)
            if st.get("kanal") != "test":
                sys.exit("Die Box steht nicht auf Kanal „Test“ – erst umstellen (Einstellungen → Updates).")
            box(a.box, "curl -s --max-time 120 'http://127.0.0.1:8642/api/update?pruefen=1' >/dev/null; "
                       "curl -s --max-time 180 -X POST -d '{}' http://127.0.0.1:8642/api/update", timeout=240)
        except RuntimeError as e:
            sys.exit(f"Box nicht erreichbar: {e}")
        for _ in range(120):                       # bis zu 20 Minuten aufs Nachruesten warten
            time.sleep(10)
            try:
                st, bsha = box_stand(a.box)
            except Exception:
                continue                           # Server startet gerade neu
            nr = st.get("nachruesten") or {}
            if bsha == sha and nr.get("zustand") in ("ok", "fehler", "wartet"):
                break
        zeigen(st, bsha)
        print("Jetzt auf der Box ausprobieren. Passt alles: python werkzeuge/update_kanal.py freigeben")
        return

    test = git("rev-parse", "--verify", "--quiet", "origin/test", pruefen=False)
    if not test:
        sys.exit("Auf GitHub gibt es noch keinen Zweig test.")
    neu = git("log", "--format=  %h %s", "origin/main..origin/test")
    print("Auf test, noch nicht für alle:\n" + (neu or "  (nichts)"))
    if git("merge-base", "--is-ancestor", "origin/main", "origin/test", pruefen=False) == "" and \
            subprocess.run(["git", "-C", str(REPO), "merge-base", "--is-ancestor", "origin/main", "origin/test"]).returncode:
        sys.exit("test enthält nicht alles von main – erst main in test übernehmen (sonst ginge etwas verloren).")
    ok = a.ohne_box
    if not a.ohne_box:
        try:
            st, bsha = box_stand(a.box)
            zeigen(st, bsha)
            nr = st.get("nachruesten") or {}
            if bsha != test:
                print(f"!! Die Box hat {bsha[:7]}, test ist {test[:7]} – erst testen (update_kanal.py test).")
            elif nr.get("da") and nr.get("zustand") != "ok":
                print("!! Das Nachrüsten ist auf der Box nicht fehlerfrei durchgelaufen.")
            else:
                ok = True
        except Exception as e:
            print(f"!! Box nicht erreichbar: {e}")
    if a.was == "status":
        return
    if not neu:
        sys.exit("Nichts freizugeben.")
    if not ok:
        sys.exit("Nicht freigegeben.")
    alt, neu_nr = nummer("origin/main"), nummer(test)
    tag = updates.version_tag(neu_nr) if neu_nr and neu_nr != alt else None
    if tag and git("ls-remote", "--tags", "origin", f"refs/tags/{tag}"):
        sys.exit(f"Die Version {neu_nr} ist schon vergeben – in VERSION weiterzählen.")
    print(f"Version: {neu_nr or '– (noch keine)'}" + (f"  → Release-Tag {tag}" if tag else
          ("  (nicht erhöht, kein neuer Tag)" if neu_nr else "")))
    if input("Für alle Boxen freigeben? [j/N] ").strip().lower() not in ("j", "ja", "y"):
        sys.exit("Abgebrochen.")
    git("push", "--quiet", "origin", f"{test}:refs/heads/main")   # nur vorwaerts (kein --force)
    print(f"Freigegeben: main = {test[:7]}. Alle Boxen sehen das Update beim nächsten Nachsehen.")
    if tag:
        git("tag", "-a", tag, test, "-m", f"Dave Box {neu_nr}")
        git("push", "--quiet", "origin", f"refs/tags/{tag}")
        print(f"Release-Tag {tag} gesetzt (Image und Windows-App tragen diese Nummer).")
    if not a.ohne_installer:
        installer_erneuern(test)


def installer_erneuern(stand):
    """Der Download auf daveslab.de soll immer den freigegebenen Stand haben: Installer aus genau diesem
    Stand bauen und unter der festen Adresse hochladen (werkzeuge/windows_hochladen.py). Gebaut wird in
    einem eigenen Arbeitsbaum, damit Aenderungen anderer im Ordner nicht hineinrutschen."""
    import tempfile
    print("Windows-Installer wird aus dem freigegebenen Stand gebaut (dauert ein paar Minuten) …")
    baum = Path(tempfile.mkdtemp(prefix="davebox-frei-", dir=r"D:\Projekte\_temp"))
    try:
        git("worktree", "add", "--detach", "--quiet", str(baum / "davebox"), stand)
        for prog in ("dosbox", "scummvm", "7zip"):     # fremde Programme stehen nicht im Repo: verknuepfen
            if (REPO / prog).is_dir():
                import _winapi
                _winapi.CreateJunction(str(REPO / prog), str(baum / "davebox" / prog))
        r = subprocess.run([sys.executable, str(baum / "davebox" / "paket" / "windows" / "bauen.py"),
                            "--ausgabe", str(REPO.parent / "davebox-pakete")], cwd=str(baum / "davebox"))
        if r.returncode:
            sys.exit("Installer-Bau fehlgeschlagen – Boxen sind trotzdem freigegeben. Nachholen: bauen.py + windows_hochladen.py")
        subprocess.run([sys.executable, str(REPO / "werkzeuge" / "windows_hochladen.py")], check=True)
    finally:
        for prog in ("dosbox", "scummvm", "7zip"):     # zuerst NUR die Verknuepfungen loesen, nie deren Inhalt
            v = baum / "davebox" / prog
            if v.is_junction():
                os.rmdir(v)
        git("worktree", "remove", "--force", str(baum / "davebox"), pruefen=False)
        import shutil
        shutil.rmtree(baum, ignore_errors=True)


if __name__ == "__main__":
    main()
