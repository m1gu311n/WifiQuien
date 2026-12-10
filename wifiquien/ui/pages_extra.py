"""Piezas de la 0.5.0: calidad de la línea, expediente para la operadora, seguridad del wifi, QR de invitados,
personas, reservas de IP, seguridad de este equipo, laboratorio, capturas .pcap, modo profesor, MQTT,
asistente de bienvenida y búsqueda global (Ctrl+K)."""

from __future__ import annotations

import json
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QProgressBar, QSpinBox, QSplitter, QStackedWidget,
    QTextBrowser, QVBoxLayout, QWidget,
)

from wifiquien import (
    APP_NAME, dns_bench, host_security, i18n, isp_report, lab, linequality, mqtt, pcap, public_ip, qr,
    reservations, secret, teacher, wifi_safety,
)
from wifiquien.i18n import t
from wifiquien.ui import theme
from wifiquien.ui.common import Card, Notice, Page, Pill, button, clear_layout, colored_item, label, run_in_thread
from wifiquien.ui.pages_net import _table

if TYPE_CHECKING:
    from wifiquien.ui.window import MainWindow

SEV_LEVEL = {"critica": "riesgo", "alta": "riesgo", "media": "ojo", "baja": "ojo", "info": "ok"}


def _stretch(table) -> None:
    table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)


# =========================================================================== conexión
class LineQualityCard(Card):
    """Pérdida de paquetes y jitter, prueba de saturación y comparador de DNS."""

    def __init__(self, main: "MainWindow"):
        super().__init__(t("Calidad de la línea"), t("Pérdida de paquetes, jitter (variación de la respuesta) y cómo "
                                                    "se comporta la conexión cuando está llena."))
        self.main = main
        self.summary = label("", wrap=True)
        self.add(self.summary)
        self.level = Pill("info", "—")
        row = QHBoxLayout()
        row.addWidget(self.level)
        row.addStretch()
        self.b_bloat = button(t("Prueba de saturación (bufferbloat)"), None, self.run_bloat)
        self.b_dns = button(t("Comparar DNS"), None, self.run_dns)
        row.addWidget(self.b_bloat)
        row.addWidget(self.b_dns)
        self.add(row)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.hide()
        self.add(self.bar)
        self.result = label("", wrap=True)
        self.result.setTextFormat(Qt.RichText)
        self.add(self.result)
        self.add(Notice(t("Opcional. La pérdida y el jitter salen de los pings de la vigilancia (a 1.1.1.1). La prueba "
                          "de saturación descarga datos de relleno de <b>speed.cloudflare.com</b> unos 10 segundos "
                          "mientras hace ping. «Comparar DNS» pregunta por 5 webs conocidas a tu DNS y a Cloudflare, "
                          "Google y Quad9: verán tu IP pública, pero ningún dato tuyo."), "info", "🔒"))

    def refresh(self) -> None:
        if not self.main.local:
            return
        lat = self.main.store.latency(str(self.main.local.network), 24)
        losses = [x.loss_pct for x in lat if x.loss_pct is not None]
        jits = [x.jitter_ms for x in lat if x.jitter_ms is not None]
        c = self.main.conn_state
        parts = []
        if c and c.loss_pct is not None:
            parts.append(f"{t('Ahora')}: {t('pérdida')} <b>{c.loss_pct:.0f} %</b>, jitter "
                         f"<b>{c.jitter_ms if c.jitter_ms is not None else '—'} ms</b>")
        if losses:
            parts.append(f"{t('Últimas 24 h')}: {t('pérdida media')} {sum(losses) / len(losses):.1f} %, "
                         f"jitter {(sum(jits) / len(jits)) if jits else 0:.1f} ms ({len(losses)} {t('medidas')})")
        if not parts:
            self.summary.setText(t("Aún no hay medidas. Activa la vigilancia o pulsa «Comprobar ahora»."))
            self.level.set("info", "—")
            return
        self.summary.setText(" · ".join(parts))
        q = linequality.LineQuality(sent=100, received=100 - round(sum(losses) / len(losses)) if losses else 100,
                                    avg_ms=None, jitter_ms=(sum(jits) / len(jits)) if jits else None)
        lvl, text = linequality.quality_words(q)
        self.level.set(lvl, t({"ok": "Estable", "ojo": "Mejorable", "riesgo": "Inestable"}[lvl]))
        self.level.setToolTip(t(text))

    def run_bloat(self) -> None:
        if not self.main.require_real():
            return
        self.b_bloat.setEnabled(False)
        self.bar.show()
        self.bar.setRange(0, 100)
        self.result.setText(t("Midiendo la latencia en reposo y con la línea llena… (unos 15 segundos)"))
        self._th = run_in_thread(self, linequality.bufferbloat_test, on_done=self._bloat_done,
                                 on_fail=self._fail, on_progress=lambda d, n: self.bar.setValue(d))

    def _bloat_done(self, r: linequality.BloatResult) -> None:
        self.b_bloat.setEnabled(True)
        self.bar.hide()
        color = {"A+": theme.ACCENT, "A": theme.ACCENT, "B": theme.ACCENT, "C": theme.WARN}.get(r.grade, theme.DANGER)
        down = f" · {t('bajada durante la prueba')} {r.down_mbps} Mbps" if r.down_mbps else ""
        self.result.setText(
            f"<span style='font-size:20pt; font-weight:700; color:{color}'>{r.grade}</span> &nbsp; "
            f"{t('En reposo')}: <b>{r.idle_ms or '—'} ms</b> · {t('con la línea llena')}: <b>{r.loaded_ms or '—'} ms</b>"
            f" (+{r.increase_ms if r.increase_ms is not None else '—'} ms){down}<br>{t(linequality.GRADE_TEXT[r.grade])}")

    def run_dns(self) -> None:
        if not self.main.require_real():
            return
        self.b_dns.setEnabled(False)
        self.bar.show()
        self.bar.setRange(0, 100)
        self.result.setText(t("Preguntando a los servidores DNS…"))
        from wifiquien.dns_check import system_servers

        servers = dns_bench.servers_to_test(self.main.dns_servers or system_servers(), self.main.gateway_ip())
        self._th = run_in_thread(self, dns_bench.bench, servers, on_done=self._dns_done, on_fail=self._fail,
                                 on_progress=lambda d, n: self.bar.setValue(int(100 * d / max(1, n))))

    def _dns_done(self, results) -> None:
        self.b_dns.setEnabled(True)
        self.bar.hide()
        rows = "".join(
            f"<tr><td>{t(r.label)}</td><td style='font-family:Consolas'>{r.server}</td>"
            f"<td align='right'><b>{r.median_ms if r.median_ms is not None else '—'}</b> ms</td>"
            f"<td>{(str(r.failures) + ' ' + t('sin respuesta')) if r.failures else ''}</td></tr>" for r in results)
        self.result.setText(f"<table cellspacing='0' cellpadding='4'>{rows}</table>{t(dns_bench.verdict(results))}")

    def _fail(self, msg: str) -> None:
        self.b_bloat.setEnabled(True)
        self.b_dns.setEnabled(True)
        self.bar.hide()
        self.result.setText(f"{t('No se pudo medir')}: {msg}")


