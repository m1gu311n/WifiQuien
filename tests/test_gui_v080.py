"""Integración de la 0.8.0 en la interfaz (sin pantalla): pestaña ASIR de Aprender con datos de una red simulada.
No toca la red real ni la base de datos del usuario."""

import ipaddress
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QTableWidgetItem
except ImportError:  # pragma: no cover
    QApplication = None


@unittest.skipIf(QApplication is None, "PySide6 no está instalado")
class TestGuiV080(unittest.TestCase):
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

    def test_asir_tab(self):
        from wifiquien import net, teacher
        from wifiquien.db import Store
        from wifiquien.scanner import Device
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
        gw = Device("192.168.1.1", "10:00:00:00:00:01", is_gateway=True)
        me = Device("192.168.1.130", "00:1A:2B:3C:4D:5E", "pc", is_self=True)
        win.on_scanned((local, [gw, me], None), False)
        win.go("learn")
        page = win.pages["learn"]
        page.show_tab("asir")
        asir = page.asir
        self.assertIs(page.tabs.currentWidget(), asir)
        page.refresh()

        # temario: todas las fichas y filtro por módulo, con datos de la red
        syl = asir.syllabus
        self.assertGreaterEqual(syl.toc.count(), 20)
        syl.module.setCurrentIndex(3)                       # SAD
        self.assertTrue(all(c.module == "SAD" for c in syl.cards))
        syl.module.setCurrentIndex(1)                       # PAR
        idx = next(i for i, c in enumerate(syl.cards) if c.title.startswith("Subnetting"))
        syl.toc.setCurrentRow(idx)
        self.assertIn("192.168.1.130", syl.browser.toPlainText())
        self.assertIn("192.168.1.64", syl.browser.toPlainText())    # subred /26 real
        idx = next(i for i, c in enumerate(syl.cards) if c.title.startswith("IPv6"))
        syl.toc.setCurrentRow(idx)
        self.assertIn("fe80::21a:2bff:fe3c:4d5e", syl.browser.toPlainText())

        # herramientas
        tools = asir.tools
        tools.use_mine()
        self.assertIn("192.168.1.0", tools.calc_out.toPlainText())
        self.assertIn("254", tools.calc_out.toPlainText())
        tools.split_prefix.setValue(26)
        tools.split()
        self.assertIn("192.168.1.192/26", tools.calc_out.toPlainText())
        tools.calc_in.setText("no es una ip")
        tools.calc()
        self.assertTrue(tools.calc_out.toPlainText())                # error visible, no excepción
        tools.run_vlsm()
        self.assertIn("192.168.10.112/30", tools.vl_out.toPlainText())
        tools.vl_table.setItem(0, 1, QTableWidgetItem("muchos"))
        tools.run_vlsm()
        self.assertIn("Fila 1", tools.vl_out.toPlainText())
        tools.use_my_mac()
        self.assertIn("fe80::21a:2bff:fe3c:4d5e", tools.v6_out.toPlainText())
        tools.v6_in.setText("2001:0db8:0000:0000:0000:0000:0000:0001/64")
        tools.run_v6()
        self.assertIn("2001:db8::1", tools.v6_out.toPlainText())

        # ejercicios: corregir, puntuar y exportar para el profesor
        ex = asir.exercises
        ex.seed.setValue(4242)
        ex.count.setValue(6)
        ex.generate()
        self.assertEqual(len(ex.exercises), 6)
        for i, e in enumerate(ex.exercises):
            ex.inputs[e.id].setText(e.expected if i < 4 else "0.0.0.0.0")
        ex.grade()
        self.assertTrue(ex.score_lbl.text().startswith("Nota: 4 / 6"))
        bad = ex.exercises[5].id
        self.assertFalse(ex.notes[bad].isHidden())
        ex.student.setText("Lucía")
        out = Path(self.tmp) / "ex.json"
        with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(out), "")), \
                mock.patch.object(QMessageBox, "information"):
            ex.export_teacher()
        sub = teacher.load(out)
        self.assertEqual((sub.student, sub.ok, sub.total, sub.intact), ("Lucía", 4, 6, True))
        html_out = Path(self.tmp) / "ex.html"
        with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(str(html_out), "")), \
                mock.patch.object(QMessageBox, "information"):
            ex.save()
        self.assertIn("4 de 6", html_out.read_text(encoding="utf-8"))
        same = [e.question for e in ex.exercises]
        ex.generate()
        self.assertEqual(same, [e.question for e in ex.exercises])   # mismo número → mismo examen

        # práctica ASIR con los datos de la red
        pr = asir.practice
        pr.inputs["a_red"].setText("192.168.1.0")
        pr.inputs["a_eui64"].setText("fe80::21a:2bff:fe3c:4d5e")
        pr.inputs["a_subhosts"].setText("10")
        pr.grade()
        self.assertEqual(pr.marks["a_red"].text(), "Bien")
        self.assertEqual(pr.marks["a_eui64"].text(), "Bien")
        self.assertEqual(pr.marks["a_subhosts"].text(), "Revisa")

        # test con filtro por módulo y comandos
        asir.quiz.module.setCurrentIndex(2)                 # SRI
        asir.quiz.quiz.restart()
        self.assertTrue(all(q.module == "SRI" for q in asir.quiz.quiz.questions))
        asir.commands.search.setText("vlan")
        self.assertGreater(asir.commands.table.rowCount(), 0)
        self.assertLess(asir.commands.table.rowCount(), 20)

        # glosario: incluye los términos ASIR
        glossary = page.tabs.widget(page.tabs.count() - 4)
        if hasattr(glossary, "search"):
            glossary.search.setText("VLSM")
            self.assertIn("ASIR", glossary.view.toPlainText())
        time.sleep(0)
        win._quitting = True
        win.close()


if __name__ == "__main__":
    unittest.main()
