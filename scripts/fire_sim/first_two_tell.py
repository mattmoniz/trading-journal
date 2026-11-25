"""Offline 'first or second time' tell replay on fire_sim history (explore only).

Prereg: docs/FIRST_TWO_TELL_PREREG_20261125.md (FROZEN SPEC)
Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/first_two_tell.py
"""
import json
import math
import os
import sys
from collections import defaultdict

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)

import intraday_brakes as ib
import switch_day_replay as sdr

WINDOW_START = '2026-07-09'
WINDOW_END = '2026-11-23'
H1_END = '2026-10-10'
H2_START = '2026-10-13'
TRAILING_SESSIONS = 60
MIN_PRIOR_LOSSES = 15
N_PLACEBO_DRAWS = 1000
N_BOOT_DRAWS = 2000

ARMS_ORDER = ['ALWAYS_ON', 'BASE_2LOSS', 'RO1_ONLY', 'BASE_PLUS_RO1', 'BASE_PLUS_FF1']


def load_enriched_fires(sim_path=None, fires_path=None):
    """Load clean simulable fires via switch_day_replay.prepare_fires and merge geometry from fires.parquet."""
    d = sdr.prepare_fires(sim_path=sim_path, fires_path=fires_path)
    fp = fires_path or sdr.resolve_data_path('scratch/fire_sim/fires.parquet')
    f_cols = pd.read_parquet(
        fp,
        columns=['id', 'is_long', 'price_at_detection', 'stop_level', 'entry_zone_low', 'entry_zone_high'],
    )
    d = d.merge(f_cols, on='id', how='left')
    # Fallback base_level for any unmatched LEVEL setup
    d['level_unit_key'] = np.where(
        d['level_lock_key'].notna() & (d['level_lock_key'].astype(str) != ''),
        d['level_lock_key'].astype(str),
        d['base_level'].fillna('UNKNOWN').astype(str),
    )
    # Causal pool key for trailing-60 loss distributions
    is_mm = d['kind'].astype(str) == 'MARKET_MECHANICS'
    d['dist_pool'] = np.where(
        is_mm,
        'MARKET_MECHANICS|' + d['sess'].astype(str),
        d['kind'].astype(str) + '|' + d['bet_class'].fillna('UNKNOWN').astype(str) + '|' + d['sess'].astype(str),
    )
    return compute_payoff_geometry(d)


def compute_payoff_geometry(df):
    """Compute pre-fill R_pts, mfe_R, pnl_R, dt_sec, and base signal bucket (NEUTRAL/WORKED/LOSS)."""
    work = df.copy()
    side = np.where(pd.to_numeric(work['is_long'], errors='coerce') == 1, 1.0, -1.0)
    pad = pd.to_numeric(work['price_at_detection'], errors='coerce')
    sl = pd.to_numeric(work['stop_level'], errors='coerce')
    ezl = pd.to_numeric(work['entry_zone_low'], errors='coerce')
    ezh = pd.to_numeric(work['entry_zone_high'], errors='coerce')

    use_pad = np.isfinite(pad) & np.isfinite(sl) & (side * (pad - sl) > 0)
    entry_ref = np.where(use_pad, pad, 0.5 * (ezl + ezh))
    r_pts = side * (entry_ref - sl)
    valid_r = np.isfinite(r_pts) & (r_pts > 0)
    work = work[valid_r].copy()

    side = side[valid_r]
    r_pts = r_pts[valid_r]
    mfe_pts = pd.to_numeric(work['mfe_pts_LIVE'], errors='coerce').values
    entry_live = pd.to_numeric(work['entry_LIVE'], errors='coerce').values
    exit_live = pd.to_numeric(work['exit_LIVE'], errors='coerce').values
    t_entry = pd.to_numeric(work['t_entry_LIVE'], errors='coerce').values
    t_exit = pd.to_numeric(work['t_exit_LIVE'], errors='coerce').values

    work['R_pts'] = r_pts
    work['mfe_R'] = mfe_pts / r_pts
    work['pnl_R'] = (side * (exit_live - entry_live)) / r_pts
    work['dt_sec'] = t_exit - t_entry

    filled = work['filled_LIVE'].fillna(False).astype(bool).values
    outcome = work['outcome_LIVE'].astype(str).values
    mfe_r = work['mfe_R'].values
    pnl_r = work['pnl_R'].values

    is_neutral = (~filled) | (
        (outcome == 'TIME_EXPIRED') & (np.abs(pnl_r) < 0.25) & (mfe_r < 1.0)
    )
    is_worked = filled & (
        (outcome == 'TARGET_HIT')
        | (mfe_r >= 1.0)
        | ((outcome == 'TIME_EXPIRED') & (pnl_r >= 0.25))
    )
    is_loss = filled & (~is_worked) & (
        (outcome == 'STOP_HIT') | ((outcome == 'TIME_EXPIRED') & (pnl_r <= -0.25))
    )

    base_class = np.where(is_neutral, 'NEUTRAL', np.where(is_worked, 'WORKED', np.where(is_loss, 'LOSS', 'NEUTRAL')))
    work['base_class'] = base_class
    return work


