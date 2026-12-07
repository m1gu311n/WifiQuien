"""Integración con Home Assistant por MQTT (opcional y desactivada por defecto).

Cliente MQTT 3.1.1 mínimo, sin dependencias: conecta, publica (QoS 0) y se desconecta. Se usa para
avisar a TU bróker (normalmente el de Home Assistant, en tu red) de:
- aparatos nuevos en la red (tema `wifiquien/evento/nuevo_aparato`),
- número de aparatos conectados (sensor),
- presencia por persona (en casa / fuera), solo si activas «Personas» en WifiQuién.
Con «descubrimiento automático», Home Assistant crea las entidades solo.

No se conecta a ningún servidor de Internet: solo al bróker que tú escribas.
"""

from __future__ import annotations

import json
import re
import socket
import ssl
import struct
from dataclasses import dataclass

DISCOVERY_PREFIX = "homeassistant"
BASE_TOPIC = "wifiquien"


class MqttError(OSError):
    pass


def _str(s: str) -> bytes:
    raw = s.encode("utf-8")
    return struct.pack(">H", len(raw)) + raw


def _remaining_length(n: int) -> bytes:
    out = bytearray()
    while True:
        byte = n % 128
        n //= 128
        if n:
            byte |= 0x80
        out.append(byte)
        if not n:
            return bytes(out)


def connect_packet(client_id: str, username: str | None = None, password: str | None = None,
                   keepalive: int = 30) -> bytes:
    flags = 0x02                       # sesión limpia
    payload = _str(client_id)
    if username:
        flags |= 0x80
        payload += _str(username)
        if password:
            flags |= 0x40
            payload += _str(password)
    variable = _str("MQTT") + bytes([4, flags]) + struct.pack(">H", keepalive)
    body = variable + payload
    return bytes([0x10]) + _remaining_length(len(body)) + body


def publish_packet(topic: str, payload: bytes | str, retain: bool = False) -> bytes:
    data = payload.encode("utf-8") if isinstance(payload, str) else payload
    body = _str(topic) + data
    return bytes([0x30 | (0x01 if retain else 0)]) + _remaining_length(len(body)) + body


CONNACK_ERRORS = {1: "versión de protocolo no aceptada", 2: "identificador rechazado", 3: "bróker no disponible",
                  4: "usuario o contraseña incorrectos", 5: "sin autorización"}


@dataclass
class Settings:
    host: str
    port: int = 1883
    username: str = ""
    password: str = ""
    tls: bool = False
    client_id: str = "wifiquien"
    discovery: bool = True


class Client:
    def __init__(self, settings: Settings, timeout: float = 5.0, sock_factory=None):
        self.s = settings
        self.timeout = timeout
        self.sock_factory = sock_factory or socket.create_connection
        self.sock = None

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, *exc):
        self.close()

    def connect(self) -> None:
        if not self.s.host:
            raise MqttError("Falta la dirección del bróker")
        sock = self.sock_factory((self.s.host, int(self.s.port)), self.timeout)
        if self.s.tls:
            ctx = ssl.create_default_context()
            sock = ctx.wrap_socket(sock, server_hostname=self.s.host)
        sock.settimeout(self.timeout)
        self.sock = sock
        try:
            sock.sendall(connect_packet(self.s.client_id, self.s.username or None, self.s.password or None))
            resp = self._recv_exact(4)
            if resp[0] != 0x20:
                raise MqttError("El servidor no ha respondido como un bróker MQTT")
            if resp[3] != 0:
                raise MqttError(f"El bróker ha rechazado la conexión: {CONNACK_ERRORS.get(resp[3], resp[3])}")
        except BaseException:
            sock.close()
            self.sock = None
            raise

    def _recv_exact(self, n: int) -> bytes:
        buf = b""
        while len(buf) < n:
            chunk = self.sock.recv(n - len(buf))
            if not chunk:
                raise MqttError("El bróker ha cerrado la conexión")
            buf += chunk
        return buf

    def publish(self, topic: str, payload, retain: bool = False) -> None:
        if isinstance(payload, (dict, list)):
            payload = json.dumps(payload, ensure_ascii=False)
        self.sock.sendall(publish_packet(topic, payload, retain))

    def close(self) -> None:
        if self.sock is not None:
            try:
                self.sock.sendall(b"\xe0\x00")      # DISCONNECT
            except OSError:
                pass
            self.sock.close()
            self.sock = None


def slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", text.lower().translate(str.maketrans("áéíóúüñ", "aeiouun"))).strip("_")
    return s or "x"


def messages(network: str, device_count: int, new_devices, people, discovery: bool = True,
             people_enabled: bool = False) -> list[tuple[str, object, bool]]:
    """Lista de (tema, contenido, retener) a publicar después de un escaneo."""
    net = slug(network)
    out: list[tuple[str, object, bool]] = []
    count_topic = f"{BASE_TOPIC}/{net}/aparatos"
    if discovery:
        out.append((f"{DISCOVERY_PREFIX}/sensor/wifiquien_{net}_aparatos/config", {
            "name": f"Aparatos en la red {network}", "state_topic": count_topic, "unique_id": f"wifiquien_{net}_count",
            "icon": "mdi:lan", "unit_of_measurement": "aparatos",
            "device": {"identifiers": [f"wifiquien_{net}"], "name": "WifiQuién", "manufacturer": "WifiQuién"},
        }, True))
    out.append((count_topic, str(device_count), True))
    for d in new_devices:
        out.append((f"{BASE_TOPIC}/evento/nuevo_aparato", {
            "red": network, "ip": d.ip, "mac": d.mac, "nombre": d.display_name, "fabricante": d.vendor}, False))
    if people_enabled:
        for name, home, _devs in people:
            topic = f"{BASE_TOPIC}/{net}/persona/{slug(name)}"
            if discovery:
                out.append((f"{DISCOVERY_PREFIX}/device_tracker/wifiquien_{net}_{slug(name)}/config", {
                    "name": name, "state_topic": topic, "payload_home": "home", "payload_not_home": "not_home",
                    "source_type": "router", "unique_id": f"wifiquien_{net}_{slug(name)}",
                    "device": {"identifiers": [f"wifiquien_{net}"], "name": "WifiQuién"},
                }, True))
            out.append((topic, "home" if home else "not_home", True))
    return out


def publish_all(settings: Settings, msgs: list[tuple[str, object, bool]]) -> int:
    with Client(settings) as c:
        for topic, payload, retain in msgs:
            c.publish(topic, payload, retain)
    return len(msgs)


def test_connection(settings: Settings) -> str:
    with Client(settings) as c:
        c.publish(f"{BASE_TOPIC}/prueba", "WifiQuién conectado")
    return "Conectado al bróker y mensaje de prueba enviado."
