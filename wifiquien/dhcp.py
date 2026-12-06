"""¿Hay más de un servidor DHCP en tu red?

En una casa normal solo el router reparte direcciones IP. Si aparecen DOS servidores
DHCP, puede ser un repetidor o un segundo router mal configurado (lo más habitual) o
alguien intentando desviar tu tráfico (un «DHCP pirata»).

Cómo se comprueba: se envía UNA petición DHCPDISCOVER (la misma pregunta que hace
cualquier móvil al conectarse: «¿alguien me da una IP?») y se escuchan las ofertas
durante unos segundos. No se acepta ninguna oferta, así que no cambia tu IP ni la de nadie.
"""

from __future__ import annotations

import os
import socket
import struct
import time
from dataclasses import dataclass, field

MAGIC_COOKIE = b"\x63\x82\x53\x63"


@dataclass
class Offer:
    server: str              # IP del servidor DHCP (opción 54 o remitente)
    offered_ip: str | None   # IP que nos ofrece
    router: str | None = None
    dns: list[str] = field(default_factory=list)


def _mac_bytes(mac: str) -> bytes:
    clean = mac.replace(":", "").replace("-", "")
    return bytes.fromhex(clean) if len(clean) == 12 else os.urandom(6)


def build_discover(mac: str, xid: int) -> bytes:
    chaddr = _mac_bytes(mac) + b"\x00" * 10
    header = struct.pack(
        "!BBBBIHH4s4s4s4s16s64s128s",
        1, 1, 6, 0,          # op=petición, ethernet, longitud MAC, saltos
        xid, 0, 0x8000,      # identificador, segundos, flag broadcast (respuesta por difusión)
        b"\0" * 4, b"\0" * 4, b"\0" * 4, b"\0" * 4,
        chaddr, b"\0" * 64, b"\0" * 128,
    )
    options = (MAGIC_COOKIE
               + bytes([53, 1, 1])             # tipo de mensaje: DISCOVER
               + bytes([55, 3, 1, 3, 6])       # pedimos máscara, router y DNS
               + bytes([255]))
    return header + options


def _ip(b: bytes) -> str:
    return socket.inet_ntoa(b)


def parse_offer(packet: bytes, xid: int, sender: str | None = None) -> Offer | None:
    """Lee una respuesta DHCP. Devuelve la oferta si es para nuestra petición."""
    if len(packet) < 240 or packet[0] != 2:
        return None
    if struct.unpack("!I", packet[4:8])[0] != xid or packet[236:240] != MAGIC_COOKIE:
        return None
    yiaddr = _ip(packet[16:20])
    msg_type = server = router = None
    dns: list[str] = []
    i = 240
    while i < len(packet):
        code = packet[i]
        if code == 255:
            break
        if code == 0:
            i += 1
            continue
        if i + 1 >= len(packet):
            break
        length = packet[i + 1]
        data = packet[i + 2:i + 2 + length]
        if code == 53 and data:
            msg_type = data[0]
        elif code == 54 and len(data) == 4:
            server = _ip(data)
        elif code == 3 and len(data) >= 4:
            router = _ip(data[:4])
        elif code == 6:
            dns = [_ip(data[j:j + 4]) for j in range(0, len(data) - 3, 4)]
        i += 2 + length
    if msg_type != 2:  # 2 = OFFER
        return None
    return Offer(server=server or sender or "?", offered_ip=yiaddr if yiaddr != "0.0.0.0" else None,
                 router=router, dns=dns)


def discover(local_ip: str, mac: str | None, wait: float = 4.0) -> list[Offer]:
    """Envía un DHCPDISCOVER y devuelve una oferta por cada servidor que conteste.

    Lanza RuntimeError si el sistema no deja usar el puerto 68.
    """
    xid = int.from_bytes(os.urandom(4), "big")
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        try:
            # En Windows solo llegan las ofertas si se escucha en la IP de la interfaz
            try:
                sock.bind((local_ip, 68))
            except OSError:
                sock.bind(("0.0.0.0", 68))
        except OSError as exc:
            raise RuntimeError(
                "No se puede escuchar el puerto 68 (lo está usando el sistema). En Linux hace falta "
                f"ejecutarlo con permisos de administrador. Detalle: {exc}") from exc
        sock.settimeout(0.5)
        packet = build_discover(mac or "", xid)
        sock.sendto(packet, ("255.255.255.255", 67))
        offers: dict[str, Offer] = {}
        end = time.monotonic() + wait
        while time.monotonic() < end:
            try:
                data, addr = sock.recvfrom(4096)
            except (socket.timeout, OSError):
                continue
            offer = parse_offer(data, xid, addr[0])
            if offer and offer.server not in offers:
                offers[offer.server] = offer
        return list(offers.values())
    finally:
        sock.close()


def verdict(offers: list[Offer], gateway: str | None) -> tuple[str, str]:
    """(nivel, texto) en lenguaje claro. Nivel: ok, ojo, riesgo o manual."""
    if not offers:
        return ("manual", "Ningún servidor DHCP ha contestado en unos segundos. Es normal en algunas "
                          "redes (o si el router solo responde a aparatos ya conocidos). No es una mala señal.")
    if len(offers) == 1:
        o = offers[0]
        if gateway and o.server != gateway and o.router != gateway:
            return ("ojo", f"Solo hay un servidor DHCP ({o.server}), pero no es tu router ({gateway}). "
                           "Puede ser normal si usas una red de empresa o un sistema mesh; si no, revísalo.")
        return ("ok", f"Solo hay un servidor DHCP en tu red ({o.server}). Es lo normal.")
    servers = ", ".join(o.server for o in offers)
    return ("riesgo", f"Hay {len(offers)} servidores DHCP repartiendo IPs: {servers}. Lo más habitual es "
                      "un repetidor o un segundo router con el DHCP activado (desactívalo en ese aparato). "
                      "Si no tienes ninguno, alguien podría estar intentando desviar tu tráfico: "
                      "cambia la contraseña del wifi.")
