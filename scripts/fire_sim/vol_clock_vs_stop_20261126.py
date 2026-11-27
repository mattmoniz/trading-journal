#!/usr/bin/env python3
"""J126: Can the Volatility Clock Replace or Widen the Stop? (Explore, History Only).

Prereg: docs/VOL_CLOCK_VS_STOP_PREREG_20261126.md
Family: sigma_time_exit_20261126 (Look #571, Register row 197)
Window: 2026-07-09..2026-11-25 (B0 book, fire_sim LIVE fills, 1 MNQ, $2/pt, $2 RT).
Sealed window untouched; blind forward tests masked; zero dates >= 2026-11-27.
AMT_TELL excluded from all pooled arms and reported separately.

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/vol_clock_vs_stop_20261126.py
"""
import argparse
import datetime as dt
import json
import math
import os
import sys
from collections import Counter, defaultdict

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
import vol_clock_vs_stop_engine as VCS  # noqa: E402
from vol_clock_vs_stop_report import write_markdown_report  # noqa: E402

WINDOW_START = '2026-07-09'
WINDOW_END = '2026-11-25'
H1_END = VCS.H1_END
H2_START = VCS.H2_START
ALPHA_HOLM = 0.10

ARM_SPECS = [
    {'code': 'A0', 'label': 'Current (1x stop + target + expiry)', 'stop_mult': 1.0, 'clock_mode': 'NONE'},
    {'code': 'A1', 'label': 'Current + clock (B_K20_M010 add-on)', 'stop_mult': 1.0, 'clock_mode': 'MFE_LT', 'k': 2.0, 'mfe_lt': 0.10},
    {'code': 'A2', 'label': 'NO STOP (target + expiry + clock only)', 'stop_mult': None, 'clock_mode': 'MFE_LT', 'k': 2.0, 'mfe_lt': 0.10},
    {'code': 'A2b', 'label': 'NO STOP + 3x backstop + target + expiry + clock', 'stop_mult': 3.0, 'clock_mode': 'MFE_LT', 'k': 2.0, 'mfe_lt': 0.10},
    {'code': 'A3_15X', 'label': 'Wider stop 1.5x + target + expiry + clock', 'stop_mult': 1.5, 'clock_mode': 'MFE_LT', 'k': 2.0, 'mfe_lt': 0.10},
    {'code': 'A3_20X', 'label': 'Wider stop 2.0x + target + expiry + clock', 'stop_mult': 2.0, 'clock_mode': 'MFE_LT', 'k': 2.0, 'mfe_lt': 0.10},
    {'code': 'A4_K10', 'label': 'Clock as stop (sigma>=1.0 & open<=-0.5R) + 3x backstop', 'stop_mult': 3.0, 'clock_mode': 'OPEN_LE', 'k': 1.0, 'r_open_le': -0.50},
    {'code': 'A4_K20', 'label': 'Clock as stop (sigma>=2.0 & open<=-0.5R) + 3x backstop', 'stop_mult': 3.0, 'clock_mode': 'OPEN_LE', 'k': 2.0, 'r_open_le': -0.50},
]


def _tail_metrics(pnls, records_meta, taken_mask):
    idx_list = np.flatnonzero(taken_mask)
    if len(idx_list) == 0:
        return {
            'p95_loss': 0.0, 'p95_all_loss': 0.0, 'p99_loss': 0.0,
            'loss_gt_500': 0, 'loss_gt_1000': 0,
            'worst_trade': {'pnl': 0.0, 'id': None, 'eff_d': None, 'setup_type': None, 'outcome': None},
        }
    vals = np.asarray(pnls[idx_list], dtype=float)
    losses = -vals[vals < 0.0]
    p95_loss = float(np.quantile(losses, 0.95)) if len(losses) else 0.0
    p95_all = float(np.quantile(-vals, 0.95))
    p99_loss = float(np.quantile(losses, 0.99)) if len(losses) else 0.0
    w_pos = int(np.argmin(vals))
    w_idx = int(idx_list[w_pos])
    w_rec = records_meta[w_idx]
    return {
        'p95_loss': round(p95_loss, 2),
        'p95_all_loss': round(p95_all, 2),
        'p99_loss': round(p99_loss, 2),
        'loss_gt_500': int(np.sum(vals < -500.0)),
        'loss_gt_1000': int(np.sum(vals < -1000.0)),
        'worst_trade': {
            'pnl': round(float(vals[w_pos]), 2),
            'id': int(w_rec['id']),
            'eff_d': str(w_rec['eff_d']),
            'sess': str(w_rec['sess']),
            'setup_type': str(w_rec['setup_type']),
            'outcome': str(w_rec.get('eff_outcome', w_rec['orig_outcome'])),
        },
    }


