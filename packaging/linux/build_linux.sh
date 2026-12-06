#!/usr/bin/env bash
# Crea el ejecutable de Linux y un paquete .tar.gz listo para instalar.
# Uso (desde la carpeta del proyecto):  bash packaging/linux/build_linux.sh
# Resultado: dist/WifiQuien-<versión>-linux-x86_64.tar.gz
set -euo pipefail
cd "$(dirname "$0")/../.."

VERSION=$(python3 -c "import wifiquien; print(wifiquien.__version__)")
python3 -m pip install --quiet pyinstaller PySide6-Essentials

if [ ! -f wifiquien/data/oui.csv ]; then
    mkdir -p wifiquien/data
    python3 -c "import urllib.request; urllib.request.urlretrieve('https://standards-oui.ieee.org/oui/oui.csv', 'wifiquien/data/oui.csv')"
fi

EXCLUDE=""
for m in PySide6.QtWebEngineCore PySide6.QtWebEngineWidgets PySide6.QtQml PySide6.QtQuick PySide6.QtPdf \
         PySide6.QtMultimedia PySide6.QtCharts PySide6.QtNetwork PySide6.QtSql tkinter unittest; do
    EXCLUDE="$EXCLUDE --exclude-module=$m"
done

# shellcheck disable=SC2086
python3 -m PyInstaller --noconfirm --clean --onefile --windowed --name wifiquien \
    --add-data "wifiquien/data/oui.csv:wifiquien/data" \
    --add-data "wifiquien/data/wifiquien.png:wifiquien/data" \
    $EXCLUDE packaging/wifiquien_gui.py

PKG="dist/WifiQuien-$VERSION-linux-x86_64"
rm -rf "$PKG"
mkdir -p "$PKG"
cp dist/wifiquien "$PKG/"
cp packaging/linux/wifiquien.desktop packaging/linux/install.sh wifiquien/data/wifiquien.png LICENSE Leeme.txt "$PKG/"
chmod +x "$PKG/install.sh" "$PKG/wifiquien"
tar -C dist -czf "$PKG.tar.gz" "$(basename "$PKG")"
echo "Listo: $PKG.tar.gz"
