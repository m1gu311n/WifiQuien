"""0.8.0: nivel ASIR. Calculadora de subredes, VLSM, IPv6, ejercicios reproducibles, temario, preguntas, casos,
práctica con los datos de la red, CLI «subred» y compatibilidad con el modo profesor."""

import contextlib
import io
import ipaddress
import json
import tempfile
import unittest
from pathlib import Path

from wifiquien import learn, learn_asir, practice, subnetting, teacher


class TestCalculator(unittest.TestCase):
    def test_ipv4_info(self):
        i = subnetting.ipv4_info("192.168.10.77/26")
        self.assertEqual((i.network, i.broadcast, i.first, i.last), ("192.168.10.64", "192.168.10.127",
                                                                    "192.168.10.65", "192.168.10.126"))
        self.assertEqual((i.netmask, i.wildcard, i.hosts, i.total), ("255.255.255.192", "0.0.0.63", 62, 64))
        self.assertEqual(i.mask_bits, "11111111.11111111.11111111.11000000")
        self.assertEqual(i.net_bits + i.host_bits, i.ip_bits)
        self.assertEqual(i.host_bits, "001101")
        self.assertEqual((i.kind, i.klass), ("privada", "C"))

    def test_mask_formats_and_edges(self):
        self.assertEqual(subnetting.ipv4_info("10.0.0.5 255.255.0.0").network, "10.0.0.0")
        self.assertEqual(subnetting.ipv4_info("10.0.0.5/255.255.0.0").prefix, 16)
        self.assertEqual(subnetting.ipv4_info("10.0.0.1/31").hosts, 2)          # RFC 3021
        self.assertEqual(subnetting.ipv4_info("10.0.0.1/32").hosts, 1)
        with self.assertRaises(ValueError):
            subnetting.ipv4_info("10.0.0.1")
        with self.assertRaises(ValueError):
            subnetting.ipv4_info("300.0.0.1/24")

    def test_address_types(self):
        cases = {"10.1.1.1": "privada", "172.31.0.1": "privada", "172.32.0.1": "pública",
                 "169.254.3.4": "APIPA (enlace local)", "127.0.0.1": "loopback", "224.0.0.5": "multicast",
                 "100.64.1.1": "CGNAT (compartida de operadora)", "8.8.8.8": "pública",
                 "fe80::1": "enlace local", "fd00::1": "única local (ULA)", "2001:db8::1": "documentación",
                 "2a00:1450::1": "global unicast", "ff02::1": "multicast"}
        for ip, kind in cases.items():
            self.assertEqual(subnetting.address_type(ip), kind, ip)

    def test_prefix_for_hosts(self):
        for hosts, p in [(1, 30), (2, 30), (3, 29), (6, 29), (14, 28), (30, 27), (62, 26), (126, 25), (254, 24),
                         (255, 23), (1000, 22), (4094, 20)]:
            self.assertEqual(subnetting.prefix_for_hosts(hosts), p, hosts)

    def test_split(self):
        subs = subnetting.split("192.168.1.0/24", 26)
        self.assertEqual([str(s) for s in subs], ["192.168.1.0/26", "192.168.1.64/26", "192.168.1.128/26",
                                                  "192.168.1.192/26"])
        with self.assertRaises(ValueError):
            subnetting.split("192.168.1.0/24", 23)
        with self.assertRaises(ValueError):
            subnetting.split("10.0.0.0/8", 30)          # demasiadas subredes


class TestVlsm(unittest.TestCase):
    def test_classic_example(self):
        plan = subnetting.vlsm("192.168.10.0/24", [("D", 2), ("A", 60), ("C", 12), ("B", 28)])
        got = [(r.name, f"{r.network}/{r.prefix}", r.broadcast) for r in plan.rows]
        self.assertEqual(got, [("A", "192.168.10.0/26", "192.168.10.63"), ("B", "192.168.10.64/27", "192.168.10.95"),
                               ("C", "192.168.10.96/28", "192.168.10.111"),
                               ("D", "192.168.10.112/30", "192.168.10.115")])
        self.assertEqual(plan.free, ["192.168.10.116/30", "192.168.10.120/29", "192.168.10.128/25"])
        self.assertEqual(plan.rows[1].waste, 2)

    def test_no_overlap_and_fits(self):
        plan = subnetting.vlsm("10.0.0.0/22", [("x", 300), ("y", 100), ("z", 100), ("w", 50), ("v", 2)])
        nets = [ipaddress.ip_network(f"{r.network}/{r.prefix}") for r in plan.rows]
        base = ipaddress.ip_network("10.0.0.0/22")
        for i, a in enumerate(nets):
            self.assertTrue(a.subnet_of(base))
            for b in nets[i + 1:]:
                self.assertFalse(a.overlaps(b))

    def test_does_not_fit(self):
        with self.assertRaises(ValueError):
            subnetting.vlsm("192.168.1.0/26", [("grande", 100)])
        with self.assertRaises(ValueError):
            subnetting.vlsm("192.168.1.0/24", [])


