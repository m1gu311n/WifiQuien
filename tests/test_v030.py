"""Tests de las funciones nuevas de la versión 0.3.0."""

import socket
import sqlite3
import struct
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from wifiquien import dhcp, dns_check, i18n, ipv6, learn, monitor, practice, report, router_info, speedtest
from wifiquien.db import JOINED, LEFT, PORTS, Store
from wifiquien.scanner import Device, parse_ping_ms

NET = "192.168.1.0/24"


class PingTests(unittest.TestCase):
    def test_parse_spanish_and_english(self):
        self.assertEqual(parse_ping_ms("Respuesta desde 192.168.1.1: bytes=32 tiempo=3ms TTL=64"), 3.0)
        self.assertEqual(parse_ping_ms("Reply from 1.1.1.1: bytes=32 time=12ms TTL=57"), 12.0)
        self.assertEqual(parse_ping_ms("Respuesta desde 192.168.1.1: bytes=32 tiempo<1m TTL=64"), None)
        self.assertEqual(parse_ping_ms("Reply from 192.168.1.1: bytes=32 time<1ms TTL=64"), 0.5)
        self.assertEqual(parse_ping_ms("64 bytes from 1.1.1.1: icmp_seq=1 ttl=57 time=11.4 ms"), 11.4)
        self.assertIsNone(parse_ping_ms("Host de destino inaccesible."))

    def test_latency_words(self):
        self.assertEqual(monitor.latency_words(10), "muy rápida")
        self.assertEqual(monitor.latency_words(200), "lenta")
        self.assertEqual(monitor.latency_words(None), "sin respuesta")


def _offer_packet(xid: int, server: str, yiaddr: str, router: str, dns: list[str]) -> bytes:
    header = struct.pack("!BBBBIHH4s4s4s4s16s64s128s", 2, 1, 6, 0, xid, 0, 0x8000, b"\0" * 4,
                         socket.inet_aton(yiaddr), b"\0" * 4, b"\0" * 4, b"\0" * 16, b"\0" * 64, b"\0" * 128)
    opts = dhcp.MAGIC_COOKIE + bytes([53, 1, 2]) + bytes([54, 4]) + socket.inet_aton(server)
    opts += bytes([3, 4]) + socket.inet_aton(router)
    opts += bytes([6, 4 * len(dns)]) + b"".join(socket.inet_aton(d) for d in dns) + bytes([255])
    return header + opts


class DhcpTests(unittest.TestCase):
    def test_discover_packet(self):
        pkt = dhcp.build_discover("10:00:00:00:01:39", 0x12345678)
        self.assertEqual(pkt[0], 1)
        self.assertEqual(struct.unpack("!I", pkt[4:8])[0], 0x12345678)
        self.assertEqual(pkt[28:34], bytes.fromhex("100000000139"))
        self.assertEqual(pkt[236:240], dhcp.MAGIC_COOKIE)
        self.assertIn(bytes([53, 1, 1]), pkt[240:])

    def test_parse_offer(self):
        o = dhcp.parse_offer(_offer_packet(7, "192.168.1.1", "192.168.1.130", "192.168.1.1",
                                           ["198.51.100.1", "198.51.100.2"]), 7)
        self.assertEqual((o.server, o.offered_ip, o.router), ("192.168.1.1", "192.168.1.130", "192.168.1.1"))
        self.assertEqual(o.dns, ["198.51.100.1", "198.51.100.2"])
        self.assertIsNone(dhcp.parse_offer(_offer_packet(7, "1.1.1.1", "1.1.1.2", "1.1.1.1", []), 8))

    def test_verdicts(self):
        one = [dhcp.Offer("192.168.1.1", "192.168.1.5", "192.168.1.1")]
        two = one + [dhcp.Offer("192.168.1.66", "192.168.1.200", "192.168.1.66")]
        self.assertEqual(dhcp.verdict(one, "192.168.1.1")[0], "ok")
        self.assertEqual(dhcp.verdict(two, "192.168.1.1")[0], "riesgo")
        self.assertEqual(dhcp.verdict([], "192.168.1.1")[0], "manual")
        other = [dhcp.Offer("10.0.0.1", "192.168.1.5", "10.0.0.1")]
        self.assertEqual(dhcp.verdict(other, "192.168.1.1")[0], "ojo")


IPCONFIG = """
Adaptador de LAN inalámbrica Wi-Fi:

   Puerta de enlace predeterminada . . . . . : 192.168.1.1
   Servidor DHCP . . . . . . . . . . . . . . : 192.168.1.1
   Servidores DNS. . . . . . . . . . . . . . : 198.51.100.1
                                       198.51.100.2
   NetBIOS sobre TCP/IP. . . . . . . . . . . : habilitado
"""