class PublicIpCard(Card):
    def __init__(self, main: "MainWindow"):
        super().__init__(t("IP pública"), t("Solo importa si entras a casa desde fuera (puertos abiertos, DNS "
                                            "dinámico, VPN): cuando la operadora la cambia, eso deja de funcionar."))
        self.main = main
        self.cb = QCheckBox(t("Vigilar mi IP pública y avisarme si cambia (como mucho cada 30 minutos)"))
        self.cb.setChecked(main.store.get_setting("public_ip_check", "0") == "1")
        self.cb.toggled.connect(self.toggle)
        self.add(self.cb)
        row = QHBoxLayout()
        self.value = label("—", "h3", selectable=True)
        row.addWidget(self.value)
        row.addStretch()
        row.addWidget(button(t("Consultar ahora"), None, lambda: main.check_public_ip(force=True)))
        self.add(row)
        self.add(Notice(t("Para saber tu IP pública hay que preguntar fuera: se consulta "
                          "<b>https://1.1.1.1/cdn-cgi/trace</b> (Cloudflare). Solo con esta opción activada o al "
                          "pulsar «Consultar ahora»."), "info", "🔒"))

    def toggle(self, on: bool) -> None:
        self.main.store.set_setting("public_ip_check", "1" if on else "0")
        if on:
            self.main.check_public_ip(force=True)

    def refresh(self) -> None:
        s = self.main.store
        ip = s.get_setting("public_ip")
        since = s.get_setting("public_ip_since")
        self.value.setText(f"{ip}  <span style='font-size:9pt; color:{theme.MUTED}'>"
                           f"{t('desde')} {since.replace('T', ' ')[:16]}</span>" if ip and since else (ip or "—"))


class IspReportCard(Card):
    PERIODS = [(7, "Última semana"), (30, "Último mes"), (90, "Últimos 3 meses")]

    def __init__(self, main: "MainWindow"):
        super().__init__(t("Expediente para la operadora"),
                         t("Compara la velocidad medida con la contratada y reúne cortes, latencia y pérdidas en un "
                           "documento para reclamar."))
        self.main = main
        s = main.store
        form = QFormLayout()
        self.down = QDoubleSpinBox()
        self.down.setRange(0, 10000)
        self.down.setDecimals(0)
        self.down.setSuffix(" Mbps")
        self.down.setValue(float(s.get_setting("contracted_down", "0") or 0))
        self.up = QDoubleSpinBox()
        self.up.setRange(0, 10000)
        self.up.setDecimals(0)
        self.up.setSuffix(" Mbps")
        self.up.setValue(float(s.get_setting("contracted_up", "0") or 0))
        for w, key in ((self.down, "contracted_down"), (self.up, "contracted_up")):
            w.valueChanged.connect(lambda v, k=key: (s.set_setting(k, str(v)), self.refresh()))
        self.isp = QLineEdit(s.get_setting("isp_name", "") or "")
        self.isp.setPlaceholderText(t("Nombre de la operadora (opcional)"))
        self.isp.editingFinished.connect(lambda: s.set_setting("isp_name", self.isp.text().strip()[:60]))
        self.holder = QLineEdit()
        self.holder.setPlaceholderText(t("Titular del contrato (opcional, no se guarda)"))
        self.how = QComboBox()
        for text in ("Por cable", "Por wifi", "Mezcla de cable y wifi"):
            self.how.addItem(t(text), text)
        self.period = QComboBox()
        for days, text in self.PERIODS:
            self.period.addItem(t(text), days)
        self.period.setCurrentIndex(1)
        self.period.currentIndexChanged.connect(self.refresh)
        form.addRow(label(t("Bajada contratada:"), "muted"), self.down)
        form.addRow(label(t("Subida contratada:"), "muted"), self.up)
        form.addRow(label(t("Operadora:"), "muted"), self.isp)
        form.addRow(label(t("Titular:"), "muted"), self.holder)
        form.addRow(label(t("Los test se hicieron:"), "muted"), self.how)
        form.addRow(label(t("Periodo:"), "muted"), self.period)
        self.add(form)
        self.summary = label("", "muted", wrap=True)
        self.add(self.summary)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(button(t("Guardar como página web"), None, lambda: self.save("html")))
        row.addWidget(button(t("Guardar expediente (PDF)"), "primary", lambda: self.save("pdf")))
        self.add(row)

    def _summary(self):
        net = str(self.main.local.network)
        s = self.main.store
        days = self.period.currentData()
        speeds = s.speeds(net, 500)
        outages = s.outages(net, 500)
        lat = s.latency(net, days * 24)
        down = self.down.value() or None
        return isp_report.summarize(speeds, outages, lat, down, days), speeds, outages

    def refresh(self) -> None:
        if not self.main.local:
            self.summary.setText(t("Haz un escaneo primero."))
            return
        sm, _sp, _out = self._summary()
        pct = f" ({sm.pct_down:.0f} % {t('de lo contratado')})" if sm.pct_down is not None else ""
        self.summary.setText(
            f"{sm.tests} {t('test de velocidad')} · {t('bajada media')} {sm.down_avg or '—'} Mbps{pct} · "
            f"{sm.outages} {t('cortes')} ({sm.outage_minutes:.0f} min) · {t('latencia media')} "
            f"{sm.latency_avg or '—'} ms · {sm.samples} {t('medidas de latencia')}")

    def save(self, fmt: str) -> None:
        if not self.main.local:
            QMessageBox.information(self, APP_NAME, t("Haz un escaneo primero."))
            return
        sm, speeds, outages = self._summary()
        html = isp_report.build(sm, speeds, outages, contracted_down=self.down.value() or None,
                                contracted_up=self.up.value() or None, isp=self.isp.text().strip(),
                                holder=self.holder.text().strip(), connection=self.how.currentData())
        ext = "pdf" if fmt == "pdf" else "html"
        path, _ = QFileDialog.getSaveFileName(self, t("Guardar expediente"), f"expediente-conexion.{ext}",
                                              "PDF (*.pdf)" if fmt == "pdf" else "HTML (*.html)")
        if not path:
            return
        try:
            if fmt == "pdf":
                from wifiquien.report import save_pdf

                save_pdf(html, path)
            else:
                Path(path).write_text(html, encoding="utf-8")
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, APP_NAME, f"{t('No se pudo guardar')}: {exc}")
            return
        QMessageBox.information(self, APP_NAME, t("Expediente guardado."))


