"""Lector de capturas de Wireshark (.pcap y .pcapng) que explica cada paquete en español.

WifiQuién NO captura tráfico: solo abre un archivo que ya tienes (por ejemplo, el que has hecho tú en
clase con Wireshark sobre tu propio equipo). Entiende Ethernet, VLAN, ARP, IPv4, IPv6, ICMP, ICMPv6,
TCP, UDP, DNS y DHCP, y nombra los servicios más comunes por su puerto.
"""

from __future__ import annotations

import ipaddress
import struct
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime

MAX_PACKETS = 20000

LINK_ETHERNET, LINK_RAW, LINK_SLL = 1, 101, 113

PORT_NAMES = {
    20: "FTP-datos", 21: "FTP", 22: "SSH", 23: "Telnet", 25: "SMTP", 53: "DNS", 67: "DHCP", 68: "DHCP",
    80: "HTTP", 110: "POP3", 123: "NTP", 137: "NetBIOS", 138: "NetBIOS", 139: "NetBIOS", 143: "IMAP",
    161: "SNMP", 443: "HTTPS", 445: "SMB", 465: "SMTPS", 554: "RTSP", 587: "SMTP", 631: "IPP", 853: "DNS cifrado",
    993: "IMAPS", 995: "POP3S", 1900: "SSDP (UPnP)", 3389: "RDP", 5353: "mDNS", 5355: "LLMNR", 8080: "HTTP",
    8443: "HTTPS",
}
DNS_TYPES = {1: "A", 2: "NS", 5: "CNAME", 6: "SOA", 12: "PTR", 15: "MX", 16: "TXT", 28: "AAAA", 33: "SRV",
             65: "HTTPS", 255: "ANY"}
DHCP_TYPES = {1: "DISCOVER (busco servidor)", 2: "OFFER (te ofrezco una IP)", 3: "REQUEST (quiero esa IP)",
              4: "DECLINE", 5: "ACK (concedida)", 6: "NAK (denegada)", 7: "RELEASE (la devuelvo)", 8: "INFORM"}
ICMP_TYPES = {0: "respuesta de eco (pong)", 3: "destino inalcanzable", 5: "redirección", 8: "petición de eco (ping)",
              11: "tiempo excedido (TTL agotado, típico de traceroute)"}


@dataclass
class Layer:
    name: str
    lines: list[str]


@dataclass
class Packet:
    number: int
    time: float
    length: int
    src: str = ""
    dst: str = ""
    protocol: str = ""
    summary: str = ""
    layers: list[Layer] = field(default_factory=list)


@dataclass
class Capture:
    packets: list[Packet]
    link_type: int
    truncated: bool = False

    def stats(self) -> dict:
        protos = Counter(p.protocol for p in self.packets)
        talkers = Counter()
        for p in self.packets:
            if p.src:
                talkers[p.src] += 1
        dur = (self.packets[-1].time - self.packets[0].time) if len(self.packets) > 1 else 0.0
        return {"packets": len(self.packets), "protocols": protos.most_common(), "talkers": talkers.most_common(8),
                "duration": round(dur, 3), "bytes": sum(p.length for p in self.packets)}


class PcapError(ValueError):
    pass


# ------------------------------------------------------------------ lectura de archivos
def _read_pcap(data: bytes) -> tuple[int, list[tuple[float, int, bytes]]]:
    magic = data[:4]
    if magic in (b"\xd4\xc3\xb2\xa1", b"\x4d\x3c\xb2\xa1"):
        endian = "<"
    elif magic in (b"\xa1\xb2\xc3\xd4", b"\xa1\xb2\x3c\x4d"):
        endian = ">"
    else:
        raise PcapError("No es un archivo pcap")
    nano = magic in (b"\x4d\x3c\xb2\xa1", b"\xa1\xb2\x3c\x4d")
    if len(data) < 24:
        raise PcapError("Archivo pcap demasiado corto")
    link = struct.unpack(endian + "I", data[20:24])[0]
    pos = 24
    out = []
    while pos + 16 <= len(data) and len(out) < MAX_PACKETS:
        sec, frac, incl, orig = struct.unpack(endian + "IIII", data[pos:pos + 16])
        pos += 16
        frame = data[pos:pos + incl]
        pos += incl
        out.append((sec + frac / (1e9 if nano else 1e6), orig, frame))
    return link, out


