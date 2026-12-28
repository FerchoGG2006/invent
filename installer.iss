; Script de Inno Setup para crear el instalador oficial de Ronda

[Setup]
AppId={{D37E6F22-A109-4E64-A8DC-58DE17A167EE}
AppName=Ronda
AppVersion=1.2.1
AppPublisher=Ronda
AppVerName=Ronda 1.2.1 - Estancos y Resto-bares
DefaultDirName={autopf}\Ronda
DefaultGroupName=Ronda
DisableProgramGroupPage=yes
SetupIconFile=assets\logo.ico
UninstallDisplayIcon={app}\Ronda.exe
OutputDir=dist
OutputBaseFilename=Ronda_Setup_1.2.1
Compression=lzma
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: checkedonce

[Files]
Source: "dist\Ronda.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Ronda"; Filename: "{app}\Ronda.exe"; IconFilename: "{app}\Ronda.exe"
Name: "{autodesktop}\Ronda"; Filename: "{app}\Ronda.exe"; IconFilename: "{app}\Ronda.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Ronda.exe"; Description: "{cm:LaunchProgram,Ronda}"; Flags: nowait postinstall skipifsilent
