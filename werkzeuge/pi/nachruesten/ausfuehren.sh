#!/bin/bash
# Dave Box – System nachruesten: fuehrt die noch offenen Schritte aus schritte/ der Reihe nach aus.
# Aufruf nur durch den Starter (davebox-nachruesten, als root) aus einem root-eigenen Baum:
#   ausfuehren.sh <commit-sha> <baum>
#
# Regeln:
# - Jeder Schritt laeuft hoechstens bis zum Erfolg. Erst danach entsteht erledigt/<name>
#   (atomar + sync). Strom weg mittendrin -> beim naechsten Start laeuft der Schritt nochmal.
#   Deshalb muss jeder Schritt beliebig oft laufen duerfen (idempotent).
# - Schlaegt ein Schritt fehl, hoeren wir auf (spaetere Schritte koennen auf ihm aufbauen),
#   melden den Fehler in status.json und versuchen es beim naechsten Start/Update wieder.
# - Der Server der Box laeuft die ganze Zeit unabhaengig weiter.
set -u
SHA="$1"; BAUM="$2"
STAND=/var/lib/davebox-nachruesten
HIER="$BAUM/werkzeuge/pi/nachruesten"
PROTO="$STAND/protokoll.log"

NR_BENUTZER="$(stat -c %U "${DAVEBOX_CODE:-/opt/davebox}")"
NR_HEIM="$(getent passwd "$NR_BENUTZER" | cut -d: -f6)"
export NR_SHA="$SHA" NR_BAUM="$BAUM" NR_STAND="$STAND" NR_BENUTZER NR_HEIM NR_DATEN="$NR_HEIM/davebox"

# Ausgabe ins Journal UND in protokoll.log (nur der letzte Lauf, fuer die Anzeige in der Box)
exec > >(tee "$PROTO") 2>&1
chmod 644 "$PROTO" 2>/dev/null

status() {   # status <zustand> <meldung> [schritt]
  python3 - "$STAND/status.json" "$SHA" "$@" <<'PY'
import json, os, sys, time
pfad, sha, zustand, meldung = sys.argv[1:5]
schritt = sys.argv[5] if len(sys.argv) > 5 else ""
boot = open("/proc/sys/kernel/random/boot_id").read().strip()
d = {"zustand": zustand, "meldung": meldung, "schritt": schritt, "zeit": int(time.time()), "boot": boot, "sha": sha}
tmp = pfad + ".neu"
with open(tmp, "w") as f:
    json.dump(d, f, ensure_ascii=False)
    f.flush(); os.fsync(f.fileno())
os.chmod(tmp, 0o644)
os.replace(tmp, pfad)
PY
}

echo "Nachrüsten für ${SHA:0:7} – $(date '+%F %T')"

# Nach Stromausfall mitten in apt: dpkg erst wieder in Ordnung bringen
if [ -n "$(ls -A /var/lib/dpkg/updates 2>/dev/null)" ]; then
  echo "dpkg war unterbrochen – räume auf (dpkg --configure -a)"
  DEBIAN_FRONTEND=noninteractive dpkg --configure -a --force-confold || true
fi

# Das Nachruesten selbst aktuell halten (Starter und Dienst) – aus dem geprueften Baum
for paar in "starter.sh:/usr/local/sbin/davebox-nachruesten:755" "davebox-nachruesten.service:/etc/systemd/system/davebox-nachruesten.service:644"; do
  q="$HIER/${paar%%:*}"; rest="${paar#*:}"; z="${rest%%:*}"; m="${rest##*:}"
  if ! cmp -s "$q" "$z"; then
    install -m "$m" -o root -g root "$q" "$z.neu" && mv -f "$z.neu" "$z" && echo "Aktualisiert: $z"
    [ "${z##*.}" = service ] && systemctl daemon-reload
  fi
done

anzahl=0
for f in "$HIER"/schritte/[0-9][0-9][0-9][0-9]-*.sh; do
  [ -e "$f" ] || continue
  name="$(basename "$f" .sh)"
  [ -e "$STAND/erledigt/$name" ] && continue
  status laeuft "Rüste nach: $name" "$name"
  echo "== $name"
  timeout --kill-after=30 "${NR_ZEITLIMIT:-30m}" \
    bash -c 'set -euo pipefail; . "$1"; cd "$NR_BAUM"; . "$2"' "$name" "$HIER/hilfen.sh" "$f"
  rc=$?
  if [ $rc -ne 0 ]; then
    letzte="$(grep -v '^[[:space:]]*$' "$PROTO" | tail -n 1 | cut -c1-200)"
    [ $rc -eq 124 ] && letzte="Zeitlimit überschritten"
    echo "!! $name fehlgeschlagen (Rückgabe $rc)"
    status fehler "Schritt $name ist fehlgeschlagen: $letzte – wird beim nächsten Start wieder versucht." "$name"
    exit 1
  fi
  printf '%s %s\n' "$SHA" "$(date -Is)" > "$STAND/erledigt/.$name.neu"
  sync "$STAND/erledigt/.$name.neu" 2>/dev/null || sync
  mv "$STAND/erledigt/.$name.neu" "$STAND/erledigt/$name"
  sync "$STAND/erledigt" 2>/dev/null || sync
  echo "ok $name"
  anzahl=$((anzahl + 1))
done

if [ $anzahl -eq 0 ]; then status ok "Alles nachgerüstet."
else status ok "$anzahl Schritt(e) nachgerüstet."; fi
echo "fertig"
exit 0
