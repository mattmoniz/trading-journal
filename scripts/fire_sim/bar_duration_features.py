#!/usr/bin/env python3
"""Strictly causal 500V bar-duration and large-trade features per fire (J107).

Prereg: docs/BAR_DURATION_FEATURES_PREREG_20261126.md
Features (all strictly causal: bars with end_s < t_dec_sec and ticks with sec < t_dec_sec;
normalized vs trailing 20 prior non-sealed sessions at the same (sess, 15-min tod_bucket), RTH/GLX separate):
  - dur_z: log(dur) z-score of last closed 500V bar (negative = faster than normal; fast_z = -dur_z)
  - dur_accel_3, dur_accel_6: log(dur[k]) - log(dur[k - w]) for w in {3, 6} (speeding up < 0)
  - dur_accel_3_z, dur_accel_6_z: TOD z-scored accelerations
  - dur_min10_z, dur_min30_z: log(min dur) in last 10 / 30 min, TOD z-scored (negative = faster extreme)
  - big_print_share5_z, big_print_share15_z: volume share of single trades >= trailing-20d P99 size
    in last 5 / 15 min, TOD z-scored

Output: scratch/fire_sim/bar_duration_features.parquet (keyed strictly by id = active_setups.id)

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/bar_duration_features.py --nightly
"""
import argparse
import datetime as dt
import glob
import json
import math
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MAIN_ROOT = '/home/mmoniz/trading-journal'

