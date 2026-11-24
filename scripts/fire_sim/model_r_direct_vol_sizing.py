"""Amendment A3 (J46): Direct Volatility-Sizing Yardstick (ARM_2 IV_RIDGE_MAX & ARM_3 GARCH_MAX).

Spec: docs/MODEL_R_FORECAST_SIZING_PREREG_20261123.md (Amendment A3).
Populations:
  1. Positive-EV market-mechanics families on Explore (2023-03-09..2025-05-16):
     STOP_SWEEP, RTH_FLUSH, GLOBEX_FLUSH, SETUP_D (FAILED_SWEEP_REVERSAL reported separately).
  2. 2026-07-09..2026-11-20 fire_sim clean unmasked block.
  Sealed window 2025-05-17..2026-06-14 is NEVER read.

Fixes vs J44 (per J45 & Amendment A3):
  - Globex fires mapped with effective_session_date(entryTs) for EVERY arm.
  - GARCH kappa_G recalibrated per session type on Explore only (RTH 390-min, Globex 990-min).
  - Direct volatility-sizing: fixed 1-MNQ baseline (w=1.0) vs fractional down-scaling
    w = min(1.0, sigma_ewma / max(sigma_ewma, sigma_forecast)) on EvaluationAccount
    with ONLY breach and pass (no EVALUATION_HALT, no Kelly veto), plus direct per-session metrics.

Reuses existing helpers (hr-022):
  - scripts/fire_sim/model_r_shadow.py
  - scripts/fire_sim/model_r_forecast_sizing.py
  - scripts/fire_sim/model_r_forecast_sizing_history.py
  - scripts/msm/store.py, fills.py
"""
import argparse
import bisect
import json
import math
import os
import sys
import time
import numpy as np
import pandas as pd
from scipy import stats

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MAIN_ROOT = (
    ROOT
    if os.path.exists(os.path.join(ROOT, 'scratch', 'msm', 'minutes'))
    else os.path.abspath(os.path.join(ROOT, '..', 'trading-journal'))
)

MSM_DIR = os.path.join(ROOT, 'scripts', 'msm')
LIB_DIR = os.path.join(ROOT, 'scripts', 'lib')
for _p in (HERE, MSM_DIR, LIB_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

_ENV_PATH = os.path.join(MAIN_ROOT, '.env')
if os.path.exists(_ENV_PATH):
    with open(_ENV_PATH, 'r', encoding='utf-8') as _ef:
        for _line in _ef:
            _line = _line.strip()
            if _line and not _line.startswith('#') and '=' in _line:
                _k, _v = _line.split('=', 1)
                os.environ.setdefault(_k.strip(), _v.strip().strip('"').strip("'"))

import fills
import store
import model_r_shadow as MRS
import model_r_forecast_sizing as MRFS
import model_r_forecast_sizing_history as MRFSH

EXPLORE_FROM = '2023-03-09'
EXPLORE_TO = '2025-05-16'
HALF_A_END = '2024-04-12'
HALF_B_START = '2024-04-15'

BLOCK_2026_FROM = '2026-07-09'
BLOCK_2026_TO = '2026-11-20'

POS_EV_MM_FAMILIES = frozenset({'STOP_SWEEP', 'RTH_FLUSH', 'GLOBEX_FLUSH', 'SETUP_D'})
NEG_EV_MM_FAMILY = 'FAILED_SWEEP_REVERSAL'

RTH_SEC_START = 55800   # 09:30 ET in session-relative seconds (18:00 ET = 0)
RTH_SEC_END = 79200     # 16:00 ET

PREREG_FAMILY_A3 = 'model_r_direct_vol_sizing_20261123'
PREREG_DOC = 'docs/MODEL_R_FORECAST_SIZING_PREREG_20261123.md'
N_TESTS_A3 = 2          # Holm m = 2 for ARM_2 (IV_RIDGE_MAX) and ARM_3 (GARCH_MAX)


def compute_kappa_g_by_session_type(garch_by_date, ewma_lut, start_date='2023-08-03', end_date='2025-05-16'):
    """Recalibrate kappa_G separately for RTH (390-min) and Globex (990-min) on Explore only."""
    if str(end_date) >= MRFS.SEALED_START:
        raise RuntimeError(f'SEALED VIOLATION: compute_kappa_g end_date {end_date} >= {MRFS.SEALED_START}')
    MRFS.assert_no_sealed([start_date, end_date], 'kappa_g_range')

    garch_dates = sorted(d for d in garch_by_date.keys() if str(d) <= str(end_date))
    MRFS.assert_no_sealed(garch_dates, 'kappa_g_garch_dates')
    sessions = sorted(d for d in ewma_lut.keys() if str(start_date) <= str(d) <= str(end_date))
    MRFS.assert_no_sealed(sessions, 'kappa_g_sessions')

    ratios_rth = []
    ratios_glx = []
    for d in sessions:
        idx = bisect.bisect_left(garch_dates, d) - 1
        if idx < 0:
            continue
        sc = garch_by_date.get(garch_dates[idx])
        if sc is None or not (math.isfinite(float(sc)) and float(sc) > 0):
            continue
        sec_arr, sig_arr = ewma_lut[d]
        secs = np.asarray(sec_arr, dtype=float)
        sigs = np.asarray(sig_arr, dtype=float)
        valid = np.isfinite(sigs) & (sigs > 0)
        rth_mask = valid & (secs >= RTH_SEC_START) & (secs < RTH_SEC_END)
        glx_mask = valid & ((secs < RTH_SEC_START) | (secs >= RTH_SEC_END))
        if np.any(rth_mask):
            med_rth = float(np.median(sigs[rth_mask]))
            ratios_rth.append(float(sc) / (med_rth * math.sqrt(390.0)))
        if np.any(glx_mask):
            med_glx = float(np.median(sigs[glx_mask]))
            ratios_glx.append(float(sc) / (med_glx * math.sqrt(990.0)))

    if not ratios_rth or not ratios_glx:
        raise RuntimeError('Insufficient Explore sessions to calibrate RTH and Globex kappa_G')
    return {
        'kappa_g_rth': float(np.median(ratios_rth)),
        'kappa_g_glx': float(np.median(ratios_glx)),
        'n_sessions_rth': len(ratios_rth),
        'n_sessions_glx': len(ratios_glx),
    }


def compute_sigma_garch_session(scale, is_rth, kappa_g_rth, kappa_g_glx):
    """Convert daily GARCH_VOL_SCALE notes.scale to 1-min sigma using session-type scale."""
    if scale is None:
        return None
    try:
        sc = float(scale)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(sc) and sc > 0):
        return None
    if is_rth:
        return float(sc / (float(kappa_g_rth) * math.sqrt(390.0)))
    return float(sc / (float(kappa_g_glx) * math.sqrt(990.0)))


