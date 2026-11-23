"""Unit tests for scripts/msm/noise_band_hold_forward.py (J39).

Tests:
  1. Trigger causality with a poisoned future bar (bars after trigger / 11:00 ET altered -> identical trigger).
  2. Market fill at the frozen acd lag (90.19 s), hold-to-15:55 ET exit.
  3. Stop hit (1.5 x ATR15 from signal close).
  4. Idempotency (re-running a date never double counts).
  5. Counts JSON keeps other keys untouched and contains zero P&L / dollar / CI keys.
"""
import datetime
import json
import os
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import mm_candidates as MM
import noise_band_hold_forward as NBH


def make_synthetic_session(date_str, open_px=20000.0, disp_pts=5.0, trigger_min_offset=None, trigger_side=1):
    """Build a synthetic 390-bar RTH minute DataFrame (09:30..15:59 ET, sec 55800..79140)."""
    n = 390
    secs = np.arange(MM.RTH_OPEN_S, MM.RTH_CLOSE_S, 60, dtype=int)
    o = np.full(n, open_px, dtype=float)
    h = np.full(n, open_px + 2.0, dtype=float)
    l = np.full(n, open_px - 2.0, dtype=float)
    c = np.full(n, open_px + disp_pts, dtype=float)
    v = np.full(n, 100.0, dtype=float)

    if trigger_min_offset is not None:
        # Place a clear breakout close at trigger_min_offset (e.g., 20 -> 09:50 ET)
        c[trigger_min_offset:] = open_px + trigger_side * 50.0
        o[trigger_min_offset:] = open_px + trigger_side * 50.0
        h[trigger_min_offset:] = open_px + trigger_side * 50.0 + 2.0
        l[trigger_min_offset:] = open_px + trigger_side * 50.0 - 2.0

    return pd.DataFrame({
        'date': date_str,
        'sec': secs,
        'o': o,
        'h': h,
        'l': l,
        'c': c,
        'v': v,
        'buy': np.full(n, 50.0, dtype=float),
        'sell': np.full(n, 50.0, dtype=float),
    })


def build_seed_sessions(n_days=20, start_date='2026-10-01'):
    """Build 20 clean RTH seed sessions (all <= 2026-11-23) with small +-5 pt dispersion."""
    frames = []
    d = datetime.date.fromisoformat(start_date)
    count = 0
    while count < n_days:
        if d.weekday() < 5 and not MM.is_inside_nq_roll_week(d.isoformat()):
            frames.append(make_synthetic_session(d.isoformat(), disp_pts=5.0))
            count += 1
        d += datetime.timedelta(days=1)
    return pd.concat(frames, ignore_index=True)


