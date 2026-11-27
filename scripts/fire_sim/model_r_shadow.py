"""Model R chronological SHADOW sizing pass over fire_sim fires (forward-only).

Spec: docs/MODEL_SPEC_V3_GLOBEX_TRADE_MGMT_RISK_20261122.md section 5 +
      Amendments A1 (A1.1-A1.4), A2 (Globex sigma = features_2g ewma_sigma),
      and A3 (trade_sd ancestor fallback).

Reuses existing helpers (hr-022):
  - scripts/msm/fills.py: DOLLARS_PER_POINT, COMMISSION_RT, REALISTIC
  - scripts/msm/fire_sim.py: simulate_fire, simulate_timed_fire,
    simulate_volbar_timed_fire, session_close_sec
  - scripts/msm/store.py: RTH_CLOSE_S, session_open_utc_us, session_close_utc_us,
    load_session, atomic_write
  - scripts/msm/events.py: build_all
  - scripts/msm/features_2g.py: load_ewma_span, cutoff_bar_sec,
    compute_ewma_lut, lookup_decayed_ewma
  - scripts/fire_sim/leaderboard.py: load_clean_sim_data, leaderboard_as_of,
    per_trade_sd

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/model_r_shadow.py
"""
import os
import sys
import json
import math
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
for p in (HERE, MSM_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

import store
if not os.path.exists(store.TICKS) and os.path.exists(os.path.join(DATA_ROOT, 'scratch', 'msm', 'ticks')):
    store.TICKS = os.path.join(DATA_ROOT, 'scratch', 'msm', 'ticks')

import fills
import events as EV
import features_2g as F2G
import fire_sim as FS
import leaderboard as LB
from simulate_fires import entry_bounds_for_row, tell_exit_for_row   # 2026-11-26 sim-fidelity fix (market entries, tell exits)

if not os.path.exists(os.path.join(ROOT, 'node_modules')) and os.path.exists(os.path.join(DATA_ROOT, 'node_modules')):
    LB.ROOT = DATA_ROOT

FORWARD_START = '2026-11-23'
SEALED_START = '2025-05-17'
SEALED_END = '2026-06-14'

# External synthetic evaluation account rules (docs/MODEL_SPEC_V3_GLOBEX_TRADE_MGMT_RISK_20261122.md
# sections 1 & 5.1) — external account rules, NOT model thresholds (hr-003).
EVAL_RULES = {
    'start_equity': 0.0,
    'trailing_drawdown': 2000.0,
    'trail_stop_equity': 3000.0,
    'locked_floor': 1000.0,
}

# Model R named sizing parameters
C_MAX_DEFAULT = 0.10       # UNCALIBRATED share-of-cushion cap per spec 5.3 / J6 brief
K_CAP_DEFAULT = 1          # Ladder level 1 default per spec 5.4 (trades min(K_shadow, K_CAP))
KELLY_FRAC_DEFAULT = 0.25  # Fractional Kelly multiplier per spec 5.3 & A1.1
MIN_VAR_SAMPLES_DEFAULT = 20
KILL_BUFFER_SESSIONS = 60   # rolling window for the intraday-kill buffer (same 60-session convention as features_2g P67)

VAR_VETO_REASONS = (
    'cushion',
    'var_missing',
    'ev_non_positive',
    'trade_sd_missing',
    'budget_full',
)


def _ts_to_session_sec(ts_str, open_utc_us):
    dt = datetime.datetime.fromisoformat(str(ts_str))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=FS.ET)
    else:
        dt = dt.astimezone(FS.ET)
    return (dt.timestamp() * 1_000_000 - open_utc_us) / 1e6


def _fire_family(row):
    """Canonical family key matching leaderboard.py (mm_family for MARKET_MECHANICS, bet_class otherwise)."""
    kind = str(getattr(row, 'kind', '') or '')
    if kind == 'MARKET_MECHANICS':
        mm_fam = getattr(row, 'mm_family', None)
        if mm_fam is not None and pd.notna(mm_fam) and str(mm_fam):
            return str(mm_fam)
        return str(getattr(row, 'setup_type', ''))
    bc = getattr(row, 'bet_class', None)
    if bc is not None and pd.notna(bc) and str(bc):
        return str(bc)
    return str(getattr(row, 'setup_type', ''))


