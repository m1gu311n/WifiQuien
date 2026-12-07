"""Tests de la 0.4.0: alertas, detector de intrusos, tráfico, auditoría, routers y control de acceso."""

import os
import sqlite3
import tempfile
import time
import unittest
from datetime import datetime, timedelta

from wifiquien import access, alerts as A, audit, db, intrusion, routers, traffic
from wifiquien.router_check import Check
from wifiquien.scanner import Device

NET = "192.168.1.0/24"
GW = Device("192.168.1.1", "10:00:00:00:00:01", is_gateway=True)
ME = Device("192.168.1.130", "10:00:00:00:00:99", "mi-pc", is_self=True)


def _iso(delta_h: float = 0) -> str:
    return (datetime.now() + timedelta(hours=delta_h)).isoformat(timespec="seconds")


class Base(unittest.TestCase):
    def setUp(self):
        self.store = db.Store(":memory:")
        self.center = A.AlertCenter(self.store)

    def tearDown(self):
        self.store.close()

    def scan(self, devices):
        started = _iso(-0.0003)
        result = self.store.record_scan(NET, devices)
        return result, started


class TestSchema(Base):
    def test_migrates_v4_database(self):
        path = os.path.join(tempfile.mkdtemp(), "old.db")
        old = sqlite3.connect(path)
        old.executescript(db.SCHEMA.split("CREATE TABLE IF NOT EXISTS alerts")[0])
        old.execute("ALTER TABLE devices ADD COLUMN notes TEXT")
        old.commit()
        old.close()
        s = db.Store(path)
        cols = {r["name"] for r in s.conn.execute("PRAGMA table_info(devices)")}
        self.assertTrue({"tags", "trust", "room", "watch"} <= cols)
        self.assertEqual(s.get_setting("schema_version"), str(db.SCHEMA_VERSION))
        s.close()

    def test_trust_and_tags(self):
        self.scan([GW, ME])
        phone = Device("192.168.1.20", "AA:00:00:00:00:20", "pixel")
        self.scan([GW, ME, phone])
        self.store.set_trust(NET, phone.mac, db.TRUST_OWN)
        self.store.set_tags(NET, phone.mac, ["móvil", "ana", "móvil", " "])
        d = self.store.device(NET, phone.mac)
        self.assertEqual(d.trust, "propio")
        self.assertTrue(d.known and d.trusted)
        self.assertEqual(d.tags, ["ana", "móvil"])
        with self.assertRaises(ValueError):
            self.store.set_trust(NET, phone.mac, "administrador")

    def test_ip_change_event(self):
        a = Device("192.168.1.20", "AA:00:00:00:00:20", "tele")
        self.scan([GW, a])
        self.scan([GW, Device("192.168.1.21", "AA:00:00:00:00:20", "tele")])
        evs = self.store.device_events(NET, a.mac)
        self.assertEqual(evs[0].kind, db.IP_CHANGE)
        self.assertIn("192.168.1.20 → 192.168.1.21", evs[0].detail)

    def test_mac_change_event(self):
        self.scan([GW, Device("192.168.1.20", "AA:00:00:00:00:21", "pixel-ana")])
        # 0x02 en el primer byte = MAC privada
        self.scan([GW, Device("192.168.1.20", "32:00:00:00:00:21", "pixel-ana")])
        self.scan([GW, Device("192.168.1.20", "36:00:00:00:00:22", "pixel-ana")])
        kinds = [e.kind for e in self.store.events(NET)]
        self.assertIn(db.MAC_CHANGE, kinds)

    def test_events_filter_and_export(self):
        self.scan([GW])
        self.scan([GW, Device("192.168.1.5", "AA:00:00:00:00:05", "nas")])
        self.store.add_event(NET, db.CONFIG, "Alertas activadas")
        self.assertEqual(len(self.store.events_between(NET, kinds=[db.CONFIG])), 1)
        self.assertEqual(len(self.store.events_between(NET, text="nas")), 1)
        self.assertEqual(self.store.events_between(NET, since=_iso(1)), [])
        path = os.path.join(tempfile.mkdtemp(), "h.csv")
        n = self.store.export_events_csv(self.store.events(NET), path)
        self.assertEqual(n, 2)
        with open(path, encoding="utf-8-sig") as f:
            self.assertIn("Alertas activadas", f.read())


