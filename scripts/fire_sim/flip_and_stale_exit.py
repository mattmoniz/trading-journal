#!/usr/bin/env python3
"""J110: Flip-on-Opposite-Fire & Causal Stale-Trade Time-Stop Exits (Explore, History Only).

Prereg: docs/FLIP_AND_STALE_EXIT_PREREG_20261126.md
Family: flip_stale_exit_20261126 (Look 561, Register row 192)
Window: 2026-07-09..2026-11-25 (fire_sim LIVE fills, 1 MNQ, $2/pt, $2 RT; sealed & blind masked).
AMT_TELL stays on its frozen rules: reported separately, never mixed into pooled verdict.

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/flip_and_stale_exit.py
"""
import argparse
import datetime as dt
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
import flip_stale_engine as FSE  # noqa: E402
import intraday_brakes as ib  # noqa: E402
import switch_day_replay as SD  # noqa: E402
import tournament as T  # noqa: E402

WINDOW_START = '2026-07-09'
WINDOW_END = '2026-11-25'
H1_END = '2026-10-10'
H2_START = '2026-10-13'
QUANTILES = (0.50, 0.75, 0.90)
N_BOOT = 2000
N_PLACEBO_SEEDS = 200
BOOT_SEED = 20261126
PLACEBO_SEED_T1 = 20261126
PLACEBO_SEED_T2 = 20261226
MIN_N = 20
ALPHA_HOLM = 0.10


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


