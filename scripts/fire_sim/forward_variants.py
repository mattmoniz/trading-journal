"""Nightly forward-only shadow & trade-management variant tracker for four frozen preregs:
  1. docs/LATER_ENTRY_SHADOW_PREREG_20261122.md (status FROZEN at ef7cfd6, F_date = 2026-11-23; Amendment A1):
     - AMT_TELL (RTH, TIMED_STOP_120M; population from amt_tell_trades for AMT_TELL_ORDERS.barRule/.book
       with order_state IN ('LINKED','LINKED_B','LINKED_C','SKIPPED_LONG_OFF')): LIVE_BASELINE (12.83 s) vs LATER_90 (90.0 s)
     - VACUUM_EXP (RTH + Globex, TIMED_VOLBAR_30): LIVE_BASELINE (11.63 s) vs LATER_60 (60.0 s)
  2. docs/TRUN_EXIT_PREREG_20261122.md (status FROZEN at ef7cfd6, F_date = 2026-11-23):
     - MARKET_MECHANICS STOP_TARGET_EXPIRY RTH 09:35-15:00 ET (56100 <= dec_sec <= 75600),
       excluding eval_head1.exclusions sessions:
       DESIGNED vs RUNNER_PLAIN vs RUNNER_SNAP on LIVE delay band with causal head1_range_expanding
       reading Head 1 forecasts from scratch/msm/live/<date>.jsonl.
  3. docs/VACUUM_TIGHT_STOP_SHADOW_PREREG_20261122.md (status FROZEN at 4c26ad2, F_date = 2026-11-23):
     - VACUUM_EXP_LONG / _SHORT (not _TURN_), RTH + Globex, TIMED_VOLBAR_30:
       BASE (designed stop, frozen lag 11.63 s, fills.live_band; reused from later_entry VACUUM_EXP LIVE_BASELINE)
       vs TIGHT_075 (stop distance x 0.75 from the same entry, floored at 1 tick = fills.TICK)
       via fire_sim.simulate_volbar_timed_fire (scripts/msm/fire_sim.py#L343-L346).
  4. docs/FSR_CONTANGO_SKIP_SHADOW_PREREG_20261123.md (status FROZEN at d076985, F_date = 2026-11-23, Register row 136):
     - FAILED_SWEEP_REVERSAL_* RTH fires (not *_SWEEP_REVERSAL_*_OVERNIGHT), session_date >= 2026-11-23,
       clean filters of leaderboard.load_clean_sim_data, with a fire_vx_tags row (UNKNOWN kept and counted):
       TAKE_ALL vs SKIP_CONTANGO on LIVE delay band with frozen lag scripts/lib/data/live_lag_frozen_20261122.json.

Incremental by session (watermark), idempotent, streams by session (hr-028).
Writes per-fire per-arm results to scratch/fire_sim/forward_variants.parquet and
BLIND counts-only progress to scratch/fire_sim/forward_variants_counts.json (zero P&L / means).

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/forward_variants.py
"""
import os
import sys
import json
import math
import time
import datetime
import argparse
import subprocess
import numpy as np
import pandas as pd
import pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
DATA_ROOT = (
    ROOT
    if os.path.exists(os.path.join(ROOT, 'scratch', 'msm', 'minutes'))
    else os.path.abspath(os.path.join(ROOT, '..', 'trading-journal'))
)

