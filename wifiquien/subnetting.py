"""Cálculo de subredes para ASIR: calculadora IPv4/IPv6, planificador VLSM y ejercicios que se corrigen solos.

Todo se calcula en local con el módulo estándar `ipaddress`; no hay nada inventado ni aproximado. Los
ejercicios se generan a partir de una semilla: con la misma semilla salen los mismos ejercicios, así que el
profesor puede dar un número de examen y todos los alumnos con ese número tienen el mismo examen.
"""

from __future__ import annotations

import ipaddress
import random
import re
from dataclasses import dataclass, field

# ----------------------------------------------------------------------------------- calculadora IPv4


def _bits(addr: ipaddress.IPv4Address) -> str:
    return ".".join(f"{b:08b}" for b in addr.packed)


def _split_bits(addr: ipaddress.IPv4Address, prefix: int) -> tuple[str, str]:
    """Bits de red y bits de host, con los puntos de separación de octetos en su sitio."""
    raw = "".join(f"{b:08b}" for b in addr.packed)
    out = []
    for i, ch in enumerate(raw):
        if i and i % 8 == 0:
            out.append(".")
        if i == prefix:
            out.append("|")
        out.append(ch)
    text = "".join(out)
    net, _, host = text.partition("|")
    return net, host


def address_type(ip: str) -> str:
    """Tipo de dirección IPv4 o IPv6, en palabras de clase."""
    a = ipaddress.ip_address(ip.strip())
    if a.version == 4:
        if a.is_loopback:
            return "loopback"
        if a.is_link_local:
            return "APIPA (enlace local)"
        if a.is_multicast:
            return "multicast"
        if a == ipaddress.IPv4Address("255.255.255.255"):
            return "broadcast limitado"
        if a in ipaddress.IPv4Network("100.64.0.0/10"):
            return "CGNAT (compartida de operadora)"
        if a.is_private:
            return "privada"
        if a.is_reserved or a.is_unspecified:
            return "reservada"
        return "pública"
    if a.is_loopback:
        return "loopback"
    if a.is_link_local:
        return "enlace local"
    if a.is_multicast:
        return "multicast"
    if a in ipaddress.IPv6Network("fc00::/7"):
        return "única local (ULA)"
    if a in ipaddress.IPv6Network("2001:db8::/32"):
        return "documentación"
    if a in ipaddress.IPv6Network("2000::/3"):
        return "global unicast"
    if a.is_unspecified:
        return "sin especificar"
    return "reservada"


def historic_class(ip: str) -> str:
    """Clase histórica (antes de CIDR). Hoy no se usa para enrutar, pero sale en los temarios."""
    first = int(ip.split(".")[0])
    if first < 128:
        return "A"
    if first < 192:
        return "B"
    if first < 224:
        return "C"
    if first < 240:
        return "D (multicast)"
    return "E (experimental)"


@dataclass
class IPv4Info:
    ip: str
    prefix: int
    network: str
    netmask: str
    wildcard: str
    broadcast: str
    first: str
    last: str
    hosts: int
    total: int
    kind: str
    klass: str
    ip_bits: str
    mask_bits: str
    net_bits: str
    host_bits: str


def parse_cidr(text: str) -> ipaddress.IPv4Interface:
    """Acepta «192.168.1.130/24», «192.168.1.130 255.255.255.0» o «192.168.1.130/255.255.255.0»."""
    text = text.strip()
    parts = text.replace("/", " ").split()
    if len(parts) == 1:
        raise ValueError("Falta la máscara: escribe por ejemplo 192.168.1.130/24")
    if len(parts) != 2:
        raise ValueError("Formato: IP/prefijo o IP máscara")
    return ipaddress.IPv4Interface(f"{parts[0]}/{parts[1]}")


def ipv4_info(text: str) -> IPv4Info:
    iface = parse_cidr(text)
    net = iface.network
    p = net.prefixlen
    if p == 32:
        first = last = str(net.network_address)
        hosts = 1
    elif p == 31:  # RFC 3021: enlaces punto a punto, las dos direcciones sirven
        first, last = str(net.network_address), str(net.broadcast_address)
        hosts = 2
    else:
        first, last = str(net.network_address + 1), str(net.broadcast_address - 1)
        hosts = net.num_addresses - 2
    nb, hb = _split_bits(iface.ip, p)
    return IPv4Info(
        ip=str(iface.ip), prefix=p, network=str(net.network_address), netmask=str(net.netmask),
        wildcard=str(net.hostmask), broadcast=str(net.broadcast_address), first=first, last=last,
        hosts=hosts, total=net.num_addresses, kind=address_type(str(iface.ip)), klass=historic_class(str(iface.ip)),
        ip_bits=_bits(iface.ip), mask_bits=_bits(net.netmask), net_bits=nb, host_bits=hb,
    )


