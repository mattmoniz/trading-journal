#!/usr/bin/env python3
"""J136: VX 500V Extreme (ROC10 band break + bar-duration extreme) as NQ Trigger (T2) & B0 Exit (T1).

Prereg: docs/VX_500V_EXTREME_PREREG_20261127.md (including Amendment 1).
Family: vx_500v_extreme_20261127 | Register row 205.
Explore window: 2026-06-15..2026-11-26 (sealed 2025-05-17..2026-06-14 never read; >=2026-11-27 excluded).
"""
import argparse
import datetime as dt
import heapq
import json
import math
import os
import sys
from collections import defaultdict
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import psycopg2

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MAIN_ROOT = '/home/mmoniz/trading-journal'
DATA_ROOT = ROOT if os.path.exists(os.path.join(ROOT, 'scratch', 'fire_sim', 'fires.parquet')) else MAIN_ROOT

for _p in (HERE, os.path.join(ROOT, 'scripts', 'amt_tell_live'), os.path.join(ROOT, 'scripts', 'fire_sim'), os.path.join(ROOT, 'scripts', 'msm')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import barbuilder as BB  # noqa: E402
import vx_flow_lead_explore as vxbase  # noqa: E402

ET = ZoneInfo('America/New_York')
NS_PER_MIN = 60_000_000_000
WINDOW_START = '2026-06-15'
WINDOW_END = '2026-11-26'
B0_START = '2026-07-09'
B0_END = '2026-11-25'
COST_RT_SLIP = 4.0      # $2/pt MNQ, $2 RT + 1 pt slippage
DOLLARS_PER_PT = 2.0
COOLDOWN_MIN = 30
N_BOOT = 2000
N_PLACEBO_SEEDS = 200
SEED = 20261127
HOLIDAY_EARLY_CLOSES = {dt.date(2026, 6, 19), dt.date(2026, 7, 3), dt.date(2026, 9, 7), dt.date(2026, 11, 26)}


def _json_safe(obj):
    if isinstance(obj, dict):
        return {str(k): _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_json_safe(v) for v in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating, float)):
        v = float(obj)
        return None if not math.isfinite(v) else round(v, 4)
    if isinstance(obj, (np.bool_, bool)):
        return bool(obj)
    if pd.isna(obj):
        return None
    return obj


def scid_us_to_et(t_us):
    """Vectorized Sierra .scid int64 microseconds (since 1899-12-30 UTC) -> naive ET DatetimeIndex."""
    return (
        pd.to_datetime(t_us, unit='us', origin=pd.Timestamp('1899-12-30'))
        .tz_localize('UTC')
        .tz_convert(ET)
        .tz_localize(None)
    )


def trade_date_of_et(ts_et):
    """CME/CFE trade date for naive ET datetime: >=18:00 belongs to next calendar day; Fri>=17:00/Sat/Sun<18:00 -> None."""
    wd = ts_et.weekday()
    hm = ts_et.hour * 60 + ts_et.minute
    if wd == 5:
        return None
    if wd == 6 and hm < 1080:
        return None
    if wd == 4 and hm >= 1020:
        return None
    if 1020 <= hm < 1080:
        return None
    if hm >= 1080:
        return (ts_et + dt.timedelta(days=1)).date()
    return ts_et.date()


def track_of_sec(sec):
    """Classify bar end_sec (since 18:00 open) into GLX (18:00-09:30), RTH (09:30-16:00), or None (>=16:00)."""
    if 0 <= sec < 55800:
        return 'GLX'
    if 55800 <= sec < 79200:
        return 'RTH'
    return None


def sec_to_et_ts(dd, sec):
    """Convert (trade_date dd, seconds since 18:00 ET open) -> naive ET pd.Timestamp."""
    open_et = pd.Timestamp(dt.datetime.combine(dd - dt.timedelta(days=1), dt.time(18, 0)))
    return open_et + pd.Timedelta(seconds=float(sec))


def build_vx_500v_bars(overflow='split', start_date=WINDOW_START, end_date=WINDOW_END, chain=vxbase.CHAIN):
    """Stream VX .scid files in chunks using vx_front_schedule(confirm_days=2) and SessionBars(overflow, vb=500)."""
    _, rolls, readable_rolls = vxbase.vx_front_schedule(confirm_days=2, chain=chain)
    # Build contract intervals [(start_ts_et, end_ts_et, sym)]
    intervals = []
    cur_start = pd.Timestamp('2000-01-01')
    cur_idx = 0
    for ts, ni in rolls + [(pd.Timestamp('2100-01-01'), None)]:
        intervals.append((cur_start, ts, chain[cur_idx]))
        cur_start = ts
        if ni is not None:
            cur_idx = ni

    lo_date = dt.date.fromisoformat(start_date)
    hi_date = dt.date.fromisoformat(end_date)

    # Group intervals by sym so each .scid is streamed once in chunks
    sym_windows = defaultdict(list)
    for s_ts, e_ts, sym in intervals:
        sym_windows[sym].append((s_ts, e_ts))

    # Collect per-session bars in chronological order
    # Because front contract intervals are disjoint and ordered, we iterate intervals in order
    all_rows = []
    for s_ts, e_ts, sym in intervals:
        path = f'{vxbase.DATA}/{sym}_FUT_CFE.scid'
        if not os.path.exists(path):
            continue
        cur_dd = None
        sb = None
        prev_t_us = -1
        last_sec = -1.0

        def _flush_session(dd, builder):
            if dd is None or builder is None:
                return
            if not (lo_date <= dd <= hi_date):
                return
            for b_idx, (b, comp) in enumerate(builder.all_bars()):
                if not comp:
                    continue
                trk = track_of_sec(b['end'])
                if trk is None:
                    continue
                dur = max(0.0, float(b['end']) - float(b['start']))
                all_rows.append({
                    'dd': dd,
                    'sym': sym,
                    'bar_idx': b_idx,
                    'track': trk,
                    'start_sec': float(b['start']),
                    'end_sec': float(b['end']),
                    'start_ts': sec_to_et_ts(dd, b['start']),
                    'end_ts': sec_to_et_ts(dd, b['end']),
                    'o': float(b['o']),
                    'h': float(b['h']),
                    'l': float(b['l']),
                    'c': float(b['c']),
                    'v': int(b['v']),
                    'bid': float(b['bid']),
                    'ask': float(b['ask']),
                    'n_ticks': int(b['n']),
                    'dur': dur,
                })

        for chunk in vxbase.iter_scid_chunks(path):
            if len(chunk) == 0:
                continue
            ets = scid_us_to_et(chunk['t'])
            # Quick bound check on chunk
            if ets[-1] < s_ts or ets[0] >= e_ts:
                continue
            mask = (ets >= s_ts) & (ets < e_ts)
            if not mask.any():
                continue
            sub = chunk[mask]
            sub_ets = ets[mask]
            t_arr = sub['t']
            c_arr = sub['c']
            v_arr = sub['v']
            bv_arr = sub['bv']
            av_arr = sub['av']

            for i in range(len(sub)):
                t_us = int(t_arr[i])
                ts_et = sub_ets[i].to_pydatetime()
                # Clamp non-monotonic timestamps (Amendment 1 point 6)
                if t_us < prev_t_us:
                    t_us = prev_t_us
                    ts_et = scid_us_to_et(np.array([t_us], dtype=np.int64))[0].to_pydatetime()
                prev_t_us = t_us

                dd = trade_date_of_et(ts_et)
                if dd is None or dd < lo_date or dd > hi_date:
                    continue
                sec = BB.session_sec(ts_et, dd)
                if sec is None:
                    continue
                if dd != cur_dd:
                    _flush_session(cur_dd, sb)
                    cur_dd = dd
                    sb = BB.SessionBars(overflow=overflow, vb=500)
                    last_sec = -1.0
                if sec < last_sec:
                    sec = last_sec
                last_sec = sec
                bv = int(bv_arr[i])
                av = int(av_arr[i])
                agg = 'SELL' if (bv > 0 and av == 0) else ('BUY' if (av > 0 and bv == 0) else '')
                sb.feed(sec, float(c_arr[i]), int(v_arr[i]), agg)

        _flush_session(cur_dd, sb)

    df = pd.DataFrame(all_rows)
    if len(df) > 0:
        df = df.sort_values(['end_ts', 'bar_idx']).reset_index(drop=True)
    return df, readable_rolls


