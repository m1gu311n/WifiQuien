; Instalador de WifiQuién para Windows (Inno Setup 6).
; Uso:  powershell -ExecutionPolicy Bypass -File packaging\build_installer.ps1
; Necesita target\release\WifiQuien.exe (npx tauri build --no-bundle) y target\release\wifiquien-console.exe.
;
; Mismo AppId que la 0.9.1: instala encima, conserva la carpeta y el desinstalador, y el botón «Actualizar ahora»
; de la 0.9.1 (que lanza este instalador con /SILENT /RELANZAR=1) salta directamente a esta versión.

#define AppName "WifiQuién"
#ifndef AppVersion
  #define AppVersion "0.9.3"
#endif
#define AppExe "WifiQuien.exe"
#define Bin "..\target\release"

[Setup]
AppId={{6B3E5F0A-2C1D-4E8B-9A7F-57C1E2D9B0A3}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion} (beta)
AppPublisher=WifiQuién (código abierto)
AppComments=Mira quién está en tu wifi. Herramienta para mirar, no para entrar.
VersionInfoVersion={#AppVersion}
DefaultDirName={autopf}\WifiQuien
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
LicenseFile=..\LICENSE
OutputDir=..\dist
OutputBaseFilename=WifiQuien-{#AppVersion}-instalador
SetupIconFile=wifiquien.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
; Se instala solo para el usuario actual: no hace falta ser administrador
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; La 0.9.3 usa WebView2, que pide Windows 10 o posterior
MinVersion=10.0
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
es.NeedWebView2=WifiQuién necesita el componente WebView2 de Microsoft, que no está en este equipo.%n%nDescárgalo gratis de https://developer.microsoft.com/microsoft-edge/webview2/ (Evergreen Bootstrapper) y vuelve a abrir este instalador.
en.NeedWebView2=WifiQuién needs Microsoft's WebView2 component, which is not on this computer.%n%nGet it free from https://developer.microsoft.com/microsoft-edge/webview2/ (Evergreen Bootstrapper) and run this installer again.
es.InstallingWebView2=Instalando WebView2 de Microsoft…
en.InstallingWebView2=Installing Microsoft WebView2…

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#Bin}\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion
; Lanzador de consola: «wifiquien devices» en PowerShell espera a la orden y devuelve su código
Source: "{#Bin}\wifiquien-console.exe"; DestDir: "{app}"; DestName: "wifiquien.com"; Flags: ignoreversion
#if FileExists(SourcePath + "..\wifiquien\data\oui.csv")
Source: "..\wifiquien\data\oui.csv"; DestDir: "{app}\data"; Flags: ignoreversion
#endif
Source: "..\LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion
Source: "..\Leeme.txt"; DestDir: "{app}"; Flags: ignoreversion isreadme
#if FileExists(SourcePath + "..\dist\MicrosoftEdgeWebview2Setup.exe")
  #define WithWebView2
Source: "..\dist\MicrosoftEdgeWebview2Setup.exe"; DestDir: "{tmp}"; Flags: dontcopy
#endif

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\Léeme"; Filename: "{app}\Leeme.txt"
Name: "{group}\{cm:UninstallProgram,{#AppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
; actualización desde la propia app (Ajustes → Actualizar): instalación silenciosa y se vuelve a abrir
Filename: "{app}\{#AppExe}"; Flags: nowait skipifnotsilent; Check: Relanzar

[UninstallRun]
; quita el arranque automático si se había activado en Ajustes
Filename: "reg.exe"; Parameters: "delete HKCU\Software\Microsoft\Windows\CurrentVersion\Run /v WifiQuien /f"; Flags: runhidden; RunOnceId: "QuitarArranque"

[Code]
function Relanzar: Boolean;
begin
  Result := ExpandConstant('{param:relanzar|0}') = '1';
end;

{ WebView2 instalado = existe su clave «pv» con una versión distinta de 0.0.0.0 (por máquina o por usuario). }
function HasWebView2Key(Root: Integer; Key: String): Boolean;
var
  V: String;
begin
  Result := RegQueryStringValue(Root, Key, 'pv', V) and (V <> '') and (V <> '0.0.0.0');
end;

function HasWebView2: Boolean;
begin
  Result :=
    HasWebView2Key(HKLM, 'SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}') or
    HasWebView2Key(HKLM, 'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}') or
    HasWebView2Key(HKCU, 'Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}');
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
#ifdef WithWebView2
var
  Code: Integer;
#endif
begin
  Result := '';
  if HasWebView2 then
    Exit;
#ifdef WithWebView2
  { El instalador oficial de Microsoft (va dentro): descarga e instala WebView2 sin preguntar. }
  WizardForm.PreparingLabel.Caption := CustomMessage('InstallingWebView2');
  ExtractTemporaryFile('MicrosoftEdgeWebview2Setup.exe');
  Exec(ExpandConstant('{tmp}\MicrosoftEdgeWebview2Setup.exe'), '/silent /install', '', SW_HIDE,
    ewWaitUntilTerminated, Code);
  if HasWebView2 then
    Exit;
#endif
  Result := CustomMessage('NeedWebView2');
end;
