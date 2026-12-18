#!/usr/bin/env python3
"""J108: Setup Priority, Same-Touch Conflicts, One-Position Blocking & Causal Situation Scorecard.

Prereg: docs/SETUP_PRIORITY_CONFLICTS_PREREG_20261126.md
Family: setup_priority_20261126 (Look 558, Register row 191)
Scope: Offline history-only explore study on 2026-07-09..2026-11-25 (fire_sim dollars_LIVE,
       1 MNQ, $2/pt, $2 RT commission). Sealed 2025-05-17..2026-06-14 and blind forward
       streams (12 SIM_FORWARD_TEST + ODTE_ORB_*) are strictly masked/excluded.

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/setup_priority_conflicts.py
"""
import argparse
import datetime as dt
import json
import math
import os
import re
import sys
from collections import defaultdict

import numpy as np
import pandas as pd
import psycopg2
from scipy.optimize import minimize

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MAIN_ROOT = '/home/mmoniz/trading-journal'

for _p in (HERE, os.path.join(ROOT, 'scripts', 'msm')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import engine_b_ml as EB  # noqa: E402
import intraday_brakes as ib  # noqa: E402
import leaderboard as LB  # noqa: E402
import sigma_time_engine as STE  # noqa: E402
import switch_day_replay as SD  # noqa: E402
import tournament as T  # noqa: E402

WINDOW_START = '2026-07-09'
WINDOW_END = '2026-11-25'
H1_END = '2026-10-10'
H2_START = '2026-10-13'
MIN_CELL_N = 20
N_BOOT = 2000
N_PLACEBO_SEEDS = 200
BASE_SEED = 20261126
Z80 = 1.2815515655446004
Z95 = 1.959963984540054
COMMISSION_RT = 2.0
DOLLARS_PER_PT = 2.0
PROP_TRAILING_DD_USD = 2000.0
PROP_TARGET_USD = 3000.0

CODE_AUDIT_PRIMARY_RULE = (
    "RTH level fades (server/routes/acd.js nearLevels): candidates within 15pt of price on the "
    "correct side are sorted by directionalEv() descending, which prefers real ACTIVE/SHADOW "
    "SETUP_STATUS EV (liveStats._setupStats[candType].realEv) when realN >= 20, falling back to "
    "UNIFIED_BACKTEST EV (liveStats[base][dir].ev) or cand.ev when THIN_N (realN < 20). The "
    "highest-EV eligible, unsuppressed, non-cooldown candidate is selected as winner (is_cluster_primary=true); "
    "remaining nearLevels candidates without a refire cooldown or _TRAIL conflict are inserted as "
    "CLUSTER_SIBLING_TOUCH_CREDIT SHADOW rows (anchored at cand.level, is_cluster_primary=false) sharing "
    "cluster_touch_id. If an anchor already fired, suppressed near-level candidates land as "
    "CLUSTER_ALREADY_FIRED SHADOW rows. In Globex (acd.js:696-722), candidates are NOT EV-sorted: they "
    "iterate in fixed array order (PD fades -> wider-window levels -> VWAP fade/magnet -> sweep reversals), "
    "and the first row to insert claims is_cluster_primary=true via claimClusterRole() while subsequent "
    "co-located inserts get is_cluster_primary=false under the shared cluster_touch_id."
)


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


def _pg_connect():
    e = EB.load_env()
    return psycopg2.connect(
        host=e.get('DB_HOST', 'localhost'),
        port=int(e.get('DB_PORT', 5432)),
        dbname=e['DB_NAME'],
        user=e['DB_USER'],
        password=e['DB_PASSWORD'],
    )


def load_all_clean_fires(window_start=WINDOW_START, window_end=WINDOW_END):
    """Load clean simulable fires (BOTH primary & non-primary) with blind masking and geometry."""
    sp = SD.resolve_data_path('scratch/fire_sim/fire_sim_outcomes.parquet')
    fp = SD.resolve_data_path('scratch/fire_sim/fires.parquet')
    out_df = pd.read_parquet(sp)
    fires_cols = ['id', 'entry_zone_low', 'entry_zone_high', 'stop_level', 't1_level', 'price_at_detection', 'sim_exit_model']
    fires_df = pd.read_parquet(fp, columns=fires_cols)
    for col in ('entry_zone_low', 'entry_zone_high', 'stop_level', 't1_level', 'price_at_detection'):
        if col not in out_df.columns:
            out_df = out_df.merge(fires_df[['id', col]], on='id', how='left')
    if 'sim_exit_model' not in out_df.columns:
        out_df = out_df.merge(fires_df[['id', 'sim_exit_model']], on='id', how='left')
    out_df['sim_exit_model'] = out_df['sim_exit_model'].fillna('STOP_TARGET_EXPIRY').astype(str)

    EB.assert_no_sealed_dates(out_df['session_date'], label='fire_sim_outcomes session_date')
    EB.assert_no_sealed_dates(out_df['trade_date'], label='fire_sim_outcomes trade_date')

    out_df['eff_session_date'] = [
        ib.effective_session_date(fa, fallback=sd)
        for fa, sd in zip(out_df['fired_at'], out_df['session_date'])
    ]
    out_df = out_df[
        (out_df['eff_session_date'].astype(str) >= window_start)
        & (out_df['eff_session_date'].astype(str) <= window_end)
    ].copy()
    EB.assert_no_sealed_dates(out_df['eff_session_date'], label='eff_session_date')

    lag_ok = out_df['create_lag_min'].isna() | (out_df['create_lag_min'] <= 5.0)
    clean_base = out_df[
        out_df['origin_status'].isin(['ACTIVE', 'SHADOW'])
        & (out_df['pass_real'] == True)
        & lag_ok
        & (out_df['valid_geometry'] == True)
        & ~LB.is_cv051_flood(out_df)
    ].copy()

    blind_mask = T.compute_blind_mask(clean_base)
    n_blind = int(blind_mask.sum())
    unmasked = clean_base[~blind_mask].copy()
    is_sim = unmasked['sim_exit_model'].isin(LB.SIMULABLE_MODELS)
    n_nonsim = int((~is_sim).sum())
    df = unmasked[is_sim].copy()

    cls_map = LB.load_setup_classification(df['setup_type'].unique())
    df['kind'] = df['setup_type'].astype(str).map(lambda s: (cls_map.get(s) or {}).get('kind', 'OTHER'))
    df['mm_family'] = df['setup_type'].astype(str).map(lambda s: (cls_map.get(s) or {}).get('mm_family'))
    is_mm = (df['kind'].astype(str) == 'MARKET_MECHANICS') & df['mm_family'].notna() & (df['mm_family'].astype(str) != '')
    df['switching_family'] = np.where(
        is_mm,
        df['mm_family'].astype(str),
        df['kind'].astype(str) + '|' + df['bet_class'].fillna('UNKNOWN').astype(str),
    )
    df['sess'] = np.where(df['session'].astype(str) == 'RTH', 'RTH', 'GLX')
    df['is_rth'] = df['sess'] == 'RTH'
    df['dir'] = np.where(
        df['setup_type'].astype(str).str.contains('_LONG'),
        'LONG',
        np.where(df['setup_type'].astype(str).str.contains('_SHORT'), 'SHORT', 'NA'),
    )
    df['dir_sign'] = np.where(df['dir'] == 'LONG', 1.0, np.where(df['dir'] == 'SHORT', -1.0, np.nan))
    df['unit'] = df['switching_family'] + '|' + df['sess']
    df['unit_dir'] = df['switching_family'] + '|' + df['dir'] + '|' + df['sess']
    df['style_group'] = np.where(df['bet_class'].astype(str).isin(['VALUE_FADE', 'GLOBEX_LEVEL']), 'FADE', 'CONT')

    df['fired_ts'] = pd.to_datetime(df['fired_at'], format='mixed')
    sd_dt = pd.to_datetime(df['eff_session_date'].astype(str))
    sess_start = sd_dt - pd.Timedelta(hours=6)
    filled = df['filled_LIVE'].fillna(False).astype(bool)
    t_entry = pd.to_numeric(df['t_entry_LIVE'], errors='coerce')
    t_exit = pd.to_numeric(df['t_exit_LIVE'], errors='coerce')
    df['entry_abs'] = pd.to_datetime(np.where(filled & t_entry.notna(), sess_start + pd.to_timedelta(t_entry.fillna(0.0), unit='s'), df['fired_ts']))
    df['exit_abs'] = pd.to_datetime(np.where(filled & t_exit.notna(), sess_start + pd.to_timedelta(t_exit.fillna(0.0), unit='s'), df['fired_ts']))
    df['hold_min'] = np.where(
        filled & t_entry.notna() & t_exit.notna(),
        np.maximum(0.0, (df['exit_abs'] - df['entry_abs']).dt.total_seconds().values / 60.0),
        0.0,
    )
    df['slot_hold_min'] = np.where(
        filled & t_exit.notna(),
        np.maximum(0.0, (df['exit_abs'] - df['fired_ts']).dt.total_seconds().values / 60.0),
        0.0,
    )
    df['y'] = df['dollars_LIVE'].astype(float).fillna(0.0)

    entry_ref = np.where(
        df['price_at_detection'].notna(),
        df['price_at_detection'].astype(float),
        0.5 * (df['entry_zone_low'].astype(float) + df['entry_zone_high'].astype(float)),
    )
    df['entry_ref'] = entry_ref
    df['stop_pts'] = np.abs(entry_ref - df['stop_level'].astype(float))
    df['target_pts'] = np.abs(df['t1_level'].astype(float) - entry_ref)
    df['stop_dollars'] = df['stop_pts'] * DOLLARS_PER_PT
    df['target_dollars'] = df['target_pts'] * DOLLARS_PER_PT
    df['planned_rr'] = np.where(df['stop_pts'] > 0, df['target_pts'] / df['stop_pts'], np.nan)

    df = df.sort_values(['eff_session_date', 'fired_ts', 'id'], kind='mergesort').reset_index(drop=True)
    meta = {
        'total_raw_window_rows': int(len(out_df)),
        'clean_real_rows': int(len(clean_base)),
        'blind_masked_dropped': n_blind,
        'non_simulable_dropped': n_nonsim,
        'final_clean_simulable_rows': int(len(df)),
        'primary_rows': int((df['is_cluster_primary'] == True).sum()),
        'sibling_rows': int((df['is_cluster_primary'] == False).sum()),
    }
    return df, meta


def load_postgres_context(window_start=WINDOW_START, window_end=WINDOW_END):
    """Load read-only Postgres tables: cluster IDs, gated blocks, Sim1 orders, prior day_type, bars, IV."""
    conn = _pg_connect()
    try:
        as_df = pd.read_sql(
            """
            SELECT id, cluster_touch_id::text AS cluster_touch_id,
                   suppression_reason, origin_status AS db_origin_status, status AS db_status
            FROM active_setups
            WHERE trade_date BETWEEN %s AND %s
              AND origin_status IN ('ACTIVE', 'SHADOW')
            """,
            conn,
            params=(window_start, window_end),
        )
        gc_df = pd.read_sql(
            """
            SELECT id AS gate_id, trade_date::text AS trade_date, setup_type,
                   gate_name, gate_reason, evaluated_at
            FROM gated_candidates
            WHERE trade_date BETWEEN %s AND %s
              AND gate_name IN ('SHADOW_CAUSE', 'SIERRA_ENTRY_SKIP')
            ORDER BY id
            """,
            conn,
            params=(window_start, window_end),
        )
        op_df = pd.read_sql(
            """
            SELECT o.setup_id, o.status AS op_status, o.trade_account,
                   o.environment_service, o.filled_quantity, o.avg_fill_price::float AS avg_fill_price,
                   o.submitted_at, o.last_update_at
            FROM order_placements o
            JOIN active_setups a ON a.id = o.setup_id
            WHERE o.purpose = 'ENTRY'
              AND a.trade_date BETWEEN %s AND %s
            ORDER BY o.id
            """,
            conn,
            params=(window_start, window_end),
        )
        acd_df = pd.read_sql(
            """
            SELECT trade_date::text AS trade_date, day_type
            FROM acd_daily_log
            WHERE trade_date >= %s AND trade_date <= %s
            ORDER BY trade_date
            """,
            conn,
            params=(EB.BACKFILL_MIN, window_end),
        )
        iv_df = pd.read_sql(
            """
            SELECT trade_date::date AS trade_date, symbol, close::float AS close
            FROM iv_daily_history
            WHERE symbol IN ('VIX', 'VIX1D')
              AND (trade_date < %s OR trade_date >= %s)
            ORDER BY trade_date
            """,
            conn,
            params=(EB.SEALED_START, EB.BACKFILL_MIN),
        )
        iv_v2_df = pd.read_sql(
            """
            SELECT trade_date::date AS trade_date, symbol, close::float AS close
            FROM iv_daily_history
            WHERE symbol IN ('VIX', 'VIX1D')
              AND close > 0
            ORDER BY trade_date
            """,
            conn,
        )
        bars_df = pd.read_sql(
            """
            SELECT ts, high::float AS high, low::float AS low, close::float AS close,
                   num_trades::float AS num_trades
            FROM price_bars_primary
            WHERE symbol = 'NQ'
              AND ts >= %s
              AND ts <= %s
            ORDER BY ts
            """,
            conn,
            params=(EB.BACKFILL_MIN, f'{window_end} 23:59:59'),
        )
    finally:
        conn.close()

    bars_df['ts'] = pd.to_datetime(bars_df['ts'])
    iv_piv = iv_df.pivot(index='trade_date', columns='symbol', values='close').sort_index()
    iv_piv.index = pd.to_datetime(iv_piv.index)
    iv_v2_piv = iv_v2_df.pivot(index='trade_date', columns='symbol', values='close').sort_index()
    iv_v2_piv.index = pd.to_datetime(iv_v2_piv.index)
    return {
        'active_setups': as_df,
        'gated_candidates': gc_df,
        'order_placements': op_df,
        'acd_daily_log': acd_df,
        'iv': iv_piv,
        'iv_v2': iv_v2_piv,
        'bars': bars_df,
    }


def day_blocked_ci(dates, vals, n_boot=N_BOOT, seed=BASE_SEED):
    """Day-blocked bootstrap CI80, CI95, and one-sided p_boot on sums or means."""
    arr = np.asarray(vals, dtype=float)
    d_arr = np.asarray(dates, dtype=str)
    valid = np.isfinite(arr)
    arr, d_arr = arr[valid], d_arr[valid]
    if len(arr) == 0:
        return {'n': 0, 'days': 0, 'mean': None, 'sum': 0.0, 'ci80_mean': None, 'ci95_mean': None, 'ci80_sum': None, 'ci95_sum': None, 'p_boot_sum': None}
    day_sums_s = pd.Series(arr).groupby(d_arr, sort=True).sum()
    day_cnts_s = pd.Series(np.ones(len(arr))).groupby(d_arr, sort=True).sum()
    g = len(day_sums_s)
    if g < 2:
        return {
            'n': int(len(arr)), 'days': g, 'mean': round(float(arr.mean()), 2), 'sum': round(float(arr.sum()), 2),
            'ci80_mean': None, 'ci95_mean': None, 'ci80_sum': None, 'ci95_sum': None, 'p_boot_sum': None,
        }
    sums = day_sums_s.values.astype(float)
    cnts = day_cnts_s.values.astype(float)
    rng = np.random.default_rng(int(seed))
    idx = rng.integers(0, g, size=(n_boot, g))
    boot_sums = sums[idx].sum(axis=1)
    boot_means = boot_sums / np.maximum(cnts[idx].sum(axis=1), 1.0)
    return {
        'n': int(len(arr)),
        'days': int(g),
        'mean': round(float(arr.mean()), 2),
        'sum': round(float(arr.sum()), 2),
        'ci80_mean': [round(float(x), 2) for x in np.quantile(boot_means, [0.10, 0.90])],
        'ci95_mean': [round(float(x), 2) for x in np.quantile(boot_means, [0.025, 0.975])],
        'ci80_sum': [round(float(x), 2) for x in np.quantile(boot_sums, [0.10, 0.90])],
        'ci95_sum': [round(float(x), 2) for x in np.quantile(boot_sums, [0.025, 0.975])],
        'p_boot_sum': round(float((1 + np.sum(boot_sums <= 0.0)) / (n_boot + 1)), 4),
    }


def score_paired_day_deltas(dates, deltas, mask_disagreed=None, n_boot=N_BOOT, seed=BASE_SEED):
    """Score paired daily deltas with CI80/CI95, jackknife, SE, z-score, and p_boot."""
    d_arr = np.asarray(dates, dtype=str)
    v_arr = np.asarray(deltas, dtype=float)
    if mask_disagreed is not None:
        m = np.asarray(mask_disagreed, dtype=bool)
        d_arr = d_arr[m]
        v_arr = v_arr[m]
    n_dis = int(len(v_arr))
    if n_dis == 0:
        return {
            'n_disagreed': 0, 'n_disagreed_days': 0, 'delta': 0.0, 'mean_per_disagreed': None,
            'se_delta': None, 'z_score': None, 'ci80': None, 'ci95': None, 'p_boot': None,
            'jackknife_delta': None, 'best_day_date': None, 'best_day_delta': None, 'jackknife_pass': False,
        }
    day_series = pd.Series(v_arr).groupby(d_arr, sort=True).sum()
    day_vals = day_series.values.astype(float)
    g = len(day_vals)
    total = float(day_vals.sum())
    best_idx = int(np.argmax(day_vals))
    best_day_date = str(day_series.index[best_idx])
    best_day_delta = float(day_vals[best_idx])
    if g < 2:
        return {
            'n_disagreed': n_dis, 'n_disagreed_days': g, 'delta': round(total, 2),
            'mean_per_disagreed': round(total / n_dis, 2),
            'se_delta': None, 'z_score': None, 'ci80': None, 'ci95': None, 'p_boot': None,
            'jackknife_delta': None, 'best_day_date': best_day_date, 'best_day_delta': round(best_day_delta, 2),
            'jackknife_pass': False,
        }
    jk = total - best_day_delta
    se = float(math.sqrt(g * float(np.var(day_vals, ddof=1))))
    z = total / se if se > 0 else None
    rng = np.random.default_rng(int(seed))
    idx = rng.integers(0, g, size=(n_boot, g))
    boot_sums = day_vals[idx].sum(axis=1)
    return {
        'n_disagreed': n_dis,
        'n_disagreed_days': int(g),
        'delta': round(total, 2),
        'mean_per_disagreed': round(total / n_dis, 2),
        'se_delta': round(se, 2),
        'z_score': round(z, 3) if z is not None else None,
        'ci80': [round(float(x), 2) for x in np.quantile(boot_sums, [0.10, 0.90])],
        'ci95': [round(float(x), 2) for x in np.quantile(boot_sums, [0.025, 0.975])],
        'p_boot': round(float((1 + np.sum(boot_sums <= 0.0)) / (n_boot + 1)), 4),
        'jackknife_delta': round(jk, 2),
        'best_day_date': best_day_date,
        'best_day_delta': round(best_day_delta, 2),
        'jackknife_pass': bool(jk > 0.0),
    }


def _fit_bradley_terry(pairs, setup_list, l2_reg=1.0):
    """Fit L2-regularized Bradley-Terry log-strengths on (idx_a, idx_b, win_a_frac) tuples."""
    k = len(setup_list)
    if k == 0 or not pairs:
        return {}
    a_idx = np.array([p[0] for p in pairs], dtype=np.int64)
    b_idx = np.array([p[1] for p in pairs], dtype=np.int64)
    w_a = np.array([p[2] for p in pairs], dtype=float)

    def loss_and_grad(theta):
        diff = np.clip(theta[a_idx] - theta[b_idx], -20.0, 20.0)
        p = 1.0 / (1.0 + np.exp(-diff))
        nll = -np.sum(w_a * np.log(np.clip(p, 1e-12, 1.0)) + (1.0 - w_a) * np.log(np.clip(1.0 - p, 1e-12, 1.0)))
        reg = 0.5 * l2_reg * float(np.sum(theta ** 2))
        grad = l2_reg * theta
        diff_g = p - w_a
        np.add.at(grad, a_idx, diff_g)
        np.add.at(grad, b_idx, -diff_g)
        return float(nll + reg), grad

    res = minimize(loss_and_grad, np.zeros(k, dtype=float), jac=True, method='L-BFGS-B')
    return {setup_list[i]: float(res.x[i]) for i in range(k)}


# ---------------------------------------------------------------------------
# PART A: Same-Touch Cluster Conflicts
# ---------------------------------------------------------------------------

def build_cluster_table(df):
    """Filter df to multi-member cluster_touch_id groups (>= 2 clean simulable members)."""
    sub = df[df['cluster_touch_id'].notna() & (df['cluster_touch_id'].astype(str) != '')].copy()
    counts = sub.groupby('cluster_touch_id')['id'].transform('count')
    return sub[counts >= 2].copy().reset_index(drop=True)


def compute_pairwise_cluster_table(cluster_df, min_shared=MIN_CELL_N, seed=BASE_SEED):
    """Compute pairwise same-touch comparison for pairs sharing >= min_shared cluster_touch_id."""
    results = {}
    for scope_name, scope_df in [('ALL', cluster_df), ('RTH', cluster_df[cluster_df['is_rth']]), ('GLX', cluster_df[~cluster_df['is_rth']])]:
        pair_records = defaultdict(list)
        for ctid, grp in scope_df.groupby('cluster_touch_id', sort=False):
            # Collapse duplicate setup_type within same cluster if any
            if grp['setup_type'].nunique() < 2:
                continue
            by_st = grp.groupby('setup_type', sort=True).agg(
                y=('y', 'mean'),
                stop_dollars=('stop_dollars', 'mean'),
                target_dollars=('target_dollars', 'mean'),
                planned_rr=('planned_rr', 'mean'),
                eff_session_date=('eff_session_date', 'first'),
            )
            sts = list(by_st.index)
            for i in range(len(sts)):
                for j in range(i + 1, len(sts)):
                    a, b = sts[i], sts[j]
                    ra, rb = by_st.loc[a], by_st.loc[b]
                    pair_records[(a, b)].append((
                        str(ra['eff_session_date']),
                        float(ra['y']),
                        float(rb['y']),
                        float(ra['stop_dollars']) if pd.notna(ra['stop_dollars']) else np.nan,
                        float(rb['stop_dollars']) if pd.notna(rb['stop_dollars']) else np.nan,
                        float(ra['planned_rr']) if pd.notna(ra['planned_rr']) else np.nan,
                        float(rb['planned_rr']) if pd.notna(rb['planned_rr']) else np.nan,
                    ))
        rows = []
        for (a, b), recs in sorted(pair_records.items()):
            if len(recs) < min_shared:
                continue
            dates = [r[0] for r in recs]
            ya = np.array([r[1] for r in recs], dtype=float)
            yb = np.array([r[2] for r in recs], dtype=float)
            diff = ya - yb
            a_wins = int(np.sum(diff > 1e-9))
            b_wins = int(np.sum(diff < -1e-9))
            ties = int(len(recs) - a_wins - b_wins)
            ci = day_blocked_ci(dates, diff, n_boot=N_BOOT, seed=seed + len(rows))
            rows.append({
                'setup_a': a,
                'setup_b': b,
                'n_shared': int(len(recs)),
                'n_days': int(ci['days']),
                'a_wins': a_wins,
                'b_wins': b_wins,
                'ties': ties,
                'a_win_pct': round(100.0 * a_wins / len(recs), 1),
                'a_mean': round(float(ya.mean()), 2),
                'b_mean': round(float(yb.mean()), 2),
                'diff_mean_a_minus_b': round(float(diff.mean()), 2),
                'diff_median_a_minus_b': round(float(np.median(diff)), 2),
                'total_diff_a_minus_b': round(float(diff.sum()), 2),
                'ci80_diff_mean': ci['ci80_mean'],
                'ci95_diff_mean': ci['ci95_mean'],
                'p_boot_a_gt_b': ci['p_boot_sum'],
                'a_stop_dollars': round(float(np.nanmean([r[3] for r in recs])), 2),
                'b_stop_dollars': round(float(np.nanmean([r[4] for r in recs])), 2),
                'a_rr': round(float(np.nanmean([r[5] for r in recs])), 2),
                'b_rr': round(float(np.nanmean([r[6] for r in recs])), 2),
            })
        rows.sort(key=lambda r: -abs(r['total_diff_a_minus_b']))
        results[scope_name] = rows
    return results


def causal_rank_clusters(
    cluster_df,
    window_days=60,
    min_prior_n=5,
    n_placebo_seeds=N_PLACEBO_SEEDS,
    seed_base=BASE_SEED,
):
    """Run strictly causal walk-forward primary selection across multi-member clusters.

    All prior outcomes used for day d (session sess) satisfy exit_abs < decision_time(d, sess).
    Returns per-cluster decision table and method summary comparisons vs ACTUAL_PRIMARY.
    """
    if len(cluster_df) == 0:
        return pd.DataFrame(), {}

    work = cluster_df.copy()
    work['eff_d'] = work['eff_session_date'].astype(str)
    work['_exit_ns'] = pd.to_datetime(work['exit_abs']).values.astype('datetime64[ns]').astype(np.int64)

    # Group clusters cleanly
    clusters = []
    for ctid, grp in work.groupby('cluster_touch_id', sort=False):
        g = grp.sort_values(['fired_ts', 'id'], kind='mergesort').reset_index(drop=True)
        d = str(g['eff_d'].iloc[0])
        sess = str(g['sess'].iloc[0])
        is_rth = bool(g['is_rth'].iloc[0])
        prim_mask = (g['is_cluster_primary'] == True).values
        act_idx = int(np.flatnonzero(prim_mask)[0]) if prim_mask.any() else 0
        has_exact_one_primary = int(prim_mask.sum()) == 1
        clusters.append({
            'cluster_touch_id': ctid,
            'eff_d': d,
            'sess': sess,
            'is_rth': is_rth,
            'fired_ts': g['fired_ts'].iloc[0],
            'rows': g,
            'actual_idx': act_idx,
            'has_exact_one_primary': has_exact_one_primary,
        })
    clusters.sort(key=lambda c: (c['eff_d'], pd.Timestamp(c['fired_ts']), c['cluster_touch_id']))

    # Index resolved member records by (eff_d, sess) for causal history
    by_day_sess = defaultdict(list)
    for c in clusters:
        by_day_sess[(c['eff_d'], c['sess'])].append(c)

    all_day_sess = sorted(by_day_sess.keys())
    hist_setup_events = defaultdict(list)  # setup_type -> [(eff_d, exit_ns, y)]
    prior_clusters_resolved = []

    picks = []
    # Pre-sort all member observations for clean O(log N) or linear day-by-day accumulation
    # Maintain resolved clusters strictly up to dec_t(d, sess)
    pending_clusters = []

    for d, sess in all_day_sess:
        dec_t_ns = int(SD.decision_time_for_session(d, sess).to_datetime64().astype('datetime64[ns]').astype(np.int64))
        # Move any pending clusters whose ALL members exited before dec_t(d, sess) into resolved history
        still_pending = []
        newly_resolved = []
        for pc in pending_clusters:
            if pc['eff_d'] < d and int(pc['rows']['_exit_ns'].max()) < dec_t_ns:
                newly_resolved.append(pc)
            else:
                still_pending.append(pc)
        pending_clusters = still_pending

        for rc in newly_resolved:
            prior_clusters_resolved.append(rc)
            # Collapse duplicate setup_type within same touch if any
            for st, sg in rc['rows'].groupby('setup_type', sort=False):
                hist_setup_events[str(st)].append((rc['eff_d'], float(sg['y'].mean())))

        # Build causal scores for day (d, sess)
        cutoff_day = (pd.Timestamp(d) - pd.Timedelta(days=window_days)).strftime('%Y-%m-%d') if window_days else '1900-01-01'
        mean_60_scores = {}
        for st, evs in hist_setup_events.items():
            recent = [y for ev_d, y in evs if ev_d >= cutoff_day]
            if len(recent) >= min_prior_n:
                mean_60_scores[st] = float(np.mean(recent))

        # Fit Bradley-Terry on prior resolved shared touches in trailing window
        bt_pairs = []
        bt_setups = set()
        bt_raw_pairs = []
        for rc in prior_clusters_resolved:
            if rc['eff_d'] < cutoff_day:
                continue
            by_st = rc['rows'].groupby('setup_type', sort=True)['y'].mean()
            sts = list(by_st.index)
            if len(sts) < 2:
                continue
            for i in range(len(sts)):
                for j in range(i + 1, len(sts)):
                    sa, sb = str(sts[i]), str(sts[j])
                    ya, yb = float(by_st.iloc[i]), float(by_st.iloc[j])
                    w = 1.0 if ya > yb + 1e-9 else (0.0 if yb > ya + 1e-9 else 0.5)
                    bt_raw_pairs.append((sa, sb, w))
                    bt_setups.add(sa)
                    bt_setups.add(sb)
        bt_list = sorted(bt_setups)
        bt_idx = {s: i for i, s in enumerate(bt_list)}
        if bt_raw_pairs:
            bt_pairs = [(bt_idx[a], bt_idx[b], w) for a, b, w in bt_raw_pairs]
            bt_scores = _fit_bradley_terry(bt_pairs, bt_list, l2_reg=1.0)
        else:
            bt_scores = {}

        # Apply frozen scores to every cluster on (d, sess)
        for c in by_day_sess[(d, sess)]:
            g = c['rows']
            m_len = len(g)
            act_i = c['actual_idx']

            def _pick_by_score(score_fn):
                best_i = 0
                best_key = None
                for i in range(m_len):
                    r = g.iloc[i]
                    st = str(r['setup_type'])
                    rr = float(r['planned_rr']) if pd.notna(r['planned_rr']) else -1.0
                    sc = score_fn(st, r, rr)
                    key = (sc, rr, -int(r['id']))
                    if best_key is None or key > best_key:
                        best_key = key
                        best_i = i
                return best_i

            idx_mean60 = _pick_by_score(lambda st, r, rr: mean_60_scores.get(st, 0.0))
            idx_bt = _pick_by_score(lambda st, r, rr: bt_scores.get(st, 0.0))
            idx_rr = _pick_by_score(lambda st, r, rr: rr)

            picks.append({
                'cluster_touch_id': c['cluster_touch_id'],
                'eff_d': d,
                'sess': sess,
                'is_rth': c['is_rth'],
                'n_members': m_len,
                'has_exact_one_primary': c['has_exact_one_primary'],
                'actual_setup': str(g.iloc[act_i]['setup_type']),
                'actual_y': float(g.iloc[act_i]['y']),
                'actual_rr': float(g.iloc[act_i]['planned_rr']) if pd.notna(g.iloc[act_i]['planned_rr']) else np.nan,
                'mean60_setup': str(g.iloc[idx_mean60]['setup_type']),
                'mean60_y': float(g.iloc[idx_mean60]['y']),
                'bt_setup': str(g.iloc[idx_bt]['setup_type']),
                'bt_y': float(g.iloc[idx_bt]['y']),
                'rr_setup': str(g.iloc[idx_rr]['setup_type']),
                'rr_y': float(g.iloc[idx_rr]['y']),
                'member_ys': g['y'].values.astype(float).tolist(),
            })
            pending_clusters.append(c)

    picks_df = pd.DataFrame(picks)
    if len(picks_df) == 0:
        return picks_df, {}

    # 200-seed placebo picking 1 random member per cluster
    n_c = len(picks_df)
    member_lists = picks_df['member_ys'].tolist()
    placebo_totals = np.zeros(n_placebo_seeds, dtype=float)
    placebo_deltas_vs_act = np.zeros(n_placebo_seeds, dtype=float)
    act_total = float(picks_df['actual_y'].sum())
    placebo_pick_ys = np.zeros((n_placebo_seeds, n_c), dtype=float)
    for s in range(n_placebo_seeds):
        rng = np.random.default_rng(int(seed_base) + s)
        ys_s = np.array([ml[int(rng.integers(0, len(ml)))] for ml in member_lists], dtype=float)
        placebo_pick_ys[s] = ys_s
        placebo_totals[s] = float(ys_s.sum())
        placebo_deltas_vs_act[s] = placebo_totals[s] - act_total

    def _eval_arm(col_y, col_setup):
        out = {}
        for scope_name, mask in [
            ('ALL', np.ones(n_c, dtype=bool)),
            ('RTH', picks_df['is_rth'].values),
            ('GLX', ~picks_df['is_rth'].values),
            ('H1', picks_df['eff_d'].values <= H1_END),
            ('H2', picks_df['eff_d'].values >= H2_START),
        ]:
            sub = picks_df[mask]
            if len(sub) == 0:
                out[scope_name] = None
                continue
            delta_arr = sub[col_y].values - sub['actual_y'].values
            dis_mask = (sub[col_setup].values != sub['actual_setup'].values)
            sc = score_paired_day_deltas(sub['eff_d'].values, delta_arr, mask_disagreed=dis_mask, seed=seed_base)
            sc['n_clusters'] = int(len(sub))
            sc['arm_net'] = round(float(sub[col_y].sum()), 2)
            sc['actual_net'] = round(float(sub['actual_y'].sum()), 2)
            sc['arm_per_touch'] = round(float(sub[col_y].mean()), 2)
            sc['actual_per_touch'] = round(float(sub['actual_y'].mean()), 2)
            # Scope-matched placebo percentile
            p_sub_deltas = placebo_pick_ys[:, mask].sum(axis=1) - float(sub['actual_y'].sum())
            sc['placebo_median_delta'] = round(float(np.median(p_sub_deltas)), 2)
            sc['placebo_p10_delta'] = round(float(np.percentile(p_sub_deltas, 10)), 2)
            sc['placebo_p90_delta'] = round(float(np.percentile(p_sub_deltas, 90)), 2)
            sc['placebo_pct'] = round(float(np.mean(p_sub_deltas <= float(delta_arr.sum())) * 100.0), 1)
            out[scope_name] = sc
        return out

    summary = {
        'n_clusters': int(n_c),
        'n_exact_one_primary': int(picks_df['has_exact_one_primary'].sum()),
        'actual_net': round(act_total, 2),
        'placebo': {
            'seeds': int(n_placebo_seeds),
            'net_median': round(float(np.median(placebo_totals)), 2),
            'delta_vs_actual_median': round(float(np.median(placebo_deltas_vs_act)), 2),
            'delta_vs_actual_p10': round(float(np.percentile(placebo_deltas_vs_act, 10)), 2),
            'delta_vs_actual_p90': round(float(np.percentile(placebo_deltas_vs_act, 90)), 2),
        },
        'CAUSAL_MEAN_60D': _eval_arm('mean60_y', 'mean60_setup'),
        'CAUSAL_BT': _eval_arm('bt_y', 'bt_setup'),
        'HIGHEST_RR': _eval_arm('rr_y', 'rr_setup'),
    }
    return picks_df, summary


# ---------------------------------------------------------------------------
# PART B: One-Position Blocking & Occupancy Cost
# ---------------------------------------------------------------------------

def _build_bar_lookup(bars_df):
    """Pre-index 1-min NQ bars into sorted int64 ns timestamps and float64 closes/highs/lows."""
    b = bars_df.sort_values('ts', kind='mergesort').reset_index(drop=True)
    ts_ns = pd.to_datetime(b['ts']).values.astype('datetime64[ns]').astype(np.int64)
    return {
        'ts_ns': ts_ns,
        'close': b['close'].values.astype(float),
        'high': b['high'].values.astype(float),
        'low': b['low'].values.astype(float),
    }


def _bar_close_before(bar_idx, t_ns):
    """Strictly causal 1-min bar close: latest bar with bar.ts < floor_minute(t_ns) (cv-118)."""
    t_floor = (int(t_ns) // 60_000_000_000) * 60_000_000_000
    pos = int(np.searchsorted(bar_idx['ts_ns'], t_floor, side='left')) - 1
    if pos < 0:
        return None
    return float(bar_idx['close'][pos])


def analyze_empirical_blocks(all_df, pg_ctx, bar_idx):
    """Map NO_ACTIVE_SLOT_PERSIST, SIERRA_ENTRY_SKIP (opp/busy), and OPPOSITE_DIRECTION_OPEN blocks."""
    df_by_id = all_df.set_index('id', drop=False)
    gc = pg_ctx['gated_candidates'].copy()
    op = pg_ctx['order_placements'].copy()
    filled_op_ids = set(int(x) for x in op.loc[op['op_status'] == 'FILLED', 'setup_id'])

    # Active open trades pool: prefer order_placements FILLED when present, else origin_status=='ACTIVE'
    active_pool = all_df[
        (all_df['origin_status'] == 'ACTIVE') & (all_df['filled_LIVE'].fillna(False) == True)
    ].copy().sort_values(['fired_ts', 'id']).reset_index(drop=True)
    act_f_ns = pd.to_datetime(active_pool['fired_ts']).values.astype('datetime64[ns]').astype(np.int64)
    act_e_ns = pd.to_datetime(active_pool['exit_abs']).values.astype('datetime64[ns]').astype(np.int64)

    blocked_records = []
    seen_pairs = set()

    def _add_block(setup_id, reason_cat, raw_reason):
        if setup_id not in df_by_id.index:
            return
        if (setup_id, reason_cat) in seen_pairs:
            return
        seen_pairs.add((setup_id, reason_cat))
        b_row = df_by_id.loc[setup_id]
        if isinstance(b_row, pd.DataFrame):
            b_row = b_row.iloc[0]
        t_b_ns = int(pd.Timestamp(b_row['fired_ts']).to_datetime64().astype('datetime64[ns]').astype(np.int64))
        # Find open positions spanning t_b_ns
        open_mask = (act_f_ns <= t_b_ns) & (act_e_ns > t_b_ns) & (active_pool['id'].values != setup_id)
        blockers = active_pool[open_mask]
        if len(blockers) > 0:
            # Prefer filled order_placements row if available, else earliest open active row
            op_blockers = blockers[blockers['id'].isin(filled_op_ids)]
            blk = op_blockers.iloc[0] if len(op_blockers) > 0 else blockers.iloc[0]
            px_at_blk = _bar_close_before(bar_idx, t_b_ns)
            if px_at_blk is not None and pd.notna(blk['exit_LIVE']) and pd.notna(blk['dir_sign']):
                rem_pnl = (float(blk['exit_LIVE']) - px_at_blk) * float(blk['dir_sign']) * DOLLARS_PER_PT
            else:
                rem_pnl = np.nan
            blk_id = int(blk['id'])
            blk_setup = str(blk['setup_type'])
            blk_entry_ts = str(blk['fired_ts'])
            blk_total_pnl = float(blk['y'])
            blk_hold_min = float(blk['hold_min'])
        else:
            rem_pnl = np.nan
            blk_id = None
            blk_setup = None
            blk_entry_ts = None
            blk_total_pnl = np.nan
            blk_hold_min = np.nan

        blocked_records.append({
            'blocked_id': int(setup_id),
            'eff_session_date': str(b_row['eff_session_date']),
            'fired_ts': str(b_row['fired_ts']),
            'sess': str(b_row['sess']),
            'blocked_setup': str(b_row['setup_type']),
            'reason_cat': reason_cat,
            'raw_reason': str(raw_reason)[:120],
            'blocked_live_dollars': float(b_row['y']),
            'blocked_filled': bool(b_row['filled_LIVE']),
            'blocker_id': blk_id,
            'blocker_setup': blk_setup,
            'blocker_entry_ts': blk_entry_ts,
            'blocker_total_dollars': blk_total_pnl,
            'blocker_remaining_dollars': rem_pnl,
            'blocker_hold_min': blk_hold_min,
        })

    for r in gc.itertuples():
        m = re.search(r'setup_id=(\d+)', str(r.gate_reason or ''))
        if not m:
            continue
        sid = int(m.group(1))
        gr = str(r.gate_reason or '')
        if r.gate_name == 'SHADOW_CAUSE':
            if 'NO_ACTIVE_SLOT_PERSIST' in gr:
                _add_block(sid, 'NO_ACTIVE_SLOT_PERSIST', gr)
            elif 'OPPOSITE_DIRECTION_OPEN' in gr:
                _add_block(sid, 'OPPOSITE_DIRECTION_OPEN', gr)
        elif r.gate_name == 'SIERRA_ENTRY_SKIP':
            if 'opposite-direction' in gr:
                _add_block(sid, 'SIERRA_ENTRY_SKIP_OPPOSITE', gr)
            elif 'another real position' in gr or 'max concurrent positions' in gr:
                _add_block(sid, 'SIERRA_ENTRY_SKIP_BUSY', gr)

    # Also include active_setups suppression_reason OPPOSITE_DIRECTION_OPEN / OPPOSITE_POSITION_OPEN
    opp_rows = all_df[all_df['suppression_reason'].isin(['OPPOSITE_DIRECTION_OPEN', 'OPPOSITE_POSITION_OPEN'])]
    for r in opp_rows.itertuples():
        _add_block(int(r.id), 'OPPOSITE_DIRECTION_OPEN', str(r.suppression_reason))

    blk_df = pd.DataFrame(blocked_records)
    summary = {}
    if len(blk_df) == 0:
        return blk_df, summary

    for cat, g in blk_df.groupby('reason_cat', sort=True):
        with_blk = g[g['blocker_id'].notna()]
        rem = with_blk['blocker_remaining_dollars'].dropna()
        summary[cat] = {
            'n_blocked_in_clean_sim': int(len(g)),
            'n_matched_open_blocker': int(len(with_blk)),
            'blocked_total_dollars': round(float(g['blocked_live_dollars'].sum()), 2),
            'blocked_mean_dollars': round(float(g['blocked_live_dollars'].mean()), 2),
            'blocker_remaining_mean_dollars': round(float(rem.mean()), 2) if len(rem) else None,
            'blocker_remaining_total_dollars': round(float(rem.sum()), 2) if len(rem) else None,
            'blocked_minus_blocker_rem_mean': (
                round(float((with_blk['blocked_live_dollars'] - with_blk['blocker_remaining_dollars']).dropna().mean()), 2)
                if len(rem) else None
            ),
        }
    with_blk_all = blk_df[blk_df['blocker_id'].notna()]
    rem_all = with_blk_all['blocker_remaining_dollars'].dropna()
    summary['ALL_BLOCKED'] = {
        'n_blocked_in_clean_sim': int(len(blk_df)),
        'n_matched_open_blocker': int(len(with_blk_all)),
        'blocked_total_dollars': round(float(blk_df['blocked_live_dollars'].sum()), 2),
        'blocked_mean_dollars': round(float(blk_df['blocked_live_dollars'].mean()), 2),
        'blocker_remaining_mean_dollars': round(float(rem_all.mean()), 2) if len(rem_all) else None,
        'blocker_remaining_total_dollars': round(float(rem_all.sum()), 2) if len(rem_all) else None,
        'blocked_minus_blocker_rem_mean': (
            round(float((with_blk_all['blocked_live_dollars'] - with_blk_all['blocker_remaining_dollars']).dropna().mean()), 2)
            if len(rem_all) else None
        ),
    }
    return blk_df, summary


def compute_occupancy_table(prim_df, min_n=MIN_CELL_N):
    """Compute per-setup holding minutes and $/min held separately for RTH and GLX."""
    out = {}
    for sess_name, sub in [('RTH', prim_df[prim_df['is_rth']]), ('GLX', prim_df[~prim_df['is_rth']])]:
        rows = []
        for st, g in sub.groupby('setup_type', sort=True):
            n = int(len(g))
            if n < min_n:
                continue
            filled = g[g['filled_LIVE'].fillna(False) == True]
            tot_dollars = float(g['y'].sum())
            tot_hold = float(filled['hold_min'].sum()) if len(filled) else 0.0
            tot_slot_hold = float(g['slot_hold_min'].sum())
            rows.append({
                'setup_type': str(st),
                'n': n,
                'n_filled': int(len(filled)),
                'total_dollars': round(tot_dollars, 2),
                'dollars_per_trade': round(tot_dollars / n, 2),
                'avg_hold_min': round(float(filled['hold_min'].mean()), 2) if len(filled) else 0.0,
                'median_hold_min': round(float(filled['hold_min'].median()), 2) if len(filled) else 0.0,
                'total_hold_min': round(tot_hold, 1),
                'dollars_per_min_held': round(tot_dollars / tot_hold, 3) if tot_hold > 0 else None,
                'dollars_per_slot_min': round(tot_dollars / tot_slot_hold, 3) if tot_slot_hold > 0 else None,
            })
        rows.sort(key=lambda r: -(r['dollars_per_min_held'] if r['dollars_per_min_held'] is not None else -1e9))
        out[sess_name] = rows
    return out


def compute_causal_setup_evpm_by_day(df, all_days, window_days=60, min_prior_n=10):
    """Strictly causal trailing-window $/min held and $/trade per (setup_type, eff_session_date)."""
    out = {}
    if len(df) == 0:
        return out
    work = df.copy()
    work['eff_d'] = work['eff_session_date'].astype(str)
    work['_exit_ns'] = pd.to_datetime(work['exit_abs']).values.astype('datetime64[ns]').astype(np.int64)

    # Pre-group per setup_type
    for st, sg in work.groupby('setup_type', sort=False):
        day_groups = {}
        for d, dg in sg.groupby('eff_d', sort=True):
            day_groups[d] = (
                dg['_exit_ns'].values,
                dg['y'].values.astype(float),
                dg['hold_min'].values.astype(float),
                dg['sess'].astype(str).values,
            )
        active_days = sorted(day_groups.keys())
        for d in all_days:
            cutoff_d = (pd.Timestamp(d) - pd.Timedelta(days=window_days)).strftime('%Y-%m-%d')
            for sess in ('RTH', 'GLX'):
                dec_t_ns = int(SD.decision_time_for_session(d, sess).to_datetime64().astype('datetime64[ns]').astype(np.int64))
                ys, hms = [], []
                for dp in active_days:
                    if dp >= d:
                        break
                    if dp < cutoff_d:
                        continue
                    ex_arr, y_arr, hm_arr, _ = day_groups[dp]
                    m = ex_arr < dec_t_ns
                    if m.any():
                        ys.append(y_arr[m])
                        hms.append(hm_arr[m])
                if ys:
                    y_cat = np.concatenate(ys)
                    hm_cat = np.concatenate(hms)
                    n_c = int(len(y_cat))
                    tot_hm = float(hm_cat.sum())
                    evpm = float(y_cat.sum() / tot_hm) if (n_c >= min_prior_n and tot_hm > 0) else None
                    evpt = float(y_cat.mean()) if n_c >= min_prior_n else None
                else:
                    n_c, evpm, evpt = 0, None, None
                out[(str(st), str(d), sess)] = {'n': n_c, 'ev_per_min': evpm, 'ev_per_trade': evpt}
    return out


def simulate_one_pos(
    df,
    mode='fcfs',
    max_positions=1,
    dll=T.DAILY_LOSS_LIMIT_USD,
    evpm_map=None,
    bar_idx=None,
    pre_mask=None,
    rand_scores=None,
    rand_skip_mask=None,
    allow_demoted=False,
    exempt_frozen=True,
    blind_mask=None,
):
    """Simulate 1-position (or N-position) sequential book with optional causal preemption or low-tier block.

    Modes:
      - 'fcfs': First-come-first-served (up to max_positions; None = unrestricted concurrent positions).
      - 'replace': Causal higher-$/min fire preempts open lower-$/min position at current bar close - $2 RT.
      - 'block_low': Skip incoming fires whose causal prior-days $/min is in bottom quartile or < 0.
      - 'rand_replace': Random priority placebo matching replace behavior.
      - 'rand_block': Random skip placebo matching block_low skip mask.
    """
    n = len(df)
    if n == 0:
        return np.zeros(0, dtype=bool), np.zeros(0, dtype=float), np.empty(0, dtype=object), {'replacements': 0, 'blocked_busy': 0, 'blocked_low': 0}

    bmask = np.asarray(blind_mask, dtype=bool) if blind_mask is not None else T.compute_blind_mask(df)
    pmask = np.asarray(pre_mask, dtype=bool) if pre_mask is not None else np.ones(n, dtype=bool)
    dates = df['eff_session_date'].astype(str).values
    stypes = df['setup_type'].astype(str).values
    sesses = df['sess'].astype(str).values
    fired_ns = pd.to_datetime(df['fired_ts']).values.astype('datetime64[ns]').astype(np.int64)
    exit_ns = pd.to_datetime(df['exit_abs']).values.astype('datetime64[ns]').astype(np.int64)
    ys = df['y'].values.astype(float)
    entry_live = pd.to_numeric(df['entry_LIVE'], errors='coerce').values if 'entry_LIVE' in df.columns else np.full(n, np.nan)
    dir_signs = df['dir_sign'].values.astype(float) if 'dir_sign' in df.columns else np.full(n, np.nan)
    filled_arr = df['filled_LIVE'].fillna(False).astype(bool).values if 'filled_LIVE' in df.columns else np.ones(n, dtype=bool)

    taken = np.zeros(n, dtype=bool)
    realized_pnl = np.zeros(n, dtype=float)
    reasons = np.full(n, 'TAKEN', dtype=object)
    stats_cnt = {'replacements': 0, 'blocked_busy': 0, 'blocked_low': 0}

    # For block_low: compute causal Q25 $/min threshold per (date, sess) from evpm_map
    q25_by_ds = {}
    if mode == 'block_low' and evpm_map is not None:
        by_ds = defaultdict(list)
        for (st, d, s), v in evpm_map.items():
            if v['ev_per_min'] is not None:
                by_ds[(d, s)].append(v['ev_per_min'])
        for k, vals in by_ds.items():
            if len(vals) >= 4:
                q25_by_ds[k] = float(np.quantile(vals, 0.25))

    start_i = 0
    while start_i < n:
        cur_d = dates[start_i]
        end_i = start_i + 1
        while end_i < n and dates[end_i] == cur_d:
            end_i += 1

        open_trades = []  # list of dicts: {'idx', 'exit_ns', 'y', 'st', 'entry_px', 'dir_sign', 'filled', 'evpm', 'rand_score'}
        sess_realized = 0.0

        for i in range(start_i, end_i):
            t_f = int(fired_ns[i])
            st_name = stypes[i]
            sess = sesses[i]

            # Close any open trades that exited strictly before t_f
            still_open = []
            for ot in open_trades:
                if ot['exit_ns'] < t_f:
                    sess_realized += ot['y']
                else:
                    still_open.append(ot)
            open_trades = still_open

            if bmask[i]:
                reasons[i] = 'MASKED_BLIND'
                continue
            if not allow_demoted and T.is_demoted_setup(st_name):
                reasons[i] = 'DEMOTED'
                continue
            if not pmask[i]:
                reasons[i] = 'PRE_GATE'
                continue
            if dll is not None and sess_realized <= -float(dll):
                reasons[i] = 'DLL_1K'
                continue

            if mode == 'block_low' and evpm_map is not None:
                if not (exempt_frozen and T.is_exempt_frozen_setup(st_name)):
                    ev_rec = evpm_map.get((st_name, cur_d, sess))
                    evpm = ev_rec['ev_per_min'] if ev_rec else None
                    q25 = q25_by_ds.get((cur_d, sess))
                    if evpm is not None and ((evpm <= 0.0) or (q25 is not None and evpm < q25)):
                        reasons[i] = 'PRIO_BLOCK_LOW'
                        stats_cnt['blocked_low'] += 1
                        continue
            elif mode == 'rand_block' and rand_skip_mask is not None and rand_skip_mask[i]:
                reasons[i] = 'RAND_BLOCK_LOW'
                stats_cnt['blocked_low'] += 1
                continue

            # Capacity check
            if max_positions is not None and len(open_trades) >= max_positions:
                can_replace = False
                if mode in ('replace', 'rand_replace') and len(open_trades) == 1:
                    ot = open_trades[0]
                    if mode == 'replace' and evpm_map is not None:
                        in_rec = evpm_map.get((st_name, cur_d, sess))
                        in_ev = in_rec['ev_per_min'] if in_rec else None
                        op_ev = ot['evpm']
                        if in_ev is not None and op_ev is not None and in_ev > 0.0 and in_ev > op_ev and ot['filled']:
                            can_replace = True
                    elif mode == 'rand_replace' and rand_scores is not None:
                        if rand_scores[i] > ot['rand_score'] and ot['filled']:
                            can_replace = True

                if can_replace and bar_idx is not None:
                    ot = open_trades[0]
                    px_now = _bar_close_before(bar_idx, t_f)
                    if px_now is not None and np.isfinite(ot['entry_px']) and np.isfinite(ot['dir_sign']):
                        early_pnl = (px_now - ot['entry_px']) * ot['dir_sign'] * DOLLARS_PER_PT - COMMISSION_RT
                        realized_pnl[ot['idx']] = early_pnl
                        sess_realized += early_pnl
                        open_trades = []
                        stats_cnt['replacements'] += 1
                        # Re-check DLL after closing preempted trade
                        if dll is not None and sess_realized <= -float(dll):
                            reasons[i] = 'DLL_1K'
                            continue
                    else:
                        reasons[i] = 'BUSY_1POS'
                        stats_cnt['blocked_busy'] += 1
                        continue
                else:
                    reasons[i] = 'BUSY_1POS'
                    stats_cnt['blocked_busy'] += 1
                    continue

            # Enter trade i
            taken[i] = True
            realized_pnl[i] = float(ys[i])
            reasons[i] = 'EXEMPT_FROZEN' if (exempt_frozen and T.is_exempt_frozen_setup(st_name)) else 'TAKEN'
            ev_rec = evpm_map.get((st_name, cur_d, sess)) if evpm_map is not None else None
            open_trades.append({
                'idx': i,
                'exit_ns': int(exit_ns[i]),
                'y': float(ys[i]),
                'st': st_name,
                'entry_px': float(entry_live[i]),
                'dir_sign': float(dir_signs[i]),
                'filled': bool(filled_arr[i]),
                'evpm': ev_rec['ev_per_min'] if ev_rec else None,
                'rand_score': float(rand_scores[i]) if rand_scores is not None else 0.0,
            })

        start_i = end_i

    return taken, realized_pnl, reasons, stats_cnt


def run_part_b_sims(prim_df, pg_ctx, bar_idx, n_placebo_seeds=N_PLACEBO_SEEDS, seed_base=BASE_SEED):
    """Run parity check + 1-position causal priority simulation + 200-seed placebos."""
    df = prim_df.sort_values(['eff_session_date', 'fired_ts', 'id'], kind='mergesort').reset_index(drop=True)
    all_days = sorted(df['eff_session_date'].astype(str).unique())

    # 1. Parity check against tournament.py B0 Champion (max_positions=None)
    unit_stats = T.compute_causal_unit_stats_by_day(df, all_days, prop_risk_limit=T.PROP_RISK_LIMIT_USD)
    sig_class_map = T.build_sig_class_mix_map(df)
    b0_taken, b0_reasons = T.simulate_book(df, all_days, T.DEFAULT_CHAMPION_SPEC, unit_stats, sig_class_map=sig_class_map, return_reasons=True)

    # Pre-mask replicating B0's non-capacity gates (day_switch + off_for_day) to verify exact simulator parity
    b0_non_dll_allow = ~np.isin(b0_reasons, ['DAY_BENCHED', 'OFF_FOR_DAY', 'MASKED_BLIND', 'DEMOTED'])
    par_taken, par_pnl, _, _ = simulate_one_pos(
        df, mode='fcfs', max_positions=None, dll=T.DAILY_LOSS_LIMIT_USD, pre_mask=b0_non_dll_allow
    )
    b0_parity_mismatches = int(np.sum(par_taken != b0_taken))

    # Also compare 1POS FCFS vs actual Sim1 order_placements (FILLED on 2026-10-13..11-25) & ACTIVE rows
    fcfs_all_taken, fcfs_all_pnl, _, fcfs_all_cnt = simulate_one_pos(df, mode='fcfs', max_positions=1, dll=T.DAILY_LOSS_LIMIT_USD)
    fcfs_b0_taken, fcfs_b0_pnl, _, fcfs_b0_cnt = simulate_one_pos(df, mode='fcfs', max_positions=1, dll=T.DAILY_LOSS_LIMIT_USD, pre_mask=b0_non_dll_allow)

    op = pg_ctx['order_placements']
    filled_ids = set(int(x) for x in op.loc[op['op_status'] == 'FILLED', 'setup_id'])
    sim1_win = df['eff_session_date'].astype(str).values >= '2026-10-13'
    actual_sim1_mask = df['id'].astype(int).isin(filled_ids).values & sim1_win
    fcfs_sim1_mismatches = int(np.sum(fcfs_b0_taken[sim1_win] != actual_sim1_mask[sim1_win]))
    actual_active_mask = (df['origin_status'].astype(str).values == 'ACTIVE')
    fcfs_active_mismatches = int(np.sum(fcfs_all_taken != actual_active_mask))

    # 2. Causal EV/min map across all clean primary fires
    evpm_map = compute_causal_setup_evpm_by_day(df, all_days, window_days=60, min_prior_n=10)

    def _book_summary(taken_mask, pnl_arr, base_taken, base_pnl, extra=None):
        dates = df['eff_session_date'].astype(str).values
        m_df = df.copy()
        m_df['y'] = pnl_arr
        bm = T.compute_book_metrics(m_df, taken_mask)
        # Paired delta vs FCFS_1POS across sessions
        delta_arr = np.where(taken_mask, pnl_arr, 0.0) - np.where(base_taken, base_pnl, 0.0)
        dis_mask = (taken_mask != base_taken) | (np.abs(delta_arr) > 1e-6)
        sc_all = score_paired_day_deltas(dates, delta_arr, mask_disagreed=dis_mask, seed=seed_base)
        sc_rth = score_paired_day_deltas(dates[df['is_rth'].values], delta_arr[df['is_rth'].values], mask_disagreed=dis_mask[df['is_rth'].values], seed=seed_base + 1)
        sc_glx = score_paired_day_deltas(dates[~df['is_rth'].values], delta_arr[~df['is_rth'].values], mask_disagreed=dis_mask[~df['is_rth'].values], seed=seed_base + 2)
        sc_h1 = score_paired_day_deltas(dates[dates <= H1_END], delta_arr[dates <= H1_END], mask_disagreed=dis_mask[dates <= H1_END], seed=seed_base + 3)
        sc_h2 = score_paired_day_deltas(dates[dates >= H2_START], delta_arr[dates >= H2_START], mask_disagreed=dis_mask[dates >= H2_START], seed=seed_base + 4)
        bm['vs_fcfs'] = {'ALL': sc_all, 'RTH': sc_rth, 'GLX': sc_glx, 'H1': sc_h1, 'H2': sc_h2}
        if extra:
            bm.update(extra)
        return bm

    def _run_pool(pool_name, p_mask):
        t_fcfs, p_fcfs, _, c_fcfs = simulate_one_pos(df, mode='fcfs', max_positions=1, dll=T.DAILY_LOSS_LIMIT_USD, pre_mask=p_mask)
        t_rep, p_rep, _, c_rep = simulate_one_pos(df, mode='replace', max_positions=1, dll=T.DAILY_LOSS_LIMIT_USD, evpm_map=evpm_map, bar_idx=bar_idx, pre_mask=p_mask)
        t_blk, p_blk, r_blk, c_blk = simulate_one_pos(df, mode='block_low', max_positions=1, dll=T.DAILY_LOSS_LIMIT_USD, evpm_map=evpm_map, pre_mask=p_mask)

        # Placebos: (1) rand_replace with random priority scores, (2) rand_block matching per-sess skip count
        blk_skip_flag = (r_blk == 'PRIO_BLOCK_LOW')
        elig_idx_rth = np.flatnonzero(p_mask & df['is_rth'].values)
        elig_idx_glx = np.flatnonzero(p_mask & ~df['is_rth'].values)
        n_skip_rth = int(np.sum(blk_skip_flag & df['is_rth'].values))
        n_skip_glx = int(np.sum(blk_skip_flag & ~df['is_rth'].values))

        rep_placebo_deltas = np.zeros(n_placebo_seeds, dtype=float)
        blk_placebo_deltas = np.zeros(n_placebo_seeds, dtype=float)
        fcfs_net = float(np.where(t_fcfs, p_fcfs, 0.0).sum())

        for s in range(n_placebo_seeds):
            rng = np.random.default_rng(int(seed_base) + s)
            r_scores = rng.random(len(df))
            tr, pr, _, _ = simulate_one_pos(df, mode='rand_replace', max_positions=1, dll=T.DAILY_LOSS_LIMIT_USD, bar_idx=bar_idx, pre_mask=p_mask, rand_scores=r_scores)
            rep_placebo_deltas[s] = float(np.where(tr, pr, 0.0).sum()) - fcfs_net

            r_skip = np.zeros(len(df), dtype=bool)
            if n_skip_rth > 0 and len(elig_idx_rth) >= n_skip_rth:
                r_skip[rng.choice(elig_idx_rth, size=n_skip_rth, replace=False)] = True
            if n_skip_glx > 0 and len(elig_idx_glx) >= n_skip_glx:
                r_skip[rng.choice(elig_idx_glx, size=n_skip_glx, replace=False)] = True
            tb, pb, _, _ = simulate_one_pos(df, mode='rand_block', max_positions=1, dll=T.DAILY_LOSS_LIMIT_USD, pre_mask=p_mask, rand_skip_mask=r_skip)
            blk_placebo_deltas[s] = float(np.where(tb, pb, 0.0).sum()) - fcfs_net

        fcfs_sum = _book_summary(t_fcfs, p_fcfs, t_fcfs, p_fcfs, extra={'counts': c_fcfs})
        rep_sum = _book_summary(t_rep, p_rep, t_fcfs, p_fcfs, extra={'counts': c_rep})
        rep_sum['placebo_pct'] = round(float(np.mean(rep_placebo_deltas <= rep_sum['vs_fcfs']['ALL']['delta']) * 100.0), 1)
        rep_sum['placebo_median_delta'] = round(float(np.median(rep_placebo_deltas)), 2)

        blk_sum = _book_summary(t_blk, p_blk, t_fcfs, p_fcfs, extra={'counts': c_blk})
        blk_sum['placebo_pct'] = round(float(np.mean(blk_placebo_deltas <= blk_sum['vs_fcfs']['ALL']['delta']) * 100.0), 1)
        blk_sum['placebo_median_delta'] = round(float(np.median(blk_placebo_deltas)), 2)

        return {
            'pool': pool_name,
            'FCFS_1POS': fcfs_sum,
            'PRIO_EVPM_REPLACE': rep_sum,
            'PRIO_EVPM_BLOCK_LOW': blk_sum,
        }

    return {
        'parity': {
            'b0_unrestricted_mismatch_count': b0_parity_mismatches,
            'b0_trades': int(b0_taken.sum()),
            'fcfs_b0_1pos_vs_sim1_filled_20261013_plus_mismatches': fcfs_sim1_mismatches,
            'actual_sim1_filled_20261013_plus_count': int(actual_sim1_mask.sum()),
            'fcfs_all_1pos_vs_active_mismatches': fcfs_active_mismatches,
            'actual_active_count': int(actual_active_mask.sum()),
            'note': 'B0 unrestricted parity = 0 mismatches; live Sim1 allows same-direction stacking (up to 10 positions since 2026-10-13) and skips SHADOW candidates unless promoted, explaining 1-position FCFS vs Sim1 differences.',
        },
        'ALL_ELIGIBLE': _run_pool('ALL_ELIGIBLE', np.ones(len(df), dtype=bool)),
        'B0_GATED_POOL': _run_pool('B0_GATED_POOL', b0_non_dll_allow),
    }


# ---------------------------------------------------------------------------
# PART C: Setup Scorecard by Causal Situation
# ---------------------------------------------------------------------------

def build_velocity_30m_grids(bars_df):
    """Build per-session 1440-min 30m path-length grids using sigma_time_engine.build_vol_clock_bar_index.

    S_30(m) sums consecutive 1-min |close-to-close| moves over [max(0, m-29), m] within each session.
    """
    if bars_df is None or len(bars_df) == 0:
        return {}
    bars_s = bars_df.sort_values('ts', kind='mergesort').reset_index(drop=True)
    bidx = STE.build_vol_clock_bar_index(bars_s)
    bars_s = bars_s.copy()
    bars_s['ts'] = pd.to_datetime(bars_s['ts'])
    bars_s['abs_move'] = bidx['abs_move']
    bars_s['eff_d'] = [ib.effective_session_date(str(ts)) for ts in bars_s['ts']]
    sd_b = pd.to_datetime(bars_s['eff_d'])
    bars_s['sess_sec'] = (bars_s['ts'] - (sd_b - pd.Timedelta(hours=6))).dt.total_seconds()
    bars_s = bars_s[(bars_s['sess_sec'] >= 0) & (bars_s['sess_sec'] < 86400)].copy()
    bars_s['sess_min'] = (bars_s['sess_sec'] // 60).astype(int)

    s30_grids = {}
    for d, bg in bars_s.groupby('eff_d', sort=True):
        am_g = np.zeros(1440, dtype=float)
        pres = np.zeros(1440, dtype=bool)
        mins = np.clip(bg['sess_min'].values, 0, 1439)
        am_g[mins] = bg['abs_move'].values
        pres[mins] = True
        cs_am = np.r_[0.0, np.cumsum(am_g)]
        s30 = np.full(1440, np.nan, dtype=float)
        for m in range(1440):
            if pres[m]:
                lo_m = max(0, m - 29)
                s30[m] = cs_am[m + 1] - cs_am[lo_m]
        s30_grids[str(d)] = pd.Series(s30).ffill().values
    return s30_grids


def build_participation_grids(bars_df, metric_col='num_trades'):
    """Build per-session cumulative participation grids for RTH ([930,1319]) and GLX ([0,929]) separately.

    Mirrors server/services/acdLiveCalibration.js getOrVolBaseline20d: cumulative participation from
    the session track start up to minute m, compared against trailing 20 prior sessions over the exact
    same intraday window.
    """
    if bars_df is None or len(bars_df) == 0 or metric_col not in bars_df.columns:
        return {}, {}
    bars_s = bars_df.sort_values('ts', kind='mergesort').copy()
    bars_s['ts'] = pd.to_datetime(bars_s['ts'])
    bars_s['eff_d'] = [ib.effective_session_date(str(ts)) for ts in bars_s['ts']]
    sd_b = pd.to_datetime(bars_s['eff_d'])
    bars_s['sess_sec'] = (bars_s['ts'] - (sd_b - pd.Timedelta(hours=6))).dt.total_seconds()
    bars_s = bars_s[(bars_s['sess_sec'] >= 0) & (bars_s['sess_sec'] < 86400)].copy()
    bars_s['sess_min'] = (bars_s['sess_sec'] // 60).astype(int)

    rth_grids, glx_grids = {}, {}
    for d, bg in bars_s.groupby('eff_d', sort=True):
        nt_g = np.zeros(1440, dtype=float)
        pres = np.zeros(1440, dtype=bool)
        mins = np.clip(bg['sess_min'].values, 0, 1439)
        vals = pd.to_numeric(bg[metric_col], errors='coerce').fillna(0.0).values.astype(float)
        nt_g[mins] = vals
        pres[mins] = True

        rth_c = np.full(1440, np.nan, dtype=float)
        if pres[930:1320].any():
            rth_c[930:1320] = np.cumsum(nt_g[930:1320])
            first_r = int(np.flatnonzero(pres[930:1320])[0])
            rth_c[930:930 + first_r] = np.nan
        rth_grids[str(d)] = rth_c

        glx_c = np.full(1440, np.nan, dtype=float)
        if pres[0:930].any():
            glx_c[0:930] = np.cumsum(nt_g[0:930])
            first_g = int(np.flatnonzero(pres[0:930])[0])
            glx_c[0:first_g] = np.nan
        glx_grids[str(d)] = glx_c
    return rth_grids, glx_grids


def compute_window_baseline_20d(bars_df, target_date, et_min_start, et_min_end, metric_col='bid_ask_vol', lookback=20, require_window_dates=False):
    """Exact Python mirror of acdLiveCalibration.js getOrVolBaseline20d for verification & testing.

    When require_window_dates=False (exact SQL match to getOrVolBaseline20d): takes the latest
    `lookback` strictly prior calendar dates (`ts.date < target_date`) in `bars_df`, sums
    `metric_col` across `et_min_start <= et_min <= et_min_end` per date, and returns the mean.
    When require_window_dates=True: takes the latest `lookback` prior dates that actually have
    bars in that intraday window (matching 20 trading-session lookback).
    """
    if bars_df is None or len(bars_df) == 0:
        return None
    b = bars_df.copy()
    b['ts'] = pd.to_datetime(b['ts'])
    b['dt'] = b['ts'].dt.strftime('%Y-%m-%d')
    b['et_min'] = b['ts'].dt.hour * 60 + b['ts'].dt.minute
    in_win = b[(b['et_min'] >= et_min_start) & (b['et_min'] <= et_min_end)]
    date_pool = in_win['dt'].unique() if require_window_dates else b['dt'].unique()
    prior_dates = sorted({d for d in date_pool if d < str(target_date)})[-lookback:]
    if not prior_dates:
        return None
    sub = in_win[in_win['dt'].isin(prior_dates)].copy()
    if len(sub) == 0:
        return None
    if metric_col == 'bid_ask_vol':
        sub['_val'] = (
            pd.to_numeric(sub['bid_volume'], errors='coerce').fillna(0.0)
            + pd.to_numeric(sub['ask_volume'], errors='coerce').fillna(0.0)
        )
    else:
        sub['_val'] = pd.to_numeric(sub[metric_col], errors='coerce').fillna(0.0)
    per_day = sub.groupby('dt', sort=True)['_val'].sum()
    return float(per_day.mean()) if len(per_day) > 0 else None


def _load_bar_dur_df(pg_ctx):
    """Load bar_duration_features (J107) from pg_ctx override or parquet via resolve_data_path."""
    if pg_ctx and 'bar_dur_df' in pg_ctx and pg_ctx['bar_dur_df'] is not None:
        return pg_ctx['bar_dur_df']
    bp = SD.resolve_data_path('scratch/fire_sim/bar_duration_features.parquet')
    if os.path.exists(bp):
        return pd.read_parquet(bp, columns=['id', 'dur_z', 'dur_accel_3']).drop_duplicates(subset=['id'], keep='last')
    return None


def assign_causal_situations(df, pg_ctx, bar_idx):
    """Assign strictly causal situation buckets (ts < floor_minute(fired_ts); prior-close IV; prior day_type)."""
    work = df.copy()
    work['eff_d'] = work['eff_session_date'].astype(str)
    work['tod_min'] = work['fired_ts'].dt.hour * 60 + work['fired_ts'].dt.minute

    def _tod_bucket(hm, is_rth):
        if is_rth:
            if hm < 630:
                return 'RTH_OPEN_IB'
            if hm < 720:
                return 'RTH_MID_AM'
            if hm < 840:
                return 'RTH_MIDDAY'
            return 'RTH_PM'
        if hm >= 1080 or hm < 120:
            return 'GLX_ASIA'
        if hm < 480:
            return 'GLX_EUROPE'
        return 'GLX_PRE_RTH'

    work['tod_bucket'] = [_tod_bucket(int(hm), bool(r)) for hm, r in zip(work['tod_min'], work['is_rth'])]

    # Prior session day_type (strictly trade_date < eff_session_date)
    acd = pg_ctx['acd_daily_log'].sort_values('trade_date')
    acd_dates = acd['trade_date'].values
    acd_types = acd['day_type'].values
    prior_dt_map = {}
    for d in sorted(work['eff_d'].unique()):
        pos = int(np.searchsorted(acd_dates, d, side='left')) - 1
        prior_dt_map[d] = str(acd_types[pos]) if (pos >= 0 and pd.notna(acd_types[pos])) else 'UNKNOWN'
    work['prior_day_type'] = work['eff_d'].map(prior_dt_map)

    # Prior-close VIX1D/VIX percentile (strictly trade_date < decision_date)
    iv = pg_ctx['iv']
    vix1d_pct_map = {}
    if 'VIX1D' in iv.columns and 'VIX' in iv.columns and len(iv) > 0:
        joined = iv[['VIX1D', 'VIX']].dropna()
        if len(joined) >= 11:
            ratios = (joined['VIX1D'] / joined['VIX']).astype(float)
            idx_str = pd.to_datetime(ratios.index).strftime('%Y-%m-%d').values
            vals = ratios.values
            for d, sess in sorted({(r.eff_d, str(r.sess)) for r in work.itertuples()}):
                dec_d = str(SD.decision_time_for_session(d, sess).date())
                pos = int(np.searchsorted(idx_str, dec_d, side='left'))
                if pos >= 11:
                    cur = vals[pos - 1]
                    tail = vals[max(0, pos - 251):pos - 1]
                    pct = float(np.mean(tail <= cur))
                    bucket = 'LOW_LT33' if pct < 0.3333 else ('MID_33_67' if pct <= 0.6667 else 'HIGH_GT67')
                else:
                    bucket = 'UNKNOWN'
                vix1d_pct_map[(d, sess)] = bucket
    work['vix1d_vix_pct'] = [vix1d_pct_map.get((d, s), 'UNKNOWN') for d, s in zip(work['eff_d'], work['sess'])]

    # v2 Prior-close VIX1D/VIX percentile (strictly trade_date < eff_session_date;
    # strict-less 60-day pct matching odteOrbOrders.computeDayFlag)
    iv_v2 = pg_ctx.get('iv_v2', iv)
    vix1d_pct_v2_map = {}
    if 'VIX1D' in iv_v2.columns and 'VIX' in iv_v2.columns and len(iv_v2) > 0:
        joined_v2 = iv_v2[['VIX1D', 'VIX']].dropna()
        joined_v2 = joined_v2[(joined_v2['VIX1D'] > 0) & (joined_v2['VIX'] > 0)]
        if len(joined_v2) >= 61:
            ratios_v2 = (joined_v2['VIX1D'] / joined_v2['VIX']).astype(float)
            idx_str_v2 = pd.to_datetime(ratios_v2.index).strftime('%Y-%m-%d').values
            vals_v2 = ratios_v2.values
            for d in sorted(work['eff_d'].unique()):
                pos = int(np.searchsorted(idx_str_v2, d, side='left'))
                if pos >= 61:
                    cur = vals_v2[pos - 1]
                    tail = vals_v2[pos - 61:pos - 1]
                    pct = float(np.mean(tail < cur))
                    bucket = 'LOW_LT33' if pct < (1.0 / 3.0) else ('MID_33_67' if pct < (2.0 / 3.0) else 'HIGH_GT67')
                else:
                    bucket = 'UNKNOWN'
                vix1d_pct_v2_map[d] = bucket
    work['vix1d_vix_pct_v2'] = [vix1d_pct_v2_map.get(d, 'UNKNOWN') for d in work['eff_d']]

    # Causal intraday range_so_far_z, velocity_30m_z, volume_rel_z (ts < floor_minute(fired_ts) vs trailing 20 sessions)
    bars = pg_ctx['bars'].copy()
    bars['ts'] = pd.to_datetime(bars['ts'])
    bars['eff_d'] = [ib.effective_session_date(str(ts)) for ts in bars['ts']]
    sd_b = pd.to_datetime(bars['eff_d'])
    bars['sess_sec'] = (bars['ts'] - (sd_b - pd.Timedelta(hours=6))).dt.total_seconds()
    bars = bars[(bars['sess_sec'] >= 0) & (bars['sess_sec'] < 86400)].copy()
    bars['sess_min'] = (bars['sess_sec'] // 60).astype(int)
    bars['ts_ns'] = bars['ts'].values.astype('datetime64[ns]').astype(np.int64)

    # Precompute cumulative high-low range at every minute per session date
    sess_cum = {}
    for d, bg in bars.groupby('eff_d', sort=True):
        bg_s = bg.sort_values('sess_min')
        mins = bg_s['sess_min'].values
        cum_hi = np.maximum.accumulate(bg_s['high'].values)
        cum_lo = np.minimum.accumulate(bg_s['low'].values)
        rng_arr = cum_hi - cum_lo
        # Grid 0..1439 forward-filled for fast same-minute lookup across trailing 20 days
        grid = np.full(1440, np.nan, dtype=float)
        grid[np.clip(mins, 0, 1439)] = rng_arr
        s_grid = pd.Series(grid).ffill().values
        sess_cum[d] = (mins, rng_arr, s_grid)

    s30_grids = build_velocity_30m_grids(bars)
    rth_trd_grids, glx_trd_grids = build_participation_grids(bars, metric_col='num_trades')

    all_bar_days = sorted(sess_cum.keys())
    day_pos = {d: idx for idx, d in enumerate(all_bar_days)}

    rng_buckets = []
    vel_buckets = []
    vol_buckets = []
    for r in work.itertuples():
        d = r.eff_d
        if d not in sess_cum:
            rng_buckets.append('UNKNOWN')
            vel_buckets.append('UNKNOWN')
            vol_buckets.append('UNKNOWN')
            continue
        sd_dt = pd.Timestamp(d)
        t_floor = pd.Timestamp(r.fired_ts).floor('min')
        s_min_cut = int((t_floor - (sd_dt - pd.Timedelta(hours=6))).total_seconds() // 60) - 1
        if s_min_cut < 0:
            rng_buckets.append('UNKNOWN')
            vel_buckets.append('UNKNOWN')
            vol_buckets.append('UNKNOWN')
            continue
        s_min_cut = min(s_min_cut, 1439)
        idx_d = day_pos[d]
        prev_days = all_bar_days[max(0, idx_d - 20):idx_d]

        # 1) range_so_far_z
        _, _, g_cur = sess_cum[d]
        cur_rng = g_cur[s_min_cut]
        if not np.isfinite(cur_rng):
            rng_buckets.append('UNKNOWN')
        else:
            hist_vals = [sess_cum[pd_][2][s_min_cut] for pd_ in prev_days if np.isfinite(sess_cum[pd_][2][s_min_cut])]
            if len(hist_vals) < 10:
                rng_buckets.append('UNKNOWN')
            else:
                mu = float(np.mean(hist_vals))
                sd_v = float(np.std(hist_vals, ddof=1))
                if sd_v <= 0:
                    rng_buckets.append('UNKNOWN')
                else:
                    z = (cur_rng - mu) / sd_v
                    rng_buckets.append('LOW_LT_N05' if z < -0.5 else ('NORMAL' if z <= 0.5 else 'HIGH_GT_P05'))

        # 2) velocity_30m_z: 30m path length (STE S definition) vs trailing 20-session median, as sigma
        g_vel = s30_grids.get(d)
        cur_vel = g_vel[s_min_cut] if g_vel is not None else np.nan
        if not np.isfinite(cur_vel):
            vel_buckets.append('UNKNOWN')
        else:
            h_vel = [s30_grids[pd_][s_min_cut] for pd_ in prev_days if pd_ in s30_grids and np.isfinite(s30_grids[pd_][s_min_cut])]
            if len(h_vel) < 10:
                vel_buckets.append('UNKNOWN')
            else:
                med_v = float(np.median(h_vel))
                sd_vel = float(np.std(h_vel, ddof=1))
                if sd_vel <= 0:
                    vel_buckets.append('UNKNOWN')
                else:
                    zv = (cur_vel - med_v) / sd_vel
                    vel_buckets.append('VEL_LOW_LT_N05' if zv < -0.5 else ('VEL_NORMAL' if zv <= 0.5 else 'VEL_HIGH_GT_P05'))

        # 3) volume_rel_z: cumulative num_trades so far in session (RTH/GLX separate) vs trailing 20d avg (mirroring getOrVolBaseline20d)
        t_grid_map = rth_trd_grids if str(r.sess) == 'RTH' else glx_trd_grids
        g_vol = t_grid_map.get(d)
        cur_vol = g_vol[s_min_cut] if g_vol is not None else np.nan
        if not np.isfinite(cur_vol):
            vol_buckets.append('UNKNOWN')
        else:
            h_vol = [t_grid_map[pd_][s_min_cut] for pd_ in prev_days if pd_ in t_grid_map and np.isfinite(t_grid_map[pd_][s_min_cut])]
            if len(h_vol) < 10:
                vol_buckets.append('UNKNOWN')
            else:
                avg_v = float(np.mean(h_vol))
                sd_vol = float(np.std(h_vol, ddof=1))
                if avg_v <= 0 or sd_vol <= 0:
                    vol_buckets.append('UNKNOWN')
                else:
                    # Relative participation rvol = cur_vol / avg_v; sigma distance equals (cur_vol - avg_v) / sd_vol
                    zvol = (cur_vol - avg_v) / sd_vol
                    vol_buckets.append('VOL_LOW_LT_N05' if zvol < -0.5 else ('VOL_NORMAL' if zvol <= 0.5 else 'VOL_HIGH_GT_P05'))

    work['range_so_far_z'] = rng_buckets
    work['velocity_30m_z'] = vel_buckets
    work['volume_rel_z'] = vol_buckets

    # 4 & 5) J107 500V bar_speed (dur_z) and bar_accel (dur_accel_3 sign), joined strictly by fire id
    if 'dur_z' not in work.columns or 'dur_accel_3' not in work.columns:
        bdf = _load_bar_dur_df(pg_ctx)
        if bdf is not None and len(bdf) > 0 and 'id' in work.columns:
            cols_to_add = [c for c in ('dur_z', 'dur_accel_3') if c not in work.columns and c in bdf.columns]
            if cols_to_add:
                work = work.merge(bdf[['id'] + cols_to_add], on='id', how='left')

    if 'dur_z' in work.columns:
        dz = pd.to_numeric(work['dur_z'], errors='coerce').values.astype(float)
        work['bar_speed'] = [
            'UNKNOWN' if not np.isfinite(v) else ('FAST_LE_N1' if v <= -1.0 else ('SLOW_GE_P1' if v >= 1.0 else 'NORMAL_1SD'))
            for v in dz
        ]
    else:
        work['bar_speed'] = 'UNKNOWN'

    if 'dur_accel_3' in work.columns:
        da = pd.to_numeric(work['dur_accel_3'], errors='coerce').values.astype(float)
        work['bar_accel'] = [
            'UNKNOWN' if (not np.isfinite(v) or v == 0.0) else ('SPEEDING_UP' if v < 0.0 else 'SLOWING_DOWN')
            for v in da
        ]
    else:
        work['bar_accel'] = 'UNKNOWN'

    return work


def _scorecard_stats(sub_df, all_days, thirds, collapse_clusters=False, seed=BASE_SEED):
    """Compute scorecard metrics for a group of fires (N >= 20 checked by caller)."""
    n = int(len(sub_df))
    if n == 0:
        return None
    ys = sub_df['y'].values.astype(float)
    filled = sub_df['filled_LIVE'].fillna(False).astype(bool).values
    n_filled = int(filled.sum())
    wins = ys[ys > 0]
    losses = ys[ys < 0]
    win_pct = 100.0 * len(wins) / n
    avg_win = float(wins.mean()) if len(wins) else 0.0
    avg_loss = float(losses.mean()) if len(losses) else 0.0
    payoff = abs(avg_win / avg_loss) if avg_loss < 0 else None
    worst_trade = float(ys.min())
    p95_loss = float(np.quantile(-losses, 0.95)) if len(losses) >= 3 else (float((-losses).max()) if len(losses) else 0.0)

    daily = pd.Series(ys).groupby(sub_df['eff_d'].values, sort=True).sum()
    cum = daily.cumsum()
    peaks = np.maximum.accumulate(np.insert(cum.values, 0, 0.0))[1:]
    max_dd = float(np.max(np.maximum(0.0, peaks - cum.values))) if len(cum) else 0.0

    # Day clustering: top-5-days share of sum(|daily|) and share of net
    abs_tot = float(np.abs(daily.values).sum())
    top5_abs_share = float(np.sort(np.abs(daily.values))[-5:].sum() / abs_tot) if abs_tot > 0 else 0.0
    net = float(ys.sum())
    top5_pos_share = float(np.sort(daily.values)[-5:].sum() / net) if net > 0 else None

    # Chronological thirds stability
    thirds_stats = {}
    for t_name, t_set in thirds.items():
        tg = sub_df[sub_df['eff_d'].isin(t_set)]
        thirds_stats[t_name] = {
            'n': int(len(tg)),
            'net': round(float(tg['y'].sum()), 2) if len(tg) else 0.0,
            'mean': round(float(tg['y'].mean()), 2) if len(tg) else None,
        }
    t_means = [thirds_stats[k]['mean'] for k in ('T1', 'T2', 'T3') if thirds_stats[k]['n'] >= 5 and thirds_stats[k]['mean'] is not None]
    same_sign_thirds = (len(t_means) >= 2) and (all(m > 0 for m in t_means) or all(m < 0 for m in t_means))

    tot_hold = float(sub_df.loc[filled, 'hold_min'].sum()) if n_filled else 0.0
    avg_hold = tot_hold / n_filled if n_filled else 0.0
    ev_per_min = net / tot_hold if tot_hold > 0 else None

    if collapse_clusters and 'cluster_touch_id' in sub_df.columns:
        ctid = sub_df['cluster_touch_id'].fillna(sub_df['id'].astype(str)).astype(str)
        cg = sub_df.assign(_ck=ctid).groupby('_ck', sort=False).agg(y=('y', 'mean'), eff_d=('eff_d', 'first'))
        ci = day_blocked_ci(cg['eff_d'].values, cg['y'].values, seed=seed)
    else:
        ci = day_blocked_ci(sub_df['eff_d'].values, ys, seed=seed)

    return {
        'n': n,
        'n_filled': n_filled,
        'days': int(len(daily)),
        'net': round(net, 2),
        'dollars_per_trade': round(net / n, 2),
        'win_pct': round(win_pct, 1),
        # 2026-12-17 (user: 'audit the math'): n counts every fire, unfilled ones at $0; the card shows FILLED trades, so per-trade and win % over fills too
        'dollars_per_filled': round(net / n_filled, 2) if n_filled else None,
        'win_pct_filled': round(100.0 * len(wins) / n_filled, 1) if n_filled else None,
        'avg_win': round(avg_win, 2),
        'avg_loss': round(avg_loss, 2),
        'payoff_ratio': round(payoff, 2) if payoff is not None else None,
        'worst_trade': round(worst_trade, 2),
        'p95_loss': round(p95_loss, 2),
        'prop_risk_flag_gt400': bool(p95_loss > 400.0),
        'max_drawdown': round(max_dd, 2),
        'avg_hold_min': round(avg_hold, 2),
        'dollars_per_min_held': round(ev_per_min, 3) if ev_per_min is not None else None,
        'top5_abs_day_share': round(top5_abs_share, 3),
        'top5_pos_day_share': round(top5_pos_share, 3) if top5_pos_share is not None else None,
        'thirds': thirds_stats,
        'thirds_same_sign': bool(same_sign_thirds),
        'ci80_mean': ci['ci80_mean'],
        'ci95_mean': ci['ci95_mean'],
        'p_boot': ci['p_boot_sum'],
    }


def run_part_c_scorecard(prim_sit_df, min_n=MIN_CELL_N, seed=BASE_SEED):
    """Compute Part C setup & unit_dir scorecards overall and by causal situation (N >= 20)."""
    all_days = sorted(prim_sit_df['eff_d'].unique())
    n_d = len(all_days)
    t1_end = n_d // 3
    t2_end = (2 * n_d) // 3
    thirds = {
        'T1': set(all_days[:t1_end]),
        'T2': set(all_days[t1_end:t2_end]),
        'T3': set(all_days[t2_end:]),
    }

    setup_rows = []
    for (st, sess), g in prim_sit_df.groupby(['setup_type', 'sess'], sort=True):
        if len(g) < min_n:
            continue
        sc = _scorecard_stats(g, all_days, thirds, collapse_clusters=True, seed=seed + len(setup_rows))
        sc['setup_type'] = str(st)
        sc['sess'] = str(sess)
        setup_rows.append(sc)
    setup_rows.sort(key=lambda r: -r['net'])

    unit_rows = []
    for udir, g in prim_sit_df.groupby('unit_dir', sort=True):
        if len(g) < min_n:
            continue
        sc = _scorecard_stats(g, all_days, thirds, collapse_clusters=True, seed=seed + 1000 + len(unit_rows))
        sc['unit_dir'] = str(udir)
        unit_rows.append(sc)
    unit_rows.sort(key=lambda r: -r['net'])

    # 2026-12-17: both sessions together (the card's 'All' toggle), same stats; the per-session rows above stay as they are
    setup_rows_all = []
    for st, g in prim_sit_df.groupby('setup_type', sort=True):
        if len(g) < min_n:
            continue
        sc = _scorecard_stats(g, all_days, thirds, collapse_clusters=True, seed=seed + 2000 + len(setup_rows_all))
        sc['setup_type'] = str(st)
        sc['sess'] = 'ALL'
        setup_rows_all.append(sc)
    setup_rows_all.sort(key=lambda r: -r['net'])
    unit_rows_all = []
    for ud, g in prim_sit_df.assign(_u=prim_sit_df['switching_family'] + '|' + prim_sit_df['dir']).groupby('_u', sort=True):
        if len(g) < min_n:
            continue
        sc = _scorecard_stats(g, all_days, thirds, collapse_clusters=True, seed=seed + 3000 + len(unit_rows_all))
        sc['unit_dir'] = str(ud) + '|ALL'
        unit_rows_all.append(sc)
    unit_rows_all.sort(key=lambda r: -r['net'])

    sit_dims = [
        'session',
        'tod_bucket',
        'range_so_far_z',
        'vix1d_vix_pct_v2',
        'prior_day_type',
        'bar_speed',
        'bar_accel',
        'velocity_30m_z',
        'volume_rel_z',
    ]
    new_mechanics_dims = {'bar_speed', 'bar_accel', 'velocity_30m_z', 'volume_rel_z'}
    work = prim_sit_df.copy()
    work['session'] = work['sess']

    unit_situation_cells = []
    setup_situation_cells = []
    dim_summaries = {}
    mc_counts = {
        'total_unit_cells_tested': 0,
        'total_unit_cells_n_ge_20': 0,
        'total_setup_cells_tested': 0,
        'total_setup_cells_n_ge_20': 0,
        'new_mechanics_unit_cells_tested': 0,
        'new_mechanics_unit_cells_n_ge_20': 0,
        'new_mechanics_setup_cells_tested': 0,
        'new_mechanics_setup_cells_n_ge_20': 0,
        'by_dim': {},
    }

    for dim in sit_dims:
        dim_unit_tested = 0
        dim_unit_ge20 = 0
        dim_setup_tested = 0
        dim_setup_ge20 = 0
        dim_rows = []
        for (sess_v, sit_v), g in work.groupby(['sess', dim], sort=True):
            if str(sit_v) == 'UNKNOWN' or len(g) < min_n:
                continue
            sc = _scorecard_stats(g, all_days, thirds, collapse_clusters=True, seed=seed + 2000 + len(dim_rows))
            sc['sess'] = str(sess_v)
            sc['value'] = str(sit_v)
            dim_rows.append(sc)
        dim_summaries[dim] = dim_rows

        for (udir, sit_v), g in work.groupby(['unit_dir', dim], sort=True):
            if str(sit_v) == 'UNKNOWN':
                continue
            dim_unit_tested += 1
            if len(g) < min_n:
                continue
            dim_unit_ge20 += 1
            sc = _scorecard_stats(g, all_days, thirds, collapse_clusters=True, seed=seed + 3000 + len(unit_situation_cells))
            sc['unit_dir'] = str(udir)
            sc['dim'] = dim
            sc['value'] = str(sit_v)
            unit_situation_cells.append(sc)

        for (st, sess_v, sit_v), g in work.groupby(['setup_type', 'sess', dim], sort=True):
            if str(sit_v) == 'UNKNOWN':
                continue
            dim_setup_tested += 1
            if len(g) < min_n:
                continue
            dim_setup_ge20 += 1
            sc = _scorecard_stats(g, all_days, thirds, collapse_clusters=True, seed=seed + 5000 + len(setup_situation_cells))
            sc['setup_type'] = str(st)
            sc['sess'] = str(sess_v)
            sc['dim'] = dim
            sc['value'] = str(sit_v)
            setup_situation_cells.append(sc)

        mc_counts['total_unit_cells_tested'] += dim_unit_tested
        mc_counts['total_unit_cells_n_ge_20'] += dim_unit_ge20
        mc_counts['total_setup_cells_tested'] += dim_setup_tested
        mc_counts['total_setup_cells_n_ge_20'] += dim_setup_ge20
        if dim in new_mechanics_dims:
            mc_counts['new_mechanics_unit_cells_tested'] += dim_unit_tested
            mc_counts['new_mechanics_unit_cells_n_ge_20'] += dim_unit_ge20
            mc_counts['new_mechanics_setup_cells_tested'] += dim_setup_tested
            mc_counts['new_mechanics_setup_cells_n_ge_20'] += dim_setup_ge20
        mc_counts['by_dim'][dim] = {
            'unit_cells_tested': dim_unit_tested,
            'unit_cells_n_ge_20': dim_unit_ge20,
            'setup_cells_tested': dim_setup_tested,
            'setup_cells_n_ge_20': dim_setup_ge20,
        }

    unit_situation_cells.sort(key=lambda r: -(r['dollars_per_trade'] if r['dollars_per_trade'] is not None else -1e9))
    setup_situation_cells.sort(key=lambda r: -(r['dollars_per_trade'] if r['dollars_per_trade'] is not None else -1e9))

    return {
        'thirds_windows': {
            'T1': [min(thirds['T1']), max(thirds['T1'])] if thirds['T1'] else None,
            'T2': [min(thirds['T2']), max(thirds['T2'])] if thirds['T2'] else None,
            'T3': [min(thirds['T3']), max(thirds['T3'])] if thirds['T3'] else None,
        },
        'setup_scorecard': setup_rows,
        'unit_dir_scorecard': unit_rows,
        'setup_scorecard_all': setup_rows_all,
        'unit_dir_scorecard_all': unit_rows_all,
        'dimension_summaries': dim_summaries,
        'unit_situation_cells': unit_situation_cells,
        'setup_situation_cells': setup_situation_cells,
        'multiple_comparison_counts': mc_counts,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out-json', default=os.path.join(ROOT, 'reports', 'setup_priority_conflicts_2026-11-26.json'))
    ap.add_argument('--window-start', default=WINDOW_START)
    ap.add_argument('--window-end', default=WINDOW_END)
    ap.add_argument('--dims-only', action='store_true', help='Write per-fire causal mechanics buckets (no outcome evaluation) and exit')
    ap.add_argument('--dims-out', default=os.path.join(ROOT, 'scratch', 'fire_sim', 'mechanics_dims.parquet'))
    args = ap.parse_args()

    print('Loading clean simulable fires (2026-07-09..2026-11-25, blind-masked)...')
    all_df, meta = load_all_clean_fires(args.window_start, args.window_end)
    pg_ctx = load_postgres_context(args.window_start, args.window_end)
    all_df = all_df.merge(pg_ctx['active_setups'], on='id', how='left')
    bar_idx = _build_bar_lookup(pg_ctx['bars'])

    print(f"Loaded {len(all_df)} clean simulable fires (primary={meta['primary_rows']}, sibling={meta['sibling_rows']}, blind_dropped={meta['blind_masked_dropped']})")

    if args.dims_only:
        # 2026-11-27 (prereg docs/MECHANICS_LEADS_TOURNAMENT_PREREG_20261127.md): per-fire causal buckets for the tournament's
        # mechanics_dims signal-skip model. Features only (all computed from data before each fire, cv-118); no outcome is evaluated.
        prim = all_df[all_df['is_cluster_primary'] == True].copy().reset_index(drop=True)
        sit = assign_causal_situations(prim, pg_ctx, bar_idx)
        cols = [c for c in ('id', 'sess', 'eff_session_date', 'bar_speed', 'bar_accel', 'velocity_30m_z', 'volume_rel_z', 'range_so_far_z') if c in sit.columns]
        out = sit[cols].copy()
        out['eff_session_date'] = out['eff_session_date'].astype(str) if 'eff_session_date' in out.columns else None
        os.makedirs(os.path.dirname(args.dims_out), exist_ok=True)
        tmp = args.dims_out + '.tmp'
        out.to_parquet(tmp, index=False)
        os.replace(tmp, args.dims_out)
        print(f'wrote {len(out)} fires x {len(cols)} cols -> {args.dims_out}')
        return

    # Part A
    cluster_df = build_cluster_table(all_df)
    pairwise_a = compute_pairwise_cluster_table(cluster_df)
    _, ranking_a = causal_rank_clusters(cluster_df)

    # Part B
    _, blocking_b = analyze_empirical_blocks(all_df, pg_ctx, bar_idx)
    prim_df = all_df[all_df['is_cluster_primary'] == True].copy().reset_index(drop=True)
    occupancy_b = compute_occupancy_table(prim_df)
    sim_b = run_part_b_sims(prim_df, pg_ctx, bar_idx)

    # Part C
    prim_sit_df = assign_causal_situations(prim_df, pg_ctx, bar_idx)
    part_c = run_part_c_scorecard(prim_sit_df)

    payload = _json_safe({
        'generated_at': dt.datetime.now().isoformat(timespec='seconds'),
        'window': f'{args.window_start}..{args.window_end}',
        'prereg': 'docs/SETUP_PRIORITY_CONFLICTS_PREREG_20261126.md',
        'look_family': 'setup_priority_20261126',
        'data_meta': meta,
        'part_a_same_touch': {
            'code_audit_primary_rule': CODE_AUDIT_PRIMARY_RULE,
            'multi_member_cluster_count': ranking_a.get('n_clusters', 0),
            'multi_member_row_count': int(len(cluster_df)),
            'pairwise_n_ge_20': pairwise_a,
            'causal_ranking_vs_actual': ranking_a,
        },
        'part_b_one_pos_blocking': {
            'empirical_blocks': blocking_b,
            'occupancy_by_session': occupancy_b,
            'one_pos_simulator': sim_b,
        },
        'part_c_scorecard_by_situation': part_c,
    })

    os.makedirs(os.path.dirname(args.out_json), exist_ok=True)
    tmp = args.out_json + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(payload, fh, indent=2)
    os.replace(tmp, args.out_json)
    print(f'Wrote {args.out_json}')


if __name__ == '__main__':
    main()
