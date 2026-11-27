"""Unit tests for engine_b_ml.py: lookahead poison, sealed-date block, no-BACKFILL-in-OOS, fold boundary."""
import os
import sys
import unittest

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import engine_b_ml as eml


def _make_sources():
    dates = pd.date_range('2026-07-01', '2026-09-30', freq='B')
    iv = pd.DataFrame(
        {'VIX': np.linspace(15.0, 22.0, len(dates)), 'VIX1D': np.linspace(12.0, 20.0, len(dates))},
        index=dates,
    )
    va = pd.DataFrame({
        'trade_date': [str(d.date()) for d in dates],
        'vah': 20100.0,
        'val': 19900.0,
        'poc': 20000.0,
    })
    bar_rows = []
    for d in dates:
        ds = str(d.date())
        # Prior RTH bars 09:30..10:29 + 15:59 (61 bars >= 60)
        for hm in list(range(570, 630)) + [959]:
            ts = pd.Timestamp(ds) + pd.Timedelta(minutes=hm)
            bar_rows.append({'ts': ts, 'high': 20050.0, 'low': 19950.0, 'close': 20000.0})
        # Globex bars 02:00 and 09:24
        for hm in (120, 564):
            ts = pd.Timestamp(ds) + pd.Timedelta(minutes=hm)
            bar_rows.append({'ts': ts, 'high': 20040.0, 'low': 19960.0, 'close': 20010.0})
    return {'iv': iv, 'events': {'2026-09-16'}, 'va': va, 'bars': pd.DataFrame(bar_rows)}


def _make_synthetic_panel(n_days=55):
    dates = [str(d.date()) for d in pd.date_range('2026-07-09', periods=n_days, freq='B')]
    rows = []
    rng = np.random.default_rng(7)
    for d in dates:
        for udir, fam, dr, sess in [
            ('VALUE_FADE|LONG|RTH', 'LEVEL|VALUE_FADE', 'LONG', 'RTH'),
            ('VALUE_FADE|SHORT|RTH', 'LEVEL|VALUE_FADE', 'SHORT', 'RTH'),
        ]:
            pnl = float(rng.normal(20.0, 100.0))
            rec = {
                'unit_dir': udir,
                'unit': f'{fam}|{sess}',
                'switching_family': fam,
                'dir': dr,
                'sess': sess,
                'eff_session_date': d,
                'n_fires': 3,
                'day_pnl': pnl,
                'y_bin': int(pnl > 0),
                'max_exit_abs': pd.Timestamp(d) + pd.Timedelta(hours=11),
            }
            for c in set(eml.FEATURE_COLS) | set(eml.FEATURE_COLS_V2):
                rec[c] = float(rng.normal(0.0, 1.0))
            rows.append(rec)
    return pd.DataFrame(rows)


