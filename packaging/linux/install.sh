#!/usr/bin/env bash
# Instala WifiQuién para tu usuario (sin sudo): programa, icono y entrada en el menú.
# Uso:  ./install.sh          Desinstalar:  ./install.sh --uninstall
set -euo pipefail
cd "$(dirname "$0")"

BIN="$HOME/.local/bin"
APPS="$HOME/.local/share/applications"
ICONS="$HOME/.local/share/icons/hicolor/256x256/apps"

if [ "${1:-}" = "--uninstall" ]; then
    rm -f "$BIN/wifiquien" "$APPS/wifiquien.desktop" "$ICONS/wifiquien.png"
    echo "WifiQuién desinstalado. Tus datos siguen en ~/.local/share/wifiquien (bórralos si quieres)."
    exit 0
fi

mkdir -p "$BIN" "$APPS" "$ICONS"
install -m 755 wifiquien "$BIN/wifiquien"
install -m 644 wifiquien.png "$ICONS/wifiquien.png"
install -m 644 wifiquien.desktop "$APPS/wifiquien.desktop"
command -v update-desktop-database >/dev/null && update-desktop-database "$APPS" || true
echo "WifiQuién instalado. Búscalo en el menú de aplicaciones o escribe: wifiquien"
case ":$PATH:" in *":$BIN:"*) ;; *) echo "Nota: añade $BIN a tu PATH para usarlo desde la terminal.";; esac