class TestAlerts(Base):
    def test_dedup_and_review(self):
        a = self.center.raise_alert(NET, A.CAT_NEW, A.MEDIUM, "Nuevo", device_key="k1")
        self.assertIsNotNone(a)
        self.assertIsNone(self.center.raise_alert(NET, A.CAT_NEW, A.MEDIUM, "Nuevo", device_key="k1"))
        self.assertEqual(self.center.open_count(NET), 1)
        self.center.mark_reviewed(NET, a.id)
        self.assertEqual(self.center.open_count(NET), 0)
        # revisada pero dentro de la ventana de silencio: sigue sin repetirse
        self.assertIsNone(self.center.raise_alert(NET, A.CAT_NEW, A.MEDIUM, "Nuevo", device_key="k1"))
        # revisada y con la ventana vencida: puede volver a avisar
        self.store.conn.execute("UPDATE alerts SET at=?", (_iso(-48),))
        self.assertIsNotNone(self.center.raise_alert(NET, A.CAT_NEW, A.MEDIUM, "Nuevo", device_key="k1"))

    def test_disabled_category_and_filters(self):
        self.center.set_enabled(A.CAT_GONE, False)
        self.assertIsNone(self.center.raise_alert(NET, A.CAT_GONE, A.INFO, "x"))
        self.center.raise_alert(NET, A.CAT_SECURITY, A.HIGH, "router")
        self.center.raise_alert(NET, A.CAT_UNKNOWN, A.LOW, "otro")
        self.assertEqual(len(self.center.list(NET, min_severity=A.MEDIUM)), 1)
        self.assertEqual(self.center.worst_open(NET), A.HIGH)
        self.assertEqual(self.center.mark_all_reviewed(NET), 2)
        with self.assertRaises(ValueError):
            self.center.raise_alert(NET, A.CAT_NEW, "gravisima", "x")

    def test_notify_defaults(self):
        self.assertTrue(self.center.notifies(A.CAT_NEW))
        self.assertFalse(self.center.notifies(A.CAT_GONE))
        self.center.set_notifies(A.CAT_GONE, True)
        self.assertTrue(self.center.notifies(A.CAT_GONE))


class TestIntrusion(Base):
    def test_new_and_burst(self):
        self.scan([GW, ME])
        news = [Device(f"192.168.1.{i}", f"AA:00:00:00:00:{i:02d}") for i in range(10, 14)]
        res, started = self.scan([GW, ME, *news])
        got = intrusion.analyze(self.store, self.center, NET, res, started)
        cats = [a.category for a in got]
        self.assertEqual(cats.count(A.CAT_NEW), 4)
        self.assertIn(A.CAT_ANOMALY, cats)
        # el siguiente escaneo no repite las alertas
        res2, started2 = self.scan([GW, ME, *news])
        again = intrusion.analyze(self.store, self.center, NET, res2, started2)
        self.assertFalse([a for a in again if a.category == A.CAT_NEW])

    def test_unknown_by_sensitivity(self):
        self.scan([GW, ME])
        stranger = Device("192.168.1.50", "AA:00:00:00:00:50")
        self.scan([GW, ME, stranger])
        res, started = self.scan([GW, ME, stranger])
        low = intrusion.analyze(self.store, self.center, NET, res, started, sensitivity=intrusion.LOW)
        self.assertFalse([a for a in low if a.category == A.CAT_UNKNOWN])
        normal = intrusion.analyze(self.store, self.center, NET, res, started)
        self.assertEqual([a.category for a in normal], [A.CAT_UNKNOWN])
        self.assertIn("todavía no lo has marcado", normal[0].reason)

    def test_habitual_device_gone(self):
        nas = Device("192.168.1.5", "AA:00:00:00:00:05", "nas")
        for _ in range(8):
            self.scan([GW, ME, nas])
        self.store.set_trust(NET, nas.mac, db.TRUST_TRUSTED)
        self.store.conn.execute("UPDATE devices SET last_seen=? WHERE key=?", (_iso(-30), nas.mac))
        res, started = self.scan([GW, ME])
        got = intrusion.analyze(self.store, self.center, NET, res, started)
        self.assertEqual([a.category for a in got], [A.CAT_GONE])

    def test_ip_change_only_on_high(self):
        tv = Device("192.168.1.20", "AA:00:00:00:00:20", "tele")
        self.scan([GW, tv])
        self.store.set_known(NET, tv.mac)
        res, started = self.scan([GW, Device("192.168.1.22", tv.mac, "tele")])
        self.assertFalse(intrusion.analyze(self.store, self.center, NET, res, started))
        got = intrusion.analyze(self.store, self.center, NET, res, started, sensitivity=intrusion.HIGH)
        self.assertEqual(got[0].category, A.CAT_CHANGED)

    def test_security_issues(self):
        from wifiquien.security import Issue

        got = intrusion.record_security_issues(self.center, NET, [Issue("router_cambiado", "MAC distinta", "riesgo")])
        self.assertEqual(got[0].severity, A.HIGH)


