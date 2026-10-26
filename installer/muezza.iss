; Inno Setup script for Muezza (based on WareStore by bet3rd).
;
; Packages the PyInstaller onedir build (dist\Muezza\) into a single
; MuezzaSetup.exe that installs to Program Files, adds a Start Menu shortcut
; and uninstaller, and upgrades in place (closing a running instance first).
; The app itself writes all user data to %APPDATA%\Muezza Account Manager, so the
; Program Files install dir stays read-only at runtime.
;
; Version is passed in by the build: ISCC /DMyAppVersion=<x> (see scripts\build.bat).

#ifndef MyAppVersion
  #define MyAppVersion "0.0"
#endif

#define MyAppName "Muezza"
#define MyAppPublisher "muezza"
#define MyAppURL "https://muezza.at/"
#define MyAppExeName "Muezza.exe"

[Setup]
; Stable AppId — keeps upgrades/uninstall tied to one entry. Do NOT change it.
; Muezza's own id (not WareStore's), so installing Muezza never upgrades or
; uninstalls an existing WareStore installation.
AppId={{A79B5BD6-BF8A-426E-9FB0-D5D2F7D7D17B}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
; Keep the install path short.
DefaultDirName={autopf}\Muezza
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}
OutputDir=..\dist
OutputBaseFilename=MuezzaSetup
SetupIconFile=..\assets\muezza.ico
; Branded wizard graphics (dark Muezza theme), matched to the app.
WizardImageFile=wizard_large.png
WizardSmallImageFile=wizard_small.png
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
; Modern style hides the welcome page by default; show it so the branded
; WizardImageFile leads the install.
DisableWelcomePage=no
; Admin: needed for Program Files and the app's HWID spoofer / Steam manipulation.
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; Close a running Muezza before upgrading, so files aren't locked.
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\dist\Muezza\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
; runascurrentuser: the app's manifest is requireAdministrator, and Inno runs
; postinstall entries de-elevated (as the original user) by default, so a plain
; CreateProcess launch fails with "code 740 / requires elevation". Running it as
; the current (already-elevated) user reuses Setup's admin token — no error, no
; extra UAC prompt.
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent runascurrentuser

[Code]
// On uninstall, offer to also delete user data (accounts, tokens, settings,
// HWID profiles, backups). Defaults to No so a reinstall keeps everything.
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataDir: String;
begin
  if CurUninstallStep = usUninstall then
  begin
    DataDir := ExpandConstant('{userappdata}\Muezza Account Manager');
    if DirExists(DataDir) then
    begin
      if MsgBox('Also delete your saved Muezza data?' + #13#10#13#10 +
                'This permanently removes your accounts, tokens, settings, HWID ' +
                'profiles and backups. (A WareStore data folder, if any, is left alone.)' + #13#10 +
                'Choose No to keep them for a future reinstall.',
                mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
        DelTree(DataDir, True, True, True);
    end;
  end;
end;
