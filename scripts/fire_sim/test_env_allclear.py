"""Unit tests for env_allclear.py: strict causality, lookahead poison, E1/E2/E4 state machines."""
import json
import os
import subprocess
import sys
import unittest

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MAIN_ROOT = '/home/mmoniz/trading-journal'
sys.path.insert(0, HERE)

import adaptive_switch as AS  # noqa: E402
import engine_b_ml as EB  # noqa: E402
import env_allclear as EA  # noqa: E402
import tournament as T  # noqa: E402


def _make_unit_df(specs, sess='RTH'):
    rows = []
    for idx, (d, hm_f, hm_e, y, ep, udir) in enumerate(specs):
        rows.append({
            'id': idx + 1,
            'eff_session_date': d,
            'session_date': d,
            'sess': sess,
            'unit_dir': udir,
            'style_group': 'FADE',
            'fired_ts': pd.Timestamp(f'{d} {hm_f}:00'),
            'exit_abs': pd.Timestamp(f'{d} {hm_e}:00'),
            'y': float(y),
            'env_pct': float(ep),
        })
    return pd.DataFrame(rows)


def _benched_then_recovering_specs(recover_days=7, rec_pnl=50.0, ep_list=None):
    """Build synthetic unit: 6 prior small losses -> 3 big consecutive losses (benched) -> recover_days wins."""
    specs = []
    base_days = ['2026-07-20', '2026-07-21', '2026-07-22', '2026-07-23', '2026-07-24', '2026-07-27']
    for d in base_days:
        specs.append((d, '10:00', '10:05', 30.0, 0.5, 'U|LONG|RTH'))
        specs.append((d, '11:00', '11:05', -40.0, 0.5, 'U|LONG|RTH'))
    # 3 consecutive losing days > median prior loss -> bench on 2026-07-31
    for d in ['2026-07-28', '2026-07-29', '2026-07-30']:
        specs.append((d, '10:00', '10:05', -50.0, 0.5, 'U|LONG|RTH'))
        specs.append((d, '11:00', '11:05', -50.0, 0.5, 'U|LONG|RTH'))
    rec_dates = pd.bdate_range('2026-07-31', periods=recover_days + 4).strftime('%Y-%m-%d').tolist()
    for i in range(recover_days):
        ep = ep_list[i] if ep_list is not None else 0.5
        specs.append((rec_dates[i], '10:00', '10:05', rec_pnl + i, ep, 'U|LONG|RTH'))
        specs.append((rec_dates[i], '11:00', '11:05', rec_pnl + i, ep, 'U|LONG|RTH'))
    return specs, rec_dates