def _load_bars_from_pg(bar_start='2026-06-15', bar_end='2026-11-26 23:59:59'):
    e = EB.load_env()
    conn = psycopg2.connect(
        host=e.get('DB_HOST', 'localhost'),
        port=int(e.get('DB_PORT', 5432)),
        dbname=e['DB_NAME'],
        user=e['DB_USER'],
        password=e['DB_PASSWORD'],
    )
    try:
        bars_df = pd.read_sql(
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
    bars_df['ts'] = pd.to_datetime(bars_df['ts'])
    return bars_df


def load_j110_dataset(window_start=WINDOW_START, window_end=WINDOW_END):
    """Load clean simulable primary candidate pool matching tournament B0, with geometry & blind check."""
    SD.WINDOW_END = window_end
    fires = EB.prepare_all_fires(window_end=window_end)
    EB.assert_no_sealed_dates(fires['eff_session_date'], label='j110 eff_session_date')
    EB.assert_no_sealed_dates(fires['session_date'], label='j110 session_date')

    fires = fires[
        (fires['eff_session_date'].astype(str) >= window_start)
        & (fires['eff_session_date'].astype(str) <= window_end)
    ].copy()

    fp = SD.resolve_data_path('scratch/fire_sim/fires.parquet')
    fgeom = pd.read_parquet(
        fp,
        columns=['id', 'is_long', 'entry_zone_low', 'entry_zone_high', 'stop_level', 't1_level'],
    )
    for col in ('is_long', 'entry_zone_low', 'entry_zone_high', 'stop_level', 't1_level'):
        if col in fires.columns:
            fires = fires.drop(columns=[col])
    fires = fires.merge(fgeom, on='id', how='left')

    blind_mask = T.compute_blind_mask(fires)
    if bool(blind_mask.any()):
        fires = fires[~blind_mask].copy()

    fires['y'] = fires['dollars_LIVE'].astype(float).fillna(0.0)
    fires['style_group'] = np.where(
        fires['bet_class'].astype(str).isin(['VALUE_FADE', 'GLOBEX_LEVEL']), 'FADE', 'CONT'
    )
    fires = fires.sort_values(['eff_session_date', 'fired_ts', 'id'], kind='mergesort').reset_index(drop=True)
    return fires


def _score_daily_deltas(eff_dates, delta_per_row, n_boot=N_BOOT, seed=BOOT_SEED):
    """Day-blocked bootstrap CI80/CI95, jackknife, SE, z-score, p_boot across sessions with non-zero change or all."""
    d_arr = np.asarray(eff_dates, dtype=str)
    v_arr = np.asarray(delta_per_row, dtype=float)
    day_s = pd.Series(v_arr).groupby(d_arr, sort=True).sum()
    active_days = day_s[np.abs(day_s.values) > 1e-9]
    total = float(day_s.sum())
    g_all = int(len(day_s))
    g_dis = int(len(active_days))
    if g_dis < 2:
        best_val = float(active_days.max()) if g_dis == 1 else 0.0
        best_d = str(active_days.idxmax()) if g_dis == 1 else None
        return {
            'n_disagreed_days': g_dis,
            'n_sessions': g_all,
            'delta': round(total, 2),
            'se_delta': None,
            'z_score': None,
            'ci80': None,
            'ci95': None,
            'p_boot': None,
            'jackknife_delta': None,
            'best_day_date': best_d,
            'best_day_delta': round(best_val, 2) if best_d else None,
            'jackknife_pass': False,
        }

    vals = active_days.values.astype(float)
    best_idx = int(np.argmax(vals))
    best_d = str(active_days.index[best_idx])
    best_val = float(vals[best_idx])
    jk = total - best_val
    se = float(math.sqrt(g_dis * float(np.var(vals, ddof=1))))
    z = total / se if se > 0 else None
    rng = np.random.default_rng(int(seed))
    idx = rng.integers(0, g_dis, size=(n_boot, g_dis))
    boot_sums = vals[idx].sum(axis=1)
    return {
        'n_disagreed_days': g_dis,
        'n_sessions': g_all,
        'delta': round(total, 2),
        'se_delta': round(se, 2),
        'z_score': round(z, 3) if z is not None else None,
        'ci80': [round(float(x), 2) for x in np.quantile(boot_sums, [0.10, 0.90])],
        'ci95': [round(float(x), 2) for x in np.quantile(boot_sums, [0.025, 0.975])],
        'p_boot': round(float((1 + np.sum(boot_sums <= 0.0)) / (n_boot + 1)), 4),
        'jackknife_delta': round(jk, 2),
        'best_day_date': best_d,
        'best_day_delta': round(best_val, 2),
        'jackknife_pass': bool(jk > 0.0),
    }


def _book_metrics_from_arrays(dates, taken, pnl):
    pnl_eff = np.where(taken, pnl, 0.0)
    daily = pd.Series(pnl_eff).groupby(np.asarray(dates, dtype=str), sort=True).sum()
    stats = ib._equity_stats(daily)
    net = float(stats['net_dollars'])
    dd = float(stats['max_drawdown'])
    return {
        'net': round(net, 2),
        'max_trailing_dd': round(dd, 2),
        'prop_score': round(net - T.PROP_DD_WEIGHT * dd, 2),
        'trades': int(np.sum(taken)),
        'sessions': int(len(daily)),
    }


def _evaluate_arm_vs_base(df, arm_res, base_res, n_mod_events, seed=BOOT_SEED):
    """Evaluate arm vs base overall, RTH/GLX, and H1/H2 (excluding AMT_TELL from pooled check too)."""
    dates = df['eff_session_date'].astype(str).values
    is_rth = (df['sess'].astype(str).values == 'RTH')
    non_tell = ~df['is_exempt_tell'].values if 'is_exempt_tell' in df.columns else ~df['setup_type'].astype(str).str.startswith('AMT_TELL_').values

    arm_pnl = np.where(arm_res['taken'], arm_res['eff_pnl'], 0.0)
    base_pnl = np.where(base_res['taken'], base_res['eff_pnl'], 0.0)
    diff_all = arm_pnl - base_pnl
    diff_non_tell = np.where(non_tell, diff_all, 0.0)

    bm_arm = _book_metrics_from_arrays(dates, arm_res['taken'], arm_res['eff_pnl'])
    bm_base = _book_metrics_from_arrays(dates, base_res['taken'], base_res['eff_pnl'])

    def _scope(mask, sc_seed):
        sc = _score_daily_deltas(dates[mask], diff_non_tell[mask], seed=sc_seed)
        dis_rows = int(np.sum((arm_res['taken'][mask] != base_res['taken'][mask]) | (np.abs(diff_non_tell[mask]) > 1e-6)))
        sc['n_changed_rows'] = dis_rows
        sc['delta_incl_tell_cascade'] = round(float(diff_all[mask].sum()), 2)
        return sc

    return {
        'arm': bm_arm,
        'baseline': bm_base,
        'dd_diff': round(bm_arm['max_trailing_dd'] - bm_base['max_trailing_dd'], 2),
        'n_modified_events': int(n_mod_events),
        'ALL': _scope(np.ones(len(df), dtype=bool), seed),
        'RTH': _scope(is_rth, seed + 1),
        'GLX': _scope(~is_rth, seed + 2),
        'H1': _scope(dates <= H1_END, seed + 3),
        'H2': _scope(dates >= H2_START, seed + 4),
    }


def _family_breakdown(events, value_key='exit_part'):
    """Group exit events by switching_family of the closed trade (flag N < 20)."""
    if not events:
        return []
    by_fam = defaultdict(list)
    for ev in events:
        by_fam[(ev['sess'], ev['closed_family'])].append(ev)
    rows = []
    for (sess, fam), evs in sorted(by_fam.items()):
        n = len(evs)
        vals = [float(e[value_key]) for e in evs]
        rows.append({
            'sess': sess,
            'closed_family': fam,
            'n': n,
            'decisive_n_ge_20': bool(n >= MIN_N),
            'total_delta': round(float(sum(vals)), 2),
            'mean_delta': round(float(np.mean(vals)), 2),
            'note': 'N>=20' if n >= MIN_N else 'insufficient sample — directional only',
        })
    rows.sort(key=lambda r: -abs(r['total_delta']))
    return rows


def _verdict_for_arm(eval_dict, placebo_pct, p_holm, wf_h2_pass=True):
    """Apply preregistered WORKS / DOESN'T WORK / CAN'T TELL YET verdict rules."""
    n_mod = int(eval_dict['n_modified_events'])
    all_sc = eval_dict['ALL']
    delta = float(all_sc['delta'])
    ci80 = all_sc['ci80']
    jk = all_sc['jackknife_pass']
    h1_d = float(eval_dict['H1']['delta'])
    h2_d = float(eval_dict['H2']['delta'])

    if (
        n_mod >= MIN_N
        and delta > 0.0
        and ci80 is not None and ci80[0] > 0.0
        and jk
        and h1_d > 0.0 and h2_d > 0.0
        and wf_h2_pass
        and p_holm is not None and p_holm <= ALPHA_HOLM
        and placebo_pct is not None and placebo_pct >= 90.0
    ):
        return 'WORKS'

    if delta <= 0.0 or (placebo_pct is not None and placebo_pct < 50.0):
        # Check if one session alone is a clean positive directional lead (>=50th pct & delta>0)
        rth_d = float(eval_dict['RTH']['delta'])
        glx_d = float(eval_dict['GLX']['delta'])
        rth_ci = eval_dict['RTH']['ci80']
        glx_ci = eval_dict['GLX']['ci80']
        if (rth_d > 0.0 and rth_ci and rth_ci[0] > 0.0) or (glx_d > 0.0 and glx_ci and glx_ci[0] > 0.0):
            return "CAN'T TELL YET"
        return "DOESN'T WORK"

    return "CAN'T TELL YET"


def run_test1_placebo(
    df,
    records,
    day_mask,
    day_reasons,
    blind_mask,
    sig_cls,
    tick_cache,
    bar_idx,
    rule_res,
    base_res,
    include_new_entry,
    use_offday=True,
    n_seeds=N_PLACEBO_SEEDS,
    seed_base=PLACEBO_SEED_T1,
):
    """200-seed placebo P-F1 / P-F2 / P-F3 session-by-session for speed & memory safety."""
    events = rule_res['events']
    if not events:
        return {'seeds': n_seeds, 'median_delta': 0.0, 'p10_delta': 0.0, 'p90_delta': 0.0, 'rule_pct': 50.0, 'deltas': []}

    # Group empirical elapsed-minutes-at-flip and counts by session ('RTH', 'GLX')
    elapsed_by_sess = {'RTH': [], 'GLX': []}
    n_close_by_ds = defaultdict(int)
    for ev in events:
        elapsed_by_sess[ev['sess']].append(float(ev['elapsed_min']))
        n_close_by_ds[(ev['eff_d'], ev['sess'])] += 1

    # Eligible B0 open non-tell filled trades per (eff_d, sess) and opposite candidate pool per (eff_d, sess, dir)
    b0_taken = base_res['taken']
    b0_elig_by_ds = defaultdict(list)
    opp_pool_by_dsd = defaultdict(list)
    hold_min_by_idx = {}
    for idx, rec in enumerate(records):
        if blind_mask[idx] or rec['is_demoted'] or rec['is_exempt_tell']:
            continue
        opp_pool_by_dsd[(rec['eff_d'], rec['sess'], int(rec['side']))].append(idx)
        if b0_taken[idx] and rec['filled']:
            hm = max(0.0, (rec['et_exit_ns'] - rec['et_entry_ns']) / float(FSE.NS_PER_MIN))
            hold_min_by_idx[idx] = hm
            b0_elig_by_ds[(rec['eff_d'], rec['sess'])].append(idx)

    non_tell = np.array([not r['is_exempt_tell'] for r in records], dtype=bool)
    base_pnl_nt = np.where(base_res['taken'] & non_tell, base_res['eff_pnl'], 0.0)
    base_net_nt = float(base_pnl_nt.sum())

    slices = FSE.session_slices(records)
    seed_nets = np.zeros(n_seeds, dtype=float)
    seed_rth = np.zeros(n_seeds, dtype=float)
    seed_glx = np.zeros(n_seeds, dtype=float)
    is_rth_arr = np.array([r['is_rth'] for r in records], dtype=bool)

    for eff_d, s_i, e_i in slices:
        # Warm tick session once per day
        tick_cache.get_session(eff_d)
        rth_m = is_rth_arr[s_i:e_i]
        nt_m = non_tell[s_i:e_i]

        for s in range(n_seeds):
            rng = np.random.default_rng(int(seed_base) + s * 1009 + s_i)
            close_mins = {}
            add_entries = set()
            for sess in ('RTH', 'GLX'):
                k_close = n_close_by_ds.get((eff_d, sess), 0)
                el_pool = elapsed_by_sess[sess]
                elig = b0_elig_by_ds.get((eff_d, sess), [])
                if k_close <= 0 or not el_pool or not elig:
                    continue
                el_arr = np.array(el_pool, dtype=float)
                perm_elig = rng.permutation(elig)
                chosen = 0
                for tr_idx in perm_elig:
                    if chosen >= k_close:
                        break
                    hm = hold_min_by_idx[int(tr_idx)]
                    valid_el = el_arr[el_arr < hm]
                    if len(valid_el) == 0:
                        continue
                    e_draw = float(valid_el[int(rng.integers(0, len(valid_el)))])
                    close_mins[int(tr_idx)] = e_draw
                    chosen += 1
                    if include_new_entry:
                        opp_side = -int(records[int(tr_idx)]['side'])
                        cand_pool = opp_pool_by_dsd.get((eff_d, sess, opp_side), [])
                        if cand_pool:
                            t_cut = records[int(tr_idx)]['et_entry_ns'] + int(round(e_draw * float(FSE.NS_PER_MIN)))
                            after_pool = [c for c in cand_pool if records[c]['fired_ns'] >= t_cut]
                            pick_from = after_pool if after_pool else cand_pool
                            add_entries.add(int(pick_from[int(rng.integers(0, len(pick_from)))]))

            tk, ep, _, _, _, _ = FSE.simulate_session(
                records, s_i, e_i, day_mask, day_reasons, blind_mask, sig_cls,
                tick_cache, bar_idx, mode='BASELINE', use_offday=use_offday,
                random_flip_spec={'close_minutes': close_mins, 'add_entry_idxs': add_entries},
            )
            pnl_s = np.where(tk & nt_m, ep, 0.0)
            seed_nets[s] += float(pnl_s.sum())
            seed_rth[s] += float(pnl_s[rth_m].sum())
            seed_glx[s] += float(pnl_s[~rth_m].sum())

    seed_deltas = seed_nets - base_net_nt
    base_rth = float(base_pnl_nt[is_rth_arr].sum())
    base_glx = float(base_pnl_nt[~is_rth_arr].sum())
    rth_deltas = seed_rth - base_rth
    glx_deltas = seed_glx - base_glx

    rule_delta = float((np.where(rule_res['taken'] & non_tell, rule_res['eff_pnl'], 0.0) - base_pnl_nt).sum())
    rule_rth = float((np.where(rule_res['taken'] & non_tell & is_rth_arr, rule_res['eff_pnl'], 0.0) - np.where(is_rth_arr, base_pnl_nt, 0.0)).sum())
    rule_glx = float((np.where(rule_res['taken'] & non_tell & (~is_rth_arr), rule_res['eff_pnl'], 0.0) - np.where(~is_rth_arr, base_pnl_nt, 0.0)).sum())

    return {
        'seeds': int(n_seeds),
        'median_delta': round(float(np.median(seed_deltas)), 2),
        'p10_delta': round(float(np.percentile(seed_deltas, 10.0)), 2),
        'p90_delta': round(float(np.percentile(seed_deltas, 90.0)), 2),
        'rule_pct': round(float(np.mean(seed_deltas <= rule_delta) * 100.0), 1),
        'rth_median_delta': round(float(np.median(rth_deltas)), 2),
        'rth_pct': round(float(np.mean(rth_deltas <= rule_rth) * 100.0), 1),
        'glx_median_delta': round(float(np.median(glx_deltas)), 2),
        'glx_pct': round(float(np.mean(glx_deltas <= rule_glx) * 100.0), 1),
    }


def run_test2_placebo(
    df,
    records,
    day_mask,
    day_reasons,
    blind_mask,
    sig_cls,
    tick_cache,
    bar_idx,
    stale_x_map,
    q,
    variant,
    rule_res,
    base_res,
    use_offday=True,
    n_seeds=N_PLACEBO_SEEDS,
    seed_base=PLACEBO_SEED_T2,
):
    """200-seed placebo for Test 2: draw random X_rand per trade from same session's empirical X distribution."""
    n = len(records)
    x_pools = {'RTH': [], 'GLX': []}
    x_arr = [None] * n
    for idx, rec in enumerate(records):
        if blind_mask[idx] or rec['is_demoted'] or rec['is_exempt_tell']:
            continue
        xr = stale_x_map.get((rec['unit_dir'], rec['eff_d'], float(q)))
        if xr and xr[0] is not None and math.isfinite(xr[0]):
            x_arr[idx] = float(xr[0])
            x_pools[rec['sess']].append(float(xr[0]))

    if not x_pools['RTH'] and not x_pools['GLX']:
        return {'seeds': n_seeds, 'median_delta': 0.0, 'p10_delta': 0.0, 'p90_delta': 0.0, 'rule_pct': 50.0}

    non_tell = np.array([not r['is_exempt_tell'] for r in records], dtype=bool)
    base_pnl_nt = np.where(base_res['taken'] & non_tell, base_res['eff_pnl'], 0.0)
    base_net_nt = float(base_pnl_nt.sum())
    is_rth_arr = np.array([r['is_rth'] for r in records], dtype=bool)

    slices = FSE.session_slices(records)
    seed_nets = np.zeros(n_seeds, dtype=float)
    seed_rth = np.zeros(n_seeds, dtype=float)
    seed_glx = np.zeros(n_seeds, dtype=float)

    rth_pool = np.array(x_pools['RTH'], dtype=float) if x_pools['RTH'] else None
    glx_pool = np.array(x_pools['GLX'], dtype=float) if x_pools['GLX'] else None

    for eff_d, s_i, e_i in slices:
        tick_cache.get_session(eff_d)
        rth_m = is_rth_arr[s_i:e_i]
        nt_m = non_tell[s_i:e_i]
        for s in range(n_seeds):
            rng = np.random.default_rng(int(seed_base) + s * 1013 + int(q * 100) + s_i)
            rand_x = [None] * n
            for idx in range(s_i, e_i):
                if x_arr[idx] is None:
                    continue
                pool = rth_pool if is_rth_arr[idx] else glx_pool
                if pool is not None and len(pool) > 0:
                    rand_x[idx] = float(pool[int(rng.integers(0, len(pool)))])

            tk, ep, _, _, _, _ = FSE.simulate_session(
                records, s_i, e_i, day_mask, day_reasons, blind_mask, sig_cls,
                tick_cache, bar_idx, mode=variant, use_offday=use_offday,
                random_stale_x=rand_x,
            )
            pnl_s = np.where(tk & nt_m, ep, 0.0)
            seed_nets[s] += float(pnl_s.sum())
            seed_rth[s] += float(pnl_s[rth_m].sum())
            seed_glx[s] += float(pnl_s[~rth_m].sum())

    seed_deltas = seed_nets - base_net_nt
    base_rth = float(base_pnl_nt[is_rth_arr].sum())
    base_glx = float(base_pnl_nt[~is_rth_arr].sum())
    rth_deltas = seed_rth - base_rth
    glx_deltas = seed_glx - base_glx

    rule_delta = float((np.where(rule_res['taken'] & non_tell, rule_res['eff_pnl'], 0.0) - base_pnl_nt).sum())
    rule_rth = float((np.where(rule_res['taken'] & non_tell & is_rth_arr, rule_res['eff_pnl'], 0.0) - np.where(is_rth_arr, base_pnl_nt, 0.0)).sum())
    rule_glx = float((np.where(rule_res['taken'] & non_tell & (~is_rth_arr), rule_res['eff_pnl'], 0.0) - np.where(~is_rth_arr, base_pnl_nt, 0.0)).sum())

    return {
        'seeds': int(n_seeds),
        'median_delta': round(float(np.median(seed_deltas)), 2),
        'p10_delta': round(float(np.percentile(seed_deltas, 10.0)), 2),
        'p90_delta': round(float(np.percentile(seed_deltas, 90.0)), 2),
        'rule_pct': round(float(np.mean(seed_deltas <= rule_delta) * 100.0), 1),
        'rth_median_delta': round(float(np.median(rth_deltas)), 2),
        'rth_pct': round(float(np.mean(rth_deltas <= rule_rth) * 100.0), 1),
        'glx_median_delta': round(float(np.median(glx_deltas)), 2),
        'glx_pct': round(float(np.mean(glx_deltas <= rule_glx) * 100.0), 1),
    }


def run_j110(window_start=WINDOW_START, window_end=WINDOW_END, n_placebo=N_PLACEBO_SEEDS):
    df = load_j110_dataset(window_start=window_start, window_end=window_end)
    bars_df = _load_bars_from_pg()
    bar_idx = FSE.build_bar_index(bars_df)
    tick_cache = FSE.TickSessionCache()

    all_days = sorted(df['eff_session_date'].astype(str).unique().tolist())
    unit_stats = T.compute_causal_unit_stats_by_day(df, all_days, prop_risk_limit=T.PROP_RISK_LIMIT_USD)
    sig_class_map = T.build_sig_class_mix_map(df)
    b0_taken_ref, b0_reasons_ref = T.simulate_book(
        df, all_days, T.DEFAULT_CHAMPION_SPEC, unit_stats, sig_class_map=sig_class_map, return_reasons=True
    )

    day_mask_b0, day_reasons_b0 = T._compute_day_gate_and_reasons(df, all_days, 's2', None)
    blind_mask = T.compute_blind_mask(df)
    sig_cls = [sig_class_map.get(int(fid), 'NEUTRAL') for fid in df['id'].astype(int).values]
    records = FSE.prepare_fire_records(df, tick_cache)

    # Parity check against tournament.simulate_book
    b0_res = FSE.simulate_book_with_exits(
        df, records, day_mask_b0, day_reasons_b0, blind_mask, sig_cls,
        tick_cache, bar_idx, mode='BASELINE', use_offday=True,
    )
    parity_mismatches = int(np.sum(b0_res['taken'] != b0_taken_ref))
    b0_ref_net = float(np.where(b0_taken_ref, df['y'].values, 0.0).sum())
    b0_sim_net = float(np.where(b0_res['taken'], b0_res['eff_pnl'], 0.0).sum())
    if parity_mismatches != 0:
        raise RuntimeError(f'B0 parity failed: {parity_mismatches} mismatches')

    # Non-opposite-stacking diagnostic B0 baseline & ALL_ELIGIBLE secondary baseline
    b0_no_opp_res = FSE.simulate_book_with_exits(
        df, records, day_mask_b0, day_reasons_b0, blind_mask, sig_cls,
        tick_cache, bar_idx, mode='BASELINE', use_offday=True, no_opp_stacking=True,
    )
    all_mask = np.ones(len(df), dtype=bool)
    all_reasons = np.full(len(df), 'TAKEN', dtype=object)
    all_res = FSE.simulate_book_with_exits(
        df, records, all_mask, all_reasons, blind_mask, sig_cls,
        tick_cache, bar_idx, mode='BASELINE', use_offday=False,
    )

    # AMT_TELL separate summary (never modified, never mixed into pooled verdict)
    tell_mask = np.array([r['is_exempt_tell'] for r in records], dtype=bool)
    tell_rth = tell_mask & np.array([r['is_rth'] for r in records], dtype=bool)
    tell_glx = tell_mask & (~tell_rth)
    amt_tell_summary = {
        'total_clean_fires': int(tell_mask.sum()),
        'b0_taken': int((b0_res['taken'] & tell_mask).sum()),
        'b0_net': round(float(np.where(b0_res['taken'] & tell_mask, b0_res['eff_pnl'], 0.0).sum()), 2),
        'rth_taken': int((b0_res['taken'] & tell_rth).sum()),
        'rth_net': round(float(np.where(b0_res['taken'] & tell_rth, b0_res['eff_pnl'], 0.0).sum()), 2),
        'glx_taken': int((b0_res['taken'] & tell_glx).sum()),
        'glx_net': round(float(np.where(b0_res['taken'] & tell_glx, b0_res['eff_pnl'], 0.0).sum()), 2),
        'modified_by_flip_or_stale': 0,
        'note': 'AMT_TELL stays strictly on its frozen rules; excluded from pooled verdicts.',
    }

    # ----------------- TEST 1: THE FLIP -----------------
    test1_rules = [
        ('F1', 'FLIP_IF_UNDERWATER', True),
        ('F2', 'FLIP_ALWAYS', True),
        ('F3', 'CLOSE_ONLY_IF_UNDERWATER', False),
    ]
    test1_out = {}
    t1_pvals_comp = []
    for idx_r, (code, label, inc_new) in enumerate(test1_rules):
        r_b0 = FSE.simulate_book_with_exits(
            df, records, day_mask_b0, day_reasons_b0, blind_mask, sig_cls,
            tick_cache, bar_idx, mode=code, use_offday=True,
        )
        ev_b0 = _evaluate_arm_vs_base(df, r_b0, b0_res, len(r_b0['events']), seed=BOOT_SEED + idx_r * 10)
        plac_b0 = run_test1_placebo(
            df, records, day_mask_b0, day_reasons_b0, blind_mask, sig_cls,
            tick_cache, bar_idx, r_b0, b0_res, include_new_entry=inc_new,
            use_offday=True, n_seeds=n_placebo, seed_base=PLACEBO_SEED_T1 + idx_r * 50000,
        )

        # Flip $ split
        evs = r_b0['events']
        n_ev = len(evs)
        exit_sum = float(sum(e['exit_part'] for e in evs))
        new_vs_b0_sum = float(sum(e['new_entry_vs_b0'] for e in evs))
        new_gross_sum = float(sum(e['new_entry_gross'] for e in evs))
        flip_split = {
            'n_events': n_ev,
            'flips_taken': int(r_b0['stats']['flips']),
            'entries_added_beyond_b0': int(r_b0['stats']['entries_added']),
            'entries_already_in_b0': int(r_b0['stats']['entries_already_in_b0']),
            'exit_part_total': round(exit_sum, 2),
            'exit_part_per_flip': round(exit_sum / n_ev, 2) if n_ev else 0.0,
            'new_entry_vs_b0_total': round(new_vs_b0_sum, 2),
            'new_entry_vs_b0_per_flip': round(new_vs_b0_sum / n_ev, 2) if n_ev else 0.0,
            'new_entry_gross_total': round(new_gross_sum, 2),
            'new_entry_gross_per_flip': round(new_gross_sum / n_ev, 2) if n_ev else 0.0,
        }

        # Diagnostic vs B0_NO_OPP & Secondary ALL_ELIGIBLE
        r_no_opp = FSE.simulate_book_with_exits(
            df, records, day_mask_b0, day_reasons_b0, blind_mask, sig_cls,
            tick_cache, bar_idx, mode=code, use_offday=True, no_opp_stacking=True,
        )
        ev_no_opp = _evaluate_arm_vs_base(df, r_no_opp, b0_no_opp_res, len(r_no_opp['events']), seed=BOOT_SEED + 100 + idx_r * 10)
        r_all = FSE.simulate_book_with_exits(
            df, records, all_mask, all_reasons, blind_mask, sig_cls,
            tick_cache, bar_idx, mode=code, use_offday=False,
        )
        ev_all = _evaluate_arm_vs_base(df, r_all, all_res, len(r_all['events']), seed=BOOT_SEED + 200 + idx_r * 10)

        comp_entry = {'p_boot': ev_b0['ALL']['p_boot'], 'code': code}
        t1_pvals_comp.append(comp_entry)
        test1_out[code] = {
            'code': code,
            'label': label,
            'b0_eval': ev_b0,
            'placebo': plac_b0,
            'flip_split': flip_split,
            'by_closed_family': _family_breakdown(evs, value_key='exit_part'),
            'b0_no_opp_eval': ev_no_opp,
            'all_eligible_eval': ev_all,
            '_comp': comp_entry,
        }

    # ----------------- TEST 2: STALE-TRADE EXIT -----------------
    stale_x_map = FSE.compute_causal_stale_x_by_day(df, all_days, quantiles=QUANTILES)
    test2_out = {}
    t2_pvals_comp = []
    cell_i = 0
    for variant in ('T1', 'T2'):
        for q in QUANTILES:
            ckey = f'{variant}_q{int(round(q * 100))}'
            r_b0 = FSE.simulate_book_with_exits(
                df, records, day_mask_b0, day_reasons_b0, blind_mask, sig_cls,
                tick_cache, bar_idx, mode=variant, use_offday=True,
                stale_x_map=stale_x_map, stale_q=q,
            )
            ev_b0 = _evaluate_arm_vs_base(df, r_b0, b0_res, r_b0['stats']['stale_exits'], seed=BOOT_SEED + 500 + cell_i * 10)
            plac_b0 = run_test2_placebo(
                df, records, day_mask_b0, day_reasons_b0, blind_mask, sig_cls,
                tick_cache, bar_idx, stale_x_map, q, variant, r_b0, b0_res,
                use_offday=True, n_seeds=n_placebo, seed_base=PLACEBO_SEED_T2 + cell_i * 50000,
            )

            r_all = FSE.simulate_book_with_exits(
                df, records, all_mask, all_reasons, blind_mask, sig_cls,
                tick_cache, bar_idx, mode=variant, use_offday=False,
                stale_x_map=stale_x_map, stale_q=q,
            )
            ev_all = _evaluate_arm_vs_base(df, r_all, all_res, r_all['stats']['stale_exits'], seed=BOOT_SEED + 700 + cell_i * 10)

            st = r_b0['stats']
            n_ex = int(st['stale_exits'])
            cost_side = {
                'stale_exits': n_ex,
                'avg_hold_min_saved': round(st['hold_min_saved_total'] / n_ex, 2) if n_ex else 0.0,
                'total_hold_min_saved': round(st['hold_min_saved_total'], 1),
                'later_winners_cut': int(st['later_winners_cut']),
                'later_winners_cut_cost': round(st['later_winners_cut_cost'], 2),
                'later_losers_saved': int(st['later_losers_saved']),
                'later_losers_saved_gain': round(st['later_losers_saved_gain'], 2),
            }

            comp_entry = {'p_boot': ev_b0['ALL']['p_boot'], 'code': ckey}
            t2_pvals_comp.append(comp_entry)
            test2_out[ckey] = {
                'code': ckey,
                'variant': variant,
                'q': float(q),
                'b0_eval': ev_b0,
                'placebo': plac_b0,
                'cost_side': cost_side,
                'by_closed_family': _family_breakdown(r_b0['events'], value_key='delta'),
                'all_eligible_eval': ev_all,
                '_comp': comp_entry,
            }
            cell_i += 1

    # Walk-forward selection on H1 -> frozen on H2 (Test 2)
    h1_pick_all = max(test2_out.values(), key=lambda c: float(c['b0_eval']['H1']['delta']))
    h1_pick_t1 = max([c for c in test2_out.values() if c['variant'] == 'T1'], key=lambda c: float(c['b0_eval']['H1']['delta']))
    h1_pick_t2 = max([c for c in test2_out.values() if c['variant'] == 'T2'], key=lambda c: float(c['b0_eval']['H1']['delta']))
    wf_summary = {
        'best_overall_h1_pick': {
            'cell': h1_pick_all['code'],
            'h1_delta': h1_pick_all['b0_eval']['H1']['delta'],
            'h2_frozen_delta': h1_pick_all['b0_eval']['H2']['delta'],
            'h2_frozen_ci80': h1_pick_all['b0_eval']['H2']['ci80'],
            'h2_frozen_jk_pass': h1_pick_all['b0_eval']['H2']['jackknife_pass'],
        },
        'best_T1_h1_pick': {
            'cell': h1_pick_t1['code'],
            'h1_delta': h1_pick_t1['b0_eval']['H1']['delta'],
            'h2_frozen_delta': h1_pick_t1['b0_eval']['H2']['delta'],
        },
        'best_T2_h1_pick': {
            'cell': h1_pick_t2['code'],
            'h1_delta': h1_pick_t2['b0_eval']['H1']['delta'],
            'h2_frozen_delta': h1_pick_t2['b0_eval']['H2']['delta'],
        },
    }

    # Holm step-down: within Test 1 (3), within Test 2 (6), and across all 9 primary tests
    all9_comps = [dict(c) for c in (t1_pvals_comp + t2_pvals_comp)]
    T.apply_holm_stepdown(t1_pvals_comp, alpha=ALPHA_HOLM)
    T.apply_holm_stepdown(t2_pvals_comp, alpha=ALPHA_HOLM)
    T.apply_holm_stepdown(all9_comps, alpha=ALPHA_HOLM)
    all9_map = {c['code']: c for c in all9_comps}

    t1_works = []
    for code, obj in test1_out.items():
        c_grp = obj.pop('_comp')
        c_all9 = all9_map[code]
        obj['p_holm_family'] = c_grp['p_holm']
        obj['holm_pass_family'] = c_grp['holm_pass']
        obj['p_holm_all9'] = c_all9['p_holm']
        obj['holm_pass_all9'] = c_all9['holm_pass']
        obj['verdict'] = _verdict_for_arm(obj['b0_eval'], obj['placebo']['rule_pct'], c_all9['p_holm'])
        if obj['verdict'] == 'WORKS':
            t1_works.append(code)

    t2_works = []
    for ckey, obj in test2_out.items():
        c_grp = obj.pop('_comp')
        c_all9 = all9_map[ckey]
        obj['p_holm_test2_6cells'] = c_grp['p_holm']
        obj['holm_pass_test2_6cells'] = c_grp['holm_pass']
        obj['p_holm_all9'] = c_all9['p_holm']
        obj['holm_pass_all9'] = c_all9['holm_pass']
        wf_ok = float(obj['b0_eval']['H2']['delta']) > 0.0
        obj['verdict'] = _verdict_for_arm(obj['b0_eval'], obj['placebo']['rule_pct'], c_grp['p_holm'], wf_h2_pass=wf_ok)
        if obj['verdict'] == 'WORKS':
            t2_works.append(ckey)

    combined_result = {
        'ran': False,
        'reason': 'Both Test 1 and Test 2 must individually pass (WORKS) to run combined Flip + Stale Exit.',
        't1_works': t1_works,
        't2_works': t2_works,
    }

    return {
        'generated_at': dt.datetime.now().isoformat(timespec='seconds'),
        'window': f'{window_start}..{window_end}',
        'prereg': 'docs/FLIP_AND_STALE_EXIT_PREREG_20261126.md',
        'look_family': 'flip_stale_exit_20261126',
        'parity': {
            'b0_mismatches': parity_mismatches,
            'b0_trades': int(b0_taken_ref.sum()),
            'b0_ref_net': round(b0_ref_net, 2),
            'b0_sim_net': round(b0_sim_net, 2),
            'clean_pool_rows': int(len(df)),
            'sessions': int(len(all_days)),
        },
        'amt_tell_isolated': amt_tell_summary,
        'prior_results_cited': [
            'Register row 2: AMT_TELL flip override ~0 pooled (not redone)',
            'Register row 13: Flip-as-exit failed for AMT_TELL (not redone)',
            'Register row 24: Wide-box flush time stop candidate (not redone)',
            'J20/J21 & Register rows 167/170/171: Exit-width/routing/target-widening variants NOT SHOWN (closed/parked)',
        ],
        'test1_flip': test1_out,
        'test2_stale_exit': test2_out,
        'test2_walk_forward': wf_summary,
        'combined': combined_result,
    }


def write_markdown_report(payload, out_md_path):
    """Write human-readable reports/flip_stale_exit_2026-11-26.md with plain-English lead."""
    p = payload
    par = p['parity']
    t1 = p['test1_flip']
    t2 = p['test2_stale_exit']
    wf = p['test2_walk_forward']
    tell = p['amt_tell_isolated']

    lines = [
        '# J110: Flip-on-Opposite-Fire & Causal Stale-Trade Exit Study',
        '',
        f"**Window:** `{p['window']}` (`{par['sessions']}` sessions, `{par['clean_pool_rows']}` clean simulable primary non-blind fires, `fire_sim` `LIVE` fills, `1 MNQ`, `$2/pt`, `$2.00` RT)  ",
        f"**B0 Parity Check:** `{par['b0_mismatches']}` mismatches vs `tournament.simulate_book(DEFAULT_CHAMPION_SPEC)` (`{par['b0_trades']}` trades, `${par['b0_ref_net']:.2f}` net)  ",
        f"**Prereg / Look:** [{p['prereg']}](../{p['prereg']}) · Look `#561` (`{p['look_family']}`, `9` primary tests) · Register row `192`",
        '',
        '## Plain-English Summary',
        '',
    ]

    for code in ('F1', 'F2', 'F3'):
        o = t1[code]
        sc = o['b0_eval']['ALL']
        pl = o['placebo']
        fs = o['flip_split']
        lines.append(
            f"- **Test 1 `{code}` ({o['label']}):** **{o['verdict']}** — `{fs['n_events']}` exits / `{fs['flips_taken']}` flips (`{fs['entries_added_beyond_b0']}` added beyond B0), "
            f"delta **`${sc['delta']:+.2f}`** vs B0 (`CI80 {sc['ci80']}`, `jk {sc['jackknife_delta']}`, `RTH ${o['b0_eval']['RTH']['delta']:+.2f}` / `GLX ${o['b0_eval']['GLX']['delta']:+.2f}`, "
            f"`H1 ${o['b0_eval']['H1']['delta']:+.2f}` / `H2 ${o['b0_eval']['H2']['delta']:+.2f}`), "
            f"`{pl['rule_pct']}th` pct vs 200-seed placebo (`median ${pl['median_delta']:+.2f}`). "
            f"Per-flip split: exit `${fs['exit_part_per_flip']:+.2f}` (`${fs['exit_part_total']:+.2f}`), new entry vs B0 `${fs['new_entry_vs_b0_per_flip']:+.2f}` (`${fs['new_entry_vs_b0_total']:+.2f}`)."
        )

    for ckey, o in t2.items():
        sc = o['b0_eval']['ALL']
        pl = o['placebo']
        cs = o['cost_side']
        lines.append(
            f"- **Test 2 `{ckey}`:** **{o['verdict']}** — `{cs['stale_exits']}` stale exits, "
            f"delta **`${sc['delta']:+.2f}`** vs B0 (`CI80 {sc['ci80']}`, `jk {sc['jackknife_delta']}`, `p_holm6={o['p_holm_test2_6cells']}`, "
            f"`RTH ${o['b0_eval']['RTH']['delta']:+.2f}` / `GLX ${o['b0_eval']['GLX']['delta']:+.2f}`, "
            f"`H1 ${o['b0_eval']['H1']['delta']:+.2f}` / `H2 ${o['b0_eval']['H2']['delta']:+.2f}`), "
            f"`{pl['rule_pct']}th` pct vs 200-seed placebo (`median ${pl['median_delta']:+.2f}`), "
            f"avg hold saved `{cs['avg_hold_min_saved']}m`, later winners cut `{cs['later_winners_cut']}` (`-${cs['later_winners_cut_cost']:.2f}`)."
        )

    lines.extend([
        '',
        f"**`AMT_TELL` Isolated (Frozen Rules):** `{tell['b0_taken']}` B0 trades (`${tell['b0_net']:+.2f}`; RTH `{tell['rth_taken']}` `${tell['rth_net']:+.2f}`, GLX `{tell['glx_taken']}` `${tell['glx_net']:+.2f}`), `{tell['modified_by_flip_or_stale']}` modified. Never mixed into pooled verdict.",
        '',
        '## Test 1 — The Flip (B0 Primary + Diagnostics)',
        '',
        '| Rule | Flips (Exits) | Added Entries | Delta vs B0 | DD Diff | Exit Part | New Entry (vs B0) | CI80 | JK Delta | H1 / H2 | RTH / GLX | Placebo Pct (Med) | p_holm (9) | Verdict |',
        '|---|---:|---:|---:|---:|---:|---:|---|---:|---|---|---:|---:|---|',
    ])
    for code in ('F1', 'F2', 'F3'):
        o = t1[code]
        sc = o['b0_eval']['ALL']
        fs = o['flip_split']
        pl = o['placebo']
        lines.append(
            f"| `{code}` ({o['label']}) | {fs['flips_taken']} ({fs['n_events']}) | {fs['entries_added_beyond_b0']} | "
            f"${sc['delta']:+.2f} | ${o['b0_eval']['dd_diff']:+.2f} | ${fs['exit_part_total']:+.2f} (${fs['exit_part_per_flip']:+.2f}) | "
            f"${fs['new_entry_vs_b0_total']:+.2f} | {sc['ci80']} | {sc['jackknife_delta']} | "
            f"${o['b0_eval']['H1']['delta']:+.2f} / ${o['b0_eval']['H2']['delta']:+.2f} | "
            f"${o['b0_eval']['RTH']['delta']:+.2f} / ${o['b0_eval']['GLX']['delta']:+.2f} | "
            f"{pl['rule_pct']}% (${pl['median_delta']:+.2f}) | {o['p_holm_all9']} | **{o['verdict']}** |"
        )

    lines.extend([
        '',
        '### Test 1 Secondary Context (`B0_NO_OPP` & `ALL_ELIGIBLE`)',
        '',
        '| Rule | vs `B0_NO_OPP` Delta (Exits) | `B0_NO_OPP` RTH / GLX | vs `ALL_ELIGIBLE` Delta (Exits) | `ALL_ELIGIBLE` RTH / GLX |',
        '|---|---:|---|---:|---|',
    ])
    for code in ('F1', 'F2', 'F3'):
        o = t1[code]
        no = o['b0_no_opp_eval']
        ae = o['all_eligible_eval']
        lines.append(
            f"| `{code}` | ${no['ALL']['delta']:+.2f} ({no['n_modified_events']}) | "
            f"${no['RTH']['delta']:+.2f} / ${no['GLX']['delta']:+.2f} | "
            f"${ae['ALL']['delta']:+.2f} ({ae['n_modified_events']}) | "
            f"${ae['RTH']['delta']:+.2f} / ${ae['GLX']['delta']:+.2f} |"
        )

    lines.extend([
        '',
        '## Test 2 — Causal Stale-Trade Exit (`T1` Unconditional vs `T2` MTM <= 0)',
        '',
        '| Cell | Exits | Delta vs B0 | DD Diff | CI80 | JK Delta | H1 / H2 | RTH / GLX | Placebo Pct (Med) | Avg Min Saved | Winners Cut ($) | p_holm (6) | Verdict |',
        '|---|---:|---:|---:|---|---:|---|---|---:|---:|---|---:|---|',
    ])
    for ckey, o in t2.items():
        sc = o['b0_eval']['ALL']
        pl = o['placebo']
        cs = o['cost_side']
        lines.append(
            f"| `{ckey}` | {cs['stale_exits']} | ${sc['delta']:+.2f} | ${o['b0_eval']['dd_diff']:+.2f} | "
            f"{sc['ci80']} | {sc['jackknife_delta']} | "
            f"${o['b0_eval']['H1']['delta']:+.2f} / ${o['b0_eval']['H2']['delta']:+.2f} | "
            f"${o['b0_eval']['RTH']['delta']:+.2f} / ${o['b0_eval']['GLX']['delta']:+.2f} | "
            f"{pl['rule_pct']}% (${pl['median_delta']:+.2f}) | {cs['avg_hold_min_saved']}m | "
            f"{cs['later_winners_cut']} (-${cs['later_winners_cut_cost']:.2f}) | {o['p_holm_test2_6cells']} | **{o['verdict']}** |"
        )

    lines.extend([
        '',
        f"**Test 2 Walk-Forward (H1 Pick -> Frozen H2):** Overall H1 best `{wf['best_overall_h1_pick']['cell']}` (`H1 ${wf['best_overall_h1_pick']['h1_delta']:+.2f}` -> `H2 ${wf['best_overall_h1_pick']['h2_frozen_delta']:+.2f}`, `CI80 {wf['best_overall_h1_pick']['h2_frozen_ci80']}`); "
        f"`T1` H1 best `{wf['best_T1_h1_pick']['cell']}` (`H2 ${wf['best_T1_h1_pick']['h2_frozen_delta']:+.2f}`); "
        f"`T2` H1 best `{wf['best_T2_h1_pick']['cell']}` (`H2 ${wf['best_T2_h1_pick']['h2_frozen_delta']:+.2f}`).",
        '',
        f"**Combined Gate:** `{p['combined']['reason']}` (Test 1 WORKS: `{p['combined']['t1_works']}`, Test 2 WORKS: `{p['combined']['t2_works']}`).",
        '',
        '## Closed-Trade Family Breakdown (Top Families)',
        '',
    ])
    for label_sec, grp_dict in [('Test 1 (`F1`/`F2`/`F3`)', t1), ('Test 2 (`T1`/`T2`)', t2)]:
        lines.append(f'### {label_sec}')
        for k, o in grp_dict.items():
            fams = o.get('by_closed_family', [])[:8]
            if not fams:
                lines.append(f'- `{k}`: 0 closed events.')
                continue
            fam_str = '; '.join(
                f"{f['sess']} `{f['closed_family']}` N={f['n']} ({'$'+str(f['total_delta'])}, {'N>=20' if f['decisive_n_ge_20'] else 'thin N<20'})"
                for f in fams
            )
            lines.append(f'- `{k}`: {fam_str}')

    os.makedirs(os.path.dirname(out_md_path), exist_ok=True)
    with open(out_md_path, 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(lines) + '\n')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--window-start', default=WINDOW_START)
    ap.add_argument('--window-end', default=WINDOW_END)
    ap.add_argument('--n-placebo', type=int, default=N_PLACEBO_SEEDS)
    ap.add_argument('--out-json', default=os.path.join(ROOT, 'reports', 'flip_stale_exit_2026-11-26.json'))
    ap.add_argument('--out-md', default=os.path.join(ROOT, 'reports', 'flip_stale_exit_2026-11-26.md'))
    args = ap.parse_args()

    res = _json_safe(run_j110(window_start=args.window_start, window_end=args.window_end, n_placebo=args.n_placebo))
    os.makedirs(os.path.dirname(args.out_json), exist_ok=True)
    tmp = args.out_json + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(res, fh, indent=2)
    os.replace(tmp, args.out_json)
    write_markdown_report(res, args.out_md)
    print(f"Wrote {args.out_json} and {args.out_md}")
    for code, o in res['test1_flip'].items():
        print(f"  T1 {code}: {o['verdict']} delta=${o['b0_eval']['ALL']['delta']} pct={o['placebo']['rule_pct']}%")
    for ckey, o in res['test2_stale_exit'].items():
        print(f"  T2 {ckey}: {o['verdict']} delta=${o['b0_eval']['ALL']['delta']} pct={o['placebo']['rule_pct']}%")


if __name__ == '__main__':
    main()
