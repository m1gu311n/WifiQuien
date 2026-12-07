"""Monitor de tráfico: cuánto se descarga y se sube, medido de verdad.

Dos fuentes, cada una con su significado (la interfaz nunca las mezcla):

- «internet» — Tráfico total de Internet de toda la casa. Lo da el propio router por UPnP
  (servicio estándar WANCommonInterfaceConfig: GetTotalBytesReceived / GetTotalBytesSent).
  Solo lectura. Si el router no tiene UPnP, no hay dato (y se dice).
- «equipo» — Tráfico de ESTE ordenador por su tarjeta de red (incluye lo que hable con otros
  aparatos de casa). En Windows se lee con GetIfTable2 (contadores de 64 bits); en Linux,
  de /proc/net/dev.

Lo que NO se mide: el consumo individual de otros aparatos. Para eso haría falta que el router
lo ofreciera por una interfaz estándar (los ZTE de operadora probados no lo hacen por UPnP) o capturar el tráfico
ajeno, que WifiQuién no hace. La interfaz lo explica en lugar de inventar cifras.
"""

from __future__ import annotations

import re
import subprocess
import sys
import time
import urllib.request
from dataclasses import dataclass
from urllib.parse import urljoin

INTERNET, LOCAL = "internet", "equipo"
WRAP32 = 2 ** 32
WAN_COMMON = "WANCommonInterfaceConfig"


@dataclass
class Sample:
    rx: int          # bytes recibidos (acumulado del contador)
    tx: int          # bytes enviados
    at: float        # time.monotonic()


@dataclass
class Delta:
    rx: int          # bytes recibidos en el intervalo
    tx: int
    seconds: float

    @property
    def down_bps(self) -> float:
        return self.rx * 8 / self.seconds if self.seconds > 0 else 0.0

    @property
    def up_bps(self) -> float:
        return self.tx * 8 / self.seconds if self.seconds > 0 else 0.0


def _diff(prev: int, cur: int) -> int | None:
    if cur >= prev:
        return cur - prev
    if prev < WRAP32:            # contador de 32 bits que ha dado la vuelta
        return cur + WRAP32 - prev
    return None                  # contador reiniciado (router reiniciado): no se puede saber


def delta(prev: Sample | None, cur: Sample | None) -> Delta | None:
    if prev is None or cur is None or cur.at <= prev.at:
        return None
    rx, tx = _diff(prev.rx, cur.rx), _diff(prev.tx, cur.tx)
    if rx is None or tx is None:
        return None
    return Delta(rx, tx, cur.at - prev.at)


def human_bytes(n: float | None) -> str:
    if n is None:
        return "—"
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1000 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}".replace(".", ",")
        n /= 1000
    return f"{n:.1f} TB"


def human_rate(bps: float | None) -> str:
    if bps is None:
        return "—"
    if bps < 1_000_000:
        return f"{bps / 1000:.0f} kbit/s"
    return f"{bps / 1_000_000:.1f} Mbit/s".replace(".", ",")


