"""Unit & integration tests for scripts/msm/head2_forward.py (zero 2026-11-18+ real outcomes read).

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/msm/test_head2_forward.py
"""
import datetime
import json
import os
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import eval_head2_stage1a as E1A  # noqa: E402
import fills  # noqa: E402
import head2_forward as HF  # noqa: E402


def _write_synthetic_day(paths, date_str, seed, signal_kappa=0.0):
    rng = np.random.default_rng(seed)
    n_rows = E1A.CONFIG['expected_feat_rows']
    dt0 = datetime.datetime.fromisoformat(f'{date_str}T09:30:00').replace(tzinfo=HF.ET)
    sec0 = int(dt0.timestamp())

    ofi_1s = rng.integers(-15, 16, size=n_rows, dtype=np.int64)
    tw_mp = np.clip(0.02 * ofi_1s + rng.normal(0, 0.25, size=n_rows), -0.95, 0.95)
    mp_end = tw_mp.copy()
    mdl = np.clip(0.015 * ofi_1s + rng.normal(0, 0.35, size=n_rows), -1.0, 1.0)

    mid = np.empty(n_rows + 1, dtype=np.float64)
    mid[0] = 25000.0
    eps = rng.normal(0.0, 2.0, size=n_rows)
    if signal_kappa != 0.0:
        # Planted causal impact after 15 s delay (for testing refit / evaluation only)
        shifted = np.zeros(n_rows, dtype=np.float64)
        shifted[16:] = signal_kappa * np.sign(ofi_1s[:-16])
        eps = eps + shifted
    mid[1:] = 25000.0 + np.cumsum(eps)

    feat_df = pd.DataFrame({
        'sec_utc': np.arange(sec0, sec0 + n_rows, dtype=np.int64),
        'ofi_1s': ofi_1s,
        'n_valid': np.ones(n_rows, dtype=np.int64) * 5,
        'n_invalid': np.zeros(n_rows, dtype=np.int64),
        'snapshot_flag': np.zeros(n_rows, dtype=bool),
        'stall_flag': np.zeros(n_rows, dtype=bool),
        'bid_px': mid[1:] - 0.25,
        'ask_px': mid[1:] + 0.25,
        'bid_qty': np.ones(n_rows, dtype=np.float64) * 3.0,
        'ask_qty': np.ones(n_rows, dtype=np.float64) * 3.0,
        'spread_ticks_end': np.ones(n_rows, dtype=np.float64) * 2.0,
        'tw_spread_ticks': np.ones(n_rows, dtype=np.float64) * 2.0,
        'tw_mp_mid': tw_mp,
        'mp_mid_end': mp_end,
        'tw_depth': np.ones(n_rows, dtype=np.float64) * 6.0,
        'micro_end': mid[1:],
        'mp_div_last_end': mdl,
        'last_age_s': np.ones(n_rows, dtype=np.float64) * 0.1,
    })
    pq.write_table(
        pa.Table.from_pandas(feat_df, preserve_index=False),
        os.path.join(paths['feat_dir'], f'feat_{date_str}.parquet'),
    )
    with open(os.path.join(paths['feat_dir'], f'stats_{date_str}.json'), 'w') as f:
        json.dump({'date': date_str, 'rows': n_rows, 'no_valid_state_secs': 0}, f)
    with open(os.path.join(paths['bbo_dir'], f'build_{date_str}.json'), 'w') as f:
        json.dump({
            'date': date_str, 'has_rth': True, 'scale_check': 'OK',
            'rth_gaps_gt_60s': 0, 'rth_missing_open_s': 0.0, 'rth_missing_close_s': 0.0,
        }, f)

    ts_ticks = np.sort(rng.integers(sec0 * 1_000_000, (sec0 + n_rows) * 1_000_000, size=10000, dtype=np.int64))
    tk_df = pd.DataFrame({
        'ts_us': ts_ticks,
        'price': np.full(len(ts_ticks), 25000.0),
        'size': rng.integers(1, 5, size=len(ts_ticks), dtype=np.int32),
        'side': rng.choice([-1, 1], size=len(ts_ticks)).astype(np.int8),
    })
    pq.write_table(
        pa.Table.from_pandas(tk_df, preserve_index=False),
        os.path.join(paths['ticks_dir'], f'{date_str}.parquet'),
    )


