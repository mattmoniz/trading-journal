#!/usr/bin/env python3
"""Build strictly causal per-minute market-mechanics state dataset (outcome-free) for J125.

Prereg: docs/SITUATION_DISCOVERY_PREREG_20261126.md
Windows:
  - Block 1: 2023-03-07..2025-05-16 (first 20 NYSE days warmup; valid states 2023-04-04..2025-05-16)
  - Block 2: 2026-06-15..2026-11-25 (first 16 NYSE days warmup; valid states 2026-07-09..2026-11-25)
  - Sealed window 2025-05-17..2026-06-14 is NEVER read (mechanically asserted).
  - Nothing on/after 2026-11-26 is read.

Output (strictly features + metadata, ZERO future outcome columns):
  scratch/situation_discovery/minute_features.parquet
"""
import argparse
import datetime as dt
import json
import math
import os
import sys
from collections import deque

import numpy as np
import pandas as pd
import psycopg2

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MAIN_ROOT = '/home/mmoniz/trading-journal'
DATA_ROOT = ROOT if os.path.exists(os.path.join(ROOT, 'scratch', 'msm', 'ticks', 'NQ')) else MAIN_ROOT

for _p in (
    os.path.join(ROOT, 'scripts', 'msm'),
    os.path.join(ROOT, 'scripts', 'fire_sim'),
    os.path.join(ROOT, 'scripts', 'amt_tell_live'),
    os.path.join(ROOT, 'scripts', 'lib'),
):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import build_volbars_500 as BV  # noqa: E402
import engine_b_ml as EB  # noqa: E402
import store  # noqa: E402

SEALED_START = '2025-05-17'
SEALED_END = '2026-06-14'
MAX_DATE = '2026-11-25'

BLOCK1_START = '2023-03-07'
BLOCK1_END = '2025-05-16'
BLOCK1_VALID_START = '2023-04-04'

BLOCK2_START = '2026-06-15'
BLOCK2_END = '2026-11-25'
BLOCK2_VALID_START = '2026-07-09'

LOOKBACK_SESSIONS = 20
MIN_PRIOR_SESSIONS = 10
Z_CLIP = 5.0
RTH_MIN_START = 930
RTH_MIN_END = 1320   # exclusive: 930..1319 (09:30..15:59 ET)
GLX_MIN_START = 0
GLX_MIN_END = 930    # exclusive: 0..929 (18:00..09:29 ET)
TICK = 0.25

FEATURE_COLS = [
    'speed_dur_z',
    'accel_3_z',
    'velocity_30m_z',
    'range_so_far_z',
    'vix1d_vix_pct_v2',
    'volume_rel_z',
    'tod_frac',
    'es_nq_div15_z',
]


def assert_no_sealed_or_future(dates, label='dates'):
    s = pd.Series(list(dates)).astype(str).str.slice(0, 10)
    bad_s = s[(s >= SEALED_START) & (s <= SEALED_END)]
    if len(bad_s) > 0:
        raise ValueError(f'SEALED WINDOW VIOLATION in {label}: {bad_s.iloc[0]} (n={len(bad_s)})')
    bad_f = s[s > MAX_DATE]
    if len(bad_f) > 0:
        raise ValueError(f'POST-CUTOFF VIOLATION in {label}: {bad_f.iloc[0]} (n={len(bad_f)})')