def classify_signals_causally(df, all_sessions=None, min_prior_losses=MIN_PRIOR_LOSSES, trail_sessions=TRAILING_SESSIONS):
    """Classify every LOSS into FAIR-FIGHT vs RUN_OVER (both RO_2D and RO_1D) using strictly causal trailing-60 distributions.

    For each fire j, only prior LOSS fires in the same dist_pool within the trailing `trail_sessions`
    sessions whose exit_abs < exit_abs_j enter the trailing distribution.
    """
    work = df.copy()
    if all_sessions is None:
        all_sessions = sorted(work['eff_session_date'].astype(str).unique().tolist())
    sess_idx_map = {s: i for i, s in enumerate(all_sessions)}

    # Sort by resolution time (exit_abs, id) for causal accumulation
    work['_orig_pos'] = np.arange(len(work))
    work['_sess_idx'] = work['eff_session_date'].astype(str).map(sess_idx_map).fillna(-1).astype(int)
    work = work.sort_values(['exit_abs', 'id'], kind='mergesort').reset_index(drop=True)

    n = len(work)
    cls_ro2d = work['base_class'].values.copy()
    cls_ro1d = work['base_class'].values.copy()

    pools = work['dist_pool'].astype(str).values
    base_cls = work['base_class'].values
    outcomes = work['outcome_LIVE'].astype(str).values
    mfe_r = work['mfe_R'].values
    dt_sec = work['dt_sec'].values
    exit_abs = work['exit_abs'].values
    s_idx_arr = work['_sess_idx'].values

    # Per-pool history of resolved losses: list of (exit_abs, sess_idx, mfe_R, is_stop, dt_sec)
    pool_losses = defaultdict(list)

    # Process in batches of identical exit_abs so ties at exact same exit_abs do not leak into each other
    i = 0
    while i < n:
        cur_exit = exit_abs[i]
        j = i + 1
        while j < n and exit_abs[j] == cur_exit:
            j += 1

        # Classify all LOSS rows in [i, j) using strictly prior (< cur_exit) history
        for k in range(i, j):
            if base_cls[k] != 'LOSS':
                continue
            pool = pools[k]
            cur_s = s_idx_arr[k]
            min_s = cur_s - trail_sessions
            hist = [h for h in pool_losses[pool] if h[1] >= min_s]
            if len(hist) < min_prior_losses:
                cls_ro2d[k] = 'FAIR-FIGHT'
                cls_ro1d[k] = 'FAIR-FIGHT'
                continue

            loss_mfes = np.array([h[2] for h in hist if np.isfinite(h[2])], dtype=float)
            stop_dts = np.array([h[4] for h in hist if h[3] and np.isfinite(h[4])], dtype=float)

            p50_mfe = float(np.percentile(loss_mfes, 50)) if len(loss_mfes) >= min_prior_losses else np.nan
            p33_mfe = float(np.percentile(loss_mfes, 33)) if len(loss_mfes) >= min_prior_losses else np.nan
            p33_dt = float(np.percentile(stop_dts, 33)) if len(stop_dts) >= 1 else np.nan

            m_k = mfe_r[k]
            d_k = dt_sec[k]

            is_ro2d = bool(
                np.isfinite(m_k) and np.isfinite(p50_mfe) and (m_k < p50_mfe)
                and np.isfinite(d_k) and np.isfinite(p33_dt) and (d_k <= p33_dt)
            )
            is_ro1d = bool(np.isfinite(m_k) and np.isfinite(p33_mfe) and (m_k < p33_mfe))

            cls_ro2d[k] = 'RUN_OVER' if is_ro2d else 'FAIR-FIGHT'
            cls_ro1d[k] = 'RUN_OVER' if is_ro1d else 'FAIR-FIGHT'

        # Now append LOSS rows from [i, j) into pool_losses
        for k in range(i, j):
            if base_cls[k] == 'LOSS':
                pool_losses[pools[k]].append((
                    exit_abs[k],
                    int(s_idx_arr[k]),
                    float(mfe_r[k]),
                    bool(outcomes[k] == 'STOP_HIT'),
                    float(dt_sec[k]),
                ))
        i = j

    work['sig_class_2d'] = cls_ro2d
    work['sig_class_1d'] = cls_ro1d
    work = work.sort_values('_orig_pos', kind='mergesort').drop(columns=['_orig_pos', '_sess_idx']).reset_index(drop=True)
    return work


