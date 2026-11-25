"""Unit tests for first_two_tell.py on synthetic sessions."""
import os
import sys
import unittest

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import first_two_tell as ftt


def _make_synthetic_df(rows_spec):
    """Build synthetic DataFrame with all columns needed by compute_payoff_geometry / classify / simulate."""
    rows = []
    for idx, spec in enumerate(rows_spec, start=1):
        d = spec.get('eff_session_date', '2026-08-03')
        fired_at = spec.get('fired_at', f'{d} 09:30:00')
        t_entry = float(spec.get('t_entry_LIVE', 55800.0))
        dt_sec = float(spec.get('dt_sec', 300.0))
        t_exit = t_entry + dt_sec
        is_long = int(spec.get('is_long', 1))
        entry_ref = float(spec.get('entry_ref', 20000.0))
        stop_level = float(spec.get('stop_level', 19990.0 if is_long == 1 else 20010.0))
        r_pts = abs(entry_ref - stop_level)
        mfe_r = float(spec.get('mfe_R', 0.2))
        pnl_r = float(spec.get('pnl_R', -1.0))
        exit_live = entry_ref + (1.0 if is_long == 1 else -1.0) * pnl_r * r_pts

        rows.append({
            'id': spec.get('id', idx),
            'eff_session_date': d,
            'session_date': d,
            'session': spec.get('session', 'RTH'),
            'sess': spec.get('sess', 'RTH'),
            'fired_at': fired_at,
            'fired_ts': pd.Timestamp(fired_at),
            'exit_abs': pd.Timestamp(spec['exit_abs']) if 'exit_abs' in spec else (pd.Timestamp(fired_at) + pd.Timedelta(seconds=dt_sec)),
            'is_long': is_long,
            'price_at_detection': entry_ref,
            'stop_level': stop_level,
            'entry_zone_low': entry_ref - 1.0,
            'entry_zone_high': entry_ref + 1.0,
            'entry_LIVE': entry_ref,
            'exit_LIVE': exit_live,
            't_entry_LIVE': t_entry,
            't_exit_LIVE': t_exit,
            'mfe_pts_LIVE': mfe_r * r_pts,
            'filled_LIVE': spec.get('filled_LIVE', True),
            'outcome_LIVE': spec.get('outcome_LIVE', 'STOP_HIT'),
            'dollars_LIVE': float(spec.get('dollars_LIVE', pnl_r * r_pts * 2.0 - 2.0)),
            'y': float(spec.get('dollars_LIVE', pnl_r * r_pts * 2.0 - 2.0)),
            'kind': spec.get('kind', 'LEVEL'),
            'bet_class': spec.get('bet_class', 'VALUE_FADE'),
            'switching_family': spec.get('switching_family', 'LEVEL|VALUE_FADE'),
            'dist_pool': spec.get('dist_pool', 'LEVEL|VALUE_FADE|RTH'),
            'unit_session': spec.get('unit_session', f'PD_VAH|{d}|RTH'),
        })
    return ftt.compute_payoff_geometry(pd.DataFrame(rows))


