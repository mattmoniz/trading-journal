"""Unit tests for scripts/msm/eval_head2_stage1a.py.

Tests (zero real outcomes read):
  1. Causality (prefix invariance): features and controls at grid index i unchanged when all data >= i is corrupted.
  2. Mirror symmetry: features, synthetic Delta_mid, and all correlation statistics negate under reflection.
  3. Exact-vs-fast bootstrap agreement on a small case (D=10 days, B=200): exact for daily-mean, close for pooled.
  4. Holm step-down on known p-values (including step-up monotonicity).
  5. Placebo shift bounds (>= 30 min circular shift; derangement pi(d) != d).
  6. Real-mode freeze guard refuses when stage1a_freeze.json is missing.

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/msm/test_eval_head2_stage1a.py
"""
import os
import sys

import numpy as np
import pandas as pd
from scipy.stats import rankdata

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import eval_head2_stage1a as E  # noqa: E402


def _make_synthetic_feat_df(n_rows=23400, seed=42):
    rng = np.random.default_rng(seed)
    return pd.DataFrame({
        'sec_utc': np.arange(1783689000, 1783689000 + n_rows, dtype=np.int64),
        'ofi_1s': rng.integers(-20, 21, size=n_rows, dtype=np.int64),
        'stall_flag': np.zeros(n_rows, dtype=bool),
        'tw_mp_mid': rng.uniform(-0.9, 0.9, size=n_rows),
        'mp_mid_end': rng.uniform(-0.9, 0.9, size=n_rows),
        'mp_div_last_end': rng.uniform(-1.0, 1.0, size=n_rows),
        'tw_spread_ticks': rng.uniform(1.0, 4.0, size=n_rows),
    })


def test_causality_prefix_invariance():
    feat_a = _make_synthetic_feat_df(seed=101)
    feat_b = feat_a.copy()
    rth_start_s = int(feat_a['sec_utc'].iloc[0])
    mid_a = E.synth_mid_path(23400, seed=202)
    mid_b = mid_a.copy()

    rng = np.random.default_rng(303)
    ts_ticks = np.sort(rng.integers(rth_start_s * 1_000_000, (rth_start_s + 23400) * 1_000_000, size=50000, dtype=np.int64))
    ticks_a = pd.DataFrame({
        'ts_us': ts_ticks,
        'size': rng.integers(1, 10, size=len(ts_ticks), dtype=np.int32),
        'side': rng.choice([-1, 1], size=len(ts_ticks)).astype(np.int8),
    })
    ticks_b = ticks_a.copy()

    cut_i = 1800  # 10:00:00 ET
    # Corrupt everything from second cut_i onward in feat_b, mid_b (from cut_i+1), ticks_b (from t_us - 1ms)
    feat_b.loc[cut_i:, 'ofi_1s'] = 999999
    feat_b.loc[cut_i:, 'stall_flag'] = True
    feat_b.loc[cut_i:, 'tw_mp_mid'] = np.nan
    feat_b.loc[cut_i:, 'mp_mid_end'] = -99.0
    feat_b.loc[cut_i:, 'mp_div_last_end'] = np.nan
    mid_b[cut_i + 1:] = 1.0
    cut_us = (rth_start_s + cut_i) * 1_000_000 - E.CONFIG['trade_jitter_margin_us']
    ticks_b.loc[ticks_b['ts_us'] >= cut_us, 'side'] = -1
    ticks_b.loc[ticks_b['ts_us'] >= cut_us, 'size'] = 9999

    grid = E.build_grid_indices(15, 60)
    k_cut = int(np.searchsorted(grid, cut_i))
    assert grid[k_cut] == cut_i

    ra = E.compute_raw_day_features(feat_a)
    rb = E.compute_raw_day_features(feat_b)
    for col in ('ofi_30_raw', 'mp_mid_30s', 'mp_last_30s', 'mp_mid_inst', 'mp_last_inst', 'stall_free_30'):
        assert np.allclose(ra[col][grid[:k_cut + 1]], rb[col][grid[:k_cut + 1]], equal_nan=True), f'leak in {col}'

    # Also test causal OFI normalization with prior days
    prior = [_make_synthetic_feat_df(seed=50 + j) for j in range(6)]
    raw_p = [E.compute_raw_day_features(p) for p in prior]
    dates = [f'2026-07-{10 + j:02d}' for j in range(7)]
    ofi_a = E.normalize_ofi_causal(dates, [r['ofi_30_raw'] for r in raw_p] + [ra['ofi_30_raw']],
                                   [r['stall_free_30'] for r in raw_p] + [ra['stall_free_30']], grid)[-1]
    ofi_b = E.normalize_ofi_causal(dates, [r['ofi_30_raw'] for r in raw_p] + [rb['ofi_30_raw']],
                                   [r['stall_free_30'] for r in raw_p] + [rb['stall_free_30']], grid)[-1]
    assert np.allclose(ofi_a[:k_cut + 1], ofi_b[:k_cut + 1], equal_nan=True), 'leak in normalize_ofi_causal'

    # Controls
    r30_a = E.compute_mid_returns(mid_a, grid, 30)
    r30_b = E.compute_mid_returns(mid_b, grid, 30)
    r300_a = E.compute_mid_returns(mid_a, grid, 300)
    r300_b = E.compute_mid_returns(mid_b, grid, 300)
    tri_a = E.compute_tr_imb_30s(ticks_a, rth_start_s, grid)
    tri_b = E.compute_tr_imb_30s(ticks_b, rth_start_s, grid)
    assert np.allclose(r30_a[:k_cut + 1], r30_b[:k_cut + 1], equal_nan=True), 'leak in r_mid_30s'
    assert np.allclose(r300_a[:k_cut + 1], r300_b[:k_cut + 1], equal_nan=True), 'leak in r_mid_300s'
    assert np.allclose(tri_a[:k_cut + 1], tri_b[:k_cut + 1], equal_nan=True), 'leak in tr_imb_30s'
    print('PASS: test_causality_prefix_invariance')