# =========================================================================== wifi
class WifiSafetyCard(Card):
    def __init__(self, main: "MainWindow"):
        super().__init__(t("Seguridad del wifi"), t("Redes gemelas (alguien que imita tu wifi) y puntos de acceso de "
                                                    "tu red (router, repetidores o mesh)."))
        self.main = main
        self.box = QVBoxLayout()
        self.box.setSpacing(6)
        self.add(self.box)
        row = QHBoxLayout()
        row.addStretch()
        self.b_mine = button(t("Todos los puntos de acceso con mi nombre son míos"), None, self.mark_mine)
        row.addWidget(self.b_mine)
        self.add(row)

    def _key(self, st) -> str:
        return f"bssids:{st.ssid}"

    def known(self, st) -> set[str]:
        try:
            return set(json.loads(self.main.store.get_setting(self._key(st), "[]")))
        except ValueError:
            return set()

    def mark_mine(self) -> None:
        st = self.main.wifi_status
        if not st or not st.connected:
            return
        bss = self.known(st) | {st.bssid} | {n.bssid for n in wifi_safety.own_access_points(st) if n.bssid}
        self.main.store.set_setting(self._key(st), json.dumps(sorted(b for b in bss if b)))
        self.refresh()

    def refresh(self) -> None:
        clear_layout(self.box)
        st = self.main.wifi_status
        if not st or not st.connected:
            self.box.addWidget(label(t("Este equipo no está conectado por wifi."), "muted"))
            self.b_mine.hide()
            return
        known = self.known(st)
        if not known:
            known = wifi_safety.learn_bssids(st, known)
            if known:
                self.main.store.set_setting(self._key(st), json.dumps(sorted(known)))
        warns = wifi_safety.evil_twins(st, known)
        self.b_mine.setVisible(bool(warns))
        if warns:
            for w in warns:
                self.box.addWidget(Notice(f"<b>{t(w.title)}</b><br>{w.detail}", w.level,
                                           "⚠️" if w.level == "riesgo" else "ℹ️"))
        else:
            self.box.addWidget(label("✅ " + t("No se ven redes que imiten la tuya."), wrap=True))
        mesh = wifi_safety.mesh_info(st)
        if mesh:
            self.box.addWidget(label(f"<b>{t('Puntos de acceso de tu red')}:</b> {len(mesh.points) + 1}. "
                                      f"{t('Conectado a')} {mesh.current_bssid or '?'} ({mesh.current_signal or '?'}%). "
                                      f"{mesh.advice}", wrap=True))
        self.box.addWidget(label(t("Las redes vecinas solo se ven si el wifi está activado y Windows deja leerlas "
                                    "(en Windows 11 puede pedir permiso de ubicación)."), "small", wrap=True))


class PasswordCard(Card):
    def __init__(self):
        super().__init__(t("¿Es segura mi contraseña del wifi?"),
                         t("Se comprueba aquí mismo: no se guarda ni se envía a ningún sitio y se borra al salir."))
        row = QHBoxLayout()
        self.edit = QLineEdit()
        self.edit.setEchoMode(QLineEdit.Password)
        self.edit.setPlaceholderText(t("Escribe la contraseña"))
        self.edit.textChanged.connect(self.evaluate)
        row.addWidget(self.edit, 1)
        self.show_cb = QCheckBox(t("Mostrar"))
        self.show_cb.toggled.connect(lambda on: self.edit.setEchoMode(QLineEdit.Normal if on else QLineEdit.Password))
        row.addWidget(self.show_cb)
        self.add(row)
        self.meter = QProgressBar()
        self.meter.setObjectName("gauge")
        self.meter.setRange(0, 4)
        self.meter.setTextVisible(False)
        self.add(self.meter)
        self.out = label("", wrap=True)
        self.add(self.out)

    def evaluate(self, text: str) -> None:
        if not text:
            self.meter.setValue(0)
            self.out.setText("")
            return
        c = wifi_safety.check_password(text)
        self.meter.setValue(c.score)
        tips = "".join(f"<li>{t(i)}</li>" for i in c.issues)
        self.out.setText(f"<b>{t(c.label)}</b> · {t('se tardaría')} {c.crack_time} {t('en adivinarla probando')}"
                         f"<ul style='margin:2px 0 0 -20px'>{tips}</ul>")

    def hideEvent(self, event) -> None:  # noqa: N802
        self.edit.clear()
        super().hideEvent(event)


def qr_image(code: qr.QrCode, scale: int = 8, border: int = 4) -> QImage:
    n = (code.size + border * 2) * scale
    img = QImage(n, n, QImage.Format_RGB32)
    img.fill(QColor("white"))
    p = QPainter(img)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("black"))
    for y in range(code.size):
        for x in range(code.size):
            if code.modules[y][x]:
                p.drawRect((x + border) * scale, (y + border) * scale, scale, scale)
    p.end()
    return img


class GuestQrCard(Card):
    def __init__(self, main: "MainWindow"):
        super().__init__(t("Código QR para invitados"),
                         t("Tus visitas apuntan la cámara del móvil y se conectan sin teclear la contraseña. "
                           "Mejor con una red de invitados, si tu router la tiene."))
        self.main = main
        row = QHBoxLayout()
        form = QFormLayout()
        self.ssid = QLineEdit()
        self.ssid.setPlaceholderText(t("Nombre de la red (p. ej. la de invitados)"))
        self.pw = QLineEdit()
        self.pw.setEchoMode(QLineEdit.Password)
        self.pw.setPlaceholderText(t("Contraseña de esa red"))
        self.auth = QComboBox()
        for text, value in (("WPA2 / WPA3", "WPA"), ("WEP (antigua)", "WEP"), (t("Abierta (sin contraseña)"), "abierta")):
            self.auth.addItem(text, value)
        self.hidden = QCheckBox(t("Red oculta"))
        form.addRow(label(t("Red:"), "muted"), self.ssid)
        form.addRow(label(t("Contraseña:"), "muted"), self.pw)
        form.addRow(label(t("Seguridad:"), "muted"), self.auth)
        form.addRow("", self.hidden)
        left = QVBoxLayout()
        left.addLayout(form)
        brow = QHBoxLayout()
        brow.addWidget(button(t("Crear código"), "primary", self.make))
        self.b_png = button(t("Guardar imagen"), None, self.save_png)
        self.b_pdf = button(t("Tarjeta para imprimir (PDF)"), None, self.save_pdf)
        self.b_png.setEnabled(False)
        self.b_pdf.setEnabled(False)
        brow.addWidget(self.b_png)
        brow.addWidget(self.b_pdf)
        brow.addStretch()
        left.addLayout(brow)
        left.addWidget(label(t("La contraseña no se guarda. Quien vea el código puede conectarse: no lo cuelgues "
                               "donde lo vea gente que no quieras."), "small", wrap=True))
        row.addLayout(left, 1)
        self.preview = QLabel()
        self.preview.setFixedSize(200, 200)
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setStyleSheet(f"border:1px dashed {theme.BORDER}; border-radius:8px;")
        row.addWidget(self.preview)
        self.add(row)
        self.image: QImage | None = None

    def make(self) -> None:
        try:
            payload = wifi_safety.wifi_qr_payload(self.ssid.text().strip(), self.pw.text(), self.auth.currentData(),
                                                  self.hidden.isChecked())
            code = qr.encode(payload, "M")
        except ValueError as exc:
            QMessageBox.information(self, APP_NAME, t(str(exc).capitalize()))
            return
        self.image = qr_image(code, 8)
        self.preview.setPixmap(QPixmap.fromImage(self.image).scaled(190, 190, Qt.KeepAspectRatio,
                                                                     Qt.FastTransformation))
        self.b_png.setEnabled(True)
        self.b_pdf.setEnabled(True)

    def save_png(self) -> None:
        if self.image is None:
            return
        path, _ = QFileDialog.getSaveFileName(self, t("Guardar imagen"), "wifi-invitados.png", "PNG (*.png)")
        if path:
            self.image.save(path, "PNG")

    def save_pdf(self) -> None:
        if self.image is None:
            return
        path, _ = QFileDialog.getSaveFileName(self, t("Guardar tarjeta"), "wifi-invitados.pdf", "PDF (*.pdf)")
        if not path:
            return
        from PySide6.QtCore import QBuffer, QByteArray, QIODevice
        import base64
        import html as h

        ba = QByteArray()
        buf = QBuffer(ba)
        buf.open(QIODevice.WriteOnly)
        self.image.save(buf, "PNG")
        b64 = base64.b64encode(bytes(ba)).decode("ascii")
        page = (f"<html><body style='font-family:Segoe UI, Arial'><table width='100%'><tr><td align='center'>"
                f"<h1 style='color:#0f8f87'>{t('Wifi para invitados')}</h1>"
                f"<img src='data:image/png;base64,{b64}' width='320' height='320'>"
                f"<p style='font-size:16pt'>{t('Red')}: <b>{h.escape(self.ssid.text())}</b></p>"
                f"<p style='font-size:12pt; color:#555'>{t('Apunta la cámara del móvil al código para conectarte.')}"
                f"</p></td></tr></table></body></html>")
        from wifiquien.report import save_pdf

        save_pdf(page, path)

    def hideEvent(self, event) -> None:  # noqa: N802
        self.pw.clear()
        super().hideEvent(event)


