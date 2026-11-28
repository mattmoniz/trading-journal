#!/usr/bin/env python3
"""J119: Focused Review of OVERNIGHT_ORDERFLOW (Explore, History Only).

Prereg: docs/OVERNIGHT_ORDERFLOW_REVIEW_PREREG_20261126.md
Family: ovn_orderflow_review_20261126 (Look #567 + #569, Register row 197)

Covers:
  - Q1: Complete profile on 2026-07-09..2026-11-25 fire_sim + active_setups (plus 2026-11-26 note),
        verifying Claude's 15-fire core pass (review_ovn_orderflow_20261126.py).
  - Extended non-sealed bar-history reconstruction (2023-03-01..2025-05-16 + 2026-06-15..2026-11-25)
    matching overnightOrderflowEntryDetector.js (>=6 65-pt high/low legs by 12am ET, 18:00-21:00
    ask/bid volume flow sign, 400-pt stop, 14:30 ET exit, $2/pt, $2.00 RT commission).
  - Q2: 5 causal pre-decision condition splits (Direction x VIX1D/VIX v2 tercile, Globex range so far z,
        prior RTH day_type, weekday, fire time) with N >= 20 enforcement (hr-008).
  - Q3: Attribution & pool-exclusion recomputes for (a) B0 high-VIX loss, (b) T1_q75 Nov reversal,
        (c) B_K20_M010 vol-clock gain, (d) B5 vix1d_regime_standdown.
  - Q4: Prop-eval risk sizing (simulate_prop_eval + 1,000-seed day-block bootstrap P(bust)) and
        candidate rules R1..R3 with 200-seed matched-count placebos + Holm step-down (alpha=0.10).

Strictly read-only DB SELECTs; sealed window 2025-05-17..2026-06-14 and dates >= 2026-11-27 never read;
blind forward streams masked via tournament.compute_blind_mask().

Usage:
  scripts/msm/guard.sh 1500 /home/mmoniz/trading-journal/scratch/.venv/bin/python -W ignore \
    scripts/fire_sim/ovn_orderflow_full_review.py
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
import psycopg2

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (HERE, os.path.join(ROOT, 'scripts', 'msm')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import engine_b_ml as EB  # noqa: E402
import intraday_brakes as ib  # noqa: E402
import recheck_j110_t1_q75 as R110  # noqa: E402
import recheck_j116_vol_clock as R116  # noqa: E402
import switch_day_replay as SD  # noqa: E402
import tournament as T  # noqa: E402

WINDOW_START = '2026-07-09'
WINDOW_END = '2026-11-25'
H1_END = '2026-10-10'
H2_START = '2026-10-13'
SEALED_START = '2025-05-17'
SEALED_END = '2026-06-14'
FORWARD_CUTOFF = '2026-11-27'

DOLLARS_PER_PT = 2.0
COMMISSION_RT = 2.0
TICK = 0.25
OVN_MIN_LEGS = 6
ROTATION_R_PTS = 65.0
STOP_PTS_CALIBRATED = 400.0
EXIT_TIME_ET = '14:30'

N_BOOT = 2000
N_PROP_BOOT = 1000
N_PLACEBO = 200
BOOT_SEED = 20261126
Z80 = 1.2815515655446004
Z95 = 1.959963984540054


def _json_safe(obj):
    if isinstance(obj, dict):
        return {str(k): _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_json_safe(v) for v in obj]
    if isinstance(obj, (pd.Timestamp, dt.datetime, dt.date)):
        return str(obj)
    if isinstance(obj, np.integer):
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


def assert_non_sealed_and_pre_forward(dates, label='dates'):
    """Assert zero dates in sealed window 2025-05-17..2026-06-14 and zero dates >= 2026-11-27."""
    s = pd.Series(dates).astype(str).str.slice(0, 10)
    EB.assert_no_sealed_dates(s, label=label)
    bad_fwd = s[s >= FORWARD_CUTOFF]
    if len(bad_fwd) > 0:
        raise ValueError(f'FORWARD CUTOFF VIOLATION in {label}: {bad_fwd.iloc[0]} (count={len(bad_fwd)})')


def _nq_roll_week_dates(years=(2023, 2024, 2025, 2026, 2027)):
    """Exact NQ roll-week dates excluded in calibrate_overnight_orderflow_entry.mjs & test_ovn_orderflow_200pt_stop.mjs."""
    excluded = set()
    for yr in years:
        for mo in (3, 6, 9, 12):  # JS months [2,5,8,11] -> 1-based Mar, Jun, Sep, Dec
            d = dt.date(yr, mo, 1)
            thurs, fris = [], []
            while d.month == mo:
                if d.weekday() == 3:
                    thurs.append(d)
                if d.weekday() == 4:
                    fris.append(d)
                d += dt.timedelta(days=1)
            second_thu = thurs[1]
            third_fri = fris[2]
            monday_before = third_fri - dt.timedelta(days=4)
            cur = second_thu
            while cur <= monday_before:
                excluded.add(cur.isoformat())
                cur += dt.timedelta(days=1)
    return excluded


def detect_rotation_legs(highs, lows, r_pts=ROTATION_R_PTS):
    """Exact Python port of server/services/rotationDetector.js detectRotationLegs(bars, R=65)."""
    n = len(highs)
    if n == 0:
        return []
    legs = []
    running_high = float(highs[0])
    running_high_idx = 0
    running_low = float(lows[0])
    running_low_idx = 0
    pivot_is_low = None
    for i in range(n):
        hi = float(highs[i])
        lo = float(lows[i])
        if hi > running_high:
            running_high = hi
            running_high_idx = i
        if lo < running_low:
            running_low = lo
            running_low_idx = i
        confirmed = None
        if pivot_is_low is None:
            if running_high - lo >= r_pts:
                confirmed = ('DOWN', running_high_idx, i, round(running_high - lo))
                pivot_is_low = False
            elif hi - running_low >= r_pts:
                confirmed = ('UP', running_low_idx, i, round(hi - running_low))
                pivot_is_low = True
        elif pivot_is_low is True:
            if running_high - lo >= r_pts:
                confirmed = ('DOWN', running_high_idx, i, round(running_high - lo))
                pivot_is_low = False
        else:
            if hi - running_low >= r_pts:
                confirmed = ('UP', running_low_idx, i, round(hi - running_low))
                pivot_is_low = True
        if confirmed is not None:
            legs.append(confirmed)
            if pivot_is_low is False:
                running_low = lo
                running_low_idx = i
            else:
                running_high = hi
                running_high_idx = i
    return legs


def day_blocked_stats(dates, vals, n_boot=N_BOOT, seed=BOOT_SEED):
    """Compute distribution + day-blocked bootstrap CI80, CI95, and one-sided p_boot (>0)."""
    arr = np.asarray(vals, dtype=float)
    d_arr = np.asarray(dates, dtype=str)
    valid = np.isfinite(arr)
    arr, d_arr = arr[valid], d_arr[valid]
    n = int(len(arr))
    if n == 0:
        return {
            'n': 0, 'n_days': 0, 'sum': 0.0, 'mean': None, 'median': None, 'std': None,
            'min': None, 'p10': None, 'p25': None, 'p75': None, 'p90': None, 'max': None,
            'win_pct': None, 'payoff_ratio': None, 'p95_loss': None, 'max_dd': 0.0,
            'ci80_mean': None, 'ci95_mean': None, 'ci80_sum': None, 'ci95_sum': None,
            'p_boot_gt0': None, 'thin_n_lt20': True,
        }
    wins = arr[arr > 0.0]
    losses = arr[arr < 0.0]
    avg_w = float(wins.mean()) if len(wins) else 0.0
    avg_l = float(losses.mean()) if len(losses) else 0.0
    payoff = round(abs(avg_w / avg_l), 3) if avg_l < 0.0 else None
    p95_loss = round(float(np.quantile(-losses, 0.95)), 2) if len(losses) >= 3 else (round(float((-losses).max()), 2) if len(losses) else 0.0)

    daily = pd.Series(arr).groupby(d_arr, sort=True).sum()
    cnts_s = pd.Series(np.ones(n)).groupby(d_arr, sort=True).sum()
    cum = daily.cumsum()
    peaks = np.maximum.accumulate(np.insert(cum.values, 0, 0.0))[1:]
    max_dd = float(np.max(np.maximum(0.0, peaks - cum.values))) if len(cum) else 0.0

    g = int(len(daily))
    if g >= 2:
        sums = daily.values.astype(float)
        cnts = cnts_s.values.astype(float)
        rng = np.random.default_rng(int(seed))
        idx = rng.integers(0, g, size=(n_boot, g))
        boot_sums = sums[idx].sum(axis=1)
        boot_means = boot_sums / np.maximum(cnts[idx].sum(axis=1), 1.0)
        ci80_mean = [round(float(x), 2) for x in np.quantile(boot_means, [0.10, 0.90])]
        ci95_mean = [round(float(x), 2) for x in np.quantile(boot_means, [0.025, 0.975])]
        ci80_sum = [round(float(x), 2) for x in np.quantile(boot_sums, [0.10, 0.90])]
        ci95_sum = [round(float(x), 2) for x in np.quantile(boot_sums, [0.025, 0.975])]
        p_boot = round(float((1 + np.sum(boot_sums <= 0.0)) / (n_boot + 1)), 4)
    else:
        ci80_mean = ci95_mean = ci80_sum = ci95_sum = None
        p_boot = None

    return {
        'n': n,
        'n_days': g,
        'sum': round(float(arr.sum()), 2),
        'mean': round(float(arr.mean()), 2),
        'median': round(float(np.median(arr)), 2),
        'std': round(float(arr.std(ddof=1)), 2) if n >= 2 else 0.0,
        'min': round(float(arr.min()), 2),
        'p10': round(float(np.quantile(arr, 0.10)), 2),
        'p25': round(float(np.quantile(arr, 0.25)), 2),
        'p75': round(float(np.quantile(arr, 0.75)), 2),
        'p90': round(float(np.quantile(arr, 0.90)), 2),
        'max': round(float(arr.max()), 2),
        'win_pct': round(100.0 * float((arr > 0.0).mean()), 1),
        'payoff_ratio': payoff,
        'p95_loss': p95_loss,
        'max_dd': round(max_dd, 2),
        'ci80_mean': ci80_mean,
        'ci95_mean': ci95_mean,
        'ci80_sum': ci80_sum,
        'ci95_sum': ci95_sum,
        'p_boot_gt0': p_boot,
        'thin_n_lt20': n < 20,
    }


# ---------------------------------------------------------------------------
# Causal Pre-Decision Features (Strictly < eff_session_date & < floor_min(fired_ts))
# ---------------------------------------------------------------------------

def load_causal_context_tables(sealed_confirm=False):
    """Load read-only IV (VIX1D, VIX), acd_daily_log (non-sealed), and non-sealed 1m NQ bars."""
    conn = _pg_connect()
    try:
        iv_df = pd.read_sql(
            """
            SELECT trade_date::date AS trade_date, symbol, close::float AS close
            FROM iv_daily_history
            WHERE symbol IN ('VIX', 'VIX1D')
              AND close > 0
              AND trade_date < %s
            ORDER BY trade_date
            """,
            conn,
            params=(FORWARD_CUTOFF,),
        )
        acd_df = pd.read_sql(
            """
            SELECT trade_date::text AS trade_date, day_type
            FROM acd_daily_log
            WHERE (trade_date < %s OR trade_date >= %s)
              AND trade_date < %s
            ORDER BY trade_date
            """,
            conn,
            params=(SEALED_START, '2026-06-15', FORWARD_CUTOFF),
        )
        bars_df = pd.read_sql(
            """
            SELECT ts, open::float AS open, high::float AS high, low::float AS low,
                   close::float AS close,
                   COALESCE(bid_volume, 0)::float AS bid_volume,
                   COALESCE(ask_volume, 0)::float AS ask_volume
            FROM price_bars_primary
            WHERE symbol = 'NQ'
              AND ts >= '2023-03-01 00:00:00'
              AND ts < '2026-11-26 18:00:00'
              AND (ts < '2025-05-16 18:00:00' OR ts >= '2026-06-14 18:00:00')
            ORDER BY ts ASC
            """,
            conn,
        ) if not sealed_confirm else pd.read_sql(
            # SEALED CONFIRMATION ONLY (docs/PROFIT_CAPTURE_PREREG_20261127.md Amendment 4): the caller must have
            # spent the sealed look via spendSealedLook() first; bars of the sealed window only.
            """
            SELECT ts, open::float AS open, high::float AS high, low::float AS low,
                   close::float AS close,
                   COALESCE(bid_volume, 0)::float AS bid_volume,
                   COALESCE(ask_volume, 0)::float AS ask_volume
            FROM price_bars_primary
            WHERE symbol = 'NQ'
              AND ts >= '2025-05-16 18:00:00'
              AND ts < '2026-06-14 18:00:00'
            ORDER BY ts ASC
            """,
            conn,
        )
    finally:
        conn.close()

    bars_df['ts'] = pd.to_datetime(bars_df['ts'])
    bars_df = bars_df.drop_duplicates(subset=['ts'], keep='last').sort_values('ts').reset_index(drop=True)
    # Check effective session dates on bars (remember 2025-05-16 18:00+ would belong to 2025-05-19, excluded above)
    hm_b = bars_df['ts'].dt.hour * 60 + bars_df['ts'].dt.minute
    dow_b = bars_df['ts'].dt.dayofweek  # Mon=0..Sun=6
    shift_days = np.where(hm_b >= 1080, np.where(dow_b == 4, 3, 1), np.where(dow_b == 6, 1, np.where(dow_b == 5, 2, 0)))
    bars_df['eff_d'] = (bars_df['ts'] + pd.to_timedelta(shift_days, unit='D')).dt.date.astype(str)
    # Remove any stray sealed eff_d if any exist
    if sealed_confirm:
        bars_df = bars_df[(bars_df['eff_d'] >= SEALED_START) & (bars_df['eff_d'] <= SEALED_END)].reset_index(drop=True)
    else:
        bars_df = bars_df[~((bars_df['eff_d'] >= SEALED_START) & (bars_df['eff_d'] <= SEALED_END))].reset_index(drop=True)
        assert_non_sealed_and_pre_forward(bars_df['eff_d'], label='context_bars_eff_d')
    assert_non_sealed_and_pre_forward(acd_df['trade_date'], label='acd_daily_log')

    iv_piv = iv_df.pivot(index='trade_date', columns='symbol', values='close').sort_index()
    iv_piv.index = pd.to_datetime(iv_piv.index)
    return {'iv_v2': iv_piv, 'acd': acd_df, 'bars': bars_df}


def vix1d_vix_tercile_v2(iv_dates, ratios, eff_d):
    """Causal v2 VIX1D/VIX state for a session: latest close strictly BEFORE eff_d vs its 60 strictly prior closes.
    Shared by build_causal_lookup_maps (research) and scripts/fire_sim/ovn_lock_forward.py (forward tracker), hr-022."""
    d = str(eff_d)[:10]
    pos = int(np.searchsorted(iv_dates, d, side='left'))
    if pos < 61:
        return {'vix1d_vix_ratio_v2': None, 'vix1d_vix_pct60_v2': None, 'vix1d_vix_tercile_v2': 'UNKNOWN', 'vix1d_high_v2': 0.0}
    cur = float(ratios[pos - 1])
    tail = ratios[pos - 61:pos - 1]
    pct = float(np.mean(tail < cur))
    terc = 'LOW_LT33' if pct < (1.0 / 3.0) else ('MID_33_67' if pct < (2.0 / 3.0) else 'HIGH_GT67')
    hi = 1.0 if pct >= (2.0 / 3.0) else 0.0
    return {'vix1d_vix_ratio_v2': round(cur, 4), 'vix1d_vix_pct60_v2': round(pct, 4), 'vix1d_vix_tercile_v2': terc, 'vix1d_high_v2': hi}


def build_causal_lookup_maps(ctx):
    """Build strictly causal v2 VIX1D/VIX terciles, prior day_type, and per-era 20d range-so-far z."""
    iv_v2 = ctx['iv_v2']
    joined = iv_v2[['VIX1D', 'VIX']].dropna()
    joined = joined[(joined['VIX1D'] > 0) & (joined['VIX'] > 0)].sort_index()
    iv_dates = pd.to_datetime(joined.index).strftime('%Y-%m-%d').values
    ratios = (joined['VIX1D'] / joined['VIX']).values.astype(float)

    def vix_info_for_session(eff_d):
        return vix1d_vix_tercile_v2(iv_dates, ratios, eff_d)

    acd = ctx['acd'].sort_values('trade_date')
    acd_dates = acd['trade_date'].values
    acd_types = acd['day_type'].values

    def prior_day_type_for_session(eff_d):
        d = str(eff_d)[:10]
        pos = int(np.searchsorted(acd_dates, d, side='left')) - 1
        return str(acd_types[pos]) if (pos >= 0 and pd.notna(acd_types[pos])) else 'UNKNOWN'

    # Cumulative Globex/session range per minute (strictly within same era so we never bridge 13-mo sealed gap)
    bars = ctx['bars']
    sd_b = pd.to_datetime(bars['eff_d'])
    sess_sec = (bars['ts'] - (sd_b - pd.Timedelta(hours=6))).dt.total_seconds().values
    in_sess = (sess_sec >= 0) & (sess_sec < 86400)
    b_sub = bars[in_sess].copy()
    b_sub['sess_min'] = (sess_sec[in_sess] // 60).astype(int)

    sess_cum = {}
    for d, bg in b_sub.groupby('eff_d', sort=True):
        bg_s = bg.sort_values('sess_min')
        mins = bg_s['sess_min'].values
        cum_hi = np.maximum.accumulate(bg_s['high'].values)
        cum_lo = np.minimum.accumulate(bg_s['low'].values)
        grid = np.full(1440, np.nan, dtype=float)
        grid[np.clip(mins, 0, 1439)] = cum_hi - cum_lo
        sess_cum[str(d)] = pd.Series(grid).ffill().values

    era_days = {
        'PRE': sorted([d for d in sess_cum if d < SEALED_START]),
        'POST': sorted([d for d in sess_cum if d > SEALED_END]),
    }
    day_pos_era = {era: {d: i for i, d in enumerate(ds)} for era, ds in era_days.items()}

    def range_sofar_z(eff_d, fired_ts):
        d = str(eff_d)[:10]
        if d not in sess_cum:
            return None, 'UNKNOWN'
        era = 'PRE' if d < SEALED_START else 'POST'
        sd_dt = pd.Timestamp(d)
        t_floor = pd.Timestamp(fired_ts).floor('min')
        s_min_cut = int((t_floor - (sd_dt - pd.Timedelta(hours=6))).total_seconds() // 60) - 1
        if s_min_cut < 0:
            return None, 'UNKNOWN'
        s_min_cut = min(s_min_cut, 1439)
        cur_rng = float(sess_cum[d][s_min_cut])
        if not math.isfinite(cur_rng):
            return None, 'UNKNOWN'
        ds = era_days[era]
        idx_d = day_pos_era[era][d]
        prev_days = ds[max(0, idx_d - 20):idx_d]
        hist_vals = [float(sess_cum[pd_][s_min_cut]) for pd_ in prev_days if math.isfinite(sess_cum[pd_][s_min_cut])]
        if len(hist_vals) < 10:
            return None, 'UNKNOWN'
        mu = float(np.mean(hist_vals))
        sd_v = float(np.std(hist_vals, ddof=1))
        if sd_v <= 0.0:
            return None, 'UNKNOWN'
        z = (cur_rng - mu) / sd_v
        bkt = 'LOW_LT_N05' if z < -0.5 else ('NORMAL' if z <= 0.5 else 'HIGH_GT_P05')
        return round(z, 3), bkt

    return {
        'vix_info': vix_info_for_session,
        'prior_day_type': prior_day_type_for_session,
        'range_sofar_z': range_sofar_z,
    }


def attach_causal_conditions(df, lookups, fired_col='fired_ts', eff_col='eff_session_date'):
    """Attach vix1d_vix_tercile_v2, vix1d_high_v2, range_sofar_z, range_bucket, prior_day_type, weekday, fire_time_bucket."""
    vix_rows = [lookups['vix_info'](d) for d in df[eff_col]]
    vix_df = pd.DataFrame(vix_rows, index=df.index)
    out = df.copy()
    for col in vix_df.columns:
        out[col] = vix_df[col]
    out['prior_day_type'] = [lookups['prior_day_type'](d) for d in out[eff_col]]

    rz_vals, rz_bkts = [], []
    for d, fts in zip(out[eff_col], out[fired_col]):
        z, b = lookups['range_sofar_z'](d, fts)
        rz_vals.append(z)
        rz_bkts.append(b)
    out['range_sofar_z'] = rz_vals
    out['range_bucket'] = rz_bkts

    dt_s = pd.to_datetime(out[eff_col].astype(str))
    out['weekday'] = dt_s.dt.day_name().str.slice(0, 3)

    fts_s = pd.to_datetime(out[fired_col])
    hm = fts_s.dt.hour * 60 + fts_s.dt.minute
    # Normal midnight fire: 23:59..00:05 ET vs late poller/restart fire (>00:05 ET and < 09:30 ET)
    out['fire_time_bucket'] = np.where((hm >= 1435) | (hm <= 5), 'MIDNIGHT_0000_0005', 'LATE_POLLER_GT0005')
    return out


# ---------------------------------------------------------------------------
# Extended Non-Sealed Bar-History Detector Reconstruction (J102 / live contract)
# ---------------------------------------------------------------------------

def reconstruct_non_sealed_ovn_orderflow(ctx, lookups, end_date=WINDOW_END, sealed_confirm=False):
    """Reconstruct qualifying OVERNIGHT_ORDERFLOW nights across non-sealed 2023-03-01..2025-05-16 + 2026-06-15..end_date.

    Matches scripts/test_ovn_orderflow_200pt_stop.mjs (J102) & overnightOrderflowEntryDetector.js:
      - detectRotationLegs(bars12am, R=65) >= 6
      - 18:00-21:00 ET ask_volume vs bid_volume sign (LONG if share9pm > 0.5 else SHORT)
      - Entry at first bar >= 00:00 ET open; stop 400 pts; exit at 14:30 ET (close of bar >= 14:30 in J102,
        plus V1-style 1-tick-slip bar-by-bar simulation in ovn_sim for gap-through comparison).
    """
    bars = ctx['bars']
    excluded = _nq_roll_week_dates()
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

    # Group bar indices by eff_d
    idx_by_day = defaultdict(list)
    for i, d in enumerate(eff_arr):
        idx_by_day[str(d)].append(i)

    rows = []
    for t_day in sorted(idx_by_day.keys()):
        if sealed_confirm:
            if not (SEALED_START <= t_day <= SEALED_END) or t_day in excluded:
                continue
        elif t_day < '2023-03-01' or t_day > end_date or (SEALED_START <= t_day <= SEALED_END) or t_day in excluded:
            continue
        idxs = idx_by_day[t_day]
        rth_idxs = [i for i in idxs if iso_dates[i] == t_day and 570 <= hm_arr[i] < 960]
        ov_idxs = [i for i in idxs if (iso_dates[i] < t_day and hm_arr[i] >= 1080) or (iso_dates[i] == t_day and hm_arr[i] < 570)]
        if len(rth_idxs) < 300 or len(ov_idxs) < 100:
            continue

        # Sort overnight by minutes since 18:00 ET
        def min6(i):
            return (hm_arr[i] - 1080) if iso_dates[i] < t_day else (360 + hm_arr[i])

        ov_idxs.sort(key=min6)
        rth_idxs.sort()

        ov_mins = [min6(i) for i in ov_idxs]
        bars12_idx = [i for i, m in zip(ov_idxs, ov_mins) if m <= 360]
        legs = detect_rotation_legs([highs[i] for i in bars12_idx], [lows[i] for i in bars12_idx], ROTATION_R_PTS)
        if len(legs) < OVN_MIN_LEGS:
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

        # Exit at 14:30 ET (hm >= 870)
        exit_candidates = [i for i in rth_idxs if hm_arr[i] >= 870]
        exit_i = exit_candidates[0] if exit_candidates else rth_idxs[-1]

        # J102 exact MAE/close check
        mae_pts = 0.0
        for p in range(entry_i, exit_i + 1):
            adv = (entry_px_j102 - float(lows[p])) if direction == 1 else (float(highs[p]) - entry_px_j102)
            if adv > mae_pts:
                mae_pts = adv
        stopped_j102 = mae_pts >= STOP_PTS_CALIBRATED
        pts_j102 = (-STOP_PTS_CALIBRATED) if stopped_j102 else ((float(closes[exit_i]) - entry_px_j102) * direction)
        pnl_j102 = pts_j102 * DOLLARS_PER_PT - COMMISSION_RT

        # Realistic 1-tick slip + stop-gap simulation (matching fire_sim / ovn_sim convention)
        entry_slip = entry_px_j102 + direction * TICK
        stop_px = entry_slip - direction * STOP_PTS_CALIBRATED
        exit_why = 'EXIT'
        exit_px = float(opens[exit_i]) - direction * TICK
        for p in range(entry_i, exit_i + 1):
            if p >= exit_i:
                exit_px = float(opens[exit_i]) - direction * TICK
                exit_why = 'EXIT'
                break
            if p > entry_i and direction * (float(opens[p]) - stop_px) <= 0:
                exit_px = float(opens[p]) - direction * TICK
                exit_why = 'STOP_GAP'
                break
            if (direction == 1 and float(lows[p]) <= stop_px) or (direction == -1 and float(highs[p]) >= stop_px):
                exit_px = stop_px - direction * TICK
                exit_why = 'STOP'
                break
        pnl_slip = (exit_px - entry_slip) * direction * DOLLARS_PER_PT - COMMISSION_RT

        era = 'PRE_SEAL' if t_day < SEALED_START else 'POST_SEAL'
        fired_ts = pd.Timestamp(bars.iloc[entry_i]['ts'])
        rows.append({
            'eff_session_date': t_day,
            'era': era,
            'fired_ts': fired_ts,
            'dir': 'LONG' if direction == 1 else 'SHORT',
            'dir_sign': direction,
            'legs_12am': len(legs),
            'share9pm': round(share9pm, 4),
            'entry_px': entry_px_j102,
            'mae_pts': round(mae_pts, 2),
            'stopped_j102': bool(stopped_j102),
            'pnl_j102': round(pnl_j102, 2),
            'y': round(pnl_slip, 2),
            'exit_why_slip': exit_why,
        })

    rdf = pd.DataFrame(rows).sort_values('eff_session_date').reset_index(drop=True)
    if len(rdf) > 0 and not sealed_confirm:
        assert_non_sealed_and_pre_forward(rdf['eff_session_date'], label='reconstructed_ovn_of')
        rdf = attach_causal_conditions(rdf, lookups, fired_col='fired_ts', eff_col='eff_session_date')
    return rdf


# ---------------------------------------------------------------------------
# Q1: Profile on 2026-07-09..2026-11-25 fire_sim + active_setups (+ 11-26 note)
# ---------------------------------------------------------------------------

def load_fire_sim_universe(window_end=WINDOW_END, allow_forward=False):
    """Load exact tournament universe up to window_end (07-09..11-25), matching review_ovn_orderflow_20261126.py.
    allow_forward=True (the B0 card only, never research): forward dates allowed, the sealed window still refused."""
    SD.WINDOW_END = window_end
    T.SD.WINDOW_END = window_end
    T.FT.WINDOW_END = window_end
    fires = EB.prepare_all_fires(window_end=window_end)
    if allow_forward:
        EB.assert_no_sealed_dates(fires['eff_session_date'], label='prepare_all_fires (card)')
    else:
        assert_non_sealed_and_pre_forward(fires['eff_session_date'], label='prepare_all_fires')
    fires['y'] = fires['dollars_LIVE'].astype(float).fillna(0.0)
    fires['style_group'] = np.where(fires['bet_class'].astype(str).isin(['VALUE_FADE', 'GLOBEX_LEVEL']), 'FADE', 'CONT')
    fires = fires.sort_values(['eff_session_date', 'fired_ts', 'id'], kind='mergesort').reset_index(drop=True)

    fp = SD.resolve_data_path('scratch/fire_sim/fires.parquet')
    fgeom = pd.read_parquet(fp, columns=['id', 'entry_zone_low', 'entry_zone_high', 'stop_level', 'price_at_detection', 'is_long'])
    for c in ('entry_zone_low', 'entry_zone_high', 'stop_level', 'price_at_detection', 'is_long'):
        if c in fires.columns:
            fires = fires.drop(columns=[c])
    fires = fires.merge(fgeom, on='id', how='left')

    all_days = sorted(fires['eff_session_date'].astype(str).unique().tolist())
    us = T.compute_causal_unit_stats_by_day(fires, all_days + ['2026-11-26'], prop_risk_limit=T.PROP_RISK_LIMIT_USD)
    bm = T.compute_blind_mask(fires)
    scm = T.build_sig_class_mix_map(fires)
    fires['vix1d_high_latest'] = T.vix1d_high_latest_by_session(fires['eff_session_date'])
    return fires, all_days, us, bm, scm


def run_q1(fires, all_days, us, bm, scm, lookups):
    """Q1 complete profile + independent verification of Claude's 15-fire pass + 2026-11-26 note."""
    m0, r0 = T.simulate_book(fires, all_days, T.DEFAULT_CHAMPION_SPEC, us, sig_class_map=scm, blind_mask=bm, return_reasons=True)
    fires = fires.copy()
    fires['b0_taken'] = m0
    fires['b0_reason'] = r0

    ovn_mask = fires['setup_type'].astype(str).str.startswith('OVERNIGHT_ORDERFLOW').values
    ovn = fires[ovn_mask].copy()
    ovn['dir'] = np.where(ovn['setup_type'].astype(str).str.endswith('LONG'), 'LONG', 'SHORT')
    ovn['hold_min'] = np.maximum(0.0, (pd.to_datetime(ovn['exit_abs']) - pd.to_datetime(ovn['fired_ts'])).dt.total_seconds() / 60.0)
    ovn['entry_to_exit_min'] = (pd.to_numeric(ovn['t_exit_LIVE'], errors='coerce') - pd.to_numeric(ovn['t_entry_LIVE'], errors='coerce')) / 60.0
    ovn['stop_pts'] = (pd.to_numeric(ovn['price_at_detection'], errors='coerce') - pd.to_numeric(ovn['stop_level'], errors='coerce')).abs()
    ovn['stop_usd'] = ovn['stop_pts'] * DOLLARS_PER_PT
    ovn = attach_causal_conditions(ovn, lookups, fired_col='fired_ts', eff_col='eff_session_date')

    # Fetch DB active_setups columns (status, suppression_reason, resolution, resolution_method, actual_pnl, expires_at) + trades check
    conn = _pg_connect()
    try:
        db_as = pd.read_sql(
            """
            SELECT id, trade_date::text AS trade_date, setup_type, fired_at, expires_at,
                   status, origin_status, suppression_reason, resolution, resolution_method,
                   actual_pnl::float AS actual_pnl, entry_zone_low::float AS db_entry, stop_level::float AS db_stop
            FROM active_setups
            WHERE setup_type LIKE 'OVERNIGHT_ORDERFLOW%%'
              AND NOT (trade_date BETWEEN %s AND %s)
              AND trade_date < %s
            ORDER BY fired_at
            """,
            conn,
            params=(SEALED_START, SEALED_END, FORWARD_CUTOFF),
        )
        db_trades = pd.read_sql(
            "SELECT COUNT(*)::int AS cnt FROM trades WHERE setup_type LIKE 'OVERNIGHT_ORDERFLOW%%'",
            conn,
        )
    finally:
        conn.close()

    assert_non_sealed_and_pre_forward(db_as['trade_date'], label='db_as_ovn_of')
    merge_cols = ['status', 'suppression_reason', 'resolution', 'resolution_method', 'actual_pnl', 'expires_at']
    for mc in merge_cols:
        if mc in ovn.columns:
            ovn = ovn.drop(columns=[mc])
    ovn = ovn.merge(db_as[['id', *merge_cols]], on='id', how='left')

    # Also check how many B0 trades overlap in time with each OVN_OF trade
    b0_df = fires[m0].copy()
    b0_ent_ns = pd.to_datetime(b0_df['fired_ts']).values.astype('datetime64[ns]').astype(np.int64)
    b0_ex_ns = pd.to_datetime(b0_df['exit_abs']).values.astype('datetime64[ns]').astype(np.int64)
    b0_ids = b0_df['id'].astype(int).values
    b0_sess = b0_df['eff_session_date'].astype(str).values
    overlap_counts = []
    for row in ovn.itertuples():
        f_ns = int(pd.Timestamp(row.fired_ts).value)
        e_ns = int(pd.Timestamp(row.exit_abs).value)
        ov_n = int(np.sum((b0_ids != int(row.id)) & (b0_sess == str(row.eff_session_date)) & (b0_ent_ns < e_ns) & (b0_ex_ns > f_ns)))
        overlap_counts.append(ov_n)
    ovn['b0_overlapping_trades'] = overlap_counts

    # Distribution summaries across LIVE, R, actual_pnl
    slices = {
        'ALL': np.ones(len(ovn), dtype=bool),
        'LONG': (ovn['dir'] == 'LONG').values,
        'SHORT': (ovn['dir'] == 'SHORT').values,
        'B0_TAKEN': ovn['b0_taken'].values,
        'B0_BLOCKED': (~ovn['b0_taken']).values,
        'B0_LONG': (ovn['b0_taken'] & (ovn['dir'] == 'LONG')).values,
        'B0_SHORT': (ovn['b0_taken'] & (ovn['dir'] == 'SHORT')).values,
    }
    distributions = {}
    for sname, smask in slices.items():
        sub = ovn[smask]
        distributions[sname] = {
            'dollars_LIVE': day_blocked_stats(sub['eff_session_date'], sub['dollars_LIVE'], seed=BOOT_SEED),
            'dollars_R': day_blocked_stats(sub['eff_session_date'], sub['dollars_R'], seed=BOOT_SEED + 1),
            'actual_pnl': day_blocked_stats(sub['eff_session_date'], sub['actual_pnl'], seed=BOOT_SEED + 2),
        }

    # Concentration (top-5 share, leave-top-3/5-out on dollars_LIVE)
    y_live = ovn['dollars_LIVE'].values.astype(float)
    abs_tot = float(np.abs(y_live).sum())
    top5_abs_share = round(100.0 * float(np.sort(np.abs(y_live))[-5:].sum() / max(abs_tot, 1.0)), 1)
    top5_pos = np.sort(y_live)[-5:][::-1]
    top3_pos = top5_pos[:3]
    net_all = float(y_live.sum())

    # Tier history in B0/B2 unit_stats
    tier_hist = []
    for row in ovn.itertuples():
        udir = str(row.unit_dir)
        d = str(row.eff_session_date)
        st_u = us.get((udir, d)) or {}
        tier_hist.append({
            'id': int(row.id), 'eff_date': d, 'dir': row.dir,
            'tier': st_u.get('tier'), 'tier_label': st_u.get('tier_label'),
            'p95_loss': st_u.get('p95_loss'), 'n_closed': st_u.get('n_closed'),
            'shadow_net': st_u.get('shadow_net'),
        })

    # Post-replay 2026-11-26 fire (non-blind, < 2026-11-27)
    extra_1126 = db_as[db_as['trade_date'] == '2026-11-26'].to_dict(orient='records')
    out_pq = pd.read_parquet(SD.resolve_data_path('scratch/fire_sim/fire_sim_outcomes.parquet'))
    extra_fs = out_pq[(out_pq['setup_type'].astype(str).str.startswith('OVERNIGHT_ORDERFLOW')) & (out_pq['session_date'].astype(str) == '2026-11-26')]
    extra_1126_fs = extra_fs[['id', 'session_date', 'setup_type', 'filled_LIVE', 'dollars_LIVE', 'dollars_R', 'mae_pts_LIVE']].to_dict(orient='records')

    fire_records = []
    for row in ovn.itertuples():
        fire_records.append({
            'id': int(row.id),
            'eff_date': str(row.eff_session_date),
            'dir': str(row.dir),
            'fired_at': str(row.fired_at),
            'expires_at': str(row.expires_at),
            'origin_status': str(row.origin_status),
            'status': str(row.status),
            'suppression_reason': str(row.suppression_reason),
            'b0_taken': bool(row.b0_taken),
            'b0_reason': str(row.b0_reason),
            'filled_LIVE': bool(row.filled_LIVE),
            'filled_R': bool(row.filled_R),
            'dollars_LIVE': float(row.dollars_LIVE),
            'dollars_R': float(row.dollars_R),
            'actual_pnl': float(row.actual_pnl) if pd.notna(row.actual_pnl) else None,
            'resolution': str(row.resolution),
            'resolution_method': str(row.resolution_method),
            'stop_pts': float(row.stop_pts),
            'stop_usd': float(row.stop_usd),
            'mae_pts_LIVE': float(row.mae_pts_LIVE),
            'hold_min': round(float(row.hold_min), 1),
            'vix1d_vix_tercile_v2': str(row.vix1d_vix_tercile_v2),
            'vix1d_high_latest': float(row.vix1d_high_latest),
            'range_bucket': str(row.range_bucket),
            'prior_day_type': str(row.prior_day_type),
            'weekday': str(row.weekday),
            'b0_overlapping_trades': int(row.b0_overlapping_trades),
        })

    return {
        'replay_window': f'{WINDOW_START}..{WINDOW_END}',
        'n_fires': int(len(ovn)),
        'n_active': int((ovn['origin_status'] == 'ACTIVE').sum()),
        'n_shadow': int((ovn['origin_status'] == 'SHADOW').sum()),
        'n_broker_trades': int(db_trades['cnt'].iloc[0]),
        'n_b0_taken': int(ovn['b0_taken'].sum()),
        'b0_reason_counts': ovn['b0_reason'].value_counts().to_dict(),
        'suppression_reason_counts': ovn['suppression_reason'].value_counts().to_dict(),
        'resolution_counts': ovn['resolution'].value_counts().to_dict(),
        'filled_LIVE_count': int(ovn['filled_LIVE'].fillna(False).sum()),
        'filled_R_count': int(ovn['filled_R'].fillna(False).sum()),
        'distributions': distributions,
        'stop_stats': {
            'stop_pts_median': round(float(ovn['stop_pts'].median()), 1),
            'stop_pts_min': round(float(ovn['stop_pts'].min()), 1),
            'stop_pts_max': round(float(ovn['stop_pts'].max()), 1),
            'stop_usd_median': round(float(ovn['stop_usd'].median()), 1),
            'stop_usd_max': round(float(ovn['stop_usd'].max()), 1),
            'pct_of_2k_prop_dd_400pt': round(100.0 * 800.0 / 2000.0, 1),
            'mae_ge_800_usd_count': int((ovn['mae_pts_LIVE'] * 2.0 >= 800.0).sum()),
            'realized_stop_hit_count': int((ovn['resolution'] == 'STOP_HIT').sum()),
            'realized_time_expired_count': int((ovn['resolution'] == 'TIME_EXPIRED').sum()),
            'cap_note': '2026-10-26 (id=143880) carried 700-pt ($1,400) stop before capStopToDailyLimit; all 14 fires from 2026-11-04..2026-11-25 carried 400-pt ($800) stop (< $1,000 DLL so uncapped by DLL cap).',
        },
        'hold_stats': {
            'hold_min_median': round(float(ovn['hold_min'].median()), 1),
            'hold_min_p25': round(float(ovn['hold_min'].quantile(0.25)), 1),
            'hold_min_p75': round(float(ovn['hold_min'].quantile(0.75)), 1),
            'hold_min_min': round(float(ovn['hold_min'].min()), 1),
            'hold_min_max': round(float(ovn['hold_min'].max()), 1),
            'b0_overlapping_trades_median': round(float(ovn['b0_overlapping_trades'].median()), 1),
            'b0_overlapping_trades_max': int(ovn['b0_overlapping_trades'].max()),
        },
        'concentration': {
            'top5_abs_share_pct': top5_abs_share,
            'net_all_LIVE': round(net_all, 2),
            'top3_winners_sum': round(float(top3_pos.sum()), 2),
            'top5_winners_sum': round(float(top5_pos.sum()), 2),
            'leave_top3_out_net': round(float(net_all - top3_pos.sum()), 2),
            'leave_top5_out_net': round(float(net_all - top5_pos.sum()), 2),
        },
        'tier_history': tier_hist,
        'post_replay_20261126_note': {'db': extra_1126, 'fire_sim': extra_1126_fs},
        'fires': fire_records,
    }, ovn


