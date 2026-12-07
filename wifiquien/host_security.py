"""Seguridad de ESTE equipo: cortafuegos, programas que escuchan en la red y carpetas compartidas.

Solo lee el estado con órdenes del sistema (sin permisos de administrador y sin cambiar nada):
- Windows: `netsh advfirewall show allprofiles state`, `netstat -ano`, `tasklist`, `net share`.
- Linux: `ufw status` (si se puede leer sin root), `ss -tlnp`, `net usershare list`.
También revisa qué aparatos de la red ofrecen carpetas compartidas (SMB, puertos 445/139).
"""

from __future__ import annotations

import ipaddress
import re
import socket
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from wifiquien.net import run

IS_WINDOWS = sys.platform.startswith("win")

# puertos que no deberían escuchar en todas las interfaces sin motivo
RISKY_PORTS = {
    21: ("FTP", "alta"), 23: ("Telnet", "alta"), 3389: ("Escritorio remoto (RDP)", "media"),
    5900: ("VNC (control remoto)", "media"), 5800: ("VNC por web", "media"), 3306: ("MySQL", "media"),
    5432: ("PostgreSQL", "media"), 27017: ("MongoDB", "media"), 6379: ("Redis", "media"),
    1433: ("SQL Server", "media"), 9200: ("Elasticsearch", "media"), 11211: ("Memcached", "media"),
    445: ("Carpetas compartidas (SMB)", "baja"), 139: ("NetBIOS", "baja"), 22: ("SSH", "info"),
    80: ("Servidor web", "info"), 443: ("Servidor web cifrado", "info"), 8080: ("Servidor web", "info"),
}
# puertos de Windows que siempre están y no son un problema en una red de casa
NORMAL_WINDOWS = {135, 5040, 5357, 7680, 49664, 49665, 49666, 49667, 49668, 49669, 49670}


@dataclass
class Listener:
    proto: str
    address: str
    port: int
    pid: int | None = None
    process: str | None = None

    @property
    def everywhere(self) -> bool:
        """¿Escucha en todas las interfaces (no solo en este equipo)?"""
        return self.address in ("0.0.0.0", "::", "*", "[::]")

    @property
    def loopback(self) -> bool:
        try:
            return ipaddress.ip_address(self.address.strip("[]").split("%")[0]).is_loopback
        except ValueError:
            return False


@dataclass
class HostReport:
    firewall: dict[str, bool | None] = field(default_factory=dict)   # perfil -> activado
    listeners: list[Listener] = field(default_factory=list)
    shares: list[str] = field(default_factory=list)
    smb_devices: list[tuple[str, str]] = field(default_factory=list)  # (ip, nombre)
    errors: list[str] = field(default_factory=list)


# ------------------------------------------------------------------ análisis de texto
_PROFILE_WORDS = {"dominio": "Dominio", "domain": "Dominio", "privad": "Privado", "private": "Privado",
                  "públic": "Público", "public": "Público"}


def parse_firewall(text: str) -> dict[str, bool | None]:
    """`netsh advfirewall show allprofiles state` (español o inglés)."""
    out: dict[str, bool | None] = {}
    current = None
    for line in text.splitlines():
        low = line.strip().lower()
        if not low:
            continue
        if ("perfil" in low or "profile" in low) and low.endswith(":"):
            current = next((v for k, v in _PROFILE_WORDS.items() if k in low), None)
            continue
        if current and (low.startswith("estado") or low.startswith("state")):
            value = low.split()[-1]
            out[current] = value in ("activar", "on", "activado") if value in (
                "activar", "on", "activado", "desactivar", "off", "desactivado") else None
            current = None
    return out


def parse_ufw(text: str) -> dict[str, bool | None]:
    low = text.lower()
    if "status: active" in low or "estado: activo" in low:
        return {"ufw": True}
    if "status: inactive" in low or "estado: inactivo" in low:
        return {"ufw": False}
    return {}


def _split_addr(text: str) -> tuple[str, int] | None:
    m = re.match(r"^\[?(.*?)\]?:(\d+)$", text)
    if not m:
        return None
    return m.group(1), int(m.group(2))


