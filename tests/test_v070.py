"""Tests de la 0.7.0: consumo por aparato y panel web del gateway, adaptadores Fritz!Box / MikroTik / UniFi
(con respuestas simuladas, sin tocar ningún router), optimizador del wifi, mapa de cobertura, asistente con IA
(cliente simulado, sin red) y aviso de versiones (respuesta simulada).

Todos los datos de estas pruebas son simulados y nunca tocan la red real.
"""

import json
import sys
import tempfile
import threading
import types
import unittest
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

from wifiquien import analytics as AN, assistant, db, diagnostics, gateway_client, router_apis as RA, updates
from wifiquien import wifi_optimizer as WO
from wifiquien.routers import ACCESS, SCOPE_INTERNET, SCOPE_WIFI, Environment
from wifiquien.wifi_quality import Neighbor, WifiStatus
from wifiquien_gateway import backends
from wifiquien_gateway.server import Gateway, serve
from wifiquien_gateway.state import State

NET = "192.168.50.0/24"
ENV = Environment(gateway="192.168.50.1", reachable=True)


# =========================================================================== gateway: contabilidad
class TestAccounting(unittest.TestCase):
    def test_build_accounting(self):
        self.assertEqual(backends.build_accounting(backends.NetConfig()), "")
        s = backends.build_accounting(backends.NetConfig(lan_if="br-lan"))
        self.assertIn("table inet wifiquien_acct {\n", s)
        self.assertIn("\tset up4 { type ipv4_addr; size 4096; flags dynamic; }\n", s)
        self.assertIn("type filter hook forward priority 10; policy accept;", s)
        self.assertIn("flush chain inet wifiquien_acct forward\n", s)
        self.assertIn('iifname "br-lan" update @up4 { ip saddr counter }', s)
        self.assertIn('oifname "br-lan" update @down4 { ip daddr counter }', s)

    def test_parsers_and_merge(self):
        sets = json.dumps({"nftables": [{"metainfo": {}}, {"set": {"name": "up4", "elem": [
            {"elem": {"val": "192.168.50.20", "counter": {"packets": 3, "bytes": 1500}}},
            {"elem": {"val": "192.168.50.21", "counter": {"packets": 1, "bytes": 60}}}]}}]})
        up = backends.parse_set_counters(sets)
        self.assertEqual(up, {"192.168.50.20": 1500, "192.168.50.21": 60})
        self.assertEqual(backends.parse_set_counters("no es json"), {})
        neigh = backends.parse_neigh(json.dumps([{"dst": "192.168.50.20", "lladdr": "aa:00:00:00:00:20"},
                                                 {"dst": "192.168.50.99", "state": ["FAILED"]}]))
        self.assertEqual(neigh, {"192.168.50.20": "AA:00:00:00:00:20"})
        rows = backends.merge_usage(up, {"192.168.50.20": 9000}, neigh)
        self.assertEqual(rows[0], {"ip": "192.168.50.20", "mac": "AA:00:00:00:00:20", "up_bytes": 1500,
                                   "down_bytes": 9000})
        self.assertIsNone(rows[1]["mac"])

    def test_dry_run_backend(self):
        b = backends.DryRunBackend(backends.NetConfig())
        self.assertIn("lan-if", b.setup_accounting())
        b.fake_usage = [{"ip": "1.1.1.1", "mac": None, "up_bytes": 1, "down_bytes": 2}]
        self.assertEqual(b.usage()[0]["down_bytes"], 2)


class TestGatewayDrift(unittest.TestCase):
    def test_reapplies_when_rules_disappear(self):
        b = backends.DryRunBackend(backends.NetConfig(lan_if="br-lan"))
        st = State(Path(tempfile.mkdtemp()) / "estado.json")
        gw = Gateway(st, b)
        st.set_block("AA:00:00:00:00:20", "internet")
        st.set_limit("AA:00:00:00:00:21", 800)
        gw.reconcile()
        self.assertEqual(b.applies, 1)
        gw.reconcile()
        self.assertEqual(b.applies, 1)                  # nada cambió: no se reaplica
        b.last_script = ""                              # alguien borra la tabla a mano
        gw.reconcile()
        self.assertEqual(b.applies, 2)
        self.assertEqual(b.applied()["AA:00:00:00:00:20"], {"internet"})
        b.last_script = b.last_script.replace('comment "wq:marca"', 'comment "otra"')   # falta solo el límite
        gw.reconcile()
        self.assertEqual(b.applies, 3)


