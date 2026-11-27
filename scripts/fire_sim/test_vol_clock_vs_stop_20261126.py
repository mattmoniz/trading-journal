#!/usr/bin/env python3
"""Unit & causality tests for J126 (Volatility Clock vs Stop: Replace or Widen)."""
import datetime as dt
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

import flip_stale_engine as FSE  # noqa: E402
import sigma_time_engine as STE  # noqa: E402
import store  # noqa: E402
import vol_clock_vs_stop_20261126 as VCS_RUN  # noqa: E402
import vol_clock_vs_stop_engine as VCS  # noqa: E402


def _build_ticks_from_minute_fn(day_str, px_by_min, start_min=595, end_min=640):
    open_us = store.session_open_utc_us(day_str)
    base_dt = dt.datetime.fromisoformat(day_str)
    secs, pxs, sizes = [], [], []
    for m in range(start_min, end_min + 1):
        hh, mm = divmod(m, 60)
        for s_off in (0, 15, 30, 45):
            t_dt = base_dt.replace(hour=hh, minute=mm, second=s_off, tzinfo=FSE.ET)
            sec = (t_dt.timestamp() * 1_000_000.0 - open_us) / 1e6
            secs.append(sec)
            pxs.append(float(px_by_min(m, s_off)))
            sizes.append(10.0)
    return {
        'sec': np.array(secs, dtype=float),
        'px': np.array(pxs, dtype=float),
        'size': np.array(sizes, dtype=float),
        'open_us': open_us,
        'sess_close_s': float((store.session_close_utc_us(day_str) - open_us) / 1e6),
    }


def _make_single_record(d='2026-08-14', f_hm='10:00:00', e_hm='10:30:00', epx=5000.0, stop=4990.0, tgt=5020.0):
    open_us = store.session_open_utc_us(d)
    t_ent_s = FSE.ts_ns_to_session_sec(pd.Timestamp(f'{d} {f_hm}').value, open_us)
    t_ex_s = FSE.ts_ns_to_session_sec(pd.Timestamp(f'{d} {e_hm}').value, open_us)
    df = pd.DataFrame([{
        'id': 1,
        'eff_session_date': d,
        'session_date': d,
        'trade_date': d,
        'fired_at': f'{d} {f_hm}',
        'expires_at': f'{d} {e_hm}',
        'fired_ts': pd.Timestamp(f'{d} {f_hm}'),
        'exit_abs': pd.Timestamp(f'{d} {e_hm}'),
        'session': 'RTH',
        'sess': 'RTH',
        'is_rth': True,
        'setup_type': 'PD_VAL_FADE_LONG',
        'bet_class': 'VALUE_FADE',
        'switching_family': 'LEVEL|VALUE_FADE',
        'style_group': 'FADE',
        'unit_dir': 'LEVEL|VALUE_FADE|LONG|RTH',
        'is_long': 1,
        'entry_zone_low': 4990.0,
        'entry_zone_high': 5010.0,
        'stop_level': float(stop),
        't1_level': float(tgt),
        'delay_s_LIVE': 0.0,
        'filled_LIVE': True,
        'entry_LIVE': float(epx),
        't_entry_LIVE': float(t_ent_s),
        't_exit_LIVE': float(t_ex_s),
        'mae_pts_LIVE': 0.0,
        'outcome_LIVE': 'TIME_EXPIRED',
        'y': 0.0,
        'dollars_LIVE': 0.0,
        'sim_exit_model': 'STOP_TARGET_EXPIRY',
    }])
    return df