def _load_ewma_span():
    pf = os.path.join(DATA_ROOT, 'scratch', 'msm', 'events', 'params.json')
    if os.path.exists(pf):
        return int(json.load(open(pf))['span'])
    return 30


def build_ewma_sigma_lut(minutes_df, span):
    """Build causal EWMA sigma lookup {date: (grid, sigma_after)} via events.py + features_2g.py."""
    if minutes_df is None or len(minutes_df) == 0:
        return {}
    mn = minutes_df.sort_values(['date', 'sec']).copy()
    if 'code' not in mn.columns:
        mn['code'] = 'NQ'
    raw = EV.build_all(mn)
    return F2G.compute_ewma_lut(raw, span)


def lookup_sigma_at_fire(row, ewma_lut, span):
    """Causal EWMA sigma at fire decision time (cv-118: strictly closed 1-min bars before fired_at)."""
    if hasattr(row, 'sigma_at_fire') and row.sigma_at_fire is not None and pd.notna(row.sigma_at_fire):
        val = float(row.sigma_at_fire)
        return val if (math.isfinite(val) and val > 0) else None
    d = str(row.session_date)
    entry = ewma_lut.get(d)
    if entry is None:
        return None
    open_us = store.session_open_utc_us(d)
    t_dec = _ts_to_session_sec(row.fired_at, open_us)
    c_sec = F2G.cutoff_bar_sec(t_dec)
    val = F2G.lookup_decayed_ewma(entry, c_sec, span)
    return float(val) if (val is not None and math.isfinite(val) and val > 0) else None


def compute_kill_buffer_per_contract(minutes_df, cutoff_date):
    """Causal Q95 one-minute adverse move ($/contract) from 1-min bars strictly before cutoff_date.
    Excludes sealed window 2025-05-17..2026-06-14. Returns 0.0 if no causal bars exist.
    """
    if minutes_df is None or len(minutes_df) == 0:
        return 0.0
    dates = minutes_df['date'].astype(str)
    mask = (dates < str(cutoff_date)) & ~((dates >= SEALED_START) & (dates <= SEALED_END))
    # hr-003 (Claude audit 2026-11-22): rolling window of the last KILL_BUFFER_SESSIONS sessions, not an
    # expanding pool since 2023 (pooled Q95 $46.50/ct vs $68.00/ct post-seal: the pooled figure understates today's risk).
    recent = sorted(set(dates[mask]))[-KILL_BUFFER_SESSIONS:]
    sub = minutes_df[mask & dates.isin(recent)]
    if len(sub) == 0:
        return 0.0
    adv_pts = (sub['h'].astype(float).values - sub['l'].astype(float).values)
    adv_pts = np.maximum(0.0, adv_pts[np.isfinite(adv_pts)])
    if len(adv_pts) == 0:
        return 0.0
    return float(np.quantile(adv_pts, 0.95) * fills.DOLLARS_PER_POINT)


def _exit_slip_dollars(row):
    if hasattr(row, 'exit_slip_dollars') and row.exit_slip_dollars is not None and pd.notna(row.exit_slip_dollars):
        return float(row.exit_slip_dollars)
    if str(getattr(row, 'outcome_R', '')) == 'TARGET_HIT':
        return 0.0
    rth = (str(getattr(row, 'session', 'RTH')) == 'RTH')
    return float(fills.REALISTIC.slip(rth) * fills.DOLLARS_PER_POINT)


