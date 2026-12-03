"""Unit tests for scripts/mining/evidence.py (synthetic only, reads no outcomes). Run: python -m unittest scripts.mining.test_evidence"""
import math
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import evidence as E  # noqa: E402


class TestEvidence(unittest.TestCase):
    def test_predictable_sd_uses_only_past(self):
        x = np.arange(100, dtype=float)
        sd1 = E.predictable_sd(x)
        x2 = x.copy()
        x2[50:] = 1e6                                    # changing the future must not change sd at t <= 50
        sd2 = E.predictable_sd(x2)
        np.testing.assert_allclose(sd1[:51], sd2[:51], equal_nan=True)
        self.assertTrue(np.isnan(sd1[:E.MIN_HISTORY]).all())

    def test_eprocess_is_one_before_history_and_grows_on_edge(self):
        rng = np.random.default_rng(0)
        x, _ = E.synth_day_sums(rng, 1, 400, 6.0, 80.0, 25.0)
        e = E.betting_block5(x[0])
        self.assertEqual(e[0], 1.0)
        self.assertGreater(e[-1], 80)

    def test_betting_block5_null_false_pass_bounded(self):
        rng = np.random.default_rng(42)
        x, _ = E.synth_day_sums(rng, 800, 500, 6.0, 80.0, 0.0, zero_share=0.7, phi=0.4, vol_switch=True)
        rate = float(np.mean(np.max(E.betting_block5(x), axis=1) >= 20))
        self.assertLessEqual(rate, 0.05 + 1.96 * math.sqrt(0.05 * 0.95 / 800))

    def test_negative_edge_never_passes(self):
        rng = np.random.default_rng(7)
        x, _ = E.synth_day_sums(rng, 300, 500, 6.0, 80.0, -5.0)
        self.assertLess(float(np.mean(np.max(E.betting_block5(x), axis=1) >= 20)), 0.01)

    def test_first_crossing_empty(self):
        self.assertEqual(E.first_crossing(np.array([]), 5.0), -1)
        self.assertEqual(list(E.first_crossing(np.zeros((3, 0)), 5.0)), [-1, -1, -1])
        e, _ = E.score_for_payoff(np.ones(8), 'left')           # 8 sessions < one 10-session block
        self.assertEqual(E.first_crossing(e, 80.0), -1)

    def test_cohort_bars_and_ebh(self):
        bars = E.cohort_bars([2, 1, 0.5, 1, 1, 1, 1, 0.5], q=0.10)
        w = E.normalise_weights([2, 1, 0.5, 1, 1, 1, 1, 0.5])
        np.testing.assert_allclose(bars, 8 / (0.10 * w))
        self.assertAlmostEqual(float(np.sum(1.0 / bars)), 0.10)      # union bound spends exactly q
        rej = E.ebh([200, 50, 30, 1, 1, 1, 1, 1], q=0.10)
        # K=8, q=.1: k=1 needs 80, k=2 needs 40, k=3 needs 26.7 -> all three rejected
        self.assertEqual(rej.tolist(), [True, True, True] + [False] * 5)

    def test_cusum_vs_zero_stops_dead_not_alive(self):
        rng = np.random.default_rng(3)
        d = 10 / 80
        alive = rng.standard_normal((400, 3000)) + d
        dead = rng.standard_normal((400, 3000))
        _, sa = E.cusum_vs_zero(alive, d, 16, sd=1.0)
        _, sd_ = E.cusum_vs_zero(dead, d, 16, sd=1.0)
        self.assertGreater(float(np.mean(sd_ >= 0)), 0.99)            # a dead edge is always caught
        self.assertLess(float(np.median(np.where(sd_ >= 0, sd_, 3000))), 200)
        self.assertGreater(float(np.mean(np.where(sa >= 0, sa, 3000))), 500)   # ARL0 ~730 trades at h 16 (design table)

    def test_cusum_reference_is_zero_not_own_mean(self):
        # a steady loser (-0.1 SD) must stop even though its trailing mean is stable (the A0.2 bug)
        rng = np.random.default_rng(5)
        x = rng.standard_normal((200, 2000)) - 0.1
        _, s = E.cusum_vs_zero(x, 0.125, 16, sd=1.0)
        self.assertGreater(float(np.mean(s >= 0)), 0.99)

    def test_placebo_difference(self):
        rng = np.random.default_rng(9)
        real, _ = E.synth_day_sums(rng, 1, 400, 6.0, 80.0, 20.0)
        real = real[0]
        same = real.copy()
        self.assertEqual(float(np.max(E.placebo_difference(real, same))), 1.0)

    # ---- J202 fixes
    def test_nan_gap_does_not_poison_sd(self):
        rng = np.random.default_rng(1)
        x = rng.standard_normal(200)
        x[50] = np.nan
        sd = E.predictable_sd(x)
        self.assertTrue(np.isfinite(sd[60:]).all())

    def test_kwargs_override_does_not_collide(self):
        x = np.random.default_rng(2).standard_normal(300)
        E.betting_block5(x, warmup=2, min_history=5)       # J202: raised TypeError before

    def test_payoff_shape_routing(self):
        self.assertEqual(E.payoff_shape_from_exit(10, 30), 'left')
        self.assertEqual(E.payoff_shape_from_exit(40, 20), 'symmetric_or_right')
        self.assertEqual(E.payoff_shape_from_exit(None, 20), 'left')

    def test_left_score_controls_left_skewed_null(self):
        rng = np.random.default_rng(4)
        x, _ = E.synth_two_point(rng, 1500, 1500, 1, 20.0, 0.95)   # J202 L3: sym score had 17% at bar 20
        e, _ = E.score_for_payoff(x, 'left')
        self.assertLessEqual(float(np.mean(np.max(e, axis=1) >= 20)), 0.05 + 1.96 * (0.05 * 0.95 / 1500) ** 0.5)

    def test_placebo_difference_uses_calibrated_score(self):
        rng = np.random.default_rng(6)
        a, _ = E.synth_day_sums(rng, 1500, 500, 6.0, 80.0, 0.0, zero_share=0.7, phi=0.4, vol_switch=True)
        b, _ = E.synth_day_sums(rng, 1500, 500, 6.0, 80.0, 0.0, zero_share=0.7, phi=0.4, vol_switch=True)
        rate = float(np.mean(np.max(E.placebo_difference(a, b), axis=1) >= 5))
        self.assertLessEqual(rate, 0.2 + 1.96 * (0.2 * 0.8 / 1500) ** 0.5)    # J202: 48% with the day mixture

    def test_cusum_steady_dollar_edge_survives_vol_doubling(self):
        rng = np.random.default_rng(8)
        x = rng.standard_normal((800, 2000)) * 80.0 + 10.0
        x[:, 300:] = (x[:, 300:] - 10.0) * 2.0 + 10.0               # SD $80 -> $160, edge stays +$10
        _, s = E.cusum_vs_zero(x, 10.0, 16)
        early = float(np.mean((s >= 300) & (s < 500)))
        self.assertLess(early, 0.37)          # 0.45 SD-unit / 200-trade SD; 0.32 fast-up; 0.27 true-SD floor (12-02 diagnosis)

    def test_cohort_bars_rejects_bad_weights(self):
        with self.assertRaises(ValueError):
            E.cohort_bars([1.0, 0.0])


if __name__ == '__main__':
    unittest.main()
