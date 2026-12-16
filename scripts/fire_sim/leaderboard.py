"""Hierarchical empirical-Bayes shrinkage leaderboard for fire_sim_outcomes.parquet.
Hierarchies per kind:
  - MARKET_MECHANICS: kind -> setup_family (matched MARKET_MECHANICS_PREFIXES without trailing '_',
                      or 'SWEEP_REVERSAL_OVERNIGHT' for '_SWEEP_REVERSAL_' types) -> setup_type.
  - LEVEL / STRUCTURE / OTHER / ALL / RTH / GLOBEX: bet_class -> base_level -> setup_type.
Between-group variance tau^2 is estimated by DerSimonian-Laird method of moments, floored at 0.
Posterior variance at every child node propagates the parent's posterior variance via the
Law of Total Variance so tau^2 = 0 never collapses CIs to zero width.

Filters: is_cluster_primary == True, pass_real == True, create_lag_min <= 5 (or null),
         valid_geometry == True, sim_exit_model IN SIMULABLE_MODELS.
Non-simulable types (TIMEOUT_DESIGNED / PLACEHOLDER_TARGET) are excluded from every statistic
and listed separately by count per type.
Blind masking: ALL 12 SIM_FORWARD_TEST streams are always listed (counts only); rows on/after
addedDate have their P&L masked.

Gap sign convention: live_gap is defined as (broker_dollars - sim_dollars_R), so
  reality ~ simulated + gap
and therefore:
  friction_adj_mean = shrunk_mean + median_gap (pooled by session/entry_kind).
The adjusted figure is optional telemetry only and never replaces simulated shrunk_mean.

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/leaderboard.py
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

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
ROOT = REPO_ROOT
MSM_DIR = os.path.join(REPO_ROOT, 'scripts', 'msm')
if MSM_DIR not in sys.path:
    sys.path.insert(0, MSM_DIR)

import store

Z_80 = 1.2815515655446004
SIMULABLE_MODELS = {'STOP_TARGET_EXPIRY', 'TIMED_STOP_EXPIRY', 'TIMED_STOP_120M', 'TIMED_VOLBAR_30', 'TELL_DETECTOR_EXIT'}   # TELL_DETECTOR_EXIT: 2026-11-26 sim-fidelity fix

APPROXIMATE_FAMILIES = {
    'POC_ROTATION_JOIN': {
        'parity_res_agree': 0.923,
        'parity_pnl_corr': 0.464,
        'reason': 'Approximate (res agree 92.3%, corr 0.464): unmodeled 2026-10-11..21 100pt breakeven-hold regime, limit misses & rotation flips.',
    },
}


def load_setup_classification(setup_types):
    """Classify setup_type strings using MARKET_MECHANICS_PREFIXES and setupKind() from server/config/setupTypes.js."""
    uniq = sorted({str(s) for s in setup_types if pd.notna(s)})
    if not uniq:
        return {}
    js = (
        "import { mmFamily, setupKind } from './server/config/setupTypes.js';"
        "const ts = JSON.parse(process.argv[1]);"
        "console.log(JSON.stringify(Object.fromEntries(ts.map(t => [t, { kind: setupKind(t), mm_family: mmFamily(t) }]))));"
    )
    r = subprocess.run(['node', '--input-type=module', '-e', js, json.dumps(uniq)], capture_output=True, text=True, cwd=REPO_ROOT)
    if r.returncode != 0:
        raise RuntimeError(f'Failed to load setupKind: {r.stderr or r.stdout}')
    return json.loads(r.stdout.strip().splitlines()[-1])


def load_setup_kinds(setup_types):
    """Return {setup_type: kind} using server/config/setupTypes.js."""
    return {k: v['kind'] for k, v in load_setup_classification(setup_types).items()}


def per_trade_sd(df_group, col='dollars_R'):
    """Per-trade sample SD (ddof=1) of REALISTIC $, weighted equally per fire like raw_mean."""
    if len(df_group) < 2:
        return None
    y = df_group[col].astype(float).values
    return float(np.std(y, ddof=1))


def day_clustered_stats(df_group, col='dollars_R', pooled_sd=None, filled_col='filled_R'):
    """Return (n, n_filled, days, raw_mean, day_se) for a group of fires.
    For small-day groups (days < 10), floors SE at pooled_sd / sqrt(n) so an accidental
    near-zero sample variance on n=2..5 fires never mimics high precision."""
    n = len(df_group)
    if n == 0:
        return 0, 0, 0, None, None
    n_filled = int(df_group[filled_col].fillna(False).astype(bool).sum()) if filled_col in df_group.columns else n
    y = df_group[col].astype(float).values
    raw_mean = float(np.mean(y))
    day_sums = df_group.assign(_dev=y - raw_mean).groupby('session_date')['_dev'].sum()
    g = len(day_sums)
    se = None
    if g >= 2:
        var = (g / (g - 1.0)) * float(np.sum(day_sums.values ** 2)) / (n ** 2)
        se = math.sqrt(max(0.0, var))
    if g < 10 and pooled_sd is not None and pooled_sd > 0:
        floor_se = pooled_sd / math.sqrt(n)
        se = floor_se if se is None else max(se, floor_se)
    return n, n_filled, g, raw_mean, se if (se is not None and se > 0) else None


def _mom_tau2(estimates, ses, parent_means, df_adj=1):
    """DerSimonian-Laird method-of-moments between-group variance tau^2, floored at 0."""
    valid = [(mu, se, pmu) for mu, se, pmu in zip(estimates, ses, parent_means)
             if mu is not None and se is not None and se > 0 and pmu is not None]
    if len(valid) <= df_adj:
        return 0.0
    w = np.array([1.0 / (se ** 2) for _, se, _ in valid], dtype=float)
    diff = np.array([mu - pmu for mu, _, pmu in valid], dtype=float)
    q = float(np.sum(w * (diff ** 2)))
    c = float(np.sum(w))
    if c <= 0:
        return 0.0
    return max(0.0, (q - (len(valid) - df_adj)) / c)


def _eb_shrink(raw_mean, se, parent_mean, tau2, parent_var=0.0):
    """Normal-normal hierarchical empirical-Bayes posterior mean and variance.

    Model:
      theta_child | theta_parent ~ N(theta_parent, tau2)
      y_bar | theta_child        ~ N(theta_child, se^2)
      theta_parent | data        ~ N(parent_mean, parent_var)

    Shrinkage weight toward parent:
      B = se^2 / (se^2 + tau2)   (B = 1 when tau2 <= 0 or se is missing/non-positive)

    Posterior mean (marginalizing over theta_parent):
      post_mean = B * parent_mean + (1 - B) * raw_mean

    Posterior variance (Law of Total Variance):
      post_var = E[Var(theta_child | theta_parent, data)] + Var(E[theta_child | theta_parent, data])
               = (se^2 * tau2) / (se^2 + tau2) + (B^2) * parent_var

    Boundary behavior:
      - When tau2 = 0: B = 1, post_mean = parent_mean, post_var = parent_var
        (setup inherits its parent's mean AND parent's uncertainty; never 0 unless parent_var = 0).
      - When tau2 -> inf (or se -> 0): B -> 0, post_mean -> raw_mean, post_var -> se^2.
      - When raw_mean or se is missing: B = 1, post_mean = parent_mean, post_var = tau2 + parent_var.
    """
    pvar = float(parent_var) if (parent_var is not None and math.isfinite(parent_var) and parent_var > 0) else 0.0
    if raw_mean is None or se is None or not math.isfinite(se) or se <= 0:
        return parent_mean, float(max(0.0, tau2)) + pvar, 1.0
    s2 = se ** 2
    if tau2 <= 0:
        return parent_mean, pvar, 1.0
    b = s2 / (s2 + tau2)
    post_mean = b * parent_mean + (1.0 - b) * raw_mean
    post_var = (s2 * tau2) / (s2 + tau2) + (b ** 2) * pvar
    return post_mean, post_var, b


def _entry_kind_label(ek):
    if ek == 'INSIDE':
        return 'market-like'
    if ek == 'OUTSIDE':
        return 'limit-like'
    return 'null'


def _pooled_gap_for_group(df_group, live_gap):
    """Weighted pooled live MEDIAN gap (broker - sim, so reality ~ sim + gap) matching the
    group's (session, entry_kind) mix. Uses median_gap per cell (falls back to session median_gap,
    then overall median_gap) because mean_gap is dominated by unmodeled exits/outliers."""
    if not live_gap or len(df_group) == 0:
        return None
    by_sek = live_gap.get('by_session_entry_kind', {})
    by_ses = live_gap.get('by_session', {})
    overall = live_gap.get('overall', {}).get('median_gap')
    total_w = 0
    total_g = 0.0
    for (ses, ek), cnt in df_group.groupby(['session', 'entry_kind']).size().items():
        ek_lab = _entry_kind_label(ek)
        g = (by_sek.get(f'{ses}|{ek_lab}') or {}).get('median_gap')
        if g is None:
            g = (by_ses.get(ses) or {}).get('median_gap')
        if g is None:
            g = overall
        if g is not None:
            total_w += int(cnt)
            total_g += int(cnt) * float(g)
    return round(total_g / total_w, 2) if total_w > 0 else None


def day_block_ci(df_group, col='dollars_R', reps=2000, seed=20261118):
    """95% day-block bootstrap CI for raw group mean (clustered by session_date)."""
    if len(df_group) == 0:
        return None
    day_arrays = [g[col].astype(float).values for _, g in df_group.groupby('session_date', sort=True)]
    g_days = len(day_arrays)
    if g_days < 2:
        return None
    rng = np.random.default_rng(seed)
    sums = np.array([float(a.sum()) for a in day_arrays], dtype=float)
    cnts = np.array([len(a) for a in day_arrays], dtype=float)
    idx = rng.integers(0, g_days, size=(reps, g_days))
    boot_means = sums[idx].sum(axis=1) / cnts[idx].sum(axis=1)
    lo, hi = np.quantile(boot_means, [0.025, 0.975])
    return [round(float(lo), 2), round(float(hi), 2)]


def _grand_mean_and_tau2(fam_rows, df_dollars, pooled_sd):
    """Compute DerSimonian-Laird tau^2 and random-effects grand mean (mu0, v0)."""
    valid_fams = [r for r in fam_rows if r['day_se'] is not None and r['day_se'] > 0]
    if len(valid_fams) > 1:
        w_fe = np.array([1.0 / (r['day_se'] ** 2) for r in valid_fams], dtype=float)
        y_f = np.array([r['raw_mean'] for r in valid_fams], dtype=float)
        mu_fe = float(np.sum(w_fe * y_f) / np.sum(w_fe))
        q = float(np.sum(w_fe * ((y_f - mu_fe) ** 2)))
        c = float(np.sum(w_fe) - np.sum(w_fe ** 2) / np.sum(w_fe))
        tau2_fam = max(0.0, (q - (len(valid_fams) - 1)) / c) if c > 0 else 0.0
        w_re = np.array([1.0 / (r['day_se'] ** 2 + tau2_fam) for r in valid_fams], dtype=float)
        mu0 = float(np.sum(w_re * y_f) / np.sum(w_re))
        v0 = float(1.0 / np.sum(w_re))
    elif len(valid_fams) == 1:
        tau2_fam = 0.0
        mu0 = float(valid_fams[0]['raw_mean'])
        v0 = float(valid_fams[0]['day_se'] ** 2)
    else:
        tau2_fam = 0.0
        mu0 = float(df_dollars.mean())
        v0 = float((pooled_sd ** 2) / len(df_dollars)) if (pooled_sd is not None and pooled_sd > 0 and len(df_dollars) > 0) else 0.0
    return mu0, v0, tau2_fam


def _apply_node_eb(row, parent_mean, parent_var, tau2):
    """Shrink one node toward (parent_mean, parent_var) and format CI80 + SE + trade_sd fields; return (sm, pv)."""
    sm, pv, b = _eb_shrink(row['raw_mean'], row['day_se'], parent_mean, tau2, parent_var=parent_var)
    se_post = math.sqrt(max(0.0, pv))
    row['shrunk_mean'] = round(sm, 2)
    row['post_se'] = round(se_post, 2)
    row['ci80'] = [round(sm - Z_80 * se_post, 2), round(sm + Z_80 * se_post, 2)]
    row['shrinkage_b'] = round(b, 3)
    row['raw_mean'] = round(row['raw_mean'], 2) if row['raw_mean'] is not None else None
    row['day_se'] = round(row['day_se'], 2) if row['day_se'] is not None else None
    tsd = row.get('trade_sd')
    row['trade_sd'] = round(float(tsd), 2) if (tsd is not None and math.isfinite(tsd)) else None
    return sm, pv


def _tag_approximate_family(row, fam_name):
    info = APPROXIMATE_FAMILIES.get(fam_name)
    if info:
        row['approximate'] = True
        row['approximate_reason'] = info['reason']
        row['parity'] = {'res_agree': info['parity_res_agree'], 'pnl_corr': info['parity_pnl_corr']}


def _finalize_setup_rows(setup_rows, tau2_setup):
    for r in setup_rows:
        _apply_node_eb(r, r['parent_mean'], r['parent_var'], tau2_setup)
        r['parent_mean'] = round(r['parent_mean'], 2)
        r.pop('parent_var', None)
        # reality ~ sim + gap (live_gap is broker - sim); optional reference only, never replaces shrunk_mean
        r['friction_adj_mean'] = round(r['shrunk_mean'] + r['pooled_gap'], 2) if r['pooled_gap'] is not None else None
    setup_rows.sort(key=lambda x: (-x['shrunk_mean'], -x['n'], x['setup_type']))


def _family_note(tau2_fam_r, hierarchy_label):
    if tau2_fam_r == 0.0:
        return f'Families are statistically indistinguishable (tau2 = 0) under {hierarchy_label}; nodes inherit parent SE.'
    return f'Between-family tau2 = {tau2_fam_r} > 0 ({hierarchy_label}); families shrink partially toward the grand mean.'


def compute_market_mechanics_eb(df, live_gap=None, col='dollars_R', filled_col='filled_R'):
    """Fit 2-level hierarchical EB shrinkage for MARKET_MECHANICS:
      kind ('MARKET_MECHANICS') -> setup_family -> setup_type (direction variant).

    Parent posterior variance is propagated through _eb_shrink so tau2 = 0 preserves
    the parent's posterior SE and never collapses CI80 width to zero.
    """
    if len(df) == 0:
        return {
            'hierarchy': 'kind -> setup_family -> setup_type',
            'n_fires': 0, 'n_setups': 0, 'grand_mean': None, 'grand_se': None,
            'tau2': {'family': 0.0, 'setup': 0.0},
            'family_shrinkage_note': 'No simulable MARKET_MECHANICS fires in slice.',
            'families': [], 'levels': [], 'setups': [],
        }

    work = df.copy()
    if 'mm_family' not in work.columns or work['mm_family'].isna().any():
        cls = load_setup_classification(work['setup_type'].unique())
        work['mm_family'] = work['setup_type'].astype(str).map(
            lambda s: (cls.get(s) or {}).get('mm_family') or s
        )

    pooled_sd = float(work[col].astype(float).std(ddof=1)) if len(work) > 1 else None

    # Level 1: setup_family
    fam_rows = []
    for fam, g in work.groupby('mm_family', sort=True):
        n, nf, days, rmean, se = day_clustered_stats(g, col=col, pooled_sd=pooled_sd, filled_col=filled_col)
        raw_ci = day_block_ci(g, col=col)
        row = dict(
            family=fam, setup_family=fam, n=n, n_filled=nf, days=days,
            raw_mean=rmean, raw_day_block_ci=raw_ci, day_se=se,
            trade_sd=per_trade_sd(g, col=col),
        )
        _tag_approximate_family(row, fam)
        fam_rows.append(row)

    mu0, v0, tau2_fam = _grand_mean_and_tau2(fam_rows, work[col].astype(float), pooled_sd)

    fam_post_map = {}
    for r in fam_rows:
        sm, pv = _apply_node_eb(r, mu0, v0, tau2_fam)
        fam_post_map[r['family']] = (sm, pv)

    # Level 2 (leaf): (setup_family, setup_type)
    setup_rows = []
    for (fam, st), g in work.groupby(['mm_family', 'setup_type'], sort=True):
        n, nf, days, rmean, se = day_clustered_stats(g, col=col, pooled_sd=pooled_sd, filled_col=filled_col)
        gap_adj = _pooled_gap_for_group(g, live_gap)
        pmean, pvar = fam_post_map[fam]
        row = dict(
            family=fam, setup_family=fam, bet_class=str(g['bet_class'].iloc[0]) if 'bet_class' in g.columns else fam,
            setup_type=st, kind='MARKET_MECHANICS',
            n=n, n_filled=nf, fill_rate=round(nf / n, 3) if n else 0.0, days=days,
            raw_mean=rmean, day_se=se, trade_sd=per_trade_sd(g, col=col),
            parent_mean=pmean, parent_var=pvar,
            pooled_gap=gap_adj,
        )
        _tag_approximate_family(row, fam)
        setup_rows.append(row)

    tau2_setup = _mom_tau2(
        [r['raw_mean'] for r in setup_rows],
        [r['day_se'] for r in setup_rows],
        [r['parent_mean'] for r in setup_rows],
        df_adj=len(fam_rows),
    )

    _finalize_setup_rows(setup_rows, tau2_setup)
    tau2_fam_r = round(tau2_fam, 2)

    return {
        'hierarchy': 'kind -> setup_family -> setup_type',
        'n_fires': int(len(work)),
        'n_setups': int(len(setup_rows)),
        'grand_mean': round(mu0, 2),
        'grand_se': round(math.sqrt(max(0.0, v0)), 2),
        'tau2': {
            'family': tau2_fam_r,
            'setup': round(tau2_setup, 2),
        },
        'family_shrinkage_note': _family_note(tau2_fam_r, 'kind -> setup_family -> setup_type'),
        'families': sorted(fam_rows, key=lambda x: (-x['shrunk_mean'], -x['n'])),
        'levels': [],
        'setups': setup_rows,
    }


def compute_hierarchical_eb(df, live_gap=None, col='dollars_R', filled_col='filled_R'):
    """Fit 3-level hierarchical EB shrinkage: bet_class -> base_level -> setup_type.

    Parent posterior variance is propagated through _eb_shrink at every level so
    tau^2 = 0 never collapses child CI80 width to zero.

    Gap sign convention: live_gap is (broker - sim), so reality ~ sim + gap, and
    friction_adj_mean = shrunk_mean + pooled_gap (median gap for matching session/entry_kind).
    """
    if len(df) == 0:
        return {
            'hierarchy': 'bet_class -> base_level -> setup_type',
            'n_fires': 0, 'n_setups': 0, 'grand_mean': None, 'grand_se': None,
            'tau2': {'family': 0.0, 'level': 0.0, 'setup': 0.0},
            'family_shrinkage_note': 'No simulable fires in slice.',
            'families': [], 'levels': [], 'setups': [],
        }

    pooled_sd = float(df[col].astype(float).std(ddof=1)) if len(df) > 1 else None

    # Level 1: family (bet_class)
    fam_rows = []
    for fam, g in df.groupby('bet_class', sort=True):
        n, nf, days, rmean, se = day_clustered_stats(g, col=col, pooled_sd=pooled_sd, filled_col=filled_col)
        raw_ci = day_block_ci(g, col=col)
        fam_rows.append(dict(
            family=fam, bet_class=fam, n=n, n_filled=nf, days=days,
            raw_mean=rmean, raw_day_block_ci=raw_ci, day_se=se,
            trade_sd=per_trade_sd(g, col=col),
        ))

    mu0, v0, tau2_fam = _grand_mean_and_tau2(fam_rows, df[col].astype(float), pooled_sd)

    fam_post_map = {}
    for r in fam_rows:
        sm, pv = _apply_node_eb(r, mu0, v0, tau2_fam)
        fam_post_map[r['bet_class']] = (sm, pv)

    # Level 2: (bet_class, base_level)
    lvl_rows = []
    for (fam, lvl), g in df.groupby(['bet_class', 'base_level'], sort=True):
        n, nf, days, rmean, se = day_clustered_stats(g, col=col, pooled_sd=pooled_sd, filled_col=filled_col)
        pmean, pvar = fam_post_map[fam]
        lvl_rows.append(dict(
            family=fam, bet_class=fam, base_level=lvl, n=n, n_filled=nf, days=days,
            raw_mean=rmean, day_se=se, trade_sd=per_trade_sd(g, col=col),
            parent_mean=pmean, parent_var=pvar,
        ))

    tau2_lvl = _mom_tau2(
        [r['raw_mean'] for r in lvl_rows],
        [r['day_se'] for r in lvl_rows],
        [r['parent_mean'] for r in lvl_rows],
        df_adj=len(fam_rows),
    )

    lvl_post_map = {}
    for r in lvl_rows:
        sm, pv = _apply_node_eb(r, r['parent_mean'], r['parent_var'], tau2_lvl)
        r['parent_mean'] = round(r['parent_mean'], 2)
        r.pop('parent_var', None)
        lvl_post_map[(r['bet_class'], r['base_level'])] = (sm, pv)

    # Level 3: (bet_class, base_level, setup_type)
    setup_rows = []
    for (fam, lvl, st), g in df.groupby(['bet_class', 'base_level', 'setup_type'], sort=True):
        n, nf, days, rmean, se = day_clustered_stats(g, col=col, pooled_sd=pooled_sd, filled_col=filled_col)
        gap_adj = _pooled_gap_for_group(g, live_gap)
        kind_val = str(g['kind'].iloc[0]) if 'kind' in g.columns else None
        pmean, pvar = lvl_post_map[(fam, lvl)]
        row = dict(
            family=fam, bet_class=fam, base_level=lvl, setup_type=st, kind=kind_val,
            n=n, n_filled=nf, fill_rate=round(nf / n, 3) if n else 0.0, days=days,
            raw_mean=rmean, day_se=se, trade_sd=per_trade_sd(g, col=col),
            parent_mean=pmean, parent_var=pvar,
            pooled_gap=gap_adj,
        )
        if 'mm_family' in g.columns and pd.notna(g['mm_family'].iloc[0]):
            _tag_approximate_family(row, str(g['mm_family'].iloc[0]))
        setup_rows.append(row)

    tau2_setup = _mom_tau2(
        [r['raw_mean'] for r in setup_rows],
        [r['day_se'] for r in setup_rows],
        [r['parent_mean'] for r in setup_rows],
        df_adj=len(lvl_rows),
    )

    _finalize_setup_rows(setup_rows, tau2_setup)
    tau2_fam_r = round(tau2_fam, 2)

    return {
        'hierarchy': 'bet_class -> base_level -> setup_type',
        'n_fires': int(len(df)),
        'n_setups': int(len(setup_rows)),
        'grand_mean': round(mu0, 2),
        'grand_se': round(math.sqrt(max(0.0, v0)), 2),
        'tau2': {
            'family': tau2_fam_r,
            'level': round(tau2_lvl, 2),
            'setup': round(tau2_setup, 2),
        },
        'family_shrinkage_note': _family_note(tau2_fam_r, 'bet_class -> base_level -> setup_type'),
        'families': sorted(fam_rows, key=lambda x: (-x['shrunk_mean'], -x['n'])),
        'levels': sorted(lvl_rows, key=lambda x: (-x['shrunk_mean'], -x['n'])),
        'setups': setup_rows,
    }


_SIM_FORWARD_CACHE = None


def load_sim_forward_test():
    """Load the canonical 12-entry SIM_FORWARD_TEST map from server/services/setupEligibility.js."""
    global _SIM_FORWARD_CACHE
    if _SIM_FORWARD_CACHE is not None:
        return _SIM_FORWARD_CACHE
    cmd = [
        'node', '--input-type=module', '-e',
        "import { SIM_FORWARD_TEST } from './server/services/setupEligibility.js'; console.log(JSON.stringify([...SIM_FORWARD_TEST.entries()]));",
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT)
    if r.returncode != 0:
        raise RuntimeError(f'Failed to load SIM_FORWARD_TEST: {r.stderr or r.stdout}')
    _SIM_FORWARD_CACHE = json.loads(r.stdout.strip().splitlines()[-1])
    return _SIM_FORWARD_CACHE


def _normalize_cutoff_date(cutoff_date):
    if cutoff_date is None:
        return None
    s = cutoff_date.isoformat()[:10] if hasattr(cutoff_date, 'isoformat') else str(cutoff_date)[:10]
    datetime.date.fromisoformat(s)
    return s


CV051_FLOOD = ('2026-07-09', '2026-09-16', 16 * 60, 18 * 60)   # CLAUDE.md cv-051: post-close flood rows, excluded from every analysis


def is_cv051_flood(df):
    """True for rows fired 16:00-18:00 ET (naive ET fired_at) on 2026-07-09..2026-09-16 (cv-051)."""
    fa = df['fired_at'].astype(str)
    d = fa.str.slice(0, 10)
    hm = pd.to_numeric(fa.str.slice(11, 13), errors='coerce') * 60 + pd.to_numeric(fa.str.slice(14, 16), errors='coerce')
    lo_d, hi_d, lo_m, hi_m = CV051_FLOOD
    return (d >= lo_d) & (d <= hi_d) & (hm >= lo_m) & (hm < hi_m)


def load_clean_sim_data(sim_path, fires_path=None, cutoff_date=None):
    """Load fire_sim_outcomes + sim_exit_model, classify kinds/families, and apply
    leaderboard filters + blind SIM_FORWARD_TEST masking.
    When cutoff_date is given (A1.4), strictly keeps fires with session_date < cutoff_date.
    """
    df = pd.read_parquet(sim_path)
    cutoff_str = _normalize_cutoff_date(cutoff_date)
    if cutoff_str is not None:
        df = df[df['session_date'].astype(str) < cutoff_str].copy()
    if 'sim_exit_model' not in df.columns:
        cand_fires = fires_path or os.path.join(os.path.dirname(os.path.abspath(sim_path)), 'fires.parquet')
        if os.path.exists(cand_fires):
            fdf = pd.read_parquet(cand_fires, columns=['id', 'sim_exit_model'])
            exit_map = dict(zip(fdf['id'].astype(int), fdf['sim_exit_model'].fillna('STOP_TARGET_EXPIRY').astype(str)))
            df['sim_exit_model'] = df['id'].astype(int).map(exit_map).fillna('STOP_TARGET_EXPIRY')
        else:
            df['sim_exit_model'] = 'STOP_TARGET_EXPIRY'
    else:
        df['sim_exit_model'] = df['sim_exit_model'].fillna('STOP_TARGET_EXPIRY').astype(str)

    cls_map = load_setup_classification(df['setup_type'].unique())
    df['kind'] = df['setup_type'].astype(str).map(lambda s: (cls_map.get(s) or {}).get('kind', 'OTHER'))
    df['mm_family'] = df['setup_type'].astype(str).map(lambda s: (cls_map.get(s) or {}).get('mm_family'))

    # Clean filter: cluster primary, REAL_TRADE_FILTER ok, created <= 5 min after fired_at, valid geometry,
    # and NOT a cv-051 post-close flood row (2026-07-09..2026-09-16, fired 16:00-18:00 ET; ~1,184 rows; added 2026-11-22).
    lag_ok = df['create_lag_min'].isna() | (df['create_lag_min'] <= 5.0)
    clean = df[
        (df['is_cluster_primary'] == True)
        & (df['pass_real'] == True)
        & lag_ok
        & (df['valid_geometry'] == True)
        & ~is_cv051_flood(df)
    ].copy()

    # Blind mask: any SIM_FORWARD_TEST row with trade_date >= addedDate is SEALED (counts only, zero P&L)
    # Also blind-mask ODTE_ORB_* (prereg docs/ODTE_ORB_SIM1_FORWARD_PREREG_20261125.md) until read at 30 trade days or 2027-01-04.
    registry = dict(load_sim_forward_test())
    reg_added = {st: meta.get('addedDate') for st, meta in registry.items() if meta.get('addedDate')}
    reg_date_series = clean['setup_type'].astype(str).map(reg_added)
    is_odte_orb_blind = clean['setup_type'].astype(str).str.startswith('ODTE_ORB_') & (clean['trade_date'].astype(str) >= '2026-11-25')
    # STRONG_OPEN_* (2026-12-05, register row 304): the 09:59 opening rule on Sim1; blind until the paper log's pre-registered reads (register row 297). Folded into the same mask.
    is_odte_orb_blind = is_odte_orb_blind | (clean['setup_type'].astype(str).str.startswith('STRONG_OPEN_') & (clean['trade_date'].astype(str) >= '2026-12-05'))
    # VOL_CONTROL_CLOSE_* (2026-12-08, register row 400): the 15:50 vol-control close rule on Sim1; blind until vol_control_forward.py's read at 60 NQ trades.
    is_odte_orb_blind = is_odte_orb_blind | (clean['setup_type'].astype(str).str.startswith('VOL_CONTROL_CLOSE_') & (clean['trade_date'].astype(str) >= '2026-12-09'))
    # BREAK_RUN_* (2026-12-05, register row 328): the cash-hours break trade on Sim1; blind until its paper log's pre-registered read. Folded into the same mask.
    is_odte_orb_blind = is_odte_orb_blind | (clean['setup_type'].astype(str).str.startswith('BREAK_RUN_') & (clean['trade_date'].astype(str) >= '2026-12-05'))
    # GRIND_UP_* (2026-12-06, register row 336): a Sim1 TRIAL since 2026-12-06; blind from its first logged day (2026-11-30) until its registered forward reads
    # (docs/GRIND_UP_FORWARD_PREREG_20261130.md: counts only). Folded into the same mask.
    is_odte_orb_blind = is_odte_orb_blind | (clean['setup_type'].astype(str).str.startswith('GRIND_UP_') & (clean['trade_date'].astype(str) >= '2026-11-30'))
    # NOISE_BAND_* (2026-12-13, registers rows 500 / 505): the noise-band trend rule on Sim1; blind until its paper log's read (row 501). Belt and braces: its placeholder target already drops it from every simulated statistic.
    is_odte_orb_blind = is_odte_orb_blind | (clean['setup_type'].astype(str).str.startswith('NOISE_BAND_') & (clean['trade_date'].astype(str) >= '2026-12-14'))
    # GAP_REVERSAL_* (2026-12-14, registers rows 519 / 521): the overnight-gap reversal on Sim1; blind until its paper log's read (row 520).
    is_odte_orb_blind = is_odte_orb_blind | (clean['setup_type'].astype(str).str.startswith('GAP_REVERSAL_') & (clean['trade_date'].astype(str) >= '2026-12-14'))
    # PAYROLLS_AM_* (2026-12-15, register row 593): the payrolls-morning trial (1 MNQ / MES / M2K) on Sim1; blind until its paper log's read.
    is_odte_orb_blind = is_odte_orb_blind | (clean['setup_type'].astype(str).str.startswith('PAYROLLS_AM_') & (clean['trade_date'].astype(str) >= '2026-12-15'))
    # RETAIL_EVE_* (2026-12-15, register row 598): the retail-sales eve trial (1 MES; 1 MNQ only when switched on) on Sim1; blind until its read.
    is_odte_orb_blind = is_odte_orb_blind | (clean['setup_type'].astype(str).str.startswith('RETAIL_EVE_') & (clean['trade_date'].astype(str) >= '2026-12-15'))
    # GOLD_AUCTION_* (2026-12-14, registers rows 514 / 536): the gold auction short (1 MGC) on Sim1; blind until its paper log's read (row 514).
    is_odte_orb_blind = is_odte_orb_blind | (clean['setup_type'].astype(str).str.startswith('GOLD_AUCTION_') & (clean['trade_date'].astype(str) >= '2026-12-14'))
    # CRUDE_API_* (2026-12-14, register row 542): the crude seat (1 MCL) on Sim1; blind until its paper log's read (row 542). trade_date is the Wednesday session.
    is_odte_orb_blind = is_odte_orb_blind | (clean['setup_type'].astype(str).str.startswith('CRUDE_API_') & (clean['trade_date'].astype(str) >= '2026-12-14'))
    is_blind = (
        (
            (clean['is_sim_forward'] == True)
            & clean['sim_forward_added_date'].notna()
            & (clean['trade_date'].astype(str) >= clean['sim_forward_added_date'].astype(str))
        )
        | (
            reg_date_series.notna()
            & (clean['trade_date'].astype(str) >= reg_date_series.astype(str))
        )
        | is_odte_orb_blind
    )

    blind_df = clean[is_blind]
    unmasked_df = clean[~is_blind]

    # Exclude non-simulable rows (TIMEOUT_DESIGNED / PLACEHOLDER_TARGET) from EVERY statistic
    is_simulable = unmasked_df['sim_exit_model'].isin(SIMULABLE_MODELS)
    non_simulable_df = unmasked_df[~is_simulable]
    simulable_df = unmasked_df[is_simulable]

    return {
        'df': df,
        'clean': clean,
        'blind_df': blind_df,
        'unmasked_df': unmasked_df,
        'simulable_df': simulable_df,
        'non_simulable_df': non_simulable_df,
        'cls_map': cls_map,
        'registry': registry,
    }


def _node_band_snapshot(node):
    if not node:
        return None
    return {
        'shrunk_mean': node.get('shrunk_mean'),
        'raw_mean': node.get('raw_mean'),
        'ci80': node.get('ci80'),
        'n_filled': node.get('n_filled'),
    }


def _board_band_snapshot(board, label):
    if not board:
        return None
    return {
        'label': label,
        'grand_mean': board.get('grand_mean'),
        'grand_se': board.get('grand_se'),
        'tau2': board.get('tau2'),
    }


def _attach_secondary_bands(headline_board, r_board, s_board):
    """Attach secondary REALISTIC ('fast fill') and STRESS ('slow fill') stats to a headline board."""
    bands = {}
    if r_board is not None:
        bands['realistic'] = _board_band_snapshot(r_board, 'fast fill')
    if s_board is not None:
        bands['stress'] = _board_band_snapshot(s_board, 'slow fill')
    if bands:
        headline_board['bands'] = bands

    r_fams = {f.get('family') or f.get('bet_class'): f for f in (r_board or {}).get('families', [])}
    s_fams = {f.get('family') or f.get('bet_class'): f for f in (s_board or {}).get('families', [])}
    for f in headline_board.get('families', []):
        k = f.get('family') or f.get('bet_class')
        if k in r_fams:
            f['fast_fill'] = _node_band_snapshot(r_fams[k])
        if k in s_fams:
            f['slow_fill'] = _node_band_snapshot(s_fams[k])

    r_lvls = {(l.get('bet_class'), l.get('base_level')): l for l in (r_board or {}).get('levels', [])}
    s_lvls = {(l.get('bet_class'), l.get('base_level')): l for l in (s_board or {}).get('levels', [])}
    for l in headline_board.get('levels', []):
        k = (l.get('bet_class'), l.get('base_level'))
        if k in r_lvls:
            l['fast_fill'] = _node_band_snapshot(r_lvls[k])
        if k in s_lvls:
            l['slow_fill'] = _node_band_snapshot(s_lvls[k])

    r_setups = {(s.get('bet_class'), s.get('base_level'), s.get('setup_type')): s for s in (r_board or {}).get('setups', [])}
    s_setups = {(s.get('bet_class'), s.get('base_level'), s.get('setup_type')): s for s in (s_board or {}).get('setups', [])}
    for s in headline_board.get('setups', []):
        k = (s.get('bet_class'), s.get('base_level'), s.get('setup_type'))
        if k in r_setups:
            s['fast_fill'] = _node_band_snapshot(r_setups[k])
        if k in s_setups:
            s['slow_fill'] = _node_band_snapshot(s_setups[k])
    return headline_board


def build_leaderboard(sim_path, live_gap_path=None, out_path=None, fires_path=None, cutoff_date=None):
    cutoff_str = _normalize_cutoff_date(cutoff_date)
    loaded = load_clean_sim_data(sim_path, fires_path=fires_path, cutoff_date=cutoff_str)
    df = loaded['df']
    clean = loaded['clean']
    blind_df = loaded['blind_df']
    unmasked_df = loaded['unmasked_df']
    simulable_df = loaded['simulable_df'].copy()
    non_simulable_df = loaded['non_simulable_df']
    cls_map = loaded['cls_map']
    registry = loaded['registry']

    n_sim = int(len(simulable_df))
    has_live_col = 'dollars_LIVE' in df.columns
    n_live_present = int(simulable_df['dollars_LIVE'].notna().sum()) if (has_live_col and n_sim > 0) else (
        int(df['dollars_LIVE'].notna().sum()) if (has_live_col and n_sim == 0) else 0
    )
    n_live_missing = max(0, n_sim - n_live_present)
    has_stress = ('dollars_S' in df.columns) and (
        bool(simulable_df['dollars_S'].notna().any()) if n_sim > 0 else bool(df['dollars_S'].notna().any())
    )
    fb_col = 'dollars_S' if has_stress else 'dollars_R'
    fb_filled = 'filled_S' if (has_stress and 'filled_S' in df.columns) else 'filled_R'
    fb_band_name = 'STRESS' if has_stress else 'REALISTIC'
    fb_short = 'S' if has_stress else 'R'

    if n_live_present == 0:
        headline_band = 'STRESS (LIVE missing)' if has_stress else 'REALISTIC (LIVE, STRESS missing)'
        headline_col, headline_filled = fb_col, fb_filled
        headline_fallback = {
            'band': fb_band_name,
            'n_missing': n_sim,
            'n_total': n_sim,
            'reason': 'LIVE missing',
        }
    elif n_live_missing > 0:
        simulable_df['_eff_dollars_LIVE'] = simulable_df['dollars_LIVE'].where(
            simulable_df['dollars_LIVE'].notna(), simulable_df[fb_col]
        )
        live_filled_src = simulable_df['filled_LIVE'] if 'filled_LIVE' in simulable_df.columns else pd.Series(False, index=simulable_df.index)
        fb_filled_src = simulable_df[fb_filled] if fb_filled in simulable_df.columns else pd.Series(False, index=simulable_df.index)
        simulable_df['_eff_filled_LIVE'] = live_filled_src.where(simulable_df['dollars_LIVE'].notna(), fb_filled_src)
        headline_band = f'LIVE ({n_live_missing} fallback {fb_short})'
        headline_col, headline_filled = '_eff_dollars_LIVE', '_eff_filled_LIVE'
        headline_fallback = {
            'band': fb_band_name,
            'n_missing': n_live_missing,
            'n_total': n_sim,
            'reason': f'partial LIVE missing; missing rows filled from {fb_band_name}',
        }
    else:
        headline_band = 'LIVE'
        headline_col, headline_filled = 'dollars_LIVE', 'filled_LIVE'
        headline_fallback = None

    def _count_blind_filled(g):
        if len(g) == 0:
            return 0
        if 'dollars_LIVE' in g.columns and 'filled_LIVE' in g.columns:
            use_live = g['dollars_LIVE'].notna()
            fb_s = g[fb_filled] if fb_filled in g.columns else pd.Series(False, index=g.index)
            eff = g['filled_LIVE'].where(use_live, fb_s)
            return int(eff.fillna(False).astype(bool).sum())
        if fb_filled in g.columns:
            return int(g[fb_filled].fillna(False).astype(bool).sum())
        return int(g['filled_R'].fillna(False).astype(bool).sum()) if 'filled_R' in g.columns else 0

    live_gap = None
    if live_gap_path and os.path.exists(live_gap_path):
        live_gap = json.load(open(live_gap_path))

    # Always list ALL 12 SIM_FORWARD_TEST streams (including 0 forward fires), counts only
    blind_streams = []
    seen_blind = set()
    for st in sorted(registry.keys()):
        meta = registry[st]
        seen_blind.add(st)
        g = blind_df[blind_df['setup_type'] == st] if len(blind_df) > 0 else blind_df
        blind_streams.append({
            'setup_type': st,
            'prereg': meta.get('prereg'),
            'added_date': meta.get('addedDate'),
            'read_at': int(meta.get('readAt') or 60),
            'forward_fires': int(len(g)),
            'forward_filled': _count_blind_filled(g),
        })
    if len(blind_df) > 0:
        for st, g in blind_df[~blind_df['setup_type'].isin(seen_blind)].groupby('setup_type', sort=True):
            r0 = g.iloc[0]
            is_orb = str(st).startswith('ODTE_ORB_')
            prereg_val = r0['sim_forward_prereg'] if 'sim_forward_prereg' in r0.index else None
            added_val = r0['sim_forward_added_date'] if 'sim_forward_added_date' in r0.index else None
            read_val = r0['sim_forward_read_at'] if 'sim_forward_read_at' in r0.index else None
            blind_streams.append({
                'setup_type': st,
                'prereg': str(prereg_val) if pd.notna(prereg_val) else ('docs/ODTE_ORB_SIM1_FORWARD_PREREG_20261125.md' if is_orb else None),
                'added_date': str(added_val) if pd.notna(added_val) else ('2026-11-25' if is_orb else None),
                'read_at': int(read_val) if pd.notna(read_val) else (30 if is_orb else 60),
                'forward_fires': int(len(g)),
                'forward_filled': _count_blind_filled(g),
            })

    excluded_non_simulable = []
    if len(non_simulable_df) > 0:
        for (st, model), g in non_simulable_df.groupby(['setup_type', 'sim_exit_model'], sort=True):
            excluded_non_simulable.append({
                'setup_type': str(st),
                'kind': (cls_map.get(str(st)) or {}).get('kind', 'OTHER'),
                'sim_exit_model': str(model),
                'n': int(len(g)),
            })
        excluded_non_simulable.sort(key=lambda x: (-x['n'], x['setup_type']))

    by_kind_counts = {}
    for k in ('MARKET_MECHANICS', 'LEVEL', 'STRUCTURE', 'OTHER'):
        by_kind_counts[k] = {
            'simulable': int((simulable_df['kind'] == k).sum()),
            'excluded': int((non_simulable_df['kind'] == k).sum()),
            'blind_masked': int((blind_df['kind'] == k).sum()),
        }

    other_df = simulable_df[simulable_df['kind'] == 'OTHER']
    other_types = []
    if len(other_df) > 0:
        for (st, bc, model), g in other_df.groupby(['setup_type', 'bet_class', 'sim_exit_model'], sort=True):
            other_types.append({
                'setup_type': str(st),
                'bet_class': str(bc),
                'sim_exit_model': str(model),
                'n': int(len(g)),
            })
        other_types.sort(key=lambda x: (-x['n'], x['setup_type']))

    def _build_slice_board(fn, sub_df):
        head = fn(sub_df, live_gap=live_gap, col=headline_col, filled_col=headline_filled)
        r_b = head if headline_col == 'dollars_R' else fn(sub_df, live_gap=live_gap, col='dollars_R', filled_col='filled_R')
        s_b = (
            fn(sub_df, live_gap=live_gap, col='dollars_S', filled_col='filled_S')
            if has_stress else None
        )
        return _attach_secondary_bands(head, r_b, s_b)

    mm_board = _build_slice_board(compute_market_mechanics_eb, simulable_df[simulable_df['kind'] == 'MARKET_MECHANICS'])
    approx_list = [
        {'family': f['family'], 'status': 'approximate', **APPROXIMATE_FAMILIES[f['family']]}
        for f in mm_board['families'] if f.get('approximate')
    ]

    out = {
        'generatedAt': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
        'headline_band': headline_band,
        'headline_fallback': headline_fallback,
        'filter': "is_cluster_primary AND REAL_TRADE_FILTER AND create_lag_min <= 5m AND valid_geometry AND sim_exit_model IN (STOP_TARGET_EXPIRY, TIMED_STOP_EXPIRY, TELL_DETECTOR_EXIT, TIMED_STOP_120M, TIMED_VOLBAR_30); blind SIM_FORWARD_TEST forward rows masked",
        'shrinkage_method': 'Normal-normal hierarchical EB with parent variance propagation; MARKET_MECHANICS: kind -> setup_family -> setup_type; LEVEL/STRUCTURE/OTHER: bet_class -> base_level -> setup_type; tau^2 by DerSimonian-Laird MoM >= 0; SE clustered by session_date',
        'gap_convention': 'live_gap = broker - sim (so reality ~ sim + gap); friction_adj_mean = shrunk_mean + median_gap (optional reference only)',
        'counts': {
            'total_simulated': int(len(df)),
            'clean_total': int(len(clean)),
            'clean_unmasked': int(len(unmasked_df)),
            'clean_simulable': int(len(simulable_df)),
            'excluded_non_simulable': int(len(non_simulable_df)),
            'blind_masked': int(len(blind_df)),
            'session_min': str(clean['session_date'].min()) if len(clean) else None,
            'session_max': str(clean['session_date'].max()) if len(clean) else None,
            'live_present': n_live_present,
            'live_missing': n_live_missing,
            'live_fallback_band': headline_fallback['band'] if headline_fallback else None,
        },
        'by_kind_counts': by_kind_counts,
        'approximate_families': approx_list,
        'other_types': other_types,
        'excluded_non_simulable': excluded_non_simulable,
        'blind_streams': blind_streams,
        'market_mechanics': mm_board,
        'level': _build_slice_board(compute_hierarchical_eb, simulable_df[simulable_df['kind'] == 'LEVEL']),
        'structure': _build_slice_board(compute_hierarchical_eb, simulable_df[simulable_df['kind'] == 'STRUCTURE']),
        'other': _build_slice_board(compute_hierarchical_eb, other_df),
        'all': _build_slice_board(compute_hierarchical_eb, simulable_df),
        'rth': _build_slice_board(compute_hierarchical_eb, simulable_df[simulable_df['session'] == 'RTH']),
        'globex': _build_slice_board(compute_hierarchical_eb, simulable_df[simulable_df['session'] == 'GLOBEX']),
    }

    if cutoff_str is not None:
        out['cutoff_date'] = cutoff_str

    if out_path:
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        store.atomic_write(out_path, lambda t: json.dump(out, open(t, 'w'), indent=2))
    return out


def leaderboard_as_of(cutoff_date, sim_path=None, live_gap_path=None, out_path=None, fires_path=None):
    """Rebuild the hierarchical shrinkage leaderboard strictly from fires with session_date < cutoff_date (A1.4).
    Note: live_gap_path defaults to None so full-sample live gap cannot leak into historical fold cutoffs.
    """
    if sim_path is None:
        sim_path = os.path.join(ROOT, 'scratch', 'fire_sim', 'fire_sim_outcomes.parquet')
    if fires_path is None:
        fires_path = os.path.join(ROOT, 'scratch', 'fire_sim', 'fires.parquet')
    return build_leaderboard(
        sim_path,
        live_gap_path=live_gap_path,
        out_path=out_path,
        fires_path=fires_path,
        cutoff_date=cutoff_date,
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sim', default=os.path.join(ROOT, 'scratch', 'fire_sim', 'fire_sim_outcomes.parquet'))
    ap.add_argument('--fires', default=os.path.join(ROOT, 'scratch', 'fire_sim', 'fires.parquet'))
    ap.add_argument('--live-gap', default=os.path.join(ROOT, 'scratch', 'fire_sim', 'live_gap.json'))
    ap.add_argument('--out', default=os.path.join(ROOT, 'scratch', 'fire_sim', 'leaderboard.json'))
    ap.add_argument('--as-of', default=None, help='Optional YYYY-MM-DD cutoff (strictly session_date < cutoff)')
    args = ap.parse_args()
    out = build_leaderboard(args.sim, args.live_gap, args.out, fires_path=args.fires, cutoff_date=args.as_of)
    print(f"Wrote {args.out}: clean_simulable={out['counts']['clean_simulable']}, excluded_non_simulable={out['counts']['excluded_non_simulable']}, blind_masked={out['counts']['blind_masked']}, setups={out['all']['n_setups']}, tau2_mm={out['market_mechanics']['tau2']}, tau2_level={out['level']['tau2']}, tau2_structure={out['structure']['tau2']}, tau2_other={out['other']['tau2']}")


if __name__ == '__main__':
    main()