def prefix_for_hosts(hosts: int) -> int:
    """Prefijo más largo (subred más pequeña) en el que caben `hosts` equipos utilizables."""
    if hosts < 1:
        raise ValueError("Hace falta al menos un equipo")
    if hosts > 2**32 - 2:
        raise ValueError("No caben tantos equipos en IPv4")
    for p in range(30, -1, -1):
        if 2 ** (32 - p) - 2 >= hosts:
            return p
    raise ValueError("No caben tantos equipos en IPv4")


def split(network: str, new_prefix: int) -> list[ipaddress.IPv4Network]:
    net = ipaddress.IPv4Network(network, strict=False)
    if new_prefix < net.prefixlen or new_prefix > 32:
        raise ValueError(f"El nuevo prefijo tiene que estar entre /{net.prefixlen} y /32")
    if new_prefix - net.prefixlen > 12:
        raise ValueError("Saldrían más de 4096 subredes: elige un prefijo más corto")
    return list(net.subnets(new_prefix=new_prefix))


# ----------------------------------------------------------------------------------------------- VLSM


@dataclass
class VlsmRow:
    name: str
    needed: int
    prefix: int
    network: str
    first: str
    last: str
    broadcast: str
    capacity: int

    @property
    def waste(self) -> int:
        return self.capacity - self.needed


@dataclass
class VlsmPlan:
    base: str
    rows: list[VlsmRow]
    used: int
    free: list[str] = field(default_factory=list)


def vlsm(base: str, needs: list[tuple[str, int]]) -> VlsmPlan:
    """Reparte `base` entre departamentos con VLSM: de mayor a menor, cada uno en el primer hueco alineado.

    `needs` es una lista de (nombre, equipos). Lanza ValueError si no cabe todo.
    """
    net = ipaddress.IPv4Network(base, strict=False)
    if not needs:
        raise ValueError("Añade al menos una subred")
    order = sorted(enumerate(needs), key=lambda x: (-x[1][1], x[0]))
    cursor = int(net.network_address)
    end = int(net.broadcast_address)
    rows: list[VlsmRow] = []
    for _i, (name, hosts) in order:
        p = prefix_for_hosts(int(hosts))
        size = 2 ** (32 - p)
        if cursor % size:
            cursor += size - cursor % size
        if p < net.prefixlen or cursor + size - 1 > end:
            raise ValueError(f"No cabe «{name}» ({hosts} equipos): la red {net} se queda pequeña")
        sub = ipaddress.IPv4Network((cursor, p))
        rows.append(VlsmRow(name, int(hosts), p, str(sub.network_address), str(sub.network_address + 1),
                            str(sub.broadcast_address - 1), str(sub.broadcast_address), size - 2))
        cursor += size
    used = cursor - int(net.network_address)
    free: list[str] = []
    if cursor <= end:
        free = [str(n) for n in ipaddress.summarize_address_range(ipaddress.IPv4Address(cursor),
                                                                 net.broadcast_address)]
    return VlsmPlan(str(net), rows, used, free)


# ----------------------------------------------------------------------------------------------- IPv6


def eui64_link_local(mac: str) -> str:
    """Dirección de enlace local IPv6 que sale de una MAC con EUI-64 modificado (RFC 4291)."""
    digits = re.sub(r"[^0-9a-fA-F]", "", mac)
    if len(digits) != 12:
        raise ValueError("Una MAC tiene 12 cifras hexadecimales")
    b = bytearray.fromhex(digits)
    b[0] ^= 0x02  # bit universal/local invertido
    iid = bytes(b[:3]) + b"\xff\xfe" + bytes(b[3:])
    return str(ipaddress.IPv6Address(b"\xfe\x80" + b"\x00" * 6 + iid))


@dataclass
class IPv6Info:
    address: str
    compressed: str
    exploded: str
    prefix: int | None
    network: str | None
    kind: str
    subnets_64: int | None


