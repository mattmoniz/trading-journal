#!/usr/bin/env python3
"""Adaptive statistical per-trade on/off switch vs day-level W5/C5/U7 switch (JOB J95, EXPLORE).

Prereg: docs/ADAPTIVE_SWITCH_PREREG_20261125.md
Family: adaptive_switch_20261125 (look logged separately before running)

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/adaptive_switch.py
"""
import heapq
import json
import math
import os
import sys

import numpy as np
import pandas as pd
from scipy.special import stdtr

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm'))

import engine_b_ml as EB  # noqa: E402
import first_two_tell as FT  # noqa: E402
import switch_day_replay as SD  # noqa: E402

SEED = 20261125
N_PLACEBO = 1000
N_BOOT = 2000
N_THOMPSON_EVAL_SEEDS = 200
N_THOMPSON_SELECT_SEEDS = 20
Z80 = SD.Z80

S2_GRID = [
    {'k_scale': k, 'cap_at_s1': cap}
    for k in (0.50, 0.75, 1.00)
    for cap in (False, True)
]

S3_HALF_LIVES = (10, 20, 40, 80)
S3_HYST_PAIRS = ((0.55, 0.45), (0.60, 0.40), (0.65, 0.35), (0.60, 0.45))
S3_PRIOR_N0 = (5, 15, 30)
S3_GRID = [
    {'half_life': h, 'p_on': p_on, 'p_off': p_off, 'prior_n0': n0}
    for h in S3_HALF_LIVES
    for (p_on, p_off) in S3_HYST_PAIRS
    for n0 in S3_PRIOR_N0
]
S4_GRID = [
    {'half_life': h, 'prior_n0': n0}
    for h in S3_HALF_LIVES
    for n0 in S3_PRIOR_N0
]
S5_GRID = [
    {'k_ref': k_ref, 'h_cusum': h_c}
    for k_ref in (0.05, 0.10)
    for h_c in (2.0, 3.0, 4.0)
]


# ---------------------------------------------------------------------------
# Data Loaders (strictly non-sealed, matching J94 and unified_account.py)
# ---------------------------------------------------------------------------

def load_tell_dataset():
    """Load the 1,760 AMT 500V tell trades (2023-04-04..2025-05-16) in canonical format."""
    csv_path = SD.resolve_data_path('scripts/amt_vbars/trades_V1_explore.csv')
    raw = pd.read_csv(csv_path)
    raw = raw.sort_values(['date', 'ei', 'xj'], kind='mergesort').reset_index(drop=True)
    raw['id'] = np.arange(len(raw), dtype=int)
    raw['eff_session_date'] = raw['date'].astype(str)
    raw['sess'] = 'RTH'
    raw['y'] = raw['net'].astype(float)
    raw['unit_dir'] = np.where(raw['dir'].astype(int) == 1, 'AMT_TELL|LONG|RTH', 'AMT_TELL|SHORT|RTH')
    base_dt = pd.to_datetime(raw['eff_session_date']) + pd.Timedelta(hours=10)
    raw['fired_ts'] = base_dt + pd.to_timedelta(raw['ei'].astype(int), unit='s')
    raw['exit_abs'] = base_dt + pd.to_timedelta(raw['xj'].astype(int), unit='s')
    EB.assert_no_sealed_dates(raw['eff_session_date'], label='amt_tell')
    raw = raw.sort_values(['eff_session_date', 'fired_ts', 'id'], kind='mergesort').reset_index(drop=True)

    all_days = sorted(raw['eff_session_date'].unique().tolist())
    cut_idx = int(0.40 * len(all_days))  # 195 / 488 dates -> train_end = 2024-01-25
    train_end = all_days[cut_idx - 1]
    test_days = all_days[cut_idx:]
    mid = len(test_days) // 2
    return {
        'name': 'amt_tell',
        'df': raw,
        'all_days': all_days,
        'train_end': train_end,
        'test_start': test_days[0],
        'test_h1_end': test_days[mid - 1],
        'test_h2_start': test_days[mid],
    }


def load_unified_dataset(window_end='2026-11-24'):
    """Load unified_account.py clean candidate pool (2026-07-09..2026-11-24)."""
    fires = EB.prepare_all_fires(window_end=window_end)
    EB.assert_no_sealed_dates(fires['eff_session_date'], label='unified_pool')
    fires['y'] = fires['dollars_LIVE'].astype(float).fillna(0.0)
    fires = fires.sort_values(['eff_session_date', 'fired_ts', 'id'], kind='mergesort').reset_index(drop=True)
    all_days = sorted(fires['eff_session_date'].astype(str).unique().tolist())
    test_days = [d for d in all_days if d >= '2026-10-01']
    mid = len(test_days) // 2
    return {
        'name': 'unified_pool',
        'df': fires,
        'all_days': all_days,
        'train_end': '2026-09-30',
        'test_start': '2026-10-01',
        'test_h1_end': test_days[mid - 1],
        'test_h2_start': test_days[mid],
    }


def compute_off_for_day_mask(fires_df):
    """Reproduce unified_account.py Layer 2 (BASE_PLUS_RO1 + trailing P90 big-loss) on fires_df."""
    e = FT.classify_signals_causally(FT.load_enriched_fires())
    e['eff_session_date'] = e['eff_session_date'].astype(str)
    e = e[e['eff_session_date'] <= str(fires_df['eff_session_date'].max())].copy()
    e['dir'] = np.where(
        e['setup_type'].astype(str).str.contains('_LONG'),
        'LONG',
        np.where(e['setup_type'].astype(str).str.contains('_SHORT'), 'SHORT', 'NA'),
    )
    e['unit_dir'] = e['switching_family'].astype(str) + '|' + e['dir'] + '|' + e['sess'].astype(str)
    e = e.sort_values(['eff_session_date', 'fired_ts', 'id']).reset_index(drop=True)
    e['is_loss'] = e['sig_class_2d'].isin(['RUN_OVER', 'FAIR-FIGHT'])
    big = np.zeros(len(e), dtype=bool)
    for _, g in e.groupby('dist_pool'):
        for sd_ in sorted(g['eff_session_date'].astype(str).unique()):
            prior = g[(g['eff_session_date'].astype(str) < sd_) & g['is_loss']]['y']
            if len(prior) < 15:
                continue
            thr = float(np.quantile(-prior.values, 0.90))
            idx = g.index[(g['eff_session_date'].astype(str) == sd_) & g['is_loss'] & (-g['y'] > thr)]
            big[idx] = True
    e['sig_class_mix'] = np.where(big, 'RUN_OVER', e['sig_class_2d'])
    e['unit_session_dir'] = e['unit_dir'] + '|' + e['eff_session_date'].astype(str)
    sim = FT.simulate_unit_session_arms(e, 'unit_session_dir', sig_class_col='sig_class_mix')
    off_ids = set(sim.loc[sim['blocked_BASE_PLUS_RO1'].astype(bool), 'id'].astype(int))
    return fires_df['id'].astype(int).isin(off_ids).values.astype(bool)