def simulate_unit_session_arms(df, unit_session_col, sig_class_col='sig_class_2d'):
    """Simulate all 5 arms causally per unit-session.

    Causality:
    - Fires are evaluated in entry order (fired_ts, id).
    - A resolved non-NEUTRAL signal enters the unit-session's state only for fires i with exit_abs < fired_ts_i,
      ordered by (exit_abs, id).
    - Blocked fires score $0 and do NOT enter the resolved pool (they were never taken).
    - Already-open trades are never exited early.
    """
    n = len(df)
    if n == 0:
        out = df.copy()
        for arm in ARMS_ORDER:
            out[f'blocked_{arm}'] = pd.Series(dtype=bool)
            out[f'dollars_{arm}'] = pd.Series(dtype=float)
        return out

    work = df.sort_values(['eff_session_date', 'fired_ts', 'id'], kind='mergesort').reset_index(drop=True)
    raw_y = work['y'].values.astype(float)
    fired_ts = work['fired_ts'].values
    exit_abs = work['exit_abs'].values
    ids = work['id'].values
    sig_cls = work[sig_class_col].values
    us_keys = work[unit_session_col].astype(str).values

    # Store per-arm blocked masks
    blocked = {arm: np.zeros(n, dtype=bool) for arm in ARMS_ORDER}

    # Group indices by unit-session key
    groups = defaultdict(list)
    for idx, k in enumerate(us_keys):
        groups[k].append(idx)

    for us_key, idxs in groups.items():
        # Simulate each arm independently on this unit-session so blocked trades don't enter resolved state
        for arm in ARMS_ORDER:
            if arm == 'ALWAYS_ON':
                continue
            # Pending open trades for this arm: list of (exit_abs, id, sig_class)
            pending = []
            resolved = []  # ordered by (exit_abs, id)

            for idx in idxs:
                t_f = fired_ts[idx]
                # Advance resolved state with all open trades whose exit_abs < t_f
                still_open = []
                newly_resolved = []
                for item in pending:
                    if item[0] < t_f:
                        newly_resolved.append(item)
                    else:
                        still_open.append(item)
                pending = still_open
                if newly_resolved:
                    newly_resolved.sort(key=lambda x: (x[0], x[1]))
                    for _, _, sc in newly_resolved:
                        if sc != 'NEUTRAL':
                            resolved.append(sc)

                first_two = resolved[:2]
                n_losses_all = sum(1 for sc in resolved if sc in ('FAIR-FIGHT', 'RUN_OVER'))
                has_ro_ft = any(sc == 'RUN_OVER' for sc in first_two)
                has_ff_ft = any(sc == 'FAIR-FIGHT' for sc in first_two)

                is_blk = False
                if arm == 'BASE_2LOSS':
                    is_blk = n_losses_all >= 2
                elif arm == 'RO1_ONLY':
                    is_blk = has_ro_ft
                elif arm == 'BASE_PLUS_RO1':
                    is_blk = (n_losses_all >= 2) or has_ro_ft
                elif arm == 'BASE_PLUS_FF1':
                    is_blk = (n_losses_all >= 2) or has_ff_ft

                blocked[arm][idx] = is_blk
                if not is_blk:
                    pending.append((exit_abs[idx], ids[idx], sig_cls[idx]))

    for arm in ARMS_ORDER:
        work[f'blocked_{arm}'] = blocked[arm]
        work[f'dollars_{arm}'] = np.where(blocked[arm], 0.0, raw_y)

    return work


