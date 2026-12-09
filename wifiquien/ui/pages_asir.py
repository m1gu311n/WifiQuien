"""Pestaña «SMR · ASIR» de Aprender: temario por nivel y módulo, herramientas, ejercicios, prácticas, casos,
tests y comandos. Todo se puede filtrar por nivel (SMR o ASIR) y por módulo (tema)."""

from __future__ import annotations

import html
import random
import re
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QAbstractItemView, QButtonGroup, QComboBox, QFileDialog, QHBoxLayout, QHeaderView, QLineEdit, QListWidget,
    QMessageBox, QRadioButton, QSpinBox, QStackedWidget, QTableWidget, QTableWidgetItem, QTabWidget, QTextBrowser,
    QVBoxLayout, QWidget,
)

from wifiquien import APP_NAME, learn_asir, practice, study, subnetting
from wifiquien.i18n import t
from wifiquien.ui import theme
from wifiquien.ui.common import Card, Notice, Pill, button, clear_layout, label, scroll_page
from wifiquien.ui.dialogs import QuizWidget

if TYPE_CHECKING:
    from wifiquien.ui.window import MainWindow

LEVEL_ITEMS = [("Todos los niveles", None), ("SMR · grado medio", "SMR"), ("ASIR · grado superior", "ASIR")]


def _css() -> str:
    return (f"<style>h2{{color:{theme.ACCENT}; margin-bottom:6px}} code, pre{{background:{theme.CODE_BG}; "
            f"padding:1px 4px; font-family:Consolas}} p, li, td{{line-height:140%; font-size:10.5pt}} "
            f"th{{background:{theme.CODE_BG}}}</style>")


class LevelFilter(QWidget):
    """Dos desplegables enlazados: nivel y módulo. Llama a `on_change` cuando cambia cualquiera."""

    def __init__(self, on_change, with_all_levels: bool = True, default_level: str | None = None):
        super().__init__()
        self.on_change = on_change
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(label(t("Nivel:")))
        self.level = QComboBox()
        self.items = [x for x in LEVEL_ITEMS if with_all_levels or x[1]]
        for text, _code in self.items:
            self.level.addItem(t(text))
        lay.addWidget(self.level)
        lay.addWidget(label(t("Módulo:")))
        self.module = QComboBox()
        self.module.setMinimumWidth(320)
        lay.addWidget(self.module)
        lay.addStretch()
        if default_level:
            self.level.setCurrentIndex(next(i for i, x in enumerate(self.items) if x[1] == default_level))
        self._fill_modules()
        self.level.currentIndexChanged.connect(self._level_changed)
        self.module.currentIndexChanged.connect(lambda _i: self.on_change())

    def _fill_modules(self) -> None:
        self.module.blockSignals(True)
        self.module.clear()
        self.module.addItem(t("Todos los módulos"), None)
        for code in study.modules(self.level_code()):
            self.module.addItem(f"{study.MODULE_LEVEL[code]} · {code} · {t(study.MODULE_NAMES[code])}", code)
        self.module.blockSignals(False)

    def _level_changed(self, _i) -> None:
        self._fill_modules()
        self.on_change()

    def level_code(self) -> str | None:
        return self.items[max(0, self.level.currentIndex())][1]

    def module_code(self) -> str | None:
        return self.module.currentData()

    def set(self, level: str | None, module: str | None = None) -> None:
        """Atajo (también para las pruebas): elige nivel y módulo por código."""
        self.level.setCurrentIndex(next(i for i, x in enumerate(self.items) if x[1] == level))
        idx = self.module.findData(module) if module else 0
        self.module.setCurrentIndex(max(0, idx))