# ---------------------------------------------------------------------------
# S1 & S2: Day-Level Switches
# ---------------------------------------------------------------------------

def run_s1_day_switch(df, all_days):
    """Exact S1 (W5/C5/U7) via switch_day_replay.simulate_day_switch per unit_dir."""
    taken = np.ones(len(df), dtype=bool)
    for _, g in df.groupby('unit_dir', sort=False):
        _, mask = SD.simulate_day_switch(
            g.reset_index(drop=True), w_down=5, c_min=5, w_up=7, all_trading_days=all_days
        )
        taken[g.index.values] = mask
    return taken


_causal_scaled_floor = SD.causal_scaled_floor


def simulate_rate_scaled_unit(
    unit_df,
    all_days,
    k_scale=0.75,
    cap_at_s1=False,
    w_down=5,
    c_min=5,
    w_up=7,
    day_schedule=None,
    no_earnback_days=None,
):
    """Strictly causal S2 rate-scaled day switch on a single unit_dir DataFrame.

    Optional day_schedule: dict eff_session_date -> {'k_scale': ..., 'cap_at_s1': ...}
    for walk-forward weekly refit while preserving exact state carryover across days.
    """
    if day_schedule is None:
        _, mask = SD.simulate_day_switch(
            unit_df,
            w_down=w_down,
            c_min=c_min,
            w_up=w_up,
            all_trading_days=all_days,
            rate_scaled=True,
            k_scale=k_scale,
            cap_at_s1=cap_at_s1,
            no_earnback_days=no_earnback_days,
        )
        return mask
    if len(unit_df) == 0:
        return np.zeros(0, dtype=bool)

    sess = str(unit_df['sess'].iloc[0])
    active_days = sorted(unit_df['eff_session_date'].astype(str).unique())
    all_set = sorted(set(all_days) | set(active_days))
    di = {d: i for i, d in enumerate(all_set)}

    day_fires = {}
    for d, g in unit_df.groupby(unit_df['eff_session_date'].astype(str), sort=True):
        day_fires[d] = (g['exit_abs'].values, g['y'].values.astype(float))

    on = True
    bench_day = None
    bench_active_len = 0
    day_on_map = {}

    for d in active_days:
        params = day_schedule.get(d) if day_schedule else None
        ks = params['k_scale'] if params else k_scale
        cap = params['cap_at_s1'] if params else cap_at_s1

        dec_t = SD.decision_time_for_session(d, sess).to_datetime64()
        hist = []
        for d_prev in active_days:
            if d_prev >= d:
                break
            ex_arr, y_arr = day_fires[d_prev]
            res = ex_arr < dec_t
            n_res = int(res.sum())
            if n_res > 0:
                hist.append((d_prev, float(y_arr[res].sum()), n_res))

        hist_counts = [x[2] for x in hist]
        floor_down = _causal_scaled_floor(hist_counts, w_down, ks, cap_val=15 if cap else None)
        floor_up = _causal_scaled_floor(hist_counts, w_up, ks, cap_val=20 if cap else None)

        if on:
            if len(hist) >= w_down:
                tail = hist[-w_down:]
                tot_fires = sum(x[2] for x in tail)
                pnls = np.array([x[1] for x in tail], dtype=float)
                cond_a = False
                if tot_fires >= floor_down and pnls.sum() < 0:
                    losing_frac = float((pnls < 0).mean())
                    sd_w = float(pnls.std(ddof=1)) if len(pnls) > 1 else 0.0
                    ci80_ub = float(pnls.mean() + Z80 * sd_w / math.sqrt(len(pnls)))
                    cond_a = (losing_frac >= 0.70) or (ci80_ub < 0)

                cond_b = False
                if len(hist) >= 3 and hist[-1][1] < 0 and hist[-2][1] < 0 and hist[-3][1] < 0:
                    cum3_loss = -(hist[-1][1] + hist[-2][1] + hist[-3][1])
                    prior_losses = [-x[1] for x in hist[-60:] if x[1] < 0]
                    if len(prior_losses) >= 5:
                        cond_b = cum3_loss > float(np.median(prior_losses))

                if cond_a or cond_b:
                    on = False
                    bench_day = d
                    bench_active_len = len(hist)
        else:
            trading_days_since = di[d] - di[bench_day]
            active_days_since = len(hist) - bench_active_len
            if trading_days_since >= c_min and active_days_since >= 3 and len(hist) >= w_up:
                tail = hist[-w_up:]
                tot_fires = sum(x[2] for x in tail)
                pnls = np.array([x[1] for x in tail], dtype=float)
                half = w_up // 2
                sd_w = float(pnls.std(ddof=1)) if len(pnls) > 1 else 0.0
                ci80_lb = float(pnls.mean() - Z80 * sd_w / math.sqrt(len(pnls)))
                if (
                    tot_fires >= floor_up
                    and pnls.mean() > 0
                    and ci80_lb > 0
                    and pnls[:half].sum() > 0
                    and pnls[half:].sum() > 0
                ):
                    on = True

        day_on_map[d] = on

    return unit_df['eff_session_date'].astype(str).map(day_on_map).values.astype(bool)


def run_s2_day_switch(df, all_days, k_scale=0.75, cap_at_s1=False, day_schedule=None, no_earnback=None):
    """no_earnback: optional {unit_dir: set(eff dates)} (bench locked on those dates); None = the live S2."""
    taken = np.ones(len(df), dtype=bool)
    for u, g in df.groupby('unit_dir', sort=False):
        mask = simulate_rate_scaled_unit(
            g.reset_index(drop=True),
            all_days=all_days,
            k_scale=k_scale,
            cap_at_s1=cap_at_s1,
            day_schedule=day_schedule,
            no_earnback_days=(no_earnback or {}).get(u) if no_earnback is not None else None,
        )
        taken[g.index.values] = mask
    return taken


# ---------------------------------------------------------------------------
# Causal Empirical Bayes Pre-Pass & Per-Trade Posteriors (S3 / S4 / S5)
# ---------------------------------------------------------------------------

