"""Offline intraday-brakes test on fire_sim history (explore only).

Prereg: docs/INTRADAY_BRAKES_PREREG_20261125.md
Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/intraday_brakes.py
"""
import datetime
import heapq
import json
import math
import os
import sys
from collections import defaultdict

import numpy as np
import pandas as pd

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, '..', '..'))
sys.path.insert(0, SCRIPT_DIR)
sys.path.insert(0, os.path.join(REPO_ROOT, 'scripts', 'vx_flow'))

import leaderboard
from forward_variants import _session_date_from_ts

WINDOW_START = '2026-07-09'
WINDOW_END = '2026-11-23'
H1_END = '2026-10-10'
H2_START = '2026-10-13'
MIN_HISTORY_SESSIONS = 20
TRAILING_SESSIONS = 60
D2_GIVEBACK_FRAC = 0.65
N_PLACEBO_DRAWS = 1000
N_BOOT_DRAWS = 2000

ARMS_ORDER = ['A0', 'B2', 'B3', 'L2', 'L2P', 'D1', 'D2', 'V', 'COMBO']


def effective_session_date(ts_str, fallback=None):
    """Derive CME/NQ effective session_date ('YYYY-MM-DD') using the 18:00 ET boundary."""
    return _session_date_from_ts(ts_str, fallback=fallback)


def _decision_seconds_in_session(fired_at_series, session_date_series):
    """Convert fired_at timestamps to seconds since 18:00:00 ET of (session_date - 1 day)."""
    sd = pd.to_datetime(session_date_series)
    sess_start = sd - pd.Timedelta(hours=6)
    fired = pd.to_datetime(fired_at_series, format='mixed')
    return (fired - sess_start).dt.total_seconds()


def load_vix1d_vix_top_tercile_dates():
    """Return set of session_date strings ('YYYY-MM-DD') in the top tercile of trailing-60 VIX1D/VIX."""
    import daily_doors as dd
    d_df = dd.prepare()
    d_df['r1d'] = d_df['VIX1D'] / d_df['VIX']
    d_df['pct'] = dd.pct_trailing(d_df['r1d'], n=TRAILING_SESSIONS)
    top = d_df[d_df['pct'] >= (2.0 / 3.0)]
    return set(top.index.strftime('%Y-%m-%d').tolist())


def compute_causal_daily_limits(df_a0, min_history=MIN_HISTORY_SESSIONS, window=TRAILING_SESSIONS):
    """Compute strictly causal trailing-60-session D1 (P5 of session P&L) and D2 (P75 of positive session P&Ls).

    Returns dict: session_date -> {'d1_limit': float|None, 'd2_thresh': float|None}
    """
    daily_pnl = (
        df_a0.groupby(df_a0['eff_session_date'].astype(str), sort=True)['dollars_LIVE']
        .sum()
        .sort_index()
    )
    dates = list(daily_pnl.index)
    vals = daily_pnl.values.astype(float)
    limits = {}
    for i, d in enumerate(dates):
        hist = vals[max(0, i - window):i]
        d1 = float(np.percentile(hist, 5)) if len(hist) >= min_history else None
        pos_hist = hist[hist > 0]
        d2 = float(np.percentile(pos_hist, 75)) if (len(hist) >= min_history and len(pos_hist) >= 5) else None
        limits[d] = {'d1_limit': d1, 'd2_thresh': d2}
    return limits


