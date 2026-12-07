"""Pruebas de la 0.5.0: calidad de la línea, DNS, IP pública, expediente, privacidad, seguridad del wifi, QR,
aparatos (personas, imprescindibles, conflictos, reservas), este equipo, laboratorio, pcap, profesor, MQTT,
secretos e idiomas. Nada de esto toca la red real: todo usa datos simulados o servidores locales."""

import json
import os
import socket
import struct
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta

from wifiquien import (
    alerts as A, audit, db, dns_bench, host_security, i18n, intrusion, isp_report, lab, linequality, monitor, mqtt,
    pcap, privacy, public_ip, qr, reservations, secret, teacher, wifi_quality, wifi_safety,
)
from wifiquien.scanner import Device

NET = "192.168.1.0/24"


class TempStore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.store = db.Store(os.path.join(self.tmp, "t.db"))
        self.center = A.AlertCenter(self.store)

    def tearDown(self):
        self.store.close()


# --------------------------------------------------------------------------- conexión
class TestLineQuality(unittest.TestCase):
    def test_summarize_loss_and_jitter(self):
        q = linequality.summarize([10.0, 20.0, None, 10.0])
        self.assertEqual(q.sent, 4)
        self.assertEqual(q.received, 3)
        self.assertEqual(q.loss_pct, 25.0)
        self.assertEqual(q.jitter_ms, 10.0)        # |20-10|, |10-20| -> 10
        self.assertEqual(linequality.quality_words(q)[0], "riesgo")
        self.assertEqual(linequality.quality_words(linequality.summarize([10, 11, 10, 12]))[0], "ok")
        self.assertEqual(linequality.summarize([None, None]).loss_pct, 100.0)

    def test_bloat_grades(self):
        self.assertEqual(linequality.bloat_grade(2), "A+")
        self.assertEqual(linequality.bloat_grade(45), "B")
        self.assertEqual(linequality.bloat_grade(250), "D")
        self.assertEqual(linequality.bloat_grade(900), "F")
        self.assertEqual(linequality.bloat_grade(None), "?")

    def test_bufferbloat_with_fakes(self):
        state = {"loaded": False}

        def ping(_t, _ms):
            return 80.0 if state["loaded"] else 12.0

        def load(secs):
            state["loaded"] = True
            time.sleep(secs)
            state["loaded"] = False
            return 95.5

        r = linequality.bufferbloat_test(seconds=1.0, ping=ping, load=load)
        self.assertEqual(r.idle_ms, 12.0)
        self.assertEqual(r.loaded_ms, 80.0)
        self.assertEqual(r.increase_ms, 68.0)
        self.assertEqual(r.grade, "C")
        self.assertEqual(r.down_mbps, 95.5)

    def test_monitor_check_counts_loss(self):
        answers = iter([3.0, 20.0, None, 22.0, 21.0])
        orig = monitor.ping_ms
        monitor.ping_ms = lambda ip, timeout_ms=1000: next(answers)
        try:
            st = monitor.check("192.168.1.1", pings=4)
        finally:
            monitor.ping_ms = orig
        self.assertTrue(st.internet_ok)
        self.assertEqual(st.router_ms, 3.0)
        self.assertEqual(st.loss_pct, 25.0)
        self.assertIsNotNone(st.jitter_ms)

    def test_monitor_router_down(self):
        orig = monitor.ping_ms
        monitor.ping_ms = lambda ip, timeout_ms=1000: None
        try:
            st = monitor.check("192.168.1.1")
        finally:
            monitor.ping_ms = orig
        self.assertEqual(st.status, monitor.NO_RED)


class TestDnsBench(unittest.TestCase):
    def test_query_packet(self):
        pkt = dns_bench.build_query("www.example.com", 0x1234)
        self.assertEqual(pkt[:2], b"\x12\x34")
        self.assertIn(b"\x07example\x03com\x00", pkt)
        with self.assertRaises(ValueError):
            dns_bench.build_query("a" * 70 + ".com", 1)

    def test_parse_response(self):
        resp = struct.pack(">HHHHHH", 7, 0x8180, 1, 1, 0, 0)
        self.assertEqual(dns_bench.parse_response(resp, 7), (0, 1))
        with self.assertRaises(ValueError):
            dns_bench.parse_response(resp, 8)

    def test_query_against_local_server(self):
        srv = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        srv.bind(("127.0.0.1", 0))
        port = srv.getsockname()[1]

        def serve():
            data, addr = srv.recvfrom(512)
            qid = data[:2]
            srv.sendto(qid + struct.pack(">HHHHH", 0x8180, 1, 1, 0, 0) + data[12:], addr)

        threading.Thread(target=serve, daemon=True).start()
        real = socket.socket

        class PortSocket(real):
            def sendto(self, data, addr):
                return super().sendto(data, (addr[0], port))

        ms = dns_bench.query_ms("127.0.0.1", "www.example.com", timeout=2, sock_factory=PortSocket)
        srv.close()
        self.assertIsNotNone(ms)

    def test_bench_and_verdict(self):
        fake = {"192.168.1.1": 40.0, "1.1.1.1": 9.0, "8.8.8.8": None, "9.9.9.9": 15.0}
        servers = dns_bench.servers_to_test(["192.168.1.1"], "192.168.1.1")
        self.assertEqual(servers[0], ("192.168.1.1", "Tu router"))
        res = dns_bench.bench(servers, names=["a.com"], rounds=1, query=lambda s, n: fake[s])
        self.assertEqual(res[0].server, "1.1.1.1")
        self.assertIsNone(res[-1].median_ms)
        self.assertIn("Cloudflare", dns_bench.verdict(res))