MSM_DIR = os.path.join(ROOT, 'scripts', 'msm')
SCRIPTS_DIR = os.path.join(ROOT, 'scripts')
for _p in (HERE, MSM_DIR, SCRIPTS_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import store
if not os.path.exists(store.TICKS) and os.path.exists(os.path.join(DATA_ROOT, 'scratch', 'msm', 'ticks')):
    store.TICKS = os.path.join(DATA_ROOT, 'scratch', 'msm', 'ticks')

import eval_head1 as E1
if not os.path.exists(os.path.join(E1.ROOT, 'scratch', 'msm', 'validation', 'NQ_ticks_vs_db.csv')) and os.path.exists(
    os.path.join(DATA_ROOT, 'scratch', 'msm', 'validation', 'NQ_ticks_vs_db.csv')
):
    E1.ROOT = DATA_ROOT

import leaderboard as LB
if not os.path.exists(os.path.join(LB.ROOT, 'node_modules')) and os.path.exists(os.path.join(DATA_ROOT, 'node_modules')):
    LB.ROOT = DATA_ROOT

from fills import Band, REALISTIC, TICK, live_band, resolve_live_delay
from fire_sim import (
    simulate_fire,
    simulate_runner_plain,
    simulate_runner_snap,
    simulate_volbar_timed_fire,
    session_close_sec,
)
from simulate_fires import (
    SEALED_START,
    SEALED_END,
    _ts_to_session_sec,
    load_lag_classification,
    simulate_fire_by_model,
    read_watermark,
    write_watermark,
)

SIM_VERSION = 'forward_variants_v1'
FORWARD_START = '2026-11-23'
READ_EARLIEST_DATE = '2027-01-08'

# Prereg identifiers
PREREG_LATER_ENTRY = 'later_entry'
PREREG_TRUN = 'trun'
PREREG_VACUUM_TIGHT_STOP = 'vacuum_tight_stop'
PREREG_FSR_CONTANGO = 'fsr_contango'

# Later-entry frozen constants (docs/LATER_ENTRY_SHADOW_PREREG_20261122.md sections 3 & 4 + Amendment A1)
AMT_TELL_SETUP_TYPES = ('AMT_TELL_LONG', 'AMT_TELL_SHORT')
AMT_TELL_INCLUDED_ORDER_STATES = ('LINKED', 'LINKED_B', 'LINKED_C', 'SKIPPED_LONG_OFF')
AMT_TELL_OVERRIDE_ORDER_STATES = ('LINKED_B', 'LINKED_C')
AMT_TELL_LIVE_LAG_S = 12.83   # live_lag.json 2026-11-22 (n=62, sidecar, fallback=false)
AMT_TELL_DELAYED_S = 90.0
VACUUM_EXP_SETUP_TYPES = ('VACUUM_EXP_LONG', 'VACUUM_EXP_SHORT')
VACUUM_EXP_LIVE_LAG_S = 11.63  # live_lag.json 2026-11-22 (n=128, sidecar, fallback=false)
VACUUM_EXP_DELAYED_S = 60.0

LATER_ENTRY_COHORTS = {
    'AMT_TELL': {
        'baseline_arm': 'LIVE_BASELINE',
        'baseline_delay_s': AMT_TELL_LIVE_LAG_S,
        'delayed_arm': 'LATER_90',
        'delayed_delay_s': AMT_TELL_DELAYED_S,
        'target_fires': 120,
        'target_days': 25,
        'fallback_fires': 60,
        'fallback_days': 20,
    },
    'VACUUM_EXP': {
        'baseline_arm': 'LIVE_BASELINE',
        'baseline_delay_s': VACUUM_EXP_LIVE_LAG_S,
        'delayed_arm': 'LATER_60',
        'delayed_delay_s': VACUUM_EXP_DELAYED_S,
        'target_fires': 200,
        'target_days': 25,
        'fallback_fires': 60,
        'fallback_days': 20,
    },
}

# T-run frozen constants (docs/TRUN_EXIT_PREREG_20261122.md sections 3, 4, 5, 6)
HEAD1_START_S = 56100.0  # 09:35:00 ET (scripts/msm/sidecar.py#L15)
HEAD1_END_S = 75600.0    # 15:00:00 ET (scripts/msm/sidecar.py#L15)
TRUN_COHORT = 'TRUN_RTH_MM'
TRUN_ARMS = ('DESIGNED', 'RUNNER_PLAIN', 'RUNNER_SNAP')

# VACUUM_EXP tight-stop frozen constants (docs/VACUUM_TIGHT_STOP_SHADOW_PREREG_20261122.md sections 3, 4, 5)
VACUUM_TIGHT_STOP_COHORT = 'VACUUM_EXP'
VACUUM_TIGHT_STOP_ARMS = ('BASE', 'TIGHT_075')
VACUUM_TIGHT_STOP_MULT = 0.75
VACUUM_TIGHT_STOP_TARGET_FIRES = 60
VACUUM_TIGHT_STOP_TARGET_NIGHTS = 20
VACUUM_TIGHT_STOP_CAP_SESSIONS = 60

# FAILED_SWEEP_REVERSAL contango-skip frozen constants (docs/FSR_CONTANGO_SKIP_SHADOW_PREREG_20261123.md sections 3, 4, 5, 6)
FSR_CONTANGO_COHORT = 'FAILED_SWEEP_REVERSAL'
FSR_CONTANGO_ARMS = ('TAKE_ALL', 'SKIP_CONTANGO')
FSR_CONTANGO_TARGET_FIRES = 150
FSR_CONTANGO_TARGET_DAYS = 40
FSR_CONTANGO_CAP_SESSIONS = 60
FSR_CONTANGO_LOOK1_FIRES = 50
FSR_CONTANGO_LOOK2_FIRES = 100

PARQUET_COLUMNS = [
    'prereg',
    'cohort',
    'arm',
    'id',
    'trade_date',
    'session_date',
    'fired_at',
    'expires_at',
    'setup_type',
    'origin_status',
    'direction',
    'session',
    'sim_exit_model',
    'delay_s',
    'vx_regime',
    'filled',
    'fill_mode',
    'outcome',
    'dollars',
    'entry',
    'exit',
    't_entry',
    't_exit',
    'mae_pts',
    'mfe_pts',
    't_touch',
    'runner_activated',
    'mtm_path_json',
    'sim_version',
    'simulated_at',
]

# Non-outcome columns read by build_blind_counts (structurally outcome-blind)
COUNT_COLUMNS = [
    'prereg',
    'cohort',
    'arm',
    'id',
    'session_date',
    'direction',
    'session',
    'vx_regime',
    'filled',
    'runner_activated',
    't_touch',
]


def _empty_parquet_df():
    dtypes = {
        'prereg': 'object',
        'cohort': 'object',
        'arm': 'object',
        'id': 'int64',
        'trade_date': 'object',
        'session_date': 'object',
        'fired_at': 'object',
        'expires_at': 'object',
        'setup_type': 'object',
        'origin_status': 'object',
        'direction': 'object',
        'session': 'object',
        'sim_exit_model': 'object',
        'delay_s': 'float64',
        'vx_regime': 'object',
        'filled': 'bool',
        'fill_mode': 'object',
        'outcome': 'object',
        'dollars': 'float64',
        'entry': 'float64',
        'exit': 'float64',
        't_entry': 'float64',
        't_exit': 'float64',
        'mae_pts': 'float64',
        'mfe_pts': 'float64',
        't_touch': 'float64',
        'runner_activated': 'bool',
        'mtm_path_json': 'object',
        'sim_version': 'object',
        'simulated_at': 'object',
    }
    return pd.DataFrame({c: pd.Series(dtype=dt) for c, dt in dtypes.items()})[PARQUET_COLUMNS]


def _assert_no_sealed(dates_iter, label='input'):
    s = pd.Series(list(dates_iter), dtype=str)
    bad = s[(s >= SEALED_START) & (s <= SEALED_END)]
    if len(bad) > 0:
        raise RuntimeError(f'Sealed window violation ({SEALED_START}..{SEALED_END}) in {label}: {len(bad)} rows')


def load_amt_tell_orders_config():
    """Load AMT_TELL_ORDERS config (barRule, book, expiresAtET, t1PlaceholderDist) from server/services/amtTellOrders.js."""
    cfg_root = ROOT if os.path.exists(os.path.join(ROOT, 'node_modules')) else DATA_ROOT
    js = (
        "import { AMT_TELL_ORDERS } from './server/services/amtTellOrders.js';"
        "console.log(JSON.stringify({"
        "barRule: AMT_TELL_ORDERS.barRule,"
        "book: AMT_TELL_ORDERS.book,"
        "expiresAtET: AMT_TELL_ORDERS.expiresAtET,"
        "t1PlaceholderDist: AMT_TELL_ORDERS.t1PlaceholderDist"
        "}));"
    )
    r = subprocess.run(['node', '--input-type=module', '-e', js], capture_output=True, text=True, cwd=cfg_root)
    if r.returncode != 0:
        raise RuntimeError(f'Failed to load AMT_TELL_ORDERS config: {r.stderr or r.stdout}')
    return json.loads(r.stdout.strip().splitlines()[-1])


def _session_date_from_ts(ts_str, fallback=None):
    """Derive CME/NQ session_date ('YYYY-MM-DD') from naive ET timestamp string (matches extract_fires.mjs)."""
    if ts_str is None or (isinstance(ts_str, float) and math.isnan(ts_str)):
        return str(fallback) if fallback is not None else None
    s = str(ts_str).strip()
    if len(s) < 13:
        return str(fallback) if fallback is not None else (s[:10] if len(s) >= 10 else None)
    date_part = s[:10]
    hour = int(s[11:13])
    if hour >= 18:
        return (datetime.date.fromisoformat(date_part) + datetime.timedelta(days=1)).isoformat()
    return date_part


def _session_kind_from_ts(ts_str):
    """Return 'RTH' for [09:30, 16:00) ET, else 'GLOBEX' (matches extract_fires.mjs)."""
    s = str(ts_str).strip()
    hm = int(s[11:13]) * 60 + int(s[14:16])
    return 'RTH' if (570 <= hm < 960) else 'GLOBEX'


def load_amt_tell_trades_db(forward_start, amt_tell_cfg):
    """Read-only SELECT of AMT_TELL candidate tells from amt_tell_trades + linked active_setups (ZERO outcomes)."""
    from ml_meta_labeling.db import get_connection
    min_trade_date = (datetime.date.fromisoformat(str(forward_start)) - datetime.timedelta(days=1)).isoformat()
    if min_trade_date <= SEALED_END:
        raise RuntimeError(f'Refusing sealed/pre-sealed amt_tell_trades query date {min_trade_date}')
    conn = get_connection()
    try:
        conn.set_session(readonly=True)
        with conn.cursor() as cur:
            cur.execute(
                """SELECT
                     t.id,
                     t.trade_date::text AS trade_date,
                     t.bar_rule,
                     t.book,
                     t.direction AS tell_direction,
                     t.fired_at::text AS tell_fired_at,
                     t.entry_at::text AS entry_at,
                     t.entry_price::float AS tell_entry_price,
                     t.stop_price::float AS tell_stop_price,
                     t.order_state,
                     t.active_setup_id,
                     a.setup_type AS a_setup_type,
                     a.origin_status AS a_origin_status,
                     a.stop_level::float AS a_stop_level,
                     a.expires_at::text AS a_expires_at
                   FROM amt_tell_trades t
                   LEFT JOIN active_setups a ON a.id = t.active_setup_id
                   WHERE t.bar_rule = %s
                     AND t.book = %s
                     AND t.trade_date >= %s::date
                     AND t.order_state IN ('LINKED', 'LINKED_B', 'LINKED_C', 'SKIPPED_LONG_OFF')
                   ORDER BY COALESCE(t.entry_at, t.fired_at), t.id""",
                (str(amt_tell_cfg['barRule']), str(amt_tell_cfg['book']), min_trade_date),
            )
            cols = [d[0] for d in cur.description]
            return [dict(zip(cols, row)) for row in cur.fetchall()]
    finally:
        conn.close()


def prepare_amt_tell_candidates(raw_rows, forward_start, amt_tell_cfg):
    """Filter and normalize amt_tell_trades rows per Amendment A1 of LATER_ENTRY_SHADOW_PREREG_20261122.md."""
    cols = [
        'id', 'trade_date', 'session_date', 'fired_at', 'expires_at', 'setup_type',
        'origin_status', 'direction', 'is_long', 'session', 'sim_exit_model',
        'entry_zone_low', 'entry_zone_high', 'stop_level', 't1_level',
    ]
    if not raw_rows:
        return pd.DataFrame(columns=cols)

    want_rule = str(amt_tell_cfg['barRule'])
    want_book = str(amt_tell_cfg['book'])
    expires_et = str(amt_tell_cfg.get('expiresAtET') or '15:57:00')
    t1_dist = float(amt_tell_cfg.get('t1PlaceholderDist') or 5000.0)

    out = []
    seen_dates = []
    for raw in raw_rows:
        td = raw.get('trade_date')
        if td is not None:
            seen_dates.append(str(td))
        if raw.get('bar_rule') is not None and str(raw['bar_rule']) != want_rule:
            continue
        if raw.get('book') is not None and str(raw['book']) != want_book:
            continue

        order_state = raw.get('order_state')
        if order_state not in AMT_TELL_INCLUDED_ORDER_STATES:
            continue

        entry_ts = raw.get('entry_at') or raw.get('tell_fired_at') or raw.get('fired_at')
        if entry_ts is None:
            continue
        fired_at = str(entry_ts)
        session_date = _session_date_from_ts(fired_at, fallback=td)
        if session_date is None:
            continue
        seen_dates.append(session_date)
        if str(session_date) < str(forward_start):
            continue

        session = _session_kind_from_ts(fired_at)
        if session != 'RTH':
            continue

        entry_px = raw.get('tell_entry_price')
        if entry_px is None:
            entry_px = raw.get('entry_price')
        if entry_px is None or not math.isfinite(float(entry_px)):
            continue
        entry_px_f = float(entry_px)

        if order_state in AMT_TELL_OVERRIDE_ORDER_STATES:
            a_st = raw.get('a_setup_type')
            a_stop = raw.get('a_stop_level')
            if a_st not in AMT_TELL_SETUP_TYPES or a_stop is None or not math.isfinite(float(a_stop)):
                continue
            setup_type = str(a_st)
            is_long = 1 if setup_type == 'AMT_TELL_LONG' else 0
            stop_level = float(a_stop)
        else:
            t_dir = raw.get('tell_direction')
            if t_dir is None:
                t_dir = raw.get('direction')
            if t_dir is None or int(t_dir) not in (1, -1):
                continue
            is_long = 1 if int(t_dir) == 1 else 0
            setup_type = 'AMT_TELL_LONG' if is_long == 1 else 'AMT_TELL_SHORT'
            t_stop = raw.get('tell_stop_price')
            if t_stop is None:
                t_stop = raw.get('stop_price')
            if t_stop is None or not math.isfinite(float(t_stop)):
                continue
            stop_level = float(t_stop)

        side = 1 if is_long == 1 else -1
        trade_date_str = str(td) if td is not None else str(session_date)
        expires_at = str(raw['a_expires_at']) if raw.get('a_expires_at') else f'{trade_date_str} {expires_et}'
        origin_status = (
            'SHADOW'
            if order_state == 'SKIPPED_LONG_OFF'
            else (str(raw['a_origin_status']) if raw.get('a_origin_status') else 'ACTIVE')
        )

        out.append({
            'id': int(raw['id']),
            'trade_date': trade_date_str,
            'session_date': str(session_date),
            'fired_at': fired_at,
            'expires_at': expires_at,
            'setup_type': setup_type,
            'origin_status': origin_status,
            'direction': 'LONG' if is_long == 1 else 'SHORT',
            'is_long': is_long,
            'session': session,
            'sim_exit_model': 'TIMED_STOP_120M',
            'entry_zone_low': entry_px_f,
            'entry_zone_high': entry_px_f,
            'stop_level': stop_level,
            't1_level': entry_px_f + side * t1_dist,
        })

    if seen_dates:
        _assert_no_sealed(seen_dates, label='amt_tell_trades')
    return pd.DataFrame(out, columns=cols) if out else pd.DataFrame(columns=cols)


def load_vacuum_skipped_db(forward_start):
    """Read-only SELECT of taken vacuum_live_events lacking an active_setups row (ZERO outcomes)."""
    from ml_meta_labeling.db import get_connection
    min_trade_date = (datetime.date.fromisoformat(str(forward_start)) - datetime.timedelta(days=1)).isoformat()
    if min_trade_date <= SEALED_END:
        raise RuntimeError(f'Refusing sealed/pre-sealed vacuum_live_events query date {min_trade_date}')
    conn = get_connection()
    try:
        conn.set_session(readonly=True)
        with conn.cursor() as cur:
            cur.execute(
                """SELECT
                     v.id,
                     v.trade_date::text AS trade_date,
                     v.fired_at::text AS fired_at,
                     v.taken,
                     v.active_setup_id,
                     a.id AS joined_setup_id
                   FROM vacuum_live_events v
                   LEFT JOIN active_setups a ON a.id = v.active_setup_id
                   WHERE v.trade_date >= %s::date
                     AND v.taken = TRUE
                     AND (v.active_setup_id IS NULL OR a.id IS NULL)
                   ORDER BY v.fired_at, v.id""",
                (min_trade_date,),
            )
            cols = [d[0] for d in cur.description]
            return [dict(zip(cols, row)) for row in cur.fetchall()]
    finally:
        conn.close()


def load_fire_vx_tags_db(setup_ids):
    """Read-only SELECT of (setup_id, regime) from fire_vx_tags for non-sealed candidate setup IDs (ZERO outcomes)."""
    ids = sorted({int(x) for x in setup_ids if x is not None})
    if not ids:
        return {}
    from ml_meta_labeling.db import get_connection
    conn = get_connection()
    try:
        conn.set_session(readonly=True)
        with conn.cursor() as cur:
            cur.execute(
                """SELECT setup_id, regime
                   FROM fire_vx_tags
                   WHERE setup_id = ANY(%s)""",
                (ids,),
            )
            return {
                int(sid): (str(reg).strip().upper() if reg is not None and str(reg).strip() else 'UNKNOWN')
                for sid, reg in cur.fetchall()
            }
    finally:
        conn.close()


def count_vacuum_skipped(raw_rows, forward_start, now_utc_us):
    """Count taken vacuum_live_events with no active_setups row on ended sessions >= forward_start."""
    if not raw_rows:
        return 0, 0
    seen_dates = []
    kept_sessions = []
    for raw in raw_rows:
        td = raw.get('trade_date')
        if td is not None:
            seen_dates.append(str(td))
        if raw.get('taken') is False:
            continue
        if raw.get('active_setup_id') is not None and raw.get('joined_setup_id') is not None:
            continue
        sess_date = _session_date_from_ts(raw.get('fired_at'), fallback=td)
        if sess_date is None:
            continue
        seen_dates.append(sess_date)
        if str(sess_date) < str(forward_start):
            continue
        if now_utc_us < store.session_close_utc_us(sess_date):
            continue
        kept_sessions.append(str(sess_date))
    if seen_dates:
        _assert_no_sealed(seen_dates, label='vacuum_live_events')
    return int(len(kept_sessions)), int(len(set(kept_sessions)))


def load_head1_forecasts(jsonl_path, expected_date=None):
    """Load Head 1 causal minute forecasts {minute_sec: forecast_range_pts} from scratch/msm/live/<date>.jsonl.

    Missing file or invalid/NaN entries are omitted (missing -> normal exit per TRUN_EXIT_PREREG section 4).
    """
    if not jsonl_path or not os.path.exists(jsonl_path):
        return {}
    forecasts = {}
    with open(jsonl_path, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if expected_date is not None and rec.get('date') is not None:
                if str(rec.get('date')) != str(expected_date):
                    continue
            dec_sec = rec.get('dec_sec')
            fc = rec.get('forecast_range_pts')
            if dec_sec is None or fc is None:
                continue
            try:
                sec_f = float(dec_sec)
                fc_f = float(fc)
            except (TypeError, ValueError):
                continue
            if not (math.isfinite(sec_f) and math.isfinite(fc_f)):
                continue
            m_sec = int(math.floor(sec_f / 60.0) * 60)
            if m_sec not in forecasts:
                forecasts[m_sec] = fc_f
    return forecasts


def make_head1_range_expanding(t_dec, forecasts):
    """Build the frozen causal predicate head1_range_expanding(sec_to_touch, px_to_touch, t_touch).

    Spec: docs/TRUN_EXIT_PREREG_20261122.md section 4 (cv-118 causal, hr-003 no static thresholds):
      - m_fire = floor(t_dec / 60) * 60, m_touch = floor(t_touch / 60) * 60
      - Return False if m_touch <= m_fire or m_touch > 75600 or m_fire < 56100
      - Return False if either forecast_range_pts(m_fire) or forecast_range_pts(m_touch) is missing/NaN
      - Strictly restricts forecast lookup to dec_sec <= t_touch so future forecast rows are ignored.
      - Otherwise return forecast_range_pts(m_touch) > forecast_range_pts(m_fire).
    """
    m_fire = int(math.floor(float(t_dec) / 60.0) * 60)

    def head1_range_expanding(sec_to_touch, px_to_touch, t_touch):
        t_t = float(t_touch)
        if not math.isfinite(t_t):
            return False
        if sec_to_touch is not None and len(sec_to_touch) > 0:
            if float(np.max(sec_to_touch)) > t_t + 1e-9:
                raise AssertionError(f'Causal violation: sec_to_touch max {float(np.max(sec_to_touch))} > t_touch {t_t}')

        m_touch = int(math.floor(t_t / 60.0) * 60)
        if m_touch <= m_fire or m_touch > int(HEAD1_END_S) or m_fire < int(HEAD1_START_S):
            return False

        # Strict causal prefix (cv-118): never inspect forecasts logged after t_touch
        causal_fc = {int(k): v for k, v in forecasts.items() if float(k) <= t_t}
        fc_fire = causal_fc.get(m_fire)
        fc_touch = causal_fc.get(m_touch)
        if fc_fire is None or fc_touch is None:
            return False
        try:
            ff = float(fc_fire)
            ft = float(fc_touch)
        except (TypeError, ValueError):
            return False
        if not (math.isfinite(ff) and math.isfinite(ft)):
            return False
        return bool(ft > ff)

    return head1_range_expanding


def select_later_entry_cohort(setup_type, session, sim_exit_model):
    """Classify a clean fire into LATER_ENTRY cohort ('AMT_TELL', 'VACUUM_EXP', or None) per prereg section 3."""
    st = str(setup_type)
    ses = str(session)
    model = str(sim_exit_model)
    if st in AMT_TELL_SETUP_TYPES and ses == 'RTH' and model in ('TIMED_STOP_120M', 'TELL_DETECTOR_EXIT'):   # renamed 2026-11-26 (sim-fidelity fix)
        return 'AMT_TELL'
    if st in VACUUM_EXP_SETUP_TYPES and ses in ('RTH', 'GLOBEX') and model == 'TIMED_VOLBAR_30':
        return 'VACUUM_EXP'
    return None


def is_trun_eligible(kind, session, sim_exit_model, t_dec, session_date, excluded_dates):
    """Return True iff fire belongs to T-run population per TRUN_EXIT_PREREG_20261122.md section 3."""
    if str(kind) != 'MARKET_MECHANICS':
        return False
    if str(sim_exit_model) != 'STOP_TARGET_EXPIRY':
        return False
    if str(session) != 'RTH':
        return False
    if not (HEAD1_START_S <= float(t_dec) <= HEAD1_END_S):
        return False
    if str(session_date) in excluded_dates:
        return False
    return True


def is_vacuum_tight_stop_eligible(setup_type, session, sim_exit_model):
    """Return True iff fire belongs to VACUUM_EXP tight-stop population per VACUUM_TIGHT_STOP_SHADOW_PREREG_20261122.md section 3."""
    return (
        str(setup_type) in VACUUM_EXP_SETUP_TYPES
        and str(session) in ('RTH', 'GLOBEX')
        and str(sim_exit_model) == 'TIMED_VOLBAR_30'
    )


def is_fsr_contango_eligible(setup_type, session):
    """Return True iff fire belongs to FAILED_SWEEP_REVERSAL contango-skip population per FSR_CONTANGO_SKIP_SHADOW_PREREG_20261123.md section 3."""
    st = str(setup_type or '')
    return (
        st.startswith('FAILED_SWEEP_REVERSAL_')
        and 'OVERNIGHT' not in st
        and str(session) == 'RTH'
    )


def compute_tight_stop(entry, stop_designed, side, mult=VACUUM_TIGHT_STOP_MULT, min_dist=TICK):
    """Return tightened stop at mult * stop distance from entry, floored at min_dist (1 tick) from entry."""
    s = 1 if int(side) > 0 else -1
    orig_dist = max(0.0, s * (float(entry) - float(stop_designed)))
    tight_dist = max(float(min_dist), float(mult) * orig_dist)
    return float(entry) - s * tight_dist


def _simulate_volbar_30_arm(sec, px, size, t_dec, t_close, side, entry_lo, entry_hi, stop, band, rth):
    """Simulate one TIMED_VOLBAR_30 arm via fire_sim.simulate_volbar_timed_fire (scripts/msm/fire_sim.py#L343-L346)."""
    return simulate_volbar_timed_fire(
        sec, px, size, t_dec, t_close, side,
        float(entry_lo), float(entry_hi), float(stop),
        band, vol_per_bar=500, hold_bars=30, rth=rth,
    )


def _has_valid_geometry(r):
    return (
        pd.notna(r.entry_zone_low)
        and pd.notna(r.entry_zone_high)
        and pd.notna(r.stop_level)
        and pd.notna(r.t1_level)
        and pd.notna(r.expires_at)
        and pd.notna(r.is_long)
        and float(r.entry_zone_low) <= float(r.entry_zone_high)
    )


def _format_variant_row(r, prereg, cohort, arm, delay_s, res, now_iso, vx_regime=None):
    t_touch = res.get('t_touch', np.nan)
    mtm = res.get('mtm_path')
    mtm_json = json.dumps([[round(float(t), 3), round(float(p), 4)] for t, p in mtm]) if mtm is not None else None
    return {
        'prereg': prereg,
        'cohort': cohort,
        'arm': arm,
        'id': int(r.id),
        'trade_date': str(r.trade_date),
        'session_date': str(r.session_date),
        'fired_at': str(r.fired_at),
        'expires_at': str(r.expires_at) if pd.notna(r.expires_at) else None,
        'setup_type': str(r.setup_type),
        'origin_status': str(r.origin_status),
        'direction': str(r.direction) if pd.notna(r.direction) else None,
        'session': str(r.session),
        'sim_exit_model': str(r.sim_exit_model),
        'delay_s': float(delay_s),
        'vx_regime': str(vx_regime) if vx_regime is not None else None,
        'filled': bool(res['filled']),
        'fill_mode': str(res['fill_mode']),
        'outcome': str(res['outcome']),
        'dollars': float(res['dollars']),
        'entry': float(res['entry']) if np.isfinite(res['entry']) else np.nan,
        'exit': float(res['exit']) if np.isfinite(res['exit']) else np.nan,
        't_entry': float(res['t_entry']) if np.isfinite(res['t_entry']) else np.nan,
        't_exit': float(res['t_exit']) if np.isfinite(res['t_exit']) else np.nan,
        'mae_pts': float(res['mae_pts']),
        'mfe_pts': float(res['mfe_pts']),
        't_touch': float(t_touch) if (t_touch is not None and np.isfinite(t_touch)) else np.nan,
        'runner_activated': bool(res.get('runner_activated', False)),
        'mtm_path_json': mtm_json,
        'sim_version': SIM_VERSION,
        'simulated_at': now_iso,
    }


def simulate_later_entry_fire(sec, px, size, r, open_us, sess_close_s, cohort, now_iso, base_res=None):
    """Simulate baseline (live_band) vs delayed arm for one LATER_ENTRY fire (prereg section 4)."""
    cfg = LATER_ENTRY_COHORTS[cohort]
    t_dec = _ts_to_session_sec(r.fired_at, open_us)
    t_exp = _ts_to_session_sec(r.expires_at, open_us)
    rth = (str(r.session) == 'RTH')
    t_close = min(t_exp, float(store.RTH_CLOSE_S)) if rth else min(t_exp, float(sess_close_s))
    side = 1 if int(r.is_long) == 1 else -1
    exit_model = str(r.sim_exit_model)

    band_base = live_band(cfg['baseline_delay_s'])
    band_delay = Band(
        cfg['delayed_arm'],
        float(cfg['delayed_delay_s']),
        REALISTIC.slip_ticks_rth,
        REALISTIC.slip_ticks_gbx,
        REALISTIC.through_ticks,
    )

    out = []
    for arm_name, band in ((cfg['baseline_arm'], band_base), (cfg['delayed_arm'], band_delay)):
        if arm_name == cfg['baseline_arm'] and base_res is not None:
            res = base_res
        elif exit_model == 'TIMED_VOLBAR_30':
            res = _simulate_volbar_30_arm(
                sec, px, size, t_dec, t_close, side,
                r.entry_zone_low, r.entry_zone_high, r.stop_level, band, rth,
            )
        else:
            res = simulate_fire_by_model(
                sec, px, size, t_dec, t_close, side,
                float(r.entry_zone_low), float(r.entry_zone_high),
                float(r.stop_level), float(r.t1_level),
                band, exit_model, rth=rth,
            )
        out.append(_format_variant_row(r, PREREG_LATER_ENTRY, cohort, arm_name, band.delay_s, res, now_iso))
    return out


def simulate_vacuum_tight_stop_fire(sec, px, size, r, open_us, sess_close_s, now_iso, base_res=None):
    """Simulate BASE vs TIGHT_075 for one VACUUM_EXP fire per VACUUM_TIGHT_STOP_SHADOW_PREREG_20261122.md sections 3 & 4."""
    t_dec = _ts_to_session_sec(r.fired_at, open_us)
    t_exp = _ts_to_session_sec(r.expires_at, open_us)
    rth = (str(r.session) == 'RTH')
    t_close = min(t_exp, float(store.RTH_CLOSE_S)) if rth else min(t_exp, float(sess_close_s))
    side = 1 if int(r.is_long) == 1 else -1
    stop_designed = float(r.stop_level)
    band_base = live_band(VACUUM_EXP_LIVE_LAG_S)

    res_base = base_res if base_res is not None else _simulate_volbar_30_arm(
        sec, px, size, t_dec, t_close, side,
        r.entry_zone_low, r.entry_zone_high, stop_designed, band_base, rth,
    )
    if res_base['filled'] and np.isfinite(res_base['entry']):
        tight_stop = compute_tight_stop(res_base['entry'], stop_designed, side)
    else:
        tight_stop = stop_designed
    res_tight = _simulate_volbar_30_arm(
        sec, px, size, t_dec, t_close, side,
        r.entry_zone_low, r.entry_zone_high, tight_stop, band_base, rth,
    )

    return [
        _format_variant_row(r, PREREG_VACUUM_TIGHT_STOP, VACUUM_TIGHT_STOP_COHORT, 'BASE', band_base.delay_s, res_base, now_iso),
        _format_variant_row(r, PREREG_VACUUM_TIGHT_STOP, VACUUM_TIGHT_STOP_COHORT, 'TIGHT_075', band_base.delay_s, res_tight, now_iso),
    ]


def simulate_trun_fire(sec, px, r, open_us, live_delay_s, forecasts, now_iso):
    """Simulate DESIGNED, RUNNER_PLAIN, and RUNNER_SNAP for one T-run fire (prereg sections 4 & 5)."""
    t_dec = _ts_to_session_sec(r.fired_at, open_us)
    t_exp = _ts_to_session_sec(r.expires_at, open_us)
    t_close = min(t_exp, float(store.RTH_CLOSE_S))
    side = 1 if int(r.is_long) == 1 else -1
    band = live_band(live_delay_s)
    pred = make_head1_range_expanding(t_dec, forecasts)

    entry_lo = float(r.entry_zone_low)
    entry_hi = float(r.entry_zone_high)
    stop = float(r.stop_level)
    t1 = float(r.t1_level)

    res_des = simulate_fire(sec, px, t_dec, t_close, side, entry_lo, entry_hi, stop, t1, band, rth=True, return_mtm=True)
    res_pln = simulate_runner_plain(
        sec, px, t_dec, t_close, side, entry_lo, entry_hi, stop, t1, band,
        predicate=pred, runner_target=None, rth=True, return_mtm=True,
    )
    res_snp = simulate_runner_snap(
        sec, px, t_dec, t_close, side, entry_lo, entry_hi, stop, t1, band,
        predicate=pred, runner_target=None, snap_level=None, rth=True, return_mtm=True,
    )

    return [
        _format_variant_row(r, PREREG_TRUN, TRUN_COHORT, 'DESIGNED', band.delay_s, res_des, now_iso),
        _format_variant_row(r, PREREG_TRUN, TRUN_COHORT, 'RUNNER_PLAIN', band.delay_s, res_pln, now_iso),
        _format_variant_row(r, PREREG_TRUN, TRUN_COHORT, 'RUNNER_SNAP', band.delay_s, res_snp, now_iso),
    ]


def simulate_fsr_contango_fire(sec, px, size, r, open_us, sess_close_s, live_delay_s, vx_regime, now_iso):
    """Simulate TAKE_ALL vs SKIP_CONTANGO for one FAILED_SWEEP_REVERSAL RTH fire
    per docs/FSR_CONTANGO_SKIP_SHADOW_PREREG_20261123.md sections 3 & 4.
    """
    t_dec = _ts_to_session_sec(r.fired_at, open_us)
    t_exp = _ts_to_session_sec(r.expires_at, open_us)
    rth = (str(r.session) == 'RTH')
    t_close = min(t_exp, float(store.RTH_CLOSE_S)) if rth else min(t_exp, float(sess_close_s))
    side = 1 if int(r.is_long) == 1 else -1
    exit_model = str(r.sim_exit_model)
    band = live_band(live_delay_s)

    res_take = simulate_fire_by_model(
        sec, px, size, t_dec, t_close, side,
        float(r.entry_zone_low), float(r.entry_zone_high),
        float(r.stop_level), float(r.t1_level),
        band, exit_model, rth=rth,
    )
    regime_norm = str(vx_regime).strip().upper() if (vx_regime is not None and str(vx_regime).strip()) else 'UNKNOWN'
    if regime_norm == 'CONTANGO':
        res_skip = {
            'filled': False,
            'fill_mode': 'SKIPPED_CONTANGO',
            'outcome': 'SKIPPED_CONTANGO',
            'dollars': 0.0,
            'entry': np.nan,
            'exit': np.nan,
            't_entry': np.nan,
            't_exit': np.nan,
            'mae_pts': 0.0,
            'mfe_pts': 0.0,
        }
    else:
        res_skip = res_take

    return [
        _format_variant_row(r, PREREG_FSR_CONTANGO, FSR_CONTANGO_COHORT, 'TAKE_ALL', band.delay_s, res_take, now_iso, vx_regime=regime_norm),
        _format_variant_row(r, PREREG_FSR_CONTANGO, FSR_CONTANGO_COHORT, 'SKIP_CONTANGO', band.delay_s, res_skip, now_iso, vx_regime=regime_norm),
    ]


def _load_exclusions(minutes_path):
    if not minutes_path or not os.path.exists(minutes_path):
        return set()
    mn = pd.read_parquet(minutes_path)
    bad, unsafe, roll, thin = E1.exclusions(mn)
    return bad | unsafe | roll | thin


def _count_trading_sessions(forward_start, watermark, excluded_dates=None):
    if not watermark or str(watermark) < str(forward_start):
        return 0, 0
    days = store.trading_days(str(forward_start), str(watermark))
    excl = excluded_dates or set()
    clean_rth = [d for d in days if d not in excl]
    return len(days), len(clean_rth)


def _arm_counts(sub):
    n = int(len(sub))
    if n == 0:
        return {'fires': 0, 'days': 0, 'filled': 0, 'unfilled': 0, 't1_touches': 0, 'activated_runners': 0}
    n_filled = int(sub['filled'].astype(bool).sum())
    n_touches = int(sub['t_touch'].notna().sum()) if 't_touch' in sub.columns else 0
    n_act = int(sub['runner_activated'].astype(bool).sum()) if 'runner_activated' in sub.columns else 0
    return {
        'fires': n,
        'days': int(sub['session_date'].nunique()),
        'filled': n_filled,
        'unfilled': n - n_filled,
        't1_touches': n_touches,
        'activated_runners': n_act,
    }


def _direction_arm_counts(c_df, arm_names, base_arm):
    """Build blind LONG / SHORT / pooled arm counts for a two-arm cohort."""
    out = {}
    has_dir = len(c_df) > 0 and 'direction' in c_df.columns
    splits = (
        ('LONG', c_df[c_df['direction'] == 'LONG'] if has_dir else c_df.iloc[0:0]),
        ('SHORT', c_df[c_df['direction'] == 'SHORT'] if has_dir else c_df.iloc[0:0]),
        ('pooled', c_df),
    )
    for label, sub in splits:
        arms_dir = {}
        for arm in arm_names:
            a_df = sub[sub['arm'] == arm] if len(sub) else sub
            ac = _arm_counts(a_df)
            arms_dir[arm] = {
                'fires': ac['fires'],
                'days': ac['days'],
                'filled': ac['filled'],
                'unfilled': ac['unfilled'],
                'activated_runners': ac['activated_runners'],
            }
        base_ac = arms_dir[base_arm]
        out[label] = {
            'fires': base_ac['fires'],
            'days': base_ac['days'],
            'arms': arms_dir,
        }
    return out


def _later_entry_direction_counts(c_df, cfg):
    """Build blind LONG / SHORT / pooled arm counts for a later-entry cohort."""
    return _direction_arm_counts(c_df, (cfg['baseline_arm'], cfg['delayed_arm']), cfg['baseline_arm'])


def _vacuum_tight_session_counts(vt_df):
    """Build blind per-session (GLOBEX / RTH) LONG / SHORT / pooled counts for VACUUM_EXP tight-stop."""
    has_sess = len(vt_df) > 0 and 'session' in vt_df.columns
    out = {}
    for sess_name, day_key, target_d_key, prog_d_key in (
        ('GLOBEX', 'nights', 'target_nights', 'nights_progress'),
        ('RTH', 'days', 'target_days', 'days_progress'),
    ):
        s_df = vt_df[vt_df['session'] == sess_name] if has_sess else vt_df.iloc[0:0]
        by_dir = _direction_arm_counts(s_df, VACUUM_TIGHT_STOP_ARMS, 'BASE')
        n_fires = by_dir['pooled']['fires']
        n_days = by_dir['pooled']['days']
        out[sess_name] = {
            'fires': n_fires,
            day_key: n_days,
            'arms': by_dir['pooled']['arms'],
            'by_direction': by_dir,
            'progress': {
                'fires': n_fires,
                'target_fires': VACUUM_TIGHT_STOP_TARGET_FIRES,
                'fires_progress': f'{n_fires} / {VACUUM_TIGHT_STOP_TARGET_FIRES}',
                day_key: n_days,
                target_d_key: VACUUM_TIGHT_STOP_TARGET_NIGHTS,
                prog_d_key: f'{n_days} / {VACUUM_TIGHT_STOP_TARGET_NIGHTS}',
                'trigger_met': bool(
                    n_fires >= VACUUM_TIGHT_STOP_TARGET_FIRES
                    and n_days >= VACUUM_TIGHT_STOP_TARGET_NIGHTS
                ),
            },
        }
    return out


def _fsr_contango_direction_counts(fsr_df):
    """Build blind LONG / SHORT / pooled counts (including contango_tagged / skipped / UNKNOWN) for fsr_contango."""
    out = {}
    has_dir = len(fsr_df) > 0 and 'direction' in fsr_df.columns
    splits = (
        ('LONG', fsr_df[fsr_df['direction'] == 'LONG'] if has_dir else fsr_df.iloc[0:0]),
        ('SHORT', fsr_df[fsr_df['direction'] == 'SHORT'] if has_dir else fsr_df.iloc[0:0]),
        ('pooled', fsr_df),
    )
    for label, sub in splits:
        take_df = sub[sub['arm'] == 'TAKE_ALL'] if len(sub) else sub
        if len(take_df) > 0 and 'vx_regime' in take_df.columns:
            reg_s = take_df['vx_regime'].fillna('UNKNOWN').astype(str).str.strip().str.upper()
            n_contango = int((reg_s == 'CONTANGO').sum())
            n_unknown = int((reg_s == 'UNKNOWN').sum())
            n_stress = int((reg_s == 'STRESS').sum())
            n_neutral = int((reg_s == 'NEUTRAL').sum())
        else:
            n_contango = n_unknown = n_stress = n_neutral = 0

        arms_dir = {}
        for arm in FSR_CONTANGO_ARMS:
            a_df = sub[sub['arm'] == arm] if len(sub) else sub
            ac = _arm_counts(a_df)
            arms_dir[arm] = {
                'fires': ac['fires'],
                'days': ac['days'],
                'filled': ac['filled'],
                'unfilled': ac['unfilled'],
                'skipped': n_contango if arm == 'SKIP_CONTANGO' else 0,
                'activated_runners': ac['activated_runners'],
            }
        base_ac = arms_dir['TAKE_ALL']
        out[label] = {
            'fires': base_ac['fires'],
            'days': base_ac['days'],
            'contango_tagged': n_contango,
            'skipped': n_contango,
            'unknown': n_unknown,
            'regime_counts': {
                'CONTANGO': n_contango,
                'STRESS': n_stress,
                'NEUTRAL': n_neutral,
                'UNKNOWN': n_unknown,
            },
            'arms': arms_dir,
        }
    return out


def build_blind_counts(
    out_path,
    counts_out_path,
    watermark=None,
    forward_start=FORWARD_START,
    excluded_dates=None,
    vacuum_skipped_taken_no_setup=0,
    vacuum_skipped_taken_no_setup_days=0,
):
    """Build BLIND counts-only JSON from forward_variants.parquet (reads ONLY non-outcome columns)."""
    if os.path.exists(out_path):
        schema_cols = set(pq.read_schema(out_path).names)
        read_cols = [c for c in COUNT_COLUMNS if c in schema_cols]
        df = pd.read_parquet(out_path, columns=read_cols)
        for c in COUNT_COLUMNS:
            if c not in df.columns:
                df[c] = None
        df = df[COUNT_COLUMNS]
    else:
        df = pd.DataFrame(columns=COUNT_COLUMNS)

    if len(df) > 0:
        df = df[df['session_date'].astype(str) >= str(forward_start)].copy()

    trading_sessions, clean_rth_sessions = _count_trading_sessions(forward_start, watermark, excluded_dates)

    # 1. Later-Entry blind counts & read-trigger progress (prereg section 5 + Amendment A1)
    le_df = df[df['prereg'] == PREREG_LATER_ENTRY] if len(df) else df
    le_cohorts_out = {}
    for cohort, cfg in LATER_ENTRY_COHORTS.items():
        c_df = le_df[le_df['cohort'] == cohort] if len(le_df) else le_df
        by_dir = _later_entry_direction_counts(c_df, cfg)
        arms_out = by_dir['pooled']['arms']
        n_fires = arms_out[cfg['baseline_arm']]['fires']
        n_days = arms_out[cfg['baseline_arm']]['days']
        cohort_entry = {
            'arms': arms_out,
            'by_direction': by_dir,
            'progress': {
                'fires': n_fires,
                'target_fires': cfg['target_fires'],
                'fires_progress': f"{n_fires} / {cfg['target_fires']}",
                'days': n_days,
                'target_days': cfg['target_days'],
                'days_progress': f"{n_days} / {cfg['target_days']}",
                'fallback_target_fires': cfg['fallback_fires'],
                'fallback_target_days': cfg['fallback_days'],
                'primary_met': bool(n_fires >= cfg['target_fires'] and n_days >= cfg['target_days']),
                'fallback_met': bool(n_fires >= cfg['fallback_fires'] and n_days >= cfg['fallback_days']),
            },
        }
        if cohort == 'VACUUM_EXP':
            cohort_entry['skipped_taken_no_setup'] = int(vacuum_skipped_taken_no_setup)
            cohort_entry['skipped_taken_no_setup_days'] = int(vacuum_skipped_taken_no_setup_days)
        le_cohorts_out[cohort] = cohort_entry

    latest_session = str(watermark) if watermark else (str(df['session_date'].max()) if len(df) else None)
    le_earliest_reached = bool(latest_session is not None and latest_session >= READ_EARLIEST_DATE)
    le_primary_ready = bool(
        le_earliest_reached
        and le_cohorts_out['AMT_TELL']['progress']['primary_met']
        and le_cohorts_out['VACUUM_EXP']['progress']['primary_met']
    )
    le_fallback_ready = bool(
        trading_sessions >= 60
        and le_cohorts_out['AMT_TELL']['progress']['fallback_met']
        and le_cohorts_out['VACUUM_EXP']['progress']['fallback_met']
    )

    # 2. T-run blind counts & read-trigger progress (prereg section 6)
    tr_df = df[df['prereg'] == PREREG_TRUN] if len(df) else df
    tr_arms_out = {}
    for arm in TRUN_ARMS:
        a_df = tr_df[tr_df['arm'] == arm] if len(tr_df) else tr_df
        ac = _arm_counts(a_df)
        if arm == 'DESIGNED':
            tr_arms_out[arm] = {
                'fires': ac['fires'],
                'days': ac['days'],
                'filled': ac['filled'],
                'unfilled': ac['unfilled'],
                'activated_runners': ac['activated_runners'],
            }
        else:
            tr_arms_out[arm] = ac

    tr_fires = tr_arms_out['RUNNER_PLAIN']['fires']
    tr_days = tr_arms_out['RUNNER_PLAIN']['days']
    tr_touches = tr_arms_out['RUNNER_PLAIN']['t1_touches']
    tr_act = tr_arms_out['RUNNER_PLAIN']['activated_runners']
    tr_primary_criteria_met = bool(le_earliest_reached and tr_act >= 60 and tr_days >= 40)
    tr_cap_criteria_met = bool(clean_rth_sessions >= 60 and tr_act >= 20)

    # 3. VACUUM_EXP tight-stop blind counts & read-trigger progress (prereg sections 3 & 5)
    vt_df = (
        df[(df['prereg'] == PREREG_VACUUM_TIGHT_STOP) & (df['cohort'] == VACUUM_TIGHT_STOP_COHORT)]
        if len(df)
        else df
    )
    vt_by_dir = _direction_arm_counts(vt_df, VACUUM_TIGHT_STOP_ARMS, 'BASE')
    vt_by_sess = _vacuum_tight_session_counts(vt_df)
    vt_gbx_fires = vt_by_sess['GLOBEX']['fires']
    vt_gbx_nights = vt_by_sess['GLOBEX']['nights']
    vt_rth_fires = vt_by_sess['RTH']['fires']
    vt_rth_days = vt_by_sess['RTH']['days']
    vt_gbx_trigger_met = bool(vt_by_sess['GLOBEX']['progress']['trigger_met'])
    vt_cap_reached = bool(trading_sessions >= VACUUM_TIGHT_STOP_CAP_SESSIONS)

    # 4. FAILED_SWEEP_REVERSAL contango-skip blind counts & read-trigger progress (prereg sections 3, 5, 6)
    fsr_df = (
        df[(df['prereg'] == PREREG_FSR_CONTANGO) & (df['cohort'] == FSR_CONTANGO_COHORT)]
        if len(df)
        else df
    )
    fsr_by_dir = _fsr_contango_direction_counts(fsr_df)
    fsr_pooled = fsr_by_dir['pooled']
    fsr_fires = fsr_pooled['fires']
    fsr_days = fsr_pooled['days']
    fsr_contango_n = fsr_pooled['contango_tagged']
    fsr_unknown_n = fsr_pooled['unknown']
    fsr_primary_met = bool(fsr_fires >= FSR_CONTANGO_TARGET_FIRES and fsr_days >= FSR_CONTANGO_TARGET_DAYS)
    fsr_cap_reached = bool(trading_sessions >= FSR_CONTANGO_CAP_SESSIONS)

    payload = {
        'generatedAt': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
        'forward_start': str(forward_start),
        'watermark': str(watermark) if watermark else None,
        'blind_note': 'COUNTS ONLY — zero P&L, outcomes, or means (outcome-blind until prereg read trigger).',
        PREREG_LATER_ENTRY: {
            'prereg': 'docs/LATER_ENTRY_SHADOW_PREREG_20261122.md',
            'cohorts': le_cohorts_out,
            'read_trigger': {
                'earliest_date': READ_EARLIEST_DATE,
                'latest_session': latest_session,
                'earliest_date_reached': le_earliest_reached,
                'trading_sessions': trading_sessions,
                'target_fallback_sessions': 60,
                'sessions_progress': f'{trading_sessions} / 60',
                'primary_ready': le_primary_ready,
                'fallback_ready': le_fallback_ready,
                'ready_for_read': bool(le_primary_ready or le_fallback_ready),
            },
        },
        PREREG_TRUN: {
            'prereg': 'docs/TRUN_EXIT_PREREG_20261122.md',
            'arms': tr_arms_out,
            'read_trigger': {
                'earliest_date': READ_EARLIEST_DATE,
                'latest_session': latest_session,
                'earliest_date_reached': le_earliest_reached,
                'fires': tr_fires,
                'days': tr_days,
                'target_days': 40,
                'days_progress': f'{tr_days} / 40',
                't1_touches': tr_touches,
                'activated_runners': tr_act,
                'target_activated_runners': 60,
                'activated_progress': f'{tr_act} / 60',
                'fallback_target_activated': 20,
                'clean_rth_sessions': clean_rth_sessions,
                'target_clean_rth_sessions': 60,
                'clean_rth_sessions_progress': f'{clean_rth_sessions} / 60',
                'primary_criteria_met': tr_primary_criteria_met,
                'cap_criteria_met': tr_cap_criteria_met,
                'ready_for_read': bool(tr_cap_criteria_met or (tr_primary_criteria_met and clean_rth_sessions >= 60)),
            },
        },
        PREREG_VACUUM_TIGHT_STOP: {
            'prereg': 'docs/VACUUM_TIGHT_STOP_SHADOW_PREREG_20261122.md',
            'cohort': VACUUM_TIGHT_STOP_COHORT,
            'arms': vt_by_dir['pooled']['arms'],
            'by_direction': vt_by_dir,
            'by_session': vt_by_sess,
            'read_trigger': {
                'latest_session': latest_session,
                'globex_fires': vt_gbx_fires,
                'target_globex_fires': VACUUM_TIGHT_STOP_TARGET_FIRES,
                'globex_fires_progress': f'{vt_gbx_fires} / {VACUUM_TIGHT_STOP_TARGET_FIRES}',
                'globex_nights': vt_gbx_nights,
                'target_globex_nights': VACUUM_TIGHT_STOP_TARGET_NIGHTS,
                'globex_nights_progress': f'{vt_gbx_nights} / {VACUUM_TIGHT_STOP_TARGET_NIGHTS}',
                'rth_fires': vt_rth_fires,
                'rth_days': vt_rth_days,
                'rth_fires_progress': f'{vt_rth_fires} / {VACUUM_TIGHT_STOP_TARGET_FIRES}',
                'rth_days_progress': f'{vt_rth_days} / {VACUUM_TIGHT_STOP_TARGET_NIGHTS}',
                'trading_sessions': trading_sessions,
                'target_cap_sessions': VACUUM_TIGHT_STOP_CAP_SESSIONS,
                'sessions_progress': f'{trading_sessions} / {VACUUM_TIGHT_STOP_CAP_SESSIONS}',
                'globex_trigger_met': vt_gbx_trigger_met,
                'cap_reached': vt_cap_reached,
                'ready_for_read': bool(vt_gbx_trigger_met or vt_cap_reached),
            },
        },
        PREREG_FSR_CONTANGO: {
            'prereg': 'docs/FSR_CONTANGO_SKIP_SHADOW_PREREG_20261123.md',
            'cohort': FSR_CONTANGO_COHORT,
            'fires': fsr_fires,
            'days': fsr_days,
            'contango_tagged': fsr_contango_n,
            'skipped': fsr_contango_n,
            'unknown': fsr_unknown_n,
            'regime_counts': fsr_pooled['regime_counts'],
            'arms': fsr_pooled['arms'],
            'by_direction': fsr_by_dir,
            'progress': {
                'fires': fsr_fires,
                'target_fires': FSR_CONTANGO_TARGET_FIRES,
                'fires_progress': f'{fsr_fires} / {FSR_CONTANGO_TARGET_FIRES}',
                'days': fsr_days,
                'target_days': FSR_CONTANGO_TARGET_DAYS,
                'days_progress': f'{fsr_days} / {FSR_CONTANGO_TARGET_DAYS}',
                'rth_sessions': trading_sessions,
                'target_cap_sessions': FSR_CONTANGO_CAP_SESSIONS,
                'sessions_progress': f'{trading_sessions} / {FSR_CONTANGO_CAP_SESSIONS}',
                'contango_tagged': fsr_contango_n,
                'skipped': fsr_contango_n,
                'unknown': fsr_unknown_n,
            },
            'interim_looks': {
                'look_1': {
                    'target_fires': FSR_CONTANGO_LOOK1_FIRES,
                    'fires_progress': f'{fsr_fires} / {FSR_CONTANGO_LOOK1_FIRES}',
                    'status': 'not reached',
                },
                'look_2': {
                    'target_fires': FSR_CONTANGO_LOOK2_FIRES,
                    'fires_progress': f'{fsr_fires} / {FSR_CONTANGO_LOOK2_FIRES}',
                    'status': 'not reached',
                },
            },
            'read_trigger': {
                'latest_session': latest_session,
                'fires': fsr_fires,
                'target_fires': FSR_CONTANGO_TARGET_FIRES,
                'fires_progress': f'{fsr_fires} / {FSR_CONTANGO_TARGET_FIRES}',
                'days': fsr_days,
                'target_days': FSR_CONTANGO_TARGET_DAYS,
                'days_progress': f'{fsr_days} / {FSR_CONTANGO_TARGET_DAYS}',
                'rth_sessions': trading_sessions,
                'target_cap_sessions': FSR_CONTANGO_CAP_SESSIONS,
                'sessions_progress': f'{trading_sessions} / {FSR_CONTANGO_CAP_SESSIONS}',
                'primary_met': fsr_primary_met,
                'cap_reached': fsr_cap_reached,
                'ready_for_read': bool(fsr_primary_met or fsr_cap_reached),
            },
        },
    }

    if counts_out_path:
        os.makedirs(os.path.dirname(os.path.abspath(counts_out_path)), exist_ok=True)
        store.atomic_write(counts_out_path, lambda t: json.dump(payload, open(t, 'w'), indent=2))
    return payload


def run_forward_variants(
    sim_path,
    fires_path,
    live_lag_path,
    minutes_path,
    live_dir,
    out_path,
    counts_out_path,
    watermark_path,
    forward_start=FORWARD_START,
    backfill_from=None,
    now_utc_us=None,
    tick_loader=None,
    excluded_dates=None,
    amt_tell_cfg=None,
    tell_loader=None,
    vacuum_skipped_loader=None,
    vx_tag_loader=None,
):
    """Run incremental forward simulation for all frozen preregs, persisting parquet + blind counts."""
    t0 = time.monotonic()
    if str(forward_start) < FORWARD_START or (SEALED_START <= str(forward_start) <= SEALED_END):
        raise RuntimeError(f'Refusing forward_start={forward_start}; must be >= {FORWARD_START}')
    if backfill_from is not None:
        if str(backfill_from) < str(forward_start) or (SEALED_START <= str(backfill_from) <= SEALED_END):
            raise RuntimeError(f'Refusing backfill_from={backfill_from}; must be >= {forward_start}')

    if excluded_dates is None:
        excluded_dates = _load_exclusions(minutes_path)
    else:
        excluded_dates = {str(d) for d in excluded_dates}

    if not os.path.exists(live_lag_path):
        raise RuntimeError(f'live_lag.json not found at {live_lag_path}')
    with open(live_lag_path, 'r', encoding='utf-8') as f:
        live_lag = json.load(f)

    if amt_tell_cfg is None:
        amt_tell_cfg = load_amt_tell_orders_config()

    # Check fires.parquet for sealed rows before loading clean sim data
    if os.path.exists(fires_path):
        fires_meta = pd.read_parquet(
            fires_path,
            columns=['id', 'session_date', 'entry_zone_low', 'entry_zone_high', 'stop_level', 't1_level', 'expires_at', 'is_long'],
        )
        _assert_no_sealed(fires_meta['session_date'].dropna().astype(str), label=fires_path)
    else:
        fires_meta = pd.DataFrame(
            columns=['id', 'session_date', 'entry_zone_low', 'entry_zone_high', 'stop_level', 't1_level', 'expires_at', 'is_long']
        )

    loaded = LB.load_clean_sim_data(sim_path, fires_path=fires_path)
    sdf = loaded['simulable_df'].copy()
    if len(sdf) > 0:
        _assert_no_sealed(sdf['session_date'].dropna().astype(str), label=sim_path)

    fwd_all = sdf[sdf['session_date'].astype(str) >= str(forward_start)].copy()
    if len(fwd_all) > 0 and 'origin_status' in fwd_all.columns:
        fwd_all = fwd_all[fwd_all['origin_status'].isin(['ACTIVE', 'SHADOW'])].copy()

    geom_cols = [c for c in ('entry_zone_low', 'entry_zone_high', 'stop_level', 't1_level', 'expires_at', 'is_long') if c not in fwd_all.columns]
    if len(fwd_all) > 0 and geom_cols and len(fires_meta) > 0:
        fwd_all = fwd_all.merge(fires_meta[['id', *geom_cols]], on='id', how='left', validate='one_to_one')

    raw_tells = tell_loader(forward_start, amt_tell_cfg) if tell_loader is not None else load_amt_tell_trades_db(forward_start, amt_tell_cfg)
    tell_df = prepare_amt_tell_candidates(raw_tells, forward_start, amt_tell_cfg)

    if now_utc_us is None:
        now_utc_us = int(time.time() * 1_000_000)

    raw_vac_skipped = vacuum_skipped_loader(forward_start) if vacuum_skipped_loader is not None else load_vacuum_skipped_db(forward_start)
    vac_skipped_n, vac_skipped_days = count_vacuum_skipped(raw_vac_skipped, forward_start, now_utc_us)

    wm = read_watermark(watermark_path)
    fwd_dates_sim = set(str(d) for d in fwd_all['session_date'].dropna().unique()) if len(fwd_all) > 0 else set()
    fwd_dates_tell = set(str(d) for d in tell_df['session_date'].dropna().unique()) if len(tell_df) > 0 else set()
    all_fwd_dates = sorted(fwd_dates_sim | fwd_dates_tell)
    if backfill_from is not None:
        cand_dates = [d for d in all_fwd_dates if d >= str(backfill_from)]
    elif wm is not None:
        cand_dates = [d for d in all_fwd_dates if d > wm]
    else:
        cand_dates = all_fwd_dates

    loader = tick_loader or (lambda d: store.load_session(d, 'NQ'))
    target_dates = []
    skipped_unended = []
    skipped_no_ticks = []
    for d in cand_dates:
        if now_utc_us < store.session_close_utc_us(d):
            skipped_unended.append(d)
            continue
        if tick_loader is None:
            tick_path = os.path.join(store.TICKS, 'NQ', f'{d}.parquet')
            if not os.path.exists(tick_path):
                skipped_no_ticks.append(d)
                continue
        target_dates.append(d)

    if not target_dates:
        if not os.path.exists(out_path):
            os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
            store.atomic_write(out_path, lambda t: _empty_parquet_df().to_parquet(t, index=False))
        counts = build_blind_counts(
            out_path,
            counts_out_path,
            watermark=wm,
            forward_start=forward_start,
            excluded_dates=excluded_dates,
            vacuum_skipped_taken_no_setup=vac_skipped_n,
            vacuum_skipped_taken_no_setup_days=vac_skipped_days,
        )
        elapsed = round(time.monotonic() - t0, 3)
        amt_c = counts['later_entry']['cohorts']['AMT_TELL']
        vac_c = counts['later_entry']['cohorts']['VACUUM_EXP']
        vt_rt = counts[PREREG_VACUUM_TIGHT_STOP]['read_trigger']
        fsr_c = counts[PREREG_FSR_CONTANGO]
        print(
            f'forward_variants: 0 new ended sessions (watermark={wm}, skipped_unended={len(skipped_unended)}, '
            f'skipped_no_ticks={len(skipped_no_ticks)}), '
            f'later_entry=[AMT_TELL:{amt_c["progress"]["fires_progress"]}'
            f'(L:{amt_c["by_direction"]["LONG"]["fires"]},S:{amt_c["by_direction"]["SHORT"]["fires"]}), '
            f'VACUUM_EXP:{vac_c["progress"]["fires_progress"]}(vac_skipped:{vac_c["skipped_taken_no_setup"]})], '
            f'trun=[fires:{counts["trun"]["read_trigger"]["fires"]}, '
            f'act:{counts["trun"]["read_trigger"]["activated_progress"]}, '
            f'days:{counts["trun"]["read_trigger"]["days_progress"]}], '
            f'vac_tight=[GBX:{vt_rt["globex_fires_progress"]}({vt_rt["globex_nights_progress"]}n),'
            f'RTH:{vt_rt["rth_fires"]}({vt_rt["rth_days"]}d)], '
            f'fsr_contango=[fires:{fsr_c["progress"]["fires_progress"]},'
            f'days:{fsr_c["progress"]["days_progress"]},'
            f'contango:{fsr_c["contango_tagged"]},unk:{fsr_c["unknown"]}], elapsed={elapsed}s'
        )
        return counts

    lag_cls = load_lag_classification(fwd_all['setup_type'].unique()) if len(fwd_all) > 0 else {}
    fsr_target_ids = []
    if len(fwd_all) > 0:
        tdate_set = set(target_dates)
        for r_cand in fwd_all[fwd_all['session_date'].astype(str).isin(tdate_set)].itertuples():
            if is_fsr_contango_eligible(r_cand.setup_type, r_cand.session):
                fsr_target_ids.append(int(r_cand.id))
    fsr_target_ids = sorted(set(fsr_target_ids))
    if fsr_target_ids:
        vx_tags = vx_tag_loader(fsr_target_ids) if vx_tag_loader is not None else load_fire_vx_tags_db(fsr_target_ids)
    else:
        vx_tags = {}
    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
    new_rows = []
    processed_dates = []

    # Stream session-by-session (hr-028)
    for d in target_dates:
        s = loader(d)
        if s is None or len(s) == 0:
            skipped_no_ticks.append(d)
            continue
        processed_dates.append(d)
        sec = s['sec'].values
        px = s['price'].values
        size = s['size'].values
        open_us = store.session_open_utc_us(d)
        sess_close_s = session_close_sec(d)

        jsonl_path = os.path.join(live_dir, f'{d}.jsonl') if live_dir else None
        forecasts = load_head1_forecasts(jsonl_path, expected_date=d)

        if len(fwd_all) > 0:
            g = fwd_all[fwd_all['session_date'].astype(str) == d].sort_values(['fired_at', 'id'])
            for r in g.itertuples():
                if not _has_valid_geometry(r):
                    continue

                le_cohort = select_later_entry_cohort(r.setup_type, r.session, r.sim_exit_model)
                vt_eligible = is_vacuum_tight_stop_eligible(r.setup_type, r.session, r.sim_exit_model)
                # AMT_TELL population comes from amt_tell_trades (Amendment A1), never active_setups alone.
                if le_cohort == 'VACUUM_EXP' and vt_eligible:
                    t_dec_v = _ts_to_session_sec(r.fired_at, open_us)
                    t_exp_v = _ts_to_session_sec(r.expires_at, open_us)
                    rth_v = (str(r.session) == 'RTH')
                    t_close_v = min(t_exp_v, float(store.RTH_CLOSE_S)) if rth_v else min(t_exp_v, float(sess_close_s))
                    side_v = 1 if int(r.is_long) == 1 else -1
                    res_vac_base = _simulate_volbar_30_arm(
                        sec, px, size, t_dec_v, t_close_v, side_v,
                        r.entry_zone_low, r.entry_zone_high, r.stop_level,
                        live_band(VACUUM_EXP_LIVE_LAG_S), rth_v,
                    )
                    new_rows.extend(simulate_later_entry_fire(sec, px, size, r, open_us, sess_close_s, le_cohort, now_iso, base_res=res_vac_base))
                    new_rows.extend(simulate_vacuum_tight_stop_fire(sec, px, size, r, open_us, sess_close_s, now_iso, base_res=res_vac_base))
                elif le_cohort == 'VACUUM_EXP':
                    new_rows.extend(simulate_later_entry_fire(sec, px, size, r, open_us, sess_close_s, le_cohort, now_iso))
                elif vt_eligible:
                    new_rows.extend(simulate_vacuum_tight_stop_fire(sec, px, size, r, open_us, sess_close_s, now_iso))

                t_dec = _ts_to_session_sec(r.fired_at, open_us)
                if is_trun_eligible(r.kind, r.session, r.sim_exit_model, t_dec, d, excluded_dates):
                    info = lag_cls[str(r.setup_type)]
                    live_delay_s, _ = resolve_live_delay(info['family'], info['source'], live_lag)
                    new_rows.extend(simulate_trun_fire(sec, px, r, open_us, live_delay_s, forecasts, now_iso))

                if is_fsr_contango_eligible(r.setup_type, r.session) and int(r.id) in vx_tags:
                    info = lag_cls[str(r.setup_type)]
                    live_delay_s, _ = resolve_live_delay(info['family'], info['source'], live_lag)
                    new_rows.extend(
                        simulate_fsr_contango_fire(
                            sec, px, size, r, open_us, sess_close_s,
                            live_delay_s, vx_tags[int(r.id)], now_iso,
                        )
                    )

        if len(tell_df) > 0:
            gt = tell_df[tell_df['session_date'].astype(str) == d].sort_values(['fired_at', 'id'])
            for r in gt.itertuples():
                if not _has_valid_geometry(r):
                    continue
                new_rows.extend(simulate_later_entry_fire(sec, px, size, r, open_us, sess_close_s, 'AMT_TELL', now_iso))

        del s, sec, px, size

    df_new = pd.DataFrame(new_rows, columns=PARQUET_COLUMNS) if new_rows else _empty_parquet_df()
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    if os.path.exists(out_path):
        df_old = pd.read_parquet(out_path)
        if len(df_old) > 0:
            for col in PARQUET_COLUMNS:
                if col not in df_old.columns:
                    df_old[col] = None
            proc_set = set(processed_dates)
            new_keys = set(
                zip(
                    df_new['prereg'].astype(str),
                    df_new['cohort'].astype(str),
                    df_new['id'].astype(int),
                )
            ) if len(df_new) > 0 else set()
            old_keys = pd.Series(
                list(zip(
                    df_old['prereg'].astype(str),
                    df_old['cohort'].astype(str),
                    df_old['id'].astype(int),
                )),
                index=df_old.index,
            )
            keep_mask = ~(df_old['session_date'].astype(str).isin(proc_set) | old_keys.isin(new_keys))
            df_all = pd.concat([df_old[keep_mask], df_new], ignore_index=True)
        else:
            df_all = df_new
    else:
        df_all = df_new

    if len(df_all) > 0:
        df_all = df_all.sort_values(['session_date', 'fired_at', 'prereg', 'cohort', 'id', 'arm']).reset_index(drop=True)
    store.atomic_write(out_path, lambda t: df_all.to_parquet(t, index=False))

    # Advance watermark only up to the latest processed date strictly before any skipped date
    blocked_dates = skipped_unended + skipped_no_ticks
    earliest_blocked = min(blocked_dates) if blocked_dates else None
    wm_eligible = [d for d in processed_dates if earliest_blocked is None or d < earliest_blocked]
    new_wm = max(wm_eligible) if wm_eligible else wm
    if new_wm is not None and (wm is None or new_wm > wm):
        write_watermark(watermark_path, new_wm)
    eff_wm = max(wm or '', new_wm or '') or None

    counts = build_blind_counts(
        out_path,
        counts_out_path,
        watermark=eff_wm,
        forward_start=forward_start,
        excluded_dates=excluded_dates,
        vacuum_skipped_taken_no_setup=vac_skipped_n,
        vacuum_skipped_taken_no_setup_days=vac_skipped_days,
    )
    elapsed = round(time.monotonic() - t0, 3)
    amt_c = counts['later_entry']['cohorts']['AMT_TELL']
    vac_c = counts['later_entry']['cohorts']['VACUUM_EXP']
    vt_rt = counts[PREREG_VACUUM_TIGHT_STOP]['read_trigger']
    fsr_c = counts[PREREG_FSR_CONTANGO]
    print(
        f'forward_variants: simulated {len(df_new)} arm-rows across {len(processed_dates)} sessions '
        f'(watermark={eff_wm}), '
        f'later_entry=[AMT_TELL:{amt_c["progress"]["fires_progress"]}'
        f'(L:{amt_c["by_direction"]["LONG"]["fires"]},S:{amt_c["by_direction"]["SHORT"]["fires"]}), '
        f'VACUUM_EXP:{vac_c["progress"]["fires_progress"]}(vac_skipped:{vac_c["skipped_taken_no_setup"]})], '
        f'trun=[fires:{counts["trun"]["read_trigger"]["fires"]}, '
        f'act:{counts["trun"]["read_trigger"]["activated_progress"]}, '
        f'days:{counts["trun"]["read_trigger"]["days_progress"]}], '
        f'vac_tight=[GBX:{vt_rt["globex_fires_progress"]}({vt_rt["globex_nights_progress"]}n),'
        f'RTH:{vt_rt["rth_fires"]}({vt_rt["rth_days"]}d)], '
        f'fsr_contango=[fires:{fsr_c["progress"]["fires_progress"]},'
        f'days:{fsr_c["progress"]["days_progress"]},'
        f'contango:{fsr_c["contango_tagged"]},unk:{fsr_c["unknown"]}], elapsed={elapsed}s'
    )
    return counts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sim', default=os.path.join(DATA_ROOT, 'scratch', 'fire_sim', 'fire_sim_outcomes.parquet'))
    ap.add_argument('--fires', default=os.path.join(DATA_ROOT, 'scratch', 'fire_sim', 'fires.parquet'))
    # FROZEN copy of the 2026-11-22 live_lag.json (generated 17:17 ET, before the preregs froze at ef7cfd6): the nightly live_lag.mjs recompute must never move a running test (TRUN prereg Amendment A1).
    ap.add_argument('--live-lag', default=os.path.join(ROOT, 'scripts', 'lib', 'data', 'live_lag_frozen_20261122.json'))
    ap.add_argument('--minutes', default=os.path.join(DATA_ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'))
    ap.add_argument('--live-dir', default=os.path.join(DATA_ROOT, 'scratch', 'msm', 'live'))
    ap.add_argument('--out', default=os.path.join(ROOT, 'scratch', 'fire_sim', 'forward_variants.parquet'))
    ap.add_argument('--counts-out', default=os.path.join(ROOT, 'scratch', 'fire_sim', 'forward_variants_counts.json'))
    ap.add_argument('--watermark', default=os.path.join(ROOT, 'scratch', 'fire_sim', 'forward_variants_watermark.txt'))
    ap.add_argument('--forward-start', default=FORWARD_START)
    ap.add_argument('--backfill-from', default=None)
    args = ap.parse_args()
    run_forward_variants(
        sim_path=args.sim,
        fires_path=args.fires,
        live_lag_path=args.live_lag,
        minutes_path=args.minutes,
        live_dir=args.live_dir,
        out_path=args.out,
        counts_out_path=args.counts_out,
        watermark_path=args.watermark,
        forward_start=args.forward_start,
        backfill_from=args.backfill_from,
    )


if __name__ == '__main__':
    main()
