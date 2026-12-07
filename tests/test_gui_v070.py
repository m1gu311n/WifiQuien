"""Integración de la 0.7.0 en la interfaz (sin pantalla): optimizador y cobertura, asistente (sin enviar nada),
consumo por aparato con un gateway de SIMULACIÓN en 127.0.0.1 y routers con API (sin contactar con ninguno).
No toca la red real ni la base de datos del usuario."""

import ipaddress
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtWidgets import QApplication, QMessageBox
except ImportError:  # pragma: no cover
    QApplication = None


@unittest.skipIf(QApplication is None, "PySide6 no está instalado")
class TestGuiV070(unittest.TestCase):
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

    def test_v070_pages(self):
        from wifiquien import net, router_apis, routers, secret
        from wifiquien.db import Store
        from wifiquien.monitor import ConnState
        from wifiquien.scanner import Device
        from wifiquien.ui.window import MainWindow
        from wifiquien.wifi_quality import Neighbor, WifiStatus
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
        win.on_scanned((local, [gw, me, phone], None), False)
        netw = str(local.network)
        win.on_conn_state(ConnState(True, True, 3.0, 20.0, 0.0, 1.0))

        # ---- optimizador y cobertura, con lecturas de wifi simuladas
        wifi = WifiStatus(True, "RedDePrueba", "00:11:22:33:44:55", "2,4 GHz", 6, 55, "802.11ax", 300, "WPA2",
                          [Neighbor("Vecino", 6, "2,4 GHz", 90, "aa:aa:aa:aa:aa:01", "WPA2"),
                           Neighbor("Vecino2", 6, "2,4 GHz", 85, "aa:aa:aa:aa:aa:02", "WPA2"),
                           Neighbor("RedDePrueba", 36, "5 GHz", 70, "00:11:22:33:44:56", "WPA2")])
        with mock.patch("wifiquien.wifi_quality.status", return_value=wifi):
            op = win.pages["optimizer"]
            win.go("optimizer")
            op.read_wifi()
            self.assertTrue(self.wait(lambda: op.rec.rowCount() == 2))
            self.assertEqual(op.rec.item(0, 1).text(), "6")
            self.assertEqual(op.rec.item(0, 2).text(), "1")         # 1 y 11 empatan libres: el menor
            self.assertIn("Redes vecinas visibles: 3", op.status_note.text.text())
            op.save_before()
            self.assertTrue(self.wait(lambda: win.store.get_setting(f"wifi_before:{netw}", "")))
            op.compare_now()
            self.assertTrue(self.wait(lambda: op.cmp.rowCount() == 5))
            op.place.setText("Salón")
            op.measure_here()
            self.assertTrue(self.wait(lambda: op.cov.rowCount() == 1))
            self.assertEqual(op.cov.item(0, 0).text(), "Salón")
            self.assertEqual(op.cov.item(0, 1).text(), "55 %")
            self.assertEqual(op.cov.item(0, 2).text(), "3.0 ms")

        # ---- asistente: prepara el resumen anónimo y no envía nada sin activarlo
        asst = win.pages["assistant"]
        win.go("assistant")
        asst.prepare()
        txt = asst.preview.toPlainText()
        for leak in ("RedDePrueba", "Vecino", "AA:00:00:00:00:20", "192.168.1", "android-1234abcd"):
            self.assertNotIn(leak, txt)
        self.assertIn("Aparatos conectados ahora", txt)
        self.assertFalse(asst.send_btn.isEnabled())              # no activado
        asst.enabled.setChecked(True)
        self.assertEqual(win.store.get_setting("assistant_enabled"), "1")
        self.assertEqual(asst.send_btn.isEnabled(), asst._available)
        asst.key.setText("clave-de-prueba")
        with mock.patch.object(QMessageBox, "information"):
            asst.save_key()
        tok = win.store.get_setting("assistant_key")
        self.assertTrue(tok.startswith("dpapi:") and "clave-de-prueba" not in tok)
        self.assertEqual(asst._api_key(), "clave-de-prueba")
        asst.forget_key()
        self.assertEqual(asst._api_key(), "")

        # ---- preferencias / privacidad
        from wifiquien.ui.pages_pro import _is_secret_key
        for k in ("assistant_key", "gateway_token:x", "mikrotik_pass:x", "fritzbox_pass:x", "mqtt_pass"):
            self.assertTrue(_is_secret_key(k), k)
        self.assertFalse(_is_secret_key("mikrotik_user:x"))
        win.go("preferences")
        self.assertFalse(win.pages["preferences"].upd.isChecked())   # aviso de versiones desactivado por defecto
        win.store.set_setting("update_check", "0")
        with mock.patch("wifiquien.updates.check") as chk:
            win._maybe_check_updates()
            chk.assert_not_called()                               # sin consentimiento no consulta nada

        # ---- routers con API: el adaptador sale del perfil de la red (sin contactar con nada)
        win.store.set_network_profile(netw, control_backend="mikrotik")
        win.store.set_setting(f"mikrotik_user:{netw}", "wq")
        win.store.set_setting(f"mikrotik_pass:{netw}", secret.protect("p"))
        win.store.set_setting(f"mikrotik_opts:{netw}", '{"https": false}')
        ad = win.router_adapter()
        self.assertIsInstance(ad, router_apis.MikroTikAdapter)
        self.assertFalse(ad.https)
        self.assertTrue(ad.supports(routers.ACCESS))
        win.go("gateway")
        win.pages["gateway"].refresh()
        self.app.processEvents()
        win.store.set_network_profile(netw, control_backend="unifi")
        self.assertIsInstance(win.router_adapter(), router_apis.UniFiAdapter)
        win.pages["gateway"].refresh()

        # ---- consumo por aparato con el gateway de simulación
        st = State(Path(tempfile.mkdtemp()) / "estado.json")
        be = backends.DryRunBackend(backends.NetConfig(lan_if="br-lan"))
        g = Gateway(st, be)
        g.accounting_problem = be.setup_accounting()
        httpd = serve(g, "tok-prueba", "127.0.0.1", 0)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            url = f"http://127.0.0.1:{httpd.server_address[1]}"
            win.store.set_network_profile(netw, control_backend="gateway", gateway_url=url)
            win.store.set_setting(f"gateway_token:{netw}", secret.protect("tok-prueba"))
            done = []
            win.refresh_gateway_status(lambda: done.append(1))
            self.assertTrue(self.wait(lambda: done))
            self.assertTrue(win.gateway_status["accounting"])
            be.fake_usage = [{"ip": "192.168.1.20", "mac": "AA:00:00:00:00:20", "up_bytes": 1000,
                              "down_bytes": 5000}]
            done.clear()
            win.poll_gateway_usage(lambda: done.append(1))
            self.assertTrue(self.wait(lambda: done))
            time.sleep(0.2)
            be.fake_usage = [{"ip": "192.168.1.20", "mac": "AA:00:00:00:00:20", "up_bytes": 3000,
                              "down_bytes": 105000}]
            done.clear()
            win.poll_gateway_usage(lambda: done.append(1))
            self.assertTrue(self.wait(lambda: done))
            self.assertIn("AA:00:00:00:00:20", win.gateway_usage_live)
            self.assertGreater(win.gateway_usage_live["AA:00:00:00:00:20"][0], 0)
            win.go("traffic")
            win.pages["traffic"].refresh()
            tbl = win.pages["traffic"].per_table
            self.assertEqual(tbl.rowCount(), 1)
            self.assertIn("AA:00:00:00:00:20", tbl.item(0, 0).text())
            self.assertEqual(tbl.item(0, 3).text(), "100,0 KB")          # 105 000 - 5 000 B bajados
            self.assertEqual(tbl.item(0, 4).text(), "2,0 KB")
        finally:
            httpd.shutdown()
            httpd.server_close()
        win._quitting = True
        win.close()


if __name__ == "__main__":
    unittest.main()
