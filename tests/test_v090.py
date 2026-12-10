"""0.9.0: centro de control del aparato. Diagnóstico, Network Messenger, PIN de administración, actualización desde
la app, desconexión administrativa y número de serie del router. Todo sin red real salvo 127.0.0.1."""

import hashlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from wifiquien import adminauth, messenger, netdiag, router_apis, router_info, routers, updater  # noqa: E402
from wifiquien.scanner import parse_ping_ms  # noqa: E402

NET = "192.168.1.0/24"
ENV = routers.Environment(gateway="192.168.1.1")


# ------------------------------------------------------------------------------------------------ diagnóstico
class PingParseTests(unittest.TestCase):
    def test_spanish_windows_submillisecond(self):
        # Windows en español escribe «tiempo<1m»: antes se tomaba como «sin respuesta»
        self.assertEqual(parse_ping_ms("Respuesta desde 192.168.1.1: bytes=32 tiempo<1m TTL=64"), 0.5)
        self.assertEqual(parse_ping_ms("Respuesta desde 192.168.1.1: bytes=32 tiempo=12ms TTL=64"), 12.0)


class NetdiagTests(unittest.TestCase):
    def test_target_validation_rejects_options(self):
        self.assertEqual(netdiag.valid_target("router.local"), "router.local")
        for bad in ("-n 5 x", "a;b", "", "x" * 300):
            with self.assertRaises(ValueError):
                netdiag.valid_target(bad)

    def test_scope(self):
        self.assertTrue(netdiag.in_local_scope("192.168.1.20", NET))
        self.assertTrue(netdiag.in_local_scope("127.0.0.1", NET))
        self.assertFalse(netdiag.in_local_scope("8.8.8.8", NET))
        with self.assertRaises(netdiag.OutOfScope):
            netdiag.tcp_check("8.8.8.8", 53, NET)

    def test_ping_once_ok_and_timeout(self):
        ok = netdiag.ping_once("192.168.1.1", runner=lambda cmd, timeout: "Reply from 192.168.1.1: time=4ms TTL=64")
        self.assertTrue(ok.ok)
        self.assertEqual(ok.ms, 4.0)
        bad = netdiag.ping_once("192.168.1.1", runner=lambda cmd, timeout: "Request timed out.")
        self.assertFalse(bad.ok)
        self.assertIn("Sin respuesta", bad.error)

    def test_continuous_ping_limits_and_stats(self):
        replies = iter(["time=10ms TTL=64", "Request timed out.", "time=20ms TTL=64", "time=30ms TTL=64"])
        s = netdiag.PingSession("192.168.1.1", count=10_000, interval=0.01, runner=lambda c, timeout: next(replies))
        self.assertEqual(s.count, netdiag.PING_MAX_COUNT)          # tope de 500
        self.assertEqual(s.interval, netdiag.PING_MIN_INTERVAL)    # mínimo 0,5 s
        for _ in range(4):
            s.step()
        st = s.stats()
        self.assertEqual((st.sent, st.received), (4, 3))
        self.assertEqual(st.loss_pct, 25.0)
        self.assertEqual((st.min_ms, st.max_ms, st.avg_ms), (10.0, 30.0, 20.0))
        s.stop()
        self.assertTrue(s.done)

    def test_traceroute_parse(self):
        out = ("Traza a 1.1.1.1 sobre un máximo de 30 saltos\n"
               "  1    <1 ms    <1 ms    <1 ms  192.168.1.1\n"
               "  2     *        *        *     Tiempo de espera agotado para esta solicitud.\n"
               "  3    12 ms    11 ms    13 ms  1.1.1.1\n")
        res = netdiag.traceroute("1.1.1.1", 5, runner=lambda cmd, timeout: out)
        self.assertEqual([h.ip for h in res.hops], ["192.168.1.1", None, "1.1.1.1"])
        self.assertTrue(res.reached)

    def test_tcp_states(self):
        def refused(ip, port, timeout):
            raise ConnectionRefusedError
        r = netdiag.tcp_check("192.168.1.5", 80, NET, connect=refused)
        self.assertEqual(r.state, "cerrado")

        class Sock:
            def close(self):
                pass
        r = netdiag.tcp_check("192.168.1.5", 80, NET, connect=lambda ip, port, timeout: Sock())
        self.assertEqual(r.state, "abierto")
        with self.assertRaises(ValueError):
            netdiag.tcp_check("192.168.1.5", 70000, NET)

    def test_availability_summary(self):
        down = netdiag.PingResult("192.168.1.5", False, None, 0.1, "x")
        a = netdiag.availability("192.168.1.5", NET, arp={"192.168.1.5"}, ping_fn=lambda ip, t: down,
                                 tcp_fn=lambda port: port == 445)
        self.assertEqual(a.tcp_open, [445])
        self.assertTrue(a.summary.startswith("Disponible"))
        a = netdiag.availability("192.168.1.5", NET, arp=set(), ping_fn=lambda ip, t: down, tcp_fn=lambda p: False)
        self.assertTrue(a.summary.startswith("No disponible"))

    def test_local_ping_really_works(self):
        r = netdiag.ping_once("127.0.0.1")
        self.assertTrue(r.ok, r.error)


