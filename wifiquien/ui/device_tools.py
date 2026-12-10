"""Centro de control del aparato (0.9.0): pestañas Diagnóstico, Mensajes y Control de la ficha, y panel lateral de
la lista de dispositivos.

Separación clara:
- Diagnóstico = observar (ping, traceroute, DNS, TCP). No cambia nada en el aparato ni en la red.
- Mensajes    = comunicación voluntaria con el agente WifiQuién del receptor.
- Control     = administración (bloqueos, desconexión). Pide confirmación, PIN si lo hay, y queda registrada.
"""

from __future__ import annotations

import html
from datetime import datetime
from typing import TYPE_CHECKING

from PySide6.QtCore import QDateTime, Qt, QTimer
from PySide6.QtWidgets import (
    QComboBox, QDateTimeEdit, QDoubleSpinBox, QFormLayout, QFrame, QGridLayout, QHBoxLayout, QLineEdit,
    QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit, QSpinBox, QVBoxLayout, QWidget,
)

from wifiquien import APP_NAME, messenger, netdiag, routers, secret
from wifiquien.i18n import t
from wifiquien.ui.common import Notice, Pill, button, clear_layout, label, run_in_thread, scroll_page

if TYPE_CHECKING:
    from wifiquien.db import StoredDevice
    from wifiquien.ui.window import MainWindow


def _now() -> str:
    return datetime.now().strftime("%H:%M:%S")


def _net(main) -> str | None:
    return str(main.local.network) if main.local else None