def compute_track_indicators(bars_df, band_mode='TRACK_50', dur_floor_mode='causal_p01', min_periods=50):
    """Compute ROC10 Bollinger (EMA50 +- 1.5*SD50) and log(dur) 50-bar band per track (or continuous).

    All computations are strictly causal. ROC10 is gap-masked across session resets and contract rolls.
    """
    df = bars_df.copy()
    n = len(df)
    df['roc10'] = np.nan
    df['roc_ema50'] = np.nan
    df['roc_sd50'] = np.nan
    df['z_roc'] = np.nan
    df['dur_floor'] = np.nan
    df['ldur'] = np.nan
    df['ldur_mu50'] = np.nan
    df['ldur_sd50'] = np.nan
    df['z_ldur'] = np.nan

    if n == 0:
        return df

    groups = df.groupby('track').groups if band_mode == 'TRACK_50' else {'ALL': df.index}
    for _, idx_list in groups.items():
        idxs = np.asarray(list(idx_list), dtype=int)
        sub = df.loc[idxs]
        # ROC10 gap-masked across session resets / contract rolls
        c_vals = sub['c'].values
        dd_vals = sub['dd'].values
        sym_vals = sub['sym'].values
        roc = np.full(len(idxs), np.nan, dtype=float)
        for k in range(10, len(idxs)):
            if dd_vals[k] == dd_vals[k - 10] and sym_vals[k] == sym_vals[k - 10]:
                roc[k] = c_vals[k] - c_vals[k - 10]

        # EMA50 + population SD50 over valid roc10 values in this track
        alpha = 2.0 / (min_periods + 1.0)
        valid_roc = []
        ema = None
        roc_ema_arr = np.full(len(idxs), np.nan, dtype=float)
        roc_sd_arr = np.full(len(idxs), np.nan, dtype=float)
        z_roc_arr = np.full(len(idxs), np.nan, dtype=float)
        for k in range(len(idxs)):
            v = roc[k]
            if not math.isfinite(v):
                continue
            valid_roc.append(v)
            ema = v if ema is None else (alpha * v + (1.0 - alpha) * ema)
            if len(valid_roc) >= min_periods:
                win50 = valid_roc[-min_periods:]
                sd50 = float(np.std(win50, ddof=0))
                roc_ema_arr[k] = ema
                roc_sd_arr[k] = sd50
                if sd50 > 0:
                    z_roc_arr[k] = (v - ema) / sd50

        # Causal duration floor: trailing 20 prior sessions' P01 of positive durations in this track
        dur_vals = sub['dur'].values
        prior_pos_by_dd = defaultdict(list)
        seen_dds = []
        cur_dd = None
        cur_floor = 0.05 if dur_floor_mode == 'causal_p01' else 1.0
        floor_arr = np.empty(len(idxs), dtype=float)
        ldur_arr = np.empty(len(idxs), dtype=float)
        for k in range(len(idxs)):
            d = dd_vals[k]
            if d != cur_dd:
                if cur_dd is not None:
                    seen_dds.append(cur_dd)
                cur_dd = d
                if dur_floor_mode == 'causal_p01':
                    prev_dds = seen_dds[-20:]
                    pool = [x for pd_ in prev_dds for x in prior_pos_by_dd[pd_]]
                    cur_floor = float(np.quantile(pool, 0.01)) if len(pool) >= 20 else 0.05
                else:
                    cur_floor = 1.0
            floor_arr[k] = cur_floor
            dv = dur_vals[k]
            if dv > 0:
                prior_pos_by_dd[d].append(dv)
            ldur_arr[k] = math.log(max(dv, cur_floor))

        ldur_mu_arr = np.full(len(idxs), np.nan, dtype=float)
        ldur_sd_arr = np.full(len(idxs), np.nan, dtype=float)
        z_ldur_arr = np.full(len(idxs), np.nan, dtype=float)
        for k in range(min_periods - 1, len(idxs)):
            win50 = ldur_arr[k - min_periods + 1:k + 1]
            mu50 = float(np.mean(win50))
            sd50 = float(np.std(win50, ddof=0))
            ldur_mu_arr[k] = mu50
            ldur_sd_arr[k] = sd50
            if sd50 > 0:
                z_ldur_arr[k] = (ldur_arr[k] - mu50) / sd50

        df.loc[idxs, 'roc10'] = roc
        df.loc[idxs, 'roc_ema50'] = roc_ema_arr
        df.loc[idxs, 'roc_sd50'] = roc_sd_arr
        df.loc[idxs, 'z_roc'] = z_roc_arr
        df.loc[idxs, 'dur_floor'] = floor_arr
        df.loc[idxs, 'ldur'] = ldur_arr
        df.loc[idxs, 'ldur_mu50'] = ldur_mu_arr
        df.loc[idxs, 'ldur_sd50'] = ldur_sd_arr
        df.loc[idxs, 'z_ldur'] = z_ldur_arr

    return df


