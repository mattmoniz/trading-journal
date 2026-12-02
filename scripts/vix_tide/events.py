#!/usr/bin/env python3
"""Outcome-free event & tell builder for row 246 (VIX tide-shift test).

Implements docs/VIX_TIDE_SHIFT_PREREG_20261202.md Sections 3-4 as superseded by:
  - Amendment A (Section 9, J182): causal roll-adjusted ES (features_htf), thin_front
    masked, holiday-patched VX expiries, real-minute staleness caps (<=5m RTH / <=10m GLX),
    decoupled vx_front, strict dvx_front_60 != 0, trailing-252d vol terciles.
  - Amendment B (Section 10, J183): S4_pb_med causal pullback-reset swings, |z_dvx60| > 0.25
    dead zone for primary T1, scheduled CPI/NFP/FOMC [-5m, +60m] news exclusion via
    features_bars.load_calendar(), m=13 primary family P + m=1 T5_0DTE_hi.

ZERO NQ/ES forward outcomes are computed or loaded here.
"""
import argparse
import glob
import os
import sys
import numpy as np
import pandas as pd
import numba

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (
    os.path.join(ROOT, 'scripts', 'stat_model'),
    os.path.join(ROOT, 'scripts', 'lib'),
):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import features_bars as FB  # noqa: E402
import features_htf as HTF  # noqa: E402

ET = FB.ET
MAIN_ROOT = '/home/mmoniz/trading-journal'
DATA_ROOT = ROOT if os.path.exists(os.path.join(ROOT, 'scratch', 'stat_model', 'stitched_1m_ES.parquet')) else MAIN_ROOT
SM = os.path.join(DATA_ROOT, 'scratch', 'stat_model')
if FB.SM != SM and os.path.exists(SM):
    FB.SM = SM

SCREEN_START = '2016-10-07'
SCREEN_END = '2022-12-31'
CONFIRM_START = '2023-01-01'
CONFIRM_END = '2026-11-30'

T5_SCREEN_START = '2022-06-01'
T5_SCREEN_END = '2024-06-30'
T5_CONFIRM_START = '2024-07-01'
T5_CONFIRM_END = '2026-11-30'

PRIMARY_P_ARMS = [
    'T1_RTH_60m', 'T1_RTH_rest', 'T1_GLX_60m', 'T1_GLX_240m',
    'T2_RTH_60m', 'T2_RTH_rest', 'T2_GLX_60m', 'T2_GLX_240m',
    'T3_5D_1d', 'T3_5D_5d', 'T3_5d', 'T3_20d', 'T5_VIX9D_hi',
]
T5_FAMILY_ARMS = ['T5_0DTE_hi']
DESCRIPTIVE_ARMS = ['T4_start', 'T4_end', 'T5_VIX9D_lo', 'T5_0DTE_lo']


