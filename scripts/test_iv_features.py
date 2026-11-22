"""Unit tests for scripts/lib/iv_features.py (MODEL_SPEC_V3 sec. 6, Tier 1).

Tests:
  1. Prefix invariance (adding/mutating rows at trade_date >= session_date, or same-day
     opens, never changes past feature values; adding a row < session_date does).
  2. Session-date mapping across 18:00 ET, across a weekend, naive vs tz-aware ET/UTC,
     and across a DST transition.
  3. NaN warm-up (rolling 60-session windows stay NaN through 59 sessions and activate at 60).
  4. VIX1D missing before its start date (and on a gap day) handled cleanly as NaN.
  5. Hand-computed arithmetic for iv_expected_move_pts, iv_term_ratio,
     iv_term_ratio_pct_roll60, and vrp_z.

Usage:
  scratch/.venv/bin/python scripts/test_iv_features.py
"""
from __future__ import annotations

import datetime
import math
import os
import sys
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'lib'))

import iv_features as IV  # noqa: E402


def _make_synthetic_history(
    n_days: int = 80,
    start: str = '2026-01-02',
    include_vix1d: bool = True,
    seed: int = 42,
) -> tuple[pd.DataFrame, pd.Series]:
    rng = np.random.default_rng(seed)
    dates = [d.strftime('%Y-%m-%d') for d in pd.bdate_range(start, periods=n_days)]
    vxn = 22.0 + np.cumsum(rng.normal(0.0, 0.3, n_days))
    vix = 18.0 + np.cumsum(rng.normal(0.0, 0.25, n_days))
    vix1d = 16.0 + np.cumsum(rng.normal(0.0, 0.4, n_days))
    realised = np.clip(vxn - 3.0 + rng.normal(0.0, 0.8, n_days), 5.0, None)

    rows = []
    for i, d in enumerate(dates):
        rows.append({'trade_date': d, 'symbol': 'VXN', 'open': vxn[i] + 99.0, 'high': vxn[i] + 1.0, 'low': vxn[i] - 1.0, 'close': float(vxn[i]), 'source': 'test'})
        rows.append({'trade_date': d, 'symbol': 'VIX', 'open': vix[i] + 99.0, 'high': vix[i] + 1.0, 'low': vix[i] - 1.0, 'close': float(vix[i]), 'source': 'test'})
        if include_vix1d:
            rows.append({'trade_date': d, 'symbol': 'VIX1D', 'open': vix1d[i] + 99.0, 'high': vix1d[i] + 1.0, 'low': vix1d[i] - 1.0, 'close': float(vix1d[i]), 'source': 'test'})
    return pd.DataFrame(rows), pd.Series(realised, index=dates)


def test_session_date_mapping() -> None:
    # Weekday before / at / after 18:00 ET
    assert IV.session_date_of('2026-11-16 17:59:59') == datetime.date(2026, 11, 16)  # Mon -> Mon
    assert IV.session_date_of('2026-11-16 18:00:00') == datetime.date(2026, 11, 17)  # Mon 18:00 -> Tue
    assert IV.session_date_of('2026-11-16 19:00:00') == datetime.date(2026, 11, 17)  # Mon 19:00 -> Tue
    assert IV.session_date_of('2026-11-17 09:30:00') == datetime.date(2026, 11, 17)  # Tue 09:30 -> Tue

    # Across a weekend (Fri 2026-11-20 .. Mon 2026-11-23)
    assert IV.session_date_of('2026-11-20 15:59:00') == datetime.date(2026, 11, 20)  # Fri RTH -> Fri
    assert IV.session_date_of('2026-11-20 18:00:00') == datetime.date(2026, 11, 23)  # Fri 18:00 -> Mon
    assert IV.session_date_of('2026-11-21 12:00:00') == datetime.date(2026, 11, 23)  # Sat -> Mon
    assert IV.session_date_of('2026-11-22 17:59:59') == datetime.date(2026, 11, 23)  # Sun pre-open -> Mon
    assert IV.session_date_of('2026-11-22 18:00:00') == datetime.date(2026, 11, 23)  # Sun 18:00 -> Mon
    assert IV.session_date_of('2026-11-22 19:00:00') == datetime.date(2026, 11, 23)  # Sun 19:00 -> Mon
    assert IV.session_date_of('2026-11-23 09:35:00') == datetime.date(2026, 11, 23)  # Mon 09:35 -> Mon

    # Tz-aware UTC vs ET equivalence (2026-11-16 23:00 UTC == 18:00 EST)
    utc_dt = datetime.datetime(2026, 11, 16, 23, 0, tzinfo=ZoneInfo('UTC'))
    assert IV.session_date_of(utc_dt) == datetime.date(2026, 11, 17)

    # DST fallback day (Sun 2026-11-01): 18:00 EST -> Mon 2026-11-02
    assert IV.session_date_of('2026-11-01 18:00:00-05:00') == datetime.date(2026, 11, 2)