def _read_pcapng(data: bytes) -> tuple[int, list[tuple[float, int, bytes]]]:
    pos = 0
    endian = "<"
    links: list[tuple[int, float]] = []      # (tipo de enlace, divisor de tiempo)
    out = []
    while pos + 12 <= len(data) and len(out) < MAX_PACKETS:
        btype = struct.unpack(endian + "I", data[pos:pos + 4])[0]
        if btype == 0x0A0D0D0A:          # cabecera de sección: decide el orden de bytes
            bom = data[pos + 8:pos + 12]
            endian = "<" if bom == b"\x4d\x3c\x2b\x1a" else ">"
            links = []
        blen = struct.unpack(endian + "I", data[pos + 4:pos + 8])[0]
        if blen < 12 or pos + blen > len(data):
            break
        body = data[pos + 8:pos + blen - 4]
        if btype == 1:                    # descripción de interfaz
            link = struct.unpack(endian + "H", body[:2])[0]
            div = 1e6
            opt = 8
            while opt + 4 <= len(body):
                code, olen = struct.unpack(endian + "HH", body[opt:opt + 4])
                if code == 0:
                    break
                if code == 9 and olen >= 1:   # if_tsresol
                    v = body[opt + 4]
                    div = 2 ** (v & 0x7F) if v & 0x80 else 10 ** v
                opt += 4 + ((olen + 3) & ~3)
            links.append((link, div))
        elif btype == 6:                  # paquete mejorado
            iface, hi, lo, cap, orig = struct.unpack(endian + "IIIII", body[:20])
            link, div = links[iface] if iface < len(links) else (LINK_ETHERNET, 1e6)
            out.append((((hi << 32) | lo) / div, orig, body[20:20 + cap]))
        elif btype == 3:                  # paquete simple
            orig = struct.unpack(endian + "I", body[:4])[0]
            out.append((0.0, orig, body[4:4 + orig]))
        pos += blen
    link = links[0][0] if links else LINK_ETHERNET
    return link, out


def read_bytes(data: bytes) -> Capture:
    if data[:4] == b"\x0a\x0d\x0d\x0a":
        link, frames = _read_pcapng(data)
    else:
        link, frames = _read_pcap(data)
    if not frames:
        raise PcapError("La captura no tiene paquetes")
    t0 = frames[0][0]
    packets = [decode(i + 1, ts - t0, orig, frame, link) for i, (ts, orig, frame) in enumerate(frames)]
    return Capture(packets, link, truncated=len(frames) >= MAX_PACKETS)


def read_file(path: str) -> Capture:
    with open(path, "rb") as f:
        return read_bytes(f.read())


# ------------------------------------------------------------------ decodificación
def _mac(b: bytes) -> str:
    return ":".join(f"{x:02X}" for x in b)


def _mac_words(mac: str) -> str:
    if mac == "FF:FF:FF:FF:FF:FF":
        return f"{mac} (difusión: a todos los aparatos de la red)"
    if int(mac[:2], 16) & 1:
        return f"{mac} (multidifusión: a un grupo de aparatos)"
    return mac


def _ip_words(ip: str) -> str:
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return ip
    if a.is_loopback:
        return f"{ip} (este mismo equipo)"
    if a.is_multicast:
        return f"{ip} (multidifusión)"
    if ip == "255.255.255.255":
        return f"{ip} (difusión)"
    if a.is_link_local:
        return f"{ip} (local de enlace)"
    if a.is_private:
        return f"{ip} (red privada)"
    return f"{ip} (Internet)"


def _dns_name(data: bytes, pos: int, depth: int = 0) -> tuple[str, int]:
    labels = []
    jumped_end = None
    while pos < len(data) and depth < 20:
        n = data[pos]
        if n == 0:
            pos += 1
            break
        if n & 0xC0 == 0xC0:
            if pos + 1 >= len(data):
                break
            ptr = ((n & 0x3F) << 8) | data[pos + 1]
            if jumped_end is None:
                jumped_end = pos + 2
            pos = ptr
            depth += 1
            continue
        labels.append(data[pos + 1:pos + 1 + n].decode("ascii", "replace"))
        pos += 1 + n
    return ".".join(labels) or ".", (jumped_end if jumped_end is not None else pos)


