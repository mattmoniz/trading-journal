"""Globex wider targets (2R/3R/next causal level) & VACUUM_EXP_ exit tuning on the LIVE delay band (Job J21).

Follows J20 (scripts/fire_sim/globex_exit_variants.py, look 453) with fixed arms written before any
outcome is read. Reuses:
  - scripts/fire_sim/globex_exit_variants.py (causal Globex EWMA context, LIVE band, sealed/blind
    checks, hr-061 H1/H2 split, day-block paired bootstrap, EvaluationAccount P(pass) proxy,
    top-5-day concentration)
  - scripts/fire_sim/level_context.py (build_session_static_levels, active_levels_at_time,
    load_db_tables)
  - scripts/msm/fire_sim.py:
      * simulate_fire (L139-L170) for STOP_TARGET_EXPIRY (B0-B3)
      * simulate_volbar_timed_fire (L343-L346; volbar_end_sec L330-L340) for TIMED_VOLBAR_30 (V0-V4)

Fixed arms (no parameter search beyond listed values; m=7 non-baseline arms in combined Holm):
  Part 1 — Globex STOP_TARGET_EXPIRY fires:
    B0 DESIGNED   : setup's own stop / target / expiry (baseline).
    B1 TARGET_2R  : target = 2R from LIVE fill (R = side * (live_entry - stop)), stop unchanged.
    B2 TARGET_3R  : target = 3R from LIVE fill, stop unchanged.
    B3 NEXT_LEVEL : target = next structural level beyond T1 in trade direction from
                    level_context.py's causal levels (fallback to designed T1 if none within 3R
                    of LIVE fill), stop unchanged.
  Part 2 — Globex VACUUM_EXP_ fires (TIMED_VOLBAR_30):
    V0 DESIGNED   : 30 x 500V bars, designed stop (baseline).
    V1 HOLD_20    : 20 x 500V bars, designed stop.
    V2 HOLD_45    : 45 x 500V bars, designed stop.
    V3 STOP_0_75X : 30 x 500V bars, stop distance x 0.75 from entry_ref.
    V4 STOP_1_50X : 30 x 500V bars, stop distance x 1.50 from entry_ref.

Headline = Sim1-active Globex types (excluding the 24 demoted types, reported separately;
POC_ROTATION_JOIN reported separately as APPROXIMATE baseline).
An arm "holds up" iff paired diff > 0 in BOTH halves (H1 & H2) AND Holm-adjusted (m=7) 95%
day-block CI lower bound > 0. B1-B3 also include a cv-029 randomised-direction placebo.

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/globex_targets_vacuum.py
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
import fire_sim as FS
import leaderboard as LB
import level_context as LC
import globex_exit_variants as GEV
from simulate_fires import (
    SEALED_START,
    SEALED_END,
    _ts_to_session_sec,
    load_lag_classification,
)

if not os.path.exists(os.path.join(LB.ROOT, 'node_modules')) and os.path.exists(os.path.join(MAIN_ROOT, 'node_modules')):
    LB.ROOT = MAIN_ROOT

DATE_START = GEV.DATE_START
DATE_END = GEV.DATE_END
H1_START = GEV.H1_START
H1_END = GEV.H1_END
H2_START = GEV.H2_START
H2_END = GEV.H2_END
POST_SEAL_MIN = GEV.POST_SEAL_MIN

SEED = GEV.SEED
N_BOOT = GEV.N_BOOT
N_EVAL_REPS = GEV.N_EVAL_REPS
EVAL_MAX_DAYS = GEV.EVAL_MAX_DAYS
N_PLACEBO_DRAWS = GEV.N_PLACEBO_DRAWS
ALPHA_ONE_SIDED = GEV.ALPHA_ONE_SIDED

LOOK_FAMILY = 'globex_targets_vacuum_explore_20261122'
PART1_ARMS = ('B0', 'B1', 'B2', 'B3')
PART2_ARMS = ('V0', 'V1', 'V2', 'V3', 'V4')
ALL_TEST_ARMS = ('B1', 'B2', 'B3', 'V1', 'V2', 'V3', 'V4')


def log_explore_look():
    """Log ONE EXPLORE look (tests=7) via scripts/msm/log_look.mjs before reading any outcomes."""
    payload = {
        'family': LOOK_FAMILY,
        'dataWindow': f'{DATE_START}..{DATE_END} (clean Globex MARKET_MECHANICS, post-seal)',
        'kind': 'EXPLORE',
        'tests': 7,
        'label': 'J21 Globex wider targets (B1 2R, B2 3R, B3 next causal level <=3R) + VACUUM_EXP_ volbar/stop tuning (V1 20b, V2 45b, V3 0.75x, V4 1.5x) on LIVE band',
        'script': 'scripts/fire_sim/globex_targets_vacuum.py',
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


def build_causal_level_context(minutes_df, min_db_date=POST_SEAL_MIN):
    """Prepare causal level_context inputs (zero sealed-window rows)."""
    mn = minutes_df.copy()
    mn['date'] = mn['date'].astype(str)
    GEV.assert_no_sealed(mn['date'], label='NQ_minutes_level_ctx')
    mn = mn[mn['date'] >= POST_SEAL_MIN].sort_values(['date', 'sec']).reset_index(drop=True)

    lp_df, dvl_df, acd_df = LC.load_db_tables(min_date=min_db_date)
    for label, tbl, col in (
        ('level_prices', lp_df, 'trade_date'),
        ('developing_value_log', dvl_df, 'trade_date'),
        ('acd_daily_log', acd_df, 'trade_date'),
    ):
        if len(tbl) > 0:
            GEV.assert_no_sealed(tbl[col], label=label)

    lp_by_date = {}
    if len(lp_df) > 0:
        for d, g in lp_df.groupby('trade_date', sort=True):
            lp_by_date[str(d)] = {
                str(r.level_name): (float(r.price), str(r.category))
                for r in g.itertuples() if pd.notna(r.price)
            }
    lp_dates_sorted = sorted(lp_by_date.keys())

    mn_by_date = {}
    rth_mn_by_date = {}
    if len(mn) > 0:
        for d, g in mn.groupby('date', sort=True):
            gs = g.sort_values('sec')
            mn_by_date[str(d)] = gs
            rth_part = gs[(gs['sec'] >= LC.RTH_OPEN_S) & (gs['sec'] < LC.RTH_CLOSE_S)]
            if len(rth_part) > 0:
                rth_mn_by_date[str(d)] = rth_part

    return {
        'lp_by_date': lp_by_date,
        'lp_dates_sorted': lp_dates_sorted,
        'dvl_df': dvl_df,
        'acd_df': acd_df,
        'mn_by_date': mn_by_date,
        'rth_mn_by_date': rth_mn_by_date,
        'static_cache': {},
    }


def get_active_levels_causal(level_ctx, d_sess, t_sec):
    """Return dict {level_name: (price, category)} causally known strictly before t_sec."""
    d = str(d_sess)
    cache = level_ctx['static_cache']
    if d not in cache:
        cache[d] = LC.build_session_static_levels(
            d,
            level_ctx['lp_by_date'],
            level_ctx['lp_dates_sorted'],
            level_ctx['dvl_df'],
            level_ctx['acd_df'],
            level_ctx['rth_mn_by_date'],
        )
    static_lvls, lp_raw, is_first_rth_of_month = cache[d]
    return LC.active_levels_at_time(
        d, float(t_sec), static_lvls, lp_raw, is_first_rth_of_month, level_ctx['mn_by_date'].get(d),
    )


def compute_r_target(entry, stop, t1, side, mult):
    """Target = entry + side * mult * R where R = side * (entry - stop); fallback to t1 if R <= 0."""
    r_dist = side * (float(entry) - float(stop))
    if not math.isfinite(r_dist) or r_dist <= 0.0:
        return float(t1), False
    return float(entry) + side * float(mult) * r_dist, True


def choose_b3_target(entry, stop, t1, side, active_lvls):
    """Next structural level beyond T1 in trade direction from causal active_lvls, capped at 3R from LIVE fill.

    Falls back to designed t1 if R <= 0 or no causal level satisfies:
      1) side * (level - t1) > 1e-6 (strictly beyond T1 in trade direction)
      2) side * (level - entry) > 1e-6 (in trade direction from LIVE fill)
      3) side * (level - entry) <= 3 * R + 1e-9 (within 3R of LIVE fill)
    """
    r_dist = side * (float(entry) - float(stop))
    if not active_lvls or not math.isfinite(r_dist) or r_dist <= 0.0:
        return float(t1), None, False

    max_dist = 3.0 * r_dist
    best_key = None
    best_price = None
    best_name = None
    for name, (price, _cat) in active_lvls.items():
        if price is None or not math.isfinite(float(price)):
            continue
        p = float(price)
        beyond_t1 = side * (p - float(t1))
        from_entry = side * (p - float(entry))
        if beyond_t1 > 1e-6 and from_entry > 1e-6 and from_entry <= max_dist + 1e-9:
            key = (beyond_t1, str(name))
            if best_key is None or key < best_key:
                best_key = key
                best_price = p
                best_name = str(name)

    if best_price is None:
        return float(t1), None, False
    return float(best_price), best_name, True


def compute_vacuum_scaled_stop(entry_lo, entry_hi, stop, side, stop_mult):
    """Stop distance multiplied by stop_mult relative to designed stop distance from entry_ref."""
    entry_ref = 0.5 * (float(entry_lo) + float(entry_hi))
    stop_dist = abs(entry_ref - float(stop))
    return float(entry_ref - side * (float(stop_mult) * stop_dist))


def simulate_part1_fire(sec, px, r, open_us, sess_close_s, band, level_ctx, ewma_ctx=None):
    """Simulate B0, B1 (2R), B2 (3R), B3 (next causal level <= 3R) and precompute +/-1 placebo arms."""
    d = str(r.session_date)
    t_dec = _ts_to_session_sec(r.fired_at, open_us)
    t_exp = _ts_to_session_sec(r.expires_at, open_us)
    t_close = min(t_exp, float(sess_close_s))
    side = 1 if int(r.is_long) == 1 else -1
    entry_lo = float(r.entry_zone_low)
    entry_hi = float(r.entry_zone_high)
    stop = float(r.stop_level)
    t1 = float(r.t1_level)

    active_lvls = get_active_levels_causal(level_ctx, d, t_dec)
    sigma_fire = GEV.lookup_causal_sigma(ewma_ctx, d, t_dec) if ewma_ctx is not None else None

    # B0 DESIGNED
    res_b0 = FS.simulate_fire(sec, px, t_dec, t_close, side, entry_lo, entry_hi, stop, t1, band, rth=False, return_mtm=True)

    # Resolve LIVE entry once for geometry of B1/B2/B3
    ent = FS._resolve_entry(sec, px, t_dec, t_close, side, entry_lo, entry_hi, band, rth=False)
    if ent is None:
        res_b1 = dict(res_b0)
        res_b2 = dict(res_b0)
        res_b3 = dict(res_b0)
        r_live = np.nan
        t1_b1 = t1
        t1_b2 = t1
        t1_b3 = t1
        b3_lvl_name = None
        b3_used_level = False
    else:
        live_entry = float(ent[2])
        r_live = side * (live_entry - stop)
        t1_b1, _ = compute_r_target(live_entry, stop, t1, side, 2.0)
        t1_b2, _ = compute_r_target(live_entry, stop, t1, side, 3.0)
        t1_b3, b3_lvl_name, b3_used_level = choose_b3_target(live_entry, stop, t1, side, active_lvls)

        res_b1 = FS.simulate_fire(sec, px, t_dec, t_close, side, entry_lo, entry_hi, stop, t1_b1, band, rth=False, return_mtm=True)
        res_b2 = FS.simulate_fire(sec, px, t_dec, t_close, side, entry_lo, entry_hi, stop, t1_b2, band, rth=False, return_mtm=True)
        if b3_used_level:
            res_b3 = FS.simulate_fire(sec, px, t_dec, t_close, side, entry_lo, entry_hi, stop, t1_b3, band, rth=False, return_mtm=True)
        else:
            res_b3 = dict(res_b0)

    # Precompute cv-029 randomised-direction (+1 / -1) outcomes with identical geometry
    entry_ref = 0.5 * (entry_lo + entry_hi)
    stop_dist_des = abs(entry_ref - stop)
    t1_dist_des = abs(t1 - entry_ref)
    placebo_dir = {}
    for s_cand in (1, -1):
        stop_c = entry_ref - s_cand * stop_dist_des
        t1_b0_c = entry_ref + s_cand * t1_dist_des
        ent_c = FS._resolve_entry(sec, px, t_dec, t_close, s_cand, entry_lo, entry_hi, band, rth=False)
        if ent_c is None:
            placebo_dir[s_cand] = {'B0': 0.0, 'B1': 0.0, 'B2': 0.0, 'B3': 0.0}
        else:
            e_c = float(ent_c[2])
            t1_b1_c, _ = compute_r_target(e_c, stop_c, t1_b0_c, s_cand, 2.0)
            t1_b2_c, _ = compute_r_target(e_c, stop_c, t1_b0_c, s_cand, 3.0)
            t1_b3_c, _, _ = choose_b3_target(e_c, stop_c, t1_b0_c, s_cand, active_lvls)
            placebo_dir[s_cand] = {
                'B0': float(FS.simulate_fire(sec, px, t_dec, t_close, s_cand, entry_lo, entry_hi, stop_c, t1_b0_c, band, rth=False)['dollars']),
                'B1': float(FS.simulate_fire(sec, px, t_dec, t_close, s_cand, entry_lo, entry_hi, stop_c, t1_b1_c, band, rth=False)['dollars']),
                'B2': float(FS.simulate_fire(sec, px, t_dec, t_close, s_cand, entry_lo, entry_hi, stop_c, t1_b2_c, band, rth=False)['dollars']),
                'B3': float(FS.simulate_fire(sec, px, t_dec, t_close, s_cand, entry_lo, entry_hi, stop_c, t1_b3_c, band, rth=False)['dollars']),
            }

    return {
        'meta': {
            'id': int(r.id),
            'session_date': d,
            'trade_date': str(r.trade_date),
            'fired_at': str(r.fired_at),
            't_dec': float(t_dec),
            'setup_type': str(r.setup_type),
            'mm_family': str(r.mm_family),
            'sim_exit_model': str(r.sim_exit_model),
            'direction': str(r.direction),
            'delay_s': float(band.delay_s),
            'sigma_fire': sigma_fire,
            'r_live_pts': float(r_live) if np.isfinite(r_live) else None,
            't1_designed': t1,
            't1_b1': float(t1_b1),
            't1_b2': float(t1_b2),
            't1_b3': float(t1_b3),
            'b3_level_name': b3_lvl_name,
            'b3_used_level': bool(b3_used_level),
            'placebo_pos': placebo_dir[1],
            'placebo_neg': placebo_dir[-1],
        },
        'B0': res_b0,
        'B1': res_b1,
        'B2': res_b2,
        'B3': res_b3,
    }


def simulate_part2_fire(sec, px, size, r, open_us, sess_close_s, band, ewma_ctx=None):
    """Simulate V0 (30b), V1 (20b), V2 (45b), V3 (stop x 0.75), V4 (stop x 1.50) for VACUUM_EXP_."""
    d = str(r.session_date)
    t_dec = _ts_to_session_sec(r.fired_at, open_us)
    t_exp = _ts_to_session_sec(r.expires_at, open_us)
    t_close = min(t_exp, float(sess_close_s))
    side = 1 if int(r.is_long) == 1 else -1
    entry_lo = float(r.entry_zone_low)
    entry_hi = float(r.entry_zone_high)
    stop = float(r.stop_level)

    stop_v3 = compute_vacuum_scaled_stop(entry_lo, entry_hi, stop, side, 0.75)
    stop_v4 = compute_vacuum_scaled_stop(entry_lo, entry_hi, stop, side, 1.50)
    sigma_fire = GEV.lookup_causal_sigma(ewma_ctx, d, t_dec) if ewma_ctx is not None else None

    res_v0 = FS.simulate_volbar_timed_fire(sec, px, size, t_dec, t_close, side, entry_lo, entry_hi, stop, band, vol_per_bar=500, hold_bars=30, rth=False, return_mtm=True)
    res_v1 = FS.simulate_volbar_timed_fire(sec, px, size, t_dec, t_close, side, entry_lo, entry_hi, stop, band, vol_per_bar=500, hold_bars=20, rth=False, return_mtm=True)
    res_v2 = FS.simulate_volbar_timed_fire(sec, px, size, t_dec, t_close, side, entry_lo, entry_hi, stop, band, vol_per_bar=500, hold_bars=45, rth=False, return_mtm=True)
    res_v3 = FS.simulate_volbar_timed_fire(sec, px, size, t_dec, t_close, side, entry_lo, entry_hi, stop_v3, band, vol_per_bar=500, hold_bars=30, rth=False, return_mtm=True)
    res_v4 = FS.simulate_volbar_timed_fire(sec, px, size, t_dec, t_close, side, entry_lo, entry_hi, stop_v4, band, vol_per_bar=500, hold_bars=30, rth=False, return_mtm=True)

    return {
        'meta': {
            'id': int(r.id),
            'session_date': d,
            'trade_date': str(r.trade_date),
            'fired_at': str(r.fired_at),
            't_dec': float(t_dec),
            'setup_type': str(r.setup_type),
            'mm_family': str(r.mm_family),
            'sim_exit_model': str(r.sim_exit_model),
            'direction': str(r.direction),
            'delay_s': float(band.delay_s),
            'sigma_fire': sigma_fire,
            'stop_designed': stop,
            'stop_v3': stop_v3,
            'stop_v4': stop_v4,
        },
        'V0': res_v0,
        'V1': res_v1,
        'V2': res_v2,
        'V3': res_v3,
        'V4': res_v4,
    }


def apply_holm_across_arms(arm_boot_pooled, arm_boot_h1, arm_boot_h2, arm_order=ALL_TEST_ARMS):
    """Apply Holm across specified test arms together and require H1>0, H2>0, and Holm 95% CI LB > 0."""
    items = []
    for arm in arm_order:
        bp = arm_boot_pooled[arm]
        p_raw = bp['p_one_sided'] if bp['p_one_sided'] is not None else 1.0
        items.append({'arm': arm, 'p_raw': float(p_raw), 'boot_dist': bp['boot_dist']})

    items.sort(key=lambda x: (x['p_raw'], x['arm']))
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

        d_h1 = arm_boot_h1[arm]['mean_diff'] if arm_boot_h1[arm] is not None else None
        d_h2 = arm_boot_h2[arm]['mean_diff'] if arm_boot_h2[arm] is not None else None
        both_pos = bool(d_h1 is not None and d_h1 > 0.0 and d_h2 is not None and d_h2 > 0.0)
        holds_up = bool(
            both_pos
            and holm_ci95_lo is not None and holm_ci95_lo > 0.0
            and p_holm < ALPHA_ONE_SIDED
        )
        verdicts[arm] = {
            'holm_m': m,
            'holm_rank': rank + 1,
            'holm_multiplier': mult,
            'p_one_sided_raw': round(it['p_raw'], 5),
            'p_one_sided_holm': round(p_holm, 5),
            'holm_95_ci_lower': holm_ci95_lo,
            'h1_mean_diff': d_h1,
            'h2_mean_diff': d_h2,
            'both_halves_positive': both_pos,
            'holds_up': holds_up,
        }
    return verdicts


def evaluate_p_pass_generic(records_by_day_by_arm, arm_names, base_arm, n_reps=N_EVAL_REPS, max_days=EVAL_MAX_DAYS, seed=SEED):
    """Evaluate paired EvaluationAccount P(pass), P(breach), P(undecided) vs base_arm on day-block resamples."""
    dates = sorted(records_by_day_by_arm[base_arm].keys())
    g = len(dates)
    if g < 2:
        return {a: None for a in arm_names}, {}

    rng = np.random.default_rng(seed)
    idx_mat = rng.integers(0, g, size=(n_reps, max_days))

    arm_legs = {a: [records_by_day_by_arm[a][d] for d in dates] for a in arm_names}
    outcomes_by_arm = {}
    summary_by_arm = {}

    for a in arm_names:
        pass_flags = np.zeros(n_reps, dtype=float)
        breach_flags = np.zeros(n_reps, dtype=float)
        undec_flags = np.zeros(n_reps, dtype=float)
        dds = np.zeros(n_reps, dtype=float)
        pass_days = []

        legs_list = arm_legs[a]
        for r_i in range(n_reps):
            st, d_el, mdd, _ = GEV.replay_evaluation_sequence(legs_list, idx_mat[r_i])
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

    paired_vs_base = {}
    base_pass = outcomes_by_arm[base_arm]
    for a in arm_names:
        if a == base_arm:
            continue
        diff = outcomes_by_arm[a] - base_pass
        mean_d = float(diff.mean())
        se_d = float(np.std(diff, ddof=1) / math.sqrt(n_reps)) if n_reps > 1 else 0.0
        paired_vs_base[a] = {
            'delta_p_pass': round(mean_d, 4),
            'se': round(se_d, 4),
            'ci95': [round(mean_d - 1.95996 * se_d, 4), round(mean_d + 1.95996 * se_d, 4)],
        }
    return summary_by_arm, paired_vs_base


def run_direction_placebo_b1_b3(cohort_df, arm_records, n_draws=N_PLACEBO_DRAWS, seed=SEED):
    """cv-029 randomised-direction placebo with identical geometry for B1-B3 (both abs level and vs-B0 delta)."""
    if len(cohort_df) == 0:
        return {}
    rec_by_id = {int(r['meta']['id']): r['meta'] for r in arm_records}
    ids = cohort_df['id'].astype(int).tolist()
    n = len(ids)

    pos = {a: np.array([rec_by_id[i]['placebo_pos'][a] for i in ids], dtype=float) for a in PART1_ARMS}
    neg = {a: np.array([rec_by_id[i]['placebo_neg'][a] for i in ids], dtype=float) for a in PART1_ARMS}

    rng = np.random.default_rng(seed)
    flips = rng.random((n_draws, n)) < 0.5  # True -> +1, False -> -1

    out = {}
    for arm in ('B1', 'B2', 'B3'):
        obs_mean = float(cohort_df[f'dollars_{arm}'].mean())
        obs_delta = float(cohort_df[f'diff_{arm}'].mean())

        abs_draws = np.where(flips, pos[arm], neg[arm]).mean(axis=1)
        delta_draws = np.where(flips, pos[arm] - pos['B0'], neg[arm] - neg['B0']).mean(axis=1)

        abs_mean = float(np.mean(abs_draws))
        abs_sd = float(np.std(abs_draws, ddof=1)) if n_draws > 1 else 0.0
        abs_thresh = abs_mean + 2.0 * abs_sd

        d_mean = float(np.mean(delta_draws))
        d_sd = float(np.std(delta_draws, ddof=1)) if n_draws > 1 else 0.0
        d_thresh = d_mean + 2.0 * d_sd

        out[arm] = {
            'n_fires': int(n),
            'n_draws': int(n_draws),
            'obs_mean': round(obs_mean, 2),
            'placebo_abs_mean': round(abs_mean, 2),
            'placebo_abs_sd': round(abs_sd, 2),
            'placebo_abs_mean_plus_2sd': round(abs_thresh, 2),
            'beats_abs_placebo_2sd': bool(obs_mean > abs_thresh),
            'empirical_p_abs': round(float((np.sum(abs_draws >= obs_mean) + 1.0) / (n_draws + 1.0)), 4),
            'obs_delta_vs_b0': round(obs_delta, 2),
            'placebo_delta_mean': round(d_mean, 2),
            'placebo_delta_sd': round(d_sd, 2),
            'placebo_delta_mean_plus_2sd': round(d_thresh, 2),
            'beats_delta_placebo_2sd': bool(obs_delta > d_thresh),
            'empirical_p_delta': round(float((np.sum(delta_draws >= obs_delta) + 1.0) / (n_draws + 1.0)), 4),
        }
    return out


def evaluate_arm_group(cohort_df, arm_records, arm_names, base_arm, include_p_pass=True, include_placebo=False):
    """Compute slice summaries (pooled, H1, H2), boot distributions, P(pass), placebo, and top-5 concentration."""
    if len(cohort_df) == 0:
        return {'n': 0, 'days': 0, 'slices': {}, 'boot_by_slice': {}}

    slices = {
        'pooled': cohort_df,
        'H1': cohort_df[(cohort_df['session_date'] >= H1_START) & (cohort_df['session_date'] <= H1_END)],
        'H2': cohort_df[(cohort_df['session_date'] >= H2_START) & (cohort_df['session_date'] <= H2_END)],
    }

    slice_out = {}
    boot_by_slice = {}
    for s_name, sdf in slices.items():
        s_boot = {}
        arm_stats = {}
        for arm in arm_names:
            dcol = f'dollars_{arm}'
            shape = GEV.payoff_shape_stats(sdf, dcol)
            if arm != base_arm:
                b = GEV.day_block_paired_bootstrap(sdf, f'diff_{arm}')
                s_boot[arm] = b
                b_pub = {k: v for k, v in b.items() if k != 'boot_dist'}
            else:
                b_pub = None
            arm_stats[arm] = {'payoff': shape, 'paired_vs_base': b_pub}
        slice_out[s_name] = {'n': int(len(sdf)), 'days': int(sdf['session_date'].nunique()), 'arms': arm_stats}
        boot_by_slice[s_name] = s_boot

    p_pass_summary = None
    p_pass_vs_base = None
    if include_p_pass and cohort_df['session_date'].nunique() >= 2:
        id_set = set(cohort_df['id'].astype(int).tolist())
        by_day_arm = {a: {} for a in arm_names}
        for d, _ in cohort_df.groupby('session_date', sort=True):
            recs = [r for r in arm_records if r['meta']['session_date'] == str(d) and r['meta']['id'] in id_set]
            recs.sort(key=lambda x: (x['meta']['t_dec'], x['meta']['id']))
            for a in arm_names:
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
        p_pass_summary, p_pass_vs_base = evaluate_p_pass_generic(by_day_arm, arm_names, base_arm=base_arm)

    placebo = run_direction_placebo_b1_b3(cohort_df, arm_records) if include_placebo else None
    conc = {
        arm: GEV.day_concentration(cohort_df, f'dollars_{arm}', a0_col=f'dollars_{base_arm}' if arm != base_arm else None, top_k=5)
        for arm in arm_names
    }

    return {
        'n': int(len(cohort_df)),
        'days': int(cohort_df['session_date'].nunique()),
        'slices': slice_out,
        'boot_by_slice': boot_by_slice,
        'eval_account_p_pass': p_pass_summary,
        'eval_account_delta_p_pass': p_pass_vs_base,
        'placebo_cv029': placebo,
        'day_concentration_top5': conc,
    }


def _strip_boot_dists(eval_dict):
    out = dict(eval_dict)
    out.pop('boot_by_slice', None)
    return out


def run_analysis(sim_path, fires_path, minutes_path, live_lag_path, out_json_path, out_md_path, require_look=True):
    """Run the full J21 Globex wider-targets + VACUUM_EXP_ exit-tuning analysis."""
    look_id = log_explore_look() if require_look else None
    print(f'EXPLORE look logged: id={look_id}', flush=True)

    loaded = LB.load_clean_sim_data(sim_path, fires_path=fires_path)
    sdf = loaded['simulable_df'].copy()
    GEV.assert_no_sealed(sdf['session_date'], label='fire_sim_outcomes')

    fdf = pd.read_parquet(
        fires_path,
        columns=['id', 'is_long', 'entry_zone_low', 'entry_zone_high', 'stop_level', 't1_level'],
    )
    sdf = sdf.merge(fdf, on='id', how='left', suffixes=('', '_f'))

    gbx = sdf[
        (sdf['kind'] == 'MARKET_MECHANICS')
        & (sdf['session'] == 'GLOBEX')
        & (sdf['session_date'].astype(str) >= DATE_START)
        & (sdf['session_date'].astype(str) <= DATE_END)
    ].copy()
    GEV.assert_no_sealed(gbx['session_date'], label='globex_mm_slice')

    gbx = gbx[
        (gbx['sim_exit_model'] == 'STOP_TARGET_EXPIRY')
        | (gbx['sim_exit_model'] == 'TIMED_VOLBAR_30')
        | (gbx['mm_family'] == 'POC_ROTATION_JOIN')
    ].copy()
    gbx = gbx.sort_values(['session_date', 'fired_at', 'id']).reset_index(drop=True)

    demoted_types = GEV.load_demoted_types()
    with open(live_lag_path) as f:
        live_lag = json.load(f)
    lag_cls = load_lag_classification(gbx['setup_type'].unique())

    mn = pd.read_parquet(minutes_path)
    mn = mn[(mn['date'].astype(str) >= POST_SEAL_MIN) & (mn['date'].astype(str) <= DATE_END)].copy()
    GEV.assert_no_sealed(mn['date'], label='NQ_minutes')
    ewma_ctx = GEV.build_globex_ewma_context(mn)
    level_ctx = build_causal_level_context(mn, min_db_date=POST_SEAL_MIN)

    p1_records = []
    p1_rows = []
    p2_records = []
    p2_rows = []
    poc_records = []
    poc_rows = []

    for sess_date, grp in gbx.groupby('session_date', sort=True):
        d = str(sess_date)
        s = store.load_session(d, 'NQ')
        if s is None or len(s) == 0:
            raise RuntimeError(f'Missing NQ ticks for session {d}')
        sec = s['sec'].values
        px = s['price'].values
        size = s['size'].values
        open_us = store.session_open_utc_us(d)
        sess_close_s = FS.session_close_sec(d)

        for r in grp.itertuples():
            info = lag_cls[str(r.setup_type)]
            delay_s, _ = fills.resolve_live_delay(info['family'], info['source'], live_lag)
            band = fills.live_band(delay_s)
            exit_model = str(r.sim_exit_model)
            is_demoted = str(r.setup_type) in demoted_types

            if exit_model == 'STOP_TARGET_EXPIRY':
                res = simulate_part1_fire(sec, px, r, open_us, sess_close_s, band, level_ctx, ewma_ctx=ewma_ctx)
                p1_records.append(res)
                m = res['meta']
                p1_rows.append({
                    'id': m['id'],
                    'session_date': m['session_date'],
                    'setup_type': m['setup_type'],
                    'mm_family': m['mm_family'],
                    'is_demoted': is_demoted,
                    'r_live_pts': m['r_live_pts'],
                    'b3_level_name': m['b3_level_name'],
                    'b3_used_level': m['b3_used_level'],
                    'dollars_B0': float(res['B0']['dollars']),
                    'dollars_B1': float(res['B1']['dollars']),
                    'dollars_B2': float(res['B2']['dollars']),
                    'dollars_B3': float(res['B3']['dollars']),
                    'diff_B1': float(res['B1']['dollars']) - float(res['B0']['dollars']),
                    'diff_B2': float(res['B2']['dollars']) - float(res['B0']['dollars']),
                    'diff_B3': float(res['B3']['dollars']) - float(res['B0']['dollars']),
                    'outcome_B0': res['B0']['outcome'],
                    'outcome_B1': res['B1']['outcome'],
                    'outcome_B2': res['B2']['outcome'],
                    'outcome_B3': res['B3']['outcome'],
                })
            elif exit_model == 'TIMED_VOLBAR_30':
                res = simulate_part2_fire(sec, px, size, r, open_us, sess_close_s, band, ewma_ctx=ewma_ctx)
                p2_records.append(res)
                m = res['meta']
                p2_rows.append({
                    'id': m['id'],
                    'session_date': m['session_date'],
                    'setup_type': m['setup_type'],
                    'mm_family': m['mm_family'],
                    'is_demoted': is_demoted,
                    'dollars_V0': float(res['V0']['dollars']),
                    'dollars_V1': float(res['V1']['dollars']),
                    'dollars_V2': float(res['V2']['dollars']),
                    'dollars_V3': float(res['V3']['dollars']),
                    'dollars_V4': float(res['V4']['dollars']),
                    'diff_V1': float(res['V1']['dollars']) - float(res['V0']['dollars']),
                    'diff_V2': float(res['V2']['dollars']) - float(res['V0']['dollars']),
                    'diff_V3': float(res['V3']['dollars']) - float(res['V0']['dollars']),
                    'diff_V4': float(res['V4']['dollars']) - float(res['V0']['dollars']),
                    'outcome_V0': res['V0']['outcome'],
                    'outcome_V1': res['V1']['outcome'],
                    'outcome_V2': res['V2']['outcome'],
                    'outcome_V3': res['V3']['outcome'],
                    'outcome_V4': res['V4']['outcome'],
                })
            elif str(r.mm_family) == 'POC_ROTATION_JOIN':
                t_dec = _ts_to_session_sec(r.fired_at, open_us)
                t_exp = _ts_to_session_sec(r.expires_at, open_us)
                t_close = min(t_exp, float(sess_close_s))
                side = 1 if int(r.is_long) == 1 else -1
                res_b0 = FS.simulate_timed_fire(
                    sec, px, t_dec, t_close, side,
                    float(r.entry_zone_low), float(r.entry_zone_high), float(r.stop_level),
                    band, rth=False, return_mtm=True,
                )
                poc_records.append({'meta': {'id': int(r.id), 'session_date': d, 't_dec': float(t_dec)}, 'B0': res_b0})
                poc_rows.append({
                    'id': int(r.id),
                    'session_date': d,
                    'setup_type': str(r.setup_type),
                    'is_demoted': is_demoted,
                    'dollars_B0': float(res_b0['dollars']),
                    'outcome_B0': res_b0['outcome'],
                })

    p1_df = pd.DataFrame(p1_rows)
    p2_df = pd.DataFrame(p2_rows)
    poc_df = pd.DataFrame(poc_rows)

    p1_headline_df = p1_df[~p1_df['is_demoted']].copy() if len(p1_df) else p1_df
    p1_demoted_df = p1_df[p1_df['is_demoted']].copy() if len(p1_df) else p1_df
    p2_headline_df = p2_df[~p2_df['is_demoted']].copy() if len(p2_df) else p2_df

    p1_head_eval = evaluate_arm_group(p1_headline_df, p1_records, PART1_ARMS, base_arm='B0', include_p_pass=True, include_placebo=True)
    p1_dem_eval = evaluate_arm_group(p1_demoted_df, p1_records, PART1_ARMS, base_arm='B0', include_p_pass=True, include_placebo=True)
    p1_all_eval = evaluate_arm_group(p1_df, p1_records, PART1_ARMS, base_arm='B0', include_p_pass=True, include_placebo=True)
    p2_head_eval = evaluate_arm_group(p2_headline_df, p2_records, PART2_ARMS, base_arm='V0', include_p_pass=True, include_placebo=False)

    poc_all_eval = evaluate_arm_group(poc_df, poc_records, ('B0',), base_arm='B0', include_p_pass=True, include_placebo=False)
    poc_act_eval = evaluate_arm_group(poc_df[~poc_df['is_demoted']], poc_records, ('B0',), base_arm='B0', include_p_pass=True, include_placebo=False)
    poc_dem_eval = evaluate_arm_group(poc_df[poc_df['is_demoted']], poc_records, ('B0',), base_arm='B0', include_p_pass=True, include_placebo=False)

    # Combined Holm across all 7 Headline non-baseline arms (B1, B2, B3, V1, V2, V3, V4; m=7)
    comb_pooled = {}
    comb_h1 = {}
    comb_h2 = {}
    for arm in ('B1', 'B2', 'B3'):
        comb_pooled[arm] = p1_head_eval['boot_by_slice']['pooled'][arm]
        comb_h1[arm] = p1_head_eval['boot_by_slice']['H1'][arm]
        comb_h2[arm] = p1_head_eval['boot_by_slice']['H2'][arm]
    for arm in ('V1', 'V2', 'V3', 'V4'):
        comb_pooled[arm] = p2_head_eval['boot_by_slice']['pooled'][arm]
        comb_h1[arm] = p2_head_eval['boot_by_slice']['H1'][arm]
        comb_h2[arm] = p2_head_eval['boot_by_slice']['H2'][arm]

    headline_holm_m7 = apply_holm_across_arms(comb_pooled, comb_h1, comb_h2, arm_order=ALL_TEST_ARMS)
    demoted_holm_m3 = apply_holm_across_arms(
        p1_dem_eval['boot_by_slice']['pooled'],
        p1_dem_eval['boot_by_slice']['H1'],
        p1_dem_eval['boot_by_slice']['H2'],
        arm_order=('B1', 'B2', 'B3'),
    ) if len(p1_demoted_df) > 0 else {}

    holding_up = [arm for arm in ALL_TEST_ARMS if headline_holm_m7[arm]['holds_up']]

    b3_diag = {
        'headline_used_causal_level': int(p1_headline_df['b3_used_level'].sum()) if len(p1_headline_df) else 0,
        'headline_total': int(len(p1_headline_df)),
        'headline_levels_chosen': p1_headline_df[p1_headline_df['b3_used_level']]['b3_level_name'].value_counts().to_dict() if len(p1_headline_df) else {},
        'demoted_used_causal_level': int(p1_demoted_df['b3_used_level'].sum()) if len(p1_demoted_df) else 0,
        'demoted_total': int(len(p1_demoted_df)),
    }

    payload = {
        'generatedAt': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
        'look': {'id': look_id, 'family': LOOK_FAMILY, 'kind': 'EXPLORE', 'tests': 7},
        'window': {'start': DATE_START, 'end': DATE_END, 'H1': [H1_START, H1_END], 'H2': [H2_START, H2_END]},
        'band': 'LIVE (fills.live_band + scratch/fire_sim/live_lag.json; 1 MNQ = $2/pt - $2 RT)',
        'population_counts': {
            'part1_headline_sim1_active_stop_target_expiry': int(len(p1_headline_df)),
            'part1_demoted_24_stop_target_expiry': int(len(p1_demoted_df)),
            'part1_all_stop_target_expiry': int(len(p1_df)),
            'part2_headline_vacuum_exp_timed_volbar_30': int(len(p2_headline_df)),
            'part2_demoted_vacuum_exp': int(p2_df['is_demoted'].sum()) if len(p2_df) else 0,
            'poc_rotation_join_total': int(len(poc_df)),
            'poc_rotation_join_active_short': int((~poc_df['is_demoted']).sum()) if len(poc_df) else 0,
            'poc_rotation_join_demoted_long': int(poc_df['is_demoted'].sum()) if len(poc_df) else 0,
            'part1_headline_by_setup': p1_headline_df['setup_type'].value_counts().to_dict() if len(p1_headline_df) else {},
            'part2_headline_by_setup': p2_headline_df['setup_type'].value_counts().to_dict() if len(p2_headline_df) else {},
            'b3_target_diagnostics': b3_diag,
            'blind_masked_globex_mm': int(len(loaded['blind_df'][loaded['blind_df']['session'] == 'GLOBEX'])) if len(loaded['blind_df']) else 0,
        },
        'holding_up_headline_arms': holding_up,
        'headline_holm_m7': headline_holm_m7,
        'cohorts': {
            'part1_headline_sim1_active': _strip_boot_dists(p1_head_eval),
            'part2_headline_vacuum_exp': _strip_boot_dists(p2_head_eval),
            'part1_demoted_24': {**_strip_boot_dists(p1_dem_eval), 'holm_m3': demoted_holm_m3},
            'part1_all_stop_target_expiry': _strip_boot_dists(p1_all_eval),
            'poc_rotation_join_approximate': {
                'note': 'APPROXIMATE in fire_sim (parity res agree 92.3%, pnl corr 0.464); TIMED_STOP_EXPIRY baseline B0 reference only.',
                'all': _strip_boot_dists(poc_all_eval),
                'active_short_only': _strip_boot_dists(poc_act_eval),
                'demoted_long_only': _strip_boot_dists(poc_dem_eval),
            },
        },
    }

    os.makedirs(os.path.dirname(os.path.abspath(out_json_path)), exist_ok=True)
    store.atomic_write(out_json_path, lambda t: json.dump(payload, open(t, 'w'), indent=2))
    md_text = format_markdown_report(payload)
    os.makedirs(os.path.dirname(os.path.abspath(out_md_path)), exist_ok=True)
    store.atomic_write(out_md_path, lambda t: open(t, 'w').write(md_text))
    return payload, md_text


def _fmt_group_table(cohort_res, arm_names, base_arm, label):
    lines = [f'### {label} (n={cohort_res["n"]}, days={cohort_res["days"]})', '']
    lines.append(f'| Slice | Arm | N (Days) | Mean $/fire | Paired Diff vs {base_arm} | 80% Day-Block CI | 95% Day-Block CI | >+$100 Share | Worst Day | P(pass) | P(breach) | Top-5 Share (Total / Delta) |')
    lines.append('|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|')
    for s_name in ('pooled', 'H1', 'H2'):
        sl = cohort_res['slices'].get(s_name)
        if not sl:
            continue
        for arm in arm_names:
            a = sl['arms'][arm]
            p = a['payoff']
            pv = a['paired_vs_base']
            ci80 = f"[{pv['ci80'][0]:+.2f}, {pv['ci80'][1]:+.2f}]" if (pv and pv['ci80']) else '-'
            ci95 = f"[{pv['ci95'][0]:+.2f}, {pv['ci95'][1]:+.2f}]" if (pv and pv['ci95']) else '-'
            diff_s = f"{pv['mean_diff']:+.2f}" if (pv and pv['mean_diff'] is not None) else ('0.00 (base)' if arm == base_arm else '-')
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
            if s_name == 'pooled' and cohort_res.get('day_concentration_top5') and cohort_res['day_concentration_top5'].get(arm):
                dc = cohort_res['day_concentration_top5'][arm]
                t5_tot = f"{dc['top_k_share_total']*100:.1f}%" if dc.get('top_k_share_total') is not None else 'n/a (<=$0)'
                t5_dlt = f"{dc['top_k_share_delta']*100:.1f}%" if dc.get('top_k_share_delta') is not None else ('-' if arm == base_arm else 'n/a (<=0)')
                t5_s = f"{t5_tot} / {t5_dlt}"
            else:
                t5_s = '-'
            lines.append(f"| {s_name} | {arm} | {p['n']} ({p['days']}d) | {mean_s} | {diff_s} | {ci80} | {ci95} | {sh_s} | {wd_s} | {pp_s} | {pb_s} | {t5_s} |")
    lines.append('')
    return '\n'.join(lines)


def format_markdown_report(payload):
    c = payload['cohorts']
    lines = [
        '# Globex Wider Targets & VACUUM_EXP_ Exit Tuning Report (J21)',
        '',
        f"- **Look ID:** `{payload['look']['id']}` (`{payload['look']['family']}`, `EXPLORE`, `tests=7`)",
        f"- **Window:** `{payload['window']['start']}..{payload['window']['end']}` (`H1={payload['window']['H1']}`, `H2={payload['window']['H2']}`; sealed `2025-05-17..2026-06-14` unread)",
        f"- **Band:** `{payload['band']}`",
        f"- **Headline holding-up arms:** `{payload['holding_up_headline_arms'] or ['NONE']}`",
        '',
        _fmt_group_table(c['part1_headline_sim1_active'], PART1_ARMS, 'B0', 'Part 1 Headline: Sim1-Active Globex STOP_TARGET_EXPIRY'),
        _fmt_group_table(c['part2_headline_vacuum_exp'], PART2_ARMS, 'V0', 'Part 2 Headline: Globex VACUUM_EXP_ (TIMED_VOLBAR_30)'),
        '### Combined Headline Holm Verdicts (m=7, requires H1 > 0 & H2 > 0 & Holm 95% CI LB > 0)',
        '',
        '| Arm | H1 Diff | H2 Diff | Raw p (1s) | Holm p (1s) | Holm 95% LB | Holds Up? |',
        '|---|---:|---:|---:|---:|---:|---|',
    ]
    for arm in ALL_TEST_ARMS:
        v = payload['headline_holm_m7'][arm]
        h1s = f"{v['h1_mean_diff']:+.2f}" if v['h1_mean_diff'] is not None else 'N/A (n=0)'
        h2s = f"{v['h2_mean_diff']:+.2f}" if v['h2_mean_diff'] is not None else 'N/A (n=0)'
        lbs = f"{v['holm_95_ci_lower']:+.2f}" if v['holm_95_ci_lower'] is not None else '-'
        lines.append(f"| {arm} | {h1s} | {h2s} | {v['p_one_sided_raw']} | {v['p_one_sided_holm']} | {lbs} | {'YES' if v['holds_up'] else 'NO'} |")

    lines.append('')
    pl = c['part1_headline_sim1_active'].get('placebo_cv029') or {}
    if pl:
        lines.extend([
            '### Part 1 Headline Randomised-Direction Placebo (cv-029, B1-B3)',
            '',
            '| Arm | Obs Mean | Placebo Abs Mean +/- SD | Beats Abs +2SD? | Obs Diff vs B0 | Placebo Diff Mean +/- SD | Beats Diff +2SD? |',
            '|---|---:|---:|---|---:|---:|---|',
        ])
        for arm in ('B1', 'B2', 'B3'):
            x = pl[arm]
            lines.append(
                f"| {arm} | {x['obs_mean']:+.2f} | {x['placebo_abs_mean']:+.2f} +/- {x['placebo_abs_sd']:.2f} | "
                f"{'YES' if x['beats_abs_placebo_2sd'] else 'NO'} (p={x['empirical_p_abs']}) | "
                f"{x['obs_delta_vs_b0']:+.2f} | {x['placebo_delta_mean']:+.2f} +/- {x['placebo_delta_sd']:.2f} | "
                f"{'YES' if x['beats_delta_placebo_2sd'] else 'NO'} (p={x['empirical_p_delta']}) |"
            )
        lines.append('')

    lines.append(_fmt_group_table(c['part1_demoted_24'], PART1_ARMS, 'B0', 'Demoted Tonight (24 Types) Globex STOP_TARGET_EXPIRY'))
    lines.append(_fmt_group_table(c['poc_rotation_join_approximate']['all'], ('B0',), 'B0', 'POC_ROTATION_JOIN (APPROXIMATE, TIMED_STOP_EXPIRY Baseline)'))
    return '\n'.join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sim', default=os.path.join(DATA_ROOT, 'scratch', 'fire_sim', 'fire_sim_outcomes.parquet'))
    ap.add_argument('--fires', default=os.path.join(DATA_ROOT, 'scratch', 'fire_sim', 'fires.parquet'))
    ap.add_argument('--minutes', default=os.path.join(DATA_ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'))
    ap.add_argument('--live-lag', default=os.path.join(DATA_ROOT, 'scratch', 'fire_sim', 'live_lag.json'))
    ap.add_argument('--out-json', default=os.path.join(ROOT, 'scratch', 'fire_sim', 'globex_targets_vacuum.json'))
    ap.add_argument('--out-md', default=os.path.join(ROOT, 'scratch', 'fire_sim', 'globex_targets_vacuum.md'))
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
