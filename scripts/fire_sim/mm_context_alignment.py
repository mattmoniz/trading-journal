"""Causal higher-timeframe context alignment gates for MARKET_MECHANICS fires (Job J22).

Reuses canonical codebase components (hr-022):
  - scripts/fire_sim/leaderboard.py (load_clean_sim_data, APPROXIMATE_FAMILIES)
  - scripts/fire_sim/level_context.py (load_db_tables, compute_atr60_scales,
    build_session_static_levels, _ref_price, FORBIDDEN_OUTCOME_COLS)
  - scripts/lib/fourHourLevels.mjs (build4h 6-slot CME 4H binning: slot=min(5, floor(sec/14400)), n>=60)
  - scripts/msm/store.py (session_open_utc_us, RTH_OPEN_S, RTH_CLOSE_S, ET, atomic_write)
  - scripts/fire_sim/simulate_fires.py (SEALED_START, SEALED_END, _ts_to_session_sec)
  - scripts/fire_sim/globex_exit_variants.py (load_demoted_types, day_block_paired_bootstrap,
    day_concentration, apply_holm_and_verdict pattern)
  - server/services/setupEligibility.js (MARKET_MECHANICS_SIM1_EXCLUDED: BRACKET_BREAKOUT_)

Context features (strictly causal, cv-118; outcome-blind):
  (a) 4H trend: sign of slope of a 20-bar EMA of 4-hour closes built from 1-min bars,
      using ONLY 4H bars CLOSED at or before fired_at.
  (b) 4H location: position of ref_price inside the prior 20 closed 4H bars' high-low range
      (0 = low, 1 = high).
  (c) Untouched major level: from level_context.py + level_prices/dvl/rth_minutes, checks
      key levels (PD_HIGH, PD_LOW, PW_POC, PD_VAH, PD_VAL, PW_VAH, PW_VAL) not yet touched
      in this session before fired_at (closed 1-min bars sec + 60 <= t_dec) within
      0.3 * expected_range (Head 1 forecast_range_pts where causal else 20d rolling 60m ATR).
      - Against the trade (a level the trade must break): 0 < dir_sign * (L - ref_px) <= 0.3 * range
      - Behind the trade (supporting floor/ceiling): -0.3 * range <= dir_sign * (L - ref_px) < 0

FIXED skip-only gates (written before outcomes; Holm m=3):
  G1: take only when trade direction == 4H trend sign
  G2: take longs only when 4H location <= 0.5 and shorts only when >= 0.5
  G3: skip when an untouched major level lies against the trade within 0.3 x expected range

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/mm_context_alignment.py
"""
import os
import sys
import json
import math
import datetime
import argparse
import subprocess
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MAIN_ROOT = ROOT if os.path.exists(os.path.join(ROOT, '.env')) else '/home/mmoniz/trading-journal'
DATA_ROOT = (
    ROOT
    if os.path.exists(os.path.join(ROOT, 'scratch', 'msm', 'minutes'))
    else MAIN_ROOT
)