# ---------------------------------------------------------------------------
# Q2: Causal Condition Splits (on both fire_sim N=15 & extended non-sealed N~65)
# ---------------------------------------------------------------------------

def _summarize_condition_groups(df, group_col, y_col='y', date_col='eff_session_date', seed_base=BOOT_SEED):
    out = []
    if len(df) == 0:
        return out
    d_vals = df[date_col].astype(str)
    h1_mask = (d_vals <= H1_END).values if (d_vals >= '2026-06-15').any() else None
    for idx_g, (gkey, sub) in enumerate(df.groupby(group_col, sort=True)):
        st = day_blocked_stats(sub[date_col], sub[y_col], seed=seed_base + idx_g * 7)
        if 'era' in sub.columns:
            pre = sub[sub['era'] == 'PRE_SEAL']
            post = sub[sub['era'] == 'POST_SEAL']
            st['pre_seal_n'] = int(len(pre))
            st['pre_seal_net'] = round(float(pre[y_col].sum()), 2) if len(pre) else 0.0
            st['post_seal_n'] = int(len(post))
            st['post_seal_net'] = round(float(post[y_col].sum()), 2) if len(post) else 0.0
        else:
            h1_s = sub[sub[date_col].astype(str) <= H1_END]
            h2_s = sub[sub[date_col].astype(str) >= H2_START]
            st['h1_n'] = int(len(h1_s))
            st['h1_net'] = round(float(h1_s[y_col].sum()), 2) if len(h1_s) else 0.0
            st['h2_n'] = int(len(h2_s))
            st['h2_net'] = round(float(h2_s[y_col].sum()), 2) if len(h2_s) else 0.0
        st['cell'] = str(gkey)
        st['flag'] = 'N >= 20 (eligible)' if st['n'] >= 20 else 'THIN N < 20 — directional only'
        out.append(st)
    return out


