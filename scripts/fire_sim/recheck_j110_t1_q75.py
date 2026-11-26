#!/usr/bin/env python3
"""J112 Q1 Independent Recheck & Structural Split of J110 T2 T1_q75.

Does NOT import flip_stale_engine.py or flip_and_stale_exit.py.
Uses only:
  - engine_b_ml.prepare_all_fires / switch_day_replay.causal_scaled_floor
  - tournament.simulate_book (for B0 take set & sig_class_mix)
  - price_bars_primary 1-minute NQ bars with BOTH bounds (cv-009)
  - Strictly causal X per unit_dir (trades closed < dec_t(d, sess))
  - Strictly causal next-bar-open market exit (bar.ts >= floor_min(t_stale) + 1 min, cv-030/cv-118)
"""
import datetime as dt
import heapq
import json
import math
import os
import sys
from collections import defaultdict

import numpy as np
import pandas as pd
import psycopg2

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MAIN_ROOT = '/home/mmoniz/trading-journal'

for _p in (HERE, os.path.join(ROOT, 'scripts', 'msm')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import engine_b_ml as EB  # noqa: E402
import intraday_brakes as ib  # noqa: E402
import switch_day_replay as SD  # noqa: E402
import tournament as T  # noqa: E402

WINDOW_START = '2026-07-09'
WINDOW_END = '2026-11-25'
H1_END = '2026-10-10'
H2_START = '2026-10-13'
DOLLARS_PER_POINT = 2.0
TICK = 0.25
COMMISSION_RT = 2.0
BOOT_SEED = 20261126
PLACEBO_SEED = 20261226
N_BOOT = 2000
N_PLACEBO = 200


def load_bars_bounded(bar_start='2026-07-08 17:55:00', bar_end='2026-11-26 17:00:00'):
    """Load 1-min NQ bars from price_bars_primary with BOTH bounds (cv-009)."""
    e = EB.load_env()
    conn = psycopg2.connect(
        host=e.get('DB_HOST', 'localhost'),
        port=int(e.get('DB_PORT', 5432)),
        dbname=e['DB_NAME'],
        user=e['DB_USER'],
        password=e['DB_PASSWORD'],
    )
    try:
        bdf = pd.read_sql(
            """
            SELECT ts, open::float AS open, close::float AS close
            FROM price_bars_primary
            WHERE symbol = 'NQ'
              AND ts >= %s
              AND ts <= %s
            ORDER BY ts
            """,
            conn,
            params=(bar_start, bar_end),
        )
    finally:
        conn.close()
    bdf['ts'] = pd.to_datetime(bdf['ts'])
    EB.assert_no_sealed_dates(bdf['ts'].dt.date.astype(str), label='recheck bars')
    ts_ns = bdf['ts'].values.astype('datetime64[ns]').astype(np.int64)
    return {
        'ts_ns': ts_ns,
        'open': bdf['open'].values.astype(float),
        'close': bdf['close'].values.astype(float),
    }


def load_dataset():
    SD.WINDOW_END = WINDOW_END
    df = EB.prepare_all_fires(window_end=WINDOW_END)
    EB.assert_no_sealed_dates(df['eff_session_date'], label='recheck eff_session_date')
    EB.assert_no_sealed_dates(df['session_date'], label='recheck session_date')
    df = df[
        (df['eff_session_date'].astype(str) >= WINDOW_START)
        & (df['eff_session_date'].astype(str) <= WINDOW_END)
    ].copy()
    blind = T.compute_blind_mask(df)
    df = df[~blind].copy()
    fp = SD.resolve_data_path('scratch/fire_sim/fires.parquet')
    fgeom = pd.read_parquet(fp, columns=['id', 'is_long'])
    if 'is_long' in df.columns:
        df = df.drop(columns=['is_long'])
    df = df.merge(fgeom, on='id', how='left')
    df['y'] = df['dollars_LIVE'].astype(float).fillna(0.0)
    df['style_group'] = np.where(
        df['bet_class'].astype(str).isin(['VALUE_FADE', 'GLOBEX_LEVEL']), 'FADE', 'CONT'
    )
    df = df.sort_values(['eff_session_date', 'fired_ts', 'id'], kind='mergesort').reset_index(drop=True)
    return df


def compute_causal_q75(df, all_days):
    """Independent causal 75th-percentile hold time X (min) per (unit_dir, eff_session_date)."""
    filled = df['filled_LIVE'].fillna(False).astype(bool).values
    work = df[filled].copy()
    work['_hold_min'] = np.maximum(
        0.0,
        (pd.to_numeric(work['t_exit_LIVE'], errors='coerce') - pd.to_numeric(work['t_entry_LIVE'], errors='coerce')).fillna(0.0).values / 60.0,
    )
    work['_exit_ns'] = pd.to_datetime(work['exit_abs']).values.astype('datetime64[ns]').astype(np.int64)
    work['_grp_key'] = work['style_group'].astype(str) + '|' + work['sess'].astype(str)

    grp_pool = {}
    for gk, gg in work.groupby('_grp_key', sort=False):
        gs = gg.sort_values('_exit_ns')
        grp_pool[gk] = (gs['_exit_ns'].values, gs['_hold_min'].values)
    sess_pool = {}
    for sk, sg in work.groupby('sess', sort=False):
        ss = sg.sort_values('_exit_ns')
        sess_pool[str(sk)] = (ss['_exit_ns'].values, ss['_hold_min'].values)

    x_map = {}
    for udir, ug in work.groupby('unit_dir', sort=False):
        sess = str(ug['sess'].iloc[0])
        gk = str(ug['_grp_key'].iloc[0])
        active_days = sorted(ug['eff_session_date'].astype(str).unique())
        by_day = {
            d: (dg['_exit_ns'].values, dg['_hold_min'].values)
            for d, dg in ug.groupby(ug['eff_session_date'].astype(str), sort=True)
        }
        for d in sorted(set(active_days) | set(all_days)):
            dec_ns = int(SD.decision_time_for_session(d, sess).to_datetime64().astype('datetime64[ns]').astype(np.int64))
            prior = []
            for dp in active_days:
                if dp >= d:
                    break
                ex_arr, hm_arr = by_day[dp]
                m = ex_arr < dec_ns
                if m.any():
                    prior.append((int(m.sum()), hm_arr[m]))
            tail = prior[-60:]
            floor_n = int(SD.causal_scaled_floor([x[0] for x in tail], 10, k_scale=0.75, cap_val=20))
            hm_cat = np.concatenate([x[1] for x in tail]) if tail else np.zeros(0, dtype=float)
            if len(hm_cat) >= floor_n:
                samp = hm_cat
            else:
                g_ex, g_hm = grp_pool.get(gk, (np.zeros(0, dtype=np.int64), np.zeros(0)))
                gi = int(np.searchsorted(g_ex, dec_ns, side='left'))
                if gi >= 10:
                    samp = g_hm[:gi]
                else:
                    s_ex, s_hm = sess_pool.get(sess, (np.zeros(0, dtype=np.int64), np.zeros(0)))
                    si = int(np.searchsorted(s_ex, dec_ns, side='left'))
                    samp = s_hm[:si] if si >= 5 else None
            x_map[(str(udir), str(d))] = float(np.quantile(samp, 0.75)) if samp is not None and len(samp) > 0 else None
    return x_map


def next_bar_open_exit(bar_idx, t_entry_ns, t_exit_ns, entry_px, side, x_min, slip_ticks=1):
    """If trade still open at t_stale = t_entry + round(X*60s), exit at next 1-min bar open (cv-030, cv-118)."""
    if x_min is None or not math.isfinite(x_min):
        return None
    ns_per_min = 60_000_000_000
    t_stale_ns = t_entry_ns + int(round(float(x_min) * ns_per_min))
    if t_stale_ns >= t_exit_ns:
        return None
    exit_bar_ns = (t_stale_ns // ns_per_min) * ns_per_min + ns_per_min
    if exit_bar_ns >= t_exit_ns:
        return None
    ts_arr = bar_idx['ts_ns']
    pos = int(np.searchsorted(ts_arr, exit_bar_ns, side='left'))
    if pos >= len(ts_arr):
        return None
    actual_bar_ns = int(ts_arr[pos])
    if actual_bar_ns >= t_exit_ns:
        return None
    raw_open = float(bar_idx['open'][pos])
    fill_px = raw_open - side * (slip_ticks * TICK)
    pnl = float(side * (fill_px - entry_px) * DOLLARS_PER_POINT - COMMISSION_RT)
    return {
        'new_y': pnl,
        'new_exit_ns': actual_bar_ns,
        'hold_saved_min': (t_exit_ns - actual_bar_ns) / float(ns_per_min),
        'raw_open': raw_open,
    }


def score_deltas(dates, diff_arr, seed=BOOT_SEED):
    s = pd.Series(diff_arr).groupby(np.asarray(dates, dtype=str), sort=True).sum()
    act = s[np.abs(s.values) > 1e-9]
    total = float(s.sum())
    g = int(len(act))
    if g < 2:
        return {'n_dis_days': g, 'delta': round(total, 2), 'ci80': None, 'jk': None}
    vals = act.values.astype(float)
    best_i = int(np.argmax(vals))
    jk = total - float(vals[best_i])
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, g, size=(N_BOOT, g))
    bsum = vals[idx].sum(axis=1)
    return {
        'n_dis_days': g,
        'delta': round(total, 2),
        'ci80': [round(float(x), 2) for x in np.quantile(bsum, [0.10, 0.90])],
        'jk': round(jk, 2),
        'best_day': str(act.index[best_i]),
        'best_day_delta': round(float(vals[best_i]), 2),
        'p_boot': round(float((1 + np.sum(bsum <= 0.0)) / (N_BOOT + 1)), 4),
    }


def equity_metrics(dates, taken, pnl):
    eff = np.where(taken, pnl, 0.0)
    daily = pd.Series(eff).groupby(np.asarray(dates, dtype=str), sort=True).sum()
    st = ib._equity_stats(daily)
    cum = daily.cumsum()
    peaks = cum.cummax().clip(lower=0.0)
    dd_series = peaks - cum
    trough_d = str(dd_series.idxmax())
    peak_d = str(cum.loc[:trough_d].idxmax()) if float(cum.loc[:trough_d].max()) > 0 else 'START(0)'
    return {
        'net': round(float(st['net_dollars']), 2),
        'max_dd': round(float(st['max_drawdown']), 2),
        'peak_date': peak_d,
        'trough_date': trough_d,
        'trades': int(np.sum(taken)),
        'daily': daily,
    }


def simulate_fixed_b0_bar_open(df, b0_taken, bar_idx, x_per_row, slip_ticks=1):
    """Recheck A: Fixed B0 take set (no cascade re-run), exit at next 1-min bar open."""
    n = len(df)
    eff_pnl = df['y'].values.copy()
    exit_mods = []
    sd_base = (pd.to_datetime(df['eff_session_date']) - pd.Timedelta(hours=6)).values.astype('datetime64[ns]').astype(np.int64)
    t_ent_s = pd.to_numeric(df['t_entry_LIVE'], errors='coerce').values
    t_ex_s = pd.to_numeric(df['t_exit_LIVE'], errors='coerce').values
    filled = df['filled_LIVE'].fillna(False).astype(bool).values
    entry_px = pd.to_numeric(df['entry_LIVE'], errors='coerce').values
    is_long = df['is_long'].astype(int).values
    stypes = df['setup_type'].astype(str).values

    for i in range(n):
        if not b0_taken[i] or not filled[i] or stypes[i].startswith('AMT_TELL_'):
            continue
        if not (math.isfinite(t_ent_s[i]) and math.isfinite(t_ex_s[i]) and math.isfinite(entry_px[i])):
            continue
        t_entry_ns = int(sd_base[i] + round(float(t_ent_s[i]) * 1e9))
        t_exit_ns = int(sd_base[i] + round(float(t_ex_s[i]) * 1e9))
        side = 1 if is_long[i] == 1 else -1
        res = next_bar_open_exit(bar_idx, t_entry_ns, t_exit_ns, float(entry_px[i]), side, x_per_row[i], slip_ticks=slip_ticks)
        if res is not None:
            orig_y = float(eff_pnl[i])
            eff_pnl[i] = res['new_y']
            exit_mods.append({
                'idx': i,
                'id': int(df.iloc[i]['id']),
                'eff_d': str(df.iloc[i]['eff_session_date']),
                'fired_at': str(df.iloc[i]['fired_at']),
                'sess': str(df.iloc[i]['sess']),
                'setup_type': stypes[i],
                'family': str(df.iloc[i]['switching_family']),
                'unit_dir': str(df.iloc[i]['unit_dir']),
                'hold_min': (t_exit_ns - t_entry_ns) / 60e9,
                'x_min': float(x_per_row[i]),
                'hold_saved_min': res['hold_saved_min'],
                'orig_y': orig_y,
                'new_y': res['new_y'],
                'delta': res['new_y'] - orig_y,
            })
    return eff_pnl, exit_mods


def simulate_cascade_b0_bar_open(df, day_mask_s2, sig_cls, bar_idx, x_per_row, slip_ticks=1):
    """Recheck B: Own minimal causal B0 loop (S2 + off-for-day + $1k DLL + AMT_TELL exempt + VACUUM demoted) with 1-min bar open exit."""
    n = len(df)
    taken = np.zeros(n, dtype=bool)
    eff_pnl = np.zeros(n, dtype=float)
    exit_mods = []

    sd_base = (pd.to_datetime(df['eff_session_date']) - pd.Timedelta(hours=6)).values.astype('datetime64[ns]').astype(np.int64)
    dates = df['eff_session_date'].astype(str).values
    fired_ns = pd.to_datetime(df['fired_ts']).values.astype('datetime64[ns]').astype(np.int64)
    orig_exit_ns = pd.to_datetime(df['exit_abs']).values.astype('datetime64[ns]').astype(np.int64)
    t_ent_s = pd.to_numeric(df['t_entry_LIVE'], errors='coerce').values
    t_ex_s = pd.to_numeric(df['t_exit_LIVE'], errors='coerce').values
    filled = df['filled_LIVE'].fillna(False).astype(bool).values
    entry_px = pd.to_numeric(df['entry_LIVE'], errors='coerce').values
    is_long = df['is_long'].astype(int).values
    stypes = df['setup_type'].astype(str).values
    udirs = df['unit_dir'].astype(str).values
    fams = df['switching_family'].astype(str).values
    sess_arr = df['sess'].astype(str).values
    ys = df['y'].values.astype(float)
    ids = df['id'].astype(int).values

    s_i = 0
    while s_i < n:
        cur_d = dates[s_i]
        e_i = s_i + 1
        while e_i < n and dates[e_i] == cur_d:
            e_i += 1
        sess_heap = []
        sess_realized = 0.0
        unit_pending = defaultdict(list)
        unit_resolved = defaultdict(list)

        for i in range(s_i, e_i):
            t_f = int(fired_ns[i])
            u = udirs[i]
            while sess_heap and sess_heap[0][0] < t_f:
                _, _, p_pnl = heapq.heappop(sess_heap)
                sess_realized += p_pnl
            if unit_pending[u]:
                still, newly = [], []
                for item in unit_pending[u]:
                    if item[0] < t_f:
                        newly.append(item)
                    else:
                        still.append(item)
                unit_pending[u] = still
                if newly:
                    newly.sort(key=lambda x: (x[0], x[1]))
                    for _, _, sc in newly:
                        if sc != 'NEUTRAL':
                            unit_resolved[u].append(sc)

            st = stypes[i]
            if st.startswith('VACUUM_EXP_'):
                continue
            if st.startswith('AMT_TELL_'):
                if sess_realized <= -T.DAILY_LOSS_LIMIT_USD:
                    continue
                taken[i] = True
                eff_pnl[i] = ys[i]
                heapq.heappush(sess_heap, (int(orig_exit_ns[i]), int(ids[i]), float(ys[i])))
                continue
            if not day_mask_s2[i]:
                continue
            res_u = unit_resolved[u]
            if sum(1 for sc in res_u if sc in ('FAIR-FIGHT', 'RUN_OVER')) >= 2 or ('RUN_OVER' in res_u[:2]):
                continue
            if sess_realized <= -T.DAILY_LOSS_LIMIT_USD:
                continue

            y_i = float(ys[i])
            ex_i = int(orig_exit_ns[i])
            mod = False
            if filled[i] and math.isfinite(t_ent_s[i]) and math.isfinite(t_ex_s[i]) and math.isfinite(entry_px[i]):
                t_entry_ns = int(sd_base[i] + round(float(t_ent_s[i]) * 1e9))
                t_exit_ns = int(sd_base[i] + round(float(t_ex_s[i]) * 1e9))
                side = 1 if is_long[i] == 1 else -1
                res = next_bar_open_exit(bar_idx, t_entry_ns, t_exit_ns, float(entry_px[i]), side, x_per_row[i], slip_ticks=slip_ticks)
                if res is not None:
                    y_i = res['new_y']
                    ex_i = res['new_exit_ns']
                    mod = True
                    exit_mods.append({
                        'idx': i,
                        'id': int(ids[i]),
                        'eff_d': cur_d,
                        'fired_at': str(df.iloc[i]['fired_at']),
                        'sess': sess_arr[i],
                        'setup_type': st,
                        'family': fams[i],
                        'unit_dir': u,
                        'hold_min': (t_exit_ns - t_entry_ns) / 60e9,
                        'x_min': float(x_per_row[i]),
                        'hold_saved_min': res['hold_saved_min'],
                        'orig_y': float(ys[i]),
                        'new_y': y_i,
                        'delta': y_i - float(ys[i]),
                    })

            taken[i] = True
            eff_pnl[i] = y_i
            orig_sc = sig_cls[i]
            if not mod:
                eff_sc = orig_sc
            elif y_i > 0.0:
                eff_sc = 'WORKED'
            elif orig_sc == 'RUN_OVER' and y_i <= float(ys[i]):
                eff_sc = 'RUN_OVER'
            else:
                eff_sc = 'FAIR-FIGHT'
            heapq.heappush(sess_heap, (ex_i, int(ids[i]), y_i))
            unit_pending[u].append((ex_i, int(ids[i]), eff_sc))
        s_i = e_i
    return taken, eff_pnl, exit_mods


def main():
    df = load_dataset()
    bar_idx = load_bars_bounded()
    all_days = sorted(df['eff_session_date'].astype(str).unique().tolist())
    unit_stats = T.compute_causal_unit_stats_by_day(df, all_days, prop_risk_limit=T.PROP_RISK_LIMIT_USD)
    sig_class_map = T.build_sig_class_mix_map(df)
    b0_taken, _ = T.simulate_book(df, all_days, T.DEFAULT_CHAMPION_SPEC, unit_stats, sig_class_map=sig_class_map, return_reasons=True)
    day_mask_s2, _ = T._compute_day_gate_and_reasons(df, all_days, 's2', None)
    sig_cls = [sig_class_map.get(int(fid), 'NEUTRAL') for fid in df['id'].astype(int).values]

    dates = df['eff_session_date'].astype(str).values
    is_rth = (df['sess'].astype(str).values == 'RTH')
    non_tell = ~df['setup_type'].astype(str).str.startswith('AMT_TELL_').values
    b0_m = equity_metrics(dates, b0_taken, df['y'].values)
    b0_pnl = np.where(b0_taken, df['y'].values, 0.0)

    x_map = compute_causal_q75(df, all_days)
    x_per_row = np.array([
        x_map.get((str(r.unit_dir), str(r.eff_session_date)))
        if (not str(r.setup_type).startswith('AMT_TELL_') and not str(r.setup_type).startswith('VACUUM_EXP_'))
        else None
        for r in df.itertuples()
    ], dtype=object)

    # Recheck A (1-tick slip & 0-tick slip on fixed B0)
    pnl_a1, mods_a1 = simulate_fixed_b0_bar_open(df, b0_taken, bar_idx, x_per_row, slip_ticks=1)
    pnl_a0, _ = simulate_fixed_b0_bar_open(df, b0_taken, bar_idx, x_per_row, slip_ticks=0)
    em_a1 = equity_metrics(dates, b0_taken, pnl_a1)
    em_a0 = equity_metrics(dates, b0_taken, pnl_a0)
    diff_a1 = np.where(b0_taken & non_tell, pnl_a1 - df['y'].values, 0.0)

    # Recheck B (full cascade loop, 1-tick slip & 0-tick slip)
    tk_b1, pnl_b1, mods_b1 = simulate_cascade_b0_bar_open(df, day_mask_s2, sig_cls, bar_idx, x_per_row, slip_ticks=1)
    tk_b0, pnl_b0, _ = simulate_cascade_b0_bar_open(df, day_mask_s2, sig_cls, bar_idx, x_per_row, slip_ticks=0)
    em_b1 = equity_metrics(dates, tk_b1, pnl_b1)
    em_b0 = equity_metrics(dates, tk_b0, pnl_b0)
    diff_b1_all = np.where(tk_b1, pnl_b1, 0.0) - b0_pnl
    diff_b1_nt = np.where(non_tell, diff_b1_all, 0.0)

    # Placebo (200 seeds) for BOTH Recheck A and Recheck B
    x_pools = {'RTH': [float(v) for i, v in enumerate(x_per_row) if v is not None and is_rth[i]],
               'GLX': [float(v) for i, v in enumerate(x_per_row) if v is not None and not is_rth[i]]}
    rth_pool = np.array(x_pools['RTH'], dtype=float)
    glx_pool = np.array(x_pools['GLX'], dtype=float)
    plac_a_deltas, plac_a_dds = np.zeros(N_PLACEBO), np.zeros(N_PLACEBO)
    plac_b_deltas, plac_b_dds = np.zeros(N_PLACEBO), np.zeros(N_PLACEBO)
    for s in range(N_PLACEBO):
        rng = np.random.default_rng(PLACEBO_SEED + s * 1013 + 75)
        rx = [None] * len(df)
        for idx in range(len(df)):
            if x_per_row[idx] is None:
                continue
            pool = rth_pool if is_rth[idx] else glx_pool
            rx[idx] = float(pool[int(rng.integers(0, len(pool)))])
        pa, _ = simulate_fixed_b0_bar_open(df, b0_taken, bar_idx, rx, slip_ticks=1)
        ema = equity_metrics(dates, b0_taken, pa)
        plac_a_deltas[s] = float(np.where(b0_taken & non_tell, pa - df['y'].values, 0.0).sum())
        plac_a_dds[s] = ema['max_dd'] - b0_m['max_dd']

        tkb, pb, _ = simulate_cascade_b0_bar_open(df, day_mask_s2, sig_cls, bar_idx, rx, slip_ticks=1)
        emb = equity_metrics(dates, tkb, pb)
        plac_b_deltas[s] = float(np.where(non_tell, np.where(tkb, pb, 0.0) - b0_pnl, 0.0).sum())
        plac_b_dds[s] = emb['max_dd'] - b0_m['max_dd']

    obs_a_delta = float(diff_a1.sum())
    obs_a_dd_diff = em_a1['max_dd'] - b0_m['max_dd']
    obs_b_delta = float(diff_b1_nt.sum())
    obs_b_dd_diff = em_b1['max_dd'] - b0_m['max_dd']

    print('=== B0 BASELINE ===')
    print(f"trades={b0_m['trades']} net=${b0_m['net']:+.2f} max_dd=${b0_m['max_dd']:.2f} (peak={b0_m['peak_date']} -> trough={b0_m['trough_date']})")

    print('\n=== RECHECK A: FIXED B0 TAKE SET (PURE EXIT OVERLAY, 1-MIN BAR OPEN) ===')
    print(f"1-tick slip: exits={len(mods_a1)} net=${em_a1['net']:+.2f} delta=${obs_a_delta:+.2f} max_dd=${em_a1['max_dd']:.2f} (dd_diff=${obs_a_dd_diff:+.2f}, peak={em_a1['peak_date']} -> trough={em_a1['trough_date']})")
    print(f"0-tick slip: net=${em_a0['net']:+.2f} delta=${em_a0['net']-b0_m['net']:+.2f} max_dd=${em_a0['max_dd']:.2f} (dd_diff=${em_a0['max_dd']-b0_m['max_dd']:+.2f})")
    print("ALL:", score_deltas(dates, diff_a1, BOOT_SEED))
    print("RTH:", score_deltas(dates[is_rth], diff_a1[is_rth], BOOT_SEED + 1))
    print("GLX:", score_deltas(dates[~is_rth], diff_a1[~is_rth], BOOT_SEED + 2))
    print("H1 :", score_deltas(dates[dates <= H1_END], diff_a1[dates <= H1_END], BOOT_SEED + 3))
    print("H2 :", score_deltas(dates[dates >= H2_START], diff_a1[dates >= H2_START], BOOT_SEED + 4))
    print(f"Placebo Net: med=${np.median(plac_a_deltas):+.2f} pct={np.mean(plac_a_deltas <= obs_a_delta)*100:.1f}%")
    print(f"Placebo DD_diff: med=${np.median(plac_a_dds):+.2f} pct_better_dd={np.mean(plac_a_dds >= obs_a_dd_diff)*100:.1f}%")

    print('\n=== RECHECK B: FULL CAUSAL B0+T1_q75 CASCADE (1-MIN BAR OPEN) ===')
    print(f"1-tick slip: trades={em_b1['trades']} exits={len(mods_b1)} net=${em_b1['net']:+.2f} delta_nt=${obs_b_delta:+.2f} delta_incl_tell=${diff_b1_all.sum():+.2f} max_dd=${em_b1['max_dd']:.2f} (dd_diff=${obs_b_dd_diff:+.2f}, peak={em_b1['peak_date']} -> trough={em_b1['trough_date']})")
    print(f"0-tick slip: trades={em_b0['trades']} net=${em_b0['net']:+.2f} delta_incl_tell=${em_b0['net']-b0_m['net']:+.2f} max_dd=${em_b0['max_dd']:.2f} (dd_diff=${em_b0['max_dd']-b0_m['max_dd']:+.2f})")
    print("ALL:", score_deltas(dates, diff_b1_nt, BOOT_SEED + 540))
    print("RTH:", score_deltas(dates[is_rth], diff_b1_nt[is_rth], BOOT_SEED + 541))
    print("GLX:", score_deltas(dates[~is_rth], diff_b1_nt[~is_rth], BOOT_SEED + 542))
    print("H1 :", score_deltas(dates[dates <= H1_END], diff_b1_nt[dates <= H1_END], BOOT_SEED + 543))
    print("H2 :", score_deltas(dates[dates >= H2_START], diff_b1_nt[dates >= H2_START], BOOT_SEED + 544))
    print(f"Placebo Net: med=${np.median(plac_b_deltas):+.2f} pct={np.mean(plac_b_deltas <= obs_b_delta)*100:.1f}%")
    print(f"Placebo DD_diff: med=${np.median(plac_b_dds):+.2f} pct_better_dd={np.mean(plac_b_dds >= obs_b_dd_diff)*100:.1f}%")

    # Q1(b) SPLITS on Recheck A (direct exits) and Recheck B (cascade + direct)
    mdf_a = pd.DataFrame(mods_a1)
    mdf_a['month'] = mdf_a['eff_d'].str.slice(0, 7)
    print('\n=== Q1(b) RECHECK A (FIXED B0) BY MONTH ===')
    for m, g in mdf_a.groupby('month'):
        print(f"  {m}: N={len(g)} delta=${g['delta'].sum():+.2f} mean=${g['delta'].mean():+.2f} winners_cut={(g['orig_y']>0).sum()} losers_saved={(g['orig_y']<0).sum()}")

    print('\n=== Q1(b) RECHECK B (CASCADE) NET DELTA BY MONTH (incl cascade) ===')
    df_tmp = pd.DataFrame({'m': [str(d)[:7] for d in dates], 'd_nt': diff_b1_nt, 'd_all': diff_b1_all, 'b0': b0_pnl, 'b1': np.where(tk_b1, pnl_b1, 0.0)})
    for m, g in df_tmp.groupby('m'):
        print(f"  {m}: b0=${g['b0'].sum():+.2f} arm=${g['b1'].sum():+.2f} delta_nt=${g['d_nt'].sum():+.2f} delta_all=${g['d_all'].sum():+.2f}")

    zero_delta_mods = [m for m in mods_b1 if abs(m['delta']) < 1e-6]
    print(f"\nNote on Recheck B exit count ({len(mods_b1)} vs J110 327): zero-delta exits={len(zero_delta_mods)}")

    print('\n=== Q1(b) RECHECK A BY (SESS, FAMILY) ===')
    fam_rows = []
    for (sess, fam), g in mdf_a.groupby(['sess', 'family']):
        fam_rows.append((sess, fam, len(g), float(g['delta'].sum()), float(g['delta'].mean()), float(g['hold_min'].mean()), float(g['hold_saved_min'].mean())))
    fam_rows.sort(key=lambda x: -abs(x[3]))
    for sess, fam, cnt, td, md, hm, sm in fam_rows:
        flag = 'N>=20' if cnt >= 20 else 'THIN N<20'
        print(f"  {sess:3s} {fam:32s} N={cnt:3d} ({flag:9s}) delta=${td:+8.2f} mean=${md:+6.2f} avg_hold={hm:5.1f}m saved={sm:5.1f}m")

    # DD peak-to-trough analysis: which dates & trades drove B0's max DD vs T1_q75's DD cut?
    print('\n=== Q1(b) DRAWDOWN PEAK-TO-TROUGH ATTRIBUTION ===')
    b0_daily = b0_m['daily']
    a1_daily = em_a1['daily']
    b1_daily = em_b1['daily']
    b0_cum = b0_daily.cumsum()
    b0_peaks = b0_cum.cummax().clip(lower=0.0)
    b0_dd_curve = b0_peaks - b0_cum
    trough_d = str(b0_dd_curve.idxmax())
    peak_slice = b0_cum.loc[:trough_d]
    peak_val = float(peak_slice.max())
    peak_d = str(peak_slice.idxmax()) if peak_val > 0 else '2026-07-09'
    print(f"B0 Max DD window: peak={peak_d} (cum=${peak_val:+.2f}) -> trough={trough_d} (cum=${float(b0_cum.loc[trough_d]):+.2f}), DD=${float(b0_dd_curve.max()):.2f}")
    print(f"In B0 peak->trough window ({peak_d}..{trough_d}):")
    w_mask = (dates > peak_d) & (dates <= trough_d) if peak_val > 0 else (dates <= trough_d)
    print(f"  B0 net in window = ${b0_pnl[w_mask].sum():+.2f}")
    print(f"  Recheck A net in window = ${np.where(b0_taken, pnl_a1, 0.0)[w_mask].sum():+.2f} (delta=${diff_a1[w_mask].sum():+.2f})")
    print(f"  Recheck B net in window = ${np.where(tk_b1, pnl_b1, 0.0)[w_mask].sum():+.2f} (delta_nt=${diff_b1_nt[w_mask].sum():+.2f})")

    print('\nTop 12 largest positive stale-exit deltas in Recheck A (long-held losers saved):')
    top_pos = mdf_a.sort_values('delta', ascending=False).head(12)
    for r in top_pos.itertuples():
        in_win = '*' if ((r.eff_d > peak_d if peak_val > 0 else True) and r.eff_d <= trough_d) else ' '
        print(f" {in_win} id={r.id} {r.eff_d} {r.fired_at[11:16]} {r.sess} {r.setup_type:32s} hold={r.hold_min:5.1f}m X={r.x_min:5.1f}m orig=${r.orig_y:+7.2f} -> new=${r.new_y:+7.2f} (delta=${r.delta:+7.2f})")

    print('\nTop 8 largest negative stale-exit deltas in Recheck A (winners cut):')
    top_neg = mdf_a.sort_values('delta', ascending=True).head(8)
    for r in top_neg.itertuples():
        print(f"   id={r.id} {r.eff_d} {r.fired_at[11:16]} {r.sess} {r.setup_type:32s} hold={r.hold_min:5.1f}m X={r.x_min:5.1f}m orig=${r.orig_y:+7.2f} -> new=${r.new_y:+7.2f} (delta=${r.delta:+7.2f})")

    # Leave-top-K-trades-out DD sensitivity on Recheck A
    print('\nLeave-top-K-saved-trades-out sensitivity on Recheck A DD & Delta:')
    top_ids = top_pos['idx'].tolist()
    for k in (1, 3, 5, 10):
        p_test = pnl_a1.copy()
        for tidx in top_ids[:k]:
            p_test[tidx] = float(df.iloc[tidx]['y'])
        em_t = equity_metrics(dates, b0_taken, p_test)
        d_t = float(np.where(b0_taken & non_tell, p_test - df['y'].values, 0.0).sum())
        print(f"  Drop top {k:2d} saved trades: net=${em_t['net']:+.2f} delta=${d_t:+.2f} max_dd=${em_t['max_dd']:.2f} (dd_diff=${em_t['max_dd']-b0_m['max_dd']:+.2f})")


if __name__ == '__main__':
    main()