class TestGatewayHTTP(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.backend = backends.DryRunBackend(backends.NetConfig(lan_if="br-lan"))
        self.gw = Gateway(State(self.dir / "estado.json"), self.backend)
        self.gw.accounting_problem = self.backend.setup_accounting()
        self.httpd = serve(self.gw, "secreto-de-prueba", "127.0.0.1", 0)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        self.client = gateway_client.GatewayClient(self.url, "secreto-de-prueba")

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    def test_usage_endpoint(self):
        u = self.client.usage()
        self.assertEqual(u["devices"], [])
        self.assertIn("Aún no ha pasado tráfico", u["note"])
        self.backend.fake_usage = [{"ip": "192.168.50.20", "mac": "AA:00:00:00:00:20", "up_bytes": 10,
                                    "down_bytes": 20}]
        self.assertEqual(self.client.usage()["devices"][0]["mac"], "AA:00:00:00:00:20")
        st = self.client.status()
        self.assertTrue(st["accounting"])
        self.assertEqual(st["accounting_problem"], "")

    def test_usage_requires_token(self):
        with self.assertRaises(Exception):
            gateway_client.GatewayClient(self.url, "otro").usage()

    def test_panel_static_without_token_and_headers(self):
        for path, ctype in (("/", "text/html"), ("/panel", "text/html"), ("/panel.js", "application/javascript")):
            with urllib.request.urlopen(self.url + path, timeout=5) as r:
                body = r.read().decode("utf-8")
                self.assertTrue(r.headers["Content-Type"].startswith(ctype))
                self.assertIn("default-src 'self'", r.headers["Content-Security-Policy"])
                self.assertIn("frame-ancestors 'none'", r.headers["Content-Security-Policy"])
                self.assertEqual(r.headers["X-Content-Type-Options"], "nosniff")
                self.assertEqual(r.headers["Cache-Control"], "no-store")
        with urllib.request.urlopen(self.url + "/panel.js", timeout=5) as r:
            js = r.read().decode("utf-8")
        self.assertIn("sessionStorage", js)
        self.assertNotIn("innerHTML", js)                # solo textContent: nada de HTML inyectable
        self.assertNotIn("secreto-de-prueba", body + js)  # la página no lleva el token ni datos

    def test_api_still_needs_token(self):
        req = urllib.request.Request(self.url + "/api/v1/rules")
        with self.assertRaises(urllib.error.HTTPError) as cm:
            urllib.request.urlopen(req, timeout=5)
        self.assertEqual(cm.exception.code, 401)
        cm.exception.close()


# =========================================================================== analítica: consumo por aparato
class TestGatewayUsageProvider(unittest.TestCase):
    def setUp(self):
        self.store = db.Store(":memory:")

    def tearDown(self):
        self.store.close()

    def test_deltas_rates_and_reset(self):
        prev = {"192.168.50.20": {"ip": "192.168.50.20", "down_bytes": 1000, "up_bytes": 100},
                "192.168.50.21": {"ip": "192.168.50.21", "down_bytes": 5000, "up_bytes": 50}}
        cur = [{"ip": "192.168.50.20", "mac": "aa:00:00:00:00:20", "down_bytes": 11000, "up_bytes": 600},
               {"ip": "192.168.50.21", "mac": "AA:00:00:00:00:21", "down_bytes": 10, "up_bytes": 0},  # reinicio
               {"ip": "192.168.50.22", "mac": "AA:00:00:00:00:22", "down_bytes": 9, "up_bytes": 9},   # sin previa
               {"ip": "192.168.50.23", "mac": None, "down_bytes": 9, "up_bytes": 9}]
        ms = AN.GatewayUsageProvider(prev, cur, 10).collect(self.store, NET)
        self.assertEqual({m.device_key for m in ms}, {"AA:00:00:00:00:20"})
        by = {m.metric: m for m in ms}
        self.assertEqual(by["bytes_bajada_aparato"].value, 10000)
        self.assertEqual(by["bytes_bajada_aparato"].kind, AN.MEASURED)
        self.assertEqual(by["bajada_aparato"].value, 8000)        # 10 000 B * 8 / 10 s
        self.assertEqual(by["bajada_aparato"].kind, AN.CALCULATED)
        self.assertEqual(AN.GatewayUsageProvider(prev, cur, 0).collect(self.store, NET), [])

    def test_device_totals(self):
        eng = AN.Engine(self.store, NET)
        prev = {"192.168.50.20": {"down_bytes": 0, "up_bytes": 0}}
        eng.collect([AN.GatewayUsageProvider(prev, [{"ip": "192.168.50.20", "mac": "AA:00:00:00:00:20",
                                                     "down_bytes": 300, "up_bytes": 30}], 5)])
        prev = {"192.168.50.20": {"down_bytes": 300, "up_bytes": 30}}
        eng.collect([AN.GatewayUsageProvider(prev, [{"ip": "192.168.50.20", "mac": "AA:00:00:00:00:20",
                                                     "down_bytes": 1000, "up_bytes": 100}], 5)])
        self.assertEqual(AN.device_totals(self.store, NET), {"AA:00:00:00:00:20": (1000, 100)})


# =========================================================================== Fritz!Box
def soap_ok(action, **values):
    inner = "".join(f"<{k}>{v}</{k}>" for k, v in values.items())
    return (f'<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body>'
            f'<u:{action}Response xmlns:u="x">{inner}</u:{action}Response></s:Body></s:Envelope>')


SOAP_FAULT = ('<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body>'
              '<s:Fault><detail><UPnPError xmlns="urn:dslforum-org:control-1-0"><errorCode>714</errorCode>'
              '<errorDescription>NoSuchEntryInArray</errorDescription></UPnPError></detail></s:Fault>'
              '</s:Body></s:Envelope>')


class FakeFritz:
    def __init__(self):
        self.calls, self.blocked, self.hosts = [], set(), {"AA:00:00:00:00:20": "192.168.50.20"}

    def __call__(self, url, body, soap_action):
        text = body.decode("utf-8")
        self.calls.append((url, soap_action, text))
        action = soap_action.split("#")[1]
        if action == "GetSpecificHostEntry":
            mac = text.split("<NewMACAddress>")[1].split("<")[0]
            return soap_ok(action, NewIPAddress=self.hosts[mac]) if mac in self.hosts else SOAP_FAULT
        ip = text.split("<NewIPv4Address>")[1].split("<")[0]
        if action == "DisallowWANAccessByIP":
            (self.blocked.add if "<NewDisallow>1<" in text else self.blocked.discard)(ip)
            return soap_ok(action)
        if action == "GetWANAccessByIP":
            return soap_ok(action, NewDisallow="1" if ip in self.blocked else "0",
                           NewWANAccess="denied" if ip in self.blocked else "granted")
        return SOAP_FAULT


class TestFritzBox(unittest.TestCase):
    def test_envelope_and_result(self):
        body = RA.soap_envelope(RA.HOSTS, "GetSpecificHostEntry", {"NewMACAddress": "A<B"}).decode()
        self.assertIn('<u:GetSpecificHostEntry xmlns:u="urn:dslforum-org:service:Hosts:1">', body)
        self.assertIn("<NewMACAddress>A&lt;B</NewMACAddress>", body)
        self.assertEqual(RA.soap_result(soap_ok("X", NewA="1")), {"NewA": "1"})
        with self.assertRaises(RuntimeError) as cm:
            RA.soap_result(SOAP_FAULT)
        self.assertIn("NoSuchEntryInArray", str(cm.exception))

    def test_block_verify_unblock(self):
        fake = FakeFritz()
        a = RA.FritzBoxAdapter(ENV, "wq", "clave", post=fake)
        self.assertFalse(a.tested)
        self.assertTrue(a.supports(ACCESS))
        self.assertEqual(a.default_scope, SCOPE_INTERNET)
        a.block("aa-00-00-00-00-20")
        url, action, _ = fake.calls[-1]
        self.assertEqual(url, "http://192.168.50.1:49000/upnp/control/x_hostfilter")
        self.assertEqual(action, "urn:dslforum-org:service:X_AVM-DE_HostFilter:1#DisallowWANAccessByIP")
        self.assertTrue(a.is_blocked("AA:00:00:00:00:20"))
        self.assertEqual(a.blocked(), ["AA:00:00:00:00:20"])
        a.unblock("AA:00:00:00:00:20")
        self.assertEqual(a.blocked(), [])
        self.assertFalse(a.is_blocked("AA:00:00:00:00:99"))       # desconocido: no se da por bloqueado
        with self.assertRaises(RuntimeError):
            a.block("AA:00:00:00:00:99")

    def test_without_password_no_access(self):
        self.assertFalse(RA.FritzBoxAdapter(ENV).supports(ACCESS))


# =========================================================================== MikroTik
class FakeMikroTik:
    def __init__(self):
        self.rules, self.calls, self.n = [{".id": "*1", "chain": "input", "action": "accept"}], [], 1

    def __call__(self, method, path, body=None):
        self.calls.append((method, path, body))
        if method == "GET":
            return [dict(r) for r in self.rules]
        if method == "PUT":
            self.n += 1
            r = dict(body, **{".id": f"*{self.n}", "disabled": "false"})
            self.rules.append(r)
            return r
        if method == "DELETE":
            rid = path.rsplit("/", 1)[1]
            self.rules = [r for r in self.rules if r[".id"] != rid]
            return None
        raise AssertionError(method)


class TestMikroTik(unittest.TestCase):
    def test_block_idempotent_and_unblock(self):
        fake = FakeMikroTik()
        a = RA.MikroTikAdapter(ENV, "wq", "clave", request=fake)
        self.assertTrue(a.supports(ACCESS))
        a.block("aa:00:00:00:00:20")
        a.block("AA:00:00:00:00:20")                                # no duplica
        puts = [c for c in fake.calls if c[0] == "PUT"]
        self.assertEqual(len(puts), 1)
        self.assertEqual(puts[0][1], "/ip/firewall/filter")
        self.assertEqual(puts[0][2], {"chain": "forward", "src-mac-address": "AA:00:00:00:00:20", "action": "drop",
                                      "comment": "wifiquien:AA:00:00:00:00:20"})
        self.assertEqual(a.blocked(), ["AA:00:00:00:00:20"])
        a.unblock("AA:00:00:00:00:20")
        self.assertIn(("DELETE", "/ip/firewall/filter/*2", None), fake.calls)
        self.assertEqual(a.blocked(), [])
        self.assertEqual(len(fake.rules), 1)                        # la regla ajena sigue ahí

    def test_disabled_rule_is_not_blocked(self):
        fake = FakeMikroTik()
        fake.rules.append({".id": "*9", "chain": "forward", "action": "drop", "src-mac-address": "AA:00:00:00:00:30",
                           "comment": "wifiquien:AA:00:00:00:00:30", "disabled": "true"})
        self.assertEqual(RA.MikroTikAdapter(ENV, "u", "p", request=fake).blocked(), [])


# =========================================================================== UniFi
class FakeUniFi:
    def __init__(self):
        self.calls, self.blocked = [], set()

    def __call__(self, method, path, body=None):
        self.calls.append((method, path, body))
        if path.endswith("/login"):
            return {}
        if path.endswith("/cmd/stamgr"):
            (self.blocked.add if body["cmd"] == "block-sta" else self.blocked.discard)(body["mac"])
            return {"meta": {"rc": "ok"}, "data": []}
        if path.endswith("/rest/user"):
            return {"meta": {"rc": "ok"}, "data": [{"mac": m, "blocked": True} for m in self.blocked] +
                    [{"mac": "aa:00:00:00:00:77", "blocked": False}]}
        raise AssertionError(path)


class TestUniFi(unittest.TestCase):
    def test_unifi_os_paths(self):
        fake = FakeUniFi()
        a = RA.UniFiAdapter(ENV, "", "admin", "clave", site="default", request=fake)
        self.assertEqual(a.url, "https://192.168.50.1")
        self.assertEqual(a.default_scope, SCOPE_WIFI)
        self.assertEqual(a.scopes(), {SCOPE_WIFI})
        a.block("AA:00:00:00:00:20")
        self.assertEqual(fake.calls[0][:2], ("POST", "/api/auth/login"))
        self.assertEqual(fake.calls[1], ("POST", "/proxy/network/api/s/default/cmd/stamgr",
                                         {"cmd": "block-sta", "mac": "aa:00:00:00:00:20"}))
        self.assertEqual(a.blocked(), ["AA:00:00:00:00:20"])
        a.unblock("AA:00:00:00:00:20")
        self.assertEqual(a.blocked(), [])
        self.assertEqual(sum(1 for c in fake.calls if c[1].endswith("/login")), 1)   # una sola sesión

    def test_classic_controller_and_site_sanitized(self):
        fake = FakeUniFi()
        a = RA.UniFiAdapter(ENV, "https://ctrl.local:8443/", "u", "p", site="../evil site", unifi_os=False,
                            request=fake)
        self.assertEqual(a.site, "evilsite")
        a.block("AA:00:00:00:00:20")
        self.assertEqual(fake.calls[0][1], "/api/login")
        self.assertEqual(fake.calls[1][1], "/api/s/evilsite/cmd/stamgr")

    def test_error_rc(self):
        a = RA.UniFiAdapter(ENV, "", "u", "p", request=lambda m, p, b=None: {} if p.endswith("login")
                            else {"meta": {"rc": "error", "msg": "api.err.NoSiteContext"}})
        with self.assertRaises(RuntimeError) as cm:
            a.block("AA:00:00:00:00:20")
        self.assertIn("NoSiteContext", str(cm.exception))

    def test_all_adapters_are_marked_untested(self):
        for cls in RA.BACKENDS.values():
            self.assertFalse(cls.tested)
            self.assertIn("experimental", cls.name)


# =========================================================================== optimizador y cobertura
def status(channel=6, band="2,4 GHz", signal=70, neighbors=(), bssid="00:11:22:33:44:55", ssid="MiRed"):
    return WifiStatus(True, ssid, bssid, band, channel, signal, "802.11ax", 400, "WPA2", list(neighbors))


def nb(channel, signal=80, bssid="aa:aa:aa:aa:aa:01", ssid="Vecino"):
    return Neighbor(ssid, channel, "2,4 GHz" if channel <= 14 else "5 GHz", signal, bssid, "WPA2")


class TestOptimizer(unittest.TestCase):
    def test_channel_load_overlap_and_own(self):
        load = WO.channel_load([nb(6, 100), nb(1, 0, "own")], {"OWN"})
        self.assertEqual(load[6], 1.2)
        self.assertEqual(load[4], round(1.2 * 3 / 5, 2))
        self.assertNotIn(11, load)                       # 6 no solapa con 11
        self.assertNotIn(1, load)                        # el propio no cuenta... y 6 tampoco llega a 1

    def test_recommend_change_worth_it(self):
        st = status(channel=6, neighbors=[nb(6, 90, f"aa:{i}") for i in range(3)] + [nb(1, 40, "bb")])
        rec = {r.band: r for r in WO.recommend(st)}
        r24 = rec["2,4 GHz"]
        self.assertEqual(r24.current, 6)
        self.assertEqual(r24.best, 11)
        self.assertTrue(r24.worth_it)
        self.assertIsNone(rec["5 GHz"].current)
        self.assertNotIn(rec["5 GHz"].best, WO.DFS_5)

    def test_recommend_not_worth_it(self):
        st = status(channel=11, neighbors=[nb(6, 30, "x")])
        r = WO.recommend(st)[0]
        self.assertFalse(r.worth_it)
        self.assertIn("no merece la pena", r.reason)

    def test_dfs_option(self):
        st = status(channel=36, band="5 GHz", neighbors=[nb(c, 90, f"n{c}") for c in (36, 40, 44, 48, 149, 153, 157,
                                                                                       161, 165)])
        self.assertNotIn(WO.recommend(st)[1].best, WO.DFS_5)
        self.assertIn(WO.recommend(st, allow_dfs=True)[1].best, WO.DFS_5)

    def test_snapshot_compare(self):
        before = WO.snapshot(status(signal=40, neighbors=[nb(6)]), 9.0)
        after = WO.snapshot(status(channel=11, signal=60, neighbors=[nb(6)]), 4.0)
        res = dict(WO.compare(before, after))
        self.assertEqual(res["Canal"], "6 → 11")
        self.assertIn("(mejor)", res["Señal"])
        self.assertIn("(mejor)", res["Latencia al router"])
        self.assertIn("(mejor)", res["Ocupación del canal"])
        res = dict(WO.compare(before, WO.Snapshot("x", 6, 40, None, None, None)))
        self.assertEqual(res["Latencia al router"], "sin datos para comparar")
        self.assertIn("(igual)", res["Señal"])

    def test_survey(self):
        sv = WO.Survey()
        with self.assertRaises(ValueError):
            sv.add("  ", status(), 3.0)
        sv.add("Salón", status(signal=80), 3.0)
        sv.add("Salón", status(signal=70), 5.0)
        sv.add("Dormitorio", status(signal=30), None)
        rows = sv.by_place()
        self.assertEqual(rows[0], ("Dormitorio", 30, None, 1))       # peor primero
        self.assertEqual(rows[1], ("Salón", 75, 4.0, 2))
        again = WO.Survey.from_json(sv.to_json())
        self.assertEqual(len(again.points), 3)
        self.assertEqual(WO.Survey.from_json("basura").points, [])
        self.assertEqual(WO.coverage_level(30), "riesgo")
        self.assertEqual(WO.coverage_level(None), "info")
        self.assertIn("Dormitorio", WO.coverage_advice(rows)[0])


# =========================================================================== asistente
class FakeAnthropic(types.ModuleType):
    """Módulo `anthropic` mínimo para las pruebas (no hace ninguna llamada de red)."""

    def __init__(self):
        super().__init__("anthropic")

        class APIError(Exception):
            pass

        class APIStatusError(APIError):
            def __init__(self, status_code=500):
                super().__init__("status")
                self.status_code = status_code

        class AuthenticationError(APIStatusError):
            pass

        class PermissionDeniedError(APIStatusError):
            pass

        class RateLimitError(APIStatusError):
            pass

        class APIConnectionError(APIError):
            pass

        for c in (APIError, APIStatusError, AuthenticationError, PermissionDeniedError, RateLimitError,
                  APIConnectionError):
            setattr(self, c.__name__, c)


class FakeClient:
    def __init__(self, response=None, error=None):
        self.sent, self.response, self.error = [], response, error
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        self.sent.append(kw)
        if self.error:
            raise self.error
        return self.response


def reply(text, stop="end_turn"):
    return SimpleNamespace(stop_reason=stop, model="claude-opus-5-5",
                           content=[SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text",
                                                                                                   text=text)])


