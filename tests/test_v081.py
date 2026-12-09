"""0.8.1: temario SMR, itinerario SMR → ASIR filtrable por nivel y módulo, ejercicios por tema y minijuego
«Carrera de paquetes»."""

import ipaddress
import random
import tempfile
import unittest
from pathlib import Path

from wifiquien import game, learn, learn_asir, learn_smr, study, subnetting, teacher


class TestSmrSyllabus(unittest.TestCase):
    def test_cards(self):
        empty = learn_smr.cards(learn.LearnContext())
        ctx = learn.LearnContext(network="10.20.0.0/16", local_ip="10.20.3.4", local_mac="A8:5E:45:00:11:22",
                                 gateway_ip="10.20.0.1", gateway_vendor="ASUSTek", wifi_band="5 GHz")
        full = learn_smr.cards(ctx)
        self.assertEqual(len(empty), len(full))
        self.assertGreaterEqual(len(full), 24)
        self.assertEqual({c.module for c in full}, set(learn_smr.MODULES))
        text = " ".join(c.body for c in full)
        self.assertIn("00001010.00010100.00000011.00000100", text)       # 10.20.3.4 en binario
        self.assertIn("168", text)                                         # A8 en decimal
        self.assertIn("ASUSTek", text)
        self.assertIn("clase <b>A</b>", text)
        for c in full:
            self.assertTrue(c.title and c.body and c.command and c.command_hint, c.title)

    def test_t568_tables(self):
        self.assertEqual(learn_smr.T568B[0], "blanco-naranja")
        self.assertEqual(learn_smr.T568A[0], "blanco-verde")
        # A y B intercambian los pares naranja y verde (pines 1-3 y 2-6) y dejan igual el resto
        swap = {0: 2, 1: 5, 2: 0, 5: 1}
        for i in range(8):
            self.assertEqual(learn_smr.T568A[i], learn_smr.T568B[swap.get(i, i)])

    def test_bank_and_cases(self):
        self.assertGreaterEqual(len(learn_smr.BANK), 45)
        texts = [q.text for q in learn_smr.BANK] + [q.text for q in learn_asir.BANK]
        self.assertEqual(len(texts), len(set(texts)))
        for q in learn_smr.BANK:
            self.assertIn(q.module, learn_smr.MODULES)
            self.assertTrue(0 <= q.correct < len(q.options), q.text)
            self.assertEqual(len(set(q.options)), len(q.options), q.text)
        q = next(q for q in learn_smr.BANK if "11000000 en decimal" in q.text)
        self.assertEqual(q.options[q.correct], str(0b11000000))
        q = next(q for q in learn_smr.BANK if "pin 1" in q.text)
        self.assertEqual(q.options[q.correct].lower(), learn_smr.T568B[0])
        ids = [c.id for c in learn_smr.CASES] + [c.id for c in learn_asir.CASES]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertGreaterEqual(len(learn_smr.CASES), 10)
        for c in learn_smr.CASES:
            self.assertTrue(learn_smr.check_case(c, c.correct))
            self.assertFalse(learn_smr.check_case(c, (c.correct + 1) % len(c.options)))
        dhcp = next(c for c in learn_smr.CASES if c.id == "s_dhcp_lleno")
        self.assertEqual(int(ipaddress.ip_address("192.168.1.130")) - int(ipaddress.ip_address("192.168.1.100")) + 1, 31)
        self.assertIn("31", dhcp.options[dhcp.correct])

    def test_glossary(self):
        self.assertGreaterEqual(len(learn_smr.GLOSSARY_SMR), 20)
        self.assertFalse(set(learn_smr.GLOSSARY_SMR) & set(learn.GLOSSARY))
        self.assertFalse(set(learn_smr.GLOSSARY_SMR) & set(learn_asir.GLOSSARY_ASIR))


