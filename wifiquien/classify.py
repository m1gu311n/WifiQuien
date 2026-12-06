"""Adivina qué tipo de aparato es cada dispositivo.

Usa, por orden de fiabilidad: si es el router o este equipo, los puertos abiertos
(si se han revisado), el nombre en la red y el fabricante. El usuario siempre
puede corregirlo a mano.
"""

from __future__ import annotations

import re
from typing import Iterable

from wifiquien import oui

# id: (icono, nombre)
TYPES: dict[str, tuple[str, str]] = {
    "router": ("📡", "Router"),
    "pc": ("💻", "Ordenador"),
    "movil": ("📱", "Móvil"),
    "tablet": ("📱", "Tablet"),
    "tv": ("📺", "Tele / streaming"),
    "consola": ("🎮", "Consola"),
    "impresora": ("🖨️", "Impresora"),
    "altavoz": ("🔊", "Altavoz / asistente"),
    "camara": ("📷", "Cámara"),
    "nas": ("💾", "NAS / servidor"),
    "domotica": ("💡", "Domótica"),
    "desconocido": ("❓", "Desconocido"),
}


def icon(type_id: str | None) -> str:
    return TYPES.get(type_id or "desconocido", TYPES["desconocido"])[0]


def label(type_id: str | None) -> str:
    return TYPES.get(type_id or "desconocido", TYPES["desconocido"])[1]


_PORT_RULES: list[tuple[set[int], str]] = [
    ({9100, 631, 515}, "impresora"),
    ({62078}, "movil"),
    ({8008, 8009}, "tv"),
    ({554}, "camara"),
    ({3389}, "pc"),
    ({5000, 5001}, "nas"),
    ({1883}, "domotica"),
]

_NAME_RULES: list[tuple[str, str]] = [
    (r"ipad|tablet|\btab\b|galaxy-?tab", "tablet"),
    (r"iphone|android|galaxy|pixel|redmi|xiaomi|oneplus|huawei|honor|oppo|vivo|motorola|moto-|realme|poco|phone|movil|m[oó]vil", "movil"),
    (r"playstation|\bps[345]\b|ps[345]-|xbox|nintendo|switch", "consola"),
    (r"printer|impresora|epson|brother|canon|\bhp[-_]|officejet|laserjet|deskjet", "impresora"),
    (r"chromecast|appletv|apple-tv|bravia|firetv|fire-tv|roku|shield|smart-?tv|\btv\b|-tv|tv-|webos|tizen", "tv"),
    (r"echo|alexa|sonos|homepod|google-?home|nest-?(mini|audio|hub)", "altavoz"),
    (r"cam\b|camera|camara|c[aá]mara|ipcam|doorbell|\bring\b|hikvision|reolink|ezviz", "camara"),
    (r"\bnas\b|synology|diskstation|qnap|truenas|unraid|raspberry|raspberrypi|\bpi\d?\b", "nas"),
    (r"\besp[-_]|espressif|tasmota|shelly|tuya|\bhue\b|bulb|bombilla|enchufe|\bplug\b|sonoff|wled", "domotica"),
    (r"macbook|imac|laptop|portatil|port[aá]til|desktop|\bpc\b|-pc|pc-|thinkpad|surface|windows|ubuntu|debian|fedora|msi|lenovo|dell", "pc"),
]

_VENDOR_RULES: list[tuple[str, str]] = [
    (r"espressif|tuya|shelly|signify|philips lighting|sonoff|itead|lifx|wiz connected", "domotica"),
    (r"sony interactive|nintendo", "consola"),
    (r"synology|qnap|western digital|raspberry pi", "nas"),
    (r"hikvision|dahua|reolink|ezviz|ring llc|axis communications|wyze", "camara"),
    (r"seiko epson|brother industries|canon|lexmark|kyocera|xerox|ricoh", "impresora"),
    (r"roku|vizio|hisense|tcl|skyworth|amlogic", "tv"),
    (r"sonos|amazon technologies|bose", "altavoz"),
    (r"xiaomi|oneplus|oppo|vivo mobile|huawei device|motorola mobility|honor device|realme", "movil"),
    (r"intel corporate|micro-star|giga-byte|asustek|asrock|liteon|azurewave|dell|lenovo|acer|realtek|framework", "pc"),
    (r"zte|huawei technologies|sagemcom|arcadyan|askey|technicolor|mitrastar|zyxel|avm|ubiquiti|mikrotik", "router"),
]


def _match(rules: list[tuple[str, str]], text: str | None) -> str | None:
    if not text:
        return None
    low = text.lower()
    for pattern, type_id in rules:
        if re.search(pattern, low):
            return type_id
    return None


def classify(
    vendor: str | None = None,
    hostname: str | None = None,
    mac: str | None = None,
    ports: Iterable[int] | None = None,
    is_gateway: bool = False,
    is_self: bool = False,
) -> str:
    if is_gateway:
        return "router"
    if is_self:
        return "pc"
    open_ports = set(ports or [])
    for wanted, type_id in _PORT_RULES:
        if open_ports & wanted:
            return type_id
    if {139, 445} <= open_ports:
        return "pc"
    by_name = _match(_NAME_RULES, hostname)
    if by_name:
        return by_name
    by_vendor = _match(_VENDOR_RULES, vendor)
    if by_vendor and by_vendor != "router":
        return by_vendor
    if oui.is_private_mac(mac):
        return "movil"  # lo más habitual: móviles con MAC aleatoria
    return "desconocido"
