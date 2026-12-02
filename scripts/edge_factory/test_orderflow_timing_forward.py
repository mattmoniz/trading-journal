#!/usr/bin/env python3
"""Unit tests for F1_ZERO and orderflow_timing_forward.py (prereg row 251)."""
import json
import os
import sys
import unittest
from unittest import mock

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import f1_cusum as F1  # noqa: E402
import orderflow_universe as OU  # noqa: E402
import orderflow_timing_forward as OTF  # noqa: E402


class TestOrderflowTimingForward(unittest.TestCase):
    def test_f1_zero_stop_restart_and_causality(self):
        # 12 losers of -40, then 15 winners of +45 (sigma=40, h_stop=4.0, h_start=3.4)
        pnls = np.array([-40.0] * 12 + [45.0] * 15, dtype=float)
        res = F1.run_f1_zero_unit(pnls, sigma_unit=40.0, h_stop=4.0, h_start=3.4, lookback=10)

        # Starts ON; stops at fire 3 (after 4 fires of -1.0 z each), so fire 4 is OFF
        self.assertTrue(bool(res['on'].iloc[0]))
        self.assertTrue(bool(res['stop_triggered'].iloc[3]))
        self.assertFalse(bool(res['on'].iloc[4]))
        self.assertFalse(bool(res['on'].iloc[11]))

        # Should restart only after c_pos >= 3.4 AND trailing 10 fires mean > 0
        restarts = np.flatnonzero(res['restart_triggered'].to_numpy(bool))
        self.assertEqual(len(restarts), 1)
        r_idx = int(restarts[0])
        self.assertGreater(float(np.mean(pnls[r_idx - 9:r_idx + 1])), 0.0)
        self.assertTrue(bool(res['on'].iloc[r_idx + 1]))

        # Causality: mutating future fire i=10 must not alter decisions at [0..10]
        pnls_mut = pnls.copy()
        pnls_mut[10] = 5000.0
        res_mut = F1.run_f1_zero_unit(pnls_mut, sigma_unit=40.0, h_stop=4.0, h_start=3.4, lookback=10)
        self.assertTrue(np.array_equal(res['on'].iloc[:11].to_numpy(), res_mut['on'].iloc[:11].to_numpy()))

    def test_f1_zero_multi_unit_masks(self):
        n = 30
        dates = [f'2026-12-{3 + i:02d}' for i in range(n)]
        df = pd.DataFrame({
            'date': dates + dates,
            'unit_dir': ['TELL|LONG|RTH'] * n + ['VAC|SHORT|GBX'] * n,
            'pnl': [-50.0] * n + [30.0] * n,
            'fire_utc': pd.date_range('2026-12-03', periods=2 * n, freq='1h', tz='UTC'),
        })
        calib = {
            'h_stop': 4.0,
            'h_start': 3.4,
            'lookback': 10,
            'sigma_blind': {'TELL|LONG|RTH': 40.0, 'VAC|SHORT|GBX': 40.0},
        }
        mask, logs = F1.build_f1_zero_masks(df, calib)
        # TELL|LONG|RTH stops early and stays OFF; VAC|SHORT|GBX stays ON throughout
        self.assertFalse(bool(mask[10]))
        self.assertTrue(bool(mask[n + 10]))
        self.assertTrue(bool(logs['VAC|SHORT|GBX']['on'].all()))

    def test_read_refuses_before_gate_without_logging(self):
        df = pd.DataFrame({
            'date': ['2026-12-03'],
            'unit_dir': ['TELL|LONG|RTH'],
            'pnl': [10.0],
            'arm_F1_RIDE_L5': [True],
            'arm_F1_RIDE_L10': [True],
            'arm_F3_TAPE_M2': [True],
            'arm_F1_ZERO': [True],
        })
        states = pd.DataFrame({'date': ['2026-12-03'], 'arm': ['F1_ZERO'], 'unit_dir': ['TELL|LONG|RTH'], 'on_start': [True], 'on_end': [True], 'fires': [1], 'fires_on': [1]})
        with mock.patch.object(OTF, '_today_et', return_value='2027-01-15'), \
             mock.patch.object(OTF, '_log_forward_look') as mock_log:
            with self.assertRaises(RuntimeError) as ctx:
                OTF.run_prereg_read(df, states, force_read=False)
            self.assertIn('REFUSED', str(ctx.exception))
            mock_log.assert_not_called()

    def test_blind_summary_has_no_pnl_and_computes_arm_masks(self):
        tds = pd.bdate_range('2026-12-03', periods=15)
        rows = []
        for i, td in enumerate(tds):
            d = td.strftime('%Y-%m-%d')
            rows.append({
                'date': d, 'eff_session_date': d, 'tod': 630, 'sig_end_sec': 59400.0,
                'bar_idx': i, 'entry_idx': i + 1, 'dir': 1, 'direction': 'LONG',
                'sess': 'RTH', 'style_group': 'TELL', 'unit_dir': 'TELL|LONG|RTH',
                'sess_dir': 'LONG|RTH', 'scale_pts': 15.0, 'etr': np.nan,
                'detector': 'AMT_TELL_V1', 'pnl': -20.0 if i < 10 else 30.0,
                'pnl_stress': -20.5 if i < 10 else 29.5, 'bars_held': 10,
            })
        df = pd.DataFrame(rows)
        df['fire_utc'] = OU._session_sec_to_utc(df['date'].tolist(), df['sig_end_sec'].tolist())
        df['exit_utc'] = OU._session_sec_to_utc(df['date'].tolist(), (df['sig_end_sec'] + 600.0).tolist())
        df['exit_tod'] = OU._sec_to_tod(df['sig_end_sec'] + 600.0)

        calib = {'h_stop': 3.0, 'h_start': 2.55, 'lookback': 10, 'sigma_blind': {'TELL|LONG|RTH': 20.0}}
        scored, states = OTF.compute_forward_arm_masks_and_states(df, [t.strftime('%Y-%m-%d') for t in tds], calib)
        for col in ('arm_ALWAYS_ON', 'arm_F1_RIDE_L5', 'arm_F1_RIDE_L10', 'arm_F3_TAPE_M2', 'arm_F1_ZERO'):
            self.assertIn(col, scored.columns)
        summary = OTF.build_blind_summary(scored, states, {t.strftime('%Y-%m-%d'): True for t in tds})
        s_txt = json.dumps(summary).lower()
        for forbidden in ('pnl', 'sharpe', 'drawdown', 'win_rate', 'usd'):
            self.assertNotIn(forbidden, s_txt)


if __name__ == '__main__':
    unittest.main()
