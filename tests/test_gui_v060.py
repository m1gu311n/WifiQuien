"""Integración de la 0.6.0 en la interfaz (sin pantalla) con datos SIMULADOS y un gateway de simulación en
127.0.0.1. No toca la red real ni la base de datos del usuario."""

import ipaddress
import os
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtWidgets import QApplication
except ImportError:  # pragma: no cover
    QApplication = None


@unittest.skipIf(QApplication is None, "PySide6 no está instalado")
class TestGuiV060(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._old = os.environ.get("LOCALAPPDATA"), os.environ.get("XDG_DATA_HOME")
        cls.tmp = tempfile.mkdtemp()
        os.environ["LOCALAPPDATA"] = cls.tmp
        os.environ["XDG_DATA_HOME"] = cls.tmp
        cls.app = QApplication.instance() or QApplication([])
        import fake_secret
        cls._secret_patches = fake_secret.install()     # DPAPI solo existe en Windows

    @classmethod
    def tearDownClass(cls):
        import fake_secret
        fake_secret.stop(cls._secret_patches)
        for key, val in zip(("LOCALAPPDATA", "XDG_DATA_HOME"), cls._old):
            if val is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = val

    def wait(self, cond, secs=5.0):
        end = time.time() + secs
        while time.time() < end:
            self.app.processEvents()
            if cond():
                return True
            time.sleep(0.02)
        return False

    def test_new_pages_with_data_and_gateway(self):
        from wifiquien import access, net, routers, secret
        from wifiquien.db import Store
        from wifiquien.scanner import Device
        from wifiquien.ui.window import MainWindow
        from wifiquien_gateway import backends
        from wifiquien_gateway.server import Gateway, serve
        from wifiquien_gateway.state import State

        s = Store()
        s.set_setting("notice_shown", "1")
        s.close()
        win = MainWindow()
        win.traffic.timer.stop()
        win.traffic.start = lambda: None
        win.check_public_ip = lambda: None
        local = net.LocalNetwork(ip="192.168.1.130", network=ipaddress.ip_network("192.168.1.0/24"),
                                 mac="10:00:00:00:01:30", interface="Wi-Fi", own_addresses=["192.168.1.130"])
        gw = Device("192.168.1.1", "10:00:00:00:00:01", is_gateway=True)
        me = Device("192.168.1.130", "10:00:00:00:01:30", "pc", is_self=True)
        phone = Device("192.168.1.20", "AA:00:00:00:00:20", "android-1234abcd")
        win.on_scanned((local, [gw, me], None), False)
        win.on_scanned((local, [gw, me, phone], None), False)
        netw = str(local.network)
        self.assertIsNotNone(win.store.network_profile(netw))              # red registrada (multi-red)
        self.assertEqual(win.store.metric_rows(netw, "aparatos", "2000")[-1]["value"], 3)

        # medidas de conexión simuladas -> métricas + página de rendimiento + diagnóstico
        from wifiquien.monitor import ConnState
        for i in range(35):
            win.on_conn_state(ConnState(True, True, 2.0, 20.0 + i % 3, 0.0, 1.0))
        for _ in range(3):
            win.on_conn_state(ConnState(True, True, 2.0, 250.0, 0.0, 1.0))
        self.assertTrue(win.store.anomalies(netw))                         # pico de latencia detectado
        for key in ("overview", "performance", "device_intel", "anomalies", "reports", "gateway", "rules",
                    "schedules", "networks", "privacy", "preferences", "diagnostics"):
            win.go(key)
            win.pages[key].refresh()
            self.app.processEvents()
        perf = win.pages["performance"]
        self.assertEqual(perf.events.columnCount(), 5)
        self.assertIn("Hechos", perf.diag_text.toPlainText())
        di = win.pages["device_intel"]
        self.assertGreaterEqual(di.table.rowCount(), 3)
        row = next(r for r in range(di.table.rowCount()) if "android" in di.table.item(r, 0).text())
        self.assertIn("Android", di.table.item(row, 1).text())
        di._show(row, 0)
        self.assertIn("formato por defecto de Android", di.detail.toPlainText())
        an = win.pages["anomalies"]
        an._show(0, 0)
        self.assertIn("Posibles explicaciones", an.detail.toPlainText())
        an.table.setCurrentCell(0, 0)
        an.review()
        self.assertEqual(win.store.anomalies(netw, only_open=True), [])
        self.assertGreaterEqual(win.pages["networks"].table.rowCount(), 1)
        self.assertEqual(win.pages["diagnostics"].text.toPlainText().count("ok"), 1)

        # informe programado
        win.store.set_setting("auto_reports", "diario")
        win.run_admin_tick()
        self.assertIsNotNone(win.store.last_report(netw, "diario"))
        self.assertTrue(Path(win.store.last_report(netw, "diario")["path"]).exists())

        # gateway de simulación en localhost
        st = State(Path(tempfile.mkdtemp()) / "estado.json")
        g = Gateway(st, backends.DryRunBackend())
        httpd = serve(g, "tok-prueba", "127.0.0.1", 0)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            url = f"http://127.0.0.1:{httpd.server_address[1]}"
            win.store.set_network_profile(netw, control_backend="gateway", gateway_url=url)
            win.store.set_setting(f"gateway_token:{netw}", secret.protect("tok-prueba"))
            done = []
            win.refresh_gateway_status(lambda: done.append(1))
            self.assertTrue(self.wait(lambda: done))
            self.assertEqual(win.gateway_status["backend"], "simulacion")
            adapter = win.router_adapter()
            self.assertIsInstance(adapter, routers.GatewayAdapter)
            pc = access.precheck(win.store, netw, phone.mac, adapter, win.own_macs())
            status = access.request_block(win.store, netw, pc, adapter, "", scope=routers.SCOPE_PAUSE, minutes=10)
            self.assertEqual(status, access.APPLIED)
            win.pages["rules"].check()
            self.assertEqual(win.store.access_rule(netw, phone.mac)["status"], access.VERIFIED)
            self.assertIn("Verificado", win.pages["rules"].table.item(0, 4).text())
            win.pages["gateway"].refresh()
            self.assertIn("Conectado", win.pages["gateway"].gw_status.text())
            self.assertIn("✓", win.pages["gateway"].caps.text())
            # el bloqueo temporal caduca y se retira solo
            from wifiquien import schedules
            notes = schedules.tick(win.store, netw, adapter, datetime.now() + timedelta(minutes=11))
            self.assertTrue(notes)
            self.assertIsNone(win.store.access_rule(netw, phone.mac))
        finally:
            httpd.shutdown()
            httpd.server_close()
        win._quitting = True
        win.close()


if __name__ == "__main__":
    unittest.main()
