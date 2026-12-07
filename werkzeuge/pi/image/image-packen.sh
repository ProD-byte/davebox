#!/bin/bash
# Dave Box – verallgemeinerte Karte (oder Image-Datei) zum verteilbaren SD-Image machen.
#
# Unter Linux (auch auf einem Pi), als root:
#   sudo bash image-packen.sh /dev/sdX            Karte im USB-Kartenleser
#   sudo bash image-packen.sh roh.img             schon ausgelesene Image-Datei
# Ergebnis: davebox-<version>.img.xz (+ .sha256) im aktuellen Ordner, z. B. davebox-1.0.00-beta.img.xz.
# Die Version steht in /opt/davebox/VERSION im Image ("1.0.00 Beta" -> "1.0.00-beta", wie der Release-Tag
# v1.0.00-beta ohne "v"). Ohne VERSION: davebox-JJJJ-MM-TT-<commit>.
# Ablauf: auslesen -> Dateisystem pruefen -> auf kleinste Groesse schrumpfen (+200 MB Luft) ->
# Partition und Datei kuerzen -> xz. Beim ersten Start waechst das Dateisystem wieder auf
# Kartengroesse (davebox-image-erststart aus verallgemeinern.sh).
set -euo pipefail
[ "$(id -u)" -eq 0 ] || { echo "Bitte als root." >&2; exit 1; }
QUELLE="${1:?Quelle fehlt: /dev/sdX oder Datei.img}"
ROH="davebox-roh-$$.img"
for w in losetup e2fsck resize2fs sfdisk xz parted; do command -v $w >/dev/null || { echo "$w fehlt" >&2; exit 1; }; done

if [ -b "$QUELLE" ]; then
  if lsblk -no MOUNTPOINT "$QUELLE" | grep -q .; then echo "$QUELLE ist eingebunden – erst aushaengen." >&2; exit 1; fi
  echo "Lese $QUELLE aus …"
  dd if="$QUELLE" of="$ROH" bs=4M status=progress conv=fsync
else
  cp --reflink=auto "$QUELLE" "$ROH"
fi

LOOP="$(losetup -fP --show "$ROH")"
trap 'losetup -d "$LOOP" 2>/dev/null || true' EXIT
P2="${LOOP}p2"

# Name aus der Version im Image (nur lesend einhaengen)
MNT="$(mktemp -d)"
VERSION="" ; COMMIT=""
if mount -o ro "$P2" "$MNT" 2>/dev/null; then
  [ -f "$MNT/opt/davebox/VERSION" ] && VERSION="$(head -1 "$MNT/opt/davebox/VERSION" | tr -d '\r')"
  COMMIT="$(git -c safe.directory="*" -C "$MNT/opt/davebox" rev-parse --short HEAD 2>/dev/null || true)"
  umount "$MNT"
fi
rmdir "$MNT"
if [ -n "$VERSION" ]; then
  NAME="davebox-$(echo "$VERSION" | sed 's/^ *//; s/ *$//; s/ /-/g' | tr 'A-Z' 'a-z')"
else
  NAME="davebox-$(date +%F)${COMMIT:+-$COMMIT}"
fi
[ -e "$NAME.img.xz" ] && { echo "$NAME.img.xz gibt es schon – erst wegraeumen." >&2; exit 1; }
echo "Image-Name: $NAME (Version: ${VERSION:-keine})"
echo "Pruefe und schrumpfe das Dateisystem …"
e2fsck -fy "$P2" || [ $? -le 2 ]
resize2fs -M "$P2"
BLOCK=$(dumpe2fs -h "$P2" 2>/dev/null | awk -F: '/Block size/ {gsub(/ /,"",$2); print $2}')
BLOECKE=$(dumpe2fs -h "$P2" 2>/dev/null | awk -F: '/Block count/ {gsub(/ /,"",$2); print $2}')
LUFT=$((200 * 1024 * 1024))
NEU=$(( BLOCK * BLOECKE + LUFT ))
resize2fs "$P2" $(( NEU / 1024 ))K
START=$(sfdisk -d "$LOOP" | awk -v d="$P2" '$1 == d {for (i=1;i<=NF;i++) if ($i ~ /^start=/) {gsub(/start=|,/,"",$i); print $i}}')
SEKTOREN=$(( (NEU + 511) / 512 ))
echo ", $SEKTOREN" | sfdisk --no-reread -N 2 "$LOOP"
losetup -d "$LOOP"; trap - EXIT
ENDE=$(( (START + SEKTOREN) * 512 ))
truncate -s "$ENDE" "$ROH"
mv "$ROH" "$NAME.img"; ROH="$NAME.img"
echo "Image: $(( ENDE / 1024 / 1024 )) MB – packe mit xz …"
xz -T0 -6 -v "$ROH"
sha256sum "$ROH.xz" > "$ROH.xz.sha256"
ls -lh "$ROH.xz"
echo "Fertig: $ROH.xz (mit Raspberry Pi Imager: 'Eigenes Image', KEINE Anpassungen)"
