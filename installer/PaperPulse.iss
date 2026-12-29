; PaperPulse Windows Installer Script (Inno Setup 6)
; Builds a single-file Setup wizard allowing custom install path with portable user_data inside {app}.

#define MyAppName "PaperPulse"
#ifndef MyAppVersion
  #define MyAppVersion "1.1.1"
#endif
#define MyAppPublisher "PaperPulse"
#define MyAppExeName "PaperPulse.exe"

[Setup]
AppId={{8E9B7D4A-3B56-4D7E-A71F-9B61E8C02F14}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={code:GetDefaultInstallDir}
DefaultGroupName={#MyAppName}
UsePreviousAppDir=yes
DisableDirPage=no
DisableProgramGroupPage=yes
DisableWelcomePage=no
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=PaperPulse-Setup-{#MyAppVersion}
SetupIconFile=..\paper_pulse\data\paper_pulse.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName} - 桌面最新文献小组件
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Messages]
SetupWindowTitle=安装 — %1
UninstallAppTitle=卸载 — %1
UninstallAppFullTitle=卸载 %1
ButtonBack=< 上一步(&B)
ButtonNext=下一步(&N) >
ButtonInstall=立即安装(&I)
ButtonFinish=完成(&F)
ButtonCancel=取消
ButtonYes=是(&Y)
ButtonYesToAll=全部为是(&A)
ButtonNo=否(&N)
ButtonNoToAll=全部为否(&O)
ButtonBrowse=浏览(&R)...
ButtonNewFolder=新建文件夹(&M)
WelcomeLabel1=欢迎使用 [name] 安装向导
WelcomeLabel2=本程序将在您的电脑上安装 [name/ver]（Windows 桌面最新文献小组件）。%n%n· 无需安装 Python 或任何运行库%n· 安装时可自由选择安装路径，运行数据与文献缓存将默认保存在安装目录下（不占 C 盘）%n%n点击「下一步」继续安装。
WizardSelectDir=选择安装位置
SelectDirDesc=您想将 [name] 安装到哪个文件夹？
SelectDirLabel3=安装程序将把 [name] 安装到以下文件夹中。%n所有运行数据、订阅配置和文献缓存将默认保存在此目录下的 user_data 文件夹内。
SelectDirBrowseLabel=如需更改目录，请点击「浏览」；确认无误后点击「下一步」。
DiskSpaceMBLabel=至少需要 [mb] MB 可用磁盘空间。
DiskSpaceGBLabel=至少需要 [gb] GB 可用磁盘空间。
WizardSelectTasks=选择附加任务
SelectTasksDesc=您希望安装程序执行哪些附加任务？
SelectTasksLabel2=勾选安装 [name] 时需要执行的附加选项，然后点击「下一步」。
WizardReady=准备安装
ReadyLabel1=安装程序已准备好将 [name] 安装到您的电脑中。
ReadyLabel2a=点击「立即安装」开始安装；如需修改安装目录或选项，请点击「上一步」。
ReadyMemoDir=目标安装目录（含运行数据与缓存目录 user_data）：
ReadyMemoTasks=附加任务：
WizardInstalling=正在安装
InstallingLabel=正在解压并安装 [name]，请稍候...
FinishedHeadingLabel=[name] 安装已完成
FinishedLabelNoIcons=[name] 已成功安装到您的电脑中。
FinishedLabel=[name] 已成功安装到您的电脑中。您可以通过桌面或开始菜单快捷方式启动它。
ClickFinish=点击「完成」退出安装向导。
ConfirmUninstall=确定要彻底卸载 %1 及其所有程序组件吗？
UninstallStatusLabel=正在从您的电脑中卸载 %1，请稍候...
UninstalledAll=%1 已成功从您的电脑中移除。
UninstalledMost=%1 卸载完成。%n%n部分数据文件（如保留的 user_data 缓存目录）未被删除，可按需手动清理。
ExitSetupTitle=退出安装
ExitSetupMessage=安装尚未完成。如果现在退出，程序将不会被安装。%n%n确定要退出安装向导吗？

[CustomMessages]
TaskDesktopIcon=创建桌面快捷方式
TaskAutoStart=Windows 开机自动启动（静默后台运行）
TaskGroupAdditional=快捷方式与启动项：
LaunchAfterInstall=立即启动 {#MyAppName}
UninstallGuide=卸载 {#MyAppName}
DirNotWritable=所选目录没有写入权限，无法在安装目录下保存运行数据与文献缓存：%n%n%1%n%n请选择 D 盘或其他个人可写目录（不要选择需要管理员权限的系统目录）。
ConfirmDeleteUserData=是否同时删除本地文献缓存、收藏记录与订阅配置？%n%n目录：%1%n%n（点击「否」可保留您的收藏与订阅，方便以后重新安装时继续使用）

[Tasks]
Name: "desktopicon"; Description: "{cm:TaskDesktopIcon}"; GroupDescription: "{cm:TaskGroupAdditional}"
Name: "autostart"; Description: "{cm:TaskAutoStart}"; GroupDescription: "{cm:TaskGroupAdditional}"; Flags: unchecked

[Dirs]
Name: "{app}\user_data"

[Files]
Source: "..\dist\PaperPulse\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\docs\*.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\docs\PaperPulse使用说明书.html"; DestDir: "{app}\docs"; DestName: "PaperPulse-Manual-CN.html"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#MyAppName}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"
Name: "{autoprograms}\{#MyAppName}\使用说明书"; Filename: "{app}\docs\PaperPulse-Manual-CN.html"
Name: "{autoprograms}\{#MyAppName}\{cm:UninstallGuide}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "PaperPulse"; ValueData: """{app}\{#MyAppExeName}"""; Flags: uninsdeletevalue; Tasks: autostart

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchAfterInstall}"; WorkingDir: "{app}"; Flags: nowait postinstall skipifsilent
Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; Flags: nowait skipifnotsilent; Check: ShouldRelaunchAfterSilentUpdate

[Code]
const
  DRIVE_FIXED = 3;

function GetDriveTypeW(lpRootPathName: string): UINT;
  external 'GetDriveTypeW@kernel32.dll stdcall';

function IsDirWritable(const DirPath: string): Boolean;
var
  ProbeDir, ProbeFile: string;
begin
  Result := False;
  ProbeDir := RemoveBackslashUnlessRoot(DirPath);
  while (ProbeDir <> '') and (not DirExists(ProbeDir)) do
  begin
    if ProbeDir = ExtractFileDir(ProbeDir) then
      Break;
    ProbeDir := ExtractFileDir(ProbeDir);
  end;
  if (ProbeDir = '') or (not DirExists(ProbeDir)) then
    Exit;
  ProbeFile := AddBackslash(ProbeDir) + '.paperpulse_write_test.tmp';
  if SaveStringToFile(ProbeFile, 'ok', False) then
  begin
    DeleteFile(ProbeFile);
    Result := True;
  end;
end;

function GetDefaultInstallDir(Param: string): string;
var
  DriveLetters: string;
  I: Integer;
  RootPath: string;
begin
  DriveLetters := 'DEFGHI';
  for I := 1 to Length(DriveLetters) do
  begin
    RootPath := DriveLetters[I] + ':\';
    if (GetDriveTypeW(RootPath) = DRIVE_FIXED) and IsDirWritable(RootPath) then
    begin
      Result := RootPath + '{#MyAppName}';
      Exit;
    end;
  end;
  Result := ExpandConstant('{localappdata}\Programs\{#MyAppName}');
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  ChosenDir: string;
begin
  Result := True;
  if CurPageID = wpSelectDir then
  begin
    ChosenDir := WizardDirValue;
    if not IsDirWritable(ChosenDir) then
    begin
      MsgBox(FmtMessage(CustomMessage('DirNotWritable'), [ChosenDir]), mbError, MB_OK);
      Result := False;
    end;
  end;
end;

function ShouldRelaunchAfterSilentUpdate: Boolean;
begin
  Result := ExpandConstant('{param:relaunch|0}') = '1';
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  UserDataDir: string;
  DataCfgFile: string;
  AppDir: string;
  RegVal: string;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    AppDir := ExpandConstant('{app}');
    // Remove autostart registry entry only if it points to this installation
    if RegQueryStringValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'PaperPulse', RegVal) then
    begin
      if Pos(Lowercase(AppDir), Lowercase(RegVal)) > 0 then
        RegDeleteValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'PaperPulse');
    end;
    UserDataDir := AddBackslash(AppDir) + 'user_data';
    DataCfgFile := AddBackslash(AppDir) + 'data_dir.json';

    if DirExists(UserDataDir) or FileExists(DataCfgFile) then
    begin
      if (not UninstallSilent) and
         (MsgBox(FmtMessage(CustomMessage('ConfirmDeleteUserData'), [UserDataDir]),
                 mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES) then
      begin
        if DirExists(UserDataDir) then
          DelTree(UserDataDir, True, True, True);
        if FileExists(DataCfgFile) then
          DeleteFile(DataCfgFile);
        RemoveDir(AppDir);
      end;
    end;
  end;
end;