for _p in (HERE, os.path.join(ROOT, 'scripts', 'msm'), os.path.join(ROOT, 'scripts', 'amt_tell_live')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import build_volbars_500 as BV  # noqa: E402
import intraday_brakes as ib  # noqa: E402
import store  # noqa: E402

SEALED_START = '2025-05-17'
SEALED_END = '2026-06-14'
RTH_OPEN_S = 55800.0
RTH_CLOSE_S = 79200.0
MAX_SIZE_BIN = 1000
MIN_PRIOR_SESSIONS = 10
LOOKBACK_SESSIONS = 20
DEFAULT_OUT = os.path.join(ROOT, 'scratch', 'fire_sim', 'bar_duration_features.parquet')
DEFAULT_CACHE_DIR = os.path.join(ROOT, 'scratch', 'fire_sim', 'bar_dur_session_cache')

FEATURE_COLS = [
    'dur_s',
    'dur_z',
    'fast_z',
    'dur_accel_3',
    'dur_accel_6',
    'dur_accel_3_z',
    'dur_accel_6_z',
    'dur_min10_s',
    'dur_min10_z',
    'dur_min30_s',
    'dur_min30_z',
    'big_print_p99_thr',
    'big_print_share5',
    'big_print_share5_z',
    'big_print_share15',
    'big_print_share15_z',
    'n_closed_bars_before',
    'n_prior_norm_sessions',
]


def _data_root():
    return ROOT if os.path.exists(os.path.join(ROOT, 'scratch', 'fire_sim', 'fires.parquet')) else MAIN_ROOT


def _tick_root():
    return ROOT if os.path.exists(os.path.join(ROOT, 'scratch', 'msm', 'ticks', 'NQ')) else MAIN_ROOT


def assert_no_sealed(dates, label='dates'):
    s = pd.Series(list(dates)).astype(str).str.slice(0, 10)
    bad = s[(s >= SEALED_START) & (s <= SEALED_END)]
    if len(bad) > 0:
        raise ValueError(f'SEALED WINDOW VIOLATION in {label}: {bad.iloc[0]} (count={len(bad)})')


def session_and_tod_from_sec(sec):
    """Map session seconds (since 18:00 ET prev day) -> (sess, 15-min tod_bucket)."""
    sess = 'RTH' if RTH_OPEN_S <= sec < RTH_CLOSE_S else 'GLX'
    minute_since_open = int(math.floor(sec / 60.0))
    hm = (1080 + minute_since_open) % 1440
    tod = (hm // 15) * 15
    return sess, int(tod)


def fired_ts_to_session_sec(fired_ts, eff_session_date):
    """Convert naive ET fired_ts to session seconds since 18:00 ET of (eff_session_date - 1d)."""
    sess_open = pd.Timestamp(str(eff_session_date)[:10]) - pd.Timedelta(hours=6)
    return float((pd.Timestamp(fired_ts) - sess_open).total_seconds())


def load_completed_bars(d_str, extra_bar_dirs=()):
    """Load completed 500V bars for date d_str -> (start_s, end_s, dur_s, log_dur)."""
    assert_no_sealed([d_str], label='load_completed_bars')
    p = BV.find_bar_file(d_str, extra_dirs=extra_bar_dirs)
    if p is not None:
        arr = np.loadtxt(p, delimiter='\t', ndmin=2)
        if arr.size == 0:
            return np.zeros(0), np.zeros(0), np.zeros(0), np.zeros(0)
        comp = arr[:, 11].astype(int) == 1
        arr = arr[comp]
        if len(arr) == 0:
            return np.zeros(0), np.zeros(0), np.zeros(0), np.zeros(0)
        st = arr[:, 1].astype(float)
        en = arr[:, 2].astype(float)
    else:
        bars = BV.build_bars_from_ticks(d_str, data_root=_tick_root())
        if not bars:
            return np.zeros(0), np.zeros(0), np.zeros(0), np.zeros(0)
        done = [b for b, cm in bars if cm]
        if not done:
            return np.zeros(0), np.zeros(0), np.zeros(0), np.zeros(0)
        st = np.array([float(b['start']) for b in done], dtype=float)
        en = np.array([float(b['end']) for b in done], dtype=float)
    dur = np.maximum(en - st, 1e-3)
    return st, en, dur, np.log(dur)


def load_session_ticks(d_str):
    """Load sorted (sec, size) arrays for NQ session d_str from msm tick store."""
    assert_no_sealed([d_str], label='load_session_ticks')
    tr = _tick_root()
    store.ROOT = tr
    store.TICKS = os.path.join(tr, 'scratch', 'msm', 'ticks')
    s = store.load_session(d_str, sym='NQ')
    if s is None or len(s) == 0:
        return np.zeros(0, dtype=float), np.zeros(0, dtype=np.int64)
    sec = s['sec'].values.astype(float)
    sz = s['size'].values.astype(np.int64)
    if len(sec) > 1 and np.any(np.diff(sec) < 0):
        order = np.argsort(sec, kind='mergesort')
        sec = sec[order]
        sz = sz[order]
    return sec, sz


def _quantile_from_hist(hist_counts, q=0.99):
    tot = int(hist_counts.sum())
    if tot <= 0:
        return np.nan
    target = q * (tot - 1) + 1.0
    cs = np.cumsum(hist_counts)
    idx = int(np.searchsorted(cs, target, side='left'))
    return float(min(idx, len(hist_counts) - 1))


def _accum_bucket_stats(vals, secs):
    """Aggregate (count, sum, sum_sq) per (sess, tod_bucket) for finite values."""
    out = {}
    for v, s in zip(vals, secs):
        if not np.isfinite(v):
            continue
        key = session_and_tod_from_sec(float(s))
        rec = out.get(key)
        fv = float(v)
        if rec is None:
            out[key] = [1, fv, fv * fv]
        else:
            rec[0] += 1
            rec[1] += fv
            rec[2] += fv * fv
    return out


def compute_session_summary(d_str, p99_rth, p99_glx, extra_bar_dirs=()):
    """Compute compact, strictly intra-session statistics for normalizer accumulation."""
    _, en, dur, ldur = load_completed_bars(d_str, extra_bar_dirs=extra_bar_dirs)
    t_sec, t_sz = load_session_ticks(d_str)

    # Size histograms (RTH / GLX separate) for subsequent sessions' trailing-20d P99
    if len(t_sec) > 0:
        is_rth_t = (t_sec >= RTH_OPEN_S) & (t_sec < RTH_CLOSE_S)
        h_rth = np.bincount(np.minimum(np.maximum(t_sz[is_rth_t], 0), MAX_SIZE_BIN), minlength=MAX_SIZE_BIN + 1)
        h_glx = np.bincount(np.minimum(np.maximum(t_sz[~is_rth_t], 0), MAX_SIZE_BIN), minlength=MAX_SIZE_BIN + 1)
    else:
        h_rth = np.zeros(MAX_SIZE_BIN + 1, dtype=np.int64)
        h_glx = np.zeros(MAX_SIZE_BIN + 1, dtype=np.int64)

    # 1) Single-bar log(dur) and 3/6-bar accel stats per (sess, tod)
    dur_stats = _accum_bucket_stats(ldur, en) if len(en) else {}
    a3_stats = _accum_bucket_stats(ldur[3:] - ldur[:-3], en[3:]) if len(en) > 3 else {}
    a6_stats = _accum_bucket_stats(ldur[6:] - ldur[:-6], en[6:]) if len(en) > 6 else {}

    # 2) 1-minute grid samples for rolling 10m/30m min log(dur) & 5m/15m big_print_share (cv-028)
    grid_secs = np.arange(60.0, 82800.0, 60.0)
    ng = len(grid_secs)
    m10 = np.full(ng, np.nan, dtype=float)
    m30 = np.full(ng, np.nan, dtype=float)
    if len(en) > 0:
        r_idx = np.searchsorted(en, grid_secs, side='left')
        l10_idx = np.searchsorted(en, grid_secs - 600.0, side='left')
        l30_idx = np.searchsorted(en, grid_secs - 1800.0, side='left')
        for j in range(ng):
            a10, b = int(l10_idx[j]), int(r_idx[j])
            if b > a10:
                m10[j] = float(np.min(ldur[a10:b]))
            a30 = int(l30_idx[j])
            if b > a30:
                m30[j] = float(np.min(ldur[a30:b]))

    bp5 = np.full(ng, np.nan, dtype=float)
    bp15 = np.full(ng, np.nan, dtype=float)
    if len(t_sec) > 0 and (np.isfinite(p99_rth) or np.isfinite(p99_glx)):
        cs_tot = np.r_[0.0, np.cumsum(t_sz.astype(float))]
        is_rth_g = (grid_secs >= RTH_OPEN_S) & (grid_secs < RTH_CLOSE_S)
        rth_thr = float(p99_rth) if np.isfinite(p99_rth) else 1e18
        glx_thr = float(p99_glx) if np.isfinite(p99_glx) else 1e18
        cs_big_rth = np.r_[0.0, np.cumsum(np.where(t_sz >= rth_thr, t_sz.astype(float), 0.0))]
        cs_big_glx = np.r_[0.0, np.cumsum(np.where(t_sz >= glx_thr, t_sz.astype(float), 0.0))]
        tr_idx = np.searchsorted(t_sec, grid_secs, side='left')
        tl5 = np.searchsorted(t_sec, grid_secs - 300.0, side='left')
        tl15 = np.searchsorted(t_sec, grid_secs - 900.0, side='left')
        for j in range(ng):
            b = int(tr_idx[j])
            cb = cs_big_rth if is_rth_g[j] else cs_big_glx
            has_thr = np.isfinite(p99_rth) if is_rth_g[j] else np.isfinite(p99_glx)
            if not has_thr:
                continue
            a5 = int(tl5[j])
            tot5 = cs_tot[b] - cs_tot[a5]
            if tot5 > 0:
                bp5[j] = float((cb[b] - cb[a5]) / tot5)
            a15 = int(tl15[j])
            tot15 = cs_tot[b] - cs_tot[a15]
            if tot15 > 0:
                bp15[j] = float((cb[b] - cb[a15]) / tot15)

    return {
        'date': d_str,
        'p99_rth_used': None if not np.isfinite(p99_rth) else float(p99_rth),
        'p99_glx_used': None if not np.isfinite(p99_glx) else float(p99_glx),
        'h_rth': h_rth,
        'h_glx': h_glx,
        'buckets': {
            'dur': dur_stats,
            'a3': a3_stats,
            'a6': a6_stats,
            'm10': _accum_bucket_stats(m10, grid_secs),
            'm30': _accum_bucket_stats(m30, grid_secs),
            'bp5': _accum_bucket_stats(bp5, grid_secs),
            'bp15': _accum_bucket_stats(bp15, grid_secs),
        },
    }


def _pool_norm_from_history(history_summaries, metric, key, min_sessions=MIN_PRIOR_SESSIONS):
    """Pool (count, sum, sum_sq) over up to LOOKBACK_SESSIONS prior sessions for (sess, tod)."""
    n_sess = 0
    cnt = 0
    s1 = 0.0
    s2 = 0.0
    for summ in history_summaries[-LOOKBACK_SESSIONS:]:
        rec = summ['buckets'][metric].get(key)
        if rec is not None and rec[0] > 0:
            n_sess += 1
            cnt += int(rec[0])
            s1 += float(rec[1])
            s2 += float(rec[2])
    if n_sess < min_sessions or cnt < 2:
        return np.nan, np.nan, n_sess
    mu = s1 / cnt
    var = max(0.0, (s2 / cnt - mu * mu) * (cnt / (cnt - 1.0)))
    sd = math.sqrt(var)
    if sd < 1e-6:
        return np.nan, np.nan, n_sess
    return mu, sd, n_sess


def _load_or_build_session_summary(d_str, p99_rth, p99_glx, cache_dir, extra_bar_dirs=()):
    p99_r_key = 'na' if not np.isfinite(p99_rth) else f'{p99_rth:.2f}'
    p99_g_key = 'na' if not np.isfinite(p99_glx) else f'{p99_glx:.2f}'
    bar_f = BV.find_bar_file(d_str, extra_dirs=extra_bar_dirs)
    tick_f = os.path.join(_tick_root(), 'scratch', 'msm', 'ticks', 'NQ', f'{d_str}.parquet')
    sig = (
        f"{os.path.getsize(bar_f) if bar_f and os.path.exists(bar_f) else 0}_"
        f"{int(os.path.getmtime(bar_f)) if bar_f and os.path.exists(bar_f) else 0}_"
        f"{os.path.getsize(tick_f) if os.path.exists(tick_f) else 0}_"
        f"{int(os.path.getmtime(tick_f)) if os.path.exists(tick_f) else 0}_{p99_r_key}_{p99_g_key}"
    )
    cf = os.path.join(cache_dir, f'{d_str}_{sig}.npz') if cache_dir else None
    if cf and os.path.exists(cf):
        z = np.load(cf, allow_pickle=True)
        return {
            'date': d_str,
            'p99_rth_used': None if not np.isfinite(p99_rth) else float(p99_rth),
            'p99_glx_used': None if not np.isfinite(p99_glx) else float(p99_glx),
            'h_rth': z['h_rth'],
            'h_glx': z['h_glx'],
            'buckets': json.loads(str(z['buckets_json'].item())),
        }

    summ = compute_session_summary(d_str, p99_rth, p99_glx, extra_bar_dirs=extra_bar_dirs)
    # Convert tuple keys to string for JSON serialization
    ser_buckets = {
        m: {f'{k[0]}|{k[1]}': v for k, v in dmap.items()}
        for m, dmap in summ['buckets'].items()
    }
    if cf:
        os.makedirs(cache_dir, exist_ok=True)
        tmp = cf + '.tmp.npz'
        np.savez(
            tmp,
            h_rth=summ['h_rth'],
            h_glx=summ['h_glx'],
            buckets_json=np.array(json.dumps(ser_buckets)),
        )
        os.replace(tmp, cf)
    summ['buckets'] = ser_buckets
    return summ


def _pool_norm_ser(history_summaries, metric, key_str, min_sessions=MIN_PRIOR_SESSIONS):
    n_sess = 0
    cnt = 0
    s1 = 0.0
    s2 = 0.0
    for summ in history_summaries[-LOOKBACK_SESSIONS:]:
        rec = summ['buckets'][metric].get(key_str)
        if rec is not None and rec[0] > 0:
            n_sess += 1
            cnt += int(rec[0])
            s1 += float(rec[1])
            s2 += float(rec[2])
    if n_sess < min_sessions or cnt < 2:
        return np.nan, np.nan, n_sess
    mu = s1 / cnt
    var = max(0.0, (s2 / cnt - mu * mu) * (cnt / (cnt - 1.0)))
    sd = math.sqrt(var)
    if sd < 1e-6:
        return np.nan, np.nan, n_sess
    return mu, sd, n_sess


def compute_features_for_events(
    events_df,
    session_dates,
    extra_bar_dirs=(),
    cache_dir=DEFAULT_CACHE_DIR,
    strict_less_than_bar_end=True,
    id_col='id',
):
    """Compute strictly causal bar-duration + large-trade features for events_df.

    events_df must contain: id_col, eff_session_date, t_dec_sec.
    session_dates must be sorted ascending non-sealed trading dates covering warmup + events.
    """
    assert_no_sealed(session_dates, label='session_dates')
    assert_no_sealed(events_df['eff_session_date'], label='events_df')

    ev = events_df.copy()
    ev['_sd'] = ev['eff_session_date'].astype(str).str.slice(0, 10)
    ev_by_day = {d: g for d, g in ev.groupby('_sd', sort=False)}

    hist_summaries = []
    hist_h_rth = []
    hist_h_glx = []
    out_rows = []

    for d_str in sorted(session_dates):
        # Strictly prior 20 sessions' RTH/GLX size P99
        if len(hist_h_rth) >= MIN_PRIOR_SESSIONS:
            p99_rth = _quantile_from_hist(np.sum(hist_h_rth[-LOOKBACK_SESSIONS:], axis=0), 0.99)
            p99_glx = _quantile_from_hist(np.sum(hist_h_glx[-LOOKBACK_SESSIONS:], axis=0), 0.99)
        else:
            p99_rth = np.nan
            p99_glx = np.nan

        if d_str in ev_by_day:
            g = ev_by_day[d_str]
            _, en, dur, ldur = load_completed_bars(d_str, extra_bar_dirs=extra_bar_dirs)
            t_sec, t_sz = load_session_ticks(d_str)
            has_ticks = len(t_sec) > 0
            if has_ticks:
                cs_tot = np.r_[0.0, np.cumsum(t_sz.astype(float))]
                cs_big_rth = np.r_[0.0, np.cumsum(np.where(t_sz >= (p99_rth if np.isfinite(p99_rth) else 1e18), t_sz.astype(float), 0.0))]
                cs_big_glx = np.r_[0.0, np.cumsum(np.where(t_sz >= (p99_glx if np.isfinite(p99_glx) else 1e18), t_sz.astype(float), 0.0))]
            else:
                cs_tot = cs_big_rth = cs_big_glx = None

            search_side = 'left' if strict_less_than_bar_end else 'right'
            norm_cache = {}

            def get_norm(metric, key_str):
                nk = (metric, key_str)
                if nk not in norm_cache:
                    norm_cache[nk] = _pool_norm_ser(hist_summaries, metric, key_str)
                return norm_cache[nk]

            for row in g.itertuples():
                fid = int(getattr(row, id_col))
                t_cut = float(row.t_dec_sec)
                sess_s, tod_b = session_and_tod_from_sec(t_cut)
                key_str = f'{sess_s}|{tod_b}'

                # Bars strictly before decision cutoff
                b_end_idx = int(np.searchsorted(en, t_cut, side=search_side))
                k = b_end_idx - 1
                dur_s = dur_z = fast_z = np.nan
                a3 = a6 = a3_z = a6_z = np.nan
                m10_s = m10_z = m30_s = m30_z = np.nan
                n_prior = 0

                if k >= 0:
                    dur_s = float(dur[k])
                    ld_k = float(ldur[k])
                    mu_d, sd_d, n_p = get_norm('dur', key_str)
                    n_prior = n_p
                    if np.isfinite(mu_d):
                        dur_z = float((ld_k - mu_d) / sd_d)
                        fast_z = float(-dur_z)

                    if k >= 3:
                        a3 = float(ld_k - ldur[k - 3])
                        mu_a3, sd_a3, _ = get_norm('a3', key_str)
                        if np.isfinite(mu_a3):
                            a3_z = float((a3 - mu_a3) / sd_a3)
                    if k >= 6:
                        a6 = float(ld_k - ldur[k - 6])
                        mu_a6, sd_a6, _ = get_norm('a6', key_str)
                        if np.isfinite(mu_a6):
                            a6_z = float((a6 - mu_a6) / sd_a6)

                    i10 = int(np.searchsorted(en, t_cut - 600.0, side='left'))
                    if b_end_idx > i10:
                        m10_s = float(np.min(dur[i10:b_end_idx]))
                        mu_10, sd_10, _ = get_norm('m10', key_str)
                        if np.isfinite(mu_10):
                            m10_z = float((math.log(max(m10_s, 1e-3)) - mu_10) / sd_10)

                    i30 = int(np.searchsorted(en, t_cut - 1800.0, side='left'))
                    if b_end_idx > i30:
                        m30_s = float(np.min(dur[i30:b_end_idx]))
                        mu_30, sd_30, _ = get_norm('m30', key_str)
                        if np.isfinite(mu_30):
                            m30_z = float((math.log(max(m30_s, 1e-3)) - mu_30) / sd_30)

                thr_used = p99_rth if sess_s == 'RTH' else p99_glx
                bp5 = bp5_z = bp15 = bp15_z = np.nan
                if has_ticks and np.isfinite(thr_used):
                    cb = cs_big_rth if sess_s == 'RTH' else cs_big_glx
                    ti_r = int(np.searchsorted(t_sec, t_cut, side=search_side))
                    ti_5 = int(np.searchsorted(t_sec, t_cut - 300.0, side='left'))
                    tot5 = cs_tot[ti_r] - cs_tot[ti_5]
                    if tot5 > 0:
                        bp5 = float((cb[ti_r] - cb[ti_5]) / tot5)
                        mu_b5, sd_b5, _ = get_norm('bp5', key_str)
                        if np.isfinite(mu_b5):
                            bp5_z = float((bp5 - mu_b5) / sd_b5)
                    ti_15 = int(np.searchsorted(t_sec, t_cut - 900.0, side='left'))
                    tot15 = cs_tot[ti_r] - cs_tot[ti_15]
                    if tot15 > 0:
                        bp15 = float((cb[ti_r] - cb[ti_15]) / tot15)
                        mu_b15, sd_b15, _ = get_norm('bp15', key_str)
                        if np.isfinite(mu_b15):
                            bp15_z = float((bp15 - mu_b15) / sd_b15)

                out_rows.append({
                    id_col: fid,
                    'eff_session_date': d_str,
                    'sess': sess_s,
                    'tod_bucket': tod_b,
                    't_dec_sec': t_cut,
                    'dur_s': dur_s,
                    'dur_z': dur_z,
                    'fast_z': fast_z,
                    'dur_accel_3': a3,
                    'dur_accel_6': a6,
                    'dur_accel_3_z': a3_z,
                    'dur_accel_6_z': a6_z,
                    'dur_min10_s': m10_s,
                    'dur_min10_z': m10_z,
                    'dur_min30_s': m30_s,
                    'dur_min30_z': m30_z,
                    'big_print_p99_thr': float(thr_used) if np.isfinite(thr_used) else np.nan,
                    'big_print_share5': bp5,
                    'big_print_share5_z': bp5_z,
                    'big_print_share15': bp15,
                    'big_print_share15_z': bp15_z,
                    'n_closed_bars_before': int(b_end_idx),
                    'n_prior_norm_sessions': int(n_prior),
                })

        # Update causal history AFTER scoring session d_str
        summ = _load_or_build_session_summary(d_str, p99_rth, p99_glx, cache_dir=cache_dir, extra_bar_dirs=extra_bar_dirs)
        hist_summaries.append(summ)
        hist_h_rth.append(summ['h_rth'])
        hist_h_glx.append(summ['h_glx'])

    return pd.DataFrame(out_rows)


def _discover_trading_dates(d_from, d_to):
    tr = _tick_root()
    tick_files = sorted(glob.glob(os.path.join(tr, 'scratch', 'msm', 'ticks', 'NQ', '*.parquet')))
    dates = []
    for p in tick_files:
        d_str = os.path.basename(p)[:10]
        if d_from <= d_str <= d_to:
            if SEALED_START <= d_str <= SEALED_END:
                continue
            if pd.Timestamp(d_str).weekday() < 5:
                dates.append(d_str)
    return dates


def build_for_fires_parquet(
    fires_path=None,
    out_path=DEFAULT_OUT,
    warmup_from='2026-06-15',
    incremental=True,
    extra_bar_dirs=(),
):
    """Build or incrementally update bar_duration_features.parquet for scratch/fire_sim/fires.parquet."""
    dr = _data_root()
    fp = fires_path or os.path.join(dr, 'scratch', 'fire_sim', 'fires.parquet')
    fires = pd.read_parquet(fp, columns=['id', 'session_date', 'fired_at'])
    fires['eff_session_date'] = [
        ib.effective_session_date(fa, fallback=sd)
        for fa, sd in zip(fires['fired_at'], fires['session_date'])
    ]
    assert_no_sealed(fires['eff_session_date'], label='fires.parquet')

    existing = None
    if incremental and os.path.exists(out_path):
        existing = pd.read_parquet(out_path)
        have_ids = set(existing['id'].astype(int).tolist())
        todo = fires[~fires['id'].astype(int).isin(have_ids)].copy()
        if len(todo) == 0:
            print(f'bar_duration_features: up-to-date ({len(existing)} rows) -> {out_path}')
            return existing
    else:
        todo = fires.copy()

    todo['fired_ts'] = pd.to_datetime(todo['fired_at'], format='mixed')
    todo['t_dec_floor'] = todo['fired_ts'].dt.floor('min')
    todo['t_dec_sec'] = [
        fired_ts_to_session_sec(td, sd)
        for td, sd in zip(todo['t_dec_floor'], todo['eff_session_date'])
    ]

    max_d = str(todo['eff_session_date'].max())
    sess_dates = _discover_trading_dates(warmup_from, max_d)
    new_df = compute_features_for_events(
        todo[['id', 'eff_session_date', 't_dec_sec']],
        session_dates=sess_dates,
        extra_bar_dirs=extra_bar_dirs,
        strict_less_than_bar_end=True,
        id_col='id',
    )

    if existing is not None and len(existing) > 0:
        combined = pd.concat([existing, new_df], ignore_index=True)
        combined = combined.drop_duplicates(subset=['id'], keep='last').sort_values('id').reset_index(drop=True)
    else:
        combined = new_df.sort_values('id').reset_index(drop=True)

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    tmp = out_path + '.tmp'
    combined.to_parquet(tmp, index=False)
    os.replace(tmp, out_path)
    print(f'bar_duration_features: total={len(combined)} added={len(new_df)} -> {out_path}')
    return combined


DEFAULT_STRESS_GATE_PARAMS = {
    'model': 'bar_duration_stress',
    'speed_col': 'dur_min30_z',
    'k_fast': 1.5,
    'accel_mode': 'none',
    'bp_mode': 'bp5_ge_1',
    'fades_only': True,
    'session': 'all',   # 2026-11-27: 'RTH' / 'GLX' / 'all' (J123 lead: fast 500V bars hurt RTH fades; Globex differs, hr-039)
}


def evaluate_stress_gate(df, params=None):
    """Single source of truth for bar-duration + large-trade stress gate (hr-022).

    Missing/NaN features safely evaluate to False (never skip on missing data).
    """
    cfg = dict(DEFAULT_STRESS_GATE_PARAMS)
    if params:
        cfg.update(params)

    n = len(df)
    if n == 0:
        return np.zeros(0, dtype=bool)

    sp = str(cfg.get('speed_col', 'dur_min30_z'))
    if sp not in df.columns:
        return np.zeros(n, dtype=bool)
    kf = float(cfg.get('k_fast', 1.5))
    v = pd.to_numeric(df[sp], errors='coerce').values.astype(float)
    m = np.isfinite(v) & (-v >= kf)

    acc = str(cfg.get('accel_mode', 'none'))
    if acc == 'accel3_lt_0':
        if 'dur_accel_3' not in df.columns:
            return np.zeros(n, dtype=bool)
        a = pd.to_numeric(df['dur_accel_3'], errors='coerce').values.astype(float)
        m &= np.isfinite(a) & (a < 0.0)
    elif acc == 'accel6_lt_0':
        if 'dur_accel_6' not in df.columns:
            return np.zeros(n, dtype=bool)
        a = pd.to_numeric(df['dur_accel_6'], errors='coerce').values.astype(float)
        m &= np.isfinite(a) & (a < 0.0)

    bp = str(cfg.get('bp_mode', 'none'))
    if bp == 'bp5_ge_1':
        if 'big_print_share5_z' not in df.columns:
            return np.zeros(n, dtype=bool)
        b = pd.to_numeric(df['big_print_share5_z'], errors='coerce').values.astype(float)
        m &= np.isfinite(b) & (b >= 1.0)
    elif bp == 'bp15_ge_1':
        if 'big_print_share15_z' not in df.columns:
            return np.zeros(n, dtype=bool)
        b = pd.to_numeric(df['big_print_share15_z'], errors='coerce').values.astype(float)
        m &= np.isfinite(b) & (b >= 1.0)

    if cfg.get('fades_only', True):
        if 'style_group' in df.columns:
            m &= (df['style_group'].astype(str).values == 'FADE')
        elif 'bet_class' in df.columns:
            m &= df['bet_class'].astype(str).isin(['VALUE_FADE', 'GLOBEX_LEVEL']).values

    ses = str(cfg.get('session', 'all')).upper()
    if ses in ('RTH', 'GLX'):
        col = 'sess' if 'sess' in df.columns else ('session' if 'session' in df.columns else None)
        if col is None:
            return np.zeros(n, dtype=bool)   # cannot tell the session: never skip
        sv = df[col].astype(str).str.upper().replace({'GLOBEX': 'GLX'}).values
        m &= (sv == ses)

    return m


def load_bar_duration_skip_set(fires_df, params=None, feat_path=None):
    """Join bar_duration_features.parquet by integer fire id (cv-023) and return skip ID set."""
    if len(fires_df) == 0:
        return set()
    candidates = [feat_path] if feat_path else [
        DEFAULT_OUT,
        os.path.join(MAIN_ROOT, 'scratch', 'fire_sim', 'bar_duration_features.parquet'),
    ]
    fp = next((p for p in candidates if p and os.path.exists(p)), None)
    has_inline = all(c in fires_df.columns for c in ('dur_z', 'dur_min30_z', 'big_print_share5_z'))
    if fp is None and not has_inline:
        return set()

    if has_inline:
        merged = fires_df
    else:
        feats = pd.read_parquet(fp, columns=['id'] + FEATURE_COLS).drop_duplicates(subset=['id'], keep='last')
        keep_cols = [c for c in ('id', 'style_group', 'bet_class', 'sess', 'session') if c in fires_df.columns]
        merged = fires_df[keep_cols].merge(feats, on='id', how='left')

    sk = evaluate_stress_gate(merged, params=params)
    return {int(fid) for fid in merged.loc[sk, 'id'].tolist()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--fires', default=None)
    ap.add_argument('--out', default=DEFAULT_OUT)
    ap.add_argument('--warmup-from', default='2026-06-15')
    ap.add_argument('--full', action='store_true', help='Recompute all fires instead of incremental')
    ap.add_argument('--nightly', action='store_true', help='Nightly incremental mode')
    a = ap.parse_args()
    build_for_fires_parquet(
        fires_path=a.fires,
        out_path=a.out,
        warmup_from=a.warmup_from,
        incremental=not a.full,
    )


if __name__ == '__main__':
    main()
