#!/usr/bin/env python3
"""Live LOG-ONLY volatility-clock (B_K20_M010) shadow watcher daemon (J117/J121).

Watches open Sim1 trades (active_setups origin_status='ACTIVE', status='ACTIVE' with
a filled ENTRY in order_placements where filled_quantity > 0 and position_open = TRUE)
every 15s and evaluates each trade when the latest closed 1-min bar advances (cv-011).
Evaluates B_K20_M010:
  sigma_elapsed(t) = S(t) / D(u, d) >= 2.0 AND R_mfe(t) < 0.10 -> 'WOULD_CLOSE'
strictly reusing J115's functions from scripts/fire_sim/sigma_time_engine.py (hr-022).

STRICT LOG-ONLY GUARANTEE:
- NEVER imports order-path code and NEVER places, modifies, or cancels orders.
- NEVER updates active_setups or order_placements.
- ONLY writes state transitions into vol_clock_shadow_events, heartbeat JSON, and
  counts-only telemetry into public/forward_shadow_counts.json (key volClockLive, cv-130).

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/vol_clock_live/watcher.py
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/vol_clock_live/watcher.py --once
"""
import argparse
import datetime as dt
import fcntl
import json
import math
import os
import signal
import sys
import time
import traceback

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (HERE, os.path.join(ROOT, 'scripts', 'fire_sim'), os.path.join(ROOT, 'scripts', 'msm')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import common as VC  # noqa: E402
import flip_stale_engine as FSE  # noqa: E402
import sigma_time_engine as STE  # noqa: E402

CODE_VERSION = 'vol_clock_live_v2_20261126'
RULE_NAME = 'B_K20_M010'
K_THRESH = 2.0
MFE_MAX_R = 0.10
MAX_STALE_MIN = 2.0
POLL_SEC = 15
ERROR_WINDOW_SEC = 600
FORWARD_START = '2026-11-27'
TARGET_EXITS = 40
PREREG_PATH = 'docs/TIME60_NO_PROGRESS_FORWARD_PREREG_20261126.md'

STORE_DIR = os.path.join(ROOT, 'scratch', 'vol_clock_live')
DENOMS_PATH = os.path.join(ROOT, 'scratch', 'live', 'vol_clock_denoms.json')
HEARTBEAT_PATH = os.path.join(STORE_DIR, 'heartbeat.json')
STATE_CACHE_PATH = os.path.join(STORE_DIR, 'monitor_state.json')
COUNTS_PATH = os.path.join(ROOT, 'public', 'forward_shadow_counts.json')

VALID_STATES = (
    'NOT_YET',
    'WOULD_CLOSE',
    'NO_DENOM',
    'STALE',
    'NO_RISK',
    'MISSED_WHILE_STALE',
    'CLOSED_BY_SYSTEM',
)


def log(*args):
    ts = dt.datetime.now(VC.ET).strftime('%Y-%m-%d %H:%M:%S')
    print('[vol-clock-live]', ts, *args, flush=True)


def _to_naive_et(val):
    """Normalize datetime / Timestamp to naive ET datetime (matching DB TIMESTAMP WITHOUT TIME ZONE)."""
    if val is None or (isinstance(val, float) and math.isnan(val)):
        return None
    if isinstance(val, pd.Timestamp):
        d = val.to_pydatetime()
    elif isinstance(val, dt.datetime):
        d = val
    else:
        d = pd.Timestamp(val).to_pydatetime()
    if d.tzinfo is not None:
        return d.astimezone(VC.ET).replace(tzinfo=None)
    return d


def floor_minute_et(now_et):
    """Floor an ET datetime to its minute start (naive ET)."""
    d = _to_naive_et(now_et)
    return d.replace(second=0, microsecond=0)


def check_freshness(bars_df, now_et, max_stale_min=MAX_STALE_MIN):
    """Check whether latest closed 1-min bar (<= floor(now)-1m) is <= max_stale_min old (hr-014, cv-118).

    A 1-min bar stamped at `ts` closes at `ts + 1 min`. At `now_et` (e.g. 10:15:06):
    - `10:14:00` closed at `10:15:00` -> age 0.1m (fresh)
    - `10:13:00` closed at `10:14:00` -> age 1.1m (fresh; tolerates 60s ingest poll alignment)
    - `10:12:00` closed at `10:13:00` -> age 2.1m > 2.0m -> STALE.
    """
    now_naive = _to_naive_et(now_et)
    cutoff = floor_minute_et(now_naive) - dt.timedelta(minutes=1)
    if bars_df is None or len(bars_df) == 0:
        return False, None, None, cutoff
    ts_s = pd.to_datetime(bars_df['ts'])
    valid = ts_s[ts_s <= pd.Timestamp(cutoff)]
    if len(valid) == 0:
        return False, None, None, cutoff
    latest_ts = valid.max().to_pydatetime().replace(tzinfo=None)
    closed_at = latest_ts + dt.timedelta(minutes=1)
    age_min = (now_naive - closed_at).total_seconds() / 60.0
    if age_min < -1.0:
        return False, latest_ts, round(age_min, 3), cutoff
    return (age_min <= float(max_stale_min)), latest_ts, round(max(0.0, age_min), 3), cutoff


def load_denoms_file(path=DENOMS_PATH):
    """Load scratch/live/vol_clock_denoms.json safely; return None if missing or invalid."""
    try:
        with open(path, 'r', encoding='utf-8') as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else None
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return None


def evaluate_open_trade(
    trade,
    denoms_payload,
    bar_idx,
    bars_df,
    now_et,
    session_date,
    classifier,
    k_thresh=K_THRESH,
    mfe_max_r=MFE_MAX_R,
    max_stale_min=MAX_STALE_MIN,
):
    """Pure per-trade decision function using J115's sigma_time_engine functions (hr-022).

    Returns a dict with:
      state: 'EXCLUDED' | 'NOT_YET' | 'WOULD_CLOSE' | 'NO_DENOM' | 'STALE'
      plus causal inputs (s_pts, d_pts, sigma_elapsed, mfe_pts, mfe_r, last_bar_ts, price_at_decision, ...).
    """
    setup_type = str(trade['setup_type'])
    meta = classifier.classify(setup_type)
    if meta['excluded']:
        return {
            'state': 'EXCLUDED',
            'reason': meta['exclusion_reason'],
            'setup_type': setup_type,
        }

    is_rth = bool(trade['is_rth'])
    session_track = 'RTH' if is_rth else 'GLX'
    dir_str = meta.get('direction')
    side_from_name = 1 if dir_str == 'LONG' else (-1 if dir_str == 'SHORT' else None)
    entry_side_raw = str(trade.get('entry_side') or '').upper()
    side_from_order = 1 if entry_side_raw == 'BUY' else (-1 if entry_side_raw == 'SELL' else None)

    fill_ts = _to_naive_et(trade.get('fill_ts'))
    fill_px = trade.get('avg_fill_price')
    setup_stop = trade.get('stop_level')
    order_stop = trade.get('stop_order_price')
    t1_level = trade.get('t1_level')

    def _finite_float(v):
        if v is None:
            return None
        try:
            f = float(v)
        except (TypeError, ValueError):
            return None
        return f if math.isfinite(f) else None

    fill_px_f = _finite_float(fill_px)
    setup_stop_f = _finite_float(setup_stop)
    order_stop_f = _finite_float(order_stop)
    t1_f = _finite_float(t1_level)
    ref_stop_f = setup_stop_f if setup_stop_f is not None else order_stop_f

    if side_from_name is not None and side_from_order is not None and side_from_name != side_from_order:
        side = None
    elif side_from_name is not None:
        side = side_from_name
    elif side_from_order is not None:
        side = side_from_order
    elif t1_f is not None and ref_stop_f is not None:
        side = 1 if t1_f > ref_stop_f else -1
    else:
        side = None

    unit_dir = classifier.unit_dir_for(setup_type, is_rth, direction=side)

    # Risk basis (J121 #1): if entry fills past active_setups.stop_level, use the live protective STOP
    # order price (purpose='STOP') and only fall back to stop_level when no STOP row exists.
    eff_stop = setup_stop_f if setup_stop_f is not None else order_stop_f
    if side is not None and fill_px_f is not None and eff_stop is not None:
        risk_pts = float(side) * (fill_px_f - eff_stop)
        if risk_pts <= 0.0 and order_stop_f is not None:
            eff_stop = order_stop_f
            risk_pts = float(side) * (fill_px_f - eff_stop)
    else:
        risk_pts = None

    now_naive = _to_naive_et(now_et)
    decision_minute = floor_minute_et(now_naive)

    if side is None or fill_ts is None or fill_px_f is None or eff_stop is None:
        return {
            'state': 'NOT_YET',
            'reason': 'INVALID_TRADE_FIELDS',
            'unit_dir': unit_dir,
            'session_track': session_track,
            'direction': side,
            'decision_minute': decision_minute,
        }

    if risk_pts is None or not math.isfinite(risk_pts) or risk_pts <= 0.0:
        return {
            'state': 'NO_RISK',
            'reason': 'NON_POSITIVE_RISK',
            'unit_dir': unit_dir,
            'session_track': session_track,
            'direction': side,
            'stop_level': eff_stop,
            'risk_pts': float(risk_pts) if (risk_pts is not None and math.isfinite(risk_pts)) else 0.0,
            'decision_minute': decision_minute,
        }

    fill_px = fill_px_f
    stop_level = eff_stop

    fresh, latest_bar_ts, bar_age_min, cutoff = check_freshness(bars_df, now_naive, max_stale_min=max_stale_min)
    if not fresh:
        return {
            'state': 'STALE',
            'reason': 'NO_BARS' if latest_bar_ts is None else f'BAR_STALE_{bar_age_min}M',
            'unit_dir': unit_dir,
            'session_track': session_track,
            'direction': side,
            'stop_level': stop_level,
            'risk_pts': risk_pts,
            'decision_minute': decision_minute,
            'last_bar_ts': latest_bar_ts,
            'stale_minutes': bar_age_min,
        }

    # Denominator lookup (strict session match, fail-closed -> NO_DENOM)
    if not denoms_payload or str(denoms_payload.get('sessionDate')) != str(session_date):
        return {
            'state': 'NO_DENOM',
            'reason': 'DENOMS_MISSING_OR_STALE_SESSION',
            'unit_dir': unit_dir,
            'session_track': session_track,
            'direction': side,
            'stop_level': stop_level,
            'risk_pts': risk_pts,
            'decision_minute': decision_minute,
            'last_bar_ts': latest_bar_ts,
            'stale_minutes': bar_age_min,
        }

    u_rec = (denoms_payload.get('units') or {}).get(unit_dir)
    d_pts = float(u_rec['d_pts']) if (u_rec and u_rec.get('d_pts') is not None) else None
    if d_pts is None or not math.isfinite(d_pts) or d_pts <= 0.0:
        return {
            'state': 'NO_DENOM',
            'reason': 'UNIT_DENOM_UNAVAILABLE',
            'unit_dir': unit_dir,
            'session_track': session_track,
            'direction': side,
            'stop_level': stop_level,
            'risk_pts': risk_pts,
            'decision_minute': decision_minute,
            'last_bar_ts': latest_bar_ts,
            'stale_minutes': bar_age_min,
        }

    m_min = int(u_rec['m_min']) if u_rec.get('m_min') is not None else None
    denom_src = u_rec.get('src')
    denom_n = int(u_rec['n_denom_samples']) if u_rec.get('n_denom_samples') is not None else int(u_rec.get('n_unit', 0))

    t_now_ns = int(pd.Timestamp(now_naive).value)
    floor_now_ns = FSE.floor_min_ns(t_now_ns)
    cutoff_ns = floor_now_ns - FSE.NS_PER_MIN
    et_entry_ns = int(pd.Timestamp(fill_ts).value)

    rec = {
        'id': int(trade['setup_id']),
        'filled': True,
        'entry_px': fill_px,
        'stop_level': stop_level,
        'side': side,
        'dir_sign': float(side),
        'et_entry_ns': et_entry_ns,
        # Include every completed bar strictly <= cutoff_ns (i_end = searchsorted(..., floor_now_ns, 'left'))
        'et_exit_ns': int(floor_now_ns + FSE.NS_PER_MIN),
    }

    # Reuse J115 crossing + causal MFE helpers directly (hr-022)
    crossings = STE.find_vol_clock_crossings(rec, d_pts, bar_idx, k_values=(float(k_thresh),))
    cur_mfe = STE.causal_mfe_and_open_at_ns(rec, t_now_ns, bar_idx)

    ts_arr = bar_idx['ts_ns']
    cum_abs = bar_idx['cum_abs_move']
    i0 = int(np.searchsorted(ts_arr, et_entry_ns, side='left')) if len(ts_arr) > 0 else 0
    i1 = int(np.searchsorted(ts_arr, cutoff_ns, side='right')) if len(ts_arr) > 0 else 0
    s_cur = float(cum_abs[i1] - cum_abs[i0]) if (len(ts_arr) > 0 and i1 > i0) else 0.0
    sigma_cur = s_cur / d_pts

    cr = crossings.get(float(k_thresh))
    if cr is not None and math.isfinite(cr['r_mfe']) and cr['r_mfe'] < float(mfe_max_r):
        crossing_bar_ns = int(cr['t_ns']) - FSE.NS_PER_MIN
        crossing_bar_ts = pd.Timestamp(crossing_bar_ns, unit='ns').to_pydatetime().replace(tzinfo=None)
        if crossing_bar_ts == latest_bar_ts:
            c_pos = int(np.searchsorted(ts_arr, crossing_bar_ns, side='left'))
            px_dec = float(bar_idx['close'][c_pos]) if (0 <= c_pos < len(ts_arr) and ts_arr[c_pos] == crossing_bar_ns) else cur_mfe['px']
            return {
                'state': 'WOULD_CLOSE',
                'reason': 'SIGMA_GE_2_NO_PROGRESS',
                'unit_dir': unit_dir,
                'session_track': session_track,
                'direction': side,
                'stop_level': stop_level,
                'risk_pts': risk_pts,
                'decision_minute': decision_minute,
                'last_bar_ts': latest_bar_ts,
                'crossing_bar_ts': crossing_bar_ts,
                'price_at_decision': px_dec,
                's_pts': float(cr['s_pts']),
                'd_pts': float(cr['d_pts']),
                'm_min': m_min,
                'denom_src': denom_src,
                'denom_n': denom_n,
                'sigma_elapsed': float(cr['sigma_elapsed']),
                'mfe_pts': float(cr['mfe_pts']),
                'mfe_r': float(cr['r_mfe']),
                'elapsed_min': float(cr['elapsed_min']),
                'stale_minutes': bar_age_min,
            }
        # J121 #2: first crossing happened during an earlier STALE spell or downtime -> never log WOULD_CLOSE
        return {
            'state': 'MISSED_WHILE_STALE',
            'reason': 'CROSSING_BEFORE_LATEST_BAR',
            'unit_dir': unit_dir,
            'session_track': session_track,
            'direction': side,
            'stop_level': stop_level,
            'risk_pts': risk_pts,
            'decision_minute': decision_minute,
            'last_bar_ts': latest_bar_ts,
            'crossing_bar_ts': crossing_bar_ts,
            'price_at_decision': cur_mfe['px'],
            's_pts': s_cur,
            'd_pts': d_pts,
            'm_min': m_min,
            'denom_src': denom_src,
            'denom_n': denom_n,
            'sigma_elapsed': sigma_cur,
            'mfe_pts': None if not math.isfinite(cur_mfe['mfe_pts']) else float(cur_mfe['mfe_pts']),
            'mfe_r': None if not math.isfinite(cur_mfe['r_mfe']) else float(cur_mfe['r_mfe']),
            'elapsed_min': float(cur_mfe['elapsed_min']),
            'stale_minutes': bar_age_min,
        }

    return {
        'state': 'NOT_YET',
        'reason': 'MFE_GE_010R' if (cr is not None and math.isfinite(cr['r_mfe'])) else 'BELOW_SIGMA_2',
        'unit_dir': unit_dir,
        'session_track': session_track,
        'direction': side,
        'stop_level': stop_level,
        'risk_pts': risk_pts,
        'decision_minute': decision_minute,
        'last_bar_ts': latest_bar_ts,
        'crossing_bar_ts': (
            pd.Timestamp(int(cr['t_ns']) - FSE.NS_PER_MIN, unit='ns').to_pydatetime().replace(tzinfo=None)
            if cr is not None else None
        ),
        'price_at_decision': cur_mfe['px'],
        's_pts': s_cur,
        'd_pts': d_pts,
        'm_min': m_min,
        'denom_src': denom_src,
        'denom_n': denom_n,
        'sigma_elapsed': sigma_cur,
        'mfe_pts': None if not math.isfinite(cur_mfe['mfe_pts']) else float(cur_mfe['mfe_pts']),
        'mfe_r': None if not math.isfinite(cur_mfe['r_mfe']) else float(cur_mfe['r_mfe']),
        'elapsed_min': float(cur_mfe['elapsed_min']),
        'stale_minutes': bar_age_min,
    }


class VolClockWatcher:
    """Standalone live log-only daemon watching open Sim1 trades for B_K20_M010."""

    def __init__(
        self,
        conn=None,
        denoms_path=DENOMS_PATH,
        heartbeat_path=HEARTBEAT_PATH,
        counts_path=COUNTS_PATH,
        state_cache_path=STATE_CACHE_PATH,
        classifier=None,
        calendar=None,
        dry_run=False,
    ):
        self._injected_conn = conn
        self.conn = conn
        self.denoms_path = denoms_path
        self.heartbeat_path = heartbeat_path
        self.counts_path = counts_path
        self.state_cache_path = state_cache_path
        self.classifier = classifier or VC.SetupClassifier()
        self.calendar = calendar or VC.MarketCalendarCache()
        self.dry_run = dry_run

        self.last_state = {}
        self.would_close_seen = set()
        self.missed_while_stale_seen = set()
        self.closed_seen = set()
        self.watched_meta = {}
        self.last_eval_bar_ts = {}
        self.event_latencies_sec = []
        self.stale_minutes_seen = set()
        self.recent_error_epochs = []
        self.total_errors = 0
        self.consecutive_errors = 0
        self.errors = 0
        self.last_error = None
        self.last_error_ts = None
        self.last_error_epoch_ms = None
        self._running = True
        self._load_local_state_cache()

    def _ref_epoch_ms(self, now_et=None):
        if now_et is not None:
            if now_et.tzinfo is None:
                now_et = now_et.replace(tzinfo=VC.ET)
            return int(now_et.timestamp() * 1000)
        return int(time.time() * 1000)

    def _prune_recent_errors(self, ref_ms):
        cutoff_ms = int(ref_ms) - ERROR_WINDOW_SEC * 1000
        self.recent_error_epochs = [t for t in self.recent_error_epochs if t >= cutoff_ms]
        self.errors = len(self.recent_error_epochs)

    def record_error(self, ex, now_et=None):
        """Record a cycle error into the 10-minute recent error window."""
        now_et = now_et or dt.datetime.now(VC.ET)
        ref_ms = self._ref_epoch_ms(now_et)
        self.total_errors += 1
        self.consecutive_errors += 1
        self.last_error = f'{type(ex).__name__}: {ex}'
        self.last_error_ts = now_et.isoformat(timespec='seconds')
        self.last_error_epoch_ms = ref_ms
        self.recent_error_epochs.append(ref_ms)
        self._prune_recent_errors(ref_ms)

    def _median_decision_latency(self):
        if not self.event_latencies_sec:
            return None
        return round(float(np.median(self.event_latencies_sec)), 3)

    def _load_local_state_cache(self):
        try:
            with open(self.state_cache_path, 'r', encoding='utf-8') as fh:
                data = json.load(fh)
            for m in data.get('stale_minutes_seen', []):
                if str(m)[:10] >= FORWARD_START:
                    self.stale_minutes_seen.add(str(m))
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            pass

    def _save_local_state_cache(self):
        try:
            # Keep bounded to last 5000 timestamps (~3.5 market days)
            items = sorted(self.stale_minutes_seen)[-5000:]
            VC.atomic_write_json(self.state_cache_path, {'stale_minutes_seen': items})
        except OSError:
            pass

    def db(self):
        if self._injected_conn is not None:
            return self._injected_conn
        if self.conn is None or self.conn.closed:
            self.conn = VC.db_connect()
        return self.conn

    def _reset_conn(self):
        if self._injected_conn is not None:
            return
        if self.conn is not None:
            try:
                self.conn.close()
            except Exception:
                pass
        self.conn = None

    def ensure_table_exists(self):
        """Refuse to start with a clear message until vol_clock_shadow_events exists."""
        with self.db().cursor() as cur:
            cur.execute("SELECT to_regclass('public.vol_clock_shadow_events')")
            row = cur.fetchone()
        if not row or row[0] is None:
            raise RuntimeError(
                'Refusing to start: table public.vol_clock_shadow_events does not exist. '
                'Run migration after audit: node scripts/migrate_vol_clock_shadow_events_20261126.mjs '
                '(DDL: sql/vol_clock_shadow_events_20261126.sql).'
            )

    def hydrate_from_db(self):
        """Load prior logged state per setup_id so restarts are strictly idempotent."""
        with self.db().cursor() as cur:
            cur.execute(
                """
                SELECT DISTINCT ON (setup_id)
                       setup_id, state, setup_type, unit_dir, session_date::text, session_track,
                       direction, fill_ts, fill_price::float, stop_level::float, risk_pts::float,
                       order_placement_id, position_slot
                FROM vol_clock_shadow_events
                ORDER BY setup_id, decision_minute DESC, id DESC
                """
            )
            for r in cur.fetchall():
                sid = int(r[0])
                st = str(r[1])
                self.last_state[sid] = st
                self.watched_meta[sid] = {
                    'setup_id': sid,
                    'setup_type': r[2],
                    'unit_dir': r[3],
                    'session_date': r[4],
                    'session_track': r[5],
                    'direction': int(r[6]),
                    'fill_ts': r[7],
                    'avg_fill_price': float(r[8]),
                    'stop_level': float(r[9]),
                    'risk_pts': float(r[10]),
                    'order_placement_id': r[11],
                    'position_slot': r[12],
                }
            cur.execute(
                """
                SELECT DISTINCT setup_id, state
                FROM vol_clock_shadow_events
                WHERE state IN ('WOULD_CLOSE', 'MISSED_WHILE_STALE', 'CLOSED_BY_SYSTEM')
                """
            )
            for sid, st in cur.fetchall():
                sid = int(sid)
                if st == 'WOULD_CLOSE':
                    self.would_close_seen.add(sid)
                elif st == 'MISSED_WHILE_STALE':
                    self.missed_while_stale_seen.add(sid)
                elif st == 'CLOSED_BY_SYSTEM':
                    self.closed_seen.add(sid)

            cur.execute(
                """
                SELECT decision_latency_sec::float
                FROM vol_clock_shadow_events
                WHERE decision_latency_sec IS NOT NULL
                  AND state <> 'STALE'
                ORDER BY id DESC
                LIMIT 500
                """
            )
            lat_rows = [float(r[0]) for r in cur.fetchall() if r[0] is not None and math.isfinite(float(r[0]))]
            self.event_latencies_sec = list(reversed(lat_rows))

    def fetch_open_sim1_trades(self):
        """Query open Sim1 trades (outcome-blind: no actual_pnl / broker_pnl / resolution)."""
        with self.db().cursor() as cur:
            cur.execute(
                """
                SELECT
                  a.id AS setup_id,
                  a.setup_type,
                  a.trade_date::text AS trade_date,
                  a.fired_at,
                  a.is_rth,
                  a.stop_level::float AS stop_level,
                  a.t1_level::float AS t1_level,
                  e.id AS order_placement_id,
                  e.side AS entry_side,
                  e.status AS entry_status,
                  e.filled_quantity,
                  e.avg_fill_price::float AS avg_fill_price,
                  e.last_update_at AS fill_ts,
                  e.position_slot,
                  st.stop_order_price,
                  st.stop_order_status
                FROM active_setups a
                JOIN order_placements e
                  ON e.setup_id = a.id
                 AND e.purpose = 'ENTRY'
                LEFT JOIN LATERAL (
                  SELECT s.price1::float AS stop_order_price, s.status AS stop_order_status
                  FROM order_placements s
                  WHERE s.setup_id = a.id
                    AND s.purpose = 'STOP'
                    AND s.status IN (
                      'PENDING_SUBMIT', 'SUBMITTED', 'ORDER_SENT', 'PENDING_OPEN',
                      'OPEN', 'PARTIALLY_FILLED', 'PENDING_CHILD', 'PENDING_CANCEL_REPLACE', 'FILLED'
                    )
                    AND s.price1 IS NOT NULL
                  ORDER BY s.id DESC
                  LIMIT 1
                ) st ON TRUE
                WHERE a.origin_status = 'ACTIVE'
                  AND a.status = 'ACTIVE'
                  AND a.resolved_at IS NULL
                  AND COALESCE(e.filled_quantity, 0) > 0
                  AND COALESCE(e.position_open, TRUE) = TRUE
                ORDER BY a.fired_at, a.id
                """
            )
            cols = [d[0] for d in cur.description]
            return [dict(zip(cols, r)) for r in cur.fetchall()]

    def fetch_closed_check(self, setup_ids):
        """Check whether previously watched setup_ids are no longer open (zero outcome columns read)."""
        if not setup_ids:
            return {}
        with self.db().cursor() as cur:
            cur.execute(
                """
                SELECT
                  a.id AS setup_id,
                  a.status,
                  a.resolved_at,
                  e.position_open
                FROM active_setups a
                LEFT JOIN order_placements e
                  ON e.setup_id = a.id
                 AND e.purpose = 'ENTRY'
                WHERE a.id = ANY(%s)
                """,
                (list(setup_ids),),
            )
            out = {}
            for sid, status, resolved_at, pos_open in cur.fetchall():
                is_closed = (str(status) != 'ACTIVE') or (resolved_at is not None) or (pos_open is False)
                out[int(sid)] = is_closed
            return out

    def fetch_bars(self, lower_ts, upper_ts):
        """Query 1-min NQ bars from price_bars_primary with BOTH bounds (cv-009, cv-118)."""
        with self.db().cursor() as cur:
            cur.execute(
                """
                SELECT ts, open::float AS open, high::float AS high, low::float AS low, close::float AS close
                FROM price_bars_primary
                WHERE symbol = 'NQ'
                  AND ts >= %s
                  AND ts <= %s
                ORDER BY ts
                """,
                (lower_ts, upper_ts),
            )
            rows = cur.fetchall()
        if not rows:
            return pd.DataFrame(columns=['ts', 'open', 'high', 'low', 'close'])
        df = pd.DataFrame(rows, columns=['ts', 'open', 'high', 'low', 'close'])
        df['ts'] = pd.to_datetime(df['ts'])
        return df

    def insert_event(self, row):
        """Append one state-transition row into vol_clock_shadow_events (idempotent)."""
        if self.dry_run:
            return
        latency_sec = row.get('decision_latency_sec')
        if latency_sec is None and row.get('last_bar_ts') is not None and row.get('observed_at') is not None:
            obs = _to_naive_et(row['observed_at'])
            lbt = _to_naive_et(row['last_bar_ts'])
            latency_sec = round((obs - (lbt + dt.timedelta(minutes=1))).total_seconds(), 3)
        with self.db().cursor() as cur:
            cur.execute(
                """
                INSERT INTO vol_clock_shadow_events (
                  setup_id, order_placement_id, position_slot, setup_type, unit_dir,
                  session_date, session_track, direction, fill_ts, fill_price, stop_level, risk_pts,
                  state, decision_minute, last_bar_ts, crossing_bar_ts, price_at_decision,
                  s_pts, d_pts, m_min, denom_src, denom_n, sigma_elapsed, mfe_pts, mfe_r,
                  elapsed_min, stale_minutes, decision_latency_sec, reason, rule_name, code_version, observed_at
                ) VALUES (
                  %s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s
                )
                ON CONFLICT DO NOTHING
                """,
                (
                    int(row['setup_id']),
                    row.get('order_placement_id'),
                    row.get('position_slot'),
                    str(row['setup_type'])[:60],
                    str(row['unit_dir'])[:80],
                    row['session_date'],
                    str(row['session_track'])[:4],
                    int(row['direction']),
                    row['fill_ts'],
                    float(row['fill_price']),
                    float(row['stop_level']),
                    float(row['risk_pts']),
                    str(row['state'])[:20],
                    row['decision_minute'],
                    row.get('last_bar_ts'),
                    row.get('crossing_bar_ts'),
                    row.get('price_at_decision'),
                    row.get('s_pts'),
                    row.get('d_pts'),
                    row.get('m_min'),
                    row.get('denom_src')[:16] if row.get('denom_src') else None,
                    row.get('denom_n'),
                    row.get('sigma_elapsed'),
                    row.get('mfe_pts'),
                    row.get('mfe_r'),
                    row.get('elapsed_min'),
                    row.get('stale_minutes'),
                    latency_sec,
                    row.get('reason')[:64] if row.get('reason') else None,
                    RULE_NAME,
                    CODE_VERSION,
                    row['observed_at'],
                ),
            )

    def query_blind_counts(self):
        """Read ONLY aggregate blind counts from vol_clock_shadow_events (no P&L, no prices)."""
        if self.dry_run:
            return {
                'trades_watched': len(self.watched_meta),
                'would_close': len(self.would_close_seen),
                'missed_while_stale': len(self.missed_while_stale_seen),
                'no_denom_count': sum(1 for v in self.last_state.values() if v == 'NO_DENOM'),
                'no_risk_count': sum(1 for v in self.last_state.values() if v == 'NO_RISK'),
                'sessions': len({m['session_date'] for m in self.watched_meta.values() if m.get('session_date')}),
            }
        with self.db().cursor() as cur:
            cur.execute(
                """
                SELECT
                  COUNT(DISTINCT setup_id) FILTER (WHERE session_date >= %s)::int AS trades_watched,
                  COUNT(*) FILTER (WHERE session_date >= %s AND state = 'WOULD_CLOSE')::int AS would_close,
                  COUNT(DISTINCT setup_id) FILTER (WHERE session_date >= %s AND state = 'NO_DENOM')::int AS no_denom_count,
                  COUNT(DISTINCT session_date) FILTER (WHERE session_date >= %s)::int AS sessions,
                  COUNT(*) FILTER (WHERE session_date >= %s AND state = 'MISSED_WHILE_STALE')::int AS missed_while_stale,
                  COUNT(DISTINCT setup_id) FILTER (WHERE session_date >= %s AND state = 'NO_RISK')::int AS no_risk_count
                FROM vol_clock_shadow_events
                """,
                (FORWARD_START, FORWARD_START, FORWARD_START, FORWARD_START, FORWARD_START, FORWARD_START),
            )
            r = cur.fetchone()
        return {
            'trades_watched': int(r[0] or 0),
            'would_close': int(r[1] or 0),
            'no_denom_count': int(r[2] or 0),
            'sessions': int(r[3] or 0),
            'missed_while_stale': int(r[4] or 0),
            'no_risk_count': int(r[5] or 0),
        }

    def run_cycle(self, now_et=None):
        """Execute one watcher evaluation cycle (15s poll, event-driven on bar advance); return summary dict."""
        now_et = now_et or dt.datetime.now(VC.ET)
        now_naive = _to_naive_et(now_et)
        decision_minute = floor_minute_et(now_naive)
        ref_ms = self._ref_epoch_ms(now_et)
        self.consecutive_errors = 0
        self._prune_recent_errors(ref_ms)
        sess_state, sess_reason = self.calendar.session_state(now_et)
        session_date = self.calendar.expected_session_date(now_et)

        open_trades = self.fetch_open_sim1_trades()
        self.classifier.preload([t['setup_type'] for t in open_trades])

        # Filter exclusions up front
        eligible_trades = []
        for t in open_trades:
            meta = self.classifier.classify(t['setup_type'])
            if not meta['excluded']:
                eligible_trades.append(t)

        open_ids = {int(t['setup_id']) for t in open_trades}
        # Detect previously watched trades that closed in active_setups
        missing_watched = [
            sid for sid, st in list(self.last_state.items())
            if sid not in open_ids and st != 'CLOSED_BY_SYSTEM' and sid not in self.closed_seen
        ]
        if missing_watched:
            closed_map = self.fetch_closed_check(missing_watched)
            for sid in missing_watched:
                if closed_map.get(sid):
                    wm = self.watched_meta.get(sid)
                    if wm:
                        self.insert_event({
                            **wm,
                            'fill_price': wm['avg_fill_price'],
                            'state': 'CLOSED_BY_SYSTEM',
                            'decision_minute': decision_minute,
                            'reason': 'SYSTEM_CLOSED',
                            'observed_at': now_naive,
                        })
                    self.last_state[sid] = 'CLOSED_BY_SYSTEM'
                    self.closed_seen.add(sid)
                    self.last_eval_bar_ts.pop(sid, None)

        # If off-hours / maintenance gap AND zero open trades, skip bar query & record idle heartbeat
        if sess_state != 'LIVE' and len(eligible_trades) == 0:
            counts = self.query_blind_counts()
            hb = {
                'ok': True,
                'state': sess_state,
                'reason': sess_reason,
                'sessionDate': session_date,
                'ts': now_et.isoformat(timespec='seconds'),
                'epochMs': int(time.time() * 1000),
                'pid': os.getpid(),
                'openWatched': 0,
                'evaluatedWatched': 0,
                'noRiskCount': 0,
                'tradesWatched': counts['trades_watched'],
                'wouldClose': counts['would_close'],
                'missedWhileStale': counts['missed_while_stale'],
                'staleMinutes': len(self.stale_minutes_seen),
                'lastBarTs': None,
                'barAgeMin': None,
                'medianDecisionLatencySec': self._median_decision_latency(),
                'errors': self.errors,
                'errorWindowMin': ERROR_WINDOW_SEC // 60,
                'consecutiveErrors': self.consecutive_errors,
                'totalErrors': self.total_errors,
                'lastError': self.last_error,
                'lastErrorTs': self.last_error_ts,
            }
            VC.atomic_write_json(self.heartbeat_path, hb)
            self._write_counts_file(counts, hb)
            return hb

        # Load bars with BOTH bounds (cv-009) and strictly <= floor(now) - 1 min (cv-118)
        cutoff = decision_minute - dt.timedelta(minutes=1)
        fill_times = [_to_naive_et(t['fill_ts']) for t in eligible_trades if t.get('fill_ts') is not None]
        if fill_times:
            # 60 minutes prior to earliest fill guarantees bar[i0 - 1] is in bar_idx (matches J115/J116 S(t))
            min_fill = min(fill_times) - dt.timedelta(minutes=60)
            lower_ts = min(min_fill, decision_minute - dt.timedelta(hours=2))
        else:
            lower_ts = decision_minute - dt.timedelta(hours=2)

        bars_df = self.fetch_bars(lower_ts, cutoff)
        bar_idx = STE.build_vol_clock_bar_index(bars_df)
        fresh, latest_bar_ts, bar_age_min, _ = check_freshness(bars_df, now_naive)

        if not fresh and sess_state == 'LIVE' and decision_minute.date().isoformat() >= FORWARD_START:
            self.stale_minutes_seen.add(decision_minute.isoformat(timespec='minutes'))
            self._save_local_state_cache()

        denoms = load_denoms_file(self.denoms_path)

        evaluated_open = 0
        no_risk_open = 0
        for trade in eligible_trades:
            sid = int(trade['setup_id'])
            prev_st = self.last_state.get(sid)

            # Restart/duplicate safety: WOULD_CLOSE and MISSED_WHILE_STALE stay sticky until CLOSED_BY_SYSTEM
            if sid in self.would_close_seen or prev_st == 'WOULD_CLOSE':
                self.last_state[sid] = 'WOULD_CLOSE'
                evaluated_open += 1
                continue
            if sid in self.missed_while_stale_seen or prev_st == 'MISSED_WHILE_STALE':
                self.last_state[sid] = 'MISSED_WHILE_STALE'
                evaluated_open += 1
                continue
            if sid in self.closed_seen or prev_st == 'CLOSED_BY_SYSTEM':
                continue

            # Event-driven evaluation (J121 #3): once evaluated on latest_bar_ts, skip re-evaluating
            # until the latest closed bar advances (still re-check NO_RISK or STALE transitions).
            if (
                fresh
                and latest_bar_ts is not None
                and prev_st in ('NOT_YET', 'NO_DENOM')
                and self.last_eval_bar_ts.get(sid) == latest_bar_ts
            ):
                evaluated_open += 1
                continue

            res = evaluate_open_trade(
                trade=trade,
                denoms_payload=denoms,
                bar_idx=bar_idx,
                bars_df=bars_df,
                now_et=now_naive,
                session_date=session_date,
                classifier=self.classifier,
            )
            new_st = res['state']
            if new_st == 'EXCLUDED' or new_st not in VALID_STATES:
                continue
            if res.get('direction') is None or res.get('reason') == 'INVALID_TRADE_FIELDS':
                continue

            # J121 #5: never insert STALE rows outside LIVE sessions (EARLY_CLOSE, GAP, weekends, holidays)
            if new_st == 'STALE' and sess_state != 'LIVE':
                evaluated_open += 1
                self.last_eval_bar_ts.pop(sid, None)
                continue

            if new_st == 'NO_RISK':
                no_risk_open += 1
                self.last_eval_bar_ts.pop(sid, None)
            else:
                evaluated_open += 1
                if fresh and latest_bar_ts is not None:
                    self.last_eval_bar_ts[sid] = latest_bar_ts
                else:
                    self.last_eval_bar_ts.pop(sid, None)

            # Only emit state transitions
            if new_st != prev_st:
                eff_stop = float(res.get('stop_level') if res.get('stop_level') is not None else trade['stop_level'])
                latency_sec = (
                    round((now_naive - (res['last_bar_ts'] + dt.timedelta(minutes=1))).total_seconds(), 3)
                    if res.get('last_bar_ts') is not None
                    else None
                )
                meta_row = {
                    'setup_id': sid,
                    'order_placement_id': trade.get('order_placement_id'),
                    'position_slot': trade.get('position_slot'),
                    'setup_type': trade['setup_type'],
                    'unit_dir': res['unit_dir'],
                    'session_date': session_date,
                    'session_track': res['session_track'],
                    'direction': res['direction'],
                    'fill_ts': _to_naive_et(trade['fill_ts']),
                    'avg_fill_price': float(trade['avg_fill_price']),
                    'stop_level': eff_stop,
                    'risk_pts': float(res['risk_pts']),
                }
                self.watched_meta[sid] = meta_row
                self.insert_event({
                    **meta_row,
                    'fill_price': meta_row['avg_fill_price'],
                    'state': new_st,
                    'decision_minute': decision_minute,
                    'last_bar_ts': res.get('last_bar_ts'),
                    'crossing_bar_ts': res.get('crossing_bar_ts'),
                    'price_at_decision': res.get('price_at_decision'),
                    's_pts': res.get('s_pts'),
                    'd_pts': res.get('d_pts'),
                    'm_min': res.get('m_min'),
                    'denom_src': res.get('denom_src'),
                    'denom_n': res.get('denom_n'),
                    'sigma_elapsed': res.get('sigma_elapsed'),
                    'mfe_pts': res.get('mfe_pts'),
                    'mfe_r': res.get('mfe_r'),
                    'elapsed_min': res.get('elapsed_min'),
                    'stale_minutes': res.get('stale_minutes'),
                    'decision_latency_sec': latency_sec,
                    'reason': res.get('reason'),
                    'observed_at': now_naive,
                })
                if latency_sec is not None and new_st != 'STALE':
                    self.event_latencies_sec.append(float(latency_sec))
                    self.event_latencies_sec = self.event_latencies_sec[-500:]
                self.last_state[sid] = new_st
                if new_st == 'WOULD_CLOSE':
                    self.would_close_seen.add(sid)
                    log(
                        f"WOULD_CLOSE setup_id={sid} ({trade['setup_type']} {res['unit_dir']}) "
                        f"sigma={res['sigma_elapsed']:.2f} (S={res['s_pts']:.2f}/D={res['d_pts']:.2f}) "
                        f"mfe_r={res['mfe_r']:.3f} elapsed={res['elapsed_min']:.1f}m"
                    )
                elif new_st == 'MISSED_WHILE_STALE':
                    self.missed_while_stale_seen.add(sid)
                    log(
                        f"MISSED_WHILE_STALE setup_id={sid} ({trade['setup_type']} {res['unit_dir']}) "
                        f"crossing_bar={res.get('crossing_bar_ts')} cur_mfe_r={res.get('mfe_r')}"
                    )
                else:
                    log(f"STATE {sid} ({trade['setup_type']}): {prev_st} -> {new_st} ({res.get('reason')})")

        counts = self.query_blind_counts()
        state_lbl = ('LIVE' if fresh else 'STALE') if sess_state == 'LIVE' else sess_state
        open_watched = evaluated_open + no_risk_open
        hb = {
            'ok': True,
            'state': state_lbl,
            'sessionDate': session_date,
            'ts': now_et.isoformat(timespec='seconds'),
            'epochMs': int(time.time() * 1000),
            'pid': os.getpid(),
            'openWatched': open_watched,
            'evaluatedWatched': evaluated_open,
            'noRiskCount': no_risk_open,
            'tradesWatched': counts['trades_watched'],
            'wouldClose': counts['would_close'],
            'missedWhileStale': counts['missed_while_stale'],
            'staleMinutes': len(self.stale_minutes_seen),
            'lastBarTs': latest_bar_ts.isoformat(timespec='seconds') if latest_bar_ts else None,
            'barAgeMin': bar_age_min,
            'medianDecisionLatencySec': self._median_decision_latency(),
            'errors': self.errors,
            'errorWindowMin': ERROR_WINDOW_SEC // 60,
            'consecutiveErrors': self.consecutive_errors,
            'totalErrors': self.total_errors,
            'lastError': self.last_error,
            'lastErrorTs': self.last_error_ts,
        }
        VC.atomic_write_json(self.heartbeat_path, hb)
        self._write_counts_file(counts, hb)
        return hb

    def _write_counts_file(self, counts, hb):
        """Write strictly blind counts-only volClockLive block to public/forward_shadow_counts.json (cv-130)."""
        block = {
            'prereg': PREREG_PATH,
            'rule': RULE_NAME,
            'since': FORWARD_START,
            'trades_watched': int(counts['trades_watched']),
            'open_watched': int(hb['openWatched']),
            'would_close': int(counts['would_close']),
            'missed_while_stale': int(counts.get('missed_while_stale', 0)),
            'stale_minutes': int(hb['staleMinutes']),
            'no_denom_count': int(counts['no_denom_count']),
            'no_risk_count': int(hb.get('noRiskCount', 0)),
            'median_decision_latency_sec': hb.get('medianDecisionLatencySec'),
            'sessions': int(counts['sessions']),
            'target_exits': TARGET_EXITS,
            'last_heartbeat': hb['ts'],
            'state': hb['state'],
            'updated': hb['ts'],
        }
        VC.merge_forward_shadow_counts(self.counts_path, 'volClockLive', block)

    def run_forever(self, poll_sec=POLL_SEC):
        os.makedirs(STORE_DIR, exist_ok=True)
        lock_fh = open(os.path.join(STORE_DIR, '.lock'), 'w')
        try:
            fcntl.flock(lock_fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            log('another vol-clock-watcher is already running; exiting')
            return 0

        self.ensure_table_exists()
        self.hydrate_from_db()
        poll_sec = max(1, int(poll_sec))
        log(f'started pid={os.getpid()} poll_sec={poll_sec} hydrated={len(self.last_state)} would_close={len(self.would_close_seen)}')

        def _stop(_sig, _frm):
            self._running = False

        signal.signal(signal.SIGTERM, _stop)
        signal.signal(signal.SIGINT, _stop)

        while self._running:
            try:
                self.run_cycle()
            except Exception as ex:
                self.record_error(ex)
                log('CYCLE_ERROR', traceback.format_exc()[-400:])
                self._reset_conn()
                try:
                    VC.atomic_write_json(self.heartbeat_path, {
                        'ok': False,
                        'state': 'ERROR',
                        'ts': dt.datetime.now(VC.ET).isoformat(timespec='seconds'),
                        'epochMs': int(time.time() * 1000),
                        'pid': os.getpid(),
                        'errors': self.errors,
                        'errorWindowMin': ERROR_WINDOW_SEC // 60,
                        'consecutiveErrors': self.consecutive_errors,
                        'totalErrors': self.total_errors,
                        'lastError': self.last_error,
                        'lastErrorTs': self.last_error_ts,
                    })
                except Exception:
                    pass

            # Poll every `poll_sec` seconds (15s default, event-driven on latest bar advancing)
            now_s = time.time()
            next_tick = (int(now_s) // poll_sec + 1) * poll_sec
            sleep_s = max(1.0, next_tick - now_s)
            end_at = time.monotonic() + sleep_s
            while self._running and time.monotonic() < end_at:
                time.sleep(min(1.0, max(0.1, end_at - time.monotonic())))
        return 0


def main():
    ap = argparse.ArgumentParser(description='Live log-only volatility-clock (B_K20_M010) shadow watcher.')
    ap.add_argument('--once', action='store_true', help='Run a single cycle and exit')
    ap.add_argument('--dry-run', action='store_true', help='Do not write to vol_clock_shadow_events')
    ap.add_argument('--poll-sec', type=int, default=POLL_SEC, help='Polling interval in seconds (default: 15)')
    ap.add_argument('--offset-sec', type=int, default=None, help='Deprecated alias (ignored; polling is every --poll-sec)')
    ap.add_argument('--denoms', default=DENOMS_PATH, help='Path to vol_clock_denoms.json')
    ap.add_argument('--heartbeat', default=HEARTBEAT_PATH, help='Path to heartbeat JSON')
    ap.add_argument('--counts', default=COUNTS_PATH, help='Path to forward_shadow_counts.json')
    args = ap.parse_args()

    w = VolClockWatcher(
        denoms_path=args.denoms,
        heartbeat_path=args.heartbeat,
        counts_path=args.counts,
        dry_run=args.dry_run,
    )
    if args.once:
        if not args.dry_run:
            w.ensure_table_exists()
            w.hydrate_from_db()
        hb = w.run_cycle()
        print(json.dumps(hb, indent=2))
        return 0
    return w.run_forever(poll_sec=args.poll_sec)


if __name__ == '__main__':
    sys.exit(main())
