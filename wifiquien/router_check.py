"""Revisión del router: comprobaciones automáticas y checklist guiado.

Solo se mira, nunca se entra: no se prueban contraseñas ni se cambia nada.
Las comprobaciones que no se pueden hacer desde fuera (WPS, contraseña del panel,
firmware) se dejan como tareas para el usuario, con instrucciones.
"""

from __future__ import annotations

import re
import socket
import sys
import time
from dataclasses import dataclass

from wifiquien.net import run
from wifiquien.scanner import default_gateway, scan_ports

OK, WARN, RISK, MANUAL = "ok", "ojo", "riesgo", "manual"

ROUTER_PORTS = [21, 22, 23, 53, 80, 443, 1900, 5000, 7547, 8080, 8443]

# Nombres de wifi que vienen de fábrica (suelen ir con la contraseña de la pegatina)
_DEFAULT_SSID = re.compile(
    r"^(movistar|miwifi|mifibra|vodafone|digifibra|digi[-_]|orange|lowi|jazztel|o2[-_]|masmovil|yoigo|"
    r"pepephone|simyo|euskaltel|r[-_]|telecable|adamo|avatel|wlan_|tp-link_|tplink|netgear|"
    r"asus_|huawei-|zte_|livebox|sfr|fritz!box|dlink|d-link|linksys|xiaomi_|mercusys)",
    re.I,
)


@dataclass
class WifiInfo:
    ssid: str | None = None
    auth: str | None = None
    cipher: str | None = None


@dataclass
class RouterFacts:
    gateway: str | None
    open_ports: list[int]
    upnp_server: str | None
    wifi: WifiInfo


@dataclass
class Check:
    id: str
    title: str
    status: str
    detail: str
    fix: str


# --- recogida de datos -----------------------------------------------------------

def parse_netsh_wlan(text: str) -> WifiInfo:
    """Saca SSID, autenticación y cifrado de `netsh wlan show interfaces` (español o inglés)."""
    info = WifiInfo()
    for line in text.splitlines():
        if ":" not in line:
            continue
        key, _, value = line.partition(":")
        key, value = key.strip().lower(), value.strip()
        if key == "ssid":
            info.ssid = value
        elif key.startswith(("autenticaci", "authentication")):
            info.auth = value
        elif key.startswith(("cifrado", "cipher")):
            info.cipher = value
    return info


def wifi_info() -> WifiInfo:
    if sys.platform.startswith("win"):
        return parse_netsh_wlan(run(["netsh", "wlan", "show", "interfaces"]))
    out = run(["nmcli", "-t", "-f", "active,ssid,security", "dev", "wifi"])
    for line in out.splitlines():
        parts = line.split(":")
        if len(parts) >= 3 and parts[0] == "yes":
            return WifiInfo(ssid=parts[1], auth=parts[2] or "Abierta")
    return WifiInfo()


