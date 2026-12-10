"""Herramientas de diagnóstico de conectividad (0.9.0): ping, ping continuo con estadísticas, traceroute, DNS,
hostname, prueba TCP y comprobación de disponibilidad.

Todo usa las órdenes del sistema (`ping`, `tracert`/`traceroute`) o la biblioteca estándar (`socket`). Cada
resultado lleva su tiempo de ejecución y, si falla, el error tal cual. Hay límites de número, intervalo, tiempo y
alcance:

- las pruebas TCP (y el escaneo de puertos) solo se permiten contra la **red local** o este equipo: nunca contra
  direcciones de Internet ni de redes ajenas;
- ping, traceroute y DNS sí aceptan destinos de Internet (son diagnóstico estándar y de muy poco tráfico), pero con
  límites de número y tiempo.
"""

from __future__ import annotations

import ipaddress
import re
import socket
import statistics
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass, field

from wifiquien.net import IS_MAC, IS_WINDOWS, run
from wifiquien.scanner import parse_ping_ms

# límites
PING_MAX_COUNT = 500
PING_MIN_INTERVAL = 0.5
PING_MAX_INTERVAL = 60.0
PING_TIMEOUT_MS = (200, 5000)
TRACE_MAX_HOPS = 30
TCP_TIMEOUT = (0.2, 10.0)
DNS_TIMEOUT = 5.0

_HOST_RE = re.compile(r"^(?=.{1,253}$)[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?$")


class OutOfScope(ValueError):
    """La acción no está permitida contra ese destino (fuera de la red local)."""


def clamp(value, low, high):
    return max(low, min(high, value))


def valid_target(host: str) -> str:
    """Acepta una IP o un nombre de equipo. Rechaza cualquier cosa que pudiera colarse como opción de una orden."""
    h = (host or "").strip()
    try:
        return str(ipaddress.ip_address(h))
    except ValueError:
        pass
    if not _HOST_RE.fullmatch(h) or h.startswith("-"):
        raise ValueError(f"Destino no válido: {host!r}")
    return h


def in_local_scope(ip: str, network: str | ipaddress.IPv4Network | None) -> bool:
    """¿Es una dirección de la red local indicada (o de este propio equipo)?"""
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if addr.is_loopback:
        return True
    if network is None:
        return False
    try:
        return addr in ipaddress.ip_network(str(network), strict=False)
    except ValueError:
        return False


def require_local(ip: str, network) -> str:
    target = valid_target(ip)
    if not in_local_scope(target, network):
        raise OutOfScope(f"{target} no está en tu red local ({network}). Esta prueba solo se permite contra "
                         "aparatos de tu propia red.")
    return target


# ------------------------------------------------------------------------------------------------ ping
@dataclass
class PingResult:
    target: str
    ok: bool
    ms: float | None
    elapsed: float
    error: str = ""
    at: float = field(default_factory=time.time)


def ping_command(target: str, timeout_ms: int) -> list[str]:
    if IS_WINDOWS:
        return ["ping", "-n", "1", "-w", str(timeout_ms), target]
    secs = max(1, round(timeout_ms / 1000))
    return ["ping", "-c", "1", "-W", str(timeout_ms) if IS_MAC else str(secs), target]


def ping_once(host: str, timeout_ms: int = 1000, runner=run) -> PingResult:
    target = valid_target(host)
    timeout_ms = int(clamp(timeout_ms, *PING_TIMEOUT_MS))
    t0 = time.perf_counter()
    out = runner(ping_command(target, timeout_ms), timeout=timeout_ms / 1000 + 3)
    elapsed = time.perf_counter() - t0
    ms = parse_ping_ms(out)
    if ms is not None:
        return PingResult(target, True, ms, elapsed)
    low = out.lower()
    if not out.strip():
        err = "La orden ping no devolvió nada (¿no está disponible o tardó demasiado?)."
    elif "could not find host" in low or "no se pudo encontrar" in low or "unknown host" in low \
            or "name or service not known" in low:
        err = "No se pudo resolver el nombre."
    elif "unreachable" in low or "inaccesible" in low:
        err = "Destino inaccesible (no hay ruta hasta él)."
    else:
        err = "Sin respuesta: tiempo agotado. Puede estar apagado o su cortafuegos no responde al ping."
    return PingResult(target, False, None, elapsed, err)


@dataclass
class PingStats:
    sent: int
    received: int
    loss_pct: float
    min_ms: float | None
    avg_ms: float | None
    max_ms: float | None
    jitter_ms: float | None        # media de las diferencias entre respuestas seguidas
    stdev_ms: float | None