class TestSmrExercises(unittest.TestCase):
    def test_every_kind_accepts_its_answer(self):
        for seed in range(200):
            for e in study.exam(seed, learn_smr.EXAM_KINDS, len(learn_smr.EXAM_KINDS)):
                self.assertTrue(study.grade(e, e.expected).ok, (seed, e))
                self.assertFalse(study.grade(e, "").ok)

    def test_answer_formats(self):
        E = subnetting.Exercise
        self.assertTrue(study.grade(E("a", "dec_bin", "", "00111101", ""), "111101").ok)
        self.assertTrue(study.grade(E("a", "dec_bin", "", "00111101", ""), "0011 1101").ok)
        self.assertFalse(study.grade(E("a", "dec_bin", "", "00111101", ""), "61").ok)
        self.assertTrue(study.grade(E("b", "dec_hex", "", "C8", ""), "0xc8").ok)
        self.assertTrue(study.grade(E("c", "t568b", "", "blanco-naranja", ""), "Naranja blanco").ok)
        self.assertTrue(study.grade(E("c", "t568b", "", "blanco-marrón", ""), "blanco marron").ok)
        self.assertFalse(study.grade(E("c", "t568b", "", "blanco-naranja", ""), "naranja").ok)
        self.assertTrue(study.grade(E("d", "privada", "", "pública", ""), "Publica").ok)
        self.assertTrue(study.grade(E("e", "velocidad", "", "20", ""), "20 s").ok)
        self.assertTrue(study.grade(E("f", "mascara_def", "", "255.255.0.0", ""), "255.255.0.0").ok)

    def test_facts(self):
        rng = random.Random(1)
        for _ in range(200):
            e = learn_smr.make_exercise("velocidad", rng)
            mbps = int(e.question.split(" de ")[1].split(" Mbps")[0])
            mb = int(e.question.split("archivo de ")[1].split(" MB")[0])
            self.assertEqual(mb * 8 / mbps, int(e.expected))
            e = learn_smr.make_exercise("privada", rng)
            ip = e.question.split("La IP ")[1].split(",")[0]
            self.assertEqual(ipaddress.ip_address(ip).is_private, e.expected == "privada")
            e = learn_smr.make_exercise("misma_red24", rng)
            a, b = e.question.split("¿están ")[1].split(" en la")[0].split(" y ")
            same = ipaddress.ip_interface(f"{a}/24").network == ipaddress.ip_interface(f"{b}/24").network
            self.assertEqual(same, e.expected == "sí")


class TestStudy(unittest.TestCase):
    def test_levels_and_modules(self):
        self.assertEqual(study.modules(), ["RL", "SR", "SI", "PAR", "SRI", "SAD"])
        self.assertEqual(study.modules("SMR"), ["RL", "SR", "SI"])
        ctx = learn.LearnContext()
        self.assertEqual(len(study.cards(ctx)), len(learn_smr.cards(ctx)) + len(learn_asir.cards(ctx)))
        self.assertTrue(all(c.module in ("RL", "SR", "SI") for c in study.cards(ctx, "SMR")))
        self.assertTrue(all(c.module == "SI" for c in study.cards(ctx, module="SI")))
        self.assertEqual(study.cards(ctx, "ASIR", "RL"), [])          # módulo de otro nivel

    def test_quiz_by_topic(self):
        for lvl in ("SMR", "ASIR"):
            for m in study.modules(lvl):
                qs = study.quiz(lvl, m, 100)
                self.assertTrue(qs and all(q.module == m for q in qs), m)
                for q in qs:
                    orig = next(o for o in study.bank() if o.text == q.text)
                    self.assertEqual(q.options[q.correct], orig.options[orig.correct])
        mixed = study.quiz(None, None, 200, seed=1)
        self.assertEqual({study.MODULE_LEVEL[q.module] for q in mixed}, {"SMR", "ASIR"})

    def test_cases_by_level(self):
        self.assertTrue(all(c.module in learn_smr.MODULES for c in study.cases("SMR")))
        self.assertEqual(len(study.cases()), len(learn_smr.CASES) + len(learn_asir.CASES))

    def test_exercise_sets(self):
        for lvl in ("SMR", "ASIR"):
            sets = study.exercise_sets(lvl)
            self.assertGreaterEqual(len(sets), 5)
            for name, kinds in sets:
                for k in kinds:
                    self.assertIn(k, study.KINDS, (name, k))
        a = study.exam(77, ["t568b", "puerto"], 6)
        self.assertEqual([e.question for e in a], [e.question for e in study.exam(77, ["t568b", "puerto"], 6)])
        self.assertEqual({e.kind for e in a}, {"t568b", "puerto"})
        with self.assertRaises(ValueError):
            study.exam(1, ["nada"])

    def test_teacher_roundtrip_smr(self):
        exs = study.exam(5, learn_smr.EXAM_KINDS, 8)
        results = [study.grade(e, e.expected if i < 6 else "x") for i, e in enumerate(exs)]
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "s.json"
            teacher.save(teacher.export_results(results, "Ana", "1SMR", "SMR · examen 5"), p)
            sub = teacher.load(p)
        self.assertEqual((sub.ok, sub.total, sub.intact), (6, 8, True))


