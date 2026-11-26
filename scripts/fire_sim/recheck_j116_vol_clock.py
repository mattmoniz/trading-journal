#!/usr/bin/env python3
"""J116: Independent Recheck of Volatility-Clock Exit B_K20_M010.

Completely independent minimal implementation. Does NOT import:
  - scripts/fire_sim/sigma_time_engine.py
  - scripts/fire_sim/sigma_time_exit_analysis.py
  - scripts/fire_sim/time_in_trade_engine.py
  - scripts/fire_sim/flip_stale_engine.py

Uses only:
  - engine_b_ml.prepare_all_fires / assert_no_sealed_dates / load_env
  - tournament.simulate_book / DEFAULT_CHAMPION_SPEC / compute_blind_mask /
    compute_causal_unit_stats_by_day / build_sig_class_mix_map /
    compute_book_metrics / simulate_prop_eval
  - switch_day_replay.causal_scaled_floor / decision_time_for_session / resolve_data_path
  - price_bars_primary 1-minute NQ bars with BOTH bounds (cv-009)
  - Causal MTM/MFE (bars ts <= floor_min(t) - 1m, cv-118) & next-bar-open exits (cv-030)
  - $2/pt, $2.00 RT commission, 1-tick (0.25 pt) LIVE slippage.
"""
import argparse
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
NS_PER_MIN = 60_000_000_000
NS_PER_SEC = 1_000_000_000
BOOT_SEED = 20261125
PLACEBO_SEED_BASE = 20261126
N_BOOT = 2000
N_PLACEBO = 200


def load_bars_bounded(bar_start='2026-07-08 17:55:00', bar_end='2026-11-25 17:05:00'):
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
            SELECT ts, open::float AS open, high::float AS high, low::float AS low, close::float AS close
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
    bdf = bdf.drop_duplicates(subset=['ts'], keep='last').sort_values('ts').reset_index(drop=True)
    EB.assert_no_sealed_dates(bdf['ts'].dt.date.astype(str), label='bars')
    if (bdf['ts'].dt.date.astype(str) >= '2026-11-27').any():
        raise ValueError('Bar timestamp >= 2026-11-27 violates forward read ownership!')
    ts_ns = bdf['ts'].values.astype('datetime64[ns]').astype(np.int64)
    return build_bar_index(
        ts_ns,
        bdf['open'].values.astype(float),
        bdf['high'].values.astype(float),
        bdf['low'].values.astype(float),
        bdf['close'].values.astype(float),
    )


def build_bar_index(ts_ns, opens, highs, lows, closes):
    """Build bar arrays + prefix sum of consecutive 1-minute |close[i] - close[i-1]|."""
    ts_ns = np.asarray(ts_ns, dtype=np.int64)
    opens = np.asarray(opens, dtype=float)
    highs = np.asarray(highs, dtype=float)
    lows = np.asarray(lows, dtype=float)
    closes = np.asarray(closes, dtype=float)
    n = len(ts_ns)
    consec_abs_diff = np.zeros(n, dtype=float)
    if n >= 2:
        is_1m = (ts_ns[1:] - ts_ns[:-1]) == NS_PER_MIN
        consec_abs_diff[1:] = np.where(is_1m, np.abs(closes[1:] - closes[:-1]), 0.0)
    prefix_s = np.zeros(n + 1, dtype=float)
    prefix_s[1:] = np.cumsum(consec_abs_diff)
    return {
        'ts_ns': ts_ns,
        'open': opens,
        'high': highs,
        'low': lows,
        'close': closes,
        'consec_abs_diff': consec_abs_diff,
        'prefix_s': prefix_s,
    }


def path_sum_in_window(bar_idx, t_start_ns, t_end_inclusive_ns):
    """Sum |close[i]-close[i-1]| for consecutive 1m bars with t_start_ns <= bar.ts <= t_end_inclusive_ns."""
    ts_ns = bar_idx['ts_ns']
    i0 = int(np.searchsorted(ts_ns, t_start_ns, side='left'))
    i1 = int(np.searchsorted(ts_ns, t_end_inclusive_ns, side='right')) - 1
    if i1 <= i0:
        return 0.0
    # prefix_s[k+1] - prefix_s[j+1] sums consec_abs_diff[j+1 .. k]
    return float(bar_idx['prefix_s'][i1 + 1] - bar_idx['prefix_s'][i0 + 1])


def load_dataset():
    SD.WINDOW_END = WINDOW_END
    df = EB.prepare_all_fires(window_end=WINDOW_END)
    EB.assert_no_sealed_dates(df['eff_session_date'], label='eff_session_date')
    EB.assert_no_sealed_dates(df['session_date'], label='session_date')
    if (df['eff_session_date'].astype(str) >= '2026-11-27').any():
        raise ValueError('Fire eff_session_date >= 2026-11-27 violates forward read ownership!')
    df = df[
        (df['eff_session_date'].astype(str) >= WINDOW_START)
        & (df['eff_session_date'].astype(str) <= WINDOW_END)
    ].copy()
    blind = T.compute_blind_mask(df)
    df = df[~blind].copy()

    fp = SD.resolve_data_path('scratch/fire_sim/fires.parquet')
    fgeom = pd.read_parquet(fp, columns=['id', 'is_long', 'stop_level', 't1_level'])
    for col in ('is_long', 'stop_level', 't1_level'):
        if col in df.columns:
            df = df.drop(columns=[col])
    df = df.merge(fgeom, on='id', how='left')
    df['y'] = df['dollars_LIVE'].astype(float).fillna(0.0)
    df['style_group'] = np.where(
        df['bet_class'].astype(str).isin(['VALUE_FADE', 'GLOBEX_LEVEL']), 'FADE', 'CONT'
    )
    df = df.sort_values(['eff_session_date', 'fired_ts', 'id'], kind='mergesort').reset_index(drop=True)
    return df


