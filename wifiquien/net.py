"""Detecta la red local a la que está conectado el equipo.

WifiQuién solo escanea esa red: nunca acepta rangos de IP ajenos.
"""

from __future__ import annotations

import ipaddress
import json
import re
import socket
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

# Más de 1024 direcciones es una red de empresa: limitamos el barrido a la /24 del equipo.
MIN_PREFIX = 22

IS_WINDOWS = sys.platform.startswith("win")
IS_MAC = sys.platform == "darwin"    # soporte experimental: sin probar en un Mac real
NO_WINDOW = 0x08000000 if IS_WINDOWS else 0  # CREATE_NO_WINDOW: sin consolas que parpadeen


@dataclass
class LocalNetwork:
    ip: str
    network: ipaddress.IPv4Network
    mac: str | None = None
    interface: str | None = None
    own_addresses: dict[str, str | None] = field(default_factory=dict)

    def hosts(self) -> list[str]:
        return [str(h) for h in self.network.hosts()]


def run(cmd: list[str], timeout: float = 10) -> str:
    """Ejecuta un comando del sistema y devuelve su salida como texto."""
    try:
        out = subprocess.run(
            cmd,
            capture_output=True,
            timeout=timeout,
            creationflags=NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    raw = out.stdout or b""
    for enc in ("utf-8", "cp850", "cp1252", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", errors="replace")


def primary_ip() -> str | None:
    """IP de la interfaz que sale a Internet (la que tiene la puerta de enlace).

    No envía ningún paquete: conectar un socket UDP solo elige la ruta.
    """
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))  # TEST-NET-1, nunca se usa de verdad
        ip = s.getsockname()[0]
    except OSError:
        return None
    finally:
        s.close()
    if ip.startswith(("127.", "0.")):
        return None
    return ip


def normalize_mac(mac: str | None) -> str | None:
    if not mac:
        return None
    hexdigits = re.sub(r"[^0-9a-fA-F]", "", mac)
    if len(hexdigits) != 12:
        return None
    return ":".join(hexdigits[i : i + 2] for i in range(0, 12, 2)).upper()


@dataclass
class Interface:
    ip: str
    prefix: int
    mac: str | None
    name: str | None


def _windows_interfaces() -> list[Interface]:
    script = (
        "$m = @{}; Get-NetAdapter -ErrorAction SilentlyContinue | ForEach-Object { $m[[int]$_.ifIndex] = $_.MacAddress };"
        "@(Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue | ForEach-Object {"
        "[pscustomobject]@{ip=$_.IPAddress; prefix=$_.PrefixLength; mac=$m[[int]$_.InterfaceIndex]; name=$_.InterfaceAlias} })"
        " | ConvertTo-Json -Compress"
    )
    out = run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], timeout=20)
    try:
        data = json.loads(out.strip() or "[]")
    except json.JSONDecodeError:
        return []
    if isinstance(data, dict):
        data = [data]
    return [Interface(d["ip"], int(d["prefix"]), normalize_mac(d.get("mac")), d.get("name"))
            for d in data if d.get("ip")]


def _linux_interfaces() -> list[Interface]:
    result = []
    for line in run(["ip", "-o", "-f", "inet", "addr", "show"]).splitlines():
        m = re.search(r"^\d+:\s+(\S+)\s+inet\s+([\d.]+)/(\d+)", line)
        if not m:
            continue
        iface = m.group(1)
        mac = None
        try:
            mac = normalize_mac(Path(f"/sys/class/net/{iface}/address").read_text().strip())
        except OSError:
            pass
        result.append(Interface(m.group(2), int(m.group(3)), mac, iface))
    return result


def parse_ifconfig(text: str) -> list[Interface]:
    """`ifconfig` de macOS/BSD: bloques por interfaz con «ether» e «inet … netmask 0xffffff00»."""
    result = []
    name = mac = None
    for line in text.splitlines():
        m = re.match(r"^(\S+?):\s+flags=", line)
        if m:
            name, mac = m.group(1), None
            continue
        m = re.search(r"\bether\s+([0-9a-fA-F:]{11,17})", line)
        if m:
            mac = normalize_mac(":".join(p.zfill(2) for p in m.group(1).split(":")))
            continue
        m = re.search(r"\binet\s+([\d.]+)\s+netmask\s+(0x[0-9a-fA-F]+|[\d.]+)", line)
        if m and name:
            mask = m.group(2)
            bits = bin(int(mask, 16)).count("1") if mask.startswith("0x") else \
                ipaddress.IPv4Network(f"0.0.0.0/{mask}").prefixlen
            result.append(Interface(m.group(1), bits, mac, name))
    return result


def _mac_interfaces() -> list[Interface]:
    return parse_ifconfig(run(["ifconfig"]))


def interfaces() -> list[Interface]:
    if IS_WINDOWS:
        return _windows_interfaces()
    return _mac_interfaces() if IS_MAC else _linux_interfaces()


def detect() -> LocalNetwork:
    """Devuelve la red local conectada o lanza RuntimeError si no hay ninguna."""
    ip = primary_ip()
    if not ip:
        raise RuntimeError("No estás conectado a ninguna red. Conéctate a tu wifi y vuelve a intentarlo.")

    all_ifaces = interfaces()
    main = next((i for i in all_ifaces if i.ip == ip), None)
    prefix = main.prefix if main else 24
    if prefix < MIN_PREFIX or prefix > 30:
        prefix = 24
    network = ipaddress.IPv4Network(f"{ip}/{prefix}", strict=False)
    # Otras IPs de este mismo equipo en la misma red (p. ej. wifi + cable a la vez)
    own = {i.ip: i.mac for i in all_ifaces
           if i.ip != ip and ipaddress.IPv4Address(i.ip) in network}
    return LocalNetwork(ip=ip, network=network, mac=main.mac if main else None,
                        interface=main.name if main else None, own_addresses=own)