def ipv6_info(text: str) -> IPv6Info:
    text = text.strip()
    if "/" in text:
        iface = ipaddress.IPv6Interface(text)
        addr, net = iface.ip, iface.network
        n64 = 2 ** (64 - net.prefixlen) if net.prefixlen <= 64 else None
        return IPv6Info(text, addr.compressed, addr.exploded, net.prefixlen, str(net), address_type(str(addr)), n64)
    addr = ipaddress.IPv6Address(text)
    return IPv6Info(text, addr.compressed, addr.exploded, None, None, address_type(str(addr)), None)


# ------------------------------------------------------------------------------------------ ejercicios

KINDS = {
    "red": "Dirección de red",
    "broadcast": "Broadcast",
    "primero": "Primer equipo",
    "ultimo": "Último equipo",
    "hosts": "Equipos utilizables",
    "mascara": "Máscara decimal",
    "wildcard": "Wildcard",
    "prefijo": "Prefijo para N equipos",
    "subred_n": "Subred número N",
    "misma_red": "¿Misma subred?",
    "tipo": "Tipo de dirección",
    "vlsm": "VLSM",
    "v6_comprimir": "IPv6: comprimir",
    "v6_expandir": "IPv6: expandir",
    "v6_eui64": "IPv6: EUI-64",
}


@dataclass
class Exercise:
    id: str
    kind: str
    question: str
    expected: str
    how: str                    # explicación de cómo se resuelve
    command: str = "Cálculo a mano"


def _norm(s: str) -> str:
    return re.sub(r"\s+", "", s.strip().lower())


def _same_ip(answer: str, expected: str) -> bool:
    try:
        return ipaddress.ip_address(answer.strip()) == ipaddress.ip_address(expected)
    except ValueError:
        return False


def _same_mask(answer: str, expected: str) -> bool:
    text = answer.strip().lstrip("/")
    try:
        if text.isdigit():
            return int(text) == ipaddress.IPv4Network(f"0.0.0.0/{expected}").prefixlen
        return ipaddress.IPv4Address(text) == ipaddress.IPv4Address(expected)
    except ValueError:
        return False


def _same_int(answer: str, expected: str) -> bool:
    m = re.fullmatch(r"\s*/?(\d[\d.\s]*)\s*", answer)
    return bool(m) and int(re.sub(r"[.\s]", "", m.group(1))) == int(expected)


def _same_word(answer: str, expected: str) -> bool:
    a = _norm(answer).replace("í", "i")
    e = _norm(expected).replace("í", "i")
    return a == e or (e in ("si", "no") and a.startswith(e) and len(a) <= 3)


def _same_text(answer: str, expected: str) -> bool:
    return _norm(answer) == _norm(expected)


def _same_kind(answer: str, expected: str) -> bool:
    """«APIPA (enlace local)» acepta «APIPA», «enlace local» o el texto entero."""
    a = _norm(answer)
    head, _, rest = expected.partition(" (")
    accepted = {_norm(expected), _norm(head), _norm(rest.rstrip(")"))} - {""}
    return a in accepted


COMPARE = {
    "red": _same_ip, "broadcast": _same_ip, "primero": _same_ip, "ultimo": _same_ip, "subred_n": _same_ip,
    "vlsm": _same_ip, "v6_eui64": _same_ip, "hosts": _same_int, "prefijo": _same_int,
    "mascara": _same_mask, "wildcard": _same_ip, "misma_red": _same_word, "tipo": _same_kind,
    "v6_comprimir": _same_text, "v6_expandir": _same_text,
}


def _random_host(rng: random.Random, prefix: int) -> ipaddress.IPv4Interface:
    first = rng.choice([10, 172, 192, rng.randint(11, 223)])
    if first == 172:
        a = (172, rng.randint(16, 31), rng.randint(0, 255), rng.randint(1, 254))
    elif first == 192:
        a = (192, 168, rng.randint(0, 255), rng.randint(1, 254))
    else:
        a = (first, rng.randint(0, 255), rng.randint(0, 255), rng.randint(1, 254))
    iface = ipaddress.IPv4Interface(f"{'.'.join(map(str, a))}/{prefix}")
    net = iface.network
    if prefix <= 30 and iface.ip in (net.network_address, net.broadcast_address):
        iface = ipaddress.IPv4Interface(f"{net.network_address + 1}/{prefix}")
    return iface