def compute_causal_d_map(df, all_days, bar_idx):
    """Compute Option 1 causal denominator D(u, d) and median hold M(u, d) per (unit_dir, eff_session_date)."""
    filled = df['filled_LIVE'].fillna(False).astype(bool).values
    work = df[filled].copy()
    sd_base = (pd.to_datetime(work['eff_session_date']) - pd.Timedelta(hours=6)).values.astype('datetime64[ns]').astype(np.int64)
    t_ent_s = pd.to_numeric(work['t_entry_LIVE'], errors='coerce').values
    t_ex_s = pd.to_numeric(work['t_exit_LIVE'], errors='coerce').values
    valid = np.isfinite(t_ent_s) & np.isfinite(t_ex_s)
    work = work[valid].copy()
    sd_base = sd_base[valid]
    t_ent_s = t_ent_s[valid]
    t_ex_s = t_ex_s[valid]

    work['_entry_ns'] = sd_base + np.round(t_ent_s * NS_PER_SEC).astype(np.int64)
    work['_exit_ns_live'] = sd_base + np.round(t_ex_s * NS_PER_SEC).astype(np.int64)
    work['_exit_abs_ns'] = pd.to_datetime(work['exit_abs']).values.astype('datetime64[ns]').astype(np.int64)
    work['_hold_min'] = np.maximum(1.0 / 60.0, (t_ex_s - t_ent_s) / 60.0)
    work['_grp_key'] = work['style_group'].astype(str) + '|' + work['sess'].astype(str)

    # Precompute sorted arrays for group & session fallbacks
    grp_pool = {}
    for gk, gg in work.groupby('_grp_key', sort=False):
        gs = gg.sort_values('_exit_abs_ns')
        grp_pool[gk] = (gs['_exit_abs_ns'].values, gs['_entry_ns'].values, gs['_hold_min'].values)
    sess_pool = {}
    for sk, sg in work.groupby('sess', sort=False):
        ss = sg.sort_values('_exit_abs_ns')
        sess_pool[str(sk)] = (ss['_exit_abs_ns'].values, ss['_entry_ns'].values, ss['_hold_min'].values)

    d_map = {}
    for udir, ug in work.groupby('unit_dir', sort=False):
        sess = str(ug['sess'].iloc[0])
        gk = str(ug['_grp_key'].iloc[0])
        active_days = sorted(ug['eff_session_date'].astype(str).unique())
        by_day = {
            d: (
                dg['_exit_abs_ns'].values,
                dg['_entry_ns'].values,
                dg['_hold_min'].values,
            )
            for d, dg in ug.groupby(ug['eff_session_date'].astype(str), sort=True)
        }
        for d in sorted(set(active_days) | set(all_days)):
            dec_ns = int(SD.decision_time_for_session(d, sess).to_datetime64().astype('datetime64[ns]').astype(np.int64))
            prior = []
            for dp in active_days:
                if dp >= d:
                    break
                ex_arr, ent_arr, hm_arr = by_day[dp]
                m = ex_arr < dec_ns
                if m.any():
                    prior.append((int(m.sum()), ent_arr[m], hm_arr[m]))
            tail = prior[-60:]
            floor_n = int(SD.causal_scaled_floor([x[0] for x in tail], 10, k_scale=0.75, cap_val=20))
            if tail:
                u_ent = np.concatenate([x[1] for x in tail])
                u_hm = np.concatenate([x[2] for x in tail])
            else:
                u_ent = np.zeros(0, dtype=np.int64)
                u_hm = np.zeros(0, dtype=float)

            src = 'unit'
            if len(u_hm) >= floor_n:
                samp_ent, samp_hm = u_ent, u_hm
            else:
                g_ex, g_ent, g_hm = grp_pool.get(gk, (np.zeros(0, dtype=np.int64), np.zeros(0, dtype=np.int64), np.zeros(0, dtype=float)))
                gi = int(np.searchsorted(g_ex, dec_ns, side='left'))
                if gi >= 10:
                    samp_ent, samp_hm = g_ent[:gi], g_hm[:gi]
                    src = 'group'
                else:
                    s_ex, s_ent, s_hm = sess_pool.get(sess, (np.zeros(0, dtype=np.int64), np.zeros(0, dtype=np.int64), np.zeros(0, dtype=float)))
                    si = int(np.searchsorted(s_ex, dec_ns, side='left'))
                    if si >= 5:
                        samp_ent, samp_hm = s_ent[:si], s_hm[:si]
                        src = 'sess'
                    else:
                        samp_ent, samp_hm = None, None
                        src = 'none'

            if samp_hm is None or len(samp_hm) < 2:
                d_map[(str(udir), str(d))] = (None, None, src, 0)
                continue

            m_hold = max(1, int(round(float(np.median(samp_hm)))))
            cap_ns = dec_ns - NS_PER_MIN  # bar.ts < decision_time(d, sess)
            paths = []
            for ent_ns in samp_ent:
                # M_u,d-minute path sum strictly capped at bar.ts < dec_ns
                end_ns = min(int(ent_ns) + m_hold * NS_PER_MIN - 1, cap_ns)
                paths.append(path_sum_in_window(bar_idx, int(ent_ns), end_ns))
            d_val = float(np.median(paths)) if paths else 0.0
            if not math.isfinite(d_val) or d_val <= 0.0:
                d_map[(str(udir), str(d))] = (None, m_hold, src, len(samp_hm))
            else:
                d_map[(str(udir), str(d))] = (d_val, m_hold, src, len(samp_hm))
    return d_map


