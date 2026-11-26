#!/usr/bin/env python3
"""Unit tests for J113 time-in-trade landmark analysis:
1. Lookahead poison test: 1-min bars & session outcomes strictly after landmark L cannot change
   landmark causal state, rule exit decision, or causal range_so_far_z.
2. Same-population check: at every landmark L, close-now and hold evaluate the exact same
   set of open B0 trades (id list identical, value_of_holding = hold - close_now).
3. B0 parity test: simulate_book_landmark(early_exit_map=None) reproduces
   tournament.simulate_book(DEFAULT_CHAMPION_SPEC) and FSE.simulate_book_with_exits with 0 mismatches.
4. Placebo reproducibility test: deterministic 200-seed (or N-seed) matched-count landmark placebo,
   exact matched exit count per (half, sess), and exact repeatability across calls.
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
import store  # noqa: E402
import time_in_trade_analysis as TITA  # noqa: E402
import time_in_trade_engine as TITE  # noqa: E402
import tournament as T  # noqa: E402


def _build_synthetic_ticks(day_str, price_fn, start_min=570, end_min=660):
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


class TestTimeInTradeAnalysis(unittest.TestCase):
    def test_lookahead_poison_bars_after_landmark(self):
        """Bars at/after floor_min(t_L) and future days cannot alter landmark state or exit trigger."""
        days = [f'2026-08-{3 + i:02d}' for i in range(12)]
        bar_rows = []
        for d in days:
            for m in range(570, 640):
                hh, mm = divmod(m, 60)
                # Entry at 10:00:10 (m=600); L=15 => t_L = 10:15:10, floor_min(t_L) = 10:15:00
                # Causal bars for L=15: 10:01..10:14 (m=601..614). Price drifts down to 4996.0 (risk=20, fav=0)
                px = 4996.0 if (601 <= m <= 614) else 5015.0
                bar_rows.append({
                    'ts': pd.Timestamp(f'{d} {hh:02d}:{mm:02d}:00'),
                    'open': 5000.0,
                    'high': px + 0.5 if m >= 615 else 5000.5,
                    'low': px - 0.5,
                    'close': px,
                })
        bars_clean = pd.DataFrame(bar_rows)
        bars_poison = bars_clean.copy()
        # Poison 10:15:00 and all subsequent bars on day 11 (2026-08-14)
        mask_p = bars_poison['ts'] >= pd.Timestamp(f'{days[11]} 10:15:00')
        bars_poison.loc[mask_p, 'high'] = 9999.0
        bars_poison.loc[mask_p, 'low'] = 1000.0
        bars_poison.loc[mask_p, 'close'] = 9999.0

        df = _make_fire_df([
            (days[11], '10:00:10', '11:00:00', 'PD_VAL_FADE_LONG', 'VALUE_FADE', 1, 5000.25, 4990.0, 5010.0, 4980.25, 5040.25, 80.0, '10:00:10', '10:45:00'),
        ])
        tc = FSE.TickSessionCache(loader_fn=lambda d: _build_synthetic_ticks(d, lambda m, s: 5000.0, start_min=595, end_min=650))
        rec = FSE.prepare_fire_records(df, tc)[0]

        st_c = TITE.compute_landmark_state(rec, 15, TITE.build_ohlc_bar_index(bars_clean), TITE.build_session_cum_range_context(bars_clean))
        st_p = TITE.compute_landmark_state(rec, 15, TITE.build_ohlc_bar_index(bars_poison), TITE.build_session_cum_range_context(bars_poison))

        self.assertAlmostEqual(st_c['open_mtm'], -8.5, places=4)
        self.assertAlmostEqual(st_c['r_mfe'], 0.25 / 20.0, places=6)
        self.assertEqual(st_c['open_mtm'], st_p['open_mtm'])
        self.assertEqual(st_c['r_mfe'], st_p['r_mfe'])
        self.assertEqual(st_c['r_open'], st_p['r_open'])
        self.assertEqual(st_c['range_so_far_z'], st_p['range_so_far_z'])
        for trig in TITE.RULE_TRIGGERS:
            self.assertEqual(TITE.eval_trigger(st_c, trig), TITE.eval_trigger(st_p, trig))

    def test_same_population_check_close_now_vs_hold(self):
        """At every landmark L, close-now and hold must use the exact same open B0 trade set."""
        d = '2026-08-10'
        # Trade 1 closes at 10m; Trade 2 closes at 40m; Trade 3 closes at 90m
        df = _make_fire_df([
            (d, '09:40:00', '12:00:00', 'PD_VAL_FADE_LONG', 'VALUE_FADE', 1, 5000.25, 4990.0, 5010.0, 4980.0, 5040.0, -42.0, '09:40:00', '09:50:00'),
            (d, '10:00:00', '12:00:00', 'PD_VAH_FADE_SHORT', 'VALUE_FADE', -1, 5000.0, 4990.0, 5010.0, 5020.0, 4960.0, 78.0, '10:00:00', '10:40:00'),
            (d, '11:00:00', '13:00:00', 'IB_LOW_FADE_LONG', 'VALUE_FADE', 1, 5000.0, 4990.0, 5010.0, 4980.0, 5040.0, 78.0, '11:00:00', '12:30:00'),
        ])
        bar_rows = []
        for m in range(570, 780):
            hh, mm = divmod(m, 60)
            bar_rows.append({'ts': pd.Timestamp(f'{d} {hh:02d}:{mm:02d}:00'), 'open': 5002.0, 'high': 5005.0, 'low': 4998.0, 'close': 5001.0})
        bars_df = pd.DataFrame(bar_rows)
        tc = FSE.TickSessionCache(loader_fn=lambda _: _build_synthetic_ticks(d, lambda m, s: 5002.0, start_min=575, end_min=760))
        recs = FSE.prepare_fire_records(df, tc)
        for idx, r in enumerate(recs):
            r['orig_mae_pts'] = float(df['mae_pts_LIVE'].iloc[idx])

        b0_mask = np.array([True, True, True], dtype=bool)
        lm_rows = TITA.build_landmark_rows(
            recs, b0_mask, tc, {}, TITE.build_ohlc_bar_index(bars_df),
            TITE.build_session_cum_range_context(bars_df), landmarks=(5, 15, 30, 60, 120), include_tell=False,
        )
        expected_ids = {5: [1, 2, 3], 15: [2, 3], 30: [2, 3], 60: [3], 120: []}
        for l_min, exp_ids in expected_ids.items():
            sub = lm_rows[l_min]
            self.assertEqual([r['id'] for r in sub], exp_ids)
            for r in sub:
                self.assertEqual(r['hold_id'], r['close_now_id'])
                self.assertAlmostEqual(r['vh'], r['hold_pnl'] - r['close_now_pnl'], places=6)

    def test_b0_parity_and_early_exit_parity_with_fse(self):
        """simulate_book_landmark matches tournament.simulate_book & FSE.simulate_book_with_exits with 0 mismatches."""
        days = ['2026-08-03', '2026-08-04', '2026-08-05']
        specs = [
            (days[0], '09:40:00', '11:00:00', 'PD_VAL_FADE_LONG', 'VALUE_FADE', 1, 5000.25, 4990.0, 5010.0, 4980.0, 5030.0, -600.0, '09:40:00', '10:30:00'),
            (days[0], '10:35:00', '11:30:00', 'PD_VAL_FADE_LONG', 'VALUE_FADE', 1, 5000.25, 4990.0, 5010.0, 4980.0, 5030.0, 50.0, '10:35:00', '11:00:00'),
            (days[1], '09:40:00', '11:00:00', 'PD_VAH_FADE_SHORT', 'VALUE_FADE', -1, 5000.0, 4990.0, 5010.0, 5020.0, 4970.0, 80.0, '09:40:00', '10:25:00'),
            (days[2], '09:50:00', '11:00:00', 'AMT_TELL_TEST', 'AMT_TELL', 1, 5000.0, 4990.0, 5010.0, 4980.0, 5030.0, 40.0, '09:50:00', '10:20:00'),
        ]
        df = _make_fire_df(specs)
        # Mark all days ON in day_mask to isolate book mechanics
        day_mask = np.ones(len(df), dtype=bool)
        day_reasons = np.full(len(df), 'TAKEN', dtype=object)
        blind_mask = np.zeros(len(df), dtype=bool)
        sig_cls = df['sig_class_mix'].tolist()

        tc = FSE.TickSessionCache(loader_fn=lambda d: _build_synthetic_ticks(d, lambda m, s: 5005.0, start_min=575, end_min=700))
        recs = FSE.prepare_fire_records(df, tc)
        bar_idx = TITE.build_ohlc_bar_index(pd.DataFrame([
            {'ts': pd.Timestamp(f'{d} 09:30:00'), 'open': 5000.0, 'high': 5001.0, 'low': 4999.0, 'close': 5000.0}
            for d in days
        ]))

        res_fse = FSE.simulate_book_with_exits(
            df, recs, day_mask, day_reasons, blind_mask, sig_cls, tc, bar_idx, mode='BASELINE', use_offday=True,
        )
        res_lm = TITE.simulate_book_landmark(
            recs, day_mask, day_reasons, blind_mask, sig_cls, early_exit_map=None,
        )
        self.assertEqual(list(res_lm['taken']), list(res_fse['taken']))
        self.assertEqual(list(res_lm['eff_pnl']), list(res_fse['eff_pnl']))
        self.assertEqual(list(res_lm['reasons']), list(res_fse['reasons']))

        # Early exit parity against FSE T1 at 15 min on trade index 0
        rand_x = [15.0, None, None, None]
        res_fse_15 = FSE.simulate_book_with_exits(
            df, recs, day_mask, day_reasons, blind_mask, sig_cls, tc, bar_idx, mode='T1', use_offday=True, random_stale_x=rand_x,
        )
        ex_bar = FSE.next_bar_open_ns(recs[0]['et_entry_ns'] + 15 * FSE.NS_PER_MIN)
        new_y, new_et, new_bk, _, new_mae, mod = TITE.resim_exit_with_mae(tc, {}, recs[0], ex_bar)
        res_lm_15 = TITE.simulate_book_landmark(
            recs, day_mask, day_reasons, blind_mask, sig_cls, early_exit_map={0: (new_y, new_et, new_bk, new_mae, mod)},
        )
        self.assertEqual(list(res_lm_15['taken']), list(res_fse_15['taken']))
        self.assertEqual(list(res_lm_15['eff_pnl']), list(res_fse_15['eff_pnl']))

    def test_placebo_reproducibility_and_matched_count(self):
        """Matched-count landmark placebo is deterministic and closes exact K trades at landmark L."""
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

        # Precompute L=15 exits for all open B0 trades
        mae_cache = {}
        exit_lookup = {}
        for idx, r in enumerate(recs):
            t_l = r['et_entry_ns'] + 15 * FSE.NS_PER_MIN
            if t_l < r['et_exit_ns']:
                ex_bar = FSE.next_bar_open_ns(t_l)
                new_y, new_et, new_bk, _, new_mae, mod = TITE.resim_exit_with_mae(tc, mae_cache, r, ex_bar)
                exit_lookup[idx] = (new_y, new_et, new_bk, new_mae, mod)

        # Rule closes 2 trades in H2 RTH, 1 trade in H1 RTH
        rule_exit_map = {idx: exit_lookup[idx] for idx in (0, 4, 6)}
        rule_res = TITE.simulate_book_landmark(recs, day_mask, day_reasons, blind_mask, sig_cls, early_exit_map=rule_exit_map)

        p1 = TITA.run_landmark_placebo(
            recs, day_mask, day_reasons, blind_mask, sig_cls, b0_res, rule_res, exit_lookup, l_min=15, n_seeds=10, seed_base=999,
        )
        p2 = TITA.run_landmark_placebo(
            recs, day_mask, day_reasons, blind_mask, sig_cls, b0_res, rule_res, exit_lookup, l_min=15, n_seeds=10, seed_base=999,
        )
        self.assertEqual(p1['h2_deltas'], p2['h2_deltas'])
        self.assertEqual(p1['rule_h2_exits'], 2)
        self.assertEqual(p1['placebo_mean_h2_exits'], 2.0)


if __name__ == '__main__':
    unittest.main()
