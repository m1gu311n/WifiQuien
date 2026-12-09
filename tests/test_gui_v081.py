"""Integración de la 0.8.1 en la interfaz (sin pantalla): filtros SMR/ASIR del apartado de estudio y minijuego del
laboratorio. No toca la red real ni la base de datos del usuario."""

import ipaddress
import os
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtWidgets import QApplication
except ImportError:  # pragma: no cover
    QApplication = None


@unittest.skipIf(QApplication is None, "PySide6 no está instalado")
class TestGuiV081(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._old = os.environ.get("LOCALAPPDATA"), os.environ.get("XDG_DATA_HOME")
        cls.tmp = tempfile.mkdtemp()
        os.environ["LOCALAPPDATA"] = cls.tmp
        os.environ["XDG_DATA_HOME"] = cls.tmp
        cls.app = QApplication.instance() or QApplication([])
        import fake_secret
        cls._secret_patches = fake_secret.install()

    @classmethod
    def tearDownClass(cls):
        import fake_secret
        fake_secret.stop(cls._secret_patches)
        for key, val in zip(("LOCALAPPDATA", "XDG_DATA_HOME"), cls._old):
            if val is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = val

    def test_study_and_game(self):
        from wifiquien import net, study
        from wifiquien.db import Store
        from wifiquien.scanner import Device
        from wifiquien.ui.game_widget import RECORD_KEY
        from wifiquien.ui.window import MainWindow

        s = Store()
        s.set_setting("notice_shown", "1")
        s.close()
        win = MainWindow()
        win.traffic.timer.stop()
        win.traffic.start = lambda: None
        win.check_public_ip = lambda: None
        local = net.LocalNetwork(ip="192.168.1.130", network=ipaddress.ip_network("192.168.1.0/24"),
                                 mac="00:1A:2B:3C:4D:5E", interface="Wi-Fi", own_addresses=["192.168.1.130"])
        win.on_scanned((local, [Device("192.168.1.1", "10:00:00:00:00:01", is_gateway=True),
                                Device("192.168.1.130", "00:1A:2B:3C:4D:5E", "pc", is_self=True)], None), False)
        win.go("learn")
        page = win.pages["learn"]
        page.show_tab("asir")
        page.refresh()
        st = page.asir

        # temario: SMR, por módulo, con datos de la red
        st.syllabus.filter.set("SMR")
        self.assertTrue(st.syllabus.cards and all(c.module in ("RL", "SR", "SI") for c in st.syllabus.cards))
        self.assertEqual(st.syllabus.filter.module.count(), 4)                 # todos + 3 módulos
        st.syllabus.filter.set("SMR", "RL")
        idx = next(i for i, c in enumerate(st.syllabus.cards) if c.title.startswith("Binario"))
        st.syllabus.toc.setCurrentRow(idx)
        self.assertIn("11000000.10101000.00000001.10000010", st.syllabus.browser.toPlainText())
        st.syllabus.filter.set(None)
        self.assertEqual(len(st.syllabus.cards), len(study.cards(win.learn_context())))

        # ejercicios SMR por tema
        ex = st.exercises
        ex.set_level("SMR")
        names = [ex.kind.itemText(i) for i in range(ex.kind.count())]
        self.assertTrue(any("T568" in n for n in names))
        ex.kind.setCurrentIndex(next(i for i, n in enumerate(names) if "T568" in n))
        ex.count.setValue(5)
        ex.generate()
        self.assertTrue(all(e.kind in ("t568a", "t568b") for e in ex.exercises))
        for e in ex.exercises:
            ex.inputs[e.id].setText(e.expected)
        ex.grade()
        self.assertTrue(ex.score_lbl.text().startswith("Nota: 5 / 5"))
        ex.set_level("ASIR")
        self.assertTrue(all(e.kind in study.KINDS for e in ex.exercises))
        self.assertFalse(any(e.kind in ("t568a", "t568b") for e in ex.exercises))

        # prácticas: SMR y ASIR
        pr = st.practices
        self.assertIs(pr.stack.currentWidget(), pr.smr)
        pr.level.setCurrentIndex(1)
        self.assertIs(pr.stack.currentWidget(), pr.asir)

        # casos y test por nivel y módulo
        st.cases.filter.set("SMR", "SI")
        self.assertTrue(st.cases.shown and all(c.module == "SI" for c in st.cases.shown))
        first = st.cases.shown[0]
        self.assertTrue(st.cases.checkers[first.id](first.correct))
        self.assertIn("1 /", st.cases.score.text())
        st.quiz.filter.set("SMR", "RL")
        st.quiz.quiz.restart()
        self.assertTrue(all(q.module == "RL" for q in st.quiz.quiz.questions))

        # glosario con términos SMR
        glossary = page.tabs.widget(page.tabs.indexOf(page.asir) + 1)
        glossary.search.setText("RJ45")
        self.assertIn("SMR", glossary.view.toPlainText())

        # minijuego en el laboratorio
        page.show_tab("lab")
        lab = page.lab
        self.assertIs(lab.tabs.currentWidget(), lab.game)
        g = lab.game
        g.seed = 7
        g.new_game()
        self.assertEqual(len(g.route_buttons), len(g.game.routes))
        g.send("eth0")                                   # en pausa no hace nada
        self.assertEqual(g.game.lives, 3)
        g.toggle()
        self.assertTrue(g.running)
        dst = g.game.packets[0].dst
        right = g.game.correct_route(dst).iface
        g.send(right)
        self.assertIn("✅", g.feedback.text())
        self.assertGreater(g.game.score, 0)
        dst = g.game.packets[0].dst
        idx = [r.iface for r in g.game.routes].index(g.game.correct_route(dst).iface)
        g.keyPressEvent(QKeyEvent(QKeyEvent.KeyPress, Qt.Key_1 + idx, Qt.NoModifier))
        self.assertEqual(g.game.routed, 2)
        while not g.game.game_over:                       # dejar que se escapen todos
            g.game.tick(1.0)
            g._after_change()
        self.assertFalse(g.running)
        self.assertEqual(int(win.store.get_setting(RECORD_KEY)), g.game.score)
        g.lane.repaint()
        g.new_game()
        self.assertEqual(g.game.lives, 3)
        win._quitting = True
        win.close()


if __name__ == "__main__":
    unittest.main()