def _eb_priors_from_stats(n_arr, sum_arr, sum2_arr):
    """Compute causal empirical-Bayes prior mean mu0_u and stabilized variance s2_u0 per unit."""
    u_count = len(n_arr)
    tot_n = int(n_arr.sum())
    if tot_n < 10:
        # Neutral pre-warmup prior
        return np.zeros(u_count, dtype=float), np.full(u_count, 2500.0, dtype=float)

    tot_sum = float(sum_arr.sum())
    tot_sum2 = float(sum2_arr.sum())
    pool_mean = tot_sum / tot_n
    pool_var = max((tot_sum2 - (tot_sum * tot_sum) / tot_n) / max(tot_n - 1, 1), 1.0)

    has_var = n_arr >= 2
    raw_var = np.full(u_count, pool_var, dtype=float)
    if has_var.any():
        nv = n_arr[has_var]
        sv = sum_arr[has_var]
        s2v = sum2_arr[has_var]
        v_calc = (s2v - (sv * sv) / nv) / (nv - 1.0)
        raw_var[has_var] = np.maximum(v_calc, 1.0)

    # Stabilized per-unit spread (shrink noisy small-n unit variance toward pooled variance)
    s2_u0 = (n_arr * raw_var + 10.0 * pool_var) / (n_arr + 10.0)

    valid = n_arr >= 5
    if int(valid.sum()) >= 2:
        n_v = n_arr[valid].astype(float)
        mu_v = sum_arr[valid] / n_v
        se2_v = np.maximum(s2_u0[valid] / n_v, 1e-6)
        w_fe = 1.0 / se2_v
        w_fe_sum = float(w_fe.sum())
        mu_fe = float(np.sum(w_fe * mu_v) / w_fe_sum)
        q = float(np.sum(w_fe * ((mu_v - mu_fe) ** 2)))
        c = w_fe_sum - float(np.sum(w_fe ** 2)) / w_fe_sum
        tau2 = max(0.0, (q - (len(n_v) - 1.0)) / c) if c > 0 else 0.0
        w_re = 1.0 / (se2_v + tau2)
        mu_pool = float(np.sum(w_re * mu_v) / np.sum(w_re))
    elif int(valid.sum()) == 1:
        idx1 = int(np.flatnonzero(valid)[0])
        mu_pool = float(sum_arr[idx1] / n_arr[idx1])
        tau2 = 0.0
    else:
        mu_pool = pool_mean
        tau2 = 0.0

    mu0 = np.full(u_count, mu_pool, dtype=float)
    pos = n_arr >= 1
    if pos.any():
        se2_u = np.maximum(s2_u0[pos] / n_arr[pos], 1e-6)
        raw_mu_u = sum_arr[pos] / n_arr[pos]
        if tau2 <= 0.0:
            mu0[pos] = mu_pool
        else:
            b = se2_u / (se2_u + tau2)
            mu0[pos] = b * mu_pool + (1.0 - b) * raw_mu_u
    return mu0, s2_u0


def build_causal_trade_stream(df):
    """Build strictly causal trade-event timeline (exit_abs < fired_ts).

    Events are ordered chronologically; whenever a trade closes at exit_abs, it updates
    its unit's unweighted stats and emits an EB snapshot for that closed event.
    Whenever a candidate trade fires at fired_ts, it sees ONLY closed trades with exit_abs < fired_ts.
    """
    units = sorted(df['unit_dir'].astype(str).unique().tolist())
    u2i = {u: idx for idx, u in enumerate(units)}
    u_count = len(units)

    n_rows = len(df)
    fired_ns = df['fired_ts'].values.astype('datetime64[ns]').astype(np.int64)
    exit_ns = df['exit_abs'].values.astype('datetime64[ns]').astype(np.int64)
    ys = df['y'].values.astype(float)
    uidx = df['unit_dir'].astype(str).map(u2i).values.astype(int)

    # Order candidate fires strictly by (fired_ns, row_index)
    fire_order = np.lexsort((np.arange(n_rows), fired_ns))

    n_arr = np.zeros(u_count, dtype=float)
    sum_arr = np.zeros(u_count, dtype=float)
    sum2_arr = np.zeros(u_count, dtype=float)
    cur_mu0, cur_s2_u0 = _eb_priors_from_stats(n_arr, sum_arr, sum2_arr)

    heap = []  # (exit_ns, row_idx)
    unit_closed_y = [[] for _ in range(u_count)]
    unit_closed_mu0 = [[] for _ in range(u_count)]
    unit_closed_s2u0 = [[] for _ in range(u_count)]
    unit_closed_exit_ns = [[] for _ in range(u_count)]
    unit_closed_row = [[] for _ in range(u_count)]

    # Per-fire snapshot of causal state right before fire_idx executes
    fire_closed_k = np.zeros(n_rows, dtype=int)
    fire_mu0 = np.zeros(n_rows, dtype=float)
    fire_s2u0 = np.zeros(n_rows, dtype=float)

    def _pop_closed_before(t_limit_ns):
        nonlocal cur_mu0, cur_s2_u0
        changed = False
        while heap and heap[0][0] < t_limit_ns:
            ex_t, r_i = heapq.heappop(heap)
            u = int(uidx[r_i])
            y_val = float(ys[r_i])
            n_arr[u] += 1.0
            sum_arr[u] += y_val
            sum2_arr[u] += y_val * y_val
            cur_mu0, cur_s2_u0 = _eb_priors_from_stats(n_arr, sum_arr, sum2_arr)
            unit_closed_y[u].append(y_val)
            unit_closed_mu0[u].append(float(cur_mu0[u]))
            unit_closed_s2u0[u].append(float(cur_s2_u0[u]))
            unit_closed_exit_ns[u].append(int(ex_t))
            unit_closed_row[u].append(int(r_i))
            changed = True
        return changed

    for r_i in fire_order:
        t_f = int(fired_ns[r_i])
        _pop_closed_before(t_f)
        u = int(uidx[r_i])
        fire_closed_k[r_i] = len(unit_closed_y[u])
        fire_mu0[r_i] = float(cur_mu0[u])
        fire_s2u0[r_i] = float(cur_s2_u0[u])
        heapq.heappush(heap, (int(exit_ns[r_i]), int(r_i)))

    # Flush remaining open trades at end of dataset so closed arrays include all trades
    _pop_closed_before(10**19)

    return {
        'units': units,
        'u2i': u2i,
        'uidx': uidx,
        'fired_ns': fired_ns,
        'exit_ns': exit_ns,
        'fire_order': fire_order,
        'fire_closed_k': fire_closed_k,
        'fire_mu0': fire_mu0,
        'fire_s2u0': fire_s2u0,
        'unit_closed_y': [np.asarray(x, dtype=float) for x in unit_closed_y],
        'unit_closed_mu0': [np.asarray(x, dtype=float) for x in unit_closed_mu0],
        'unit_closed_s2u0': [np.asarray(x, dtype=float) for x in unit_closed_s2u0],
        'unit_closed_exit_ns': [np.asarray(x, dtype=np.int64) for x in unit_closed_exit_ns],
    }


