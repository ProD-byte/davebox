# DevilutionX (Diablo und Hellfire mit den Original-Spieldaten) einrichten.
# Offizielles Paket von github.com/diasurgical/devilutionX (Lizenz: Sustainable Use License,
# nicht-kommerziell). Das .deb im Release nennt libsodium nicht als Abhaengigkeit – darum vorher pakete.
VERSION=1.5.5
SHA256=71f34342cd750dc6dec1effefa250e90a5fe0f127e79d4c9c66f4d07706c3442
[ "$(dpkg --print-architecture)" = arm64 ] || { echo "DevilutionX: nur fuer arm64 – uebersprungen"; exit 0; }
if dpkg-query -W -f='${Version}' devilutionx 2>/dev/null | grep -q "^$VERSION"; then
  echo "DevilutionX $VERSION schon da"
  exit 0
fi
pakete libsodium23 libsdl2-2.0-0 libsdl2-image-2.0-0 libbz2-1.0   # libsodium fehlt in den Depends des .deb
T="$(mktemp -d)"
trap 'rm -rf "$T"' EXIT
curl -fsSL --retry 3 -o "$T/dvx.tar.xz" \
  "https://github.com/diasurgical/devilutionX/releases/download/$VERSION/devilutionx-linux-aarch64.tar.xz"
echo "$SHA256  $T/dvx.tar.xz" | sha256sum -c -
tar -xJf "$T/dvx.tar.xz" -C "$T" devilutionx.deb
chmod 644 "$T/devilutionx.deb"
export DEBIAN_FRONTEND=noninteractive
apt-get -y -q -o DPkg::Lock::Timeout=600 install --no-install-recommends "$T/devilutionx.deb" \
  || { apt-get -y -q update && apt-get -y -q -o DPkg::Lock::Timeout=600 install --no-install-recommends "$T/devilutionx.deb"; }
command -v devilutionx >/dev/null || test -x /usr/games/devilutionx
echo "DevilutionX $VERSION eingerichtet"