class TestIPv6(unittest.TestCase):
    def test_eui64(self):
        self.assertEqual(subnetting.eui64_link_local("00:1A:2B:3C:4D:5E"), "fe80::21a:2bff:fe3c:4d5e")
        self.assertEqual(subnetting.eui64_link_local("02-00-00-00-00-01"), "fe80::ff:fe00:1")
        with self.assertRaises(ValueError):
            subnetting.eui64_link_local("00:11:22")

    def test_info(self):
        i = subnetting.ipv6_info("2001:0db8:0000:0000:0001:0000:0000:0005/64")
        self.assertEqual(i.compressed, "2001:db8::1:0:0:5")         # RFC 5952: la primera tira de ceros
        self.assertEqual(i.network, "2001:db8::/64")
        self.assertEqual(subnetting.ipv6_info("2001:db8::/48").subnets_64, 65536)


class TestExercises(unittest.TestCase):
    def test_every_kind_accepts_its_answer(self):
        for seed in range(150):
            for ex in subnetting.exam(seed, count=len(subnetting.EXAM_KINDS)):
                self.assertTrue(subnetting.grade(ex, ex.expected).ok, (seed, ex))
                self.assertFalse(subnetting.grade(ex, "").ok)

    def test_reproducible(self):
        a = subnetting.exam(1234, count=12)
        b = subnetting.exam(1234, count=12)
        self.assertEqual([(e.id, e.question, e.expected) for e in a], [(e.id, e.question, e.expected) for e in b])
        self.assertNotEqual([e.question for e in a], [e.question for e in subnetting.exam(1235, count=12)])
        self.assertEqual({e.kind for e in a}, set(subnetting.EXAM_KINDS) & {e.kind for e in a})

    def test_alternative_answer_formats(self):
        rng = __import__("random").Random(7)
        ex = subnetting.make_exercise("mascara", rng)
        prefix = ipaddress.IPv4Network(f"0.0.0.0/{ex.expected}").prefixlen
        self.assertTrue(subnetting.grade(ex, f"/{prefix}").ok)
        hosts = subnetting.Exercise("h", "hosts", "", "65534", "")
        self.assertTrue(subnetting.grade(hosts, "65.534").ok)
        self.assertFalse(subnetting.grade(hosts, "65533").ok)
        yes = subnetting.Exercise("m", "misma_red", "", "sí", "")
        self.assertTrue(subnetting.grade(yes, "Si").ok)
        self.assertFalse(subnetting.grade(yes, "no").ok)
        kind = subnetting.Exercise("t", "tipo", "", "APIPA (enlace local)", "")
        for ok in ("apipa", "APIPA", "enlace local"):
            self.assertTrue(subnetting.grade(kind, ok).ok, ok)
        self.assertFalse(subnetting.grade(kind, "privada").ok)
        comp = subnetting.Exercise("c", "v6_comprimir", "", "2001:db8::1", "")
        self.assertTrue(subnetting.grade(comp, "2001:DB8::1").ok)
        self.assertFalse(subnetting.grade(comp, "2001:db8:0:0::1").ok)   # no es la forma canónica

    def test_unknown_kind(self):
        with self.assertRaises(ValueError):
            subnetting.exam(1, ["nada"])

    def test_teacher_roundtrip(self):
        exs = subnetting.exam(99, count=5)
        results = [subnetting.grade(e, e.expected if i % 2 == 0 else "mal") for i, e in enumerate(exs)]
        payload = teacher.export_results(results, "Lucía", "2ASIR", "examen 99")
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.json"
            teacher.save(payload, p)
            sub = teacher.load(p)
        self.assertTrue(sub.intact)
        self.assertEqual((sub.ok, sub.total, sub.group), (3, 5, "2ASIR"))
        html = practice.worksheet_html(results, "Lucía", "examen 99")
        self.assertIn("3 de 5", html)


