"""9-Year EXPLORE Market Data & Causal Daily Level Builder for the Multi-Year Gauntlet.

Loads stitched 1-minute bars (strictly EXPLORE: 2016-09-09..2025-05-16; NEVER SEALED, NEVER VAULT),
computes exact causal structural levels per trading day (PD High/Low/VAH/VAL/POC via bar high-low volume
spreading per hr-021, ON High/Low, OR5 High/Low/Mid, IB High/Low/Mid, RTH Open, Prior Close, ADR20),
and attaches causal VIX, VIX1D/VIX, Prior-Day Range ratio, and 4H Value Area context from scratch/lab/store.

Keeps an LRU of size 1 in memory (~70 MB) so lab-query.service stays well inside MemoryHigh=1200M.
"""
import gc
import json
import os
import sys

import numba as nb
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import explore_engine as E  # noqa: E402

EXPLORE_MIN = '2016-09-09'
EXPLORE_MAX = '2025-05-16'  # strictly before SEALED 2025-05-17..2026-06-14
STITCH_DIR = os.path.join(ROOT, 'scratch', 'stat_model')
SPECS_PATH = os.path.join(ROOT, 'scripts', 'quant', 'contract_specs.json')

SUPPORTED_ROOTS = ('NQ', 'ES', 'RTY', 'GC', 'CL')
_ROOT_CACHE = {'root': None, 'data': None}


def load_instrument_spec(root):
    raw = json.load(open(SPECS_PATH))
    if root in raw.get('roots', {}):
        s = raw['roots'][root]
    elif root in raw.get('outside_panel_specs', {}):
        s = raw['outside_panel_specs'][root]
    else:
        raise ValueError(f'unsupported root {root}')
    micro = s['micro']
    lucid = s.get('prop_lucid') or {}
    fee_rt = 2.0 * float(lucid['fee_per_side_usd']) if lucid.get('fee_per_side_usd') is not None else 2.0
    return {
        'root': root,
        'symbol': micro['symbol'],
        'usd_per_point': float(micro['usd_per_point']),
        'tick': float(micro['tick']),
        'tick_usd': float(micro['tick']) * float(micro['usd_per_point']),
        'lucid_fee_rt': round(fee_rt, 2),
    }


