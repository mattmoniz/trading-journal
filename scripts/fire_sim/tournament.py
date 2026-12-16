#!/usr/bin/env python3
"""Shadow Self-Improvement Tournament v2 ("The Tournament", JOB J103 + J106).

Prereg: docs/SHADOW_TOURNAMENT_PREREG_20261125.md (+ Amendment 1, 2026-11-26)
Family: shadow_tournament_20261125 (Register row 187)
Scope: STRICTLY SHADOW-ONLY. Controls zero live or Sim1 orders.

B0 Champion mirrors live Sim1 gating on the clean unified candidate pool:
  - AMT_TELL_* exempt from day switch / off-day / gates (EXEMPT_FROZEN), still under $1k DLL
  - VACUUM_EXP_* / VACUUM_EXP_TURN_* demoted (DEMOTED) unless book specifies allow_demoted=True
  - ODTE_ORB_* (>= 2026-11-25) and 12 SIM_FORWARD_TEST streams (>= addedDate) blind-masked (MASKED_BLIND)
  - S2 rate-scaled day switch (k=0.75, cap 15/20) + off-for-the-day + $1,000 intraday DLL

4 Active Challenger Slots (2 fast-clock, 2 slow-clock):
  - B2 (fast): Prop Core ($400 p95 cap + zero-tuition S2)
  - B3 (fast): Champion without Off-for-the-day
  - B4 (slow): Champion + Causal Refire Cooldown
  - B5 (slow): Champion + E1 All-Clear (q_clear=0.60)

Reality-Check Benchmark Books (never promoted):
  - B1: Zero-tuition start (bench until causal prior-window shadow P&L > 0)
  - B_ALLON: Every candidate fire taken with $1,000 DLL applied
  - B_RAND: Matched-rate random placebo (same per-unit take count as B0, 200 seeds, median + P10/P90)
  - B_PROP_EVAL: B0 under $2,000 EOD trailing DD / $3,000 profit target prop eval rules

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/tournament.py
"""
import argparse
import datetime as dt
import heapq
import json
import math
import os
import sys
from collections import defaultdict

import numpy as np
import psycopg2
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MAIN_ROOT = '/home/mmoniz/trading-journal'
DATA_ROOT = ROOT if os.path.exists(os.path.join(ROOT, 'scratch', 'fire_sim', 'fires.parquet')) else MAIN_ROOT

