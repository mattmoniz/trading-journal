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

    def test_read_passes_with_synthetic_winning_fires(self):
        # 130 weekday sessions, 4 fires/session (520 total):
        # - TELL|LONG|RTH has 1 winner (+60) every day (stays ON)
        # - VAC|SHORT|GBX has 2 losers (-25) every day for first 65 days (F1_RIDE & F1_ZERO stop it!),
        #   and 2 losers (-25) on days 65..129 only in SHORT while F3_TAPE_M2 has BULL tape from prior winners.
        # Specifically: fire 0 (tod=600, LONG, +80), fire 1 (tod=630, LONG, +70),
        # fire 2 (tod=660, SHORT, -50), fire 3 (tod=690, SHORT, -50).
        # F3_TAPE_M2 sees 2 LONG winners (+150) by tod=630 -> BULL tape -> vetoes SHORT fires 2 & 3!
        # F1_RIDE_L5/L10/F1_ZERO see VAC|SHORT|GBX losing every day -> stop VAC|SHORT|GBX!
        # Result: ALWAYS_ON nets +50/day, while all 4 timing arms net ~+150/day (+100/day over ALWAYS_ON).
        tds = pd.bdate_range('2026-12-03', periods=130)
        rows = []
        for d_i, td in enumerate(tds):
            d = td.strftime('%Y-%m-%d')
            vac_pnl = 20.0 if d_i < 90 else -150.0
            if (d_i * 37 + 11) % 7 < 3:
                win_dir, win_dstr, lose_dir, lose_dstr = (1, 'LONG', -1, 'SHORT')
            else:
                win_dir, win_dstr, lose_dir, lose_dstr = (-1, 'SHORT', 1, 'LONG')
            specs = [
                (600, 37800.0, win_dir, win_dstr, 'TELL', f'TELL|{win_dstr}|RTH', 'AMT_TELL_V1', 120.0),
                (630, 39600.0, win_dir, win_dstr, 'TELL', f'TELL|{win_dstr}|RTH', 'AMT_TELL_V1', 110.0),
                (660, 41400.0, lose_dir, lose_dstr, 'VAC', f'VAC|{lose_dstr}|GBX', 'VACUUM_EXP', vac_pnl),
                (690, 43200.0, lose_dir, lose_dstr, 'VAC', f'VAC|{lose_dstr}|GBX', 'VACUUM_EXP', vac_pnl),
            ]
            for j, (tod, sec, dr, dstr, sg, ud, det, pnl) in enumerate(specs):
                # Add tiny deterministic jitter so jackknife variance is non-zero
                jit = ((d_i * 7 + j * 3) % 5 - 2) * 0.5
                rows.append({
                    'date': d, 'eff_session_date': d, 'tod': tod, 'sig_end_sec': sec,
                    'bar_idx': j * 10, 'entry_idx': j * 10 + 1, 'dir': dr, 'direction': dstr,
                    'sess': 'RTH' if sg == 'TELL' else 'GBX', 'style_group': sg,
                    'unit_dir': ud, 'sess_dir': f'{dstr}|{"RTH" if sg == "TELL" else "GBX"}',
                    'scale_pts': 15.0, 'etr': np.nan, 'detector': det,
                    'pnl': pnl + jit, 'pnl_stress': pnl + jit - 0.5, 'bars_held': 5,
                })
        df = pd.DataFrame(rows)
        df['fire_utc'] = OU._session_sec_to_utc(df['date'].tolist(), df['sig_end_sec'].tolist())
        df['exit_utc'] = OU._session_sec_to_utc(df['date'].tolist(), (df['sig_end_sec'] + 300.0).tolist())
        df['exit_tod'] = OU._sec_to_tod(df['sig_end_sec'] + 300.0)

        calib = {
            'h_stop': 4.0, 'h_start': 3.4, 'lookback': 10,
            'sigma_blind': {
                'TELL|LONG|RTH': 50.0, 'TELL|SHORT|RTH': 50.0,
                'VAC|LONG|GBX': 50.0, 'VAC|SHORT|GBX': 50.0,
            },
        }
        all_days = [t.strftime('%Y-%m-%d') for t in tds]
        scored, states = OTF.compute_forward_arm_masks_and_states(df, all_days, calib)

        with mock.patch.object(OTF, '_today_et', return_value='2027-07-01'), \
             mock.patch.object(OTF.R, 'require_frozen_prereg', return_value='Status: FROZEN'), \
             mock.patch.object(OTF, '_log_forward_look', return_value={'id': 999}) as mock_log:
            res = OTF.run_prereg_read(scored, states, force_read=False)
            mock_log.assert_called_once()

        self.assertEqual(res['look_id'], 999)
        self.assertEqual(res['n_sessions'], 130)
        by_arm = {a['arm']: a for a in res['arms']}
        for aid in OTF.TIMING_ARMS:
            a = by_arm[aid]
            self.assertTrue(a['holm_pass'], f'{aid} holm_pass expected True, got {a}')
            self.assertTrue(a['pass'], f'{aid} pass expected True, got {a}')
            self.assertIsNotNone(a['placebo_p95_delta_day'])
            self.assertIsNotNone(a['placebo_median_delta_day'])
            self.assertIsNotNone(a['placebo_sd_delta_day'])

    def test_read_refuses_below_120_days_without_force_and_fails_missing_placebo(self):
        tds = pd.bdate_range('2026-12-03', periods=20)
        rows = []
        for i, td in enumerate(tds):
            d = td.strftime('%Y-%m-%d')
            rows.append({
                'date': d, 'eff_session_date': d, 'tod': 600, 'sig_end_sec': 37800.0,
                'bar_idx': i, 'entry_idx': i + 1, 'dir': 1, 'direction': 'LONG',
                'sess': 'RTH', 'style_group': 'TELL', 'unit_dir': 'TELL|LONG|RTH',
                'sess_dir': 'LONG|RTH', 'scale_pts': 15.0, 'etr': np.nan,
                'detector': 'AMT_TELL_V1', 'pnl': 25.0 + (i % 3), 'pnl_stress': 24.5, 'bars_held': 5,
            })
        df = pd.DataFrame(rows)
        df['fire_utc'] = OU._session_sec_to_utc(df['date'].tolist(), df['sig_end_sec'].tolist())
        df['exit_utc'] = OU._session_sec_to_utc(df['date'].tolist(), (df['sig_end_sec'] + 300.0).tolist())
        df['exit_tod'] = OU._sec_to_tod(df['sig_end_sec'] + 300.0)
        calib = {'h_stop': 4.0, 'h_start': 3.4, 'lookback': 10, 'sigma_blind': {'TELL|LONG|RTH': 50.0}}
        scored, states = OTF.compute_forward_arm_masks_and_states(df, [t.strftime('%Y-%m-%d') for t in tds], calib)

        with mock.patch.object(OTF, '_today_et', return_value='2027-07-01'), \
             mock.patch.object(OTF.R, 'require_frozen_prereg', return_value='Status: FROZEN'), \
             mock.patch.object(OTF, '_log_forward_look') as mock_log:
            # 20 sessions < 120 and only 20 fires -> refused without force_read
            with mock.patch.object(OTF, 'READ_MIN_FIRES', 10):
                with self.assertRaises(RuntimeError):
                    OTF.run_prereg_read(scored, states, force_read=False)
                mock_log.assert_not_called()

        # With force_read=True and missing placebo (NaN), arm must FAIL (never auto-pass)
        with mock.patch.object(OTF, '_log_forward_look', return_value={'id': 1000}), \
             mock.patch.object(OTF.R, 'run_placebo_screen', return_value={}), \
             mock.patch.object(OTF, '_f1_zero_placebo', return_value={'placebo_p95_delta_day': float('nan'), 'placebo_median_delta_day': float('nan'), 'placebo_sd_delta_day': float('nan'), 'n_shifts': 0}):
            res = OTF.run_prereg_read(scored, states, force_read=True)
            for a in res['arms']:
                self.assertIsNone(a['placebo_p95_delta_day'])
                self.assertFalse(a['pass'])

    def test_sunday_and_incomplete_sessions_excluded(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            # Create weekday + Saturday + Sunday dummy files
            for d in ('2026-11-27', '2026-11-28', '2026-11-29', '2026-11-30'):
                with open(os.path.join(td, f'{d}.parquet'), 'w') as fh:
                    fh.write('')
            avail = OTF._available_tick_dates(td, '2026-11-27', '2026-11-30')
            self.assertEqual(avail, ['2026-11-27', '2026-11-30'])

            # Completeness checks: normal partial vs complete, early close partial vs complete
            early_set = {'2026-11-27'}
            for d, hr, mn in [
                ('2026-11-30', 16, 25),  # partial normal
                ('2026-11-30', 16, 56),  # complete normal
                ('2026-11-27', 13, 5),   # partial early
                ('2026-11-27', 13, 14),  # complete early
            ]:
                dt = OTF.datetime.datetime(int(d[:4]), int(d[5:7]), int(d[8:10]), hr, mn, 0, tzinfo=OTF.store.ET)
                meta = {'n_trades': 100, 'code': 'NQZ26', 'last_ts_us': int(dt.timestamp() * 1e6)}
                with open(os.path.join(td, f'{d}.meta.json'), 'w') as fh:
                    json.dump(meta, fh)
                ok, _ = OTF._is_tick_session_complete(d, td, early_set)
                expected = (hr == 16 and mn >= 55) or (d in early_set and hr == 13 and mn >= 10)
                self.assertEqual(ok, expected, f'failed for {d} {hr}:{mn}')

            # Blind summary preserves excluded count from persisted comp_map
            comp_map = {'2026-12-03': True, '2026-12-04': False, '2026-12-07': True}
            states = pd.DataFrame([
                {'date': '2026-12-03', 'arm': 'F1_ZERO', 'unit_dir': 'TELL|LONG|RTH', 'on_start': True, 'on_end': True, 'fires': 0, 'fires_on': 0},
                {'date': '2026-12-07', 'arm': 'F1_ZERO', 'unit_dir': 'TELL|LONG|RTH', 'on_start': True, 'on_end': True, 'fires': 0, 'fires_on': 0},
            ])
            summary = OTF.build_blind_summary(pd.DataFrame(), states, comp_map, forward_start='2026-12-03')
            self.assertEqual(summary['sessions_total'], 3)
            self.assertEqual(summary['sessions_live_comparable'], 2)
            self.assertEqual(summary['sessions_excluded'], 1)
            self.assertEqual(summary['through_date'], '2026-12-07')


if __name__ == '__main__':
    unittest.main()