@nb.njit(cache=True)
def _compute_day_profiles(day_idx, n_days, et_min, high, low, close, vol, open_, roll_flag):
    """Causal daily structural levels from 1m bars. Volume profile spreads each bar across high-low (hr-021)."""
    # Day arrays for CURRENT day (used AFTER formation or next day as PD levels)
    rth_hi = np.full(n_days, np.nan)
    rth_lo = np.full(n_days, np.nan)
    rth_open = np.full(n_days, np.nan)
    rth_close = np.full(n_days, np.nan)
    rth_vah = np.full(n_days, np.nan)
    rth_val = np.full(n_days, np.nan)
    rth_poc = np.full(n_days, np.nan)
    on_hi = np.full(n_days, np.nan)
    on_lo = np.full(n_days, np.nan)
    or5_hi = np.full(n_days, np.nan)
    or5_lo = np.full(n_days, np.nan)
    ib_hi = np.full(n_days, np.nan)
    ib_lo = np.full(n_days, np.nan)
    day_roll = np.zeros(n_days, np.bool_)
    day_start = np.full(n_days, -1, np.int64)
    day_end = np.full(n_days, -1, np.int64)

    n = len(day_idx)
    i = 0
    while i < n:
        d = day_idx[i]
        day_start[d] = i
        j = i
        rhi, rlo = -1e18, 1e18
        ohi, olo = -1e18, 1e18
        orhi, orlo = -1e18, 1e18
        ibhi, iblo = -1e18, 1e18
        rop, rcl = np.nan, np.nan
        is_r = False
        while j < n and day_idx[j] == d:
            if roll_flag[j]:
                is_r = True
            m = et_min[j]
            h, l, o, c = high[j], low[j], open_[j], close[j]
            # Globex overnight: 18:00..23:59 or 00:00..09:29 ET
            if m >= 1080 or m < 570:
                if h > ohi:
                    ohi = h
                if l < olo:
                    olo = l
            # RTH: 09:30..15:59 ET
            if 570 <= m < 960:
                if np.isnan(rop):
                    rop = o
                rcl = c
                if h > rhi:
                    rhi = h
                if l < rlo:
                    rlo = l
                if m < 575:
                    if h > orhi:
                        orhi = h
                    if l < orlo:
                        orlo = l
                if m < 630:
                    if h > ibhi:
                        ibhi = h
                    if l < iblo:
                        iblo = l
            j += 1
        day_end[d] = j
        day_roll[d] = is_r
        if rhi > -1e17:
            rth_hi[d] = rhi
            rth_lo[d] = rlo
            rth_open[d] = rop
            rth_close[d] = rcl
            # 60-bin high-low spread volume profile for RTH VAH/VAL/POC (hr-021)
            span = rhi - rlo
            if span > 0:
                nbins = 60
                bins = np.zeros(nbins, np.float64)
                inv_span = nbins / span
                tot_v = 0.0
                for k in range(i, j):
                    mk = et_min[k]
                    if 570 <= mk < 960:
                        vk = float(vol[k]) if vol[k] > 0 else 1.0
                        b0 = int((low[k] - rlo) * inv_span)
                        b1 = int((high[k] - rlo) * inv_span)
                        if b0 < 0:
                            b0 = 0
                        if b1 >= nbins:
                            b1 = nbins - 1
                        if b1 < b0:
                            b1 = b0
                        share = vk / (b1 - b0 + 1)
                        for b in range(b0, b1 + 1):
                            bins[b] += share
                        tot_v += vk
                if tot_v > 0:
                    poc_b = 0
                    for b in range(1, nbins):
                        if bins[b] > bins[poc_b]:
                            poc_b = b
                    target_v = 0.70 * tot_v
                    acc = bins[poc_b]
                    lo_b = poc_b
                    hi_b = poc_b
                    while acc < target_v and (lo_b > 0 or hi_b < nbins - 1):
                        up_v = bins[hi_b + 1] if hi_b + 1 < nbins else -1.0
                        dn_v = bins[lo_b - 1] if lo_b - 1 >= 0 else -1.0
                        if up_v >= dn_v:
                            hi_b += 1
                            acc += up_v
                        else:
                            lo_b -= 1
                            acc += dn_v
                    step = span / nbins
                    rth_poc[d] = rlo + (poc_b + 0.5) * step
                    rth_val[d] = rlo + lo_b * step
                    rth_vah[d] = rlo + (hi_b + 1.0) * step
        if ohi > -1e17:
            on_hi[d] = ohi
            on_lo[d] = olo
        if orhi > -1e17:
            or5_hi[d] = orhi
            or5_lo[d] = orlo
        if ibhi > -1e17:
            ib_hi[d] = ibhi
            ib_lo[d] = iblo
        i = j

    return (
        day_start, day_end, day_roll,
        rth_hi, rth_lo, rth_open, rth_close, rth_vah, rth_val, rth_poc,
        on_hi, on_lo, or5_hi, or5_lo, ib_hi, ib_lo,
    )


def _attach_day_context(dates_pd, root):
    """Attach causal daily market context (VIX, VIX1D/VIX, Prior-Day Range ratio, ADR20, 4H VA)."""
    n_days = len(dates_pd)
    # Use 09:30 ET as the causal snapshot time for daily pre-RTH context (prior VIX close = 16:30 prev day)
    dec = pd.DataFrame({
        'trade_date': dates_pd,
        'session': 'RTH',
        'decision_utc': (dates_pd.tz_localize(E.TZ) + pd.Timedelta(hours=9, minutes=30)).tz_convert('UTC'),
        'adr': np.nan,
    })
    out = {}
    for fid in ('vix_level', 'vix1d_vix', 'vix_change_5d'):
        vals, _ = E.factor_values(fid, 'NQ', dec)
        lab = E.bucketize(vals, 'numeric', dec)
        out[fid] = vals.to_numpy(float)
        out[f'{fid}_b'] = lab.to_numpy(object)

    # 4H VA migration & acceptance (available for NQ and ES; None for others)
    if root in ('NQ', 'ES'):
        for fid in ('va4h_migration', 'va4h_acceptance'):
            vals, _ = E.factor_values(fid, root, dec)
            out[fid] = vals.to_numpy(object)
    else:
        out['va4h_migration'] = np.full(n_days, None, dtype=object)
        out['va4h_acceptance'] = np.full(n_days, None, dtype=object)
    return out


