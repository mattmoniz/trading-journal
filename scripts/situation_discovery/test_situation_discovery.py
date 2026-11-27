#!/usr/bin/env python3
"""Unit tests for J125 Situation Discovery (causality, sealed guard, BH FDR, K-selection, placebo)."""
import os
import sys
import unittest

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import build_minute_states as BMS  # noqa: E402
import cluster_discovery as CD  # noqa: E402
import evaluate_confirm as EC  # noqa: E402


class TestSituationDiscovery(unittest.TestCase):
    def test_sealed_and_post_cutoff_refusal(self):
        with self.assertRaises(ValueError):
            BMS.assert_no_sealed_or_future(['2025-05-16', '2025-05-17'])
        with self.assertRaises(ValueError):
            BMS.assert_no_sealed_or_future(['2026-06-14'])
        with self.assertRaises(ValueError):
            BMS.assert_no_sealed_or_future(['2026-11-26'])
        with self.assertRaises(ValueError):
            BMS.assert_no_sealed_or_future(['2026-11-27'])
        BMS.assert_no_sealed_or_future(['2023-03-07', '2025-05-16', '2026-06-15', '2026-11-25'])

    def test_causal_1sec_no_bfill_leak(self):
        # Ticks start only at sec=100; sec=0..99 must remain NaN (no backward fill from sec=100)
        df = pd.DataFrame({'sec': [100.2, 120.5], 'price': [20000.0, 20010.0]})
        arr = BMS.build_1sec_last_prices(df, n_secs=200)
        self.assertTrue(np.all(np.isnan(arr[:100])))
        self.assertEqual(arr[100], 20000.0)
        self.assertEqual(arr[119], 20000.0)
        self.assertEqual(arr[120], 20010.0)
        self.assertEqual(arr[199], 20010.0)

    def test_outcome_free_discovery_guard_and_k_selection(self):
        # Synthetic DISCOVERY + CONFIRM minutes with 5 clean clusters in RTH
        rng = np.random.default_rng(42)
        rows = []
        dates = [f'2023-04-{d:02d}' for d in range(1, 21)]
        for i_d, d in enumerate(dates):
            split = 'DISCOVERY' if i_d < 10 else 'CONFIRM'
            for m in range(930, 1080):
                grp = (m - 930) // 30
                base = np.zeros(len(BMS.FEATURE_COLS))
                base[0] = (grp - 2) * 1.8
                base[5] = (2 - grp) * 1.5
                base[6] = (m - 930) / 389.0
                vals = base + rng.normal(0, 0.2, size=len(BMS.FEATURE_COLS))
                row = {'eff_session_date': d, 'sess_min': m, 'sess': 'RTH', 'split': split}
                for col, v in zip(BMS.FEATURE_COLS, vals):
                    row[col] = float(v)
                rows.append(row)
        df = pd.DataFrame(rows)
        res = CD.select_and_fit_track(df, 'RTH')
        self.assertTrue(res['winner']['admissible'])
        self.assertEqual(res['winner']['k'], 5)
        self.assertGreater(res['winner']['ari_mean'], 0.8)

    def test_benjamini_hochberg_step_up(self):
        pvals = [0.001, 0.015, 0.04, 0.25, 0.80]
        res = EC.benjamini_hochberg(pvals, q=0.10)
        # m=5: ranks 1..5 thresholds 0.02, 0.04, 0.06, 0.08, 0.10 -> first 3 pass!
        self.assertTrue(res[0][1])
        self.assertTrue(res[1][1])
        self.assertTrue(res[2][1])
        self.assertFalse(res[3][1])
        self.assertFalse(res[4][1])

    def test_day_blocked_two_sided_bootstrap(self):
        rng = np.random.default_rng(7)
        dates = np.repeat([f'2024-08-{d:02d}' for d in range(1, 31)], 10)
        pos_vals = rng.normal(5.0, 2.0, size=len(dates))
        st = EC.day_blocked_stats_two_sided(dates, pos_vals, n_boot=500, seed=7)
        self.assertGreater(st['mean'], 3.0)
        self.assertLess(st['p_two_sided'], 0.01)


if __name__ == '__main__':
    unittest.main()