def simulate_intraday_brakes(
    df,
    arm_spec,
    daily_limits=None,
    vix_top_tercile_dates=None,
):
    """Simulate an arm chronologically across sessions with strict t_exit_LIVE < next t_dec causality.

    arm_spec keys (all optional):
      setup_loss_limit: int (e.g. 2 or 3)
      vix_adaptive_setup: bool (if True, use 2 on vix_top_tercile_dates else 3)
      level_loss_limit: int (e.g. 2)
      level_paid_bonus: int (e.g. 1 if level already hit TARGET_HIT this session)
      use_d1: bool (block new entries once realized_pnl <= d1_limit)
      use_d2: bool (once realized_pnl >= d2_thresh, block new entries once realized_pnl < 0.65 * peak_realized_pnl)

    Returns a copy of df with added columns:
      sim_blocked (bool), sim_dollars (float)
    """
    if len(df) == 0:
        out = df.copy()
        out['sim_blocked'] = pd.Series(dtype=bool)
        out['sim_dollars'] = pd.Series(dtype=float)
        return out

    work = df.copy()
    if 'eff_session_date' not in work.columns:
        work['eff_session_date'] = [
            effective_session_date(fa, fallback=sd)
            for fa, sd in zip(work['fired_at'], work['session_date'])
        ]
    if 't_dec_sec' not in work.columns:
        work['t_dec_sec'] = _decision_seconds_in_session(work['fired_at'], work['eff_session_date'])

    work = work.sort_values(['eff_session_date', 't_dec_sec', 'id'], kind='mergesort').reset_index(drop=True)

    daily_limits = daily_limits or {}
    vix_top = vix_top_tercile_dates or set()

    setup_limit_fixed = arm_spec.get('setup_loss_limit')
    vix_adaptive = bool(arm_spec.get('vix_adaptive_setup', False))
    level_limit = arm_spec.get('level_loss_limit')
    level_paid_bonus = int(arm_spec.get('level_paid_bonus', 0))
    use_d1 = bool(arm_spec.get('use_d1', False))
    use_d2 = bool(arm_spec.get('use_d2', False))

    n = len(work)
    blocked_arr = np.zeros(n, dtype=bool)
    dollars_arr = np.zeros(n, dtype=float)

    eff_dates = work['eff_session_date'].astype(str).values
    t_decs = work['t_dec_sec'].values.astype(float)
    t_exits = work['t_exit_LIVE'].values.astype(float)
    filled_arr = work['filled_LIVE'].fillna(False).astype(bool).values
    raw_dollars = work['dollars_LIVE'].fillna(0.0).values.astype(float)
    outcomes = work['outcome_LIVE'].astype(str).values
    setups = work['setup_type'].astype(str).values
    levels = work['base_level'].fillna('UNKNOWN').astype(str).values

    # Iterate session by session (18:00 ET boundary reset)
    start_idx = 0
    while start_idx < n:
        sess = eff_dates[start_idx]
        end_idx = start_idx + 1
        while end_idx < n and eff_dates[end_idx] == sess:
            end_idx += 1

        lim = daily_limits.get(sess, {})
        d1_limit = lim.get('d1_limit') if use_d1 else None
        d2_thresh = lim.get('d2_thresh') if use_d2 else None

        if vix_adaptive:
            setup_limit = 2 if (sess in vix_top) else 3
        else:
            setup_limit = setup_limit_fixed

        # Per-session state (reset at 18:00 ET boundary)
        open_heap = []  # (t_exit, idx, dollars, setup, level, outcome)
        setup_losses = defaultdict(int)
        level_losses = defaultdict(int)
        level_hit_target = defaultdict(bool)
        realized_pnl = 0.0
        peak_realized_pnl = 0.0
        d2_armed = False

        for i in range(start_idx, end_idx):
            t_dec = t_decs[i]

            # 1. Resolve all open trades whose t_exit_LIVE is strictly BEFORE t_dec
            while open_heap and open_heap[0][0] < t_dec:
                _, _, d_pnl, st, lv, outc = heapq.heappop(open_heap)
                realized_pnl += d_pnl
                if realized_pnl > peak_realized_pnl:
                    peak_realized_pnl = realized_pnl
                if d2_thresh is not None and realized_pnl >= d2_thresh:
                    d2_armed = True
                if d_pnl < 0:
                    setup_losses[st] += 1
                    level_losses[lv] += 1
                if outc == 'TARGET_HIT':
                    level_hit_target[lv] = True

            # 2. Check brakes on new entry i
            is_blocked = False
            st_i = setups[i]
            lv_i = levels[i]

            if setup_limit is not None and setup_losses[st_i] >= setup_limit:
                is_blocked = True
            if not is_blocked and level_limit is not None:
                allowed = level_limit + (level_paid_bonus if level_hit_target[lv_i] else 0)
                if level_losses[lv_i] >= allowed:
                    is_blocked = True
            if not is_blocked and d1_limit is not None and realized_pnl <= d1_limit:
                is_blocked = True
            if not is_blocked and d2_armed and realized_pnl < (D2_GIVEBACK_FRAC * peak_realized_pnl):
                is_blocked = True

            blocked_arr[i] = is_blocked
            if is_blocked:
                dollars_arr[i] = 0.0
            else:
                d_i = raw_dollars[i]
                dollars_arr[i] = d_i
                if filled_arr[i] and not math.isnan(t_exits[i]):
                    heapq.heappush(open_heap, (t_exits[i], i, d_i, st_i, lv_i, outcomes[i]))

        start_idx = end_idx

    work['sim_blocked'] = blocked_arr
    work['sim_dollars'] = dollars_arr
    return work