def lookup_garch_forecast_for_session_typed(
    session_date, is_rth, garch_by_date, sorted_dates, kappa_g_rth, kappa_g_glx
):
    """Causal GARCH sigma lookup (< session_date) with session-type kappa_G."""
    if not garch_by_date:
        return None
    dates = sorted_dates if sorted_dates is not None else sorted(garch_by_date.keys())
    idx = bisect.bisect_left(dates, str(session_date)) - 1
    if idx < 0:
        return None
    return compute_sigma_garch_session(garch_by_date.get(dates[idx]), is_rth, kappa_g_rth, kappa_g_glx)


def compute_sizing_weight(sigma_ewma, sigma_forecast):
    """Direct volatility-sizing weight: w = min(1.0, sigma_ewma / max(sigma_ewma, sigma_forecast))."""
    if sigma_ewma is None or not (math.isfinite(float(sigma_ewma)) and float(sigma_ewma) > 0):
        return 1.0
    se = float(sigma_ewma)
    sigma_eff = MRFS.apply_safety_floor(se, sigma_forecast)
    if sigma_eff is None or sigma_eff <= se:
        return 1.0
    return float(min(1.0, se / sigma_eff))


def compute_day_transition(fires, arm):
    """Compute exact (delta_eod, min_intraday_delta, any_bind) for one session under fractional weight w.

    Matches EvaluationAccount (kill_buffer_per_contract=0.0, no halt, no Kelly veto) bit-identically:
    since floor is constant within a session, equity(t) - E_start depends only on the day's trades.
    """
    legs = []
    any_bind = False
    for rec in fires:
        w = float(rec['weights'][arm])
        if w < 1.0 - 1e-12:
            any_bind = True
        if not rec['filled']:
            continue
        legs.append({
            't_entry': float(rec['t_entry']),
            't_exit': float(rec['t_exit']),
            'dollars': float(rec['dollars_1ct']) * w,
            'mtm_path': [(float(t), float(p) * w) for t, p in (rec['mtm_path'] or [])],
            'mtm_idx': 0,
            'cur_open': 0.0,
            'entered': False,
        })

    if not legs:
        return 0.0, 0.0, any_bind

    realized = 0.0
    min_delta = 0.0
    active = list(legs)
    while active:
        candidates = []
        for lg in active:
            if not lg['entered']:
                candidates.append(lg['t_entry'])
            if lg['mtm_idx'] < len(lg['mtm_path']):
                candidates.append(lg['mtm_path'][lg['mtm_idx']][0])
            candidates.append(lg['t_exit'])
        if not candidates:
            break
        t_next = min(candidates)

        for lg in active:
            if not lg['entered'] and lg['t_entry'] <= t_next:
                lg['entered'] = True
            while lg['mtm_idx'] < len(lg['mtm_path']) and lg['mtm_path'][lg['mtm_idx']][0] <= t_next:
                lg['cur_open'] = lg['mtm_path'][lg['mtm_idx']][1]
                lg['mtm_idx'] += 1

        open_pnl = sum(lg['cur_open'] for lg in active if lg['entered'])
        eq_now = realized + open_pnl
        if eq_now < min_delta:
            min_delta = eq_now

        remaining = []
        exited = False
        for lg in active:
            if lg['t_exit'] <= t_next:
                if lg['entered']:
                    realized += lg['dollars']
                exited = True
            else:
                remaining.append(lg)
        active = remaining
        if exited:
            open_after = sum(lg['cur_open'] for lg in active if lg['entered'])
            eq_after = realized + open_after
            if eq_after < min_delta:
                min_delta = eq_after

    return float(realized), float(min_delta), any_bind