class TestAssistant(unittest.TestCase):
    def setUp(self):
        self.fake = FakeAnthropic()
        self._old = sys.modules.get("anthropic")
        sys.modules["anthropic"] = self.fake

    def tearDown(self):
        if self._old is None:
            sys.modules.pop("anthropic", None)
        else:
            sys.modules["anthropic"] = self._old

    def test_scrub(self):
        s = assistant.scrub("Móvil de Ana AA:BB:CC:DD:EE:FF en 192.168.1.20 y fe80::1:2:3 conectado a MiCasa_5G",
                            ["MiCasa_5G", "Ana"])
        for leak in ("AA:BB", "192.168", "fe80", "MiCasa", "Ana"):
            self.assertNotIn(leak, s)
        self.assertIn("[MAC]", s)
        self.assertIn("[IP]", s)
        # las etiquetas genéricas que pone la app no son datos personales y el resumen las necesita
        g = assistant.scrub("Latencia al router 3 ms. Wifi de este equipo. Anabel", ["router", "Este equipo", "pc", "Ana"])
        self.assertEqual(g, "Latencia al router 3 ms. Wifi de este equipo. Anabel")

    def test_summary_is_anonymous(self):
        perf = SimpleNamespace(availability_internet=99.5, latency_avg=25.0, latency_p95=60.0, jitter_avg=3.0,
                               loss_avg=0.4, router_avg=2.0, events=[1, 2])
        wifi = status(neighbors=[nb(6, 50, "aa:aa:aa:aa:aa:02", "VecinoX")], ssid="MiCasa")
        diag = diagnostics.Diagnosis([diagnostics.Fact("Ping al router 192.168.50.1: 2 ms", "ping")],
                                     [diagnostics.Hypothesis("Interferencias", 0.6, ["señal"], "cambia canal")],
                                     "equipo_wifi")
        txt = assistant.build_summary(diag, perf, wifi, SimpleNamespace(down_mbps=300.0, up_mbps=50.0), 7, 600,
                                      ["MiCasa", "VecinoX", "Portátil de Ana"])
        for leak in ("MiCasa", "VecinoX", "192.168.50.1", "00:11:22", "Ana"):
            self.assertNotIn(leak, txt)
        self.assertIn("latencia media 25 ms", txt)
        self.assertIn("canal 6", txt)
        self.assertIn("Hipótesis calculadas por la app (no son hechos)", txt)
        self.assertIn("Aparatos conectados ahora: 7", txt)

    def test_explain_ok_request_shape(self):
        cli = FakeClient(reply("Todo bien."))
        r = assistant.explain("resumen", "clave", client=cli)
        self.assertTrue(r.ok)
        self.assertEqual(r.text, "Todo bien.")
        kw = cli.sent[0]
        self.assertEqual(kw["model"], "claude-opus-5-5")
        self.assertEqual(kw["messages"], [{"role": "user", "content": "resumen"}])
        self.assertEqual(kw["fallbacks"], "default")
        self.assertIn("server-side-fallback-2026-07-01", kw["betas"])
        self.assertNotIn("temperature", kw)
        self.assertNotIn("thinking", kw)

    def test_explain_refusal_and_errors(self):
        r = assistant.explain("x", "k", client=FakeClient(reply("", "refusal")))
        self.assertFalse(r.ok)
        self.assertIn("no ha querido", r.note)
        r = assistant.explain("x", "k", client=FakeClient(reply("a medias", "max_tokens")))
        self.assertTrue(r.ok)
        self.assertIn("cortada", r.note)
        A = self.fake
        for err, word in ((A.AuthenticationError(401), "no es válida"), (A.RateLimitError(429), "Límite"),
                          (A.APIStatusError(503), "503"), (A.APIConnectionError(), "conectar")):
            r = assistant.explain("x", "k", client=FakeClient(error=err))
            self.assertFalse(r.ok)
            self.assertIn(word, r.note)
        self.assertIn("Falta la clave", assistant.explain("x", "").note)

    def test_available_without_package(self):
        sys.modules["anthropic"] = None                      # simula que no está instalado
        ok, why = assistant.available()
        self.assertFalse(ok)
        self.assertIn("wifiquien[ia]", why)