# =============================================================================================== DIAGNÓSTICO
class DiagnosticsTab(QWidget):
    def __init__(self, main: "MainWindow", device: "StoredDevice"):
        super().__init__()
        self.main, self.device = main, device
        self.session: netdiag.PingSession | None = None
        self._busy = False
        self._threads = []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 12, 4, 4)
        lay.addWidget(label(t("Pruebas de conectividad. Solo observan: no cambian nada en el aparato. Las pruebas TCP "
                              "solo se permiten contra aparatos de tu red."), "muted", wrap=True))
        form = QFormLayout()
        self.target = QLineEdit(device.ip or "")
        self.target.setPlaceholderText(t("IP o nombre (para ping, traceroute y DNS también vale uno de Internet)"))
        form.addRow(label(t("Destino:"), "muted"), self.target)
        lay.addLayout(form)

        grid = QGridLayout()
        self.b_ping = button(t("Ping"), "primary", self.ping)
        grid.addWidget(self.b_ping, 0, 0)
        self.count = QSpinBox()
        self.count.setRange(1, netdiag.PING_MAX_COUNT)
        self.count.setValue(20)
        self.count.setPrefix(t("Veces: "))
        self.interval = QDoubleSpinBox()
        self.interval.setRange(netdiag.PING_MIN_INTERVAL, netdiag.PING_MAX_INTERVAL)
        self.interval.setSingleStep(0.5)
        self.interval.setValue(1.0)
        self.interval.setSuffix(" s")
        self.b_cont = button(t("Ping continuo"), None, self.start_continuous)
        self.b_stop = button(t("Detener"), None, self.stop_continuous)
        self.b_stop.setEnabled(False)
        grid.addWidget(self.b_cont, 0, 1)
        grid.addWidget(self.count, 0, 2)
        grid.addWidget(self.interval, 0, 3)
        grid.addWidget(self.b_stop, 0, 4)
        self.hops = QSpinBox()
        self.hops.setRange(1, netdiag.TRACE_MAX_HOPS)
        self.hops.setValue(15)
        self.hops.setPrefix(t("Saltos: "))
        self.b_trace = button(t("Traceroute"), None, self.trace)
        grid.addWidget(self.b_trace, 1, 0)
        grid.addWidget(self.hops, 1, 1)
        self.b_dns = button(t("Resolver DNS"), None, self.resolve)
        self.b_host = button(t("Nombre del equipo"), None, self.hostname)
        grid.addWidget(self.b_dns, 1, 2)
        grid.addWidget(self.b_host, 1, 3)
        self.port = QSpinBox()
        self.port.setRange(1, 65535)
        self.port.setValue(80)
        self.port.setPrefix(t("Puerto: "))
        self.b_tcp = button(t("Prueba TCP"), None, self.tcp)
        self.b_avail = button(t("Disponibilidad"), None, self.availability)
        grid.addWidget(self.b_tcp, 2, 0)
        grid.addWidget(self.port, 2, 1)
        grid.addWidget(self.b_avail, 2, 2)
        lay.addLayout(grid)
        self.stats = label("", "h3")
        lay.addWidget(self.stats)
        self.out = QPlainTextEdit()
        self.out.setReadOnly(True)
        self.out.setMaximumBlockCount(2000)
        lay.addWidget(self.out, 1)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)

    # ---- utilidades
    def log(self, text: str) -> None:
        self.out.appendPlainText(f"[{_now()}] {text}")

    def _ok_real(self) -> bool:
        return self.main.require_real()

    def _run(self, title: str, fn, done) -> None:
        if self._busy:
            return
        self._busy = True
        self.log(f"{title}…")

        def ok(res):
            self._busy = False
            done(res)

        def fail(msg):
            self._busy = False
            self.log(f"{t('Error')}: {msg}")

        self._threads.append(run_in_thread(self, fn, on_done=ok, on_fail=fail))

    def _target(self) -> str | None:
        try:
            return netdiag.valid_target(self.target.text())
        except ValueError as exc:
            self.log(str(exc))
            return None

    # ---- ping
    def _ping_line(self, r: netdiag.PingResult) -> str:
        if r.ok:
            return f"{t('Respuesta de')} {r.target}: {r.ms:g} ms ({r.elapsed:.2f} s)"
        return f"{r.target}: {t(r.error)} ({r.elapsed:.2f} s)"

    def ping(self) -> None:
        tgt = self._target()
        if tgt and self._ok_real():
            self._run(f"Ping {tgt}", lambda: netdiag.ping_once(tgt), lambda r: self.log(self._ping_line(r)))

    def start_continuous(self) -> None:
        tgt = self._target()
        if not tgt or not self._ok_real() or self.session:
            return
        self.session = netdiag.PingSession(tgt, self.count.value(), self.interval.value())
        self.log(f"{t('Ping continuo a')} {tgt}: {self.session.count} {t('veces cada')} {self.session.interval:g} s")
        self.b_cont.setEnabled(False)
        self.b_stop.setEnabled(True)
        self.timer.start(int(self.session.interval * 1000))
        self._tick()

    def _tick(self) -> None:
        s = self.session
        if not s:
            return
        if s.done:
            self._finish()
            return
        if self._busy:
            return
        self._busy = True

        def ok(r):
            self._busy = False
            if r:
                self.log(self._ping_line(r))
            self._show_stats()
            if s.done:
                self._finish()

        def fail(msg):
            self._busy = False
            self.log(f"{t('Error')}: {msg}")

        self._threads.append(run_in_thread(self, s.step, on_done=ok, on_fail=fail))

    def _show_stats(self) -> None:
        if not self.session:
            return
        st = self.session.stats()

        def f(v):
            return "—" if v is None else f"{v:g}"
        self.stats.setText(f"{st.received}/{st.sent} {t('respuestas')} · {t('pérdida')} {st.loss_pct:g} % · "
                           f"min {f(st.min_ms)} / {t('media')} {f(st.avg_ms)} / max {f(st.max_ms)} ms · "
                           f"jitter {f(st.jitter_ms)} ms")

    def _finish(self) -> None:
        self.timer.stop()
        if self.session:
            self._show_stats()
            self.log(t("Ping continuo terminado") + ": " + self.stats.text())
        self.session = None
        self.b_cont.setEnabled(True)
        self.b_stop.setEnabled(False)

    def stop_continuous(self) -> None:
        if self.session:
            self.session.stop()
            self._finish()

    # ---- traceroute, DNS, TCP, disponibilidad
    def trace(self) -> None:
        tgt = self._target()
        if not tgt or not self._ok_real():
            return
        hops = self.hops.value()

        def done(res: netdiag.TraceResult):
            if res.error:
                self.log(t(res.error))
                return
            for h in res.hops:
                times = ", ".join(f"{x:g} ms" for x in h.times_ms) or "*"
                self.log(f"  {h.n:>2}  {h.ip or '*'}  {times}")
            self.log(f"{t('Traceroute terminado')}: {len(res.hops)} {t('saltos')}, "
                     f"{t('llega al destino') if res.reached else t('no llega al destino')} ({res.elapsed:.1f} s)")
        self._run(f"Traceroute {tgt}", lambda: netdiag.traceroute(tgt, hops), done)

    def resolve(self) -> None:
        tgt = self._target()
        if not tgt:
            return

        def done(r: netdiag.LookupResult):
            self.log(f"DNS {r.query}: " + (", ".join(r.answers) if r.answers else t(r.error)) +
                     f" ({r.elapsed * 1000:.0f} ms)")
        self._run(f"DNS {tgt}", lambda: netdiag.resolve(tgt), done)

    def hostname(self) -> None:
        ip = self.device.ip
        if not ip:
            self.log(t("Este aparato no tiene IP conocida."))
            return

        def done(r: netdiag.LookupResult):
            self.log(f"{t('Nombre de')} {r.query}: " + (", ".join(r.answers) if r.answers else t(r.error)) +
                     f" ({r.elapsed * 1000:.0f} ms)")
        self._run(f"{t('Nombre de')} {ip}", lambda: netdiag.reverse(ip), done)

    def tcp(self) -> None:
        tgt = self._target()
        net = _net(self.main)
        if not tgt or not self._ok_real():
            return
        if not netdiag.in_local_scope(tgt, net):
            self.log(t("La prueba TCP solo se permite contra aparatos de tu red local."))
            return
        port = self.port.value()

        def done(r: netdiag.TcpResult):
            ms = f" {r.ms:g} ms" if r.ms is not None else ""
            self.log(f"TCP {r.target}:{r.port} → {t(r.state)}{ms}" + (f" · {t(r.error)}" if r.error else "") +
                     f" ({r.elapsed:.2f} s)")
        self._run(f"TCP {tgt}:{port}", lambda: netdiag.tcp_check(tgt, port, net), done)

    def availability(self) -> None:
        ip = self.device.ip
        net = _net(self.main)
        if not ip or not self._ok_real():
            return
        if not netdiag.in_local_scope(ip, net):
            self.log(t("Solo para aparatos de tu red local."))
            return
        arp = {d.ip for d in self.main.devices if d.online and d.ip}

        def done(a: netdiag.Availability):
            self.log(f"{t('Disponibilidad de')} {a.target}: {t(a.summary)} ({a.elapsed:.1f} s)")
        self._run(f"{t('Disponibilidad de')} {ip}", lambda: netdiag.availability(ip, net, arp), done)

    def hideEvent(self, ev) -> None:  # noqa: N802
        self.stop_continuous()
        super().hideEvent(ev)


