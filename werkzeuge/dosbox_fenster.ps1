# Testwerkzeug fuer die Dave Box am PC:
#   foto  <datei.png>        - Bildschirmfoto nur vom DOSBox-Fenster
#   tasten "<SendKeys-Text>"  - Tasten an das DOSBox-Fenster schicken
param([string]$Aktion = "foto", [string]$Wert = "", [string]$Prozess = "dosbox")
Add-Type -AssemblyName System.Drawing, System.Windows.Forms
Add-Type @"
using System; using System.Runtime.InteropServices;
public class Fenster {
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L, T, R, B; }
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int n);
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
  [DllImport("user32.dll")] public static extern void mouse_event(uint f, uint x, uint y, uint d, IntPtr e);
  [DllImport("user32.dll")] public static extern void keybd_event(byte vk, byte scan, uint f, IntPtr e);
  [DllImport("user32.dll")] public static extern uint MapVirtualKey(uint code, uint typ);
}
"@
[Fenster]::SetProcessDPIAware() | Out-Null
$p = Get-Process $Prozess -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 } | Select-Object -First 1
if (-not $p) { Write-Output "KEIN FENSTER VON $Prozess"; exit 1 }
$h = $p.MainWindowHandle
[Fenster]::ShowWindow($h, 9) | Out-Null
[Fenster]::SetForegroundWindow($h) | Out-Null
Start-Sleep -Milliseconds 300
if ($Aktion -eq "taste") {
  # gehaltene Taste(n): virtuelle Tastencodes, z.B. "13" (Enter), "27" (Esc), "40" (runter); mehrere mit Komma
  foreach ($vk in $Wert.Split(",")) {
    $c = [byte][int]$vk; $sc = [byte][Fenster]::MapVirtualKey($c, 0)
    [Fenster]::keybd_event($c, $sc, 0, [IntPtr]::Zero); Start-Sleep -Milliseconds 120
    [Fenster]::keybd_event($c, $sc, 2, [IntPtr]::Zero); Start-Sleep -Milliseconds 250
  }
  Write-Output "Taste(n): $Wert"; exit 0
}
if ($Aktion -eq "klick") {
  # Klick relativ zum Fenster-Bild (Koordinaten wie im Foto): "x,y"
  $r0 = New-Object Fenster+RECT; [Fenster]::GetWindowRect($h, [ref]$r0) | Out-Null
  $xy = $Wert.Split(","); [Fenster]::SetCursorPos($r0.L + [int]$xy[0], $r0.T + [int]$xy[1]) | Out-Null
  Start-Sleep -Milliseconds 150
  [Fenster]::mouse_event(2, 0, 0, 0, [IntPtr]::Zero); Start-Sleep -Milliseconds 120; [Fenster]::mouse_event(4, 0, 0, 0, [IntPtr]::Zero)
  Write-Output "Klick: $Wert"; exit 0
}
if ($Aktion -eq "tasten") {
  [System.Windows.Forms.SendKeys]::SendWait($Wert)
  Write-Output "gesendet: $Wert"
  exit 0
}
$r = New-Object Fenster+RECT
[Fenster]::GetWindowRect($h, [ref]$r) | Out-Null
$b = New-Object System.Drawing.Bitmap ($r.R - $r.L), ($r.B - $r.T)
$g = [System.Drawing.Graphics]::FromImage($b)
$g.CopyFromScreen($r.L, $r.T, 0, 0, $b.Size)
$b.Save($Wert, [System.Drawing.Imaging.ImageFormat]::Png)
Write-Output "$Wert ($($b.Width)x$($b.Height)) Titel: $($p.MainWindowTitle)"