class TestTraffic(Base):
    def test_delta_and_wrap(self):
        d = traffic.delta(traffic.Sample(100, 50, 10.0), traffic.Sample(1100, 250, 12.0))
        self.assertEqual((d.rx, d.tx), (1000, 200))
        self.assertAlmostEqual(d.down_bps, 4000)
        wrapped = traffic.delta(traffic.Sample(2 ** 32 - 10, 0, 0.0), traffic.Sample(5, 0, 1.0))
        self.assertEqual(wrapped.rx, 15)
        self.assertIsNone(traffic.delta(traffic.Sample(2 ** 40, 0, 0.0), traffic.Sample(5, 0, 1.0)))
        self.assertIsNone(traffic.delta(None, traffic.Sample(5, 0, 1.0)))

    def test_parsers(self):
        self.assertEqual(traffic.parse_netstat_e("Estadísticas\n\n  Recibidos Enviados\nBytes   2731   2872\n"),
                         (2731, 2872))
        proc = ("Inter-|   Receive  |  Transmit\n face |bytes packets|bytes\n"
                "    lo: 100 1 0 0 0 0 0 0 100 1 0 0 0 0 0 0\n"
                "  wlan0: 5000 9 0 0 0 0 0 0 700 4 0 0 0 0 0 0\n")
        self.assertEqual(traffic.parse_proc_net_dev(proc), (5000, 700))
        self.assertIsNone(traffic.parse_proc_net_dev(proc, "eth0"))
        desc = ("<root><service><serviceType>urn:schemas-upnp-org:service:WANCommonInterfaceConfig:1</serviceType>"
                "<controlURL>/upnp/control/WANCommonIFC1</controlURL></service></root>")
        st, url = traffic.parse_wan_common(desc, "http://192.168.1.1:52869/gatedesc.xml")
        self.assertEqual(url, "http://192.168.1.1:52869/upnp/control/WANCommonIFC1")
        self.assertEqual(traffic.parse_counter("<NewTotalBytesReceived>143</NewTotalBytesReceived>",
                                               "NewTotalBytesReceived"), 143)

    def test_human(self):
        self.assertEqual(traffic.human_bytes(1_500_000), "1,5 MB")
        self.assertEqual(traffic.human_rate(2_500_000), "2,5 Mbit/s")
        self.assertEqual(traffic.human_rate(None), "—")

    def test_store_aggregation(self):
        self.store.record_traffic(NET, traffic.INTERNET, 1000, 100, 60)
        self.store.record_traffic(NET, traffic.INTERNET, 3000, 300, 60)
        self.store.record_traffic(NET, traffic.LOCAL, 7, 7, 60)
        self.assertEqual(self.store.traffic_total(NET, traffic.INTERNET, 24), (4000, 400, 120.0))
        series = self.store.traffic_series(NET, traffic.INTERNET, 24, "hour")
        self.assertEqual(sum(r[1] for r in series), 4000)
        self.assertEqual(len(self.store.traffic_series(NET, traffic.INTERNET, 24 * 30, "day")), 1)
        with self.assertRaises(ValueError):
            self.store.record_traffic(NET, traffic.INTERNET, -1, 0, 60)

    def test_peaks(self):
        self.assertEqual(traffic.peaks([("a", 1), ("b", 5), ("c", 0), ("d", 3)], 2), [("b", 5), ("d", 3)])

    @unittest.skipUnless(os.name == "nt", "solo Windows")
    def test_reads_real_local_counters(self):
        a = traffic.read_local()
        time.sleep(0.2)
        b = traffic.read_local()
        self.assertIsNotNone(a)
        self.assertGreaterEqual(b.rx, a.rx)