# =========================================================================== aparatos
class PeoplePage(Page):
    def __init__(self, main: "MainWindow"):
        super().__init__("Personas", "Los aparatos agrupados por su dueño. Asigna la persona en la ficha de cada "
                         "aparato (Dispositivos → doble clic → «Persona»).")
        self.main = main
        card = Card(t("Presencia por persona"))
        self.cb = QCheckBox(t("Mostrar quién está en casa según sus aparatos (desactivado por defecto)"))
        self.cb.setChecked(main.store.get_setting("people_presence", "0") == "1")
        self.cb.toggled.connect(self.toggle)
        card.add(self.cb)
        card.add(Notice(t("Saber cuándo alguien está en casa es información personal. Úsalo solo con el conocimiento "
                          "de las personas de tu casa. Además no es exacto: los móviles en reposo o con MAC privada "
                          "pueden salir como «fuera» aunque estén."), "ojo", "👪"))
        self.lay.addWidget(card)
        self.table = _table(["Persona", "Estado", "Aparatos", "Último visto"])
        _stretch(self.table)
        self.table.setMinimumHeight(260)
        self.table.cellDoubleClicked.connect(self._open)
        self.lay.addWidget(self.table)
        self.empty = label(t("Aún no hay personas. Abre un aparato y escribe de quién es en «Persona»."), "muted",
                           wrap=True)
        self.lay.addWidget(self.empty)
        self.lay.addStretch()
        self._rows = []

    def toggle(self, on: bool) -> None:
        self.main.store.set_setting("people_presence", "1" if on else "0")
        self.refresh()

    def _open(self, row: int, _col: int) -> None:
        if 0 <= row < len(self._rows):
            devs = self._rows[row][2]
            if devs:
                self.main.open_device(devs[0].key)

    def refresh(self) -> None:
        if not self.main.local:
            return
        show = self.main.store.get_setting("people_presence", "0") == "1"
        people = self.main.store.people(str(self.main.local.network))
        self._rows = people
        self.empty.setVisible(not people)
        self.table.setRowCount(len(people))
        for r, (name, home, devs) in enumerate(people):
            last = max((d.last_seen for d in devs), default="")
            state = (colored_item(t("En casa"), "ok") if home else colored_item(t("Fuera"), "info")) if show else \
                colored_item(t("(presencia desactivada)"))
            self.table.setItem(r, 0, colored_item(name))
            self.table.setItem(r, 1, state)
            self.table.setItem(r, 2, colored_item(", ".join(d.display_name for d in devs)))
            self.table.setItem(r, 3, colored_item(last.replace("T", " ")[:16] if show else "—"))


class ReservationsDialog(QDialog):
    def __init__(self, main: "MainWindow"):
        super().__init__(main)
        self.setWindowTitle(t("Reservar IP en el router"))
        self.resize(760, 520)
        lay = QVBoxLayout(self)
        lay.addWidget(label(t("Aparatos a los que conviene dar siempre la misma IP. WifiQuién no entra en el router: "
                              "copia la lista y sigue los pasos."), "muted", wrap=True))
        self.items = reservations.suggest(main.devices)
        tb = _table(["Aparato", "MAC", "IP actual", "Por qué", "Aviso"])
        _stretch(tb)
        tb.setRowCount(len(self.items))
        for r, it in enumerate(self.items):
            for c, v in enumerate([it.name, it.mac, it.ip, t(it.reason), t(it.warning)]):
                tb.setItem(r, c, colored_item(v, "ojo" if c == 4 and v else None))
        lay.addWidget(tb, 1)
        if not self.items:
            lay.addWidget(label(t("No hay aparatos que lo necesiten. Marca alguno como imprescindible o revisa sus "
                                  "puertos."), "muted", wrap=True))
        adapter = main.router_adapter()
        steps = reservations.steps(adapter.panel_url, adapter.name)
        lay.addWidget(label("<ol>" + "".join(f"<li>{t(s)}</li>" for s in steps) + "</ol>", wrap=True))
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(button(t("Copiar lista"), None, lambda: QGuiApplication.clipboard().setText(
            reservations.as_text(self.items))))
        if adapter.panel_url:
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices

            row.addWidget(button(t("Abrir el panel del router"), None,
                                 lambda: QDesktopServices.openUrl(QUrl(adapter.panel_url))))
        row.addWidget(button(t("Cerrar"), "primary", self.accept))
        lay.addLayout(row)


