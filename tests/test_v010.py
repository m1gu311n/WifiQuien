import sqlite3
import tempfile
import unittest
from pathlib import Path

from wifiquien import learn, router_check
from wifiquien.classify import classify
from wifiquien.db import JOINED, LEFT, NEW, Store
from wifiquien.router_check import RouterFacts, WifiInfo
from wifiquien.scanner import Device


class ClassifyTests(unittest.TestCase):
    def test_priorities(self):
        self.assertEqual(classify(is_gateway=True, hostname="iphone"), "router")
        self.assertEqual(classify(is_self=True), "pc")
        self.assertEqual(classify(vendor="Samsung", ports=[9100]), "impresora")
        self.assertEqual(classify(hostname="iPhone-de-Lucia"), "movil")
        self.assertEqual(classify(hostname="PS5-123"), "consola")
        self.assertEqual(classify(hostname="Chromecast-Ultra"), "tv")
        self.assertEqual(classify(vendor="Espressif Inc."), "domotica")
        self.assertEqual(classify(vendor="Seiko Epson Corporation"), "impresora")
        self.assertEqual(classify(vendor="Intel Corporate"), "pc")
        self.assertEqual(classify(mac="DA:A1:19:44:55:66"), "movil")
        self.assertEqual(classify(vendor="Samsung Electronics Co.,Ltd"), "desconocido")
        self.assertEqual(classify(ports=[139, 445]), "pc")


class StoreV2Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "t.db"
        self.net = "192.168.1.0/24"

    def tearDown(self):
        self.tmp.cleanup()

    def test_same_mac_in_two_networks(self):
        s = Store(self.path)
        laptop = Device(ip="192.168.1.5", mac="F0:D5:BF:00:00:01")
        s.record_scan(self.net, [laptop])
        s.record_scan("10.0.0.0/24", [Device(ip="10.0.0.5", mac="F0:D5:BF:00:00:01")])
        self.assertEqual(len(s.devices(self.net)), 1)
        self.assertEqual(len(s.devices("10.0.0.0/24")), 1)
        s.close()

    def test_events_new_join_leave(self):
        s = Store(self.path)
        a = Device(ip="192.168.1.2", mac="00:11:22:33:44:01")
        b = Device(ip="192.168.1.3", mac="00:11:22:33:44:02")
        c = Device(ip="192.168.1.4", mac="00:11:22:33:44:03")
        s.record_scan(self.net, [a, b])
        s.record_scan(self.net, [a, c])       # b sale, c es nuevo
        s.record_scan(self.net, [a, b, c])    # b vuelve
        kinds = [(e.kind, e.ip) for e in s.events(self.net)]
        self.assertIn((NEW, "192.168.1.4"), kinds)
        self.assertIn((LEFT, "192.168.1.3"), kinds)
        self.assertIn((JOINED, "192.168.1.3"), kinds)
        self.assertNotIn((JOINED, "192.168.1.4"), kinds)
        s.close()

    def test_private_mac_rotation_is_not_new(self):
        s = Store(self.path)
        s.record_scan(self.net, [Device(ip="192.168.1.50", mac="DA:00:00:00:00:01", hostname="Pixel-8")])
        res = s.record_scan(self.net, [Device(ip="192.168.1.51", mac="DE:00:00:00:00:02", hostname="pixel-8")])
        self.assertFalse(res[0].is_new)
        self.assertEqual(len(s.devices(self.net)), 1)
        self.assertEqual(s.devices(self.net)[0].mac, "DE:00:00:00:00:02")
        s.close()

    def test_ports_reclassify_and_user_type(self):
        s = Store(self.path)
        s.record_scan(self.net, [Device(ip="192.168.1.9", mac="00:11:22:33:44:55")])
        self.assertEqual(s.devices(self.net)[0].device_type, "desconocido")
        s.set_ports(self.net, "192.168.1.9", [631, 9100])
        d = s.devices(self.net)[0]
        self.assertEqual((d.device_type, d.open_ports), ("impresora", [631, 9100]))
        s.set_type(self.net, "192.168.1.9", "tv")
        self.assertEqual(s.devices(self.net)[0].device_type, "tv")
        s.set_type(self.net, "192.168.1.9", None)
        self.assertEqual(s.devices(self.net)[0].device_type, "impresora")
        s.close()

    def test_migrates_v001_database(self):
        conn = sqlite3.connect(self.path)
        conn.executescript("""
            CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT);
            CREATE TABLE devices (key TEXT PRIMARY KEY, network TEXT NOT NULL, mac TEXT, ip TEXT,
                hostname TEXT, vendor TEXT, alias TEXT, known INTEGER NOT NULL DEFAULT 0,
                first_seen TEXT NOT NULL, last_seen TEXT NOT NULL);
            CREATE TABLE scans (id INTEGER PRIMARY KEY AUTOINCREMENT, network TEXT NOT NULL,
                at TEXT NOT NULL, device_count INTEGER NOT NULL, new_count INTEGER NOT NULL);
            INSERT INTO devices VALUES ('0C:01:4B:00:00:01','192.168.1.0/24','0C:01:4B:00:00:01',
                '192.168.1.1',NULL,'zte corporation','Router',1,'2026-12-06T22:00:00','2026-12-06T22:00:00');
            INSERT INTO scans(network, at, device_count, new_count) VALUES ('192.168.1.0/24','2026-12-06T22:00:00',1,0);
        """)
        conn.commit()
        conn.close()
        s = Store(self.path)
        d = s.devices(self.net)[0]
        self.assertTrue(d.is_gateway)
        self.assertEqual(d.device_type, "router")
        # el primer escaneo tras migrar no se inventa entradas/salidas
        s.record_scan(self.net, [Device(ip="192.168.1.1", mac="0C:01:4B:00:00:01", is_gateway=True)])
        self.assertEqual(s.events(self.net), [])
        s.close()


