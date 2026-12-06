"""IPv6 en tu red: ¿la tienes? ¿qué aparatos la usan?

IPv6 es la versión nueva de las direcciones IP (más largas, como 2001:db8::1). Muchas
casas ya la tienen sin saberlo. Aquí se lee la tabla de vecinos IPv6 del sistema (el
equivalente a la tabla ARP) para asociar direcciones IPv6 a cada aparato por su MAC.
"""

from __future__ import annotations

import ipaddress
import re
import socket
import sys
from dataclasses import dataclass, field

from wifiquien.net import normalize_mac, run

IS_WINDOWS = sys.platform.startswith("win")

_WIN_LINE = re.compile(r"^\s*([0-9a-fA-F:]+(?:%\d+)?)\s+((?:[0-9a-fA-F]{2}-){5}[0-9a-fA-F]{2})\s+(\S+)")
_LINUX_LINE = re.compile(r"^([0-9a-fA-F:]+)\s+dev\s+\S+\s+lladdr\s+((?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2})")


@dataclass
class Ipv6Info:
    has_global: bool = False                 # este equipo tiene una IPv6 pública
    own: list[str] = field(default_factory=list)
    neighbors: dict[str, list[str]] = field(default_factory=dict)   # MAC -> IPv6s


def _usable(addr: str, mac: str | None) -> bool:
    try:
        ip = ipaddress.IPv6Address(addr.split("%")[0])
    except ValueError:
        return False
    if ip.is_multicast or ip.is_unspecified or ip.is_loopback:
        return False
    if not mac or mac in ("00:00:00:00:00:00", "FF:FF:FF:FF:FF:FF") or mac.startswith("33:33"):
        return False
    return True


def parse_neighbors(text: str) -> dict[str, list[str]]:
    """Lee `netsh interface ipv6 show neighbors` (Windows) o `ip -6 neigh` (Linux)."""
    out: dict[str, list[str]] = {}
    for line in text.splitlines():
        m = _WIN_LINE.match(line) or _LINUX_LINE.match(line.strip())
        if not m:
            continue
        addr, mac = m.group(1).split("%")[0], normalize_mac(m.group(2))
        if m.re is _WIN_LINE and m.group(3).lower() in ("unreachable", "inaccesible", "inalcanzable"):
            continue
        if _usable(addr, mac):
            out.setdefault(mac, [])
            if addr not in out[mac]:
                out[mac].append(addr)
    for mac in out:
        # primero las globales, luego las de enlace local (fe80)
        out[mac].sort(key=lambda a: a.lower().startswith("fe80"))
    return out


def own_addresses() -> list[str]:
    try:
        infos = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET6)
    except OSError:
        return []
    return sorted({i[4][0].split("%")[0] for i in infos})


def is_global(addr: str) -> bool:
    try:
        return ipaddress.IPv6Address(addr.split("%")[0]).is_global
    except ValueError:
        return False


def _wake_neighbors() -> None:
    """Un ping a «todos los aparatos» (ff02::1) rellena la tabla de vecinos. Inofensivo."""
    try:
        infos = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET6)
    except OSError:
        return
    scopes = {i[4][3] for i in infos if i[4][0].lower().startswith("fe80") and i[4][3]}
    for scope in list(scopes)[:3]:
        if IS_WINDOWS:
            run(["ping", "-n", "2", "-w", "500", f"ff02::1%{scope}"], timeout=5)
        else:
            run(["ping", "-6", "-c", "2", "-W", "1", f"ff02::1%{scope}"], timeout=5)


def gather(wake: bool = True) -> Ipv6Info:
    if wake:
        _wake_neighbors()
    text = run(["netsh", "interface", "ipv6", "show", "neighbors"]) if IS_WINDOWS else run(["ip", "-6", "neigh"])
    own = own_addresses()
    return Ipv6Info(has_global=any(is_global(a) for a in own), own=own, neighbors=parse_neighbors(text))
