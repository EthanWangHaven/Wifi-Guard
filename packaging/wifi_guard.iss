#define MyAppName "Wifi Guard"
#define MyAppVersion "2.0.0"
#define MyAppPublisher "EthanWangHaven"
#define MyAppExeName "WifiGuard.exe"
#define MyAppIcon "..\assets\wifi_guard.ico"

[Setup]
AppId={{7D51E39B-EBA8-4A7E-9C4B-1F0F2D96B5A1}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\Wifi Guard
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=..\dist
OutputBaseFilename=WifiGuard-Setup-{#MyAppVersion}
SetupIconFile={#MyAppIcon}
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
VersionInfoVersion=2.0.0.0
VersionInfoDescription=Wifi Guard Installer
VersionInfoCompany={#MyAppPublisher}
VersionInfoProductName={#MyAppName}
VersionInfoProductVersion={#MyAppVersion}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional tasks:"

[Files]
Source: "..\dist\staging\WifiGuard.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\assets\wifi_guard.ico"; DestDir: "{app}\assets"; Flags: ignoreversion
Source: "..\docs\使用说明.md"; DestDir: "{app}\docs"; Flags: ignoreversion
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{userprograms}\Wifi Guard"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\assets\wifi_guard.ico"; WorkingDir: "{app}"
Name: "{userdesktop}\Wifi Guard"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\assets\wifi_guard.ico"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch Wifi Guard"; Flags: nowait postinstall skipifsilent
