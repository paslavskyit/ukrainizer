; ЇҐЄ Studio installer (Inno Setup 6). Built by installer\build.ps1, which prepares the folder {#Src} and passes Version, Src, Out.
; Per-user by default. Protected folders require an all-users installation.
#ifndef Version
  #error Run installer\build.ps1
#endif

[Setup]
AppId={{7E1C5B0A-3C1F-4B52-9D0E-5A7B1F2E9C41}
AppName=ЇҐЄ Studio
AppVersion={#Version}
AppVerName=ЇҐЄ Studio {#Version}
AppPublisher=ЇҐЄ
VersionInfoVersion={#Version}
DefaultDirName={autopf}\YiGeYe Studio
DisableProgramGroupPage=yes
DisableDirPage=no
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
UsePreviousPrivileges=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; Windows 10 1809: the first one with the pseudo console the built-in terminal needs
MinVersion=10.0.17763
OutputDir={#Out}
OutputBaseFilename=YiGeYe-Studio-Setup-{#Version}
SetupIconFile={#Src}\studio\shell\studio.ico
UninstallDisplayIcon={app}\studio\shell\studio.ico
UninstallDisplayName=ЇҐЄ Studio
WizardStyle=modern
#ifdef Fast
Compression=zip/1
#else
Compression=lzma2/max
#endif
#ifndef Fast
SolidCompression=yes
#endif
; pythonw.exe has no window to close politely; Studio itself refuses to update while an AI session or a translation runs
CloseApplications=force
RestartApplications=no

[Languages]
Name: "uk"; MessagesFile: "compiler:Languages\Ukrainian.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"

[InstallDelete]
; files a newer version no longer has must not stay behind
Type: filesandordirs; Name: "{app}\skill"
Type: filesandordirs; Name: "{app}\studio"
Type: filesandordirs; Name: "{app}\tools"
Type: filesandordirs; Name: "{app}\dicts"
Type: filesandordirs; Name: "{app}\venv_uk"

[Files]
Source: "{#Src}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[INI]
Filename: "{app}\install-mode.ini"; Section: "Studio"; Key: "Scope"; String: "machine"; Check: IsAdminInstallMode; Flags: uninsdeleteentry uninsdeletesectionifempty uninsdeletefileifempty

[Icons]
Name: "{autoprograms}\ЇҐЄ Studio"; Filename: "{app}\venv_uk\Scripts\pythonw.exe"; Parameters: """{app}\studio\studio.py"""; WorkingDir: "{app}"; IconFilename: "{app}\studio\shell\studio.ico"
Name: "{autodesktop}\ЇҐЄ Studio"; Filename: "{app}\venv_uk\Scripts\pythonw.exe"; Parameters: """{app}\studio\studio.py"""; WorkingDir: "{app}"; IconFilename: "{app}\studio\shell\studio.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\venv_uk\Scripts\python.exe"; Parameters: "-I ""{app}\tools\after_install.py"" install --home ""{code:HomeDir}"""; StatusMsg: "Підключаю скіл до Claude Code…"; Flags: runhidden runasoriginaluser
Filename: "{app}\venv_uk\Scripts\pythonw.exe"; Parameters: """{app}\studio\studio.py"""; WorkingDir: "{app}"; Description: "Відкрити ЇҐЄ Studio"; Flags: nowait postinstall skipifsilent
Filename: "{app}\venv_uk\Scripts\pythonw.exe"; Parameters: """{app}\studio\studio.py"""; WorkingDir: "{app}"; Flags: nowait runasoriginaluser; Check: IsUpdate

[UninstallRun]
Filename: "{app}\venv_uk\Scripts\python.exe"; Parameters: "-I ""{app}\tools\after_install.py"" remove"; Flags: runhidden; RunOnceId: "SkillLink"

[UninstallDelete]
; what Python wrote next to its files; games and settings are elsewhere and stay
Type: filesandordirs; Name: "{app}\skill"
Type: filesandordirs; Name: "{app}\studio"
Type: filesandordirs; Name: "{app}\tools"
Type: filesandordirs; Name: "{app}\venv_uk"

[Code]
var
  HomePage: TInputDirWizardPage;

function IsUpdate: Boolean;
var I: Integer;
begin
  Result := False;
  for I := 1 to ParamCount do
    if CompareText(ParamStr(I), '/UPDATE') = 0 then Result := True;
end;

function SettingsFile: String;
begin
  Result := ExpandConstant('{localappdata}\YiGeYe\studio.json');
end;

function IsProgramRoot(Dir: String): Boolean;
var Leaf: String;
begin
  Leaf := Lowercase(ExtractFileName(RemoveBackslashUnlessRoot(Dir)));
  Result := (Leaf = 'program files') or (Leaf = 'program files (x86)');
end;

procedure InitializeWizard;
begin
  WizardForm.SelectDirLabel.Caption :=
    'Виберіть окрему теку для Studio. Для встановлення в Program Files на будь-якому диску запустіть інсталятор у режимі «Для всіх користувачів».';
  HomePage := CreateInputDirPage(wpSelectDir, 'Тека проєктів', 'Де зберігати ваші переклади?',
    'Тут лежатимуть проєкти ігор: тексти, глосарії, збірки модів. Розпаковані файли гри бувають великими, тож краще обрати диск, де вільно хоча б 20 ГБ. ' +
    'Теку можна змінити потім у налаштуваннях Studio. Оновлення й видалення програми її не чіпають.', False, 'YiGeYe');
  HomePage.Add('');
  HomePage.Values[0] := ExpandConstant('{param:HOME|{%USERPROFILE}\YiGeYe}');
end;

function HomeDir(Param: String): String;
begin
  Result := RemoveBackslashUnlessRoot(HomePage.Values[0]);
end;

{ an earlier choice is kept: Studio changes it in its settings }
function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := (PageID = HomePage.ID) and FileExists(SettingsFile);
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if CurPageID = wpSelectDir then
  begin
    if IsProgramRoot(WizardDirValue) then
      WizardForm.DirEdit.Text := AddBackslash(WizardDirValue) + 'YiGeYe Studio';
    if (not IsAdminInstallMode) and IsProgramRoot(ExtractFileDir(WizardDirValue)) then
    begin
      MsgBox('Для запису в Program Files запустіть інсталятор повторно та виберіть встановлення для всіх користувачів. Або виберіть іншу теку, наприклад D:\Apps\YiGeYe Studio.', mbError, MB_OK);
      Result := False;
    end;
  end;
  if (CurPageID = HomePage.ID) and
     (Pos(Lowercase(AddBackslash(WizardDirValue)), Lowercase(AddBackslash(HomePage.Values[0]))) = 1) then
  begin
    MsgBox('Це тека самої програми: оновлення її замінює. Оберіть іншу теку для проєктів.', mbError, MB_OK);
    Result := False;
  end;
end;

function RunOwn(Args: String): Boolean;
var Code: Integer;
begin
  Result := Exec(ExpandConstant('{app}\venv_uk\Scripts\python.exe'), '-I "' + ExpandConstant('{app}\tools\after_install.py') + '" ' + Args,
    '', SW_HIDE, ewWaitUntilTerminated, Code) and (Code = 0);
end;

{ translations are never deleted: say where they stay, and ask about the settings. Without windows: only with /FORGET=1 }
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Text, F: String;
  Lines: TArrayOfString;
  Forget: Boolean;
begin
  if CurUninstallStep <> usUninstall then Exit;
  Text := '';
  F := ExpandConstant('{tmp}\home.txt');
  if RunOwn('home "' + F + '"') and LoadStringsFromFile(F, Lines) and (GetArrayLength(Lines) > 0) and DirExists(Lines[0]) then
    Text := 'Ваші переклади, глосарії й зібрані моди лишаються тут:' + #13#10 + Lines[0] + #13#10#13#10;
  Text := Text + 'Видалити ще й налаштування Studio: збережені ключі API, ліміти, вигляд вікна?' + #13#10 +
    'Перекладів, вашого словника й спільних написів це не зачепить.' + #13#10#13#10 +
    'Якщо збираєтеся встановити Studio знову, натисніть «Ні».';
  Log(Text);
  if UninstallSilent then
    Forget := ExpandConstant('{param:FORGET|0}') = '1'
  else
    Forget := MsgBox(Text, mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES;
  if Forget then RunOwn('forget');
end;
