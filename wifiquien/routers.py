"""Adaptadores de router: qué puede hacer WifiQuién con cada marca, declarado con honestidad.

Cada adaptador declara sus capacidades REALES. Una capacidad solo se declara si existe un
mecanismo estándar o documentado y se ha comprobado que funciona:

- INFO      modelo y fabricante (descripción UPnP estándar);
- STATS     contadores de tráfico total de Internet (UPnP WANCommonInterfaceConfig);
- STATUS    el router responde (ping);
- DISCOVERY lista de clientes del router (ningún adaptador la tiene aún: se usa el escaneo ARP propio);
- ACCESS    bloquear/desbloquear aparatos desde WifiQuién.

ACCESS no la declara ningún adaptador todavía: ni ZTE (FXXXX incluido) ni las demás marcas
publican una API para ello. Los paneles web de los routers no están documentados, cambian con
cada firmware y exigen la contraseña de administrador; automatizarlos sería inventar una API.
En su lugar, cada adaptador da una guía para hacerlo en el panel o en la app de la operadora, y
WifiQuién verifica después si el aparato ha dejado de aparecer (ver `access.py`).

Para añadir una marca: crea una subclase, rellena `matches`, `guide` y las capacidades que hayas
comprobado, y añádela a ADAPTERS. El resto de la aplicación no cambia.
"""

from __future__ import annotations

from dataclasses import dataclass, field

INFO, STATS, STATUS, DISCOVERY, ACCESS = "info", "estadisticas", "estado", "descubrimiento", "control_acceso"
CAPABILITY_LABEL = {
    INFO: "Información del router (modelo y fabricante)",
    STATS: "Consumo total de Internet",
    STATUS: "Estado de la conexión",
    DISCOVERY: "Lista de clientes del router",
    ACCESS: "Bloquear y desbloquear aparatos desde WifiQuién",
}
ALL_CAPABILITIES = [INFO, STATS, STATUS, DISCOVERY, ACCESS]


class NotSupported(Exception):
    """La operación no está disponible en este router por un mecanismo legítimo y documentado."""


@dataclass
class Environment:
    """Lo que se ha comprobado del router en esta red (lo rellena la aplicación)."""
    gateway: str | None = None
    manufacturer: str | None = None
    model: str | None = None
    upnp_info: bool = False        # la descripción UPnP respondió
    wan_counters: bool = False     # GetTotalBytesReceived respondió
    reachable: bool = False


@dataclass
class Guide:
    title: str
    steps: list[str]
    notes: list[str] = field(default_factory=list)


class RouterAdapter:
    name = "Genérico"
    vendor_words: tuple[str, ...] = ()

    def __init__(self, env: Environment):
        self.env = env

    @classmethod
    def matches(cls, env: Environment) -> bool:
        text = f"{env.manufacturer or ''} {env.model or ''}".lower()
        return any(w in text for w in cls.vendor_words)

    def capabilities(self) -> set[str]:
        caps = set()
        if self.env.upnp_info:
            caps.add(INFO)
        if self.env.wan_counters:
            caps.add(STATS)
        if self.env.reachable:
            caps.add(STATUS)
        return caps

    def supports(self, cap: str) -> bool:
        return cap in self.capabilities()

    @property
    def panel_url(self) -> str | None:
        return f"http://{self.env.gateway}/" if self.env.gateway else None

    # --- control de acceso ---------------------------------------------------
    def block(self, mac: str) -> None:
        raise NotSupported(self._why_not())

    def unblock(self, mac: str) -> None:
        raise NotSupported(self._why_not())

    def blocked(self) -> list[str]:
        raise NotSupported(self._why_not())

    def _why_not(self) -> str:
        return (f"Tu router ({self.env.model or self.name}) no ofrece una forma documentada de bloquear aparatos "
                "desde otro programa. Hazlo en su panel o en la app de tu operadora; WifiQuién te guía y "
                "comprueba después si el aparato ha dejado de conectarse.")

    def guide(self, action: str = "bloquear") -> Guide:
        steps = [
            f"Abre el panel del router en el navegador: {self.panel_url or 'la IP de tu router'}.",
            "Entra con el usuario y la contraseña de administrador (vienen en la pegatina si nunca los cambiaste).",
            "Busca un apartado llamado «Filtrado MAC», «Control de acceso», «Lista de acceso» o «Control parental».",
        ]
        if action == "bloquear":
            steps += ["Añade la MAC del aparato a la lista de bloqueados (lista negra) y guarda.",
                      "Vuelve a WifiQuién y pulsa «Ya lo he aplicado»: comprobaré si el aparato deja de aparecer."]
        else:
            steps += ["Quita la MAC de la lista de bloqueados y guarda.",
                      "Vuelve a WifiQuién y pulsa «Ya lo he quitado»."]
        return Guide(f"Cómo {action} un aparato en tu router", steps, self._notes())

    def _notes(self) -> list[str]:
        return [
            "Si tu router es de la operadora, el filtrado puede estar en su app (y no en el panel), o no existir "
            "en tu versión de firmware.",
            "El filtrado MAC es un control sencillo, no una barrera de seguridad: un aparato puede cambiar su MAC. "
            "Si sospechas de un intruso, lo eficaz es cambiar la contraseña del wifi.",
        ]


class ZteAdapter(RouterAdapter):
    name = "ZTE"
    vendor_words = ("zte",)

    def guide(self, action: str = "bloquear") -> Guide:
        g = super().guide(action)
        g.steps[2] = ("En routers ZTE suele estar en «Red» (Network) → «WLAN» → «Control de acceso» / «Filtrado "
                      "MAC» (Access Control List). El nombre exacto cambia según el modelo y el firmware.")
        g.notes.insert(0, "No hay documentación pública del ZTE FXXXX sobre filtrado MAC: puede que tu operadora "
                          "lo haya ocultado. En ese caso, usa la app de la operadora o cambia la contraseña del wifi.")
        return g


class TpLinkAdapter(RouterAdapter):
    name = "TP-Link"
    vendor_words = ("tp-link", "tplink", "mercusys")

    def guide(self, action: str = "bloquear") -> Guide:
        g = super().guide(action)
        g.steps[2] = ("En TP-Link suele estar en «Avanzado» → «Seguridad» → «Control de acceso», o en la app "
                      "Tether/Deco → «Clientes» → «Bloquear».")
        return g


class AsusAdapter(RouterAdapter):
    name = "ASUS"
    vendor_words = ("asus",)

    def guide(self, action: str = "bloquear") -> Guide:
        g = super().guide(action)
        g.steps[2] = ("En ASUS suele estar en «Inalámbrico» → «Filtro MAC inalámbrico», o en la app ASUS Router "
                      "→ «Dispositivos» → «Bloquear acceso a Internet».")
        return g


class HuaweiAdapter(RouterAdapter):
    name = "Huawei"
    vendor_words = ("huawei",)

    def guide(self, action: str = "bloquear") -> Guide:
        g = super().guide(action)
        g.steps[2] = ("En Huawei suele estar en «Más funciones» → «Ajustes de seguridad» → «Filtro MAC», o en la "
                      "app AI Life → «Dispositivos».")
        return g


ADAPTERS: list[type[RouterAdapter]] = [ZteAdapter, TpLinkAdapter, AsusAdapter, HuaweiAdapter]


def adapter_for(env: Environment) -> RouterAdapter:
    for cls in ADAPTERS:
        if cls.matches(env):
            return cls(env)
    return RouterAdapter(env)