def _equity_stats(daily_pnl_series):
    """Compute net $, max drawdown, worst session, $ per session from a sorted daily P&L series."""
    if len(daily_pnl_series) == 0:
        return {
            'net_dollars': 0.0,
            'max_drawdown': 0.0,
            'worst_session': 0.0,
            'dollars_per_session': 0.0,
            'n_sessions': 0,
        }
    vals = daily_pnl_series.values.astype(float)
    cum = np.cumsum(vals)
    peaks = np.maximum.accumulate(np.insert(cum, 0, 0.0))[1:]
    dd = np.maximum(0.0, peaks - cum)
    return {
        'net_dollars': round(float(vals.sum()), 2),
        'max_drawdown': round(float(dd.max()) if len(dd) else 0.0, 2),
        'worst_session': round(float(vals.min()), 2),
        'dollars_per_session': round(float(vals.mean()), 2),
        'n_sessions': int(len(vals)),
    }


def _bootstrap_delta_ci90(arm_daily, a0_daily, n_draws=N_BOOT_DRAWS, seed=17):
    """Day-block bootstrap 90% CI of (arm_net - a0_net) resampling session dates."""
    aligned = pd.DataFrame({'arm': arm_daily, 'a0': a0_daily}).fillna(0.0)
    deltas = (aligned['arm'] - aligned['a0']).values.astype(float)
    n_days = len(deltas)
    if n_days == 0:
        return [0.0, 0.0]
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n_days, size=(n_draws, n_days))
    boot_sums = deltas[idx].sum(axis=1)
    return [round(float(np.percentile(boot_sums, 5)), 2), round(float(np.percentile(boot_sums, 95)), 2)]