def _prop_eval_masked(df, taken_mask, eff_pnl, eff_exit_et, eff_mae_pts):
    df_p = df.copy()
    df_p['y'] = np.asarray(eff_pnl, dtype=float)
    df_p['exit_abs'] = pd.to_datetime(eff_exit_et, unit='ns')
    df_p['mae_pts_LIVE'] = np.asarray(eff_mae_pts, dtype=float)
    pe = T.simulate_prop_eval(df_p, taken_mask)
    return {k: v for k, v in pe.items() if k != 'curve'}


def _trade_changes_vs_a0(a0_pnl, arm_pnl, a0_taken, arm_taken, non_tell):
    both = a0_taken & arm_taken & non_tell
    idxs = np.flatnonzero(both)
    w_hurt_n = l_help_n = w_to_l = l_to_w = l_worse_n = 0
    w_hurt_cost = l_help_gain = l_worse_cost = 0.0
    for i in idxs:
        y0 = float(a0_pnl[i])
        y1 = float(arm_pnl[i])
        if y0 > 0.0:
            if y1 < y0 - 1e-6:
                w_hurt_n += 1
                w_hurt_cost += (y0 - y1)
            if y1 <= 0.0:
                w_to_l += 1
        elif y0 < 0.0:
            if y1 > y0 + 1e-6:
                l_help_n += 1
                l_help_gain += (y1 - y0)
                if y1 > 0.0:
                    l_to_w += 1
            elif y1 < y0 - 1e-6:
                l_worse_n += 1
                l_worse_cost += (y0 - y1)
    return {
        'a0_winners_hurt_n': int(w_hurt_n),
        'a0_winners_hurt_cost': round(float(w_hurt_cost), 2),
        'a0_winners_turned_loss_n': int(w_to_l),
        'a0_losers_helped_n': int(l_help_n),
        'a0_losers_helped_gain': round(float(l_help_gain), 2),
        'a0_losers_turned_win_n': int(l_to_w),
        'a0_losers_worsened_n': int(l_worse_n),
        'a0_losers_worsened_cost': round(float(l_worse_cost), 2),
    }


def _clock_stats(events):
    h1 = sum(1 for e in events if VCS.half_of(e['eff_d']) == 'H1')
    h2 = sum(1 for e in events if VCS.half_of(e['eff_d']) == 'H2')
    w_cut = sum(1 for e in events if e['preclock_y'] > 0.0)
    l_sav = sum(1 for e in events if e['preclock_y'] < 0.0)
    d_pre = sum(float(e['new_y']) - float(e['preclock_y']) for e in events)
    return {
        'total': len(events),
        'h1': int(h1),
        'h2': int(h2),
        'winners_cut': int(w_cut),
        'losers_saved': int(l_sav),
        'delta_vs_preclock': round(float(d_pre), 2),
    }


