"""Clean H1->H2 re-test of VX term-structure regime rules for MARKET_MECHANICS (Job J26).

Fixes the two flaws in the 2026-11-19 VX suite:
  (a) Excludes blind SIM_FORWARD_TEST rows (leaderboard.load_clean_sim_data masking).
  (b) Selects the skip map M strictly on H1 (2026-07-09..2026-10-10) using a fixed rule,
      writes and hashes M BEFORE reading any H2 (2026-10-13..2026-11-20) outcome, logs ONE
      EXPLORE look (family='vx_regime_clean_h1h2_20261123', tests=len(M)+1), and tests M
      strictly on H2.

Population:
  - Clean MARKET_MECHANICS fires (is_cluster_primary, pass_real, create_lag_min <= 5,
    valid_geometry, non-cv051, blind SIM_FORWARD_TEST excluded, SIMULABLE_MODELS).
  - Headline = types still trading on Sim1 (ex-demoted, ex-BRACKET_BREAKOUT_, ex-POC).
  - Demoted / Sim1-excluded (ex-POC) and POC_ROTATION_JOIN (APPROXIMATE) reported separately.
  - Priced on LIVE band (dollars_LIVE), with STRESS (dollars_S) as a check.
  - VX state at each fire from server/services/vxTermStructure.js (VxTermStructureStore via
    scripts/fire_sim/vx_causal_eval.mjs): 15-min-delayed VX2 - VX1 spread, rolling 20 prior
    sessions P33/P67 (STRESS <= P33, CONTANGO >= P67, NEUTRAL; UNKNOWN kept unskipped).
  - Sealed window 2025-05-17..2026-06-14 is NEVER read (asserted).

Also runs T5 replication on H2 only: does delayed VX1 level predict next-30-min NQ range
beyond ATR15 (overall + matched ATR15 / ATR-ratio terciles)?

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/vx_regime_clean.py
"""
import os
import sys
import json
import math
import hashlib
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
import leaderboard as LB
from simulate_fires import SEALED_START, SEALED_END

if not os.path.exists(os.path.join(LB.ROOT, 'node_modules')) and os.path.exists(os.path.join(MAIN_ROOT, 'node_modules')):
    LB.ROOT = MAIN_ROOT

H1_START = '2026-07-09'
H1_END = '2026-10-10'
H2_START = '2026-10-13'
H2_END = '2026-11-20'
POST_SEAL_MIN = '2026-06-15'

REGIMES = ('STRESS', 'NEUTRAL', 'CONTANGO')
MIN_H1_FIRES = 20

SEED = 20261123
N_BOOT = 20000
N_PLACEBO = 2000
ALPHA_ONE_SIDED = 0.025  # corresponds to 95% two-sided CI lower bound > 0

LOOK_FAMILY = 'vx_regime_clean_h1h2_20261123'
PRIMARY_COL = 'dollars_LIVE'
CHECK_COL = 'dollars_S'

COHORT_HEADLINE = 'headline_sim1_active'
COHORT_DEMOTED = 'demoted_excluded_ex_poc'
COHORT_POC = 'poc_rotation_join_approximate'
COHORTS = (COHORT_HEADLINE, COHORT_DEMOTED, COHORT_POC)


def assert_no_sealed(dates_iter, label='data'):
    """Assert zero rows fall inside the sealed window 2025-05-17..2026-06-14."""
    s = pd.Series(list(dates_iter), dtype=str)
    bad = s[(s >= SEALED_START) & (s <= SEALED_END)]
    if len(bad) > 0:
        raise RuntimeError(f'Sealed window violation ({SEALED_START}..{SEALED_END}) in {label}: {len(bad)} rows')


def load_sim1_exclusions():
    """Load DEMOTED types from sim1_demote_manual.mjs and MARKET_MECHANICS_SIM1_EXCLUDED prefixes."""
    script = os.path.join(MAIN_ROOT, 'scripts', 'sim1_demote_manual.mjs')
    r = subprocess.run(['node', script, '--list'], capture_output=True, text=True, cwd=MAIN_ROOT)
    if r.returncode != 0:
        raise RuntimeError(f'sim1_demote_manual.mjs --list failed: {r.stderr or r.stdout}')
    demoted = set()
    for line in r.stdout.splitlines():
        parts = line.strip().split()
        if len(parts) >= 2 and parts[0] == 'DEMOTED':
            demoted.add(parts[1])

    js = (
        "import { MARKET_MECHANICS_SIM1_EXCLUDED } from './server/services/setupEligibility.js';"
        "console.log(JSON.stringify([...MARKET_MECHANICS_SIM1_EXCLUDED.keys()]));"
    )
    r2 = subprocess.run(['node', '--input-type=module', '-e', js], capture_output=True, text=True, cwd=MAIN_ROOT)
    if r2.returncode != 0:
        raise RuntimeError(f'Failed to load MARKET_MECHANICS_SIM1_EXCLUDED: {r2.stderr or r2.stdout}')
    excluded_prefixes = tuple(json.loads(r2.stdout.strip().splitlines()[-1]))
    return demoted, excluded_prefixes


def load_clean_mm_window(sim_path, fires_path, start_date, end_date, sim1_exclusions=None):
    """Load clean simulable MARKET_MECHANICS fires strictly inside [start_date, end_date].

    Uses PyArrow predicate pushdown (`filters`) so rows outside [start_date, end_date]
    (specifically H2 rows during H1 selection, and sealed rows always) are NEVER read
    from disk into memory. Applies exact leaderboard.load_clean_sim_data filtering and
    blind SIM_FORWARD_TEST masking.
    """
    if start_date <= SEALED_END:
        raise RuntimeError(f'Sealed window violation requested: start_date={start_date} <= {SEALED_END}')

    filters = [('session_date', '>=', start_date), ('session_date', '<=', end_date)]
    df = pd.read_parquet(sim_path, filters=filters)
    assert_no_sealed(df['session_date'], label=f'sim_outcomes[{start_date}..{end_date}]')
    if len(df) > 0:
        sd = df['session_date'].astype(str)
        assert (sd >= start_date).all() and (sd <= end_date).all(), 'Parquet window filter failed'

    if 'sim_exit_model' not in df.columns:
        cand_fires = fires_path or os.path.join(os.path.dirname(os.path.abspath(sim_path)), 'fires.parquet')
        if os.path.exists(cand_fires):
            fdf = pd.read_parquet(cand_fires, columns=['id', 'sim_exit_model'], filters=filters)
            exit_map = dict(zip(fdf['id'].astype(int), fdf['sim_exit_model'].fillna('STOP_TARGET_EXPIRY').astype(str)))
            df['sim_exit_model'] = df['id'].astype(int).map(exit_map).fillna('STOP_TARGET_EXPIRY')
        else:
            df['sim_exit_model'] = 'STOP_TARGET_EXPIRY'
    else:
        df['sim_exit_model'] = df['sim_exit_model'].fillna('STOP_TARGET_EXPIRY').astype(str)

    cls_map = LB.load_setup_classification(df['setup_type'].unique()) if len(df) else {}
    df['kind'] = df['setup_type'].astype(str).map(lambda s: (cls_map.get(s) or {}).get('kind', 'OTHER'))
    df['mm_family'] = df['setup_type'].astype(str).map(lambda s: (cls_map.get(s) or {}).get('mm_family'))

    lag_ok = df['create_lag_min'].isna() | (df['create_lag_min'] <= 5.0)
    clean = df[
        (df['is_cluster_primary'] == True)
        & (df['pass_real'] == True)
        & lag_ok
        & (df['valid_geometry'] == True)
        & ~LB.is_cv051_flood(df)
    ].copy()

    registry = dict(LB.load_sim_forward_test())
    reg_added = {st: meta.get('addedDate') for st, meta in registry.items() if meta.get('addedDate')}
    reg_date_series = clean['setup_type'].astype(str).map(reg_added)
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
    )

    blind_mm = clean[is_blind & (clean['kind'] == 'MARKET_MECHANICS')].copy()
    unmasked = clean[~is_blind].copy()
    mm = unmasked[
        unmasked['sim_exit_model'].isin(LB.SIMULABLE_MODELS)
        & (unmasked['kind'] == 'MARKET_MECHANICS')
    ].copy()

    if len(mm) > 0:
        mm['mm_family'] = mm['mm_family'].where(mm['mm_family'].notna(), mm['setup_type']).astype(str)

    if sim1_exclusions is None:
        demoted_types, excluded_prefixes = load_sim1_exclusions()
    else:
        demoted_types, excluded_prefixes = sim1_exclusions

    mm['is_poc'] = mm['mm_family'].astype(str) == 'POC_ROTATION_JOIN'
    mm['is_demoted'] = mm['setup_type'].astype(str).isin(demoted_types)
    mm['is_excluded_prefix'] = mm['setup_type'].astype(str).apply(
        lambda s: any(s.startswith(p) for p in excluded_prefixes)
    )
    mm['cohort'] = COHORT_HEADLINE
    mm.loc[mm['is_demoted'] | mm['is_excluded_prefix'], 'cohort'] = COHORT_DEMOTED
    mm.loc[mm['is_poc'], 'cohort'] = COHORT_POC

    mm = mm.sort_values(['session_date', 'fired_at', 'id']).reset_index(drop=True)
    return mm, blind_mm