def compute_descriptive_table(df, unit_session_col, sig_class_col='sig_class_2d'):
    """Strictly non-overlapping remaining-day $/signal after 1st resolved signal and after 2nd resolved signal."""
    work = df.sort_values(['eff_session_date', 'fired_ts', 'id'], kind='mergesort').reset_index(drop=True)
    fired_ts = work['fired_ts'].values
    exit_abs = work['exit_abs'].values
    ids = work['id'].values
    sig_cls = work[sig_class_col].values
    raw_y = work['y'].values.astype(float)
    us_keys = work[unit_session_col].astype(str).values

    groups = defaultdict(list)
    for idx, k in enumerate(us_keys):
        groups[k].append(idx)

    after_1st = defaultdict(list)
    after_2nd = defaultdict(list)
    after_2nd_two_losses = []

    for _, idxs in groups.items():
        # Non-NEUTRAL signals in this unit-session ordered by resolution (exit_abs, id)
        resolved_seq = []
        for idx in idxs:
            if sig_cls[idx] != 'NEUTRAL':
                resolved_seq.append((exit_abs[idx], ids[idx], sig_cls[idx]))
        resolved_seq.sort(key=lambda x: (x[0], x[1]))

        if len(resolved_seq) == 0:
            continue
        t1 = resolved_seq[0][0]
        c1 = resolved_seq[0][2]
        t2 = resolved_seq[1][0] if len(resolved_seq) >= 2 else None
        c2 = resolved_seq[1][2] if len(resolved_seq) >= 2 else None

        for idx in idxs:
            tf = fired_ts[idx]
            if tf > t1 and (t2 is None or tf <= t2):
                after_1st[c1].append(raw_y[idx])
            elif t2 is not None and tf > t2:
                if c1 == 'WORKED' and c2 == 'WORKED':
                    after_2nd['BOTH_WORKED'].append(raw_y[idx])
                elif 'RUN_OVER' in (c1, c2):
                    after_2nd['ANY_RUN_OVER'].append(raw_y[idx])
                elif c1 != c2 and 'RUN_OVER' not in (c1, c2):
                    after_2nd['MIXED_NO_RO'].append(raw_y[idx])
                else:
                    after_2nd['TWO_FF_LOSSES'].append(raw_y[idx])
                if c1 in ('FAIR-FIGHT', 'RUN_OVER') and c2 in ('FAIR-FIGHT', 'RUN_OVER'):
                    after_2nd_two_losses.append(raw_y[idx])

    def _stats(vals):
        n = len(vals)
        if n == 0:
            return {'n': 0, 'net_dollars': 0.0, 'dollars_per_sig': None}
        arr = np.asarray(vals, dtype=float)
        return {
            'n': int(n),
            'net_dollars': round(float(arr.sum()), 2),
            'dollars_per_sig': round(float(arr.mean()), 2),
        }

    return {
        'after_1st_resolved_only_before_2nd': {
            k: _stats(after_1st[k]) for k in ('WORKED', 'FAIR-FIGHT', 'RUN_OVER')
        },
        'after_2nd_resolved': {
            'BOTH_WORKED': _stats(after_2nd['BOTH_WORKED']),
            'MIXED_NO_RO': _stats(after_2nd['MIXED_NO_RO']),
            'TWO_FF_LOSSES': _stats(after_2nd['TWO_FF_LOSSES']),
            'ANY_RUN_OVER': _stats(after_2nd['ANY_RUN_OVER']),
            'TWO_LOSSES_ALL': _stats(after_2nd_two_losses),
        },
    }


