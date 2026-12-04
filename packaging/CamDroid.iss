#define MyAppName "NikioCam"
#ifndef MyAppVersion
#define MyAppVersion "0.7.19"
#endif
#ifndef MyHostSource
#define MyHostSource "..\windows\receiver\dist\NikioCam"
#endif
#ifndef MyPluginSource
#define MyPluginSource "..\obs-plugin\dist\camdroid-audio.dll"
#endif
#ifndef MyPluginLocale
#define MyPluginLocale "..\obs-plugin\data\locale\en-US.ini"
#endif
#ifdef NikioProductionSigning
#define NikioInstallChannel "release"
#else
#define NikioInstallChannel "candidate"
#endif
#define MyAppPublisher "NikioCam - nikio.pl"
#define MyAppURL "https://nikio.pl"
#define MyAppExeName "NikioCam.exe"

[Setup]
AppId=NikioCam-{#NikioInstallChannel}-{#MyAppVersion}
AppVerName=NikioCam {#NikioInstallChannel} {#MyAppVersion}
UninstallDisplayName=NikioCam {#NikioInstallChannel} {#MyAppVersion}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL=https://github.com/nikiokontakt2-hue/NikioCam/issues
AppUpdatesURL=https://github.com/nikiokontakt2-hue/NikioCam/releases
DefaultDirName={autopf}\NikioCam-{#NikioInstallChannel}-{#MyAppVersion}
DefaultGroupName=NikioCam {#NikioInstallChannel} {#MyAppVersion}
DisableDirPage=yes
UsePreviousAppDir=no
UsePreviousGroup=no
UsePreviousTasks=no
SetupMutex=NikioCam-Installer-Serialization
DisableProgramGroupPage=yes
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\release
OutputBaseFilename=NikioCam-Setup-v{#MyAppVersion}
SetupIconFile=..\windows\receiver\assets\CamDroid.ico
UninstallDisplayIcon={app}\NikioCam.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=no
RestartApplications=no
#ifdef NikioProductionSigning
SignTool=nikio_release
SignedUninstaller=yes
SignedUninstallerDir={#NikioSignedUninstallerDir}
#else
SignedUninstaller=no
#endif
VersionInfoVersion={#MyAppVersion}.0
VersionInfoCompany=NikioCam - nikio.pl
VersionInfoDescription=NikioCam Host and OBS integration
VersionInfoProductName=NikioCam
VersionInfoProductVersion={#MyAppVersion}

[Languages]
Name: "polish"; MessagesFile: "compiler:Languages\Polish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Utworz skrot na pulpicie"; GroupDescription: "Dodatkowe skroty:"; Flags: unchecked
Name: "obsplugin"; Description: "Install OBS plugin (fresh installation only)"; Flags: unchecked

[Files]
Source: "{#MyHostSource}\*"; DestDir: "{app}"; Flags: onlyifdoesntexist recursesubdirs createallsubdirs
Source: "{#MyPluginSource}"; DestDir: "{commonappdata}\obs-studio\plugins\camdroid-audio\bin\64bit"; Flags: onlyifdoesntexist uninsneveruninstall; Tasks: obsplugin
Source: "{#MyPluginLocale}"; DestDir: "{commonappdata}\obs-studio\plugins\camdroid-audio\data\locale"; Flags: onlyifdoesntexist uninsneveruninstall; Tasks: obsplugin

[Icons]
Name: "{autoprograms}\NikioCam {#NikioInstallChannel} {#MyAppVersion}"; Filename: "{app}\NikioCam.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\NikioCam {#NikioInstallChannel} {#MyAppVersion}"; Filename: "{app}\NikioCam.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\NikioCam.exe"; Description: "Uruchom NikioCam"; Flags: nowait postinstall skipifsilent unchecked

[Code]
const
  UninstallPrefix = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\';
  LegacyKey = '{A7F75384-BA50-4B9F-B722-9C0B707C41A0}_is1';
  CurrentKey = 'NikioCam-{#NikioInstallChannel}-{#MyAppVersion}_is1';

function WinFileAttributes(Name: String): LongWord;
  external 'GetFileAttributesW@kernel32.dll stdcall';
function WinLongPath(ShortPath: String; LongPath: String; BufferSize: LongWord): LongWord;
  external 'GetLongPathNameW@kernel32.dll stdcall';

function ExistingPathCanonical(const Path: String; var Canonical: String): Boolean;
var
  Full, Buffer: String;
  Count: LongWord;
begin
  Result := False;
  if Length(Path) < 3 then Exit;
  if (Path[2] <> ':') or (Path[3] <> '\') then Exit;
  Full := ExpandFileName(Path);
  SetLength(Buffer, 32768);
  Count := WinLongPath(Full, Buffer, Length(Buffer));
  if (Count = 0) or (Count >= 32768) then
    Exit;
  SetLength(Buffer, Count);
  Canonical := AddBackslash(Buffer);
  Result := True;
end;

function PlainExistingDirectoryTree(const Path: String): Boolean;
var
  Current, Parent: String;
  Attr: LongWord;
begin
  Result := False;
  Current := ExpandFileName(Path);
  while Current <> '' do begin
    Attr := WinFileAttributes(Current);
    if (Attr = $FFFFFFFF) or ((Attr and $10) = 0) or ((Attr and $400) <> 0) then
      Exit;
    if Length(Current) <= 3 then Break;
    Parent := ExtractFileDir(Current);
    if (Parent = Current) or (Parent = '') then
      Break;
    Current := Parent;
  end;
  Result := True;
end;

function PathsOverlap(const A, B: String): Boolean;
begin
  Result := (CompareText(Copy(A, 1, Length(B)), B) = 0) or
            (CompareText(Copy(B, 1, Length(A)), A) = 0);
end;

function CheckLegacyRegistration(RootKey: HKEY; const NewPath: String; var LegacyFound: Boolean): Boolean;
var
  Key, OldPath, Canonical: String;
  HasLocation: Boolean;
begin
  Result := False;
  if RegKeyExists(RootKey, UninstallPrefix + CurrentKey) then
    Exit;
  Key := UninstallPrefix + LegacyKey;
  if not RegKeyExists(RootKey, Key) then begin
    Result := True;
    Exit;
  end;
  LegacyFound := True;
  HasLocation := False;
  if RegQueryStringValue(RootKey, Key, 'Inno Setup: App Path', OldPath) and (OldPath <> '') then begin
    HasLocation := True;
    if not ExistingPathCanonical(OldPath, Canonical) then Exit;
    if not PlainExistingDirectoryTree(OldPath) then Exit;
    if PathsOverlap(Canonical, NewPath) then Exit;
  end;
  if RegQueryStringValue(RootKey, Key, 'InstallLocation', OldPath) and (OldPath <> '') then begin
    HasLocation := True;
    if not ExistingPathCanonical(OldPath, Canonical) then Exit;
    if not PlainExistingDirectoryTree(OldPath) then Exit;
    if PathsOverlap(Canonical, NewPath) then Exit;
  end;
  Result := HasLocation;
end;

function SideBySideSafe(var LegacyFound: Boolean): Boolean;
var
  Expected, Target, Parent, CanonicalParent, NewPath: String;
begin
  Result := False;
  LegacyFound := False;
  Expected := ExpandFileName(ExpandConstant('{autopf}\NikioCam-{#NikioInstallChannel}-{#MyAppVersion}'));
  Target := ExpandFileName(ExpandConstant('{app}'));
  if CompareText(Expected, Target) <> 0 then Exit;
  { Existing destination of any type is forbidden, including a reparse point. }
  if WinFileAttributes(Target) <> $FFFFFFFF then Exit;
  if DLLGetLastError <> 2 then Exit;
  Parent := ExtractFileDir(Target);
  if not PlainExistingDirectoryTree(Parent) then Exit;
  if not ExistingPathCanonical(Parent, CanonicalParent) then Exit;
  NewPath := CanonicalParent + ExtractFileName(Target) + '\';
  if not CheckLegacyRegistration(HKLM32, NewPath, LegacyFound) then Exit;
  if not CheckLegacyRegistration(HKCU32, NewPath, LegacyFound) then Exit;
  if IsWin64 then begin
    if not CheckLegacyRegistration(HKLM64, NewPath, LegacyFound) then Exit;
    if not CheckLegacyRegistration(HKCU64, NewPath, LegacyFound) then Exit;
  end;
  Result := True;
end;

function DeploymentIdle: Boolean;
var
  Locator, Services, Processes: Variant;
begin
  Result := False;
  try
    Locator := CreateOleObject('WbemScripting.SWbemLocator');
    Services := Locator.ConnectServer('.', 'root\cimv2');
    Processes := Services.ExecQuery('SELECT Name FROM Win32_Process WHERE Name="obs64.exe" OR Name="obs32.exe" OR Name="obs.exe" OR Name="NikioCam.exe" OR Name="CamDroid.exe"');
    Result := Processes.Count = 0;
  except
    Log('Process inspection unavailable; refusing installation or uninstallation.');
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  LegacyFound: Boolean;
begin
  Result := '';
  if not DeploymentIdle then
    Result := 'Close OBS and NikioCam/CamDroid first. Process inspection must succeed.'
  else if not SideBySideSafe(LegacyFound) then
    Result := 'Existing, conflicting or unverifiable installation preserved. Use the fixed unused version folder; do not uninstall the old release.'
  else if WizardIsTaskSelected('obsplugin') and
    (DirExists(ExpandConstant('{commonappdata}\obs-studio\plugins\camdroid-audio')) or
     FileExists(ExpandConstant('{commonappdata}\obs-studio\plugins\camdroid-audio')) or
     DirExists(ExpandConstant('{commonappdata}\obs-studio\plugins\wifi-cam-obs-audio')) or
     FileExists(ExpandConstant('{commonappdata}\obs-studio\plugins\wifi-cam-obs-audio'))) then
    Result := 'Existing OBS plugin preserved. Deselect the optional OBS task or update with the local builder.'
  else if LegacyFound then begin
    if WizardSilent then
      Result := 'Legacy migration requires interactive confirmation.'
    else if MsgBox('Install the new version alongside the old installation? The old installer and settings are preserved. Do not run both versions together or remove the old version using its legacy uninstaller.', mbConfirmation, MB_YESNO) <> IDYES then
      Result := 'Side-by-side migration cancelled.';
  end;
end;

function InitializeUninstall: Boolean;
begin
  Result := DeploymentIdle;
  if not Result then
    MsgBox('Close OBS and NikioCam/CamDroid first. Process inspection must succeed.', mbError, MB_OK);
end;