class DnsTests(unittest.TestCase):
    def test_parse_ipconfig(self):
        self.assertEqual(dns_check.parse_ipconfig_dns(IPCONFIG), ["198.51.100.1", "198.51.100.2"])

    def test_parse_resolv(self):
        self.assertEqual(dns_check.parse_resolv_conf("# x\nnameserver 1.1.1.1\nnameserver 9.9.9.9\n"),
                         ["1.1.1.1", "9.9.9.9"])

    def test_clean_dns(self):
        rep = dns_check.check(resolve=lambda n: [] if n.startswith("wq-") else ["93.184.216.34"], servers=["1.1.1.1"])
        levels = [lv for lv, _ in dns_check.verdict(rep)]
        self.assertNotIn("riesgo", levels)
        self.assertNotIn("ojo", levels)

    def test_hijack_and_nxdomain(self):
        rep = dns_check.check(resolve=lambda n: ["192.168.1.66"], servers=["192.168.1.1"])
        levels = [lv for lv, _ in dns_check.verdict(rep, "192.168.1.1")]
        self.assertIn("riesgo", levels)
        self.assertIn("ojo", levels)
        self.assertEqual(dns_check.describe_server("192.168.1.1", "192.168.1.1"), "192.168.1.1 (tu router)")
        self.assertIn("Cloudflare", dns_check.describe_server("1.1.1.1", None))


UPNP_DESC = """<?xml version="1.0"?><root><device><deviceType>urn:schemas-upnp-org:device:InternetGatewayDevice:1</deviceType>
<friendlyName>UPNP IGD</friendlyName><manufacturer>ZTE</manufacturer><modelName>FXXXX</modelName>
<modelNumber>V1.0</modelNumber></device></root>"""


class RouterInfoTests(unittest.TestCase):
    def test_parse(self):
        info = router_info.parse_description(UPNP_DESC)
        self.assertEqual(info.summary, "ZTE FXXXX V1.0")
        self.assertIn("FXXXX", router_info.advice(info))

    def test_title_and_fallbacks(self):
        self.assertEqual(router_info.parse_title("<html><title> FXXXX &amp; co </title></html>"), "FXXXX & co")
        self.assertEqual(router_info.RouterInfo(panel_title="Livebox").summary, "Livebox")
        self.assertIn("pegatina", router_info.advice(router_info.RouterInfo()))
        self.assertEqual(router_info.RouterInfo(manufacturer="ZTE", model_name="ZTE F680").summary, "ZTE F680")


NETSH_V6 = """
Interfaz 13: Wi-Fi

Dirección de Internet                         Dirección física   Tipo
--------------------------------------------  -----------------  -----------
fe80::1                                       0c-01-4b-00-00-01  Alcanzable
2606:4700:84c1::5                             0c-01-4b-00-00-01  Obsoleto
fe80::cad:c70b:a17b:e271                      02-00-00-00-01-33  Alcanzable
ff02::1                                       33-33-00-00-00-01  Permanente
fe80::99                                      00-00-00-00-00-00  Inaccesible
"""


class Ipv6Tests(unittest.TestCase):
    def test_parse_windows(self):
        n = ipv6.parse_neighbors(NETSH_V6)
        self.assertEqual(n["0C:01:4B:00:00:01"], ["2606:4700:84c1::5", "fe80::1"])
        self.assertIn("02:00:00:00:01:33", n)
        self.assertEqual(len(n), 2)

    def test_parse_linux(self):
        n = ipv6.parse_neighbors("fe80::1 dev wlan0 lladdr 0c:01:4b:00:00:01 router REACHABLE\n")
        self.assertEqual(n, {"0C:01:4B:00:00:01": ["fe80::1"]})

    def test_global(self):
        self.assertTrue(ipv6.is_global("2606:4700:84c1::5"))
        self.assertFalse(ipv6.is_global("fe80::1"))


class SpeedTests(unittest.TestCase):
    def test_mbps(self):
        self.assertAlmostEqual(speedtest.mbps(12_500_000, 1.0), 100.0)
        self.assertEqual(speedtest.mbps(100, 0), 0.0)

    def test_words(self):
        self.assertTrue(speedtest.speed_words(500).startswith("muy rápida"))
        self.assertTrue(speedtest.speed_words(5).startswith("lenta"))
        self.assertEqual(speedtest.speed_words(None), "sin medir")