class TestPublicIp(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(public_ip.parse_trace("fl=1\nip=81.2.3.4\nts=1"), "81.2.3.4")
        self.assertIsNone(public_ip.parse_trace("ip=<script>"))
        self.assertTrue(public_ip.changed("1.1.1.1", "2.2.2.2"))
        self.assertFalse(public_ip.changed(None, "2.2.2.2"))


class TestIspReport(unittest.TestCase):
    def test_summary_and_html(self):
        now = datetime(2026, 12, 1, 12, 0)
        at = lambda d: (now - timedelta(days=d)).isoformat(timespec="seconds")  # noqa: E731
        speeds = [db.SpeedResult(at(1), 300.0, 50.0, 10.0), db.SpeedResult(at(2), 120.0, 40.0, 12.0),
                  db.SpeedResult(at(40), 10.0, 1.0, 99.0)]
        outages = [db.Outage("internet", at(3), (now - timedelta(days=3) + timedelta(minutes=30)).isoformat())]
        lat = [db.LatencySample(at(1), 2.0, 20.0, 0.0, 1.0), db.LatencySample(at(1), 2.0, 40.0, 10.0, 5.0)]
        sm = isp_report.summarize(speeds, outages, lat, 600.0, days=30, now=now)
        self.assertEqual(sm.tests, 2)
        self.assertEqual(sm.down_avg, 210.0)
        self.assertEqual(sm.pct_down, 35.0)
        self.assertEqual(sm.below_half, 1)        # 300 de 600 es justo la mitad: no cuenta
        self.assertEqual(sm.below_80, 2)
        self.assertEqual(sm.outages, 1)
        self.assertEqual(sm.outage_minutes, 30)
        self.assertEqual(sm.loss_avg, 5.0)
        html = isp_report.build(sm, speeds, outages, contracted_down=600, contracted_up=60, isp="Operadora <X>",
                                now=now)
        self.assertIn("Operadora &lt;X&gt;", html)
        self.assertIn("35 % de lo contratado", html)
        self.assertNotIn("99.0", html)          # test fuera del periodo


class TestPrivacy(unittest.TestCase):
    def test_anonymize(self):
        devs = [db.StoredDevice("a", NET, "AA:BB:CC:11:22:33", "192.168.1.5", "pc-de-ana", "Dell", "Portátil Ana",
                                True, "x", "x", auto_type="pc", notes="secreto", owner="Ana"),
                db.StoredDevice("b", NET, "10:00:00:00:00:01", "192.168.1.1", None, "ZTE", "Router", True, "x", "x",
                                is_gateway=True)]
        out = privacy.anonymize_devices(devs)
        self.assertEqual(out[0].mac, "AA:BB:CC:xx:xx:xx")
        self.assertEqual(out[0].display_name, "Ordenador 1")
        self.assertIsNone(out[0].notes)
        self.assertIsNone(out[0].owner)
        self.assertEqual(out[1].display_name, "Router")
        self.assertEqual(devs[0].alias, "Portátil Ana")      # el original no cambia
        from wifiquien import report

        html = report.build(NET, out, private=True)
        self.assertNotIn("Portátil Ana", html)
        self.assertNotIn("11:22:33", html)
        self.assertIn("Modo privacidad", html)


# --------------------------------------------------------------------------- wifi
NETSH_NETWORKS = """
SSID 1 : RedDeCasa
    Tipo de red             : Infraestructura
    Autenticación           : WPA2-Personal
    Cifrado                 : CCMP
    BSSID 1                 : aa:bb:cc:00:00:01
         Señal             : 90%
         Tipo de radio         : 802.11ax
         Canal            : 6
    BSSID 2                 : aa:bb:cc:00:00:02
         Señal             : 40%
         Canal            : 44
SSID 2 : RedDeCasa
    Autenticación           : Abierta
    Cifrado                 : Ninguna
    BSSID 1                 : de:ad:be:ef:00:01
         Señal             : 70%
         Canal            : 1
"""


class TestWifiSafety(unittest.TestCase):
    def status(self, signal=40, bssid="AA:BB:CC:00:00:02"):
        st = wifi_quality.WifiStatus(connected=True, ssid="RedDeCasa", bssid=bssid, signal=signal, channel=44,
                                     auth="WPA2-Personal")
        st.neighbors = [n for n in wifi_quality.parse_netsh_networks(NETSH_NETWORKS) if n.bssid != bssid]
        return st

    def test_parse_bssid_and_auth(self):
        nbs = wifi_quality.parse_netsh_networks(NETSH_NETWORKS)
        self.assertEqual([n.bssid for n in nbs], ["AA:BB:CC:00:00:01", "AA:BB:CC:00:00:02", "DE:AD:BE:EF:00:01"])
        self.assertEqual(nbs[0].auth, "WPA2-Personal")
        self.assertEqual(nbs[2].auth, "Abierta")
        self.assertEqual(nbs[1].channel, 44)

    def test_parse_interfaces_auth(self):
        st = wifi_quality.parse_netsh_interfaces("    SSID                   : Casa\n    BSSID                  : "
                                                 "aa:bb:cc:dd:ee:ff\n    Autenticación          : WPA3-Personal\n")
        self.assertEqual(st.auth, "WPA3-Personal")
        self.assertEqual(st.bssid, "AA:BB:CC:DD:EE:FF")

    def test_nmcli_escaped_bssid(self):
        line = "yes:Casa:6:80:2437 MHz:AA\\:BB\\:CC\\:DD\\:EE\\:FF:WPA2\nno:Vecino:1:30:2412 MHz:11\\:22\\:33\\:44\\:55\\:66:"
        nbs = wifi_quality.parse_nmcli(line)
        self.assertEqual(nbs[0].bssid, "AA:BB:CC:DD:EE:FF")
        self.assertEqual(nbs[0].auth, "WPA2")
        self.assertEqual(nbs[1].auth, "Abierta")

    def test_evil_twin(self):
        st = self.status()
        known = wifi_safety.learn_bssids(st, set())
        self.assertEqual(known, {"AA:BB:CC:00:00:01", "AA:BB:CC:00:00:02"})   # la abierta no se aprende
        warns = wifi_safety.evil_twins(st, known)
        self.assertEqual(len(warns), 1)
        self.assertEqual(warns[0].level, "riesgo")
        self.assertEqual(warns[0].bssid, "DE:AD:BE:EF:00:01")

    def test_new_access_point(self):
        st = self.status()
        st.neighbors = [n for n in st.neighbors if n.auth != "Abierta"]
        warns = wifi_safety.evil_twins(st, {"AA:BB:CC:00:00:02"})
        self.assertEqual([w.level for w in warns], ["ojo"])

    def test_mesh(self):
        info = wifi_safety.mesh_info(self.status(signal=40))
        self.assertIsNotNone(info.better)
        self.assertEqual(info.better.bssid, "AA:BB:CC:00:00:01")
        self.assertIsNone(wifi_safety.mesh_info(self.status(signal=85, bssid="AA:BB:CC:00:00:01")).better)

    def test_password(self):
        self.assertEqual(wifi_safety.check_password("12345678").score, 0)
        self.assertFalse(wifi_safety.check_password("corta").valid_wpa)
        self.assertLessEqual(wifi_safety.check_password("Tr0ub4dor&3").score, 2)
        strong = wifi_safety.check_password("caballo correcto grapa bateria 42")
        self.assertEqual(strong.score, 4)
        self.assertEqual(strong.crack_time, "siglos")

    def test_qr_payload(self):
        self.assertEqual(wifi_safety.wifi_qr_payload("Mi;Red", 'p"a:s,s\\'),
                         'WIFI:T:WPA;S:Mi\\;Red;P:p\\"a\\:s\\,s\\\\;;')
        self.assertEqual(wifi_safety.wifi_qr_payload("Libre", "", "Abierta"), "WIFI:T:nopass;S:Libre;;")
        self.assertIn("H:true", wifi_safety.wifi_qr_payload("Oculta", "12345678", hidden=True))
        with self.assertRaises(ValueError):
            wifi_safety.wifi_qr_payload("Casa", "")


class TestQr(unittest.TestCase):
    def test_reed_solomon_reference(self):
        # ejemplo «HELLO WORLD» 1-M de la norma (thonky.com)
        data = [32, 91, 11, 120, 209, 114, 220, 77, 67, 64, 236, 17, 236, 17, 236, 17]
        self.assertEqual(qr.rs_remainder(data, qr.rs_divisor(10)), [196, 35, 39, 119, 235, 215, 231, 226, 93, 23])

    def test_format_version_and_layout(self):
        self.assertEqual(format(qr.format_bits("L", 4), "015b"), "110011000101111")
        self.assertEqual(format(qr.format_bits("M", 0), "015b"), "101010000010010")
        self.assertEqual(format(qr.version_bits(7), "018b"), "000111110010010100")
        self.assertEqual(qr.alignment_positions(7), [6, 22, 38])
        self.assertEqual([qr.data_codewords(v, "M") for v in (1, 5, 10)], [16, 86, 216])

    def test_encode_structure(self):
        code = qr.encode("WIFI:T:WPA;S:Casa;P:clave segura 123;;")
        n = code.size
        self.assertEqual(n, code.version * 4 + 17)
        for x, y in ((0, 0), (n - 7, 0), (0, n - 7)):        # esquinas de los patrones de posición
            self.assertTrue(code.modules[y][x])
            self.assertTrue(code.modules[y + 6][x + 6])
            self.assertFalse(code.modules[y + 1][x + 1])
        self.assertTrue(code.modules[n - 8][8])               # módulo oscuro fijo
        bits = qr.format_bits("M", code.mask)                 # la información de formato está bien escrita
        self.assertEqual([code.modules[i][8] for i in range(6)], [(bits >> i) & 1 == 1 for i in range(6)])
        self.assertEqual([code.modules[8][n - 1 - i] for i in range(8)], [(bits >> i) & 1 == 1 for i in range(8)])
        self.assertIn("<svg", qr.to_svg(code))
        with self.assertRaises(ValueError):
            qr.encode("x" * 400)


# --------------------------------------------------------------------------- aparatos
class TestDevices050(TempStore):
    def scan(self, devices, shift_h=0):
        out = self.store.record_scan(NET, devices)
        if shift_h:
            for tbl, col in (("scans", "at"),):
                self.store.conn.execute(f"UPDATE {tbl} SET {col}=datetime({col}, '-{shift_h} hours')")
            self.store.conn.commit()
        return out

    def test_owner_critical_and_people(self):
        gw = Device("192.168.1.1", "10:00:00:00:00:01", is_gateway=True)
        phone = Device("192.168.1.20", "F0:18:98:00:00:20", "iphone")
        cam = Device("192.168.1.60", "C0:56:27:00:00:60", "camara")
        self.scan([gw, phone, cam])
        self.assertTrue(self.store.set_owner(NET, phone.mac, "  Ana   García "))
        self.assertTrue(self.store.set_critical(NET, cam.mac, True))
        self.store.set_owner(NET, cam.mac, "Casa")
        d = self.store.device(NET, phone.mac)
        self.assertEqual(d.owner, "Ana García")
        self.assertEqual(self.store.owners(NET), ["Ana García", "Casa"])
        self.scan([gw, cam])
        people = dict((n, h) for n, h, _ in self.store.people(NET))
        self.assertEqual(people, {"Ana García": False, "Casa": True})
        # la cámara imprescindible falta en un escaneo: todavía no avisa; en dos, sí
        self.scan([gw])
        self.assertEqual(intrusion.critical_missing(self.store, self.center, NET, []), [])
        self.scan([gw])
        raised = intrusion.critical_missing(self.store, self.center, NET, [])
        self.assertEqual(len(raised), 1)
        self.assertEqual(raised[0].category, A.CAT_GONE)
        self.assertEqual(intrusion.critical_missing(self.store, self.center, NET, []), [])   # sin repetir

    def test_ip_conflicts(self):
        seq = {"192.168.1.50": [("t1", "AA"), ("t2", "BB"), ("t3", "AA"), ("t4", "BB")],
               "192.168.1.51": [("t1", "CC"), ("t2", "DD")]}
        self.assertEqual(intrusion.ip_conflicts(seq), [("192.168.1.50", ["AA", "BB"])])
        devs = [Device("192.168.1.9", "AA:00:00:00:00:01"), Device("192.168.1.9", "AA:00:00:00:00:02")]
        self.assertEqual(intrusion.duplicate_ips(devs)[0][0], "192.168.1.9")
        for mac in ("AA:00:00:00:00:01", "AA:00:00:00:00:02", "AA:00:00:00:00:01", "AA:00:00:00:00:02"):
            raised = intrusion.record_ip_conflicts(self.store, self.center, NET, [Device("192.168.1.9", mac)])
        self.assertEqual(self.center.open_count(NET), 1)
        self.assertIn("Posible conflicto", self.center.list(NET)[0].title)

    def test_reservations(self):
        devs = [db.StoredDevice("p", NET, "00:1B:A9:00:00:30", "192.168.1.30", "IMPRESORA", "Brother", None, True,
                                "x", "x", auto_type="impresora"),
                db.StoredDevice("m", NET, "DA:A1:19:00:00:90", "192.168.1.90", None, "?", None, True, "x", "x",
                                auto_type="movil", critical=True),
                db.StoredDevice("t", NET, "AA:BB:CC:00:00:01", "192.168.1.7", None, "?", None, True, "x", "x",
                                auto_type="movil")]
        items = reservations.suggest(devs)
        self.assertEqual([r.ip for r in items], ["192.168.1.30", "192.168.1.90"])
        self.assertTrue(items[1].warning)          # MAC privada
        self.assertIn("192.168.1.30", reservations.as_text(items))
        self.assertIn("TP-Link", reservations.steps("http://192.168.1.1/", "TP-Link")[1])

    def test_migrates_v5(self):
        path = os.path.join(self.tmp, "old.db")
        s = db.Store(path)
        s.conn.execute("CREATE TABLE IF NOT EXISTS dummy(x)")
        s.close()
        conn = __import__("sqlite3").connect(path)
        conn.execute("ALTER TABLE devices DROP COLUMN owner")
        conn.execute("ALTER TABLE devices DROP COLUMN critical")
        conn.execute("ALTER TABLE latency DROP COLUMN loss_pct")
        conn.commit()
        conn.close()
        s = db.Store(path)
        s.record_latency(NET, 1.0, 2.0, loss_pct=25.0, jitter_ms=3.0)
        self.assertEqual(s.latency(NET, 1)[0].loss_pct, 25.0)
        s.close()


# --------------------------------------------------------------------------- este equipo
NETSH_FW_ES = """
Configuración de Perfil de dominio:
----------------------------------------------------------------------
Estado                                ACTIVAR

Configuración de Perfil privado:
----------------------------------------------------------------------
Estado                                ACTIVAR

Configuración de Perfil público:
----------------------------------------------------------------------
Estado                                DESACTIVAR
Aceptar.
"""
NETSTAT = """
Conexiones activas

  Proto  Dirección local          Dirección remota        Estado           PID
  TCP    0.0.0.0:135            0.0.0.0:0              ESCUCHANDO       1100
  TCP    0.0.0.0:3389           0.0.0.0:0              ESCUCHANDO       1200
  TCP    127.0.0.1:6379         0.0.0.0:0              ESCUCHANDO       1300
  TCP    192.168.1.130:52000    20.1.2.3:443           ESTABLECIDO      1400
  TCP    [::]:445               [::]:0                 LISTENING        4
"""
NET_SHARE = """
Nombre       Recurso                         Descripción

-------------------------------------------------------------------------------
C$           C:\\                             Recurso predeterminado
IPC$                                         IPC remota
Fotos        C:\\Users\\ana\\Fotos
Música       D:\\Musica
             con descripción larga
Se ha completado el comando correctamente.
"""


class TestHostSecurity(unittest.TestCase):
    def test_parsers(self):
        self.assertEqual(host_security.parse_firewall(NETSH_FW_ES),
                         {"Dominio": True, "Privado": True, "Público": False})
        ls = host_security.parse_netstat(NETSTAT)
        self.assertEqual([(x.port, x.everywhere) for x in ls], [(135, True), (3389, True), (6379, False), (445, True)])
        self.assertTrue(ls[2].loopback)
        self.assertEqual(host_security.parse_net_share(NET_SHARE), ["Fotos", "Música"])
        self.assertEqual(host_security.parse_tasklist('"svchost.exe","1100","Services","0","10.000 KB"'),
                         {1100: "svchost.exe"})
        self.assertEqual(host_security.parse_ufw("Status: active\n"), {"ufw": True})
        ss = host_security.parse_ss('LISTEN 0 4096 0.0.0.0:22 0.0.0.0:* users:(("sshd",pid=1,fd=3))\n'
                                    "LISTEN 0 10 127.0.0.1:631 0.0.0.0:*\n")
        self.assertEqual([(x.port, x.process) for x in ss], [(22, "sshd"), (631, None)])

    def test_findings_feed_audit(self):
        rep = host_security.HostReport(firewall={"Dominio": True, "Público": False},
                                       listeners=host_security.parse_netstat(NETSTAT), shares=["Fotos"],
                                       smb_devices=[("192.168.1.40", "NAS")])
        found = host_security.findings(rep)
        ids = {f.id for f in found}
        self.assertIn("host:firewall", ids)
        self.assertIn("host:port:3389", ids)
        self.assertNotIn("host:port:6379", ids)          # solo en este equipo
        self.assertNotIn("host:port:135", ids)           # normal en Windows
        self.assertIn("host:shares", ids)
        res = audit.run(extra=found)
        self.assertLess(res.score, 100)
        self.assertTrue(any(f.area == "Este equipo" for f in res.risks))

    def test_smb_scan(self):
        devs = [Device("192.168.1.2", "A"), Device("192.168.1.3", "B", is_self=True)]
        for d in devs:
            d.display_name = d.ip
        found = host_security.smb_scan(devs, probe=lambda ip: ip.endswith(".2"))
        self.assertEqual(found, [("192.168.1.2", "192.168.1.2")])


# --------------------------------------------------------------------------- clase
class TestLab(TempStore):
    def test_script_produces_alerts(self):
        self.assertEqual(len(lab.devices_for_step(0)), 8)
        self.assertTrue(any(d.vendor == "VMware" for d in lab.devices_for_step(1)))
        self.assertFalse(any(d.hostname == "camara-entrada" for d in lab.devices_for_step(4)))
        self.assertEqual(len(lab.devices_for_step(5)), 8 + 1 + 1 + 3 - 1)
        net = str(lab.NETWORK)
        raised = []
        for step in range(3):
            local, found, _ = lab.scan_step(step)
            devs = self.store.record_scan(net, found)
            raised += intrusion.analyze(self.store, self.center, net, devs, datetime.now().isoformat(), "normal")
        titles = " ".join(a.title for a in raised)
        self.assertIn("Nuevo", titles)
        self.assertEqual(local.ip, lab.SELF_IP)


def _eth_ipv4_udp(src_ip, dst_ip, sport, dport, payload):
    udp = struct.pack(">HHHH", sport, dport, 8 + len(payload), 0) + payload
    ip = struct.pack(">BBHHHBBH4s4s", 0x45, 0, 20 + len(udp), 1, 0, 64, 17, 0,
                     socket.inet_aton(src_ip), socket.inet_aton(dst_ip)) + udp
    return bytes.fromhex("ffffffffffff" "aabbcc000001" "0800") + ip


def _eth_tcp_syn(src_ip, dst_ip, sport, dport):
    tcp = struct.pack(">HHIIHHHH", sport, dport, 1000, 0, (5 << 12) | 0x02, 64240, 0, 0)
    ip = struct.pack(">BBHHHBBH4s4s", 0x45, 0, 20 + len(tcp), 1, 0, 128, 6, 0,
                     socket.inet_aton(src_ip), socket.inet_aton(dst_ip)) + tcp
    return bytes.fromhex("aabbcc000002" "aabbcc000001" "0800") + ip


def _arp_request():
    arp = struct.pack(">HHBBH6s4s6s4s", 1, 0x0800, 6, 4, 1, bytes.fromhex("aabbcc000001"),
                      socket.inet_aton("192.168.1.130"), bytes(6), socket.inet_aton("192.168.1.1"))
    return bytes.fromhex("ffffffffffff" "aabbcc000001" "0806") + arp


FRAMES = [
    _eth_ipv4_udp("192.168.1.130", "192.168.1.1", 53000, 53, dns_bench.build_query("www.ejemplo.es", 0x99)),
    _eth_tcp_syn("192.168.1.130", "93.184.216.34", 51000, 443),
    _arp_request(),
]


class TestPcap(unittest.TestCase):
    def test_pcap(self):
        data = struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 1)
        for i, f in enumerate(FRAMES):
            data += struct.pack("<IIII", 1700000000 + i, 500, len(f), len(f)) + f
        cap = pcap.read_bytes(data)
        self.assertEqual(len(cap.packets), 3)
        dns, syn, arp = cap.packets
        self.assertEqual(dns.protocol, "DNS")
        self.assertIn("www.ejemplo.es", dns.summary)
        self.assertEqual(syn.protocol, "HTTPS")
        self.assertTrue(any("SYN" in line for layer in syn.layers for line in layer.lines))
        self.assertEqual(arp.protocol, "ARP")
        self.assertIn("¿Quién tiene 192.168.1.1?", arp.summary)
        self.assertEqual(cap.packets[1].time, 1.0)
        self.assertEqual(cap.stats()["packets"], 3)

    def test_pcapng(self):
        def block(btype, body):
            pad = body + bytes((-len(body)) % 4)
            n = 12 + len(pad)
            return struct.pack("<II", btype, n) + pad + struct.pack("<I", n)

        shb = block(0x0A0D0D0A, struct.pack("<IHHq", 0x1A2B3C4D, 1, 0, -1))
        idb = block(1, struct.pack("<HHI", 1, 0, 65535))
        epbs = b"".join(block(6, struct.pack("<IIIII", 0, 0, 1_000_000 * i, len(f), len(f)) + f)
                        for i, f in enumerate(FRAMES))
        cap = pcap.read_bytes(shb + idb + epbs)
        self.assertEqual([p.protocol for p in cap.packets], ["DNS", "HTTPS", "ARP"])
        self.assertEqual(cap.packets[2].time, 2.0)

    def test_bad_file(self):
        with self.assertRaises(pcap.PcapError):
            pcap.read_bytes(b"hola, esto no es una captura")