def compute_unit_ew_trajectories(stream, half_life, prior_n0):
    """Compute causal Student-t P(mean > 0) after each closed trade and at each candidate fire."""
    lam = 2.0 ** (-1.0 / float(half_life))
    n0 = float(prior_n0)
    u_count = len(stream['units'])

    unit_closed_p = []
    for u in range(u_count):
        ys = stream['unit_closed_y'][u]
        mu0s = stream['unit_closed_mu0'][u]
        s2s = stream['unit_closed_s2u0'][u]
        m = len(ys)
        p_closed = np.empty(m + 1, dtype=float)
        p_closed[0] = 0.5
        w, s1, s2 = 0.0, 0.0, 0.0
        for k in range(m):
            yk = float(ys[k])
            w = lam * w + 1.0
            s1 = lam * s1 + yk
            s2 = lam * s2 + yk * yk
            ybar = s1 / w
            sse = max(0.0, s2 - (s1 * s1) / w)
            denom = n0 + w
            mu_post = (n0 * float(mu0s[k]) + s1) / denom
            s2_post = max((n0 * float(s2s[k]) + sse) / denom, 1e-6)
            se_post = math.sqrt(s2_post / denom)
            t_stat = mu_post / se_post
            p_closed[k + 1] = float(stdtr(denom, t_stat))
        unit_closed_p.append(p_closed)

    # Also evaluate exact p_pos at every candidate fire using fire_mu0 / fire_s2u0 at fired_ts
    # (for Thompson S4 and consistency checks; note fire_closed_k gives the EW state)
    n_rows = len(stream['uidx'])
    fire_p = np.empty(n_rows, dtype=float)
    # Precompute unit EW (w, s1, s2) after k closed trades
    unit_ew_w = []
    unit_ew_s1 = []
    unit_ew_s2 = []
    for u in range(u_count):
        ys = stream['unit_closed_y'][u]
        m = len(ys)
        wa = np.zeros(m + 1, dtype=float)
        s1a = np.zeros(m + 1, dtype=float)
        s2a = np.zeros(m + 1, dtype=float)
        w, s1, s2 = 0.0, 0.0, 0.0
        for k in range(m):
            yk = float(ys[k])
            w = lam * w + 1.0
            s1 = lam * s1 + yk
            s2 = lam * s2 + yk * yk
            wa[k + 1] = w
            s1a[k + 1] = s1
            s2a[k + 1] = s2
        unit_ew_w.append(wa)
        unit_ew_s1.append(s1a)
        unit_ew_s2.append(s2a)

    for r_i in range(n_rows):
        u = int(stream['uidx'][r_i])
        k = int(stream['fire_closed_k'][r_i])
        w = float(unit_ew_w[u][k])
        s1 = float(unit_ew_s1[u][k])
        s2 = float(unit_ew_s2[u][k])
        if w <= 0.0:
            fire_p[r_i] = 0.5
        else:
            sse = max(0.0, s2 - (s1 * s1) / w)
            denom = n0 + w
            mu_post = (n0 * float(stream['fire_mu0'][r_i]) + s1) / denom
            s2_post = max((n0 * float(stream['fire_s2u0'][r_i]) + sse) / denom, 1e-6)
            se_post = math.sqrt(s2_post / denom)
            fire_p[r_i] = float(stdtr(denom, mu_post / se_post))

    return unit_closed_p, fire_p


def run_s3_hysteresis(stream, unit_closed_p, p_on, p_off):
    """Run S3 per-trade hysteresis updating state after EVERY closed trade (exit < fired_ts)."""
    u_count = len(stream['units'])
    # Precompute state after k closed trades for each unit
    unit_state_after_k = []
    for u in range(u_count):
        p_arr = unit_closed_p[u]
        m = len(p_arr) - 1
        st_arr = np.ones(m + 1, dtype=bool)
        state = True
        st_arr[0] = True
        for k in range(1, m + 1):
            p_val = float(p_arr[k])
            if state and p_val <= p_off:
                state = False
            elif (not state) and p_val >= p_on:
                state = True
            st_arr[k] = state
        unit_state_after_k.append(st_arr)

    n_rows = len(stream['uidx'])
    taken = np.ones(n_rows, dtype=bool)
    for r_i in range(n_rows):
        u = int(stream['uidx'][r_i])
        k = int(stream['fire_closed_k'][r_i])
        taken[r_i] = bool(unit_state_after_k[u][k])
    return taken


def run_s3_walk_forward_weekly(df, stream, ew_cache, week_starts, wf_params_by_week):
    """Run S3 sequentially across test weeks carrying exact per-unit ON/OFF state across weeks."""
    u_count = len(stream['units'])
    # Map each candidate row to its week_idx
    dates = df['eff_session_date'].astype(str).values
    week_idx = np.searchsorted(week_starts, dates, side='right') - 1

    # Step through closed trades and candidate fires in chronological order per unit
    # Since state updates on closed trades ordered by exit_abs, map each closed trade to week_idx via exit_ns
    week_ns = np.array([pd.Timestamp(w).value for w in week_starts], dtype=np.int64)
    n_rows = len(df)
    taken = np.ones(n_rows, dtype=bool)

    # Group candidate rows by unit in chronological fire_order
    unit_fires = [[] for _ in range(u_count)]
    for r_i in stream['fire_order']:
        unit_fires[int(stream['uidx'][r_i])].append(int(r_i))

    for u in range(u_count):
        ex_ns = stream['unit_closed_exit_ns'][u]
        m = len(ex_ns)
        f_list = unit_fires[u]
        state = True
        c_ptr = 0
        for r_i in f_list:
            k_target = int(stream['fire_closed_k'][r_i])
            while c_ptr < k_target:
                # Closed trade c_ptr finished at ex_ns[c_ptr]
                wk_c = int(np.searchsorted(week_ns, ex_ns[c_ptr], side='right') - 1)
                wk_c = max(0, wk_c)
                pr = wf_params_by_week[wk_c]
                ucp, _ = ew_cache[(pr['half_life'], pr['prior_n0'])]
                p_val = float(ucp[u][c_ptr + 1])
                if state and p_val <= pr['p_off']:
                    state = False
                elif (not state) and p_val >= pr['p_on']:
                    state = True
                c_ptr += 1
            taken[r_i] = state
    return taken


def run_s5_cusum(stream, k_ref, h_cusum):
    """Run two-sided standardized per-trade CUSUM updating after every closed trade."""
    u_count = len(stream['units'])
    unit_state_after_k = []
    for u in range(u_count):
        ys = stream['unit_closed_y'][u]
        s2s = stream['unit_closed_s2u0'][u]
        m = len(ys)
        st_arr = np.ones(m + 1, dtype=bool)
        state = True
        c_pos = 0.0
        c_neg = 0.0
        st_arr[0] = True
        for k in range(m):
            sig = math.sqrt(max(float(s2s[k]), 1.0))
            z = float(ys[k]) / sig
            if state:
                c_neg = max(0.0, c_neg - z - k_ref)
                if c_neg >= h_cusum:
                    state = False
                    c_pos = 0.0
            else:
                c_pos = max(0.0, c_pos + z - k_ref)
                if c_pos >= h_cusum:
                    state = True
                    c_neg = 0.0
            st_arr[k + 1] = state
        unit_state_after_k.append(st_arr)

    n_rows = len(stream['uidx'])
    taken = np.ones(n_rows, dtype=bool)
    for r_i in range(n_rows):
        u = int(stream['uidx'][r_i])
        k = int(stream['fire_closed_k'][r_i])
        taken[r_i] = bool(unit_state_after_k[u][k])
    return taken


