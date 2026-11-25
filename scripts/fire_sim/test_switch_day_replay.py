"""Unit tests for switch_day_replay.py: causal exit-time ordering, lookahead poison, and L2 combo."""
import os
import sys
import unittest

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import switch_day_replay as sdr


def _make_unit_df(day_specs, sess='RTH'):
    """Build synthetic unit DataFrame from [(session_date, day_pnl, n_fires, t_exit_sec, setup_type, lkey), ...]."""
    rows = []
    fid = 1
    for spec in day_specs:
        d, pnl, n_f = spec[0], spec[1], spec[2]
        t_ex = spec[3] if len(spec) > 3 else 57600.0  # 10:00 ET (16h after 18:00 prior day = 57600s)
        st = spec[4] if len(spec) > 4 else 'PD_VAH_FADE_SHORT'
        lkey = spec[5] if len(spec) > 5 else 'PD_VAH'
        per_f = float(pnl) / n_f
        for k in range(n_f):
            fired_at = f'{d} 09:35:00' if sess == 'RTH' else f'{d} 02:00:00'
            rows.append({
                'id': fid,
                'eff_session_date': d,
                'session_date': d,
                'session': sess,
                'sess': sess,
                'fired_at': fired_at,
                'fired_ts': pd.Timestamp(fired_at),
                't_exit_LIVE': float(t_ex),
                'filled_LIVE': True,
                'outcome_LIVE': 'STOP_HIT' if per_f < 0 else 'TARGET_HIT',
                'dollars_LIVE': per_f,
                'y': per_f,
                'exit_abs': pd.Timestamp(d) - pd.Timedelta(hours=6) + pd.Timedelta(seconds=float(t_ex)),
                'setup_type': st,
                'base_level': lkey or 'UNKNOWN',
                'level_lock_key': lkey,
            })
            fid += 1
    return pd.DataFrame(rows)


class TestSwitchDayReplay(unittest.TestCase):
    def test_causal_exit_time_ordering_excludes_unclosed_prior_day(self):
        # 5 losing days (3 fires each = 15 fires) would normally bench day 6.
        # Poison day 5's t_exit_LIVE to 60000s (10:40 ET next day? No, on day 5 10:40 ET is BEFORE day 6 09:25 ET;
        # set t_exit_LIVE = 150000s -> 35.6h after day 5 18:00-1d = day 6 11:40 ET, AFTER day 6 09:25 ET!).
        # Day 6 must NOT see day 5's loss because day 5 hasn't exited by day 6 09:25 ET.
        days = [
            ('2026-08-03', -100.0, 3, 57600.0),
            ('2026-08-04', -100.0, 3, 57600.0),
            ('2026-08-05', -100.0, 3, 57600.0),
            ('2026-08-06', -100.0, 3, 57600.0),
            ('2026-08-07', -100.0, 3, 150000.0),  # still open at 2026-08-10 09:25 ET? Wait: 08-07 to 08-10 is 72h; use 2026-08-08!
            ('2026-08-08', 200.0, 3, 57600.0),
        ]
        df = _make_unit_df(days, sess='RTH')
        day_df, _ = sdr.simulate_day_switch(df, w_down=5, c_min=5, w_up=5)
        # At 2026-08-08 09:25 ET, only 4 prior days are closed -> cannot trigger w_down=5 bench -> still ON!
        self.assertTrue(bool(day_df.loc[day_df['eff_session_date'] == '2026-08-08', 'on'].iloc[0]))

    def test_lookahead_poison_future_days_do_not_affect_past(self):
        # Identical first 6 days, but day 7 has massive -$50,000 loss.
        # Decisions on days 1..6 must be bit-for-bit identical.
        base_days = [
            ('2026-08-03', 100.0, 3),
            ('2026-08-04', -50.0, 3),
            ('2026-08-05', 100.0, 3),
            ('2026-08-06', -50.0, 3),
            ('2026-08-07', 100.0, 3),
            ('2026-08-10', 100.0, 3),
        ]
        df1 = _make_unit_df(base_days + [('2026-08-11', 500.0, 3)])
        df2 = _make_unit_df(base_days + [('2026-08-11', -50000.0, 3)])
        d1, _ = sdr.simulate_day_switch(df1, w_down=5, c_min=5, w_up=5)
        d2, _ = sdr.simulate_day_switch(df2, w_down=5, c_min=5, w_up=5)
        self.assertEqual(d1['on'].iloc[:6].tolist(), d2['on'].iloc[:6].tolist())

    def test_bench_and_cooldown_recovery(self):
        # 5 losing days (3 fires each = 15 fires) -> benches on day 6.
        # Days 6..10 are strong winners (+200 each, 4 fires each = 20 fires).
        # Cooldown c_min=5 trading days, >=3 active days, w_up=5 -> recovers on day 11.
        days = [
            ('2026-08-03', -100.0, 3),
            ('2026-08-04', -100.0, 3),
            ('2026-08-05', -100.0, 3),
            ('2026-08-06', -100.0, 3),
            ('2026-08-07', -100.0, 3),
            ('2026-08-10', 200.0, 4),  # benched (day index 5, bench_day_idx=5)
            ('2026-08-11', 210.0, 4),
            ('2026-08-12', 190.0, 4),
            ('2026-08-13', 205.0, 4),
            ('2026-08-14', 195.0, 4),
            ('2026-08-17', 100.0, 4),  # 5 trading days since 08-10, 5 active days, mean>0, CI80>0 -> ON!
        ]
        df = _make_unit_df(days)
        day_df, _ = sdr.simulate_day_switch(df, w_down=5, c_min=5, w_up=5)
        self.assertEqual(day_df['on'].tolist()[:5], [True, True, True, True, True])
        self.assertEqual(day_df['on'].tolist()[5:10], [False, False, False, False, False])
        self.assertTrue(bool(day_df['on'].iloc[10]))

    def test_l2_does_not_block_non_level_mm_setups(self):
        df = _make_unit_df([
            ('2026-08-03', -300.0, 3, 57600.0, 'STOP_SWEEP_LONG', None),
        ])
        blocked, dollars = sdr.apply_l2_on_unit(df)
        self.assertEqual(blocked.tolist(), [False, False, False])
        self.assertEqual(dollars.tolist(), [-100.0, -100.0, -100.0])


if __name__ == '__main__':
    unittest.main()