NETSH_ES = """
Hay 1 interfaz en el sistema:

    Nombre                 : Wi-Fi
    Estado                 : conectado
    SSID                   : RedDeCasa
    BSSID                  : 0c:01:4b:00:00:02
    Tipo de red            : Infraestructura
    Autenticación          : WPA2-Personal
    Cifrado                : CCMP
"""


class RouterCheckTests(unittest.TestCase):
    def facts(self, ports=(), upnp=None, ssid="CasaPepe", auth="WPA2-Personal"):
        return RouterFacts("192.168.1.1", list(ports), upnp, WifiInfo(ssid, auth))

    def by_id(self, checks):
        return {c.id: c.status for c in checks}

    def test_parse_netsh_spanish(self):
        info = router_check.parse_netsh_wlan(NETSH_ES)
        self.assertEqual((info.ssid, info.auth, info.cipher), ("RedDeCasa", "WPA2-Personal", "CCMP"))

    def test_risky_router(self):
        c = self.by_id(router_check.run_checks(self.facts([21, 23, 80], "Linux UPnP/1.0", "MIWIFI_1234", "WEP")))
        self.assertEqual(c["cifrado"], "riesgo")
        self.assertEqual(c["ssid"], "ojo")
        self.assertEqual(c["telnet"], "riesgo")
        self.assertEqual(c["ftp"], "riesgo")
        self.assertEqual(c["panel"], "ojo")
        self.assertEqual(c["upnp"], "ojo")

    def test_good_router(self):
        c = self.by_id(router_check.run_checks(self.facts([53, 443], None, "CasaPepe", "WPA3-Personal")))
        for key in ("cifrado", "ssid", "telnet", "panel", "upnp"):
            self.assertEqual(c[key], "ok", key)
        self.assertNotIn("ftp", c)
        self.assertEqual(c["wps"], "manual")

    def test_cable_means_manual_cipher(self):
        c = self.by_id(router_check.run_checks(RouterFacts("192.168.1.1", [], None, WifiInfo())))
        self.assertEqual(c["cifrado"], "manual")

    def test_summary_counts_done_manual_as_ok(self):
        checks = router_check.run_checks(self.facts([53, 443]))
        s = router_check.summary(checks, {"wps", "password"})
        self.assertEqual(s["manual"], 2)


class LearnTests(unittest.TestCase):
    def test_cards_use_real_network(self):
        ctx = learn.LearnContext(
            network="192.168.1.0/24", local_ip="192.168.1.130", gateway_ip="192.168.1.1",
            gateway_mac="0C:01:4B:00:00:01", gateway_vendor="zte corporation",
            devices=[("192.168.1.1", "0C:01:4B:00:00:01", "zte corporation", None),
                     ("192.168.1.133", "02:00:00:00:01:33", "MAC privada (móvil o portátil)", None)],
            router_ports=[53, 80, 443],
        )
        cards = learn.cards(ctx)
        self.assertGreaterEqual(len(cards), 8)
        text = " ".join(c.body for c in cards)
        self.assertIn("254 aparatos", text)
        self.assertIn("zte corporation", text)
        self.assertIn("02:00:00:00:01:33", text)
        self.assertIn("<b>80</b>", text)

    def test_cards_without_scan(self):
        self.assertTrue(all(c.title and c.command for c in learn.cards(learn.LearnContext())))


if __name__ == "__main__":
    unittest.main()
