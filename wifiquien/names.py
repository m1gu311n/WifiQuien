"""Nombres de los dispositivos por mDNS y NetBIOS.

- mDNS (puerto 5353): móviles, Mac, Chromecast, impresoras y muchos aparatos de domótica.
- NetBIOS (puerto 137): ordenadores con Windows y NAS con Samba.

Se envía una pregunta UDP pequeña a cada IP y se recogen las respuestas en un solo socket.
No hace falta ser administrador.
"""

from __future__ import annotations

import random
import socket
import struct
import time
from typing import Iterable


# --- DNS / mDNS -----------------------------------------------------------------

def _encode_name(name: str) -> bytes:
    out = b""
    for label in name.rstrip(".").split("."):
        raw = label.encode("utf-8")
        out += bytes([len(raw)]) + raw
    return out + b"\x00"


def _read_name(data: bytes, offset: int, depth: int = 0) -> tuple[str, int]:
    """Lee un nombre DNS (con compresión). Devuelve (nombre, offset tras el nombre)."""
    labels: list[str] = []
    end = None
    while True:
        if offset >= len(data) or depth > 20:
            raise ValueError("nombre DNS mal formado")
        length = data[offset]
        if length == 0:
            offset += 1
            break
        if length & 0xC0 == 0xC0:
            pointer = struct.unpack_from("!H", data, offset)[0] & 0x3FFF
            if end is None:
                end = offset + 2
            offset = pointer
            depth += 1
            continue
        offset += 1
        labels.append(data[offset : offset + length].decode("utf-8", errors="replace"))
        offset += length
    return ".".join(labels), (end if end is not None else offset)


def build_ptr_query(ip: str, txid: int) -> bytes:
    reverse = ".".join(reversed(ip.split("."))) + ".in-addr.arpa"
    header = struct.pack("!HHHHHH", txid, 0, 1, 0, 0, 0)
    return header + _encode_name(reverse) + struct.pack("!HH", 12, 1)  # PTR, IN


def parse_ptr_response(data: bytes) -> str | None:
    if len(data) < 12:
        return None
    _, flags, qd, an, _, _ = struct.unpack_from("!HHHHHH", data, 0)
    if not flags & 0x8000 or an == 0:
        return None
    offset = 12
    for _ in range(qd):
        _, offset = _read_name(data, offset)
        offset += 4
    for _ in range(an):
        _, offset = _read_name(data, offset)
        rtype, _, _, rdlen = struct.unpack_from("!HHIH", data, offset)
        offset += 10
        if rtype == 12:
            name, _ = _read_name(data, offset)
            return clean_name(name)
        offset += rdlen
    return None


def clean_name(name: str) -> str | None:
    name = name.strip().rstrip(".")
    for suffix in (".local", ".lan", ".home", ".localdomain"):
        if name.lower().endswith(suffix):
            name = name[: -len(suffix)]
    return name or None


# --- NetBIOS --------------------------------------------------------------------

_NB_WILDCARD = b"\x20" + b"CK" + b"A" * 30 + b"\x00"  # nombre "*" codificado


def build_nbstat_query(txid: int) -> bytes:
    header = struct.pack("!HHHHHH", txid, 0, 1, 0, 0, 0)
    return header + _NB_WILDCARD + struct.pack("!HH", 0x21, 1)  # NBSTAT, IN


def parse_nbstat_response(data: bytes) -> str | None:
    """Devuelve el nombre del equipo (sufijo 0x00, no de grupo) de una respuesta NBSTAT."""
    try:
        offset = 12
        _, offset = _skip_nb_name(data, offset)
        rtype, _, _, _ = struct.unpack_from("!HHIH", data, offset)
        if rtype != 0x21:
            return None
        offset += 10
        count = data[offset]
        offset += 1
        for i in range(count):
            entry = data[offset + i * 18 : offset + (i + 1) * 18]
            if len(entry) < 18:
                break
            name = entry[:15].decode("ascii", errors="replace").strip()
            suffix = entry[15]
            flags = struct.unpack("!H", entry[16:18])[0]
            if suffix == 0x00 and not flags & 0x8000 and name:
                return name
    except (struct.error, IndexError):
        return None
    return None


def _skip_nb_name(data: bytes, offset: int) -> tuple[None, int]:
    if data[offset] & 0xC0 == 0xC0:
        return None, offset + 2
    while data[offset] != 0:
        offset += data[offset] + 1
    return None, offset + 1


# --- Consulta en bloque ------------------------------------------------------------

MDNS_GROUP = "224.0.0.251"


def _query_all(ips: list[str], port: int, build, parse, timeout: float,
               multicast_from: str | None = None) -> dict[str, str]:
    results: dict[str, str] = {}
    if not ips:
        return results
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    sock.settimeout(0.2)
    try:
        sock.bind((multicast_from or "", 0))
        if multicast_from:
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 255)
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(multicast_from))
        base = random.randint(0, 0xFFFF)
        for n, ip in enumerate(ips):
            try:
                packet = build(ip, (base + n) & 0xFFFF)
                sock.sendto(packet, (ip, port))
                if multicast_from:
                    # Misma pregunta al grupo mDNS pidiendo respuesta unicast (bit QU):
                    # muchos Android solo contestan así.
                    mc = bytearray(packet)
                    mc[0:2] = b"\x00\x00"
                    mc[-2:] = struct.pack("!H", 0x8001)
                    sock.sendto(bytes(mc), (MDNS_GROUP, port))
            except OSError:
                continue
        deadline = time.monotonic() + timeout
        wanted = set(ips)
        while time.monotonic() < deadline and len(results) < len(wanted):
            try:
                data, (src, _) = sock.recvfrom(4096)
            except socket.timeout:
                continue
            except OSError:
                continue  # Windows: ICMP "puerto inaccesible" llega como error
            if src in wanted and src not in results:
                try:
                    name = parse(data)
                except (ValueError, struct.error, IndexError):
                    name = None
                if name:
                    results[src] = name
    finally:
        sock.close()
    return results


def mdns_names(ips: Iterable[str], timeout: float = 1.5, local_ip: str | None = None) -> dict[str, str]:
    return _query_all(list(ips), 5353, build_ptr_query, parse_ptr_response, timeout,
                      multicast_from=local_ip)


def netbios_names(ips: Iterable[str], timeout: float = 1.5) -> dict[str, str]:
    return _query_all(list(ips), 137, lambda ip, t: build_nbstat_query(t), parse_nbstat_response, timeout)
