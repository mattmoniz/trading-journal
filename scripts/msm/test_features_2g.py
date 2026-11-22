"""Unit tests for scripts/msm/features_2g.py and scripts/msm/hmm_filter.py (Job J3):
1. Prefix invariance of EVERY feature (truncate/corrupt future bars -> past rows unchanged).
2. FFD hard reset at a real contract roll date (e.g., 2023-06-12 NQM3 -> NQU3) -> NaN until refilled, and gap > 1 trading day / bad_dates reset.
3. cv-118 bar rule (at t, bar starting at floor(t)-60 is usable, bar starting at floor(t) is NOT usable).
4. Determinism of CausalGaussianHMM (two fits on same data -> identical params and labels).
5. Forward filter causality & O(T) exactness: forward_filter(X[:t+1])[-1] == forward_filter(X)[t] at every t, matches hmmlearn.predict_proba(X[:t+1])[-1] on clean slices, and handles NaN segments cleanly.

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/msm/test_features_2g.py
"""
import os
import sys
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import store
import features_2g as F2G
import hmm_filter as HF


def test_cv118_bar_rule():
    # Minute bars start at 0, 60, 120, 180.
    mb = pd.DataFrame({
        'sec': [0, 60, 120, 180],
        'o': [100.0, 101.0, 102.0, 103.0],
        'h': [101.5, 102.5, 103.5, 104.5],
        'l': [99.5, 100.5, 101.5, 102.5],
        'c': [101.0, 102.0, 103.0, 104.0],
        'v': [10, 10, 10, 10],
        'buy': [5, 5, 5, 5],
        'sell': [5, 5, 5, 5],
        'n': [1, 1, 1, 1],
    })
    assert F2G.cutoff_bar_sec(120.0) == 60
    assert F2G.cutoff_bar_sec(125.9) == 60
    assert F2G.cutoff_bar_sec(180.0) == 120
    assert F2G.cutoff_bar_sec(60.0) == 0
    assert F2G.cutoff_bar_sec(59.0) == -60

    # At t=120.0 and t=155.0, only bars 0 and 60 are usable (bar 120 closes at 180 > t!)
    ew_entry = (np.array([0, 60, 120, 180]), np.array([1e-4, 2e-4, 3e-4, 4e-4]))
    ga_entry = (np.array([0, 60, 120, 180]), np.array([1.5e-4, 2.5e-4, 3.5e-4, 4.5e-4]))
    g_params = dict(omega=0.02, alpha=0.1, beta=0.85, scale=1.0, uncond_var=0.4)
    ffd_map = {('2024-01-10', 0): 1.0, ('2024-01-10', 60): 2.0, ('2024-01-10', 120): 999.0}
    prior = dict(adr20=200.0, pvah=105.0, pval=98.0, ppoc=101.0)

    r120 = F2G.session_features('2024-01-10', mb, prior, [120.0, 155.0], ew_entry, 30, ga_entry, g_params, ffd_map)
    assert r120[0]['close'] == 102.0 and r120[1]['close'] == 102.0
    assert r120[0]['ewma_sigma'] == 2e-4 and r120[1]['ewma_sigma'] == 2e-4
    assert r120[0]['garch_sigma'] == 2.5e-4 and r120[1]['garch_sigma'] == 2.5e-4
    assert r120[0]['ffd_close'] == 2.0 and r120[1]['ffd_close'] == 2.0

    # At t=180.0, bar 120 is now usable
    r180 = F2G.session_features('2024-01-10', mb, prior, [180.0], ew_entry, 30, ga_entry, g_params, ffd_map)
    assert r180[0]['close'] == 103.0
    assert r180[0]['ffd_close'] == 999.0
    print('PASS: cv-118 bar rule')