def make_exercise(kind: str, rng: random.Random, n: int = 1) -> Exercise:
    eid = f"{kind}-{n}"
    if kind in ("red", "broadcast", "primero", "ultimo", "hosts", "wildcard"):
        p = rng.choice([8, 12, 16, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30])
        iface = _random_host(rng, p)
        info = ipv4_info(str(iface))
        mask_txt = rng.choice([f"/{p}", f" con máscara {info.netmask}"])
        what = {"red": ("la dirección de red", info.network,
                        "Pon a 0 todos los bits de equipo (AND lógico entre la IP y la máscara)."),
                "broadcast": ("la dirección de broadcast", info.broadcast, "Pon a 1 todos los bits de equipo."),
                "primero": ("el primer equipo utilizable", info.first, "Dirección de red + 1."),
                "ultimo": ("el último equipo utilizable", info.last, "Broadcast − 1."),
                "hosts": ("el número de equipos utilizables", str(info.hosts),
                          f"2^(32−{p}) − 2 = 2^{32 - p} − 2."),
                "wildcard": ("la wildcard (máscara inversa)", info.wildcard,
                             "255.255.255.255 menos la máscara, octeto a octeto. Se usa en ACL y OSPF.")}[kind]
        q = f"El equipo {info.ip}{mask_txt}: ¿cuál es {what[0]}?"
        return Exercise(eid, kind, q, what[1], what[2] + f" Máscara en binario: {info.mask_bits}.")
    if kind == "mascara":
        p = rng.randint(8, 30)
        mask = str(ipaddress.IPv4Network(f"0.0.0.0/{p}").netmask)
        return Exercise(eid, kind, f"Escribe en decimal la máscara /{p}.", mask,
                        f"/{p} son {p} unos seguidos de {32 - p} ceros, agrupados de 8 en 8.")
    if kind == "prefijo":
        hosts = rng.choice([2, 5, 10, 14, 25, 30, 50, 62, 100, 126, 200, 254, 300, 500, 1000, 2000])
        p = prefix_for_hosts(hosts)
        return Exercise(eid, kind, f"¿Qué prefijo hace falta como mínimo para una subred de {hosts} equipos?",
                        str(p), f"Busca la potencia de 2 que menos 2 llega a {hosts}: 2^{32 - p} − 2 = "
                                f"{2 ** (32 - p) - 2}, así que /{p}.")
    if kind == "subred_n":
        base_p = rng.choice([16, 20, 22, 24])
        bits = rng.randint(2, 4)
        iface = _random_host(rng, base_p)
        base = iface.network
        subs = list(base.subnets(prefixlen_diff=bits))
        idx = rng.randint(2, len(subs))
        target = subs[idx - 1]
        return Exercise(eid, kind,
                        f"Divides {base} en {len(subs)} subredes iguales. ¿Cuál es la dirección de red de la "
                        f"subred número {idx} (contando desde 1)?", str(target.network_address),
                        f"{len(subs)} subredes = {bits} bits prestados → /{target.prefixlen}. Cada subred ocupa "
                        f"{target.num_addresses} direcciones: la nº {idx} empieza en {base.network_address} + "
                        f"{idx - 1}×{target.num_addresses}.")
    if kind == "misma_red":
        p = rng.choice([22, 23, 24, 25, 26, 27, 28])
        a = _random_host(rng, p)
        if rng.random() < 0.5:
            b_ip = a.network.network_address + rng.randint(1, a.network.num_addresses - 2)
        else:
            b_ip = ipaddress.IPv4Address(int(a.ip) + rng.choice([-1, 1]) * a.network.num_addresses)
        same = b_ip in a.network
        mask = str(a.network.netmask)
        return Exercise(eid, kind, f"Con máscara {mask}, ¿están {a.ip} y {b_ip} en la misma subred? (sí / no)",
                        "sí" if same else "no",
                        f"Calcula la red de cada una: {a.network.network_address} y "
                        f"{ipaddress.IPv4Interface(f'{b_ip}/{p}').network.network_address}.")
    if kind == "tipo":
        pool = ["10.20.30.40", "172.20.1.5", "172.32.0.1", "192.168.0.10", "169.254.10.20", "127.0.0.1",
                "8.8.8.8", "224.0.0.5", "100.70.1.2", "80.58.61.250", "239.255.255.250", "172.15.0.1"]
        ip = rng.choice(pool)
        kind_text = address_type(ip)
        return Exercise(eid, kind, f"¿De qué tipo es la dirección {ip}? (privada, pública, APIPA, loopback, "
                                   f"multicast, CGNAT…)", kind_text,
                        "Privadas: 10/8, 172.16/12, 192.168/16 (RFC 1918). APIPA: 169.254/16. Loopback: 127/8. "
                        "Multicast: 224/4. CGNAT: 100.64/10.")
    if kind == "vlsm":
        base = _random_host(rng, rng.choice([22, 23, 24])).network
        names = ["Administración", "Producción", "Ventas", "Dirección", "Servidores", "Wifi invitados"]
        k = rng.randint(3, 5)
        chosen = rng.sample(names, k)
        cap = base.num_addresses
        needs = []
        for name in chosen:
            needs.append((name, rng.choice([2, 6, 12, 20, 28, 40, 55, 60, 100, 120])))
        while True:
            try:
                plan = vlsm(str(base), needs)
                break
            except ValueError:
                needs = [(nm, max(2, h // 2)) for nm, h in needs]
        target = rng.choice(plan.rows)
        lst = ", ".join(f"{nm} ({h})" for nm, h in needs)
        return Exercise(eid, kind,
                        f"Reparte {base} con VLSM (de mayor a menor, sin huecos): {lst}. ¿Qué dirección de red le "
                        f"toca a {target.name}?", target.network,
                        "Orden de mayor a menor: " + ", ".join(f"{r.name} /{r.prefix} → {r.network}"
                                                               for r in plan.rows) + f". (Red de {cap} direcciones.)")
    if kind in ("v6_comprimir", "v6_expandir"):
        groups = []
        zero_start = rng.randint(1, 5)
        zero_len = rng.randint(2, 3)
        for i in range(8):
            if zero_start <= i < zero_start + zero_len:
                groups.append(0)
            else:
                groups.append(rng.choice([0, 1, 0xA, 0xDB8, 0x2001, 0xFE80, rng.randint(1, 0xFFFF)]))
        groups[0] = rng.choice([0x2001, 0xFD12, 0xFE80, 0x2A02])
        addr = ipaddress.IPv6Address(":".join(f"{g:x}" for g in groups))
        if kind == "v6_comprimir":
            return Exercise(eid, kind, f"Escribe comprimida (forma canónica, RFC 5952): {addr.exploded}",
                            addr.compressed,
                            "Quita los ceros a la izquierda de cada grupo y cambia por :: la tira de grupos 0000 "
                            "más larga (solo una vez; si hay empate, la primera). Minúsculas.")
        return Exercise(eid, kind, f"Escribe expandida (8 grupos de 4 cifras): {addr.compressed}", addr.exploded,
                        "Cada grupo con 4 cifras (ceros a la izquierda) y el :: sustituido por los grupos 0000 "
                        "que falten hasta llegar a 8.")
    if kind == "v6_eui64":
        mac = ":".join(f"{rng.randint(0, 255):02x}" for _ in range(6))
        mac = f"{int(mac[:2], 16) & 0xFC:02x}" + mac[2:]  # MAC universal y unicast
        ll = eui64_link_local(mac)
        return Exercise(eid, kind, f"¿Qué dirección de enlace local IPv6 (EUI-64) sale de la MAC {mac}?", ll,
                        "Parte la MAC en dos, mete FF:FE en medio e invierte el 7.º bit (el 0x02) del primer "
                        "byte. Delante va fe80::.")
    raise ValueError(f"Tipo de ejercicio desconocido: {kind}")


EXAM_KINDS = ["red", "broadcast", "primero", "ultimo", "hosts", "mascara", "wildcard", "prefijo", "subred_n",
              "misma_red", "tipo", "vlsm", "v6_comprimir", "v6_expandir", "v6_eui64"]


def exam(seed: int, kinds: list[str] | None = None, count: int = 10) -> list[Exercise]:
    """Examen reproducible: misma semilla y mismos tipos → mismos ejercicios."""
    kinds = [k for k in (kinds or EXAM_KINDS) if k in KINDS]
    if not kinds:
        raise ValueError("Elige al menos un tipo de ejercicio")
    rng = random.Random(seed)
    order = [kinds[i % len(kinds)] for i in range(count)] if count >= len(kinds) else rng.sample(kinds, count)
    out = [make_exercise(kind, rng, i + 1) for i, kind in enumerate(order)]
    rng.shuffle(out)
    return out


@dataclass
class Graded:
    step: Exercise
    answer: str
    expected: str
    ok: bool | None


def grade(ex: Exercise, answer: str) -> Graded:
    if not answer.strip():
        return Graded(ex, answer, ex.expected, False)
    try:
        ok = COMPARE[ex.kind](answer, ex.expected)
    except (ValueError, TypeError):
        ok = False
    return Graded(ex, answer, ex.expected, ok)