def build_clean_vx(es_index, vx_dir=None):
    """Build Amendment-A VX term structure aligned to es_index (no lookahead).

    - Patches exchange-holiday settlement dates (contract ceases trading after its last
      actual trade_date if < features_bars.vx_expiry(code)).
    - Computes vx_front and vx_second independently via real-minute backward searchsorted
      with staleness cap <= 5m in RTH and <= 10m in Globex.
    - Computes 60-min changes with exact 60m lag, same-contract check, and endpoint freshness.
    """
    vx_dir = vx_dir or os.path.join(SM, 'bars_1m')
    frames = []
    for p in sorted(glob.glob(os.path.join(vx_dir, 'VX*_FUT_CFE.parquet'))):
        b = pd.read_parquet(p, columns=['close'])
        b['c'] = os.path.basename(p).split('_')[0]
        frames.append(b)
    if not frames:
        raise FileNotFoundError(f'No VX*_FUT_CFE.parquet files found in {vx_dir}')
    vx = pd.concat(frames).sort_index()

    exp_map = {}
    last_tds = {}
    for c, g in vx.groupby('c'):
        last_ts = g.index.max().tz_convert(ET)
        last_tds[c] = (last_ts.tz_localize(None) + pd.Timedelta(hours=6)).normalize()
    data_end = max(last_tds.values())
    for c, last_td in last_tds.items():
        sched = FB.vx_expiry(c)
        # a contract still trading at the data's last date (e.g. VXZ26) is not expired: keep its scheduled expiry (J191 fix 3.5)
        exp_map[c] = last_td if (last_td < sched and last_td < data_end) else sched
    exp = pd.Series(exp_map).sort_values()
    names = list(exp.index)
    exs = exp.to_numpy()

    es_et = es_index.tz_convert(ET)
    es_td = (es_et.tz_localize(None) + pd.Timedelta(hours=6)).normalize()
    em = es_et.hour * 60 + es_et.minute
    is_rth = (em >= 570) & (em < 960)

    td_to_fn, td_to_sn = {}, {}
    for d in np.unique(es_td):
        live = [n for n, e in zip(names, exs) if e > d]
        td_to_fn[d] = live[0] if len(live) >= 1 else ''
        td_to_sn[d] = live[1] if len(live) >= 2 else ''

    fn_arr = pd.Series(es_td).map(td_to_fn).to_numpy(dtype=object)
    sn_arr = pd.Series(es_td).map(td_to_sn).to_numpy(dtype=object)

    vx_by_c = {}
    for c, g in vx.groupby('c'):
        ts_ns = g.index.tz_convert('UTC').as_unit('ns').astype('int64').to_numpy()
        cls = g['close'].to_numpy(dtype=np.float64)
        vx_by_c[c] = (ts_ns, cls)

    es_ns = es_index.tz_convert('UTC').as_unit('ns').astype('int64').to_numpy()
    tol_ns = np.where(is_rth, 5 * 60 * 1_000_000_000, 10 * 60 * 1_000_000_000)

    def lookup(contract_arr):
        val = np.full(len(es_ns), np.nan, dtype=np.float64)
        age_s = np.full(len(es_ns), np.nan, dtype=np.float64)
        for c in np.unique(contract_arr):
            if not c or c not in vx_by_c:
                continue
            idx_pos = np.flatnonzero(contract_arr == c)
            q_ns = es_ns[idx_pos]
            c_ts, c_cls = vx_by_c[c]
            pos = np.searchsorted(c_ts, q_ns, side='right') - 1
            valid = pos >= 0
            p_clip = np.maximum(pos, 0)
            dt_ns = q_ns - c_ts[p_clip]
            ok = valid & (dt_ns <= tol_ns[idx_pos])
            val[idx_pos[ok]] = c_cls[p_clip[ok]]
            age_s[idx_pos[valid]] = dt_ns[valid] / 1e9
        return val, age_s

    f1, age1 = lookup(fn_arr)
    f2, age2 = lookup(sn_arr)
    slope = np.where(np.isfinite(f1) & np.isfinite(f2) & (f1 > 0), (f2 - f1) / f1, np.nan)

    lag_ns = es_ns - 60 * 60 * 1_000_000_000
    pos60 = np.searchsorted(es_ns, lag_ns, side='left')
    p60 = np.minimum(pos60, max(len(es_ns) - 1, 0))
    has60 = (pos60 < len(es_ns)) & (es_ns[p60] == lag_ns)

    same_fn = has60 & (fn_arr == fn_arr[p60]) & (fn_arr != '')
    same_sn = same_fn & (sn_arr == sn_arr[p60]) & (sn_arr != '')

    dvx_front_60 = np.where(same_fn, f1 - f1[p60], np.nan)
    dvx_slope_60 = np.where(same_sn, slope - slope[p60], np.nan)

    return pd.DataFrame({
        'vx_front': f1,
        'vx_second': f2,
        'vx_slope': slope,
        'fn': fn_arr,
        'sn': sn_arr,
        'dvx_front_60': dvx_front_60,
        'dvx_slope_60': dvx_slope_60,
        'age1_s': age1,
        'age2_s': age2,
    }, index=es_index)


@numba.njit
def compute_swing_metrics_seg(ts_s, cls, adr, seg_codes):
    """Strictly causal 60m prior max/min close and range/adr20 within contiguous segments."""
    n = len(ts_s)
    max60 = np.full(n, np.nan)
    min60 = np.full(n, np.nan)
    rng60 = np.full(n, np.nan)
    seg_start = 0
    for i in range(n):
        if i > 0 and seg_codes[i] != seg_codes[i - 1]:
            seg_start = i
        t_cur = ts_s[i]
        if t_cur - ts_s[seg_start] >= 3600:
            mx = -1e18
            mn = 1e18
            cnt = 0
            j = i - 1
            while j >= seg_start and ts_s[j] >= t_cur - 3600:
                v = cls[j]
                if v > mx:
                    mx = v
                if v < mn:
                    mn = v
                cnt += 1
                j -= 1
            if cnt >= 30:
                max60[i] = mx
                min60[i] = mn
                rng60[i] = (max(mx, cls[i]) - min(mn, cls[i])) / adr[i]
    return max60, min60, rng60