def parse_netstat(text: str) -> list[Listener]:
    """`netstat -ano` de Windows: solo las líneas TCP en escucha."""
    out = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) < 5 or parts[0].upper() != "TCP":
            continue
        if parts[3].upper() not in ("LISTENING", "ESCUCHANDO"):
            continue
        addr = _split_addr(parts[1])
        if not addr:
            continue
        pid = int(parts[4]) if parts[4].isdigit() else None
        out.append(Listener("TCP", addr[0], addr[1], pid))
    return out


def parse_ss(text: str) -> list[Listener]:
    """`ss -tlnpH` de Linux."""
    out = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) < 4:
            continue
        local = parts[3] if parts[0] in ("LISTEN",) else parts[2] if len(parts) > 2 else ""
        addr = _split_addr(local.replace("%", "%"))
        if not addr:
            continue
        host = addr[0].split("%")[0]
        proc = None
        m = re.search(r'users:\(\("([^"]+)"', line)
        if m:
            proc = m.group(1)
        out.append(Listener("TCP", "0.0.0.0" if host == "*" else host, addr[1], process=proc))
    return out


def parse_tasklist(text: str) -> dict[int, str]:
    """`tasklist /fo csv /nh` -> {pid: programa}."""
    out = {}
    for line in text.splitlines():
        cols = [c.strip('"') for c in line.split('","')]
        if len(cols) >= 2 and cols[1].strip('"').isdigit():
            out[int(cols[1].strip('"'))] = cols[0].strip('"')
    return out


def parse_net_share(text: str) -> list[str]:
    """`net share`: nombres de las carpetas compartidas, sin las administrativas (C$, IPC$, ADMIN$…)."""
    out = []
    started = False
    for line in text.splitlines():
        if line.startswith("---"):
            started = True
            continue
        if not started or not line.strip():
            continue
        low = line.lower()
        if "completado" in low or "completed" in low:
            break
        if line.startswith(" "):
            continue        # continuación de la línea anterior
        name = line.split()[0]
        if not name.endswith("$"):
            out.append(name)
    return out


# ------------------------------------------------------------------ recogida
def _gather_windows(rep: HostReport) -> None:
    fw = parse_firewall(run(["netsh", "advfirewall", "show", "allprofiles", "state"]))
    if not fw:
        rep.errors.append("No se pudo leer el estado del cortafuegos de Windows.")
    rep.firewall = fw
    listeners = parse_netstat(run(["netstat", "-ano", "-p", "TCP"])) + \
        parse_netstat(run(["netstat", "-ano", "-p", "TCPv6"]))
    names = parse_tasklist(run(["tasklist", "/fo", "csv", "/nh"]))
    for item in listeners:
        item.process = names.get(item.pid or -1)
    rep.listeners = listeners
    rep.shares = parse_net_share(run(["net", "share"]))


def parse_socketfilterfw(text: str) -> dict[str, bool | None]:
    low = text.lower()
    if "enabled" in low or "state = 1" in low or "state = 2" in low:
        return {"macOS": True}
    if "disabled" in low or "state = 0" in low:
        return {"macOS": False}
    return {}


def parse_lsof(text: str) -> list[Listener]:
    """`lsof -nP -iTCP -sTCP:LISTEN` (macOS)."""
    out = []
    for line in text.splitlines()[1:]:
        parts = line.split()
        if len(parts) < 9:
            continue
        addr = _split_addr(parts[8])
        if not addr:
            continue
        host = "0.0.0.0" if addr[0] == "*" else addr[0]
        pid = int(parts[1]) if parts[1].isdigit() else None
        out.append(Listener("TCP", host, addr[1], pid, parts[0]))
    return out


def _gather_mac(rep: HostReport) -> None:
    rep.firewall = parse_socketfilterfw(run(["/usr/libexec/ApplicationFirewall/socketfilterfw", "--getglobalstate"]))
    if not rep.firewall:
        rep.errors.append("No se pudo leer el cortafuegos de macOS.")
    rep.listeners = parse_lsof(run(["lsof", "-nP", "-iTCP", "-sTCP:LISTEN"]))


