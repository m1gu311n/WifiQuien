"""Tests de la 0.6.0: analítica, rendimiento, aparatos, anomalías, diagnóstico, informes, control con ámbitos,
horarios, WifiQuién Gateway (con el backend de SIMULACIÓN, solo en localhost) y ediciones.

Todos los datos de estas pruebas son simulados y nunca tocan la red real.
"""

import json
import tempfile
import threading
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

from wifiquien import (access, alerts as A, analytics as AN, anomaly, db, device_intel, diagnostics, editions,
                       gateway_client, netreport, performance, routers, schedules)
from wifiquien.scanner import Device
from wifiquien_gateway import backends, timewin
from wifiquien_gateway.server import Gateway, serve
from wifiquien_gateway.state import State

NET = "192.168.50.0/24"
GW = Device("192.168.50.1", "10:00:00:00:00:01", is_gateway=True)
ME = Device("192.168.50.130", "10:00:00:00:00:99", "mi-pc", is_self=True)
PHONE = Device("192.168.50.20", "AA:00:00:00:00:20", "android-abc123")


def ago(**kw) -> str:
    return (datetime.now() - timedelta(**kw)).isoformat(timespec="seconds")


class Base(unittest.TestCase):
    def setUp(self):
        self.store = db.Store(":memory:")
        self.center = A.AlertCenter(self.store)

    def tearDown(self):
        self.store.close()


# ---------------------------------------------------------------- analítica
class TestAnalytics(Base):
    def test_measurement_validation(self):
        with self.assertRaises(ValueError):
            AN.Measurement("x", 1, "ms", AN.SRC_PING, "p", kind="inventado")
        with self.assertRaises(ValueError):
            AN.Measurement("x", 1, "ms", AN.SRC_PING, "p", reliability=1.5)
        self.assertIsNone(AN.unavailable("x", "ms", "sin fuente").value)

    def test_engine_record_and_summary(self):
        eng = AN.Engine(self.store, NET)
        state = SimpleNamespace(router_ok=True, internet_ok=True, router_ms=3.0, internet_ms=20.0, loss_pct=0.0,
                                jitter_ms=1.2)
        n = eng.collect([AN.LatencyProvider(state)])
        self.assertEqual(n, 6)
        s = eng.summary("latencia_internet")
        self.assertEqual((s.n, s.avg, s.kind), (1, 20.0, AN.CALCULATED))
        # lo no disponible nunca se guarda
        self.assertEqual(eng.record([AN.unavailable("trafico_app", "B", "sin datos")]), 0)

    def test_scan_and_traffic_providers(self):
        eng = AN.Engine(self.store, NET)
        devs = [SimpleNamespace(known=False, trusted=False, key="a"), SimpleNamespace(known=True, trusted=False, key="b")]
        eng.collect([AN.ScanProvider(devs)])
        self.assertEqual(eng.summary("desconocidos").avg, 1)
        self.assertEqual(len(eng.series("presente", device_key="a")), 1)
        delta = SimpleNamespace(down_bps=8e6, up_bps=1e6)
        eng.collect([AN.TrafficDeltaProvider("internet", delta)])
        self.assertEqual(eng.summary("bajada_internet").avg, 8e6)

    def test_bucketed_and_retention(self):
        eng = AN.Engine(self.store, NET)
        old = datetime.now() - timedelta(days=20)
        rows = [AN.Measurement("latencia_internet", v, "ms", AN.SRC_PING, "p",
                               at=(old + timedelta(minutes=i)).isoformat(timespec="seconds")) for i, v in
                enumerate([10, 20, 30])]
        eng.record(rows)
        eng.record([AN.Measurement("latencia_internet", 50, "ms", AN.SRC_PING, "p")])
        self.assertEqual(len(eng.bucketed("latencia_internet", 24 * 30, 60)), 2)
        out = self.store.apply_retention(raw_days=14)
        self.assertEqual(out["agregadas"], 3)
        hourly = self.store.hourly(NET, "latencia_internet", "2000")
        self.assertEqual((hourly[0]["n"], hourly[0]["total"]), (3, 60))
        self.assertEqual(len(eng.series("latencia_internet", 24 * 30)), 1)