def fit_var_hold(train_df, family, kind, sigma_eff, min_var_samples=MIN_VAR_SAMPLES_DEFAULT):
    """Fit per-contract holding-period VaR_hold ($/ct) causally on train_df (session_date < current):
      VaR_hold = Q95(mae_pts / sigma_at_fire) * sigma_eff * $2/pt + Q95(exit_slip) + commission
    Fits per family when n >= min_var_samples, falling back to kind. Returns (var_hold, source).
    """
    if sigma_eff is None or not math.isfinite(sigma_eff) or sigma_eff <= 0:
        return None, 'var_missing'
    if train_df is None or len(train_df) == 0:
        return None, 'var_missing'

    valid = train_df[
        (train_df['filled_R'] == True)
        & train_df['sigma_at_fire'].notna()
        & (train_df['sigma_at_fire'] > 0)
        & train_df['mae_pts_R'].notna()
        & (train_df['mae_pts_R'] >= 0)
    ]
    if len(valid) == 0:
        return None, 'var_missing'

    sub_fam = valid[valid['family'] == family]
    if len(sub_fam) >= min_var_samples:
        sub = sub_fam
        source = 'family'
    else:
        sub_kind = valid[valid['kind'] == kind]
        if len(sub_kind) < min_var_samples:
            return None, 'var_missing'
        sub = sub_kind
        source = 'kind'

    norm_mae = sub['mae_pts_R'].astype(float).values / sub['sigma_at_fire'].astype(float).values
    q95_norm = float(np.quantile(norm_mae, 0.95))
    slips = np.array([_exit_slip_dollars(r) for r in sub.itertuples()], dtype=float)
    q95_slip = float(np.quantile(slips, 0.95))
    var_hold = q95_norm * float(sigma_eff) * fills.DOLLARS_PER_POINT + q95_slip + fills.COMMISSION_RT
    if not math.isfinite(var_hold) or var_hold <= 0:
        return None, 'var_missing'
    return float(var_hold), source


def _valid_trade_sd(node):
    if not node or int(node.get('n', 0)) < 2:
        return None
    tsd = node.get('trade_sd')
    if tsd is None or not math.isfinite(float(tsd)) or float(tsd) <= 0:
        return None
    return float(tsd)


def lookup_ev_and_trade_sd(lb_dict, kind_trade_sd_map, setup_type, kind, family, base_level):
    """Lookup (shrunk_mean, trade_sd) from leaderboard_as_of(session_date) with A3 ancestor fallback:
      - MARKET_MECHANICS: setup -> family -> kind
      - LEVEL / STRUCTURE / OTHER: setup -> level -> family -> kind
    """
    if kind == 'MARKET_MECHANICS':
        board = lb_dict.get('market_mechanics') or {}
        s_node = next((r for r in board.get('setups', []) if r['setup_type'] == setup_type), None)
        f_node = next((r for r in board.get('families', []) if r.get('family') == family), None)

        if s_node is not None:
            shrunk_mean = s_node.get('shrunk_mean')
        elif f_node is not None:
            shrunk_mean = f_node.get('shrunk_mean')
        else:
            shrunk_mean = board.get('grand_mean')

        trade_sd = _valid_trade_sd(s_node) or _valid_trade_sd(f_node) or kind_trade_sd_map.get('MARKET_MECHANICS')
        return shrunk_mean, trade_sd

    board_key = kind.lower() if kind in ('LEVEL', 'STRUCTURE', 'OTHER') else 'other'
    board = lb_dict.get(board_key) or {}
    s_matches = [r for r in board.get('setups', []) if r['setup_type'] == setup_type]
    s_node = next(
        (r for r in s_matches if r.get('bet_class') == family and r.get('base_level') == base_level),
        s_matches[0] if s_matches else None,
    )
    l_node = next(
        (r for r in board.get('levels', []) if r.get('bet_class') == family and r.get('base_level') == base_level),
        None,
    )
    f_node = next((r for r in board.get('families', []) if r.get('bet_class') == family or r.get('family') == family), None)

    if s_node is not None:
        shrunk_mean = s_node.get('shrunk_mean')
    elif l_node is not None:
        shrunk_mean = l_node.get('shrunk_mean')
    elif f_node is not None:
        shrunk_mean = f_node.get('shrunk_mean')
    else:
        shrunk_mean = board.get('grand_mean')

    trade_sd = (
        _valid_trade_sd(s_node)
        or _valid_trade_sd(l_node)
        or _valid_trade_sd(f_node)
        or kind_trade_sd_map.get(kind)
    )
    return shrunk_mean, trade_sd


