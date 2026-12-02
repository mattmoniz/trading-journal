#!/usr/bin/env python3
"""Order-flow candidate universe builder & outcome attacher (prereg row 248).

Joins the three rebuilt 10-year order-flow fire files:
  - TELL: scratch/amt_tell_10y/fires_split.parquet (book == 'V1')
  - VAC:  scratch/vacuum_10y/expansion_fires.parquet (taken == True)
  - TURN: scratch/vacuum_10y/turn_fires.parquet (kind == 'S2_IGNITION', taken == True)

Filters out manifest.live_comparable == False sessions, maps to the retro.py
Section-3 schema (sorted strictly by fire_utc), computes outcome-blind
sensitivity flags (vac_turn_dedup, vac_gbx_gap, busy_lock), and supports:
  - --dry: synthetic random-walk outcomes at each fire's own hold & stop scale
  - attach_real_outcomes(..., look_logged=True): real trade.simulate /
    shadow.calc_outcome + tick-resolved STRESS fills (ONLY inside a logged look).
"""
import argparse
import datetime
import glob
import json
import math
import os
import sys

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
DATA_ROOT = ROOT if os.path.exists(os.path.join(ROOT, 'scratch', 'volbars500_10y')) else '/home/mmoniz/trading-journal'

for _p in (
    HERE,
    os.path.join(ROOT, 'scripts', 'amt_vbars'),
    os.path.join(ROOT, 'scripts', 'amt_tell_live'),
    os.path.join(ROOT, 'scripts', 'vacuum_sim'),
    os.path.join(ROOT, 'scripts', 'vacuum_live'),
    os.path.join(ROOT, 'scripts', 'msm'),
    os.path.join(ROOT, 'scripts', 'stat_model'),
):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import store  # noqa: E402

SEALED_START = '2025-05-17'
SEALED_END = '2026-06-14'

TICK = 0.25
MNQ_PT = 2.0
MNQ_COMM = 2.0
STRESS_SLIP_PTS = 0.50  # 2 ticks total entry slip
DEFAULT_TELL_LAG_S = 11.97
DEFAULT_VAC_LAG_S = 11.64
DEFAULT_TURN_LAG_S = 11.64


def _assert_worktree_path(path):
    real_root = os.path.realpath(ROOT)
    real_out = os.path.realpath(path)
    if not (real_out == real_root or real_out.startswith(real_root + os.sep)):
        raise RuntimeError(f'Refusing to write outside worktree: {path} -> {real_out}')


def load_live_lags():
    """Load live p50 submit lags from scratch/fire_sim/live_lag.json with frozen fallbacks."""
    p = os.path.join(DATA_ROOT, 'scratch', 'fire_sim', 'live_lag.json')
    lags = {'TELL': DEFAULT_TELL_LAG_S, 'VAC': DEFAULT_VAC_LAG_S, 'TURN': DEFAULT_TURN_LAG_S}
    if os.path.exists(p):
        try:
            d = json.load(open(p, 'r', encoding='utf-8')).get('families', {})
            if 'AMT_TELL' in d and d['AMT_TELL'].get('p50') is not None:
                lags['TELL'] = float(d['AMT_TELL']['p50'])
            if 'VACUUM_EXP' in d and d['VACUUM_EXP'].get('p50') is not None:
                lags['VAC'] = float(d['VACUUM_EXP']['p50'])
                lags['TURN'] = float(d['VACUUM_EXP']['p50'])
        except Exception:
            pass
    return lags


def load_manifest(bars_dir=None):
    """Load volbars500_10y manifest.csv and return (df, meta_dict)."""
    bdir = bars_dir or os.path.join(DATA_ROOT, 'scratch', 'volbars500_10y')
    mp = os.path.join(bdir, 'manifest.csv')
    man = pd.read_csv(mp)
    man['date'] = man['date'].astype(str)
    man['live_comparable'] = man['live_comparable'].astype(bool)
    meta = {
        'total_sessions': int(len(man)),
        'live_comparable_sessions': int(man['live_comparable'].sum()),
        'excluded_sessions': int((~man['live_comparable']).sum()),
        'excluded_dates': sorted(man.loc[~man['live_comparable'], 'date'].tolist()),
    }
    return man, meta