for _p in (HERE, os.path.join(ROOT, 'scripts', 'msm')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import adaptive_switch as AS  # noqa: E402
import beta_split as BS  # noqa: E402   (E1 direction check on every promotion, decision alpha_gate_up_down_split_20261127)
import bar_duration_features as BDF  # noqa: E402
import engine_b_ml as EB  # noqa: E402
import env_allclear as EA  # noqa: E402
import first_two_tell as FT  # noqa: E402
import intraday_brakes as ib  # noqa: E402
import leaderboard as LB  # noqa: E402
import onoff_shadow_journal as OSJ  # noqa: E402
import switch_day_replay as SD  # noqa: E402

# Named Business Parameters (external prop/account rules, prereg Section 2 & Amendment 1)
DAILY_LOSS_LIMIT_USD = 1000.0
PROP_RISK_LIMIT_USD = 400.0
PROP_DD_WEIGHT = 1.5
MAX_GATING_LAYERS = 3
PROP_EVAL_TRAILING_DD_USD = 2000.0
PROP_EVAL_TARGET_USD = 3000.0
PROP_EVAL_LOCKED_FLOOR_USD = 1000.0

# Frozen Strategy & Tournament Parameters (prereg Sections 1, 3, 4, 5 + Amendment 1)
FORWARD_START = '2026-11-26'
S2_K_SCALE = 0.75
S2_CAP_AT_S1 = True
E1_Q_CLEAR = 0.60
TIER_WINDOW_DAYS = 60
P95_MIN_CLOSED_TRADES = 5
P95_MIN_LOSSES = 3
COOLDOWN_MIN_UNIT_SAMPLES = 10

KILL_MIN_DISAGREED = 12
KILL_Z_THRESH = -1.5
KILL_DD_WORSE_USD = 500.0
PROMOTE_MIN_DISAGREED = 25
PROMOTE_MIN_SESSIONS = 15
PROMOTE_MIN_DISAGREED_SESSIONS = 10
ALPHA_HOLM = 0.10
N_BOOT = 2000
BOOT_SEED = 20261125
N_RAND_SEEDS = 200
RAND_SEED = 20261126
INLINE_FORWARD_FIRE_SESSIONS = 20
ACTIVE_SLOTS = ('B2', 'B3', 'B4', 'B5', 'B6', 'B7', 'B8')   # B6 / B7 added 2026-12-04 (Amendments 6 / 7: daily-lean skip, Swing10 wide-wall skip); B8 (Amendment 9): B0 + quiet wake-up rides
FIRE_TAPE_SESSIONS = 31  # sessions of per-fire book masks kept for the card's 1D / Intraday view
STATE_VERSION = 2

REASON_CODES = [
    'TAKEN',
    'DAY_BENCHED',
    'OFF_FOR_DAY',
    'DLL_1K',
    'PROP_RISK_CAP',
    'ZERO_TUITION_BENCH',
    'REFIRE_COOLDOWN',
    'E1_WAIT',
    'EXEMPT_FROZEN',
    'DEMOTED',
    'MASKED_BLIND',
    'SIGNAL_SKIP_P2',
    'SIGNAL_SKIP_BAR_DUR',
    'SIGNAL_SKIP_MECH',
    'REGIME_STANDDOWN',
    'BUSY_OPPOSITE',          # appended 2026-11-28 (card on the verified live-like engine); never reorder
    'GUARD_EXPANSION_FADE',   # live L1 gate
    'ARM_STAND_DOWN',
    'MAX_CONCURRENT_10',
    'SIM1_REFUSED',           # live Sim1 orderEligibility refusals (SIM1_STEPDOWN, MARKET_MECHANICS_SIM1_EXCLUDED, CAPITAL_EXPOSURE_OVERRIDE)
]
REASON_TO_IDX = {r: i for i, r in enumerate(REASON_CODES)}

QUEUE_PATH = os.path.join(HERE, 'tournament_queue.json')
OUT_PATH = os.path.join(ROOT, 'scratch', 'onoff_journal', 'tournament.json')
STATE_PATH = os.path.join(ROOT, 'scratch', 'onoff_journal', 'tournament_state.json')
LAB_CONTEXT_PATH = os.path.join(ROOT, 'scratch', 'lab', 'b0_context.pkl')   # Research Lab P5 Strategy Builder input (2026-12-04)

DEFAULT_CHAMPION_SPEC = {
    'id': 'b0_s2_offday_dll1k',
    'name': 'B0 Champion (S2 + Off-day + $1k DLL)',
    'day_switch': 's2',
    'prop_risk_limit': None,
    'env_gate': None,
    'intraday_brake': 'off_for_day',
    'refire_cooldown': None,
    'signal_skip': None,
    'dll': DAILY_LOSS_LIMIT_USD,
    'allow_demoted': False,
    'exempt_frozen': True,
}


def is_exempt_frozen_setup(setup_type):
    return str(setup_type or '').startswith('AMT_TELL_')


def is_demoted_setup(setup_type):
    # VACUUM_EXP_*: demoted on Sim1 2026-11-24. OVERNIGHT_ORDERFLOW_LONG: demoted on Sim1 (user removal 2026-11-23; SHORT
    # re-added 2026-11-27 with the profit lock, see b0_live_parity.py). B0 mirrors live Sim1 over the whole replay window.
    st = str(setup_type or '')
    # AMT_TELL_LONG: live tell LONG orders paused since 2026-11-22 (amtTellOrders.js longOrdersPaused; Opus 3-day review E2, verified look 622).
    # GRIND_UP_*: SHADOW-only research candidate (2026-11-30, server/services/grindUpShadow.js); Sim1 never trades it, so B0 must not either. The model uses it only
    # through a tournament challenger that lifts this demotion for GRIND_UP_ alone (docs/GRIND_UP_SHADOW_SETUP_DESIGN_20261130.md).
    # QUIET_WAKEUP_*: SHADOW-only forward log of the quiet-market wake-up ride (2026-12-04, server/services/quietWakeupShadow.js, register row 284); only slot B8
    # takes it (candidate_add, Amendment 9).
    # STRONG_OPEN_*: the 09:59 opening rule on Sim1 so the user can see it fire (2026-12-05, server/services/openHalfHourOrders.js, register row 304). It is NOT part of the
    # main model: the books ignore it, and its judgment is the paper log's pre-registered reads (register row 297).
    # BREAK_RETEST_*: break and run's long retest add-on on Sim1 (2026-12-08, register row 387): not part of the main model either; not blind (row 387's watch log is open).
    # BREAK_RUN_*: the cash-hours break trade on Sim1 (2026-12-05, server/services/breakRunOrders.js, register rows 325 / 328). Not part of the main model either: the books
    # ignore it, and its judgment is its own paper log's pre-registered read.
    # VOL_CONTROL_CLOSE_*: the 15:50 vol-control close rule on Sim1 (2026-12-08, server/services/volControlCloseOrders.js, register row 400). Not part of the main model; judged by vol_control_forward.py at 60 NQ trades.
    # OOB_ORB_*: Out-of-Balance 30m ORB MNQ/MES risk-switch on Sim1 (2026-12-12, server/services/oobOrbOrders.js). Not part of the main model B0.
    # GOLD_MONTH_*: gold's monthly-level rule, 1 MGC on Sim1 (2026-12-13, server/services/goldMonthOrders.js, register row 392). Gold prices: never priced on NQ ticks in B0 (review F1).
    # NOISE_BAND_*: the published noise-band whole-day trend rule, 1 MNQ on Sim1 (2026-12-13, server/services/noiseBandOrders.js, register rows 500 / 505; seat ships OFF). Judged by row 501's paper log, not B0 (cv-131).
    # GAP_REVERSAL_*: the published overnight-gap reversal, 1 MNQ on Sim1 (2026-12-14, server/services/gapReversalOrders.js, register rows 519 / 521). Judged by row 520's paper log, not B0 (cv-131).
    # GOLD_AUCTION_*: the gold auction short, 1 MGC on Sim1 (2026-12-14, server/services/goldAuctionOrders.js, register rows 514 / 536). Gold prices: never priced on NQ ticks in B0. Judged by row 514's paper log, not B0 (cv-131).
    # CRUDE_API_*: the crude after-the-API-report seat, 1 MCL on Sim1 (2026-12-14, server/services/crudeApiOrders.js, register row 542). Crude prices: never priced on NQ ticks in B0. Judged by row 542's paper log, not B0 (cv-131).
    # EXPIRY_WEEK_AM_* / EXPIRY_FRIDAY_*: the expiry-week morning long and expiry-Friday short, 1 MNQ or 1 MES on Sim1 (2026-12-13, server/services/expiryWeekOrders.js, register row 487; seats ship OFF). Judged by row 485's paper log, not B0.
    return st.startswith('VACUUM_EXP_') or st.startswith('OVERNIGHT_ORDERFLOW_LONG') or st.startswith('AMT_TELL_LONG') or st.startswith('GRIND_UP_') or st.startswith('QUIET_WAKEUP_') or st.startswith('STRONG_OPEN_') or st.startswith('BREAK_RUN_') or st.startswith('BREAK_RETEST_') or st.startswith('VOL_CONTROL_CLOSE_') or st.startswith('OOB_ORB_') or st.startswith('GOLD_MONTH_') or st.startswith('EXPIRY_WEEK_AM_') or st.startswith('EXPIRY_FRIDAY_') or st.startswith('NOISE_BAND_') or st.startswith('GAP_REVERSAL_') or st.startswith('GOLD_AUCTION_') or st.startswith('CRUDE_API_') or st.startswith('PAYROLLS_AM_')   # PAYROLLS_AM_* (2026-12-15, register row 593, server/services/payrollsAmOrders.js): the payrolls-morning Sim1 trial (1 MNQ / MES / M2K), judged by its own paper log, not B0 (cv-131)


def parse_allow_types(allow_types):
    """Parse allow_types into (exact_set, prefix_tuple) supporting exact setup names or 'PREFIX_*' wildcards."""
    if not allow_types:
        return set(), ()
    exact, prefixes = set(), []
    for item in allow_types:
        s = str(item or '').strip()
        if not s:
            continue
        if s.endswith('*'):
            prefixes.append(s[:-1])
        else:
            exact.add(s)
    return exact, tuple(prefixes)


def is_type_allowed(setup_type, parsed_allow):
    """True when setup_type is explicitly allowed by parsed_allow=(exact_set, prefix_tuple)."""
    exact, prefixes = parsed_allow
    if not exact and not prefixes:
        return False
    st = str(setup_type or '')
    return (st in exact) or (bool(prefixes) and st.startswith(prefixes))


def compute_blind_mask(df, registry=None):
    """Return boolean mask of rows that must stay blind-masked (ODTE_ORB_ >= 2026-11-25 & SIM_FORWARD_TEST >= addedDate)."""
    n = len(df)
    if n == 0 or 'setup_type' not in df.columns:
        return np.zeros(n, dtype=bool)
    reg = dict(LB.load_sim_forward_test()) if registry is None else dict(registry)
    reg_added = {st: str(meta.get('addedDate'))[:10] for st, meta in reg.items() if isinstance(meta, dict) and meta.get('addedDate')}
    if 'trade_date' in df.columns:
        td = df['trade_date'].astype(str).str.slice(0, 10)
    else:
        td = df['eff_session_date'].astype(str).str.slice(0, 10)
    st_s = df['setup_type'].astype(str)
    mask = (st_s.str.startswith('ODTE_ORB_') & (td >= '2026-11-25')).values.astype(bool)
    mask |= (st_s.str.startswith('BREAK_RUN_') & (td >= '2026-12-05')).values.astype(bool)   # 2026-12-05: the cash-hours break trade on Sim1 (register row 328): counts only until its paper log's read
    mask |= (st_s.str.startswith('GRIND_UP_') & (td >= '2026-11-30')).values.astype(bool)   # 2026-12-06: the grind-up Sim1 TRIAL (register row 336): counts only until its registered forward reads; hidden from its first logged day
    mask |= (st_s.str.startswith('STRONG_OPEN_') & (td >= '2026-12-05')).values.astype(bool)   # 2026-12-05: the 09:59 opening rule on Sim1 (register row 304): counts only until the paper log's reads
    mask |= (st_s.str.startswith('VOL_CONTROL_CLOSE_') & (td >= '2026-12-09')).values.astype(bool)   # 2026-12-08: the 15:50 vol-control close rule on Sim1 (register row 400): counts only until its paper log's read at 60 NQ trades
    mask |= (st_s.str.startswith('GOLD_MONTH_') & (td >= '2026-12-13')).values.astype(bool)   # 2026-12-13: gold's monthly-level rule on Sim1 (register row 392, MGC): judged by its own paper log, counts only (review F1)
    mask |= ((st_s.str.startswith('EXPIRY_WEEK_AM_') | st_s.str.startswith('EXPIRY_FRIDAY_')) & (td >= '2026-12-14')).values.astype(bool)   # 2026-12-13: the expiry-week trades on Sim1 (register row 487): judged by row 485's own paper log (K1A_S / K1B_S), counts only
    mask |= (st_s.str.startswith('NOISE_BAND_') & (td >= '2026-12-14')).values.astype(bool)   # 2026-12-13: the noise-band trend rule on Sim1 (rows 500 / 505): judged by row 501's own paper log, counts only
    mask |= (st_s.str.startswith('GAP_REVERSAL_') & (td >= '2026-12-14')).values.astype(bool)   # 2026-12-14: the overnight-gap reversal on Sim1 (rows 519 / 521): judged by row 520's own paper log, counts only
    mask |= (st_s.str.startswith('RETAIL_EVE_') & (td >= '2026-12-15')).values.astype(bool)   # 2026-12-15: the retail-sales eve trial on Sim1 (row 598): judged by its own read, counts only
    mask |= (st_s.str.startswith('PAYROLLS_AM_') & (td >= '2026-12-15')).values.astype(bool)   # 2026-12-15: the payrolls-morning trial on Sim1 (row 593): judged by its own paper log, counts only
    mask |= (st_s.str.startswith('CRUDE_API_') & (td >= '2026-12-14')).values.astype(bool)   # 2026-12-14: the crude API seat on Sim1 (row 542): judged by row 542's own paper log, counts only
    mask |= (st_s.str.startswith('GOLD_AUCTION_') & (td >= '2026-12-14')).values.astype(bool)   # 2026-12-14: the gold auction short on Sim1 (rows 514 / 536): judged by row 514's own paper log, counts only
    reg_dates = st_s.map(reg_added)
    mask |= (reg_dates.notna() & (td >= reg_dates.astype(str))).values.astype(bool)
    if 'is_sim_forward' in df.columns and 'sim_forward_added_date' in df.columns:
        mask |= (
            (df['is_sim_forward'] == True)
            & df['sim_forward_added_date'].notna()
            & (td >= df['sim_forward_added_date'].astype(str).str.slice(0, 10))
        ).values.astype(bool)
    return mask


def load_p2_skip_set(version='v1'):
    """Load causal Phase 2 GBM skip fire IDs from replay OOS parquet + forward shadow tags JSONL."""
    if version not in ('v1', 'v2'):
        raise ValueError(f'Unknown p2 skip version: {version}')
    skip_ids = set()
    if version == 'v2':
        pq_rel = 'scratch/fire_sim/signal_skip_oos_rows_v2.parquet'
        tag_rel = 'scratch/onoff_journal/signal_skip_tags_v2.jsonl'
        pq_col_candidates = ('skip_P2_GBM_V2', 'skip_P2_GBM')
    else:
        pq_rel = 'scratch/fire_sim/signal_skip_oos_rows.parquet'
        tag_rel = 'scratch/onoff_journal/signal_skip_tags.jsonl'
        pq_col_candidates = ('skip_P2_GBM',)

    p_oos = SD.resolve_data_path(pq_rel)
    if not os.path.exists(p_oos):
        print(f'tournament.load_p2_skip_set: WARNING {pq_rel} missing; only forward tags feed the {version} skip set', file=sys.stderr)   # J162
    if os.path.exists(p_oos):
        o = pd.read_parquet(p_oos)
        col = next((c for c in pq_col_candidates if c in o.columns), None)
        if col is not None and 'id' in o.columns:
            skip_ids.update(int(x) for x in o.loc[o[col].astype(bool), 'id'])
    seen_paths = set()
    for p_tags in (
        os.path.join(ROOT, tag_rel),
        SD.resolve_data_path(tag_rel),
    ):
        ap = os.path.abspath(p_tags)
        if ap in seen_paths or not os.path.exists(ap):
            continue
        seen_paths.add(ap)
        with open(ap, 'r', encoding='utf-8') as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                rec = json.loads(line)
                if rec.get('would_skip_gbm') and rec.get('id') is not None:
                    skip_ids.add(int(rec['id']))
    return skip_ids


def load_queue_config(queue_path=QUEUE_PATH):
    with open(queue_path, 'r', encoding='utf-8') as fh:
        return json.load(fh)


def _active_layer_count(spec):
    """Count live gating layers in a book spec (complexity cap <= 3)."""
    n = 0
    if spec.get('day_switch') not in (None, 'none'):
        n += 1
    if spec.get('intraday_brake') not in (None, 'none') or spec.get('dll') is not None:
        n += 1
    if spec.get('env_gate') is not None or spec.get('refire_cooldown') is not None or spec.get('signal_skip') is not None:
        n += 1
    return n


def build_challenger_book_spec(champion_spec, challenger_cfg):
    """Overlay a challenger config onto champion_spec, enforcing one-in-one-out (<= 3 layers)."""
    spec = dict(DEFAULT_CHAMPION_SPEC)
    spec.update(champion_spec)
    replaces = challenger_cfg.get('replaces_layer') or challenger_cfg.get('layer_type')
    params = dict(challenger_cfg.get('params') or {})
    if replaces == 'env_gate':
        spec['refire_cooldown'] = None
        spec['signal_skip'] = None
        if params.get('env_type') == 'vix1d_standdown':
            spec['env_gate'] = {'type': 'vix1d_standdown'}
        else:
            spec['env_gate'] = {'type': 'e1', 'q_clear': float(params.get('q_clear', E1_Q_CLEAR))}
    elif replaces == 'refire_cooldown':
        spec['env_gate'] = None
        spec['signal_skip'] = None
        spec['refire_cooldown'] = {'min_unit_samples': int(params.get('min_unit_samples', COOLDOWN_MIN_UNIT_SAMPLES))}
    elif replaces == 'signal_skip':
        spec['env_gate'] = None
        spec['refire_cooldown'] = None
        ss_cfg = dict(params)
        ss_cfg['model'] = str(ss_cfg.get('model', 'p2_gbm'))
        spec['signal_skip'] = ss_cfg
    elif replaces == 'day_switch':
        spec['day_switch'] = params.get('day_switch', 's2')
        spec['prop_risk_limit'] = float(params['prop_risk_limit']) if params.get('prop_risk_limit') is not None else None
    elif replaces == 'intraday_brake':
        spec['intraday_brake'] = params.get('intraday_brake', 'off_for_day')
    elif replaces == 'candidate_add':
        # 2026-12-04 (Amendment 9): no gating layer changes; the book also takes the listed DEMOTED (SHADOW-only) types, under B0's own layers
        # (S2 day switch per unit = the 'is it working lately' on/off, off-for-the-day, DLL). simulate_book reads spec['allow_types'].
        allow = [str(x) for x in (params.get('allow_types') or []) if str(x).strip()]
        if not allow:
            raise ValueError('candidate_add needs a non-empty params.allow_types')
        spec['allow_types'] = allow
    else:
        raise ValueError(f'Unknown replaces_layer: {replaces}')
    if 'allow_demoted' in params:
        spec['allow_demoted'] = bool(params['allow_demoted'])
    if 'exempt_frozen' in params:
        spec['exempt_frozen'] = bool(params['exempt_frozen'])
    if _active_layer_count(spec) > MAX_GATING_LAYERS:
        raise ValueError(f'Complexity cap exceeded: {_active_layer_count(spec)} > {MAX_GATING_LAYERS}')
    spec['id'] = challenger_cfg['id']
    spec['name'] = challenger_cfg['name']
    return spec


def _pop_next_queued(state, queue_cfg, preferred_clock=None):
    """Return the first unconsumed implemented entry from queue_cfg['queue'] and mark it consumed."""
    if not queue_cfg:
        return None
    used = set(state.get('consumed_queue_ids', []))
    items = [
        item for item in queue_cfg.get('queue', [])
        if item.get('id')
        and item.get('id') not in used
        and item.get('implemented', True) is not False
        and item.get('status') != 'PLACEHOLDER_NOT_BUILT'
    ]
    if not items:
        return None
    if preferred_clock:
        for item in items:
            if item.get('clock') == preferred_clock:
                state.setdefault('consumed_queue_ids', []).append(item['id'])
                return dict(item)
    pick = items[0]
    state.setdefault('consumed_queue_ids', []).append(pick['id'])
    return dict(pick)


def apply_promotion(state, slot, promotion_date, queue_cfg=None):
    """One-in-one-out promotion: challenger replaces champion's layer and frees slot."""
    slot_state = state['slots'][slot]
    chal_cfg = slot_state.get('challenger')
    if not chal_cfg:
        raise ValueError(f'Slot {slot} has no active challenger to promote')
    old_champ = dict(state['champion'])
    new_champ = build_challenger_book_spec(old_champ, chal_cfg)
    new_champ['id'] = f"champ_{chal_cfg['id']}"
    new_champ['name'] = f"Champion ({chal_cfg['name']})"

    promo_rec = {
        'slot': slot,
        'promoted_id': chal_cfg['id'],
        'promoted_name': chal_cfg['name'],
        'replaces_layer': chal_cfg.get('replaces_layer'),
        'previous_champion_id': old_champ.get('id'),
        'new_champion_id': new_champ['id'],
        'promoted_on': str(promotion_date),
    }
    state['champion'] = new_champ
    state.setdefault('promotions', []).append(promo_rec)

    next_sess = OSJ.next_trading_day(str(promotion_date))
    for s_key, s_obj in state['slots'].items():
        if s_key == slot:
            nxt = _pop_next_queued(state, queue_cfg, preferred_clock=s_obj.get('clock'))
            if nxt is not None:
                s_obj['challenger'] = nxt
                s_obj['slot_start_date'] = next_sess
                s_obj['status'] = 'RUNNING'
            else:
                s_obj['challenger'] = None
                s_obj['slot_start_date'] = next_sess
                s_obj['status'] = 'OPEN'
        elif s_obj.get('challenger') is not None:
            s_obj['slot_start_date'] = next_sess
            s_obj['status'] = 'RUNNING'
    return state, promo_rec


def _build_default_slots_state(queue_cfg, existing_slots=None):
    defaults = (queue_cfg or {}).get('default_slots', {})
    clocks = (queue_cfg or {}).get('slot_clocks', {'B2': 'fast', 'B3': 'fast', 'B4': 'slow', 'B5': 'slow'})
    slots = {}
    for slot in ACTIVE_SLOTS:
        prev = (existing_slots or {}).get(slot)
        if slot in defaults:
            cfg = dict(defaults[slot])
            start_d = (prev or {}).get('slot_start_date') or cfg.get('slot_start_date') or FORWARD_START
            slots[slot] = {
                'clock': cfg.get('clock', clocks.get(slot, 'fast')),
                'challenger': cfg,
                'slot_start_date': start_d,
                'status': 'RUNNING',
            }
        elif prev is not None:
            slots[slot] = dict(prev)
            slots[slot].setdefault('clock', clocks.get(slot, 'fast'))
        else:
            slots[slot] = {
                'clock': clocks.get(slot, 'fast'),
                'challenger': None,
                'slot_start_date': FORWARD_START,
                'status': 'OPEN',
            }
    return slots


def init_or_load_state(state_path=STATE_PATH, queue_cfg=None, persist=True):
    qcfg = queue_cfg or load_queue_config()
    if os.path.exists(state_path):
        with open(state_path, 'r', encoding='utf-8') as fh:
            state = json.load(fh)
        champ = dict(DEFAULT_CHAMPION_SPEC)
        champ.update(state.get('champion') or {})
        state['champion'] = champ
        # Cleanly migrate v1 (2-slot) state when 0 promotions & 0 autopsies have happened
        if int(state.get('version', 1)) < STATE_VERSION and not state.get('promotions') and not state.get('autopsies'):
            state['version'] = STATE_VERSION
            state['slots'] = _build_default_slots_state(qcfg, existing_slots=state.get('slots'))
            # Ensure active slot IDs are not left in consumed_queue_ids
            active_ids = {s['challenger']['id'] for s in state['slots'].values() if s.get('challenger')}
            state['consumed_queue_ids'] = [cid for cid in state.get('consumed_queue_ids', []) if cid not in active_ids]
            if persist:
                save_state(state, state_path)
            return state
        # Ensure all 4 slot keys exist on already-active v2+ state
        clocks = qcfg.get('slot_clocks', {'B2': 'fast', 'B3': 'fast', 'B4': 'slow', 'B5': 'slow'})
        for slot in ACTIVE_SLOTS:
            if slot not in state.setdefault('slots', {}):
                state['slots'][slot] = {
                    'clock': clocks.get(slot, 'fast'),
                    'challenger': dict(qcfg['default_slots'][slot]) if slot in qcfg.get('default_slots', {}) else None,
                    'slot_start_date': qcfg.get('default_slots', {}).get(slot, {}).get('slot_start_date', FORWARD_START),
                    'status': 'RUNNING' if slot in qcfg.get('default_slots', {}) else 'OPEN',
                }
            else:
                state['slots'][slot].setdefault('clock', clocks.get(slot, 'fast'))
        return state

    state = {
        'version': STATE_VERSION,
        'forward_start': FORWARD_START,
        'champion': dict(DEFAULT_CHAMPION_SPEC),
        'slots': _build_default_slots_state(qcfg),
        'autopsies': [],
        'promotions': [],
        'consumed_queue_ids': [],
    }
    if persist:
        save_state(state, state_path)
    return state


def save_state(state, state_path=STATE_PATH):
    os.makedirs(os.path.dirname(state_path), exist_ok=True)
    tmp = state_path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(state, fh, indent=2)
    os.replace(tmp, state_path)


def compute_causal_unit_stats_by_day(df, all_days, prop_risk_limit=PROP_RISK_LIMIT_USD, window_days=TIER_WINDOW_DAYS):
    """For each (unit_dir, eff_session_date), compute strictly causal closed stats prior to dec_t(d, sess)."""
    out = {}
    if len(df) == 0:
        return out

    hold_mins_all = np.maximum(
        0.0,
        (pd.to_datetime(df['exit_abs']) - pd.to_datetime(df['fired_ts'])).dt.total_seconds().values / 60.0,
    )
    work = df.copy()
    work['_hold_min'] = hold_mins_all
    work['_exit_ns'] = pd.to_datetime(work['exit_abs']).values.astype('datetime64[ns]').astype(np.int64)
    work['_sg'] = work['style_group'].astype(str) if 'style_group' in work.columns else 'ALL'
    work['_grp_key'] = work['_sg'] + '|' + work['sess'].astype(str)

    grp_ex, grp_hm = {}, {}
    for gk, gg in work.groupby('_grp_key', sort=False):
        gs = gg.sort_values('_exit_ns')
        grp_ex[gk] = gs['_exit_ns'].values
        grp_hm[gk] = gs['_hold_min'].values
    glob_s = work.sort_values('_exit_ns')
    glob_ex = glob_s['_exit_ns'].values
    glob_hm = glob_s['_hold_min'].values

    for udir, ug in work.groupby('unit_dir', sort=False):
        sess = str(ug['sess'].iloc[0])
        gk = str(ug['_grp_key'].iloc[0])
        active_days = sorted(ug['eff_session_date'].astype(str).unique())
        day_groups = {}
        for d, dg in ug.groupby(ug['eff_session_date'].astype(str), sort=True):
            day_groups[d] = (
                dg['_exit_ns'].values,
                dg['y'].values.astype(float),
                dg['_hold_min'].values,
            )

        target_days = sorted(set(active_days) | set(all_days))
        for d in target_days:
            dec_t_ns = int(SD.decision_time_for_session(d, sess).to_datetime64().astype('datetime64[ns]').astype(np.int64))
            prior_days_closed = []
            for d_prev in active_days:
                if d_prev >= d:
                    break
                ex_arr, y_arr, hm_arr = day_groups[d_prev]
                m = ex_arr < dec_t_ns
                if m.any():
                    prior_days_closed.append((d_prev, int(m.sum()), y_arr[m], hm_arr[m]))

            tail_days = prior_days_closed[-window_days:]
            hist_counts = [x[1] for x in tail_days]
            floor_down = int(AS._causal_scaled_floor(hist_counts, 5, S2_K_SCALE, cap_val=15 if S2_CAP_AT_S1 else None))

            if tail_days:
                y_cat = np.concatenate([x[2] for x in tail_days])
                hm_cat = np.concatenate([x[3] for x in tail_days])
            else:
                y_cat = np.zeros(0, dtype=float)
                hm_cat = np.zeros(0, dtype=float)

            n_closed = int(len(y_cat))
            shadow_net = float(y_cat.sum()) if n_closed > 0 else 0.0
            losses = -y_cat[y_cat < 0.0]
            if n_closed >= P95_MIN_CLOSED_TRADES and len(losses) >= P95_MIN_LOSSES:
                p95_loss = float(np.quantile(losses, 0.95))
            else:
                p95_loss = 0.0
            prop_excluded = bool(p95_loss > prop_risk_limit)

            if n_closed < floor_down or shadow_net <= 0.0:
                tier, tier_label = 3, 'quarantine'
            elif prop_excluded:
                tier, tier_label = 2, 'sim1_only'
            else:
                tier, tier_label = 1, 'prop_ready'

            if len(hm_cat) >= COOLDOWN_MIN_UNIT_SAMPLES:
                cd_min = float(np.median(hm_cat))
            else:
                g_ex = grp_ex.get(gk)
                g_idx = int(np.searchsorted(g_ex, dec_t_ns, side='left')) if g_ex is not None else 0
                if g_idx >= COOLDOWN_MIN_UNIT_SAMPLES:
                    cd_min = float(np.median(grp_hm[gk][:g_idx]))
                else:
                    gl_idx = int(np.searchsorted(glob_ex, dec_t_ns, side='left'))
                    cd_min = float(np.median(glob_hm[:gl_idx])) if gl_idx > 0 else 0.0

            out[(udir, d)] = {
                'n_closed': n_closed,
                'shadow_net': round(shadow_net, 2),
                'p95_loss': round(p95_loss, 2),
                'floor_down': floor_down,
                'prop_excluded': prop_excluded,
                'tier': tier,
                'tier_label': tier_label,
                'cooldown_min': round(cd_min, 2),
            }
    return out


def simulate_zero_tuition_unit(unit_df, all_days, k_scale=S2_K_SCALE, cap_at_s1=S2_CAP_AT_S1, w_down=5, c_min=5, w_up=7, return_graduated=False):
    """Strictly causal S2 unit switch where units start BENCHED until prior-window shadow P&L > 0."""
    if len(unit_df) == 0:
        empty = np.zeros(0, dtype=bool)
        return (empty, empty) if return_graduated else empty
    sess = str(unit_df['sess'].iloc[0])
    active_days = sorted(unit_df['eff_session_date'].astype(str).unique())
    all_set = sorted(set(all_days) | set(active_days))
    di = {d: i for i, d in enumerate(all_set)}
    day_fires = {
        d: (g['exit_abs'].values, g['y'].values.astype(float))
        for d, g in unit_df.groupby(unit_df['eff_session_date'].astype(str), sort=True)
    }

    on = False
    graduated = False
    bench_day = active_days[0]
    bench_active_len = 0
    day_on_map = {}
    day_grad_map = {}

    for d in active_days:
        dec_t = SD.decision_time_for_session(d, sess).to_datetime64()
        hist = []
        for d_prev in active_days:
            if d_prev >= d:
                break
            ex_arr, y_arr = day_fires[d_prev]
            res = ex_arr < dec_t
            n_res = int(res.sum())
            if n_res > 0:
                hist.append((d_prev, float(y_arr[res].sum()), n_res))

        if not graduated:
            if len(hist) >= w_up:
                hist_counts = [x[2] for x in hist]
                floor_up = AS._causal_scaled_floor(hist_counts, w_up, k_scale, cap_val=20 if cap_at_s1 else None)
                tail = hist[-w_up:]
                tot_fires = sum(x[2] for x in tail)
                win_pnl = sum(x[1] for x in tail)
                if tot_fires >= floor_up and win_pnl > 0.0:
                    on = True
                    graduated = True
        else:
            if on:
                if EA._e0_bench_triggered(hist, k_scale, cap_at_s1, w_down=w_down):
                    on = False
                    bench_day = d
                    bench_active_len = len(hist)
            else:
                if EA._e0_earned(hist, d, di, bench_day, bench_active_len, k_scale, cap_at_s1, c_min=c_min, w_up=w_up):
                    on = True
        day_on_map[d] = on
        day_grad_map[d] = graduated

    d_series = unit_df['eff_session_date'].astype(str)
    on_arr = d_series.map(day_on_map).values.astype(bool)
    if not return_graduated:
        return on_arr
    return on_arr, d_series.map(day_grad_map).values.astype(bool)


def causal_low_rate_days(df, all_days, window=60, q=1.0 / 3.0):
    """{unit_dir: set(eff dates)} on which the unit is a LOW-RATE unit: its fire count over the `window` trading days
    strictly before the date is in the bottom third (<= the q-quantile) of the counts of all units with >= 1 fire in that
    window (a rolling cross-unit distribution, hr-003; docs/S2_NO_EARNBACK_LOWRATE_PREREG_20261130.md). Causal: only fires
    on earlier dates are counted."""
    days = sorted(set(all_days) | set(df['eff_session_date'].astype(str)))
    di = {d: i for i, d in enumerate(days)}
    cnt = pd.crosstab(df['unit_dir'].astype(str), df['eff_session_date'].astype(str).map(di)).reindex(columns=range(len(days)), fill_value=0)
    M = cnt.values.astype(float)
    C = np.concatenate([np.zeros((M.shape[0], 1)), np.cumsum(M, axis=1)], axis=1)
    out = {u: set() for u in cnt.index}
    for j, d in enumerate(days):
        lo = max(0, j - window)
        trail = C[:, j] - C[:, lo]
        act = trail > 0
        if act.sum() < 3:
            continue
        thr = np.quantile(trail[act], q)
        for ui in np.flatnonzero(act & (trail <= thr)):
            out[cnt.index[ui]].add(d)
    return out


def _compute_day_gate_and_reasons(df, all_days, ds_mode, env_gate):
    """Compute pre-open + env_gate boolean mask and exact block reason ('DAY_BENCHED', 'ZERO_TUITION_BENCH', 'E1_WAIT')."""
    n = len(df)
    day_mask = np.ones(n, dtype=bool)
    day_reasons = np.full(n, 'TAKEN', dtype=object)

    if env_gate and env_gate.get('type') == 'e1':
        q_clear = float(env_gate.get('q_clear', E1_Q_CLEAR))
        if ds_mode in (None, 'none'):
            ep = df['env_pct'].values.astype(float) if 'env_pct' in df.columns else np.ones(n, dtype=float)
            day_mask = ep >= q_clear
            day_reasons[~day_mask] = 'E1_WAIT'
            return day_mask, day_reasons

        uc = EA._build_unit_cache(df, all_days)
        for _, _, active_days, di, day_hists, day_fire_tuples in uc:
            if ds_mode == 's2_zero_tuition':
                on = False
                graduated = False
                earned_ready = False
                bench_day = active_days[0]
                bench_active_len = 0
                for d in active_days:
                    hist = day_hists[d]
                    if not graduated:
                        if len(hist) >= 7:
                            hist_counts = [x[2] for x in hist]
                            floor_up = AS._causal_scaled_floor(hist_counts, 7, S2_K_SCALE, cap_val=20 if S2_CAP_AT_S1 else None)
                            tail = hist[-7:]
                            if sum(x[2] for x in tail) >= floor_up and sum(x[1] for x in tail) > 0.0:
                                graduated = True
                                earned_ready = True
                    else:
                        if on:
                            if EA._e0_bench_triggered(hist, S2_K_SCALE, S2_CAP_AT_S1):
                                on = False
                                earned_ready = False
                                bench_day = d
                                bench_active_len = len(hist)
                        else:
                            earned_ready = EA._e0_earned(hist, d, di, bench_day, bench_active_len, S2_K_SCALE, S2_CAP_AT_S1)
                    for r_idx, ep, _, _, _ in day_fire_tuples[d]:
                        if not graduated:
                            day_mask[r_idx] = False
                            day_reasons[r_idx] = 'ZERO_TUITION_BENCH'
                        elif on:
                            day_mask[r_idx] = True
                            day_reasons[r_idx] = 'TAKEN'
                        elif earned_ready and ep >= q_clear:
                            on = True
                            earned_ready = False
                            day_mask[r_idx] = True
                            day_reasons[r_idx] = 'TAKEN'
                        elif earned_ready:
                            day_mask[r_idx] = False
                            day_reasons[r_idx] = 'E1_WAIT'
                        else:
                            day_mask[r_idx] = False
                            day_reasons[r_idx] = 'DAY_BENCHED'
            else:
                on = True
                earned_ready = False
                bench_day = None
                bench_active_len = 0
                for d in active_days:
                    hist = day_hists[d]
                    if on:
                        if EA._e0_bench_triggered(hist, S2_K_SCALE, S2_CAP_AT_S1):
                            on = False
                            earned_ready = False
                            bench_day = d
                            bench_active_len = len(hist)
                    else:
                        earned_ready = EA._e0_earned(hist, d, di, bench_day, bench_active_len, S2_K_SCALE, S2_CAP_AT_S1)
                    for r_idx, ep, _, _, _ in day_fire_tuples[d]:
                        if on:
                            day_mask[r_idx] = True
                            day_reasons[r_idx] = 'TAKEN'
                        elif earned_ready and ep >= q_clear:
                            on = True
                            earned_ready = False
                            day_mask[r_idx] = True
                            day_reasons[r_idx] = 'TAKEN'
                        elif earned_ready:
                            day_mask[r_idx] = False
                            day_reasons[r_idx] = 'E1_WAIT'
                        else:
                            day_mask[r_idx] = False
                            day_reasons[r_idx] = 'DAY_BENCHED'
        return day_mask, day_reasons

    if ds_mode == 's2':
        day_mask = AS.run_s2_day_switch(df, all_days, k_scale=S2_K_SCALE, cap_at_s1=S2_CAP_AT_S1)
        day_reasons[~day_mask] = 'DAY_BENCHED'
    elif ds_mode == 's2_no_earnback_lowrate':
        day_mask = AS.run_s2_day_switch(df, all_days, k_scale=S2_K_SCALE, cap_at_s1=S2_CAP_AT_S1, no_earnback=causal_low_rate_days(df, all_days))
        day_reasons[~day_mask] = 'DAY_BENCHED'
    elif ds_mode == 's2_zero_tuition':
        day_mask = np.zeros(n, dtype=bool)
        grad_mask = np.zeros(n, dtype=bool)
        for _, g in df.groupby('unit_dir', sort=False):
            m, gm = simulate_zero_tuition_unit(g.reset_index(drop=True), all_days=all_days, return_graduated=True)
            day_mask[g.index.values] = m
            grad_mask[g.index.values] = gm
        day_reasons[(~day_mask) & (~grad_mask)] = 'ZERO_TUITION_BENCH'
        day_reasons[(~day_mask) & grad_mask] = 'DAY_BENCHED'
    elif ds_mode in (None, 'none'):
        day_mask = np.ones(n, dtype=bool)
    else:
        raise ValueError(f'Unknown day_switch mode: {ds_mode}')
    return day_mask, day_reasons


def build_sig_class_mix_map(fires_df=None):
    """Build {fire_id: sig_class_mix} reusing first_two_tell causal classifier + trailing P90 big loss (hr-022)."""
    e = FT.classify_signals_causally(FT.load_enriched_fires())
    e['eff_session_date'] = e['eff_session_date'].astype(str)
    if fires_df is not None and len(fires_df) > 0:
        e = e[e['eff_session_date'] <= str(fires_df['eff_session_date'].max())].copy()
    e = e.sort_values(['eff_session_date', 'fired_ts', 'id']).reset_index(drop=True)
    e['is_loss'] = e['sig_class_2d'].isin(['RUN_OVER', 'FAIR-FIGHT'])
    big = np.zeros(len(e), dtype=bool)
    for _, g in e.groupby('dist_pool'):
        for sd_ in sorted(g['eff_session_date'].astype(str).unique()):
            prior = g[(g['eff_session_date'].astype(str) < sd_) & g['is_loss']]['y']
            if len(prior) < 15:
                continue
            thr = float(np.quantile(-prior.values, 0.90))
            idx = g.index[(g['eff_session_date'].astype(str) == sd_) & g['is_loss'] & (-g['y'] > thr)]
            big[idx] = True
    e['sig_class_mix'] = np.where(big, 'RUN_OVER', e['sig_class_2d'])
    return dict(zip(e['id'].astype(int), e['sig_class_mix'].astype(str)))


MECHANICS_DIMS_PATH = os.path.join(ROOT, 'scratch', 'fire_sim', 'mechanics_dims.parquet')


def load_mechanics_dims_skip_set(df, cfg, path=None):
    """C2 (prereg docs/MECHANICS_LEADS_TOURNAMENT_PREREG_20261127.md): skip a FADE fire when ANY listed causal bucket matches
    (cfg['skip_if'] = {dim: [bucket, ...]}), joined by fire id (cv-023). Missing file / fire / UNKNOWN bucket = never skip."""
    fp = path or MECHANICS_DIMS_PATH
    if len(df) == 0 or not os.path.exists(fp):
        return set()
    dims = pd.read_parquet(fp).drop_duplicates(subset=['id'], keep='last')
    keep = [c for c in ('id', 'style_group', 'bet_class') if c in df.columns]
    m = df[keep].merge(dims, on='id', how='inner')
    hit = np.zeros(len(m), dtype=bool)
    for dim, vals in (cfg.get('skip_if') or {}).items():
        if dim in m.columns:
            hit |= m[dim].astype(str).isin([str(v) for v in vals]).values
    if cfg.get('fades_only', True):
        if 'style_group' in m.columns:
            hit &= (m['style_group'].astype(str).values == 'FADE')
        else:
            hit &= m['bet_class'].astype(str).isin(['VALUE_FADE', 'GLOBEX_LEVEL']).values
    ses = str(cfg.get('session', 'all')).upper()
    if ses in ('RTH', 'GLX') and 'sess' in m.columns:
        hit &= (m['sess'].astype(str).str.upper().replace({'GLOBEX': 'GLX'}).values == ses)
    return {int(i) for i in m.loc[hit, 'id'].tolist()}


def compute_book_day_gate(df, all_days, spec, unit_stats):
    """Pre-trade DAY gate of a book spec (day switch s2 / tier_select / zero-tuition, E1 all-clear, VIX1D/VIX stand-down,
    prop-risk cap). Returns (day_mask, day_reasons, prop_blocked). Shared by simulate_book and the verified-engine re-score
    (scripts/fire_sim/rescore_challengers_verified.py, Opus 3-day review E3; cv-079 / hr-022). Pure lift from simulate_book."""
    n = len(df)
    ds_mode = spec.get('day_switch', 's2')
    env_gate = spec.get('env_gate')
    is_vx = bool(env_gate and env_gate.get('type') == 'vix1d_standdown')
    if ds_mode == 'tier_select':
        # Slow unit selection without day-by-day timing (Claude 2026-11-26, J106 audit finding:
        # B0's day timing sat at the 2.8th pct of a day-level matched placebo). A unit is ON for a
        # session when its causal trailing-window tier (compute_causal_unit_stats_by_day: shadow
        # net > 0 with the rate-scaled floor) is 1 or 2; reuses the tier machinery (cv-079).
        udirs_t = df['unit_dir'].astype(str).values
        dates_t = df['eff_session_date'].astype(str).values
        day_mask = np.array([
            int((unit_stats.get((udirs_t[i], dates_t[i])) or {}).get('tier', 3)) <= 2
            for i in range(len(df))
        ], dtype=bool)
        day_reasons = np.full(len(df), 'TAKEN', dtype=object)
        day_reasons[~day_mask] = 'DAY_BENCHED'
        if env_gate and env_gate.get('type') == 'e1':
            # J109 fix: E1 used to be dropped silently under tier_select. tier_select has no BENCHED -> ON transition for
            # E1 to delay, so E1 applies as a plain per-fire all-clear requirement (env_pct >= q_clear) on ON units.
            q_clear = float(env_gate.get('q_clear', E1_Q_CLEAR))
            ep = pd.to_numeric(df['env_pct'], errors='coerce').fillna(0.0).values if 'env_pct' in df.columns else np.ones(len(df))
            wait = day_mask & (ep < q_clear)
            day_reasons = np.where(wait, 'E1_WAIT', day_reasons).astype(object)
            day_mask = day_mask & ~wait
    else:
        day_mask, day_reasons = _compute_day_gate_and_reasons(df, all_days, ds_mode, None if is_vx else env_gate)
    if is_vx:
        # Regime stand-down (Claude 2026-11-26, J108 audit lead): no NEW non-exempt fire when the latest prior close's
        # VIX1D/VIX sits in the top third of its 60 prior closes. Applied on top of ANY day switch (J109 fix: it was
        # silently dropped when combined with tier_select).
        col = 'vix1d_high_latest' if 'vix1d_high_latest' in df.columns else ('vix1d_high_v2' if 'vix1d_high_v2' in df.columns else 'vix1d_high')
        hi = (pd.to_numeric(df[col], errors='coerce').fillna(0.0).values >= 1.0) if col in df.columns else np.zeros(len(df), dtype=bool)
        day_reasons = np.where(day_mask & hi, 'REGIME_STANDDOWN', day_reasons).astype(object)
        day_mask = day_mask & ~hi

    prop_lim = spec.get('prop_risk_limit')
    prop_blocked = np.zeros(n, dtype=bool)
    if prop_lim is not None:
        udirs_arr = df['unit_dir'].astype(str).values
        dates_arr = df['eff_session_date'].astype(str).values
        lim_f = float(prop_lim)
        for i in range(n):
            st = unit_stats.get((udirs_arr[i], dates_arr[i]))
            if st and st['p95_loss'] > lim_f:
                prop_blocked[i] = True

    return day_mask, day_reasons, prop_blocked


def compute_book_skip_ids(df, spec, p2_skip_set=None, p2_v2_skip_set=None, bar_dur_skip_set=None):
    """Per-fire SIGNAL-SKIP sets of a book spec. Returns (use_p2, p2_ids, use_bar_dur, bd_ids, ss_model). Pure lift from simulate_book."""
    ss_cfg = spec.get('signal_skip') or {}
    ss_model = ss_cfg.get('model') if spec.get('signal_skip') else None
    use_p2 = (ss_model in ('p2_gbm', 'p2_gbm_v2'))
    if ss_model == 'p2_gbm_v2':
        p2_ids = p2_v2_skip_set if p2_v2_skip_set is not None else set()
    else:
        p2_ids = p2_skip_set if p2_skip_set is not None else set()
    use_bar_dur = (ss_model in ('bar_duration_stress', 'mechanics_dims', 'daily_lean_against', 'swing10_wide_wall', 'explicit_ids'))
    if ss_model == 'bar_duration_stress':
        bd_ids = bar_dur_skip_set if bar_dur_skip_set is not None else BDF.load_bar_duration_skip_set(df, ss_cfg)
    elif ss_model == 'mechanics_dims':
        bd_ids = load_mechanics_dims_skip_set(df, ss_cfg)   # 2026-11-27, prereg docs/MECHANICS_LEADS_TOURNAMENT_PREREG_20261127.md (C2)
    elif ss_model == 'daily_lean_against':
        import daily_lean_skip as DLS                      # 2026-12-04, Amendment 6 (B6): skip fires against the row 238/279 daily lean
        bd_ids = DLS.skip_ids(df, ss_cfg)
    elif ss_model == 'swing10_wide_wall':
        import swing10_skip as S10                         # 2026-12-04, Amendment 7 (B7): skip wide-wall opening-hour fades (frozen sw10-v1 tags)
        bd_ids = S10.skip_ids(df, ss_cfg)
    elif ss_model == 'explicit_ids':
        bd_ids = set(int(i) for i in ss_cfg.get('ids', []))   # 2026-12-04, Research Lab P5 Strategy Builder: a frozen fire-id skip set
    else:
        bd_ids = set()
    return use_p2, p2_ids, use_bar_dur, bd_ids, ss_model


def simulate_book(
    df,
    all_days,
    spec,
    unit_stats,
    sig_class_map=None,
    p2_skip_set=None,
    p2_v2_skip_set=None,
    bar_dur_skip_set=None,
    blind_mask=None,
    return_reasons=False,
    day_gate=None,
    allow_types=None,
    override_tell_exempt=None,
):
    """Run one tournament book causally across df (sorted by eff_session_date, fired_ts, id).

    When return_reasons=False (backward-compatible), returns boolean taken mask.
    When return_reasons=True, returns (taken_mask, reasons_array) with per-fire deciding-layer code.
    Hooks (default to existing behaviour):
      - day_gate: (mask, reasons) tuple or boolean mask replacing the S2/compute_book_day_gate day_mask.
      - allow_types: iterable of setup_type names (or 'PREFIX_*') whose DEMOTED suppression is lifted.
      - override_tell_exempt: explicit flag (default False; AMT_TELL_* stays EXEMPT_FROZEN unless True).
    """
    n = len(df)
    if n == 0:
        empty_m = np.zeros(0, dtype=bool)
        return (empty_m, np.empty(0, dtype=object)) if return_reasons else empty_m

    if day_gate is not None:
        if isinstance(day_gate, tuple):
            day_mask = np.asarray(day_gate[0], dtype=bool)
            day_reasons = np.asarray(day_gate[1], dtype=object)
        else:
            day_mask = np.asarray(day_gate, dtype=bool)
            day_reasons = np.where(day_mask, 'TAKEN', 'DAY_BENCHED').astype(object)
        prop_lim = spec.get('prop_risk_limit')
        prop_blocked = np.zeros(n, dtype=bool)
        if prop_lim is not None:
            udirs_arr = df['unit_dir'].astype(str).values
            dates_arr = df['eff_session_date'].astype(str).values
            lim_f = float(prop_lim)
            for i in range(n):
                st = unit_stats.get((udirs_arr[i], dates_arr[i]))
                if st and st['p95_loss'] > lim_f:
                    prop_blocked[i] = True
    else:
        day_mask, day_reasons, prop_blocked = compute_book_day_gate(df, all_days, spec, unit_stats)

    use_offday = spec.get('intraday_brake') == 'off_for_day'
    cd_cfg = spec.get('refire_cooldown')
    use_p2, p2_ids, use_bar_dur, bd_ids, ss_model = compute_book_skip_ids(df, spec, p2_skip_set, p2_v2_skip_set, bar_dur_skip_set)
    dll = float(spec['dll']) if spec.get('dll') is not None else None
    allow_demoted = bool(spec.get('allow_demoted', False))
    eff_allow = allow_types if allow_types is not None else spec.get('allow_types')
    parsed_allow = parse_allow_types(eff_allow)
    eff_override_tell = bool(override_tell_exempt) if override_tell_exempt is not None else bool(spec.get('override_tell_exempt', False))
    exempt_frozen = False if eff_override_tell else bool(spec.get('exempt_frozen', True))
    bmask = np.asarray(blind_mask, dtype=bool) if blind_mask is not None else compute_blind_mask(df)

    ids = df['id'].astype(int).values
    dates = df['eff_session_date'].astype(str).values
    udirs = df['unit_dir'].astype(str).values
    stypes = df['setup_type'].astype(str).values if 'setup_type' in df.columns else np.full(n, '', dtype=object)
    fired_ns = pd.to_datetime(df['fired_ts']).values.astype('datetime64[ns]').astype(np.int64)
    exit_ns = pd.to_datetime(df['exit_abs']).values.astype('datetime64[ns]').astype(np.int64)
    ys = df['y'].values.astype(float)

    sig_cls = [
        (sig_class_map.get(int(fid), 'NEUTRAL') if sig_class_map else 'NEUTRAL')
        for fid in ids
    ]
    if 'sig_class_mix' in df.columns and sig_class_map is None:
        sig_cls = df['sig_class_mix'].astype(str).values.tolist()

    taken = np.zeros(n, dtype=bool)
    reasons = np.full(n, 'TAKEN', dtype=object)

    start_i = 0
    while start_i < n:
        cur_d = dates[start_i]
        end_i = start_i + 1
        while end_i < n and dates[end_i] == cur_d:
            end_i += 1

        sess_heap = []
        sess_realized = 0.0
        unit_pending = defaultdict(list)
        unit_resolved = defaultdict(list)
        last_taken_ns = {}

        for i in range(start_i, end_i):
            t_f = int(fired_ns[i])
            u = udirs[i]
            st_name = stypes[i]

            while sess_heap and sess_heap[0][0] < t_f:
                _, _, p_pnl = heapq.heappop(sess_heap)
                sess_realized += p_pnl

            if use_offday and unit_pending[u]:
                still, newly = [], []
                for item in unit_pending[u]:
                    if item[0] < t_f:
                        newly.append(item)
                    else:
                        still.append(item)
                unit_pending[u] = still
                if newly:
                    newly.sort(key=lambda x: (x[0], x[1]))
                    for _, _, sc in newly:
                        if sc != 'NEUTRAL':
                            unit_resolved[u].append(sc)

            if bmask[i]:
                reasons[i] = 'MASKED_BLIND'
                continue

            if not allow_demoted and is_demoted_setup(st_name) and not is_type_allowed(st_name, parsed_allow):
                reasons[i] = 'DEMOTED'
                continue

            if exempt_frozen and is_exempt_frozen_setup(st_name):
                if dll is not None and sess_realized <= -dll:
                    reasons[i] = 'DLL_1K'
                    continue
                taken[i] = True
                reasons[i] = 'EXEMPT_FROZEN'
                heapq.heappush(sess_heap, (int(exit_ns[i]), int(ids[i]), float(ys[i])))
                continue

            if not day_mask[i]:
                reasons[i] = day_reasons[i]
                continue

            if prop_blocked[i]:
                reasons[i] = 'PROP_RISK_CAP'
                continue

            if use_offday:
                res_u = unit_resolved[u]
                first_two = res_u[:2]
                n_loss = sum(1 for sc in res_u if sc in ('FAIR-FIGHT', 'RUN_OVER'))
                if n_loss >= 2 or ('RUN_OVER' in first_two):
                    reasons[i] = 'OFF_FOR_DAY'
                    continue

            if cd_cfg is not None:
                prev_ns = last_taken_ns.get(u)
                if prev_ns is not None:
                    cd_min = float((unit_stats.get((u, cur_d)) or {}).get('cooldown_min', 0.0))
                    if (t_f - prev_ns) < cd_min * 60e9:
                        reasons[i] = 'REFIRE_COOLDOWN'
                        continue

            if use_p2 and int(ids[i]) in p2_ids:
                reasons[i] = 'SIGNAL_SKIP_P2'
                continue

            if use_bar_dur and int(ids[i]) in bd_ids:
                reasons[i] = 'SIGNAL_SKIP_MECH' if ss_model == 'mechanics_dims' else 'SIGNAL_SKIP_BAR_DUR'
                continue

            if dll is not None and sess_realized <= -dll:
                reasons[i] = 'DLL_1K'
                continue

            taken[i] = True
            reasons[i] = 'TAKEN'
            last_taken_ns[u] = t_f
            heapq.heappush(sess_heap, (int(exit_ns[i]), int(ids[i]), float(ys[i])))
            if use_offday:
                unit_pending[u].append((int(exit_ns[i]), int(ids[i]), sig_cls[i]))

        start_i = end_i

    return (taken, reasons) if return_reasons else taken


def compute_book_metrics(df, mask):
    """Compute net, max trailing DD, Prop Score = net - 1.5 * DD, trades, fires, sessions, curve."""
    if len(df) == 0:
        return {'net': 0.0, 'max_trailing_dd': 0.0, 'prop_score': 0.0, 'trades': 0, 'fires': 0, 'sessions': 0, 'curve': []}
    m = np.asarray(mask, dtype=bool)
    pnl = np.where(m, df['y'].values.astype(float), 0.0)
    dates = df['eff_session_date'].astype(str).values
    daily = pd.Series(pnl).groupby(dates, sort=True).sum()
    stats = ib._equity_stats(daily)
    net = float(stats['net_dollars'])
    dd = float(stats['max_drawdown'])
    prop_score = round(net - PROP_DD_WEIGHT * dd, 2)
    return {
        'net': round(net, 2),
        'max_trailing_dd': round(dd, 2),
        'prop_score': prop_score,
        'trades': int(m.sum()),
        'fires': int(len(df)),
        'sessions': int(len(daily)),
        'curve': [[str(k), round(float(v), 2)] for k, v in daily.cumsum().items()],
    }


def simulate_random_placebo(df, mask_b0, n_seeds=N_RAND_SEEDS, seed_base=RAND_SEED):
    """Day-level matched placebo: per unit, B0's ON-day count and per-day take counts on random fire-days (200 seeds)."""
    if len(df) == 0:
        return {
            'net': 0.0, 'net_p10': 0.0, 'net_p90': 0.0,
            'max_trailing_dd': 0.0, 'dd_p10': 0.0, 'dd_p90': 0.0,
            'prop_score': 0.0, 'prop_score_p10': 0.0, 'prop_score_p90': 0.0,
            'trades': 0, 'fires': 0, 'sessions': 0, 'seeds': int(n_seeds),
            'b0_net_pct': None, 'b0_ps_pct': None,
            'curve': [], 'curve_p10': [], 'curve_p90': [],
        }

    m0 = np.asarray(mask_b0, dtype=bool)
    ys = df['y'].values.astype(float)
    dates = df['eff_session_date'].astype(str).values
    uniq_days = sorted(set(dates.tolist()))
    day_map = {d: i for i, d in enumerate(uniq_days)}
    day_codes = np.array([day_map[d] for d in dates], dtype=np.int64)
    n_days = len(uniq_days)

    # Day-level matched placebo (Claude 2026-11-26 audit): B0 decides by DAY, so a fire-level
    # shuffle gives a band that is too narrow. Per unit keep B0's number of ON days and its
    # per-day take counts; draw the ON days at random from the unit's fire-days and take the
    # first k fires of each drawn day (off-day / DLL truncate from the start of a day too).
    udirs = df['unit_dir'].astype(str).values
    unit_groups = []
    for u in sorted(set(udirs.tolist())):
        idxs = np.flatnonzero(udirs == u)
        if int(m0[idxs].sum()) == 0:
            continue
        u_days = day_codes[idxs]
        fire_days = np.unique(u_days)
        on_days = np.unique(u_days[m0[idxs]])
        ks = np.array([int((m0[idxs] & (u_days == dc)).sum()) for dc in on_days], dtype=np.int64)
        by_day = {int(dc): idxs[u_days == dc] for dc in fire_days}
        unit_groups.append((fire_days, ks, by_day))

    counts = np.zeros(n_seeds, dtype=np.int64)
    nets = np.zeros(n_seeds, dtype=float)
    dds = np.zeros(n_seeds, dtype=float)
    pss = np.zeros(n_seeds, dtype=float)
    cums = np.zeros((n_seeds, n_days), dtype=float)

    for s in range(n_seeds):
        rng = np.random.default_rng(int(seed_base) + s)
        m = np.zeros(len(df), dtype=bool)
        for fire_days, ks, by_day in unit_groups:
            # J109 fix: a drawn day with fewer fires than its take count used to be truncated silently (placebo took
            # ~17% fewer trades than B0). The shortfall now carries to other random days so the count matches B0.
            perm = rng.permutation(fire_days)
            used = {}
            deficit = 0
            for dc, k in zip(perm[:len(ks)], rng.permutation(ks)):
                t = min(int(k), len(by_day[int(dc)]))
                used[int(dc)] = t
                deficit += int(k) - t
            for dc in perm:
                if deficit <= 0:
                    break
                room = len(by_day[int(dc)]) - used.get(int(dc), 0)
                if room > 0:
                    add = min(room, deficit)
                    used[int(dc)] = used.get(int(dc), 0) + add
                    deficit -= add
            for dc, t in used.items():
                m[by_day[dc][:t]] = True
        counts[s] = int(m.sum())
        daily_s = np.bincount(day_codes, weights=np.where(m, ys, 0.0), minlength=n_days)
        cum_s = np.cumsum(daily_s)
        peaks = np.maximum.accumulate(np.insert(cum_s, 0, 0.0))[1:]
        dd_s = float(np.max(np.maximum(0.0, peaks - cum_s))) if n_days > 0 else 0.0
        net_s = float(daily_s.sum())
        nets[s] = net_s
        dds[s] = dd_s
        pss[s] = net_s - PROP_DD_WEIGHT * dd_s
        cums[s] = cum_s

    b0_daily = np.bincount(day_codes, weights=np.where(m0, ys, 0.0), minlength=n_days)
    b0_cum = np.cumsum(b0_daily)
    b0_peaks = np.maximum.accumulate(np.insert(b0_cum, 0, 0.0))[1:]
    b0_dd = float(np.max(np.maximum(0.0, b0_peaks - b0_cum))) if n_days > 0 else 0.0
    b0_net = float(b0_daily.sum())
    b0_ps = b0_net - PROP_DD_WEIGHT * b0_dd

    med_c = np.percentile(cums, 50.0, axis=0)
    p10_c = np.percentile(cums, 10.0, axis=0)
    p90_c = np.percentile(cums, 90.0, axis=0)

    return {
        'net': round(float(np.median(nets)), 2),
        'net_p10': round(float(np.percentile(nets, 10.0)), 2),
        'net_p90': round(float(np.percentile(nets, 90.0)), 2),
        'max_trailing_dd': round(float(np.median(dds)), 2),
        'dd_p10': round(float(np.percentile(dds, 10.0)), 2),
        'dd_p90': round(float(np.percentile(dds, 90.0)), 2),
        'prop_score': round(float(np.median(pss)), 2),
        'prop_score_p10': round(float(np.percentile(pss, 10.0)), 2),
        'prop_score_p90': round(float(np.percentile(pss, 90.0)), 2),
        'trades': int(np.median(counts)) if n_seeds else int(m0.sum()),
        'trades_b0': int(m0.sum()),
        'fires': int(len(df)),
        'sessions': n_days,
        'seeds': int(n_seeds),
        'b0_net_pct': round(float(np.mean(nets <= b0_net) * 100.0), 1),
        'b0_ps_pct': round(float(np.mean(pss <= b0_ps) * 100.0), 1),
        'curve': [[d, round(float(v), 2)] for d, v in zip(uniq_days, med_c)],
        'curve_p10': [[d, round(float(v), 2)] for d, v in zip(uniq_days, p10_c)],
        'curve_p90': [[d, round(float(v), 2)] for d, v in zip(uniq_days, p90_c)],
    }


def simulate_prop_eval(
    df,
    mask_b0,
    trailing_dd=PROP_EVAL_TRAILING_DD_USD,
    target=PROP_EVAL_TARGET_USD,
    locked_floor=PROP_EVAL_LOCKED_FLOOR_USD,
):
    """Evaluate B0 under the $2k EOD trailing DD / $3k target prop evaluation rules (restarting after each bust/pass)."""
    if len(df) == 0:
        return {
            'net': 0.0, 'max_trailing_dd': 0.0, 'prop_score': 0.0,
            'trades': 0, 'fires': 0, 'sessions': 0,
            'busts': 0, 'passes': 0,
            'days_to_bust': [], 'days_to_pass': [],
            'avg_days_to_bust': None, 'avg_days_to_pass': None,
            'current_equity': 0.0, 'current_floor': -float(trailing_dd),
            'current_cushion': float(trailing_dd),
            'curve': [],
        }

    m0 = np.asarray(mask_b0, dtype=bool)
    all_days = sorted(df['eff_session_date'].astype(str).unique().tolist())
    work = df.copy()
    work['_b0'] = m0
    work['_exit_ns'] = pd.to_datetime(work['exit_abs']).values.astype('datetime64[ns]').astype(np.int64)
    work['_fired_ns'] = pd.to_datetime(work['fired_ts']).values.astype('datetime64[ns]').astype(np.int64)
    has_mae = 'mae_pts_LIVE' in work.columns

    realized = 0.0
    best_eod = 0.0
    floor = min(float(locked_floor), best_eod - float(trailing_dd))
    days_in_attempt = 0
    busts = 0
    passes = 0
    days_to_bust = []
    days_to_pass = []
    eval_total_net = 0.0
    eval_trades = 0
    max_dd_seen = 0.0
    peak_eq = 0.0
    curve = []

    day_map = {
        d: g[g['_b0']].sort_values(['_exit_ns', '_fired_ns', 'id'], kind='mergesort')
        for d, g in work.groupby(work['eff_session_date'].astype(str), sort=True)
    }

    for d in all_days:
        days_in_attempt += 1
        dg = day_map.get(d)
        ended_eq = None
        if dg is not None and len(dg) > 0:
            for r in dg.itertuples():
                y_val = float(r.y)
                mae_pts = float(getattr(r, 'mae_pts_LIVE', 0.0) or 0.0) if has_mae and pd.notna(getattr(r, 'mae_pts_LIVE', np.nan)) else 0.0
                mae_usd = max(0.0, mae_pts * 2.0)

                if realized - mae_usd <= floor:
                    busts += 1
                    days_to_bust.append(days_in_attempt)
                    ended_eq = floor
                    max_dd_seen = max(max_dd_seen, peak_eq - floor)
                    break

                realized += y_val
                eval_total_net += y_val
                eval_trades += 1
                peak_eq = max(peak_eq, realized)
                max_dd_seen = max(max_dd_seen, peak_eq - realized)

                if realized <= floor:
                    busts += 1
                    days_to_bust.append(days_in_attempt)
                    ended_eq = realized
                    break
                if realized >= float(target):
                    passes += 1
                    days_to_pass.append(days_in_attempt)
                    ended_eq = realized
                    break

        if ended_eq is not None:
            curve.append([d, round(float(ended_eq), 2)])
            realized = 0.0
            best_eod = 0.0
            floor = min(float(locked_floor), best_eod - float(trailing_dd))
            days_in_attempt = 0
            peak_eq = 0.0
        else:
            best_eod = max(best_eod, realized)
            floor = min(float(locked_floor), best_eod - float(trailing_dd))
            curve.append([d, round(float(realized), 2)])

    cur_cushion = round(float(realized - floor), 2)
    return {
        'net': round(float(eval_total_net), 2),
        'max_trailing_dd': round(float(max_dd_seen), 2),
        'prop_score': round(float(eval_total_net - PROP_DD_WEIGHT * max_dd_seen), 2),
        'trades': int(eval_trades),
        'fires': int(len(df)),
        'sessions': len(all_days),
        'busts': int(busts),
        'passes': int(passes),
        'days_to_bust': days_to_bust,
        'days_to_pass': days_to_pass,
        'avg_days_to_bust': round(float(np.mean(days_to_bust)), 1) if days_to_bust else None,
        'avg_days_to_pass': round(float(np.mean(days_to_pass)), 1) if days_to_pass else None,
        'current_equity': round(float(realized), 2),
        'current_floor': round(float(floor), 2),
        'current_cushion': cur_cushion,
        'curve': curve,
    }


def is_cascade_disagreement(reason_champ, reason_chal, champ_spec, chal_spec):
    """True when disagreement occurs solely because prior fires changed DLL or off-for-the-day state."""
    if (reason_champ == 'DLL_1K' or reason_chal == 'DLL_1K') and (champ_spec.get('dll') == chal_spec.get('dll')):
        return True
    if (reason_champ == 'OFF_FOR_DAY' or reason_chal == 'OFF_FOR_DAY') and (
        champ_spec.get('intraday_brake') == chal_spec.get('intraday_brake')
    ):
        return True
    return False


def score_challenger_vs_champion(df, mask_chal, mask_champ, champ_dd, chal_dd, n_boot=N_BOOT, seed=BOOT_SEED, nq_moves=None):
    """Paired delta ONLY on disagreed fires, day-clustered SE/z-score, day-block CI80, jackknife, and p_boot.
    nq_moves ({eff_d: NQ session points}, beta_split.nq_session_moves): adds up_down_delta + passes_both_directions (E1);
    None leaves passes_both_directions None, which evaluate_challenger_status treats as not yet checked (no PROMOTE)."""
    dd_diff = round(float(chal_dd - champ_dd), 2)
    if len(df) == 0:
        return {
            'n_disagreed': 0, 'n_disagreed_sessions': 0, 'n_sessions': 0,
            'delta': 0.0, 'se_delta': None, 'z_score': None, 'ci80': None,
            'p_boot': None, 'p_holm': None, 'holm_pass': False,
            'jackknife_delta': None, 'best_day_delta': None, 'best_day_date': None, 'jackknife_pass': False,
            'dd_diff': dd_diff, 'up_down_delta': None, 'passes_both_directions': None,
        }
    m0 = np.asarray(mask_champ, dtype=bool)
    mk = np.asarray(mask_chal, dtype=bool)
    dis = (mk != m0)
    n_dis = int(dis.sum())
    n_sessions = int(df['eff_session_date'].astype(str).nunique())
    if n_dis == 0:
        return {
            'n_disagreed': 0, 'n_disagreed_sessions': 0, 'n_sessions': n_sessions,
            'delta': 0.0, 'se_delta': None, 'z_score': None, 'ci80': None,
            'p_boot': None, 'p_holm': None, 'holm_pass': False,
            'jackknife_delta': None, 'best_day_delta': None, 'best_day_date': None, 'jackknife_pass': False,
            'dd_diff': dd_diff, 'up_down_delta': None, 'passes_both_directions': None,
        }

    y_dis = df['y'].values.astype(float)[dis]
    d_dis = np.where(mk[dis], y_dis, 0.0) - np.where(m0[dis], y_dis, 0.0)
    dates_dis = df['eff_session_date'].astype(str).values[dis]
    day_series = pd.Series(d_dis).groupby(dates_dis, sort=True).sum()
    day_deltas = day_series.values.astype(float)
    g_days = int(len(day_deltas))
    delta = float(day_deltas.sum())

    best_idx = int(np.argmax(day_deltas))
    best_day_delta = round(float(day_deltas[best_idx]), 2)
    best_day_date = str(day_series.index[best_idx])
    if g_days >= 2:
        jackknife_delta = round(float(delta - float(day_deltas[best_idx])), 2)
        jackknife_pass = bool(jackknife_delta > 0.0)
        se_delta = float(math.sqrt(g_days * float(np.var(day_deltas, ddof=1))))
        z_score = round(delta / se_delta, 3) if se_delta > 0 else None
        rng = np.random.default_rng(seed)
        idx = rng.integers(0, g_days, size=(n_boot, g_days))
        boot_sums = day_deltas[idx].sum(axis=1)
        lo, hi = np.percentile(boot_sums, [10.0, 90.0])
        ci80 = [round(float(lo), 2), round(float(hi), 2)]
        p_boot = round(float((1 + np.sum(boot_sums <= 0.0)) / (n_boot + 1)), 4)
        se_out = round(se_delta, 2)
    else:
        jackknife_delta = None
        jackknife_pass = False
        se_out, z_score, ci80, p_boot = None, None, None, None

    ud, both = None, None
    if nq_moves is not None:
        all_sess = sorted(df['eff_session_date'].astype(str).unique().tolist())
        ud = BS.up_down_split(day_series.reindex(all_sess, fill_value=0.0), nq_moves)
        both = BS.passes_both_directions(ud) if ud.get('n_days', 0) >= 3 else None

    return {
        'n_disagreed': n_dis,
        'n_disagreed_sessions': g_days,
        'n_sessions': n_sessions,
        'delta': round(delta, 2),
        'se_delta': se_out,
        'z_score': z_score,
        'ci80': ci80,
        'p_boot': p_boot,
        'p_holm': None,
        'holm_pass': False,
        'jackknife_delta': jackknife_delta,
        'best_day_delta': best_day_delta,
        'best_day_date': best_day_date,
        'jackknife_pass': jackknife_pass,
        'dd_diff': dd_diff,
        'up_down_delta': ud,
        'passes_both_directions': both,
    }


def apply_holm_stepdown(comps, alpha=ALPHA_HOLM):
    """Apply Holm-Bonferroni step-down across concurrent active challengers in-place."""
    m = len(comps)
    if m == 0:
        return comps
    pvals = [float(c['p_boot']) if c.get('p_boot') is not None else 1.0 for c in comps]
    order = sorted(range(m), key=lambda i: pvals[i])
    running_max = 0.0
    for rank, idx in enumerate(order):
        adj = min(1.0, (m - rank) * pvals[idx])
        running_max = max(running_max, adj)
        comps[idx]['p_holm'] = round(float(running_max), 4)
        comps[idx]['holm_pass'] = bool(comps[idx].get('p_boot') is not None and running_max <= alpha)
    return comps


def evaluate_challenger_status(comp):
    """Apply preregistered Amendment 1 KILL / PROMOTE flags to a forward disagreed-fire comparison dict."""
    n_dis = int(comp.get('n_disagreed', 0))
    n_sess = int(comp.get('n_sessions', 0))
    n_dis_sess = int(comp.get('n_disagreed_sessions', 0))
    delta = float(comp.get('delta', 0.0))
    z = comp.get('z_score')
    ci80 = comp.get('ci80')
    dd_diff = float(comp.get('dd_diff', 0.0))
    jk_pass = bool(comp.get('jackknife_pass', False))
    holm_pass = bool(comp.get('holm_pass', False))

    if n_dis >= KILL_MIN_DISAGREED:
        if (z is not None and z < KILL_Z_THRESH) or (dd_diff > KILL_DD_WORSE_USD):
            reason = 'DD_WORSE_GT_500' if dd_diff > KILL_DD_WORSE_USD else 'DELTA_LT_NEG_1_5_SIGMA'
            return 'KILL', reason

    if (
        n_dis >= PROMOTE_MIN_DISAGREED
        and n_sess >= PROMOTE_MIN_SESSIONS
        and n_dis_sess >= PROMOTE_MIN_DISAGREED_SESSIONS
        and delta > 0.0
        and ci80 is not None
        and ci80[0] > 0.0
        and dd_diff <= 0.0
        and jk_pass
        and holm_pass
    ):
        # E1 (decision alpha_gate_up_down_split_20261127): the forward delta must be positive on up days AND down days.
        both = comp.get('passes_both_directions')
        if both is None:
            return 'RUNNING', 'DIRECTION_CHECK_MISSING'
        if not both:
            return 'RUNNING', 'FAILS_UP_OR_DOWN_DAYS'
        return 'PROMOTE_READY', 'BEATS_B0_FORWARD'

    return 'RUNNING', None


def build_disagreement_detail(
    df,
    mask_chal,
    mask_champ,
    reasons_chal,
    reasons_champ,
    champ_spec,
    chal_spec,
    type_to_idx,
    unit_to_idx,
    inline_last_n_sessions=INLINE_FORWARD_FIRE_SESSIONS,
    include_fires=True,
):
    """Build compact per-unit, per-reason, per-day deltas, and (optional capped) fire rows vs B0."""
    if len(df) == 0:
        return {'by_unit': [], 'by_reason': [], 'days': [], 'fires': [], 'fires_truncated': 0}

    m0 = np.asarray(mask_champ, dtype=bool)
    mk = np.asarray(mask_chal, dtype=bool)
    dis = np.flatnonzero(mk != m0)
    if len(dis) == 0:
        return {'by_unit': [], 'by_reason': [], 'days': [], 'fires': [], 'fires_truncated': 0}

    ids = df['id'].astype(int).values
    dates = df['eff_session_date'].astype(str).values
    times = df['fired_ts'].astype(str).str.slice(11, 16).values
    stypes = df['setup_type'].astype(str).values if 'setup_type' in df.columns else np.full(len(df), '', dtype=object)
    udirs = df['unit_dir'].astype(str).values
    ys = df['y'].values.astype(float)

    unit_agg = {}
    reason_agg = {}
    day_agg = {}
    all_fire_rows = []
    cum_delta = 0.0

    for i in dis:
        r0 = str(reasons_champ[i])
        rk = str(reasons_chal[i])
        cas = is_cascade_disagreement(r0, rk, champ_spec, chal_spec)
        cas_i = 1 if cas else 0
        y_val = float(ys[i])
        delta_i = (y_val if mk[i] else 0.0) - (y_val if m0[i] else 0.0)
        cum_delta += delta_i

        d_str = str(dates[i])
        u_idx = int(unit_to_idx[str(udirs[i])])
        t_idx = int(type_to_idx[str(stypes[i])])
        r0_idx = int(REASON_TO_IDX.get(r0, 0))
        rk_idx = int(REASON_TO_IDX.get(rk, 0))

        ua = unit_agg.get(u_idx)
        if ua is None:
            unit_agg[u_idx] = [u_idx, 1, delta_i, cas_i, 1 if mk[i] else 0, 1 if m0[i] else 0]
        else:
            ua[1] += 1
            ua[2] += delta_i
            ua[3] += cas_i
            ua[4] += 1 if mk[i] else 0
            ua[5] += 1 if m0[i] else 0

        r_key = (r0_idx, rk_idx)
        ra = reason_agg.get(r_key)
        if ra is None:
            reason_agg[r_key] = [r0_idx, rk_idx, 1, delta_i, cas_i]
        else:
            ra[2] += 1
            ra[3] += delta_i
            ra[4] += cas_i

        da = day_agg.get(d_str)
        if da is None:
            day_agg[d_str] = [d_str, 1, delta_i, cum_delta, cas_i]
        else:
            da[1] += 1
            da[2] += delta_i
            da[3] = cum_delta
            da[4] += cas_i

        if include_fires:
            all_fire_rows.append([
                int(ids[i]),
                d_str,
                str(times[i]),
                t_idx,
                u_idx,
                r0_idx,
                rk_idx,
                cas_i,
                round(y_val, 2),
                round(delta_i, 2),
                round(cum_delta, 2),
            ])

    by_unit = sorted(
        [[u, n_, round(d_, 2), c_, tk_, t0_] for u, n_, d_, c_, tk_, t0_ in unit_agg.values()],
        key=lambda x: (-abs(x[2]), -x[1], x[0]),
    )
    by_reason = sorted(
        [[r0, rk, n_, round(d_, 2), c_] for r0, rk, n_, d_, c_ in reason_agg.values()],
        key=lambda x: (-x[2], -abs(x[3]), x[0], x[1]),
    )
    days = [
        [d_, n_, round(dd_, 2), round(cd_, 2), c_]
        for d_, n_, dd_, cd_, c_ in sorted(day_agg.values(), key=lambda x: x[0])
    ]

    fires_out = []
    truncated = 0
    if include_fires and all_fire_rows:
        if inline_last_n_sessions and inline_last_n_sessions > 0:
            sess_dates = sorted({r[1] for r in all_fire_rows})
            keep_dates = set(sess_dates[-int(inline_last_n_sessions):])
            fires_out = [r for r in all_fire_rows if r[1] in keep_dates]
            truncated = len(all_fire_rows) - len(fires_out)
        else:
            fires_out = all_fire_rows

    return {
        'by_unit': by_unit,
        'by_reason': by_reason,
        'days': days,
        'fires': fires_out,
        'fires_truncated': int(truncated),
    }


def process_kill_autopsy(state, slot, comp, champ_metrics, chal_metrics, kill_date, queue_cfg=None):
    """Log autopsy for a killed challenger, free the slot, and pull next queued idea if available."""
    slot_state = state['slots'][slot]
    chal = slot_state.get('challenger')
    autopsy = {
        'slot': slot,
        'challenger_id': chal['id'] if chal else None,
        'challenger_name': chal['name'] if chal else None,
        'start_date': slot_state.get('slot_start_date'),
        'kill_date': str(kill_date),
        'reason': comp.get('status_reason'),
        'n_disagreed': comp.get('n_disagreed'),
        'delta': comp.get('delta'),
        'z_score': comp.get('z_score'),
        'ci80': comp.get('ci80'),
        'p_holm': comp.get('p_holm'),
        'dd': chal_metrics.get('max_trailing_dd'),
        'champion_dd': champ_metrics.get('max_trailing_dd'),
        'prop_score': chal_metrics.get('prop_score'),
    }
    state.setdefault('autopsies', []).append(autopsy)
    next_sess = OSJ.next_trading_day(str(kill_date))
    nxt = _pop_next_queued(state, queue_cfg, preferred_clock=slot_state.get('clock'))
    if nxt is not None:
        slot_state['challenger'] = nxt
        slot_state['slot_start_date'] = next_sess
        slot_state['status'] = 'RUNNING'
    else:
        slot_state['challenger'] = None
        slot_state['slot_start_date'] = next_sess
        slot_state['status'] = 'OPEN'
    return autopsy


def slot_blind_info(challenger_cfg, counts_path=None):
    """Amendment 7: a challenger with params.blind_until = {key, field, min} is BLIND while public/forward_shadow_counts.json[key][field] < min
    (missing / unreadable = blind, fail-closed). A blind slot is left out of books, challengers, Holm, kill / promote and the fire tape;
    only counts are written (blindSlots)."""
    bu = ((challenger_cfg or {}).get('params') or {}).get('blind_until')
    if not bu:
        return None
    fp = counts_path or os.path.join(ROOT, 'public', 'forward_shadow_counts.json')
    try:
        val = json.load(open(fp)).get(bu['key'], {}).get(bu['field'])
    except Exception:
        val = None
    if val is not None and float(val) >= float(bu['min']):
        return None
    return {'until': f"{bu['key']}.{bu['field']} >= {bu['min']}", 'now': val}


def _dump_lab_context(path, work, all_days, unit_stats, sig_class_map, p2_skip_set, p2_v2_skip_set, blind_mask, champ_spec,
                      b0_mask, b0_reasons, forward_start):
    """Research Lab P5: pickle B0's exact inputs. Outcomes of blind-masked fires are zeroed (fail-closed): B0 must never take one."""
    import pickle
    bm = np.asarray(blind_mask, dtype=bool) if blind_mask is not None else np.zeros(len(work), dtype=bool)
    assert not (np.asarray(b0_mask, dtype=bool) & bm).any(), 'B0 took a blind-masked fire'
    w = work.copy()
    for c in [c for c in w.columns if c == 'y' or c.startswith(('dollars_', 'outcome_', 'exit_', 'mae_pts_', 'mfe_pts_'))]:
        if pd.api.types.is_numeric_dtype(w[c]):
            w.loc[bm, c] = 0.0
        else:
            w.loc[bm, c] = None
    ctx = {'built_at': dt.datetime.now(dt.timezone.utc).isoformat(), 'work': w, 'all_days': all_days, 'unit_stats': unit_stats,
           'sig_class_map': sig_class_map, 'p2_skip_set': p2_skip_set, 'p2_v2_skip_set': p2_v2_skip_set, 'blind_mask': bm,
           'champ_spec': champ_spec, 'b0_mask': np.asarray(b0_mask, dtype=bool), 'b0_reasons': b0_reasons, 'forward_start': forward_start}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + '.tmp', 'wb') as fh:
        pickle.dump(ctx, fh, protocol=pickle.HIGHEST_PROTOCOL)
    os.replace(path + '.tmp', path)