# =========================================================================== este equipo
class HostTab(QWidget):
    def __init__(self, main: "MainWindow"):
        super().__init__()
        self.main = main
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 12, 0, 0)
        lay.addWidget(label(t("Revisa el cortafuegos de este equipo, qué programas aceptan conexiones desde la red y "
                              "qué carpetas compartes. Solo lee el estado: no cambia nada."), "muted", wrap=True))
        row = QHBoxLayout()
        self.cb_lan = QCheckBox(t("Buscar también carpetas compartidas en los aparatos de la red (puertos 445/139)"))
        self.cb_lan.setChecked(True)
        row.addWidget(self.cb_lan, 1)
        self.b_run = button(t("Revisar este equipo"), "primary", self.run)
        row.addWidget(self.b_run)
        lay.addLayout(row)
        self.status = label("", "small", wrap=True)
        lay.addWidget(self.status)
        self.table = _table(["Gravedad", "Área", "Qué", "Detalle", "Qué hacer"])
        _stretch(self.table)
        self.table.setWordWrap(True)
        lay.addWidget(self.table, 1)
        self.listen = _table(["Puerto", "Dirección", "Programa"])
        _stretch(self.listen)
        self.listen.setMaximumHeight(200)
        lay.addWidget(label(t("Programas que escuchan en la red"), "h3"))
        lay.addWidget(self.listen)

    def run(self) -> None:
        self.b_run.setEnabled(False)
        self.status.setText(t("Revisando…"))
        devices = self.main.devices if self.cb_lan.isChecked() and not self.main.lab_mode else None
        self._th = run_in_thread(self, host_security.gather, devices, on_done=self.done, on_fail=self.fail)

    def done(self, rep: host_security.HostReport) -> None:
        self.b_run.setEnabled(True)
        self.main.host_report = rep
        self.status.setText(f"{t('Revisado a las')} {datetime.now().strftime('%H:%M')}. " + " ".join(t(e) for e in
                                                                                                    rep.errors))
        self.refresh()
        self.main.run_audit(save=False)
        page = self.main.pages.get("audit")
        if page is not None:
            page.refresh()

    def fail(self, msg: str) -> None:
        self.b_run.setEnabled(True)
        self.status.setText(f"{t('No se pudo revisar')}: {msg}")

    def refresh(self) -> None:
        rep = self.main.host_report
        if rep is None:
            return
        found = host_security.findings(rep)
        self.table.setRowCount(len(found))
        for r, f in enumerate(found):
            lvl = "ok" if f.passed else SEV_LEVEL.get(f.severity, "info")
            vals = [t("Bien") if f.passed else t(f.severity.capitalize()), t(f.area), t(f.title), f.detail, t(f.advice)]
            for c, v in enumerate(vals):
                self.table.setItem(r, c, colored_item(v, lvl if c == 0 else None))
        self.table.resizeRowsToContents()
        lst = sorted({(x.port, "0.0.0.0" if x.everywhere else x.address, x.process or "")
                      for x in rep.listeners if not x.loopback})
        self.listen.setRowCount(len(lst))
        for r, (port, addr, proc) in enumerate(lst):
            name = host_security.RISKY_PORTS.get(port, ("", ""))[0]
            self.listen.setItem(r, 0, colored_item(f"{port} {name}".strip()))
            self.listen.setItem(r, 1, colored_item(t("todas las interfaces") if addr in ("0.0.0.0", "::") else addr))
            self.listen.setItem(r, 2, colored_item(proc))


# =========================================================================== clase
class DdosLabTab(QWidget):
    """Laboratorio DDoS: material EDUCATIVO y DEFENSIVO. No ataca nada; explica, detecta y defiende."""

    def __init__(self, main: "MainWindow"):
        super().__init__()
        from wifiquien import learn_ddos
        from wifiquien.ui.dialogs import QuizWidget

        self.main = main
        self.learn_ddos = learn_ddos
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 12, 0, 0)
        banner = Notice(t("Laboratorio DDoS: formación <b>defensiva</b>. Aquí se explica cómo funcionan los ataques "
                          "de denegación de servicio en WiFi, cómo <b>detectarlos</b> y cómo <b>protegerte</b>. "
                          "WifiQuién <b>no ejecuta ataques</b> de ningún tipo, ni contra la red simulada."), "info",
                        "🛡")
        banner.setStyleSheet(f"background:{theme.VIOLET_SOFT}; color:{theme.VIOLET}; border:1px solid {theme.VIOLET}; "
                             "border-radius:8px; padding:8px 10px;")
        outer.addWidget(banner)

        split = QSplitter(Qt.Horizontal)
        self.toc = QListWidget()
        self.toc.setObjectName("plain")
        self.toc.setMaximumWidth(240)
        for c in learn_ddos.CARDS:
            self.toc.addItem(c.title)
        self.toc.currentRowChanged.connect(self.show_card)
        split.addWidget(self.toc)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        self.browser = QTextBrowser()
        rl.addWidget(self.browser, 1)
        self.exposure = Card(t("¿Está protegida tu red?"),
                             t("Evaluado solo con lo que WifiQuién ya sabe (el cifrado de tu wifi). No se prueba "
                               "ningún ataque."))
        exp_wrap = QWidget()
        self.exp_body = QVBoxLayout(exp_wrap)
        self.exp_body.setContentsMargins(0, 0, 0, 0)
        self.exposure.add(exp_wrap)
        rl.addWidget(self.exposure)
        split.addWidget(right)
        split.setSizes([240, 620])
        outer.addWidget(split, 1)

        quiz_card = Card(t("Autoevaluación"))
        self.quiz = QuizWidget(source=learn_ddos.quiz)
        quiz_card.add(self.quiz, 1)
        outer.addWidget(quiz_card)
        self.toc.setCurrentRow(0)
        self.refresh()

    def show_card(self, idx: int) -> None:
        if 0 <= idx < len(self.learn_ddos.CARDS):
            c = self.learn_ddos.CARDS[idx]
            css = (f"<style>body{{color:{theme.TEXT};}} h2{{color:{theme.VIOLET};font-size:14pt;}} "
                   f"b{{color:{theme.TEXT};}} .muted{{color:{theme.MUTED};}} a{{color:{theme.ACCENT};}}</style>")
            self.browser.setHtml(f"{css}<h2>{c.title}</h2>{c.body}")

    def refresh(self) -> None:
        clear_layout(self.exp_body)
        m = self.main
        wifi = getattr(m, "wifi_status", None)
        auth = wifi.auth if wifi else None
        wired = m.own_link() == "Cable" if hasattr(m, "own_link") else False
        neigh = len(wifi.same_channel) if wifi else 0
        items = self.learn_ddos.exposure(auth, wired=wired, neighbors_same_channel=neigh)
        for it in items:
            row = QHBoxLayout()
            row.addWidget(Pill(it.level))
            txt = label(f"<b>{t(it.title)}</b> — {t(it.detail)}", wrap=True)
            row.addWidget(txt, 1)
            self.exp_body.addLayout(row)