def _tod_bucket_key(m):
    sess = 'RTH' if m >= RTH_MIN_START else 'GLX'
    hm = (1080 + int(m)) % 1440
    tod = (hm // 15) * 15
    return f'{sess}|{tod}'


TOD_KEYS = [_tod_bucket_key(m) for m in range(1320)]
IS_RTH_ARR = np.array([m >= RTH_MIN_START for m in range(1320)], dtype=bool)
TOD_FRAC_ARR = np.array(
    [(m - RTH_MIN_START) / 389.0 if m >= RTH_MIN_START else m / 929.0 for m in range(1320)],
    dtype=np.float32,
)


def load_vix1d_vix_pct_v2_map():
    """Load uninterrupted prior-close VIX1D/VIX 60-day strict-less percentile up to MAX_DATE."""
    e = EB.load_env()
    conn = psycopg2.connect(
        host=e.get('DB_HOST', 'localhost'),
        port=int(e.get('DB_PORT', 5432)),
        dbname=e['DB_NAME'],
        user=e['DB_USER'],
        password=e['DB_PASSWORD'],
    )
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT trade_date::text, symbol, close::float
            FROM iv_daily_history
            WHERE symbol IN ('VIX', 'VIX1D')
              AND trade_date <= %s
              AND close > 0
            ORDER BY trade_date
            """,
            (MAX_DATE,),
        )
        rows = cur.fetchall()
    finally:
        conn.close()

    df = pd.DataFrame(rows, columns=['trade_date', 'symbol', 'close'])
    piv = df.pivot(index='trade_date', columns='symbol', values='close').sort_index()
    joined = piv[['VIX1D', 'VIX']].dropna()
    ratios = (joined['VIX1D'] / joined['VIX']).astype(float)
    dates = np.array(ratios.index, dtype=str)
    vals = ratios.values
    return dates, vals


def get_vix1d_pct_v2(d_str, iv_dates, iv_vals):
    pos = int(np.searchsorted(iv_dates, d_str, side='left'))
    if pos < 61:
        return np.nan
    cur = iv_vals[pos - 1]
    tail = iv_vals[pos - 61:pos - 1]
    return float(np.mean(tail < cur))


def load_500v_bars(d_str):
    """Load completed split 500V bars (end_s, log_dur) strictly causal for session d_str."""
    assert_no_sealed_or_future([d_str], label='load_500v_bars')
    p = BV.find_bar_file(d_str)
    if p is not None:
        arr = np.loadtxt(p, delimiter='\t', ndmin=2)
        if arr.size == 0:
            return np.zeros(0, dtype=float), np.zeros(0, dtype=float)
        arr = arr[arr[:, 11].astype(int) == 1]
        if len(arr) == 0:
            return np.zeros(0, dtype=float), np.zeros(0, dtype=float)
        st = arr[:, 1].astype(float)
        en = arr[:, 2].astype(float)
    else:
        bars = BV.build_bars_from_ticks(d_str, data_root=DATA_ROOT)
        if not bars:
            return np.zeros(0, dtype=float), np.zeros(0, dtype=float)
        done = [b for b, cm in bars if cm]
        if not done:
            return np.zeros(0, dtype=float), np.zeros(0, dtype=float)
        st = np.array([float(b['start']) for b in done], dtype=float)
        en = np.array([float(b['end']) for b in done], dtype=float)
    dur = np.maximum(en - st, 1e-3)
    return en, np.log(dur)


def build_1sec_last_prices(s_df, n_secs=79200):
    """Build causal 1-sec forward-filled price array (NO bfill!) over [0, n_secs)."""
    arr = np.full(n_secs, np.nan, dtype=float)
    if s_df is None or len(s_df) == 0:
        return arr
    sec = s_df['sec'].values
    px = s_df['price'].values
    m = (sec >= 0.0) & (sec < float(n_secs))
    if not np.any(m):
        return arr
    sec_i = sec[m].astype(np.int64)
    px_f = px[m].astype(float)
    # Last trade price inside each integer second [s, s+1)
    arr[sec_i] = px_f
    # Forward-fill across seconds strictly forward in time
    valid = np.isfinite(arr)
    if not np.any(valid):
        return arr
    idx = np.where(valid, np.arange(n_secs), 0)
    np.maximum.accumulate(idx, out=idx)
    first_v = int(np.flatnonzero(valid)[0])
    out = arr[idx]
    out[:first_v] = np.nan
    return out


def compute_session_raw(d_str):
    """Extract raw per-minute arrays (all causal within session d_str) and bucket summary stats."""
    assert_no_sealed_or_future([d_str], label='compute_session_raw')
    store.ROOT = DATA_ROOT
    store.TICKS = os.path.join(DATA_ROOT, 'scratch', 'msm', 'ticks')

    s_nq = store.load_session(d_str, sym='NQ')
    s_es = store.load_session(d_str, sym='ES')
    if s_nq is None or len(s_nq) == 0 or s_es is None or len(s_es) == 0:
        return None

    mb = store.minute_bars(s_nq)
    if len(mb) == 0:
        return None

    # 1-min grids over m in 0..1319 (bar m covers [m*60, (m+1)*60))
    m_idx = (mb.index.values // 60).astype(np.int64)
    valid_m = (m_idx >= 0) & (m_idx < 1320)
    m_idx = m_idx[valid_m]
    if len(m_idx) == 0:
        return None

    hi = np.full(1320, np.nan, dtype=float)
    lo = np.full(1320, np.nan, dtype=float)
    cl = np.full(1320, np.nan, dtype=float)
    nt = np.zeros(1320, dtype=float)
    pres = np.zeros(1320, dtype=bool)

    hi[m_idx] = mb['h'].values[valid_m]
    lo[m_idx] = mb['l'].values[valid_m]
    cl[m_idx] = mb['c'].values[valid_m]
    nt[m_idx] = mb['n'].values[valid_m]
    pres[m_idx] = True

    # Cumulative range up to and including bar j (used at minute m = j + 1)
    cum_hi = np.full(1320, np.nan, dtype=float)
    cum_lo = np.full(1320, np.nan, dtype=float)
    cur_hi = -np.inf
    cur_lo = np.inf
    for j in range(1320):
        if pres[j]:
            if hi[j] > cur_hi:
                cur_hi = hi[j]
            if lo[j] < cur_lo:
                cur_lo = lo[j]
            cum_hi[j] = cur_hi
            cum_lo[j] = cur_lo
        elif np.isfinite(cur_hi):
            cum_hi[j] = cur_hi
            cum_lo[j] = cur_lo
    cum_range_end = cum_hi - cum_lo  # range through end of bar j

    # 30-min path length S_30 through end of bar j (adjacent bars j-1 -> j both present)
    abs_move = np.zeros(1320, dtype=float)
    for j in range(1, 1320):
        if pres[j] and pres[j - 1]:
            abs_move[j] = abs(cl[j] - cl[j - 1])
    cs_am = np.r_[0.0, np.cumsum(abs_move)]
    s30_end = np.full(1320, np.nan, dtype=float)
    for j in range(1320):
        if pres[j]:
            lo_j = max(0, j - 29)
            s30_end[j] = cs_am[j + 1] - cs_am[lo_j]
        elif j > 0 and np.isfinite(s30_end[j - 1]):
            s30_end[j] = s30_end[j - 1]

    # Cumulative num_trades within track through end of bar j
    glx_cum_nt = np.full(1320, np.nan, dtype=float)
    if pres[0:930].any():
        first_g = int(np.flatnonzero(pres[0:930])[0])
        glx_cum_nt[0:930] = np.cumsum(nt[0:930])
        glx_cum_nt[0:first_g] = np.nan
    rth_cum_nt = np.full(1320, np.nan, dtype=float)
    if pres[930:1320].any():
        first_r = int(np.flatnonzero(pres[930:1320])[0])
        rth_cum_nt[930:1320] = np.cumsum(nt[930:1320])
        rth_cum_nt[930:930 + first_r] = np.nan

    # Shift by 1 minute so index m sees completed bars <= m - 1 (strictly < t_m)
    raw_range_at_m = np.full(1320, np.nan, dtype=float)
    raw_s30_at_m = np.full(1320, np.nan, dtype=float)
    raw_vol_at_m = np.full(1320, np.nan, dtype=float)
    raw_range_at_m[1:] = cum_range_end[:-1]
    raw_s30_at_m[1:] = s30_end[:-1]
    raw_vol_at_m[1:930] = glx_cum_nt[:929]
    raw_vol_at_m[931:1320] = rth_cum_nt[930:1319]

    # 500V bar speed & accel at t_cut = m * 60 (strictly end_s < t_cut)
    en500, ldur500 = load_500v_bars(d_str)
    raw_ldur_at_m = np.full(1320, np.nan, dtype=float)
    raw_a3_at_m = np.full(1320, np.nan, dtype=float)
    if len(en500) > 0:
        cut_secs = np.arange(1320, dtype=float) * 60.0
        b_idx = np.searchsorted(en500, cut_secs, side='left') - 1
        has_b = b_idx >= 0
        raw_ldur_at_m[has_b] = ldur500[b_idx[has_b]]
        has_a3 = b_idx >= 3
        raw_a3_at_m[has_a3] = ldur500[b_idx[has_a3]] - ldur500[b_idx[has_a3] - 3]

    # Bucket stats for 500V dur and accel3 (from completed 500V bars)
    dur_bkt = {}
    a3_bkt = {}
    for k in range(len(en500)):
        m_bar = min(1319, max(0, int(en500[k] // 60.0)))
        key = TOD_KEYS[m_bar]
        v = float(ldur500[k])
        rec = dur_bkt.get(key)
        if rec is None:
            dur_bkt[key] = [1, v, v * v]
        else:
            rec[0] += 1; rec[1] += v; rec[2] += v * v
        if k >= 3:
            va = float(ldur500[k] - ldur500[k - 3])
            reca = a3_bkt.get(key)
            if reca is None:
                a3_bkt[key] = [1, va, va * va]
            else:
                reca[0] += 1; reca[1] += va; reca[2] += va * va

    # 1-sec ES and NQ prices for 15-sec move at [t_cut - 16, t_cut - 1]
    p_nq_1s = build_1sec_last_prices(s_nq, 79200)
    p_es_1s = build_1sec_last_prices(s_es, 79200)
    d_nq_15_at_m = np.full(1320, np.nan, dtype=float)
    d_es_15_at_m = np.full(1320, np.nan, dtype=float)
    for m in range(1, 1320):
        t1 = m * 60 - 1
        t0 = t1 - 15
        if t0 >= 0:
            pn1, pn0 = p_nq_1s[t1], p_nq_1s[t0]
            pe1, pe0 = p_es_1s[t1], p_es_1s[t0]
            if np.isfinite(pn1) and np.isfinite(pn0) and np.isfinite(pe1) and np.isfinite(pe0):
                d_nq_15_at_m[m] = (pn1 - pn0) / TICK
                d_es_15_at_m[m] = (pe1 - pe0) / TICK

    # Bucket stats for ES & NQ 15s move variance (non-overlapping 15s windows across session)
    es_nq_sq_bkt = {}
    t_grid = np.arange(15, 79200, 15)
    dn_g = (p_nq_1s[t_grid] - p_nq_1s[t_grid - 15]) / TICK
    de_g = (p_es_1s[t_grid] - p_es_1s[t_grid - 15]) / TICK
    ok_g = np.isfinite(dn_g) & np.isfinite(de_g)
    for tg, dn, de in zip(t_grid[ok_g], dn_g[ok_g], de_g[ok_g]):
        m_bar = min(1319, int(tg // 60))
        key = TOD_KEYS[m_bar]
        rec = es_nq_sq_bkt.get(key)
        if rec is None:
            es_nq_sq_bkt[key] = [1, float(dn * dn), float(de * de)]
        else:
            rec[0] += 1; rec[1] += float(dn * dn); rec[2] += float(de * de)

    return {
        'date': d_str,
        'ev_missing': bool(s_nq.attrs.get('evening_missing', False) or s_es.attrs.get('evening_missing', False)),
        'pres': pres,
        'raw_range': raw_range_at_m,
        'raw_s30': raw_s30_at_m,
        'raw_vol': raw_vol_at_m,
        'raw_ldur': raw_ldur_at_m,
        'raw_a3': raw_a3_at_m,
        'd_nq_15': d_nq_15_at_m,
        'd_es_15': d_es_15_at_m,
        'dur_bkt': dur_bkt,
        'a3_bkt': a3_bkt,
        'es_nq_sq_bkt': es_nq_sq_bkt,
        'es_nq_15_samples': (t_grid[ok_g], dn_g[ok_g], de_g[ok_g]),
    }


def _pool_bkt_mean_sd(history, field, key):
    cnt = 0; s1 = 0.0; s2 = 0.0; n_sess = 0
    for h in history:
        rec = h[field].get(key)
        if rec is not None and rec[0] > 0:
            n_sess += 1
            cnt += rec[0]; s1 += rec[1]; s2 += rec[2]
    if n_sess < MIN_PRIOR_SESSIONS or cnt < 2:
        return np.nan, np.nan
    mu = s1 / cnt
    var = max(0.0, (s2 / cnt - mu * mu) * (cnt / (cnt - 1.0)))
    sd = math.sqrt(var)
    return (mu, sd) if sd > 1e-6 else (np.nan, np.nan)


def _pool_es_nq_beta(history, key):
    cnt = 0; snq2 = 0.0; ses2 = 0.0; n_sess = 0
    for h in history:
        rec = h['es_nq_sq_bkt'].get(key)
        if rec is not None and rec[0] > 0:
            n_sess += 1
            cnt += rec[0]; snq2 += rec[1]; ses2 += rec[2]
    if n_sess < MIN_PRIOR_SESSIONS or cnt < 20 or ses2 <= 1e-9:
        return np.nan
    return math.sqrt(snq2 / ses2)


def process_block(dates, valid_start, iv_dates, iv_vals, block_name):
    """Process one contiguous non-sealed block chronologically, returning feature DataFrame for dates >= valid_start."""
    assert_no_sealed_or_future(dates, label=block_name)
    hist = deque(maxlen=LOOKBACK_SESSIONS)
    div_bkt_hist = deque(maxlen=LOOKBACK_SESSIONS)
    frames = []
    skipped = []

    for d_str in dates:
        raw = compute_session_raw(d_str)
        if raw is None:
            skipped.append(d_str)
            continue

        # Compute causal betas & div15 bucket stats from prior sessions in hist BEFORE adding d_str
        beta_map = {}
        div_mu_sd = {}
        if len(hist) >= MIN_PRIOR_SESSIONS:
            all_keys = set(TOD_KEYS)
            for k in all_keys:
                beta_map[k] = _pool_es_nq_beta(hist, k)
                cnt = 0; s1 = 0.0; s2 = 0.0; ns = 0
                for dh in div_bkt_hist:
                    rec = dh.get(k)
                    if rec is not None and rec[0] > 0:
                        ns += 1; cnt += rec[0]; s1 += rec[1]; s2 += rec[2]
                if ns >= MIN_PRIOR_SESSIONS and cnt >= 2:
                    mu = s1 / cnt
                    var = max(0.0, (s2 / cnt - mu * mu) * (cnt / (cnt - 1.0)))
                    sd = math.sqrt(var)
                    if sd > 1e-6:
                        div_mu_sd[k] = (mu, sd)

        # Build cur_div_bkt for d_str using causal beta_map from prior sessions
        cur_div_bkt = {}
        tg_arr, dn_arr, de_arr = raw['es_nq_15_samples']
        for tg, dn, de in zip(tg_arr, dn_arr, de_arr):
            k = TOD_KEYS[min(1319, int(tg // 60))]
            b = beta_map.get(k, np.nan)
            if np.isfinite(b):
                val = math.log(abs(float(de) * b - float(dn)) + 0.25)
                rec = cur_div_bkt.get(k)
                if rec is None:
                    cur_div_bkt[k] = [1, val, val * val]
                else:
                    rec[0] += 1; rec[1] += val; rec[2] += val * val

        if d_str >= valid_start and len(hist) >= MIN_PRIOR_SESSIONS:
            # Stack trailing 20 sessions' per-minute arrays (L x 1320)
            rng_mat = np.vstack([h['raw_range'] for h in hist])
            s30_mat = np.vstack([h['raw_s30'] for h in hist])
            vol_mat = np.vstack([h['raw_vol'] for h in hist])

            # Vectorized column-wise stats across trailing <= 20 sessions
            def _col_z(cur, mat, use_median=False):
                cnt = np.sum(np.isfinite(mat), axis=0)
                ok = (cnt >= MIN_PRIOR_SESSIONS) & np.isfinite(cur)
                out = np.full(1320, np.nan, dtype=np.float32)
                if np.any(ok):
                    sub = mat[:, ok]
                    loc = np.nanmedian(sub, axis=0) if use_median else np.nanmean(sub, axis=0)
                    sd = np.nanstd(sub, axis=0, ddof=1)
                    good = ok.copy()
                    sub_good = sd > 1e-6
                    idx_ok = np.flatnonzero(ok)[sub_good]
                    z = (cur[idx_ok] - loc[sub_good]) / sd[sub_good]
                    out[idx_ok] = np.clip(z, -Z_CLIP, Z_CLIP).astype(np.float32)
                return out

            rng_z = _col_z(raw['raw_range'], rng_mat, use_median=False)
            vel_z = _col_z(raw['raw_s30'], s30_mat, use_median=True)
            vol_z = _col_z(raw['raw_vol'], vol_mat, use_median=False)

            # 500V dur_z, accel_3_z, and es_nq_div15_z per TOD bucket
            dur_stats = {k: _pool_bkt_mean_sd(hist, 'dur_bkt', k) for k in set(TOD_KEYS)}
            a3_stats = {k: _pool_bkt_mean_sd(hist, 'a3_bkt', k) for k in set(TOD_KEYS)}

            speed_z = np.full(1320, np.nan, dtype=np.float32)
            accel_z = np.full(1320, np.nan, dtype=np.float32)
            esnq_z = np.full(1320, np.nan, dtype=np.float32)

            for m in range(1320):
                k = TOD_KEYS[m]
                ld = raw['raw_ldur'][m]
                mu_d, sd_d = dur_stats[k]
                if np.isfinite(ld) and np.isfinite(mu_d):
                    speed_z[m] = np.clip((ld - mu_d) / sd_d, -Z_CLIP, Z_CLIP)
                a3 = raw['raw_a3'][m]
                mu_a, sd_a = a3_stats[k]
                if np.isfinite(a3) and np.isfinite(mu_a):
                    accel_z[m] = np.clip((a3 - mu_a) / sd_a, -Z_CLIP, Z_CLIP)
                dn = raw['d_nq_15'][m]
                de = raw['d_es_15'][m]
                b = beta_map.get(k, np.nan)
                if np.isfinite(dn) and np.isfinite(de) and np.isfinite(b) and k in div_mu_sd:
                    mu_g, sd_g = div_mu_sd[k]
                    lg = math.log(abs(float(de) * b - float(dn)) + 0.25)
                    esnq_z[m] = np.clip((lg - mu_g) / sd_g, -Z_CLIP, Z_CLIP)

            vix_pct = get_vix1d_pct_v2(d_str, iv_dates, iv_vals)
            vix_arr = np.full(1320, vix_pct, dtype=np.float32)

            # Keep minutes where the NQ 1-min bar exists (pres[m]) OR at least prior minute existed
            # and >= 7/8 features are finite
            fmat = np.column_stack([
                speed_z, accel_z, vel_z, rng_z, vix_arr, vol_z, TOD_FRAC_ARR, esnq_z
            ])
            n_fin = np.sum(np.isfinite(fmat), axis=1)
            # Also require minute m to be an active trading minute (pres[m] is True)
            keep = raw['pres'] & (n_fin >= 7)
            if np.any(keep):
                ms = np.flatnonzero(keep).astype(np.int16)
                df_d = pd.DataFrame({
                    'eff_session_date': d_str,
                    'block': block_name,
                    'sess_min': ms,
                    'is_rth': IS_RTH_ARR[ms],
                    'speed_dur_z': speed_z[ms],
                    'accel_3_z': accel_z[ms],
                    'velocity_30m_z': vel_z[ms],
                    'range_so_far_z': rng_z[ms],
                    'vix1d_vix_pct_v2': vix_arr[ms],
                    'volume_rel_z': vol_z[ms],
                    'tod_frac': TOD_FRAC_ARR[ms],
                    'es_nq_div15_z': esnq_z[ms],
                })
                frames.append(df_d)

        hist.append(raw)
        div_bkt_hist.append(cur_div_bkt)

    out_df = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    return out_df, skipped


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=os.path.join(ROOT, 'scratch', 'situation_discovery', 'minute_features.parquet'))
    args = ap.parse_args()

    store.ROOT = DATA_ROOT
    store.TICKS = os.path.join(DATA_ROOT, 'scratch', 'msm', 'ticks')

    d1 = store.trading_days(BLOCK1_START, BLOCK1_END)
    d2 = store.trading_days(BLOCK2_START, BLOCK2_END)
    assert_no_sealed_or_future(d1 + d2, label='trading_days')

    iv_dates, iv_vals = load_vix1d_vix_pct_v2_map()
    print(f'Building causal minute states: Block1={len(d1)} days ({d1[0]}..{d1[-1]}), Block2={len(d2)} days ({d2[0]}..{d2[-1]})')

    df1, sk1 = process_block(d1, BLOCK1_VALID_START, iv_dates, iv_vals, 'BLOCK1_2023_25')
    print(f'  Block1 done: {len(df1)} minute rows across {df1["eff_session_date"].nunique()} days (skipped missing ticks: {sk1})')
    df2, sk2 = process_block(d2, BLOCK2_VALID_START, iv_dates, iv_vals, 'BLOCK2_2026')
    print(f'  Block2 done: {len(df2)} minute rows across {df2["eff_session_date"].nunique()} days (skipped missing ticks: {sk2})')

    all_df = pd.concat([df1, df2], ignore_index=True)
    all_df['sess'] = np.where(all_df['is_rth'], 'RTH', 'GLX')
    assert_no_sealed_or_future(all_df['eff_session_date'], label='output')

    # Fixed 50/50 chronological split by session date
    all_days = sorted(all_df['eff_session_date'].unique())
    mid_idx = len(all_days) // 2
    disc_days = set(all_days[:mid_idx])
    all_df['split'] = np.where(all_df['eff_session_date'].isin(disc_days), 'DISCOVERY', 'CONFIRM')

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    tmp = args.out + '.tmp'
    all_df.to_parquet(tmp, index=False)
    os.replace(tmp, args.out)

    meta = {
        'total_rows': int(len(all_df)),
        'total_days': int(len(all_days)),
        'discovery_days': int(len(disc_days)),
        'discovery_range': [all_days[0], all_days[mid_idx - 1]],
        'confirm_days': int(len(all_days) - len(disc_days)),
        'confirm_range': [all_days[mid_idx], all_days[-1]],
        'rth_rows': int((all_df['sess'] == 'RTH').sum()),
        'glx_rows': int((all_df['sess'] == 'GLX').sum()),
        'skipped_days': {'block1': sk1, 'block2': sk2},
        'nan_rates': {c: round(float(all_df[c].isna().mean()), 5) for c in FEATURE_COLS},
    }
    meta_p = args.out.replace('.parquet', '.meta.json')
    with open(meta_p, 'w') as fh:
        json.dump(meta, fh, indent=2)
    print('Summary:', json.dumps(meta, indent=2))


if __name__ == '__main__':
    main()
