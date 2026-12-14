; Dave Box – Windows-Installer (Inno Setup 6)
; Wird von paket/windows/bauen.py aufgerufen:
;   ISCC.exe /DQuelle=<vorbereiteter Ordner> /DVersion=2026.12.07 /DCommit=abc1234 davebox.iss
; Installiert pro Benutzer (ohne Admin) nach %LOCALAPPDATA%\Programs\DaveBox.
; Benutzerdaten liegen in %LOCALAPPDATA%\DaveBox und bleiben beim Deinstallieren erhalten.

#ifndef Quelle
  #error "Bitte ueber bauen.py aufrufen (/DQuelle=...)"
#endif
#ifndef Version
  #define Version "0.0.0"
#endif
#ifndef VersionNum
  #define VersionNum Version
#endif
#ifndef DateiVersion
  #define DateiVersion Version
#endif
#ifndef Commit
  #define Commit "lokal"
#endif

[Setup]
AppId={{CD26B17A-E49A-4C0A-AC55-B7D07BAFFC54}
AppName=Dave Box
AppVersion={#Version}
AppVerName=Dave Box {#Version}
VersionInfoVersion={#VersionNum}
VersionInfoProductTextVersion={#Version}+{#Commit}
AppPublisher=Dave Box (Open Source)
AppPublisherURL=https://github.com/ProD-byte/davebox
AppSupportURL=https://github.com/ProD-byte/davebox
DefaultDirName={autopf}\DaveBox
DefaultGroupName=Dave Box
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
LicenseFile={#Quelle}\app\LICENSE
OutputBaseFilename=DaveBox-Setup-{#DateiVersion}
SetupIconFile={#Quelle}\davebox.ico
UninstallDisplayIcon={app}\davebox.ico
UninstallDisplayName=Dave Box
Compression=lzma2/max
SolidCompression=yes
LZMAUseSeparateProcess=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "de"; MessagesFile: "compiler:Languages\German.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
de.Desktop=Symbol auf dem Desktop anlegen
en.Desktop=Create a desktop icon
de.ImFenster=Dave Box (im Fenster)
en.ImFenster=Dave Box (windowed)
de.Starten=Dave Box jetzt starten
en.Starten=Start Dave Box now
de.Daten=Datenordner (Spiele, Spielstände)
en.Daten=Data folder (games, saves)
de.Flasher=Dave Box auf SD-Karte schreiben (Raspberry Pi)
en.Flasher=Write Dave Box to an SD card (Raspberry Pi)
de.FlasherMiyoo=Dave OS auf SD-Karte schreiben (Miyoo Mini Plus)
en.FlasherMiyoo=Write Dave OS to an SD card (Miyoo Mini Plus)

[Tasks]
Name: "desktop"; Description: "{cm:Desktop}"

[Files]
Source: "{#Quelle}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Dave Box"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\app\davebox_start.py"""; WorkingDir: "{app}\app"; IconFilename: "{app}\davebox.ico"; Comment: "DOS-Spiele wie auf der Dave Box"
Name: "{group}\{cm:ImFenster}"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\app\davebox_start.py"" --fenster"; WorkingDir: "{app}\app"; IconFilename: "{app}\davebox.ico"
Name: "{group}\{cm:Daten}"; Filename: "{localappdata}\DaveBox"
Name: "{group}\{cm:Flasher}"; Filename: "{app}\DaveBox-Flasher.exe"; WorkingDir: "{app}"; Comment: "SD-Karte für den Raspberry Pi schreiben"
Name: "{group}\{cm:FlasherMiyoo}"; Filename: "{app}\DaveBox-Flasher.exe"; Parameters: "--miyoo"; WorkingDir: "{app}"; Comment: "SD-Karte für den Miyoo Mini Plus schreiben (Dave OS)"
Name: "{autodesktop}\Dave Box"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\app\davebox_start.py"""; WorkingDir: "{app}\app"; IconFilename: "{app}\davebox.ico"; Tasks: desktop

[Dirs]
Name: "{localappdata}\DaveBox"; Flags: uninsneveruninstall
; Updates tauschen die Programmdateien selbst aus – das muss auch klappen, wenn „für alle Benutzer“
; (C:\Program Files) gewaehlt wurde. Neue Dateien erben diese Rechte.
Name: "{app}"; Permissions: users-modify

[Run]
Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\app\davebox_start.py"""; WorkingDir: "{app}\app"; Description: "{cm:Starten}"; Flags: postinstall nowait skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\python"
