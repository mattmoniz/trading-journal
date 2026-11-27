#!/usr/bin/env python3
"""Unit tests for scripts/fire_sim/ovn_lock_forward.py (J140)."""
import datetime as dt
import json
import os
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (HERE, os.path.join(ROOT, 'scripts', 'msm')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import fills as FILLS  # noqa: E402
import fire_sim as MFS  # noqa: E402
import ovn_lock_forward as OLF  # noqa: E402
import profit_capture as PC  # noqa: E402
import store  # noqa: E402


def _make_ticks(secs, prices):
    return pd.DataFrame({
        'sec': np.asarray(secs, dtype=float),
        'price': np.asarray(prices, dtype=float),
    })


def _make_row(
    setup_id=1001,
    trade_date='2026-11-30',
    setup_type='OVERNIGHT_ORDERFLOW_LONG',
    origin_status='SHADOW',
    fired_at='2026-11-29 23:59:00',
    resolved_at='2026-11-30 14:29:00',
    entry_price=26000.0,
    stop_level=25980.0,
    is_cluster_primary=True,
):
    return {
        'setup_id': setup_id,
        'trade_date': trade_date,
        'setup_type': setup_type,
        'origin_status': origin_status,
        'is_cluster_primary': is_cluster_primary,
        'fired_at': fired_at,
        'resolved_at': resolved_at,
        'expires_at': resolved_at,
        'entry_price': entry_price,
        'entry_source': 'ROW_ENTRY',
        'stop_level': stop_level,
        'actual_hold_dollars': None,
    }


class TestOvnLockForward(unittest.TestCase):
    def test_no_lookahead_poison(self):
        """Poisoning ticks after lock exit or mid-bar before checkpoint must not leak."""
        trade_date = '2026-11-30'
        t_dec = OLF._dt_to_session_sec(OLF._to_et_datetime('2026-11-29 23:59:00'), trade_date)
        # Entry at 26000, stop 25980 (risk=20 pt -> trigger=30 pt -> 26030).
        # At first checkpoint c1 = ceil(t_dec/60)*60 = t_dec + 60: price is 26040 (+40 pt >= 30 pt).
        # Lock arms at 26000 + 0.75 * 40 = 26030.
        # At t_dec + 90: price drops to 26029 -> LOCK_STOP_HIT.
        # Poison ticks after t_dec + 100 with +5000 / -5000.
        secs = [t_dec, t_dec + 10, t_dec + 60, t_dec + 90, t_dec + 100, t_dec + 200, t_dec + 300]
        px_clean = [26000.0, 26005.0, 26040.0, 26029.0, 26025.0, 26025.0, 26025.0]
        px_poison = [26000.0, 26005.0, 26040.0, 26029.0, 31000.0, 21000.0, 31000.0]

        row = _make_row(
            trade_date=trade_date,
            fired_at='2026-11-29 23:59:00',
            resolved_at='2026-11-30 00:10:00',
            entry_price=26000.0,
            stop_level=25980.0,
        )
        band = FILLS.live_band(0.0)
        res_clean = OLF.evaluate_ovn_lock_trade(row, _make_ticks(secs, px_clean), band=band)
        res_poison = OLF.evaluate_ovn_lock_trade(row, _make_ticks(secs, px_poison), band=band)

        self.assertIsNotNone(res_clean)
        self.assertTrue(res_clean['triggered'])
        self.assertEqual(res_clean['would_be_outcome'], 'LOCK_STOP_HIT')
        # Poisoning ticks after would_be_exit_time (before resolved_at) cannot affect lock exit/price/dollars
        for k in ('triggered', 'trigger_time', 'peak_pts', 'would_be_exit_time', 'would_be_exit_price', 'would_be_outcome', 'lock_dollars'):
            self.assertEqual(res_clean[k], res_poison[k], msg=f'field {k} leaked post-lock-exit ticks')

        # Poisoning ticks strictly after resolved_at cannot affect anything (including sim_hold_dollars & delta_dollars)
        t_close = OLF._dt_to_session_sec(OLF._to_et_datetime('2026-11-30 00:10:00'), trade_date)
        secs_full = [t_dec, t_dec + 10, t_dec + 60, t_dec + 90, t_close, t_close + 60, t_close + 120]
        px_clean_full = [26000.0, 26005.0, 26040.0, 26029.0, 26025.0, 26025.0, 26025.0]
        px_poison_full = [26000.0, 26005.0, 26040.0, 26029.0, 26025.0, 31000.0, 21000.0]
        r_c2 = OLF.evaluate_ovn_lock_trade(row, _make_ticks(secs_full, px_clean_full), band=band)
        r_p2 = OLF.evaluate_ovn_lock_trade(row, _make_ticks(secs_full, px_poison_full), band=band)
        self.assertEqual(r_c2, r_p2)

    def test_midbar_spike_before_checkpoint_does_not_trigger(self):
        """A spike inside a 1-min bar that reverts before the 1-min checkpoint must not trigger."""
        trade_date = '2026-11-30'
        t_dec = OLF._dt_to_session_sec(OLF._to_et_datetime('2026-11-29 23:59:00'), trade_date)
        # Spike to 26050 at t_dec + 30s, back to 26005 at checkpoint t_dec + 60s.
        secs = [t_dec, t_dec + 30, t_dec + 60, t_dec + 120, t_dec + 180]
        px = [26000.0, 26050.0, 26005.0, 26005.0, 26005.0]
        row = _make_row(
            trade_date=trade_date,
            fired_at='2026-11-29 23:59:00',
            resolved_at='2026-11-30 00:05:00',
            entry_price=26000.0,
            stop_level=25980.0,
        )
        res = OLF.evaluate_ovn_lock_trade(row, _make_ticks(secs, px), band=FILLS.live_band(0.0))
        self.assertIsNotNone(res)
        self.assertFalse(res['triggered'])
        self.assertEqual(res['delta_dollars'], 0.0)

    def test_rows_before_2026_11_28_ignored(self):
        """Rows fired before 2026-11-28, non-OVN rows, and non-primary cluster rows are ignored."""
        trade_date = '2026-11-30'
        t_dec = OLF._dt_to_session_sec(OLF._to_et_datetime('2026-11-29 23:59:00'), trade_date)
        ticks = _make_ticks([t_dec, t_dec + 60, t_dec + 120], [26000.0, 26005.0, 26005.0])

        rows = [
            _make_row(setup_id=1, trade_date='2026-11-27', fired_at='2026-11-27 23:59:00', resolved_at='2026-11-28 01:00:00'),
            _make_row(setup_id=2, trade_date='2026-11-30', setup_type='POC_ROTATION_JOIN_LONG', fired_at='2026-11-29 23:59:00'),
            _make_row(setup_id=3, trade_date='2026-11-30', is_cluster_primary=False, fired_at='2026-11-29 23:59:00'),
            _make_row(setup_id=4, trade_date='2026-11-30', fired_at='2026-11-29 23:59:00', resolved_at='2026-11-30 00:05:00'),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            out_path = os.path.join(tmp, 'ovn_lock_forward.json')
            payload = OLF.run_forward(rows, tick_loader=lambda d: ticks, out_path=out_path)
            self.assertEqual(payload['n_fires'], 1)
            self.assertEqual(payload['trades'][0]['setup_id'], 4)

    def test_never_triggers_has_delta_zero(self):
        """A trade that never reaches 1.5x risk has triggered=False and delta_dollars=0."""
        trade_date = '2026-11-30'
        t_dec = OLF._dt_to_session_sec(OLF._to_et_datetime('2026-11-29 23:59:00'), trade_date)
        # Risk = 400 pt -> trigger = 600 pt. Price only moves +20 pt then stops/expires.
        secs = [t_dec, t_dec + 60, t_dec + 120, t_dec + 180]
        px = [26000.0, 26020.0, 26010.0, 25990.0]
        row = _make_row(
            trade_date=trade_date,
            fired_at='2026-11-29 23:59:00',
            resolved_at='2026-11-30 00:05:00',
            entry_price=26000.0,
            stop_level=25600.0,
        )
        res = OLF.evaluate_ovn_lock_trade(row, _make_ticks(secs, px), band=FILLS.live_band(0.0))
        self.assertIsNotNone(res)
        self.assertFalse(res['triggered'])
        self.assertEqual(res['delta_dollars'], 0.0)
        self.assertEqual(res['lock_dollars'], res['sim_hold_dollars'])

    def test_parity_with_baseline_simulator(self):
        """With lock disabled, simulate_timed_profit_lock equals fire_sim.simulate_timed_fire."""
        trade_date = '2026-11-30'
        t_dec = OLF._dt_to_session_sec(OLF._to_et_datetime('2026-11-29 23:59:00'), trade_date)
        t_close = t_dec + 300.0
        secs = np.array([t_dec, t_dec + 60, t_dec + 120, t_dec + 180, t_dec + 240], dtype=float)
        px = np.array([26000.0, 26015.0, 26030.0, 26010.0, 26025.0], dtype=float)
        band = FILLS.live_band(0.0)

        r_pc = PC.simulate_timed_profit_lock(secs, px, t_dec, t_close, 1, -1e9, 1e9, 25980.0, band, rth=False, mode='BASELINE')
        r_fs = MFS.simulate_timed_fire(secs, px, t_dec, t_close, 1, -1e9, 1e9, 25980.0, band, rth=False)

        self.assertEqual(r_pc['outcome'], r_fs['outcome'])
        self.assertEqual(r_pc['dollars'], r_fs['dollars'])
        self.assertEqual(r_pc['entry'], r_fs['entry'])
        self.assertEqual(r_pc['exit'], r_fs['exit'])

    def test_atomic_merge_preserves_foreign_keys(self):
        """cv-130: writing ovn_lock_forward.json preserves any non-owned keys."""
        with tempfile.TemporaryDirectory() as tmp:
            out_path = os.path.join(tmp, 'ovn_lock_forward.json')
            with open(out_path, 'w') as f:
                json.dump({'foreign_key': 'keep_me'}, f)
            OLF.run_forward([], tick_loader=lambda d: None, out_path=out_path)
            with open(out_path, 'r') as f:
                data = json.load(f)
            self.assertEqual(data['foreign_key'], 'keep_me')
            self.assertEqual(data['n_fires'], 0)
            self.assertEqual(data['n_triggered'], 0)
            self.assertFalse(data['interim_read_ready'])
            self.assertFalse(data['final_read_ready'])

    def test_profit_lock_row_simulates_to_expires_at_and_marks_live_locked(self):
        """R3: PROFIT_LOCK-managed rows must simulate baseline to expires_at (14:30) and set live_locked=True."""
        trade_date = '2026-11-30'
        t_dec = OLF._dt_to_session_sec(OLF._to_et_datetime('2026-11-29 23:59:00'), trade_date)
        # Early lock exit at 08:15 (+80 pt = +$158), while holding to 14:30 (expires_at) gives back to +10 pt (+$18).
        t_early = OLF._dt_to_session_sec(OLF._to_et_datetime('2026-11-30 08:15:00'), trade_date)
        t_exp = OLF._dt_to_session_sec(OLF._to_et_datetime('2026-11-30 14:30:00'), trade_date)
        secs = [t_dec, t_dec + 60, t_dec + 120, t_early, t_exp]
        # SHORT: entry 26000, stop 26040 (risk=40, trigger=60 -> 25940).
        # At t_dec+60: 25920 (+80 pt >= 60 -> lock at 26000 - 0.75*80 = 25940).
        # At t_dec+120: 25945 -> LOCK_STOP_HIT at 25945 (+55 pt = +$108).
        # At 14:30: price bounced to 25990 (+10 pt = +$18).
        px = [26000.0, 25920.0, 25945.0, 25950.0, 25990.0]
        row = _make_row(
            setup_id=2002,
            trade_date=trade_date,
            setup_type='OVERNIGHT_ORDERFLOW_SHORT',
            origin_status='ACTIVE',
            fired_at='2026-11-29 23:59:00',
            resolved_at='2026-11-30 08:15:00',
            entry_price=26000.0,
            stop_level=26040.0,
        )
        row['expires_at'] = '2026-11-30 14:30:00'
        row['resolution_method'] = 'PROFIT_LOCK'
        row['actual_hold_dollars'] = 108.0

        res = OLF.evaluate_ovn_lock_trade(row, _make_ticks(secs, px), band=FILLS.live_band(0.0))
        self.assertIsNotNone(res)
        self.assertTrue(res['live_locked'])
        self.assertEqual(res['exit_time'], '2026-11-30T14:30:00-05:00')
        self.assertIsNone(res['actual_hold_dollars'])
        self.assertEqual(res['sim_hold_dollars'], 17.0)
        self.assertGreater(res['delta_dollars'], 0.0)

        # Non-PROFIT_LOCK row still uses live_locked=False and preserves actual_hold_dollars
        row_shadow = dict(row, setup_id=2003, origin_status='SHADOW', resolution_method='TIMEOUT_EXIT', resolved_at='2026-11-30 14:30:00')
        res_shadow = OLF.evaluate_ovn_lock_trade(row_shadow, _make_ticks(secs, px), band=FILLS.live_band(0.0))
        self.assertFalse(res_shadow['live_locked'])
        self.assertEqual(res_shadow['actual_hold_dollars'], 108.0)


if __name__ == '__main__':
    unittest.main()


class TestOvnLockForwardContext(unittest.TestCase):
    """2026-11-27 context covariates (Amendment 7 addenda): causal windows on synthetic bars."""

    def _bars(self):
        import pandas as pd
        rows = []
        # 30 weekdays of 1-min bars, constant 100 contracts/min, except the target day: 200/min overnight, 300/min pre-trigger
        days = pd.bdate_range('2026-10-01', '2026-11-12')
        for d in days:
            for m in range(0, 24 * 60):
                ts = pd.Timestamp(d) + pd.Timedelta(minutes=m) - pd.Timedelta(hours=6)
                v = 100.0
                if d == days[-1] and ts < pd.Timestamp(d):
                    v = 200.0
                if d == days[-1] and pd.Timestamp(d) + pd.Timedelta(hours=9, minutes=45) <= ts < pd.Timestamp(d) + pd.Timedelta(hours=10):
                    v = 300.0
                rows.append((ts, v))
        return pd.DataFrame(rows, columns=['ts', 'vol']), str(days[-1].date())

    def test_overnight_rvol_uses_prior_sessions_only(self):
        bars, td = self._bars()
        self.assertAlmostEqual(OLF.overnight_rvol(bars, td), 2.0, places=3)

    def test_trigger_bar_rate_ratio_same_clock_window(self):
        bars, td = self._bars()
        self.assertAlmostEqual(OLF.trigger_bar_rate_ratio(bars, f'{td}T10:00:00'), 3.0, places=3)
        self.assertIsNone(OLF.trigger_bar_rate_ratio(bars, None))

    def test_alt_lock_constant(self):
        self.assertEqual(OLF.LOCK_FRAC, 0.75)
        self.assertEqual(OLF.LOCK_FRAC_ALT, 0.50)
