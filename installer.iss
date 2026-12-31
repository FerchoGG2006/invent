; Script de Inno Setup para crear el instalador oficial de Ronda v2.8.0 (64-bit, onedir)

[Setup]
AppId={{A7E4C912-6B3F-4D8A-9F21-5C8B3E1D4A77}
AppName=Ronda
AppVersion=2.8.0
AppPublisher=Ronda
AppVerName=Ronda 2.8.0 - Estancos y Resto-bares
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest
DefaultDirName={autopf}\Ronda
DefaultGroupName=Ronda
DisableProgramGroupPage=yes
CloseApplications=yes
RestartApplications=no
SetupIconFile=assets\logo.ico
UninstallDisplayIcon={app}\Ronda.exe
OutputDir=dist
OutputBaseFilename=Ronda_Setup_2.8.0
Compression=lzma
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: checkedonce

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "dist\Ronda\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Ronda"; Filename: "{app}\Ronda.exe"; WorkingDir: "{app}"; IconFilename: "{app}\Ronda.exe"
Name: "{autodesktop}\Ronda"; Filename: "{app}\Ronda.exe"; WorkingDir: "{app}"; IconFilename: "{app}\Ronda.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Ronda.exe"; WorkingDir: "{app}"; Description: "{cm:LaunchProgram,Ronda}"; Flags: nowait postinstall skipifsilent
Filename: "{app}\Ronda.exe"; WorkingDir: "{app}"; Flags: nowait; Check: WizardSilent