class StoreV4Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "t.db"

    def tearDown(self):
        self.tmp.cleanup()

    def test_migrates_v3_columns(self):
        conn = sqlite3.connect(self.path)
        conn.executescript("""
            CREATE TABLE devices (key TEXT NOT NULL, network TEXT NOT NULL, mac TEXT, ip TEXT, hostname TEXT,
                vendor TEXT, alias TEXT, known INTEGER NOT NULL DEFAULT 0, first_seen TEXT NOT NULL,
                last_seen TEXT NOT NULL, is_gateway INTEGER NOT NULL DEFAULT 0, is_self INTEGER NOT NULL DEFAULT 0,
                auto_type TEXT, user_type TEXT, open_ports TEXT, ports_checked_at TEXT, PRIMARY KEY (key, network));
            CREATE TABLE events (id INTEGER PRIMARY KEY AUTOINCREMENT, network TEXT NOT NULL, at TEXT NOT NULL,
                key TEXT NOT NULL, kind TEXT NOT NULL);
            INSERT INTO devices VALUES ('AA:BB:CC:00:00:01','192.168.1.0/24','AA:BB:CC:00:00:01','192.168.1.5',
                NULL,NULL,NULL,1,'2026-01-01T00:00:00','2026-01-01T00:00:00',0,0,'pc',NULL,NULL,NULL);
        """)
        conn.commit()
        conn.close()
        s = Store(self.path)
        d = s.devices(NET)[0]
        self.assertEqual((d.notes, d.room, d.watch), (None, None, False))
        self.assertTrue(s.set_room(NET, "192.168.1.5", "Salón"))
        self.assertEqual(s.rooms(NET), ["Salón"])
        s.close()

    def test_notes_room_watch_presence(self):
        s = Store(self.path)
        phone = Device("192.168.1.20", "AA:BB:CC:00:00:20", "Pixel")
        pc = Device("192.168.1.30", "AA:BB:CC:00:00:30", "PC")
        s.record_scan(NET, [phone, pc])
        s.set_notes(NET, "192.168.1.20", "Móvil de Ana")
        s.set_watch(NET, "192.168.1.20", True)
        self.assertEqual(s.devices(NET)[0].notes if s.devices(NET)[0].ip == "192.168.1.20" else
                         s.device(NET, "192.168.1.20").notes, "Móvil de Ana")
        p = s.presence(NET)
        self.assertEqual(len(p), 1)
        self.assertTrue(p[0].at_home)
        s.record_scan(NET, [pc])                       # el móvil se va
        p = s.presence(NET)
        self.assertFalse(p[0].at_home)
        self.assertIn(LEFT, [e.kind for e in s.events(NET)])
        s.record_scan(NET, [phone, pc])                # vuelve
        self.assertTrue(s.presence(NET)[0].at_home)
        self.assertIn(JOINED, [e.kind for e in s.events(NET)])
        s.close()

    def test_diff_and_scan_near(self):
        s = Store(self.path)
        a = Device("192.168.1.2", "AA:BB:CC:00:00:02")
        b = Device("192.168.1.3", "AA:BB:CC:00:00:03")
        c = Device("192.168.1.4", "AA:BB:CC:00:00:04")
        s.record_scan(NET, [a, b])
        s.record_scan(NET, [a, c])
        scans = s.scans(NET)
        self.assertEqual(len(scans), 2)
        d = s.diff(NET, scans[1].id, scans[0].id)
        self.assertEqual([x.ip for x in d.added], ["192.168.1.4"])
        self.assertEqual([x.ip for x in d.removed], ["192.168.1.3"])
        self.assertEqual(d.stayed, 1)
        self.assertEqual(s.scan_near(NET, 24).id, scans[1].id)   # no hay nada tan antiguo: el primero
        s.close()

    def test_port_change_event(self):
        s = Store(self.path)
        s.record_scan(NET, [Device("192.168.1.9", "AA:BB:CC:00:00:09")])
        s.set_ports(NET, "192.168.1.9", [80])          # primera vez: no hay cambio que avisar
        s.set_ports(NET, "192.168.1.9", [80, 23])
        evs = [e for e in s.events(NET) if e.kind == PORTS]
        self.assertEqual(len(evs), 1)
        self.assertIn("abiertos 23", evs[0].detail)
        s.close()

    def test_latency_and_speed(self):
        s = Store(self.path)
        s.record_latency(NET, 1.0, 5.0)
        s.record_latency(NET, 2.0, None)
        old = (datetime.now() - timedelta(days=40)).isoformat(timespec="seconds")
        s.conn.execute("INSERT INTO latency(network, at, router_ms, internet_ms) VALUES(?,?,?,?)", (NET, old, 1, 1))
        s.record_latency(NET, 1.5, 6.0)                 # borra lo de hace más de 31 días (0.5.0: un mes, para el expediente)
        lat = s.latency(NET, 24)
        self.assertEqual(len(lat), 3)
        self.assertIsNone(lat[1].internet_ms)
        self.assertEqual(s.conn.execute("SELECT COUNT(*) FROM latency").fetchone()[0], 3)
        s.record_speed(NET, 300.0, 100.0, 20.0)
        self.assertEqual(s.speeds(NET)[0].down_mbps, 300.0)
        s.close()