def precompute_trade_sigma_paths(df, bar_idx, d_map, k_values=(1.0, 1.5, 2.0, 2.5)):
    """For each filled non-AMT_TELL trade, walk bars causally and record first crossing at each k."""
    ts_ns = bar_idx['ts_ns']
    highs = bar_idx['high']
    lows = bar_idx['low']
    opens = bar_idx['open']
    diffs = bar_idx['consec_abs_diff']
    n_bars = len(ts_ns)

    sd_base = (pd.to_datetime(df['eff_session_date']) - pd.Timedelta(hours=6)).values.astype('datetime64[ns]').astype(np.int64)
    t_ent_s = pd.to_numeric(df['t_entry_LIVE'], errors='coerce').values
    t_ex_s = pd.to_numeric(df['t_exit_LIVE'], errors='coerce').values
    filled = df['filled_LIVE'].fillna(False).astype(bool).values
    entry_px = pd.to_numeric(df['entry_LIVE'], errors='coerce').values
    stop_px = pd.to_numeric(df['stop_level'], errors='coerce').values
    is_long = df['is_long'].fillna(-1).astype(int).values
    stypes = df['setup_type'].astype(str).values
    udirs = df['unit_dir'].astype(str).values
    dates = df['eff_session_date'].astype(str).values

    k_sorted = sorted(k_values)
    # Per row i: dict k -> crossing record or None
    crossings = [None] * len(df)

    for i in range(len(df)):
        if not filled[i] or stypes[i].startswith('AMT_TELL_') or stypes[i].startswith('VACUUM_EXP_'):
            continue
        if not (math.isfinite(t_ent_s[i]) and math.isfinite(t_ex_s[i]) and math.isfinite(entry_px[i]) and math.isfinite(stop_px[i])):
            continue
        side = 1 if is_long[i] == 1 else -1
        risk_pts = side * (float(entry_px[i]) - float(stop_px[i]))
        if risk_pts <= 0.0:
            continue
        d_info = d_map.get((udirs[i], dates[i]))
        if not d_info or d_info[0] is None:
            continue
        d_val = float(d_info[0])

        t_entry_ns = int(sd_base[i] + round(float(t_ent_s[i]) * NS_PER_SEC))
        t_exit_ns = int(sd_base[i] + round(float(t_ex_s[i]) * NS_PER_SEC))

        j = int(np.searchsorted(ts_ns, t_entry_ns, side='left'))
        if j >= n_bars:
            continue

        s_cum = 0.0
        mfe_pts = 0.0
        row_cross = {}
        k_idx = 0
        n_k = len(k_sorted)

        # Bar j is the first bar with ts >= t_entry_ns
        first_j = j
        while j < n_bars and k_idx < n_k:
            b_ts = int(ts_ns[j])
            exit_bar_target = b_ts + 2 * NS_PER_MIN
            if exit_bar_target >= t_exit_ns:
                break
            if j > first_j:
                s_cum += float(diffs[j])
            fav_bar = side * ((float(highs[j]) if side == 1 else float(lows[j])) - float(entry_px[i]))
            if fav_bar > mfe_pts:
                mfe_pts = fav_bar

            sigma_el = s_cum / d_val
            r_mfe = mfe_pts / risk_pts

            while k_idx < n_k and sigma_el >= k_sorted[k_idx]:
                # Resolve next bar open at/after b_ts + 2 min
                pos = int(np.searchsorted(ts_ns, exit_bar_target, side='left'))
                if pos < n_bars:
                    actual_exit_ns = int(ts_ns[pos])
                    if actual_exit_ns < t_exit_ns:
                        raw_open = float(opens[pos])
                        fill_px = raw_open - side * TICK
                        new_y = float(side * (fill_px - float(entry_px[i])) * DOLLARS_PER_POINT - COMMISSION_RT)
                        row_cross[k_sorted[k_idx]] = {
                            't_decision_ns': b_ts + NS_PER_MIN,
                            'trigger_min': ((b_ts + NS_PER_MIN) - t_entry_ns) / float(NS_PER_MIN),
                            'exit_ns': actual_exit_ns,
                            'hold_saved_min': (t_exit_ns - actual_exit_ns) / float(NS_PER_MIN),
                            'sigma_elapsed': sigma_el,
                            'r_mfe': r_mfe,
                            'mfe_pts': mfe_pts,
                            'risk_pts': risk_pts,
                            'd_val': d_val,
                            's_val': s_cum,
                            'raw_open': raw_open,
                            'new_y': new_y,
                        }
                k_idx += 1
            j += 1

        if row_cross:
            crossings[i] = row_cross
    return crossings


def eval_fixed_b0(df, b0_taken, crossings, k, m):
    """Evaluate (k, m) on the fixed B0 taken trade set (pure exit overlay)."""
    n = len(df)
    eff_pnl = df['y'].values.copy()
    mods = []
    for i in range(n):
        if not b0_taken[i]:
            continue
        rc = crossings[i]
        if not rc or k not in rc:
            continue
        cr = rc[k]
        if cr['r_mfe'] < m:
            orig_y = float(eff_pnl[i])
            eff_pnl[i] = cr['new_y']
            mods.append({
                'idx': i,
                'id': int(df.iloc[i]['id']),
                'eff_d': str(df.iloc[i]['eff_session_date']),
                'fired_at': str(df.iloc[i]['fired_at']),
                'sess': str(df.iloc[i]['sess']),
                'setup_type': str(df.iloc[i]['setup_type']),
                'family': str(df.iloc[i]['switching_family']),
                'unit_dir': str(df.iloc[i]['unit_dir']),
                'orig_y': orig_y,
                'new_y': cr['new_y'],
                'delta': cr['new_y'] - orig_y,
                'trigger_min': cr['trigger_min'],
                'hold_saved_min': cr['hold_saved_min'],
                'r_mfe': cr['r_mfe'],
                'sigma_elapsed': cr['sigma_elapsed'],
                'd_val': cr['d_val'],
                's_val': cr['s_val'],
            })
    return eff_pnl, mods


def eval_cascade_b0(df, day_mask_s2, sig_cls, crossings, k, m, exit_mask_override=None):
    """Causal B0 loop (S2 + off-for-day + $1k DLL + AMT_TELL exempt + VACUUM demoted) with vol-clock exit."""
    n = len(df)
    taken = np.zeros(n, dtype=bool)
    eff_pnl = np.zeros(n, dtype=float)
    eff_exit_ns = pd.to_datetime(df['exit_abs']).values.astype('datetime64[ns]').astype(np.int64)
    mods = []

    dates = df['eff_session_date'].astype(str).values
    fired_ns = pd.to_datetime(df['fired_ts']).values.astype('datetime64[ns]').astype(np.int64)
    orig_exit_ns = eff_exit_ns.copy()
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
            rc = crossings[i]
            cr = rc.get(k) if rc else None
            do_exit = False
            if cr is not None:
                if exit_mask_override is not None:
                    do_exit = bool(exit_mask_override[i])
                else:
                    do_exit = bool(cr['r_mfe'] < m)
            if do_exit:
                y_i = cr['new_y']
                ex_i = cr['exit_ns']
                mod = True
                mods.append({
                    'idx': i,
                    'id': int(ids[i]),
                    'eff_d': cur_d,
                    'fired_at': str(df.iloc[i]['fired_at']),
                    'sess': sess_arr[i],
                    'setup_type': st,
                    'family': fams[i],
                    'unit_dir': u,
                    'orig_y': float(ys[i]),
                    'new_y': y_i,
                    'delta': y_i - float(ys[i]),
                    'trigger_min': cr['trigger_min'],
                    'hold_saved_min': cr['hold_saved_min'],
                    'r_mfe': cr['r_mfe'],
                })

            taken[i] = True
            eff_pnl[i] = y_i
            eff_exit_ns[i] = ex_i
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
    return taken, eff_pnl, eff_exit_ns, mods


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


def score_deltas(dates, diff_arr, seed=BOOT_SEED):
    s = pd.Series(diff_arr).groupby(np.asarray(dates, dtype=str), sort=True).sum()
    act = s[np.abs(s.values) > 1e-9]
    total = float(s.sum())
    g = int(len(act))
    if g < 2:
        return {'n_dis_days': g, 'delta': round(total, 2), 'ci80': None, 'jk': None, 'p_boot': None}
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
        'ci95': [round(float(x), 2) for x in np.quantile(bsum, [0.025, 0.975])],
        'jk': round(jk, 2),
        'best_day': str(act.index[best_i]),
        'best_day_delta': round(float(vals[best_i]), 2),
        'p_boot': round(float((1 + np.sum(bsum <= 0.0)) / (N_BOOT + 1)), 4),
    }