def stats(results: list[PingResult]) -> PingStats:
    times = [r.ms for r in results if r.ok and r.ms is not None]
    sent = len(results)
    recv = len(times)
    jitter = (statistics.fmean(abs(a - b) for a, b in zip(times, times[1:])) if len(times) > 1 else None)
    return PingStats(sent, recv, round(100 * (sent - recv) / sent, 1) if sent else 0.0,
                     min(times) if times else None, round(statistics.fmean(times), 2) if times else None,
                     max(times) if times else None, round(jitter, 2) if jitter is not None else None,
                     round(statistics.pstdev(times), 2) if len(times) > 1 else None)


class PingSession:
    """Ping continuo con límites. La interfaz llama a `step()` (en un hilo) cada `interval` segundos."""

    def __init__(self, host: str, count: int = 20, interval: float = 1.0, timeout_ms: int = 1000, runner=run):
        self.target = valid_target(host)
        self.count = int(clamp(count, 1, PING_MAX_COUNT))
        self.interval = float(clamp(interval, PING_MIN_INTERVAL, PING_MAX_INTERVAL))
        self.timeout_ms = int(clamp(timeout_ms, *PING_TIMEOUT_MS))
        self.results: list[PingResult] = []
        self.stopped = False
        self._runner = runner
        self._lock = threading.Lock()

    @property
    def done(self) -> bool:
        return self.stopped or len(self.results) >= self.count

    def step(self) -> PingResult | None:
        with self._lock:
            if self.done:
                return None
            r = ping_once(self.target, self.timeout_ms, self._runner)
            self.results.append(r)
            return r

    def stop(self) -> None:
        self.stopped = True

    def stats(self) -> PingStats:
        return stats(self.results)


# ------------------------------------------------------------------------------------------- traceroute
@dataclass
class Hop:
    n: int
    ip: str | None
    times_ms: list[float]

    @property
    def timeout(self) -> bool:
        return self.ip is None and not self.times_ms


@dataclass
class TraceResult:
    target: str
    hops: list[Hop]
    elapsed: float
    reached: bool
    error: str = ""