def prepare_explore_direct_records(events_path, oof_ridge, garch_by_date, kappa_g_rth, kappa_g_glx, family_filter=None):
    """Build Explore records grouped by effective_session_date(entryTs) for every arm."""
    with open(events_path, 'r', encoding='utf-8') as f:
        raw = json.load(f)
    events = raw['events']
    MRFS.assert_no_sealed([e['sessionDate'] for e in events], 'j46_events_sessionDate')
    MRFS.assert_no_sealed([e['entryTs'] for e in events], 'j46_events_entryTs')
    MRFS.assert_no_sealed([e['exitTs'] for e in events], 'j46_events_exitTs')

    nq_min_path = os.path.join(MAIN_ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet')
    minutes_df = pd.read_parquet(nq_min_path)
    minutes_df = minutes_df[minutes_df['date'].astype(str) <= EXPLORE_TO].copy()
    MRFS.assert_no_sealed(minutes_df['date'].unique(), 'nq_minutes_explore')

    span = MRS._load_ewma_span()
    ewma_lut = MRS.build_ewma_sigma_lut(minutes_df, span)
    min_by_date = {str(d): grp.sort_values('sec') for d, grp in minutes_df.groupby('date')}
    garch_sorted = sorted(garch_by_date.keys())

    import features_2g as F2G

    rows = []
    globex_fixed = 0
    for idx, e in enumerate(events):
        fam = str(e['family'])
        if family_filter is not None and fam not in family_filter:
            continue
        sd_eff = MRFS.effective_session_date(e['entryTs'])
        if sd_eff != str(e['sessionDate']):
            globex_fixed += 1
        MRFS.assert_no_sealed([sd_eff], 'j46_effective_session_date')

        open_us = store.session_open_utc_us(sd_eff)
        t_dec = MRS._ts_to_session_sec(e['entryTs'], open_us)
        t_entry = MRS._ts_to_session_sec(e.get('actualEntryTs') or e['entryTs'], open_us)
        t_exit = MRS._ts_to_session_sec(e.get('actualExitTs') or e['exitTs'], open_us)

        entry_rec = ewma_lut.get(sd_eff)
        sigma_ewma = None
        if entry_rec is not None:
            c_sec = F2G.cutoff_bar_sec(t_dec)
            val = F2G.lookup_decayed_ewma(entry_rec, c_sec, span)
            if val is not None and math.isfinite(val) and val > 0:
                sigma_ewma = float(val)

        is_rth = (str(e['sessionType']) == 'RTH')
        side = 1.0 if str(e['direction']) == 'LONG' else -1.0
        rows.append({
            'id': idx + 1,
            'session_date': sd_eff,
            'rth': is_rth,
            'family': fam,
            'sigma_ewma': sigma_ewma,
            'dollars_1ct': float(e['pnlLag']),
            't_dec': float(t_dec),
            't_entry': float(t_entry),
            't_exit': float(t_exit),
            'entry_price': float(e['entryPrice']),
            'side': side,
        })

    ev_df = pd.DataFrame(rows).sort_values(['session_date', 't_dec', 'id']).reset_index(drop=True)
    records_by_day = {}
    for d, day_df in ev_df.groupby('session_date', sort=True):
        min_grp = min_by_date.get(d)
        open_us = store.session_open_utc_us(d)
        y_iv = oof_ridge.get(d)
        sigma_iv_d = MRFS.compute_sigma_iv(y_iv, kappa_iv=MRFS.KAPPA_IV) if y_iv is not None else None
        sigma_garch_rth = lookup_garch_forecast_for_session_typed(
            d, True, garch_by_date, garch_sorted, kappa_g_rth, kappa_g_glx
        )
        sigma_garch_glx = lookup_garch_forecast_for_session_typed(
            d, False, garch_by_date, garch_sorted, kappa_g_rth, kappa_g_glx
        )

        day_recs = []
        for r in day_df.itertuples():
            is_rth = bool(r.rth)
            sigma_ewma = float(r.sigma_ewma) if (r.sigma_ewma is not None and pd.notna(r.sigma_ewma)) else None
            sigma_iv = sigma_iv_d if is_rth else None
            sigma_garch = sigma_garch_rth if is_rth else sigma_garch_glx
            weights = {
                'BASELINE_EWMA': 1.0,
                'IV_RIDGE_MAX': compute_sizing_weight(sigma_ewma, sigma_iv),
                'GARCH_MAX': compute_sizing_weight(sigma_ewma, sigma_garch),
            }
            mtm_path = MRFSH._build_1m_mtm_path(min_grp, r.entry_price, r.side, r.t_entry, r.t_exit, open_us)
            day_recs.append({
                'id': int(r.id),
                'session_date': d,
                'rth': is_rth,
                't_dec': float(r.t_dec),
                'sigma_ewma': sigma_ewma,
                'sigma_iv': sigma_iv,
                'sigma_garch': sigma_garch,
                'weights': weights,
                'filled': True,
                't_entry': float(r.t_entry),
                't_exit': float(r.t_exit),
                'dollars_1ct': float(r.dollars_1ct),
                'mtm_path': mtm_path,
            })
        records_by_day[d] = {'fires': day_recs}

    return records_by_day, {'globex_date_fixed': globex_fixed, 'total_fires': int(len(ev_df)), 'sessions': len(records_by_day)}


def prepare_2026_direct_records(garch_by_date, kappa_g_rth, kappa_g_glx):
    """Build 2026-07-09..2026-11-20 fire_sim records using effective_session_date and typed GARCH."""
    sim_df, minutes_df, _, ewma_lut, span, _, _, _ = MRFS._load_sim_and_minutes()
    win_df = sim_df[
        (sim_df['session_date'].astype(str) >= BLOCK_2026_FROM)
        & (sim_df['session_date'].astype(str) <= BLOCK_2026_TO)
    ].copy()
    MRFS.assert_no_sealed(win_df['session_date'].unique(), 'block_2026_dates')

    iv_by_date = MRFS.compute_iv_ridge_sigma_by_date(BLOCK_2026_FROM, BLOCK_2026_TO)
    garch_sorted = sorted(garch_by_date.keys())
    eval_dates = sorted(win_df['session_date'].astype(str).unique())

    records_by_day = {}
    for d in eval_dates:
        sess_fires = win_df[win_df['session_date'].astype(str) == d]
        if len(sess_fires) == 0:
            continue
        open_us = store.session_open_utc_us(d)
        sess_close_s = MRFS.FS.session_close_sec(d)
        sess_ticks = store.load_session(d, 'NQ')
        sigma_iv_d = iv_by_date.get(d)
        sigma_garch_rth = lookup_garch_forecast_for_session_typed(
            d, True, garch_by_date, garch_sorted, kappa_g_rth, kappa_g_glx
        )
        sigma_garch_glx = lookup_garch_forecast_for_session_typed(
            d, False, garch_by_date, garch_sorted, kappa_g_rth, kappa_g_glx
        )

        fires_list = sorted(
            sess_fires.itertuples(),
            key=lambda r: (MRS._ts_to_session_sec(r.fired_at, open_us), int(r.id)),
        )
        day_recs = []
        for r in fires_list:
            sd_eff = MRFS.effective_session_date(r.fired_at)
            if sd_eff != d:
                raise RuntimeError(f'2026 fire_sim session_date mismatch: {d} vs {sd_eff}')
            t_dec = MRS._ts_to_session_sec(r.fired_at, open_us)
            is_rth = (str(r.session) == 'RTH')
            sigma_ewma = float(r.sigma_at_fire) if (r.sigma_at_fire is not None and pd.notna(r.sigma_at_fire)) else None
            sigma_iv = sigma_iv_d if is_rth else None
            sigma_garch = sigma_garch_rth if is_rth else sigma_garch_glx
            weights = {
                'BASELINE_EWMA': 1.0,
                'IV_RIDGE_MAX': compute_sizing_weight(sigma_ewma, sigma_iv),
                'GARCH_MAX': compute_sizing_weight(sigma_ewma, sigma_garch),
            }
            sim_res = MRS._simulate_fire_with_mtm(r, sess_ticks, open_us, sess_close_s)
            filled = bool(sim_res is not None and sim_res.get('filled'))
            day_recs.append({
                'id': int(r.id),
                'session_date': d,
                'rth': is_rth,
                't_dec': float(t_dec),
                'sigma_ewma': sigma_ewma,
                'sigma_iv': sigma_iv,
                'sigma_garch': sigma_garch,
                'weights': weights,
                'filled': filled,
                't_entry': float(sim_res['t_entry']) if filled else 0.0,
                't_exit': float(sim_res['t_exit']) if filled else 0.0,
                'dollars_1ct': float(sim_res['dollars']) if filled else 0.0,
                'mtm_path': sim_res.get('mtm_path', []) if filled else [],
            })
        records_by_day[d] = {'fires': day_recs}

    return records_by_day


def _max_dd_mag(pnl_seq):
    """Positive magnitude of peak-to-trough drawdown over a sequence of daily P&Ls."""
    if len(pnl_seq) == 0:
        return 0.0
    cum = np.cumsum(pnl_seq)
    peaks = np.maximum.accumulate(np.concatenate(([0.0], cum)))[1:]
    dd = np.maximum(0.0, peaks - cum)
    return float(np.max(dd))


def _direct_session_summary(daily_pnl, any_bind_arr, base_daily_pnl):
    """Compute direct per-session metrics (SD, maxDD, P5, worst day, worst-5% tail flag share)."""
    total = float(np.sum(daily_pnl))
    mean_d = float(np.mean(daily_pnl))
    sd_d = float(np.std(daily_pnl, ddof=1)) if len(daily_pnl) > 1 else 0.0
    p5 = float(np.quantile(daily_pnl, 0.05))
    worst = float(np.min(daily_pnl))
    dd_mag = _max_dd_mag(daily_pnl)

    base_p5 = float(np.quantile(base_daily_pnl, 0.05))
    tail_mask = base_daily_pnl <= base_p5
    n_tail = int(np.sum(tail_mask))
    tail_flag_share = float(np.mean(any_bind_arr[tail_mask])) if n_tail > 0 else 0.0
    return {
        'total_pnl': round(total, 2),
        'mean_day_pnl': round(mean_d, 2),
        'session_pnl_sd': round(sd_d, 2),
        'p5_day_pnl': round(p5, 2),
        'worst_day_pnl': round(worst, 2),
        'max_drawdown': round(-dd_mag, 2),
        'max_dd_mag': round(dd_mag, 2),
        'any_bind_day_share': round(float(np.mean(any_bind_arr)), 4),
        'worst_5pct_days_n': n_tail,
        'worst_5pct_tail_flag_share': round(tail_flag_share, 4),
    }


def _simulate_mc_paths_fast(delta_eod, min_intraday_delta, idx_mat):
    """Vectorized EvaluationAccount MC without EVALUATION_HALT or Kelly veto (ONLY breach and pass)."""
    n_paths, horizon = idx_mat.shape
    realized = np.zeros(n_paths, dtype=float)
    best_eod = np.zeros(n_paths, dtype=float)
    floor = np.full(n_paths, -2000.0, dtype=float)
    active = np.ones(n_paths, dtype=bool)
    breached = np.zeros(n_paths, dtype=bool)
    passed = np.zeros(n_paths, dtype=bool)

    for step in range(horizon):
        if not np.any(active):
            break
        d_idx = idx_mat[active, step]
        r_act = realized[active]
        f_act = floor[active]
        b_act = best_eod[active]

        hit_breach = (r_act + min_intraday_delta[d_idx]) <= f_act
        r_next = r_act + delta_eod[d_idx]
        b_next = np.maximum(b_act, r_next)
        f_next = np.minimum(1000.0, b_next - 2000.0)
        hit_pass = (~hit_breach) & (b_next >= 3000.0)

        act_indices = np.flatnonzero(active)
        breached[act_indices[hit_breach]] = True
        passed[act_indices[hit_pass]] = True
        realized[act_indices] = r_next
        best_eod[act_indices] = b_next
        floor[act_indices] = f_next
        active[act_indices[hit_breach | hit_pass]] = False

    n_b = int(np.sum(breached))
    n_p = int(np.sum(passed))
    return n_b / n_paths, n_p / n_paths, (n_paths - n_b - n_p) / n_paths


def evaluate_direct_window(
    records_by_day,
    cand_arm,
    b_outer=250,
    m_inner=200,
    horizon_days=250,
    b_full=1000,
    seed=20261124,
    label='window',
):
    """Evaluate BASELINE_EWMA vs cand_arm under Amendment A3 direct volatility-sizing."""
    dates = sorted(records_by_day.keys())
    g = len(dates)
    if g < 2:
        return {'error': 'insufficient_sessions', 'sessions': g}

    arms = ('BASELINE_EWMA', cand_arm)
    delta_eod = {a: np.zeros(g, dtype=float) for a in arms}
    min_intra = {a: np.zeros(g, dtype=float) for a in arms}
    any_bind = {a: np.zeros(g, dtype=bool) for a in arms}

    tot_fires = rth_fires = glx_fires = 0
    cand_cov = cand_bind = rth_cov = rth_bind = glx_cov = glx_bind = 0
    for i, d in enumerate(dates):
        fires = records_by_day[d]['fires']
        tot_fires += len(fires)
        for rec in fires:
            if rec['rth']:
                rth_fires += 1
            else:
                glx_fires += 1
            sf = rec['sigma_iv'] if cand_arm == 'IV_RIDGE_MAX' else rec['sigma_garch']
            se = rec['sigma_ewma']
            if sf is not None and se is not None:
                cand_cov += 1
                if rec['rth']:
                    rth_cov += 1
                else:
                    glx_cov += 1
                if sf > se:
                    cand_bind += 1
                    if rec['rth']:
                        rth_bind += 1
                    else:
                        glx_bind += 1
        for a in arms:
            de, mi, ab = compute_day_transition(fires, a)
            delta_eod[a][i] = de
            min_intra[a][i] = mi
            any_bind[a][i] = ab

    direct = {
        a: _direct_session_summary(delta_eod[a], any_bind[a], delta_eod['BASELINE_EWMA'])
        for a in arms
    }

    rng = np.random.default_rng(seed)
    full_idx_mat = rng.integers(0, g, size=(b_full, horizon_days))
    full_mc = {}
    for a in arms:
        pb, pp, pu = _simulate_mc_paths_fast(delta_eod[a], min_intra[a], full_idx_mat)
        full_mc[a] = {'p_breach': round(pb, 4), 'p_pass': round(pp, 4), 'p_undecided': round(pu, 4)}

    outer_p_breach = {a: np.zeros(b_outer, dtype=float) for a in arms}
    outer_p_pass = {a: np.zeros(b_outer, dtype=float) for a in arms}
    outer_p5 = {a: np.zeros(b_outer, dtype=float) for a in arms}
    outer_maxdd = {a: np.zeros(b_outer, dtype=float) for a in arms}
    outer_sd = {a: np.zeros(b_outer, dtype=float) for a in arms}

    t0 = time.time()
    for b_i in range(b_outer):
        block_days = rng.integers(0, g, size=g)
        inner_pos = rng.integers(0, g, size=(m_inner, horizon_days))
        inner_idx_mat = block_days[inner_pos]
        for a in arms:
            pb, pp, _ = _simulate_mc_paths_fast(delta_eod[a], min_intra[a], inner_idx_mat)
            outer_p_breach[a][b_i] = pb
            outer_p_pass[a][b_i] = pp
            pnl_b = delta_eod[a][block_days]
            outer_p5[a][b_i] = float(np.quantile(pnl_b, 0.05))
            outer_maxdd[a][b_i] = _max_dd_mag(pnl_b)
            outer_sd[a][b_i] = float(np.std(pnl_b, ddof=1))
        if (b_i + 1) % max(1, b_outer // 5) == 0 or (b_i + 1) == b_outer:
            print(f'[{label}] {cand_arm} day_block {b_i + 1}/{b_outer} elapsed={time.time() - t0:.2f}s', flush=True)

    z_mde = float(stats.norm.ppf(1.0 - 0.05 / N_TESTS_A3) + stats.norm.ppf(0.80))

    def _paired_stat(diff_arr, ndigits=4):
        m = float(np.mean(diff_arr))
        se = float(np.std(diff_arr, ddof=1)) if b_outer > 1 else 0.0
        ci = [float(np.quantile(diff_arr, 0.025)), float(np.quantile(diff_arr, 0.975))]
        p_one = float(stats.norm.cdf(m / se)) if se > 0 else (1.0 if m >= 0 else 0.0)
        return {
            'mean': round(m, ndigits),
            'se': round(se, ndigits),
            'ci95': [round(ci[0], ndigits), round(ci[1], ndigits)],
            'p_one_sided': round(p_one, 6),
            'mde_80_holm': round(z_mde * se, ndigits),
        }

    # Note: lower worst-5% day loss => (-p5_arm) - (-p5_base) = p5_base - p5_arm < 0
    delta_p5_loss = outer_p5['BASELINE_EWMA'] - outer_p5[cand_arm]
    delta_maxdd_loss = outer_maxdd[cand_arm] - outer_maxdd['BASELINE_EWMA']
    delta_sd = outer_sd[cand_arm] - outer_sd['BASELINE_EWMA']
    delta_p_breach = outer_p_breach[cand_arm] - outer_p_breach['BASELINE_EWMA']
    delta_p_pass = outer_p_pass[cand_arm] - outer_p_pass['BASELINE_EWMA']

    day_block_mc = {
        a: {
            'p_breach': round(float(outer_p_breach[a].mean()), 4),
            'p_pass': round(float(outer_p_pass[a].mean()), 4),
        }
        for a in arms
    }

    return {
        'sessions': g,
        'total_fires': tot_fires,
        'rth_fires': rth_fires,
        'glx_fires': glx_fires,
        'binding': {
            'covered': cand_cov,
            'bind': cand_bind,
            'bind_share': round(cand_bind / cand_cov, 4) if cand_cov > 0 else 0.0,
            'rth_covered': rth_cov,
            'rth_bind': rth_bind,
            'rth_bind_share': round(rth_bind / rth_cov, 4) if rth_cov > 0 else 0.0,
            'glx_covered': glx_cov,
            'glx_bind': glx_bind,
            'glx_bind_share': round(glx_bind / glx_cov, 4) if glx_cov > 0 else 0.0,
        },
        'direct_chronological': direct,
        'full_mc_1000': full_mc,
        'day_block_mc': day_block_mc,
        'paired_vs_baseline': {
            'delta_p5_day_loss': _paired_stat(delta_p5_loss, ndigits=2),
            'delta_maxdd_loss': _paired_stat(delta_maxdd_loss, ndigits=2),
            'delta_session_sd': _paired_stat(delta_sd, ndigits=2),
            'delta_p_breach': _paired_stat(delta_p_breach, ndigits=4),
            'delta_p_pass': _paired_stat(delta_p_pass, ndigits=4),
        },
    }


def holm_adjust(p_map):
    ordered = sorted(p_map.items(), key=lambda kv: kv[1])
    out = {}
    prev = 0.0
    m = len(ordered)
    for rank, (k, pv) in enumerate(ordered):
        adj = min(1.0, max(prev, pv * (m - rank)))
        prev = adj
        out[k] = round(adj, 6)
    return out


def _subset_days(records_by_day, pred):
    return {d: v for d, v in records_by_day.items() if pred(d)}


def main():
    p = argparse.ArgumentParser(description='J46 Amendment A3 Direct Volatility-Sizing Yardstick')
    p.add_argument('--events', default=os.path.join(ROOT, 'scratch', 'j44_explore_primary.json'))
    p.add_argument('--iv-cache', default=os.path.join(ROOT, 'scratch', 'j44_iv_oof_ridge.json'))
    p.add_argument('--out', default=os.path.join(ROOT, 'reports', 'model_r_direct_vol_sizing_20261123.json'))
    p.add_argument('--b-outer', type=int, default=250)
    p.add_argument('--m-inner', type=int, default=200)
    p.add_argument('--b-full', type=int, default=1000)
    p.add_argument('--horizon', type=int, default=250)
    p.add_argument('--seed', type=int, default=20261124)
    args = p.parse_args()

    look_info = MRFS.log_look_via_node(
        family=PREREG_FAMILY_A3,
        data_window=f'{EXPLORE_FROM}..{EXPLORE_TO} + {BLOCK_2026_FROM}..{BLOCK_2026_TO}',
        kind='EXPLORE',
        tests=N_TESTS_A3,
        label='J46 Amendment A3 direct volatility-sizing yardstick (ARM_2 IV_RIDGE_MAX, ARM_3 GARCH_MAX)',
        script_rel='scripts/fire_sim/model_r_direct_vol_sizing.py',
        prereg_rel=PREREG_DOC,
    )
    print(f'[J46] look_id={look_info}', flush=True)

    # Recalibrate kappa_G per session type on Explore ONLY, and print BEFORE any outcomes
    nq_min_path = os.path.join(MAIN_ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet')
    minutes_exp = pd.read_parquet(nq_min_path)
    minutes_exp = minutes_exp[minutes_exp['date'].astype(str) <= EXPLORE_TO].copy()
    MRFS.assert_no_sealed(minutes_exp['date'].unique(), 'kappa_g_minutes')
    span = MRS._load_ewma_span()
    ewma_exp = MRS.build_ewma_sigma_lut(minutes_exp, span)
    garch_exp = MRFS.load_garch_vol_scale_by_date(max_date=EXPLORE_TO)
    kappa_cal = compute_kappa_g_by_session_type(garch_exp, ewma_exp, start_date='2023-08-03', end_date=EXPLORE_TO)
    print(f'[J46] Recalibrated kappa_G (Explore only, printed BEFORE outcomes): {json.dumps(kappa_cal)}', flush=True)

    oof_ridge = MRFSH.load_or_build_iv_oof_ridge(args.iv_cache)
    oof_dates_set = set(oof_ridge.keys())

    # 1. Explore Positive-EV 4 MM families
    rec_pos, meta_pos = prepare_explore_direct_records(
        args.events, oof_ridge, garch_exp, kappa_cal['kappa_g_rth'], kappa_cal['kappa_g_glx'],
        family_filter=POS_EV_MM_FAMILIES,
    )
    # 2. Explore FAILED_SWEEP_REVERSAL (reported separately)
    rec_fsr, meta_fsr = prepare_explore_direct_records(
        args.events, oof_ridge, garch_exp, kappa_cal['kappa_g_rth'], kappa_cal['kappa_g_glx'],
        family_filter={NEG_EV_MM_FAMILY},
    )
    # 3. 2026-07-09..2026-11-20 fire_sim block
    garch_all_unsealed = MRFS.load_garch_vol_scale_by_date(max_date=BLOCK_2026_TO)
    rec_2026 = prepare_2026_direct_records(garch_all_unsealed, kappa_cal['kappa_g_rth'], kappa_cal['kappa_g_glx'])

    print(f'[J46] Explore pos_ev_4: {meta_pos} | FAILED_SWEEP_REV: {meta_fsr} | 2026 block: {len(rec_2026)} sessions', flush=True)

    results = {
        'look_id': look_info,
        'kappa_g_calibration': kappa_cal,
        'meta': {'pos_ev_4': meta_pos, 'failed_sweep_rev': meta_fsr, 'block_2026_sessions': len(rec_2026)},
        'pos_ev_4': {'GARCH_MAX': {}, 'IV_RIDGE_MAX': {}},
        'failed_sweep_rev': {'GARCH_MAX': {}, 'IV_RIDGE_MAX': {}},
        'block_2026': {'GARCH_MAX': {}, 'IV_RIDGE_MAX': {}},
    }

    # Run GARCH_MAX & IV_RIDGE_MAX on Explore pos_ev_4
    results['pos_ev_4']['GARCH_MAX']['full'] = evaluate_direct_window(
        rec_pos, 'GARCH_MAX', args.b_outer, args.m_inner, args.horizon, args.b_full, args.seed, 'POS_GARCH_FULL'
    )
    results['pos_ev_4']['GARCH_MAX']['half_A'] = evaluate_direct_window(
        _subset_days(rec_pos, lambda d: d <= HALF_A_END), 'GARCH_MAX',
        args.b_outer, args.m_inner, args.horizon, args.b_full, args.seed + 1, 'POS_GARCH_HA'
    )
    results['pos_ev_4']['GARCH_MAX']['half_B'] = evaluate_direct_window(
        _subset_days(rec_pos, lambda d: d >= HALF_B_START), 'GARCH_MAX',
        args.b_outer, args.m_inner, args.horizon, args.b_full, args.seed + 2, 'POS_GARCH_HB'
    )
    results['pos_ev_4']['IV_RIDGE_MAX']['full_oof'] = evaluate_direct_window(
        _subset_days(rec_pos, lambda d: d in oof_dates_set), 'IV_RIDGE_MAX',
        args.b_outer, args.m_inner, args.horizon, args.b_full, args.seed + 10, 'POS_IV_OOF'
    )
    results['pos_ev_4']['IV_RIDGE_MAX']['half_B'] = evaluate_direct_window(
        _subset_days(rec_pos, lambda d: d in oof_dates_set and d >= HALF_B_START), 'IV_RIDGE_MAX',
        args.b_outer, args.m_inner, args.horizon, args.b_full, args.seed + 12, 'POS_IV_HB'
    )

    # FAILED_SWEEP_REVERSAL separately
    results['failed_sweep_rev']['GARCH_MAX']['full'] = evaluate_direct_window(
        rec_fsr, 'GARCH_MAX', args.b_outer, args.m_inner, args.horizon, args.b_full, args.seed + 20, 'FSR_GARCH_FULL'
    )
    results['failed_sweep_rev']['IV_RIDGE_MAX']['full_oof'] = evaluate_direct_window(
        _subset_days(rec_fsr, lambda d: d in oof_dates_set), 'IV_RIDGE_MAX',
        args.b_outer, args.m_inner, args.horizon, args.b_full, args.seed + 21, 'FSR_IV_OOF'
    )

    # 2026-07-09..2026-11-20 fire_sim block
    results['block_2026']['GARCH_MAX']['full'] = evaluate_direct_window(
        rec_2026, 'GARCH_MAX', args.b_outer, args.m_inner, args.horizon, args.b_full, args.seed + 30, '2026_GARCH'
    )
    results['block_2026']['IV_RIDGE_MAX']['full'] = evaluate_direct_window(
        rec_2026, 'IV_RIDGE_MAX', args.b_outer, args.m_inner, args.horizon, args.b_full, args.seed + 31, '2026_IV'
    )

    # Holm m = 2 on Explore pos_ev_4 (primary historical sample) and on 2026 block
    holm_exp_p5 = holm_adjust({
        'GARCH_MAX': results['pos_ev_4']['GARCH_MAX']['full']['paired_vs_baseline']['delta_p5_day_loss']['p_one_sided'],
        'IV_RIDGE_MAX': results['pos_ev_4']['IV_RIDGE_MAX']['full_oof']['paired_vs_baseline']['delta_p5_day_loss']['p_one_sided'],
    })
    holm_exp_dd = holm_adjust({
        'GARCH_MAX': results['pos_ev_4']['GARCH_MAX']['full']['paired_vs_baseline']['delta_maxdd_loss']['p_one_sided'],
        'IV_RIDGE_MAX': results['pos_ev_4']['IV_RIDGE_MAX']['full_oof']['paired_vs_baseline']['delta_maxdd_loss']['p_one_sided'],
    })
    holm_26_p5 = holm_adjust({
        'GARCH_MAX': results['block_2026']['GARCH_MAX']['full']['paired_vs_baseline']['delta_p5_day_loss']['p_one_sided'],
        'IV_RIDGE_MAX': results['block_2026']['IV_RIDGE_MAX']['full']['paired_vs_baseline']['delta_p5_day_loss']['p_one_sided'],
    })
    holm_26_dd = holm_adjust({
        'GARCH_MAX': results['block_2026']['GARCH_MAX']['full']['paired_vs_baseline']['delta_maxdd_loss']['p_one_sided'],
        'IV_RIDGE_MAX': results['block_2026']['IV_RIDGE_MAX']['full']['paired_vs_baseline']['delta_maxdd_loss']['p_one_sided'],
    })

    verdicts = {}
    for arm, exp_key, exp_halves in (
        ('GARCH_MAX', 'full', ('half_A', 'half_B')),
        ('IV_RIDGE_MAX', 'full_oof', ('half_B',)),
    ):
        pe = results['pos_ev_4'][arm][exp_key]['paired_vs_baseline']
        p26 = results['block_2026'][arm]['full']['paired_vs_baseline']
        p5_ok = holm_exp_p5[arm] < 0.05 and pe['delta_p5_day_loss']['ci95'][1] < 0.0
        dd_ok = holm_exp_dd[arm] < 0.05 and pe['delta_maxdd_loss']['ci95'][1] < 0.0
        pass_ok = (pe['delta_p_pass']['mean'] >= -0.02) and (p26['delta_p_pass']['mean'] >= -0.02)
        halves_dir_ok = all(
            results['pos_ev_4'][arm][h]['paired_vs_baseline']['delta_p5_day_loss']['mean'] <= 0.0
            and results['pos_ev_4'][arm][h]['paired_vs_baseline']['delta_maxdd_loss']['mean'] <= 0.0
            for h in exp_halves
        )
        b26_dir_ok = (
            p26['delta_p5_day_loss']['mean'] <= 0.0
            and p26['delta_maxdd_loss']['mean'] <= 0.0
        )
        passed = bool(p5_ok and dd_ok and pass_ok and halves_dir_ok and b26_dir_ok)
        verdicts[arm] = {
            'explore_mde_p5_loss': pe['delta_p5_day_loss']['mde_80_holm'],
            'explore_mde_maxdd_loss': pe['delta_maxdd_loss']['mde_80_holm'],
            'explore_mde_p_breach': pe['delta_p_breach']['mde_80_holm'],
            'block26_mde_p5_loss': p26['delta_p5_day_loss']['mde_80_holm'],
            'block26_mde_maxdd_loss': p26['delta_maxdd_loss']['mde_80_holm'],
            'block26_mde_p_breach': p26['delta_p_breach']['mde_80_holm'],
            'holm_exp_p5': holm_exp_p5[arm],
            'holm_exp_dd': holm_exp_dd[arm],
            'holm_26_p5': holm_26_p5[arm],
            'holm_26_dd': holm_26_dd[arm],
            'p5_bound_ok': bool(p5_ok),
            'maxdd_bound_ok': bool(dd_ok),
            'p_pass_non_inferior_ok': bool(pass_ok),
            'halves_same_dir_ok': bool(halves_dir_ok),
            'block26_same_dir_ok': bool(b26_dir_ok),
            'verdict': 'PASS_CONTINUE_FORWARD' if passed else 'FAIL',
        }

    results['holm'] = {
        'explore_p5': holm_exp_p5,
        'explore_dd': holm_exp_dd,
        'block26_p5': holm_26_p5,
        'block26_dd': holm_26_dd,
    }
    results['verdicts'] = verdicts

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, 'w', encoding='utf-8') as f:
        json.dump(results, f, indent=2)
    print(f'\n[J46] Wrote results to {args.out}', flush=True)
    print(json.dumps(verdicts, indent=2), flush=True)


if __name__ == '__main__':
    main()
