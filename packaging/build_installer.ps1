# Crea el instalador dist\WifiQuien-<versión>-instalador.exe con Inno Setup 6.
# Uso:  powershell -ExecutionPolicy Bypass -File packaging\build_installer.ps1
# Si no tienes Inno Setup:  winget install JRSoftware.InnoSetup
#
# Opcional: deja en dist\MicrosoftEdgeWebview2Setup.exe el instalador oficial de WebView2 (Evergreen
# Bootstrapper, https://go.microsoft.com/fwlink/p/?LinkId=2124703) y se incluye para los equipos sin WebView2.
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

if (-not (Test-Path "target\release\WifiQuien.exe") -or -not (Test-Path "target\release\wifiquien-console.exe")) {
    Write-Host "Faltan los ejecutables: los creo primero..."
    Push-Location app
    npm ci
    npx tauri build --no-bundle
    Pop-Location
    cargo build --release --locked -p wifiquien-console
}

$version = (Get-Content app\src-tauri\tauri.conf.json -Raw | ConvertFrom-Json).version

$candidates = @(
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe"
)
$iscc = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) {
    $cmd = Get-Command ISCC.exe -ErrorAction SilentlyContinue
    if ($cmd) { $iscc = $cmd.Source }
}
if (-not $iscc) {
    Write-Host "No encuentro Inno Setup 6 (ISCC.exe). Instálalo con:"
    Write-Host "    winget install JRSoftware.InnoSetup"
    exit 1
}

New-Item -ItemType Directory -Force dist | Out-Null
& $iscc "/DAppVersion=$version" "packaging\installer.iss"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Get-ChildItem "dist\WifiQuien-$version-instalador.exe" | Select-Object Name, @{n="MB"; e={[math]::Round($_.Length / 1MB, 1)}}
