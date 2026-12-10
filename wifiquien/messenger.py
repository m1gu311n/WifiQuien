"""Network Messenger (0.9.0): avisos voluntarios entre aparatos de tu red mediante un agente WifiQuién.

No se puede «mandar un texto a una IP» sin nada que lo reciba (y menos por ping). El aparato que recibe tiene que
tener el **agente** encendido: dentro de la propia app (Ajustes → Recibir avisos) o con `wifiquien agente`. El
receptor decide:

- si acepta avisos (puede apagar el agente o activar «No molestar» cuando quiera);
- a quién: solo a los remitentes emparejados con un código de 6 cifras que el receptor enseña durante 5 minutos;
- y puede revocar cualquier emparejamiento.

Protocolo (HTTP + JSON, puerto 8791, solo red local):

- `GET  /hello`         sin autenticar: nombre del agente, versión y si acepta avisos;
- `POST /pair`          {code, sender_id, sender_name} -> {token} (una vez, con el código vigente);
- `POST /message`       aviso firmado;
- `GET  /reply/<id>`    respuesta a una solicitud de autorización, firmada.

Firma: cabeceras `X-WQ-Sender`, `X-WQ-Time`, `X-WQ-Nonce` y `X-WQ-Sig` = HMAC-SHA256(token,
"MÉTODO\\nRUTA\\nTIEMPO\\nNONCE\\nCUERPO"). El token no vuelve a viajar después del emparejamiento; el reloj no puede
diferir más de 2 minutos y cada nonce solo vale una vez (protección contra repeticiones). Es tráfico de la red local
sin TLS: el contenido del aviso no va cifrado, solo autenticado. No envíes secretos por aquí.
"""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import secrets
import threading
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from wifiquien import __version__

PORT = 8791
PROTO = 1
MAX_TEXT = 1000
MAX_TITLE = 120
MAX_BODY = 8192
CLOCK_SKEW = 120
PAIR_SECONDS = 300
PAIR_MAX_TRIES = 5
RATE_PER_MIN = 10
HTTP_TIMEOUT = 5

KIND_TEXT, KIND_MAINTENANCE, KIND_ADMIN, KIND_AUTH, KIND_DISCONNECT = (
    "texto", "mantenimiento", "administracion", "autorizacion", "desconexion")
KINDS = {
    KIND_TEXT: "Mensaje de texto",
    KIND_MAINTENANCE: "Aviso de mantenimiento",
    KIND_ADMIN: "Notificación de administración",
    KIND_AUTH: "Solicitud de autorización",
    KIND_DISCONNECT: "Desconexión programada",
}
REPLY_PENDING, REPLY_ACCEPTED, REPLY_DENIED = "pendiente", "aceptada", "rechazada"


class MessengerError(Exception):
    pass


def sign(token: str, method: str, path: str, ts: str, nonce: str, body: bytes) -> str:
    msg = f"{method}\n{path}\n{ts}\n{nonce}\n".encode() + body
    return hmac.new(token.encode(), msg, hashlib.sha256).hexdigest()


def peer_allowed(ip: str) -> bool:
    """Solo red local: direcciones privadas, de enlace local o de este equipo."""
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if isinstance(a, ipaddress.IPv6Address) and a.ipv4_mapped:
        a = a.ipv4_mapped
    return a.is_private or a.is_loopback or a.is_link_local


@dataclass
class Message:
    id: str
    kind: str
    title: str
    text: str
    sender_id: str = ""
    sender_name: str = ""
    at: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    when: str | None = None         # para desconexiones programadas: cuándo
    reply: str | None = None        # para solicitudes de autorización

    @staticmethod
    def build(kind: str, title: str, text: str, when: str | None = None) -> "Message":
        if kind not in KINDS:
            raise ValueError(f"Tipo de aviso no válido: {kind}")
        title, text = (title or "").strip(), (text or "").strip()
        if not text and not title:
            raise ValueError("El aviso está vacío.")
        if len(title) > MAX_TITLE or len(text) > MAX_TEXT:
            raise ValueError(f"Demasiado largo (título hasta {MAX_TITLE} caracteres y texto hasta {MAX_TEXT}).")
        if kind == KIND_DISCONNECT:
            if not when:
                raise ValueError("Indica cuándo será la desconexión.")
            datetime.fromisoformat(when)
        return Message(uuid.uuid4().hex, kind, title, text, when=when,
                       reply=REPLY_PENDING if kind == KIND_AUTH else None)