class PracticeTests(unittest.TestCase):
    CTX = learn.LearnContext(network=NET, local_ip="192.168.1.130", gateway_ip="192.168.1.1",
                             gateway_mac="0C:01:4B:00:00:01", gateway_vendor="zte corporation",
                             dns_servers=["198.51.100.1", "198.51.100.2"], wifi_channel=36)

    def grade(self, sid, answer, count=10):
        step = next(s for s in practice.steps() if s.id == sid)
        return practice.grade(step, answer, self.CTX, count)

    def test_right_answers_in_many_formats(self):
        self.assertTrue(self.grade("mask", "/24").ok)
        self.assertTrue(self.grade("mask", "255.255.255.0").ok)
        self.assertTrue(self.grade("gwmac", "0c-01-4b-00-00-01").ok)
        self.assertTrue(self.grade("vendor", "Es ZTE").ok)
        self.assertTrue(self.grade("hosts", "254 aparatos").ok)
        self.assertTrue(self.grade("dns", "198.51.100.2").ok)
        self.assertTrue(self.grade("private", "Privada").ok)

    def test_wrong_and_ungradable(self):
        self.assertFalse(self.grade("ip", "192.168.1.1").ok)
        self.assertFalse(self.grade("mask", "/16").ok)
        self.assertIsNone(self.grade("count", "5", count=0).ok)   # sin escaneo no se puede corregir

    def test_worksheet(self):
        res = [self.grade("ip", "192.168.1.130"), self.grade("mask", "/16")]
        html = practice.worksheet_html(res, "Lucía", NET)
        self.assertIn("Lucía", html)
        self.assertIn("1 de 2", html)


class LearnV3Tests(unittest.TestCase):
    def test_new_cards(self):
        titles = " ".join(c.title for c in learn.cards(learn.LearnContext(ipv6_own=["fe80::1"])))
        for word in ("NAT", "DNS a fondo", "IPv6", "VLAN", "Wifi"):
            self.assertIn(word, titles)

    def test_glossary(self):
        self.assertGreaterEqual(len(learn.GLOSSARY), 30)
        self.assertTrue(any(k == "DHCP" for k, _ in learn.glossary_search("dhcp")))
        self.assertEqual(len(learn.glossary_search("")), len(learn.GLOSSARY))


class ReportV3Tests(unittest.TestCase):
    def test_full_report(self):
        s = Store(":memory:")
        s.record_scan(NET, [Device("192.168.1.5", "AA:BB:CC:00:00:05", vendor="Intel")])
        devs = s.devices(NET)
        html = report.build(NET, devs, dhcp=("ok", "Solo un DHCP"), dns=[("ok", "DNS limpio")],
                            router=router_info.RouterInfo(manufacturer="ZTE", model_name="FXXXX"),
                            latency=(1.2, 8.5, 40), ipv6=ipv6.Ipv6Info(own=["fe80::1"]), upnp=[],
                            student="Lucía")
        for text in ("Solo un DHCP", "DNS limpio", "ZTE FXXXX", "8.5", "IPv6", "Lucía"):
            self.assertIn(text, html)
        s.close()

    def test_pdf(self):
        try:
            import PySide6  # noqa: F401
        except ImportError:
            self.skipTest("sin PySide6")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "r.pdf"
            report.save_pdf("<h1>Hola</h1><p>Prueba</p>", str(path))
            self.assertTrue(path.read_bytes().startswith(b"%PDF"))


class I18nV3Tests(unittest.TestCase):
    def tearDown(self):
        i18n.set_language("es")

    def test_menu_translated(self):
        i18n.set_language("en")
        for es in ("Inicio", "Mapa de la red", "Velocidad y cortes", "MI RED", "Presencia", "Ajustes"):
            self.assertNotEqual(i18n.t(es), es, es)


if __name__ == "__main__":
    unittest.main()
