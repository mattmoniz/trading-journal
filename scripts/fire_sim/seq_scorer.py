#!/usr/bin/env python3
"""Group-sequential paired arm scorer for Edge Factory & Tournament (DESIGN section 9 E).

Implements:
  - Paired daily difference d_t = P&L_arm(t) - P&L_B0(t) over CME session dates
  - Delete-a-block jackknife t_{G-1} inference (shared core in scripts/lib/jackknife.py,
    factored from setup_size_forecast.jackknife_stat)
  - Lan-DeMets O'Brien-Fleming one-sided efficacy reads at 60 / 120 of N_max=120
    (z = 2.538 / 1.662) with n_disagreed_sessions floors (10 / 20), plus N_max=250 support
  - Holm step-down at family-wise alpha = 0.10 across concurrent active arms
  - Fixed-milestone harm & futility stop at 30 / 60 sessions (n_disagreed_sessions >= 10):
      one-sided p(mean(d) < 0) < 0.01 OR dd_arm - dd_B0 > $1,000 OR cond_power < 10%
  - Promotion (S3) guards: jackknife_delta > 0, passes_both_directions (beta_split.py),
    dd_arm <= dd_B0, optional P(pass $2k eval) via pass_race.race_intraday
  - Synthetic calibration (--calibrate): AR(1) + Student-t(4) + sparse-zero nulls,
    12 cells x 1,000 seeds, <= 66 / 1,000 two-sided rejection at alpha=0.05 (cv-120).

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/seq_scorer.py --calibrate
"""
import argparse
import json
import math
import os
import sys