def size_fire(
    cushion_before,
    open_var_sum,
    halted,
    var_hold,
    shrunk_mean,
    trade_sd,
    c_max=C_MAX_DEFAULT,
    k_cap=K_CAP_DEFAULT,
    kelly_frac=KELLY_FRAC_DEFAULT,
):
    """Pure Model R sizing decision for a single fire.

    Returns dict:
      f_risk, K_shadow, K_taken, decision ('TAKEN' | 'VAR_VETO' | 'EVALUATION_HALT'),
      reason (None or str), halted_after (bool).
    """
    if halted:
        return {
            'f_risk': 0.0,
            'K_shadow': 0,
            'K_taken': 0,
            'decision': 'EVALUATION_HALT',
            'reason': 'halted',
            'halted_after': True,
        }

    if var_hold is None or not math.isfinite(float(var_hold)) or float(var_hold) <= 0.0:
        if cushion_before <= 0.0:
            return {
                'f_risk': 0.0,
                'K_shadow': 0,
                'K_taken': 0,
                'decision': 'EVALUATION_HALT',
                'reason': 'cushion_non_positive',
                'halted_after': True,
            }
        return {
            'f_risk': 0.0,
            'K_shadow': 0,
            'K_taken': 0,
            'decision': 'VAR_VETO',
            'reason': 'var_missing',
            'halted_after': False,
        }

    var_h = float(var_hold)
    cush = float(cushion_before)

    # A1.3: cushion below 1-contract VaR_hold is unrecoverable under a trailing floor -> EVALUATION_HALT
    if cush < var_h:
        return {
            'f_risk': 0.0,
            'K_shadow': 0,
            'K_taken': 0,
            'decision': 'EVALUATION_HALT',
            'reason': 'cushion_below_var',
            'halted_after': True,
        }

    if trade_sd is None or not math.isfinite(float(trade_sd)) or float(trade_sd) <= 0.0:
        return {
            'f_risk': 0.0,
            'K_shadow': 0,
            'K_taken': 0,
            'decision': 'VAR_VETO',
            'reason': 'trade_sd_missing',
            'halted_after': False,
        }

    if shrunk_mean is None or not math.isfinite(float(shrunk_mean)) or float(shrunk_mean) <= 0.0:
        return {
            'f_risk': 0.0,
            'K_shadow': 0,
            'K_taken': 0,
            'decision': 'VAR_VETO',
            'reason': 'ev_non_positive',
            'halted_after': False,
        }

    tsd = float(trade_sd)
    ev = float(shrunk_mean)
    raw_f = float(kelly_frac) * ev * var_h / (tsd * tsd)
    f_risk = min(float(c_max), max(0.0, raw_f))

    k_kelly = math.floor(f_risk * cush / var_h)
    avail_budget = float(c_max) * cush - float(open_var_sum)
    k_budget = max(0, math.floor(avail_budget / var_h))
    k_shadow = max(0, min(k_kelly, k_budget))

    if k_shadow == 0:
        reason = 'budget_full' if (k_kelly >= 1 and k_budget == 0) else 'cushion'
        return {
            'f_risk': f_risk,
            'K_shadow': 0,
            'K_taken': 0,
            'decision': 'VAR_VETO',
            'reason': reason,
            'halted_after': False,
        }

    k_taken = min(k_shadow, int(k_cap))
    return {
        'f_risk': f_risk,
        'K_shadow': int(k_shadow),
        'K_taken': int(k_taken),
        'decision': 'TAKEN',
        'reason': None,
        'halted_after': False,
    }


class OpenLeg:
    """Tracks one open position in the synthetic evaluation account."""

    def __init__(self, fire_id, k_taken, var_hold, t_entry, t_exit, dollars_1ct, mtm_path, rth):
        self.fire_id = int(fire_id)
        self.k_taken = int(k_taken)
        self.var_hold = float(var_hold)
        self.t_entry = float(t_entry)
        self.t_exit = float(t_exit)
        self.dollars_1ct = float(dollars_1ct)
        self.mtm_path = [(float(t), float(p)) for t, p in (mtm_path or [])]
        self.rth = bool(rth)
        self.kill_slip_dollars = float(fills.REALISTIC.slip(self.rth) * fills.DOLLARS_PER_POINT)
        self.cur_open_pnl_1ct = 0.0
        self.mtm_idx = 0
        self.entered = False


