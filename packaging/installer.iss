; Instalador de WifiQuién para Windows (Inno Setup 6).
; Uso:  powershell -ExecutionPolicy Bypass -File packaging\build_installer.ps1
; Necesita dist\WifiQuien.exe (lo crea packaging\build.ps1).

#define AppName "WifiQuién"
#define AppVersion "0.9.0"
#define AppExe "WifiQuien.exe"

[Setup]
AppId={{6B3E5F0A-2C1D-4E8B-9A7F-57C1E2D9B0A3}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion} (beta)
AppPublisher=WifiQuién (código abierto)
AppComments=Mira quién está en tu wifi. Herramienta para mirar, no para entrar.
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
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion
Source: "..\Leeme.txt"; DestDir: "{app}"; Flags: ignoreversion isreadme

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\Léeme"; Filename: "{app}\Leeme.txt"
Name: "{group}\{cm:UninstallProgram,{#AppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
; actualización desde la propia app (Preferencias → Actualizar): instalación silenciosa y se vuelve a abrir
Filename: "{app}\{#AppExe}"; Flags: nowait skipifnotsilent; Check: Relanzar

[UninstallRun]
; quita el arranque automático si se había activado en Ajustes
Filename: "reg.exe"; Parameters: "delete HKCU\Software\Microsoft\Windows\CurrentVersion\Run /v WifiQuien /f"; Flags: runhidden; RunOnceId: "QuitarArranque"

[Code]
function Relanzar: Boolean;
begin
  Result := ExpandConstant('{param:relanzar|0}') = '1';
end;