def extract_events(df, cooldown_min=COOLDOWN_MIN):
    """Extract onset + cooldown events for CONJ, ROC_ONLY_NO_DUR, and DUR_ONLY (disjoint)."""
    df = df.copy()
    zr = df['z_roc'].values
    zl = df['z_ldur'].values
    valid = np.isfinite(zr) & np.isfinite(zl)

    roc_dn = valid & (zr < -1.5)
    roc_up = valid & (zr > 1.5)
    dur_fast = valid & (zl < -1.5)
    dur_slow = valid & (zl > 1.5)
    dur_ext = dur_fast | dur_slow

    df['is_conj_dn'] = roc_dn & dur_ext
    df['is_conj_up'] = roc_up & dur_ext
    df['is_roc_only_dn'] = roc_dn & (~dur_ext)
    df['is_roc_only_up'] = roc_up & (~dur_ext)
    df['is_dur_only'] = valid & (~roc_dn) & (~roc_up) & dur_ext
    df['dur_side'] = np.where(dur_fast, 'FAST', np.where(dur_slow, 'SLOW', 'NONE'))

    events = []
    specs = [
        ('CONJ', 'DOWN', 'is_conj_dn'),
        ('CONJ', 'UP', 'is_conj_up'),
        ('ROC_ONLY_NO_DUR', 'DOWN', 'is_roc_only_dn'),
        ('ROC_ONLY_NO_DUR', 'UP', 'is_roc_only_up'),
        ('DUR_ONLY', 'NONE', 'is_dur_only'),
    ]
    for rule, dirn, col in specs:
        flags = df[col].values
        dds = df['dd'].values
        trks = df['track'].values
        ts_arr = df['end_ts'].values
        prev_on = False
        prev_key = None
        last_ev_ts = {}
        for i in range(len(df)):
            key = (trks[i], dds[i])
            if key != prev_key:
                prev_on = False
                prev_key = key
            cur_on = bool(flags[i])
            if cur_on and not prev_on:
                t_cur = pd.Timestamp(ts_arr[i])
                last_t = last_ev_ts.get(key)
                if last_t is None or (t_cur - last_t) >= pd.Timedelta(minutes=cooldown_min):
                    last_ev_ts[key] = t_cur
                    row = df.iloc[i].to_dict()
                    row['rule'] = rule
                    row['direction'] = dirn
                    events.append(row)
            prev_on = cur_on

    ev_df = pd.DataFrame(events)
    if len(ev_df) > 0:
        ev_df = ev_df.sort_values(['end_ts', 'rule', 'direction']).reset_index(drop=True)
    return df, ev_df


def build_nq_500v_bars(dates, overflow='split'):
    """Build NQ 500V bars from scratch/msm/ticks/NQ using SessionBars(overflow, vb=500)."""
    import store
    if not os.path.exists(store.TICKS) and os.path.exists(os.path.join(DATA_ROOT, 'scratch', 'msm', 'ticks')):
        store.TICKS = os.path.join(DATA_ROOT, 'scratch', 'msm', 'ticks')

    rows = []
    for d in sorted(dates):
        d_str = str(d)
        s = store.load_session(d_str, 'NQ')
        if s is None or len(s) == 0:
            continue
        sb = BB.SessionBars(overflow=overflow, vb=500)
        sec_arr = s['sec'].values
        px_arr = s['price'].values
        sz_arr = s['size'].values
        # Determine aggressor column if present
        if 'aggressor' in s.columns:
            agg_arr = s['aggressor'].values
        elif 'side' in s.columns:
            agg_arr = s['side'].values
        else:
            agg_arr = [''] * len(s)
        for i in range(len(s)):
            sb.feed(float(sec_arr[i]), float(px_arr[i]), int(sz_arr[i]), agg_arr[i])
        for b, comp in sb.all_bars():
            if not comp:
                continue
            trk = track_of_sec(b['end'])
            if trk is None:
                continue
            rows.append({
                'dd': d,
                'track': trk,
                'o': float(b['o']),
                'h': float(b['h']),
                'l': float(b['l']),
                'c': float(b['c']),
                'dur': max(0.0, float(b['end']) - float(b['start'])),
            })
    return pd.DataFrame(rows)


def directness_stats(bars_df):
    """Per-500V-bar efficiency |c-o|/(h-l) and close-near-extreme share (top/bottom 25% of bar range)."""
    if len(bars_df) == 0:
        return {'n': 0}
    rng = (bars_df['h'] - bars_df['l']).values
    pos = rng > 0
    eff = np.where(pos, np.abs(bars_df['c'].values - bars_df['o'].values) / np.where(pos, rng, 1.0), np.nan)
    cloc = np.where(pos, (bars_df['c'].values - bars_df['l'].values) / np.where(pos, rng, 1.0), np.nan)
    near_ext = np.where(pos, (cloc <= 0.25) | (cloc >= 0.75), np.nan)
    return {
        'n': int(len(bars_df)),
        'n_pos_range': int(pos.sum()),
        'eff_mean': float(np.nanmean(eff)) if pos.any() else None,
        'eff_median': float(np.nanmedian(eff)) if pos.any() else None,
        'near_extreme_share': float(np.nanmean(near_ext)) if pos.any() else None,
    }


def ratio_plumbing_check(bars_df, ev_df):
    """Outcome-blind Ratio check on 2026-11-20..26 VX depth parquets (Amendment 1 point 7)."""
    import glob
    book_dir = os.path.join(DATA_ROOT, 'scratch', 'vx_book')
    pfiles = sorted(glob.glob(os.path.join(book_dir, 'VX*_FUT_CFE.2026-11-2*.parquet')))
    if not pfiles:
        return {'error': 'no vx_book parquets found'}
    depths = pd.concat([pd.read_parquet(p) for p in pfiles], ignore_index=True)
    depths['minute'] = pd.to_datetime(depths['minute']).astype('datetime64[ns]')
    depths = depths.sort_values('minute').drop_duplicates('minute', keep='last').reset_index(drop=True)

    sub = bars_df[bars_df['end_ts'] >= pd.Timestamp('2026-11-20')].copy()
    if len(sub) == 0:
        return {'error': 'no VX 500V bars >= 2026-11-20'}

    # True range on 500V bars
    sub['prev_c'] = sub['c'].shift(1)
    sub['tr'] = np.maximum(sub['h'] - sub['l'], np.maximum((sub['h'] - sub['prev_c']).abs(), (sub['l'] - sub['prev_c']).abs()))
    sub['bar_end_min'] = sub['end_ts'].dt.floor('min').astype('datetime64[ns]')

    merged = pd.merge_asof(
        sub.sort_values('bar_end_min'),
        depths[['minute', 'bid10', 'ask10', 'bid2pt', 'ask2pt']].sort_values('minute'),
        left_on='bar_end_min',
        right_on='minute',
        direction='backward',
        tolerance=pd.Timedelta(minutes=5),
    )
    valid_align = merged['minute'].notna()
    merged['depth10'] = merged['bid10'] + merged['ask10']
    merged['depth2pt'] = merged['bid2pt'] + merged['ask2pt']

    # Ratio = EMA10(TR) / EMA10(bid+ask)
    for col, dcol in [('ratio_10', 'depth10'), ('ratio_2pt', 'depth2pt')]:
        ema_tr = merged['tr'].ewm(span=10, adjust=False).mean()
        ema_d = merged[dcol].ewm(span=10, adjust=False).mean()
        r = ema_tr / ema_d.replace(0, np.nan)
        mu50 = r.rolling(50).mean()
        sd50 = r.rolling(50).std(ddof=0)
        merged[col] = r
        merged[f'{col}_above_band'] = r > (mu50 + 1.5 * sd50)

    ev_sub = ev_df[(ev_df['rule'] == 'CONJ') & (ev_df['end_ts'] >= pd.Timestamp('2026-11-20'))]
    conj_ts = set(ev_sub['end_ts'])
    ev_m = merged[merged['end_ts'].isin(conj_ts)]

    return {
        'bars_total': int(len(merged)),
        'bars_aligned_5m': int(valid_align.sum()),
        'align_rate': round(float(valid_align.mean()), 4),
        'med_depth10': float(merged['depth10'].median()) if valid_align.any() else None,
        'med_depth2pt': float(merged['depth2pt'].median()) if valid_align.any() else None,
        'corr_ratio10_vs_2pt': round(float(merged['ratio_10'].corr(merged['ratio_2pt'])), 4) if valid_align.any() else None,
        'conj_events_in_depth_window': int(len(ev_m)),
        'conj_above_ratio10_band': int(ev_m['ratio_10_above_band'].sum()) if len(ev_m) else 0,
        'conj_above_ratio2pt_band': int(ev_m['ratio_2pt_above_band'].sum()) if len(ev_m) else 0,
    }


