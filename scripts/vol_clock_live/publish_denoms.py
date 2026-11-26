#!/usr/bin/env python3
"""Nightly D(u,d) publisher for the B_K20_M010 volatility-clock shadow watcher.

Runs after the nightly fire_sim step (scripts/msm/nightly.sh), computes the causal
volatility-clock denominator D(u, d) and median hold M(u, d) for the NEXT session
by importing and calling J115's compute_causal_vol_clock_denom_by_day directly from
scripts/fire_sim/sigma_time_engine.py (hr-022), and writes scratch/live/vol_clock_denoms.json.

Read-only on PostgreSQL (price_bars_primary SELECT with both bounds, cv-009); never
reads outcomes for blind forward streams or sealed dates (2025-05-17..2026-06-14).

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/vol_clock_live/publish_denoms.py
"""
import argparse
import datetime as dt
import math
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (HERE, os.path.join(ROOT, 'scripts', 'fire_sim'), os.path.join(ROOT, 'scripts', 'msm')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import common as VC  # noqa: E402
import engine_b_ml as EB  # noqa: E402
import flip_stale_engine as FSE  # noqa: E402
import sigma_time_engine as STE  # noqa: E402
import store  # noqa: E402
import switch_day_replay as SD  # noqa: E402
import tournament as T  # noqa: E402

DEFAULT_OUT = os.path.join(ROOT, 'scratch', 'live', 'vol_clock_denoms.json')
K_THRESH = 2.0
MFE_MAX_R = 0.10


def load_bars_for_denoms(bar_start, bar_end, conn=None):
    """Load 1-min NQ bars with BOTH bounds (cv-009) using read-only SELECT."""
    own_conn = conn is None
    if own_conn:
        conn = VC.db_connect()
    try:
        bars_df = pd.read_sql(
            """
            SELECT ts, open::float AS open, high::float AS high, low::float AS low, close::float AS close
            FROM price_bars_primary
            WHERE symbol = 'NQ'
              AND ts >= %s
              AND ts < %s
            ORDER BY ts
            """,
            conn,
            params=(bar_start, bar_end),
        )
    finally:
        if own_conn:
            conn.close()
    bars_df['ts'] = pd.to_datetime(bars_df['ts'])
    return bars_df


def build_denoms_payload(target_session=None, window_end=None, bars_df=None, fires_df=None, now_et=None):
    """Compute causal D(u, target_session) for all eligible units using J115's sigma_time_engine."""
    now_et = now_et or dt.datetime.now(VC.ET)
    cal = VC.MarketCalendarCache()

    if fires_df is None:
        outcomes_path = SD.resolve_data_path('scratch/fire_sim/fire_sim_outcomes.parquet')
        max_avail = str(pd.read_parquet(outcomes_path, columns=['session_date'])['session_date'].max())
        eff_end = window_end or max_avail
        SD.WINDOW_END = eff_end
        df = EB.prepare_all_fires(window_end=eff_end)
    else:
        df = fires_df.copy()

    EB.assert_no_sealed_dates(df['eff_session_date'], label='publish_denoms eff_session_date')
    EB.assert_no_sealed_dates(df['session_date'], label='publish_denoms session_date')

    # Keep blind forward streams strictly masked (hr-022)
    blind_mask = T.compute_blind_mask(df)
    if bool(blind_mask.any()):
        df = df[~blind_mask].copy()

    if len(df) == 0:
        raise RuntimeError('No clean non-blind fires available to compute vol-clock denominators')

    if 'style_group' not in df.columns:
        df['style_group'] = np.where(
            df['bet_class'].astype(str).isin(['VALUE_FADE', 'GLOBEX_LEVEL']), 'FADE', 'CONT'
        )
    df = df.sort_values(['eff_session_date', 'fired_ts', 'id'], kind='mergesort').reset_index(drop=True)

    last_sd = str(df['eff_session_date'].astype(str).max())
    today_et = now_et.date().isoformat()
    if target_session is None:
        anchor = max(last_sd, today_et) if now_et.hour >= 16 else last_sd
        target_session = cal.next_trading_day(anchor)

    if bars_df is None:
        min_d = str((pd.Timestamp(df['eff_session_date'].astype(str).min()) - pd.Timedelta(days=5)).date())
        # Strict causal upper bound < target_session + 1 day (compute_causal_vol_clock_denom_by_day
        # filters bars strictly < dec_t(target_session, sess) internally).
        end_d = str((pd.Timestamp(target_session) + pd.Timedelta(days=1)).date())
        bars_df = load_bars_for_denoms(min_d, end_d)

    bar_idx = STE.build_vol_clock_bar_index(bars_df)
    # Only session open_us metadata is needed by _extract_filled_trade_meta (avoids loading raw tick files, hr-028).
    tick_cache = FSE.TickSessionCache(loader_fn=lambda d: {'open_us': store.session_open_utc_us(d)})
    denom_map = STE.compute_causal_vol_clock_denom_by_day(df, [target_session], tick_cache, bar_idx)

    units_out = {}
    for (udir, d), rec in sorted(denom_map.items()):
        if str(d) != str(target_session):
            continue
        d_pts = rec.get('d_pts')
        if d_pts is None or not math.isfinite(d_pts) or d_pts <= 0.0:
            continue
        units_out[str(udir)] = {
            'd_pts': round(float(d_pts), 6),
            'm_min': int(rec['m_min']),
            'src': rec.get('src'),
            'n_unit': int(rec.get('n_unit', 0)),
            'unit_floor': int(rec.get('unit_floor', 0)),
            'n_denom_samples': int(rec.get('n_denom_samples', 0)),
        }

    return {
        'sessionDate': str(target_session),
        'generatedAt': now_et.isoformat(timespec='seconds'),
        'lastCompletedSession': last_sd,
        'rule': 'B_K20_M010',
        'kThreshold': K_THRESH,
        'mfeMaxR': MFE_MAX_R,
        'windowDays': int(STE.SIGMA_WINDOW_DAYS),
        'unitCount': len(units_out),
        'units': units_out,
    }


def main():
    ap = argparse.ArgumentParser(description='Publish causal nightly D(u,d) for vol_clock_live watcher.')
    ap.add_argument('--target', default=None, help='Target next session YYYY-MM-DD (default: next NYSE trading day)')
    ap.add_argument('--window-end', default=None, help='Optional fire_sim window upper bound YYYY-MM-DD')
    ap.add_argument('--out', default=DEFAULT_OUT, help='Output JSON path (default: scratch/live/vol_clock_denoms.json)')
    ap.add_argument('--dry-run', action='store_true', help='Compute and print summary without writing file')
    args = ap.parse_args()

    payload = build_denoms_payload(target_session=args.target, window_end=args.window_end)
    if args.dry_run:
        print(f"vol_clock_denoms DRY-RUN: sessionDate={payload['sessionDate']} lastCompleted={payload['lastCompletedSession']} units={payload['unitCount']}")
        return
    VC.atomic_write_json(args.out, payload, indent=2)
    print(f"vol_clock_denoms: sessionDate={payload['sessionDate']} lastCompleted={payload['lastCompletedSession']} units={payload['unitCount']} -> {args.out}")


if __name__ == '__main__':
    main()
