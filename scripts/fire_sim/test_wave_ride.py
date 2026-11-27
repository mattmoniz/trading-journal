#!/usr/bin/env python3
"""Unit tests for J148 Wave Ride (run BEFORE outcomes).

Covers:
  1. Flag causality: uses ONLY bars <= floor(t) - 1 min (cv-118 poison test).
  2. ADR20 causality: strictly prior sessions only (today's range poisoned).
  3. Override never acts before t1 (stop unchanged before t1; stop hit before t1 == baseline).
  4. Lock never loosens (cv-035 monotonic ratchet).
  5. cv-030 gap fill past lock fills at next tick - slip, not theoretical lock price.
  6. Parity with baseline when override is off (post_t1_override=False == BASELINE).
  7. T1-floor variant snaps stop to t1 at t1 touch and trails from there.
"""
import os
import sys
import unittest

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (HERE, os.path.join(ROOT, 'scripts', 'msm')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import fills as FILLS  # noqa: E402
import flip_stale_engine as FSE  # noqa: E402
import profit_capture as PC  # noqa: E402
import wave_ride as WR  # noqa: E402


class TestWaveRide(unittest.TestCase):
    def test_flag_uses_only_bars_le_floor_t_minus_1min_cv118(self):
        # 18:00 open = 20000.0; ADR20 = 100.0 -> q=0.75 needs +75 pts (>= 20075).
        # Bar 10:00 has close=20020 (flag OFF). Bar 10:01 has close=20150 (would turn flag ON!).
        # At t = 10:01:30, floor(t) - 1m = 10:00 -> MUST only see 10:00 bar -> flag MUST be 0!
        # At t = 10:02:00, floor(t) - 1m = 10:01 -> sees 10:01 bar -> flag MUST be +1!
        bars = pd.DataFrame([
            {'ts': '2026-10-13 18:00:00', 'open': 20000.0, 'high': 20005.0, 'low': 19995.0, 'close': 20000.0},
            {'ts': '2026-10-14 09:30:00', 'open': 20010.0, 'high': 20025.0, 'low': 20005.0, 'close': 20015.0},
            {'ts': '2026-10-14 10:00:00', 'open': 20015.0, 'high': 20025.0, 'low': 20010.0, 'close': 20020.0},
            {'ts': '2026-10-14 10:01:00', 'open': 20020.0, 'high': 20160.0, 'low': 20020.0, 'close': 20150.0},
        ])
        bar_idx = FSE.build_bar_index(bars)
        anchors = {'2026-10-14': {
            'glx_open': 20000.0,
            'glx_open_ts_ns': int(pd.Timestamp('2026-10-13 18:00:00').value),
            'rth_open': 20010.0,
            'rth_open_ts_ns': int(pd.Timestamp('2026-10-14 09:30:00').value),
        }}
        adr_map = {'2026-10-14': 100.0}
        sorted_adr = ['2026-10-14']

        t_before = int(pd.Timestamp('2026-10-14 10:01:30').value)
        wd_before, _, _, _ = WR.eval_wave_flag_at_time(bar_idx, anchors, adr_map, sorted_adr, '2026-10-14', t_before, 0.75)
        self.assertEqual(wd_before, 0)

        t_after = int(pd.Timestamp('2026-10-14 10:02:00').value)
        wd_after, _, _, _ = WR.eval_wave_flag_at_time(bar_idx, anchors, adr_map, sorted_adr, '2026-10-14', t_after, 0.75)
        self.assertEqual(wd_after, 1)

    def test_adr20_strictly_prior_sessions(self):
        # Day 1 has RTH range 100; Day 2 has poisoned RTH range 10000.
        # ADR20(Day 2) MUST be 100 (strictly prior), NOT contaminated by Day 2's 10000 range.
        bars = pd.DataFrame([
            {'ts': pd.Timestamp('2026-10-13 09:30:00'), 'open': 20000.0, 'high': 20050.0, 'low': 19950.0, 'close': 20000.0},
            {'ts': pd.Timestamp('2026-10-14 09:30:00'), 'open': 20000.0, 'high': 25000.0, 'low': 15000.0, 'close': 20000.0},
        ])
        adr_map = PC.compute_causal_adr20_map(bars)
        self.assertTrue(np.isnan(adr_map['2026-10-13']))
        self.assertAlmostEqual(adr_map['2026-10-14'], 100.0)

    def test_override_never_acts_before_t1(self):
        # Long entry 100, stop 80, t1 140.
        # Price goes up to 135 (+35, < t1 140) across a 1-min checkpoint at 60s, then drops to 79 at 120s.
        # Because t1 was never reached, override must NEVER arm; trade must STOP_HIT identically to BASELINE.
        sec = np.array([1.0, 50.0, 60.0, 90.0, 120.0])
        px = np.array([100.0, 135.0, 135.0, 110.0, 79.0])
        band = FILLS.live_band(0.0)
        rb = PC.simulate_timed_profit_lock(sec, px, 0.0, 300.0, 1, -1e9, 1e9, 80.0, band, rth=True, t1=140.0, mode='BASELINE')
        rw = PC.simulate_timed_profit_lock(
            sec, px, 0.0, 300.0, 1, -1e9, 1e9, 80.0, band,
            rth=True, t1=140.0, mode='TRAIL_LOCK', lock_frac=0.75, post_t1_override=True,
        )
        self.assertEqual(rb['outcome'], 'STOP_HIT')
        self.assertEqual(rw['outcome'], 'STOP_HIT')
        self.assertFalse(rw['t1_reached'])
        self.assertFalse(rw['lock_armed'])
        self.assertAlmostEqual(rb['dollars'], rw['dollars'])

    def test_lock_never_loosens_cv035(self):
        # Long entry 100, stop 80, t1 120.
        # t=10s: price=120+thr -> t1 reached -> peak=20, lock_stop = 100 + 0.5*20 = 110.
        # t=60s: price=140 -> peak=40, lock_stop = 100 + 0.5*40 = 120.
        # t=120s: price=126 -> peak stays 40, lock_stop must STAY 120 (not drop to 113).
        # t=150s: price=118 (< 120) -> must LOCK_STOP_HIT at 118!
        band = FILLS.live_band(0.0)
        thr = band.through_ticks * FILLS.TICK
        sec = np.array([1.0, 10.0, 60.0, 120.0, 150.0, 200.0])
        px = np.array([100.0, 120.0 + thr, 140.0, 126.0, 118.0, 150.0])
        rw = PC.simulate_timed_profit_lock(
            sec, px, 0.0, 300.0, 1, -1e9, 1e9, 80.0, band,
            rth=True, t1=120.0, mode='TRAIL_LOCK', lock_frac=0.50, post_t1_override=True,
        )
        self.assertEqual(rw['outcome'], 'LOCK_STOP_HIT')
        self.assertAlmostEqual(rw['t_exit'], 150.0)
        self.assertTrue(rw['t1_reached'])

    def test_gap_past_lock_fills_at_next_tick_cv030(self):
        band = FILLS.live_band(0.0)
        thr = band.through_ticks * FILLS.TICK
        slip = band.slip(True)
        sec = np.array([1.0, 10.0, 60.0, 61.0, 120.0])
        px = np.array([100.0, 120.0 + thr, 140.0, 105.0, 130.0])
        rw = PC.simulate_timed_profit_lock(
            sec, px, 0.0, 300.0, 1, -1e9, 1e9, 80.0, band,
            rth=True, t1=120.0, mode='TRAIL_LOCK', lock_frac=0.50, post_t1_override=True,
        )
        self.assertEqual(rw['outcome'], 'LOCK_STOP_HIT')
        self.assertAlmostEqual(rw['t_exit'], 61.0)
        self.assertAlmostEqual(rw['exit'], 105.0 - slip)

    def test_parity_with_baseline_when_override_off(self):
        band = FILLS.live_band(0.0)
        thr = band.through_ticks * FILLS.TICK
        sec = np.array([1.0, 10.0, 60.0, 120.0])
        px = np.array([100.0, 120.0 + thr, 140.0, 105.0])
        rb = PC.simulate_timed_profit_lock(sec, px, 0.0, 300.0, 1, -1e9, 1e9, 80.0, band, rth=True, t1=120.0, mode='BASELINE')
        roff = PC.simulate_timed_profit_lock(
            sec, px, 0.0, 300.0, 1, -1e9, 1e9, 80.0, band,
            rth=True, t1=120.0, mode='TRAIL_LOCK', lock_frac=0.50, post_t1_override=False,
        )
        self.assertEqual(rb['outcome'], 'TARGET_HIT')
        self.assertEqual(roff['outcome'], 'TARGET_HIT')
        self.assertAlmostEqual(rb['dollars'], roff['dollars'])

    def test_t1_floor_snaps_stop_to_t1_and_trails(self):
        band = FILLS.live_band(0.0)
        thr = band.through_ticks * FILLS.TICK
        sec = np.array([1.0, 10.0, 20.0, 60.0])
        # At t=10s t1=120 is reached; at t=20s price dips to 119 (< t1=120) -> must exit at 119!
        px = np.array([100.0, 120.0 + thr, 119.0, 150.0])
        rw = PC.simulate_timed_profit_lock(
            sec, px, 0.0, 300.0, 1, -1e9, 1e9, 80.0, band,
            rth=True, t1=120.0, mode='TRAIL_LOCK', lock_frac=0.75, post_t1_override=True, t1_floor=True,
        )
        self.assertEqual(rw['outcome'], 'LOCK_STOP_HIT')
        self.assertAlmostEqual(rw['t_exit'], 20.0)


if __name__ == '__main__':
    unittest.main()
