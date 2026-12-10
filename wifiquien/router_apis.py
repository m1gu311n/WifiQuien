"""Adaptadores para routers con API documentada: Fritz!Box (TR-064), MikroTik (RouterOS REST) y UniFi.

Todos están hechos siguiendo la documentación publicada por cada fabricante y probados con respuestas
simuladas. NINGUNO se ha probado aún en un aparato real: la interfaz los marca como experimentales.
Las contraseñas se guardan cifradas (DPAPI) y nunca se escriben en registros.

- Fritz!Box: servicio TR-064 `X_AVM-DE_HostFilter` (AVM). `DisallowWANAccessByIP` corta o devuelve Internet a
  un aparato por su IP (la IP se obtiene de la MAC con el servicio `Hosts`, `GetSpecificHostEntry`).
  Ámbito: sin Internet. Autenticación HTTP Digest con un usuario del Fritz!Box.
- MikroTik (RouterOS 7.1 o superior): API REST (`/rest`). Bloqueo = regla en `/ip/firewall/filter`, cadena
  `forward`, `src-mac-address`, acción `drop`, comentario `wifiquien:<MAC>`. Ámbito: sin Internet.
- UniFi Network: API de la controladora (`/api/s/<sitio>/cmd/stamgr` con `block-sta` / `unblock-sta`). Ámbito:
  sin wifi (el cliente no puede asociarse a los puntos de acceso UniFi; no afecta a un cable).
"""

from __future__ import annotations

import base64
import json
import re
import ssl
import urllib.error
import urllib.request
from xml.etree import ElementTree as ET

from wifiquien.routers import (
    ACCESS, DISCONNECT, DISCOVERY, PAUSE, SCOPE_INTERNET, SCOPE_PAUSE, SCOPE_WIFI, Environment, Guide, RouterAdapter,
)


def _norm(mac: str) -> str:
    return (mac or "").strip().upper().replace("-", ":")


class _CandidatesMixin:
    """Routers que no listan sus bloqueos: se comprueban los aparatos con regla en WifiQuién."""
    candidates: set[str]

    def blocked(self) -> list[str]:
        return [m for m in sorted(self.candidates) if self.is_blocked(m)]

    def is_blocked(self, mac: str) -> bool:  # pragma: no cover - lo implementa cada adaptador
        raise NotImplementedError


# =========================================================================== Fritz!Box (TR-064)
HOSTFILTER = "urn:dslforum-org:service:X_AVM-DE_HostFilter:1"
HOSTS = "urn:dslforum-org:service:Hosts:1"
CONTROL = {HOSTFILTER: "/upnp/control/x_hostfilter", HOSTS: "/upnp/control/hosts"}


def soap_envelope(service: str, action: str, args: dict) -> bytes:
    from xml.sax.saxutils import escape

    inner = "".join(f"<{k}>{escape(str(v))}</{k}>" for k, v in args.items())
    return (f'<?xml version="1.0" encoding="utf-8"?>'
            f'<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
            f's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>'
            f'<u:{action} xmlns:u="{service}">{inner}</u:{action}></s:Body></s:Envelope>').encode("utf-8")


def soap_result(xml_text: str) -> dict[str, str]:
    """Valores de la respuesta SOAP ({NewX: valor}). Lanza RuntimeError si es un fallo SOAP."""
    root = ET.fromstring(xml_text)
    fault = root.find(".//{http://schemas.xmlsoap.org/soap/envelope/}Fault")
    if fault is not None:
        code = fault.find(".//{urn:dslforum-org:control-1-0}errorDescription")
        raise RuntimeError(f"Fritz!Box: {code.text if code is not None else 'error SOAP'}")
    body = root.find("{http://schemas.xmlsoap.org/soap/envelope/}Body")
    out = {}
    if body is not None and len(body):
        for child in body[0]:
            out[child.tag.split("}")[-1]] = (child.text or "").strip()
    return out