def _random_skip_placebo(df_slice, blocked_mask_slice, all_sessions, a0_max_dd, n_draws=N_PLACEBO_DRAWS, seed=42):
    """Block the same number of fires at random within each session (1,000 draws).

    Returns dict with p90_net, p90_dd_red, arm_net_pct_rank, arm_dd_red_pct_rank, beats_placebo.
    """
    sess_col = df_slice['eff_session_date'].astype(str).values
    raw_d = df_slice['dollars_LIVE'].fillna(0.0).values.astype(float)
    sess_to_idx = {s: i for i, s in enumerate(all_sessions)}
    n_sess = len(all_sessions)

    # Pre-group fire indices and blocked counts per session
    sess_groups = []
    for s in all_sessions:
        mask_s = (sess_col == s)
        idxs = np.where(mask_s)[0]
        k_block = int(blocked_mask_slice[idxs].sum())
        if len(idxs) > 0:
            sess_groups.append((sess_to_idx[s], raw_d[idxs], k_block))

    rng = np.random.default_rng(seed)
    daily_mat = np.zeros((n_draws, n_sess), dtype=float)

    for s_idx, d_vals, k_block in sess_groups:
        m = len(d_vals)
        total_s = float(d_vals.sum())
        if k_block <= 0:
            daily_mat[:, s_idx] = total_s
        elif k_block >= m:
            daily_mat[:, s_idx] = 0.0
        else:
            # Sample k_block indices without replacement per draw
            # Fast vectorized random keys argsort
            rand_keys = rng.random((n_draws, m))
            drop_idx = np.argpartition(rand_keys, k_block, axis=1)[:, :k_block]
            dropped_sum = d_vals[drop_idx].sum(axis=1)
            daily_mat[:, s_idx] = total_s - dropped_sum

    placebo_nets = daily_mat.sum(axis=1)
    cum = np.cumsum(daily_mat, axis=1)
    peaks = np.maximum.accumulate(np.concatenate([np.zeros((n_draws, 1)), cum], axis=1), axis=1)[:, 1:]
    placebo_dds = np.maximum(0.0, peaks - cum).max(axis=1)
    placebo_dd_reds = a0_max_dd - placebo_dds

    arm_daily = pd.Series(0.0, index=all_sessions)
    arm_vals = np.where(blocked_mask_slice, 0.0, raw_d)
    for s, v in pd.Series(arm_vals).groupby(sess_col).sum().items():
        if s in arm_daily.index:
            arm_daily[s] = float(v)
    arm_stats = _equity_stats(arm_daily)
    arm_net = arm_stats['net_dollars']
    arm_dd_red = a0_max_dd - arm_stats['max_drawdown']

    p90_net = float(np.percentile(placebo_nets, 90))
    p90_dd_red = float(np.percentile(placebo_dd_reds, 90))
    net_pct_rank = float((placebo_nets < arm_net).mean() * 100.0)
    dd_red_pct_rank = float((placebo_dd_reds < arm_dd_red).mean() * 100.0)

    return {
        'p90_net': round(p90_net, 2),
        'p90_dd_red': round(p90_dd_red, 2),
        'net_pct_rank': round(net_pct_rank, 1),
        'dd_red_pct_rank': round(dd_red_pct_rank, 1),
        'beats_placebo': bool(arm_net > p90_net or arm_dd_red > p90_dd_red),
    }


def evaluate_arm_slice(sim_df, a0_df, slice_name, all_sessions, is_a0=False):
    """Evaluate one simulated arm on a session slice (POOLED, RTH, or GLOBEX)."""
    if slice_name == 'POOLED':
        sub = sim_df
        a0_sub = a0_df
    else:
        sub = sim_df[sim_df['session'] == slice_name]
        a0_sub = a0_df[a0_df['session'] == slice_name]

    arm_daily = sub.groupby(sub['eff_session_date'].astype(str))['sim_dollars'].sum().reindex(all_sessions, fill_value=0.0)
    a0_daily = a0_sub.groupby(a0_sub['eff_session_date'].astype(str))['sim_dollars'].sum().reindex(all_sessions, fill_value=0.0)

    stats = _equity_stats(arm_daily)
    a0_stats = _equity_stats(a0_daily)

    delta_net = round(stats['net_dollars'] - a0_stats['net_dollars'], 2)
    dd_red = round(a0_stats['max_drawdown'] - stats['max_drawdown'], 2)
    dd_red_pct = round((dd_red / a0_stats['max_drawdown'] * 100.0), 1) if a0_stats['max_drawdown'] > 0 else 0.0

    h1_mask = [s <= H1_END for s in all_sessions]
    h2_mask = [s >= H2_START for s in all_sessions]
    h1_delta = round(float((arm_daily[h1_mask] - a0_daily[h1_mask]).sum()), 2)
    h2_delta = round(float((arm_daily[h2_mask] - a0_daily[h2_mask]).sum()), 2)
    halves_agree = bool((h1_delta > 0 and h2_delta > 0) or (h1_delta < 0 and h2_delta < 0))

    n_fires = int(len(sub))
    n_blocked = int(sub['sim_blocked'].sum())
    n_taken = n_fires - n_blocked

    out = {
        **stats,
        'n_fires': n_fires,
        'n_taken': n_taken,
        'n_blocked': n_blocked,
        'delta_vs_a0': delta_net,
        'delta_ci90': [0.0, 0.0] if is_a0 else _bootstrap_delta_ci90(arm_daily, a0_daily),
        'dd_reduction': dd_red,
        'dd_reduction_pct': dd_red_pct,
        'h1_delta': h1_delta,
        'h2_delta': h2_delta,
        'halves_agree_sign': halves_agree,
    }

    if is_a0:
        out['placebo'] = None
        out['wire_worthy'] = False
    else:
        placebo = _random_skip_placebo(
            sub, sub['sim_blocked'].values.astype(bool), all_sessions, a0_stats['max_drawdown']
        )
        out['placebo'] = placebo
        cond_net_or_dd = (
            (stats['net_dollars'] >= a0_stats['net_dollars'])
            or (
                a0_stats['net_dollars'] > 0
                and stats['net_dollars'] >= 0.80 * a0_stats['net_dollars']
                and dd_red_pct >= 25.0
            )
        )
        out['wire_worthy'] = bool(cond_net_or_dd and placebo['beats_placebo'] and halves_agree)

    return out


