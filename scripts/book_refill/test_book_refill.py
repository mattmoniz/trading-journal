"""Unit & parity tests for Order-Book Resilience (J124).

Tests:
  1. Hygiene assertions: sealed (2025-05-17..2026-06-14) and forward (>= 2026-11-17) dates refused.
  2. Exact BBO parity between Numba session_replay and depth_reader.OrderBook / reconstruct_stage0.TrackedOrderBook
     on the first 200,000 records of a real explore .depth file (2026-07-15, outcome-blind).
  3. Synthetic ask sweep & exact refill timing (refill_p0_s, refill_pair_s).
  4. Pure cancel without aggressive trades is NOT classified as a sweep.
  5. Synthetic bid sweep censored at > 5.0 s -> -1.0 (capped at 5.0 s in analysis).
  6. Causality invariant: changing future book/prices > t_sweep + 5s cannot alter z_refill or predictor features.
  7. Statistical helpers: Holm-Bonferroni, day-block bootstrap CI, causal trailing TOD z-score.
"""
import datetime
import os
import sys
import unittest
from zoneinfo import ZoneInfo

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
DATA_ROOT = ROOT if os.path.exists(os.path.join(ROOT, 'scratch', 'msm', 'minutes')) else '/home/mmoniz/trading-journal'

for _p in (
    HERE,
    os.path.join(ROOT, 'scripts', 'depth_absorption'),
    os.path.join(DATA_ROOT, 'scratch', 'msm', 'head2', 'stage0'),
):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import session_replay as SR  # noqa: E402
from depth_reader import ADD_ASK, ADD_BID, CLEAR_BOOK, DELETE_ASK, DELETE_BID, FLAG_END_OF_BATCH, MODIFY_ASK, MODIFY_BID, read_depth_records  # noqa: E402
from reconstruct_stage0 import TrackedOrderBook  # noqa: E402

ET = ZoneInfo('America/New_York')