class EvaluationAccount:
    """Synthetic evaluation account state machine (spec 5.1, A1.2, A1.3)."""

    def __init__(self, rules=None):
        self.rules = dict(EVAL_RULES if rules is None else rules)
        self.realized_equity = float(self.rules['start_equity'])
        self.best_eod_equity = float(self.rules['start_equity'])
        self.floor = self._compute_floor(self.best_eod_equity)
        self.halted = False
        self.breached = False
        self.breach_count = 0
        self.intraday_kill_count = 0
        self.open_legs = []

    def _compute_floor(self, best_eod):
        return min(
            float(self.rules['locked_floor']),
            float(best_eod) - float(self.rules['trailing_drawdown']),
        )

    def reset_halt(self):
        """Manual reset flag clearing EVALUATION_HALT (A1.3)."""
        self.halted = False

    def open_pnl(self):
        return sum(leg.k_taken * leg.cur_open_pnl_1ct for leg in self.open_legs if leg.entered)

    def open_var_sum(self):
        return sum(leg.k_taken * leg.var_hold for leg in self.open_legs)

    def open_contracts(self):
        return sum(leg.k_taken for leg in self.open_legs if leg.entered)

    def equity(self):
        return self.realized_equity + self.open_pnl()

    def cushion(self):
        return self.equity() - self.floor

    def add_leg(self, leg):
        self.open_legs.append(leg)

    def _flatten_all(self):
        for leg in self.open_legs:
            if leg.entered:
                self.realized_equity += leg.k_taken * (
                    leg.cur_open_pnl_1ct - leg.kill_slip_dollars - fills.COMMISSION_RT
                )
        self.open_legs.clear()

    def _check_breach_and_kill(self, kill_buffer_per_contract):
        # Breach and intraday kill are mutually exclusive (J7 QA 2026-11-22: a breach used to also count a kill and a second breach).
        eq = self.equity()
        if eq <= self.floor:
            self.breached = True
            self.breach_count += 1
            self.halted = True
            self._flatten_all()          # the evaluation is over at a breach: close everything, count it once
            return
        n_open_ct = self.open_contracts()
        if n_open_ct > 0:
            kill_buf = float(kill_buffer_per_contract) * n_open_ct
            if eq <= self.floor + kill_buf:
                self.intraday_kill_count += 1
                self._flatten_all()
                if self.realized_equity <= self.floor:   # kill slippage itself pushed realised equity through the floor
                    self.breached = True
                    self.breach_count += 1
                    self.halted = True

    def advance_to(self, t_target, kill_buffer_per_contract=0.0):
        """Advance all open legs chronologically through MTM & exit events <= t_target."""
        while self.open_legs:
            candidates = []
            for leg in self.open_legs:
                if not leg.entered:
                    candidates.append(leg.t_entry)
                if leg.mtm_idx < len(leg.mtm_path):
                    candidates.append(leg.mtm_path[leg.mtm_idx][0])
                candidates.append(leg.t_exit)
            if not candidates:
                break
            t_next = min(candidates)
            if t_next > float(t_target):
                break

            # Process all entries/MTM ticks at t_next
            for leg in self.open_legs:
                if not leg.entered and leg.t_entry <= t_next:
                    leg.entered = True
                while leg.mtm_idx < len(leg.mtm_path) and leg.mtm_path[leg.mtm_idx][0] <= t_next:
                    leg.cur_open_pnl_1ct = leg.mtm_path[leg.mtm_idx][1]
                    leg.mtm_idx += 1

            self._check_breach_and_kill(kill_buffer_per_contract)
            if not self.open_legs:
                break

            # Realize normal exits at t_next
            remaining = []
            exited_any = False
            for leg in self.open_legs:
                if leg.t_exit <= t_next:
                    if leg.entered:
                        self.realized_equity += leg.k_taken * leg.dollars_1ct
                    exited_any = True
                else:
                    remaining.append(leg)
            self.open_legs = remaining
            if exited_any and self.equity() <= self.floor:
                if not self.breached:
                    self.breached = True
                self.breach_count += 1
                self.halted = True

    def end_of_session(self, kill_buffer_per_contract=0.0):
        """Finish remaining open legs in the session and update the EOD trailing floor (spec 5.1)."""
        self.advance_to(float('inf'), kill_buffer_per_contract=kill_buffer_per_contract)
        self.best_eod_equity = max(self.best_eod_equity, self.realized_equity)
        self.floor = self._compute_floor(self.best_eod_equity)