class TestHead2Forward(unittest.TestCase):
    def test_date_guards(self):
        for bad in ('2025-05-17', '2026-06-14', '2026-07-10', '2026-11-16', '2026-11-17'):
            with self.assertRaises(ValueError):
                HF.assert_forward_date(bad)
        HF.assert_forward_date('2026-11-18')
        HF.assert_forward_date('2026-12-01')

    def test_prediction_before_outcome_bbo_isolation_and_refit(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = {
                'out_dir': os.path.join(tmp, 'out'),
                'models_dir': os.path.join(tmp, 'out', 'models'),
                'bbo_dir': os.path.join(tmp, 'bbo'),
                'feat_dir': os.path.join(tmp, 'feat1s'),
                'ticks_dir': os.path.join(tmp, 'ticks'),
                'counts_path': os.path.join(tmp, 'forward_shadow_counts.json'),
                'blind_counts_path': os.path.join(tmp, 'out', 'blind_counts.json'),
                'inventory_path': os.path.join(tmp, 'out', 'forward_inventory.json'),
                'prereg_path': os.path.join(HF.ROOT, HF.PREREG_REL),
            }
            for p in (paths['out_dir'], paths['models_dir'], paths['bbo_dir'], paths['feat_dir'], paths['ticks_dir']):
                os.makedirs(p, exist_ok=True)

            dates = [
                '2026-11-18', '2026-11-19', '2026-11-20', '2026-11-23', '2026-11-24',
                '2026-11-25', '2026-11-26', '2026-11-27',
            ]
            for i, d in enumerate(dates):
                _write_synthetic_day(paths, d, seed=100 + i, signal_kappa=0.4)

            # Corrupt bid_px/ask_px on day 0 and verify scoring succeeds identically (proves outcome blindness)
            p_f0 = os.path.join(paths['feat_dir'], f'feat_{dates[0]}.parquet')
            orig_f0 = pq.read_table(p_f0).to_pandas()
            bad_f0 = orig_f0.copy()
            bad_f0['bid_px'] = np.nan
            bad_f0['ask_px'] = np.nan
            pq.write_table(pa.Table.from_pandas(bad_f0, preserve_index=False), p_f0)
            scored_0 = HF.score_forward_dates(dates[:1], paths)
            self.assertEqual(scored_0, [dates[0]])
            pred_0_a = pq.read_table(os.path.join(paths['out_dir'], f'pred_{dates[0]}.parquet')).to_pandas()
            # Zero outcome columns in pred_<d>.parquet
            for bad_col in ('delta_mid_60', 'delta_mid_300', 'r_mid_30s', 'r_mid_300s'):
                self.assertNotIn(bad_col, pred_0_a.columns)

            # Restore real BBO, re-score into overwrite mode and verify identical scores
            pq.write_table(pa.Table.from_pandas(orig_f0, preserve_index=False), p_f0)
            HF.score_forward_dates(dates[:1], paths, overwrite=True)
            pred_0_b = pq.read_table(os.path.join(paths['out_dir'], f'pred_{dates[0]}.parquet')).to_pandas()
            self.assertTrue(np.allclose(pred_0_a['score_60'], pred_0_b['score_60'], equal_nan=True))
            self.assertEqual(int(pred_0_b['model_gen'].iloc[0]), 0)

            # Score first 5 days (all gen 0 before any refit)
            HF.score_forward_dates(dates[:5], paths)
            # Next-night separate outcome join: strictly before 2026-11-25 -> joins 5 days
            joined = HF.join_outcomes_before(paths, before_date='2026-11-25')
            self.assertEqual(joined, dates[:5])
            self.assertFalse(os.path.exists(os.path.join(paths['out_dir'], 'outcomes_2026-11-25.parquet')))

            # Weekly refit triggers Gen 1 trained_through=2026-11-24
            st, did_refit = HF.maybe_refit_model(paths)
            self.assertTrue(did_refit)
            self.assertEqual(st['gen'], 1)
            self.assertEqual(st['trained_through'], '2026-11-24')
            self.assertEqual(st['n_train_days'], 5)

            # Causality guard: refuse scoring a date <= trained_through
            with self.assertRaises(RuntimeError):
                HF.score_forward_dates(dates[:5], paths, target_dates={'2026-11-24'}, overwrite=True)

            # Day 5 (2026-11-25) gets scored by Gen 1
            HF.score_forward_dates(dates[:6], paths, target_dates={'2026-11-25'})
            pred_5 = pq.read_table(os.path.join(paths['out_dir'], 'pred_2026-11-25.parquet')).to_pandas()
            self.assertEqual(int(pred_5['model_gen'].iloc[0]), 1)
            self.assertEqual(pred_5['trained_through'].iloc[0], '2026-11-24')

            # Mirror symmetry on both gen 0 and gen 1
            rng = np.random.default_rng(7)
            X = rng.normal(size=(100, 3))
            for g_spec in (HF._default_model_state()['models']['60'], st['models']['60']):
                p_pos = HF.predict_from_model_spec(g_spec, X)
                p_neg = HF.predict_from_model_spec(g_spec, -X)
                self.assertTrue(np.allclose(p_pos, -p_neg, atol=1e-12))

            # Blind counts check: ZERO outcome/IC/P&L fields
            bc = HF.build_blind_counts(paths)
            ser = json.dumps(bc)
            for forbidden in ('delta_mid', 'rho_day', 'mean_usd', 'half1_usd', 'ci95', 'mde_pts'):
                self.assertNotIn(forbidden, ser)
            self.assertEqual(bc['sessions'], 6)
            self.assertEqual(bc['refit_gen'], 1)

    def test_cost_aware_pnl_and_pass_retire_gates(self):
        # Verify exact match to fills.dollars ($2 RT + 1 tick/side LIVE slip = $3.00 friction)
        g = np.arange(305, 1305, 5, dtype=np.int64)
        scores = [np.linspace(-2, 2, len(g)) for _ in range(10)]
        deltas = [np.linspace(-5, 5, len(g)) for _ in range(10)]
        sides = [np.where(s >= 1.6, 1, np.where(s <= -1.6, -1, 0)).astype(np.int8) for s in scores]
        cp = HF.compute_cost_aware_pnl(scores, deltas, sides, g, 60, n_boot=200)
        self.assertEqual(cp['friction_rt_usd'], 3.0)
        # Check manual fills.dollars equivalence on day 0
        m = sides[0] != 0
        expected = np.mean([
            fills.dollars(int(sd), 0.25 * sd, dm - 0.25 * sd, contracts=1)
            for sd, dm in zip(sides[0][m], deltas[0][m])
        ])
        self.assertAlmostEqual(cp['daily_means'][0], expected, places=10)
        self.assertLess(cp['nonoverlap']['n_trades'], cp['n_signals'])

        # Check PASS vs RETIRE (co-025) vs PARKED verdict logic
        dates = [f'2026-11-{18 + i:02d}' if i < 12 else f'2026-12-{i - 11:02d}' for i in range(20)]
        rng = np.random.default_rng(2026)
        pred_dfs, out_dfs = [], []
        g_full = E1A.full_grid()
        n60 = E1A.grid_len(60)
        for k, d in enumerate(dates):
            x = rng.normal(size=len(g_full))
            v60 = np.arange(len(g_full)) < n60
            p_df = pd.DataFrame({
                'date': d, 'grid_idx': g_full,
                'OFI_30s': x, 'mp_mid_30s': rng.normal(size=len(g_full)), 'mp_last_30s': rng.normal(size=len(g_full)),
                'tr_imb_30s': rng.normal(size=len(g_full)),
                'valid_60': v60, 'valid_300': np.arange(len(g_full)) < E1A.grid_len(300),
                'score_60': x, 'score_300': rng.normal(size=len(g_full)),
                'side_60': np.where(x >= 1.28, 1, np.where(x <= -1.28, -1, 0)).astype(np.int8),
                'side_300': np.zeros(len(g_full), dtype=np.int8),
                'model_gen': 0 if k < 5 else 1,
            })
            # Strong signal on T=60 so both IC CI > 0 and cost-aware P&L > 0 in both halves
            dm60 = 4.0 * x + rng.normal(scale=10.0, size=len(g_full))
            o_df = pd.DataFrame({
                'date': d, 'grid_idx': g_full,
                'r_mid_30s': rng.normal(size=len(g_full)), 'r_mid_300s': rng.normal(size=len(g_full)),
                'delta_mid_60': dm60, 'delta_mid_300': rng.normal(scale=15.0, size=len(g_full)),
                'rth_range_pts': np.full(len(g_full), 500.0),
            })
            pred_dfs.append(p_df)
            out_dfs.append(o_df)

        ev_pass = HF.evaluate_forward_dataset(dates, pred_dfs, out_dfs, n_boot=300, run_placebo=True, n_placebo=30)
        self.assertTrue(ev_pass['passed'])
        self.assertEqual(ev_pass['verdict'], 'PASS')
        self.assertTrue(ev_pass['cells'][('H2_MODEL', 60)]['passed'])
        self.assertEqual(len(ev_pass['cells'][('H2_MODEL', 60)]['learning_curve']), 2)

        # Pure noise with realistic ADR20=500 -> co025 bar = 7.5 pts, MDE << 7.5 pts -> RETIRED (co-025)
        out_null = []
        for o_df in out_dfs:
            o2 = o_df.copy()
            o2['delta_mid_60'] = rng.normal(scale=4.0, size=len(g_full))
            o2['delta_mid_300'] = rng.normal(scale=6.0, size=len(g_full))
            out_null.append(o2)
        ev_ret = HF.evaluate_forward_dataset(dates, pred_dfs, out_null, n_boot=300, run_placebo=True, n_placebo=30)
        self.assertFalse(ev_ret['passed'])
        self.assertEqual(ev_ret['verdict'], 'RETIRED (co-025 powered null #2)')

    def test_spent_stage1a_feat1s_parity(self):
        # Verify build_bbo_and_features_for_date matches existing feat_2026-11-13.parquet bit-for-bit on blind columns
        d = '2026-11-13'
        orig_feat_p = os.path.join(HF.DATA_ROOT, 'scratch', 'msm', 'head2', 'stage1', 'feat1s', f'feat_{d}.parquet')
        orig_build_p = os.path.join(HF.DATA_ROOT, 'scratch', 'msm', 'head2', 'stage1', 'bbo', f'build_{d}.json')
        if not (os.path.exists(orig_feat_p) and os.path.exists(orig_build_p)):
            self.skipTest('Stage 1a reference files absent')
        with open(orig_build_p) as f:
            src_depth = json.load(f).get('src')
        if not src_depth or not os.path.exists(src_depth):
            self.skipTest('Depth source file absent')

        with tempfile.TemporaryDirectory() as tmp:
            bbo_p = os.path.join(tmp, f'bbo_{d}.parquet')
            from reconstruct_stage0 import build_bbo_and_ofi
            import features_s1 as fs1
            bbo, _, _ = build_bbo_and_ofi(src_depth)
            tr = pq.read_table(os.path.join(HF.DATA_ROOT, 'scratch', 'msm', 'ticks', 'NQ', f'{d}.parquet'), columns=['ts_us', 'price'])
            df_new, stats_new = fs1.compute_features_and_stats(bbo, tr, d)
            df_old = pq.read_table(orig_feat_p).to_pandas()
            self.assertEqual(stats_new['rows'], 23400)
            self.assertEqual(stats_new['no_valid_state_secs'], 0)
            for col in HF.BLIND_FEAT_COLS:
                self.assertTrue(np.allclose(df_new[col].to_numpy(), df_old[col].to_numpy(), equal_nan=True), f'parity diff in {col}')


if __name__ == '__main__':
    unittest.main(verbosity=2)
