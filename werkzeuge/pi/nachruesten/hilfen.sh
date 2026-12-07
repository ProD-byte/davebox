# Dave Box – Hilfen fuer Nachruest-Schritte (wird vor jedem Schritt geladen, laeuft als root).
#
# Bereitgestellt:
#   $NR_BAUM      root-eigener Baum des Commits (Dateien aus dem Repo von HIER nehmen, nie aus /opt)
#   $NR_BENUTZER  Benutzer der Box (dave), $NR_HEIM sein Heimordner, $NR_DATEN die Daten
#   $NR_SHA       Commit, der gerade nachgeruestet wird
# Jeder Schritt laeuft mit "set -euo pipefail" im Ordner $NR_BAUM und muss beliebig oft
# laufen duerfen (Strom weg -> er laeuft beim naechsten Start nochmal).

# Pakete installieren, die noch fehlen. Holt die Paketlisten nur, wenn noetig.
pakete() {
  local fehlt=() p
  for p in "$@"; do
    dpkg-query -W -f='${Status}' "$p" 2>/dev/null | grep -q "install ok installed" || fehlt+=("$p")
  done
  [ ${#fehlt[@]} -eq 0 ] && { echo "Pakete schon da: $*"; return 0; }
  echo "Installiere: ${fehlt[*]}"
  local apt=(apt-get -y -q -o DPkg::Lock::Timeout=600 -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold)
  export DEBIAN_FRONTEND=noninteractive
  "${apt[@]}" install --no-install-recommends "${fehlt[@]}" \
    || { "${apt[@]}" update && "${apt[@]}" install --no-install-recommends "${fehlt[@]}"; }
}

# Datei aus dem Repo an ihren Platz bringen, nur wenn sie anders ist.
#   datei <quelle im Repo> <ziel> [modus=644] [besitzer=root]
# Wurde etwas geaendert, steht danach GEAENDERT=1 (vorher selbst auf 0 setzen):
#   GEAENDERT=0; datei a /x; datei b /y; [ "$GEAENDERT" = 1 ] && systemctl daemon-reload
GEAENDERT=0
datei() {
  local q="$NR_BAUM/$1" z="$2" m="${3:-644}" b="${4:-root}"
  [ -f "$q" ] || { echo "Fehlt im Repo: $1" >&2; return 2; }
  if [ -f "$z" ] && cmp -s "$q" "$z" && [ "$(stat -c '%a %U' "$z")" = "$m $b" ]; then return 0; fi
  install -D -m "$m" -o "$b" -g "$(id -gn "$b")" "$q" "$z.davebox-neu"
  mv -f "$z.davebox-neu" "$z"
  echo "Aktualisiert: $z"
  GEAENDERT=1
}

# Befehl als Benutzer der Box (z. B. fuer systemctl --user)
als_benutzer() { runuser -u "$NR_BENUTZER" -- env XDG_RUNTIME_DIR="/run/user/$(id -u "$NR_BENUTZER")" "$@"; }

# sudo-Regel pruefen und erst dann einsetzen (eine kaputte Regel wuerde sudo ganz sperren)
sudo_regel() {   # sudo_regel <name> <inhalt>
  local z="/etc/sudoers.d/$1" t
  t="$(mktemp)"; printf '%s\n' "$2" > "$t"
  visudo -cf "$t" >/dev/null || { rm -f "$t"; echo "sudo-Regel $1 fehlerhaft" >&2; return 1; }
  if [ -f "$z" ] && cmp -s "$t" "$z"; then rm -f "$t"; return 0; fi
  install -m 440 -o root -g root "$t" "$z.neu" && mv -f "$z.neu" "$z"; rm -f "$t"
  echo "sudo-Regel gesetzt: $z"
}

# Die Box muss neu starten, damit die Aenderung wirkt (z. B. Kernel-Schalter, labwc).
# Die Box zeigt dann unauffaellig "Neustart noetig" an – sie startet NIE von selbst neu.
neustart_noetig() { cat /proc/sys/kernel/random/boot_id > "$NR_STAND/neustart"; chmod 644 "$NR_STAND/neustart"; }
