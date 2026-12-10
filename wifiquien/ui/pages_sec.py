"""Páginas de «Seguridad»: avisos de la red y revisión del router."""

from __future__ import annotations

import html
import json
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QHBoxLayout, QHeaderView, QInputDialog, QLineEdit, QMessageBox, QVBoxLayout,
)

from wifiquien import APP_NAME, dhcp, dns_check, router_check, router_info, security, upnp
from wifiquien.i18n import t
from wifiquien.ui import theme
from wifiquien.ui.common import Card, Page, Pill, StatusRow, button, clear_layout, colored_item, label, run_in_thread
from wifiquien.ui.pages_net import _table
from wifiquien.util import ago

if TYPE_CHECKING:
    from wifiquien.ui.window import MainWindow


class _Section(Card):
    """Tarjeta de una comprobación: título, estado, explicación, botón y resultados."""

    def __init__(self, icon: str, title: str, explain: str, action_text: str | None = None, on_action=None):
        super().__init__(margins=18, spacing=8)
        top = QHBoxLayout()
        ic = label(icon)
        ic.setStyleSheet("font-size:18pt;")
        top.addWidget(ic)
        top.addWidget(label(t(title), "h2"), 1)
        self.pill = Pill("info", t("Sin comprobar"))
        top.addWidget(self.pill)
        if action_text:
            self.button = button(t(action_text), None, on_action)
            top.addWidget(self.button)
        self.add(top)
        self.add(label(t(explain), "muted", wrap=True))
        self.results = QVBoxLayout()
        self.results.setSpacing(8)
        self.add(self.results)

    def busy(self, text: str) -> None:
        clear_layout(self.results)
        self.results.addWidget(label("⏳  " + t(text), "muted"))
        if hasattr(self, "button"):
            self.button.setEnabled(False)

    def done(self) -> None:
        clear_layout(self.results)
        if hasattr(self, "button"):
            self.button.setEnabled(True)


def _worst(levels) -> str:
    levels = list(levels)
    for lv in ("riesgo", "ojo"):
        if lv in levels:
            return lv
    return "ok" if levels else "info"


