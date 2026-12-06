"""Fabricante de cada dispositivo a partir de su MAC (base OUI del IEEE)."""

from __future__ import annotations

import csv
import io
import urllib.request
from functools import lru_cache
from pathlib import Path

BUNDLED_FILE = Path(__file__).parent / "data" / "oui.csv"  # la que va dentro del .exe


def user_file() -> Path:
    """La que descarga el usuario con «update-oui»; tiene prioridad sobre la incluida."""
    from wifiquien.paths import data_dir

    return data_dir() / "oui.csv"
IEEE_URL = "https://standards-oui.ieee.org/oui/oui.csv"

PRIVATE_LABEL = "MAC privada (móvil o portátil)"
UNKNOWN_LABEL = "Desconocido"


def is_private_mac(mac: str | None) -> bool:
    """True si la MAC es aleatoria/local (bit 'locally administered' activo).

    iOS, Android y Windows usan MAC aleatorias por red, así que esos aparatos
    no tienen fabricante consultable.
    """
    if not mac:
        return False
    try:
        first = int(mac.replace("-", ":").split(":")[0], 16)
    except ValueError:
        return False
    return bool(first & 0b10)


def parse_oui_csv(text: str) -> dict[str, str]:
    table: dict[str, str] = {}
    reader = csv.reader(io.StringIO(text))
    for row in reader:
        if len(row) < 3 or row[0] == "Registry":
            continue
        prefix = row[1].strip().upper()
        name = row[2].strip()
        if len(prefix) == 6 and name:
            table[prefix] = name
    return table


@lru_cache(maxsize=1)
def _table() -> dict[str, str]:
    for path in (user_file(), BUNDLED_FILE):
        if path.exists():
            return parse_oui_csv(path.read_text(encoding="utf-8", errors="replace"))
    return {}


def has_database() -> bool:
    return bool(_table())


def vendor(mac: str | None, table: dict[str, str] | None = None) -> str:
    if not mac:
        return UNKNOWN_LABEL
    if is_private_mac(mac):
        return PRIVATE_LABEL
    prefix = mac.replace(":", "").replace("-", "").upper()[:6]
    return (table if table is not None else _table()).get(prefix, UNKNOWN_LABEL)


def update_database(url: str = IEEE_URL, timeout: float = 60) -> int:
    """Descarga la base OUI del IEEE (dominio público) y devuelve cuántos fabricantes tiene."""
    req = urllib.request.Request(url, headers={"User-Agent": "WifiQuien/0.0.1"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        text = resp.read().decode("utf-8", errors="replace")
    table = parse_oui_csv(text)
    if len(table) < 1000:
        raise RuntimeError("La descarga no parece una base OUI válida.")
    user_file().write_text(text, encoding="utf-8")
    _table.cache_clear()
    return len(table)
