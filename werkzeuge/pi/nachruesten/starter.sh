#!/bin/bash
# Dave Box – System nachruesten: Starter (wird nach /usr/local/sbin/davebox-nachruesten kopiert, gehoert root).
#
# Laeuft als root ueber davebox-nachruesten.service: beim Start der Box und nach jedem Update
# (der Server darf per sudo NUR "systemctl start --no-block davebox-nachruesten.service").
#
# Sicherheit: /opt/davebox gehoert dem Benutzer dave. Von dort wird NICHTS als root ausgefuehrt.
# Der Starter liest nur die Commit-Kennung (SHA) des installierten Stands und holt genau diesen
# Commit aus einer root-eigenen Kopie des GitHub-Repos (/var/lib/davebox-nachruesten/repo.git).
# Ein Commit, den es auf GitHub nicht gibt, wird nie ausgefuehrt. Die Schritte laufen aus einem
# frisch ausgepackten, root-eigenen Baum dieses Commits.
#
# Hand-Aufruf (z. B. per SSH):  sudo systemctl start davebox-nachruesten   bzw.   sudo davebox-nachruesten
set -u
umask 022
STAND=/var/lib/davebox-nachruesten
REPO="$STAND/repo.git"
CODE="${DAVEBOX_CODE:-/opt/davebox}"
QUELLE="${DAVEBOX_QUELLE:-https://github.com/ProD-byte/davebox.git}"
mkdir -p "$STAND/erledigt"
chmod 755 "$STAND" "$STAND/erledigt"

# nur einer zur Zeit (das Sperr-fd 9 erbt ausfuehren.sh per exec)
exec 9>"$STAND/.sperre"
flock -n 9 || { echo "Nachruesten laeuft schon."; exit 0; }

status() {   # status <zustand> <meldung> [schritt]
  python3 - "$STAND/status.json" "$@" <<'PY'
import json, os, sys, time
pfad, zustand, meldung = sys.argv[1:4]
schritt = sys.argv[4] if len(sys.argv) > 4 else ""
boot = open("/proc/sys/kernel/random/boot_id").read().strip()
d = {"zustand": zustand, "meldung": meldung, "schritt": schritt, "zeit": int(time.time()), "boot": boot}
tmp = pfad + ".neu"
with open(tmp, "w") as f:
    json.dump(d, f, ensure_ascii=False)
    f.flush(); os.fsync(f.fileno())
os.chmod(tmp, 0o644)
os.replace(tmp, pfad)
PY
  echo "[$1] $2${3:+ ($3)}"
}

# SHA des installierten Stands lesen – ohne git im fremden Repo aufzurufen (dessen Konfiguration
# koennte sonst Programme als root starten). Nur 40 Hex-Zeichen werden weiterverwendet.
kopf() {
  local g="$CODE/.git" h r
  [ -f "$g/HEAD" ] || return 1
  h="$(head -c 200 "$g/HEAD")"
  case "$h" in
    "ref: "*)
      r="${h#ref: }"; r="${r%%[[:space:]]*}"
      [[ "$r" =~ ^refs/heads/[A-Za-z0-9._/-]+$ && "$r" != *..* ]] || return 1
      if [ -f "$g/$r" ]; then h="$(head -c 41 "$g/$r")"
      else h="$(grep -m1 " $r\$" "$g/packed-refs" 2>/dev/null | cut -c1-40)"; fi ;;
  esac
  h="${h%%[[:space:]]*}"
  [[ "$h" =~ ^[0-9a-f]{40}$ ]] || return 1
  echo "$h"
}

SHA="$(kopf)" || { status fehler "Der installierte Code-Stand ist nicht lesbar."; exit 1; }

if [ ! -d "$REPO/objects" ]; then
  rm -rf "$REPO"
  git init -q --bare "$REPO"
fi
git --git-dir="$REPO" remote get-url origin >/dev/null 2>&1 || git --git-dir="$REPO" remote add origin "$QUELLE"
git --git-dir="$REPO" remote set-url origin "$QUELLE"
hat() { git --git-dir="$REPO" cat-file -e "$1^{commit}" 2>/dev/null; }

if ! hat "$SHA"; then
  status hole "Prüfe den neuen Stand bei GitHub …"
  timeout 300 git --git-dir="$REPO" fetch -q --prune origin '+refs/heads/*:refs/remotes/origin/*' \
    || echo "GitHub nicht erreichbar."
fi
if ! hat "$SHA"; then
  status wartet "Wartet auf Internet: der neue Stand (${SHA:0:7}) muss erst bei GitHub geprüft werden. Wird von selbst nachgeholt."
  exit 0
fi

PFAD=werkzeuge/pi/nachruesten
if ! git --git-dir="$REPO" cat-file -e "$SHA:$PFAD/ausfuehren.sh" 2>/dev/null; then
  status ok "Nichts nachzurüsten."
  exit 0
fi

# Baum dieses Commits root-eigen auspacken (erst fertig auspacken, dann umbenennen)
BAUM="$STAND/baum"
rm -rf "$BAUM.neu"; mkdir -p "$BAUM.neu"
if ! git --git-dir="$REPO" archive "$SHA" | tar -x -C "$BAUM.neu"; then
  rm -rf "$BAUM.neu"
  status fehler "Der Stand ${SHA:0:7} ließ sich nicht auspacken (Speicher voll?)."
  exit 1
fi
rm -rf "$BAUM"; mv "$BAUM.neu" "$BAUM"
exec bash "$BAUM/$PFAD/ausfuehren.sh" "$SHA" "$BAUM"
