#!/usr/bin/env python3
"""J122: The Missed-Fill Gap & Implementation Shortfall on Sim1 (2026-10-12..2026-11-26, Explore).

Answers Q1-Q4 of docs/MISSED_FILL_GAP_PREREG_20261126.md:
  Q1 (Outcome-blind funnel): Where do Sim1 entry intents go missing?
     ACTIVE + GUARD/SKIPPED/PROMOTED rows + sidecar pre-insert skips ->
     FILLED / PLACED_UNFILLED / NOT_PLACED, by setup family, entry type, session, time of day.
     Tick-level analysis of PLACED_UNFILLED limits (touched vs never touched, cancel timing).
  Q2 (Adverse selection, non-blind only): Do missed entries do better or worse than filled
     entries of the same setups in fire_sim (dollars_R & dollars_LIVE), with day-blocked CIs?
  Q3 (Implementation shortfall, non-blind only): Exact closed accounting decomposition of
     (Sim1 as filled) - (Sim1 if filled like fire_sim) into (a) never placed, (b) placed unfilled,
     (c1) entry price diff on filled trades, (c2) exit/mgmt diff on filled trades, (d) residual.
  Q4 (Fixable levers, non-blind LEADs only): Quantify expected $ and risk for L1-L5.

Strict compliance:
  - Read-only DB SELECTs (gemini_readonly). Zero production writes, zero live edits.
  - Sealed window (2025-05-17..2026-06-14) and >= 2026-11-27 strictly excluded & asserted.
  - Blind forward streams (13 SIM_FORWARD_TEST >= addedDate, ODTE_ORB_* >= 2026-11-25)
    masked: counts & fill rates ONLY in Q1; zero outcomes/P&L ever read or emitted in Q2-Q4.
  - Logs/verifies ONE EXPLORE look (family=missed_fill_gap_20261126).

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/missed_fill_gap.py
"""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys
from collections import defaultdict