def _placebo_full_and_delta(df, all_sessions, n_draws=N_PLACEBO_DRAWS, seed=42):
    """Run 1,000 draws for both Full-arm matched random-skip and Incremental delta random-skip."""
    sess_col = df['eff_session_date'].astype(str).values
    raw_d = df['y'].values.astype(float)
    blk_base = df['blocked_BASE_2LOSS'].values.astype(bool)
    blk_ro1 = df['blocked_BASE_PLUS_RO1'].values.astype(bool)

    sess_to_idx = {s: i for i, s in enumerate(all_sessions)}
    n_sess = len(all_sessions)

    full_groups = []
    delta_groups = []
    for s in all_sessions:
        idxs = np.where(sess_col == s)[0]
        if len(idxs) == 0:
            continue
        s_i = sess_to_idx[s]
        k_full = int(blk_ro1[idxs].sum())
        full_groups.append((s_i, raw_d[idxs], k_full))

        rem_idxs = idxs[~blk_base[idxs]]
        k_extra = int((blk_ro1[idxs] & (~blk_base[idxs])).sum())
        delta_groups.append((s_i, raw_d[rem_idxs], k_extra))

    rng = np.random.default_rng(seed)

    def _sim_draws(groups):
        mat = np.zeros((n_draws, n_sess), dtype=float)
        for s_i, d_vals, k_blk in groups:
            m = len(d_vals)
            tot = float(d_vals.sum())
            if k_blk <= 0 or m == 0:
                mat[:, s_i] = tot
            elif k_blk >= m:
                mat[:, s_i] = 0.0
            else:
                rk = rng.random((n_draws, m))
                drop_idx = np.argpartition(rk, k_blk, axis=1)[:, :k_blk]
                mat[:, s_i] = tot - d_vals[drop_idx].sum(axis=1)
        return mat.sum(axis=1)

    full_nets = _sim_draws(full_groups)
    delta_nets = _sim_draws(delta_groups)

    arm_net = float(df['dollars_BASE_PLUS_RO1'].sum())
    full_pct = round(float((full_nets < arm_net).mean() * 100.0), 1)
    delta_pct = round(float((delta_nets < arm_net).mean() * 100.0), 1)
    # One-sided permutation p-value (fraction of draws >= arm_net, with +1 continuity)
    delta_perm_p = round(float(((delta_nets >= arm_net).sum() + 1) / (n_draws + 1)), 4)

    return {
        'full_placebo_pct': full_pct,
        'full_placebo_p90': round(float(np.percentile(full_nets, 90)), 2),
        'delta_placebo_pct': delta_pct,
        'delta_placebo_p90': round(float(np.percentile(delta_nets, 90)), 2),
        'delta_perm_p': delta_perm_p,
    }


def _bootstrap_delta_p(arm_daily, base_daily, n_draws=N_BOOT_DRAWS, seed=17):
    """Day-block bootstrap one-sided p-value for H1: mean(arm_daily - base_daily) > 0."""
    aligned = pd.DataFrame({'arm': arm_daily, 'base': base_daily}).fillna(0.0)
    deltas = (aligned['arm'] - aligned['base']).values.astype(float)
    n_days = len(deltas)
    if n_days == 0 or np.all(deltas == 0):
        return 1.0
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n_days, size=(n_draws, n_days))
    boot_sums = deltas[idx].sum(axis=1)
    return round(float(((boot_sums <= 0).sum() + 1) / (n_draws + 1)), 4)