# ------------------------------------------------------------------------------------------------- messenger
class MessengerTests(unittest.TestCase):
    def setUp(self):
        self.got = []
        self.state = messenger.AgentState(None)
        self.agent = messenger.Agent(self.state, "Receptor", on_message=self.got.append)
        self.port = self.agent.start("127.0.0.1", 0)
        self.client = messenger.Client("remitente1", "PC", port=self.port)

    def tearDown(self):
        self.agent.stop()

    def test_full_flow(self):
        info = self.client.hello("127.0.0.1")
        self.assertEqual(info.name, "Receptor")
        self.assertTrue(info.accepting)
        with self.assertRaises(messenger.MessengerError):     # sin código activo
            self.client.pair("127.0.0.1", "123456")
        code = self.agent.start_pairing()
        token = self.client.pair("127.0.0.1", code)
        with self.assertRaises(messenger.MessengerError):     # el código vale una sola vez
            self.client.pair("127.0.0.1", code)
        msg = messenger.Message.build(messenger.KIND_AUTH, "¿Reinicio?", "Esta noche")
        self.client.send("127.0.0.1", token, msg)
        self.assertEqual(len(self.got), 1)
        self.assertEqual(self.client.reply("127.0.0.1", token, msg.id), messenger.REPLY_PENDING)
        self.state.answer(msg.id, False)
        self.assertEqual(self.client.reply("127.0.0.1", token, msg.id), messenger.REPLY_DENIED)

    def test_rejections(self):
        token = self.client.pair("127.0.0.1", self.agent.start_pairing())
        text = messenger.Message.build(messenger.KIND_TEXT, "", "hola")
        with self.assertRaises(messenger.MessengerError):     # firma con otro token
            self.client.send("127.0.0.1", "otro", text)
        self.state.set_muted(True)
        with self.assertRaises(messenger.MessengerError):     # «No molestar»
            self.client.send("127.0.0.1", token, text)
        self.state.set_muted(False)
        self.state.revoke("remitente1")
        with self.assertRaises(messenger.MessengerError):     # revocado
            self.client.send("127.0.0.1", token, text)
        self.assertEqual(self.got, [])

    def test_replay_and_clock(self):
        token = self.client.pair("127.0.0.1", self.agent.start_pairing())
        body = b'{"kind":"texto","text":"hola"}'
        h = {"X-WQ-Sender": "remitente1", "X-WQ-Time": str(int(self.agent.clock())), "X-WQ-Nonce": "n1"}
        h["X-WQ-Sig"] = messenger.sign(token, "POST", "/message", h["X-WQ-Time"], "n1", body)
        self.agent.verify("POST", "/message", h, body)
        with self.assertRaises(PermissionError):              # mismo nonce
            self.agent.verify("POST", "/message", h, body)
        old = dict(h, **{"X-WQ-Time": "1000", "X-WQ-Nonce": "n2"})
        old["X-WQ-Sig"] = messenger.sign(token, "POST", "/message", "1000", "n2", body)
        with self.assertRaises(PermissionError):              # hora muy distinta
            self.agent.verify("POST", "/message", old, body)

    def test_rate_limit(self):
        token = self.client.pair("127.0.0.1", self.agent.start_pairing())
        for _ in range(messenger.RATE_PER_MIN):
            self.client.send("127.0.0.1", token, messenger.Message.build(messenger.KIND_TEXT, "", "x"))
        with self.assertRaises(messenger.MessengerError):
            self.client.send("127.0.0.1", token, messenger.Message.build(messenger.KIND_TEXT, "", "x"))

    def test_message_validation_and_scope(self):
        with self.assertRaises(ValueError):
            messenger.Message.build(messenger.KIND_TEXT, "", "x" * (messenger.MAX_TEXT + 1))
        with self.assertRaises(ValueError):
            messenger.Message.build(messenger.KIND_DISCONNECT, "", "corte")      # falta cuándo
        with self.assertRaises(ValueError):
            messenger.Message.build("otro", "", "x")
        with self.assertRaises(messenger.MessengerError):
            self.client.hello("8.8.8.8")                                      # nunca fuera de la red local
        self.assertTrue(messenger.peer_allowed("192.168.1.9"))
        self.assertFalse(messenger.peer_allowed("8.8.8.8"))

    def test_state_never_saves_plain_tokens(self):
        with tempfile.TemporaryDirectory() as d:
            st = messenger.AgentState(Path(d) / "agente.json")            # sin cifrado disponible
            st.senders["a"] = {"name": "x", "token": "SECRETO"}
            st.save()
            self.assertNotIn("SECRETO", (Path(d) / "agente.json").read_text(encoding="utf-8"))
            enc = messenger.AgentState(Path(d) / "b.json", protect=lambda s: s[::-1], unprotect=lambda s: s[::-1])
            enc.senders["a"] = {"name": "x", "token": "SECRETO"}
            enc.save()
            self.assertNotIn("SECRETO", (Path(d) / "b.json").read_text(encoding="utf-8"))
            again = messenger.AgentState(Path(d) / "b.json", protect=lambda s: s[::-1], unprotect=lambda s: s[::-1])
            self.assertEqual(again.senders["a"]["token"], "SECRETO")