class TestVolClockVsStop(unittest.TestCase):
    def test_no_stop_and_wider_stop_path(self):
        """1.0x and 1.5x stop out at 4985; 2.0x and NO_STOP survive to target 5020."""
        d = '2026-08-14'

        def px_fn(m, s):
            if m == 600:
                return 5000.0
            if 601 <= m <= 605:
                return 4985.0  # hits 1.0x (4990) & 1.5x (4985), stays above 2.0x (4980)
            if m >= 606:
                return 5025.0  # hits target 5020 (+0.25 through = 5020.25)
            return 5000.0

        tc = FSE.TickSessionCache(loader_fn=lambda day: _build_ticks_from_minute_fn(day, px_fn, 599, 635))
        df = _make_single_record(d=d, f_hm='10:00:00', e_hm='10:30:00', epx=5000.25, stop=4990.0, tgt=5020.0)
        rec = FSE.prepare_fire_records(df, tc)[0]
        tsess = tc.get_session(d)

        # entry_LIVE from tick simulator at m=600, s=0 is 5000.0 + 0.25 slip = 5000.25
        # risk_pts = 5000.25 - 4990.0 = 10.25
        # 1.5x stop = 5000.25 - 15.375 = 4984.875 (4985.0 stays above -> wait: make dip 4984.5!)
        def px_fn2(m, s):
            if m == 600:
                return 5000.0
            if 601 <= m <= 605:
                return 4984.5  # below 1.0x (4990) & 1.5x (4984.875), above 2.0x (4979.75)
            if m >= 606:
                return 5025.0
            return 5000.0

        tc2 = FSE.TickSessionCache(loader_fn=lambda day: _build_ticks_from_minute_fn(day, px_fn2, 599, 635))
        tsess2 = tc2.get_session(d)

        s10, _, _ = VCS.compute_new_stop(rec, 1.0)
        s15, _, _ = VCS.compute_new_stop(rec, 1.5)
        s20, _, _ = VCS.compute_new_stop(rec, 2.0)
        s_none, _, _ = VCS.compute_new_stop(rec, None)

        r10 = VCS.simulate_with_stop(tsess2, rec, s10)
        r15 = VCS.simulate_with_stop(tsess2, rec, s15)
        r20 = VCS.simulate_with_stop(tsess2, rec, s20)
        r_none = VCS.simulate_with_stop(tsess2, rec, s_none)

        self.assertEqual(r10['outcome'], 'STOP_HIT')
        self.assertEqual(r15['outcome'], 'STOP_HIT')
        self.assertAlmostEqual(r15['y'], (4984.25 - 5000.25) * 2.0 - 2.0, places=4)
        self.assertEqual(r20['outcome'], 'TARGET_HIT')
        self.assertAlmostEqual(r20['y'], (5020.0 - 5000.25) * 2.0 - 2.0, places=4)
        self.assertEqual(r_none['outcome'], 'TARGET_HIT')
        self.assertAlmostEqual(r_none['y'], r20['y'], places=4)

    def test_3x_backstop_catches_preclock_crash_while_no_stop_suffers(self):
        """A2b (3x backstop) caps pre-clock crash; A2 (NO STOP) absorbs full drop to expiry."""
        d = '2026-08-14'

        def px_fn(m, s):
            if m == 600:
                return 5000.0
            if m == 601:
                return 4965.0  # hits 3x backstop (~4969.25) before any clock trigger
            return 4940.0

        tc = FSE.TickSessionCache(loader_fn=lambda day: _build_ticks_from_minute_fn(day, px_fn, 599, 635))
        df = _make_single_record(d=d, f_hm='10:00:00', e_hm='10:30:00', epx=5000.25, stop=4990.0, tgt=5020.0)
        recs = FSE.prepare_fire_records(df, tc)
        bar_rows = [
            {'ts': pd.Timestamp(f'{d} {m // 60:02d}:{m % 60:02d}:00'), 'open': 4940.0, 'high': 4941.0, 'low': 4939.0, 'close': 4940.0}
            for m in range(600, 631)
        ]
        bar_idx = STE.build_vol_clock_bar_index(pd.DataFrame(bar_rows))
        denom = {('LEVEL|VALUE_FADE|LONG|RTH', d): {'d_pts': 100.0}}
        blind = np.zeros(1, dtype=bool)

        ab_a2 = VCS.build_arm_records_and_clock_maps(recs, VCS_RUN.ARM_SPECS[2], denom, bar_idx, tc, blind)
        ab_a2b = VCS.build_arm_records_and_clock_maps(recs, VCS_RUN.ARM_SPECS[3], denom, bar_idx, tc, blind)

        self.assertEqual(ab_a2['arm_records'][0]['orig_outcome'], 'TIME_EXPIRED')
        self.assertEqual(ab_a2b['arm_records'][0]['orig_outcome'], 'STOP_HIT')
        self.assertLess(ab_a2['arm_records'][0]['orig_y'], ab_a2b['arm_records'][0]['orig_y'])

    def test_a4_non_monotonic_open_pnl_trigger_after_sigma_k(self):
        """A4 triggers on a later bar when r_open drops <= -0.50 after sigma>=k was already crossed."""
        d = '2026-08-14'
        # Alternating 1-pt moves: 10:00..10:05 => S=5.0 at 10:05 (bar 605, t_trig=10:06) with close=4999 (r_open=-0.10 > -0.50)
        # Then at 10:08 (bar 608, t_trig=10:09) close drops to 4994.0 (r_open = -0.60 <= -0.50)
        bar_rows = []
        for m in range(600, 620):
            if m < 608:
                c = 5000.0 if m % 2 == 0 else 4999.0
            else:
                c = 4994.0
            bar_rows.append({'ts': pd.Timestamp(f'{d} {m // 60:02d}:{m % 60:02d}:00'), 'open': c, 'high': c + 0.5, 'low': c - 0.5, 'close': c})
        bar_idx = STE.build_vol_clock_bar_index(pd.DataFrame(bar_rows))

        def px_fn(m, s):
            if m < 608:
                return 5000.0 if m % 2 == 0 else 4999.0
            return 4994.0

        tc = FSE.TickSessionCache(loader_fn=lambda day: _build_ticks_from_minute_fn(day, px_fn, 599, 625))
        df = _make_single_record(d=d, f_hm='10:00:00', e_hm='10:20:00', epx=5000.25, stop=4990.0, tgt=5020.0)
        rec = FSE.prepare_fire_records(df, tc)[0]

        ev = VCS.find_arm_clock_events(
            rec, rec['et_exit_ns'], d_pts=5.0, bar_idx=bar_idx, k_val=1.0, clock_mode='OPEN_LE', r_open_le=-0.50,
        )
        self.assertIsNotNone(ev['k_state'])
        self.assertEqual(ev['k_state']['t_ns'], int(pd.Timestamp(f'{d} 10:06:00').value))
        self.assertIsNotNone(ev['trig_state'])
        self.assertEqual(ev['trig_state']['t_ns'], int(pd.Timestamp(f'{d} 10:09:00').value))
        self.assertLessEqual(ev['trig_state']['r_open'], -0.50)
        self.assertEqual(ev['trig_state']['ex_bar_ns'], int(pd.Timestamp(f'{d} 10:10:00').value))

    def test_lookahead_poison_a4_and_clock(self):
        """Bars >= floor_min(t_trig) cannot alter trig_state or sigma_elapsed."""
        d = '2026-08-14'
        bar_rows = []
        for m in range(600, 625):
            c = 5000.0 if m < 606 else 4993.0
            bar_rows.append({'ts': pd.Timestamp(f'{d} {m // 60:02d}:{m % 60:02d}:00'), 'open': c, 'high': c + 0.5, 'low': c - 0.5, 'close': c})
        bars_clean = pd.DataFrame(bar_rows)
        bars_poison = bars_clean.copy()
        # Trigger happens at bar 10:06 (t_trig=10:07:00); poison bars >= 10:07:00
        bars_poison.loc[bars_poison['ts'] >= pd.Timestamp(f'{d} 10:07:00'), 'close'] = 9999.0

        tc = FSE.TickSessionCache(loader_fn=lambda day: _build_ticks_from_minute_fn(day, lambda m, s: 5000.0, 599, 630))
        df = _make_single_record(d=d, f_hm='10:00:00', e_hm='10:25:00', epx=5000.25, stop=4990.0, tgt=5020.0)
        rec = FSE.prepare_fire_records(df, tc)[0]

        ev_c = VCS.find_arm_clock_events(rec, rec['et_exit_ns'], 5.0, STE.build_vol_clock_bar_index(bars_clean), 1.0, 'OPEN_LE', r_open_le=-0.50)
        ev_p = VCS.find_arm_clock_events(rec, rec['et_exit_ns'], 5.0, STE.build_vol_clock_bar_index(bars_poison), 1.0, 'OPEN_LE', r_open_le=-0.50)
        self.assertEqual(ev_c['trig_state']['t_ns'], ev_p['trig_state']['t_ns'])
        self.assertEqual(ev_c['trig_state']['r_open'], ev_p['trig_state']['r_open'])

    def test_placebo_determinism_and_matched_counts(self):
        """Matched random-exit placebo is deterministic and produces valid percentiles."""
        days = ['2026-08-03', '2026-08-04', '2026-10-14', '2026-10-15']
        rows = []
        for idx, d in enumerate(days):
            rows.append({
                'id': idx + 1, 'eff_d': d, 'sess': 'RTH', 'filled': True, 'is_exempt_tell': False,
                'orig_y': -50.0 if idx % 2 == 0 else 40.0, 'et_exit_ns': 1000, 'orig_mae_pts': 5.0,
            })
        dates_arr = np.array([r['eff_d'] for r in rows], dtype=str)
        is_rth_arr = np.ones(len(rows), dtype=bool)
        non_tell = np.ones(len(rows), dtype=bool)
        b0_taken = np.ones(len(rows), dtype=bool)
        k_landmark_map = {i: (-10.0, 900, 900, 2.0, True) for i in range(len(rows))}
        res_fixed = {
            'eff_pnl': np.array([-10.0, 40.0, -10.0, 40.0]),
            'events': [{'idx': 0, 'eff_d': days[0], 'sess': 'RTH'}, {'idx': 2, 'eff_d': days[2], 'sess': 'RTH'}],
        }
        p1 = VCS_RUN._run_fixed_placebo(dates_arr, is_rth_arr, non_tell, b0_taken, rows, res_fixed, k_landmark_map, 25, 1)
        p2 = VCS_RUN._run_fixed_placebo(dates_arr, is_rth_arr, non_tell, b0_taken, rows, res_fixed, k_landmark_map, 25, 1)
        self.assertEqual(p1, p2)
        self.assertEqual(p1['seeds'], 25)
        self.assertEqual(p1['rule_h2_delta_vs_prestop'], 40.0)


if __name__ == '__main__':
    unittest.main()
