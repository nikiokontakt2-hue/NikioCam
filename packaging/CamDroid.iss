#define MyAppName "NikioCam"
#ifndef MyAppVersion
#define MyAppVersion "0.6.47"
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
CloseApplications=yes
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

[InstallDelete]
Type: filesandordirs; Name: "{commonappdata}\obs-studio\plugins\wifi-cam-obs-audio"
Type: filesandordirs; Name: "{commonappdata}\obs-studio\plugins\camdroid-audio"

[Files]
Source: "{#MyHostSource}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#MyPluginSource}"; DestDir: "{commonappdata}\obs-studio\plugins\camdroid-audio\bin\64bit"; Flags: ignoreversion
Source: "..\obs-plugin\data\locale\en-US.ini"; DestDir: "{commonappdata}\obs-studio\plugins\camdroid-audio\data\locale"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\NikioCam"; Filename: "{app}\NikioCam.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\NikioCam"; Filename: "{app}\NikioCam.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\NikioCam.exe"; Description: "Uruchom NikioCam"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{commonappdata}\obs-studio\plugins\camdroid-audio"
Type: filesandordirs; Name: "{commonappdata}\obs-studio\plugins\wifi-cam-obs-audio"
