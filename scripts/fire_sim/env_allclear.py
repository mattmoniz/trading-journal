#!/usr/bin/env python3
"""Environment ALL-CLEAR check + Probation Re-Entry layered on J95 winner (JOB J96, EXPLORE).

Prereg: docs/ENV_ALLCLEAR_PREREG_20261125.md
Family: env_allclear_20261125 (look 551 logged before outcome analysis)

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/env_allclear.py
"""
import heapq
import json
import math
import os
import sys

import numpy as np
import pandas as pd
import psycopg2

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm'))

import adaptive_switch as AS  # noqa: E402
import engine_b_ml as EB  # noqa: E402
import signal_skip_ml as SSM  # noqa: E402
import switch_day_replay as SD  # noqa: E402

SEED = AS.SEED
Z80 = AS.Z80

ENV_FEAT_COLS = [
    'vix1d_vix_z60',
    'vix1d_high',
    'prev_rth_range_z60',
    'overnight_range_z60',
    'open_abs_va_dist_z60',
    'open_outside_va',
    'or_exp_z60',
    'rv_15m_sigma',
]

ENV_FEAT_COLS_V2 = [
    'vix1d_vix_z60_v2',
    'vix1d_high_v2',
    'prev_rth_range_z60',
    'overnight_range_z60',
    'open_abs_va_dist_z60',
    'open_outside_va',
    'or_exp_z60',
    'rv_15m_sigma',
]

E1_GRID = [{'q_clear': q} for q in (0.33, 0.50, 0.60, 0.67)]
E2_GRID = [
    {'q_clear': q, 'delta_w': dw}
    for q in (0.50, 0.60, 0.67)
    for dw in (2, 3)
]
E3_GRID = [{'q_clear': q} for q in (0.33, 0.50, 0.60, 0.67)]
E4_GRID = [
    {'k_prob': kp, 'q_prob': qp}
    for kp in (2, 3, 5)
    for qp in (0.50, 0.67)
]


# ---------------------------------------------------------------------------
# Data Loaders (strictly non-sealed; exact 500V timestamps for amt_tell)
# ---------------------------------------------------------------------------

def load_tell_dataset_exact():
    """Load amt_tell with exact wall-clock fired_ts & exit_abs from 500V .bars.tsv files."""
    ds = AS.load_tell_dataset()
    df = ds['df'].copy()
    vb_rel = 'scratch/volbars500_full_20261028'
    vb_dir = SD.resolve_data_path(vb_rel)

    fired_ts_list = []
    exit_abs_list = []
    bars_cache = {}
    for r in df.itertuples():
        d_str = str(r.eff_session_date)
        if d_str not in bars_cache:
            p = os.path.join(vb_dir, f'{d_str}.bars.tsv')
            b = np.loadtxt(p, delimiter='\t', ndmin=2)
            bars_cache[d_str] = b[:, 2]  # end_sec since d_prev 18:00 ET
        ends = bars_cache[d_str]
        base_1800 = pd.Timestamp(d_str) - pd.Timedelta(hours=6)
        sig_i = int(r.sig)
        xj_i = int(r.xj)
        fired_ts_list.append(base_1800 + pd.Timedelta(seconds=float(ends[sig_i])))
        exit_abs_list.append(base_1800 + pd.Timedelta(seconds=float(ends[xj_i])))

    df['fired_ts'] = pd.to_datetime(fired_ts_list)
    df['exit_abs'] = pd.to_datetime(exit_abs_list)
    df['style_group'] = 'AMT_TELL'
    df = df.sort_values(['eff_session_date', 'fired_ts', 'id'], kind='mergesort').reset_index(drop=True)
    ds['df'] = df
    return ds


def load_unified_dataset_env(window_end='2026-11-24'):
    """Load unified_pool matching J95 and attach causal style_group ('FADE' vs 'CONT')."""
    ds = AS.load_unified_dataset(window_end=window_end)
    df = ds['df'].copy()
    is_fade = df['bet_class'].astype(str).isin(['VALUE_FADE', 'GLOBEX_LEVEL'])
    df['style_group'] = np.where(is_fade, 'FADE', 'CONT')
    ds['df'] = df
    return ds


def load_env_sources(bar_start, bar_end):
    """Load strictly non-sealed macro, VA, event, and 1-min bar sources from PostgreSQL."""
    e = EB.load_env()
    conn = psycopg2.connect(
        host=e.get('DB_HOST', 'localhost'),
        port=int(e.get('DB_PORT', 5432)),
        dbname=e['DB_NAME'],
        user=e['DB_USER'],
        password=e['DB_PASSWORD'],
    )
    try:
        iv_df = pd.read_sql(
            """
            SELECT trade_date::date AS trade_date, symbol, close::float AS close
            FROM iv_daily_history
            WHERE symbol IN ('VIX', 'VIX1D')
              AND (trade_date < %s OR trade_date >= %s)
            ORDER BY trade_date
            """,
            conn,
            params=(EB.SEALED_START, EB.BACKFILL_MIN),
        )
        iv_piv = iv_df.pivot(index='trade_date', columns='symbol', values='close').sort_index()
        iv_piv.index = pd.to_datetime(iv_piv.index)

        iv_v2_df = pd.read_sql(
            """
            SELECT trade_date::date AS trade_date, symbol, close::float AS close
            FROM iv_daily_history
            WHERE symbol IN ('VIX', 'VIX1D')
              AND close > 0
            ORDER BY trade_date
            """,
            conn,
        )
        iv_v2_piv = iv_v2_df.pivot(index='trade_date', columns='symbol', values='close').sort_index()
        iv_v2_piv.index = pd.to_datetime(iv_v2_piv.index)

        ev_df = pd.read_sql(
            """
            SELECT DISTINCT event_date::date AS event_date
            FROM event_calendar
            WHERE event_type IN ('CPI', 'NFP', 'FOMC_DECISION')
            """,
            conn,
        )
        events = {str(d) for d in ev_df['event_date']}

        va_df = pd.read_sql(
            """
            SELECT trade_date::date AS trade_date, vah::float AS vah, val::float AS val, poc::float AS poc
            FROM developing_value_log
            WHERE (trade_date < %s OR trade_date >= %s)
              AND trade_date >= %s
            ORDER BY trade_date
            """,
            conn,
            params=(EB.SEALED_START, EB.BACKFILL_MIN, bar_start[:10]),
        )
        va_df['trade_date'] = va_df['trade_date'].astype(str)

        bars_df = pd.read_sql(
            """
            SELECT ts, open::float AS open, high::float AS high, low::float AS low,
                   close::float AS close, num_trades::float AS num_trades, volume::float AS volume
            FROM price_bars_primary
            WHERE symbol = 'NQ'
              AND ts >= %s
              AND ts < %s
              AND (ts < %s OR ts >= %s)
            ORDER BY ts
            """,
            conn,
            params=(bar_start, bar_end, EB.SEALED_START, EB.BACKFILL_MIN),
        )
        bars_df['ts'] = SSM._to_naive_et_series(bars_df['ts'])
        bars_df = bars_df.sort_values('ts').reset_index(drop=True)
    finally:
        conn.close()

    EB.assert_no_sealed_dates(bars_df['ts'].dt.date.astype(str), label='env bars')
    EB.assert_no_sealed_dates(va_df['trade_date'], label='env va')
    return {'iv': iv_piv, 'iv_v2': iv_v2_piv, 'events': events, 'va': va_df, 'bars': bars_df}


# ---------------------------------------------------------------------------
# Causal Sigma-Scaled Environment Feature Builder (Zero Lookahead, Zero ROC)
# ---------------------------------------------------------------------------