def eval_vx_states(timestamps_df, vx_script_path=None):
    """Query causal 15-min-delayed VX state via vx_causal_eval.mjs (server/services/vxTermStructure.js)."""
    if len(timestamps_df) == 0:
        return pd.DataFrame(columns=[
            'id', 'vx1', 'vx2', 'spread', 'vx1_p33', 'vx1_p67',
            'spread_p33', 'spread_p67', 'vx_regime', 'vx_reason',
            'vx_bar_ts', 'front_contract', 'next_contract',
        ]), {}

    if vx_script_path is None:
        vx_script_path = os.path.join(HERE, 'vx_causal_eval.mjs')

    payload = [
        {'id': int(r.id), 'ts': str(r.fired_at)[:19]}
        for r in timestamps_df[['id', 'fired_at']].itertuples(index=False)
    ]
    r = subprocess.run(
        ['node', vx_script_path],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        cwd=MAIN_ROOT,
    )
    if r.returncode != 0:
        raise RuntimeError(f'vx_causal_eval.mjs failed: {r.stderr or r.stdout}')

    parsed = json.loads(r.stdout)
    out_rows = [
        {
            'id': int(row['id']),
            'vx1': row.get('vx1'),
            'vx2': row.get('vx2'),
            'spread': row.get('spread'),
            'vx1_p33': row.get('vx1_p33'),
            'vx1_p67': row.get('vx1_p67'),
            'spread_p33': row.get('spread_p33'),
            'spread_p67': row.get('spread_p67'),
            'vx_regime': row.get('regime', 'UNKNOWN'),
            'vx_reason': row.get('reason'),
            'vx_bar_ts': row.get('vx_bar_ts'),
            'front_contract': row.get('front_contract'),
            'next_contract': row.get('next_contract'),
        }
        for row in parsed['rows']
    ]
    return pd.DataFrame(out_rows), parsed.get('meta', {})


def attach_vx_states(df, vx_eval_fn=eval_vx_states):
    """Attach causal VX columns onto df by id without exposing outcome columns."""
    blind_req = df[['id', 'fired_at']].copy()
    vx_df, vx_meta = vx_eval_fn(blind_req)
    merged = df.merge(vx_df, on='id', how='left')
    assert len(merged) == len(df), f'VX merge row count mismatch: {len(merged)} vs {len(df)}'
    merged['vx_regime'] = merged['vx_regime'].fillna('UNKNOWN')
    return merged, vx_meta


def day_block_mean_ci80(df_reg, pnl_col, n_boot=N_BOOT, seed=SEED):
    """Day-block bootstrap mean and 80% CI [p10, p90] for a single regime subset."""
    n = int(len(df_reg))
    if n == 0:
        return {'n': 0, 'days': 0, 'mean': None, 'ci80': None}
    y = df_reg[pnl_col].astype(float).values
    obs_mean = float(np.mean(y))
    grp = df_reg.assign(_y=y).groupby('session_date', sort=True).agg(n=('_y', 'size'), s=('_y', 'sum'))
    g = len(grp)
    if g < 2:
        return {'n': n, 'days': g, 'mean': round(obs_mean, 2), 'ci80': None}

    n_d = grp['n'].values.astype(float)
    s_d = grp['s'].values.astype(float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, g, size=(n_boot, g))
    boot = s_d[idx].sum(axis=1) / n_d[idx].sum(axis=1)
    q10, q90 = np.quantile(boot, [0.10, 0.90])
    return {
        'n': n,
        'days': g,
        'mean': round(obs_mean, 2),
        'ci80': [round(float(q10), 2), round(float(q90), 2)],
    }


def select_skip_map_for_cohort(h1_cohort_df, pnl_col=PRIMARY_COL, check_col=CHECK_COL, min_fires=MIN_H1_FIRES, seed=SEED):
    """Run FIXED H1-only selection rule on a single cohort.

    For each (mm_family, session) with >= min_fires H1 fires, compute H1 mean $/fire
    and 80% day-block CI in STRESS, NEUTRAL, CONTANGO. Mark a regime 'skip' iff
    mean < 0 AND 80% day-block upper bound < 0 (requires >= 2 distinct days).
    """
    skip_map = {}
    evaluations = []
    if len(h1_cohort_df) == 0:
        return skip_map, evaluations

    for (fam, ses), g in h1_cohort_df.groupby(['mm_family', 'session'], sort=True):
        n_total = int(len(g))
        days_total = int(g['session_date'].nunique())
        eligible = n_total >= min_fires
        reg_stats = {}
        skip_regimes = []
        for r_idx, reg in enumerate(REGIMES):
            sub = g[g['vx_regime'] == reg]
            st_live = day_block_mean_ci80(sub, pnl_col, seed=seed + 31 * len(evaluations) + r_idx)
            st_stress = day_block_mean_ci80(sub, check_col, seed=seed + 31 * len(evaluations) + r_idx + 100)
            is_skip = bool(
                eligible
                and st_live['mean'] is not None
                and st_live['ci80'] is not None
                and st_live['mean'] < 0.0
                and st_live['ci80'][1] < 0.0
            )
            if is_skip:
                skip_regimes.append(reg)
            reg_stats[reg] = {
                'n': st_live['n'],
                'days': st_live['days'],
                'mean_LIVE': st_live['mean'],
                'ci80_LIVE': st_live['ci80'],
                'mean_STRESS': st_stress['mean'],
                'ci80_STRESS': st_stress['ci80'],
                'mark_skip': is_skip,
            }

        entry_key = f'{fam}|{ses}'
        if eligible and skip_regimes:
            skip_map[entry_key] = skip_regimes

        evaluations.append({
            'key': entry_key,
            'mm_family': str(fam),
            'session': str(ses),
            'n_h1': n_total,
            'days_h1': days_total,
            'n_unknown_h1': int((g['vx_regime'] == 'UNKNOWN').sum()),
            'eligible_ge20': eligible,
            'regimes': reg_stats,
            'skip_regimes': skip_regimes,
        })

    return skip_map, evaluations