# ============================================================================================== RECEPTOR
class AgentState:
    """Emparejamientos, «No molestar» y bandeja de entrada del receptor. Se guarda en un JSON; los tokens solo se
    guardan cifrados (DPAPI en Windows). En otros sistemas viven en memoria y hay que volver a emparejar al
    reiniciar el agente."""

    def __init__(self, path: Path | None = None, protect=None, unprotect=None):
        self.path = path
        self._protect, self._unprotect = protect, unprotect
        self.senders: dict[str, dict] = {}         # sender_id -> {"name", "token"}
        self.muted = False
        self.inbox: list[dict] = []
        self.lock = threading.RLock()
        self.load()

    def load(self) -> None:
        if not self.path or not self.path.exists():
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        self.muted = bool(data.get("muted"))
        self.inbox = list(data.get("inbox", []))[-500:]
        for sid, s in (data.get("senders") or {}).items():
            tok = s.get("token_enc")
            if tok and self._unprotect:
                try:
                    self.senders[sid] = {"name": s.get("name", ""), "token": self._unprotect(tok)}
                except OSError:
                    pass

    def save(self) -> None:
        if not self.path:
            return
        with self.lock:
            senders = {}
            for sid, s in self.senders.items():
                entry = {"name": s["name"]}
                if self._protect:
                    try:
                        entry["token_enc"] = self._protect(s["token"])
                    except OSError:
                        continue
                else:
                    continue                     # sin cifrado disponible: no se guarda el token
                senders[sid] = entry
            data = {"muted": self.muted, "senders": senders, "inbox": self.inbox[-500:]}
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(self.path)

    def revoke(self, sender_id: str) -> None:
        with self.lock:
            self.senders.pop(sender_id, None)
        self.save()

    def set_muted(self, muted: bool) -> None:
        self.muted = bool(muted)
        self.save()

    def answer(self, msg_id: str, accept: bool) -> bool:
        with self.lock:
            for m in self.inbox:
                if m["id"] == msg_id and m["kind"] == KIND_AUTH and m.get("reply") == REPLY_PENDING:
                    m["reply"] = REPLY_ACCEPTED if accept else REPLY_DENIED
                    self.save()
                    return True
        return False