class LabTab(QWidget):
    """Modo laboratorio (red simulada), laboratorio DDoS educativo y el minijuego para quien aún no quiere entrar."""

    def __init__(self, main: "MainWindow"):
        super().__init__()
        from PySide6.QtWidgets import QTabWidget

        from wifiquien.ui.game_widget import PacketGame

        self.main = main
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 8, 0, 0)
        self.tabs = QTabWidget()
        lab_page = QWidget()
        self.game = PacketGame(main)
        self.ddos = DdosLabTab(main)
        self.tabs.addTab(self.game, "🎮  " + t("Minijuego: Carrera de paquetes"))
        self.tabs.addTab(lab_page, "🧪  " + t("Laboratorio (red simulada)"))
        self.tabs.addTab(self.ddos, "🛡  " + t("Laboratorio DDoS"))
        outer.addWidget(self.tabs, 1)
        lay = QVBoxLayout(lab_page)
        lay.setContentsMargins(0, 12, 0, 0)
        lay.addWidget(Notice(t("En el modo laboratorio WifiQuién usa una <b>red de casa inventada</b>: no escanea ni "
                               "toca ninguna red real, y todo se guarda en una base de datos aparte que puedes borrar. "
                               "Cada «escaneo» avanza un paso del guion para practicar el detector de intrusos, el "
                               "historial y las alertas."), "info", "🧪"))
        self.state = label("", "h3")
        lay.addWidget(self.state)
        self.steps = QListWidget()
        for i, text in enumerate(lab.SCRIPT):
            self.steps.addItem(f"{i}. {t(text)}")
        lay.addWidget(self.steps, 1)
        row = QHBoxLayout()
        self.b_enter = button(t("Entrar en modo laboratorio"), "primary", main.enter_lab)
        self.b_next = button(t("Siguiente paso (escanear)"), None, lambda: main.start_scan())
        self.b_reset = button(t("Reiniciar laboratorio"), None, main.reset_lab)
        self.b_exit = button(t("Volver a mi red real"), "primary", main.exit_lab)
        for b in (self.b_enter, self.b_next, self.b_reset, self.b_exit):
            row.addWidget(b)
        row.addStretch()
        lay.addLayout(row)
        self.refresh()

    def refresh(self) -> None:
        self.ddos.refresh()
        on = self.main.lab_mode
        if on and not getattr(self, "_lab_was_on", False):
            self.tabs.setCurrentIndex(1)          # al entrar en el laboratorio se ve su guion (solo una vez)
        self._lab_was_on = on
        self.b_enter.setVisible(not on)
        for b in (self.b_next, self.b_reset, self.b_exit):
            b.setVisible(on)
        step = int(self.main.store.get_setting("lab_step", "0")) if on else 0
        self.state.setText(t("Modo laboratorio activo") + f" · {t('paso')} {step % len(lab.SCRIPT)}" if on else
                           t("Ahora estás en tu red real."))
        self.steps.setCurrentRow((step - 1) % len(lab.SCRIPT) if on and step else -1)


class PcapTab(QWidget):
    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 12, 0, 0)
        top = QHBoxLayout()
        top.addWidget(label(t("Abre una captura de Wireshark (.pcap o .pcapng) y WifiQuién te explica cada paquete. "
                              "No captura nada: solo lee el archivo que elijas."), "muted", wrap=True), 1)
        top.addWidget(button(t("Abrir captura…"), "primary", self.open))
        lay.addLayout(top)
        self.stats = label("", "small", wrap=True)
        lay.addWidget(self.stats)
        split = QSplitter(Qt.Vertical)
        self.table = _table(["Nº", "Tiempo (s)", "Origen", "Destino", "Protocolo", "Resumen"])
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.Stretch)
        self.table.currentCellChanged.connect(lambda r, *_: self.show_packet(r))
        split.addWidget(self.table)
        self.detail = QTextBrowser()
        split.addWidget(self.detail)
        split.setSizes([360, 220])
        lay.addWidget(split, 1)
        self.capture: pcap.Capture | None = None

    def open(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, t("Abrir captura"), "", t("Capturas") + " (*.pcap *.pcapng *.cap)")
        if path:
            self.load(path)

    def load(self, path: str) -> None:
        try:
            self.capture = pcap.read_file(path)
        except (OSError, pcap.PcapError, ValueError) as exc:
            QMessageBox.warning(self, APP_NAME, f"{t('No se pudo abrir')}: {t(str(exc))}")
            return
        pk = self.capture.packets
        st = self.capture.stats()
        protos = ", ".join(f"{p} ({n})" for p, n in st["protocols"][:8])
        self.stats.setText(f"<b>{st['packets']}</b> {t('paquetes')} · {st['duration']} s · {st['bytes']} bytes · "
                           f"{protos}" + (f" · {t('se muestran solo los primeros')} {pcap.MAX_PACKETS}"
                                          if self.capture.truncated else ""))
        self.table.setRowCount(len(pk))
        for r, p in enumerate(pk):
            for c, v in enumerate([str(p.number), f"{p.time:.3f}", p.src, p.dst, p.protocol, p.summary]):
                self.table.setItem(r, c, colored_item(v, sort_key=p.number if c == 0 else None))
        if pk:
            self.table.selectRow(0)
            self.show_packet(0)

    def show_packet(self, row: int) -> None:
        if not self.capture or not 0 <= row < len(self.capture.packets):
            return
        p = self.capture.packets[row]
        html = f"<p><b>{t('Paquete')} {p.number}</b> · {p.length} bytes · {p.time:.6f} s</p>"
        for layer in p.layers:
            html += (f"<p style='margin:6px 0 2px 0'><b style='color:{theme.ACCENT}'>{layer.name}</b></p><ul "
                     f"style='margin-top:0'>" + "".join(f"<li>{x}</li>" for x in layer.lines) + "</ul>")
        self.detail.setHtml(html)


class TeacherTab(QWidget):
    def __init__(self, main: "MainWindow"):
        super().__init__()
        self.main = main
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 12, 0, 0)
        lay.addWidget(label(t("El alumnado exporta su práctica guiada («Exportar para el profesor») y tú importas "
                              "todos los archivos .json para corregirlos de una vez."), "muted", wrap=True))
        row = QHBoxLayout()
        row.addWidget(button(t("Importar prácticas…"), "primary", self.import_files))
        self.b_csv = button(t("Exportar notas (CSV)"), None, self.export)
        self.b_csv.setEnabled(False)
        row.addWidget(self.b_csv)
        row.addStretch()
        lay.addLayout(row)
        self.table = _table(["Alumno/a", "Grupo", "Fecha", "Aciertos", "Nota", "Archivo"])
        _stretch(self.table)
        lay.addWidget(self.table, 1)
        self.stats = label("", wrap=True)
        lay.addWidget(self.stats)
        self.subs: list[teacher.Submission] = []

    def import_files(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, t("Importar prácticas"), "", "JSON (*.json)")
        if not paths:
            return
        subs, errors = teacher.load_many(paths)
        self.subs = subs
        self.table.setRowCount(len(subs))
        for r, s in enumerate(subs):
            grade = "—" if s.grade10 is None else f"{s.grade10:.1f}"
            lvl = None if s.grade10 is None else ("ok" if s.grade10 >= 5 else "riesgo")
            for c, v in enumerate([s.student, s.group, s.date.replace("T", " ")[:16], f"{s.ok}/{s.total}", grade,
                                   s.file + ("" if s.intact else f"  ⚠ {t('modificado')}")]):
                self.table.setItem(r, c, colored_item(v, lvl if c == 4 else ("ojo" if c == 5 and not s.intact else None)))
        from wifiquien import practice

        questions = {st.id: st.question for st in practice.steps()}
        stats = teacher.question_stats(subs)
        lines = "".join(f"<li>{questions.get(q, q)}: <b>{a}/{n}</b> {t('aciertos')}</li>" for q, a, n in stats[:5])
        self.stats.setText((f"<b>{t('Preguntas que más fallan')}:</b><ul>{lines}</ul>" if lines else "") +
                           (f"<span style='color:{theme.DANGER}'>{'<br>'.join(errors)}</span>" if errors else ""))
        self.b_csv.setEnabled(bool(subs))

    def export(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, t("Exportar notas"), "notas-practica.csv", "CSV (*.csv)")
        if path:
            from wifiquien import practice

            teacher.export_csv(self.subs, path, [st.id for st in practice.steps()])
            QMessageBox.information(self, APP_NAME, t("Notas exportadas."))


