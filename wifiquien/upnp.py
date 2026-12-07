"""Puertos que tus aparatos han abierto hacia Internet, a través del router (UPnP).

Muchos routers dejan que consolas, programas de descargas o cámaras abran puertos
hacia Internet con UPnP, sin avisarte. Esto PREGUNTA al router por esa lista y la
enseña. Solo lee: no abre ni cierra nada.
"""

from __future__ import annotations

import re
import socket
import urllib.request
from dataclasses import dataclass
from urllib.parse import urljoin, urlparse

from wifiquien import __version__

SSDP_ADDR = ("239.255.255.250", 1900)
IGD_TARGETS = [
    "urn:schemas-upnp-org:device:InternetGatewayDevice:1",
    "urn:schemas-upnp-org:service:WANIPConnection:1",
    "urn:schemas-upnp-org:service:WANPPPConnection:1",
]
WAN_SERVICES = ("WANIPConnection", "WANPPPConnection")


@dataclass
class PortMapping:
    external_port: int
    protocol: str
    internal_client: str
    internal_port: int
    description: str
    enabled: bool = True


def discover_igd(local_ip: str | None = None, timeout: float = 2.5) -> str | None:
    """Devuelve la URL de descripción (LOCATION) del router, o None."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        if local_ip:
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(local_ip))
            sock.bind((local_ip, 0))
        sock.settimeout(0.4)
        for target in IGD_TARGETS:
            msg = (f"M-SEARCH * HTTP/1.1\r\nHOST: {SSDP_ADDR[0]}:{SSDP_ADDR[1]}\r\n"
                   f"MAN: \"ssdp:discover\"\r\nMX: 2\r\nST: {target}\r\n\r\n").encode()
            sock.sendto(msg, SSDP_ADDR)
        import time
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            try:
                data, _ = sock.recvfrom(4096)
            except (socket.timeout, OSError):
                continue
            loc = parse_location(data.decode("utf-8", errors="replace"))
            if loc:
                return loc
    finally:
        sock.close()
    return None


def parse_location(ssdp_response: str) -> str | None:
    for line in ssdp_response.splitlines():
        if line.lower().startswith("location:"):
            return line.split(":", 1)[1].strip()
    return None


def _fetch(url: str, timeout: float = 5) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": f"WifiQuien/{__version__}"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def parse_control_url(description_xml: str, base_url: str) -> tuple[str, str] | None:
    """Encuentra el servicio WAN y devuelve (serviceType, controlURL absoluta)."""
    services = re.findall(r"<service>(.*?)</service>", description_xml, re.S | re.I)
    for svc in services:
        stype = _tag(svc, "serviceType")
        ctrl = _tag(svc, "controlURL")
        if stype and ctrl and any(w in stype for w in WAN_SERVICES):
            return stype, urljoin(base_url, ctrl)
    return None


def _tag(xml: str, name: str) -> str | None:
    m = re.search(rf"<{name}>(.*?)</{name}>", xml, re.S | re.I)
    return m.group(1).strip() if m else None


def build_soap(service_type: str, index: int) -> bytes:
    body = (
        '<?xml version="1.0"?>'
        '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
        's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">'
        f'<s:Body><u:GetGenericPortMappingEntry xmlns:u="{service_type}">'
        f'<NewPortMappingIndex>{index}</NewPortMappingIndex>'
        '</u:GetGenericPortMappingEntry></s:Body></s:Envelope>'
    )
    return body.encode("utf-8")


def parse_mapping(soap_response: str) -> PortMapping | None:
    ext = _tag(soap_response, "NewExternalPort")
    client = _tag(soap_response, "NewInternalClient")
    if ext is None or client is None:
        return None
    try:
        return PortMapping(
            external_port=int(ext),
            protocol=_tag(soap_response, "NewProtocol") or "?",
            internal_client=client,
            internal_port=int(_tag(soap_response, "NewInternalPort") or 0),
            description=_tag(soap_response, "NewPortMappingDescription") or "",
            enabled=(_tag(soap_response, "NewEnabled") or "1") in ("1", "true"),
        )
    except ValueError:
        return None


def list_mappings(local_ip: str | None = None, max_entries: int = 60) -> list[PortMapping]:
    """Lista los puertos abiertos hacia Internet. Lanza RuntimeError si el router no habla UPnP."""
    location = discover_igd(local_ip)
    if not location:
        raise RuntimeError("Tu router no responde por UPnP (o lo tiene desactivado). "
                           "No se puede ver la lista de puertos abiertos.")
    desc = _fetch(location)
    found = parse_control_url(desc, location)
    if not found:
        raise RuntimeError("El router anuncia UPnP pero no he encontrado el servicio de puertos.")
    service_type, control_url = found

    mappings: list[PortMapping] = []
    for index in range(max_entries):
        try:
            resp = _soap_call(control_url, service_type, index)
        except Exception:
            break  # fin de la lista (el router devuelve error al pasarse del índice)
        m = parse_mapping(resp)
        if not m:
            break
        mappings.append(m)
    return mappings


def _soap_call(control_url: str, service_type: str, index: int, timeout: float = 5) -> str:
    action = f'"{service_type}#GetGenericPortMappingEntry"'
    req = urllib.request.Request(
        control_url, data=build_soap(service_type, index),
        headers={"Content-Type": 'text/xml; charset="utf-8"', "SOAPAction": action,
                 "User-Agent": f"WifiQuien/{__version__}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def risky(mappings: list[PortMapping]) -> list[PortMapping]:
    """Puertos abiertos hacia Internet que conviene mirar con lupa."""
    from wifiquien.ports import COMMON_PORTS

    out = []
    for m in mappings:
        _, _, risk = COMMON_PORTS.get(m.internal_port, ("", "", "ok"))
        if risk in ("ojo", "riesgo") or m.internal_port in (22, 23, 3389, 445, 5900):
            out.append(m)
    return out