def _decode_dns(data: bytes, pkt: Packet, mdns: bool = False) -> None:
    if len(data) < 12:
        return
    _id, flags, qd, an, _ns, _ar = struct.unpack(">HHHHHH", data[:12])
    resp = bool(flags & 0x8000)
    lines = [("Respuesta" if resp else "Pregunta") + f" (identificador {_id})"]
    pos = 12
    names = []
    for _ in range(min(qd, 10)):
        name, pos = _dns_name(data, pos)
        if pos + 4 > len(data):
            break
        qtype = struct.unpack(">H", data[pos:pos + 2])[0]
        pos += 4
        names.append(f"{name} ({DNS_TYPES.get(qtype, qtype)})")
    if names:
        lines.append("Nombre preguntado: " + ", ".join(names))
    if resp:
        rcode = flags & 0x0F
        lines.append(f"{an} respuesta(s)" + (" · el nombre no existe" if rcode == 3 else ""))
        answers = []
        for _ in range(min(an, 10)):
            _name, pos = _dns_name(data, pos)
            if pos + 10 > len(data):
                break
            atype, _cls, _ttl, rdlen = struct.unpack(">HHIH", data[pos:pos + 10])
            pos += 10
            rdata = data[pos:pos + rdlen]
            pos += rdlen
            if atype == 1 and rdlen == 4:
                answers.append(str(ipaddress.IPv4Address(rdata)))
            elif atype == 28 and rdlen == 16:
                answers.append(str(ipaddress.IPv6Address(rdata)))
        if answers:
            lines.append("Direcciones: " + ", ".join(answers))
    proto = "mDNS" if mdns else "DNS"
    lines.append("El DNS traduce nombres (como www.ejemplo.com) a direcciones IP." if not mdns else
                 "mDNS: los aparatos de casa se anuncian y se buscan por nombre sin servidor (impresoras, "
                 "Chromecast, AirPlay…).")
    pkt.layers.append(Layer(proto, lines))
    pkt.protocol = proto
    pkt.summary = (("Respuesta " if resp else "Pregunta ") + proto + ": " + (names[0] if names else "")).strip()


def _decode_dhcp(data: bytes, pkt: Packet) -> None:
    if len(data) < 240 or data[236:240] != b"\x63\x82\x53\x63":
        return
    yiaddr = str(ipaddress.IPv4Address(data[16:20]))
    chaddr = _mac(data[28:34])
    pos = 240
    msg = None
    host = None
    while pos < len(data):
        code = data[pos]
        if code == 255:
            break
        if code == 0:
            pos += 1
            continue
        if pos + 1 >= len(data):
            break
        ln = data[pos + 1]
        val = data[pos + 2:pos + 2 + ln]
        if code == 53 and val:
            msg = val[0]
        elif code == 12:
            host = val.decode("ascii", "replace")
        pos += 2 + ln
    text = DHCP_TYPES.get(msg, f"tipo {msg}")
    lines = [f"Mensaje DHCP {text}", f"Aparato que pide: {chaddr}" + (f" («{host}»)" if host else "")]
    if yiaddr != "0.0.0.0":
        lines.append(f"IP ofrecida/concedida: {yiaddr}")
    lines.append("DHCP es como el router reparte automáticamente las IP a los aparatos que se conectan.")
    pkt.layers.append(Layer("DHCP", lines))
    pkt.protocol = "DHCP"
    pkt.summary = f"DHCP {text.split(' ')[0]}" + (f" → {yiaddr}" if yiaddr != "0.0.0.0" else "")


TCP_FLAGS = [(0x02, "SYN"), (0x10, "ACK"), (0x01, "FIN"), (0x04, "RST"), (0x08, "PSH"), (0x20, "URG")]


