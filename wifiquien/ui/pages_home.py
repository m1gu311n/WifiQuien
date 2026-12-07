"""Inicio: el estado de tu red de un vistazo y qué conviene hacer."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QVBoxLayout, QWidget

from wifiquien import monitor, router_check, speedtest, wifi_quality
from wifiquien.i18n import t
from wifiquien.ui import icons, theme
from wifiquien.ui.charts import LineChart
from wifiquien.ui.common import Card, Page, Pill, ScoreRing, SeverityPill, StatCard, button, clear_layout, label

if TYPE_CHECKING:
    from wifiquien.ui.window import MainWindow


@dataclass
class Advice:
    level: str
    title: str
    text: str
    page: str
    action: str


def recommendations(main: "MainWindow") -> list[Advice]:
    """Lo que conviene hacer, de lo más urgente a lo menos."""
    out: list[Advice] = []
    devs = main.devices
    new = [d for d in devs if d.is_new]
    unknown = [d for d in devs if not d.known and not d.is_new]
    alerts = main.recent_security_alerts()
    if alerts:
        out.append(Advice("riesgo", t("Hay un aviso de seguridad"), alerts[0].detail[:220],
                          "security", t("Ver seguridad")))
    if new:
        names = ", ".join(d.display_name if d.display_name != "Sin nombre" else (d.vendor or d.ip) for d in new[:3])
        out.append(Advice("riesgo", f"{len(new)} {t('aparato(s) nuevo(s) en tu wifi')}",
                          f"{names}. {t('Si no lo reconoces, cambia la contraseña del wifi.')}",
                          "devices", t("Ver dispositivos")))
    if main.dhcp_result and main.dhcp_result[0] == "riesgo":
        out.append(Advice("riesgo", t("Hay más de un servidor DHCP"), main.dhcp_result[1], "security",
                          t("Ver seguridad")))
    if main.conn_state and main.conn_state.status != monitor.OK:
        out.append(Advice("riesgo", t("Problema de conexión"), t(main.conn_state.text), "connection",
                          t("Ver conexión")))
    if main.router_checks:
        bad = [c for c in main.router_checks if c.status == router_check.RISK]
        if bad:
            out.append(Advice("riesgo", f"{t('Tu router tiene')} {len(bad)} {t('riesgo(s)')}",
                              "; ".join(c.title for c in bad[:3]), "router", t("Ver router")))
    risky_upnp = main.risky_upnp()
    if risky_upnp:
        out.append(Advice("ojo", t("Puertos delicados abiertos hacia Internet"),
                          ", ".join(f"{m.external_port}→{m.internal_client}" for m in risky_upnp[:3]),
                          "security", t("Ver seguridad")))
    if main.local:
        hi = [a for a in main.alerts.list(str(main.local.network), only_open=True) if a.rank >= 3]
        if hi:
            out.append(Advice("riesgo", f"{len(hi)} {t('alerta(s) importantes sin revisar')}", t(hi[0].title),
                              "alerts", t("Ver alertas")))
    if unknown:
        out.append(Advice("ojo", f"{len(unknown)} {t('aparato(s) sin identificar')}",
                          t("Ábrelos, ponles nombre y márcalos como tuyos si los reconoces. Así WifiQuién "
                            "solo te avisará de lo que de verdad es nuevo."), "intrusion", t("Revisar")))
    w = main.wifi_status
    if w and w.connected and w.signal is not None and w.signal < 50:
        out.append(Advice("ojo", t("La señal del wifi es floja"),
                          wifi_quality.advice(w)[0] if wifi_quality.advice(w) else "", "wifi", t("Ver wifi")))
    if main.audit_result is None:
        out.append(Advice("manual", t("Haz la auditoría de seguridad"),
                          t("Tarda unos segundos y no toca nada: revisa el router, el wifi, el DHCP, el DNS y los "
                            "puertos abiertos, y te da una nota."), "audit", t("Auditar")))
    elif main.audit_result.score < 75:
        out.append(Advice("ojo", f"{t('Seguridad')}: {main.audit_result.score}/100",
                          t("La auditoría ha encontrado riesgos con solución."), "audit", t("Ver riesgos")))
    if main.store.get_setting("monitor", "0") != "1":
        out.append(Advice("manual", t("Activa la vigilancia de la conexión"),
                          t("Así sabrás cuándo se corta Internet y si es culpa tuya o de la operadora."),
                          "connection", t("Activar")))
    if main.last_speed is None:
        out.append(Advice("manual", t("Mide la velocidad de tu conexión"),
                          t("Para saber si te llega lo que pagas (usa un servidor de Cloudflare)."),
                          "connection", t("Medir")))
    return out


class HomePage(Page):
    def __init__(self, main: "MainWindow"):
        super().__init__("Panel de control", "")
        self.main = main
        self.header.title.setText(t("Panel de control"))

        # estado general
        self.hero = Card(margins=18, clickable=True)
        self.hero.clicked.connect(lambda: self.main.go("audit"))
        hrow = QHBoxLayout()
        hrow.setSpacing(16)
        self.hero_icon = label()
        hrow.addWidget(self.hero_icon, 0, Qt.AlignTop)
        hcol = QVBoxLayout()
        hcol.setSpacing(3)
        hcol.addWidget(label(t("ESTADO GENERAL DE LA RED"), "eyebrow"))
        self.hero_title = label(t("Preparando tu red…"), "h1")
        hcol.addWidget(self.hero_title)
        self.hero_sub = label("", "muted", wrap=True)
        hcol.addWidget(self.hero_sub)
        hrow.addLayout(hcol, 1)
        self.ring = ScoreRing(96)
        self.ring.setToolTip(t("Puntuación de la auditoría de seguridad"))
        hrow.addWidget(self.ring, 0, Qt.AlignVCenter)
        self.hero.add(hrow)
        self.lay.addWidget(self.hero)

        grid = QGridLayout()
        grid.setSpacing(12)
        self.c_devices = StatCard("devices", "Dispositivos")
        self.c_unknown = StatCard("intrusion", "Desconocidos")
        self.c_wifi = StatCard("wifi", "Señal wifi")
        self.c_latency = StatCard("speed", "Latencia")
        self.c_speed = StatCard("download", "Velocidad contratada")
        self.c_traffic = StatCard("traffic", "Consumo hoy")
        self.c_security = StatCard("audit", "Seguridad")
        self.c_router = StatCard("router", "Router")
        cards = [(self.c_devices, "devices"), (self.c_unknown, "intrusion"), (self.c_wifi, "wifi"),
                 (self.c_latency, "connection"), (self.c_speed, "connection"), (self.c_traffic, "traffic"),
                 (self.c_security, "audit"), (self.c_router, "router")]
        for i, (card, page) in enumerate(cards):
            card.clicked.connect(lambda p=page: self.main.go(p))
            grid.addWidget(card, i // 4, i % 4)
        self.lay.addLayout(grid)

        charts = QHBoxLayout()
        charts.setSpacing(12)
        lat = Card(t("Latencia (últimas 6 horas)"), clickable=True)
        lat.clicked.connect(lambda: self.main.go("connection"))
        self.lat_chart = LineChart("ms", t("Activa la vigilancia de la conexión para ver la latencia."))
        self.lat_chart.setMinimumHeight(170)
        lat.add(self.lat_chart)
        charts.addWidget(lat, 1)
        bw = Card(t("Ancho de banda en tiempo real"), clickable=True)
        bw.clicked.connect(lambda: self.main.go("traffic"))
        self.bw_chart = LineChart("Mb/s", t("Midiendo…"), fmt=lambda v: f"{v:.1f}".replace(".", ","), min_y=1.0,
                                  fill=True)
        self.bw_chart.setMinimumHeight(170)
        bw.add(self.bw_chart)
        self.bw_note = label("", "small")
        bw.add(self.bw_note)
        charts.addWidget(bw, 1)
        self.lay.addLayout(charts)

        lists = QHBoxLayout()
        lists.setSpacing(12)
        self.alerts_card = Card(t("Alertas recientes"))
        self.alerts_list = QVBoxLayout()
        self.alerts_list.setSpacing(6)
        self.alerts_card.add(self.alerts_list)
        more = button(t("Ver todas las alertas"), "link", lambda: self.main.go("alerts"))
        self.alerts_card.add(more)
        lists.addWidget(self.alerts_card, 1)
        self.activity_card = Card(t("Actividad reciente"))
        self.activity_list = QVBoxLayout()
        self.activity_list.setSpacing(6)
        self.activity_card.add(self.activity_list)
        self.activity_card.add(button(t("Ver historial"), "link", lambda: self.main.go("history")))
        lists.addWidget(self.activity_card, 1)
        self.lay.addLayout(lists)

        self.todo = Card(t("Lo que te recomendamos"),
                         t("Ordenado de más a menos importante. Pulsa el botón para ir directamente."))
        self.todo_list = QVBoxLayout()
        self.todo_list.setSpacing(0)
        self.todo.add(self.todo_list)
        self.lay.addWidget(self.todo)
        self.lay.addStretch()
        main.traffic.updated.connect(self._traffic_tick)

    def _traffic_tick(self) -> None:
        if self.isVisible():
            self._refresh_traffic()

    def _refresh_traffic(self) -> None:
        from datetime import datetime, timedelta

        from wifiquien import traffic

        mon = self.main.traffic
        scope = traffic.INTERNET if mon.live[traffic.INTERNET] else traffic.LOCAL
        pts = list(mon.live[scope])
        now = datetime.now()
        n = len(pts)
        down = [(now - timedelta(seconds=5 * (n - 1 - i)), v[0] / 1e6) for i, v in enumerate(pts)]
        up = [(now - timedelta(seconds=5 * (n - 1 - i)), v[1] / 1e6) for i, v in enumerate(pts)]
        self.bw_chart.set_series([(t("Descarga"), theme.ACCENT, down), (t("Subida"), theme.INFO, up)] if pts else [])
        self.bw_note.setText(t("Toda la casa, según el router") if scope == traffic.INTERNET
                             else t("Este equipo (el router no da contadores)") if pts else "")
        cur = mon.current.get(traffic.INTERNET)
        if self.main.local:
            rx, tx, secs = self.main.store.traffic_total(str(self.main.local.network), traffic.INTERNET, 24)
            now_txt = f"↓ {traffic.human_rate(cur.down_bps)} ↑ {traffic.human_rate(cur.up_bps)}" if cur else ""
            if secs > 0 or cur:
                self.c_traffic.update_card(traffic.human_bytes(rx + tx), now_txt or t("toda la casa"), "info",
                                           t("Medido"))
            else:
                err = mon.router_error
                self.c_traffic.update_card("—", t(err) if err else t("Midiendo…"), "ojo" if err else "info",
                                           t("Sin datos") if err else "—")

    def refresh(self) -> None:
        from wifiquien import db
        from wifiquien import alerts as A

        m = self.main
        devs = m.devices
        recs = recommendations(m)
        worst = "ok"
        for r in recs:
            if r.level == "riesgo":
                worst = "riesgo"
                break
            if r.level == "ojo":
                worst = "ojo"
        net = str(m.local.network) if m.local else None

        # titular
        if not m.local:
            title = t("Preparando tu red…")
        elif m.scanning and not devs:
            title = t("Escaneando tu red…")
        elif worst == "riesgo":
            title = t("Hay algo que revisar en tu red")
        elif worst == "ojo":
            title = t("Tu red está bien, con algún detalle")
        else:
            title = t("Tu red está bien")
        self.hero_title.setText(title)
        color = {"riesgo": theme.DANGER, "ojo": theme.WARN}.get(worst, theme.ACCENT)
        self.hero_icon.setPixmap(icons.pixmap("intrusion" if worst != "ok" else "logo", color, 44))
        self.hero_title.setStyleSheet(f"color:{color if worst != 'ok' else theme.TEXT};")
        if m.local:
            last = m.store.last_scan(net)
            parts = [f"{t('Red')} {m.local.network}"]
            if m.wifi_status and m.wifi_status.connected:
                parts.append(m.wifi_status.ssid or "")
            if last:
                parts.append(f"{t('último escaneo')} {last['at'][11:16]}")
            parts.append(t("vigilancia activa") if m.alerts_enabled() else t("vigilancia en pausa"))
            open_n = m.alerts.open_count(net)
            if open_n:
                parts.append(f"{open_n} {t('alerta(s) sin revisar')}")
            self.hero_sub.setText("  ·  ".join(p for p in parts if p))
        self.ring.set_score(m.audit_result.score if m.audit_result else None)

        # tarjetas
        new = [d for d in devs if d.is_new]
        untrusted = [d for d in devs if d.online and not d.trusted and not d.known]
        if devs:
            self.c_devices.update_card(str(len(devs)), f"{t('conectados ahora')} · {len(new)} {t('nuevo(s)')}" if new
                                       else t("conectados ahora"), "riesgo" if new else "ok",
                                       t("Nuevo") if new else t("Bien"))
            self.c_unknown.update_card(str(len(untrusted)), t("sin marcar como conocidos") if untrusted
                                       else t("todos identificados"), "ojo" if untrusted else "ok",
                                       t("Revisar") if untrusted else t("Bien"))
        else:
            for c in (self.c_devices, self.c_unknown):
                c.update_card("—", t("Escaneando…") if m.scanning else t("Sin escanear"), "info", "—")

        w = m.wifi_status
        if w and w.connected:
            lvl = "ok" if (w.signal or 0) >= 50 else ("ojo" if (w.signal or 0) >= 30 else "riesgo")
            self.c_wifi.update_card(f"{w.signal}%", f"{t(wifi_quality.signal_words(w.signal))} · "
                                    f"{w.band or ''} · {t('canal')} {w.channel}", lvl)
        elif w:
            self.c_wifi.update_card(t("Cable"), t("Este equipo no usa wifi."), "info", t("Info"))
        else:
            self.c_wifi.update_card("—", t("Midiendo…"), "info", "—")

        c = m.conn_state
        if c:
            lvl = {monitor.OK: "ok", monitor.NO_INTERNET: "riesgo", monitor.NO_RED: "riesgo"}[c.status]
            value = f"{c.internet_ms:.0f} ms" if c.internet_ms is not None else t("Sin conexión")
            router = f"{t('router')} {c.router_ms:.0f} ms · " if c.router_ms is not None else ""
            self.c_latency.update_card(value, f"{router}{t('Internet (1.1.1.1)')}", lvl,
                                       t("Funciona") if lvl == "ok" else t("Caído"))
        elif m.store.get_setting("monitor", "0") == "1":
            self.c_latency.update_card("—", t("Comprobando…"), "info", "—")
        else:
            self.c_latency.update_card("—", t("Pulsa para comprobar la conexión."), "manual", t("Sin comprobar"))

        s = m.last_speed
        if s and s.down_mbps:
            self.c_speed.update_card(f"↓ {s.down_mbps:.0f} Mbps", f"↑ {s.up_mbps or 0:.0f} Mbps · "
                                     f"{t('medido el')} {s.at[8:10]}/{s.at[5:7]} {s.at[11:16]}", "ok", t("Medida"))
        else:
            self.c_speed.update_card("—", t("Prueba opcional (usa Cloudflare)."), "manual", t("Sin medir"))

        if m.audit_result:
            r = m.audit_result
            lvl = "ok" if r.score >= 75 else "ojo" if r.score >= 50 else "riesgo"
            pending = len([f for f in r.risks if f.status == "pendiente"])
            self.c_security.update_card(f"{r.score}/100", f"{t(r.grade)} · {pending} {t('riesgo(s) pendiente(s)')}",
                                        lvl, t(r.grade))
        elif m.recent_security_alerts():
            self.c_security.update_card(t("Aviso"), m.recent_security_alerts()[0].detail[:80] + "…", "riesgo",
                                        t("Riesgo"))
        else:
            self.c_security.update_card("—", t("Pulsa para hacer la auditoría."), "manual", t("Sin auditar"))

        if m.router_checks:
            sm = router_check.summary(m.router_checks, m.router_done_ids())
            lvl = "riesgo" if sm["riesgo"] else ("ojo" if sm["ojo"] else "ok")
            model = m.router_info.summary if m.router_info and m.router_info.summary else t("Modelo sin identificar")
            self.c_router.update_card(model, f"{sm['ok']}/{len(m.router_checks)} {t('comprobaciones bien')}", lvl)
        else:
            self.c_router.update_card("—", t("Pulsa para revisarlo (no toca nada)."), "manual", t("Sin revisar"))

        # gráficas
        if net:
            from datetime import datetime

            lat = m.store.latency(net, 6)
            pts_r = [(datetime.fromisoformat(x.at), x.router_ms) for x in lat]
            pts_i = [(datetime.fromisoformat(x.at), x.internet_ms) for x in lat]
            self.lat_chart.set_series([(t("Router"), theme.INFO, pts_r), ("Internet", theme.ACCENT, pts_i)]
                                      if lat else [])
        self._refresh_traffic()

        # alertas y actividad
        clear_layout(self.alerts_list)
        rows = m.alerts.list(net, limit=5) if net else []
        if not rows:
            self.alerts_list.addWidget(label(t("Sin alertas."), "muted"))
        for a in rows:
            line = QHBoxLayout()
            line.addWidget(SeverityPill(a.severity))
            txt = label(f"{t(a.title)}  <span style='color:{theme.MUTED}'>· {a.at[8:10]}/{a.at[5:7]} {a.at[11:16]}</span>")
            line.addWidget(txt, 1)
            self.alerts_list.addLayout(line)
        clear_layout(self.activity_list)
        evs = m.store.events(net, 6) if net else []
        kinds = {db.NEW: ("🆕", "Nuevo aparato"), db.JOINED: ("→", "Se conecta"), db.LEFT: ("←", "Se desconecta"),
                 db.PORTS: ("🔌", "Puertos"), db.IP_CHANGE: ("↔", "Cambio de IP"), db.MAC_CHANGE: ("↔", "Cambio de MAC"),
                 db.CONFIG: ("⚙", "Ajuste"), db.AUDIT: ("✓", "Auditoría"), db.BLOCK: ("⛔", "Bloqueo"),
                 db.UNBLOCK: ("✓", "Desbloqueo")}
        if not evs:
            self.activity_list.addWidget(label(t("Sin actividad todavía."), "muted"))
        for e in evs:
            ic, name = kinds.get(e.kind, ("•", e.kind))
            who = e.name if e.key else (e.detail or "")
            self.activity_list.addWidget(label(
                f"{ic}  <b>{t(name)}</b> · {who[:60]}  <span style='color:{theme.MUTED}'>{e.at[11:16]}</span>"))

        # recomendaciones
        clear_layout(self.todo_list)
        if not recs:
            self.todo_list.addWidget(label("✅  " + t("Nada pendiente. Tu red está en orden."), "muted"))
        for i, r in enumerate(recs[:6]):
            row = QWidget()
            rl = QHBoxLayout(row)
            rl.setContentsMargins(0, 10, 0, 10)
            dot = label("●")
            dot.setStyleSheet(f"color:{theme.LEVELS[r.level][0]}; font-size:12pt;")
            dot.setAlignment(Qt.AlignTop)
            rl.addWidget(dot)
            texts = QVBoxLayout()
            texts.setSpacing(2)
            texts.addWidget(label(r.title, "h3", wrap=True))
            if r.text:
                texts.addWidget(label(r.text, "muted", wrap=True))
            rl.addLayout(texts, 1)
            rl.addWidget(Pill(r.level))
            rl.addWidget(button(r.action, "primary" if r.level == "riesgo" else None,
                                lambda _=False, p=r.page: self.main.go(p)))
            if i:
                row.setObjectName("todoRow")
                row.setStyleSheet(f"QWidget#todoRow {{ border-top:1px solid {theme.LINE}; }}")
            self.todo_list.addWidget(row)
