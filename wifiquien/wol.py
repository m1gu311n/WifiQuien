"""Wake-on-LAN: encender un ordenador de tu red a distancia.

Envía un "paquete mágico" a la MAC del equipo. Para que funcione, ese equipo debe tener
activado Wake-on-LAN en la BIOS y en la tarjeta de red, y estar conectado por cable
(por wifi casi nunca funciona).
"""

from __future__ import annotations

import socket


def build_magic_packet(mac: str) -> bytes:
    """6 bytes 0xFF seguidos de la MAC repetida 16 veces."""
    clean = mac.replace(":", "").replace("-", "").replace(".", "")
    if len(clean) != 12:
        raise ValueError("La MAC no es válida.")
    data = bytes.fromhex(clean)
    return b"\xff" * 6 + data * 16


def wake(mac: str, broadcast: str = "255.255.255.255", port: int = 9) -> None:
    """Manda el paquete mágico por difusión a la red local."""
    packet = build_magic_packet(mac)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        # Se manda a varios puertos habituales para que funcione con más equipos
        for p in {port, 7, 9}:
            sock.sendto(packet, (broadcast, p))
    finally:
        sock.close()
