#!/usr/bin/env python3
"""Unit and invariant tests for scripts/fire_sim/missed_fill_gap.py (J122)."""
import os
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import missed_fill_gap as MFG  # noqa: E402


class TestMissedFillGap(unittest.TestCase):
    def test_sealed_and_forward_date_guards(self):
        with self.assertRaises(RuntimeError):
            MFG.assert_window_clean(['2026-10-12', '2025-06-01'], 'sealed_test')
        with self.assertRaises(RuntimeError):
            MFG.assert_window_clean(['2026-10-12', '2026-11-27'], 'forward_test')
        with self.assertRaises(RuntimeError):
            MFG.assert_window_clean(['2026-10-11'], 'pre_window_test')
        MFG.assert_window_clean(['2026-10-12', '2026-11-26'], 'valid_test')

    def test_blind_stream_poison_does_not_leak_into_q2_q3_q4(self):
        intents = pd.DataFrame([
            {
                'id': 1, 'trade_date': '2026-11-20', 'fired_at': '2026-11-20 10:00:00',
                'created_at': '2026-11-20 10:00:05', 'expires_at': '2026-11-20 15:55:00',
                'create_lag_min': 0.1, 'setup_type': 'PD_HIGH_FADE_SHORT',
                'origin_status': 'ACTIVE', 'setup_status': 'RESOLVED',
                'suppression_reason': None, 'is_cluster_primary': True, 'is_rth': True,
                'bet_class': 'VALUE_FADE', 'entry_zone_low': 20000.0, 'entry_zone_high': 20000.0,
                'stop_level': 20020.0, 't1_level': 19980.0, 'price_at_detection': 20000.0,
                'entry_order_id': 10, 'client_order_id': 'E1', 'placed_order_type': 'LIMIT',
                'side': 'SELL', 'limit_px': 20000.0, 'order_status': 'FILLED',
                'filled_quantity': 1, 'broker_entry_px': 20000.0,
                'submitted_at': '2026-11-20 10:00:06', 'last_update_at': '2026-11-20 10:00:10',
                'dur_s': 4.0, 'reject_reason': None, 'info_text': None,
                'skip_reasons': None, 'drift_reason': None, 'drift_would_skip': None, 'drift_r': None,
            },
            {
                'id': 2, 'trade_date': '2026-11-24', 'fired_at': '2026-11-24 10:00:00',
                'created_at': '2026-11-24 10:00:05', 'expires_at': '2026-11-24 15:55:00',
                'create_lag_min': 0.1, 'setup_type': 'PD_LOW_FADE_SHORT',
                'origin_status': 'ACTIVE', 'setup_status': 'RESOLVED',
                'suppression_reason': None, 'is_cluster_primary': True, 'is_rth': True,
                'bet_class': 'VALUE_FADE', 'entry_zone_low': 20000.0, 'entry_zone_high': 20000.0,
                'stop_level': 20020.0, 't1_level': 19980.0, 'price_at_detection': 20000.0,
                'entry_order_id': 11, 'client_order_id': 'E2', 'placed_order_type': 'LIMIT',
                'side': 'SELL', 'limit_px': 20000.0, 'order_status': 'FILLED',
                'filled_quantity': 1, 'broker_entry_px': 20000.0,
                'submitted_at': '2026-11-24 10:00:06', 'last_update_at': '2026-11-24 10:00:10',
                'dur_s': 4.0, 'reject_reason': None, 'info_text': None,
                'skip_reasons': None, 'drift_reason': None, 'drift_would_skip': None, 'drift_r': None,
            },
            {
                'id': 3, 'trade_date': '2026-11-25', 'fired_at': '2026-11-25 10:05:00',
                'created_at': '2026-11-25 10:05:05', 'expires_at': '2026-11-25 15:55:00',
                'create_lag_min': 0.1, 'setup_type': 'ODTE_ORB_LONG',
                'origin_status': 'ACTIVE', 'setup_status': 'RESOLVED',
                'suppression_reason': None, 'is_cluster_primary': True, 'is_rth': True,
                'bet_class': 'MARKET_MECHANICS', 'entry_zone_low': 20000.0, 'entry_zone_high': 20000.0,
                'stop_level': 19980.0, 't1_level': 25000.0, 'price_at_detection': 20000.0,
                'entry_order_id': None, 'client_order_id': None, 'placed_order_type': None,
                'side': None, 'limit_px': None, 'order_status': None,
                'filled_quantity': 0, 'broker_entry_px': None,
                'submitted_at': None, 'last_update_at': None,
                'dur_s': None, 'reject_reason': None, 'info_text': None,
                'skip_reasons': 'setup_id=3 kill switch not armed',
                'drift_reason': None, 'drift_would_skip': None, 'drift_r': None,
            },
        ])
        paired = pd.DataFrame([
            {'id': 1, 'd': '2026-11-20', 'setup_type': 'PD_HIGH_FADE_SHORT', 'side': 'SELL', 'broker_entry_px': 20000.0, 'broker_exit_px': 19980.0, 'broker_exit_kind': 'EXIT'},
            {'id': 2, 'd': '2026-11-24', 'setup_type': 'PD_LOW_FADE_SHORT', 'side': 'SELL', 'broker_entry_px': 20000.0, 'broker_exit_px': 10000.0, 'broker_exit_kind': 'EXIT'},
        ])
        fs = pd.DataFrame([
            {'id': 1, 'filled_R': True, 'fill_mode_R': 'LIMIT', 'outcome_R': 'TARGET_HIT', 'dollars_R': 38.0, 'entry_R': 20000.0, 'exit_R': 19980.0, 'filled_LIVE': True, 'fill_mode_LIVE': 'LIMIT', 'outcome_LIVE': 'TARGET_HIT', 'dollars_LIVE': 38.0, 'entry_LIVE': 20000.0, 'exit_LIVE': 19980.0, 'sim_exit_model': 'STOP_TARGET_EXPIRY', 'valid_geometry': True, 'entry_kind': 'OUTSIDE'},
            {'id': 2, 'filled_R': True, 'fill_mode_R': 'LIMIT', 'outcome_R': 'TARGET_HIT', 'dollars_R': 999999.0, 'entry_R': 20000.0, 'exit_R': 10000.0, 'filled_LIVE': True, 'fill_mode_LIVE': 'LIMIT', 'outcome_LIVE': 'TARGET_HIT', 'dollars_LIVE': 999999.0, 'entry_LIVE': 20000.0, 'exit_LIVE': 10000.0, 'sim_exit_model': 'STOP_TARGET_EXPIRY', 'valid_geometry': True, 'entry_kind': 'OUTSIDE'},
            {'id': 3, 'filled_R': True, 'fill_mode_R': 'IMMEDIATE', 'outcome_R': 'STOP_HIT', 'dollars_R': -999999.0, 'entry_R': 20000.0, 'exit_R': 19980.0, 'filled_LIVE': True, 'fill_mode_LIVE': 'IMMEDIATE', 'outcome_LIVE': 'STOP_HIT', 'dollars_LIVE': -999999.0, 'entry_LIVE': 20000.0, 'exit_LIVE': 19980.0, 'sim_exit_model': 'TIMED_STOP_EXPIRY', 'valid_geometry': True, 'entry_kind': 'INSIDE'},
        ])
        df = MFG.enrich_intents(intents, paired, fs)
        self.assertEqual(df['is_blind'].tolist(), [False, True, True])
        self.assertTrue(pd.isna(df.loc[1, 'dollars_R']))
        self.assertTrue(pd.isna(df.loc[1, 'broker_dollars']))
        self.assertTrue(pd.isna(df.loc[2, 'dollars_R']))

        q2 = MFG.build_q2(df)
        q3 = MFG.build_q3(df)
        self.assertEqual(q2['non_blind_active_total'], 1)
        self.assertEqual(q3['totals_R_band']['sim1_as_filled_dollars'], 38.0)
        self.assertEqual(q3['totals_R_band']['sim1_like_fire_sim_R_dollars'], 38.0)
        self.assertEqual(q3['totals_R_band']['closure_error'], 0.0)

    def test_categorize_skip_reason(self):
        self.assertEqual(
            MFG.categorize_skip_reason('setup_id=1 daily loss limit: 1 trade(s) without broker P&L [NOT a loss-limit breach; cause: EXIT_RETIRED_BROKER_FLAT]', 0.1, None, '2026-11-10'),
            'DLL_MISSING_PNL_EXIT_RETIRED',
        )
        self.assertEqual(
            MFG.categorize_skip_reason('setup_id=2 daily loss limit: daily broker loss -1050 reached limit -1000', 0.1, None, '2026-11-10'),
            'DLL_DAILY_LOSS_LIMIT',
        )
        self.assertEqual(
            MFG.categorize_skip_reason(None, 4.2, None, '2026-11-10'),
            'TOO_OLD_UNLOGGED_LAG_GT3M',
        )
        self.assertEqual(
            MFG.categorize_skip_reason(np.nan, 0.2, None, '2026-10-15'),
            'UNLOGGED_PRE_FIX_OUTAGE_OR_DISARMED',
        )

    def test_live_data_invariants_and_closure(self):
        with tempfile.TemporaryDirectory() as td:
            out_json = os.path.join(td, 'out.json')
            out_md = os.path.join(td, 'out.md')
            res = MFG.run_all(out_json=out_json, out_md=out_md)
        q1 = res['Q1']
        c = q1['overall_counts']
        self.assertEqual(c['FILLED'] + c['PLACED_UNFILLED'] + c['NOT_PLACED'], q1['active_cohort_total'])
        self.assertGreaterEqual(q1['active_cohort_total'], 914)
        t3 = res['Q3']['totals_R_band']
        self.assertLessEqual(abs(t3['closure_error']), 0.02)


if __name__ == '__main__':
    unittest.main(verbosity=2)