def _simulate_fire_with_mtm(row, session_ticks, open_us, sess_close_s, band=None):
    """Run fire_sim with return_mtm=True for 1 contract under the given band (default REALISTIC)."""
    if session_ticks is None or len(session_ticks) == 0:
        return None
    if band is None:
        band = fills.REALISTIC
    sec = session_ticks['sec'].values
    px = session_ticks['price'].values
    size = session_ticks['size'].values
    t_dec = _ts_to_session_sec(row.fired_at, open_us)
    t_exp = _ts_to_session_sec(row.expires_at, open_us)
    rth = (str(row.session) == 'RTH')
    t_close = min(t_exp, float(store.RTH_CLOSE_S)) if rth else min(t_exp, float(sess_close_s))
    side = 1 if int(row.is_long) == 1 else -1
    exit_model = str(getattr(row, 'sim_exit_model', 'STOP_TARGET_EXPIRY'))
    e_lo, e_hi = entry_bounds_for_row(row)

    if exit_model == 'TELL_DETECTOR_EXIT':
        te = tell_exit_for_row(row, open_us)
        t_end = t_close if te is None else max(t_dec, min(t_close, te))
        return FS.simulate_timed_fire(
            sec, px, t_dec, t_end, side, e_lo, e_hi,
            float(row.stop_level), band, rth=rth, contracts=1, return_mtm=True,
        )

    if exit_model == 'TIMED_STOP_EXPIRY':
        return FS.simulate_timed_fire(
            sec, px, t_dec, t_close, side,
            e_lo, e_hi,
            float(row.stop_level), band, rth=rth, contracts=1, return_mtm=True,
        )
    if exit_model == 'TIMED_STOP_120M':
        return FS.simulate_timed_fire(
            sec, px, t_dec, min(t_close, t_dec + 7200.0), side,
            e_lo, e_hi,
            float(row.stop_level), band, rth=rth, contracts=1, return_mtm=True,
        )
    if exit_model == 'TIMED_VOLBAR_30':
        return FS.simulate_volbar_timed_fire(
            sec, px, size, t_dec, t_close, side,
            e_lo, e_hi,
            float(row.stop_level), band, vol_per_bar=500, hold_bars=30,
            rth=rth, contracts=1, return_mtm=True,
        )
    return FS.simulate_fire(
        sec, px, t_dec, t_close, side,
        e_lo, e_hi,
        float(row.stop_level), float(row.t1_level), band,
        rth=rth, contracts=1, return_mtm=True,
    )


def _merge_fire_geometry(sim_df, fires_path):
    if fires_path is None or not os.path.exists(fires_path) or len(sim_df) == 0:
        return sim_df
    want_cols = ['id', 'is_long', 'entry_zone_low', 'entry_zone_high', 'stop_level', 't1_level']
    avail_cols = [c for c in want_cols if c not in sim_df.columns or c == 'id']
    if len(avail_cols) <= 1:
        return sim_df
    fdf = pd.read_parquet(fires_path, columns=avail_cols)
    return sim_df.merge(fdf, on='id', how='left')