@numba.njit
def extract_swings_s4(seg_code, ts_s, cls, adr, mx, mn, rng, min_rng, med_arr, cooldown_s=3600):
    """Amendment B S4_pb_med causal swing detector.

    Requires:
      1. close > max60 (high) or close < min60 (low)
      2. rng60 >= trailing-20-session (sess, hour_et) median rng60
      3. 60-min cooldown per side
      4. Causal pullback-reset >= med_rng60 * adr20 from running peak/trough since same-side swing
         (or an opposite-side swing firing) before same side re-arms.
    Returns int8 array: +1 high, -1 low, 0 none.
    """
    n = len(ts_s)
    out = np.zeros(n, np.int8)
    last_hi_t = -10**12
    last_lo_t = -10**12
    hi_armed = True
    lo_armed = True
    peak_since_hi = -1e18
    trough_since_lo = 1e18

    for i in range(n):
        if i == 0 or seg_code[i] != seg_code[i - 1]:
            last_hi_t = -10**12
            last_lo_t = -10**12
            hi_armed = True
            lo_armed = True
            peak_since_hi = cls[i]
            trough_since_lo = cls[i]
        c = cls[i]
        if c > peak_since_hi:
            peak_since_hi = c
        if c < trough_since_lo:
            trough_since_lo = c

        pb_req = med_arr[i] * adr[i]
        if not hi_armed and np.isfinite(pb_req) and (peak_since_hi - c >= pb_req):
            hi_armed = True
        if not lo_armed and np.isfinite(pb_req) and (c - trough_since_lo >= pb_req):
            lo_armed = True

        if not (np.isfinite(mx[i]) and np.isfinite(mn[i]) and np.isfinite(rng[i]) and np.isfinite(min_rng[i])):
            continue

        is_hi = (c > mx[i]) and (rng[i] >= min_rng[i])
        is_lo = (c < mn[i]) and (rng[i] >= min_rng[i])

        if is_hi and (ts_s[i] - last_hi_t >= cooldown_s) and hi_armed:
            out[i] = 1
            last_hi_t = ts_s[i]
            hi_armed = False
            peak_since_hi = c
            lo_armed = True
            continue
        if is_lo and (ts_s[i] - last_lo_t >= cooldown_s) and lo_armed:
            out[i] = -1
            last_lo_t = ts_s[i]
            lo_armed = False
            trough_since_lo = c
            hi_armed = True
    return out


def causal_bucket_thresholds(df_in):
    """Trailing-20-session causal distributions per (sess, hour_et) for rng60, dvx_slope_60, dvx_front_60."""
    n = len(df_in)
    med_rng60 = np.full(n, np.nan)
    sl_p20 = np.full(n, np.nan)
    sl_p80 = np.full(n, np.nan)
    dvx1_sd = np.full(n, np.nan)

    pos_lookup = pd.Series(np.arange(n, dtype=np.int64), index=df_in.index)
    for (_, _), g in df_in.groupby(['sess', 'hour_et'], sort=False):
        tds = g.td_str.to_numpy()
        pos_all = pos_lookup.loc[g.index].to_numpy()
        r60 = g.rng60.to_numpy()
        sl = g.dvx_slope_60.to_numpy()
        d1 = g.dvx_front_60.to_numpy()

        uniq_pos = np.flatnonzero(np.r_[True, tds[1:] != tds[:-1], True])
        hist_r60, hist_sl, hist_d1 = [], [], []
        for k in range(len(uniq_pos) - 1):
            a, b = uniq_pos[k], uniq_pos[k + 1]
            p_slice = pos_all[a:b]
            if len(hist_r60) >= 5:
                arr60 = np.concatenate(hist_r60[-20:])
                arr60 = arr60[np.isfinite(arr60)]
                if len(arr60) >= 20:
                    med_rng60[p_slice] = np.quantile(arr60, 0.50)
            if len(hist_sl) >= 5:
                arr_sl = np.concatenate(hist_sl[-20:])
                arr_sl = arr_sl[np.isfinite(arr_sl)]
                if len(arr_sl) >= 20:
                    sl_p20[p_slice] = np.quantile(arr_sl, 0.20)
                    sl_p80[p_slice] = np.quantile(arr_sl, 0.80)
            if len(hist_d1) >= 5:
                arr_d1 = np.concatenate(hist_d1[-20:])
                arr_d1 = arr_d1[np.isfinite(arr_d1)]
                if len(arr_d1) >= 20:
                    dvx1_sd[p_slice] = np.std(arr_d1, ddof=1)
            hist_r60.append(r60[a:b])
            hist_sl.append(sl[a:b])
            hist_d1.append(d1[a:b])
    return med_rng60, sl_p20, sl_p80, dvx1_sd