# ---------------------------------------------------------------- rendimiento
def sample(at, r=2.0, i=20.0, loss=0.0, jit=1.0):
    return db.LatencySample(at, r, i, loss, jit)


class TestPerformance(unittest.TestCase):
    def test_targets(self):
        self.assertEqual(performance.parse_targets("1.1.1.1, example.com;8.8.8.8"),
                         ["1.1.1.1", "example.com", "8.8.8.8"])
        with self.assertRaises(ValueError):
            performance.parse_targets("mal destino!")

    def test_probe_with_fakes(self):
        res = performance.probe("192.168.50.1", ["9.9.9.9"], ["1.1.1.1"], ping=lambda h, t: 5.0,
                                dns_query=lambda s, n: None, samples=3)
        kinds = {m.metric: m.kind for m in res.measurements}
        self.assertEqual(kinds["latencia_router"], AN.CALCULATED)
        self.assertEqual(kinds["dns_ms"], AN.UNAVAILABLE)
        self.assertIn("no contesta", res.lines[-1])

    def test_analyze_local_vs_isp(self):
        base = datetime(2026, 12, 1, 10, 0)
        s = [sample((base + timedelta(minutes=k)).isoformat()) for k in range(60)]
        s[10] = sample(s[10].at, r=None, i=None)                 # microcorte local
        for k in (30, 31, 32):
            s[k] = sample(s[k].at, r=2.0, i=None)                # caída del proveedor (router OK)
        rep = performance.analyze(s)
        kinds = {(e.kind, e.scope) for e in rep.events}
        self.assertIn(("microcorte", "local"), kinds)
        self.assertIn(("caida", "proveedor"), kinds)
        self.assertEqual(rep.availability_internet, round(100 * 56 / 60, 2))
        self.assertEqual(performance.analyze([]).verdict[0], "info")

    def test_high_latency_attribution(self):
        base = datetime(2026, 12, 1, 10, 0)
        s = [sample((base + timedelta(minutes=k)).isoformat(), r=40, i=180) for k in range(5)]
        ev = [e for e in performance.analyze(s).events if e.kind == "latencia_alta"]
        self.assertEqual(ev[0].scope, "local")


# ---------------------------------------------------------------- aparatos
class TestDeviceIntel(Base):
    def _timeline(self):
        base = datetime(2026, 12, 1, 0, 0)
        tl = []
        for k in range(48):                                   # cada 30 min durante un día
            at = (base + timedelta(minutes=30 * k)).isoformat(timespec="seconds")
            keys = {"fijo"} | ({"movil"} if 18 <= (base + timedelta(minutes=30 * k)).hour < 22 else set())
            tl.append((at, keys))
        return tl

    def test_sessions_and_profile(self):
        tl = self._timeline()
        p = device_intel.profile("movil", tl)
        self.assertEqual(len(p.sessions), 1)
        self.assertEqual(p.scans_seen, 8)
        self.assertEqual(p.usual_hours, [18, 19, 20, 21])
        self.assertAlmostEqual(p.connected_minutes, 210.0)
        fijo = device_intel.profile("fijo", tl)
        self.assertIn("Siempre conectado", fijo.pattern_text)

    def test_unusual_hour(self):
        p = device_intel.profile("movil", self._timeline() * 3)
        self.assertIsNone(device_intel.unusual_now(p, datetime(2026, 12, 2, 19, 0)))
        dev = device_intel.unusual_now(p, datetime(2026, 12, 2, 4, 0))
        self.assertIsNotNone(dev)

    def test_timeline_from_store(self):
        self.store.record_scan(NET, [GW, ME])
        self.store.record_scan(NET, [GW, ME, PHONE])
        tl = device_intel.scan_timeline(self.store, NET)
        self.assertEqual(len(tl), 2)
        self.assertEqual(len(tl[1][1]), 3)

    def test_os_only_with_evidence(self):
        self.assertEqual(device_intel.estimate_os(SimpleNamespace(hostname=None, open_ports=None, vendor=None,
                                                                  mac="12:00:00:00:00:01")).name, "Desconocido")
        g = device_intel.estimate_os(SimpleNamespace(hostname="DESKTOP-AB12CD3", open_ports=[445], vendor="Intel",
                                                     mac="00:11:22:33:44:55"))
        self.assertEqual(g.name, "Windows")
        self.assertEqual(len(g.evidence), 2)
        self.assertGreater(g.confidence, 0.7)
        a = device_intel.estimate_os(SimpleNamespace(hostname="", open_ports=[], vendor="Apple, Inc.", mac=None))
        self.assertEqual(a.name, "Apple (iOS o macOS)")


