# Crea dist\WifiQuien.exe (un solo archivo, sin necesidad de Python).
# Uso:  powershell -ExecutionPolicy Bypass -File packaging\build.ps1
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

# En GitHub Actions usa el Python de setup-python ($env:pythonLocation); en casa, el lanzador «py»
$py = if ($env:pythonLocation) { Join-Path $env:pythonLocation "python.exe" } else { "py" }
& $py -m pip install --disable-pip-version-check -q pyinstaller PySide6-Essentials

# La base de fabricantes va dentro del .exe
& $py packaging\fetch_oui.py   # si el IEEE no deja descargarla, se compila sin ella
$ouiData = @()
if (Test-Path "wifiquien\data\oui.csv") { $ouiData = @("--add-data", "wifiquien\data\oui.csv;wifiquien\data") }

# Solo usamos QtCore, QtGui, QtWidgets y QtSvg (iconos): fuera todo lo demás para que pese menos
$exclude = @(
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick",
    "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtQuickWidgets", "PySide6.QtPdf",
    "PySide6.QtPdfWidgets", "PySide6.Qt3DCore", "PySide6.QtMultimedia", "PySide6.QtCharts",
    "PySide6.QtDataVisualization", "PySide6.QtNetwork", "PySide6.QtSql",
    "tkinter", "unittest"
) | ForEach-Object { "--exclude-module=$_" }

& $py -m PyInstaller --noconfirm --clean --onefile --windowed `
    --name WifiQuien `
    --icon packaging\wifiquien.ico `
    @ouiData `
    --add-data "wifiquien\data\wifiquien.png;wifiquien\data" `
    @exclude `
    packaging\wifiquien_gui.py

Get-Item dist\WifiQuien.exe | Select-Object Name, @{n="MB"; e={[math]::Round($_.Length / 1MB, 1)}}