class TestGame(unittest.TestCase):
    def play_perfect(self, seed, ticks=400):
        g = game.RouterGame(seed=seed)
        for _ in range(ticks):
            g.tick(0.4)
            if g.packets and not g.paused:
                out = g.route(g.correct_route(g.packets[0].dst).iface)
                self.assertTrue(out.ok, out)
        return g

    def test_perfect_player_never_loses(self):
        for seed in range(20):
            g = self.play_perfect(seed)
            self.assertEqual(g.lives, game.LIVES)
            self.assertGreaterEqual(g.level, 6)
            self.assertGreater(g.score, 0)

    def test_longest_prefix_and_default(self):
        g = game.RouterGame(seed=1, level=3)
        nets = {r.iface: r.network for r in g.routes}
        a = nets["eth1"].network_address.packed[1]
        b = nets["eth2"].network_address.packed[2]
        self.assertEqual(g.correct_route(f"10.{a}.{b}.7").iface, "eth2")
        other = (b + 1) % 256
        self.assertEqual(g.correct_route(f"10.{a}.{other}.7").iface, "eth1")
        self.assertEqual(g.correct_route(f"10.{(a + 1) % 256}.0.7").iface, "eth0")
        self.assertEqual(g.correct_route("8.8.8.8").iface, "wan")
        self.assertIn("prefijo más largo", g.explain(f"10.{a}.{b}.7"))
        self.assertIn("por defecto", g.explain("8.8.8.8"))

    def test_destinations_cover_every_interface(self):
        for level in range(1, 9):
            g = game.RouterGame(seed=level, level=level)
            seen = {g.correct_route(g._destination()).iface for _ in range(400)}
            self.assertEqual(seen, {r.iface for r in g.routes}, level)
            for _ in range(100):
                dst = ipaddress.ip_address(g._destination())
                self.assertFalse(dst.is_multicast or dst.is_loopback, dst)

    def test_wrong_and_escaped_cost_lives(self):
        g = game.RouterGame(seed=4)
        dst = g.packets[0].dst
        wrong = next(r.iface for r in g.routes if r.iface != g.correct_route(dst).iface)
        out = g.route(wrong)
        self.assertFalse(out.ok)
        self.assertEqual(g.lives, game.LIVES - 1)
        self.assertEqual(g.streak, 0)
        while not g.game_over:
            g.tick(1.0)
        self.assertEqual(g.lives, 0)
        self.assertIn("escapado", g.history[-1].reason)
        self.assertIsNone(g.route("eth0"))
        self.assertEqual(g.tick(1.0), [])

    def test_level_up_changes_table_and_speed(self):
        g = game.RouterGame(seed=9)
        speed1, table1 = g.travel_time, [r.label for r in g.routes]
        for _ in range(game.PER_LEVEL):
            g.route(g.correct_route(g.packets[0].dst).iface)
        self.assertEqual(g.level, 2)
        self.assertLess(g.travel_time, speed1)
        self.assertNotEqual([r.label for r in g.routes], table1)
        self.assertTrue(all(g.correct_route(p.dst) for p in g.packets))   # paquetes válidos para la tabla nueva

    def test_reproducible(self):
        a, b = game.RouterGame(seed=123), game.RouterGame(seed=123)
        self.assertEqual([p.dst for p in a.packets], [p.dst for p in b.packets])
        self.assertEqual([r.label for r in a.routes], [r.label for r in b.routes])


if __name__ == "__main__":
    unittest.main()
