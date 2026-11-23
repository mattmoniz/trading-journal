"""Globex exit / stop / target / regime-skip variants on the LIVE delay band (Job J20).

Population: clean Globex MARKET_MECHANICS fires (leaderboard.load_clean_sim_data:
  is_cluster_primary, pass_real, create_lag_min <= 5m, valid_geometry, cv-051 excluded,
  blind SIM_FORWARD_TEST rows EXCLUDED, session = GLOBEX, STOP_TARGET_EXPIRY exit model),
  2026-07-09..2026-11-20. Sealed window 2025-05-17..2026-06-14 is NEVER read (asserted).
  POC_ROTATION_JOIN (TIMED_STOP_EXPIRY, APPROXIMATE parity corr 0.46) and the 24 types
  demoted on 2026-11-22 (scripts/sim1_demote_manual.mjs --list) are reported separately
  from the Sim1-active Headline cohort.

Arms (all on fills.live_band + scratch/fire_sim/live_lag.json; fixed before reading outcomes):
  A0 DESIGNED     : setup's own stop / target / expiry.
  A1 VOL_SCALED   : stop and target distances multiplied by r = clip(sigma_fire / seg_median_60, 0.5, 2.0),
                    sigma = features_2g ewma_sigma (causal cv-118; preserves stop/target ratio cv-002).
  A2 RUNNER_SNAP  : at first target touch, if sigma_touch > sigma_fire (causal Globex EWMA expanding),
                    cancel target, snap stop to t1 (cv-035 floor-preserving), exit at designed expiry
                    or snapped stop; else exit at target.
  A3 REGIME_SKIP  : skip fire when ewma_sigma >= rolling 60-session P67 (G0 rule, claim
                    msm_g0_globex_hmm_explore_20261122); skipped fires yield $0 in paired portfolio
                    comparison (also reports conditional taken vs all).

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/globex_exit_variants.py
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

import fills
import events as EV
import features_2g as F2G
import fire_sim as FS
import leaderboard as LB
import model_r_shadow as MR
from simulate_fires import (
    SEALED_START,
    SEALED_END,
    _ts_to_session_sec,
    load_lag_classification,
)

if not os.path.exists(os.path.join(LB.ROOT, 'node_modules')) and os.path.exists(os.path.join(MAIN_ROOT, 'node_modules')):
    LB.ROOT = MAIN_ROOT

DATE_START = '2026-07-09'
DATE_END = '2026-11-20'
H1_START = '2026-07-09'
H1_END = '2026-10-10'
H2_START = '2026-10-13'
H2_END = '2026-11-20'
POST_SEAL_MIN = '2026-06-15'

ROLLING_SESSIONS = 60
MIN_REF_SESSIONS = 15
A1_RATIO_LO = 0.5
A1_RATIO_HI = 2.0
A3_PCTL = 66.6667

SEED = 20261122
N_BOOT = 10000
N_EVAL_REPS = 1000
EVAL_MAX_DAYS = 250
N_PLACEBO_DRAWS = 200
ALPHA_TWO_SIDED = 0.05
ALPHA_ONE_SIDED = 0.025  # corresponds to 95% two-sided CI lower bound > 0

LOOK_FAMILY = 'globex_exit_variants_explore_20261122'


def log_explore_look():
    """Log ONE EXPLORE look (tests=3) via scripts/msm/log_look.mjs before reading any outcomes."""
    payload = {
        'family': LOOK_FAMILY,
        'dataWindow': f'{DATE_START}..{DATE_END} (clean Globex MARKET_MECHANICS, post-seal)',
        'kind': 'EXPLORE',
        'tests': 3,
        'label': 'J20 Globex exit variants: A1 vol-scaled stop/target, A2 causal EWMA runner_snap, A3 G0 EWMA>=P67 skip vs A0 designed on LIVE band',
        'script': 'scripts/fire_sim/globex_exit_variants.py',
        'ref': LOOK_FAMILY,
    }
    log_js = os.path.join(MAIN_ROOT, 'scripts', 'msm', 'log_look.mjs')
    r = subprocess.run(['node', log_js, json.dumps(payload)], capture_output=True, text=True, cwd=MAIN_ROOT)
    if r.returncode != 0:
        raise RuntimeError(f'log_look.mjs failed: {r.stderr or r.stdout}')
    res = json.loads(r.stdout.strip().splitlines()[-1])
    if res.get('id') is None:
        from ml_meta_labeling.db import get_connection
        conn = get_connection()
        try:
            conn.set_session(readonly=True)
            with conn.cursor() as cur:
                cur.execute('SELECT id FROM research_looks WHERE ref = %s', (payload['ref'],))
                row = cur.fetchone()
                res['id'] = int(row[0]) if row else None
        finally:
            conn.close()
    return res['id']


def load_demoted_types():
    """Load the manually demoted Sim1 types via scripts/sim1_demote_manual.mjs --list."""
    script = os.path.join(MAIN_ROOT, 'scripts', 'sim1_demote_manual.mjs')
    r = subprocess.run(['node', script, '--list'], capture_output=True, text=True, cwd=MAIN_ROOT)
    if r.returncode != 0:
        raise RuntimeError(f'sim1_demote_manual.mjs --list failed: {r.stderr or r.stdout}')
    demoted = set()
    for line in r.stdout.splitlines():
        parts = line.strip().split()
        if len(parts) >= 2 and parts[0] == 'DEMOTED':
            demoted.add(parts[1])
    return demoted


def assert_no_sealed(dates_iter, label='data'):
    """Assert zero rows fall inside the sealed window 2025-05-17..2026-06-14."""
    s = pd.Series(list(dates_iter), dtype=str)
    bad = s[(s >= SEALED_START) & (s <= SEALED_END)]
    if len(bad) > 0:
        raise RuntimeError(f'Sealed window violation ({SEALED_START}..{SEALED_END}) in {label}: {len(bad)} rows')


def build_globex_ewma_context(minutes_df, span=None, rolling_sessions=ROLLING_SESSIONS, min_sessions=MIN_REF_SESSIONS):
    """Build causal Globex EWMA sigma LUT plus rolling 60-session segment medians (A1) and pooled P67 (A3).

    Strictly causal (cv-118):
      - Uses only post-seal minutes (date >= 2026-06-15); asserts zero sealed rows.
      - ewma_lut[d] holds (grid, sigma_after) evaluated at closed bar starts.
      - seg_median[d][seg_name] and p67[d] use ONLY clean Globex sessions strictly < d.
    """
    if span is None:
        span = F2G.load_ewma_span()

    mn = minutes_df.copy()
    mn['date'] = mn['date'].astype(str)
    assert_no_sealed(mn['date'], label='NQ_minutes')
    mn = mn[mn['date'] >= POST_SEAL_MIN].sort_values(['date', 'sec']).reset_index(drop=True)
    if len(mn) == 0:
        return {'span': int(span), 'ewma_lut': {}, 'seg_median': {}, 'p67': {}}

    bad_dates = F2G.load_bad_dates()
    raw_sessions = EV.build_all(mn)
    ewma_lut = F2G.compute_ewma_lut(raw_sessions, span)

    dec_secs = np.arange(60, F2G.GLOBEX_END_S, 60, dtype=np.float64)
    c_secs = dec_secs - 60.0
    seg_names = [F2G.segment_of(t)[1] for t in dec_secs]

    seg_sigma_by_date = {}
    all_sigma_by_date = {}
    all_dates = sorted(ewma_lut.keys())

    for d in all_dates:
        if d in bad_dates:
            continue
        entry = ewma_lut[d]
        vals = np.array([F2G.lookup_decayed_ewma(entry, int(cs), span) for cs in c_secs], dtype=np.float64)
        ok = np.isfinite(vals) & (vals > 0)
        if not ok.any():
            continue
        all_sigma_by_date[d] = vals[ok]
        for s_name, _, _ in F2G.SEGMENTS:
            m = ok & np.array([sn == s_name for sn in seg_names], dtype=bool)
            if m.any():
                seg_sigma_by_date[(d, s_name)] = vals[m]

    clean_dates = sorted(all_sigma_by_date.keys())
    seg_median = {}
    p67 = {}

    for d in all_dates:
        prior = [x for x in clean_dates if x < d][-rolling_sessions:]
        if len(prior) < min_sessions:
            seg_median[d] = {}
            p67[d] = np.nan
            continue
        pool_all = np.concatenate([all_sigma_by_date[x] for x in prior])
        p67[d] = float(np.percentile(pool_all, A3_PCTL))
        s_map = {}
        for s_name, _, _ in F2G.SEGMENTS:
            parts = [seg_sigma_by_date[(x, s_name)] for x in prior if (x, s_name) in seg_sigma_by_date]
            if parts:
                s_map[s_name] = float(np.median(np.concatenate(parts)))
        seg_median[d] = s_map

    return {
        'span': int(span),
        'ewma_lut': ewma_lut,
        'seg_median': seg_median,
        'p67': p67,
    }


def lookup_causal_sigma(ewma_ctx, session_date, t_sec):
    """Causal EWMA sigma at decision/touch time t_sec (cv-118: uses bars closed strictly before t_sec)."""
    entry = ewma_ctx['ewma_lut'].get(str(session_date))
    if entry is None:
        return None
    c_sec = F2G.cutoff_bar_sec(float(t_sec))
    val = F2G.lookup_decayed_ewma(entry, c_sec, ewma_ctx['span'])
    return float(val) if (val is not None and math.isfinite(val) and val > 0) else None


def compute_a1_scaled_geometry(entry_lo, entry_hi, stop, t1, side, sigma_fire, seg_median):
    """Compute A1 vol-scaled (stop, t1, r_scale) preserving stop/target ratio (cv-002)."""
    entry_ref = 0.5 * (float(entry_lo) + float(entry_hi))
    stop_dist = abs(entry_ref - float(stop))
    t1_dist = abs(float(t1) - entry_ref)
    if (
        sigma_fire is not None and math.isfinite(sigma_fire) and sigma_fire > 0
        and seg_median is not None and math.isfinite(seg_median) and seg_median > 0
    ):
        r_scale = float(np.clip(float(sigma_fire) / float(seg_median), A1_RATIO_LO, A1_RATIO_HI))
    else:
        r_scale = 1.0
    scaled_stop = entry_ref - side * (stop_dist * r_scale)
    scaled_t1 = entry_ref + side * (t1_dist * r_scale)
    return float(scaled_stop), float(scaled_t1), r_scale


def make_globex_ewma_expanding_predicate(ewma_ctx, session_date, t_dec, sigma_fire):
    """Causal A2 predicate: at first t1 touch, returns True iff sigma_touch > sigma_fire (cv-118)."""
    c_fire = F2G.cutoff_bar_sec(float(t_dec))
    d = str(session_date)

    def predicate(sec_to_touch, px_to_touch, t_touch):
        t_t = float(t_touch)
        if not math.isfinite(t_t):
            return False
        if sec_to_touch is not None and len(sec_to_touch) > 0:
            if float(np.max(sec_to_touch)) > t_t + 1e-9:
                raise AssertionError(f'Causal violation: sec_to_touch max {float(np.max(sec_to_touch))} > t_touch {t_t}')
        if sigma_fire is None or not math.isfinite(sigma_fire) or sigma_fire <= 0:
            return False
        c_touch = F2G.cutoff_bar_sec(t_t)
        if c_touch <= c_fire:
            return False
        sig_touch = lookup_causal_sigma(ewma_ctx, d, t_t)
        if sig_touch is None or not math.isfinite(sig_touch) or sig_touch <= 0:
            return False
        return bool(sig_touch > sigma_fire)

    return predicate


def simulate_fire_variants(sec, px, r, open_us, sess_close_s, band, ewma_ctx):
    """Simulate A0, A1, A2 (plus A2 counterfactual true/false for placebo), and A3 for one Globex fire."""
    d = str(r.session_date)
    t_dec = _ts_to_session_sec(r.fired_at, open_us)
    t_exp = _ts_to_session_sec(r.expires_at, open_us)
    t_close = min(t_exp, float(sess_close_s))
    side = 1 if int(r.is_long) == 1 else -1
    exit_model = str(r.sim_exit_model)

    entry_lo = float(r.entry_zone_low)
    entry_hi = float(r.entry_zone_high)
    stop = float(r.stop_level)
    t1 = float(r.t1_level)

    _, seg_name = F2G.segment_of(t_dec)
    sigma_fire = lookup_causal_sigma(ewma_ctx, d, t_dec)
    seg_med = ewma_ctx['seg_median'].get(d, {}).get(seg_name) if seg_name != 'out_of_globex' else None
    p67_val = ewma_ctx['p67'].get(d, np.nan)

    # A0 DESIGNED
    if exit_model == 'TIMED_STOP_EXPIRY':
        res_a0 = FS.simulate_timed_fire(sec, px, t_dec, t_close, side, entry_lo, entry_hi, stop, band, rth=False, return_mtm=True)
    else:
        res_a0 = FS.simulate_fire(sec, px, t_dec, t_close, side, entry_lo, entry_hi, stop, t1, band, rth=False, return_mtm=True)

    # A1 VOL-SCALED
    if seg_name == 'out_of_globex':
        s_stop, s_t1, r_scale = stop, t1, 1.0
    else:
        s_stop, s_t1, r_scale = compute_a1_scaled_geometry(entry_lo, entry_hi, stop, t1, side, sigma_fire, seg_med)

    if exit_model == 'TIMED_STOP_EXPIRY':
        res_a1 = FS.simulate_timed_fire(sec, px, t_dec, t_close, side, entry_lo, entry_hi, s_stop, band, rth=False, return_mtm=True)
    else:
        res_a1 = FS.simulate_fire(sec, px, t_dec, t_close, side, entry_lo, entry_hi, s_stop, s_t1, band, rth=False, return_mtm=True)

    # A2 RUNNER_SNAP (only applicable to STOP_TARGET_EXPIRY; TIMED_STOP_EXPIRY has no target)
    if exit_model == 'STOP_TARGET_EXPIRY':
        pred = make_globex_ewma_expanding_predicate(ewma_ctx, d, t_dec, sigma_fire)
        res_a2 = FS.simulate_runner_snap(
            sec, px, t_dec, t_close, side, entry_lo, entry_hi, stop, t1, band,
            predicate=pred, runner_target=None, snap_level=None, rth=False, return_mtm=True,
        )
        res_a2_always = FS.simulate_runner_snap(
            sec, px, t_dec, t_close, side, entry_lo, entry_hi, stop, t1, band,
            predicate=lambda s, p, tt: True, runner_target=None, snap_level=None, rth=False, return_mtm=False,
        )
    else:
        res_a2 = dict(res_a0, runner_activated=False, t_touch=np.nan)
        res_a2_always = dict(res_a0, runner_activated=False, t_touch=np.nan)

    # A3 REGIME SKIP (skip when ewma_sigma >= rolling 60-session P67; unknown/out_of_globex kept)
    skip_a3 = bool(
        seg_name != 'out_of_globex'
        and sigma_fire is not None
        and math.isfinite(sigma_fire)
        and math.isfinite(p67_val)
        and sigma_fire >= p67_val
    )
    if skip_a3:
        res_a3 = {
            'filled': False, 'fill_mode': 'SKIPPED_REGIME', 'outcome': 'SKIPPED_REGIME',
            'dollars': 0.0, 'entry': np.nan, 'exit': np.nan,
            't_entry': np.nan, 't_exit': np.nan, 'mae_pts': 0.0, 'mfe_pts': 0.0,
            'mtm_path': [],
        }
    else:
        res_a3 = res_a0

    return {
        'meta': {
            'id': int(r.id),
            'session_date': d,
            'trade_date': str(r.trade_date),
            'fired_at': str(r.fired_at),
            't_dec': float(t_dec),
            'setup_type': str(r.setup_type),
            'mm_family': str(r.mm_family),
            'sim_exit_model': exit_model,
            'direction': str(r.direction),
            'segment': seg_name,
            'delay_s': float(band.delay_s),
            'sigma_fire': sigma_fire,
            'seg_median': seg_med,
            'a1_r_scale': float(r_scale),
            'p67': float(p67_val) if math.isfinite(p67_val) else None,
            'a3_skipped': skip_a3,
            'a2_t_touch': float(res_a2['t_touch']) if np.isfinite(res_a2.get('t_touch', np.nan)) else None,
            'a2_activated': bool(res_a2.get('runner_activated', False)),
            'a2_always_dollars': float(res_a2_always['dollars']),
        },
        'A0': res_a0,
        'A1': res_a1,
        'A2': res_a2,
        'A3': res_a3,
    }


def day_block_paired_bootstrap(df, diff_col, n_boot=N_BOOT, seed=SEED):
    """Day-block bootstrap of mean paired difference with 80% CI, 95% CI, and one-sided p-value (H1: diff > 0)."""
    n = len(df)
    days = int(df['session_date'].nunique()) if n > 0 else 0
    if n == 0 or days < 2:
        obs = float(df[diff_col].mean()) if n > 0 else None
        return {
            'n': int(n), 'days': days, 'mean_diff': round(obs, 2) if obs is not None else None,
            'ci80': None, 'ci95': None, 'p_one_sided': None, 'boot_se': None,
            'boot_dist': None,
        }

    obs = float(df[diff_col].mean())
    grouped = df.groupby('session_date', sort=True)[diff_col]
    sums = grouped.sum().values.astype(float)
    cnts = grouped.count().values.astype(float)
    g = len(sums)

    rng = np.random.default_rng(seed)
    idx = rng.integers(0, g, size=(n_boot, g))
    boot = sums[idx].sum(axis=1) / cnts[idx].sum(axis=1)

    q025, q10, q90, q975 = np.quantile(boot, [0.025, 0.10, 0.90, 0.975])
    p_one = float((np.sum(boot <= 0.0) + 1.0) / (n_boot + 1.0))
    return {
        'n': int(n),
        'days': int(g),
        'mean_diff': round(obs, 2),
        'ci80': [round(float(q10), 2), round(float(q90), 2)],
        'ci95': [round(float(q025), 2), round(float(q975), 2)],
        'p_one_sided': round(p_one, 5),
        'boot_se': round(float(np.std(boot, ddof=1)), 2),
        'boot_dist': boot,
    }


def payoff_shape_stats(df, dollars_col):
    """Payoff shape metrics: mean, median, total, share > +$100, worst day, win rate."""
    n = len(df)
    if n == 0:
        return {
            'n': 0, 'days': 0, 'mean': None, 'median': None, 'total': 0.0,
            'n_gt_100': 0, 'share_gt_100': None, 'worst_day': None, 'worst_day_date': None,
            'win_rate': None,
        }
    vals = df[dollars_col].astype(float).values
    daily = df.groupby('session_date', sort=True)[dollars_col].sum()
    worst_idx = daily.idxmin()
    n_gt_100 = int(np.sum(vals > 100.0))
    return {
        'n': int(n),
        'days': int(len(daily)),
        'mean': round(float(np.mean(vals)), 2),
        'median': round(float(np.median(vals)), 2),
        'total': round(float(np.sum(vals)), 2),
        'n_gt_100': n_gt_100,
        'share_gt_100': round(float(n_gt_100 / n), 4),
        'worst_day': round(float(daily.loc[worst_idx]), 2),
        'worst_day_date': str(worst_idx),
        'win_rate': round(float(np.mean(vals > 0.0)), 4),
    }


def day_concentration(df, dollars_col, a0_col=None, top_k=5):
    """Compute top-K days share of total P&L (and of delta vs A0 when a0_col is given)."""
    if len(df) == 0:
        return None
    daily = df.groupby('session_date', sort=True)[dollars_col].sum().sort_values(ascending=False)
    tot = float(daily.sum())
    top_sum = float(daily.iloc[:top_k].sum())
    out = {
        'top_k': int(min(top_k, len(daily))),
        'total_days': int(len(daily)),
        'total_dollars': round(tot, 2),
        'top_k_dollars': round(top_sum, 2),
        'top_k_share_total': round(top_sum / tot, 4) if tot > 0 else None,
        'top_days': [{'date': str(d), 'dollars': round(float(v), 2)} for d, v in daily.iloc[:top_k].items()],
    }
    if a0_col is not None:
        delta_ser = (df[dollars_col] - df[a0_col]).groupby(df['session_date']).sum().sort_values(ascending=False)
        dtot = float(delta_ser.sum())
        dtop = float(delta_ser.iloc[:top_k].sum())
        out['total_delta_dollars'] = round(dtot, 2)
        out['top_k_delta_dollars'] = round(dtop, 2)
        out['top_k_share_delta'] = round(dtop / dtot, 4) if dtot > 0 else None
        out['top_delta_days'] = [{'date': str(d), 'delta': round(float(v), 2)} for d, v in delta_ser.iloc[:top_k].items()]
    return out


def replay_evaluation_sequence(day_legs_list, day_indices):
    """Replay one day-block sequence through model_r_shadow.EvaluationAccount (1 MNQ, pure eval rules)."""
    acct = MR.EvaluationAccount()
    max_dd = 0.0
    peak_eq = 0.0
    fid_seq = 0
    days_elapsed = 0

    for idx in day_indices:
        days_elapsed += 1
        legs = day_legs_list[int(idx)]
        for leg_spec in legs:
            fid_seq += 1
            acct.advance_to(leg_spec['t_dec'], kill_buffer_per_contract=0.0)
            eq_now = acct.equity()
            peak_eq = max(peak_eq, eq_now)
            max_dd = max(max_dd, peak_eq - eq_now)
            if acct.breached:
                break
            if leg_spec['filled']:
                acct.add_leg(MR.OpenLeg(
                    fire_id=fid_seq,
                    k_taken=1,
                    var_hold=0.0,
                    t_entry=leg_spec['t_entry'],
                    t_exit=leg_spec['t_exit'],
                    dollars_1ct=leg_spec['dollars'],
                    mtm_path=leg_spec['mtm_path'],
                    rth=False,
                ))
        if acct.breached:
            return 'BREACH', days_elapsed, max_dd, acct.realized_equity
        acct.end_of_session(kill_buffer_per_contract=0.0)
        peak_eq = max(peak_eq, acct.realized_equity)
        max_dd = max(max_dd, peak_eq - acct.realized_equity)
        if acct.breached:
            return 'BREACH', days_elapsed, max_dd, acct.realized_equity
        if acct.realized_equity >= MR.EVAL_RULES['trail_stop_equity']:
            return 'PASS', days_elapsed, max_dd, acct.realized_equity

    return 'UNDECIDED', days_elapsed, max_dd, acct.realized_equity


def evaluate_p_pass_proxy(records_by_day_by_arm, arm_names, n_reps=N_EVAL_REPS, max_days=EVAL_MAX_DAYS, seed=SEED):
    """Evaluate paired EvaluationAccount P(pass), P(breach), P(undecided) on day-block resamples."""
    dates = sorted(records_by_day_by_arm[arm_names[0]].keys())
    g = len(dates)
    if g < 2:
        return {a: None for a in arm_names}, {}

    rng = np.random.default_rng(seed)
    idx_mat = rng.integers(0, g, size=(n_reps, max_days))

    arm_legs = {
        a: [records_by_day_by_arm[a][d] for d in dates]
        for a in arm_names
    }

    outcomes_by_arm = {}
    summary_by_arm = {}
    for a in arm_names:
        statuses = []
        pass_flags = np.zeros(n_reps, dtype=float)
        breach_flags = np.zeros(n_reps, dtype=float)
        undec_flags = np.zeros(n_reps, dtype=float)
        dds = np.zeros(n_reps, dtype=float)
        pass_days = []

        legs_list = arm_legs[a]
        for r_i in range(n_reps):
            st, d_el, mdd, _ = replay_evaluation_sequence(legs_list, idx_mat[r_i])
            statuses.append(st)
            dds[r_i] = mdd
            if st == 'PASS':
                pass_flags[r_i] = 1.0
                pass_days.append(d_el)
            elif st == 'BREACH':
                breach_flags[r_i] = 1.0
            else:
                undec_flags[r_i] = 1.0

        outcomes_by_arm[a] = pass_flags
        summary_by_arm[a] = {
            'n_reps': int(n_reps),
            'max_days': int(max_days),
            'p_pass': round(float(pass_flags.mean()), 4),
            'p_breach': round(float(breach_flags.mean()), 4),
            'p_undecided': round(float(undec_flags.mean()), 4),
            'median_max_dd': round(float(np.median(dds)), 2),
            'p95_max_dd': round(float(np.quantile(dds, 0.95)), 2),
            'median_days_to_pass': int(np.median(pass_days)) if pass_days else None,
        }

    paired_vs_a0 = {}
    base_pass = outcomes_by_arm['A0']
    for a in arm_names:
        if a == 'A0':
            continue
        diff = outcomes_by_arm[a] - base_pass
        mean_d = float(diff.mean())
        se_d = float(np.std(diff, ddof=1) / math.sqrt(n_reps)) if n_reps > 1 else 0.0
        paired_vs_a0[a] = {
            'delta_p_pass': round(mean_d, 4),
            'se': round(se_d, 4),
            'ci95': [round(mean_d - 1.95996 * se_d, 4), round(mean_d + 1.95996 * se_d, 4)],
        }
    return summary_by_arm, paired_vs_a0


def run_a2_placebo(df_cohort, n_draws=N_PLACEBO_DRAWS, seed=SEED):
    """cv-029 randomised placebo for A2: coin flip with exact empirical activation rate on target touches."""
    touched = df_cohort['a2_t_touch'].notna().values
    n_touches = int(touched.sum())
    n_act = int(df_cohort['a2_activated'].astype(bool).sum())
    obs_delta = float((df_cohort['dollars_A2'] - df_cohort['dollars_A0']).mean()) if len(df_cohort) > 0 else 0.0
    if n_touches == 0 or len(df_cohort) == 0:
        return {
            'n_fires': int(len(df_cohort)), 'n_touches': n_touches, 'n_activated': n_act,
            'activation_rate': 0.0, 'a2_delta_mean': round(obs_delta, 2),
            'placebo_delta_mean': 0.0, 'placebo_delta_sd': 0.0,
            'placebo_mean_plus_2sd': 0.0, 'beats_placebo_2sd': False,
        }

    p_act = n_act / n_touches
    a0_vals = df_cohort['dollars_A0'].values.astype(float)
    always_vals = df_cohort['a2_always_dollars'].values.astype(float)
    delta_if_act = always_vals - a0_vals

    rng = np.random.default_rng(seed)
    n = len(df_cohort)
    draw_means = np.empty(n_draws, dtype=float)
    for b in range(n_draws):
        flips = touched & (rng.random(n) < p_act)
        draw_means[b] = float(np.mean(np.where(flips, delta_if_act, 0.0)))

    p_mean = float(np.mean(draw_means))
    p_sd = float(np.std(draw_means, ddof=1)) if n_draws > 1 else 0.0
    thresh = p_mean + 2.0 * p_sd
    return {
        'n_fires': int(n),
        'n_touches': n_touches,
        'n_activated': n_act,
        'activation_rate': round(float(p_act), 4),
        'a2_delta_mean': round(obs_delta, 2),
        'placebo_delta_mean': round(p_mean, 2),
        'placebo_delta_sd': round(p_sd, 2),
        'placebo_mean_plus_2sd': round(thresh, 2),
        'beats_placebo_2sd': bool(obs_delta > thresh),
        'empirical_p_vs_placebo': round(float((np.sum(draw_means >= obs_delta) + 1.0) / (n_draws + 1.0)), 4),
    }


def apply_holm_and_verdict(df_cohort, arm_boot_pooled, arm_boot_h1, arm_boot_h2):
    """Apply Holm over {A1, A2, A3} and check H1>0, H2>0, pooled Holm 95% CI LB > 0."""
    test_arms = ['A1', 'A2', 'A3']
    items = []
    for arm in test_arms:
        bp = arm_boot_pooled[arm]
        p_raw = bp['p_one_sided'] if bp['p_one_sided'] is not None else 1.0
        items.append({'arm': arm, 'p_raw': float(p_raw), 'boot_dist': bp['boot_dist']})

    items.sort(key=lambda x: x['p_raw'])
    m = len(items)
    running_max = 0.0
    verdicts = {}

    for rank, it in enumerate(items):
        arm = it['arm']
        mult = m - rank
        p_holm = min(1.0, max(running_max, mult * it['p_raw']))
        running_max = p_holm

        alpha_adj = ALPHA_ONE_SIDED / mult
        bdist = it['boot_dist']
        if bdist is not None and len(bdist) > 0:
            holm_ci95_lo = round(float(np.quantile(bdist, alpha_adj)), 2)
        else:
            holm_ci95_lo = None

        d_h1 = arm_boot_h1[arm]['mean_diff']
        d_h2 = arm_boot_h2[arm]['mean_diff']
        holds_up = bool(
            d_h1 is not None and d_h1 > 0.0
            and d_h2 is not None and d_h2 > 0.0
            and holm_ci95_lo is not None and holm_ci95_lo > 0.0
            and p_holm < ALPHA_ONE_SIDED
        )
        verdicts[arm] = {
            'holm_rank': rank + 1,
            'holm_multiplier': mult,
            'p_one_sided_raw': round(it['p_raw'], 5),
            'p_one_sided_holm': round(p_holm, 5),
            'holm_95_ci_lower': holm_ci95_lo,
            'h1_mean_diff': d_h1,
            'h2_mean_diff': d_h2,
            'both_halves_positive': bool(d_h1 is not None and d_h1 > 0.0 and d_h2 is not None and d_h2 > 0.0),
            'holds_up': holds_up,
        }
    return verdicts


def evaluate_cohort(cohort_df, arm_records, include_p_pass=True, include_placebo=True):
    """Compute all required summaries, H1/H2 splits, Holm verdicts, P(pass), placebo, and concentration."""
    if len(cohort_df) == 0:
        return {'n': 0, 'days': 0}

    slices = {
        'pooled': cohort_df,
        'H1': cohort_df[(cohort_df['session_date'] >= H1_START) & (cohort_df['session_date'] <= H1_END)],
        'H2': cohort_df[(cohort_df['session_date'] >= H2_START) & (cohort_df['session_date'] <= H2_END)],
    }

    arms_all = ('A0', 'A1', 'A2', 'A3')
    slice_out = {}
    boot_by_slice = {}

    for s_name, sdf in slices.items():
        s_boot = {}
        arm_stats = {}
        for arm in arms_all:
            dcol = f'dollars_{arm}'
            diff_col = f'diff_{arm}'
            shape = payoff_shape_stats(sdf, dcol)
            if arm != 'A0':
                b = day_block_paired_bootstrap(sdf, diff_col)
                s_boot[arm] = b
                b_pub = {k: v for k, v in b.items() if k != 'boot_dist'}
            else:
                b_pub = None

            entry = {'payoff': shape, 'paired_vs_a0': b_pub}
            if arm == 'A3' and len(sdf) > 0:
                taken = sdf[~sdf['a3_skipped']]
                skipped = sdf[sdf['a3_skipped']]
                entry['a3_taken_vs_all'] = {
                    'n_all': int(len(sdf)),
                    'n_taken': int(len(taken)),
                    'n_skipped': int(len(skipped)),
                    'skip_rate': round(float(len(skipped) / len(sdf)), 4),
                    'days_taken': int(taken['session_date'].nunique()),
                    'mean_all': round(float(sdf['dollars_A0'].mean()), 2),
                    'mean_taken': round(float(taken['dollars_A0'].mean()), 2) if len(taken) else None,
                    'mean_skipped': round(float(skipped['dollars_A0'].mean()), 2) if len(skipped) else None,
                    'taken_minus_all': round(float(taken['dollars_A0'].mean() - sdf['dollars_A0'].mean()), 2) if len(taken) else None,
                }
            arm_stats[arm] = entry
        slice_out[s_name] = {'n': int(len(sdf)), 'days': int(sdf['session_date'].nunique()), 'arms': arm_stats}
        boot_by_slice[s_name] = s_boot

    verdicts = apply_holm_and_verdict(cohort_df, boot_by_slice['pooled'], boot_by_slice['H1'], boot_by_slice['H2'])

    # P(pass) proxy via EvaluationAccount on day-block resamples
    p_pass_summary = None
    p_pass_vs_a0 = None
    if include_p_pass and cohort_df['session_date'].nunique() >= 2:
        id_set = set(cohort_df['id'].astype(int).tolist())
        by_day_arm = {a: {} for a in arms_all}
        for d, grp in cohort_df.groupby('session_date', sort=True):
            recs = [r for r in arm_records if r['meta']['session_date'] == d and r['meta']['id'] in id_set]
            recs.sort(key=lambda x: (x['meta']['t_dec'], x['meta']['id']))
            for a in arms_all:
                by_day_arm[a][str(d)] = [
                    {
                        't_dec': rec['meta']['t_dec'],
                        'filled': bool(rec[a]['filled']),
                        't_entry': float(rec[a]['t_entry']) if np.isfinite(rec[a]['t_entry']) else 0.0,
                        't_exit': float(rec[a]['t_exit']) if np.isfinite(rec[a]['t_exit']) else 0.0,
                        'dollars': float(rec[a]['dollars']),
                        'mtm_path': rec[a].get('mtm_path', []),
                    }
                    for rec in recs
                ]
        p_pass_summary, p_pass_vs_a0 = evaluate_p_pass_proxy(by_day_arm, arms_all)

    placebo_a2 = run_a2_placebo(cohort_df) if include_placebo else None

    conc = {
        arm: day_concentration(cohort_df, f'dollars_{arm}', a0_col='dollars_A0' if arm != 'A0' else None, top_k=5)
        for arm in arms_all
    }

    return {
        'n': int(len(cohort_df)),
        'days': int(cohort_df['session_date'].nunique()),
        'slices': slice_out,
        'holm_verdicts': verdicts,
        'eval_account_p_pass': p_pass_summary,
        'eval_account_delta_p_pass': p_pass_vs_a0,
        'a2_placebo_cv029': placebo_a2,
        'day_concentration_top5': conc,
    }


def run_analysis(sim_path, fires_path, minutes_path, live_lag_path, out_json_path, out_md_path, require_look=True):
    """Run the full J20 Globex exit variants analysis."""
    look_id = log_explore_look() if require_look else None
    print(f'EXPLORE look logged: id={look_id}', flush=True)

    loaded = LB.load_clean_sim_data(sim_path, fires_path=fires_path)
    sdf = loaded['simulable_df'].copy()
    assert_no_sealed(sdf['session_date'], label='fire_sim_outcomes')

    # Merge geometry from fires.parquet
    fdf = pd.read_parquet(
        fires_path,
        columns=['id', 'is_long', 'entry_zone_low', 'entry_zone_high', 'stop_level', 't1_level'],
    )
    sdf = sdf.merge(fdf, on='id', how='left', suffixes=('', '_f'))

    # Filter to Globex MARKET_MECHANICS 2026-07-09..2026-11-20
    gbx = sdf[
        (sdf['kind'] == 'MARKET_MECHANICS')
        & (sdf['session'] == 'GLOBEX')
        & (sdf['session_date'].astype(str) >= DATE_START)
        & (sdf['session_date'].astype(str) <= DATE_END)
    ].copy()
    assert_no_sealed(gbx['session_date'], label='globex_mm_slice')

    # Keep STOP_TARGET_EXPIRY plus POC_ROTATION_JOIN (TIMED_STOP_EXPIRY, reported separately)
    gbx = gbx[
        (gbx['sim_exit_model'] == 'STOP_TARGET_EXPIRY')
        | (gbx['mm_family'] == 'POC_ROTATION_JOIN')
    ].copy()
    gbx = gbx.sort_values(['session_date', 'fired_at', 'id']).reset_index(drop=True)

    demoted_types = load_demoted_types()
    with open(live_lag_path) as f:
        live_lag = json.load(f)
    lag_cls = load_lag_classification(gbx['setup_type'].unique())

    # Load post-seal 1-minute bars strictly >= 2026-06-15 and <= DATE_END (zero sealed rows)
    mn = pd.read_parquet(minutes_path)
    mn = mn[(mn['date'].astype(str) >= POST_SEAL_MIN) & (mn['date'].astype(str) <= DATE_END)].copy()
    assert_no_sealed(mn['date'], label='NQ_minutes')
    ewma_ctx = build_globex_ewma_context(mn)

    arm_records = []
    rows_flat = []
    for sess_date, grp in gbx.groupby('session_date', sort=True):
        d = str(sess_date)
        s = store.load_session(d, 'NQ')
        if s is None or len(s) == 0:
            raise RuntimeError(f'Missing NQ ticks for session {d}')
        sec = s['sec'].values
        px = s['price'].values
        open_us = store.session_open_utc_us(d)
        sess_close_s = FS.session_close_sec(d)

        for r in grp.itertuples():
            info = lag_cls[str(r.setup_type)]
            delay_s, _ = fills.resolve_live_delay(info['family'], info['source'], live_lag)
            band = fills.live_band(delay_s)

            res = simulate_fire_variants(sec, px, r, open_us, sess_close_s, band, ewma_ctx)
            arm_records.append(res)
            m = res['meta']
            rows_flat.append({
                'id': m['id'],
                'session_date': m['session_date'],
                'setup_type': m['setup_type'],
                'mm_family': m['mm_family'],
                'sim_exit_model': m['sim_exit_model'],
                'segment': m['segment'],
                'is_demoted': m['setup_type'] in demoted_types,
                'is_poc_rotation': m['mm_family'] == 'POC_ROTATION_JOIN',
                'sigma_fire': m['sigma_fire'],
                'a1_r_scale': m['a1_r_scale'],
                'a3_skipped': m['a3_skipped'],
                'a2_t_touch': m['a2_t_touch'],
                'a2_activated': m['a2_activated'],
                'a2_always_dollars': m['a2_always_dollars'],
                'dollars_A0': float(res['A0']['dollars']),
                'dollars_A1': float(res['A1']['dollars']),
                'dollars_A2': float(res['A2']['dollars']),
                'dollars_A3': float(res['A3']['dollars']),
                'diff_A1': float(res['A1']['dollars']) - float(res['A0']['dollars']),
                'diff_A2': float(res['A2']['dollars']) - float(res['A0']['dollars']),
                'diff_A3': float(res['A3']['dollars']) - float(res['A0']['dollars']),
                'outcome_A0': res['A0']['outcome'],
                'outcome_A1': res['A1']['outcome'],
                'outcome_A2': res['A2']['outcome'],
                'outcome_A3': res['A3']['outcome'],
            })

    res_df = pd.DataFrame(rows_flat)
    ste_df = res_df[res_df['sim_exit_model'] == 'STOP_TARGET_EXPIRY'].copy()
    headline_df = ste_df[~ste_df['is_demoted']].copy()
    demoted_df = ste_df[ste_df['is_demoted']].copy()
    poc_df = res_df[res_df['is_poc_rotation']].copy()

    headline_eval = evaluate_cohort(headline_df, arm_records, include_p_pass=True, include_placebo=True)
    demoted_eval = evaluate_cohort(demoted_df, arm_records, include_p_pass=True, include_placebo=True)
    all_ste_eval = evaluate_cohort(ste_df, arm_records, include_p_pass=True, include_placebo=True)
    poc_eval = evaluate_cohort(poc_df, arm_records, include_p_pass=True, include_placebo=False)
    poc_active_eval = evaluate_cohort(poc_df[~poc_df['is_demoted']], arm_records, include_p_pass=True, include_placebo=False)
    poc_demoted_eval = evaluate_cohort(poc_df[poc_df['is_demoted']], arm_records, include_p_pass=True, include_placebo=False)

    holding_up = [arm for arm, v in headline_eval['holm_verdicts'].items() if v['holds_up']]

    payload = {
        'generatedAt': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
        'look': {'id': look_id, 'family': LOOK_FAMILY, 'kind': 'EXPLORE', 'tests': 3},
        'window': {'start': DATE_START, 'end': DATE_END, 'H1': [H1_START, H1_END], 'H2': [H2_START, H2_END]},
        'band': 'LIVE (fills.live_band + scratch/fire_sim/live_lag.json; 1 MNQ = $2/pt - $2 RT)',
        'population_counts': {
            'headline_sim1_active_stop_target_expiry': int(len(headline_df)),
            'demoted_stop_target_expiry': int(len(demoted_df)),
            'all_stop_target_expiry': int(len(ste_df)),
            'poc_rotation_join_total': int(len(poc_df)),
            'poc_rotation_join_active_short': int((~poc_df['is_demoted']).sum()),
            'poc_rotation_join_demoted_long': int(poc_df['is_demoted'].sum()),
            'headline_by_setup': headline_df['setup_type'].value_counts().to_dict(),
            'headline_edge_cases': {
                'out_of_globex_1600_1700': int((headline_df['segment'] == 'out_of_globex').sum()),
                'missing_sigma_fire': int(headline_df['sigma_fire'].isna().sum()),
            },
            'blind_masked_globex_mm': int(len(loaded['blind_df'][loaded['blind_df']['session'] == 'GLOBEX'])) if len(loaded['blind_df']) else 0,
        },
        'holding_up_headline_arms': holding_up,
        'cohorts': {
            'headline_sim1_active': headline_eval,
            'demoted_24_stop_target_expiry': demoted_eval,
            'all_stop_target_expiry': all_ste_eval,
            'poc_rotation_join_approximate': {
                'note': 'APPROXIMATE in fire_sim (parity res agree 92.3%, pnl corr 0.464); TIMED_STOP_EXPIRY so A2 RUNNER_SNAP is N/A.',
                'all': poc_eval,
                'active_short_only': poc_active_eval,
                'demoted_long_only': poc_demoted_eval,
            },
        },
    }

    os.makedirs(os.path.dirname(os.path.abspath(out_json_path)), exist_ok=True)
    store.atomic_write(out_json_path, lambda t: json.dump(payload, open(t, 'w'), indent=2))
    md_text = format_markdown_report(payload)
    os.makedirs(os.path.dirname(os.path.abspath(out_md_path)), exist_ok=True)
    store.atomic_write(out_md_path, lambda t: open(t, 'w').write(md_text))
    return payload, md_text


def _fmt_arm_table(cohort_res, label):
    lines = [f'### {label} (n={cohort_res["n"]}, days={cohort_res["days"]})', '']
    lines.append('| Slice | Arm | N (Days) | Mean $/fire | Paired Diff vs A0 | 80% Day-Block CI | 95% Day-Block CI | >+$100 Share | Worst Day | P(pass) | P(breach) |')
    lines.append('|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|')
    for s_name in ('pooled', 'H1', 'H2'):
        sl = cohort_res['slices'][s_name]
        for arm in ('A0', 'A1', 'A2', 'A3'):
            a = sl['arms'][arm]
            p = a['payoff']
            pv = a['paired_vs_a0']
            ci80 = f"[{pv['ci80'][0]:+.2f}, {pv['ci80'][1]:+.2f}]" if (pv and pv['ci80']) else '-'
            ci95 = f"[{pv['ci95'][0]:+.2f}, {pv['ci95'][1]:+.2f}]" if (pv and pv['ci95']) else '-'
            diff_s = f"{pv['mean_diff']:+.2f}" if (pv and pv['mean_diff'] is not None) else '0.00 (base)'
            mean_s = f"{p['mean']:+.2f}" if p['mean'] is not None else '-'
            sh_s = f"{p['share_gt_100']*100:.1f}% ({p['n_gt_100']})" if p['share_gt_100'] is not None else '-'
            wd_s = f"${p['worst_day']:+.2f}" if p['worst_day'] is not None else '-'
            if s_name == 'pooled' and cohort_res.get('eval_account_p_pass') and cohort_res['eval_account_p_pass'].get(arm):
                ep = cohort_res['eval_account_p_pass'][arm]
                pp_s = f"{ep['p_pass']*100:.1f}%"
                pb_s = f"{ep['p_breach']*100:.1f}%"
            else:
                pp_s = '-'
                pb_s = '-'
            lines.append(f"| {s_name} | {arm} | {p['n']} ({p['days']}d) | {mean_s} | {diff_s} | {ci80} | {ci95} | {sh_s} | {wd_s} | {pp_s} | {pb_s} |")
    lines.append('')
    lines.append('**Holm verdicts (3 arms, pooled 95% CI LB > 0 & H1 > 0 & H2 > 0):**')
    lines.append('')
    lines.append('| Arm | H1 Diff | H2 Diff | Raw p (1s) | Holm p (1s) | Holm 95% LB | Holds Up? |')
    lines.append('|---|---:|---:|---:|---:|---:|---|')
    for arm in ('A1', 'A2', 'A3'):
        v = cohort_res['holm_verdicts'][arm]
        h1s = f"{v['h1_mean_diff']:+.2f}" if v['h1_mean_diff'] is not None else '-'
        h2s = f"{v['h2_mean_diff']:+.2f}" if v['h2_mean_diff'] is not None else '-'
        lbs = f"{v['holm_95_ci_lower']:+.2f}" if v['holm_95_ci_lower'] is not None else '-'
        lines.append(f"| {arm} | {h1s} | {h2s} | {v['p_one_sided_raw']} | {v['p_one_sided_holm']} | {lbs} | {'YES' if v['holds_up'] else 'NO'} |")
    lines.append('')
    return '\n'.join(lines)


def format_markdown_report(payload):
    c = payload['cohorts']
    lines = [
        '# Globex Exit Variants Explore Report (J20)',
        '',
        f"- **Look ID:** `{payload['look']['id']}` (`{payload['look']['family']}`, `EXPLORE`, `tests=3`)",
        f"- **Window:** `{payload['window']['start']}..{payload['window']['end']}` (`H1={payload['window']['H1']}`, `H2={payload['window']['H2']}`; sealed `2025-05-17..2026-06-14` unread)",
        f"- **Band:** `{payload['band']}`",
        f"- **Headline holding-up arms:** `{payload['holding_up_headline_arms'] or ['NONE']}`",
        '',
        _fmt_arm_table(c['headline_sim1_active'], 'Headline: Sim1-Active Globex STOP_TARGET_EXPIRY'),
        _fmt_arm_table(c['demoted_24_stop_target_expiry'], 'Demoted Tonight (24 types) Globex STOP_TARGET_EXPIRY'),
        _fmt_arm_table(c['poc_rotation_join_approximate']['all'], 'POC_ROTATION_JOIN (APPROXIMATE, TIMED_STOP_EXPIRY; A2 N/A)'),
    ]
    return '\n'.join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sim', default=os.path.join(DATA_ROOT, 'scratch', 'fire_sim', 'fire_sim_outcomes.parquet'))
    ap.add_argument('--fires', default=os.path.join(DATA_ROOT, 'scratch', 'fire_sim', 'fires.parquet'))
    ap.add_argument('--minutes', default=os.path.join(DATA_ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'))
    ap.add_argument('--live-lag', default=os.path.join(DATA_ROOT, 'scratch', 'fire_sim', 'live_lag.json'))
    ap.add_argument('--out-json', default=os.path.join(ROOT, 'scratch', 'fire_sim', 'globex_exit_variants.json'))
    ap.add_argument('--out-md', default=os.path.join(ROOT, 'scratch', 'fire_sim', 'globex_exit_variants.md'))
    ap.add_argument('--no-log-look', action='store_true')
    args = ap.parse_args()

    payload, _ = run_analysis(
        sim_path=args.sim,
        fires_path=args.fires,
        minutes_path=args.minutes,
        live_lag_path=args.live_lag,
        out_json_path=args.out_json,
        out_md_path=args.out_md,
        require_look=not args.no_log_look,
    )
    print(f"Wrote {args.out_json} and {args.out_md}; look_id={payload['look']['id']}, holding_up={payload['holding_up_headline_arms']}")


if __name__ == '__main__':
    main()
