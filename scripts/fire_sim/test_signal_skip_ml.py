"""Unit and poison tests for Phase 2 signal_skip_ml.py (12 tests, zero DB/outcome reads)."""
import datetime as dt
import os
import sys
import unittest

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import engine_b_ml as eb
import first_two_tell as FT
import signal_skip_ml as ssm


def _make_bars(start='2026-08-20 09:00:00', n_days=4, bars_per_day=450):
    rows = []
    base_dt = pd.Timestamp(start)
    for d in range(n_days):
        day0 = base_dt + pd.Timedelta(days=d)
        for m in range(bars_per_day):
            ts = day0 + pd.Timedelta(minutes=m)
            px = 20000.0 + d * 10.0 + (m % 7) * 0.5
            rows.append({
                'ts': ts,
                'open': px,
                'high': px + 2.0,
                'low': px - 2.0,
                'close': px + 0.5,
                'num_trades': 100.0 + (m % 5),
                'volume': 200.0,
            })
    return pd.DataFrame(rows)


def _make_sources(bars_df=None, depth_bars=None):
    if bars_df is None:
        bars_df = _make_bars()
    if depth_bars is None:
        depth_bars = ssm._empty_depth_bars()
    iv = pd.DataFrame({
        'VIX': [18.0, 19.0, 20.0, 21.0],
        'VIX1D': [16.0, 17.0, 18.0, 19.0],
    }, index=pd.to_datetime(['2026-08-19', '2026-08-20', '2026-08-21', '2026-08-22']))
    va = pd.DataFrame({
        'trade_date': ['2026-08-19', '2026-08-20', '2026-08-21', '2026-08-22'],
        'vah': [20050.0, 20060.0, 20070.0, 20080.0],
        'val': [19950.0, 19960.0, 19970.0, 19980.0],
        'poc': [20000.0, 20010.0, 20020.0, 20030.0],
    })
    return {'iv': iv, 'events': set(), 'va': va, 'bars': bars_df, 'depth_bars': depth_bars}


def _make_fire(fid, d_str, fts, exit_abs, y_skip=0, dol=50.0, sc='WORKED', udir='VALUE_FADE|LONG|RTH', created_at=None):
    return {
        'id': fid,
        'eff_session_date': d_str,
        'fired_ts': pd.Timestamp(fts),
        'exit_abs': pd.Timestamp(exit_abs),
        'created_at': pd.Timestamp(created_at or fts),
        'unit_dir': udir,
        'switching_family': udir.split('|')[0],
        'sess': udir.split('|')[2],
        'dir': udir.split('|')[1],
        'level_unit_key': 'PDH',
        'R_pts': 15.0,
        'price_at_detection': 20005.0,
        'entry_zone_low': 20000.0,
        'entry_zone_high': 20010.0,
        'entry_kind': 'INSIDE',
        'is_long_flag': 1.0,
        'is_fade': 1.0,
        'y_skip': y_skip,
        'dollars_LIVE': dol,
        'sig_class_2d': sc,
        'big_loss': False,
        'sig_class_mix': sc,
    }