# ================================================================================================= MENSAJES
def _token_key(device) -> str:
    return f"agent_token:{(device.mac or device.key).upper()}"


class MessagesTab(QWidget):
    def __init__(self, main: "MainWindow", device: "StoredDevice"):
        super().__init__()
        self.main, self.device = main, device
        self._threads = []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 12, 4, 4)
        lay.addWidget(label(t("Avisos voluntarios: el otro aparato tiene que tener el agente WifiQuién encendido "
                              "(Ajustes → Recibir avisos, o «wifiquien agente») y haberte aceptado con su código. "
                              "No se puede mandar texto a una IP sin nada que lo reciba."), "muted", wrap=True))
        row = QHBoxLayout()
        self.status = label(t("Agente: sin comprobar"), "h3")
        row.addWidget(self.status, 1)
        row.addWidget(button(t("Buscar agente"), None, self.check_agent))
        lay.addLayout(row)
        pair = QHBoxLayout()
        self.code = QLineEdit()
        self.code.setPlaceholderText(t("Código de 6 cifras que muestra el receptor"))
        self.code.setMaxLength(6)
        pair.addWidget(self.code, 1)
        pair.addWidget(button(t("Emparejar"), None, self.pair))
        lay.addLayout(pair)

        form = QFormLayout()
        self.kind = QComboBox()
        for k, name in messenger.KINDS.items():
            self.kind.addItem(t(name), k)
        self.kind.currentIndexChanged.connect(self._kind_changed)
        form.addRow(label(t("Tipo:"), "muted"), self.kind)
        self.title = QLineEdit()
        self.title.setMaxLength(messenger.MAX_TITLE)
        form.addRow(label(t("Título:"), "muted"), self.title)
        self.text = QPlainTextEdit()
        self.text.setMaximumHeight(90)
        form.addRow(label(t("Texto:"), "muted"), self.text)
        self.when = QDateTimeEdit(QDateTime.currentDateTime().addSecs(3600))
        self.when.setCalendarPopup(True)
        self.when_lbl = label(t("Cuándo:"), "muted")
        form.addRow(self.when_lbl, self.when)
        lay.addLayout(form)
        brow = QHBoxLayout()
        brow.addStretch()
        self.b_reply = button(t("Comprobar respuesta"), None, self.check_reply)
        brow.addWidget(self.b_reply)
        self.b_send = button(t("Enviar aviso"), "primary", self.send)
        brow.addWidget(self.b_send)
        lay.addLayout(brow)
        lay.addWidget(label(t("Historial con este aparato"), "h3"))
        self.history = QListWidget()
        lay.addWidget(self.history, 1)
        self._kind_changed()
        self.refresh_history()

    def _kind_changed(self) -> None:
        on = self.kind.currentData() == messenger.KIND_DISCONNECT
        self.when.setVisible(on)
        self.when_lbl.setVisible(on)

    def _client(self) -> messenger.Client:
        sid, name = messenger.sender_identity(self.main.store)
        return messenger.Client(sid, name)

    def _token(self) -> str | None:
        enc = self.main.store.get_setting(_token_key(self.device), "")
        if enc:
            try:
                return secret.unprotect(enc)
            except OSError:
                return None
        return getattr(self.main, "agent_tokens", {}).get(_token_key(self.device))

    def _ip(self) -> str | None:
        if not self.device.ip:
            QMessageBox.information(self, APP_NAME, t("Este aparato no tiene IP conocida."))
            return None
        return self.device.ip

    def check_agent(self) -> None:
        ip = self._ip()
        if not ip or not self.main.require_real():
            return
        self.status.setText(t("Buscando agente…"))

        def done(info: messenger.AgentInfo):
            paired = t("emparejado") if self._token() else t("sin emparejar")
            acc = t("acepta avisos") if info.accepting else t("«No molestar» activado")
            self.status.setText(f"✅ {t('Agente')} «{info.name}» v{info.version} · {acc} · {paired}")
        self._threads.append(run_in_thread(self, lambda: self._client().hello(ip), on_done=done,
                                           on_fail=lambda m: self.status.setText(f"❌ {m}")))

    def pair(self) -> None:
        ip = self._ip()
        code = self.code.text().strip()
        if not ip or not self.main.require_real():
            return
        if not (code.isdigit() and len(code) == 6):
            QMessageBox.information(self, APP_NAME, t("El código tiene 6 cifras: lo muestra el receptor."))
            return

        def done(token: str):
            key = _token_key(self.device)
            try:
                self.main.store.set_setting(key, secret.protect(token))
                note = t("Emparejado. El token se guarda cifrado.")
            except OSError:
                self.main.agent_tokens = getattr(self.main, "agent_tokens", {})
                self.main.agent_tokens[key] = token
                note = t("Emparejado solo mientras WifiQuién esté abierto: en este sistema no se puede guardar "
                         "cifrado.")
            self.code.clear()
            self.status.setText("✅ " + note)
            self._log("emparejar", "ok", "")
        self._threads.append(run_in_thread(self, lambda: self._client().pair(ip, code), on_done=done,
                                           on_fail=lambda m: self.status.setText(f"❌ {m}")))

    def send(self) -> None:
        ip = self._ip()
        if not ip or not self.main.require_real():
            return
        token = self._token()
        if not token:
            QMessageBox.information(self, APP_NAME, t("Primero empareja este aparato con el código que muestra su "
                                                      "agente."))
            return
        kind = self.kind.currentData()
        when = self.when.dateTime().toPython().isoformat(timespec="minutes") if kind == messenger.KIND_DISCONNECT \
            else None
        try:
            msg = messenger.Message.build(kind, self.title.text(), self.text.toPlainText(), when)
        except ValueError as exc:
            QMessageBox.warning(self, APP_NAME, t(str(exc)))
            return
        if kind in (messenger.KIND_ADMIN, messenger.KIND_DISCONNECT) and not self.main.confirm_admin(
                self, t(messenger.KINDS[kind]), f"{t('¿Enviar este aviso a')} {self.device.display_name}?"):
            return
        net = _net(self.main)

        def done(_r):
            self.main.store.add_message(net, self.device.mac or self.device.key, self.device.display_name, msg.id,
                                        kind, msg.title, msg.text, msg.when, "entregado")
            self._log("aviso", "ok", t(messenger.KINDS[kind]))
            self.title.clear()
            self.text.clear()
            self.refresh_history()

        def fail(m):
            self.main.store.add_message(net, self.device.mac or self.device.key, self.device.display_name, msg.id,
                                        kind, msg.title, msg.text, msg.when, f"error: {m}")
            self._log("aviso", "error", m)
            self.refresh_history()
            QMessageBox.warning(self, APP_NAME, f"{t('No se pudo entregar')}: {m}")

        self._threads.append(run_in_thread(self, lambda: self._client().send(ip, token, msg), on_done=done,
                                           on_fail=fail))

    def check_reply(self) -> None:
        item = self.history.currentItem()
        row = item.data(Qt.UserRole) if item else None
        if not row or row["kind"] != messenger.KIND_AUTH:
            QMessageBox.information(self, APP_NAME, t("Elige en el historial una solicitud de autorización."))
            return
        ip, token = self._ip(), self._token()
        if not ip or not token:
            return
        net = _net(self.main)

        def done(status: str):
            self.main.store.set_message_status(net, row["msg_id"], status)
            self.refresh_history()
        self._threads.append(run_in_thread(self, lambda: self._client().reply(ip, token, row["msg_id"]),
                                           on_done=done, on_fail=lambda m: QMessageBox.warning(self, APP_NAME, m)))

    def _log(self, op: str, result: str, detail: str) -> None:
        net = _net(self.main)
        if net:
            self.main.store.log_access(net, self.device.mac or self.device.key, self.device.display_name, op,
                                       result, detail)

    def refresh_history(self) -> None:
        self.history.clear()
        net = _net(self.main)
        if not net:
            return
        for r in self.main.store.messages(net, self.device.mac or self.device.key):
            text = (f"{r['at'][:16].replace('T', ' ')} · {t(messenger.KINDS.get(r['kind'], r['kind']))} · "
                    f"{r['title'] or r['text'][:40]} · {t(r['status'])}")
            it = QListWidgetItem(text)
            it.setData(Qt.UserRole, dict(r))
            self.history.addItem(it)