class FritzBoxAdapter(_CandidatesMixin, RouterAdapter):
    name = "Fritz!Box (experimental)"
    vendor_words = ("fritz", "avm")
    default_scope = SCOPE_INTERNET
    tested = False

    def __init__(self, env: Environment, username: str = "", password: str = "", port: int = 49000, post=None):
        super().__init__(env)
        self.username, self.password, self.port = username, password, port
        self._post = post or self._http_post
        self.candidates: set[str] = set()

    def capabilities(self) -> set[str]:
        caps = super().capabilities()
        if self.password:
            caps |= {ACCESS, PAUSE}
        return caps

    def scopes(self) -> set[str]:
        return {SCOPE_INTERNET, SCOPE_PAUSE} if self.supports(ACCESS) else set()

    def _http_post(self, url: str, body: bytes, soap_action: str) -> str:
        mgr = urllib.request.HTTPPasswordMgrWithDefaultRealm()
        mgr.add_password(None, url, self.username, self.password)
        opener = urllib.request.build_opener(urllib.request.HTTPDigestAuthHandler(mgr))
        req = urllib.request.Request(url, data=body, method="POST", headers={
            "Content-Type": 'text/xml; charset="utf-8"', "SOAPAction": soap_action})
        try:
            with opener.open(req, timeout=8) as resp:
                return resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            text = exc.read().decode("utf-8", "replace")
            exc.close()
            if exc.code == 401:
                raise RuntimeError("El Fritz!Box rechaza el usuario o la contraseña.") from None
            return text   # los fallos SOAP llegan con código 500 y se interpretan después

    def call(self, service: str, action: str, **args) -> dict[str, str]:
        url = f"http://{self.env.gateway}:{self.port}{CONTROL[service]}"
        return soap_result(self._post(url, soap_envelope(service, action, args), f"{service}#{action}"))

    def ip_for(self, mac: str) -> str:
        r = self.call(HOSTS, "GetSpecificHostEntry", NewMACAddress=_norm(mac))
        ip = r.get("NewIPAddress", "")
        if not ip:
            raise RuntimeError("El Fritz!Box no conoce la IP de ese aparato (¿está conectado?).")
        return ip

    def block(self, mac: str, scope: str = SCOPE_INTERNET) -> None:
        self.call(HOSTFILTER, "DisallowWANAccessByIP", NewIPv4Address=self.ip_for(mac), NewDisallow=1)
        self.candidates.add(_norm(mac))

    def unblock(self, mac: str) -> None:
        self.call(HOSTFILTER, "DisallowWANAccessByIP", NewIPv4Address=self.ip_for(mac), NewDisallow=0)

    def is_blocked(self, mac: str) -> bool:
        try:
            r = self.call(HOSTFILTER, "GetWANAccessByIP", NewIPv4Address=self.ip_for(mac))
        except RuntimeError:
            return False
        return r.get("NewDisallow") == "1" or r.get("NewWANAccess") == "denied"

    def guide(self, action: str = "bloquear") -> Guide:
        return Guide("Fritz!Box", ["WifiQuién usa la interfaz TR-064 del Fritz!Box."], [
            "Activa en el Fritz!Box: Red doméstica → Red → Configuración de red → «Permitir acceso para "
            "aplicaciones» (TR-064).",
            "Crea un usuario propio para WifiQuién con permiso de configuración.",
            "El corte va por la IP que tiene el aparato en ese momento; el Fritz!Box lo asocia al aparato.",
        ])


# =========================================================================== MikroTik (RouterOS REST)
class MikroTikAdapter(RouterAdapter):
    name = "MikroTik (experimental)"
    vendor_words = ("mikrotik", "routeros")
    default_scope = SCOPE_INTERNET
    tested = False
    COMMENT = "wifiquien:"

    def __init__(self, env: Environment, username: str = "", password: str = "", https: bool = True,
                 insecure_tls: bool = False, request=None):
        super().__init__(env)
        self.username, self.password, self.https, self.insecure_tls = username, password, https, insecure_tls
        self._request = request or self._http

    def capabilities(self) -> set[str]:
        caps = super().capabilities()
        if self.username and self.password:
            caps |= {ACCESS, PAUSE}
        return caps

    def scopes(self) -> set[str]:
        return {SCOPE_INTERNET, SCOPE_PAUSE} if self.supports(ACCESS) else set()

    def _http(self, method: str, path: str, body: dict | None = None):
        url = f"{'https' if self.https else 'http'}://{self.env.gateway}/rest{path}"
        auth = base64.b64encode(f"{self.username}:{self.password}".encode()).decode()
        req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Authorization": f"Basic {auth}", "Content-Type": "application/json"})
        ctx = None
        if self.https and self.insecure_tls:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
        try:
            with urllib.request.urlopen(req, timeout=8, context=ctx) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as exc:
            msg = exc.read().decode("utf-8", "replace")
            exc.close()
            if exc.code == 401:
                raise RuntimeError("MikroTik rechaza el usuario o la contraseña.") from None
            raise RuntimeError(f"MikroTik devolvió {exc.code}: {msg[:200]}") from None

    def _rules(self) -> list[dict]:
        rows = self._request("GET", "/ip/firewall/filter") or []
        return [r for r in rows if str(r.get("comment", "")).startswith(self.COMMENT)]

    def block(self, mac: str, scope: str = SCOPE_INTERNET) -> None:
        mac = _norm(mac)
        if mac in self.blocked():
            return
        self._request("PUT", "/ip/firewall/filter", {"chain": "forward", "src-mac-address": mac, "action": "drop",
                                                      "comment": self.COMMENT + mac})

    def unblock(self, mac: str) -> None:
        mac = _norm(mac)
        for r in self._rules():
            if _norm(r.get("src-mac-address", "")) == mac:
                self._request("DELETE", f"/ip/firewall/filter/{r['.id']}")

    def blocked(self) -> list[str]:
        return [_norm(r.get("src-mac-address", "")) for r in self._rules()
                if r.get("action") == "drop" and str(r.get("disabled", "false")) == "false"]

    def guide(self, action: str = "bloquear") -> Guide:
        return Guide("MikroTik", ["WifiQuién crea reglas en IP → Firewall → Filter (cadena forward)."], [
            "Necesita RouterOS 7.1 o superior con el servicio www-ssl (o www) activo.",
            "Usa un usuario propio con permisos read, write y rest-api.",
            "La regla se añade al final: si tienes una regla que acepta todo el tráfico de la LAN antes, muévela o "
            "la de WifiQuién no tendrá efecto. WifiQuién comprueba que la regla existe, no su posición.",
        ])


