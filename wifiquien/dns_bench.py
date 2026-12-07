"""Comparador de DNS (opcional): ¿qué servidor DNS te contesta más rápido?

Envía preguntas DNS normales (registro A de webs muy conocidas) al DNS que usa tu equipo y a
varios DNS públicos, y mide cuánto tardan. Usa un cliente DNS mínimo sobre UDP, sin
dependencias.

AVISO DE PRIVACIDAD: los DNS públicos (Cloudflare, Google, Quad9) verán tu IP pública y los nombres
de prueba (siempre los mismos, ninguno tuyo). Solo se ejecuta al pulsar el botón.
"""

from __future__ import annotations

import ipaddress
import random
import socket
import statistics
import struct
import time
from dataclasses import dataclass
from typing import Callable

PUBLIC_SERVERS = [
    ("1.1.1.1", "Cloudflare"),
    ("8.8.8.8", "Google"),
    ("9.9.9.9", "Quad9"),
]
TEST_NAMES = ["www.google.com", "www.wikipedia.org", "www.youtube.com", "www.amazon.es", "www.rtve.es"]


def build_query(name: str, qid: int, qtype: int = 1) -> bytes:
    """Pregunta DNS estándar (RFC 1035) con recursión pedida."""
    header = struct.pack(">HHHHHH", qid, 0x0100, 1, 0, 0, 0)
    labels = b""
    for part in name.strip(".").split("."):
        raw = part.encode("idna")
        if not 0 < len(raw) < 64:
            raise ValueError("nombre DNS no válido")
        labels += bytes([len(raw)]) + raw
    return header + labels + b"\x00" + struct.pack(">HH", qtype, 1)


def parse_response(data: bytes, qid: int) -> tuple[int, int]:
    """Devuelve (rcode, respuestas). Lanza ValueError si no es la respuesta a nuestra pregunta."""
    if len(data) < 12:
        raise ValueError("respuesta demasiado corta")
    rid, flags, _qd, an, _ns, _ar = struct.unpack(">HHHHHH", data[:12])
    if rid != qid or not flags & 0x8000:
        raise ValueError("respuesta que no corresponde")
    return flags & 0x000F, an


def query_ms(server: str, name: str, timeout: float = 2.0, sock_factory: Callable | None = None) -> float | None:
    """Tiempo de respuesta en ms (None si no contesta o da error)."""
    family = socket.AF_INET6 if ipaddress.ip_address(server).version == 6 else socket.AF_INET
    qid = random.randint(0, 0xFFFF)
    packet = build_query(name, qid)
    sock = (sock_factory or socket.socket)(family, socket.SOCK_DGRAM)
    try:
        sock.settimeout(timeout)
        start = time.perf_counter()
        sock.sendto(packet, (server, 53))
        while True:
            data, _addr = sock.recvfrom(4096)
            try:
                rcode, _an = parse_response(data, qid)
            except ValueError:
                if time.perf_counter() - start > timeout:
                    return None
                continue
            if rcode not in (0, 3):       # 0 = bien, 3 = no existe (también es una respuesta válida)
                return None
            return round((time.perf_counter() - start) * 1000, 1)
    except OSError:
        return None
    finally:
        sock.close()


@dataclass
class DnsBench:
    server: str
    label: str
    median_ms: float | None
    failures: int
    queries: int


def bench(servers: list[tuple[str, str]], names: list[str] | None = None, rounds: int = 2,
          progress: Callable[[int, int], None] | None = None,
          query: Callable[[str, str], float | None] = query_ms) -> list[DnsBench]:
    """Pregunta cada nombre `rounds` veces a cada servidor. La primera ronda puede ir sin caché."""
    names = names or TEST_NAMES
    total = len(servers) * len(names) * rounds
    done = 0
    out = []
    for server, label in servers:
        times, fails = [], 0
        for _ in range(rounds):
            for name in names:
                ms = query(server, name)
                if ms is None:
                    fails += 1
                else:
                    times.append(ms)
                done += 1
                if progress:
                    progress(done, total)
        out.append(DnsBench(server, label, round(statistics.median(times), 1) if times else None,
                            fails, rounds * len(names)))
    out.sort(key=lambda b: (b.median_ms is None, b.median_ms or 0))
    return out


def servers_to_test(system: list[str], gateway: str | None) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for ip in system:
        try:
            ipaddress.ip_address(ip)
        except ValueError:
            continue
        label = "Tu router" if ip == gateway else "El de tu equipo"
        out.append((ip, label))
    for ip, label in PUBLIC_SERVERS:
        if ip not in {s for s, _ in out}:
            out.append((ip, label))
    return out


def verdict(results: list[DnsBench]) -> str:
    ok = [r for r in results if r.median_ms is not None]
    if not ok:
        return "Ningún servidor DNS ha contestado. Comprueba la conexión."
    best = ok[0]
    mine = next((r for r in results if r.label in ("Tu router", "El de tu equipo")), None)
    if mine is None or mine.median_ms is None:
        return f"El más rápido ha sido {best.label} ({best.median_ms} ms)."
    if mine is best or mine.median_ms - best.median_ms < 10:
        return f"Tu DNS actual ({mine.median_ms} ms) va bien: no merece la pena cambiarlo."
    return (f"{best.label} contesta en {best.median_ms} ms y el tuyo en {mine.median_ms} ms. La diferencia se nota "
            "poco al navegar, pero si quieres puedes cambiar el DNS en el router o en este equipo.")