def test_prefix_invariance() -> None:
    df, sig = _make_synthetic_history(n_days=90, start='2026-01-02')
    dates = sorted(df['trade_date'].unique())
    cutoff_idx = 70
    cutoff_date = dates[cutoff_idx]  # e.g. a weekday
    # Find a Monday..Thursday at index >= 70 so 19:00 maps to next day
    while pd.Timestamp(cutoff_date).weekday() >= 4:
        cutoff_idx += 1
        cutoff_date = dates[cutoff_idx]

    # Case A: RTH timestamp on cutoff_date -> session_date == cutoff_date -> only < cutoff_date usable
    ts_rth = f'{cutoff_date} 10:00:00'
    prefix_df = df[df['trade_date'] < cutoff_date].copy()
    prefix_sig = sig[sig.index < cutoff_date].copy()

    # Mutate all rows >= cutoff_date AND mutate open on all rows
    mutated_df = df.copy()
    mutated_df.loc[mutated_df['trade_date'] >= cutoff_date, 'close'] = 999.0
    mutated_df['open'] = 12345.0
    mutated_sig = sig.copy()
    mutated_sig.loc[mutated_sig.index >= cutoff_date] = 888.0

    f_prefix = IV.iv_features_at(ts_rth, 20000.0, prefix_sig, prefix_df)
    f_full = IV.iv_features_at(ts_rth, 20000.0, sig, df)
    f_mut = IV.iv_features_at(ts_rth, 20000.0, mutated_sig, mutated_df)
    for k in f_prefix:
        assert np.isclose(f_prefix[k], f_full[k], rtol=0, atol=1e-12), f'{k}: prefix != full'
        assert np.isclose(f_prefix[k], f_mut[k], rtol=0, atol=1e-12), f'{k}: prefix != mut'

    # Case B: Globex 19:00 ET on cutoff_date -> session_date == cutoff_date + 1 -> cutoff_date close IS usable
    ts_globex = f'{cutoff_date} 19:00:00'
    f_gbx_orig = IV.iv_features_at(ts_globex, 20000.0, sig, df)
    df_bump = df.copy()
    df_bump.loc[(df_bump['trade_date'] == cutoff_date) & (df_bump['symbol'] == 'VXN'), 'close'] += 10.0
    f_gbx_bump = IV.iv_features_at(ts_globex, 20000.0, sig, df_bump)
    assert f_gbx_bump['iv_expected_move_pts'] != f_gbx_orig['iv_expected_move_pts'], (
        '19:00 ET Globex timestamp must use same-calendar-day close (belongs to next session)'
    )
    # Meanwhile RTH 15:59 ET on cutoff_date must NOT see cutoff_date close
    ts_rth_end = f'{cutoff_date} 15:59:00'
    assert IV.iv_features_at(ts_rth_end, 20000.0, sig, df)['iv_expected_move_pts'] == \
           IV.iv_features_at(ts_rth_end, 20000.0, sig, df_bump)['iv_expected_move_pts']


def test_nan_warmup() -> None:
    df, sig = _make_synthetic_history(n_days=65, start='2026-01-02')
    dates = sorted(df['trade_date'].unique())

    # 0 prior sessions
    f0 = IV.iv_features_at(f'{dates[0]} 10:00:00', 20000.0, sig, df)
    assert all(np.isnan(v) for v in f0.values())

    # 59 prior sessions (indices 0..58 when evaluating on dates[59])
    f59 = IV.iv_features_at(f'{dates[59]} 10:00:00', 20000.0, sig, df)
    assert np.isfinite(f59['iv_expected_move_pts'])
    assert np.isfinite(f59['iv_term_ratio'])
    assert np.isnan(f59['iv_term_ratio_pct_roll60']), 'expected NaN at 59 sessions (< 60)'
    assert np.isnan(f59['vrp_z']), 'expected NaN vrp_z at 59 sessions (< 60)'

    # 60 prior sessions (indices 0..59 when evaluating on dates[60])
    f60 = IV.iv_features_at(f'{dates[60]} 10:00:00', 20000.0, sig, df)
    assert np.isfinite(f60['iv_term_ratio_pct_roll60']), 'expected finite at 60 sessions'
    assert np.isfinite(f60['vrp_z']), 'expected finite vrp_z at 60 sessions'


