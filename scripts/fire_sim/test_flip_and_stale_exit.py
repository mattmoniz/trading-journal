#!/usr/bin/env python3
"""Unit tests for J110 flip_stale_engine.py and flip_and_stale_exit.py:
1. Lookahead poison test: future 1-min bars and future session outcomes must not change past exit/flip or causal X.
2. MTM causality test: MTM at time t uses ONLY 1-minute bars with ts <= floor(t) - 1 min (cv-118).
3. Next-bar-open market exit fill test: market exit decided at t fills at next bar's open tick - 1 tick slip, $2 RT, $2/pt.
4. B0 parity test: baseline mode reproduces tournament.simulate_book(DEFAULT_CHAMPION_SPEC) with 0 mismatches.
5. Placebo reproducibility test: deterministic 200-seed (or N-seed) placebos for Test 1 & Test 2.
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

import flip_and_stale_exit as FSE_RUN  # noqa: E402
import flip_stale_engine as FSE  # noqa: E402
import store  # noqa: E402
import tournament as T  # noqa: E402


def _build_synthetic_ticks(day_str, price_fn, start_min=570, end_min=660):
    """Build synthetic session ticks every 10s between start_min and end_min ET."""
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
    """Build synthetic fires DataFrame matching tournament + FSE schema."""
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
            'outcome_LIVE': 'TARGET_HIT' if y > 0 else 'STOP_HIT',
            'y': float(y),
            'dollars_LIVE': float(y),
            'sim_exit_model': 'STOP_TARGET_EXPIRY',
            'env_pct': 0.8,
            'sig_class_mix': 'RUN_OVER' if y < -500 else ('FAIR-FIGHT' if y < 0 else 'WORKED'),
        })
    return pd.DataFrame(rows).sort_values(['eff_session_date', 'fired_ts', 'id']).reset_index(drop=True)


class TestFlipAndStaleExit(unittest.TestCase):
    def test_mtm_strictly_before_floor_minute_and_next_bar_open_fill(self):
        # Trade enters LONG at 10:00:10 at 5000.0. Decision arrives at t = 10:05:15.
        # Bar 10:04:00 close = 4995.0 (underwater: -$10). Bar 10:05:00 close = 5020.0 (MUST BE IGNORED by MTM!).
        # Next bar open at 10:06:00 has tick price = 5010.0 -> exit fill = 5010.0 - 0.25 (1 tick slip) = 5009.75.
        # Dollars = (5009.75 - 5000.0) * 2 - 2 = +17.50.
        bars = pd.DataFrame([
            {'ts': pd.Timestamp('2026-08-10 10:03:00'), 'open': 5000.0, 'close': 5001.0},
            {'ts': pd.Timestamp('2026-08-10 10:04:00'), 'open': 5000.0, 'close': 4995.0},
            {'ts': pd.Timestamp('2026-08-10 10:05:00'), 'open': 4996.0, 'close': 5020.0},
            {'ts': pd.Timestamp('2026-08-10 10:06:00'), 'open': 5010.0, 'close': 5012.0},
        ])
        bar_idx = FSE.build_bar_index(bars)
        t_dec_ns = pd.Timestamp('2026-08-10 10:05:15').value
        mtm = FSE.causal_mtm_dollars(bar_idx, t_dec_ns, 5000.0, 1.0)
        self.assertAlmostEqual(mtm, -10.0, places=6)

        # Poison 10:05:00 and 10:06:00 bars: MTM at 10:05:15 must be identical
        bars_p = bars.copy()
        bars_p.loc[bars_p['ts'] >= pd.Timestamp('2026-08-10 10:05:00'), 'close'] = 9999.0
        bar_idx_p = FSE.build_bar_index(bars_p)
        self.assertAlmostEqual(FSE.causal_mtm_dollars(bar_idx_p, t_dec_ns, 5000.0, 1.0), -10.0, places=6)

        # Next bar open timestamp
        ex_bar_ns = FSE.next_bar_open_ns(t_dec_ns)
        self.assertEqual(pd.Timestamp(ex_bar_ns, unit='ns'), pd.Timestamp('2026-08-10 10:06:00'))

        # Tick simulation at next bar open (5010.0 -> 5009.75 -> +17.50)
        def pfn(m, s):
            if m < 606:
                return 5000.0
            return 5010.0 + s * 0.01

        tsess = _build_synthetic_ticks('2026-08-10', pfn, start_min=599, end_min=615)
        tcache = FSE.TickSessionCache(loader_fn=lambda d: tsess)
        df = _make_fire_df([
            ('2026-08-10', '10:00:10', '10:30:00', 'PD_VAL_FADE_LONG', 'VALUE_FADE', 1, 5000.25, 4990.0, 5010.0, 4980.0, 5030.0, 50.0, '10:00:10', '10:25:00'),
        ])
        recs = FSE.prepare_fire_records(df, tcache)
        new_y, new_et_ex, _, new_out, mod = tcache.resim_exit(recs[0], ex_bar_ns)
        self.assertTrue(mod)
        self.assertEqual(new_out, 'TIME_EXPIRED')
        # Entry at 10:00:10 = 5000.0 + 0.25 = 5000.25; exit at 10:06:00 = 5010.0 - 0.25 = 5009.75
        self.assertAlmostEqual(new_y, (5009.75 - 5000.25) * 2.0 - 2.0, places=6)
        self.assertEqual(pd.Timestamp(new_et_ex, unit='ns'), pd.Timestamp('2026-08-10 10:06:00'))

    def test_lookahead_poison_flip_and_causal_stale_x(self):
        # 12 days: days 0..9 build causal X (~10 min); day 10 is evaluated; day 11 is poisoned.
        specs = []
        days = [f'2026-08-{3 + i:02d}' for i in range(12)]
        for idx_d, d in enumerate(days):
            if idx_d < 10:
                specs.append((d, '09:40:00', '09:50:00', 'PD_VAL_FADE_LONG', 'VALUE_FADE', 1, 5000.25, 4990.0, 5010.0, 4980.0, 5020.0, 30.0, '09:40:00', '09:50:00'))
            else:
                # Day 10 & Day 11: Long trade at 09:40:00..10:15:00; Opposite Short fire at 09:45:10
                y_l = 40.0 if idx_d == 10 else -900.0
                y_s = 25.0 if idx_d == 10 else 900.0
                specs.append((d, '09:40:00', '10:15:00', 'PD_VAL_FADE_LONG', 'VALUE_FADE', 1, 5000.25, 4990.0, 5010.0, 4980.0, 5020.0, y_l, '09:40:00', '10:15:00'))
                specs.append((d, '09:45:10', '10:05:00', 'PD_VAH_FADE_SHORT', 'VALUE_FADE', -1, 4994.75, 4985.0, 5005.0, 5015.0, 4975.0, y_s, '09:45:10', '10:05:00'))

        df_base = _make_fire_df(specs)
        df_pois = df_base.copy()
        df_pois.loc[df_pois['eff_session_date'] == days[11], 'y'] *= -5.0
        df_pois.loc[df_pois['eff_session_date'] == days[11], 'dollars_LIVE'] *= -5.0
        df_pois.loc[df_pois['eff_session_date'] == days[11], 't_exit_LIVE'] += 3600.0

        x_base = FSE.compute_causal_stale_x_by_day(df_base, days, quantiles=(0.50, 0.75, 0.90))
        x_pois = FSE.compute_causal_stale_x_by_day(df_pois, days, quantiles=(0.50, 0.75, 0.90))
        self.assertEqual(x_base[('LEVEL|VALUE_FADE|LONG|RTH', days[10], 0.50)][0], 10.0)
        self.assertEqual(x_base[('LEVEL|VALUE_FADE|LONG|RTH', days[10], 0.50)], x_pois[('LEVEL|VALUE_FADE|LONG|RTH', days[10], 0.50)])

        # Bars for day 10 and day 11
        bar_rows = []
        for d in days:
            for m in range(570, 625):
                hh, mm = divmod(m, 60)
                cl = 4995.0 if m == 584 else 5005.0
                bar_rows.append({'ts': pd.Timestamp(f'{d} {hh:02d}:{mm:02d}:00'), 'open': 5000.0, 'close': cl})
        bars_base = pd.DataFrame(bar_rows)
        bars_pois = bars_base.copy()
        # Poison bars at/after 09:45:00 on day 10 AND all bars on day 11
        bars_pois.loc[bars_pois['ts'] >= pd.Timestamp(f'{days[10]} 09:45:00'), 'close'] = 5500.0

        def tick_loader(d):
            return _build_synthetic_ticks(d, lambda m, s: 4996.0 if m >= 586 else 5000.0, start_min=575, end_min=620)

        all_m = np.ones(len(df_base), dtype=bool)
        all_r = np.full(len(df_base), 'TAKEN', dtype=object)
        bl_m = np.zeros(len(df_base), dtype=bool)
        sc_list = df_base['sig_class_mix'].tolist()

        tc1 = FSE.TickSessionCache(loader_fn=tick_loader)
        r1 = FSE.simulate_book_with_exits(
            df_base, FSE.prepare_fire_records(df_base, tc1), all_m, all_r, bl_m, sc_list,
            tc1, FSE.build_bar_index(bars_base), mode='F1', use_offday=False,
        )
        tc2 = FSE.TickSessionCache(loader_fn=tick_loader)
        r2 = FSE.simulate_book_with_exits(
            df_pois, FSE.prepare_fire_records(df_pois, tc2), all_m, all_r, bl_m, sc_list,
            tc2, FSE.build_bar_index(bars_pois), mode='F1', use_offday=False,
        )
        pre_mask = (df_base['eff_session_date'] <= days[10]).values
        self.assertEqual(list(r1['taken'][pre_mask]), list(r2['taken'][pre_mask]))
        self.assertEqual(list(r1['eff_pnl'][pre_mask]), list(r2['eff_pnl'][pre_mask]))

    def test_b0_parity_exact(self):
        specs = [
            ('2026-08-03', '09:35:00', '09:50:00', 'PD_VAL_FADE_LONG', 'VALUE_FADE', 1, 5000.0, 4990.0, 5010.0, 4980.0, 5020.0, 100.0, '09:35:00', '09:50:00'),
            ('2026-08-03', '09:40:00', '09:45:00', 'OR5_LOW_FADE_LONG', 'VALUE_FADE', 1, 5002.0, 4990.0, 5010.0, 4980.0, 5020.0, -80.0, '09:40:00', '09:45:00'),
            ('2026-08-03', '10:00:00', '10:15:00', 'AMT_TELL_LONG', 'AMT_TELL', 1, 5010.0, 5000.0, 5020.0, 4990.0, 5030.0, 150.0, '10:00:00', '10:15:00'),
            ('2026-08-03', '10:05:00', '10:20:00', 'VACUUM_EXP_LONG', 'VACUUM_EXP', 1, 5012.0, 5000.0, 5020.0, 4990.0, 5030.0, -60.0, '10:05:00', '10:20:00'),
            ('2026-08-04', '09:40:00', '10:00:00', 'PD_VAL_FADE_LONG', 'VALUE_FADE', 1, 5020.0, 5010.0, 5030.0, 5000.0, 5040.0, -1100.0, '09:40:00', '10:00:00'),
            ('2026-08-04', '10:10:00', '10:20:00', 'PD_VAL_FADE_LONG', 'VALUE_FADE', 1, 5025.0, 5015.0, 5035.0, 5005.0, 5045.0, 200.0, '10:10:00', '10:20:00'),
        ]
        df = _make_fire_df(specs)
        all_days = sorted(df['eff_session_date'].unique())
        unit_stats = T.compute_causal_unit_stats_by_day(df, all_days, prop_risk_limit=T.PROP_RISK_LIMIT_USD)
        b0_taken, b0_reasons = T.simulate_book(df, all_days, T.DEFAULT_CHAMPION_SPEC, unit_stats, return_reasons=True)
        day_m, day_r = T._compute_day_gate_and_reasons(df, all_days, 's2', None)
        tc = FSE.TickSessionCache(loader_fn=lambda d: None)
        recs = FSE.prepare_fire_records(df, tc)
        sim_b0 = FSE.simulate_book_with_exits(
            df, recs, day_m, day_r, np.zeros(len(df), dtype=bool),
            df['sig_class_mix'].tolist(), tc, FSE.build_bar_index(None), mode='BASELINE', use_offday=True,
        )
        self.assertEqual(int(np.sum(sim_b0['taken'] != b0_taken)), 0)
        self.assertEqual(list(sim_b0['reasons']), list(b0_reasons))

    def test_placebo_reproducibility(self):
        specs = []
        days = [f'2026-08-{3 + i:02d}' for i in range(12)]
        for idx_d, d in enumerate(days):
            specs.append((d, '09:40:00', '10:00:00', 'PD_VAL_FADE_LONG', 'VALUE_FADE', 1, 5000.25, 4990.0, 5010.0, 4980.0, 5020.0, 25.0, '09:40:00', '10:00:00'))
            specs.append((d, '09:45:00', '10:05:00', 'PD_VAH_FADE_SHORT', 'VALUE_FADE', -1, 4994.75, 4985.0, 5005.0, 5015.0, 4975.0, -15.0, '09:45:00', '10:05:00'))
        df = _make_fire_df(specs)
        days_u = sorted(df['eff_session_date'].unique())
        bars = pd.DataFrame([
            {'ts': pd.Timestamp(f'{d} 09:44:00'), 'open': 5000.0, 'close': 4995.0} for d in days_u
        ])
        bar_idx = FSE.build_bar_index(bars)
        tc = FSE.TickSessionCache(loader_fn=lambda d: _build_synthetic_ticks(d, lambda m, s: 4997.0, start_min=575, end_min=615))
        recs = FSE.prepare_fire_records(df, tc)
        all_m = np.ones(len(df), dtype=bool)
        all_r = np.full(len(df), 'TAKEN', dtype=object)
        bl_m = np.zeros(len(df), dtype=bool)
        sc_list = df['sig_class_mix'].tolist()

        base_res = FSE.simulate_book_with_exits(df, recs, all_m, all_r, bl_m, sc_list, tc, bar_idx, mode='BASELINE', use_offday=False)
        f1_res = FSE.simulate_book_with_exits(df, recs, all_m, all_r, bl_m, sc_list, tc, bar_idx, mode='F1', use_offday=False)

        p1a = FSE_RUN.run_test1_placebo(df, recs, all_m, all_r, bl_m, sc_list, tc, bar_idx, f1_res, base_res, include_new_entry=True, use_offday=False, n_seeds=20, seed_base=12345)
        p1b = FSE_RUN.run_test1_placebo(df, recs, all_m, all_r, bl_m, sc_list, tc, bar_idx, f1_res, base_res, include_new_entry=True, use_offday=False, n_seeds=20, seed_base=12345)
        self.assertEqual(p1a, p1b)

        x_map = FSE.compute_causal_stale_x_by_day(df, days_u, quantiles=(0.50,))
        t1_res = FSE.simulate_book_with_exits(df, recs, all_m, all_r, bl_m, sc_list, tc, bar_idx, mode='T1', use_offday=False, stale_x_map=x_map, stale_q=0.50)
        p2a = FSE_RUN.run_test2_placebo(df, recs, all_m, all_r, bl_m, sc_list, tc, bar_idx, x_map, 0.50, 'T1', t1_res, base_res, use_offday=False, n_seeds=20, seed_base=54321)
        p2b = FSE_RUN.run_test2_placebo(df, recs, all_m, all_r, bl_m, sc_list, tc, bar_idx, x_map, 0.50, 'T1', t1_res, base_res, use_offday=False, n_seeds=20, seed_base=54321)
        self.assertEqual(p2a, p2b)

    def test_stale_exit_t1_t2_and_lookahead_poison(self):
        # 10 warmup days with 5-min holds -> causal X=5.0m; day 11 trade enters 10:00:00..10:20:00 (+$38).
        # At t_stale = 10:05:00, MTM bar is 10:04:00 (ts <= floor(10:05) - 1m).
        # If 10:04:00 close = 5005.0 (MTM > 0), T2 keeps trade (+38), T1 exits at 10:06:00 open.
        # Poisoning 10:05:00 bar close to 4900.0 must NOT trigger T2!
        days = [f'2026-08-{3 + i:02d}' for i in range(11)]
        specs = []
        for idx_d, d in enumerate(days):
            if idx_d < 10:
                specs.append((d, '10:00:00', '10:05:00', 'PD_VAL_FADE_LONG', 'VALUE_FADE', 1, 5000.25, 4990.0, 5010.0, 4980.0, 5020.0, 20.0, '10:00:00', '10:05:00'))
            else:
                specs.append((d, '10:00:00', '10:20:00', 'PD_VAL_FADE_LONG', 'VALUE_FADE', 1, 5000.25, 4990.0, 5010.0, 4980.0, 5020.0, 38.0, '10:00:00', '10:20:00'))
        df = _make_fire_df(specs)
        x_map = FSE.compute_causal_stale_x_by_day(df, days, quantiles=(0.50,))
        self.assertEqual(x_map[('LEVEL|VALUE_FADE|LONG|RTH', days[10], 0.50)][0], 5.0)

        bars_clean = pd.DataFrame([
            {'ts': pd.Timestamp(f'{days[10]} 10:04:00'), 'open': 5002.0, 'close': 5005.0},
            {'ts': pd.Timestamp(f'{days[10]} 10:05:00'), 'open': 5005.0, 'close': 5006.0},
        ])
        bars_pois = pd.DataFrame([
            {'ts': pd.Timestamp(f'{days[10]} 10:04:00'), 'open': 5002.0, 'close': 5005.0},
            {'ts': pd.Timestamp(f'{days[10]} 10:05:00'), 'open': 5005.0, 'close': 4900.0},
        ])
        tc = FSE.TickSessionCache(loader_fn=lambda d: _build_synthetic_ticks(d, lambda m, s: 5004.0 if m >= 606 else 5000.0, start_min=599, end_min=625))
        recs = FSE.prepare_fire_records(df, tc)
        all_m = np.ones(len(df), dtype=bool)
        all_r = np.full(len(df), 'TAKEN', dtype=object)
        bl_m = np.zeros(len(df), dtype=bool)
        sc_list = df['sig_class_mix'].tolist()

        r_t1 = FSE.simulate_book_with_exits(df, recs, all_m, all_r, bl_m, sc_list, tc, FSE.build_bar_index(bars_clean), mode='T1', use_offday=False, stale_x_map=x_map, stale_q=0.50)
        r_t2_clean = FSE.simulate_book_with_exits(df, recs, all_m, all_r, bl_m, sc_list, tc, FSE.build_bar_index(bars_clean), mode='T2', use_offday=False, stale_x_map=x_map, stale_q=0.50)
        r_t2_pois = FSE.simulate_book_with_exits(df, recs, all_m, all_r, bl_m, sc_list, tc, FSE.build_bar_index(bars_pois), mode='T2', use_offday=False, stale_x_map=x_map, stale_q=0.50)

        # Day 10 trade is index 10: T1 exits at 10:06:00 (5004.0 - 0.25 = 5003.75 -> (5003.75-5000.25)*2-2 = +5.0)
        self.assertAlmostEqual(float(r_t1['eff_pnl'][10]), 5.0, places=6)
        self.assertEqual(r_t1['stats']['later_winners_cut'], 1)
        # T2 sees 10:04:00 close = 5005.0 > entry 5000.25 (MTM > 0), so holds to +38.0 regardless of poisoned 10:05:00 bar
        self.assertAlmostEqual(float(r_t2_clean['eff_pnl'][10]), 38.0, places=6)
        self.assertAlmostEqual(float(r_t2_pois['eff_pnl'][10]), 38.0, places=6)


if __name__ == '__main__':
    unittest.main(verbosity=2)