def _env():
    e = {}
    env_path = os.path.join(ROOT, '.env')
    if not os.path.exists(env_path):
        env_path = os.path.join(MAIN_ROOT, '.env')
    with open(env_path) as f:
        for line in f:
            if '=' in line and not line.startswith('#'):
                k, v = line.strip().split('=', 1)
                e[k] = v.strip('"')
    return e


def load_nq_1m_bars(lo='2026-05-15', hi='2026-11-27'):
    """Load NQ 1-min OHLC from price_bars_primary. Never reads sealed outcomes (lo>=2026-06-15 for outcomes; warm-up only if needed)."""
    e = _env()
    conn = psycopg2.connect(host=e.get('DB_HOST', 'localhost'), port=int(e.get('DB_PORT', 5432)), dbname=e['DB_NAME'], user=e['DB_USER'], password=e['DB_PASSWORD'])
    try:
        df = pd.read_sql(
            "SELECT ts, contract, open::float AS open, high::float AS high, low::float AS low, close::float AS close "
            "FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= %s AND ts < %s ORDER BY ts",
            conn,
            params=(lo, hi),
        )
    finally:
        conn.close()
    df['ts'] = pd.to_datetime(df['ts'])
    return df


def load_prior_vix_tercile():
    e = _env()
    conn = psycopg2.connect(host=e.get('DB_HOST', 'localhost'), port=int(e.get('DB_PORT', 5432)), dbname=e['DB_NAME'], user=e['DB_USER'], password=e['DB_PASSWORD'])
    try:
        v = pd.read_sql("SELECT trade_date::date AS d, close::float AS c FROM iv_daily_history WHERE symbol='VIX' AND trade_date >= '2026-01-01' AND trade_date < '2026-11-27' ORDER BY 1", conn)
    finally:
        conn.close()
    v['d'] = pd.to_datetime(v['d']).dt.date

    def f(day):
        s = v[v.d < day].c.values
        if len(s) < 21:
            return None
        p = (s[:-1] < s[-1]).mean()
        return 'H' if p >= 2 / 3 else ('L' if p < 1 / 3 else 'M')

    return f


def build_nq_minute_panel(nq_df):
    """Build fast lookup arrays over 1-min grid [2026-06-15..2026-11-27) for causal T2 evaluation."""
    full = pd.date_range(WINDOW_START, '2026-11-27', freq='min', inclusive='left')
    N = nq_df.set_index('ts').reindex(full)
    o = N['open'].values.astype(float)
    h = N['high'].values.astype(float)
    l = N['low'].values.astype(float)
    c = N['close'].values.astype(float)
    con = N['contract'].values
    # Precompute causal trailing 30m range and move ending at minute i-1 (i.e. bar i-1 completed before minute i)
    s_h = pd.Series(h)
    s_l = pd.Series(l)
    rng30 = (s_h.rolling(30).max() - s_l.rolling(30).min()).values
    return {'full': full, 'pos': {t: i for i, t in enumerate(full)}, 'o': o, 'h': h, 'l': l, 'c': c, 'con': con, 'rng30': rng30}


def eval_nq_t2_at_time(panel, t_sig, lag_min, direction, horizons=(30, 60)):
    """Strictly causal NQ forward return from next 1-min bar open after t_dec (cv-118, cv-030)."""
    buf_sec = 15 if lag_min == 0 else 0
    t_dec = pd.Timestamp(t_sig) + pd.Timedelta(minutes=lag_min, seconds=buf_sec)
    entry_ts = t_dec.floor('min') + pd.Timedelta(minutes=1)
    pos = panel['pos']
    if entry_ts not in pos:
        return None
    ei = pos[entry_ts]
    if ei < 31 or ei + max(horizons) >= len(panel['full']):
        return None

    # Causal NQ features strictly < entry_ts (bars <= entry_ts - 1m, i.e. index <= ei - 1)
    pre_end = ei - 1
    pre_start = ei - 31
    if not (math.isfinite(panel['c'][pre_end]) and math.isfinite(panel['c'][pre_start]) and math.isfinite(panel['rng30'][pre_end])):
        return None
    if panel['con'][pre_start] != panel['con'][pre_end]:
        return None
    nq_pre30 = float(panel['c'][pre_end] - panel['c'][pre_start])
    nq_rng30 = float(panel['rng30'][pre_end])

    entry_px = float(panel['o'][ei])
    if not math.isfinite(entry_px):
        return None

    # Track of entry_ts
    dd = trade_date_of_et(entry_ts.to_pydatetime())
    if dd is None:
        return None
    trk = track_of_sec(BB.session_sec(entry_ts.to_pydatetime(), dd))
    if trk is None:
        return None

    # Reversal direction: EVENT_DOWN -> NQ short (-1), EVENT_UP -> NQ long (+1)
    rev_sign = -1.0 if direction == 'DOWN' else 1.0
    out = {
        'entry_ts': entry_ts,
        'dd': dd,
        'track': trk,
        'hour': int(entry_ts.hour),
        'nq_pre30': nq_pre30,
        'nq_rng30': nq_rng30,
    }
    for hz in horizons:
        xi = ei + hz - 1
        exit_ts = panel['full'][xi]
        dd_x = trade_date_of_et(exit_ts.to_pydatetime())
        trk_x = track_of_sec(BB.session_sec(exit_ts.to_pydatetime(), dd_x)) if dd_x is not None else None
        if dd_x != dd or trk_x != trk or panel['con'][xi] != panel['con'][pre_start] or not math.isfinite(panel['c'][xi]):
            out[f'net_{hz}'] = np.nan
            out[f'raw_pts_{hz}'] = np.nan
        else:
            raw_pts = rev_sign * (float(panel['c'][xi]) - entry_px)
            out[f'raw_pts_{hz}'] = raw_pts
            out[f'net_{hz}'] = raw_pts * DOLLARS_PER_PT - COST_RT_SLIP
    return out