def select_and_freeze_h1(
    sim_path,
    fires_path,
    m_out_path,
    vx_eval_fn=eval_vx_states,
    sim1_exclusions=None,
    seed=SEED,
):
    """Load ONLY H1 fires, apply fixed H1 selection rule, freeze & write M with SHA-256 BEFORE H2 is read."""
    h1_mm, h1_blind = load_clean_mm_window(sim_path, fires_path, H1_START, H1_END, sim1_exclusions=sim1_exclusions)
    assert len(h1_mm) == 0 or (h1_mm['session_date'].astype(str) <= H1_END).all()

    h1_enriched, vx_meta = attach_vx_states(h1_mm, vx_eval_fn=vx_eval_fn)

    cohort_maps = {}
    cohort_evals = {}
    for c_i, coh in enumerate(COHORTS):
        cdf = h1_enriched[h1_enriched['cohort'] == coh]
        smap, evals = select_skip_map_for_cohort(cdf, seed=seed + c_i * 1000)
        cohort_maps[coh] = smap
        cohort_evals[coh] = evals

    frozen_payload = {
        'generatedAt': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
        'h1_window': [H1_START, H1_END],
        'selection_rule': {
            'min_h1_fires': MIN_H1_FIRES,
            'metric': PRIMARY_COL,
            'condition': 'H1 mean < 0 AND 80% day-block CI upper bound < 0 (with >= 2 days in regime)',
            'regimes_evaluated': list(REGIMES),
        },
        'vx_meta': vx_meta,
        'h1_counts': {
            'total_clean_simulable_mm': int(len(h1_enriched)),
            'blind_masked_mm_excluded': int(len(h1_blind)),
            'unknown_vx_h1': int((h1_enriched['vx_regime'] == 'UNKNOWN').sum()) if len(h1_enriched) else 0,
            'by_cohort': {coh: int((h1_enriched['cohort'] == coh).sum()) for coh in COHORTS},
        },
        'M': cohort_maps[COHORT_HEADLINE],
        'M_demoted_excluded': cohort_maps[COHORT_DEMOTED],
        'M_poc_approx': cohort_maps[COHORT_POC],
        'h1_evaluations': cohort_evals,
    }

    os.makedirs(os.path.dirname(os.path.abspath(m_out_path)), exist_ok=True)
    store.atomic_write(m_out_path, lambda t: json.dump(frozen_payload, open(t, 'w'), indent=2))
    raw_bytes = open(m_out_path, 'rb').read()
    m_sha256 = hashlib.sha256(raw_bytes).hexdigest()
    frozen_payload['m_sha256'] = m_sha256
    frozen_payload['m_path'] = m_out_path
    return frozen_payload


def log_explore_look(m_size, m_sha256, ref_suffix=''):
    """Log ONE EXPLORE look via scripts/msm/log_look.mjs with tests = len(M) + 1."""
    tests_count = int(m_size) + 1
    ref = f'{LOOK_FAMILY}{ref_suffix}'
    payload = {
        'family': LOOK_FAMILY,
        'dataWindow': f'H1={H1_START}..{H1_END} selection -> H2={H2_START}..{H2_END} test (clean MARKET_MECHANICS, blind SIM_FORWARD_TEST excluded, sealed {SEALED_START}..{SEALED_END} unread)',
        'kind': 'EXPLORE',
        'tests': tests_count,
        'label': f'J26 clean H1->H2 VX term-structure regime skip map M (|M|={m_size}) + T5 H2 replication on LIVE band (sha256={m_sha256[:12]})',
        'script': 'scripts/fire_sim/vx_regime_clean.py',
        'ref': ref,
        'notes': {'m_size': int(m_size), 't5_tests': 1, 'm_sha256': m_sha256},
    }
    log_js = os.path.join(MAIN_ROOT, 'scripts', 'msm', 'log_look.mjs')
    r = subprocess.run(['node', log_js, json.dumps(payload)], capture_output=True, text=True, cwd=MAIN_ROOT)
    if r.returncode != 0:
        raise RuntimeError(f'log_look.mjs failed: {r.stderr or r.stdout}')
    res = json.loads(r.stdout.strip().splitlines()[-1])
    if res.get('id') is None:
        js = (
            "import { query } from './server/db.js';"
            "const r = await query('SELECT id FROM research_looks WHERE ref = $1', [process.argv[1]]);"
            "console.log(JSON.stringify({ id: r.rows[0]?.id ?? null })); process.exit(0);"
        )
        r_q = subprocess.run(['node', '--input-type=module', '-e', js, ref], capture_output=True, text=True, cwd=MAIN_ROOT)
        if r_q.returncode == 0 and r_q.stdout.strip():
            res['id'] = json.loads(r_q.stdout.strip().splitlines()[-1]).get('id')
    return res['id'], tests_count


def day_block_paired_lift_bootstrap(df, pnl_col, keep_col, n_boot=N_BOOT, seed=SEED):
    """Paired lift per fire (skipped fires count 0 vs taking everything) with day-block 95% CI."""
    n = int(len(df))
    if n == 0:
        return None
    y = df[pnl_col].astype(float).values
    keep = df[keep_col].astype(bool).values
    taken = df[keep]
    skipped = df[~keep]
    days_all = int(df['session_date'].nunique())

    pdiff = np.where(keep, 0.0, -y)
    obs_lift = float(np.mean(pdiff))
    mean_all = float(np.mean(y))
    mean_taken = float(np.mean(y[keep])) if len(taken) > 0 else None
    mean_skipped = float(np.mean(y[~keep])) if len(skipped) > 0 else None

    base_out = {
        'n_all': n,
        'days_all': days_all,
        'n_taken': int(len(taken)),
        'days_taken': int(taken['session_date'].nunique()),
        'n_skipped': int(len(skipped)),
        'days_skipped': int(skipped['session_date'].nunique()),
        'n_unknown': int((df['vx_regime'] == 'UNKNOWN').sum()),
        'mean_all': round(mean_all, 2),
        'mean_taken': round(mean_taken, 2) if mean_taken is not None else None,
        'mean_skipped': round(mean_skipped, 2) if mean_skipped is not None else None,
        'total_all': round(float(np.sum(y)), 2),
        'total_taken': round(float(np.sum(y[keep])), 2) if len(taken) else 0.0,
        'total_skipped': round(float(np.sum(y[~keep])), 2) if len(skipped) else 0.0,
        'paired_lift': round(obs_lift, 2),
        'ci95': None,
        'p_one_sided': None,
        'boot_dist': None,
    }
    if days_all < 2 or len(skipped) == 0:
        return base_out

    grp = pd.DataFrame({
        'd': df['session_date'].values,
        'pdiff': pdiff,
    }).groupby('d', sort=True).agg(n=('pdiff', 'size'), s=('pdiff', 'sum'))

    g = len(grp)
    n_d = grp['n'].values.astype(float)
    s_d = grp['s'].values.astype(float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, g, size=(n_boot, g))
    boot = s_d[idx].sum(axis=1) / n_d[idx].sum(axis=1)
    q025, q975 = np.quantile(boot, [0.025, 0.975])
    p_one = float((np.sum(boot <= 0.0) + 1.0) / (n_boot + 1.0))

    base_out['ci95'] = [round(float(q025), 2), round(float(q975), 2)]
    base_out['p_one_sided'] = round(p_one, 5)
    base_out['boot_dist'] = boot
    return base_out


