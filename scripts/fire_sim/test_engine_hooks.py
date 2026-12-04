"""Unit tests for J178 engine hooks (tournament.simulate_book & j146.run_live_like_book)."""
import os
import sys
import unittest

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (HERE, os.path.join(ROOT, 'scripts', 'msm'), os.path.join(ROOT, 'scripts', 'lib')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import j146_ovn_combined_replay as J146  # noqa: E402
import tournament as T  # noqa: E402


def _synthetic_df():
    days = ['2026-10-01', '2026-10-02']
    rows = [
        # Day 1: normal fade, AMT_TELL_SHORT, GRIND_UP_LONG (demoted), VACUUM_EXP_LONG (demoted)
        {'id': 1, 'eff_session_date': days[0], 'session_date': days[0], 'trade_date': days[0], 'sess': 'RTH',
         'session': 'RTH', 'style_group': 'FADE', 'unit_dir': 'U|LONG|RTH', 'setup_type': 'PD_VAL_FADE_LONG',
         'fired_ts': pd.Timestamp(f'{days[0]} 09:35:00'), 'exit_abs': pd.Timestamp(f'{days[0]} 09:45:00'),
         'fired_at': f'{days[0]} 09:35:00', 'expires_at': pd.Timestamp(f'{days[0]} 15:55:00'),
         'y': 100.0, 'dollars_LIVE': 100.0, 'env_pct': 0.8, 'sig_class_mix': 'WORKED', 'mae_pts_LIVE': 10.0,
         'filled_LIVE': True, 't_entry_LIVE': 56100.0, 't_exit_LIVE': 56700.0, 'entry_LIVE': 20000.0,
         'entry_zone_low': 19995.0, 'entry_zone_high': 20005.0, 'stop_level': 19950.0, 't1_level': 20050.0,
         'delay_s_LIVE': 15.0, 'sim_exit_model': 'STOP_TARGET_EXPIRY', 'outcome_LIVE': 'TARGET_HIT', 'is_long': 1,
         'switching_family': 'U'},
        {'id': 2, 'eff_session_date': days[0], 'session_date': days[0], 'trade_date': days[0], 'sess': 'RTH',
         'session': 'RTH', 'style_group': 'CONT', 'unit_dir': 'AMT_TELL|SHORT|RTH', 'setup_type': 'AMT_TELL_SHORT',
         'fired_ts': pd.Timestamp(f'{days[0]} 10:00:00'), 'exit_abs': pd.Timestamp(f'{days[0]} 10:10:00'),
         'fired_at': f'{days[0]} 10:00:00', 'expires_at': pd.Timestamp(f'{days[0]} 15:55:00'),
         'y': 150.0, 'dollars_LIVE': 150.0, 'env_pct': 0.8, 'sig_class_mix': 'WORKED', 'mae_pts_LIVE': 10.0,
         'filled_LIVE': True, 't_entry_LIVE': 57600.0, 't_exit_LIVE': 58200.0, 'entry_LIVE': 20000.0,
         'entry_zone_low': 19995.0, 'entry_zone_high': 20005.0, 'stop_level': 20050.0, 't1_level': 19950.0,
         'delay_s_LIVE': 15.0, 'sim_exit_model': 'STOP_TARGET_EXPIRY', 'outcome_LIVE': 'TARGET_HIT', 'is_long': 0,
         'switching_family': 'AMT_TELL'},
        {'id': 3, 'eff_session_date': days[0], 'session_date': days[0], 'trade_date': days[0], 'sess': 'RTH',
         'session': 'RTH', 'style_group': 'CONT', 'unit_dir': 'GRIND|LONG|RTH', 'setup_type': 'GRIND_UP_LONG',
         'fired_ts': pd.Timestamp(f'{days[0]} 10:30:00'), 'exit_abs': pd.Timestamp(f'{days[0]} 10:40:00'),
         'fired_at': f'{days[0]} 10:30:00', 'expires_at': pd.Timestamp(f'{days[0]} 15:55:00'),
         'y': 200.0, 'dollars_LIVE': 200.0, 'env_pct': 0.8, 'sig_class_mix': 'WORKED', 'mae_pts_LIVE': 10.0,
         'filled_LIVE': True, 't_entry_LIVE': 59400.0, 't_exit_LIVE': 60000.0, 'entry_LIVE': 20000.0,
         'entry_zone_low': 19995.0, 'entry_zone_high': 20005.0, 'stop_level': 19950.0, 't1_level': 20050.0,
         'delay_s_LIVE': 15.0, 'sim_exit_model': 'STOP_TARGET_EXPIRY', 'outcome_LIVE': 'TARGET_HIT', 'is_long': 1,
         'switching_family': 'GRIND'},
        {'id': 4, 'eff_session_date': days[0], 'session_date': days[0], 'trade_date': days[0], 'sess': 'RTH',
         'session': 'RTH', 'style_group': 'CONT', 'unit_dir': 'VAC|LONG|RTH', 'setup_type': 'VACUUM_EXP_LONG',
         'fired_ts': pd.Timestamp(f'{days[0]} 11:00:00'), 'exit_abs': pd.Timestamp(f'{days[0]} 11:10:00'),
         'fired_at': f'{days[0]} 11:00:00', 'expires_at': pd.Timestamp(f'{days[0]} 15:55:00'),
         'y': 250.0, 'dollars_LIVE': 250.0, 'env_pct': 0.8, 'sig_class_mix': 'WORKED', 'mae_pts_LIVE': 10.0,
         'filled_LIVE': True, 't_entry_LIVE': 61200.0, 't_exit_LIVE': 61800.0, 'entry_LIVE': 20000.0,
         'entry_zone_low': 19995.0, 'entry_zone_high': 20005.0, 'stop_level': 19950.0, 't1_level': 20050.0,
         'delay_s_LIVE': 15.0, 'sim_exit_model': 'STOP_TARGET_EXPIRY', 'outcome_LIVE': 'TARGET_HIT', 'is_long': 1,
         'switching_family': 'VAC'},
    ]
    return pd.DataFrame(rows), days


class TestEngineHooks(unittest.TestCase):
    def test_simulate_book_hooks(self):
        df, days = _synthetic_df()
        st = T.compute_causal_unit_stats_by_day(df, days)
        spec = dict(T.DEFAULT_CHAMPION_SPEC)

        # Default (no hooks): taken = [True, True, False, False], reasons = ['TAKEN', 'EXEMPT_FROZEN', 'DEMOTED', 'DEMOTED']
        m0, r0 = T.simulate_book(df, days, spec, st, return_reasons=True)
        self.assertEqual(m0.tolist(), [True, True, False, False])
        self.assertEqual(r0.tolist(), ['TAKEN', 'EXEMPT_FROZEN', 'DEMOTED', 'DEMOTED'])

        # allow_types lifts GRIND_UP_LONG only, keeping VACUUM_EXP_LONG demoted
        m1, r1 = T.simulate_book(df, days, spec, st, return_reasons=True, allow_types=['GRIND_UP_LONG'])
        self.assertEqual(m1.tolist(), [True, True, True, False])
        self.assertEqual(r1.tolist(), ['TAKEN', 'EXEMPT_FROZEN', 'TAKEN', 'DEMOTED'])

        # day_gate=False blocks fire 0, but AMT_TELL_SHORT stays EXEMPT_FROZEN when override_tell_exempt=False
        dg = (np.zeros(len(df), dtype=bool), np.full(len(df), 'CUSTOM_BENCH', dtype=object))
        m2, r2 = T.simulate_book(df, days, spec, st, return_reasons=True, day_gate=dg, override_tell_exempt=False)
        self.assertEqual(m2.tolist(), [False, True, False, False])
        self.assertEqual(r2.tolist(), ['CUSTOM_BENCH', 'EXEMPT_FROZEN', 'DEMOTED', 'DEMOTED'])

        # override_tell_exempt=True forces AMT_TELL_SHORT through day_gate
        m3, r3 = T.simulate_book(df, days, spec, st, return_reasons=True, day_gate=dg, override_tell_exempt=True)
        self.assertEqual(m3.tolist(), [False, False, False, False])
        self.assertEqual(r3.tolist(), ['CUSTOM_BENCH', 'CUSTOM_BENCH', 'DEMOTED', 'DEMOTED'])

    def test_candidate_add_quiet_wakeup(self):
        """Amendment 9 (2026-12-04): B8 = B0 + QUIET_WAKEUP_ via a candidate_add spec; B0 keeps the type DEMOTED (B0 mirrors Sim1)."""
        df, days = _synthetic_df()
        q = df.iloc[[2]].copy()
        q['id'], q['setup_type'], q['unit_dir'], q['switching_family'] = 5, 'QUIET_WAKEUP_SHORT', 'QUIET_WAKEUP|SHORT|RTH', 'QUIET_WAKEUP'
        q['fired_ts'], q['exit_abs'], q['fired_at'] = pd.Timestamp(f'{days[0]} 12:00:00'), pd.Timestamp(f'{days[0]} 12:10:00'), f'{days[0]} 12:00:00'
        df = pd.concat([df, q], ignore_index=True)
        st = T.compute_causal_unit_stats_by_day(df, days)
        self.assertTrue(T.is_demoted_setup('QUIET_WAKEUP_LONG') and T.is_demoted_setup('QUIET_WAKEUP_SHORT'))
        m0, r0 = T.simulate_book(df, days, dict(T.DEFAULT_CHAMPION_SPEC), st, return_reasons=True)
        self.assertEqual(r0.tolist()[-1], 'DEMOTED')
        spec = T.build_challenger_book_spec(T.DEFAULT_CHAMPION_SPEC, {'id': 'quiet_wakeup_ride', 'name': 'x', 'replaces_layer': 'candidate_add',
                                                                       'params': {'allow_types': ['QUIET_WAKEUP_*']}})
        self.assertEqual(spec['allow_types'], ['QUIET_WAKEUP_*'])
        for k in ('day_switch', 'intraday_brake', 'env_gate', 'refire_cooldown', 'signal_skip'):
            self.assertEqual(spec.get(k), T.DEFAULT_CHAMPION_SPEC.get(k), k)       # no gating layer changes
        m1, r1 = T.simulate_book(df, days, spec, st, return_reasons=True)
        self.assertEqual(r1.tolist(), ['TAKEN', 'EXEMPT_FROZEN', 'DEMOTED', 'DEMOTED', 'TAKEN'])   # GRIND_UP / VACUUM stay demoted
        with self.assertRaises(ValueError):
            T.build_challenger_book_spec(T.DEFAULT_CHAMPION_SPEC, {'id': 'x', 'name': 'x', 'replaces_layer': 'candidate_add', 'params': {}})

    def test_run_live_like_book_hooks(self):
        df, days = _synthetic_df()
        import flip_stale_engine as FSE
        tick_cache = FSE.TickSessionCache(loader_fn=lambda d: None)
        records = FSE.prepare_fire_records(df, tick_cache)
        C = {
            'data': {'bm': np.zeros(len(df), dtype=bool)},
            'fires': df,
            'all_days': days,
            'tick_cache': tick_cache,
            'records': records,
            'day_mask': np.ones(len(df), dtype=bool),
            'day_reasons': np.full(len(df), 'TAKEN', dtype=object),
            'sig_cls': ['WORKED'] * len(df),
            'ovn_override_map': {},
        }
        a0 = J146.run_live_like_book(C)
        self.assertEqual(a0['reasons'].tolist(), ['TAKEN', 'EXEMPT_FROZEN', 'DEMOTED', 'DEMOTED'])

        a1 = J146.run_live_like_book(C, allow_types=['GRIND_UP_*'])
        self.assertEqual(a1['reasons'].tolist(), ['TAKEN', 'EXEMPT_FROZEN', 'TAKEN', 'DEMOTED'])

        dg = (np.zeros(len(df), dtype=bool), np.full(len(df), 'F2_VETO', dtype=object))
        a2 = J146.run_live_like_book(C, day_gate=dg, override_tell_exempt=False)
        self.assertEqual(a2['reasons'].tolist(), ['F2_VETO', 'EXEMPT_FROZEN', 'DEMOTED', 'DEMOTED'])

        a3 = J146.run_live_like_book(C, day_gate=dg, override_tell_exempt=True)
        self.assertEqual(a3['reasons'].tolist(), ['F2_VETO', 'F2_VETO', 'DEMOTED', 'DEMOTED'])


if __name__ == '__main__':
    unittest.main()