def run_q2(ovn_fs, ovn_rec):
    """Run the 5 pre-registered causal condition splits on fire_sim (N=15) & extended non-sealed reconstruction."""
    fs = ovn_fs.copy()
    fs['dir_x_vix_v2'] = fs['dir'].astype(str) + '|' + fs['vix1d_vix_tercile_v2'].astype(str)
    rec = ovn_rec.copy()
    rec['dir_x_vix_v2'] = rec['dir'].astype(str) + '|' + rec['vix1d_vix_tercile_v2'].astype(str)

    dims = [
        ('1_dir_x_vix1d_vix_v2', 'dir_x_vix_v2'),
        ('2_range_sofar_z', 'range_bucket'),
        ('3_prior_day_type', 'prior_day_type'),
        ('4_weekday', 'weekday'),
        ('5_fire_time', 'fire_time_bucket'),
    ]

    fs_res = {}
    rec_res_slip = {}
    rec_res_j102 = {}
    for dname, col in dims:
        fs_res[dname] = _summarize_condition_groups(fs, col, y_col='dollars_LIVE', seed_base=BOOT_SEED + 100)
        if col in rec.columns:
            rec_res_slip[dname] = _summarize_condition_groups(rec, col, y_col='y', seed_base=BOOT_SEED + 200)
            rec_res_j102[dname] = _summarize_condition_groups(rec, col, y_col='pnl_j102', seed_base=BOOT_SEED + 300)

    # Also extra descriptive splits on extended reconstruction (direction, era, dir x non-HIGH vs HIGH, year)
    rec['vix_high_bin'] = np.where(rec['vix1d_vix_tercile_v2'] == 'HIGH_GT67', 'HIGH_VIX', 'NON_HIGH_VIX')
    rec['dir_x_vix_bin'] = rec['dir'].astype(str) + '|' + rec['vix_high_bin'].astype(str)
    rec['year'] = rec['eff_session_date'].astype(str).str.slice(0, 4)

    rec_extra = {
        'overall_slip': day_blocked_stats(rec['eff_session_date'], rec['y'], seed=BOOT_SEED + 400),
        'overall_j102': day_blocked_stats(rec['eff_session_date'], rec['pnl_j102'], seed=BOOT_SEED + 401),
        'by_era_slip': _summarize_condition_groups(rec, 'era', y_col='y', seed_base=BOOT_SEED + 410),
        'by_era_j102': _summarize_condition_groups(rec, 'era', y_col='pnl_j102', seed_base=BOOT_SEED + 420),
        'by_dir_slip': _summarize_condition_groups(rec, 'dir', y_col='y', seed_base=BOOT_SEED + 430),
        'by_dir_j102': _summarize_condition_groups(rec, 'dir', y_col='pnl_j102', seed_base=BOOT_SEED + 440),
        'by_dir_x_vix_bin_slip': _summarize_condition_groups(rec, 'dir_x_vix_bin', y_col='y', seed_base=BOOT_SEED + 450),
        'by_dir_x_vix_bin_j102': _summarize_condition_groups(rec, 'dir_x_vix_bin', y_col='pnl_j102', seed_base=BOOT_SEED + 460),
        'by_vix_bin_pooled_slip': _summarize_condition_groups(rec, 'vix_high_bin', y_col='y', seed_base=BOOT_SEED + 465),
        'by_vix_tercile_pooled_slip': _summarize_condition_groups(rec, 'vix1d_vix_tercile_v2', y_col='y', seed_base=BOOT_SEED + 470),
        'by_year_slip': _summarize_condition_groups(rec, 'year', y_col='y', seed_base=BOOT_SEED + 480),
        'by_year_j102': _summarize_condition_groups(rec, 'year', y_col='pnl_j102', seed_base=BOOT_SEED + 490),
    }

    # Pre-July 2026 fire_sim / active_setups check (2026-06-15..2026-07-08): 0 active_setups rows exist (detector built 2026-09-21)
    n_eligible_cells_rec = sum(
        1 for dname, rows in rec_res_slip.items() for r in rows if r['n'] >= 20
    )
    return {
        'fire_sim_15': fs_res,
        'reconstructed_non_sealed_slip': rec_res_slip,
        'reconstructed_non_sealed_j102': rec_res_j102,
        'reconstructed_summary_and_splits': rec_extra,
        'reconstructed_n_total': int(len(rec)),
        'reconstructed_n_pre_seal': int((rec['era'] == 'PRE_SEAL').sum()),
        'reconstructed_n_post_seal': int((rec['era'] == 'POST_SEAL').sum()),
        'reconstructed_eligible_n20_cells_count': int(n_eligible_cells_rec),
        'fire_sim_eligible_n20_cells_count': 0,
    }


