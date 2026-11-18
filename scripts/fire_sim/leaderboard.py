"""Hierarchical empirical-Bayes shrinkage leaderboard for fire_sim_outcomes.parquet.
Hierarchy: family (bet_class) -> base_level -> setup_type (normal-normal, MoM tau^2 >= 0).
Filters: is_cluster_primary == True, pass_real == True, create_lag_min <= 5 (or null),
         valid_geometry == True, sim_exit_model == 'STOP_TARGET_EXPIRY'.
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

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
MSM_DIR = os.path.join(ROOT, 'scripts', 'msm')
if MSM_DIR not in sys.path:
    sys.path.insert(0, MSM_DIR)

import store

Z_80 = 1.2815515655446004


def day_clustered_stats(df_group, col='dollars_R', pooled_sd=None):
    """Return (n, n_filled, days, raw_mean, day_se) for a group of fires.
    For small-day groups (days < 10), floors SE at pooled_sd / sqrt(n) so an accidental
    near-zero sample variance on n=2..5 fires never mimics high precision."""
    n = len(df_group)
    if n == 0:
        return 0, 0, 0, None, None
    n_filled = int(df_group['filled_R'].sum()) if 'filled_R' in df_group.columns else n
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


def _eb_shrink(raw_mean, se, parent_mean, tau2):
    """Normal-normal empirical-Bayes posterior mean and variance."""
    if raw_mean is None:
        return parent_mean, tau2, 1.0
    if se is None or not math.isfinite(se) or se <= 0:
        return parent_mean, tau2, 1.0
    s2 = se ** 2
    if tau2 <= 0:
        return parent_mean, 0.0, 1.0
    b = s2 / (s2 + tau2)
    post_mean = b * parent_mean + (1.0 - b) * raw_mean
    post_var = (s2 * tau2) / (s2 + tau2)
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


def compute_hierarchical_eb(df, live_gap=None):
    """Fit 3-level hierarchical EB shrinkage: bet_class -> base_level -> setup_type.

    Gap sign convention: live_gap is (broker - sim), so reality ~ sim + gap, and
    friction_adj_mean = shrunk_mean + pooled_gap (median gap for matching session/entry_kind).
    """
    if len(df) == 0:
        return {
            'n_fires': 0, 'n_setups': 0, 'grand_mean': None,
            'tau2': {'family': 0.0, 'level': 0.0, 'setup': 0.0},
            'family_shrinkage_note': 'No simulable fires in slice.',
            'families': [], 'levels': [], 'setups': [],
        }

    pooled_sd = float(df['dollars_R'].astype(float).std(ddof=1)) if len(df) > 1 else None

    # Level 1: family (bet_class)
    fam_rows = []
    for fam, g in df.groupby('bet_class', sort=True):
        n, nf, days, rmean, se = day_clustered_stats(g, pooled_sd=pooled_sd)
        raw_ci = day_block_ci(g, col='dollars_R')
        fam_rows.append(dict(
            bet_class=fam, n=n, n_filled=nf, days=days,
            raw_mean=rmean, raw_day_block_ci=raw_ci, day_se=se,
        ))

    valid_fams = [r for r in fam_rows if r['day_se'] is not None and r['day_se'] > 0]
    if valid_fams:
        w = np.array([1.0 / (r['day_se'] ** 2) for r in valid_fams])
        mu0 = float(np.sum(w * np.array([r['raw_mean'] for r in valid_fams])) / np.sum(w))
    else:
        mu0 = float(df['dollars_R'].mean())

    # DerSimonian-Laird for grand mean
    if len(valid_fams) > 1:
        w = np.array([1.0 / (r['day_se'] ** 2) for r in valid_fams])
        q = float(np.sum(w * ((np.array([r['raw_mean'] for r in valid_fams]) - mu0) ** 2)))
        c = float(np.sum(w) - np.sum(w ** 2) / np.sum(w))
        tau2_fam = max(0.0, (q - (len(valid_fams) - 1)) / c) if c > 0 else 0.0
    else:
        tau2_fam = 0.0

    fam_shrunk_map = {}
    for r in fam_rows:
        sm, pv, b = _eb_shrink(r['raw_mean'], r['day_se'], mu0, tau2_fam)
        r['shrunk_mean'] = round(sm, 2)
        r['ci80'] = [round(sm - Z_80 * math.sqrt(pv), 2), round(sm + Z_80 * math.sqrt(pv), 2)]
        r['shrinkage_b'] = round(b, 3)
        r['raw_mean'] = round(r['raw_mean'], 2) if r['raw_mean'] is not None else None
        r['day_se'] = round(r['day_se'], 2) if r['day_se'] is not None else None
        fam_shrunk_map[r['bet_class']] = sm

    # Level 2: (bet_class, base_level)
    lvl_rows = []
    for (fam, lvl), g in df.groupby(['bet_class', 'base_level'], sort=True):
        n, nf, days, rmean, se = day_clustered_stats(g, pooled_sd=pooled_sd)
        lvl_rows.append(dict(
            bet_class=fam, base_level=lvl, n=n, n_filled=nf, days=days,
            raw_mean=rmean, day_se=se, parent_mean=fam_shrunk_map[fam],
        ))

    tau2_lvl = _mom_tau2(
        [r['raw_mean'] for r in lvl_rows],
        [r['day_se'] for r in lvl_rows],
        [r['parent_mean'] for r in lvl_rows],
        df_adj=len(fam_rows),
    )

    lvl_shrunk_map = {}
    for r in lvl_rows:
        sm, pv, b = _eb_shrink(r['raw_mean'], r['day_se'], r['parent_mean'], tau2_lvl)
        r['shrunk_mean'] = round(sm, 2)
        r['ci80'] = [round(sm - Z_80 * math.sqrt(pv), 2), round(sm + Z_80 * math.sqrt(pv), 2)]
        r['shrinkage_b'] = round(b, 3)
        r['raw_mean'] = round(r['raw_mean'], 2) if r['raw_mean'] is not None else None
        r['day_se'] = round(r['day_se'], 2) if r['day_se'] is not None else None
        lvl_shrunk_map[(r['bet_class'], r['base_level'])] = sm

    # Level 3: (bet_class, base_level, setup_type)
    setup_rows = []
    for (fam, lvl, st), g in df.groupby(['bet_class', 'base_level', 'setup_type'], sort=True):
        n, nf, days, rmean, se = day_clustered_stats(g, pooled_sd=pooled_sd)
        gap_adj = _pooled_gap_for_group(g, live_gap)
        setup_rows.append(dict(
            bet_class=fam, base_level=lvl, setup_type=st,
            n=n, n_filled=nf, fill_rate=round(nf / n, 3) if n else 0.0, days=days,
            raw_mean=rmean, day_se=se, parent_mean=lvl_shrunk_map[(fam, lvl)],
            pooled_gap=gap_adj,
        ))

    tau2_setup = _mom_tau2(
        [r['raw_mean'] for r in setup_rows],
        [r['day_se'] for r in setup_rows],
        [r['parent_mean'] for r in setup_rows],
        df_adj=len(lvl_rows),
    )

    for r in setup_rows:
        sm, pv, b = _eb_shrink(r['raw_mean'], r['day_se'], r['parent_mean'], tau2_setup)
        r['shrunk_mean'] = round(sm, 2)
        r['ci80'] = [round(sm - Z_80 * math.sqrt(pv), 2), round(sm + Z_80 * math.sqrt(pv), 2)]
        r['shrinkage_b'] = round(b, 3)
        r['raw_mean'] = round(r['raw_mean'], 2) if r['raw_mean'] is not None else None
        r['day_se'] = round(r['day_se'], 2) if r['day_se'] is not None else None
        r['parent_mean'] = round(r['parent_mean'], 2)
        # reality ~ sim + gap (live_gap is broker - sim); optional reference only, never replaces shrunk_mean
        r['friction_adj_mean'] = round(r['shrunk_mean'] + r['pooled_gap'], 2) if r['pooled_gap'] is not None else None

    setup_rows.sort(key=lambda x: (-x['shrunk_mean'], -x['n'], x['setup_type']))
    tau2_fam_r = round(tau2_fam, 2)

    return {
        'n_fires': int(len(df)),
        'n_setups': int(len(setup_rows)),
        'grand_mean': round(mu0, 2),
        'tau2': {
            'family': tau2_fam_r,
            'level': round(tau2_lvl, 2),
            'setup': round(tau2_setup, 2),
        },
        'family_shrinkage_note': (
            'Families are statistically indistinguishable (tau2 = 0), so setups shrink toward their level, then the grand mean.'
            if tau2_fam_r == 0.0
            else f'Between-family tau2 = {tau2_fam_r} > 0; families shrink partially toward the grand mean.'
        ),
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


def build_leaderboard(sim_path, live_gap_path=None, out_path=None, fires_path=None):
    df = pd.read_parquet(sim_path)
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

    live_gap = None
    if live_gap_path and os.path.exists(live_gap_path):
        live_gap = json.load(open(live_gap_path))

    # Clean filter: cluster primary, REAL_TRADE_FILTER ok, created <= 5 min after fired_at, valid geometry
    lag_ok = df['create_lag_min'].isna() | (df['create_lag_min'] <= 5.0)
    clean = df[
        (df['is_cluster_primary'] == True)
        & (df['pass_real'] == True)
        & lag_ok
        & (df['valid_geometry'] == True)
    ].copy()

    # Blind mask: any SIM_FORWARD_TEST row with trade_date >= sim_forward_added_date is SEALED (counts only, zero P&L)
    is_blind = (
        (clean['is_sim_forward'] == True)
        & clean['sim_forward_added_date'].notna()
        & (clean['trade_date'].astype(str) >= clean['sim_forward_added_date'].astype(str))
    )

    blind_df = clean[is_blind]
    unmasked_df = clean[~is_blind]

    # Always list ALL 12 SIM_FORWARD_TEST streams (including 0 forward fires), counts only
    blind_streams = []
    registry = dict(load_sim_forward_test())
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
            'forward_filled': int(g['filled_R'].sum()) if len(g) > 0 else 0,
        })
    if len(blind_df) > 0:
        for st, g in blind_df[~blind_df['setup_type'].isin(seen_blind)].groupby('setup_type', sort=True):
            r0 = g.iloc[0]
            blind_streams.append({
                'setup_type': st,
                'prereg': str(r0['sim_forward_prereg']) if pd.notna(r0['sim_forward_prereg']) else None,
                'added_date': str(r0['sim_forward_added_date']),
                'read_at': int(r0['sim_forward_read_at']) if pd.notna(r0['sim_forward_read_at']) else 60,
                'forward_fires': int(len(g)),
                'forward_filled': int(g['filled_R'].sum()),
            })

    # Exclude non-STOP_TARGET_EXPIRY rows (TIMEOUT_DESIGNED / PLACEHOLDER_TARGET) from EVERY statistic
    is_simulable = (unmasked_df['sim_exit_model'] == 'STOP_TARGET_EXPIRY')
    non_simulable_df = unmasked_df[~is_simulable]
    simulable_df = unmasked_df[is_simulable]

    excluded_non_simulable = []
    if len(non_simulable_df) > 0:
        for (st, model), g in non_simulable_df.groupby(['setup_type', 'sim_exit_model'], sort=True):
            excluded_non_simulable.append({
                'setup_type': str(st),
                'sim_exit_model': str(model),
                'n': int(len(g)),
            })
        excluded_non_simulable.sort(key=lambda x: (-x['n'], x['setup_type']))

    out = {
        'generatedAt': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
        'filter': "is_cluster_primary AND REAL_TRADE_FILTER AND create_lag_min <= 5m AND valid_geometry AND sim_exit_model == 'STOP_TARGET_EXPIRY'; blind SIM_FORWARD_TEST forward rows masked",
        'shrinkage_method': '3-level normal-normal empirical Bayes (bet_class -> base_level -> setup_type); tau^2 by DerSimonian-Laird method of moments, floored at 0; SE clustered by session_date',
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
        },
        'excluded_non_simulable': excluded_non_simulable,
        'blind_streams': blind_streams,
        'all': compute_hierarchical_eb(simulable_df, live_gap=live_gap),
        'rth': compute_hierarchical_eb(simulable_df[simulable_df['session'] == 'RTH'], live_gap=live_gap),
        'globex': compute_hierarchical_eb(simulable_df[simulable_df['session'] == 'GLOBEX'], live_gap=live_gap),
    }

    if out_path:
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        store.atomic_write(out_path, lambda t: json.dump(out, open(t, 'w'), indent=2))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sim', default=os.path.join(ROOT, 'scratch', 'fire_sim', 'fire_sim_outcomes.parquet'))
    ap.add_argument('--fires', default=os.path.join(ROOT, 'scratch', 'fire_sim', 'fires.parquet'))
    ap.add_argument('--live-gap', default=os.path.join(ROOT, 'scratch', 'fire_sim', 'live_gap.json'))
    ap.add_argument('--out', default=os.path.join(ROOT, 'scratch', 'fire_sim', 'leaderboard.json'))
    args = ap.parse_args()
    out = build_leaderboard(args.sim, args.live_gap, args.out, fires_path=args.fires)
    print(f"Wrote {args.out}: clean_simulable={out['counts']['clean_simulable']}, excluded_non_simulable={out['counts']['excluded_non_simulable']}, blind_masked={out['counts']['blind_masked']}, setups={out['all']['n_setups']}, tau2={out['all']['tau2']}")


if __name__ == '__main__':
    main()