def compute_news_mask(index_utc, cal=None, pre_min=5.0, post_min=60.0):
    """True for bars within [-pre_min, +post_min] of scheduled CPI, NFP, FOMC_DECISION (FOMC_UNSCHED kept)."""
    if cal is None:
        cal = FB.load_calendar()
    cal_sched = cal[cal.event_type != 'FOMC_UNSCHED']
    cal_ns = np.sort(cal_sched.ts.dt.tz_convert('UTC').dt.as_unit('ns').astype('int64').to_numpy())
    if len(cal_ns) == 0:
        return np.zeros(len(index_utc), dtype=bool)
    df_ns = index_utc.tz_convert('UTC').as_unit('ns').astype('int64').to_numpy()
    idx_prev = np.searchsorted(cal_ns, df_ns, side='right') - 1
    idx_next = np.searchsorted(cal_ns, df_ns, side='left')
    min_since = np.where(idx_prev >= 0, (df_ns - cal_ns[np.maximum(idx_prev, 0)]) / 6e10, 9999.0)
    min_to = np.where(idx_next < len(cal_ns), (cal_ns[np.minimum(idx_next, len(cal_ns) - 1)] - df_ns) / 6e10, 9999.0)
    return (min_since <= post_min) | (min_to <= pre_min)


def build_short_features(es_path=None, roll_path=None, vx_dir=None, cal=None, end_date=CONFIRM_END):
    """Load ES stitched bars, apply Amendment A hygiene + causal thresholds + S4_pb_med swings."""
    es_path = es_path or os.path.join(SM, 'stitched_1m_ES.parquet')
    roll_path = roll_path or os.path.join(SM, 'roll_ES.parquet')

    es = pd.read_parquet(es_path, columns=['high', 'low', 'close', 'trade_date', 'contract'])
    cal_es = pd.read_parquet(roll_path, columns=['trade_date', 'thin_front'])

    rng = es.groupby('trade_date').agg(h=('high', 'max'), l=('low', 'min'))
    adr20 = (rng.h - rng.l).shift(1).rolling(20, min_periods=20).mean().rename('adr20')
    es = es.join(adr20, on='trade_date')
    valid_tds = set(cal_es.trade_date[~cal_es.thin_front])
    es = es[es.trade_date.isin(valid_tds) & es.adr20.notna()].copy()
    if end_date:
        es = es[es.trade_date.dt.strftime('%Y-%m-%d') <= end_date].copy()

    offsets = HTF.roll_offsets(es)
    adj_c, adj_h, adj_l = HTF.adjusted(es, offsets)
    es['adj_close'] = adj_c
    es['adj_high'] = adj_h
    es['adj_low'] = adj_l

    et = es.index.tz_convert(ET)
    es['etmin'] = et.hour * 60 + et.minute
    es['sess'] = np.where(
        (es.etmin >= 570) & (es.etmin < 960), 'RTH',
        np.where((es.etmin >= 1110) | (es.etmin < 570), 'GLX', 'EXCL'),
    )
    es['hour_et'] = et.hour
    es['blk2h'] = (es.hour_et // 2) * 2
    es['td_str'] = es.trade_date.dt.strftime('%Y-%m-%d')

    vx_df = build_clean_vx(es.index, vx_dir=vx_dir)
    for col in vx_df.columns:
        es[col] = vx_df[col].to_numpy()

    rth_vx_daily = es[es.sess == 'RTH'].groupby('trade_date')['vx_front'].last().dropna()
    vx_q33 = rth_vx_daily.shift(1).rolling(252, min_periods=60).quantile(1 / 3)
    vx_q67 = rth_vx_daily.shift(1).rolling(252, min_periods=60).quantile(2 / 3)
    vx_prior = rth_vx_daily.shift(1)
    vol_reg_daily = pd.Series(
        np.where(vx_prior < vx_q33, 0, np.where(vx_prior < vx_q67, 1, 2)),
        index=rth_vx_daily.index,
    ).where(vx_q33.notna(), 1)
    es['vol_reg'] = es.trade_date.map(vol_reg_daily).fillna(1).astype(np.int8)

    df = es[es.sess.isin(['RTH', 'GLX'])].copy()
    df['ts_s'] = df.index.tz_convert('UTC').as_unit('ns').astype('int64').to_numpy() // 1_000_000_000
    seg_id = df.td_str + '_' + df.sess + '_' + df.contract.astype(str)
    seg_codes = pd.factorize(seg_id)[0].astype(np.int64)
    df['seg_code'] = seg_codes

    max60, min60, rng60 = compute_swing_metrics_seg(
        df.ts_s.to_numpy(), df.adj_close.to_numpy(), df.adr20.to_numpy(), seg_codes,
    )
    df['max60'] = max60
    df['min60'] = min60
    df['rng60'] = rng60

    med_r60, sl_p20, sl_p80, dvx1_sd = causal_bucket_thresholds(df)
    df['med_rng60'] = med_r60
    df['sl_p20'] = sl_p20
    df['sl_p80'] = sl_p80
    df['dvx1_sd'] = dvx1_sd
    df['z_dvx1'] = df.dvx_front_60 / np.where(df.dvx1_sd > 1e-6, df.dvx1_sd, np.nan)
    df['near_news_60m'] = compute_news_mask(df.index, cal=cal, pre_min=5.0, post_min=60.0)

    df['swing_s4'] = extract_swings_s4(
        df.seg_code.to_numpy(),
        df.ts_s.to_numpy(),
        df.adj_close.to_numpy(),
        df.adr20.to_numpy(),
        df.max60.to_numpy(),
        df.min60.to_numpy(),
        df.rng60.to_numpy(),
        df.med_rng60.to_numpy(),
        df.med_rng60.to_numpy(),
        3600,
    )
    etm = df.etmin.to_numpy()
    df['sess_min'] = np.where(etm >= 1080, etm - 1080, etm + 360).astype(np.int32)
    return df


def build_daily_tells(df, iv_dir=None):
    """Build daily RTH-aligned tells (T3, T3_5D, T5_VIX9D, T5_0DTE, descriptive T4)."""
    iv_dir = iv_dir or os.path.join(DATA_ROOT, 'scratch', 'iv')
    rth = df[df.sess == 'RTH']
    daily = rth.groupby('td_str').agg(
        es_rth_close=('adj_close', 'last'),
        adr20=('adr20', 'first'),
        vol_reg=('vol_reg', 'first'),
        vx_1559=('vx_front', 'last'),
        slope_1559=('vx_slope', 'last'),
    ).sort_index()

    for sym in ('VIX', 'VIX9D', 'VIX1D'):
        d = pd.read_csv(os.path.join(iv_dir, f'iv_daily_{sym}.csv'), usecols=['trade_date', 'close'])
        s = d.set_index('trade_date').close.astype(float).sort_index()
        daily[sym] = s.reindex(daily.index)

    daily['vix_chg5'] = daily['VIX'] - daily['VIX'].shift(5)
    daily['vix9d_vix'] = daily['VIX9D'] / daily['VIX']
    daily['vix1d_vix'] = daily['VIX1D'] / daily['VIX']
    daily['vix9d_p33'] = daily['vix9d_vix'].shift(1).rolling(60, min_periods=40).quantile(1 / 3)
    daily['vix9d_p67'] = daily['vix9d_vix'].shift(1).rolling(60, min_periods=40).quantile(2 / 3)
    daily['vix1d_p33'] = daily['vix1d_vix'].shift(1).rolling(60, min_periods=40).quantile(1 / 3)
    daily['vix1d_p67'] = daily['vix1d_vix'].shift(1).rolling(60, min_periods=40).quantile(2 / 3)

    vq33 = daily['VIX'].shift(1).rolling(252, min_periods=60).quantile(1 / 3)
    vq67 = daily['VIX'].shift(1).rolling(252, min_periods=60).quantile(2 / 3)
    daily['vix_reg'] = np.where(daily['VIX'].shift(1) < vq33, 0, np.where(daily['VIX'].shift(1) < vq67, 1, 2))
    daily.loc[vq33.isna(), 'vix_reg'] = 1

    daily['max20'] = daily['es_rth_close'].shift(1).rolling(20, min_periods=20).max()
    daily['min20'] = daily['es_rth_close'].shift(1).rolling(20, min_periods=20).min()
    daily['max5'] = daily['es_rth_close'].shift(1).rolling(5, min_periods=5).max()
    daily['min5'] = daily['es_rth_close'].shift(1).rolling(5, min_periods=5).min()

    # T3 (20d)
    t3_hi = daily['es_rth_close'] > daily['max20']
    t3_lo = daily['es_rth_close'] < daily['min20']
    daily['t3_side'] = np.where(t3_hi, 1, np.where(t3_lo, -1, 0))
    daily['t3_nc'] = np.where(
        (daily.t3_side == 1) & (daily.vix_chg5 >= 0), 1,
        np.where((daily.t3_side == -1) & (daily.vix_chg5 <= 0), 1, np.where((daily.t3_side != 0) & daily.vix_chg5.notna(), 0, -1)),
    )

    # T3_5D (5d)
    t3_5_hi = daily['es_rth_close'] > daily['max5']
    t3_5_lo = daily['es_rth_close'] < daily['min5']
    daily['t3_5d_side'] = np.where(t3_5_hi, 1, np.where(t3_5_lo, -1, 0))
    daily['t3_5d_nc'] = np.where(
        (daily.t3_5d_side == 1) & (daily.vix_chg5 >= 0), 1,
        np.where((daily.t3_5d_side == -1) & (daily.vix_chg5 <= 0), 1, np.where((daily.t3_5d_side != 0) & daily.vix_chg5.notna(), 0, -1)),
    )

    # T5_VIX9D & T5_0DTE
    near_hi = (daily.es_rth_close - daily.max20).abs() <= 0.25 * daily.adr20
    near_lo = (daily.es_rth_close - daily.min20).abs() <= 0.25 * daily.adr20
    daily['t5_9d_hi_valid'] = near_hi & daily.vix9d_vix.notna() & daily.vix9d_p67.notna()
    daily['t5_9d_hi_nc'] = (daily.vix9d_vix >= daily.vix9d_p67).astype(int)
    daily['t5_9d_lo_valid'] = near_lo & (~near_hi) & daily.vix9d_vix.notna() & daily.vix9d_p33.notna()
    daily['t5_9d_lo_nc'] = (daily.vix9d_vix <= daily.vix9d_p33).astype(int)

    daily['t5_1d_hi_valid'] = near_hi & daily.vix1d_vix.notna() & daily.vix1d_p67.notna()
    daily['t5_1d_hi_nc'] = (daily.vix1d_vix >= daily.vix1d_p67).astype(int)
    daily['t5_1d_lo_valid'] = near_lo & (~near_hi) & daily.vix1d_vix.notna() & daily.vix1d_p33.notna()
    daily['t5_1d_lo_nc'] = (daily.vix1d_vix <= daily.vix1d_p33).astype(int)
    daily['t5_1d_lo_cap'] = (daily.vix1d_vix >= daily.vix1d_p67).astype(int)

    # T4 descriptive: curve inversion start (>=20 sessions >=0 -> <0) & end (>=5 sessions <0 -> >=0)
    sl = daily['slope_1559'].to_numpy(float)
    t4_start = np.zeros(len(daily), dtype=bool)
    t4_end = np.zeros(len(daily), dtype=bool)
    consec_pos, consec_neg = 0, 0
    for i in range(len(sl)):
        if not np.isfinite(sl[i]):
            continue
        if sl[i] < 0:
            if consec_pos >= 20:
                t4_start[i] = True
            consec_neg += 1
            consec_pos = 0
        else:
            if consec_neg >= 5:
                t4_end[i] = True
            consec_pos += 1
            consec_neg = 0
    daily['t4_start'] = t4_start
    daily['t4_end'] = t4_end
    return daily


def summarize_short_counts(df, start_date, end_date, z_thresh=0.25, excl_news=True):
    """Outcome-free swing & T1/T2 counts for a window (broken down by session and year)."""
    w = df[(df.td_str >= start_date) & (df.td_str <= end_date)]
    rows = []
    for sess in ('RTH', 'GLX'):
        ws = w[w.sess == sess]
        sw = ws[ws.swing_s4 != 0]
        if excl_news:
            sw = sw[~sw.near_news_60m]
        sig = sw.swing_s4.to_numpy()
        dv1 = sw.dvx_front_60.to_numpy()
        z1 = sw.z_dvx1.to_numpy()
        dsl = sw.dvx_slope_60.to_numpy()
        p20 = sw.sl_p20.to_numpy()
        p80 = sw.sl_p80.to_numpy()
        etm = sw.etmin.to_numpy()

        # T1 primary: strict != 0 and |z_dvx1| > z_thresh
        m_t1_z0 = np.isfinite(dv1) & (dv1 != 0)
        m_t1 = m_t1_z0 & np.isfinite(z1) & (np.abs(z1) > z_thresh)
        t1_nc = int((((sig[m_t1] * dv1[m_t1]) > 0)).sum())
        t1_c = int(m_t1.sum()) - t1_nc
        t1_nc_z0 = int((((sig[m_t1_z0] * dv1[m_t1_z0]) > 0)).sum())
        t1_c_z0 = int(m_t1_z0.sum()) - t1_nc_z0

        # T2
        m_t2 = np.isfinite(dsl) & np.isfinite(p20) & np.isfinite(p80)
        t2_nc = int((((sig[m_t2] == 1) & (dsl[m_t2] <= p20[m_t2])) | ((sig[m_t2] == -1) & (dsl[m_t2] >= p80[m_t2]))).sum())
        t2_c = int(m_t2.sum()) - t2_nc

        # Horizon-eligible counts (RTH 60m: etmin <= 899; RTH rest: etmin <= 929)
        if sess == 'RTH':
            m60 = etm <= 899
            mrest = etm <= 929
            t1_60_nc = int((m_t1 & m60 & ((sig * dv1) > 0)).sum())
            t1_60_c = int((m_t1 & m60).sum()) - t1_60_nc
            t1_rest_nc = int((m_t1 & mrest & ((sig * dv1) > 0)).sum())
            t1_rest_c = int((m_t1 & mrest).sum()) - t1_rest_nc
            t2_60_nc = int((m_t2 & m60 & (((sig == 1) & (dsl <= p20)) | ((sig == -1) & (dsl >= p80)))).sum())
            t2_60_c = int((m_t2 & m60).sum()) - t2_60_nc
        else:
            t1_60_nc, t1_60_c = t1_nc, t1_c
            t1_rest_nc, t1_rest_c = t1_nc, t1_c
            t2_60_nc, t2_60_c = t2_nc, t2_c

        by_year = {}
        yrs = sw.td_str.str.slice(0, 4).to_numpy()
        for yr in sorted(np.unique(yrs)):
            my = yrs == yr
            by_year[yr] = {
                'swings': int(my.sum()),
                't1_nc': int((my & m_t1 & ((sig * dv1) > 0)).sum()),
                't1_c': int((my & m_t1 & ((sig * dv1) < 0)).sum()),
                't2_nc': int((my & m_t2 & (((sig == 1) & (dsl <= p20)) | ((sig == -1) & (dsl >= p80)))).sum()),
                't2_c': int((my & m_t2).sum()) - int((my & m_t2 & (((sig == 1) & (dsl <= p20)) | ((sig == -1) & (dsl >= p80)))).sum()),
            }

        rows.append({
            'sess': sess,
            'n_sessions': int(ws.td_str.nunique()),
            'swings': int(len(sw)),
            't1_nc_z25': t1_nc, 't1_c_z25': t1_c,
            't1_nc_z0': t1_nc_z0, 't1_c_z0': t1_c_z0,
            't1_60m_nc': t1_60_nc, 't1_60m_c': t1_60_c,
            't1_rest_nc': t1_rest_nc, 't1_rest_c': t1_rest_c,
            't2_nc': t2_nc, 't2_c': t2_c,
            't2_60m_nc': t2_60_nc, 't2_60m_c': t2_60_c,
            'by_year': by_year,
        })
    return rows


def summarize_daily_counts(daily, start_date, end_date):
    """Outcome-free daily tell counts for a window."""
    w = daily.loc[start_date:end_date]
    t3 = w[w.t3_nc >= 0]
    t35 = w[w.t3_5d_nc >= 0]
    t9h = w[w.t5_9d_hi_valid]
    t9l = w[w.t5_9d_lo_valid]
    t1h = w[w.t5_1d_hi_valid]
    t1l = w[w.t5_1d_lo_valid]
    return {
        'n_sessions': int(len(w)),
        'T3': {'tot': int(len(t3)), 'nc': int((t3.t3_nc == 1).sum()), 'c': int((t3.t3_nc == 0).sum())},
        'T3_5D': {'tot': int(len(t35)), 'nc': int((t35.t3_5d_nc == 1).sum()), 'c': int((t35.t3_5d_nc == 0).sum())},
        'T5_VIX9D_hi': {'tot': int(len(t9h)), 'nc': int(t9h.t5_9d_hi_nc.sum()), 'c': int(len(t9h) - t9h.t5_9d_hi_nc.sum())},
        'T5_VIX9D_lo': {'tot': int(len(t9l)), 'nc': int(t9l.t5_9d_lo_nc.sum()), 'c': int(len(t9l) - t9l.t5_9d_lo_nc.sum())},
        'T5_0DTE_hi': {'tot': int(len(t1h)), 'nc': int(t1h.t5_1d_hi_nc.sum()), 'c': int(len(t1h) - t1h.t5_1d_hi_nc.sum())},
        'T5_0DTE_lo': {'tot': int(len(t1l)), 'nc': int(t1l.t5_1d_lo_nc.sum()), 'c': int(len(t1l) - t1l.t5_1d_lo_nc.sum()),
                       'lo_cap': int(t1l.t5_1d_lo_cap.sum())},
        'T4_start': int(w.t4_start.sum()),
        'T4_end': int(w.t4_end.sum()),
    }


def main():
    ap = argparse.ArgumentParser(description='Outcome-free VIX tide-shift event counts (--dry only)')
    ap.add_argument('--dry', action='store_true', required=True, help='Counts-only dry run (zero outcomes)')
    a = ap.parse_args()
    if not a.dry:
        raise RuntimeError('events.py only supports --dry')

    df = build_short_features()
    daily = build_daily_tells(df)

    print('=== VIX TIDE-SHIFT EVENT COUNTS (OUTCOME-FREE --dry) ===')
    for label, a0, b0 in [
        ('Screen (P)', SCREEN_START, SCREEN_END),
        ('Confirm (P)', CONFIRM_START, CONFIRM_END),
    ]:
        print(f'\n[{label}: {a0}..{b0}]')
        for r in summarize_short_counts(df, a0, b0, z_thresh=0.25, excl_news=True):
            print(
                f"  {r['sess']}: swings={r['swings']} | "
                f"T1(|z|>0.25) NC={r['t1_nc_z25']} C={r['t1_c_z25']} | "
                f"T1(|z|>0) NC={r['t1_nc_z0']} C={r['t1_c_z0']} | "
                f"T1_60m(|z|>0.25) NC={r['t1_60m_nc']} C={r['t1_60m_c']} | "
                f"T2 NC={r['t2_nc']} C={r['t2_c']} | T2_60m NC={r['t2_60m_nc']} C={r['t2_60m_c']}"
            )
            for yr, yd in r['by_year'].items():
                print(f"    {yr}: swings={yd['swings']} T1_NC={yd['t1_nc']} T1_C={yd['t1_c']} T2_NC={yd['t2_nc']} T2_C={yd['t2_c']}")
        dc = summarize_daily_counts(daily, a0, b0)
        print(f"  Daily (N_sess={dc['n_sessions']}): T3={dc['T3']} | T3_5D={dc['T3_5D']} | "
              f"T5_VIX9D_hi={dc['T5_VIX9D_hi']} | T5_VIX9D_lo(desc)={dc['T5_VIX9D_lo']} | "
              f"T4_start={dc['T4_start']} T4_end={dc['T4_end']}")

    for label, a0, b0 in [
        ('T5 Screen', T5_SCREEN_START, T5_SCREEN_END),
        ('T5 Confirm', T5_CONFIRM_START, T5_CONFIRM_END),
    ]:
        dc = summarize_daily_counts(daily, a0, b0)
        print(f"\n[{label}: {a0}..{b0}] N_sess={dc['n_sessions']} | T5_0DTE_hi={dc['T5_0DTE_hi']} | T5_0DTE_lo(desc)={dc['T5_0DTE_lo']}")


if __name__ == '__main__':
    main()
