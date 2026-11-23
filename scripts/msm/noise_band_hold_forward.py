"""Frozen forward shadow tracker for register row 139 (T2 of docs/MM4_AND_FOLLOWUPS_2026_PREREG_20261123.md).

Look-279 open-noise-band breakout confined to 09:30-11:00 ET, one per day,
MARKET entry (-1e9, 1e9) at the LIVE band using frozen acd lag
(scripts/lib/data/live_lag_frozen_20261122.json), hold to 15:55 ET, stop 1.5 x ATR15.

Reuses scripts/msm/run_mm4_followups_2026.py (hr-022) and writes:
  - outcomes parquet: scratch/fire_sim/noise_band_hold_forward.parquet
  - COUNTS ONLY (zero P&L/means/CIs/Z): scratch/fire_sim/forward_variants_counts.json under 'noise_band_hold'

Usage:
  scripts/msm/guard.sh 1500 /home/mmoniz/trading-journal/scratch/.venv/bin/python -W ignore scripts/msm/noise_band_hold_forward.py
"""
import argparse
import datetime
import json
import math
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MAIN_ROOT = '/home/mmoniz/trading-journal'
DATA_ROOT = ROOT if os.path.exists(os.path.join(ROOT, 'scratch', 'msm', 'minutes')) else MAIN_ROOT

if HERE not in sys.path:
    sys.path.insert(0, HERE)

import store
if not os.path.exists(store.TICKS) and os.path.exists(os.path.join(DATA_ROOT, 'scratch', 'msm', 'ticks')):
    store.TICKS = os.path.join(DATA_ROOT, 'scratch', 'msm', 'ticks')

import fills
import mm_candidates as MM
import run_mm4_followups_2026 as MM4

FORWARD_START = '2026-11-24'
SEED_START = '2026-06-15'  # Strictly after sealed window (2025-05-17..2026-06-14)
CAP_DATE = '2027-01-04'
TARGET_FIRES = 60
LOOK1_N = 20
LOOK2_N = 40
# J25 futility thresholds (CP_obs < 0.10, one-sided z_final = 1.960):
# t1 = 1/3 -> Z_1 < 0.527 ; t2 = 2/3 -> Z_2 < 0.996
Z_FUTILITY_LOOK1 = 0.527
Z_FUTILITY_LOOK2 = 0.996


def load_frozen_acd_delay(lag_path=None):
    """Load frozen acd p50 delay (s) from scripts/lib/data/live_lag_frozen_20261122.json."""
    if lag_path is None:
        lag_path = os.path.join(ROOT, 'scripts', 'lib', 'data', 'live_lag_frozen_20261122.json')
    with open(lag_path) as f:
        d = json.load(f)
    return float(d['by_source']['acd']['p50'])


def _compute_z_boot(df_slice, col='pnl_live'):
    """Compute Z_k = mean_k / SE_k from 1-day day-block bootstrap (B=10000, seed=20261123)."""
    res = MM4.day_block_boot(df_slice, col, n_boot=MM4.N_BOOT, seed=MM4.SEED)
    boot = res.get('boot')
    mean_val = float(df_slice[col].mean()) if len(df_slice) else 0.0
    if boot is None:
        return -math.inf if mean_val <= 0.0 else math.inf
    se = float(np.std(boot, ddof=1))
    if se <= 0.0:
        return -math.inf if mean_val <= 0.0 else math.inf
    return mean_val / se


def evaluate_futility_status(df):
    """Evaluate J25 interim futility status (categorical only, never returns P&L or Z)."""
    n = len(df)
    if n < LOOK1_N:
        return 'PENDING'
    df_sorted = df.sort_values('date').reset_index(drop=True)
    z1 = _compute_z_boot(df_sorted.iloc[:LOOK1_N])
    if z1 < Z_FUTILITY_LOOK1:
        return 'STOPPED FOR FUTILITY at look 1'
    if n >= LOOK2_N:
        z2 = _compute_z_boot(df_sorted.iloc[:LOOK2_N])
        if z2 < Z_FUTILITY_LOOK2:
            return 'STOPPED FOR FUTILITY at look 2'
    return 'CONTINUE'


