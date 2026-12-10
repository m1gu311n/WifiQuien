"""¿Qué router tienes? Modelo y fabricante, leídos de lo que el propio router anuncia.

Dos fuentes, las dos de solo lectura:
- La descripción UPnP (si el router tiene UPnP activo): fabricante, modelo y número.
- El título de la página de acceso al panel (lo mismo que verías al abrirla en el navegador).
No se inicia sesión ni se prueba ninguna contraseña.
"""

from __future__ import annotations

import html
import re
import urllib.request
from dataclasses import dataclass

from wifiquien import upnp


@dataclass
class RouterInfo:
    manufacturer: str | None = None
    model_name: str | None = None
    model_number: str | None = None
    friendly_name: str | None = None
    panel_title: str | None = None
    server_header: str | None = None
    serial_number: str | None = None

    @property
    def summary(self) -> str | None:
        parts = [p for p in (self.manufacturer, self.model_name, self.model_number) if p]
        if parts:
            # evita repetir "ZTE ZTE F680"
            out: list[str] = []
            for p in parts:
                if any(p.lower() in o.lower() for o in out):
                    continue                      # ya está dicho
                out = [o for o in out if o.lower() not in p.lower()]   # "ZTE" + "ZTE F680" -> "ZTE F680"
                out.append(p)
            return " ".join(out)
        return self.friendly_name or self.panel_title


def _tag(xml: str, name: str) -> str | None:
    m = re.search(rf"<{name}>(.*?)</{name}>", xml, re.S | re.I)
    return html.unescape(m.group(1).strip()) if m and m.group(1).strip() else None


def parse_description(xml: str) -> RouterInfo:
    """Lee la descripción UPnP. Usa el primer <device> (el router en sí)."""
    return RouterInfo(
        manufacturer=_tag(xml, "manufacturer"),
        model_name=_tag(xml, "modelName"),
        model_number=_tag(xml, "modelNumber"),
        friendly_name=_tag(xml, "friendlyName"),
        serial_number=clean_serial(_tag(xml, "serialNumber")),
    )


_PLACEHOLDER_SERIALS = {"", "na", "n/a", "none", "null", "unknown", "serial", "serialnumber", "123456789",
                        "12345678", "1234567890", "000000000000"}


def clean_serial(value: str | None) -> str | None:
    """Número de serie anunciado por el router (UPnP), descartando valores de relleno («0000», «N/A»…)."""
    if not value:
        return None
    v = re.sub(r"[^0-9A-Za-z._:/ -]", "", value).strip()[:64]   # nada de HTML ni caracteres raros
    if v.lower() in _PLACEHOLDER_SERIALS or len(set(v)) <= 1 or not re.search(r"[0-9A-Za-z]", v):
        return None
    return v


def parse_title(page: str) -> str | None:
    m = re.search(r"<title[^>]*>(.*?)</title>", page, re.S | re.I)
    if not m:
        return None
    title = re.sub(r"\s+", " ", html.unescape(m.group(1))).strip()
    return title or None


def _panel(gateway: str, timeout: float = 3) -> tuple[str | None, str | None]:
    for scheme in ("http", "https"):
        try:
            import ssl

            ctx = ssl._create_unverified_context()  # los routers usan certificados propios
            req = urllib.request.Request(f"{scheme}://{gateway}/", headers={"User-Agent": "WifiQuien"})
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                body = resp.read(65536).decode("utf-8", errors="replace")
                return parse_title(body), resp.headers.get("Server")
        except Exception:  # noqa: BLE001
            continue
    return None, None


def gather(gateway: str | None, local_ip: str | None = None) -> RouterInfo:
    info = RouterInfo()
    try:
        location = upnp.discover_igd(local_ip, timeout=2.0)
        if location:
            info = parse_description(upnp._fetch(location))
    except Exception:  # noqa: BLE001
        pass
    if gateway:
        info.panel_title, info.server_header = _panel(gateway)
    return info


def advice(info: RouterInfo) -> str:
    name = info.summary
    if not name:
        return ("Tu router no dice qué modelo es (tiene UPnP desactivado y su página no lo indica). "
                "Mira la pegatina de debajo del router: ahí vienen el modelo y la versión.")
    return (f"Tu router se identifica como «{name}». Busca en la web del fabricante "
            f"«{name} firmware» y comprueba que tienes la última versión. Si el modelo lleva años "
            "sin actualizaciones, pide a tu operadora uno nuevo: los routers sin parches son la puerta "
            "de entrada más habitual de los ataques a redes de casa.")
