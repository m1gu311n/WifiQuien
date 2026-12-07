"""API HTTP del gateway (JSON, con token). Sin dependencias externas.

Todas las rutas exigen la cabecera `Authorization: Bearer <token>`. El token se genera al inicializar y se
guarda en el directorio de estado (permisos 600). La API no usa TLS: escúchala solo en la red local
(nunca la abras hacia Internet en el router).

Rutas (prefijo /api/v1):
  GET  /status                 estado del gateway, backend y problemas detectados
  GET  /rules                  reglas guardadas, horarios, filtro DNS y lo que hay aplicado ahora
  POST /block      {mac, scope, minutes?, name?}
  POST /unblock    {mac}
  POST /limit      {mac, kbit|null, name?}
  PUT  /dns        {domains: [...]}
  POST /schedules  {mac, scope, start, end, days?, date_from?, date_to?, name?}
  DELETE /schedules/<id>
  GET  /verify/<mac>           ¿está realmente cargada la regla en el sistema? (lee la tabla de nftables)
  GET  /usage                  bytes subidos y bajados por aparato desde que arrancó el gateway

Sin token: GET / (panel web para el móvil) y GET /panel.js. No contienen datos.
"""

from __future__ import annotations

import hmac
import json
import logging
import secrets
import threading
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from wifiquien_gateway import __version__
from wifiquien_gateway.backends import Backend
from wifiquien_gateway.state import State, norm_mac

log = logging.getLogger("wifiquien_gateway")
MAX_BODY = 1_000_000


def load_or_create_token(state_dir: Path) -> str:
    p = Path(state_dir) / "token"
    if p.exists():
        return p.read_text(encoding="utf-8").strip()
    p.parent.mkdir(parents=True, exist_ok=True)
    tok = secrets.token_urlsafe(32)
    p.write_text(tok, encoding="utf-8")
    try:
        p.chmod(0o600)
    except OSError:
        pass
    return tok


class Gateway:
    """Núcleo: estado + backend + bucle que reaplica horarios y caducidades."""

    def __init__(self, state: State, backend: Backend, clock=datetime.now):
        self.state = state
        self.backend = backend
        self.clock = clock
        self.last_apply = None
        self.last_result = None
        self._last_effective = None
        self._stop = threading.Event()
        self.accounting_problem = ""

    def reconcile(self, force: bool = False):
        now = self.clock()
        self.state.expire(now)
        eff = self.state.effective(now)
        snapshot = (json.dumps(eff, sort_keys=True), tuple(self.state.dns_blocklist))
        if not force and snapshot == self._last_effective and self._drifted(eff):
            log.warning("Las reglas cargadas no coinciden con las guardadas (¿alguien las borró?): se reaplican.")
            force = True
        if force or snapshot != self._last_effective:
            self.last_result = self.backend.apply(eff, self.state.dns_blocklist)
            self.last_apply = now.isoformat(timespec="seconds")
            if self.last_result.ok:
                self._last_effective = snapshot
            else:
                log.error("No se pudieron aplicar las reglas: %s", self.last_result.detail)
        return self.last_result

    def _drifted(self, eff: dict) -> bool:
        """¿Falta en el sistema alguna regla de bloqueo que debería estar cargada?"""
        try:
            applied = self.backend.applied()
        except Exception:  # noqa: BLE001
            return False
        for mac, r in eff.items():
            scope = r.get("scope")
            if scope and scope not in applied.get(mac, set()):
                return True
            if r.get("rate_kbit") and not scope and "marca" not in applied.get(mac, set()):
                return True
        return False

    def loop(self, every: float = 30.0) -> None:
        while not self._stop.wait(every):
            try:
                self.reconcile()
            except Exception:  # noqa: BLE001
                log.exception("fallo al reaplicar reglas")

    def stop(self) -> None:
        self._stop.set()