def evaluate_unit(unit_name, sim_df, all_sessions, unit_session_col, sig_class_col='sig_class_2d'):
    """Evaluate all 5 arms, halves, placebos, and preliminary bucket (pre-Holm) for one unit."""
    h1_sessions = [s for s in all_sessions if s <= H1_END]
    h2_sessions = [s for s in all_sessions if s >= H2_START]

    a0_daily = sim_df.groupby(sim_df['eff_session_date'].astype(str))['dollars_ALWAYS_ON'].sum().reindex(all_sessions, fill_value=0.0)
    b2_daily = sim_df.groupby(sim_df['eff_session_date'].astype(str))['dollars_BASE_2LOSS'].sum().reindex(all_sessions, fill_value=0.0)
    a0_stats = ib._equity_stats(a0_daily)
    b2_stats = ib._equity_stats(b2_daily)

    arms_out = {}
    for arm in ARMS_ORDER:
        col_d = f'dollars_{arm}'
        col_b = f'blocked_{arm}'
        arm_daily = sim_df.groupby(sim_df['eff_session_date'].astype(str))[col_d].sum().reindex(all_sessions, fill_value=0.0)
        st = ib._equity_stats(arm_daily)
        h1_net = round(float(arm_daily.loc[h1_sessions].sum()), 2)
        h2_net = round(float(arm_daily.loc[h2_sessions].sum()), 2)
        a0_h1 = float(a0_daily.loc[h1_sessions].sum())
        a0_h2 = float(a0_daily.loc[h2_sessions].sum())
        b2_h1 = float(b2_daily.loc[h1_sessions].sum())
        b2_h2 = float(b2_daily.loc[h2_sessions].sum())
        dd_red_vs_b2 = round((b2_stats['max_drawdown'] - st['max_drawdown']) / b2_stats['max_drawdown'] * 100.0, 1) if b2_stats['max_drawdown'] > 0 else 0.0

        arms_out[arm] = {
            'net_dollars': st['net_dollars'],
            'max_drawdown': st['max_drawdown'],
            'n_fires': int(len(sim_df)),
            'n_blocked': int(sim_df[col_b].sum()),
            'delta_vs_always_on': round(st['net_dollars'] - a0_stats['net_dollars'], 2),
            'delta_vs_base_2loss': round(st['net_dollars'] - b2_stats['net_dollars'], 2),
            'halves_vs_a0': [round(h1_net - a0_h1, 2), round(h2_net - a0_h2, 2)],
            'halves_vs_base': [round(h1_net - b2_h1, 2), round(h2_net - b2_h2, 2)],
            'dd_red_vs_base_pct': dd_red_vs_b2,
        }

    placebo = _placebo_full_and_delta(sim_df, all_sessions)
    ro1_daily = sim_df.groupby(sim_df['eff_session_date'].astype(str))['dollars_BASE_PLUS_RO1'].sum().reindex(all_sessions, fill_value=0.0)
    boot_p = _bootstrap_delta_p(ro1_daily, b2_daily)

    # Count triggered RUN_OVER unit-sessions in H1 and H2
    ro_us = sim_df[sim_df[sig_class_col] == 'RUN_OVER']
    # Only count RUN_OVER signals that occurred in first_two (i.e. actually could trigger)
    ro_extra_blk = sim_df[sim_df['blocked_BASE_PLUS_RO1'] & (~sim_df['blocked_BASE_2LOSS'])]
    ro_sess_h1 = int(ro_extra_blk[ro_extra_blk['eff_session_date'].astype(str) <= H1_END][unit_session_col].nunique())
    ro_sess_h2 = int(ro_extra_blk[ro_extra_blk['eff_session_date'].astype(str) >= H2_START][unit_session_col].nunique())

    desc = compute_descriptive_table(sim_df, unit_session_col, sig_class_col=sig_class_col)

    ro1_arm = arms_out['BASE_PLUS_RO1']
    ff1_arm = arms_out['BASE_PLUS_FF1']
    cond_inc = (
        (ro1_arm['delta_vs_base_2loss'] > 0)
        or (
            b2_stats['net_dollars'] > 0
            and ro1_arm['net_dollars'] >= 0.90 * b2_stats['net_dollars']
            and ro1_arm['dd_red_vs_base_pct'] >= 15.0
        )
    ) and (placebo['delta_placebo_pct'] >= 90.0)
    cond_halves = (
        ro1_arm['halves_vs_a0'][0] > 0 and ro1_arm['halves_vs_a0'][1] > 0
        and ro1_arm['halves_vs_base'][0] > 0 and ro1_arm['halves_vs_base'][1] > 0
    )
    cond_vs_ff1 = ro1_arm['net_dollars'] > ff1_arm['net_dollars']

    return {
        'unit': unit_name,
        'n_fires': int(len(sim_df)),
        'n_unit_sessions': int(sim_df[unit_session_col].nunique()),
        'ro_triggered_unit_sessions_h1': ro_sess_h1,
        'ro_triggered_unit_sessions_h2': ro_sess_h2,
        'descriptive': desc,
        'arms': arms_out,
        'placebo': placebo,
        'boot_p_vs_base': boot_p,
        'pre_holm_pass': bool(cond_inc and cond_halves and cond_vs_ff1),
        'checks': {
            'beats_base_and_delta_p90': bool(cond_inc),
            'halves_agree_positive': bool(cond_halves),
            'beats_ff1_placebo': bool(cond_vs_ff1),
        },
    }


def apply_holm_bonferroni(unit_results, alpha=0.05):
    """Apply Holm-Bonferroni correction across the m counted units using boot_p_vs_base."""
    m = len(unit_results)
    indexed = sorted(enumerate(unit_results), key=lambda x: x[1]['boot_p_vs_base'])
    all_pass_so_far = True
    for rank, (orig_i, res) in enumerate(indexed):
        thresh = alpha / (m - rank)
        holm_sig = all_pass_so_far and (res['boot_p_vs_base'] <= thresh)
        if not holm_sig:
            all_pass_so_far = False
        res['holm_rank'] = rank + 1
        res['holm_threshold'] = round(thresh, 5)
        res['holm_pass'] = bool(holm_sig)

        if res['ro_triggered_unit_sessions_h1'] < 20 or res['ro_triggered_unit_sessions_h2'] < 20:
            # Check if unpowered on triggered RO sessions, unless it already clearly failed
            # Per spec: "< 20 triggered RUN OVER sessions in either half" -> CAN'T TELL YET
            if res['pre_holm_pass'] and res['holm_pass']:
                res['bucket'] = "CAN'T TELL YET"
            else:
                # Note: spec says "Inconclusive (CAN'T TELL YET): Unpowered units or < 20 triggered RUN OVER sessions in either half"
                res['bucket'] = "CAN'T TELL YET"
                res['inconclusive_reason'] = (
                    f"ro_triggered_unit_sessions H1={res['ro_triggered_unit_sessions_h1']}, "
                    f"H2={res['ro_triggered_unit_sessions_h2']} (<20)"
                )
        elif res['pre_holm_pass'] and res['holm_pass']:
            res['bucket'] = 'WORKS'
        else:
            res['bucket'] = "DOESN'T WORK (ENOUGH DATA)"