def run_model_r_shadow(
    sim_path,
    fires_path=None,
    minutes_path=None,
    out_path=None,
    forward_start=FORWARD_START,
    c_max=C_MAX_DEFAULT,
    k_cap=K_CAP_DEFAULT,
    kelly_frac=KELLY_FRAC_DEFAULT,
    min_var_samples=MIN_VAR_SAMPLES_DEFAULT,
    minutes_df=None,
    tick_loader=None,
    mtm_overrides=None,
    kill_buffer_override=None,
    reset_sessions=None,
):
    """Run the chronological Model R shadow sizing pass for session_date >= forward_start."""
    loaded = LB.load_clean_sim_data(sim_path, fires_path=fires_path)
    sim_df = loaded['simulable_df'].copy()

    # Guard against sealed window rows ever sneaking in
    if len(sim_df) > 0:
        bad_sealed = sim_df[(sim_df['session_date'] >= SEALED_START) & (sim_df['session_date'] <= SEALED_END)]
        if len(bad_sealed) > 0:
            raise RuntimeError(f'Found {len(bad_sealed)} sealed-window rows in {SEALED_START}..{SEALED_END}')

    sim_df = _merge_fire_geometry(sim_df, fires_path)
    if len(sim_df) > 0:
        sim_df['family'] = [_fire_family(r) for r in sim_df.itertuples()]
    else:
        sim_df['family'] = pd.Series(dtype=str)

    # Load 1-minute bars for causal EWMA sigma & kill_buffer if needed
    if minutes_df is None and minutes_path is not None and os.path.exists(minutes_path):
        minutes_df = pd.read_parquet(minutes_path)
    if minutes_df is not None and len(sim_df) > 0:
        max_sd = str(sim_df['session_date'].max())
        minutes_df = minutes_df[minutes_df['date'].astype(str) <= max_sd].copy()

    span = _load_ewma_span()
    ewma_lut = build_ewma_sigma_lut(minutes_df, span)
    if len(sim_df) > 0:
        sim_df['sigma_at_fire'] = [lookup_sigma_at_fire(r, ewma_lut, span) for r in sim_df.itertuples()]
    else:
        sim_df['sigma_at_fire'] = pd.Series(dtype=float)

    fwd_df = sim_df[sim_df['session_date'].astype(str) >= str(forward_start)].copy()
    if len(fwd_df) > 0:
        fwd_df = fwd_df.sort_values(['session_date', 'fired_at', 'id']).reset_index(drop=True)

    account = EvaluationAccount()
    reset_set = {str(x) for x in (reset_sessions or ())}
    loader = tick_loader or (lambda d: store.load_session(d, 'NQ'))
    mtm_overrides = mtm_overrides or {}

    rows = []
    k_shadow_dist = {}
    k_taken_dist = {}
    veto_counts = {r: 0 for r in VAR_VETO_REASONS}
    halt_count = 0
    taken_count = 0

    lb_all_sim = LB.load_clean_sim_data(sim_path, fires_path=fires_path)['simulable_df'] if len(fwd_df) > 0 else None
    for sess_date, sess_fires in fwd_df.groupby('session_date', sort=True):
        d = str(sess_date)
        if d in reset_set:
            account.reset_halt()

        # Strictly causal training cutoffs: session_date < d (A1.4)
        train_df = sim_df[sim_df['session_date'].astype(str) < d]
        lb_dict = LB.leaderboard_as_of(d, sim_path=sim_path, fires_path=fires_path)
        lb_sim = lb_all_sim[lb_all_sim['session_date'].astype(str) < d]   # J7 QA: loaded once before the loop
        kind_trade_sd_map = {
            k: LB.per_trade_sd(lb_sim[lb_sim['kind'] == k])
            for k in ('MARKET_MECHANICS', 'LEVEL', 'STRUCTURE', 'OTHER')
        }

        kill_buf_1ct = (
            float(kill_buffer_override)
            if kill_buffer_override is not None
            else compute_kill_buffer_per_contract(minutes_df, d)
        )

        open_us = store.session_open_utc_us(d)
        sess_close_s = FS.session_close_sec(d)
        sess_ticks = None
        if not mtm_overrides or any(int(r.id) not in mtm_overrides for r in sess_fires.itertuples()):
            sess_ticks = loader(d)

        # Sort strictly chronologically by decision time t_dec
        fires_list = list(sess_fires.itertuples())
        fires_list.sort(key=lambda r: (_ts_to_session_sec(r.fired_at, open_us), int(r.id)))

        for r in fires_list:
            fid = int(r.id)
            t_dec = _ts_to_session_sec(r.fired_at, open_us)
            account.advance_to(t_dec, kill_buffer_per_contract=kill_buf_1ct)

            cushion_before = account.cushion()
            open_var_sum = account.open_var_sum()

            sigma = r.sigma_at_fire if (r.sigma_at_fire is not None and pd.notna(r.sigma_at_fire)) else None
            sigma_eff = sigma  # T-IV1 not active yet; sigma_IV_floor switches on only after T-IV1 passes (spec 6)

            var_hold, _ = fit_var_hold(
                train_df, r.family, r.kind, sigma_eff, min_var_samples=min_var_samples,
            )
            shrunk_mean, trade_sd = lookup_ev_and_trade_sd(
                lb_dict, kind_trade_sd_map, str(r.setup_type), str(r.kind), str(r.family), str(r.base_level),
            )

            sz = size_fire(
                cushion_before=cushion_before,
                open_var_sum=open_var_sum,
                halted=account.halted,
                var_hold=var_hold,
                shrunk_mean=shrunk_mean,
                trade_sd=trade_sd,
                c_max=c_max,
                k_cap=k_cap,
                kelly_frac=kelly_frac,
            )

            was_halted = account.halted
            account.halted = sz['halted_after']
            if sz['decision'] == 'EVALUATION_HALT' and not was_halted:
                halt_count += 1

            k_sh = sz['K_shadow']
            k_tk = sz['K_taken']
            k_shadow_dist[str(k_sh)] = k_shadow_dist.get(str(k_sh), 0) + 1
            k_taken_dist[str(k_tk)] = k_taken_dist.get(str(k_tk), 0) + 1

            if sz['decision'] == 'TAKEN':
                taken_count += 1
                sim_res = mtm_overrides.get(fid)
                if sim_res is None:
                    sim_res = _simulate_fire_with_mtm(r, sess_ticks, open_us, sess_close_s)
                if sim_res is not None and sim_res.get('filled'):
                    leg = OpenLeg(
                        fire_id=fid,
                        k_taken=k_tk,
                        var_hold=var_hold,
                        t_entry=sim_res['t_entry'],
                        t_exit=sim_res['t_exit'],
                        dollars_1ct=sim_res['dollars'],
                        mtm_path=sim_res.get('mtm_path', []),
                        rth=(str(r.session) == 'RTH'),
                    )
                    account.add_leg(leg)
            elif sz['decision'] == 'VAR_VETO':
                rsn = sz['reason']
                veto_counts[rsn] = veto_counts.get(rsn, 0) + 1

            row_out = {
                'id': fid,
                'setup_type': str(r.setup_type),
                'session_date': d,
                'sigma': round(float(sigma), 8) if sigma is not None else None,
                'VaR_hold': round(float(var_hold), 2) if var_hold is not None else None,
                'f_risk': round(float(sz['f_risk']), 6),
                'K_shadow': int(k_sh),
                'K_taken': int(k_tk),
                'decision': sz['decision'],
                'cushion_before': round(float(cushion_before), 2),
            }
            if sz['reason'] is not None:
                row_out['reason'] = sz['reason']
            rows.append(row_out)

        account.end_of_session(kill_buffer_per_contract=kill_buf_1ct)

    out = {
        'generatedAt': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
        'forward_start': str(forward_start),
        'params': {
            'c_max': float(c_max),
            'c_max_note': 'uncalibrated starting parameter per spec 5.3 / J6',
            'k_cap': int(k_cap),
            'kelly_frac': float(kelly_frac),
            'min_var_samples': int(min_var_samples),
        },
        'eval_rules': EVAL_RULES,
        'summary': {
            'fires': int(len(rows)),
            'taken': int(taken_count),
            'K_shadow_dist': {k: k_shadow_dist[k] for k in sorted(k_shadow_dist, key=int)},
            'K_taken_dist': {k: k_taken_dist[k] for k in sorted(k_taken_dist, key=int)},
            'VAR_VETO_by_reason': veto_counts,
            'halts': int(halt_count),
            'intraday_kills': int(account.intraday_kill_count),
            'breaches': int(account.breach_count),
            'halted_final': bool(account.halted),
        },
        'rows': rows,
    }

    if out_path:
        os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
        store.atomic_write(out_path, lambda t: json.dump(out, open(t, 'w'), indent=2))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sim', default=os.path.join(DATA_ROOT, 'scratch', 'fire_sim', 'fire_sim_outcomes.parquet'))
    ap.add_argument('--fires', default=os.path.join(DATA_ROOT, 'scratch', 'fire_sim', 'fires.parquet'))
    ap.add_argument('--minutes', default=os.path.join(DATA_ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'))
    ap.add_argument('--out', default=os.path.join(ROOT, 'scratch', 'fire_sim', 'model_r_shadow.json'))
    ap.add_argument('--forward-start', default=FORWARD_START)
    ap.add_argument('--c-max', type=float, default=C_MAX_DEFAULT)
    ap.add_argument('--k-cap', type=int, default=K_CAP_DEFAULT)
    ap.add_argument('--reset-session', action='append', default=[], help='Manual halt reset session_date (YYYY-MM-DD)')
    args = ap.parse_args()

    out = run_model_r_shadow(
        sim_path=args.sim,
        fires_path=args.fires,
        minutes_path=args.minutes,
        out_path=args.out,
        forward_start=args.forward_start,
        c_max=args.c_max,
        k_cap=args.k_cap,
        reset_sessions=args.reset_session,
    )
    s = out['summary']
    print(
        f"Wrote {args.out}: forward_start={out['forward_start']}, fires={s['fires']}, "
        f"taken={s['taken']}, halts={s['halts']}, kills={s['intraday_kills']}, "
        f"breaches={s['breaches']}, veto={s['VAR_VETO_by_reason']}"
    )


if __name__ == '__main__':
    main()
