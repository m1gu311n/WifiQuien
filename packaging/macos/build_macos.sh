#!/usr/bin/env bash
# EXPERIMENTAL: crea WifiQuien.app para macOS y un .zip. No se ha probado en un Mac real.
# Uso (en un Mac, desde la carpeta del proyecto):  bash packaging/macos/build_macos.sh
set -euo pipefail
cd "$(dirname "$0")/../.."

PY="${PYTHON:-python3}"
VERSION=$("$PY" -c "import wifiquien; print(wifiquien.__version__)")
"$PY" -m pip install --quiet pyinstaller PySide6-Essentials

"$PY" packaging/fetch_oui.py          # base de fabricantes (si el IEEE no deja, se compila sin ella)
OUI_DATA=()
[ -f wifiquien/data/oui.csv ] && OUI_DATA=(--add-data "wifiquien/data/oui.csv:wifiquien/data")

"$PY" -m PyInstaller --noconfirm --clean --windowed --name WifiQuien \
    ${OUI_DATA[@]+"${OUI_DATA[@]}"} \
    --add-data "wifiquien/data/wifiquien.png:wifiquien/data" \
    --exclude-module tkinter --exclude-module unittest \
    packaging/wifiquien_gui.py

cd dist
ditto -c -k --keepParent WifiQuien.app "WifiQuien-$VERSION-macos-experimental.zip"
echo "Listo: dist/WifiQuien-$VERSION-macos-experimental.zip (sin firmar ni notarizar)"
