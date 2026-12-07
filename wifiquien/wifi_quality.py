"""Calidad del wifi: señal, banda, canal y redes vecinas que compiten por el canal.

En Windows se lee con `netsh wlan`, sin permisos de administrador. En Linux se usa
`nmcli`. Todo es información que el sistema ya conoce de tu propia conexión.
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field

from wifiquien.net import run

IS_WINDOWS = sys.platform.startswith("win")

# Canales 2,4 GHz que no se pisan entre sí
NON_OVERLAP_24 = (1, 6, 11)


@dataclass
class Neighbor:
    ssid: str
    channel: int | None
    band: str | None
    signal: int | None  # 0-100
    bssid: str | None = None
    auth: str | None = None   # tipo de seguridad (WPA2-Personal, Abierta…)


@dataclass
class WifiStatus:
    connected: bool = False
    ssid: str | None = None
    bssid: str | None = None
    band: str | None = None
    channel: int | None = None
    signal: int | None = None       # 0-100
    radio: str | None = None
    rx_mbps: int | None = None
    auth: str | None = None
    neighbors: list[Neighbor] = field(default_factory=list)

    @property
    def same_channel(self) -> list[Neighbor]:
        """Vecinos que usan tu mismo canal (los que más te estorban)."""
        if self.channel is None:
            return []
        return [n for n in self.neighbors if n.channel == self.channel and n.ssid != self.ssid]


def band_from_channel(channel: int | None) -> str | None:
    if channel is None:
        return None
    if 1 <= channel <= 14:
        return "2,4 GHz"
    if 32 <= channel <= 177:
        return "5 GHz"
    if channel >= 1 and channel <= 233:  # 6 GHz usa numeración propia, aquí es aproximado
        return "6 GHz"
    return None


def signal_words(signal: int | None) -> str:
    if signal is None:
        return "desconocida"
    if signal >= 75:
        return "excelente"
    if signal >= 50:
        return "buena"
    if signal >= 30:
        return "regular"
    return "débil"


def _val(line: str) -> str:
    return line.split(":", 1)[1].strip()


def _int(text: str) -> int | None:
    m = re.search(r"\d+", text)
    return int(m.group()) if m else None


def parse_netsh_interfaces(text: str) -> WifiStatus:
    """Lee `netsh wlan show interfaces` (español o inglés)."""
    st = WifiStatus()
    for line in text.splitlines():
        if ":" not in line:
            continue
        key = line.split(":", 1)[0].strip().lower()
        if key == "ssid":
            st.ssid = _val(line)
            st.connected = True
        elif key in ("bssid", "bssid de ap", "ap bssid"):
            st.bssid = _val(line).upper()
        elif key.startswith(("autenticaci", "authentication")):
            st.auth = _val(line)
        elif key.startswith(("banda", "band")):
            st.band = _val(line)
        elif key.startswith(("canal", "channel")):
            st.channel = _int(_val(line))
        elif key.startswith(("señal", "senal", "signal")):
            st.signal = _int(_val(line))
        elif key.startswith(("tipo de radio", "radio type")):
            st.radio = _val(line)
        elif "mbps" in key and ("recep" in key or "receive" in key):
            st.rx_mbps = _int(_val(line))
    if st.band is None:
        st.band = band_from_channel(st.channel)
    return st


def parse_netsh_networks(text: str) -> list[Neighbor]:
    """Lee `netsh wlan show networks mode=bssid`."""
    neighbors: list[Neighbor] = []
    ssid: str | None = None
    auth: str | None = None
    cur: Neighbor | None = None
    for line in text.splitlines():
        stripped = line.strip()
        m = re.match(r"SSID\s+\d+\s*:\s*(.*)", stripped)
        if m:
            ssid = m.group(1).strip()
            auth = None
            cur = None
            continue
        m = re.match(r"BSSID\s+\d+\s*:\s*(.*)", stripped)
        if m:
            cur = Neighbor(ssid=ssid or "(oculta)", channel=None, band=None, signal=None,
                           bssid=m.group(1).strip().upper() or None, auth=auth)
            neighbors.append(cur)
            continue
        if ":" not in stripped:
            continue
        key = stripped.split(":", 1)[0].strip().lower()
        if cur is None:
            if key.startswith(("autenticaci", "authentication")):
                auth = _val(stripped)
            continue
        if key.startswith(("señal", "senal", "signal")):
            cur.signal = _int(_val(stripped))
        elif key.startswith(("canal", "channel")):
            cur.channel = _int(_val(stripped))
            cur.band = band_from_channel(cur.channel)
        elif key.startswith(("banda", "band")):
            cur.band = _val(stripped)
    return neighbors


def _split_nmcli(line: str) -> list[str]:
    """nmcli -t separa con «:» y escapa los «:» de dentro (las BSSID) con una barra invertida."""
    marker = chr(0)
    return [p.replace(marker, ":") for p in line.replace("\\:", marker).split(":")]


def parse_nmcli(text: str) -> list[Neighbor]:
    """Lee `nmcli -t -f ACTIVE,SSID,CHAN,SIGNAL[,FREQ,BSSID,SECURITY] dev wifi` (Linux)."""
    neighbors: list[Neighbor] = []
    for line in text.splitlines():
        parts = _split_nmcli(line)
        if len(parts) < 4:
            continue
        ssid, chan, signal = parts[1], parts[2], parts[3]
        ch = _int(chan)
        bssid = parts[5].upper() if len(parts) > 5 and parts[5] else None
        auth = (parts[6] or "Abierta") if len(parts) > 6 else None
        neighbors.append(Neighbor(ssid=ssid or "(oculta)", channel=ch,
                                  band=band_from_channel(ch), signal=_int(signal), bssid=bssid, auth=auth))
    return neighbors


def status() -> WifiStatus:
    if IS_WINDOWS:
        st = parse_netsh_interfaces(run(["netsh", "wlan", "show", "interfaces"]))
        if st.connected:
            st.neighbors = parse_netsh_networks(run(["netsh", "wlan", "show", "networks", "mode=bssid"]))
        return st
    # Linux
    out = run(["nmcli", "-t", "-f", "ACTIVE,SSID,CHAN,SIGNAL,FREQ,BSSID,SECURITY", "dev", "wifi"])
    neighbors = parse_nmcli(out)
    st = WifiStatus()
    for line in out.splitlines():
        parts = _split_nmcli(line)
        if parts and parts[0] in ("yes", "sí") and len(parts) >= 4:
            st.connected = True
            st.ssid = parts[1]
            st.channel = _int(parts[2])
            st.signal = _int(parts[3])
            st.band = band_from_channel(st.channel)
            st.bssid = parts[5].upper() if len(parts) > 5 and parts[5] else None
            st.auth = (parts[6] or "Abierta") if len(parts) > 6 else None
    # se guardan todos los puntos de acceso (también los de tu red: sirven para mesh y redes gemelas)
    st.neighbors = [n for n in neighbors if not (n.bssid and n.bssid == st.bssid)]
    return st


def advice(st: WifiStatus) -> list[str]:
    """Consejos en lenguaje claro según lo que se ha medido."""
    tips: list[str] = []
    if not st.connected:
        return ["No estás conectado por wifi (quizá vas por cable). La calidad del wifi solo se "
                "puede medir desde una conexión inalámbrica."]
    if st.signal is not None:
        if st.signal < 30:
            tips.append(f"La señal es débil ({st.signal}%). Acércate al router o ponlo en un sitio más "
                        "despejado; las paredes y los electrodomésticos la cortan mucho.")
        elif st.signal < 50:
            tips.append(f"La señal es regular ({st.signal}%). Si notas cortes, prueba a acercarte al "
                        "router o a usar un repetidor.")
        else:
            tips.append(f"La señal es {signal_words(st.signal)} ({st.signal}%).")

    same = st.same_channel
    if st.band and st.band.startswith("2") and same:
        libres = _least_busy_24(st.neighbors)
        tips.append(f"Hay {len(same)} red(es) vecina(s) usando tu mismo canal ({st.channel}). Eso hace "
                    f"que el wifi vaya más lento. Entra en el panel del router → Wifi 2,4 GHz y prueba el "
                    f"canal {libres}.")
    elif st.band and st.band.startswith("2") and st.channel not in NON_OVERLAP_24 and st.channel:
        tips.append(f"Estás en el canal {st.channel} de 2,4 GHz. Los canales que no se pisan son 1, 6 y 11; "
                    "usar otro puede dar interferencias.")

    if st.band and st.band.startswith("2") and any(n.band and n.band.startswith("5") for n in st.neighbors):
        tips.append("Estás en la banda de 2,4 GHz. Si tu router y tus aparatos admiten 5 GHz, esa banda "
                    "suele ir más rápida y con menos interferencias cerca del router.")
    return tips


def _least_busy_24(neighbors: list[Neighbor]) -> int:
    """De los canales 1, 6 y 11, el que menos vecinos tiene."""
    counts = {ch: 0 for ch in NON_OVERLAP_24}
    for n in neighbors:
        if n.channel in counts:
            counts[n.channel] += 1
    return min(counts, key=counts.get)