def run_s5_walk_forward_weekly(df, stream, week_starts, wf_params_by_week):
    """Run S5 sequentially carrying CUSUM (state, c_pos, c_neg) across test weeks."""
    u_count = len(stream['units'])
    week_ns = np.array([pd.Timestamp(w).value for w in week_starts], dtype=np.int64)
    n_rows = len(df)
    taken = np.ones(n_rows, dtype=bool)

    unit_fires = [[] for _ in range(u_count)]
    for r_i in stream['fire_order']:
        unit_fires[int(stream['uidx'][r_i])].append(int(r_i))

    for u in range(u_count):
        ys = stream['unit_closed_y'][u]
        s2s = stream['unit_closed_s2u0'][u]
        ex_ns = stream['unit_closed_exit_ns'][u]
        f_list = unit_fires[u]
        state = True
        c_pos = 0.0
        c_neg = 0.0
        c_ptr = 0
        for r_i in f_list:
            k_target = int(stream['fire_closed_k'][r_i])
            while c_ptr < k_target:
                wk_c = max(0, int(np.searchsorted(week_ns, ex_ns[c_ptr], side='right') - 1))
                pr = wf_params_by_week[wk_c]
                sig = math.sqrt(max(float(s2s[c_ptr]), 1.0))
                z = float(ys[c_ptr]) / sig
                if state:
                    c_neg = max(0.0, c_neg - z - pr['k_ref'])
                    if c_neg >= pr['h_cusum']:
                        state = False
                        c_pos = 0.0
                else:
                    c_pos = max(0.0, c_pos + z - pr['k_ref'])
                    if c_pos >= pr['h_cusum']:
                        state = True
                        c_neg = 0.0
                c_ptr += 1
            taken[r_i] = state
    return taken


# ---------------------------------------------------------------------------
# Metrics, Bootstrap, Placebo, Top-5 Share, Flip Counts
# ---------------------------------------------------------------------------

def max_drawdown(arr):
    a = np.asarray(arr, dtype=float)
    if len(a) == 0:
        return 0.0
    cum = np.cumsum(a)
    peak = np.maximum.accumulate(np.r_[0.0, cum])[1:]
    dd = peak - cum
    return float(dd.max()) if len(dd) else 0.0


def score_mask(df, mask, sub_idx=None):
    """Compute core metrics on df (or sub_idx slice) for boolean taken mask."""
    if sub_idx is not None:
        sub_df = df.iloc[sub_idx]
        m = mask[sub_idx].astype(bool)
    else:
        sub_df = df
        m = mask.astype(bool)

    n_cand = len(sub_df)
    n_taken = int(m.sum())
    y = sub_df['y'].values.astype(float)
    pnl_arr = np.where(m, y, 0.0)
    net = float(pnl_arr.sum())
    per_trade = net / n_taken if n_taken > 0 else 0.0
    trade_dd = max_drawdown(pnl_arr[m]) if n_taken > 0 else 0.0

    # Daily close DD over all active dates in sub_df
    day_series = pd.Series(pnl_arr).groupby(sub_df['eff_session_date'].astype(str).values, sort=True).sum()
    daily_dd = max_drawdown(day_series.values)
    on_frac = n_taken / n_cand if n_cand > 0 else 0.0

    return {
        'candidates': int(n_cand),
        'trades_taken': n_taken,
        'on_frac': round(on_frac, 4),
        'net': round(net, 2),
        'per_trade': round(per_trade, 2),
        'trade_max_dd': round(trade_dd, 2),
        'daily_max_dd': round(daily_dd, 2),
    }


def selection_objective(metrics):
    """Frozen train selection objective: net - 0.5 * daily_max_dd subject to on_frac >= 0.25."""
    valid = metrics['on_frac'] >= 0.25
    score = metrics['net'] - 0.5 * metrics['daily_max_dd']
    return (
        1 if valid else 0,
        score if valid else metrics['on_frac'],
        metrics['net'],
        metrics['trades_taken'],
    )


def count_flips_per_unit(df, mask, sub_idx=None):
    """Count ON<->OFF transitions per unit_dir in chronological fire order."""
    sub_df = df.iloc[sub_idx] if sub_idx is not None else df
    m = mask[sub_idx] if sub_idx is not None else mask
    flips = {}
    for u, g in sub_df.groupby('unit_dir', sort=True):
        loc = np.searchsorted(sub_df.index.values, g.index.values)
        seq = m[loc]
        flips[u] = int(np.sum(seq[1:] != seq[:-1])) if len(seq) > 1 else 0
    return flips


def day_block_bootstrap_ci90(df, mask_a, mask_b, sub_idx, n_boot=N_BOOT, seed=SEED):
    """Day-block bootstrap 90% CI of (arm_a - arm_b) net $ clustered by eff_session_date."""
    sub_df = df.iloc[sub_idx]
    y = sub_df['y'].values.astype(float)
    pa = np.where(mask_a[sub_idx], y, 0.0)
    pb = np.where(mask_b[sub_idx], y, 0.0)
    diff_day = pd.Series(pa - pb).groupby(sub_df['eff_session_date'].astype(str).values, sort=True).sum().values
    n_d = len(diff_day)
    if n_d == 0:
        return {'diff': 0.0, 'ci90': [0.0, 0.0]}
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n_d, size=(n_boot, n_d))
    totals = diff_day[idx].sum(axis=1)
    lo, hi = np.percentile(totals, [5.0, 95.0])
    return {
        'diff': round(float(diff_day.sum()), 2),
        'ci90': [round(float(lo), 2), round(float(hi), 2)],
    }


def unit_on_frac_placebo(df, mask, sub_idx, n_draws=N_PLACEBO, seed=SEED):
    """1,000-draw random-switch placebo keeping the exact ON fire count per unit_dir."""
    sub_df = df.iloc[sub_idx]
    m = mask[sub_idx].astype(bool)
    y = sub_df['y'].values.astype(float)
    arm_net = float(y[m].sum())

    unit_arrays = []
    any_partial = False
    for _, g in sub_df.groupby('unit_dir', sort=True):
        loc = np.searchsorted(sub_df.index.values, g.index.values)
        yu = y[loc]
        ku = int(m[loc].sum())
        nu = len(yu)
        if 0 < ku < nu:
            any_partial = True
        unit_arrays.append((yu, nu, ku))

    if not any_partial:
        return {'pct': None, 'p50': round(arm_net, 2), 'p95': round(arm_net, 2)}

    rng = np.random.default_rng(seed)
    totals = np.zeros(n_draws, dtype=float)
    for yu, nu, ku in unit_arrays:
        if ku == 0:
            continue
        if ku == nu:
            totals += float(yu.sum())
            continue
        for d_i in range(n_draws):
            pick = rng.choice(nu, size=ku, replace=False)
            totals[d_i] += float(yu[pick].sum())

    pct = round(float((totals < arm_net).mean() * 100.0), 1)
    return {
        'pct': pct,
        'p50': round(float(np.median(totals)), 2),
        'p95': round(float(np.percentile(totals, 95.0)), 2),
    }