# =========================================================================== ajustes
class ExtraSettingsCards(QWidget):
    """Tarjetas nuevas de Ajustes: informes, personas e integración con Home Assistant (MQTT)."""

    def __init__(self, main: "MainWindow"):
        super().__init__()
        self.main = main
        s = main.store
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(14)

        rep = Card(t("Informes"))
        self.cb_private = QCheckBox(t("Modo privacidad: ocultar nombres, MAC completas y el nombre del wifi en los "
                                      "informes"))
        self.cb_private.setChecked(s.get_setting("report_private", "0") == "1")
        self.cb_private.toggled.connect(lambda on: s.set_setting("report_private", "1" if on else "0"))
        rep.add(self.cb_private)
        rep.add(label(t("Útil para entregar el informe a un profesor, a un técnico o a la operadora."), "small",
                      wrap=True))
        lay.addWidget(rep)

        mq = Card(t("Integraciones: Home Assistant (MQTT)"),
                  t("Publica en tu bróker MQTT los aparatos nuevos, cuántos hay conectados y, si activas «Personas», "
                    "quién está en casa. Home Assistant crea las entidades solo (descubrimiento automático)."))
        self.cb_mqtt = QCheckBox(t("Publicar en MQTT después de cada escaneo"))
        self.cb_mqtt.setChecked(s.get_setting("mqtt_enabled", "0") == "1")
        mq.add(self.cb_mqtt)
        form = QFormLayout()
        self.host = QLineEdit(s.get_setting("mqtt_host", "") or "")
        self.host.setPlaceholderText("192.168.1.10")
        self.port = QSpinBox()
        self.port.setRange(1, 65535)
        self.port.setValue(int(s.get_setting("mqtt_port", "1883") or 1883))
        self.user = QLineEdit(s.get_setting("mqtt_user", "") or "")
        self.pw = QLineEdit()
        self.pw.setEchoMode(QLineEdit.Password)
        self.pw.setPlaceholderText(t("(guardada cifrada)") if s.get_setting("mqtt_password") else "")
        self.tls = QCheckBox(t("Usar TLS (cifrado)"))
        self.tls.setChecked(s.get_setting("mqtt_tls", "0") == "1")
        self.discovery = QCheckBox(t("Descubrimiento automático de Home Assistant"))
        self.discovery.setChecked(s.get_setting("mqtt_discovery", "1") == "1")
        form.addRow(label(t("Bróker:"), "muted"), self.host)
        form.addRow(label(t("Puerto:"), "muted"), self.port)
        form.addRow(label(t("Usuario:"), "muted"), self.user)
        form.addRow(label(t("Contraseña:"), "muted"), self.pw)
        form.addRow("", self.tls)
        form.addRow("", self.discovery)
        mq.add(form)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(button(t("Probar conexión"), None, self.test))
        row.addWidget(button(t("Guardar"), "primary", self.save))
        mq.add(row)
        self.mq_status = label("", "small", wrap=True)
        mq.add(self.mq_status)
        note = (t("La contraseña se guarda cifrada con DPAPI: solo tu usuario de Windows en este equipo puede leerla.")
                if secret.available() else
                t("En este sistema la contraseña no se guarda: escríbela cada vez que abras WifiQuién."))
        mq.add(Notice(t("Solo se conecta al bróker que escribas (normalmente en tu red). No se envía nada a "
                        "Internet.") + " " + note, "info", "🔒"))
        lay.addWidget(mq)

    def settings(self) -> mqtt.Settings:
        return self.main.mqtt_settings(self.pw.text())

    def save(self) -> None:
        s = self.main.store
        s.set_setting("mqtt_enabled", "1" if self.cb_mqtt.isChecked() else "0")
        s.set_setting("mqtt_host", self.host.text().strip())
        s.set_setting("mqtt_port", str(self.port.value()))
        s.set_setting("mqtt_user", self.user.text().strip())
        s.set_setting("mqtt_tls", "1" if self.tls.isChecked() else "0")
        s.set_setting("mqtt_discovery", "1" if self.discovery.isChecked() else "0")
        if self.pw.text():
            if secret.available():
                s.set_setting("mqtt_password", secret.protect(self.pw.text()))
            self.main.mqtt_session_password = self.pw.text()
            self.pw.clear()
            self.pw.setPlaceholderText(t("(guardada cifrada)") if secret.available() else "")
        self.mq_status.setText(t("Guardado."))

    def test(self) -> None:
        self.mq_status.setText(t("Conectando…"))
        settings = self.settings()
        self._th = run_in_thread(self, mqtt.test_connection, settings,
                                 on_done=lambda m: self.mq_status.setText("✅ " + t(m)),
                                 on_fail=lambda m: self.mq_status.setText("⛔ " + t(m)))