def load_root(root):
    root = root.upper()
    if root not in SUPPORTED_ROOTS:
        raise ValueError(f'root must be one of {", ".join(SUPPORTED_ROOTS)}')
    if _ROOT_CACHE['root'] == root and _ROOT_CACHE['data'] is not None:
        return _ROOT_CACHE['data']

    # Evict prior root before reading new parquet so peak RSS stays well inside MemoryMax (1500M)
    _ROOT_CACHE['root'] = None
    _ROOT_CACHE['data'] = None
    gc.collect()

    path = os.path.join(STITCH_DIR, f'stitched_1m_{root}.parquet')
    if not os.path.exists(path):
        raise ValueError(f'missing stitched 1m file for {root}')

    df = pd.read_parquet(
        path,
        columns=['open', 'high', 'low', 'close', 'volume', 'trade_date', 'roll'],
        filters=[('trade_date', '>=', pd.Timestamp(EXPLORE_MIN)), ('trade_date', '<=', pd.Timestamp(EXPLORE_MAX))],
    )
    if not len(df):
        raise ValueError(f'no EXPLORE bars for {root}')

    ts_et = df.index.tz_convert(E.TZ)
    et_min = (ts_et.hour.to_numpy(np.int16) * 60 + ts_et.minute.to_numpy(np.int16)).astype(np.int16)
    td_ns = df['trade_date'].to_numpy()
    uniq_dates, day_idx = np.unique(td_ns, return_inverse=True)
    day_idx = day_idx.astype(np.int32)
    n_days = len(uniq_dates)

    open_ = df['open'].to_numpy(np.float64, copy=True)
    high = df['high'].to_numpy(np.float64, copy=True)
    low = df['low'].to_numpy(np.float64, copy=True)
    close = df['close'].to_numpy(np.float64, copy=True)
    vol = df['volume'].to_numpy(np.int32, copy=True)
    roll = df['roll'].fillna(False).to_numpy(np.bool_, copy=True)
    del df, ts_et, td_ns
    gc.collect()

    (
        day_start, day_end, day_roll,
        rth_hi, rth_lo, rth_open, rth_close, rth_vah, rth_val, rth_poc,
        on_hi, on_lo, or5_hi, or5_lo, ib_hi, ib_lo,
    ) = _compute_day_profiles(day_idx, n_days, et_min, high, low, close, vol, open_, roll)

    # Causal Prior-Day levels = shifted by 1 trading day (hr-020: strictly yesterday's completed RTH!)
    def _shift1(arr):
        s = np.empty_like(arr)
        s[0] = np.nan
        s[1:] = arr[:-1]
        return s

    pd_hi = _shift1(rth_hi)
    pd_lo = _shift1(rth_lo)
    pd_close = _shift1(rth_close)
    pd_vah = _shift1(rth_vah)
    pd_val = _shift1(rth_val)
    pd_poc = _shift1(rth_poc)

    # Causal ADR20 & Prior-Day Range / 20d Median computed strictly from completed prior RTH ranges
    rng_s = pd.Series(rth_hi - rth_lo)
    adr20 = rng_s.shift(1).rolling(20, min_periods=10).mean().to_numpy(float)
    pdr_ratio = (rng_s.shift(1) / rng_s.shift(2).rolling(20, min_periods=10).median()).to_numpy(float)
    adr20_med = pd.Series(adr20).rolling(250, min_periods=60).median().to_numpy(float)

    dates_pd = pd.to_datetime(uniq_dates)
    dec_stub = pd.DataFrame({'session': 'RTH'}, index=np.arange(n_days))
    adr20_b = E.bucketize(pd.Series(adr20), 'numeric', dec_stub).to_numpy(object)
    pdr_b = E.bucketize(pd.Series(pdr_ratio), 'numeric', dec_stub).to_numpy(object)

    ctx = _attach_day_context(dates_pd, root)
    date_strs = dates_pd.strftime('%Y-%m-%d').to_numpy()
    dows = dates_pd.day_name().str[:3].to_numpy()
    years = dates_pd.year.to_numpy(np.int32)

    data = {
        'root': root,
        'spec': load_instrument_spec(root),
        'n_bars': len(open_),
        'n_days': n_days,
        'open': open_, 'high': high, 'low': low, 'close': close, 'vol': vol,
        'et_min': et_min, 'day_idx': day_idx,
        'day_start': day_start, 'day_end': day_end, 'day_roll': day_roll,
        'date_strs': date_strs, 'dows': dows, 'years': years,
        'levels': {
            'PD_HIGH': pd_hi, 'PD_LOW': pd_lo, 'PD_VAH': pd_vah, 'PD_VAL': pd_val, 'PD_POC': pd_poc,
            'PD_CLOSE': pd_close, 'ON_HIGH': on_hi, 'ON_LOW': on_lo,
            'OR5_HIGH': or5_hi, 'OR5_LOW': or5_lo, 'OR5_MID': 0.5 * (or5_hi + or5_lo),
            'IB_HIGH': ib_hi, 'IB_LOW': ib_lo, 'IB_MID': 0.5 * (ib_hi + ib_lo),
            'RTH_OPEN': rth_open,
        },
        'adr20': adr20, 'adr20_med': adr20_med, 'adr20_b': adr20_b,
        'pdr_ratio': pdr_ratio, 'pdr_b': pdr_b,
        **ctx,
    }
    _ROOT_CACHE['root'] = root
    _ROOT_CACHE['data'] = data
    return data
