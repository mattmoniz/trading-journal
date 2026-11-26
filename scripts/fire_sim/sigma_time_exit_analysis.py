#!/usr/bin/env python3
"""J115: Triggered Standard-Deviation Time Exits (Explore, History Only).

Prereg: docs/SIGMA_TIME_EXIT_PREREG_20261126.md
Family: sigma_time_exit_20261126 (Look #565, Register row 194)
Window: 2026-07-09..2026-11-25 (fire_sim LIVE fills, 1 MNQ, $2/pt, $2 RT; sealed & blind masked).
Zero fires on/after 2026-11-27 (docs/TIME60_NO_PROGRESS_FORWARD_PREREG_20261126.md owns >= 2026-11-27).
AMT_TELL stays strictly on its frozen rules: reported separately, never modified or mixed.

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/sigma_time_exit_analysis.py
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
import sigma_time_engine as STE  # noqa: E402
import switch_day_replay as SD  # noqa: E402
import time_in_trade_analysis as TITA  # noqa: E402
import time_in_trade_engine as TITE  # noqa: E402
import tournament as T  # noqa: E402

WINDOW_START = '2026-07-09'
WINDOW_END = '2026-11-25'
H1_END = '2026-10-10'
H2_START = '2026-10-13'
ALPHA_HOLM = 0.10


def _half_of(eff_d):
    return 'H1' if str(eff_d) <= H1_END else ('H2' if str(eff_d) >= H2_START else 'MID')


def run_matched_placebo_with_dd(
    records,
    day_mask,
    day_reasons,
    blind_mask,
    sig_cls,
    b0_res,
    rule_res,
    exit_lookup,
    n_seeds=TITE.N_PLACEBO_SEEDS,
    seed_base=TITE.PLACEBO_SEED,
    seed_tag=1,
):
    """200-seed placebo closing exact same NUMBER of open trades per (half, sess) at matched moments.

    Reports both net-delta distribution and max-trailing-DD-diff distribution (J112 baseline).
    """
    k_counts = defaultdict(int)
    for ev in rule_res['events']:
        k_counts[(_half_of(ev['eff_d']), ev['sess'])] += 1

    open_b0 = defaultdict(list)
    for idx, rec in enumerate(records):
        if not bool(b0_res['taken'][idx]) or not rec['filled'] or rec['is_exempt_tell']:
            continue
        if idx in exit_lookup:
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
    base_dd_all = FSE_RUN._book_metrics_from_arrays(dates, b0_res['taken'], b0_res['eff_pnl'])['max_trailing_dd']

    rule_pnl = np.where(rule_res['taken'], rule_res['eff_pnl'], 0.0)
    rule_h2_delta = float(rule_pnl[h2_m].sum()) - base_h2
    rule_all_delta = float(rule_pnl[all_m].sum()) - base_all
    rule_rth_h2_delta = float(rule_pnl[rth_h2_m].sum()) - base_rth_h2
    rule_glx_h2_delta = float(rule_pnl[glx_h2_m].sum()) - base_glx_h2
    rule_dd_diff = FSE_RUN._book_metrics_from_arrays(dates, rule_res['taken'], rule_res['eff_pnl'])['max_trailing_dd'] - base_dd_all

    h2_deltas, all_deltas, rth_h2_deltas, glx_h2_deltas, dd_diffs_all, h2_exit_counts = [], [], [], [], [], []
    for s in range(int(n_seeds)):
        rng = np.random.default_rng(int(seed_base) + s * 1009 + int(seed_tag) * 37)
        rand_map = {}
        for (hf, ss), k_cnt in sorted(k_counts.items()):
            pool = open_b0.get((hf, ss), [])
            if k_cnt <= 0 or not pool:
                continue
            take_k = min(int(k_cnt), len(pool))
            chosen = rng.choice(pool, size=take_k, replace=False)
            for c_idx in chosen:
                rand_map[int(c_idx)] = exit_lookup[int(c_idx)]

        sim = TITE.simulate_book_landmark(
            records, day_mask, day_reasons, blind_mask, sig_cls, early_exit_map=rand_map,
        )
        p_arr = np.where(sim['taken'], sim['eff_pnl'], 0.0)
        h2_deltas.append(round(float(p_arr[h2_m].sum()) - base_h2, 2))
        all_deltas.append(round(float(p_arr[all_m].sum()) - base_all, 2))
        rth_h2_deltas.append(round(float(p_arr[rth_h2_m].sum()) - base_rth_h2, 2))
        glx_h2_deltas.append(round(float(p_arr[glx_h2_m].sum()) - base_glx_h2, 2))
        dd_s = FSE_RUN._book_metrics_from_arrays(dates, sim['taken'], sim['eff_pnl'])['max_trailing_dd']
        dd_diffs_all.append(round(float(dd_s - base_dd_all), 2))
        h2_exit_counts.append(sum(1 for ev in sim['events'] if _half_of(ev['eff_d']) == 'H2'))

    h2_arr = np.asarray(h2_deltas, dtype=float)
    all_arr = np.asarray(all_deltas, dtype=float)
    rth_arr = np.asarray(rth_h2_deltas, dtype=float)
    glx_arr = np.asarray(glx_h2_deltas, dtype=float)
    dd_arr = np.asarray(dd_diffs_all, dtype=float)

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
        'all_median_dd_diff': round(float(np.median(dd_arr)), 2),
        # Lower (more negative) max DD is better: pct of placebo seeds with dd_diff >= rule_dd_diff
        'all_dd_better_pct': round(float(np.mean(dd_arr >= rule_dd_diff) * 100.0), 1),
        'h2_deltas': h2_deltas,
    }


def _describe_landmark_set(records, b0_taken, exit_lookup, state_map, thirds, label, seed_base):
    """Descriptive value-of-holding (hold - close_now) at a sigma landmark across Pooled/RTH/GLX/AMT_TELL."""
    b0_counts = defaultdict(int)
    rows_by_scope = defaultdict(list)
    for idx, rec in enumerate(records):
        if not bool(b0_taken[idx]) or not rec['filled']:
            continue
        sc = 'AMT_TELL' if rec['is_exempt_tell'] else rec['sess']
        b0_counts[sc] += 1
        if not rec['is_exempt_tell']:
            b0_counts['POOLED'] += 1
        if idx in exit_lookup and idx in state_map:
            new_y = float(exit_lookup[idx][0])
            hold_y = float(rec['orig_y'])
            item = {
                'eff_d': rec['eff_d'],
                'vh': hold_y - new_y,
                'close_now_pnl': new_y,
                'hold_pnl': hold_y,
                'elapsed_min': float(state_map[idx]['elapsed_min']),
                'r_mfe': float(state_map[idx]['r_mfe']) if math.isfinite(state_map[idx]['r_mfe']) else float('nan'),
            }
            if rec['is_exempt_tell']:
                rows_by_scope['AMT_TELL'].append(item)
            else:
                rows_by_scope['POOLED'].append(item)
                rows_by_scope[rec['sess']].append(item)

    out = {'landmark': label}
    for s_off, sc in enumerate(('POOLED', 'RTH', 'GLX', 'AMT_TELL')):
        sub = rows_by_scope[sc]
        denom = b0_counts[sc]
        if not sub:
            out[sc] = {'n': 0, 'pct_of_b0_filled': 0.0}
            continue
        st = TITE.day_blocked_mean_stats(
            [r['eff_d'] for r in sub],
            [r['vh'] for r in sub],
            [r['close_now_pnl'] for r in sub],
            [r['hold_pnl'] for r in sub],
            thirds,
            seed=seed_base + s_off,
        )
        st['pct_of_b0_filled'] = round(100.0 * len(sub) / denom, 1) if denom > 0 else 0.0
        st['median_elapsed_min'] = round(float(np.median([r['elapsed_min'] for r in sub])), 1)
        out[sc] = st
    return out


def _head_to_head_vs_l60(rule_code, b0_taken, ex_map_b, ex_map_l60, records):
    """Direct trade-level comparison between a rule exit map and L60_NO_FAV_010 on the fixed B0 taken set."""
    b_ids = {i for i in ex_map_b if bool(b0_taken[i])}
    l_ids = {i for i in ex_map_l60 if bool(b0_taken[i])}
    both = sorted(b_ids & l_ids)
    only_b = sorted(b_ids - l_ids)
    only_l = sorted(l_ids - b_ids)
    union = sorted(b_ids | l_ids)

    def _slice_stats(idxs, ex_m):
        deltas = [(float(ex_m[i][0]) - float(records[i]['orig_y'])) if i in ex_m else 0.0 for i in idxs]
        w_cut = sum(1 for i in idxs if i in ex_m and records[i]['orig_y'] > 0.0)
        l_sav = sum(1 for i in idxs if i in ex_m and records[i]['orig_y'] < 0.0)
        h1_d = sum(
            ((float(ex_m[i][0]) - float(records[i]['orig_y'])) if i in ex_m else 0.0)
            for i in idxs if _half_of(records[i]['eff_d']) == 'H1'
        )
        h2_d = sum(
            ((float(ex_m[i][0]) - float(records[i]['orig_y'])) if i in ex_m else 0.0)
            for i in idxs if _half_of(records[i]['eff_d']) == 'H2'
        )
        return {
            'n': len(idxs),
            'delta': round(float(sum(deltas)), 2),
            'h1_delta': round(float(h1_d), 2),
            'h2_delta': round(float(h2_d), 2),
            'winners_cut': int(w_cut),
            'losers_saved': int(l_sav),
        }

    # On shared B0 trades, compare B exit vs L60 exit directly
    both_b_delta = sum(float(ex_map_b[i][0]) - float(records[i]['orig_y']) for i in both)
    both_l_delta = sum(float(ex_map_l60[i][0]) - float(records[i]['orig_y']) for i in both)
    both_b_minus_l = sum(float(ex_map_b[i][0]) - float(ex_map_l60[i][0]) for i in both)
    b_earlier_cnt = sum(1 for i in both if ex_map_b[i][1] < ex_map_l60[i][1])

    return {
        'code': rule_code,
        'n_b0_exits_rule': len(b_ids),
        'n_b0_exits_l60': len(l_ids),
        'n_both': len(both),
        'n_only_rule': len(only_b),
        'n_only_l60': len(only_l),
        'n_union': len(union),
        'both_rule_delta_vs_b0': round(float(both_b_delta), 2),
        'both_l60_delta_vs_b0': round(float(both_l_delta), 2),
        'both_rule_minus_l60': round(float(both_b_minus_l), 2),
        'both_rule_earlier_count': int(b_earlier_cnt),
        'only_rule_stats': _slice_stats(only_b, ex_map_b),
        'only_l60_stats': _slice_stats(only_l, ex_map_l60),
        'union_rule_stats': _slice_stats(union, ex_map_b),
        'union_l60_stats': _slice_stats(union, ex_map_l60),
    }


def run_j115(window_start=WINDOW_START, window_end=WINDOW_END, n_placebo=TITE.N_PLACEBO_SEEDS):
    assert window_end < '2026-11-27', f'Window must stay strictly before 2026-11-27 (got {window_end})'
    df = FSE_RUN.load_j110_dataset(window_start=window_start, window_end=window_end)
    if 'mae_pts_LIVE' not in df.columns:
        out_fp = SD.resolve_data_path('scratch/fire_sim/fire_sim_outcomes.parquet')
        mae_df = pd.read_parquet(out_fp, columns=['id', 'mae_pts_LIVE'])
        df = df.merge(mae_df, on='id', how='left')

    bars_df = FSE_RUN._load_bars_from_pg(bar_start='2026-06-15', bar_end='2026-11-26 23:59:59')
    bar_idx = STE.build_vol_clock_bar_index(bars_df)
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

    b0_res = TITE.simulate_book_landmark(records, day_mask_b0, day_reasons_b0, blind_mask, sig_cls)
    parity_mismatches = int(np.sum(b0_res['taken'] != b0_taken_ref))
    if parity_mismatches != 0:
        raise RuntimeError(f'B0 parity failed: {parity_mismatches} mismatches')

    prop_b0 = TITA.prop_eval_for_book(df, b0_res)
    prop_b0_ref = T.simulate_prop_eval(df, b0_taken_ref)
    prop_parity_diff = round(abs(prop_b0['net'] - prop_b0_ref['net']), 4)

    # Causal pools shared by A and B (zero lookahead: exit_abs < dec_t(d, sess))
    pools = STE._build_causal_pools_by_day(df, all_days, tick_cache)
    a_thresh_map = STE.compute_causal_sigma_hold_by_day(df, all_days, tick_cache, pools=pools)
    b_denom_map = STE.compute_causal_vol_clock_denom_by_day(df, all_days, tick_cache, bar_idx, pools=pools)
    j110_x_map = FSE.compute_causal_stale_x_by_day(df, all_days, quantiles=(0.50, 0.75, 0.90))

    # Precompute causal trigger lookups across all eligible non-blind non-demoted filled fires
    a_exit_lookup = {float(k): {} for k in STE.K_VALUES}
    a_state_lookup = {float(k): {} for k in STE.K_VALUES}
    b_exit_lookup = {float(k): {} for k in STE.K_VALUES}
    b_state_lookup = {float(k): {} for k in STE.K_VALUES}

    j110_exit_lookup = {float(q): {} for q in (0.75, 0.90)}
    l60_exit_lookup = {}
    l60_state_lookup = {}

    for idx, rec in enumerate(records):
        if blind_mask[idx] or rec['is_demoted'] or not rec['filled']:
            continue
        u = rec['unit_dir']
        d = rec['eff_d']

        # Interpretation A lookups (include AMT_TELL only for descriptive separate check; never modified in rules)
        for k in STE.K_VALUES:
            x_rec = a_thresh_map.get((u, d, float(k)))
            x_min = x_rec[0] if x_rec else None
            if x_min is None or not math.isfinite(x_min):
                continue
            t_cut = rec['et_entry_ns'] + int(round(float(x_min) * float(FSE.NS_PER_MIN)))
            if not (rec['et_entry_ns'] <= t_cut < rec['et_exit_ns']):
                continue
            ex_bar = FSE.next_bar_open_ns(t_cut)
            new_y, new_et, new_bk, _, new_mae, mod = TITE.resim_exit_with_mae(tick_cache, mae_cache, rec, ex_bar)
            if mod:
                a_exit_lookup[float(k)][idx] = (new_y, new_et, new_bk, new_mae, mod)
                a_state_lookup[float(k)][idx] = STE.causal_mfe_and_open_at_ns(rec, t_cut, bar_idx)

        # Interpretation B lookups
        d_rec = b_denom_map.get((u, d))
        d_pts = d_rec['d_pts'] if d_rec else None
        crossings = STE.find_vol_clock_crossings(rec, d_pts, bar_idx, k_values=STE.K_VALUES)
        for k, st_b in crossings.items():
            ex_bar = FSE.next_bar_open_ns(st_b['t_ns'])
            new_y, new_et, new_bk, _, new_mae, mod = TITE.resim_exit_with_mae(tick_cache, mae_cache, rec, ex_bar)
            if mod:
                b_exit_lookup[float(k)][idx] = (new_y, new_et, new_bk, new_mae, mod)
                b_state_lookup[float(k)][idx] = st_b

        if rec['is_exempt_tell']:
            continue

        # J110 percentile reference (T1_q75, T1_q90, T2_q75)
        for q in (0.75, 0.90):
            xr = j110_x_map.get((u, d, float(q)))
            xm = xr[0] if xr else None
            if xm is not None and math.isfinite(xm):
                t_cut = rec['et_entry_ns'] + int(round(float(xm) * float(FSE.NS_PER_MIN)))
                if rec['et_entry_ns'] <= t_cut < rec['et_exit_ns']:
                    ex_bar = FSE.next_bar_open_ns(t_cut)
                    new_y, new_et, new_bk, _, new_mae, mod = TITE.resim_exit_with_mae(tick_cache, mae_cache, rec, ex_bar)
                    if mod:
                        j110_exit_lookup[float(q)][idx] = (new_y, new_et, new_bk, new_mae, mod)

        # J113 L60_NO_FAV_010 reference
        t_60 = rec['et_entry_ns'] + 60 * FSE.NS_PER_MIN
        if rec['et_entry_ns'] <= t_60 < rec['et_exit_ns']:
            ex_bar = FSE.next_bar_open_ns(t_60)
            new_y, new_et, new_bk, _, new_mae, mod = TITE.resim_exit_with_mae(tick_cache, mae_cache, rec, ex_bar)
            if mod:
                l60_exit_lookup[idx] = (new_y, new_et, new_bk, new_mae, mod)
                l60_state_lookup[idx] = TITE.compute_landmark_state(rec, 60, bar_idx, {'sess_cum': {}, 'all_days': [], 'day_pos': {}})

    # Descriptive landmark value-of-holding (including AMT_TELL isolated)
    desc_landmarks = {}
    for k in STE.K_VALUES:
        desc_landmarks[f'A_K{int(round(k * 10))}'] = _describe_landmark_set(
            records, b0_res['taken'], a_exit_lookup[float(k)], a_state_lookup[float(k)], thirds, f'A_K{k:.1f}', 20261126 + int(k * 100),
        )
        desc_landmarks[f'B_K{int(round(k * 10))}'] = _describe_landmark_set(
            records, b0_res['taken'], b_exit_lookup[float(k)], b_state_lookup[float(k)], thirds, f'B_K{k:.1f}', 20261226 + int(k * 100),
        )

    # Exclude AMT_TELL from rule exit_lookups
    non_tell_a_exit = {k: {i: v for i, v in mp.items() if not records[i]['is_exempt_tell']} for k, mp in a_exit_lookup.items()}
    non_tell_b_exit = {k: {i: v for i, v in mp.items() if not records[i]['is_exempt_tell']} for k, mp in b_exit_lookup.items()}

    dates_arr = df['eff_session_date'].astype(str).values
    is_rth_arr = (df['sess'].astype(str).values == 'RTH')
    tell_mask = np.array([r['is_exempt_tell'] for r in records], dtype=bool)
    non_tell_arr = ~tell_mask

    # Build the 12 primary rule specs (6 A + 6 B)
    rule_specs = []
    for k in STE.K_VALUES:
        ks = int(round(k * 10))
        rule_specs.append({
            'code': f'A1_K{ks}', 'interp': 'A', 'variant': 'A1', 'k': float(k), 'm': None,
            'exit_lookup': non_tell_a_exit[float(k)],
            'cond_fn': lambda idx, kk=float(k): True,
        })
        rule_specs.append({
            'code': f'A2_K{ks}', 'interp': 'A', 'variant': 'A2', 'k': float(k), 'm': 0.10,
            'exit_lookup': non_tell_a_exit[float(k)],
            'cond_fn': lambda idx, kk=float(k): math.isfinite(a_state_lookup[kk][idx]['r_mfe']) and a_state_lookup[kk][idx]['r_mfe'] < 0.10,
        })
    for k in STE.K_VALUES:
        ks = int(round(k * 10))
        for m in STE.M_VALUES:
            ms = int(round(m * 100))
            rule_specs.append({
                'code': f'B_K{ks}_M{ms:03d}', 'interp': 'B', 'variant': f'B_M{ms:03d}', 'k': float(k), 'm': float(m),
                'exit_lookup': non_tell_b_exit[float(k)],
                'cond_fn': lambda idx, kk=float(k), mm=float(m): math.isfinite(b_state_lookup[kk][idx]['r_mfe']) and b_state_lookup[kk][idx]['r_mfe'] < mm,
            })

    def _eval_rule(code, interp, k_val, m_val, ex_lookup, cond_fn, sess_filter=None, seed_off=0):
        ex_map = {}
        for idx in ex_lookup:
            if sess_filter is not None and records[idx]['sess'] != sess_filter:
                continue
            if cond_fn(idx):
                ex_map[idx] = ex_lookup[idx]
        sim_res = TITE.simulate_book_landmark(
            records, day_mask_b0, day_reasons_b0, blind_mask, sig_cls, early_exit_map=ex_map,
        )
        ev_all = FSE_RUN._evaluate_arm_vs_base(df, sim_res, b0_res, sim_res['stats']['exits'], seed=TITE.BOOT_SEED + seed_off)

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

        plac = run_matched_placebo_with_dd(
            records, day_mask_b0, day_reasons_b0, blind_mask, sig_cls, b0_res, sim_res,
            ex_lookup, n_seeds=n_placebo, seed_base=TITE.PLACEBO_SEED + seed_off * 10000, seed_tag=seed_off + 1,
        )
        prop_res = TITA.prop_eval_for_book(df, sim_res)
        cost_side = TITA._cost_side_summary(sim_res, ev_all, prop_res, prop_b0)
        # Elapsed trigger times summary
        trig_mins = []
        st_src = a_state_lookup.get(k_val) if interp == 'A' else (b_state_lookup.get(k_val) if interp == 'B' else None)
        if st_src is not None:
            for ev in sim_res['events']:
                if ev['idx'] in st_src:
                    trig_mins.append(float(st_src[ev['idx']]['elapsed_min']))
        return {
            'code': code,
            'interp': interp,
            'k': k_val,
            'm': m_val,
            'sess_filter': sess_filter or 'ALL',
            'b0_eval': ev_all,
            'h1_scope_eval': h1_sc,
            'h2_scope_eval': h2_sc,
            'placebo': {k: v for k, v in plac.items() if k != 'h2_deltas'},
            'cost_side': cost_side,
            'median_trigger_min': round(float(np.median(trig_mins)), 1) if trig_mins else None,
            '_p_boot_h2': h2_sc['p_boot'],
            '_ex_map': ex_map,
        }

    cand_rules = {}
    cand_comps = []
    for idx_r, sp in enumerate(rule_specs):
        obj = _eval_rule(
            sp['code'], sp['interp'], sp['k'], sp['m'], sp['exit_lookup'], sp['cond_fn'],
            sess_filter=None, seed_off=idx_r + 1,
        )
        cand_rules[sp['code']] = obj
        cand_comps.append({'code': sp['code'], 'p_boot': obj['_p_boot_h2']})

    # H1 walk-forward picks (requiring N_exits_H1 >= 20)
    elig_h1 = [o for o in cand_rules.values() if o['cost_side']['exits_h1'] >= TITE.MIN_CELL_N] or list(cand_rules.values())
    pooled_h1_pick = max(elig_h1, key=lambda o: float(o['b0_eval']['H1']['delta']))

    rth_cands, glx_cands = [], []
    for sp in rule_specs:
        for sess_f, bucket in (('RTH', rth_cands), ('GLX', glx_cands)):
            ex_m = {
                idx: sp['exit_lookup'][idx]
                for idx in sp['exit_lookup']
                if records[idx]['sess'] == sess_f and _half_of(records[idx]['eff_d']) == 'H1' and sp['cond_fn'](idx)
            }
            sim_h1 = TITE.simulate_book_landmark(records, day_mask_b0, day_reasons_b0, blind_mask, sig_cls, early_exit_map=ex_m)
            arm_p = np.where(sim_h1['taken'], sim_h1['eff_pnl'], 0.0)
            bas_p = np.where(b0_res['taken'], b0_res['eff_pnl'], 0.0)
            diff_nt = np.where(non_tell_arr, arm_p - bas_p, 0.0)
            m_h1s = (dates_arr <= H1_END) & (is_rth_arr if sess_f == 'RTH' else ~is_rth_arr)
            bucket.append({'spec': sp, 'n_h1': sim_h1['stats']['exits'], 'h1_delta': float(diff_nt[m_h1s].sum())})

    rth_elig = [x for x in rth_cands if x['n_h1'] >= TITE.MIN_CELL_N] or rth_cands
    glx_elig = [x for x in glx_cands if x['n_h1'] >= TITE.MIN_CELL_N] or glx_cands
    rth_best = max(rth_elig, key=lambda x: x['h1_delta'])['spec']
    glx_best = max(glx_elig, key=lambda x: x['h1_delta'])['spec']

    rth_pick_obj = _eval_rule(
        'RTH_H1_PICK', rth_best['interp'], rth_best['k'], rth_best['m'], rth_best['exit_lookup'], rth_best['cond_fn'],
        sess_filter='RTH', seed_off=20,
    )
    glx_pick_obj = _eval_rule(
        'GLX_H1_PICK', glx_best['interp'], glx_best['k'], glx_best['m'], glx_best['exit_lookup'], glx_best['cond_fn'],
        sess_filter='GLX', seed_off=21,
    )
    session_picks = {'RTH_H1_PICK': rth_pick_obj, 'GLX_H1_PICK': glx_pick_obj}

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
        obj['verdict_h2'] = TITA._h2_verdict(
            obj['h2_scope_eval'], obj['cost_side']['exits_h2'], obj['placebo']['h2_rule_pct'], obj['p_holm_14'],
        )
        if obj['verdict_h2'] == 'WORKS':
            works_list.append(code)

    for code, obj in session_picks.items():
        obj.pop('_p_boot_h2', None)
        obj['p_holm_14'] = c14_map[code]['p_holm']
        pct_key = 'rth_h2_rule_pct' if code == 'RTH_H1_PICK' else 'glx_h2_rule_pct'
        obj['verdict_h2'] = TITA._h2_verdict(
            obj['h2_scope_eval'], obj['cost_side']['exits_h2'], obj['placebo'][pct_key], obj['p_holm_14'],
        )
        if obj['verdict_h2'] == 'WORKS':
            works_list.append(code)

    # Reference baselines: J110 percentile rules (T1_q75, T1_q90, T2_q75) & J113 L60_NO_FAV_010
    def _j110_t2_cond(idx_i):
        xr = j110_x_map.get((records[idx_i]['unit_dir'], records[idx_i]['eff_d'], 0.75))
        if not xr or xr[0] is None:
            return False
        t_st = records[idx_i]['et_entry_ns'] + int(round(float(xr[0]) * float(FSE.NS_PER_MIN)))
        mtm_v = FSE.causal_mtm_dollars(bar_idx, t_st, records[idx_i]['entry_px'], records[idx_i]['dir_sign'])
        return (mtm_v is not None) and (mtm_v <= 0.0)

    j110_refs = {
        'J110_T1_q75': _eval_rule('J110_T1_q75', 'J110', 0.75, None, j110_exit_lookup[0.75], lambda i: True, seed_off=30),
        'J110_T1_q90': _eval_rule('J110_T1_q90', 'J110', 0.90, None, j110_exit_lookup[0.90], lambda i: True, seed_off=31),
        'J110_T2_q75': _eval_rule('J110_T2_q75', 'J110', 0.75, 0.0, j110_exit_lookup[0.75], _j110_t2_cond, seed_off=32),
    }
    l60_ref = _eval_rule(
        'L60_NO_FAV_010', 'J113', 60, 0.10, l60_exit_lookup,
        lambda i: TITE.eval_trigger(l60_state_lookup[i], 'NO_FAV_010'),
        seed_off=33,
    )
    for o in list(j110_refs.values()) + [l60_ref]:
        o.pop('_p_boot_h2', None)
        o['verdict_h2'] = TITA._h2_verdict(
            o['h2_scope_eval'], o['cost_side']['exits_h2'], o['placebo']['h2_rule_pct'], None,
        )

    # Head-to-head comparison vs L60_NO_FAV_010 on B0 taken trades for all B rules
    l60_ex_map = l60_ref.pop('_ex_map')
    head_to_head_b_vs_l60 = {}
    for code, obj in cand_rules.items():
        ex_m = obj.pop('_ex_map')
        if obj['interp'] == 'B':
            head_to_head_b_vs_l60[code] = _head_to_head_vs_l60(code, b0_res['taken'], ex_m, l60_ex_map, records)
    for obj in list(session_picks.values()) + list(j110_refs.values()):
        obj.pop('_ex_map', None)

    return {
        'generated_at': dt.datetime.now().isoformat(timespec='seconds'),
        'window': f'{window_start}..{window_end}',
        'prereg': 'docs/SIGMA_TIME_EXIT_PREREG_20261126.md',
        'look_family': 'sigma_time_exit_20261126',
        'look_id': 565,
        'parity': {
            'b0_mismatches': parity_mismatches,
            'b0_trades': int(b0_taken_ref.sum()),
            'b0_net': round(float(np.where(b0_res['taken'], b0_res['eff_pnl'], 0.0).sum()), 2),
            'b0_max_dd': FSE_RUN._book_metrics_from_arrays(dates_arr, b0_res['taken'], b0_res['eff_pnl'])['max_trailing_dd'],
            'b0_prop_eval': prop_b0,
            'prop_parity_diff': prop_parity_diff,
            'clean_pool_rows': int(len(df)),
            'sessions': int(len(all_days)),
        },
        'descriptive_landmarks': desc_landmarks,
        'walk_forward': {
            'pooled_h1_pick_code': pooled_h1_pick['code'],
            'rth_h1_pick_source': rth_best['code'],
            'glx_h1_pick_source': glx_best['code'],
            'candidate_rules': cand_rules,
            'session_picks': session_picks,
            'works_rules': works_list,
        },
        'references': {
            'j110_percentile': j110_refs,
            'l60_no_fav_010': l60_ref,
        },
        'head_to_head_b_vs_l60': head_to_head_b_vs_l60,
    }


def write_markdown_report(p, out_md_path):
    """Write human-readable reports/sigma_time_exit_2026-11-26.md."""
    par = p['parity']
    wf = p['walk_forward']
    pb0 = par['b0_prop_eval']
    lines = [
        '# J115: Triggered Standard-Deviation Time Exits (Sigma Hold Time & Volatility Clock)',
        '',
        f"**Window:** `{p['window']}` (`{par['sessions']}` sessions, `{par['clean_pool_rows']}` clean non-blind fires, `B0` `{par['b0_trades']}` trades / `${par['b0_net']:+.2f}` / max DD `${par['b0_max_dd']:.2f}`)  ",
        f"**B0 Parity:** `{par['b0_mismatches']}` mismatches vs `tournament.simulate_book(DEFAULT_CHAMPION_SPEC)`; prop eval parity diff `${par['prop_parity_diff']}`  ",
        f"**Prereg / Look:** [{p['prereg']}](../{p['prereg']}) · Look `#{p['look_id']}` (`{p['look_family']}`, `14` primary tests) · Register row `194`",
        '',
        '## 1. Primary Results (`12` A/B Rules + `2` Session H1 Picks, Holm across `14` tests)',
        '',
        f"- **H1 Pooled Pick:** `{wf['pooled_h1_pick_code']}` · **H1 RTH Pick:** `{wf['rth_h1_pick_source']}` (`RTH_H1_PICK`) · **H1 GLX Pick:** `{wf['glx_h1_pick_source']}` (`GLX_H1_PICK`)",
        f"- **Rules Passing `WORKS` Gate:** `{wf['works_rules']}`",
        '',
        '| Rule | Exits (H1/H2) | Med Trig | All Delta ($) | H1 ($) | H2 ($) | H2 CI80 | H2 JK | H2 Plac Pct (Med) | Holm p(14) | DD Diff (Plac Med/Pct) | RTH / GLX ($) | Verdict |',
        '|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---|---|---|',
    ]
    all14 = list(wf['candidate_rules'].values()) + list(wf['session_picks'].values())
    for o in all14:
        cs = o['cost_side']
        ev = o['b0_eval']
        h1_sc = o['h1_scope_eval']
        h2_sc = o['h2_scope_eval']
        pl = o['placebo']
        pct = pl['rth_h2_rule_pct'] if o['code'] == 'RTH_H1_PICK' else (pl['glx_h2_rule_pct'] if o['code'] == 'GLX_H1_PICK' else pl['h2_rule_pct'])
        med = pl['rth_h2_median_delta'] if o['code'] == 'RTH_H1_PICK' else (pl['glx_h2_median_delta'] if o['code'] == 'GLX_H1_PICK' else pl['h2_median_delta'])
        lines.append(
            f"| `{o['code']}` | {cs['exits_total']} ({cs['exits_h1']}/{cs['exits_h2']}) | {o['median_trigger_min']}m | "
            f"${ev['ALL']['delta']:+.2f} | ${h1_sc['delta']:+.2f} | ${h2_sc['delta']:+.2f} | {h2_sc['ci80']} | {h2_sc['jackknife_delta']} | "
            f"{pct}% (${med:+.2f}) | {o['p_holm_14']} | ${cs['dd_diff_all']:+.2f} (${pl['all_median_dd_diff']:+.2f}, {pl['all_dd_better_pct']}%) | "
            f"${ev['RTH']['delta']:+.2f} / ${ev['GLX']['delta']:+.2f} | **{o['verdict_h2']}** |"
        )

    lines.extend([
        '',
        '## 2. Reference Baselines (J110 Percentile & J113 `L60_NO_FAV_010`)',
        '',
        '| Reference | Exits (H1/H2) | All Delta ($) | H1 ($) | H2 ($) | H2 CI80 | H2 JK | H2 Plac Pct (Med) | DD Diff (Plac Med/Pct) | RTH / GLX ($) |',
        '|---|---:|---:|---:|---:|---|---:|---:|---|---|',
    ])
    refs = list(p['references']['j110_percentile'].values()) + [p['references']['l60_no_fav_010']]
    for o in refs:
        cs = o['cost_side']
        ev = o['b0_eval']
        pl = o['placebo']
        lines.append(
            f"| `{o['code']}` | {cs['exits_total']} ({cs['exits_h1']}/{cs['exits_h2']}) | ${ev['ALL']['delta']:+.2f} | "
            f"${o['h1_scope_eval']['delta']:+.2f} | ${o['h2_scope_eval']['delta']:+.2f} | {o['h2_scope_eval']['ci80']} | {o['h2_scope_eval']['jackknife_delta']} | "
            f"{pl['h2_rule_pct']}% (${pl['h2_median_delta']:+.2f}) | ${cs['dd_diff_all']:+.2f} (${pl['all_median_dd_diff']:+.2f}, {pl['all_dd_better_pct']}%) | "
            f"${ev['RTH']['delta']:+.2f} / ${ev['GLX']['delta']:+.2f} |"
        )

    lines.extend([
        '',
        '## 3. Head-to-Head: Volatility Clock (B) vs `L60_NO_FAV_010` on Fixed B0 Taken Trades',
        '',
        '| B Rule | Exits B / L60 | Overlap | Only B (N, $) | Only L60 (N, $) | Overlap (B vs B0 / L60 vs B0 / B-L60) | Union (B $ / L60 $) |',
        '|---|---:|---:|---|---|---|---|',
    ])
    for code, hh in p['head_to_head_b_vs_l60'].items():
        ob = hh['only_rule_stats']
        ol = hh['only_l60_stats']
        ub = hh['union_rule_stats']
        ul = hh['union_l60_stats']
        lines.append(
            f"| `{code}` | {hh['n_b0_exits_rule']} / {hh['n_b0_exits_l60']} | {hh['n_both']} | "
            f"{ob['n']} (${ob['delta']:+.2f}; H1 ${ob['h1_delta']:+.2f}/H2 ${ob['h2_delta']:+.2f}) | "
            f"{ol['n']} (${ol['delta']:+.2f}; H1 ${ol['h1_delta']:+.2f}/H2 ${ol['h2_delta']:+.2f}) | "
            f"${hh['both_rule_delta_vs_b0']:+.2f} / ${hh['both_l60_delta_vs_b0']:+.2f} / ${hh['both_rule_minus_l60']:+.2f} | "
            f"${ub['delta']:+.2f} / ${ul['delta']:+.2f} |"
        )

    lines.extend([
        '',
        '## 4. Cost Side & Prop Eval View (`$2k` Trailing DD / `$3k` Target)',
        '',
        f"- **B0 Prop Eval Baseline:** net `${pb0['net']:+.2f}`, max DD `${pb0['max_trailing_dd']:.2f}`, passes `{pb0['passes']}`, busts `{pb0['busts']}`, prop_score `${pb0['prop_score']:+.2f}`",
        '',
        '| Rule | Winners Cut ($) | Losers Saved ($) | Avg Min Saved | Prop Net Diff | Prop DD Diff | Passes / Busts |',
        '|---|---:|---:|---:|---:|---:|---:|',
    ])
    for o in all14 + refs:
        cs = o['cost_side']
        pe = cs['prop_eval']
        pv = cs['prop_eval_vs_b0']
        lines.append(
            f"| `{o['code']}` | {cs['later_winners_cut']} (-${cs['later_winners_cut_cost']:.2f}) | "
            f"{cs['later_losers_saved']} (+${cs['later_losers_saved_gain']:.2f}) | {cs['avg_hold_min_saved']}m | "
            f"${pv['net_diff']:+.2f} | ${pv['dd_diff']:+.2f} | {pe['passes']} / {pe['busts']} |"
        )

    lines.extend([
        '',
        '## 5. Descriptive Landmarks (`hold - close_now`) & Frozen `AMT_TELL` Separate Report',
        '',
        '| Landmark | Scope | Open N | Med Elapsed | Mean Value of Holding | Total ($) | CI80 (Mean) | JK Best / Worst |',
        '|---|---|---:|---:|---:|---:|---|---:|',
    ])
    for lk, row in p['descriptive_landmarks'].items():
        for sc in ('POOLED', 'RTH', 'GLX', 'AMT_TELL'):
            s = row[sc]
            if s.get('n', 0) == 0:
                lines.append(f"| `{lk}` | {sc} | 0 | - | - | - | - | - |")
                continue
            note = ' (thin N<20)' if s['n'] < 20 else ''
            lines.append(
                f"| `{lk}` | {sc}{note} | {s['n']} | {s['median_elapsed_min']}m | ${s['mean_vh']:+.2f}/tr | ${s['total_vh']:+.2f} | "
                f"{s['ci80_mean']} | ${s['jk_drop_best_total']:+.2f} / ${s['jk_drop_worst_total']:+.2f} |"
            )

    os.makedirs(os.path.dirname(out_md_path), exist_ok=True)
    with open(out_md_path, 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(lines) + '\n')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--window-start', default=WINDOW_START)
    ap.add_argument('--window-end', default=WINDOW_END)
    ap.add_argument('--n-placebo', type=int, default=TITE.N_PLACEBO_SEEDS)
    ap.add_argument('--out-json', default=os.path.join(ROOT, 'reports', 'sigma_time_exit_2026-11-26.json'))
    ap.add_argument('--out-md', default=os.path.join(ROOT, 'reports', 'sigma_time_exit_2026-11-26.md'))
    args = ap.parse_args()

    res = FSE_RUN._json_safe(run_j115(window_start=args.window_start, window_end=args.window_end, n_placebo=args.n_placebo))
    os.makedirs(os.path.dirname(args.out_json), exist_ok=True)
    tmp = args.out_json + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(res, fh, indent=2)
    os.replace(tmp, args.out_json)
    write_markdown_report(res, args.out_md)
    print(f"Wrote {args.out_json} and {args.out_md}")
    wf = res['walk_forward']
    print(f"  H1 picks: pooled={wf['pooled_h1_pick_code']}, RTH={wf['rth_h1_pick_source']}, GLX={wf['glx_h1_pick_source']}")
    print(f"  WORKS: {wf['works_rules']}")
    for o in list(wf['candidate_rules'].values()) + list(wf['session_picks'].values()):
        print(
            f"  {o['code']:14s}: exits={o['cost_side']['exits_total']:3d}({o['cost_side']['exits_h1']:3d}/{o['cost_side']['exits_h2']:2d}) "
            f"ALL=${o['b0_eval']['ALL']['delta']:+8.2f} H1=${o['h1_scope_eval']['delta']:+8.2f} H2=${o['h2_scope_eval']['delta']:+8.2f} "
            f"pct={o['placebo']['h2_rule_pct'] if o['sess_filter']=='ALL' else (o['placebo']['rth_h2_rule_pct'] if o['sess_filter']=='RTH' else o['placebo']['glx_h2_rule_pct']):5.1f}% "
            f"dd=${o['cost_side']['dd_diff_all']:+8.2f} -> {o['verdict_h2']}"
        )


if __name__ == '__main__':
    main()