def run_tournament_from_frames(
    df,
    state,
    sig_class_map=None,
    p2_skip_set=None,
    p2_v2_skip_set=None,
    bar_dur_skip_set=None,
    queue_cfg=None,
    forward_start=FORWARD_START,
    apply_kills=True,
    n_rand_seeds=N_RAND_SEEDS,
    nq_moves=None,
    context_out=None,
):
    """Pure end-to-end tournament v2 computation on prepared fires DataFrame (unit-testable without DB).
    context_out (2026-12-04, Research Lab P5): when set, the exact B0 inputs (prepared fires, days, unit stats, skip sets, champion spec,
    B0 mask) are pickled there so the Lab Strategy Builder replays B0 with this same simulate_book (hr-022 / hr-073); blind-masked fires'
    outcomes are zeroed in the dump (B0 never takes them; asserted)."""
    work = df.sort_values(['eff_session_date', 'fired_ts', 'id'], kind='mergesort').reset_index(drop=True)
    all_days = sorted(work['eff_session_date'].astype(str).unique().tolist())
    last_sd = all_days[-1] if all_days else None
    target_sd = OSJ.next_trading_day(last_sd) if last_sd else forward_start
    tier_days = all_days + ([target_sd] if target_sd not in all_days else [])

    unit_stats = compute_causal_unit_stats_by_day(work, tier_days, prop_risk_limit=PROP_RISK_LIMIT_USD)
    blind_mask = compute_blind_mask(work)

    types_dict = sorted(work['setup_type'].astype(str).unique().tolist()) if 'setup_type' in work.columns else []
    if '' not in types_dict:
        types_dict = types_dict + ['']
    units_dict = sorted(work['unit_dir'].astype(str).unique().tolist()) if len(work) else []
    type_to_idx = {t: i for i, t in enumerate(types_dict)}
    unit_to_idx = {u: i for i, u in enumerate(units_dict)}

    b1_spec = {
        'id': 'b1_zero_tuition',
        'name': 'B1 Zero-Tuition',
        'day_switch': 's2_zero_tuition',
        'prop_risk_limit': None,
        'env_gate': None,
        'intraday_brake': 'off_for_day',
        'refire_cooldown': None,
        'signal_skip': None,
        'dll': DAILY_LOSS_LIMIT_USD,
        'allow_demoted': False,
        'exempt_frozen': True,
    }
    allon_spec = {
        'id': 'b_allon_dll1k',
        'name': 'B_ALLON Always-On ($1k DLL)',
        'day_switch': 'none',
        'prop_risk_limit': None,
        'env_gate': None,
        'intraday_brake': 'none',
        'refire_cooldown': None,
        'signal_skip': None,
        'dll': DAILY_LOSS_LIMIT_USD,
        'allow_demoted': True,
        'exempt_frozen': False,
    }

    champ_spec = dict(DEFAULT_CHAMPION_SPEC)
    champ_spec.update(state.get('champion') or {})

    books_spec = {
        'B0': champ_spec,
        'B1': b1_spec,
        'B_ALLON': allon_spec,
    }
    for slot in ACTIVE_SLOTS:
        s_cfg = state['slots'][slot]
        if s_cfg.get('challenger') is not None:
            books_spec[slot] = build_challenger_book_spec(champ_spec, s_cfg['challenger'])
        else:
            books_spec[slot] = None

    masks = {}
    reasons = {}
    for bkey, bspec in books_spec.items():
        if bspec is not None:
            m_b, r_b = simulate_book(
                work, all_days, bspec, unit_stats,
                sig_class_map=sig_class_map, p2_skip_set=p2_skip_set,
                p2_v2_skip_set=p2_v2_skip_set,
                bar_dur_skip_set=bar_dur_skip_set,
                blind_mask=blind_mask, return_reasons=True,
            )
            masks[bkey] = m_b
            reasons[bkey] = r_b
        else:
            masks[bkey] = None
            reasons[bkey] = None
    if context_out:
        _dump_lab_context(context_out, work, all_days, unit_stats, sig_class_map, p2_skip_set, p2_v2_skip_set, blind_mask,
                          books_spec['B0'], masks['B0'], reasons['B0'], forward_start)

    dates_s = work['eff_session_date'].astype(str)
    rep_idx = (dates_s < forward_start).values
    fwd_idx = (dates_s >= forward_start).values
    df_rep = work[rep_idx].reset_index(drop=True)
    df_fwd = work[fwd_idx].reset_index(drop=True)

    blind_slots = {sl: bi for sl in ACTIVE_SLOTS
                   for bi in [slot_blind_info(state['slots'][sl].get('challenger'))] if bi is not None}
    blind_out = []
    books_out = []
    # Core books: B0, B1, B2..B7 (blind slots left out, Amendment 7)
    for bkey in ('B0', 'B1', *ACTIVE_SLOTS):
        if bkey in blind_slots:
            continue
        bspec = books_spec[bkey]
        role = 'champion' if bkey == 'B0' else ('benchmark' if bkey == 'B1' else 'challenger')
        if bspec is None:
            books_out.append({
                'book': bkey,
                'role': role,
                'promotable': False,
                'name': f'{bkey} (slot open)',
                'id': None,
                'status': 'OPEN',
                'forward': compute_book_metrics(df_fwd, np.zeros(len(df_fwd), dtype=bool)),
                'replay': None,
            })
            continue

        m_all = masks[bkey]
        fwd_m = compute_book_metrics(df_fwd, m_all[fwd_idx])
        rep_m = compute_book_metrics(df_rep, m_all[rep_idx])
        b_entry = {
            'book': bkey,
            'role': role,
            'promotable': role == 'challenger',
            'id': bspec['id'],
            'name': bspec['name'],
            'forward': fwd_m,
            'replay': rep_m,
        }
        if bkey == 'B1':
            b0_fwd = compute_book_metrics(df_fwd, masks['B0'][fwd_idx])
            b0_rep = compute_book_metrics(df_rep, masks['B0'][rep_idx])
            b1_fwd_comp = score_challenger_vs_champion(df_fwd, m_all[fwd_idx], masks['B0'][fwd_idx], b0_fwd['max_trailing_dd'], fwd_m['max_trailing_dd'], nq_moves=nq_moves)
            b1_rep_comp = score_challenger_vs_champion(df_rep, m_all[rep_idx], masks['B0'][rep_idx], b0_rep['max_trailing_dd'], rep_m['max_trailing_dd'], nq_moves=nq_moves)
            b1_fwd_comp['detail'] = build_disagreement_detail(
                df_fwd, m_all[fwd_idx], masks['B0'][fwd_idx],
                reasons['B1'][fwd_idx], reasons['B0'][fwd_idx],
                champ_spec, b1_spec, type_to_idx, unit_to_idx,
                inline_last_n_sessions=INLINE_FORWARD_FIRE_SESSIONS, include_fires=True,
            )
            b1_rep_comp['detail'] = build_disagreement_detail(
                df_rep, m_all[rep_idx], masks['B0'][rep_idx],
                reasons['B1'][rep_idx], reasons['B0'][rep_idx],
                champ_spec, b1_spec, type_to_idx, unit_to_idx,
                inline_last_n_sessions=0, include_fires=False,
            )
            b_entry['vs_b0'] = {'forward': b1_fwd_comp, 'replay': b1_rep_comp}
        books_out.append(b_entry)

    # Reality-check benchmark books (never promoted)
    books_out.append({
        'book': 'B_ALLON',
        'role': 'benchmark',
        'promotable': False,
        'id': allon_spec['id'],
        'name': allon_spec['name'],
        'forward': compute_book_metrics(df_fwd, masks['B_ALLON'][fwd_idx]),
        'replay': compute_book_metrics(df_rep, masks['B_ALLON'][rep_idx]),
    })
    books_out.append({
        'book': 'B_RAND',
        'role': 'benchmark',
        'promotable': False,
        'id': 'b_rand_placebo',
        'name': f'B_RAND Matched Placebo ({n_rand_seeds} seeds)',
        'forward': simulate_random_placebo(df_fwd, masks['B0'][fwd_idx], n_seeds=n_rand_seeds, seed_base=RAND_SEED),
        'replay': simulate_random_placebo(df_rep, masks['B0'][rep_idx], n_seeds=n_rand_seeds, seed_base=RAND_SEED),
    })
    books_out.append({
        'book': 'B_PROP_EVAL',
        'role': 'benchmark',
        'promotable': False,
        'id': 'b_prop_eval_2k_3k',
        'name': 'B_PROP_EVAL (B0 on $2k DD / $3k target)',
        'forward': simulate_prop_eval(df_fwd, masks['B0'][fwd_idx]),
        'replay': simulate_prop_eval(df_rep, masks['B0'][rep_idx]),
    })

    champ_rep = next(b['replay'] for b in books_out if b['book'] == 'B0')

    # First pass: score all active challengers so Holm step-down runs across concurrent slots
    active_entries = []
    challengers_out = []
    for slot in ACTIVE_SLOTS:
        s_cfg = state['slots'][slot]
        c_obj = s_cfg.get('challenger')
        clock = s_cfg.get('clock', 'fast')
        if c_obj is None:
            challengers_out.append({
                'slot': slot, 'clock': clock, 'id': None, 'name': 'Open slot (awaiting queue)',
                'status': 'OPEN', 'slot_start_date': s_cfg.get('slot_start_date'),
                'expected_dis_per_day': 0.0,
                'forward': None, 'replay': None,
            })
            continue

        slot_start = s_cfg.get('slot_start_date', forward_start)
        eff_fwd_mask = (dates_s >= max(forward_start, slot_start)).values
        if slot in blind_slots:                            # Amendment 7: counts only, no $, no Holm / kill / promote
            mk_b, m0_b = masks[slot][eff_fwd_mask], masks['B0'][eff_fwd_mask]
            dis = mk_b != m0_b
            blind_out.append({'slot': slot, 'clock': clock, 'id': c_obj['id'], 'name': c_obj['name'], 'status': 'BLIND',
                              'slot_start_date': slot_start, 'blind_until': blind_slots[slot]['until'], 'blind_now': blind_slots[slot]['now'],
                              'forward_counts': {'sessions': int(len(set(dates_s[eff_fwd_mask]))), 'trades': int(mk_b.sum()),
                                                 'n_disagreed': int(dis.sum()),
                                                 'n_disagreed_sessions': int(len(set(dates_s[eff_fwd_mask][dis])))}})
            continue
        df_slot_fwd = work[eff_fwd_mask].reset_index(drop=True)
        m0_sf = masks['B0'][eff_fwd_mask]
        mk_sf = masks[slot][eff_fwd_mask]
        r0_sf = reasons['B0'][eff_fwd_mask]
        rk_sf = reasons[slot][eff_fwd_mask]
        sf_b0_m = compute_book_metrics(df_slot_fwd, m0_sf)
        sf_bk_m = compute_book_metrics(df_slot_fwd, mk_sf)

        fwd_comp = score_challenger_vs_champion(
            df_slot_fwd, mk_sf, m0_sf, sf_b0_m['max_trailing_dd'], sf_bk_m['max_trailing_dd'], nq_moves=nq_moves
        )
        fwd_comp['detail'] = build_disagreement_detail(
            df_slot_fwd, mk_sf, m0_sf, rk_sf, r0_sf,
            champ_spec, books_spec[slot], type_to_idx, unit_to_idx,
            inline_last_n_sessions=INLINE_FORWARD_FIRE_SESSIONS, include_fires=True,
        )

        bk_rep = next(b['replay'] for b in books_out if b['book'] == slot)
        rep_comp = score_challenger_vs_champion(
            df_rep, masks[slot][rep_idx], masks['B0'][rep_idx],
            champ_rep['max_trailing_dd'], bk_rep['max_trailing_dd'], nq_moves=nq_moves
        )
        rep_comp['detail'] = build_disagreement_detail(
            df_rep, masks[slot][rep_idx], masks['B0'][rep_idx],
            reasons[slot][rep_idx], reasons['B0'][rep_idx],
            champ_spec, books_spec[slot], type_to_idx, unit_to_idx,
            inline_last_n_sessions=0, include_fires=False,
        )

        exp_rate = round(float(rep_comp['n_disagreed']) / max(1, int(rep_comp['n_sessions'])), 2)
        entry = {
            'slot': slot,
            'clock': clock,
            'id': c_obj['id'],
            'name': c_obj['name'],
            'replaces_layer': c_obj.get('replaces_layer'),
            'description': c_obj.get('description'),
            'slot_start_date': slot_start,
            'expected_dis_per_day': exp_rate,
            'forward': fwd_comp,
            'replay': rep_comp,
            '_sf_b0_m': sf_b0_m,
            '_sf_bk_m': sf_bk_m,
            '_has_fwd': len(df_slot_fwd) > 0,
        }
        active_entries.append(entry)
        challengers_out.append(entry)

    # Apply Holm across concurrent active challengers (forward & replay separately)
    apply_holm_stepdown([e['forward'] for e in active_entries], alpha=ALPHA_HOLM)
    apply_holm_stepdown([e['replay'] for e in active_entries], alpha=ALPHA_HOLM)

    for entry in active_entries:
        fwd_comp = entry['forward']
        status, reason = evaluate_challenger_status(fwd_comp)
        fwd_comp['status'] = status
        fwd_comp['status_reason'] = reason
        entry['status'] = status
        entry['status_reason'] = reason
        if apply_kills and status == 'KILL' and entry['_has_fwd']:
            process_kill_autopsy(
                state, entry['slot'], fwd_comp, entry['_sf_b0_m'], entry['_sf_bk_m'], last_sd, queue_cfg=queue_cfg
            )
        entry.pop('_sf_b0_m', None)
        entry.pop('_sf_bk_m', None)
        entry.pop('_has_fwd', None)

    # Nightly causal tier table for target_sd
    active_units = sorted(units_dict)
    tier_rows = []
    for u in active_units:
        st = unit_stats.get((u, target_sd))
        if st:
            tier_rows.append({'unit': u, **st})
    tier_rows.sort(key=lambda r: (r['tier'], -r['shadow_net'], r['unit']))
    tier_counts = {
        'tier1_prop_ready': sum(1 for r in tier_rows if r['tier'] == 1),
        'tier2_sim1_only': sum(1 for r in tier_rows if r['tier'] == 2),
        'tier3_quarantine': sum(1 for r in tier_rows if r['tier'] == 3),
        'total_units': len(tier_rows),
    }

    consumed_ids = set(state.get('consumed_queue_ids', []))
    q_waiting = [q for q in (queue_cfg or {}).get('queue', []) if q.get('id') not in consumed_ids]
    q_impl = [q for q in q_waiting if q.get('implemented', True) is not False and q.get('status') != 'PLACEHOLDER_NOT_BUILT']
    q_place = [q for q in q_waiting if q not in q_impl]

    # Fire tape (2026-11-26, user: the tournament chart should follow the Models tab's 1D / Intraday range
    # tabs too): every fire of the last FIRE_TAPE_SESSIONS sessions that at least one per-fire book took,
    # as [dateIdx, 'HH:MM' (fired, ET), $ LIVE, bookMask]; bit k = tape['books'][k] took it. Same masks as
    # the book curves (no second implementation). B_RAND / B_PROP_EVAL are daily-only (placebo median /
    # resetting eval account), so they stay out of the tape.
    tape_books = [k for k in ('B0', 'B1', *ACTIVE_SLOTS, 'B_ALLON') if masks.get(k) is not None and k not in blind_slots]
    tape_days = all_days[-FIRE_TAPE_SESSIONS:]
    tape_day_idx = {d: i for i, d in enumerate(tape_days)}
    tape_rows = []
    if tape_books and tape_days:
        bit_masks = np.zeros(len(work), dtype=np.int64)
        for k_i, bk in enumerate(tape_books):
            bit_masks |= (np.asarray(masks[bk], dtype=bool).astype(np.int64) << k_i)
        w_dates = work['eff_session_date'].astype(str).values
        w_times = work['fired_ts'].astype(str).str.slice(11, 16).values
        w_y = work['y'].values.astype(float)
        for i in np.flatnonzero((bit_masks > 0) & np.isin(w_dates, tape_days)):
            tape_rows.append([tape_day_idx[w_dates[i]], str(w_times[i]), round(float(w_y[i]), 2), int(bit_masks[i])])
    fire_tape = {'books': tape_books, 'dates': tape_days, 'rows': tape_rows}

    return {
        'version': STATE_VERSION,
        'generatedAt': dt.datetime.now().isoformat(timespec='seconds'),
        'fireTape': fire_tape,
        'prereg': 'docs/SHADOW_TOURNAMENT_PREREG_20261125.md',
        'forwardStart': forward_start,
        'replayWindow': f"{all_days[0]}..{df_rep['eff_session_date'].max()}" if len(df_rep) else None,
        'forwardWindow': f"{df_fwd['eff_session_date'].min()}..{df_fwd['eff_session_date'].max()}" if len(df_fwd) else None,
        'targetSession': target_sd,
        'dicts': {
            'types': types_dict,
            'units': units_dict,
            'reasons': REASON_CODES,
        },
        'parameters': {
            'dailyLossLimitUsd': DAILY_LOSS_LIMIT_USD,
            'propRiskLimitUsd': PROP_RISK_LIMIT_USD,
            'propDdWeight': PROP_DD_WEIGHT,
            'maxGatingLayers': MAX_GATING_LAYERS,
            'propEvalTrailingDdUsd': PROP_EVAL_TRAILING_DD_USD,
            'propEvalTargetUsd': PROP_EVAL_TARGET_USD,
            'killMinDisagreed': KILL_MIN_DISAGREED,
            'killZThresh': KILL_Z_THRESH,
            'killDdWorseUsd': KILL_DD_WORSE_USD,
            'promoteMinDisagreed': PROMOTE_MIN_DISAGREED,
            'promoteMinSessions': PROMOTE_MIN_SESSIONS,
            'promoteMinDisagreedSessions': PROMOTE_MIN_DISAGREED_SESSIONS,
            'alphaHolm': ALPHA_HOLM,
            'randSeeds': int(n_rand_seeds),
            'inlineForwardFireSessions': INLINE_FORWARD_FIRE_SESSIONS,
        },
        'champion': champ_spec,
        'books': books_out,
        'challengers': challengers_out,
        'blindSlots': blind_out,
        'tiers': {
            'session': target_sd,
            'counts': tier_counts,
            'units': tier_rows,
        },
        'autopsies': state.get('autopsies', []),
        'promotions': state.get('promotions', []),
        'queueRemaining': len(q_impl),
        'queuePlaceholders': len(q_place),
        'queueItems': [
            {
                'id': q.get('id'),
                'name': q.get('name'),
                'clock': q.get('clock', 'fast'),
                'implemented': bool(q.get('implemented', True) is not False and q.get('status') != 'PLACEHOLDER_NOT_BUILT'),
                'status': q.get('status', 'QUEUED'),
            }
            for q in q_waiting
        ],
        'note': (
            f'Shadow-only Tournament v2 on the clean unified candidate pool (1 MNQ, $2 RT, blind forward-test types masked). '
            f'B0 mirrors live Sim1 (AMT_TELL_* exempt/frozen under $1k DLL, VACUUM_EXP_* demoted). '
            f'Forward clock starts {forward_start}. Pre-{forward_start} REPLAY is context only and never used for kill/promote.'
        ),
    }


