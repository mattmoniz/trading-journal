#!/usr/bin/env python3
"""Unit & causality tests for J115 Triggered Standard-Deviation Time Exits:
1. Lookahead poison on sigma_elapsed: bars at/after floor_min(t) cannot alter
   sigma_elapsed(t), R_mfe(t), or trigger decisions.
2. Causal denominator & A-threshold test: poisoning future trades (>= dec_t) and
   future bars (>= dec_t) cannot alter X_A(u, d, k) or D(u, d).
3. Same-population check: descriptive landmark comparison uses identical open B0 trades.
4. B0 parity: simulate_book_landmark matches tournament.simulate_book with 0 mismatches.
5. Placebo reproducibility & matched count: deterministic across seeds and closes exact K
   open trades per (half, sess) with identical DD-baseline stats.
"""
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
import sigma_time_exit_analysis as STEA  # noqa: E402
import store  # noqa: E402
import time_in_trade_engine as TITE  # noqa: E402


def _build_synthetic_ticks(day_str, price_fn, start_min=570, end_min=720):
    open_us = store.session_open_utc_us(day_str)
    base_dt = dt.datetime.fromisoformat(day_str)
    secs, pxs, sizes = [], [], []
    for m in range(start_min, end_min + 1):
        hh, mm = divmod(m, 60)
        for s_off in (0, 10, 20, 30, 40, 50):
            t_dt = base_dt.replace(hour=hh, minute=mm, second=s_off, tzinfo=FSE.ET)
            sec = (t_dt.timestamp() * 1_000_000.0 - open_us) / 1e6
            secs.append(sec)
            pxs.append(float(price_fn(m, s_off)))
            sizes.append(10.0)
    return {
        'sec': np.array(secs, dtype=float),
        'px': np.array(pxs, dtype=float),
        'size': np.array(sizes, dtype=float),
        'open_us': open_us,
        'sess_close_s': float((store.session_close_utc_us(day_str) - open_us) / 1e6),
    }


def _make_fire_df(specs):
    rows = []
    for idx, sp in enumerate(specs, start=1):
        d, f_hm, e_hm, st, bc, is_long, epx, lo, hi, stp, tgt, y, t_ent_hm, t_ex_hm = sp
        open_us = store.session_open_utc_us(d)
        t_ent_s = FSE.ts_ns_to_session_sec(pd.Timestamp(f'{d} {t_ent_hm}').value, open_us)
        t_ex_s = FSE.ts_ns_to_session_sec(pd.Timestamp(f'{d} {t_ex_hm}').value, open_us)
        dr = 'LONG' if is_long == 1 else 'SHORT'
        rows.append({
            'id': idx,
            'eff_session_date': d,
            'session_date': d,
            'trade_date': d,
            'fired_at': f'{d} {f_hm}',
            'expires_at': f'{d} 15:55:00',
            'fired_ts': pd.Timestamp(f'{d} {f_hm}'),
            'exit_abs': pd.Timestamp(f'{d} {t_ex_hm}'),
            'session': 'RTH',
            'sess': 'RTH',
            'is_rth': True,
            'setup_type': st,
            'bet_class': bc,
            'switching_family': f'LEVEL|{bc}',
            'style_group': 'FADE',
            'unit_dir': f'LEVEL|{bc}|{dr}|RTH',
            'is_long': is_long,
            'entry_zone_low': float(lo),
            'entry_zone_high': float(hi),
            'stop_level': float(stp),
            't1_level': float(tgt),
            'delay_s_LIVE': 0.0,
            'filled_LIVE': True,
            'entry_LIVE': float(epx),
            't_entry_LIVE': float(t_ent_s),
            't_exit_LIVE': float(t_ex_s),
            'mae_pts_LIVE': 5.0,
            'outcome_LIVE': 'TARGET_HIT' if y > 0 else 'STOP_HIT',
            'y': float(y),
            'dollars_LIVE': float(y),
            'sim_exit_model': 'STOP_TARGET_EXPIRY',
            'env_pct': 0.8,
            'sig_class_mix': 'RUN_OVER' if y < -500 else ('FAIR-FIGHT' if y < 0 else 'WORKED'),
        })
    return pd.DataFrame(rows).sort_values(['eff_session_date', 'fired_ts', 'id']).reset_index(drop=True)


