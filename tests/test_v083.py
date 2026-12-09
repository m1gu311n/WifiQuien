"""0.8.3: correcciones de la auditoría. Cada prueba reproduce un fallo encontrado y comprueba que ya no ocurre."""

import ast
import glob
import ipaddress
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
except ImportError:  # pragma: no cover
    QApplication = None

ROOT = Path(__file__).resolve().parent.parent


class TestEnglishCatalogComplete(unittest.TestCase):
    """El inglés se anuncia como traducción completa: todo texto que pasa por t() tiene que estar."""

    def test_every_literal_t_call_is_translated(self):
        from wifiquien.i18n import CATALOGS
        en = CATALOGS["en"]
        missing = []
        for f in glob.glob(str(ROOT / "wifiquien" / "**" / "*.py"), recursive=True):
            tree = ast.parse(Path(f).read_text(encoding="utf-8"))
            for n in ast.walk(tree):
                if not isinstance(n, ast.Call):
                    continue
                args = []
                if getattr(n.func, "id", "") == "t" and n.args:
                    args = n.args[:1]
                elif (isinstance(n.func, ast.Attribute) and n.func.attr == "__init__"
                      and isinstance(n.func.value, ast.Call) and getattr(n.func.value.func, "id", "") == "super"):
                    args = n.args[:2]                       # títulos y subtítulos de Page / Card
                for a in args:
                    if isinstance(a, ast.Constant) and isinstance(a.value, str) and a.value.strip() \
                            and a.value not in en:
                        missing.append(f"{Path(f).name}:{n.lineno} {a.value[:60]!r}")
        self.assertEqual(missing, [])

    def test_module_messages_shown_through_t(self):
        from wifiquien import routers
        from wifiquien.i18n import CATALOGS
        en = CATALOGS["en"]
        for text in routers.CAPABILITY_LABEL.values():
            self.assertIn(text, en)
        for text in ("Aún no hay medidas: activa la vigilancia de la conexión.", "Sin incidencias destacadas.",
                     "Tu router no se puede controlar desde aquí: WifiQuién te avisará para que lo hagas en su panel.",
                     "Pérdida"):
            self.assertIn(text, en)

    def test_no_duplicate_keys_in_catalogs(self):
        for f in glob.glob(str(ROOT / "wifiquien" / "i18n*.py")):
            tree = ast.parse(Path(f).read_text(encoding="utf-8"))
            for n in ast.walk(tree):
                if isinstance(n, ast.Dict):
                    keys = [k.value for k in n.keys if isinstance(k, ast.Constant)]
                    self.assertEqual(len(keys), len(set(keys)), Path(f).name)


class TestPrivacyNoticeAccurate(unittest.TestCase):
    def test_settings_notice_lists_every_external_contact(self):
        src = (ROOT / "wifiquien" / "ui" / "pages_settings.py").read_text(encoding="utf-8")
        for host in ("speed.cloudflare.com", "1.1.1.1", "api.github.com", "api.anthropic.com"):
            self.assertIn(host, src)
        self.assertNotIn("no guarda contraseñas del router", src)


class TestGatewayValidators(unittest.TestCase):
    def test_injection_attempts_rejected(self):
        from wifiquien_gateway.state import norm_domain, norm_mac
        for bad in ("aa:bb:cc:dd:ee:ff\ndrop", "aa:bb:cc:dd:ee:ff; flush ruleset", "aa:bb:cc:dd:ee"):
            with self.assertRaises(ValueError):
                norm_mac(bad)
        for bad in ("ejemplo.com\nserver=1.2.3.4", "ejemplo.com/0.0.0.0", "-malo.com"):
            with self.assertRaises(ValueError):
                norm_domain(bad)
        self.assertEqual(norm_mac(" aa-bb-cc-dd-ee-ff\n"), "AA:BB:CC:DD:EE:FF")