class TestNoiseBandHoldForward(unittest.TestCase):
    def test_causality_poisoned_future_bar(self):
        seed_df = build_seed_sessions(20)
        fwd_clean = make_synthetic_session('2026-11-24', trigger_min_offset=20, trigger_side=1)
        fwd_poison = fwd_clean.copy()
        # Poison bars AFTER 11:00 ET (idx >= 100) with extreme prices
        fwd_poison.loc[100:, ['o', 'h', 'l', 'c']] = 99999.0

        # Run trigger detection with identical seed history
        hist_a = [NBH.MM4.compute_rth_abs_disp(MM._session_arrays(g))[3] for _, g in seed_df.groupby('date', sort=True)]
        hist_b = [x.copy() for x in hist_a]

        trig_clean, _ = NBH.MM4.detect_t2_trigger_for_session('2026-11-24', MM._session_arrays(fwd_clean), hist_a)
        trig_poison, _ = NBH.MM4.detect_t2_trigger_for_session('2026-11-24', MM._session_arrays(fwd_poison), hist_b)

        self.assertIsNotNone(trig_clean)
        self.assertEqual(trig_clean['sec'], trig_poison['sec'])
        self.assertEqual(trig_clean['side'], trig_poison['side'])
        self.assertEqual(trig_clean['entry_ref'], trig_poison['entry_ref'])
        self.assertEqual(trig_clean['r_pts'], trig_poison['r_pts'])

    def test_market_fill_at_lag_and_hold_to_1555(self):
        seed_df = build_seed_sessions(20)
        fwd_df = make_synthetic_session('2026-11-24', trigger_min_offset=20, trigger_side=1)
        all_df = pd.concat([seed_df, fwd_df], ignore_index=True)

        # Trigger at sec = 55800 + 20*60 = 57000; t_dec = 57060; frozen lag = 90.19s -> arrival = 57150.19
        # Ticks: at 57151.0 price = 20055.0 (market entry + 1 tick slip = 20055.25), at 78900.0 (15:55) price = 20075.0
        ticks = pd.DataFrame({
            'sec': [57060.0, 57150.0, 57151.0, 70000.0, 78900.0],
            'price': [20050.0, 20052.0, 20055.0, 20065.0, 20075.0],
        })

        with tempfile.TemporaryDirectory() as tmp:
            pq_out = os.path.join(tmp, 'nbh.parquet')
            cnt_out = os.path.join(tmp, 'counts.json')
            with open(cnt_out, 'w') as f:
                json.dump({'existing_key': {'fires': 99}}, f)

            res_df, counts = NBH.run_forward(
                all_df,
                tick_loader=lambda d: ticks,
                parquet_out=pq_out,
                counts_out=cnt_out,
            )
            self.assertEqual(len(res_df), 1)
            self.assertEqual(res_df.iloc[0]['outcome_live'], 'TIME_EXPIRED')
            self.assertTrue(res_df.iloc[0]['filled_live'])
            # Entry 20055.25, exit 20075.0 - 0.25 = 20074.75 -> +19.50 pts * $2 - $2 = $37.00
            self.assertAlmostEqual(float(res_df.iloc[0]['pnl_live']), 37.0, places=2)

            # Check counts JSON keeps other keys and is blind
            with open(cnt_out) as f:
                saved = json.load(f)
            self.assertEqual(saved['existing_key'], {'fires': 99})
            self.assertEqual(saved['noise_band_hold']['fires'], 1)
            self.assertEqual(saved['noise_band_hold']['days'], 1)
            self.assertEqual(saved['noise_band_hold']['last_date'], '2026-11-24')
            self.assertEqual(saved['noise_band_hold']['futility_status'], 'PENDING')
            serialized = json.dumps(saved['noise_band_hold'])
            for bad in ('pnl', 'mean', 'ci95', 'dollars', '$'):
                self.assertNotIn(bad, serialized.lower())

    def test_stop_hit_and_idempotency(self):
        seed_df = build_seed_sessions(20)
        fwd_df = make_synthetic_session('2026-11-24', trigger_min_offset=20, trigger_side=1)
        all_df = pd.concat([seed_df, fwd_df], ignore_index=True)

        # ATR15 includes the breakout bar TR (~45/15 + 14*4/15 = 6.73 -> r_pts ~ 10.1 -> stop ~ 20039.9)
        ticks = pd.DataFrame({
            'sec': [57151.0, 60000.0, 78900.0],
            'price': [20050.0, 20035.0, 20100.0],
        })

        with tempfile.TemporaryDirectory() as tmp:
            pq_out = os.path.join(tmp, 'nbh.parquet')
            cnt_out = os.path.join(tmp, 'counts.json')

            # Run twice on the same date -> must stay n=1 (idempotent)
            NBH.run_forward(all_df, tick_loader=lambda d: ticks, parquet_out=pq_out, counts_out=cnt_out)
            res_df, counts = NBH.run_forward(all_df, tick_loader=lambda d: ticks, parquet_out=pq_out, counts_out=cnt_out)

            self.assertEqual(len(res_df), 1)
            self.assertEqual(res_df.iloc[0]['outcome_live'], 'STOP_HIT')
            self.assertEqual(counts['fires'], 1)


if __name__ == '__main__':
    unittest.main()