def compute_track_b_power(df):
    """Compute pre-filter power metrics (rem_after_2, H1, H2, sessions_ge3 in H1/H2) per Track B unit."""
    power = {}
    for unit_name, g in df.groupby('unit', sort=True):
        rem_total = 0
        rem_h1 = 0
        rem_h2 = 0
        sess_ge3_h1 = 0
        sess_ge3_h2 = 0
        for sd, sg in g.groupby(g['eff_session_date'].astype(str), sort=True):
            non_neut = sg[sg['base_class'] != 'NEUTRAL'].sort_values(['exit_abs', 'id'])
            if len(non_neut) >= 3:
                if sd <= H1_END:
                    sess_ge3_h1 += 1
                elif sd >= H2_START:
                    sess_ge3_h2 += 1
            if len(non_neut) >= 2:
                t2 = non_neut['exit_abs'].iloc[1]
                n_rem = int((sg['fired_ts'] > t2).sum())
                rem_total += n_rem
                if sd <= H1_END:
                    rem_h1 += n_rem
                elif sd >= H2_START:
                    rem_h2 += n_rem

        powered = (
            rem_total >= 60
            and rem_h1 >= 20
            and rem_h2 >= 20
            and sess_ge3_h1 >= 10
            and sess_ge3_h2 >= 10
        )
        power[unit_name] = {
            'n_fires': int(len(g)),
            'rem_after_2': rem_total,
            'rem_after_2_h1': rem_h1,
            'rem_after_2_h2': rem_h2,
            'sessions_ge3_h1': sess_ge3_h1,
            'sessions_ge3_h2': sess_ge3_h2,
            'powered': bool(powered),
        }
    return power


