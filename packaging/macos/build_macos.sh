#!/usr/bin/env bash
# EXPERIMENTAL: crea WifiQuien.app para macOS y un .zip. No se ha probado en un Mac real.
# Uso (en un Mac, desde la carpeta del proyecto):  bash packaging/macos/build_macos.sh
set -euo pipefail
cd "$(dirname "$0")/../.."

VERSION=$(python3 -c "import wifiquien; print(wifiquien.__version__)")
python3 -m pip install --quiet pyinstaller PySide6-Essentials

if [ ! -f wifiquien/data/oui.csv ]; then
    mkdir -p wifiquien/data
    python3 -c "import urllib.request; urllib.request.urlretrieve('https://standards-oui.ieee.org/oui/oui.csv', 'wifiquien/data/oui.csv')"
fi

python3 -m PyInstaller --noconfirm --clean --windowed --name WifiQuien \
    --add-data "wifiquien/data/oui.csv:wifiquien/data" \
    --add-data "wifiquien/data/wifiquien.png:wifiquien/data" \
    --exclude-module tkinter --exclude-module unittest \
    packaging/wifiquien_gui.py

cd dist
ditto -c -k --keepParent WifiQuien.app "WifiQuien-$VERSION-macos-experimental.zip"
echo "Listo: dist/WifiQuien-$VERSION-macos-experimental.zip (sin firmar ni notarizar)"