def test_vix1d_missing_before_start() -> None:
    df_no_1d, sig = _make_synthetic_history(n_days=70, start='2022-02-01', include_vix1d=False)
    dates = sorted(df_no_1d['trade_date'].unique())
    f = IV.iv_features_at(f'{dates[-1]} 10:00:00', 14000.0, sig, df_no_1d)
    assert np.isfinite(f['iv_expected_move_pts'])
    assert np.isfinite(f['vrp_z'])
    assert np.isnan(f['iv_term_ratio'])
    assert np.isnan(f['iv_term_ratio_pct_roll60'])

    # Also check partial history where VIX1D starts mid-series (warm-up applies from VIX1D start)
    df_full, sig2 = _make_synthetic_history(n_days=80, start='2022-04-01', include_vix1d=True)
    d_all = sorted(df_full['trade_date'].unique())
    vix1d_start = d_all[30]
    df_partial = df_full[~((df_full['symbol'] == 'VIX1D') & (df_full['trade_date'] < vix1d_start))].copy()

    # Before VIX1D start: NaN term ratio
    f_before = IV.iv_features_at(f'{vix1d_start} 10:00:00', 14000.0, sig2, df_partial)
    assert np.isnan(f_before['iv_term_ratio'])
    assert np.isnan(f_before['iv_term_ratio_pct_roll60'])

    # After 10 VIX1D sessions: term ratio finite, roll60 still NaN
    f_10 = IV.iv_features_at(f'{d_all[40]} 10:00:00', 14000.0, sig2, df_partial)
    assert np.isfinite(f_10['iv_term_ratio'])
    assert np.isnan(f_10['iv_term_ratio_pct_roll60'])

    # VIX-only equity holiday row (like Labor Day 2026-09-07) must not zero out term ratio on Tuesday
    df_hol = pd.concat([
        df_full,
        pd.DataFrame([{'trade_date': d_all[-1] + '_hol', 'symbol': 'VIX', 'close': 15.3}]),
    ], ignore_index=True)
    # Use a real calendar holiday after d_all[-1] (next weekday)
    next_bd = pd.bdate_range(d_all[-1], periods=2)[1].strftime('%Y-%m-%d')
    eval_after_hol = pd.bdate_range(next_bd, periods=2)[1].strftime('%Y-%m-%d')
    df_hol.loc[df_hol.index[-1], 'trade_date'] = next_bd
    f_before_hol = IV.iv_features_at(f'{next_bd} 10:00:00', 14000.0, sig2, df_full)
    f_after_hol = IV.iv_features_at(f'{eval_after_hol} 10:00:00', 14000.0, sig2, df_hol)
    assert math.isclose(f_after_hol['iv_term_ratio'], f_before_hol['iv_term_ratio'], rel_tol=0, abs_tol=1e-12)


def test_hand_arithmetic() -> None:
    # Construct 60 exact prior sessions with deterministic values
    dates = [d.strftime('%Y-%m-%d') for d in pd.bdate_range('2026-01-02', periods=61)]
    prior_dates = dates[:60]
    eval_date = dates[60]

    rows = []
    sig_map = {}
    for i, d in enumerate(prior_dates, start=1):
        # i=1..59 have ratio = 0.01*i (0.01..0.59); i=60 has 0.445 -> 44 prior values + self = 45/60 = 0.75
        vix_val = 20.0
        ratio = 0.445 if i == 60 else 0.01 * i
        vix1d_val = ratio * vix_val
        vxn_val = 25.2 if i == 60 else 20.0 + 0.1 * i
        # VRP_i = i (1..60) -> mean=30.5, sample std=sqrt(sum((i-30.5)^2)/59)
        sig_val = vxn_val - float(i)
        sig_map[d] = sig_val
        rows.extend([
            {'trade_date': d, 'symbol': 'VXN', 'close': vxn_val},
            {'trade_date': d, 'symbol': 'VIX', 'close': vix_val},
            {'trade_date': d, 'symbol': 'VIX1D', 'close': vix1d_val},
        ])

    df = pd.DataFrame(rows)
    nq_px = 20000.0
    res = IV.iv_features_at(f'{eval_date} 09:30:00', nq_px, sig_map, df)

    expected_move = 20000.0 * (25.2 / 100.0) / math.sqrt(252.0)
    expected_ratio = 0.445
    expected_pct = 45.0 / 60.0
    vals = np.arange(1.0, 61.0)
    expected_vrp_z = (60.0 - vals.mean()) / vals.std(ddof=1)

    assert math.isclose(res['iv_expected_move_pts'], expected_move, rel_tol=0, abs_tol=1e-12)
    assert math.isclose(res['iv_term_ratio'], expected_ratio, rel_tol=0, abs_tol=1e-12)
    assert math.isclose(res['iv_term_ratio_pct_roll60'], expected_pct, rel_tol=0, abs_tol=1e-12)
    assert math.isclose(res['vrp_z'], expected_vrp_z, rel_tol=0, abs_tol=1e-12)


def main() -> None:
    tests = [
        test_session_date_mapping,
        test_prefix_invariance,
        test_nan_warmup,
        test_vix1d_missing_before_start,
        test_hand_arithmetic,
    ]
    for fn in tests:
        fn()
        print(f'PASS {fn.__name__}')
    print(f'all {len(tests)} iv_features tests passed')


if __name__ == '__main__':
    main()
