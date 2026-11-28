#!/usr/bin/env python3
"""Unit tests for J154 Setup Capture, Causal Regime (va_ib), Landing Spot & Return."""
import copy
import datetime as dt
import os
import sys
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import setup_capture_landing as SCL  # noqa: E402


def _make_synthetic_day(date_str='2026-10-15', n_pre=60, n_rth=390, base_px=20000.0):
    d_obj = dt.date.fromisoformat(date_str)
    t0 = int(dt.datetime(d_obj.year, d_obj.month, d_obj.day, 8, 30, 0, tzinfo=SCL.ET).timestamp())
    total = n_pre + n_rth
    ts_sec = np.array([t0 + i * 60 for i in range(total)], dtype=np.int64)
    et_min = np.array([510 + i for i in range(total)], dtype=np.int32)
    close = np.full(total, base_px, dtype=np.float64)
    high = close + 2.0
    low = close - 2.0
    return {
        'ts_sec': ts_sec,
        'et_min': et_min,
        'open': close.copy(),
        'high': high,
        'low': low,
        'close': close,
        'vol': np.full(total, 100.0),
    }


class TestSetupCaptureLanding(unittest.TestCase):
    def test_regime_uses_only_bars_before_floor_fired_at_poison_future(self):
        b = _make_synthetic_day('2026-10-15')
        # 09:30 is index 60 (et_min=570). Push 15 closes above pd_vah=20010 up to 10:15 (idx 105)
        for i in range(60, 105):
            b['close'][i] = 20020.0
            b['high'][i] = 20022.0
            b['low'][i] = 20018.0
        t_cut = int(b['ts_sec'][105])  # 10:15:00 ET

        prior_va = {'val': 19990.0, 'vah': 20010.0, 'poc': 20000.0, 'pdh': 20030.0, 'pdl': 19970.0, 'pdc': 20005.0}
        reg_clean, sub_clean, _ = SCL.compute_causal_va_ib(b, prior_va, t_cut, 'RTH')
        self.assertEqual(reg_clean, 'EXPANSION')
        self.assertEqual(sub_clean, 'EXPANSION_UP')

        # Poison bars at ts >= t_cut (crash price back inside VA)
        b_poison = copy.deepcopy(b)
        b_poison['close'][105:] = 19995.0
        b_poison['high'][105:] = 19996.0
        b_poison['low'][105:] = 19994.0
        reg_poison, sub_poison, _ = SCL.compute_causal_va_ib(b_poison, prior_va, t_cut, 'RTH')
        self.assertEqual(reg_poison, reg_clean)
        self.assertEqual(sub_poison, sub_clean)

    def test_rth_regime_ignores_prior_evening_globex_closes(self):
        """Opus audit MF-2: an eff_d bar array starts with the prior evening's 18:00-23:59 bars (et_min >= 1080).
        Those must NOT count toward the RTH consecutive-close run: 5 RTH closes above VAH at 09:35 is BALANCE."""
        prior_va = {'val': 19990.0, 'vah': 20010.0, 'poc': 20000.0, 'pdh': 20030.0, 'pdl': 19970.0, 'pdc': 20005.0}
        t0 = 1_800_000_000
        ev_min = list(range(1080, 1440))          # prior evening 18:00-23:59, all closes ABOVE VAH
        on_min = list(range(0, 570))              # overnight 00:00-09:29, inside value
        rth_min = list(range(570, 575))           # 09:30-09:34, above VAH
        em = np.array(ev_min + on_min + rth_min, dtype=np.int32)
        close = np.array([20020.0] * len(ev_min) + [20000.0] * len(on_min) + [20020.0] * len(rth_min))
        b = {'ts_sec': np.array([t0 + i * 60 for i in range(len(em))], dtype=np.int64), 'et_min': em,
             'open': close.copy(), 'high': close + 1.0, 'low': close - 1.0, 'close': close, 'vol': np.ones(len(em))}
        t_cut = int(b['ts_sec'][-1]) + 60          # 09:35
        reg, _sub, meta = SCL.compute_causal_va_ib(b, prior_va, t_cut, 'RTH')
        self.assertEqual(reg, 'BALANCE')
        self.assertEqual(meta['consec_above'], 5)

    def test_prior_va_from_prior_session_only(self):
        va_map = {
            '2026-10-14': {'val': 19900.0, 'vah': 19950.0, 'poc': 19925.0, 'pdh': 19960.0, 'pdl': 19890.0, 'pdc': 19940.0},
            '2026-10-15': {'val': 20500.0, 'vah': 20600.0, 'poc': 20550.0, 'pdh': 20610.0, 'pdl': 20490.0, 'pdc': 20580.0},
        }
        sorted_dates = sorted(va_map.keys())
        pva = SCL.get_prior_va(va_map, sorted_dates, '2026-10-15')
        self.assertIsNotNone(pva)
        self.assertEqual(pva['vah'], 19950.0)

        # Poison today's VA (2026-10-15) -> must not affect get_prior_va for 2026-10-15
        va_map['2026-10-15']['vah'] = 99999.0
        pva2 = SCL.get_prior_va(va_map, sorted_dates, '2026-10-15')
        self.assertEqual(pva2['vah'], 19950.0)

    def test_adr20_strictly_prior_and_poison_today_future(self):
        days = [f'2026-10-{d:02d}' for d in range(1, 10)]
        bars_by_day = {}
        for idx, d in enumerate(days):
            b = _make_synthetic_day(d, base_px=20000.0)
            m_rth = b['et_min'] >= 570
            b['high'][m_rth] = 20000.0 + (idx + 1) * 10.0
            b['low'][m_rth] = 20000.0
            bars_by_day[d] = b

        c1 = SCL.compute_session_stats_and_causal_adr(bars_by_day, {})
        target_d = '2026-10-07'
        adr_clean = c1[target_d]['adr20_rth']
        self.assertFalse(np.isnan(adr_clean))

        # Poison target_d and future days
        bars_poison = copy.deepcopy(bars_by_day)
        for d in ('2026-10-07', '2026-10-08', '2026-10-09'):
            bars_poison[d]['high'][:] = 25000.0
            bars_poison[d]['low'][:] = 15000.0
        c2 = SCL.compute_session_stats_and_causal_adr(bars_poison, {})
        self.assertEqual(c1[target_d]['adr20_rth'], c2[target_d]['adr20_rth'])
        self.assertEqual(c1[target_d]['atr15_rth'], c2[target_d]['atr15_rth'])

    def test_landing_reversal_uses_adr20_and_hr044_floor(self):
        b = _make_synthetic_day('2026-10-15', base_px=20000.0)
        t_start = int(b['ts_sec'][60])  # 09:30
        t_end = int(b['ts_sec'][120])   # 10:30
        sess_end = int(b['ts_sec'][-1])
        # Move up +60 pts at idx 70, then reverse -35 pts at idx 80 (ADR20=100 -> X=25)
        b['high'][70] = 20060.0
        b['close'][70] = 20058.0
        b['low'][80] = 20025.0
        b['close'][80] = 20026.0
        prior_va = {'val': 19980.0, 'vah': 20060.0, 'poc': 20020.0, 'pdh': 20080.0, 'pdl': 19950.0, 'pdc': 20010.0}
        res = SCL.compute_landing_and_return(b, t_start, t_end, sess_end, 20000.0, 1, 100.0, 10.0, prior_va, None, None, r_mult=0.25)
        self.assertFalse(res['censored_at_end'])
        self.assertAlmostEqual(res['land_pts'], 60.0)
        self.assertEqual(res['land_struct'], 'OPP_PDVA_EDGE')

        # With larger ADR20=300 (X=75), 35-pt pullback does NOT confirm reversal -> censored!
        res2 = SCL.compute_landing_and_return(b, t_start, t_end, sess_end, 20000.0, 1, 300.0, 10.0, prior_va, None, None, r_mult=0.25)
        self.assertTrue(res2['censored_at_end'])

        # Below hr-044 floor (max(10, 0.05*300)=15): +8 pt move -> BELOW_FLOOR
        b_small = _make_synthetic_day('2026-10-15', base_px=20000.0)
        b_small['high'][70] = 20008.0
        res3 = SCL.compute_landing_and_return(b_small, t_start, t_end, sess_end, 20000.0, 1, 300.0, 10.0, prior_va, None, None, r_mult=0.25)
        self.assertEqual(res3['land_struct'], 'BELOW_FLOOR')

    def test_early_close_and_sealed_guard(self):
        ec = SCL.load_early_close_map('2026-06-01', '2026-11-30')
        self.assertIsNone(ec.get('2026-07-02'))   # J157 calendar fix: NQ traded a full day on 2026-07-02 (not an early close)
        self.assertEqual(ec.get('2026-11-27'), 780)
        end_ec = SCL.session_end_unix_sec('2026-11-27', 'RTH', ec)
        end_reg = SCL.session_end_unix_sec('2026-07-01', 'RTH', ec)
        self.assertEqual(dt.datetime.fromtimestamp(end_ec, tz=SCL.ET).hour, 13)
        self.assertEqual(dt.datetime.fromtimestamp(end_reg, tz=SCL.ET).hour, 16)

        with self.assertRaises(ValueError):
            SCL.assert_non_sealed_and_pre_cutoff(['2025-06-01'], 'test')
        with self.assertRaises(ValueError):
            SCL.assert_non_sealed_and_pre_cutoff(['2026-11-27'], 'test')


if __name__ == '__main__':
    unittest.main(verbosity=2)
