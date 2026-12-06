# Dave Box - Bildschirm des Pi live im Browser sehen und bedienen.
#
#   powershell -ExecutionPolicy Bypass -File fernbedienung.ps1 [ssh-ziel]   (Standard: davebox)
#
# Baut einen SSH-Tunnel zum Pi (Port 6080) und oeffnet noVNC im Browser. Der Pi stellt das
# Bild nur auf sich selbst bereit; ohne SSH-Zugang kommt niemand im Netz daran.
# Fenster offen lassen, solange die Fernbedienung laufen soll. Strg+C beendet sie.
param([string]$Ziel = "davebox")

$url = "http://127.0.0.1:6080/vnc.html?autoconnect=true&resize=scale&reconnect=true"
Write-Host "Tunnel zu $Ziel wird aufgebaut ..."
$ssh = Start-Process ssh -ArgumentList "-N", "-o", "ExitOnForwardFailure=yes", "-L", "6080:127.0.0.1:6080", $Ziel -NoNewWindow -PassThru
Start-Sleep -Seconds 3
if ($ssh.HasExited) {
    Write-Host "Der Tunnel liess sich nicht aufbauen (Pi aus? SSH-Schluessel? Port 6080 schon belegt?)."
    exit 1
}
Start-Process $url
Write-Host "Fernbedienung laeuft: $url"
Write-Host "Zum Beenden Strg+C druecken."
try { Wait-Process -Id $ssh.Id } finally { if (-not $ssh.HasExited) { Stop-Process -Id $ssh.Id } }
