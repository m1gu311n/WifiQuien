# Crea dist\WifiQuien.exe (un solo archivo, sin necesidad de Python).
# Uso:  powershell -ExecutionPolicy Bypass -File packaging\build.ps1
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

py -m pip install --disable-pip-version-check -q pyinstaller PySide6-Essentials

# La base de fabricantes va dentro del .exe
if (-not (Test-Path "wifiquien\data\oui.csv")) {
    New-Item -ItemType Directory -Force "wifiquien\data" | Out-Null
    py -c "import urllib.request; urllib.request.urlretrieve('https://standards-oui.ieee.org/oui/oui.csv', r'wifiquien\data\oui.csv')"
}

# Solo usamos QtCore, QtGui y QtWidgets: fuera todo lo demás para que pese menos
$exclude = @(
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick",
    "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtQuickWidgets", "PySide6.QtPdf",
    "PySide6.QtPdfWidgets", "PySide6.Qt3DCore", "PySide6.QtMultimedia", "PySide6.QtCharts",
    "PySide6.QtDataVisualization", "PySide6.QtNetwork", "PySide6.QtSql", "PySide6.QtSvg",
    "tkinter", "unittest"
) | ForEach-Object { "--exclude-module=$_" }

py -m PyInstaller --noconfirm --clean --onefile --windowed `
    --name WifiQuien `
    --icon packaging\wifiquien.ico `
    --add-data "wifiquien\data\oui.csv;wifiquien\data" `
    --add-data "wifiquien\data\wifiquien.png;wifiquien\data" `
    @exclude `
    packaging\wifiquien_gui.py

Get-Item dist\WifiQuien.exe | Select-Object Name, @{n="MB"; e={[math]::Round($_.Length / 1MB, 1)}}
