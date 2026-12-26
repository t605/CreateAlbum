; Inno Setup script. ASCII only. Built by build_installer.ps1, which passes /DAppVer /DSourceDir /DProjectDir.
; Installs for the current user only (no administrator rights). Settings and log stay after uninstall.
[Setup]
AppId={{6F1C2B9A-3D47-4E55-9B1E-2C8A7D4F5E13}
AppName=CreateAlbum
AppVersion={#AppVer}
AppPublisher=Michael Yeruhimovich
DefaultDirName={localappdata}\Programs\CreateAlbum
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
MinVersion=10.0
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputBaseFilename=CreateAlbum-Setup
SetupIconFile={#ProjectDir}\assets\app.ico
UninstallDisplayIcon={app}\CreateAlbum.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#SourceDir}\CreateAlbum.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#ProjectDir}\README.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#ProjectDir}\THIRD-PARTY-NOTICES.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#ProjectDir}\licenses\*"; DestDir: "{app}\licenses"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\CreateAlbum"; Filename: "{app}\CreateAlbum.exe"; AppUserModelID: "CreateAlbum.App"
Name: "{autodesktop}\CreateAlbum"; Filename: "{app}\CreateAlbum.exe"; AppUserModelID: "CreateAlbum.App"; Tasks: desktopicon

[Run]
Filename: "{app}\CreateAlbum.exe"; Description: "{cm:LaunchProgram,CreateAlbum}"; Flags: nowait postinstall skipifsilent