import numpy as np
import pandas as pd
from scipy import integrate, optimize, stats as scipy_stats

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
LIB_DIR = os.path.join(ROOT, 'scripts', 'lib')
for _p in (HERE, LIB_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import beta_split as BS  # noqa: E402
import jackknife as JK  # noqa: E402
import pass_race as PR  # noqa: E402
import tournament as T  # noqa: E402

ALPHA_ONE_SIDED = 0.05
ALPHA_HOLM = 0.10
DEFAULT_N_MAX = 120
DEFAULT_READS = (60, 120)
DEFAULT_MIN_DIS_BY_READ = {0.5: 10, 1.0: 20}
SEQ_JK_G = 8            # calibrated under cv-120: 15d blocks at N=120 / 7.5d blocks at N=60 (G=20 over-rejected AR(1) phi=0.7)
SEQ_JK_BLOCK_DIV = 7    # G_eff = min(SEQ_JK_G, n_days // SEQ_JK_BLOCK_DIV) -> G=8 at both N=60 and N=120
HARM_MILESTONES = (30, 60)
HARM_MIN_DIS_SESS = 10
HARM_P_ALPHA = 0.01
HARM_DD_EXCESS_USD = 1000.0
FUTILITY_MIN_CP = 0.10
DESIGN_DRIFT_Z = 2.487  # 80% power drift at one-sided alpha=0.05 (z_0.95 + z_0.80)

CALIB_SEEDS = 1000
CALIB_MAX_REJ = 66
CALIB_PHIS = (0.0, 0.4, 0.7)
CALIB_P_ZEROS = (0.0, 0.35, 0.65)
RETRO_JK_G = 20
RETRO_MIN_N = 300
OUT_CAL = os.path.join(ROOT, 'scratch', 'fire_sim', 'seq_scorer_calibration.json')
OUT_RETRO_CAL = os.path.join(ROOT, 'scratch', 'fire_sim', 'seq_scorer_retro_calibration.json')


def _assert_worktree_path(path):
    """Ensure written files resolve inside the active repo/worktree root."""
    real_root = os.path.realpath(ROOT)
    real_out = os.path.realpath(path)
    if not (real_out == real_root or real_out.startswith(real_root + os.sep)):
        raise RuntimeError(f'Refusing to write outside worktree: {path} -> {real_out}')


def max_drawdown(daily_pnl):
    """Positive max peak-to-trough drawdown ($) of a daily P&L series."""
    arr = np.asarray(daily_pnl, dtype=float)
    if len(arr) == 0:
        return 0.0
    eq = np.cumsum(arr)
    peak = np.maximum.accumulate(np.concatenate([[0.0], eq]))[1:]
    dd = peak - eq
    return float(np.max(dd)) if len(dd) else 0.0


def ld_obf_boundaries(read_fracs=(0.5, 1.0), alpha=ALPHA_ONE_SIDED):
    """Compute exact Lan-DeMets O'Brien-Fleming one-sided z boundaries and marginal exit alphas.

    For read_fracs=(0.5, 1.0), alpha=0.05:
      t=0.5 -> z=2.5380, alpha_exit=0.005575
      t=1.0 -> z=1.6621, alpha_exit=0.048246
    """
    fracs = sorted(float(t) for t in read_fracs)
    if not fracs or fracs[0] <= 0 or fracs[-1] > 1.0:
        raise ValueError(f'Invalid read_fracs: {read_fracs}')
    z_half = float(scipy_stats.norm.ppf(1.0 - alpha / 2.0))
    if len(fracs) == 2 and abs(fracs[0] - 0.5) < 1e-12 and abs(fracs[1] - 1.0) < 1e-12:
        t1 = 0.5
        a1 = float(2.0 * (1.0 - scipy_stats.norm.cdf(z_half / math.sqrt(t1))))
        z1 = float(scipy_stats.norm.ppf(1.0 - a1))
        rho = math.sqrt(t1)

        def cum_err(z2):
            p2, _ = integrate.quad(
                lambda x: scipy_stats.norm.pdf(x) * (1.0 - scipy_stats.norm.cdf((z2 - rho * x) / math.sqrt(1.0 - rho * rho))),
                -10.0,
                z1,
            )
            return a1 + float(p2)

        z2 = float(optimize.brentq(lambda z: cum_err(z) - alpha, 0.5, 3.5))
        a2 = float(scipy_stats.norm.sf(z2))
        return {
            0.5: {'t': 0.5, 'z': round(z1, 4), 'alpha_exit': a1, 'cum_alpha': a1},
            1.0: {'t': 1.0, 'z': round(z2, 4), 'alpha_exit': a2, 'cum_alpha': alpha},
        }

    # General K-look numerical boundary (2 or more looks) using sequential grid integration
    out = {}
    prev_cum = 0.0
    prev_t = None
    grid_x = np.linspace(-8.0, 8.0, 1601)
    dx = grid_x[1] - grid_x[0]
    dens = None
    for idx, t in enumerate(fracs):
        cum_target = alpha if idx == len(fracs) - 1 else float(2.0 * (1.0 - scipy_stats.norm.cdf(z_half / math.sqrt(t))))
        cum_target = min(alpha, max(prev_cum + 1e-9, cum_target))
        if idx == 0:
            z_k = float(scipy_stats.norm.ppf(1.0 - cum_target))
            a_k = float(scipy_stats.norm.sf(z_k))
            # Initialize survival density of W(t1) = sqrt(t1)*Z1 on W <= sqrt(t1)*z_k
            w_grid = grid_x * math.sqrt(t)
            dens = scipy_stats.norm.pdf(grid_x) / math.sqrt(t)
            dens = np.where(w_grid <= math.sqrt(t) * z_k, dens, 0.0)
            w_prev = w_grid
        else:
            dt = t - prev_t
            w_grid = grid_x * math.sqrt(t)
            dw_prev = w_prev[1] - w_prev[0]
            # Transition kernel from w_prev to w_grid: N(w_prev, dt)
            diff = w_grid[:, None] - w_prev[None, :]
            trans = scipy_stats.norm.pdf(diff / math.sqrt(dt)) / math.sqrt(dt)
            new_dens = (trans @ dens) * dw_prev
            dw = w_grid[1] - w_grid[0]
            need_tail = cum_target - prev_cum

            def tail_prob(zk):
                return float(np.sum(new_dens[w_grid > math.sqrt(t) * zk]) * dw)

            z_k = float(optimize.brentq(lambda z: tail_prob(z) - need_tail, -2.0, 6.0))
            a_k = float(scipy_stats.norm.sf(z_k))
            dens = np.where(w_grid <= math.sqrt(t) * z_k, new_dens, 0.0)
            w_prev = w_grid
        prev_cum = cum_target
        prev_t = t
        out[t] = {'t': t, 'z': round(z_k, 4), 'alpha_exit': a_k, 'cum_alpha': cum_target}
    return out


OBF_BOUNDS_120 = ld_obf_boundaries((0.5, 1.0), alpha=ALPHA_ONE_SIDED)


def paired_daily_diff(
    daily_arm=None,
    daily_b0=None,
    all_days=None,
    eff_pnl_arm=None,
    eff_pnl_b0=None,
    eff_session_dates=None,
    taken_arm=None,
    taken_b0=None,
    reasons_arm=None,
    reasons_b0=None,
    arm_spec=None,
    b0_spec=None,
):
    """Align paired arm vs B0 daily P&L on eff_session_date and count disagreed fires / sessions."""
    if daily_arm is not None and daily_b0 is not None:
        s_arm = pd.Series(daily_arm, dtype=float)
        s_b0 = pd.Series(daily_b0, dtype=float)
        idx = list(all_days) if all_days is not None else sorted(set(s_arm.index.astype(str)) | set(s_b0.index.astype(str)))
        s_arm.index = s_arm.index.astype(str)
        s_b0.index = s_b0.index.astype(str)
        s_arm = s_arm.reindex(idx, fill_value=0.0)
        s_b0 = s_b0.reindex(idx, fill_value=0.0)
        d_series = s_arm - s_b0
        n_dis = None
        n_dis_sess = int((np.abs(d_series.to_numpy(float)) > 1e-9).sum())
        n_cascade, n_direct = None, None
    elif eff_pnl_arm is not None and eff_pnl_b0 is not None and eff_session_dates is not None:
        pa = np.asarray(eff_pnl_arm, dtype=float)
        pb = np.asarray(eff_pnl_b0, dtype=float)
        dates = pd.Series(eff_session_dates).astype(str).to_numpy()
        idx = list(all_days) if all_days is not None else sorted(pd.unique(dates).tolist())
        s_arm = pd.Series(pa).groupby(dates).sum().reindex(idx, fill_value=0.0)
        s_b0 = pd.Series(pb).groupby(dates).sum().reindex(idx, fill_value=0.0)
        d_series = s_arm - s_b0
        if taken_arm is not None and taken_b0 is not None:
            dis = (np.asarray(taken_arm, dtype=bool) != np.asarray(taken_b0, dtype=bool)) | (np.abs(pa - pb) > 1e-9)
        else:
            dis = np.abs(pa - pb) > 1e-9
        n_dis = int(dis.sum())
        n_dis_sess = int(len(set(dates[dis]))) if n_dis else 0
        n_cascade, n_direct = None, None
        if reasons_arm is not None and reasons_b0 is not None and arm_spec is not None and b0_spec is not None:
            ra = np.asarray(reasons_arm, dtype=object)
            rb = np.asarray(reasons_b0, dtype=object)
            casc = sum(1 for idx_i in np.flatnonzero(dis) if T.is_cascade_disagreement(rb[idx_i], ra[idx_i], b0_spec, arm_spec))
            n_cascade = int(casc)
            n_direct = int(n_dis - casc)
    else:
        raise ValueError('Provide either (daily_arm, daily_b0) or (eff_pnl_arm, eff_pnl_b0, eff_session_dates)')

    return {
        'days': idx,
        'daily_arm': s_arm,
        'daily_b0': s_b0,
        'd_series': d_series,
        'n_sessions': len(idx),
        'n_disagreed': n_dis,
        'n_disagreed_sessions': n_dis_sess,
        'n_cascade_disagreed': n_cascade,
        'n_direct_disagreed': n_direct,
        'dd_arm': max_drawdown(s_arm.to_numpy(float)),
        'dd_b0': max_drawdown(s_b0.to_numpy(float)),
    }


def jackknife_daily_diff(d, G=SEQ_JK_G, adaptive_G=True, require_min_g=8, block_div=SEQ_JK_BLOCK_DIV):
    """Run delete-a-block jackknife t_{G-1} inference on daily paired diff series d.

    Uses G_eff = min(G, n_days // block_div) when adaptive_G=True (calibrated default:
    G=8 at N=60 and N=120 so blocks are 7.5..15 days and df=7 stays calibrated under AR(1)).
    """
    d_arr = np.asarray(d, dtype=np.float64)
    d_arr = d_arr[np.isfinite(d_arr)]
    n_days = len(d_arr)
    if adaptive_G and n_days > 0:
        g_eff = min(int(G), max(1, n_days // int(block_div)))
        return JK.jackknife_daily_mean(d_arr, G=g_eff, adaptive_G=False, require_min_g=require_min_g)
    return JK.jackknife_daily_mean(d_arr, G=G, adaptive_G=False, require_min_g=require_min_g)


def check_harm_futility(
    jk_harm,
    n_disagreed_sessions,
    dd_arm,
    dd_b0,
    n_sessions,
    n_max=DEFAULT_N_MAX,
    milestones=HARM_MILESTONES,
    min_dis_sess=HARM_MIN_DIS_SESS,
    dd_excess_usd=HARM_DD_EXCESS_USD,
    harm_p_alpha=HARM_P_ALPHA,
    min_cond_power=FUTILITY_MIN_CP,
    design_drift_z=DESIGN_DRIFT_Z,
    z_final=None,
):
    """Fixed-milestone harm / futility check at 30 and 60 sessions once n_disagreed_sessions >= 10."""
    if n_sessions not in milestones:
        return {'evaluated': False, 'triggered': False, 'status': None, 'reason': None}
    if n_disagreed_sessions < min_dis_sess:
        return {'evaluated': False, 'triggered': False, 'status': None, 'reason': 'BELOW_HARM_FLOOR'}

    p_neg = jk_harm.get('p_one_neg')
    p_pos = jk_harm.get('p_one_pos')
    dd_diff = float(dd_arm - dd_b0)

    harm_p = bool(p_neg is not None and np.isfinite(p_neg) and p_neg < harm_p_alpha)
    harm_dd = bool(dd_diff > dd_excess_usd)

    t_frac = min(1.0, max(1e-6, float(n_sessions) / float(n_max)))
    if z_final is None:
        z_final = OBF_BOUNDS_120[1.0]['z']
    cp_design = None
    cp_trend = None
    futile_cp = False
    if t_frac < 1.0 and p_pos is not None and np.isfinite(p_pos):
        z_eq = float(scipy_stats.norm.isf(np.clip(p_pos, 1e-15, 1.0 - 1e-15)))
        denom = math.sqrt(1.0 - t_frac)
        cp_design = float(scipy_stats.norm.sf((z_final - z_eq * math.sqrt(t_frac) - design_drift_z * (1.0 - t_frac)) / denom))
        cp_trend = float(scipy_stats.norm.sf((z_final - z_eq / math.sqrt(t_frac)) / denom))
        futile_cp = bool(cp_design < min_cond_power)

    if harm_p or harm_dd:
        reason = 'DD_EXCESS_GT_1000' if harm_dd else 'HARM_P_LT_0_01'
        return {
            'evaluated': True, 'triggered': True, 'status': 'HARMFUL', 'reason': reason,
            'p_neg': round(float(p_neg), 6) if (p_neg is not None and np.isfinite(p_neg)) else None,
            'dd_diff': round(dd_diff, 2),
            'cond_power_design': round(cp_design, 4) if cp_design is not None else None,
            'cond_power_trend': round(cp_trend, 4) if cp_trend is not None else None,
        }
    if futile_cp:
        return {
            'evaluated': True, 'triggered': True, 'status': 'FUTILE', 'reason': 'COND_POWER_LT_10PCT',
            'p_neg': round(float(p_neg), 6) if (p_neg is not None and np.isfinite(p_neg)) else None,
            'dd_diff': round(dd_diff, 2),
            'cond_power_design': round(cp_design, 4),
            'cond_power_trend': round(cp_trend, 4) if cp_trend is not None else None,
        }
    return {
        'evaluated': True, 'triggered': False, 'status': 'CONTINUE', 'reason': None,
        'p_neg': round(float(p_neg), 6) if (p_neg is not None and np.isfinite(p_neg)) else None,
        'dd_diff': round(dd_diff, 2),
        'cond_power_design': round(cp_design, 4) if cp_design is not None else None,
        'cond_power_trend': round(cp_trend, 4) if cp_trend is not None else None,
    }


def apply_holm(arm_results, alpha=ALPHA_HOLM):
    """Apply Holm-Bonferroni step-down at family-wise alpha=0.10 across concurrent arms in-place."""
    m = len(arm_results)
    if m == 0:
        return arm_results
    pvals = [
        float(r['p_ldobf']) if (r.get('p_ldobf') is not None and np.isfinite(r['p_ldobf']) and r.get('read_eligible', True)) else 1.0
        for r in arm_results
    ]
    order = sorted(range(m), key=lambda i: pvals[i])
    running_max = 0.0
    for rank, idx in enumerate(order):
        adj = min(1.0, (m - rank) * pvals[idx])
        running_max = max(running_max, adj)
        arm_results[idx]['p_holm'] = round(float(running_max), 6)
        arm_results[idx]['holm_pass'] = bool(arm_results[idx].get('read_eligible', False) and running_max <= alpha)
    return arm_results


def score_arm(
    arm_id,
    paired,
    nq_moves=None,
    n_max=DEFAULT_N_MAX,
    read_fracs=(0.5, 1.0),
    min_dis_by_frac=None,
    harm_milestones=HARM_MILESTONES,
    day_trades=None,
    alpha_holm=ALPHA_HOLM,
):
    """Compute jackknife inference, LD-OBF read, harm/futility check, and S3 guards for one arm."""
    d_series = paired['d_series']
    d_arr = d_series.to_numpy(float)
    n_sess = int(paired['n_sessions'])
    n_dis_sess = int(paired['n_disagreed_sessions'])
    dd_arm = float(paired['dd_arm'])
    dd_b0 = float(paired['dd_b0'])
    dd_diff = round(dd_arm - dd_b0, 2)
    delta = float(np.sum(d_arr))
    best_day_delta = float(np.max(d_arr)) if len(d_arr) else 0.0
    jackknife_delta = round(delta - best_day_delta, 2) if len(d_arr) >= 2 else None
    jackknife_pass = bool(jackknife_delta is not None and jackknife_delta > 0.0)

    # Read inference uses strict G_eff >= 8 calibration; harm milestone (30d -> G=6) allows G_eff >= 2
    jk_read = jackknife_daily_diff(d_arr, G=SEQ_JK_G, adaptive_G=True, require_min_g=8)
    jk_harm = jk_read if n_sess >= 56 else jackknife_daily_diff(d_arr, G=6, adaptive_G=False, require_min_g=2)

    bounds = OBF_BOUNDS_120 if (tuple(read_fracs) == (0.5, 1.0) and n_max == 120) else ld_obf_boundaries(read_fracs, ALPHA_ONE_SIDED)
    min_dis_map = min_dis_by_frac or DEFAULT_MIN_DIS_BY_READ
    t_frac = float(n_sess) / float(n_max)
    matched_frac = next((f for f in sorted(bounds) if abs(t_frac - f) < 1e-9), None)
    is_read = matched_frac is not None

    z_eq = None
    p_one = jk_read.get('p_one_pos')
    if p_one is not None and np.isfinite(p_one):
        z_eq = float(scipy_stats.norm.isf(np.clip(p_one, 1e-15, 1.0 - 1e-15)))

    obf_pass = False
    p_ldobf = None
    z_bound = None
    alpha_exit = None
    min_dis_req = None
    read_eligible = False

    if is_read:
        b = bounds[matched_frac]
        z_bound = b['z']
        alpha_exit = b['alpha_exit']
        min_dis_req = int(min_dis_map.get(matched_frac, 10 if matched_frac < 1.0 else 20))
        if n_dis_sess >= min_dis_req and jk_read['status'] == 'OK' and p_one is not None and np.isfinite(p_one):
            read_eligible = True
            obf_pass = bool(p_one <= alpha_exit)
            p_ldobf = min(1.0, float(p_one) * (float(alpha_holm) / float(alpha_exit)))
        else:
            p_ldobf = 1.0

    harm = check_harm_futility(
        jk_harm,
        n_dis_sess,
        dd_arm,
        dd_b0,
        n_sess,
        n_max=n_max,
        milestones=harm_milestones,
        z_final=bounds[max(bounds)]['z'],
    )

    ud, both_dirs = None, None
    if nq_moves is not None:
        ud = BS.up_down_split(d_series, nq_moves)
        both_dirs = BS.passes_both_directions(ud) if ud.get('n_days', 0) >= 3 else None

    race_info = None
    if day_trades is not None and len(day_trades):
        race_info = PR.race_intraday(day_trades, n_paths=5000, seed=20261202)

    return {
        'arm_id': arm_id,
        'n_sessions': n_sess,
        'n_max': int(n_max),
        'n_disagreed': paired['n_disagreed'],
        'n_disagreed_sessions': n_dis_sess,
        'n_cascade_disagreed': paired['n_cascade_disagreed'],
        'n_direct_disagreed': paired['n_direct_disagreed'],
        'delta': round(delta, 2),
        'mean_d': round(float(jk_read['diff']), 4) if np.isfinite(jk_read['diff']) else None,
        'se': round(float(jk_read['se']), 4) if np.isfinite(jk_read['se']) else None,
        't_stat': round(float(jk_read['t']), 4) if np.isfinite(jk_read['t']) else None,
        'df': int(jk_read['df']),
        'G': int(jk_read['G']),
        'p_two': round(float(jk_read['p']), 6) if np.isfinite(jk_read['p']) else None,
        'p_one': round(float(p_one), 6) if (p_one is not None and np.isfinite(p_one)) else None,
        'z_eq': round(float(z_eq), 4) if z_eq is not None else None,
        'is_scheduled_read': is_read,
        'read_frac': matched_frac,
        'min_disagreed_required': min_dis_req,
        'read_eligible': read_eligible,
        'z_bound': z_bound,
        'alpha_exit': round(float(alpha_exit), 6) if alpha_exit is not None else None,
        'p_ldobf': round(float(p_ldobf), 6) if p_ldobf is not None else None,
        'obf_pass': obf_pass,
        'p_holm': None,
        'holm_pass': False,
        'harm_check': harm,
        'jackknife_delta': jackknife_delta,
        'best_day_delta': round(best_day_delta, 2),
        'jackknife_pass': jackknife_pass,
        'dd_arm': round(dd_arm, 2),
        'dd_b0': round(dd_b0, 2),
        'dd_diff': dd_diff,
        'dd_ok': bool(dd_diff <= 0.0),
        'up_down_delta': ud,
        'passes_both_directions': both_dirs,
        'pass_race_intraday': race_info,
        'status': 'RUNNING',
        'status_reason': None,
    }


def finalize_arm_status(res):
    """Apply harm/futility and S3 promotion guards after Holm step-down."""
    harm = res['harm_check']
    if harm.get('triggered'):
        res['status'] = harm['status']
        res['status_reason'] = harm['reason']
        return res
    if not res['is_scheduled_read']:
        res['status'] = 'WAIT_NEXT_READ'
        res['status_reason'] = 'BETWEEN_READS_COUNTS_ONLY'
        return res
    if not res['read_eligible']:
        res['status'] = 'RUNNING' if res['read_frac'] < 1.0 else 'FAIL'
        res['status_reason'] = 'BELOW_DISAGREED_FLOOR'
        return res
    if res['holm_pass'] and res['obf_pass']:
        if not res['jackknife_pass']:
            res['status'] = 'FAIL' if res['read_frac'] >= 1.0 else 'RUNNING'
            res['status_reason'] = 'FAILS_JACKKNIFE_DELTA'
        elif not res['dd_ok']:
            res['status'] = 'FAIL' if res['read_frac'] >= 1.0 else 'RUNNING'
            res['status_reason'] = 'FAILS_DD_LE_B0'
        elif res['passes_both_directions'] is None:
            res['status'] = 'RUNNING'
            res['status_reason'] = 'DIRECTION_CHECK_MISSING'
        elif not res['passes_both_directions']:
            res['status'] = 'FAIL' if res['read_frac'] >= 1.0 else 'RUNNING'
            res['status_reason'] = 'FAILS_UP_OR_DOWN_DAYS'
        else:
            res['status'] = 'PROMOTE_READY'
            res['status_reason'] = 'PASS_SEQ_AND_S3_GUARDS'
        return res
    res['status'] = 'FAIL' if res['read_frac'] >= 1.0 else 'RUNNING'
    res['status_reason'] = 'BELOW_BOUNDARY'
    return res


def evaluate_arms(arms_payload, nq_moves=None, alpha_holm=ALPHA_HOLM):
    """Evaluate a concurrent cohort of arms in one Holm family.

    arms_payload: list of dicts {'arm_id': str, 'paired': dict, ...optional overrides}.
    """
    results = []
    for item in arms_payload:
        res = score_arm(
            item['arm_id'],
            item['paired'],
            nq_moves=nq_moves,
            n_max=item.get('n_max', DEFAULT_N_MAX),
            read_fracs=item.get('read_fracs', (0.5, 1.0)),
            min_dis_by_frac=item.get('min_dis_by_frac'),
            harm_milestones=item.get('harm_milestones', HARM_MILESTONES),
            day_trades=item.get('day_trades'),
            alpha_holm=alpha_holm,
        )
        results.append(res)
    apply_holm(results, alpha=alpha_holm)
    for res in results:
        finalize_arm_status(res)
    return results


def sim_null_series(n_days, phi, p_zero, rng, df_t=4, ar_weight=0.10):
    """Synthetic AR(1) + Student-t(df_t) + sparse-zero null daily difference series."""
    e = rng.standard_t(df_t, size=n_days) / math.sqrt(df_t / (df_t - 2.0))
    a = np.empty(n_days, dtype=np.float64)
    a[0] = rng.standard_normal()
    innov_sd = math.sqrt(max(0.0, 1.0 - phi * phi))
    for t in range(1, n_days):
        a[t] = phi * a[t - 1] + innov_sd * rng.standard_normal()
    z = math.sqrt(ar_weight) * a + math.sqrt(1.0 - ar_weight) * e
    if p_zero > 0.0:
        active = rng.random(n_days) >= p_zero
        if int(active.sum()) < 20:
            # Ensure floored active sessions so jackknife denominator stays well-defined
            idx_on = rng.choice(n_days, size=min(20, n_days), replace=False)
            active[idx_on] = True
        z = np.where(active, z, 0.0)
    return z


def sim_markov_zero_series(n_days, phi, p_zero, mean_on_run=15.0, rng=None, df_t=4, ar_weight=0.10):
    """Synthetic AR(1) + Student-t(df_t) + Markov-clustered-zero null series (mean ON run length = 15)."""
    e = rng.standard_t(df_t, size=n_days) / math.sqrt(df_t / (df_t - 2.0))
    a = np.empty(n_days, dtype=np.float64)
    a[0] = rng.standard_normal()
    innov_sd = math.sqrt(max(0.0, 1.0 - phi * phi))
    for t in range(1, n_days):
        a[t] = phi * a[t - 1] + innov_sd * rng.standard_normal()
    z = math.sqrt(ar_weight) * a + math.sqrt(1.0 - ar_weight) * e
    if p_zero > 0.0:
        p_stop = min(0.99, 1.0 / max(1.0, float(mean_on_run)))
        p_start = min(0.99, p_stop * (1.0 - float(p_zero)) / max(1e-6, float(p_zero)))
        active = np.empty(n_days, dtype=bool)
        state = bool(rng.random() >= p_zero)
        u = rng.random(n_days)
        for t in range(n_days):
            active[t] = state
            if state:
                if u[t] < p_stop:
                    state = False
            else:
                if u[t] < p_start:
                    state = True
        if int(active.sum()) < 20:
            idx_on = rng.choice(n_days, size=min(20, n_days), replace=False)
            active[idx_on] = True
        z = np.where(active, z, 0.0)
    return z


def run_calibrate(n_seeds=CALIB_SEEDS, out_path=OUT_CAL, seed_base=20261202):
    """Synthetic null calibration (cv-120): 9 core AR(1)+t(4)+sparse-zero cells + 3 stress cells x 1,000 seeds."""
    _assert_worktree_path(out_path)
    cells = []
    for phi in CALIB_PHIS:
        for p_zero in CALIB_P_ZEROS:
            cells.append({'label': f'phi={phi:.1f},p0={p_zero:.2f}', 'n_days': 120, 'phi': phi, 'p_zero': p_zero, 'df_t': 4, 'ar_weight': 0.10})
    # 3 stress cells
    cells.append({'label': 'stress_phi0.8_p0.75', 'n_days': 120, 'phi': 0.8, 'p_zero': 0.75, 'df_t': 4, 'ar_weight': 0.10})
    cells.append({'label': 'stress_N60_phi0.5', 'n_days': 60, 'phi': 0.5, 'p_zero': 0.35, 'df_t': 4, 'ar_weight': 0.10})
    cells.append({'label': 'stress_t3_ar0.25', 'n_days': 120, 'phi': 0.5, 'p_zero': 0.50, 'df_t': 3, 'ar_weight': 0.25})

    z1_crit = OBF_BOUNDS_120[0.5]['alpha_exit']
    z2_crit = OBF_BOUNDS_120[1.0]['alpha_exit']

    rows = []
    all_pass = True
    for c_idx, cell in enumerate(cells):
        rng = np.random.default_rng(seed_base + c_idx * 10000)
        rej_two_05 = 0
        rej_seq_obf = 0
        valid_n = 0
        n_days = cell['n_days']
        for _ in range(n_seeds):
            d = sim_null_series(n_days, cell['phi'], cell['p_zero'], rng, df_t=cell['df_t'], ar_weight=cell['ar_weight'])
            res = jackknife_daily_diff(d, G=SEQ_JK_G, adaptive_G=True, require_min_g=8)
            if res['status'] != 'OK':
                continue
            valid_n += 1
            if res['p'] <= 0.05:
                rej_two_05 += 1
            if n_days == 120:
                r1 = jackknife_daily_diff(d[:60], G=SEQ_JK_G, adaptive_G=True, require_min_g=8)
                n_dis_1 = int((np.abs(d[:60]) > 1e-9).sum())
                n_dis_2 = int((np.abs(d) > 1e-9).sum())
                pass1 = (n_dis_1 >= 10) and (r1['status'] == 'OK') and (r1['p_one_pos'] <= z1_crit)
                pass2 = (n_dis_2 >= 20) and (res['p_one_pos'] <= z2_crit)
                if pass1 or pass2:
                    rej_seq_obf += 1
        cell_pass = bool(rej_two_05 <= CALIB_MAX_REJ)
        if not cell_pass:
            all_pass = False
        rows.append({
            **cell,
            'n_seeds': n_seeds,
            'valid_n': valid_n,
            'rej_two_sided_05': rej_two_05,
            'rate_two_sided_05': round(rej_two_05 / max(1, valid_n), 4),
            'rej_seq_ldobf_05': rej_seq_obf if n_days == 120 else None,
            'rate_seq_ldobf_05': round(rej_seq_obf / max(1, valid_n), 4) if n_days == 120 else None,
            'max_allowed': CALIB_MAX_REJ,
            'PASS': cell_pass,
        })

    out = {
        'n_cells': len(rows),
        'n_seeds': n_seeds,
        'max_allowed_per_1000': CALIB_MAX_REJ,
        'all_pass': all_pass,
        'ld_obf_120': OBF_BOUNDS_120,
        'cells': rows,
    }
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, 'w', encoding='utf-8') as fh:
        json.dump(out, fh, indent=2)
    return out


def run_retro_calibrate(n_seeds=CALIB_SEEDS, out_path=OUT_RETRO_CAL, seed_base=20261202):
    """Retro calibration gate (prereg B3, cv-120): G=20 at N=1,550 and N=970 across core, ar_weight=0.35, and Markov-clustered-zero cells.

    Checks BOTH two-sided 0.05 <= 66/1,000 and one-sided 0.05 <= 66/1,000 in every cell,
    plus empirical BH q=0.10 family false-discovery rate <= 0.15 across m=13 correlated null arms.
    """
    _assert_worktree_path(out_path)
    cells = []
    for n_days in (1550, 970):
        for phi in CALIB_PHIS:
            for p_zero in CALIB_P_ZEROS:
                cells.append({
                    'label': f'N{n_days}_phi={phi:.1f},p0={p_zero:.2f}',
                    'n_days': n_days, 'phi': phi, 'p_zero': p_zero,
                    'df_t': 4, 'ar_weight': 0.10, 'zero_mode': 'iid', 'mean_on_run': None,
                })
        cells.append({
            'label': f'N{n_days}_ar0.35_phi0.4_p0.35',
            'n_days': n_days, 'phi': 0.4, 'p_zero': 0.35,
            'df_t': 4, 'ar_weight': 0.35, 'zero_mode': 'iid', 'mean_on_run': None,
        })
        cells.append({
            'label': f'N{n_days}_ar0.35_phi0.7_p0.35',
            'n_days': n_days, 'phi': 0.7, 'p_zero': 0.35,
            'df_t': 4, 'ar_weight': 0.35, 'zero_mode': 'iid', 'mean_on_run': None,
        })
        for p0 in (0.50, 0.75):
            cells.append({
                'label': f'N{n_days}_mkv15_phi0.4_p0={p0:.2f}',
                'n_days': n_days, 'phi': 0.4, 'p_zero': p0,
                'df_t': 4, 'ar_weight': 0.10, 'zero_mode': 'markov', 'mean_on_run': 15.0,
            })
            cells.append({
                'label': f'N{n_days}_mkv15_phi0.7_ar0.35_p0={p0:.2f}',
                'n_days': n_days, 'phi': 0.7, 'p_zero': p0,
                'df_t': 4, 'ar_weight': 0.35, 'zero_mode': 'markov', 'mean_on_run': 15.0,
            })

    rows = []
    all_pass = True
    for c_idx, cell in enumerate(cells):
        rng = np.random.default_rng(seed_base + 500000 + c_idx * 10000)
        rej_two_05 = 0
        rej_one_05 = 0
        valid_n = 0
        n_days = cell['n_days']
        for _ in range(n_seeds):
            if cell['zero_mode'] == 'markov':
                d = sim_markov_zero_series(
                    n_days, cell['phi'], cell['p_zero'],
                    mean_on_run=cell['mean_on_run'], rng=rng,
                    df_t=cell['df_t'], ar_weight=cell['ar_weight'],
                )
            else:
                d = sim_null_series(
                    n_days, cell['phi'], cell['p_zero'], rng,
                    df_t=cell['df_t'], ar_weight=cell['ar_weight'],
                )
            res = jackknife_daily_diff(d, G=RETRO_JK_G, adaptive_G=False, require_min_g=RETRO_JK_G)
            if res['status'] != 'OK':
                continue
            valid_n += 1
            if res['p'] <= 0.05:
                rej_two_05 += 1
            if res['p_one_pos'] <= 0.05:
                rej_one_05 += 1
        max_allowed = int(round(CALIB_MAX_REJ * (n_seeds / 1000.0)))
        cell_pass = bool(rej_two_05 <= max_allowed and rej_one_05 <= max_allowed)
        if not cell_pass:
            all_pass = False
        rows.append({
            **cell,
            'G': RETRO_JK_G,
            'n_seeds': n_seeds,
            'valid_n': valid_n,
            'rej_two_sided_05': rej_two_05,
            'rate_two_sided_05': round(rej_two_05 / max(1, valid_n), 4),
            'rej_one_sided_05': rej_one_05,
            'rate_one_sided_05': round(rej_one_05 / max(1, valid_n), 4),
            'max_allowed': max_allowed,
            'PASS': cell_pass,
        })

    # Empirical BH q=0.10 family false-discovery rate check on m=13 correlated null arms at N=1550
    rng_bh = np.random.default_rng(seed_base + 999999)
    n_bh_fams = max(200, min(500, n_seeds))
    m_arms = 13
    n_bh_days = 1550
    bh_any_disc = 0
    for _ in range(n_bh_fams):
        shared = sim_markov_zero_series(n_bh_days, 0.7, 0.35, mean_on_run=15.0, rng=rng_bh, df_t=4, ar_weight=0.35)
        p_list = []
        for _a in range(m_arms):
            idio = sim_markov_zero_series(n_bh_days, 0.7, 0.35, mean_on_run=15.0, rng=rng_bh, df_t=4, ar_weight=0.35)
            d_arm = 0.7 * shared + math.sqrt(1.0 - 0.49) * idio
            r_arm = jackknife_daily_diff(d_arm, G=RETRO_JK_G, adaptive_G=False, require_min_g=RETRO_JK_G)
            p_list.append(r_arm['p_one_pos'] if r_arm['status'] == 'OK' else 1.0)
        p_arr = np.asarray(p_list, dtype=float)
        order = np.argsort(p_arr)
        ranked = p_arr[order] * m_arms / (np.arange(m_arms) + 1)
        q_arr = np.empty(m_arms)
        q_arr[order] = np.minimum.accumulate(ranked[::-1])[::-1].clip(max=1.0)
        if np.any(q_arr <= 0.10):
            bh_any_disc += 1
    bh_fdr = round(bh_any_disc / max(1, n_bh_fams), 4)
    bh_pass = bool(bh_fdr <= 0.15)
    if not bh_pass:
        all_pass = False

    out = {
        'mode': 'RETRO_B3',
        'G': RETRO_JK_G,
        'n_cells': len(rows),
        'n_seeds': n_seeds,
        'max_allowed': int(round(CALIB_MAX_REJ * (n_seeds / 1000.0))),
        'bh_fdr_check': {'m_arms': m_arms, 'n_days': n_bh_days, 'n_fams': n_bh_fams, 'false_discovery_families': bh_any_disc, 'fdr': bh_fdr, 'max_allowed': 0.15, 'PASS': bh_pass},
        'all_pass': all_pass,
        'cells': rows,
    }
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, 'w', encoding='utf-8') as fh:
        json.dump(out, fh, indent=2)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--calibrate', action='store_true')
    ap.add_argument('--calibrate-retro', action='store_true')
    ap.add_argument('--seeds', type=int, default=CALIB_SEEDS)
    ap.add_argument('--out', default=None)
    a = ap.parse_args()
    if a.calibrate_retro:
        out_p = a.out or OUT_RETRO_CAL
        res = run_retro_calibrate(n_seeds=a.seeds, out_path=out_p)
        print(f"seq_scorer retro calibration (G={res['G']}): cells={res['n_cells']} seeds={res['n_seeds']} max_rej<={res['max_allowed']} bh_fdr={res['bh_fdr_check']['fdr']:.4f} (pass={res['bh_fdr_check']['PASS']}) all_pass={res['all_pass']}")
        print(f"{'CELL':<40} {'N':>4} {'TWO_05':>8} {'RATE2':>7} {'ONE_05':>8} {'RATE1':>7} {'PASS':>6}")
        for r in res['cells']:
            print(f"{r['label']:<40} {r['n_days']:>4} {r['rej_two_sided_05']:>8} {r['rate_two_sided_05']:>7.4f} {r['rej_one_sided_05']:>8} {r['rate_one_sided_05']:>7.4f} {str(r['PASS']):>6}")
        if not res['all_pass']:
            sys.exit(1)
    elif a.calibrate:
        out_p = a.out or OUT_CAL
        res = run_calibrate(n_seeds=a.seeds, out_path=out_p)
        print(f"seq_scorer calibration: cells={res['n_cells']} seeds={res['n_seeds']} max_rej<={res['max_allowed_per_1000']} all_pass={res['all_pass']}")
        print(f"{'CELL':<24} {'N':>4} {'TWO_05':>8} {'RATE':>7} {'SEQ_OBF':>8} {'RATE':>7} {'PASS':>6}")
        for r in res['cells']:
            seq_s = f"{r['rej_seq_ldobf_05']:>8}" if r['rej_seq_ldobf_05'] is not None else f"{'-':>8}"
            seq_r = f"{r['rate_seq_ldobf_05']:>7.4f}" if r['rate_seq_ldobf_05'] is not None else f"{'-':>7}"
            print(f"{r['label']:<24} {r['n_days']:>4} {r['rej_two_sided_05']:>8} {r['rate_two_sided_05']:>7.4f} {seq_s} {seq_r} {str(r['PASS']):>6}")
        if not res['all_pass']:
            sys.exit(1)
    else:
        print(json.dumps({'ld_obf_120': OBF_BOUNDS_120}, indent=2))


if __name__ == '__main__':
    main()
