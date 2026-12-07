"""Modo privacidad para informes: oculta MAC, nombres y la red wifi antes de compartir un informe.

Los informes se pueden entregar a un profesor, a un técnico o a la operadora. Con este modo, cada
aparato pasa a llamarse por su tipo y un número («Móvil 2») y de la MAC solo queda la parte del
fabricante (los 3 primeros bytes), que no identifica al aparato concreto.
"""

from __future__ import annotations

import dataclasses

from wifiquien.classify import label


def mask_mac(mac: str | None) -> str | None:
    if not mac:
        return mac
    parts = mac.replace("-", ":").split(":")
    if len(parts) != 6:
        return "xx:xx:xx:xx:xx:xx"
    return ":".join(parts[:3] + ["xx", "xx", "xx"])


def anonymize_devices(devices) -> list:
    """Copias de los aparatos sin nombre, sin MAC completa, sin notas ni dueño."""
    counts: dict[str, int] = {}
    out = []
    for d in devices:
        if d.is_self:
            alias = "Este equipo"
        elif d.is_gateway:
            alias = "Router"
        else:
            kind = label(d.device_type)
            counts[kind] = counts.get(kind, 0) + 1
            alias = f"{kind} {counts[kind]}"
        changes = {"alias": alias, "hostname": None, "mac": mask_mac(d.mac)}
        for attr in ("notes", "owner", "room"):
            if hasattr(d, attr):
                changes[attr] = None
        if hasattr(d, "tags"):
            changes["tags"] = []
        out.append(dataclasses.replace(d, **changes))
    return out


def anonymize_wifi(wifi):
    if wifi is None or not getattr(wifi, "connected", False):
        return wifi
    return dataclasses.replace(wifi, ssid="(oculta)", bssid=None, neighbors=list(wifi.neighbors))