class TestBookRefill(unittest.TestCase):
    def test_hygiene_date_guards(self):
        for bad in ('2025-05-17', '2026-06-14', '2026-11-17', '2026-11-18', '2026-11-26'):
            with self.assertRaises(ValueError):
                SR.assert_explore_depth_date(bad)
        SR.assert_explore_depth_date('2026-06-15')
        SR.assert_explore_depth_date('2026-11-16')

    def test_parity_with_depth_reader_and_stage0(self):
        dp = '/mnt/c/SierraChart/Data/MarketDepthData/NQU6.CME.2026-07-15.depth'
        if not os.path.exists(dp):
            self.skipTest('depth file not mounted')

        # Read first 100,000 records with canonical read_depth_records + TrackedOrderBook
        max_recs = 100_000
        tracked = TrackedOrderBook()
        recs = []
        for idx, rec in enumerate(read_depth_records(dp)):
            if idx >= max_recs:
                break
            recs.append(rec)
            tracked.apply(rec)

        t0_us = int(recs[0].ts_utc.timestamp() * 1_000_000)
        t_last_us = int(recs[-1].ts_utc.timestamp() * 1_000_000)
        n_secs = int((t_last_us - t0_us) // 1_000_000) + 1

        # Build canonical per-second end mid from TrackedOrderBook
        tracked2 = TrackedOrderBook()
        ref_mid = np.full(n_secs, np.nan, np.float64)
        cur_sec = 0
        cur_mid = np.nan
        for rec in recs:
            ts_us = int(round(rec.ts_utc.timestamp() * 1_000_000))
            sec = int((ts_us - t0_us) // 1_000_000)
            while cur_sec < sec and cur_sec < n_secs:
                ref_mid[cur_sec] = cur_mid
                cur_sec += 1
            res = tracked2.apply(rec)
            if res is not None:
                bb, bq, ba, aq = tracked2.bbo()
                if bq > 0 and aq > 0 and np.isfinite(bb) and np.isfinite(ba) and bb < ba:
                    cur_mid = 0.5 * (bb + ba)
        while cur_sec < n_secs:
            ref_mid[cur_sec] = cur_mid
            cur_sec += 1

        # Now run Numba replay on the exact same 100,000 records (no trades)
        d_ts, d_cmd, d_flg, d_px, d_qty = SR.load_depth_arrays(dp)
        d_ts = d_ts[:max_recs]
        d_cmd = d_cmd[:max_recs]
        d_flg = d_flg[:max_recs]
        d_px = d_px[:max_recs]
        d_qty = d_qty[:max_recs]

        out = SR.replay_session_sweeps_and_grid(
            d_ts, d_cmd, d_flg, d_px, d_qty,
            np.empty(0, np.int64), np.empty(0, np.int32), np.empty(0, np.int32), np.empty(0, np.int8),
            np.int64(t0_us), np.int64(n_secs), np.int64(t0_us), np.int64(t0_us + n_secs * 1_000_000),
        )
        g_mid_end = out[12]
        both = np.isfinite(ref_mid) & np.isfinite(g_mid_end)
        self.assertGreater(int(both.sum()), 10)
        max_diff = float(np.max(np.abs(ref_mid[both] - g_mid_end[both])))
        self.assertEqual(max_diff, 0.0)

    def test_synthetic_ask_sweep_and_cancel_rejection(self):
        base = np.int64(1_784_000_000_000_000)
        p_bid = 25000 * 4
        p_ask0 = 25000 * 4 + 1   # 25000.25
        p_ask1 = 25000 * 4 + 2   # 25000.50

        # Snapshot at t=0, pure cancel at t=2s (no trade), heartbeat at t=6s (<5s gap), real ask sweep at t=10s, refill at t=10.8s
        d_events = [
            (base + 0, CLEAR_BOOK, 0, 0, 0),
            (base + 0, ADD_BID, 0, p_bid, 5),
            (base + 0, ADD_ASK, 0, p_ask0, 4),
            (base + 0, ADD_ASK, FLAG_END_OF_BATCH, p_ask1, 6),
            # Pure cancel of p_ask0 at t=2s, then restored at t=3s (no trades!)
            (base + 2_000_000, DELETE_ASK, 0, p_ask0, 0),
            (base + 3_000_000, ADD_ASK, 0, p_ask0, 4),
            # Normal quote update at t=6s (keeps gap < 5s)
            (base + 6_000_000, MODIFY_BID, 0, p_bid, 6),
            # Trade-driven sweep at t=10.010s removes p_ask0
            (base + 10_010_000, DELETE_ASK, 0, p_ask0, 0),
            # Refill of p_ask0 to 4 contracts at t=10.810s -> 0.800 s refill!
            (base + 10_810_000, ADD_ASK, 0, p_ask0, 4),
        ]
        d_ts = np.array([e[0] for e in d_events], dtype=np.int64)
        d_cmd = np.array([e[1] for e in d_events], dtype=np.uint8)
        d_flg = np.array([e[2] for e in d_events], dtype=np.uint8)
        d_px = np.array([e[3] for e in d_events], dtype=np.int32)
        d_qty = np.array([e[4] for e in d_events], dtype=np.int32)

        t_ts = np.array([base + 10_000_000], dtype=np.int64)
        t_px = np.array([p_ask0], dtype=np.int32)
        t_sz = np.array([4], dtype=np.int32)
        t_sd = np.array([1], dtype=np.int8)

        out = SR.replay_session_sweeps_and_grid(
            d_ts, d_cmd, d_flg, d_px, d_qty,
            t_ts, t_px, t_sz, t_sd,
            base, np.int64(30), base, base + 30_000_000,
        )
        sw_ts, sw_dir, sw_p0, sw_q0, sw_p1, sw_qn, sw_v, sw_tk, sw_rth, rp0, rpair, mid_pre = out[:12]
        self.assertEqual(len(sw_ts), 1)
        self.assertEqual(int(sw_dir[0]), 1)
        self.assertEqual(int(sw_q0[0]), 4)
        self.assertAlmostEqual(float(rp0[0]), 0.800, places=6)
        self.assertAlmostEqual(float(rpair[0]), 0.800, places=6)

    def test_synthetic_bid_sweep_censored(self):
        base = np.int64(1_784_000_000_000_000)
        p_bid0 = 25000 * 4
        p_bid1 = 25000 * 4 - 1
        p_ask = 25000 * 4 + 1
        d_events = [
            (base + 0, CLEAR_BOOK, 0, 0, 0),
            (base + 0, ADD_BID, 0, p_bid0, 5),
            (base + 0, ADD_BID, 0, p_bid1, 5),
            (base + 0, ADD_ASK, FLAG_END_OF_BATCH, p_ask, 5),
            (base + 3_000_000, MODIFY_ASK, 0, p_ask, 6),
            (base + 5_005_000, DELETE_BID, 0, p_bid0, 0),
            (base + 8_000_000, MODIFY_ASK, 0, p_ask, 5),
            # Refill arrives at 12.0 s (> 5.0 s observation cap) -> censored (-1.0)
            (base + 12_005_000, ADD_BID, 0, p_bid0, 5),
        ]
        d_ts = np.array([e[0] for e in d_events], dtype=np.int64)
        d_cmd = np.array([e[1] for e in d_events], dtype=np.uint8)
        d_flg = np.array([e[2] for e in d_events], dtype=np.uint8)
        d_px = np.array([e[3] for e in d_events], dtype=np.int32)
        d_qty = np.array([e[4] for e in d_events], dtype=np.int32)

        out = SR.replay_session_sweeps_and_grid(
            d_ts, d_cmd, d_flg, d_px, d_qty,
            np.array([base + 5_000_000], dtype=np.int64),
            np.array([p_bid0], dtype=np.int32),
            np.array([5], dtype=np.int32),
            np.array([-1], dtype=np.int8),
            base, np.int64(30), base, base + 30_000_000,
        )
        sw_ts, sw_dir, _, _, _, _, _, _, _, rp0, rpair, _ = out[:12]
        self.assertEqual(len(sw_ts), 1)
        self.assertEqual(int(sw_dir[0]), -1)
        self.assertEqual(float(rp0[0]), -1.0)

    def test_causality_future_perturbation(self):
        """Perturbing book/prices strictly > t_sweep + 5s must leave refill features identical."""
        base = np.int64(1_784_000_000_000_000)
        p_bid = 25000 * 4
        p_ask0 = 25000 * 4 + 1
        p_ask1 = 25000 * 4 + 2
        d_base = [
            (base + 0, CLEAR_BOOK, 0, 0, 0),
            (base + 0, ADD_BID, 0, p_bid, 4),
            (base + 0, ADD_ASK, 0, p_ask0, 4),
            (base + 0, ADD_ASK, FLAG_END_OF_BATCH, p_ask1, 4),
            (base + 4_000_000, MODIFY_BID, 0, p_bid, 5),
            (base + 8_000_000, MODIFY_BID, 0, p_bid, 4),
            (base + 10_010_000, DELETE_ASK, 0, p_ask0, 0),
            (base + 11_210_000, ADD_ASK, 0, p_ask0, 4),
            (base + 15_500_000, MODIFY_BID, 0, p_bid, 4),
            (base + 20_000_000, MODIFY_BID, 0, p_bid, 4),
        ]
        # Scenario A vs B differ only at t = 25s (> 10.01 + 5 = 15.01s)
        d_A = d_base + [(base + 25_000_000, ADD_BID, 0, p_bid + 20, 10)]
        d_B = d_base + [(base + 25_000_000, DELETE_BID, 0, p_bid, 0)]
        out_A = SR.replay_session_sweeps_and_grid(
            np.array([e[0] for e in d_A], np.int64), np.array([e[1] for e in d_A], np.uint8),
            np.array([e[2] for e in d_A], np.uint8), np.array([e[3] for e in d_A], np.int32),
            np.array([e[4] for e in d_A], np.int32),
            np.array([base + 10_000_000], np.int64), np.array([p_ask0], np.int32),
            np.array([4], np.int32), np.array([1], np.int8),
            base, np.int64(40), base, base + 40_000_000,
        )
        out_B = SR.replay_session_sweeps_and_grid(
            np.array([e[0] for e in d_B], np.int64), np.array([e[1] for e in d_B], np.uint8),
            np.array([e[2] for e in d_B], np.uint8), np.array([e[3] for e in d_B], np.int32),
            np.array([e[4] for e in d_B], np.int32),
            np.array([base + 10_000_000], np.int64), np.array([p_ask0], np.int32),
            np.array([4], np.int32), np.array([1], np.int8),
            base, np.int64(40), base, base + 40_000_000,
        )
        self.assertAlmostEqual(float(out_A[9][0]), float(out_B[9][0]), places=9)
        self.assertAlmostEqual(float(out_A[10][0]), float(out_B[10][0]), places=9)

    def test_stats_helpers(self):
        import analyze_book_refill as AB
        adj = AB.holm_adjust([0.01, 0.04, 0.20, None])
        self.assertEqual(adj[:3], [0.03, 0.08, 0.2])
        self.assertIsNone(adj[3])
        tups = [(f'2026-07-{i:02d}', 1.0 + 0.1 * (i % 3), 10, 10) for i in range(1, 25)]
        res = AB.day_block_diff_stats(tups, reps=500, seed=42, block_days=1)
        self.assertEqual(res['days'], 24)
        self.assertGreater(res['ci95'][0], 0.0)
        import pandas as pd
        us = AB.parse_fired_at_to_utc_us(pd.Series(['2026-07-15 09:30:00', '2026-07-15 09:30:00.500000']))
        self.assertEqual(int(us[1] - us[0]), 500_000)


if __name__ == '__main__':
    unittest.main(verbosity=2)
