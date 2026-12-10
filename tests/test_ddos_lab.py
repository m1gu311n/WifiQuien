"""Laboratorio DDoS educativo (0.9.0): fichas, evaluación de exposición (solo lectura) y autoevaluación.
Comprueba, sobre todo, que NO hay ninguna acción de ataque: el módulo solo explica, detecta y defiende."""

import ast
import unittest
from pathlib import Path

from wifiquien import learn_ddos
from wifiquien.i18n import CATALOGS


class TestDdosCards(unittest.TestCase):
    def test_cards_present_and_structured(self):
        self.assertGreaterEqual(len(learn_ddos.CARDS), 6)
        for c in learn_ddos.CARDS:
            self.assertTrue(c.title.strip())
            self.assertTrue(c.body.strip())

    def test_cards_cover_defense_and_legality(self):
        joined = " ".join(c.title + " " + c.body for c in learn_ddos.CARDS).lower()
        for key in ("pmf", "wpa3", "deautenticación", "detect", "defend", "legal"):
            self.assertIn(key, joined, key)


class TestExposure(unittest.TestCase):
    def test_wpa3_is_ok(self):
        items = learn_ddos.exposure("WPA3-Personal")
        self.assertTrue(any(i.level == "ok" and "WPA3" in i.title for i in items))

    def test_wpa2_is_warned(self):
        items = learn_ddos.exposure("WPA2-PSK")
        self.assertTrue(any(i.level == "ojo" for i in items))

    def test_open_and_wep_are_risk(self):
        self.assertTrue(any(i.level == "riesgo" for i in learn_ddos.exposure("Open")))
        self.assertTrue(any(i.level == "riesgo" for i in learn_ddos.exposure("WEP")))

    def test_unknown_is_info(self):
        self.assertTrue(any(i.level == "info" for i in learn_ddos.exposure(None)))

    def test_wired_adds_ok_note(self):
        items = learn_ddos.exposure("WPA2", wired=True)
        self.assertTrue(any(i.level == "ok" and "cable" in i.title.lower() for i in items))

    def test_busy_channel_adds_info(self):
        items = learn_ddos.exposure("WPA3", neighbors_same_channel=5)
        self.assertTrue(any(i.level == "info" and "canal" in i.title.lower() for i in items))


class TestQuiz(unittest.TestCase):
    def test_quiz_builds_questions(self):
        qs = learn_ddos.quiz()
        self.assertGreaterEqual(len(qs), 5)
        for q in qs:
            self.assertTrue(q.text and q.why)
            self.assertEqual(len(q.options), 4)
            self.assertTrue(0 <= q.correct < len(q.options))


class TestNoAttackCode(unittest.TestCase):
    """El laboratorio es educativo: no debe enviar paquetes, abrir sockets ni lanzar procesos."""

    def test_module_has_no_networking_or_exec(self):
        src = Path(learn_ddos.__file__).read_text(encoding="utf-8")
        tree = ast.parse(src)
        banned_calls = {"socket", "send", "sendto", "connect", "Popen", "system", "sendp", "srp", "deauth"}
        banned_imports = {"socket", "scapy", "subprocess", "os"}
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                for a in n.names:
                    self.assertNotIn(a.name.split(".")[0], banned_imports, a.name)
            if isinstance(n, ast.ImportFrom) and n.module:
                self.assertNotIn(n.module.split(".")[0], banned_imports, n.module)
            if isinstance(n, ast.Call):
                name = getattr(n.func, "attr", getattr(n.func, "id", ""))
                self.assertNotIn(name, banned_calls, name)


class TestDdosEnglish(unittest.TestCase):
    def test_banner_and_labels_translated(self):
        en = CATALOGS["en"]
        for s in ("Laboratorio DDoS", "¿Está protegida tu red?", "Autoevaluación",
                  "Tu wifi usa WPA3", "Tu wifi usa WPA2"):
            self.assertIn(s, en, s)


if __name__ == "__main__":
    unittest.main()
