#!/bin/bash
# Dave Box – ein frisches Raspberry Pi OS Lite (64 bit, Trixie) zur Dave Box machen.
#
# Auf dem Pi (per SSH oder an der Tastatur), mit Internet:
#   curl -fsSL https://raw.githubusercontent.com/ProD-byte/davebox/main/werkzeuge/pi/image/einrichten.sh | sudo bash
# oder aus einem vorhandenen Checkout:
#   sudo bash /opt/davebox/werkzeuge/pi/image/einrichten.sh
#
# Vorher mit dem Raspberry Pi Imager schreiben: "Raspberry Pi OS Lite (64-bit)",
# Benutzer "dave", Hostname "davebox", WLAN und SSH mit oeffentlichem Schluessel
# (Anleitung: werkzeuge/pi/image/README.md).
#
# Beliebig oft aufrufbar (idempotent). Dauert beim ersten Mal 20–40 Minuten,
# vor allem wegen DOSBox Staging, das hier aus dem Quelltext gebaut wird.
# Schalter (Umgebungsvariablen):
#   DAVEBOX_BENUTZER=dave      Benutzer der Box
#   DAVEBOX_ZWEIG=main         Zweig auf GitHub (Updates kommen von dort)
#   DAVEBOX_OHNE_DOSBOX=1      DOSBox-Bau ueberspringen
#   DAVEBOX_NEUSTART=1         am Ende neu starten

