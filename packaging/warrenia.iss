; Instalador por usuario. Los datos de la aplicación van al perfil, no a esta carpeta.

#ifndef MyAppVersion
  #define MyAppVersion "0.1.0"
#endif

[Setup]
AppId={{8C4E2A71-6B15-4F0E-9C3A-1A2B3C4D5E6F}
AppName=WarrenIA
AppVersion={#MyAppVersion}
AppPublisher=WarrenIA
DefaultDirName={localappdata}\Programs\WarrenIA
DefaultGroupName=WarrenIA
DisableProgramGroupPage=yes
OutputDir=output
OutputBaseFilename=WarrenIA-Setup-{#MyAppVersion}-windows-x64
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
UninstallDisplayName=WarrenIA

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Files]
Source: "..\dist\WarrenIA\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\WarrenIA"; Filename: "{app}\WarrenIA.exe"
Name: "{userdesktop}\WarrenIA"; Filename: "{app}\WarrenIA.exe"

[Run]
Filename: "{app}\WarrenIA.exe"; Description: "Abrir WarrenIA"; Flags: nowait postinstall skipifsilent
