#!/usr/bin/env python3
"""J113: Time-in-Trade Deep Dive — Causal Landmark Analysis (Explore, History Only).

Prereg: docs/TIME_IN_TRADE_PREREG_20261126.md
Family: time_in_trade_20261126 (Look #563, Register row 193)
Window: 2026-07-09..2026-11-25 (fire_sim LIVE fills, 1 MNQ, $2/pt, $2 RT; sealed & blind masked).
AMT_TELL stays strictly on its frozen rules: reported separately, never modified or mixed into pooled verdict.

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/time_in_trade_analysis.py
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

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (HERE, os.path.join(ROOT, 'scripts', 'msm')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import flip_and_stale_exit as FSE_RUN  # noqa: E402
import flip_stale_engine as FSE  # noqa: E402
import switch_day_replay as SD  # noqa: E402
import time_in_trade_engine as TITE  # noqa: E402
import tournament as T  # noqa: E402

WINDOW_START = '2026-07-09'
WINDOW_END = '2026-11-25'
H1_END = '2026-10-10'
H2_START = '2026-10-13'
ALPHA_HOLM = 0.10


def _half_of(eff_d):
    return 'H1' if str(eff_d) <= H1_END else ('H2' if str(eff_d) >= H2_START else 'MID')


def build_landmark_rows(
    records,
    b0_taken,
    tick_cache,
    mae_cache,
    bar_idx,
    range_ctx,
    landmarks=TITE.LANDMARKS_MIN,
    include_tell=False,
):
    """Build exact-population open-trade landmark records for Q1/Q2 at each landmark L."""
    out = {int(lm): [] for lm in landmarks}
    for idx, rec in enumerate(records):
        if not bool(b0_taken[idx]) or not rec['filled']:
            continue
        if bool(rec['is_exempt_tell']) != bool(include_tell):
            continue
        for lm in landmarks:
            l_min = int(lm)
            t_l_ns = rec['et_entry_ns'] + l_min * FSE.NS_PER_MIN
            if not (rec['et_entry_ns'] <= t_l_ns < rec['et_exit_ns']):
                continue
            ex_bar_ns = FSE.next_bar_open_ns(t_l_ns)
            close_y, _, _, _, _, _ = TITE.resim_exit_with_mae(tick_cache, mae_cache, rec, ex_bar_ns)
            hold_y = float(rec['orig_y'])
            st = TITE.compute_landmark_state(rec, l_min, bar_idx, range_ctx)
            bkts = TITE.state_buckets_for_row(st)
            out[l_min].append({
                'idx': idx,
                'id': rec['id'],
                'hold_id': rec['id'],
                'close_now_id': rec['id'],
                'eff_d': rec['eff_d'],
                'sess': rec['sess'],
                'switching_family': rec['switching_family'],
                'style_group': 'FADE' if ('VALUE_FADE' in rec['switching_family'] or 'GLOBEX_LEVEL' in rec['switching_family']) else 'CONT',
                'hold_pnl': hold_y,
                'close_now_pnl': float(close_y),
                'vh': hold_y - float(close_y),
                **st,
                **bkts,
            })
    return out


def analyze_q1(lm_rows, tell_lm_rows, b0_counts, thirds):
    """Q1 Descriptive: at each landmark L, open count and value of holding (Pooled, RTH, GLX, AMT_TELL)."""
    res = {}
    for l_min, rows in lm_rows.items():
        def _run_slice(sub, denom, seed_off):
            if not sub:
                return {'n': 0, 'pct_of_b0_filled': 0.0}
            st = TITE.day_blocked_mean_stats(
                [r['eff_d'] for r in sub],
                [r['vh'] for r in sub],
                [r['close_now_pnl'] for r in sub],
                [r['hold_pnl'] for r in sub],
                thirds,
                seed=TITE.BOOT_SEED + l_min * 10 + seed_off,
            )
            st['pct_of_b0_filled'] = round(100.0 * len(sub) / denom, 1) if denom > 0 else 0.0
            return st

        tell_sub = tell_lm_rows.get(l_min, [])
        res[str(l_min)] = {
            'landmark_min': int(l_min),
            'POOLED': _run_slice(rows, b0_counts['POOLED'], 0),
            'RTH': _run_slice([r for r in rows if r['sess'] == 'RTH'], b0_counts['RTH'], 1),
            'GLX': _run_slice([r for r in rows if r['sess'] == 'GLX'], b0_counts['GLX'], 2),
            'AMT_TELL': _run_slice(tell_sub, b0_counts['AMT_TELL'], 3),
        }
    return res


def analyze_q2(lm_rows, thirds, min_n=TITE.MIN_CELL_N):
    """Q2 Causal State Splits at each landmark L (N >= 20 only, day-clustering & chronological thirds)."""
    dims = [
        ('a_open_sign', lambda r: (r['sess'], r['open_sign'])),
        ('a_r_open_bucket', lambda r: (r['sess'], r['r_open_bucket'])),
        ('b_progress_bucket', lambda r: (r['sess'], r['progress_bucket'])),
        ('c_mfe_any', lambda r: (r['sess'], r['mfe_any'])),
        ('c_mfe_bucket', lambda r: (r['sess'], r['mfe_bucket'])),
        ('d_session', lambda r: (r['sess'], 'ALL')),
        ('d_style_group', lambda r: (r['sess'], r['style_group'])),
        ('d_family', lambda r: (r['sess'], r['switching_family'])),
        ('d_tod_bucket', lambda r: (r['sess'], r['tod_bucket'])),
        ('e_range_so_far_z', lambda r: (r['sess'], r['range_so_far_z'])),
    ]
    # Also include pooled (ALL sessions) for state buckets a, b, c, e
    pooled_dims = [
        ('a_open_sign_pooled', lambda r: ('POOLED', r['open_sign'])),
        ('a_r_open_bucket_pooled', lambda r: ('POOLED', r['r_open_bucket'])),
        ('b_progress_bucket_pooled', lambda r: ('POOLED', r['progress_bucket'])),
        ('c_mfe_any_pooled', lambda r: ('POOLED', r['mfe_any'])),
        ('c_mfe_bucket_pooled', lambda r: ('POOLED', r['mfe_bucket'])),
        ('e_range_so_far_z_pooled', lambda r: ('POOLED', r['range_so_far_z'])),
    ]
    all_dims = dims + pooled_dims

    out = {}
    for l_min, rows in lm_rows.items():
        dim_res = {}
        for dim_idx, (dim_name, key_fn) in enumerate(all_dims):
            grouped = defaultdict(list)
            for r in rows:
                grouped[key_fn(r)].append(r)
            cells = []
            for (sess_lbl, val_lbl), sub in sorted(grouped.items()):
                if len(sub) < min_n:
                    continue
                st = TITE.day_blocked_mean_stats(
                    [r['eff_d'] for r in sub],
                    [r['vh'] for r in sub],
                    [r['close_now_pnl'] for r in sub],
                    [r['hold_pnl'] for r in sub],
                    thirds,
                    seed=TITE.BOOT_SEED + l_min * 100 + dim_idx * 17 + len(cells),
                )
                st['sess'] = sess_lbl
                st['bucket'] = val_lbl
                cells.append(st)
            cells.sort(key=lambda c: c['mean_vh'])
            dim_res[dim_name] = cells
        out[str(l_min)] = dim_res
    return out


def run_landmark_placebo(
    records,
    day_mask,
    day_reasons,
    blind_mask,
    sig_cls,
    b0_res,
    rule_res,
    exit_lookup_l,
    l_min,
    n_seeds=TITE.N_PLACEBO_SEEDS,
    seed_base=TITE.PLACEBO_SEED,
):
    """200-seed placebo closing exact same NUMBER of open trades per (half, sess) at landmark L."""
    k_counts = defaultdict(int)
    for ev in rule_res['events']:
        k_counts[(_half_of(ev['eff_d']), ev['sess'])] += 1

    # Open B0 non-AMT_TELL filled trades at landmark L per (half, sess)
    open_b0 = defaultdict(list)
    for idx, rec in enumerate(records):
        if not bool(b0_res['taken'][idx]) or not rec['filled'] or rec['is_exempt_tell']:
            continue
        if idx in exit_lookup_l:
            open_b0[(_half_of(rec['eff_d']), rec['sess'])].append(idx)

    non_tell = np.array([not r['is_exempt_tell'] for r in records], dtype=bool)
    dates = np.array([r['eff_d'] for r in records], dtype=str)
    is_rth = np.array([r['is_rth'] for r in records], dtype=bool)
    h2_m = (dates >= H2_START) & non_tell
    all_m = non_tell
    rth_h2_m = h2_m & is_rth
    glx_h2_m = h2_m & (~is_rth)

    base_pnl = np.where(b0_res['taken'], b0_res['eff_pnl'], 0.0)
    base_h2 = float(base_pnl[h2_m].sum())
    base_all = float(base_pnl[all_m].sum())
    base_rth_h2 = float(base_pnl[rth_h2_m].sum())
    base_glx_h2 = float(base_pnl[glx_h2_m].sum())

    rule_pnl = np.where(rule_res['taken'], rule_res['eff_pnl'], 0.0)
    rule_h2_delta = float(rule_pnl[h2_m].sum()) - base_h2
    rule_all_delta = float(rule_pnl[all_m].sum()) - base_all
    rule_rth_h2_delta = float(rule_pnl[rth_h2_m].sum()) - base_rth_h2
    rule_glx_h2_delta = float(rule_pnl[glx_h2_m].sum()) - base_glx_h2

    h2_deltas = []
    all_deltas = []
    rth_h2_deltas = []
    glx_h2_deltas = []
    h2_exit_counts = []

    for s in range(int(n_seeds)):
        rng = np.random.default_rng(int(seed_base) + s * 1009 + int(l_min) * 37)
        rand_map = {}
        for (hf, ss), k_cnt in sorted(k_counts.items()):
            pool = open_b0.get((hf, ss), [])
            if k_cnt <= 0 or not pool:
                continue
            take_k = min(int(k_cnt), len(pool))
            chosen = rng.choice(pool, size=take_k, replace=False)
            for c_idx in chosen:
                rand_map[int(c_idx)] = exit_lookup_l[int(c_idx)]

        sim = TITE.simulate_book_landmark(
            records, day_mask, day_reasons, blind_mask, sig_cls, early_exit_map=rand_map,
        )
        p_arr = np.where(sim['taken'], sim['eff_pnl'], 0.0)
        h2_deltas.append(round(float(p_arr[h2_m].sum()) - base_h2, 2))
        all_deltas.append(round(float(p_arr[all_m].sum()) - base_all, 2))
        rth_h2_deltas.append(round(float(p_arr[rth_h2_m].sum()) - base_rth_h2, 2))
        glx_h2_deltas.append(round(float(p_arr[glx_h2_m].sum()) - base_glx_h2, 2))
        h2_exit_counts.append(sum(1 for ev in sim['events'] if _half_of(ev['eff_d']) == 'H2'))

    h2_arr = np.asarray(h2_deltas, dtype=float)
    all_arr = np.asarray(all_deltas, dtype=float)
    rth_arr = np.asarray(rth_h2_deltas, dtype=float)
    glx_arr = np.asarray(glx_h2_deltas, dtype=float)

    return {
        'seeds': int(n_seeds),
        'rule_h2_exits': int(sum(v for (hf, _), v in k_counts.items() if hf == 'H2')),
        'placebo_mean_h2_exits': round(float(np.mean(h2_exit_counts)), 2),
        'h2_median_delta': round(float(np.median(h2_arr)), 2),
        'h2_p10_delta': round(float(np.percentile(h2_arr, 10.0)), 2),
        'h2_p90_delta': round(float(np.percentile(h2_arr, 90.0)), 2),
        'h2_rule_pct': round(float(np.mean(h2_arr <= rule_h2_delta) * 100.0), 1),
        'all_median_delta': round(float(np.median(all_arr)), 2),
        'all_rule_pct': round(float(np.mean(all_arr <= rule_all_delta) * 100.0), 1),
        'rth_h2_median_delta': round(float(np.median(rth_arr)), 2),
        'rth_h2_rule_pct': round(float(np.mean(rth_arr <= rule_rth_h2_delta) * 100.0), 1),
        'glx_h2_median_delta': round(float(np.median(glx_arr)), 2),
        'glx_h2_rule_pct': round(float(np.mean(glx_arr <= rule_glx_h2_delta) * 100.0), 1),
        'h2_deltas': h2_deltas,
    }


def prop_eval_for_book(df, sim_res):
    """Run tournament.simulate_prop_eval using early-exit updated y, exit_abs, and mae_pts_LIVE."""
    df_p = df.copy()
    df_p['y'] = np.asarray(sim_res['eff_pnl'], dtype=float)
    df_p['exit_abs'] = pd.to_datetime(sim_res['eff_exit_et'], unit='ns')
    df_p['mae_pts_LIVE'] = np.asarray(sim_res['eff_mae_pts'], dtype=float)
    pe = T.simulate_prop_eval(df_p, sim_res['taken'])
    return {k: v for k, v in pe.items() if k != 'curve'}


def _h2_verdict(h2_eval, n_h2_exits, placebo_pct_h2, p_holm):
    """Apply preregistered Q3 verdict criteria on frozen H2."""
    delta_h2 = float(h2_eval['delta'])
    ci80_h2 = h2_eval['ci80']
    jk_h2 = bool(h2_eval['jackknife_pass'])
    if (
        n_h2_exits >= TITE.MIN_CELL_N
        and delta_h2 > 0.0
        and ci80_h2 is not None and ci80_h2[0] > 0.0
        and jk_h2
        and p_holm is not None and p_holm <= ALPHA_HOLM
        and placebo_pct_h2 is not None and placebo_pct_h2 >= 90.0
    ):
        return 'WORKS'
    if delta_h2 > 0.0 and placebo_pct_h2 is not None and placebo_pct_h2 >= 50.0:
        return "CAN'T TELL YET"
    return "DOESN'T WORK"


def _cost_side_summary(sim_res, b0_eval, prop_res, prop_b0):
    st = sim_res['stats']
    n_ex = int(st['exits'])
    n_h1 = sum(1 for ev in sim_res['events'] if _half_of(ev['eff_d']) == 'H1')
    n_h2 = sum(1 for ev in sim_res['events'] if _half_of(ev['eff_d']) == 'H2')
    return {
        'exits_total': n_ex,
        'exits_h1': n_h1,
        'exits_h2': n_h2,
        'avg_hold_min_saved': round(st['hold_min_saved_total'] / n_ex, 2) if n_ex else 0.0,
        'later_winners_cut': int(st['later_winners_cut']),
        'later_winners_cut_cost': round(st['later_winners_cut_cost'], 2),
        'later_losers_saved': int(st['later_losers_saved']),
        'later_losers_saved_gain': round(st['later_losers_saved_gain'], 2),
        'dd_diff_all': b0_eval['dd_diff'],
        'arm_max_dd_all': b0_eval['arm']['max_trailing_dd'],
        'base_max_dd_all': b0_eval['baseline']['max_trailing_dd'],
        'prop_eval': prop_res,
        'prop_eval_vs_b0': {
            'net_diff': round(prop_res['net'] - prop_b0['net'], 2),
            'dd_diff': round(prop_res['max_trailing_dd'] - prop_b0['max_trailing_dd'], 2),
            'prop_score_diff': round(prop_res['prop_score'] - prop_b0['prop_score'], 2),
            'passes_diff': int(prop_res['passes'] - prop_b0['passes']),
            'busts_diff': int(prop_res['busts'] - prop_b0['busts']),
        },
    }


def run_j113(window_start=WINDOW_START, window_end=WINDOW_END, n_placebo=TITE.N_PLACEBO_SEEDS):
    df = FSE_RUN.load_j110_dataset(window_start=window_start, window_end=window_end)
    if 'mae_pts_LIVE' not in df.columns:
        out_fp = SD.resolve_data_path('scratch/fire_sim/fire_sim_outcomes.parquet')
        mae_df = pd.read_parquet(out_fp, columns=['id', 'mae_pts_LIVE'])
        df = df.merge(mae_df, on='id', how='left')

    bars_df = FSE_RUN._load_bars_from_pg()
    bar_idx = TITE.build_ohlc_bar_index(bars_df)
    range_ctx = TITE.build_session_cum_range_context(bars_df)
    tick_cache = FSE.TickSessionCache()
    mae_cache = {}

    all_days = sorted(df['eff_session_date'].astype(str).unique().tolist())
    n_d = len(all_days)
    thirds = {
        'T1': set(all_days[:n_d // 3]),
        'T2': set(all_days[n_d // 3:(2 * n_d) // 3]),
        'T3': set(all_days[(2 * n_d) // 3:]),
    }

    unit_stats = T.compute_causal_unit_stats_by_day(df, all_days, prop_risk_limit=T.PROP_RISK_LIMIT_USD)
    sig_class_map = T.build_sig_class_mix_map(df)
    b0_taken_ref, _ = T.simulate_book(
        df, all_days, T.DEFAULT_CHAMPION_SPEC, unit_stats, sig_class_map=sig_class_map, return_reasons=True,
    )
    day_mask_b0, day_reasons_b0 = T._compute_day_gate_and_reasons(df, all_days, 's2', None)
    blind_mask = T.compute_blind_mask(df)
    sig_cls = [sig_class_map.get(int(fid), 'NEUTRAL') for fid in df['id'].astype(int).values]

    records = FSE.prepare_fire_records(df, tick_cache)
    mae_vals = pd.to_numeric(df['mae_pts_LIVE'], errors='coerce').fillna(0.0).values
    for idx, rec in enumerate(records):
        rec['orig_mae_pts'] = float(mae_vals[idx])

    # B0 parity check
    b0_res = TITE.simulate_book_landmark(records, day_mask_b0, day_reasons_b0, blind_mask, sig_cls)
    parity_mismatches = int(np.sum(b0_res['taken'] != b0_taken_ref))
    if parity_mismatches != 0:
        raise RuntimeError(f'B0 parity failed: {parity_mismatches} mismatches')

    prop_b0 = prop_eval_for_book(df, b0_res)
    prop_b0_ref = T.simulate_prop_eval(df, b0_taken_ref)
    prop_parity_diff = round(abs(prop_b0['net'] - prop_b0_ref['net']), 4)

    tell_mask = np.array([r['is_exempt_tell'] for r in records], dtype=bool)
    filled_arr = np.array([r['filled'] for r in records], dtype=bool)
    is_rth_arr = np.array([r['is_rth'] for r in records], dtype=bool)
    b0_counts = {
        'POOLED': int((b0_res['taken'] & (~tell_mask) & filled_arr).sum()),
        'RTH': int((b0_res['taken'] & (~tell_mask) & filled_arr & is_rth_arr).sum()),
        'GLX': int((b0_res['taken'] & (~tell_mask) & filled_arr & (~is_rth_arr)).sum()),
        'AMT_TELL': int((b0_res['taken'] & tell_mask & filled_arr).sum()),
    }

    # Q1 & Q2: Landmark rows on exact open B0 population (non-AMT_TELL + AMT_TELL separate)
    lm_rows = build_landmark_rows(records, b0_res['taken'], tick_cache, mae_cache, bar_idx, range_ctx, include_tell=False)
    tell_lm_rows = build_landmark_rows(records, b0_res['taken'], tick_cache, mae_cache, bar_idx, range_ctx, include_tell=True)
    q1_out = analyze_q1(lm_rows, tell_lm_rows, b0_counts, thirds)
    q2_out = analyze_q2(lm_rows, thirds, min_n=TITE.MIN_CELL_N)

    # Precompute causal state & next-bar-open exit lookup for Q3 across all non-AMT_TELL filled trades
    state_by_l = {int(lm): {} for lm in TITE.RULE_LANDMARKS_MIN}
    exit_lookup_by_l = {int(lm): {} for lm in TITE.RULE_LANDMARKS_MIN}
    for idx, rec in enumerate(records):
        if blind_mask[idx] or rec['is_demoted'] or rec['is_exempt_tell'] or not rec['filled']:
            continue
        for lm in TITE.RULE_LANDMARKS_MIN:
            l_min = int(lm)
            t_l_ns = rec['et_entry_ns'] + l_min * FSE.NS_PER_MIN
            if not (rec['et_entry_ns'] <= t_l_ns < rec['et_exit_ns']):
                continue
            ex_bar_ns = FSE.next_bar_open_ns(t_l_ns)
            new_y, new_et_ex, new_bk_ex, _, new_mae, mod = TITE.resim_exit_with_mae(tick_cache, mae_cache, rec, ex_bar_ns)
            exit_lookup_by_l[l_min][idx] = (new_y, new_et_ex, new_bk_ex, new_mae, mod)
            state_by_l[l_min][idx] = TITE.compute_landmark_state(rec, l_min, bar_idx, range_ctx)

    # Q3: 12 candidate rules
    dates_arr = df['eff_session_date'].astype(str).values
    is_rth_arr = (df['sess'].astype(str).values == 'RTH')
    non_tell_arr = ~tell_mask

    def _eval_rule(rule_code, l_min, trig, sess_filter=None, seed_off=0):
        ex_map = {}
        for idx, st in state_by_l[l_min].items():
            if sess_filter is not None and records[idx]['sess'] != sess_filter:
                continue
            if TITE.eval_trigger(st, trig):
                ex_map[idx] = exit_lookup_by_l[l_min][idx]
        sim_res = TITE.simulate_book_landmark(
            records, day_mask_b0, day_reasons_b0, blind_mask, sig_cls, early_exit_map=ex_map,
        )
        ev_all = FSE_RUN._evaluate_arm_vs_base(df, sim_res, b0_res, sim_res['stats']['exits'], seed=TITE.BOOT_SEED + seed_off)

        # Session-scoped H2 eval for RTH-only or GLX-only picks
        arm_pnl = np.where(sim_res['taken'], sim_res['eff_pnl'], 0.0)
        base_pnl = np.where(b0_res['taken'], b0_res['eff_pnl'], 0.0)
        diff_nt = np.where(non_tell_arr, arm_pnl - base_pnl, 0.0)
        if sess_filter == 'RTH':
            h2_mask = (dates_arr >= H2_START) & is_rth_arr
            h1_mask = (dates_arr <= H1_END) & is_rth_arr
        elif sess_filter == 'GLX':
            h2_mask = (dates_arr >= H2_START) & (~is_rth_arr)
            h1_mask = (dates_arr <= H1_END) & (~is_rth_arr)
        else:
            h2_mask = (dates_arr >= H2_START)
            h1_mask = (dates_arr <= H1_END)
        h1_sc = FSE_RUN._score_daily_deltas(dates_arr[h1_mask], diff_nt[h1_mask], seed=TITE.BOOT_SEED + 1000 + seed_off)
        h2_sc = FSE_RUN._score_daily_deltas(dates_arr[h2_mask], diff_nt[h2_mask], seed=TITE.BOOT_SEED + 2000 + seed_off)

        plac = run_landmark_placebo(
            records, day_mask_b0, day_reasons_b0, blind_mask, sig_cls, b0_res, sim_res,
            exit_lookup_by_l[l_min], l_min, n_seeds=n_placebo, seed_base=TITE.PLACEBO_SEED + seed_off * 10000,
        )
        prop_res = prop_eval_for_book(df, sim_res)
        cost_side = _cost_side_summary(sim_res, ev_all, prop_res, prop_b0)
        return {
            'code': rule_code,
            'landmark_min': l_min,
            'trigger': trig,
            'sess_filter': sess_filter or 'ALL',
            'b0_eval': ev_all,
            'h1_scope_eval': h1_sc,
            'h2_scope_eval': h2_sc,
            'placebo': {k: v for k, v in plac.items() if k != 'h2_deltas'},
            'cost_side': cost_side,
            '_p_boot_h2': h2_sc['p_boot'],
        }

    cand_rules = {}
    cand_comps = []
    idx_c = 0
    for l_min in TITE.RULE_LANDMARKS_MIN:
        for trig in TITE.RULE_TRIGGERS:
            code = f'L{l_min}_{trig}'
            obj = _eval_rule(code, l_min, trig, sess_filter=None, seed_off=idx_c + 1)
            cand_rules[code] = obj
            cand_comps.append({'code': code, 'p_boot': obj['_p_boot_h2']})
            idx_c += 1

    # Select H1 picks strictly on H1 (requiring >= 20 H1 exits)
    eligible_h1 = [o for o in cand_rules.values() if o['cost_side']['exits_h1'] >= TITE.MIN_CELL_N]
    if not eligible_h1:
        eligible_h1 = list(cand_rules.values())
    pooled_h1_pick = max(eligible_h1, key=lambda o: float(o['b0_eval']['H1']['delta']))

    rth_h1_candidates = []
    glx_h1_candidates = []
    for l_min, trig in [(l, t) for l in TITE.RULE_LANDMARKS_MIN for t in TITE.RULE_TRIGGERS]:
        for sess_f, bucket in (('RTH', rth_h1_candidates), ('GLX', glx_h1_candidates)):
            ex_m = {
                idx: exit_lookup_by_l[l_min][idx]
                for idx, st in state_by_l[l_min].items()
                if records[idx]['sess'] == sess_f and TITE.eval_trigger(st, trig) and _half_of(records[idx]['eff_d']) == 'H1'
            }
            sim_h1 = TITE.simulate_book_landmark(records, day_mask_b0, day_reasons_b0, blind_mask, sig_cls, early_exit_map=ex_m)
            arm_p = np.where(sim_h1['taken'], sim_h1['eff_pnl'], 0.0)
            bas_p = np.where(b0_res['taken'], b0_res['eff_pnl'], 0.0)
            diff_nt = np.where(non_tell_arr, arm_p - bas_p, 0.0)
            m_h1s = (dates_arr <= H1_END) & (is_rth_arr if sess_f == 'RTH' else ~is_rth_arr)
            bucket.append({
                'l_min': l_min,
                'trigger': trig,
                'n_h1': sim_h1['stats']['exits'],
                'h1_delta': float(diff_nt[m_h1s].sum()),
            })

    rth_elig_h1 = [x for x in rth_h1_candidates if x['n_h1'] >= TITE.MIN_CELL_N] or rth_h1_candidates
    glx_elig_h1 = [x for x in glx_h1_candidates if x['n_h1'] >= TITE.MIN_CELL_N] or glx_h1_candidates
    rth_best = max(rth_elig_h1, key=lambda x: x['h1_delta'])
    glx_best = max(glx_elig_h1, key=lambda x: x['h1_delta'])

    rth_pick_obj = _eval_rule('RTH_H1_PICK', rth_best['l_min'], rth_best['trigger'], sess_filter='RTH', seed_off=20)
    glx_pick_obj = _eval_rule('GLX_H1_PICK', glx_best['l_min'], glx_best['trigger'], sess_filter='GLX', seed_off=21)
    session_picks = {'RTH_H1_PICK': rth_pick_obj, 'GLX_H1_PICK': glx_pick_obj}

    # Holm step-down across 12 candidate rules AND across all 14 primary tests
    all14_comps = [dict(c) for c in cand_comps] + [
        {'code': 'RTH_H1_PICK', 'p_boot': rth_pick_obj['_p_boot_h2']},
        {'code': 'GLX_H1_PICK', 'p_boot': glx_pick_obj['_p_boot_h2']},
    ]
    T.apply_holm_stepdown(cand_comps, alpha=ALPHA_HOLM)
    T.apply_holm_stepdown(all14_comps, alpha=ALPHA_HOLM)
    c12_map = {c['code']: c for c in cand_comps}
    c14_map = {c['code']: c for c in all14_comps}

    works_list = []
    for code, obj in cand_rules.items():
        obj.pop('_p_boot_h2', None)
        obj['p_holm_12'] = c12_map[code]['p_holm']
        obj['p_holm_14'] = c14_map[code]['p_holm']
        obj['verdict_h2'] = _h2_verdict(
            obj['h2_scope_eval'],
            obj['cost_side']['exits_h2'],
            obj['placebo']['h2_rule_pct'],
            obj['p_holm_14'],
        )
        if obj['verdict_h2'] == 'WORKS':
            works_list.append(code)

    for code, obj in session_picks.items():
        obj.pop('_p_boot_h2', None)
        obj['p_holm_14'] = c14_map[code]['p_holm']
        pct_key = 'rth_h2_rule_pct' if code == 'RTH_H1_PICK' else 'glx_h2_rule_pct'
        obj['verdict_h2'] = _h2_verdict(
            obj['h2_scope_eval'],
            obj['cost_side']['exits_h2'],
            obj['placebo'][pct_key],
            obj['p_holm_14'],
        )
        if obj['verdict_h2'] == 'WORKS':
            works_list.append(code)

    return {
        'generated_at': dt.datetime.now().isoformat(timespec='seconds'),
        'window': f'{window_start}..{window_end}',
        'prereg': 'docs/TIME_IN_TRADE_PREREG_20261126.md',
        'look_family': 'time_in_trade_20261126',
        'parity': {
            'b0_mismatches': parity_mismatches,
            'b0_trades': int(b0_taken_ref.sum()),
            'b0_non_tell_filled': b0_counts['POOLED'],
            'b0_rth_non_tell_filled': b0_counts['RTH'],
            'b0_glx_non_tell_filled': b0_counts['GLX'],
            'b0_tell_filled': b0_counts['AMT_TELL'],
            'b0_net': round(float(np.where(b0_res['taken'], b0_res['eff_pnl'], 0.0).sum()), 2),
            'b0_prop_eval': prop_b0,
            'prop_parity_diff': prop_parity_diff,
            'clean_pool_rows': int(len(df)),
            'sessions': int(len(all_days)),
        },
        'q1_landmarks': q1_out,
        'q2_causal_state': q2_out,
        'q3_walk_forward': {
            'pooled_h1_pick_code': pooled_h1_pick['code'],
            'rth_h1_pick_source': f"L{rth_best['l_min']}_{rth_best['trigger']}",
            'glx_h1_pick_source': f"L{glx_best['l_min']}_{glx_best['trigger']}",
            'candidate_rules': cand_rules,
            'session_picks': session_picks,
            'works_rules': works_list,
        },
    }


def write_markdown_report(payload, out_md_path):
    """Write human-readable reports/time_in_trade_2026-11-26.md."""
    p = payload
    par = p['parity']
    q1 = p['q1_landmarks']
    q2 = p['q2_causal_state']
    q3 = p['q3_walk_forward']
    pb0 = par['b0_prop_eval']

    lines = [
        '# J113: Time-in-Trade Deep Dive — Causal Landmark Analysis',
        '',
        f"**Window:** `{p['window']}` (`{par['sessions']}` sessions, `{par['clean_pool_rows']}` clean non-blind fires, `B0` `{par['b0_trades']}` trades / `${par['b0_net']:+.2f}`; non-`AMT_TELL` filled `{par['b0_non_tell_filled']}`, `AMT_TELL` isolated `{par['b0_tell_filled']}`)  ",
        f"**B0 Parity:** `{par['b0_mismatches']}` mismatches vs `tournament.simulate_book(DEFAULT_CHAMPION_SPEC)`; prop eval parity diff `${par['prop_parity_diff']}`  ",
        f"**Prereg / Look:** [{p['prereg']}](../{p['prereg']}) · Look `#563` (`{p['look_family']}`, `14` primary tests) · Register row `193`",
        '',
        '## Q1 — Descriptive Value of Holding at Each Landmark (`hold - close_now`)',
        '',
        '| Landmark | Scope | Open N | % B0 Filled | Mean Value of Holding | Total ($) | Day-Blocked CI80 (Mean) | JK Drop Best / Worst | % Hold > Close |',
        '|---:|---|---:|---:|---:|---:|---|---:|---:|',
    ]
    for lm_k in [str(x) for x in TITE.LANDMARKS_MIN]:
        row_lm = q1[lm_k]
        for sc in ('POOLED', 'RTH', 'GLX', 'AMT_TELL'):
            s = row_lm[sc]
            if s.get('n', 0) == 0:
                lines.append(f"| {lm_k}m | {sc} | 0 | 0.0% | - | - | - | - | - |")
                continue
            note = ' (thin N<20)' if s['n'] < 20 else ''
            lines.append(
                f"| {lm_k}m | {sc}{note} | {s['n']} | {s['pct_of_b0_filled']}% | ${s['mean_vh']:+.2f}/tr | ${s['total_vh']:+.2f} | "
                f"{s['ci80_mean']} | ${s['jk_drop_best_total']:+.2f} / ${s['jk_drop_worst_total']:+.2f} | {s['pct_hold_better']}% |"
            )

    lines.extend([
        '',
        '## Q2 — Causal State Splits (`N >= 20` cells, selected key splits at 15m/30m/60m)',
        '',
    ])
    for lm_k in ('15', '30', '60', '120'):
        lines.append(f'### Landmark {lm_k}m')
        for dim_name, cells in q2[lm_k].items():
            if not cells:
                continue
            lines.append(f'**{dim_name}** (`N >= 20` only):')
            for c in cells:
                lines.append(
                    f"- `{c['sess']} | {c['bucket']}`: N={c['n']} ({c['days']}d), mean `${c['mean_vh']:+.2f}/tr` "
                    f"(total `${c['total_vh']:+.2f}`), CI80 `{c['ci80_mean']}`, top5-day `{c['top5_abs_day_share']}`, "
                    f"thirds `T1={c['thirds']['T1']['mean_vh']}, T2={c['thirds']['T2']['mean_vh']}, T3={c['thirds']['T3']['mean_vh']}` (`same_sign={c['thirds_same_sign']}`)"
                )
        lines.append('')

    lines.extend([
        '## Q3 — Walk-Forward Landmark Rules (`H1 <= 2026-10-10` Pick -> Frozen `H2 >= 2026-10-13`)',
        '',
        f"- **H1 Pooled Pick:** `{q3['pooled_h1_pick_code']}` · **H1 RTH Pick:** `{q3['rth_h1_pick_source']}` (`RTH_H1_PICK`) · **H1 GLX Pick:** `{q3['glx_h1_pick_source']}` (`GLX_H1_PICK`)",
        f"- **Rules Passing `WORKS` Gate:** `{q3['works_rules']}`",
        '',
        '| Rule | Exits (H1 / H2) | H1 Delta ($) | H2 Delta ($) | H2 CI80 | H2 JK | H2 Placebo Pct (Med) | Holm p (14) | DD Diff All | H2 Verdict |',
        '|---|---:|---:|---:|---|---:|---:|---:|---:|---|',
    ])
    all_q3 = list(q3['candidate_rules'].values()) + list(q3['session_picks'].values())
    for o in all_q3:
        h1_d = o['h1_scope_eval']['delta']
        h2_sc = o['h2_scope_eval']
        cs = o['cost_side']
        pl = o['placebo']
        pct = pl['rth_h2_rule_pct'] if o['code'] == 'RTH_H1_PICK' else (pl['glx_h2_rule_pct'] if o['code'] == 'GLX_H1_PICK' else pl['h2_rule_pct'])
        med = pl['rth_h2_median_delta'] if o['code'] == 'RTH_H1_PICK' else (pl['glx_h2_median_delta'] if o['code'] == 'GLX_H1_PICK' else pl['h2_median_delta'])
        lines.append(
            f"| `{o['code']}` | {cs['exits_total']} ({cs['exits_h1']} / {cs['exits_h2']}) | "
            f"${h1_d:+.2f} | ${h2_sc['delta']:+.2f} | {h2_sc['ci80']} | {h2_sc['jackknife_delta']} | "
            f"{pct}% (${med:+.2f}) | {o['p_holm_14']} | ${cs['dd_diff_all']:+.2f} | **{o['verdict_h2']}** |"
        )

    lines.extend([
        '',
        '## Q4 — Cost Side & Prop Eval View (`$2k` Trailing DD / `$3k` Target)',
        '',
        f"- **B0 Prop Eval Baseline:** net `${pb0['net']:+.2f}`, max DD `${pb0['max_trailing_dd']:.2f}`, passes `{pb0['passes']}`, busts `{pb0['busts']}`, prop_score `${pb0['prop_score']:+.2f}`",
        '',
        '| Rule | Winners Cut ($) | Losers Saved ($) | Avg Min Saved | Max DD Diff | Prop Net Diff | Prop DD Diff | Prop Passes / Busts |',
        '|---|---:|---:|---:|---:|---:|---:|---:|',
    ])
    for o in all_q3:
        cs = o['cost_side']
        pe = cs['prop_eval']
        pv = cs['prop_eval_vs_b0']
        lines.append(
            f"| `{o['code']}` | {cs['later_winners_cut']} (-${cs['later_winners_cut_cost']:.2f}) | "
            f"{cs['later_losers_saved']} (+${cs['later_losers_saved_gain']:.2f}) | {cs['avg_hold_min_saved']}m | "
            f"${cs['dd_diff_all']:+.2f} | ${pv['net_diff']:+.2f} | ${pv['dd_diff']:+.2f} | {pe['passes']} / {pe['busts']} |"
        )

    os.makedirs(os.path.dirname(out_md_path), exist_ok=True)
    with open(out_md_path, 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(lines) + '\n')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--window-start', default=WINDOW_START)
    ap.add_argument('--window-end', default=WINDOW_END)
    ap.add_argument('--n-placebo', type=int, default=TITE.N_PLACEBO_SEEDS)
    ap.add_argument('--out-json', default=os.path.join(ROOT, 'reports', 'time_in_trade_2026-11-26.json'))
    ap.add_argument('--out-md', default=os.path.join(ROOT, 'reports', 'time_in_trade_2026-11-26.md'))
    args = ap.parse_args()

    res = FSE_RUN._json_safe(run_j113(window_start=args.window_start, window_end=args.window_end, n_placebo=args.n_placebo))
    os.makedirs(os.path.dirname(args.out_json), exist_ok=True)
    tmp = args.out_json + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(res, fh, indent=2)
    os.replace(tmp, args.out_json)
    write_markdown_report(res, args.out_md)
    print(f"Wrote {args.out_json} and {args.out_md}")
    for lm in [str(x) for x in TITE.LANDMARKS_MIN]:
        p_s = res['q1_landmarks'][lm]['POOLED']
        r_s = res['q1_landmarks'][lm]['RTH']
        g_s = res['q1_landmarks'][lm]['GLX']
        print(f"  Q1 L={lm}m: POOLED n={p_s['n']} mean=${p_s['mean_vh']:+.2f} | RTH n={r_s['n']} mean=${r_s['mean_vh']:+.2f} | GLX n={g_s['n']} mean=${g_s['mean_vh']:+.2f}")
    print(f"  Q3 H1 picks: pooled={res['q3_walk_forward']['pooled_h1_pick_code']}, RTH={res['q3_walk_forward']['rth_h1_pick_source']}, GLX={res['q3_walk_forward']['glx_h1_pick_source']}")
    print(f"  Q3 WORKS: {res['q3_walk_forward']['works_rules']}")


if __name__ == '__main__':
    main()