def day_block_boot_mean(vals, days, n_boot=N_BOOT, seed=SEED):
    vals = np.asarray(vals, dtype=float)
    days = np.asarray(days)
    m = np.isfinite(vals)
    vals, days = vals[m], days[m]
    if len(vals) == 0:
        return {'n': 0}
    df = pd.DataFrame({'v': vals, 'd': days})
    grp = {k: g['v'].values for k, g in df.groupby('d')}
    ks = sorted(grp.keys())
    obs = float(vals.mean())
    rng = np.random.default_rng(seed)
    bs = np.empty(n_boot, dtype=float)
    for b in range(n_boot):
        pick = rng.choice(ks, len(ks), replace=True)
        bs[b] = np.concatenate([grp[k] for k in pick]).mean()
    p = float(max(2.0 * min((bs <= 0).mean(), (bs >= 0).mean()), 1.0 / n_boot))

    # Jackknife: leave best day out
    day_sums = df.groupby('d')['v'].sum()
    best_d = day_sums.idxmax()
    jk_vals = df[df['d'] != best_d]['v'].values
    jk_mean = float(jk_vals.mean()) if len(jk_vals) else None

    # Thirds
    th = np.array_split(ks, 3)
    thirds = [round(float(df[df['d'].isin(z)]['v'].mean()), 2) if len(z) and df['d'].isin(z).any() else None for z in th]
    sd = float(np.std(vals, ddof=1)) if len(vals) > 1 else 0.0
    se = sd / math.sqrt(len(vals)) if len(vals) > 0 else 0.0
    return {
        'n': int(len(vals)),
        'days': int(len(ks)),
        'mean': round(obs, 2),
        'ci90': [round(float(np.percentile(bs, 5)), 2), round(float(np.percentile(bs, 95)), 2)],
        'p': round(p, 4),
        'sd': round(sd, 2),
        'se': round(se, 2),
        'mde_holm2': round(2.79 * se, 2),
        'mde_unadj': round(2.49 * se, 2),
        'jackknife_no_best_day': round(jk_mean, 2) if jk_mean is not None else None,
        'thirds': thirds,
        'underpowered_n20': len(vals) < 20,
    }


def day_block_boot_diff(va, da, vb, db, n_boot=N_BOOT, seed=SEED + 1):
    A = pd.DataFrame({'v': va, 'd': da, 'g': 1}).dropna()
    B = pd.DataFrame({'v': vb, 'd': db, 'g': 0}).dropna()
    if len(A) == 0 or len(B) == 0:
        return {'n_a': len(A), 'n_b': len(B), 'diff': None}
    D = pd.concat([A, B], ignore_index=True)
    grp = {k: g for k, g in D.groupby('d')}
    ks = sorted(grp.keys())
    obs = float(A['v'].mean() - B['v'].mean())
    rng = np.random.default_rng(seed)
    bs = []
    for _ in range(n_boot):
        pick = rng.choice(ks, len(ks), replace=True)
        s = pd.concat([grp[k] for k in pick], ignore_index=True)
        a = s[s['g'] == 1]['v'].values
        b = s[s['g'] == 0]['v'].values
        if len(a) and len(b):
            bs.append(a.mean() - b.mean())
    bs = np.asarray(bs, dtype=float)
    p = float(max(2.0 * min((bs <= 0).mean(), (bs >= 0).mean()), 1.0 / max(len(bs), 1)))
    return {
        'n_a': int(len(A)),
        'n_b': int(len(B)),
        'mean_a': round(float(A['v'].mean()), 2),
        'mean_b': round(float(B['v'].mean()), 2),
        'diff': round(obs, 2),
        'ci90': [round(float(np.percentile(bs, 5)), 2), round(float(np.percentile(bs, 95)), 2)],
        'p': round(p, 4),
    }