class Agent:
    """Servidor del receptor. `on_message(dict)` se llama (en el hilo del servidor) por cada aviso aceptado."""

    def __init__(self, state: AgentState, name: str = "WifiQuién", on_message=None, clock=time.time):
        self.state = state
        self.name = (name or "WifiQuién")[:60]
        self.on_message = on_message
        self.clock = clock
        self._pair_code: str | None = None
        self._pair_until = 0.0
        self._pair_tries = 0
        self._nonces: dict[str, float] = {}
        self._rate: dict[str, list[float]] = {}
        self.httpd: ThreadingHTTPServer | None = None
        self.thread: threading.Thread | None = None

    # ---- emparejamiento
    def start_pairing(self, seconds: int = PAIR_SECONDS) -> str:
        self._pair_code = f"{secrets.randbelow(10**6):06d}"
        self._pair_until = self.clock() + seconds
        self._pair_tries = 0
        return self._pair_code

    def stop_pairing(self) -> None:
        self._pair_code = None

    @property
    def pairing_left(self) -> int:
        return max(0, int(self._pair_until - self.clock())) if self._pair_code else 0

    def pair(self, code: str, sender_id: str, sender_name: str) -> str:
        if not self._pair_code or self.clock() > self._pair_until:
            raise PermissionError("No hay ningún código de emparejamiento activo en el receptor.")
        if not hmac.compare_digest(str(code).strip(), self._pair_code):
            self._pair_tries += 1
            if self._pair_tries >= PAIR_MAX_TRIES:
                self._pair_code = None
            raise PermissionError("Código incorrecto.")
        sid = str(sender_id)[:64]
        if not sid:
            raise ValueError("Falta el identificador del remitente.")
        token = secrets.token_urlsafe(32)
        with self.state.lock:
            self.state.senders[sid] = {"name": str(sender_name or "WifiQuién")[:60], "token": token}
        self._pair_code = None                 # cada código vale una vez
        self.state.save()
        return token

    # ---- verificación de peticiones firmadas
    def verify(self, method: str, path: str, headers, body: bytes) -> dict:
        sid = headers.get("X-WQ-Sender", "")
        ts, nonce, sig = headers.get("X-WQ-Time", ""), headers.get("X-WQ-Nonce", ""), headers.get("X-WQ-Sig", "")
        sender = self.state.senders.get(sid)
        if not sender:
            raise PermissionError("Remitente no emparejado.")
        try:
            skew = abs(self.clock() - float(ts))
        except ValueError:
            raise PermissionError("Hora no válida.") from None
        if skew > CLOCK_SKEW:
            raise PermissionError("La hora de los dos equipos difiere demasiado.")
        if not nonce or len(nonce) > 64 or nonce in self._nonces:
            raise PermissionError("Petición repetida.")
        if not hmac.compare_digest(sign(sender["token"], method, path, ts, nonce, body), sig):
            raise PermissionError("Firma no válida.")
        now = self.clock()
        self._nonces = {n: t for n, t in self._nonces.items() if now - t < 2 * CLOCK_SKEW}
        self._nonces[nonce] = now
        return {"id": sid, **sender}

    def _rate_ok(self, sid: str) -> bool:
        now = self.clock()
        recent = [t for t in self._rate.get(sid, []) if now - t < 60]
        if len(recent) >= RATE_PER_MIN:
            self._rate[sid] = recent
            return False
        self._rate[sid] = recent + [now]
        return True

    def receive(self, sender: dict, payload: dict) -> dict:
        if self.state.muted:
            raise PermissionError("El receptor tiene activado «No molestar».")
        if not self._rate_ok(sender["id"]):
            raise OverflowError("Demasiados avisos seguidos: espera un minuto.")
        m = Message.build(str(payload.get("kind", "")), str(payload.get("title", "")), str(payload.get("text", "")),
                          payload.get("when"))
        m.id = str(payload.get("id") or m.id)[:40]
        m.sender_id, m.sender_name = sender["id"], sender["name"]
        rec = asdict(m)
        with self.state.lock:
            self.state.inbox.append(rec)
        self.state.save()
        if self.on_message:
            self.on_message(rec)
        return rec

    def reply_status(self, sender: dict, msg_id: str) -> str:
        for m in reversed(self.state.inbox):
            if m["id"] == msg_id and m["sender_id"] == sender["id"]:
                return m.get("reply") or "sin_respuesta"
        return "desconocido"

    # ---- servidor HTTP
    def handler(self):
        agent = self

        class H(BaseHTTPRequestHandler):
            server_version = "WifiQuienAgent"

            def log_message(self, *_a):           # sin registro de cabeceras (firmas)
                pass

            def _send(self, code: int, obj: dict) -> None:
                data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def _body(self) -> bytes:
                n = int(self.headers.get("Content-Length") or 0)
                if n > MAX_BODY:
                    raise ValueError("Petición demasiado grande.")
                return self.rfile.read(n) if n else b""

            def _guard(self) -> bool:
                if not peer_allowed(self.client_address[0]):
                    self._send(403, {"error": "solo red local"})
                    return False
                return True

            def do_GET(self):  # noqa: N802
                if not self._guard():
                    return
                if self.path == "/hello":
                    self._send(200, {"agent": "WifiQuien", "proto": PROTO, "version": __version__,
                                     "name": agent.name, "accepting": not agent.state.muted,
                                     "pairing": bool(agent.pairing_left)})
                    return
                if self.path.startswith("/reply/"):
                    try:
                        sender = agent.verify("GET", self.path, self.headers, b"")
                    except PermissionError as exc:
                        self._send(401, {"error": str(exc)})
                        return
                    self._send(200, {"status": agent.reply_status(sender, self.path[7:47])})
                    return
                self._send(404, {"error": "no existe"})

            def do_POST(self):  # noqa: N802
                if not self._guard():
                    return
                try:
                    body = self._body()
                except ValueError as exc:
                    self._send(413, {"error": str(exc)})
                    return
                try:
                    if self.path == "/pair":
                        data = json.loads(body or b"{}")
                        token = agent.pair(data.get("code", ""), data.get("sender_id", ""),
                                           data.get("sender_name", ""))
                        self._send(200, {"token": token, "name": agent.name})
                    elif self.path == "/message":
                        sender = agent.verify("POST", self.path, self.headers, body)
                        rec = agent.receive(sender, json.loads(body or b"{}"))
                        self._send(200, {"status": "entregado", "id": rec["id"]})
                    else:
                        self._send(404, {"error": "no existe"})
                except PermissionError as exc:
                    self._send(403, {"error": str(exc)})
                except OverflowError as exc:
                    self._send(429, {"error": str(exc)})
                except (ValueError, TypeError) as exc:
                    self._send(400, {"error": str(exc)})

        return H

    def start(self, host: str = "0.0.0.0", port: int = PORT) -> int:
        self.httpd = ThreadingHTTPServer((host, port), self.handler())
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True, name="wifiquien-agente")
        self.thread.start()
        return self.httpd.server_address[1]

    def stop(self) -> None:
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.httpd = None