# ---------------------------------------------------------------- anomalías
class TestAnomaly(Base):
    def test_robust_z_needs_baseline(self):
        self.assertIsNone(anomaly.robust_z(10, [1, 2, 3]))
        z, med, _ = anomaly.robust_z(100, [20 + (i % 5) for i in range(40)])
        self.assertEqual(med, 22)
        self.assertGreater(z, 10)

    def test_latency_spike_and_no_attack_wording(self):
        eng = AN.Engine(self.store, NET)
        base = datetime.now() - timedelta(hours=2)
        vals = [20 + (i % 4) for i in range(40)] + [200, 210, 190]
        eng.record([AN.Measurement("latencia_internet", v, "ms", AN.SRC_PING, "p",
                                   at=(base + timedelta(minutes=i)).isoformat(timespec="seconds"))
                    for i, v in enumerate(vals)])
        found = anomaly.check_latency(eng)
        self.assertEqual(len(found), 1)
        a = found[0]
        self.assertGreaterEqual(len(a.explanations), 2)
        self.assertNotIn("ataque", (a.title + a.reason).lower())
        self.assertTrue(self.store.add_anomaly(NET, a))
        self.assertFalse(self.store.add_anomaly(NET, a))          # sin duplicados
        row = self.store.anomalies(NET)[0]
        self.assertEqual(json.loads(row["evidence"])["valor_actual"], "200.0 ms")

    def test_no_anomaly_without_history(self):
        self.assertEqual(anomaly.check_latency(AN.Engine(self.store, NET)), [])
        self.assertIsNone(anomaly.check_device_count(AN.Engine(self.store, NET), 50))

    def test_new_devices_at_night(self):
        d = SimpleNamespace(known=False, trusted=False, display_name="x", ip="1", mac="m", key="k")
        self.assertEqual(len(anomaly.check_new_devices([d], datetime(2026, 1, 1, 3, 0))), 1)
        self.assertEqual(anomaly.check_new_devices([d], datetime(2026, 1, 1, 15, 0)), [])
        self.assertEqual(len(anomaly.check_new_devices([d] * 5, datetime(2026, 1, 1, 15, 0))), 1)


# ---------------------------------------------------------------- diagnóstico
class TestDiagnostics(unittest.TestCase):
    def test_facts_and_hypotheses(self):
        base = datetime(2026, 12, 1, 10, 0)
        s = [sample((base + timedelta(minutes=k)).isoformat(), r=35, i=60) for k in range(30)]
        for k in (5, 15):
            s[k] = sample(s[k].at, r=None, i=None)
        perf = performance.analyze(s)
        wifi = SimpleNamespace(signal=30)
        d = diagnostics.diagnose(perf, wifi)
        self.assertTrue(any("Señal wifi" in f.text for f in d.facts))
        self.assertEqual(d.hypotheses[0].title, "El problema está en el wifi de este equipo")
        self.assertEqual(d.bottleneck, "equipo_wifi")
        self.assertIn("hipótesis", d.summary)

    def test_empty(self):
        d = diagnostics.diagnose()
        self.assertEqual((d.facts, d.hypotheses, d.bottleneck), ([], [], None))