# =========================================================================== aviso de versiones
class TestUpdates(unittest.TestCase):
    def test_versions(self):
        self.assertEqual(updates.parse_version("v0.10.2"), (0, 10, 2))
        self.assertTrue(updates.is_newer("v0.10.0", "0.9.9"))
        self.assertTrue(updates.is_newer("0.7.1", "0.7"))
        self.assertFalse(updates.is_newer("0.7.0", "0.7"))
        self.assertFalse(updates.is_newer("basura", "0.7.0"))

    def test_check_with_fake_fetch(self):
        seen = []

        def fetch(url):
            seen.append(url)
            return json.dumps({"tag_name": "v99.0.0", "html_url": f"https://github.com/{updates.REPO}/releases/tag/v99",
                               "body": "notas"})
        info = updates.check(fetch)
        self.assertEqual(seen, [updates.API])
        self.assertTrue(info.newer)
        self.assertEqual(info.latest, "99.0.0")
        info = updates.check(lambda u: json.dumps({"tag_name": "v0.0.1", "html_url": "https://malo.example/x"}))
        self.assertFalse(info.newer)
        self.assertEqual(info.url, updates.RELEASES_PAGE)    # nunca enlaza fuera del repositorio
        with self.assertRaises(ValueError):
            updates.check(lambda u: "{}")

    def test_due(self):
        now = datetime(2026, 12, 7, 12)
        self.assertTrue(updates.due(None, now))
        self.assertFalse(updates.due((now - timedelta(hours=3)).isoformat(), now))
        self.assertTrue(updates.due((now - timedelta(days=2)).isoformat(), now))
        self.assertTrue(updates.due("no-fecha", now))


if __name__ == "__main__":
    unittest.main()