import numpy as np
import pandas as pd
import psycopg2

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MAIN_ROOT = ROOT if os.path.exists(os.path.join(ROOT, 'node_modules')) else '/home/mmoniz/trading-journal'
DATA_ROOT = ROOT if os.path.exists(os.path.join(ROOT, 'scratch', 'fire_sim', 'fire_sim_outcomes.parquet')) else MAIN_ROOT
MSM_DIR = os.path.join(ROOT, 'scripts', 'msm')
for _p in (HERE, MSM_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import store  # noqa: E402
store.TICKS = os.path.join(DATA_ROOT, 'scratch', 'msm', 'ticks')

import leaderboard as LB  # noqa: E402
if not os.path.exists(os.path.join(LB.ROOT, 'node_modules')):
    LB.ROOT = MAIN_ROOT
import tournament as T  # noqa: E402

WINDOW_START = '2026-10-12'
WINDOW_END = '2026-11-26'
SEALED_START = '2025-05-17'
SEALED_END = '2026-06-14'
DOLLARS_PER_POINT = 2.0
COMMISSION_RT = 2.0
TICK = 0.25
BOOT_REPS = 2000
BOOT_SEED = 20261126
LOOK_FAMILY = 'missed_fill_gap_20261126'


def _load_dotenv():
    env = {}
    p = os.path.join(MAIN_ROOT, '.env')
    if os.path.exists(p):
        with open(p) as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith('#') or '=' not in line:
                    continue
                k, v = line.split('=', 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def get_ro_conn():
    env = _load_dotenv()
    conn = psycopg2.connect(
        host=os.environ.get('PGHOST') or env.get('DB_HOST', 'localhost'),
        port=int(os.environ.get('PGPORT') or env.get('DB_PORT', 5432)),
        database=os.environ.get('PGDATABASE') or env.get('DB_NAME', 'trading_journal'),
        user=os.environ.get('PGUSER') or env.get('DB_USER', 'gemini_readonly'),
        password=os.environ.get('PGPASSWORD') or env.get('DB_PASSWORD', 'gemini_ro_2026'),
    )
    conn.set_session(readonly=True, autocommit=True)
    return conn


def assert_window_clean(dates, label='dates'):
    s = pd.Series(list(dates), dtype='object').dropna().astype(str).str.slice(0, 10)
    bad_sealed = s[(s >= SEALED_START) & (s <= SEALED_END)]
    if len(bad_sealed) > 0:
        raise RuntimeError(f'FORBIDDEN sealed-window dates in {label}: {sorted(bad_sealed.unique())[:5]}')
    bad_fwd = s[s > WINDOW_END]
    if len(bad_fwd) > 0:
        raise RuntimeError(f'FORBIDDEN post-cutoff dates (> {WINDOW_END}) in {label}: {sorted(bad_fwd.unique())[:5]}')
    bad_pre = s[s < WINDOW_START]
    if len(bad_pre) > 0:
        raise RuntimeError(f'Unexpected pre-window dates (< {WINDOW_START}) in {label}: {sorted(bad_pre.unique())[:5]}')


def classify_wants_market_entry(pairs):
    """Call server/services/sierraChart/orderSweep.js wantsMarketEntry() on unique (setup_type, is_rth) pairs."""
    uniq = sorted({(str(st), bool(rth) if pd.notna(rth) else None) for st, rth in pairs})
    payload = [{'setup_type': st, 'is_rth': rth} for st, rth in uniq]
    cmd = [
        'node', '--input-type=module', '-e',
        (
            "import { wantsMarketEntry } from './server/services/sierraChart/orderSweep.js';"
            "const rows = JSON.parse(process.argv[1]);"
            "console.log(JSON.stringify(rows.map(r => wantsMarketEntry(r))));"
        ),
        json.dumps(payload),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=MAIN_ROOT)
    if r.returncode != 0:
        raise RuntimeError(f'wantsMarketEntry failed: {r.stderr or r.stdout}')
    vals = json.loads(r.stdout.strip().splitlines()[-1])
    return {k: bool(v) for k, v in zip(uniq, vals)}


def classify_lag_families(setup_types):
    uniq = sorted({str(s) for s in setup_types if pd.notna(s)})
    cmd = ['node', os.path.join(MAIN_ROOT, 'scripts', 'fire_sim', 'lag_classify.mjs'), '--classify', json.dumps(uniq)]
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=MAIN_ROOT)
    if r.returncode != 0:
        raise RuntimeError(f'lag_classify failed: {r.stderr or r.stdout}')
    return json.loads(r.stdout.strip().splitlines()[-1])


def round2(v):
    if v is None or (isinstance(v, float) and not np.isfinite(v)):
        return None
    return round(float(v), 2)


def round4(v):
    if v is None or (isinstance(v, float) and not np.isfinite(v)):
        return None
    return round(float(v), 4)


def trimmed_mean(arr, trim=0.10):
    if len(arr) == 0:
        return np.nan
    s = np.sort(arr)
    k = int(np.floor(trim * len(s)))
    sl = s[k:len(s) - k] if len(s) - 2 * k > 0 else s
    return float(np.mean(sl))


def day_block_stats(df_rows, col='dollars_R', reps=BOOT_REPS, seed=BOOT_SEED):
    """Compute summary stats + day-blocked bootstrap CI80/CI95 & two-sided p vs 0."""
    n = len(df_rows)
    if n == 0:
        return {
            'n': 0, 'days': 0, 'thin': True,
            'sum': 0.0, 'mean': None, 'median': None, 'trimmed_mean': None, 'wr': None,
            'ci80': None, 'ci95': None, 'p_two_sided': None,
        }
    vals = df_rows[col].astype(float).values
    days_arr = df_rows['trade_date'].astype(str).values
    uniq_days = np.unique(days_arr)
    g = len(uniq_days)
    day_groups = [vals[days_arr == d] for d in uniq_days]
    mean_v = float(np.mean(vals))
    med_v = float(np.median(vals))
    trim_v = trimmed_mean(vals, 0.10)
    wr_v = float(np.mean(vals > 0))
    sum_v = float(np.sum(vals))

    ci80 = None
    ci95 = None
    p_two = None
    if g >= 2:
        rng = np.random.default_rng(seed)
        boots = np.empty(reps, dtype=float)
        idx_mat = rng.integers(0, g, size=(reps, g))
        for b in range(reps):
            sample = np.concatenate([day_groups[i] for i in idx_mat[b]])
            boots[b] = float(np.mean(sample))
        ci80 = [round2(np.quantile(boots, 0.10)), round2(np.quantile(boots, 0.90))]
        ci95 = [round2(np.quantile(boots, 0.025)), round2(np.quantile(boots, 0.975))]
        p_pos = float(np.mean(boots <= 0.0))
        p_neg = float(np.mean(boots >= 0.0))
        p_two = round4(min(1.0, 2.0 * min(p_pos, p_neg)))

    return {
        'n': int(n),
        'days': int(g),
        'thin': bool(n < 20),
        'sum': round2(sum_v),
        'mean': round2(mean_v),
        'median': round2(med_v),
        'trimmed_mean': round2(trim_v),
        'wr': round4(wr_v),
        'ci80': ci80,
        'ci95': ci95,
        'p_two_sided': p_two,
    }


def day_block_diff_ci(df_a, df_b, col='dollars_R', reps=BOOT_REPS, seed=BOOT_SEED):
    """Day-blocked bootstrap of mean(A) - mean(B) preserving shared calendar day correlation."""
    na, nb = len(df_a), len(df_b)
    if na == 0 or nb == 0:
        return {'n_a': int(na), 'n_b': int(nb), 'diff_mean': None, 'ci80': None, 'ci95': None, 'p_two_sided': None}
    va = df_a[col].astype(float).values
    vb = df_b[col].astype(float).values
    da = df_a['trade_date'].astype(str).values
    db = df_b['trade_date'].astype(str).values
    uniq_days = sorted(set(da) | set(db))
    g = len(uniq_days)
    ga = [va[da == d] for d in uniq_days]
    gb = [vb[db == d] for d in uniq_days]
    diff_obs = float(np.mean(va) - np.mean(vb))
    if g < 2:
        return {'n_a': int(na), 'n_b': int(nb), 'days': g, 'diff_mean': round2(diff_obs), 'ci80': None, 'ci95': None, 'p_two_sided': None}

    rng = np.random.default_rng(seed)
    diffs = np.empty(reps, dtype=float)
    idx_mat = rng.integers(0, g, size=(reps, g))
    valid_b = 0
    for b in range(reps):
        sa = np.concatenate([ga[i] for i in idx_mat[b]])
        sb = np.concatenate([gb[i] for i in idx_mat[b]])
        if len(sa) == 0 or len(sb) == 0:
            diffs[b] = np.nan
        else:
            diffs[b] = float(np.mean(sa) - np.mean(sb))
            valid_b += 1
    diffs = diffs[np.isfinite(diffs)]
    if len(diffs) < 20:
        return {'n_a': int(na), 'n_b': int(nb), 'days': g, 'diff_mean': round2(diff_obs), 'ci80': None, 'ci95': None, 'p_two_sided': None}
    p_pos = float(np.mean(diffs <= 0.0))
    p_neg = float(np.mean(diffs >= 0.0))
    return {
        'n_a': int(na),
        'n_b': int(nb),
        'days': int(g),
        'thin': bool(na < 20 or nb < 20),
        'diff_mean': round2(diff_obs),
        'ci80': [round2(np.quantile(diffs, 0.10)), round2(np.quantile(diffs, 0.90))],
        'ci95': [round2(np.quantile(diffs, 0.025)), round2(np.quantile(diffs, 0.975))],
        'p_two_sided': round4(min(1.0, 2.0 * min(p_pos, p_neg))),
    }


def setup_matched_adverse_selection(df_missed, df_filled, group_col='setup_type', col='dollars_R', reps=BOOT_REPS, seed=BOOT_SEED):
    """Compare MISSED vs FILLED within identical setup_type (or family) weighted by n_missed_g (ATT)."""
    if len(df_missed) == 0 or len(df_filled) == 0:
        return {'n_missed_matched': 0, 'n_filled_matched': 0, 'n_groups': 0, 'matched_diff': None, 'ci80': None, 'ci95': None, 'p_two_sided': None}
    g_m = set(df_missed[group_col].astype(str))
    g_f = set(df_filled[group_col].astype(str))
    shared = sorted(g_m & g_f)
    if not shared:
        return {'n_missed_matched': 0, 'n_filled_matched': 0, 'n_groups': 0, 'matched_diff': None, 'ci80': None, 'ci95': None, 'p_two_sided': None}

    g2i = {g: i for i, g in enumerate(shared)}
    n_grp = len(shared)
    dm = df_missed[df_missed[group_col].isin(shared)]
    df_ = df_filled[df_filled[group_col].isin(shared)]

    m_gid = dm[group_col].astype(str).map(g2i).to_numpy(dtype=np.int32)
    m_val = dm[col].astype(float).to_numpy(dtype=np.float64)
    f_gid = df_[group_col].astype(str).map(g2i).to_numpy(dtype=np.int32)
    f_val = df_[col].astype(float).to_numpy(dtype=np.float64)

    f_sum = np.bincount(f_gid, weights=f_val, minlength=n_grp)
    f_cnt = np.bincount(f_gid, minlength=n_grp)
    f_mean = f_sum / f_cnt
    obs_diff = float(np.mean(m_val - f_mean[m_gid]))

    uniq_days = sorted(set(dm['trade_date'].astype(str)) | set(df_['trade_date'].astype(str)))
    g_days = len(uniq_days)
    m_days = dm['trade_date'].astype(str).values
    f_days = df_['trade_date'].astype(str).values

    # Precompute per-day group sums & counts for O(G) vectorized day-block bootstrap
    m_day_sum = np.zeros((g_days, n_grp), dtype=np.float64)
    m_day_cnt = np.zeros((g_days, n_grp), dtype=np.int64)
    f_day_sum = np.zeros((g_days, n_grp), dtype=np.float64)
    f_day_cnt = np.zeros((g_days, n_grp), dtype=np.int64)
    for di, d in enumerate(uniq_days):
        mm = m_days == d
        if mm.any():
            m_day_sum[di] = np.bincount(m_gid[mm], weights=m_val[mm], minlength=n_grp)
            m_day_cnt[di] = np.bincount(m_gid[mm], minlength=n_grp)
        fm = f_days == d
        if fm.any():
            f_day_sum[di] = np.bincount(f_gid[fm], weights=f_val[fm], minlength=n_grp)
            f_day_cnt[di] = np.bincount(f_gid[fm], minlength=n_grp)

    ci80 = ci95 = p_two = None
    if g_days >= 2:
        rng = np.random.default_rng(seed)
        idx_mat = rng.integers(0, g_days, size=(reps, g_days))
        # Shape: (reps, n_grp)
        bm_sum = m_day_sum[idx_mat].sum(axis=1)
        bm_cnt = m_day_cnt[idx_mat].sum(axis=1)
        bf_sum = f_day_sum[idx_mat].sum(axis=1)
        bf_cnt = f_day_cnt[idx_mat].sum(axis=1)

        both_pos = (bm_cnt > 0) & (bf_cnt > 0)
        tot_m = np.where(both_pos, bm_cnt, 0).sum(axis=1)
        valid = tot_m > 0
        if valid.sum() >= 20:
            bf_mean = np.divide(bf_sum, bf_cnt, out=np.zeros_like(bf_sum), where=bf_cnt > 0)
            num = np.where(both_pos, bm_sum - bm_cnt * bf_mean, 0.0).sum(axis=1)
            arr = num[valid] / tot_m[valid]
            ci80 = [round2(np.quantile(arr, 0.10)), round2(np.quantile(arr, 0.90))]
            ci95 = [round2(np.quantile(arr, 0.025)), round2(np.quantile(arr, 0.975))]
            p_pos = float(np.mean(arr <= 0.0))
            p_neg = float(np.mean(arr >= 0.0))
            p_two = round4(min(1.0, 2.0 * min(p_pos, p_neg)))

    return {
        'group_col': group_col,
        'n_missed_matched': int(len(dm)),
        'n_missed_total': int(len(df_missed)),
        'n_filled_matched': int(len(df_)),
        'n_groups': int(n_grp),
        'days': int(g_days),
        'thin': bool(len(dm) < 20 or len(df_) < 20),
        'mean_missed_matched': round2(np.mean(m_val)),
        'mean_filled_matched_weighted': round2(np.mean(f_mean[m_gid])),
        'matched_diff': round2(obs_diff),
        'ci80': ci80,
        'ci95': ci95,
        'p_two_sided': p_two,
    }


def categorize_skip_reason(skip_reasons, create_lag_min, drift_reason, trade_date):
    """Map raw SIERRA_ENTRY_SKIP / lag / drift telemetry to a clean mutually-exclusive NOT_PLACED cause."""
    s = '' if (skip_reasons is None or pd.isna(skip_reasons)) else str(skip_reasons).strip()
    if s and s.lower() != 'none':
        if 'without broker P&L' in s:
            if 'EXIT_RETIRED_BROKER_FLAT' in s:
                return 'DLL_MISSING_PNL_EXIT_RETIRED'
            return 'DLL_MISSING_PNL_OPEN_OR_UNRESOLVED'
        if 'daily broker loss' in s:
            return 'DLL_DAILY_LOSS_LIMIT'
        if 'opposite-direction' in s:
            return 'GATE_OPPOSITE_DIRECTION'
        if 'another real position already open' in s:
            return 'GATE_ANOTHER_POSITION_OPEN'
        if 'max concurrent positions' in s:
            return 'GATE_MAX_POSITIONS'
        if 'kill switch not armed' in s:
            return 'KILL_SWITCH_DISARMED'
        if 'older than the' in s or 'entry window' in s:
            return 'TOO_OLD_3MIN_WINDOW'
        if 'FEED_STALE' in s:
            return 'FEED_STALE'
        if 'event blackout' in s:
            return 'EVENT_BLACKOUT'
        if 'entry drift guard' in s:
            return 'DRIFT_GUARD_SKIP'
        if 'direction unresolvable' in s:
            return 'DIRECTION_UNRESOLVABLE'
        if 'no entry_zone_low' in s:
            return 'NO_ENTRY_PRICE'
        return 'OTHER_LOGGED_SKIP'
    dr = '' if (drift_reason is None or pd.isna(drift_reason)) else str(drift_reason).strip()
    if dr and 'SKIP' in dr:
        return 'DRIFT_GUARD_SKIP'
    if create_lag_min is not None and pd.notna(create_lag_min) and float(create_lag_min) > 3.0:
        return 'TOO_OLD_UNLOGGED_LAG_GT3M'
    if str(trade_date) <= '2026-10-16':
        return 'UNLOGGED_PRE_FIX_OUTAGE_OR_DISARMED'
    return 'UNLOGGED_OTHER'


def et_time_bucket(fired_at_str):
    """Assign ET time-of-day bucket from naive ET timestamp string."""
    hm = int(str(fired_at_str)[11:13]) * 60 + int(str(fired_at_str)[14:16])
    if hm >= 18 * 60:
        return 'GLX_1800_2359'
    if hm < 6 * 60:
        return 'GLX_0000_0559'
    if hm < 9 * 60 + 30:
        return 'GLX_0600_0929'
    if hm < 10 * 60 + 30:
        return 'RTH_0930_1029'
    if hm < 12 * 60:
        return 'RTH_1030_1159'
    if hm < 14 * 60:
        return 'RTH_1200_1359'
    return 'RTH_1400_1559'


def et_session_from_fired_at(fired_at_str):
    hm = int(str(fired_at_str)[11:13]) * 60 + int(str(fired_at_str)[14:16])
    return 'RTH' if 570 <= hm < 960 else 'GLOBEX'


def session_date_from_fired_at(fired_at_str):
    d = str(fired_at_str)[:10]
    hr = int(str(fired_at_str)[11:13])
    if hr >= 18:
        return (datetime.date.fromisoformat(d) + datetime.timedelta(days=1)).isoformat()
    return d


def analyze_unfilled_ticks(unfilled_df):
    """Check tick-by-tick whether PLACED_UNFILLED LIMIT orders ever touched or traded through their limit."""
    if len(unfilled_df) == 0:
        return {'n': 0, 'rows': [], 'summary': {}}
    rows_out = []
    tick_cache = {}
    for r in unfilled_df.itertuples():
        sd = session_date_from_fired_at(r.submitted_at)
        if sd not in tick_cache:
            tick_cache[sd] = store.load_session(sd, 'NQ')
        s = tick_cache[sd]
        lim = float(r.limit_px) if pd.notna(r.limit_px) else np.nan
        is_buy = str(r.side) == 'BUY'
        touched = None
        traded_through = None
        touched_in_90s = None
        closest_miss_pts = None
        chase_at_90s = None
        n_ticks = 0
        if s is not None and len(s) > 0 and np.isfinite(lim):
            open_us = store.session_open_utc_us(sd)
            dt_sub = datetime.datetime.fromisoformat(str(r.submitted_at)[:19]).replace(tzinfo=store.ET)
            dt_upd = datetime.datetime.fromisoformat(str(r.last_update_at)[:19]).replace(tzinfo=store.ET)
            t0 = (dt_sub.timestamp() * 1_000_000 - open_us) / 1e6
            t1 = (dt_upd.timestamp() * 1_000_000 - open_us) / 1e6
            sec = s['sec'].values
            px = s['price'].values
            i0 = int(np.searchsorted(sec, t0, side='left'))
            i1 = int(np.searchsorted(sec, t1, side='right'))
            w = px[i0:i1]
            n_ticks = int(len(w))
            if n_ticks > 0:
                if is_buy:
                    min_p = float(np.min(w))
                    touched = bool(min_p <= lim + 1e-9)
                    traded_through = bool(min_p <= lim - TICK + 1e-9)
                    closest_miss_pts = round2(max(0.0, min_p - lim))
                else:
                    max_p = float(np.max(w))
                    touched = bool(max_p >= lim - 1e-9)
                    traded_through = bool(max_p >= lim + TICK - 1e-9)
                    closest_miss_pts = round2(max(0.0, lim - max_p))
            i90_end = int(np.searchsorted(sec, t0 + 90.0, side='right'))
            w90 = px[i0:i90_end]
            if len(w90) > 0:
                touched_in_90s = bool((np.min(w90) <= lim + 1e-9) if is_buy else (np.max(w90) >= lim - 1e-9))
                p90 = float(w90[-1])
                chase_at_90s = round2((p90 - lim) if is_buy else (lim - p90))
        dur_s = float(r.dur_s) if pd.notna(r.dur_s) else None
        if dur_s is not None and dur_s < 120:
            cancel_regime = 'EARLY_CANCEL_LT_120S'
        elif dur_s is not None and 850 <= dur_s <= 960:
            cancel_regime = 'CHASE_ABANDON_15M'
        elif str(r.last_update_at)[11:16] in ('15:59', '16:00', '16:01'):
            cancel_regime = 'EOD_1600_CANCEL'
        else:
            cancel_regime = 'OTHER_DURATION_CANCEL'

        rows_out.append({
            'setup_id': int(r.id),
            'trade_date': str(r.trade_date),
            'setup_type': str(r.setup_type),
            'side': str(r.side),
            'limit_px': round2(lim),
            'dur_s': int(dur_s) if dur_s is not None else None,
            'cancel_regime': cancel_regime,
            'touched': touched,
            'traded_through': traded_through,
            'touched_in_90s': touched_in_90s,
            'closest_miss_pts': closest_miss_pts,
            'chase_at_90s': chase_at_90s,
            'n_ticks': n_ticks,
            'is_blind': bool(r.is_blind),
        })

    df_u = pd.DataFrame(rows_out)
    summary = {
        'n': int(len(df_u)),
        'by_cancel_regime': df_u['cancel_regime'].value_counts().to_dict(),
        'touched_true': int((df_u['touched'] == True).sum()),
        'touched_false': int((df_u['touched'] == False).sum()),
        'traded_through_true': int((df_u['traded_through'] == True).sum()),
        'traded_through_false': int((df_u['traded_through'] == False).sum()),
        'chase_at_90s_gt_8': int((df_u['chase_at_90s'] > 8.0).sum()),
        'chase_at_90s_le_8': int((df_u['chase_at_90s'] <= 8.0).sum()),
        'median_closest_miss_pts_when_untouched': round2(df_u.loc[df_u['touched'] == False, 'closest_miss_pts'].median()) if (df_u['touched'] == False).any() else None,
    }
    return {'n': int(len(df_u)), 'summary': summary, 'rows': rows_out}


def load_data():
    conn = get_ro_conn()
    try:
        # 1. All Sim1 entry intents in active_setups (ACTIVE + any GUARD/SKIPPED/PROMOTED rows)
        intents_sql = """
            SELECT
              a.id,
              a.trade_date::text AS trade_date,
              a.fired_at::text AS fired_at,
              a.created_at::text AS created_at,
              a.expires_at::text AS expires_at,
              EXTRACT(EPOCH FROM (a.created_at - a.fired_at)) / 60.0 AS create_lag_min,
              a.setup_type,
              a.origin_status,
              a.status AS setup_status,
              a.suppression_reason,
              COALESCE(a.is_cluster_primary, true) AS is_cluster_primary,
              a.is_rth,
              a.bet_class,
              a.entry_zone_low::float AS entry_zone_low,
              a.entry_zone_high::float AS entry_zone_high,
              a.stop_level::float AS stop_level,
              a.t1_level::float AS t1_level,
              a.price_at_detection::float AS price_at_detection,
              o.id AS entry_order_id,
              o.client_order_id,
              o.order_type AS placed_order_type,
              o.side,
              o.price1::float AS limit_px,
              o.status AS order_status,
              COALESCE(o.filled_quantity, 0)::int AS filled_quantity,
              o.avg_fill_price::float AS broker_entry_px,
              o.submitted_at::text AS submitted_at,
              o.last_update_at::text AS last_update_at,
              EXTRACT(EPOCH FROM (o.last_update_at - o.submitted_at))::float AS dur_s,
              o.reject_reason,
              o.raw_last_order_update->>'InfoText' AS info_text,
              (SELECT string_agg(gc.gate_reason, ' | ' ORDER BY gc.id)
               FROM gated_candidates gc
               WHERE gc.gate_name = 'SIERRA_ENTRY_SKIP'
                 AND gc.setup_type = a.setup_type
                 AND gc.gate_reason LIKE 'setup_id=' || a.id || ' %%') AS skip_reasons,
              (SELECT ed.reason FROM entry_drift_guard_log ed
               WHERE ed.setup_id = a.id ORDER BY ed.id DESC LIMIT 1) AS drift_reason,
              (SELECT ed.would_skip FROM entry_drift_guard_log ed
               WHERE ed.setup_id = a.id ORDER BY ed.id DESC LIMIT 1) AS drift_would_skip,
              (SELECT ed.r::float FROM entry_drift_guard_log ed
               WHERE ed.setup_id = a.id ORDER BY ed.id DESC LIMIT 1) AS drift_r
            FROM active_setups a
            LEFT JOIN order_placements o ON o.setup_id = a.id AND o.purpose = 'ENTRY'
            WHERE a.trade_date >= %s AND a.trade_date <= %s
              AND (
                a.origin_status = 'ACTIVE'
                OR a.suppression_reason LIKE 'GUARD\\_%%'
                OR a.suppression_reason LIKE 'SKIPPED\\_%%'
                OR a.suppression_reason = 'SWITCH_PROMOTED'
              )
              AND a.setup_type NOT LIKE 'GRIND\\_UP\\_%%'   -- 2026-11-30: SHADOW-only research rows (GUARD_SHADOW_ONLY) are never Sim1 entry intents
            ORDER BY a.fired_at, a.id
        """
        intents = pd.read_sql_query(intents_sql, conn, params=(WINDOW_START, WINDOW_END))

        # 2. Paired broker fills (exact LIVE_FILLS_SQL logic from virtualEvalAccount.mjs)
        at_expr = """COALESCE(
            CASE WHEN (raw_last_order_update->>'LastFillDateTime')::numeric > 0
                 THEN to_timestamp((raw_last_order_update->>'LastFillDateTime')::numeric) AT TIME ZONE 'America/New_York'
            END,
            last_update_at, submitted_at)"""
        paired_sql = f"""
            WITH o AS (
                SELECT setup_id, purpose, side, avg_fill_price::float AS px, {at_expr} AS at
                FROM order_placements
                WHERE status = 'FILLED' AND filled_quantity > 0 AND avg_fill_price IS NOT NULL
            ),
            e AS (SELECT DISTINCT ON (setup_id) * FROM o WHERE purpose = 'ENTRY' ORDER BY setup_id, at NULLS LAST),
            x AS (SELECT DISTINCT ON (setup_id) * FROM o WHERE purpose IN ('STOP', 'EXIT', 'TARGET') ORDER BY setup_id, at NULLS LAST)
            SELECT e.setup_id::int AS id, a.trade_date::text AS d, a.setup_type, e.side,
                   e.px AS broker_entry_px, x.px AS broker_exit_px, x.purpose AS broker_exit_kind
            FROM e JOIN x USING (setup_id)
            JOIN active_setups a ON a.id = e.setup_id
            WHERE a.trade_date >= %s AND a.trade_date <= %s
            ORDER BY a.trade_date, COALESCE(x.at, a.resolved_at) NULLS LAST, e.setup_id
        """
        paired = pd.read_sql_query(paired_sql, conn, params=(WINDOW_START, WINDOW_END))

        # 3. Sidecar pre-insert skips (outcome-blind counts only)
        sidecar_sql = """
            SELECT 'AMT_TELL' AS svc, trade_date::text AS trade_date, order_state, COUNT(*)::int AS n
            FROM amt_tell_trades
            WHERE trade_date >= %s AND trade_date <= %s AND order_state IS NOT NULL
            GROUP BY 1, 2, 3
            UNION ALL
            SELECT 'VACUUM_EXP' AS svc, trade_date::text AS trade_date, order_state, COUNT(*)::int AS n
            FROM vacuum_live_events
            WHERE trade_date >= %s AND trade_date <= %s AND order_state IS NOT NULL
            GROUP BY 1, 2, 3
            UNION ALL
            SELECT 'TURN_SIGNAL' AS svc, trade_date::text AS trade_date, order_state, COUNT(*)::int AS n
            FROM turn_signal_events
            WHERE trade_date >= %s AND trade_date <= %s AND order_state IS NOT NULL
            GROUP BY 1, 2, 3
        """
        sidecar = pd.read_sql_query(sidecar_sql, conn, params=(WINDOW_START, WINDOW_END) * 3)

        # 4. Order update history for unfilled orders
        upd_sql = """
            SELECT u.client_order_id, u.received_at::text,
                   (u.raw_message->>'OrderStatus')::int AS ord_status,
                   (u.raw_message->>'OrderUpdateReason')::int AS upd_reason,
                   u.raw_message->>'InfoText' AS info_text
            FROM order_placements_updates u
            JOIN order_placements o ON o.client_order_id = u.client_order_id
            JOIN active_setups a ON a.id = o.setup_id
            WHERE a.trade_date >= %s AND a.trade_date <= %s AND o.purpose = 'ENTRY' AND COALESCE(o.filled_quantity, 0) = 0
            ORDER BY u.client_order_id, u.received_at
        """
        unfilled_updates = pd.read_sql_query(upd_sql, conn, params=(WINDOW_START, WINDOW_END))
    finally:
        conn.close()

    assert_window_clean(intents['trade_date'], 'intents')
    assert_window_clean(paired['d'], 'paired')
    assert_window_clean(sidecar['trade_date'], 'sidecar')

    # 5. fire_sim_outcomes.parquet
    fs_path = os.path.join(DATA_ROOT, 'scratch', 'fire_sim', 'fire_sim_outcomes.parquet')
    fs_cols = [
        'id', 'trade_date', 'session_date', 'setup_type', 'origin_status', 'session', 'entry_kind',
        'sim_exit_model', 'valid_geometry', 'bet_class', 'strategy_family',
        'is_sim_forward', 'sim_forward_added_date',
        'filled_R', 'fill_mode_R', 'outcome_R', 'dollars_R', 'entry_R', 'exit_R', 't_entry_R', 't_exit_R',
        'filled_LIVE', 'fill_mode_LIVE', 'outcome_LIVE', 'dollars_LIVE', 'entry_LIVE', 'exit_LIVE', 'delay_s_LIVE',
    ]
    fs = pd.read_parquet(fs_path, columns=fs_cols)
    fs = fs[(fs['trade_date'] >= WINDOW_START) & (fs['trade_date'] <= WINDOW_END)].copy()
    assert_window_clean(fs['trade_date'], 'fire_sim_outcomes')

    return intents, paired, sidecar, unfilled_updates, fs


def enrich_intents(intents, paired, fs):
    """Merge outcome-blind structural fields first, apply blind mask, then merge non-blind outcomes."""
    df = intents.copy()
    df['is_blind'] = T.compute_blind_mask(df)
    df['session'] = df['fired_at'].map(et_session_from_fired_at)
    df['time_bucket'] = df['fired_at'].map(et_time_bucket)

    wme_map = classify_wants_market_entry(zip(df['setup_type'], df['is_rth']))
    df['wants_market'] = [wme_map[(str(st), bool(rth) if pd.notna(rth) else None)] for st, rth in zip(df['setup_type'], df['is_rth'])]
    df['intended_entry_type'] = np.where(df['wants_market'], 'MARKET', 'LIMIT')

    fam_map = classify_lag_families(df['setup_type'].unique())
    df['family'] = df['setup_type'].astype(str).map(lambda st: fam_map.get(st, {}).get('family', st))
    df['source_kind'] = df['setup_type'].astype(str).map(lambda st: fam_map.get(st, {}).get('source', 'acd'))

    # Mutually exclusive execution state
    has_order = df['entry_order_id'].notna()
    is_filled = df['filled_quantity'] > 0
    df['exec_state'] = np.where(
        is_filled, 'FILLED',
        np.where(has_order, 'PLACED_UNFILLED', 'NOT_PLACED')
    )
    df['exec_substate'] = 'UNKNOWN'
    m_fill = df['exec_state'] == 'FILLED'
    df.loc[m_fill & (df['placed_order_type'] == 'MARKET') & (~df['client_order_id'].astype(str).str.endswith('M')), 'exec_substate'] = 'MARKET_DIRECT'
    df.loc[m_fill & (df['placed_order_type'] == 'LIMIT'), 'exec_substate'] = 'LIMIT_DIRECT'
    # J131/J133: a collared market entry is a LIMIT marked E<id>C; keep it apart from ordinary resting limits.
    # (If it escalates at 90 s its client_order_id becomes E<id>M; the collar marker then survives only in order_placements_updates.)
    df.loc[m_fill & (df['placed_order_type'] == 'LIMIT') & df['client_order_id'].astype(str).str.endswith('C'), 'exec_substate'] = 'MARKET_COLLAR'
    df.loc[m_fill & df['client_order_id'].astype(str).str.endswith('M'), 'exec_substate'] = 'LIMIT_ESCALATED_MARKET'
    df.loc[m_fill & (df['order_status'] == 'CANCELED'), 'exec_substate'] = 'FILLED_STATUS_CANCELED_ANOMALY'

    m_unfill = df['exec_state'] == 'PLACED_UNFILLED'
    df.loc[m_unfill & (df['placed_order_type'] == 'LIMIT'), 'exec_substate'] = 'LIMIT_CANCELED_UNFILLED'
    df.loc[m_unfill & (df['placed_order_type'] == 'LIMIT') & df['client_order_id'].astype(str).str.endswith('C'), 'exec_substate'] = 'MARKET_COLLAR_UNFILLED'
    df.loc[m_unfill & (df['placed_order_type'] == 'MARKET'), 'exec_substate'] = 'MARKET_UNFILLED'

    m_not = df['exec_state'] == 'NOT_PLACED'
    df.loc[m_not, 'exec_substate'] = [
        categorize_skip_reason(sr, lag, dr, td)
        for sr, lag, dr, td in zip(
            df.loc[m_not, 'skip_reasons'],
            df.loc[m_not, 'create_lag_min'],
            df.loc[m_not, 'drift_reason'],
            df.loc[m_not, 'trade_date'],
        )
    ]

    # Separate ACTIVE intent cohort from SHADOW counterfactual rows (e.g. GUARD_SIM1_DEMOTED, SKIPPED_CAP, SKIPPED_STALE)
    df['is_active_cohort'] = df['origin_status'] == 'ACTIVE'

    # Now merge fire_sim & paired broker outcomes, IMMEDIATELY zeroing/nulling outcomes on is_blind rows!
    fs_sub = fs[['id', 'filled_R', 'fill_mode_R', 'outcome_R', 'dollars_R', 'entry_R', 'exit_R',
                 'filled_LIVE', 'fill_mode_LIVE', 'outcome_LIVE', 'dollars_LIVE', 'entry_LIVE', 'exit_LIVE',
                 'sim_exit_model', 'valid_geometry', 'entry_kind']].copy()
    df = df.merge(fs_sub, on='id', how='left', suffixes=('', '_fs'))

    paired_sub = paired[['id', 'broker_entry_px', 'broker_exit_px', 'broker_exit_kind', 'side']].copy()
    paired_sub = paired_sub.rename(columns={'broker_entry_px': 'paired_entry_px', 'side': 'paired_side'})
    paired_sub['is_paired_closed'] = True
    df = df.merge(paired_sub, on='id', how='left')
    df['is_paired_closed'] = df['is_paired_closed'].fillna(False).astype(bool)

    # Compute broker_dollars only on non-blind paired closed rows
    sign = np.where(df['paired_side'] == 'BUY', 1.0, np.where(df['paired_side'] == 'SELL', -1.0, np.nan))
    df['broker_dollars'] = np.where(
        df['is_paired_closed'] & (~df['is_blind']),
        np.round(sign * (df['broker_exit_px'] - df['paired_entry_px']) * DOLLARS_PER_POINT - COMMISSION_RT, 2),
        np.nan,
    )

    # HARD BLIND GUARD: strip every outcome / price / resolution column for any blind row!
    outcome_cols = [
        'dollars_R', 'dollars_LIVE', 'outcome_R', 'outcome_LIVE',
        'entry_R', 'exit_R', 'entry_LIVE', 'exit_LIVE',
        'broker_dollars', 'broker_entry_px', 'paired_entry_px', 'broker_exit_px', 'broker_exit_kind',
    ]
    for c in outcome_cols:
        if c in df.columns:
            df.loc[df['is_blind'], c] = np.nan if df[c].dtype.kind in 'fiu' else None

    return df


def funnel_group_table(df_active, group_col):
    rows = []
    for k, g in df_active.groupby(group_col, dropna=False):
        n = len(g)
        nf = int((g['exec_state'] == 'FILLED').sum())
        npu = int((g['exec_state'] == 'PLACED_UNFILLED').sum())
        nnp = int((g['exec_state'] == 'NOT_PLACED').sum())
        n_esc = int((g['exec_substate'] == 'LIMIT_ESCALATED_MARKET').sum())
        rows.append({
            group_col: str(k),
            'n': int(n),
            'filled': nf,
            'placed_unfilled': npu,
            'not_placed': nnp,
            'escalated_m_filled': n_esc,
            'fill_rate': round4(nf / n) if n else None,
            'placed_rate': round4((nf + npu) / n) if n else None,
            'placed_fill_rate': round4(nf / (nf + npu)) if (nf + npu) else None,
            'blind_n': int(g['is_blind'].sum()),
        })
    rows.sort(key=lambda r: (-r['n'], r[group_col]))
    return rows


def build_q1(df, sidecar, unfilled_updates):
    active = df[df['is_active_cohort']].copy()
    shadow_cf = df[~df['is_active_cohort']].copy()

    n_tot = len(active)
    n_fill = int((active['exec_state'] == 'FILLED').sum())
    n_pu = int((active['exec_state'] == 'PLACED_UNFILLED').sum())
    n_np = int((active['exec_state'] == 'NOT_PLACED').sum())
    assert n_fill + n_pu + n_np == n_tot, 'Funnel invariant violated'

    unfilled_df = active[active['exec_state'] == 'PLACED_UNFILLED'].copy()
    tick_unfilled = analyze_unfilled_ticks(unfilled_df)

    # Also summarize top NOT_PLACED causes by intended_entry_type & session
    np_df = active[active['exec_state'] == 'NOT_PLACED']
    np_by_cause = []
    for cause, g in np_df.groupby('exec_substate'):
        np_by_cause.append({
            'cause': str(cause),
            'n': int(len(g)),
            'market_n': int((g['intended_entry_type'] == 'MARKET').sum()),
            'limit_n': int((g['intended_entry_type'] == 'LIMIT').sum()),
            'rth_n': int((g['session'] == 'RTH').sum()),
            'globex_n': int((g['session'] == 'GLOBEX').sum()),
            'blind_n': int(g['is_blind'].sum()),
        })
    np_by_cause.sort(key=lambda r: -r['n'])

    # Update summary on unfilled orders
    upd_summary = {}
    if len(unfilled_updates) > 0:
        for info, cnt in unfilled_updates['info_text'].fillna('NULL').value_counts().head(10).items():
            upd_summary[str(info)[:100]] = int(cnt)

    # Sidecar pre-insert skips
    sidecar_summary = {}
    for (svc, st), g in sidecar.groupby(['svc', 'order_state']):
        sidecar_summary.setdefault(svc, {})[st] = int(g['n'].sum())

    # Era split: pre-2026-10-19 (initial Sim1 rollout + Oct 12-18 outages/escalation bug) vs 2026-10-19+ (post-fixes)
    active['era'] = np.where(active['trade_date'].astype(str) <= '2026-10-18', '2026-10-12..10-18', '2026-10-19..11-26')
    by_era = funnel_group_table(active, 'era')

    # Date concentration of NOT_PLACED causes (outcome-blind counts)
    np_dates = {}
    for cause, g in np_df.groupby('exec_substate'):
        vc = g['trade_date'].astype(str).value_counts()
        np_dates[str(cause)] = {
            'days': int(len(vc)),
            'first_date': str(g['trade_date'].min()),
            'last_date': str(g['trade_date'].max()),
            'top_days': {str(k): int(v) for k, v in vc.head(5).items()},
        }

    return {
        'active_cohort_total': int(n_tot),
        'active_non_blind_n': int((~active['is_blind']).sum()),
        'active_blind_n': int(active['is_blind'].sum()),
        'overall_counts': {
            'FILLED': n_fill,
            'PLACED_UNFILLED': n_pu,
            'NOT_PLACED': n_np,
            'broker_fill_rate': round4(n_fill / n_tot),
            'placed_rate': round4((n_fill + n_pu) / n_tot),
            'fill_rate_given_placed': round4(n_fill / (n_fill + n_pu)),
        },
        'by_era': by_era,
        'by_exec_substate': active['exec_substate'].value_counts().to_dict(),
        'not_placed_by_cause': np_by_cause,
        'not_placed_date_concentration': np_dates,
        'placed_unfilled_ticks': tick_unfilled['summary'],
        'placed_unfilled_rows': tick_unfilled['rows'],
        'placed_unfilled_update_infotext_top10': upd_summary,
        'by_intended_entry_type': funnel_group_table(active, 'intended_entry_type'),
        'by_session': funnel_group_table(active, 'session'),
        'by_session_entry_type': funnel_group_table(active.assign(sess_ent=active['session'] + '|' + active['intended_entry_type']), 'sess_ent'),
        'by_time_bucket': funnel_group_table(active, 'time_bucket'),
        'by_family': funnel_group_table(active, 'family'),
        'cluster_sibling_active_rows': {
            'n': int((active['suppression_reason'] == 'CLUSTER_SIBLING_TOUCH_CREDIT').sum()),
            'filled': int(((active['suppression_reason'] == 'CLUSTER_SIBLING_TOUCH_CREDIT') & (active['exec_state'] == 'FILLED')).sum()),
            'date_range': [
                str(active.loc[active['suppression_reason'] == 'CLUSTER_SIBLING_TOUCH_CREDIT', 'trade_date'].min()),
                str(active.loc[active['suppression_reason'] == 'CLUSTER_SIBLING_TOUCH_CREDIT', 'trade_date'].max()),
            ] if (active['suppression_reason'] == 'CLUSTER_SIBLING_TOUCH_CREDIT').any() else None,
        },
        'shadow_counterfactual_guard_rows': shadow_cf['suppression_reason'].value_counts().to_dict(),
        'sidecar_pre_insert_order_states': sidecar_summary,
    }


def build_q2(df):
    """Adverse selection on non-blind ACTIVE intents present in fire_sim."""
    nb = df[df['is_active_cohort'] & (~df['is_blind'])].copy()
    nb_sim = nb[nb['dollars_R'].notna()].copy()
    sim_filled = nb_sim[nb_sim['filled_R'] == True].copy()

    # Use both: (A) conditional on filled_R==True (cleanest comparison of missed trades that sim actually took)
    # and (B) all intents including sim-unfilled ($0).
    res = {
        'non_blind_active_total': int(len(nb)),
        'non_blind_in_fire_sim': int(len(nb_sim)),
        'non_blind_sim_filled_R': int(len(sim_filled)),
    }

    for label, frame in [('conditional_sim_filled_R', sim_filled), ('unconditional_all_intents', nb_sim)]:
        m_all = frame[frame['exec_state'] != 'FILLED']
        f_all = frame[frame['exec_state'] == 'FILLED']
        m_np = frame[frame['exec_state'] == 'NOT_PLACED']
        m_pu = frame[frame['exec_state'] == 'PLACED_UNFILLED']

        # Split by entry type (LIMIT vs MARKET)
        m_lim = m_all[m_all['intended_entry_type'] == 'LIMIT']
        f_lim = f_all[f_all['intended_entry_type'] == 'LIMIT']
        m_mkt = m_all[m_all['intended_entry_type'] == 'MARKET']
        f_mkt = f_all[f_all['intended_entry_type'] == 'MARKET']

        # Split NOT_PLACED by main causes
        by_cause = {}
        for cause, g in m_np.groupby('exec_substate'):
            by_cause[str(cause)] = day_block_stats(g, 'dollars_R')

        res[label] = {
            'ALL_MISSED_dollars_R': day_block_stats(m_all, 'dollars_R'),
            'FILLED_dollars_R': day_block_stats(f_all, 'dollars_R'),
            'MISSED_minus_FILLED_pooled_R': day_block_diff_ci(m_all, f_all, 'dollars_R'),
            'MISSED_matched_setup_type_R': setup_matched_adverse_selection(m_all, f_all, 'setup_type', 'dollars_R'),
            'MISSED_matched_family_R': setup_matched_adverse_selection(m_all, f_all, 'family', 'dollars_R'),
            'NOT_PLACED_dollars_R': day_block_stats(m_np, 'dollars_R'),
            'NOT_PLACED_minus_FILLED_R': day_block_diff_ci(m_np, f_all, 'dollars_R'),
            'NOT_PLACED_matched_setup_type_R': setup_matched_adverse_selection(m_np, f_all, 'setup_type', 'dollars_R'),
            'PLACED_UNFILLED_dollars_R': day_block_stats(m_pu, 'dollars_R'),
            'PLACED_UNFILLED_minus_FILLED_R': day_block_diff_ci(m_pu, f_all, 'dollars_R'),
            'PLACED_UNFILLED_matched_setup_type_R': setup_matched_adverse_selection(m_pu, f_all, 'setup_type', 'dollars_R'),
            'LIMIT_MISSED_R': day_block_stats(m_lim, 'dollars_R'),
            'LIMIT_FILLED_R': day_block_stats(f_lim, 'dollars_R'),
            'LIMIT_MISSED_minus_FILLED_R': day_block_diff_ci(m_lim, f_lim, 'dollars_R'),
            'LIMIT_matched_setup_type_R': setup_matched_adverse_selection(m_lim, f_lim, 'setup_type', 'dollars_R'),
            'MARKET_MISSED_R': day_block_stats(m_mkt, 'dollars_R'),
            'MARKET_FILLED_R': day_block_stats(f_mkt, 'dollars_R'),
            'MARKET_MISSED_minus_FILLED_R': day_block_diff_ci(m_mkt, f_mkt, 'dollars_R'),
            'MARKET_matched_setup_type_R': setup_matched_adverse_selection(m_mkt, f_mkt, 'setup_type', 'dollars_R'),
            'NOT_PLACED_by_cause_R': by_cause,
            'sensitivity_LIVE_band': {
                'ALL_MISSED_dollars_LIVE': day_block_stats(frame[frame['exec_state'] != 'FILLED'], 'dollars_LIVE'),
                'FILLED_dollars_LIVE': day_block_stats(frame[frame['exec_state'] == 'FILLED'], 'dollars_LIVE'),
                'MISSED_matched_setup_type_LIVE': setup_matched_adverse_selection(m_all, f_all, 'setup_type', 'dollars_LIVE'),
            },
        }
    return res


def build_q3(df):
    """Exact closed implementation shortfall decomposition on non-blind ACTIVE cohort."""
    nb = df[df['is_active_cohort'] & (~df['is_blind'])].copy()
    not_in_fs = nb[nb['dollars_R'].isna()].copy()
    nb_fs = nb[nb['dollars_R'].notna()].copy()

    # Sim total: sum(dollars_R) across filled_R == True (unfilled is 0 anyway)
    sim_filled_mask = nb_fs['filled_R'] == True
    sim_total = float(nb_fs.loc[sim_filled_mask, 'dollars_R'].sum())

    # Broker paired total across closed paired broker trades in nb_fs
    broker_paired_mask = nb_fs['is_paired_closed'] == True
    broker_total = float(nb_fs.loc[broker_paired_mask, 'broker_dollars'].sum())

    # Breakdown buckets over nb_fs
    # 1. Both filled & paired (filled_R==True AND is_paired_closed==True)
    both = nb_fs[sim_filled_mask & broker_paired_mask].copy()
    sign_b = np.where(both['paired_side'] == 'BUY', 1.0, -1.0)
    both['exec_gap'] = both['broker_dollars'] - both['dollars_R']
    both['entry_gap'] = sign_b * (both['entry_R'] - both['paired_entry_px']) * DOLLARS_PER_POINT
    both['exit_gap'] = sign_b * (both['broker_exit_px'] - both['exit_R']) * DOLLARS_PER_POINT
    # Note: verify entry_gap + exit_gap == exec_gap up to rounding
    both['price_check_diff'] = both['exec_gap'] - (both['entry_gap'] + both['exit_gap'])

    c_total = float(both['exec_gap'].sum())
    c1_entry = float(both['entry_gap'].sum())
    c2_exit = float(both['exit_gap'].sum())
    c_round = float(both['price_check_diff'].sum())

    # Also split (c) by LIMIT_DIRECT, MARKET_DIRECT, LIMIT_ESCALATED_MARKET
    c_by_substate = {}
    for sub, g in both.groupby('exec_substate'):
        c_by_substate[str(sub)] = {
            'n': int(len(g)),
            'broker_sum': round2(g['broker_dollars'].sum()),
            'sim_sum': round2(g['dollars_R'].sum()),
            'total_gap': round2(g['exec_gap'].sum()),
            'entry_gap': round2(g['entry_gap'].sum()),
            'exit_gap': round2(g['exit_gap'].sum()),
            'mean_gap': round2(g['exec_gap'].mean()),
            'mean_entry_gap': round2(g['entry_gap'].mean()),
            'mean_exit_gap': round2(g['exit_gap'].mean()),
        }

    # Also split (c) by broker_exit_kind (EXIT vs STOP)
    c_by_exit_kind = {}
    for ek, g in both.groupby('broker_exit_kind'):
        c_by_exit_kind[str(ek)] = {
            'n': int(len(g)),
            'total_gap': round2(g['exec_gap'].sum()),
            'entry_gap': round2(g['entry_gap'].sum()),
            'exit_gap': round2(g['exit_gap'].sum()),
            'mean_gap': round2(g['exec_gap'].mean()),
            'mean_entry_gap': round2(g['entry_gap'].mean()),
            'mean_exit_gap': round2(g['exit_gap'].mean()),
        }

    # 2. Never placed (NOT_PLACED & filled_R==True) -> lost -dollars_R relative to sim
    a_rows = nb_fs[sim_filled_mask & (nb_fs['exec_state'] == 'NOT_PLACED')].copy()
    a_total = float(-a_rows['dollars_R'].sum())

    a_by_cause = {}
    for cause, g in a_rows.groupby('exec_substate'):
        a_by_cause[str(cause)] = {
            'n': int(len(g)),
            'sim_dollars_R': round2(g['dollars_R'].sum()),
            'shortfall_impact': round2(-g['dollars_R'].sum()),
            'mean_sim_R': round2(g['dollars_R'].mean()),
        }

    # 3. Placed but unfilled (PLACED_UNFILLED & filled_R==True) -> lost -dollars_R relative to sim
    b_rows = nb_fs[sim_filled_mask & (nb_fs['exec_state'] == 'PLACED_UNFILLED')].copy()
    b_total = float(-b_rows['dollars_R'].sum())

    # 4. Residual (d):
    #    (d1) broker_only_paired (filled_R==False & is_paired_closed==True): +broker_dollars
    #    (d2) broker_filled_unpaired (filled_R==True & exec_state=='FILLED' & not is_paired_closed): -dollars_R
    d1_rows = nb_fs[(~sim_filled_mask) & broker_paired_mask]
    d2_rows = nb_fs[sim_filled_mask & (nb_fs['exec_state'] == 'FILLED') & (~broker_paired_mask)]
    d1_total = float(d1_rows['broker_dollars'].sum())
    d2_total = float(-d2_rows['dollars_R'].sum())
    d_total = d1_total + d2_total

    net_diff = broker_total - sim_total
    reconstructed = a_total + b_total + c_total + d_total
    closure_err = net_diff - reconstructed

    # Also compute LIVE-band sensitivity on the exact same cohort
    sim_live_mask = nb_fs['filled_LIVE'] == True
    sim_live_total = float(nb_fs.loc[sim_live_mask, 'dollars_LIVE'].sum())
    a_live = float(-nb_fs.loc[sim_live_mask & (nb_fs['exec_state'] == 'NOT_PLACED'), 'dollars_LIVE'].sum())
    b_live = float(-nb_fs.loc[sim_live_mask & (nb_fs['exec_state'] == 'PLACED_UNFILLED'), 'dollars_LIVE'].sum())
    both_live = nb_fs[sim_live_mask & broker_paired_mask]
    c_live = float((both_live['broker_dollars'] - both_live['dollars_LIVE']).sum())
    d_live = float(nb_fs.loc[(~sim_live_mask) & broker_paired_mask, 'broker_dollars'].sum()) + float(-nb_fs.loc[sim_live_mask & (nb_fs['exec_state'] == 'FILLED') & (~broker_paired_mask), 'dollars_LIVE'].sum())

    # Era split of Q3 shortfall (pre-2026-10-19 vs 2026-10-19+)
    era_q3 = {}
    for era_lbl, cond in [
        ('2026-10-12..10-18', nb_fs['trade_date'].astype(str) <= '2026-10-18'),
        ('2026-10-19..11-26', nb_fs['trade_date'].astype(str) >= '2026-10-19'),
    ]:
        sub = nb_fs[cond]
        sf = sub['filled_R'] == True
        bp = sub['is_paired_closed'] == True
        b_sub = sub[sf & bp]
        sb = np.where(b_sub['paired_side'] == 'BUY', 1.0, -1.0)
        e_gap = float((sb * (b_sub['entry_R'] - b_sub['paired_entry_px']) * DOLLARS_PER_POINT).sum())
        x_gap = float((sb * (b_sub['broker_exit_px'] - b_sub['exit_R']) * DOLLARS_PER_POINT).sum())
        c_sub = float((b_sub['broker_dollars'] - b_sub['dollars_R']).sum())
        a_sub = float(-sub.loc[sf & (sub['exec_state'] == 'NOT_PLACED'), 'dollars_R'].sum())
        b_pu_sub = float(-sub.loc[sf & (sub['exec_state'] == 'PLACED_UNFILLED'), 'dollars_R'].sum())
        d_sub = float(sub.loc[(~sf) & bp, 'broker_dollars'].sum()) + float(-sub.loc[sf & (sub['exec_state'] == 'FILLED') & (~bp), 'dollars_R'].sum())
        era_q3[era_lbl] = {
            'n_in_fs': int(len(sub)),
            'sim_filled_n': int(sf.sum()),
            'broker_paired_n': int(bp.sum()),
            'sim1_as_filled': round2(sub.loc[bp, 'broker_dollars'].sum()),
            'sim1_like_sim_R': round2(sub.loc[sf, 'dollars_R'].sum()),
            'net_diff': round2(sub.loc[bp, 'broker_dollars'].sum() - sub.loc[sf, 'dollars_R'].sum()),
            'a_never_placed': round2(a_sub),
            'b_placed_unfilled': round2(b_pu_sub),
            'c_exec_and_mgmt': round2(c_sub),
            'c1_entry_diff': round2(e_gap),
            'c2_exit_diff': round2(x_gap),
            'd_residual': round2(d_sub),
        }

    return {
        'cohort': {
            'non_blind_active_total': int(len(nb)),
            'in_fire_sim_n': int(len(nb_fs)),
            'not_in_fire_sim_n': int(len(not_in_fs)),
            'sim_filled_R_n': int(sim_filled_mask.sum()),
            'broker_paired_closed_n': int(broker_paired_mask.sum()),
            'both_filled_paired_n': int(len(both)),
            'broker_only_paired_n': int(len(d1_rows)),
            'broker_filled_unpaired_n': int(len(d2_rows)),
        },
        'totals_R_band': {
            'sim1_as_filled_dollars': round2(broker_total),
            'sim1_like_fire_sim_R_dollars': round2(sim_total),
            'net_diff_broker_minus_sim': round2(net_diff),
            'a_never_placed': round2(a_total),
            'b_placed_unfilled': round2(b_total),
            'c_filled_execution_and_mgmt': round2(c_total),
            'c1_entry_price_diff': round2(c1_entry),
            'c2_exit_and_mgmt_diff': round2(c2_exit),
            'c_rounding_or_formula_diff': round2(c_round),
            'd_reconciliation_residual': round2(d_total),
            'd1_broker_only_paired': round2(d1_total),
            'd2_broker_filled_unpaired': round2(d2_total),
            'reconstructed_sum': round2(reconstructed),
            'closure_error': round2(closure_err),
        },
        'by_era_R_band': era_q3,
        'a_never_placed_by_cause': a_by_cause,
        'c_filled_by_substate': c_by_substate,
        'c_filled_by_exit_kind': c_by_exit_kind,
        'totals_LIVE_band_sensitivity': {
            'sim1_like_fire_sim_LIVE_dollars': round2(sim_live_total),
            'net_diff_broker_minus_sim_LIVE': round2(broker_total - sim_live_total),
            'a_never_placed_LIVE': round2(a_live),
            'b_placed_unfilled_LIVE': round2(b_live),
            'c_filled_execution_and_mgmt_LIVE': round2(c_live),
            'd_reconciliation_residual_LIVE': round2(d_live),
        },
    }


def build_q4(df):
    """Quantify fixable levers (LEADs only, non-blind ACTIVE cohort)."""
    nb = df[df['is_active_cohort'] & (~df['is_blind']) & df['dollars_R'].notna()].copy()
    sim_ok = nb[nb['filled_R'] == True].copy()

    # L1: DLL_MISSING_PNL (EXIT_RETIRED_BROKER_FLAT + OPEN_OR_UNRESOLVED) vs real DLL_DAILY_LOSS_LIMIT
    l1_missing = sim_ok[sim_ok['exec_substate'].isin(['DLL_MISSING_PNL_EXIT_RETIRED', 'DLL_MISSING_PNL_OPEN_OR_UNRESOLVED'])]
    l1_retired = sim_ok[sim_ok['exec_substate'] == 'DLL_MISSING_PNL_EXIT_RETIRED']
    l1_real_dll = sim_ok[sim_ok['exec_substate'] == 'DLL_DAILY_LOSS_LIMIT']

    # L2: Entry lookback window (TOO_OLD_3MIN_WINDOW + TOO_OLD_UNLOGGED_LAG_GT3M)
    l2_too_old = sim_ok[sim_ok['exec_substate'].isin(['TOO_OLD_3MIN_WINDOW', 'TOO_OLD_UNLOGGED_LAG_GT3M'])]
    l2_lag_le5 = l2_too_old[l2_too_old['create_lag_min'] <= 5.0]

    # L3: LIMIT entry mechanics: PLACED_UNFILLED limits + LIMIT_ESCALATED_MARKET (%M) vs LIMIT_DIRECT
    l3_unfilled = sim_ok[sim_ok['exec_state'] == 'PLACED_UNFILLED']
    l3_esc_m = sim_ok[sim_ok['exec_substate'] == 'LIMIT_ESCALATED_MARKET']
    l3_lim_dir = sim_ok[sim_ok['exec_substate'] == 'LIMIT_DIRECT']

    # Also check broker vs sim on LIMIT_ESCALATED_MARKET
    l3_esc_paired = l3_esc_m[l3_esc_m['is_paired_closed'] == True]
    l3_lim_paired = l3_lim_dir[l3_lim_dir['is_paired_closed'] == True]

    # L4: Opposite-direction / busy / kill-switch / feed-stale
    l4_opp = sim_ok[sim_ok['exec_substate'] == 'GATE_OPPOSITE_DIRECTION']
    l4_busy = sim_ok[sim_ok['exec_substate'] == 'GATE_ANOTHER_POSITION_OPEN']
    l4_ks = sim_ok[sim_ok['exec_substate'] == 'KILL_SWITCH_DISARMED']
    l4_feed = sim_ok[sim_ok['exec_substate'] == 'FEED_STALE']
    l4_outage = sim_ok[sim_ok['exec_substate'] == 'UNLOGGED_PRE_FIX_OUTAGE_OR_DISARMED']

    # L5: entry_drift_guard counterfactual (LOG_ONLY rows where drift_would_skip is True vs False)
    dg = nb[nb['drift_would_skip'].notna()].copy()
    dg_skip = dg[dg['drift_would_skip'] == True]
    dg_keep = dg[dg['drift_would_skip'] == False]

    return {
        'L1_dll_missing_pnl': {
            'all_missing_pnl_sim_R': day_block_stats(l1_missing, 'dollars_R'),
            'all_missing_pnl_sim_LIVE': day_block_stats(l1_missing, 'dollars_LIVE'),
            'exit_retired_only_sim_R': day_block_stats(l1_retired, 'dollars_R'),
            'real_dll_breach_sim_R': day_block_stats(l1_real_dll, 'dollars_R'),
        },
        'L2_entry_lookback_3min': {
            'too_old_all_sim_R': day_block_stats(l2_too_old, 'dollars_R'),
            'too_old_lag_le_5m_sim_R': day_block_stats(l2_lag_le5, 'dollars_R'),
            'lag_minutes_values': [round2(x) for x in l2_too_old['create_lag_min'].dropna().tolist()],
        },
        'L3_limit_mechanics': {
            'placed_unfilled_sim_R': day_block_stats(l3_unfilled, 'dollars_R'),
            'placed_unfilled_sim_LIVE': day_block_stats(l3_unfilled, 'dollars_LIVE'),
            'escalated_m_sim_R': day_block_stats(l3_esc_m, 'dollars_R'),
            'escalated_m_broker_dollars': day_block_stats(l3_esc_paired, 'broker_dollars'),
            'limit_direct_sim_R': day_block_stats(l3_lim_dir, 'dollars_R'),
            'limit_direct_broker_dollars': day_block_stats(l3_lim_paired, 'broker_dollars'),
        },
        'L4_other_entry_gates': {
            'opposite_direction_sim_R': day_block_stats(l4_opp, 'dollars_R'),
            'another_position_open_sim_R': day_block_stats(l4_busy, 'dollars_R'),
            'kill_switch_disarmed_sim_R': day_block_stats(l4_ks, 'dollars_R'),
            'feed_stale_sim_R': day_block_stats(l4_feed, 'dollars_R'),
            'pre_fix_outage_1012_1016_sim_R': day_block_stats(l4_outage, 'dollars_R'),
        },
        'L5_entry_drift_guard_log_only': {
            'n_logged_non_blind': int(len(dg)),
            'would_skip_sim_R': day_block_stats(dg_skip, 'dollars_R'),
            'would_skip_broker_dollars': day_block_stats(dg_skip[dg_skip['is_paired_closed']], 'broker_dollars'),
            'would_keep_sim_R': day_block_stats(dg_keep, 'dollars_R'),
            'would_keep_broker_dollars': day_block_stats(dg_keep[dg_keep['is_paired_closed']], 'broker_dollars'),
        },
    }


def verify_look_logged():
    cmd = [
        'node', '--input-type=module', '-e',
        (
            "import { query } from './server/db.js';"
            "const r = await query('SELECT id, family, window_kind, tests FROM research_looks WHERE family = $1 ORDER BY id DESC LIMIT 1', [process.argv[1]]);"
            "console.log(JSON.stringify(r.rows[0] || null));"
            "process.exit(0);"
        ),
        LOOK_FAMILY,
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=MAIN_ROOT)
    if r.returncode != 0:
        raise RuntimeError(f'verify_look_logged failed: {r.stderr or r.stdout}')
    row = json.loads(r.stdout.strip().splitlines()[-1])
    if not row:
        raise RuntimeError(f'Missing look in research_looks for family={LOOK_FAMILY}; logLook first per co-023!')
    return row


def render_markdown(out):
    q1 = out['Q1']
    q2 = out['Q2']
    q3 = out['Q3']
    q4 = out['Q4']
    lines = [
        '# J122: Missed-Fill Gap & Implementation Shortfall on Sim1 (2026-10-12..2026-11-26)',
        '',
        f"- **Generated:** {out['generated_at']}",
        f"- **Look ID:** #{out['look']['id']} (`{out['look']['family']}`, `{out['look']['window_kind']}`, `{out['look']['tests']}` tests)",
        f"- **Scope:** Explore, read-only. Sealed (`2025-05-17..2026-06-14`) & `>= 2026-11-27` excluded. Blind `SIM_FORWARD_TEST` / `ODTE_ORB` rows masked (counts/fill rates ONLY in Q1; excluded from Q2-Q4 $).",
        '',
        '## Q1: Entry Funnel (All Sim1 ACTIVE Intents)',
        f"- Total ACTIVE intents: **{q1['active_cohort_total']}** (`{q1['active_non_blind_n']}` non-blind, `{q1['active_blind_n']}` blind)",
        f"- Filled: **{q1['overall_counts']['FILLED']}** ({q1['overall_counts']['broker_fill_rate']*100:.1f}%) | Placed Unfilled: **{q1['overall_counts']['PLACED_UNFILLED']}** | Not Placed: **{q1['overall_counts']['NOT_PLACED']}**",
        '',
        '### NOT_PLACED Causes',
        '| Cause | N | Market | Limit | RTH | Globex | Blind |',
        '|---|---:|---:|---:|---:|---:|---:|',
    ]
    for r in q1['not_placed_by_cause']:
        lines.append(f"| `{r['cause']}` | {r['n']} | {r['market_n']} | {r['limit_n']} | {r['rth_n']} | {r['globex_n']} | {r['blind_n']} |")

    lines += [
        '',
        '## Q2: Adverse Selection (Non-Blind Only, `dollars_R`)',
    ]
    c_q2 = q2['conditional_sim_filled_R']
    lines += [
        f"- **All Missed (`N={c_q2['ALL_MISSED_dollars_R']['n']}`):** mean `{c_q2['ALL_MISSED_dollars_R']['mean']}` (CI80 `{c_q2['ALL_MISSED_dollars_R']['ci80']}`, CI95 `{c_q2['ALL_MISSED_dollars_R']['ci95']}`, WR `{c_q2['ALL_MISSED_dollars_R']['wr']}`)",
        f"- **Filled (`N={c_q2['FILLED_dollars_R']['n']}`):** mean `{c_q2['FILLED_dollars_R']['mean']}` (CI80 `{c_q2['FILLED_dollars_R']['ci80']}`, WR `{c_q2['FILLED_dollars_R']['wr']}`)",
        f"- **Pooled Diff (Missed - Filled):** `{c_q2['MISSED_minus_FILLED_pooled_R']['diff_mean']}` (CI80 `{c_q2['MISSED_minus_FILLED_pooled_R']['ci80']}`, p=`{c_q2['MISSED_minus_FILLED_pooled_R']['p_two_sided']}`)",
        f"- **Setup-Matched Diff (`setup_type`):** `{c_q2['MISSED_matched_setup_type_R']['matched_diff']}` (N_missed=`{c_q2['MISSED_matched_setup_type_R']['n_missed_matched']}`, CI80 `{c_q2['MISSED_matched_setup_type_R']['ci80']}`, p=`{c_q2['MISSED_matched_setup_type_R']['p_two_sided']}`)",
        f"- **Placed Unfilled (`N={c_q2['PLACED_UNFILLED_dollars_R']['n']}`):** mean `{c_q2['PLACED_UNFILLED_dollars_R']['mean']}` vs matched filled diff `{c_q2['PLACED_UNFILLED_matched_setup_type_R']['matched_diff']}` (CI80 `{c_q2['PLACED_UNFILLED_matched_setup_type_R']['ci80']}`)",
        f"- **Not Placed (`N={c_q2['NOT_PLACED_dollars_R']['n']}`):** mean `{c_q2['NOT_PLACED_dollars_R']['mean']}` vs matched filled diff `{c_q2['NOT_PLACED_matched_setup_type_R']['matched_diff']}` (CI80 `{c_q2['NOT_PLACED_matched_setup_type_R']['ci80']}`)",
        '',
        '## Q3: Implementation Shortfall Decomposition (Non-Blind Only, `dollars_R`)',
    ]
    t3 = q3['totals_R_band']
    lines += [
        f"- **Sim1 as filled (closed paired broker):** `${t3['sim1_as_filled_dollars']:+.2f}` (`N={q3['cohort']['broker_paired_closed_n']}`)",
        f"- **Sim1 if filled like sim (`fire_sim` R):** `${t3['sim1_like_fire_sim_R_dollars']:+.2f}` (`N={q3['cohort']['sim_filled_R_n']}`)",
        f"- **Net Gap (Broker - Sim):** **`${t3['net_diff_broker_minus_sim']:+.2f}`**",
        f"  - **(a) Never placed:** `${t3['a_never_placed']:+.2f}`",
        f"  - **(b) Placed but unfilled:** `${t3['b_placed_unfilled']:+.2f}`",
        f"  - **(c) Execution & management on filled trades (`N={q3['cohort']['both_filled_paired_n']}`):** `${t3['c_filled_execution_and_mgmt']:+.2f}` (`c1` entry diff: `${t3['c1_entry_price_diff']:+.2f}`, `c2` exit/mgmt diff: `${t3['c2_exit_and_mgmt_diff']:+.2f}`)",
        f"  - **(d) Reconciliation residual (`broker_only={q3['cohort']['broker_only_paired_n']}`, `unpaired={q3['cohort']['broker_filled_unpaired_n']}`):** `${t3['d_reconciliation_residual']:+.2f}`",
        f"  - **Closure check:** error = `${t3['closure_error']:.2f}`",
        '',
        '## Q4: Fixable Levers (Non-Blind LEADs Only)',
        f"- **L1 `DLL_MISSING_PNL`:** `N={q4['L1_dll_missing_pnl']['all_missing_pnl_sim_R']['n']}`, sim R sum=`${q4['L1_dll_missing_pnl']['all_missing_pnl_sim_R']['sum']}`, mean=`${q4['L1_dll_missing_pnl']['all_missing_pnl_sim_R']['mean']}` (CI80 `{q4['L1_dll_missing_pnl']['all_missing_pnl_sim_R']['ci80']}`) | vs real DLL breach `N={q4['L1_dll_missing_pnl']['real_dll_breach_sim_R']['n']}` sum=`${q4['L1_dll_missing_pnl']['real_dll_breach_sim_R']['sum']}`",
        f"- **L2 `TOO_OLD` 3m lookback:** `N={q4['L2_entry_lookback_3min']['too_old_all_sim_R']['n']}`, sim R sum=`${q4['L2_entry_lookback_3min']['too_old_all_sim_R']['sum']}`, mean=`${q4['L2_entry_lookback_3min']['too_old_all_sim_R']['mean']}`",
        f"- **L3 `PLACED_UNFILLED` limits:** `N={q4['L3_limit_mechanics']['placed_unfilled_sim_R']['n']}`, sim R sum=`${q4['L3_limit_mechanics']['placed_unfilled_sim_R']['sum']}`, mean=`${q4['L3_limit_mechanics']['placed_unfilled_sim_R']['mean']}` | `%M` escalations `N={q4['L3_limit_mechanics']['escalated_m_sim_R']['n']}` sim=`${q4['L3_limit_mechanics']['escalated_m_sim_R']['sum']}` / broker=`${q4['L3_limit_mechanics']['escalated_m_broker_dollars']['sum']}`",
        f"- **L4 Other gates:** OppDir `N={q4['L4_other_entry_gates']['opposite_direction_sim_R']['n']}` sum=`${q4['L4_other_entry_gates']['opposite_direction_sim_R']['sum']}`; KillSwitch `N={q4['L4_other_entry_gates']['kill_switch_disarmed_sim_R']['n']}` sum=`${q4['L4_other_entry_gates']['kill_switch_disarmed_sim_R']['sum']}`; FeedStale `N={q4['L4_other_entry_gates']['feed_stale_sim_R']['n']}` sum=`${q4['L4_other_entry_gates']['feed_stale_sim_R']['sum']}`",
        f"- **L5 Drift Guard (`LOG_ONLY`):** `would_skip` `N={q4['L5_entry_drift_guard_log_only']['would_skip_sim_R']['n']}` sim=`${q4['L5_entry_drift_guard_log_only']['would_skip_sim_R']['sum']}` / broker=`${q4['L5_entry_drift_guard_log_only']['would_skip_broker_dollars']['sum']}`",
        '',
    ]
    return '\n'.join(lines)


def run_all(out_json=None, out_md=None):
    look = verify_look_logged()
    intents, paired, sidecar, unfilled_updates, fs = load_data()
    df = enrich_intents(intents, paired, fs)

    q1 = build_q1(df, sidecar, unfilled_updates)
    q2 = build_q2(df)
    q3 = build_q3(df)
    q4 = build_q4(df)

    out = {
        'generated_at': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
        'window': f'{WINDOW_START}..{WINDOW_END}',
        'look': look,
        'Q1': q1,
        'Q2': q2,
        'Q3': q3,
        'Q4': q4,
    }

    out_json = out_json or os.path.join(ROOT, 'reports', 'missed_fill_gap_2026-11-26.json')
    out_md = out_md or os.path.join(ROOT, 'reports', 'missed_fill_gap_2026-11-26.md')
    os.makedirs(os.path.dirname(out_json), exist_ok=True)
    with open(out_json + '.tmp', 'w') as f:
        json.dump(out, f, indent=2)
    os.replace(out_json + '.tmp', out_json)

    md_text = render_markdown(out)
    with open(out_md + '.tmp', 'w') as f:
        f.write(md_text)
    os.replace(out_md + '.tmp', out_md)

    print(md_text)
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--out-json', default=None)
    ap.add_argument('--out-md', default=None)
    args = ap.parse_args()
    run_all(out_json=args.out_json, out_md=args.out_md)