# ------------------------------------------------------------------ este equipo (Windows)
def _win_if_table() -> list[tuple[str, int, int, int]]:
    """(MAC, estado, bytes recibidos, bytes enviados) de cada interfaz, con GetIfTable2 (64 bits)."""
    import ctypes
    from ctypes import wintypes

    class GUID(ctypes.Structure):
        _fields_ = [("d1", ctypes.c_uint32), ("d2", ctypes.c_uint16), ("d3", ctypes.c_uint16),
                    ("d4", ctypes.c_ubyte * 8)]

    class MIB_IF_ROW2(ctypes.Structure):  # noqa: N801  (nombre de la API de Windows)
        _fields_ = [
            ("InterfaceLuid", ctypes.c_uint64), ("InterfaceIndex", wintypes.ULONG),
            ("InterfaceGuid", GUID), ("Alias", ctypes.c_wchar * 257), ("Description", ctypes.c_wchar * 257),
            ("PhysicalAddressLength", wintypes.ULONG), ("PhysicalAddress", ctypes.c_ubyte * 32),
            ("PermanentPhysicalAddress", ctypes.c_ubyte * 32), ("Mtu", wintypes.ULONG), ("Type", wintypes.ULONG),
            ("TunnelType", ctypes.c_int), ("MediaType", ctypes.c_int), ("PhysicalMediumType", ctypes.c_int),
            ("AccessType", ctypes.c_int), ("DirectionType", ctypes.c_int), ("Flags", ctypes.c_ubyte),
            ("OperStatus", ctypes.c_int), ("AdminStatus", ctypes.c_int), ("MediaConnectState", ctypes.c_int),
            ("NetworkGuid", GUID), ("ConnectionType", ctypes.c_int),
            ("TransmitLinkSpeed", ctypes.c_uint64), ("ReceiveLinkSpeed", ctypes.c_uint64),
            ("InOctets", ctypes.c_uint64), ("InUcastPkts", ctypes.c_uint64), ("InNUcastPkts", ctypes.c_uint64),
            ("InDiscards", ctypes.c_uint64), ("InErrors", ctypes.c_uint64), ("InUnknownProtos", ctypes.c_uint64),
            ("InUcastOctets", ctypes.c_uint64), ("InMulticastOctets", ctypes.c_uint64),
            ("InBroadcastOctets", ctypes.c_uint64), ("OutOctets", ctypes.c_uint64),
            ("OutUcastPkts", ctypes.c_uint64), ("OutNUcastPkts", ctypes.c_uint64),
            ("OutDiscards", ctypes.c_uint64), ("OutErrors", ctypes.c_uint64),
            ("OutUcastOctets", ctypes.c_uint64), ("OutMulticastOctets", ctypes.c_uint64),
            ("OutBroadcastOctets", ctypes.c_uint64), ("OutQLen", ctypes.c_uint64),
        ]

    if ctypes.sizeof(MIB_IF_ROW2) != 1352:   # comprobación de seguridad: si no cuadra, no leemos memoria
        raise RuntimeError("estructura MIB_IF_ROW2 inesperada")

    class MIB_IF_TABLE2(ctypes.Structure):  # noqa: N801
        _fields_ = [("NumEntries", wintypes.ULONG), ("Table", MIB_IF_ROW2 * 1)]

    iphlp = ctypes.WinDLL("iphlpapi")
    ptr = ctypes.POINTER(MIB_IF_TABLE2)()
    if iphlp.GetIfTable2(ctypes.byref(ptr)) != 0:
        raise RuntimeError("GetIfTable2 falló")
    try:
        n = ptr.contents.NumEntries
        rows = ctypes.cast(ctypes.addressof(ptr.contents.Table), ctypes.POINTER(MIB_IF_ROW2 * n)).contents
        out = []
        for r in rows:
            mac = ":".join(f"{b:02X}" for b in r.PhysicalAddress[:r.PhysicalAddressLength])
            out.append((mac, r.OperStatus, r.InOctets, r.OutOctets))
        return out
    finally:
        iphlp.FreeMibTable(ptr)


def parse_netstat_e(output: str) -> tuple[int, int] | None:
    """Plan B en Windows: la línea «Bytes» de `netstat -e` (contadores de 32 bits)."""
    for line in output.splitlines():
        m = re.match(r"\s*Bytes\s+(\d+)\s+(\d+)", line)
        if m:
            return int(m.group(1)), int(m.group(2))
    return None


def parse_proc_net_dev(text: str, iface: str | None = None) -> tuple[int, int] | None:
    rx = tx = 0
    found = False
    for line in text.splitlines()[2:]:
        if ":" not in line:
            continue
        name, data = line.split(":", 1)
        name = name.strip()
        if name == "lo" or (iface and name != iface):
            continue
        cols = data.split()
        if len(cols) >= 9:
            rx += int(cols[0])
            tx += int(cols[8])
            found = True
    return (rx, tx) if found else None