# =========================================================================== bienvenida
class Wizard(QDialog):
    """Asistente de 3 pasos en el primer arranque."""

    def __init__(self, main: "MainWindow"):
        super().__init__(main)
        self.main = main
        self.setWindowTitle(f"{APP_NAME} · {t('Bienvenida')}")
        self.resize(620, 470)
        lay = QVBoxLayout(self)
        self.title = label("", "h2")
        lay.addWidget(self.title)
        self.stack = QStackedWidget()
        lay.addWidget(self.stack, 1)

        # 1. idioma y tema
        p1 = QWidget()
        l1 = QVBoxLayout(p1)
        l1.addWidget(label(t("WifiQuién te enseña qué aparatos hay en tu red, si tu conexión va bien y si tu wifi es "
                             "seguro. Es una herramienta para mirar tu propia red, no para entrar en otras."), wrap=True))
        f1 = QFormLayout()
        self.lang = QComboBox()
        for code, name, cov in i18n.LANGUAGES:
            self.lang.addItem(name if cov == "completa" else f"{name} ({t('parcial')})", code)
        self.lang.setCurrentIndex(max(0, self.lang.findData(i18n.language())))
        self.theme_box = QComboBox()
        self.theme_box.addItem(t("Claro"), "claro")
        self.theme_box.addItem(t("Oscuro"), "oscuro")
        self.theme_box.setCurrentIndex(1 if theme.is_dark() else 0)
        f1.addRow(label(t("Idioma:"), "muted"), self.lang)
        f1.addRow(label(t("Tema:"), "muted"), self.theme_box)
        l1.addLayout(f1)
        l1.addStretch()
        self.stack.addWidget(p1)

        # 2. privacidad
        p2 = QWidget()
        l2 = QVBoxLayout(p2)
        l2.addWidget(Notice(t("Todo se guarda solo en este ordenador: sin cuentas, sin servidor y sin telemetría. "
                              "Estas opciones envían algo fuera de tu red y por eso empiezan apagadas:"), "ok", "🔒"))
        self.cb_monitor = QCheckBox(t("Vigilar la conexión cada minuto (ping a 1.1.1.1 de Cloudflare)"))
        self.cb_alerts = QCheckBox(t("Avisarme de aparatos nuevos en segundo plano (no sale de tu red)"))
        self.cb_ip = QCheckBox(t("Avisarme si cambia mi IP pública (consulta a Cloudflare cada 30 min)"))
        for cb in (self.cb_monitor, self.cb_alerts, self.cb_ip):
            l2.addWidget(cb)
        l2.addWidget(label(t("Puedes cambiarlo cuando quieras en Ajustes."), "small"))
        l2.addStretch()
        self.stack.addWidget(p2)

        # 3. primer escaneo
        p3 = QWidget()
        l3 = QVBoxLayout(p3)
        l3.addWidget(label(t("Al pulsar «Empezar», WifiQuién hará el primer escaneo de tu red: pregunta a cada IP de tu "
                             "red local quién es (ARP y ping). Tarda unos segundos."), wrap=True))
        l3.addWidget(label(t("Lo que encuentre en este primer escaneo se da por conocido: es el punto de partida. A "
                             "partir de ahí te avisará de lo nuevo."), "muted", wrap=True))
        l3.addWidget(label(t("Consejo: pulsa Ctrl+K en cualquier momento para buscar un aparato, una página o una "
                             "acción."), "muted", wrap=True))
        l3.addStretch()
        self.stack.addWidget(p3)

        row = QHBoxLayout()
        self.b_back = button(t("← Anterior"), None, lambda: self.go(-1))
        self.b_next = button(t("Siguiente →"), "primary", lambda: self.go(1))
        row.addWidget(self.b_back)
        row.addStretch()
        row.addWidget(self.b_next)
        lay.addLayout(row)
        self.go(0)

    TITLES = ["1 / 3 · Bienvenida", "2 / 3 · Tu privacidad", "3 / 3 · Primer escaneo"]

    def go(self, step: int) -> None:
        i = self.stack.currentIndex() + step
        if i >= self.stack.count():
            self.finish()
            return
        i = max(0, i)
        self.stack.setCurrentIndex(i)
        self.title.setText(t(self.TITLES[i]))
        self.b_back.setEnabled(i > 0)
        self.b_next.setText(t("Empezar") if i == self.stack.count() - 1 else t("Siguiente →"))

    def finish(self) -> None:
        s = self.main.store
        s.set_setting("language", self.lang.currentData())
        s.set_setting("theme", self.theme_box.currentData())
        s.set_setting("alerts", "1" if self.cb_alerts.isChecked() else "0")
        s.set_setting("public_ip_check", "1" if self.cb_ip.isChecked() else "0")
        s.set_setting("wizard_done", "1")
        s.set_setting("notice_shown", "1")
        self.result_monitor = self.cb_monitor.isChecked()
        self.accept()


# =========================================================================== Ctrl+K
def _fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text.lower()) if unicodedata.category(c) != "Mn")


class CommandPalette(QDialog):
    def __init__(self, main: "MainWindow"):
        super().__init__(main, Qt.Dialog | Qt.FramelessWindowHint)
        self.main = main
        self.setObjectName("palette")
        self.resize(620, 420)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 12)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText(t("Busca un aparato (nombre, IP, MAC), una página o una acción…"))
        self.edit.textChanged.connect(self.filter)
        self.edit.returnPressed.connect(self.run_current)
        lay.addWidget(self.edit)
        self.list = QListWidget()
        self.list.itemActivated.connect(lambda _i: self.run_current())
        lay.addWidget(self.list, 1)
        lay.addWidget(label(t("Enter para abrir · Esc para cerrar · ↑↓ para moverte"), "small"))
        self.setStyleSheet(f"#palette {{ background:{theme.SURFACE}; border:1px solid {theme.BORDER}; "
                           "border-radius:10px; }")
        self.entries = self._entries()
        self.filter("")
        self.edit.setFocus()

    def _entries(self) -> list[tuple[str, str, object]]:
        from wifiquien.ui.window import NAV

        m = self.main
        out: list[tuple[str, str, object]] = []
        for item in NAV:
            if item[0] != "section":
                out.append((f"📄  {t(item[2])}", t("Página"), lambda k=item[0]: m.go(k)))
        actions = [
            ("Escanear ahora", lambda: m.start_scan()), ("Cambiar tema claro/oscuro", m.toggle_theme),
            ("Exportar CSV", m.export_csv), ("Guardar informe (PDF)", lambda: m.save_report("pdf")),
            ("Hacer test de velocidad", lambda: (m.go("connection"), m.pages["connection"].run_speed())),
            ("Auditoría de seguridad", lambda: m.go("audit")),
            ("Revisar este equipo", lambda: (m.go("audit"), m.pages["audit"].show_tab(2))),
            ("Reservar IP en el router", m.open_reservations),
            ("Código QR para invitados", lambda: m.go("wifi")),
            ("Expediente para la operadora", lambda: m.go("connection")),
            ("Modo laboratorio", lambda: (m.go("learn"), m.pages["learn"].show_tab("lab"))),
            ("Analizar captura (.pcap)", lambda: (m.go("learn"), m.pages["learn"].show_tab("pcap"))),
            ("Modo profesor", lambda: (m.go("learn"), m.pages["learn"].show_tab("teacher"))),
        ]
        out += [(f"⚡  {t(text)}", t("Acción"), fn) for text, fn in actions]
        for d in m.devices if m.local else []:
            extra = " · ".join(x for x in (d.ip, d.mac, d.vendor, d.owner) if x)
            out.append((f"🖥  {d.display_name}  —  {extra}", t("Aparato"), lambda k=d.key: m.open_device(k)))
        return out

    def filter(self, text: str) -> None:
        words = _fold(text).split()
        self.list.clear()
        for title, kind, fn in self.entries:
            hay = _fold(f"{title} {kind}")
            if all(w in hay for w in words):
                item = QListWidgetItem(f"{title}    ·  {kind}")
                item.setData(Qt.UserRole, fn)
                self.list.addItem(item)
        if self.list.count():
            self.list.setCurrentRow(0)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() in (Qt.Key_Down, Qt.Key_Up) and self.list.count():
            row = self.list.currentRow() + (1 if event.key() == Qt.Key_Down else -1)
            self.list.setCurrentRow(max(0, min(self.list.count() - 1, row)))
            return
        super().keyPressEvent(event)

    def run_current(self) -> None:
        item = self.list.currentItem()
        if item is None:
            return
        fn = item.data(Qt.UserRole)
        self.accept()
        fn()
