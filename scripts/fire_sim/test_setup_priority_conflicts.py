#!/usr/bin/env python3
"""Unit tests for J108 setup_priority_conflicts.py:
1. Causal ranking lookahead poison test (future days must not change past decisions).
2. One-position simulator parity (unrestricted B0 reproduces tournament.simulate_book with 0 mismatches;
   1-position FCFS enforces non-overlapping positions & checks causal preemption lookahead poison).
3. Placebo reproducibility test (Part A cluster placebo & Part B 1-pos placebo deterministic by seed).
4. Cluster collapse & causal situation feature checks.
"""
import os
import sys
import unittest

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import setup_priority_conflicts as SPC  # noqa: E402
import tournament as T  # noqa: E402


def _make_cluster_df(rows_spec):
    """Build synthetic multi-member cluster DataFrame: (id, d, hm, ctid, st, is_prim, y, stop_pts, tgt_pts)."""
    rows = []
    for fid, d, hm, ctid, st, is_prim, y, sp, tp in rows_spec:
        sess = 'RTH' if 'RTH' in st or int(hm[:2]) >= 9 and int(hm[:2]) < 16 else 'GLX'
        rows.append({
            'id': fid,
            'eff_session_date': d,
            'session_date': d,
            'trade_date': d,
            'sess': sess,
            'is_rth': sess == 'RTH',
            'cluster_touch_id': ctid,
            'setup_type': st,
            'is_cluster_primary': is_prim,
            'fired_ts': pd.Timestamp(f'{d} {hm}:00'),
            'exit_abs': pd.Timestamp(f'{d} {hm}:00') + pd.Timedelta(minutes=5),
            'y': float(y),
            'planned_rr': float(tp / sp) if sp > 0 else np.nan,
            'stop_dollars': float(sp * 2.0),
            'target_dollars': float(tp * 2.0),
        })
    return pd.DataFrame(rows)


