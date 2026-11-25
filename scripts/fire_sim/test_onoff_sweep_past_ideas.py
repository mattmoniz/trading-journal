"""Unit tests for J83 onoff_sweep_past_ideas.py."""
import os
import sys
import unittest
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import onoff_sweep_past_ideas as J83
import switch_benefit_replay as SBR


class TestOnOffSweep(unittest.TestCase):
    def test_sealed_window_excluded(self):
        df = pd.DataFrame({
            'date': ['2025-05-16', '2025-05-17', '2025-10-01', '2026-06-14', '2026-06-15'],
            'net': [10.0, 20.0, 30.0, 40.0, 50.0],
        })
        out = J83.prepare_stream_df(df, 'date', 'net')
        self.assertEqual(list(out['sd_str']), ['2025-05-16', '2026-06-15'])

    def test_causal_windows_no_lookahead(self):
        # Event 0 resolves at 10:30, Event 1 fires at 10:15 (before Event 0 resolves)
        df = pd.DataFrame({
            'date': ['2026-07-10', '2026-07-10', '2026-07-10'],
            'ts': ['2026-07-10 10:00:00', '2026-07-10 10:15:00', '2026-07-10 10:45:00'],
            'exit_ts': ['2026-07-10 10:30:00', '2026-07-10 10:25:00', '2026-07-10 11:00:00'],
            'net': [100.0, -50.0, 25.0],
        })
        prep = J83.prepare_stream_df(df, 'date', 'net', ts_col='ts', exit_col='exit_ts')
        wins = SBR.windows(prep)
        self.assertEqual(wins[0][1], 0)
        self.assertEqual(wins[1][1], 0)  # Event 0 has not resolved yet at 10:15
        self.assertEqual(wins[2][1], 2)  # Both Event 0 and Event 1 resolved before 10:45

    def test_midpoint_halves_balanced(self):
        s = pd.Series(['2026-07-01'] * 30 + ['2026-08-01'] * 30 + ['2026-09-01'] * 30)
        h1, h2, mid = J83.split_midpoint_halves(s)
        self.assertEqual(mid, '2026-08-01')
        self.assertGreaterEqual(min(h1.sum(), h2.sum()), 30)

    def test_bucketing_cant_tell_yet(self):
        df = pd.DataFrame({'date': ['2026-07-01'] * 40, 'net': [10.0] * 40})
        prep = J83.prepare_stream_df(df, 'date', 'net')
        res = J83.evaluate_stream('tiny', '1', 'test', prep, 'net')
        self.assertTrue(res['bucket'].startswith("CAN'T TELL YET"))

    def test_day_switch_runs_causally(self):
        # 20 days: first 10 days negative (-100/day, 3 fires/day), next 10 days positive (+100/day)
        dates = [f'2026-07-{i+1:02d}' for i in range(20) for _ in range(3)]
        nets = [-33.33] * 30 + [33.33] * 30
        df = pd.DataFrame({'date': dates, 'net': nets})
        prep = J83.prepare_stream_df(df, 'date', 'net')
        day_df, mask = J83.simulate_day_switch(prep, w_down=5, c_min=5, w_up=5)
        self.assertEqual(len(day_df), 20)
        self.assertEqual(len(mask), 60)
        # First 5 days must be ON (warmup), then day 6..10 should bench
        self.assertTrue(all(day_df['on'].iloc[:5]))
        self.assertFalse(day_df['on'].iloc[5])


if __name__ == '__main__':
    unittest.main()