def build_arm_specs():
    """Return fixed arm specifications from docs/INTRADAY_BRAKES_PREREG_20261125.md."""
    return {
        'A0': {},
        'B2': {'setup_loss_limit': 2},
        'B3': {'setup_loss_limit': 3},
        'L2': {'level_loss_limit': 2},
        'L2P': {'level_loss_limit': 2, 'level_paid_bonus': 1},
        'D1': {'use_d1': True},
        'D2': {'use_d2': True},
        'V': {'vix_adaptive_setup': True},
    }


def select_combo_arm(df, daily_limits, vix_top, a0_df, all_sessions):
    """Choose best of B2 / B3 / V + L2 + D1 + D2 by the prereg rule."""
    candidates = {
        'B2+L2+D1+D2': {'setup_loss_limit': 2, 'level_loss_limit': 2, 'use_d1': True, 'use_d2': True},
        'B3+L2+D1+D2': {'setup_loss_limit': 3, 'level_loss_limit': 2, 'use_d1': True, 'use_d2': True},
        'V+L2+D1+D2': {'vix_adaptive_setup': True, 'level_loss_limit': 2, 'use_d1': True, 'use_d2': True},
    }
    scored = []
    for name, spec in candidates.items():
        sim_df = simulate_intraday_brakes(df, spec, daily_limits=daily_limits, vix_top_tercile_dates=vix_top)
        ev = evaluate_arm_slice(sim_df, a0_df, 'POOLED', all_sessions, is_a0=False)
        scored.append((name, spec, sim_df, ev))

    # Prefer wire-worthy, then highest net_dollars
    scored.sort(key=lambda x: (int(x[3]['wire_worthy']), x[3]['net_dollars']), reverse=True)
    best_name, best_spec, best_sim, _ = scored[0]
    cand_summary = {
        name: {
            'net_dollars': ev['net_dollars'],
            'delta_vs_a0': ev['delta_vs_a0'],
            'max_drawdown': ev['max_drawdown'],
            'wire_worthy': ev['wire_worthy'],
        }
        for name, _, _, ev in scored
    }
    return best_name, best_spec, best_sim, cand_summary