def _gather_linux(rep: HostReport) -> None:
    rep.firewall = parse_ufw(run(["ufw", "status"]))
    if not rep.firewall:
        rep.errors.append("No se pudo leer el cortafuegos (ufw necesita permisos o no está instalado).")
    rep.listeners = parse_ss(run(["ss", "-tlnpH"]))
    rep.shares = [line.strip() for line in run(["net", "usershare", "list"]).splitlines() if line.strip()]


def smb_open(ip: str, timeout: float = 0.6) -> bool:
    for port in (445, 139):
        try:
            with socket.create_connection((ip, port), timeout=timeout):
                return True
        except OSError:
            continue
    return False


def smb_scan(devices, probe=smb_open) -> list[tuple[str, str]]:
    """Aparatos de la red (sin contar este equipo) que ofrecen carpetas compartidas."""
    targets = [d for d in devices if d.ip and not d.is_self and getattr(d, "online", True)]
    with ThreadPoolExecutor(max_workers=24) as pool:
        flags = list(pool.map(lambda d: probe(d.ip), targets))
    return [(d.ip, d.display_name) for d, ok in zip(targets, flags) if ok]


def gather(devices=None) -> HostReport:
    rep = HostReport()
    if IS_WINDOWS:
        _gather_windows(rep)
    elif sys.platform == "darwin":
        _gather_mac(rep)
    else:
        _gather_linux(rep)
    if devices:
        rep.smb_devices = smb_scan(devices)
    return rep


# ------------------------------------------------------------------ conclusiones
def findings(rep: HostReport):
    """Convierte el informe en hallazgos para la auditoría (área «Este equipo»)."""
    from wifiquien import alerts as A
    from wifiquien.audit import Finding

    out = []
    off = [p for p, on in rep.firewall.items() if on is False]
    if rep.firewall:
        if off:
            out.append(Finding("host:firewall", "Este equipo", "Cortafuegos desactivado", A.HIGH, True,
                               f"El cortafuegos está desactivado en: {', '.join(off)}.",
                               "Actívalo en Configuración → Privacidad y seguridad → Seguridad de Windows → Firewall "
                               "(en Linux: «sudo ufw enable»)."))
        else:
            out.append(Finding("host:firewall", "Este equipo", "Cortafuegos activado", A.INFO, True,
                               "El cortafuegos está activado en todos los perfiles.", "", passed=True))
    seen = set()
    for item in rep.listeners:
        if not item.everywhere or item.port in seen or item.port in NORMAL_WINDOWS:
            continue
        seen.add(item.port)
        name, level = RISKY_PORTS.get(item.port, (None, None))
        if level in ("alta", "media"):
            sev = A.HIGH if level == "alta" else A.MEDIUM
            prog = f" ({item.process})" if item.process else ""
            out.append(Finding(f"host:port:{item.port}", "Este equipo", f"{name} abierto a la red local", sev, True,
                               f"El programa{prog} escucha en el puerto {item.port} desde cualquier aparato de la red.",
                               "Si no lo usas, ciérralo o desinstálalo. Si lo usas, ponle contraseña fuerte y no lo "
                               "abras nunca hacia Internet en el router."))
    if rep.shares:
        out.append(Finding("host:shares", "Este equipo", "Carpetas compartidas en este equipo", A.LOW, True,
                           "Compartes: " + ", ".join(rep.shares[:8]) + ".",
                           "Comprueba que pidan contraseña y que solo tengan permiso de escritura quienes lo necesiten. "
                           "Deja de compartir lo que ya no uses."))
    if rep.smb_devices:
        out.append(Finding("lan:smb", "Red local", "Aparatos con carpetas compartidas", A.INFO, True,
                           f"{len(rep.smb_devices)} aparato(s) ofrecen carpetas compartidas (SMB): " +
                           ", ".join(f"{n} ({ip})" for ip, n in rep.smb_devices[:8]) + ".",
                           "Es normal en un NAS o en un PC que comparte. Comprueba que pidan contraseña, que estén "
                           "actualizados y que SMBv1 esté desactivado. Nunca abras el puerto 445 en el router.",
                           passed=True))
    return out