class TestSignalSkipML(unittest.TestCase):
    def test_poison_bar_current_minute_cv118(self):
        bars = _make_bars()
        fire = pd.DataFrame([_make_fire(1, '2026-08-22', '2026-08-22 10:15:30', '2026-08-22 10:30:00')])
        base_f = ssm.build_fire_feature_table(fire, _make_sources(bars.copy()))

        # Inject +10,000 spike at ts == floor(fired_ts) (10:15:00) -> MUST be bit-identical
        b_cur = bars.copy()
        m_cur = b_cur['ts'] == pd.Timestamp('2026-08-22 10:15:00')
        b_cur.loc[m_cur, ['high', 'close']] += 10000.0
        cur_f = ssm.build_fire_feature_table(fire, _make_sources(b_cur))
        cols = [c for c in ssm.INTRADAY_FEATURE_COLS if c in base_f.columns]
        np.testing.assert_allclose(base_f[cols].values, cur_f[cols].values, equal_nan=True)

        # Move spike to floor(fired_ts) - 1 min (10:14:00) -> MUST change speed/range
        b_prev = bars.copy()
        m_prev = b_prev['ts'] == pd.Timestamp('2026-08-22 10:14:00')
        b_prev.loc[m_prev, ['high', 'close']] += 10000.0
        prev_f = ssm.build_fire_feature_table(fire, _make_sources(b_prev))
        self.assertNotEqual(float(base_f['speed_5m_adr20'].iloc[0]), float(prev_f['speed_5m_adr20'].iloc[0]))

    def test_poison_same_day_unresolved_and_exact_exit_tie(self):
        src = _make_sources()
        fires = pd.DataFrame([
            _make_fire(1, '2026-08-22', '2026-08-22 10:00:00', '2026-08-22 10:30:00', y_skip=1, dol=-100.0, sc='RUN_OVER'),
            _make_fire(2, '2026-08-22', '2026-08-22 10:15:00', '2026-08-22 10:40:00'),
            _make_fire(3, '2026-08-22', '2026-08-22 10:30:00', '2026-08-22 10:50:00'),  # exact tie
            _make_fire(4, '2026-08-22', '2026-08-22 10:30:01', '2026-08-22 10:55:00'),  # 1s after
        ])
        f1 = ssm.build_fire_feature_table(fires, src)
        # Fire 2 and Fire 3 (tie) must see 0 losses/ROs; Fire 4 sees 1
        self.assertEqual(float(f1.loc[f1['id'] == 2, 'u_ro_cnt_today'].iloc[0]), 0.0)
        self.assertEqual(float(f1.loc[f1['id'] == 3, 'u_ro_cnt_today'].iloc[0]), 0.0)
        self.assertEqual(float(f1.loc[f1['id'] == 4, 'u_ro_cnt_today'].iloc[0]), 1.0)

        # Mutate Fire 1 outcome to -$9999 -> Fire 2 & 3 unchanged
        fires_mut = fires.copy()
        fires_mut.loc[fires_mut['id'] == 1, 'dollars_LIVE'] = -9999.0
        f2 = ssm.build_fire_feature_table(fires_mut, src)
        self.assertEqual(float(f1.loc[f1['id'] == 2, 'u_pnl_today_z'].iloc[0]), float(f2.loc[f2['id'] == 2, 'u_pnl_today_z'].iloc[0]))
        self.assertEqual(float(f1.loc[f1['id'] == 3, 'u_pnl_today_z'].iloc[0]), float(f2.loc[f2['id'] == 3, 'u_pnl_today_z'].iloc[0]))

    def test_poison_created_at_lag_cv100(self):
        bars = _make_bars()
        f_a = pd.DataFrame([_make_fire(1, '2026-08-22', '2026-08-22 10:15:00', '2026-08-22 10:30:00', created_at='2026-08-22 10:15:00')])
        f_b = pd.DataFrame([_make_fire(1, '2026-08-22', '2026-08-22 10:15:00', '2026-08-22 10:30:00', created_at='2026-08-22 10:19:00')])
        b2 = bars.copy()
        b2.loc[b2['ts'] == pd.Timestamp('2026-08-22 10:16:00'), ['high', 'close']] += 5000.0
        out_a = ssm.build_fire_feature_table(f_a, _make_sources(bars))
        out_b = ssm.build_fire_feature_table(f_b, _make_sources(b2))
        cols = [c for c in ssm.INTRADAY_FEATURE_COLS if c in out_a.columns]
        np.testing.assert_allclose(out_a[cols].values, out_b[cols].values, equal_nan=True)

    def test_poison_tod_rolling_normalizer_future_days(self):
        bars = _make_bars(n_days=5)
        fire = pd.DataFrame([_make_fire(1, '2026-08-22', '2026-08-22 10:15:00', '2026-08-22 10:30:00')])
        out_a = ssm.build_fire_feature_table(fire, _make_sources(bars.copy()))

        b_fut = bars.copy()
        m_fut = b_fut['ts'] >= pd.Timestamp('2026-08-23 00:00:00')
        b_fut.loc[m_fut, ['high', 'num_trades']] *= 100.0
        out_b = ssm.build_fire_feature_table(fire, _make_sources(b_fut))
        for col in ('range_exp_5m', 'range_exp_15m', 'ticks_rel_5m', 'speed_5m_adr20'):
            self.assertEqual(float(out_a[col].iloc[0]), float(out_b[col].iloc[0]))

    def test_poison_iv_and_va_same_day(self):
        src = _make_sources()
        fire_glx = pd.DataFrame([_make_fire(1, '2026-08-22', '2026-08-21 20:00:00', '2026-08-21 20:30:00', udir='VALUE_FADE|LONG|GLX')])
        fire_rth = pd.DataFrame([_make_fire(2, '2026-08-22', '2026-08-22 10:15:00', '2026-08-22 10:30:00', udir='VALUE_FADE|LONG|RTH')])
        a_glx = ssm.build_fire_feature_table(fire_glx, src)
        a_rth = ssm.build_fire_feature_table(fire_rth, src)

        # Corrupt IV at d-1 (2026-08-21) for GLX and VA at d (2026-08-22) for RTH
        src2 = _make_sources()
        src2['iv'].loc[pd.Timestamp('2026-08-21'), 'VIX'] = 99.0
        src2['va'].loc[src2['va']['trade_date'] == '2026-08-22', 'poc'] = 99999.0
        b_glx = ssm.build_fire_feature_table(fire_glx, src2)
        b_rth = ssm.build_fire_feature_table(fire_rth, src2)
        self.assertEqual(float(a_glx['vix_level'].iloc[0]), float(b_glx['vix_level'].iloc[0]))
        self.assertEqual(float(a_rth['open_vs_va'].iloc[0]), float(b_rth['open_vs_va'].iloc[0]))

    def test_poison_oof_labels_and_weekend_open_fold(self):
        # Build synthetic feature panel with 45 sessions (40 warmup + 5 OOS)
        rng = np.random.default_rng(7)
        dates = pd.bdate_range('2026-07-09', periods=45).strftime('%Y-%m-%d').tolist()
        rows = []
        fid = 1
        for i, d in enumerate(dates):
            for _ in range(4):
                x1 = float(rng.normal())
                y = int(x1 > 0.2)
                rows.append({
                    'id': fid, 'eff_session_date': d,
                    'fired_ts': pd.Timestamp(f'{d} 10:00:00'),
                    'exit_abs': pd.Timestamp(f'{d} 10:30:00'),
                    'unit_dir': 'VALUE_FADE|LONG|RTH', 'unit': 'VALUE_FADE|RTH',
                    'switching_family': 'VALUE_FADE', 'sess': 'RTH', 'dir': 'LONG',
                    'y_skip': y, 'dollars_LIVE': -50.0 if y else 50.0, 'sig_class_mix': 'RUN_OVER' if y else 'WORKED',
                    **{c: float(rng.normal()) if c != 'speed_5m_adr20' else x1 for c in ssm.INTRADAY_FEATURE_COLS + ssm.PREOPEN_FEATURE_COLS + ssm.RATIO_FEATURE_COLS},
                    'fam_VALUE_FADE': 1.0,
                })
                fid += 1
        df = pd.DataFrame(rows)
        oos1, _ = ssm.run_walk_forward(df.copy(), warmup_sessions=40)

        # Flip OOS labels in the final OOS week -> all OOS predictions must be bit-identical
        df_mut = df.copy()
        oos_last_wk = dates[42]
        df_mut.loc[df_mut['eff_session_date'] >= oos_last_wk, 'y_skip'] = 1 - df_mut.loc[df_mut['eff_session_date'] >= oos_last_wk, 'y_skip']
        oos2, _ = ssm.run_walk_forward(df_mut, warmup_sessions=40)
        np.testing.assert_allclose(oos1['p_log'].values, oos2['p_log'].values)
        np.testing.assert_allclose(oos1['thr_log'].values, oos2['thr_log'].values)

        # Weekend-open training trade (exit_abs = 2099) on last training day must be excluded from Week 1 training
        df_wknd = df.copy()
        df_wknd.loc[df_wknd['eff_session_date'] == dates[39], 'exit_abs'] = pd.Timestamp('2099-01-01')
        oos3, _ = ssm.run_walk_forward(df_wknd, warmup_sessions=40)
        # Week 1 predictions (first 8 rows) must differ because dates[39] was excluded from training
        self.assertFalse(np.allclose(oos1['p_log'].values[:8], oos3['p_log'].values[:8]))

    def test_simultaneous_fired_at_keyed_by_id_cv023(self):
        src = _make_sources()
        fires = pd.DataFrame([
            _make_fire(101, '2026-08-22', '2026-08-22 10:15:00', '2026-08-22 10:25:00', y_skip=1, dol=-100.0, sc='RUN_OVER'),
            _make_fire(102, '2026-08-22', '2026-08-22 10:15:00', '2026-08-22 10:35:00', y_skip=0, dol=100.0, sc='WORKED'),
        ])
        out = ssm.build_fire_feature_table(fires, src)
        self.assertEqual(list(out['id']), [101, 102])
        self.assertEqual(float(out.loc[out['id'] == 101, 'u_resolved_cnt_today'].iloc[0]), 0.0)
        self.assertEqual(float(out.loc[out['id'] == 102, 'u_resolved_cnt_today'].iloc[0]), 0.0)

    def test_cluster_collapse_before_day_bootstrap_cv025(self):
        # 2 days, day 1 has 10 simultaneous fires at 10:00:00 with delta +10, day 2 has 1 fire with delta -5
        oos = pd.DataFrame({
            'eff_session_date': ['2026-09-10'] * 10 + ['2026-09-11'],
            'fired_ts': [pd.Timestamp('2026-09-10 10:00:00')] * 10 + [pd.Timestamp('2026-09-11 10:00:00')],
        })
        arm = np.array([10.0] * 10 + [-5.0])
        base = np.zeros(11)
        ci = ssm.cluster_collapsed_day_bootstrap_ci(oos, arm, base, n_draws=200, seed=1)
        # Collapsed event mean is +10 on day 1 and -5 on day 2, so event_ci95 must stay in [-5, +10]
        self.assertGreaterEqual(ci['event_ci95'][0], -5.0)
        self.assertLessEqual(ci['event_ci95'][1], 10.0)

    def test_no_directional_roc_features(self):
        all_cols = ssm.INTRADAY_FEATURE_COLS + ssm.PREOPEN_FEATURE_COLS + ssm.RATIO_FEATURE_COLS
        for col in all_cols:
            self.assertNotIn('roc', col.lower())
            self.assertNotIn('signed_ret', col.lower())

    def test_sealed_and_backfill_guards(self):
        with self.assertRaises(ValueError):
            eb.assert_no_sealed_dates(['2026-05-01'], label='test')
        with self.assertRaises(ValueError):
            eb.assert_no_backfill_in_oos(['2026-06-14'], label='test')

    def test_poison_ratio_z_closed_before_floor_minus_1min(self):
        bars = _make_bars()
        db = pd.DataFrame({
            'bar_end_ts': pd.to_datetime([
                '2026-08-22 10:12:00',
                '2026-08-22 10:13:59',  # strictly < 10:14:00 (floor(10:15:30) - 1 min)
                '2026-08-22 10:14:00',  # exact boundary -> NOT strictly before 10:14:00
                '2026-08-22 10:14:30',  # after boundary
            ]),
            'z_all': [0.1, 0.2, 99.0, 88.0],
            'z_top10': [0.3, 0.4, 99.0, 88.0],
            'etr_z': [0.0, 0.1, 5.0, 5.0],
        })
        fire = pd.DataFrame([_make_fire(1, '2026-08-22', '2026-08-22 10:15:30', '2026-08-22 10:30:00')])
        out = ssm.build_fire_feature_table(fire, _make_sources(bars, db))
        self.assertAlmostEqual(float(out['ratio_z_all'].iloc[0]), 0.2)
        self.assertAlmostEqual(float(out['ratio_z_top10'].iloc[0]), 0.4)
        self.assertEqual(float(out['has_depth'].iloc[0]), 1.0)

    def test_rule_reacts_only_to_closed_losses_claude_audit(self):
        """OFF_FOR_DAY must not block a fire because of an earlier fire that had not CLOSED yet."""
        T = pd.Timestamp
        df = pd.DataFrame({
            'id': [1, 2, 3],
            'unit_dir': ['U|LONG|RTH'] * 3,
            'eff_session_date': ['2026-10-01'] * 3,
            'fired_ts': [T('2026-10-01 10:00'), T('2026-10-01 10:05'), T('2026-10-01 10:30')],
            'exit_abs': [T('2026-10-01 10:20'), T('2026-10-01 10:25'), T('2026-10-01 10:40')],
            'sig_class_mix': ['RUN_OVER', 'WORKED', 'WORKED'],
            'dollars_LIVE': [-200.0, 50.0, 50.0],
        })
        rule, plus = ssm.simulate_model_plus_rule(df, np.zeros(3, dtype=bool))
        # fire 2 fired at 10:05, before fire 1's loss closed at 10:20 -> must trade
        self.assertEqual(list(rule), [False, False, True])
        self.assertEqual(list(plus), [False, False, True])
        # model skips fire 1 -> its loss is never taken, rule never trips
        rule2, plus2 = ssm.simulate_model_plus_rule(df, np.array([True, False, False]))
        self.assertEqual(list(plus2), [True, False, False])


if __name__ == '__main__':
    unittest.main()