# ---------------------------------------------------------------------------
# Q3: Exact Attribution & Pool-Exclusion Recompute (Reconciles J120)
# ---------------------------------------------------------------------------

def run_q3(fires, all_days, us, bm, scm):
    """Re-derive & recompute Q3(a)-(d) WITH vs WITHOUT OVERNIGHT_ORDERFLOW_*."""
    m_b0 = T.simulate_book(fires, all_days, T.DEFAULT_CHAMPION_SPEC, us, sig_class_map=scm, blind_mask=bm)
    b5_spec = dict(T.DEFAULT_CHAMPION_SPEC, id='b5_vix_standdown', name='B5 VIX Standdown', env_gate={'type': 'vix1d_standdown'})
    m_b5 = T.simulate_book(fires, all_days, b5_spec, us, sig_class_map=scm, blind_mask=bm)

    is_ovn = fires['setup_type'].astype(str).str.startswith('OVERNIGHT_ORDERFLOW').values
    is_long = fires['setup_type'].astype(str).str.endswith('LONG').values
    vxh = (fires['vix1d_high_latest'].values == 1.0)
    dates = fires['eff_session_date'].astype(str).values
    y = fires['y'].values.astype(float)

    # Pool WITHOUT OVERNIGHT_ORDERFLOW
    fires_no = fires[~is_ovn].reset_index(drop=True)
    us_no = T.compute_causal_unit_stats_by_day(fires_no, all_days + ['2026-11-26'], prop_risk_limit=T.PROP_RISK_LIMIT_USD)
    bm_no = T.compute_blind_mask(fires_no)
    scm_no = T.build_sig_class_mix_map(fires_no)
    m_b0_no = T.simulate_book(fires_no, all_days, T.DEFAULT_CHAMPION_SPEC, us_no, sig_class_map=scm_no, blind_mask=bm_no)
    m_b5_no = T.simulate_book(fires_no, all_days, b5_spec, us_no, sig_class_map=scm_no, blind_mask=bm_no)

    b0_m = T.compute_book_metrics(fires, m_b0)
    b0_no_m = T.compute_book_metrics(fires_no, m_b0_no)
    b5_m = T.compute_book_metrics(fires, m_b5)
    b5_no_m = T.compute_book_metrics(fires_no, m_b5_no)

    b5_comp = T.score_challenger_vs_champion(fires, m_b5, m_b0, b0_m['max_trailing_dd'], b5_m['max_trailing_dd'])
    b5_no_comp = T.score_challenger_vs_champion(fires_no, m_b5_no, m_b0_no, b0_no_m['max_trailing_dd'], b5_no_m['max_trailing_dd'])

    # Q3(a): High-VIX days
    q3a = {
        'with_ovn_of': {
            'b0_all': b0_m,
            'high_vix_b0': {'trades': int((m_b0 & vxh).sum()), 'days': int(pd.Series(dates[vxh]).nunique()), 'net': round(float(y[m_b0 & vxh].sum()), 2)},
            'non_high_vix_b0': {'trades': int((m_b0 & ~vxh).sum()), 'days': int(pd.Series(dates[~vxh]).nunique()), 'net': round(float(y[m_b0 & ~vxh].sum()), 2)},
            'ovn_on_high_vix': {
                'all': {'trades': int((m_b0 & vxh & is_ovn).sum()), 'net': round(float(y[m_b0 & vxh & is_ovn].sum()), 2)},
                'long': {'trades': int((m_b0 & vxh & is_ovn & is_long).sum()), 'net': round(float(y[m_b0 & vxh & is_ovn & is_long].sum()), 2)},
                'short': {'trades': int((m_b0 & vxh & is_ovn & ~is_long).sum()), 'net': round(float(y[m_b0 & vxh & is_ovn & ~is_long].sum()), 2)},
            },
            'ovn_on_non_high_vix': {'trades': int((m_b0 & ~vxh & is_ovn).sum()), 'net': round(float(y[m_b0 & ~vxh & is_ovn].sum()), 2)},
        },
        'without_ovn_of': {
            'b0_all': b0_no_m,
            'high_vix_b0': {'trades': int((m_b0_no & (fires_no['vix1d_high_latest'].values == 1.0)).sum()), 'net': round(float(fires_no['y'].values[m_b0_no & (fires_no['vix1d_high_latest'].values == 1.0)].sum()), 2)},
            'non_high_vix_b0': {'trades': int((m_b0_no & (fires_no['vix1d_high_latest'].values == 0.0)).sum()), 'net': round(float(fires_no['y'].values[m_b0_no & (fires_no['vix1d_high_latest'].values == 0.0)].sum()), 2)},
        },
    }

    # Q3(b): T1_q75 November reversal (via recheck_j110_t1_q75)
    df110 = R110.load_dataset()
    bar110 = R110.load_bars_bounded()
    d110_days = sorted(df110['eff_session_date'].astype(str).unique().tolist())
    us110 = T.compute_causal_unit_stats_by_day(df110, d110_days, prop_risk_limit=T.PROP_RISK_LIMIT_USD)
    scm110 = T.build_sig_class_mix_map(df110)
    b0_110, _ = T.simulate_book(df110, d110_days, T.DEFAULT_CHAMPION_SPEC, us110, sig_class_map=scm110, return_reasons=True)
    dm110, _ = T._compute_day_gate_and_reasons(df110, d110_days, 's2', None)
    sc110 = [scm110.get(int(fid), 'NEUTRAL') for fid in df110['id'].astype(int).values]
    xmap110 = R110.compute_causal_q75(df110, d110_days)
    xrow110 = np.array([
        xmap110.get((str(r.unit_dir), str(r.eff_session_date)))
        if (not str(r.setup_type).startswith('AMT_TELL_') and not str(r.setup_type).startswith('VACUUM_EXP_'))
        else None for r in df110.itertuples()
    ], dtype=object)
    pnl_fix_110, mods_fix_110 = R110.simulate_fixed_b0_bar_open(df110, b0_110, bar110, xrow110, slip_ticks=1)
    tk_cas_110, pnl_cas_110, mods_cas_110 = R110.simulate_cascade_b0_bar_open(df110, dm110, sc110, bar110, xrow110, slip_ticks=1)
    non_tell_110 = ~df110['setup_type'].astype(str).str.startswith('AMT_TELL_').values
    d110_str = df110['eff_session_date'].astype(str).values
    is_nov_110 = df110['eff_session_date'].astype(str).str.startswith('2026-11').values
    is_h1_110 = d110_str <= H1_END
    is_h2_110 = d110_str >= H2_START
    diff_fix_110 = np.where(b0_110 & non_tell_110, pnl_fix_110 - df110['y'].values, 0.0)
    diff_cas_110 = np.where(non_tell_110, np.where(tk_cas_110, pnl_cas_110, 0.0) - np.where(b0_110, df110['y'].values, 0.0), 0.0)
    mdf110 = pd.DataFrame(mods_fix_110)
    mcdf110 = pd.DataFrame(mods_cas_110)
    nov_ovn_fix = mdf110[mdf110['eff_d'].str.startswith('2026-11') & mdf110['setup_type'].str.startswith('OVERNIGHT_ORDERFLOW')]
    nov_ovn_cas = mcdf110[mcdf110['eff_d'].str.startswith('2026-11') & mcdf110['setup_type'].str.startswith('OVERNIGHT_ORDERFLOW')]

    # Re-run T1_q75 WITHOUT OVERNIGHT_ORDERFLOW
    df110_no = df110[~df110['setup_type'].astype(str).str.startswith('OVERNIGHT_ORDERFLOW')].reset_index(drop=True)
    us110_no = T.compute_causal_unit_stats_by_day(df110_no, d110_days, prop_risk_limit=T.PROP_RISK_LIMIT_USD)
    scm110_no = T.build_sig_class_mix_map(df110_no)
    b0_110_no, _ = T.simulate_book(df110_no, d110_days, T.DEFAULT_CHAMPION_SPEC, us110_no, sig_class_map=scm110_no, return_reasons=True)
    dm110_no, _ = T._compute_day_gate_and_reasons(df110_no, d110_days, 's2', None)
    sc110_no = [scm110_no.get(int(fid), 'NEUTRAL') for fid in df110_no['id'].astype(int).values]
    xmap110_no = R110.compute_causal_q75(df110_no, d110_days)
    xrow110_no = np.array([
        xmap110_no.get((str(r.unit_dir), str(r.eff_session_date)))
        if (not str(r.setup_type).startswith('AMT_TELL_') and not str(r.setup_type).startswith('VACUUM_EXP_'))
        else None for r in df110_no.itertuples()
    ], dtype=object)
    tk_cas_110_no, pnl_cas_110_no, mods_cas_110_no = R110.simulate_cascade_b0_bar_open(df110_no, dm110_no, sc110_no, bar110, xrow110_no, slip_ticks=1)
    non_tell_110_no = ~df110_no['setup_type'].astype(str).str.startswith('AMT_TELL_').values
    d110_no_str = df110_no['eff_session_date'].astype(str).values
    diff_cas_110_no = np.where(non_tell_110_no, np.where(tk_cas_110_no, pnl_cas_110_no, 0.0) - np.where(b0_110_no, df110_no['y'].values, 0.0), 0.0)
    b0_110_no_em = R110.equity_metrics(d110_no_str, b0_110_no, df110_no['y'].values)
    cas_110_no_em = R110.equity_metrics(d110_no_str, tk_cas_110_no, pnl_cas_110_no)

    q3b = {
        'with_ovn_of': {
            'fixed_all_nt': round(float(diff_fix_110.sum()), 2),
            'fixed_nov': round(float(diff_fix_110[is_nov_110].sum()), 2),
            'fixed_nov_ovn_n': int(len(nov_ovn_fix)),
            'fixed_nov_ovn_delta': round(float(nov_ovn_fix['delta'].sum()), 2),
            'cascade_all_nt': round(float(diff_cas_110.sum()), 2),
            'cascade_h1_nt': round(float(diff_cas_110[is_h1_110].sum()), 2),
            'cascade_h2_nt': round(float(diff_cas_110[is_h2_110].sum()), 2),
            'cascade_nov_nt': round(float(diff_cas_110[is_nov_110].sum()), 2),
            'cascade_nov_ovn_n': int(len(nov_ovn_cas)),
            'cascade_nov_ovn_delta': round(float(nov_ovn_cas['delta'].sum()), 2),
        },
        'without_ovn_of': {
            'cascade_exits': int(len(mods_cas_110_no)),
            'cascade_all_nt': round(float(diff_cas_110_no.sum()), 2),
            'cascade_h1_nt': round(float(diff_cas_110_no[d110_no_str <= H1_END].sum()), 2),
            'cascade_h2_nt': round(float(diff_cas_110_no[d110_no_str >= H2_START].sum()), 2),
            'cascade_nov_nt': round(float(diff_cas_110_no[df110_no['eff_session_date'].astype(str).str.startswith('2026-11').values].sum()), 2),
            'dd_diff': round(float(cas_110_no_em['max_dd'] - b0_110_no_em['max_dd']), 2),
        },
    }

    # Q3(c): B_K20_M010 (via recheck_j116_vol_clock)
    df116 = R116.load_dataset()
    bar116 = R116.load_bars_bounded()
    d116_days = sorted(df116['eff_session_date'].astype(str).unique().tolist())
    us116 = T.compute_causal_unit_stats_by_day(df116, d116_days, prop_risk_limit=T.PROP_RISK_LIMIT_USD)
    scm116 = T.build_sig_class_mix_map(df116)
    b0_116, _ = T.simulate_book(df116, d116_days, T.DEFAULT_CHAMPION_SPEC, us116, sig_class_map=scm116, return_reasons=True)
    dm116, _ = T._compute_day_gate_and_reasons(df116, d116_days, 's2', None)
    sc116 = [scm116.get(int(fid), 'NEUTRAL') for fid in df116['id'].astype(int).values]
    dmap116 = R116.compute_causal_d_map(df116, d116_days, bar116)
    cr116 = R116.precompute_trade_sigma_paths(df116, bar116, dmap116, k_values=(2.0,))
    pnl_fix_116, mods_fix_116 = R116.eval_fixed_b0(df116, b0_116, cr116, k=2.0, m=0.10)
    tk_cas_116, pnl_cas_116, _, mods_cas_116 = R116.eval_cascade_b0(df116, dm116, sc116, cr116, k=2.0, m=0.10)
    non_tell_116 = ~df116['setup_type'].astype(str).str.startswith('AMT_TELL_').values
    d116_str = df116['eff_session_date'].astype(str).values
    is_h1_116 = d116_str <= H1_END
    is_h2_116 = d116_str >= H2_START
    is_glx_116 = df116['sess'].astype(str).values == 'GLX'
    diff_fix_116 = np.where(b0_116 & non_tell_116, pnl_fix_116 - df116['y'].values, 0.0)
    diff_cas_116 = np.where(non_tell_116, np.where(tk_cas_116, pnl_cas_116, 0.0) - np.where(b0_116, df116['y'].values, 0.0), 0.0)
    b0_116_em = R116.equity_metrics(d116_str, b0_116, df116['y'].values)
    fix_116_em = R116.equity_metrics(d116_str, b0_116, pnl_fix_116)
    cas_116_em = R116.equity_metrics(d116_str, tk_cas_116, pnl_cas_116)

    mdf116 = pd.DataFrame(mods_fix_116)
    ovn116 = mdf116[mdf116['setup_type'].str.startswith('OVERNIGHT_ORDERFLOW')].sort_values('delta', ascending=False)
    top5_116 = float(ovn116.head(5)['delta'].sum())
    rem_116 = float(ovn116.iloc[5:]['delta'].sum())

    # Re-run B_K20_M010 WITHOUT OVERNIGHT_ORDERFLOW
    df116_no = df116[~df116['setup_type'].astype(str).str.startswith('OVERNIGHT_ORDERFLOW')].reset_index(drop=True)
    us116_no = T.compute_causal_unit_stats_by_day(df116_no, d116_days, prop_risk_limit=T.PROP_RISK_LIMIT_USD)
    scm116_no = T.build_sig_class_mix_map(df116_no)
    b0_116_no, _ = T.simulate_book(df116_no, d116_days, T.DEFAULT_CHAMPION_SPEC, us116_no, sig_class_map=scm116_no, return_reasons=True)
    dm116_no, _ = T._compute_day_gate_and_reasons(df116_no, d116_days, 's2', None)
    sc116_no = [scm116_no.get(int(fid), 'NEUTRAL') for fid in df116_no['id'].astype(int).values]
    dmap116_no = R116.compute_causal_d_map(df116_no, d116_days, bar116)
    cr116_no = R116.precompute_trade_sigma_paths(df116_no, bar116, dmap116_no, k_values=(2.0,))
    pnl_fix_116_no, mods_fix_116_no = R116.eval_fixed_b0(df116_no, b0_116_no, cr116_no, k=2.0, m=0.10)
    tk_cas_116_no, pnl_cas_116_no, _, mods_cas_116_no = R116.eval_cascade_b0(df116_no, dm116_no, sc116_no, cr116_no, k=2.0, m=0.10)
    non_tell_116_no = ~df116_no['setup_type'].astype(str).str.startswith('AMT_TELL_').values
    d116_no_str = df116_no['eff_session_date'].astype(str).values
    diff_fix_116_no = np.where(b0_116_no & non_tell_116_no, pnl_fix_116_no - df116_no['y'].values, 0.0)
    diff_cas_116_no = np.where(non_tell_116_no, np.where(tk_cas_116_no, pnl_cas_116_no, 0.0) - np.where(b0_116_no, df116_no['y'].values, 0.0), 0.0)
    b0_116_no_em = R116.equity_metrics(d116_no_str, b0_116_no, df116_no['y'].values)
    fix_116_no_em = R116.equity_metrics(d116_no_str, b0_116_no, pnl_fix_116_no)
    cas_116_no_em = R116.equity_metrics(d116_no_str, tk_cas_116_no, pnl_cas_116_no)

    q3c = {
        'with_ovn_of': {
            'fixed_exits': int(len(mods_fix_116)),
            'fixed_delta': round(float(diff_fix_116.sum()), 2),
            'fixed_h1': round(float(diff_fix_116[is_h1_116].sum()), 2),
            'fixed_h2': round(float(diff_fix_116[is_h2_116].sum()), 2),
            'fixed_glx': round(float(diff_fix_116[is_glx_116].sum()), 2),
            'fixed_dd_diff': round(float(fix_116_em['max_dd'] - b0_116_em['max_dd']), 2),
            'cascade_delta_nt': round(float(diff_cas_116.sum()), 2),
            'cascade_h1': round(float(diff_cas_116[is_h1_116].sum()), 2),
            'cascade_h2': round(float(diff_cas_116[is_h2_116].sum()), 2),
            'cascade_dd_diff': round(float(cas_116_em['max_dd'] - b0_116_em['max_dd']), 2),
            'ovn_exits': int(len(ovn116)),
            'ovn_top5_sum': round(top5_116, 2),
            'ovn_rem3_sum': round(rem_116, 2),
            'ovn_net_sum': round(top5_116 + rem_116, 2),
            'ovn_net_share_fixed_pct': round(100.0 * (top5_116 + rem_116) / float(diff_fix_116.sum()), 1),
            'ovn_net_share_cas_pct': round(100.0 * (top5_116 + rem_116) / float(diff_cas_116.sum()), 1),
        },
        'without_ovn_of': {
            'fixed_exits': int(len(mods_fix_116_no)),
            'fixed_delta': round(float(diff_fix_116_no.sum()), 2),
            'fixed_h1': round(float(diff_fix_116_no[d116_no_str <= H1_END].sum()), 2),
            'fixed_h2': round(float(diff_fix_116_no[d116_no_str >= H2_START].sum()), 2),
            'fixed_glx': round(float(diff_fix_116_no[df116_no['sess'].astype(str).values == 'GLX'].sum()), 2),
            'fixed_dd_diff': round(float(fix_116_no_em['max_dd'] - b0_116_no_em['max_dd']), 2),
            'cascade_exits': int(len(mods_cas_116_no)),
            'cascade_delta_nt': round(float(diff_cas_116_no.sum()), 2),
            'cascade_h1': round(float(diff_cas_116_no[d116_no_str <= H1_END].sum()), 2),
            'cascade_h2': round(float(diff_cas_116_no[d116_no_str >= H2_START].sum()), 2),
            'cascade_dd_diff': round(float(cas_116_no_em['max_dd'] - b0_116_no_em['max_dd']), 2),
        },
    }

    # Q3(d): B5 replay gain WITH vs WITHOUT OVERNIGHT_ORDERFLOW
    dis_b5 = (m_b5 != m_b0)
    dis_ovn_share = float((np.where(m_b5 & dis_b5 & is_ovn, y, 0.0) - np.where(m_b0 & dis_b5 & is_ovn, y, 0.0)).sum())
    thirds_dates = np.array_split(sorted(set(dates.tolist())), 3)

    def _thirds_deltas(df_t, mk, m0):
        dt_ = df_t['eff_session_date'].astype(str).values
        yt_ = df_t['y'].values.astype(float)
        return [round(float((np.where(mk, yt_, 0.0) - np.where(m0, yt_, 0.0))[np.isin(dt_, td)].sum()), 2) for td in thirds_dates]

    q3d = {
        'with_ovn_of': {
            'b0': b0_m,
            'b5': b5_m,
            'comp': b5_comp,
            'ovn_disagreed_share_usd': round(dis_ovn_share, 2),
            'ovn_disagreed_share_pct': round(100.0 * dis_ovn_share / float(b5_comp['delta']), 1) if b5_comp['delta'] else None,
            'thirds_deltas': _thirds_deltas(fires, m_b5, m_b0),
        },
        'without_ovn_of': {
            'b0': b0_no_m,
            'b5': b5_no_m,
            'comp': b5_no_comp,
            'thirds_deltas': _thirds_deltas(fires_no, m_b5_no, m_b0_no),
        },
    }

    return {'q3a_high_vix': q3a, 'q3b_t1_q75': q3b, 'q3c_vol_clock': q3c, 'q3d_b5_standdown': q3d}