def run_forward(
    minutes_df,
    tick_loader=None,
    forward_start=FORWARD_START,
    lag_path=None,
    parquet_out=None,
    counts_out=None,
    also_counts_out=None,
):
    """Run causal trigger detection & tick simulation for forward_start onward; write parquet + blind counts."""
    if tick_loader is None:
        tick_loader = lambda d: store.load_session(d, 'NQ')

    live_delay_s = load_frozen_acd_delay(lag_path)
    live_band = fills.live_band(live_delay_s)

    if len(minutes_df) > 0:
        df = minutes_df[minutes_df['date'] >= SEED_START].copy()
        MM.assert_no_sealed(df['date'].unique(), label='noise_band_hold_minutes')
        roll_mask = df['date'].map(MM.is_inside_nq_roll_week)
        df = df[~roll_mask].sort_values(['date', 'sec']).reset_index(drop=True)
    else:
        df = minutes_df

    abs_disp_hist = []
    forward_days = 0
    last_date = None
    new_rows = []

    if len(df) > 0:
        for d, g in df.groupby('date', sort=True):
            MM.assert_no_sealed([d], label='noise_band_hold_session')
            arr = MM._session_arrays(g)
            trig, cur_abs_disp = MM4.detect_t2_trigger_for_session(d, arr, abs_disp_hist)
            if cur_abs_disp is not None:
                abs_disp_hist.append(cur_abs_disp)

            if d < forward_start or cur_abs_disp is None:
                continue

            forward_days += 1
            last_date = d
            if trig is None:
                continue

            sess_ticks = tick_loader(d)
            if sess_ticks is None or len(sess_ticks) == 0:
                continue
            t_sec = sess_ticks['sec'].values.astype(float)
            t_px = sess_ticks['price'].values.astype(float)
            row = MM4.simulate_single_trig(d, trig, arr, t_sec, t_px, live_band, has_target=False)
            row['band_pts'] = round(float(trig['band_pts']), 2)
            row['atr15'] = round(float(trig['atr15']), 2)
            row['entry_ref'] = float(trig['entry_ref'])
            row['live_delay_s'] = live_delay_s
            new_rows.append(row)

    # Merge idempotently with any existing parquet (deduplicate by date)
    if parquet_out is not None and os.path.exists(parquet_out):
        existing_df = pd.read_parquet(parquet_out)
    else:
        existing_df = pd.DataFrame()

    new_df = pd.DataFrame(new_rows)
    if len(existing_df) > 0 and len(new_df) > 0:
        combined = pd.concat([existing_df, new_df], ignore_index=True)
        combined = combined.drop_duplicates(subset=['date'], keep='last').sort_values('date').reset_index(drop=True)
    elif len(new_df) > 0:
        combined = new_df.sort_values('date').reset_index(drop=True)
    else:
        combined = existing_df

    if parquet_out is not None:
        os.makedirs(os.path.dirname(os.path.abspath(parquet_out)), exist_ok=True)
        tmp_pq = parquet_out + '.tmp'
        combined.to_parquet(tmp_pq, index=False)
        os.replace(tmp_pq, parquet_out)

    n_fires = int(len(combined))
    futility_status = evaluate_futility_status(combined)
    ready_for_read = bool(n_fires >= TARGET_FIRES or (last_date is not None and last_date >= CAP_DATE))

    counts_entry = {
        'prereg': 'docs/MM4_AND_FOLLOWUPS_2026_PREREG_20261123.md',
        'forward_start': forward_start,
        'cap_date': CAP_DATE,
        'fires': n_fires,
        'target_fires': TARGET_FIRES,
        'days': int(forward_days),
        'last_date': last_date,
        'futility_status': futility_status,
        'look1_n': LOOK1_N,
        'look2_n': LOOK2_N,
        'ready_for_read': ready_for_read,
        'updated_at': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
    }

    for out_path in [p for p in (counts_out, also_counts_out) if p]:
        write_counts_key(out_path, 'noise_band_hold', counts_entry)

    return combined, counts_entry


def write_counts_key(counts_path, key, entry):
    """Atomically update `key` in counts_path without disturbing any other keys."""
    os.makedirs(os.path.dirname(os.path.abspath(counts_path)), exist_ok=True)
    if os.path.exists(counts_path):
        with open(counts_path) as f:
            payload = json.load(f)
        if not isinstance(payload, dict):
            payload = {}
    else:
        payload = {}
    payload[key] = entry
    tmp_p = counts_path + '.tmp'
    with open(tmp_p, 'w') as f:
        json.dump(payload, f, indent=2)
    os.replace(tmp_p, counts_path)


def main():
    ap = argparse.ArgumentParser(description='Forward shadow tracker for T2 open-noise-band breakout held to 15:55 ET.')
    ap.add_argument('--from-date', default=FORWARD_START)
    ap.add_argument('--minutes-path', default=os.path.join(DATA_ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'))
    ap.add_argument('--parquet-out', default=os.path.join(DATA_ROOT, 'scratch', 'fire_sim', 'noise_band_hold_forward.parquet'))
    ap.add_argument('--counts-out', default=os.path.join(ROOT, 'scratch', 'fire_sim', 'forward_variants_counts.json'))
    ap.add_argument('--also-counts-out', default=None)
    args = ap.parse_args()

    minutes_df = pd.read_parquet(args.minutes_path)
    _, counts_entry = run_forward(
        minutes_df,
        forward_start=args.from_date,
        parquet_out=args.parquet_out,
        counts_out=args.counts_out,
        also_counts_out=args.also_counts_out,
    )
    print(
        f"noise_band_hold_forward: fires={counts_entry['fires']}/{counts_entry['target_fires']} "
        f"days={counts_entry['days']} last_date={counts_entry['last_date']} "
        f"futility={counts_entry['futility_status']}"
    )


if __name__ == '__main__':
    main()
