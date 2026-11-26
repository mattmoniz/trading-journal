"""Unit, invariant, parity, and lookahead-poison tests for Phase 2 signal_skip_ml_v2.py (J114)."""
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

import engine_b_ml as eb  # noqa: E402
import signal_skip_ml as ssm  # noqa: E402
import signal_skip_ml_v2 as ssm2  # noqa: E402
import test_signal_skip_ml as t_v1  # noqa: E402
import tournament as T  # noqa: E402


def _make_long_iv_sources(bars_df=None, depth_bars=None):
    src = t_v1._make_sources(bars_df=bars_df, depth_bars=depth_bars)
    dates = pd.date_range('2026-05-01', '2026-09-16', freq='B')
    vix = np.full(len(dates), 20.0)
    vix1d = np.linspace(12.0, 17.0, len(dates))
    d_map = {str(d.date()): i for i, d in enumerate(dates)}
    # Distinct closes on Thu 09-10, Fri 09-11, Mon 09-14, Tue 09-15
    vix[d_map['2026-09-10']] = 18.0
    vix[d_map['2026-09-11']] = 19.0
    vix[d_map['2026-09-14']] = 21.0
    vix[d_map['2026-09-15']] = 25.0
    # Strict-less 60d test for 2026-09-15 (prior close = Mon 09-14):
    # 39 strictly smaller (14.0/20 = 0.70) and 21 tied at 16.0/20 = 0.80 -> 39/60 = 0.65 (< 2/3 -> flag 0)
    mon_i = d_map['2026-09-14']
    vix1d[mon_i - 60:mon_i - 21] = 14.0
    vix1d[mon_i - 21:mon_i + 1] = 16.0
    vix[mon_i] = 20.0
    vix1d[mon_i] = 16.0
    iv = pd.DataFrame({'VIX': vix, 'VIX1D': vix1d}, index=dates)
    src['iv'] = iv
    src['iv_v2'] = iv.copy()
    return src


