"""Motor de escaneo: barrido de ping, tabla ARP, nombres y puertos.

Todo funciona sin permisos de administrador ni drivers de captura.
"""

from __future__ import annotations

import ipaddress
import re
import socket
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable

from wifiquien import names as names_mod
from wifiquien import oui
from wifiquien.classify import classify
from wifiquien.net import IS_MAC, IS_WINDOWS, LocalNetwork, normalize_mac, run
from wifiquien.ports import COMMON_PORTS

ProgressFn = Callable[[int, int], None]

_ARP_LINE = re.compile(
    r"(\d{1,3}(?:\.\d{1,3}){3})\s.*?\b((?:[0-9a-fA-F]{2}[:-]){5}[0-9a-fA-F]{2})\b"
)


@dataclass
class Device:
    ip: str
    mac: str | None = None
    hostname: str | None = None
    vendor: str = oui.UNKNOWN_LABEL
    is_self: bool = False
    is_gateway: bool = False
    open_ports: list[int] = field(default_factory=list)

    @property
    def auto_type(self) -> str:
        return classify(self.vendor, self.hostname, self.mac, self.open_ports,
                        self.is_gateway, self.is_self)

    @property
    def key(self) -> str:
        return self.mac or f"ip:{self.ip}"

    @property
    def private_mac(self) -> bool:
        return oui.is_private_mac(self.mac)


def _is_unicast(mac: str) -> bool:
    first = int(mac.split(":")[0], 16)
    return not (first & 1) and mac != "FF:FF:FF:FF:FF:FF"


def ping(ip: str, timeout_ms: int = 600) -> bool:
    if IS_WINDOWS:
        out = run(["ping", "-n", "1", "-w", str(timeout_ms), ip], timeout=timeout_ms / 1000 + 3)
        # En Windows "Host de destino inaccesible" también devuelve 0: buscamos el TTL.
        return "TTL=" in out.upper()
    secs = max(1, round(timeout_ms / 1000))
    wait = str(timeout_ms) if IS_MAC else str(secs)      # en macOS -W va en milisegundos
    out = run(["ping", "-c", "1", "-W", wait, ip], timeout=secs + 3)
    return "ttl=" in out.lower()


_PING_TIME = re.compile(r"(?:time|tiempo)\s*([=<])\s*(\d+(?:[.,]\d+)?)\s*ms?\b", re.I)


def parse_ping_ms(output: str) -> float | None:
    """Saca el tiempo de respuesta en milisegundos de la salida de ping (español o inglés)."""
    if "ttl=" not in output.lower():
        return None
    m = _PING_TIME.search(output)
    if not m:
        return None
    value = float(m.group(2).replace(",", "."))
    return value / 2 if m.group(1) == "<" else value


def ping_ms(ip: str, timeout_ms: int = 1000) -> float | None:
    """Como ping(), pero devuelve la latencia en ms (o None si no responde)."""
    if IS_WINDOWS:
        out = run(["ping", "-n", "1", "-w", str(timeout_ms), ip], timeout=timeout_ms / 1000 + 3)
    else:
        secs = max(1, round(timeout_ms / 1000))
        wait = str(timeout_ms) if IS_MAC else str(secs)
        out = run(["ping", "-c", "1", "-W", wait, ip], timeout=secs + 3)
    return parse_ping_ms(out)


def ping_sweep(hosts: list[str], progress: ProgressFn | None = None, workers: int = 96) -> set[str]:
    alive: set[str] = set()
    done = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(ping, h): h for h in hosts}
        for fut in as_completed(futures):
            done += 1
            if fut.result():
                alive.add(futures[fut])
            if progress:
                progress(done, len(hosts))
    return alive


def parse_arp_output(text: str) -> dict[str, str]:
    """Saca pares IP → MAC de la salida de `arp -a` (Windows) o de /proc/net/arp (Linux)."""
    table: dict[str, str] = {}
    for line in text.splitlines():
        m = _ARP_LINE.search(line)
        if not m:
            continue
        mac = normalize_mac(m.group(2))
        if mac and mac != "00:00:00:00:00:00" and _is_unicast(mac):
            table[m.group(1)] = mac
    return table


def parse_arp_bsd(text: str) -> dict[str, str]:
    """`arp -an` de macOS: «? (192.168.1.1) at a4:2b:b0:1:2:3 on en0» (quita los ceros a la izquierda)."""
    table: dict[str, str] = {}
    for m in re.finditer(r"\((\d{1,3}(?:\.\d{1,3}){3})\)\s+at\s+([0-9a-fA-F:]{11,17})", text):
        mac = normalize_mac(":".join(p.zfill(2) for p in m.group(2).split(":")))
        if mac and mac != "00:00:00:00:00:00" and _is_unicast(mac):
            table[m.group(1)] = mac
    return table