def test_prefix_invariance():
    # Use real explore dates from NQ_minutes
    mn = F2G.load_minutes(era_to='2023-07-15')
    dates = sorted(mn['date'].unique())
    test_dates = [d for d in ['2023-05-10', '2023-06-15', '2023-07-06'] if d in dates]
    assert len(test_dates) == 3

    va_list = [(d, 14000.0, 13800.0, 13900.0) for d in dates]  # deterministic dummy prior VA for pure unit test
    full_df = F2G.build_globex_features(mn=mn, era_to='2023-07-15', ffd_d=0.3, ffd_thresh=1e-4, va_list=va_list)

    rng = np.random.default_rng(7)
    checks = 0
    for d in test_dates:
        # Pick 3 Globex cutoffs (spanning early, asia, london, pre_rth)
        cut_times = sorted(float(x) for x in rng.choice(np.arange(1800, 55000, 60), 3, replace=False))
        for t in cut_times:
            # Truncate future bars on date d (sec >= floor(t) or sec >= t - 60? Wait: bars with sec + 60 > t are unusable;
            # keep bars strictly closed before t OR corrupt all bars starting at sec >= floor(t/60)*60)
            c_sec = F2G.cutoff_bar_sec(t)
            mn_trunc = mn[(mn['date'] < d) | ((mn['date'] == d) & (mn['sec'] <= c_sec))].copy()
            mn_corrupt = mn[mn['date'] <= d].copy()
            m_fut = (mn_corrupt['date'] == d) & (mn_corrupt['sec'] > c_sec)
            mn_corrupt.loc[m_fut, ['o', 'h', 'l', 'c']] *= 1.25
            mn_corrupt.loc[m_fut, 'v'] *= 99

            for mn_sub in (mn_trunc, mn_corrupt):
                sub_df = F2G.build_globex_features(mn=mn_sub, era_to=d, ffd_d=0.3, ffd_thresh=1e-4, va_list=va_list)
                # Compare every row on date d with dec_sec <= t (and also prior dates!)
                a = full_df[(full_df['date'] == d) & (full_df['dec_sec'] <= t)].sort_values('dec_sec').reset_index(drop=True)
                b = sub_df[(sub_df['date'] == d) & (sub_df['dec_sec'] <= t)].sort_values('dec_sec').reset_index(drop=True)
                cols = ['date', 'dec_sec', 'seg_id', 'close', 'adr20'] + F2G.FEATURE_COLS
                pd.testing.assert_frame_equal(a[cols], b[cols], check_exact=False, rtol=1e-12, atol=1e-12)
                checks += 1
    print(f'PASS: prefix invariance ({checks} truncate/corrupt checks across {len(test_dates)} dates, all features identical)')


def test_ffd_roll_reset():
    # Real roll date: 2023-06-12 (NQM3 -> NQU3)
    mn = F2G.load_minutes(era_to='2023-06-16')
    d_roll = '2023-06-12'
    assert F2G.session_meta_code('2023-06-09') == 'NQM3'
    assert F2G.session_meta_code(d_roll) == 'NQU3'

    d_ffd = 0.30
    thresh = 1e-4
    L = len(F2G.ffd_weights(d_ffd, thresh=thresh))
    assert L > 60, f'Expected warm-up > 60 bars, got {L}'

    va_list = [(d, 14000.0, 13800.0, 13900.0) for d in sorted(mn['date'].unique())]
    df = F2G.build_globex_features(mn=mn, era_to='2023-06-16', ffd_d=d_ffd, ffd_thresh=thresh, va_list=va_list)

    # On 2023-06-12, the first L-1 closed bars MUST have NaN ffd_close (hard reset!), then non-NaN once refilled
    roll_rows = df[df['date'] == d_roll].sort_values('dec_sec').reset_index(drop=True)
    # Note: dec_sec=60 corresponds to bar 0 (1st bar of new segment -> NaN); bar index L-1 corresponds to dec_sec=60*L
    first_valid_idx = roll_rows['ffd_close'].first_valid_index()
    assert first_valid_idx is not None and first_valid_idx >= L - 2, f'FFD refilled too early at row {first_valid_idx} vs L={L}'
    assert roll_rows.loc[:first_valid_idx - 1, 'ffd_close'].isna().all(), 'FFD must be NaN throughout warm-up after roll'
    assert roll_rows.loc[first_valid_idx:, 'ffd_close'].notna().all(), 'FFD must remain valid after refill'

    # Also check bad_dates reset: 2023-03-07..2023-03-09 are in bad_dates -> NaN, and 2023-03-10 resets from bar 0
    bad = F2G.load_bad_dates()
    assert '2023-03-09' in bad
    r_bad = df[df['date'] == '2023-03-09']
    assert r_bad['ffd_close'].isna().all(), 'bad_date must have NaN ffd_close'
    r_after = df[df['date'] == '2023-03-10'].sort_values('dec_sec').reset_index(drop=True)
    assert r_after.loc[:L - 3, 'ffd_close'].isna().all(), 'Day after bad_date must hard-reset FFD'

    # Also check gap > 1 trading day reset via synthetic drop of 2023-06-08
    mn_gap = mn[mn['date'] != '2023-06-08'].copy()
    df_gap = F2G.build_globex_features(mn=mn_gap, era_to='2023-06-10', ffd_d=d_ffd, ffd_thresh=thresh, va_list=va_list)
    r_09 = df_gap[df_gap['date'] == '2023-06-09'].sort_values('dec_sec').reset_index(drop=True)
    assert r_09.loc[:L - 3, 'ffd_close'].isna().all(), 'Gap > 1 trading day must hard-reset FFD'
    # Also check select_ffd_d on a short training fold
    sess_meta = F2G.prepare_sessions(mn, bad_dates=bad)
    d_sel, diag = F2G.select_ffd_d([s for s in sess_meta if s[0] < '2023-06-12'], thresh=thresh, bad_dates=bad)
    assert 0.05 <= d_sel <= 1.0 and len(diag) >= 1
    print(f'PASS: FFD hard reset at roll date {d_roll} (L={L}, first valid row={first_valid_idx}), bad_dates, gap > 1 TD, and select_ffd_d={d_sel:.2f}')


