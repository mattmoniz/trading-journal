"""Unit tests for adaptive_switch.py: strict causality, lookahead poison, rate-scaling, and CUSUM."""
import os
import sys
import unittest

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import adaptive_switch as AS  # noqa: E402


def _make_fires(specs, sess='RTH'):
    """Build synthetic multi-fire DataFrame from [(date, fired_hm, exit_hm, y, unit_dir), ...]."""
    rows = []
    for idx, (d, f_hm, e_hm, y, udir) in enumerate(specs):
        fired_ts = pd.Timestamp(f'{d} {f_hm}:00')
        exit_abs = pd.Timestamp(f'{d} {e_hm}:00')
        rows.append({
            'id': idx + 1,
            'eff_session_date': d,
            'session_date': d,
            'sess': sess,
            'unit_dir': udir,
            'fired_ts': fired_ts,
            'exit_abs': exit_abs,
            'y': float(y),
        })
    return pd.DataFrame(rows)


class TestAdaptiveSwitch(unittest.TestCase):
    def test_strict_causality_ignores_unclosed_prior_trade(self):
        # Trade 1 fires at 09:35 and loses -$500, but doesn't close until 15:00!
        # Trade 2 fires at 10:00 (while Trade 1 is still open): must NOT see Trade 1's loss.
        # Trade 3 fires at 15:05 (after Trade 1 closes at 15:00): MUST see Trade 1's loss.
        specs = [
            ('2026-08-03', '09:35', '15:00', -500.0, 'U|LONG|RTH'),
            ('2026-08-03', '10:00', '10:05', 50.0, 'U|LONG|RTH'),
            ('2026-08-03', '15:05', '15:10', 50.0, 'U|LONG|RTH'),
        ]
        df = _make_fires(specs)
        stream = AS.build_causal_trade_stream(df)
        self.assertEqual(stream['fire_closed_k'][0], 0)
        self.assertEqual(stream['fire_closed_k'][1], 0)  # Trade 1 still open at 10:00!
        self.assertEqual(stream['fire_closed_k'][2], 2)  # Both Trade 1 and Trade 2 closed by 15:05!

        _, fire_p = AS.compute_unit_ew_trajectories(stream, half_life=10, prior_n0=5)
        self.assertAlmostEqual(fire_p[0], 0.5, places=6)
        self.assertAlmostEqual(fire_p[1], 0.5, places=6)
        self.assertLess(fire_p[2], 0.5)

    def test_lookahead_poison_future_does_not_affect_past(self):
        base = [
            ('2026-08-03', '09:35', '09:45', 40.0, 'U|LONG|RTH'),
            ('2026-08-03', '10:00', '10:10', -30.0, 'U|LONG|RTH'),
            ('2026-08-04', '09:35', '09:45', 50.0, 'U|LONG|RTH'),
            ('2026-08-05', '09:35', '09:45', -40.0, 'U|LONG|RTH'),
            ('2026-08-06', '09:35', '09:45', 25.0, 'U|LONG|RTH'),
        ]
        df1 = _make_fires(base + [('2026-08-07', '09:35', '09:45', 500.0, 'U|LONG|RTH')])
        df2 = _make_fires(base + [('2026-08-07', '09:35', '09:45', -50000.0, 'U|LONG|RTH')])

        s1 = AS.build_causal_trade_stream(df1)
        s2 = AS.build_causal_trade_stream(df2)
        ucp1, fp1 = AS.compute_unit_ew_trajectories(s1, half_life=10, prior_n0=5)
        ucp2, fp2 = AS.compute_unit_ew_trajectories(s2, half_life=10, prior_n0=5)
        np.testing.assert_allclose(fp1[:5], fp2[:5], atol=1e-12)

        m3_1 = AS.run_s3_hysteresis(s1, ucp1, p_on=0.55, p_off=0.45)
        m3_2 = AS.run_s3_hysteresis(s2, ucp2, p_on=0.55, p_off=0.45)
        self.assertEqual(m3_1[:5].tolist(), m3_2[:5].tolist())

        m5_1 = AS.run_s5_cusum(s1, k_ref=0.05, h_cusum=2.0)
        m5_2 = AS.run_s5_cusum(s2, k_ref=0.05, h_cusum=2.0)
        self.assertEqual(m5_1[:5].tolist(), m5_2[:5].tolist())

    def test_s2_rate_scaled_unbenches_slow_setup(self):
        # 2 fires/day setup: 5 losing days (10 fires) -> benches? Wait: 5*2=10 < 15 in S1,
        # so let's bench via 3 consecutive losing days > median prior loss, then 7 winning days (14 fires < 20).
        # S1 stays benched forever because 14 < 20; S2 (k_scale=0.75 -> floor ~ 11) unbenches!
        specs = []
        # 6 small losing prior days so median loss is $40
        for d in ['2026-07-20', '2026-07-21', '2026-07-22', '2026-07-23', '2026-07-24', '2026-07-27']:
            specs.append((d, '10:00', '10:05', 30.0, 'SLOW|LONG|RTH'))
            specs.append((d, '11:00', '11:05', -40.0, 'SLOW|LONG|RTH'))
        # 3 consecutive losing days totaling -$300 > $10 median loss -> triggers cond_b bench on day 10
        for d in ['2026-07-28', '2026-07-29', '2026-07-30']:
            specs.append((d, '10:00', '10:05', -50.0, 'SLOW|LONG|RTH'))
            specs.append((d, '11:00', '11:05', -50.0, 'SLOW|LONG|RTH'))
        # 7 winning recovery days with 2 fires/day (14 fires total < 20!)
        rec_days = ['2026-07-31', '2026-08-03', '2026-08-04', '2026-08-05', '2026-08-06', '2026-08-07', '2026-08-10']
        for i, d in enumerate(rec_days):
            specs.append((d, '10:00', '10:05', 40.0 + i, 'SLOW|LONG|RTH'))
            specs.append((d, '11:00', '11:05', 45.0 + i, 'SLOW|LONG|RTH'))
        # Day 17: S1 still benched (14 < 20), S2 ON!
        specs.append(('2026-08-11', '10:00', '10:05', 50.0, 'SLOW|LONG|RTH'))

        df = _make_fires(specs)
        all_days = sorted(df['eff_session_date'].unique())
        m_s1 = AS.run_s1_day_switch(df, all_days)
        m_s2 = AS.run_s2_day_switch(df, all_days, k_scale=0.75, cap_at_s1=False)
        self.assertFalse(bool(m_s1[-1]))  # S1 starved
        self.assertTrue(bool(m_s2[-1]))   # S2 unbenched

    def test_s5_cusum_trips_and_recovers(self):
        # 10 losing trades then 15 winning trades -> CUSUM trips OFF and later recovers ON
        specs = []
        day = pd.Timestamp('2026-08-03')
        for i in range(10):
            d = str((day + pd.Timedelta(days=i)).date())
            specs.append((d, '10:00', '10:05', -60.0, 'U|LONG|RTH'))
        for i in range(10, 25):
            d = str((day + pd.Timedelta(days=i)).date())
            specs.append((d, '10:00', '10:05', 60.0, 'U|LONG|RTH'))
        df = _make_fires(specs)
        stream = AS.build_causal_trade_stream(df)
        m = AS.run_s5_cusum(stream, k_ref=0.05, h_cusum=2.0)
        self.assertTrue(bool(m[0]))
        self.assertFalse(all(m[:12]))  # tripped OFF during losses
        self.assertTrue(bool(m[-1]))   # recovered ON after wins


if __name__ == '__main__':
    unittest.main()