def _decode_tcp(data: bytes, pkt: Packet) -> None:
    if len(data) < 20:
        return
    sport, dport, seq, ack, off_flags = struct.unpack(">HHIIH", data[:14])
    flags = off_flags & 0x3F
    hlen = (off_flags >> 12) * 4
    names = [n for bit, n in TCP_FLAGS if flags & bit]
    payload = data[hlen:]
    service = PORT_NAMES.get(dport) or PORT_NAMES.get(sport)
    lines = [f"Puerto origen {sport} → puerto destino {dport}" + (f" ({service})" if service else ""),
             f"Indicadores: {', '.join(names) or 'ninguno'} · secuencia {seq}", f"Datos: {len(payload)} bytes"]
    if flags & 0x02 and not flags & 0x10:
        lines.append("SYN: primer paso del saludo en tres pasos. Alguien quiere abrir una conexión.")
    elif flags & 0x02 and flags & 0x10:
        lines.append("SYN+ACK: segundo paso del saludo. El servidor acepta la conexión (el puerto está abierto).")
    elif flags & 0x04:
        lines.append("RST: conexión rechazada o cortada de golpe (si responde a un SYN, el puerto está cerrado).")
    elif flags & 0x01:
        lines.append("FIN: uno de los dos lados cierra la conexión ordenadamente.")
    if service in ("HTTPS", "SSH", "IMAPS", "POP3S", "SMTPS", "DNS cifrado"):
        lines.append("El contenido va cifrado: solo se ven las direcciones y los puertos.")
    elif service in ("HTTP", "FTP", "Telnet") and payload:
        lines.append("¡Ojo! Este servicio va SIN cifrar: cualquiera en el camino podría leer el contenido.")
    pkt.layers.append(Layer("TCP", lines))
    pkt.protocol = service or "TCP"
    pkt.summary = f"{sport} → {dport} [{', '.join(names)}]" + (f" {len(payload)} B" if payload else "")
    if payload and service == "HTTP":
        first = payload.split(b"\r\n", 1)[0][:120].decode("latin-1", "replace")
        if first.split(" ")[0] in ("GET", "POST", "PUT", "HEAD", "DELETE") or first.startswith("HTTP/"):
            pkt.layers.append(Layer("HTTP", [first, "Petición o respuesta web sin cifrar."]))
            pkt.summary = first


def _decode_udp(data: bytes, pkt: Packet) -> None:
    if len(data) < 8:
        return
    sport, dport, length = struct.unpack(">HHH", data[:6])
    payload = data[8:]
    service = PORT_NAMES.get(dport) or PORT_NAMES.get(sport)
    pkt.layers.append(Layer("UDP", [f"Puerto origen {sport} → puerto destino {dport}" +
                                    (f" ({service})" if service else ""), f"Datos: {len(payload)} bytes",
                                    "UDP envía sin establecer conexión: rápido, pero sin garantía de entrega."]))
    pkt.protocol = service or "UDP"
    pkt.summary = f"{sport} → {dport} {len(payload)} B"
    if 53 in (sport, dport):
        _decode_dns(payload, pkt)
    elif 5353 in (sport, dport):
        _decode_dns(payload, pkt, mdns=True)
    elif {sport, dport} & {67, 68}:
        _decode_dhcp(payload, pkt)
    elif 1900 in (sport, dport):
        first = payload.split(b"\r\n", 1)[0][:80].decode("latin-1", "replace")
        pkt.layers.append(Layer("SSDP", [first, "SSDP/UPnP: los aparatos anuncian sus servicios (teles, routers, "
                                                "altavoces). El router lo usa para abrir puertos solo."]))
        pkt.summary = f"SSDP {first}"


def _decode_icmp(data: bytes, pkt: Packet, v6: bool = False) -> None:
    if len(data) < 4:
        return
    typ, code = data[0], data[1]
    if v6:
        names = {128: "petición de eco (ping)", 129: "respuesta de eco (pong)", 133: "solicitud de router",
                 134: "anuncio de router", 135: "solicitud de vecino (el ARP de IPv6)", 136: "anuncio de vecino",
                 1: "destino inalcanzable", 3: "tiempo excedido"}
        text = names.get(typ, f"tipo {typ}")
        pkt.protocol = "ICMPv6"
    else:
        text = ICMP_TYPES.get(typ, f"tipo {typ}")
        pkt.protocol = "ICMP"
    pkt.layers.append(Layer(pkt.protocol, [f"Mensaje: {text} (código {code})",
                                           "ICMP sirve para mensajes de control: ping, errores y avisos de la red."]))
    pkt.summary = text


