"""Tests de las funciones nuevas de la versión 0.2.0."""

import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from wifiquien import i18n, learn, monitor, report, security, upnp, wifi_quality, wol
from wifiquien.db import Store
from wifiquien.scanner import Device
from wifiquien.util import ago


NETSH_INTERFACES_ES = """
Hay 1 interfaz en el sistema:

    Nombre              : Wi-Fi
    SSID                : RedDeCasa
    BSSID               : 0c:01:4b:00:00:02
    Tipo de red         : Infraestructura
    Banda               : 5 GHz
    Canal               : 36
    Señal               : 81%
    Tipo de radio       : 802.11ac
    Velocidad de recepción (Mbps) : 721
"""

NETSH_NETWORKS_ES = """
SSID 1 : CasaVecino
    BSSID 1 : aa:bb:cc:dd:ee:01
        Señal              : 60%
        Canal              : 36
    BSSID 2 : aa:bb:cc:dd:ee:02
        Señal              : 40%
        Canal              : 1
"""


class WifiQualityTests(unittest.TestCase):
    def test_band_from_channel(self):
        self.assertEqual(wifi_quality.band_from_channel(6), "2,4 GHz")
        self.assertEqual(wifi_quality.band_from_channel(36), "5 GHz")
        self.assertIsNone(wifi_quality.band_from_channel(None))

    def test_signal_words(self):
        self.assertEqual(wifi_quality.signal_words(90), "excelente")
        self.assertEqual(wifi_quality.signal_words(40), "regular")
        self.assertEqual(wifi_quality.signal_words(None), "desconocida")

    def test_parse_interfaces(self):
        st = wifi_quality.parse_netsh_interfaces(NETSH_INTERFACES_ES)
        self.assertTrue(st.connected)
        self.assertEqual(st.ssid, "RedDeCasa")
        self.assertEqual(st.channel, 36)
        self.assertEqual(st.signal, 81)
        self.assertEqual(st.band, "5 GHz")
        self.assertEqual(st.rx_mbps, 721)

    def test_parse_networks_and_same_channel(self):
        neighbors = wifi_quality.parse_netsh_networks(NETSH_NETWORKS_ES)
        self.assertEqual(len(neighbors), 2)
        st = wifi_quality.parse_netsh_interfaces(NETSH_INTERFACES_ES)
        st.neighbors = neighbors
        self.assertEqual(len(st.same_channel), 1)  # solo el del canal 36

    def test_advice_weak_signal(self):
        st = wifi_quality.WifiStatus(connected=True, signal=20, band="2,4 GHz", channel=6)
        tips = wifi_quality.advice(st)
        self.assertTrue(any("débil" in t for t in tips))

    def test_least_busy_24(self):
        neighbors = [wifi_quality.Neighbor("a", 1, "2,4 GHz", 50),
                     wifi_quality.Neighbor("b", 1, "2,4 GHz", 50),
                     wifi_quality.Neighbor("c", 6, "2,4 GHz", 50)]
        self.assertEqual(wifi_quality._least_busy_24(neighbors), 11)


class MonitorTests(unittest.TestCase):
    def test_states(self):
        self.assertEqual(monitor.ConnState(True, True).status, monitor.OK)
        self.assertEqual(monitor.ConnState(True, False).status, monitor.NO_INTERNET)
        self.assertEqual(monitor.ConnState(False, False).status, monitor.NO_RED)

    def test_text_mentions_operadora(self):
        self.assertIn("operadora", monitor.ConnState(True, False).text)


class UpnpTests(unittest.TestCase):
    def test_parse_location(self):
        resp = "HTTP/1.1 200 OK\r\nLOCATION: http://192.168.1.1:5000/rootDesc.xml\r\n\r\n"
        self.assertEqual(upnp.parse_location(resp), "http://192.168.1.1:5000/rootDesc.xml")

    def test_parse_control_url(self):
        xml = ("<root><service><serviceType>urn:schemas-upnp-org:service:WANIPConnection:1"
               "</serviceType><controlURL>/ctl/IPConn</controlURL></service></root>")
        found = upnp.parse_control_url(xml, "http://192.168.1.1:5000/rootDesc.xml")
        self.assertIsNotNone(found)
        self.assertEqual(found[1], "http://192.168.1.1:5000/ctl/IPConn")

    def test_parse_mapping(self):
        soap = ("<NewExternalPort>8080</NewExternalPort><NewProtocol>TCP</NewProtocol>"
                "<NewInternalClient>192.168.1.50</NewInternalClient>"
                "<NewInternalPort>80</NewInternalPort>"
                "<NewPortMappingDescription>Camara</NewPortMappingDescription>")
        m = upnp.parse_mapping(soap)
        self.assertEqual((m.external_port, m.internal_port, m.description), (8080, 80, "Camara"))

    def test_risky_flags_sensitive_ports(self):
        safe = upnp.PortMapping(50000, "TCP", "192.168.1.5", 50000, "torrent")
        cam = upnp.PortMapping(8080, "TCP", "192.168.1.6", 23, "telnet")
        self.assertEqual(upnp.risky([safe, cam]), [cam])


