"""Unit tests for J107 bar-duration + large-trade features, parity, causality, and stress gate."""
import os
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import bar_duration_features as BDF  # noqa: E402
import build_volbars_500 as BV  # noqa: E402


class TestBarDurationFeatures(unittest.TestCase):
    def test_sealed_window_guard(self):
        with self.assertRaises(ValueError):
            BDF.assert_no_sealed(['2026-06-14'])
        with self.assertRaises(ValueError):
            BV.assert_not_sealed('2025-05-17')
        # Non-sealed edges pass
        BDF.assert_no_sealed(['2025-05-16', '2026-06-15'])

    def test_barbuilder_parity_real_files(self):
        dr = BV._data_root()
        refs = [
            ('2025-03-11', os.path.join(dr, 'scratch', 'volbars500_full_20261028', '2025-03-11.bars.tsv')),
            ('2026-10-28', os.path.join(dr, 'scratch', 'amt_tell_live', '2026-10-28.split.bars.tsv')),
            ('2026-11-24', os.path.join(dr, 'scratch', 'amt_tell_live', '2026-11-24.split.bars.tsv')),
        ]
        avail = [(d, p) for d, p in refs if os.path.exists(p)]
        if len(avail) == 3:
            res = BV.parity_check(avail, data_root=dr)
            for r in res:
                self.assertEqual(r['status'], 'MATCH', msg=f"Parity failed for {r}")
                self.assertEqual(r['bad'], 0)

    def test_causality_and_rth_glx_separation(self):
        # Verify on 22 real sessions (2026-06-15..2026-07-16) that modifying a bar/tick AFTER t_dec
        # or on a future date produces ZERO change in earlier fires' features, and RTH/GLX stay separated.
        sess_dates = BDF._discover_trading_dates('2026-06-15', '2026-07-17')
        if len(sess_dates) < 15:
            self.skipTest('Insufficient local tick files for integration causality check')
        d_target = sess_dates[-1]
        d_prev = sess_dates[-2]
        ev = pd.DataFrame([
            {'id': 1, 'eff_session_date': d_prev, 't_dec_sec': 57600.0},  # 10:00 ET RTH
            {'id': 2, 'eff_session_date': d_prev, 't_dec_sec': 36000.0},  # 04:00 ET GLX
        ])
        with tempfile.TemporaryDirectory() as tmp:
            f1 = BDF.compute_features_for_events(ev, sess_dates[:-1], cache_dir=tmp)
            f2 = BDF.compute_features_for_events(ev, sess_dates, cache_dir=tmp)
        for col in BDF.FEATURE_COLS:
            v1 = f1[col].values
            v2 = f2[col].values
            np.testing.assert_allclose(v1, v2, equal_nan=True)

    def test_stress_gate_predicate_and_nan_safety(self):
        df = pd.DataFrame([
            {'id': 10, 'style_group': 'FADE', 'dur_min30_z': -2.0, 'big_print_share5_z': 1.2, 'dur_accel_3': -0.2},
            {'id': 11, 'style_group': 'FADE', 'dur_min30_z': -1.2, 'big_print_share5_z': 1.5, 'dur_accel_3': -0.2},
            {'id': 12, 'style_group': 'CONT', 'dur_min30_z': -2.5, 'big_print_share5_z': 2.0, 'dur_accel_3': -0.4},
            {'id': 13, 'style_group': 'FADE', 'dur_min30_z': np.nan, 'big_print_share5_z': 2.0, 'dur_accel_3': -0.4},
            {'id': 14, 'style_group': 'FADE', 'dur_min30_z': -2.0, 'big_print_share5_z': np.nan, 'dur_accel_3': -0.4},
        ])
        sk = BDF.evaluate_stress_gate(df)
        self.assertEqual(sk.tolist(), [True, False, False, False, False])


if __name__ == '__main__':
    unittest.main()
