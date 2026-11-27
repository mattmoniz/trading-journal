#!/usr/bin/env python3
"""Unit tests for scripts/vx_flow/vx_500v_extreme.py (run BEFORE any outcome read)."""
import datetime as dt
import os
import sys
import unittest

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import vx_500v_extreme as VX  # noqa: E402


def _make_synthetic_bars(n_rth=70, n_glx=70, start_date=dt.date(2026, 7, 1)):
    rows = []
    for d_off in range(3):
        dd = start_date + dt.timedelta(days=d_off)
        # GLX bars (0..36000)
        for i in range(n_glx // 3):
            s = 100.0 + i * 100.0
            e = s + 80.0
            c = 20.0 + 0.05 * i + (0.5 if i == 15 else 0.0)
            rows.append({
                'dd': dd, 'sym': 'VXN26', 'bar_idx': i, 'track': 'GLX',
                'start_sec': s, 'end_sec': e,
                'start_ts': VX.sec_to_et_ts(dd, s), 'end_ts': VX.sec_to_et_ts(dd, e),
                'o': c - 0.05, 'h': c + 0.05, 'l': c - 0.1, 'c': c,
                'v': 500, 'bid': 250.0, 'ask': 250.0, 'n_ticks': 10, 'dur': 80.0,
            })
        # RTH bars (55800..75000)
        for i in range(n_rth // 3):
            s = 55800.0 + i * 20.0
            e = s + 5.0
            c = 25.0 - 0.02 * i
            rows.append({
                'dd': dd, 'sym': 'VXN26', 'bar_idx': 100 + i, 'track': 'RTH',
                'start_sec': s, 'end_sec': e,
                'start_ts': VX.sec_to_et_ts(dd, s), 'end_ts': VX.sec_to_et_ts(dd, e),
                'o': c + 0.02, 'h': c + 0.05, 'l': c - 0.05, 'c': c,
                'v': 500, 'bid': 250.0, 'ask': 250.0, 'n_ticks': 10, 'dur': 5.0,
            })
    return pd.DataFrame(rows).sort_values('end_ts').reset_index(drop=True)


class TestVx500vExtreme(unittest.TestCase):
    def test_per_track_bands_never_mix_rth_and_glx(self):
        df = _make_synthetic_bars(n_rth=180, n_glx=180)
        # Make RTH durations ~5s and GLX durations ~5000s; under TRACK_50, GLX mean ldur should reflect GLX (~log(5000)), not RTH (~log(5))
        df.loc[df['track'] == 'GLX', 'dur'] = 5000.0
        df.loc[df['track'] == 'RTH', 'dur'] = 5.0
        res = VX.compute_track_indicators(df, band_mode='TRACK_50', min_periods=10)
        glx_mu = res[(res['track'] == 'GLX') & res['ldur_mu50'].notna()]['ldur_mu50'].iloc[-1]
        rth_mu = res[(res['track'] == 'RTH') & res['ldur_mu50'].notna()]['ldur_mu50'].iloc[-1]
        self.assertAlmostEqual(glx_mu, np.log(5000.0), places=4)
        self.assertAlmostEqual(rth_mu, np.log(5.0), places=4)

    def test_causal_duration_floor_ignores_future_sessions(self):
        df = _make_synthetic_bars(n_rth=90, n_glx=90)
        res1 = VX.compute_track_indicators(df.copy(), band_mode='TRACK_50', dur_floor_mode='causal_p01', min_periods=10)
        # Poison future session (day 3) with tiny 0.001s durations
        df2 = df.copy()
        max_dd = df2['dd'].max()
        df2.loc[df2['dd'] == max_dd, 'dur'] = 0.001
        res2 = VX.compute_track_indicators(df2, band_mode='TRACK_50', dur_floor_mode='causal_p01', min_periods=10)
        early1 = res1[res1['dd'] < max_dd]['dur_floor'].values
        early2 = res2[res2['dd'] < max_dd]['dur_floor'].values
        np.testing.assert_allclose(early1, early2)

    def test_session_resets_1700_1800_and_holidays(self):
        # 17:00-17:59 ET halt must return None
        self.assertIsNone(VX.trade_date_of_et(dt.datetime(2026, 7, 1, 17, 15)))
        self.assertIsNone(VX.trade_date_of_et(dt.datetime(2026, 7, 1, 17, 59)))
        # 18:00 ET starts next trade date
        self.assertEqual(VX.trade_date_of_et(dt.datetime(2026, 7, 1, 18, 0)), dt.date(2026, 7, 2))
        # Saturday and Sunday before 18:00 are None; Sunday 18:00 is Monday
        self.assertIsNone(VX.trade_date_of_et(dt.datetime(2026, 7, 4, 12, 0)))
        self.assertIsNone(VX.trade_date_of_et(dt.datetime(2026, 7, 5, 17, 30)))
        self.assertEqual(VX.trade_date_of_et(dt.datetime(2026, 7, 5, 18, 0)), dt.date(2026, 7, 6))
        # Holiday early close (Thanksgiving 2026-11-26): 11:29 is 2026-11-26, 17:30 halt is None, 18:00 is 2026-11-27
        self.assertEqual(VX.trade_date_of_et(dt.datetime(2026, 11, 26, 11, 29)), dt.date(2026, 11, 26))
        self.assertIsNone(VX.trade_date_of_et(dt.datetime(2026, 11, 26, 17, 30)))
        self.assertEqual(VX.trade_date_of_et(dt.datetime(2026, 11, 26, 18, 0)), dt.date(2026, 11, 27))

    def test_onset_and_30min_cooldown(self):
        dd = dt.date(2026, 7, 1)
        base_ts = pd.Timestamp('2026-07-01 10:00:00')
        # Bars at +0m, +1m (same run -> not onset), +10m (new run, <30m cooldown -> blocked), +31m (new run, >=30m -> allowed)
        rows = []
        for idx, (mins, zr, zl) in enumerate([(0, -2.0, 2.0), (1, -2.1, 2.1), (5, 0.0, 0.0), (10, -2.2, 2.2), (20, 0.0, 0.0), (31, -2.3, 2.3)]):
            rows.append({'dd': dd, 'track': 'RTH', 'end_ts': base_ts + pd.Timedelta(minutes=mins), 'z_roc': zr, 'z_ldur': zl})
        df = pd.DataFrame(rows)
        _, ev = VX.extract_events(df, cooldown_min=30)
        conj_dn = ev[(ev['rule'] == 'CONJ') & (ev['direction'] == 'DOWN')]
        self.assertEqual(len(conj_dn), 2)
        self.assertEqual(list(conj_dn['end_ts']), [base_ts, base_ts + pd.Timedelta(minutes=31)])

    def test_lag_handling_and_poison_future_nq_bar(self):
        # Build synthetic NQ 1-min panel for 2026-07-01 09:30..12:00
        ts = pd.date_range('2026-06-15 00:00', '2026-11-27 00:00', freq='min', inclusive='left')
        nq = pd.DataFrame({'ts': ts, 'contract': 'NQU26', 'open': 20000.0, 'high': 20005.0, 'low': 19995.0, 'close': 20001.0})
        panel = VX.build_nq_minute_panel(nq)

        t_sig = pd.Timestamp('2026-07-01 10:15:20')
        # At L=15, t_dec = 10:30:20 -> entry_ts = 10:31:00
        r1 = VX.eval_nq_t2_at_time(panel, t_sig, lag_min=15, direction='DOWN')
        self.assertEqual(r1['entry_ts'], pd.Timestamp('2026-07-01 10:31:00'))
        # At L=0 (+15s buffer), t_dec = 10:15:35 -> entry_ts = 10:16:00
        r0 = VX.eval_nq_t2_at_time(panel, t_sig, lag_min=0, direction='DOWN')
        self.assertEqual(r0['entry_ts'], pd.Timestamp('2026-07-01 10:16:00'))

        # Poison test: shift NQ bar AT 10:31:00 (and future) by +5000 pts -> causal pre-features (nq_pre30, nq_rng30) must NOT change!
        nq_poison = nq.copy()
        nq_poison.loc[nq_poison['ts'] >= pd.Timestamp('2026-07-01 10:31:00'), ['open', 'high', 'low', 'close']] += 5000.0
        panel_p = VX.build_nq_minute_panel(nq_poison)
        rp = VX.eval_nq_t2_at_time(panel_p, t_sig, lag_min=15, direction='DOWN')
        self.assertEqual(r1['nq_pre30'], rp['nq_pre30'])
        self.assertEqual(r1['nq_rng30'], rp['nq_rng30'])

    def test_t3_sets_are_disjoint(self):
        dd = dt.date(2026, 7, 1)
        base_ts = pd.Timestamp('2026-07-01 10:00:00')
        df = pd.DataFrame([
            {'dd': dd, 'track': 'RTH', 'end_ts': base_ts + pd.Timedelta(minutes=0), 'z_roc': -2.0, 'z_ldur': 2.0},   # CONJ
            {'dd': dd, 'track': 'RTH', 'end_ts': base_ts + pd.Timedelta(minutes=35), 'z_roc': -2.0, 'z_ldur': 0.2},  # ROC_ONLY_NO_DUR
            {'dd': dd, 'track': 'RTH', 'end_ts': base_ts + pd.Timedelta(minutes=70), 'z_roc': 0.1, 'z_ldur': 2.0},   # DUR_ONLY
        ])
        out_df, ev = VX.extract_events(df, cooldown_min=30)
        # Bar-level mutual exclusivity
        bar_sums = (
            out_df['is_conj_dn'].astype(int)
            + out_df['is_conj_up'].astype(int)
            + out_df['is_roc_only_dn'].astype(int)
            + out_df['is_roc_only_up'].astype(int)
            + out_df['is_dur_only'].astype(int)
        )
        self.assertTrue((bar_sums <= 1).all())
        conj_ts = set(ev[ev['rule'] == 'CONJ']['end_ts'])
        roc_ts = set(ev[ev['rule'] == 'ROC_ONLY_NO_DUR']['end_ts'])
        dur_ts = set(ev[ev['rule'] == 'DUR_ONLY']['end_ts'])
        self.assertEqual(len(conj_ts & roc_ts), 0)
        self.assertEqual(len(conj_ts & dur_ts), 0)
        self.assertEqual(len(roc_ts & dur_ts), 0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
