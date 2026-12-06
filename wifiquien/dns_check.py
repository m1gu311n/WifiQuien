"""Comprobación del DNS: ¿a quién pregunta tu equipo y responde con honradez?

El DNS traduce nombres (wikipedia.org) a direcciones IP. Si alguien controla tu DNS,
puede mandarte a una web falsa aunque escribas bien la dirección.

Qué se mira (solo con las consultas DNS normales que tu equipo ya hace al navegar):
1. Qué servidores DNS usa tu equipo.
2. Si webs conocidas se resuelven a una IP privada o reservada (señal de secuestro).
3. Si un nombre que NO existe recibe una IP (tu operadora o router redirige los errores,
   normalmente para enseñar publicidad).
"""

from __future__ import annotations

import ipaddress
import os
import re
import socket
import sys
from dataclasses import dataclass, field
from pathlib import Path

from wifiquien.net import run

IS_WINDOWS = sys.platform.startswith("win")

KNOWN_DOMAINS = ["www.wikipedia.org", "www.google.com", "www.microsoft.com"]

PUBLIC_RESOLVERS = {
    "1.1.1.1": "Cloudflare", "1.0.0.1": "Cloudflare",
    "8.8.8.8": "Google", "8.8.4.4": "Google",
    "9.9.9.9": "Quad9", "149.112.112.112": "Quad9",
    "208.67.222.222": "OpenDNS", "208.67.220.220": "OpenDNS",
}


@dataclass
class DnsReport:
    servers: list[str] = field(default_factory=list)
    hijacked: list[tuple[str, str]] = field(default_factory=list)   # (dominio, IP sospechosa)
    unresolved: list[str] = field(default_factory=list)
    nxdomain_redirect: str | None = None                            # IP a la que manda lo inexistente
    probe_name: str = ""


def parse_ipconfig_dns(text: str) -> list[str]:
    """Saca los servidores DNS de `ipconfig /all` (español o inglés)."""
    servers: list[str] = []
    capturing = False
    for line in text.splitlines():
        if re.search(r"(Servidores DNS|DNS Servers)", line, re.I) and ":" in line:
            capturing = True
            value = line.split(":", 1)[1].strip()
        elif capturing and re.match(r"^\s+[0-9a-fA-F:.%]+\s*$", line):
            value = line.strip()        # línea de continuación: solo una dirección
        else:
            capturing = False
            continue
        m = re.match(r"^(\d{1,3}(?:\.\d{1,3}){3})$", value)
        if m and m.group(1) not in servers:
            servers.append(m.group(1))
    return servers


def parse_resolv_conf(text: str) -> list[str]:
    out = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0] == "nameserver" and parts[1] not in out:
            out.append(parts[1])
    return out


def system_servers() -> list[str]:
    if IS_WINDOWS:
        return parse_ipconfig_dns(run(["ipconfig", "/all"]))
    try:
        return parse_resolv_conf(Path("/etc/resolv.conf").read_text())
    except OSError:
        return []


def _resolve(name: str) -> list[str]:
    try:
        infos = socket.getaddrinfo(name, None, socket.AF_INET)
    except (socket.gaierror, UnicodeError, OSError):
        return []
    return sorted({i[4][0] for i in infos})


def _suspicious(ip: str) -> bool:
    try:
        addr = ipaddress.IPv4Address(ip)
    except ValueError:
        return False
    return addr.is_private or addr.is_loopback or addr.is_reserved or addr.is_unspecified or addr.is_link_local


def check(resolve=_resolve, servers=None) -> DnsReport:
    rep = DnsReport(servers=list(servers) if servers is not None else system_servers())
    for name in KNOWN_DOMAINS:
        ips = resolve(name)
        if not ips:
            rep.unresolved.append(name)
        for ip in ips:
            if _suspicious(ip):
                rep.hijacked.append((name, ip))
    rep.probe_name = f"wq-{os.urandom(8).hex()}.com"
    ips = resolve(rep.probe_name)
    if ips:
        rep.nxdomain_redirect = ips[0]
    return rep


def describe_server(ip: str, gateway: str | None) -> str:
    if gateway and ip == gateway:
        return f"{ip} (tu router)"
    if ip in PUBLIC_RESOLVERS:
        return f"{ip} ({PUBLIC_RESOLVERS[ip]})"
    try:
        if ipaddress.ip_address(ip).is_private:
            return f"{ip} (un equipo de tu red)"
    except ValueError:
        pass
    return f"{ip} (probablemente de tu operadora)"


def verdict(rep: DnsReport, gateway: str | None = None) -> list[tuple[str, str]]:
    """Lista de (nivel, texto) en lenguaje claro."""
    out: list[tuple[str, str]] = []
    if rep.servers:
        out.append(("ok", "Tu equipo pregunta los nombres a: "
                          + ", ".join(describe_server(s, gateway) for s in rep.servers) + "."))
    else:
        out.append(("manual", "No he podido averiguar qué servidores DNS usa tu equipo."))
    if rep.hijacked:
        detail = ", ".join(f"{d} → {ip}" for d, ip in rep.hijacked)
        out.append(("riesgo", f"Webs conocidas apuntan a direcciones privadas ({detail}). Eso no debería "
                              "pasar: tu DNS podría estar manipulado. Revisa el DNS configurado en el "
                              "router y en este equipo, y cambia la contraseña del router."))
    elif len(rep.unresolved) == len(KNOWN_DOMAINS):
        out.append(("manual", "No se ha podido resolver ninguna web conocida. ¿Tienes Internet?"))
    else:
        out.append(("ok", "Las webs conocidas se resuelven a direcciones públicas normales."))
    if rep.nxdomain_redirect:
        out.append(("ojo", f"Un nombre que no existe ({rep.probe_name}) recibe la IP "
                           f"{rep.nxdomain_redirect}. Tu operadora o tu router redirigen los errores de DNS, "
                           "normalmente para enseñarte publicidad. No es peligroso, pero puedes evitarlo "
                           "usando un DNS como 1.1.1.1 o 9.9.9.9."))
    else:
        out.append(("ok", "Los nombres que no existen dan error, como debe ser."))
    return out
