; Inno Setup Script for Trader Role-Play Analyzer (交易员扮演法智能分析平台)
; 仅打包 PyInstaller --onedir 目录产物为标准 Windows 安装程序 TraderAnalyzer-Setup-win64.exe

#define MyAppName "交易员扮演法智能分析平台"
#define MyAppExeName "TraderAnalyzer.exe"
#define MyAppVersion "2.1.0"
#define MyAppPublisher "TraderAnalyzer Pro OpenSource"
#define MyAppURL "https://github.com/gouqizi2214730-source/trader-analyzer"

[Setup]
AppId={{8E74F9C2-4D19-4E3A-9B61-7A2C8F902100}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} v{#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}/releases
DefaultDirName={autopf}\TraderAnalyzer
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir=..\dist\installer
OutputBaseFilename=TraderAnalyzer-Setup-win64
SetupIconFile=..\assets\app_icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName} v{#MyAppVersion}
Compression=lzma2/fast
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ChangesAssociations=yes

[Languages]
Name: "chinesesimplified"; MessagesFile: "compiler:Default.isl"

[Messages]
SetupWindowTitle=安装 - %1
ButtonNext=下一步(&N) >
ButtonBack=< 上一步(&B)
ButtonInstall=立即安装(&I)
ButtonCancel=取消(&C)
ButtonFinish=完成(&F)
ButtonBrowse=浏览(&R)...
WelcomeLabel1=欢迎使用 [name] 安装向导
WelcomeLabel2=本向导将在您的电脑上安装 [name/ver]。%n%n本平台包含：交易员扮演学习训练舱、AI 历史模式操作预测、43,021 笔真实 BitMEX 五维画像分析、多周期 K 线与仓位时间线、多数据源 API 中心及本地(Ollama/vLLM/LM Studio)与云端大模型集成。%n%n建议在继续安装前关闭其他冲突程序。
ClickNext=点击“下一步”继续，或点击“取消”退出安装向导。
SelectDirDesc=您希望将 [name] 安装在何处？
SelectDirLabel3=安装程序将把 [name] 安装到以下文件夹中。
SelectDirBrowseLabel=若要继续，请点击“下一步”。如果您想选择其他安装目录，请点击“浏览”。
DiskSpaceMBLabel=至少需要 [mb] MB 的可用磁盘空间。
SelectTasksDesc=请选择安装过程中需要执行的附加任务：
SelectTasksLabel2=请选择在安装 [name] 时需要创建的快捷方式选项，然后点击“下一步”。
ReadyLabel1=准备开始安装 [name]
ReadyLabel2a=请点击“立即安装”将 [name] 安装到您的计算机中。
InstallingLabel=正在安装 [name]，请稍候...
FinishedHeadingLabel=已完成 [name] 安装向导
FinishedLabelNoIcons=安装程序已在您的电脑上成功安装 [name]。
FinishedLabel=安装程序已在您的电脑上成功安装 [name]。您可以通过桌面或开始菜单快捷方式启动本程序。
ClickFinish=点击“完成”退出安装向导。

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式(&D)"; GroupDescription: "附加桌面图标:"; Flags: checkedonce

[Files]
Source: "..\dist\TraderAnalyzer\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\dist\TraderAnalyzer\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\assets\app_icon.ico"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\assets\app_icon.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "立即启动 {#MyAppName}"; Flags: nowait postinstall skipifsilent
