"""Página «Aprender»: fichas, práctica guiada, test de repaso y glosario."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
    QTabWidget, QTextBrowser, QVBoxLayout, QWidget,
)

from wifiquien import APP_NAME, learn, practice
from wifiquien.i18n import t
from wifiquien.ui import theme
from wifiquien.ui.common import Card, Page, Pill, button, label, scroll_page
from wifiquien.ui.dialogs import QuizWidget

if TYPE_CHECKING:
    from wifiquien.ui.window import MainWindow


class _Cards(QWidget):
    def __init__(self, main: "MainWindow"):
        super().__init__()
        self.main = main
        self.index = 0
        self.cards: list[learn.Card] = []
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 10, 0, 0)
        lay.setSpacing(14)

        self.toc = QListWidget()
        self.toc.setObjectName("plain")
        self.toc.setFixedWidth(250)
        self.toc.currentRowChanged.connect(self.go_to)
        lay.addWidget(self.toc)

        right = QVBoxLayout()
        right.setSpacing(10)
        self.browser = QTextBrowser()
        self.browser.setOpenExternalLinks(False)
        right.addWidget(self.browser, 1)

        cmd = Card(margins=14, spacing=6)
        cmd.add(label("<b>" + t("Pruébalo tú") + "</b> — " + t("abre PowerShell o una terminal y escribe:")))
        crow = QHBoxLayout()
        self.cmd_label = label("", "mono", selectable=True)
        self.cmd_label.setStyleSheet(f"background:{theme.SIDEBAR}; color:#d8f3ef; padding:8px 10px;"
                                     "border-radius:6px; font-family:Consolas, monospace; font-size:10.5pt;")
        crow.addWidget(self.cmd_label, 1)
        crow.addWidget(button(t("Copiar"), None,
                              lambda: QGuiApplication.clipboard().setText(self.cmd_label.text())))
        cmd.add(crow)
        self.cmd_hint = label("", "small", wrap=True)
        cmd.add(self.cmd_hint)
        right.addWidget(cmd)

        nav = QHBoxLayout()
        self.b_prev = button(t("← Anterior"), None, lambda: self.go(-1))
        self.b_next = button(t("Siguiente →"), "primary", lambda: self.go(1))
        self.counter = label("", "muted")
        nav.addWidget(self.b_prev)
        nav.addStretch()
        nav.addWidget(self.counter)
        nav.addStretch()
        nav.addWidget(self.b_next)
        right.addLayout(nav)
        lay.addLayout(right, 1)

    def refresh(self) -> None:
        self.cards = learn.cards(self.main.learn_context())
        self.index = min(self.index, len(self.cards) - 1)
        self.toc.blockSignals(True)
        self.toc.clear()
        for i, c in enumerate(self.cards, 1):
            self.toc.addItem(f"{i}. {c.title}")
        self.toc.setCurrentRow(self.index)
        self.toc.blockSignals(False)
        self.show_card()

    def go(self, step: int) -> None:
        self.go_to(max(0, min(len(self.cards) - 1, self.index + step)))

    def go_to(self, idx: int) -> None:
        if idx < 0:
            return
        self.index = idx
        self.toc.blockSignals(True)
        self.toc.setCurrentRow(idx)
        self.toc.blockSignals(False)
        self.show_card()

    def show_card(self) -> None:
        if not self.cards:
            return
        card = self.cards[self.index]
        css = (f"<style>h2{{color:{theme.ACCENT}; margin-bottom:6px}} code{{background:{theme.CODE_BG}; "
               f"padding:1px 4px; font-family:Consolas}} p, li{{line-height:140%; font-size:10.5pt}}</style>")
        self.browser.setHtml(f"{css}<h2>{card.title}</h2>{card.body}")
        self.cmd_label.setText(card.command)
        self.cmd_hint.setText(card.command_hint)
        self.counter.setText(f"{t('Ficha')} {self.index + 1} {t('de')} {len(self.cards)}")
        self.b_prev.setEnabled(self.index > 0)
        self.b_next.setEnabled(self.index < len(self.cards) - 1)


class _Practice(QWidget):
    def __init__(self, main: "MainWindow", steps=None, file_stem: str = "practica-redes"):
        super().__init__()
        self.main = main
        self.steps = steps if steps is not None else practice.steps()
        self.file_stem = file_stem
        self.results: list[practice.Result] = []
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 10, 0, 0)
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(0, 0, 8, 0)
        lay.setSpacing(10)
        lay.addWidget(label(t("Una ficha de laboratorio que se corrige sola. Busca cada dato con el comando que se "
                              "indica, escríbelo y pulsa «Corregir». WifiQuién lo compara con lo que ha medido en tu "
                              "red. Al final puedes guardar la hoja para entregarla."), "muted", wrap=True))
        who = QHBoxLayout()
        who.addWidget(label(t("Nombre del alumno/a:")))
        self.student = QLineEdit()
        self.student.setPlaceholderText(t("Opcional, sale en la hoja"))
        who.addWidget(self.student, 1)
        lay.addLayout(who)

        self.inputs: dict[str, QLineEdit] = {}
        self.marks: dict[str, Pill] = {}
        self.explain: dict[str, object] = {}
        for i, st in enumerate(self.steps, 1):
            card = Card(margins=14, spacing=6)
            top = QHBoxLayout()
            top.addWidget(label(f"<b>{i}.</b> {st.question}", wrap=True), 1)
            mark = Pill("info", t("Sin responder"))
            self.marks[st.id] = mark
            top.addWidget(mark)
            card.add(top)
            hint = QHBoxLayout()
            cmd = label(st.command, "mono", selectable=True)
            cmd.setStyleSheet(f"background:{theme.CODE_BG}; padding:3px 8px; border-radius:4px;"
                              "font-family:Consolas, monospace;")
            hint.addWidget(cmd)
            hint.addWidget(label(st.hint, "small", wrap=True), 1)
            card.add(hint)
            edit = QLineEdit()
            edit.setPlaceholderText(t("Tu respuesta"))
            edit.returnPressed.connect(self.grade)
            self.inputs[st.id] = edit
            card.add(edit)
            exp = label("", "small", wrap=True)
            exp.hide()
            self.explain[st.id] = exp
            card.add(exp)
            lay.addWidget(card)
        lay.addStretch()
        outer.addWidget(scroll_page(inner), 1)

        bar = QHBoxLayout()
        self.score_lbl = label("", "h3")
        bar.addWidget(self.score_lbl)
        bar.addStretch()
        bar.addWidget(button(t("Borrar respuestas"), None, self.clear))
        bar.addWidget(button(t("Guardar hoja (HTML)"), None, self.save))
        bar.addWidget(button(t("Exportar para el profesor"), None, self.export_teacher,
                             t("Archivo .json que tu profesor/a puede importar en «Modo profesor»")))
        bar.addWidget(button(t("Corregir"), "primary", self.grade))
        outer.addLayout(bar)

    def grade(self) -> None:
        ctx = self.main.learn_context()
        self.results = []
        for st in self.steps:
            res = practice.grade(st, self.inputs[st.id].text(), ctx, len(self.main.devices))
            self.results.append(res)
            exp = self.explain[st.id]
            if res.ok is None:
                self.marks[st.id].set("info", t("Sin responder") if res.expected else t("Sin datos"))
                exp.setVisible(res.expected is None)
                exp.setText(t("Haz un escaneo (y mide el wifi / el DNS) para poder corregir esta pregunta."))
            elif res.ok:
                self.marks[st.id].set("ok", t("Bien"))
                exp.setVisible(False)
            else:
                self.marks[st.id].set("riesgo", t("Revisa"))
                exp.setVisible(True)
                exp.setText(f"{t('WifiQuién ha medido')}: <b>{res.expected}</b>")
        good, total = practice.score(self.results)
        self.score_lbl.setText(f"{t('Nota')}: {good} / {total}")

    def clear(self) -> None:
        for st in self.steps:
            self.inputs[st.id].clear()
            self.marks[st.id].set("info", t("Sin responder"))
            self.explain[st.id].hide()
        self.score_lbl.setText("")

    def save(self) -> None:
        self.grade()
        path, _ = QFileDialog.getSaveFileName(self, t("Guardar hoja"), f"{self.file_stem}.html", "HTML (*.html)")
        if not path:
            return
        net = str(self.main.local.network) if self.main.local else ""
        Path(path).write_text(practice.worksheet_html(self.results, self.student.text(), net), encoding="utf-8")
        QMessageBox.information(self, APP_NAME, t("Hoja guardada. Se abre en cualquier navegador."))


    def export_teacher(self) -> None:
        from wifiquien import teacher

        self.grade()
        if not self.student.text().strip():
            QMessageBox.information(self, APP_NAME, t("Escribe tu nombre arriba para que tu profesor/a sepa de quién es."))
            return
        name = "".join(c for c in self.student.text().strip() if c.isalnum() or c in " -_")[:40] or "alumno"
        path, _ = QFileDialog.getSaveFileName(self, t("Exportar práctica"), f"practica-{name}.json", "JSON (*.json)")
        if not path:
            return
        net = str(self.main.local.network) if self.main.local else ""
        teacher.save(teacher.export_results(self.results, self.student.text(), network=net), path)
        QMessageBox.information(self, APP_NAME, t("Práctica exportada. Entrégale el archivo a tu profesor/a."))


class _Glossary(QWidget):
    """Glosario básico + términos de nivel ASIR (marcados)."""

    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 10, 0, 0)
        self.search = QLineEdit()
        self.search.setPlaceholderText("🔎  " + t("Busca una palabra: DHCP, MAC, latencia…"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.refresh)
        lay.addWidget(self.search)
        self.view = QTextBrowser()
        lay.addWidget(self.view, 1)
        self.refresh()

    def refresh(self) -> None:
        from wifiquien.learn_asir import GLOSSARY_ASIR
        from wifiquien.learn_smr import GLOSSARY_SMR

        q = self.search.text().strip().lower()
        extra = [(k + f" · {lvl}", v) for lvl, terms in (("SMR", GLOSSARY_SMR), ("ASIR", GLOSSARY_ASIR))
                 for k, v in terms.items() if not q or q in k.lower() or q in v.lower()]
        items = sorted(learn.glossary_search(self.search.text()) + extra, key=lambda kv: kv[0].lower())
        if not items:
            self.view.setHtml(f"<p style='color:{theme.MUTED}'>{t('No hay ninguna palabra con eso.')}</p>")
            return
        rows = "".join(f"<p style='margin-bottom:10px'><b style='color:{theme.ACCENT}; font-size:11pt'>{k}</b><br>"
                       f"{v}</p>" for k, v in items)
        self.view.setHtml(rows)


class LearnPage(Page):
    def __init__(self, main: "MainWindow"):
        super().__init__("Aprender", "Redes explicadas con tu propia red como ejemplo. «Fichas» para empezar desde "
                         "cero; en «SMR · ASIR», el temario de los ciclos de grado medio y superior con ejercicios y "
                         "exámenes por tema; en «Modo laboratorio», un minijuego para practicar.", scroll=False)
        self.main = main
        self.tabs = QTabWidget()
        self.cards = _Cards(main)
        self.practice = _Practice(main)
        quiz_wrap = QWidget()
        ql = QVBoxLayout(quiz_wrap)
        ql.setContentsMargins(0, 14, 0, 0)
        quiz_card = Card(margins=22)
        self.quiz = QuizWidget()
        quiz_card.add(self.quiz, 1)
        ql.addWidget(quiz_card, 1)
        self.tabs.addTab(self.cards, "📘  " + t("Fichas"))
        self.tabs.addTab(self.practice, "🧪  " + t("Práctica guiada"))
        self.tabs.addTab(quiz_wrap, "✅  " + t("Test"))
        from wifiquien.ui.pages_asir import AsirTab

        self.asir = AsirTab(main)
        self.tabs.addTab(self.asir, "🎓  " + t("SMR · ASIR"))
        self.tabs.addTab(_Glossary(), "🔤  " + t("Glosario"))
        from wifiquien.ui.pages_extra import LabTab, PcapTab, TeacherTab

        self.lab = LabTab(main)
        self.pcap = PcapTab()
        self.teacher = TeacherTab(main)
        self.tabs.addTab(self.lab, "🧪  " + t("Modo laboratorio"))
        self.tabs.addTab(self.pcap, "📦  " + t("Analizar captura"))
        self.tabs.addTab(self.teacher, "🧑‍🏫  " + t("Modo profesor"))
        self.lay.addWidget(self.tabs, 1)

    def show_tab(self, name) -> None:
        widget = {"lab": self.lab, "pcap": self.pcap, "teacher": self.teacher, "practice": self.practice,
                  "asir": self.asir}.get(name)
        if widget is not None:
            self.tabs.setCurrentWidget(widget)
        elif isinstance(name, int):
            self.tabs.setCurrentIndex(name)

    def refresh(self) -> None:
        self.cards.refresh()
        self.asir.refresh()
        self.lab.refresh()
