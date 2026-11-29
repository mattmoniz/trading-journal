#!/usr/bin/env python3
"""Unit tests for Part 3 arming predicates (setup_capture_arming.py) and forward tracker (regime_forward.py)."""
import datetime as dt
import json
import os
import sys
import tempfile
import unittest
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import regime_forward as RF  # noqa: E402
import setup_capture_arming as SCA  # noqa: E402
import setup_capture_landing as SCL  # noqa: E402

ET = ZoneInfo('America/New_York')


def _make_bars_for_day(d_str, closes_rth, base_px=20000.0):
    """Build 1-min synthetic bars from 09:30 ET for testing causality."""
    d_obj = dt.date.fromisoformat(d_str)
    ts_list, em_list, o_l, h_l, l_l, c_l, v_l = [], [], [], [], [], [], []
    for k, c in enumerate(closes_rth):
        em = 570 + k
        t_dt = dt.datetime(d_obj.year, d_obj.month, d_obj.day, em // 60, em % 60, 0, tzinfo=ET)
        ts_list.append(int(t_dt.timestamp()))
        em_list.append(em)
        o_l.append(float(c))
        h_l.append(float(c) + 2.0)
        l_l.append(float(c) - 2.0)
        c_l.append(float(c))
        v_l.append(100.0)
    return {
        'ts_sec': np.array(ts_list, dtype=np.int64),
        'et_min': np.array(em_list, dtype=np.int32),
        'open': np.array(o_l, dtype=np.float64),
        'high': np.array(h_l, dtype=np.float64),
        'low': np.array(l_l, dtype=np.float64),
        'close': np.array(c_l, dtype=np.float64),
        'vol': np.array(v_l, dtype=np.float64),
    }


class TestArmPredicates(unittest.TestCase):
    def test_arm_a_predicate_on_hand_built_rows(self):
        df = pd.DataFrame([
            # Should stand down: VALUE_FADE, STOP_TARGET_EXPIRY, EXPANSION, against_expansion=True
            {'bet_class': 'VALUE_FADE', 'sim_exit_model': 'STOP_TARGET_EXPIRY', 'va_ib_regime': 'EXPANSION', 'against_expansion': True},
            # Should stand down: GLOBEX_LEVEL, STOP_TARGET_EXPIRY, EXPANSION, against_expansion=True
            {'bet_class': 'GLOBEX_LEVEL', 'sim_exit_model': 'STOP_TARGET_EXPIRY', 'va_ib_regime': 'EXPANSION', 'against_expansion': True},
            # Kept: WITH expansion (against_expansion=False)
            {'bet_class': 'VALUE_FADE', 'sim_exit_model': 'STOP_TARGET_EXPIRY', 'va_ib_regime': 'EXPANSION', 'against_expansion': False},
            # Kept: BALANCE regime
            {'bet_class': 'VALUE_FADE', 'sim_exit_model': 'STOP_TARGET_EXPIRY', 'va_ib_regime': 'BALANCE', 'against_expansion': True},
            # Kept: non-STOP_TARGET_EXPIRY exit model
            {'bet_class': 'VALUE_FADE', 'sim_exit_model': 'TIMED_STOP_EXPIRY', 'va_ib_regime': 'EXPANSION', 'against_expansion': True},
            # Kept: different bet_class
            {'bet_class': 'CONTINUATION_LEGACY', 'sim_exit_model': 'STOP_TARGET_EXPIRY', 'va_ib_regime': 'EXPANSION', 'against_expansion': True},
        ])
        got = SCA.arm_a_stand_down(df).tolist()
        self.assertEqual(got, [True, True, False, False, False, False])

    def test_arm_b_predicate_on_hand_built_rows(self):
        df = pd.DataFrame([
            # Should stand down: RTH, VALUE_FADE, et_min >= 600, t1_tercile == 3
            {'session': 'RTH', 'bet_class': 'VALUE_FADE', 'et_min': 600, 't1_tercile': 3},
            {'session': 'RTH', 'bet_class': 'VALUE_FADE', 'et_min': 720, 't1_tercile': 3},
            # Kept: before 10:00 ET
            {'session': 'RTH', 'bet_class': 'VALUE_FADE', 'et_min': 599, 't1_tercile': 3},
            # Kept: tercile 2
            {'session': 'RTH', 'bet_class': 'VALUE_FADE', 'et_min': 615, 't1_tercile': 2},
            # Kept: GLOBEX
            {'session': 'GLOBEX', 'bet_class': 'VALUE_FADE', 'et_min': 615, 't1_tercile': 3},
            # Kept: CONTINUATION_LEGACY
            {'session': 'RTH', 'bet_class': 'CONTINUATION_LEGACY', 'et_min': 615, 't1_tercile': 3},
        ])
        got = SCA.arm_b_stand_down(df).tolist()
        self.assertEqual(got, [True, True, False, False, False, False])

    def test_arm_c_predicate_on_hand_built_rows(self):
        df = pd.DataFrame([
            # Should stand down: RTH, CONTINUATION_LEGACY, t0_tercile == 1
            {'session': 'RTH', 'bet_class': 'CONTINUATION_LEGACY', 't0_tercile': 1},
            # Kept: t0_tercile == 2 or 3
            {'session': 'RTH', 'bet_class': 'CONTINUATION_LEGACY', 't0_tercile': 2},
            {'session': 'RTH', 'bet_class': 'CONTINUATION_LEGACY', 't0_tercile': 3},
            # Kept: GLOBEX
            {'session': 'GLOBEX', 'bet_class': 'CONTINUATION_LEGACY', 't0_tercile': 1},
            # Kept: VALUE_FADE
            {'session': 'RTH', 'bet_class': 'VALUE_FADE', 't0_tercile': 1},
        ])
        got = SCA.arm_c_stand_down(df).tolist()
        self.assertEqual(got, [True, False, False, False, False])


class TestRegimeForward(unittest.TestCase):
    def test_causality_poison_future_bars(self):
        # Prior VA = [20000, 20050]; bars 09:30..09:59 inside VA (BALANCE);
        # bars 10:00..10:29 poisoned to 20200 (EXPANSION_UP).
        # A fire at 09:50 ET must see BALANCE, never EXPANSION!
        d_str = '2026-11-30'
        closes_clean = [20025.0] * 25
        closes_poison = [20025.0] * 25 + [20200.0] * 25
        pva = {'val': 20000.0, 'vah': 20050.0, 'poc': 20025.0, 'pdh': 20060.0, 'pdl': 19990.0, 'pdc': 20025.0}

        b_clean = _make_bars_for_day(d_str, closes_clean)
        b_poison = _make_bars_for_day(d_str, closes_poison)

        # Dummy DISCOVERY models
        models = {
            't0': {'features': ['vix1d_vix_pct_v2', 'ovn_rvol_z'], 'target': 'log_rth_norm',
                   'means': {'vix1d_vix_pct_v2': 0.5, 'ovn_rvol_z': 0.0},
                   'stds': {'vix1d_vix_pct_v2': 0.2, 'ovn_rvol_z': 1.0},
                   'beta': [0.0, 0.1, 0.1], 'q33': -0.05, 'q67': 0.05, 'n_disc': 100},
            't1': {'features': ['vix1d_vix_pct_v2', 'ovn_rvol_z', 'or_size_adr', 'early_rvol_z'], 'target': 'log_post10_norm',
                   'means': {'vix1d_vix_pct_v2': 0.5, 'ovn_rvol_z': 0.0, 'or_size_adr': 0.3, 'early_rvol_z': 0.0},
                   'stds': {'vix1d_vix_pct_v2': 0.2, 'ovn_rvol_z': 1.0, 'or_size_adr': 0.1, 'early_rvol_z': 1.0},
                   'beta': [0.0, 0.1, 0.1, 0.1, 0.1], 'q33': -0.05, 'q67': 0.05, 'n_disc': 100},
        }
        fires_df = pd.DataFrame([{
            'id': 9001,
            'session_date': d_str,
            'trade_date': d_str,
            'fired_at': f'{d_str} 09:50:15-05:00',
            'session': 'RTH',
            'origin_status': 'ACTIVE',
            'is_cluster_primary': True,
            'setup_type': 'PD_VAH_FADE_SHORT',
            'bet_class': 'VALUE_FADE',
            'sim_exit_model': 'STOP_TARGET_EXPIRY',
            'is_long': False,
        }])

        ctx_clean = {'bars_by_day': {d_str: b_clean}, 'va_map': {'2026-11-27': pva}, 'iv_piv': None, 'early_close_map': {}}
        ctx_poison = {'bars_by_day': {d_str: b_poison}, 'va_map': {'2026-11-27': pva}, 'iv_piv': None, 'early_close_map': {}}

        rec_clean = RF.tag_forward_fires(fires_df, ctx_clean, models)
        rec_poison = RF.tag_forward_fires(fires_df, ctx_poison, models)
        self.assertEqual(rec_clean[0]['va_ib_regime'], 'BALANCE')
        self.assertEqual(rec_poison[0]['va_ib_regime'], 'BALANCE')
        self.assertEqual(rec_clean[0]['direction_vs_expansion'], rec_poison[0]['direction_vs_expansion'])

    def test_tercile_cutpoints_from_discovery_only(self):
        # DISCOVERY rows have small values (~ -1.0..0.0), CONFIRM rows have huge values (+100.0).
        # Tercile cutpoints MUST come from DISCOVERY only, not CONFIRM!
        rng = np.random.default_rng(42)
        n_disc = 60
        n_conf = 30
        disc = pd.DataFrame({
            'eff_session_date': [f'2024-01-{i+1:02d}' for i in range(n_disc)],
            'split': ['DISCOVERY'] * n_disc,
            'vix1d_vix_pct_v2': rng.uniform(0.0, 1.0, n_disc),
            'ovn_rvol_z': rng.normal(0.0, 1.0, n_disc),
            'or_size_adr': rng.uniform(0.1, 0.5, n_disc),
            'early_rvol_z': rng.normal(0.0, 1.0, n_disc),
            'log_rth_norm': rng.normal(-0.5, 0.2, n_disc),
            'log_post10_norm': rng.normal(-0.7, 0.2, n_disc),
        })
        conf = pd.DataFrame({
            'eff_session_date': [f'2026-07-{i+1:02d}' for i in range(n_conf)],
            'split': ['CONFIRM'] * n_conf,
            'vix1d_vix_pct_v2': np.full(n_conf, 0.9),
            'ovn_rvol_z': np.full(n_conf, 5.0),
            'or_size_adr': np.full(n_conf, 5.0),
            'early_rvol_z': np.full(n_conf, 5.0),
            'log_rth_norm': np.full(n_conf, 100.0),
            'log_post10_norm': np.full(n_conf, 100.0),
        })
        models_disc_only = SCL.fit_t0_t1_models(disc)
        models_with_conf = SCL.fit_t0_t1_models(pd.concat([disc, conf], ignore_index=True))
        self.assertAlmostEqual(models_disc_only['t0']['q33'], models_with_conf['t0']['q33'], places=10)
        self.assertAlmostEqual(models_disc_only['t0']['q67'], models_with_conf['t0']['q67'], places=10)
        self.assertAlmostEqual(models_disc_only['t1']['q33'], models_with_conf['t1']['q33'], places=10)
        self.assertAlmostEqual(models_disc_only['t1']['q67'], models_with_conf['t1']['q67'], places=10)
        self.assertLess(models_with_conf['t0']['q67'], 5.0)

    def test_idempotent_merge_write(self):
        models = {
            't0': {'q33': -0.05, 'q67': 0.08, 'n_disc': 312},
            't1': {'q33': -0.16, 'q67': -0.02, 'n_disc': 312},
        }
        rec1 = {
            'fire_id': 101, 'session_date': '2026-11-27', 'fired_at': '2026-11-27 10:05:00-05:00',
            'would_stand_down_A': True, 'would_stand_down_B': False, 'would_stand_down_C': False,
            'dollars_LIVE': None,
        }
        with tempfile.TemporaryDirectory() as td:
            out_p = os.path.join(td, 'regime_forward.json')
            p1 = RF.merge_and_write_forward_json([rec1], models, out_path=out_p)
            self.assertEqual(p1['n_fires'], 1)
            self.assertEqual(p1['arms']['A']['n_would_stand_down'], 1)
            # Re-run with outcome populated -> idempotent, count stays 1, outcome updates
            rec1_done = dict(rec1, dollars_LIVE=-42.0)
            p2 = RF.merge_and_write_forward_json([rec1_done], models, out_path=out_p)
            self.assertEqual(p2['n_fires'], 1)
            self.assertEqual(p2['arms']['A']['realized_would_stand_down_usd'], -42.0)
            # Re-run again with same record -> still 1
            p3 = RF.merge_and_write_forward_json([rec1_done], models, out_path=out_p)
            self.assertEqual(p3['n_fires'], 1)


class TestLeadsL1L2(unittest.TestCase):
    """Prereg Amendment 4 leads: shared predicates (replay, forward tracker, live-gate parity) + L2 per-setup summary."""

    def test_predicates(self):
        df = pd.DataFrame({'bet_class': ['VALUE_FADE', 'GLOBEX_LEVEL', 'VALUE_FADE', 'CONTINUATION_LEGACY', 'CONTINUATION_LEGACY', 'VALUE_FADE'],
                           'sim_exit_model': ['STOP_TARGET_EXPIRY'] * 5 + ['PLACEHOLDER_TARGET'],
                           'va_ib_regime': ['EXPANSION', 'EXPANSION', 'BALANCE', 'EXPANSION', 'BALANCE', 'EXPANSION'],
                           'session': ['RTH', 'GLOBEX', 'RTH', 'RTH', 'GLOBEX', 'RTH']})
        self.assertEqual(list(SCA.lead_l1_stand_down(df)), [True, True, False, False, False, False])
        self.assertEqual(list(SCA.lead_l2_stand_down(df)), [False, False, False, True, False, False])
        # router (b)+(c): Globex continuation always out; RTH continuation only kept in EXPANSION
        self.assertEqual(list(SCA.router_stand_down(df)), [False, False, False, False, True, False])

    def test_summary_by_setup_type(self):
        import regime_forward as RF
        recs = [{'would_stand_down_L2': True, 'setup_type': 'X', 'dollars_LIVE': -10.0},
                {'would_stand_down_L2': True, 'setup_type': 'X', 'dollars_LIVE': None},
                {'would_stand_down_L1': True, 'dollars_LIVE': 5.0}]
        a = RF.summarize_forward_records(recs)
        self.assertEqual(a['L2']['by_setup_type']['X'], {'n': 2, 'n_with_outcome': 1, 'realized_usd': -10.0})
        self.assertEqual(a['L1']['realized_would_stand_down_usd'], 5.0)


if __name__ == '__main__':
    unittest.main()
