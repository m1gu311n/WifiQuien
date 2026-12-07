#!/usr/bin/env bash
# Crea el ejecutable de Linux y un paquete .tar.gz listo para instalar.
# Uso (desde la carpeta del proyecto):  bash packaging/linux/build_linux.sh
# Resultado: dist/WifiQuien-<versión>-linux-x86_64.tar.gz
set -euo pipefail
cd "$(dirname "$0")/../.."

PY="${PYTHON:-python3}"
VERSION=$("$PY" -c "import wifiquien; print(wifiquien.__version__)")
"$PY" -m pip install --quiet pyinstaller PySide6-Essentials

"$PY" packaging/fetch_oui.py          # base de fabricantes (si el IEEE no deja, se compila sin ella)
OUI_DATA=()
[ -f wifiquien/data/oui.csv ] && OUI_DATA=(--add-data "wifiquien/data/oui.csv:wifiquien/data")

EXCLUDE=""
for m in PySide6.QtWebEngineCore PySide6.QtWebEngineWidgets PySide6.QtQml PySide6.QtQuick PySide6.QtPdf \
         PySide6.QtMultimedia PySide6.QtCharts PySide6.QtNetwork PySide6.QtSql tkinter unittest; do
    EXCLUDE="$EXCLUDE --exclude-module=$m"
done

# shellcheck disable=SC2086
"$PY" -m PyInstaller --noconfirm --clean --onefile --windowed --name wifiquien \
    ${OUI_DATA[@]+"${OUI_DATA[@]}"} \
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