def vix1d_high_latest_by_session(eff_dates):
    """1.0 when the latest close BEFORE the session date (the close known at that session's 18:00 open) has VIX1D/VIX
    above >= 2/3 of its 60 strictly prior closes; same window and strict-less rule as odteOrbOrders.computeDayFlag.
    env_allclear's 'vix1d_high' uses a one-day-older close for Globex fires (dec date = calendar day of the fire), so the
    regime stand-down challenger uses this instead (Claude 2026-11-26 audit)."""
    e = EB.load_env()
    conn = psycopg2.connect(host=e.get('DB_HOST', 'localhost'), port=int(e.get('DB_PORT', 5432)),
                            dbname=e['DB_NAME'], user=e['DB_USER'], password=e['DB_PASSWORD'])
    try:
        cur = conn.cursor()
        cur.execute("""SELECT trade_date::text,
                              MAX(CASE WHEN symbol = 'VIX1D' THEN close END)::float,
                              MAX(CASE WHEN symbol = 'VIX' THEN close END)::float
                       FROM iv_daily_history WHERE symbol IN ('VIX1D', 'VIX') GROUP BY 1
                       HAVING MAX(CASE WHEN symbol = 'VIX1D' THEN close END) > 0 AND MAX(CASE WHEN symbol = 'VIX' THEN close END) > 0
                       ORDER BY 1""")
        rows = cur.fetchall()
    finally:
        conn.close()
    dates = [r[0] for r in rows]
    ratios = np.array([r[1] / r[2] for r in rows], dtype=float)
    flag_by_close = {dates[i]: (1.0 if i >= 60 and float((ratios[i - 60:i] < ratios[i]).mean()) >= 2.0 / 3.0 else 0.0) for i in range(len(dates))}
    out = {}
    for d in pd.Series(eff_dates).astype(str).str.slice(0, 10).unique():
        k = int(np.searchsorted(dates, d, side='left')) - 1
        out[d] = flag_by_close.get(dates[k], 0.0) if k >= 0 else 0.0
    return pd.Series(eff_dates).astype(str).str.slice(0, 10).map(out).fillna(0.0).values


