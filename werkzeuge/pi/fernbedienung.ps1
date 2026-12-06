# Dave Box - Bildschirm des Pi live im Browser sehen und bedienen.
#
#   powershell -ExecutionPolicy Bypass -File fernbedienung.ps1 [ssh-ziel]   (Standard: davebox)
#
# Baut einen SSH-Tunnel zum Pi (Port 6080) und oeffnet noVNC im Browser. Der Pi stellt das
# Bild nur auf sich selbst bereit; ohne SSH-Zugang kommt niemand im Netz daran.
# Reisst die Verbindung ab (Pi neu gestartet, WLAN weg), baut das Skript sie von selbst
# wieder auf; noVNC verbindet sich dann ebenfalls neu. Strg+C beendet die Fernbedienung.
param([string]$Ziel = "davebox")

$url = "http://127.0.0.1:6080/vnc.html?autoconnect=true&resize=scale&reconnect=true&reconnect_delay=3000"
$offen = $false
Write-Host "Fernbedienung fuer $Ziel - Strg+C beendet sie."
while ($true) {
    $ssh = Start-Process ssh -ArgumentList "-N", "-o", "ExitOnForwardFailure=yes", "-o", "ServerAliveInterval=10",
        "-o", "ServerAliveCountMax=3", "-o", "ConnectTimeout=8", "-L", "6080:127.0.0.1:6080", $Ziel -NoNewWindow -PassThru
    Start-Sleep -Seconds 3
    if (-not $ssh.HasExited) {
        Write-Host "$(Get-Date -Format HH:mm:ss)  verbunden"
        if (-not $offen) { Start-Process $url; $offen = $true }
        $ssh.WaitForExit()
    }
    Write-Host "$(Get-Date -Format HH:mm:ss)  Verbindung weg - neuer Versuch in 5 s ..."
    Start-Sleep -Seconds 5
}
