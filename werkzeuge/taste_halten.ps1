# Testwerkzeug: haelt eine Taste (Standard F12) fuer N Sekunden gedrueckt
param([int]$Taste = 0x7B, [double]$Sekunden = 2.5)
Add-Type @"
using System; using System.Runtime.InteropServices;
public class Taste { [DllImport("user32.dll")] public static extern void keybd_event(byte vk, byte scan, uint flags, UIntPtr extra); }
"@
[Taste]::keybd_event([byte]$Taste, 0, 0, [UIntPtr]::Zero)
Start-Sleep -Milliseconds ([int]($Sekunden * 1000))
[Taste]::keybd_event([byte]$Taste, 0, 2, [UIntPtr]::Zero)
Write-Output "Taste $Taste $Sekunden s gehalten"