def _causal_z_from_history(hist_vals, cur_val, min_periods=10, clip=4.0):
    """Return (cur_val - mean) / std over strictly prior values (up to 60), clipped."""
    if not np.isfinite(cur_val):
        return 0.0
    arr = np.asarray([v for v in hist_vals[-60:] if np.isfinite(v)], dtype=float)
    if len(arr) < min_periods:
        return 0.0
    sd = float(arr.std(ddof=1))
    if sd <= 1e-9:
        return 0.0
    z = (float(cur_val) - float(arr.mean())) / sd
    return float(max(-clip, min(clip, z)))


def _prepare_env_bar_structures(sources):
    """Precompute bar arrays (via signal_skip_ml) + causal rolling RV/OR/GLX distributions."""
    bar_arr = SSM._prepare_bar_arrays(sources['bars'])
    b = sources['bars'].sort_values('ts').reset_index(drop=True)
    ts = b['ts']
    ts_ns = b['ts'].values.astype('datetime64[ns]').astype(np.int64)
    o = b['open'].values.astype(float)
    h = b['high'].values.astype(float)
    l = b['low'].values.astype(float)
    c = b['close'].values.astype(float)

    hm = ts.dt.hour.values * 60 + ts.dt.minute.values
    is_rth = (hm >= 570) & (hm <= 959)
    tod_bucket = (hm // 15) * 15
    eff_d = np.where(hm >= 1080, (ts + pd.Timedelta(days=1)).dt.date.astype(str), ts.dt.date.astype(str))
    sess = np.where(is_rth, 'RTH', 'GLX')

    # 1-min close-to-close return (masked across >5m gaps)
    dt_sec = np.diff(ts_ns, prepend=ts_ns[0]) / 1e9
    ret1 = np.where((dt_sec > 0) & (dt_sec <= 300.0), np.diff(c, prepend=c[0]), 0.0)
    rv15_pts = np.sqrt(pd.Series(ret1 * ret1).rolling(15, min_periods=15).sum().values)

    # Map causal ADR20 per eff_d
    adr_map = bar_arr['adr_map']
    adr_vec = np.array([adr_map.get(str(d), np.nan) for d in eff_d], dtype=float)
    rv15_adr = rv15_pts / np.where(np.isfinite(adr_vec) & (adr_vec > 0), adr_vec, np.nan)

    # Causal cumulative session range so far & opening-30m range per bar
    tmp = pd.DataFrame({
        'eff_d': eff_d,
        'sess': sess,
        'tod': tod_bucket,
        'hm': hm,
        'o': o,
        'h': h,
        'l': l,
        'rv15_adr': rv15_adr,
    })

    # Per (eff_d, sess) running high/low up to each bar, plus OR30 (first 30 min of session)
    cum_hi = tmp.groupby(['eff_d', 'sess'], sort=False)['h'].cummax().values
    cum_lo = tmp.groupby(['eff_d', 'sess'], sort=False)['l'].cummin().values
    sess_rng_sofar_adr = (cum_hi - cum_lo) / np.where(np.isfinite(adr_vec) & (adr_vec > 0), adr_vec, np.nan)

    # Opening range so far (RTH: 09:30..09:59; GLX: 18:00..18:29) clamped after first 30 min
    in_or = ((sess == 'RTH') & (hm >= 570) & (hm <= 599)) | ((sess == 'GLX') & (hm >= 1080) & (hm <= 1109))
    tmp['or_h'] = np.where(in_or, h, np.nan)
    tmp['or_l'] = np.where(in_or, l, np.nan)
    or_hi = tmp.groupby(['eff_d', 'sess'], sort=False)['or_h'].cummax().ffill().values
    or_lo = tmp.groupby(['eff_d', 'sess'], sort=False)['or_l'].cummin().ffill().values
    # Reset ffill across session boundaries by masking where sess has no OR bars yet
    has_or = tmp.groupby(['eff_d', 'sess'], sort=False)['or_h'].cumcount().values >= 0
    or_started = tmp.assign(in_or=in_or.astype(int)).groupby(['eff_d', 'sess'], sort=False)['in_or'].cumsum().values > 0
    or_rng_adr = np.where(or_started & np.isfinite(adr_vec) & (adr_vec > 0), (or_hi - or_lo) / adr_vec, np.nan)

    # Session open price (first bar open of (eff_d, sess))
    sess_open_map = tmp.groupby(['eff_d', 'sess'], sort=False)['o'].first().to_dict()

    # Causal trailing-60-session (mean, std) per (sess, tod_bucket, eff_d) for rv15_adr, glx_sofar, or_rng_adr
    tmp['sess_rng_adr'] = sess_rng_sofar_adr
    tmp['or_rng_adr'] = or_rng_adr
    buck = tmp.groupby(['sess', 'tod', 'eff_d'], sort=True).agg(
        rv_med=('rv15_adr', 'median'),
        rng_last=('sess_rng_adr', 'last'),
        or_last=('or_rng_adr', 'last'),
    ).reset_index()

    tod_dist = {}
    for (s_val, t_val), g in buck.groupby(['sess', 'tod'], sort=False):
        g = g.sort_values('eff_d')
        ds = g['eff_d'].values
        rvs = g['rv_med'].values
        rngs = g['rng_last'].values
        ors = g['or_last'].values
        for idx, d_str in enumerate(ds):
            lo_i = max(0, idx - 60)
            rv_hist = rvs[lo_i:idx]
            rng_hist = rngs[lo_i:idx]
            or_hist = ors[lo_i:idx]
            tod_dist[(s_val, int(t_val), str(d_str))] = (
                rv_hist[np.isfinite(rv_hist)],
                rng_hist[np.isfinite(rng_hist)],
                or_hist[np.isfinite(or_hist)],
            )

    return {
        'bar_arr': bar_arr,
        'ts_ns': ts_ns,
        'rv15_adr': rv15_adr,
        'sess_rng_sofar_adr': sess_rng_sofar_adr,
        'or_rng_adr': or_rng_adr,
        'sess_open_map': sess_open_map,
        'tod_dist': tod_dist,
        'adr_map': adr_map,
    }


def build_env_features(df, sources):
    """Build strictly causal, non-directional environment features for every row of df."""
    EB.assert_no_sealed_dates(df['eff_session_date'], label='env_features df')
    env_bars = _prepare_env_bar_structures(sources)

    # Precompute causal session-level macro features & trailing-60-session histories
    # Slice bars to [d - 60 days, d + 1 day] via searchsorted so EB.build_macro_features_for_session is O(1) per day
    sess_keys = sorted({(str(r.eff_session_date), str(r.sess)) for r in df.itertuples()})
    bars_full = sources['bars']
    bars_ts_ns = env_bars['ts_ns']
    macro_raw = {}
    for d_str, s_val in sess_keys:
        w_lo = int((pd.Timestamp(d_str) - pd.Timedelta(days=60)).value)
        w_hi = int((pd.Timestamp(d_str) + pd.Timedelta(days=1)).value)
        i0 = int(np.searchsorted(bars_ts_ns, w_lo, side='left'))
        i1 = int(np.searchsorted(bars_ts_ns, w_hi, side='right'))
        src_win = {
            'iv': sources['iv'],
            'events': sources['events'],
            'va': sources['va'],
            'bars': bars_full.iloc[i0:i1],
        }
        if 'iv_v2' in sources:
            src_win['iv_v2'] = sources['iv_v2']
        macro_raw[(d_str, s_val)] = EB.build_macro_features_for_session(d_str, s_val, src_win)

    # Build session-level causal z-scores per session type (RTH & GLX separate)
    va_df = sources['va']
    macro_z = {}
    for s_val in ('RTH', 'GLX'):
        s_dates = sorted({d for (d, s) in sess_keys if s == s_val})
        hist_vixr = []
        hist_vixr_v2 = []
        hist_prev_rng = []
        hist_glx_rng = []
        hist_va_abs = []
        for d_str in s_dates:
            mac = macro_raw[(d_str, s_val)]
            vixr = mac['vix1d_vix_ratio']
            vix_pct = mac['vix1d_vix_pct60']
            vixr_v2 = mac['vix1d_vix_ratio_v2']
            prev_rng = mac['prev_rth_range_adr20']
            glx_rng = mac['glx_range_adr20']

            # Open vs prior VA (for RTH: EB's open_vs_va; for GLX: 18:00 open vs prior RTH VA)
            if s_val == 'RTH':
                open_va_raw = mac['open_vs_va']
                px_open = env_bars['sess_open_map'].get((d_str, 'RTH'), np.nan)
            else:
                px_open = env_bars['sess_open_map'].get((d_str, 'GLX'), np.nan)
                open_va_raw = 0.0

            va_vis = va_df[va_df['trade_date'] < d_str]
            if np.isfinite(px_open) and len(va_vis) > 0:
                last_va = va_vis.iloc[-1]
                vah = float(last_va['vah'])
                val = float(last_va['val'])
                poc = float(last_va['poc'])
                va_w = max(vah - val, 1.0)
                va_abs = abs(float(px_open) - poc) / va_w
                outside_va = 1.0 if (px_open > vah or px_open < val) else 0.0
            else:
                va_abs = abs(float(open_va_raw)) if np.isfinite(open_va_raw) else np.nan
                outside_va = 0.0

            macro_z[(d_str, s_val)] = {
                'vix1d_vix_z60': _causal_z_from_history(hist_vixr, vixr),
                'vix1d_high': 1.0 if (np.isfinite(vix_pct) and vix_pct >= (2.0 / 3.0)) else 0.0,
                'vix1d_vix_z60_v2': _causal_z_from_history(hist_vixr_v2, vixr_v2),
                'vix1d_high_v2': float(mac['vix1d_high_v2']),
                'prev_rth_range_z60': _causal_z_from_history(hist_prev_rng, prev_rng),
                'rth_glx_range_z60': _causal_z_from_history(hist_glx_rng, glx_rng) if s_val == 'RTH' else 0.0,
                'open_abs_va_dist_z60': _causal_z_from_history(hist_va_abs, va_abs),
                'open_outside_va': outside_va,
            }

            if np.isfinite(vixr):
                hist_vixr.append(float(vixr))
            if np.isfinite(vixr_v2):
                hist_vixr_v2.append(float(vixr_v2))
            if np.isfinite(prev_rng):
                hist_prev_rng.append(float(prev_rng))
            if s_val == 'RTH' and np.isfinite(glx_rng):
                hist_glx_rng.append(float(glx_rng))
            if np.isfinite(va_abs):
                hist_va_abs.append(float(va_abs))

    # Fire-level intraday causal features (strictly ts <= floor(fired_ts) - 1 min)
    ts_ns = env_bars['ts_ns']
    rv15_arr = env_bars['rv15_adr']
    glx_sofar_arr = env_bars['sess_rng_sofar_adr']
    or_arr = env_bars['or_rng_adr']
    tod_dist = env_bars['tod_dist']

    out_rows = []
    for r in df.itertuples():
        d_str = str(r.eff_session_date)
        s_val = str(r.sess)
        fts = pd.Timestamp(r.fired_ts)
        hm = fts.hour * 60 + fts.minute
        tod_b = (hm // 15) * 15

        t_end = fts.floor('min') - pd.Timedelta(minutes=1)
        t_end_ns = int(t_end.to_datetime64().astype('datetime64[ns]').astype(np.int64))
        b_idx = int(np.searchsorted(ts_ns, t_end_ns, side='right')) - 1
        lag_min = float((t_end_ns - ts_ns[b_idx]) / 60e9) if b_idx >= 0 else 999.0

        mz = macro_z[(d_str, s_val)]
        rv_sig = 0.0
        or_z = 0.0
        on_rng_z = mz['rth_glx_range_z60']

        if b_idx >= 0 and lag_min <= 10.0:
            hm_end = t_end.hour * 60 + t_end.minute
            tod_end = (hm_end // 15) * 15
            hist_tuple = tod_dist.get((s_val, tod_end, d_str))
            if hist_tuple is not None:
                rv_h, rng_h, or_h = hist_tuple
                rv_sig = _causal_z_from_history(rv_h, rv15_arr[b_idx])
                or_z = _causal_z_from_history(or_h, or_arr[b_idx])
                if s_val == 'GLX':
                    on_rng_z = _causal_z_from_history(rng_h, glx_sofar_arr[b_idx])

        out_rows.append({
            'id': int(r.id),
            'tod_bucket': int(tod_b),
            'vix1d_vix_z60': mz['vix1d_vix_z60'],
            'vix1d_high': mz['vix1d_high'],
            'vix1d_vix_z60_v2': mz['vix1d_vix_z60_v2'],
            'vix1d_high_v2': mz['vix1d_high_v2'],
            'prev_rth_range_z60': mz['prev_rth_range_z60'],
            'overnight_range_z60': on_rng_z,
            'open_abs_va_dist_z60': mz['open_abs_va_dist_z60'],
            'open_outside_va': mz['open_outside_va'],
            'or_exp_z60': or_z,
            'rv_15m_sigma': rv_sig,
        })

    return pd.DataFrame(out_rows)


# ---------------------------------------------------------------------------
# Causal Hierarchical Empirical-Bayes Environment Scorer
# ---------------------------------------------------------------------------

def _solve_ridge(X, r, lam, beta_prior=None):
    """Solve (X^T X + lam I) beta = X^T r (+ lam * beta_prior)."""
    d = X.shape[1]
    if len(X) == 0:
        return np.zeros(d, dtype=float) if beta_prior is None else beta_prior.copy()
    A = X.T @ X + lam * np.eye(d, dtype=float)
    b = X.T @ r
    if beta_prior is not None:
        b = b + lam * beta_prior
    return np.linalg.solve(A, b)


def compute_causal_env_scores(df, env_df, lam_grp=100.0, lam_unit=50.0, tod_m_grp=30.0, tod_m_unit=20.0, feat_cols=None):
    """Compute strictly causal per-unit environment score, expected $/tr, and percentile rank.

    Updated at every session boundary dec_t(d, sess) using ONLY closed trades with exit_abs < dec_t.
    Defaults to ENV_FEAT_COLS_V2 when v2 columns are present in env_df, falling back to ENV_FEAT_COLS.
    """
    n_rows = len(df)
    cols = list(feat_cols) if feat_cols is not None else (
        ENV_FEAT_COLS_V2 if all(c in env_df.columns for c in ENV_FEAT_COLS_V2) else ENV_FEAT_COLS
    )
    Z = env_df[cols].values.astype(float)
    Z = np.where(np.isfinite(Z), Z, 0.0)
    d_feat = Z.shape[1]

    ys = df['y'].values.astype(float)
    exit_ns = df['exit_abs'].values.astype('datetime64[ns]').astype(np.int64)
    udirs = df['unit_dir'].astype(str).values
    groups = (df['style_group'].astype(str) + '|' + df['sess'].astype(str)).values
    tods = env_df['tod_bucket'].values.astype(int)
    dates = df['eff_session_date'].astype(str).values
    sesses = df['sess'].astype(str).values

    # Order session boundaries (d, sess) chronologically by dec_t
    sess_pairs = sorted(
        {(dates[i], sesses[i]) for i in range(n_rows)},
        key=lambda ds: SD.decision_time_for_session(ds[0], ds[1]).value,
    )

    # Pre-index rows per (d, sess)
    rows_by_ds = {}
    for i in range(n_rows):
        rows_by_ds.setdefault((dates[i], sesses[i]), []).append(i)

    # Heap of all trades ordered by exit_ns; also keep seen prior fires (< dec_t) per unit and group
    exit_heap = [(int(exit_ns[i]), i) for i in range(n_rows)]
    heapq.heapify(exit_heap)
    closed_idx = []
    seen_fires_by_u = {}
    seen_fires_by_g = {}

    env_score = np.zeros(n_rows, dtype=float)
    mu_hat = np.zeros(n_rows, dtype=float)
    env_pct = np.full(n_rows, 0.5, dtype=float)

    for d_str, s_val in sess_pairs:
        dec_t_ns = int(SD.decision_time_for_session(d_str, s_val).value)
        while exit_heap and exit_heap[0][0] < dec_t_ns:
            _, idx_c = heapq.heappop(exit_heap)
            closed_idx.append(idx_c)

        cur_rows = rows_by_ds[(d_str, s_val)]

        if len(closed_idx) >= 10:
            c_arr = np.asarray(closed_idx, dtype=int)
            y_c = ys[c_arr]
            if len(y_c) >= 50:
                p01, p99 = np.quantile(y_c, [0.01, 0.99])
                y_win = np.clip(y_c, p01, p99)
            else:
                y_win = y_c

            pool_mean = float(y_win.mean())
            u_c = udirs[c_arr]
            g_c = groups[c_arr]
            t_c = tods[c_arr]
            Z_c = Z[c_arr]

            # Causal EB unit means
            u_means = {}
            for u in np.unique(u_c):
                m_u = (u_c == u)
                nu = int(m_u.sum())
                u_means[u] = (float(y_win[m_u].sum()) + 10.0 * pool_mean) / (nu + 10.0)
            r_c = y_win - np.array([u_means.get(u, pool_mean) for u in u_c], dtype=float)

            # Fit per (style_group|sess) prior beta_grp and delta_grp
            grp_models = {}
            for grp_key in {groups[i] for i in cur_rows}:
                mg = (g_c == grp_key)
                if int(mg.sum()) >= 30:
                    beta_g = _solve_ridge(Z_c[mg], r_c[mg], lam_grp)
                    res_g = r_c[mg] - Z_c[mg] @ beta_g
                    delta_g = {}
                    tc_g = t_c[mg]
                    for b_val in np.unique(tc_g):
                        mb = (tc_g == b_val)
                        delta_g[int(b_val)] = float(res_g[mb].sum() / (int(mb.sum()) + tod_m_grp))
                else:
                    beta_g = np.zeros(d_feat, dtype=float)
                    delta_g = {}
                grp_models[grp_key] = (beta_g, delta_g)

            # Fit per active unit shrunk beta_u and delta_u, then score current session fires
            rows_by_u = {}
            for i in cur_rows:
                rows_by_u.setdefault(udirs[i], []).append(i)

            for u, u_cur_rows in rows_by_u.items():
                grp_key = groups[u_cur_rows[0]]
                beta_g, delta_g = grp_models[grp_key]
                mu_u = u_means.get(u, pool_mean)

                mu_mask = (u_c == u)
                if int(mu_mask.sum()) >= 10:
                    beta_u = _solve_ridge(Z_c[mu_mask], r_c[mu_mask], lam_unit, beta_prior=beta_g)
                    res_u = r_c[mu_mask] - Z_c[mu_mask] @ beta_u
                    delta_u = dict(delta_g)
                    tc_u = t_c[mu_mask]
                    for b_val in np.unique(tc_u):
                        mb = (tc_u == b_val)
                        bg_off = delta_g.get(int(b_val), 0.0)
                        delta_u[int(b_val)] = float((res_u[mb].sum() + tod_m_unit * bg_off) / (int(mb.sum()) + tod_m_unit))
                else:
                    beta_u = beta_g
                    delta_u = delta_g

                # Causal reference distribution from strictly prior fires of u (or group fallback)
                prior_idx = seen_fires_by_u.get(u, [])
                if len(prior_idx) < 15:
                    prior_idx = seen_fires_by_g.get(grp_key, [])

                if len(prior_idx) >= 10:
                    p_arr = np.asarray(prior_idx, dtype=int)
                    p_tod = np.array([delta_u.get(int(tods[pi]), 0.0) for pi in p_arr], dtype=float)
                    ref_scores = Z[p_arr] @ beta_u + p_tod
                else:
                    ref_scores = None

                for i in u_cur_rows:
                    sc = float(Z[i] @ beta_u + delta_u.get(int(tods[i]), 0.0))
                    env_score[i] = sc
                    mu_hat[i] = mu_u + sc
                    if ref_scores is not None:
                        env_pct[i] = float((ref_scores <= sc).mean())
                    else:
                        env_pct[i] = 0.5

        # After scoring (d_str, s_val) pre-decision, add its fires to seen prior fires for future sessions
        for i in cur_rows:
            seen_fires_by_u.setdefault(udirs[i], []).append(i)
            seen_fires_by_g.setdefault(groups[i], []).append(i)

    return pd.DataFrame({
        'id': df['id'].values.astype(int),
        'env_score': env_score,
        'mu_hat': mu_hat,
        'env_pct': env_pct,
    })


# ---------------------------------------------------------------------------
# E0 (J95 Winner) + E1, E2, E3, E4 Simulators (Strictly Causal)
# ---------------------------------------------------------------------------

def _e0_bench_triggered(hist, ks, cap, w_down=5):
    """Exact S2 bench condition (cond_a or cond_b) on closed history hist."""
    if len(hist) >= w_down:
        hist_counts = [x[2] for x in hist]
        floor_down = AS._causal_scaled_floor(hist_counts, w_down, ks, cap_val=15 if cap else None)
        tail = hist[-w_down:]
        tot_fires = sum(x[2] for x in tail)
        pnls = np.array([x[1] for x in tail], dtype=float)
        cond_a = False
        if tot_fires >= floor_down and pnls.sum() < 0:
            losing_frac = float((pnls < 0).mean())
            sd_w = float(pnls.std(ddof=1)) if len(pnls) > 1 else 0.0
            ci80_ub = float(pnls.mean() + Z80 * sd_w / math.sqrt(len(pnls)))
            cond_a = (losing_frac >= 0.70) or (ci80_ub < 0)

        cond_b = False
        if len(hist) >= 3 and hist[-1][1] < 0 and hist[-2][1] < 0 and hist[-3][1] < 0:
            cum3_loss = -(hist[-1][1] + hist[-2][1] + hist[-3][1])
            prior_losses = [-x[1] for x in hist[-60:] if x[1] < 0]
            if len(prior_losses) >= 5:
                cond_b = cum3_loss > float(np.median(prior_losses))
        return cond_a or cond_b
    return False


def _e0_earned(hist, d, di, bench_day, bench_active_len, ks, cap, c_min=5, w_up=7, active_req=3, base_cap_up=20):
    """Exact S2 unbench (EARNED) condition on closed history hist."""
    trading_days_since = di[d] - di[bench_day]
    active_days_since = len(hist) - bench_active_len
    if trading_days_since < c_min or active_days_since < active_req or len(hist) < w_up:
        return False
    hist_counts = [x[2] for x in hist]
    cap_val = max(w_up, int(round(base_cap_up * w_up / 7.0))) if cap else None
    floor_up = AS._causal_scaled_floor(hist_counts, w_up, ks, cap_val=cap_val)
    tail = hist[-w_up:]
    tot_fires = sum(x[2] for x in tail)
    pnls = np.array([x[1] for x in tail], dtype=float)
    half = w_up // 2
    sd_w = float(pnls.std(ddof=1)) if len(pnls) > 1 else 0.0
    ci80_lb = float(pnls.mean() - Z80 * sd_w / math.sqrt(len(pnls)))
    return (
        tot_fires >= floor_up
        and pnls.mean() > 0
        and ci80_lb > 0
        and pnls[:half].sum() > 0
        and pnls[half:].sum() > 0
    )


def _prep_unit_day_index(unit_df, all_days):
    sess = str(unit_df['sess'].iloc[0])
    active_days = sorted(unit_df['eff_session_date'].astype(str).unique())
    all_set = sorted(set(all_days) | set(active_days))
    di = {d: i for i, d in enumerate(all_set)}
    day_fires = {}
    day_rows = {}
    for d, g in unit_df.groupby(unit_df['eff_session_date'].astype(str), sort=True):
        day_fires[d] = (g['exit_abs'].values, g['y'].values.astype(float))
        day_rows[d] = g.sort_values(['fired_ts', 'id'], kind='mergesort')

    # Precompute causal closed history per active day in O(D) incremental pass
    day_hists = {}
    pending = []
    for d in active_days:
        dec_t = SD.decision_time_for_session(d, sess).to_datetime64()
        hist = []
        for d_prev in active_days:
            if d_prev >= d:
                break
            ex_arr, y_arr = day_fires[d_prev]
            res = ex_arr < dec_t
            n_res = int(res.sum())
            if n_res > 0:
                hist.append((d_prev, float(y_arr[res].sum()), n_res))
        day_hists[d] = hist
    return sess, active_days, di, day_fires, day_rows, day_hists


def _build_unit_cache(df, all_days):
    cache = []
    for udir, g in df.groupby('unit_dir', sort=False):
        if len(g) == 0:
            continue
        sess, active_days, di, day_fires, day_rows, day_hists = _prep_unit_day_index(g, all_days)
        # Extract lightweight tuples for fast iteration without itertuples overhead
        day_fire_tuples = {}
        for d in active_days:
            dr = day_rows[d]
            day_fire_tuples[d] = list(zip(
                dr.index.values.tolist(),
                dr['env_pct'].values.astype(float).tolist(),
                dr['fired_ts'].values.astype('datetime64[ns]').astype(np.int64).tolist(),
                dr['exit_abs'].values.astype('datetime64[ns]').astype(np.int64).tolist(),
                dr['y'].values.astype(float).tolist(),
            ))
        cache.append((udir, sess, active_days, di, day_hists, day_fire_tuples))
    return cache


def simulate_e1_dataset(df, all_days, day_schedule, default_s2, q_clear=0.50, arm_schedule=None, unit_cache=None):
    """E1: turn back on only if EARNED (E0) AND ALL-CLEAR (env_pct >= q_clear)."""
    taken = np.ones(len(df), dtype=bool)
    uc = unit_cache if unit_cache is not None else _build_unit_cache(df, all_days)
    for _, _, active_days, di, day_hists, day_fire_tuples in uc:
        on = True
        earned_ready = False
        bench_day = None
        bench_active_len = 0

        for d in active_days:
            s2p = day_schedule.get(d, default_s2)
            ks, cap = s2p['k_scale'], s2p['cap_at_s1']
            qc = arm_schedule[d]['q_clear'] if (arm_schedule and d in arm_schedule) else q_clear
            hist = day_hists[d]

            if on:
                if _e0_bench_triggered(hist, ks, cap):
                    on = False
                    earned_ready = False
                    bench_day = d
                    bench_active_len = len(hist)
            else:
                earned_ready = _e0_earned(hist, d, di, bench_day, bench_active_len, ks, cap)

            for r_idx, ep, _, _, _ in day_fire_tuples[d]:
                if on:
                    taken[r_idx] = True
                elif earned_ready and ep >= qc:
                    on = True
                    earned_ready = False
                    taken[r_idx] = True
                else:
                    taken[r_idx] = False
    return taken


def simulate_e2_dataset(df, all_days, day_schedule, default_s2, q_clear=0.60, delta_w=2, arm_schedule=None, unit_cache=None):
    """E2: ALL-CLEAR shortens EARNED in good env, lengthens EARNED in bad env."""
    taken = np.ones(len(df), dtype=bool)
    uc = unit_cache if unit_cache is not None else _build_unit_cache(df, all_days)
    for _, _, active_days, di, day_hists, day_fire_tuples in uc:
        on = True
        bench_day = None
        bench_active_len = 0

        for d in active_days:
            s2p = day_schedule.get(d, default_s2)
            ks, cap = s2p['k_scale'], s2p['cap_at_s1']
            ap = arm_schedule.get(d) if arm_schedule else None
            qc = ap['q_clear'] if ap else q_clear
            dw = ap['delta_w'] if ap else delta_w
            hist = day_hists[d]

            if on:
                if _e0_bench_triggered(hist, ks, cap):
                    on = False
                    bench_day = d
                    bench_active_len = len(hist)

            earned_memo = {}
            for r_idx, ep, _, _, _ in day_fire_tuples[d]:
                if on:
                    taken[r_idx] = True
                else:
                    if ep >= qc:
                        key = (max(3, 7 - dw), max(2, 5 - dw), 2)
                    elif ep <= 1.0 - qc:
                        key = (7 + dw, 5 + dw, 4)
                    else:
                        key = (7, 5, 3)
                    if key not in earned_memo:
                        w_eff, c_eff, act_req = key
                        earned_memo[key] = _e0_earned(
                            hist, d, di, bench_day, bench_active_len, ks, cap,
                            c_min=c_eff, w_up=w_eff, active_req=act_req,
                        )
                    if earned_memo[key]:
                        on = True
                        taken[r_idx] = True
                    else:
                        taken[r_idx] = False
    return taken


def simulate_e3_dataset(df, q_clear=0.50, arm_schedule=None):
    """E3: ALL-CLEAR standalone gate on always-on."""
    if not arm_schedule:
        return (df['env_pct'].values.astype(float) >= float(q_clear))
    dates = df['eff_session_date'].astype(str).values
    q_vec = np.array([arm_schedule.get(d, {}).get('q_clear', q_clear) for d in dates], dtype=float)
    return (df['env_pct'].values.astype(float) >= q_vec)


def simulate_e4_dataset(df, all_days, day_schedule, default_s2, k_prob=3, q_prob=0.67, arm_schedule=None, L_streak=2, unit_cache=None):
    """E4 (Amendment): Probation re-entry after EARNED; best-band only until k closed trades >= 0; streak->BENCHED."""
    taken = np.ones(len(df), dtype=bool)
    episodes_all = []
    uc = unit_cache if unit_cache is not None else _build_unit_cache(df, all_days)

    for udir, _, active_days, di, day_hists, day_fire_tuples in uc:
        state = 'ON'
        bench_day = None
        bench_active_len = 0

        prob_heap = []  # (exit_ns, y_val)
        prob_closed = []
        prob_streak = 0
        cur_ep = None

        for d in active_days:
            s2p = day_schedule.get(d, default_s2)
            ks, cap = s2p['k_scale'], s2p['cap_at_s1']
            ap = arm_schedule.get(d) if arm_schedule else None
            kp = ap['k_prob'] if ap else k_prob
            qp = ap['q_prob'] if ap else q_prob
            hist = day_hists[d]

            if state == 'ON':
                if _e0_bench_triggered(hist, ks, cap):
                    state = 'BENCHED'
                    bench_day = d
                    bench_active_len = len(hist)
            elif state == 'PROBATION':
                if _e0_bench_triggered(hist, ks, cap):
                    state = 'BENCHED'
                    bench_day = d
                    bench_active_len = len(hist)
                    if cur_ep is not None:
                        cur_ep['outcome'] = 'E0_REBENCHED'
                        cur_ep['end_date'] = d
                        episodes_all.append(cur_ep)
                        cur_ep = None
            if state == 'BENCHED':
                if _e0_earned(hist, d, di, bench_day, bench_active_len, ks, cap):
                    state = 'PROBATION'
                    prob_heap = []
                    prob_closed = []
                    prob_streak = 0
                    cur_ep = {
                        'unit': udir,
                        'start_date': d,
                        'end_date': None,
                        'outcome': 'OPEN_AT_END',
                        'prob_trades': 0,
                        'prob_pnl': 0.0,
                    }

            for r_idx, ep, fts_ns, ex_ns, y_val in day_fire_tuples[d]:
                if state == 'PROBATION':
                    while prob_heap and prob_heap[0][0] < fts_ns:
                        _, py = heapq.heappop(prob_heap)
                        prob_closed.append(py)
                        prob_streak = (prob_streak + 1) if py < 0.0 else 0
                    if prob_streak >= L_streak:
                        state = 'BENCHED'
                        bench_day = d
                        bench_active_len = len(hist)
                        if cur_ep is not None:
                            cur_ep['outcome'] = 'FAILED_STREAK'
                            cur_ep['end_date'] = d
                            cur_ep['prob_pnl'] = round(float(sum(prob_closed)), 2)
                            episodes_all.append(cur_ep)
                            cur_ep = None
                    elif len(prob_closed) >= kp and sum(prob_closed) >= 0.0:
                        state = 'ON'
                        if cur_ep is not None:
                            cur_ep['outcome'] = 'SURVIVED'
                            cur_ep['end_date'] = d
                            cur_ep['prob_pnl'] = round(float(sum(prob_closed)), 2)
                            episodes_all.append(cur_ep)
                            cur_ep = None

                if state == 'ON':
                    taken[r_idx] = True
                elif state == 'BENCHED':
                    taken[r_idx] = False
                else:  # PROBATION
                    if ep >= qp:
                        taken[r_idx] = True
                        heapq.heappush(prob_heap, (ex_ns, y_val))
                        if cur_ep is not None:
                            cur_ep['prob_trades'] += 1
                    else:
                        taken[r_idx] = False

        if cur_ep is not None:
            cur_ep['prob_pnl'] = round(float(sum(prob_closed)), 2)
            episodes_all.append(cur_ep)

    return taken, episodes_all


def compute_e4_diagnostics(df, mask_e0, mask_e4, episodes, test_start):
    """Report re-entries, survival counts, $ saved on failed re-entries, and $ missed on good ones."""
    test_eps = [ep for ep in episodes if ep['start_date'] >= test_start]
    carry_eps = [ep for ep in episodes if ep['start_date'] < test_start and (ep['end_date'] is None or ep['end_date'] >= test_start)]
    n_reentries = len(test_eps)
    n_survived = sum(1 for ep in test_eps if ep['outcome'] == 'SURVIVED')
    n_failed = sum(1 for ep in test_eps if ep['outcome'] == 'FAILED_STREAK')
    n_e0_reb = sum(1 for ep in test_eps if ep['outcome'] == 'E0_REBENCHED')
    n_open = sum(1 for ep in test_eps if ep['outcome'] == 'OPEN_AT_END')

    saved_new = 0.0
    missed_new = 0.0
    n_e0_failed_new = 0
    n_e0_good_new = 0
    saved_carry = 0.0
    missed_carry = 0.0
    n_e0_failed_carry = 0
    n_e0_good_carry = 0

    for _, g in df.groupby('unit_dir', sort=False):
        g_dates = g['eff_session_date'].astype(str).values
        e0_seq = mask_e0[g.index.values]
        e4_seq = mask_e4[g.index.values]
        y_seq = g['y'].values.astype(float)

        day_order = []
        seen_d = set()
        for d_str in g_dates:
            if d_str not in seen_d:
                seen_d.add(d_str)
                day_order.append(d_str)

        day_e0 = {}
        for d_str in day_order:
            m_d = (g_dates == d_str)
            day_e0[d_str] = bool(e0_seq[m_d][0])

        in_reentry = False
        ep_start = None
        e0_windows = []
        for d_i, d_str in enumerate(day_order):
            prev_on = day_e0[day_order[d_i - 1]] if d_i > 0 else True
            cur_on = day_e0[d_str]
            if (not prev_on) and cur_on:
                in_reentry = True
                ep_start = d_str
            elif prev_on and (not cur_on) and in_reentry:
                e0_windows.append((ep_start, d_str))
                in_reentry = False
                ep_start = None
        if in_reentry and ep_start is not None:
            e0_windows.append((ep_start, None))

        for w_start, w_end in e0_windows:
            if w_end is not None and w_end <= test_start:
                continue
            em = (g_dates >= max(w_start, test_start))
            if w_end is not None:
                em = em & (g_dates < w_end)
            if not em.any():
                continue
            e0_net = float(np.where(e0_seq[em], y_seq[em], 0.0).sum())
            e4_net = float(np.where(e4_seq[em], y_seq[em], 0.0).sum())
            if w_start >= test_start:
                if e0_net < 0.0:
                    n_e0_failed_new += 1
                    saved_new += (e4_net - e0_net)
                else:
                    n_e0_good_new += 1
                    missed_new += (e0_net - e4_net)
            else:
                if e0_net < 0.0:
                    n_e0_failed_carry += 1
                    saved_carry += (e4_net - e0_net)
                else:
                    n_e0_good_carry += 1
                    missed_carry += (e0_net - e4_net)

    return {
        'n_reentries_test': int(n_reentries),
        'n_carry_in_reentries': int(len(carry_eps)),
        'n_survived_probation': int(n_survived),
        'n_failed_streak': int(n_failed),
        'n_e0_rebenched_in_prob': int(n_e0_reb),
        'n_open_at_end': int(n_open),
        'survival_rate': round(n_survived / max(n_reentries, 1), 4),
        'n_e0_failed_reentries': int(n_e0_failed_new),
        'n_e0_good_reentries': int(n_e0_good_new),
        'saved_vs_e0_on_failed_usd': round(saved_new, 2),
        'missed_vs_e0_on_good_usd': round(missed_new, 2),
        'carry_in_saved_failed_usd': round(saved_carry, 2),
        'carry_in_missed_good_usd': round(missed_carry, 2),
        'total_active_saved_failed_usd': round(saved_new + saved_carry, 2),
        'total_active_missed_good_usd': round(missed_new + missed_carry, 2),
        'episodes_test': test_eps,
        'episodes_carry_in': carry_eps,
    }


# ---------------------------------------------------------------------------
# Experiment Pipeline (Exact J95 Judging + Grid + WF + Placebo + CI90)
# ---------------------------------------------------------------------------

def evaluate_arm_vs_e0(name, df, mask, mask_s0, mask_e0, mask_s1, sub_idx, h1_idx, h2_idx, full_idx):
    res = AS.evaluate_arm(name, df, mask, mask_s0, mask_s1, sub_idx, h1_idx, h2_idx, full_idx)
    res['vs_e0_ci90'] = AS.day_block_bootstrap_ci90(df, mask, mask_e0, sub_idx)
    res['top5_vs_e0'] = AS.top5_days_share(df, mask, mask_e0, sub_idx)
    return res


def _fast_score_obj(y_all, day_codes, mask, sub_idx):
    """Fast vectorized selection_objective matching AS.score_mask without pandas overhead."""
    n_cand = int(len(sub_idx))
    if n_cand == 0:
        return (0, 0.0, 0.0, 0)
    m = mask[sub_idx]
    n_taken = int(m.sum())
    on_frac = n_taken / n_cand
    pnl = np.where(m, y_all[sub_idx], 0.0)
    net = float(pnl.sum())
    dc = day_codes[sub_idx]
    _, inv = np.unique(dc, return_inverse=True)
    day_pnls = np.bincount(inv, weights=pnl)
    daily_dd = AS.max_drawdown(day_pnls)
    valid = on_frac >= 0.25
    score = net - 0.5 * daily_dd
    return (1 if valid else 0, score if valid else on_frac, net, n_taken)


def run_dataset_experiment(ds, sources):
    import time
    t_start = time.time()
    df = ds['df'].copy()
    env_df = build_env_features(df, sources)
    sc_df = compute_causal_env_scores(df, env_df)
    df['env_score'] = sc_df['env_score'].values
    df['mu_hat'] = sc_df['mu_hat'].values
    df['env_pct'] = sc_df['env_pct'].values
    print(f"[{ds['name']}] features+scores in {time.time() - t_start:.1f}s", flush=True)

    all_days = ds['all_days']
    train_end = ds['train_end']
    test_start = ds['test_start']
    h1_end = ds['test_h1_end']
    h2_start = ds['test_h2_start']

    dates_s = df['eff_session_date'].astype(str)
    day_codes = pd.Categorical(dates_s).codes
    y_all = df['y'].values.astype(float)
    train_idx = np.flatnonzero((dates_s <= train_end).values)
    test_idx = np.flatnonzero((dates_s >= test_start).values)
    h1_idx = np.flatnonzero(((dates_s >= test_start) & (dates_s <= h1_end)).values)
    h2_idx = np.flatnonzero(((dates_s >= h2_start)).values)
    full_idx = np.arange(len(df))

    # Baselines: S0, S1, and E0 (J95 S2_WF)
    mask_s0 = np.ones(len(df), dtype=bool)
    mask_s1 = AS.run_s1_day_switch(df, all_days)

    s2_masks = [AS.run_s2_day_switch(df, all_days, k_scale=p['k_scale'], cap_at_s1=p['cap_at_s1']) for p in AS.S2_GRID]
    best_s2_tr = max(range(len(AS.S2_GRID)), key=lambda i: _fast_score_obj(y_all, day_codes, s2_masks[i], train_idx))
    default_s2 = AS.S2_GRID[best_s2_tr]

    week_starts = AS._iso_week_starts_for_test(df, test_start)
    exit_ns_all = df['exit_abs'].values.astype('datetime64[ns]').astype(np.int64)
    fired_ns_all = df['fired_ts'].values.astype('datetime64[ns]').astype(np.int64)

    wf_s2_day_sched = {}
    wf_hist_idx_by_wk = []
    for wk_i, wk_s in enumerate(week_starts):
        wk_ns = pd.Timestamp(wk_s).value
        hist_idx = np.flatnonzero(exit_ns_all < wk_ns)
        if len(hist_idx) == 0:
            hist_idx = train_idx
        wf_hist_idx_by_wk.append((wk_i, wk_s, wk_ns, hist_idx))
        b2 = max(range(len(AS.S2_GRID)), key=lambda i: _fast_score_obj(y_all, day_codes, s2_masks[i], hist_idx))
        wk_end_ns = pd.Timestamp(week_starts[wk_i + 1]).value if wk_i + 1 < len(week_starts) else 10**19
        in_wk = (fired_ns_all >= wk_ns) & (fired_ns_all < wk_end_ns)
        for d_str in sorted(set(dates_s[in_wk].tolist())):
            wf_s2_day_sched[d_str] = AS.S2_GRID[b2]

    mask_e0 = AS.run_s2_day_switch(
        df, all_days, day_schedule=wf_s2_day_sched,
        k_scale=default_s2['k_scale'], cap_at_s1=default_s2['cap_at_s1'],
    )

    # Precompute unit cache ONCE, then evaluate all E1, E2, E3, E4 grid points
    unit_cache = _build_unit_cache(df, all_days)
    e1_masks = [simulate_e1_dataset(df, all_days, wf_s2_day_sched, default_s2, unit_cache=unit_cache, **p) for p in E1_GRID]
    e2_masks = [simulate_e2_dataset(df, all_days, wf_s2_day_sched, default_s2, unit_cache=unit_cache, **p) for p in E2_GRID]
    e3_masks = [simulate_e3_dataset(df, **p) for p in E3_GRID]
    e4_runs = [simulate_e4_dataset(df, all_days, wf_s2_day_sched, default_s2, unit_cache=unit_cache, **p) for p in E4_GRID]
    e4_masks = [r[0] for r in e4_runs]
    e4_eps = [r[1] for r in e4_runs]
    print(f"[{ds['name']}] grids simulated in {time.time() - t_start:.1f}s", flush=True)

    # 1. Full Train Grids
    train_grids = {'E1': [], 'E2': [], 'E3': [], 'E4': []}
    for p, m in zip(E1_GRID, e1_masks):
        met = AS.score_mask(df, m, train_idx)
        train_grids['E1'].append({'params': p, 'train': met, '_obj': AS.selection_objective(met)})
    best_e1_tr = max(range(len(E1_GRID)), key=lambda i: train_grids['E1'][i]['_obj'])

    for p, m in zip(E2_GRID, e2_masks):
        met = AS.score_mask(df, m, train_idx)
        train_grids['E2'].append({'params': p, 'train': met, '_obj': AS.selection_objective(met)})
    best_e2_tr = max(range(len(E2_GRID)), key=lambda i: train_grids['E2'][i]['_obj'])

    for p, m in zip(E3_GRID, e3_masks):
        met = AS.score_mask(df, m, train_idx)
        train_grids['E3'].append({'params': p, 'train': met, '_obj': AS.selection_objective(met)})
    best_e3_tr = max(range(len(E3_GRID)), key=lambda i: train_grids['E3'][i]['_obj'])

    for p, m in zip(E4_GRID, e4_masks):
        met = AS.score_mask(df, m, train_idx)
        train_grids['E4'].append({'params': p, 'train': met, '_obj': AS.selection_objective(met)})
    best_e4_tr = max(range(len(E4_GRID)), key=lambda i: train_grids['E4'][i]['_obj'])

    for fam in train_grids.values():
        for row in fam:
            row.pop('_obj', None)

    # 2. Expanding Weekly Walk-Forward Refit on Test
    wf_choices = []
    wf_e1_sched, wf_e2_sched, wf_e3_sched, wf_e4_sched = {}, {}, {}, {}
    for wk_i, wk_s, wk_ns, hist_idx in wf_hist_idx_by_wk:
        b1 = max(range(len(E1_GRID)), key=lambda i: _fast_score_obj(y_all, day_codes, e1_masks[i], hist_idx))
        b2 = max(range(len(E2_GRID)), key=lambda i: _fast_score_obj(y_all, day_codes, e2_masks[i], hist_idx))
        b3 = max(range(len(E3_GRID)), key=lambda i: _fast_score_obj(y_all, day_codes, e3_masks[i], hist_idx))
        b4 = max(range(len(E4_GRID)), key=lambda i: _fast_score_obj(y_all, day_codes, e4_masks[i], hist_idx))
        p1, p2, p3, p4 = E1_GRID[b1], E2_GRID[b2], E3_GRID[b3], E4_GRID[b4]
        wf_choices.append({'week_start': wk_s, 'hist_n': int(len(hist_idx)), 'E1': p1, 'E2': p2, 'E3': p3, 'E4': p4})
        wk_end_ns = pd.Timestamp(week_starts[wk_i + 1]).value if wk_i + 1 < len(week_starts) else 10**19
        in_wk = (fired_ns_all >= wk_ns) & (fired_ns_all < wk_end_ns)
        for d_str in sorted(set(dates_s[in_wk].tolist())):
            wf_e1_sched[d_str] = p1
            wf_e2_sched[d_str] = p2
            wf_e3_sched[d_str] = p3
            wf_e4_sched[d_str] = p4

    mask_e1_tr = e1_masks[best_e1_tr]
    mask_e1_wf = simulate_e1_dataset(df, all_days, wf_s2_day_sched, default_s2, arm_schedule=wf_e1_sched, unit_cache=unit_cache, **E1_GRID[best_e1_tr])
    mask_e2_tr = e2_masks[best_e2_tr]
    mask_e2_wf = simulate_e2_dataset(df, all_days, wf_s2_day_sched, default_s2, arm_schedule=wf_e2_sched, unit_cache=unit_cache, **E2_GRID[best_e2_tr])
    mask_e3_tr = e3_masks[best_e3_tr]
    mask_e3_wf = simulate_e3_dataset(df, arm_schedule=wf_e3_sched, **E3_GRID[best_e3_tr])
    mask_e4_tr, eps_e4_tr = e4_masks[best_e4_tr], e4_eps[best_e4_tr]
    mask_e4_wf, eps_e4_wf = simulate_e4_dataset(df, all_days, wf_s2_day_sched, default_s2, arm_schedule=wf_e4_sched, unit_cache=unit_cache, **E4_GRID[best_e4_tr])
    print(f"[{ds['name']}] WF arms finished at {time.time() - t_start:.1f}s; running bootstrap/placebo...", flush=True)

    # 3. Evaluate all arms
    arm_masks = {
        'S0_ALWAYS_ON': mask_s0,
        'S1_W5_C5_U7': mask_s1,
        'E0_J95_WINNER': mask_e0,
        'E1_ALLCLEAR_TR': mask_e1_tr,
        'E1_ALLCLEAR_WF': mask_e1_wf,
        'E2_MOD_EARNED_TR': mask_e2_tr,
        'E2_MOD_EARNED_WF': mask_e2_wf,
        'E3_STANDALONE_TR': mask_e3_tr,
        'E3_STANDALONE_WF': mask_e3_wf,
        'E4_PROBATION_TR': mask_e4_tr,
        'E4_PROBATION_WF': mask_e4_wf,
    }
    arms_out = {}
    for aname, amask in arm_masks.items():
        arms_out[aname] = evaluate_arm_vs_e0(aname, df, amask, mask_s0, mask_e0, mask_s1, test_idx, h1_idx, h2_idx, full_idx)

    # E4 Probation diagnostics
    e4_diag = {
        'E4_PROBATION_TR': compute_e4_diagnostics(df, mask_e0, mask_e4_tr, eps_e4_tr, test_start),
        'E4_PROBATION_WF': compute_e4_diagnostics(df, mask_e0, mask_e4_wf, eps_e4_wf, test_start),
    }

    # 4. Per-unit breakdown on Test
    per_unit = []
    sub_test_df = df.iloc[test_idx]
    for udir, g in sub_test_df.groupby('unit_dir', sort=True):
        u_idx = g.index.values
        row = {'unit': udir, 'n_test': int(len(u_idx)), 'n_total': int((df['unit_dir'] == udir).sum())}
        for aname, amask in arm_masks.items():
            m = amask[u_idx]
            row[aname] = {
                'taken': int(m.sum()),
                'net': round(float(df.loc[u_idx, 'y'].values[m].sum()), 2),
                'flips': int(np.sum(m[1:] != m[:-1])) if len(m) > 1 else 0,
            }
        per_unit.append(row)

    # 5. Secondary check on unified_pool: stacked with off-for-the-day (BASE_PLUS_RO1)
    stacked_offday = None
    if ds['name'] == 'unified_pool':
        off_mask = AS.compute_off_for_day_mask(df)
        stacked_offday = {}
        e0_off = mask_e0 & (~off_mask)
        for aname, amask in arm_masks.items():
            comb = amask & (~off_mask)
            stacked_offday[aname] = evaluate_arm_vs_e0(
                f'{aname}_PLUS_OFFDAY', df, comb, mask_s0, e0_off, mask_s1 & (~off_mask), test_idx, h1_idx, h2_idx, full_idx
            )

    return {
        'dataset': ds['name'],
        'window': {
            'start': all_days[0],
            'end': all_days[-1],
            'train_end': train_end,
            'test_start': test_start,
            'test_h1_end': h1_end,
            'test_h2_start': h2_start,
            'n_total': int(len(df)),
            'n_train': int(len(train_idx)),
            'n_test': int(len(test_idx)),
            'n_units': int(df['unit_dir'].nunique()),
        },
        'env_features': ENV_FEAT_COLS_V2 if all(c in env_df.columns for c in ENV_FEAT_COLS_V2) else ENV_FEAT_COLS,
        'train_selected': {
            'E0_base': default_s2,
            'E1': E1_GRID[best_e1_tr],
            'E2': E2_GRID[best_e2_tr],
            'E3': E3_GRID[best_e3_tr],
            'E4': E4_GRID[best_e4_tr],
        },
        'train_grids': train_grids,
        'wf_weekly_choices': wf_choices,
        'arms': arms_out,
        'e4_probation_diagnostics': e4_diag,
        'per_unit_test': per_unit,
        'stacked_with_offday_test': stacked_offday,
    }


def main():
    tell_ds = load_tell_dataset_exact()
    tell_sources = load_env_sources(bar_start='2022-12-14', bar_end='2025-05-17')
    res_tell = run_dataset_experiment(tell_ds, tell_sources)

    uni_ds = load_unified_dataset_env(window_end='2026-11-24')
    uni_sources = load_env_sources(bar_start='2026-06-15', bar_end='2026-11-25')
    res_uni = run_dataset_experiment(uni_ds, uni_sources)

    payload = {'amt_tell': res_tell, 'unified_pool': res_uni}
    out_path = os.path.join(ROOT, 'reports', 'env_allclear_20261125.json')
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, 'w') as fh:
        json.dump(payload, fh, indent=2)

    for key in ('amt_tell', 'unified_pool'):
        r = payload[key]
        print(f"=== {key} ({r['window']['test_start']}..{r['window']['end']}, N_test={r['window']['n_test']}) ===")
        print('train_selected:', r['train_selected'])
        for aname, a in r['arms'].items():
            t = a['test']
            print(
                f"  {aname:20s}: tr={t['trades_taken']:4d} ({t['on_frac']*100:5.1f}%) "
                f"net=${t['net']:8.2f} $/tr=${t['per_trade']:6.2f} dd=${t['daily_max_dd']:7.2f} "
                f"H1=${a['h1_test']['net']:7.2f} H2=${a['h2_test']['net']:7.2f} "
                f"plac={a['placebo']['pct']} flips={a['total_flips']} "
                f"vsS0={a['vs_s0_ci90']['diff']:+8.2f}{a['vs_s0_ci90']['ci90']} "
                f"vsE0={a['vs_e0_ci90']['diff']:+8.2f}{a['vs_e0_ci90']['ci90']}"
            )
        for e4k, ed in r['e4_probation_diagnostics'].items():
            print(
                f"  [{e4k}] reentries={ed['n_reentries_test']} (carry={ed['n_carry_in_reentries']}) "
                f"survived={ed['n_survived_probation']} failed_streak={ed['n_failed_streak']} "
                f"e0_reb={ed['n_e0_rebenched_in_prob']} open={ed['n_open_at_end']} | "
                f"new_saved=${ed['saved_vs_e0_on_failed_usd']:+.2f} new_missed=${ed['missed_vs_e0_on_good_usd']:+.2f} | "
                f"tot_saved=${ed['total_active_saved_failed_usd']:+.2f} tot_missed=${ed['total_active_missed_good_usd']:+.2f}"
            )
        if r['stacked_with_offday_test']:
            print('  --- Stacked with OFFDAY (Test) ---')
            for aname, a in r['stacked_with_offday_test'].items():
                t = a['test']
                print(
                    f"    {aname:20s}: tr={t['trades_taken']:4d} net=${t['net']:8.2f} "
                    f"dd=${t['daily_max_dd']:7.2f} plac={a['placebo']['pct']} "
                    f"vsE0={a['vs_e0_ci90']['diff']:+8.2f}{a['vs_e0_ci90']['ci90']}"
                )


if __name__ == '__main__':
    main()
