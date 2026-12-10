"""Integración de la 0.9.0 en la interfaz (sin pantalla): ficha con Diagnóstico/Mensajes/Control, panel lateral,
PIN de administración, agente receptor, botón de actualizar y número de serie del router. No toca la red real salvo
127.0.0.1 ni la base de datos del usuario."""

import ipaddress
import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtWidgets import QApplication, QMessageBox
except ImportError:  # pragma: no cover
    QApplication = None


@unittest.skipIf(QApplication is None, "PySide6 no está instalado")
class TestGuiV090(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._old = os.environ.get("LOCALAPPDATA"), os.environ.get("XDG_DATA_HOME")
        cls.tmp = tempfile.mkdtemp()
        os.environ["LOCALAPPDATA"] = cls.tmp
        os.environ["XDG_DATA_HOME"] = cls.tmp
        cls.app = QApplication.instance() or QApplication([])
        import fake_secret
        cls._secret_patches = fake_secret.install()
        cls.win = None

    @classmethod
    def tearDownClass(cls):
        import fake_secret
        if cls.win is not None:                 # una sola ventana: el estilo de Qt se recalcula en todas las vivas
            cls.win.stop_agent()
            cls.win._quitting = True
            cls.win.close()
            cls.win.deleteLater()
            cls.app.processEvents()
        fake_secret.stop(cls._secret_patches)
        for key, val in zip(("LOCALAPPDATA", "XDG_DATA_HOME"), cls._old):
            if val is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = val

    def _window(self):
        if type(self).win is None:
            type(self).win = self._make_window()
        return type(self).win

    def _make_window(self):
        from wifiquien import net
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
        win.on_scanned((local, [Device("192.168.1.1", "10:00:00:00:00:01", is_gateway=True),
                                Device("192.168.1.130", "00:1A:2B:3C:4D:5E", "pc", is_self=True),
                                Device("192.168.1.40", "AA:00:00:00:00:40", "tele")], None), False)
        return win

    def test_device_card_tabs_and_side_panel(self):
        from wifiquien import routers
        from wifiquien.ui.dialogs import DeviceDialog

        win = self._window()
        tv = next(d for d in win.devices if d.mac == "AA:00:00:00:00:40")
        dlg = DeviceDialog(win, tv, "diag")
        self.assertIs(dlg.tabs.currentWidget(), dlg.diag)
        # el diagnóstico rechaza TCP fuera de la red local sin lanzar nada
        dlg.diag.target.setText("8.8.8.8")
        dlg.diag.tcp()
        self.assertIn("red local", dlg.diag.out.toPlainText())
        # control: router genérico -> desconexión no disponible y botón desactivado
        self.assertFalse(dlg.control.buttons[routers.OP_DISCONNECT].isEnabled())
        # mensajes: sin emparejar no envía
        with mock.patch.object(QMessageBox, "information") as info:
            dlg.msgs.text.setPlainText("hola")
            dlg.msgs.send()
            info.assert_called_once()
        dlg.close()
        # el router y este equipo están protegidos
        gw = next(d for d in win.devices if d.is_gateway)
        dlg = DeviceDialog(win, gw, "control")
        self.assertIs(dlg.tabs.currentWidget(), dlg.control)
        self.assertTrue(all(not b.isEnabled() for b in dlg.control.buttons.values()))
        dlg.close()
        # panel lateral
        page = win.pages["devices"]
        page.side.show_device(tv)
        self.assertTrue(page.side.findChildren(type(page.side.latency)))

    def test_admin_pin_gates_actions(self):
        win = self._window()
        win.admin.lock()
        if win.admin.has_pin:
            win.admin.remove_pin("2468")
        self.assertTrue(win.admin.unlocked)
        win.admin.set_pin("2468")
        self.assertNotIn("2468", win.store.get_setting("admin_pin_hash"))
        with mock.patch("wifiquien.ui.window.QInputDialog.getText", return_value=("0000", True)), \
                mock.patch.object(QMessageBox, "warning"):
            self.assertFalse(win.authorize_admin(win, "x"))
        with mock.patch("wifiquien.ui.window.QInputDialog.getText", return_value=("2468", True)):
            self.assertTrue(win.authorize_admin(win, "x"))
        with mock.patch.object(QMessageBox, "question", return_value=QMessageBox.No):
            self.assertFalse(win.confirm_admin(win, "t", "x"))
        win.admin.remove_pin("2468")

    def test_agent_in_app_and_settings(self):
        from wifiquien import messenger

        win = self._window()
        page = win.pages["settings"]
        with mock.patch.object(messenger, "PORT", 0):
            page.agent_on.setChecked(True)
        try:
            self.assertIsNotNone(win.agent)
            page.show_pair_code()
            self.assertIn(win.agent._pair_code[:3], page.agent_code.text())
            page.agent_mute.setChecked(True)
            self.assertTrue(win.agent.state.muted)
        finally:
            page.agent_on.setChecked(False)
        self.assertIsNone(win.agent)

    def test_update_button_from_source_shows_steps(self):
        win = self._window()
        prefs = next(p for p in win.pages.values() if hasattr(p, "update_now"))
        with mock.patch.object(QMessageBox, "information") as info:
            prefs.update_now()
            self.assertIn("git pull", info.call_args[0][2])

    def test_router_serial_shown_and_manual(self):
        from wifiquien.router_info import RouterInfo

        win = self._window()
        page = win.pages["router"]
        win.router_info = RouterInfo(manufacturer="Ejemplo", serial_number="SN-EJEMPLO-01")
        page.refresh()
        self.assertIn("SN-EJEMPLO-01", page.serial.text())
        win.router_info = RouterInfo(manufacturer="Ejemplo")
        page.refresh()
        self.assertIn("pegatina", page.serial.text())
        with mock.patch("wifiquien.ui.pages_sec.QInputDialog.getText", return_value=("ABC<script>123", True)):
            page.edit_serial()
        self.assertIn("ABCscript123", page.serial.text())
        self.assertNotIn("<script>", page.serial.text())


if __name__ == "__main__":
    unittest.main()