def _run_fixed_placebo(dates_arr, is_rth_arr, non_tell, b0_taken, arm_records, res_fixed, k_landmark_map, n_seeds, seed_tag):
    """200-seed matched random-exit placebo within the arm's own pre-clock stop regime."""
    if not k_landmark_map or not res_fixed['events']:
        return None
    k_counts = defaultdict(int)
    for ev in res_fixed['events']:
        k_counts[(VCS.half_of(ev['eff_d']), ev['sess'])] += 1

    open_pool = defaultdict(list)
    for idx, arec in enumerate(arm_records):
        if not bool(b0_taken[idx]) or arec['is_exempt_tell'] or not arec['filled']:
            continue
        if idx in k_landmark_map:
            open_pool[(VCS.half_of(arec['eff_d']), arec['sess'])].append(idx)

    nt_b0 = b0_taken & non_tell
    pre_pnl = np.array([r['orig_y'] for r in arm_records], dtype=float)
    pre_eff = np.where(nt_b0, pre_pnl, 0.0)
    pre_dd = FSE_RUN._book_metrics_from_arrays(dates_arr, nt_b0, pre_eff)['max_trailing_dd']

    h2_m = (dates_arr >= H2_START) & nt_b0
    all_m = nt_b0
    base_h2 = float(pre_eff[h2_m].sum())
    base_all = float(pre_eff[all_m].sum())

    rule_eff = np.where(nt_b0, res_fixed['eff_pnl'], 0.0)
    rule_h2_d = float(rule_eff[h2_m].sum()) - base_h2
    rule_all_d = float(rule_eff[all_m].sum()) - base_all
    rule_dd_d = FSE_RUN._book_metrics_from_arrays(dates_arr, nt_b0, rule_eff)['max_trailing_dd'] - pre_dd

    h2_deltas, all_deltas, dd_diffs = [], [], []
    for s in range(int(n_seeds)):
        rng = np.random.default_rng(int(TITE.PLACEBO_SEED) + s * 1009 + int(seed_tag) * 37)
        sim_pnl = pre_eff.copy()
        for (hf, ss), cnt in sorted(k_counts.items()):
            pool = open_pool.get((hf, ss), [])
            if cnt <= 0 or not pool:
                continue
            chosen = rng.choice(pool, size=min(int(cnt), len(pool)), replace=False)
            for c_idx in chosen:
                sim_pnl[int(c_idx)] = float(k_landmark_map[int(c_idx)][0])
        h2_deltas.append(round(float(sim_pnl[h2_m].sum()) - base_h2, 2))
        all_deltas.append(round(float(sim_pnl[all_m].sum()) - base_all, 2))
        dd_s = FSE_RUN._book_metrics_from_arrays(dates_arr, nt_b0, sim_pnl)['max_trailing_dd']
        dd_diffs.append(round(float(dd_s - pre_dd), 2))

    h2_arr = np.asarray(h2_deltas, dtype=float)
    all_arr = np.asarray(all_deltas, dtype=float)
    dd_arr = np.asarray(dd_diffs, dtype=float)
    return {
        'seeds': int(n_seeds),
        'rule_h2_delta_vs_prestop': round(rule_h2_d, 2),
        'rule_all_delta_vs_prestop': round(rule_all_d, 2),
        'h2_median_delta': round(float(np.median(h2_arr)), 2),
        'h2_rule_pct': round(float(np.mean(h2_arr <= rule_h2_d) * 100.0), 1),
        'all_median_delta': round(float(np.median(all_arr)), 2),
        'all_rule_pct': round(float(np.mean(all_arr <= rule_all_d) * 100.0), 1),
        'all_median_dd_diff': round(float(np.median(dd_arr)), 2),
        'all_dd_better_pct': round(float(np.mean(dd_arr >= rule_dd_d) * 100.0), 1),
    }


def _arm_verdict(code, h2_sc, n_changed_h2, dd_diff_vs_a0, placebo, p_holm):
    if code == 'A0':
        return 'BASELINE'
    d_h2 = float(h2_sc['delta'])
    ci80 = h2_sc['ci80']
    jk_ok = bool(h2_sc['jackknife_pass'])
    plac_pct = placebo['h2_rule_pct'] if placebo else 100.0
    if (
        n_changed_h2 >= 20
        and d_h2 > 0.0
        and ci80 is not None and ci80[0] > 0.0
        and jk_ok
        and p_holm is not None and p_holm <= ALPHA_HOLM
        and plac_pct >= 90.0
        and dd_diff_vs_a0 <= 0.0
    ):
        return 'WORKS'
    if d_h2 > 0.0 and plac_pct >= 50.0:
        return "CAN'T TELL YET"
    return "DOESN'T WORK"