def run_t2_suite(ev_df, panel, vt_fn):
    """Run T2 primary (L15, RTH & GLX, h=30, Holm 0.10) + secondaries (L0, h=60, FAST/SLOW, T3 ablation, matched controls, same-day)."""
    # Build candidate non-event pool on 15-min grid (for matched controls, causally excluding <=60m AFTER any CONJ/ROC event)
    full = panel['full']
    cand_rows = []
    for i in range(31, len(full) - 65):
        t = full[i]
        if t.minute % 15 != 0:
            continue
        dd = trade_date_of_et(t.to_pydatetime())
        if dd is None:
            continue
        trk = track_of_sec(BB.session_sec(t.to_pydatetime(), dd))
        if trk is None:
            continue
        # Evaluate both directions as potential control minutes
        for dirn in ('DOWN', 'UP'):
            r = eval_nq_t2_at_time(panel, t, lag_min=15, direction=dirn, horizons=(30, 60))
            if r is not None and math.isfinite(r['net_30']):
                r['t_sig'] = t
                r['direction'] = dirn
                r['vt'] = vt_fn(dd)
                cand_rows.append(r)
    cand_df = pd.DataFrame(cand_rows)
    if len(cand_df) > 0:
        cand_df['vol_bin'] = cand_df.groupby(['track', 'hour'])['nq_rng30'].transform(
            lambda s: pd.qcut(s.rank(method='first'), 2, labels=['LOW', 'HIGH']) if len(s) >= 10 else 'MID'
        )

    results = {'primary': [], 'secondary_t2': [], 't3_ablation': [], 'matched_controls': [], 'same_day_residual': []}

    for lag in (15, 0):
        # Evaluate all events at this lag
        ev_evals = []
        for _, row in ev_df.iterrows():
            r = eval_nq_t2_at_time(panel, row['end_ts'], lag_min=lag, direction=row['direction'], horizons=(30, 60))
            if r is None:
                continue
            r['rule'] = row['rule']
            r['direction'] = row['direction']
            r['dur_side'] = row['dur_side']
            r['t_sig'] = row['end_ts']
            r['vt'] = vt_fn(r['dd'])
            ev_evals.append(r)
        edf = pd.DataFrame(ev_evals)
        if len(edf) == 0:
            continue

        # Primary & secondary T2 cells for CONJ
        conj = edf[edf['rule'] == 'CONJ'].copy()
        roc_only = edf[edf['rule'] == 'ROC_ONLY_NO_DUR'].copy()

        for trk in ('RTH', 'GLX'):
            c_trk = conj[conj['track'] == trk]
            r_trk = roc_only[roc_only['track'] == trk]
            s30 = day_block_boot_mean(c_trk['net_30'].values, c_trk['dd'].values)
            s60 = day_block_boot_mean(c_trk['net_60'].values, c_trk['dd'].values)
            cell = {'test': 'T2_CONJ', 'lag': lag, 'track': trk, 'h30': s30, 'h60': s60}
            if lag == 15:
                results['primary'].append(cell)
            else:
                results['secondary_t2'].append(cell)

            # FAST vs SLOW split
            for ds in ('FAST', 'SLOW'):
                sub_ds = c_trk[c_trk['dur_side'] == ds]
                results['secondary_t2'].append({
                    'test': f'T2_CONJ_{ds}', 'lag': lag, 'track': trk,
                    'h30': day_block_boot_mean(sub_ds['net_30'].values, sub_ds['dd'].values),
                    'h60': day_block_boot_mean(sub_ds['net_60'].values, sub_ds['dd'].values),
                })

            # T3 disjoint ablation: CONJ vs ROC_ONLY_NO_DUR
            t3_30 = day_block_boot_diff(c_trk['net_30'].values, c_trk['dd'].values, r_trk['net_30'].values, r_trk['dd'].values)
            results['t3_ablation'].append({
                'lag': lag, 'track': trk, 'h': 30,
                'conj_vs_roc_only': t3_30,
                'roc_only_stats': day_block_boot_mean(r_trk['net_30'].values, r_trk['dd'].values),
            })

            # Matched control (Amendment 1 point 4): causal exclusion <= 60m AFTER any event
            if len(cand_df) > 0 and len(c_trk) > 0:
                ev_times = sorted(edf[edf['track'] == trk]['t_sig'].values)
                ctl_pool = cand_df[(cand_df['track'] == trk) & cand_df['vt'].notna()].copy()
                # Causal exclusion: exclude if any event occurred in [t_sig - 60m, t_sig]
                ok = np.ones(len(ctl_pool), dtype=bool)
                ev_ns = np.array([pd.Timestamp(x).value for x in ev_times], dtype=np.int64)
                ct_ns = ctl_pool['t_sig'].values.astype('datetime64[ns]').astype(np.int64)
                for idx_c, t_val in enumerate(ct_ns):
                    pos_r = np.searchsorted(ev_ns, t_val, side='right')
                    if pos_r > 0 and (t_val - ev_ns[pos_r - 1]) <= 60 * NS_PER_MIN:
                        ok[idx_c] = False
                ctl_pool = ctl_pool[ok]

                # Match each event to nearest control on (track, hour, direction, vt) by |nq_pre30|
                matched_ctls = []
                for _, er in c_trk.iterrows():
                    sub_c = ctl_pool[
                        (ctl_pool['hour'] == er['hour'])
                        & (ctl_pool['direction'] == er['direction'])
                        & (ctl_pool['vt'] == er['vt'])
                    ]
                    if len(sub_c) == 0:
                        sub_c = ctl_pool[(ctl_pool['hour'] == er['hour']) & (ctl_pool['direction'] == er['direction'])]
                    if len(sub_c) == 0:
                        continue
                    best_i = (sub_c['nq_pre30'] - er['nq_pre30']).abs().idxmin()
                    matched_ctls.append(sub_c.loc[best_i])
                mc_df = pd.DataFrame(matched_ctls)
                mc_diff = day_block_boot_diff(c_trk['net_30'].values, c_trk['dd'].values, mc_df['net_30'].values, mc_df['dd'].values) if len(mc_df) else {'diff': None}
                results['matched_controls'].append({'lag': lag, 'track': trk, 'h': 30, 'event_minus_matched': mc_diff})

                # Same-day residual sensitivity check: demean net_30 within (dd, direction)
                day_means = ctl_pool.groupby(['dd', 'direction'])['net_30'].mean().to_dict()
                resids = [
                    er['net_30'] - day_means.get((er['dd'], er['direction']), np.nan)
                    for _, er in c_trk.iterrows()
                ]
                results['same_day_residual'].append({
                    'lag': lag, 'track': trk,
                    'stats': day_block_boot_mean(resids, c_trk['dd'].values),
                })

    # Holm-Bonferroni 0.10 over the 2 primary cells (L=15, RTH and GLX)
    prim = sorted(results['primary'], key=lambda x: x['h30'].get('p', 1.0))
    m = len(prim)
    for i, c in enumerate(prim):
        c['holm_pass'] = all(pp['h30'].get('p', 1.0) <= 0.10 / (m - j) and pp['h30'].get('mean', 0.0) > 0 for j, pp in enumerate(prim[:i + 1]))

    return results