def _sec_to_tod(sec_arr):
    s = np.asarray(sec_arr, dtype=float)
    return (((64800.0 + s) % 86400.0) // 60.0).astype(int)


def _turn_t_to_sec(t_str):
    hh, mm, ss = (int(x) for x in str(t_str).split(':'))
    return float(((hh - 18) % 24) * 3600 + mm * 60 + ss)


def _session_sec_to_utc(dates, secs):
    """Convert (CME trade_date str, seconds since 18:00 ET) -> UTC pd.DatetimeIndex."""
    open_cache = {}
    out_us = np.empty(len(dates), dtype=np.int64)
    for i, (d, s) in enumerate(zip(dates, secs)):
        if d not in open_cache:
            open_cache[d] = store.session_open_utc_us(d)
        out_us[i] = open_cache[d] + int(round(float(s) * 1_000_000.0))
    return pd.to_datetime(out_us, unit='us', utc=True)


def _compute_vac_gbx_gap_map(dates_needed, st_nq_path=None):
    """Causal same-contract gap sign for VAC|*|GBX: (gbx_open - prev_rth_close) from stitched_1m_NQ."""
    if not dates_needed:
        return {}
    p = st_nq_path or os.path.join(DATA_ROOT, 'scratch', 'stat_model', 'stitched_1m_NQ.parquet')
    if not os.path.exists(p):
        return {}
    cols = ['trade_date', 'open', 'close', 'contract', 'roll']
    df = pd.read_parquet(p, columns=cols)
    df['d_str'] = pd.DatetimeIndex(df['trade_date']).strftime('%Y-%m-%d')
    # Exclude sealed window when reading bar opens/closes
    df = df[~((df['d_str'] >= SEALED_START) & (df['d_str'] <= SEALED_END))]
    et = df.index.tz_convert(store.ET)
    tod = et.hour * 60 + et.minute
    df['tod'] = tod
    df['is_rth'] = (tod >= 570) & (tod < 960)
    df['is_glx'] = ~df['is_rth']

    # Per-session metadata
    rth_last = df[df['is_rth']].groupby('d_str', sort=True).agg(
        rth_close=('close', 'last'),
        contract=('contract', 'last'),
    )
    glx_first = df[df['is_glx']].groupby('d_str', sort=True).agg(
        gbx_open=('open', 'first'),
        contract=('contract', 'first'),
        has_roll=('roll', 'any'),
    )
    all_d = sorted(set(rth_last.index) | set(glx_first.index))
    prev_close_map = {}
    prev_ct_map = {}
    last_c = np.nan
    last_ct = None
    for d in all_d:
        prev_close_map[d] = last_c
        prev_ct_map[d] = last_ct
        if d in rth_last.index:
            last_c = float(rth_last.loc[d, 'rth_close'])
            last_ct = str(rth_last.loc[d, 'contract'])

    gap_sign = {}
    for d in dates_needed:
        if d not in glx_first.index:
            continue
        row = glx_first.loc[d]
        pc = prev_close_map.get(d, np.nan)
        pct = prev_ct_map.get(d)
        if not np.isfinite(pc) or pct is None or bool(row['has_roll']) or str(row['contract']) != pct:
            continue
        diff = float(row['gbx_open']) - pc
        gap_sign[d] = 1 if diff > 0 else (-1 if diff < 0 else 0)
    return gap_sign


def compute_busy_lock_mask(fires_df):
    """Live isBusyAcrossFamilies(direction) mask on chronologically sorted fires_df.

    TELL checks only TELL (already intra-family locked). VAC and TURN check
    opposite-direction active positions across {TELL, VAC, TURN}.
    """
    n = len(fires_df)
    if n == 0 or 'fire_utc' not in fires_df.columns or 'exit_utc' not in fires_df.columns:
        return np.ones(n, dtype=bool)
    f_ns = pd.to_datetime(fires_df['fire_utc'], utc=True).dt.as_unit('ns').astype('int64').to_numpy()
    e_ns = pd.to_datetime(fires_df['exit_utc'], utc=True).dt.as_unit('ns').astype('int64').to_numpy()
    dirs = fires_df['dir'].to_numpy(int)
    styles = fires_df['style_group'].astype(str).to_numpy()

    keep = np.ones(n, dtype=bool)
    active = []  # list of (exit_ns, dir)
    for i in range(n):
        t = f_ns[i]
        active = [(ex, dr) for (ex, dr) in active if ex > t]
        d = dirs[i]
        st = styles[i]
        if st in ('VAC', 'TURN'):
            if any(dr == -d for (_, dr) in active):
                keep[i] = False
                continue
        active.append((e_ns[i], d))
    return keep


def load_orderflow_candidates(
    start_date='2016-10-01',
    end_date='2026-11-30',
    exclude_sealed=True,
    data_root=DATA_ROOT,
    compute_gap_flag=True,
):
    """Join V1 TELL, taken VAC, and taken S2_IGNITION TURN fires (outcome-blind).

    Returns (fires_df, meta_dict).
    """
    bars_dir = os.path.join(data_root, 'scratch', 'volbars500_10y')
    man, man_meta = load_manifest(bars_dir)
    comp_set = set(man.loc[man['live_comparable'], 'date'].tolist())

    tell_p = os.path.join(data_root, 'scratch', 'amt_tell_10y', 'fires_split.parquet')
    vac_p = os.path.join(data_root, 'scratch', 'vacuum_10y', 'expansion_fires.parquet')
    turn_p = os.path.join(data_root, 'scratch', 'vacuum_10y', 'turn_fires.parquet')

    tell_raw = pd.read_parquet(tell_p)
    tell_v1 = tell_raw[tell_raw['book'] == 'V1'].copy()
    vac_raw = pd.read_parquet(vac_p)
    vac_tk = vac_raw[vac_raw['taken']].copy()
    turn_raw = pd.read_parquet(turn_p)
    turn_tk = turn_raw[(turn_raw['kind'] == 'S2_IGNITION') & (turn_raw['taken'])].copy()

    def _in_window(df):
        d = df['date'].astype(str)
        m = (d >= start_date) & (d <= end_date)
        if exclude_sealed:
            m &= ~((d >= SEALED_START) & (d <= SEALED_END))
        return df.loc[m].copy()

    tell_v1 = _in_window(tell_v1)
    vac_tk = _in_window(vac_tk)
    turn_tk = _in_window(turn_tk)

    # Track-median 2.5 * etr from VAC for TURN's outcome-blind scale_pts
    vac_etr_med = {}
    for tr in ('RTH', 'GBX'):
        sub_e = vac_tk.loc[vac_tk['track'] == tr, 'etr'].dropna()
        vac_etr_med[tr] = float(2.5 * sub_e.median()) if len(sub_e) else 25.0

    rows = []

    # 1. TELL V1
    if len(tell_v1):
        d_arr = tell_v1['date'].astype(str).to_numpy()
        sec_arr = tell_v1['sig_end_sec'].to_numpy(float)
        dir_arr = tell_v1['dir'].to_numpy(int)
        dstr_arr = np.where(dir_arr == 1, 'LONG', 'SHORT')
        rows.append(pd.DataFrame({
            'date': d_arr,
            'eff_session_date': d_arr,
            'tod': _sec_to_tod(sec_arr),
            'sig_end_sec': sec_arr,
            'bar_idx': tell_v1['sig_idx'].to_numpy(int),
            'entry_idx': tell_v1['entry_idx'].to_numpy(int),
            'dir': dir_arr,
            'direction': dstr_arr,
            'sess': 'RTH',
            'style_group': 'TELL',
            'unit_dir': np.char.add('TELL|', np.char.add(dstr_arr.astype(str), '|RTH')),
            'sess_dir': np.char.add(dstr_arr.astype(str), '|RTH'),
            'scale_pts': tell_v1['risk_points'].to_numpy(float),
            'etr': np.nan,
            'detector': 'AMT_TELL_V1',
            'live_comparable_row': tell_v1['live_comparable'].to_numpy(bool),
        }))

    # 2. VAC taken
    vac_keys = set()
    if len(vac_tk):
        d_arr = vac_tk['date'].astype(str).to_numpy()
        tr_arr = vac_tk['track'].astype(str).to_numpy()
        b_arr = vac_tk['bar_idx'].to_numpy(int)
        dir_arr = vac_tk['dir'].to_numpy(int)
        sec_arr = vac_tk['bar_end_sec'].to_numpy(float)
        dstr_arr = np.where(dir_arr == 1, 'LONG', 'SHORT')
        for d, tr, bi, dr in zip(d_arr, tr_arr, b_arr, dir_arr):
            vac_keys.add((str(d), str(tr), int(bi), int(dr)))
        rows.append(pd.DataFrame({
            'date': d_arr,
            'eff_session_date': d_arr,
            'tod': _sec_to_tod(sec_arr),
            'sig_end_sec': sec_arr,
            'bar_idx': b_arr,
            'entry_idx': b_arr + 1,
            'dir': dir_arr,
            'direction': dstr_arr,
            'sess': tr_arr,
            'style_group': 'VAC',
            'unit_dir': np.array([f'VAC|{ds}|{tr}' for ds, tr in zip(dstr_arr, tr_arr)], dtype=object),
            'sess_dir': np.array([f'{ds}|{tr}' for ds, tr in zip(dstr_arr, tr_arr)], dtype=object),
            'scale_pts': 2.5 * vac_tk['etr'].to_numpy(float),
            'etr': vac_tk['etr'].to_numpy(float),
            'detector': 'VACUUM_EXP',
            'live_comparable_row': vac_tk['live_comparable'].to_numpy(bool),
        }))

    # 3. TURN S2_IGNITION taken (pooled by session: TURN|ALL|RTH, TURN|ALL|GBX)
    if len(turn_tk):
        d_arr = turn_tk['date'].astype(str).to_numpy()
        tr_arr = turn_tk['track'].astype(str).to_numpy()
        b_arr = turn_tk['bar_idx'].to_numpy(int)
        dir_arr = turn_tk['dir'].to_numpy(int)
        sec_arr = np.array([_turn_t_to_sec(t) for t in turn_tk['t']], dtype=float)
        dstr_arr = np.where(dir_arr == 1, 'LONG', 'SHORT')
        rows.append(pd.DataFrame({
            'date': d_arr,
            'eff_session_date': d_arr,
            'tod': _sec_to_tod(sec_arr),
            'sig_end_sec': sec_arr,
            'bar_idx': b_arr,
            'entry_idx': b_arr + 1,
            'dir': dir_arr,
            'direction': dstr_arr,
            'sess': tr_arr,
            'style_group': 'TURN',
            'unit_dir': np.array([f'TURN|ALL|{tr}' for tr in tr_arr], dtype=object),
            'sess_dir': np.array([f'{ds}|{tr}' for ds, tr in zip(dstr_arr, tr_arr)], dtype=object),
            'scale_pts': np.array([vac_etr_med.get(tr, 25.0) for tr in tr_arr], dtype=float),
            'etr': np.nan,
            'detector': 'VACUUM_EXP_TURN',
            'live_comparable_row': turn_tk['live_comparable'].to_numpy(bool),
        }))

    if not rows:
        return pd.DataFrame(), {'manifest': man_meta, 'total_raw': 0, 'excluded_non_comparable': 0, 'kept': 0}

    df = pd.concat(rows, ignore_index=True)
    df['is_live_comparable'] = df['date'].isin(comp_set) & df['live_comparable_row']
    n_raw = int(len(df))
    n_excluded = int((~df['is_live_comparable']).sum())
    excl_by_style = {str(k): int(v) for k, v in df.loc[~df['is_live_comparable'], 'style_group'].value_counts().items()}
    df = df[df['is_live_comparable']].drop(columns=['live_comparable_row', 'is_live_comparable']).reset_index(drop=True)

    df['fire_utc'] = _session_sec_to_utc(df['date'].tolist(), df['sig_end_sec'].tolist())
    df['year'] = df['date'].str.slice(0, 4)

    # Sensitivity 1: VAC + TURN deduplicated (drop TURN where same bar & dir VAC taken exists)
    dedup = np.ones(len(df), dtype=bool)
    styles = df['style_group'].to_numpy()
    dates = df['date'].to_numpy()
    sess = df['sess'].to_numpy()
    bidx = df['bar_idx'].to_numpy(int)
    dirs = df['dir'].to_numpy(int)
    for i in range(len(df)):
        if styles[i] == 'TURN' and (str(dates[i]), str(sess[i]), int(bidx[i]), int(dirs[i])) in vac_keys:
            dedup[i] = False
    df['sens_vac_turn_dedup'] = dedup

    # Sensitivity 2: VAC|*|GBX causal gap gate
    if compute_gap_flag:
        gbx_dates = sorted(set(df.loc[(df['style_group'] == 'VAC') & (df['sess'] == 'GBX'), 'date'].tolist()))
        gap_map = _compute_vac_gbx_gap_map(gbx_dates)
        gap_ok = np.ones(len(df), dtype=bool)
        for i in range(len(df)):
            if styles[i] == 'VAC' and sess[i] == 'GBX':
                gs = gap_map.get(str(dates[i]), 0)
                gap_ok[i] = bool(gs != 0 and gs == int(dirs[i]))
        df['sens_vac_gbx_gap'] = gap_ok
    else:
        df['sens_vac_gbx_gap'] = True

    # Sort strictly by fire_utc (never ['date', 'tod'])
    df = df.sort_values(['fire_utc', 'style_group', 'detector', 'bar_idx']).reset_index(drop=True)

    meta = {
        'manifest': man_meta,
        'total_raw_candidates': n_raw,
        'excluded_non_live_comparable_fires': n_excluded,
        'excluded_by_style': excl_by_style,
        'kept_fires': int(len(df)),
        'kept_sessions': int(df['date'].nunique()),
        'by_style': {str(k): int(v) for k, v in df['style_group'].value_counts().items()},
        'by_unit': {str(k): int(v) for k, v in df['unit_dir'].value_counts().items()},
        'vac_turn_overlap_same_bar_dir': int((~dedup).sum()),
        'vac_gbx_gap_fail_count': int((~df['sens_vac_gbx_gap']).sum()),
    }
    return df, meta


def attach_dry_outcomes(fires_df, seed=20261202):
    """Attach synthetic random-walk outcomes at each fire's own hold & stop scale (zero real prices)."""
    df = fires_df.copy()
    n = len(df)
    if n == 0:
        df['exit_tod'] = np.empty(0, dtype=int)
        df['exit_utc'] = pd.Series([], dtype='datetime64[ns, UTC]')
        df['pnl'] = np.empty(0, dtype=float)
        df['pnl_stress'] = np.empty(0, dtype=float)
        df['bars_held'] = np.empty(0, dtype=int)
        df['sens_busy_lock'] = np.empty(0, dtype=bool)
        return df

    rng = np.random.default_rng(seed)
    scale = df['scale_pts'].to_numpy(float)
    df['pnl'] = rng.standard_t(4, size=n) / math.sqrt(2.0) * scale * MNQ_PT
    df['pnl_stress'] = df['pnl'] - (0.25 * MNQ_PT)  # 1 extra tick ($0.50)

    sig_sec = df['sig_end_sec'].to_numpy(float)
    styles = df['style_group'].to_numpy()
    sess = df['sess'].to_numpy()
    hold_s = np.where(sess == 'GBX', rng.integers(300, 3600, size=n), rng.integers(120, 1800, size=n)).astype(float)
    flat_s = np.where(styles == 'TELL', 77700.0, np.where(sess == 'GBX', 55790.0, 78900.0))
    exit_sec = np.where(sig_sec < flat_s, np.minimum(sig_sec + hold_s, flat_s), sig_sec + 60.0)

    df['exit_tod'] = _sec_to_tod(exit_sec)
    df['exit_utc'] = _session_sec_to_utc(df['date'].tolist(), exit_sec.tolist())
    df['bars_held'] = np.where(styles == 'TELL', rng.integers(5, 35, size=n), 30)
    df['sens_busy_lock'] = compute_busy_lock_mask(df)
    return df


def _find_stress_tick(tick_df, target_us, flat_us):
    """Find first tick with target_us <= ts_us <= flat_us."""
    if tick_df is None or len(tick_df) == 0 or target_us > flat_us:
        return None
    ts = tick_df['ts_us'].to_numpy(np.int64)
    idx = int(np.searchsorted(ts, target_us, side='left'))
    if idx >= len(ts) or ts[idx] > flat_us:
        return None
    return int(ts[idx]), float(tick_df['price'].iloc[idx])


def _load_ticks_for_session(d, ticks_dir):
    """Load ticks for CME session d (prev evening + cur day) filtered to [open_us, close_us)."""
    dd = datetime.date.fromisoformat(d)
    prev = (dd - datetime.timedelta(days=1)).isoformat()
    a = store.session_open_utc_us(d)
    b = store.session_close_utc_us(d)
    parts = []
    for fn in (os.path.join(ticks_dir, f'{prev}.parquet'), os.path.join(ticks_dir, f'{d}.parquet')):
        if os.path.exists(fn):
            t = pq.read_table(fn, columns=['ts_us', 'price']).to_pandas()
            parts.append(t[(t['ts_us'] >= a) & (t['ts_us'] < b)])
    if not parts:
        return None
    out = pd.concat(parts, ignore_index=True).sort_values('ts_us', kind='mergesort').reset_index(drop=True)
    return out


def attach_real_outcomes(
    fires_df,
    *,
    look_logged=False,
    allow_sealed=False,
    data_root=DATA_ROOT,
    bars_dir=None,
):
    """Attach real trade.simulate / shadow.calc_outcome + tick-resolved STRESS fills.

    MUST ONLY be called after guard_and_log_one_shot_look / spendSealedLook has
    logged the look row. Refuses otherwise.
    """
    if not look_logged:
        raise RuntimeError('Refusing to compute real outcomes outside a logged look (hr-023)')
    if len(fires_df) == 0:
        return fires_df.copy()

    d_arr = fires_df['date'].astype(str)
    if not allow_sealed and ((d_arr >= SEALED_START) & (d_arr <= SEALED_END)).any():
        raise RuntimeError('Refusing to compute outcomes in sealed window 2025-05-17..2026-06-14 without allow_sealed=True')

    import vbars as V
    import core as tell_core
    # the live vacuum module by explicit path under a unique name: a bare `import shadow` / `import features` can resolve to
    # scripts/argon_vacuum_live/shadow.py or scripts/tick_microstructure/features.py (pipeline check crash 2026-12-02); shadow.py
    # itself loads the research features / v2 under unique names, so take them from it (hr-022, the same objects live uses).
    import importlib.util
    if 'vac_shadow_orderflow' in sys.modules:
        vac_shadow = sys.modules['vac_shadow_orderflow']
    else:
        _spec = importlib.util.spec_from_file_location('vac_shadow_orderflow', os.path.join(ROOT, 'scripts', 'vacuum_live', 'shadow.py'))
        vac_shadow = importlib.util.module_from_spec(_spec)
        sys.modules['vac_shadow_orderflow'] = vac_shadow
        _spec.loader.exec_module(vac_shadow)
    vac_fm = vac_shadow.Fm
    vac_v2 = vac_shadow.v2

    T_mod = tell_core.T
    bars_dir = bars_dir or os.path.join(data_root, 'scratch', 'volbars500_10y')
    ticks_dir = os.path.join(data_root, 'scratch', 'stat_model', 'ticks', 'NQ')
    lags = load_live_lags()

    V.ROOT = bars_dir
    vac_fm.EARLY = set(json.load(open(os.path.join(data_root, 'scratch', 'early_close_dates_20261108.json'))))
    import pandas_market_calendars as pmc            # no silent fallback: a failure here would mis-date the 2016-2023 half days
    first_json = min(vac_fm.EARLY) if vac_fm.EARLY else '9999'
    _sch = pmc.get_calendar('NYSE').schedule(start_date='2016-01-01', end_date=str(d_arr.max()))
    _cl = _sch.market_close.dt.tz_convert('America/New_York')
    vac_fm.EARLY |= {dt.date().isoformat() for dt, c in _cl.items() if (c.hour, c.minute) < (16, 0) and dt.date().isoformat() < first_json}

    all_bar_files = sorted(glob.glob(os.path.join(bars_dir, '*.bars.tsv')))
    all_bar_dates = [os.path.basename(p)[:10] for p in all_bar_files]
    date_pos = {d: i for i, d in enumerate(all_bar_dates)}

    df = fires_df.copy()
    n = len(df)
    pnl = np.zeros(n, dtype=float)
    pnl_stress = np.zeros(n, dtype=float)
    exit_sec = np.zeros(n, dtype=float)
    bars_held = np.ones(n, dtype=int)

    for d_str, grp in df.groupby('date', sort=True):
        open_us = store.session_open_utc_us(d_str)
        tick_df = _load_ticks_for_session(d_str, ticks_dir)

        styles_in_day = set(grp['style_group'].tolist())

        # --- TELL V1 ---
        if 'TELL' in styles_in_day:
            pos = date_pos.get(d_str)
            if pos is not None and pos >= tell_core.PRIOR_N:
                prior_dates = all_bar_dates[pos - tell_core.PRIOR_N:pos]
                prior_stats = [V.session_stats(V.load_session(pd_)) for pd_ in prior_dates]
                inp = tell_core.baseline_inputs(prior_stats)
                S = V.load_session(d_str)
                ctx = T_mod.prep(S, inp[0], inp[1]) if inp is not None else None
                if ctx is not None:
                    books, _ = tell_core.replay(ctx, final=True)
                    v1_map = {(int(tr['dir']), int(tr['sig'])): tr for tr in books.get('V1', [])}
                    for idx, row in grp[grp['style_group'] == 'TELL'].iterrows():
                        tr = v1_map.get((int(row['dir']), int(row['bar_idx'])))
                        if tr is None:
                            continue
                        pnl[idx] = float(tr['net'])
                        exit_sec[idx] = float(S['end'][tr['xj']])
                        bars_held[idx] = max(1, int(tr['xj'] - tr['ei'] + 1))

                        # STRESS fill for TELL
                        targ_us = open_us + int(round((float(row['sig_end_sec']) + lags['TELL']) * 1e6))
                        flat_us = open_us + int(round(T_mod.FLAT_S * 1e6))
                        tk = _find_stress_tick(tick_df, targ_us, flat_us)
                        if tk is None:
                            pnl_stress[idx] = 0.0
                        else:
                            tk_us, tk_px = tk
                            tk_sec = (tk_us - open_us) / 1e6
                            k_bar = int(np.searchsorted(S['end'], tk_sec, side='left'))
                            k_bar = max(int(tr['ei']), min(k_bar, ctx['n'] - 1))
                            entry_st = tk_px + int(row['dir']) * STRESS_SLIP_PTS
                            stop_px = float(tr['stop'])
                            if int(row['dir']) * (entry_st - stop_px) <= 0:
                                pnl_stress[idx] = 0.0
                            else:
                                # Walk from k_bar using trade.run_position logic. Fresh profile per trade (J192): Prof.upto only moves
                                # forward, so a profile shared across trades let a later trade's walk see an earlier walk's future volume.
                                prof = T_mod.Prof(ctx)
                                o, h, l, c, en_s, st_s = S['o'], S['h'], S['l'], S['c'], S['end'], S['start']
                                d_dir = int(row['dir'])
                                broke = False
                                pend = None
                                px_exit = None
                                for j in range(k_bar, ctx['n']):
                                    if pend is not None:
                                        px_exit = o[j] - d_dir * T_mod.SLIP
                                        break
                                    if st_s[j] >= T_mod.FLAT_S:
                                        px_exit = o[j] - d_dir * T_mod.SLIP
                                        break
                                    if j > k_bar and d_dir * (o[j] - stop_px) <= 0:
                                        px_exit = o[j] - d_dir * T_mod.SLIP
                                        break
                                    if (d_dir == 1 and l[j] <= stop_px) or (d_dir == -1 and h[j] >= stop_px):
                                        px_exit = stop_px - d_dir * T_mod.SLIP
                                        break
                                    bd = T_mod.boundary(ctx, j, d_dir)
                                    if not broke and ((c[j] > bd) if d_dir == 1 else (c[j] < bd)):
                                        broke = True
                                    if not broke and en_s[j] - float(row['sig_end_sec']) >= T_mod.TIMEOUT_S:
                                        pend = 'TIMEOUT'
                                    elif broke:
                                        nc, _ = T_mod.ncomp_at(ctx, prof, j, d_dir, need_nodes=True)
                                        if nc <= 2:
                                            pend = 'FADE'
                                if px_exit is None:
                                    px_exit = float(c[ctx['n'] - 1])
                                pts_st = (px_exit - entry_st) * d_dir
                                pnl_stress[idx] = float(pts_st * T_mod.DPP - T_mod.COMM)

        # --- VAC & TURN ---
        if 'VAC' in styles_in_day or 'TURN' in styles_in_day:
            pos = date_pos.get(d_str)
            if pos is not None and pos >= 1:
                cur_S = vac_fm.load_full(os.path.join(bars_dir, f'{d_str}.bars.tsv'))
                prev_S = vac_fm.load_full(os.path.join(bars_dir, f'{all_bar_dates[pos - 1]}.bars.tsv'))
                if cur_S is not None:
                    P, n0, reset = vac_v2.continuous(prev_S, cur_S)
                    h, l, c, en = P['h'], P['l'], P['c'], P['en']
                    o = P['o']
                    tr_arr = np.where(reset, h - l, np.maximum.reduce([h - l, np.abs(h - np.r_[c[0], c[:-1]]), np.abs(l - np.r_[c[0], c[:-1]])]))
                    etr = vac_fm.ema(tr_arr)
                    close_s = vac_fm.EARLY_CLOSE if d_str in vac_fm.EARLY else vac_fm.CLOSE
                    n_bars = len(c)

                    for idx, row in grp[grp['style_group'].isin(['VAC', 'TURN'])].iterrows():
                        a = n0 + int(row['bar_idx'])
                        dr = int(row['dir'])
                        sess_r = str(row['sess'])
                        lim = 55790.0 if sess_r == 'GBX' else float(close_s - 300.0)
                        res = vac_shadow.calc_outcome(en, o, h, l, c, a, dr, etr[a], lim, n_bars, hold=30, mult=2.5, cost=2.0, n0=n0)
                        if res is None or isinstance(res, tuple):
                            pnl[idx] = 0.0
                            exit_sec[idx] = float(row['sig_end_sec']) + 60.0
                            bars_held[idx] = 1
                            pnl_stress[idx] = 0.0
                            continue
                        pnl[idx] = float(res['net_stop25']) * MNQ_PT
                        cur_en = en[n0:n_bars]
                        inside = n0 + np.where(cur_en <= lim)[0]
                        flat_idx = int(inside.max()) if len(inside) else -1
                        last_idx = min(a + 30, flat_idx) if flat_idx >= a + 1 else min(a + 30, n_bars - 1)
                        exit_sec[idx] = float(en[last_idx])
                        bars_held[idx] = max(1, int(last_idx - (a + 1) + 1))

                        # STRESS fill for VAC/TURN
                        lag_s = lags['VAC'] if row['style_group'] == 'VAC' else lags['TURN']
                        targ_us = open_us + int(round((float(row['sig_end_sec']) + lag_s) * 1e6))
                        flat_us = open_us + int(round(lim * 1e6))
                        tk = _find_stress_tick(tick_df, targ_us, flat_us)
                        if tk is None:
                            pnl_stress[idx] = 0.0
                        else:
                            tk_us, tk_px = tk
                            tk_sec = (tk_us - open_us) / 1e6
                            rel_k = int(np.searchsorted(en[n0:n_bars], tk_sec, side='left'))
                            k_bar = max(a + 1, min(n0 + rel_k, last_idx))
                            entry_st = tk_px + dr * STRESS_SLIP_PTS
                            stop_px = entry_st - dr * 2.5 * float(etr[a])
                            net_s = None
                            for t in range(k_bar, last_idx + 1):
                                if (dr == 1 and l[t] <= stop_px) or (dr == -1 and h[t] >= stop_px):
                                    px_s = (stop_px if t == k_bar else (min(stop_px, o[t]) if dr == 1 else max(stop_px, o[t]))) - dr * 0.25
                                    net_s = dr * (px_s - entry_st) - 2.0
                                    break
                            if net_s is None:
                                net_s = dr * (float(c[last_idx]) - entry_st) - 2.0
                            pnl_stress[idx] = float(net_s) * MNQ_PT

    df['pnl'] = pnl
    df['pnl_stress'] = pnl_stress
    df['exit_tod'] = _sec_to_tod(exit_sec)
    df['exit_utc'] = _session_sec_to_utc(df['date'].tolist(), exit_sec.tolist())
    df['bars_held'] = bars_held
    df['sens_busy_lock'] = compute_busy_lock_mask(df)
    return df


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry', action='store_true', help='Outcome-blind counts + random-walk dry outcomes')
    ap.add_argument('--start-date', default='2016-10-01')
    ap.add_argument('--end-date', default='2026-11-30')
    ap.add_argument('--out', default=None)
    a = ap.parse_args()

    if not a.dry:
        raise RuntimeError('Direct CLI execution only supports --dry (real outcomes must be called from retro.py inside a logged look)')

    fires_raw, meta = load_orderflow_candidates(start_date=a.start_date, end_date=a.end_date, exclude_sealed=True)
    fires_dry = attach_dry_outcomes(fires_raw)
    summary = {
        'mode': 'ORDERFLOW_UNIVERSE_DRY',
        'real_outcomes_computed': False,
        'meta': meta,
        'busy_lock_kept': int(fires_dry['sens_busy_lock'].sum()),
        'busy_lock_blocked': int((~fires_dry['sens_busy_lock']).sum()),
    }
    if a.out:
        _assert_worktree_path(a.out)
        os.makedirs(os.path.dirname(a.out), exist_ok=True)
        with open(a.out, 'w', encoding='utf-8') as fh:
            json.dump(summary, fh, indent=2)
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
