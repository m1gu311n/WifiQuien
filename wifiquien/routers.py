"""Adaptadores de router: qué puede hacer WifiQuién con cada marca, declarado con honestidad.

Cada adaptador declara sus capacidades REALES. Una capacidad solo se declara si existe un
mecanismo estándar o documentado y se ha comprobado que funciona:

- INFO      modelo y fabricante (descripción UPnP estándar);
- STATS     contadores de tráfico total de Internet (UPnP WANCommonInterfaceConfig);
- STATUS    el router responde (ping);
- DISCOVERY lista de clientes del router (ningún adaptador la tiene aún: se usa el escaneo ARP propio);
- ACCESS    bloquear/desbloquear aparatos desde WifiQuién.

ACCESS no la declara ningún adaptador todavía: ni ZTE ni las demás marcas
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
PAUSE, RATE_LIMIT, DNS_FILTER, REMOTE_SCHEDULES = "pausa", "limite_velocidad", "filtro_dns", "horarios_remotos"
DISCONNECT = "desconexion"

# ámbito de un bloqueo: NO son equivalentes. Un filtro MAC del wifi no bloquea el cable (Ethernet).
SCOPE_WIFI, SCOPE_INTERNET, SCOPE_FULL, SCOPE_PAUSE = "wifi", "internet", "red_completa", "pausa"
SCOPE_LABEL = {
    SCOPE_WIFI: "Sin wifi (filtro MAC del router; no afecta al cable)",
    SCOPE_INTERNET: "Sin Internet (sigue en la red local)",
    SCOPE_FULL: "Sin red (ni Internet ni el router/gateway)",
    SCOPE_PAUSE: "Pausa temporal de Internet",
}
# cómo se comprueba que el bloqueo funciona: un aparato sin Internet SIGUE apareciendo en el escaneo local
VERIFY_BY_SCAN = {SCOPE_WIFI, SCOPE_FULL}
BANDS = {"2.4": "Wifi 2,4 GHz", "5": "Wifi 5 GHz", "ethernet": "Cable (Ethernet)", "invitados": "Red de invitados"}
CAPABILITY_LABEL = {
    INFO: "Información del router (modelo y fabricante)",
    STATS: "Consumo total de Internet",
    STATUS: "Estado de la conexión",
    DISCOVERY: "Lista de clientes del router",
    ACCESS: "Bloquear y desbloquear aparatos desde WifiQuién",
    PAUSE: "Pausar Internet de un aparato",
    RATE_LIMIT: "Limitar la velocidad de un aparato",
    DNS_FILTER: "Filtrar dominios (DNS)",
    REMOTE_SCHEDULES: "Horarios que se cumplen aunque WifiQuién esté cerrado",
    DISCONNECT: "Desconexión administrativa (expulsar sin bloquear)",
}
ALL_CAPABILITIES = [INFO, STATS, STATUS, DISCOVERY, ACCESS, PAUSE, RATE_LIMIT, DNS_FILTER, REMOTE_SCHEDULES,
                    DISCONNECT]

# Las cuatro operaciones de control: NO son intercambiables.
OP_WIFI_BLOCK, OP_INTERNET_BLOCK, OP_LAN_BLOCK, OP_DISCONNECT = "bloqueo_wifi", "bloqueo_internet", "bloqueo_lan", \
    "desconexion"
OPERATIONS = {
    OP_WIFI_BLOCK: ("Bloqueo de asociación wifi",
                    "El router rechaza que el aparato se conecte al wifi (filtro MAC). No afecta a un aparato por "
                    "cable y dura hasta que lo quites."),
    OP_INTERNET_BLOCK: ("Bloqueo de acceso a Internet",
                        "El aparato sigue en tu red (impresoras, el móvil…), pero no sale a Internet. Sigue "
                        "apareciendo en el escaneo."),
    OP_LAN_BLOCK: ("Bloqueo de tráfico LAN",
                   "Sin Internet ni acceso al router/gateway. Solo lo hace WifiQuién Gateway (nftables)."),
    OP_DISCONNECT: ("Desconexión administrativa",
                    "El punto de acceso echa al aparato una vez, por su API de administración. NO lo bloquea: "
                    "puede volver a conectarse en segundos. Útil para que coja otra banda o renueve su IP."),
}
OP_SCOPE = {OP_WIFI_BLOCK: SCOPE_WIFI, OP_INTERNET_BLOCK: SCOPE_INTERNET, OP_LAN_BLOCK: SCOPE_FULL}


def operations(adapter) -> list[tuple[str, str, str, bool, str]]:
    """(código, nombre, qué hace, ¿disponible?, cómo / por qué no) para mostrar en la ficha del aparato."""
    out = []
    applied = adapter.scopes() if adapter else set()
    guided = adapter.guided_scopes() if adapter else set()
    for op, (name, what) in OPERATIONS.items():
        if op == OP_DISCONNECT:
            ok = bool(adapter) and adapter.supports(DISCONNECT)
            how = (f"Por la API de {adapter.name}." if ok else
                   "Tu router no tiene una API documentada para expulsar un aparato. Alternativa: reinicia el wifi "
                   "desde su panel o cambia la contraseña.")
        else:
            scope = OP_SCOPE[op]
            ok = scope in applied
            if ok:
                how = f"WifiQuién lo aplica con {adapter.name} y comprueba el resultado."
            elif scope in guided:
                how = "Guiado: lo haces tú en el panel del router y WifiQuién comprueba después si ha funcionado."
            elif op == OP_LAN_BLOCK:
                how = "Necesita WifiQuién Gateway (un equipo Linux entre tus aparatos y el router)."
            else:
                how = "No disponible con tu router. Alternativas: WifiQuién Gateway, OpenWrt o el control parental de su app."
        out.append((op, name, what, ok, how))
    return out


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
    default_scope = SCOPE_WIFI         # lo que hace un filtro MAC típico de router
    tested = True                      # False = implementado según documentación, sin probar en un aparato real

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

    def scopes(self) -> set[str]:
        """Ámbitos que este adaptador puede aplicar de verdad (vacío si solo guía)."""
        return {self.default_scope} if self.supports(ACCESS) else set()

    def guided_scopes(self) -> set[str]:
        """Ámbitos que el usuario puede aplicar a mano en el panel siguiendo la guía."""
        return {SCOPE_WIFI}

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

    def disconnect(self, mac: str) -> None:
        raise NotSupported("Tu router no ofrece una forma documentada de expulsar un aparato desde otro programa.")

    def clients(self) -> list[dict]:
        """Clientes conectados según el propio router: [{"mac":…, "ip":…, "name":…, "band":…}]."""
        raise NotSupported("Tu router no ofrece una lista de clientes documentada: WifiQuién usa su propio escaneo.")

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
            "El filtro MAC del wifi NO bloquea el cable: un aparato conectado por Ethernet seguirá teniendo red. "
            "Algunos routers aplican el filtro solo a una banda (2,4 o 5 GHz) o no a la red de invitados: "
            "revisa ambas.",
        ]


class ZteAdapter(RouterAdapter):
    name = "ZTE"
    vendor_words = ("zte",)

    def guide(self, action: str = "bloquear") -> Guide:
        g = super().guide(action)
        g.steps[2] = ("En routers ZTE suele estar en «Red» (Network) → «WLAN» → «Control de acceso» / «Filtrado "
                      "MAC» (Access Control List). El nombre exacto cambia según el modelo y el firmware.")
        g.notes.insert(0, "No hay documentación pública de los ZTE de operadora sobre filtrado MAC: puede que tu operadora "
                          "lo haya ocultado. En ese caso, usa la app de la operadora o cambia la contraseña del wifi.")
        if "6640" in (self.env.model or ""):
            g.notes[:0] = [
                "ZTE F6640: su ficha técnica oficial incluye filtrado por MAC, pero ZTE no publica ninguna API "
                "(ni TR-064 ni otra) para manejarlo desde otro programa. Por eso WifiQuién no se conecta a su "
                "panel: te guía y comprueba el resultado. Ver docs/ZTE_F6640.md.",
                "Las versiones de operadora (por ejemplo, la F6640P de algunas marcas de MasOrange o la de Digi) "
                "pueden traer menús recortados; si no ves el filtrado, búscalo en la app de tu operadora.",
            ]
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


class GatewayAdapter(RouterAdapter):
    """Control real a través de WifiQuién Gateway (un Linux que hace de router; ver wifiquien_gateway/).

    Solo funciona para los aparatos cuyo tráfico pasa por el gateway. La verificación se hace leyendo las
    reglas que el gateway tiene realmente cargadas en el sistema (nftables), no por el escaneo: un aparato
    sin Internet sigue apareciendo en la red local.
    """
    name = "WifiQuién Gateway"
    default_scope = SCOPE_INTERNET

    def __init__(self, env: Environment, client, status: dict | None = None):
        super().__init__(env)
        self.client = client
        self.status = status

    @classmethod
    def matches(cls, env: Environment) -> bool:
        return False                    # se elige en el perfil de la red, no por fabricante

    def capabilities(self) -> set[str]:
        caps = super().capabilities()
        if self.status is not None and not self.status.get("problems"):
            caps |= {ACCESS, PAUSE, RATE_LIMIT, REMOTE_SCHEDULES}
            if self.status.get("dns_enabled"):
                caps.add(DNS_FILTER)
        return caps

    def scopes(self) -> set[str]:
        return {SCOPE_INTERNET, SCOPE_FULL, SCOPE_PAUSE} if self.supports(ACCESS) else set()

    def guided_scopes(self) -> set[str]:
        return set()

    def block(self, mac: str, scope: str = SCOPE_INTERNET, minutes: int | None = None, name: str = "") -> None:
        r = self.client.block(mac, scope, minutes, name)
        if not r.get("applied_ok"):
            raise RuntimeError(r.get("detail") or "el gateway no pudo aplicar la regla")

    def unblock(self, mac: str) -> None:
        r = self.client.unblock(mac)
        if not r.get("applied_ok"):
            raise RuntimeError(r.get("detail") or "el gateway no pudo quitar la regla")

    def blocked(self) -> list[str]:
        applied = self.client.rules().get("applied", {})
        return [m for m, scopes in applied.items() if set(scopes) & {SCOPE_INTERNET, SCOPE_FULL, SCOPE_PAUSE}]

    def verify(self, mac: str) -> bool:
        return bool(self.client.verify(mac).get("verified"))

    def guide(self, action: str = "bloquear") -> Guide:
        return Guide("WifiQuién Gateway", ["El gateway aplica la regla directamente; no hay que hacer nada a mano."],
                     ["Solo afecta a los aparatos cuyo tráfico pasa por el gateway.",
                      "Si el gateway no está disponible, las reglas guardadas en él siguen aplicándose."])


class OpenWrtAdapter(RouterAdapter):
    """OpenWrt mediante su API documentada ubus/rpcd por HTTP (JSON-RPC en /ubus).

    Documentación: https://openwrt.org/docs/techref/ubus y https://openwrt.org/docs/techref/rpcd.
    Bloqueo de Internet = regla de cortafuegos (uci firewall, tipo «rule») con src_mac y destino wan,
    aplicada con `uci apply` con reversión automática + `uci confirm` (si algo falla, el router vuelve solo
    a la configuración anterior). Requiere el paquete rpcd/uhttpd-mod-ubus y un usuario con permisos de uci.
    NO PROBADO en un router real: se marca como experimental en la interfaz.
    """
    name = "OpenWrt (experimental)"
    vendor_words = ("openwrt",)
    default_scope = SCOPE_INTERNET
    tested = False
    NULL_SESSION = "0" * 32
    PREFIX = "wifiquien_"

    def __init__(self, env: Environment, username: str = "", password: str = "", post=None):
        super().__init__(env)
        self.username, self.password = username, password
        self._post = post or self._http_post
        self.session = None
        self._id = 0

    def capabilities(self) -> set[str]:
        caps = super().capabilities()
        if self.username and self.password:
            caps |= {ACCESS, PAUSE, DISCONNECT, DISCOVERY}
        return caps

    def scopes(self) -> set[str]:
        return {SCOPE_INTERNET, SCOPE_PAUSE} if self.supports(ACCESS) else set()

    def _hostapd_objects(self) -> list[str]:
        """Interfaces wifi publicadas por hostapd en ubus (hostapd.wlan0, hostapd.phy1-ap0…)."""
        self._ensure()
        self._id += 1
        reply = self._post({"jsonrpc": "2.0", "id": self._id, "method": "list",
                            "params": [self.session, "hostapd.*"]})
        if "error" in reply:
            raise RuntimeError(f"ubus: {reply['error'].get('message', reply['error'])}")
        return sorted((reply.get("result") or {}).keys())

    def disconnect(self, mac: str) -> None:
        """`hostapd.<iface> del_client` (documentado en el ubus de hostapd): una desconexión, sin bloqueo
        (ban_time 0)."""
        objs = self._hostapd_objects()
        if not objs:
            raise RuntimeError("OpenWrt no publica interfaces wifi de hostapd en ubus (¿falta permiso de ACL?).")
        for obj in objs:
            self._call(obj, "del_client", {"addr": mac.lower(), "reason": 5, "deauth": False, "ban_time": 0})

    def clients(self) -> list[dict]:
        out = []
        for obj in self._hostapd_objects():
            for mac in (self._call(obj, "get_clients", {}).get("clients") or {}):
                out.append({"mac": mac.upper(), "ip": None, "name": None, "band": obj.split(".", 1)[-1]})
        return out

    def _http_post(self, payload: dict) -> dict:
        import json
        import urllib.request

        req = urllib.request.Request(f"http://{self.env.gateway}/ubus", data=json.dumps(payload).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=8) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def _call(self, obj: str, method: str, args: dict, session: str | None = None):
        self._id += 1
        reply = self._post({"jsonrpc": "2.0", "id": self._id, "method": "call",
                            "params": [session or self.session or self.NULL_SESSION, obj, method, args]})
        if "error" in reply:
            raise RuntimeError(f"ubus: {reply['error'].get('message', reply['error'])}")
        result = reply.get("result") or []
        if not result or result[0] != 0:
            raise RuntimeError(f"ubus {obj}.{method} devolvió el código {result[0] if result else '?'}")
        return result[1] if len(result) > 1 else {}

    def login(self) -> None:
        r = self._call("session", "login", {"username": self.username, "password": self.password},
                       self.NULL_SESSION)
        self.session = r.get("ubus_rpc_session")
        if not self.session:
            raise RuntimeError("OpenWrt no ha devuelto sesión: revisa usuario y contraseña.")

    def _ensure(self):
        if not self.session:
            self.login()

    def _rule_name(self, mac: str) -> str:
        return self.PREFIX + mac.replace(":", "").lower()

    def _commit(self) -> None:
        self._call("uci", "apply", {"rollback": True, "timeout": 30})
        self._call("uci", "confirm", {})

    def block(self, mac: str, scope: str = SCOPE_INTERNET) -> None:
        self._ensure()
        if mac.upper() in {m.upper() for m in self.blocked()}:
            return
        self._call("uci", "add", {"config": "firewall", "type": "rule", "values": {
            "name": self._rule_name(mac), "src": "lan", "dest": "wan", "src_mac": mac.upper(), "target": "REJECT",
            "proto": "all"}})
        self._commit()

    def _sections(self) -> dict:
        self._ensure()
        return self._call("uci", "get", {"config": "firewall", "type": "rule"}).get("values", {})

    def unblock(self, mac: str) -> None:
        name = self._rule_name(mac)
        found = [sid for sid, sec in self._sections().items() if sec.get("name") == name]
        for sid in found:
            self._call("uci", "delete", {"config": "firewall", "section": sid})
        if found:
            self._commit()

    def blocked(self) -> list[str]:
        return [sec.get("src_mac", "").upper() for sec in self._sections().values()
                if str(sec.get("name", "")).startswith(self.PREFIX) and sec.get("src_mac")]

    def verify(self, mac: str) -> bool:
        return mac.upper() in self.blocked()


ADAPTERS: list[type[RouterAdapter]] = [ZteAdapter, TpLinkAdapter, AsusAdapter, HuaweiAdapter]


def adapter_for(env: Environment) -> RouterAdapter:
    for cls in ADAPTERS:
        if cls.matches(env):
            return cls(env)
    return RouterAdapter(env)