def test_mirror_symmetry():
    feat = _make_synthetic_feat_df(seed=77)
    feat_m = feat.copy()
    for col in ('ofi_1s', 'tw_mp_mid', 'mp_mid_end', 'mp_div_last_end'):
        feat_m[col] = -feat[col]

    grid = E.build_grid_indices(15, 60)
    r1 = E.compute_raw_day_features(feat)
    r2 = E.compute_raw_day_features(feat_m)
    for col in ('ofi_30_raw', 'mp_mid_30s', 'mp_last_30s', 'mp_mid_inst', 'mp_last_inst', 'd_mp_mid_30s'):
        assert np.allclose(r1[col][grid], -r2[col][grid], equal_nan=True), f'mirror failed for {col}'

    # Statistics flip sign when f -> -f and y -> +y (keeping y unflipped, f flipped -> rho flips sign)
    rng = np.random.default_rng(88)
    f_days = [rng.normal(size=200) for _ in range(6)]
    y_days = [0.15 * f + rng.normal(size=200) for f in f_days]
    Z_days = [rng.normal(size=(200, 3)) for _ in range(6)]

    pre = E.compute_cell_precomputed(f_days, y_days, Z_days)
    pre_m = E.compute_cell_precomputed([-f for f in f_days], y_days, [-Z for Z in Z_days])
    assert abs(pre['rho_day'] + pre_m['rho_day']) < 1e-12
    assert abs(pre['rho_pool'] + pre_m['rho_pool']) < 1e-12
    assert abs(pre['rho_pday'] + pre_m['rho_pday']) < 1e-12
    assert abs(pre['rho_ppool'] + pre_m['rho_ppool']) < 1e-12
    print('PASS: test_mirror_symmetry')


