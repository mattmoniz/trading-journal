#!/usr/bin/env python3
"""J138: Profit Capture — (A) Slow-Day Day Lock & (B) Per-Trade Long-Hold Profit Lock.

Prereg: docs/PROFIT_CAPTURE_PREREG_20261127.md (including Amendment 1)
Families:
  - slow_day_lock_20261127 (Part A, register row 206)
  - long_hold_profit_lock_20261127 (Part B, register row 207)

Safety & Causality:
  - Sealed window 2025-05-17..2026-06-14 is NEVER read.
  - Dates >= 2026-11-27 are NEVER read.
  - Blind forward streams are masked via tournament.compute_blind_mask().
  - Tick parquets are loaded one session at a time (hr-028).
  - Read-only DB SELECTs only.

Usage:
  scripts/msm/guard.sh 1500 /home/mmoniz/trading-journal/scratch/.venv/bin/python -W ignore \
    scripts/fire_sim/profit_capture.py --parity
  scripts/msm/guard.sh 1500 /home/mmoniz/trading-journal/scratch/.venv/bin/python -W ignore \
    scripts/fire_sim/profit_capture.py --counts
  scripts/msm/guard.sh 1500 /home/mmoniz/trading-journal/scratch/.venv/bin/python -W ignore \
    scripts/fire_sim/profit_capture.py --all
"""
import argparse
import datetime as dt
import heapq
import json
import math
import os
import subprocess
import sys
from collections import defaultdict

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MAIN_ROOT = os.path.abspath(os.path.join(ROOT, '..', 'trading-journal'))
for _p in (HERE, os.path.join(ROOT, 'scripts', 'msm')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import store  # noqa: E402
if not os.path.exists(store.TICKS):
    _main_ticks = os.path.join(MAIN_ROOT, 'scratch', 'msm', 'ticks')
    if os.path.exists(_main_ticks):
        store.TICKS = _main_ticks

import engine_b_ml as EB  # noqa: E402
import fills as FILLS  # noqa: E402
import fire_sim as MFS  # noqa: E402
import flip_stale_engine as FSE  # noqa: E402
import ovn_orderflow_full_review as OVN  # noqa: E402
import sigma_time_engine as STE  # noqa: E402
import simulate_fires as SF  # noqa: E402
import switch_day_replay as SD  # noqa: E402
import tournament as T  # noqa: E402

SF.fire_flags(SD.resolve_data_path('scratch/fire_sim/fires.parquet'))

sys.path.insert(0, os.path.join(ROOT, 'scripts', 'lib'))
import pass_race as PR  # noqa: E402

WINDOW_START = '2026-07-09'
WINDOW_END = '2026-11-25'
H1_END = '2026-10-10'
H2_START = '2026-10-13'
SEALED_START = '2025-05-17'
SEALED_END = '2026-06-14'
FORWARD_CUTOFF = '2026-11-27'

MIN_HISTORY_SESSIONS = 20
TRAILING_SESSIONS = 60
ADR_WINDOW = 20
MIN_RISK_PTS = 10.0
ADR_FLOOR_MULT = 0.05

PART_B_K_GRID = (1.0, 1.5, 2.0)
PART_B_F_GRID = (0.50, 0.75)
PART_B_ADR_K_GRID = (0.75, 1.25)

N_PLACEBO_A = 1000
N_PLACEBO_B = 200
N_BOOT = 2000
SEED_A = 20261127
SEED_B = 20261128
Z80 = 1.2815515655446004
Z95 = 1.959963984540054


def assert_non_sealed_and_pre_forward(dates, label='dates'):
    """Enforce zero sealed-window (2025-05-17..2026-06-14) and zero >= 2026-11-27 dates."""
    s = pd.Series(dates).astype(str).str.slice(0, 10)
    EB.assert_no_sealed_dates(s, label=label)
    bad = s[s >= FORWARD_CUTOFF]
    if len(bad) > 0:
        raise ValueError(f'FORWARD CUTOFF VIOLATION in {label}: {bad.iloc[0]} (n={len(bad)})')


def load_market_calendar_slow_b(start_date='2023-01-01', end_date='2026-11-26'):
    """Export holidays & early closes from server/services/marketCalendar.js via Node (no hand-copied lists).

    Returns (slow_b_dates_set, details_dict) where slow_b = EARLY_CLOSE or trading session immediately
    before/after a HOLIDAY or EARLY_CLOSE in the NYSE trading calendar.
    """
    cal_path = os.path.join(ROOT, 'server', 'services', 'marketCalendar.js')
    all_cal_days = []
    cur = dt.date.fromisoformat(start_date)
    end_d = dt.date.fromisoformat(end_date)
    while cur <= end_d:
        if cur.weekday() < 5:
            all_cal_days.append(cur.isoformat())
        cur += dt.timedelta(days=1)

    js = (
        f"import {{ getMarketStatus }} from {json.dumps('file://' + cal_path)};"
        f"const days = {json.dumps(all_cal_days)};"
        "const out = {};"
        "for (const d of days) { const s = getMarketStatus(d); if (s) out[d] = s; }"
        "console.log(JSON.stringify(out));"
    )
    res = subprocess.run(['node', '--input-type=module', '-e', js], capture_output=True, text=True, check=True)
    status_map = json.loads(res.stdout.strip())

    # Trading days (weekdays excluding HOLIDAY)
    trading_days = [d for d in all_cal_days if (status_map.get(d) or {}).get('type') != 'HOLIDAY']
    slow_b = set()
    details = {}

    for i, d in enumerate(all_cal_days):
        st = status_map.get(d)
        if st and st.get('type') == 'EARLY_CLOSE':
            slow_b.add(d)
            details[d] = f"EARLY_CLOSE:{st.get('name')}"

    # Adjacent trading day before or after any HOLIDAY or EARLY_CLOSE
    for i, d in enumerate(all_cal_days):
        st = status_map.get(d)
        if not st:
            continue
        # Find nearest trading day before and after d
        prev_td = next((all_cal_days[j] for j in range(i - 1, -1, -1) if (status_map.get(all_cal_days[j]) or {}).get('type') != 'HOLIDAY'), None)
        next_td = next((all_cal_days[j] for j in range(i + 1, len(all_cal_days)) if (status_map.get(all_cal_days[j]) or {}).get('type') != 'HOLIDAY'), None)
        if prev_td and prev_td in trading_days:
            slow_b.add(prev_td)
            details.setdefault(prev_td, f"BEFORE_{st.get('type')}:{d}")
        if next_td and next_td in trading_days:
            slow_b.add(next_td)
            details.setdefault(next_td, f"AFTER_{st.get('type')}:{d}")

    return slow_b, details


def load_vix1d_vix_bottom_tercile_by_session(eff_dates, window=TRAILING_SESSIONS):
    """Causal v2 alignment: 1.0 when latest prior close's VIX1D/VIX is strictly in bottom third (< 1/3)
    of its trailing 60 strictly prior closes (matching tournament.vix1d_high_latest_by_session).
    """
    e = EB.load_env()
    import psycopg2
    conn = psycopg2.connect(
        host=e.get('DB_HOST', 'localhost'),
        port=int(e.get('DB_PORT', 5432)),
        dbname=e['DB_NAME'],
        user=e['DB_USER'],
        password=e['DB_PASSWORD'],
    )
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT trade_date::text,
                   MAX(CASE WHEN symbol = 'VIX1D' THEN close END)::float,
                   MAX(CASE WHEN symbol = 'VIX' THEN close END)::float
            FROM iv_daily_history
            WHERE symbol IN ('VIX1D', 'VIX')
            GROUP BY 1
            HAVING MAX(CASE WHEN symbol = 'VIX1D' THEN close END) > 0
               AND MAX(CASE WHEN symbol = 'VIX' THEN close END) > 0
            ORDER BY 1
        """)
        rows = cur.fetchall()
    finally:
        conn.close()

    dates = [r[0] for r in rows]
    ratios = np.array([r[1] / r[2] for r in rows], dtype=float)
    flag_by_close = {}
    for i in range(len(dates)):
        if i >= window:
            pct_less = float((ratios[i - window:i] < ratios[i]).mean())
            flag_by_close[dates[i]] = (pct_less < (1.0 / 3.0))
        else:
            flag_by_close[dates[i]] = False

    out = {}
    for d in pd.Series(eff_dates).astype(str).str.slice(0, 10).unique():
        k = int(np.searchsorted(dates, d, side='left')) - 1
        out[d] = bool(flag_by_close.get(dates[k], False)) if k >= 0 else False
    return out


def compute_causal_adr20_map(ctx_bars):
    """Causal ADR20(t-1) = median RTH range (09:30..15:59 ET) over up to 20 strictly prior sessions."""
    b = ctx_bars
    ts = b['ts']
    hm = (ts.dt.hour * 60 + ts.dt.minute).values
    iso = ts.dt.date.astype(str).values
    rth = b[(hm >= 570) & (hm < 960)]
    if len(rth) == 0:
        return {}
    g = rth.groupby(rth['ts'].dt.date.astype(str), sort=True)
    rth_rng = (g['high'].max() - g['low'].min()).sort_index()
    dates = list(rth_rng.index)
    vals = rth_rng.values.astype(float)
    adr_map = {}
    for i, d in enumerate(dates):
        hist = vals[max(0, i - ADR_WINDOW):i]
        adr_map[d] = float(np.median(hist)) if len(hist) >= 1 else float('nan')
    return adr_map


def adr20_for_session(adr_map, sorted_adr_dates, d):
    """Return latest strictly prior ADR20 for session d."""
    if d in adr_map and np.isfinite(adr_map[d]):
        return adr_map[d]
    k = int(np.searchsorted(sorted_adr_dates, d, side='left')) - 1
    while k >= 0:
        v = adr_map.get(sorted_adr_dates[k], float('nan'))
        if np.isfinite(v):
            return v
        k -= 1
    return float('nan')


def day_blocked_stats(dates, vals, n_boot=N_BOOT, seed=SEED_A):
    """Day-blocked mean, SD, CI80, CI95, and two-sided bootstrap p-value."""
    s = pd.DataFrame({'d': pd.Series(dates).astype(str).values, 'v': np.asarray(vals, dtype=float)})
    g = s.groupby('d', sort=True)['v'].sum()
    n_days = len(g)
    n_trades = len(s)
    total = float(s['v'].sum())
    mean_tr = float(s['v'].mean()) if n_trades > 0 else 0.0
    mean_day = float(g.mean()) if n_days > 0 else 0.0
    sd_day = float(g.std(ddof=1)) if n_days > 1 else 0.0
    if n_days < 2:
        return {
            'n_trades': n_trades, 'n_days': n_days, 'total': round(total, 2),
            'mean_per_trade': round(mean_tr, 2), 'mean_per_day': round(mean_day, 2),
            'sd_day': round(sd_day, 2),
            'ci80_day': [None, None], 'ci95_day': [None, None],
            'ci80_trade': [None, None], 'ci95_trade': [None, None],
            'p_two': 1.0,
        }
    day_sums = g.values.astype(float)
    day_cnts = s.groupby('d', sort=True)['v'].count().values.astype(float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n_days, size=(n_boot, n_days))
    boot_day = day_sums[idx].mean(axis=1)
    boot_cnt = np.maximum(1.0, day_cnts[idx].sum(axis=1))
    boot_tr = day_sums[idx].sum(axis=1) / boot_cnt
    # J150 fix (2026-11-27): ties at 0 belong to BOTH tails; strict >/< gave p_two=0.001 to zero-delta / sparse cells.
    p_pos = float((1 + (boot_day >= 0).sum()) / (n_boot + 1))
    p_neg = float((1 + (boot_day <= 0).sum()) / (n_boot + 1))
    p_two = min(1.0, 2.0 * min(p_pos, p_neg))
    return {
        'n_trades': n_trades,
        'n_days': n_days,
        'total': round(total, 2),
        'mean_per_trade': round(mean_tr, 2),
        'mean_per_day': round(mean_day, 2),
        'sd_day': round(sd_day, 2),
        'ci80_day': [round(float(np.percentile(boot_day, 10)), 2), round(float(np.percentile(boot_day, 90)), 2)],
        'ci95_day': [round(float(np.percentile(boot_day, 2.5)), 2), round(float(np.percentile(boot_day, 97.5)), 2)],
        'ci80_trade': [round(float(np.percentile(boot_tr, 10)), 2), round(float(np.percentile(boot_tr, 90)), 2)],
        'ci95_trade': [round(float(np.percentile(boot_tr, 2.5)), 2), round(float(np.percentile(boot_tr, 97.5)), 2)],
        'p_two': round(p_two, 4),
    }


def holm_adjust(pvals):
    """Holm-Bonferroni step-down adjusted p-values preserving input order."""
    m = len(pvals)
    if m == 0:
        return []
    order = sorted(range(m), key=lambda i: pvals[i])
    adj = [1.0] * m
    prev_max = 0.0
    for rank, idx in enumerate(order):
        val = min(1.0, (m - rank) * float(pvals[idx]))
        prev_max = max(prev_max, val)
        adj[idx] = round(prev_max, 4)
    return adj


# ---------------------------------------------------------------------------
# Part B: Causal Tick-Level Trailing Profit Lock Engine (scripts/msm/fire_sim)
# ---------------------------------------------------------------------------

def simulate_timed_profit_lock(
    sec,
    px,
    t_dec,
    t_close,
    side,
    entry_lo,
    entry_hi,
    stop,
    band,
    rth=True,
    contracts=1,
    trigger_pts=None,
    lock_frac=None,
    mode='TRAIL_LOCK',
    landmark_s=None,
    landmark_min_r=0.5,
    risk_pts=None,
    t1=None,
    delay_s=0.0,
    be_floor_during_delay=False,
    sigma_m=None,
    d_pts=None,
    post_t1_override=False,
    t1_floor=False,
):
    """Simulate a TIMED_STOP_EXPIRY or STOP_TARGET_EXPIRY fire on session ticks (sec, px) with optional causal profit lock.

    Modes:
      - 'BASELINE': identical to scripts/msm/fire_sim.simulate_timed_fire (t1=None) or simulate_fire (t1 is not None).
      - 'TRAIL_LOCK': causal 1-min bar-close MTM checkpoints (cv-118). Once open_fav >= trigger_pts,
        lock_stop = entry + side * (lock_frac * peak_fav_pts) (floor-preserving cv-035, never loosens
        below active_stop). Executed from the next tick after checkpoint c (cv-030 gap fill if already past).
        If t1 is not None, also respects t1 (TARGET_HIT if hit before stop/lock).
      - 'DELAYED_TRAIL': J139 Amendment 2 (B8). After the first checkpoint c_trig with open_fav >= trigger_pts,
        the trailing lock does NOT arm for delay_s seconds (default 1800s = 30 min; checkpoints only).
        During [t_trigger, t_trigger + delay_s), stop is unchanged unless be_floor_during_delay=True (s2),
        which raises active_stop to entry + side * (COMMISSION_RT / DOLLARS_PER_POINT).
        At c >= t_trigger + delay_s, lock_stop = entry + side * (lock_frac * peak_fav_pts) arms and ratchets.
      - 'SIGMA_DELAYED_TRAIL': J141 Amendment 3 (B10). Same trigger and floor-preserving lock as B6/B8,
        but arms when sigma_elapsed since trigger >= sigma_m, where sigma_elapsed = S / d_pts and S is
        the cumulative sum of |1-min close-to-close moves| strictly before each checkpoint (cv-118).
        When sigma_m == 0, arms immediately at t_trigger (parity with TRAIL_LOCK).
      - 'LANDMARK_CLOSE': J113-style close at t_entry + landmark_s if causal 1-min open gain >= landmark_min_r * risk_pts.
    """
    ent = MFS._resolve_entry(sec, px, t_dec, t_close, side, entry_lo, entry_hi, band, rth)
    if ent is None:
        return MFS._unfilled(extra={'triggered': False, 't_trigger': float('nan'), 't_arm': float('nan'), 'peak_fav_pts': 0.0, 'lock_armed': False})
    i_fill, iend, entry, fill_mode, slip, thr = ent
    has_t1 = t1 is not None and np.isfinite(float(t1))
    t1_val = float(t1) if has_t1 else None

    sigma_invalid = (
        mode == 'SIGMA_DELAYED_TRAIL'
        and (
            sigma_m is None
            or not math.isfinite(float(sigma_m))
            or (float(sigma_m) > 0.0 and (d_pts is None or not math.isfinite(float(d_pts)) or float(d_pts) <= 0.0))
        )
    )
    if mode == 'BASELINE' or (mode in ('TRAIL_LOCK', 'DELAYED_TRAIL', 'SIGMA_DELAYED_TRAIL') and (not post_t1_override and (trigger_pts is None or lock_frac is None))) or (post_t1_override and (not has_t1 or lock_frac is None)) or sigma_invalid:
        w = px[i_fill + 1:iend]
        s_hit = np.flatnonzero(w <= stop) if side > 0 else np.flatnonzero(w >= stop)
        if has_t1:
            t_hit = np.flatnonzero(w >= t1_val + thr) if side > 0 else np.flatnonzero(w <= t1_val - thr)
        else:
            t_hit = np.empty(0, dtype=np.int64)
        fs = int(s_hit[0]) if len(s_hit) else None
        ft = int(t_hit[0]) if len(t_hit) else None
        if fs is not None and (ft is None or fs <= ft):
            j = i_fill + 1 + fs
            exit_px = float(px[j]) - side * slip
            outcome = 'STOP_HIT'
        elif ft is not None:
            j = i_fill + 1 + ft
            exit_px = t1_val
            outcome = 'TARGET_HIT'
        else:
            j = min(iend, len(px) - 1)
            exit_px = float(px[j]) - side * slip
            outcome = 'TIME_EXPIRED'
        return MFS._finalize_fill(
            sec, px, i_fill, j, side, entry, exit_px, fill_mode, outcome,
            contracts=contracts,
            extra={'triggered': False, 't_trigger': float('nan'), 't_arm': float('nan'), 'peak_fav_pts': 0.0, 'lock_armed': False},
        )

    if mode == 'LANDMARK_CLOSE':
        t_land = float(sec[i_fill]) + float(landmark_s)
        c_land = math.ceil(t_land / 60.0) * 60.0
        # Check stop up to min(c_land, t_close)
        i_land = int(np.searchsorted(sec, min(c_land, float(t_close)), side='right'))
        i_land = min(i_land, iend)
        w0 = px[i_fill + 1:i_land]
        s_hit = np.flatnonzero(w0 <= stop) if side > 0 else np.flatnonzero(w0 >= stop)
        if len(s_hit):
            j = i_fill + 1 + int(s_hit[0])
            exit_px = float(px[j]) - side * slip
            return MFS._finalize_fill(
                sec, px, i_fill, j, side, entry, exit_px, fill_mode, 'STOP_HIT',
                contracts=contracts, extra={'triggered': False, 't_trigger': float('nan'), 'peak_fav_pts': 0.0},
            )
        if i_land < iend and i_land > i_fill:
            last_px = float(px[i_land - 1])
            fav_pts = side * (last_px - entry)
            if fav_pts >= float(landmark_min_r) * float(risk_pts):
                j = min(i_land, len(px) - 1)
                exit_px = float(px[j]) - side * slip
                return MFS._finalize_fill(
                    sec, px, i_fill, j, side, entry, exit_px, fill_mode, 'LANDMARK_CLOSE',
                    contracts=contracts, extra={'triggered': True, 't_trigger': float(c_land), 'peak_fav_pts': fav_pts},
                )
        # Otherwise run to stop or t_close
        w1 = px[i_land:iend]
        s_hit1 = np.flatnonzero(w1 <= stop) if side > 0 else np.flatnonzero(w1 >= stop)
        if len(s_hit1):
            j = i_land + int(s_hit1[0])
            exit_px = float(px[j]) - side * slip
            outcome = 'STOP_HIT'
        else:
            j = min(iend, len(px) - 1)
            exit_px = float(px[j]) - side * slip
            outcome = 'TIME_EXPIRED'
        return MFS._finalize_fill(
            sec, px, i_fill, j, side, entry, exit_px, fill_mode, outcome,
            contracts=contracts, extra={'triggered': False, 't_trigger': float('nan'), 'peak_fav_pts': 0.0},
        )

    # TRAIL_LOCK / DELAYED_TRAIL / SIGMA_DELAYED_TRAIL: causal 1-min checkpoints
    eff_delay_s = float(delay_s) if mode == 'DELAYED_TRAIL' else 0.0
    t_fill = float(sec[i_fill])
    t_end_eff = float(sec[min(iend, len(px) - 1)]) if iend > i_fill else t_fill
    k0 = math.floor(t_fill / 60.0) + 1
    k1 = math.floor(min(float(t_close), t_end_eff) / 60.0)
    ckpts = (np.arange(k0, k1 + 1, dtype=np.int64) * 60.0) if k1 >= k0 else np.empty(0, dtype=float)

    active_stop = float(stop)
    triggered = False
    lock_armed = False
    be_armed = False
    t1_reached = False
    t_trigger = float('nan')
    t_arm = float('nan')
    peak_fav_pts = 0.0
    s_since_trig = 0.0
    prev_close_c = None
    cur_i = i_fill + 1
    be_px = entry + side * (FILLS.COMMISSION_RT / FILLS.DOLLARS_PER_POINT)

    def _check_segment(seg_start, seg_end):
        nonlocal active_stop, triggered, lock_armed, t1_reached, t_trigger, t_arm, peak_fav_pts
        pos = seg_start
        while pos < seg_end:
            w = px[pos:seg_end]
            s_hit = np.flatnonzero(w <= active_stop) if side > 0 else np.flatnonzero(w >= active_stop)
            if has_t1 and (not t1_reached):
                t_hit = np.flatnonzero(w >= t1_val + thr) if side > 0 else np.flatnonzero(w <= t1_val - thr)
            else:
                t_hit = np.empty(0, dtype=np.int64)
            fs = int(s_hit[0]) if len(s_hit) else None
            ft = int(t_hit[0]) if len(t_hit) else None
            if fs is not None and (ft is None or fs <= ft):
                j = pos + fs
                exit_px = float(px[j]) - side * slip
                outcome = 'LOCK_STOP_HIT' if (lock_armed or be_armed) else 'STOP_HIT'
                return MFS._finalize_fill(
                    sec, px, i_fill, j, side, entry, exit_px, fill_mode, outcome,
                    contracts=contracts,
                    extra={'triggered': triggered, 't_trigger': t_trigger, 't_arm': t_arm, 'peak_fav_pts': peak_fav_pts, 'lock_armed': lock_armed, 't1_reached': t1_reached},
                )
            if ft is not None:
                j = pos + ft
                if not post_t1_override:
                    return MFS._finalize_fill(
                        sec, px, i_fill, j, side, entry, t1_val, fill_mode, 'TARGET_HIT',
                        contracts=contracts,
                        extra={'triggered': triggered, 't_trigger': t_trigger, 't_arm': t_arm, 'peak_fav_pts': peak_fav_pts, 'lock_armed': lock_armed, 't1_reached': True},
                    )
                # Wave Ride post-t1 override: arm trailing lock at t1 touch, never before!
                t1_reached = True
                triggered = True
                lock_armed = True
                t_trigger = float(sec[j])
                t_arm = float(sec[j])
                t1_dist = side * (t1_val - entry)
                fav_j = side * (float(px[j]) - entry)
                peak_fav_pts = max(peak_fav_pts, t1_dist, fav_j)
                lock_px = entry + side * (float(lock_frac) * peak_fav_pts)
                if t1_floor:
                    lock_px = max(lock_px, t1_val) if side > 0 else min(lock_px, t1_val)
                if side > 0:
                    if lock_px > active_stop:
                        active_stop = lock_px
                else:
                    if lock_px < active_stop:
                        active_stop = lock_px
                pos = j + 1
                continue
            break
        return None

    for c in ckpts:
        i_ck = int(np.searchsorted(sec, c, side='right'))
        i_ck = min(i_ck, iend)
        if i_ck > cur_i:
            hit_res = _check_segment(cur_i, i_ck)
            if hit_res is not None:
                return hit_res
            cur_i = i_ck

        # Evaluate causal 1-min close at checkpoint c (using last tick <= c, strictly before next bar)
        idx_last = i_ck - 1
        if idx_last >= i_fill:
            close_c = float(px[idx_last])
            fav_c = side * (close_c - entry)
            if post_t1_override:
                if t1_reached:
                    if fav_c > peak_fav_pts:
                        peak_fav_pts = fav_c
                    lock_px = entry + side * (float(lock_frac) * peak_fav_pts)
                    if t1_floor:
                        lock_px = max(lock_px, t1_val) if side > 0 else min(lock_px, t1_val)
                    if side > 0:
                        if lock_px > active_stop:
                            active_stop = lock_px
                    else:
                        if lock_px < active_stop:
                            active_stop = lock_px
            else:
                if fav_c > peak_fav_pts:
                    peak_fav_pts = fav_c
                if peak_fav_pts >= float(trigger_pts):
                    just_triggered = False
                    if not triggered:
                        triggered = True
                        t_trigger = float(c)
                        just_triggered = True
                        s_since_trig = 0.0
                        prev_close_c = close_c
                    elif prev_close_c is not None:
                        s_since_trig += abs(close_c - prev_close_c)
                        prev_close_c = close_c

                    if mode == 'SIGMA_DELAYED_TRAIL':
                        if float(sigma_m) <= 0.0:
                            arm_ok = True
                        else:
                            sigma_elapsed = s_since_trig / float(d_pts)
                            arm_ok = lock_armed or (sigma_elapsed >= float(sigma_m) - 1e-12)
                    else:
                        arm_ok = float(c) >= t_trigger + eff_delay_s - 1e-9

                    if arm_ok:
                        if not lock_armed:
                            lock_armed = True
                            t_arm = float(c)
                        lock_px = entry + side * (float(lock_frac) * peak_fav_pts)
                        # Floor-preserving ratchet (cv-035): never loosen active_stop
                        if side > 0:
                            if lock_px > active_stop:
                                active_stop = lock_px
                        else:
                            if lock_px < active_stop:
                                active_stop = lock_px
                    elif be_floor_during_delay and (not just_triggered or mode == 'DELAYED_TRAIL'):
                        # s2 sensitivity: breakeven floor during delay window (entry + costs)
                        if (side > 0 and be_px > active_stop) or (side < 0 and be_px < active_stop):
                            active_stop = be_px
                            be_armed = True

    # Final segment from last checkpoint to iend
    if cur_i < iend:
        hit_res = _check_segment(cur_i, iend)
        if hit_res is not None:
            return hit_res

    j = min(iend, len(px) - 1)
    exit_px = float(px[j]) - side * slip
    return MFS._finalize_fill(
        sec, px, i_fill, j, side, entry, exit_px, fill_mode, 'TIME_EXPIRED',
        contracts=contracts,
        extra={'triggered': triggered, 't_trigger': t_trigger, 't_arm': t_arm, 'peak_fav_pts': peak_fav_pts, 'lock_armed': lock_armed},
    )


# ---------------------------------------------------------------------------
# Data Loading & Baseline Parity
# ---------------------------------------------------------------------------

def load_all_context(window_end=WINDOW_END):
    """Load fire_sim universe, causal B0, marketCalendar slow_b, VIX1D/VIX slow_a, and ADR20."""
    fires, all_days, us, bm, scm = OVN.load_fire_sim_universe(window_end=window_end)
    assert_non_sealed_and_pre_forward(fires['eff_session_date'], label='fire_sim_universe')
    if 't1_level' not in fires.columns:
        fp = SD.resolve_data_path('scratch/fire_sim/fires.parquet')
        t1_df = pd.read_parquet(fp, columns=['id', 't1_level']).drop_duplicates(subset=['id'])
        fires = fires.merge(t1_df, on='id', how='left')

    b0_taken, b0_reasons = T.simulate_book(
        fires, all_days, T.DEFAULT_CHAMPION_SPEC, us,
        sig_class_map=scm, blind_mask=bm, return_reasons=True,
    )
    fires['b0_taken'] = b0_taken
    fires['b0_reason'] = b0_reasons

    slow_b_set, slow_b_details = load_market_calendar_slow_b('2026-06-15', '2026-12-01')
    slow_a_map = load_vix1d_vix_bottom_tercile_by_session(all_days)

    ctx = OVN.load_causal_context_tables()
    lookups = OVN.build_causal_lookup_maps(ctx)
    adr_map = compute_causal_adr20_map(ctx['bars'])
    sorted_adr_dates = sorted(adr_map.keys())

    return {
        'fires': fires,
        'all_days': all_days,
        'us': us,
        'bm': bm,
        'scm': scm,
        'slow_b_set': slow_b_set,
        'slow_b_details': slow_b_details,
        'slow_a_map': slow_a_map,
        'ctx': ctx,
        'lookups': lookups,
        'adr_map': adr_map,
        'sorted_adr_dates': sorted_adr_dates,
    }


def build_j119_tick_baseline(ovn_rec):
    """Simulate J119's 65 OVN nights on tick parquets via scripts/msm/fire_sim.py."""
    rows = []
    band = FILLS.live_band(0.0)
    for r in ovn_rec.itertuples():
        d = str(r.eff_session_date)
        tsess = store.load_session(d, 'NQ')
        if tsess is None or len(tsess) == 0:
            raise RuntimeError(f'Missing tick parquet for J119 OVN night {d}')
        sec = tsess['sec'].values
        px = tsess['price'].values
        t_dec = 6.0 * 3600.0   # 00:00 ET = 6h after 18:00 ET
        t_close = 20.5 * 3600.0  # 14:30 ET = 20.5h after 18:00 ET
        side = int(r.dir_sign)
        # Market entry at 00:00 ET (wide zone so _resolve_entry enters immediately at first tick >= t_dec + slip)
        stop = float(r.entry_px) + side * FILLS.TICK - side * OVN.STOP_PTS_CALIBRATED
        res = simulate_timed_profit_lock(
            sec, px, t_dec, t_close, side, -1e9, 1e9, stop, band,
            rth=False, contracts=1, mode='BASELINE',
        )
        rows.append({
            'eff_session_date': d,
            'era': str(r.era),
            'dir_sign': side,
            'entry_px_j102': float(r.entry_px),
            'tick_filled': bool(res['filled']),
            'tick_entry': float(res['entry']),
            'tick_exit': float(res['exit']),
            'tick_y': float(res['dollars']),
            'tick_outcome': str(res['outcome']),
            'tick_t_entry': float(res['t_entry']),
            'tick_t_exit': float(res['t_exit']),
            'tick_mfe_pts': float(res['mfe_pts']),
            'tick_mae_pts': float(res['mae_pts']),
            'j119_bar_y': float(r.y),
            'j119_bar_exit_why': str(r.exit_why_slip),
        })
    return pd.DataFrame(rows)


def run_parity_checks(data):
    """Step 1: Verify 0 mismatches vs fire_sim_outcomes, unified_account B0, and J119 reconstruction."""
    fires = data['fires']
    all_days = data['all_days']
    bm = data['bm']
    scm = data['scm']

    # 1. fire_sim_outcomes.parquet parity
    p_out = SD.resolve_data_path('scratch/fire_sim/fire_sim_outcomes.parquet')
    fso = pd.read_parquet(p_out, columns=['id', 'dollars_LIVE'])
    m = fires[['id', 'dollars_LIVE']].merge(fso, on='id', how='inner', suffixes=('_f', '_p'))
    diff_fso = int((np.abs(m['dollars_LIVE_f'].fillna(0.0) - m['dollars_LIVE_p'].fillna(0.0)) > 1e-6).sum())

    # 2. unified_account B0 vs flip_stale_engine BASELINE parity
    tick_cache = FSE.TickSessionCache()
    records = FSE.prepare_fire_records(fires, tick_cache)
    day_mask, day_reasons = T._compute_day_gate_and_reasons(fires, all_days, 's2', None)
    # Apply prop_risk_limit as in DEFAULT_CHAMPION_SPEC
    prop_lim = T.DEFAULT_CHAMPION_SPEC.get('prop_risk_limit')
    if prop_lim is not None:
        udirs = fires['unit_dir'].astype(str).values
        dates = fires['eff_session_date'].astype(str).values
        for i in range(len(fires)):
            st = data['us'].get((udirs[i], dates[i]))
            if st and st['p95_loss'] > float(prop_lim):
                if day_mask[i]:
                    day_mask[i] = False
                    day_reasons[i] = 'PROP_RISK_CAP'
    sig_cls = [scm.get(int(fid), 'NEUTRAL') for fid in fires['id'].astype(int).values]
    b0_fse_taken = np.zeros(len(fires), dtype=bool)
    b0_fse_pnl = np.zeros(len(fires), dtype=float)
    n = len(fires)
    s_i = 0
    while s_i < n:
        d = records[s_i]['eff_d']
        e_i = s_i + 1
        while e_i < n and records[e_i]['eff_d'] == d:
            e_i += 1
        tk, epnl, _, _, _, _ = FSE.simulate_session(
            records, s_i, e_i, day_mask, day_reasons, bm, sig_cls,
            tick_cache, None, mode='BASELINE',
            use_offday=True, allow_demoted=False, exempt_frozen=True,
            dll=T.DAILY_LOSS_LIMIT_USD,
        )
        b0_fse_taken[s_i:e_i] = tk
        b0_fse_pnl[s_i:e_i] = epnl
        s_i = e_i

    diff_b0_taken = int((fires['b0_taken'].values != b0_fse_taken).sum())
    b0_t_pnl = np.where(fires['b0_taken'].values, fires['y'].values, 0.0)
    diff_b0_pnl = int((np.abs(b0_t_pnl - b0_fse_pnl) > 1e-6).sum())

    # 3. J119 reconstruction & tick parity
    ovn_rec = OVN.reconstruct_non_sealed_ovn_orderflow(data['ctx'], data['lookups'], end_date=WINDOW_END)
    assert_non_sealed_and_pre_forward(ovn_rec['eff_session_date'], label='j119_ovn')
    j119_base = build_j119_tick_baseline(ovn_rec)
    # Also verify simulate_timed_profit_lock(BASELINE) == fire_sim.simulate_timed_fire on every J119 night
    band = FILLS.live_band(0.0)
    diff_msm = 0
    for r in ovn_rec.itertuples():
        d = str(r.eff_session_date)
        tsess = store.load_session(d, 'NQ')
        side = int(r.dir_sign)
        stop = float(r.entry_px) + side * FILLS.TICK - side * OVN.STOP_PTS_CALIBRATED
        r1 = MFS.simulate_timed_fire(tsess['sec'].values, tsess['price'].values, 6.0 * 3600.0, 20.5 * 3600.0, side, -1e9, 1e9, stop, band, rth=False)
        r2 = simulate_timed_profit_lock(tsess['sec'].values, tsess['price'].values, 6.0 * 3600.0, 20.5 * 3600.0, side, -1e9, 1e9, stop, band, rth=False, mode='BASELINE')
        if abs(float(r1['dollars']) - float(r2['dollars'])) > 1e-6 or r1['outcome'] != r2['outcome']:
            diff_msm += 1

    # 4. fire_sim TIMED_STOP_EXPIRY baseline parity vs fire_sim_outcomes
    timed = fires[fires['sim_exit_model'].astype(str) == 'TIMED_STOP_EXPIRY'].copy()
    diff_timed = 0
    for r in timed.itertuples():
        if not bool(r.filled_LIVE):
            continue
        d = str(r.session_date)
        tsess = store.load_session(d, 'NQ')
        if tsess is None:
            continue
        open_us = store.session_open_utc_us(d)
        t_dec_s = FSE._ts_to_session_sec(r.fired_at, open_us)
        t_exp_s = FSE._ts_to_session_sec(r.expires_at, open_us) if pd.notna(r.expires_at) else MFS.session_close_sec(d)
        rth = str(r.session) == 'RTH'
        t_close_s = min(t_exp_s, float(store.RTH_CLOSE_S)) if rth else min(t_exp_s, float(MFS.session_close_sec(d)))
        e_lo, e_hi = FSE.entry_bounds_for_row(r)
        side = 1 if int(r.is_long) == 1 else -1
        delay_s = float(r.delay_s_LIVE) if pd.notna(r.delay_s_LIVE) else 15.0
        res = simulate_timed_profit_lock(
            tsess['sec'].values, tsess['price'].values,
            t_dec_s, t_close_s, side, e_lo, e_hi, float(r.stop_level),
            FILLS.live_band(delay_s), rth=rth, mode='BASELINE',
        )
        if abs(float(res['dollars']) - float(r.dollars_LIVE)) > 1e-4:
            diff_timed += 1

    parity = {
        'fire_sim_outcomes_mismatches': diff_fso,
        'b0_taken_mismatches': diff_b0_taken,
        'b0_pnl_mismatches': diff_b0_pnl,
        'j119_count': len(ovn_rec),
        'j119_pre_seal': int((ovn_rec['era'] == 'PRE_SEAL').sum()),
        'j119_post_seal': int((ovn_rec['era'] == 'POST_SEAL').sum()),
        'j119_msm_baseline_mismatches': diff_msm,
        'timed_stop_expiry_count': len(timed),
        'timed_stop_expiry_tick_mismatches': diff_timed,
    }
    print('=== STEP 1: BASELINE PARITY ===')
    print(json.dumps(parity, indent=2))
    assert diff_fso == 0 and diff_b0_taken == 0 and diff_b0_pnl == 0 and diff_msm == 0 and diff_timed == 0, f'Parity failed: {parity}'
    return parity


# ---------------------------------------------------------------------------
# Part A: Slow-Day Day Lock
# ---------------------------------------------------------------------------

def compute_b0_session_peaks(fires):
    """Compute realized B0 daily peak (max cumulative closed B0 P&L during session, >= 0) per session."""
    b0 = fires[fires['b0_taken']].copy()
    b0['_exit_ns'] = pd.to_datetime(b0['exit_abs']).values.astype('datetime64[ns]').astype(np.int64)
    b0['_fired_ns'] = pd.to_datetime(b0['fired_ts']).values.astype('datetime64[ns]').astype(np.int64)
    peaks = {}
    for d, g in b0.groupby(b0['eff_session_date'].astype(str), sort=True):
        g = g.sort_values(['_exit_ns', '_fired_ns', 'id'], kind='mergesort')
        cum = 0.0
        pk = 0.0
        for y in g['y'].values.astype(float):
            cum += y
            if cum > pk:
                pk = cum
        peaks[d] = pk
    return peaks


def compute_causal_peak_thresholds(all_days, peaks_by_day, min_history=MIN_HISTORY_SESSIONS, window=TRAILING_SESSIONS):
    """Causal trailing-60-session P50/P75/P90 of B0 realized daily peaks (strictly prior sessions)."""
    out = {}
    vals = [float(peaks_by_day.get(d, 0.0)) for d in all_days]
    for i, d in enumerate(all_days):
        hist = vals[max(0, i - window):i]
        if len(hist) >= min_history:
            out[d] = {
                'p50': float(np.percentile(hist, 50)),
                'p75': float(np.percentile(hist, 75)),
                'p90': float(np.percentile(hist, 90)),
            }
        else:
            out[d] = {'p50': None, 'p75': None, 'p90': None}
    return out


def compute_part_a_blind_counts(data):
    """Step 3a: Outcome-blind counts for Part A (slow days, eligible slow days, triggers with later fires)."""
    fires = data['fires']
    all_days = data['all_days']
    slow_a = {d for d in all_days if data['slow_a_map'].get(d, False)}
    slow_b = {d for d in all_days if d in data['slow_b_set']}
    slow_union = slow_a | slow_b
    eligible_days = set(all_days[MIN_HISTORY_SESSIONS:])
    elig_slow = sorted(slow_union & eligible_days)

    peaks = compute_b0_session_peaks(fires)
    thresh = compute_causal_peak_thresholds(all_days, peaks)

    # Check how many eligible slow days cross P50 / P75 / P90 (realized) with >= 1 later non-AMT_TELL B0 fire
    b0 = fires[fires['b0_taken']].copy()
    b0['_exit_ns'] = pd.to_datetime(b0['exit_abs']).values.astype('datetime64[ns]').astype(np.int64)
    b0['_fired_ns'] = pd.to_datetime(b0['fired_ts']).values.astype('datetime64[ns]').astype(np.int64)
    b0['_is_tell'] = b0['setup_type'].astype(str).apply(T.is_exempt_frozen_setup)

    counts = {q: {'hit': 0, 'hit_with_later_fire': 0} for q in ('p50', 'p75', 'p90')}
    for d in elig_slow:
        g = b0[b0['eff_session_date'].astype(str) == d].sort_values(['_fired_ns', 'id'], kind='mergesort')
        if len(g) == 0:
            continue
        # Walk trades chronologically
        events_exit = sorted(zip(g['_exit_ns'].values, g['y'].values.astype(float)))
        for q in ('p50', 'p75', 'p90'):
            thr = thresh[d][q]
            if thr is None:
                continue
            cum = 0.0
            trig_ns = None
            for ex_ns, y in events_exit:
                cum += y
                if cum >= thr:
                    trig_ns = ex_ns
                    break
            if trig_ns is not None:
                counts[q]['hit'] += 1
                later = g[(g['_fired_ns'] > trig_ns) & (~g['_is_tell'])]
                if len(later) > 0:
                    counts[q]['hit_with_later_fire'] += 1

    return {
        'total_sessions': len(all_days),
        'slow_a_count': len(slow_a),
        'slow_b_count': len(slow_b),
        'slow_b_dates': sorted(slow_b),
        'slow_a_or_b_count': len(slow_union),
        'eligible_post_warmup_slow': len(elig_slow),
        'trigger_counts_on_eligible_slow': counts,
    }


def simulate_part_a_book(
    fires,
    all_days,
    us,
    bm,
    scm,
    slow_days_set,
    thresh_map,
    quant='p75',
    arm='STOP_NEW_ONLY',
    all_days_mode=False,
    tick_cache=None,
    records=None,
    mtm_bars_by_day=None,
):
    """Simulate B0 with slow-day (or all-days) day lock and full hr-073 cascade via flip_stale_engine."""
    if tick_cache is None:
        tick_cache = FSE.TickSessionCache()
    if records is None:
        records = FSE.prepare_fire_records(fires, tick_cache)

    day_mask, day_reasons = T._compute_day_gate_and_reasons(fires, all_days, 's2', None)
    prop_lim = T.DEFAULT_CHAMPION_SPEC.get('prop_risk_limit')
    if prop_lim is not None:
        udirs = fires['unit_dir'].astype(str).values
        dates = fires['eff_session_date'].astype(str).values
        for i in range(len(fires)):
            st = us.get((udirs[i], dates[i]))
            if st and st['p95_loss'] > float(prop_lim) and day_mask[i]:
                day_mask[i] = False
                day_reasons[i] = 'PROP_RISK_CAP'
    sig_cls = [scm.get(int(fid), 'NEUTRAL') for fid in fires['id'].astype(int).values]

    n = len(fires)
    taken = np.zeros(n, dtype=bool)
    eff_pnl = np.zeros(n, dtype=float)
    reasons = np.full(n, 'TAKEN', dtype=object)
    lock_blocked = np.zeros(n, dtype=bool)
    lock_flattened = np.zeros(n, dtype=bool)
    triggered_days = []

    # Group by session
    s_i = 0
    while s_i < n:
        d = records[s_i]['eff_d']
        e_i = s_i + 1
        while e_i < n and records[e_i]['eff_d'] == d:
            e_i += 1

        thr = (thresh_map.get(d) or {}).get(quant)
        active_day = (thr is not None) and (all_days_mode or (d in slow_days_set))

        if not active_day:
            tk, epnl, rsn, _, _, _ = FSE.simulate_session(
                records, s_i, e_i, day_mask, day_reasons, bm, sig_cls,
                tick_cache, None, mode='BASELINE',
                use_offday=True, allow_demoted=False, exempt_frozen=True,
                dll=T.DAILY_LOSS_LIMIT_USD,
            )
            taken[s_i:e_i] = tk
            eff_pnl[s_i:e_i] = epnl
            reasons[s_i:e_i] = rsn
            s_i = e_i
            continue

        # Active lock session: simulate causally with day lock
        m = e_i - s_i
        tk = np.zeros(m, dtype=bool)
        epnl = np.zeros(m, dtype=float)
        rsn = np.full(m, 'TAKEN', dtype=object)
        sess_heap = []
        sess_realized = 0.0
        unit_pending = defaultdict(list)
        unit_resolved = defaultdict(list)
        open_trades = []
        locked = False
        lock_trig_ns = None

        # Precompute 1-min bar closes for MTM if FLAT_AND_STOP_NEW
        bars_d = mtm_bars_by_day.get(d) if (arm == 'FLAT_AND_STOP_NEW' and mtm_bars_by_day is not None) else None

        def _check_mtm_trigger(up_to_ns):
            nonlocal locked, lock_trig_ns
            if locked or arm != 'FLAT_AND_STOP_NEW' or bars_d is None or len(open_trades) == 0:
                return
            # Check causal 1-min checkpoints between last_check and up_to_ns
            # Find earliest open trade entry
            min_ent = min(ot['et_entry_ns'] for ot in open_trades if not ot['closed'])
            b_sub = bars_d[(bars_d['end_ns'] > min_ent) & (bars_d['end_ns'] <= up_to_ns)]
            for b_row in b_sub.itertuples():
                c_ns = int(b_row.end_ns)
                # Realized up to c_ns
                real_c = sess_realized + sum(ot['eff_y'] for ot in open_trades if ot['closed'] and ot['et_exit_ns'] < c_ns)
                # Open MTM of trades open at c_ns
                mtm_c = 0.0
                for ot in open_trades:
                    if not ot['closed'] and ot['et_entry_ns'] <= c_ns < ot['et_exit_ns']:
                        mtm_c += ot['dir_sign'] * (float(b_row.close) - ot['entry_px']) * 2.0 - 2.0
                if real_c + mtm_c >= thr:
                    locked = True
                    lock_trig_ns = c_ns
                    # Flatten all open non-AMT_TELL trades at next bar open (c_ns + 60s? Wait: b_row.end_ns is bar close = next bar open!)
                    exit_bar_ns = c_ns
                    for ot in open_trades:
                        if not ot['closed'] and not ot['rec']['is_exempt_tell'] and ot['et_entry_ns'] <= c_ns < ot['et_exit_ns']:
                            new_y, new_et_ex, new_bk_ex, _, modified = tick_cache.resim_exit(ot['rec'], exit_bar_ns)
                            if modified:
                                loc_ot = ot['idx'] - s_i
                                epnl[loc_ot] = new_y
                                ot['eff_y'] = new_y
                                ot['et_exit_ns'] = new_et_ex
                                ot['book_exit_ns'] = new_bk_ex
                                ot['closed'] = True
                                lock_flattened[ot['idx']] = True
                    break

        for i in range(s_i, e_i):
            loc = i - s_i
            rec = records[i]
            t_f = rec['fired_ns']
            u = rec['unit_dir']

            if arm == 'FLAT_AND_STOP_NEW' and not locked:
                _check_mtm_trigger(t_f)

            while sess_heap and sess_heap[0][0] < t_f:
                ex_ns, _, p_pnl, idx_p = heapq.heappop(sess_heap)
                sess_realized += p_pnl
                if not locked and sess_realized >= thr:
                    locked = True
                    lock_trig_ns = ex_ns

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
                    for _, _, sc, _ in newly:
                        if sc != 'NEUTRAL':
                            unit_resolved[u].append(sc)

            if bm[i]:
                rsn[loc] = 'MASKED_BLIND'
                continue
            if rec['is_demoted']:
                rsn[loc] = 'DEMOTED'
                continue
            if rec['is_exempt_tell']:
                if sess_realized <= -float(T.DAILY_LOSS_LIMIT_USD):
                    rsn[loc] = 'DLL_1K'
                    continue
                tk[loc] = True
                epnl[loc] = rec['orig_y']
                rsn[loc] = 'EXEMPT_FROZEN'
                heapq.heappush(sess_heap, (rec['orig_book_exit_ns'], rec['id'], rec['orig_y'], i))
                continue

            b0_ok = bool(day_mask[i])
            b0_rsn = None if b0_ok else str(day_reasons[i])
            if b0_ok:
                res_u = unit_resolved[u]
                first_two = res_u[:2]
                n_loss = sum(1 for sc in res_u if sc in ('FAIR-FIGHT', 'RUN_OVER'))
                if n_loss >= 2 or ('RUN_OVER' in first_two):
                    b0_ok = False
                    b0_rsn = 'OFF_FOR_DAY'
            if b0_ok and sess_realized <= -float(T.DAILY_LOSS_LIMIT_USD):
                b0_ok = False
                b0_rsn = 'DLL_1K'
            if b0_ok and locked:
                b0_ok = False
                b0_rsn = 'SLOW_DAY_LOCK'
                lock_blocked[i] = True

            if not b0_ok:
                rsn[loc] = b0_rsn
                continue

            tk[loc] = True
            epnl[loc] = rec['orig_y']
            rsn[loc] = 'TAKEN'
            if rec['filled']:
                ot = {
                    'idx': i, 'rec': rec, 'entry_px': rec['entry_px'], 'dir_sign': rec['dir_sign'],
                    'et_entry_ns': rec['et_entry_ns'], 'et_exit_ns': rec['et_exit_ns'],
                    'book_exit_ns': rec['orig_book_exit_ns'], 'eff_y': rec['orig_y'], 'closed': False,
                }
                open_trades.append(ot)
                heapq.heappush(sess_heap, (rec['orig_book_exit_ns'], rec['id'], rec['orig_y'], i))
            sc_orig = sig_cls[i]
            if sc_orig != 'NEUTRAL':
                unit_pending[u].append((rec['orig_book_exit_ns'], rec['id'], sc_orig, i))

        if locked:
            triggered_days.append(d)

        taken[s_i:e_i] = tk
        eff_pnl[s_i:e_i] = epnl
        reasons[s_i:e_i] = rsn
        s_i = e_i

    return {
        'taken': taken,
        'eff_pnl': eff_pnl,
        'reasons': reasons,
        'lock_blocked': lock_blocked,
        'lock_flattened': lock_flattened,
        'triggered_days': triggered_days,
    }


def run_part_a(data):
    """Run Part A (slow-day day lock) screen, controls, placebos, cascades, and prop pass race."""
    fires = data['fires']
    all_days = data['all_days']
    us = data['us']
    bm = data['bm']
    scm = data['scm']

    slow_a = {d for d in all_days if data['slow_a_map'].get(d, False)}
    slow_b = {d for d in all_days if d in data['slow_b_set']}
    slow_union = slow_a | slow_b
    eligible_days = set(all_days[MIN_HISTORY_SESSIONS:])
    elig_slow = sorted(slow_union & eligible_days)

    peaks = compute_b0_session_peaks(fires)
    thresh = compute_causal_peak_thresholds(all_days, peaks)

    # Precompute 1-min bars by session for FLAT_AND_STOP_NEW
    bars = data['ctx']['bars'].copy()
    bars = bars[bars['eff_d'].isin(all_days)].copy()
    bars['end_ns'] = (pd.to_datetime(bars['ts']) + pd.Timedelta(minutes=1)).values.astype('datetime64[ns]').astype(np.int64)
    mtm_bars_by_day = {d: g.sort_values('end_ns') for d, g in bars.groupby('eff_d')}

    tick_cache = FSE.TickSessionCache()
    records = FSE.prepare_fire_records(fires, tick_cache)

    b0_pnl = np.where(fires['b0_taken'].values, fires['y'].values, 0.0)
    b0_daily = pd.Series(b0_pnl).groupby(fires['eff_session_date'].astype(str)).sum().reindex(all_days, fill_value=0.0)

    def _eval_arm(arm_res, label):
        pnl = arm_res['eff_pnl']
        daily = pd.Series(pnl).groupby(fires['eff_session_date'].astype(str)).sum().reindex(all_days, fill_value=0.0)
        delta_daily = daily - b0_daily
        h1_days = [d for d in all_days if d <= H1_END]
        h2_days = [d for d in all_days if d >= H2_START]

        # Day-blocked CI on delta_daily
        ci_all = day_blocked_stats(all_days, delta_daily.values, seed=SEED_A)
        ci_h1 = day_blocked_stats(h1_days, delta_daily.loc[h1_days].values, seed=SEED_A + 1)
        ci_h2 = day_blocked_stats(h2_days, delta_daily.loc[h2_days].values, seed=SEED_A + 2)

        # Max trailing DD & prop eval
        eq = daily.cumsum()
        max_dd = float((eq - eq.cummax()).min())
        b0_eq = b0_daily.cumsum()
        b0_max_dd = float((b0_eq - b0_eq.cummax()).min())

        # Pass race
        pr = PR.race(daily.values, n_paths=10000, horizon_days=250, block_days=5,
                     floor=PR.ACCOUNT_FLOOR, target=PR.ACCOUNT_TARGET, seed=SEED_A)
        pr_b0 = PR.race(b0_daily.values, n_paths=10000, horizon_days=250, block_days=5,
                        floor=PR.ACCOUNT_FLOOR, target=PR.ACCOUNT_TARGET, seed=SEED_A)

        # Prop eval (tournament.simulate_prop_eval)
        f_tmp = fires.copy()
        f_tmp['y'] = arm_res['eff_pnl']
        pe = T.simulate_prop_eval(f_tmp, arm_res['taken'])
        pe_b0 = T.simulate_prop_eval(fires, fires['b0_taken'].values)

        # Cascade & overlap
        b0_rsn = fires['b0_reason'].astype(str).values
        arm_rsn = arm_res['reasons']
        blocked_mask = arm_res['lock_blocked']
        flat_mask = arm_res['lock_flattened']
        rth_mask = (fires['session'].astype(str) == 'RTH').values

        # Jackknife over triggered days
        jk_deltas = []
        for td in arm_res['triggered_days']:
            jk_deltas.append(float(delta_daily.drop(index=td).sum()))

        return {
            'label': label,
            'n_triggered_days': len(arm_res['triggered_days']),
            'triggered_days': arm_res['triggered_days'],
            'total_pnl': round(float(daily.sum()), 2),
            'b0_total_pnl': round(float(b0_daily.sum()), 2),
            'delta_pnl': round(float(delta_daily.sum()), 2),
            'h1_delta': round(float(delta_daily.loc[h1_days].sum()), 2),
            'h2_delta': round(float(delta_daily.loc[h2_days].sum()), 2),
            'ci80_day_delta': ci_all['ci80_day'],
            'ci95_day_delta': ci_all['ci95_day'],
            'p_two_day_delta': ci_all['p_two'],
            'max_dd': round(max_dd, 2),
            'b0_max_dd': round(b0_max_dd, 2),
            'dd_reduction': round(max_dd - b0_max_dd, 2),
            'pass_race_p_pass': round(pr['p_pass'], 4),
            'pass_race_b0_p_pass': round(pr_b0['p_pass'], 4),
            'prop_eval_passes': pe['passes'],
            'prop_eval_busts': pe['busts'],
            'prop_eval_b0_passes': pe_b0['passes'],
            'prop_eval_b0_busts': pe_b0['busts'],
            'trades_blocked': int(blocked_mask.sum()),
            'trades_blocked_rth': int((blocked_mask & rth_mask).sum()),
            'trades_blocked_glx': int((blocked_mask & ~rth_mask).sum()),
            'trades_flattened': int(flat_mask.sum()),
            'cascade_added_back': int((~fires['b0_taken'].values & arm_res['taken']).sum()),
            'jackknife_min_delta': round(min(jk_deltas), 2) if jk_deltas else round(float(delta_daily.sum()), 2),
            'jackknife_max_delta': round(max(jk_deltas), 2) if jk_deltas else round(float(delta_daily.sum()), 2),
        }

    # Primary arms (counted: 2 tests)
    res_stop_new = simulate_part_a_book(fires, all_days, us, bm, scm, slow_union, thresh, quant='p75', arm='STOP_NEW_ONLY', tick_cache=tick_cache, records=records)
    res_flat = simulate_part_a_book(fires, all_days, us, bm, scm, slow_union, thresh, quant='p75', arm='FLAT_AND_STOP_NEW', tick_cache=tick_cache, records=records, mtm_bars_by_day=mtm_bars_by_day)

    # All-days control (row-175 failure check)
    res_all_stop = simulate_part_a_book(fires, all_days, us, bm, scm, slow_union, thresh, quant='p75', arm='STOP_NEW_ONLY', all_days_mode=True, tick_cache=tick_cache, records=records)
    res_all_flat = simulate_part_a_book(fires, all_days, us, bm, scm, slow_union, thresh, quant='p75', arm='FLAT_AND_STOP_NEW', all_days_mode=True, tick_cache=tick_cache, records=records, mtm_bars_by_day=mtm_bars_by_day)

    # Uncounted descriptive sensitivity (P50 / P90)
    res_p50 = simulate_part_a_book(fires, all_days, us, bm, scm, slow_union, thresh, quant='p50', arm='STOP_NEW_ONLY', tick_cache=tick_cache, records=records)
    res_p90 = simulate_part_a_book(fires, all_days, us, bm, scm, slow_union, thresh, quant='p90', arm='STOP_NEW_ONLY', tick_cache=tick_cache, records=records)

    eval_stop = _eval_arm(res_stop_new, 'A1_SLOW_STOP_NEW_P75')
    eval_flat = _eval_arm(res_flat, 'A2_SLOW_FLAT_AND_STOP_P75')
    eval_all_stop = _eval_arm(res_all_stop, 'CTRL_ALL_DAYS_STOP_NEW_P75')
    eval_all_flat = _eval_arm(res_all_flat, 'CTRL_ALL_DAYS_FLAT_P75')
    eval_p50 = _eval_arm(res_p50, 'DESC_SLOW_STOP_NEW_P50')
    eval_p90 = _eval_arm(res_p90, 'DESC_SLOW_STOP_NEW_P90')

    # Matched-count random-stop placebo on eligible slow days (1,000 draws)
    n_acted = max(1, eval_stop['n_triggered_days'])
    b0_df = fires[fires['b0_taken']].copy()
    b0_df['_is_tell'] = b0_df['setup_type'].astype(str).apply(T.is_exempt_frozen_setup)
    b0_df['_exit_ns'] = pd.to_datetime(b0_df['exit_abs']).values.astype('datetime64[ns]').astype(np.int64)
    b0_df['_fired_ns'] = pd.to_datetime(b0_df['fired_ts']).values.astype('datetime64[ns]').astype(np.int64)
    slow_candidates = {}
    for d in elig_slow:
        g = b0_df[(b0_df['eff_session_date'].astype(str) == d) & (~b0_df['_is_tell'])]
        if len(g) >= 2:
            # Possible stop times = exit_ns of non-last trades
            slow_candidates[d] = sorted(g['_exit_ns'].values[:-1].tolist())
    cand_days = sorted(slow_candidates.keys())
    rng = np.random.default_rng(SEED_A)
    placebo_deltas = []
    if len(cand_days) >= n_acted:
        for _ in range(N_PLACEBO_A):
            picked = rng.choice(cand_days, size=n_acted, replace=False)
            dlt = 0.0
            for d in picked:
                t_stop = rng.choice(slow_candidates[d])
                g = b0_df[(b0_df['eff_session_date'].astype(str) == d) & (~b0_df['_is_tell']) & (b0_df['_fired_ns'] > t_stop)]
                dlt -= float(g['y'].sum())
            placebo_deltas.append(dlt)
    p_placebo_stop = float((np.array(placebo_deltas) >= eval_stop['delta_pnl']).mean()) if placebo_deltas else 1.0
    p_placebo_flat = float((np.array(placebo_deltas) >= eval_flat['delta_pnl']).mean()) if placebo_deltas else 1.0

    # MDE calculation on 24 eligible slow days
    b0_sd_day = float(b0_daily.std(ddof=1))
    mde_per_trig = round(2.80 * b0_sd_day / math.sqrt(max(1, n_acted)), 2)

    return {
        'eligible_slow_days': len(elig_slow),
        'b0_daily_sd': round(b0_sd_day, 2),
        'mde_80pct_per_triggered_day': mde_per_trig,
        'primary_arms': [eval_stop, eval_flat],
        'controls': [eval_all_stop, eval_all_flat],
        'descriptive_sensitivity': [eval_p50, eval_p90],
        'placebo_random_stop_slow_days': {
            'n_draws': len(placebo_deltas),
            'n_acted_matched': n_acted,
            'mean_delta': round(float(np.mean(placebo_deltas)), 2) if placebo_deltas else None,
            'p_stop_new_beats_placebo': round(p_placebo_stop, 4),
            'p_flat_beats_placebo': round(p_placebo_flat, 4),
        },
        'holm_primary_p': holm_adjust([eval_stop['p_two_day_delta'], eval_flat['p_two_day_delta']]),
    }


# ---------------------------------------------------------------------------
# Part B: Per-Trade Trailing Profit Lock
# ---------------------------------------------------------------------------

def reconstruct_price_scaled_ovn(ctx, lookups, end_date=WINDOW_END):
    """Secondary OVN population: leg size = 0.25% of prior-day close (price-scaled, hr-003)."""
    bars = ctx['bars']
    excluded = OVN._nq_roll_week_dates()
    ts_s = bars['ts']
    iso_dates = ts_s.dt.date.astype(str).values
    hm_arr = (ts_s.dt.hour * 60 + ts_s.dt.minute).values
    eff_arr = bars['eff_d'].values
    opens = bars['open'].values
    highs = bars['high'].values
    lows = bars['low'].values
    closes = bars['close'].values
    bids = bars['bid_volume'].values
    asks = bars['ask_volume'].values

    # Prior RTH close per date
    rth_bars = bars[(hm_arr >= 570) & (hm_arr < 960)]
    rth_close_by_d = rth_bars.groupby(rth_bars['ts'].dt.date.astype(str))['close'].last().to_dict()
    sorted_rth_d = sorted(rth_close_by_d.keys())

    idx_by_day = defaultdict(list)
    for i, d in enumerate(eff_arr):
        idx_by_day[str(d)].append(i)

    rows = []
    for t_day in sorted(idx_by_day.keys()):
        if t_day < '2023-03-07' or t_day > end_date or (SEALED_START <= t_day <= SEALED_END) or t_day in excluded:
            continue
        k_prev = int(np.searchsorted(sorted_rth_d, t_day, side='left')) - 1
        if k_prev < 0:
            continue
        prev_close = float(rth_close_by_d[sorted_rth_d[k_prev]])
        r_scaled = 0.0025 * prev_close  # 0.25% of prior close (~65pt at 26,000, ~32pt at 12,800)

        idxs = idx_by_day[t_day]
        rth_idxs = [i for i in idxs if iso_dates[i] == t_day and 570 <= hm_arr[i] < 960]
        ov_idxs = [i for i in idxs if (iso_dates[i] < t_day and hm_arr[i] >= 1080) or (iso_dates[i] == t_day and hm_arr[i] < 570)]
        if len(rth_idxs) < 300 or len(ov_idxs) < 100:
            continue

        def min6(i):
            return (hm_arr[i] - 1080) if iso_dates[i] < t_day else (360 + hm_arr[i])

        ov_idxs.sort(key=min6)
        ov_mins = [min6(i) for i in ov_idxs]
        bars12_idx = [i for i, m in zip(ov_idxs, ov_mins) if m <= 360]
        legs = OVN.detect_rotation_legs([highs[i] for i in bars12_idx], [lows[i] for i in bars12_idx], r_scaled)
        if len(legs) < OVN.OVN_MIN_LEGS:
            continue

        bars9_idx = [i for i, m in zip(ov_idxs, ov_mins) if m <= 180]
        if len(bars9_idx) < 5:
            continue
        ask_sum = float(sum(asks[i] for i in bars9_idx))
        bid_sum = float(sum(bids[i] for i in bars9_idx))
        tot_vol = ask_sum + bid_sum
        share9pm = (ask_sum / tot_vol) if tot_vol > 0 else 0.5
        direction = 1 if share9pm > 0.5 else -1

        after12_idx = [i for i, m in zip(ov_idxs, ov_mins) if m >= 360]
        if not after12_idx:
            continue
        entry_i = after12_idx[0]
        entry_px_j102 = float(opens[entry_i])
        era = 'PRE_SEAL' if t_day < SEALED_START else 'POST_SEAL'
        rows.append({
            'eff_session_date': t_day,
            'era': era,
            'dir_sign': direction,
            'legs_12am': len(legs),
            'r_scaled_pts': round(r_scaled, 2),
            'entry_px': entry_px_j102,
        })

    rdf = pd.DataFrame(rows).sort_values('eff_session_date').reset_index(drop=True)
    if len(rdf) > 0:
        assert_non_sealed_and_pre_forward(rdf['eff_session_date'], label='price_scaled_ovn')
    return rdf


def build_firesim_timed_specs(sub):
    """fire_sim TIMED_STOP_EXPIRY rows -> simulate_timed_profit_lock specs (J138; shared with b0_live_parity.py, hr-022)."""
    specs = []
    for r in sub.itertuples():
        d = str(r.session_date)
        open_us = store.session_open_utc_us(d)
        t_dec_s = FSE._ts_to_session_sec(r.fired_at, open_us)
        t_exp_s = FSE._ts_to_session_sec(r.expires_at, open_us) if pd.notna(r.expires_at) else MFS.session_close_sec(d)
        rth = str(r.session) == 'RTH'
        t_close_s = min(t_exp_s, float(store.RTH_CLOSE_S)) if rth else min(t_exp_s, float(MFS.session_close_sec(d)))
        e_lo, e_hi = FSE.entry_bounds_for_row(r)
        side = 1 if int(r.is_long) == 1 else -1
        delay_s = float(r.delay_s_LIVE) if pd.notna(r.delay_s_LIVE) else 15.0
        risk_pts = abs(float(r.entry_LIVE) - float(r.stop_level))
        specs.append({
            'fire_id': int(r.id),
            'fire_idx': int(r.Index),
            'session_date': d,
            'eff_d': str(r.eff_session_date),
            't_dec': t_dec_s,
            't_close': t_close_s,
            'side': side,
            'entry_lo': e_lo,
            'entry_hi': e_hi,
            'entry_px_raw': float(r.entry_LIVE),
            'stop': float(r.stop_level),
            'delay_s': delay_s,
            'rth': rth,
            'risk_pts': risk_pts,
            'era': 'H1' if str(r.eff_session_date) <= H1_END else 'H2',
        })
    return specs


def run_part_b_population(pop_name, trades_spec, adr_map, sorted_adr_dates, run_placebos=True):
    """Evaluate Part B (k, f) grid + ADR20 arm (if applicable) + controls on a tick-level population."""
    # trades_spec: list of dicts with session_date, eff_d, t_dec, t_close, side, entry_lo, entry_hi, stop, delay_s, rth, risk_pts, era
    band_cache = {}
    base_res = []
    # Group by session_date to load tick parquet once per session (hr-028)
    by_sess = defaultdict(list)
    for idx, tr in enumerate(trades_spec):
        by_sess[tr['session_date']].append((idx, tr))

    def _run_config(trigger_fn, lock_frac, mode='TRAIL_LOCK', landmark_s=None, delay_s=0.0, be_floor=False):
        out = [None] * len(trades_spec)
        for sess_d, items in sorted(by_sess.items()):
            tsess = store.load_session(sess_d, 'NQ')
            if tsess is None or len(tsess) == 0:
                continue
            sec = tsess['sec'].values
            px = tsess['price'].values
            for idx, tr in items:
                band = band_cache.setdefault(tr['delay_s'], FILLS.live_band(tr['delay_s']))
                trig_pts = trigger_fn(tr) if trigger_fn is not None else None
                if mode in ('TRAIL_LOCK', 'DELAYED_TRAIL') and (trig_pts is None or tr['risk_pts'] < MIN_RISK_PTS):
                    m_eff = 'BASELINE'
                else:
                    m_eff = mode
                res = simulate_timed_profit_lock(
                    sec, px, tr['t_dec'], tr['t_close'], tr['side'],
                    tr['entry_lo'], tr['entry_hi'], tr['stop'], band,
                    rth=tr['rth'], contracts=1,
                    trigger_pts=trig_pts, lock_frac=lock_frac,
                    mode=m_eff, landmark_s=landmark_s, risk_pts=tr['risk_pts'],
                    t1=tr.get('t1'), delay_s=delay_s, be_floor_during_delay=be_floor,
                )
                out[idx] = res
        return out

    base_res = _run_config(None, None, mode='BASELINE')
    valid_idx = [i for i, r in enumerate(base_res) if r is not None and r['filled']]
    dates_v = [trades_spec[i]['eff_d'] for i in valid_idx]
    eras_v = [trades_spec[i]['era'] for i in valid_idx]
    base_y = np.array([base_res[i]['dollars'] for i in valid_idx], dtype=float)
    base_entries = np.array([base_res[i]['entry'] for i in valid_idx], dtype=float)

    cells = []
    for k in PART_B_K_GRID:
        for f in PART_B_F_GRID:
            def _trig_r(tr, _k=k):
                adr = adr20_for_session(adr_map, sorted_adr_dates, tr['eff_d'])
                floor_pts = ADR_FLOOR_MULT * adr if np.isfinite(adr) else 0.0
                return max(_k * tr['risk_pts'], floor_pts)

            res_c = _run_config(_trig_r, f, mode='TRAIL_LOCK')
            # Identical-entry parity assertion
            for i in valid_idx:
                assert abs(res_c[i]['entry'] - base_res[i]['entry']) < 1e-9, f'Entry parity violation in {pop_name}'
            y_c = np.array([res_c[i]['dollars'] for i in valid_idx], dtype=float)
            trig_c = np.array([bool(res_c[i]['triggered']) for i in valid_idx], dtype=bool)
            d_y = y_c - base_y
            st_all = day_blocked_stats(dates_v, d_y, seed=SEED_B)

            split_stats = {}
            for era_name in sorted(set(eras_v)):
                emask = np.array([e == era_name for e in eras_v])
                if emask.any():
                    split_stats[era_name] = {
                        'n': int(emask.sum()),
                        'n_trig': int((trig_c & emask).sum()),
                        'delta_total': round(float(d_y[emask].sum()), 2),
                        'delta_mean': round(float(d_y[emask].mean()), 2),
                        'ci80_trade': day_blocked_stats(np.array(dates_v)[emask], d_y[emask], seed=SEED_B)['ci80_trade'],
                    }

            # Random post-trigger exit placebo (200 seeds, J112 fix)
            p_rand_exit = None
            if run_placebos and trig_c.sum() > 0:
                rng = np.random.default_rng(SEED_B)
                trig_indices = [valid_idx[ii] for ii in range(len(valid_idx)) if trig_c[ii]]
                # Cache session ticks for triggered trades only
                rand_totals = np.zeros(N_PLACEBO_B, dtype=float)
                for ii_t in trig_indices:
                    tr = trades_spec[ii_t]
                    tsess = store.load_session(tr['session_date'], 'NQ')
                    sec = tsess['sec'].values
                    px = tsess['price'].values
                    t0 = float(res_c[ii_t]['t_trigger'])
                    t1 = float(base_res[ii_t]['t_exit'])
                    if t1 <= t0:
                        continue
                    band = band_cache[tr['delay_s']]
                    slip = band.slip(tr['rth'])
                    ent_px = float(base_res[ii_t]['entry'])
                    y0 = float(base_res[ii_t]['dollars'])
                    ts_rand = rng.uniform(t0, t1, size=N_PLACEBO_B)
                    idxs_r = np.clip(np.searchsorted(sec, ts_rand, side='left'), 0, len(px) - 1)
                    ex_pxs = px[idxs_r] - tr['side'] * slip
                    y_rands = (ex_pxs - ent_px) * tr['side'] * FILLS.DOLLARS_PER_POINT - FILLS.COMMISSION_RT
                    rand_totals += (y_rands - y0)
                obs_tot = float(d_y.sum())
                p_rand_exit = round(float((rand_totals >= obs_tot).mean()), 4)

            cells.append({
                'rule': f'k={k}_f={f}',
                'k': k,
                'f': f,
                'n_filled': len(valid_idx),
                'n_triggered': int(trig_c.sum()),
                'base_total': round(float(base_y.sum()), 2),
                'lock_total': round(float(y_c.sum()), 2),
                'delta_total': round(float(d_y.sum()), 2),
                'delta_mean_all': st_all['mean_per_trade'],
                'delta_mean_triggered': round(float(d_y[trig_c].mean()), 2) if trig_c.sum() > 0 else 0.0,
                'ci80_trade': st_all['ci80_trade'],
                'ci95_trade': st_all['ci95_trade'],
                'p_two': st_all['p_two'],
                'p_rand_post_trigger': p_rand_exit,
                'splits': split_stats,
                '_res': res_c,
            })

    # Randomized-direction placebo on OVN (200 seeds, cv-029) for best cell
    dir_placebo = None
    if run_placebos and 'OVN' in pop_name and len(cells) > 0:
        best_c = max(cells, key=lambda c: c['delta_total'])
        k_b, f_b = best_c['k'], best_c['f']
        rng = np.random.default_rng(SEED_B + 99)
        # Preload sessions
        sess_cache_b = {d: store.load_session(d, 'NQ') for d in set(tr['session_date'] for tr in trades_spec)}
        dir_deltas = []
        for _ in range(N_PLACEBO_B):
            d_sum = 0.0
            for i in valid_idx:
                tr = trades_spec[i]
                tsess = sess_cache_b[tr['session_date']]
                sec, px = tsess['sec'].values, tsess['price'].values
                s_rand = 1 if rng.random() < 0.5 else -1
                band = band_cache[tr['delay_s']]
                stop_r = float(tr['entry_px_raw']) + s_rand * FILLS.TICK - s_rand * tr['risk_pts']
                adr = adr20_for_session(adr_map, sorted_adr_dates, tr['eff_d'])
                trig_pts = max(k_b * tr['risk_pts'], ADR_FLOOR_MULT * adr if np.isfinite(adr) else 0.0)
                r0 = simulate_timed_profit_lock(sec, px, tr['t_dec'], tr['t_close'], s_rand, tr['entry_lo'], tr['entry_hi'], stop_r, band, rth=tr['rth'], mode='BASELINE')
                r1 = simulate_timed_profit_lock(sec, px, tr['t_dec'], tr['t_close'], s_rand, tr['entry_lo'], tr['entry_hi'], stop_r, band, rth=tr['rth'], trigger_pts=trig_pts, lock_frac=f_b, mode='TRAIL_LOCK')
                if r0['filled'] and r1['filled']:
                    d_sum += (float(r1['dollars']) - float(r0['dollars']))
            dir_deltas.append(d_sum)
        dir_placebo = {
            'rule': best_c['rule'],
            'n_draws': N_PLACEBO_B,
            'mean_rand_dir_delta': round(float(np.mean(dir_deltas)), 2),
            'p_obs_beats_rand_dir': round(float((np.array(dir_deltas) >= best_c['delta_total']).mean()), 4),
        }

    return {
        'population': pop_name,
        'n_filled': len(valid_idx),
        'base_total': round(float(base_y.sum()), 2),
        'cells': [{k2: v2 for k2, v2 in c.items() if k2 != '_res'} for c in cells],
        'cells_full': cells,
        'valid_idx': valid_idx,
        'dir_placebo': dir_placebo,
    }


def compute_part_b_blind_counts(data):
    """Step 3b: Outcome-blind counts for Part B (trades reaching each k)."""
    ovn_rec = OVN.reconstruct_non_sealed_ovn_orderflow(data['ctx'], data['lookups'], end_date=WINDOW_END)
    j119_base = build_j119_tick_baseline(ovn_rec)
    j119_counts = {}
    for k in PART_B_K_GRID:
        j119_counts[f'k={k}'] = int((j119_base['tick_mfe_pts'] >= k * OVN.STOP_PTS_CALIBRATED).sum())

    fires = data['fires']
    hold_min = (pd.to_datetime(fires['expires_at'], format='mixed', errors='coerce') - pd.to_datetime(fires['fired_at'], format='mixed', errors='coerce')).dt.total_seconds().fillna(0.0) / 60.0
    timed = fires[(fires['sim_exit_model'].astype(str) == 'TIMED_STOP_EXPIRY') & (~data['bm']) & (fires['filled_LIVE'] == True) & (hold_min >= 60.0)].copy()
    ovn_fs = timed[timed['setup_type'].astype(str).str.startswith('OVERNIGHT_ORDERFLOW_')]
    poc_fs = timed[timed['setup_type'].astype(str).str.startswith('POC_ROTATION_JOIN_')]

    def _fs_k_counts(sub):
        if len(sub) == 0:
            return {'n': 0}
        risk = np.abs(sub['entry_LIVE'].astype(float) - sub['stop_level'].astype(float)).values
        mfe = sub['mfe_pts_LIVE'].astype(float).values
        elig = risk >= MIN_RISK_PTS
        out = {'n': int(len(sub)), 'n_risk_ge_10': int(elig.sum())}
        for k in PART_B_K_GRID:
            out[f'k={k}'] = int((elig & (mfe >= k * risk)).sum())
        return out

    ovn_scaled = reconstruct_price_scaled_ovn(data['ctx'], data['lookups'], end_date=WINDOW_END)
    return {
        'j119_ovn': {'n': len(j119_base), 'pre_seal': int((j119_base['era'] == 'PRE_SEAL').sum()), 'post_seal': int((j119_base['era'] == 'POST_SEAL').sum()), **j119_counts},
        'fire_sim_ovn': _fs_k_counts(ovn_fs),
        'fire_sim_poc_rotation_join': _fs_k_counts(poc_fs),
        'price_scaled_ovn': {'n': len(ovn_scaled), 'pre_seal': int((ovn_scaled['era'] == 'PRE_SEAL').sum()), 'post_seal': int((ovn_scaled['era'] == 'POST_SEAL').sum())},
    }


def run_part_b(data):
    """Run all Part B populations, ADR20 arm, B2 in-sample check, and combined B0 cascade."""
    adr_map = data['adr_map']
    sorted_adr = data['sorted_adr_dates']

    # 1. Primary: J119 OVN (N=65, PRE_SEAL + POST_SEAL)
    ovn_rec = OVN.reconstruct_non_sealed_ovn_orderflow(data['ctx'], data['lookups'], end_date=WINDOW_END)
    j119_specs = []
    for r in ovn_rec.itertuples():
        side = int(r.dir_sign)
        j119_specs.append({
            'session_date': str(r.eff_session_date),
            'eff_d': str(r.eff_session_date),
            't_dec': 6.0 * 3600.0,
            't_close': 20.5 * 3600.0,
            'side': side,
            'entry_lo': -1e9,
            'entry_hi': 1e9,
            'entry_px_raw': float(r.entry_px),
            'stop': float(r.entry_px) + side * FILLS.TICK - side * OVN.STOP_PTS_CALIBRATED,
            'delay_s': 0.0,
            'rth': False,
            'risk_pts': OVN.STOP_PTS_CALIBRATED,
            'era': str(r.era),
        })
    res_j119 = run_part_b_population('PRIMARY_J119_OVN', j119_specs, adr_map, sorted_adr, run_placebos=True)

    # 2. Primary: fire_sim OVN (07-09..11-25) + ADR20-normalized arm
    fires = data['fires']
    hold_min = (pd.to_datetime(fires['expires_at'], format='mixed', errors='coerce') - pd.to_datetime(fires['fired_at'], format='mixed', errors='coerce')).dt.total_seconds().fillna(0.0) / 60.0
    timed_mask = (fires['sim_exit_model'].astype(str) == 'TIMED_STOP_EXPIRY') & (~data['bm']) & (fires['filled_LIVE'] == True) & (hold_min >= 60.0)

    _build_fs_specs = build_firesim_timed_specs

    fs_ovn = fires[timed_mask & fires['setup_type'].astype(str).str.startswith('OVERNIGHT_ORDERFLOW_')]
    fs_poc = fires[timed_mask & fires['setup_type'].astype(str).str.startswith('POC_ROTATION_JOIN_')]
    res_fs_ovn = run_part_b_population('PRIMARY_FIRESIM_OVN', _build_fs_specs(fs_ovn), adr_map, sorted_adr, run_placebos=True)
    res_fs_poc = run_part_b_population('SECONDARY_FIRESIM_POC_ROTATION_JOIN', _build_fs_specs(fs_poc), adr_map, sorted_adr, run_placebos=True)

    # 2b. ADR20-normalized arm on fire_sim OVN (k_adr in {0.75, 1.25}, f in {0.50, 0.75})
    fs_ovn_specs = _build_fs_specs(fs_ovn)
    adr_cells = []
    for k_adr in PART_B_ADR_K_GRID:
        for f in PART_B_F_GRID:
            y_base, y_lock, trigs, dates_a = [], [], [], []
            for tr in fs_ovn_specs:
                tsess = store.load_session(tr['session_date'], 'NQ')
                sec, px = tsess['sec'].values, tsess['price'].values
                band = FILLS.live_band(tr['delay_s'])
                adr = adr20_for_session(adr_map, sorted_adr, tr['eff_d'])
                trig_pts = k_adr * adr if np.isfinite(adr) else 1e9
                r0 = simulate_timed_profit_lock(sec, px, tr['t_dec'], tr['t_close'], tr['side'], tr['entry_lo'], tr['entry_hi'], tr['stop'], band, rth=tr['rth'], mode='BASELINE')
                r1 = simulate_timed_profit_lock(sec, px, tr['t_dec'], tr['t_close'], tr['side'], tr['entry_lo'], tr['entry_hi'], tr['stop'], band, rth=tr['rth'], trigger_pts=trig_pts, lock_frac=f, mode='TRAIL_LOCK')
                y_base.append(float(r0['dollars']))
                y_lock.append(float(r1['dollars']))
                trigs.append(bool(r1['triggered']))
                dates_a.append(tr['eff_d'])
            d_y = np.array(y_lock) - np.array(y_base)
            st_a = day_blocked_stats(dates_a, d_y, seed=SEED_B)
            adr_cells.append({
                'rule': f'adr={k_adr}_f={f}',
                'n': len(fs_ovn_specs),
                'n_triggered': int(sum(trigs)),
                'delta_total': round(float(d_y.sum()), 2),
                'delta_mean': st_a['mean_per_trade'],
                'ci80_trade': st_a['ci80_trade'],
                'p_two': st_a['p_two'],
            })

    # 3. Secondary: Price-scaled OVN reconstruction
    ovn_scaled = reconstruct_price_scaled_ovn(data['ctx'], data['lookups'], end_date=WINDOW_END)
    scaled_specs = []
    for r in ovn_scaled.itertuples():
        d = str(r.eff_session_date)
        if store.load_session(d, 'NQ') is None:
            continue
        side = int(r.dir_sign)
        scaled_specs.append({
            'session_date': d,
            'eff_d': d,
            't_dec': 6.0 * 3600.0,
            't_close': 20.5 * 3600.0,
            'side': side,
            'entry_lo': -1e9,
            'entry_hi': 1e9,
            'entry_px_raw': float(r.entry_px),
            'stop': float(r.entry_px) + side * FILLS.TICK - side * OVN.STOP_PTS_CALIBRATED,
            'delay_s': 0.0,
            'rth': False,
            'risk_pts': OVN.STOP_PTS_CALIBRATED,
            'era': str(r.era),
        })
    res_scaled_ovn = run_part_b_population('SECONDARY_PRICE_SCALED_OVN', scaled_specs, adr_map, sorted_adr, run_placebos=False)

    # 4. B2: J113 15m/60m Globex >= +0.5R close-now (IN-SAMPLE confirmation only on 07-09..11-25)
    b2_glx = fires[timed_mask & (fires['sess'].astype(str) == 'GLX')]
    b2_specs = _build_fs_specs(b2_glx)
    b2_results = []
    for lm_min in (15, 60):
        y0s, y1s, trigs, dates_b2 = [], [], [], []
        for tr in b2_specs:
            if tr['risk_pts'] < MIN_RISK_PTS:
                continue
            tsess = store.load_session(tr['session_date'], 'NQ')
            if tsess is None:
                continue
            sec, px = tsess['sec'].values, tsess['price'].values
            band = FILLS.live_band(tr['delay_s'])
            r0 = simulate_timed_profit_lock(sec, px, tr['t_dec'], tr['t_close'], tr['side'], tr['entry_lo'], tr['entry_hi'], tr['stop'], band, rth=tr['rth'], mode='BASELINE')
            r1 = simulate_timed_profit_lock(sec, px, tr['t_dec'], tr['t_close'], tr['side'], tr['entry_lo'], tr['entry_hi'], tr['stop'], band, rth=tr['rth'], mode='LANDMARK_CLOSE', landmark_s=lm_min * 60.0, landmark_min_r=0.5, risk_pts=tr['risk_pts'])
            y0s.append(float(r0['dollars']))
            y1s.append(float(r1['dollars']))
            trigs.append(bool(r1['triggered']))
            dates_b2.append(tr['eff_d'])
        d_y = np.array(y1s) - np.array(y0s)
        st_b2 = day_blocked_stats(dates_b2, d_y, seed=SEED_B)
        b2_results.append({
            'landmark_min': lm_min,
            'note': 'IN-SAMPLE confirmation only (J113 discovered on 07-09..11-25)',
            'n': len(y0s),
            'n_triggered': int(sum(trigs)),
            'delta_total': round(float(d_y.sum()), 2),
            'delta_mean': st_b2['mean_per_trade'],
            'ci80_trade': st_b2['ci80_trade'],
        })

    # 5. Combined B0 cascade replay for best OVN rule and best POC rule (hr-073)
    all_days = data['all_days']
    tick_cache = FSE.TickSessionCache()
    records = FSE.prepare_fire_records(fires, tick_cache)
    day_mask, day_reasons = T._compute_day_gate_and_reasons(fires, all_days, 's2', None)
    prop_lim = T.DEFAULT_CHAMPION_SPEC.get('prop_risk_limit')
    if prop_lim is not None:
        udirs = fires['unit_dir'].astype(str).values
        dates = fires['eff_session_date'].astype(str).values
        for i in range(len(fires)):
            st = data['us'].get((udirs[i], dates[i]))
            if st and st['p95_loss'] > float(prop_lim) and day_mask[i]:
                day_mask[i] = False
                day_reasons[i] = 'PROP_RISK_CAP'
    sig_cls = [data['scm'].get(int(fid), 'NEUTRAL') for fid in fires['id'].astype(int).values]

    def _run_b0_with_overrides(override_map):
        # override_map: fire_id -> (new_y, new_et_exit_ns)
        mod_records = []
        for rec in records:
            r_copy = dict(rec)
            if rec['id'] in override_map:
                ny, net_ns = override_map[rec['id']]
                r_copy['orig_y'] = ny
                r_copy['et_exit_ns'] = net_ns
                r_copy['orig_book_exit_ns'] = net_ns
            mod_records.append(r_copy)
        n = len(mod_records)
        epnl = np.zeros(n, dtype=float)
        tk = np.zeros(n, dtype=bool)
        s_i = 0
        while s_i < n:
            d = mod_records[s_i]['eff_d']
            e_i = s_i + 1
            while e_i < n and mod_records[e_i]['eff_d'] == d:
                e_i += 1
            t_s, p_s, _, _, _, _ = FSE.simulate_session(
                mod_records, s_i, e_i, day_mask, day_reasons, data['bm'], sig_cls,
                tick_cache, None, mode='BASELINE',
                use_offday=True, allow_demoted=False, exempt_frozen=True,
                dll=T.DAILY_LOSS_LIMIT_USD,
            )
            tk[s_i:e_i] = t_s
            epnl[s_i:e_i] = p_s
            s_i = e_i
        return tk, epnl

    b0_pnl = np.where(fires['b0_taken'].values, fires['y'].values, 0.0)
    b0_tot = float(b0_pnl.sum())
    b0_daily = pd.Series(b0_pnl).groupby(fires['eff_session_date'].astype(str)).sum().reindex(all_days, fill_value=0.0)

    cascade_summaries = []
    for pop_res, specs in ((res_fs_ovn, _build_fs_specs(fs_ovn)), (res_fs_poc, _build_fs_specs(fs_poc))):
        best_c = max(pop_res['cells_full'], key=lambda c: c['delta_total'])
        ov_map = {}
        for ii in pop_res['valid_idx']:
            tr = specs[ii]
            r_c = best_c['_res'][ii]
            open_us = store.session_open_utc_us(tr['session_date'])
            ov_map[tr['fire_id']] = (float(r_c['dollars']), FSE.sec_to_et_ns(open_us, float(r_c['t_exit'])))
        tk_c, pnl_c = _run_b0_with_overrides(ov_map)
        daily_c = pd.Series(pnl_c).groupby(fires['eff_session_date'].astype(str)).sum().reindex(all_days, fill_value=0.0)
        pr_c = PR.race(daily_c.values, n_paths=10000, horizon_days=250, block_days=5,
                       floor=PR.ACCOUNT_FLOOR, target=PR.ACCOUNT_TARGET, seed=SEED_B)
        pr_b0 = PR.race(b0_daily.values, n_paths=10000, horizon_days=250, block_days=5,
                        floor=PR.ACCOUNT_FLOOR, target=PR.ACCOUNT_TARGET, seed=SEED_B)
        cascade_summaries.append({
            'population': pop_res['population'],
            'best_rule': best_c['rule'],
            'b0_total': round(b0_tot, 2),
            'new_total': round(float(pnl_c.sum()), 2),
            'delta_b0_total': round(float(pnl_c.sum() - b0_tot), 2),
            'trades_added_or_dropped': int((tk_c != fires['b0_taken'].values).sum()),
            'pass_race_p_pass': round(pr_c['p_pass'], 4),
            'pass_race_b0_p_pass': round(pr_b0['p_pass'], 4),
        })

    # Holm across all counted Part B cells (6 J119 + 6 fs_ovn + 6 fs_poc + 4 adr = 22 cells)
    all_p = (
        [c['p_two'] for c in res_j119['cells']]
        + [c['p_two'] for c in res_fs_ovn['cells']]
        + [c['p_two'] for c in res_fs_poc['cells']]
        + [c['p_two'] for c in adr_cells]
    )
    holm_p = holm_adjust(all_p)

    # Strip internal _res before returning JSON-safe dict
    for r in (res_j119, res_fs_ovn, res_fs_poc, res_scaled_ovn):
        r.pop('cells_full', None)
        r.pop('valid_idx', None)

    return {
        'primary_j119_ovn': res_j119,
        'primary_firesim_ovn': res_fs_ovn,
        'secondary_firesim_poc': res_fs_poc,
        'secondary_price_scaled_ovn': res_scaled_ovn,
        'adr20_ovn_arm': adr_cells,
        'b2_insample_confirmation': b2_results,
        'combined_b0_cascades': cascade_summaries,
        'holm_min_adj_p': min(holm_p) if holm_p else 1.0,
        'holm_count_tests': len(all_p),
    }


# ---------------------------------------------------------------------------
# J139 Amendment 2: B8 Delayed Trail + B9 Big-Winner-Type & User-Nominated
# ---------------------------------------------------------------------------

OVN_DESIGNED_HOLD_MIN = 871.0
J139_DELAY_S = 1800.0  # 30 minutes (user's primary B8)


def reconstruct_odte_orb_specs(end_date=WINDOW_END, sealed_only=False):
    """Reconstruct ODTE_ORB on non-sealed tick history (2023-03-07..2025-05-16 + 2026-06-15..end_date).
    sealed_only=True (ONLY after spendSealedLook, docs/ODTE_EXPANSION_ONLY_PREREG_20261129.md): the sealed window instead.

    Causal signal: prior-close VIX1D/VIX >= 2/3 of trailing 60 closes.
    RTH OR = 09:30..10:00 ET; 1st 1m close breakout in 10:00..15:30 ET; stop = opposite OR bound; exit 15:55 ET.
    """
    e = EB.load_env()
    import psycopg2
    conn = psycopg2.connect(
        host=e.get('DB_HOST', 'localhost'),
        port=int(e.get('DB_PORT', 5432)),
        dbname=e['DB_NAME'],
        user=e['DB_USER'],
        password=e['DB_PASSWORD'],
    )
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT trade_date::text,
                   MAX(CASE WHEN symbol = 'VIX1D' THEN close END)::float,
                   MAX(CASE WHEN symbol = 'VIX' THEN close END)::float
            FROM iv_daily_history
            WHERE symbol IN ('VIX1D', 'VIX')
            GROUP BY 1
            HAVING MAX(CASE WHEN symbol = 'VIX1D' THEN close END) > 0
               AND MAX(CASE WHEN symbol = 'VIX' THEN close END) > 0
            ORDER BY 1
        """)
        rows = cur.fetchall()
    finally:
        conn.close()

    dates = [r[0] for r in rows]
    ratios = np.array([r[1] / r[2] for r in rows], dtype=float)
    flag_by_close = {}
    for i in range(TRAILING_SESSIONS, len(dates)):
        pct = float((ratios[i - TRAILING_SESSIONS:i] < ratios[i]).mean())
        flag_by_close[dates[i]] = (pct >= (2.0 / 3.0))

    specs = []
    t_or0, t_or1, t_last, t_exit = 55800.0, 57600.0, 77400.0, 78900.0
    k0, k1 = int(t_or1 // 60) + 1, int(t_last // 60)
    for i in range(TRAILING_SESSIONS + 1, len(dates)):
        d = dates[i]
        if d < '2023-03-07' or d > end_date:
            continue
        if (SEALED_START <= d <= SEALED_END) != bool(sealed_only):
            continue
        if not flag_by_close.get(dates[i - 1], False):
            continue
        tsess = store.load_session(d, 'NQ')
        if tsess is None or len(tsess) == 0:
            continue
        sec = tsess['sec'].values
        px = tsess['price'].values
        m_or = (sec >= t_or0) & (sec < t_or1)
        if m_or.sum() < 10:
            continue
        hi, lo = float(px[m_or].max()), float(px[m_or].min())
        risk_pts = hi - lo
        if risk_pts < MIN_RISK_PTS:
            continue
        side = 0
        t_dec = None
        entry_raw = None
        for k in range(k0, k1 + 1):
            c = k * 60.0
            idx = int(np.searchsorted(sec, c, side='right')) - 1
            if idx >= 0 and sec[idx] >= t_or1:
                p_c = float(px[idx])
                if p_c > hi:
                    side, t_dec, entry_raw = 1, c, p_c
                    break
                if p_c < lo:
                    side, t_dec, entry_raw = -1, c, p_c
                    break
        if side == 0:
            continue
        stop = lo if side > 0 else hi
        specs.append({
            'session_date': d,
            'eff_d': d,
            't_dec': float(t_dec),
            't_close': float(t_exit),
            'side': side,
            'entry_lo': -1e9,
            'entry_hi': 1e9,
            'entry_px_raw': float(entry_raw),
            'stop': float(stop),
            't1': None,
            'delay_s': 0.0,
            'rth': True,
            'risk_pts': float(risk_pts),
            'era': 'PRE_SEAL' if d < SEALED_START else 'POST_SEAL',
            'hold_min': (t_exit - t_dec) / 60.0,
        })
    if sealed_only:
        assert all(SEALED_START <= s['eff_d'] <= SEALED_END for s in specs), 'sealed_only must stay inside the sealed window'
    else:
        assert_non_sealed_and_pre_forward([s['eff_d'] for s in specs], label='odte_orb_specs')
    return specs


def build_j139_populations(data):
    """Build all B9 design-rule and user-nominated populations (metadata + tick specs)."""
    fires = data['fires'].copy()
    bm = data['bm']
    fp = SD.resolve_data_path('scratch/fire_sim/fires.parquet')
    extra_cols = pd.read_parquet(fp, columns=['id', 'tell_exit_at']).drop_duplicates(subset=['id'])
    fires = fires.merge(extra_cols, on='id', how='left')

    valid = fires[(~bm) & (fires['filled_LIVE'] == True)].copy()
    valid['hold_min'] = (
        pd.to_datetime(valid['expires_at'], format='mixed', errors='coerce')
        - pd.to_datetime(valid['fired_at'], format='mixed', errors='coerce')
    ).dt.total_seconds().fillna(0.0) / 60.0
    valid['risk_pts'] = np.abs(valid['entry_LIVE'].astype(float) - valid['stop_level'].astype(float))
    valid['tgt_pts'] = np.where(valid['t1_level'].notna(), np.abs(valid['t1_level'].astype(float) - valid['entry_LIVE'].astype(float)), np.nan)
    valid['rr'] = np.where(valid['risk_pts'] > 0, valid['tgt_pts'] / valid['risk_pts'], np.nan)
    valid['family'] = valid['setup_type'].astype(str).str.replace(r'_(LONG|SHORT)$', '', regex=True)

    def _build_fs_specs(sub, use_t1=True, is_tell=False):
        specs = []
        for r in sub.itertuples():
            d = str(r.session_date)
            open_us = store.session_open_utc_us(d)
            t_dec_s = FSE._ts_to_session_sec(r.fired_at, open_us)
            t_exp_s = FSE._ts_to_session_sec(r.expires_at, open_us) if pd.notna(r.expires_at) else MFS.session_close_sec(d)
            rth = str(r.session) == 'RTH'
            t_close_s = min(t_exp_s, float(store.RTH_CLOSE_S)) if rth else min(t_exp_s, float(MFS.session_close_sec(d)))
            if is_tell and pd.notna(r.tell_exit_at):
                tell_s = FSE._ts_to_session_sec(r.tell_exit_at, open_us)
                t_close_s = max(t_dec_s, min(t_close_s, float(tell_s)))
            e_lo, e_hi = FSE.entry_bounds_for_row(r)
            side = 1 if int(r.is_long) == 1 else -1
            delay_s = float(r.delay_s_LIVE) if pd.notna(r.delay_s_LIVE) else 15.0
            risk_pts = abs(float(r.entry_LIVE) - float(r.stop_level))
            t1_val = float(r.t1_level) if (use_t1 and pd.notna(r.t1_level)) else None
            specs.append({
                'fire_id': int(r.id),
                'session_date': d,
                'eff_d': str(r.eff_session_date),
                't_dec': t_dec_s,
                't_close': t_close_s,
                'side': side,
                'entry_lo': e_lo,
                'entry_hi': e_hi,
                'entry_px_raw': float(r.entry_LIVE),
                'stop': float(r.stop_level),
                't1': t1_val,
                'delay_s': delay_s,
                'rth': rth,
                'risk_pts': risk_pts,
                'era': 'H1' if str(r.eff_session_date) <= H1_END else 'H2',
                'dollars_live': float(r.dollars_LIVE),
                'b0_taken': bool(r.b0_taken),
            })
        return specs

    # J119 OVN
    ovn_rec = OVN.reconstruct_non_sealed_ovn_orderflow(data['ctx'], data['lookups'], end_date=WINDOW_END)
    j119_specs = []
    for r in ovn_rec.itertuples():
        side = int(r.dir_sign)
        j119_specs.append({
            'session_date': str(r.eff_session_date),
            'eff_d': str(r.eff_session_date),
            't_dec': 6.0 * 3600.0,
            't_close': 20.5 * 3600.0,
            'side': side,
            'entry_lo': -1e9,
            'entry_hi': 1e9,
            'entry_px_raw': float(r.entry_px),
            'stop': float(r.entry_px) + side * FILLS.TICK - side * OVN.STOP_PTS_CALIBRATED,
            't1': None,
            'delay_s': 0.0,
            'rth': False,
            'risk_pts': OVN.STOP_PTS_CALIBRATED,
            'era': str(r.era),
        })

    # ODTE_ORB
    odte_specs = reconstruct_odte_orb_specs(end_date=WINDOW_END)
    odte_hold_med = float(np.median([s['hold_min'] for s in odte_specs])) if odte_specs else 348.0
    odte_risk_med = float(np.median([s['risk_pts'] for s in odte_specs])) if odte_specs else 124.0

    pops = {}
    pops['PRIMARY_J119_OVN'] = {
        'meta': {
            'family': 'OVERNIGHT_ORDERFLOW (J119)', 'sim_exit_model': 'TIMED_STOP_EXPIRY',
            'rr_med': None, 'hold_med_min': OVN_DESIGNED_HOLD_MIN, 'risk_med_pts': OVN.STOP_PTS_CALIBRATED,
            'n_firesim': int((valid['family'] == 'OVERNIGHT_ORDERFLOW').sum()),
            'n_recon': len(j119_specs), 'b0_member': True, 'b0_n': int(valid.loc[valid['family'] == 'OVERNIGHT_ORDERFLOW', 'b0_taken'].sum()),
            'met_design_rule': True, 'user_nominated': False, 'counted': True, 'use_t1': False,
        },
        'specs': j119_specs,
    }

    fs_defs = [
        ('PRIMARY_FIRESIM_OVN', 'OVERNIGHT_ORDERFLOW', False, False, True, False, True),
        ('SECONDARY_FIRESIM_POC_ROTATION_JOIN', 'POC_ROTATION_JOIN', False, False, True, False, True),
        ('B9_FAILED_SWEEP_REVERSAL', 'FAILED_SWEEP_REVERSAL', True, False, True, False, True),
        ('B9_AMT_TELL', 'AMT_TELL', False, True, True, False, True),
        ('B9_MAJOR_PIVOT_DEFENDED_BREAK', 'MAJOR_PIVOT_DEFENDED_BREAK', True, False, True, True, True),
        ('NOM_RTH_FLUSH', 'RTH_FLUSH', True, False, False, True, True),
        ('NOM_GLOBEX_FLUSH', 'GLOBEX_FLUSH', True, False, False, True, True),
        ('NOM_GLOBEX_FLUSH_REVERSAL', 'GLOBEX_FLUSH_REVERSAL', True, False, False, True, True),
        ('NOM_STALL_DEFENDED_LEVEL', 'STALL_DEFENDED_LEVEL', True, False, True, True, False),
        ('NOM_MINOR_DEFENDED_LEVEL', 'MINOR_DEFENDED_LEVEL', True, False, True, True, False),
    ]
    for pname, fam, use_t1, is_tell, met_rule, user_nom, counted in fs_defs:
        sub = valid[valid['family'] == fam]
        specs = _build_fs_specs(sub, use_t1=use_t1, is_tell=is_tell)
        b0_mem = (fam != 'AMT_TELL')
        pops[pname] = {
            'meta': {
                'family': fam,
                'sim_exit_model': str(sub['sim_exit_model'].iloc[0]) if len(sub) else 'NONE',
                'rr_med': round(float(sub['rr'].median()), 2) if (len(sub) and use_t1) else None,
                'hold_med_min': round(float(sub['hold_min'].median()), 1) if len(sub) else 0.0,
                'risk_med_pts': round(float(sub['risk_pts'].median()), 2) if len(sub) else 0.0,
                'n_firesim': int(len(sub)),
                'n_recon': None,
                'b0_member': b0_mem,
                'b0_n': int(sub['b0_taken'].sum()) if b0_mem else 0,
                'met_design_rule': met_rule,
                'user_nominated': user_nom,
                'counted': counted,
                'use_t1': use_t1,
            },
            'specs': specs,
        }

    pops['B9_ODTE_ORB'] = {
        'meta': {
            'family': 'ODTE_ORB', 'sim_exit_model': 'TIMED_STOP_EXPIRY',
            'rr_med': None, 'hold_med_min': round(odte_hold_med, 1), 'risk_med_pts': round(odte_risk_med, 2),
            'n_firesim': 0, 'n_recon': len(odte_specs), 'b0_member': False, 'b0_n': 0,
            'met_design_rule': True, 'user_nominated': False, 'counted': True, 'use_t1': False,
        },
        'specs': odte_specs,
    }
    return pops


def compute_j139_population_and_counts(data, pops):
    """Step 1 population table, baseline parity check, and Step 3 outcome-blind trigger counts."""
    adr_map = data['adr_map']
    sorted_adr = data['sorted_adr_dates']
    pop_table = []
    blind_counts = {}
    parity_mismatches = {}

    for pname, pinfo in pops.items():
        meta = dict(pinfo['meta'])
        specs = pinfo['specs']
        meta['pop_name'] = pname
        meta['s1_delay_s'] = round(J139_DELAY_S * (meta['hold_med_min'] / OVN_DESIGNED_HOLD_MIN), 1)
        pop_table.append(meta)

        # Baseline simulation (outcome-blind: only check parity vs fires.parquet and trigger counts!)
        by_sess = defaultdict(list)
        for idx, tr in enumerate(specs):
            by_sess[tr['session_date']].append((idx, tr))
        band_cache = {}
        n_elig = 0
        k_counts = {f'k={k}': 0 for k in PART_B_K_GRID}
        mism = 0
        for sess_d, items in sorted(by_sess.items()):
            tsess = store.load_session(sess_d, 'NQ')
            if tsess is None or len(tsess) == 0:
                continue
            sec = tsess['sec'].values
            px = tsess['price'].values
            for _, tr in items:
                band = band_cache.setdefault(tr['delay_s'], FILLS.live_band(tr['delay_s']))
                r0 = simulate_timed_profit_lock(
                    sec, px, tr['t_dec'], tr['t_close'], tr['side'],
                    tr['entry_lo'], tr['entry_hi'], tr['stop'], band,
                    rth=tr['rth'], mode='BASELINE', t1=tr.get('t1'),
                )
                if 'dollars_live' in tr and r0['filled']:
                    if abs(r0['dollars'] - tr['dollars_live']) > 0.05:
                        mism += 1
                if r0['filled'] and tr['risk_pts'] >= MIN_RISK_PTS:
                    n_elig += 1
                    adr = adr20_for_session(adr_map, sorted_adr, tr['eff_d'])
                    floor_pts = ADR_FLOOR_MULT * adr if np.isfinite(adr) else 0.0
                    # Check how many trades reach each trigger at 1m checkpoints before baseline exit
                    for k in PART_B_K_GRID:
                        trig_pts = max(k * tr['risk_pts'], floor_pts)
                        r_chk = simulate_timed_profit_lock(
                            sec, px, tr['t_dec'], tr['t_close'], tr['side'],
                            tr['entry_lo'], tr['entry_hi'], tr['stop'], band,
                            rth=tr['rth'], trigger_pts=trig_pts, lock_frac=0.50,
                            mode='DELAYED_TRAIL', delay_s=1e9, t1=tr.get('t1'),
                        )
                        if r_chk['triggered']:
                            k_counts[f'k={k}'] += 1
        parity_mismatches[pname] = mism
        blind_counts[pname] = {'n_total': len(specs), 'n_risk_ge_10': n_elig, **k_counts}
    return {'population_table': pop_table, 'parity_mismatches': parity_mismatches, 'blind_counts': blind_counts}


def eval_j139_population(pop_name, pop_info, adr_map, sorted_adr_dates, run_placebos=True):
    """Evaluate BASELINE, IMMEDIATE (B6), DELAYED_30M (B8), S1 (scaled delay), S2 (BE floor) on one population."""
    specs = pop_info['specs']
    meta = pop_info['meta']
    s1_delay = J139_DELAY_S * (meta['hold_med_min'] / OVN_DESIGNED_HOLD_MIN)
    band_cache = {}
    by_sess = defaultdict(list)
    for idx, tr in enumerate(specs):
        by_sess[tr['session_date']].append((idx, tr))

    # Pre-build config list: baseline + 4 arms x 6 (k, f) cells
    arm_defs = [
        ('IMMEDIATE', 'TRAIL_LOCK', 0.0, False),
        ('DELAYED_30M', 'DELAYED_TRAIL', J139_DELAY_S, False),
        ('S1_SCALED_DELAY', 'DELAYED_TRAIL', s1_delay, False),
        ('S2_BE_FLOOR', 'DELAYED_TRAIL', J139_DELAY_S, True),
    ]
    results = {'BASELINE': [None] * len(specs)}
    for aname, _, _, _ in arm_defs:
        for k in PART_B_K_GRID:
            for f in PART_B_F_GRID:
                results[(aname, k, f)] = [None] * len(specs)

    # Single-pass session loading (hr-028)
    for sess_d, items in sorted(by_sess.items()):
        tsess = store.load_session(sess_d, 'NQ')
        if tsess is None or len(tsess) == 0:
            continue
        sec = tsess['sec'].values
        px = tsess['price'].values
        for idx, tr in items:
            band = band_cache.setdefault(tr['delay_s'], FILLS.live_band(tr['delay_s']))
            r0 = simulate_timed_profit_lock(
                sec, px, tr['t_dec'], tr['t_close'], tr['side'],
                tr['entry_lo'], tr['entry_hi'], tr['stop'], band,
                rth=tr['rth'], mode='BASELINE', t1=tr.get('t1'),
            )
            results['BASELINE'][idx] = r0
            adr = adr20_for_session(adr_map, sorted_adr_dates, tr['eff_d'])
            floor_pts = ADR_FLOOR_MULT * adr if np.isfinite(adr) else 0.0
            for aname, mode, d_s, be_fl in arm_defs:
                for k in PART_B_K_GRID:
                    trig_pts = max(k * tr['risk_pts'], floor_pts)
                    m_eff = 'BASELINE' if tr['risk_pts'] < MIN_RISK_PTS else mode
                    for f in PART_B_F_GRID:
                        rc = simulate_timed_profit_lock(
                            sec, px, tr['t_dec'], tr['t_close'], tr['side'],
                            tr['entry_lo'], tr['entry_hi'], tr['stop'], band,
                            rth=tr['rth'], trigger_pts=trig_pts, lock_frac=f,
                            mode=m_eff, risk_pts=tr['risk_pts'], t1=tr.get('t1'),
                            delay_s=d_s, be_floor_during_delay=be_fl,
                        )
                        if r0['filled'] and rc['filled']:
                            assert abs(rc['entry'] - r0['entry']) < 1e-9, f'Entry parity violation in {pop_name}'
                        results[(aname, k, f)][idx] = rc

    base_res = results['BASELINE']
    valid_idx = [i for i, r in enumerate(base_res) if r is not None and r['filled']]
    dates_v = [specs[i]['eff_d'] for i in valid_idx]
    eras_v = [specs[i]['era'] for i in valid_idx]
    base_y = np.array([base_res[i]['dollars'] for i in valid_idx], dtype=float)

    def _summarize_cell(key, res_list, do_rand_post=False):
        y_c = np.array([res_list[i]['dollars'] for i in valid_idx], dtype=float)
        trig_c = np.array([bool(res_list[i]['triggered']) for i in valid_idx], dtype=bool)
        d_y = y_c - base_y
        st_all = day_blocked_stats(dates_v, d_y, seed=SEED_B)
        # Drop best single trade & drop best single day jackknife
        if len(d_y) > 1:
            jk_trade_min = round(float(d_y.sum() - d_y[int(np.argmax(d_y))]), 2)
            day_sums_jk = pd.Series(d_y).groupby(dates_v).sum()
            jk_day_min = round(float(d_y.sum() - day_sums_jk.max()), 2) if len(day_sums_jk) > 1 else round(float(d_y.sum()), 2)
        else:
            jk_trade_min = round(float(d_y.sum()), 2)
            jk_day_min = round(float(d_y.sum()), 2)

        splits = {}
        for era_name in sorted(set(eras_v)):
            emask = np.array([e == era_name for e in eras_v])
            if emask.any():
                splits[era_name] = {
                    'n': int(emask.sum()),
                    'n_trig': int((trig_c & emask).sum()),
                    'delta_total': round(float(d_y[emask].sum()), 2),
                    'delta_mean': round(float(d_y[emask].mean()), 2),
                }

        p_rand_exit = None
        if do_rand_post and trig_c.sum() > 0:
            rng = np.random.default_rng(SEED_B)
            trig_indices = [valid_idx[ii] for ii in range(len(valid_idx)) if trig_c[ii]]
            by_s_trig = defaultdict(list)
            for ii_t in trig_indices:
                by_s_trig[specs[ii_t]['session_date']].append(ii_t)
            rand_totals = np.zeros(N_PLACEBO_B, dtype=float)
            for sd_t, idxs_t in sorted(by_s_trig.items()):
                tsess = store.load_session(sd_t, 'NQ')
                sec, px = tsess['sec'].values, tsess['price'].values
                for ii_t in idxs_t:
                    tr = specs[ii_t]
                    t0 = float(res_list[ii_t]['t_trigger'])
                    t1_ex = float(base_res[ii_t]['t_exit'])
                    if t1_ex <= t0:
                        continue
                    band = band_cache[tr['delay_s']]
                    slip = band.slip(tr['rth'])
                    ent_px = float(base_res[ii_t]['entry'])
                    y0 = float(base_res[ii_t]['dollars'])
                    ts_rand = rng.uniform(t0, t1_ex, size=N_PLACEBO_B)
                    idxs_r = np.clip(np.searchsorted(sec, ts_rand, side='left'), 0, len(px) - 1)
                    ex_pxs = px[idxs_r] - tr['side'] * slip
                    y_rands = (ex_pxs - ent_px) * tr['side'] * FILLS.DOLLARS_PER_POINT - FILLS.COMMISSION_RT
                    rand_totals += (y_rands - y0)
            p_rand_exit = round(float((rand_totals >= float(d_y.sum())).mean()), 4)

        return {
            'arm': key[0], 'k': key[1], 'f': key[2], 'rule': f'{key[0]}_k={key[1]}_f={key[2]}',
            'n_filled': len(valid_idx), 'n_triggered': int(trig_c.sum()),
            'base_total': round(float(base_y.sum()), 2), 'lock_total': round(float(y_c.sum()), 2),
            'delta_total': round(float(d_y.sum()), 2),
            'delta_mean_all': st_all['mean_per_trade'],
            'delta_mean_triggered': round(float(d_y[trig_c].mean()), 2) if trig_c.sum() > 0 else 0.0,
            'ci80_trade': st_all['ci80_trade'], 'ci95_trade': st_all['ci95_trade'],
            'p_two': st_all['p_two'],
            'jk_day_min': jk_day_min, 'jk_trade_min': jk_trade_min,
            'p_rand_post_trigger': p_rand_exit,
            'splits': splits,
        }

    delayed_cells = []
    imm_cells = []
    s1_cells = []
    s2_cells = []
    for k in PART_B_K_GRID:
        for f in PART_B_F_GRID:
            delayed_cells.append(_summarize_cell(('DELAYED_30M', k, f), results[('DELAYED_30M', k, f)], do_rand_post=run_placebos))
            imm_cells.append(_summarize_cell(('IMMEDIATE', k, f), results[('IMMEDIATE', k, f)], do_rand_post=False))
            s1_cells.append(_summarize_cell(('S1_SCALED_DELAY', k, f), results[('S1_SCALED_DELAY', k, f)], do_rand_post=False))
            s2_cells.append(_summarize_cell(('S2_BE_FLOOR', k, f), results[('S2_BE_FLOOR', k, f)], do_rand_post=False))

    # Pick best DELAYED_30M cell by delta_total for rand_dir placebo (cv-029) & matched comparison
    best_d = max(delayed_cells, key=lambda c: c['delta_total'])
    best_k, best_f = best_d['k'], best_d['f']
    best_imm = next(c for c in imm_cells if c['k'] == best_k and c['f'] == best_f)
    best_s1 = next(c for c in s1_cells if c['k'] == best_k and c['f'] == best_f)
    best_s2 = next(c for c in s2_cells if c['k'] == best_k and c['f'] == best_f)

    # Randomized-direction placebo (200 seeds, cv-029) on best DELAYED_30M cell
    dir_placebo = None
    if run_placebos and len(valid_idx) > 0 and best_d['n_triggered'] > 0:
        rng = np.random.default_rng(SEED_B + 139)
        dir_deltas = np.zeros(N_PLACEBO_B, dtype=float)
        for sess_d, items in sorted(by_sess.items()):
            tsess = store.load_session(sess_d, 'NQ')
            if tsess is None or len(tsess) == 0:
                continue
            sec, px = tsess['sec'].values, tsess['price'].values
            for idx, tr in items:
                if idx not in valid_idx or tr['risk_pts'] < MIN_RISK_PTS:
                    continue
                band = band_cache[tr['delay_s']]
                adr = adr20_for_session(adr_map, sorted_adr_dates, tr['eff_d'])
                trig_pts = max(best_k * tr['risk_pts'], ADR_FLOOR_MULT * adr if np.isfinite(adr) else 0.0)
                t1_dist = abs(float(tr['t1']) - float(tr['entry_px_raw'])) if tr.get('t1') is not None else None
                for b_i in range(N_PLACEBO_B):
                    s_rand = 1 if rng.random() < 0.5 else -1
                    stop_r = float(tr['entry_px_raw']) + s_rand * FILLS.TICK - s_rand * tr['risk_pts']
                    t1_r = (float(tr['entry_px_raw']) + s_rand * t1_dist) if t1_dist is not None else None
                    r0 = simulate_timed_profit_lock(sec, px, tr['t_dec'], tr['t_close'], s_rand, tr['entry_lo'], tr['entry_hi'], stop_r, band, rth=tr['rth'], mode='BASELINE', t1=t1_r)
                    r1 = simulate_timed_profit_lock(sec, px, tr['t_dec'], tr['t_close'], s_rand, tr['entry_lo'], tr['entry_hi'], stop_r, band, rth=tr['rth'], trigger_pts=trig_pts, lock_frac=best_f, mode='DELAYED_TRAIL', delay_s=J139_DELAY_S, t1=t1_r)
                    if r0['filled'] and r1['filled']:
                        dir_deltas[b_i] += (float(r1['dollars']) - float(r0['dollars']))
        dir_placebo = {
            'rule': best_d['rule'],
            'n_draws': N_PLACEBO_B,
            'mean_rand_dir_delta': round(float(dir_deltas.mean()), 2),
            'p_obs_beats_rand_dir': round(float((dir_deltas >= best_d['delta_total']).mean()), 4),
        }

    return {
        'population': pop_name,
        'meta': meta,
        'n_filled': len(valid_idx),
        'base_total': round(float(base_y.sum()), 2),
        'delayed_30m_cells': delayed_cells,
        'immediate_cells': imm_cells,
        's1_scaled_cells': s1_cells,
        's2_be_floor_cells': s2_cells,
        'best_delayed_comparison': {
            'k': best_k, 'f': best_f,
            'delayed_30m': best_d,
            'immediate_same_kf': best_imm,
            's1_same_kf': best_s1,
            's2_same_kf': best_s2,
            'delayed_minus_immediate': round(best_d['delta_total'] - best_imm['delta_total'], 2),
        },
        'dir_placebo': dir_placebo,
        '_best_delayed_res': results[('DELAYED_30M', best_k, best_f)],
        '_valid_idx': valid_idx,
    }


def run_j139(data, pops):
    """Run full J139 Amendment 2 evaluation, B0 cascades, and Holm adjustment."""
    adr_map = data['adr_map']
    sorted_adr = data['sorted_adr_dates']
    pop_results = {}
    all_counted_p = []
    for pname, pinfo in pops.items():
        run_pl = pinfo['meta']['counted']
        res = eval_j139_population(pname, pinfo, adr_map, sorted_adr, run_placebos=run_pl)
        pop_results[pname] = res
        if pinfo['meta']['counted']:
            all_counted_p.extend([c['p_two'] for c in res['delayed_30m_cells']])

    holm_p = holm_adjust(all_counted_p)
    # Attach holm_p back to counted cells
    hi = 0
    for pname, pinfo in pops.items():
        if pinfo['meta']['counted']:
            for c in pop_results[pname]['delayed_30m_cells']:
                c['holm_p'] = round(float(holm_p[hi]), 4)
                hi += 1

    # Combined B0 cascade (hr-073) for B0 members ONLY (never AMT_TELL or ODTE_ORB)
    fires = data['fires']
    all_days = data['all_days']
    tick_cache = FSE.TickSessionCache()
    records = FSE.prepare_fire_records(fires, tick_cache)
    day_mask, day_reasons = T._compute_day_gate_and_reasons(fires, all_days, 's2', None)
    prop_lim = T.DEFAULT_CHAMPION_SPEC.get('prop_risk_limit')
    if prop_lim is not None:
        udirs = fires['unit_dir'].astype(str).values
        dates = fires['eff_session_date'].astype(str).values
        for i in range(len(fires)):
            st = data['us'].get((udirs[i], dates[i]))
            if st and st['p95_loss'] > float(prop_lim) and day_mask[i]:
                day_mask[i] = False
                day_reasons[i] = 'PROP_RISK_CAP'
    sig_cls = [data['scm'].get(int(fid), 'NEUTRAL') for fid in fires['id'].astype(int).values]

    def _run_b0_ov(ov_map):
        mod_records = []
        for rec in records:
            r_copy = dict(rec)
            if rec['id'] in ov_map:
                ny, net_ns = ov_map[rec['id']]
                r_copy['orig_y'] = ny
                r_copy['et_exit_ns'] = net_ns
                r_copy['orig_book_exit_ns'] = net_ns
            mod_records.append(r_copy)
        n = len(mod_records)
        epnl = np.zeros(n, dtype=float)
        tk = np.zeros(n, dtype=bool)
        s_i = 0
        while s_i < n:
            d = mod_records[s_i]['eff_d']
            e_i = s_i + 1
            while e_i < n and mod_records[e_i]['eff_d'] == d:
                e_i += 1
            t_s, p_s, _, _, _, _ = FSE.simulate_session(
                mod_records, s_i, e_i, day_mask, day_reasons, data['bm'], sig_cls,
                tick_cache, None, mode='BASELINE',
                use_offday=True, allow_demoted=False, exempt_frozen=True,
                dll=T.DAILY_LOSS_LIMIT_USD,
            )
            tk[s_i:e_i] = t_s
            epnl[s_i:e_i] = p_s
            s_i = e_i
        return tk, epnl

    b0_pnl = np.where(fires['b0_taken'].values, fires['y'].values, 0.0)
    b0_tot = float(b0_pnl.sum())
    b0_daily = pd.Series(b0_pnl).groupby(fires['eff_session_date'].astype(str)).sum().reindex(all_days, fill_value=0.0)
    pr_b0 = PR.race(b0_daily.values, n_paths=10000, horizon_days=250, block_days=5, floor=PR.ACCOUNT_FLOOR, target=PR.ACCOUNT_TARGET, seed=SEED_B)

    cascades = []
    combined_ov = {}
    for pname, pinfo in pops.items():
        if not pinfo['meta']['b0_member'] or pname == 'PRIMARY_J119_OVN':
            continue
        pres = pop_results[pname]
        specs = pinfo['specs']
        ov_map = {}
        for ii in pres['_valid_idx']:
            tr = specs[ii]
            rc = pres['_best_delayed_res'][ii]
            open_us = store.session_open_utc_us(tr['session_date'])
            ov_map[tr['fire_id']] = (float(rc['dollars']), FSE.sec_to_et_ns(open_us, float(rc['t_exit'])))
            combined_ov[tr['fire_id']] = ov_map[tr['fire_id']]
        tk_c, pnl_c = _run_b0_ov(ov_map)
        daily_c = pd.Series(pnl_c).groupby(fires['eff_session_date'].astype(str)).sum().reindex(all_days, fill_value=0.0)
        pr_c = PR.race(daily_c.values, n_paths=10000, horizon_days=250, block_days=5, floor=PR.ACCOUNT_FLOOR, target=PR.ACCOUNT_TARGET, seed=SEED_B)
        bc = pres['best_delayed_comparison']['delayed_30m']
        cascades.append({
            'population': pname,
            'best_rule': bc['rule'],
            'b0_total': round(b0_tot, 2),
            'new_total': round(float(pnl_c.sum()), 2),
            'delta_b0_total': round(float(pnl_c.sum() - b0_tot), 2),
            'trades_added_or_dropped': int((tk_c != fires['b0_taken'].values).sum()),
            'pass_race_p_pass': round(pr_c['p_pass'], 4),
            'pass_race_b0_p_pass': round(pr_b0['p_pass'], 4),
        })

    for pres in pop_results.values():
        pres.pop('_best_delayed_res', None)
        pres.pop('_valid_idx', None)

    return {
        'populations': pop_results,
        'b0_cascades': cascades,
        'holm_min_adj_p': round(float(min(holm_p)), 4) if holm_p else 1.0,
        'holm_count_tests': len(all_counted_p),
    }


# ---------------------------------------------------------------------------
# J141 Amendment 3: B10 Sigma-Clock Delayed Trail
# ---------------------------------------------------------------------------

J141_M_GRID = (0.25, 0.50)
J141_K = 1.5
J141_F_GRID = (0.50, 0.75)


def compute_j141_sigma_denoms(data, ovn_rec):
    """Compute causal D(u, d) for J119 OVN (prior OVN nights only) and fire_sim OVN via sigma_time_engine."""
    bar_idx = STE.build_vol_clock_bar_index(data['ctx']['bars'])
    tick_cache = FSE.TickSessionCache()

    # 1. J119 OVN causal D(u, d) from prior J119 OVN nights only
    j119_base = build_j119_tick_baseline(ovn_rec)
    j119_rows = []
    for r in j119_base.itertuples():
        d = str(r.eff_session_date)
        open_us = store.session_open_utc_us(d)
        t_ent = float(r.tick_t_entry)
        t_ex = float(r.tick_t_exit)
        side = int(r.dir_sign)
        udir = 'OVERNIGHT_ORDERFLOW|LONG|GLX' if side > 0 else 'OVERNIGHT_ORDERFLOW|SHORT|GLX'
        j119_rows.append({
            'eff_session_date': d,
            'session_date': d,
            'sess': 'GLX',
            'style_group': 'OVERNIGHT_ORDERFLOW',
            'unit_dir': udir,
            'filled_LIVE': bool(r.tick_filled),
            't_entry_LIVE': t_ent,
            't_exit_LIVE': t_ex,
            'fired_ts': pd.Timestamp(FSE.sec_to_et_ns(open_us, t_ent)),
            'exit_abs': pd.Timestamp(FSE.sec_to_et_ns(open_us, t_ex)),
        })
    j119_df = pd.DataFrame(j119_rows)
    j119_days = sorted(j119_df['eff_session_date'].astype(str).unique().tolist())
    j119_denom_raw = STE.compute_causal_vol_clock_denom_by_day(j119_df, j119_days, tick_cache, bar_idx)

    # 2. fire_sim OVN causal D(u, d) from full fire_sim universe via sigma_time_engine
    fs_denom_raw = STE.compute_causal_vol_clock_denom_by_day(data['fires'], data['all_days'], tick_cache, bar_idx)
    return j119_denom_raw, fs_denom_raw


def build_j141_populations(data):
    """Build PRIMARY_J119_OVN and PRIMARY_FIRESIM_OVN specs with causal D(u, d) from sigma_time_engine."""
    ovn_rec = OVN.reconstruct_non_sealed_ovn_orderflow(data['ctx'], data['lookups'], end_date=WINDOW_END)
    j119_denom_raw, fs_denom_raw = compute_j141_sigma_denoms(data, ovn_rec)

    j119_specs = []
    for r in ovn_rec.itertuples():
        d = str(r.eff_session_date)
        side = int(r.dir_sign)
        udir = 'OVERNIGHT_ORDERFLOW|LONG|GLX' if side > 0 else 'OVERNIGHT_ORDERFLOW|SHORT|GLX'
        d_info = j119_denom_raw.get((udir, d), {})
        j119_specs.append({
            'session_date': d,
            'eff_d': d,
            't_dec': 6.0 * 3600.0,
            't_close': 20.5 * 3600.0,
            'side': side,
            'entry_lo': -1e9,
            'entry_hi': 1e9,
            'entry_px_raw': float(r.entry_px),
            'stop': float(r.entry_px) + side * FILLS.TICK - side * OVN.STOP_PTS_CALIBRATED,
            'delay_s': 0.0,
            'rth': False,
            'risk_pts': OVN.STOP_PTS_CALIBRATED,
            'era': str(r.era),
            'unit_dir': udir,
            'd_pts': d_info.get('d_pts'),
            'd_src': d_info.get('src'),
            'd_n_unit': d_info.get('n_unit', 0),
        })

    fires = data['fires']
    hold_min = (
        pd.to_datetime(fires['expires_at'], format='mixed', errors='coerce')
        - pd.to_datetime(fires['fired_at'], format='mixed', errors='coerce')
    ).dt.total_seconds().fillna(0.0) / 60.0
    timed_mask = (
        (fires['sim_exit_model'].astype(str) == 'TIMED_STOP_EXPIRY')
        & (~data['bm'])
        & (fires['filled_LIVE'] == True)
        & (hold_min >= 60.0)
    )
    fs_ovn = fires[timed_mask & fires['setup_type'].astype(str).str.startswith('OVERNIGHT_ORDERFLOW_')]
    fs_specs = []
    for r in fs_ovn.itertuples():
        d = str(r.session_date)
        eff_d = str(r.eff_session_date)
        open_us = store.session_open_utc_us(d)
        t_dec_s = FSE._ts_to_session_sec(r.fired_at, open_us)
        t_exp_s = FSE._ts_to_session_sec(r.expires_at, open_us) if pd.notna(r.expires_at) else MFS.session_close_sec(d)
        t_close_s = min(t_exp_s, float(MFS.session_close_sec(d)))
        e_lo, e_hi = FSE.entry_bounds_for_row(r)
        side = 1 if int(r.is_long) == 1 else -1
        delay_s = float(r.delay_s_LIVE) if pd.notna(r.delay_s_LIVE) else 15.0
        risk_pts = abs(float(r.entry_LIVE) - float(r.stop_level))
        udir = str(r.unit_dir)
        d_info = fs_denom_raw.get((udir, eff_d), {})
        fs_specs.append({
            'fire_id': int(r.id),
            'fire_idx': int(r.Index),
            'session_date': d,
            'eff_d': eff_d,
            't_dec': t_dec_s,
            't_close': t_close_s,
            'side': side,
            'entry_lo': e_lo,
            'entry_hi': e_hi,
            'entry_px_raw': float(r.entry_LIVE),
            'stop': float(r.stop_level),
            'delay_s': delay_s,
            'rth': False,
            'risk_pts': risk_pts,
            'era': 'H1' if eff_d <= H1_END else 'H2',
            'unit_dir': udir,
            'd_pts': d_info.get('d_pts'),
            'd_src': d_info.get('src'),
            'd_n_unit': d_info.get('n_unit', 0),
        })

    return {
        'PRIMARY_J119_OVN': j119_specs,
        'PRIMARY_FIRESIM_OVN': fs_specs,
    }


def compute_j141_blind_counts(data, pops):
    """Step 3: outcome-blind causal D(u, d) availability and trigger counts before outcomes."""
    out = {}
    adr_map = data['adr_map']
    sorted_adr = data['sorted_adr_dates']
    for pop_name, specs in pops.items():
        d_vals = [float(tr['d_pts']) for tr in specs if tr['d_pts'] is not None]
        n_trig_k15 = 0
        for tr in specs:
            tsess = store.load_session(tr['session_date'], 'NQ')
            if tsess is None or len(tsess) == 0:
                continue
            sec, px = tsess['sec'].values, tsess['price'].values
            band = FILLS.live_band(tr['delay_s'])
            adr = adr20_for_session(adr_map, sorted_adr, tr['eff_d'])
            trig_pts = max(J141_K * tr['risk_pts'], ADR_FLOOR_MULT * adr if np.isfinite(adr) else 0.0)
            res = simulate_timed_profit_lock(
                sec, px, tr['t_dec'], tr['t_close'], tr['side'],
                tr['entry_lo'], tr['entry_hi'], tr['stop'], band,
                rth=tr['rth'], trigger_pts=trig_pts, lock_frac=0.50, mode='TRAIL_LOCK',
            )
            if res['filled'] and res['triggered']:
                n_trig_k15 += 1
        out[pop_name] = {
            'n_specs': len(specs),
            'n_with_causal_d': len(d_vals),
            'd_pts_median': round(float(np.median(d_vals)), 2) if d_vals else None,
            'd_pts_min': round(float(np.min(d_vals)), 2) if d_vals else None,
            'd_pts_max': round(float(np.max(d_vals)), 2) if d_vals else None,
            'n_triggered_k15': n_trig_k15,
        }
    return out


def eval_j141_population(pop_name, specs, adr_map, sorted_adr_dates, run_placebos=True):
    """Evaluate BASELINE, IMMEDIATE (B6), DELAYED_30M (B8), and SIGMA_DELAYED (B10) on OVN."""
    band_cache = {}
    by_sess = defaultdict(list)
    for idx, tr in enumerate(specs):
        by_sess[tr['session_date']].append((idx, tr))

    results = {'BASELINE': [None] * len(specs)}
    for f in J141_F_GRID:
        results[('IMMEDIATE', f)] = [None] * len(specs)
        results[('DELAYED_30M', f)] = [None] * len(specs)
        results[('SIGMA_M0_PARITY', f)] = [None] * len(specs)
        for m in J141_M_GRID:
            results[('SIGMA_DELAYED', m, f)] = [None] * len(specs)

    for sess_d, items in sorted(by_sess.items()):
        tsess = store.load_session(sess_d, 'NQ')
        if tsess is None or len(tsess) == 0:
            continue
        sec, px = tsess['sec'].values, tsess['price'].values
        for idx, tr in items:
            band = band_cache.setdefault(tr['delay_s'], FILLS.live_band(tr['delay_s']))
            r0 = simulate_timed_profit_lock(
                sec, px, tr['t_dec'], tr['t_close'], tr['side'],
                tr['entry_lo'], tr['entry_hi'], tr['stop'], band,
                rth=tr['rth'], mode='BASELINE',
            )
            results['BASELINE'][idx] = r0
            adr = adr20_for_session(adr_map, sorted_adr_dates, tr['eff_d'])
            floor_pts = ADR_FLOOR_MULT * adr if np.isfinite(adr) else 0.0
            trig_pts = max(J141_K * tr['risk_pts'], floor_pts)
            for f in J141_F_GRID:
                r_imm = simulate_timed_profit_lock(
                    sec, px, tr['t_dec'], tr['t_close'], tr['side'],
                    tr['entry_lo'], tr['entry_hi'], tr['stop'], band,
                    rth=tr['rth'], trigger_pts=trig_pts, lock_frac=f, mode='TRAIL_LOCK',
                )
                r_d30 = simulate_timed_profit_lock(
                    sec, px, tr['t_dec'], tr['t_close'], tr['side'],
                    tr['entry_lo'], tr['entry_hi'], tr['stop'], band,
                    rth=tr['rth'], trigger_pts=trig_pts, lock_frac=f, mode='DELAYED_TRAIL', delay_s=J139_DELAY_S,
                )
                r_m0 = simulate_timed_profit_lock(
                    sec, px, tr['t_dec'], tr['t_close'], tr['side'],
                    tr['entry_lo'], tr['entry_hi'], tr['stop'], band,
                    rth=tr['rth'], trigger_pts=trig_pts, lock_frac=f, mode='SIGMA_DELAYED_TRAIL',
                    sigma_m=0.0, d_pts=tr['d_pts'],
                )
                if r0['filled']:
                    for rc in (r_imm, r_d30, r_m0):
                        assert abs(rc['entry'] - r0['entry']) < 1e-9, f'Entry parity violation in {pop_name}'
                    assert abs(r_m0['dollars'] - r_imm['dollars']) < 1e-9, f'm=0 parity violation in {pop_name}'
                results[('IMMEDIATE', f)][idx] = r_imm
                results[('DELAYED_30M', f)][idx] = r_d30
                results[('SIGMA_M0_PARITY', f)][idx] = r_m0
                for m in J141_M_GRID:
                    r_sig = simulate_timed_profit_lock(
                        sec, px, tr['t_dec'], tr['t_close'], tr['side'],
                        tr['entry_lo'], tr['entry_hi'], tr['stop'], band,
                        rth=tr['rth'], trigger_pts=trig_pts, lock_frac=f, mode='SIGMA_DELAYED_TRAIL',
                        sigma_m=m, d_pts=tr['d_pts'],
                    )
                    if r0['filled']:
                        assert abs(r_sig['entry'] - r0['entry']) < 1e-9, f'Entry parity violation in {pop_name}'
                    results[('SIGMA_DELAYED', m, f)][idx] = r_sig

    base_res = results['BASELINE']
    valid_idx = [i for i, r in enumerate(base_res) if r is not None and r['filled']]
    dates_v = [specs[i]['eff_d'] for i in valid_idx]
    eras_v = [specs[i]['era'] for i in valid_idx]
    base_y = np.array([base_res[i]['dollars'] for i in valid_idx], dtype=float)

    def _summarize(label, res_list, do_rand_post=False):
        y_c = np.array([res_list[i]['dollars'] for i in valid_idx], dtype=float)
        trig_c = np.array([bool(res_list[i]['triggered']) for i in valid_idx], dtype=bool)
        armed_c = np.array([bool(res_list[i].get('lock_armed', False)) for i in valid_idx], dtype=bool)
        waits_min = [
            (float(res_list[i]['t_arm']) - float(res_list[i]['t_trigger'])) / 60.0
            for i in valid_idx
            if res_list[i]['triggered'] and res_list[i].get('lock_armed') and math.isfinite(float(res_list[i].get('t_arm', float('nan'))))
        ]
        d_y = y_c - base_y
        st_all = day_blocked_stats(dates_v, d_y, seed=SEED_B)
        if len(d_y) > 1:
            jk_trade_min = round(float(d_y.sum() - d_y[int(np.argmax(d_y))]), 2)
            day_sums_jk = pd.Series(d_y).groupby(dates_v).sum()
            jk_day_min = round(float(d_y.sum() - day_sums_jk.max()), 2) if len(day_sums_jk) > 1 else round(float(d_y.sum()), 2)
        else:
            jk_trade_min = round(float(d_y.sum()), 2)
            jk_day_min = round(float(d_y.sum()), 2)

        splits = {}
        for era_name in sorted(set(eras_v)):
            emask = np.array([e == era_name for e in eras_v])
            if emask.any():
                splits[era_name] = {
                    'n': int(emask.sum()),
                    'n_trig': int((trig_c & emask).sum()),
                    'n_armed': int((armed_c & emask).sum()),
                    'delta_total': round(float(d_y[emask].sum()), 2),
                    'delta_mean': round(float(d_y[emask].mean()), 2),
                }

        p_rand_exit = None
        if do_rand_post and trig_c.sum() > 0:
            rng = np.random.default_rng(SEED_B)
            trig_indices = [valid_idx[ii] for ii in range(len(valid_idx)) if trig_c[ii]]
            by_s_trig = defaultdict(list)
            for ii_t in trig_indices:
                by_s_trig[specs[ii_t]['session_date']].append(ii_t)
            rand_totals = np.zeros(N_PLACEBO_B, dtype=float)
            for sd_t, idxs_t in sorted(by_s_trig.items()):
                tsess = store.load_session(sd_t, 'NQ')
                sec_s, px_s = tsess['sec'].values, tsess['price'].values
                for ii_t in idxs_t:
                    tr = specs[ii_t]
                    t0 = float(res_list[ii_t]['t_trigger'])
                    t1_ex = float(base_res[ii_t]['t_exit'])
                    if t1_ex <= t0:
                        continue
                    band = band_cache[tr['delay_s']]
                    slip = band.slip(tr['rth'])
                    ent_px = float(base_res[ii_t]['entry'])
                    y0 = float(base_res[ii_t]['dollars'])
                    ts_rand = rng.uniform(t0, t1_ex, size=N_PLACEBO_B)
                    idxs_r = np.clip(np.searchsorted(sec_s, ts_rand, side='left'), 0, len(px_s) - 1)
                    ex_pxs = px_s[idxs_r] - tr['side'] * slip
                    y_rands = (ex_pxs - ent_px) * tr['side'] * FILLS.DOLLARS_PER_POINT - FILLS.COMMISSION_RT
                    rand_totals += (y_rands - y0)
            p_rand_exit = round(float((rand_totals >= float(d_y.sum())).mean()), 4)

        return {
            'rule': label,
            'n_filled': len(valid_idx),
            'n_triggered': int(trig_c.sum()),
            'n_armed': int(armed_c.sum()),
            'wait_min_median': round(float(np.median(waits_min)), 1) if waits_min else None,
            'wait_min_iqr': [round(float(np.percentile(waits_min, 25)), 1), round(float(np.percentile(waits_min, 75)), 1)] if waits_min else None,
            'wait_min_range': [round(float(np.min(waits_min)), 1), round(float(np.max(waits_min)), 1)] if waits_min else None,
            'base_total': round(float(base_y.sum()), 2),
            'lock_total': round(float(y_c.sum()), 2),
            'delta_total': round(float(d_y.sum()), 2),
            'delta_mean_all': st_all['mean_per_trade'],
            'delta_mean_triggered': round(float(d_y[trig_c].mean()), 2) if trig_c.sum() > 0 else 0.0,
            'ci80_trade': st_all['ci80_trade'],
            'ci95_trade': st_all['ci95_trade'],
            'p_two': st_all['p_two'],
            'jk_trade_min': jk_trade_min,
            'jk_day_min': jk_day_min,
            'p_rand_post_trigger': p_rand_exit,
            'splits': splits,
        }

    imm_cells = [_summarize(f'IMMEDIATE_k={J141_K}_f={f}', results[('IMMEDIATE', f)], do_rand_post=run_placebos) for f in J141_F_GRID]
    d30_cells = [_summarize(f'DELAYED_30M_k={J141_K}_f={f}', results[('DELAYED_30M', f)], do_rand_post=run_placebos) for f in J141_F_GRID]
    sigma_cells = []
    for m in J141_M_GRID:
        for f in J141_F_GRID:
            c = _summarize(f'SIGMA_m={m}_k={J141_K}_f={f}', results[('SIGMA_DELAYED', m, f)], do_rand_post=run_placebos)
            c['m'] = m
            c['k'] = J141_K
            c['f'] = f
            imm_ref = next(x for x in imm_cells if x['rule'].endswith(f'_f={f}'))
            d30_ref = next(x for x in d30_cells if x['rule'].endswith(f'_f={f}'))
            c['sigma_minus_immediate'] = round(c['delta_total'] - imm_ref['delta_total'], 2)
            c['sigma_minus_delayed_30m'] = round(c['delta_total'] - d30_ref['delta_total'], 2)
            sigma_cells.append(c)

    # Randomized-direction placebo (200 seeds, cv-029) on best SIGMA_DELAYED cell
    dir_placebo = None
    if run_placebos and len(valid_idx) > 0:
        best_s = max(sigma_cells, key=lambda c: c['delta_total'])
        if best_s['n_triggered'] > 0:
            rng = np.random.default_rng(SEED_B + 141)
            dir_deltas = np.zeros(N_PLACEBO_B, dtype=float)
            for sess_d, items in sorted(by_sess.items()):
                tsess = store.load_session(sess_d, 'NQ')
                if tsess is None or len(tsess) == 0:
                    continue
                sec_s, px_s = tsess['sec'].values, tsess['price'].values
                for idx, tr in items:
                    if idx not in valid_idx or tr['risk_pts'] < MIN_RISK_PTS:
                        continue
                    band = band_cache[tr['delay_s']]
                    adr = adr20_for_session(adr_map, sorted_adr_dates, tr['eff_d'])
                    trig_pts = max(J141_K * tr['risk_pts'], ADR_FLOOR_MULT * adr if np.isfinite(adr) else 0.0)
                    for b_i in range(N_PLACEBO_B):
                        s_rand = 1 if rng.random() < 0.5 else -1
                        stop_r = float(tr['entry_px_raw']) + s_rand * FILLS.TICK - s_rand * tr['risk_pts']
                        r0 = simulate_timed_profit_lock(sec_s, px_s, tr['t_dec'], tr['t_close'], s_rand, tr['entry_lo'], tr['entry_hi'], stop_r, band, rth=tr['rth'], mode='BASELINE')
                        r1 = simulate_timed_profit_lock(
                            sec_s, px_s, tr['t_dec'], tr['t_close'], s_rand, tr['entry_lo'], tr['entry_hi'], stop_r, band,
                            rth=tr['rth'], trigger_pts=trig_pts, lock_frac=best_s['f'], mode='SIGMA_DELAYED_TRAIL',
                            sigma_m=best_s['m'], d_pts=tr['d_pts'],
                        )
                        if r0['filled'] and r1['filled']:
                            dir_deltas[b_i] += (float(r1['dollars']) - float(r0['dollars']))
            dir_placebo = {
                'rule': best_s['rule'],
                'n_draws': N_PLACEBO_B,
                'mean_rand_dir_delta': round(float(dir_deltas.mean()), 2),
                'p_obs_beats_rand_dir': round(float((dir_deltas >= best_s['delta_total']).mean()), 4),
            }

    return {
        'population': pop_name,
        'n_filled': len(valid_idx),
        'base_total': round(float(base_y.sum()), 2),
        'immediate_cells': imm_cells,
        'delayed_30m_cells': d30_cells,
        'sigma_delayed_cells': sigma_cells,
        'dir_placebo': dir_placebo,
        '_sigma_results': {(m, f): results[('SIGMA_DELAYED', m, f)] for m in J141_M_GRID for f in J141_F_GRID},
    }


def run_j141(data, pops):
    """Run J141 Amendment 3 (B10 sigma-clock delayed trail) on J119 OVN + fire_sim OVN + B0 cascade."""
    adr_map = data['adr_map']
    sorted_adr = data['sorted_adr_dates']

    res_j119 = eval_j141_population('PRIMARY_J119_OVN', pops['PRIMARY_J119_OVN'], adr_map, sorted_adr, run_placebos=True)
    res_fs = eval_j141_population('PRIMARY_FIRESIM_OVN', pops['PRIMARY_FIRESIM_OVN'], adr_map, sorted_adr, run_placebos=True)

    # Holm over the 4 counted SIGMA_DELAYED cells on PRIMARY_J119_OVN (and 8 across both OVN pops)
    j119_p = [c['p_two'] for c in res_j119['sigma_delayed_cells']]
    j119_holm = holm_adjust(j119_p)
    for c, hp in zip(res_j119['sigma_delayed_cells'], j119_holm):
        c['holm_p_4cells'] = round(float(hp), 4)

    all_p = j119_p + [c['p_two'] for c in res_fs['sigma_delayed_cells']]
    all_holm = holm_adjust(all_p)
    for c, hp in zip(res_fs['sigma_delayed_cells'], all_holm[4:]):
        c['holm_p_8cells'] = round(float(hp), 4)

    # Combined B0 cascade (hr-073) for PRIMARY_FIRESIM_OVN SIGMA_DELAYED cells
    fires = data['fires']
    all_days = data['all_days']
    bm = data['bm']
    scm = data['scm']
    tc = FSE.TickSessionCache()
    records = FSE.prepare_fire_records(fires, tc)
    day_mask, day_reasons = T._compute_day_gate_and_reasons(fires, all_days, 's2', None)
    prop_lim = T.DEFAULT_CHAMPION_SPEC.get('prop_risk_limit')
    if prop_lim is not None:
        udirs = fires['unit_dir'].astype(str).values
        dates_f = fires['eff_session_date'].astype(str).values
        for i in range(len(fires)):
            st = data['us'].get((udirs[i], dates_f[i]))
            if st and st['p95_loss'] > float(prop_lim) and day_mask[i]:
                day_mask[i] = False
                day_reasons[i] = 'PROP_RISK_CAP'
    sig_cls = [scm.get(int(fid), 'NEUTRAL') for fid in fires['id'].astype(int).values]

    def _run_b0_ov(ov_map):
        mod_records = []
        for rec in records:
            r_copy = dict(rec)
            if rec['id'] in ov_map:
                ny, net_ns = ov_map[rec['id']]
                r_copy['orig_y'] = ny
                r_copy['et_exit_ns'] = net_ns
                r_copy['orig_book_exit_ns'] = net_ns
            mod_records.append(r_copy)
        n = len(mod_records)
        epnl = np.zeros(n, dtype=float)
        tk = np.zeros(n, dtype=bool)
        s_i = 0
        while s_i < n:
            d = mod_records[s_i]['eff_d']
            e_i = s_i + 1
            while e_i < n and mod_records[e_i]['eff_d'] == d:
                e_i += 1
            t_s, p_s, _, _, _, _ = FSE.simulate_session(
                mod_records, s_i, e_i, day_mask, day_reasons, bm, sig_cls,
                tc, None, mode='BASELINE',
                use_offday=True, allow_demoted=False, exempt_frozen=True,
                dll=T.DAILY_LOSS_LIMIT_USD,
            )
            tk[s_i:e_i] = t_s
            epnl[s_i:e_i] = p_s
            s_i = e_i
        return tk, epnl

    tk0, epnl0 = _run_b0_ov({})
    b0_base_total = round(float(epnl0[tk0].sum()), 2)
    b0_daily = pd.Series(epnl0).groupby(fires['eff_session_date'].astype(str)).sum().reindex(all_days, fill_value=0.0)
    b0_base_pr = PR.race(b0_daily.values, n_paths=10000, horizon_days=250, block_days=5, floor=PR.ACCOUNT_FLOOR, target=PR.ACCOUNT_TARGET, seed=SEED_B)

    cascades = []
    fs_specs = pops['PRIMARY_FIRESIM_OVN']
    sigma_res_map = res_fs.pop('_sigma_results')
    res_j119.pop('_sigma_results', None)
    for m in J141_M_GRID:
        for f in J141_F_GRID:
            res_list = sigma_res_map[(m, f)]
            ov_map = {}
            for idx_s, tr in enumerate(fs_specs):
                r_s = res_list[idx_s]
                if r_s is not None and r_s['filled'] and r_s['outcome'] == 'LOCK_STOP_HIT':
                    open_us = store.session_open_utc_us(tr['session_date'])
                    ov_map[int(tr['fire_id'])] = (
                        float(r_s['dollars']),
                        FSE.sec_to_et_ns(open_us, float(r_s['t_exit'])),
                    )
            tk_c, epnl_c = _run_b0_ov(ov_map)
            c_tot = round(float(epnl_c[tk_c].sum()), 2)
            daily_c = pd.Series(epnl_c).groupby(fires['eff_session_date'].astype(str)).sum().reindex(all_days, fill_value=0.0)
            pr_c = PR.race(daily_c.values, n_paths=10000, horizon_days=250, block_days=5, floor=PR.ACCOUNT_FLOOR, target=PR.ACCOUNT_TARGET, seed=SEED_B)
            cascades.append({
                'rule': f'SIGMA_m={m}_k={J141_K}_f={f}',
                'n_exits_changed': len(ov_map),
                'b0_total': b0_base_total,
                'cascade_total': c_tot,
                'delta_b0': round(c_tot - b0_base_total, 2),
                'pass_race_base': round(b0_base_pr['p_pass'], 4),
                'pass_race_cascade': round(pr_c['p_pass'], 4),
            })

    return {
        'PRIMARY_J119_OVN': res_j119,
        'PRIMARY_FIRESIM_OVN': res_fs,
        'b0_cascades': cascades,
        'holm_min_4cells_j119': round(float(min(j119_holm)), 4),
        'holm_min_8cells_both': round(float(min(all_holm)), 4),
    }


def available_non_sealed_tick_dates():
    """Return sorted list of NQ tick session dates excluding sealed window and >= FORWARD_CUTOFF."""
    nq_dir = os.path.join(store.TICKS, 'NQ')
    dates = []
    if os.path.isdir(nq_dir):
        for fn in os.listdir(nq_dir):
            if fn.endswith('.parquet'):
                d = fn[:-8]
                if not (SEALED_START <= d <= SEALED_END) and d < FORWARD_CUTOFF:
                    dates.append(d)
    dates.sort()
    return dates


def load_j142_events(events_path=None):
    """Load exported MAJOR_PIVOT_DEFENDED_BREAK events and assert zero sealed/post-cutoff dates."""
    if events_path is None:
        events_path = os.path.join(ROOT, 'reports', 'major_pivot_j142_events.json')
    with open(events_path, 'r', encoding='utf-8') as fh:
        payload = json.load(fh)
    events = payload['events']
    assert_non_sealed_and_pre_forward([e['date'] for e in events], label='j142_events_date')
    assert_non_sealed_and_pre_forward([e['entry_time'][:10] for e in events], label='j142_events_entry')
    return payload


def load_j142_tick_span(entry_time_str, hold_min, avail_dates=None):
    """Load tick arrays (sec, px, t_dec, t_close) across 1-2 non-sealed CME sessions for an uncapped hold."""
    if avail_dates is None:
        avail_dates = available_non_sealed_tick_dates()
    dt_entry = dt.datetime.strptime(entry_time_str, '%Y-%m-%d %H:%M:%S').replace(tzinfo=store.ET)
    t_dec_us = int(dt_entry.timestamp() * 1_000_000)
    t_close_us = t_dec_us + int(hold_min) * 60 * 1_000_000

    span_dates = []
    for d in avail_dates:
        o_us = store.session_open_utc_us(d)
        c_us = store.session_close_utc_us(d)
        if c_us >= t_dec_us and o_us <= t_close_us:
            span_dates.append(d)
    if not span_dates:
        return None
    assert_non_sealed_and_pre_forward(span_dates, label='j142_tick_span')

    open0_us = store.session_open_utc_us(span_dates[0])
    parts = []
    for d in span_dates:
        tsess = store.load_session(d, 'NQ')
        if tsess is None or len(tsess) == 0:
            continue
        sub = tsess[(tsess['ts_us'] >= t_dec_us - 60_000_000) & (tsess['ts_us'] <= t_close_us + 60_000_000)]
        if len(sub) > 0:
            parts.append(sub[['ts_us', 'price']])
    if not parts:
        return None
    cat = pd.concat(parts, ignore_index=True).sort_values('ts_us', kind='mergesort')
    sec = ((cat['ts_us'].to_numpy(dtype=np.int64) - open0_us) / 1e6).astype(float)
    px = cat['price'].to_numpy(dtype=float)
    t_dec = (t_dec_us - open0_us) / 1e6
    t_close = (t_close_us - open0_us) / 1e6
    return {
        'sec': sec,
        'px': px,
        't_dec': float(t_dec),
        't_close': float(t_close),
        'span_dates': span_dates,
    }


def compute_j142_blind_counts(events, adr_map, sorted_adr_dates, avail_dates=None):
    """Outcome-blind trigger counts per session and k (never reads stop/target/P&L)."""
    if avail_dates is None:
        avail_dates = available_non_sealed_tick_dates()
    counts = {}
    for sess_name in ('RTH', 'GLOBEX'):
        sub = [e for e in events if e['session'] == sess_name]
        by_k = {str(k): 0 for k in PART_B_K_GRID}
        elig = 0
        for e in sub:
            if float(e['risk_pts']) < MIN_RISK_PTS:
                continue
            sp = load_j142_tick_span(e['entry_time'], e['live_hold_min'], avail_dates=avail_dates)
            if sp is None:
                continue
            sec, px, t_dec, t_close = sp['sec'], sp['px'], sp['t_dec'], sp['t_close']
            ie = int(np.searchsorted(sec, t_dec, side='left'))
            iend = int(np.searchsorted(sec, t_close, side='left'))
            if ie >= len(sec) or ie >= iend:
                continue
            elig += 1
            entry_px = float(px[ie])
            side = int(e['side'])
            # Causal 1-min bar-close path up to t_close (no stop/target check)
            k0 = math.floor(float(sec[ie]) / 60.0) + 1
            k1 = math.floor(min(t_close, float(sec[min(iend, len(px) - 1)])) / 60.0)
            if k1 < k0:
                continue
            ckpts = np.arange(k0, k1 + 1, dtype=np.int64) * 60.0
            c_idxs = np.clip(np.searchsorted(sec, ckpts, side='right') - 1, ie, len(px) - 1)
            max_fav = float((side * (px[c_idxs] - entry_px)).max())
            adr = adr20_for_session(adr_map, sorted_adr_dates, e['date'])
            floor_pts = ADR_FLOOR_MULT * adr if np.isfinite(adr) else 0.0
            for k in PART_B_K_GRID:
                trig_pts = max(k * float(e['risk_pts']), floor_pts)
                if max_fav >= trig_pts:
                    by_k[str(k)] += 1
        counts[sess_name] = {'n_events': len(sub), 'n_eligible': elig, 'triggers_by_k': by_k}
    return counts


def eval_j142_session(session_name, sess_events, adr_map, sorted_adr_dates, avail_dates=None, run_placebos=True):
    """Evaluate BASELINE, IMMEDIATE (B6), and DELAYED_30M (B8) on one MAJOR_PIVOT_DEFENDED_BREAK session."""
    if avail_dates is None:
        avail_dates = available_non_sealed_tick_dates()
    rth = (session_name == 'RTH')
    band = FILLS.live_band(0.0)
    slip = band.slip(rth)

    arm_defs = [
        ('IMMEDIATE', 'TRAIL_LOCK', 0.0),
        ('DELAYED_30M', 'DELAYED_TRAIL', J139_DELAY_S),
    ]
    results = {'BASELINE': [None] * len(sess_events)}
    for aname, _, _ in arm_defs:
        for k in PART_B_K_GRID:
            for f in PART_B_F_GRID:
                results[(aname, k, f)] = [None] * len(sess_events)

    spans = [None] * len(sess_events)
    for idx, e in enumerate(sess_events):
        sp = load_j142_tick_span(e['entry_time'], e['live_hold_min'], avail_dates=avail_dates)
        if sp is None:
            continue
        spans[idx] = sp
        sec, px, t_dec, t_close = sp['sec'], sp['px'], sp['t_dec'], sp['t_close']
        r0 = simulate_timed_profit_lock(
            sec, px, t_dec, t_close, int(e['side']),
            -1e9, 1e9, float(e['stop']), band,
            rth=rth, mode='BASELINE', t1=float(e['target']),
        )
        results['BASELINE'][idx] = r0
        adr = adr20_for_session(adr_map, sorted_adr_dates, e['date'])
        floor_pts = ADR_FLOOR_MULT * adr if np.isfinite(adr) else 0.0
        for aname, mode, d_s in arm_defs:
            for k in PART_B_K_GRID:
                trig_pts = max(k * float(e['risk_pts']), floor_pts)
                m_eff = 'BASELINE' if float(e['risk_pts']) < MIN_RISK_PTS else mode
                for f in PART_B_F_GRID:
                    rc = simulate_timed_profit_lock(
                        sec, px, t_dec, t_close, int(e['side']),
                        -1e9, 1e9, float(e['stop']), band,
                        rth=rth, trigger_pts=trig_pts, lock_frac=f,
                        mode=m_eff, risk_pts=float(e['risk_pts']),
                        t1=float(e['target']), delay_s=d_s,
                    )
                    if r0['filled'] and rc['filled']:
                        assert abs(rc['entry'] - r0['entry']) < 1e-9, f'Entry parity violation in J142 {session_name}'
                    results[(aname, k, f)][idx] = rc

    base_res = results['BASELINE']
    valid_idx = [i for i, r in enumerate(base_res) if r is not None and r['filled']]
    dates_v = [sess_events[i]['date'] for i in valid_idx]
    eras_v = [sess_events[i]['era'] for i in valid_idx]
    base_y = np.array([base_res[i]['dollars'] for i in valid_idx], dtype=float)
    half_n = len(valid_idx) // 2

    def _summarize_cell(key, res_list):
        y_c = np.array([res_list[i]['dollars'] for i in valid_idx], dtype=float)
        trig_c = np.array([bool(res_list[i]['triggered']) for i in valid_idx], dtype=bool)
        d_y = y_c - base_y
        st_all = day_blocked_stats(dates_v, d_y, seed=SEED_B)

        if len(d_y) > 1:
            jk_trade_min = round(float(d_y.sum() - d_y[int(np.argmax(d_y))]), 2)
            day_sums_jk = pd.Series(d_y).groupby(dates_v).sum()
            jk_day_min = round(float(d_y.sum() - day_sums_jk.max()), 2) if len(day_sums_jk) > 1 else round(float(d_y.sum()), 2)
        else:
            jk_trade_min = round(float(d_y.sum()), 2)
            jk_day_min = round(float(d_y.sum()), 2)

        halves = {
            'H1': {'n': half_n, 'n_trig': int(trig_c[:half_n].sum()), 'delta_total': round(float(d_y[:half_n].sum()), 2)},
            'H2': {'n': len(valid_idx) - half_n, 'n_trig': int(trig_c[half_n:].sum()), 'delta_total': round(float(d_y[half_n:].sum()), 2)},
        }
        eras = {}
        for era_name in ('PRE_SEAL', 'POST_SEAL'):
            emask = np.array([er == era_name for er in eras_v])
            if emask.any():
                eras[era_name] = {
                    'n': int(emask.sum()),
                    'n_trig': int((trig_c & emask).sum()),
                    'delta_total': round(float(d_y[emask].sum()), 2),
                    'delta_mean': round(float(d_y[emask].mean()), 2),
                }

        p_rand_exit = None
        if run_placebos and trig_c.sum() > 0:
            rng = np.random.default_rng(SEED_B + (1 if session_name == 'RTH' else 2))
            rand_totals = np.zeros(N_PLACEBO_B, dtype=float)
            for ii, idx_ev in enumerate(valid_idx):
                if not trig_c[ii]:
                    continue
                sp = spans[idx_ev]
                sec, px = sp['sec'], sp['px']
                t0 = float(res_list[idx_ev]['t_trigger'])
                t1_ex = float(base_res[idx_ev]['t_exit'])
                if t1_ex <= t0:
                    continue
                side = int(sess_events[idx_ev]['side'])
                ent_px = float(base_res[idx_ev]['entry'])
                y0 = float(base_res[idx_ev]['dollars'])
                ts_rand = rng.uniform(t0, t1_ex, size=N_PLACEBO_B)
                idxs_r = np.clip(np.searchsorted(sec, ts_rand, side='left'), 0, len(px) - 1)
                ex_pxs = px[idxs_r] - side * slip
                y_rands = (ex_pxs - ent_px) * side * FILLS.DOLLARS_PER_POINT - FILLS.COMMISSION_RT
                rand_totals += (y_rands - y0)
            p_rand_exit = round(float((rand_totals >= float(d_y.sum())).mean()), 4)

        return {
            'session': session_name,
            'arm': key[0], 'k': key[1], 'f': key[2],
            'rule': f'{key[0]}_k={key[1]}_f={key[2]}',
            'n_filled': len(valid_idx),
            'n_triggered': int(trig_c.sum()),
            'base_total': round(float(base_y.sum()), 2),
            'lock_total': round(float(y_c.sum()), 2),
            'delta_total': round(float(d_y.sum()), 2),
            'delta_mean_all': st_all['mean_per_trade'],
            'delta_mean_triggered': round(float(d_y[trig_c].mean()), 2) if trig_c.sum() > 0 else 0.0,
            'ci80_trade': st_all['ci80_trade'],
            'ci95_trade': st_all['ci95_trade'],
            'p_two': st_all['p_two'],
            'jk_trade_min': jk_trade_min,
            'jk_day_min': jk_day_min,
            'halves': halves,
            'eras': eras,
            'p_rand_post_trigger': p_rand_exit,
        }

    cells = []
    for aname, _, _ in arm_defs:
        for k in PART_B_K_GRID:
            for f in PART_B_F_GRID:
                cells.append(_summarize_cell((aname, k, f), results[(aname, k, f)]))

    dir_placebos = {}
    if run_placebos and len(valid_idx) > 0:
        for aname, mode, d_s in arm_defs:
            arm_cells = [c for c in cells if c['arm'] == aname]
            best_c = max(arm_cells, key=lambda c: c['delta_total'])
            if best_c['n_triggered'] <= 0:
                continue
            rng = np.random.default_rng(SEED_B + 142 + (10 if aname == 'IMMEDIATE' else 20) + (1 if rth else 2))
            dir_deltas = np.zeros(N_PLACEBO_B, dtype=float)
            bk, bf = best_c['k'], best_c['f']
            for idx_ev in valid_idx:
                e = sess_events[idx_ev]
                sp = spans[idx_ev]
                sec, px, t_dec, t_close = sp['sec'], sp['px'], sp['t_dec'], sp['t_close']
                adr = adr20_for_session(adr_map, sorted_adr_dates, e['date'])
                trig_pts = max(bk * float(e['risk_pts']), ADR_FLOOR_MULT * adr if np.isfinite(adr) else 0.0)
                t1_dist = abs(float(e['target']) - float(e['entry_price']))
                for b_i in range(N_PLACEBO_B):
                    s_rand = 1 if rng.random() < 0.5 else -1
                    stop_r = float(e['entry_price']) - s_rand * float(e['risk_pts'])
                    t1_r = float(e['entry_price']) + s_rand * t1_dist
                    r0 = simulate_timed_profit_lock(sec, px, t_dec, t_close, s_rand, -1e9, 1e9, stop_r, band, rth=rth, mode='BASELINE', t1=t1_r)
                    r1 = simulate_timed_profit_lock(sec, px, t_dec, t_close, s_rand, -1e9, 1e9, stop_r, band, rth=rth, trigger_pts=trig_pts, lock_frac=bf, mode=mode, t1=t1_r, delay_s=d_s)
                    if r0['filled'] and r1['filled']:
                        dir_deltas[b_i] += (float(r1['dollars']) - float(r0['dollars']))
            dir_placebos[aname] = {
                'rule': best_c['rule'],
                'delta_total': best_c['delta_total'],
                'n_draws': N_PLACEBO_B,
                'mean_rand_dir_delta': round(float(dir_deltas.mean()), 2),
                'p_obs_beats_rand_dir': round(float((dir_deltas >= best_c['delta_total']).mean()), 4),
            }

    return {
        'session': session_name,
        'n_events': len(sess_events),
        'n_filled': len(valid_idx),
        'base_total': round(float(base_y.sum()), 2),
        'base_mean': round(float(base_y.mean()), 2) if len(base_y) else 0.0,
        'cells': cells,
        'dir_placebos': dir_placebos,
    }


def run_j142(data, payload):
    """Run full J142 Amendment 5 (B11) evaluation across RTH & GLOBEX and Holm over family."""
    events = payload['events']
    avail = available_non_sealed_tick_dates()
    adr_map = data['adr_map']
    sorted_adr = data['sorted_adr_dates']

    rth_res = eval_j142_session('RTH', [e for e in events if e['session'] == 'RTH'], adr_map, sorted_adr, avail_dates=avail, run_placebos=True)
    glx_res = eval_j142_session('GLOBEX', [e for e in events if e['session'] == 'GLOBEX'], adr_map, sorted_adr, avail_dates=avail, run_placebos=True)

    j142_cells = rth_res['cells'] + glx_res['cells']
    p_j142 = [c['p_two'] for c in j142_cells]
    holm_j142 = holm_adjust(p_j142)
    for c, hp in zip(j142_cells, holm_j142):
        c['holm_p_j142'] = hp

    # Combined Holm across long_hold_profit_lock_20261127 (J138 22 + J139 60 + J142 24)
    prior_p = []
    j138_path = os.path.join(ROOT, 'reports', 'profit_capture_2026-11-27.json')
    if os.path.exists(j138_path):
        j138 = json.load(open(j138_path))
        pb = j138.get('part_b', {})
        for k in ('j119_ovn', 'firesim_ovn', 'firesim_poc'):
            for c in pb.get(k, {}).get('cells', []):
                prior_p.append(float(c['p_two']))
        for c in pb.get('firesim_ovn_adr20', {}).get('cells', []):
            prior_p.append(float(c['p_two']))
        for c in pb.get('b2_landmark_insample', {}).values():
            if isinstance(c, dict) and 'p_two' in c:
                prior_p.append(float(c['p_two']))
    j139_path = os.path.join(ROOT, 'reports', 'profit_capture_j139_2026-11-27.json')
    if os.path.exists(j139_path):
        j139 = json.load(open(j139_path))
        for pname, pres in j139.get('results', {}).get('populations', {}).items():
            if pres.get('meta', {}).get('counted'):
                for c in pres.get('delayed_30m_cells', []):
                    prior_p.append(float(c['p_two']))

    all_p = prior_p + p_j142
    holm_all = holm_adjust(all_p)
    for c, hp in zip(j142_cells, holm_all[len(prior_p):]):
        c['holm_p_family'] = hp

    return {
        'RTH': rth_res,
        'GLOBEX': glx_res,
        'j142_counted_tests': len(j142_cells),
        'prior_family_tests': len(prior_p),
        'total_family_tests': len(all_p),
        'holm_min_j142': min(holm_j142) if holm_j142 else 1.0,
        'holm_min_family': min(holm_all) if holm_all else 1.0,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--parity', action='store_true')
    ap.add_argument('--counts', action='store_true')
    ap.add_argument('--run-a', action='store_true')
    ap.add_argument('--run-b', action='store_true')
    ap.add_argument('--all', action='store_true')
    ap.add_argument('--j139-counts', action='store_true')
    ap.add_argument('--run-j139', action='store_true')
    ap.add_argument('--j141-counts', action='store_true')
    ap.add_argument('--run-j141', action='store_true')
    ap.add_argument('--j142-counts', action='store_true')
    ap.add_argument('--run-j142', action='store_true')
    args = ap.parse_args()

    data = load_all_context(WINDOW_END)

    if args.j142_counts or args.run_j142:
        payload = load_j142_events()
        counts = compute_j142_blind_counts(payload['events'], data['adr_map'], data['sorted_adr_dates'])
        if args.j142_counts:
            print('=== J142 STEP 1 & STEP 3: POPULATION & OUTCOME-BLIND COUNTS ===')
            print(json.dumps({
                'by_year_session': payload['by_year_session'],
                'parity_vs_active_setups': payload['parity_vs_active_setups'],
                'blind_counts': counts,
            }, indent=2))
            return
        j142_out = {
            'by_year_session': payload['by_year_session'],
            'parity_vs_active_setups': payload['parity_vs_active_setups'],
            'blind_counts': counts,
            'results': run_j142(data, payload),
        }
        os.makedirs(os.path.join(ROOT, 'reports'), exist_ok=True)
        out_path = os.path.join(ROOT, 'reports', 'profit_capture_j142_2026-11-27.json')
        with open(out_path, 'w', encoding='utf-8') as fh:
            json.dump(j142_out, fh, indent=2)
        print(f'Wrote {out_path}')
        return

    if args.j141_counts or args.run_j141:
        pops = build_j141_populations(data)
        pre = compute_j141_blind_counts(data, pops)
        if args.j141_counts:
            print('=== J141 STEP 3: CAUSAL D(u,d) & BLIND TRIGGER COUNTS ===')
            print(json.dumps(pre, indent=2))
            return
        j141_out = {'pre_outcome': pre, 'results': run_j141(data, pops)}
        os.makedirs(os.path.join(ROOT, 'reports'), exist_ok=True)
        out_path = os.path.join(ROOT, 'reports', 'profit_capture_j141_2026-11-27.json')
        with open(out_path, 'w', encoding='utf-8') as fh:
            json.dump(j141_out, fh, indent=2)
        print(f'Wrote {out_path}')
        return

    if args.j139_counts or args.run_j139:
        pops = build_j139_populations(data)
        pre = compute_j139_population_and_counts(data, pops)
        if args.j139_counts:
            print('=== J139 STEP 1 & STEP 3: POPULATION TABLE, PARITY & BLIND COUNTS ===')
            print(json.dumps(pre, indent=2))
            return
        j139_out = {'pre_outcome': pre, 'results': run_j139(data, pops)}
        os.makedirs(os.path.join(ROOT, 'reports'), exist_ok=True)
        out_path = os.path.join(ROOT, 'reports', 'profit_capture_j139_2026-11-27.json')
        with open(out_path, 'w', encoding='utf-8') as fh:
            json.dump(j139_out, fh, indent=2)
        print(f'Wrote {out_path}')
        return

    if args.parity or args.all:
        run_parity_checks(data)

    if args.counts:
        ca = compute_part_a_blind_counts(data)
        cb = compute_part_b_blind_counts(data)
        print('=== STEP 3: OUTCOME-BLIND COUNTS ===')
        print(json.dumps({'part_a': ca, 'part_b': cb}, indent=2))
        return

    out = {}
    if args.run_a or args.all:
        out['part_a'] = run_part_a(data)
    if args.run_b or args.all:
        out['part_b'] = run_part_b(data)

    if out:
        os.makedirs(os.path.join(ROOT, 'reports'), exist_ok=True)
        out_path = os.path.join(ROOT, 'reports', 'profit_capture_2026-11-27.json')
        with open(out_path, 'w', encoding='utf-8') as fh:
            json.dump(out, fh, indent=2)
        print(f'Wrote {out_path}')
        print(json.dumps(out, indent=2)[:4000])


if __name__ == '__main__':
    main()