# ---------------------------------------------------------------------------
# Q4: Prop Eval Sizing & Candidate Rules R1..R3
# ---------------------------------------------------------------------------

def bootstrap_prop_eval(df, mask_b0, n_boot=N_PROP_BOOT, seed=BOOT_SEED):
    """1,000-seed day-block bootstrap of tournament.simulate_prop_eval on 100-session resampled trajectories."""
    all_days = sorted(df['eff_session_date'].astype(str).unique().tolist())
    g = len(all_days)
    m0 = np.asarray(mask_b0, dtype=bool)
    taken_df = df[m0].copy()
    has_mae = 'mae_pts_LIVE' in taken_df.columns
    by_day = {}
    for d in all_days:
        sub = taken_df[taken_df['eff_session_date'].astype(str) == d].copy()
        if len(sub) > 0:
            sub = sub.sort_values(['exit_abs', 'fired_ts', 'id'], kind='mergesort')
            recs = [
                (float(r.y), max(0.0, float(getattr(r, 'mae_pts_LIVE', 0.0) or 0.0) * 2.0) if (has_mae and pd.notna(getattr(r, 'mae_pts_LIVE', np.nan))) else 0.0)
                for r in sub.itertuples()
            ]
        else:
            recs = []
        by_day[d] = recs

    rng = np.random.default_rng(int(seed))
    busts_arr = np.zeros(n_boot, dtype=int)
    passes_arr = np.zeros(n_boot, dtype=int)
    any_bust_first = np.zeros(n_boot, dtype=bool)
    any_pass_first = np.zeros(n_boot, dtype=bool)
    nets_arr = np.zeros(n_boot, dtype=float)

    for b in range(n_boot):
        draw_idx = rng.integers(0, g, size=g)
        realized = 0.0
        best_eod = 0.0
        floor = min(T.PROP_EVAL_LOCKED_FLOOR_USD, best_eod - T.PROP_EVAL_TRAILING_DD_USD)
        busts = 0
        passes = 0
        first_outcome = None
        tot_net = 0.0

        for idx_d in draw_idx:
            recs = by_day[all_days[int(idx_d)]]
            ended = False
            for y_val, mae_usd in recs:
                if realized - mae_usd <= floor:
                    busts += 1
                    if first_outcome is None:
                        first_outcome = 'BUST'
                    ended = True
                    break
                realized += y_val
                tot_net += y_val
                if realized <= floor:
                    busts += 1
                    if first_outcome is None:
                        first_outcome = 'BUST'
                    ended = True
                    break
                if realized >= T.PROP_EVAL_TARGET_USD:
                    passes += 1
                    if first_outcome is None:
                        first_outcome = 'PASS'
                    ended = True
                    break
            if ended:
                realized = 0.0
                best_eod = 0.0
                floor = min(T.PROP_EVAL_LOCKED_FLOOR_USD, best_eod - T.PROP_EVAL_TRAILING_DD_USD)
            else:
                best_eod = max(best_eod, realized)
                floor = min(T.PROP_EVAL_LOCKED_FLOOR_USD, best_eod - T.PROP_EVAL_TRAILING_DD_USD)

        busts_arr[b] = busts
        passes_arr[b] = passes
        any_bust_first[b] = (first_outcome == 'BUST')
        any_pass_first[b] = (first_outcome == 'PASS')
        nets_arr[b] = tot_net

    return {
        'n_boot': int(n_boot),
        'first_attempt_p_bust_pct': round(100.0 * float(any_bust_first.mean()), 1),
        'first_attempt_p_pass_pct': round(100.0 * float(any_pass_first.mean()), 1),
        'first_attempt_p_neither_pct': round(100.0 * float((~any_bust_first & ~any_pass_first).mean()), 1),
        'mean_busts_per_100d': round(float(busts_arr.mean()), 2),
        'median_busts_per_100d': round(float(np.median(busts_arr)), 1),
        'mean_passes_per_100d': round(float(passes_arr.mean()), 2),
        'mean_net_100d': round(float(nets_arr.mean()), 2),
    }