def top_k_day_share(df, pnl_col, keep_col, top_k=5):
    """Top-5-day share of taken P&L and of gated-minus-all paired delta (None when total <= 0)."""
    if len(df) == 0:
        return {'top5_share_taken_total': None, 'top5_share_delta': None}
    y = df[pnl_col].astype(float).values
    keep = df[keep_col].astype(bool).values

    taken_df = df[keep]
    if len(taken_df) > 0:
        daily_taken = taken_df.groupby('session_date', sort=True)[pnl_col].sum().sort_values(ascending=False)
        tot_t = float(daily_taken.sum())
        share_taken = round(float(daily_taken.iloc[:top_k].sum()) / tot_t, 4) if tot_t > 0 else None
    else:
        share_taken = None

    pdiff = pd.Series(np.where(keep, 0.0, -y), index=df.index)
    daily_delta = pdiff.groupby(df['session_date']).sum().sort_values(ascending=False)
    tot_d = float(daily_delta.sum())
    share_delta = round(float(daily_delta.iloc[:top_k].sum()) / tot_d, 4) if tot_d > 0 else None
    return {'top5_share_taken_total': share_taken, 'top5_share_delta': share_delta}


def run_dayblock_random_skip_placebo(df, pnl_col, k_skip, n_draws=N_PLACEBO, seed=SEED):
    """cv-007 day-block placebo: pick k_skip skipped fires at random days within this family x session.

    Shuffles distinct H2 session_dates and accumulates full days until reaching k_skip
    (sampling the exact remainder on the boundary day without replacement), preserving
    day-level clustering while matching the exact number of skipped fires k_skip.
    """
    n = int(len(df))
    if n == 0 or k_skip <= 0 or k_skip >= n:
        return None
    y = df[pnl_col].astype(float).values
    day_groups = [grp.values for _, grp in df.groupby('session_date', sort=True)[pnl_col]]
    g = len(day_groups)
    rng = np.random.default_rng(seed)
    draws = np.empty(n_draws, dtype=float)

    for b in range(n_draws):
        perm = rng.permutation(g)
        rem = int(k_skip)
        skip_sum = 0.0
        for idx_d in perm:
            if rem <= 0:
                break
            arr = day_groups[int(idx_d)]
            m = len(arr)
            if m <= rem:
                skip_sum += float(np.sum(arr))
                rem -= m
            else:
                chosen = rng.choice(m, size=rem, replace=False)
                skip_sum += float(np.sum(arr[chosen]))
                rem = 0
        draws[b] = (-skip_sum) / n

    pm = float(np.mean(draws))
    psd = float(np.std(draws, ddof=1)) if len(draws) > 1 else 0.0
    p95 = float(np.quantile(draws, 0.95))
    return {
        'n_draws': int(n_draws),
        'k_skip': int(k_skip),
        'placebo_mean': round(pm, 2),
        'placebo_sd': round(psd, 2),
        'placebo_p95': round(p95, 2),
        'placebo_mean_plus_2sd': round(pm + 2.0 * psd, 2),
        '_draws': draws,
    }


def evaluate_h2_cohort(h2_cohort_df, skip_map, pnl_col=PRIMARY_COL, check_col=CHECK_COL, seed=SEED):
    """Test frozen skip_map M on H2 for a single cohort, applying Holm across |M| entries."""
    entries = []
    for idx_e, (entry_key, skip_regimes) in enumerate(sorted(skip_map.items())):
        fam, ses = entry_key.split('|', 1)
        sub = h2_cohort_df[(h2_cohort_df['mm_family'] == fam) & (h2_cohort_df['session'] == ses)].copy()
        if len(sub) == 0:
            entries.append({
                'key': entry_key,
                'mm_family': fam,
                'session': ses,
                'skip_regimes': skip_regimes,
                'n_all': 0,
                'days_all': 0,
                'survives': False,
                'reason': 'NO_H2_FIRES',
            })
            continue

        sub['_keep'] = ~sub['vx_regime'].isin(skip_regimes)
        res_live = day_block_paired_lift_bootstrap(sub, pnl_col, '_keep', seed=seed + idx_e * 13)
        res_stress = day_block_paired_lift_bootstrap(sub, check_col, '_keep', seed=seed + idx_e * 13 + 500)
        t5_share = top_k_day_share(sub, pnl_col, '_keep')

        k_skip = res_live['n_skipped']
        pl = run_dayblock_random_skip_placebo(sub, pnl_col, k_skip, seed=seed + idx_e * 13 + 900)
        pl_pub = None
        beats_p95 = False
        beats_2sd = False
        if pl is not None:
            draws = pl.pop('_draws')
            obs_l = res_live['paired_lift']
            emp_p = float((np.sum(draws >= obs_l) + 1.0) / (len(draws) + 1.0))
            beats_p95 = bool(obs_l > pl['placebo_p95'])
            beats_2sd = bool(obs_l > pl['placebo_mean_plus_2sd'])
            pl['empirical_p'] = round(emp_p, 4)
            pl['beats_p95'] = beats_p95
            pl['beats_2sd'] = beats_2sd
            pl_pub = pl

        entries.append({
            'key': entry_key,
            'mm_family': fam,
            'session': ses,
            'skip_regimes': skip_regimes,
            'live': res_live,
            'stress_check': {k: v for k, v in (res_stress or {}).items() if k != 'boot_dist'},
            'top5_day_share': t5_share,
            'placebo_cv007': pl_pub,
            'beats_placebo_p95': beats_p95,
            'beats_placebo_2sd': beats_2sd,
        })

    # Apply Holm across entries in M that were testable (m = len(skip_map), using p=1.0 for any untestable entry)
    m = len(entries)
    sortable = []
    for idx_e, ent in enumerate(entries):
        p_raw = ((ent.get('live') or {}).get('p_one_sided'))
        sortable.append((idx_e, float(p_raw) if p_raw is not None else 1.0))
    sortable.sort(key=lambda x: x[1])

    running_max = 0.0
    for rank, (idx_e, p_raw) in enumerate(sortable):
        mult = m - rank
        p_holm = min(1.0, max(running_max, mult * p_raw))
        running_max = p_holm
        ent = entries[idx_e]
        live = ent.get('live') or {}
        bdist = live.pop('boot_dist', None) if isinstance(live, dict) else None

        alpha_adj = ALPHA_ONE_SIDED / mult
        holm_lb = round(float(np.quantile(bdist, alpha_adj)), 2) if (bdist is not None and len(bdist) > 0) else None
        lift_val = live.get('paired_lift')
        survives = bool(
            lift_val is not None
            and lift_val > 0.0
            and holm_lb is not None
            and holm_lb > 0.0
            and p_holm < ALPHA_ONE_SIDED
            and ent.get('beats_placebo_p95') is True
        )
        ent['holm'] = {
            'm': m,
            'rank': rank + 1,
            'mult': mult,
            'alpha_adj': round(alpha_adj, 6),
            'p_one_sided_raw': round(p_raw, 5),
            'p_one_sided_holm': round(p_holm, 5),
            'holm_95_lb': holm_lb,
        }
        ent['survives'] = survives

    # Also build baseline summary across all H2 (family, session) in this cohort
    baseline_rows = []
    if len(h2_cohort_df) > 0:
        for (fam, ses), g in h2_cohort_df.groupby(['mm_family', 'session'], sort=True):
            entry_key = f'{fam}|{ses}'
            row = {
                'key': entry_key,
                'mm_family': str(fam),
                'session': str(ses),
                'in_M': entry_key in skip_map,
                'skip_regimes': skip_map.get(entry_key, []),
                'n': int(len(g)),
                'days': int(g['session_date'].nunique()),
                'mean_LIVE': round(float(g[pnl_col].mean()), 2),
                'total_LIVE': round(float(g[pnl_col].sum()), 2),
                'mean_STRESS': round(float(g[check_col].mean()), 2),
                'regimes_n': {r: int((g['vx_regime'] == r).sum()) for r in (*REGIMES, 'UNKNOWN')},
            }
            baseline_rows.append(row)

    # Pooled M summary (taking all fires belonging to any entry in M)
    pooled_m = None
    if len(skip_map) > 0 and len(h2_cohort_df) > 0:
        m_mask = h2_cohort_df.apply(lambda r: f"{r['mm_family']}|{r['session']}" in skip_map, axis=1)
        m_df = h2_cohort_df[m_mask].copy()
        if len(m_df) > 0:
            m_df['_keep'] = m_df.apply(
                lambda r: r['vx_regime'] not in skip_map[f"{r['mm_family']}|{r['session']}"], axis=1
            )
            p_live = day_block_paired_lift_bootstrap(m_df, pnl_col, '_keep', seed=seed + 7777)
            if p_live is not None:
                p_live.pop('boot_dist', None)
            p_stress = day_block_paired_lift_bootstrap(m_df, check_col, '_keep', seed=seed + 7778)
            if p_stress is not None:
                p_stress.pop('boot_dist', None)
            pooled_m = {
                'live': p_live,
                'stress_check': p_stress,
                'top5_day_share': top_k_day_share(m_df, pnl_col, '_keep'),
            }

    return {
        'm_size': len(skip_map),
        'entries': entries,
        'survivors': [e['key'] for e in entries if e.get('survives')],
        'pooled_across_M': pooled_m,
        'h2_baseline_by_family_session': baseline_rows,
    }


