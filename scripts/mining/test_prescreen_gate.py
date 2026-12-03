"""Tests for scripts/mining/prescreen_gate.py (synthetic only). Run: python -m unittest scripts.mining.test_prescreen_gate"""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import prescreen_gate as G  # noqa: E402


class TestGateZero(unittest.TestCase):
    def test_vacuous_filter_rejected(self):          # Opus row-250 finding: filters 99.6% non-binding
        r = G.dry_check(np.full(300, 6.0), base_fires=1000, kept_fires=996, mde_usd=20.0, horizon_sessions=400)
        self.assertFalse(r['passed'])
        self.assertTrue(any('vacuous' in x for x in r['reasons']))

    def test_unconfirmable_mde_rejected(self):
        r = G.dry_check(np.full(300, 1.0), mde_usd=2.0, horizon_sessions=250)
        self.assertFalse(r['passed'])
        self.assertTrue(any('cannot be confirmed' in x for x in r['reasons']))

    def test_reasonable_candidate_passes_dry(self):
        r = G.dry_check(np.full(300, 6.0), base_fires=1000, kept_fires=400, mde_usd=20.0, horizon_sessions=250)
        self.assertTrue(r['passed'], r['reasons'])

    def test_gross_screen_refuses_without_look(self):
        with self.assertRaises(RuntimeError):
            G.gross_screen(np.ones(100) * 20, 'tick_detector', placebo_mean_gross=np.zeros(50))

    def test_gross_screen_floor_and_placebo(self):
        rng = np.random.default_rng(0)
        ok = G.gross_screen(rng.normal(12, 5, 500), 'tick_detector', placebo_mean_gross=rng.normal(0, 1, 200), look_id=1)
        self.assertTrue(ok['passed'], ok['reasons'])
        low = G.gross_screen(rng.normal(4, 5, 500), 'tick_detector', placebo_mean_gross=rng.normal(0, 1, 200), look_id=1)
        self.assertFalse(low['passed'])
        noplac = G.gross_screen(rng.normal(12, 5, 500), 'tick_detector', look_id=1)
        self.assertFalse(noplac['passed'])


if __name__ == '__main__':
    unittest.main()
