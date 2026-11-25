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

    def test_s2_slow_unit_unbenches_while_s1_starves(self):
        # Slow unit (~2 fires/day): 6 small-loss warmup days (median loss $10), then 3 consecutive
        # losing days (-$100/day -> -$300 > $10 median) bench it via cond_b on day 10.
        # Then 7 recovery winning days at 2 fires/day = 14 fires (< 20 fixed S1 unbench floor).
        # S1 stays benched forever; S2 (k=0.75, cap_at_s1=True -> floor_up=10 <= 14) unbenches!
        days = []
        warmup = ['2026-07-20', '2026-07-21', '2026-07-22', '2026-07-23', '2026-07-24', '2026-07-27']
        for d in warmup:
            days.append((d, -10.0, 2))
        for d in ['2026-07-28', '2026-07-29', '2026-07-30']:
            days.append((d, -100.0, 2))
        rec_days = ['2026-07-31', '2026-08-03', '2026-08-04', '2026-08-05', '2026-08-06', '2026-08-07', '2026-08-10']
        for i, d in enumerate(rec_days):
            days.append((d, 85.0 + i, 2))
        days.append(('2026-08-11', 50.0, 2))  # Day 17: post-recovery test day

        df = _make_unit_df(days)
        all_days = sorted(df['eff_session_date'].unique())
        d_s1, m_s1 = sdr.simulate_day_switch(df, w_down=5, c_min=5, w_up=7, all_trading_days=all_days, rate_scaled=False)
        d_s2, m_s2 = sdr.simulate_day_switch(
            df, w_down=5, c_min=5, w_up=7, all_trading_days=all_days,
            rate_scaled=True, k_scale=0.75, cap_at_s1=True,
        )
        self.assertFalse(bool(d_s1['on'].iloc[9]))   # benched on 2026-07-31
        self.assertFalse(bool(d_s2['on'].iloc[9]))   # benched on 2026-07-31
        self.assertFalse(bool(m_s1[-1]))             # S1 starved (14 < 20)
        self.assertTrue(bool(m_s2[-1]))              # S2 unbenches!

    def test_s2_fast_unit_capped_at_s1_floors(self):
        # Fast unit (10 fires/day -> 5d median=50, 7d median=70; 0.75*50=38 > 15, 0.75*70=52 > 20).
        # cap_at_s1=True must cap floor_down at 15 and floor_up at 20 so fast units never tighten.
        hist_counts = [10] * 20
        self.assertEqual(sdr.causal_scaled_floor(hist_counts, 5, 0.75, cap_val=15), 15)
        self.assertEqual(sdr.causal_scaled_floor(hist_counts, 7, 0.75, cap_val=20), 20)
        self.assertEqual(sdr.causal_scaled_floor(hist_counts, 5, 0.75, cap_val=None), 38)
        self.assertEqual(sdr.causal_scaled_floor(hist_counts, 7, 0.75, cap_val=None), 52)
        # Slow unit (2 fires/day -> 5d median=10 -> round(7.5)=8; 7d median=14 -> round(10.5)=10)
        slow_counts = [2] * 20
        self.assertEqual(sdr.causal_scaled_floor(slow_counts, 5, 0.75, cap_val=15), 8)
        self.assertEqual(sdr.causal_scaled_floor(slow_counts, 7, 0.75, cap_val=20), 10)

    def test_s2_lookahead_poison_future_days_do_not_affect_past(self):
        base_days = [
            ('2026-08-03', 100.0, 2),
            ('2026-08-04', -50.0, 2),
            ('2026-08-05', 100.0, 2),
            ('2026-08-06', -50.0, 2),
            ('2026-08-07', 100.0, 2),
            ('2026-08-10', 100.0, 2),
        ]
        df1 = _make_unit_df(base_days + [('2026-08-11', 500.0, 2)])
        df2 = _make_unit_df(base_days + [('2026-08-11', -50000.0, 2)])
        d1, _ = sdr.simulate_day_switch(df1, w_down=5, c_min=5, w_up=7, rate_scaled=True, k_scale=0.75, cap_at_s1=True)
        d2, _ = sdr.simulate_day_switch(df2, w_down=5, c_min=5, w_up=7, rate_scaled=True, k_scale=0.75, cap_at_s1=True)
        self.assertEqual(d1['on'].iloc[:6].tolist(), d2['on'].iloc[:6].tolist())


if __name__ == '__main__':
    unittest.main()
