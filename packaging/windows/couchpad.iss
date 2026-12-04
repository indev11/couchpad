; Inno Setup 6 script. Build from the repo root after PyInstaller:
;   iscc /DAppVersion=0.1.0 packaging\windows\couchpad.iss      (output: dist\Couchpad-Setup.exe)
; Per-user install by default (no admin). The firewall task asks for elevation only when ticked.
; NOT compiled or run on the machine that wrote it unless packaging/README.md says so.
#ifndef AppVersion
  #define AppVersion "0.1.0"
#endif

[Setup]
AppId={{07A98BC8-AF38-4DC7-81FD-416A930BB9B6}
AppName=Couchpad
AppVersion={#AppVersion}
AppPublisher=Couchpad
DefaultDirName={autopf}\Couchpad
DefaultGroupName=Couchpad
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\..\dist
OutputBaseFilename=Couchpad-Setup
SetupIconFile=..\couchpad.ico
UninstallDisplayIcon={app}\Couchpad.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible

[Tasks]
Name: "firewall"; Description: "Let phones on Private networks connect (Windows firewall; asks for administrator permission)"
Name: "autostart"; Description: "Start Couchpad when I sign in"; Flags: unchecked

[Files]
Source: "..\..\dist\Couchpad\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion createallsubdirs

[Icons]
Name: "{group}\Couchpad"; Filename: "{app}\Couchpad.exe"
Name: "{userstartup}\PC Remote"; Filename: "{app}\Couchpad.exe"; Parameters: "--background"; Tasks: autostart

[Run]
; shellexec + runas = a UAC prompt for this one command, even in a per-user install
Filename: "{cmd}"; Parameters: "/c netsh advfirewall firewall delete rule name=all dir=in program=""{app}\Couchpad.exe"" & netsh advfirewall firewall add rule name=""Couchpad"" dir=in action=allow program=""{app}\Couchpad.exe"" profile=private enable=yes"; Verb: "runas"; Flags: shellexec waituntilterminated runhidden; Tasks: firewall; StatusMsg: "Adding firewall rule..."
Filename: "{app}\Couchpad.exe"; Description: "Start Couchpad now"; Flags: nowait postinstall skipifsilent

[Code]
procedure CurStepChanged(CurStep: TSetupStep);
begin
  if (CurStep = ssPostInstall) and WizardIsTaskSelected('firewall') then
    SaveStringToFile(ExpandConstant('{app}\.firewall-rule'), '1', False);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Code: Integer;
begin
  if CurUninstallStep = usUninstall then
  begin
    if FileExists(ExpandConstant('{app}\.firewall-rule')) then
      ShellExec('runas', ExpandConstant('{sys}\netsh.exe'), 'advfirewall firewall delete rule name="Couchpad"', '', SW_HIDE, ewWaitUntilTerminated, Code);
    Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM Couchpad.exe', '', SW_HIDE, ewWaitUntilTerminated, Code);
  end;
end;