def test_exact_vs_fast_bootstrap():
    rng = np.random.default_rng(123)
    D, nd, B = 10, 120, 200
    f_days = [rng.normal(size=nd) for _ in range(D)]
    Z_days = [rng.normal(size=(nd, 3)) for _ in range(D)]
    y_days = [0.12 * f + 0.2 * Z[:, 0] + rng.normal(size=nd) for f, Z in zip(f_days, Z_days)]

    pre = E.compute_cell_precomputed(f_days, y_days, Z_days)
    fast_1d = E.circular_block_bootstrap(pre, nb=B, block_days=1, seed=999)

    # Exact brute-force bootstrap using the exact same RNG draws
    rng_ex = np.random.default_rng(999)
    bs_day_ex = np.empty(B)
    bs_pool_ex = np.empty(B)
    bs_pday_ex = np.empty(B)
    bs_ppool_ex = np.empty(B)
    for b in range(B):
        idx = rng_ex.integers(0, D, size=D)
        bs_day_ex[b] = np.mean([E._spearman_1d(f_days[i], y_days[i]) for i in idx])
        bs_pday_ex[b] = np.mean([E._partial_spearman_1d(f_days[i], y_days[i], Z_days[i]) for i in idx])
        fp = np.concatenate([f_days[i] for i in idx])
        yp = np.concatenate([y_days[i] for i in idx])
        Zp = np.vstack([Z_days[i] for i in idx])
        bs_pool_ex[b] = E._spearman_1d(fp, yp)
        bs_ppool_ex[b] = E._partial_spearman_1d(fp, yp, Zp)

    # Daily-mean must be mathematically exact
    assert abs(fast_1d['rho_day']['se'] - np.std(bs_day_ex, ddof=1)) < 1e-12
    assert abs(fast_1d['rho_pday']['se'] - np.std(bs_pday_ex, ddof=1)) < 1e-12
    # Pooled fast approximation must closely track exact re-ranked SE
    se_pool_diff = abs(fast_1d['rho_pool']['se'] - np.std(bs_pool_ex, ddof=1))
    se_ppool_diff = abs(fast_1d['rho_ppool']['se'] - np.std(bs_ppool_ex, ddof=1))
    assert se_pool_diff < 0.005, f'se_pool_diff={se_pool_diff}'
    assert se_ppool_diff < 0.005, f'se_ppool_diff={se_ppool_diff}'
    print(f'PASS: test_exact_vs_fast_bootstrap (se_pool_diff={se_pool_diff:.6f}, se_ppool_diff={se_ppool_diff:.6f})')


def test_holm_adjust():
    p = [0.005, 0.01, 0.02, 0.04, 0.20, 0.50]
    exp = [0.030, 0.050, 0.080, 0.120, 0.400, 0.500]
    got = E.holm_adjust(p)
    assert np.allclose(got, exp, atol=1e-12), f'got {got} != {exp}'

    # Monotonicity test when step-down product decreases
    p2 = [0.02, 0.01, 0.015]  # sorted: 0.01*3=0.03, 0.015*2=0.03, 0.02*1=0.02 -> clipped to 0.03
    got2 = E.holm_adjust(p2)
    assert np.allclose(got2, [0.03, 0.03, 0.03], atol=1e-12), f'got2 {got2}'
    print('PASS: test_holm_adjust')


def test_placebo_shift_bounds_and_derangement():
    rng = np.random.default_rng(55)
    for _ in range(50):
        pi = E._random_derangement(10, rng)
        assert np.all(pi != np.arange(10)), 'not a derangement'

    # Circular shift on N_d = 4500 grid with min_shift_s = 1800 (360 steps)
    f_days = [rng.normal(size=4500) for _ in range(4)]
    y_days = [rng.normal(size=4500) for _ in range(4)]
    Z_days = [rng.normal(size=(4500, 3)) for _ in range(4)]
    pc = E.placebo_circular_shift(f_days, y_days, Z_days, grid_step_s=5, min_shift_s=1800, M=10, seed=7)
    assert abs(pc['rho_day_mean']) < 0.05
    po = E.placebo_other_day(f_days, y_days, Z_days, M=10, seed=8)
    assert abs(po['rho_day_mean']) < 0.05
    print('PASS: test_placebo_shift_bounds_and_derangement')


def test_freeze_guard_refuses_missing():
    cfg_bad = dict(E.CONFIG, freeze_path='/tmp/nonexistent_stage1a_freeze_12345.json')
    try:
        E.verify_freeze_sha(cfg_bad)
        raise AssertionError('Expected SystemExit when freeze file missing')
    except SystemExit as ex:
        assert 'REFUSED' in str(ex)
    print('PASS: test_freeze_guard_refuses_missing')