class TestAudit(unittest.TestCase):
    def test_scoring_and_states(self):
        checks = [Check("cifrado", "Cifrado", "ok", "WPA2", ""),
                  Check("telnet", "Telnet", "riesgo", "Telnet abierto", "Desactívalo"),
                  Check("wps", "WPS", "manual", "No se ve", "Míralo")]
        r = audit.run(router_checks=checks, wifi_auth="WPA2-Personal", dhcp=("ok", "Un servidor"),
                      dns=[("riesgo", "Te redirigen")])
        self.assertEqual(r.score, 60)            # Telnet (alta, 20) + DNS (alta, 20)
        self.assertEqual(r.grade, "Mejorable")
        self.assertEqual([f.id for f in r.risks], ["telnet", "dns"])
        self.assertEqual([f.id for f in r.unverified], ["wps"])
        self.assertEqual(r.counts()[A.HIGH], 2)
        accepted = audit.run(router_checks=checks, statuses={"telnet": audit.ACCEPTED})
        self.assertEqual(accepted.score, 90)     # aceptado: cuenta la mitad
        resolved = audit.run(router_checks=checks, statuses={"telnet": audit.RESOLVED})
        self.assertEqual(resolved.score, 80)     # sigue detectado: no se puede dar por resuelto
        self.assertIn("sigue detectando", resolved.risks[0].detail)
        done = audit.run(router_checks=checks, manual_done={"wps"})
        self.assertFalse(done.unverified)

    def test_open_wifi_is_critical(self):
        r = audit.run(router_checks=[Check("cifrado", "Cifrado", "riesgo", "Abierta", "")], wifi_auth="Abierta")
        self.assertEqual(r.risks[0].severity, A.CRITICAL)
        self.assertEqual(r.score, 60)

    def test_unknown_devices_not_called_intruders(self):
        class D:
            ip = "192.168.1.9"
        r = audit.run(unknown_devices=[D()])
        self.assertIn("No significa que sean intrusos", r.risks[0].detail)


class TestRouters(unittest.TestCase):
    def test_adapter_selection_and_capabilities(self):
        env = routers.Environment("192.168.1.1", "ZTE", "FXXXX", upnp_info=True, wan_counters=True, reachable=True)
        ad = routers.adapter_for(env)
        self.assertIsInstance(ad, routers.ZteAdapter)
        self.assertEqual(ad.capabilities(), {routers.INFO, routers.STATS, routers.STATUS})
        self.assertFalse(ad.supports(routers.ACCESS))
        with self.assertRaises(routers.NotSupported):
            ad.block("AA:BB:CC:DD:EE:FF")
        self.assertIn("ZTE", ad.guide().steps[2])
        self.assertEqual(type(routers.adapter_for(routers.Environment(manufacturer="Sagemcom"))), routers.RouterAdapter)
        self.assertIsInstance(routers.adapter_for(routers.Environment(model="TP-Link Archer")), routers.TpLinkAdapter)


class FakeAdapter(routers.RouterAdapter):
    """Router de pruebas con control de acceso (solo para tests, nunca en la red real)."""

    def __init__(self):
        super().__init__(routers.Environment("192.168.1.1"))
        self.list = set()

    def capabilities(self):
        return {routers.ACCESS}

    def block(self, mac):
        self.list.add(mac)

    def unblock(self, mac):
        self.list.discard(mac)

    def blocked(self):
        return list(self.list)


