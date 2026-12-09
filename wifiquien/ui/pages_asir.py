"""Pestaña «ASIR» de Aprender: temario por módulos, subnetting, ejercicios, práctica, casos, test y comandos."""

from __future__ import annotations

import html
import random
import re
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QAbstractItemView, QButtonGroup, QComboBox, QFileDialog, QHBoxLayout, QHeaderView, QLineEdit, QListWidget,
    QMessageBox, QRadioButton, QSpinBox, QTableWidget, QTableWidgetItem, QTabWidget, QTextBrowser, QVBoxLayout,
    QWidget,
)

from wifiquien import APP_NAME, learn_asir, practice, subnetting
from wifiquien.i18n import t
from wifiquien.ui import theme
from wifiquien.ui.common import Card, Notice, Pill, button, clear_layout, label, scroll_page
from wifiquien.ui.dialogs import QuizWidget

if TYPE_CHECKING:
    from wifiquien.ui.window import MainWindow

MODULE_FILTER = [("Todos los módulos", None), ("PAR · Planificación y Administración de Redes", "PAR"),
                 ("SRI · Servicios de Red e Internet", "SRI"), ("SAD · Seguridad y Alta Disponibilidad", "SAD")]


def _css() -> str:
    return (f"<style>h2{{color:{theme.ACCENT}; margin-bottom:6px}} code, pre{{background:{theme.CODE_BG}; "
            f"padding:1px 4px; font-family:Consolas}} p, li, td{{line-height:140%; font-size:10.5pt}} "
            f"th{{background:{theme.CODE_BG}}}</style>")


def _module_combo() -> QComboBox:
    combo = QComboBox()
    for text, _code in MODULE_FILTER:
        combo.addItem(t(text))
    return combo


# ------------------------------------------------------------------------------------------- temario
class _Syllabus(QWidget):
    def __init__(self, main: "MainWindow"):
        super().__init__()
        self.main = main
        self.all: list[learn_asir.AsirCard] = []
        self.cards: list[learn_asir.AsirCard] = []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 10, 0, 0)
        top = QHBoxLayout()
        top.addWidget(label(t("Módulo:")))
        self.module = _module_combo()
        self.module.currentIndexChanged.connect(self.refresh)
        top.addWidget(self.module)
        top.addStretch()
        lay.addLayout(top)
        body = QHBoxLayout()
        self.toc = QListWidget()
        self.toc.setObjectName("plain")
        self.toc.setFixedWidth(340)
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
        self.all = learn_asir.cards(self.main.learn_context())
        code = MODULE_FILTER[max(0, self.module.currentIndex())][1]
        self.cards = [c for c in self.all if code is None or c.module == code]
        row = max(0, self.toc.currentRow())
        self.toc.blockSignals(True)
        self.toc.clear()
        for i, c in enumerate(self.cards, 1):
            self.toc.addItem(f"{c.module} · {i}. {c.title}")
            self.toc.item(self.toc.count() - 1).setToolTip(c.title)
        self.toc.blockSignals(False)
        self.toc.setCurrentRow(min(row, len(self.cards) - 1))
        self.show_card(self.toc.currentRow())

    def show_card(self, idx: int) -> None:
        if not (0 <= idx < len(self.cards)):
            return
        c = self.cards[idx]
        mod = f"<p style='color:{theme.MUTED}'>{c.module} · {t(learn_asir.MODULES[c.module])}</p>"
        self.browser.setHtml(f"{_css()}{mod}<h2>{c.title}</h2>{c.body}")
        self.cmd_label.setText(c.command)
        self.cmd_hint.setText(c.command_hint)


# --------------------------------------------------------------------------------------- herramientas
class _Tools(QWidget):
    """Calculadora IPv4, planificador VLSM y herramienta IPv6."""

    def __init__(self, main: "MainWindow"):
        super().__init__()
        self.main = main
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(0, 10, 8, 0)
        lay.setSpacing(12)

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
                (t("Rango de equipos"), f"{i.first} – {i.last}"), (t("Equipos utilizables"), f"{i.hosts:,}".replace(",", ".")),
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
EXERCISE_SETS = [
    ("Todo (IPv4, VLSM e IPv6)", subnetting.EXAM_KINDS),
    ("IPv4 básico: red, broadcast, rango, equipos", ["red", "broadcast", "primero", "ultimo", "hosts", "mascara"]),
    ("Subnetting y VLSM", ["prefijo", "subred_n", "misma_red", "wildcard", "vlsm"]),
    ("Tipos de dirección", ["tipo"]),
    ("IPv6", ["v6_comprimir", "v6_expandir", "v6_eui64"]),
]