def prepare_frames(window_end):
    """The tournament's prepared inputs for one window end (shared by build() and the Research Lab Strategy Builder, hr-022)."""
    SD.WINDOW_END = window_end
    FT.WINDOW_END = window_end
    fires = EB.prepare_all_fires(window_end=window_end)
    EB.assert_no_sealed_dates(fires['eff_session_date'], label='tournament fires')
    fires['y'] = fires['dollars_LIVE'].astype(float).fillna(0.0)
    # Live Sim1 parity (2026-11-27): OVERNIGHT_ORDERFLOW_SHORT exits through the live profit lock (b0_live_parity.py).
    import b0_live_parity as BLP
    fires, _ovn_lock_report = BLP.apply_ovn_profit_lock(fires)
    fires['style_group'] = np.where(
        fires['bet_class'].astype(str).isin(['VALUE_FADE', 'GLOBEX_LEVEL']), 'FADE', 'CONT'
    )
    fires = fires.sort_values(['eff_session_date', 'fired_ts', 'id'], kind='mergesort').reset_index(drop=True)

    bar_end = (pd.Timestamp(window_end) + pd.Timedelta(days=1)).strftime('%Y-%m-%d')
    sources = EA.load_env_sources(bar_start='2026-06-15', bar_end=bar_end)
    env_df = EA.build_env_features(fires, sources)
    sc_df = EA.compute_causal_env_scores(fires, env_df)
    fires['env_pct'] = sc_df['env_pct'].values
    fires['vix1d_high'] = env_df['vix1d_high'].values if 'vix1d_high' in env_df.columns else 0.0
    fires['vix1d_high_v2'] = env_df['vix1d_high_v2'].values if 'vix1d_high_v2' in env_df.columns else 0.0
    fires['vix1d_high_latest'] = vix1d_high_latest_by_session(fires['eff_session_date'])

    sig_class_map = build_sig_class_mix_map(fires)
    p2_skip_set = load_p2_skip_set(version='v1')
    p2_v2_skip_set = load_p2_skip_set(version='v2')
    import setup_capture_landing as SCL
    nq_moves = BS.nq_session_moves(SCL.load_causal_tables(forward_cutoff=None)['bars_by_day'])   # E1 split, same source as the B0 card
    return fires, sig_class_map, p2_skip_set, p2_v2_skip_set, nq_moves