def run_placebo(df, b0_taken, day_mask_s2, sig_cls, crossings, k, mods, b0_m, n_seeds=N_PLACEBO):
    """200-seed matched-count placebo on exact open-trade population reaching sigma_elapsed >= k."""
    dates = df['eff_session_date'].astype(str).values
    sess_arr = df['sess'].astype(str).values
    is_h2 = dates >= H2_START
    is_rth = sess_arr == 'RTH'
    non_tell = ~df['setup_type'].astype(str).str.startswith('AMT_TELL_').values
    b0_pnl = np.where(b0_taken, df['y'].values, 0.0)

    # Eligible B0 open trades at landmark k
    elig_indices = [
        i for i in range(len(df))
        if b0_taken[i] and non_tell[i] and crossings[i] is not None and k in crossings[i]
    ]
    mod_idx_set = {m['idx'] for m in mods}

    strata = {}
    strata_k = {}
    for h_lbl, h_cond in (('H1', False), ('H2', True)):
        for s_lbl in ('RTH', 'GLX'):
            pool = [i for i in elig_indices if (is_h2[i] == h_cond) and (sess_arr[i] == s_lbl)]
            cnt = sum(1 for i in pool if i in mod_idx_set)
            strata[(h_lbl, s_lbl)] = np.array(pool, dtype=int)
            strata_k[(h_lbl, s_lbl)] = cnt

    # Fixed B0 placebo distributions + Cascade B0 placebo distributions
    fix_all, fix_h2, fix_rth_h2, fix_glx_h2, fix_dd = [], [], [], [], []
    cas_all, cas_h2, cas_rth_h2, cas_glx_h2, cas_dd = [], [], [], [], []

    for s in range(n_seeds):
        rng = np.random.default_rng(PLACEBO_SEED_BASE + s * 1009)
        pick_mask = np.zeros(len(df), dtype=bool)
        for key, pool in strata.items():
            cnt = strata_k[key]
            if cnt > 0 and len(pool) >= cnt:
                chosen = rng.choice(pool, size=cnt, replace=False)
                pick_mask[chosen] = True

        # Fixed B0 placebo
        p_fix = df['y'].values.copy()
        for i in np.flatnonzero(pick_mask):
            p_fix[i] = crossings[i][k]['new_y']
        em_f = equity_metrics(dates, b0_taken, p_fix)
        d_f = np.where(b0_taken & non_tell, p_fix - df['y'].values, 0.0)
        fix_all.append(float(d_f.sum()))
        fix_h2.append(float(d_f[is_h2].sum()))
        fix_rth_h2.append(float(d_f[is_h2 & is_rth].sum()))
        fix_glx_h2.append(float(d_f[is_h2 & ~is_rth].sum()))
        fix_dd.append(em_f['max_dd'] - b0_m['max_dd'])

        # Cascade B0 placebo
        tk_c, p_cas, _, _ = eval_cascade_b0(
            df, day_mask_s2, sig_cls, crossings, k, m=0.10, exit_mask_override=pick_mask
        )
        em_c = equity_metrics(dates, tk_c, p_cas)
        d_c = np.where(non_tell, np.where(tk_c, p_cas, 0.0) - b0_pnl, 0.0)
        cas_all.append(float(d_c.sum()))
        cas_h2.append(float(d_c[is_h2].sum()))
        cas_rth_h2.append(float(d_c[is_h2 & is_rth].sum()))
        cas_glx_h2.append(float(d_c[is_h2 & ~is_rth].sum()))
        cas_dd.append(em_c['max_dd'] - b0_m['max_dd'])

    return {
        'eligible_counts': {f'{k_[0]}_{k_[1]}': len(v) for k_, v in strata.items()},
        'matched_counts': {f'{k_[0]}_{k_[1]}': int(v) for k_, v in strata_k.items()},
        'fixed': {
            'all': np.array(fix_all), 'h2': np.array(fix_h2),
            'rth_h2': np.array(fix_rth_h2), 'glx_h2': np.array(fix_glx_h2),
            'dd': np.array(fix_dd),
        },
        'cascade': {
            'all': np.array(cas_all), 'h2': np.array(cas_h2),
            'rth_h2': np.array(cas_rth_h2), 'glx_h2': np.array(cas_glx_h2),
            'dd': np.array(cas_dd),
        },
    }