def _day_block_diff_bootstrap(df_a, df_b, val_col, n_boot=N_BOOT, seed=SEED):
    """Day-block bootstrap of mean(A) - mean(B)."""
    n_a, n_b = len(df_a), len(df_b)
    if n_a == 0 or n_b == 0:
        return None
    m_a = float(df_a[val_col].mean())
    m_b = float(df_b[val_col].mean())
    obs = m_a - m_b

    ga = df_a.groupby('session_date', sort=True)[val_col].agg(['count', 'sum'])
    gb = df_b.groupby('session_date', sort=True)[val_col].agg(['count', 'sum'])
    all_days = sorted(set(ga.index) | set(gb.index))
    g = len(all_days)
    if g < 2:
        return {'n_a': n_a, 'n_b': n_b, 'days': g, 'mean_a': round(m_a, 2), 'mean_b': round(m_b, 2), 'diff': round(obs, 2)}

    na_d = np.array([float(ga.loc[d, 'count']) if d in ga.index else 0.0 for d in all_days])
    sa_d = np.array([float(ga.loc[d, 'sum']) if d in ga.index else 0.0 for d in all_days])
    nb_d = np.array([float(gb.loc[d, 'count']) if d in gb.index else 0.0 for d in all_days])
    sb_d = np.array([float(gb.loc[d, 'sum']) if d in gb.index else 0.0 for d in all_days])

    rng = np.random.default_rng(seed)
    idx = rng.integers(0, g, size=(n_boot, g))
    ca = na_d[idx].sum(axis=1)
    cb = nb_d[idx].sum(axis=1)
    valid = (ca > 0) & (cb > 0)
    boot = (sa_d[idx][valid].sum(axis=1) / ca[valid]) - (sb_d[idx][valid].sum(axis=1) / cb[valid])
    q025, q975 = np.quantile(boot, [0.025, 0.975])
    p_one = float((np.sum(boot <= 0.0) + 1.0) / (len(boot) + 1.0))
    p_two = min(1.0, 2.0 * min(
        float((np.sum(boot <= 0.0) + 1.0) / (len(boot) + 1.0)),
        float((np.sum(boot >= 0.0) + 1.0) / (len(boot) + 1.0)),
    ))
    return {
        'n_a': int(n_a),
        'n_b': int(n_b),
        'days': int(g),
        'mean_high_vx1': round(m_a, 2),
        'mean_low_vx1': round(m_b, 2),
        'diff': round(obs, 2),
        'ci95': [round(float(q025), 2), round(float(q975), 2)],
        'p_one_sided': round(p_one, 5),
        'p_two_sided': round(p_two, 5),
    }


