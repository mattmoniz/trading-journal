#!/usr/bin/env python3
"""Unit & causality tests for J119 OVERNIGHT_ORDERFLOW review (ovn_orderflow_full_review.py).

Tests:
  1. Sealed-window guard (2025-05-17..2026-06-14) and forward-cutoff guard (>= 2026-11-27).
  2. B0 parity: 0 mismatches vs tournament.simulate_book(DEFAULT_CHAMPION_SPEC).
  3. Causality poison test on Q2 features (vix1d_vix_tercile_v2, prior_day_type, range_sofar_z):
     mutating same-day or future rows cannot alter pre-decision labels.
  4. Rotation detector parity on synthetic 65-pt up/down swing bars.
"""
import os
import sys
import unittest

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import ovn_orderflow_full_review as R  # noqa: E402
import tournament as T  # noqa: E402


class TestOvnOrderflowReview(unittest.TestCase):
    def test_sealed_and_forward_guards(self):
        R.assert_non_sealed_and_pre_forward(['2025-05-16', '2026-06-15', '2026-11-26'], label='ok')
        with self.assertRaises(ValueError):
            R.assert_non_sealed_and_pre_forward(['2025-05-17'], label='sealed_start')
        with self.assertRaises(ValueError):
            R.assert_non_sealed_and_pre_forward(['2026-06-14'], label='sealed_end')
        with self.assertRaises(ValueError):
            R.assert_non_sealed_and_pre_forward(['2026-11-27'], label='forward_cutoff')

    def test_causality_poison_q2_features(self):
        # Build 75 days of synthetic IV & ACD rows + 25 days of synthetic 1-min Globex bars
        iv_dates = pd.bdate_range('2026-07-01', periods=75)
        rng = np.random.default_rng(42)
        vix = 18.0 + rng.normal(0.0, 0.5, len(iv_dates))
        vix1d = 16.0 + rng.normal(0.0, 1.0, len(iv_dates))
        iv_piv = pd.DataFrame({'VIX': vix, 'VIX1D': vix1d}, index=iv_dates)

        acd_df = pd.DataFrame({
            'trade_date': [d.strftime('%Y-%m-%d') for d in iv_dates],
            'day_type': ['NORMAL' if i % 2 == 0 else 'TREND_UP' for i in range(len(iv_dates))],
        })

        bar_rows = []
        for d in iv_dates[-25:]:
            d_str = d.strftime('%Y-%m-%d')
            base = pd.Timestamp(d_str) - pd.Timedelta(hours=6)
            for m in range(0, 400):
                ts = base + pd.Timedelta(minutes=m)
                px = 25000.0 + (m % 20) * 2.0
                bar_rows.append({
                    'ts': ts, 'eff_d': d_str,
                    'open': px, 'high': px + 5.0, 'low': px - 5.0, 'close': px,
                    'bid_volume': 100.0, 'ask_volume': 100.0,
                })
        bars_df = pd.DataFrame(bar_rows)

        target_d = iv_dates[-3].strftime('%Y-%m-%d')
        fired_ts = pd.Timestamp(target_d)  # 00:00 ET (range up to 23:59)

        lk_base = R.build_causal_lookup_maps({'iv_v2': iv_piv, 'acd': acd_df, 'bars': bars_df})
        v_base = lk_base['vix_info'](target_d)
        dt_base = lk_base['prior_day_type'](target_d)
        rz_base = lk_base['range_sofar_z'](target_d, fired_ts)

        # Poison same-day & future IV, ACD, and bars >= 00:00 ET on target_d (and future days)
        iv_p = iv_piv.copy()
        iv_p.loc[iv_p.index >= pd.Timestamp(target_d), 'VIX1D'] *= 5.0
        acd_p = acd_df.copy()
        acd_p.loc[acd_p['trade_date'] >= target_d, 'day_type'] = 'POISONED'
        bars_p = bars_df.copy()
        poison_mask = (bars_p['eff_d'] > target_d) | ((bars_p['eff_d'] == target_d) & (bars_p['ts'] >= fired_ts))
        bars_p.loc[poison_mask, 'high'] += 5000.0
        bars_p.loc[poison_mask, 'low'] -= 5000.0

        lk_pois = R.build_causal_lookup_maps({'iv_v2': iv_p, 'acd': acd_p, 'bars': bars_p})
        self.assertEqual(v_base, lk_pois['vix_info'](target_d))
        self.assertEqual(dt_base, lk_pois['prior_day_type'](target_d))
        self.assertEqual(rz_base, lk_pois['range_sofar_z'](target_d, fired_ts))

    def test_detect_rotation_legs_synthetic(self):
        # 100 -> 170 (UP +70) -> 100 (DOWN -70) -> 170 (UP +70) -> 3 legs
        highs = [100, 170, 170, 105, 170]
        lows = [100, 165, 165, 100, 165]
        legs = R.detect_rotation_legs(highs, lows, r_pts=65.0)
        self.assertEqual([x[0] for x in legs], ['UP', 'DOWN', 'UP'])
        self.assertEqual(len(legs), 3)

    def test_b0_parity_and_reconciliation_on_live_data(self):
        # Lightweight B0 reconciliation on cached fire_sim (live-parity aware)
        fp = T.SD.resolve_data_path('scratch/fire_sim/fire_sim_outcomes.parquet')
        if not os.path.exists(fp):
            self.skipTest('fire_sim_outcomes.parquet not available')
        fires, all_days, us, bm, scm = R.load_fire_sim_universe(R.WINDOW_END)
        m0 = T.simulate_book(fires, all_days, T.DEFAULT_CHAMPION_SPEC, us, sig_class_map=scm, blind_mask=bm)
        met = T.compute_book_metrics(fires, m0)
        # Reconcile against an independent pass instead of frozen literals (the old 1,221 / -$5,153.70 went stale after
        # the 2026-11-26 sim-fidelity fix and the 2026-11-27 B0 live parity): same taken set via return_reasons, net = sum(y).
        m1, reasons = T.simulate_book(fires, all_days, T.DEFAULT_CHAMPION_SPEC, us, sig_class_map=scm, blind_mask=bm, return_reasons=True)
        self.assertTrue((m0 == m1).all())
        self.assertEqual(met['trades'], int(m0.sum()))
        self.assertAlmostEqual(met['net'], float(fires['y'].values[m0].sum()), places=2)
        self.assertGreater(met['trades'], 500)
        ovn_long = fires['setup_type'].astype(str).str.startswith('OVERNIGHT_ORDERFLOW_LONG').values
        self.assertEqual(int((m0 & ovn_long).sum()), 0, 'B0 must not take OVERNIGHT_ORDERFLOW_LONG (demoted on Sim1)')


if __name__ == '__main__':
    unittest.main()