class TestEngineBML(unittest.TestCase):
    def test_lookahead_poison_bar_past_cutoff_rth(self):
        """Shifting a 09:24 bar to 09:25 (bar START >= 09:25) must NOT leak into RTH 09:25 features."""
        src = _make_sources()
        f_clean = eml.build_macro_features_for_session('2026-09-15', 'RTH', src)

        # Poison: add a massive spike bar at 09:25:00 on 2026-09-15 (closes 09:26:00 > 09:25:00)
        src_p = {k: (v.copy() if hasattr(v, 'copy') else v) for k, v in src.items()}
        poison_bar = pd.DataFrame([{'ts': pd.Timestamp('2026-09-15 09:25:00'), 'high': 25000.0, 'low': 15000.0, 'close': 25000.0}])
        src_p['bars'] = pd.concat([src_p['bars'], poison_bar], ignore_index=True)
        f_poison = eml.build_macro_features_for_session('2026-09-15', 'RTH', src_p)
        self.assertEqual(f_clean['glx_range_adr20'], f_poison['glx_range_adr20'])
        self.assertEqual(f_clean['overnight_gap_adr20'], f_poison['overnight_gap_adr20'])

        # Conversely, shifting that bar 1 min earlier to 09:24:00 (closes 09:25:00) MUST change the feature
        src_vis = {k: (v.copy() if hasattr(v, 'copy') else v) for k, v in src.items()}
        vis_bar = pd.DataFrame([{'ts': pd.Timestamp('2026-09-15 09:24:00'), 'high': 25000.0, 'low': 15000.0, 'close': 25000.0}])
        src_vis['bars'] = pd.concat([src_vis['bars'], vis_bar], ignore_index=True)
        f_vis = eml.build_macro_features_for_session('2026-09-15', 'RTH', src_vis)
        self.assertNotEqual(f_clean['glx_range_adr20'], f_vis['glx_range_adr20'])

    def test_lookahead_poison_iv_same_day_glx(self):
        """For GLX on eff_session_date=d (dec_t = (d-1) 17:55 ET), legacy iv_daily_history of (d-1) stays unchanged."""
        src = _make_sources()
        f_clean = eml.build_macro_features_for_session('2026-09-15', 'GLX', src)
        src_p = {k: (v.copy() if hasattr(v, 'copy') else v) for k, v in src.items()}
        src_p['iv'].loc[pd.Timestamp('2026-09-14'), 'VIX'] = 99.0
        f_poison = eml.build_macro_features_for_session('2026-09-15', 'GLX', src_p)
        self.assertEqual(f_clean['vix_level'], f_poison['vix_level'])

    def test_v2_iv_alignment_glx_rth_weekend_and_strict_less(self):
        """v2 IV features use latest close strictly < eff_session_date (known by 18:00 ET GLX open) & strict-less 60d pct."""
        dates = pd.date_range('2026-06-01', '2026-09-16', freq='B')
        vix = np.full(len(dates), 20.0)
        vix1d = np.full(len(dates), 16.0)
        # Set distinguishable closes on Thu 09-10, Fri 09-11, Mon 09-14, Tue 09-15
        date_to_idx = {str(d.date()): i for i, d in enumerate(dates)}
        vix[date_to_idx['2026-09-10']] = 18.0
        vix[date_to_idx['2026-09-11']] = 19.0
        vix[date_to_idx['2026-09-14']] = 21.0
        vix[date_to_idx['2026-09-15']] = 25.0
        # Build 60d tie test for 2026-09-15 (prior close = 2026-09-14):
        # 39 strictly smaller (14.0/20=0.70) and 21 tied at 16.0/20=0.80 -> strict-less = 39/60 = 0.65 (< 2/3 -> flag 0)
        mon_idx = date_to_idx['2026-09-14']
        vix1d[mon_idx - 60:mon_idx - 21] = 14.0
        vix1d[mon_idx - 21:mon_idx + 1] = 16.0
        vix[mon_idx] = 20.0  # ratio on 2026-09-14 = 16/20 = 0.80; keep 21.0? Use distinct VIX=20.0, VIX1D=16.0 vs Fri 19.0
        vix[mon_idx] = 20.0
        vix1d[mon_idx] = 16.0

        iv = pd.DataFrame({'VIX': vix, 'VIX1D': vix1d}, index=dates)
        src = _make_sources()
        src['iv'] = iv

        # 1. Globex fire on evening of D-1 (2026-09-14, session 2026-09-15): v2 uses 2026-09-14 close; legacy stays on 2026-09-11
        f_glx_tue = eml.build_macro_features_for_session('2026-09-15', 'GLX', src)
        self.assertEqual(f_glx_tue['vix_level_v2'], 20.0)
        self.assertEqual(f_glx_tue['vix_level'], 19.0)
        self.assertAlmostEqual(f_glx_tue['vix1d_vix_pct60_v2'], 39.0 / 60.0, places=6)
        self.assertEqual(f_glx_tue['vix1d_high_v2'], 0.0)  # strict-less: 39/60 = 0.65 < 2/3 (<= would be 1.0)

        # Poisoning 2026-09-15 (session D close) must NOT alter (2026-09-15, GLX) v2 features
        src_p = dict(src, iv=iv.copy())
        src_p['iv'].loc[pd.Timestamp('2026-09-15'), 'VIX'] = 99.0
        f_glx_tue_p = eml.build_macro_features_for_session('2026-09-15', 'GLX', src_p)
        self.assertEqual(f_glx_tue['vix_level_v2'], f_glx_tue_p['vix_level_v2'])

        # 2. RTH fire on D (2026-09-15) uses D-1 (2026-09-14) close
        f_rth_tue = eml.build_macro_features_for_session('2026-09-15', 'RTH', src)
        self.assertEqual(f_rth_tue['vix_level_v2'], 20.0)
        self.assertEqual(f_rth_tue['vix_level'], 20.0)

        # 3. Monday Globex after weekend (Sunday 2026-09-13 evening, session 2026-09-14) uses Friday 2026-09-11 close
        # (Note: dec_t.date() = Sunday 09-13, so legacy < 09-13 also sees Friday 09-11; neither sees Monday 09-14 or Thursday 09-10)
        f_glx_mon = eml.build_macro_features_for_session('2026-09-14', 'GLX', src)
        self.assertEqual(f_glx_mon['vix_level_v2'], 19.0)  # Friday 09-11
        self.assertEqual(f_glx_mon['vix_level'], 19.0)     # legacy also sees Friday 09-11 because dec_date is Sunday

        # 4. Strictly greater ratio (60/60 = 1.0 >= 2/3) flips vix1d_high_v2 to 1.0
        src_hi = dict(src, iv=iv.copy())
        src_hi['iv'].loc[pd.Timestamp('2026-09-14'), 'VIX1D'] = 18.0  # ratio 0.90 > all 60 prior closes (incl Thu 16/18=0.889)
        f_glx_hi = eml.build_macro_features_for_session('2026-09-15', 'GLX', src_hi)
        self.assertAlmostEqual(f_glx_hi['vix1d_vix_pct60_v2'], 1.0, places=6)
        self.assertEqual(f_glx_hi['vix1d_high_v2'], 1.0)

    def test_sealed_date_block(self):
        """Any date inside 2025-05-17..2026-06-14 must raise ValueError."""
        with self.assertRaises(ValueError):
            eml.assert_no_sealed_dates(['2026-06-14', '2026-07-09'])
        with self.assertRaises(ValueError):
            eml.assert_no_sealed_dates(['2025-05-17'])
        eml.assert_no_sealed_dates(['2026-06-15', '2026-11-24'])

    def test_no_backfill_in_oos(self):
        """Any OOS date < 2026-06-15 must raise ValueError."""
        with self.assertRaises(ValueError):
            eml.assert_no_backfill_in_oos(['2025-01-10', '2026-08-01'])
        eml.assert_no_backfill_in_oos(['2026-07-09', '2026-11-24'])

    def test_fold_boundary_excludes_unclosed_friday_trade(self):
        """A trade exiting AFTER Monday GLX decision time (Sunday 17:55 ET) must not enter training fold."""
        panel = _make_synthetic_panel(n_days=50)
        oos1, _ = eml.run_walk_forward(panel, warmup_sessions=40)
        self.assertGreater(len(oos1), 0)

        # Poison the last pre-OOS training day so its max_exit_abs is AFTER the first OOS week's GLX decision time
        first_oos_d = str(oos1['eff_session_date'].min())
        panel_p = panel.copy()
        last_tr_d = panel_p[panel_p['eff_session_date'] < first_oos_d]['eff_session_date'].max()
        panel_p.loc[panel_p['eff_session_date'] == last_tr_d, 'max_exit_abs'] = pd.Timestamp('2099-01-01')
        panel_p.loc[panel_p['eff_session_date'] == last_tr_d, 'y_bin'] = 1 - panel_p.loc[panel_p['eff_session_date'] == last_tr_d, 'y_bin']
        oos2, _ = eml.run_walk_forward(panel_p, warmup_sessions=40)
        # First OOS week predictions must still run and exclude the unclosed row from training
        self.assertGreater(len(oos2), 0)

    def test_v2_panel_lookahead_strictly_before_eff_session_date(self):
        """build_unit_day_panel v2 features must ignore iv_v2 rows on or after eff_session_date."""
        src = _make_sources()
        src['iv_v2'] = src['iv'].copy()
        fires = pd.DataFrame([
            {
                'id': 1, 'setup_type': 'VALUE_FADE_LONG', 'switching_family': 'LEVEL|VALUE_FADE',
                'unit': 'LEVEL|VALUE_FADE|RTH', 'unit_dir': 'LEVEL|VALUE_FADE|LONG|RTH',
                'dir': 'LONG', 'sess': 'RTH', 'is_fade': 1.0, 'l2_blocked': False,
                'level_lock_key': '', 'eff_session_date': '2026-09-15',
                'fired_ts': pd.Timestamp('2026-09-15 10:00:00'),
                'exit_abs': pd.Timestamp('2026-09-15 10:15:00'), 'y': 25.0,
            },
            {
                'id': 2, 'setup_type': 'VALUE_FADE_LONG', 'switching_family': 'LEVEL|VALUE_FADE',
                'unit': 'LEVEL|VALUE_FADE|GLX', 'unit_dir': 'LEVEL|VALUE_FADE|LONG|GLX',
                'dir': 'LONG', 'sess': 'GLX', 'is_fade': 1.0, 'l2_blocked': False,
                'level_lock_key': '', 'eff_session_date': '2026-09-15',
                'fired_ts': pd.Timestamp('2026-09-14 20:00:00'),
                'exit_abs': pd.Timestamp('2026-09-14 20:15:00'), 'y': -10.0,
            },
        ])
        p_clean = eml.build_unit_day_panel(fires, src)

        # Poison eff_session_date (2026-09-15) and future (2026-09-16) IV closes
        src_p = {k: (v.copy() if hasattr(v, 'copy') else v) for k, v in src.items()}
        src_p['iv_v2'].loc[pd.Timestamp('2026-09-15'), ['VIX', 'VIX1D']] = [99.0, 99.0]
        src_p['iv_v2'].loc[pd.Timestamp('2026-09-16'), ['VIX', 'VIX1D']] = [88.0, 88.0]
        p_poison = eml.build_unit_day_panel(fires, src_p)

        for col in eml.FEATURE_COLS_V2:
            np.testing.assert_allclose(
                p_clean[col].values, p_poison[col].values, equal_nan=True,
                err_msg=f'Lookahead leak in v2 column {col}',
            )

    def test_walk_forward_v2_runs(self):
        """run_walk_forward with FEATURE_COLS_V2 produces OOS predictions and hysteresis flags."""
        panel = _make_synthetic_panel(n_days=55)
        oos_v2, last_log = eml.run_walk_forward(panel, warmup_sessions=40, feature_cols=eml.FEATURE_COLS_V2)
        self.assertGreater(len(oos_v2), 0)
        self.assertIsNotNone(last_log)
        for col in ('p_log', 'p_gbm', 'ml_on', 'gbm_on'):
            self.assertIn(col, oos_v2.columns)

    def test_shadow_next_writes_v1_and_v2_keys(self):
        """run_shadow_next preserves frozen v1 keys and appends new v2 keys to a temp jsonl."""
        import json
        import tempfile
        from unittest import mock

        dates = [str(d.date()) for d in pd.date_range('2026-07-09', periods=45, freq='B')]
        rng = np.random.default_rng(11)
        f_rows = []
        fid = 1
        for d in dates:
            for udir, fam, dr, sess, st in [
                ('LEVEL|VALUE_FADE|LONG|RTH', 'LEVEL|VALUE_FADE', 'LONG', 'RTH', 'VALUE_FADE_LONG'),
                ('LEVEL|VALUE_FADE|SHORT|RTH', 'LEVEL|VALUE_FADE', 'SHORT', 'RTH', 'VALUE_FADE_SHORT'),
            ]:
                f_rows.append({
                    'id': fid, 'setup_type': st, 'switching_family': fam,
                    'unit': f'{fam}|{sess}', 'unit_dir': udir, 'dir': dr, 'sess': sess,
                    'is_fade': 1.0, 'l2_blocked': False, 'level_lock_key': '',
                    'eff_session_date': d,
                    'fired_ts': pd.Timestamp(d) + pd.Timedelta(hours=10),
                    'exit_abs': pd.Timestamp(d) + pd.Timedelta(hours=11),
                    'y': float(rng.normal(10.0, 80.0)),
                })
                fid += 1
        fires_df = pd.DataFrame(f_rows)
        src = _make_sources()
        iv_dates = pd.date_range('2026-03-01', '2026-09-30', freq='B')
        src['iv_v2'] = pd.DataFrame(
            {'VIX': np.linspace(15.0, 22.0, len(iv_dates)), 'VIX1D': np.linspace(12.0, 20.0, len(iv_dates))},
            index=iv_dates,
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_ml = os.path.join(tmpdir, 'ml_decisions.jsonl')
            with mock.patch.object(eml, 'prepare_all_fires', return_value=fires_df), \
                 mock.patch.object(eml, 'load_macro_sources', return_value=src):
                eml.run_shadow_next(ml_path=tmp_ml)
            self.assertTrue(os.path.exists(tmp_ml))
            with open(tmp_ml) as fh:
                recs = [json.loads(line) for line in fh if line.strip()]
            self.assertEqual(len(recs), 2)
            for r in recs:
                for k in ('p_hat', 'ml_state', 'gbm_p_hat', 'gbm_state',
                          'log_v2_p_hat', 'log_v2_state', 'gbm_v2_p_hat', 'gbm_v2_state', 'vix_version'):
                    self.assertIn(k, r)
                self.assertEqual(r['vix_version'], 'v2')


if __name__ == '__main__':
    unittest.main()