def run_j126(window_start=WINDOW_START, window_end=WINDOW_END, n_placebo=TITE.N_PLACEBO_SEEDS):
    assert window_end < '2026-11-27', f'Must stay strictly before 2026-11-27 (got {window_end})'
    df = FSE_RUN.load_j110_dataset(window_start=window_start, window_end=window_end)
    if (df['eff_session_date'].astype(str) >= '2026-11-27').any():
        raise RuntimeError('Found dates >= 2026-11-27')
    if 'mae_pts_LIVE' not in df.columns:
        mae_df = pd.read_parquet(SD.resolve_data_path('scratch/fire_sim/fire_sim_outcomes.parquet'), columns=['id', 'mae_pts_LIVE'])
        df = df.merge(mae_df, on='id', how='left')

    bars_df = FSE_RUN._load_bars_from_pg(bar_start='2026-06-15', bar_end='2026-11-26 23:59:59')
    bars_df = bars_df[bars_df['ts'].dt.date.astype(str) < '2026-11-27'].copy()
    bar_idx = STE.build_vol_clock_bar_index(bars_df)
    tick_cache = FSE.TickSessionCache()

    all_days = sorted(df['eff_session_date'].astype(str).unique().tolist())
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

    b0_ref_lm = TITE.simulate_book_landmark(records, day_mask_b0, day_reasons_b0, blind_mask, sig_cls)
    b0_mismatches = int(np.sum(b0_ref_lm['taken'] != b0_taken_ref))
    if b0_mismatches != 0:
        raise RuntimeError(f'B0 parity failed: {b0_mismatches} mismatches')

    pools = STE._build_causal_pools_by_day(df, all_days, tick_cache)
    b_denom_map = STE.compute_causal_vol_clock_denom_by_day(df, all_days, tick_cache, bar_idx, pools=pools)

    dates_arr = df['eff_session_date'].astype(str).values
    is_rth_arr = (df['sess'].astype(str).values == 'RTH')
    tell_mask = np.array([r['is_exempt_tell'] for r in records], dtype=bool)
    non_tell = ~tell_mask
    nt_b0 = b0_taken_ref & non_tell

    preclock_cache = {}
    arm_builds = {}
    fixed_results = {}
    cascade_results = {}
    for spec in ARM_SPECS:
        code = spec['code']
        ab = VCS.build_arm_records_and_clock_maps(
            records, spec, b_denom_map, bar_idx, tick_cache, blind_mask, preclock_cache=preclock_cache,
        )
        arm_builds[code] = ab
        fixed_results[code] = VCS.apply_arm_to_fixed_b0(b0_taken_ref, ab['arm_records'], ab['clock_exit_map'])
        cascade_results[code] = VCS.simulate_arm_cascade_b0(
            records, ab['arm_records'], day_mask_b0, day_reasons_b0, blind_mask, sig_cls, ab['clock_exit_map'],
        )

    # J115 / J116 parity check on A1 (full B0 incl. frozen AMT_TELL delta_nt)
    a0_cas_all_pnl = np.where(cascade_results['A0']['taken'], cascade_results['A0']['eff_pnl'], 0.0)
    a1_cas_all_pnl = np.where(cascade_results['A1']['taken'], cascade_results['A1']['eff_pnl'], 0.0)
    a0_cas_dd = FSE_RUN._book_metrics_from_arrays(dates_arr, cascade_results['A0']['taken'], cascade_results['A0']['eff_pnl'])['max_trailing_dd']
    a1_cas_dd = FSE_RUN._book_metrics_from_arrays(dates_arr, cascade_results['A1']['taken'], cascade_results['A1']['eff_pnl'])['max_trailing_dd']
    j115_a1_delta = float(np.where(non_tell, a1_cas_all_pnl - a0_cas_all_pnl, 0.0).sum())
    j115_a1_dd_diff = float(a1_cas_dd - a0_cas_dd)
    j116_a1_fixed_delta = float(np.where(nt_b0, fixed_results['A1']['eff_pnl'] - fixed_results['A0']['eff_pnl'], 0.0).sum())

    # Score Fixed-B0 (primary, AMT_TELL excluded) and Cascade-B0 (secondary, AMT_TELL excluded)
    a0_fx_pnl = np.where(nt_b0, fixed_results['A0']['eff_pnl'], 0.0)
    a1_fx_pnl = np.where(nt_b0, fixed_results['A1']['eff_pnl'], 0.0)
    a0_fx_bm = FSE_RUN._book_metrics_from_arrays(dates_arr, nt_b0, a0_fx_pnl)

    a0_cas_nt_taken = cascade_results['A0']['taken'] & non_tell
    a0_cas_nt_pnl = np.where(a0_cas_nt_taken, cascade_results['A0']['eff_pnl'], 0.0)
    a0_cas_nt_bm = FSE_RUN._book_metrics_from_arrays(dates_arr, a0_cas_nt_taken, a0_cas_nt_pnl)

    fixed_arms_out = {}
    cascade_arms_out = {}
    holm_comps = []

    for idx_a, spec in enumerate(ARM_SPECS):
        code = spec['code']
        fx = fixed_results[code]
        ab = arm_builds[code]
        fx_pnl = np.where(nt_b0, fx['eff_pnl'], 0.0)
        fx_bm = FSE_RUN._book_metrics_from_arrays(dates_arr, nt_b0, fx_pnl)
        diff_a0 = fx_pnl - a0_fx_pnl
        diff_a1 = fx_pnl - a1_fx_pnl

        h1_sc = FSE_RUN._score_daily_deltas(dates_arr[dates_arr <= H1_END], diff_a0[dates_arr <= H1_END], seed=TITE.BOOT_SEED + 100 + idx_a)
        h2_sc = FSE_RUN._score_daily_deltas(dates_arr[dates_arr >= H2_START], diff_a0[dates_arr >= H2_START], seed=TITE.BOOT_SEED + 200 + idx_a)
        rth_sc = FSE_RUN._score_daily_deltas(dates_arr[is_rth_arr], diff_a0[is_rth_arr], seed=TITE.BOOT_SEED + 300 + idx_a)
        glx_sc = FSE_RUN._score_daily_deltas(dates_arr[~is_rth_arr], diff_a0[~is_rth_arr], seed=TITE.BOOT_SEED + 400 + idx_a)
        all_sc = FSE_RUN._score_daily_deltas(dates_arr, diff_a0, seed=TITE.BOOT_SEED + 500 + idx_a)

        # Build meta with effective outcome for worst_trade label
        meta_fx = []
        for i_r, r_a in enumerate(ab['arm_records']):
            rm = dict(r_a)
            rm['eff_outcome'] = fx['eff_outcome'][i_r]
            meta_fx.append(rm)
        tail = _tail_metrics(fx_pnl, meta_fx, nt_b0)
        prop_nt = _prop_eval_masked(df, nt_b0, fx_pnl, fx['eff_exit_et'], fx['eff_mae_pts'])
        chg = _trade_changes_vs_a0(a0_fx_pnl, fx_pnl, nt_b0, nt_b0, non_tell)
        c_st = _clock_stats(fx['events'])
        plac = _run_fixed_placebo(
            dates_arr, is_rth_arr, non_tell, b0_taken_ref, ab['arm_records'], fx, ab['k_landmark_map'], n_placebo, idx_a + 1,
        )
        n_changed_h2 = int(np.sum((np.abs(diff_a0) > 1e-6) & nt_b0 & (dates_arr >= H2_START)))
        out_mix = dict(Counter(str(x) for x in fx['eff_outcome'][nt_b0]))
        pre_y_arr = np.array([r['orig_y'] for r in ab['arm_records']], dtype=float)
        pre_eff_pnl = np.where(nt_b0, pre_y_arr, 0.0)
        d_stop_arr = pre_eff_pnl - a0_fx_pnl
        d_clk_arr = fx_pnl - pre_eff_pnl
        h1_m = dates_arr <= H1_END
        h2_m = dates_arr >= H2_START
        months_arr = np.array([d[:7] for d in dates_arr])
        monthly_d = {m: round(float(diff_a0[months_arr == m].sum()), 2) for m in sorted(set(months_arr))}
        mae_usd_arr = fx['eff_mae_pts'][nt_b0] * 2.0
        decomp = {
            'stop_delta_all': round(float(d_stop_arr.sum()), 2),
            'stop_delta_h1': round(float(d_stop_arr[h1_m].sum()), 2),
            'stop_delta_h2': round(float(d_stop_arr[h2_m].sum()), 2),
            'clock_delta_all': round(float(d_clk_arr.sum()), 2),
            'clock_delta_h1': round(float(d_clk_arr[h1_m].sum()), 2),
            'clock_delta_h2': round(float(d_clk_arr[h2_m].sum()), 2),
            'monthly_delta_vs_a0': monthly_d,
            'max_mae_usd': round(float(mae_usd_arr.max()), 2) if len(mae_usd_arr) else 0.0,
            'mae_gt_1000': int(np.sum(mae_usd_arr > 1000.0)),
            'mae_gt_2000': int(np.sum(mae_usd_arr > 2000.0)),
        }

        fixed_arms_out[code] = {
            'code': code,
            'label': spec['label'],
            'trades': int(nt_b0.sum()),
            'net': fx_bm['net'],
            'delta_vs_a0': round(float(diff_a0.sum()), 2),
            'delta_vs_a1': round(float(diff_a1.sum()), 2),
            'max_trailing_dd': fx_bm['max_trailing_dd'],
            'dd_diff_vs_a0': round(fx_bm['max_trailing_dd'] - a0_fx_bm['max_trailing_dd'], 2),
            'worst_trade': tail['worst_trade'],
            'p95_loss': tail['p95_loss'],
            'tail': tail,
            'decomp': decomp,
            'prop_eval': prop_nt,
            'trade_changes_vs_a0': chg,
            'clock_stats': c_st,
            'outcome_mix': out_mix,
            'all': all_sc,
            'h1': h1_sc,
            'h2': h2_sc,
            'rth': rth_sc,
            'glx': glx_sc,
            'placebo': plac,
            'n_changed_h2': n_changed_h2,
            '_p_boot_h2': h2_sc['p_boot'],
        }
        if code != 'A0':
            holm_comps.append({'code': code, 'p_boot': h2_sc['p_boot']})

        # Cascade-B0 secondary
        cs = cascade_results[code]
        cs_nt_taken = cs['taken'] & non_tell
        cs_nt_pnl = np.where(cs_nt_taken, cs['eff_pnl'], 0.0)
        cs_bm = FSE_RUN._book_metrics_from_arrays(dates_arr, cs_nt_taken, cs_nt_pnl)
        cs_diff = cs_nt_pnl - a0_cas_nt_pnl
        cs_h1 = FSE_RUN._score_daily_deltas(dates_arr[dates_arr <= H1_END], cs_diff[dates_arr <= H1_END], seed=TITE.BOOT_SEED + 600 + idx_a)
        cs_h2 = FSE_RUN._score_daily_deltas(dates_arr[dates_arr >= H2_START], cs_diff[dates_arr >= H2_START], seed=TITE.BOOT_SEED + 700 + idx_a)
        cs_tail = _tail_metrics(cs_nt_pnl, ab['arm_records'], cs_nt_taken)
        cs_prop = _prop_eval_masked(df, cs_nt_taken, cs_nt_pnl, cs['eff_exit_et'], cs['eff_mae_pts'])
        cascade_arms_out[code] = {
            'code': code,
            'trades': int(cs_nt_taken.sum()),
            'net': cs_bm['net'],
            'delta_vs_a0': round(float(cs_diff.sum()), 2),
            'max_trailing_dd': cs_bm['max_trailing_dd'],
            'dd_diff_vs_a0': round(cs_bm['max_trailing_dd'] - a0_cas_nt_bm['max_trailing_dd'], 2),
            'worst_trade': cs_tail['worst_trade'],
            'p95_loss': cs_tail['p95_loss'],
            'prop_eval': cs_prop,
            'h1': cs_h1,
            'h2': cs_h2,
            'clock_exits': int(cs['stats']['exits']),
        }

    T.apply_holm_stepdown(holm_comps, alpha=ALPHA_HOLM)
    holm_map = {c['code']: c['p_holm'] for c in holm_comps}
    for code, obj in fixed_arms_out.items():
        obj.pop('_p_boot_h2', None)
        p_h = holm_map.get(code)
        obj['p_holm_7'] = p_h
        obj['verdict_h2'] = _arm_verdict(
            code, obj['h2'], obj['n_changed_h2'], obj['dd_diff_vs_a0'], obj['placebo'], p_h,
        )

    # Walk-forward H1 -> H2 picks
    def _wf_pick(candidates):
        best_c = max(candidates, key=lambda c: float(fixed_arms_out[c]['h1']['delta']))
        o = fixed_arms_out[best_c]
        return {
            'picked_code': best_c,
            'candidates': list(candidates),
            'h1_delta': o['h1']['delta'],
            'h2_delta': o['h2']['delta'],
            'h2_ci80': o['h2']['ci80'],
            'h2_jackknife_delta': o['h2']['jackknife_delta'],
            'verdict_h2': o['verdict_h2'],
        }

    wf_out = {
        'WF_A3_H1_PICK': _wf_pick(['A3_15X', 'A3_20X']),
        'WF_A4_H1_PICK': _wf_pick(['A4_K10', 'A4_K20']),
        'WF_STOP_MOD_H1_PICK': _wf_pick(['A2', 'A2b', 'A3_15X', 'A3_20X', 'A4_K10', 'A4_K20']),
        'WF_ALL_H1_PICK': _wf_pick([s['code'] for s in ARM_SPECS if s['code'] != 'A0']),
    }

    # Per-family breakdown where N >= 20 (Fixed-B0)
    fam_groups = defaultdict(list)
    for i in np.flatnonzero(nt_b0):
        fam_groups[records[i]['switching_family']].append(i)
    fam_rows = []
    for fam, idxs in sorted(fam_groups.items()):
        if len(idxs) < 20:
            continue
        idx_arr = np.asarray(idxs, dtype=int)
        a0_f = float(fixed_results['A0']['eff_pnl'][idx_arr].sum())
        deltas = {}
        for spec in ARM_SPECS[1:]:
            c = spec['code']
            deltas[c] = round(float(fixed_results[c]['eff_pnl'][idx_arr].sum()) - a0_f, 2)
        fam_rows.append({'family': fam, 'n': len(idxs), 'a0_net': round(a0_f, 2), 'deltas': deltas})
    fam_rows.sort(key=lambda r: -r['n'])

    # AMT_TELL separate evaluation
    tell_idxs = np.flatnonzero(b0_taken_ref & tell_mask)
    tell_pnls_a0 = np.array([records[i]['orig_y'] for i in tell_idxs], dtype=float)
    tell_losses_a0 = -tell_pnls_a0[tell_pnls_a0 < 0.0]
    tell_out = {
        'n': int(len(tell_idxs)),
        'frozen_net': round(float(tell_pnls_a0.sum()), 2) if len(tell_idxs) else 0.0,
        'frozen_worst': round(float(tell_pnls_a0.min()), 2) if len(tell_idxs) else 0.0,
        'frozen_p95_loss': round(float(np.quantile(tell_losses_a0, 0.95)), 2) if len(tell_losses_a0) else 0.0,
        'arms': {},
    }
    if len(tell_idxs) > 0:
        unexempt_recs = [dict(r, is_exempt_tell=False) for r in records]
        tell_only_mask = b0_taken_ref & tell_mask
        for spec in ARM_SPECS[1:]:
            ab_t = VCS.build_arm_records_and_clock_maps(
                unexempt_recs, spec, b_denom_map, bar_idx, tick_cache, ~tell_only_mask, preclock_cache={},
            )
            fx_t = VCS.apply_arm_to_fixed_b0(tell_only_mask, ab_t['arm_records'], ab_t['clock_exit_map'])
            tp = fx_t['eff_pnl'][tell_idxs]
            tell_out['arms'][spec['code']] = {
                'net': round(float(tp.sum()), 2),
                'delta_vs_a0': round(float(tp.sum() - tell_pnls_a0.sum()), 2),
                'worst': round(float(tp.min()), 2),
                'clock_exits': int(fx_t['clock_exited'][tell_idxs].sum()),
            }

    return {
        'generated_at': dt.datetime.now().isoformat(timespec='seconds'),
        'window': f'{window_start}..{window_end}',
        'prereg': 'docs/VOL_CLOCK_VS_STOP_PREREG_20261126.md',
        'look_family': 'sigma_time_exit_20261126',
        'look_id': 571,
        'arm_order': [s['code'] for s in ARM_SPECS],
        'parity': {
            'b0_mismatches': b0_mismatches,
            'b0_trades': int(b0_taken_ref.sum()),
            'b0_non_tell_trades': int(nt_b0.sum()),
            'clean_pool_rows': int(len(df)),
            'sessions': int(len(all_days)),
            'j115_a1_cascade_exits': int(cascade_results['A1']['stats']['exits']),
            'j115_a1_cascade_delta': round(j115_a1_delta, 2),
            'j115_a1_cascade_dd_diff': round(j115_a1_dd_diff, 2),
            'j116_a1_fixed_exits': int(fixed_arms_out['A1']['clock_stats']['total']),
            'j116_a1_fixed_delta': round(j116_a1_fixed_delta, 2),
        },
        'fixed_b0': {'arms': fixed_arms_out},
        'cascade_b0': {'arms': cascade_arms_out},
        'walk_forward': wf_out,
        'family_breakdown_ge20': fam_rows,
        'amt_tell_separate': tell_out,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--window-start', default=WINDOW_START)
    ap.add_argument('--window-end', default=WINDOW_END)
    ap.add_argument('--n-placebo', type=int, default=TITE.N_PLACEBO_SEEDS)
    ap.add_argument('--out-json', default=os.path.join(ROOT, 'reports', 'vol_clock_vs_stop_2026-11-26.json'))
    ap.add_argument('--out-md', default=os.path.join(ROOT, 'reports', 'vol_clock_vs_stop_2026-11-26.md'))
    args = ap.parse_args()

    res = FSE_RUN._json_safe(run_j126(window_start=args.window_start, window_end=args.window_end, n_placebo=args.n_placebo))
    os.makedirs(os.path.dirname(args.out_json), exist_ok=True)
    tmp = args.out_json + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(res, fh, indent=2)
    os.replace(tmp, args.out_json)
    write_markdown_report(res, args.out_md)
    print(f"Wrote {args.out_json} and {args.out_md}")
    par = res['parity']
    print(f"Parity: B0 mismatches={par['b0_mismatches']} | J115 A1 cascade exits={par['j115_a1_cascade_exits']} delta=${par['j115_a1_cascade_delta']:+.2f} dd_diff=${par['j115_a1_cascade_dd_diff']:+.2f}")
    for c in res['arm_order']:
        o = res['fixed_b0']['arms'][c]
        pe = o['prop_eval']
        print(
            f"  {c:8s}: net=${o['net']:+9.2f} vsA0=${o['delta_vs_a0']:+8.2f} dd=${o['max_trailing_dd']:8.2f} "
            f"worst=${o['worst_trade']['pnl']:+8.2f} p95=${o['p95_loss']:7.2f} "
            f"prop={pe['passes']}P/{pe['busts']}B(${pe['net']:+.0f}) H1=${o['h1']['delta']:+8.2f} H2=${o['h2']['delta']:+8.2f} -> {o['verdict_h2']}"
        )


if __name__ == '__main__':
    main()