def arp_table(local_ip: str) -> dict[str, str]:
    if IS_WINDOWS:
        return parse_arp_output(run(["arp", "-a", "-N", local_ip]))
    if IS_MAC:
        return parse_arp_bsd(run(["arp", "-an"]))
    try:
        return parse_arp_output(Path("/proc/net/arp").read_text())
    except OSError:
        return parse_arp_output(run(["ip", "neigh"]))


def default_gateway() -> str | None:
    if IS_WINDOWS:
        out = run(["route", "print", "-4", "0.0.0.0"])
        m = re.search(r"^\s*0\.0\.0\.0\s+0\.0\.0\.0\s+(\d{1,3}(?:\.\d{1,3}){3})", out, re.M)
    else:
        if IS_MAC:
            out = run(["route", "-n", "get", "default"])
            m = re.search(r"gateway:\s*(\d{1,3}(?:\.\d{1,3}){3})", out)
            return m.group(1) if m else None
        out = run(["ip", "route", "show", "default"])
        m = re.search(r"default via (\d{1,3}(?:\.\d{1,3}){3})", out)
    return m.group(1) if m else None


def _reverse_dns(ip: str) -> str | None:
    try:
        name = socket.gethostbyaddr(ip)[0]
    except (OSError, UnicodeError):
        return None
    if not name or name == ip:
        return None
    return name


def resolve_names(ips: Iterable[str], timeout: float = 3.0) -> dict[str, str]:
    ips = list(ips)
    names: dict[str, str] = {}
    if not ips:
        return names
    pool = ThreadPoolExecutor(max_workers=min(32, len(ips)))
    futures = {pool.submit(_reverse_dns, ip): ip for ip in ips}
    try:
        for fut in as_completed(futures, timeout=timeout):
            name = fut.result()
            if name:
                names[futures[fut]] = name
    except TimeoutError:
        pass  # los que no respondan a tiempo se quedan sin nombre
    pool.shutdown(wait=False, cancel_futures=True)
    return names


def lookup_names(ips: Iterable[str], local_ip: str | None = None) -> dict[str, str]:
    """Junta los nombres de mDNS, NetBIOS y DNS inverso (en ese orden de preferencia)."""
    ips = list(ips)
    with ThreadPoolExecutor(max_workers=3) as pool:
        f_mdns = pool.submit(names_mod.mdns_names, ips, 1.5, local_ip)
        f_nb = pool.submit(names_mod.netbios_names, ips)
        f_dns = pool.submit(resolve_names, ips)
        rdns = {ip: n for ip, n in f_dns.result().items() if names_mod.clean_name(n)}
        rdns = {ip: names_mod.clean_name(n) for ip, n in rdns.items()}
        return {**rdns, **f_nb.result(), **f_mdns.result()}


def scan_ports(ip: str, ports: Iterable[int] | None = None, timeout: float = 0.5) -> list[int]:
    """Conexión TCP a los puertos más comunes de un solo equipo. Solo bajo demanda."""
    ports = sorted(ports or COMMON_PORTS)

    def check(port: int) -> int | None:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            return port if s.connect_ex((ip, port)) == 0 else None

    with ThreadPoolExecutor(max_workers=len(ports)) as pool:
        return sorted(p for p in pool.map(check, ports) if p is not None)


def scan(local: LocalNetwork, progress: ProgressFn | None = None) -> list[Device]:
    """Escanea la red local y devuelve los dispositivos encontrados."""
    alive = ping_sweep(local.hosts(), progress)
    own = {local.ip: local.mac, **local.own_addresses}

    def read_arp() -> dict[str, str]:
        return {ip: mac for ip, mac in arp_table(local.ip).items()
                if ipaddress.IPv4Address(ip) in local.network}

    arp = read_arp()
    # Si alguno respondió al ping pero aún no está en la tabla ARP, un segundo intento suele bastar.
    missing = [ip for ip in alive if ip not in arp and ip not in own]
    if missing:
        ping_sweep(missing)
        arp = read_arp()
    gateway = default_gateway()

    ips = (alive | set(arp)) - {str(local.network.network_address), str(local.network.broadcast_address)}
    ips |= set(own)
    names = lookup_names(ips, local.ip)

    devices = []
    for ip in ips:
        mac = own[ip] if ip in own else arp.get(ip)
        devices.append(
            Device(
                ip=ip,
                mac=mac,
                hostname=names.get(ip) or (socket.gethostname() if ip in own else None),
                vendor=oui.vendor(mac),
                is_self=ip in own,
                is_gateway=ip == gateway,
            )
        )
    devices.sort(key=lambda d: ipaddress.IPv4Address(d.ip))
    return devices
