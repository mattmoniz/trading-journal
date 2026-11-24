"""Prop risk layer v1 test (prereg: docs/PROP_RISK_LAYER_TEST_PREREG_20261124.md).

Reuses (hr-022):
  - scripts/fire_sim/model_r_shadow.py (EvaluationAccount, OpenLeg, _simulate_fire_with_mtm,
    compute_kill_buffer_per_contract, build_ewma_sigma_lut, lookup_sigma_at_fire)
  - scripts/fire_sim/model_r_forecast_sizing.py (effective_session_date, assert_no_sealed,
    compute_iv_ridge_sigma_by_date, load_garch_vol_scale_by_date)
  - scripts/fire_sim/model_r_direct_vol_sizing.py (lookup_garch_forecast_for_session_typed,
    compute_sizing_weight)
  - scripts/fire_sim/leaderboard.py (load_clean_sim_data)
  - scripts/fire_sim/simulate_fires.py (_load_live_lag_and_cls, _resolve_fire_live_delay)
  - scripts/msm/fills.py (STRESS, live_band, DOLLARS_PER_POINT, COMMISSION_RT)
"""
import argparse
import ctypes
import json
import math
import multiprocessing as mp
import os
import sys
import time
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
LIB_DIR = os.path.join(ROOT, 'scripts', 'lib')
for _p in (HERE, MSM_DIR, LIB_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

_ENV_PATH = os.path.join(DATA_ROOT, '.env')
if os.path.exists(_ENV_PATH):
    with open(_ENV_PATH, 'r', encoding='utf-8') as _ef:
        for _line in _ef:
            _line = _line.strip()
            if _line and not _line.startswith('#') and '=' in _line:
                _k, _v = _line.split('=', 1)
                os.environ.setdefault(_k.strip(), _v.strip().strip('"').strip("'"))

import fills
import store
if not os.path.exists(store.TICKS) and os.path.exists(os.path.join(DATA_ROOT, 'scratch', 'msm', 'ticks')):
    store.TICKS = os.path.join(DATA_ROOT, 'scratch', 'msm', 'ticks')

import leaderboard as LB
if not os.path.exists(os.path.join(ROOT, 'node_modules')) and os.path.exists(os.path.join(DATA_ROOT, 'node_modules')):
    LB.ROOT = DATA_ROOT

import model_r_shadow as MRS
import model_r_forecast_sizing as MRFS
import model_r_direct_vol_sizing as MRDVS
import simulate_fires as SF

# Frozen constants from J46 (Explore-only recalibrated GARCH) and J66 Step 1 (f_frozen)
KAPPA_G_RTH_J46 = 154.34002925617946
KAPPA_G_GLX_J46 = 236.84662415689374
F_FROZEN_DEFAULT = 0.25  # D95=$480.35, M=floor(2000/480.35)=4, f=1/4

MAX_OPEN_POSITIONS = 10
ARMS = ('NONE', 'L1', 'L1_L2', 'L1_L2_KILL', 'ALL_FLAT3K')
CANDIDATE_ARMS = ('L1', 'L1_L2', 'L1_L2_KILL', 'ALL_FLAT3K')
N_TESTS_HOLM = 4

DATA_FROM = '2026-07-09'
DATA_TO = '2026-11-23'
H1_END = '2026-10-10'
H2_START = '2026-10-13'

B_OUTER_DEFAULT = 250
M_INNER_DEFAULT = 200
HORIZON_DAYS_DEFAULT = 250
SEED_DEFAULT = 20261124


class PropRiskAccount(MRS.EvaluationAccount):
    """EvaluationAccount extended with L1 daily cap, L1_L2 vol scaling, L1_L2_KILL, and ALL_FLAT3K."""

    def __init__(self, arm='NONE', f_base=F_FROZEN_DEFAULT, rules=None):
        super().__init__(rules=rules)
        self.arm = str(arm)
        self.f_base = float(f_base)
        self.passed = False
        self.session_start_equity = float(self.realized_equity)
        self.session_kill_buffer = 0.0
        self.session_killed = False

    @property
    def use_l1(self):
        return self.arm in ('L1', 'L1_L2', 'L1_L2_KILL', 'ALL_FLAT3K')

    @property
    def use_l2(self):
        return self.arm in ('L1_L2', 'L1_L2_KILL', 'ALL_FLAT3K')

    @property
    def use_kill(self):
        return self.arm in ('L1_L2_KILL', 'ALL_FLAT3K')

    @property
    def flat_at_3k(self):
        return self.arm == 'ALL_FLAT3K'

    def start_session(self, kill_buffer_1ct=0.0):
        self.session_start_equity = float(self.realized_equity)
        self.session_kill_buffer = float(kill_buffer_1ct)
        self.session_killed = False

    def session_cushion(self):
        return self.session_start_equity - self.floor

    def today_realized_loss(self):
        return max(0.0, self.session_start_equity - self.realized_equity)

    def can_enter(self, planned_stop_dollars, l2_scale=1.0):
        if self.breached or self.halted or self.passed:
            return False, 'terminal'
        if self.use_kill and self.session_killed:
            return False, 'session_killed'
        if len(self.open_legs) >= MAX_OPEN_POSITIONS:
            return False, 'max_open'
        stop_d = float(planned_stop_dollars)
        if self.use_kill:
            if self.session_cushion() <= self.session_kill_buffer + stop_d:
                return False, 'cushion_below_kill_plus_stop'
        if self.use_l1:
            f_eff = self.f_base * float(l2_scale) if self.use_l2 else self.f_base
            cap = f_eff * self.session_cushion()
            used = self.today_realized_loss() + self.open_var_sum() + stop_d
            if used > cap + 1e-9:
                return False, 'l1_cap'
        return True, None

    def _check_breach_and_kill(self, kill_buffer_per_contract):
        eq = self.equity()
        if eq <= self.floor:
            self.breached = True
            self.breach_count += 1
            self.halted = True
            self._flatten_all()
            return
        if self.flat_at_3k and eq >= float(self.rules['trail_stop_equity']):
            self.passed = True
            self._flatten_all()
            return
        if self.use_kill:
            n_open_ct = self.open_contracts()
            if n_open_ct > 0:
                kill_buf = float(kill_buffer_per_contract) * n_open_ct
                if eq <= self.floor + kill_buf:
                    self.intraday_kill_count += 1
                    self.session_killed = True
                    self._flatten_all()
                    if self.realized_equity <= self.floor:
                        self.breached = True
                        self.breach_count += 1
                        self.halted = True

    def advance_to(self, t_target, kill_buffer_per_contract=0.0):
        kb = float(kill_buffer_per_contract) if self.use_kill else 0.0
        while self.open_legs and not (self.breached or self.passed):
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

            for leg in self.open_legs:
                if not leg.entered and leg.t_entry <= t_next:
                    leg.entered = True
                while leg.mtm_idx < len(leg.mtm_path) and leg.mtm_path[leg.mtm_idx][0] <= t_next:
                    leg.cur_open_pnl_1ct = leg.mtm_path[leg.mtm_idx][1]
                    leg.mtm_idx += 1

            self._check_breach_and_kill(kb)
            if not self.open_legs or self.breached or self.passed:
                break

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
            if exited_any:
                eq = self.equity()
                if eq <= self.floor:
                    self.breached = True
                    self.breach_count += 1
                    self.halted = True
                    self._flatten_all()
                    break
                if self.flat_at_3k and eq >= float(self.rules['trail_stop_equity']):
                    self.passed = True
                    self._flatten_all()
                    break

    def end_of_session(self, kill_buffer_per_contract=0.0):
        kb = float(kill_buffer_per_contract) if self.use_kill else 0.0
        self.advance_to(float('inf'), kill_buffer_per_contract=kb)
        if self.breached:
            return
        self.best_eod_equity = max(self.best_eod_equity, self.realized_equity)
        self.floor = self._compute_floor(self.best_eod_equity)
        if self.best_eod_equity >= float(self.rules['trail_stop_equity']):
            self.passed = True


def _planned_stop_dollars(row, band):
    is_long = (int(row.is_long) == 1)
    ez_lo = float(row.entry_zone_low) if pd.notna(row.entry_zone_low) else float(row.entry_zone_high)
    ez_hi = float(row.entry_zone_high) if pd.notna(row.entry_zone_high) else float(row.entry_zone_low)
    entry_ref = ez_hi if is_long else ez_lo
    stop_pts = abs(entry_ref - float(row.stop_level))
    rth = (str(row.session) == 'RTH')
    return float(stop_pts * fills.DOLLARS_PER_POINT + fills.COMMISSION_RT + band.slip(rth) * fills.DOLLARS_PER_POINT)


def _l2_scale(sigma_ewma, sigma_forecast):
    w = MRDVS.compute_sizing_weight(sigma_ewma, sigma_forecast)
    return float(max(0.5, min(1.0, w)))


def load_mm_sim1_excluded_types():
    """Load SIM1_STEPDOWN demoted types from read-only DB (empty set if DB unreachable)."""
    try:
        conn = MRFS._connect_ro()
        try:
            cur = conn.cursor()
            cur.execute("""
                SELECT DISTINCT ON (signal_name) signal_name, recommendation
                FROM performance_audit
                WHERE signal_type = 'SIM1_STEPDOWN'
                ORDER BY signal_name, run_date DESC, id DESC
            """)
            demoted = {r[0] for r in cur.fetchall() if r[1] != 'KEEP'}
            return demoted
        finally:
            conn.close()
    except Exception:
        return set()


def build_cohort_records(band_name='LIVE', cohort='MM_NO_POC'):
    """Build per-day fire records for 2026-07-09..2026-11-23 under LIVE or STRESS band."""
    sim_path = os.path.join(DATA_ROOT, 'scratch', 'fire_sim', 'fire_sim_outcomes.parquet')
    fires_path = os.path.join(DATA_ROOT, 'scratch', 'fire_sim', 'fires.parquet')
    min_path = os.path.join(DATA_ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet')
    lag_path = os.path.join(DATA_ROOT, 'scratch', 'fire_sim', 'live_lag.json')

    loaded = LB.load_clean_sim_data(sim_path, fires_path=fires_path)
    df = loaded['simulable_df'].copy()
    df = df[(df['session_date'].astype(str) >= DATA_FROM) & (df['session_date'].astype(str) <= DATA_TO)].copy()
    MRFS.assert_no_sealed(df['session_date'].unique(), 'prop_risk_cohort_dates')

    if cohort == 'MM_NO_POC':
        df = df[(df['kind'] == 'MARKET_MECHANICS') & (df['mm_family'] != 'POC_ROTATION_JOIN')].copy()
    elif cohort == 'MM_SIM1':
        demoted = load_mm_sim1_excluded_types()
        df = df[
            (df['kind'] == 'MARKET_MECHANICS')
            & (~df['setup_type'].astype(str).str.startswith('BRACKET_BREAKOUT_'))
            & (~df['setup_type'].astype(str).isin(demoted))
        ].copy()
    else:
        raise ValueError(f'Unknown cohort: {cohort}')

    df = MRS._merge_fire_geometry(df, fires_path)
    minutes_df = pd.read_parquet(min_path)
    md = minutes_df['date'].astype(str)
    minutes_df = minutes_df[(md <= DATA_TO) & ~((md >= MRS.SEALED_START) & (md <= MRS.SEALED_END))].copy()
    MRFS.assert_no_sealed(minutes_df['date'].unique(), 'prop_risk_minutes')

    span = MRS._load_ewma_span()
    ewma_lut = MRS.build_ewma_sigma_lut(minutes_df, span)
    df['sigma_at_fire'] = [MRS.lookup_sigma_at_fire(r, ewma_lut, span) for r in df.itertuples()]

    iv_by_date = MRFS.compute_iv_ridge_sigma_by_date(DATA_FROM, DATA_TO)
    garch_by_date = MRFS.load_garch_vol_scale_by_date()
    garch_sorted = sorted(garch_by_date.keys())

    live_lag, lag_cls = None, None
    if band_name == 'LIVE':
        live_lag, lag_cls = SF._load_live_lag_and_cls(df['setup_type'].unique(), lag_path)

    eval_dates = sorted(df['session_date'].astype(str).unique())
    records_by_day = {}
    n_fires = 0
    n_filled = 0

    for d in eval_dates:
        sess_fires = df[df['session_date'].astype(str) == d]
        if len(sess_fires) == 0:
            continue
        open_us = store.session_open_utc_us(d)
        sess_close_s = MRFS.FS.session_close_sec(d)
        sess_ticks = store.load_session(d, 'NQ')
        kb = MRS.compute_kill_buffer_per_contract(minutes_df, d)
        sigma_iv_d = iv_by_date.get(d)
        sigma_garch_glx = MRDVS.lookup_garch_forecast_for_session_typed(
            d, False, garch_by_date, garch_sorted, KAPPA_G_RTH_J46, KAPPA_G_GLX_J46
        )

        fires_list = sorted(
            sess_fires.itertuples(),
            key=lambda r: (MRS._ts_to_session_sec(r.fired_at, open_us), int(r.id)),
        )
        day_recs = []
        for r in fires_list:
            sd_eff = MRFS.effective_session_date(r.fired_at)
            if sd_eff != d:
                raise RuntimeError(f'session_date mismatch: {d} vs {sd_eff}')
            is_rth = (str(r.session) == 'RTH')
            if band_name == 'LIVE':
                delay_s = SF._resolve_fire_live_delay(r.setup_type, r.create_lag_min, lag_cls, live_lag)
                band = fills.live_band(delay_s)
            elif band_name == 'STRESS':
                band = fills.STRESS
            else:
                raise ValueError(f'Unsupported band: {band_name}')

            sim_res = MRS._simulate_fire_with_mtm(r, sess_ticks, open_us, sess_close_s, band=band)
            filled = bool(sim_res is not None and sim_res.get('filled'))
            t_dec = MRS._ts_to_session_sec(r.fired_at, open_us)
            sigma_ewma = float(r.sigma_at_fire) if (r.sigma_at_fire is not None and pd.notna(r.sigma_at_fire)) else None
            sigma_fc = sigma_iv_d if is_rth else sigma_garch_glx
            l2_s = _l2_scale(sigma_ewma, sigma_fc)
            stop_d = _planned_stop_dollars(r, band)
            kill_slip = float(band.slip(is_rth) * fills.DOLLARS_PER_POINT)

            n_fires += 1
            if filled:
                n_filled += 1

            day_recs.append({
                'id': int(r.id),
                'session_date': d,
                'rth': is_rth,
                't_dec': float(t_dec),
                'stop_dollars': stop_d,
                'l2_scale': l2_s,
                'kill_slip_dollars': kill_slip,
                'filled': filled,
                't_entry': float(sim_res['t_entry']) if filled else 0.0,
                't_exit': float(sim_res['t_exit']) if filled else 0.0,
                'dollars_1ct': float(sim_res['dollars']) if filled else 0.0,
                'mtm_path': [(float(t), float(p)) for t, p in (sim_res.get('mtm_path', []) if filled else [])],
            })
        records_by_day[d] = {'kill_buffer': float(kb), 'fires': day_recs}

    return records_by_day, {'sessions': len(records_by_day), 'fires': n_fires, 'filled': n_filled}


def center_records_zero_mean(records_by_day):
    """Return a deep-copied records_by_day with each filled fire's P&L centered by the cohort mean."""
    filled_pnls = [
        f['dollars_1ct']
        for day in records_by_day.values()
        for f in day['fires']
        if f['filled']
    ]
    mu = float(np.mean(filled_pnls)) if filled_pnls else 0.0
    centered = {}
    for d, day in records_by_day.items():
        new_fires = []
        for f in day['fires']:
            nf = dict(f)
            if f['filled']:
                nf['dollars_1ct'] = float(f['dollars_1ct'] - mu)
                t0 = float(f['t_entry'])
                dur = max(1e-6, float(f['t_exit']) - t0)
                nf['mtm_path'] = [
                    (t, p - mu * min(1.0, max(0.0, (t - t0) / dur)))
                    for t, p in f['mtm_path']
                ]
            new_fires.append(nf)
        centered[d] = {'kill_buffer': day['kill_buffer'], 'fires': new_fires}
    return centered, mu


def replay_account_attempt(day_list, day_indices, arm, f_base=F_FROZEN_DEFAULT):
    """Replay one 250-session EvaluationAccount attempt over day_indices."""
    acct = PropRiskAccount(arm=arm, f_base=f_base)
    kb_arg = 0.0
    for step_idx, idx in enumerate(day_indices, start=1):
        kb, fires = day_list[idx]
        kb_arg = kb
        acct.start_session(kill_buffer_1ct=kb)
        for rec in fires:
            if acct.open_legs:
                acct.advance_to(rec['t_dec'], kill_buffer_per_contract=kb)
            if acct.breached:
                return 'BUST', step_idx
            if acct.passed:
                return 'PASS', step_idx
            ok, _ = acct.can_enter(rec['stop_dollars'], l2_scale=rec['l2_scale'])
            if ok and rec['filled']:
                leg = MRS.OpenLeg(
                    fire_id=rec['id'],
                    k_taken=1,
                    var_hold=rec['stop_dollars'],
                    t_entry=rec['t_entry'],
                    t_exit=rec['t_exit'],
                    dollars_1ct=rec['dollars_1ct'],
                    mtm_path=rec['mtm_path'],
                    rth=rec['rth'],
                )
                leg.kill_slip_dollars = rec['kill_slip_dollars']
                acct.add_leg(leg)
        acct.end_of_session(kill_buffer_per_contract=kb_arg)
        if acct.breached:
            return 'BUST', step_idx
        if acct.passed:
            return 'PASS', step_idx
    return 'UNDECIDED', len(day_indices)


class _FastLeg:
    __slots__ = ('stop_d', 't_entry', 't_exit', 'dollars_1ct', 'mtm_path', 'mtm_len', 'kill_slip', 'cur_pnl', 'mtm_idx', 'entered')

    def __init__(self, stop_d, t_entry, t_exit, dollars_1ct, mtm_path, kill_slip):
        self.stop_d = stop_d
        self.t_entry = t_entry
        self.t_exit = t_exit
        self.dollars_1ct = dollars_1ct
        self.mtm_path = mtm_path
        self.mtm_len = len(mtm_path)
        self.kill_slip = kill_slip
        self.cur_pnl = 0.0
        self.mtm_idx = 0
        self.entered = False


def replay_account_attempt_fast(day_list, day_indices, arm, f_base=F_FROZEN_DEFAULT):
    """Bit-identical fast path for replay_account_attempt (avoids OpenLeg mtm_path copying)."""
    use_l1 = arm in ('L1', 'L1_L2', 'L1_L2_KILL', 'ALL_FLAT3K')
    use_l2 = arm in ('L1_L2', 'L1_L2_KILL', 'ALL_FLAT3K')
    use_kill = arm in ('L1_L2_KILL', 'ALL_FLAT3K')
    flat_3k = (arm == 'ALL_FLAT3K')

    realized = 0.0
    best_eod = 0.0
    floor = -2000.0
    comm_rt = fills.COMMISSION_RT
    inf = float('inf')

    for step_idx, idx in enumerate(day_indices, start=1):
        kb, fires = day_list[idx]
        sess_start = realized
        sess_cushion = sess_start - floor
        sess_killed = False
        kb_eff = kb if use_kill else 0.0
        open_legs = []

        def _advance(t_target):
            nonlocal realized, sess_killed
            while open_legs:
                t_next = inf
                for lg in open_legs:
                    if not lg.entered and lg.t_entry < t_next:
                        t_next = lg.t_entry
                    if lg.mtm_idx < lg.mtm_len:
                        mt = lg.mtm_path[lg.mtm_idx][0]
                        if mt < t_next:
                            t_next = mt
                    if lg.t_exit < t_next:
                        t_next = lg.t_exit
                if t_next > t_target:
                    break

                open_pnl = 0.0
                n_open = 0
                for lg in open_legs:
                    if not lg.entered and lg.t_entry <= t_next:
                        lg.entered = True
                    mp = lg.mtm_path
                    ml = lg.mtm_len
                    mi = lg.mtm_idx
                    while mi < ml and mp[mi][0] <= t_next:
                        lg.cur_pnl = mp[mi][1]
                        mi += 1
                    lg.mtm_idx = mi
                    if lg.entered:
                        open_pnl += lg.cur_pnl
                        n_open += 1

                eq = realized + open_pnl
                if eq <= floor:
                    for lg in open_legs:
                        if lg.entered:
                            realized += lg.cur_pnl - lg.kill_slip - comm_rt
                    open_legs.clear()
                    return 'BUST'
                if flat_3k and eq >= 3000.0:
                    for lg in open_legs:
                        if lg.entered:
                            realized += lg.cur_pnl - lg.kill_slip - comm_rt
                    open_legs.clear()
                    return 'PASS'
                if use_kill and n_open > 0 and eq <= floor + kb_eff * n_open:
                    sess_killed = True
                    for lg in open_legs:
                        if lg.entered:
                            realized += lg.cur_pnl - lg.kill_slip - comm_rt
                    open_legs.clear()
                    if realized <= floor:
                        return 'BUST'
                    return None

                rem = []
                exited = False
                for lg in open_legs:
                    if lg.t_exit <= t_next:
                        if lg.entered:
                            realized += lg.dollars_1ct
                        exited = True
                    else:
                        rem.append(lg)
                open_legs[:] = rem
                if exited:
                    eq2 = realized + sum(lg.cur_pnl for lg in open_legs if lg.entered)
                    if eq2 <= floor:
                        for lg in open_legs:
                            if lg.entered:
                                realized += lg.cur_pnl - lg.kill_slip - comm_rt
                        open_legs.clear()
                        return 'BUST'
                    if flat_3k and eq2 >= 3000.0:
                        for lg in open_legs:
                            if lg.entered:
                                realized += lg.cur_pnl - lg.kill_slip - comm_rt
                        open_legs.clear()
                        return 'PASS'
            return None

        for rec in fires:
            if open_legs:
                res = _advance(rec['t_dec'])
                if res is not None:
                    return res, step_idx
            if use_kill and sess_killed:
                continue
            if len(open_legs) >= MAX_OPEN_POSITIONS:
                continue
            stop_d = rec['stop_dollars']
            if use_kill and sess_cushion <= kb + stop_d:
                continue
            if use_l1:
                f_eff = f_base * rec['l2_scale'] if use_l2 else f_base
                cap = f_eff * sess_cushion
                real_loss = sess_start - realized
                if real_loss < 0.0:
                    real_loss = 0.0
                open_stop = 0.0
                for lg in open_legs:
                    open_stop += lg.stop_d
                if real_loss + open_stop + stop_d > cap + 1e-9:
                    continue
            if rec['filled']:
                open_legs.append(_FastLeg(
                    stop_d, rec['t_entry'], rec['t_exit'], rec['dollars_1ct'],
                    rec['mtm_path'], rec['kill_slip_dollars'],
                ))

        if open_legs:
            res = _advance(inf)
            if res is not None:
                return res, step_idx
        if realized > best_eod:
            best_eod = realized
        fl_cand = best_eod - 2000.0
        floor = 1000.0 if fl_cand > 1000.0 else fl_cand
        if best_eod >= 3000.0:
            return 'PASS', step_idx

    return 'UNDECIDED', len(day_indices)


def _summarize_paths(outcomes, sessions_used):
    n = len(outcomes)
    busts = sum(1 for o in outcomes if o == 'BUST')
    passes = sum(1 for o in outcomes if o == 'PASS')
    undec = sum(1 for o in outcomes if o == 'UNDECIDED')
    fin_sess = [s for o, s in zip(outcomes, sessions_used) if o in ('BUST', 'PASS')]
    med_fin = float(np.median(fin_sess)) if fin_sess else float(len(sessions_used) and max(sessions_used))
    return {
        'p_bust': busts / n,
        'p_pass': passes / n,
        'p_undecided': undec / n,
        'median_sessions': med_fin,
    }


def holm_adjust(p_map):
    """Holm step-down adjustment across m=4 candidate arms."""
    items = sorted(p_map.items(), key=lambda kv: kv[1])
    m = len(items)
    adj = {}
    prev = 0.0
    for rank, (k, p) in enumerate(items):
        val = min(1.0, max(prev, (m - rank) * float(p)))
        adj[k] = val
        prev = val
    return adj


_FAST_LIB = None


def _get_fast_lib():
    global _FAST_LIB
    if _FAST_LIB is not None:
        return _FAST_LIB
    so_path = os.path.join(HERE, '_prop_risk_fast.so')
    if not os.path.exists(so_path):
        return None
    lib = ctypes.CDLL(so_path)
    lib.simulate_paths.argtypes = [
        ctypes.c_int32, ctypes.c_int32, ctypes.c_void_p,
        ctypes.c_int32, ctypes.c_double, ctypes.c_double,
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_void_p, ctypes.c_void_p,
    ]
    lib.simulate_paths.restype = None
    _FAST_LIB = lib
    return lib


def pack_day_list_c(day_list):
    """Pack day_list into contiguous numpy arrays for C simulate_paths."""
    n_days = len(day_list)
    day_kb = np.zeros(n_days, dtype=np.float64)
    day_f_start = np.zeros(n_days, dtype=np.int32)
    day_f_end = np.zeros(n_days, dtype=np.int32)

    f_t_dec, f_stop_d, f_l2_scale, f_kill_slip, f_filled = [], [], [], [], []
    f_t_entry, f_t_exit, f_dollars, f_m_start, f_m_end = [], [], [], [], []
    mtm_t, mtm_p = [], []

    for d_idx, (kb, fires) in enumerate(day_list):
        day_kb[d_idx] = float(kb)
        day_f_start[d_idx] = len(f_t_dec)
        for r in fires:
            f_t_dec.append(float(r['t_dec']))
            f_stop_d.append(float(r['stop_dollars']))
            f_l2_scale.append(float(r['l2_scale']))
            f_kill_slip.append(float(r['kill_slip_dollars']))
            f_filled.append(1 if r['filled'] else 0)
            f_t_entry.append(float(r['t_entry']))
            f_t_exit.append(float(r['t_exit']))
            f_dollars.append(float(r['dollars_1ct']))
            ms = len(mtm_t)
            for t, p in r['mtm_path']:
                mtm_t.append(float(t))
                mtm_p.append(float(p))
            f_m_start.append(ms)
            f_m_end.append(len(mtm_t))
        day_f_end[d_idx] = len(f_t_dec)

    return {
        'day_kb': day_kb,
        'day_f_start': day_f_start,
        'day_f_end': day_f_end,
        'f_t_dec': np.asarray(f_t_dec, dtype=np.float64),
        'f_stop_d': np.asarray(f_stop_d, dtype=np.float64),
        'f_l2_scale': np.asarray(f_l2_scale, dtype=np.float64),
        'f_kill_slip': np.asarray(f_kill_slip, dtype=np.float64),
        'f_filled': np.asarray(f_filled, dtype=np.int32),
        'f_t_entry': np.asarray(f_t_entry, dtype=np.float64),
        'f_t_exit': np.asarray(f_t_exit, dtype=np.float64),
        'f_dollars': np.asarray(f_dollars, dtype=np.float64),
        'f_m_start': np.asarray(f_m_start, dtype=np.int32),
        'f_m_end': np.asarray(f_m_end, dtype=np.int32),
        'mtm_t': np.asarray(mtm_t if mtm_t else [0.0], dtype=np.float64),
        'mtm_p': np.asarray(mtm_p if mtm_p else [0.0], dtype=np.float64),
    }


def simulate_paths_c(packed, paths_i32, arm, f_base=F_FROZEN_DEFAULT):
    lib = _get_fast_lib()
    if lib is None:
        raise RuntimeError('_prop_risk_fast.so not found')
    arm_code = ARMS.index(arm)
    m_inner, horizon = paths_i32.shape
    paths_c = np.ascontiguousarray(paths_i32, dtype=np.int32)
    out_o = np.zeros(m_inner, dtype=np.int32)
    out_s = np.zeros(m_inner, dtype=np.int32)
    lib.simulate_paths(
        int(m_inner), int(horizon), paths_c.ctypes.data,
        int(arm_code), float(f_base), float(fills.COMMISSION_RT),
        packed['day_kb'].ctypes.data, packed['day_f_start'].ctypes.data, packed['day_f_end'].ctypes.data,
        packed['f_t_dec'].ctypes.data, packed['f_stop_d'].ctypes.data, packed['f_l2_scale'].ctypes.data,
        packed['f_kill_slip'].ctypes.data, packed['f_filled'].ctypes.data,
        packed['f_t_entry'].ctypes.data, packed['f_t_exit'].ctypes.data, packed['f_dollars'].ctypes.data,
        packed['f_m_start'].ctypes.data, packed['f_m_end'].ctypes.data,
        packed['mtm_t'].ctypes.data, packed['mtm_p'].ctypes.data,
        out_o.ctypes.data, out_s.ctypes.data,
    )
    return out_o, out_s


_MP_DAY_LIST = None
_MP_PACKED = None
_MP_F_BASE = F_FROZEN_DEFAULT


def _mp_worker(paths):
    res = {}
    if _MP_PACKED is not None:
        for a in ARMS:
            out_o, out_s = simulate_paths_c(_MP_PACKED, paths, a, f_base=_MP_F_BASE)
            n = len(out_o)
            busts = int(np.sum(out_o == 1))
            passes = int(np.sum(out_o == 2))
            undec = int(np.sum(out_o == 0))
            fin_mask = (out_o == 1) | (out_o == 2)
            med_fin = float(np.median(out_s[fin_mask])) if np.any(fin_mask) else float(paths.shape[1])
            res[a] = {
                'p_bust': busts / n,
                'p_pass': passes / n,
                'p_undecided': undec / n,
                'median_sessions': med_fin,
            }
        return res
    for a in ARMS:
        outs, sess = [], []
        for p_idx in range(len(paths)):
            o, s = replay_account_attempt_fast(_MP_DAY_LIST, paths[p_idx], a, f_base=_MP_F_BASE)
            outs.append(o)
            sess.append(s)
        res[a] = _summarize_paths(outs, sess)
    return res


def run_paired_bootstrap(
    records_by_day,
    f_base=F_FROZEN_DEFAULT,
    b_outer=B_OUTER_DEFAULT,
    m_inner=M_INNER_DEFAULT,
    horizon_days=HORIZON_DAYS_DEFAULT,
    seed=SEED_DEFAULT,
    label='',
    workers=2,
):
    global _MP_DAY_LIST, _MP_PACKED, _MP_F_BASE
    dates = sorted(records_by_day.keys())
    g = len(dates)
    if g < 2:
        return {'error': 'insufficient_sessions', 'sessions': g}
    day_list = [(records_by_day[d]['kill_buffer'], records_by_day[d]['fires']) for d in dates]
    rng = np.random.default_rng(int(seed))

    all_paths = []
    for _ in range(int(b_outer)):
        outer_days = rng.integers(0, g, size=g)
        inner_sel = rng.integers(0, g, size=(int(m_inner), int(horizon_days)))
        all_paths.append(outer_days[inner_sel].astype(np.int32))

    arm_outer = {a: [] for a in ARMS}
    t0 = time.time()
    _MP_DAY_LIST = day_list
    _MP_PACKED = pack_day_list_c(day_list) if _get_fast_lib() is not None else None
    _MP_F_BASE = f_base
    if int(workers) > 1 and int(b_outer) >= 4:
        ctx = mp.get_context('fork')
        with ctx.Pool(processes=int(workers)) as pool:
            for b, res in enumerate(pool.imap(_mp_worker, all_paths, chunksize=5), start=1):
                for a in ARMS:
                    arm_outer[a].append(res[a])
                if b % 50 == 0 or b == int(b_outer):
                    print(f'[{label}] bootstrap {b}/{b_outer} ({time.time() - t0:.1f}s)', flush=True)
    else:
        for b, paths in enumerate(all_paths, start=1):
            res = _mp_worker(paths)
            for a in ARMS:
                arm_outer[a].append(res[a])
            if b % 50 == 0 or b == int(b_outer):
                print(f'[{label}] bootstrap {b}/{b_outer} ({time.time() - t0:.1f}s)', flush=True)

    summary = {'sessions': g, 'b_outer': int(b_outer), 'm_inner': int(m_inner), 'arms': {}}
    for a in ARMS:
        rows = arm_outer[a]
        summary['arms'][a] = {
            'p_bust': round(float(np.mean([r['p_bust'] for r in rows])), 4),
            'p_pass': round(float(np.mean([r['p_pass'] for r in rows])), 4),
            'p_undecided': round(float(np.mean([r['p_undecided'] for r in rows])), 4),
            'median_sessions': round(float(np.median([r['median_sessions'] for r in rows])), 1),
        }

    p_bust_raw = {}
    deltas = {}
    for a in CANDIDATE_ARMS:
        db = np.array([r['p_bust'] - b['p_bust'] for r, b in zip(arm_outer[a], arm_outer['NONE'])], dtype=float)
        dp = np.array([r['p_pass'] - b['p_pass'] for r, b in zip(arm_outer[a], arm_outer['NONE'])], dtype=float)
        p_one = float((1 + np.sum(db >= 0.0)) / (len(db) + 1))
        p_bust_raw[a] = p_one
        deltas[a] = {
            'delta_p_bust': round(float(np.mean(db)), 4),
            'delta_p_bust_ci95': [round(float(np.quantile(db, 0.025)), 4), round(float(np.quantile(db, 0.975)), 4)],
            'p_one_bust': round(p_one, 4),
            'delta_p_pass': round(float(np.mean(dp)), 4),
            'delta_p_pass_ci95': [round(float(np.quantile(dp, 0.025)), 4), round(float(np.quantile(dp, 0.975)), 4)],
        }
    holm_p = holm_adjust(p_bust_raw)
    for a in CANDIDATE_ARMS:
        deltas[a]['p_holm_bust'] = round(float(holm_p[a]), 4)
    summary['deltas_vs_NONE'] = deltas
    return summary


def subset_days(records_by_day, pred):
    return {d: v for d, v in records_by_day.items() if pred(d)}


def compute_verdicts(results_live, results_stress):
    verdicts = {}
    for a in CANDIDATE_ARMS:
        dl = results_live['FULL']['deltas_vs_NONE'][a]
        ds = results_stress['FULL']['deltas_vs_NONE'][a]
        dh1_l = results_live['H1']['deltas_vs_NONE'][a]
        dh2_l = results_live['H2']['deltas_vs_NONE'][a]
        dh1_s = results_stress['H1']['deltas_vs_NONE'][a]
        dh2_s = results_stress['H2']['deltas_vs_NONE'][a]
        al = results_live['FULL']['arms'][a]

        c1_bust_holm = (dl['delta_p_bust'] < 0.0) and (dl['p_holm_bust'] < 0.05)
        c2_non_inf_pass = (dl['delta_p_pass'] >= -0.02) and (dl['delta_p_pass_ci95'][0] >= -0.05)
        c3_undecided = al['p_undecided'] < 0.50
        c4_halves_bands = (
            (dl['delta_p_bust'] < 0.0)
            and (ds['delta_p_bust'] < 0.0)
            and (dh1_l['delta_p_bust'] < 0.0)
            and (dh2_l['delta_p_bust'] < 0.0)
            and (dh1_s['delta_p_bust'] < 0.0)
            and (dh2_s['delta_p_bust'] < 0.0)
        )
        verdicts[a] = {
            'PASS': bool(c1_bust_holm and c2_non_inf_pass and c3_undecided and c4_halves_bands),
            'c1_bust_holm_lt_005': bool(c1_bust_holm),
            'c2_non_inf_pass': bool(c2_non_inf_pass),
            'c3_undecided_lt_50': bool(c3_undecided),
            'c4_neg_both_halves_and_bands': bool(c4_halves_bands),
        }
    return verdicts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--b-outer', type=int, default=B_OUTER_DEFAULT)
    ap.add_argument('--m-inner', type=int, default=M_INNER_DEFAULT)
    ap.add_argument('--horizon', type=int, default=HORIZON_DAYS_DEFAULT)
    ap.add_argument('--seed', type=int, default=SEED_DEFAULT)
    ap.add_argument('--out', default=os.path.join(ROOT, 'reports', 'prop_risk_layer_20261124.json'))
    args = ap.parse_args()

    f_path = os.path.join(ROOT, 'scratch', 'prop_risk_layer_20261124', 'f_frozen.json')
    if os.path.exists(f_path):
        f_meta = json.load(open(f_path))
        f_base = float(f_meta['f_frozen'])
    else:
        f_meta = {'f_frozen': F_FROZEN_DEFAULT}
        f_base = F_FROZEN_DEFAULT

    print(f'[J66] f_base={f_base}, b_outer={args.b_outer}, m_inner={args.m_inner}', flush=True)
    out = {'f_meta': f_meta, 'seed': args.seed, 'b_outer': args.b_outer, 'm_inner': args.m_inner}

    for band in ('LIVE', 'STRESS'):
        recs, counts = build_cohort_records(band_name=band, cohort='MM_NO_POC')
        h1 = subset_days(recs, lambda d: d <= H1_END)
        h2 = subset_days(recs, lambda d: d >= H2_START)
        centered, mu = center_records_zero_mean(recs)
        out[f'MM_NO_POC_{band}'] = {
            'counts': counts,
            'cohort_mean_filled': round(mu, 4),
            'FULL': run_paired_bootstrap(recs, f_base, args.b_outer, args.m_inner, args.horizon, args.seed, f'{band}_FULL'),
            'H1': run_paired_bootstrap(h1, f_base, args.b_outer, args.m_inner, args.horizon, args.seed, f'{band}_H1'),
            'H2': run_paired_bootstrap(h2, f_base, args.b_outer, args.m_inner, args.horizon, args.seed, f'{band}_H2'),
            'ZERO_MEAN_NULL': run_paired_bootstrap(centered, f_base, args.b_outer, args.m_inner, args.horizon, args.seed, f'{band}_NULL'),
        }

    out['VERDICTS'] = compute_verdicts(out['MM_NO_POC_LIVE'], out['MM_NO_POC_STRESS'])

    # Secondary descriptive cohort: MM_SIM1 (LIVE FULL)
    recs_sim1, counts_sim1 = build_cohort_records(band_name='LIVE', cohort='MM_SIM1')
    out['MM_SIM1_LIVE_DESCRIPTIVE'] = {
        'counts': counts_sim1,
        'FULL': run_paired_bootstrap(recs_sim1, f_base, args.b_outer, args.m_inner, args.horizon, args.seed, 'MM_SIM1_LIVE'),
    }

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, 'w', encoding='utf-8') as wf:
        json.dump(out, wf, indent=2)
    print(f'[J66] Saved results to {args.out}', flush=True)


if __name__ == '__main__':
    main()