# ---------------------------------------------------------------- informes
class TestReports(Base):
    def test_period_and_due(self):
        now = datetime(2026, 12, 7, 12, 0)
        since, until = netreport.period_range("semanal", now)
        self.assertEqual(since, "2026-11-30T12:00:00")
        with self.assertRaises(ValueError):
            netreport.period_range("personalizado", now, now, now)
        self.assertTrue(netreport.due(self.store, NET, "diario"))
        self.store.record_report(NET, "diario", since, until, None)
        self.assertFalse(netreport.due(self.store, NET, "diario"))

    def test_generate_html_csv(self):
        self.store.record_scan(NET, [GW, ME, PHONE])
        self.store.add_latency(NET, 2.0, 25.0, 0.0, 1.0) if hasattr(self.store, "add_latency") else None
        folder = Path(tempfile.mkdtemp())
        paths = netreport.generate(self.store, self.center, NET, "diario", folder, pdf=False)
        html_text = paths[0].read_text(encoding="utf-8")
        self.assertIn("Informe diario", html_text)
        self.assertIn("Sin datos en este periodo", html_text)          # cortes: no se inventan
        self.assertIn("aparato_nuevo", paths[1].read_text(encoding="utf-8-sig"))
        self.assertEqual(self.store.last_report(NET, "diario")["path"], str(paths[0]))


# ---------------------------------------------------------------- control de acceso con ámbitos
class FakeScopedRouter(routers.RouterAdapter):
    """Router de pruebas con bloqueo de Internet (solo tests)."""
    default_scope = routers.SCOPE_INTERNET

    def __init__(self, fail=False):
        super().__init__(routers.Environment("192.168.50.1"))
        self.list, self.fail = set(), fail

    def capabilities(self):
        return {routers.ACCESS}

    def scopes(self):
        return {routers.SCOPE_INTERNET, routers.SCOPE_PAUSE}

    def block(self, mac, scope=routers.SCOPE_INTERNET, minutes=None):
        if not self.fail:
            self.list.add(mac)

    def unblock(self, mac):
        self.list.discard(mac)

    def blocked(self):
        return list(self.list)


class TestScopedAccess(Base):
    def setUp(self):
        super().setUp()
        self.store.record_scan(NET, [GW, ME, PHONE])

    def test_guided_router_refuses_internet_scope(self):
        zte = routers.ZteAdapter(routers.Environment("192.168.50.1", "ZTE"))
        pc = access.precheck(self.store, NET, PHONE.mac, zte)
        with self.assertRaises(ValueError):
            access.request_block(self.store, NET, pc, zte, "", scope=routers.SCOPE_INTERNET)
        self.assertEqual(access.request_block(self.store, NET, pc, zte, ""), access.PENDING)
        self.assertIn("NO bloquea el cable", " ".join(zte.guide().notes))

    def test_internet_block_verified_by_adapter_not_scan(self):
        r = FakeScopedRouter()
        pc = access.precheck(self.store, NET, PHONE.mac, r)
        self.assertEqual(access.request_block(self.store, NET, pc, r, "", scope=routers.SCOPE_INTERNET),
                         access.APPLIED)
        self.store.record_scan(NET, [GW, ME, PHONE])            # sigue en la red local: es lo esperado
        self.store.record_scan(NET, [GW, ME, PHONE])
        self.assertEqual(access.verify(self.store, NET), [])       # sin adaptador no se decide nada
        self.assertEqual(access.verify(self.store, NET, r)[0][2], access.VERIFIED)
        r.list.clear()                                             # alguien la quitó en el router
        self.assertEqual(access.verify(self.store, NET, r)[0][2], access.FAILED)

    def test_failed_when_router_does_not_apply(self):
        r = FakeScopedRouter(fail=True)
        pc = access.precheck(self.store, NET, PHONE.mac, r)
        self.assertEqual(access.request_block(self.store, NET, pc, r, ""), access.FAILED)

    def test_temporary_block_expires(self):
        r = FakeScopedRouter()
        pc = access.precheck(self.store, NET, PHONE.mac, r)
        access.request_block(self.store, NET, pc, r, "", scope=routers.SCOPE_PAUSE, minutes=30)
        rule = self.store.access_rule(NET, PHONE.mac)
        self.assertEqual((rule["scope"], rule["backend"]), ("pausa", r.name))
        self.assertEqual(access.expired(self.store, NET), [])
        notes = schedules.tick(self.store, NET, r, datetime.now() + timedelta(minutes=31))
        self.assertIn("bloqueo temporal", notes[0].text)
        self.assertIsNone(self.store.access_rule(NET, PHONE.mac))
        self.assertNotIn(PHONE.mac, r.list)