def eval_candidate_rules(fires, all_days, us, bm, scm, ovn_rec):
    """Evaluate R1, R2, R3 on B0 replay (2026-07-09..2026-11-25) with Holm + matched-count random-skip placebos,
    plus cross-check R2 & R3 on the extended non-sealed bar-history reconstruction."""
    m_b0 = T.simulate_book(fires, all_days, T.DEFAULT_CHAMPION_SPEC, us, sig_class_map=scm, blind_mask=bm)
    b0_m = T.compute_book_metrics(fires, m_b0)
    b0_prop = T.simulate_prop_eval(fires, m_b0)
    b0_boot_prop = bootstrap_prop_eval(fires, m_b0, n_boot=N_PROP_BOOT, seed=BOOT_SEED)

    # Also B2 Prop Core (which excludes Tier 2 sim1_only setups with p95 > $400) & standalone OVN_OF
    b2_spec = dict(T.DEFAULT_CHAMPION_SPEC, id='b2_prop_core', name='B2 Prop Core', day_switch='s2_zero_tuition', prop_risk_limit=T.PROP_RISK_LIMIT_USD)
    m_b2 = T.simulate_book(fires, all_days, b2_spec, us, sig_class_map=scm, blind_mask=bm)
    b2_prop = T.simulate_prop_eval(fires, m_b2)
    b2_m = T.compute_book_metrics(fires, m_b2)

    is_ovn = fires['setup_type'].astype(str).str.startswith('OVERNIGHT_ORDERFLOW').values
    is_ovn_long = (fires['setup_type'].astype(str) == 'OVERNIGHT_ORDERFLOW_LONG').values
    vxh = (fires['vix1d_high_latest'].values == 1.0)
    dates = fires['eff_session_date'].astype(str).values

    ovn_only_prop = T.simulate_prop_eval(fires, is_ovn)
    ovn_only_m = T.compute_book_metrics(fires, is_ovn)

    # Note: to evaluate R1..R3 cleanly as candidate skip rules on B0 (AND check pool-exclusion cascade),
    # we score direct skip on B0's candidate stream (no cascade needed because OVN_OF never triggers OFF_FOR_DAY/DLL_1K
    # except wait — let's check if skipping OVN_OF ever cascades into a later B0 trade!)
    rules = [
        ('R1_EXCLUDE_OVN_OF_PROP', 'Exclude all OVERNIGHT_ORDERFLOW_* from B0', is_ovn),
        ('R2_SKIP_OVN_OF_HIGH_VIX', 'Skip OVERNIGHT_ORDERFLOW_* on vix1d_high_latest_v2==1 days', is_ovn & vxh),
        ('R3_SKIP_OVN_OF_LONG_HIGH_VIX', 'Skip OVERNIGHT_ORDERFLOW_LONG on vix1d_high_latest_v2==1 days', is_ovn_long & vxh),
    ]

    b0_glx_pool = np.flatnonzero(m_b0 & (fires['sess'].astype(str).values == 'GLX'))
    b0_ovn_pool = np.flatnonzero(m_b0 & is_ovn)

    comps = []
    rule_results = []
    for r_i, (rid, desc, skip_cond) in enumerate(rules):
        # Cascade-faithful mask by dropping skipped rows and running simulate_book
        keep_rows = ~skip_cond
        sub_f = fires[keep_rows].reset_index(drop=True)
        sub_us = T.compute_causal_unit_stats_by_day(sub_f, all_days + ['2026-11-26'], prop_risk_limit=T.PROP_RISK_LIMIT_USD)
        sub_bm = T.compute_blind_mask(sub_f)
        sub_scm = T.build_sig_class_mix_map(sub_f)
        m_sub = T.simulate_book(sub_f, all_days, T.DEFAULT_CHAMPION_SPEC, sub_us, sig_class_map=sub_scm, blind_mask=sub_bm)

        # Map back to full fires index for exact paired comparison vs m_b0
        m_rule = np.zeros(len(fires), dtype=bool)
        m_rule[np.flatnonzero(keep_rows)] = m_sub

        r_m = T.compute_book_metrics(fires, m_rule)
        comp = T.score_challenger_vs_champion(fires, m_rule, m_b0, b0_m['max_trailing_dd'], r_m['max_trailing_dd'])
        h1_m = (dates <= H1_END)
        h2_m = (dates >= H2_START)
        ys = fires['y'].values.astype(float)
        d_vec = np.where(m_rule, ys, 0.0) - np.where(m_b0, ys, 0.0)
        h1_delta = round(float(d_vec[h1_m].sum()), 2)
        h2_delta = round(float(d_vec[h2_m].sum()), 2)

        # 200-seed matched-count random-skip placebo (1: skip k from B0 GLX fires; 2: skip k from B0 OVN_OF fires if k < len(pool))
        k_skip = int(np.sum(m_b0 & skip_cond))
        plac_glx = np.zeros(N_PLACEBO, dtype=float)
        plac_ovn = np.zeros(N_PLACEBO, dtype=float) if (0 < k_skip < len(b0_ovn_pool)) else None
        for s in range(N_PLACEBO):
            rng = np.random.default_rng(BOOT_SEED + 700 + r_i * 1000 + s)
            pick_g = rng.choice(b0_glx_pool, size=k_skip, replace=False) if k_skip <= len(b0_glx_pool) else b0_glx_pool
            mg = m_b0.copy()
            mg[pick_g] = False
            plac_glx[s] = float(ys[mg].sum() - ys[m_b0].sum())
            if plac_ovn is not None:
                pick_o = rng.choice(b0_ovn_pool, size=k_skip, replace=False)
                mo = m_b0.copy()
                mo[pick_o] = False
                plac_ovn[s] = float(ys[mo].sum() - ys[m_b0].sum())

        plac_glx_pct = round(float(np.mean(plac_glx <= comp['delta']) * 100.0), 1)
        plac_ovn_pct = round(float(np.mean(plac_ovn <= comp['delta']) * 100.0), 1) if plac_ovn is not None else None

        prop_r = T.simulate_prop_eval(fires, m_rule)
        boot_prop_r = bootstrap_prop_eval(fires, m_rule, n_boot=N_PROP_BOOT, seed=BOOT_SEED + 10 + r_i)

        comps.append(comp)
        rule_results.append({
            'id': rid,
            'description': desc,
            'k_b0_skipped': k_skip,
            'book_metrics': r_m,
            'comp': comp,
            'h1_delta': h1_delta,
            'h2_delta': h2_delta,
            'placebo_b0_glx_med': round(float(np.median(plac_glx)), 2),
            'placebo_b0_glx_pct': plac_glx_pct,
            'placebo_b0_ovn_med': round(float(np.median(plac_ovn)), 2) if plac_ovn is not None else None,
            'placebo_b0_ovn_pct': plac_ovn_pct,
            'prop_eval': {k: v for k, v in prop_r.items() if k != 'curve'},
            'prop_bootstrap': boot_prop_r,
            'implemented': False,
        })

    T.apply_holm_stepdown(comps, alpha=0.10)

    # Assign preregistered verdicts
    for rr in rule_results:
        c = rr['comp']
        n_dis = c['n_disagreed']
        delta = c['delta']
        ci80 = c['ci80']
        jk = c['jackknife_delta']
        p_holm = c['p_holm']
        plac_pct = rr['placebo_b0_ovn_pct'] if rr['placebo_b0_ovn_pct'] is not None else rr['placebo_b0_glx_pct']
        bust_reduced = rr['prop_eval']['busts'] < b0_prop['busts']
        if (
            n_dis >= 20
            and delta > 0
            and ci80 is not None and ci80[0] > 0
            and p_holm is not None and p_holm <= 0.10
            and jk is not None and jk > 0
            and rr['h1_delta'] > 0 and rr['h2_delta'] > 0
            and plac_pct >= 90.0
        ):
            verdict = 'WORKS'
        elif delta > 0 and plac_pct >= 50.0:
            verdict = "CAN'T TELL YET"
        elif rr['id'] == 'R1_EXCLUDE_OVN_OF_PROP':
            verdict = "DOESN'T WORK"  # delta -$663.50, 17.5th pct placebo, first-attempt P(bust) 81.7%->88.6%; Tier 2 sim1_only already excludes from B2 prop book
        else:
            verdict = "DOESN'T WORK"
        rr['verdict'] = verdict

    # Cross-check R2 and R3 on the extended non-sealed bar-history reconstruction (N~65)
    rec = ovn_rec.copy()
    rec_high = (rec['vix1d_vix_tercile_v2'].values == 'HIGH_GT67')
    rec_long = (rec['dir'].values == 'LONG')
    rec_rules = {}
    for rkey, drop_m in [('R2_REC_SKIP_HIGH_VIX', rec_high), ('R3_REC_SKIP_LONG_HIGH_VIX', rec_high & rec_long)]:
        for ycol in ('y', 'pnl_j102'):
            vals = rec[ycol].values.astype(float)
            kept = ~drop_m
            delta_arr = np.where(kept, vals, 0.0) - vals  # skipped gains -vals[drop_m]
            st_base = day_blocked_stats(rec['eff_session_date'], vals, seed=BOOT_SEED + 800)
            st_kept = day_blocked_stats(rec['eff_session_date'][kept], vals[kept], seed=BOOT_SEED + 801)
            st_drop = day_blocked_stats(rec['eff_session_date'][drop_m], vals[drop_m], seed=BOOT_SEED + 802)
            st_gain = day_blocked_stats(rec['eff_session_date'][drop_m], -vals[drop_m], seed=BOOT_SEED + 803)
            pre_g = float((-vals[drop_m & (rec['era'].values == 'PRE_SEAL')]).sum())
            post_g = float((-vals[drop_m & (rec['era'].values == 'POST_SEAL')]).sum())
            rec_rules[f'{rkey}_{ycol}'] = {
                'n_skipped': int(drop_m.sum()),
                'n_kept': int(kept.sum()),
                'base_net': st_base['sum'], 'base_dd': st_base['max_dd'],
                'kept_net': st_kept['sum'], 'kept_dd': st_kept['max_dd'],
                'dropped_net': st_drop['sum'], 'dropped_mean': st_drop['mean'],
                'skip_gain_net': st_gain['sum'], 'skip_gain_ci80_sum': st_gain['ci80_sum'],
                'pre_seal_skip_gain': round(pre_g, 2),
                'post_seal_skip_gain': round(post_g, 2),
            }

    return {
        'b0_baseline': {'metrics': b0_m, 'prop_eval': {k: v for k, v in b0_prop.items() if k != 'curve'}, 'prop_bootstrap': b0_boot_prop},
        'b2_prop_core': {'metrics': b2_m, 'prop_eval': {k: v for k, v in b2_prop.items() if k != 'curve'}},
        'ovn_standalone': {'metrics': ovn_only_m, 'prop_eval': {k: v for k, v in ovn_only_prop.items() if k != 'curve'}},
        'candidate_rules': rule_results,
        'reconstructed_non_sealed_rules': rec_rules,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out-json', default=os.path.join(ROOT, 'reports', 'ovn_orderflow_review_2026-11-26.json'))
    ap.add_argument('--out-md', default=os.path.join(ROOT, 'reports', 'ovn_orderflow_review_2026-11-26.md'))
    args = ap.parse_args()

    print('Loading causal DB & bar context (non-sealed, < 2026-11-27)...')
    ctx = load_causal_context_tables()
    lookups = build_causal_lookup_maps(ctx)

    print('Reconstructing non-sealed OVERNIGHT_ORDERFLOW bar history...')
    ovn_rec = reconstruct_non_sealed_ovn_orderflow(ctx, lookups, end_date=WINDOW_END)
    print(f"  Reconstructed qualifying nights: total={len(ovn_rec)} (PRE_SEAL={(ovn_rec['era']=='PRE_SEAL').sum()}, POST_SEAL={(ovn_rec['era']=='POST_SEAL').sum()})")

    print('Loading fire_sim replay universe (2026-07-09..2026-11-25)...')
    fires, all_days, us, bm, scm = load_fire_sim_universe(WINDOW_END)
    print(f"  Fires={len(fires)} across {len(all_days)} sessions")

    print('Running Q1...')
    q1_res, ovn_fs = run_q1(fires, all_days, us, bm, scm, lookups)

    print('Running Q2...')
    q2_res = run_q2(ovn_fs, ovn_rec)

    print('Running Q3...')
    q3_res = run_q3(fires, all_days, us, bm, scm)

    print('Running Q4...')
    q4_res = eval_candidate_rules(fires, all_days, us, bm, scm, ovn_rec)

    payload = _json_safe({
        'generated_at': dt.datetime.now().isoformat(timespec='seconds'),
        'prereg': 'docs/OVERNIGHT_ORDERFLOW_REVIEW_PREREG_20261126.md',
        'family': 'ovn_orderflow_review_20261126',
        'q1_profile': q1_res,
        'q2_conditions': q2_res,
        'q3_attribution': q3_res,
        'q4_risk_and_rules': q4_res,
    })

    os.makedirs(os.path.dirname(args.out_json), exist_ok=True)
    with open(args.out_json, 'w', encoding='utf-8') as fh:
        json.dump(payload, fh, indent=2)

    # Concise Markdown summary in reports/
    md_lines = [
        '# Focused Review of OVERNIGHT_ORDERFLOW (J119)',
        '',
        f"- **Generated:** {payload['generated_at']}",
        '- **Prereg:** `docs/OVERNIGHT_ORDERFLOW_REVIEW_PREREG_20261126.md` (`ovn_orderflow_review_20261126`, Looks #567 & #569)',
        f"- **Replay (`fire_sim`):** `2026-07-09..2026-11-25` (`{q1_res['n_fires']}` fires; `B0` took `{q1_res['n_b0_taken']}`)",
        f"- **Extended non-sealed reconstruction:** `2023-03-01..2025-05-16` (`N={q2_res['reconstructed_n_pre_seal']}`) + `2026-06-15..2026-11-25` (`N={q2_res['reconstructed_n_post_seal']}`) = **`N={q2_res['reconstructed_n_total']}`**",
        '',
        '## Q1 Key Numbers (fire_sim LIVE 2026-07-09..2026-11-25)',
        f"- ALL (`N={q1_res['n_fires']}`): net `${q1_res['distributions']['ALL']['dollars_LIVE']['sum']:+.2f}`, mean `${q1_res['distributions']['ALL']['dollars_LIVE']['mean']:+.2f}`, WR `{q1_res['distributions']['ALL']['dollars_LIVE']['win_pct']}%`",
        f"- LONG (`N={q1_res['distributions']['LONG']['dollars_LIVE']['n']}`): net `${q1_res['distributions']['LONG']['dollars_LIVE']['sum']:+.2f}` (`B0`: `${q1_res['distributions']['B0_LONG']['dollars_LIVE']['sum']:+.2f}` on `{q1_res['distributions']['B0_LONG']['dollars_LIVE']['n']}`)",
        f"- SHORT (`N={q1_res['distributions']['SHORT']['dollars_LIVE']['n']}`): net `${q1_res['distributions']['SHORT']['dollars_LIVE']['sum']:+.2f}` (`B0`: `${q1_res['distributions']['B0_SHORT']['dollars_LIVE']['sum']:+.2f}` on `{q1_res['distributions']['B0_SHORT']['dollars_LIVE']['n']}`)",
        '',
        '## Q4 Candidate Rules (B0 Replay 2026-07-09..2026-11-25)',
    ]
    for rr in q4_res['candidate_rules']:
        c = rr['comp']
        md_lines.append(
            f"- **{rr['id']}** (`{rr['verdict']}`): `dis={c['n_disagreed']}`, `delta=${c['delta']:+.2f}`, `CI80={c['ci80']}`, `p_holm={c['p_holm']}`, `dd_diff=${c['dd_diff']:+.2f}`, `prop busts {q4_res['b0_baseline']['prop_eval']['busts']}->{rr['prop_eval']['busts']}` / `passes {q4_res['b0_baseline']['prop_eval']['passes']}->{rr['prop_eval']['passes']}`"
        )
    with open(args.out_md, 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(md_lines) + '\n')

    # Print structured verification summary to stdout
    print('\n=== Q1 VERIFICATION ===')
    for sname in ('ALL', 'B0_TAKEN', 'LONG', 'B0_LONG', 'SHORT', 'B0_SHORT'):
        d = payload['q1_profile']['distributions'][sname]['dollars_LIVE']
        print(f"  {sname:10s}: n={d['n']:2d} net=${d['sum']:+8.2f} mean=${d['mean']:+7.2f} win={d['win_pct']}% worst=${d['min']:+7.2f} best=${d['max']:+7.2f}")
    print('  top5_abs_share_pct:', payload['q1_profile']['concentration']['top5_abs_share_pct'],
          'L3O:', payload['q1_profile']['concentration']['leave_top3_out_net'],
          'L5O:', payload['q1_profile']['concentration']['leave_top5_out_net'])

    print('\n=== Q2 EXTENDED RECONSTRUCTION (N_total=%d: PRE=%d, POST=%d) ===' % (
        q2_res['reconstructed_n_total'], q2_res['reconstructed_n_pre_seal'], q2_res['reconstructed_n_post_seal']))
    for k, v in q2_res['reconstructed_summary_and_splits'].items():
        if isinstance(v, list):
            for r in v:
                print(f"  [{k}] {r['cell']:24s} N={r['n']:2d} ({r['flag'][:4]}) net=${r['sum']:+8.2f} mean=${r['mean']:+7.2f} win={r['win_pct']}% CI80={r['ci80_mean']} p={r['p_boot_gt0']}")

    print('\n=== Q3 RECONCILIATION ===')
    print('  Q3a B0 high-VIX:', q3_res['q3a_high_vix']['with_ovn_of']['high_vix_b0'], '-> ex-OVN:', q3_res['q3a_high_vix']['without_ovn_of']['high_vix_b0'])
    print('  Q3b T1_q75 Cas Nov:', q3_res['q3b_t1_q75']['with_ovn_of']['cascade_nov_nt'], '-> ex-OVN:', q3_res['q3b_t1_q75']['without_ovn_of'])
    print('  Q3c B_K20_M010 Fix/Cas:', q3_res['q3c_vol_clock']['with_ovn_of']['fixed_delta'], q3_res['q3c_vol_clock']['with_ovn_of']['cascade_delta_nt'], '-> ex-OVN H2:', q3_res['q3c_vol_clock']['without_ovn_of']['fixed_h2'], q3_res['q3c_vol_clock']['without_ovn_of']['cascade_h2'])
    print('  Q3d B5 delta:', q3_res['q3d_b5_standdown']['with_ovn_of']['comp']['delta'], '-> ex-OVN:', q3_res['q3d_b5_standdown']['without_ovn_of']['comp']['delta'])

    print('\n=== Q4 PROP & CANDIDATE RULES ===')
    print('  B0 prop:', q4_res['b0_baseline']['prop_eval'], 'boot:', q4_res['b0_baseline']['prop_bootstrap'])
    print('  B2 prop:', q4_res['b2_prop_core']['prop_eval'])
    print('  OVN standalone prop:', q4_res['ovn_standalone']['prop_eval'])
    for rr in q4_res['candidate_rules']:
        c = rr['comp']
        print(f"  {rr['id']} [{rr['verdict']}]: dis={c['n_disagreed']} delta=${c['delta']:+.2f} CI80={c['ci80']} jk=${c['jackknife_delta']} p_holm={c['p_holm']} dd_diff=${c['dd_diff']:+.2f} plac_glx={rr['placebo_b0_glx_pct']}% plac_ovn={rr['placebo_b0_ovn_pct']}% prop={rr['prop_eval']['busts']}b/{rr['prop_eval']['passes']}p boot_pbust={rr['prop_bootstrap']['first_attempt_p_bust_pct']}%")
    print(f'\nWrote {args.out_json} and {args.out_md}')


if __name__ == '__main__':
    main()
