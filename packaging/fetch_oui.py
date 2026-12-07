"""Descarga la base de fabricantes del IEEE (dominio público) en wifiquien/data/oui.csv para meterla en los
ejecutables. La usan build.ps1, build_linux.sh y build_macos.sh.

El IEEE rechaza (HTTP 418) las descargas sin un User-Agent propio, así que se identifica como WifiQuién. Si aun así
no se puede descargar, NO rompe la compilación: el ejecutable sale sin base incluida y el usuario puede descargarla
desde la app (Configuración o `wifiquien update-oui`). Devuelve 0 siempre; avisa por la salida estándar.
"""

import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from wifiquien import __version__  # noqa: E402
from wifiquien.oui import IEEE_URL, parse_oui_csv  # noqa: E402

DEST = ROOT / "wifiquien" / "data" / "oui.csv"


def main() -> int:
    if DEST.exists() and len(parse_oui_csv(DEST.read_text(encoding="utf-8", errors="replace"))) > 1000:
        print(f"Base de fabricantes ya presente: {DEST}")
        return 0
    req = urllib.request.Request(IEEE_URL, headers={
        "User-Agent": f"WifiQuien/{__version__} (+https://github.com/m1gu311n/WifiQuien)"})
    for attempt in range(1, 4):
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                text = r.read().decode("utf-8", errors="replace")
            n = len(parse_oui_csv(text))
            if n < 1000:
                raise RuntimeError(f"la descarga no parece una base OUI válida ({n} filas)")
            DEST.parent.mkdir(parents=True, exist_ok=True)
            DEST.write_text(text, encoding="utf-8")
            print(f"Base de fabricantes descargada: {n} fabricantes.")
            return 0
        except Exception as exc:  # noqa: BLE001
            print(f"Intento {attempt}: no se pudo descargar la base de fabricantes ({exc}).")
            time.sleep(5 * attempt)
    print("AVISO: el ejecutable se crea SIN base de fabricantes incluida; se puede descargar desde la app.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
