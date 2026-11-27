#!/usr/bin/env python3
"""J140: Nightly log-only forward tracker for the overnight order-flow profit lock.

Prereg: docs/PROFIT_CAPTURE_PREREG_20261127.md (J138 best cell, register row 207).
Rule (frozen):
  - Immediate trail (mode='TRAIL_LOCK', delay_s=0)
  - Trigger = open profit >= 1.5 x planned risk (risk floor 10 pt)
  - Lock = 75% of peak open profit
  - Floor-preserving ratchet (cv-035)
  - Causal 1-min checkpoints (cv-118)
  - cv-030 gap fills

Reuses scripts/fire_sim/profit_capture.py simulate_timed_profit_lock (hr-022, no copy)
on stored tick sessions (scripts/msm/store.py). Read-only DB SELECTs only; writes only
scratch/onoff_journal/ovn_lock_forward.json (atomic write, merging only its own keys).
"""
import argparse
import datetime as dt
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MAIN_ROOT = '/home/mmoniz/trading-journal'

for _p in (HERE, os.path.join(ROOT, 'scripts', 'msm'), os.path.join(ROOT, 'scripts')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import store  # noqa: E402
if not os.path.exists(store.TICKS):
    _main_ticks = os.path.join(MAIN_ROOT, 'scratch', 'msm', 'ticks')
    if os.path.exists(_main_ticks):
        store.TICKS = _main_ticks

import fills as FILLS  # noqa: E402
import profit_capture as PC  # noqa: E402

FORWARD_START = '2026-11-28'
SEALED_START = '2025-05-17'
SEALED_END = '2026-06-14'

TRIGGER_R = 1.5
RISK_FLOOR_PTS = float(PC.MIN_RISK_PTS)  # 10.0 pt
LOCK_FRAC = 0.75
INTERIM_TARGET = 10
FINAL_TARGET = 20

DEFAULT_OUT = os.path.join(ROOT, 'scratch', 'onoff_journal', 'ovn_lock_forward.json')

OWN_KEYS = (
    'schema_version',
    'rule',
    'forward_start',
    'n_fires',
    'n_triggered',
    'cum_delta_dollars',
    'interim_target',
    'final_target',
    'interim_read_ready',
    'final_read_ready',
    'updated_at',
    'trades',
)


def _to_et_datetime(val):
    """Parse ISO string or datetime into timezone-aware America/New_York datetime."""
    if val is None:
        return None
    if isinstance(val, dt.datetime):
        d = val
    else:
        d = dt.datetime.fromisoformat(str(val).replace('Z', '+00:00'))
    if d.tzinfo is None:
        return d.replace(tzinfo=store.ET)
    return d.astimezone(store.ET)


def _dt_to_session_sec(d_et, session_date):
    """Convert an ET datetime to seconds since session_date's 18:00 ET open."""
    t_us = int(d_et.timestamp() * 1_000_000)
    return (t_us - store.session_open_utc_us(session_date)) / 1e6


def _session_sec_to_iso(sec_val, session_date):
    """Convert seconds since session_date's 18:00 ET open to ET ISO timestamp string."""
    if sec_val is None or not np.isfinite(float(sec_val)):
        return None
    t_us = store.session_open_utc_us(session_date) + int(round(float(sec_val) * 1e6))
    return dt.datetime.fromtimestamp(t_us / 1e6, tz=store.ET).isoformat(timespec='seconds')


def _assert_not_sealed(trade_date):
    d = str(trade_date)[:10]
    if SEALED_START <= d <= SEALED_END:
        raise ValueError(f'SEALED WINDOW VIOLATION: {d} is inside {SEALED_START}..{SEALED_END}')


def _is_eligible_row(row, forward_start=FORWARD_START):
    """Return True if row is a forward-eligible OVERNIGHT_ORDERFLOW_* cluster-primary row."""
    st = str(row.get('setup_type') or '')
    if not st.startswith('OVERNIGHT_ORDERFLOW_'):
        return False
    if str(row.get('origin_status') or '') not in ('ACTIVE', 'SHADOW'):
        return False
    if row.get('is_cluster_primary') is False:
        return False
    fired_dt = _to_et_datetime(row.get('fired_at'))
    if fired_dt is None:
        return False
    fwd_dt = dt.datetime.fromisoformat(forward_start).replace(tzinfo=store.ET)
    if fired_dt < fwd_dt:
        return False
    exit_val = row.get('resolved_at') or row.get('expires_at')
    if exit_val is None:
        return False
    return True


def evaluate_ovn_lock_trade(row, tick_df, band=None):
    """Evaluate a single OVERNIGHT_ORDERFLOW_* trade on its session ticks using simulate_timed_profit_lock.

    Returns a dict with per-trade telemetry, or None if ticks are missing or entry does not fill.
    """
    if tick_df is None or len(tick_df) == 0:
        return None

    trade_date = str(row['trade_date'])[:10]
    _assert_not_sealed(trade_date)

    st = str(row['setup_type'])
    side = 1 if 'LONG' in st.upper() else -1

    fired_dt = _to_et_datetime(row['fired_at'])
    live_locked = str(row.get('resolution_method') or '').upper() == 'PROFIT_LOCK'
    # R3 (J145 Finding 3): for PROFIT_LOCK-managed rows, never compare lock against early resolved_at;
    # simulate the hold baseline up to expires_at (14:30 ET) and mark live_locked=True.
    exit_dt = _to_et_datetime(
        (row.get('expires_at') or row.get('resolved_at')) if live_locked
        else (row.get('resolved_at') or row.get('expires_at'))
    )
    if fired_dt is None or exit_dt is None:
        return None

    t_dec = _dt_to_session_sec(fired_dt, trade_date)
    t_close = _dt_to_session_sec(exit_dt, trade_date)
    if t_close <= t_dec:
        return None

    entry_price = float(row['entry_price'])
    stop_level = float(row['stop_level'])
    risk_pts = max(abs(entry_price - stop_level), RISK_FLOOR_PTS)
    trigger_pts = TRIGGER_R * risk_pts

    if band is None:
        band = FILLS.live_band(0.0)

    sec = np.asarray(tick_df['sec'].values, dtype=float)
    px = np.asarray(tick_df['price'].values, dtype=float)

    base_res = PC.simulate_timed_profit_lock(
        sec, px, t_dec, t_close, side, -1e9, 1e9, stop_level, band,
        rth=False, mode='BASELINE',
    )
    lock_res = PC.simulate_timed_profit_lock(
        sec, px, t_dec, t_close, side, -1e9, 1e9, stop_level, band,
        rth=False, trigger_pts=trigger_pts, lock_frac=LOCK_FRAC, mode='TRAIL_LOCK',
    )

    if not lock_res.get('filled') or not base_res.get('filled'):
        return None

    triggered = bool(lock_res.get('triggered', False))
    lock_dollars = round(float(lock_res['dollars']), 2)
    sim_hold_dollars = round(float(base_res['dollars']), 2)
    delta_dollars = round(lock_dollars - sim_hold_dollars, 2) if triggered else 0.0

    peak_pts = round(float(lock_res.get('peak_fav_pts', lock_res.get('mfe_pts', 0.0))), 2)
    peak_dollars = round(peak_pts * FILLS.DOLLARS_PER_POINT, 2)

    t_trig_sec = lock_res.get('t_trigger')
    trigger_time = _session_sec_to_iso(t_trig_sec, trade_date) if triggered else None
    would_be_exit_time = _session_sec_to_iso(lock_res.get('t_exit'), trade_date)

    actual_hold = None if live_locked else row.get('actual_hold_dollars')
    actual_hold_dollars = round(float(actual_hold), 2) if actual_hold is not None else None

    return {
        'setup_id': int(row['setup_id']),
        'trade_date': trade_date,
        'setup_type': st,
        'origin_status': str(row['origin_status']),
        'side': side,
        'entry_price': round(entry_price, 2),
        'entry_source': str(row.get('entry_source') or 'ROW_ENTRY'),
        'stop_level': round(stop_level, 2),
        'risk_pts': round(risk_pts, 2),
        'trigger_pts': round(trigger_pts, 2),
        'fired_at': fired_dt.isoformat(timespec='seconds'),
        'exit_time': exit_dt.isoformat(timespec='seconds'),
        'live_locked': live_locked,
        'triggered': triggered,
        'trigger_time': trigger_time,
        'peak_pts': peak_pts,
        'peak_dollars': peak_dollars,
        'would_be_exit_time': would_be_exit_time,
        'would_be_exit_price': round(float(lock_res['exit']), 2),
        'would_be_outcome': str(lock_res['outcome']),
        'lock_dollars': lock_dollars,
        'sim_hold_dollars': sim_hold_dollars,
        'actual_hold_dollars': actual_hold_dollars,
        'delta_dollars': delta_dollars,
    }


def _atomic_merge_write(out_path, new_payload):
    """Atomically write out_path, merging only OWN_KEYS if a JSON dict already exists (cv-130)."""
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    payload = {}
    if os.path.exists(out_path):
        try:
            with open(out_path, 'r') as f:
                existing = json.load(f)
            if isinstance(existing, dict):
                payload = existing
        except Exception:
            payload = {}
    for k in OWN_KEYS:
        payload[k] = new_payload[k]

    def _writer(tmp_path):
        with open(tmp_path, 'w') as f:
            json.dump(payload, f, indent=2)

    store.atomic_write(out_path, _writer)


def run_forward(rows, tick_loader=None, forward_start=FORWARD_START, out_path=DEFAULT_OUT, band=None):
    """Evaluate all eligible forward OVERNIGHT_ORDERFLOW_* rows and write summary JSON."""
    if tick_loader is None:
        tick_loader = lambda d: store.load_session(d, 'NQ')

    eligible = [r for r in rows if _is_eligible_row(r, forward_start=forward_start)]
    eligible.sort(key=lambda r: (str(r.get('fired_at') or ''), int(r.get('setup_id') or 0)))

    tick_cache = {}
    trades = []
    for r in eligible:
        td = str(r['trade_date'])[:10]
        _assert_not_sealed(td)
        if td not in tick_cache:
            tick_cache[td] = tick_loader(td)
        res = evaluate_ovn_lock_trade(r, tick_cache[td], band=band)
        if res is not None:
            trades.append(res)

    n_fires = len(trades)
    n_triggered = sum(1 for t in trades if t['triggered'])
    cum_delta = round(sum(t['delta_dollars'] for t in trades), 2)

    payload = {
        'schema_version': 1,
        'rule': {
            'name': 'OVN_IMMEDIATE_TRAIL_LOCK',
            'prereg': 'docs/PROFIT_CAPTURE_PREREG_20261127.md',
            'register_row': 207,
            'mode': 'TRAIL_LOCK',
            'trigger_r': TRIGGER_R,
            'risk_floor_pts': RISK_FLOOR_PTS,
            'lock_frac': LOCK_FRAC,
            'checkpoint_s': 60,
            'forward_start': forward_start,
        },
        'forward_start': forward_start,
        'n_fires': n_fires,
        'n_triggered': n_triggered,
        'cum_delta_dollars': cum_delta,
        'interim_target': INTERIM_TARGET,
        'final_target': FINAL_TARGET,
        'interim_read_ready': bool(n_triggered >= INTERIM_TARGET),
        'final_read_ready': bool(n_triggered >= FINAL_TARGET),
        'updated_at': dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'),
        'trades': trades,
    }

    if out_path is not None:
        _atomic_merge_write(out_path, payload)
    return payload


def fetch_ovn_forward_rows(conn, forward_start=FORWARD_START):
    """Read-only SELECT of resolved/expired OVERNIGHT_ORDERFLOW_* rows from active_setups."""
    cur = conn.cursor()
    cur.execute(
        """
        SELECT id, trade_date::text, setup_type, origin_status, status,
               fired_at, expires_at, resolved_at, resolution_method,
               entry_zone_low::float, entry_zone_high::float,
               price_at_detection::float, stop_level::float,
               is_cluster_primary,
               broker_pnl::float, actual_pnl::float
        FROM active_setups
        WHERE setup_type LIKE 'OVERNIGHT_ORDERFLOW_%%'
          AND origin_status IN ('ACTIVE', 'SHADOW')
          AND COALESCE(is_cluster_primary, TRUE) = TRUE
          AND fired_at >= %s::timestamp
          AND status IN ('RESOLVED', 'EXPIRED')
        ORDER BY fired_at ASC, id ASC
        """,
        (forward_start,),
    )
    cols = [
        'setup_id', 'trade_date', 'setup_type', 'origin_status', 'status',
        'fired_at', 'expires_at', 'resolved_at', 'resolution_method',
        'entry_zone_low', 'entry_zone_high',
        'price_at_detection', 'stop_level',
        'is_cluster_primary', 'broker_pnl', 'actual_pnl',
    ]
    raw_rows = [dict(zip(cols, r)) for r in cur.fetchall()]

    active_ids = [r['setup_id'] for r in raw_rows if r['origin_status'] == 'ACTIVE']
    broker_fills = {}
    if active_ids:
        try:
            cur.execute(
                """
                SELECT DISTINCT ON (setup_id) setup_id, avg_fill_price::float
                FROM order_placements
                WHERE setup_id = ANY(%s)
                  AND purpose = 'ENTRY'
                  AND status = 'FILLED'
                  AND avg_fill_price IS NOT NULL
                ORDER BY setup_id, id DESC
                """,
                (active_ids,),
            )
            broker_fills = {int(sid): float(px) for sid, px in cur.fetchall()}
        except Exception:
            conn.rollback()
            broker_fills = {}

    out = []
    for r in raw_rows:
        sid = int(r['setup_id'])
        if r['origin_status'] == 'ACTIVE' and sid in broker_fills:
            entry_px = broker_fills[sid]
            entry_src = 'BROKER_FILL'
        else:
            entry_px = r['entry_zone_low'] if r['entry_zone_low'] is not None else r['price_at_detection']
            entry_src = 'ROW_ENTRY'
        if entry_px is None or r['stop_level'] is None:
            continue
        actual_hold = None if str(r.get('resolution_method') or '').upper() == 'PROFIT_LOCK' else (
            r['broker_pnl'] if r['origin_status'] == 'ACTIVE' and r['broker_pnl'] is not None else r['actual_pnl']
        )
        out.append({
            'setup_id': sid,
            'trade_date': r['trade_date'],
            'setup_type': r['setup_type'],
            'origin_status': r['origin_status'],
            'is_cluster_primary': r['is_cluster_primary'],
            'fired_at': r['fired_at'],
            'expires_at': r['expires_at'],
            'resolved_at': r['resolved_at'],
            'resolution_method': r.get('resolution_method'),
            'entry_price': float(entry_px),
            'entry_source': entry_src,
            'stop_level': float(r['stop_level']),
            'actual_hold_dollars': float(actual_hold) if actual_hold is not None else None,
        })
    return out


def main():
    ap = argparse.ArgumentParser(description='Nightly log-only forward tracker for OVN profit lock (J140).')
    ap.add_argument('--from-date', default=FORWARD_START)
    ap.add_argument('--out', default=DEFAULT_OUT)
    args = ap.parse_args()

    from ml_meta_labeling.db import get_connection
    conn = get_connection()
    try:
        rows = fetch_ovn_forward_rows(conn, forward_start=args.from_date)
    finally:
        conn.close()

    payload = run_forward(rows, forward_start=args.from_date, out_path=args.out)
    print(
        f"ovn_lock_forward: fires={payload['n_fires']} triggered={payload['n_triggered']}/{payload['final_target']} "
        f"cum_delta=${payload['cum_delta_dollars']:+.2f} interim_ready={payload['interim_read_ready']} "
        f"final_ready={payload['final_read_ready']} out={args.out}"
    )


if __name__ == '__main__':
    main()