def build(window_end, out_path=OUT_PATH, state_path=STATE_PATH, queue_path=QUEUE_PATH):
    fires, sig_class_map, p2_skip_set, p2_v2_skip_set, nq_moves = prepare_frames(window_end)
    queue_cfg = load_queue_config(queue_path)
    state = init_or_load_state(state_path, queue_cfg=queue_cfg, persist=True)

    result = run_tournament_from_frames(
        fires,
        state,
        sig_class_map=sig_class_map,
        p2_skip_set=p2_skip_set,
        p2_v2_skip_set=p2_v2_skip_set,
        queue_cfg=queue_cfg,
        forward_start=FORWARD_START,
        apply_kills=True,
        nq_moves=nq_moves,
        context_out=LAB_CONTEXT_PATH,
    )
    save_state(state, state_path)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    tmp = out_path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(result, fh, separators=(',', ':'))
    os.replace(tmp, out_path)
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--window-end', default=(dt.date.today() + dt.timedelta(days=1)).isoformat())
    ap.add_argument('--out', default=OUT_PATH)
    ap.add_argument('--state', default=STATE_PATH)
    ap.add_argument('--queue', default=QUEUE_PATH)
    a = ap.parse_args()
    res = build(a.window_end, out_path=a.out, state_path=a.state, queue_path=a.queue)
    print(f"tournament: replay={res['replayWindow']} forward={res['forwardWindow']} target={res['targetSession']} tiers={res['tiers']['counts']} queue={res['queueRemaining']}+{res['queuePlaceholders']} -> {a.out}")
    for b in res['books']:
        r = b['replay'] or {}
        f = b['forward'] or {}
        extra = ''
        if b['book'] == 'B_RAND':
            extra = f" pct={r.get('b0_net_pct')}%"
        elif b['book'] == 'B_PROP_EVAL':
            extra = f" busts={r.get('busts')} passes={r.get('passes')}"
        print(f"  {b['book']} ({b['name']}): fwd[tr={f.get('trades')} net=${f.get('net')} dd=${f.get('max_trailing_dd')} ps=${f.get('prop_score')}] replay[tr={r.get('trades')} net=${r.get('net')} dd=${r.get('max_trailing_dd')} ps=${r.get('prop_score')}{extra}]")
    for c in res['challengers']:
        fc = c['forward'] or {}
        rc = c['replay'] or {}
        print(f"  {c['slot']} ({c.get('clock')}, ~{c.get('expected_dis_per_day')} dis/d) [{c['status']}]: fwd dis={fc.get('n_disagreed')} d=${fc.get('delta')} | replay dis={rc.get('n_disagreed')} d=${rc.get('delta')} ci80={rc.get('ci80')} jk=${rc.get('jackknife_delta')} p_holm={rc.get('p_holm')}")


if __name__ == '__main__':
    main()