class TestEnvAllClear(unittest.TestCase):
    def test_causal_env_scorer_lookahead_poison(self):
        # Poisoning future trades & features must not alter earlier session scores
        rng = np.random.default_rng(7)
        dates = pd.bdate_range('2026-07-09', periods=25).strftime('%Y-%m-%d').tolist()
        rows = []
        env_rows = []
        fid = 1
        for d_i, d in enumerate(dates):
            for hm_f, hm_e in (('09:40', '09:50'), ('11:10', '11:20')):
                y_val = 60.0 if (d_i % 2 == 0) else -40.0
                rows.append({
                    'id': fid,
                    'eff_session_date': d,
                    'sess': 'RTH',
                    'unit_dir': 'U|LONG|RTH',
                    'style_group': 'FADE',
                    'fired_ts': pd.Timestamp(f'{d} {hm_f}:00'),
                    'exit_abs': pd.Timestamp(f'{d} {hm_e}:00'),
                    'y': y_val,
                })
                ev = {c: float(rng.normal()) for c in EA.ENV_FEAT_COLS}
                ev['id'] = fid
                ev['tod_bucket'] = 570 if hm_f == '09:40' else 660
                env_rows.append(ev)
                fid += 1
        df1 = pd.DataFrame(rows)
        env1 = pd.DataFrame(env_rows)

        df2 = df1.copy()
        env2 = env1.copy()
        # Poison last 5 sessions
        df2.loc[df2.index >= 40, 'y'] = -99999.0
        env2.loc[env2.index >= 40, 'rv_15m_sigma'] = 4.0

        s1 = EA.compute_causal_env_scores(df1, env1)
        s2 = EA.compute_causal_env_scores(df2, env2)
        np.testing.assert_allclose(s1['env_score'].iloc[:40], s2['env_score'].iloc[:40], atol=1e-12)
        np.testing.assert_allclose(s1['env_pct'].iloc[:40], s2['env_pct'].iloc[:40], atol=1e-12)

    def test_e1_waits_for_allclear_after_earned(self):
        specs, rec_dates = _benched_then_recovering_specs(recover_days=7, rec_pnl=50.0, ep_list=[0.5] * 7)
        # Day after 7 winning recovery days: EARNED is True, but fire 1 has env_pct=0.20 (NOT clear), fire 2 has 0.80 (ALL-CLEAR)
        d_test = rec_dates[7]
        specs.append((d_test, '10:00', '10:05', 40.0, 0.20, 'U|LONG|RTH'))
        specs.append((d_test, '11:00', '11:05', 40.0, 0.80, 'U|LONG|RTH'))
        df = _make_unit_df(specs)
        all_days = sorted(df['eff_session_date'].unique())
        m_e0 = AS.run_s2_day_switch(df, all_days, k_scale=0.75, cap_at_s1=False)
        m_e1 = EA.simulate_e1_dataset(df, all_days, {}, {'k_scale': 0.75, 'cap_at_s1': False}, q_clear=0.67)
        self.assertTrue(bool(m_e0[-2]))   # E0 takes fire 1 on d_test
        self.assertFalse(bool(m_e1[-2]))  # E1 skips fire 1 (env_pct=0.20 < 0.67)
        self.assertTrue(bool(m_e1[-1]))   # E1 flips ON at fire 2 (env_pct=0.80 >= 0.67)

    def test_e2_modulates_earned_faster_good_slower_bad(self):
        # After 5 winning recovery days (< W_up=7): E0 is still BENCHED, but E2 with good env (0.80) unbenches faster (delta_w=2 -> W_up=5)
        specs, rec_dates = _benched_then_recovering_specs(recover_days=5, rec_pnl=50.0, ep_list=[0.5] * 5)
        d_fast = rec_dates[5]
        specs.append((d_fast, '10:00', '10:05', 40.0, 0.85, 'U|LONG|RTH'))
        df = _make_unit_df(specs)
        all_days = sorted(df['eff_session_date'].unique())
        m_e0 = AS.run_s2_day_switch(df, all_days, k_scale=0.75, cap_at_s1=False)
        m_e2 = EA.simulate_e2_dataset(df, all_days, {}, {'k_scale': 0.75, 'cap_at_s1': False}, q_clear=0.67, delta_w=2)
        self.assertFalse(bool(m_e0[-1]))  # E0 requires 7 days
        self.assertTrue(bool(m_e2[-1]))   # E2 forgives at 5 days in good env

    def test_e4_probation_survive_and_fail_streak(self):
        # Case A: Survives probation after 2 good-env winning trades (k_prob=2), then takes bad-env trade too
        specs, rec_dates = _benched_then_recovering_specs(recover_days=7, rec_pnl=50.0, ep_list=[0.5] * 7)
        d1, d2 = rec_dates[7], rec_dates[8]
        specs.extend([
            (d1, '10:00', '10:05', 40.0, 0.20, 'U|LONG|RTH'),  # skipped in probation (0.20 < 0.67)
            (d1, '11:00', '11:05', 40.0, 0.80, 'U|LONG|RTH'),  # taken in probation (#1 closed win)
            (d1, '13:00', '13:05', 40.0, 0.80, 'U|LONG|RTH'),  # taken in probation (#2 closed win)
            (d2, '10:00', '10:05', 40.0, 0.20, 'U|LONG|RTH'),  # now full ON -> taken despite 0.20!
        ])
        df = _make_unit_df(specs)
        all_days = sorted(df['eff_session_date'].unique())
        m_a, eps_a = EA.simulate_e4_dataset(df, all_days, {}, {'k_scale': 0.75, 'cap_at_s1': False}, k_prob=2, q_prob=0.67)
        self.assertFalse(bool(m_a[-4]))
        self.assertTrue(bool(m_a[-3]))
        self.assertTrue(bool(m_a[-2]))
        self.assertTrue(bool(m_a[-1]))
        self.assertEqual(eps_a[0]['outcome'], 'SURVIVED')

        # Case B: Two consecutive probation losses send unit back to BENCHED
        specs_b, rec_dates_b = _benched_then_recovering_specs(recover_days=7, rec_pnl=50.0, ep_list=[0.5] * 7)
        db1 = rec_dates_b[7]
        specs_b.extend([
            (db1, '10:00', '10:05', -30.0, 0.80, 'U|LONG|RTH'),  # prob loss #1
            (db1, '11:00', '11:05', -30.0, 0.80, 'U|LONG|RTH'),  # prob loss #2 -> streak=2
            (db1, '13:00', '13:05', 50.0, 0.90, 'U|LONG|RTH'),   # must be skipped (back to BENCHED!)
        ])
        df_b = _make_unit_df(specs_b)
        m_b, eps_b = EA.simulate_e4_dataset(df_b, sorted(df_b['eff_session_date'].unique()), {}, {'k_scale': 0.75, 'cap_at_s1': False}, k_prob=2, q_prob=0.67)
        self.assertTrue(bool(m_b[-3]))
        self.assertTrue(bool(m_b[-2]))
        self.assertFalse(bool(m_b[-1]))
        self.assertEqual(eps_b[0]['outcome'], 'FAILED_STREAK')

    def test_v2_alignment_and_env_allclear_uses_v2_j111(self):
        # Verify build_env_features emits both legacy and v2 IV features, and v2 uses D-1 close for GLX & RTH (Friday for Monday GLX)
        dates = pd.date_range('2026-06-01', '2026-09-16', freq='B')
        vix = np.full(len(dates), 20.0)
        vix1d = np.linspace(12.0, 18.0, len(dates))
        d_map = {str(d.date()): i for i, d in enumerate(dates)}
        # Make Friday 09-11 high ratio, Monday 09-14 low ratio, Tuesday 09-15 extreme ratio (must not leak into 09-15)
        vix1d[d_map['2026-09-10']] = 10.0
        vix1d[d_map['2026-09-11']] = 25.0  # ratio 1.25 -> high=1.0
        vix1d[d_map['2026-09-14']] = 11.0  # ratio 0.55 -> high=0.0
        vix1d[d_map['2026-09-15']] = 40.0  # future close, must not leak into 2026-09-15
        iv = pd.DataFrame({'VIX': vix, 'VIX1D': vix1d}, index=dates)

        bar_rows = []
        for d in dates[-15:]:
            ds = str(d.date())
            for hm in list(range(570, 630)) + [959]:
                bar_rows.append({'ts': pd.Timestamp(ds) + pd.Timedelta(minutes=hm), 'open': 20000.0, 'high': 20020.0, 'low': 19980.0, 'close': 20000.0, 'num_trades': 100.0, 'volume': 200.0})
            for hm in (120, 564, 1140):
                bar_rows.append({'ts': pd.Timestamp(ds) + pd.Timedelta(minutes=hm), 'open': 20000.0, 'high': 20010.0, 'low': 19990.0, 'close': 20000.0, 'num_trades': 50.0, 'volume': 100.0})
        va = pd.DataFrame({'trade_date': [str(d.date()) for d in dates], 'vah': 20050.0, 'val': 19950.0, 'poc': 20000.0})
        sources = {'iv': iv, 'events': set(), 'va': va, 'bars': pd.DataFrame(bar_rows).sort_values('ts').reset_index(drop=True)}

        df = pd.DataFrame([
            {'id': 1, 'eff_session_date': '2026-09-14', 'sess': 'GLX', 'unit_dir': 'U|LONG|GLX', 'style_group': 'FADE', 'fired_ts': pd.Timestamp('2026-09-13 20:00:00'), 'exit_abs': pd.Timestamp('2026-09-13 20:10:00'), 'y': 10.0},
            {'id': 2, 'eff_session_date': '2026-09-15', 'sess': 'GLX', 'unit_dir': 'U|LONG|GLX', 'style_group': 'FADE', 'fired_ts': pd.Timestamp('2026-09-14 20:00:00'), 'exit_abs': pd.Timestamp('2026-09-14 20:10:00'), 'y': 10.0},
            {'id': 3, 'eff_session_date': '2026-09-15', 'sess': 'RTH', 'unit_dir': 'U|LONG|RTH', 'style_group': 'FADE', 'fired_ts': pd.Timestamp('2026-09-15 10:00:00'), 'exit_abs': pd.Timestamp('2026-09-15 10:10:00'), 'y': 10.0},
        ])
        env_df = EA.build_env_features(df, sources)
        # Monday GLX (id=1) uses Friday 09-11 close -> vix1d_high_v2=1.0 (not Thursday 09-10 or Monday 09-14)
        self.assertEqual(float(env_df.loc[env_df['id'] == 1, 'vix1d_high_v2'].iloc[0]), 1.0)
        self.assertEqual(float(env_df.loc[env_df['id'] == 1, 'vix1d_high'].iloc[0]), 1.0)
        # Tuesday GLX (id=2) uses Monday 09-14 close -> vix1d_high_v2=0.0 (legacy saw Friday 09-11 -> 1.0)
        self.assertEqual(float(env_df.loc[env_df['id'] == 2, 'vix1d_high_v2'].iloc[0]), 0.0)
        self.assertEqual(float(env_df.loc[env_df['id'] == 2, 'vix1d_high'].iloc[0]), 1.0)
        # Tuesday RTH (id=3) uses Monday 09-14 close -> vix1d_high_v2=0.0
        self.assertEqual(float(env_df.loc[env_df['id'] == 3, 'vix1d_high_v2'].iloc[0]), 0.0)
        self.assertEqual(EA.ENV_FEAT_COLS_V2[:2], ['vix1d_vix_z60_v2', 'vix1d_high_v2'])

    def test_v2_invariant_matches_tournament_and_odte_20260709_20261127(self):
        """Rule 3 invariant: re-derive v2 across 2026-07-09..2026-11-27 and assert 0 mismatches vs tournament & odteOrbOrders."""
        sess_dates = pd.bdate_range('2026-07-09', '2026-11-27').strftime('%Y-%m-%d').tolist()
        src = EB.load_macro_sources(bar_start='2026-06-15', bar_end='2026-11-28')
        t_flags = T.vix1d_high_latest_by_session(sess_dates)

        # Also check env_allclear.build_env_features vix1d_high_v2 on synthetic RTH & GLX fires for every session
        ea_src = EA.load_env_sources(bar_start='2026-06-15', bar_end='2026-11-28')
        rows = []
        fid = 1
        for d in sess_dates:
            rows.append({'id': fid, 'eff_session_date': d, 'sess': 'GLX', 'fired_ts': pd.Timestamp(d) - pd.Timedelta(hours=4)})
            fid += 1
            rows.append({'id': fid, 'eff_session_date': d, 'sess': 'RTH', 'fired_ts': pd.Timestamp(d) + pd.Timedelta(hours=10)})
            fid += 1
        env_df = EA.build_env_features(pd.DataFrame(rows), ea_src)

        node_cwd = ROOT if os.path.exists(os.path.join(ROOT, 'node_modules')) else MAIN_ROOT
        js_code = (
            'import { computeDayFlag, expectedPriorTradingDate } from "./server/services/odteOrbOrders.js";'
            'import { query } from "./server/db.js";'
            'const res = await query("SELECT trade_date::text AS trade_date, MAX(CASE WHEN symbol=\'VIX1D\' THEN close::float END) AS vix1d, MAX(CASE WHEN symbol=\'VIX\' THEN close::float END) AS vix FROM iv_daily_history WHERE symbol IN (\'VIX1D\',\'VIX\') GROUP BY 1 HAVING MAX(CASE WHEN symbol=\'VIX1D\' THEN close END)>0 AND MAX(CASE WHEN symbol=\'VIX\' THEN close END)>0 ORDER BY 1");'
            'const sess = JSON.parse(process.argv[1]);'
            'const out = {};'
            'for (const d of sess) out[d] = computeDayFlag(res.rows, expectedPriorTradingDate(d));'
            'console.log(JSON.stringify(out)); process.exit(0);'
        )
        p = subprocess.run(['node', '--input-type=module', '-e', js_code, json.dumps(sess_dates)], capture_output=True, text=True, cwd=node_cwd)
        self.assertEqual(p.returncode, 0, msg=p.stderr)
        od_out = json.loads(p.stdout.strip().splitlines()[-1])

        mismatches = []
        for idx_d, (d, tf) in enumerate(zip(sess_dates, t_flags)):
            m_glx = EB.build_macro_features_for_session(d, 'GLX', src)['vix1d_high_v2']
            m_rth = EB.build_macro_features_for_session(d, 'RTH', src)['vix1d_high_v2']
            ea_glx = float(env_df.iloc[2 * idx_d]['vix1d_high_v2'])
            ea_rth = float(env_df.iloc[2 * idx_d + 1]['vix1d_high_v2'])
            od = od_out[d]
            od_flag = 1.0 if (od['ok'] and od['flag']) else 0.0
            if not (od['ok'] and m_glx == m_rth == ea_glx == ea_rth == float(tf) == od_flag):
                mismatches.append((d, m_glx, m_rth, ea_glx, ea_rth, float(tf), od_flag, od['ok']))
        self.assertEqual(len(mismatches), 0, msg=f'Mismatches found: {mismatches}')


if __name__ == '__main__':
    unittest.main()
