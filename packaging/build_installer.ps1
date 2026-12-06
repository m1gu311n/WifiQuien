# Crea el instalador dist\WifiQuien-<versión>-instalador.exe con Inno Setup 6.
# Uso:  powershell -ExecutionPolicy Bypass -File packaging\build_installer.ps1
# Si no tienes Inno Setup:  winget install JRSoftware.InnoSetup
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

if (-not (Test-Path "dist\WifiQuien.exe")) {
    Write-Host "No existe dist\WifiQuien.exe: lo creo primero..."
    & powershell -ExecutionPolicy Bypass -File packaging\build.ps1
}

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

& $iscc "packaging\installer.iss"
Get-ChildItem dist\WifiQuien-*-instalador.exe | Select-Object Name, @{n="MB"; e={[math]::Round($_.Length / 1MB, 1)}}