def read_local(mac: str | None = None, iface: str | None = None) -> Sample | None:
    """Contadores de este equipo. Si se da la MAC (Windows) o la interfaz (Linux), solo esa tarjeta."""
    now = time.monotonic()
    if sys.platform.startswith("win"):
        try:
            rows = _win_if_table()
            want = (mac or "").upper().replace("-", ":")
            picked = [r for r in rows if want and r[0] == want]
            if not picked:   # sin MAC: todas las interfaces conectadas con dirección física
                picked = [r for r in rows if r[1] == 1 and r[0] and r[0] != "00:00:00:00:00:00"]
            if picked:
                return Sample(sum(r[2] for r in picked), sum(r[3] for r in picked), now)
        except Exception:  # noqa: BLE001
            pass
        try:
            out = subprocess.run(["netstat", "-e"], capture_output=True, text=True, timeout=5,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
            got = parse_netstat_e(out)
            return Sample(got[0], got[1], now) if got else None
        except Exception:  # noqa: BLE001
            return None
    try:
        with open("/proc/net/dev", encoding="utf-8") as f:
            got = parse_proc_net_dev(f.read(), iface)
        return Sample(got[0], got[1], now) if got else None
    except OSError:
        return None


# ------------------------------------------------------------------ toda la casa (router por UPnP)
def _soap(control_url: str, service: str, action: str, timeout: float = 4) -> str:
    body = ('<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
            's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">'
            f'<s:Body><u:{action} xmlns:u="{service}"></u:{action}></s:Body></s:Envelope>')
    req = urllib.request.Request(control_url, data=body.encode(), method="POST", headers={
        "Content-Type": 'text/xml; charset="utf-8"', "SOAPAction": f'"{service}#{action}"',
        "User-Agent": "WifiQuien"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def parse_wan_common(description_xml: str, base_url: str) -> tuple[str, str] | None:
    for svc in re.findall(r"<service>(.*?)</service>", description_xml, re.S | re.I):
        st = re.search(r"<serviceType>(.*?)</serviceType>", svc, re.S | re.I)
        ctrl = re.search(r"<controlURL>(.*?)</controlURL>", svc, re.S | re.I)
        if st and ctrl and WAN_COMMON in st.group(1):
            return st.group(1).strip(), urljoin(base_url, ctrl.group(1).strip())
    return None


def parse_counter(xml: str, tag: str) -> int | None:
    m = re.search(rf"<{tag}>\s*(\d+)\s*</{tag}>", xml)
    return int(m.group(1)) if m else None


class RouterCounters:
    """Lee los contadores WAN del router. Descubre el servicio una vez y lo reutiliza."""

    def __init__(self, local_ip: str | None = None):
        self.local_ip = local_ip
        self.service: tuple[str, str] | None = None
        self.error: str | None = None

    def _discover(self) -> None:
        from wifiquien import upnp

        loc = upnp.discover_igd(self.local_ip, timeout=2.0)
        if not loc:
            raise RuntimeError("El router no responde por UPnP: no da el consumo total de Internet.")
        found = parse_wan_common(upnp._fetch(loc), loc)
        if not found:
            raise RuntimeError("El router tiene UPnP pero no ofrece contadores de tráfico.")
        self.service = found

    def read(self) -> Sample | None:
        try:
            if self.service is None:
                self._discover()
            st, url = self.service
            rx = parse_counter(_soap(url, st, "GetTotalBytesReceived"), "NewTotalBytesReceived")
            tx = parse_counter(_soap(url, st, "GetTotalBytesSent"), "NewTotalBytesSent")
            if rx is None or tx is None:
                raise RuntimeError("El router respondió sin contadores.")
            self.error = None
            return Sample(rx, tx, time.monotonic())
        except RuntimeError as exc:
            self.error = str(exc)
            self.service = None
            return None
        except Exception:  # noqa: BLE001  (red caída, router reiniciándose…): mensaje claro, sin trazas
            self.error = "El router no ha respondido a la consulta de tráfico. Se reintentará en unos segundos."
            self.service = None
            return None


def peaks(series: list[tuple[str, float]], top: int = 3) -> list[tuple[str, float]]:
    """Los `top` momentos de más actividad de una serie (etiqueta, valor)."""
    return sorted((p for p in series if p[1] > 0), key=lambda p: p[1], reverse=True)[:top]
