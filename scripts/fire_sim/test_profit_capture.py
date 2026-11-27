#!/usr/bin/env python3
"""Unit tests for scripts/fire_sim/profit_capture.py (run BEFORE outcomes).

Covers:
  1. Causal trigger (only strictly prior sessions used for P75 daily peak).
  2. Slow-day flags strictly prior-close (v2 VIX1D/VIX alignment + marketCalendar).
  3. Lock stop never loosens (cv-035 floor-preserving ratchet).
  4. Gap past the lock fills at next bar open / first tick after checkpoint (cv-030).
  5. Entry parity (_resolve_entry identical between BASELINE and TRAIL_LOCK).
  6. AMT_TELL exempt from slow-day day lock (still subject to DLL_1K).
  7. Poison test (future bar/tick shifted -> zero decision changes before that bar).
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
import profit_capture as PC  # noqa: E402


class TestProfitCapture(unittest.TestCase):
    def test_causal_trigger_only_prior_sessions(self):
        days = [f'2026-01-{i:02d}' for i in range(1, 30)]
        peaks = {d: 100.0 for d in days}
        for d in days[18:24]:
            peaks[d] = 200.0
        # Poison day 25 (index 24) with a huge peak; days <= 25 must NOT see it
        peaks[days[24]] = 5000.0
        t1 = PC.compute_causal_peak_thresholds(days, peaks, min_history=20, window=60)
        self.assertIsNone(t1[days[19]]['p75'])  # only 19 prior days
        self.assertLess(t1[days[24]]['p75'], 200.0)       # day 25 unaffected by its own peak
        self.assertAlmostEqual(t1[days[25]]['p75'], 200.0) # day 26 sees day 25's peak pushing p75 to 200.0

    def test_slow_day_market_calendar_export(self):
        slow_b, details = PC.load_market_calendar_slow_b('2026-07-01', '2026-11-26')
        # 2026-09-07 is Labor Day -> 2026-09-04 (Fri before) and 2026-09-08 (Tue after)
        self.assertIn('2026-09-04', slow_b)
        self.assertIn('2026-09-08', slow_b)
        # 2026-11-26 is Thanksgiving -> 2026-11-25 (Wed before)
        self.assertIn('2026-11-25', slow_b)
        # Normal day not in slow_b
        self.assertNotIn('2026-10-14', slow_b)

    def test_lock_stop_never_loosens_cv035(self):
        # Long entry at 100.0, stop at 80.0 (risk=20).
        # At t=60s: price=130 (+30 -> peak=30 >= trigger 20) -> lock_stop = 100 + 0.5*30 = 115.
        # At t=120s: price=122 (+22 < peak 30) -> lock_stop must STAY 115 (not drop to 111).
        # At t=130s: price=116 (> 111, > 115) -> still open.
        # At t=140s: price=114 (< 115) -> must stop out at 114 (LOCK_STOP_HIT), NOT stay open!
        sec = np.array([1.0, 10.0, 60.0, 120.0, 130.0, 140.0, 180.0])
        px = np.array([100.0, 100.0, 130.0, 122.0, 116.0, 114.0, 150.0])
        band = FILLS.live_band(0.0)
        res = PC.simulate_timed_profit_lock(
            sec, px, 0.0, 300.0, 1, -1e9, 1e9, 80.0, band,
            rth=True, trigger_pts=20.0, lock_frac=0.50, mode='TRAIL_LOCK',
        )
        self.assertEqual(res['outcome'], 'LOCK_STOP_HIT')
        self.assertAlmostEqual(res['t_exit'], 140.0)
        self.assertTrue(res['triggered'])

    def test_gap_past_lock_fills_at_next_bar_open_cv030(self):
        # Long entry at 100.0, stop=80.0, trigger=20.0, f=0.50.
        # At t=60s: price=140 (+40) -> lock_stop = 120.
        # Next tick at t=61s gaps straight to 105 (< 120) -> must fill at 105 - slip, NOT 120!
        sec = np.array([1.0, 60.0, 61.0, 120.0])
        px = np.array([100.0, 140.0, 105.0, 130.0])
        band = FILLS.live_band(0.0)
        slip = band.slip(True)
        res = PC.simulate_timed_profit_lock(
            sec, px, 0.0, 300.0, 1, -1e9, 1e9, 80.0, band,
            rth=True, trigger_pts=20.0, lock_frac=0.50, mode='TRAIL_LOCK',
        )
        self.assertEqual(res['outcome'], 'LOCK_STOP_HIT')
        self.assertAlmostEqual(res['t_exit'], 61.0)
        self.assertAlmostEqual(res['exit'], 105.0 - slip)

    def test_entry_parity_baseline_vs_lock(self):
        sec = np.array([1.0, 5.0, 60.0, 120.0, 180.0])
        px = np.array([100.0, 99.5, 125.0, 110.0, 105.0])
        band = FILLS.live_band(0.0)
        r0 = PC.simulate_timed_profit_lock(sec, px, 0.0, 300.0, 1, 99.0, 101.0, 80.0, band, rth=True, mode='BASELINE')
        r1 = PC.simulate_timed_profit_lock(sec, px, 0.0, 300.0, 1, 99.0, 101.0, 80.0, band, rth=True, trigger_pts=20.0, lock_frac=0.5, mode='TRAIL_LOCK')
        self.assertAlmostEqual(r0['entry'], r1['entry'])
        self.assertAlmostEqual(r0['t_entry'], r1['t_entry'])
        self.assertEqual(r0['fill_mode'], r1['fill_mode'])

    def test_amt_tell_exempt_from_slow_day_lock(self):
        # Synthetic 2-trade slow day: trade 0 wins +500 (>= thr 300 -> locks day),
        # trade 1 is AMT_TELL_LONG (must still be taken!), trade 2 is normal setup (must be blocked by SLOW_DAY_LOCK).
        d = '2026-09-04'
        fires = pd.DataFrame([
            {
                'id': 1, 'eff_session_date': d, 'session_date': d, 'session': 'RTH', 'sess': 'RTH',
                'setup_type': 'POC_ROTATION_JOIN_LONG', 'switching_family': 'POC', 'unit_dir': 'POC|LONG|RTH',
                'is_long': 1, 'fired_at': f'{d} 09:35:00-04:00', 'fired_ts': pd.Timestamp(f'{d} 09:35:00-04:00'),
                'expires_at': f'{d} 11:00:00-04:00', 'exit_abs': pd.Timestamp(f'{d} 09:45:00-04:00'),
                'filled_LIVE': True, 't_entry_LIVE': 56100.0, 't_exit_LIVE': 56700.0,
                'entry_LIVE': 20000.0, 'entry_zone_low': 19995.0, 'entry_zone_high': 20005.0,
                'stop_level': 19980.0, 't1_level': 20250.0, 'delay_s_LIVE': 15.0,
                'sim_exit_model': 'TIMED_STOP_EXPIRY', 'dollars_LIVE': 500.0, 'y': 500.0,
                'outcome_LIVE': 'TIME_EXPIRED', 'bet_class': 'CONTINUATION',
            },
            {
                'id': 2, 'eff_session_date': d, 'session_date': d, 'session': 'RTH', 'sess': 'RTH',
                'setup_type': 'AMT_TELL_LONG', 'switching_family': 'AMT_TELL', 'unit_dir': 'AMT_TELL|LONG|RTH',
                'is_long': 1, 'fired_at': f'{d} 10:00:00-04:00', 'fired_ts': pd.Timestamp(f'{d} 10:00:00-04:00'),
                'expires_at': f'{d} 11:00:00-04:00', 'exit_abs': pd.Timestamp(f'{d} 10:15:00-04:00'),
                'filled_LIVE': True, 't_entry_LIVE': 57600.0, 't_exit_LIVE': 58500.0,
                'entry_LIVE': 20050.0, 'entry_zone_low': 20045.0, 'entry_zone_high': 20055.0,
                'stop_level': 20030.0, 't1_level': 20100.0, 'delay_s_LIVE': 15.0,
                'sim_exit_model': 'STOP_TARGET_EXPIRY', 'dollars_LIVE': 100.0, 'y': 100.0,
                'outcome_LIVE': 'TARGET_HIT', 'bet_class': 'CONTINUATION',
            },
            {
                'id': 3, 'eff_session_date': d, 'session_date': d, 'session': 'RTH', 'sess': 'RTH',
                'setup_type': 'POC_ROTATION_JOIN_SHORT', 'switching_family': 'POC', 'unit_dir': 'POC|SHORT|RTH',
                'is_long': 0, 'fired_at': f'{d} 10:05:00-04:00', 'fired_ts': pd.Timestamp(f'{d} 10:05:00-04:00'),
                'expires_at': f'{d} 11:00:00-04:00', 'exit_abs': pd.Timestamp(f'{d} 10:20:00-04:00'),
                'filled_LIVE': True, 't_entry_LIVE': 57900.0, 't_exit_LIVE': 58800.0,
                'entry_LIVE': 20060.0, 'entry_zone_low': 20055.0, 'entry_zone_high': 20065.0,
                'stop_level': 20080.0, 't1_level': 20000.0, 'delay_s_LIVE': 15.0,
                'sim_exit_model': 'TIMED_STOP_EXPIRY', 'dollars_LIVE': -200.0, 'y': -200.0,
                'outcome_LIVE': 'STOP_HIT', 'bet_class': 'CONTINUATION',
            },
        ])
        # Mock unit_stats & blind_mask & sig_class_map
        us = {('POC|LONG|RTH', d): {'tier': 1, 'p95_loss': 100.0}, ('POC|SHORT|RTH', d): {'tier': 1, 'p95_loss': 100.0}}
        bm = np.zeros(3, dtype=bool)
        scm = {1: 'NEUTRAL', 2: 'NEUTRAL', 3: 'NEUTRAL'}
        thresh = {d: {'p75': 300.0}}
        # Pass empty tick_cache loader so no disk read is needed
        tc = PC.FSE.TickSessionCache(loader_fn=lambda _: None)
        recs = PC.FSE.prepare_fire_records(fires, tc)
        res = PC.simulate_part_a_book(
            fires, [d], us, bm, scm, {d}, thresh, quant='p75', arm='STOP_NEW_ONLY',
            tick_cache=tc, records=recs,
        )
        self.assertTrue(res['taken'][0])
        self.assertTrue(res['taken'][1])
        self.assertEqual(res['reasons'][1], 'EXEMPT_FROZEN')
        self.assertFalse(res['taken'][2])
        self.assertEqual(res['reasons'][2], 'SLOW_DAY_LOCK')

    def test_poison_future_bar_shifted_no_decision_change(self):
        # Shifting ticks AFTER t_exit_1 (e.g. t >= 150s) must NOT change entry, t_trigger, or exit at t=140s.
        sec = np.array([1.0, 60.0, 120.0, 140.0, 180.0, 240.0])
        px_a = np.array([100.0, 130.0, 122.0, 114.0, 150.0, 160.0])
        px_b = np.array([100.0, 130.0, 122.0, 114.0, 9999.0, 1.0])
        band = FILLS.live_band(0.0)
        ra = PC.simulate_timed_profit_lock(sec, px_a, 0.0, 300.0, 1, -1e9, 1e9, 80.0, band, rth=True, trigger_pts=20.0, lock_frac=0.5, mode='TRAIL_LOCK')
        rb = PC.simulate_timed_profit_lock(sec, px_b, 0.0, 300.0, 1, -1e9, 1e9, 80.0, band, rth=True, trigger_pts=20.0, lock_frac=0.5, mode='TRAIL_LOCK')
        self.assertAlmostEqual(ra['entry'], rb['entry'])
        self.assertAlmostEqual(ra['t_trigger'], rb['t_trigger'])
        self.assertAlmostEqual(ra['t_exit'], rb['t_exit'])
        self.assertAlmostEqual(ra['dollars'], rb['dollars'])

    def test_delayed_trail_never_moves_stop_during_30m_delay(self):
        # Long entry 100.0, stop 80.0, trigger 20.0, f=0.50, delay=1800s.
        # At t=60s: px=130 (+30 >= 20 -> t_trigger=60s; immediate lock would be 115).
        # At t=600s (inside 30m delay): px=110 (< 115, > 80) -> must NOT stop out!
        # At t=1860s (t_trigger + 1800s): px=140 (peak=40) -> lock arms at 120.
        # At t=1900s: px=119 (< 120) -> LOCK_STOP_HIT at 1900s.
        sec = np.array([1.0, 60.0, 600.0, 1860.0, 1900.0, 2000.0])
        px = np.array([100.0, 130.0, 110.0, 140.0, 119.0, 160.0])
        band = FILLS.live_band(0.0)
        res = PC.simulate_timed_profit_lock(
            sec, px, 0.0, 3000.0, 1, -1e9, 1e9, 80.0, band,
            rth=True, trigger_pts=20.0, lock_frac=0.50, mode='DELAYED_TRAIL', delay_s=1800.0,
        )
        self.assertEqual(res['outcome'], 'LOCK_STOP_HIT')
        self.assertAlmostEqual(res['t_trigger'], 60.0)
        self.assertAlmostEqual(res['t_exit'], 1900.0)
        self.assertTrue(res['lock_armed'])

    def test_delayed_trail_s2_breakeven_floor_during_delay(self):
        # Same setup, dips to 100.5 (< entry + 1.0 = 101.0) at t=600s during 30m delay.
        # Primary DELAYED_TRAIL survives; s2 (be_floor_during_delay=True) stops out at t=600s.
        sec = np.array([1.0, 60.0, 600.0, 1860.0, 2000.0])
        px = np.array([100.0, 130.0, 100.5, 140.0, 150.0])
        band = FILLS.live_band(0.0)
        r_pri = PC.simulate_timed_profit_lock(
            sec, px, 0.0, 3000.0, 1, -1e9, 1e9, 80.0, band,
            rth=True, trigger_pts=20.0, lock_frac=0.50, mode='DELAYED_TRAIL', delay_s=1800.0,
            be_floor_during_delay=False,
        )
        r_s2 = PC.simulate_timed_profit_lock(
            sec, px, 0.0, 3000.0, 1, -1e9, 1e9, 80.0, band,
            rth=True, trigger_pts=20.0, lock_frac=0.50, mode='DELAYED_TRAIL', delay_s=1800.0,
            be_floor_during_delay=True,
        )
        self.assertEqual(r_pri['outcome'], 'TIME_EXPIRED')
        self.assertEqual(r_s2['outcome'], 'LOCK_STOP_HIT')
        self.assertAlmostEqual(r_s2['t_exit'], 600.0)
        self.assertFalse(r_s2['lock_armed'])

    def test_delayed_trail_lock_never_loosens_cv035(self):
        # At t=60s: px=130 -> trigger. At t=1860s: px=140 -> lock arms at 120.
        # At t=1920s: px=125 (< peak 40) -> lock stays 120. At t=1950s: px=119 -> LOCK_STOP_HIT.
        sec = np.array([1.0, 60.0, 1860.0, 1920.0, 1950.0, 2000.0])
        px = np.array([100.0, 130.0, 140.0, 125.0, 119.0, 150.0])
        band = FILLS.live_band(0.0)
        res = PC.simulate_timed_profit_lock(
            sec, px, 0.0, 3000.0, 1, -1e9, 1e9, 80.0, band,
            rth=True, trigger_pts=20.0, lock_frac=0.50, mode='DELAYED_TRAIL', delay_s=1800.0,
        )
        self.assertEqual(res['outcome'], 'LOCK_STOP_HIT')
        self.assertAlmostEqual(res['t_exit'], 1950.0)

    def test_delayed_trail_gap_past_lock_fills_next_tick_cv030(self):
        # At t=60s: px=130 -> trigger. At t=1860s: px=140 -> lock arms at 120.
        # At t=1861s: gaps to 105 (< 120) -> fills at 105 - slip!
        sec = np.array([1.0, 60.0, 1860.0, 1861.0, 2000.0])
        px = np.array([100.0, 130.0, 140.0, 105.0, 130.0])
        band = FILLS.live_band(0.0)
        slip = band.slip(True)
        res = PC.simulate_timed_profit_lock(
            sec, px, 0.0, 3000.0, 1, -1e9, 1e9, 80.0, band,
            rth=True, trigger_pts=20.0, lock_frac=0.50, mode='DELAYED_TRAIL', delay_s=1800.0,
        )
        self.assertEqual(res['outcome'], 'LOCK_STOP_HIT')
        self.assertAlmostEqual(res['t_exit'], 1861.0)
        self.assertAlmostEqual(res['exit'], 105.0 - slip)

    def test_delayed_trail_fixed_target_exits_at_t1_if_hit_first(self):
        # Fixed target t1=135.0. Trigger=20.0 hit at t=60s (px=130).
        # At t=120s (inside 30m delay): px=136 (>= t1 + thr) -> must exit at TARGET_HIT (135.0)!
        sec = np.array([1.0, 60.0, 120.0, 1860.0, 2000.0])
        px = np.array([100.0, 130.0, 136.0, 150.0, 160.0])
        band = FILLS.live_band(0.0)
        res = PC.simulate_timed_profit_lock(
            sec, px, 0.0, 3000.0, 1, -1e9, 1e9, 80.0, band,
            rth=True, trigger_pts=20.0, lock_frac=0.50, mode='DELAYED_TRAIL', delay_s=1800.0, t1=135.0,
        )
        self.assertEqual(res['outcome'], 'TARGET_HIT')
        self.assertAlmostEqual(res['t_exit'], 120.0)
        self.assertAlmostEqual(res['exit'], 135.0)

    def test_delayed_trail_poison_future_bar_and_entry_parity(self):
        sec = np.array([1.0, 5.0, 60.0, 1860.0, 1900.0, 2000.0])
        px_a = np.array([100.0, 99.5, 130.0, 140.0, 119.0, 160.0])
        px_b = np.array([100.0, 99.5, 130.0, 140.0, 119.0, 9999.0])
        band = FILLS.live_band(0.0)
        r0 = PC.simulate_timed_profit_lock(sec, px_a, 0.0, 3000.0, 1, 99.0, 101.0, 80.0, band, rth=True, mode='BASELINE')
        r1 = PC.simulate_timed_profit_lock(sec, px_a, 0.0, 3000.0, 1, 99.0, 101.0, 80.0, band, rth=True, trigger_pts=20.0, lock_frac=0.5, mode='TRAIL_LOCK')
        ra = PC.simulate_timed_profit_lock(sec, px_a, 0.0, 3000.0, 1, 99.0, 101.0, 80.0, band, rth=True, trigger_pts=20.0, lock_frac=0.5, mode='DELAYED_TRAIL', delay_s=1800.0)
        rb = PC.simulate_timed_profit_lock(sec, px_b, 0.0, 3000.0, 1, 99.0, 101.0, 80.0, band, rth=True, trigger_pts=20.0, lock_frac=0.5, mode='DELAYED_TRAIL', delay_s=1800.0)
        rs2 = PC.simulate_timed_profit_lock(sec, px_a, 0.0, 3000.0, 1, 99.0, 101.0, 80.0, band, rth=True, trigger_pts=20.0, lock_frac=0.5, mode='DELAYED_TRAIL', delay_s=1800.0, be_floor_during_delay=True)
        for r in (r1, ra, rb, rs2):
            self.assertAlmostEqual(r0['entry'], r['entry'])
            self.assertAlmostEqual(r0['t_entry'], r['t_entry'])
        self.assertAlmostEqual(ra['t_trigger'], rb['t_trigger'])
        self.assertAlmostEqual(ra['t_exit'], rb['t_exit'])
        self.assertAlmostEqual(ra['dollars'], rb['dollars'])

    def test_sigma_delayed_arming_never_earlier_than_sigma_condition(self):
        # Long entry 100.0, stop 80.0, trigger 20.0, f=0.50, d_pts=10.0, sigma_m=0.50 (needs S >= 5.0 pts).
        # t=60s: px=130 -> triggers (S=0.0, prev_close=130).
        # t=120s: px=127 -> |127-130|=3.0 -> S=3.0, sigma=0.30 < 0.50 -> NOT armed yet!
        # t=150s: px=105 (< 115 immediate lock, > 80 stop) -> must NOT stop out because not armed yet!
        # t=180s: px=130 -> |130-127|=3.0 -> S=6.0, sigma=0.60 >= 0.50 -> ARMS at t=180s (peak=30, lock=115)!
        # t=200s: px=114 (< 115) -> LOCK_STOP_HIT at t=200s.
        sec = np.array([1.0, 60.0, 120.0, 150.0, 180.0, 200.0, 240.0])
        px = np.array([100.0, 130.0, 127.0, 105.0, 130.0, 114.0, 150.0])
        band = FILLS.live_band(0.0)
        res = PC.simulate_timed_profit_lock(
            sec, px, 0.0, 300.0, 1, -1e9, 1e9, 80.0, band,
            rth=True, trigger_pts=20.0, lock_frac=0.50, mode='SIGMA_DELAYED_TRAIL',
            sigma_m=0.50, d_pts=10.0,
        )
        self.assertEqual(res['outcome'], 'LOCK_STOP_HIT')
        self.assertAlmostEqual(res['t_trigger'], 60.0)
        self.assertAlmostEqual(res['t_arm'], 180.0)
        self.assertAlmostEqual(res['t_exit'], 200.0)
        self.assertTrue(res['lock_armed'])

    def test_sigma_delayed_lock_never_loosens_cv035(self):
        # t=60s: px=130 (trigger, peak=30). t=120s: px=135 (S=5 >= 0.5*10 -> arms at 120s, peak=35, lock=117.5).
        # t=180s: px=125 (< peak 35 -> lock stays 117.5, does NOT loosen to 112.5).
        # t=200s: px=116 (< 117.5, > 112.5) -> LOCK_STOP_HIT at 200s.
        sec = np.array([1.0, 60.0, 120.0, 180.0, 200.0, 240.0])
        px = np.array([100.0, 130.0, 135.0, 125.0, 116.0, 150.0])
        band = FILLS.live_band(0.0)
        res = PC.simulate_timed_profit_lock(
            sec, px, 0.0, 300.0, 1, -1e9, 1e9, 80.0, band,
            rth=True, trigger_pts=20.0, lock_frac=0.50, mode='SIGMA_DELAYED_TRAIL',
            sigma_m=0.50, d_pts=10.0,
        )
        self.assertEqual(res['outcome'], 'LOCK_STOP_HIT')
        self.assertAlmostEqual(res['t_arm'], 120.0)
        self.assertAlmostEqual(res['t_exit'], 200.0)

    def test_sigma_delayed_poison_future_bar(self):
        # Shifting ticks AFTER exit at t=200s must not change t_trigger, t_arm, t_exit, or dollars.
        sec = np.array([1.0, 60.0, 120.0, 180.0, 200.0, 240.0, 300.0])
        px_a = np.array([100.0, 130.0, 127.0, 130.0, 114.0, 150.0, 160.0])
        px_b = np.array([100.0, 130.0, 127.0, 130.0, 114.0, 9999.0, 1.0])
        band = FILLS.live_band(0.0)
        ra = PC.simulate_timed_profit_lock(
            sec, px_a, 0.0, 360.0, 1, -1e9, 1e9, 80.0, band,
            rth=True, trigger_pts=20.0, lock_frac=0.50, mode='SIGMA_DELAYED_TRAIL',
            sigma_m=0.50, d_pts=10.0,
        )
        rb = PC.simulate_timed_profit_lock(
            sec, px_b, 0.0, 360.0, 1, -1e9, 1e9, 80.0, band,
            rth=True, trigger_pts=20.0, lock_frac=0.50, mode='SIGMA_DELAYED_TRAIL',
            sigma_m=0.50, d_pts=10.0,
        )
        self.assertAlmostEqual(ra['t_trigger'], rb['t_trigger'])
        self.assertAlmostEqual(ra['t_arm'], rb['t_arm'])
        self.assertAlmostEqual(ra['t_exit'], rb['t_exit'])
        self.assertAlmostEqual(ra['dollars'], rb['dollars'])

    def test_sigma_delayed_m0_parity_with_immediate_trail(self):
        sec = np.array([1.0, 5.0, 60.0, 120.0, 140.0, 180.0])
        px = np.array([100.0, 99.5, 130.0, 122.0, 114.0, 150.0])
        band = FILLS.live_band(0.0)
        r_imm = PC.simulate_timed_profit_lock(
            sec, px, 0.0, 300.0, 1, 99.0, 101.0, 80.0, band,
            rth=True, trigger_pts=20.0, lock_frac=0.50, mode='TRAIL_LOCK',
        )
        r_m0 = PC.simulate_timed_profit_lock(
            sec, px, 0.0, 300.0, 1, 99.0, 101.0, 80.0, band,
            rth=True, trigger_pts=20.0, lock_frac=0.50, mode='SIGMA_DELAYED_TRAIL',
            sigma_m=0.0, d_pts=10.0,
        )
        self.assertEqual(r_imm['outcome'], r_m0['outcome'])
        self.assertAlmostEqual(r_imm['entry'], r_m0['entry'])
        self.assertAlmostEqual(r_imm['t_trigger'], r_m0['t_trigger'])
        self.assertAlmostEqual(r_imm['t_exit'], r_m0['t_exit'])
        self.assertAlmostEqual(r_imm['dollars'], r_m0['dollars'])

    def test_j142_hold_parity_vs_bar_hold_within_slippage(self):
        # Verify simulate_timed_profit_lock(BASELINE, t1=target) matches bar-hold P&L within 2*slip.
        sec = np.array([1.0, 60.0, 120.0, 180.0, 240.0])
        px = np.array([100.0, 105.0, 112.0, 108.0, 115.0])
        band = FILLS.live_band(0.0)
        slip = band.slip(True)
        # Case 1: TIME_EXPIRED
        r_time = PC.simulate_timed_profit_lock(
            sec, px, 0.0, 300.0, 1, -1e9, 1e9, 80.0, band, rth=True, mode='BASELINE', t1=150.0,
        )
        bar_hold_pnl = (115.0 - 100.0) * FILLS.DOLLARS_PER_POINT - FILLS.COMMISSION_RT
        self.assertEqual(r_time['outcome'], 'TIME_EXPIRED')
        self.assertLessEqual(abs(r_time['dollars'] - bar_hold_pnl), 2.0 * slip * FILLS.DOLLARS_PER_POINT + 1e-6)
        # Case 2: TARGET_HIT
        r_tgt = PC.simulate_timed_profit_lock(
            sec, px, 0.0, 300.0, 1, -1e9, 1e9, 80.0, band, rth=True, mode='BASELINE', t1=111.0,
        )
        bar_tgt_pnl = (111.0 - 100.0) * FILLS.DOLLARS_PER_POINT - FILLS.COMMISSION_RT
        self.assertEqual(r_tgt['outcome'], 'TARGET_HIT')
        self.assertLessEqual(abs(r_tgt['dollars'] - bar_tgt_pnl), slip * FILLS.DOLLARS_PER_POINT + 1e-6)

    def test_j142_trail_lock_with_t1_never_loosens_and_poison_safe(self):
        sec = np.array([1.0, 60.0, 120.0, 130.0, 140.0, 180.0])
        px_a = np.array([100.0, 130.0, 122.0, 116.0, 114.0, 160.0])
        px_b = np.array([100.0, 130.0, 122.0, 116.0, 114.0, 9999.0])
        band = FILLS.live_band(0.0)
        ra = PC.simulate_timed_profit_lock(
            sec, px_a, 0.0, 300.0, 1, -1e9, 1e9, 80.0, band,
            rth=True, trigger_pts=20.0, lock_frac=0.50, mode='TRAIL_LOCK', t1=150.0,
        )
        rb = PC.simulate_timed_profit_lock(
            sec, px_b, 0.0, 300.0, 1, -1e9, 1e9, 80.0, band,
            rth=True, trigger_pts=20.0, lock_frac=0.50, mode='TRAIL_LOCK', t1=150.0,
        )
        self.assertEqual(ra['outcome'], 'LOCK_STOP_HIT')
        self.assertAlmostEqual(ra['t_exit'], 140.0)
        self.assertAlmostEqual(ra['dollars'], rb['dollars'])
        self.assertAlmostEqual(ra['t_exit'], rb['t_exit'])

    def test_j142_sealed_window_rejected(self):
        with self.assertRaises(Exception):
            PC.assert_non_sealed_and_pre_forward(['2025-05-17'], label='test_sealed')
        with self.assertRaises(Exception):
            PC.assert_non_sealed_and_pre_forward(['2026-06-14'], label='test_sealed_end')
        with self.assertRaises(Exception):
            PC.assert_non_sealed_and_pre_forward(['2026-11-27'], label='test_forward')


if __name__ == '__main__':
    unittest.main(verbosity=2)