def run_book(df, vix_top, book_name):
    """Run all 9 arms (A0 + 8 test arms) on a book DataFrame."""
    all_sessions = sorted(df['eff_session_date'].astype(str).unique().tolist())
    specs = build_arm_specs()
    a0_df = simulate_intraday_brakes(df, specs['A0'], daily_limits=None, vix_top_tercile_dates=vix_top)
    daily_limits = compute_causal_daily_limits(a0_df)

    arms_out = {}
    for arm_name in ['A0', 'B2', 'B3', 'L2', 'L2P', 'D1', 'D2', 'V']:
        sim_df = a0_df if arm_name == 'A0' else simulate_intraday_brakes(
            df, specs[arm_name], daily_limits=daily_limits, vix_top_tercile_dates=vix_top
        )
        arms_out[arm_name] = {
            s: evaluate_arm_slice(sim_df, a0_df, s, all_sessions, is_a0=(arm_name == 'A0'))
            for s in ('POOLED', 'RTH', 'GLOBEX')
        }

    combo_name, _, combo_sim, combo_cands = select_combo_arm(df, daily_limits, vix_top, a0_df, all_sessions)
    arms_out['COMBO'] = {
        s: evaluate_arm_slice(combo_sim, a0_df, s, all_sessions, is_a0=False)
        for s in ('POOLED', 'RTH', 'GLOBEX')
    }
    arms_out['COMBO']['selected_variant'] = combo_name
    arms_out['COMBO']['candidates'] = combo_cands

    return {
        'book': book_name,
        'n_fires': int(len(df)),
        'n_sessions': int(len(all_sessions)),
        'h1_sessions': int(sum(1 for s in all_sessions if s <= H1_END)),
        'h2_sessions': int(sum(1 for s in all_sessions if s >= H2_START)),
        'arms': arms_out,
    }


def main():
    sim_path = os.path.join(REPO_ROOT, 'scratch', 'fire_sim', 'fire_sim_outcomes.parquet')
    fires_path = os.path.join(REPO_ROOT, 'scratch', 'fire_sim', 'fires.parquet')
    if not os.path.exists(sim_path):
        # Worktree fallback to main repo scratch
        main_scratch = '/home/mmoniz/trading-journal/scratch/fire_sim'
        sim_path = os.path.join(main_scratch, 'fire_sim_outcomes.parquet')
        fires_path = os.path.join(main_scratch, 'fires.parquet')

    res = leaderboard.load_clean_sim_data(sim_path, fires_path)
    df = res['simulable_df'].copy()

    if 'base_level' not in df.columns or df['base_level'].isna().any():
        fdf = pd.read_parquet(fires_path, columns=['id', 'base_level'])
        lvl_map = dict(zip(fdf['id'].astype(int), fdf['base_level'].astype(str)))
        df['base_level'] = df['id'].astype(int).map(lvl_map)

    df['eff_session_date'] = [
        effective_session_date(fa, fallback=sd)
        for fa, sd in zip(df['fired_at'], df['session_date'])
    ]
    df = df[(df['eff_session_date'] >= WINDOW_START) & (df['eff_session_date'] <= WINDOW_END)].copy()
    df['t_dec_sec'] = _decision_seconds_in_session(df['fired_at'], df['eff_session_date'])

    vix_top = load_vix1d_vix_top_tercile_dates()

    primary = run_book(df, vix_top, 'ALL_CLEAN_SIMULABLE')
    mm_df = df[df['kind'] == 'MARKET_MECHANICS'].copy()
    secondary = run_book(mm_df, vix_top, 'MARKET_MECHANICS')

    report = {
        'prereg': 'docs/INTRADAY_BRAKES_PREREG_20261125.md',
        'family': 'intraday_brakes_20261125',
        'data_window': f'{WINDOW_START}..{WINDOW_END}',
        'halves': {'H1': f'<= {H1_END}', 'H2': f'>= {H2_START}'},
        'vix_top_tercile_sessions_in_window': int(len([s for s in df['eff_session_date'].unique() if s in vix_top])),
        'primary': primary,
        'secondary_market_mechanics': secondary,
    }

    out_dir = os.path.join(REPO_ROOT, 'reports')
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, 'intraday_brakes_explore_2026-11-25.json')
    with open(out_path, 'w') as f:
        json.dump(report, f, indent=2)
    print(f'Wrote {out_path}')


if __name__ == '__main__':
    main()