class TestTeacher(unittest.TestCase):
    def test_roundtrip(self):
        from wifiquien import practice

        steps = practice.steps()
        tmp = tempfile.mkdtemp()
        paths = []
        for name, oks in (("Ana", [True, True, False]), ("Luis", [False, True, None])):
            results = [practice.Result(st, "resp", "esperada", ok) for st, ok in zip(steps, oks)]
            payload = teacher.export_results(results, name, "1º SMR")
            p = os.path.join(tmp, f"{name}.json")
            teacher.save(payload, p)
            paths.append(p)
        # un archivo tocado a mano
        with open(paths[1], encoding="utf-8") as f:
            data = json.load(f)
        data["score"] = [3, 3]
        with open(paths[1], "w", encoding="utf-8") as f:
            json.dump(data, f)
        bad = os.path.join(tmp, "otro.json")
        with open(bad, "w", encoding="utf-8") as f:
            f.write('{"a": 1}')
        subs, errors = teacher.load_many(paths + [bad])
        self.assertEqual(len(subs), 2)
        self.assertEqual(len(errors), 1)
        ana = next(s for s in subs if s.student == "Ana")
        self.assertEqual((ana.ok, ana.total, ana.grade10, ana.intact), (2, 3, 6.7, True))
        self.assertFalse(next(s for s in subs if s.student == "Luis").intact)
        stats = teacher.question_stats(subs)
        self.assertEqual(stats[0][0], steps[2].id)      # la más fallada primero (0 de 1)
        out = os.path.join(tmp, "notas.csv")
        teacher.export_csv(subs, out, [st.id for st in steps[:3]])
        with open(out, encoding="utf-8-sig") as f:
            text = f.read()
        self.assertIn("Ana;1º SMR", text)
        self.assertIn("6,7", text)


