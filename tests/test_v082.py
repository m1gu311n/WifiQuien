"""0.8.2: minijuego sin paquetes solapados y con parón al cambiar de nivel."""

import random
import unittest

from wifiquien import game


class TestNoOverlap(unittest.TestCase):
    def check_gaps(self, g):
        for a, b in zip(g.packets, g.packets[1:]):
            self.assertGreaterEqual(a.progress - b.progress, game.MIN_GAP - 1e-9, (a, b))

    def test_gaps_with_random_player(self):
        """Jugador que acierta, falla o espera al azar, con pasos de tiempo variables: nunca se pisan."""
        for seed in range(40):
            rng = random.Random(seed)
            g = game.RouterGame(seed=seed)
            for _ in range(600):
                g.tick(rng.choice([0.02, 0.05, 0.1, 0.25]))
                self.check_gaps(g)
                if g.packets and rng.random() < 0.35:
                    right = g.correct_route(g.packets[0].dst).iface
                    g.route(right if rng.random() < 0.9 else "wan")
                    self.check_gaps(g)
                if g.game_over:
                    break

    def test_gaps_at_fast_levels(self):
        for level in (5, 8, 12):
            g = game.RouterGame(seed=level, level=level)
            for _ in range(400):
                g.tick(0.05)
                self.check_gaps(g)
                if len(g.packets) >= 3:
                    g.route(g.correct_route(g.packets[0].dst).iface)

    def test_immediate_spawn_after_routing_does_not_stack(self):
        g = game.RouterGame(seed=3)
        g.route(g.correct_route(g.packets[0].dst).iface)      # cinta vacía: sale uno nuevo
        self.assertEqual(len(g.packets), 1)
        g.tick(10)                                             # aunque el temporizador haya vencido
        self.check_gaps(g)


class TestLevelPause(unittest.TestCase):
    def level_up(self, g):
        while g.level == 1:
            g.route(g.correct_route(g.packets[0].dst).iface)

    def test_pause_freezes_everything(self):
        g = game.RouterGame(seed=5)
        self.level_up(g)
        self.assertTrue(g.paused)
        self.assertGreaterEqual(game.LEVEL_PAUSE, 1.0)
        self.assertLessEqual(game.LEVEL_PAUSE, 2.0)
        before = [(p.id, p.progress) for p in g.packets]
        self.assertIsNone(g.route(g.correct_route(g.packets[0].dst).iface))   # no se puede enviar
        g.tick(game.LEVEL_PAUSE / 2)
        self.assertEqual([(p.id, p.progress) for p in g.packets], before)
        self.assertEqual(g.lives, game.LIVES)
        g.tick(game.LEVEL_PAUSE)                       # termina el parón
        self.assertFalse(g.paused)
        g.tick(0.5)
        self.assertGreater(g.packets[0].progress, 0)
        self.assertTrue(g.route(g.correct_route(g.packets[0].dst).iface).ok)

    def test_no_pause_at_start(self):
        self.assertFalse(game.RouterGame(seed=1).paused)


if __name__ == "__main__":
    unittest.main()
