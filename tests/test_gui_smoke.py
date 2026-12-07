"""Prueba de humo de la interfaz (sin pantalla): todas las páginas, cambio de tema e idioma, y reinicio.

Usa datos simulados en una carpeta temporal: no toca la red real ni la base de datos del usuario.
"""

import ipaddress
import os
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtWidgets import QApplication
except ImportError:  # pragma: no cover
    QApplication = None


@unittest.skipIf(QApplication is None, "PySide6 no está instalado")
class TestGuiSmoke(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._old = os.environ.get("LOCALAPPDATA"), os.environ.get("XDG_DATA_HOME")
        cls.tmp = tempfile.mkdtemp()
        os.environ["LOCALAPPDATA"] = cls.tmp
        os.environ["XDG_DATA_HOME"] = cls.tmp
        cls.app = QApplication.instance() or QApplication([])

    @classmethod
    def tearDownClass(cls):
        for key, val in zip(("LOCALAPPDATA", "XDG_DATA_HOME"), cls._old):
            if val is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = val

    def _window(self):
        from wifiquien.db import Store
        from wifiquien.ui.window import MainWindow

        s = Store()
        s.set_setting("notice_shown", "1")
        s.close()
        win = MainWindow()
        win.traffic.timer.stop()          # sin lecturas reales del router en las pruebas
        win.traffic.start = lambda: None
        return win

    def _close(self, win):
        win._quitting = True
        win.close()

    def test_pages_theme_language_and_restart(self):
        from wifiquien import i18n, net
        from wifiquien.scanner import Device
        from wifiquien.ui import theme

        local = net.LocalNetwork(ip="192.168.1.130", network=ipaddress.ip_network("192.168.1.0/24"),
                                 mac="10:00:00:00:01:30", interface="Wi-Fi", own_addresses=["192.168.1.130"])
        gw = Device("192.168.1.1", "10:00:00:00:00:01", is_gateway=True)
        me = Device("192.168.1.130", "10:00:00:00:01:30", "pc", is_self=True)
        stranger = Device("192.168.1.77", "00:0C:29:AA:BB:CC")

        win = self._window()
        win.on_scanned((local, [gw, me], None), False)
        win.on_scanned((local, [gw, me, stranger], None), False)
        self.assertEqual(win.alerts.open_count(str(local.network)), 1)       # nuevo aparato
        for key in list(win.pages):
            win.go(key)
            self.app.processEvents()
        win.pages["access"].refresh()
        win.run_audit(save=True)
        win.toggle_theme()
        self.assertTrue(theme.is_dark())
        for key in ("home", "traffic", "audit", "alerts", "access", "intrusion", "map"):
            win.go(key)
            self.app.processEvents()
        i18n.set_language("en")
        win.retranslate()
        self.assertEqual(win._nav_items["home"].text().strip(), "Dashboard")
        i18n.set_language("es")
        self._close(win)

        # «reinicio»: una ventana nueva lee lo guardado
        win2 = self._window()
        self.assertTrue(theme.is_dark())                       # el tema se recuerda
        net_s = str(local.network)
        self.assertEqual(win2.alerts.open_count(net_s), 1)     # las alertas siguen ahí
        self.assertEqual(len(win2.store.audits(net_s)), 1)     # y la auditoría
        win2.rebuild_ui("claro")
        self._close(win2)


if __name__ == "__main__":
    unittest.main()