# --------------------------------------------------------------------------- MQTT y secretos
class FakeBroker(threading.Thread):
    def __init__(self, rc=0):
        super().__init__(daemon=True)
        self.srv = socket.socket()
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(1)
        self.port = self.srv.getsockname()[1]
        self.rc = rc
        self.packets = []

    def run(self):
        conn, _ = self.srv.accept()
        conn.settimeout(3)
        buf = b""
        try:
            while True:
                chunk = conn.recv(4096)
                if not chunk:
                    break
                buf += chunk
                while len(buf) >= 2:
                    mult, length, i = 1, 0, 1
                    while True:
                        b = buf[i]
                        length += (b & 0x7F) * mult
                        mult *= 128
                        i += 1
                        if not b & 0x80:
                            break
                    if len(buf) < i + length:
                        break
                    pkt, buf = buf[:i + length], buf[i + length:]
                    self.packets.append(pkt)
                    if pkt[0] == 0x10:
                        conn.sendall(bytes([0x20, 2, 0, self.rc]))
                    if pkt[0] == 0xE0:
                        return
        except OSError:
            pass
        finally:
            conn.close()
            self.srv.close()


class TestMqtt(unittest.TestCase):
    def test_packets(self):
        p = mqtt.connect_packet("wifiquien", "user", "pass")
        self.assertEqual(p[0], 0x10)
        self.assertIn(b"MQTT", p)
        self.assertEqual(p[p.index(b"MQTT") + 5], 0x80 | 0x40 | 0x02)
        self.assertEqual(mqtt._remaining_length(321), bytes([0xC1, 0x02]))
        pub = mqtt.publish_packet("a/b", "hola", retain=True)
        self.assertEqual(pub[0], 0x31)
        self.assertTrue(pub.endswith(b"hola"))

    def test_publish_to_fake_broker(self):
        broker = FakeBroker()
        broker.start()
        devs = [db.StoredDevice("k", NET, "AA:BB:CC:00:00:01", "192.168.1.9", None, "Acme", "Tele", False, "x", "x")]
        people = [("Ana García", True, []), ("Luis", False, [])]
        msgs = mqtt.messages(NET, 7, devs, people, discovery=True, people_enabled=True)
        topics = [m[0] for m in msgs]
        self.assertIn("wifiquien/192_168_1_0_24/persona/ana_garcia", topics)
        self.assertIn("homeassistant/device_tracker/wifiquien_192_168_1_0_24_luis/config", topics)
        n = mqtt.publish_all(mqtt.Settings("127.0.0.1", broker.port), msgs)
        broker.join(3)
        self.assertEqual(n, len(msgs))
        kinds = [p[0] & 0xF0 for p in broker.packets]
        self.assertEqual(kinds[0], 0x10)
        self.assertEqual(kinds.count(0x30), len(msgs))
        self.assertEqual(kinds[-1], 0xE0)
        self.assertTrue(any(b'"not_home"' in p or b"not_home" in p for p in broker.packets))

    def test_people_not_published_when_disabled(self):
        msgs = mqtt.messages(NET, 3, [], [("Ana", True, [])], people_enabled=False)
        self.assertFalse(any("persona" in m[0] for m in msgs))

    def test_bad_credentials(self):
        broker = FakeBroker(rc=4)
        broker.start()
        with self.assertRaises(mqtt.MqttError) as ctx:
            mqtt.test_connection(mqtt.Settings("127.0.0.1", broker.port, "u", "mal"))
        self.assertIn("contraseña", str(ctx.exception))


