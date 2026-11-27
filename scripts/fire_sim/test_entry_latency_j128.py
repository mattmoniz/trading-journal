#!/usr/bin/env python3
"""Unit and live-data invariant tests for J128 entry latency & proposal counterfactuals."""
import os
import sys
import tempfile
import unittest
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MAIN_ROOT = ROOT if os.path.exists(os.path.join(ROOT, '.env')) else '/home/mmoniz/trading-journal'
MSM_DIR = os.path.join(ROOT, 'scripts', 'msm')
for _p in (HERE, MSM_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import missed_fill_gap as M  # noqa: E402
import entry_latency_j128 as J  # noqa: E402


class TestEntryLatencyJ128(unittest.TestCase):
    def test_sealed_and_forward_date_guards(self):
        with self.assertRaises(RuntimeError):
            M.assert_window_clean(['2025-05-17'], 'sealed')
        with self.assertRaises(RuntimeError):
            M.assert_window_clean(['2026-06-14'], 'sealed')
        with self.assertRaises(RuntimeError):
            M.assert_window_clean(['2026-11-27'], 'future')

    def test_blind_stream_poison_isolated(self):
        """Ensure blind SIM_FORWARD_TEST / ODTE_ORB rows are completely stripped of outcomes."""
        intents = pd.DataFrame([
            {
                'id': 1, 'trade_date': '2026-11-18', 'fired_at': '2026-11-18 10:00:00',
                'created_at': '2026-11-18 10:00:10', 'expires_at': '2026-11-18 15:55:00',
                'create_lag_min': 0.16, 'setup_type': 'STOP_SWEEP_LONG', 'origin_status': 'ACTIVE',
                'setup_status': 'RESOLVED', 'suppression_reason': None, 'is_cluster_primary': True,
                'is_rth': True, 'bet_class': 'MARKET_MECHANICS', 'entry_zone_low': 25000.0,
                'entry_zone_high': 25000.0, 'stop_level': 24980.0, 't1_level': 25040.0,
                'price_at_detection': 25000.0, 'entry_order_id': 11, 'client_order_id': 'E1',
                'placed_order_type': 'MARKET', 'side': 'BUY', 'limit_px': None,
                'order_status': 'FILLED', 'filled_quantity': 1, 'broker_entry_px': 25001.0,
                'submitted_at': '2026-11-18 10:00:15', 'last_update_at': '2026-11-18 10:00:16',
                'dur_s': 1.0, 'reject_reason': None, 'info_text': None,
                'skip_reasons': None, 'drift_reason': None, 'drift_would_skip': None, 'drift_r': None,
            },
            {
                'id': 2, 'trade_date': '2026-11-25', 'fired_at': '2026-11-25 10:00:00',
                'created_at': '2026-11-25 10:00:10', 'expires_at': '2026-11-25 15:55:00',
                'create_lag_min': 0.16, 'setup_type': 'ODTE_ORB_LONG', 'origin_status': 'ACTIVE',
                'setup_status': 'RESOLVED', 'suppression_reason': None, 'is_cluster_primary': True,
                'is_rth': True, 'bet_class': 'MARKET_MECHANICS', 'entry_zone_low': 25000.0,
                'entry_zone_high': 25000.0, 'stop_level': 24980.0, 't1_level': 25040.0,
                'price_at_detection': 25000.0, 'entry_order_id': 12, 'client_order_id': 'E2',
                'placed_order_type': 'MARKET', 'side': 'BUY', 'limit_px': None,
                'order_status': 'FILLED', 'filled_quantity': 1, 'broker_entry_px': 25001.0,
                'submitted_at': '2026-11-25 10:00:15', 'last_update_at': '2026-11-25 10:00:16',
                'dur_s': 1.0, 'reject_reason': None, 'info_text': None,
                'skip_reasons': None, 'drift_reason': None, 'drift_would_skip': None, 'drift_r': None,
            },
        ])
        paired = pd.DataFrame([
            {'id': 1, 'd': '2026-11-18', 'setup_type': 'STOP_SWEEP_LONG', 'side': 'BUY',
             'broker_entry_px': 25001.0, 'broker_exit_px': 255000.0, 'broker_exit_kind': 'EXIT'},
            {'id': 2, 'd': '2026-11-25', 'setup_type': 'ODTE_ORB_LONG', 'side': 'BUY',
             'broker_entry_px': 25001.0, 'broker_exit_px': 255000.0, 'broker_exit_kind': 'EXIT'},
        ])
        fs = pd.DataFrame([
            {'id': 1, 'filled_R': True, 'fill_mode_R': 'LIMIT', 'outcome_R': 'TARGET', 'dollars_R': 999999.0,
             'entry_R': 25000.0, 'exit_R': 25040.0, 'filled_LIVE': True, 'fill_mode_LIVE': 'LIMIT',
             'outcome_LIVE': 'TARGET', 'dollars_LIVE': 999999.0, 'entry_LIVE': 25000.0, 'exit_LIVE': 25040.0,
             'sim_exit_model': 'STOP_TARGET_EXPIRY', 'valid_geometry': True, 'entry_kind': 'BAR'},
            {'id': 2, 'filled_R': True, 'fill_mode_R': 'LIMIT', 'outcome_R': 'TARGET', 'dollars_R': 999999.0,
             'entry_R': 25000.0, 'exit_R': 25040.0, 'filled_LIVE': True, 'fill_mode_LIVE': 'LIMIT',
             'outcome_LIVE': 'TARGET', 'dollars_LIVE': 999999.0, 'entry_LIVE': 25000.0, 'exit_LIVE': 25040.0,
             'sim_exit_model': 'STOP_TARGET_EXPIRY', 'valid_geometry': True, 'entry_kind': 'BAR'},
        ])
        df = M.enrich_intents(intents, paired, fs)
        self.assertTrue(df['is_blind'].all())
        self.assertTrue(df['dollars_R'].isna().all())
        self.assertTrue(df['broker_dollars'].isna().all())
        self.assertTrue(df['paired_entry_px'].isna().all())

    def test_marketable_limit_simulator(self):
        sec = np.array([100.0, 101.0, 102.0, 103.0, 120.0])
        px = np.array([20000.0, 20000.5, 20001.0, 19999.75, 20010.0])
        # BUY with K=2 ticks (limit=20000.50), through_ticks=1 requires <= 20000.25 -> hits at t=100.0 (20000.0)
        r1 = J.simulate_marketable_limit(sec, px, 100.0, +1.0, 20000.50, window_s=15.0, through_ticks=1)
        self.assertTrue(r1['filled'])
        self.assertEqual(r1['fill_px'], 20000.0)
        # BUY starting at t=101.0 (px=20000.5) with K=0 (limit=20000.50), through_ticks=1 requires <= 20000.25 -> hits at t=103.0 (19999.75)
        r2 = J.simulate_marketable_limit(sec, px, 101.0, +1.0, 20000.50, window_s=15.0, through_ticks=1)
        self.assertTrue(r2['filled'])
        self.assertEqual(r2['fill_px'], 19999.75)
        # SELL starting at t=103.0 (px=19999.75) with K=0 (limit=19999.75) -> hits at t=120.0 (outside 15s window)
        r3 = J.simulate_marketable_limit(sec, px, 103.0, -1.0, 19999.75, window_s=15.0, through_ticks=1)
        self.assertFalse(r3['filled'])

    def test_resting_limit_with_escalation(self):
        sec = np.array([0.0, 10.0, 90.0, 91.0, 100.0])
        px = np.array([20003.0, 20005.0, 20006.0, 20006.5, 20010.0])
        # BUY limit at 20000.0: at 90s chase=6.0 <= 8.0 -> escalates to MARKET at 91s (20006.5 + 0.5 = 20007.0)
        r_esc = J.simulate_resting_limit_with_escalation(sec, px, 0.0, 300.0, +1.0, 20000.0, timeout_s=90.0, max_chase_pts=8.0, through_ticks=1, market_cross_pts=0.5)
        self.assertEqual(r_esc['mode'], 'ESCALATED_MARKET')
        self.assertAlmostEqual(r_esc['fill_px'], 20007.0)
        # With chase=6.0 > max_chase=4.0 -> blocked from escalating, left resting, never fills -> UNFILLED
        r_blk = J.simulate_resting_limit_with_escalation(sec, px, 0.0, 300.0, +1.0, 20000.0, timeout_s=90.0, max_chase_pts=4.0, through_ticks=1)
        self.assertEqual(r_blk['mode'], 'UNFILLED')
        self.assertFalse(r_blk['filled'])
        # If T1=20005.0 is hit at t=10s before limit fills -> T1_MISSED
        r_t1 = J.simulate_resting_limit_with_escalation(sec, px, 0.0, 300.0, +1.0, 20000.0, t1_px=20005.0, timeout_s=90.0, max_chase_pts=8.0, through_ticks=1)
        self.assertEqual(r_t1['mode'], 'T1_MISSED')
        self.assertFalse(r_t1['filled'])

    def test_causal_rolling_threshold_no_lookahead(self):
        vals = np.array([1.0] * 20 + [10.0, 0.5, 100.0])
        dates = np.array(['2026-10-19'] * len(vals))
        flags = J.causal_rolling_threshold_mask(vals, dates, q=0.75, min_prior=20, window=60)
        # First 20 warm-up must all be False
        self.assertFalse(flags[:20].any())
        # Index 20 (10.0 > 1.0) True; index 21 (0.5) False; index 22 (100.0) True
        self.assertTrue(flags[20])
        self.assertFalse(flags[21])
        self.assertTrue(flags[22])

    def test_live_data_invariants_and_closure(self):
        with tempfile.TemporaryDirectory() as td:
            out = J.run_all(
                out_json=os.path.join(td, 'j128.json'),
                out_md=os.path.join(td, 'j128.md'),
            )
            ov = out['overall_market_direct']
            self.assertEqual(ov['n'], 281)
            self.assertLess(ov['closure_max_abs_err'], 1e-4)
            # Reconcile to J122 c1_R sum (~ -3004.64 on post-Oct 19 non-blind MARKET_DIRECT)
            self.assertAlmostEqual(ov['drifts']['c1_R_usd']['sum'], -3004.64, places=2)
            self.assertEqual(out['proposals']['escalated_m_context']['n'], 24)
            self.assertAlmostEqual(out['proposals']['escalated_m_context']['drifts']['c1_R_usd']['sum'], -481.0, places=2)


if __name__ == '__main__':
    unittest.main()