MSM_DIR = os.path.join(ROOT, 'scripts', 'msm')
for _p in (HERE, MSM_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import store
if not os.path.exists(store.TICKS) and os.path.exists(os.path.join(DATA_ROOT, 'scratch', 'msm', 'ticks')):
    store.TICKS = os.path.join(DATA_ROOT, 'scratch', 'msm', 'ticks')

import leaderboard as LB
import level_context as LC
from simulate_fires import SEALED_START, SEALED_END, _ts_to_session_sec

if not os.path.exists(os.path.join(LB.ROOT, 'node_modules')) and os.path.exists(os.path.join(MAIN_ROOT, 'node_modules')):
    LB.ROOT = MAIN_ROOT

DATE_START = '2026-07-09'
DATE_END = '2026-11-20'
H1_START = '2026-07-09'
H1_END = '2026-10-10'
H2_START = '2026-10-13'
H2_END = '2026-11-20'
POST_SEAL_MIN = '2026-06-15'

MAJOR_LEVEL_NAMES = (
    'PD_HIGH',
    'PD_LOW',
    'PW_POC',
    'PD_VAH',
    'PD_VAL',
    'PW_VAH',
    'PW_VAL',
)
UNTOUCHED_RANGE_MULT = 0.3
EMA_SPAN_4H = 20
RANGE_BARS_4H = 20
MIN_BARS_PER_4H = 60

SEED = 20261122
N_BOOT = 10000
N_PLACEBO = 1000
ALPHA_ONE_SIDED = 0.025  # matches 95% two-sided CI lower bound > 0

LOOK_FAMILY = 'mm_context_alignment_explore_20261122'
GATE_NAMES = ('G1', 'G2', 'G3')


def assert_no_sealed(dates_iter, label='data'):
    """Assert zero rows fall inside the sealed window 2025-05-17..2026-06-14."""
    s = pd.Series(list(dates_iter), dtype=str)
    bad = s[(s >= SEALED_START) & (s <= SEALED_END)]
    if len(bad) > 0:
        raise RuntimeError(f'Sealed window violation ({SEALED_START}..{SEALED_END}) in {label}: {len(bad)} rows')


def log_explore_look():
    """Log ONE EXPLORE look (tests=3) via scripts/msm/log_look.mjs; returns id (or looks up existing ref)."""
    payload = {
        'family': LOOK_FAMILY,
        'dataWindow': f'{DATE_START}..{DATE_END} (clean MARKET_MECHANICS, blind SIM_FORWARD_TEST excluded, sealed {SEALED_START}..{SEALED_END} unread)',
        'kind': 'EXPLORE',
        'tests': 3,
        'label': 'J22 higher-timeframe context alignment skip-only gates (G1 4H EMA20 slope sign, G2 4H 20-bar range location, G3 untouched major level against trade within 0.3x range) on STRESS band',
        'script': 'scripts/fire_sim/mm_context_alignment.py',
        'ref': LOOK_FAMILY,
    }
    log_js = os.path.join(MAIN_ROOT, 'scripts', 'msm', 'log_look.mjs')
    r = subprocess.run(['node', log_js, json.dumps(payload)], capture_output=True, text=True, cwd=MAIN_ROOT)
    if r.returncode != 0:
        raise RuntimeError(f'log_look.mjs failed: {r.stderr or r.stdout}')
    res = json.loads(r.stdout.strip().splitlines()[-1])
    if res.get('id') is None:
        js = (
            "import { query } from './server/db.js';"
            "const r = await query('SELECT id FROM research_looks WHERE ref = $1', [process.argv[1]]);"
            "console.log(JSON.stringify({ id: r.rows[0]?.id ?? null })); process.exit(0);"
        )
        r_q = subprocess.run(['node', '--input-type=module', '-e', js, payload['ref']], capture_output=True, text=True, cwd=MAIN_ROOT)
        if r_q.returncode == 0 and r_q.stdout.strip():
            res['id'] = json.loads(r_q.stdout.strip().splitlines()[-1]).get('id')
    return res['id']


def load_sim1_exclusions():
    """Load SIM1_STEPDOWN demoted types (sim1_demote_manual.mjs) and MARKET_MECHANICS_SIM1_EXCLUDED (setupEligibility.js)."""
    script = os.path.join(MAIN_ROOT, 'scripts', 'sim1_demote_manual.mjs')
    r = subprocess.run(['node', script, '--list'], capture_output=True, text=True, cwd=MAIN_ROOT)
    if r.returncode != 0:
        raise RuntimeError(f'sim1_demote_manual.mjs --list failed: {r.stderr or r.stdout}')
    demoted = set()
    for line in r.stdout.splitlines():
        parts = line.strip().split()
        if len(parts) >= 2 and parts[0] == 'DEMOTED':
            demoted.add(parts[1])

    js = (
        "import { MARKET_MECHANICS_SIM1_EXCLUDED } from './server/services/setupEligibility.js';"
        "console.log(JSON.stringify([...MARKET_MECHANICS_SIM1_EXCLUDED.keys()]));"
    )
    r2 = subprocess.run(['node', '--input-type=module', '-e', js], capture_output=True, text=True, cwd=MAIN_ROOT)
    if r2.returncode != 0:
        raise RuntimeError(f'Failed to load MARKET_MECHANICS_SIM1_EXCLUDED: {r2.stderr or r2.stdout}')
    excluded_prefixes = tuple(json.loads(r2.stdout.strip().splitlines()[-1]))
    return demoted, excluded_prefixes


def fired_at_to_utc_us(ts_str):
    """Convert naive ET timestamp string ('YYYY-MM-DD HH:MM:SS[.fff]') to UTC microseconds via store.ET."""
    ts = pd.Timestamp(str(ts_str))
    dt = ts.to_pydatetime().replace(tzinfo=store.ET)
    return int(round(dt.timestamp() * 1_000_000))


def build_4h_bars(minutes_df, min_bars=MIN_BARS_PER_4H, ema_span=EMA_SPAN_4H):
    """Build 4-hour OHLC bars from 1-min bars following scripts/lib/fourHourLevels.mjs#L5-L8.

    Session of trade_date d runs [0, 82800) seconds since 18:00 ET prior calendar day.
    6 slots per session:
      slot 0..4: [k*14400, (k+1)*14400), closes at (k+1)*14400
      slot 5:    [72000, 82800), closes at 82800 (17:00 ET)
    Each 1-min bar is stamped at minute start `sec` and closes at `sec + 60 <= close_sec`.
    Only bars with >= min_bars 1-min bars are retained.
    """
    if minutes_df is None or len(minutes_df) == 0:
        return pd.DataFrame(columns=['date', 'slot', 'o', 'h', 'l', 'c', 'n', 'close_sec', 'close_utc_us', 'ema20', 'ema20_slope'])

    mn = minutes_df[['date', 'sec', 'o', 'h', 'l', 'c']].copy()
    mn['date'] = mn['date'].astype(str)
    assert_no_sealed(mn['date'], label='NQ_minutes_4h')
    mn = mn[(mn['sec'] >= 0) & (mn['sec'] < 82800)].sort_values(['date', 'sec']).reset_index(drop=True)
    if len(mn) == 0:
        return pd.DataFrame(columns=['date', 'slot', 'o', 'h', 'l', 'c', 'n', 'close_sec', 'close_utc_us', 'ema20', 'ema20_slope'])

    mn['slot'] = np.minimum(5, (mn['sec'].astype(np.int64) // 14400))
    bars = mn.groupby(['date', 'slot'], sort=True).agg(
        o=('o', 'first'),
        h=('h', 'max'),
        l=('l', 'min'),
        c=('c', 'last'),
        n=('c', 'size'),
    ).reset_index()
    bars = bars[bars['n'] >= int(min_bars)].copy()
    bars['close_sec'] = np.where(bars['slot'] < 5, (bars['slot'] + 1) * 14400, 82800).astype(np.int64)

    open_cache = {}
    close_utc = np.empty(len(bars), dtype=np.int64)
    for idx, r in enumerate(bars.itertuples()):
        d = str(r.date)
        if d not in open_cache:
            open_cache[d] = int(store.session_open_utc_us(d))
        close_utc[idx] = open_cache[d] + int(r.close_sec) * 1_000_000

    bars['close_utc_us'] = close_utc
    bars = bars.sort_values('close_utc_us').reset_index(drop=True)
    bars['ema20'] = bars['c'].astype(float).ewm(span=int(ema_span), adjust=False).mean()
    bars['ema20_slope'] = bars['ema20'].diff()
    return bars


def compute_4h_features_at_time(bars_4h, close_utc_arr, fired_utc_us, ref_px, range_bars=RANGE_BARS_4H):
    """Strictly causal 4H features using ONLY 4H bars with close_utc_us <= fired_utc_us (cv-118)."""
    idx = int(np.searchsorted(close_utc_arr, int(fired_utc_us), side='right'))
    if idx < max(2, int(range_bars)):
        return {
            'n_closed_4h': int(idx),
            'last_4h_close_utc_us': None,
            'ema20_4h': np.nan,
            'ema20_4h_slope': np.nan,
            'trend_4h_sign': 0,
            'hi20_4h': np.nan,
            'lo20_4h': np.nan,
            'loc_4h': np.nan,
        }

    last_i = idx - 1
    slope = float(bars_4h['ema20_slope'].iloc[last_i])
    ema_val = float(bars_4h['ema20'].iloc[last_i])
    trend_sign = 1 if (math.isfinite(slope) and slope > 0.0) else (-1 if (math.isfinite(slope) and slope < 0.0) else 0)

    win = bars_4h.iloc[idx - int(range_bars):idx]
    hi20 = float(win['h'].max())
    lo20 = float(win['l'].min())
    rng20 = hi20 - lo20
    if np.isfinite(ref_px) and math.isfinite(rng20) and rng20 > 0.0:
        loc_4h = (float(ref_px) - lo20) / rng20
    else:
        loc_4h = np.nan

    return {
        'n_closed_4h': int(idx),
        'last_4h_close_utc_us': int(close_utc_arr[last_i]),
        'ema20_4h': ema_val,
        'ema20_4h_slope': slope,
        'trend_4h_sign': int(trend_sign),
        'hi20_4h': hi20,
        'lo20_4h': lo20,
        'loc_4h': float(loc_4h) if math.isfinite(loc_4h) else np.nan,
    }


def _reconstruct_pw_va_from_rth(d_sess, rth_mn_by_date, tick=0.25):
    """Causal fallback for PW_POC / PW_VAH / PW_VAL from prior Mon-Fri week RTH 1-min bars (compute_levels.js)."""
    dt = pd.Timestamp(d_sess)
    mon = dt - pd.Timedelta(days=dt.dayofweek)
    pw_mon = (mon - pd.Timedelta(days=7)).strftime('%Y-%m-%d')
    pw_fri = (mon - pd.Timedelta(days=3)).strftime('%Y-%m-%d')
    pw_days = sorted(d for d in rth_mn_by_date.keys() if d < d_sess and pw_mon <= d <= pw_fri)
    if not pw_days:
        return {}
    bars = pd.concat([rth_mn_by_date[d] for d in pw_days], ignore_index=True)
    if len(bars) == 0:
        return {}
    # Typical-price tick-bin volume profile (matches compute_levels.js computeValueArea)
    tp = (bars['h'].astype(float).values + bars['l'].astype(float).values + bars['c'].astype(float).values) / 3.0
    vol = bars['v'].astype(float).values
    bins = np.round(tp / tick) * tick
    prof = pd.Series(vol).groupby(bins).sum().sort_index()
    if len(prof) == 0 or float(prof.sum()) <= 0:
        return {}
    prices = prof.index.values.astype(float)
    vols = prof.values.astype(float)
    poc_idx = int(np.argmax(vols))
    poc = float(prices[poc_idx])
    target_vol = 0.70 * float(vols.sum())
    cum_vol = float(vols[poc_idx])
    lo_i = poc_idx
    hi_i = poc_idx
    while cum_vol < target_vol and (lo_i > 0 or hi_i < len(vols) - 1):
        v_down = float(vols[lo_i - 1]) if lo_i > 0 else -1.0
        v_up = float(vols[hi_i + 1]) if hi_i < len(vols) - 1 else -1.0
        if v_up >= v_down and hi_i < len(vols) - 1:
            hi_i += 1
            cum_vol += float(vols[hi_i])
        elif lo_i > 0:
            lo_i -= 1
            cum_vol += float(vols[lo_i])
        else:
            break
    return {
        'PW_POC': (poc, 'WEEKLY'),
        'PW_VAH': (float(prices[hi_i]), 'WEEKLY'),
        'PW_VAL': (float(prices[lo_i]), 'WEEKLY'),
    }


def get_major_levels_for_session(d_sess, lp_by_date, lp_dates_sorted, dvl_df, acd_df, rth_mn_by_date):
    """Causal dict {level_name: price} for MAJOR_LEVEL_NAMES using level_context.build_session_static_levels.

    When d_sess is missing from level_prices (e.g. 2026-07-22..24, 2026-08-07), also causally recovers
    PW_POC / PW_VAH / PW_VAL from an earlier date (< d_sess) of the same Mon-Fri calendar week in
    lp_by_date, or falls back to prior-week RTH bars (< d_sess).
    """
    static, _lp_raw, _first_m = LC.build_session_static_levels(
        d_sess, lp_by_date, lp_dates_sorted, dvl_df, acd_df, rth_mn_by_date,
    )
    need_pw = [k for k in ('PW_POC', 'PW_VAH', 'PW_VAL') if k not in static]
    if need_pw:
        dt = pd.Timestamp(d_sess)
        mon_str = (dt - pd.Timedelta(days=dt.dayofweek)).strftime('%Y-%m-%d')
        same_week_prior = [d for d in lp_dates_sorted if mon_str <= d < d_sess]
        for cand_d in reversed(same_week_prior):
            cand_lp = lp_by_date[cand_d]
            for k in need_pw:
                if k not in static and k in cand_lp and np.isfinite(cand_lp[k][0]):
                    static[k] = cand_lp[k]
        still_missing = [k for k in ('PW_POC', 'PW_VAH', 'PW_VAL') if k not in static]
        if still_missing:
            rec_pw = _reconstruct_pw_va_from_rth(d_sess, rth_mn_by_date)
            for k in still_missing:
                if k in rec_pw:
                    static[k] = rec_pw[k]

    return {
        k: float(static[k][0])
        for k in MAJOR_LEVEL_NAMES
        if k in static and np.isfinite(static[k][0])
    }


def evaluate_untouched_major_levels(ref_px, dir_sign, scale_pts, major_levels, mn_sess_before, range_mult=UNTOUCHED_RANGE_MULT):
    """Evaluate untouched major levels within range_mult * scale_pts on both sides of the trade (cv-118).

    `mn_sess_before` MUST contain only closed 1-minute bars of THIS session with sec + 60 <= t_dec.
    A level L is touched this session iff closed bars span L (sess_min_l <= L <= sess_max_h).

    Side convention (matches level_context.py#L549-L551 and test_fire_sim.py#L607):
      toward_pts = dir_sign * (L - ref_px)
      - Against the trade (a level the trade must break): 0 < toward_pts <= range_mult * scale_pts
      - Behind the trade (supporting floor/ceiling, AWAY): -range_mult * scale_pts <= toward_pts < 0
      - At ref_px: toward_pts == 0
    """
    if not major_levels or not np.isfinite(ref_px) or not np.isfinite(scale_pts) or scale_pts <= 0 or not np.isfinite(dir_sign):
        return {
            'n_major_levels': 0,
            'n_untouched_major': 0,
            'untouched_against': False,
            'untouched_against_name': None,
            'untouched_against_dist_range': np.nan,
            'untouched_against_count': 0,
            'untouched_behind': False,
            'untouched_behind_name': None,
            'untouched_behind_dist_range': np.nan,
            'untouched_behind_count': 0,
            'untouched_at': False,
        }

    if mn_sess_before is not None and len(mn_sess_before) > 0:
        sess_min_l = float(mn_sess_before['l'].min())
        sess_max_h = float(mn_sess_before['h'].max())
        has_bars = True
    else:
        sess_min_l = np.inf
        sess_max_h = -np.inf
        has_bars = False

    untouched = {}
    for name, price in major_levels.items():
        if has_bars and (sess_min_l <= price <= sess_max_h):
            continue
        untouched[name] = price

    against_hits = []
    behind_hits = []
    at_hits = []
    max_pts = float(range_mult) * float(scale_pts)

    for name, price in untouched.items():
        toward_pts = float(dir_sign) * (float(price) - float(ref_px))
        toward_rng = toward_pts / float(scale_pts)
        if 0.0 < toward_pts <= max_pts:
            against_hits.append((toward_rng, name))
        elif -max_pts <= toward_pts < 0.0:
            behind_hits.append((abs(toward_rng), toward_rng, name))
        elif toward_pts == 0.0:
            at_hits.append(name)

    against_hits.sort(key=lambda x: (x[0], x[1]))
    behind_hits.sort(key=lambda x: (x[0], x[2]))

    return {
        'n_major_levels': int(len(major_levels)),
        'n_untouched_major': int(len(untouched)),
        'untouched_against': bool(len(against_hits) > 0),
        'untouched_against_name': against_hits[0][1] if against_hits else None,
        'untouched_against_dist_range': round(float(against_hits[0][0]), 6) if against_hits else np.nan,
        'untouched_against_count': int(len(against_hits)),
        'untouched_behind': bool(len(behind_hits) > 0),
        'untouched_behind_name': behind_hits[0][2] if behind_hits else None,
        'untouched_behind_dist_range': round(float(behind_hits[0][1]), 6) if behind_hits else np.nan,
        'untouched_behind_count': int(len(behind_hits)),
        'untouched_at': bool(len(at_hits) > 0),
    }


def compute_context_features(fires_mm_df, minutes_df, lp_df, dvl_df, acd_df, h3_df):
    """Outcome-blind computation of causal (a) 4H trend, (b) 4H location, (c) untouched major levels."""
    bad_in = LC.FORBIDDEN_OUTCOME_COLS & set(fires_mm_df.columns)
    assert not bad_in, f'Outcome-blindness violated on input fires_mm_df: {sorted(bad_in)}'

    assert_no_sealed(fires_mm_df['session_date'], label='fires_mm')
    assert_no_sealed(minutes_df['date'], label='NQ_minutes')
    for lbl, tbl, col in (
        ('level_prices', lp_df, 'trade_date'),
        ('developing_value_log', dvl_df, 'trade_date'),
        ('acd_daily_log', acd_df, 'trade_date'),
    ):
        if tbl is not None and len(tbl) > 0:
            assert_no_sealed(tbl[col], label=lbl)

    bars_4h = build_4h_bars(minutes_df)
    close_utc_arr = bars_4h['close_utc_us'].values.astype(np.int64) if len(bars_4h) else np.empty(0, dtype=np.int64)

    # Head 1 causal forecast_range_pts (reuses level_context.py#L459-L463)
    h1_map = {}
    if h3_df is not None and len(h3_df) > 0:
        assert_no_sealed(h3_df['date'], label='head3')
        for r in h3_df[['id', 'date', 'forecast_range_pts']].dropna().itertuples():
            if np.isfinite(r.forecast_range_pts) and r.forecast_range_pts > 0:
                h1_map[int(r.id)] = (str(r.date), float(r.forecast_range_pts))

    lp_by_date = {}
    if lp_df is not None and len(lp_df) > 0:
        for d, g in lp_df.groupby('trade_date', sort=True):
            lp_by_date[str(d)] = {str(r.level_name): (float(r.price), str(r.category)) for r in g.itertuples() if pd.notna(r.price)}
    lp_dates_sorted = sorted(lp_by_date.keys())

    mn_by_date = {}
    rth_mn_by_date = {}
    if minutes_df is not None and len(minutes_df) > 0:
        for d, g in minutes_df.groupby('date', sort=True):
            gs = g.sort_values('sec')
            mn_by_date[str(d)] = gs
            rth_part = gs[(gs['sec'] >= LC.RTH_OPEN_S) & (gs['sec'] < LC.RTH_CLOSE_S)]
            if len(rth_part) > 0:
                rth_mn_by_date[str(d)] = rth_part

    rth_atr60, gbx_atr60, atr20_rth = LC.compute_atr60_scales(minutes_df)
    fallback_rth = float(np.median(list(rth_atr60.values()))) if rth_atr60 else 150.0
    fallback_gbx = float(np.median(list(gbx_atr60.values()))) if gbx_atr60 else 90.0

    major_cache = {}
    open_cache = {}
    rows = []

    for row in fires_mm_df.itertuples():
        fid = int(row.id)
        d_sess = str(row.session_date)
        fired_at = str(row.fired_at)
        session = str(row.session)
        direction = str(row.direction) if pd.notna(row.direction) else None
        dir_sign = 1.0 if direction == 'LONG' else (-1.0 if direction == 'SHORT' else np.nan)
        ref_px = LC._ref_price({
            'price_at_detection': row.price_at_detection,
            'entry_zone_low': row.entry_zone_low,
            'entry_zone_high': row.entry_zone_high,
        })

        if d_sess not in open_cache:
            open_cache[d_sess] = int(store.session_open_utc_us(d_sess))
        open_us = open_cache[d_sess]
        t_dec = _ts_to_session_sec(fired_at, open_us)
        fired_utc_us = fired_at_to_utc_us(fired_at)

        f4h = compute_4h_features_at_time(bars_4h, close_utc_arr, fired_utc_us, ref_px)

        # Expected range scale_pts (level_context.py#L500-L525)
        h1_hit = h1_map.get(fid)
        if h1_hit is not None and h1_hit[0] == d_sess:
            scale_pts = h1_hit[1]
            scale_src = 'HEAD1_FORECAST'
        elif session == 'RTH':
            if d_sess in rth_atr60:
                scale_pts = rth_atr60[d_sess]
                scale_src = 'ATR60_RTH_20D'
            elif d_sess in atr20_rth:
                scale_pts = 0.35 * atr20_rth[d_sess]
                scale_src = 'ATR20_SCALED_FALLBACK'
            else:
                prior_keys = [k for k in rth_atr60.keys() if k < d_sess]
                scale_pts = rth_atr60[max(prior_keys)] if prior_keys else fallback_rth
                scale_src = 'ATR60_RTH_20D'
        else:
            if d_sess in gbx_atr60:
                scale_pts = gbx_atr60[d_sess]
                scale_src = 'ATR60_GBX_20D'
            else:
                prior_keys = [k for k in gbx_atr60.keys() if k < d_sess]
                scale_pts = gbx_atr60[max(prior_keys)] if prior_keys else fallback_gbx
                scale_src = 'ATR60_GBX_20D'

        if d_sess not in major_cache:
            major_cache[d_sess] = get_major_levels_for_session(
                d_sess, lp_by_date, lp_dates_sorted, dvl_df, acd_df, rth_mn_by_date,
            )
        major_lvls = major_cache[d_sess]

        mn_sess = mn_by_date.get(d_sess)
        if mn_sess is not None and len(mn_sess) > 0:
            mn_before = mn_sess[(mn_sess['sec'] >= 0.0) & (mn_sess['sec'] + 60.0 <= t_dec)]
        else:
            mn_before = None

        lvl_res = evaluate_untouched_major_levels(ref_px, dir_sign, scale_pts, major_lvls, mn_before)

        # Fixed gates (written before outcomes)
        g1_take = bool(np.isfinite(dir_sign) and int(dir_sign) == int(f4h['trend_4h_sign']))
        if direction == 'LONG':
            g2_take = bool(np.isfinite(f4h['loc_4h']) and f4h['loc_4h'] <= 0.5)
        elif direction == 'SHORT':
            g2_take = bool(np.isfinite(f4h['loc_4h']) and f4h['loc_4h'] >= 0.5)
        else:
            g2_take = False
        g3_take = bool(not lvl_res['untouched_against'])

        rows.append({
            'id': fid,
            'ref_price': ref_px,
            't_dec_sec': round(float(t_dec), 3),
            'range_scale_pts': round(float(scale_pts), 4) if np.isfinite(scale_pts) else np.nan,
            'range_scale_source': scale_src,
            'n_closed_4h': f4h['n_closed_4h'],
            'ema20_4h': round(f4h['ema20_4h'], 4) if np.isfinite(f4h['ema20_4h']) else np.nan,
            'ema20_4h_slope': round(f4h['ema20_4h_slope'], 4) if np.isfinite(f4h['ema20_4h_slope']) else np.nan,
            'trend_4h_sign': f4h['trend_4h_sign'],
            'hi20_4h': round(f4h['hi20_4h'], 4) if np.isfinite(f4h['hi20_4h']) else np.nan,
            'lo20_4h': round(f4h['lo20_4h'], 4) if np.isfinite(f4h['lo20_4h']) else np.nan,
            'loc_4h': round(f4h['loc_4h'], 6) if np.isfinite(f4h['loc_4h']) else np.nan,
            'n_major_levels': lvl_res['n_major_levels'],
            'n_untouched_major': lvl_res['n_untouched_major'],
            'untouched_against': lvl_res['untouched_against'],
            'untouched_against_name': lvl_res['untouched_against_name'],
            'untouched_against_dist_range': lvl_res['untouched_against_dist_range'],
            'untouched_against_count': lvl_res['untouched_against_count'],
            'untouched_behind': lvl_res['untouched_behind'],
            'untouched_behind_name': lvl_res['untouched_behind_name'],
            'untouched_behind_dist_range': lvl_res['untouched_behind_dist_range'],
            'untouched_behind_count': lvl_res['untouched_behind_count'],
            'untouched_at': lvl_res['untouched_at'],
            'G1_take': g1_take,
            'G2_take': g2_take,
            'G3_take': g3_take,
        })

    out_df = pd.DataFrame(rows)
    bad_out = LC.FORBIDDEN_OUTCOME_COLS & set(out_df.columns)
    assert not bad_out, f'Outcome-blindness violated on output: {sorted(bad_out)}'
    return out_df


def day_block_skip_bootstrap(df, pnl_col, gate_col, n_boot=N_BOOT, seed=SEED):
    """Day-block bootstrap for BOTH:
      - portfolio_lift: paired per-fire diff d_i = (y_i if keep_i else 0) - y_i = (-y_i if skipped else 0)
      - cond_lift: mean(y_taken) - mean(y_all) computed inside each day-block resample
    """
    n = int(len(df))
    days = int(df['session_date'].nunique()) if n > 0 else 0
    if n == 0:
        return {
            'n_all': 0, 'days_all': 0, 'n_taken': 0, 'days_taken': 0, 'n_skipped': 0, 'days_skipped': 0,
            'mean_all': None, 'mean_taken': None, 'mean_skipped': None,
            'portfolio_lift': None, 'port_ci80': None, 'port_ci95': None, 'port_p_one_sided': None,
            'cond_lift': None, 'cond_ci80': None, 'cond_ci95': None, 'cond_p_one_sided': None,
            'port_boot_dist': None, 'cond_boot_dist': None,
        }

    y = df[pnl_col].astype(float).values
    keep = df[gate_col].astype(bool).values
    taken = df[keep]
    skipped = df[~keep]

    mean_all = float(np.mean(y))
    mean_taken = float(taken[pnl_col].astype(float).mean()) if len(taken) > 0 else None
    mean_skipped = float(skipped[pnl_col].astype(float).mean()) if len(skipped) > 0 else None
    port_diff = np.where(keep, 0.0, -y)
    port_obs = float(np.mean(port_diff))
    cond_obs = float(mean_taken - mean_all) if mean_taken is not None else None

    if days < 2 or len(taken) == 0:
        return {
            'n_all': n, 'days_all': days,
            'n_taken': int(len(taken)), 'days_taken': int(taken['session_date'].nunique()),
            'n_skipped': int(len(skipped)), 'days_skipped': int(skipped['session_date'].nunique()),
            'mean_all': round(mean_all, 2),
            'mean_taken': round(mean_taken, 2) if mean_taken is not None else None,
            'mean_skipped': round(mean_skipped, 2) if mean_skipped is not None else None,
            'portfolio_lift': round(port_obs, 2), 'port_ci80': None, 'port_ci95': None, 'port_p_one_sided': None,
            'cond_lift': round(cond_obs, 2) if cond_obs is not None else None, 'cond_ci80': None, 'cond_ci95': None, 'cond_p_one_sided': None,
            'port_boot_dist': None, 'cond_boot_dist': None,
        }

    # Aggregate sums and counts per session_date for vectorized day-block bootstrap
    day_df = pd.DataFrame({
        'd': df['session_date'].values,
        'y': y,
        'y_keep': np.where(keep, y, 0.0),
        'k': keep.astype(float),
        'pdiff': port_diff,
    })
    grp = day_df.groupby('d', sort=True).agg(
        n_all=('y', 'size'),
        sum_all=('y', 'sum'),
        n_keep=('k', 'sum'),
        sum_keep=('y_keep', 'sum'),
        sum_pdiff=('pdiff', 'sum'),
    )
    g = len(grp)
    n_all_d = grp['n_all'].values.astype(float)
    sum_all_d = grp['sum_all'].values.astype(float)
    n_keep_d = grp['n_keep'].values.astype(float)
    sum_keep_d = grp['sum_keep'].values.astype(float)
    sum_pdiff_d = grp['sum_pdiff'].values.astype(float)

    rng = np.random.default_rng(seed)
    idx = rng.integers(0, g, size=(n_boot, g))

    tot_n = n_all_d[idx].sum(axis=1)
    boot_port = sum_pdiff_d[idx].sum(axis=1) / tot_n
    pq025, pq10, pq90, pq975 = np.quantile(boot_port, [0.025, 0.10, 0.90, 0.975])
    p_port = float((np.sum(boot_port <= 0.0) + 1.0) / (n_boot + 1.0))

    boot_n_keep = n_keep_d[idx].sum(axis=1)
    valid_c = boot_n_keep > 0
    if valid_c.sum() >= max(50, n_boot // 10):
        boot_cond = (sum_keep_d[idx][valid_c].sum(axis=1) / boot_n_keep[valid_c]) - (sum_all_d[idx][valid_c].sum(axis=1) / tot_n[valid_c])
        cq025, cq10, cq90, cq975 = np.quantile(boot_cond, [0.025, 0.10, 0.90, 0.975])
        p_cond = float((np.sum(boot_cond <= 0.0) + 1.0) / (len(boot_cond) + 1.0))
        cond_ci80 = [round(float(cq10), 2), round(float(cq90), 2)]
        cond_ci95 = [round(float(cq025), 2), round(float(cq975), 2)]
        cond_p = round(p_cond, 5)
    else:
        boot_cond = None
        cond_ci80 = cond_ci95 = cond_p = None

    return {
        'n_all': n,
        'days_all': days,
        'n_taken': int(len(taken)),
        'days_taken': int(taken['session_date'].nunique()),
        'n_skipped': int(len(skipped)),
        'days_skipped': int(skipped['session_date'].nunique()),
        'keep_rate': round(float(len(taken) / n), 4),
        'mean_all': round(mean_all, 2),
        'mean_taken': round(mean_taken, 2) if mean_taken is not None else None,
        'mean_skipped': round(mean_skipped, 2) if mean_skipped is not None else None,
        'total_all': round(float(np.sum(y)), 2),
        'total_taken': round(float(taken[pnl_col].astype(float).sum()), 2) if len(taken) else 0.0,
        'total_skipped': round(float(skipped[pnl_col].astype(float).sum()), 2) if len(skipped) else 0.0,
        'portfolio_lift': round(port_obs, 2),
        'port_ci80': [round(float(pq10), 2), round(float(pq90), 2)],
        'port_ci95': [round(float(pq025), 2), round(float(pq975), 2)],
        'port_p_one_sided': round(p_port, 5),
        'cond_lift': round(cond_obs, 2) if cond_obs is not None else None,
        'cond_ci80': cond_ci80,
        'cond_ci95': cond_ci95,
        'cond_p_one_sided': cond_p,
        'port_boot_dist': boot_port,
        'cond_boot_dist': boot_cond,
    }


def top_k_day_share(df, pnl_col, gate_col, top_k=5):
    """Top-5-day share of taken P&L and of gated-minus-all portfolio delta (None when total <= 0)."""
    if len(df) == 0:
        return {'top5_share_taken_total': None, 'top5_share_delta': None}
    y = df[pnl_col].astype(float).values
    keep = df[gate_col].astype(bool).values

    taken_df = df[keep]
    if len(taken_df) > 0:
        daily_taken = taken_df.groupby('session_date', sort=True)[pnl_col].sum().sort_values(ascending=False)
        tot_t = float(daily_taken.sum())
        top_t = float(daily_taken.iloc[:top_k].sum())
        share_taken = round(top_t / tot_t, 4) if tot_t > 0 else None
    else:
        share_taken = None

    pdiff = pd.Series(np.where(keep, 0.0, -y), index=df.index)
    daily_delta = pdiff.groupby(df['session_date']).sum().sort_values(ascending=False)
    tot_d = float(daily_delta.sum())
    top_d = float(daily_delta.iloc[:top_k].sum())
    share_delta = round(top_d / tot_d, 4) if tot_d > 0 else None

    return {
        'top5_share_taken_total': share_taken,
        'top5_share_delta': share_delta,
    }


def run_dayblock_family_placebo(df, pnl_col, gate_col, n_draws=N_PLACEBO, seed=SEED):
    """cv-007 placebo: day-block permutation of gate labels within (session, mm_family).

    For each (session, mm_family) stratum, distinct session_dates are permuted. Day j inherits
    day pi(j)'s gate label block (tiled if source block is shorter than destination day's fire
    count, or a random contiguous-modulo slice of length n_j if longer, preserving day-level
    clustering and exact within-(session, family) distribution).
    """
    n = len(df)
    if n == 0:
        return None
    y = df[pnl_col].astype(float).values
    keep_obs = df[gate_col].astype(bool).values
    if len(np.unique(keep_obs)) < 2 and not keep_obs.any():
        return None

    mean_all = float(np.mean(y))
    obs_port = float(np.mean(np.where(keep_obs, 0.0, -y)))
    obs_cond = float(np.mean(y[keep_obs]) - mean_all) if keep_obs.any() else None

    # Pre-index strata: list of (day_dest_indices, list_of_day_label_arrays)
    strata = []
    for (_ses, _fam), g in df.groupby(['session', 'mm_family'], sort=True):
        day_indices = []
        day_labels = []
        for _d, dg in g.sort_values(['fired_at', 'id']).groupby('session_date', sort=True):
            day_indices.append(dg.index.values)
            day_labels.append(dg[gate_col].astype(bool).values)
        strata.append((day_indices, day_labels))

    pos_map = np.empty(int(df.index.max()) + 1, dtype=np.int64) if len(df) else np.empty(0, dtype=np.int64)
    for pos, ix in enumerate(df.index):
        pos_map[ix] = pos

    strata_pos = [([pos_map[ix] for ix in d_idx], d_lbl) for d_idx, d_lbl in strata]

    rng = np.random.default_rng(seed)
    port_draws = np.empty(n_draws, dtype=float)
    cond_draws = np.full(n_draws, np.nan, dtype=float)

    for b in range(n_draws):
        perm_keep = np.empty(n, dtype=bool)
        for d_idx_list, d_lbl_list in strata_pos:
            k_days = len(d_idx_list)
            perm = rng.permutation(k_days) if k_days > 1 else np.array([0])
            for j in range(k_days):
                dest_pos = d_idx_list[j]
                src_lbl = d_lbl_list[int(perm[j])]
                m_dest = len(dest_pos)
                m_src = len(src_lbl)
                if m_src == m_dest:
                    assigned = src_lbl
                else:
                    start = int(rng.integers(0, m_src))
                    assigned = np.take(src_lbl, np.arange(start, start + m_dest) % m_src)
                perm_keep[dest_pos] = assigned

        port_draws[b] = float(np.mean(np.where(perm_keep, 0.0, -y)))
        if perm_keep.any():
            cond_draws[b] = float(np.mean(y[perm_keep]) - mean_all)

    def _summ(obs_val, draws):
        valid = draws[np.isfinite(draws)]
        if obs_val is None or len(valid) == 0:
            return None
        pm = float(np.mean(valid))
        psd = float(np.std(valid, ddof=1)) if len(valid) > 1 else 0.0
        p95 = float(np.quantile(valid, 0.95))
        thresh_2sd = pm + 2.0 * psd
        emp_p = float((np.sum(valid >= obs_val) + 1.0) / (len(valid) + 1.0))
        return {
            'obs': round(obs_val, 2),
            'placebo_mean': round(pm, 2),
            'placebo_sd': round(psd, 2),
            'placebo_p95': round(p95, 2),
            'placebo_mean_plus_2sd': round(thresh_2sd, 2),
            'beats_p95': bool(obs_val > p95),
            'beats_2sd': bool(obs_val > thresh_2sd),
            'empirical_p': round(emp_p, 4),
        }

    return {
        'n_draws': int(n_draws),
        'portfolio_lift': _summ(obs_port, port_draws),
        'cond_lift': _summ(obs_cond, cond_draws),
    }


def apply_holm_m3(gate_results, h1_results, h2_results, placebos, metric='port'):
    """Apply Holm (m=3) across G1, G2, G3 and check holds_up criteria.

    Holds up iff:
      1) H1 lift > 0
      2) H2 lift > 0
      3) Holm-adjusted 95% LB > 0 (and p_holm < 0.025)
      4) Beats day-block within-(session, family) permutation placebo (obs > p95 and obs > mean + 2*SD)
    """
    p_key = 'port_p_one_sided' if metric == 'port' else 'cond_p_one_sided'
    b_key = 'port_boot_dist' if metric == 'port' else 'cond_boot_dist'
    l_key = 'portfolio_lift' if metric == 'port' else 'cond_lift'
    pl_key = 'portfolio_lift' if metric == 'port' else 'cond_lift'

    items = []
    for g in GATE_NAMES:
        res = gate_results[g]
        p_raw = res[p_key] if res.get(p_key) is not None else 1.0
        items.append({'gate': g, 'p_raw': float(p_raw), 'boot_dist': res.get(b_key)})

    items.sort(key=lambda x: x['p_raw'])
    m = len(items)
    running_max = 0.0
    verdicts = {}

    for rank, it in enumerate(items):
        g = it['gate']
        mult = m - rank
        p_holm = min(1.0, max(running_max, mult * it['p_raw']))
        running_max = p_holm

        alpha_adj = ALPHA_ONE_SIDED / mult
        bdist = it['boot_dist']
        if bdist is not None and len(bdist) > 0:
            holm_lb = round(float(np.quantile(bdist, alpha_adj)), 2)
        else:
            holm_lb = None

        h1_val = h1_results[g].get(l_key)
        h2_val = h2_results[g].get(l_key)
        pl = (placebos.get(g) or {}).get(pl_key)
        beats_pl = bool(pl and pl.get('beats_p95') and pl.get('beats_2sd'))

        holds_up = bool(
            h1_val is not None and h1_val > 0.0
            and h2_val is not None and h2_val > 0.0
            and holm_lb is not None and holm_lb > 0.0
            and p_holm < ALPHA_ONE_SIDED
            and beats_pl
        )
        verdicts[g] = {
            'holm_rank': rank + 1,
            'holm_mult': mult,
            'p_one_sided_raw': round(it['p_raw'], 5),
            'p_one_sided_holm': round(p_holm, 5),
            'holm_95_ci_lower': holm_lb,
            'h1_lift': h1_val,
            'h2_lift': h2_val,
            'both_halves_positive': bool(h1_val is not None and h1_val > 0.0 and h2_val is not None and h2_val > 0.0),
            'beats_placebo': beats_pl,
            'holds_up': holds_up,
        }
    return verdicts


def _strip_boot(d):
    return {k: v for k, v in d.items() if k not in ('port_boot_dist', 'cond_boot_dist')}


def evaluate_cohort(cohort_df, pnl_col='dollars_S', include_placebo=True, include_direction_split=True):
    """Evaluate G1, G2, G3 on a cohort dataframe for a given pnl_col."""
    if len(cohort_df) == 0:
        return {'n': 0, 'days': 0}

    slices = {
        'pooled': cohort_df,
        'H1': cohort_df[(cohort_df['session_date'] >= H1_START) & (cohort_df['session_date'] <= H1_END)],
        'H2': cohort_df[(cohort_df['session_date'] >= H2_START) & (cohort_df['session_date'] <= H2_END)],
    }

    slice_boot = {}
    slice_pub = {}
    for s_name, sdf in slices.items():
        s_b = {}
        s_p = {}
        for g_i, g in enumerate(GATE_NAMES):
            res = day_block_skip_bootstrap(sdf, pnl_col, f'{g}_take', seed=SEED + g_i)
            s_b[g] = res
            s_p[g] = _strip_boot(res)
            if s_name == 'pooled':
                s_p[g]['top5_day_share'] = top_k_day_share(sdf, pnl_col, f'{g}_take')
        slice_boot[s_name] = s_b
        slice_pub[s_name] = {'n': int(len(sdf)), 'days': int(sdf['session_date'].nunique()), 'gates': s_p}

    placebos = {}
    if include_placebo:
        for g_i, g in enumerate(GATE_NAMES):
            placebos[g] = run_dayblock_family_placebo(cohort_df, pnl_col, f'{g}_take', seed=SEED + 100 + g_i)

    holm_port = apply_holm_m3(slice_boot['pooled'], slice_boot['H1'], slice_boot['H2'], placebos, metric='port')
    holm_cond = apply_holm_m3(slice_boot['pooled'], slice_boot['H1'], slice_boot['H2'], placebos, metric='cond')

    dir_split = {}
    if include_direction_split:
        for d_name in ('LONG', 'SHORT'):
            sub = cohort_df[cohort_df['direction'] == d_name]
            dir_split[d_name] = evaluate_cohort(
                sub, pnl_col=pnl_col, include_placebo=include_placebo, include_direction_split=False,
            )

    out = {
        'n': int(len(cohort_df)),
        'days': int(cohort_df['session_date'].nunique()),
        'slices': slice_pub,
        'placebo_cv007': placebos,
        'holm_m3_portfolio_lift': holm_port,
        'holm_m3_cond_lift': holm_cond,
    }
    if include_direction_split:
        out['by_direction'] = dir_split
    return out


def run_analysis(sim_path, fires_path, minutes_path, head3_path, out_json_path, out_md_path, require_look=True):
    """Run full J22 analysis. Logs EXPLORE look BEFORE reading outcome columns."""
    look_id = log_explore_look() if require_look else None
    print(f'EXPLORE look logged: id={look_id}', flush=True)

    # Load outcome-blind fire metadata first to build causal context
    fires_cols = [
        'id', 'trade_date', 'session_date', 'fired_at', 'create_lag_min',
        'setup_type', 'is_cluster_primary', 'pass_real', 'kind', 'direction',
        'entry_zone_low', 'entry_zone_high', 'price_at_detection', 'session',
    ]
    fires_df = pd.read_parquet(fires_path, columns=fires_cols)
    assert_no_sealed(fires_df['session_date'], label='fires.parquet')

    # Load clean simulable outcomes ONLY AFTER look_id is logged
    loaded = LB.load_clean_sim_data(sim_path, fires_path=fires_path)
    sdf = loaded['simulable_df'].copy()
    blind_df = loaded['blind_df'].copy()
    assert_no_sealed(sdf['session_date'], label='fire_sim_outcomes')

    mm = sdf[
        (sdf['kind'] == 'MARKET_MECHANICS')
        & (sdf['session_date'].astype(str) >= DATE_START)
        & (sdf['session_date'].astype(str) <= DATE_END)
    ].copy()
    assert_no_sealed(mm['session_date'], label='mm_slice')

    mm = mm.merge(
        fires_df[['id', 'entry_zone_low', 'entry_zone_high', 'price_at_detection']],
        on='id', how='left',
    )
    mm = mm.sort_values(['session_date', 'fired_at', 'id']).reset_index(drop=True)

    # Build outcome-blind input frame for causal context calculation
    mm_blind_in = mm[[c for c in mm.columns if c not in LC.FORBIDDEN_OUTCOME_COLS]].copy()

    mn = pd.read_parquet(minutes_path)
    mn['date'] = mn['date'].astype(str)
    mn = mn[(mn['date'] >= POST_SEAL_MIN) & (mn['date'] <= DATE_END)].copy()
    assert_no_sealed(mn['date'], label='NQ_minutes')

    lp_df, dvl_df, acd_df = LC.load_db_tables(min_date=POST_SEAL_MIN)
    h3_df = pd.read_parquet(head3_path) if (head3_path and os.path.exists(head3_path)) else None
    if h3_df is not None and len(h3_df) > 0:
        h3_df = h3_df[h3_df['date'].astype(str) >= POST_SEAL_MIN].copy()

    ctx_df = compute_context_features(mm_blind_in, mn, lp_df, dvl_df, acd_df, h3_df)
    full = mm.merge(ctx_df, on='id', how='inner')
    assert len(full) == len(mm), f'Context merge lost rows: {len(full)} vs {len(mm)}'

    demoted_types, excluded_prefixes = load_sim1_exclusions()
    full['is_poc'] = full['mm_family'].astype(str) == 'POC_ROTATION_JOIN'
    full['is_demoted_stepdown'] = full['setup_type'].astype(str).isin(demoted_types)
    full['is_sim1_excluded_prefix'] = full['setup_type'].astype(str).apply(
        lambda s: any(s.startswith(p) for p in excluded_prefixes)
    )
    full['is_sim1_active_headline'] = (
        ~full['is_poc'] & ~full['is_demoted_stepdown'] & ~full['is_sim1_excluded_prefix']
    )

    has_live_band = 'dollars_L' in full.columns
    bands_to_run = ['dollars_S', 'dollars_R'] + (['dollars_L'] if has_live_band else [])

    results = {}
    for ses in ('RTH', 'GLOBEX'):
        ses_df = full[full['session'] == ses].copy()
        cohorts = {
            'headline_sim1_active': ses_df[ses_df['is_sim1_active_headline']].copy(),
            'demoted_stepdown_ex_poc': ses_df[~ses_df['is_poc'] & ses_df['is_demoted_stepdown']].copy(),
            'excluded_bracket_breakout': ses_df[~ses_df['is_poc'] & ses_df['is_sim1_excluded_prefix']].copy(),
            'non_sim1_combined_ex_poc': ses_df[~ses_df['is_poc'] & (ses_df['is_demoted_stepdown'] | ses_df['is_sim1_excluded_prefix'])].copy(),
            'poc_rotation_join_approximate': ses_df[ses_df['is_poc']].copy(),
        }
        ses_out = {}
        for c_name, cdf in cohorts.items():
            if len(cdf) == 0:
                ses_out[c_name] = {'n': 0, 'days': 0}
                continue
            band_out = {}
            for b_col in bands_to_run:
                band_out[b_col] = evaluate_cohort(
                    cdf, pnl_col=b_col, include_placebo=True, include_direction_split=True,
                )
            ses_out[c_name] = {
                'n': int(len(cdf)),
                'days': int(cdf['session_date'].nunique()),
                'setup_types': cdf['setup_type'].value_counts().to_dict(),
                'bands': band_out,
            }
        results[ses] = ses_out

    blind_mm = blind_df[
        (blind_df['kind'] == 'MARKET_MECHANICS')
        & (blind_df['session_date'].astype(str) >= DATE_START)
        & (blind_df['session_date'].astype(str) <= DATE_END)
    ]

    # Descriptive summary of untouched behind vs against (STRESS band) for context feature (c)
    behind_diag = {}
    for ses in ('RTH', 'GLOBEX'):
        sub = full[(full['session'] == ses) & full['is_sim1_active_headline']]
        if len(sub) == 0:
            continue
        beh_t = sub[sub['untouched_behind']]
        beh_f = sub[~sub['untouched_behind']]
        agn_t = sub[sub['untouched_against']]
        agn_f = sub[~sub['untouched_against']]
        behind_diag[ses] = {
            'n_headline': int(len(sub)),
            'untouched_behind_yes': {'n': int(len(beh_t)), 'mean_S': round(float(beh_t['dollars_S'].mean()), 2) if len(beh_t) else None},
            'untouched_behind_no': {'n': int(len(beh_f)), 'mean_S': round(float(beh_f['dollars_S'].mean()), 2) if len(beh_f) else None},
            'untouched_against_yes': {'n': int(len(agn_t)), 'mean_S': round(float(agn_t['dollars_S'].mean()), 2) if len(agn_t) else None},
            'untouched_against_no': {'n': int(len(agn_f)), 'mean_S': round(float(agn_f['dollars_S'].mean()), 2) if len(agn_f) else None},
        }

    # Check which headline gates hold up on primary STRESS band
    holding_up = {}
    for ses in ('RTH', 'GLOBEX'):
        hl = results[ses].get('headline_sim1_active', {})
        b_s = (hl.get('bands') or {}).get('dollars_S', {})
        hv = b_s.get('holm_m3_portfolio_lift', {})
        holding_up[ses] = [g for g in GATE_NAMES if (hv.get(g) or {}).get('holds_up')]

    payload = {
        'generatedAt': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
        'look': {'id': look_id, 'family': LOOK_FAMILY, 'kind': 'EXPLORE', 'tests': 3},
        'window': {'start': DATE_START, 'end': DATE_END, 'H1': [H1_START, H1_END], 'H2': [H2_START, H2_END]},
        'has_live_band_L': has_live_band,
        'primary_band': 'dollars_S',
        'reference_band': 'dollars_R',
        'population_counts': {
            'total_mm_clean_simulable': int(len(full)),
            'blind_masked_mm_excluded': int(len(blind_mm)),
            'rth_total': int((full['session'] == 'RTH').sum()),
            'globex_total': int((full['session'] == 'GLOBEX').sum()),
            'demoted_stepdown_count': len(demoted_types),
            'excluded_prefixes': list(excluded_prefixes),
            'range_scale_sources': full['range_scale_source'].value_counts().to_dict(),
            'min_n_closed_4h': int(full['n_closed_4h'].min()) if len(full) else 0,
            'min_n_major_levels': int(full['n_major_levels'].min()) if len(full) else 0,
        },
        'holding_up_headline_stress': holding_up,
        'untouched_side_diag_headline_stress': behind_diag,
        'sessions': results,
    }

    if out_json_path:
        os.makedirs(os.path.dirname(os.path.abspath(out_json_path)), exist_ok=True)
        store.atomic_write(out_json_path, lambda t: json.dump(payload, open(t, 'w'), indent=2))
    md_text = format_markdown_report(payload)
    if out_md_path:
        os.makedirs(os.path.dirname(os.path.abspath(out_md_path)), exist_ok=True)
        store.atomic_write(out_md_path, lambda t: open(t, 'w').write(md_text))
    return payload, md_text


def _fmt_ci(ci):
    return f"[{ci[0]:+.2f}, {ci[1]:+.2f}]" if ci else '-'


def _fmt_gate_table(cohort_band, title):
    if not cohort_band or cohort_band.get('n', 0) == 0:
        return f'#### {title}\n\n_n=0_\n'
    sl = cohort_band['slices']
    pl = cohort_band.get('placebo_cv007') or {}
    hv_p = cohort_band.get('holm_m3_portfolio_lift') or {}
    hv_c = cohort_band.get('holm_m3_cond_lift') or {}

    lines = [
        f'#### {title} (n={cohort_band["n"]}, days={cohort_band["days"]})',
        '',
        '| Gate | All (n, d, $/fire) | Taken (n, d, $/fire) | Skipped (n, d, $/fire) | Paired Port Lift [80% CI] [95% CI] | Cond (Taken-All) [95% CI] | H1 / H2 Port Lift | H1 / H2 Cond Lift | Holm p (Port/Cond) | Holm 95% LB (Port/Cond) | Placebo Mean+/-SD (p95, emp p) | Top-5 Share (Taken / Delta) | Holds Up? |',
        '|---|---|---|---|---|---|---|---|---|---|---|---|---|',
    ]
    for g in GATE_NAMES:
        gp = sl['pooled']['gates'][g]
        gh1 = sl['H1']['gates'][g]
        gh2 = sl['H2']['gates'][g]
        vp = hv_p.get(g) or {}
        vc = hv_c.get(g) or {}
        plg = (pl.get(g) or {}).get('portfolio_lift') or {}
        t5 = gp.get('top5_day_share') or {}

        all_s = f"{gp['n_all']} ({gp['days_all']}d): {gp['mean_all']:+.2f}"
        tak_s = f"{gp['n_taken']} ({gp['days_taken']}d): {gp['mean_taken']:+.2f}" if gp['mean_taken'] is not None else f"{gp['n_taken']}: -"
        skp_s = f"{gp['n_skipped']} ({gp['days_skipped']}d): {gp['mean_skipped']:+.2f}" if gp['mean_skipped'] is not None else f"{gp['n_skipped']}: -"
        plift_s = f"{gp['portfolio_lift']:+.2f} {_fmt_ci(gp['port_ci80'])} {_fmt_ci(gp['port_ci95'])}"
        clift_s = f"{gp['cond_lift']:+.2f} {_fmt_ci(gp['cond_ci95'])}" if gp['cond_lift'] is not None else '-'
        h12_p = f"{gh1['portfolio_lift']:+.2f} / {gh2['portfolio_lift']:+.2f}" if (gh1['portfolio_lift'] is not None and gh2['portfolio_lift'] is not None) else '-'
        h12_c = f"{gh1['cond_lift']:+.2f} / {gh2['cond_lift']:+.2f}" if (gh1['cond_lift'] is not None and gh2['cond_lift'] is not None) else '-'
        hp_s = f"{vp.get('p_one_sided_holm')} / {vc.get('p_one_sided_holm')}"
        hlb_s = f"{vp.get('holm_95_ci_lower')} / {vc.get('holm_95_ci_lower')}"
        pl_s = f"{plg.get('placebo_mean', 0):+.2f}+/-{plg.get('placebo_sd', 0):.2f} (p95={plg.get('placebo_p95', 0):+.2f}, p={plg.get('empirical_p', 1):.3f})" if plg else '-'
        t5_t = f"{t5['top5_share_taken_total']*100:.1f}%" if t5.get('top5_share_taken_total') is not None else 'n/a'
        t5_d = f"{t5['top5_share_delta']*100:.1f}%" if t5.get('top5_share_delta') is not None else 'n/a'
        hu = 'YES' if vp.get('holds_up') else 'NO'
        lines.append(f"| {g} | {all_s} | {tak_s} | {skp_s} | {plift_s} | {clift_s} | {h12_p} | {h12_c} | {hp_s} | {hlb_s} | {pl_s} | {t5_t} / {t5_d} | {hu} |")
    lines.append('')
    return '\n'.join(lines)


def format_markdown_report(payload):
    lines = [
        '# J22: Higher-Timeframe Context Alignment Gates for MARKET_MECHANICS',
        '',
        f"- **Look ID:** `{payload['look']['id']}` (`{payload['look']['family']}`, `EXPLORE`, `tests=3`)",
        f"- **Window:** `{payload['window']['start']}..{payload['window']['end']}` (`H1={payload['window']['H1']}`, `H2={payload['window']['H2']}`; sealed `2025-05-17..2026-06-14` unread)",
        f"- **Population:** `{payload['population_counts']['total_mm_clean_simulable']}` clean simulable MM fires (`RTH={payload['population_counts']['rth_total']}`, `GLOBEX={payload['population_counts']['globex_total']}`; `{payload['population_counts']['blind_masked_mm_excluded']}` blind `SIM_FORWARD_TEST` excluded)",
        f"- **Live band (`dollars_L`) present:** `{payload['has_live_band_L']}` (primary = `dollars_S` STRESS ~90s, reference = `dollars_R` REALISTIC)",
        f"- **Holding up on Headline STRESS:** `{payload['holding_up_headline_stress']}`",
        '',
    ]
    for ses in ('RTH', 'GLOBEX'):
        lines.append(f'## {ses}')
        lines.append('')
        ses_data = payload['sessions'][ses]
        for c_name, c_label in (
            ('headline_sim1_active', 'Headline (Sim1-Active, ex-POC)'),
            ('non_sim1_combined_ex_poc', 'Demoted / Sim1-Excluded (ex-POC)'),
            ('poc_rotation_join_approximate', 'POC_ROTATION_JOIN (APPROXIMATE)'),
        ):
            cd = ses_data.get(c_name) or {}
            if cd.get('n', 0) == 0:
                lines.append(f'### {c_label}: n=0\n')
                continue
            lines.append(f'### {c_label} (n={cd["n"]}, days={cd["days"]})')
            lines.append('')
            for b_col in ('dollars_S', 'dollars_R'):
                bd = (cd.get('bands') or {}).get(b_col)
                if not bd:
                    continue
                lines.append(_fmt_gate_table(bd, f'{b_col} (All Directions)'))
                if c_name == 'headline_sim1_active' and b_col == 'dollars_S':
                    for d_name in ('LONG', 'SHORT'):
                        lines.append(_fmt_gate_table((bd.get('by_direction') or {}).get(d_name), f'{b_col} ({d_name} only)'))
    return '\n'.join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sim', default=os.path.join(DATA_ROOT, 'scratch', 'fire_sim', 'fire_sim_outcomes.parquet'))
    ap.add_argument('--fires', default=os.path.join(DATA_ROOT, 'scratch', 'fire_sim', 'fires.parquet'))
    ap.add_argument('--minutes', default=os.path.join(DATA_ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'))
    ap.add_argument('--head3', default=os.path.join(DATA_ROOT, 'scratch', 'msm', 'head3', 'features_head3_rth.parquet'))
    ap.add_argument('--out-json', default=os.path.join(DATA_ROOT, 'scratch', 'fire_sim', 'j22_context_alignment.json'))
    ap.add_argument('--out-md', default=os.path.join(DATA_ROOT, 'scratch', 'fire_sim', 'j22_context_alignment.md'))
    ap.add_argument('--no-log-look', action='store_true')
    args = ap.parse_args()

    payload, _ = run_analysis(
        sim_path=args.sim,
        fires_path=args.fires,
        minutes_path=args.minutes,
        head3_path=args.head3,
        out_json_path=args.out_json,
        out_md_path=args.out_md,
        require_look=not args.no_log_look,
    )
    print(f"Wrote {args.out_json} and {args.out_md}; look_id={payload['look']['id']}, holding_up={payload['holding_up_headline_stress']}")


if __name__ == '__main__':
    main()
