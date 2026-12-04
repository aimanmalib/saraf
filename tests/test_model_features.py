"""Incremental features (what the contract keeps) equal features recomputed from full history."""
import unittest

from model.data import episode_rows
from model.features import FeatureState, Spec, batch_features
from model.fixed import load_config
from model.policy import Hysteresis


class Features(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = load_config()
        cls.spec = Spec(cls.cfg)

    def test_incremental_equals_batch(self):
        for seed in (11, 12):
            events, xs, _ = episode_rows(self.cfg, seed, 80)
            self.assertEqual(xs, batch_features(self.spec, events))

    def test_features_bounded_and_shaped(self):
        _, xs, _ = episode_rows(self.cfg, 13, 200)
        lim = self.spec.lim
        for x in xs:
            self.assertEqual(len(x), self.spec.n)
            self.assertTrue(all(-lim <= v <= lim for v in x))
            self.assertGreaterEqual(x[1], 0, "volatility EMA is never negative")
            self.assertTrue(0 <= x[3] <= self.spec.one)

    def test_first_event_and_streak(self):
        s = FeatureState(self.spec)
        r = 10**23
        first = s.update((r, r, 10**20, True, 100))
        self.assertEqual(first[0], 0)
        self.assertEqual(first[3], self.spec.one, "first event counts as a full gap")
        second = s.update((r + 10**20, r - 9 * 10**19, 10**20, True, 103))
        self.assertLess(second[0], 0, "selling token0 lowers the token0 price")
        self.assertEqual(second[4], 2 * self.spec.one // self.spec.streak_cap)
        third = s.update((r, r, 10**20, False, 103))
        self.assertEqual(third[4], -(self.spec.one // self.spec.streak_cap))
        self.assertEqual(third[3], 0)


class Hyst(unittest.TestCase):
    def test_needs_confirmations_and_resets(self):
        h = Hysteresis(1, 2)
        self.assertIsNone(h.observe(2))
        self.assertIsNone(h.observe(1), "returning to the current tier clears the candidate")
        self.assertIsNone(h.observe(2))
        self.assertEqual(h.observe(2), 2)
        self.assertIsNone(h.observe(2), "no callback when the tier is unchanged")
        self.assertIsNone(h.observe(0))
        self.assertIsNone(h.observe(1))
        self.assertIsNone(h.observe(0))
        self.assertEqual(h.observe(0), 0)


if __name__ == "__main__":
    unittest.main()