class _Exercises(QWidget):
    def __init__(self, main: "MainWindow"):
        super().__init__()
        self.main = main
        self.exercises: list[subnetting.Exercise] = []
        self.results: list[subnetting.Graded] = []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 10, 0, 0)
        lay.addWidget(label(t("Ejercicios de subnetting que se corrigen solos. Con el mismo número de examen salen "
                              "los mismos ejercicios: el profesor puede dar un número y corregir con «Modo profesor»."),
                            "muted", wrap=True))
        top = QHBoxLayout()
        top.addWidget(label(t("Tipo:")))
        self.kind = QComboBox()
        for text, _k in EXERCISE_SETS:
            self.kind.addItem(t(text))
        top.addWidget(self.kind)
        top.addWidget(label(t("Nº de examen:")))
        self.seed = QSpinBox()
        self.seed.setRange(1, 999999)
        self.seed.setValue(random.randint(1, 999999))
        top.addWidget(self.seed)
        top.addWidget(label(t("Ejercicios:")))
        self.count = QSpinBox()
        self.count.setRange(3, 30)
        self.count.setValue(10)
        top.addWidget(self.count)
        top.addWidget(button(t("Generar"), "primary", self.generate))
        top.addWidget(button(t("Otro número"), None, lambda: (self.seed.setValue(random.randint(1, 999999)),
                                                              self.generate())))
        top.addStretch()
        lay.addLayout(top)
        who = QHBoxLayout()
        who.addWidget(label(t("Nombre del alumno/a:")))
        self.student = QLineEdit()
        self.student.setPlaceholderText(t("Opcional, sale en la hoja"))
        who.addWidget(self.student, 1)
        lay.addLayout(who)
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
        self.generate()

    def generate(self) -> None:
        kinds = EXERCISE_SETS[max(0, self.kind.currentIndex())][1]
        self.exercises = subnetting.exam(self.seed.value(), list(kinds), self.count.value())
        clear_layout(self.list_lay)
        self.inputs: dict[str, QLineEdit] = {}
        self.marks: dict[str, Pill] = {}
        self.notes: dict[str, object] = {}
        for n, ex in enumerate(self.exercises, 1):
            card = Card(margins=12, spacing=6)
            top = QHBoxLayout()
            top.addWidget(label(f"<b>{n}.</b> <span style='color:{theme.MUTED}'>[{t(subnetting.KINDS[ex.kind])}]</span> "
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
        self.results = [subnetting.grade(ex, self.inputs[ex.id].text()) for ex in self.exercises]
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

    def save(self) -> None:
        self.grade()
        path, _ = QFileDialog.getSaveFileName(self, t("Guardar hoja"), f"subnetting-{self.seed.value()}.html",
                                              "HTML (*.html)")
        if not path:
            return
        Path(path).write_text(practice.worksheet_html(self.results, self.student.text(),
                                                      f"{t('examen nº')} {self.seed.value()}"), encoding="utf-8")
        QMessageBox.information(self, APP_NAME, t("Hoja guardada. Se abre en cualquier navegador."))

    def export_teacher(self) -> None:
        from wifiquien import teacher

        self.grade()
        if not self.student.text().strip():
            QMessageBox.information(self, APP_NAME, t("Escribe tu nombre arriba para que tu profesor/a sepa de quién es."))
            return
        name = "".join(c for c in self.student.text().strip() if c.isalnum() or c in " -_")[:40] or "alumno"
        path, _ = QFileDialog.getSaveFileName(self, t("Exportar práctica"), f"subnetting-{self.seed.value()}-{name}.json",
                                              "JSON (*.json)")
        if not path:
            return
        teacher.save(teacher.export_results(self.results, self.student.text(),
                                            network=f"examen {self.seed.value()}"), path)
        QMessageBox.information(self, APP_NAME, t("Práctica exportada. Entrégale el archivo a tu profesor/a."))


# ------------------------------------------------------------------------------------ casos prácticos
class _Cases(QWidget):
    def __init__(self):
        super().__init__()
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(0, 10, 8, 0)
        lay.setSpacing(12)
        lay.addWidget(label(t("Averías reales para diagnosticar como en un examen práctico o en tu primer trabajo. "
                              "Lee los datos, elige la causa y comprueba."), "muted", wrap=True))
        self.score = label("", "h3")
        lay.addWidget(self.score)
        self.solved: dict[str, bool] = {}
        for case in learn_asir.CASES:
            lay.addWidget(self._card(case))
        lay.addStretch()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll_page(inner))
        self._update_score()

    def _card(self, case: learn_asir.Case) -> Card:
        card = Card(f"{case.module} · {case.title}")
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

        def check():
            choice = group.checkedId()
            if choice < 0:
                result.setText(t("Elige una respuesta."))
                result.show()
                return
            ok = learn_asir.check_case(case, choice)
            self.solved.setdefault(case.id, ok)
            color = theme.ACCENT if ok else theme.DANGER
            head = t("✅ Correcto.") if ok else t("❌ No era esa.")
            result.setText(f"<span style='color:{color}; font-weight:600'>{head}</span> {html.escape(case.explanation)}"
                           f"<br><b>{t('Cómo se arregla')}:</b> {html.escape(case.fix)}")
            result.show()
            self._update_score()

        row.addWidget(button(t("Comprobar"), "primary", check))
        card.add(row)
        card.add(result)
        return card

    def _update_score(self) -> None:
        good = sum(1 for v in self.solved.values() if v)
        self.score.setText(f"{t('Resueltos a la primera')}: {good} / {len(learn_asir.CASES)}")


# ----------------------------------------------------------------------------------------------- test
class _AsirQuiz(QWidget):
    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 10, 0, 0)
        top = QHBoxLayout()
        top.addWidget(label(t("Módulo:")))
        self.module = _module_combo()
        top.addWidget(self.module)
        top.addWidget(label(t("Preguntas:")))
        self.count = QSpinBox()
        self.count.setRange(5, len(learn_asir.BANK))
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
        code = MODULE_FILTER[max(0, self.module.currentIndex())][1] if hasattr(self, "module") else None
        count = self.count.value() if hasattr(self, "count") else 15
        return learn_asir.quiz([code] if code else None, count)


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
class AsirTab(QWidget):
    def __init__(self, main: "MainWindow"):
        super().__init__()
        self.main = main
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 10, 0, 0)
        lay.addWidget(Notice(t("Nivel <b>ASIR</b>: los tres módulos de redes del ciclo (PAR, SRI y SAD) con tu red "
                               "como ejemplo, herramientas de subnetting, ejercicios ilimitados que se corrigen solos, "
                               "averías para diagnosticar y un banco de preguntas tipo examen."), "info", "🎓"))
        self.tabs = QTabWidget()
        self.syllabus = _Syllabus(main)
        self.tools = _Tools(main)
        self.exercises = _Exercises(main)
        from wifiquien.ui.pages_learn import _Practice

        self.practice = _Practice(main, practice.asir_steps(), "practica-asir")
        self.cases = _Cases()
        self.quiz = _AsirQuiz()
        self.commands = _Commands()
        self.tabs.addTab(self.syllabus, "📚  " + t("Temario"))
        self.tabs.addTab(self.tools, "🧮  " + t("Subnetting"))
        self.tabs.addTab(self.exercises, "📝  " + t("Ejercicios"))
        self.tabs.addTab(self.practice, "🧪  " + t("Práctica ASIR"))
        self.tabs.addTab(self.cases, "🔍  " + t("Casos prácticos"))
        self.tabs.addTab(self.quiz, "✅  " + t("Test ASIR"))
        self.tabs.addTab(self.commands, "⌨️  " + t("Comandos"))
        lay.addWidget(self.tabs, 1)

    def refresh(self) -> None:
        self.syllabus.refresh()