class TestSignalSkipMLV2(unittest.TestCase):
    def test_feature_set_differs_only_on_4_vix_cols(self):
        df = pd.DataFrame(columns=ssm.INTRADAY_FEATURE_COLS + ssm.PREOPEN_FEATURE_COLS + VIX_EXTRA() + ssm.RATIO_FEATURE_COLS + ['fam_VALUE_FADE'])
        fs1 = ssm.get_feature_sets(df)
        fs2 = ssm2.get_feature_sets_v2(df)
        self.assertEqual(len(fs1['FULL']), len(fs2['FULL']))
        diffs = [(a, b) for a, b in zip(fs1['FULL'], fs2['FULL']) if a != b]
        self.assertEqual(
            diffs,
            [
                ('vix_level', 'vix_level_v2'),
                ('vix_z20', 'vix_z20_v2'),
                ('vix_chg_1d', 'vix_chg_1d_v2'),
                ('vix1d_vix_pct60', 'vix1d_vix_pct60_v2'),
            ],
        )

    def test_v2_feature_invariant_matches_engine_b_and_odte_20260709_20261127(self):
        """hr-040 invariant: signal_skip_ml_v2 _v2 features match engine_b_ml v2 & odteOrbOrders across all 102 sessions."""
        sess_dates = pd.bdate_range('2026-07-09', '2026-11-27').strftime('%Y-%m-%d').tolist()
        src = eb.load_macro_sources(bar_start='2026-06-15', bar_end='2026-11-28')
        t_flags = T.vix1d_high_latest_by_session(sess_dates)

        # Synthetic fires across every (eff_session_date, sess) with empty bars/depth -> tests pure macro/v2 path without touching outcomes
        rows = []
        fid = 1
        for d in sess_dates:
            rows.append(t_v1._make_fire(fid, d, f'{d} 01:00:00', f'{d} 01:10:00', udir='VALUE_FADE|LONG|GLX'))
            fid += 1
            rows.append(t_v1._make_fire(fid, d, f'{d} 10:00:00', f'{d} 10:10:00', udir='VALUE_FADE|LONG|RTH'))
            fid += 1
        syn_fires = pd.DataFrame(rows)
        syn_src = dict(src, bars=pd.DataFrame(columns=['ts', 'open', 'high', 'low', 'close', 'num_trades', 'volume']), depth_bars=ssm._empty_depth_bars())
        feat_df = ssm2.build_fire_feature_table_v2(syn_fires, syn_src)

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
            r_glx = feat_df.iloc[2 * idx_d]
            r_rth = feat_df.iloc[2 * idx_d + 1]
            eb_glx = eb.build_macro_features_for_session(d, 'GLX', src)
            eb_rth = eb.build_macro_features_for_session(d, 'RTH', src)
            for c in ssm2.VIX_V2_COLS + ['vix1d_high_v2']:
                if not (np.isclose(r_glx[c], eb_glx[c], equal_nan=True) and np.isclose(r_rth[c], eb_rth[c], equal_nan=True)):
                    mismatches.append((d, c, r_glx[c], eb_glx[c], r_rth[c], eb_rth[c]))
            od = od_out[d]
            od_flag = 1.0 if (od['ok'] and od['flag']) else 0.0
            if not (od['ok'] and float(r_glx['vix1d_high_v2']) == float(r_rth['vix1d_high_v2']) == float(tf) == od_flag):
                mismatches.append((d, 'vix1d_high_v2', r_glx['vix1d_high_v2'], r_rth['vix1d_high_v2'], float(tf), od_flag))
        self.assertEqual(len(mismatches), 0, msg=f'Mismatches: {mismatches[:5]}')

    def test_poison_v2_iv_alignment_and_strict_causality(self):
        """v2 IV uses latest close strictly < eff_session_date; same-day D IV cannot leak into GLX or RTH."""
        bars = t_v1._make_bars(start='2026-09-12 09:00:00', n_days=4, bars_per_day=450)
        src = _make_long_iv_sources(bars_df=bars)
        fires = pd.DataFrame([
            t_v1._make_fire(1, '2026-09-14', '2026-09-13 20:00:00', '2026-09-13 20:20:00', udir='VALUE_FADE|LONG|GLX'),
            t_v1._make_fire(2, '2026-09-15', '2026-09-14 20:00:00', '2026-09-14 20:20:00', udir='VALUE_FADE|LONG|GLX'),
            t_v1._make_fire(3, '2026-09-15', '2026-09-15 10:15:00', '2026-09-15 10:30:00', udir='VALUE_FADE|LONG|RTH'),
        ])
        out = ssm2.build_fire_feature_table_v2(fires, src)
        # Monday GLX (2026-09-14) uses Friday 2026-09-11 (VIX=19.0)
        self.assertEqual(float(out.loc[out['id'] == 1, 'vix_level_v2'].iloc[0]), 19.0)
        # Tuesday GLX (2026-09-15) uses Monday 2026-09-14 (VIX=20.0), whereas legacy stayed on Friday 19.0
        self.assertEqual(float(out.loc[out['id'] == 2, 'vix_level_v2'].iloc[0]), 20.0)
        self.assertEqual(float(out.loc[out['id'] == 2, 'vix_level'].iloc[0]), 19.0)
        self.assertAlmostEqual(float(out.loc[out['id'] == 2, 'vix1d_vix_pct60_v2'].iloc[0]), 39.0 / 60.0, places=6)
        self.assertEqual(float(out.loc[out['id'] == 2, 'vix1d_high_v2'].iloc[0]), 0.0)
        # Tuesday RTH (2026-09-15) also uses Monday 2026-09-14 (VIX=20.0)
        self.assertEqual(float(out.loc[out['id'] == 3, 'vix_level_v2'].iloc[0]), 20.0)

        # Poisoning 2026-09-15 close must NOT alter any 2026-09-15 (GLX or RTH) _v2 feature
        src_p = _make_long_iv_sources(bars_df=bars)
        src_p['iv_v2'].loc[pd.Timestamp('2026-09-15'), ['VIX', 'VIX1D']] = [99.0, 99.0]
        src_p['iv'].loc[pd.Timestamp('2026-09-15'), ['VIX', 'VIX1D']] = [99.0, 99.0]
        out_p = ssm2.build_fire_feature_table_v2(fires, src_p)
        for col in ssm2.VIX_V2_COLS:
            np.testing.assert_allclose(out[col].values, out_p[col].values, equal_nan=True)

    def test_legacy_walk_forward_parity_and_v2_fold_poison(self):
        """Parametric walk-forward matches legacy bit-for-bit on legacy cols; v2 fold builder rejects OOS & unclosed leakage."""
        rng = np.random.default_rng(11)
        dates = pd.bdate_range('2026-07-09', periods=45).strftime('%Y-%m-%d').tolist()
        all_cols = ssm.INTRADAY_FEATURE_COLS + ssm.PREOPEN_FEATURE_COLS + ssm2.VIX_V2_COLS + ssm.RATIO_FEATURE_COLS
        rows = []
        fid = 1
        for d in dates:
            for _ in range(4):
                x1 = float(rng.normal())
                y = int(x1 > 0.2)
                row = {
                    'id': fid, 'eff_session_date': d,
                    'fired_ts': pd.Timestamp(f'{d} 10:00:00'),
                    'exit_abs': pd.Timestamp(f'{d} 10:30:00'),
                    'unit_dir': 'VALUE_FADE|LONG|RTH', 'unit': 'VALUE_FADE|RTH',
                    'switching_family': 'VALUE_FADE', 'sess': 'RTH', 'dir': 'LONG',
                    'y_skip': y, 'dollars_LIVE': -50.0 if y else 50.0, 'sig_class_mix': 'RUN_OVER' if y else 'WORKED',
                    'fam_VALUE_FADE': 1.0,
                }
                for c in all_cols:
                    row[c] = x1 if c == 'speed_5m_adr20' else float(rng.normal())
                rows.append(row)
                fid += 1
        df = pd.DataFrame(rows)

        # 1. Exact parity against legacy ssm.run_walk_forward when using legacy feature sets
        oos_leg, _ = ssm.run_walk_forward(df.copy(), warmup_sessions=40)
        oos_par, _ = ssm2.run_walk_forward_parametric(
            df.copy(), ssm.get_feature_sets(df), warmup_sessions=40, suffix='', vix_cols=ssm2.VIX_V1_COLS
        )
        np.testing.assert_allclose(oos_leg['p_gbm'].values, oos_par['p_gbm'].values)
        np.testing.assert_allclose(oos_leg['p_log'].values, oos_par['p_log'].values)
        self.assertTrue((oos_leg['skip_P2_GBM'].values == oos_par['skip_P2_GBM'].values).all())

        # 2. v2 fold builder: flipping OOS labels in final week leaves all v2 predictions bit-identical
        oos_v2_a, _ = ssm2.run_walk_forward_v2(df.copy(), warmup_sessions=40)
        df_mut = df.copy()
        df_mut.loc[df_mut['eff_session_date'] >= dates[42], 'y_skip'] = 1 - df_mut.loc[df_mut['eff_session_date'] >= dates[42], 'y_skip']
        oos_v2_b, _ = ssm2.run_walk_forward_v2(df_mut, warmup_sessions=40)
        np.testing.assert_allclose(oos_v2_a['p_gbm_V2'].values, oos_v2_b['p_gbm_V2'].values)
        np.testing.assert_allclose(oos_v2_a['p_log_V2'].values, oos_v2_b['p_log_V2'].values)

        # 3. Unclosed training trade (exit_abs = 2099) on last warmup day must be excluded from Week 1 training
        df_wknd = df.copy()
        df_wknd.loc[df_wknd['eff_session_date'] == dates[39], 'exit_abs'] = pd.Timestamp('2099-01-01')
        oos_v2_c, _ = ssm2.run_walk_forward_v2(df_wknd, warmup_sessions=40)
        self.assertFalse(np.allclose(oos_v2_a['p_log_V2'].values[:8], oos_v2_c['p_log_V2'].values[:8]))


def VIX_EXTRA():
    return ssm2.VIX_V2_COLS


if __name__ == '__main__':
    unittest.main()