# ------------------------------------------------------------------------------------------- temario
class _Syllabus(QWidget):
    def __init__(self, main: "MainWindow"):
        super().__init__()
        self.main = main
        self.cards: list = []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 10, 0, 0)
        self.filter = LevelFilter(self.refresh)
        lay.addWidget(self.filter)
        body = QHBoxLayout()
        self.toc = QListWidget()
        self.toc.setObjectName("plain")
        self.toc.setFixedWidth(360)
        self.toc.currentRowChanged.connect(self.show_card)
        body.addWidget(self.toc)
        right = QVBoxLayout()
        self.browser = QTextBrowser()
        right.addWidget(self.browser, 1)
        cmd = Card(margins=12, spacing=6)
        cmd.add(label("<b>" + t("Pruébalo tú") + "</b>"))
        crow = QHBoxLayout()
        self.cmd_label = label("", "mono", selectable=True)
        self.cmd_label.setStyleSheet(f"background:{theme.SIDEBAR}; color:#d8f3ef; padding:8px 10px;"
                                     "border-radius:6px; font-family:Consolas, monospace; font-size:10.5pt;")
        crow.addWidget(self.cmd_label, 1)
        crow.addWidget(button(t("Copiar"), None, lambda: QGuiApplication.clipboard().setText(self.cmd_label.text())))
        cmd.add(crow)
        self.cmd_hint = label("", "small", wrap=True)
        cmd.add(self.cmd_hint)
        right.addWidget(cmd)
        body.addLayout(right, 1)
        lay.addLayout(body, 1)

    def refresh(self) -> None:
        self.cards = study.cards(self.main.learn_context(), self.filter.level_code(), self.filter.module_code())
        self.toc.blockSignals(True)
        self.toc.clear()
        for i, c in enumerate(self.cards, 1):
            self.toc.addItem(f"{study.MODULE_LEVEL[c.module]} · {c.module} · {i}. {c.title}")
            self.toc.item(self.toc.count() - 1).setToolTip(c.title)
        self.toc.blockSignals(False)
        self.toc.setCurrentRow(0 if self.cards else -1)
        self.show_card(self.toc.currentRow())

    def show_card(self, idx: int) -> None:
        if not (0 <= idx < len(self.cards)):
            self.browser.setHtml("")
            return
        c = self.cards[idx]
        lvl = study.MODULE_LEVEL[c.module]
        mod = f"<p style='color:{theme.MUTED}'>{lvl} · {c.module} · {t(study.MODULE_NAMES[c.module])}</p>"
        self.browser.setHtml(f"{_css()}{mod}<h2>{c.title}</h2>{c.body}")
        self.cmd_label.setText(c.command)
        self.cmd_hint.setText(c.command_hint)


