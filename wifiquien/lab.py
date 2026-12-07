"""Modo laboratorio: una red de casa simulada para practicar en clase sin tocar ninguna red real.

Cada «escaneo» avanza un paso de un guion: aparece un aparato desconocido, otro cambia de IP, un móvil
usa MAC privada, alguien se va… Así se pueden practicar el detector de intrusos, el historial y las
alertas. Todo lo que se ve en este modo es INVENTADO y se guarda en una base de datos aparte
(laboratorio.db), que se puede borrar sin perder nada.
"""

from __future__ import annotations

import ipaddress

from wifiquien.net import LocalNetwork
from wifiquien.paths import data_dir
from wifiquien.scanner import Device

NETWORK = ipaddress.ip_network("192.168.50.0/24")
SELF_IP = "192.168.50.10"
SELF_MAC = "02:1A:B0:00:00:10"

# (ip, mac, nombre de red, fabricante, puertos)
BASE = [
    ("192.168.50.1", "A4:2B:B0:11:22:01", None, "TP-Link", [53, 80, 443]),
    (SELF_IP, SELF_MAC, "PC-AULA", "Intel", []),
    ("192.168.50.20", "F0:18:98:3C:4D:20", "iPhone-de-Ana", "Apple", [62078]),
    ("192.168.50.21", "3C:2E:F9:5A:6B:21", "Galaxy-S23", "Samsung", []),
    ("192.168.50.30", "00:1B:A9:70:80:30", "IMPRESORA-SALON", "Brother", [80, 631, 9100]),
    ("192.168.50.40", "B8:27:EB:90:A0:40", "raspberrypi", "Raspberry Pi", [22, 80]),
    ("192.168.50.50", "70:EE:50:B1:C2:50", "Chromecast", "Google", [8008]),
    ("192.168.50.60", "C0:56:27:D3:E4:60", "camara-entrada", "Belkin", [80, 554]),
]

# Qué cambia en cada paso del guion (se acumula)
SCRIPT = [
    "Red inicial: 8 aparatos. Es el punto de partida (todo se da por conocido).",
    "Aparece un aparato desconocido (fabricante VMware) en 192.168.50.77.",
    "La Raspberry Pi cambia de IP (de .40 a .41).",
    "Un móvil nuevo con MAC privada se conecta.",
    "La cámara de la entrada deja de responder.",
    "Aparecen tres aparatos nuevos de golpe (posible intruso o visita).",
    "Vuelve todo a la normalidad excepto el aparato desconocido, que sigue ahí.",
]


def lab_db_path():
    return data_dir() / "laboratorio.db"


def local_network() -> LocalNetwork:
    return LocalNetwork(ip=SELF_IP, network=NETWORK, mac=SELF_MAC, interface="Wi-Fi (simulada)",
                        own_addresses=[SELF_IP])


def devices_for_step(step: int) -> list[Device]:
    step = step % len(SCRIPT)
    rows = [list(r) for r in BASE]
    extra: list[tuple] = []
    if step >= 1 and step != 6 or step == 6:
        extra.append(("192.168.50.77", "00:0C:29:4F:8E:77", None, "VMware", [22, 3389]))
    if 2 <= step <= 5:
        for r in rows:
            if r[2] == "raspberrypi":
                r[0] = "192.168.50.41"
    if 3 <= step <= 5:
        extra.append(("192.168.50.90", "DA:A1:19:00:00:90", None, "(MAC privada)", []))
    if 4 <= step <= 5:
        rows = [r for r in rows if r[2] != "camara-entrada"]
    if step == 5:
        extra += [("192.168.50.101", "08:00:27:00:01:01", None, "Oracle VirtualBox", []),
                  ("192.168.50.102", "08:00:27:00:01:02", None, "Oracle VirtualBox", []),
                  ("192.168.50.103", "08:00:27:00:01:03", None, "Oracle VirtualBox", [])]
    out = []
    for ip, mac, host, vendor, ports in rows + extra:
        out.append(Device(ip=ip, mac=mac, hostname=host, vendor=vendor, is_self=ip == SELF_IP,
                          is_gateway=ip == "192.168.50.1", open_ports=list(ports)))
    return out


def scan_step(step: int, progress=None) -> tuple[LocalNetwork, list[Device], None]:
    if progress:
        progress(1, 1)
    return local_network(), devices_for_step(step), None
