"""Cliente de la API de WifiQuién Gateway (ver wifiquien_gateway/). Solo urllib, con token.

El token se guarda cifrado con DPAPI en Windows (secret.py). La conexión es HTTP en la red local: no
expongas el gateway a Internet.
"""

from __future__ import annotations

import ipaddress
import json
import urllib.error
import urllib.request
from urllib.parse import urlparse

from wifiquien import __version__


class GatewayError(Exception):
    pass


def validate_url(url: str) -> str:
    """Solo http(s) a una dirección privada o a localhost (el gateway vive en la red local)."""
    u = urlparse((url or "").strip())
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ValueError("Escribe la dirección completa, por ejemplo http://192.168.1.2:8787")
    try:
        ip = ipaddress.ip_address(u.hostname)
        if not (ip.is_private or ip.is_loopback or ip.is_link_local):
            raise ValueError("El gateway debe estar en tu red local (IP privada).")
    except ValueError as exc:
        if "red local" in str(exc):
            raise
        if not (u.hostname.endswith(".local") or u.hostname.endswith(".lan") or u.hostname == "localhost"):
            raise ValueError("Usa la IP privada del gateway o un nombre .local/.lan.") from None
    return f"{u.scheme}://{u.netloc}"


class GatewayClient:
    def __init__(self, url: str, token: str, timeout: float = 6.0, opener=None):
        self.base = validate_url(url)
        self.token = token.strip()
        self.timeout = timeout
        self._open = opener or urllib.request.urlopen

    def _req(self, method: str, path: str, body: dict | None = None) -> dict:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(f"{self.base}/api/v1{path}", data=data, method=method, headers={
            "Authorization": f"Bearer {self.token}", "Content-Type": "application/json",
            "User-Agent": f"WifiQuien/{__version__}"})
        try:
            with self._open(req, timeout=self.timeout) as resp:
                return json.loads(resp.read().decode("utf-8") or "{}")
        except urllib.error.HTTPError as exc:
            try:
                msg = json.loads(exc.read().decode("utf-8")).get("error", str(exc))
            except Exception:  # noqa: BLE001
                msg = str(exc)
            finally:
                exc.close()
            if exc.code == 401:
                msg = "El gateway rechaza el token. Cópialo de nuevo («wifiquien-gateway token»)."
            raise GatewayError(msg) from None
        except (urllib.error.URLError, OSError, TimeoutError) as exc:
            raise GatewayError(f"No se puede contactar con el gateway en {self.base}: {exc}") from None

    def status(self) -> dict:
        return self._req("GET", "/status")

    def rules(self) -> dict:
        return self._req("GET", "/rules")

    def block(self, mac: str, scope: str, minutes: int | None = None, name: str = "") -> dict:
        body = {"mac": mac, "scope": scope, "name": name}
        if minutes:
            body["minutes"] = int(minutes)
        return self._req("POST", "/block", body)

    def unblock(self, mac: str) -> dict:
        return self._req("POST", "/unblock", {"mac": mac})

    def limit(self, mac: str, kbit: int | None, name: str = "") -> dict:
        return self._req("POST", "/limit", {"mac": mac, "kbit": kbit, "name": name})

    def set_dns(self, domains: list[str]) -> dict:
        return self._req("PUT", "/dns", {"domains": domains})

    def add_schedule(self, mac: str, scope: str, start: str, end: str, days: str = "", date_from=None,
                     date_to=None, name: str = "") -> dict:
        return self._req("POST", "/schedules", {"mac": mac, "scope": scope, "start": start, "end": end,
                                                "days": days, "date_from": date_from, "date_to": date_to,
                                                "name": name})

    def delete_schedule(self, sid: int) -> dict:
        return self._req("DELETE", f"/schedules/{int(sid)}")

    def usage(self) -> dict:
        return self._req("GET", "/usage")

    def verify(self, mac: str) -> dict:
        return self._req("GET", f"/verify/{mac}")
