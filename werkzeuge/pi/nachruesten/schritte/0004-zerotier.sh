# Freunde-Netz: ZeroTier One aus der offiziellen ZeroTier-Paketquelle installieren und der Box
# erlauben, den Dienst zu steuern (Schluessel als ~/.zeroTierOneAuthToken, nur fuer den Box-Benutzer lesbar).
# Paketquelle signiert mit dem ZeroTier-Schluessel 74A5E9C458E1A431F1DA57A71657198823E52A61 (liegt im Repo).
if ! dpkg-query -W -f='${Status}' zerotier-one 2>/dev/null | grep -q "install ok installed"; then
  pakete gpg ca-certificates
  . /etc/os-release
  install -d /usr/share/keyrings
  gpg --batch --yes --dearmor -o /usr/share/keyrings/zerotier.gpg < "$NR_BAUM/werkzeuge/pi/nachruesten/zerotier-schluessel.asc"
  chmod 644 /usr/share/keyrings/zerotier.gpg
  echo "deb [signed-by=/usr/share/keyrings/zerotier.gpg] https://download.zerotier.com/debian/$VERSION_CODENAME $VERSION_CODENAME main" \
    > /etc/apt/sources.list.d/zerotier.list
  apt-get -q -o DPkg::Lock::Timeout=600 update
  pakete zerotier-one
else
  echo "ZeroTier One schon da"
fi
systemctl enable --now zerotier-one
for _ in $(seq 1 30); do [ -s /var/lib/zerotier-one/authtoken.secret ] && break; sleep 1; done
[ -s /var/lib/zerotier-one/authtoken.secret ] || { echo "ZeroTier-Schluessel fehlt" >&2; exit 1; }
install -m 600 -o "$NR_BENUTZER" -g "$(id -gn "$NR_BENUTZER")" /var/lib/zerotier-one/authtoken.secret "$NR_HEIM/.zeroTierOneAuthToken"
echo "Freunde-Netz bereit"