class SecurityPage(Page):
    def __init__(self, main: "MainWindow"):
        super().__init__("Seguridad", "Señales de que alguien intenta colarse o espiar en tu red. WifiQuién solo "
                         "observa y pregunta: no ataca ni prueba nada.")
        self.main = main
        self.header.add_action(button(t("Comprobar todo"), "primary", self.check_all))

        self.s_arp = _Section("🕵️", "Suplantación del router",
                              "Si la MAC de tu router cambia de repente, o dos aparatos dicen ser el router, alguien "
                              "podría estar haciéndose pasar por él para espiar tu tráfico (ARP spoofing). Se "
                              "comprueba solo en cada escaneo.",
                              "He cambiado de router", self.trust)
        self.lay.addWidget(self.s_arp)
        self.s_dhcp = _Section("🧭", "Servidores DHCP",
                               "En casa solo el router debería repartir direcciones IP. Si hay dos, puede ser un "
                               "repetidor mal configurado… o alguien desviando tu tráfico. Se envía una sola "
                               "pregunta, como hace cualquier móvil al conectarse.",
                               "Comprobar", self.run_dhcp)
        self.lay.addWidget(self.s_dhcp)
        self.s_dns = _Section("📖", "DNS (la guía de nombres)",
                              "Comprueba a quién pregunta tu equipo por las webs y que las respuestas sean honradas. "
                              "Un DNS manipulado puede llevarte a una web falsa aunque escribas bien la dirección.",
                              "Comprobar", self.run_dns)
        self.lay.addWidget(self.s_dns)
        self.s_upnp = _Section("🚪", "Puertos abiertos hacia Internet (UPnP)",
                               "Consolas, programas de descargas o cámaras pueden abrir puertos del router hacia "
                               "Internet sin avisarte. Aquí se le pregunta al router por esa lista. Solo se lee: "
                               "no se abre ni se cierra nada.",
                               "Comprobar", self.run_upnp)
        self.lay.addWidget(self.s_upnp)
        self.lay.addStretch()

    # ---- acciones
    def check_all(self) -> None:
        self.run_dhcp()
        self.run_dns()
        self.run_upnp()

    def trust(self) -> None:
        gw = next((d for d in self.main.devices if d.is_gateway), None)
        if not self.main.local or not gw or not gw.mac:
            QMessageBox.information(self, APP_NAME, t("Aún no sé cuál es tu router. Haz un escaneo primero."))
            return
        if QMessageBox.question(self, APP_NAME, t("¿Has cambiado tú de router? Guardaré la MAC del router actual "
                                                  "como de confianza y dejaré de avisarte del cambio.")) \
                != QMessageBox.Yes:
            return
        security.trust_current_gateway(self.main.store, str(self.main.local.network), gw.mac)
        self.main.store.set_setting(f"alerts_cleared:{self.main.local.network}", self.main.now_iso())
        self.main.refresh_all()

    def run_dhcp(self) -> None:
        if not self.main.local:
            return
        self.s_dhcp.busy("Preguntando quién reparte las IPs (unos segundos)…")
        local = self.main.local
        run_in_thread(self, dhcp.discover, local.ip, local.mac, on_done=self._dhcp_done,
                      on_fail=self._dhcp_fail)

    def _dhcp_done(self, offers) -> None:
        self.main.dhcp_result = dhcp.verdict(offers, self.main.gateway_ip())
        self.main.dhcp_offers = offers
        self.refresh()
        self.main.refresh_home()

    def _dhcp_fail(self, msg: str) -> None:
        self.main.dhcp_result = ("manual", msg)
        self.refresh()

    def run_dns(self) -> None:
        self.s_dns.busy("Comprobando el DNS…")
        run_in_thread(self, dns_check.check, on_done=self._dns_done,
                      on_fail=lambda m: self._dns_done(None, m))

    def _dns_done(self, rep, error: str | None = None) -> None:
        self.main.dns_items = dns_check.verdict(rep, self.main.gateway_ip()) if rep else [("manual", error or "")]
        self.main.dns_servers = rep.servers if rep else []
        self.refresh()
        self.main.refresh_home()

    def run_upnp(self) -> None:
        if not self.main.local:
            return
        self.s_upnp.busy("Preguntando al router…")
        run_in_thread(self, upnp.list_mappings, self.main.local.ip, on_done=self._upnp_done,
                      on_fail=self._upnp_fail)

    def _upnp_done(self, mappings) -> None:
        self.main.upnp_mappings, self.main.upnp_error = mappings, None
        self.refresh()
        self.main.refresh_home()

    def _upnp_fail(self, msg: str) -> None:
        self.main.upnp_mappings, self.main.upnp_error = None, msg
        self.refresh()

    # ---- pintar
    def refresh(self) -> None:
        m = self.main
        # suplantación
        self.s_arp.done()
        alerts = m.recent_security_alerts()
        if not m.local:
            self.s_arp.pill.set("info", t("Sin comprobar"))
        elif alerts:
            self.s_arp.pill.set("riesgo", t("Aviso"))
            for a in alerts[:6]:
                self.s_arp.results.addWidget(StatusRow("riesgo", ago(a.at).capitalize(), a.detail))
        else:
            gw = next((d for d in m.devices if d.is_gateway), None)
            self.s_arp.pill.set("ok")
            text = (f"{t('Tu router')} ({gw.ip}, MAC {gw.mac}) {t('es el mismo de siempre.')}" if gw and gw.mac
                    else t("Sin avisos."))
            self.s_arp.results.addWidget(label("✅  " + text, wrap=True))

        # DHCP
        self.s_dhcp.done()
        if m.dhcp_result:
            lvl, text = m.dhcp_result
            self.s_dhcp.pill.set(lvl)
            self.s_dhcp.results.addWidget(StatusRow(lvl, t("Resultado"), text))
            for o in getattr(m, "dhcp_offers", []) or []:
                dns = ", ".join(o.dns) if o.dns else "—"
                self.s_dhcp.results.addWidget(label(
                    f"• {t('Servidor')} <b>{o.server}</b> · {t('ofrece')} {o.offered_ip or '—'} · "
                    f"{t('router')} {o.router or '—'} · DNS {dns}", "muted", wrap=True))
        else:
            self.s_dhcp.pill.set("info", t("Sin comprobar"))

        # DNS
        self.s_dns.done()
        if m.dns_items:
            self.s_dns.pill.set(_worst(lv for lv, _ in m.dns_items))
            for lv, text in m.dns_items:
                self.s_dns.results.addWidget(StatusRow(lv, "", text))
        else:
            self.s_dns.pill.set("info", t("Sin comprobar"))

        # UPnP
        self.s_upnp.done()
        if m.upnp_error:
            self.s_upnp.pill.set("ok" if "no responde" in m.upnp_error else "manual",
                                 t("UPnP apagado") if "no responde" in m.upnp_error else None)
            self.s_upnp.results.addWidget(label(m.upnp_error + (
                " " + t("Que el UPnP esté apagado es lo más seguro.") if "no responde" in m.upnp_error else ""),
                "muted", wrap=True))
        elif m.upnp_mappings is not None:
            risky = upnp.risky(m.upnp_mappings)
            if not m.upnp_mappings:
                self.s_upnp.pill.set("ok")
                self.s_upnp.results.addWidget(label("✅  " + t("Ningún aparato ha abierto puertos hacia Internet."),
                                                    wrap=True))
            else:
                self.s_upnp.pill.set("riesgo" if risky else "ojo",
                                     None if risky else t("Revisar"))
                tb = _table(["Puerto en Internet", "Aparato", "Puerto del aparato", "Protocolo", "Programa"])
                tb.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
                names = {d.ip: d.display_name for d in m.devices}
                tb.setRowCount(len(m.upnp_mappings))
                for r, mp in enumerate(m.upnp_mappings):
                    lvl = "riesgo" if mp in risky else None
                    who = names.get(mp.internal_client, "")
                    cells = [str(mp.external_port), f"{mp.internal_client} {('· ' + who) if who else ''}",
                             str(mp.internal_port), mp.protocol, mp.description or "—"]
                    for c, v in enumerate(cells):
                        tb.setItem(r, c, colored_item(v, lvl if c in (0, 2) else None))
                tb.setMinimumHeight(min(60 + 38 * len(m.upnp_mappings), 260))
                self.s_upnp.results.addWidget(tb)
                advice = (t("Los puertos en rojo dan acceso a servicios delicados (Telnet, escritorio remoto, "
                            "compartir archivos…) desde Internet. Ciérralos en ese programa o desactiva UPnP en el "
                            "router.") if risky else
                          t("Son puertos que algún programa abrió para funcionar (descargas, juegos…). Si no "
                            "reconoces el programa, desactiva UPnP en el router."))
                self.s_upnp.results.addWidget(label(advice, "muted", wrap=True))
        else:
            self.s_upnp.pill.set("info", t("Sin comprobar"))