def top5_days_share(df, mask_arm, mask_s0, sub_idx):
    """Compute top-5 days' share of arm net $ and (arm - S0) diff."""
    sub_df = df.iloc[sub_idx]
    y = sub_df['y'].values.astype(float)
    dates = sub_df['eff_session_date'].astype(str).values
    arm_day = pd.Series(np.where(mask_arm[sub_idx], y, 0.0)).groupby(dates).sum()
    s0_day = pd.Series(np.where(mask_s0[sub_idx], y, 0.0)).groupby(dates).sum()
    diff_day = arm_day - s0_day

    arm_tot = float(arm_day.sum())
    top5_arm = arm_day.sort_values(ascending=False).head(5)
    top5_arm_sum = float(top5_arm.sum())
    arm_share = round(top5_arm_sum / arm_tot * 100.0, 1) if arm_tot != 0 else None

    diff_tot = float(diff_day.sum())
    top5_diff = diff_day.sort_values(ascending=False).head(5)
    top5_diff_sum = float(top5_diff.sum())
    diff_share = round(top5_diff_sum / diff_tot * 100.0, 1) if diff_tot != 0 else None

    return {
        'arm_top5_sum': round(top5_arm_sum, 2),
        'arm_top5_share_pct': arm_share,
        'diff_top5_sum': round(top5_diff_sum, 2),
        'diff_top5_share_pct': diff_share,
        'top5_diff_days': [{'date': str(k), 'diff': round(float(v), 2)} for k, v in top5_diff.items()],
    }


def evaluate_arm(name, df, mask, mask_s0, mask_s1, sub_idx, h1_idx, h2_idx, full_idx):
    """Compute complete judging summary for a single binary mask arm."""
    test_m = score_mask(df, mask, sub_idx)
    h1_m = score_mask(df, mask, h1_idx)
    h2_m = score_mask(df, mask, h2_idx)
    full_m = score_mask(df, mask, full_idx)
    ci_s0 = day_block_bootstrap_ci90(df, mask, mask_s0, sub_idx)
    ci_s1 = day_block_bootstrap_ci90(df, mask, mask_s1, sub_idx)
    plac = unit_on_frac_placebo(df, mask, sub_idx)
    t5 = top5_days_share(df, mask, mask_s0, sub_idx)
    flips = count_flips_per_unit(df, mask, sub_idx)
    return {
        'arm': name,
        'test': test_m,
        'h1_test': h1_m,
        'h2_test': h2_m,
        'full_window': full_m,
        'vs_s0_ci90': ci_s0,
        'vs_s1_ci90': ci_s1,
        'placebo': plac,
        'top5': t5,
        'total_flips': int(sum(flips.values())),
        'flips_per_unit': flips,
    }