def evaluate_t5_h2(minutes_path, vx_eval_fn=eval_vx_states, seed=SEED):
    """T5 replication on H2 only (2026-10-13..2026-11-20): delayed VX1 vs next-30-min NQ range beyond ATR15."""
    mn = pd.read_parquet(
        minutes_path,
        columns=['date', 'sec', 'o', 'h', 'l', 'c'],
        filters=[('date', '>=', POST_SEAL_MIN), ('date', '<=', H2_END)],
    )
    mn['date'] = mn['date'].astype(str)
    assert_no_sealed(mn['date'], label='NQ_minutes_T5')
    mn = mn.sort_values(['date', 'sec']).reset_index(drop=True)

    # Compute strictly causal ATR15 from 15 closed 1m bars strictly BEFORE bar i (i-15..i-1)
    # and causal rolling 10-session median of ATR15 on 5-min samples strictly < i
    o = mn['o'].values.astype(float)
    h = mn['h'].values.astype(float)
    l = mn['l'].values.astype(float)
    c = mn['c'].values.astype(float)
    sec = mn['sec'].values.astype(int)
    dates = mn['date'].values
    n = len(mn)

    prev_c = np.empty(n, dtype=float)
    prev_c[0] = o[0]
    prev_c[1:] = c[:-1]
    tr = np.maximum(h - l, np.maximum(np.abs(h - prev_c), np.abs(l - prev_c)))

    # Convert date + sec to UTC epoch sec for gap check
    open_cache = {}
    utc_s = np.empty(n, dtype=np.int64)
    for i in range(n):
        d = str(dates[i])
        if d not in open_cache:
            open_cache[d] = int(store.session_open_utc_us(d) // 1_000_000)
        utc_s[i] = open_cache[d] + int(sec[i])

    # Causal ATR15 available AT start of bar i uses closed bars [i-15 .. i-1]
    tr_csum = np.concatenate(([0.0], np.cumsum(tr)))
    atr15_before = np.zeros(n, dtype=float)
    atr15_before[15:] = (tr_csum[15:n] - tr_csum[0:n - 15]) / 15.0

    # Causal rolling 10-day median (~10 * 276 5-min slots = 2760 samples) strictly < i
    from collections import deque
    atr_win = deque(maxlen=2760)
    atr_med_before = np.zeros(n, dtype=float)
    cur_med = 0.0
    for i in range(15, n):
        if len(atr_win) >= 60 and (i % 5 == 0):
            cur_med = float(np.median(atr_win))
        atr_med_before[i] = cur_med
        if i % 5 == 0 and atr15_before[i] > 0:
            atr_win.append(atr15_before[i])

    # Collect H2 RTH 15-min checkpoints: 09:45..15:00 ET (sec 56700..75600, sec % 900 == 0)
    # Require >= 15 closed RTH bars immediately before? 09:45 is sec 56700 = 09:30 (55800) + 900 -> 15 bars
    open_dt_cache = {}
    checkpoints = []
    for i in range(15, n - 30):
        d = str(dates[i])
        if d < H2_START or d > H2_END:
            continue
        s_i = int(sec[i])
        if s_i < 56700 or s_i > 75600 or (s_i % 900) != 0:
            continue
        if atr15_before[i] <= 0 or atr_med_before[i] <= 0:
            continue
        # Verify contiguous 30-min forward window within same RTH session (no gap > 120s)
        if str(dates[i + 29]) != d or int(sec[i + 29]) >= 79200:
            continue
        if (utc_s[i + 29] - utc_s[i]) > 31 * 60:
            continue

        if d not in open_dt_cache:
            open_dt_cache[d] = datetime.datetime.fromtimestamp(open_cache[d], tz=store.ET)
        ts_et = (open_dt_cache[d] + datetime.timedelta(seconds=s_i)).strftime('%Y-%m-%d %H:%M:%S')
        fwd_range = float(np.max(h[i:i + 30]) - np.min(l[i:i + 30]))
        checkpoints.append({
            'id': i,
            'session_date': d,
            'fired_at': ts_et,
            'atr15': float(atr15_before[i]),
            'atr_ratio': float(atr15_before[i] / atr_med_before[i]),
            'next_30m_range': fwd_range,
        })

    cp_df = pd.DataFrame(checkpoints)
    if len(cp_df) == 0:
        return {'n_checkpoints': 0}

    cp_vx, _ = vx_eval_fn(cp_df[['id', 'fired_at']])
    cp = cp_df.merge(cp_vx, on='id', how='inner')
    cp = cp[(cp['vx_regime'] != 'UNKNOWN') & cp['vx1'].notna() & cp['vx1_p33'].notna() & cp['vx1_p67'].notna()].copy()
    cp['vx_high'] = cp['vx1'] >= cp['vx1_p67']
    cp['vx_low'] = cp['vx1'] <= cp['vx1_p33']

    overall = _day_block_diff_bootstrap(
        cp[cp['vx_high']], cp[cp['vx_low']], 'next_30m_range', seed=seed + 4000,
    )

    def _bucket_eval(col_name, seed_off):
        t1, t2 = np.quantile(cp[col_name].values, [1.0 / 3.0, 2.0 / 3.0])
        buckets = {}
        for b_name, mask in (
            ('Low_ATR', cp[col_name] <= t1),
            ('Mid_ATR', (cp[col_name] > t1) & (cp[col_name] <= t2)),
            ('High_ATR', cp[col_name] > t2),
        ):
            sub = cp[mask]
            buckets[b_name] = _day_block_diff_bootstrap(
                sub[sub['vx_high']], sub[sub['vx_low']], 'next_30m_range', seed=seed + seed_off,
            )
            seed_off += 1
        return {'terciles': [round(float(t1), 3), round(float(t2), 3)], 'buckets': buckets}

    return {
        'window': [H2_START, H2_END],
        'n_checkpoints': int(len(cp)),
        'days': int(cp['session_date'].nunique()),
        'overall_vx1_high_vs_low': overall,
        'matched_atr_ratio': _bucket_eval('atr_ratio', 4100),
        'matched_raw_atr15': _bucket_eval('atr15', 4200),
    }


def run_pipeline(
    sim_path,
    fires_path,
    minutes_path,
    m_frozen_path,
    out_json_path,
    out_md_path,
    vx_eval_fn=eval_vx_states,
    sim1_exclusions=None,
    require_look=True,
    load_h2_fn=load_clean_mm_window,
    t5_fn=evaluate_t5_h2,
):
    """Strict 3-stage pipeline:
    1) Select & freeze M on H1 ONLY -> write m_frozen_path & print M + sha256.
    2) Log ONE EXPLORE look (tests = len(M) + 1) BEFORE reading H2.
    3) Load H2 outcomes, evaluate M with Holm + day-block placebo, and replicate T5 on H2.
    """
    # Stage 1: H1 only
    frozen = select_and_freeze_h1(
        sim_path=sim_path,
        fires_path=fires_path,
        m_out_path=m_frozen_path,
        vx_eval_fn=vx_eval_fn,
        sim1_exclusions=sim1_exclusions,
    )
    m_headline = frozen['M']
    m_sha256 = frozen['m_sha256']
    print(f'FROZEN M (H1-only, sha256={m_sha256}): {json.dumps(m_headline)}', flush=True)
    print(f'FROZEN M_demoted: {json.dumps(frozen["M_demoted_excluded"])}', flush=True)
    print(f'FROZEN M_poc: {json.dumps(frozen["M_poc_approx"])}', flush=True)

    # Stage 2: Log ONE EXPLORE look BEFORE loading any H2 outcome
    if require_look:
        look_id, tests_logged = log_explore_look(len(m_headline), m_sha256)
    else:
        look_id, tests_logged = None, len(m_headline) + 1
    print(f'EXPLORE look logged: id={look_id}, tests={tests_logged}', flush=True)

    # Stage 3: Load H2 ONLY AFTER M is written & logged
    h2_mm, h2_blind = load_h2_fn(sim_path, fires_path, H2_START, H2_END, sim1_exclusions=sim1_exclusions)
    assert len(h2_mm) == 0 or (h2_mm['session_date'].astype(str) >= H2_START).all()
    h2_enriched, _ = attach_vx_states(h2_mm, vx_eval_fn=vx_eval_fn)

    h2_results = {}
    for c_i, (coh, smap) in enumerate((
        (COHORT_HEADLINE, frozen['M']),
        (COHORT_DEMOTED, frozen['M_demoted_excluded']),
        (COHORT_POC, frozen['M_poc_approx']),
    )):
        cdf = h2_enriched[h2_enriched['cohort'] == coh].copy()
        h2_results[coh] = evaluate_h2_cohort(cdf, smap, seed=SEED + (c_i + 1) * 1000)

    # Also build session-separated (RTH vs GLOBEX) views for Headline H2
    headline_by_session = {}
    for ses in ('RTH', 'GLOBEX'):
        ses_map = {k: v for k, v in frozen['M'].items() if k.endswith(f'|{ses}')}
        ses_ents = [e for e in h2_results[COHORT_HEADLINE]['entries'] if e['session'] == ses]
        ses_base = [r for r in h2_results[COHORT_HEADLINE]['h2_baseline_by_family_session'] if r['session'] == ses]
        headline_by_session[ses] = {
            'm_entries': len(ses_map),
            'entries': ses_ents,
            'survivors': [e['key'] for e in ses_ents if e.get('survives')],
            'h2_baseline': ses_base,
        }

    # T5 replication on H2 only
    t5_h2 = t5_fn(minutes_path, vx_eval_fn=vx_eval_fn, seed=SEED)

    # Proposed Sim1 gates (one line per surviving headline entry)
    proposed_sim1_gates = []
    for e in h2_results[COHORT_HEADLINE]['entries']:
        if e.get('survives'):
            proposed_sim1_gates.append(
                f"{e['mm_family']} | {e['session']} | skip={','.join(e['skip_regimes'])}"
            )

    payload = {
        'generatedAt': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
        'look': {
            'id': look_id,
            'family': LOOK_FAMILY,
            'kind': 'EXPLORE',
            'tests': tests_logged,
            'formula': f'|M_headline| + 1 (T5) = {len(m_headline)} + 1',
        },
        'windows': {
            'H1_selection': [H1_START, H1_END],
            'H2_test': [H2_START, H2_END],
            'sealed_unread': [SEALED_START, SEALED_END],
        },
        'vx_reader': 'server/services/vxTermStructure.js (VxTermStructureStore: 15m causal delay, rolling 20 prior sessions P33/P67)',
        'vx_meta': frozen['vx_meta'],
        'frozen_M_file': m_frozen_path,
        'frozen_M_sha256': m_sha256,
        'M': frozen['M'],
        'M_demoted_excluded': frozen['M_demoted_excluded'],
        'M_poc_approx': frozen['M_poc_approx'],
        'h1_counts': frozen['h1_counts'],
        'h2_counts': {
            'total_clean_simulable_mm': int(len(h2_enriched)),
            'blind_masked_mm_excluded': int(len(h2_blind)),
            'unknown_vx_h2': int((h2_enriched['vx_regime'] == 'UNKNOWN').sum()) if len(h2_enriched) else 0,
            'by_cohort': {coh: int((h2_enriched['cohort'] == coh).sum()) for coh in COHORTS},
        },
        'h1_evaluations': frozen['h1_evaluations'],
        'h2_results': h2_results,
        'headline_by_session': headline_by_session,
        't5_h2': t5_h2,
        'proposed_sim1_gates': proposed_sim1_gates,
    }

    if out_json_path:
        os.makedirs(os.path.dirname(os.path.abspath(out_json_path)), exist_ok=True)
        store.atomic_write(out_json_path, lambda t: json.dump(payload, open(t, 'w'), indent=2))
    md_text = format_markdown_report(payload)
    if out_md_path:
        os.makedirs(os.path.dirname(os.path.abspath(out_md_path)), exist_ok=True)
        store.atomic_write(out_md_path, lambda t: open(t, 'w').write(md_text))
    return payload, md_text


def _fmt_ci(ci):
    return f"[{ci[0]:+.2f}, {ci[1]:+.2f}]" if ci else '-'


def _fmt_h1_table(evals, title):
    lines = [
        f'### {title}',
        '',
        '| Family | Session | H1 n (days) | Eligible (>=20) | STRESS (n/d, LIVE mean, 80% CI) | NEUTRAL (n/d, LIVE mean, 80% CI) | CONTANGO (n/d, LIVE mean, 80% CI) | Frozen Skip |',
        '|---|---|---|---|---|---|---|---|',
    ]
    for ev in evals:
        regs = {}
        for r in REGIMES:
            rs = ev['regimes'][r]
            if rs['n'] == 0:
                regs[r] = '0'
            else:
                mk = ' **SKIP**' if rs['mark_skip'] else ''
                regs[r] = f"{rs['n']}/{rs['days']}d: {rs['mean_LIVE']:+.2f} {_fmt_ci(rs['ci80_LIVE'])}{mk}"
        sk = ','.join(ev['skip_regimes']) if ev['skip_regimes'] else '-'
        lines.append(
            f"| {ev['mm_family']} | {ev['session']} | {ev['n_h1']} ({ev['days_h1']}d) | {'YES' if ev['eligible_ge20'] else 'no'} | {regs['STRESS']} | {regs['NEUTRAL']} | {regs['CONTANGO']} | {sk} |"
        )
    lines.append('')
    return '\n'.join(lines)


def _fmt_h2_table(coh_res, title):
    entries = coh_res.get('entries') or []
    lines = [f'### {title} (|M|={coh_res.get("m_size", 0)})', '']
    if not entries:
        lines.append('_No entries selected on H1 (M is empty)._\n')
        return '\n'.join(lines)

    lines.extend([
        '| Family | Session | Skip Regimes | H2 All (n, d, LIVE $/fire) | Taken (n, d, $/fire) | Skipped (n, d, $/fire) | Paired Lift [95% CI] | Holm p (raw) | Holm 95% LB | Placebo Mean+/-SD (p95, emp p) | STRESS Check Lift | Top-5 Share (Taken / Delta) | Survives? |',
        '|---|---|---|---|---|---|---|---|---|---|---|---|---|',
    ])
    for e in entries:
        lv = e.get('live')
        if not lv:
            lines.append(f"| {e['mm_family']} | {e['session']} | {','.join(e['skip_regimes'])} | 0 | - | - | - | - | - | - | - | - | NO |")
            continue
        sc = e.get('stress_check') or {}
        hm = e.get('holm') or {}
        pl = e.get('placebo_cv007') or {}
        t5 = e.get('top5_day_share') or {}
        all_s = f"{lv['n_all']} ({lv['days_all']}d): {lv['mean_all']:+.2f}"
        tak_s = f"{lv['n_taken']} ({lv['days_taken']}d): {lv['mean_taken']:+.2f}" if lv['mean_taken'] is not None else f"{lv['n_taken']}: -"
        skp_s = f"{lv['n_skipped']} ({lv['days_skipped']}d): {lv['mean_skipped']:+.2f}" if lv['mean_skipped'] is not None else f"{lv['n_skipped']}: -"
        lift_s = f"{lv['paired_lift']:+.2f} {_fmt_ci(lv['ci95'])}"
        hp_s = f"{hm.get('p_one_sided_holm')} ({hm.get('p_one_sided_raw')})"
        hlb_s = f"{hm.get('holm_95_lb'):+.2f}" if hm.get('holm_95_lb') is not None else '-'
        pl_s = f"{pl.get('placebo_mean', 0):+.2f}+/-{pl.get('placebo_sd', 0):.2f} (p95={pl.get('placebo_p95', 0):+.2f}, p={pl.get('empirical_p', 1):.3f})" if pl else '-'
        sc_s = f"{sc.get('paired_lift'):+.2f}" if sc.get('paired_lift') is not None else '-'
        t5_t = f"{t5['top5_share_taken_total']*100:.1f}%" if t5.get('top5_share_taken_total') is not None else 'n/a'
        t5_d = f"{t5['top5_share_delta']*100:.1f}%" if t5.get('top5_share_delta') is not None else 'n/a'
        surv = '**YES**' if e.get('survives') else 'NO'
        lines.append(
            f"| {e['mm_family']} | {e['session']} | {','.join(e['skip_regimes'])} | {all_s} | {tak_s} | {skp_s} | {lift_s} | {hp_s} | {hlb_s} | {pl_s} | {sc_s} | {t5_t} / {t5_d} | {surv} |"
        )
    lines.append('')
    return '\n'.join(lines)


def format_markdown_report(payload):
    lines = [
        '# J26: Clean H1 -> H2 VX Term-Structure Regime Re-Test (MARKET_MECHANICS)',
        '',
        f"- **Look ID:** `{payload['look']['id']}` (`{payload['look']['family']}`, `EXPLORE`, `tests={payload['look']['tests']}` = `{payload['look']['formula']}`)",
        f"- **Windows:** `H1={payload['windows']['H1_selection']}` (selection), `H2={payload['windows']['H2_test']}` (test); sealed `{payload['windows']['sealed_unread']}` unread",
        f"- **VX Reader:** `{payload['vx_reader']}`",
        f"- **Frozen M File & SHA-256:** `{payload['frozen_M_file']}` (`{payload['frozen_M_sha256']}`)",
        f"- **Population H1 / H2:** H1 clean simulable MM `{payload['h1_counts']['total_clean_simulable_mm']}` (blind excluded `{payload['h1_counts']['blind_masked_mm_excluded']}`, UNKNOWN VX `{payload['h1_counts']['unknown_vx_h1']}`); H2 clean simulable MM `{payload['h2_counts']['total_clean_simulable_mm']}` (blind excluded `{payload['h2_counts']['blind_masked_mm_excluded']}`, UNKNOWN VX `{payload['h2_counts']['unknown_vx_h2']}`)",
        f"- **Frozen Headline M:** `{json.dumps(payload['M'])}`",
        f"- **Surviving Headline Rules:** `{payload['h2_results'][COHORT_HEADLINE]['survivors']}`",
        '',
        '## Proposed Sim1 Gates (Surviving Headline Rules Only)',
        '',
    ]
    if payload['proposed_sim1_gates']:
        for g in payload['proposed_sim1_gates']:
            lines.append(f'- `{g}`')
    else:
        lines.append('- _None (no headline family x session rule survived H2 + Holm + cv-007 placebo)._')
    lines.append('')

    lines.append('## H1 Selection Tables (2026-07-09..2026-10-10, LIVE Band)')
    lines.append('')
    lines.append(_fmt_h1_table(payload['h1_evaluations'][COHORT_HEADLINE], 'Headline (Sim1-Active, ex-POC)'))
    lines.append(_fmt_h1_table(payload['h1_evaluations'][COHORT_DEMOTED], 'Demoted / Sim1-Excluded (ex-POC, separate)'))
    lines.append(_fmt_h1_table(payload['h1_evaluations'][COHORT_POC], 'POC_ROTATION_JOIN (APPROXIMATE, separate)'))

    lines.append('## H2 Test Tables (2026-10-13..2026-11-20, LIVE Band + STRESS Check)')
    lines.append('')
    for ses in ('RTH', 'GLOBEX'):
        ses_ents = payload['headline_by_session'][ses]['entries']
        ses_res = {'m_size': len(ses_ents), 'entries': ses_ents}
        lines.append(_fmt_h2_table(ses_res, f'Headline Sim1-Active — {ses} (Holm applied across all |M|={len(payload["M"])} headline entries)'))
    lines.append(_fmt_h2_table(payload['h2_results'][COHORT_DEMOTED], 'Demoted / Sim1-Excluded (ex-POC, separate)'))
    lines.append(_fmt_h2_table(payload['h2_results'][COHORT_POC], 'POC_ROTATION_JOIN (APPROXIMATE, separate)'))

    t5 = payload['t5_h2']
    lines.append('## T5 Replication on H2 Only (Delayed VX1 -> Next 30m NQ Range Beyond ATR15)')
    lines.append('')
    if t5.get('n_checkpoints', 0) > 0:
        ov = t5['overall_vx1_high_vs_low']
        lines.append(f"- **H2 RTH Checkpoints:** `n={t5['n_checkpoints']}` across `{t5['days']}` days (`09:45..15:00 ET` 15m grid)")
        lines.append(f"- **Overall VX1 >= P67 vs <= P33:** `{ov['mean_high_vx1']} pt` vs `{ov['mean_low_vx1']} pt` -> diff **`{ov['diff']:+.2f} pt`** (`95% CI { _fmt_ci(ov.get('ci95')) }`, `p_one={ov.get('p_one_sided')}`, `p_two={ov.get('p_two_sided')}`)")
        for label, key in (('Matched ATR-Ratio Terciles', 'matched_atr_ratio'), ('Matched Raw ATR15 Terciles', 'matched_raw_atr15')):
            lines.append(f"- **{label}** (`terciles={t5[key]['terciles']}`):")
            for b_name in ('Low_ATR', 'Mid_ATR', 'High_ATR'):
                b = t5[key]['buckets'].get(b_name) or {}
                lines.append(f"  - `{b_name}`: `n_hi={b.get('n_a')}`, `n_lo={b.get('n_b')}`, `{b.get('mean_high_vx1')} pt` vs `{b.get('mean_low_vx1')} pt` -> **`{b.get('diff'):+.2f} pt`** (`95% CI {_fmt_ci(b.get('ci95'))}`, `p_one={b.get('p_one_sided')}`)")
    lines.append('')
    return '\n'.join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sim', default=os.path.join(DATA_ROOT, 'scratch', 'fire_sim', 'fire_sim_outcomes.parquet'))
    ap.add_argument('--fires', default=os.path.join(DATA_ROOT, 'scratch', 'fire_sim', 'fires.parquet'))
    ap.add_argument('--minutes', default=os.path.join(DATA_ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'))
    ap.add_argument('--frozen-m', default=os.path.join(DATA_ROOT, 'scratch', 'fire_sim', 'vx_regime_clean_frozen_M.json'))
    ap.add_argument('--out-json', default=os.path.join(DATA_ROOT, 'scratch', 'fire_sim', 'vx_regime_clean.json'))
    ap.add_argument('--out-md', default=os.path.join(DATA_ROOT, 'scratch', 'fire_sim', 'vx_regime_clean.md'))
    ap.add_argument('--no-log-look', action='store_true')
    args = ap.parse_args()

    payload, _ = run_pipeline(
        sim_path=args.sim,
        fires_path=args.fires,
        minutes_path=args.minutes,
        m_frozen_path=args.frozen_m,
        out_json_path=args.out_json,
        out_md_path=args.out_md,
        require_look=not args.no_log_look,
    )
    print(f"Wrote {args.out_json} and {args.out_md}; look_id={payload['look']['id']}, survivors={payload['h2_results'][COHORT_HEADLINE]['survivors']}")


if __name__ == '__main__':
    main()