# ================================================================================================== CONTROL
class ControlTab(QWidget):
    def __init__(self, main: "MainWindow", device: "StoredDevice"):
        super().__init__()
        self.main, self.device = main, device
        self._threads = []
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        inner = QWidget()
        self.lay = QVBoxLayout(inner)
        self.lay.setContentsMargins(4, 12, 4, 4)
        outer.addWidget(scroll_page(inner))
        self.refresh()

    def refresh(self) -> None:
        clear_layout(self.lay)
        adapter = self.main.router_adapter() if self.main.local else None
        protected = self.device.is_self or self.device.is_gateway
        self.lay.addWidget(label(f"{t('Router')}: {adapter.name if adapter else '—'}"
                                 + ("" if not adapter or adapter.tested else f" · {t('experimental')}"), "h3"))
        if protected:
            self.lay.addWidget(Notice(t("Este equipo y el router están protegidos: no se pueden bloquear ni "
                                        "desconectar desde WifiQuién."), "info"))
        self.buttons = {}
        for op, name, what, ok, how in routers.operations(adapter):
            card = QFrame()
            card.setObjectName("card")
            cl = QVBoxLayout(card)
            top = QHBoxLayout()
            top.addWidget(label(t(name), "h3"), 1)
            guided = op != routers.OP_DISCONNECT and bool(adapter) and not ok and \
                routers.OP_SCOPE[op] in adapter.guided_scopes()
            top.addWidget(Pill("ok" if ok else "info" if guided else "ojo",
                               "Disponible" if ok else "Guiado (en el panel del router)" if guided else "No disponible"))
            cl.addLayout(top)
            cl.addWidget(label(t(what), "muted", wrap=True))
            cl.addWidget(label(t(how), "small", wrap=True))
            if op == routers.OP_DISCONNECT:
                b = button(t("Desconectar ahora…"), "danger", self.disconnect)
            else:
                ok = ok or guided
                b = button(t("Bloquear (guiado)…") if guided else t("Bloquear…"), "danger", self.block)
            b.setEnabled(bool(ok) and bool(self.device.mac) and not protected)
            self.buttons[op] = b
            cl.addWidget(b, 0, Qt.AlignLeft)
            self.lay.addWidget(card)
        caps = adapter.capabilities() if adapter else set()
        self.lay.addWidget(label(t("Funciones de tu router en WifiQuién"), "h3"))
        self.lay.addWidget(label("<br>".join(("✓ " if c in caps else "✗ ") + t(routers.CAPABILITY_LABEL[c])
                                             for c in routers.ALL_CAPABILITIES), wrap=True))
        if adapter and adapter.supports(routers.DISCOVERY):
            self.lay.addWidget(button(t("Ver clientes según el router"), None, self.router_clients), 0, Qt.AlignLeft)
        self.lay.addWidget(label(t("Cada acción queda en el historial de Control de acceso."), "small"))
        self.lay.addStretch()

    def block(self) -> None:
        self.window().accept() if hasattr(self.window(), "accept") else None
        self.main.pages["access"].start_block(self.device.key)

    def disconnect(self) -> None:
        if not self.main.require_real() or not self.device.mac:
            return
        adapter = self.main.router_adapter()
        if not adapter.supports(routers.DISCONNECT):
            return
        name = self.device.display_name
        if not self.main.confirm_admin(self, t("Desconexión administrativa"),
                                       f"{t('¿Desconectar ahora')} {name} ({self.device.mac})?<br><br>"
                                       + t("No lo bloquea: puede volver a conectarse en segundos.")):
            return
        net = _net(self.main)
        mac = self.device.mac

        def done(_r):
            self.main.store.log_access(net, mac, name, "desconexion", "ok", adapter.name)
            QMessageBox.information(self, APP_NAME, t("Orden de desconexión enviada al router."))

        def fail(m):
            self.main.store.log_access(net, mac, name, "desconexion", "error", m)
            QMessageBox.warning(self, APP_NAME, f"{t('No se pudo desconectar')}: {m}")
        self._threads.append(run_in_thread(self, lambda: adapter.disconnect(mac), on_done=done, on_fail=fail))

    def router_clients(self) -> None:
        adapter = self.main.router_adapter()

        def done(clients):
            mine = [c for c in clients if (c.get("mac") or "").upper() == (self.device.mac or "").upper()]
            lines = [f"{c['mac']} · {c.get('ip') or '—'} · {c.get('name') or '—'} · {c.get('band') or '—'}"
                     for c in clients]
            head = (f"{t('Este aparato')}: {t('conectado a')} {mine[0].get('band') or '—'}" if mine else
                    t("Este aparato no aparece ahora en la lista del router."))
            QMessageBox.information(self, APP_NAME, head + "\n\n" + "\n".join(lines[:60]))
        self._threads.append(run_in_thread(self, adapter.clients, on_done=done,
                                           on_fail=lambda m: QMessageBox.warning(self, APP_NAME, m)))