class SecurityTests(unittest.TestCase):
    def test_no_issues_when_stable(self):
        gw = Device(ip="192.168.1.1", mac="0C:01:4B:00:00:01", is_gateway=True)
        pc = Device(ip="192.168.1.5", mac="00:11:22:33:44:55")
        self.assertEqual(security.detect([gw, pc], "0C:01:4B:00:00:01"), [])

    def test_gateway_mac_changed(self):
        gw = Device(ip="192.168.1.1", mac="AA:BB:CC:DD:EE:FF", is_gateway=True)
        issues = security.detect([gw], "0C:01:4B:00:00:01")
        self.assertEqual(issues[0].kind, security.GATEWAY_MAC_CHANGED)
        self.assertEqual(issues[0].level, "riesgo")

    def test_duplicate_mac(self):
        a = Device(ip="192.168.1.5", mac="00:11:22:33:44:55")
        b = Device(ip="192.168.1.6", mac="00:11:22:33:44:55")
        issues = security.detect([a, b])
        self.assertEqual(issues[0].kind, security.DUPLICATE_MAC)

    def test_impersonation(self):
        gw = Device(ip="192.168.1.1", mac="0C:01:4B:00:00:01", is_gateway=True)
        fake = Device(ip="192.168.1.9", mac="0C:01:4B:00:00:01")
        issues = security.detect([gw, fake], "0C:01:4B:00:00:01")
        self.assertTrue(any(i.kind == security.GATEWAY_IMPERSONATED for i in issues))


class WolTests(unittest.TestCase):
    def test_magic_packet(self):
        pkt = wol.build_magic_packet("AA:BB:CC:DD:EE:FF")
        self.assertEqual(len(pkt), 102)        # 6 + 16*6
        self.assertEqual(pkt[:6], b"\xff" * 6)
        self.assertTrue(pkt.endswith(bytes.fromhex("AABBCCDDEEFF")))

    def test_bad_mac(self):
        with self.assertRaises(ValueError):
            wol.build_magic_packet("nope")


class UtilTests(unittest.TestCase):
    def test_ago(self):
        now = datetime(2026, 1, 1, 12, 0, 0)
        self.assertEqual(ago((now - timedelta(seconds=30)).isoformat(), now), "hace un momento")
        self.assertEqual(ago((now - timedelta(minutes=5)).isoformat(), now), "hace 5 minutos")
        self.assertEqual(ago((now - timedelta(hours=1)).isoformat(), now), "hace 1 hora")
        self.assertEqual(ago((now - timedelta(days=2)).isoformat(), now), "hace 2 días")
        self.assertEqual(ago("no es fecha"), "alguna vez")


class ReportTests(unittest.TestCase):
    def test_build_contains_devices(self):
        s = Store(":memory:")
        s.record_scan("192.168.1.0/24", [Device(ip="192.168.1.5", mac="00:11:22:33:44:55", vendor="Intel")])
        devices = s.devices("192.168.1.0/24")
        html = report.build("192.168.1.0/24", devices)
        self.assertIn("<!DOCTYPE html>", html)
        self.assertIn("192.168.1.5", html)
        self.assertIn("Intel", html)
        s.close()


class DbV3Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "t.db"
        self.net = "192.168.1.0/24"

    def tearDown(self):
        self.tmp.cleanup()

    def test_connectivity_open_and_close(self):
        s = Store(self.path)
        self.assertIsNone(s.record_connectivity(self.net, monitor.OK))
        msg = s.record_connectivity(self.net, monitor.NO_INTERNET)
        self.assertIn("cortado", msg)
        self.assertIsNone(s.record_connectivity(self.net, monitor.NO_INTERNET))  # el mismo corte sigue
        back = s.record_connectivity(self.net, monitor.OK)
        self.assertIn("vuelto", back)
        outs = s.outages(self.net)
        self.assertEqual(len(outs), 1)
        self.assertFalse(outs[0].ongoing)
        s.close()

    def test_sec_alerts_roundtrip(self):
        s = Store(self.path)
        s.record_sec_alert(self.net, security.DUPLICATE_MAC, "dos aparatos")
        alerts = s.sec_alerts(self.net)
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0].kind, security.DUPLICATE_MAC)
        s.close()

    def test_stored_device_camera_and_seen_ago(self):
        s = Store(self.path)
        s.record_scan(self.net, [Device(ip="192.168.1.8", mac="00:11:22:33:44:88")])
        s.set_type(self.net, "192.168.1.8", "camara")
        d = s.devices(self.net)[0]
        self.assertTrue(d.is_camera)
        self.assertTrue(d.seen_ago.startswith("hace") or d.seen_ago == "ahora mismo")
        s.close()

    def test_security_check_and_record_trusts_first_gateway(self):
        s = Store(self.path)
        gw = Device(ip="192.168.1.1", mac="0C:01:4B:00:00:01", is_gateway=True)
        self.assertEqual(security.check_and_record(s, self.net, [gw]), [])     # primera vez: confía
        gw2 = Device(ip="192.168.1.1", mac="AA:BB:CC:DD:EE:FF", is_gateway=True)
        issues = security.check_and_record(s, self.net, [gw2])                 # cambió: avisa
        self.assertTrue(any(i.kind == security.GATEWAY_MAC_CHANGED for i in issues))
        self.assertEqual(len(s.sec_alerts(self.net)), 1)
        s.close()


class QuizTests(unittest.TestCase):
    def test_quiz_well_formed(self):
        qs = learn.quiz()
        self.assertGreaterEqual(len(qs), 8)
        for q in qs:
            self.assertTrue(q.text and q.why)
            self.assertGreaterEqual(len(q.options), 2)
            self.assertTrue(0 <= q.correct < len(q.options))


class I18nTests(unittest.TestCase):
    def tearDown(self):
        i18n.set_language("es")

    def test_self_healing(self):
        i18n.set_language("en")
        self.assertEqual(i18n.t("Dispositivos"), "Devices")
        self.assertEqual(i18n.t("una cadena sin traducir"), "una cadena sin traducir")
        i18n.set_language("es")
        self.assertEqual(i18n.t("Dispositivos"), "Dispositivos")


if __name__ == "__main__":
    unittest.main()
