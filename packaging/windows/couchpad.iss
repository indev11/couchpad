; Inno Setup 6 script. Build from the repo root after PyInstaller:
;   iscc /DAppVersion=0.6.1 packaging\windows\couchpad.iss      (output: dist\Couchpad-Setup.exe)
; Per-user install. One permission prompt: for administrator windows (on by default), or for the firewall rule if
; that box is unticked.
; Test status: see packaging/README.md.
#ifndef AppVersion
  #define AppVersion "0.6.1"
#endif

[Setup]
; admin mode runs this installer a second time (/ALLUSERS /ADMINCOPY=1) to put a copy in Program Files
AppId={{07A98BC8-AF38-4DC7-81FD-416A930BB9B6}
AppName=Couchpad
; the admin copy shares the AppId, so it must not appear (or replace anything) in the list of installed programs
CreateUninstallRegKey=not AdminCopy
AppVersion={#AppVersion}
AppPublisher=Couchpad
DefaultDirName={autopf}\Couchpad
DefaultGroupName=Couchpad
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=commandline
; one page of two choices, then Install
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
OutputDir=..\..\dist
OutputBaseFilename=Couchpad-Setup
SetupIconFile=..\couchpad.ico
UninstallDisplayIcon={app}\Couchpad.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible

[Tasks]
Name: "adminmode"; Description: "Control Task Manager and other administrator windows (untick on shared or public Wi-Fi)"
Name: "adminmode\unlock"; Description: "Let the phone app unlock this PC with my Windows password"; Flags: unchecked dontinheritcheck
Name: "adminmode\secure"; Description: "Also control permission (UAC) prompts and the lock screen (gives a paired phone full control; trusted home Wi-Fi only)"; Flags: unchecked dontinheritcheck
Name: "autostart"; Description: "Start Couchpad when I sign in"; Flags: unchecked

[Files]
Source: "..\..\dist\Couchpad\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion createallsubdirs

[Icons]
Name: "{group}\Couchpad"; Filename: "{app}\Couchpad.exe"; Check: not AdminCopy
Name: "{userstartup}\PC Remote"; Filename: "{app}\Couchpad.exe"; Parameters: "--background"; Tasks: autostart

[Run]
; shellexec + runas = a UAC prompt for this one command, even in a per-user install
Filename: "{cmd}"; Parameters: "/c netsh advfirewall firewall delete rule name=all dir=in program=""{app}\Couchpad.exe"" & netsh advfirewall firewall add rule name=""Couchpad"" dir=in action=allow program=""{app}\Couchpad.exe"" profile=private enable=yes"; Verb: "runas"; Flags: shellexec waituntilterminated runhidden; Check: WantFirewall; StatusMsg: "Adding firewall rule..."
; admin mode: the second run installs the copy, then that copy registers its scheduled task
Filename: "{srcexe}"; Parameters: "/ALLUSERS /ADMINCOPY=1 /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /FORCECLOSEAPPLICATIONS /NORESTARTAPPLICATIONS /UNLOCK={code:UnlockParam} /SECURE={code:SecureParam} /TASKS= /DIR=""{commonpf}\Couchpad Admin"""; Verb: "runas"; Flags: shellexec waituntilterminated; Tasks: adminmode; Check: WantAdminCopy; StatusMsg: "Setting up control of administrator windows..."
Filename: "{app}\Couchpad.exe"; Parameters: "admin on{code:UnlockFlag}{code:SecureFlag}"; Flags: waituntilterminated runhidden; Check: AdminCopy
Filename: "{app}\Couchpad.exe"; Description: "Start Couchpad now"; Flags: nowait postinstall skipifsilent
; the in-app update installs silently and passes /relaunch=window (asked in the window) or /relaunch=1 (by itself)
Filename: "{app}\Couchpad.exe"; Parameters: "{code:RelaunchArgs}"; Flags: nowait; Check: Relaunch and not ElevatedUpdate
; an update started by the admin copy runs elevated: never start the ordinary copy with those rights
Filename: "{sys}\schtasks.exe"; Parameters: "/run /tn Couchpad"; Flags: nowait runhidden; Check: Relaunch and ElevatedUpdate

[Code]
function AdminCopy: Boolean;
begin
  Result := ExpandConstant('{param:ADMINCOPY|0}') = '1';
end;

function AdminDir: String;
begin
  Result := ExpandConstant('{commonpf}\Couchpad Admin');
end;

// A silent run is an update: it keeps admin mode where it already is, but never turns it on by itself.
function WantAdminCopy: Boolean;
begin
  Result := not AdminCopy and (not WizardSilent or FileExists(AdminDir + '\.admin'));
end;

// Like admin mode: an update keeps unlocking where it is on, and never turns it on.
function UnlockParam(Param: String): String;
begin
  if (WizardSilent and FileExists(AdminDir + '\.unlock')) or (not WizardSilent and WizardIsTaskSelected('adminmode\unlock')) then
    Result := '1'
  else
    Result := '0';
end;

// The same rule for the secure desktop.
function SecureParam(Param: String): String;
begin
  if (WizardSilent and FileExists(AdminDir + '\.secure')) or (not WizardSilent and WizardIsTaskSelected('adminmode\secure')) then
    Result := '1'
  else
    Result := '0';
end;

function SecureFlag(Param: String): String;
begin
  if ExpandConstant('{param:SECURE|0}') = '1' then
    Result := ' --secure'
  else
    Result := '';
end;

// In the admin copy's own run.
function UnlockFlag(Param: String): String;
begin
  if ExpandConstant('{param:UNLOCK|0}') = '1' then
    Result := ' --unlock'
  else
    Result := '';
end;

// With admin mode the admin copy adds its own rule; one permission prompt is enough.
function WantFirewall: Boolean;
begin
  Result := not AdminCopy and not WizardSilent and not WizardIsTaskSelected('adminmode');
end;

function ElevatedUpdate: Boolean;
begin
  Result := IsAdmin and not IsAdminInstallMode and FileExists(AdminDir + '\.admin');
end;

procedure RemoveAdminCopy;
var
  Code: Integer;
begin
  if FileExists(AdminDir + '\unins000.exe') then
    ShellExec('runas', AdminDir + '\unins000.exe', '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART', '', SW_HIDE, ewWaitUntilTerminated, Code);
end;

function Relaunch: Boolean;
begin
  Result := ExpandConstant('{param:relaunch|0}') <> '0';
end;

function RelaunchArgs(Param: String): String;
begin
  if ExpandConstant('{param:relaunch|0}') = 'window' then
    Result := ''
  else
    Result := '--background';
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if AdminCopy or (CurStep <> ssPostInstall) then
    Exit;
  if WantFirewall then
    SaveStringToFile(ExpandConstant('{app}\.firewall-rule'), '1', False);
  if not WizardIsTaskSelected('adminmode') and not WizardSilent then  // unticked: take it away again
    RemoveAdminCopy;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Code: Integer;
begin
  if (CurUninstallStep = usUninstall) and IsAdminInstallMode and FileExists(ExpandConstant('{app}\.admin')) then
  begin
    Exec(ExpandConstant('{app}\Couchpad.exe'), 'admin off', '', SW_HIDE, ewWaitUntilTerminated, Code);
    Exit;
  end;
  if CurUninstallStep = usUninstall then
  begin
    RemoveAdminCopy;
    if FileExists(ExpandConstant('{app}\.firewall-rule')) then
      ShellExec('runas', ExpandConstant('{sys}\netsh.exe'), 'advfirewall firewall delete rule name="Couchpad"', '', SW_HIDE, ewWaitUntilTerminated, Code);
    Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM Couchpad.exe', '', SW_HIDE, ewWaitUntilTerminated, Code);
  end;
end;