def test_v3_pins():
    """Prereg v3 pins (job 26): grid start 305, seeds, no top-5 gate, tie-safe deciles."""
    g = E.build_grid_indices(15, 60)
    assert g[0] == 305 and g[-1] == 23025 and len(g) == 4545, (g[0], g[-1], len(g))
    assert len(E.build_grid_indices(15, 300)) == 4497
    assert E.grid_len(300) == 4497 and E.grid_len(900) == 4377 and E.grid_len(None, common_end_s=22980) == 4536
    c = E.CONFIG
    assert (c['boot_seed'], c['boot5_seed'], c['placebo_circ_seed'], c['placebo_other_seed']) == (20261118, 20261119, 20261120, 20261121)
    assert 'max_top_k_share' not in c
    # a negative-sum day set: top-5 share is None, and pass_check does not use it
    sg = E.compute_subgroup_diagnostics([f'2026-07-{i:02d}' for i in range(10, 22)], {f'2026-07-{i:02d}': 100.0 for i in range(10, 22)}, -np.ones(12) * 0.01)
    assert sg['top5_share'] is None
    # deciles with heavy ties still fill all 10 bins
    rng = np.random.default_rng(3)
    f = np.clip(rng.normal(size=2000), -0.5, 0.5)
    r = rankdata(f, method='ordinal')
    assert len(np.unique(np.floor(10 * (r - 1) / len(f)))) == 10
    # mid returns refuse to read before row 0
    try:
        E.compute_mid_returns(np.arange(100.0), np.array([300]), 300)
        raise AssertionError('expected the row-0 assert')
    except AssertionError as ex:
        assert 'row 0' in str(ex)
    print('PASS: test_v3_pins')


def test_staircase_delay():
    """Deterministic staircase (Gemini suggestion, 2026-11-17): the book's end-of-second mid rises exactly 1 point per
    second (row s = state at the END of second s = 100 + s). Then mid(u) = 100 + (u - 1) (last state strictly before u),
    entry after the 15 s delay reads the state just before t + 15, and the registered outcome holds T seconds AFTER
    entry, so Delta_mid(i; 15, T) must be exactly T points (60 / 300), not T - 15. Controls must read only the past."""
    n = 23400
    ft = pd.DataFrame({'bid_px': 100.0 + np.arange(n) - 0.125, 'ask_px': 100.0 + np.arange(n) + 0.125})
    mid = E.mid_series_from_bbo(ft)
    assert np.isnan(mid[0]) and mid[1] == 100.0 and mid[1800] == 100.0 + 1799
    g = E.build_grid_indices(15, 60)
    for T in (60, 300):
        gT = g[:E.grid_len(T)]
        y = E.compute_delta_mid(mid, gT, 15, T)
        assert np.all(y == T), (T, np.unique(y)[:5])
        # entry price for the decision at i: the state just before t + 15 (row i + 14)
        assert np.all(mid[gT + 15] == 100.0 + gT + 14)
    assert np.all(E.compute_delta_mid(mid, g, 0, 60) == 60)
    # trailing controls use rows i - 1 and i - 1 - w only (past)
    r30 = E.compute_mid_returns(mid, g, 30)
    assert np.allclose(r30, 30.0 / (100.0 + g - 31))
    # placebo collapse: rolling the feature never changes the outcome series
    y = E.compute_delta_mid(mid, g, 15, 60)
    f = [np.random.default_rng(1).normal(size=len(g))]
    pc = E.placebo_circular_shift(f + f, [y, y], [np.zeros((len(g), 3))] * 2, M=3, seed=5, nb=50)
    assert np.isfinite(pc['rho_day_mean'])
    print('PASS: test_staircase_delay')


if __name__ == '__main__':
    test_causality_prefix_invariance()
    test_mirror_symmetry()
    test_exact_vs_fast_bootstrap()
    test_holm_adjust()
    test_placebo_shift_bounds_and_derangement()
    test_freeze_guard_refuses_missing()
    test_v3_pins()
    test_staircase_delay()
    print('OVERALL: PASS')