@unittest.skipUnless(sys.platform.startswith("win"), "DPAPI solo existe en Windows")
class TestSecret(unittest.TestCase):
    def test_roundtrip(self):
        token = secret.protect("contraseña del bróker")
        self.assertTrue(token.startswith("dpapi:"))
        self.assertNotIn("contraseña", token)
        self.assertEqual(secret.unprotect(token), "contraseña del bróker")


class TestLanguages(unittest.TestCase):
    def tearDown(self):
        i18n.set_language("es")

    def test_catalogs(self):
        codes = [c for c, _n, _cov in i18n.LANGUAGES]
        self.assertEqual(codes, ["es", "en", "ca", "gl", "eu", "pt"])
        i18n.set_language("eu")
        self.assertEqual(i18n.t("Ajustes"), "Ezarpenak")
        self.assertEqual(i18n.t("Texto sin traducir"), "Texto sin traducir")   # cae al español
        i18n.set_language("pt-BR")
        self.assertEqual(i18n.language(), "pt")
        self.assertEqual(i18n.t("Escanear ahora"), "Analisar agora")
        i18n.set_language("xx")
        self.assertEqual(i18n.language(), "es")


if __name__ == "__main__":
    unittest.main()


class TestMacExperimental(unittest.TestCase):
    """macOS no se ha probado en un Mac real: al menos se comprueba que se entienden sus órdenes."""

    def test_ifconfig(self):
        from wifiquien import net

        text = ("lo0: flags=8049<UP,LOOPBACK> mtu 16384\n\tinet 127.0.0.1 netmask 0xff000000\n"
                "en0: flags=8863<UP,BROADCAST> mtu 1500\n\tether a4:83:e7:1:2:3\n"
                "\tinet 192.168.1.34 netmask 0xffffff00 broadcast 192.168.1.255\n")
        ifs = net.parse_ifconfig(text)
        self.assertEqual([(i.ip, i.prefix, i.mac, i.name) for i in ifs][1],
                         ("192.168.1.34", 24, "A4:83:E7:01:02:03", "en0"))

    def test_arp_bsd(self):
        from wifiquien import scanner

        text = ("? (192.168.1.1) at a4:2b:b0:11:22:1 on en0 ifscope [ethernet]\n"
                "? (192.168.1.255) at ff:ff:ff:ff:ff:ff on en0 ifscope [ethernet]\n"
                "? (192.168.1.40) at (incomplete) on en0 ifscope [ethernet]\n")
        self.assertEqual(scanner.parse_arp_bsd(text), {"192.168.1.1": "A4:2B:B0:11:22:01"})

    def test_host_parsers(self):
        self.assertEqual(host_security.parse_socketfilterfw("Firewall is enabled. (State = 1)"), {"macOS": True})
        lsof = ("COMMAND PID USER FD TYPE DEVICE SIZE/OFF NODE NAME\n"
                "rapportd 512 ana 4u IPv4 0x1 0t0 TCP *:49152 (LISTEN)\n"
                "postgres 90 ana 7u IPv4 0x2 0t0 TCP 127.0.0.1:5432 (LISTEN)\n")
        ls = host_security.parse_lsof(lsof)
        self.assertEqual([(x.port, x.everywhere, x.process) for x in ls],
                         [(49152, True, "rapportd"), (5432, False, "postgres")])