class TestFirstTwoTell(unittest.TestCase):
    def test_classification_partition(self):
        df = _make_synthetic_df([
            {'id': 1, 'filled_LIVE': False, 'outcome_LIVE': 'UNFILLED', 'dollars_LIVE': 0.0},
            {'id': 2, 'filled_LIVE': True, 'outcome_LIVE': 'TARGET_HIT', 'mfe_R': 2.0, 'pnl_R': 2.0},
            {'id': 3, 'filled_LIVE': True, 'outcome_LIVE': 'STOP_HIT', 'mfe_R': 1.1, 'pnl_R': -1.0},  # mfe >= 1R -> WORKED
            {'id': 4, 'filled_LIVE': True, 'outcome_LIVE': 'STOP_HIT', 'mfe_R': 0.3, 'pnl_R': -1.0},  # LOSS
            {'id': 5, 'filled_LIVE': True, 'outcome_LIVE': 'TIME_EXPIRED', 'mfe_R': 0.2, 'pnl_R': 0.1},  # NEUTRAL
            {'id': 6, 'filled_LIVE': True, 'outcome_LIVE': 'TIME_EXPIRED', 'mfe_R': 0.5, 'pnl_R': 0.3},  # WORKED
            {'id': 7, 'filled_LIVE': True, 'outcome_LIVE': 'TIME_EXPIRED', 'mfe_R': 0.2, 'pnl_R': -0.3},  # LOSS
        ])
        self.assertEqual(
            df['base_class'].tolist(),
            ['NEUTRAL', 'WORKED', 'WORKED', 'LOSS', 'NEUTRAL', 'WORKED', 'LOSS'],
        )

    def test_cold_start_n_prior_losses_15(self):
        # 15 prior losses on earlier days, then 1 fast low-MFE loss -> must be FAIR-FIGHT for first 15, RUN_OVER on 16th
        specs = []
        for k in range(15):
            d = f'2026-07-{10 + k:02d}'
            specs.append({
                'id': k + 1,
                'eff_session_date': d,
                'fired_at': f'{d} 09:30:00',
                'exit_abs': f'{d} 09:35:00',
                'outcome_LIVE': 'STOP_HIT',
                'mfe_R': 0.5 if k < 10 else 0.1,
                'dt_sec': 300.0 if k < 10 else 60.0,
                'pnl_R': -1.0,
            })
        # 16th loss: very low MFE (0.01 < P50) and very fast (10s <= P33)
        specs.append({
            'id': 16,
            'eff_session_date': '2026-07-28',
            'fired_at': '2026-07-28 09:30:00',
            'exit_abs': '2026-07-28 09:30:10',
            'outcome_LIVE': 'STOP_HIT',
            'mfe_R': 0.01,
            'dt_sec': 10.0,
            'pnl_R': -1.0,
        })
        df = _make_synthetic_df(specs)
        res = ftt.classify_signals_causally(df)
        self.assertTrue(all(c == 'FAIR-FIGHT' for c in res['sig_class_2d'].iloc[:15]))
        self.assertEqual(res['sig_class_2d'].iloc[15], 'RUN_OVER')
        self.assertEqual(res['sig_class_1d'].iloc[15], 'RUN_OVER')

    def test_resolution_order_second_resolves_before_first_and_open_untouched_and_zero_blocked(self):
        # #1 fires 09:30, exits 10:30 (still open at 09:45)
        # #2 fires 09:35, exits 09:40 as RUN_OVER (resolves BEFORE #1!)
        # #3 fires 09:38, exits 10:00 (already open before #2 resolves -> untouched!)
        # #4 fires 09:45, exits 09:50 -> sees #2 resolved as RUN_OVER -> BLOCKED ($0)!
        df = _make_synthetic_df([
            {'id': 1, 'fired_at': '2026-08-03 09:30:00', 'exit_abs': '2026-08-03 10:30:00', 'dollars_LIVE': 100.0, 'outcome_LIVE': 'TARGET_HIT', 'mfe_R': 2.0, 'pnl_R': 2.0},
            {'id': 2, 'fired_at': '2026-08-03 09:35:00', 'exit_abs': '2026-08-03 09:40:00', 'dollars_LIVE': -50.0, 'outcome_LIVE': 'STOP_HIT', 'mfe_R': 0.05, 'pnl_R': -1.0},
            {'id': 3, 'fired_at': '2026-08-03 09:38:00', 'exit_abs': '2026-08-03 10:00:00', 'dollars_LIVE': 80.0, 'outcome_LIVE': 'TARGET_HIT', 'mfe_R': 1.5, 'pnl_R': 1.5},
            {'id': 4, 'fired_at': '2026-08-03 09:45:00', 'exit_abs': '2026-08-03 09:50:00', 'dollars_LIVE': -40.0, 'outcome_LIVE': 'STOP_HIT', 'mfe_R': 0.1, 'pnl_R': -1.0},
        ])
        df['sig_class_2d'] = ['WORKED', 'RUN_OVER', 'WORKED', 'FAIR-FIGHT']
        sim = ftt.simulate_unit_session_arms(df, 'unit_session', sig_class_col='sig_class_2d')
        # #1, #2, #3 are NOT blocked; #4 IS blocked by BASE_PLUS_RO1 and RO1_ONLY, scoring $0
        self.assertEqual(sim['blocked_BASE_PLUS_RO1'].tolist(), [False, False, False, True])
        self.assertEqual(sim['dollars_BASE_PLUS_RO1'].tolist(), [100.0, -50.0, 80.0, 0.0])
        # BASE_2LOSS has only 1 resolved loss (#2) before #4 -> not blocked
        self.assertEqual(sim['blocked_BASE_2LOSS'].tolist(), [False, False, False, False])

    def test_placebo_draw_counts(self):
        df = _make_synthetic_df([
            {'id': 1, 'eff_session_date': '2026-08-03', 'fired_at': '2026-08-03 09:30:00', 'exit_abs': '2026-08-03 09:32:00', 'dollars_LIVE': -50.0},
            {'id': 2, 'eff_session_date': '2026-08-03', 'fired_at': '2026-08-03 09:35:00', 'exit_abs': '2026-08-03 09:37:00', 'dollars_LIVE': -50.0},
            {'id': 3, 'eff_session_date': '2026-08-03', 'fired_at': '2026-08-03 09:40:00', 'exit_abs': '2026-08-03 09:42:00', 'dollars_LIVE': 100.0},
        ])
        df['blocked_BASE_2LOSS'] = [False, False, False]
        df['blocked_BASE_PLUS_RO1'] = [False, True, True]
        df['dollars_BASE_PLUS_RO1'] = [-50.0, 0.0, 0.0]
        p = ftt._placebo_full_and_delta(df, ['2026-08-03'], n_draws=250, seed=7)
        self.assertIn('full_placebo_pct', p)
        self.assertIn('delta_placebo_pct', p)
        self.assertGreaterEqual(p['full_placebo_pct'], 0.0)
        self.assertLessEqual(p['full_placebo_pct'], 100.0)


if __name__ == '__main__':
    unittest.main()
