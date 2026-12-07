"""Ayuda para reservar IP en el router (DHCP estático).

Reservar la IP de un aparato hace que siempre reciba la misma: útil para impresoras, cámaras, NAS,
consolas con puertos abiertos o cualquier cosa que configures por IP. WifiQuién no entra en el router:
prepara la lista y explica dónde se hace.
"""

from __future__ import annotations

from dataclasses import dataclass

# tipos para los que tiene sentido reservar IP
SUGGESTED_TYPES = {"impresora", "camara", "nas", "consola", "servidor", "domotica", "tv", "altavoz"}


@dataclass
class Reservation:
    name: str
    mac: str
    ip: str
    reason: str
    warning: str = ""


def suggest(devices) -> list[Reservation]:
    out = []
    for d in devices:
        if d.is_gateway or not d.mac or not d.ip:
            continue
        reason = ""
        if getattr(d, "critical", False):
            reason = "Marcado como imprescindible"
        elif d.device_type in SUGGESTED_TYPES:
            reason = "Se suele configurar por IP"
        elif d.open_ports:
            reason = "Tiene servicios abiertos en la red"
        if not reason:
            continue
        warning = ("Usa MAC privada: si la cambia, la reserva deja de servir. Desactiva la «dirección privada» "
                   "para esta red en el aparato." if d.private_mac else "")
        out.append(Reservation(d.display_name, d.mac, d.ip, reason, warning))
    out.sort(key=lambda r: [int(p) if p.isdigit() else 0 for p in r.ip.split(".")])
    return out


def as_text(items: list[Reservation]) -> str:
    lines = ["Nombre\tMAC\tIP"]
    lines += [f"{r.name}\t{r.mac}\t{r.ip}" for r in items]
    return "\n".join(lines)


def steps(panel_url: str | None, brand: str = "") -> list[str]:
    where = {
        "ZTE": "En ZTE suele estar en «Red local» → «LAN» → «DHCP» → «Asignación de IP estática» / «DHCP Binding».",
        "TP-Link": "En TP-Link: «Avanzado» → «Red» → «Servidor DHCP» → «Reserva de direcciones».",
        "ASUS": "En ASUS: «LAN» → «Servidor DHCP» → «Asignación manual».",
        "Huawei": "En Huawei: «Más funciones» → «Ajustes de red» → «LAN» → «Asignación de IP estática».",
    }.get(brand, "Busca «DHCP», «Reserva de direcciones», «IP estática» o «DHCP Binding».")
    return [
        f"Abre el panel del router: {panel_url or 'la IP de tu router'} y entra como administrador.",
        where,
        "Añade cada aparato con su MAC y la IP que quieres (puedes usar la que tiene ahora).",
        "Guarda. El aparato recibirá esa IP la próxima vez que se conecte (o reinícialo).",
        "No pongas dos aparatos con la misma IP: provocarías un conflicto.",
    ]