def _decode_ip(data: bytes, pkt: Packet, version: int) -> None:
    if version == 4:
        if len(data) < 20:
            return
        ihl = (data[0] & 0x0F) * 4
        ttl, proto = data[8], data[9]
        src, dst = str(ipaddress.IPv4Address(data[12:16])), str(ipaddress.IPv4Address(data[16:20]))
        payload = data[ihl:]
        pkt.layers.append(Layer("IPv4", [f"De {_ip_words(src)}", f"A {_ip_words(dst)}",
                                         f"TTL {ttl}: saltos que le quedan antes de descartarse"]))
    else:
        if len(data) < 40:
            return
        proto, ttl = data[6], data[7]
        src, dst = str(ipaddress.IPv6Address(data[8:24])), str(ipaddress.IPv6Address(data[24:40]))
        payload = data[40:]
        pkt.layers.append(Layer("IPv6", [f"De {_ip_words(src)}", f"A {_ip_words(dst)}", f"Límite de saltos {ttl}"]))
    pkt.src, pkt.dst = src, dst
    pkt.protocol = f"IPv{version}"
    if proto == 6:
        _decode_tcp(payload, pkt)
    elif proto == 17:
        _decode_udp(payload, pkt)
    elif proto == 1:
        _decode_icmp(payload, pkt)
    elif proto == 58:
        _decode_icmp(payload, pkt, v6=True)
    else:
        pkt.summary = f"Protocolo IP {proto}"


def _decode_arp(data: bytes, pkt: Packet) -> None:
    if len(data) < 28:
        return
    op = struct.unpack(">H", data[6:8])[0]
    sha, spa = _mac(data[8:14]), str(ipaddress.IPv4Address(data[14:18]))
    tpa = str(ipaddress.IPv4Address(data[24:28]))
    pkt.protocol = "ARP"
    pkt.src, pkt.dst = spa, tpa
    if op == 1:
        text = f"¿Quién tiene {tpa}? Que se lo diga a {spa}"
        expl = "ARP pregunta a toda la red qué MAC tiene una IP. Es como WifiQuién descubre los aparatos."
    else:
        text = f"{spa} está en {sha}"
        expl = "Respuesta ARP: un aparato dice cuál es su MAC. Si dos aparatos responden por la misma IP (la del " \
               "router), podría ser un ataque de suplantación (ARP spoofing)."
    pkt.layers.append(Layer("ARP", [text, expl]))
    pkt.summary = text


def decode(number: int, ts: float, length: int, frame: bytes, link: int = LINK_ETHERNET) -> Packet:
    pkt = Packet(number, round(ts, 6), length)
    try:
        if link == LINK_RAW:
            if frame:
                _decode_ip(frame, pkt, frame[0] >> 4)
            return pkt
        if link == LINK_SLL:
            etype = struct.unpack(">H", frame[14:16])[0]
            payload = frame[16:]
        else:
            if len(frame) < 14:
                pkt.summary = "Trama demasiado corta"
                return pkt
            dst, src = _mac(frame[0:6]), _mac(frame[6:12])
            etype = struct.unpack(">H", frame[12:14])[0]
            payload = frame[14:]
            lines = [f"De {_mac_words(src)}", f"A {_mac_words(dst)}"]
            if etype == 0x8100 and len(payload) >= 4:
                vlan = struct.unpack(">H", payload[:2])[0] & 0x0FFF
                etype = struct.unpack(">H", payload[2:4])[0]
                payload = payload[4:]
                lines.append(f"VLAN {vlan}")
            pkt.layers.append(Layer("Ethernet", lines))
            pkt.src, pkt.dst, pkt.protocol = src, dst, "Ethernet"
        if etype == 0x0800:
            _decode_ip(payload, pkt, 4)
        elif etype == 0x86DD:
            _decode_ip(payload, pkt, 6)
        elif etype == 0x0806:
            _decode_arp(payload, pkt)
        else:
            pkt.summary = f"Tipo de trama 0x{etype:04X}"
    except (struct.error, ValueError, IndexError):
        pkt.summary = pkt.summary or "Paquete que no se ha podido leer entero"
    return pkt


def format_time(ts: float) -> str:
    return f"{ts:.6f}"


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")