# ------------------------------------------------------------------------------------------------------- PIN
class FakeStore:
    def __init__(self):
        self.s = {}

    def get_setting(self, k, d=None):
        return self.s.get(k, d)

    def set_setting(self, k, v):
        self.s[k] = v


class AdminAuthTests(unittest.TestCase):
    def test_hash_never_stores_pin(self):
        h = adminauth.hash_pin("4321", iterations=1000)
        self.assertNotIn("4321", h)
        self.assertTrue(adminauth.verify_pin("4321", h))
        self.assertFalse(adminauth.verify_pin("1234", h))
        self.assertFalse(adminauth.verify_pin("4321", "basura"))

    def test_session_unlock_expiry_and_lockout(self):
        now = [0.0]
        st = FakeStore()
        a = adminauth.AdminSession(st, clock=lambda: now[0])
        self.assertTrue(a.unlocked)                    # sin PIN: solo confirmación
        a.set_pin("2468")
        self.assertFalse(a.unlocked)
        self.assertTrue(a.unlock("2468"))
        now[0] += adminauth.UNLOCK_SECONDS + 1
        self.assertFalse(a.unlocked)                   # caduca
        for _ in range(adminauth.MAX_FAILS):
            self.assertFalse(a.unlock("0000"))
        with self.assertRaises(PermissionError):       # bloqueado por fallos
            a.unlock("2468")
        now[0] += adminauth.LOCKOUT_SECONDS + 1
        self.assertTrue(a.unlock("2468"))
        with self.assertRaises(PermissionError):
            a.set_pin("9999", "mal")
        with self.assertRaises(ValueError):
            a.set_pin("12", "2468")
        a.remove_pin("2468")
        self.assertFalse(a.has_pin)


# -------------------------------------------------------------------------------------------- actualización
RELEASE = {
    "tag_name": "v99.0.0", "body": "notas",
    "assets": [
        {"name": "WifiQuien-99.0.0-instalador.exe", "size": 5,
         "browser_download_url": "https://github.com/m1gu311n/WifiQuien/releases/download/v99.0.0/"
                                 "WifiQuien-99.0.0-instalador.exe"},
        {"name": "SHA256SUMS.txt", "size": 100,
         "browser_download_url": "https://github.com/m1gu311n/WifiQuien/releases/download/v99.0.0/SHA256SUMS.txt"},
        {"name": "malo.exe", "size": 5, "browser_download_url": "https://ejemplo.invalid/malo.exe"},
    ],
}


class FakeResp(io.BytesIO):
    def __init__(self, data, url):
        super().__init__(data)
        self._url = url
        self.headers = {"Content-Length": str(len(data))}

    def geturl(self):
        return self._url

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


