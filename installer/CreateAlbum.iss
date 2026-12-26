; Inno Setup script. ASCII only. Built by build_installer.ps1, which passes /DAppVer /DSourceDir /DProjectDir.
; Installs for the current user only (no administrator rights). Settings and log stay after uninstall.
; Setup and uninstall close a running CreateAlbum first (see [Code]).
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

[Code]
// Windows cannot remove or replace CreateAlbum.exe while it runs. CloseApplications
// only covers Setup, and not a program without a window, so both ask WMI themselves.
function Running: Variant;
var
  Locator, Service: Variant;
begin
  Locator := CreateOleObject('WbemScripting.SWbemLocator');
  Service := Locator.ConnectServer('.', 'root\CIMV2');
  Result := Service.ExecQuery('SELECT * FROM Win32_Process WHERE Name = ''CreateAlbum.exe''');
end;

// The one-file program is two processes: the outer one unpacks into a temporary
// folder and removes it when the inner one ends. So the inner one is ended first.
procedure EndProcesses(InnerOnly: Boolean);
var
  Found, One: Variant;
  I, J: Integer;
  Inner: Boolean;
begin
  Found := Running;
  for I := 0 to Found.Count - 1 do
  begin
    One := Found.ItemIndex(I);
    Inner := False;
    for J := 0 to Found.Count - 1 do
      if Found.ItemIndex(J).ProcessId = One.ParentProcessId then
        Inner := True;
    if Inner or not InnerOnly then
      try
        One.Terminate();
      except
        // it has ended by itself in the meantime
      end;
  end;
end;

function WaitUntilGone(Seconds: Integer): Boolean;
var
  I: Integer;
begin
  for I := 1 to Seconds * 4 do
  begin
    if Running.Count = 0 then
      break;
    Sleep(250);
  end;
  Result := Running.Count = 0;
end;

function CloseProgram: Boolean;
begin
  EndProcesses(True);
  Result := WaitUntilGone(20);
  if not Result then
  begin
    EndProcesses(False);
    Result := WaitUntilGone(10);
  end;
end;

// Russian is written as character codes: this file is ASCII only.
function CloseQuestion: String;
begin
  if ActiveLanguage = 'russian' then
    Result := #67#114#101#97#116#101#65#108#98#117#109#32#1089#1077#1081#1095#1072#1089#32#1086#1090#1082#1088#1099#1090#46#32#1047#1072#1082#1088#1099#1090#1100#32#1077#1075#1086#63#32#1053#1077#1089#1086#1093#1088#1072#1085#1105#1085#1085#1099#1077#32#1080#1079#1084#1077#1085#1077#1085#1080#1103#32#1072#1083#1100#1073#1086#1084#1072#32#1087#1088#1086#1087#1072#1076#1091#1090#46
  else
    Result := 'CreateAlbum is running. Close it now? Unsaved changes of the album will be lost.';
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  if Running.Count = 0 then
    exit;
  if not WizardSilent then
    if MsgBox(CloseQuestion, mbConfirmation, MB_YESNO) <> IDYES then
    begin
      Result := CloseQuestion;
      exit;
    end;
  if not CloseProgram then
    Result := CloseQuestion;
end;

function InitializeUninstall: Boolean;
begin
  Result := True;
  if Running.Count = 0 then
    exit;
  if not UninstallSilent then
    Result := MsgBox(CloseQuestion, mbConfirmation, MB_YESNO) = IDYES;
  if Result then
    Result := CloseProgram;
end;