def ssdp_server(gateway: str, local_ip: str | None = None, timeout: float = 2.5) -> str | None:
    """Pregunta por UPnP. Si el router contesta, devuelve su cabecera SERVER."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        if local_ip:
            s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(local_ip))
            s.bind((local_ip, 0))
        s.settimeout(0.3)
        msg = (b"M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: \"ssdp:discover\"\r\n"
               b"MX: 2\r\nST: upnp:rootdevice\r\n\r\n")
        s.sendto(msg, ("239.255.255.250", 1900))
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            try:
                data, (src, _) = s.recvfrom(4096)
            except (socket.timeout, OSError):
                continue
            if src != gateway:
                continue
            for line in data.decode("utf-8", errors="replace").splitlines():
                if line.lower().startswith("server:"):
                    return line.split(":", 1)[1].strip()
            return "UPnP"
    except OSError:
        return None
    finally:
        s.close()
    return None


def gather(local_ip: str | None = None) -> RouterFacts:
    gw = default_gateway()
    ports = scan_ports(gw, ROUTER_PORTS) if gw else []
    upnp = ssdp_server(gw, local_ip) if gw else None
    return RouterFacts(gateway=gw, open_ports=ports, upnp_server=upnp, wifi=wifi_info())


# --- comprobaciones ----------------------------------------------------------------

def run_checks(facts: RouterFacts) -> list[Check]:
    p = set(facts.open_ports)
    checks: list[Check] = []

    # 1. Cifrado del wifi
    auth = (facts.wifi.auth or "").lower()
    if not facts.wifi.auth:
        checks.append(Check("cifrado", "Cifrado del wifi", MANUAL,
                            "No estás conectado por wifi, así que no se puede ver qué cifrado usa.",
                            "Entra en el panel del router → Wifi → Seguridad y elige WPA2 o WPA3."))
    elif "wpa3" in auth:
        checks.append(Check("cifrado", "Cifrado del wifi", OK, f"Tu wifi usa {facts.wifi.auth}: lo mejor que hay.", ""))
    elif "wpa2" in auth:
        checks.append(Check("cifrado", "Cifrado del wifi", OK,
                            f"Tu wifi usa {facts.wifi.auth}. Está bien.",
                            "Si todos tus aparatos lo admiten, WPA3 es todavía más seguro."))
    else:
        checks.append(Check("cifrado", "Cifrado del wifi", RISK,
                            f"Tu wifi usa «{facts.wifi.auth}», que es antiguo o no cifra. "
                            "Cualquiera cerca podría ver lo que haces.",
                            "Panel del router → Wifi → Seguridad: cambia a WPA2-Personal (AES) o WPA3."))

    # 2. Nombre de fábrica
    if facts.wifi.ssid and _DEFAULT_SSID.match(facts.wifi.ssid):
        checks.append(Check("ssid", "Nombre y contraseña del wifi", WARN,
                            f"«{facts.wifi.ssid}» parece el nombre de fábrica. Suele ir junto a la contraseña "
                            "de la pegatina, que a veces se puede adivinar.",
                            "Cambia el nombre y pon una contraseña larga tuya (3 o 4 palabras sueltas)."))
    elif facts.wifi.ssid:
        checks.append(Check("ssid", "Nombre y contraseña del wifi", OK,
                            f"«{facts.wifi.ssid}» no es un nombre de fábrica. Asegúrate de que la "
                            "contraseña tampoco lo sea.", ""))

    # 3. Telnet
    if 23 in p:
        checks.append(Check("telnet", "Telnet", RISK,
                            "El router tiene Telnet abierto: un acceso remoto viejo que envía todo sin cifrar.",
                            "Panel del router → Administración / Acceso remoto: desactiva Telnet."))
    else:
        checks.append(Check("telnet", "Telnet", OK, "Telnet está cerrado.", ""))

    # 4. FTP
    if 21 in p:
        checks.append(Check("ftp", "FTP", RISK,
                            "El router comparte archivos por FTP, sin cifrar.",
                            "Si no usas un disco USB en el router, desactiva el FTP. Si lo usas, ponle contraseña."))

    # 5. Panel web
    if 80 in p and 443 not in p and 8443 not in p:
        checks.append(Check("panel", "Panel del router", WARN,
                            "El panel de configuración solo funciona sin cifrar (http). "
                            "Tu contraseña del router viaja a la vista dentro de tu red.",
                            "Si el router lo permite, activa HTTPS para el panel. Entra solo desde tu red de casa."))
    elif 443 in p or 8443 in p:
        checks.append(Check("panel", "Panel del router", OK, "El panel de configuración admite conexión cifrada (https).", ""))

    # 6. UPnP
    if facts.upnp_server or 1900 in p:
        server = f" ({facts.upnp_server})" if facts.upnp_server and facts.upnp_server != "UPnP" else ""
        checks.append(Check("upnp", "UPnP", WARN,
                            f"UPnP está activado{server}. Es cómodo para consolas y videollamadas, pero deja "
                            "que cualquier aparato de casa abra puertos hacia Internet sin preguntarte.",
                            "Si no juegas online ni usas aplicaciones que lo necesiten, desactívalo en el panel."))
    else:
        checks.append(Check("upnp", "UPnP", OK, "El router no anuncia UPnP.", ""))

    # 7. Gestión remota del operador
    if 7547 in p:
        checks.append(Check("tr069", "Gestión remota del operador", WARN,
                            "El puerto 7547 (TR-069) está abierto: lo usa tu operadora para actualizar "
                            "y configurar el router a distancia.",
                            "Es normal en routers de operadora. Mantén el router actualizado."))

    # 8-11. Lo que tiene que comprobar el usuario
    checks.append(Check("password", "Contraseña del panel", MANUAL,
                        "Muchos routers vienen con usuario y contraseña de fábrica (admin/admin, 1234...).",
                        "Entra en el panel (normalmente escribiendo la IP del router en el navegador) y "
                        "cambia la contraseña de administrador por una larga y tuya."))
    checks.append(Check("wps", "WPS", MANUAL,
                        "WPS deja conectarse pulsando un botón o con un PIN de 8 cifras que se puede romper.",
                        "Panel del router → Wifi → WPS: desactívalo. Casi nadie lo necesita."))
    checks.append(Check("firmware", "Firmware actualizado", MANUAL,
                        "Un router sin actualizar puede tener fallos de seguridad conocidos."
                        + (f" El router se presenta como: {facts.upnp_server}." if facts.upnp_server and facts.upnp_server != "UPnP" else ""),
                        "Panel del router → Sistema / Actualización. Si es de tu operadora, suele actualizarse solo."))
    checks.append(Check("invitados", "Red de invitados", MANUAL,
                        "Las visitas y los aparatos de domótica no deberían estar en la misma red que tus ordenadores.",
                        "Activa la red de invitados en el panel y conecta ahí las visitas, bombillas y enchufes."))
    return checks


def summary(checks: list[Check], done: set[str] | None = None) -> dict[str, int]:
    done = done or set()
    counts = {OK: 0, WARN: 0, RISK: 0, MANUAL: 0}
    for c in checks:
        status = OK if (c.status == MANUAL and c.id in done) else c.status
        counts[status] += 1
    return counts
