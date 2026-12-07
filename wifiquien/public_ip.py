"""IP pública (opcional): saber si la operadora te la ha cambiado.

Solo importa si usas acceso remoto a casa (puertos abiertos, DNS dinámico, VPN): cuando la IP
cambia, esas cosas dejan de funcionar hasta que las actualizas.

AVISO DE PRIVACIDAD: para conocer la IP pública hay que preguntar a un servidor de fuera. Se usa
https://1.1.1.1/cdn-cgi/trace (Cloudflare, el mismo proveedor que el test de velocidad). Solo se
consulta si activas esta opción, como mucho una vez cada 30 minutos.
"""

from __future__ import annotations

import ipaddress
import urllib.request

URL = "https://1.1.1.1/cdn-cgi/trace"
UA = {"User-Agent": "WifiQuien"}
MIN_MINUTES = 30


def parse_trace(text: str) -> str | None:
    for line in text.splitlines():
        if line.startswith("ip="):
            value = line[3:].strip()
            try:
                return str(ipaddress.ip_address(value))
            except ValueError:
                return None
    return None


def fetch(timeout: float = 6.0) -> str | None:
    req = urllib.request.Request(URL, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 (URL fija, https)
        return parse_trace(resp.read(4096).decode("utf-8", "replace"))


def changed(previous: str | None, current: str | None) -> bool:
    return bool(previous and current and previous != current)