# --------------------------------------------------------------------------------------- herramientas
class _Tools(QWidget):
    """Conversor de bases (SMR), calculadora IPv4, planificador VLSM y herramienta IPv6 (ASIR)."""

    def __init__(self, main: "MainWindow"):
        super().__init__()
        self.main = main
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(0, 10, 8, 0)
        lay.setSpacing(12)

        conv = Card(t("Conversor binario · decimal · hexadecimal"),
                    t("Escribe un número en decimal (200), binario (0b11001000) o hexadecimal (0xC8)."))
        crow = QHBoxLayout()
        self.conv_in = QLineEdit()
        self.conv_in.setPlaceholderText("200 · 0b11001000 · 0xC8")
        self.conv_in.returnPressed.connect(self.convert)
        crow.addWidget(self.conv_in, 1)
        crow.addWidget(button(t("Convertir"), "primary", self.convert))
        conv.add(crow)
        self.conv_out = label("", wrap=True, selectable=True)
        conv.add(self.conv_out)
        lay.addWidget(conv)

        calc = Card(t("Calculadora IPv4"), t("IP con prefijo (192.168.1.130/26) o con máscara (192.168.1.130 "
                                              "255.255.255.192). Te enseña el cálculo en binario."))
        row = QHBoxLayout()
        self.calc_in = QLineEdit()
        self.calc_in.setPlaceholderText("192.168.1.130/26")
        self.calc_in.returnPressed.connect(self.calc)
        row.addWidget(self.calc_in, 1)
        row.addWidget(button(t("Mi red"), None, self.use_mine))
        row.addWidget(button(t("Calcular"), "primary", self.calc))
        calc.add(row)
        self.calc_out = QTextBrowser()
        self.calc_out.setMinimumHeight(330)
        calc.add(self.calc_out)
        split_row = QHBoxLayout()
        split_row.addWidget(label(t("Dividir en subredes /")))
        self.split_prefix = QSpinBox()
        self.split_prefix.setRange(1, 32)
        self.split_prefix.setValue(26)
        split_row.addWidget(self.split_prefix)
        split_row.addWidget(button(t("Dividir"), None, self.split))
        split_row.addStretch()
        calc.add(split_row)
        lay.addWidget(calc)

        vl = Card(t("Planificador VLSM"), t("Escribe la red de partida y cuántos equipos necesita cada subred. "
                                            "WifiQuién las ordena de mayor a menor y las coloca sin huecos."))
        brow = QHBoxLayout()
        brow.addWidget(label(t("Red de partida:")))
        self.vl_base = QLineEdit("192.168.10.0/24")
        brow.addWidget(self.vl_base, 1)
        vl.add(brow)
        self.vl_table = QTableWidget(4, 2)
        self.vl_table.setHorizontalHeaderLabels([t("Subred / departamento"), t("Equipos")])
        self.vl_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        for r, (n, h) in enumerate([("Administración", "60"), ("Ventas", "28"), ("Dirección", "12"),
                                    ("Enlace routers", "2")]):
            self.vl_table.setItem(r, 0, QTableWidgetItem(n))
            self.vl_table.setItem(r, 1, QTableWidgetItem(h))
        self.vl_table.setMinimumHeight(170)
        vl.add(self.vl_table)
        vrow = QHBoxLayout()
        vrow.addWidget(button(t("Añadir fila"), None, lambda: self.vl_table.insertRow(self.vl_table.rowCount())))
        vrow.addWidget(button(t("Quitar fila"), None, self.remove_row))
        vrow.addStretch()
        vrow.addWidget(button(t("Calcular VLSM"), "primary", self.run_vlsm))
        vl.add(vrow)
        self.vl_out = QTextBrowser()
        self.vl_out.setMinimumHeight(200)
        vl.add(self.vl_out)
        lay.addWidget(vl)

        v6 = Card(t("Herramienta IPv6"), t("Escribe una dirección IPv6 (con o sin /prefijo) para comprimirla, "
                                           "expandirla y ver su tipo, o una MAC para calcular su EUI-64."))
        r6 = QHBoxLayout()
        self.v6_in = QLineEdit()
        self.v6_in.setPlaceholderText("2001:db8:0:0:1::5/64  ·  00:1A:2B:3C:4D:5E")
        self.v6_in.returnPressed.connect(self.run_v6)
        r6.addWidget(self.v6_in, 1)
        r6.addWidget(button(t("Mi MAC"), None, self.use_my_mac))
        r6.addWidget(button(t("Analizar"), "primary", self.run_v6))
        v6.add(r6)
        self.v6_out = QTextBrowser()
        self.v6_out.setMinimumHeight(140)
        v6.add(self.v6_out)
        lay.addWidget(v6)
        lay.addStretch()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll_page(inner))

    def _error(self, box: QTextBrowser, exc: Exception) -> None:
        box.setHtml(f"<p style='color:{theme.DANGER}'>{html.escape(str(exc))}</p>")

    def convert(self) -> None:
        text = self.conv_in.text().strip().lower().replace(" ", "")
        try:
            if text.startswith("0b"):
                n = int(text[2:], 2)
            elif text.startswith(("0x", "#")):
                n = int(text.lstrip("#")[2:] if text.startswith("0x") else text[1:], 16)
            else:
                n = int(text)
            if n < 0 or n > 2**32 - 1:
                raise ValueError
        except ValueError:
            self.conv_out.setText(f"<span style='color:{theme.DANGER}'>{t('Número no válido')}</span>")
            return
        bits = f"{n:b}"
        bits = bits.zfill((len(bits) + 7) // 8 * 8)
        grouped = " ".join(bits[i:i + 8] for i in range(0, len(bits), 8))
        self.conv_out.setText(f"<b>{t('Decimal')}:</b> {n} &nbsp; <b>{t('Binario')}:</b> <code>{grouped}</code> "
                              f"&nbsp; <b>{t('Hexadecimal')}:</b> <code>{n:X}</code>")

    def use_mine(self) -> None:
        ctx = self.main.learn_context()
        if ctx.local_ip and ctx.network:
            self.calc_in.setText(f"{ctx.local_ip}/{ctx.network.split('/')[1]}")
            self.calc()
        else:
            self.calc_out.setHtml(t("Haz un escaneo primero para usar los datos de tu red."))

    def calc(self) -> None:
        try:
            i = subnetting.ipv4_info(self.calc_in.text())
        except ValueError as exc:
            self._error(self.calc_out, exc)
            return
        rows = [(t("Dirección de red"), i.network), (t("Máscara"), f"{i.netmask} (/{i.prefix})"),
                (t("Wildcard"), i.wildcard), (t("Broadcast"), i.broadcast),
                (t("Rango de equipos"), f"{i.first} – {i.last}"),
                (t("Equipos utilizables"), f"{i.hosts:,}".replace(",", ".")),
                (t("Direcciones en total"), f"{i.total:,}".replace(",", ".")), (t("Tipo"), i.kind),
                (t("Clase histórica"), i.klass)]
        table = "".join(f"<tr><td><b>{k}</b></td><td><code>{v}</code></td></tr>" for k, v in rows)
        binary = (f"<p><b>{t('En binario')}</b> ({t('verde: red, naranja: equipo')})</p>"
                  f"<pre>IP       {i.ip_bits}\n{t('Máscara').ljust(8)} {i.mask_bits}</pre>"
                  f"<p><code><span style='color:{theme.ACCENT}'>{i.net_bits}</span>"
                  f"<span style='color:#d9822b'>{i.host_bits}</span></code></p>")
        self.calc_out.setHtml(_css() + f"<table cellpadding='3'>{table}</table>{binary}")
        self.split_prefix.setMinimum(i.prefix)

    def split(self) -> None:
        try:
            i = subnetting.ipv4_info(self.calc_in.text())
            subs = subnetting.split(f"{i.network}/{i.prefix}", self.split_prefix.value())
        except ValueError as exc:
            self._error(self.calc_out, exc)
            return
        shown = subs[:256]
        rows = "".join(f"<tr><td>{n}</td><td><code>{s}</code></td><td><code>{s.broadcast_address}</code></td></tr>"
                       for n, s in enumerate(shown, 1))
        more = f"<p>… {t('y')} {len(subs) - len(shown)} {t('más')}</p>" if len(subs) > len(shown) else ""
        self.calc_out.setHtml(_css() + f"<p><b>{len(subs)} {t('subredes')}</b></p><table cellpadding='3'>"
                              f"<tr><th>#</th><th>{t('Subred')}</th><th>Broadcast</th></tr>{rows}</table>{more}")

    def remove_row(self) -> None:
        r = self.vl_table.currentRow()
        self.vl_table.removeRow(r if r >= 0 else self.vl_table.rowCount() - 1)

    def run_vlsm(self) -> None:
        needs = []
        try:
            for r in range(self.vl_table.rowCount()):
                name = (self.vl_table.item(r, 0).text() if self.vl_table.item(r, 0) else "").strip()
                hosts = (self.vl_table.item(r, 1).text() if self.vl_table.item(r, 1) else "").strip()
                if not name and not hosts:
                    continue
                if not hosts.isdigit() or int(hosts) < 1:
                    raise ValueError(f"{t('Fila')} {r + 1}: {t('escribe un número de equipos')}")
                needs.append((name or f"{t('Subred')} {r + 1}", int(hosts)))
            plan = subnetting.vlsm(self.vl_base.text().strip(), needs)
        except ValueError as exc:
            self._error(self.vl_out, exc)
            return
        rows = "".join(f"<tr><td>{html.escape(x.name)}</td><td>{x.needed}</td><td><code>{x.network}/{x.prefix}</code>"
                       f"</td><td><code>{x.first} – {x.last}</code></td><td><code>{x.broadcast}</code></td>"
                       f"<td>{x.capacity}</td><td>{x.waste}</td></tr>" for x in plan.rows)
        free = ", ".join(f"<code>{f}</code>" for f in plan.free) or t("ninguna")
        self.vl_out.setHtml(_css() + "<table cellpadding='3'><tr>" + "".join(
            f"<th>{t(h)}</th>" for h in ("Subred", "Pide", "Red", "Rango", "Broadcast", "Caben", "Sobran"))
            + f"</tr>{rows}</table><p>{t('Libre para crecer')}: {free}</p>")

    def use_my_mac(self) -> None:
        mac = self.main.learn_context().local_mac
        if mac:
            self.v6_in.setText(mac)
            self.run_v6()
        else:
            self.v6_out.setHtml(t("Haz un escaneo primero para usar los datos de tu red."))

    def run_v6(self) -> None:
        text = self.v6_in.text().strip()
        try:
            if re.fullmatch(r"([0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}|[0-9A-Fa-f]{12}", text):
                ll = subnetting.eui64_link_local(text)
                self.v6_out.setHtml(_css() + f"<p>{t('Enlace local EUI-64')}: <code>{ll}</code></p>"
                                    f"<p>{t('Expandida')}: <code>{subnetting.ipv6_info(ll).exploded}</code></p>")
                return
            i = subnetting.ipv6_info(text)
        except ValueError as exc:
            self._error(self.v6_out, exc)
            return
        extra = ""
        if i.network:
            extra = f"<p>{t('Red')}: <code>{i.network}</code>"
            if i.subnets_64:
                extra += f" · {t('redes /64 que contiene')}: {i.subnets_64:,}".replace(",", ".")
            extra += "</p>"
        self.v6_out.setHtml(_css() + f"<p>{t('Comprimida')}: <code>{i.compressed}</code></p>"
                            f"<p>{t('Expandida')}: <code>{i.exploded}</code></p><p>{t('Tipo')}: {i.kind}</p>{extra}")


# ------------------------------------------------------------------------------------------ ejercicios
class _Exercises(QWidget):
    def __init__(self, main: "MainWindow"):
        super().__init__()
        self.main = main
        self.exercises: list[subnetting.Exercise] = []
        self.results: list[subnetting.Graded] = []
        self.inputs: dict[str, QLineEdit] = {}
        self.marks: dict[str, Pill] = {}
        self.notes: dict[str, object] = {}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 10, 0, 0)
        lay.addWidget(label(t("Ejercicios que se corrigen solos, separados por nivel y tema. Con el mismo número de "
                              "examen salen los mismos ejercicios: el profesor puede dar un número y corregir con "
                              "«Modo profesor»."), "muted", wrap=True))
        top = QHBoxLayout()
        top.addWidget(label(t("Nivel:")))
        self.level = QComboBox()
        for text, _code in LEVEL_ITEMS[1:]:
            self.level.addItem(t(text))
        self.level.currentIndexChanged.connect(self._fill_sets)
        top.addWidget(self.level)
        top.addWidget(label(t("Tema:")))
        self.kind = QComboBox()
        self.kind.setMinimumWidth(320)
        top.addWidget(self.kind, 1)
        lay.addLayout(top)
        top2 = QHBoxLayout()
        top2.addWidget(label(t("Nº de examen:")))
        self.seed = QSpinBox()
        self.seed.setRange(1, 999999)
        self.seed.setValue(random.randint(1, 999999))
        top2.addWidget(self.seed)
        top2.addWidget(label(t("Ejercicios:")))
        self.count = QSpinBox()
        self.count.setRange(3, 30)
        self.count.setValue(10)
        top2.addWidget(self.count)
        top2.addWidget(button(t("Generar"), "primary", self.generate))
        top2.addWidget(button(t("Otro número"), None, lambda: (self.seed.setValue(random.randint(1, 999999)),
                                                               self.generate())))
        top2.addWidget(label(t("Nombre del alumno/a:")))
        self.student = QLineEdit()
        self.student.setPlaceholderText(t("Opcional, sale en la hoja"))
        top2.addWidget(self.student, 1)
        lay.addLayout(top2)
        self.inner = QWidget()
        self.list_lay = QVBoxLayout(self.inner)
        self.list_lay.setContentsMargins(0, 0, 8, 0)
        self.list_lay.setSpacing(8)
        lay.addWidget(scroll_page(self.inner), 1)
        bar = QHBoxLayout()
        self.score_lbl = label("", "h3")
        bar.addWidget(self.score_lbl)
        bar.addStretch()
        bar.addWidget(button(t("Ver soluciones"), None, self.solutions))
        bar.addWidget(button(t("Guardar hoja (HTML)"), None, self.save))
        bar.addWidget(button(t("Exportar para el profesor"), None, self.export_teacher))
        bar.addWidget(button(t("Corregir"), "primary", self.grade))
        lay.addLayout(bar)
        self._fill_sets()

    def level_code(self) -> str:
        return LEVEL_ITEMS[1:][max(0, self.level.currentIndex())][1]

    def set_level(self, code: str) -> None:
        self.level.setCurrentIndex(next(i for i, x in enumerate(LEVEL_ITEMS[1:]) if x[1] == code))

    def _fill_sets(self, *_a) -> None:
        self.kind.blockSignals(True)
        self.kind.clear()
        for text, kinds in study.exercise_sets(self.level_code()):
            self.kind.addItem(t(text), kinds)
        self.kind.blockSignals(False)
        self.generate()

    def generate(self) -> None:
        kinds = self.kind.currentData() or study.exercise_sets(self.level_code())[0][1]
        self.exercises = study.exam(self.seed.value(), list(kinds), self.count.value())
        clear_layout(self.list_lay)
        self.inputs, self.marks, self.notes = {}, {}, {}
        for n, ex in enumerate(self.exercises, 1):
            card = Card(margins=12, spacing=6)
            top = QHBoxLayout()
            top.addWidget(label(f"<b>{n}.</b> <span style='color:{theme.MUTED}'>[{t(study.KINDS[ex.kind])}]</span> "
                                f"{html.escape(ex.question)}", wrap=True), 1)
            mark = Pill("info", t("Sin responder"))
            top.addWidget(mark)
            card.add(top)
            edit = QLineEdit()
            edit.setPlaceholderText(t("Tu respuesta"))
            edit.returnPressed.connect(self.grade)
            card.add(edit)
            note = label("", "small", wrap=True)
            note.hide()
            card.add(note)
            self.inputs[ex.id], self.marks[ex.id], self.notes[ex.id] = edit, mark, note
            self.list_lay.addWidget(card)
        self.list_lay.addStretch()
        self.results = []
        self.score_lbl.setText("")

    def grade(self) -> None:
        self.results = [study.grade(ex, self.inputs[ex.id].text()) for ex in self.exercises]
        for r in self.results:
            note = self.notes[r.step.id]
            if not r.answer.strip():
                self.marks[r.step.id].set("info", t("Sin responder"))
                note.hide()
            elif r.ok:
                self.marks[r.step.id].set("ok", t("Bien"))
                note.hide()
            else:
                self.marks[r.step.id].set("riesgo", t("Revisa"))
                note.setText(f"{t('Pista')}: {html.escape(r.step.how)}")
                note.show()
        good = sum(1 for r in self.results if r.ok)
        self.score_lbl.setText(f"{t('Nota')}: {good} / {len(self.results)} · "
                               f"{round(10 * good / len(self.results), 1) if self.results else 0}")

    def solutions(self) -> None:
        if QMessageBox.question(self, APP_NAME, t("¿Enseñar todas las soluciones? Hazlo cuando hayas terminado.")) \
                != QMessageBox.Yes:
            return
        for ex in self.exercises:
            note = self.notes[ex.id]
            note.setText(f"{t('Solución')}: <b>{html.escape(ex.expected)}</b> — {html.escape(ex.how)}")
            note.show()

    def _tag(self) -> str:
        return f"{self.level_code()} · {t('examen nº')} {self.seed.value()}"

    def save(self) -> None:
        self.grade()
        path, _ = QFileDialog.getSaveFileName(self, t("Guardar hoja"),
                                              f"ejercicios-{self.level_code().lower()}-{self.seed.value()}.html",
                                              "HTML (*.html)")
        if not path:
            return
        Path(path).write_text(practice.worksheet_html(self.results, self.student.text(), self._tag()),
                              encoding="utf-8")
        QMessageBox.information(self, APP_NAME, t("Hoja guardada. Se abre en cualquier navegador."))

    def export_teacher(self) -> None:
        from wifiquien import teacher

        self.grade()
        if not self.student.text().strip():
            QMessageBox.information(self, APP_NAME, t("Escribe tu nombre arriba para que tu profesor/a sepa de quién es."))
            return
        name = "".join(c for c in self.student.text().strip() if c.isalnum() or c in " -_")[:40] or "alumno"
        path, _ = QFileDialog.getSaveFileName(
            self, t("Exportar práctica"), f"ejercicios-{self.level_code().lower()}-{self.seed.value()}-{name}.json",
            "JSON (*.json)")
        if not path:
            return
        teacher.save(teacher.export_results(self.results, self.student.text(), network=self._tag()), path)
        QMessageBox.information(self, APP_NAME, t("Práctica exportada. Entrégale el archivo a tu profesor/a."))