def evaluate_thompson_arm(name, df, fire_p, mask_s0, mask_s1, sub_idx, h1_idx, h2_idx, full_idx, n_seeds=N_THOMPSON_EVAL_SEEDS):
    """Evaluate Thompson sampling over 200 seeds; report mean, std, P10, P50, P90 + median-seed details."""
    seed_nets = []
    seed_per_tr = []
    seed_dds = []
    seed_trades = []
    seed_h1 = []
    seed_h2 = []
    seed_full = []
    seed_flips = []
    seed_masks = []
    for s in range(n_seeds):
        rng = np.random.default_rng(SEED + s)
        u_draw = rng.random(len(df))
        m = u_draw < fire_p
        seed_masks.append(m)
        tm = score_mask(df, m, sub_idx)
        seed_nets.append(tm['net'])
        seed_per_tr.append(tm['per_trade'])
        seed_dds.append(tm['daily_max_dd'])
        seed_trades.append(tm['trades_taken'])
        seed_h1.append(score_mask(df, m, h1_idx)['net'])
        seed_h2.append(score_mask(df, m, h2_idx)['net'])
        seed_full.append(score_mask(df, m, full_idx)['net'])
        seed_flips.append(sum(count_flips_per_unit(df, m, sub_idx).values()))

    order = np.argsort(seed_nets)
    med_seed_idx = int(order[len(order) // 2])
    med_mask = seed_masks[med_seed_idx]
    med_eval = evaluate_arm(name, df, med_mask, mask_s0, mask_s1, sub_idx, h1_idx, h2_idx, full_idx)
    med_eval['seed_summary'] = {
        'n_seeds': n_seeds,
        'mean_net': round(float(np.mean(seed_nets)), 2),
        'std_net': round(float(np.std(seed_nets, ddof=1)), 2),
        'p10_net': round(float(np.percentile(seed_nets, 10)), 2),
        'p50_net': round(float(np.percentile(seed_nets, 50)), 2),
        'p90_net': round(float(np.percentile(seed_nets, 90)), 2),
        'mean_per_trade': round(float(np.mean(seed_per_tr)), 2),
        'mean_daily_dd': round(float(np.mean(seed_dds)), 2),
        'mean_trades': round(float(np.mean(seed_trades)), 1),
        'mean_h1_net': round(float(np.mean(seed_h1)), 2),
        'mean_h2_net': round(float(np.mean(seed_h2)), 2),
        'mean_full_net': round(float(np.mean(seed_full)), 2),
        'mean_flips': round(float(np.mean(seed_flips)), 1),
        'median_seed': SEED + med_seed_idx,
    }
    return med_eval, seed_masks[med_seed_idx]


# ---------------------------------------------------------------------------
# Dataset Pipeline: Train Grid Selection + Weekly Expanding Walk-Forward
# ---------------------------------------------------------------------------

def _iso_week_starts_for_test(df, test_start):
    """Return sorted Monday-anchored YYYY-MM-DD week-start strings covering test dates."""
    dates = sorted(df['eff_session_date'].astype(str).unique().tolist())
    test_dates = [d for d in dates if d >= test_start]
    if not test_dates:
        return []
    weeks = sorted({str((pd.Timestamp(d) - pd.Timedelta(days=pd.Timestamp(d).weekday())).date()) for d in test_dates})
    return weeks


def run_dataset_experiment(ds):
    df = ds['df']
    all_days = ds['all_days']
    train_end = ds['train_end']
    test_start = ds['test_start']
    h1_end = ds['test_h1_end']
    h2_start = ds['test_h2_start']

    dates_s = df['eff_session_date'].astype(str)
    train_idx = np.flatnonzero((dates_s <= train_end).values)
    test_idx = np.flatnonzero((dates_s >= test_start).values)
    h1_idx = np.flatnonzero(((dates_s >= test_start) & (dates_s <= h1_end)).values)
    h2_idx = np.flatnonzero(((dates_s >= h2_start)).values)
    full_idx = np.arange(len(df))

    # Baselines S0 and S1
    mask_s0 = np.ones(len(df), dtype=bool)
    mask_s1 = run_s1_day_switch(df, all_days)

    # Precompute causal per-trade stream and all EW posterior curves (12 pairs)
    stream = build_causal_trade_stream(df)
    ew_cache = {}
    for h in S3_HALF_LIVES:
        for n0 in S3_PRIOR_N0:
            ew_cache[(h, n0)] = compute_unit_ew_trajectories(stream, h, n0)

    # Precompute full-history masks for every grid point in S2, S3, S5
    s2_masks = [run_s2_day_switch(df, all_days, k_scale=p['k_scale'], cap_at_s1=p['cap_at_s1']) for p in S2_GRID]
    s3_masks = [
        run_s3_hysteresis(stream, ew_cache[(p['half_life'], p['prior_n0'])][0], p['p_on'], p['p_off'])
        for p in S3_GRID
    ]
    s5_masks = [run_s5_cusum(stream, p['k_ref'], p['h_cusum']) for p in S5_GRID]

    # Pre-draw fixed 20-seed uniform matrix for S4 parameter selection
    rng_sel = np.random.default_rng(SEED + 9999)
    u_sel = rng_sel.random((N_THOMPSON_SELECT_SEEDS, len(df)))

    def _s4_grid_score(fire_p, sub_i):
        nets, dds, trs, ofs = [], [], [], []
        for s_i in range(N_THOMPSON_SELECT_SEEDS):
            m = u_sel[s_i] < fire_p
            sm = score_mask(df, m, sub_i)
            nets.append(sm['net'])
            dds.append(sm['daily_max_dd'])
            trs.append(sm['trades_taken'])
            ofs.append(sm['on_frac'])
        avg_m = {
            'net': round(float(np.mean(nets)), 2),
            'daily_max_dd': round(float(np.mean(dds)), 2),
            'trades_taken': int(round(float(np.mean(trs)))),
            'on_frac': round(float(np.mean(ofs)), 4),
            'per_trade': round(float(np.mean(nets)) / max(float(np.mean(trs)), 1.0), 2),
            'trade_max_dd': 0.0,
            'candidates': int(len(sub_i)),
        }
        return avg_m

    # 1. Evaluate FULL grids strictly on TRAIN
    train_grids = {'S2': [], 'S3': [], 'S4': [], 'S5': []}

    for p, m in zip(S2_GRID, s2_masks):
        met = score_mask(df, m, train_idx)
        train_grids['S2'].append({'params': p, 'train': met, '_obj': selection_objective(met)})
    best_s2_tr = max(range(len(S2_GRID)), key=lambda i: train_grids['S2'][i]['_obj'])

    for p, m in zip(S3_GRID, s3_masks):
        met = score_mask(df, m, train_idx)
        train_grids['S3'].append({'params': p, 'train': met, '_obj': selection_objective(met)})
    best_s3_tr = max(range(len(S3_GRID)), key=lambda i: train_grids['S3'][i]['_obj'])

    for p in S4_GRID:
        _, fp = ew_cache[(p['half_life'], p['prior_n0'])]
        met = _s4_grid_score(fp, train_idx)
        train_grids['S4'].append({'params': p, 'train': met, '_obj': selection_objective(met)})
    best_s4_tr = max(range(len(S4_GRID)), key=lambda i: train_grids['S4'][i]['_obj'])

    for p, m in zip(S5_GRID, s5_masks):
        met = score_mask(df, m, train_idx)
        train_grids['S5'].append({'params': p, 'train': met, '_obj': selection_objective(met)})
    best_s5_tr = max(range(len(S5_GRID)), key=lambda i: train_grids['S5'][i]['_obj'])

    # Clean _obj keys before JSON export
    for fam in train_grids.values():
        for row in fam:
            row.pop('_obj', None)

    # 2. Expanding Weekly Walk-Forward Refit on TEST
    week_starts = _iso_week_starts_for_test(df, test_start)
    exit_ns_all = df['exit_abs'].values.astype('datetime64[ns]').astype(np.int64)
    wf_choices = []
    wf_s2_day_sched = {}
    wf_s3_params = []
    wf_s4_fire_p = ew_cache[(S4_GRID[best_s4_tr]['half_life'], S4_GRID[best_s4_tr]['prior_n0'])][1].copy()
    wf_s5_params = []

    for wk_i, wk_s in enumerate(week_starts):
        wk_ns = pd.Timestamp(wk_s).value
        # Strictly closed history before week_start (hr-020)
        hist_idx = np.flatnonzero(exit_ns_all < wk_ns)
        if len(hist_idx) == 0:
            hist_idx = train_idx

        b2 = max(range(len(S2_GRID)), key=lambda i: selection_objective(score_mask(df, s2_masks[i], hist_idx)))
        b3 = max(range(len(S3_GRID)), key=lambda i: selection_objective(score_mask(df, s3_masks[i], hist_idx)))
        b4 = max(
            range(len(S4_GRID)),
            key=lambda i: selection_objective(_s4_grid_score(ew_cache[(S4_GRID[i]['half_life'], S4_GRID[i]['prior_n0'])][1], hist_idx)),
        )
        b5 = max(range(len(S5_GRID)), key=lambda i: selection_objective(score_mask(df, s5_masks[i], hist_idx)))

        p2, p3, p4, p5 = S2_GRID[b2], S3_GRID[b3], S4_GRID[b4], S5_GRID[b5]
        wf_s3_params.append(p3)
        wf_s5_params.append(p5)
        wf_choices.append({
            'week_start': wk_s,
            'hist_n': int(len(hist_idx)),
            'S2': p2, 'S3': p3, 'S4': p4, 'S5': p5,
        })

        wk_end_ns = pd.Timestamp(week_starts[wk_i + 1]).value if wk_i + 1 < len(week_starts) else 10**19
        in_wk_fire = (stream['fired_ns'] >= wk_ns) & (stream['fired_ns'] < wk_end_ns)
        _, fp4 = ew_cache[(p4['half_life'], p4['prior_n0'])]
        wf_s4_fire_p[in_wk_fire] = fp4[in_wk_fire]

        for d_str in sorted(set(dates_s[in_wk_fire].tolist())):
            wf_s2_day_sched[d_str] = p2

    # Note: run_s3_walk_forward_weekly indexes week_starts starting at 0, so prepend a sentinel pre-test week
    # using train_selected params before test_start
    pre_week = str((pd.Timestamp(df['eff_session_date'].min()) - pd.Timedelta(days=7)).date())
    all_weeks_s3 = [pre_week] + week_starts
    all_params_s3 = [S3_GRID[best_s3_tr]] + wf_s3_params
    all_params_s5 = [S5_GRID[best_s5_tr]] + wf_s5_params

    mask_s2_tr = s2_masks[best_s2_tr]
    mask_s2_wf = run_s2_day_switch(df, all_days, day_schedule=wf_s2_day_sched,
                                   k_scale=S2_GRID[best_s2_tr]['k_scale'],
                                   cap_at_s1=S2_GRID[best_s2_tr]['cap_at_s1'])
    mask_s3_tr = s3_masks[best_s3_tr]
    mask_s3_wf = run_s3_walk_forward_weekly(df, stream, ew_cache, all_weeks_s3, all_params_s3)
    mask_s5_tr = s5_masks[best_s5_tr]
    mask_s5_wf = run_s5_walk_forward_weekly(df, stream, all_weeks_s3, all_params_s5)

    fp_s4_tr = ew_cache[(S4_GRID[best_s4_tr]['half_life'], S4_GRID[best_s4_tr]['prior_n0'])][1]

    # 3. Evaluate all arms on Test
    arms_out = {}
    arm_masks = {
        'S0_ALWAYS_ON': mask_s0,
        'S1_W5_C5_U7': mask_s1,
        'S2_RATE_SCALED_TR': mask_s2_tr,
        'S2_RATE_SCALED_WF': mask_s2_wf,
        'S3_BAYES_HYST_TR': mask_s3_tr,
        'S3_BAYES_HYST_WF': mask_s3_wf,
        'S5_CUSUM_TR': mask_s5_tr,
        'S5_CUSUM_WF': mask_s5_wf,
    }
    for aname, amask in arm_masks.items():
        arms_out[aname] = evaluate_arm(aname, df, amask, mask_s0, mask_s1, test_idx, h1_idx, h2_idx, full_idx)

    s4_tr_eval, mask_s4_tr_med = evaluate_thompson_arm(
        'S4_THOMPSON_TR', df, fp_s4_tr, mask_s0, mask_s1, test_idx, h1_idx, h2_idx, full_idx
    )
    s4_wf_eval, mask_s4_wf_med = evaluate_thompson_arm(
        'S4_THOMPSON_WF', df, wf_s4_fire_p, mask_s0, mask_s1, test_idx, h1_idx, h2_idx, full_idx
    )
    arms_out['S4_THOMPSON_TR'] = s4_tr_eval
    arms_out['S4_THOMPSON_WF'] = s4_wf_eval

    # 4. Per-unit table on Test
    all_eval_masks = dict(arm_masks)
    all_eval_masks['S4_THOMPSON_TR_MED'] = mask_s4_tr_med
    all_eval_masks['S4_THOMPSON_WF_MED'] = mask_s4_wf_med
    per_unit = []
    sub_test_df = df.iloc[test_idx]
    for udir, g in sub_test_df.groupby('unit_dir', sort=True):
        u_idx = g.index.values
        row = {'unit': udir, 'n_test': int(len(u_idx)), 'n_total': int((df['unit_dir'] == udir).sum())}
        for aname, amask in all_eval_masks.items():
            m = amask[u_idx]
            row[aname] = {
                'taken': int(m.sum()),
                'net': round(float(df.loc[u_idx, 'y'].values[m].sum()), 2),
                'flips': int(np.sum(m[1:] != m[:-1])) if len(m) > 1 else 0,
            }
        # Also include S4 mean over 200 seeds per unit for WF
        row['S4_THOMPSON_WF_EXP_TAKEN'] = round(float(wf_s4_fire_p[u_idx].sum()), 1)
        row['S4_THOMPSON_WF_EXP_NET'] = round(float((wf_s4_fire_p[u_idx] * df.loc[u_idx, 'y'].values).sum()), 2)
        per_unit.append(row)

    # 5. Secondary check on unified_pool: stacked with off-for-the-day (BASE_PLUS_RO1)
    stacked_offday = None
    if ds['name'] == 'unified_pool':
        off_mask = compute_off_for_day_mask(df)
        stacked_offday = {}
        for aname, amask in all_eval_masks.items():
            comb = amask & (~off_mask)
            stacked_offday[aname] = evaluate_arm(
                f'{aname}_PLUS_OFFDAY', df, comb, mask_s0, mask_s1 & (~off_mask), test_idx, h1_idx, h2_idx, full_idx
            )

    return {
        'dataset': ds['name'],
        'window': {
            'start': all_days[0],
            'end': all_days[-1],
            'train_end': train_end,
            'test_start': test_start,
            'test_h1_end': h1_end,
            'test_h2_start': h2_start,
            'n_total': int(len(df)),
            'n_train': int(len(train_idx)),
            'n_test': int(len(test_idx)),
            'n_units': int(df['unit_dir'].nunique()),
        },
        'train_selected': {
            'S2': S2_GRID[best_s2_tr],
            'S3': S3_GRID[best_s3_tr],
            'S4': S4_GRID[best_s4_tr],
            'S5': S5_GRID[best_s5_tr],
        },
        'train_grids': train_grids,
        'wf_weekly_choices': wf_choices,
        'arms': arms_out,
        'per_unit_test': per_unit,
        'stacked_with_offday_test': stacked_offday,
    }


def main():
    tell_ds = load_tell_dataset()
    uni_ds = load_unified_dataset(window_end='2026-11-24')

    res_tell = run_dataset_experiment(tell_ds)
    res_uni = run_dataset_experiment(uni_ds)

    payload = {'amt_tell': res_tell, 'unified_pool': res_uni}
    out_path = os.path.join(ROOT, 'reports', 'adaptive_switch_20261125.json')
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, 'w') as fh:
        json.dump(payload, fh, indent=2)

    # Print compact stdout summary
    for key in ('amt_tell', 'unified_pool'):
        r = payload[key]
        print(f"=== {key} ({r['window']['test_start']}..{r['window']['end']}, N_test={r['window']['n_test']}) ===")
        print('train_selected:', r['train_selected'])
        for aname, a in r['arms'].items():
            t = a['test']
            ss = a.get('seed_summary')
            extra = (
                f" | 200-seed mean=${ss['mean_net']} std=${ss['std_net']} P10=${ss['p10_net']} P90=${ss['p90_net']}"
                if ss else ''
            )
            print(
                f"  {aname:20s}: tr={t['trades_taken']:4d} ({t['on_frac']*100:5.1f}%) "
                f"net=${t['net']:8.2f} $/tr=${t['per_trade']:6.2f} dd=${t['daily_max_dd']:7.2f} "
                f"H1=${a['h1_test']['net']:7.2f} H2=${a['h2_test']['net']:7.2f} "
                f"plac={a['placebo']['pct']} flips={a['total_flips']} "
                f"vsS0={a['vs_s0_ci90']['diff']:+8.2f}{a['vs_s0_ci90']['ci90']} "
                f"vsS1={a['vs_s1_ci90']['diff']:+8.2f}{a['vs_s1_ci90']['ci90']}{extra}"
            )


if __name__ == '__main__':
    main()