_HOP_LINE = re.compile(r"^\s*(\d{1,2})\s+(.*)$")
_TIME = re.compile(r"(<?)(\d+(?:[.,]\d+)?)\s*ms", re.I)
_IPV4 = re.compile(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b")


def parse_traceroute(text: str) -> list[Hop]:
    hops = []
    for line in text.splitlines():
        m = _HOP_LINE.match(line)
        if not m:
            continue
        rest = m.group(2)
        times = [float(v.replace(",", ".")) / (2 if lt else 1) for lt, v in _TIME.findall(rest)]
        ips = [x for x in _IPV4.findall(rest) if all(0 <= int(p) <= 255 for p in x.split("."))]
        if not times and not ips and "*" not in rest:
            continue
        hops.append(Hop(int(m.group(1)), ips[-1] if ips else None, times))
    return hops


def trace_command(target: str, max_hops: int, timeout_ms: int) -> list[str]:
    if IS_WINDOWS:
        return ["tracert", "-d", "-h", str(max_hops), "-w", str(timeout_ms), target]
    return ["traceroute", "-n", "-m", str(max_hops), "-w", str(max(1, round(timeout_ms / 1000))), "-q", "1", target]


def traceroute(host: str, max_hops: int = 15, timeout_ms: int = 1000, runner=run) -> TraceResult:
    target = valid_target(host)
    max_hops = int(clamp(max_hops, 1, TRACE_MAX_HOPS))
    timeout_ms = int(clamp(timeout_ms, 200, 3000))
    t0 = time.perf_counter()
    budget = max_hops * 3 * timeout_ms / 1000 + 10
    out = runner(trace_command(target, max_hops, timeout_ms), timeout=budget)
    elapsed = time.perf_counter() - t0
    hops = parse_traceroute(out)
    if not out.strip():
        return TraceResult(target, [], elapsed, False,
                           "No se pudo ejecutar traceroute (¿no está instalado? En Linux: paquete «traceroute»).")
    try:
        dest_ip = str(ipaddress.ip_address(target))
    except ValueError:
        dest_ip = None
    reached = bool(hops) and (hops[-1].ip == dest_ip if dest_ip else hops[-1].ip is not None)
    return TraceResult(target, hops, elapsed, reached)


# ------------------------------------------------------------------------------------------------- DNS
@dataclass
class LookupResult:
    query: str
    answers: list[str]
    elapsed: float
    error: str = ""


def _with_timeout(fn, timeout: float):
    pool = ThreadPoolExecutor(max_workers=1)
    fut = pool.submit(fn)
    try:
        return fut.result(timeout=timeout)
    finally:
        pool.shutdown(wait=False)


def resolve(name: str, timeout: float = DNS_TIMEOUT, resolver=socket.getaddrinfo) -> LookupResult:
    """Nombre -> direcciones (IPv4 e IPv6), con el resolutor del sistema."""
    q = valid_target(name)
    t0 = time.perf_counter()
    try:
        infos = _with_timeout(lambda: resolver(q, None), timeout)
        addrs = sorted({i[4][0] for i in infos}, key=lambda a: (":" in a, a))
        return LookupResult(q, addrs, time.perf_counter() - t0)
    except FutureTimeout:
        return LookupResult(q, [], time.perf_counter() - t0, f"Sin respuesta del DNS en {timeout:.0f} s.")
    except socket.gaierror as exc:
        return LookupResult(q, [], time.perf_counter() - t0, f"El DNS no conoce ese nombre ({exc.strerror}).")
    except OSError as exc:
        return LookupResult(q, [], time.perf_counter() - t0, str(exc))


def reverse(ip: str, timeout: float = DNS_TIMEOUT, resolver=socket.gethostbyaddr) -> LookupResult:
    """IP -> nombre de equipo (DNS inverso / nombre local)."""
    try:
        q = str(ipaddress.ip_address((ip or "").strip()))
    except ValueError:
        raise ValueError(f"IP no válida: {ip!r}") from None
    t0 = time.perf_counter()
    try:
        name, aliases, _ = _with_timeout(lambda: resolver(q), timeout)
        return LookupResult(q, [name] + [a for a in aliases if a != name], time.perf_counter() - t0)
    except FutureTimeout:
        return LookupResult(q, [], time.perf_counter() - t0, f"Sin respuesta en {timeout:.0f} s.")
    except (socket.herror, socket.gaierror):
        return LookupResult(q, [], time.perf_counter() - t0,
                            "Ese aparato no tiene nombre registrado (ni en el DNS ni en la red local).")
    except OSError as exc:
        return LookupResult(q, [], time.perf_counter() - t0, str(exc))


# ------------------------------------------------------------------------------------------------- TCP
@dataclass
class TcpResult:
    target: str
    port: int
    state: str            # "abierto", "cerrado", "sin respuesta", "error"
    ms: float | None
    elapsed: float
    error: str = ""


def tcp_check(ip: str, port: int, network, timeout: float = 2.0, connect=None) -> TcpResult:
    """Intenta abrir una conexión TCP a un puerto de un aparato de la red local (y la cierra en seguida)."""
    target = require_local(ip, network)
    port = int(port)
    if not 1 <= port <= 65535:
        raise ValueError("El puerto va de 1 a 65535.")
    timeout = clamp(float(timeout), *TCP_TIMEOUT)
    t0 = time.perf_counter()
    try:
        if connect:
            connect(target, port, timeout)
        else:
            with socket.create_connection((target, port), timeout=timeout):
                pass
        el = time.perf_counter() - t0
        return TcpResult(target, port, "abierto", round(el * 1000, 1), el)
    except ConnectionRefusedError:
        el = time.perf_counter() - t0
        return TcpResult(target, port, "cerrado", round(el * 1000, 1), el,
                         "El aparato responde, pero nada escucha en ese puerto.")
    except (socket.timeout, TimeoutError):
        return TcpResult(target, port, "sin respuesta", None, time.perf_counter() - t0,
                         f"Sin respuesta en {timeout:.1f} s: apagado, filtrado por un cortafuegos o puerto cerrado "
                         "en silencio.")
    except OSError as exc:
        return TcpResult(target, port, "error", None, time.perf_counter() - t0, str(exc))


# ------------------------------------------------------------------------------------------ disponibilidad
@dataclass
class Availability:
    target: str
    ping: PingResult
    tcp_open: list[int]
    in_arp: bool | None
    elapsed: float

    @property
    def available(self) -> bool:
        return self.ping.ok or bool(self.tcp_open) or bool(self.in_arp)

    @property
    def summary(self) -> str:
        if self.ping.ok:
            return f"Disponible: responde al ping en {self.ping.ms:.0f} ms."
        if self.tcp_open:
            return ("Disponible: no responde al ping (su cortafuegos lo filtra), pero acepta conexiones en "
                    f"{', '.join(map(str, self.tcp_open))}.")
        if self.in_arp:
            return "Probablemente disponible: no responde al ping ni a puertos comunes, pero está en la tabla ARP."
        return "No disponible: no responde al ping, a los puertos comunes ni aparece en la tabla ARP."


QUICK_PORTS = (80, 443, 22, 445, 8080, 62078)


def availability(ip: str, network, arp: dict | None = None, ping_fn=None, tcp_fn=None) -> Availability:
    target = require_local(ip, network)
    t0 = time.perf_counter()
    p = (ping_fn or ping_once)(target, 1000)
    open_ports: list[int] = []
    if not p.ok:
        check = tcp_fn or (lambda port: tcp_check(target, port, network, 0.6).state == "abierto")
        with ThreadPoolExecutor(max_workers=len(QUICK_PORTS)) as pool:
            open_ports = [port for port, ok in zip(QUICK_PORTS, pool.map(check, QUICK_PORTS)) if ok]
    in_arp = (target in arp) if arp is not None else None
    return Availability(target, p, open_ports, in_arp, time.perf_counter() - t0)