class RouterPage(Page):
    def __init__(self, main: "MainWindow"):
        super().__init__("Revisión del router", "Comprobaciones automáticas de tu router y una lista guiada de lo "
                         "que solo puedes mirar tú. Nunca se prueban contraseñas ni se cambia nada.")
        self.main = main
        self.b_run = self.header.add_action(button(t("Revisar mi router"), "primary", self.run))

        self.model = Card(margins=16)
        mrow = QHBoxLayout()
        from wifiquien.ui import icons

        ic = label()
        ic.setPixmap(icons.pixmap("router", theme.ACCENT, 34))
        mrow.addWidget(ic)
        mt = QVBoxLayout()
        mt.setSpacing(2)
        self.model_name = label(t("Modelo sin identificar"), "h2")
        mt.addWidget(self.model_name)
        self.model_advice = label(t("Pulsa «Revisar mi router» para empezar."), "muted", wrap=True)
        srow = QHBoxLayout()
        self.serial = label("", wrap=True)
        self.serial.setTextInteractionFlags(Qt.TextSelectableByMouse)
        srow.addWidget(self.serial, 1)
        self.b_serial_copy = button(t("Copiar"), None, self.copy_serial)
        srow.addWidget(self.b_serial_copy)
        srow.addWidget(button(t("Escribirlo a mano…"), None, self.edit_serial))
        mrow.addLayout(mt, 1)
        self.model.add(mrow)
        self.model.add(self.model_advice)          # fuera de la fila: los textos largos no se recortan
        self.model.add(srow)
        self.lay.addWidget(self.model)

        self.summary = label("", "h3")
        self.lay.addWidget(self.summary)
        self.list = QVBoxLayout()
        self.list.setSpacing(10)
        self.lay.addLayout(self.list)
        self.lay.addStretch()

    def run(self) -> None:
        if not self.main.local:
            return
        if not self.main.require_real():
            return
        self.b_run.setEnabled(False)
        self.summary.setText("⏳  " + t("Revisando tu router (unos segundos)…"))
        local = self.main.local

        def job():
            facts = router_check.gather(local.ip)
            info = router_info.gather(facts.gateway, local.ip)
            return facts, info

        run_in_thread(self, job, on_done=self._done, on_fail=self._fail)

    def _fail(self, msg: str) -> None:
        self.b_run.setEnabled(True)
        self.summary.setText(f"{t('No se pudo revisar')}: {msg}")

    def _done(self, res) -> None:
        self.b_run.setEnabled(True)
        facts, info = res
        self.main.set_router_results(facts, info)

    # ---- número de serie
    def _serial_key(self) -> str:
        m = self.main
        return f"router_serial:{m.local.network}" if m.local else "router_serial"

    def serial_value(self) -> tuple[str | None, str]:
        info = self.main.router_info
        if info and info.serial_number:
            return info.serial_number, t("lo anuncia el propio router (UPnP)")
        manual = self.main.store.get_setting(self._serial_key(), "")
        if manual:
            return manual, t("escrito a mano")
        return None, ""

    def _show_serial(self) -> None:
        value, source = self.serial_value()
        if value:
            self.serial.setText(f"{t('Número de serie')}: <b>{html.escape(value)}</b> "
                                f"<span style='opacity:.7'>({source})</span>")
        elif self.main.router_info is None:
            self.serial.setText(f"{t('Número de serie')}: {t('pulsa «Revisar mi router»')}")
        else:
            self.serial.setText(f"{t('Número de serie')}: " + t(
                "tu router no lo publica (UPnP desactivado o no lo incluye). Viene en la pegatina de debajo del "
                "router: puedes escribirlo a mano."))
        self.b_serial_copy.setEnabled(bool(value))

    def copy_serial(self) -> None:
        value, _src = self.serial_value()
        if value:
            QApplication.clipboard().setText(value)

    def edit_serial(self) -> None:
        cur = self.main.store.get_setting(self._serial_key(), "")
        text, ok = QInputDialog.getText(
            self, APP_NAME, t("Número de serie del router (de la pegatina; vacío para borrarlo):"), QLineEdit.Normal, cur)
        if ok:
            self.main.store.set_setting(self._serial_key(), router_info.clean_serial(text) or "")
            self._show_serial()

    def refresh(self) -> None:
        m = self.main
        info = m.router_info
        if info:
            self.model_name.setText(info.summary or t("Modelo sin identificar"))
            self.model_advice.setText(router_info.advice(info))
        self._show_serial()
        clear_layout(self.list)
        if not m.router_checks:
            return
        done = m.router_done_ids()
        s = router_check.summary(m.router_checks, done)
        self.summary.setText(
            f"<span style='color:{theme.ACCENT}'>{s['ok']} {t('bien')}</span> · "
            f"<span style='color:{theme.WARN}'>{s['ojo']} {t('a revisar')}</span> · "
            f"<span style='color:{theme.DANGER}'>{s['riesgo']} {t('riesgo')}</span> · "
            f"<span style='color:{theme.INFO}'>{s['manual']} {t('por comprobar tú')}</span>")
        order = {"riesgo": 0, "ojo": 1, "manual": 2, "ok": 3}
        for c in sorted(m.router_checks, key=lambda c: (order.get("ok" if c.id in done else c.status, 9))):
            is_done = c.id in done
            lvl = "ok" if is_done else c.status
            extra = ""
            if c.fix:
                extra = (t("Consejo") if c.status == router_check.OK else t("Cómo arreglarlo")) + ": " + c.fix
            row = StatusRow(lvl, c.title, c.detail, extra)
            if c.status == router_check.MANUAL:
                cb = QCheckBox(t("Ya lo he comprobado"))
                cb.setChecked(is_done)
                cb.toggled.connect(lambda checked, cid=c.id: self.toggle(cid, checked))
                row.layout().addWidget(cb)
            self.list.addWidget(row)

    def toggle(self, check_id: str, checked: bool) -> None:
        done = self.main.router_done_ids()
        done.add(check_id) if checked else done.discard(check_id)
        self.main.store.set_setting("router_done", json.dumps(sorted(done)))
        QTimer.singleShot(0, self.main.refresh_all)