@unittest.skipIf(QApplication is None, "PySide6 no está instalado")
class TestGameWidgetFixes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def make(self):
        from wifiquien.ui.game_widget import PacketGame

        class Store:
            reads = 0
            data = {}

            def get_setting(self, k, d=None):
                Store.reads += 1
                return self.data.get(k, d)

            def set_setting(self, k, v):
                self.data[k] = v

        class Main:
            store = Store()

        g = PacketGame(Main(), seed=2)
        g.show()
        return g, Main.store

    def test_space_pauses_after_clicking_a_route(self):
        g, _ = self.make()
        g.toggle()
        QTest.mouseClick(g.route_buttons[0], Qt.LeftButton)
        self.assertIsNot(QApplication.focusWidget(), g.route_buttons[0])
        sent = len(g.game.history)
        QTest.keyClick(QApplication.focusWidget() or g, Qt.Key_Space)
        self.assertFalse(g.running)                       # el espacio pausa…
        self.assertEqual(len(g.game.history), sent)      # …y no envía otro paquete

    def test_record_not_read_every_frame(self):
        g, store = self.make()
        g.toggle()
        store.reads = 0
        for _ in range(60):
            g._tick()
        self.assertLessEqual(store.reads, 1)

    def test_record_saved_once_beaten(self):
        g, store = self.make()
        g.toggle()
        g.send(g.game.correct_route(g.game.packets[0].dst).iface)
        while not g.game.game_over:
            g.game.tick(1.0)
            g._after_change()
        self.assertEqual(int(store.data["minijuego_record"]), g.game.score)
        self.assertEqual(g.record(), g.game.score)


@unittest.skipIf(QApplication is None, "PySide6 no está instalado")
class TestWindowFixes(unittest.TestCase):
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

    def setUp(self):
        from wifiquien import net
        from wifiquien.db import Store
        from wifiquien.scanner import Device
        from wifiquien.ui.window import MainWindow

        s = Store()
        s.set_setting("notice_shown", "1")
        s.close()
        self.win = MainWindow()
        self.win.traffic.timer.stop()
        self.win.traffic.start = lambda: None
        self.win.check_public_ip = lambda: None
        local = net.LocalNetwork(ip="192.168.1.130", network=ipaddress.ip_network("192.168.1.0/24"),
                                 mac="00:1A:2B:3C:4D:5E", interface="Wi-Fi", own_addresses=["192.168.1.130"])
        self.win.on_scanned((local, [Device("192.168.1.1", "10:00:00:00:00:01", is_gateway=True)], None), False)
        self.net = str(local.network)

    def tearDown(self):
        self.win._quitting = True
        self.win.close()

    def test_secret_save_fails_cleanly_without_dpapi(self):
        """En Linux/macOS no se puede cifrar: antes saltaba una excepción y el perfil quedaba cambiado a medias."""
        page = self.win.pages["gateway"]
        before = self.win.store.network_profile(self.net)
        page.gw_url.setText("http://192.168.1.2:8790")
        page.gw_token.setText("token-de-prueba")
        with mock.patch("wifiquien.secret.protect", side_effect=OSError("sin DPAPI")), \
                mock.patch("wifiquien.ui.pages_pro.QMessageBox.warning") as warn:
            page.save_gateway()
        warn.assert_called_once()
        self.assertIsNone(self.win.store.get_setting(f"gateway_token:{self.net}"))
        after = self.win.store.network_profile(self.net)
        self.assertEqual(before["control_backend"] if before else None,
                         after["control_backend"] if after else None)

        idx = page.backend.findData("openwrt")
        page.backend.setCurrentIndex(idx)
        page.ow_user.setText("root")
        page.ow_pass.setText("clave")
        with mock.patch("wifiquien.secret.protect", side_effect=OSError("sin DPAPI")), \
                mock.patch("wifiquien.ui.pages_pro.QMessageBox.warning") as warn:
            page.save_openwrt()
        warn.assert_called_once()
        self.assertIsNone(self.win.store.get_setting(f"openwrt_pass:{self.net}"))
        self.assertIsNone(self.win.store.get_setting(f"openwrt_user:{self.net}"))

    def test_lab_refresh_does_not_steal_the_game_tab(self):
        page = self.win.pages["learn"]
        lab = page.lab
        self.win.lab_mode = True
        lab.refresh()
        self.assertEqual(lab.tabs.currentIndex(), 1)       # al entrar se ve el guion del laboratorio
        lab.tabs.setCurrentIndex(0)                        # el usuario vuelve al minijuego
        lab.refresh()                                      # un escaneo más del laboratorio
        self.assertEqual(lab.tabs.currentIndex(), 0)
        self.win.lab_mode = False
        lab.refresh()


if __name__ == "__main__":
    unittest.main()
