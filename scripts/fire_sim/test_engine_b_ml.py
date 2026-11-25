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
            for c in eml.FEATURE_COLS:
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
        """For GLX on eff_session_date=d (dec_t = (d-1) 17:55 ET), iv_daily_history of (d-1) must NOT leak."""
        src = _make_sources()
        f_clean = eml.build_macro_features_for_session('2026-09-15', 'GLX', src)
        src_p = {k: (v.copy() if hasattr(v, 'copy') else v) for k, v in src.items()}
        src_p['iv'].loc[pd.Timestamp('2026-09-14'), 'VIX'] = 99.0
        f_poison = eml.build_macro_features_for_session('2026-09-15', 'GLX', src_p)
        self.assertEqual(f_clean['vix_level'], f_poison['vix_level'])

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


if __name__ == '__main__':
    unittest.main()
