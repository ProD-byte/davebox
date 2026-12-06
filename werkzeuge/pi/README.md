# Fernwartung der Dave Box per SSH

Damit kann man sich (und Claude) vom PC aus über das WLAN auf die Dave Box
(Raspberry Pi 5) einloggen und dort arbeiten. Anmeldung **nur mit Schlüssel** –
Passwort-Login und root-Login sind abgeschaltet.

## Dateien

| Datei | Zweck |
|---|---|
| `../pi_ssh_einrichten.sh` | Einrichtung auf dem Pi (als root, beliebig oft ausführbar) |
| `authorized_keys` | **öffentliche** Schlüssel, die sich anmelden dürfen – persönlich, nicht im Repo; Vorlage: `authorized_keys.beispiel` |

Hier gehören nur `*.pub`-Inhalte hinein, nie ein privater Schlüssel. Das Skript
bricht ab, wenn es einen findet.

## Auf dem Pi einrichten (bzw. beim Image-Bau)

```
sudo ./werkzeuge/pi_ssh_einrichten.sh          # Benutzer: dave
sudo ./werkzeuge/pi_ssh_einrichten.sh anderer  # anderer Benutzer
```

Das Skript
- installiert `openssh-server` und `avahi-daemon` und schaltet beide ein,
- schreibt `/etc/ssh/sshd_config.d/davebox.conf` (`PasswordAuthentication no`,
  `KbdInteractiveAuthentication no`, `PermitRootLogin no`) und entschärft
  widersprechende Zeilen in anderen Drop-ins (z. B. `50-cloud-init.conf`),
- prüft die Konfiguration mit `sshd -t`, bevor der Dienst neu startet,
- trägt die Schlüssel aus `authorized_keys` in `~dave/.ssh/authorized_keys` ein
  (Ordner 700, Datei 600, keine Doppelten),
- setzt den Hostnamen `davebox` → im Heimnetz als `davebox.local` erreichbar.

Im chroot des Image-Baus (ohne laufendes systemd) werden die Dienste nur
eingeschaltet und starten beim ersten Booten.

## Am PC

Am PC in `~/.ssh/config` (Windows: `%USERPROFILE%\.ssh\config`) eintragen:

```
Host davebox
    HostName davebox.local
    # HostName 192.168.178.XX
    User dave
    IdentityFile ~/.ssh/id_ed25519
```

`.local`-Namen gehen unter Windows nicht immer. Sobald die Box im WLAN ist,
ihre IP ablesen (Dave-Menü → Einstellungen → **Fernwartung**) und in der Config
`HostName` auf diese IP setzen. Danach reicht:

```
ssh davebox
```

Nach einem neu geschriebenen SD-Image hat die Box neue Host-Schlüssel. SSH
warnt dann – den alten Eintrag einmal entfernen: `ssh-keygen -R davebox.local`
(bzw. `-R <IP>`).

## Weiteren PC freischalten

Dessen `id_ed25519.pub` als neue Zeile in `authorized_keys` anhängen und das
Skript auf der Box erneut laufen lassen.

## Anzeige in der Oberfläche

Einstellungen → **Fernwartung** zeigt, ob der SSH-Dienst läuft, die aktuelle
IP und den fertigen Befehl `ssh dave@<ip>` (Server: `fernwartung.py`,
`/api/fernwartung`; Web: `web/fernwartung.js`). In der Vorschau am Windows-PC
steht dort „nicht verfügbar“.


# Updates von GitHub

Der Code der Box ist ein Git-Klon von `https://github.com/ProD-byte/davebox` (öffentlich, Branch `main`).
Updates spielt man über **Dave-Menü → Einstellungen → Updates** ein: die Box holt den neuen
Stand (`git pull --ff-only`) und startet ihren Server neu. Das geht nur, wenn kein Spiel und
kein Download läuft; wurde auf der Box am Code etwas geändert, bricht das Update ab.

Beim Image-Bau den Code so holen – ein Schlüssel ist nicht nötig, das Repo ist öffentlich:

```
git clone https://github.com/ProD-byte/davebox.git
```

## Nur für private Forks: Lese-Zugang per Deploy-Key

Wer die Box aus einem **privaten** Repo aktualisieren will, richtet einmal je Box (als Benutzer `dave`) ein:

```
./werkzeuge/pi/update_zugang_einrichten.sh
```

Die Box erzeugt dabei ihren **eigenen** Schlüssel (`~/.ssh/davebox_github`, verlässt den Pi nie)
und zeigt den öffentlichen Teil an. Den trägst du einmal auf GitHub ein:
Repo → Settings → Deploy keys → *Add deploy key*, **ohne** „Allow write access“.
Danach das Skript noch einmal starten – es prüft den Zugang. In `REPO=` im Skript den eigenen
Fork eintragen.