class TestAccess(Base):
    def setUp(self):
        super().setUp()
        self.stranger = Device("192.168.1.50", "AA:00:00:00:00:50", "raro")
        self.scan([GW, ME])
        self.scan([GW, ME, self.stranger])
        self.zte = routers.adapter_for(routers.Environment("192.168.1.1", "ZTE"))

    def test_protections(self):
        self.assertIn("protegido", access.precheck(self.store, NET, ME.mac, self.zte).problems[0])
        self.assertIn("router", access.precheck(self.store, NET, GW.ip, self.zte).problems[0])
        self.assertIn("protegido", access.precheck(self.store, NET, self.stranger.mac, self.zte,
                                                  own_macs={"aa-00-00-00-00-50"}).problems[0])
        self.assertTrue(access.precheck(self.store, NET, "192.168.1.250", self.zte).problems)
        with self.assertRaises(ValueError):
            access.request_block(self.store, NET, access.precheck(self.store, NET, ME.mac, self.zte), self.zte, "")

    def test_private_mac_warning(self):
        self.scan([GW, ME, Device("192.168.1.60", "3A:00:00:00:00:60")])
        pc = access.precheck(self.store, NET, "3A:00:00:00:00:60", self.zte)
        self.assertTrue(pc.ok)
        self.assertTrue(any("MAC privada" in w for w in pc.warnings))

    def test_manual_flow_with_verification(self):
        pc = access.precheck(self.store, NET, self.stranger.mac, self.zte)
        self.assertTrue(pc.ok and not pc.automatic)
        self.assertEqual(access.request_block(self.store, NET, pc, self.zte, "No lo conozco"), access.PENDING)
        self.assertTrue(access.precheck(self.store, NET, self.stranger.mac, self.zte).problems)  # ya registrado
        access.confirm_applied(self.store, NET, self.stranger.mac)
        self.store.conn.execute("UPDATE scans SET at=?", (_iso(-1),))
        self.store.conn.execute("UPDATE access_rules SET updated_at=?", (_iso(-0.01),))
        self.scan([GW, ME])
        self.assertEqual(access.verify(self.store, NET), [])                 # un solo escaneo: aún no
        self.scan([GW, ME])
        self.assertEqual(access.verify(self.store, NET)[0][2], access.VERIFIED)
        self.assertFalse(access.request_unblock(self.store, NET, self.stranger.mac, self.zte))
        self.assertEqual(self.store.access_rule(NET, self.stranger.mac)["status"], access.REMOVING)
        access.confirm_removed(self.store, NET, self.stranger.mac)
        self.assertIsNone(self.store.access_rule(NET, self.stranger.mac))
        ops = [r["operation"] for r in self.store.access_log(NET)]
        self.assertEqual(ops, ["desbloquear", "desbloquear", "verificar", "confirmar", "bloquear"])
        kinds = [e.kind for e in self.store.device_events(NET, self.stranger.mac)]
        self.assertIn(db.BLOCK, kinds)
        self.assertIn(db.UNBLOCK, kinds)

    def test_still_seen(self):
        pc = access.precheck(self.store, NET, self.stranger.mac, self.zte)
        access.request_block(self.store, NET, pc, self.zte, "")
        access.confirm_applied(self.store, NET, self.stranger.mac)
        self.store.conn.execute("UPDATE scans SET at=?", (_iso(-1),))
        self.store.conn.execute("UPDATE access_rules SET updated_at=?", (_iso(-0.01),))
        self.scan([GW, ME, self.stranger])
        self.assertEqual(access.verify(self.store, NET)[0][2], access.STILL_SEEN)

    def test_cancel_before_applying(self):
        access.request_block(self.store, NET, access.precheck(self.store, NET, self.stranger.mac, self.zte),
                             self.zte, "")
        self.assertTrue(access.request_unblock(self.store, NET, self.stranger.mac, self.zte))
        self.assertIsNone(self.store.access_rule(NET, self.stranger.mac))

    def test_automatic_adapter(self):
        fake = FakeAdapter()
        pc = access.precheck(self.store, NET, self.stranger.mac, fake)
        self.assertTrue(pc.automatic)
        self.assertEqual(access.request_block(self.store, NET, pc, fake, ""), access.APPLIED)
        self.assertIn(self.stranger.mac, fake.list)
        access.request_unblock(self.store, NET, self.stranger.mac, fake)
        self.assertNotIn(self.stranger.mac, fake.list)

    def test_lists(self):
        access.request_block(self.store, NET, access.precheck(self.store, NET, self.stranger.mac, self.zte),
                             self.zte, "")
        self.assertIn("AA:00:00:00:00:50", access.blocklist_text(self.store, NET))
        self.store.set_trust(NET, ME.mac, db.TRUST_OWN)
        text = access.allowlist_text(self.store.devices(NET))
        self.assertIn(ME.mac, text)
        self.assertIn(GW.mac, text)        # el router siempre cuenta como de confianza
        self.assertNotIn("AA:00:00:00:00:50", text)
        self.assertIsNone(access.normalize_mac("no es una mac"))


if __name__ == "__main__":
    unittest.main()