# =========================================================================== UniFi Network
class UniFiAdapter(RouterAdapter):
    name = "UniFi (experimental)"
    vendor_words = ("ubiquiti", "unifi")
    default_scope = SCOPE_WIFI
    tested = False

    def __init__(self, env: Environment, url: str = "", username: str = "", password: str = "", site: str = "default",
                 unifi_os: bool = True, insecure_tls: bool = False, request=None):
        super().__init__(env)
        self.url = (url or f"https://{env.gateway}").rstrip("/")
        self.username, self.password = username, password
        self.site = re.sub(r"[^A-Za-z0-9_-]", "", site or "default") or "default"
        self.unifi_os, self.insecure_tls = unifi_os, insecure_tls
        self._request = request or self._http
        self._cookies: dict[str, str] = {}
        self._csrf = ""
        self._logged = False

    def capabilities(self) -> set[str]:
        caps = super().capabilities()
        if self.username and self.password:
            caps |= {ACCESS, DISCONNECT, DISCOVERY}
        return caps

    def scopes(self) -> set[str]:
        return {SCOPE_WIFI} if self.supports(ACCESS) else set()

    @property
    def _prefix(self) -> str:
        return "/proxy/network" if self.unifi_os else ""

    def _http(self, method: str, path: str, body: dict | None = None):
        headers = {"Content-Type": "application/json"}
        if self._cookies:
            headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in self._cookies.items())
        if self._csrf:
            headers["X-CSRF-Token"] = self._csrf
        req = urllib.request.Request(self.url + path, method=method, headers=headers,
                                     data=json.dumps(body).encode() if body is not None else None)
        ctx = None
        if self.insecure_tls:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
        try:
            with urllib.request.urlopen(req, timeout=8, context=ctx) as resp:
                for h in resp.headers.get_all("Set-Cookie") or []:
                    k, _, rest = h.partition("=")
                    self._cookies[k.strip()] = rest.split(";")[0]
                self._csrf = resp.headers.get("X-CSRF-Token") or self._csrf
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            exc.close()
            if exc.code in (401, 403):
                raise RuntimeError("UniFi rechaza el usuario o la contraseña.") from None
            raise RuntimeError(f"UniFi devolvió {exc.code}") from None

    def login(self) -> None:
        path = "/api/auth/login" if self.unifi_os else "/api/login"
        self._request("POST", path, {"username": self.username, "password": self.password})
        self._logged = True

    def _cmd(self, cmd: str, mac: str) -> None:
        if not self._logged:
            self.login()
        r = self._request("POST", f"{self._prefix}/api/s/{self.site}/cmd/stamgr", {"cmd": cmd, "mac": mac.lower()})
        if isinstance(r, dict) and r.get("meta", {}).get("rc") not in (None, "ok"):
            raise RuntimeError(f"UniFi: {r['meta'].get('msg', 'error')}")

    def block(self, mac: str, scope: str = SCOPE_WIFI) -> None:
        self._cmd("block-sta", mac)

    def unblock(self, mac: str) -> None:
        self._cmd("unblock-sta", mac)

    def disconnect(self, mac: str) -> None:
        """`kick-sta`: la controladora desconecta al cliente una vez; puede volver a conectarse."""
        self._cmd("kick-sta", mac)

    def clients(self) -> list[dict]:
        if not self._logged:
            self.login()
        r = self._request("GET", f"{self._prefix}/api/s/{self.site}/stat/sta") or {}
        return [{"mac": _norm(c["mac"]), "ip": c.get("ip"), "name": c.get("hostname") or c.get("name"),
                 "band": c.get("radio")} for c in r.get("data", []) if c.get("mac")]

    def blocked(self) -> list[str]:
        if not self._logged:
            self.login()
        r = self._request("GET", f"{self._prefix}/api/s/{self.site}/rest/user") or {}
        return [_norm(u["mac"]) for u in r.get("data", []) if u.get("blocked") and u.get("mac")]

    def guide(self, action: str = "bloquear") -> Guide:
        return Guide("UniFi", ["WifiQuién usa la API de la controladora UniFi Network."], [
            "Usa una cuenta local de la controladora (no la de ui.com) con permisos de administración del sitio.",
            "El bloqueo de UniFi impide que el aparato se conecte a los puntos de acceso UniFi. Un aparato por "
            "cable no queda bloqueado.",
            "Si la controladora usa un certificado propio, marca «certificado propio» sabiendo que no se verifica "
            "su identidad (solo en tu red local).",
        ])


BACKENDS = {"fritzbox": FritzBoxAdapter, "mikrotik": MikroTikAdapter, "unifi": UniFiAdapter}
