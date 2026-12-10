"""Ruta de aprendizaje por temas (0.9.0): cobertura de fichas, tests por tema, progreso y certificado."""

import unittest

from wifiquien import certificate, curriculum, study
from wifiquien.i18n import CATALOGS
from wifiquien.learn import LearnContext


class FakeStore:
    def __init__(self):
        self.d = {}

    def get_setting(self, k, default=None):
        return self.d.get(k, default)

    def set_setting(self, k, v):
        self.d[k] = v


class TestTopics(unittest.TestCase):
    def test_every_card_is_in_one_topic(self):
        titles = {c.title for c in study.cards(LearnContext())}
        mapped = [t for tp in curriculum.TOPICS for t in tp.lessons]
        self.assertEqual(len(mapped), len(set(mapped)), "una ficha en dos temas")
        self.assertEqual(set(mapped), titles, "fichas sin tema o inventadas")

    def test_each_topic_has_lessons_and_quiz(self):
        ctx = LearnContext()
        for tp in curriculum.TOPICS:
            self.assertEqual(len(curriculum.lessons(tp, ctx)), len(tp.lessons))
            self.assertGreaterEqual(len(curriculum.topic_quiz(tp, seed=1)), 1)

    def test_one_topic_requires_lab(self):
        self.assertTrue(any(tp.needs_lab for tp in curriculum.TOPICS))


class TestProgress(unittest.TestCase):
    def test_flow_to_complete(self):
        st = FakeStore()
        p = curriculum.load_progress(st)
        self.assertFalse(p.complete)
        self.assertEqual(p.percent, 0)
        for tp in curriculum.TOPICS:
            curriculum.mark_topic_done(st, tp.id)
        p = curriculum.load_progress(st)
        self.assertFalse(p.complete, "faltaba la práctica de laboratorio")
        curriculum.mark_lab_done(st)
        p = curriculum.load_progress(st)
        self.assertTrue(p.complete)
        self.assertEqual(p.percent, 100)

    def test_reset(self):
        st = FakeStore()
        curriculum.mark_topic_done(st, curriculum.TOPICS[0].id)
        curriculum.mark_lab_done(st)
        curriculum.reset_progress(st)
        p = curriculum.load_progress(st)
        self.assertEqual(p.topics_done, 0)
        self.assertFalse(p.lab_done)

    def test_unknown_topic_ignored(self):
        st = FakeStore()
        curriculum.mark_topic_done(st, "no-existe")
        self.assertEqual(curriculum.load_progress(st).topics_done, 0)

    def test_pass_ratio(self):
        self.assertTrue(curriculum.passed(5, 6))
        self.assertFalse(curriculum.passed(4, 6))
        self.assertFalse(curriculum.passed(0, 0))


class TestCertificate(unittest.TestCase):
    def test_html_has_name_topics_and_code(self):
        html = certificate.html_certificate("Ada Lovelace", "2026-01-02")
        self.assertIn("Ada Lovelace", html)
        for tp in curriculum.TOPICS:
            self.assertIn(tp.name, html)
        self.assertIn(certificate.verification_code("Ada Lovelace", "2026-01-02"), html)

    def test_code_is_stable_and_specific(self):
        a = certificate.verification_code("Ada", "2026-01-02")
        self.assertEqual(a, certificate.verification_code("Ada", "2026-01-02"))
        self.assertNotEqual(a, certificate.verification_code("Bob", "2026-01-02"))


class TestNoVocationalFraming(unittest.TestCase):
    """La interfaz ya no debe enfocarse en SMR/ASIR ni 'grado medio/superior'."""

    def test_level_labels_are_neutral(self):
        self.assertEqual(study.level_label("RL"), "Básico")
        self.assertEqual(study.level_label("PAR"), "Avanzado")

    def test_english_has_new_strings(self):
        en = CATALOGS["en"]
        for s in ("Ruta de aprendizaje", "Descargar certificado", "Tu ruta de aprendizaje de redes",
                  "Nivel básico", "Nivel avanzado"):
            self.assertIn(s, en, s)


if __name__ == "__main__":
    unittest.main()
