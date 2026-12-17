; ============================================================================
;  Camera Calibration - Windows installer (Inno Setup 6)
;
;  Builds CameraCalibration-Setup.exe from the Phase-4 PyInstaller onedir
;  output (dist\windows\CameraCalibration). The bundle is never rebuilt here.
;
;  Compile (normally via packaging\windows\build_installer.ps1):
;    ISCC.exe /DMyAppVersion=1.0.0 packaging\windows\installer.iss
;
;  Defines (all optional, sane defaults):
;    MyAppVersion   application version (build script reads app/version.py)
;    MyOutputDir    installer output directory (default ..\..\releases)
;    MyOutputName   installer base filename    (default CameraCalibration-Setup)
;
;  Data-preservation contract:
;    The frozen application stores ALL user data under
;    %LOCALAPPDATA%\CameraCalibration (see app/util/paths.py). This installer
;    only owns {app} (Program Files) plus the shortcuts/registry it creates.
;    Upgrades replace files under {app} only; uninstall removes only
;    installer-created files. Calibration data, logs, config, cache and
;    history are NEVER touched by install, upgrade or uninstall.
; ============================================================================

#define MyAppName "Camera Calibration"
#define MyAppExeName "CameraCalibration.exe"

#ifndef MyAppVersion
  #define MyAppVersion "0.0.0-dev"
#endif
#ifndef MyOutputDir
  #define MyOutputDir "..\..\releases"
#endif
#ifndef MyOutputName
  #define MyOutputName "CameraCalibration-Setup"
#endif

[Setup]
; Stable AppId - NEVER change it: upgrade-over-existing and uninstall
; detection depend on this exact GUID across all versions.
AppId=e9c26212-153d-4778-8261-a5ec38b91a1e
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher=Camera Calibration
DefaultDirName={autopf}\CameraCalibration
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir={#MyOutputDir}
OutputBaseFilename={#MyOutputName}
SetupIconFile=..\..\assets\icon.ico
UninstallDisplayName={#MyAppName}
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=admin
VersionInfoVersion={#MyAppVersion}.0
VersionInfoCompany=Camera Calibration
VersionInfoDescription={#MyAppName} Setup
VersionInfoProductName={#MyAppName}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
; Complete Phase-4 PyInstaller onedir output (exe + _internal).
Source: "..\..\dist\windows\CameraCalibration\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
; Third-party license notices (shipped alongside the application).
Source: "..\..\packaging\notices\*"; DestDir: "{app}\licenses"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppExeName}"; Comment: "Checkerboard camera calibration"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"; IconFilename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Remove {app} only if the installer left it empty. User data lives in
; %LOCALAPPDATA%\CameraCalibration and is intentionally NOT listed here.
Type: dirifempty; Name: "{app}"