class UpdaterTests(unittest.TestCase):
    def setUp(self):
        import json
        self.payload = b"HOLA!"
        self.sums = f"{hashlib.sha256(self.payload).hexdigest()}  WifiQuien-99.0.0-instalador.exe\n"
        self.fetch = lambda url: json.dumps(RELEASE).encode() if url == updater.API else self.sums.encode()

    def test_latest_only_official_assets(self):
        rel = updater.latest(self.fetch)
        self.assertTrue(rel.newer)
        self.assertNotIn("malo.exe", rel.assets)
        self.assertIsNotNone(rel.installer)

    def test_prepare_verifies_sha256(self):
        opener = lambda req, timeout: FakeResp(self.payload, "https://release-assets.githubusercontent.com/x")  # noqa
        with tempfile.TemporaryDirectory() as d:
            rel, path = updater.prepare(Path(d), fetch=self.fetch, opener=opener)
            self.assertEqual(path.read_bytes(), self.payload)

    def test_bad_hash_deletes_file(self):
        opener = lambda req, timeout: FakeResp(b"OTRO", "https://release-assets.githubusercontent.com/x")  # noqa
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(updater.UpdateError):
                updater.prepare(Path(d), fetch=self.fetch, opener=opener)
            self.assertFalse((Path(d) / "WifiQuien-99.0.0-instalador.exe").exists())

    def test_redirect_to_foreign_host_rejected(self):
        opener = lambda req, timeout: FakeResp(self.payload, "https://ejemplo.invalid/x")  # noqa
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(updater.UpdateError):
                updater.prepare(Path(d), fetch=self.fetch, opener=opener)

    def test_source_mode_gives_manual_steps(self):
        self.assertEqual(updater.install_mode(), "codigo")
        self.assertIn("git pull", updater.manual_steps("codigo"))

    def test_launch_uses_silent_flags(self):
        calls = []
        with mock.patch.object(updater.sys, "platform", "win32"):
            updater.launch_installer(Path("C:/x/setup.exe"), popen=lambda args, **kw: calls.append(args))
        self.assertIn("/SILENT", calls[0])
        self.assertIn("/RELANZAR=1", calls[0])


# ----------------------------------------------------------------------------------- router: desconexión
class RouterControlTests(unittest.TestCase):
    def test_operations_distinguish_four_kinds(self):
        ops = {op: ok for op, _n, _w, ok, _h in routers.operations(routers.RouterAdapter(ENV))}
        self.assertEqual(set(ops), {routers.OP_WIFI_BLOCK, routers.OP_INTERNET_BLOCK, routers.OP_LAN_BLOCK,
                                    routers.OP_DISCONNECT})
        self.assertFalse(any(ops.values()))       # router genérico: nada automático

    def test_generic_disconnect_not_supported(self):
        with self.assertRaises(routers.NotSupported):
            routers.RouterAdapter(ENV).disconnect("AA:BB:CC:00:00:01")

    def test_openwrt_disconnect_uses_hostapd_del_client(self):
        sent = []

        def post(payload):
            sent.append(payload)
            if payload["method"] == "list":
                return {"result": {"hostapd.wlan0": {}, "hostapd.wlan1": {}}}
            if payload["params"][1] == "session":
                return {"result": [0, {"ubus_rpc_session": "S"}]}
            return {"result": [0, {}]}
        a = routers.OpenWrtAdapter(ENV, "root", "x", post=post)
        self.assertTrue(a.supports(routers.DISCONNECT))
        a.disconnect("AA:BB:CC:00:00:01")
        calls = [p["params"][1:3] for p in sent if p["method"] == "call"]
        self.assertIn(["hostapd.wlan0", "del_client"], calls)
        self.assertIn(["hostapd.wlan1", "del_client"], calls)
        args = [p["params"][3] for p in sent if p["method"] == "call" and p["params"][2] == "del_client"][0]
        self.assertEqual(args["ban_time"], 0)     # sin bloqueo

    def test_unifi_kick(self):
        reqs = []
        a = router_apis.UniFiAdapter(ENV, username="u", password="p",
                                     request=lambda m, path, body=None: reqs.append((m, path, body)) or {})
        a.disconnect("AA:BB:CC:00:00:01")
        self.assertEqual(reqs[-1][2], {"cmd": "kick-sta", "mac": "aa:bb:cc:00:00:01"})

    def test_zte_f6640_guide_says_no_api(self):
        env = routers.Environment(gateway="192.168.1.1", manufacturer="ZTE", model="ZXHN F6640")
        g = routers.ZteAdapter(env).guide()
        self.assertTrue(any("F6640" in n and "API" in n for n in g.notes))
        self.assertFalse(routers.ZteAdapter(env).supports(routers.ACCESS))


# ------------------------------------------------------------------------------------ número de serie
class RouterSerialTests(unittest.TestCase):
    def test_serial_from_upnp(self):
        xml = ("<root><device><manufacturer>Ejemplo</manufacturer><modelName>R1</modelName>"
               "<serialNumber>SN-EJEMPLO-01</serialNumber></device></root>")
        self.assertEqual(router_info.parse_description(xml).serial_number, "SN-EJEMPLO-01")

    def test_placeholders_and_html_cleaned(self):
        for v in ("0000000", "N/A", "", None, "123456789"):
            self.assertIsNone(router_info.clean_serial(v))
        self.assertEqual(router_info.clean_serial("<b>AB12</b>"), "bAB12/b")
        self.assertEqual(router_info.RouterInfo().serial_number, None)       # cachés antiguas siguen valiendo


if __name__ == "__main__":
    unittest.main()