# ---------------------------------------------------------------- horarios
class TestTimeWindows(unittest.TestCase):
    def test_overnight(self):
        mon = datetime(2026, 12, 7)                               # lunes
        self.assertTrue(timewin.active("22:00", "07:00", "L", mon.replace(hour=23)))
        self.assertTrue(timewin.active("22:00", "07:00", "L", mon.replace(hour=6) + timedelta(days=1)))
        self.assertFalse(timewin.active("22:00", "07:00", "L", mon.replace(hour=6)))   # empezó el domingo
        self.assertFalse(timewin.active("22:00", "07:00", "L", mon.replace(hour=12)))

    def test_dates_and_validation(self):
        d = datetime(2026, 12, 7, 10)
        self.assertFalse(timewin.active("09:00", "11:00", "", d, date_from="2026-12-08"))
        self.assertTrue(timewin.active("09:00", "11:00", "", d, date_to="2026-12-07"))
        for bad in (("25:00", "07:00"), ("10:00", "10:00")):
            with self.assertRaises(ValueError):
                timewin.validate(*bad)
        with self.assertRaises(ValueError):
            timewin.parse_days("L,Q")
        self.assertEqual(timewin.next_change("09:00", "11:00", "", d), d.replace(hour=11))


class TestSchedules(Base):
    def setUp(self):
        super().setUp()
        self.store.record_scan(NET, [GW, ME, PHONE])

    def test_automatic_router_applies_and_recovers(self):
        r = FakeScopedRouter()
        schedules.create(self.store, NET, r, PHONE.mac, "Deberes", routers.SCOPE_INTERNET, "17:00", "19:00")
        day = datetime(2026, 12, 7)
        self.assertEqual(schedules.tick(self.store, NET, r, day.replace(hour=16)), [])
        n = schedules.tick(self.store, NET, r, day.replace(hour=17, minute=1))
        self.assertIn("aplicado y comprobado", n[0].text)
        self.assertIn(PHONE.mac, r.list)
        self.assertEqual(schedules.tick(self.store, NET, r, day.replace(hour=18)), [])   # sin repetir
        schedules.tick(self.store, NET, r, day.replace(hour=19, minute=5))
        self.assertNotIn(PHONE.mac, r.list)

    def test_guided_router_only_notifies(self):
        zte = routers.ZteAdapter(routers.Environment("192.168.50.1", "ZTE"))
        with self.assertRaises(ValueError):
            schedules.create(self.store, NET, zte, PHONE.mac, "x", routers.SCOPE_INTERNET, "17:00", "19:00")
        schedules.create(self.store, NET, zte, PHONE.mac, "x", routers.SCOPE_WIFI, "17:00", "19:00")
        n = schedules.tick(self.store, NET, zte, datetime(2026, 12, 7, 17, 30))
        self.assertIn("panel del router", n[0].text)
        self.assertIn("avisará", schedules.where_enforced(zte))