# --------------------------------------------------------------------------------------------- prácticas
class _Practices(QWidget):
    """Práctica guiada SMR (datos básicos de tu red) o ASIR (cálculos binarios, subredes e IPv6)."""

    def __init__(self, main: "MainWindow"):
        super().__init__()
        from wifiquien.ui.pages_learn import _Practice

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 10, 0, 0)
        top = QHBoxLayout()
        top.addWidget(label(t("Nivel:")))
        self.level = QComboBox()
        self.level.addItem(t("SMR · grado medio"))
        self.level.addItem(t("ASIR · grado superior"))
        top.addWidget(self.level)
        top.addStretch()
        lay.addLayout(top)
        self.stack = QStackedWidget()
        self.smr = _Practice(main, practice.steps(), "practica-smr")
        self.asir = _Practice(main, practice.asir_steps(), "practica-asir")
        self.stack.addWidget(self.smr)
        self.stack.addWidget(self.asir)
        self.level.currentIndexChanged.connect(self.stack.setCurrentIndex)
        lay.addWidget(self.stack, 1)


# ------------------------------------------------------------------------------------ casos prácticos
class _Cases(QWidget):
    def __init__(self):
        super().__init__()
        self.solved: dict[str, bool] = {}
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 10, 0, 0)
        outer.addWidget(label(t("Averías reales para diagnosticar como en un examen práctico o en tu primer trabajo. "
                                "Lee los datos, elige la causa y comprueba."), "muted", wrap=True))
        self.filter = LevelFilter(self.refresh)
        outer.addWidget(self.filter)
        self.score = label("", "h3")
        outer.addWidget(self.score)
        self.inner = QWidget()
        self.list_lay = QVBoxLayout(self.inner)
        self.list_lay.setContentsMargins(0, 0, 8, 0)
        self.list_lay.setSpacing(12)
        outer.addWidget(scroll_page(self.inner), 1)
        self.refresh()

    def refresh(self) -> None:
        clear_layout(self.list_lay)
        self.shown = study.cases(self.filter.level_code(), self.filter.module_code())
        self.checkers: dict[str, object] = {}
        for case in self.shown:
            self.list_lay.addWidget(self._card(case))
        self.list_lay.addStretch()
        self._update_score()

    def _card(self, case) -> Card:
        card = Card(f"{study.MODULE_LEVEL[case.module]} · {case.module} · {case.title}")
        situation = QTextBrowser()
        situation.setHtml(_css() + case.situation)
        situation.setMaximumHeight(150)
        card.add(situation)
        group = QButtonGroup(card)
        for i, opt in enumerate(case.options):
            rb = QRadioButton(opt)
            group.addButton(rb, i)
            card.add(rb)
        result = label("", wrap=True)
        result.hide()
        row = QHBoxLayout()
        row.addStretch()

        def check(choice=None):
            choice = group.checkedId() if choice is None else choice
            if choice < 0:
                result.setText(t("Elige una respuesta."))
                result.show()
                return None
            ok = study.check_case(case, choice)
            self.solved.setdefault(case.id, ok)
            color = theme.ACCENT if ok else theme.DANGER
            head = t("✅ Correcto.") if ok else t("❌ No era esa.")
            result.setText(f"<span style='color:{color}; font-weight:600'>{head}</span> {html.escape(case.explanation)}"
                           f"<br><b>{t('Cómo se arregla')}:</b> {html.escape(case.fix)}")
            result.show()
            self._update_score()
            return ok

        self.checkers[case.id] = check
        row.addWidget(button(t("Comprobar"), "primary", lambda: check()))
        card.add(row)
        card.add(result)
        return card

    def _update_score(self) -> None:
        good = sum(1 for c in self.shown if self.solved.get(c.id))
        self.score.setText(f"{t('Resueltos a la primera')}: {good} / {len(self.shown)}")


