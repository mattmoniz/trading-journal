"""Nightly forward-only shadow & trade-management variant tracker for two frozen preregs:
  1. docs/LATER_ENTRY_SHADOW_PREREG_20261122.md (status FROZEN at ef7cfd6, F_date = 2026-11-23):
     - AMT_TELL (RTH, TIMED_STOP_120M): LIVE_BASELINE (12.83 s) vs LATER_90 (90.0 s)
     - VACUUM_EXP (RTH + Globex, TIMED_VOLBAR_30): LIVE_BASELINE (11.63 s) vs LATER_60 (60.0 s)
  2. docs/TRUN_EXIT_PREREG_20261122.md (status FROZEN at ef7cfd6, F_date = 2026-11-23):
     - MARKET_MECHANICS STOP_TARGET_EXPIRY RTH 09:35-15:00 ET (56100 <= dec_sec <= 75600),
       excluding eval_head1.exclusions sessions:
       DESIGNED vs RUNNER_PLAIN vs RUNNER_SNAP on LIVE delay band with causal head1_range_expanding
       reading Head 1 forecasts from scratch/msm/live/<date>.jsonl.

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
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
DATA_ROOT = (
    ROOT
    if os.path.exists(os.path.join(ROOT, 'scratch', 'msm', 'minutes'))
    else os.path.abspath(os.path.join(ROOT, '..', 'trading-journal'))
)

MSM_DIR = os.path.join(ROOT, 'scripts', 'msm')
for _p in (HERE, MSM_DIR):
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

from fills import Band, REALISTIC, live_band, resolve_live_delay
from fire_sim import (
    simulate_fire,
    simulate_runner_plain,
    simulate_runner_snap,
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

# Later-entry frozen constants (docs/LATER_ENTRY_SHADOW_PREREG_20261122.md sections 3 & 4)
AMT_TELL_SETUP_TYPES = ('AMT_TELL_LONG', 'AMT_TELL_SHORT')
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
    'session',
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
    if st in AMT_TELL_SETUP_TYPES and ses == 'RTH' and model == 'TIMED_STOP_120M':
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


def _format_variant_row(r, prereg, cohort, arm, delay_s, res, now_iso):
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


def simulate_later_entry_fire(sec, px, size, r, open_us, sess_close_s, cohort, now_iso):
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
        res = simulate_fire_by_model(
            sec, px, size, t_dec, t_close, side,
            float(r.entry_zone_low), float(r.entry_zone_high),
            float(r.stop_level), float(r.t1_level),
            band, exit_model, rth=rth,
        )
        out.append(_format_variant_row(r, PREREG_LATER_ENTRY, cohort, arm_name, band.delay_s, res, now_iso))
    return out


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


def build_blind_counts(
    out_path,
    counts_out_path,
    watermark=None,
    forward_start=FORWARD_START,
    excluded_dates=None,
):
    """Build BLIND counts-only JSON from forward_variants.parquet (reads ONLY non-outcome columns)."""
    if os.path.exists(out_path):
        df = pd.read_parquet(out_path, columns=COUNT_COLUMNS)
    else:
        df = pd.DataFrame(columns=COUNT_COLUMNS)

    if len(df) > 0:
        df = df[df['session_date'].astype(str) >= str(forward_start)].copy()

    trading_sessions, clean_rth_sessions = _count_trading_sessions(forward_start, watermark, excluded_dates)

    # 1. Later-Entry blind counts & read-trigger progress (prereg section 5)
    le_df = df[df['prereg'] == PREREG_LATER_ENTRY] if len(df) else df
    le_cohorts_out = {}
    for cohort, cfg in LATER_ENTRY_COHORTS.items():
        c_df = le_df[le_df['cohort'] == cohort] if len(le_df) else le_df
        arms_out = {}
        for arm in (cfg['baseline_arm'], cfg['delayed_arm']):
            a_df = c_df[c_df['arm'] == arm] if len(c_df) else c_df
            ac = _arm_counts(a_df)
            arms_out[arm] = {
                'fires': ac['fires'],
                'days': ac['days'],
                'filled': ac['filled'],
                'unfilled': ac['unfilled'],
                'activated_runners': ac['activated_runners'],
            }
        n_fires = arms_out[cfg['baseline_arm']]['fires']
        n_days = arms_out[cfg['baseline_arm']]['days']
        le_cohorts_out[cohort] = {
            'arms': arms_out,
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
):
    """Run incremental forward simulation for Later-Entry and T-run preregs, persisting parquet + blind counts."""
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

    wm = read_watermark(watermark_path)
    all_fwd_dates = sorted(str(d) for d in fwd_all['session_date'].dropna().unique()) if len(fwd_all) > 0 else []
    if backfill_from is not None:
        cand_dates = [d for d in all_fwd_dates if d >= str(backfill_from)]
    elif wm is not None:
        cand_dates = [d for d in all_fwd_dates if d > wm]
    else:
        cand_dates = all_fwd_dates

    if now_utc_us is None:
        now_utc_us = int(time.time() * 1_000_000)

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
            out_path, counts_out_path, watermark=wm, forward_start=forward_start, excluded_dates=excluded_dates
        )
        elapsed = round(time.monotonic() - t0, 3)
        print(
            f'forward_variants: 0 new ended sessions (watermark={wm}, skipped_unended={len(skipped_unended)}, '
            f'skipped_no_ticks={len(skipped_no_ticks)}), '
            f'later_entry=[AMT_TELL:{counts["later_entry"]["cohorts"]["AMT_TELL"]["progress"]["fires_progress"]}, '
            f'VACUUM_EXP:{counts["later_entry"]["cohorts"]["VACUUM_EXP"]["progress"]["fires_progress"]}], '
            f'trun=[fires:{counts["trun"]["read_trigger"]["fires"]}, '
            f'act:{counts["trun"]["read_trigger"]["activated_progress"]}, '
            f'days:{counts["trun"]["read_trigger"]["days_progress"]}], elapsed={elapsed}s'
        )
        return counts

    lag_cls = load_lag_classification(fwd_all['setup_type'].unique()) if len(fwd_all) > 0 else {}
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

        g = fwd_all[fwd_all['session_date'].astype(str) == d].sort_values(['fired_at', 'id'])
        for r in g.itertuples():
            if not _has_valid_geometry(r):
                continue

            le_cohort = select_later_entry_cohort(r.setup_type, r.session, r.sim_exit_model)
            if le_cohort is not None:
                new_rows.extend(simulate_later_entry_fire(sec, px, size, r, open_us, sess_close_s, le_cohort, now_iso))

            t_dec = _ts_to_session_sec(r.fired_at, open_us)
            if is_trun_eligible(r.kind, r.session, r.sim_exit_model, t_dec, d, excluded_dates):
                info = lag_cls[str(r.setup_type)]
                live_delay_s, _ = resolve_live_delay(info['family'], info['source'], live_lag)
                new_rows.extend(simulate_trun_fire(sec, px, r, open_us, live_delay_s, forecasts, now_iso))

        del s, sec, px, size

    df_new = pd.DataFrame(new_rows, columns=PARQUET_COLUMNS) if new_rows else _empty_parquet_df()
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    if os.path.exists(out_path):
        df_old = pd.read_parquet(out_path)
        if len(df_old) > 0:
            proc_set = set(processed_dates)
            new_ids = set(df_new['id'].astype(int).tolist()) if len(df_new) > 0 else set()
            keep_mask = ~(df_old['session_date'].astype(str).isin(proc_set) | df_old['id'].astype(int).isin(new_ids))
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
        out_path, counts_out_path, watermark=eff_wm, forward_start=forward_start, excluded_dates=excluded_dates
    )
    elapsed = round(time.monotonic() - t0, 3)
    print(
        f'forward_variants: simulated {len(df_new)} arm-rows across {len(processed_dates)} sessions '
        f'(watermark={eff_wm}), '
        f'later_entry=[AMT_TELL:{counts["later_entry"]["cohorts"]["AMT_TELL"]["progress"]["fires_progress"]}, '
        f'VACUUM_EXP:{counts["later_entry"]["cohorts"]["VACUUM_EXP"]["progress"]["fires_progress"]}], '
        f'trun=[fires:{counts["trun"]["read_trigger"]["fires"]}, '
        f'act:{counts["trun"]["read_trigger"]["activated_progress"]}, '
        f'days:{counts["trun"]["read_trigger"]["days_progress"]}], elapsed={elapsed}s'
    )
    return counts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sim', default=os.path.join(DATA_ROOT, 'scratch', 'fire_sim', 'fire_sim_outcomes.parquet'))
    ap.add_argument('--fires', default=os.path.join(DATA_ROOT, 'scratch', 'fire_sim', 'fires.parquet'))
    ap.add_argument('--live-lag', default=os.path.join(DATA_ROOT, 'scratch', 'fire_sim', 'live_lag.json'))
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