# ============================================================================================== REMITENTE
@dataclass
class AgentInfo:
    ip: str
    name: str
    version: str
    accepting: bool
    pairing: bool


class Client:
    """Lado del que envía. `opener` permite sustituir la red en las pruebas."""

    def __init__(self, sender_id: str, sender_name: str, port: int = PORT, opener=None, clock=time.time):
        self.sender_id, self.sender_name = sender_id, (sender_name or "WifiQuién")[:60]
        self.port = port
        self._open = opener or urllib.request.urlopen
        self.clock = clock

    def _url(self, ip: str, path: str) -> str:
        a = ipaddress.ip_address(ip)
        if not peer_allowed(str(a)):
            raise MessengerError("Solo se pueden enviar avisos a aparatos de tu red local.")
        host = f"[{a}]" if a.version == 6 else str(a)
        return f"http://{host}:{self.port}{path}"

    def _do(self, ip: str, method: str, path: str, body: bytes = b"", token: str | None = None) -> dict:
        headers = {"Content-Type": "application/json"}
        if token:
            ts, nonce = str(int(self.clock())), secrets.token_hex(12)
            headers.update({"X-WQ-Sender": self.sender_id, "X-WQ-Time": ts, "X-WQ-Nonce": nonce,
                            "X-WQ-Sig": sign(token, method, path, ts, nonce, body)})
        req = urllib.request.Request(self._url(ip, path), data=body if method == "POST" else None,
                                     headers=headers, method=method)
        try:
            with self._open(req, timeout=HTTP_TIMEOUT) as r:
                return json.loads(r.read(MAX_BODY).decode("utf-8") or "{}")
        except urllib.error.HTTPError as exc:
            try:
                msg = json.loads(exc.read(MAX_BODY).decode("utf-8")).get("error", "")
            except (ValueError, OSError):
                msg = ""
            exc.close()
            raise MessengerError(msg or f"El agente respondió {exc.code}.") from None
        except (urllib.error.URLError, OSError, TimeoutError) as exc:
            reason = getattr(exc, "reason", exc)
            raise MessengerError(f"No hay ningún agente WifiQuién escuchando en {ip}:{self.port} ({reason}).") \
                from None

    def hello(self, ip: str) -> AgentInfo:
        d = self._do(ip, "GET", "/hello")
        if d.get("agent") != "WifiQuien":
            raise MessengerError("Lo que responde en ese puerto no es un agente WifiQuién.")
        return AgentInfo(ip, str(d.get("name", "")), str(d.get("version", "")), bool(d.get("accepting")),
                         bool(d.get("pairing")))

    def pair(self, ip: str, code: str) -> str:
        body = json.dumps({"code": code, "sender_id": self.sender_id, "sender_name": self.sender_name}).encode()
        d = self._do(ip, "POST", "/pair", body)
        token = d.get("token")
        if not token:
            raise MessengerError("El agente no ha devuelto token.")
        return token

    def send(self, ip: str, token: str, msg: Message) -> dict:
        body = json.dumps({"id": msg.id, "kind": msg.kind, "title": msg.title, "text": msg.text,
                           "when": msg.when}, ensure_ascii=False).encode("utf-8")
        return self._do(ip, "POST", "/message", body, token)

    def reply(self, ip: str, token: str, msg_id: str) -> str:
        return str(self._do(ip, "GET", f"/reply/{msg_id}", b"", token).get("status", ""))


def sender_identity(store) -> tuple[str, str]:
    """Identificador estable (aleatorio) y nombre de este equipo como remitente."""
    sid = store.get_setting("messenger_sender_id", "")
    if not sid:
        sid = uuid.uuid4().hex
        store.set_setting("messenger_sender_id", sid)
    import socket

    name = store.get_setting("messenger_sender_name", "") or socket.gethostname()
    return sid, name[:60]
