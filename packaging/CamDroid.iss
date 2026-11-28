#define MyAppName "CamDroid"
#define MyAppVersion "0.6.2"
#define MyAppPublisher "CamDroid Project"
#define MyAppURL "https://github.com/hurricaneabel/CamDroid"
#define MyAppExeName "CamDroid.exe"

[Setup]
AppId={{A7F75384-BA50-4B9F-B722-9C0B707C41A0}}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}/issues
AppUpdatesURL={#MyAppURL}/releases
DefaultDirName={autopf}\CamDroid
DefaultGroupName=CamDroid
DisableProgramGroupPage=yes
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\release
OutputBaseFilename=CamDroid-Setup-v0.6.2
SetupIconFile=..\windows\receiver\assets\CamDroid.ico
UninstallDisplayIcon={app}\CamDroid.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
VersionInfoVersion=0.6.2.0
VersionInfoCompany=CamDroid Project
VersionInfoDescription=CamDroid Host and OBS integration
VersionInfoProductName=CamDroid
VersionInfoProductVersion=0.6.2

[Languages]
Name: "polish"; MessagesFile: "compiler:Languages\Polish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Utworz skrot na pulpicie"; GroupDescription: "Dodatkowe skroty:"; Flags: unchecked

[InstallDelete]
Type: filesandordirs; Name: "{commonappdata}\obs-studio\plugins\wifi-cam-obs-audio"
Type: filesandordirs; Name: "{commonappdata}\obs-studio\plugins\camdroid-audio"

[Files]
Source: "..\windows\receiver\dist\CamDroid\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\obs-plugin\dist\camdroid-audio.dll"; DestDir: "{commonappdata}\obs-studio\plugins\camdroid-audio\bin\64bit"; Flags: ignoreversion
Source: "..\obs-plugin\data\locale\en-US.ini"; DestDir: "{commonappdata}\obs-studio\plugins\camdroid-audio\data\locale"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\CamDroid"; Filename: "{app}\CamDroid.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\CamDroid"; Filename: "{app}\CamDroid.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\CamDroid.exe"; Description: "Uruchom NikioCam"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{commonappdata}\obs-studio\plugins\camdroid-audio"
Type: filesandordirs; Name: "{commonappdata}\obs-studio\plugins\wifi-cam-obs-audio"
