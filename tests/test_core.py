import tempfile
import unittest
from pathlib import Path

from wifiquien import oui
from wifiquien.db import Store
from wifiquien.net import normalize_mac
from wifiquien.scanner import Device, parse_arp_output

WINDOWS_ARP = """
Interfaz: 192.168.1.130 --- 0xb
  Dirección de Internet          Dirección física      Tipo
  192.168.1.1           a4-2b-b0-11-22-33     dinámico
  192.168.1.45          da-a1-19-44-55-66     dinámico
  192.168.1.255         ff-ff-ff-ff-ff-ff     estático
  224.0.0.22            01-00-5e-00-00-16     estático
"""

LINUX_ARP = """IP address       HW type     Flags       HW address            Mask     Device
192.168.1.1      0x1         0x2         a4:2b:b0:11:22:33     *        wlan0
192.168.1.77     0x1         0x0         00:00:00:00:00:00     *        wlan0
"""

OUI_CSV = """Registry,Assignment,Organization Name,Organization Address
MA-L,A42BB0,TP-LINK TECHNOLOGIES CO.\\,LTD.,"Shenzhen"
MA-L,F0D5BF,"Intel Corporate",Kulim
"""


class ParseTests(unittest.TestCase):
    def test_windows_arp_skips_broadcast_and_multicast(self):
        table = parse_arp_output(WINDOWS_ARP)
        self.assertEqual(table, {"192.168.1.1": "A4:2B:B0:11:22:33", "192.168.1.45": "DA:A1:19:44:55:66"})

    def test_linux_arp_skips_incomplete(self):
        self.assertEqual(parse_arp_output(LINUX_ARP), {"192.168.1.1": "A4:2B:B0:11:22:33"})

    def test_normalize_mac(self):
        self.assertEqual(normalize_mac("a4-2b-b0-11-22-33"), "A4:2B:B0:11:22:33")
        self.assertIsNone(normalize_mac("nope"))


class OuiTests(unittest.TestCase):
    def test_private_mac(self):
        self.assertTrue(oui.is_private_mac("DA:A1:19:44:55:66"))
        self.assertFalse(oui.is_private_mac("A4:2B:B0:11:22:33"))

    def test_vendor_lookup(self):
        table = oui.parse_oui_csv('MA-L,F0D5BF,"Intel Corporate",Kulim\n')
        self.assertEqual(oui.vendor("F0:D5:BF:00:00:01", table), "Intel Corporate")
        self.assertEqual(oui.vendor("00:11:22:33:44:55", table), oui.UNKNOWN_LABEL)
        self.assertEqual(oui.vendor("DA:A1:19:44:55:66", table), oui.PRIVATE_LABEL)


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name) / "t.db")
        self.net = "192.168.1.0/24"

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_first_scan_marks_nothing_new_then_detects_newcomer(self):
        router = Device(ip="192.168.1.1", mac="A4:2B:B0:11:22:33", is_gateway=True)
        me = Device(ip="192.168.1.130", mac="F0:D5:BF:00:00:01", is_self=True)
        first = self.store.record_scan(self.net, [router, me])
        self.assertFalse(any(d.is_new for d in first))
        self.assertEqual({d.alias for d in first}, {"Router", "Este equipo"})

        stranger = Device(ip="192.168.1.50", mac="00:11:22:33:44:55")
        second = self.store.record_scan(self.net, [router, me, stranger])
        new = [d for d in second if d.is_new]
        self.assertEqual([d.ip for d in new], ["192.168.1.50"])
        self.assertFalse(new[0].known)

        third = self.store.record_scan(self.net, [router, me, stranger])
        self.assertFalse(any(d.is_new for d in third))

    def test_rename_and_known_by_ip_or_mac(self):
        self.store.record_scan(self.net, [Device(ip="192.168.1.9", mac="00:11:22:33:44:55")])
        self.assertTrue(self.store.rename(self.net, "192.168.1.9", "Tele del salón"))
        self.assertTrue(self.store.set_known(self.net, "00-11-22-33-44-55", False))
        d = self.store.devices(self.net)[0]
        self.assertEqual(d.display_name, "Tele del salón")
        self.assertFalse(d.known)
        self.assertFalse(self.store.rename(self.net, "10.0.0.1", "x"))

    def test_export_csv(self):
        self.store.record_scan(self.net, [Device(ip="192.168.1.9", mac="00:11:22:33:44:55")])
        out = Path(self.tmp.name) / "e.csv"
        self.assertEqual(self.store.export_csv(self.net, out), 1)
        self.assertIn("192.168.1.9", out.read_text(encoding="utf-8-sig"))


if __name__ == "__main__":
    unittest.main()