def main():
    d = load_enriched_fires()
    d = classify_signals_causally(d)
    all_sessions = sorted(d['eff_session_date'].astype(str).unique().tolist())

    # Track A (Per-Level, Primary for LEVEL): RTH and GLX
    lvl = d[d['kind'].astype(str) == 'LEVEL'].copy()
    lvl['unit_session_a'] = lvl['level_unit_key'].astype(str) + '|' + lvl['eff_session_date'].astype(str) + '|' + lvl['sess'].astype(str)

    track_a_results = []
    track_a_ro1d = []
    for sess_name in ('RTH', 'GLX'):
        sub = lvl[lvl['sess'] == sess_name].copy()
        sess_list = sorted(sub['eff_session_date'].astype(str).unique().tolist())
        sim_2d = simulate_unit_session_arms(sub, 'unit_session_a', sig_class_col='sig_class_2d')
        track_a_results.append(evaluate_unit(f'TRACK_A_LEVEL|{sess_name}', sim_2d, sess_list, 'unit_session_a', sig_class_col='sig_class_2d'))

        sim_1d = simulate_unit_session_arms(sub, 'unit_session_a', sig_class_col='sig_class_1d')
        track_a_ro1d.append(evaluate_unit(f'TRACK_A_LEVEL|{sess_name}|RO_1D', sim_1d, sess_list, 'unit_session_a', sig_class_col='sig_class_1d'))

    # Track B (Family-Session, J82 Units): only LEVEL units can enter the m=6 counted tests;
    # MARKET_MECHANICS and STRUCTURE are recorded as CAN'T TELL YET without spending hypothesis tests.
    power_map = compute_track_b_power(d)
    d['unit_session_b'] = d['switching_family'].astype(str) + '|' + d['eff_session_date'].astype(str) + '|' + d['sess'].astype(str)

    powered_units = sorted([u for u, p in power_map.items() if p['powered'] and u.startswith('LEVEL|')])
    unpowered_units = sorted([u for u in power_map.keys() if u not in powered_units])

    track_b_results = []
    track_b_ro1d = []
    for u_name in powered_units:
        sub = d[d['unit'] == u_name].copy()
        sess_list = sorted(sub['eff_session_date'].astype(str).unique().tolist())
        sim_2d = simulate_unit_session_arms(sub, 'unit_session_b', sig_class_col='sig_class_2d')
        track_b_results.append(evaluate_unit(u_name, sim_2d, sess_list, 'unit_session_b', sig_class_col='sig_class_2d'))

        sim_1d = simulate_unit_session_arms(sub, 'unit_session_b', sig_class_col='sig_class_1d')
        track_b_ro1d.append(evaluate_unit(f'{u_name}|RO_1D', sim_1d, sess_list, 'unit_session_b', sig_class_col='sig_class_1d'))

    # Holm-Bonferroni across the m = 6 counted tests (2 Track A + 4 Track B)
    counted = track_a_results + track_b_results
    apply_holm_bonferroni(counted, alpha=0.05)

    # Diagnostic non-counted sub-split: VALUE_FADE SAME_DAY_FORMING vs PRIOR_DAY_OR_DEVELOPING in RTH
    vf_rth = d[d['unit'] == 'LEVEL|VALUE_FADE|RTH'].copy()
    subsplit_results = []
    for form_name in ('SAME_DAY_FORMING', 'PRIOR_DAY_OR_DEVELOPING'):
        sub = vf_rth[vf_rth['formation'] == form_name].copy()
        if len(sub) == 0:
            continue
        sess_list = sorted(sub['eff_session_date'].astype(str).unique().tolist())
        sim_2d = simulate_unit_session_arms(sub, 'unit_session_b', sig_class_col='sig_class_2d')
        subsplit_results.append(evaluate_unit(f'LEVEL|VALUE_FADE|{form_name}|RTH', sim_2d, sess_list, 'unit_session_b', sig_class_col='sig_class_2d'))

    unpowered_records = [
        {
            'unit': u,
            'bucket': "CAN'T TELL YET",
            'reason': 'unpowered_pre_filter',
            **power_map[u],
        }
        for u in unpowered_units
    ]

    out_dir = os.path.join(ROOT, 'reports')
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, 'first_two_tell_explore_2026-11-25.json')
    payload = {
        'prereg': 'docs/FIRST_TWO_TELL_PREREG_DRAFT_20261125.md',
        'family': 'first_two_tell_20261125',
        'kind': 'EXPLORE',
        'window': f'{WINDOW_START}..{WINDOW_END}',
        'h1_end': H1_END,
        'h2_start': H2_START,
        'n_clean_fires': int(len(d)),
        'n_sessions': int(len(all_sessions)),
        'classification_counts_2d': d['sig_class_2d'].value_counts().to_dict(),
        'classification_counts_1d': d['sig_class_1d'].value_counts().to_dict(),
        'm_counted_tests': len(counted),
        'counted_units': counted,
        'ro_1d_sensitivity': track_a_ro1d + track_b_ro1d,
        'value_fade_rth_subsplit': subsplit_results,
        'unpowered_units': unpowered_records,
    }
    with open(out_path, 'w') as f:
        json.dump(payload, f, indent=2)

    print(f'Wrote {out_path} ({len(d)} clean fires, {len(all_sessions)} sessions, m={len(counted)} counted units)')
    for r in counted:
        b2 = r['arms']['BASE_2LOSS']
        ro = r['arms']['BASE_PLUS_RO1']
        ff = r['arms']['BASE_PLUS_FF1']
        p = r['placebo']
        print(
            f"[{r['bucket']:25s}] {r['unit']:28s} B2=${b2['net_dollars']:8.0f} RO1=${ro['net_dollars']:8.0f} "
            f"dB2=${ro['delta_vs_base_2loss']:+6.0f} dA0=${ro['delta_vs_always_on']:+7.0f} "
            f"FF1=${ff['net_dollars']:8.0f} pct=(full={p['full_placebo_pct']}, delta={p['delta_placebo_pct']}) "
            f"boot_p={r['boot_p_vs_base']} holm={r['holm_pass']} ro_us=({r['ro_triggered_unit_sessions_h1']},{r['ro_triggered_unit_sessions_h2']})"
        )


if __name__ == '__main__':
    main()