def test_hmm_determinism_and_forward_filter():
    # Build synthetic multi-regime data with NaN segments (simulating post-roll FFD warm-up and full-NaN gaps)
    rng = np.random.default_rng(12345)
    n_seg = 400
    s0 = np.column_stack([rng.normal(-2.0, 0.25, n_seg), rng.normal(-2.0, 0.25, n_seg), rng.normal(0.3, 0.1, n_seg)])
    s1 = np.column_stack([rng.normal(0.0, 0.35, n_seg), rng.normal(0.1, 0.35, n_seg), rng.normal(0.7, 0.15, n_seg)])
    s2 = np.column_stack([rng.normal(2.2, 0.40, n_seg), rng.normal(2.1, 0.40, n_seg), rng.normal(1.5, 0.25, n_seg)])
    X_clean = np.vstack([s0, s1, s2, s0[:150], s2[:150]])
    cols = ['log_ewma_sigma', 'log_garch_sigma', 'on_rng_adr']
    df_train = pd.DataFrame(X_clean, columns=cols)

    # Insert an all-NaN block and a partial-NaN block (like FFD warmup)
    df_nan = df_train.copy()
    df_nan.iloc[380:410, :] = np.nan
    df_nan.iloc[800:830, 2] = np.nan

    # (a) Determinism: two fits on same data -> identical parameters and labels
    h1 = HF.CausalGaussianHMM(n_states=3, feature_cols=cols, vol_col='log_ewma_sigma', random_state=20261122).fit(df_nan)
    h2 = HF.CausalGaussianHMM(n_states=3, feature_cols=cols, vol_col='log_ewma_sigma', random_state=20261122).fit(df_nan)

    assert np.array_equal(h1.means_, h2.means_)
    assert np.array_equal(h1.vars_, h2.vars_)
    assert np.array_equal(h1.transmat_, h2.transmat_)
    assert np.array_equal(h1.startprob_, h2.startprob_)
    # States sorted ascending by vol_col emission mean
    assert h1.means_[0, 0] < h1.means_[1, 0] < h1.means_[2, 0]

    p1, l1 = h1.predict_states(df_nan)
    p2, l2 = h2.predict_states(df_nan)
    assert np.array_equal(l1, l2) and np.allclose(p1, p2, rtol=0, atol=0)

    # (b) Exact O(T) forward filter == last element of sliced filter at every t (both clean and NaN segments)
    arr_nan = df_nan[cols].to_numpy()
    full_p = h1.forward_filter(arr_nan)
    assert np.all(np.isfinite(full_p))
    assert np.allclose(full_p.sum(axis=1), 1.0, atol=1e-12)

    # Check every t on a slice covering clean -> all-NaN -> clean -> partial-NaN -> clean
    check_ts = list(range(0, 100)) + list(range(375, 420)) + list(range(795, 840)) + [len(arr_nan) - 1]
    max_slice_err = 0.0
    for t in check_ts:
        sub_p = h1.forward_filter(arr_nan[:t + 1])[-1]
        err = float(np.max(np.abs(full_p[t] - sub_p)))
        max_slice_err = max(max_slice_err, err)
        assert err < 1e-12, f'Filter slice mismatch at t={t}: err={err}'

    # (c) Parity against hmmlearn.predict_proba(Z[:t+1])[-1] on clean (non-NaN) prefix
    Z_clean = (X_clean - h1.prep.mu) / h1.prep.sd
    clean_p = h1.forward_filter(X_clean)
    max_hmm_err = 0.0
    for t in [0, 1, 10, 100, 399, 500, 900, len(X_clean) - 1]:
        ref = h1.model.predict_proba(Z_clean[:t + 1])[-1]
        err = float(np.max(np.abs(clean_p[t] - ref)))
        max_hmm_err = max(max_hmm_err, err)
        assert err < 1e-10, f'hmmlearn parity mismatch at t={t}: err={err}'

    print(f'PASS: HMM determinism, vol sorting, O(T) filter == sliced filter (max_err={max_slice_err:.2e}), hmmlearn parity (max_err={max_hmm_err:.2e}), NaN segments')


if __name__ == '__main__':
    test_cv118_bar_rule()
    test_ffd_roll_reset()
    test_prefix_invariance()
    test_hmm_determinism_and_forward_filter()
    print('ALL J3 TESTS PASSED')
