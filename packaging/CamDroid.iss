#define MyAppName "NikioCam"
#ifndef MyAppVersion
#define MyAppVersion "0.6.99"
#endif
#ifndef MyHostSource
#define MyHostSource "..\windows\receiver\dist\NikioCam"
#endif
#ifndef MyPluginSource
#define MyPluginSource "..\obs-plugin\dist\camdroid-audio.dll"
#endif
#define MyAppPublisher "NikioCam - nikio.pl"
#define MyAppURL "https://nikio.pl"
#define MyAppExeName "NikioCam.exe"

[Setup]
AppId={{A7F75384-BA50-4B9F-B722-9C0B707C41A0}}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL=https://github.com/nikiokontakt2-hue/NikioCam/issues
AppUpdatesURL=https://github.com/nikiokontakt2-hue/NikioCam/releases
DefaultDirName={autopf}\NikioCam
DefaultGroupName=NikioCam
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
Source: "..\obs-plugin\data\locale\en-US.ini"; DestDir: "{commonappdata}\obs-studio\plugins\camdroid-audio\data\locale"; Flags: onlyifdoesntexist uninsneveruninstall; Tasks: obsplugin

[Icons]
Name: "{autoprograms}\NikioCam"; Filename: "{app}\NikioCam.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\NikioCam"; Filename: "{app}\NikioCam.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\NikioCam.exe"; Description: "Uruchom NikioCam"; Flags: nowait postinstall skipifsilent unchecked

[Code]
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
begin
  Result := '';
  if not DeploymentIdle then
    Result := 'Close OBS and NikioCam/CamDroid first. Process inspection must succeed.'
  else if DirExists(ExpandConstant('{app}')) or FileExists(ExpandConstant('{app}')) then
    Result := 'Existing host directory preserved. Use the local builder for updates or select a new, unused folder.'
  else if WizardIsTaskSelected('obsplugin') and
    (DirExists(ExpandConstant('{commonappdata}\obs-studio\plugins\camdroid-audio')) or
     FileExists(ExpandConstant('{commonappdata}\obs-studio\plugins\camdroid-audio')) or
     DirExists(ExpandConstant('{commonappdata}\obs-studio\plugins\wifi-cam-obs-audio')) or
     FileExists(ExpandConstant('{commonappdata}\obs-studio\plugins\wifi-cam-obs-audio'))) then
    Result := 'Existing OBS plugin preserved. Deselect the optional OBS task or update with the local builder.';
end;

function InitializeUninstall: Boolean;
begin
  Result := DeploymentIdle;
  if not Result then
    MsgBox('Close OBS and NikioCam/CamDroid first. Process inspection must succeed.', mbError, MB_OK);
end;
