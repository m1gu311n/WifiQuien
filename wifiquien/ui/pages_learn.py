"""Página «Aprender»: fichas, práctica guiada, test de repaso y glosario."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QDialog, QFileDialog, QHBoxLayout, QInputDialog, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
    QProgressBar, QSplitter, QTabWidget, QTextBrowser, QVBoxLayout, QWidget,
)

from wifiquien import APP_NAME, certificate, curriculum, learn, practice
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
        extra = [(k + f" · {lvl}", v) for lvl, terms in (("Básico", GLOSSARY_SMR), ("Avanzado", GLOSSARY_ASIR))
                 for k, v in terms.items() if not q or q in k.lower() or q in v.lower()]
        items = sorted(learn.glossary_search(self.search.text()) + extra, key=lambda kv: kv[0].lower())
        if not items:
            self.view.setHtml(f"<p style='color:{theme.MUTED}'>{t('No hay ninguna palabra con eso.')}</p>")
            return
        rows = "".join(f"<p style='margin-bottom:10px'><b style='color:{theme.ACCENT}; font-size:11pt'>{k}</b><br>"
                       f"{v}</p>" for k, v in items)
        self.view.setHtml(rows)


class _Path(QWidget):
    """Ruta de aprendizaje por temas, con progreso y certificado de WifiQuién."""

    def __init__(self, main: "MainWindow", open_lab):
        super().__init__()
        self.main = main
        self.open_lab = open_lab
        self.topics = curriculum.TOPICS
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 8, 0, 0)
        outer.setSpacing(10)

        head = Card(margins=14, spacing=8)
        row1 = QHBoxLayout()
        row1.setSpacing(12)
        row1.addWidget(label(t("Tu progreso"), "h3"))
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(10)
        row1.addWidget(self.bar, 1)
        self.progress_lbl = label("", "small")
        row1.addWidget(self.progress_lbl)
        head.add(row1)
        row2 = QHBoxLayout()
        row2.setSpacing(8)
        row2.addWidget(label(t("Práctica de laboratorio:"), "small"))
        self.lab_pill = Pill("info")
        row2.addWidget(self.lab_pill)
        self.b_lab = button(t("Ir al laboratorio"), None, self.open_lab)
        row2.addWidget(self.b_lab)
        row2.addStretch()
        row2.addWidget(button(t("Reiniciar progreso"), None, self.reset))
        self.b_cert = button("🎓  " + t("Descargar certificado"), "primary", self.download_certificate)
        row2.addWidget(self.b_cert)
        head.add(row2)
        outer.addWidget(head)

        split = QSplitter(Qt.Horizontal)
        self.list = QListWidget()
        self.list.setObjectName("plain")
        self.list.setMinimumWidth(270)
        self.list.setMaximumWidth(330)
        self.list.setStyleSheet("QListWidget::item{padding:10px 8px; font-size:11pt;}")
        for tp in self.topics:
            self.list.addItem(QListWidgetItem(f"{tp.icon}  {tp.name}"))
        self.list.currentRowChanged.connect(self.show_topic)
        split.addWidget(self.list)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(10)
        self.heading = label("", "h2")
        rl.addWidget(self.heading)
        self.state = Pill("info")
        srow = QHBoxLayout()
        srow.addWidget(self.state)
        srow.addStretch()
        rl.addLayout(srow)
        self.browser = QTextBrowser()
        rl.addWidget(self.browser, 1)
        self.lab_note = label("", "small", wrap=True)
        self.lab_note.setVisible(False)
        rl.addWidget(self.lab_note)
        frow = QHBoxLayout()
        frow.addStretch()
        self.b_test = button("✅  " + t("Hacer el test del tema"), "primary", self.take_test)
        frow.addWidget(self.b_test)
        rl.addLayout(frow)
        split.addWidget(right)
        split.setSizes([300, 760])
        outer.addWidget(split, 1)

        self.progress = curriculum.load_progress(main.store)
        self.list.setCurrentRow(0)

    # --------------------------------------------------------------- render
    def _current_topic(self):
        i = self.list.currentRow()
        return self.topics[i] if 0 <= i < len(self.topics) else None

    def show_topic(self, idx: int) -> None:
        if not (0 <= idx < len(self.topics)):
            return
        tp = self.topics[idx]
        done = self.progress.is_done(tp)
        self.heading.setText(f"{tp.icon}  {tp.name}")
        self.state.set("ok" if done else "info", "Completado" if done else "Pendiente")
        css = (f"<style>body{{font-size:12pt; line-height:1.55; color:{theme.TEXT};}} "
               f"h2{{color:{theme.ACCENT}; font-size:15pt; margin:18px 0 6px;}} "
               f"h2:first-child{{margin-top:2px;}} code{{background:{theme.CODE_BG}; padding:1px 4px; "
               f"font-family:Consolas;}} p,li{{line-height:1.55;}}</style>")
        intro = f"<p style='color:{theme.MUTED}; font-size:12.5pt'>{tp.summary}</p>"
        body = "".join(f"<h2>{c.title}</h2>{c.body}" for c in curriculum.lessons(tp, self.main.learn_context()))
        self.browser.setHtml(css + intro + body)
        self.browser.verticalScrollBar().setValue(0)
        if tp.needs_lab:
            ok = self.progress.lab_done
            self.lab_note.setText(("✅ " if ok else "⚠️ ") + t("Este tema también pide completar la práctica de "
                                  "laboratorio (red simulada).") + ("" if ok else " " + t("Aún está pendiente.")))
            self.lab_note.setVisible(True)
        else:
            self.lab_note.setVisible(False)
        self.b_test.setText(("🔁  " + t("Repetir el test del tema")) if done else ("✅  " + t("Hacer el test del tema")))

    def refresh(self) -> None:
        self.progress = curriculum.load_progress(self.main.store)
        self.bar.setValue(self.progress.percent)
        self.progress_lbl.setText(f"{self.progress.topics_done}/{self.progress.topics_total} "
                                  + t("temas completados") + f"  ·  {self.progress.percent}%")
        self.lab_pill.set("ok" if self.progress.lab_done else "ojo",
                          "Hecha" if self.progress.lab_done else "Pendiente")
        self.b_lab.setVisible(not self.progress.lab_done)
        self.b_cert.setEnabled(self.progress.complete)
        self.b_cert.setToolTip("" if self.progress.complete
                               else t("Completa todos los temas y la práctica de laboratorio para desbloquearlo."))
        for i, tp in enumerate(self.topics):
            mark = "✅" if self.progress.is_done(tp) else "⭕"
            self.list.item(i).setText(f"{tp.icon}  {tp.name}   {mark}")
        self.show_topic(self.list.currentRow())

    # --------------------------------------------------------------- acciones
    def take_test(self) -> None:
        tp = self._current_topic()
        if tp is None:
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(t("Test del tema") + f" · {tp.name}")
        dlg.setMinimumSize(640, 500)
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.addWidget(label(f"{tp.icon}  {tp.name}", "h3"))
        lay.addWidget(label(t("Acierta al menos el 80% para dar el tema por superado."), "muted", wrap=True))
        quiz = QuizWidget(source=lambda: curriculum.topic_quiz(tp), on_finish=lambda s, tot: self._test_done(tp, s, tot))
        card = Card(margins=18)
        card.add(quiz, 1)
        lay.addWidget(card, 1)
        lay.addWidget(button(t("Cerrar"), None, dlg.accept))
        dlg.exec()
        self.refresh()

    def _test_done(self, topic, score: int, total: int) -> None:
        if curriculum.passed(score, total):
            curriculum.mark_topic_done(self.main.store, topic.id)

    def reset(self) -> None:
        if QMessageBox.question(self, t("Reiniciar progreso"),
                                t("¿Seguro que quieres borrar tu progreso de la ruta de aprendizaje?")) \
                == QMessageBox.Yes:
            curriculum.reset_progress(self.main.store)
            self.refresh()

    def download_certificate(self) -> None:
        if not self.progress.complete:
            return
        name, ok = QInputDialog.getText(self, t("Certificado"), t("¿A nombre de quién lo emitimos?"),
                                        QLineEdit.Normal, curriculum.saved_name(self.main.store))
        if not ok or not name.strip():
            return
        curriculum.save_name(self.main.store, name)
        html_text = certificate.html_certificate(name)
        path, _f = QFileDialog.getSaveFileName(self, t("Guardar certificado"),
                                               "Certificado-WifiQuien.pdf",
                                               "PDF (*.pdf);;" + t("Página web") + " (*.html)")
        if not path:
            return
        try:
            if path.lower().endswith(".pdf") and certificate.save_pdf(path, html_text):
                saved = path
            else:
                if not path.lower().endswith((".html", ".htm", ".pdf")):
                    path += ".html"
                if path.lower().endswith(".pdf"):
                    path = path[:-4] + ".html"
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(html_text)
                saved = path
        except OSError as exc:
            QMessageBox.warning(self, t("Certificado"), t("No se pudo guardar:") + f"\n{exc}")
            return
        QMessageBox.information(self, t("Certificado"), t("Certificado guardado en:") + f"\n{saved}")


class LearnPage(Page):
    """Aprender, ordenado por propósito: ruta guiada → estudiar → ejercitarse → laboratorio → profesor."""

    def __init__(self, main: "MainWindow"):
        super().__init__("Aprender", "Aprende redes por temas con tu propia red como ejemplo. Sigue la ruta, apóyate "
                         "en el material y los ejercicios, practica en el laboratorio y consigue tu certificado.",
                         scroll=False)
        self.main = main
        self.tabs = QTabWidget()
        from wifiquien.ui.pages_asir import AsirTab
        from wifiquien.ui.pages_extra import LabTab, PcapTab, TeacherTab

        # 1. Ruta guiada (lo principal)
        self.path = _Path(main, open_lab=lambda: self.show_tab("lab"))
        # 2. Estudiar: temario, glosario y comandos
        self.asir = AsirTab(main)
        self.study = self.asir
        self.glossary = _Glossary()
        self.asir.tabs.insertTab(1, self.glossary, "🔤  " + t("Glosario"))
        self.practice = self.asir.practices.asir          # compatibilidad con enlaces internos
        # 3. Ejercitarse: ejercicios, tests, casos y calculadoras
        self.exercise = QTabWidget()
        self.exercise.addTab(self.asir.exercises, "📝  " + t("Ejercicios"))
        self.exercise.addTab(self.asir.quiz, "✅  " + t("Tests"))
        self.exercise.addTab(self.asir.cases, "🔍  " + t("Casos prácticos"))
        self.exercise.addTab(self.asir.tools, "🧮  " + t("Calculadoras"))
        ex_wrap = QWidget()
        exl = QVBoxLayout(ex_wrap)
        exl.setContentsMargins(0, 10, 0, 0)
        exl.addWidget(self.exercise, 1)
        # 4. Laboratorio: red simulada, minijuego, prácticas guiadas y capturas
        self.lab = LabTab(main)
        self.pcap = PcapTab()
        self.lab.tabs.addTab(self.asir.practices, "📋  " + t("Prácticas guiadas"))
        self.lab.tabs.addTab(self.pcap, "📦  " + t("Analizar captura"))
        # 5. Profesor
        self.teacher = TeacherTab(main)

        self.tabs.addTab(self.path, "🎓  " + t("Ruta de aprendizaje"))
        self.tabs.addTab(self.asir, "📚  " + t("Estudiar"))
        self.tabs.addTab(ex_wrap, "📝  " + t("Ejercitarse"))
        self.tabs.addTab(self.lab, "🧪  " + t("Laboratorio"))
        self.tabs.addTab(self.teacher, "🧑‍🏫  " + t("Modo profesor"))
        for i, tip in enumerate((
                "Temas con lecciones y test. Al completarlos y la práctica de laboratorio, consigues el certificado.",
                "El temario completo, el glosario y la chuleta de comandos.",
                "Ejercicios que se corrigen solos, tests, casos de averías y calculadoras de redes.",
                "Red simulada para practicar sin tocar la real, minijuego, prácticas guiadas y análisis de capturas.",
                "Corrige los ejercicios exportados por tus alumnos.")):
            self.tabs.setTabToolTip(i, t(tip))
        self.ex_wrap = ex_wrap
        self.lay.addWidget(self.tabs, 1)

    def show_tab(self, name) -> None:
        if name in ("lab", "pcap", "practice"):
            self.tabs.setCurrentWidget(self.lab)
            inner = {"pcap": self.pcap, "practice": self.asir.practices}.get(name)
            if inner is not None:
                self.lab.tabs.setCurrentWidget(inner)
            return
        widget = {"path": self.path, "teacher": self.teacher, "asir": self.asir, "study": self.asir,
                  "exercise": self.ex_wrap}.get(name)
        if widget is not None:
            self.tabs.setCurrentWidget(widget)
        elif isinstance(name, int):
            self.tabs.setCurrentIndex(name)

    def refresh(self) -> None:
        self.path.refresh()
        self.asir.refresh()
        self.lab.refresh()