# ---------------------------------------------------------------- gateway (simulación en localhost)
class TestGatewayState(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.st = State(self.dir / "estado.json")

    def test_persistence_and_protection(self):
        self.st.protected.add("10:00:00:00:00:99")
        self.st.set_block("aa-00-00-00-00-20", "internet", name="móvil")
        with self.assertRaises(PermissionError):
            self.st.set_block("10:00:00:00:00:99", "internet")
        with self.assertRaises(ValueError):
            self.st.set_block("AA:00:00:00:00:21", "inventado")
        again = State(self.dir / "estado.json")
        self.assertIn("AA:00:00:00:00:20", again.rules)

    def test_effective_with_schedules_and_expiry(self):
        now = datetime(2026, 12, 7, 18)
        self.st.add_schedule("AA:00:00:00:00:30", "internet", "17:00", "19:00")
        self.st.set_block("AA:00:00:00:00:31", "pausa", until=(now + timedelta(minutes=5)).isoformat())
        self.st.set_limit("AA:00:00:00:00:32", 2000)
        eff = self.st.effective(now)
        self.assertEqual(eff["AA:00:00:00:00:30"]["scope"], "internet")
        self.assertEqual(eff["AA:00:00:00:00:31"]["scope"], "pausa")
        self.assertEqual(eff["AA:00:00:00:00:32"], {"scope": None, "rate_kbit": 2000})
        self.assertEqual(self.st.expire(now + timedelta(minutes=6)), ["AA:00:00:00:00:31"])
        self.assertNotIn("AA:00:00:00:00:30", self.st.effective(now.replace(hour=20)))

    def test_nft_script_and_readback(self):
        eff = {"AA:00:00:00:00:30": {"scope": "internet", "rate_kbit": None},
               "AA:00:00:00:00:31": {"scope": "red_completa", "rate_kbit": None},
               "AA:00:00:00:00:32": {"scope": None, "rate_kbit": 800}}
        script = backends.build_nft(eff, backends.NetConfig(lan_if="br-lan"))
        self.assertTrue(script.startswith("table inet wifiquien {}\ndelete table inet wifiquien\n"))
        self.assertIn('iifname "br-lan" ether saddr aa:00:00:00:00:30 drop comment "wq:internet"', script)
        self.assertIn("limit rate over 100 kbytes/second drop", script)
        applied = backends.parse_applied(script)
        self.assertEqual(applied["AA:00:00:00:00:31"], {"red_completa"})
        self.assertEqual(applied["AA:00:00:00:00:32"], {"marca"})
        dns = backends.build_dnsmasq(["ads.example.com"])
        self.assertIn("address=/ads.example.com/0.0.0.0", dns)


class TestGatewayApi(unittest.TestCase):
    """Servidor real en 127.0.0.1 con el backend de simulación: no toca el sistema ni la red."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        st = State(self.dir / "estado.json")
        st.protected.add("10:00:00:00:00:99")
        self.backend = backends.DryRunBackend(backends.NetConfig(dnsmasq_file="/tmp/x.conf"))
        self.gw = Gateway(st, self.backend)
        self.httpd = serve(self.gw, "secreto-de-prueba", "127.0.0.1", 0)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        self.client = gateway_client.GatewayClient(self.url, "secreto-de-prueba")

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    def test_auth_required(self):
        bad = gateway_client.GatewayClient(self.url, "otro")
        with self.assertRaises(gateway_client.GatewayError) as cm:
            bad.status()
        self.assertIn("token", str(cm.exception))

    def test_block_verify_unblock(self):
        self.assertEqual(self.client.status()["backend"], "simulacion")
        r = self.client.block("AA:00:00:00:00:20", "internet", name="móvil")
        self.assertTrue(r["applied_ok"])
        self.assertTrue(self.client.verify("AA:00:00:00:00:20")["verified"])
        self.assertIn("AA:00:00:00:00:20", self.client.rules()["applied"])
        self.client.unblock("AA:00:00:00:00:20")
        self.assertFalse(self.client.verify("AA:00:00:00:00:20")["verified"])

    def test_protected_and_validation(self):
        with self.assertRaises(gateway_client.GatewayError):
            self.client.block("10:00:00:00:00:99", "internet")
        with self.assertRaises(gateway_client.GatewayError):
            self.client.block("no-es-mac", "internet")
        with self.assertRaises(gateway_client.GatewayError):
            self.client.set_dns(["mal dominio"])
        self.assertEqual(self.client.set_dns(["ads.example.com", "ADS.example.com"])["domains"], 1)

    def test_adapter_through_access_flow(self):
        store = db.Store(":memory:")
        store.record_scan(NET, [GW, ME, PHONE])
        adapter = routers.GatewayAdapter(routers.Environment("192.168.50.1"), self.client, self.client.status())
        self.assertTrue(adapter.supports(routers.REMOTE_SCHEDULES))
        self.assertTrue(adapter.supports(routers.DNS_FILTER))
        pc = access.precheck(store, NET, PHONE.mac, adapter)
        self.assertEqual(access.request_block(store, NET, pc, adapter, "", scope=routers.SCOPE_FULL), access.APPLIED)
        self.assertEqual(access.verify(store, NET, adapter)[0][2], access.VERIFIED)
        sid = schedules.create(store, NET, adapter, "AA:00:00:00:00:40", "tele", routers.SCOPE_INTERNET,
                               "22:00", "07:00")
        self.assertEqual(store.schedules(NET)[0]["last_action"], schedules.ON_GATEWAY)
        self.assertEqual(len(self.client.rules()["schedules"]), 1)
        self.assertEqual(schedules.tick(store, NET, adapter), [])
        self.assertTrue(sid)
        self.assertTrue(access.request_unblock(store, NET, PHONE.mac, adapter))
        store.close()

    def test_url_validation(self):
        with self.assertRaises(ValueError):
            gateway_client.validate_url("http://8.8.8.8:8787")
        self.assertEqual(gateway_client.validate_url("http://192.168.1.2:8787/x"), "http://192.168.1.2:8787")


# ---------------------------------------------------------------- OpenWrt (respuestas simuladas)
class TestOpenWrt(unittest.TestCase):
    def test_ubus_calls(self):
        calls = []
        sections = {}

        def post(payload):
            sess, obj, method, args = payload["params"]
            calls.append((obj, method))
            if (obj, method) == ("session", "login"):
                return {"result": [0, {"ubus_rpc_session": "abc"}]}
            if (obj, method) == ("uci", "get"):
                return {"result": [0, {"values": dict(sections)}]}
            if (obj, method) == ("uci", "add"):
                sections["cfg01"] = args["values"]
                return {"result": [0, {"section": "cfg01"}]}
            if (obj, method) == ("uci", "delete"):
                sections.pop(args["section"], None)
            return {"result": [0]}

        a = routers.OpenWrtAdapter(routers.Environment("192.168.1.1"), "root", "x", post=post)
        self.assertFalse(a.tested)
        a.block("aa:bb:cc:dd:ee:ff")
        self.assertEqual(a.blocked(), ["AA:BB:CC:DD:EE:FF"])
        self.assertIn(("uci", "apply"), calls)
        self.assertIn(("uci", "confirm"), calls)
        a.unblock("AA:BB:CC:DD:EE:FF")
        self.assertEqual(a.blocked(), [])

    def test_login_error(self):
        a = routers.OpenWrtAdapter(routers.Environment("192.168.1.1"), "root", "x",
                                   post=lambda p: {"result": [6]})
        with self.assertRaises(RuntimeError):
            a.blocked()


# ---------------------------------------------------------------- ediciones y privacidad
class TestEditionsPrivacy(Base):
    def test_editions(self):
        self.assertTrue(editions.allowed("gateway"))                     # desarrollo: todo
        self.assertFalse(editions.allowed("gateway", editions.FREE))
        self.assertTrue(editions.allowed("trafico", editions.PRO))
        with self.assertRaises(KeyError):
            editions.allowed("inventada")

    def test_networks_and_delete(self):
        self.store.record_scan(NET, [GW, ME])
        self.store.set_network_profile(NET, name="Casa", control_backend="gateway")
        nets = self.store.known_networks()
        self.assertEqual((nets[0]["name"], nets[0]["devices"]), ("Casa", 2))
        with self.assertRaises(ValueError):
            self.store.set_network_profile(NET, hack="x")
        self.assertEqual(self.store.integrity(), "ok")
        self.store.delete_network_data(NET)
        self.assertEqual(self.store.known_networks(), [])


if __name__ == "__main__":
    unittest.main()
