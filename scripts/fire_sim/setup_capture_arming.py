#!/usr/bin/env python3
"""Part 3 Arming Test on Combined B0 Live-Like Replay (J159).

Prereg: docs/SETUP_CAPTURE_AND_BIG_DAY_PREREG_20261127.md (Amendment 3)
Family: setup_capture_big_day_20261127 (Register row 209)

Reuses (hr-022, no copy):
  - setup_capture_landing.py (compute_causal_va_ib, causal ADR, Part 2 factor builders, T0/T1 DISCOVERY models)
  - tournament.simulate_book with DEFAULT_CHAMPION_SPEC + no_opp_stacking=True (live-like)
  - b0_live_parity.apply_ovn_profit_lock
  - switch_day_replay / tournament day-switch + off-for-the-day + $1k DLL

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/setup_capture_arming.py
"""
import datetime as dt
import json
import os
import sys
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MAIN_ROOT = '/home/mmoniz/trading-journal'

for _p in (HERE, os.path.join(ROOT, 'scripts', 'msm'), os.path.join(ROOT, 'scripts')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import b0_live_parity as BLP  # noqa: E402
import engine_b_ml as EB  # noqa: E402
import profit_capture as PC  # noqa: E402
import setup_capture_landing as SCL  # noqa: E402
import switch_day_replay as SD  # noqa: E402
import tournament as T  # noqa: E402
import j146_ovn_combined_replay as J146  # noqa: E402
import beta_split as BS  # noqa: E402   (E1 up/down-day split on every arm)   (verified FSE live-like engine, hr-022; Claude audit 2026-11-27)

ET = ZoneInfo('America/New_York')
WINDOW_END = '2026-11-25'
N_PLACEBO = int(os.environ.get('J159_N_PLACEBO', '200'))
N_BOOT = 1000
BLOCK_DAYS = 5
SEED = 20261127
J146_REF_PNL = -1519.95


# ---------------------------------------------------------------------------
# Pure Arm Predicates (unit-tested on hand-built rows)
# ---------------------------------------------------------------------------

def arm_a_stand_down(df):
    """Arm A: stand down VALUE_FADE & GLOBEX_LEVEL (STOP_TARGET_EXPIRY) when va_ib=EXPANSION and fade is AGAINST expansion."""
    bc = df['bet_class'].astype(str)
    em = df['sim_exit_model'].astype(str)
    reg = df['va_ib_regime'].astype(str)
    against = df['against_expansion'].fillna(False).astype(bool)
    return (
        bc.isin(['VALUE_FADE', 'GLOBEX_LEVEL'])
        & (em == 'STOP_TARGET_EXPIRY')
        & (reg == 'EXPANSION')
        & against
    ).to_numpy(dtype=bool)


def arm_b_stand_down(df):
    """Arm B: stand down RTH VALUE_FADE fires from 10:00 ET when T1 forecast is in top tercile (3)."""
    sess = df['session'].astype(str)
    bc = df['bet_class'].astype(str)
    et_m = pd.to_numeric(df['et_min'], errors='coerce').fillna(-1)
    t1 = pd.to_numeric(df['t1_tercile'], errors='coerce')
    return (
        (sess == 'RTH')
        & (bc == 'VALUE_FADE')
        & (et_m >= 600)
        & (t1 == 3)
    ).to_numpy(dtype=bool)


def arm_c_stand_down(df):
    """Arm C: stand down RTH CONTINUATION_LEGACY fires when T0 forecast is in bottom tercile (1)."""
    sess = df['session'].astype(str)
    bc = df['bet_class'].astype(str)
    t0 = pd.to_numeric(df['t0_tercile'], errors='coerce')
    return (
        (sess == 'RTH')
        & (bc == 'CONTINUATION_LEGACY')
        & (t0 == 1)
    ).to_numpy(dtype=bool)


def lead_l1_stand_down(df):
    """Prereg Amendment 4 lead L1 (and the live Sim1 gate GUARD_EXPANSION_FADE): every VALUE_FADE / GLOBEX_LEVEL
    STOP_TARGET_EXPIRY fire while va_ib = EXPANSION, either direction. One predicate for the replay, the forward
    tracker and the B0 card (hr-022)."""
    bc = df['bet_class'].astype(str)
    em = df['sim_exit_model'].astype(str)
    return (bc.isin(['VALUE_FADE', 'GLOBEX_LEVEL']) & (em == 'STOP_TARGET_EXPIRY')
            & (df['va_ib_regime'].astype(str) == 'EXPANSION')).to_numpy(dtype=bool)


def live_l1_gate_stand_down(df):
    """The LIVE Sim1 L1 gate (GUARD_EXPANSION_FADE): lead L1 restricted to GLOBEX fires (Amendment 5; Opus review E4).
    Mirrors server/services/expansionFadeGate.js isExpansionFadeEligible (is_rth === false). SIM_FORWARD_TEST setups are
    EXEMPT live (sim1SwitchGate.isSim1SwitchExempt skips the whole switch, L1 included), so they are exempt here too
    (J162 should-fix 2026-11-29: the replay gated them; card == Sim1)."""
    import leaderboard as LB
    exempt = set(dict(LB.load_sim_forward_test()).keys())
    not_exempt = ~df['setup_type'].astype(str).isin(exempt).to_numpy(dtype=bool)
    return lead_l1_stand_down(df) & (df['session'].astype(str) != 'RTH').to_numpy(dtype=bool) & not_exempt


def live_odte_gate_stand_down(df):
    """The LIVE Sim1 ODTE regime gate (GUARD_ODTE_BALANCE, user go 2026-11-29; sealed PASS look 628, register row 211):
    ODTE_ORB_* only in va_ib EXPANSION. Stands down ODTE fires tagged BALANCE; MISSING regime = fail-open (trade goes ahead).
    Mirrors server/services/odteRegimeGate.js."""
    odte = df['setup_type'].astype(str).str.startswith('ODTE_ORB_')
    return (odte & (df['va_ib_regime'].astype(str) == 'BALANCE')).to_numpy(dtype=bool)


def router_stand_down(df):
    """Regime router parts (b)+(c) (docs/REGIME_ROUTER_PREREG_20261129.md, forward-only): no GLOBEX CONTINUATION_LEGACY,
    and RTH CONTINUATION_LEGACY only in EXPANSION. Part (a) = the live L1 gate (live_l1_gate_stand_down)."""
    cont = df['bet_class'].astype(str) == 'CONTINUATION_LEGACY'
    rth = df['session'].astype(str) == 'RTH'
    exp_ = df['va_ib_regime'].astype(str) == 'EXPANSION'
    return (cont & (~rth | ~exp_)).to_numpy(dtype=bool)


def lead_l2_stand_down(df):
    """Prereg Amendment 4 lead L2: every RTH CONTINUATION_LEGACY fire (forward-tracked only, not live)."""
    return ((df['session'].astype(str) == 'RTH') & (df['bet_class'].astype(str) == 'CONTINUATION_LEGACY')).to_numpy(dtype=bool)


def arm_a_always_on_mask(df):
    bc = df['bet_class'].astype(str)
    em = df['sim_exit_model'].astype(str)
    return (bc.isin(['VALUE_FADE', 'GLOBEX_LEVEL']) & (em == 'STOP_TARGET_EXPIRY')).to_numpy(dtype=bool)


def arm_b_always_on_mask(df):
    sess = df['session'].astype(str)
    bc = df['bet_class'].astype(str)
    et_m = pd.to_numeric(df['et_min'], errors='coerce').fillna(-1)
    return ((sess == 'RTH') & (bc == 'VALUE_FADE') & (et_m >= 600)).to_numpy(dtype=bool)


def arm_c_always_on_mask(df):
    sess = df['session'].astype(str)
    bc = df['bet_class'].astype(str)
    return ((sess == 'RTH') & (bc == 'CONTINUATION_LEGACY')).to_numpy(dtype=bool)


# ---------------------------------------------------------------------------
# Causal Tagging & Replay Helpers
# ---------------------------------------------------------------------------

def tag_fires_causal(fires, ctx, t0_t1_scored_days):
    """Attach causal va_ib regime, expansion direction, et_min, and T0/T1 terciles to fires."""
    out = fires.copy()
    bars_by_day = ctx['bars_by_day']
    va_map = ctx['va_map']
    sorted_va_dates = sorted(va_map.keys())

    fired_dt = pd.to_datetime(out['fired_ts'], format='mixed')
    if fired_dt.dt.tz is None:
        fired_et = fired_dt.dt.tz_localize(ET, ambiguous='infer', nonexistent='shift_forward')
    else:
        fired_et = fired_dt.dt.tz_convert(ET)
    fired_sec = (fired_et.dt.as_unit('ns').astype('int64') // 1_000_000_000).to_numpy(dtype=np.int64)
    t_cut_sec_arr = (fired_sec // 60) * 60
    et_min_arr = (fired_et.dt.hour * 60 + fired_et.dt.minute).to_numpy(dtype=np.int32)

    if 'is_long' in out.columns and out['is_long'].notna().all():   # Opus audit SF-1: is_long is what the engine trades; 26 fires have dir='NA'
        dir_arr = np.where(out['is_long'].astype(float).to_numpy() > 0.5, 1, -1)
    elif 'dir' in out.columns:
        _d_raw = out['dir'].astype(str).str.upper()
        _d_num = pd.to_numeric(out['dir'], errors='coerce')
        dir_arr = np.where((_d_raw == 'SHORT') | (_d_num < 0), -1, np.where((_d_raw == 'LONG') | (_d_num > 0), 1, 0))
    else:
        dir_arr = np.where(out['is_long'].fillna(True).astype(bool).to_numpy(), 1, -1)

    regimes = []
    sub_tags = []
    exp_dirs = []
    against_arr = []
    with_arr = []

    eff_dates = out['eff_session_date'].astype(str).tolist()
    sessions = out['session'].astype(str).tolist()

    for i in range(len(out)):
        d = eff_dates[i]
        sess = sessions[i]
        pva = SCL.get_prior_va(va_map, sorted_va_dates, d)
        reg, sub, _ = SCL.compute_causal_va_ib(bars_by_day.get(d), pva, int(t_cut_sec_arr[i]), sess)
        ed = 1 if sub == 'EXPANSION_UP' else (-1 if sub == 'EXPANSION_DN' else 0)
        ag = (reg == 'EXPANSION') and (dir_arr[i] == -ed)
        wt = (reg == 'EXPANSION') and (dir_arr[i] == ed)
        regimes.append(reg)
        sub_tags.append(sub)
        exp_dirs.append(ed)
        against_arr.append(ag)
        with_arr.append(wt)

    out['et_min'] = et_min_arr
    out['dir_sign'] = dir_arr
    out['va_ib_regime'] = regimes
    out['va_ib_sub'] = sub_tags
    out['exp_dir'] = exp_dirs
    out['against_expansion'] = against_arr
    out['with_expansion'] = with_arr

    day_lut = t0_t1_scored_days.set_index('eff_session_date')[['t0_pred', 't0_tercile', 't1_pred', 't1_tercile']]
    out['t0_pred'] = out['eff_session_date'].astype(str).map(day_lut['t0_pred'])
    out['t0_tercile'] = out['eff_session_date'].astype(str).map(day_lut['t0_tercile'])
    out['t1_pred'] = out['eff_session_date'].astype(str).map(day_lut['t1_pred'])
    out['t1_tercile'] = out['eff_session_date'].astype(str).map(day_lut['t1_tercile'])
    # Strict intraday causality (Opus 3-day review E5): T0 is known from 09:30 ET, T1 from 10:00 ET, and only for RTH fires
    # (a Globex fire precedes its session's 09:30), so blank them elsewhere. Moved here from regime_forward.py.
    _rth = out['session'].astype(str) == 'RTH'
    _em = pd.to_numeric(out['et_min'], errors='coerce').fillna(-1)
    out.loc[~(_rth & (_em >= 570)), ['t0_pred', 't0_tercile']] = np.nan
    out.loc[~(_rth & (_em >= 600)), ['t1_pred', 't1_tercile']] = np.nan
    return out


_LIVE = {}   # set in main(): the shared J146 live-like context (verified engine)


def run_b0_livelike(fires, all_days, unit_stats, sig_class_map, blind_mask, stand_down_mask=None):
    """B0 live-like book on the VERIFIED engine (flip_stale_engine via j146.simulate_arm: S2 day gate, off-for-the-day,
    $1k DLL, no opposite-direction stacking, OVN SHORT profit lock, OVN LONG demoted). A stand-down is a GATE, exactly like
    every live trade-prevention gate (hr-073): the fire stays in the candidate set (its shadow outcome still feeds the
    S2 day switch, but NOT off-for-the-day, which counts taken trades only, same as live) and is refused an order (reason ARM_STAND_DOWN). Claude audit 2026-11-27: J159's first
    version removed fires before a re-implemented no-opp in tournament.simulate_book (363 vs 297 BUSY_OPPOSITE; baseline
    -1,210.70 vs the verified -1,519.95)."""
    C = _LIVE
    a = J146.run_live_like_book(C, stand_down_mask=stand_down_mask)
    daily = pd.Series(a['eff_pnl']).groupby(C['fires']['eff_session_date'].astype(str).values).sum().reindex(all_days, fill_value=0.0)
    return {
        'book_pnl': float(daily.sum()),
        'max_dd': float(a['summary']['max_drawdown']),
        'n_trades': int(a['taken'].sum()),
        'daily': daily,
        'taken': np.asarray(a['taken'], dtype=bool),
        'reasons': np.asarray(a['reasons'], dtype=object),
    }


def block_bootstrap_ci(diff_daily_vals, n_boot=N_BOOT, block_days=BLOCK_DAYS, seed=SEED):
    """Day-blocked bootstrap 95% CI on total P&L delta (cv-025 cluster collapse)."""
    rng = np.random.default_rng(seed)
    n = len(diff_daily_vals)
    blocks = [diff_daily_vals[i:i + block_days] for i in range(0, n, block_days)]
    nb = len(blocks)
    totals = np.empty(n_boot, dtype=float)
    for b in range(n_boot):
        idx = rng.integers(0, nb, size=nb)
        sample = np.concatenate([blocks[j] for j in idx])[:n]
        totals[b] = float(sample.sum())
    return float(np.quantile(totals, 0.025)), float(np.quantile(totals, 0.975))


def day_block_permute_map(all_days, block_days=BLOCK_DAYS, rng=None):
    """Return a dict mapping each day in all_days to a permuted donor day via day-block permutation."""
    blocks = [all_days[i:i + block_days] for i in range(0, len(all_days), block_days)]
    perm_idx = rng.permutation(len(blocks))
    perm_days = [d for idx in perm_idx for d in blocks[idx]]
    return {orig: don for orig, don in zip(all_days, perm_days)}


def build_day_minute_regime_lut(ctx, all_days):
    """Precompute per-day (ts_offset_sec, regime, exp_dir) for fast day-block permutation placebo of Arm A."""
    bars_by_day = ctx['bars_by_day']
    va_map = ctx['va_map']
    sorted_va = sorted(va_map.keys())
    lut = {}
    for d in all_days:
        b = bars_by_day.get(d)
        pva = SCL.get_prior_va(va_map, sorted_va, d)
        if b is None or pva is None or len(b['ts_sec']) == 0:
            lut[d] = (np.array([], dtype=np.int32), [], [])
            continue
        em = b['et_min']
        cl = b['close']
        hi = b['high']
        lo = b['low']
        # Compute causal va_ib state at each bar for RTH and GLX
        # Store (et_min, reg_rth, ed_rth, reg_glx, ed_glx)
        # Fast linear pass for RTH & GLX separately
        m_rth = (em >= 570) & (em < 1080)   # RTH-date bars only (Opus audit MF-2): eff_d arrays start with the prior evening's 18:00-23:59 bars
        m_glx = (em >= 1080) | (em < 570)
        reg_rth, ed_rth = _fast_regime_series(em[m_rth], cl[m_rth], hi[m_rth], lo[m_rth], pva, is_rth=True)
        reg_glx, ed_glx = _fast_regime_series(em[m_glx], cl[m_glx], hi[m_glx], lo[m_glx], pva, is_rth=False)
        lut[d] = {
            'RTH': (_session_order_min(em[m_rth], 'RTH'), reg_rth, ed_rth),
            'GLOBEX': (_session_order_min(em[m_glx], 'GLOBEX'), reg_glx, ed_glx),
        }
    return lut


def _fast_regime_series(em_s, cl_s, hi_s, lo_s, pva, is_rth, consec_n=15):
    n = len(cl_s)
    regs = ['BALANCE'] * n
    eds = np.zeros(n, dtype=np.int8)
    if n == 0:
        return regs, eds
    pd_val, pd_vah = float(pva['val']), float(pva['vah'])
    ib_h, ib_l = np.nan, np.nan
    if is_rth:
        m_ib = (em_s >= 570) & (em_s < 630)
        if m_ib.sum() > 0:
            ib_h = float(hi_s[m_ib].max())
            ib_l = float(lo_s[m_ib].min())
    ca, cb = 0, 0
    for j in range(n):
        cj = float(cl_s[j])
        ej = int(em_s[j])
        ca = ca + 1 if cj > pd_vah else 0
        cb = cb + 1 if cj < pd_val else 0
        exp_u = ca >= consec_n
        exp_d = cb >= consec_n
        if is_rth and ej >= 630 and not np.isnan(ib_h):
            exp_u = exp_u and (cj > ib_h)
            exp_d = exp_d and (cj < ib_l)
        if exp_u:
            regs[j] = 'EXPANSION'
            eds[j] = 1
        elif exp_d:
            regs[j] = 'EXPANSION'
            eds[j] = -1
    return regs, eds


def _session_order_min(em, session_name):
    """Minutes since the session's own start, monotonic within a session (et_min wraps at midnight; RTH arrays may start
    with the prior evening). Opus audit MF-1: the placebo's searchsorted needs a sorted key."""
    em = np.asarray(em, dtype=np.int64)
    if session_name == 'RTH':
        return np.where(em >= 1080, em - 2520, em - 570)
    return np.where(em >= 1080, em - 1080, em + 360)


def evaluate_arm(
    name,
    sd_mask,
    always_on_mask,
    fires,
    all_days,
    unit_stats,
    sig_class_map,
    blind_mask,
    base_res,
    placebo_fn,
    n_placebo=N_PLACEBO,
    seed=SEED,
):
    """Evaluate one arm with all Amendment 3 controls."""
    arm_res = run_b0_livelike(fires, all_days, unit_stats, sig_class_map, blind_mask, stand_down_mask=sd_mask)
    ao_res = run_b0_livelike(fires, all_days, unit_stats, sig_class_map, blind_mask, stand_down_mask=always_on_mask)

    diff_daily = (arm_res['daily'] - base_res['daily']).to_numpy(dtype=float)
    obs_delta = float(diff_daily.sum())
    mid = len(all_days) // 2
    delta_h1 = float(diff_daily[:mid].sum())
    delta_h2 = float(diff_daily[mid:].sum())
    delta_drop_best = float(obs_delta - np.max(diff_daily)) if len(diff_daily) else 0.0
    ci_lo, ci_hi = block_bootstrap_ci(diff_daily, n_boot=N_BOOT, block_days=BLOCK_DAYS, seed=seed)

    n_removed = int(sd_mask.sum())
    n_acted = int((sd_mask & base_res['taken']).sum())
    ud = BS.up_down_split(pd.Series(diff_daily, index=all_days), _LIVE.get('nq_moves', {}))   # E1: the arm's DELTA by up / down day

    # 200 day-block label-permutation placebos
    rng = np.random.default_rng(seed)
    plac_deltas = np.empty(n_placebo, dtype=float)
    for k in range(n_placebo):
        pmask = placebo_fn(rng)
        pres = run_b0_livelike(fires, all_days, unit_stats, sig_class_map, blind_mask, stand_down_mask=pmask)
        plac_deltas[k] = pres['book_pnl'] - base_res['book_pnl']
    placebo_p = float(np.mean(plac_deltas >= obs_delta))

    # 10 largest removed trades by |y|
    rem_df = fires.loc[sd_mask, ['id', 'eff_session_date', 'session', 'setup_type', 'bet_class', 'dir_sign', 'y']].copy()
    rem_df['base_taken'] = base_res['taken'][sd_mask]
    rem_df['base_reason'] = base_res['reasons'][sd_mask]
    rem_df['abs_y'] = rem_df['y'].abs()
    top10 = rem_df.sort_values('abs_y', ascending=False).head(10).drop(columns=['abs_y']).to_dict(orient='records')

    return {
        'arm': name,
        'n_removed': n_removed,
        'n_acted': n_acted,
        'base_pnl': round(base_res['book_pnl'], 2),
        'arm_pnl': round(arm_res['book_pnl'], 2),
        'delta_pnl': round(obs_delta, 2),
        'base_dd': round(base_res['max_dd'], 2),
        'arm_dd': round(arm_res['max_dd'], 2),
        'delta_dd': round(arm_res['max_dd'] - base_res['max_dd'], 2),
        'arm_trades': arm_res['n_trades'],
        'ci_95': [round(ci_lo, 2), round(ci_hi, 2)],
        'delta_h1': round(delta_h1, 2),
        'delta_h2': round(delta_h2, 2),
        'delta_drop_best': round(delta_drop_best, 2),
        'always_on_pnl': round(ao_res['book_pnl'], 2),
        'always_on_delta': round(ao_res['book_pnl'] - base_res['book_pnl'], 2),
        'placebo_p': round(placebo_p, 4),
        'placebo_mean': round(float(np.mean(plac_deltas)), 2),
        'top10_removed': top10,
        'up_down_delta': ud,
        'passes_both_directions': BS.passes_both_directions(ud),
    }


def main():
    print('=== J159 PART 3 ARMING TEST ON COMBINED B0 LIVE-LIKE REPLAY ===')
    ctx = SCL.load_causal_tables(forward_cutoff=SCL.FORWARD_CUTOFF)
    causal = SCL.compute_session_stats_and_causal_adr(ctx['bars_by_day'], ctx['early_close_map'])
    day_df = SCL.build_part2_day_factors(ctx, causal=causal)
    models = SCL.fit_t0_t1_models(day_df)
    scored_days = SCL.score_t0_t1_days(day_df, models)
    print(f'T0 DISCOVERY terciles: q33={models["t0"]["q33"]:.4f}, q67={models["t0"]["q67"]:.4f} (n={models["t0"]["n_disc"]})')
    print(f'T1 DISCOVERY terciles: q33={models["t1"]["q33"]:.4f}, q67={models["t1"]["q67"]:.4f} (n={models["t1"]["n_disc"]})')

    C = J146.build_live_like_context(WINDOW_END)
    _LIVE.update(C)
    fires = C['fires']
    SCL.assert_non_sealed_and_pre_cutoff(fires['eff_session_date'], 'live_like_context')
    if 'y' not in fires.columns:
        fires['y'] = fires['dollars_LIVE'].astype(float).fillna(0.0)
    for fid, (ny, _ns, _o) in C['ovn_override_map'].items():   # report-only y for the top-10 tables
        fires.loc[fires['id'].astype(int) == int(fid), 'y'] = ny
    tagged = tag_fires_causal(fires, ctx, scored_days)
    _LIVE['nq_moves'] = BS.nq_session_moves(ctx['bars_by_day'])   # _LIVE is a copy of C taken above
    assert (tagged['id'].values == fires['id'].values).all(), 'tagging must keep record order'
    fires = tagged
    C['fires'] = fires
    ovn_rep = {'n_candidates': len(C['ovn_override_map']), 'changed': [], 'delta_total': 0.0}
    all_days = C['all_days']
    blind_mask = C['data']['bm']
    unit_stats = C['data']['us']
    sig_class_map = C['data']['scm']

    base_res = run_b0_livelike(fires, all_days, unit_stats, sig_class_map, blind_mask)
    print(f'\n[BASELINE B0 LIVE-LIKE] book_pnl={base_res["book_pnl"]:+.2f}, max_dd={base_res["max_dd"]:.2f}, n_trades={base_res["n_trades"]}')
    print(f'[J146 RECONCILIATION] J146 live-like current-with-lock (pre-11-27 parity) = {J146_REF_PNL:+.2f}; diff = {base_res["book_pnl"] - J146_REF_PNL:+.2f}')
    print(f'  OVN profit lock report: n_candidates={ovn_rep["n_candidates"]}, changed={len(ovn_rep["changed"])}, delta_total={ovn_rep.get("delta_total", 0.0):+.2f}')

    # Precompute lookup structures for day-block label permutation placebos
    reg_lut = build_day_minute_regime_lut(ctx, all_days)
    t1_by_day = scored_days.set_index('eff_session_date')['t1_tercile'].to_dict()
    t0_by_day = scored_days.set_index('eff_session_date')['t0_tercile'].to_dict()

    f_dates = fires['eff_session_date'].astype(str).tolist()
    f_sess = fires['session'].astype(str).tolist()
    f_etm = fires['et_min'].to_numpy(dtype=np.int32)
    f_so = np.array([_session_order_min([m], s)[0] for m, s in zip(f_etm, f_sess)], dtype=np.int64)
    f_dir = fires['dir_sign'].to_numpy(dtype=int)
    f_bc = fires['bet_class'].astype(str)
    f_em = fires['sim_exit_model'].astype(str)

    elig_a = (f_bc.isin(['VALUE_FADE', 'GLOBEX_LEVEL']) & (f_em == 'STOP_TARGET_EXPIRY')).to_numpy(dtype=bool)
    elig_b = ((fires['session'].astype(str) == 'RTH') & (f_bc == 'VALUE_FADE') & (fires['et_min'] >= 600)).to_numpy(dtype=bool)
    elig_c = ((fires['session'].astype(str) == 'RTH') & (f_bc == 'CONTINUATION_LEGACY')).to_numpy(dtype=bool)

    def _placebo_a(rng, dmap=None):
        if dmap is None:
            dmap = day_block_permute_map(all_days, BLOCK_DAYS, rng)
        out = np.zeros(len(fires), dtype=bool)
        for i in np.flatnonzero(elig_a):
            don = dmap[f_dates[i]]
            entry = reg_lut.get(don)
            if not isinstance(entry, dict):
                continue
            em_s, regs, eds = entry[f_sess[i]]
            if len(em_s) == 0:
                continue
            # Strictly prior bar in donor session
            pos = int(np.searchsorted(em_s, f_so[i], side='left')) - 1
            if pos >= 0 and regs[pos] == 'EXPANSION' and f_dir[i] == -int(eds[pos]):
                out[i] = True
        return out

    def _placebo_b(rng):
        dmap = day_block_permute_map(all_days, BLOCK_DAYS, rng)
        t1_p = np.array([t1_by_day.get(dmap[d], np.nan) == 3 for d in f_dates], dtype=bool)
        return elig_b & t1_p

    def _placebo_c(rng):
        dmap = day_block_permute_map(all_days, BLOCK_DAYS, rng)
        t0_p = np.array([t0_by_day.get(dmap[d], np.nan) == 1 for d in f_dates], dtype=bool)
        return elig_c & t0_p

    m_a = arm_a_stand_down(fires)
    m_b = arm_b_stand_down(fires)
    m_c = arm_c_stand_down(fires)
    assert (_placebo_a(None, {d: d for d in all_days}) == m_a).all(), 'placebo A with the identity day map must reproduce the real arm (Opus audit MF-1)'

    res_a = evaluate_arm('ARM_A', m_a, arm_a_always_on_mask(fires), fires, all_days, unit_stats, sig_class_map, blind_mask, base_res, _placebo_a, seed=SEED + 1)
    res_b = evaluate_arm('ARM_B', m_b, arm_b_always_on_mask(fires), fires, all_days, unit_stats, sig_class_map, blind_mask, base_res, _placebo_b, seed=SEED + 2)
    res_c = evaluate_arm('ARM_C', m_c, arm_c_always_on_mask(fires), fires, all_days, unit_stats, sig_class_map, blind_mask, base_res, _placebo_c, seed=SEED + 3)

    primaries = [res_a, res_b, res_c]
    holm_p = PC.holm_adjust(np.array([r['placebo_p'] for r in primaries], dtype=float))
    for r, hp in zip(primaries, holm_p):
        r['holm_p'] = round(float(hp), 4)
        if r['n_acted'] < 40:
            r['verdict'] = 'INCONCLUSIVE (N_acted<40)'
        elif r['holm_p'] <= 0.10 and r['delta_h1'] > 0 and r['delta_h2'] > 0 and r['placebo_p'] <= 0.10 and r['delta_drop_best'] > 0:
            r['verdict'] = 'PASS'
        else:
            r['verdict'] = 'FAIL'

    print('\n[PRIMARY ARMS (Holm over 3)]')
    for r in primaries:
        print(
            f"  {r['arm']} | N_rem={r['n_removed']} N_act={r['n_acted']} | "
            f"base={r['base_pnl']:+.2f} arm={r['arm_pnl']:+.2f} delta={r['delta_pnl']:+.2f} | "
            f"CI95={r['ci_95']} | H1={r['delta_h1']:+.2f} H2={r['delta_h2']:+.2f} | "
            f"drop_best={r['delta_drop_best']:+.2f} | plac_p={r['placebo_p']:.4f} holm_p={r['holm_p']:.4f} | "
            f"always_on={r['always_on_delta']:+.2f} | {r['verdict']}"
        )

    # Secondary variants (reported, not counted)
    sec_defs = {
        'A_all_exp_fades': lead_l1_stand_down(fires),   # = lead L1 (Amendment 4)
        'A_active_only': m_a & (fires['origin_status'].astype(str) == 'ACTIVE').to_numpy(dtype=bool),
        'A_rth_only': m_a & (fires['session'].astype(str) == 'RTH').to_numpy(dtype=bool),
        'A_glx_only': m_a & (fires['session'].astype(str) == 'GLOBEX').to_numpy(dtype=bool),
        'A_with_exp_fades': (f_bc.isin(['VALUE_FADE', 'GLOBEX_LEVEL']) & (f_em == 'STOP_TARGET_EXPIRY') & (fires['va_ib_regime'] == 'EXPANSION') & fires['with_expansion'].astype(bool)).to_numpy(dtype=bool),
    }
    secondaries = []
    print('\n[SECONDARY VARIANTS (not counted)]')
    for sname, smask in sec_defs.items():
        sres = run_b0_livelike(fires, all_days, unit_stats, sig_class_map, blind_mask, stand_down_mask=smask)
        diff_d = (sres['daily'] - base_res['daily']).to_numpy(dtype=float)
        mid = len(all_days) // 2
        item = {
            'variant': sname,
            'n_removed': int(smask.sum()),
            'n_acted': int((smask & base_res['taken']).sum()),
            'arm_pnl': round(sres['book_pnl'], 2),
            'delta_pnl': round(sres['book_pnl'] - base_res['book_pnl'], 2),
            'delta_h1': round(float(diff_d[:mid].sum()), 2),
            'delta_h2': round(float(diff_d[mid:].sum()), 2),
            'arm_dd': round(sres['max_dd'], 2),
        }
        secondaries.append(item)
        print(f"  {sname:18s} | N_rem={item['n_removed']} N_act={item['n_acted']} | delta={item['delta_pnl']:+.2f} | H1={item['delta_h1']:+.2f} H2={item['delta_h2']:+.2f}")

    out_obj = {
        'window': f'{all_days[0]}..{all_days[-1]}',
        'n_days': len(all_days),
        'n_fires': len(fires),
        'n_blind_masked': int(blind_mask.sum()),
        't0_model': models['t0'],
        't1_model': models['t1'],
        'baseline': {
            'book_pnl': round(base_res['book_pnl'], 2),
            'max_dd': round(base_res['max_dd'], 2),
            'n_trades': base_res['n_trades'],
            'j146_ref_pnl': J146_REF_PNL,
            'diff_vs_j146': round(base_res['book_pnl'] - J146_REF_PNL, 2),
        },
        'primaries': primaries,
        'secondaries': secondaries,
    }
    os.makedirs(os.path.join(ROOT, 'reports'), exist_ok=True)
    out_path = os.path.join(ROOT, 'reports', 'setup_capture_arming_2026-11-27.json')
    with open(out_path, 'w', encoding='utf-8') as fh:
        json.dump(out_obj, fh, indent=2)
    print(f'\nWrote {out_path}')


if __name__ == '__main__':
    main()