def run_causality_tests():
    """Verify zero lookahead in S(t), R_mfe(t), and D(u, d) via synthetic poison tests."""
    base = pd.Timestamp('2026-09-01 10:00:00')
    ts = np.array([int((base + pd.Timedelta(minutes=i)).to_datetime64().astype('datetime64[ns]').astype(np.int64)) for i in range(10)])
    closes1 = np.array([20000.0, 20002.0, 20005.0, 20001.0, 20004.0, 20006.0, 20007.0, 20008.0, 20009.0, 20010.0])
    closes2 = closes1.copy()
    closes2[5:] += 500.0  # poison bars at/after 10:05:00
    bi1 = build_bar_index(ts, closes1, closes1 + 1, closes1 - 1, closes1)
    bi2 = build_bar_index(ts, closes2, closes2 + 1, closes2 - 1, closes2)
    t_dec_ns = int((base + pd.Timedelta(minutes=5)).to_datetime64().astype('datetime64[ns]').astype(np.int64))
    t_cut_ns = t_dec_ns - NS_PER_MIN  # floor_min(t) - 1m = 10:04:00
    s1 = path_sum_in_window(bi1, ts[0], t_cut_ns)
    s2 = path_sum_in_window(bi2, ts[0], t_cut_ns)
    assert abs(s1 - s2) < 1e-9, f'Lookahead in path_sum_in_window: {s1} vs {s2}'
    assert abs(s1 - (2.0 + 3.0 + 4.0 + 3.0)) < 1e-9, f'Unexpected path sum {s1}'
    # Also test gap skipping: missing 10:02 bar
    ts_gap = np.delete(ts, 2)
    c_gap = np.delete(closes1, 2)
    bi_gap = build_bar_index(ts_gap, c_gap, c_gap, c_gap, c_gap)
    s_gap = path_sum_in_window(bi_gap, ts[0], t_cut_ns)
    # Only (0->1: 2.0) and (3->4: 3.0) are consecutive 1-min pairs!
    assert abs(s_gap - 5.0) < 1e-9, f'Gap skip failed: {s_gap}'
    print('CAUSALITY_SELF_TEST: PASS (lookahead poison + 1-min gap skip)')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=os.path.join(ROOT, 'reports', 'j116_vol_clock_recheck_2026-11-26.json'))
    args = ap.parse_args()

    run_causality_tests()
    df = load_dataset()
    bar_idx = load_bars_bounded()
    all_days = sorted(df['eff_session_date'].astype(str).unique().tolist())

    unit_stats = T.compute_causal_unit_stats_by_day(df, all_days, prop_risk_limit=T.PROP_RISK_LIMIT_USD)
    sig_class_map = T.build_sig_class_mix_map(df)
    b0_taken, _ = T.simulate_book(df, all_days, T.DEFAULT_CHAMPION_SPEC, unit_stats, sig_class_map=sig_class_map, return_reasons=True)
    day_mask_s2, _ = T._compute_day_gate_and_reasons(df, all_days, 's2', None)
    sig_cls = [sig_class_map.get(int(fid), 'NEUTRAL') for fid in df['id'].astype(int).values]

    dates = df['eff_session_date'].astype(str).values
    is_rth = df['sess'].astype(str).values == 'RTH'
    is_h1 = dates <= H1_END
    is_h2 = dates >= H2_START
    non_tell = ~df['setup_type'].astype(str).str.startswith('AMT_TELL_').values
    b0_pnl = np.where(b0_taken, df['y'].values, 0.0)
    b0_m = equity_metrics(dates, b0_taken, df['y'].values)
    b0_prop = T.simulate_prop_eval(df, b0_taken)

    print(f"DATASET: clean_non_blind={len(df)} sessions={len(all_days)}")
    print(f"B0 BASELINE: trades={b0_m['trades']} net=${b0_m['net']:+.2f} max_dd=${b0_m['max_dd']:.2f} ({b0_m['peak_date']}->{b0_m['trough_date']})")

    d_map = compute_causal_d_map(df, all_days, bar_idx)
    crossings = precompute_trade_sigma_paths(df, bar_idx, d_map, k_values=(1.0, 1.5, 2.0, 2.5))

    # 1. Primary rule B_K20_M010 (both Fixed B0 and Cascade B0)
    pnl_fix, mods_fix = eval_fixed_b0(df, b0_taken, crossings, k=2.0, m=0.10)
    em_fix = equity_metrics(dates, b0_taken, pnl_fix)
    diff_fix = np.where(b0_taken & non_tell, pnl_fix - df['y'].values, 0.0)

    tk_cas, pnl_cas, ex_cas, mods_cas = eval_cascade_b0(df, day_mask_s2, sig_cls, crossings, k=2.0, m=0.10)
    em_cas = equity_metrics(dates, tk_cas, pnl_cas)
    diff_cas_all = np.where(tk_cas, pnl_cas, 0.0) - b0_pnl
    diff_cas_nt = np.where(non_tell, diff_cas_all, 0.0)

    # Prop eval on cascade arm (with updated exit_abs & y)
    df_prop = df.copy()
    df_prop['y'] = np.where(tk_cas, pnl_cas, df['y'].values)
    df_prop['exit_abs'] = pd.to_datetime(ex_cas)
    prop_cas = T.simulate_prop_eval(df_prop, tk_cas)

    def summarize_mods(mods):
        h1_n = sum(1 for x in mods if x['eff_d'] <= H1_END)
        h2_n = sum(1 for x in mods if x['eff_d'] >= H2_START)
        w_cut = [x for x in mods if x['orig_y'] > 0]
        l_sav = [x for x in mods if x['orig_y'] < 0]
        zero_y = [x for x in mods if x['orig_y'] == 0]
        return {
            'total': len(mods), 'h1': h1_n, 'h2': h2_n,
            'med_trig_min': round(float(np.median([x['trigger_min'] for x in mods])), 2) if mods else None,
            'avg_saved_min': round(float(np.mean([x['hold_saved_min'] for x in mods])), 2) if mods else None,
            'winners_cut_n': len(w_cut),
            'winners_cut_cost': round(float(-sum(x['delta'] for x in w_cut)), 2),
            'losers_saved_n': len(l_sav),
            'losers_saved_gain': round(float(sum(x['delta'] for x in l_sav)), 2),
            'zero_orig_n': len(zero_y),
            'ids': [x['id'] for x in mods],
        }

    s_fix = summarize_mods(mods_fix)
    s_cas = summarize_mods(mods_cas)

    print('\n=== PRIMARY B_K20_M010: FIXED B0 vs CASCADE B0 ===')
    print(f"Fixed B0  : exits={s_fix['total']} ({s_fix['h1']}/{s_fix['h2']}) med_trig={s_fix['med_trig_min']}m avg_saved={s_fix['avg_saved_min']}m net=${em_fix['net']:+.2f} delta=${diff_fix.sum():+.2f} max_dd=${em_fix['max_dd']:.2f} (dd_diff=${em_fix['max_dd']-b0_m['max_dd']:+.2f})")
    print(f"  Winners cut: {s_fix['winners_cut_n']} (-${s_fix['winners_cut_cost']:.2f}) | Losers saved: {s_fix['losers_saved_n']} (+${s_fix['losers_saved_gain']:.2f})")
    print(f"  Fixed H1: {score_deltas(dates[is_h1], diff_fix[is_h1], BOOT_SEED)} | H2: {score_deltas(dates[is_h2], diff_fix[is_h2], BOOT_SEED)}")
    print(f"  Fixed RTH: {score_deltas(dates[is_rth], diff_fix[is_rth], BOOT_SEED)} | GLX: {score_deltas(dates[~is_rth], diff_fix[~is_rth], BOOT_SEED)}")

    print(f"Cascade B0: exits={s_cas['total']} ({s_cas['h1']}/{s_cas['h2']}) med_trig={s_cas['med_trig_min']}m avg_saved={s_cas['avg_saved_min']}m trades={em_cas['trades']} net=${em_cas['net']:+.2f} delta_nt=${diff_cas_nt.sum():+.2f} delta_all=${diff_cas_all.sum():+.2f} max_dd=${em_cas['max_dd']:.2f} (dd_diff=${em_cas['max_dd']-b0_m['max_dd']:+.2f})")
    print(f"  Winners cut: {s_cas['winners_cut_n']} (-${s_cas['winners_cut_cost']:.2f}) | Losers saved: {s_cas['losers_saved_n']} (+${s_cas['losers_saved_gain']:.2f})")
    print(f"  Cascade ALL: {score_deltas(dates, diff_cas_nt, BOOT_SEED)}")
    print(f"  Cascade H1 : {score_deltas(dates[is_h1], diff_cas_nt[is_h1], BOOT_SEED)}")
    print(f"  Cascade H2 : {score_deltas(dates[is_h2], diff_cas_nt[is_h2], BOOT_SEED)}")
    print(f"  Cascade RTH: {score_deltas(dates[is_rth], diff_cas_nt[is_rth], BOOT_SEED)}")
    print(f"  Cascade GLX: {score_deltas(dates[~is_rth], diff_cas_nt[~is_rth], BOOT_SEED)}")
    print(f"  Prop Eval  : net=${prop_cas['net']:+.2f} (diff=${prop_cas['net']-b0_prop['net']:+.2f}) dd=${prop_cas['max_trailing_dd']:.2f} (diff=${prop_cas['max_trailing_dd']-b0_prop['max_trailing_dd']:+.2f}) passes={prop_cas['passes']} busts={prop_cas['busts']}")

    # Inspect cascade differences between Fixed B0 and Cascade B0
    chg_rows = np.flatnonzero((tk_cas != b0_taken) | (np.abs(np.where(tk_cas, pnl_cas, 0.0) - b0_pnl) > 1e-6))
    fix_ids = {x['id'] for x in mods_fix}
    cas_ids = {x['id'] for x in mods_cas}
    print(f"\nCascade changed rows total={len(chg_rows)}, direct_fix={len(fix_ids)}, direct_cas={len(cas_ids)}, only_fix={fix_ids-cas_ids}, only_cas={cas_ids-fix_ids}")
    for idx_c in chg_rows:
        fid = int(df.iloc[idx_c]['id'])
        if fid not in cas_ids:
            print(f"  CASCADE EXTRA ROW id={fid} {df.iloc[idx_c]['eff_session_date']} {df.iloc[idx_c]['sess']} {df.iloc[idx_c]['setup_type']} b0_taken={b0_taken[idx_c]} cas_taken={tk_cas[idx_c]} y={df.iloc[idx_c]['y']:+.2f}")

    # 2. Robustness grid: k in {1.5, 2.0, 2.5} x m in {0.05, 0.10, 0.15}
    print('\n=== ROBUSTNESS GRID: k in {1.5, 2.0, 2.5} x m in {0.05, 0.10, 0.15} ===')
    grid_res = {}
    for kv in (1.5, 2.0, 2.5):
        for mv in (0.05, 0.10, 0.15):
            pf, mf = eval_fixed_b0(df, b0_taken, crossings, k=kv, m=mv)
            emf = equity_metrics(dates, b0_taken, pf)
            df_v = np.where(b0_taken & non_tell, pf - df['y'].values, 0.0)
            tkc, pc, _, mc = eval_cascade_b0(df, day_mask_s2, sig_cls, crossings, k=kv, m=mv)
            emc = equity_metrics(dates, tkc, pc)
            dc_nt = np.where(non_tell, np.where(tkc, pc, 0.0) - b0_pnl, 0.0)
            key = f'k{kv:.1f}_m{mv:.2f}'
            grid_res[key] = {
                'k': kv, 'm': mv,
                'fixed_exits': len(mf), 'fixed_h1': sum(1 for x in mf if x['eff_d'] <= H1_END), 'fixed_h2': sum(1 for x in mf if x['eff_d'] >= H2_START),
                'fixed_delta': round(float(df_v.sum()), 2),
                'fixed_h1_delta': round(float(df_v[is_h1].sum()), 2),
                'fixed_h2_delta': round(float(df_v[is_h2].sum()), 2),
                'fixed_dd_diff': round(float(emf['max_dd'] - b0_m['max_dd']), 2),
                'cas_exits': len(mc), 'cas_h1': sum(1 for x in mc if x['eff_d'] <= H1_END), 'cas_h2': sum(1 for x in mc if x['eff_d'] >= H2_START),
                'cas_delta_nt': round(float(dc_nt.sum()), 2),
                'cas_h1_delta': round(float(dc_nt[is_h1].sum()), 2),
                'cas_h2_delta': round(float(dc_nt[is_h2].sum()), 2),
                'cas_rth_delta': round(float(dc_nt[is_rth].sum()), 2),
                'cas_glx_delta': round(float(dc_nt[~is_rth].sum()), 2),
                'cas_dd_diff': round(float(emc['max_dd'] - b0_m['max_dd']), 2),
            }
            gr = grid_res[key]
            print(f"  {key}: Fix[N={gr['fixed_exits']:3d}({gr['fixed_h1']:2d}/{gr['fixed_h2']:2d}) d=${gr['fixed_delta']:+7.2f} H1=${gr['fixed_h1_delta']:+7.2f} H2=${gr['fixed_h2_delta']:+7.2f} dd={gr['fixed_dd_diff']:+7.2f}] | Cas[N={gr['cas_exits']:3d} d=${gr['cas_delta_nt']:+7.2f} H1=${gr['cas_h1_delta']:+7.2f} H2=${gr['cas_h2_delta']:+7.2f} RTH=${gr['cas_rth_delta']:+7.2f} GLX=${gr['cas_glx_delta']:+7.2f} dd={gr['cas_dd_diff']:+7.2f}]")

    # Per-month, per-family, big trades (> $500), leave-top-3-out on Fixed B0 and Cascade B0 for B_K20_M010
    mdf = pd.DataFrame(mods_fix)
    mdf['month'] = mdf['eff_d'].str.slice(0, 7)
    print('\n=== PER-MONTH BREAKDOWN (B_K20_M010) ===')
    df_mo = pd.DataFrame({
        'month': pd.Series(dates).str.slice(0, 7),
        'd_fix': diff_fix,
        'd_cas_nt': diff_cas_nt,
        'd_cas_all': diff_cas_all,
    })
    mo_counts = mdf.groupby('month').size().to_dict()
    monthly_out = {}
    for mo, g in df_mo.groupby('month', sort=True):
        cnt = int(mo_counts.get(mo, 0))
        monthly_out[mo] = {
            'exits': cnt,
            'fixed_delta': round(float(g['d_fix'].sum()), 2),
            'cas_delta_nt': round(float(g['d_cas_nt'].sum()), 2),
            'cas_delta_all': round(float(g['d_cas_all'].sum()), 2),
        }
        print(f"  {mo}: exits={cnt:2d} fixed=${monthly_out[mo]['fixed_delta']:+8.2f} cas_nt=${monthly_out[mo]['cas_delta_nt']:+8.2f} cas_all=${monthly_out[mo]['cas_delta_all']:+8.2f}")

    print('\n=== PER-FAMILY BREAKDOWN (Fixed B0 direct exits, B_K20_M010) ===')
    fam_out = []
    for (sess, fam), g in mdf.groupby(['sess', 'family']):
        row_f = {
            'sess': sess, 'family': fam, 'n': int(len(g)),
            'delta': round(float(g['delta'].sum()), 2),
            'mean': round(float(g['delta'].mean()), 2),
            'w_cut': int((g['orig_y'] > 0).sum()),
            'l_sav': int((g['orig_y'] < 0).sum()),
        }
        fam_out.append(row_f)
    fam_out.sort(key=lambda x: -abs(x['delta']))
    for r in fam_out:
        flag = 'N>=20' if r['n'] >= 20 else 'THIN N<20'
        print(f"  {r['sess']:3s} {r['family']:32s} N={r['n']:2d} ({flag:9s}) delta=${r['delta']:+8.2f} mean=${r['mean']:+7.2f} w_cut={r['w_cut']} l_sav={r['l_sav']}")

    print('\n=== SINGLE TRADES WITH |delta| > $500 (B_K20_M010) ===')
    big_trades = mdf[mdf['delta'].abs() > 500.0].sort_values('delta', ascending=False)
    for r in big_trades.itertuples():
        print(f"  id={r.id} {r.eff_d} {r.fired_at[11:16]} {r.sess} {r.setup_type:32s} orig=${r.orig_y:+7.2f} -> new=${r.new_y:+7.2f} delta=${r.delta:+7.2f} (trig={r.trigger_min:.1f}m, r_mfe={r.r_mfe:.3f})")

    print('\n=== TOP 10 POSITIVE & TOP 5 NEGATIVE EXITS (Fixed B0) ===')
    for r in mdf.sort_values('delta', ascending=False).head(10).itertuples():
        print(f"  + id={r.id} {r.eff_d} {r.sess} {r.setup_type:32s} orig=${r.orig_y:+7.2f} new=${r.new_y:+7.2f} delta=${r.delta:+7.2f}")
    for r in mdf.sort_values('delta', ascending=True).head(5).itertuples():
        print(f"  - id={r.id} {r.eff_d} {r.sess} {r.setup_type:32s} orig=${r.orig_y:+7.2f} new=${r.new_y:+7.2f} delta=${r.delta:+7.2f}")

    # Leave-top-3-trades-out (both Fixed B0 and Cascade B0)
    top3_idx = mdf.sort_values('delta', ascending=False).head(3)['idx'].tolist()
    top3_ids = mdf.sort_values('delta', ascending=False).head(3)['id'].tolist()
    p_l3_fix = pnl_fix.copy()
    for tidx in top3_idx:
        p_l3_fix[tidx] = float(df.iloc[tidx]['y'])
    em_l3_fix = equity_metrics(dates, b0_taken, p_l3_fix)
    d_l3_fix = np.where(b0_taken & non_tell, p_l3_fix - df['y'].values, 0.0)

    keep_mask_l3 = np.array([
        (crossings[i] is not None and 2.0 in crossings[i] and crossings[i][2.0]['r_mfe'] < 0.10 and i not in top3_idx)
        for i in range(len(df))
    ], dtype=bool)
    tk_l3_cas, p_l3_cas, _, mods_l3_cas = eval_cascade_b0(
        df, day_mask_s2, sig_cls, crossings, k=2.0, m=0.10, exit_mask_override=keep_mask_l3
    )
    em_l3_cas = equity_metrics(dates, tk_l3_cas, p_l3_cas)
    d_l3_cas = np.where(non_tell, np.where(tk_l3_cas, p_l3_cas, 0.0) - b0_pnl, 0.0)

    print('\n=== LEAVE-TOP-3-TRADES-OUT (B_K20_M010) ===')
    print(f"  Dropped trade IDs: {top3_ids} (sum of 3 deltas = ${mdf.sort_values('delta', ascending=False).head(3)['delta'].sum():+.2f})")
    print(f"  Fixed B0 L3O  : delta=${d_l3_fix.sum():+.2f} (H1=${d_l3_fix[is_h1].sum():+.2f}, H2=${d_l3_fix[is_h2].sum():+.2f}, RTH=${d_l3_fix[is_rth].sum():+.2f}, GLX=${d_l3_fix[~is_rth].sum():+.2f}) max_dd=${em_l3_fix['max_dd']:.2f} (dd_diff=${em_l3_fix['max_dd']-b0_m['max_dd']:+.2f})")
    print(f"  Cascade B0 L3O: delta_nt=${d_l3_cas.sum():+.2f} (H1=${d_l3_cas[is_h1].sum():+.2f}, H2=${d_l3_cas[is_h2].sum():+.2f}, RTH=${d_l3_cas[is_rth].sum():+.2f}, GLX=${d_l3_cas[~is_rth].sum():+.2f}) max_dd=${em_l3_cas['max_dd']:.2f} (dd_diff=${em_l3_cas['max_dd']-b0_m['max_dd']:+.2f})")

    # 3. 200-seed matched-count random-exit placebo
    print('\n=== 200-SEED MATCHED-COUNT RANDOM-EXIT PLACEBO ===')
    plac = run_placebo(df, b0_taken, day_mask_s2, sig_cls, crossings, k=2.0, mods=mods_fix, b0_m=b0_m, n_seeds=N_PLACEBO)
    print(f"  Eligible open-trade pool at sigma>=2.0: {plac['eligible_counts']}")
    print(f"  Matched exit counts (H1/H2 x RTH/GLX) : {plac['matched_counts']}")

    obs_fix_all = float(diff_fix.sum())
    obs_fix_h2 = float(diff_fix[is_h2].sum())
    obs_fix_rth_h2 = float(diff_fix[is_h2 & is_rth].sum())
    obs_fix_glx_h2 = float(diff_fix[is_h2 & ~is_rth].sum())
    obs_fix_dd = em_fix['max_dd'] - b0_m['max_dd']

    obs_cas_all = float(diff_cas_nt.sum())
    obs_cas_h2 = float(diff_cas_nt[is_h2].sum())
    obs_cas_rth_h2 = float(diff_cas_nt[is_h2 & is_rth].sum())
    obs_cas_glx_h2 = float(diff_cas_nt[is_h2 & ~is_rth].sum())
    obs_cas_dd = em_cas['max_dd'] - b0_m['max_dd']

    pf = plac['fixed']
    pc = plac['cascade']
    print(f"  Fixed Placebo   : ALL med=${np.median(pf['all']):+.2f} pct={np.mean(pf['all'] <= obs_fix_all)*100:.1f}% | H2 med=${np.median(pf['h2']):+.2f} pct={np.mean(pf['h2'] <= obs_fix_h2)*100:.1f}% | RTH_H2 pct={np.mean(pf['rth_h2'] <= obs_fix_rth_h2)*100:.1f}% | GLX_H2 pct={np.mean(pf['glx_h2'] <= obs_fix_glx_h2)*100:.1f}%")
    print(f"  Fixed Placebo DD: med=${np.median(pf['dd']):+.2f} min=${np.min(pf['dd']):+.2f} max=${np.max(pf['dd']):+.2f} pct_beats={np.mean(pf['dd'] > obs_fix_dd)*100:.1f}% ({int(np.sum(pf['dd'] > obs_fix_dd))}/{N_PLACEBO} strictly worse DD than rule, ties={int(np.sum(pf['dd'] == obs_fix_dd))})")
    print(f"  Cascade Placebo   : ALL med=${np.median(pc['all']):+.2f} pct={np.mean(pc['all'] <= obs_cas_all)*100:.1f}% | H2 med=${np.median(pc['h2']):+.2f} pct={np.mean(pc['h2'] <= obs_cas_h2)*100:.1f}% | RTH_H2 pct={np.mean(pc['rth_h2'] <= obs_cas_rth_h2)*100:.1f}% | GLX_H2 pct={np.mean(pc['glx_h2'] <= obs_cas_glx_h2)*100:.1f}%")
    print(f"  Cascade Placebo DD: med=${np.median(pc['dd']):+.2f} min=${np.min(pc['dd']):+.2f} max=${np.max(pc['dd']):+.2f} pct_beats={np.mean(pc['dd'] > obs_cas_dd)*100:.1f}% ({int(np.sum(pc['dd'] > obs_cas_dd))}/{N_PLACEBO} strictly worse DD than rule, ties={int(np.sum(pc['dd'] == obs_cas_dd))})")

    out_payload = {
        'b0_baseline': {k_: v_ for k_, v_ in b0_m.items() if k_ != 'daily'},
        'b0_prop': {k_: v_ for k_, v_ in b0_prop.items() if k_ != 'curve'},
        'fixed_b0': {
            'summary': s_fix,
            'net': em_fix['net'],
            'max_dd': em_fix['max_dd'],
            'dd_diff': round(em_fix['max_dd'] - b0_m['max_dd'], 2),
            'all': score_deltas(dates, diff_fix, BOOT_SEED),
            'h1': score_deltas(dates[is_h1], diff_fix[is_h1], BOOT_SEED),
            'h2': score_deltas(dates[is_h2], diff_fix[is_h2], BOOT_SEED),
            'rth': score_deltas(dates[is_rth], diff_fix[is_rth], BOOT_SEED),
            'glx': score_deltas(dates[~is_rth], diff_fix[~is_rth], BOOT_SEED),
            'mods': mods_fix,
        },
        'cascade_b0': {
            'summary': s_cas,
            'trades': em_cas['trades'],
            'net': em_cas['net'],
            'max_dd': em_cas['max_dd'],
            'dd_diff': round(em_cas['max_dd'] - b0_m['max_dd'], 2),
            'delta_incl_tell_cascade': round(float(diff_cas_all.sum()), 2),
            'n_changed_rows': int(len(chg_rows)),
            'all': score_deltas(dates, diff_cas_nt, BOOT_SEED),
            'h1': score_deltas(dates[is_h1], diff_cas_nt[is_h1], BOOT_SEED),
            'h2': score_deltas(dates[is_h2], diff_cas_nt[is_h2], BOOT_SEED),
            'rth': score_deltas(dates[is_rth], diff_cas_nt[is_rth], BOOT_SEED),
            'glx': score_deltas(dates[~is_rth], diff_cas_nt[~is_rth], BOOT_SEED),
            'prop_eval': {k_: v_ for k_, v_ in prop_cas.items() if k_ != 'curve'},
            'mods': mods_cas,
        },
        'robustness_grid': grid_res,
        'monthly': monthly_out,
        'families': fam_out,
        'leave_top3_out': {
            'dropped_ids': top3_ids,
            'fixed_delta': round(float(d_l3_fix.sum()), 2),
            'fixed_h1': round(float(d_l3_fix[is_h1].sum()), 2),
            'fixed_h2': round(float(d_l3_fix[is_h2].sum()), 2),
            'fixed_dd_diff': round(em_l3_fix['max_dd'] - b0_m['max_dd'], 2),
            'cas_delta_nt': round(float(d_l3_cas.sum()), 2),
            'cas_h1': round(float(d_l3_cas[is_h1].sum()), 2),
            'cas_h2': round(float(d_l3_cas[is_h2].sum()), 2),
            'cas_dd_diff': round(em_l3_cas['max_dd'] - b0_m['max_dd'], 2),
        },
        'placebo': {
            'eligible_counts': plac['eligible_counts'],
            'matched_counts': plac['matched_counts'],
            'fixed': {
                'all_med': round(float(np.median(pf['all'])), 2),
                'all_pct': round(float(np.mean(pf['all'] <= obs_fix_all) * 100), 1),
                'h2_med': round(float(np.median(pf['h2'])), 2),
                'h2_pct': round(float(np.mean(pf['h2'] <= obs_fix_h2) * 100), 1),
                'rth_h2_pct': round(float(np.mean(pf['rth_h2'] <= obs_fix_rth_h2) * 100), 1),
                'glx_h2_pct': round(float(np.mean(pf['glx_h2'] <= obs_fix_glx_h2) * 100), 1),
                'dd_med': round(float(np.median(pf['dd'])), 2),
                'dd_min': round(float(np.min(pf['dd'])), 2),
                'dd_max': round(float(np.max(pf['dd'])), 2),
                'dd_beats_count': int(np.sum(pf['dd'] > obs_fix_dd)),
                'dd_ties_count': int(np.sum(pf['dd'] == obs_fix_dd)),
                'dd_beats_pct': round(float(np.mean(pf['dd'] >= obs_fix_dd) * 100), 1),
            },
            'cascade': {
                'all_med': round(float(np.median(pc['all'])), 2),
                'all_pct': round(float(np.mean(pc['all'] <= obs_cas_all) * 100), 1),
                'h2_med': round(float(np.median(pc['h2'])), 2),
                'h2_pct': round(float(np.mean(pc['h2'] <= obs_cas_h2) * 100), 1),
                'rth_h2_pct': round(float(np.mean(pc['rth_h2'] <= obs_cas_rth_h2) * 100), 1),
                'glx_h2_pct': round(float(np.mean(pc['glx_h2'] <= obs_cas_glx_h2) * 100), 1),
                'dd_med': round(float(np.median(pc['dd'])), 2),
                'dd_min': round(float(np.min(pc['dd'])), 2),
                'dd_max': round(float(np.max(pc['dd'])), 2),
                'dd_beats_count': int(np.sum(pc['dd'] > obs_cas_dd)),
                'dd_ties_count': int(np.sum(pc['dd'] == obs_cas_dd)),
                'dd_beats_pct': round(float(np.mean(pc['dd'] >= obs_cas_dd) * 100), 1),
            },
        },
    }
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, 'w') as f:
        json.dump(out_payload, f, indent=2)
    print(f"\nSaved JSON to {args.out}")


if __name__ == '__main__':
    main()