class TestSetupPriorityConflicts(unittest.TestCase):
    def test_causal_ranking_lookahead_poison(self):
        # Days 1..6: Setup A beats Setup B cleanly; Day 7: evaluate causal pick; Days 8..10: poison future days!
        specs = []
        fid = 1
        days = ['2026-08-03', '2026-08-04', '2026-08-05', '2026-08-06', '2026-08-07', '2026-08-10', '2026-08-11', '2026-08-12']
        for d in days:
            is_future = d >= '2026-08-11'
            ya = 40.0 if not is_future else -500.0
            yb = -20.0 if not is_future else 500.0
            ctid = f'ct_{d}'
            specs.append((fid, d, '10:00', ctid, 'SETUP_A_FADE_LONG', False, ya, 10.0, 20.0))
            fid += 1
            specs.append((fid, d, '10:00', ctid, 'SETUP_B_FADE_LONG', True, yb, 10.0, 30.0))
            fid += 1
        df_base = _make_cluster_df(specs)
        df_poison = df_base.copy()
        df_poison.loc[df_poison['eff_session_date'] >= '2026-08-11', 'y'] *= -10.0

        picks_base, _ = SPC.causal_rank_clusters(df_base, window_days=60, min_prior_n=5, n_placebo_seeds=10)
        picks_poison, _ = SPC.causal_rank_clusters(df_poison, window_days=60, min_prior_n=5, n_placebo_seeds=10)

        pre_base = picks_base[picks_base['eff_d'] <= '2026-08-11']
        pre_poison = picks_poison[picks_poison['eff_d'] <= '2026-08-11']
        self.assertEqual(list(pre_base['mean60_setup']), list(pre_poison['mean60_setup']))
        self.assertEqual(list(pre_base['bt_setup']), list(pre_poison['bt_setup']))
        # On 2026-08-11 (after 6 prior days where A=+40, B=-20), both causal methods pick SETUP_A_FADE_LONG
        row_0811 = pre_base[pre_base['eff_d'] == '2026-08-11'].iloc[0]
        self.assertEqual(row_0811['mean60_setup'], 'SETUP_A_FADE_LONG')
        self.assertEqual(row_0811['bt_setup'], 'SETUP_A_FADE_LONG')
        # HIGHEST_RR picks SETUP_B_FADE_LONG (RR=3.0 vs 2.0)
        self.assertEqual(row_0811['rr_setup'], 'SETUP_B_FADE_LONG')

    def test_one_pos_simulator_parity_and_non_overlap(self):
        # Verify unrestricted simulator matches tournament.simulate_book(DEFAULT_CHAMPION_SPEC) with 0 mismatches
        rows = []
        specs = [
            ('2026-08-03', '09:35', '09:50', 100.0, 'PD_VAL_FADE_LONG', 'VALUE_FADE', 'LONG', 'RTH', 5000.0),
            ('2026-08-03', '09:40', '09:45', -80.0, 'OR5_LOW_FADE_LONG', 'VALUE_FADE', 'LONG', 'RTH', 5002.0),
            ('2026-08-03', '10:00', '10:15', 150.0, 'AMT_TELL_LONG', 'AMT_TELL', 'LONG', 'RTH', 5010.0),
            ('2026-08-03', '10:05', '10:20', -60.0, 'VACUUM_EXP_LONG', 'VACUUM_EXP', 'LONG', 'RTH', 5012.0),
            ('2026-08-04', '09:40', '10:00', -1100.0, 'PD_VAL_FADE_LONG', 'VALUE_FADE', 'LONG', 'RTH', 5020.0),
            ('2026-08-04', '10:10', '10:20', 200.0, 'PD_VAL_FADE_LONG', 'VALUE_FADE', 'LONG', 'RTH', 5025.0),
        ]
        for idx, (d, f_hm, e_hm, y, st, bc, dr, ss, epx) in enumerate(specs, start=1):
            rows.append({
                'id': idx,
                'eff_session_date': d,
                'session_date': d,
                'trade_date': d,
                'sess': ss,
                'is_rth': ss == 'RTH',
                'style_group': 'FADE',
                'unit_dir': f'LEVEL|{bc}|{dr}|{ss}',
                'setup_type': st,
                'fired_ts': pd.Timestamp(f'{d} {f_hm}:00'),
                'exit_abs': pd.Timestamp(f'{d} {e_hm}:00'),
                'y': float(y),
                'env_pct': 0.8,
                'sig_class_mix': 'RUN_OVER' if y < -500 else ('FAIR-FIGHT' if y < 0 else 'WORKED'),
                'entry_LIVE': epx,
                'dir_sign': 1.0,
                'filled_LIVE': True,
            })
        df = pd.DataFrame(rows).sort_values(['eff_session_date', 'fired_ts', 'id']).reset_index(drop=True)
        all_days = sorted(df['eff_session_date'].unique())
        unit_stats = T.compute_causal_unit_stats_by_day(df, all_days, prop_risk_limit=T.PROP_RISK_LIMIT_USD)
        b0_taken, b0_reasons = T.simulate_book(df, all_days, T.DEFAULT_CHAMPION_SPEC, unit_stats, return_reasons=True)
        b0_non_dll_allow = ~np.isin(b0_reasons, ['DAY_BENCHED', 'OFF_FOR_DAY', 'MASKED_BLIND', 'DEMOTED'])
        par_taken, _, _, _ = SPC.simulate_one_pos(df, mode='fcfs', max_positions=None, dll=T.DAILY_LOSS_LIMIT_USD, pre_mask=b0_non_dll_allow)
        self.assertEqual(int(np.sum(par_taken != b0_taken)), 0)

        # In 1-position mode on 2026-08-03: row 1 (09:35..09:50) blocks row 2 (09:40..09:45), row 3 (10:00..10:15) enters
        t1, _, r1, cnt1 = SPC.simulate_one_pos(df, mode='fcfs', max_positions=1, dll=T.DAILY_LOSS_LIMIT_USD)
        self.assertTrue(t1[0])
        self.assertFalse(t1[1])
        self.assertEqual(r1[1], 'BUSY_1POS')
        self.assertTrue(t1[2])
        self.assertEqual(r1[3], 'DEMOTED')
        self.assertTrue(t1[4])
        self.assertEqual(r1[5], 'DLL_1K')
        self.assertEqual(cnt1['blocked_busy'], 1)

        # Verify no two taken trades overlap in 1-pos mode
        taken_df = df[t1]
        for d, dg in taken_df.groupby('eff_session_date'):
            dg = dg.sort_values('fired_ts')
            prev_end = None
            for r in dg.itertuples():
                if prev_end is not None:
                    self.assertGreaterEqual(r.fired_ts, prev_end)
                prev_end = r.exit_abs

    def test_placebo_reproducibility(self):
        specs = [
            (1, '2026-08-03', '10:00', 'c1', 'A_LONG', True, 50.0, 10.0, 20.0),
            (2, '2026-08-03', '10:00', 'c1', 'B_LONG', False, -30.0, 10.0, 20.0),
            (3, '2026-08-04', '10:00', 'c2', 'A_LONG', True, 40.0, 10.0, 20.0),
            (4, '2026-08-04', '10:00', 'c2', 'B_LONG', False, 70.0, 10.0, 20.0),
        ]
        df = _make_cluster_df(specs)
        _, sum1 = SPC.causal_rank_clusters(df, n_placebo_seeds=50, seed_base=999)
        _, sum2 = SPC.causal_rank_clusters(df, n_placebo_seeds=50, seed_base=999)
        self.assertEqual(sum1['placebo'], sum2['placebo'])
        self.assertEqual(sum1['CAUSAL_MEAN_60D'], sum2['CAUSAL_MEAN_60D'])

    def test_part_b_evpm_lookahead_poison_and_preemption(self):
        # 10 prior days of setup_A (slow/low +$1/min) and setup_B (fast/high +$10/min), then day 11 test preemption
        rows = []
        fid = 1
        days = [f'2026-08-{3 + i:02d}' for i in range(12)]
        for idx_d, d in enumerate(days):
            is_future = idx_d >= 11
            if idx_d < 10:
                rows.append({
                    'id': fid, 'eff_session_date': d, 'session_date': d, 'trade_date': d,
                    'sess': 'RTH', 'is_rth': True, 'style_group': 'FADE', 'unit_dir': 'LEVEL|VALUE_FADE|LONG|RTH',
                    'setup_type': 'SLOW_A_LONG', 'fired_ts': pd.Timestamp(f'{d} 09:40:00'),
                    'exit_abs': pd.Timestamp(f'{d} 10:20:00'), 'hold_min': 40.0, 'y': 40.0,
                    'entry_LIVE': 5000.0, 'dir_sign': 1.0, 'filled_LIVE': True,
                })
                fid += 1
                rows.append({
                    'id': fid, 'eff_session_date': d, 'session_date': d, 'trade_date': d,
                    'sess': 'RTH', 'is_rth': True, 'style_group': 'FADE', 'unit_dir': 'LEVEL|VALUE_FADE|LONG|RTH',
                    'setup_type': 'FAST_B_LONG', 'fired_ts': pd.Timestamp(f'{d} 10:30:00'),
                    'exit_abs': pd.Timestamp(f'{d} 10:35:00'), 'hold_min': 5.0, 'y': 50.0,
                    'entry_LIVE': 5010.0, 'dir_sign': 1.0, 'filled_LIVE': True,
                })
                fid += 1
            else:
                # On day 10 (target day) & day 11 (future poison day): SLOW_A enters 09:40..10:20, FAST_B fires at 09:45
                ya = 20.0 if not is_future else 5000.0
                yb = 80.0 if not is_future else -5000.0
                rows.append({
                    'id': fid, 'eff_session_date': d, 'session_date': d, 'trade_date': d,
                    'sess': 'RTH', 'is_rth': True, 'style_group': 'FADE', 'unit_dir': 'LEVEL|VALUE_FADE|LONG|RTH',
                    'setup_type': 'SLOW_A_LONG', 'fired_ts': pd.Timestamp(f'{d} 09:40:00'),
                    'exit_abs': pd.Timestamp(f'{d} 10:20:00'), 'hold_min': 40.0, 'y': ya,
                    'entry_LIVE': 5000.0, 'dir_sign': 1.0, 'filled_LIVE': True,
                })
                fid += 1
                rows.append({
                    'id': fid, 'eff_session_date': d, 'session_date': d, 'trade_date': d,
                    'sess': 'RTH', 'is_rth': True, 'style_group': 'FADE', 'unit_dir': 'LEVEL|VALUE_FADE|LONG|RTH',
                    'setup_type': 'FAST_B_LONG', 'fired_ts': pd.Timestamp(f'{d} 09:45:00'),
                    'exit_abs': pd.Timestamp(f'{d} 09:50:00'), 'hold_min': 5.0, 'y': yb,
                    'entry_LIVE': 5010.0, 'dir_sign': 1.0, 'filled_LIVE': True,
                })
                fid += 1
        df_base = pd.DataFrame(rows)
        df_poison = df_base.copy()
        df_poison.loc[df_poison['eff_session_date'] == days[11], 'y'] *= -10.0

        bars = pd.DataFrame([
            {'ts': pd.Timestamp(f'{days[10]} 09:44:00'), 'high': 5006.0, 'low': 5000.0, 'close': 5005.0},
            {'ts': pd.Timestamp(f'{days[10]} 09:45:00'), 'high': 5020.0, 'low': 5000.0, 'close': 5020.0},
            {'ts': pd.Timestamp(f'{days[11]} 09:44:00'), 'high': 5006.0, 'low': 5000.0, 'close': 5005.0},
        ])
        bar_idx = SPC._build_bar_lookup(bars)
        ev_base = SPC.compute_causal_setup_evpm_by_day(df_base, days, window_days=60, min_prior_n=10)
        ev_pois = SPC.compute_causal_setup_evpm_by_day(df_poison, days, window_days=60, min_prior_n=10)
        self.assertEqual(ev_base[('SLOW_A_LONG', days[10], 'RTH')], ev_pois[('SLOW_A_LONG', days[10], 'RTH')])
        self.assertEqual(ev_base[('FAST_B_LONG', days[10], 'RTH')], ev_pois[('FAST_B_LONG', days[10], 'RTH')])

        t_base, pnl_base, _, cnt_base = SPC.simulate_one_pos(df_base, mode='replace', max_positions=1, evpm_map=ev_base, bar_idx=bar_idx)
        t_pois, pnl_pois, _, _ = SPC.simulate_one_pos(df_poison, mode='replace', max_positions=1, evpm_map=ev_pois, bar_idx=bar_idx)
        mask_pre = (df_base['eff_session_date'] <= days[10]).values
        self.assertEqual(list(t_base[mask_pre]), list(t_pois[mask_pre]))
        self.assertEqual(list(pnl_base[mask_pre]), list(pnl_pois[mask_pre]))
        self.assertGreaterEqual(cnt_base['replacements'], 1)
        # On days[10], SLOW_A entered at 5000, preempted at 09:44 bar close (5005) -> (5005-5000)*2 - 2 = +8.0
        idx_slow_10 = df_base.index[(df_base['eff_session_date'] == days[10]) & (df_base['setup_type'] == 'SLOW_A_LONG')][0]
        self.assertAlmostEqual(float(pnl_base[idx_slow_10]), 8.0, places=6)

    def test_causal_situations_no_lookahead(self):
        # Verify today's acd_daily_log.day_type and bars >= fired_ts do not alter causal situation labels
        days = [f'2026-08-{3 + i:02d}' for i in range(12)]
        bar_rows = []
        acd_rows = []
        for idx_d, d in enumerate(days):
            acd_rows.append({'trade_date': d, 'day_type': 'TREND' if idx_d == 10 else 'BALANCE'})
            for m in range(570, 610):
                hh, mm = divmod(m, 60)
                hi = 5050.0 if (idx_d == 11 and m >= 600) else (5010.0 + (idx_d % 3) * 5.0)
                lo = 5000.0
                bar_rows.append({'ts': pd.Timestamp(f'{d} {hh:02d}:{mm:02d}:00'), 'high': hi, 'low': lo, 'close': 5005.0})
        bars_df = pd.DataFrame(bar_rows)
        pg_ctx = {
            'acd_daily_log': pd.DataFrame(acd_rows),
            'iv': pd.DataFrame(columns=['VIX', 'VIX1D']),
            'bars': bars_df,
        }
        fire_df = pd.DataFrame([{
            'id': 1, 'eff_session_date': days[11], 'fired_ts': pd.Timestamp(f'{days[11]} 10:00:00'),
            'sess': 'RTH', 'is_rth': True,
        }])
        res1 = SPC.assign_causal_situations(fire_df, pg_ctx, SPC._build_bar_lookup(bars_df))
        # Poison today's day_type and bar at 10:00 (must be ignored by ts < floor_minute(10:00))
        pg_ctx['acd_daily_log'].loc[pg_ctx['acd_daily_log']['trade_date'] == days[11], 'day_type'] = 'TURBULENT'
        pg_ctx['bars'].loc[pg_ctx['bars']['ts'] >= pd.Timestamp(f'{days[11]} 10:00:00'), 'high'] = 9999.0
        res2 = SPC.assign_causal_situations(fire_df, pg_ctx, SPC._build_bar_lookup(pg_ctx['bars']))
        self.assertEqual(res1['prior_day_type'].iloc[0], 'TREND')
        self.assertEqual(res2['prior_day_type'].iloc[0], 'TREND')
        self.assertEqual(res1['range_so_far_z'].iloc[0], res2['range_so_far_z'].iloc[0])

    def test_part_c_vix1d_vix_pct_v2_alignment_and_strict_less(self):
        # Verify vix1d_vix_pct_v2 uses latest close strictly < eff_session_date (Monday GLX -> Friday; Tue GLX -> Monday; Tue RTH -> Monday)
        # while legacy vix1d_vix_pct stays unchanged.
        dates = pd.date_range('2026-06-01', '2026-09-16', freq='B')
        vix = np.full(len(dates), 20.0)
        vix1d = np.linspace(12.0, 17.0, len(dates))
        d_map = {str(d.date()): i for i, d in enumerate(dates)}
        vix1d[d_map['2026-09-10']] = 10.0  # Thu: LOW_LT33
        vix1d[d_map['2026-09-11']] = 25.0  # Fri: HIGH_GT67
        vix1d[d_map['2026-09-14']] = 10.0  # Mon: LOW_LT33
        vix1d[d_map['2026-09-15']] = 30.0  # Tue close (must never leak into Tue)
        iv = pd.DataFrame({'VIX': vix, 'VIX1D': vix1d}, index=dates)

        bars_df = pd.DataFrame([
            {'ts': pd.Timestamp('2026-09-14 09:30:00'), 'high': 5010.0, 'low': 5000.0, 'close': 5005.0},
            {'ts': pd.Timestamp('2026-09-15 09:30:00'), 'high': 5010.0, 'low': 5000.0, 'close': 5005.0},
        ])
        pg_ctx = {
            'acd_daily_log': pd.DataFrame([{'trade_date': '2026-09-11', 'day_type': 'BALANCE'}]),
            'iv': iv,
            'iv_v2': iv,
            'bars': bars_df,
        }
        fire_df = pd.DataFrame([
            {'id': 1, 'eff_session_date': '2026-09-14', 'fired_ts': pd.Timestamp('2026-09-13 20:00:00'), 'sess': 'GLX', 'is_rth': False},
            {'id': 2, 'eff_session_date': '2026-09-15', 'fired_ts': pd.Timestamp('2026-09-14 20:00:00'), 'sess': 'GLX', 'is_rth': False},
            {'id': 3, 'eff_session_date': '2026-09-15', 'fired_ts': pd.Timestamp('2026-09-15 10:00:00'), 'sess': 'RTH', 'is_rth': True},
        ])
        res = SPC.assign_causal_situations(fire_df, pg_ctx, SPC._build_bar_lookup(bars_df))
        # Monday GLX (id=1): v2 sees Friday 09-11 -> HIGH_GT67 (dec_d is Sunday 09-13 so legacy also sees Friday 09-11)
        self.assertEqual(res.loc[res['id'] == 1, 'vix1d_vix_pct_v2'].iloc[0], 'HIGH_GT67')
        self.assertEqual(res.loc[res['id'] == 1, 'vix1d_vix_pct'].iloc[0], 'HIGH_GT67')
        # Tuesday GLX (id=2): v2 sees Monday 09-14 -> LOW_LT33; legacy saw Friday 09-11 -> HIGH_GT67
        self.assertEqual(res.loc[res['id'] == 2, 'vix1d_vix_pct_v2'].iloc[0], 'LOW_LT33')
        self.assertEqual(res.loc[res['id'] == 2, 'vix1d_vix_pct'].iloc[0], 'HIGH_GT67')
        # Tuesday RTH (id=3): both see Monday 09-14 -> LOW_LT33
        self.assertEqual(res.loc[res['id'] == 3, 'vix1d_vix_pct_v2'].iloc[0], 'LOW_LT33')
        self.assertEqual(res.loc[res['id'] == 3, 'vix1d_vix_pct'].iloc[0], 'LOW_LT33')


if __name__ == '__main__':
    unittest.main()
