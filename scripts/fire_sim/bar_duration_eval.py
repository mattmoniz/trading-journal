#!/usr/bin/env python3
"""Explore evaluation of 500V bar-duration + large-trade stress gate (J107).

Prereg: docs/BAR_DURATION_FEATURES_PREREG_20261126.md
Look: family='bar_duration_20261126' (logged in research_looks BEFORE running).

Tests:
  P1 (Primary): Unified candidate pool (2026-07-09..2026-11-25) layered on Champion B0
                (S2 + off-for-the-day + $1k DLL + AMT_TELL exempt + VACUUM_EXP demoted + blind masked).
                Halves: H1 <= 2026-10-10, H2 >= 2026-10-13 (hr-061).
                Walk-forward: H1 -> H2 frozen selection AND weekly expanding WF (after 40d warmup).
                Matched-rate random skip placebo (200 seeds) run through the exact same B0 simulator.
  P2 (2yr Tell): scripts/amt_vbars/trades_V1_explore.csv (2023-04-04..2025-05-16, 1,760 trades).
  P3 (2yr Fades): active_setups BACKFILL fades (2023-11-16..2025-03-20, is_cluster_primary, clean basis).

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/bar_duration_eval.py
"""
import argparse
import datetime as dt
import json
import math
import os
import sys

import numpy as np
import pandas as pd
import psycopg2

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MAIN_ROOT = '/home/mmoniz/trading-journal'