class TestSyllabus(unittest.TestCase):
    def test_cards_with_and_without_data(self):
        empty = learn_asir.cards(learn.LearnContext())
        ctx = learn.LearnContext(network="10.20.0.0/16", local_ip="10.20.3.4", local_mac="00:1A:2B:3C:4D:5E",
                                 gateway_ip="10.20.0.1", dns_servers=["10.20.0.1"], ipv6_own=["fe80::1"])
        full = learn_asir.cards(ctx)
        self.assertEqual(len(empty), len(full))
        self.assertGreaterEqual(len(full), 20)
        self.assertEqual({c.module for c in full}, set(learn_asir.MODULES))
        text = " ".join(c.body for c in full)
        self.assertIn("10.20.3.4", text)
        self.assertIn("fe80::21a:2bff:fe3c:4d5e", text)           # EUI-64 de su MAC
        self.assertIn("10.20.0.0/18", text)                       # subred real al prestar 2 bits
        for c in full:
            self.assertTrue(c.title and c.body and c.command and c.command_hint, c.title)
        self.assertEqual(len(learn_asir.cards(learn.LearnContext(network="192.168.1.0/30", local_ip="192.168.1.2"))),
                         len(full))

    def test_bank(self):
        self.assertGreaterEqual(len(learn_asir.BANK), 45)
        for q in learn_asir.BANK:
            self.assertIn(q.module, learn_asir.MODULES)
            self.assertTrue(0 <= q.correct < len(q.options), q.text)
            self.assertEqual(len(set(q.options)), len(q.options), q.text)
        texts = [q.text for q in learn_asir.BANK]
        self.assertEqual(len(texts), len(set(texts)))
        sad = learn_asir.quiz(["SAD"], 100)
        self.assertTrue(sad and all(q.module == "SAD" for q in sad))
        self.assertEqual(len(learn_asir.quiz(None, 10, seed=3)), 10)
        by_text = {q.text: q for q in learn_asir.BANK}
        for q in learn_asir.quiz(None, len(learn_asir.BANK), seed=5):          # barajadas pero correctas
            orig = by_text[q.text]
            self.assertEqual(q.options[q.correct], orig.options[orig.correct])
            self.assertEqual(sorted(q.options), sorted(orig.options))
        kinds = [e.kind for e in subnetting.exam(8, count=10)]
        self.assertEqual(len(kinds), len(set(kinds)))                            # sin tipos repetidos

    def test_bank_facts_match_calculator(self):
        """Las preguntas de cálculo del banco dicen lo mismo que la calculadora."""
        q = next(q for q in learn_asir.BANK if "172.16.45.200/20" in q.text)
        self.assertEqual(q.options[q.correct], subnetting.ipv4_info("172.16.45.200/20").network)
        q = next(q for q in learn_asir.BANK if "/27?" in q.text)
        self.assertEqual(q.options[q.correct], str(subnetting.ipv4_info("10.0.0.1/27").hosts))
        q = next(q for q in learn_asir.BANK if "/22?" in q.text)
        self.assertEqual(q.options[q.correct], subnetting.ipv4_info("10.0.0.1/22").netmask)
        q = next(q for q in learn_asir.BANK if "resume 10.1.4.0/24" in q.text)
        nets = [ipaddress.ip_network(f"10.1.{n}.0/24") for n in range(4, 8)]
        self.assertEqual(q.options[q.correct], str(next(ipaddress.collapse_addresses(nets))))

    def test_cases(self):
        ids = [c.id for c in learn_asir.CASES]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertGreaterEqual(len(ids), 10)
        for c in learn_asir.CASES:
            self.assertTrue(learn_asir.check_case(c, c.correct))
            self.assertFalse(learn_asir.check_case(c, (c.correct + 1) % len(c.options)))
            self.assertTrue(c.fix and c.explanation)
        # el caso de la puerta de enlace es coherente con la calculadora
        i = subnetting.ipv4_info("192.168.20.130/25")
        self.assertNotIn(ipaddress.ip_address("192.168.20.1"), ipaddress.ip_network(f"{i.network}/25"))

    def test_commands_and_glossary(self):
        self.assertGreaterEqual(len(learn_asir.COMMANDS), 20)
        self.assertTrue(all(len(r) == 4 for r in learn_asir.COMMANDS))
        self.assertTrue(learn_asir.commands_search("vlan"))
        self.assertEqual(len(learn_asir.commands_search("")), len(learn_asir.COMMANDS))
        self.assertGreaterEqual(len(learn_asir.GLOSSARY_ASIR), 25)
        self.assertFalse(set(learn_asir.GLOSSARY_ASIR) & set(learn.GLOSSARY))