# ============================================================================================ PANEL LATERAL
class DeviceSidePanel(QFrame):
    """Resumen del aparato seleccionado en la lista, con acciones rápidas."""

    def __init__(self, main: "MainWindow"):
        super().__init__()
        self.main = main
        self.device = None
        self._threads = []
        self.setObjectName("card")
        self.setFixedWidth(290)
        self.lay = QVBoxLayout(self)
        self.show_device(None)

    def show_device(self, device) -> None:
        self.device = device
        clear_layout(self.lay)
        if device is None:
            self.lay.addWidget(label(t("Selecciona un aparato para ver sus datos y acciones."), "muted", wrap=True))
            self.lay.addStretch()
            return
        self.lay.addWidget(label(html.escape(device.display_name), "h3"))
        rows = [("IP", device.ip or "—"), ("MAC", device.mac or "—"), (t("Fabricante"), device.vendor or "—"),
                (t("Estado"), t("Activo") if device.online else t("Inactivo"))]
        for k, v in rows:
            self.lay.addWidget(label(f"<span style='opacity:.7'>{k}:</span> {html.escape(str(v))}", wrap=True))
        self.latency = label(f"{t('Latencia')}: —")
        self.lay.addWidget(self.latency)
        acts = [("Ping", self.ping), ("Abrir ficha", lambda: self.main.open_device(device.key)),
                ("Diagnóstico", lambda: self.main.open_device(device.key, "diag")),
                ("Enviar aviso", lambda: self.main.open_device(device.key, "msg")),
                ("Control", lambda: self.main.open_device(device.key, "control"))]
        for text, fn in acts:
            self.lay.addWidget(button(t(text), None, fn))
        self.lay.addStretch()

    def ping(self) -> None:
        d = self.device
        if not d or not d.ip or not self.main.require_real():
            return
        self.latency.setText(f"{t('Latencia')}: …")
        self._threads.append(run_in_thread(
            self, lambda: netdiag.ping_once(d.ip),
            on_done=lambda r: self.latency.setText(f"{t('Latencia')}: " + (f"{r.ms:g} ms" if r.ok else t(r.error))),
            on_fail=lambda m: self.latency.setText(m)))