# Alles steht in einem Block: bash liest so das ganze Skript, bevor es losgeht
# (wichtig bei "curl | bash", sonst lesen apt & Co. den Rest des Skripts als Eingabe).
{
set -euo pipefail

BENUTZER="${DAVEBOX_BENUTZER:-dave}"
REPO="https://github.com/ProD-byte/davebox.git"
ZWEIG="${DAVEBOX_ZWEIG:-main}"
CODE=/opt/davebox
LOG=/var/log/davebox-einrichten.log
export DEBIAN_FRONTEND=noninteractive

exec > >(tee -a "$LOG") 2>&1
say()  { echo; echo "=== [davebox] $* ($(date +%H:%M:%S))"; }
warn() { echo "!!! [davebox] $*"; WARNUNGEN+=("$*"); }
WARNUNGEN=()

# ---------------------------------------------------------------- Vorpruefung
[ "$(id -u)" -eq 0 ] || { echo "Bitte als root starten: sudo bash $0" >&2; exit 1; }
[ "$(uname -m)" = "aarch64" ] || { echo "Das ist kein 64-bit-Pi-System ($(uname -m))." >&2; exit 1; }
id "$BENUTZER" >/dev/null 2>&1 || { echo "Benutzer '$BENUTZER' fehlt – im Raspberry Pi Imager anlegen." >&2; exit 1; }
HEIM="$(getent passwd "$BENUTZER" | cut -d: -f6)"
UID_B="$(id -u "$BENUTZER")"; GID_B="$(id -g "$BENUTZER")"
DATEN="$HEIM/davebox"
. /etc/os-release
[ "${VERSION_CODENAME:-}" = "trixie" ] || warn "Erwartet ist Pi OS auf Trixie-Basis, hier ist '${VERSION_CODENAME:-?}'. Es geht trotzdem weiter."
als_benutzer() { sudo -u "$BENUTZER" -H "$@"; }

say "Dave Box wird eingerichtet (Benutzer $BENUTZER, Log: $LOG)"

# Der Pi hat keine Batterie-Uhr: ohne richtige Zeit lehnt apt die Paketquellen ab ("Not live until …")
timedatectl set-ntp true >/dev/null 2>&1 || true
for i in $(seq 1 60); do
  [ "$(timedatectl show -p NTPSynchronized --value 2>/dev/null)" = "yes" ] && break
  [ "$i" = 1 ] && echo "Warte auf die Uhrzeit aus dem Internet …"
  sleep 2
done
[ "$(timedatectl show -p NTPSynchronized --value 2>/dev/null)" = "yes" ] || warn "Uhrzeit nicht synchronisiert ($(date)) – apt kann Paketquellen ablehnen."

# ---------------------------------------------------------------- Pakete
say "Paketlisten und Updates"
apt-get update
apt-get -y full-upgrade

say "Pakete installieren"
PAKETE=(
  # Oberflaeche: labwc (Kiosk, kann Fenster wechseln), Steuerung, Drehung, Browser
  labwc wlrctl wlr-randr xwayland chromium fonts-dejavu fonts-noto-color-emoji
  # schlanker Browser (WPE WebKit, ~200 MB weniger RAM als Chromium) mit Ton/Video fuer YouTube
  cog gstreamer1.0-plugins-base gstreamer1.0-plugins-good gstreamer1.0-libav gstreamer1.0-pipewire
  # Ton
  pipewire pipewire-pulse pipewire-alsa wireplumber alsa-utils libspa-0.2-bluetooth
  # Netz, Bluetooth, Fernwartung
  network-manager polkitd bluez openssh-server avahi-daemon
  # Fernbedienung: Bildschirm live im Browser (nur ueber SSH-Tunnel erreichbar)
  wayvnc novnc python3-websockify
  # Notbremse bei vollem Speicher (statt Einfrieren)
  earlyoom
  # Werkzeuge der Box
  git curl 7zip util-linux libinput-tools cloud-guest-utils
  python3 python3-pip python3-venv python3-evdev python3-pil
  # Spiele
  scummvm
)
FEHLT=()
for p in "${PAKETE[@]}"; do
  apt-get install -y --no-install-recommends "$p" >/dev/null 2>&1 || FEHLT+=("$p")
done
# Namen, die je nach Version anders heissen: Ersatzpaket versuchen
ersatz() {   # ersatz <fehlendes Paket> <Ersatz>
  local neu=() x gefunden=0
  for x in "${FEHLT[@]}"; do if [ "$x" = "$1" ]; then gefunden=1; else neu+=("$x"); fi; done
  [ "$gefunden" = 1 ] || return 0
  if apt-get install -y --no-install-recommends "$2" >/dev/null 2>&1; then FEHLT=("${neu[@]}"); fi
}
ersatz chromium chromium-browser
ersatz 7zip p7zip-full
# Chromium-Richtlinien fuer den Kiosk: kein Uebersetzer, kein Kennwort-Speichern, keine Hinweise.
# (Startschalter wie --disable-features=Translate ignoriert Chromium inzwischen teils.)
for d in /etc/chromium/policies/managed /etc/chromium-browser/policies/managed; do
  install -d "$d"
  cat > "$d/davebox.json" <<'POLICY'
{
  "TranslateEnabled": false,
  "PasswordManagerEnabled": false,
  "AutofillAddressEnabled": false,
  "AutofillCreditCardEnabled": false,
  "BrowserSignin": 0,
  "SyncDisabled": true,
  "PromotionsEnabled": false,
  "DefaultBrowserSettingEnabled": false,
  "MetricsReportingEnabled": false,
  "SpellcheckEnabled": false
}
POLICY
done
for p in "${FEHLT[@]}"; do
  if [ -n "$p" ]; then warn "Paket $p liess sich nicht installieren."; fi
done

# ---------------------------------------------------------------- Code von GitHub
say "Dave-Box-Code nach $CODE (git, Zweig $ZWEIG)"
if [ -d "$CODE/.git" ]; then
  chown -R "$BENUTZER:$BENUTZER" "$CODE"
  als_benutzer git -C "$CODE" fetch --quiet origin "$ZWEIG"
  als_benutzer git -C "$CODE" merge --ff-only --quiet "origin/$ZWEIG" || warn "Code hat lokale Aenderungen – nicht aktualisiert."
else
  rm -rf "$CODE"; mkdir -p "$CODE"; chown "$BENUTZER:$BENUTZER" "$CODE"
  als_benutzer git clone --quiet --branch "$ZWEIG" "$REPO" "$CODE"
fi
BILD="$CODE/werkzeuge/pi/image"
# Ausfuehrbar-Bits sind keine "eigenen Aenderungen": sonst haelt die Box chmod fuer geaenderten Code
# und verweigert jedes Update (updates.py prueft git status).
als_benutzer git -C "$CODE" config core.fileMode false
chmod +x "$BILD"/*.sh

# ---------------------------------------------------------------- Daten
say "Datenordner $DATEN"
install -d -o "$BENUTZER" -g "$BENUTZER" "$DATEN" "$DATEN/pylibs"
install -d -m 755 /media/davebox

# ---------------------------------------------------------------- Rechte
say "Gruppen und sudo-Regeln"
for g in video render input audio plugdev netdev bluetooth; do
  if getent group "$g" >/dev/null; then usermod -aG "$g" "$BENUTZER"; fi
done
MOUNT="$(command -v mount)"; UMOUNT="$(command -v umount)"; MKDIR="$(command -v mkdir)"; SYSCTL="$(command -v systemctl)"
cat > /etc/sudoers.d/davebox <<EOF
# Dave Box: nur diese Befehle darf der Server ohne Passwort als root ausfuehren
$BENUTZER ALL=(root) NOPASSWD: $MKDIR -p /media/davebox/*
$BENUTZER ALL=(root) NOPASSWD: $MOUNT -o uid=$UID_B\,gid=$GID_B /dev/sd* /media/davebox/*
$BENUTZER ALL=(root) NOPASSWD: $UMOUNT /media/davebox/*
$BENUTZER ALL=(root) NOPASSWD: $SYSCTL reboot, $SYSCTL poweroff
# Ersteinrichtung: WLAN-Land setzen, Netz einschalten (Skripte gehoeren root, Argumente geprueft)
$BENUTZER ALL=(root) NOPASSWD: /usr/local/sbin/davebox-wlan-land
$BENUTZER ALL=(root) NOPASSWD: /usr/local/sbin/davebox-netz-an nach
EOF
chmod 440 /etc/sudoers.d/davebox
visudo -cf /etc/sudoers.d/davebox >/dev/null || { rm -f /etc/sudoers.d/davebox; warn "sudo-Regel fehlerhaft – entfernt."; }

# ---------------------------------------------------------------- Bausteine aus dem Repo
# WLAN aus der Oberflaeche aendern: der Server laeuft als user-Dienst und gilt fuer polkit
# nicht als "aktive Sitzung" -> NetworkManager wuerde "Not authorized" melden.
install -d /etc/polkit-1/rules.d
cat > /etc/polkit-1/rules.d/50-davebox-netz.rules <<'POLKIT'
// Dave Box: Mitglieder von netdev duerfen NetworkManager steuern (WLAN waehlen, Profile anlegen)
polkit.addRule(function(action, subject) {
  if (action.id.indexOf("org.freedesktop.NetworkManager.") === 0 && subject.isInGroup("netdev")) {
    return polkit.Result.YES;
  }
});
POLKIT

# Netz unter allen Umstaenden an: vor NetworkManager Sperren aufheben, danach Funk an, Land, LAN.
# Ersetzt den alten davebox-wlan-an.service aus firstrun.sh/wlanfix.sh (fest DE).
install -m 755 "$CODE/werkzeuge/pi/image/netz-an.sh" /usr/local/sbin/davebox-netz-an
install -m 755 "$CODE/werkzeuge/pi/image/wlan-land.sh" /usr/local/sbin/davebox-wlan-land
install -d -m 755 /etc/davebox
[ -s /etc/davebox/wlan-land ] || echo DE > /etc/davebox/wlan-land
cat > /etc/systemd/system/davebox-netz-vor.service <<'UNIT'
[Unit]
Description=Dave Box: Netz-Sperren vor NetworkManager aufheben
DefaultDependencies=no
After=local-fs.target systemd-rfkill.service
Before=NetworkManager.service network-pre.target
Wants=network-pre.target
[Service]
Type=oneshot
ExecStart=/usr/local/sbin/davebox-netz-an vor
[Install]
WantedBy=multi-user.target
UNIT
cat > /etc/systemd/system/davebox-wlan-an.service <<'UNIT'
[Unit]
Description=Dave Box: LAN und WLAN einschalten (Land aus /etc/davebox/wlan-land)
After=NetworkManager.service
Wants=NetworkManager.service
[Service]
Type=oneshot
ExecStart=/usr/local/sbin/davebox-netz-an nach
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable NetworkManager davebox-netz-vor.service davebox-wlan-an.service >/dev/null 2>&1
systemctl unmask NetworkManager >/dev/null 2>&1 || true

# Rettungsweg: WLAN aus davebox-wlan.txt auf der Bootpartition (root-eigene Kopie, nicht aus /opt)
install -m 755 "$CODE/werkzeuge/pi/image/wlan-datei.sh" /usr/local/sbin/davebox-wlan-datei
install -m 644 "$CODE/werkzeuge/pi/image/davebox-wlan-datei.service" /etc/systemd/system/
systemctl enable davebox-wlan-datei.service >/dev/null 2>&1

# Notbremse: bei knappem Speicher zuerst Chromium beenden (der Kiosk startet ihn sofort neu),
# nie Server, Oberflaeche, DOSBox oder SSH. Und Protokolle dauerhaft (fuer die Fehlersuche).
cat > /etc/default/earlyoom <<'OOM'
EARLYOOM_ARGS="-m 6 -s 10 -r 0 --prefer '^(chromium|chrome|WPEWebProcess|7z|7zz)$' --avoid '^(labwc|python3|dosbox|scummvm|sshd|systemd|wayvnc|Xwayland)$'"
OOM
systemctl enable earlyoom >/dev/null 2>&1; systemctl restart earlyoom >/dev/null 2>&1 || true
# Debian startet mit fluidsynth einen MIDI-Dienst fuer jeden Benutzer - DOSBox hat FluidSynth selbst
systemctl --global disable fluidsynth.service >/dev/null 2>&1 || true
install -d /var/log/journal
systemd-tmpfiles --create --prefix /var/log/journal >/dev/null 2>&1 || true
systemctl restart systemd-journald >/dev/null 2>&1 || true

say "SSH"
if [ -s "$HEIM/.ssh/authorized_keys" ] || [ -s "$CODE/werkzeuge/pi/authorized_keys" ]; then
  bash "$CODE/werkzeuge/pi_ssh_einrichten.sh" "$BENUTZER" || warn "SSH-Baustein meldet einen Fehler."
else
  # ohne Schluessel NICHT auf "nur Schluessel" umstellen, sonst sperrt man sich aus
  systemctl enable --now ssh avahi-daemon >/dev/null 2>&1 || true
  warn "Kein SSH-Schluessel bei $BENUTZER – SSH bleibt mit Passwort. Schluessel im Imager eintragen und Skript erneut starten."
fi

say "Gamepads"
bash "$CODE/werkzeuge/pi/controller/installieren.sh" "$BENUTZER" || warn "Controller-Baustein meldet einen Fehler."

say "Bildschirm und Touch"
bash "$CODE/werkzeuge/pi/anzeige/installieren.sh" "$BENUTZER" || warn "Anzeige-Baustein meldet einen Fehler."

# ---------------------------------------------------------------- DOSBox Staging
if [ "${DAVEBOX_OHNE_DOSBOX:-0}" != "1" ]; then
  say "DOSBox Staging (arm64) bauen"
  bash "$BILD/dosbox_bauen.sh" "$CODE/dosbox/linux" || warn "DOSBox Staging liess sich nicht bauen – ohne DOSBox laufen keine Spiele."
fi

# ---------------------------------------------------------------- Python-Zusatz (KI-Helfer)
say "Python-Pakete fuer KI-Helfer und Offline-Uebersetzer (anthropic, ctranslate2, sentencepiece)"
als_benutzer python3 -m pip install --quiet --upgrade --target "$DATEN/pylibs" --break-system-packages \
  anthropic ctranslate2 sentencepiece \
  || warn "Python-Pakete liessen sich nicht installieren – das Nachruesten (Schritt 0003) versucht es noch einmal."
# Die Uebersetzer-Modelle (Englisch<->Deutsch) holt Nachruest-Schritt 0003 weiter unten.

# ---------------------------------------------------------------- Sitzung: Autologin -> labwc -> Kiosk
say "Autostart: Anmeldung, labwc, Server, Oberflaeche"
install -d /etc/systemd/system/getty@tty1.service.d
cat > /etc/systemd/system/getty@tty1.service.d/davebox.conf <<EOF
[Service]
ExecStart=
ExecStart=-/sbin/agetty --autologin $BENUTZER --noclear %I \$TERM
EOF
systemctl set-default multi-user.target >/dev/null
# Pi OS Lite liefert getty@tty1 abgeschaltet aus (bis ein Benutzer angelegt ist) -> einschalten
systemctl enable getty@tty1.service >/dev/null 2>&1

PROFIL="$HEIM/.bash_profile"
touch "$PROFIL"
if ! grep -q "davebox-kiosk" "$PROFIL"; then
  cat >> "$PROFIL" <<'EOF'

# davebox-kiosk: auf dem ersten Bildschirm direkt die Dave Box starten
if [ -z "${WAYLAND_DISPLAY:-}" ] && [ "$(tty)" = "/dev/tty1" ]; then
  exec labwc > "$HOME/.cache/labwc.log" 2>&1
fi
EOF
fi
chown "$BENUTZER:$BENUTZER" "$PROFIL"

install -d -o "$BENUTZER" -g "$BENUTZER" "$HEIM/.config" "$HEIM/.config/labwc" "$HEIM/.config/systemd/user" "$HEIM/.cache"
for f in rc.xml autostart environment; do
  install -m 644 -o "$BENUTZER" -g "$BENUTZER" "$BILD/labwc/$f" "$HEIM/.config/labwc/$f"
done
install -m 644 -o "$BENUTZER" -g "$BENUTZER" "$BILD/davebox.service" "$HEIM/.config/systemd/user/davebox.service"
# Fernbedienung (wayvnc + noVNC) nur auf 127.0.0.1; Pi-OS-eigenen wayvnc (lauscht im ganzen Netz) aus
for f in davebox-fern-vnc.service davebox-fern-web.service; do
  install -m 644 -o "$BENUTZER" -g "$BENUTZER" "$BILD/fern/$f" "$HEIM/.config/systemd/user/$f"
done
systemctl disable --now wayvnc.service wayvnc-control.service >/dev/null 2>&1 || true
# user-Dienst registrieren (laeuft erst in der Sitzung, gestartet aus labwc/autostart)
loginctl enable-linger "$BENUTZER" >/dev/null 2>&1 || true
als_benutzer XDG_RUNTIME_DIR="/run/user/$UID_B" systemctl --user daemon-reload >/dev/null 2>&1 || true

# ---------------------------------------------------------------- Nachruesten nach Updates
# Systemaenderungen (Pakete, Dienste, Regeln) kommen per git pull nicht an -> nummerierte Schritte
# in werkzeuge/pi/nachruesten/schritte/, ausgefuehrt von davebox-nachruesten.service (root).
# Hier einrichten und einmal laufen lassen: merkt sich alle Schritte als erledigt.
say "Nachruesten nach Updates einrichten"
bash "$CODE/werkzeuge/pi/nachruesten/installieren.sh" "$BENUTZER" || warn "Nachruesten liess sich nicht einrichten."
/usr/local/sbin/davebox-nachruesten || warn "Nachruesten meldet einen Fehler (journalctl -u davebox-nachruesten)."

# ---------------------------------------------------------------- Erstbefuellung
# Demoszene-Klassiker werden bewusst NICHT vorinstalliert: die holt sich jeder selbst (Menue "Demoszene").

# ---------------------------------------------------------------- Pruefung
say "Pruefung"
pruefe() { if eval "$2" >/dev/null 2>&1; then echo "  ok    $1"; else echo "  FEHLT $1"; WARNUNGEN+=("Pruefung: $1"); fi; }
pruefe "DOSBox Staging"        "LD_BIND_NOW=1 $CODE/dosbox/linux/dosbox --version"
pruefe "ScummVM"               "command -v scummvm || test -x /usr/games/scummvm"
pruefe "labwc + wlrctl"        "command -v labwc && command -v wlrctl"
pruefe "Chromium"              "command -v chromium || command -v chromium-browser"
pruefe "cog (schlanker Browser)" "command -v cog && ls /usr/lib/*/gstreamer-1.0/libgstlibav.so"   # H.264-Decoder (gst-inspect fehlt auf Lite)
pruefe "Chromium ohne Uebersetzer" "[ -f /etc/chromium/policies/managed/davebox.json ]"
pruefe "Lautstaerke (wpctl)"   "command -v wpctl"
pruefe "WLAN (nmcli)"          "command -v nmcli"
pruefe "Bluetooth"             "command -v bluetoothctl"
pruefe "7-Zip"                 "command -v 7zz || command -v 7z"
pruefe "uinput fuer Gamepads"  "[ -f /etc/udev/rules.d/60-davebox-uinput.rules ]"
pruefe "Gamepads lesen (evdev)" "python3 -c 'import evdev' && id -nG $BENUTZER | grep -qw input"
pruefe "xpadneo (Xbox per Bluetooth)" "dkms status 2>/dev/null | grep -i xpadneo | grep -q installed"
pruefe "Bluetooth startet von selbst" "systemctl is-enabled bluetooth"
pruefe "sudo-Regel"            "[ -f /etc/sudoers.d/davebox ]"
pruefe "Server-Code lesbar"    "python3 -c 'import ast,sys; ast.parse(open(sys.argv[1]).read())' $CODE/server.py"
pruefe "WLAN-Rechte (polkit)"    "[ -f /etc/polkit-1/rules.d/50-davebox-netz.rules ]"
pruefe "WLAN-Rettungsdatei"     "systemctl is-enabled davebox-wlan-datei"
pruefe "Netz immer an (LAN+WLAN)" "systemctl is-enabled davebox-netz-vor && systemctl is-enabled davebox-wlan-an && systemctl is-enabled NetworkManager"
pruefe "WLAN-Land waehlbar"     "[ -x /usr/local/sbin/davebox-wlan-land ] && grep -q davebox-wlan-land /etc/sudoers.d/davebox"
pruefe "Fernbedienung (noVNC)"   "[ -d /usr/share/novnc ] && command -v wayvnc && ! systemctl is-enabled wayvnc.service"
pruefe "Speicher-Notbremse"     "systemctl is-enabled earlyoom"
pruefe "Protokolle dauerhaft"   "[ -d /var/log/journal ]"
pruefe "Anmeldung tty1 an"       "systemctl is-enabled getty@tty1"
pruefe "Nachruesten nach Updates" "systemctl is-enabled davebox-nachruesten && [ -f /etc/sudoers.d/davebox-nachruesten ]"
pruefe "Autostart (labwc)"     "[ -f $HEIM/.config/labwc/autostart ]"

echo
if [ ${#WARNUNGEN[@]} -eq 0 ]; then
  say "FERTIG – alles eingerichtet. Neustart: sudo reboot"
else
  say "FERTIG mit ${#WARNUNGEN[@]} Hinweis(en):"
  for w in "${WARNUNGEN[@]}"; do echo "  - $w"; done
fi
echo "Version: $(als_benutzer git -C "$CODE" log -1 --format='%h %cs %s' || true)"
if [ "${DAVEBOX_NEUSTART:-0}" = "1" ]; then say "Neustart in 5 s"; sleep 5; reboot; fi
exit 0
} < /dev/null