class TestAsirPractice(unittest.TestCase):
    CTX = learn.LearnContext(network="192.168.1.0/24", local_ip="192.168.1.130", local_mac="00:1A:2B:3C:4D:5E",
                             gateway_ip="192.168.1.1")

    def g(self, sid, answer, ctx=None):
        step = next(s for s in practice.asir_steps() if s.id == sid)
        return practice.grade(step, answer, ctx or self.CTX)

    def test_right_answers(self):
        for sid, ans in [("a_red", "192.168.1.0"), ("a_maskbin", "11111111111111111111111100000000"),
                         ("a_maskbin", "11111111.11111111.11111111.00000000"), ("a_wildcard", "0.0.0.255"),
                         ("a_subhosts", "62"), ("a_gwin", "Sí"), ("a_class", "c"),
                         ("a_eui64", "FE80::21A:2BFF:FE3C:4D5E"), ("a_v6local", "fe80::/10"), ("a_v6local", "FE80")]:
            self.assertTrue(self.g(sid, ans).ok, (sid, ans))

    def test_wrong_and_missing(self):
        self.assertFalse(self.g("a_red", "192.168.1.1").ok)
        self.assertFalse(self.g("a_subhosts", "64").ok)
        self.assertFalse(self.g("a_gwin", "no").ok)
        self.assertFalse(self.g("a_v6local", "fe8").ok)
        self.assertIsNone(self.g("a_eui64", "x", learn.LearnContext()).ok)    # sin escaneo no se corrige
        outside = learn.LearnContext(network="192.168.20.128/25", local_ip="192.168.20.130", gateway_ip="192.168.20.1")
        self.assertTrue(self.g("a_gwin", "no", outside).ok)

    def test_ids_unique_and_distinct_from_basic(self):
        ids = [s.id for s in practice.asir_steps()]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertFalse(set(ids) & {s.id for s in practice.steps()})


class TestCli(unittest.TestCase):
    def run_cli(self, *argv):
        from wifiquien import cli

        buf = io.StringIO()
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(buf), \
                contextlib.redirect_stderr(io.StringIO()):
            code = cli.main(["--db", str(Path(d) / "t.db"), *argv])
        return code, buf.getvalue()

    def test_subred(self):
        code, out = self.run_cli("subred", "192.168.10.77/26", "--dividir", "28")
        self.assertEqual(code, 0)
        self.assertIn("192.168.10.64/26", out)
        self.assertIn("4 subredes", out)
        code, out = self.run_cli("subred", "192.168.10.0/24", "--vlsm", "A:60", "B:28")
        self.assertEqual(code, 0)
        self.assertIn("192.168.10.64/27", out)
        code, out = self.run_cli("subred", "2001:db8:0:0:1::5/64")
        self.assertIn("2001:db8::1:0:0:5", out)
        code, _ = self.run_cli("subred", "999.1.1.1/24")
        self.assertEqual(code, 1)


class TestTranslations(unittest.TestCase):
    def test_new_ui_strings_translated(self):
        from wifiquien.i18n import CATALOGS

        en = CATALOGS["en"]
        for s in ("Temario", "Casos prácticos", "Planificador VLSM", "Calculadora IPv4", "Test ASIR",
                  "Seguridad y Alta Disponibilidad", "Ver tabla de rutas"):
            self.assertIn(s, en)
        json.dumps(en)


if __name__ == "__main__":
    unittest.main()
