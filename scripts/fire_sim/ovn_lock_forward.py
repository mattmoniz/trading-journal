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
LOCK_FRAC_ALT = 0.50  # logged alongside (J150: f=0.50 matched or beat f=0.75 on recent data; live uses 0.75)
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
    'cum_delta_f050_dollars',
    'context_schema',
    'by_vix1d_vix_tercile',
    'by_va_ib_regime',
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

    lock50_res = PC.simulate_timed_profit_lock(
        sec, px, t_dec, t_close, side, -1e9, 1e9, stop_level, band,
        rth=False, trigger_pts=trigger_pts, lock_frac=LOCK_FRAC_ALT, mode='TRAIL_LOCK',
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
        'lock_f050_dollars': round(float(lock50_res['dollars']), 2) if lock50_res.get('filled') else None,
        'delta_f050_dollars': (round(float(lock50_res['dollars']) - sim_hold_dollars, 2)
                               if lock50_res.get('filled') and bool(lock50_res.get('triggered', False)) else 0.0),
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
        if k in new_payload:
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
    cum_delta_f050 = round(sum(float(t.get('delta_f050_dollars') or 0.0) for t in trades), 2)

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
        'cum_delta_f050_dollars': cum_delta_f050,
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



# ---------------------------------------------------------------------------
# Context covariates per trade (2026-11-27, docs/PROFIT_CAPTURE_PREREG_20261127.md Amendment 7 + addenda):
# prior-close VIX1D/VIX tercile (v2, shared function), VX term-structure regime (fire_vx_tags), overnight relative
# volume (18:00-00:00 vs the prior 20 sessions), and 500V bar rate in the 15 min before the trigger normalized to the
# same clock window on the prior 20 sessions. All causal (known at entry / at the trigger). Descriptive tracking only.
# ---------------------------------------------------------------------------
CTX_LOOKBACK_SESSIONS = 20
BAR_VOL = 500.0


def _median_ratio(cur, hist):
    hist = [h for h in hist if h is not None and h > 0]
    if cur is None or len(hist) < 5:
        return None
    med = float(np.median(hist))
    return round(float(cur) / med, 3) if med > 0 else None


def overnight_rvol(bars, trade_date):
    """bars: DataFrame ts (naive ET), vol. Volume 18:00 (prior evening) -> 00:00 of trade_date vs the prior 20 sessions."""
    import pandas as pd
    def win(d):
        d0 = pd.Timestamp(d)
        m = (bars['ts'] >= d0 - pd.Timedelta(hours=6)) & (bars['ts'] < d0)
        v = float(bars.loc[m, 'vol'].sum())
        return v if m.any() else None
    days = sorted({str(t)[:10] for t in bars['ts'] if str(t)[:10] < str(trade_date)[:10]})
    days = [d for d in days if pd.Timestamp(d).dayofweek < 5][-CTX_LOOKBACK_SESSIONS:]
    return _median_ratio(win(trade_date), [win(d) for d in days])


def trigger_bar_rate_ratio(bars, trigger_iso):
    """500V bars/min over the 15 completed minutes before the trigger vs the same clock window on the prior 20 sessions."""
    import pandas as pd
    if not trigger_iso:
        return None
    t = pd.Timestamp(str(trigger_iso)[:19]).floor('min')
    def win(day_shift_ts):
        m = (bars['ts'] >= day_shift_ts - pd.Timedelta(minutes=15)) & (bars['ts'] < day_shift_ts)
        return float(bars.loc[m, 'vol'].sum()) / BAR_VOL / 15.0 if m.any() else None
    prior = []
    for k in range(1, 40):
        if len(prior) >= CTX_LOOKBACK_SESSIONS:
            break
        ts_k = t - pd.Timedelta(days=k)
        if ts_k.dayofweek >= 5:
            continue
        prior.append(win(ts_k))
    return _median_ratio(win(t), prior)


def attach_context(payload, conn):
    """Add context covariates to payload['trades'] (in place) and a by-tercile summary. Read-only SELECTs."""
    import pandas as pd
    import ovn_orderflow_full_review as OVNR
    trades = payload.get('trades') or []
    payload['context_schema'] = 1
    if not trades:
        payload['by_vix1d_vix_tercile'] = {}
        payload['by_va_ib_regime'] = {}
        return payload
    cur = conn.cursor()
    cur.execute("""SELECT trade_date::text,
                          MAX(CASE WHEN symbol = 'VIX1D' THEN close END)::float,
                          MAX(CASE WHEN symbol = 'VIX' THEN close END)::float
                   FROM iv_daily_history WHERE symbol IN ('VIX1D', 'VIX') GROUP BY 1
                   HAVING MAX(CASE WHEN symbol = 'VIX1D' THEN close END) > 0 AND MAX(CASE WHEN symbol = 'VIX' THEN close END) > 0
                   ORDER BY 1""")
    iv = cur.fetchall()
    iv_dates = np.array([r[0] for r in iv])
    ratios = np.array([r[1] / r[2] for r in iv], dtype=float)
    ids = [int(t['setup_id']) for t in trades]
    vx = {}
    try:
        cur.execute("SELECT setup_id, regime FROM fire_vx_tags WHERE setup_id = ANY(%s)", (ids,))
        vx = {int(a): (str(b).upper() if b else 'UNKNOWN') for a, b in cur.fetchall()}
    except Exception:
        conn.rollback()
    tds = sorted({t['trade_date'] for t in trades})
    lo = (pd.Timestamp(tds[0]) - pd.Timedelta(days=45)).strftime('%Y-%m-%d')
    hi = (pd.Timestamp(tds[-1]) + pd.Timedelta(days=1)).strftime('%Y-%m-%d')
    cur.execute("""SELECT ts, (COALESCE(bid_volume, 0) + COALESCE(ask_volume, 0))::float
                   FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= %s::timestamp AND ts < %s::timestamp
                   ORDER BY ts""", (lo, hi))   # both bounds (cv-009)
    bars = pd.DataFrame(cur.fetchall(), columns=['ts', 'vol'])
    bars['ts'] = pd.to_datetime(bars['ts'])
    for t in trades:
        info = OVNR.vix1d_vix_tercile_v2(iv_dates, ratios, t['trade_date'])
        t['vix1d_vix_tercile_v2'] = info['vix1d_vix_tercile_v2']
        t['vix1d_vix_pct60_v2'] = info['vix1d_vix_pct60_v2']
        t['vx_regime'] = vx.get(int(t['setup_id']), 'UNKNOWN')
        t['ovn_rvol'] = overnight_rvol(bars, t['trade_date'])
        t['trigger_bar_rate_ratio'] = trigger_bar_rate_ratio(bars, t.get('trigger_time')) if t.get('triggered') else None
    by = {}
    for t in trades:
        k = t['vix1d_vix_tercile_v2']
        b = by.setdefault(k, {'n_fires': 0, 'n_triggered': 0, 'cum_delta_dollars': 0.0, 'cum_delta_f050_dollars': 0.0})
        b['n_fires'] += 1
        b['n_triggered'] += int(bool(t['triggered']))
        b['cum_delta_dollars'] = round(b['cum_delta_dollars'] + float(t['delta_dollars']), 2)
        b['cum_delta_f050_dollars'] = round(b['cum_delta_f050_dollars'] + float(t.get('delta_f050_dollars') or 0.0), 2)
    payload['by_vix1d_vix_tercile'] = by
    attach_regime(payload, conn)
    return payload


def attach_regime(payload, conn):
    """Opus 3-day review lead #5 (OVN by overnight regime, 2026-11-29): the causal va_ib regime at the fire (~00:00) and at
    the lock trigger, from the LIVE sidecar function regime_sidecar.regime_at (one implementation, hr-022; bars ts < floor(t),
    cv-118). Frozen forward read at 20 OVN nights: EXPANSION nights' mean vs BALANCE nights' mean, per direction
    (lock_dollars = the live rule). Log-only; never changes an order."""
    sys.path.insert(0, os.path.join(ROOT, 'scripts', 'regime_live'))
    import regime_sidecar as RS
    by = {}
    for t in payload.get('trades') or []:
        for key, ts in (('va_ib_at_fire', t.get('fired_at')), ('va_ib_at_trigger', t.get('trigger_time'))):
            if not ts:
                t[key] = None
                continue
            try:
                r = RS.regime_at(conn, ts, 'GLOBEX')
                t[key] = r.get('regime') if r.get('fresh') else 'MISSING'
                if key == 'va_ib_at_fire':
                    t['va_ib_sub_at_fire'] = r.get('sub')
            except Exception as e:  # noqa: BLE001
                conn.rollback()
                t[key] = 'MISSING'
                print(f'ovn_lock_forward: regime lookup failed for {t.get("setup_id")} {key}: {e}')
        k = f"{t.get('side')}|{t.get('va_ib_at_fire')}"
        b = by.setdefault(k, {'n_fires': 0, 'n_with_lock_dollars': 0, 'cum_lock_dollars': 0.0, 'cum_sim_hold_dollars': 0.0})
        b['n_fires'] += 1
        if t.get('lock_dollars') is not None:
            b['n_with_lock_dollars'] += 1
            b['cum_lock_dollars'] = round(b['cum_lock_dollars'] + float(t['lock_dollars']), 2)
        if t.get('sim_hold_dollars') is not None:
            b['cum_sim_hold_dollars'] = round(b['cum_sim_hold_dollars'] + float(t['sim_hold_dollars']), 2)
    payload['by_va_ib_regime'] = by
    payload['context_schema'] = 2
    return payload

def main():
    ap = argparse.ArgumentParser(description='Nightly log-only forward tracker for OVN profit lock (J140).')
    ap.add_argument('--from-date', default=FORWARD_START)
    ap.add_argument('--out', default=DEFAULT_OUT)
    args = ap.parse_args()

    from ml_meta_labeling.db import get_connection
    conn = get_connection()
    try:
        rows = fetch_ovn_forward_rows(conn, forward_start=args.from_date)
        payload = run_forward(rows, forward_start=args.from_date, out_path=None)
        attach_context(payload, conn)
    finally:
        conn.close()
    _atomic_merge_write(args.out, payload)
    print(
        f"ovn_lock_forward: fires={payload['n_fires']} triggered={payload['n_triggered']}/{payload['final_target']} "
        f"cum_delta=${payload['cum_delta_dollars']:+.2f} interim_ready={payload['interim_read_ready']} "
        f"final_ready={payload['final_read_ready']} out={args.out}"
    )


if __name__ == '__main__':
    main()