class TestSigmaTimeExit(unittest.TestCase):
    def test_lookahead_poison_sigma_elapsed_at_floor_t(self):
        """Bars at/after floor_min(t) cannot alter sigma_elapsed(t) or crossing before t."""
        d = '2026-08-14'
        bar_rows = []
        # Alternating +-1 pt close from 09:55..10:30 so each 1-min move = 1.0 pt
        for m in range(595, 631):
            hh, mm = divmod(m, 60)
            c = 5000.0 + (1.0 if m % 2 == 0 else 0.0)
            bar_rows.append({
                'ts': pd.Timestamp(f'{d} {hh:02d}:{mm:02d}:00'),
                'open': c, 'high': c + 0.5, 'low': c - 0.5, 'close': c,
            })
        bars_clean = pd.DataFrame(bar_rows)
        bars_poison = bars_clean.copy()
        # Entry 10:00:00; 10 bars (10:00..10:09) => S = 10.0 pts -> t_trig = 10:10:00 (floor_min(t_trig) = 10:10:00)
        mask_p = bars_poison['ts'] >= pd.Timestamp(f'{d} 10:10:00')
        bars_poison.loc[mask_p, 'close'] = 9999.0
        bars_poison.loc[mask_p, 'high'] = 9999.0
        bars_poison.loc[mask_p, 'low'] = 1000.0

        df = _make_fire_df([
            (d, '10:00:00', '11:00:00', 'PD_VAL_FADE_LONG', 'VALUE_FADE', 1, 5000.0, 4990.0, 5010.0, 4980.0, 5040.0, 80.0, '10:00:00', '10:30:00'),
        ])
        tc = FSE.TickSessionCache(loader_fn=lambda day: _build_synthetic_ticks(day, lambda m, s: 5000.0, start_min=595, end_min=640))
        rec = FSE.prepare_fire_records(df, tc)[0]

        c_clean = STE.find_vol_clock_crossings(rec, d_pts=10.0, bar_idx=STE.build_vol_clock_bar_index(bars_clean), k_values=(1.0,))
        c_poison = STE.find_vol_clock_crossings(rec, d_pts=10.0, bar_idx=STE.build_vol_clock_bar_index(bars_poison), k_values=(1.0,))

        self.assertIn(1.0, c_clean)
        self.assertEqual(c_clean[1.0]['t_ns'], int(pd.Timestamp(f'{d} 10:10:00').value))
        self.assertAlmostEqual(c_clean[1.0]['sigma_elapsed'], 1.0, places=6)
        self.assertEqual(c_clean[1.0]['t_ns'], c_poison[1.0]['t_ns'])
        self.assertEqual(c_clean[1.0]['sigma_elapsed'], c_poison[1.0]['sigma_elapsed'])
        self.assertEqual(c_clean[1.0]['r_mfe'], c_poison[1.0]['r_mfe'])

    def test_causal_denominator_and_a_threshold_no_future_leak(self):
        """X_A(u, d, k) and D(u, d) must use ONLY prior closed trades & bars < dec_t(d, sess)."""
        days = [f'2026-08-{3 + i:02d}' for i in range(12)]
        specs = []
        bar_rows = []
        for idx_d, d in enumerate(days):
            # Vary hold times (10..40 min) so sample SD > 0
            hold_m = 10 + (idx_d % 4) * 10
            ex_min = 600 + hold_m
            ex_hh, ex_mm = divmod(ex_min, 60)
            specs.append((
                d, '10:00:00', '12:00:00', 'PD_VAL_FADE_LONG', 'VALUE_FADE',
                1, 5000.0, 4990.0, 5010.0, 4980.0, 5040.0, 40.0, '10:00:00', f'{ex_hh:02d}:{ex_mm:02d}:00',
            ))
            for m in range(570, 680):
                hh, mm = divmod(m, 60)
                c = 5000.0 + (2.0 if m % 2 == 0 else 0.0)
                bar_rows.append({'ts': pd.Timestamp(f'{d} {hh:02d}:{mm:02d}:00'), 'open': c, 'high': c + 1.0, 'low': c - 1.0, 'close': c})

        df_clean = _make_fire_df(specs)
        df_poison = df_clean.copy()
        # Poison day 11's hold time & day 11 bars (>= dec_t(day 11, RTH) = 09:30)
        df_poison.loc[df_poison['eff_session_date'] == days[11], 't_exit_LIVE'] += 36000.0
        df_poison.loc[df_poison['eff_session_date'] == days[11], 'exit_abs'] = pd.Timestamp(f'{days[11]} 15:50:00')

        bars_clean = pd.DataFrame(bar_rows)
        bars_poison = bars_clean.copy()
        bars_poison.loc[bars_poison['ts'] >= pd.Timestamp(f'{days[11]} 09:30:00'), 'close'] = 12345.0

        tc = FSE.TickSessionCache(loader_fn=lambda day: _build_synthetic_ticks(day, lambda m, s: 5000.0, start_min=570, end_min=680))

        a_c = STE.compute_causal_sigma_hold_by_day(df_clean, days, tc)
        a_p = STE.compute_causal_sigma_hold_by_day(df_poison, days, tc)
        b_c = STE.compute_causal_vol_clock_denom_by_day(df_clean, days, tc, STE.build_vol_clock_bar_index(bars_clean))
        b_p = STE.compute_causal_vol_clock_denom_by_day(df_poison, days, tc, STE.build_vol_clock_bar_index(bars_poison))

        udir = 'LEVEL|VALUE_FADE|LONG|RTH'
        self.assertIsNotNone(a_c[(udir, days[11], 1.0)][0])
        self.assertAlmostEqual(a_c[(udir, days[11], 1.0)][0], a_p[(udir, days[11], 1.0)][0], places=8)
        self.assertIsNotNone(b_c[(udir, days[11])]['d_pts'])
        self.assertAlmostEqual(b_c[(udir, days[11])]['d_pts'], b_p[(udir, days[11])]['d_pts'], places=8)

    def test_same_population_descriptive_and_b0_parity(self):
        """Descriptive landmark uses exact same B0 open trade set and simulate_book_landmark matches FSE."""
        days = ['2026-08-03', '2026-08-04']
        df = _make_fire_df([
            (days[0], '09:40:00', '11:00:00', 'PD_VAL_FADE_LONG', 'VALUE_FADE', 1, 5000.0, 4990.0, 5010.0, 4980.0, 5040.0, 40.0, '09:40:00', '10:30:00'),
            (days[1], '10:00:00', '11:00:00', 'PD_VAL_FADE_LONG', 'VALUE_FADE', 1, 5000.0, 4990.0, 5010.0, 4980.0, 5040.0, -30.0, '10:00:00', '10:15:00'),
        ])
        day_mask = np.ones(len(df), dtype=bool)
        day_reasons = np.full(len(df), 'TAKEN', dtype=object)
        blind_mask = np.zeros(len(df), dtype=bool)
        sig_cls = df['sig_class_mix'].tolist()

        tc = FSE.TickSessionCache(loader_fn=lambda d: _build_synthetic_ticks(d, lambda m, s: 5001.0, start_min=570, end_min=680))
        recs = FSE.prepare_fire_records(df, tc)
        bar_idx = STE.build_vol_clock_bar_index(pd.DataFrame([
            {'ts': pd.Timestamp(f'{d} {570 // 60:02d}:{m % 60:02d}:00' if m < 600 else f'{d} {m // 60:02d}:{m % 60:02d}:00'),
             'open': 5000.0, 'high': 5002.0, 'low': 4999.0, 'close': 5000.0 + (m % 2)}
            for d in days for m in range(570, 660)
        ]))
        res_fse = FSE.simulate_book_with_exits(df, recs, day_mask, day_reasons, blind_mask, sig_cls, tc, bar_idx, mode='BASELINE')
        res_lm = TITE.simulate_book_landmark(recs, day_mask, day_reasons, blind_mask, sig_cls)
        self.assertEqual(list(res_lm['taken']), list(res_fse['taken']))
        self.assertEqual(list(res_lm['eff_pnl']), list(res_fse['eff_pnl']))

        ex_lk = {0: (10.0, recs[0]['et_exit_ns'] - 600 * 10**9, recs[0]['orig_book_exit_ns'], 2.0, True)}
        st_lk = {0: {'elapsed_min': 20.0, 'r_mfe': 0.05}}
        desc = STEA._describe_landmark_set(recs, res_lm['taken'], ex_lk, st_lk, {'T1': {days[0]}, 'T2': {days[1]}, 'T3': set()}, 'TEST', 123)
        self.assertEqual(desc['POOLED']['n'], 1)
        self.assertAlmostEqual(desc['POOLED']['total_vh'], 30.0, places=4)

        # Head-to-head union handling when B and L60 touch disjoint trades
        hh = STEA._head_to_head_vs_l60(
            'B_TEST',
            res_lm['taken'],
            {0: (10.0, recs[0]['et_exit_ns'] - 600 * 10**9, recs[0]['orig_book_exit_ns'], 2.0, True)},
            {1: (-10.0, recs[1]['et_exit_ns'] - 300 * 10**9, recs[1]['orig_book_exit_ns'], 2.0, True)},
            recs,
        )
        self.assertEqual(hh['n_union'], 2)
        self.assertAlmostEqual(hh['union_rule_stats']['delta'], -30.0, places=4)
        self.assertAlmostEqual(hh['union_l60_stats']['delta'], 20.0, places=4)

    def test_placebo_reproducibility_and_matched_count(self):
        """200-seed (or N-seed) placebo is deterministic and closes exact K trades per (half, sess)."""
        days = ['2026-08-03', '2026-08-04', '2026-10-14', '2026-10-15', '2026-10-16']
        specs = []
        for idx, d in enumerate(days):
            specs.append((d, '09:40:00', '12:00:00', 'PD_VAL_FADE_LONG', 'VALUE_FADE', 1, 5000.0, 4990.0, 5010.0, 4980.0, 5040.0, -40.0 if idx % 2 == 0 else 60.0, '09:40:00', '10:30:00'))
            specs.append((d, '11:00:00', '13:00:00', 'PD_VAH_FADE_SHORT', 'VALUE_FADE', -1, 5000.0, 4990.0, 5010.0, 5020.0, 4960.0, 55.0, '11:00:00', '11:50:00'))
        df = _make_fire_df(specs)
        day_mask = np.ones(len(df), dtype=bool)
        day_reasons = np.full(len(df), 'TAKEN', dtype=object)
        blind_mask = np.zeros(len(df), dtype=bool)
        sig_cls = df['sig_class_mix'].tolist()

        tc = FSE.TickSessionCache(loader_fn=lambda d: _build_synthetic_ticks(d, lambda m, s: 5001.0, start_min=575, end_min=760))
        recs = FSE.prepare_fire_records(df, tc)
        b0_res = TITE.simulate_book_landmark(recs, day_mask, day_reasons, blind_mask, sig_cls)

        mae_cache = {}
        exit_lookup = {}
        for idx, r in enumerate(recs):
            t_l = r['et_entry_ns'] + 15 * FSE.NS_PER_MIN
            if t_l < r['et_exit_ns']:
                ex_bar = FSE.next_bar_open_ns(t_l)
                new_y, new_et, new_bk, _, new_mae, mod = TITE.resim_exit_with_mae(tc, mae_cache, r, ex_bar)
                if mod:
                    exit_lookup[idx] = (new_y, new_et, new_bk, new_mae, mod)

        rule_exit_map = {idx: exit_lookup[idx] for idx in (0, 4, 6)}
        rule_res = TITE.simulate_book_landmark(recs, day_mask, day_reasons, blind_mask, sig_cls, early_exit_map=rule_exit_map)

        p1 = STEA.run_matched_placebo_with_dd(recs, day_mask, day_reasons, blind_mask, sig_cls, b0_res, rule_res, exit_lookup, n_seeds=10, seed_base=999, seed_tag=3)
        p2 = STEA.run_matched_placebo_with_dd(recs, day_mask, day_reasons, blind_mask, sig_cls, b0_res, rule_res, exit_lookup, n_seeds=10, seed_base=999, seed_tag=3)
        self.assertEqual(p1['h2_deltas'], p2['h2_deltas'])
        self.assertEqual(p1['all_median_dd_diff'], p2['all_median_dd_diff'])
        self.assertEqual(p1['rule_h2_exits'], 2)
        self.assertEqual(p1['placebo_mean_h2_exits'], 2.0)


if __name__ == '__main__':
    unittest.main()
