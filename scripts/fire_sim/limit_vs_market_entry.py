"""EXPLORE study: Passive LIMIT entry at setup level (L1, L2 5m-cancel) vs MARKET at live lag (M0).

Context:
  - claim live_band_board_headline_20261123 (MARKET_MECHANICS -$2,222 LIVE vs +$7,665 15s REALISTIC)
  - claim fire_sim_delay_sensitivity_20261122 (15-45s unreachable for bar-detected setups)
  - Question: does a resting LIMIT at the setup's own entry level beat a MARKET entry at the
    family's frozen live lag, after counting missed fills as $0?

Population:
  - Clean MARKET-entry MARKET_MECHANICS fires (orderSweep.js wantsMarketEntry),
    session_date in 2026-07-09..2026-11-20.
  - Filters: is_cluster_primary, pass_real, create_lag_min <= 5, valid_geometry,
    non-cv051 flood, blind SIM_FORWARD_TEST rows EXCLUDED, sim_exit_model in SIMULABLE_MODELS.
  - Headline = types still trading on Sim1 (demoted / Sim1-excluded ex-POC, and POC_ROTATION_JOIN
    [APPROXIMATE] reported separately).
  - RTH and Globex reported separately + pooled.
  - Sealed window 2025-05-17..2026-06-14 NEVER read (asserted).

Arms (FIXED before outcomes):
  - M0: MARKET at the live lag (dollars_LIVE as stored; baseline).
  - L1: LIMIT at setup entry level (entry_zone_low for longs / entry_zone_high for shorts,
        cf. fire_sim._resolve_entry scripts/msm/fire_sim.py:40-78), placed at
        fired_at + live_lag_frozen_20261122.json family/source p50 delay, resting until FIRST of:
        conservative 1-tick trade-through fill, stop level traded (cancel, $0), or setup expiry ($0).
        Post-fill: setup's designed stop / target / expiry from the fill (limit price).
  - L2: Same as L1, but cancel after 5 minutes (300 s from order placement) if unfilled ($0).

Look logging:
  - FIRST logs ONE EXPLORE look via scripts/msm/log_look.mjs
    (family='limit_vs_market_entry_explore_20261123', kind='EXPLORE', tests=m)
    where m = 2 * (number of headline families with >= 20 fires in BOTH H1 and H2),
    determined strictly from outcome-blind fire metadata BEFORE reading any outcomes.

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/limit_vs_market_entry.py
"""
import os
import sys
import json
import time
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
    if os.path.exists(os.path.join(ROOT, 'scratch', 'msm', 'ticks'))
    else MAIN_ROOT
)
MSM_DIR = os.path.join(ROOT, 'scripts', 'msm')
for _p in (HERE, MSM_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import store
store.TICKS = os.path.join(DATA_ROOT, 'scratch', 'msm', 'ticks')

from fills import TICK, REALISTIC, resolve_live_delay
from fire_sim import _unfilled, _finalize_fill, session_close_sec, volbar_end_sec
from simulate_fires import SEALED_START, SEALED_END, _ts_to_session_sec, load_lag_classification
import leaderboard as LB

if not os.path.exists(os.path.join(LB.ROOT, 'node_modules')) and os.path.exists(os.path.join(MAIN_ROOT, 'node_modules')):
    LB.ROOT = MAIN_ROOT

WINDOW_START = '2026-07-09'
WINDOW_END = '2026-11-20'
H1_START = '2026-07-09'
H1_END = '2026-10-10'
H2_START = '2026-10-13'
H2_END = '2026-11-20'

LOOK_FAMILY = 'limit_vs_market_entry_explore_20261123'
MIN_HALF_FIRES = 20
L2_CANCEL_SECONDS = 300.0
SEED = 20261123
N_BOOT = 20000
ALPHA_ONE_SIDED = 0.025  # corresponds to 95% two-sided CI lower bound > 0

COHORT_HEADLINE = 'headline_sim1_active'
COHORT_DEMOTED = 'demoted_excluded_ex_poc'
COHORT_POC = 'poc_rotation_join_approximate'
COHORTS = (COHORT_HEADLINE, COHORT_DEMOTED, COHORT_POC)

HIGHLIGHT_FAMILIES = ('STOP_SWEEP', 'OPEN_DRIVE')

DEFAULT_FROZEN_LAG = os.path.join(MAIN_ROOT, 'scripts', 'lib', 'data', 'live_lag_frozen_20261122.json')
DEFAULT_SIM_PATH = os.path.join(DATA_ROOT, 'scratch', 'fire_sim', 'fire_sim_outcomes.parquet')
DEFAULT_FIRES_PATH = os.path.join(DATA_ROOT, 'scratch', 'fire_sim', 'fires.parquet')
DEFAULT_OUT_JSON = os.path.join(ROOT, 'scratch', 'fire_sim', 'limit_vs_market_entry.json')
DEFAULT_OUT_MD = os.path.join(ROOT, 'scratch', 'fire_sim', 'limit_vs_market_entry.md')


def assert_no_sealed(dates_iter, label='data'):
    """Assert zero rows fall inside the sealed window 2025-05-17..2026-06-14."""
    s = pd.Series(list(dates_iter), dtype=str)
    bad = s[(s >= SEALED_START) & (s <= SEALED_END)]
    if len(bad) > 0:
        raise RuntimeError(f'Sealed window violation ({SEALED_START}..{SEALED_END}) in {label}: {len(bad)} rows')


def load_wants_market_entry_map(pairs):
    """Call server/services/sierraChart/orderSweep.js wantsMarketEntry for each unique (setup_type, session)."""
    uniq = sorted({(str(st), str(ses)) for st, ses in pairs})
    if not uniq:
        return {}
    js = (
        "import { wantsMarketEntry } from './server/services/sierraChart/orderSweep.js';"
        "const pairs = JSON.parse(process.argv[1]);"
        "const out = {};"
        "for (const [st, ses] of pairs) {"
        "  out[`${st}|${ses}`] = wantsMarketEntry({ setup_type: st, is_rth: ses === 'RTH' });"
        "}"
        "console.log(JSON.stringify(out));"
    )
    r = subprocess.run(
        ['node', '--input-type=module', '-e', js, json.dumps(uniq)],
        capture_output=True, text=True, cwd=MAIN_ROOT,
    )
    if r.returncode != 0:
        raise RuntimeError(f'wantsMarketEntry lookup failed: {r.stderr or r.stdout}')
    return json.loads(r.stdout.strip().splitlines()[-1])


def load_sim1_exclusions():
    """Load DEMOTED types from performance_audit (SIM1_STEPDOWN) and MARKET_MECHANICS_SIM1_EXCLUDED prefixes."""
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


def load_outcome_blind_population(fires_path, sim1_exclusions=None):
    """Load clean MARKET-entry MARKET_MECHANICS fires strictly from outcome-blind fires.parquet.

    Reads zero outcome columns (fires.parquet contains only fire geometry, timing, and filter flags).
    Asserts no sealed-window rows, restricts to 2026-07-09..2026-11-20, masks blind SIM_FORWARD_TEST
    rows, filters to wantsMarketEntry + SIMULABLE_MODELS + MARKET_MECHANICS, and assigns Sim1 cohorts.
    """
    df = pd.read_parquet(fires_path)
    assert_no_sealed(df['session_date'], label=fires_path)
    df = df[(df['session_date'].astype(str) >= WINDOW_START) & (df['session_date'].astype(str) <= WINDOW_END)].copy()
    if len(df) == 0:
        return df, pd.DataFrame(), {}

    cls_map = LB.load_setup_classification(df['setup_type'].unique())
    df['kind'] = df['setup_type'].astype(str).map(lambda s: (cls_map.get(s) or {}).get('kind', 'OTHER'))
    df['mm_family'] = df['setup_type'].astype(str).map(lambda s: (cls_map.get(s) or {}).get('mm_family'))

    lag_ok = df['create_lag_min'].isna() | (df['create_lag_min'] <= 5.0)
    valid_geom = (
        df['entry_zone_low'].notna() & df['entry_zone_high'].notna()
        & df['stop_level'].notna() & df['t1_level'].notna()
        & df['expires_at'].notna() & df['is_long'].notna()
        & (df['entry_zone_low'] <= df['entry_zone_high'])
    )
    clean = df[
        (df['is_cluster_primary'] == True)
        & (df['pass_real'] == True)
        & lag_ok
        & valid_geom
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

    mkt_map = load_wants_market_entry_map(zip(mm['setup_type'], mm['session']))
    mm['wants_market_entry'] = [
        mkt_map[f'{st}|{ses}'] for st, ses in zip(mm['setup_type'], mm['session'])
    ]
    if len(blind_mm) > 0:
        bm_map = load_wants_market_entry_map(zip(blind_mm['setup_type'], blind_mm['session']))
        blind_mm['wants_market_entry'] = [
            bm_map[f'{st}|{ses}'] for st, ses in zip(blind_mm['setup_type'], blind_mm['session'])
        ]
        blind_mm = blind_mm[blind_mm['wants_market_entry']].copy()

    mm = mm[mm['wants_market_entry']].copy()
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
    meta = {
        'demoted_types_count': len(demoted_types),
        'excluded_prefixes': list(excluded_prefixes),
        'blind_mm_mkt_excluded': int(len(blind_mm)),
    }
    return mm, blind_mm, meta


def compute_holm_eligible_families(pop_df, min_half_fires=MIN_HALF_FIRES):
    """Return sorted list of (cohort, mm_family, session) with >= min_half_fires in BOTH H1 and H2."""
    h1 = pop_df[(pop_df['session_date'] >= H1_START) & (pop_df['session_date'] <= H1_END)]
    h2 = pop_df[(pop_df['session_date'] >= H2_START) & (pop_df['session_date'] <= H2_END)]
    eligible = {}
    for coh in COHORTS:
        c_df = pop_df[pop_df['cohort'] == coh]
        c_h1 = h1[h1['cohort'] == coh]
        c_h2 = h2[h2['cohort'] == coh]
        fams = []
        for (fam, ses), _ in c_df.groupby(['mm_family', 'session'], sort=True):
            n1 = int(((c_h1['mm_family'] == fam) & (c_h1['session'] == ses)).sum())
            n2 = int(((c_h2['mm_family'] == fam) & (c_h2['session'] == ses)).sum())
            if n1 >= min_half_fires and n2 >= min_half_fires:
                fams.append((str(fam), str(ses), n1, n2))
        eligible[coh] = fams
    return eligible


def log_explore_look(tests_m, headline_fams, ref_suffix=''):
    """Log ONE EXPLORE look via scripts/msm/log_look.mjs BEFORE reading any outcomes."""
    payload = {
        'family': LOOK_FAMILY,
        'dataWindow': f'{WINDOW_START}..{WINDOW_END} (H1={H1_START}..{H1_END}, H2={H2_START}..{H2_END}; clean MM wantsMarketEntry, blind SIM_FORWARD_TEST excluded, sealed {SEALED_START}..{SEALED_END} unread)',
        'kind': 'EXPLORE',
        'tests': int(tests_m),
        'label': f'J28 passive LIMIT (L1/L2 5m-cancel) vs live-lag MARKET (M0) across clean MM setups (headline m={tests_m}: 2 arms x {len(headline_fams)} families >=20 in both halves)',
        'script': 'scripts/fire_sim/limit_vs_market_entry.py',
        'ref': f'{LOOK_FAMILY}{ref_suffix}',
        'notes': {
            'holm_m': int(tests_m),
            'headline_eligible_families': [f'{f}|{s} (H1={n1},H2={n2})' for f, s, n1, n2 in headline_fams],
        },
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
        r_q = subprocess.run(['node', '--input-type=module', '-e', js, payload['ref']], capture_output=True, text=True, cwd=MAIN_ROOT)
        if r_q.returncode == 0 and r_q.stdout.strip():
            res['id'] = json.loads(r_q.stdout.strip().splitlines()[-1]).get('id')
    return res['id']


def simulate_limit_fire(
    sec, px, t_dec, t_close, side, entry_lo, entry_hi, stop, t1,
    delay_s, cancel_after_s=None, exit_model='STOP_TARGET_EXPIRY', size=None,
):
    """Simulate a resting passive LIMIT entry placed at t_dec + delay_s.

    Entry level (cf. scripts/msm/fire_sim.py:40-78 _resolve_entry):
      - Long (side > 0): lim_px = float(entry_lo)
      - Short (side < 0): lim_px = float(entry_hi)
      (On all 1,372 clean MM market-entry fires, entry_lo == entry_hi.)

    Order rests from t_place = t_dec + delay_s up to t_cancel = min(t_eff_close, t_place + cancel_after_s)
    (or t_eff_close when cancel_after_s is None), until the FIRST of:
      1. Setup stop level traded (px <= stop for long; px >= stop for short) -> CANCELLED_STOP ($0)
      2. Conservative trade-through fill: px <= lim_px - 1 tick (long) / px >= lim_px + 1 tick (short);
         fill price = lim_px (queue position unknown; no price improvement)
      3. Cancel deadline reached -> CANCELLED_TIMEOUT_5M or CANCELLED_EXPIRY ($0)

    Post-fill: runs setup's designed stop / target / expiry from i_fill with REALISTIC 1-tick exit slip
    and 1-tick target trade-through.
    """
    t_eff_close = float(t_close)
    if exit_model == 'TIMED_STOP_120M':
        t_eff_close = min(t_eff_close, float(t_dec) + 7200.0)
    elif exit_model == 'TIMED_VOLBAR_30':
        if size is None:
            raise ValueError('size array required for TIMED_VOLBAR_30')
        t_eff_close = volbar_end_sec(sec, size, t_dec, t_eff_close, vol_per_bar=500, hold_bars=30)

    lim_px = float(entry_lo) if side > 0 else float(entry_hi)
    t_place = float(t_dec) + float(delay_s)
    t_cancel = t_eff_close if cancel_after_s is None else min(t_eff_close, t_place + float(cancel_after_s))

    if t_place >= t_cancel:
        return _unfilled(extra={'cancel_reason': 'EXPIRED_BEFORE_PLACE', 'stop_touched_pre_place': False})

    ie = int(np.searchsorted(sec, t_place, side='left'))
    icancel = int(np.searchsorted(sec, t_cancel, side='left'))
    iend = int(np.searchsorted(sec, t_eff_close, side='left'))

    if ie >= len(sec) or ie >= icancel or sec[ie] >= t_cancel:
        return _unfilled(extra={'cancel_reason': 'EXPIRED_NO_TICKS', 'stop_touched_pre_place': False})

    # Diagnostic only: did stop trade strictly between t_dec and t_place?
    i_dec = int(np.searchsorted(sec, float(t_dec), side='left'))
    w_pre = px[i_dec:ie]
    if len(w_pre) > 0:
        stop_pre = bool(np.any(w_pre <= stop) if side > 0 else np.any(w_pre >= stop))
    else:
        stop_pre = False

    thr = float(REALISTIC.through_ticks) * TICK  # 1 tick = 0.25
    slip = float(REALISTIC.slip_ticks_rth) * TICK  # 1 tick = 0.25

    w_rest = px[ie:icancel]
    if side > 0:
        s_canc = np.flatnonzero(w_rest <= stop)
        f_hits = np.flatnonzero(w_rest <= lim_px - thr)
    else:
        s_canc = np.flatnonzero(w_rest >= stop)
        f_hits = np.flatnonzero(w_rest >= lim_px + thr)

    k_s = int(s_canc[0]) if len(s_canc) else None
    k_f = int(f_hits[0]) if len(f_hits) else None

    if k_s is not None and (k_f is None or k_s <= k_f):
        return _unfilled(extra={'cancel_reason': 'STOP_BEFORE_FILL', 'stop_touched_pre_place': stop_pre})

    if k_f is None:
        reason = 'TIMEOUT_5M' if (cancel_after_s is not None and t_cancel < t_eff_close) else 'EXPIRY'
        return _unfilled(extra={'cancel_reason': reason, 'stop_touched_pre_place': stop_pre})

    i_fill = ie + k_f
    entry = lim_px

    w_exit = px[i_fill + 1:iend]
    if exit_model in ('TIMED_STOP_EXPIRY', 'TIMED_STOP_120M', 'TIMED_VOLBAR_30'):
        s_hit = np.flatnonzero(w_exit <= stop) if side > 0 else np.flatnonzero(w_exit >= stop)
        if len(s_hit):
            j = i_fill + 1 + int(s_hit[0])
            exit_px = float(px[j]) - side * slip
            outcome = 'STOP_HIT'
        else:
            j = min(iend, len(px) - 1)
            exit_px = float(px[j]) - side * slip
            outcome = 'TIME_EXPIRED'
    else:
        if side > 0:
            s_hit = np.flatnonzero(w_exit <= stop)
            t_hit = np.flatnonzero(w_exit >= t1 + thr)
        else:
            s_hit = np.flatnonzero(w_exit >= stop)
            t_hit = np.flatnonzero(w_exit <= t1 - thr)

        fs = int(s_hit[0]) if len(s_hit) else None
        ft = int(t_hit[0]) if len(t_hit) else None
        if fs is not None and (ft is None or fs <= ft):
            j = i_fill + 1 + fs
            exit_px = float(px[j]) - side * slip
            outcome = 'STOP_HIT'
        elif ft is not None:
            j = i_fill + 1 + ft
            exit_px = float(t1)
            outcome = 'TARGET_HIT'
        else:
            j = min(iend, len(px) - 1)
            exit_px = float(px[j]) - side * slip
            outcome = 'TIME_EXPIRED'

    return _finalize_fill(
        sec, px, i_fill, j, side, entry, exit_px, 'LIMIT_CONSERVATIVE', outcome,
        extra={'cancel_reason': 'FILLED', 'stop_touched_pre_place': stop_pre},
    )


def day_block_mean_ci(df, col, n_boot=N_BOOT, seed=SEED):
    """Day-block bootstrap mean with 80% and 95% CIs."""
    n = int(len(df))
    if n == 0:
        return {'n': 0, 'days': 0, 'mean': None, 'total': 0.0, 'ci80': None, 'ci95': None}
    y = df[col].astype(float).values
    mean_v = float(np.mean(y))
    tot_v = float(np.sum(y))
    grp = df.assign(_y=y).groupby('session_date', sort=True).agg(n=('_y', 'size'), s=('_y', 'sum'))
    g = len(grp)
    if g < 2:
        return {'n': n, 'days': g, 'mean': round(mean_v, 2), 'total': round(tot_v, 2), 'ci80': None, 'ci95': None}
    n_d = grp['n'].values.astype(float)
    s_d = grp['s'].values.astype(float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, g, size=(n_boot, g))
    boot = s_d[idx].sum(axis=1) / n_d[idx].sum(axis=1)
    q10, q90 = np.quantile(boot, [0.10, 0.90])
    q025, q975 = np.quantile(boot, [0.025, 0.975])
    return {
        'n': n,
        'days': g,
        'mean': round(mean_v, 2),
        'total': round(tot_v, 2),
        'ci80': [round(float(q10), 2), round(float(q90), 2)],
        'ci95': [round(float(q025), 2), round(float(q975), 2)],
    }


def day_block_paired_lift(df, arm_col, base_col='dollars_M0', n_boot=N_BOOT, seed=SEED):
    """Paired lift (arm - base) over ALL fires (missed = $0) with 80%/95% day-block CI + boot_dist."""
    n = int(len(df))
    if n == 0:
        return None
    diff = df[arm_col].astype(float).values - df[base_col].astype(float).values
    obs = float(np.mean(diff))
    grp = pd.DataFrame({'d': df['session_date'].values, 'diff': diff}).groupby('d', sort=True).agg(
        n=('diff', 'size'), s=('diff', 'sum')
    )
    g = len(grp)
    out = {
        'n': n,
        'days': g,
        'lift': round(obs, 2),
        'total_lift': round(float(np.sum(diff)), 2),
        'ci80': None,
        'ci95': None,
        'p_one_sided': None,
        'boot_dist': None,
    }
    if g < 2:
        return out
    n_d = grp['n'].values.astype(float)
    s_d = grp['s'].values.astype(float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, g, size=(n_boot, g))
    boot = s_d[idx].sum(axis=1) / n_d[idx].sum(axis=1)
    q10, q90 = np.quantile(boot, [0.10, 0.90])
    q025, q975 = np.quantile(boot, [0.025, 0.975])
    p_one = float((np.sum(boot <= 0.0) + 1.0) / (n_boot + 1.0))
    out['ci80'] = [round(float(q10), 2), round(float(q90), 2)]
    out['ci95'] = [round(float(q025), 2), round(float(q975), 2)]
    out['p_one_sided'] = round(p_one, 5)
    out['boot_dist'] = boot
    return out


def top_k_day_share(df, col, top_k=5):
    """Share of positive total P&L (or lift) coming from the top-k best days (None if total <= 0)."""
    if len(df) == 0:
        return None
    daily = df.groupby('session_date', sort=True)[col].sum().sort_values(ascending=False)
    tot = float(daily.sum())
    if tot <= 0:
        return None
    return round(float(daily.iloc[:top_k].sum()) / tot, 4)


def adverse_selection_stats(df, arm_tag):
    """Mean M0 result of fires MISSED vs FILLED by limit arm, plus arm mean on filled fires."""
    fcol = f'filled_{arm_tag}'
    dcol = f'dollars_{arm_tag}'
    filled_mask = df[fcol].astype(bool)
    f_df = df[filled_mask]
    m_df = df[~filled_mask]
    return {
        'n_filled': int(len(f_df)),
        'n_missed': int(len(m_df)),
        'm0_mean_on_filled': round(float(f_df['dollars_M0'].mean()), 2) if len(f_df) else None,
        'm0_mean_on_missed': round(float(m_df['dollars_M0'].mean()), 2) if len(m_df) else None,
        'arm_mean_on_filled': round(float(f_df[dcol].mean()), 2) if len(f_df) else None,
        'filled_m0_minus_missed_m0': (
            round(float(f_df['dollars_M0'].mean() - m_df['dollars_M0'].mean()), 2)
            if len(f_df) and len(m_df) else None
        ),
    }


def summarize_slice(df, label, seed_base=SEED, keep_boot=False):
    """Summarize M0, L1, L2, paired lifts, H1/H2 halves, top-5-day share, and adverse selection."""
    n = int(len(df))
    days = int(df['session_date'].nunique()) if n else 0
    if n == 0:
        return {'label': label, 'n': 0, 'days': 0}

    h1_df = df[(df['session_date'] >= H1_START) & (df['session_date'] <= H1_END)]
    h2_df = df[(df['session_date'] >= H2_START) & (df['session_date'] <= H2_END)]

    m0_st = day_block_mean_ci(df, 'dollars_M0', seed=seed_base)
    l1_st = day_block_mean_ci(df, 'dollars_L1', seed=seed_base + 1)
    l2_st = day_block_mean_ci(df, 'dollars_L2', seed=seed_base + 2)

    lift_l1 = day_block_paired_lift(df, 'dollars_L1', 'dollars_M0', seed=seed_base + 10)
    lift_l2 = day_block_paired_lift(df, 'dollars_L2', 'dollars_M0', seed=seed_base + 20)

    h1_l1 = day_block_paired_lift(h1_df, 'dollars_L1', 'dollars_M0', seed=seed_base + 30) if len(h1_df) else None
    h1_l2 = day_block_paired_lift(h1_df, 'dollars_L2', 'dollars_M0', seed=seed_base + 31) if len(h1_df) else None
    h2_l1 = day_block_paired_lift(h2_df, 'dollars_L1', 'dollars_M0', seed=seed_base + 40) if len(h2_df) else None
    h2_l2 = day_block_paired_lift(h2_df, 'dollars_L2', 'dollars_M0', seed=seed_base + 41) if len(h2_df) else None
    for d in (h1_l1, h1_l2, h2_l1, h2_l2):
        if d is not None:
            d.pop('boot_dist', None)

    boot_l1 = lift_l1.pop('boot_dist', None) if lift_l1 else None
    boot_l2 = lift_l2.pop('boot_dist', None) if lift_l2 else None

    df_tmp = df.assign(
        _lift_l1=df['dollars_L1'] - df['dollars_M0'],
        _lift_l2=df['dollars_L2'] - df['dollars_M0'],
    )

    out = {
        'label': label,
        'n': n,
        'days': days,
        'n_h1': int(len(h1_df)),
        'days_h1': int(h1_df['session_date'].nunique()) if len(h1_df) else 0,
        'n_h2': int(len(h2_df)),
        'days_h2': int(h2_df['session_date'].nunique()) if len(h2_df) else 0,
        'ge20_both_halves': bool(len(h1_df) >= MIN_HALF_FIRES and len(h2_df) >= MIN_HALF_FIRES),
        'delay_s_frozen_p50': round(float(df['delay_s_frozen'].median()), 2),
        'fill_rate': {
            'M0': round(float(df['filled_M0'].astype(bool).mean()), 4),
            'L1': round(float(df['filled_L1'].astype(bool).mean()), 4),
            'L2': round(float(df['filled_L2'].astype(bool).mean()), 4),
        },
        'n_filled': {
            'M0': int(df['filled_M0'].astype(bool).sum()),
            'L1': int(df['filled_L1'].astype(bool).sum()),
            'L2': int(df['filled_L2'].astype(bool).sum()),
        },
        'M0': m0_st,
        'L1': l1_st,
        'L2': l2_st,
        'lift_L1': lift_l1,
        'lift_L2': lift_l2,
        'H1': {
            'n': int(len(h1_df)),
            'days': int(h1_df['session_date'].nunique()) if len(h1_df) else 0,
            'M0_mean': round(float(h1_df['dollars_M0'].mean()), 2) if len(h1_df) else None,
            'L1_mean': round(float(h1_df['dollars_L1'].mean()), 2) if len(h1_df) else None,
            'L2_mean': round(float(h1_df['dollars_L2'].mean()), 2) if len(h1_df) else None,
            'L1_fill_rate': round(float(h1_df['filled_L1'].astype(bool).mean()), 4) if len(h1_df) else None,
            'L2_fill_rate': round(float(h1_df['filled_L2'].astype(bool).mean()), 4) if len(h1_df) else None,
            'lift_L1': h1_l1,
            'lift_L2': h1_l2,
        },
        'H2': {
            'n': int(len(h2_df)),
            'days': int(h2_df['session_date'].nunique()) if len(h2_df) else 0,
            'M0_mean': round(float(h2_df['dollars_M0'].mean()), 2) if len(h2_df) else None,
            'L1_mean': round(float(h2_df['dollars_L1'].mean()), 2) if len(h2_df) else None,
            'L2_mean': round(float(h2_df['dollars_L2'].mean()), 2) if len(h2_df) else None,
            'L1_fill_rate': round(float(h2_df['filled_L1'].astype(bool).mean()), 4) if len(h2_df) else None,
            'L2_fill_rate': round(float(h2_df['filled_L2'].astype(bool).mean()), 4) if len(h2_df) else None,
            'lift_L1': h2_l1,
            'lift_L2': h2_l2,
        },
        'top5_day_share': {
            'M0_total': top_k_day_share(df, 'dollars_M0'),
            'L1_total': top_k_day_share(df, 'dollars_L1'),
            'L2_total': top_k_day_share(df, 'dollars_L2'),
            'lift_L1': top_k_day_share(df_tmp, '_lift_l1'),
            'lift_L2': top_k_day_share(df_tmp, '_lift_l2'),
        },
        'adverse_selection': {
            'L1': adverse_selection_stats(df, 'L1'),
            'L2': adverse_selection_stats(df, 'L2'),
        },
        'cancel_reasons_L1': {str(k): int(v) for k, v in df['cancel_L1'].value_counts().items()},
        'cancel_reasons_L2': {str(k): int(v) for k, v in df['cancel_L2'].value_counts().items()},
    }
    if keep_boot:
        out['_boot_L1'] = boot_l1
        out['_boot_L2'] = boot_l2
    return out


def apply_holm_across_eligible(cell_summaries):
    """Apply Holm step-down across (eligible family x session with >=20 fires in BOTH H1 & H2) x (L1, L2).

    A cell x arm 'holds up' iff:
      1) H1 lift > 0
      2) H2 lift > 0
      3) Holm-adjusted 95% LB > 0 (and p_holm < 0.025)
    """
    tests = []
    for cs in cell_summaries:
        if not cs.get('ge20_both_halves'):
            continue
        for arm in ('L1', 'L2'):
            lift_d = cs[f'lift_{arm}']
            bdist = cs.pop(f'_boot_{arm}', None)
            p_raw = lift_d['p_one_sided'] if (lift_d and lift_d['p_one_sided'] is not None) else 1.0
            tests.append({
                'cell': cs,
                'arm': arm,
                'p_raw': float(p_raw),
                'boot': bdist,
            })

    # Clean up _boot_* on non-eligible cells
    for cs in cell_summaries:
        cs.pop('_boot_L1', None)
        cs.pop('_boot_L2', None)

    m = len(tests)
    if m == 0:
        return {'m': 0, 'results': []}

    tests.sort(key=lambda t: t['p_raw'])
    running_max = 0.0
    holm_results = []
    for rank, item in enumerate(tests):
        mult = m - rank
        p_holm = min(1.0, max(running_max, mult * item['p_raw']))
        running_max = p_holm
        alpha_adj = ALPHA_ONE_SIDED / mult
        bdist = item['boot']
        holm_lb = round(float(np.quantile(bdist, alpha_adj)), 2) if (bdist is not None and len(bdist) > 0) else None

        cs = item['cell']
        arm = item['arm']
        h1_lift = (cs['H1'].get(f'lift_{arm}') or {}).get('lift')
        h2_lift = (cs['H2'].get(f'lift_{arm}') or {}).get('lift')
        full_lift = (cs.get(f'lift_{arm}') or {}).get('lift')
        holds_up = bool(
            full_lift is not None and full_lift > 0.0
            and h1_lift is not None and h1_lift > 0.0
            and h2_lift is not None and h2_lift > 0.0
            and holm_lb is not None and holm_lb > 0.0
            and p_holm < ALPHA_ONE_SIDED
        )
        h_info = {
            'm': m,
            'rank': rank + 1,
            'mult': mult,
            'alpha_adj': round(alpha_adj, 6),
            'p_one_sided_raw': round(item['p_raw'], 5),
            'p_one_sided_holm': round(p_holm, 5),
            'holm_95_lb': holm_lb,
            'h1_lift': h1_lift,
            'h2_lift': h2_lift,
            'full_lift': full_lift,
            'holds_up': holds_up,
        }
        cs.setdefault('holm', {})[arm] = h_info
        holm_results.append({'label': cs['label'], 'arm': arm, **h_info})

    return {'m': m, 'results': holm_results}


def evaluate_cohort(df_cohort, cohort_name, seed_base=SEED):
    """Evaluate pooled, per-session pooled, and per-(mm_family, session) + Holm for one cohort."""
    if len(df_cohort) == 0:
        return {'cohort': cohort_name, 'n': 0, 'pooled': {}, 'by_family_session': [], 'holm': {'m': 0, 'results': []}}

    pooled_all = summarize_slice(df_cohort, f'{cohort_name}|ALL', seed_base=seed_base)
    pooled_rth = summarize_slice(df_cohort[df_cohort['session'] == 'RTH'], f'{cohort_name}|RTH', seed_base=seed_base + 100)
    pooled_gbx = summarize_slice(df_cohort[df_cohort['session'] == 'GLOBEX'], f'{cohort_name}|GLOBEX', seed_base=seed_base + 200)

    fam_cells = []
    for idx, ((fam, ses), g) in enumerate(df_cohort.groupby(['mm_family', 'session'], sort=True)):
        cs = summarize_slice(g, f'{fam}|{ses}', seed_base=seed_base + 1000 + idx * 50, keep_boot=True)
        cs['mm_family'] = str(fam)
        cs['session'] = str(ses)
        fam_cells.append(cs)

    holm = apply_holm_across_eligible(fam_cells)
    fam_cells.sort(key=lambda x: (-x['n'], x['mm_family'], x['session']))

    return {
        'cohort': cohort_name,
        'n': int(len(df_cohort)),
        'days': int(df_cohort['session_date'].nunique()),
        'pooled': {
            'ALL': pooled_all,
            'RTH': pooled_rth,
            'GLOBEX': pooled_gbx,
        },
        'by_family_session': fam_cells,
        'holm': holm,
    }


def _fmt_ci(ci):
    if not ci:
        return 'n/a'
    return f'[{ci[0]:+.2f}, {ci[1]:+.2f}]'


def _fmt_pct_val(v):
    return 'n/a' if v is None else f'{v * 100:.0f}%'


def format_markdown_report(out):
    """Render concise markdown tables for J28."""
    lines = []
    lines.append(f"# J28 — Passive LIMIT Entry (L1 / L2 5m-cancel) vs Live-Lag MARKET (M0)")
    lines.append('')
    lines.append(f"- **Look ID:** `{out['look']['id']}` (`family={out['look']['family']}`, `kind=EXPLORE`, `tests={out['look']['tests']}`)")
    lines.append(f"- **Window:** `{WINDOW_START}..{WINDOW_END}` (`H1={H1_START}..{H1_END}`, `H2={H2_START}..{H2_END}`, `2026-10-11..12` excluded from halves, included in pooled)")
    lines.append(f"- **Frozen Lag:** `scripts/lib/data/live_lag_frozen_20261122.json` (`acd p50=90.19s`, `sidecar p50=11.64s`)")
    lines.append(f"- **Population:** `{out['population']['total_clean_mm_mkt']}` clean `MARKET_MECHANICS` `wantsMarketEntry` fires (`blind_excluded={out['population']['blind_mm_mkt_excluded']}`; headline=`{out['population']['by_cohort'].get(COHORT_HEADLINE, 0)}`, demoted/excluded=`{out['population']['by_cohort'].get(COHORT_DEMOTED, 0)}`, POC=`{out['population']['by_cohort'].get(COHORT_POC, 0)}`)")
    lines.append('')

    for coh_key, coh_title in (
        (COHORT_HEADLINE, 'Headline (Sim1-Active MARKET_MECHANICS)'),
        (COHORT_DEMOTED, 'Demoted / Sim1-Excluded (ex-POC)'),
        (COHORT_POC, 'POC_ROTATION_JOIN (APPROXIMATE)'),
    ):
        c = out['cohorts'][coh_key]
        lines.append(f"## {coh_title} (n={c['n']}, Holm m={c['holm']['m']})")
        lines.append('')
        lines.append('| Slice | n (days) | M0 $/fr (fill) | L1 $/fr (fill) | L2 $/fr (fill) | L1 Lift (80% / 95% CI) | L2 Lift (80% / 95% CI) | H1 / H2 L1 Lift | H1 / H2 L2 Lift | Holm 95% LB (L1 / L2) | Top-5 Share (M0 / L1 / L2) | Holds Up? |')
        lines.append('|---|---:|---:|---:|---:|---|---|---|---|---|---|---|')

        rows_to_show = []
        for sk in ('ALL', 'RTH', 'GLOBEX'):
            if c['pooled'].get(sk) and c['pooled'][sk].get('n', 0) > 0:
                rows_to_show.append(c['pooled'][sk])
        rows_to_show.extend(c['by_family_session'])

        for r in rows_to_show:
            lbl = r['label']
            if r.get('mm_family') in HIGHLIGHT_FAMILIES:
                lbl = f"**{lbl}**"
            m0_s = f"{r['M0']['mean']:+.2f} ({r['fill_rate']['M0']*100:.0f}%)"
            l1_s = f"{r['L1']['mean']:+.2f} ({r['fill_rate']['L1']*100:.0f}%)"
            l2_s = f"{r['L2']['mean']:+.2f} ({r['fill_rate']['L2']*100:.0f}%)"
            ll1 = r['lift_L1']
            ll2 = r['lift_L2']
            l1_ci = f"{ll1['lift']:+.2f} ({_fmt_ci(ll1['ci80'])} / {_fmt_ci(ll1['ci95'])})"
            l2_ci = f"{ll2['lift']:+.2f} ({_fmt_ci(ll2['ci80'])} / {_fmt_ci(ll2['ci95'])})"
            h1_1 = (r['H1'].get('lift_L1') or {}).get('lift')
            h2_1 = (r['H2'].get('lift_L1') or {}).get('lift')
            h1_2 = (r['H1'].get('lift_L2') or {}).get('lift')
            h2_2 = (r['H2'].get('lift_L2') or {}).get('lift')
            h_1_s = f"{h1_1:+.2f} / {h2_1:+.2f}" if (h1_1 is not None and h2_1 is not None) else (f"{h1_1:+.2f} / -" if h1_1 is not None else (f"- / {h2_1:+.2f}" if h2_1 is not None else "-"))
            h_2_s = f"{h1_2:+.2f} / {h2_2:+.2f}" if (h1_2 is not None and h2_2 is not None) else (f"{h1_2:+.2f} / -" if h1_2 is not None else (f"- / {h2_2:+.2f}" if h2_2 is not None else "-"))
            hm = r.get('holm') or {}
            hlb1 = hm.get('L1', {}).get('holm_95_lb')
            hlb2 = hm.get('L2', {}).get('holm_95_lb')
            hlb_s = f"{hlb1:+.2f} / {hlb2:+.2f}" if (hlb1 is not None and hlb2 is not None) else "-"
            t5 = r['top5_day_share']
            t5_s = f"{_fmt_pct_val(t5['M0_total'])}/{_fmt_pct_val(t5['L1_total'])}/{_fmt_pct_val(t5['L2_total'])}"
            hu = []
            for arm in ('L1', 'L2'):
                if hm.get(arm, {}).get('holds_up'):
                    hu.append(arm)
            hu_s = ','.join(hu) if hu else 'NO'
            lines.append(f"| {lbl} | {r['n']} ({r['days']}d) | {m0_s} | {l1_s} | {l2_s} | {l1_ci} | {l2_ci} | {h_1_s} | {h_2_s} | {hlb_s} | {t5_s} | {hu_s} |")

        lines.append('')
        lines.append(f"### {coh_title} — Adverse-Selection Check (M0 $/fire on Missed vs Filled)")
        lines.append('')
        lines.append('| Slice | L1 Fill (n/N) | L1 Filled M0 -> L1 | L1 Missed M0 | L2 Fill (n/N) | L2 Filled M0 -> L2 | L2 Missed M0 |')
        lines.append('|---|---:|---:|---:|---:|---:|---:|')
        for r in rows_to_show:
            as1 = r['adverse_selection']['L1']
            as2 = r['adverse_selection']['L2']
            f1_s = f"{as1['m0_mean_on_filled']:+.2f} -> {as1['arm_mean_on_filled']:+.2f}" if as1['m0_mean_on_filled'] is not None else '-'
            m1_s = f"{as1['m0_mean_on_missed']:+.2f}" if as1['m0_mean_on_missed'] is not None else '-'
            f2_s = f"{as2['m0_mean_on_filled']:+.2f} -> {as2['arm_mean_on_filled']:+.2f}" if as2['m0_mean_on_filled'] is not None else '-'
            m2_s = f"{as2['m0_mean_on_missed']:+.2f}" if as2['m0_mean_on_missed'] is not None else '-'
            lines.append(f"| {r['label']} | {as1['n_filled']}/{r['n']} | {f1_s} | {m1_s} | {as2['n_filled']}/{r['n']} | {f2_s} | {m2_s} |")
        lines.append('')

    return '\n'.join(lines) + '\n'


def run_study(
    sim_path=DEFAULT_SIM_PATH,
    fires_path=DEFAULT_FIRES_PATH,
    frozen_lag_path=DEFAULT_FROZEN_LAG,
    out_json=DEFAULT_OUT_JSON,
    out_md=DEFAULT_OUT_MD,
    require_look=True,
    sim1_exclusions=None,
):
    t0 = time.monotonic()

    # Step 1 (Outcome-Blind): Load fires metadata, check sealed window, determine Holm m
    pop_df, blind_mm, pop_meta = load_outcome_blind_population(fires_path, sim1_exclusions=sim1_exclusions)
    assert_no_sealed(pop_df['session_date'], label='pop_df')

    elig_map = compute_holm_eligible_families(pop_df)
    headline_elig = elig_map[COHORT_HEADLINE]
    holm_m = 2 * len(headline_elig)

    # Step 2: Log ONE EXPLORE look BEFORE reading any outcome rows (dollars_LIVE)
    look_id = log_explore_look(holm_m, headline_elig) if require_look else None
    if look_id is not None:
        print(f'Logged EXPLORE look id={look_id} family={LOOK_FAMILY} tests={holm_m}')

    # Step 3: Load M0 outcomes (dollars_LIVE, filled_LIVE) from fire_sim_outcomes.parquet
    sim_cols = ['id', 'session_date', 'dollars_LIVE', 'filled_LIVE', 'delay_s_LIVE', 'outcome_LIVE', 'fill_mode_LIVE']
    sim_df = pd.read_parquet(
        sim_path,
        columns=sim_cols,
        filters=[('session_date', '>=', WINDOW_START), ('session_date', '<=', WINDOW_END)],
    )
    assert_no_sealed(sim_df['session_date'], label='sim_df')
    merged = pop_df.merge(sim_df.drop(columns=['session_date']), on='id', how='inner', validate='one_to_one')
    assert len(merged) == len(pop_df), f'Outcome join mismatch: {len(merged)} vs {len(pop_df)}'
    assert merged['dollars_LIVE'].notna().all(), 'Missing dollars_LIVE on target population'

    # Step 4: Resolve frozen live lag and simulate L1 & L2 session-by-session (hr-028)
    with open(frozen_lag_path) as f:
        frozen_lag = json.load(f)
    lag_cls = load_lag_classification(merged['setup_type'].unique())

    sim_records = []
    for sess_date, g in merged.groupby('session_date', sort=True):
        s = store.load_session(sess_date, 'NQ')
        if s is None or len(s) == 0:
            raise RuntimeError(f'Missing tick parquet for session {sess_date}')
        sec = s['sec'].values
        px = s['price'].values
        size = s['size'].values
        open_us = store.session_open_utc_us(sess_date)
        sess_close_s = session_close_sec(sess_date)

        for r in g.itertuples():
            t_dec = _ts_to_session_sec(r.fired_at, open_us)
            t_exp = _ts_to_session_sec(r.expires_at, open_us)
            rth = (str(r.session) == 'RTH')
            t_close = min(t_exp, float(store.RTH_CLOSE_S)) if rth else min(t_exp, float(sess_close_s))
            side = 1 if int(r.is_long) == 1 else -1
            exit_model = str(r.sim_exit_model)

            info = lag_cls[str(r.setup_type)]
            delay_s, used_fb = resolve_live_delay(info['family'], info['source'], frozen_lag)

            res_l1 = simulate_limit_fire(
                sec, px, t_dec, t_close, side,
                float(r.entry_zone_low), float(r.entry_zone_high),
                float(r.stop_level), float(r.t1_level),
                delay_s=delay_s, cancel_after_s=None, exit_model=exit_model, size=size,
            )
            res_l2 = simulate_limit_fire(
                sec, px, t_dec, t_close, side,
                float(r.entry_zone_low), float(r.entry_zone_high),
                float(r.stop_level), float(r.t1_level),
                delay_s=delay_s, cancel_after_s=L2_CANCEL_SECONDS, exit_model=exit_model, size=size,
            )

            sim_records.append({
                'id': int(r.id),
                'session_date': str(r.session_date),
                'session': str(r.session),
                'setup_type': str(r.setup_type),
                'mm_family': str(r.mm_family),
                'cohort': str(r.cohort),
                'sim_exit_model': exit_model,
                'delay_s_frozen': float(delay_s),
                'delay_s_stored_LIVE': float(r.delay_s_LIVE),
                'lag_fallback': bool(used_fb),
                'dollars_M0': float(r.dollars_LIVE),
                'filled_M0': bool(r.filled_LIVE),
                'dollars_L1': float(res_l1['dollars']),
                'filled_L1': bool(res_l1['filled']),
                'outcome_L1': str(res_l1['outcome']),
                'cancel_L1': str(res_l1['cancel_reason']),
                'stop_pre_place': bool(res_l1['stop_touched_pre_place']),
                'dollars_L2': float(res_l2['dollars']),
                'filled_L2': bool(res_l2['filled']),
                'outcome_L2': str(res_l2['outcome']),
                'cancel_L2': str(res_l2['cancel_reason']),
            })

    res_df = pd.DataFrame(sim_records)
    max_lag_diff = float(np.max(np.abs(res_df['delay_s_frozen'] - res_df['delay_s_stored_LIVE']))) if len(res_df) else 0.0

    cohorts_out = {}
    for c_i, coh in enumerate(COHORTS):
        cdf = res_df[res_df['cohort'] == coh].copy()
        cohorts_out[coh] = evaluate_cohort(cdf, coh, seed_base=SEED + c_i * 10000)

    holds_up_list = []
    for coh in COHORTS:
        for hr in cohorts_out[coh]['holm']['results']:
            if hr['holds_up']:
                holds_up_list.append({'cohort': coh, **hr})

    out = {
        'generatedAt': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
        'look': {
            'id': look_id,
            'family': LOOK_FAMILY,
            'kind': 'EXPLORE',
            'tests': holm_m,
        },
        'population': {
            'window': [WINDOW_START, WINDOW_END],
            'h1_window': [H1_START, H1_END],
            'h2_window': [H2_START, H2_END],
            'total_clean_mm_mkt': int(len(res_df)),
            'blind_mm_mkt_excluded': pop_meta.get('blind_mm_mkt_excluded', 0),
            'by_cohort': {coh: int((res_df['cohort'] == coh).sum()) for coh in COHORTS},
            'headline_holm_eligible': [
                {'mm_family': f, 'session': s, 'n_h1': n1, 'n_h2': n2}
                for f, s, n1, n2 in headline_elig
            ],
            'max_frozen_vs_stored_live_delay_diff_s': round(max_lag_diff, 4),
            'stop_touched_pre_place_count': int(res_df['stop_pre_place'].sum()) if len(res_df) else 0,
        },
        'cohorts': cohorts_out,
        'holds_up': holds_up_list,
        'elapsed_s': round(time.monotonic() - t0, 3),
    }

    if out_json:
        os.makedirs(os.path.dirname(os.path.abspath(out_json)), exist_ok=True)
        store.atomic_write(out_json, lambda t: json.dump(out, open(t, 'w'), indent=2))
    if out_md:
        md_text = format_markdown_report(out)
        os.makedirs(os.path.dirname(os.path.abspath(out_md)), exist_ok=True)
        store.atomic_write(out_md, lambda t: open(t, 'w').write(md_text))

    print(f"Wrote {out_json} & {out_md} (n={len(res_df)}, holm_m={holm_m}, holds_up={len(holds_up_list)}, elapsed={out['elapsed_s']}s)")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sim', default=DEFAULT_SIM_PATH)
    ap.add_argument('--fires', default=DEFAULT_FIRES_PATH)
    ap.add_argument('--frozen-lag', default=DEFAULT_FROZEN_LAG)
    ap.add_argument('--out-json', default=DEFAULT_OUT_JSON)
    ap.add_argument('--out-md', default=DEFAULT_OUT_MD)
    ap.add_argument('--no-log-look', action='store_true')
    args = ap.parse_args()
    run_study(
        sim_path=args.sim,
        fires_path=args.fires,
        frozen_lag_path=args.frozen_lag,
        out_json=args.out_json,
        out_md=args.out_md,
        require_look=not args.no_log_look,
    )


if __name__ == '__main__':
    main()