for _p in (HERE, os.path.join(ROOT, 'scripts', 'msm'), os.path.join(ROOT, 'scripts', 'amt_tell_live')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import bar_duration_features as BDF  # noqa: E402
import engine_b_ml as EB  # noqa: E402
import intraday_brakes as ib  # noqa: E402
import switch_day_replay as SD  # noqa: E402
import tournament as T  # noqa: E402

H1_END = '2026-10-10'
H2_START = '2026-10-13'
BOOT_N = 2000
BOOT_SEED = 20261126
RAND_SEEDS = 200
WARMUP_SESSIONS_WF = 40
MIN_H1_DISAGREED = 15

REAL_TRADE_FILTER_BASE = (
    "(resolution_method IS NULL OR (resolution_method <> 'RECOVERY_MTM' AND "
    "(resolution_method <> 'MARK_TO_MARKET' OR (expires_at IS NOT NULL AND resolved_at <= expires_at + interval '5 minutes')))) "
    "AND ib_window_stale_basis IS NOT TRUE "
    "AND stale_entry_price_basis IS NOT TRUE "
    "AND late_fill_past_expiry_basis IS NOT TRUE "
    "AND bad_bars_basis IS NOT TRUE "
    "AND stale_levels_basis IS NOT TRUE"
)


def build_grid():
    """Pre-registered parameter grid (zero cherry-picking)."""
    grid = []
    for sp in ('dur_z', 'dur_min10_z', 'dur_min30_z'):
        for kf in (1.0, 1.5, 2.0):
            for acc in ('none', 'accel3_lt_0', 'accel6_lt_0'):
                for bp in ('none', 'bp5_ge_1', 'bp15_ge_1'):
                    tag = f'{sp}__k{kf:.1f}__{acc}__{bp}'
                    grid.append({
                        'tag': tag,
                        'speed_col': sp,
                        'k_fast': kf,
                        'accel_mode': acc,
                        'bp_mode': bp,
                        'fades_only': True,
                    })
    return grid


def eval_stress_mask(feat_df, params):
    """Evaluate boolean skip mask on feat_df aligned to fires."""
    sp = params['speed_col']
    kf = float(params['k_fast'])
    acc = params['accel_mode']
    bp = params['bp_mode']

    v = pd.to_numeric(feat_df[sp], errors='coerce').values.astype(float)
    m = np.isfinite(v) & (-v >= kf)

    if acc == 'accel3_lt_0':
        a = pd.to_numeric(feat_df['dur_accel_3'], errors='coerce').values.astype(float)
        m &= np.isfinite(a) & (a < 0.0)
    elif acc == 'accel6_lt_0':
        a = pd.to_numeric(feat_df['dur_accel_6'], errors='coerce').values.astype(float)
        m &= np.isfinite(a) & (a < 0.0)

    if bp == 'bp5_ge_1':
        b = pd.to_numeric(feat_df['big_print_share5_z'], errors='coerce').values.astype(float)
        m &= np.isfinite(b) & (b >= 1.0)
    elif bp == 'bp15_ge_1':
        b = pd.to_numeric(feat_df['big_print_share15_z'], errors='coerce').values.astype(float)
        m &= np.isfinite(b) & (b >= 1.0)
    return m


def day_block_stats(df, mask_chal, mask_base, seed=BOOT_SEED, n_boot=BOOT_N):
    """Compute net, $/trade, DD, Prop Score, paired disagreed delta, CI80, CI95, p_boot, jackknife."""
    m0 = np.asarray(mask_base, dtype=bool)
    mk = np.asarray(mask_chal, dtype=bool)
    ys = df['y'].values.astype(float)
    dates = df['eff_session_date'].astype(str).values

    def _m(mask):
        pnl = np.where(mask, ys, 0.0)
        daily = pd.Series(pnl).groupby(dates, sort=True).sum()
        st = ib._equity_stats(daily)
        tr = int(mask.sum())
        net = float(st['net_dollars'])
        dd = float(st['max_drawdown'])
        return {
            'trades': tr,
            'net': round(net, 2),
            'per_trade': round(net / tr, 2) if tr > 0 else 0.0,
            'max_dd': round(dd, 2),
            'prop_score': round(net - T.PROP_DD_WEIGHT * dd, 2),
            'sessions': int(len(daily)),
        }

    bm = _m(m0)
    km = _m(mk)

    dis = (mk != m0)
    n_dis = int(dis.sum())
    if n_dis == 0:
        return {
            'base': bm, 'chal': km,
            'n_disagreed': 0, 'n_disagreed_sessions': 0,
            'delta': 0.0, 'delta_per_dis': 0.0,
            'ci80': None, 'ci95': None, 'p_boot': None,
            'jackknife_delta': None, 'best_day': None,
            'dd_diff': round(km['max_dd'] - bm['max_dd'], 2),
            'ps_diff': round(km['prop_score'] - bm['prop_score'], 2),
        }

    d_dis = np.where(mk[dis], ys[dis], 0.0) - np.where(m0[dis], ys[dis], 0.0)
    ds = pd.Series(d_dis).groupby(dates[dis], sort=True).sum()
    vals = ds.values.astype(float)
    g = len(vals)
    delta = float(vals.sum())
    best_i = int(np.argmax(vals))
    jk = round(delta - float(vals[best_i]), 2) if g >= 2 else None

    if g >= 2:
        rng = np.random.default_rng(seed)
        idx = rng.integers(0, g, size=(n_boot, g))
        boots = vals[idx].sum(axis=1)
        ci80 = [round(float(x), 2) for x in np.percentile(boots, [10.0, 90.0])]
        ci95 = [round(float(x), 2) for x in np.percentile(boots, [2.5, 97.5])]
        p_boot = round(float((1 + np.sum(boots <= 0.0)) / (n_boot + 1)), 4)
        se = float(math.sqrt(g * float(np.var(vals, ddof=1))))
        z = round(delta / se, 3) if se > 0 else None
    else:
        ci80 = ci95 = None
        p_boot = z = None

    return {
        'base': bm,
        'chal': km,
        'n_disagreed': n_dis,
        'n_disagreed_sessions': g,
        'delta': round(delta, 2),
        'delta_per_dis': round(delta / n_dis, 2),
        'z_score': z,
        'ci80': ci80,
        'ci95': ci95,
        'p_boot': p_boot,
        'jackknife_delta': jk,
        'best_day': {'date': str(ds.index[best_i]), 'delta': round(float(vals[best_i]), 2)},
        'dd_diff': round(km['max_dd'] - bm['max_dd'], 2),
        'ps_diff': round(km['prop_score'] - bm['prop_score'], 2),
    }


def _prepare_p1_context(fires, all_days, unit_stats, sig_class_map, blind_mask):
    """Precompute invariant B0 day-gate and fire arrays so 850+ skip evaluations run in ~0.01s each."""
    import heapq
    from collections import defaultdict

    day_mask, day_reasons = T._compute_day_gate_and_reasons(fires, all_days, 's2', None)
    n = len(fires)
    ids = fires['id'].astype(int).values
    dates = fires['eff_session_date'].astype(str).values
    udirs = fires['unit_dir'].astype(str).values
    stypes = fires['setup_type'].astype(str).values
    fired_ns = pd.to_datetime(fires['fired_ts']).values.astype('datetime64[ns]').astype(np.int64)
    exit_ns = pd.to_datetime(fires['exit_abs']).values.astype('datetime64[ns]').astype(np.int64)
    ys = fires['y'].values.astype(float)
    sig_cls = [sig_class_map.get(int(fid), 'NEUTRAL') for fid in ids]

    # Precompute session boundaries
    sess_bounds = []
    start_i = 0
    while start_i < n:
        cur_d = dates[start_i]
        end_i = start_i + 1
        while end_i < n and dates[end_i] == cur_d:
            end_i += 1
        sess_bounds.append((start_i, end_i))
        start_i = end_i

    is_demoted = np.array([T.is_demoted_setup(s) for s in stypes], dtype=bool)
    is_exempt = np.array([T.is_exempt_frozen_setup(s) for s in stypes], dtype=bool)

    def run_fast(skip_bool_mask=None):
        sk = np.zeros(n, dtype=bool) if skip_bool_mask is None else np.asarray(skip_bool_mask, dtype=bool)
        taken = np.zeros(n, dtype=bool)
        reasons = np.full(n, 'TAKEN', dtype=object)
        dll = T.DAILY_LOSS_LIMIT_USD
        for s_i, e_i in sess_bounds:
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
                if blind_mask[i]:
                    reasons[i] = 'MASKED_BLIND'
                    continue
                if is_demoted[i]:
                    reasons[i] = 'DEMOTED'
                    continue
                if is_exempt[i]:
                    if sess_realized <= -dll:
                        reasons[i] = 'DLL_1K'
                        continue
                    taken[i] = True
                    reasons[i] = 'EXEMPT_FROZEN'
                    heapq.heappush(sess_heap, (int(exit_ns[i]), int(ids[i]), float(ys[i])))
                    continue
                if not day_mask[i]:
                    reasons[i] = day_reasons[i]
                    continue
                res_u = unit_resolved[u]
                if sum(1 for sc in res_u if sc in ('FAIR-FIGHT', 'RUN_OVER')) >= 2 or ('RUN_OVER' in res_u[:2]):
                    reasons[i] = 'OFF_FOR_DAY'
                    continue
                if sk[i]:
                    reasons[i] = 'SIGNAL_SKIP_P2'
                    continue
                if sess_realized <= -dll:
                    reasons[i] = 'DLL_1K'
                    continue
                taken[i] = True
                reasons[i] = 'TAKEN'
                heapq.heappush(sess_heap, (int(exit_ns[i]), int(ids[i]), float(ys[i])))
                unit_pending[u].append((int(exit_ns[i]), int(ids[i]), sig_cls[i]))
        return taken, reasons

    return run_fast


def matched_random_placebo_p1(fires, run_fast, m0, r_chal, fade_mask, n_seeds=RAND_SEEDS):
    """200-seed matched-rate random skip placebo matching exact per-unit_dir direct skip count."""
    direct_skip = (r_chal == 'SIGNAL_SKIP_P2')
    eligible = fade_mask & (m0 | direct_skip)
    udirs = fires['unit_dir'].astype(str).values

    unit_pools = []
    for u in sorted(set(udirs.tolist())):
        pool_idx = np.flatnonzero(eligible & (udirs == u))
        k_u = int((direct_skip & (udirs == u)).sum())
        if k_u > 0 and len(pool_idx) > 0:
            unit_pools.append((pool_idx, min(k_u, len(pool_idx))))

    if not unit_pools:
        return {'seeds': 0, 'real_delta_pct': None}

    deltas = np.zeros(n_seeds, dtype=float)
    ps_diffs = np.zeros(n_seeds, dtype=float)
    ys = fires['y'].values.astype(float)
    dates = fires['eff_session_date'].astype(str).values
    b0_daily = pd.Series(np.where(m0, ys, 0.0)).groupby(dates, sort=True).sum()
    b0_st = ib._equity_stats(b0_daily)
    b0_ps = float(b0_st['net_dollars']) - T.PROP_DD_WEIGHT * float(b0_st['max_drawdown'])

    for s in range(n_seeds):
        rng = np.random.default_rng(BOOT_SEED + 1000 + s)
        rmask = np.zeros(len(fires), dtype=bool)
        for pool_idx, k_u in unit_pools:
            chosen = rng.choice(pool_idx, size=k_u, replace=False)
            rmask[chosen] = True
        m_r, _ = run_fast(rmask)
        r_daily = pd.Series(np.where(m_r, ys, 0.0)).groupby(dates, sort=True).sum()
        r_st = ib._equity_stats(r_daily)
        r_net = float(r_st['net_dollars'])
        r_ps = r_net - T.PROP_DD_WEIGHT * float(r_st['max_drawdown'])
        deltas[s] = r_net - float(b0_st['net_dollars'])
        ps_diffs[s] = r_ps - b0_ps

    return {
        'seeds': int(n_seeds),
        'total_direct_skips': int(sum(k for _, k in unit_pools)),
        'rand_delta_median': round(float(np.median(deltas)), 2),
        'rand_delta_p10': round(float(np.percentile(deltas, 10.0)), 2),
        'rand_delta_p90': round(float(np.percentile(deltas, 90.0)), 2),
        'rand_ps_diff_median': round(float(np.median(ps_diffs)), 2),
        '_deltas': deltas,
        '_ps_diffs': ps_diffs,
    }


def matched_random_placebo_flat(df, skip_mask, n_seeds=RAND_SEEDS):
    """Matched-rate random skip placebo for flat (non-path-dependent) P2 / P3 populations."""
    sk = np.asarray(skip_mask, dtype=bool)
    ys = df['y'].values.astype(float)
    dates = df['eff_session_date'].astype(str).values
    udirs = df['unit_dir'].astype(str).values

    base_daily = pd.Series(ys).groupby(dates, sort=True).sum()
    base_st = ib._equity_stats(base_daily)
    base_net = float(base_st['net_dollars'])
    base_ps = base_net - T.PROP_DD_WEIGHT * float(base_st['max_drawdown'])

    pools = []
    for u in sorted(set(udirs.tolist())):
        idx = np.flatnonzero(udirs == u)
        k_u = int(sk[idx].sum())
        if k_u > 0:
            pools.append((idx, k_u))

    if not pools:
        return {'seeds': 0}

    deltas = np.zeros(n_seeds, dtype=float)
    ps_diffs = np.zeros(n_seeds, dtype=float)
    for s in range(n_seeds):
        rng = np.random.default_rng(BOOT_SEED + 2000 + s)
        rm = np.zeros(len(df), dtype=bool)
        for idx, k_u in pools:
            rm[rng.choice(idx, size=k_u, replace=False)] = True
        r_daily = pd.Series(np.where(~rm, ys, 0.0)).groupby(dates, sort=True).sum()
        r_st = ib._equity_stats(r_daily)
        r_net = float(r_st['net_dollars'])
        r_ps = r_net - T.PROP_DD_WEIGHT * float(r_st['max_drawdown'])
        deltas[s] = r_net - base_net
        ps_diffs[s] = r_ps - base_ps

    return {
        'seeds': int(n_seeds),
        'total_skips': int(sk.sum()),
        'rand_delta_median': round(float(np.median(deltas)), 2),
        'rand_delta_p10': round(float(np.percentile(deltas, 10.0)), 2),
        'rand_delta_p90': round(float(np.percentile(deltas, 90.0)), 2),
        'rand_ps_diff_median': round(float(np.median(ps_diffs)), 2),
        '_deltas': deltas,
        '_ps_diffs': ps_diffs,
    }


def _pct_vs_rand(val, arr):
    if arr is None or len(arr) == 0:
        return None
    return round(float(np.mean(arr <= val) * 100.0), 1)


def _split_breakdown(df, m_chal, m_base):
    """RTH / GLX, H1 / H2 (where applicable), and per-unit_dir summaries."""
    out = {'by_sess': {}, 'by_unit_dir': []}
    for sess in ('RTH', 'GLX'):
        sm = (df['sess'].astype(str) == sess).values
        if sm.any():
            out['by_sess'][sess] = day_block_stats(df[sm].reset_index(drop=True), m_chal[sm], m_base[sm])
    for u, g in df.groupby('unit_dir', sort=True):
        um = (df['unit_dir'].astype(str) == u).values
        st = day_block_stats(g.reset_index(drop=True), m_chal[um], m_base[um])
        if st['n_disagreed'] > 0:
            out['by_unit_dir'].append({
                'unit_dir': u,
                'n_fires': int(len(g)),
                'n_disagreed': st['n_disagreed'],
                'delta': st['delta'],
                'delta_per_dis': st['delta_per_dis'],
                'base_net': st['base']['net'],
                'chal_net': st['chal']['net'],
            })
    out['by_unit_dir'].sort(key=lambda r: -abs(r['delta']))
    return out


def run_p1(feat_path=None):
    """Evaluate on P1: Unified Candidate Pool 2026-07-09..2026-11-25 against Champion B0."""
    SD.WINDOW_END = '2026-11-26'
    FT_win = '2026-11-26'
    import first_two_tell as FT
    FT.WINDOW_END = FT_win
    fires = EB.prepare_all_fires(window_end='2026-11-26')
    EB.assert_no_sealed_dates(fires['eff_session_date'], label='P1 fires')
    fires['y'] = fires['dollars_LIVE'].astype(float).fillna(0.0)
    fires['style_group'] = np.where(
        fires['bet_class'].astype(str).isin(['VALUE_FADE', 'GLOBEX_LEVEL']), 'FADE', 'CONT'
    )
    fires = fires.sort_values(['eff_session_date', 'fired_ts', 'id'], kind='mergesort').reset_index(drop=True)

    fp = feat_path or os.path.join(ROOT, 'scratch', 'fire_sim', 'bar_duration_features.parquet')
    if not os.path.exists(fp):
        fp = os.path.join(MAIN_ROOT, 'scratch', 'fire_sim', 'bar_duration_features.parquet')
    feats = pd.read_parquet(fp)
    fires = fires.merge(feats[['id'] + BDF.FEATURE_COLS], on='id', how='left')

    all_days = sorted(fires['eff_session_date'].astype(str).unique())
    unit_stats = T.compute_causal_unit_stats_by_day(fires, all_days, prop_risk_limit=T.PROP_RISK_LIMIT_USD)
    sig_class_map = T.build_sig_class_mix_map(fires)
    blind_mask = T.compute_blind_mask(fires)
    m0, r0 = T.simulate_book(
        fires, all_days, T.DEFAULT_CHAMPION_SPEC, unit_stats,
        sig_class_map=sig_class_map, blind_mask=blind_mask, return_reasons=True,
    )
    run_fast = _prepare_p1_context(fires, all_days, unit_stats, sig_class_map, blind_mask)
    m0_f, r0_f = run_fast(None)
    assert np.array_equal(m0, m0_f) and np.array_equal(r0, r0_f), 'Fast simulator parity mismatch vs tournament.simulate_book!'
    print('P1 parity vs tournament.simulate_book: EXACT', flush=True)

    fade_mask = (fires['style_group'].astype(str) == 'FADE').values
    dates_s = fires['eff_session_date'].astype(str)
    h1_m = (dates_s <= H1_END).values
    h2_m = (dates_s >= H2_START).values

    grid = build_grid()
    grid_rows = []
    masks_by_tag = {}
    reasons_by_tag = {}

    for g in grid:
        raw_skip = fade_mask & eval_stress_mask(fires, g)
        mk, rk = run_fast(raw_skip)
        masks_by_tag[g['tag']] = mk
        reasons_by_tag[g['tag']] = rk

        full_st = day_block_stats(fires, mk, m0)
        h1_st = day_block_stats(fires[h1_m].reset_index(drop=True), mk[h1_m], m0[h1_m])
        h2_st = day_block_stats(fires[h2_m].reset_index(drop=True), mk[h2_m], m0[h2_m])
        grid_rows.append({
            **g,
            'raw_triggers': int(raw_skip.sum()),
            'direct_skips': int((rk == 'SIGNAL_SKIP_P2').sum()),
            'full': full_st,
            'h1': h1_st,
            'h2': h2_st,
        })
    print(f'P1 grid ({len(grid)} cells) complete', flush=True)

    # WF_H1_TO_H2: pick best cell on H1 with >= MIN_H1_DISAGREED by H1 ps_diff
    h1_cands = [r for r in grid_rows if r['h1']['n_disagreed'] >= MIN_H1_DISAGREED]
    wf_h1_pick = max(h1_cands, key=lambda r: (r['h1']['ps_diff'], r['h1']['delta'])) if h1_cands else grid_rows[0]

    # WF_WEEKLY: expanding walk-forward selecting best cell on strictly prior closed sessions (after 40d warmup)
    fires_dt = pd.to_datetime(dates_s)
    week_starts = sorted({str((d - pd.Timedelta(days=d.weekday())).date()) for d in fires_dt})
    warmup_cutoff = all_days[min(WARMUP_SESSIONS_WF, len(all_days) - 1)]
    wf_raw_skip = np.zeros(len(fires), dtype=bool)
    wf_picks = []
    ys_all = fires['y'].values.astype(float)
    dates_arr = dates_s.values

    def _fast_ps_diff(prior_m, mk_arr):
        n_dis = int((mk_arr[prior_m] != m0[prior_m]).sum())
        if n_dis < MIN_H1_DISAGREED:
            return n_dis, -1e18
        d_sub = dates_arr[prior_m]
        y_sub = ys_all[prior_m]
        st0 = ib._equity_stats(pd.Series(np.where(m0[prior_m], y_sub, 0.0)).groupby(d_sub, sort=True).sum())
        stk = ib._equity_stats(pd.Series(np.where(mk_arr[prior_m], y_sub, 0.0)).groupby(d_sub, sort=True).sum())
        ps0 = float(st0['net_dollars']) - T.PROP_DD_WEIGHT * float(st0['max_drawdown'])
        psk = float(stk['net_dollars']) - T.PROP_DD_WEIGHT * float(stk['max_drawdown'])
        return n_dis, psk - ps0

    for ws in week_starts:
        we = str((pd.Timestamp(ws) + pd.Timedelta(days=6)).date())
        wk_m = ((dates_s >= ws) & (dates_s <= we)).values
        if not wk_m.any() or ws < warmup_cutoff:
            continue
        prior_m = (dates_s < ws).values
        best_r = None
        best_score = -1e18
        for g in grid:
            n_dis, psd = _fast_ps_diff(prior_m, masks_by_tag[g['tag']])
            if n_dis >= MIN_H1_DISAGREED and psd > best_score:
                best_score = psd
                best_r = g
        if best_r is None:
            best_r = next(g for g in grid if g['tag'] == 'dur_z__k1.5__accel3_lt_0__none')
        wf_picks.append({'week': ws, 'tag': best_r['tag'], 'prior_ps_diff': round(best_score, 2)})
        wf_raw_skip[wk_m] = fade_mask[wk_m] & eval_stress_mask(fires[wk_m], best_r)

    m_wf, r_wf = run_fast(wf_raw_skip)
    oos_m = (dates_s >= warmup_cutoff).values

    # Detailed checks + matched-rate random skip for key arms
    key_arms = {
        'PRIMARY_G_FAST15_ACCEL3': 'dur_z__k1.5__accel3_lt_0__none',
        'PRIMARY_MIN10_ACCEL3': 'dur_min10_z__k1.5__accel3_lt_0__none',
        'WF_H1_TO_H2_FROZEN': wf_h1_pick['tag'],
    }
    detailed = {}
    for label, tag in key_arms.items():
        mk = masks_by_tag[tag]
        rk = reasons_by_tag[tag]
        full_st = day_block_stats(fires, mk, m0)
        h1_st = day_block_stats(fires[h1_m].reset_index(drop=True), mk[h1_m], m0[h1_m])
        h2_st = day_block_stats(fires[h2_m].reset_index(drop=True), mk[h2_m], m0[h2_m])
        pl = matched_random_placebo_p1(fires, run_fast, m0, rk, fade_mask)
        pl_clean = {k: v for k, v in pl.items() if not k.startswith('_')}
        pl_clean['delta_pct'] = _pct_vs_rand(full_st['delta'], pl.get('_deltas'))
        pl_clean['ps_diff_pct'] = _pct_vs_rand(full_st['ps_diff'], pl.get('_ps_diffs'))
        detailed[label] = {
            'tag': tag,
            'full': full_st,
            'h1': h1_st,
            'h2': h2_st,
            'placebo': pl_clean,
            'split': _split_breakdown(fires, mk, m0),
        }

    # WF_WEEKLY on OOS window (>= warmup_cutoff)
    wf_oos_st = day_block_stats(fires[oos_m].reset_index(drop=True), m_wf[oos_m], m0[oos_m])
    wf_pl = matched_random_placebo_p1(
        fires[oos_m].reset_index(drop=True),
        _prepare_p1_context(fires[oos_m].reset_index(drop=True), sorted(dates_s[oos_m].unique()), unit_stats, sig_class_map, blind_mask[oos_m]),
        m0[oos_m], r_wf[oos_m], fade_mask[oos_m],
    )
    wf_pl_clean = {k: v for k, v in wf_pl.items() if not k.startswith('_')}
    wf_pl_clean['delta_pct'] = _pct_vs_rand(wf_oos_st['delta'], wf_pl.get('_deltas'))
    wf_pl_clean['ps_diff_pct'] = _pct_vs_rand(wf_oos_st['ps_diff'], wf_pl.get('_ps_diffs'))
    detailed['WF_WEEKLY_OOS'] = {
        'warmup_cutoff': warmup_cutoff,
        'weeks': wf_picks,
        'oos': wf_oos_st,
        'placebo': wf_pl_clean,
        'split': _split_breakdown(fires[oos_m].reset_index(drop=True), m_wf[oos_m], m0[oos_m]),
    }
    print('P1 complete', flush=True)

    return {
        'window': f'{all_days[0]}..{all_days[-1]}',
        'n_fires': int(len(fires)),
        'n_fade_fires': int(fade_mask.sum()),
        'n_sessions': int(len(all_days)),
        'b0_full': day_block_stats(fires, m0, m0)['base'],
        'wf_h1_pick_tag': wf_h1_pick['tag'],
        'detailed': detailed,
        'grid': [
            {
                'tag': r['tag'],
                'raw_triggers': r['raw_triggers'],
                'direct_skips': r['direct_skips'],
                'n_dis': r['full']['n_disagreed'],
                'n_dis_sess': r['full']['n_disagreed_sessions'],
                'delta': r['full']['delta'],
                'ci80': r['full']['ci80'],
                'dd_diff': r['full']['dd_diff'],
                'ps_diff': r['full']['ps_diff'],
                'h1_delta': r['h1']['delta'],
                'h1_ps_diff': r['h1']['ps_diff'],
                'h2_delta': r['h2']['delta'],
                'h2_ps_diff': r['h2']['ps_diff'],
            }
            for r in grid_rows
        ],
    }


def _eval_flat_population(df, name):
    """Run full grid + H1->H2 walk-forward + matched-rate placebo on a flat population (P2 or P3)."""
    dates = sorted(df['eff_session_date'].astype(str).unique())
    mid = dates[len(dates) // 2]
    h1_m = (df['eff_session_date'].astype(str) < mid).values
    h2_m = (df['eff_session_date'].astype(str) >= mid).values
    m_all_on = np.ones(len(df), dtype=bool)

    grid = build_grid()
    grid_rows = []
    skips_by_tag = {}
    for g in grid:
        sk = eval_stress_mask(df, g)
        skips_by_tag[g['tag']] = sk
        mk = ~sk
        full_st = day_block_stats(df, mk, m_all_on)
        h1_st = day_block_stats(df[h1_m].reset_index(drop=True), mk[h1_m], m_all_on[h1_m])
        h2_st = day_block_stats(df[h2_m].reset_index(drop=True), mk[h2_m], m_all_on[h2_m])
        grid_rows.append({**g, 'full': full_st, 'h1': h1_st, 'h2': h2_st})

    h1_cands = [r for r in grid_rows if r['h1']['n_disagreed'] >= MIN_H1_DISAGREED]
    wf_pick = max(h1_cands, key=lambda r: (r['h1']['ps_diff'], r['h1']['delta'])) if h1_cands else grid_rows[0]

    key_arms = {
        'PRIMARY_G_FAST15_ACCEL3': 'dur_z__k1.5__accel3_lt_0__none',
        'PRIMARY_MIN10_ACCEL3': 'dur_min10_z__k1.5__accel3_lt_0__none',
        'WF_H1_TO_H2_FROZEN': wf_pick['tag'],
    }
    detailed = {}
    for label, tag in key_arms.items():
        sk = skips_by_tag[tag]
        mk = ~sk
        full_st = day_block_stats(df, mk, m_all_on)
        h1_st = day_block_stats(df[h1_m].reset_index(drop=True), mk[h1_m], m_all_on[h1_m])
        h2_st = day_block_stats(df[h2_m].reset_index(drop=True), mk[h2_m], m_all_on[h2_m])
        pl = matched_random_placebo_flat(df, sk)
        pl_clean = {k: v for k, v in pl.items() if not k.startswith('_')}
        pl_clean['delta_pct'] = _pct_vs_rand(full_st['delta'], pl.get('_deltas'))
        pl_clean['ps_diff_pct'] = _pct_vs_rand(full_st['ps_diff'], pl.get('_ps_diffs'))
        detailed[label] = {
            'tag': tag,
            'full': full_st,
            'h1': h1_st,
            'h2': h2_st,
            'placebo': pl_clean,
            'split': _split_breakdown(df, mk, m_all_on),
        }

    return {
        'name': name,
        'window': f'{dates[0]}..{dates[-1]}',
        'h_split': mid,
        'n_fires': int(len(df)),
        'n_sessions': int(len(dates)),
        'always_on': day_block_stats(df, m_all_on, m_all_on)['base'],
        'wf_h1_pick_tag': wf_pick['tag'],
        'detailed': detailed,
        'grid': [
            {
                'tag': r['tag'],
                'n_dis': r['full']['n_disagreed'],
                'delta': r['full']['delta'],
                'ci80': r['full']['ci80'],
                'dd_diff': r['full']['dd_diff'],
                'ps_diff': r['full']['ps_diff'],
                'h1_delta': r['h1']['delta'],
                'h2_delta': r['h2']['delta'],
            }
            for r in grid_rows
        ],
    }


def run_p2():
    """P2: 2-year explore AMT 500V tell (scripts/amt_vbars/trades_V1_explore.csv, 2023-04-04..2025-05-16)."""
    csv_path = os.path.join(ROOT, 'scripts', 'amt_vbars', 'trades_V1_explore.csv')
    raw = pd.read_csv(csv_path).sort_values(['date', 'ei', 'xj'], kind='mergesort').reset_index(drop=True)
    raw['id'] = np.arange(len(raw), dtype=int)
    raw['eff_session_date'] = raw['date'].astype(str)
    raw['sess'] = 'RTH'
    raw['y'] = raw['net'].astype(float)
    raw['unit_dir'] = np.where(raw['dir'].astype(int) == 1, 'AMT_TELL|LONG|RTH', 'AMT_TELL|SHORT|RTH')
    BDF.assert_no_sealed(raw['eff_session_date'], label='P2 AMT_TELL')

    # Causal decision timestamp: bar sig = ei - 1 close second in volbars500_full_20261028
    dr = BDF._tick_root()
    vb_dir = os.path.join(dr, 'scratch', 'volbars500_full_20261028')
    bar_ends_cache = {}
    t_decs = []
    for r in raw.itertuples():
        d_str = r.eff_session_date
        if d_str not in bar_ends_cache:
            p = os.path.join(vb_dir, f'{d_str}.bars.tsv')
            arr = np.loadtxt(p, delimiter='\t', ndmin=2)
            bar_ends_cache[d_str] = arr[:, 2].astype(float)
        sig_idx = int(r.sig)
        t_decs.append(float(bar_ends_cache[d_str][sig_idx]))
    raw['t_dec_sec'] = t_decs

    sess_dates = BDF._discover_trading_dates('2023-03-07', '2025-05-16')
    feats = BDF.compute_features_for_events(
        raw[['id', 'eff_session_date', 't_dec_sec']],
        session_dates=sess_dates,
        cache_dir=os.path.join(ROOT, 'scratch', 'fire_sim', 'bar_dur_session_cache_explore'),
        strict_less_than_bar_end=False,
        id_col='id',
    )
    df = raw.merge(feats[['id'] + BDF.FEATURE_COLS], on='id', how='left')
    return _eval_flat_population(df, 'P2_AMT_TELL_2YR')


def run_p3():
    """P3: 2-year explore BACKFILL fades from active_setups (2023-11-16..2025-03-20)."""
    e = EB.load_env()
    conn = psycopg2.connect(
        host=e.get('DB_HOST', 'localhost'),
        port=int(e.get('DB_PORT', 5432)),
        dbname=e['DB_NAME'],
        user=e['DB_USER'],
        password=e['DB_PASSWORD'],
    )
    try:
        q = f"""
            SELECT
                id::bigint AS id,
                trade_date::text AS trade_date,
                fired_at::text AS fired_at,
                setup_type,
                actual_pnl::float AS y
            FROM active_setups
            WHERE trade_date >= '2023-04-01' AND trade_date <= '2025-05-16'
              AND origin_status = 'BACKFILL'
              AND COALESCE(is_cluster_primary, false) = true
              AND actual_pnl IS NOT NULL
              AND (setup_type LIKE '%\\_FADE\\_%' ESCAPE '\\' OR setup_type LIKE '%\\_OVERNIGHT' ESCAPE '\\')
              AND {REAL_TRADE_FILTER_BASE}
            ORDER BY fired_at, id
        """
        df = pd.read_sql(q, conn)
    finally:
        conn.close()

    df['eff_session_date'] = [
        ib.effective_session_date(fa, fallback=td)
        for fa, td in zip(df['fired_at'], df['trade_date'])
    ]
    BDF.assert_no_sealed(df['eff_session_date'], label='P3 BACKFILL')
    df['fired_ts'] = pd.to_datetime(df['fired_at'], format='mixed')
    df['t_dec_sec'] = [
        BDF.fired_ts_to_session_sec(fts.floor('min'), sd)
        for fts, sd in zip(df['fired_ts'], df['eff_session_date'])
    ]
    hm = df['fired_ts'].dt.hour * 60 + df['fired_ts'].dt.minute
    df['sess'] = np.where((hm >= 570) & (hm < 960), 'RTH', 'GLX')
    d_str = np.where(df['setup_type'].str.contains('_LONG'), 'LONG', np.where(df['setup_type'].str.contains('_SHORT'), 'SHORT', 'NA'))
    df['unit_dir'] = 'LEVEL|FADE|' + d_str + '|' + df['sess']

    sess_dates = BDF._discover_trading_dates('2023-10-15', '2025-05-16')
    feats = BDF.compute_features_for_events(
        df[['id', 'eff_session_date', 't_dec_sec']],
        session_dates=sess_dates,
        cache_dir=os.path.join(ROOT, 'scratch', 'fire_sim', 'bar_dur_session_cache_explore'),
        strict_less_than_bar_end=True,
        id_col='id',
    )
    df = df.merge(feats[['id'] + BDF.FEATURE_COLS], on='id', how='left')
    return _eval_flat_population(df, 'P3_LEVEL_FADE_BACKFILL_2YR')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=os.path.join(ROOT, 'reports', 'bar_duration_eval_2026-11-26.json'))
    a = ap.parse_args()

    p1 = run_p1()
    p2 = run_p2()
    p3 = run_p3()

    res = {
        'generated_at': dt.datetime.now().isoformat(timespec='seconds'),
        'prereg': 'docs/BAR_DURATION_FEATURES_PREREG_20261126.md',
        'look_family': 'bar_duration_20261126',
        'P1': p1,
        'P2': p2,
        'P3': p3,
    }
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, 'w', encoding='utf-8') as fh:
        json.dump(res, fh, indent=2)
    print(f"Wrote {a.out}")
    for key in ('P1', 'P2', 'P3'):
        sub = res[key]
        print(f"\n=== {key} ({sub['window']}, fires={sub['n_fires']}, sessions={sub['n_sessions']}) wf_h1_pick={sub['wf_h1_pick_tag']} ===")
        for arm, d in sub['detailed'].items():
            if 'oos' in d:
                st = d['oos']
                print(f"  {arm} (warmup>={d['warmup_cutoff']}): dis={st['n_disagreed']} ({st['n_disagreed_sessions']}d) delta=${st['delta']} ci80={st['ci80']} dd_diff=${st['dd_diff']} ps_diff=${st['ps_diff']} rand_pct={d['placebo'].get('delta_pct')}%")
            else:
                st = d['full']
                h1 = d['h1']
                h2 = d['h2']
                print(f"  {arm} [{d['tag']}]: base=${st['base']['net']} ({st['base']['trades']}tr, ${st['base']['per_trade']}/tr, DD=${st['base']['max_dd']}) -> chal=${st['chal']['net']} ({st['chal']['trades']}tr, ${st['chal']['per_trade']}/tr, DD=${st['chal']['max_dd']})")
                print(f"    dis={st['n_disagreed']} ({st['n_disagreed_sessions']}d) delta=${st['delta']} (${st['delta_per_dis']}/dis) ci80={st['ci80']} ci95={st['ci95']} p={st['p_boot']} jk=${st['jackknife_delta']} dd_diff=${st['dd_diff']} rand_pct={d['placebo'].get('delta_pct')}%")
                print(f"    H1: dis={h1['n_disagreed']} d=${h1['delta']} dd_diff=${h1['dd_diff']} | H2: dis={h2['n_disagreed']} d=${h2['delta']} dd_diff=${h2['dd_diff']}")
                for sess_k, s_st in d['split']['by_sess'].items():
                    print(f"    {sess_k}: dis={s_st['n_disagreed']} d=${s_st['delta']} ci80={s_st['ci80']} dd_diff=${s_st['dd_diff']}")


if __name__ == '__main__':
    main()
