; LumiSetup.exe: the Windows installer for Lumi (Inno Setup 6).
;
; Build:  iscc /DAppVersion=0.11.0 installer\windows\LumiSetup.iss     -> installer\windows\Output\LumiSetup.exe
; (.github/workflows/release.yml builds it on every release tag and attaches it to the GitHub release.)
;
; The wizard asks a few questions, then runs site\install.ps1 (the same installer as the website's
; one-liner) with the answers, in a console window so every step is visible. That script clones
; the newest release into the chosen folder, makes Lumi's Python environment, offers Git, Python
; and Ollama through winget, and turns on start-at-sign-in and self-updates. The last page opens
; Lumi, and a first-time user lands on her setup page. Per-user: no admin rights.
;
; The installer's own files (this icon, install.ps1, the uninstaller) live in "Lumi Setup" next to
; the Lumi folder, so the Lumi folder itself stays a clean git checkout the updater can move.

#ifndef AppVersion
  #define AppVersion "0.0.0-dev"
#endif

[Setup]
AppId={{6E3C2B1A-4F7D-4C5B-9A1E-6C1D7B2E8F31}
AppName=Lumi
AppVersion={#AppVersion}
AppVerName=Lumi
AppPublisher=Project Lumi
AppPublisherURL=https://stevejaman.github.io/lumi-ai/
AppSupportURL=https://github.com/SteveJaman/lumi-ai/issues
AppUpdatesURL=https://github.com/SteveJaman/lumi-ai/releases
DefaultDirName={localappdata}\Lumi
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
UninstallFilesDir={localappdata}\Lumi Setup
UninstallDisplayIcon={localappdata}\Lumi Setup\lumi.ico
UninstallDisplayName=Lumi
OutputBaseFilename=LumiSetup
SetupIconFile=lumi.ico
WizardStyle=modern
WizardImageFile=wizard.bmp,wizard@2x.bmp
WizardSmallImageFile=small.bmp,small@2x.bmp
WizardImageStretch=no
Compression=lzma2
SolidCompression=yes
ArchitecturesAllowed=x64compatible or arm64
CloseApplications=no
ShowLanguageDialog=no

[Messages]
WelcomeLabel1=Meet Lumi
WelcomeLabel2=Lumi is an AI companion that lives on your computer: she talks with you, moves an avatar, remembers what matters and helps with real work.%n%nThis will download the newest Lumi (about 3 GB with her speech models), set up her Python environment, and open her first-time setup.%n%nIt takes 10 to 20 minutes, mostly downloads.
SelectDirDesc=Where should Lumi live?
SelectDirLabel3=Lumi, her memories and her settings go in this folder. It needs about 5 GB.
FinishedHeadingLabel=Lumi is ready
FinishedLabel=Lumi is installed and starting. She'll ask a few questions to finish setting up: your name, how she should think, and how she should sound.
FinishedLabelNoIcons=Lumi is installed and starting. She'll ask a few questions to finish setting up.

[Tasks]
Name: "ollama";     Description: "Install Ollama, so Lumi can think with free local models (recommended)"; Check: NeedOllama
Name: "startup";    Description: "Start Lumi when I sign in to Windows"
Name: "autoupdate"; Description: "Update Lumi automatically when a new version comes out"
Name: "desktopicon"; Description: "Add a desktop shortcut"; Flags: unchecked

[Files]
Source: "..\..\site\install.ps1"; DestDir: "{localappdata}\Lumi Setup"; Flags: ignoreversion
Source: "lumi.ico";                DestDir: "{localappdata}\Lumi Setup"; Flags: ignoreversion

; The Start menu and desktop shortcuts are made in [Code] once install.ps1 has succeeded, so a
; failed install never leaves a shortcut to a Python that isn't there.
[UninstallDelete]
Type: files; Name: "{userprograms}\Lumi.lnk"
Type: files; Name: "{userdesktop}\Lumi.lnk"

[Run]
Filename: "{app}\.venv\Scripts\pythonw.exe"; Parameters: """{app}\scripts\lumi_open.py"""; WorkingDir: "{app}"; Description: "Open Lumi and finish setting her up"; Flags: postinstall nowait skipifsilent; Check: Installed

[UninstallRun]
Filename: "{app}\.venv\Scripts\python.exe"; Parameters: """{app}\scripts\lumi_service.py"" --stop"; WorkingDir: "{app}"; Flags: runhidden waituntilterminated skipifdoesntexist; RunOnceId: "StopLumi"
Filename: "{app}\.venv\Scripts\python.exe"; Parameters: """{app}\scripts\install_lumi_service.py"" --remove"; WorkingDir: "{app}"; Flags: runhidden waituntilterminated skipifdoesntexist; RunOnceId: "NoStartup"

[Code]
var
  InstallOk: Boolean;

function NeedOllama: Boolean;
begin
  { Per-user (the usual), machine-wide, or anywhere on PATH. }
  Result := not (FileExists(ExpandConstant('{localappdata}\Programs\Ollama\ollama.exe'))
              or FileExists(ExpandConstant('{commonpf64}\Ollama\ollama.exe'))
              or FileExists(ExpandConstant('{commonpf}\Ollama\ollama.exe'))
              or (FileSearch('ollama.exe', GetEnv('PATH')) <> ''));
end;

function IsLumiFolder(Dir: String): Boolean;
begin
  Result := DirExists(Dir + '\.git') and FileExists(Dir + '\main.py') and FileExists(Dir + '\scripts\lumi_service.py');
end;

procedure MakeShortcut(Path: String);
begin
  CreateShellLink(Path, 'Open Lumi', ExpandConstant('{app}\.venv\Scripts\pythonw.exe'),
                  '"' + ExpandConstant('{app}\scripts\lumi_open.py') + '"', ExpandConstant('{app}'),
                  ExpandConstant('{localappdata}\Lumi Setup\lumi.ico'), 0, SW_SHOWNORMAL);
end;

function Installed: Boolean;
begin
  Result := InstallOk;
end;

function Quote(S: String): String;
begin
  StringChangeEx(S, '''', '''''', True);
  Result := '''' + S + '''';
end;

function Flag(Name: String; On: Boolean): String;
begin
  if On then Result := '$env:' + Name + '=''1''; ' else Result := '$env:' + Name + '=''0''; ';
end;

procedure RunInstaller;
var
  Cmd: String;
  Code: Integer;
begin
  WizardForm.StatusLabel.Caption := 'Installing Lumi in the console window. This takes 10 to 20 minutes…';
  WizardForm.ProgressGauge.Style := npbstMarquee;
  Cmd := '$host.UI.RawUI.WindowTitle=''Installing Lumi''; '
       + '$env:LUMI_HOME=' + Quote(ExpandConstant('{app}')) + '; '
       + '$env:LUMI_YES=''1''; $env:LUMI_OPEN=''0''; '
       + Flag('LUMI_STARTUP', WizardIsTaskSelected('startup'))
       + Flag('LUMI_AUTO_UPDATE', WizardIsTaskSelected('autoupdate'));
  if WizardIsTaskSelected('ollama') then
    Cmd := Cmd + '$env:LUMI_OLLAMA=''1''; '
  else
    Cmd := Cmd + '$env:LUMI_OLLAMA=''0''; ';
  Cmd := Cmd + 'try { & ' + Quote(ExpandConstant('{localappdata}\Lumi Setup\install.ps1')) + '; exit 0 } '
             + 'catch { Write-Host ''''; Write-Host (''  Setup stopped: '' + $_) -ForegroundColor Red; '
             + 'Read-Host ''  Press Enter to close'' | Out-Null; exit 1 }';
  InstallOk := Exec('powershell.exe', '-NoProfile -ExecutionPolicy Bypass -Command "' + Cmd + '"',
                    '', SW_SHOW, ewWaitUntilTerminated, Code) and (Code = 0);
  WizardForm.ProgressGauge.Style := npbstNormal;
  if InstallOk then begin
    MakeShortcut(ExpandConstant('{userprograms}\Lumi.lnk'));
    if WizardIsTaskSelected('desktopicon') then MakeShortcut(ExpandConstant('{userdesktop}\Lumi.lnk'));
  end else
    MsgBox('Lumi didn''t finish installing. The console window showed why.' + #13#10#13#10
         + 'Run LumiSetup again to retry: it picks up where it stopped.', mbError, MB_OK);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then RunInstaller;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Dir: String;
begin
  if CurUninstallStep = usPostUninstall then begin
    Dir := ExpandConstant('{app}');
    { Only ever offer to delete a folder that is a Lumi checkout, never whatever folder was picked. }
    if IsLumiFolder(Dir) and (MsgBox('Also delete Lumi''s folder, with her memories, chats and settings?' + #13#10#13#10
        + Dir + #13#10#13#10 + 'Choose No to keep them for a later install.', mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES) then begin
      Sleep(3000);   { give the watchdog a moment to stop Lumi }
      DelTree(Dir, True, True, True);
    end;
    DelTree(ExpandConstant('{localappdata}\Lumi Setup'), True, True, True);
  end;
end;