def run_t1_b0_replay(ev_df, nq_df):
    """Run T1 exit on combined B0 book (tournament.simulate_book 0-mismatch baseline) + ALL_ELIGIBLE + placebos."""
    import engine_b_ml as EB  # noqa: E402
    import flip_stale_engine as FSE  # noqa: E402
    import switch_day_replay as SD  # noqa: E402
    import tournament as T  # noqa: E402

    SD.WINDOW_END = B0_END
    fires = EB.prepare_all_fires(window_end=B0_END)
    EB.assert_no_sealed_dates(fires['eff_session_date'], label='j136 eff_session_date')
    fires = fires[(fires['eff_session_date'].astype(str) >= B0_START) & (fires['eff_session_date'].astype(str) <= B0_END)].copy()

    fp = SD.resolve_data_path('scratch/fire_sim/fires.parquet')
    fgeom = pd.read_parquet(fp, columns=['id', 'is_long', 'entry_zone_low', 'entry_zone_high', 'stop_level', 't1_level'])
    for col in ('is_long', 'entry_zone_low', 'entry_zone_high', 'stop_level', 't1_level'):
        if col in fires.columns:
            fires = fires.drop(columns=[col])
    fires = fires.merge(fgeom, on='id', how='left')

    blind_mask = T.compute_blind_mask(fires)
    if bool(blind_mask.any()):
        fires = fires[~blind_mask].copy()
    fires['y'] = fires['dollars_LIVE'].astype(float).fillna(0.0)
    fires['style_group'] = np.where(fires['bet_class'].astype(str).isin(['VALUE_FADE', 'GLOBEX_LEVEL']), 'FADE', 'CONT')
    fires = fires.sort_values(['eff_session_date', 'fired_ts', 'id'], kind='mergesort').reset_index(drop=True)

    all_days = sorted(fires['eff_session_date'].astype(str).unique().tolist())
    unit_stats = T.compute_causal_unit_stats_by_day(fires, all_days, prop_risk_limit=T.PROP_RISK_LIMIT_USD)
    sig_class_map = T.build_sig_class_mix_map(fires)
    b0_taken_ref, _ = T.simulate_book(fires, all_days, T.DEFAULT_CHAMPION_SPEC, unit_stats, sig_class_map=sig_class_map, return_reasons=True)

    day_mask, day_reasons = T._compute_day_gate_and_reasons(fires, all_days, 's2', None)
    blind_mask = T.compute_blind_mask(fires)
    sig_cls = [sig_class_map.get(int(fid), 'NEUTRAL') for fid in fires['id'].astype(int).values]

    tick_cache = FSE.TickSessionCache()
    records = FSE.prepare_fire_records(fires, tick_cache)
    bar_idx = FSE.build_bar_index(nq_df)

    # Verify 0 baseline mismatches vs tournament.simulate_book(DEFAULT_CHAMPION_SPEC)
    base_res = FSE.simulate_book_with_exits(
        fires, records, day_mask, day_reasons, blind_mask, sig_cls, tick_cache, bar_idx, mode='BASELINE'
    )
    b0_ref_net = float(np.where(b0_taken_ref, fires['y'].values, 0.0).sum())
    b0_sim_net = float(np.where(base_res['taken'], base_res['eff_pnl'], 0.0).sum())
    mismatches = int(np.sum(base_res['taken'] != b0_taken_ref)) + (1 if abs(b0_ref_net - b0_sim_net) > 1e-4 else 0)
    assert mismatches == 0, f'Baseline mismatch vs tournament.simulate_book: {mismatches}'

    b0_total = float(base_res['eff_pnl'][base_res['taken']].sum())
    b0_days = len(set(fires['eff_session_date'].astype(str)))

    def _sim_vx_exit(events_sub, lag_min, all_eligible=False):
        buf_s = 15 if lag_min == 0 else 0
        # Map eff_d -> sorted list of (t_dec_ns, aligned_dir_sign, ev_row)
        by_day = defaultdict(list)
        for _, er in events_sub.iterrows():
            t_dec = pd.Timestamp(er['end_ts']) + pd.Timedelta(minutes=lag_min, seconds=buf_s)
            t_dec_ns = int(t_dec.value)
            aligned_dir = 1.0 if er['direction'] == 'DOWN' else -1.0
            dd_str = str(er['dd'])
            by_day[dd_str].append((t_dec_ns, aligned_dir, er))
        for k in by_day:
            by_day[k].sort(key=lambda x: x[0])

        n = len(records)
        taken = np.zeros(n, dtype=bool)
        eff_pnl = np.zeros(n, dtype=float)
        exits = []
        cascade = {'off_for_day_flips': 0, 'dll_flips': 0, 'trades_added': 0, 'trades_removed': 0}

        for cur_d, s_i, e_i in FSE.session_slices(records):
            m = e_i - s_i
            tk = np.zeros(m, dtype=bool)
            ep = np.zeros(m, dtype=float)
            sess_heap = []
            sess_realized = 0.0
            unit_pending = defaultdict(list)
            unit_resolved = defaultdict(list)
            open_non_tell = []
            evs = by_day.get(cur_d, [])
            ev_ptr = 0

            def _process_vx_until(t_limit_ns):
                nonlocal ev_ptr, sess_realized
                while ev_ptr < len(evs) and evs[ev_ptr][0] <= t_limit_ns:
                    t_dec_ns, al_dir, er = evs[ev_ptr]
                    ev_ptr += 1
                    while sess_heap and sess_heap[0][0] < t_dec_ns:
                        _, _, p_pnl, _ = heapq.heappop(sess_heap)
                        sess_realized += p_pnl
                    for ot in open_non_tell:
                        if not ot['filled'] or ot['exit_pending']:
                            continue
                        if not (ot['et_entry_ns'] <= t_dec_ns < ot['et_exit_ns']):
                            continue
                        if ot['dir_sign'] != al_dir:
                            continue
                        exit_bar_ns = FSE.next_bar_open_ns(t_dec_ns)
                        new_y, new_et_ex, new_bk_ex, _, modified = tick_cache.resim_exit(ot['rec'], exit_bar_ns)
                        if not modified:
                            continue
                        ot_loc = ot['idx'] - s_i
                        ot['exit_pending'] = True
                        ot['et_exit_ns'] = new_et_ex
                        ot['book_exit_ns'] = new_bk_ex
                        ep[ot_loc] = new_y
                        for h_idx, h_item in enumerate(sess_heap):
                            if h_item[3] == ot['idx']:
                                sess_heap[h_idx] = (new_bk_ex, ot['rec']['id'], new_y, ot['idx'])
                                heapq.heapify(sess_heap)
                                break
                        ou = ot['rec']['unit_dir']
                        for p_idx, p_item in enumerate(unit_pending[ou]):
                            if len(p_item) >= 4 and p_item[3] == ot['idx']:
                                new_sc = FSE._effective_sig_class(ot['orig_sc'], ot['rec']['orig_y'], new_y, True)
                                unit_pending[ou][p_idx] = (new_bk_ex, ot['rec']['id'], new_sc, ot['idx'])
                                break
                        exits.append({
                            'id': ot['rec']['id'],
                            'eff_d': cur_d,
                            'sess': ot['rec']['sess'],
                            'delta': float(new_y - ot['rec']['orig_y']),
                            'orig_y': float(ot['rec']['orig_y']),
                            'new_y': float(new_y),
                        })

            for i in range(s_i, e_i):
                loc = i - s_i
                rec = records[i]
                t_f = rec['fired_ns']
                _process_vx_until(t_f)
                u = rec['unit_dir']

                while sess_heap and sess_heap[0][0] < t_f:
                    _, _, p_pnl, _ = heapq.heappop(sess_heap)
                    sess_realized += p_pnl
                if open_non_tell:
                    open_non_tell = [ot for ot in open_non_tell if ot['book_exit_ns'] >= t_f]
                if unit_pending[u]:
                    still, newly = [], []
                    for item in unit_pending[u]:
                        (newly if item[0] < t_f else still).append(item)
                    unit_pending[u] = still
                    if newly:
                        newly.sort(key=lambda x: (x[0], x[1]))
                        for _, _, sc, _ in newly:
                            if sc != 'NEUTRAL':
                                unit_resolved[u].append(sc)

                if blind_mask[i] or rec['is_demoted']:
                    continue
                if rec['is_exempt_tell']:
                    if not all_eligible:
                        if sess_realized <= -float(T.DAILY_LOSS_LIMIT_USD):
                            continue
                        tk[loc] = True
                        ep[loc] = rec['orig_y']
                        heapq.heappush(sess_heap, (rec['orig_book_exit_ns'], rec['id'], rec['orig_y'], i))
                    continue

                if not all_eligible:
                    b0_ok = bool(day_mask[i])
                    if b0_ok:
                        res_u = unit_resolved[u]
                        n_loss = sum(1 for sc in res_u if sc in ('FAIR-FIGHT', 'RUN_OVER'))
                        if n_loss >= 2 or ('RUN_OVER' in res_u[:2]):
                            b0_ok = False
                    if not b0_ok or sess_realized <= -float(T.DAILY_LOSS_LIMIT_USD):
                        continue

                tk[loc] = True
                ep[loc] = rec['orig_y']
                heapq.heappush(sess_heap, (rec['orig_book_exit_ns'], rec['id'], rec['orig_y'], i))
                unit_pending[u].append((rec['orig_book_exit_ns'], rec['id'], sig_cls[i], i))
                open_non_tell.append({
                    'idx': i, 'rec': rec, 'orig_sc': sig_cls[i],
                    'filled': rec['filled'], 'dir_sign': rec['dir_sign'],
                    'et_entry_ns': rec['et_entry_ns'], 'et_exit_ns': rec['et_exit_ns'],
                    'book_exit_ns': rec['orig_book_exit_ns'], 'exit_pending': False,
                })

            _process_vx_until(2**62)
            taken[s_i:e_i] = tk
            eff_pnl[s_i:e_i] = ep

        if not all_eligible:
            cascade['trades_added'] = int((taken & ~base_res['taken']).sum())
            cascade['trades_removed'] = int((~taken & base_res['taken']).sum())
            new_total = float(eff_pnl[taken].sum())
            book_delta = new_total - b0_total
        else:
            book_delta = sum(e['delta'] for e in exits)

        ex_df = pd.DataFrame(exits)
        by_sess = {}
        for s_name in ('RTH', 'GLX'):
            sub = ex_df[ex_df['sess'] == s_name] if len(ex_df) else pd.DataFrame()
            by_sess[s_name] = day_block_boot_mean(sub['delta'].values, sub['eff_d'].values) if len(sub) else {'n': 0}

        return {
            'n_exited': int(len(ex_df)),
            'book_delta_usd': round(book_delta, 2),
            'book_delta_per_day': round(book_delta / max(b0_days, 1), 2),
            'cascade': cascade,
            'by_sess': by_sess,
        }

    conj_ev = ev_df[ev_df['rule'] == 'CONJ']
    t1_out = {'baseline_mismatches': mismatches, 'b0_total_usd': round(b0_total, 2), 'b0_days': b0_days, 'cells': {}}
    for lag in (15, 0):
        t1_out['cells'][f'B0_L{lag}'] = _sim_vx_exit(conj_ev, lag_min=lag, all_eligible=False)
        t1_out['cells'][f'ALL_ELIGIBLE_L{lag}'] = _sim_vx_exit(conj_ev, lag_min=lag, all_eligible=True)

    # Random-time exit placebo (200 seeds) on B0 RTH open non-AMT_TELL trades
    rng = np.random.default_rng(SEED)
    b0_open = [r for idx_r, r in enumerate(records) if base_res['taken'][idx_r] and r['filled'] and not r['is_exempt_tell']]
    n_rth_target = t1_out['cells']['B0_L15']['by_sess']['RTH'].get('n', 0)
    rth_pool = [r for r in b0_open if r['sess'] == 'RTH']
    rand_means = []
    if n_rth_target > 0 and len(rth_pool) >= n_rth_target:
        for _ in range(N_PLACEBO_SEEDS):
            picks = rng.choice(len(rth_pool), size=min(n_rth_target, len(rth_pool)), replace=False)
            ds = []
            for p_i in picks:
                rec = rth_pool[p_i]
                dur_s = max(60.0, rec['t_exit_s'] - rec['t_entry_s'])
                rand_s = rec['t_entry_s'] + rng.uniform(0.1, 0.9) * dur_s
                open_us = tick_cache.get_session(rec['session_date'])['open_us']
                ex_ns = FSE.next_bar_open_ns(FSE.sec_to_et_ns(open_us, rand_s))
                ny, _, _, _, mod = tick_cache.resim_exit(rec, ex_ns)
                if mod:
                    ds.append(ny - rec['orig_y'])
            if ds:
                rand_means.append(float(np.mean(ds)))
    t1_out['placebo_random_rth_mean'] = round(float(np.mean(rand_means)), 2) if rand_means else None
    t1_out['placebo_random_rth_p90'] = round(float(np.percentile(rand_means, 90)), 2) if rand_means else None

    return t1_out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--blind-only', action='store_true', help='Run outcome-blind counts, Ratio plumbing, and directness check only.')
    ap.add_argument('--run-outcomes', action='store_true', help='Run full T2 + T3 + T1 outcome tests (requires log_look first).')
    ap.add_argument('--out', default=os.path.join(ROOT, 'reports', 'vx_500v_extreme_2026-11-27.json'))
    args = ap.parse_args()

    out = {'window': [WINDOW_START, WINDOW_END], 'b0_window': [B0_START, B0_END]}

    # 1. Build VX 500V bars (split = primary, whole = sensitivity)
    bars_split, rolls = build_vx_500v_bars('split')
    bars_whole, _ = build_vx_500v_bars('whole')
    out['rolls'] = rolls

    ind_split = compute_track_indicators(bars_split, band_mode='TRACK_50', dur_floor_mode='causal_p01')
    ind_whole = compute_track_indicators(bars_whole, band_mode='TRACK_50', dur_floor_mode='causal_p01')

    ind_split, ev_split = extract_events(ind_split)
    ind_whole, ev_whole = extract_events(ind_whole)

    # 2. Outcome-blind event counts per cell (track x DOWN/UP x FAST/SLOW x split/whole)
    counts = {}
    for name, edf in [('split', ev_split), ('whole', ev_whole)]:
        c_dict = {}
        for trk in ('RTH', 'GLX'):
            for rule in ('CONJ', 'ROC_ONLY_NO_DUR', 'DUR_ONLY'):
                sub = edf[(edf['track'] == trk) & (edf['rule'] == rule)]
                c_dict[f'{trk}_{rule}'] = {
                    'total': int(len(sub)),
                    'DOWN': int((sub['direction'] == 'DOWN').sum()),
                    'UP': int((sub['direction'] == 'UP').sum()),
                    'FAST': int((sub['dur_side'] == 'FAST').sum()),
                    'SLOW': int((sub['dur_side'] == 'SLOW').sum()),
                }
        counts[name] = c_dict
    out['event_counts'] = counts

    # 3. Outcome-blind Ratio plumbing check
    out['ratio_plumbing'] = ratio_plumbing_check(ind_split, ev_split)

    # 4. Outcome-blind per-500V-bar directness check (VX vs NQ)
    blind_cache = os.path.join(ROOT, 'reports', 'vx_500v_extreme_blind_2026-11-27.json')
    if args.run_outcomes and os.path.exists(blind_cache):
        with open(blind_cache) as f:
            out['directness_check'] = json.load(f)['directness_check']
    else:
        vx_dates = sorted(ind_split['dd'].unique())
        nq_500v = build_nq_500v_bars(vx_dates, overflow='split')
        direct = {}
        for trk in ('RTH', 'GLX'):
            vx_all = ind_split[ind_split['track'] == trk]
            vx_conj = vx_all[vx_all['is_conj_dn'] | vx_all['is_conj_up']]
            nq_all = nq_500v[nq_500v['track'] == trk] if len(nq_500v) else nq_500v
            direct[trk] = {
                'VX_all': directness_stats(vx_all),
                'VX_conj_bars': directness_stats(vx_conj),
                'NQ_all': directness_stats(nq_all),
            }
        out['directness_check'] = direct

    if args.blind_only or not args.run_outcomes:
        os.makedirs(os.path.dirname(args.out), exist_ok=True)
        with open(args.out, 'w') as f:
            json.dump(_json_safe(out), f, indent=2)
        print('BLIND_ONLY_DONE', args.out)
        print(json.dumps(_json_safe(out), indent=2))
        return

    # 5. Outcome tests (T2 + T3 + T1)
    nq_1m = load_nq_1m_bars(lo=WINDOW_START, hi='2026-11-27')
    panel = build_nq_minute_panel(nq_1m)
    vt_fn = load_prior_vix_tercile()

    out['t2_split'] = run_t2_suite(ev_split, panel, vt_fn)
    out['t2_whole_sensitivity'] = run_t2_suite(ev_whole, panel, vt_fn)
    out['t1_b0'] = run_t1_b0_replay(ev_split, nq_1m)

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, 'w') as f:
        json.dump(_json_safe(out), f, indent=2)
    print('OUTCOMES_DONE', args.out)


if __name__ == '__main__':
    main()
