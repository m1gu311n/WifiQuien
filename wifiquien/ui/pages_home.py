"""Inicio: el estado de tu red de un vistazo y qué conviene hacer."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QVBoxLayout, QWidget

from wifiquien import monitor, router_check, speedtest, wifi_quality
from wifiquien.i18n import t
from wifiquien.ui import theme
from wifiquien.ui.common import Card, Page, Pill, StatCard, button, clear_layout, label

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
    if unknown:
        out.append(Advice("ojo", f"{len(unknown)} {t('aparato(s) sin identificar')}",
                          t("Ábrelos, ponles nombre y márcalos como tuyos si los reconoces. Así WifiQuién "
                            "solo te avisará de lo que de verdad es nuevo."), "devices", t("Revisar")))
    w = main.wifi_status
    if w and w.connected and w.signal is not None and w.signal < 50:
        out.append(Advice("ojo", t("La señal del wifi es floja"),
                          wifi_quality.advice(w)[0] if wifi_quality.advice(w) else "", "wifi", t("Ver wifi")))
    if not main.router_checks:
        out.append(Advice("manual", t("Revisa la seguridad de tu router"),
                          t("Tarda unos segundos y no toca nada: mira el cifrado del wifi, Telnet, UPnP…"),
                          "router", t("Revisar router")))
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
        super().__init__("Inicio", "")
        self.main = main
        self.header.title.setText(t("Preparando tu red…"))

        grid = QGridLayout()
        grid.setSpacing(14)
        self.c_devices = StatCard("💻", "Dispositivos")
        self.c_wifi = StatCard("📶", "Wifi")
        self.c_internet = StatCard("🌐", "Internet")
        self.c_speed = StatCard("⚡", "Velocidad")
        self.c_security = StatCard("🛡️", "Seguridad")
        self.c_router = StatCard("📡", "Router")
        cards = [(self.c_devices, "devices"), (self.c_wifi, "wifi"), (self.c_internet, "connection"),
                 (self.c_speed, "connection"), (self.c_security, "security"), (self.c_router, "router")]
        for i, (card, page) in enumerate(cards):
            card.clicked.connect(lambda p=page: self.main.go(p))
            grid.addWidget(card, i // 3, i % 3)
        self.lay.addLayout(grid)

        self.todo = Card(t("Lo que te recomendamos"),
                         t("Ordenado de más a menos importante. Pulsa el botón para ir directamente."))
        self.todo_list = QVBoxLayout()
        self.todo_list.setSpacing(0)
        self.todo.add(self.todo_list)
        self.lay.addWidget(self.todo)
        self.lay.addStretch()

    def refresh(self) -> None:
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

        # titular
        if not m.local:
            self.header.title.setText(t("Preparando tu red…"))
        elif m.scanning and not devs:
            self.header.title.setText(t("Escaneando tu red…"))
        elif worst == "riesgo":
            self.header.title.setText(t("Hay algo que revisar en tu red"))
        elif worst == "ojo":
            self.header.title.setText(t("Tu red está bien, con algún detalle"))
        else:
            self.header.title.setText(t("Tu red está bien"))
        color = {"riesgo": theme.DANGER, "ojo": theme.WARN}.get(worst, theme.TEXT)
        self.header.title.setStyleSheet(f"color:{color};")
        if m.local:
            last = m.store.last_scan(str(m.local.network))
            when = f" · {t('último escaneo')} {last['at'][11:16]}" if last else ""
            ssid = f" · {m.wifi_status.ssid}" if m.wifi_status and m.wifi_status.connected else ""
            self.header.description.setText(f"{t('Red')} {m.local.network}{ssid}{when}")
            self.header.description.show()

        # tarjetas
        new = sum(d.is_new for d in devs)
        unknown = sum(not d.known for d in devs)
        if devs:
            detail = (f"{new} {t('nuevo(s)')}" if new else
                      (f"{unknown} {t('sin identificar')}" if unknown else t("Todos conocidos")))
            self.c_devices.update_card(str(len(devs)), detail,
                                       "riesgo" if new else ("ojo" if unknown else "ok"),
                                       t("Nuevo") if new else (t("Revisar") if unknown else t("Bien")))
        else:
            self.c_devices.update_card("—", t("Escaneando…") if m.scanning else t("Sin escanear"), "info", "—")

        w = m.wifi_status
        if w and w.connected:
            lvl = "ok" if (w.signal or 0) >= 50 else ("ojo" if (w.signal or 0) >= 30 else "riesgo")
            self.c_wifi.update_card(f"{w.signal}%", f"{t('Señal')} {t(wifi_quality.signal_words(w.signal))} · "
                                    f"{w.band or ''} · {t('canal')} {w.channel}", lvl)
        elif w:
            self.c_wifi.update_card(t("Cable"), t("No estás conectado por wifi."), "info", t("Info"))
        else:
            self.c_wifi.update_card("—", t("Midiendo…"), "info", "—")

        c = m.conn_state
        if c:
            lvl = {monitor.OK: "ok", monitor.NO_INTERNET: "riesgo", monitor.NO_RED: "riesgo"}[c.status]
            value = f"{c.internet_ms:.0f} ms" if c.internet_ms is not None else t("Sin conexión")
            self.c_internet.update_card(value, t(c.text), lvl, t("Funciona") if lvl == "ok" else t("Caído"))
        elif m.store.get_setting("monitor", "0") == "1":
            self.c_internet.update_card("—", t("Comprobando…"), "info", "—")
        else:
            self.c_internet.update_card("—", t("Pulsa para comprobar si hay Internet y cuánto tarda."),
                                        "manual", t("Sin comprobar"))

        s = m.last_speed
        if s and s.down_mbps:
            self.c_speed.update_card(f"{s.down_mbps:.0f} Mbps",
                                     f"↓ {t(speedtest.speed_words(s.down_mbps)).split(':')[0]} · "
                                     f"↑ {s.up_mbps or 0:.0f} Mbps · "
                                     f"{s.at[8:10]}/{s.at[5:7]} {s.at[11:16]}", "ok", t("Medida"))
        else:
            self.c_speed.update_card("—", t("Pulsa para medir la velocidad (opcional)."), "manual", t("Sin medir"))

        alerts = m.recent_security_alerts()
        if alerts:
            self.c_security.update_card(str(len(alerts)), alerts[0].detail[:90] + "…", "riesgo", t("Aviso"))
        elif m.local:
            extra = []
            if m.dhcp_result:
                extra.append("DHCP " + ("✓" if m.dhcp_result[0] in ("ok", "manual") else "⚠"))
            if m.dns_items:
                extra.append("DNS " + ("✓" if all(lv != "riesgo" for lv, _ in m.dns_items) else "⚠"))
            self.c_security.update_card(t("Sin avisos"), " · ".join(extra) or t("Vigilando la suplantación del router."),
                                        "ok")
        else:
            self.c_security.update_card("—", "", "info", "—")

        if m.router_checks:
            sm = router_check.summary(m.router_checks, m.router_done_ids())
            lvl = "riesgo" if sm["riesgo"] else ("ojo" if sm["ojo"] else "ok")
            model = m.router_info.summary if m.router_info and m.router_info.summary else ""
            self.c_router.update_card(f"{sm['ok']}/{len(m.router_checks)}",
                                      f"{t('comprobaciones bien')}{' · ' + model if model else ''}", lvl)
        else:
            self.c_router.update_card("—", t("Pulsa para revisar tu router (no toca nada)."), "manual", t("Sin revisar"))

        # recomendaciones
        clear_layout(self.todo_list)
        if not recs:
            self.todo_list.addWidget(label("✅  " + t("Nada pendiente. Tu red está en orden."), "muted"))
        for i, r in enumerate(recs[:7]):
            row = QWidget()
            rl = QHBoxLayout(row)
            rl.setContentsMargins(0, 10, 0, 10)
            dot = label("●")
            dot.setStyleSheet(f"color:{theme.LEVELS[r.level][0]}; font-size:13pt;")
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
                row.setStyleSheet(f"QWidget#todoRow {{ border-top:1px solid {theme.BORDER}; }}")
                row.setObjectName("todoRow")
            self.todo_list.addWidget(row)
