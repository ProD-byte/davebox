#!/bin/bash
# Update-Zugang der Dave Box zu einem PRIVATEN GitHub-Repo einrichten (nur fuer private Forks –
# das offizielle Repo ProD-byte/davebox ist oeffentlich, dort braucht es keinen Schluessel).
#
# Laeuft AUF DEM PI als Benutzer dave (nicht root), im Code-Ordner der Box (Git-Klon):
#     ./werkzeuge/pi/update_zugang_einrichten.sh
#
# Was passiert:
#  1. Die Box erzeugt ihren EIGENEN Schluessel ~/.ssh/davebox_github (verlaesst den Pi nie).
#  2. Er wird nur fuer github.com benutzt (Host-Alias "github-davebox" in ~/.ssh/config).
#  3. Das Git-Ziel "origin" zeigt danach auf git@github-davebox:ProD-byte/davebox.git
#  4. Der OEFFENTLICHE Schluessel wird angezeigt -> auf GitHub als Deploy-Key eintragen
#     (Repo -> Settings -> Deploy keys -> Add deploy key, "Allow write access" NICHT ankreuzen).
#     Damit darf die Box nur lesen – nur dieses eine Repo.
# Beliebig oft ausfuehrbar; ein vorhandener Schluessel bleibt.
set -euo pipefail

REPO="ProD-byte/davebox"
ALIAS="github-davebox"
SCHLUESSEL="$HOME/.ssh/davebox_github"
# GitHubs veroeffentlichter ed25519-Host-Schluessel (docs.github.com -> "GitHub's SSH key fingerprints")
GITHUB_FP="SHA256:+DiY3wvvV6TuJJhbpZisF/zLDA0zPMSvHdkr4UvCOqU"
CODE="$(cd "$(dirname "$0")/../.." && pwd)"

if [ "$(id -u)" = 0 ]; then
    echo "Bitte als normaler Benutzer (dave) ausfuehren, nicht als root." >&2
    exit 1
fi
command -v git >/dev/null || { echo "git fehlt: sudo apt install git" >&2; exit 1; }
[ -d "$CODE/.git" ] || { echo "$CODE ist kein Git-Klon." >&2; exit 1; }

mkdir -p "$HOME/.ssh"; chmod 700 "$HOME/.ssh"

# 1. eigener Schluessel
if [ ! -f "$SCHLUESSEL" ]; then
    ssh-keygen -q -t ed25519 -N "" -C "davebox-update@$(hostname)" -f "$SCHLUESSEL"
fi
chmod 600 "$SCHLUESSEL"

# 2. GitHub als bekannten Host eintragen – nur wenn der Fingerabdruck stimmt
if ! ssh-keygen -F github.com -f "$HOME/.ssh/known_hosts" >/dev/null 2>&1; then
    tmp="$(mktemp)"
    ssh-keyscan -t ed25519 github.com > "$tmp" 2>/dev/null
    if ssh-keygen -lf "$tmp" | grep -q "$GITHUB_FP"; then
        cat "$tmp" >> "$HOME/.ssh/known_hosts"
    else
        echo "Achtung: github.com meldet einen unerwarteten Schluessel – abgebrochen." >&2
        rm -f "$tmp"; exit 1
    fi
    rm -f "$tmp"
fi

# 3. Host-Alias, damit nur dieser Schluessel fuer das Repo benutzt wird
if ! grep -q "^Host $ALIAS\$" "$HOME/.ssh/config" 2>/dev/null; then
    cat >> "$HOME/.ssh/config" <<EOF

Host $ALIAS
    HostName github.com
    User git
    IdentityFile $SCHLUESSEL
    IdentitiesOnly yes
EOF
    chmod 600 "$HOME/.ssh/config"
fi
git -C "$CODE" remote set-url origin "git@$ALIAS:$REPO.git" 2>/dev/null \
    || git -C "$CODE" remote add origin "git@$ALIAS:$REPO.git"

# 4. pruefen bzw. Anleitung zeigen
if git -C "$CODE" ls-remote --exit-code origin main >/dev/null 2>&1; then
    echo "Update-Zugang funktioniert. Updates: Dave-Menue -> Einstellungen -> Updates."
else
    echo
    echo "Noch ein Schritt (einmalig, am PC im Browser):"
    echo "  https://github.com/$REPO/settings/keys -> 'Add deploy key'"
    echo "  Titel: Dave Box $(hostname)   –   'Allow write access' NICHT ankreuzen"
    echo "  Schluessel (diese eine Zeile kopieren):"
    echo
    cat "$SCHLUESSEL.pub"
    echo
    echo "Danach dieses Skript noch einmal starten – es prueft dann den Zugang."
fi