def make_handler(gw: Gateway, token: str):
    class Handler(BaseHTTPRequestHandler):
        server_version = f"WifiQuienGateway/{__version__}"

        def log_message(self, fmt, *args):  # sin registrar cabeceras (podrían llevar el token)
            log.info("%s %s", self.address_string(), fmt % args)

        def _send(self, code: int, obj) -> None:
            data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _auth(self) -> bool:
            h = self.headers.get("Authorization", "")
            ok = h.startswith("Bearer ") and hmac.compare_digest(h[7:].strip().encode(), token.encode())
            if not ok:
                self._send(401, {"error": "token no válido"})
            return ok

        def _body(self) -> dict:
            n = int(self.headers.get("Content-Length") or 0)
            if n > MAX_BODY:
                raise ValueError("petición demasiado grande")
            raw = self.rfile.read(n) if n else b"{}"
            data = json.loads(raw.decode("utf-8") or "{}")
            if not isinstance(data, dict):
                raise ValueError("se esperaba un objeto JSON")
            return data

        def _static(self) -> bool:
            from wifiquien_gateway import panel

            path = self.path.split("?")[0]
            if path in ("/", "/panel"):
                body, ctype = panel.HTML, "text/html; charset=utf-8"
            elif path == "/panel.js":
                body, ctype = panel.JS, "application/javascript; charset=utf-8"
            else:
                return False
            data = body.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)
            return True

        def _route(self, method: str) -> None:
            if method == "GET" and self._static():
                return
            if not self._auth():
                return
            path = self.path.split("?")[0].rstrip("/")
            if not path.startswith("/api/v1"):
                self._send(404, {"error": "ruta desconocida"})
                return
            path = path[len("/api/v1"):]
            try:
                self._send(200, self._dispatch(method, path))
            except PermissionError as exc:
                self._send(403, {"error": str(exc)})
            except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
                self._send(400, {"error": str(exc)})
            except LookupError as exc:
                self._send(404, {"error": str(exc)})

        def _dispatch(self, method: str, path: str):
            st = gw.state
            if method == "GET" and path == "/status":
                return {"version": __version__, "backend": gw.backend.name, "problems": gw.backend.check(),
                        "last_apply": gw.last_apply,
                        "last_result": gw.last_result.detail if gw.last_result else None,
                        "last_ok": gw.last_result.ok if gw.last_result else None,
                        "rules": len(st.rules), "schedules": len(st.schedules),
                        "dns_domains": len(st.dns_blocklist), "dns_enabled": bool(gw.backend.cfg.dnsmasq_file),
                        "accounting": bool(gw.backend.cfg.lan_if) and not gw.accounting_problem,
                        "accounting_problem": gw.accounting_problem}
            if method == "GET" and path == "/usage":
                devices = gw.backend.usage()
                note = gw.accounting_problem or ("" if devices else "Aún no ha pasado tráfico por el gateway.")
                return {"at": gw.clock().isoformat(timespec="seconds"), "devices": devices, "note": note}
            if method == "GET" and path == "/rules":
                applied = {k: sorted(v) for k, v in gw.backend.applied().items()}
                return {"rules": [vars(r) for r in st.rules.values()],
                        "schedules": [vars(s) for s in st.schedules], "dns_blocklist": st.dns_blocklist,
                        "effective": st.effective(gw.clock()), "applied": applied}
            if method == "POST" and path == "/block":
                b = self._body()
                until = None
                if b.get("minutes"):
                    mins = int(b["minutes"])
                    if not 1 <= mins <= 60 * 24 * 30:
                        raise ValueError("los minutos van de 1 a 43 200")
                    until = (gw.clock() + timedelta(minutes=mins)).isoformat(timespec="seconds")
                r = st.set_block(b["mac"], b.get("scope", "internet"), until, b.get("name", ""))
                res = gw.reconcile()
                return {"rule": vars(r), "applied_ok": res.ok, "detail": res.detail}
            if method == "POST" and path == "/unblock":
                b = self._body()
                removed = st.clear_block(b["mac"])
                res = gw.reconcile()
                return {"removed": removed, "applied_ok": res.ok, "detail": res.detail}
            if method == "POST" and path == "/limit":
                b = self._body()
                st.set_limit(b["mac"], b.get("kbit"), b.get("name", ""))
                res = gw.reconcile()
                return {"applied_ok": res.ok, "detail": res.detail}
            if method == "PUT" and path == "/dns":
                b = self._body()
                domains = st.set_dns_blocklist(list(b.get("domains", [])))
                res = gw.reconcile()
                return {"domains": len(domains), "applied_ok": res.ok, "detail": res.detail,
                        "dns_enabled": bool(gw.backend.cfg.dnsmasq_file)}
            if method == "POST" and path == "/schedules":
                b = self._body()
                s = st.add_schedule(b["mac"], b.get("scope", "internet"), b["start"], b["end"], b.get("days", ""),
                                    b.get("date_from"), b.get("date_to"), b.get("name", ""))
                res = gw.reconcile()
                return {"schedule": vars(s), "applied_ok": res.ok}
            if method == "DELETE" and path.startswith("/schedules/"):
                if not st.delete_schedule(int(path.rsplit("/", 1)[1])):
                    raise LookupError("no existe ese horario")
                gw.reconcile()
                return {"deleted": True}
            if method == "GET" and path.startswith("/verify/"):
                mac = norm_mac(path.rsplit("/", 1)[1])
                applied = gw.backend.applied().get(mac, set())
                want = st.effective(gw.clock()).get(mac, {})
                return {"mac": mac, "expected_scope": want.get("scope"), "applied": sorted(applied),
                        "verified": bool(want.get("scope")) and want.get("scope") in applied}
            raise LookupError("ruta desconocida")

        def do_GET(self):  # noqa: N802
            self._route("GET")

        def do_POST(self):  # noqa: N802
            self._route("POST")

        def do_PUT(self):  # noqa: N802
            self._route("PUT")

        def do_DELETE(self):  # noqa: N802
            self._route("DELETE")

    return Handler


def serve(gw: Gateway, token: str, host: str, port: int) -> ThreadingHTTPServer:
    httpd = ThreadingHTTPServer((host, port), make_handler(gw, token))
    httpd.daemon_threads = True
    return httpd