# ----------------------------------------------------------------------------------------------- test
class _Quiz(QWidget):
    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 10, 0, 0)
        self.filter = LevelFilter(lambda: None)
        lay.addWidget(self.filter)
        top = QHBoxLayout()
        top.addWidget(label(t("Preguntas:")))
        self.count = QSpinBox()
        self.count.setRange(5, len(study.bank()))
        self.count.setValue(15)
        top.addWidget(self.count)
        top.addWidget(button(t("Nuevo test"), "primary", lambda: self.quiz.restart()))
        top.addStretch()
        lay.addLayout(top)
        card = Card(margins=22)
        self.quiz = QuizWidget(source=self.questions)
        card.add(self.quiz, 1)
        lay.addWidget(card, 1)

    def questions(self):
        level = self.filter.level_code() if hasattr(self, "filter") else None
        module = self.filter.module_code() if hasattr(self, "filter") else None
        count = self.count.value() if hasattr(self, "count") else 15
        return study.quiz(level, module, count)


# ------------------------------------------------------------------------------------------- comandos
class _Commands(QWidget):
    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 10, 0, 0)
        lay.addWidget(label(t("Equivalencias de comandos entre Windows, Linux y Cisco IOS. Doble clic en una celda "
                              "para copiarla."), "muted", wrap=True))
        self.search = QLineEdit()
        self.search.setPlaceholderText("🔎  " + t("Busca: rutas, DNS, VLAN, cortafuegos…"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.refresh)
        lay.addWidget(self.search)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels([t("Tarea"), "Windows", "Linux", "Cisco IOS"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.cellDoubleClicked.connect(
            lambda r, c: QGuiApplication.clipboard().setText(self.table.item(r, c).text()))
        lay.addWidget(self.table, 1)
        self.refresh()

    def refresh(self) -> None:
        rows = learn_asir.commands_search(self.search.text())
        self.table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, val in enumerate(row):
                self.table.setItem(r, c, QTableWidgetItem(t(val) if c == 0 else val))
        self.table.resizeRowsToContents()


# ----------------------------------------------------------------------------------------------- todo
class StudyTab(QWidget):
    def __init__(self, main: "MainWindow"):
        super().__init__()
        self.main = main
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 10, 0, 0)
        lay.addWidget(Notice(t("De <b>SMR</b> (grado medio: Redes Locales, Servicios en Red, Seguridad Informática) a "
                               "<b>ASIR</b> (grado superior: PAR, SRI y SAD), con tu red como ejemplo. Elige nivel y "
                               "módulo en cada apartado: temario, ejercicios por tema que se corrigen solos, prácticas, "
                               "averías para diagnosticar y tests tipo examen."), "info", "🎓"))
        self.tabs = QTabWidget()
        self.syllabus = _Syllabus(main)
        self.tools = _Tools(main)
        self.exercises = _Exercises(main)
        self.practices = _Practices(main)
        self.practice = self.practices.asir          # compatibilidad con la 0.8.0
        self.cases = _Cases()
        self.quiz = _Quiz()
        self.commands = _Commands()
        self.tabs.addTab(self.syllabus, "📚  " + t("Temario"))
        self.tabs.addTab(self.exercises, "📝  " + t("Ejercicios"))
        self.tabs.addTab(self.practices, "🧪  " + t("Prácticas"))
        self.tabs.addTab(self.cases, "🔍  " + t("Casos prácticos"))
        self.tabs.addTab(self.quiz, "✅  " + t("Exámenes tipo test"))
        self.tabs.addTab(self.tools, "🧮  " + t("Calculadoras"))
        self.tabs.addTab(self.commands, "⌨️  " + t("Comandos"))
        lay.addWidget(self.tabs, 1)

    def refresh(self) -> None:
        self.syllabus.refresh()


AsirTab = StudyTab   # nombre de la 0.8.0
