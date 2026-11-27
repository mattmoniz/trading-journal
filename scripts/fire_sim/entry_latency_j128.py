#!/usr/bin/env python3
"""J128: Market-Entry Latency & Slippage Decomposition + Counterfactual Proposal Evaluation (Sim1, Read-Only).

Decomposes post-2026-10-19 Sim1 MARKET_DIRECT (and LIMIT_ESCALATED_MARKET) entry slippage into:
  (0) model_px -> fired_at (and bar-close fired_at+60s for acd bar-start rows)
  (a) signal-to-detect lag (fired_at -> created_at)
  (b) detect-to-submit lag (created_at -> submitted_at)
  (c) submit-to-fill lag (submitted_at -> fill receipt -> broker avg_fill_price)
  (d) price drift over each interval in points & $, by source, family, session, and ES 1-5s pre-submit move (Row 196).

Also evaluates 5 candidate execution improvements counterfactually on the actual NQ + ES tick stream
with day-blocked bootstrap CIs and explicit missed-fill adverse-selection checks:
  P1: Event-driven entry submission (created_at + await shadowPersister)
  P2: Shorter sweep cadence for market-entry rows only (2s / 3s poll grid)
  P3: Marketable-LIMIT at submit (K ticks through touch, bounded chase)
  P4: ES 1-5s causal rolling-quantile delay/skip rule (Row 196)
  P5: Selective market-entry routing (resting LIMIT at model_px + 90s/8pt escalation vs MARKET)

Strict compliance:
  - Read-only DB SELECTs (gemini_readonly). Zero production code edits, zero DB writes.
  - Sealed window (2025-05-17..2026-06-14) and >= 2026-11-27 strictly excluded & asserted.
  - Blind forward streams (SIM_FORWARD_TEST >= addedDate, ODTE_ORB_* >= 2026-11-25) strictly excluded from all outcomes/$.
"""
import argparse
import datetime
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MAIN_ROOT = ROOT if os.path.exists(os.path.join(ROOT, '.env')) else '/home/mmoniz/trading-journal'
DATA_ROOT = ROOT if os.path.exists(os.path.join(ROOT, 'scratch', 'fire_sim', 'fire_sim_outcomes.parquet')) else MAIN_ROOT
MSM_DIR = os.path.join(ROOT, 'scripts', 'msm')
for _p in (HERE, MSM_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import store  # noqa: E402
store.TICKS = os.path.join(DATA_ROOT, 'scratch', 'msm', 'ticks')

import missed_fill_gap as M  # noqa: E402

TICK = 0.25
DOLLARS_PER_POINT = 2.0
BOOT_REPS = 2000
BOOT_SEED = 20261126
POST_FIX_START = '2026-10-19'
ESCALATION_TIMEOUT_S = 90.0
MAX_CHASE_PTS = 8.0


def parse_ts_sec(ts_str, open_us):
    """Convert naive ET timestamp string (preserving fractional seconds) to session seconds since 18:00 ET."""
    if ts_str is None or pd.isna(ts_str) or str(ts_str) == 'None':
        return np.nan
    dt = datetime.datetime.fromisoformat(str(ts_str)[:26]).replace(tzinfo=store.ET)
    return (dt.timestamp() * 1_000_000.0 - open_us) / 1e6


def last_tick_px(sec, px, t_sec):
    """Last trade price at or before t_sec (returns nan if t_sec before first tick or invalid)."""
    if not np.isfinite(t_sec) or len(sec) == 0:
        return np.nan
    idx = int(np.searchsorted(sec, t_sec, side='right')) - 1
    if idx < 0:
        return float(px[0])
    return float(px[idx])


def load_update_timings(trade_dates):
    """Fetch first_upd_at and fill_upd_at from order_placements_updates for filled ENTRY rows."""
    M.assert_window_clean(trade_dates, 'load_update_timings')
    conn = M.get_ro_conn()
    try:
        sql = """
            SELECT o.setup_id,
                   o.client_order_id,
                   a.resolved_at::text AS resolved_at,
                   o.submitted_at::text AS submitted_at,
                   o.last_update_at::text AS last_update_at,
                   (o.raw_last_order_update->>'LastFillDateTime')::numeric AS last_fill_epoch,
                   (SELECT MIN(u.received_at)::text
                    FROM order_placements_updates u
                    WHERE u.client_order_id = o.client_order_id) AS first_upd_at,
                   (SELECT MIN(u.received_at)::text
                    FROM order_placements_updates u
                    WHERE u.client_order_id = o.client_order_id
                      AND (u.raw_message->>'OrderStatus')::int = 7) AS fill_upd_at
            FROM order_placements o
            JOIN active_setups a ON a.id = o.setup_id
            WHERE o.purpose = 'ENTRY'
              AND o.status = 'FILLED'
              AND a.trade_date >= %s AND a.trade_date <= %s
        """
        return pd.read_sql_query(sql, conn, params=(M.WINDOW_START, M.WINDOW_END))
    finally:
        conn.close()


def simulate_marketable_limit(sec, px, t_sub, side_sign, limit_px, window_s=15.0, through_ticks=1):
    """Simulate a marketable LIMIT order resting from t_sub to t_sub + window_s.

    Returns dict(filled: bool, fill_px: float|nan, t_fill: float|nan).
    When through_ticks=1, BUY requires px <= limit_px - TICK (conservative trade-through);
    when through_ticks=0, BUY requires px <= limit_px (touch).
    """
    if len(sec) == 0 or not np.isfinite(t_sub) or not np.isfinite(limit_px):
        return {'filled': False, 'fill_px': np.nan, 't_fill': np.nan}
    i0 = int(np.searchsorted(sec, t_sub, side='left'))
    i1 = int(np.searchsorted(sec, t_sub + window_s, side='right'))
    if i0 >= i1:
        return {'filled': False, 'fill_px': np.nan, 't_fill': np.nan}
    w = px[i0:i1]
    thr = through_ticks * TICK
    if side_sign > 0:
        hits = np.flatnonzero(w <= limit_px - thr + 1e-9)
    else:
        hits = np.flatnonzero(w >= limit_px + thr - 1e-9)
    if len(hits) == 0:
        return {'filled': False, 'fill_px': np.nan, 't_fill': np.nan}
    ih = i0 + int(hits[0])
    # If immediate tick is already at or better than limit, fills at min/max of tick and limit (price improvement)
    fill_px = float(min(limit_px, px[ih]) if side_sign > 0 else max(limit_px, px[ih]))
    return {'filled': True, 'fill_px': fill_px, 't_fill': float(sec[ih])}


def simulate_resting_limit_with_escalation(
    sec, px, t_sub, t_end, side_sign, limit_px,
    stop_px=np.nan, t1_px=np.nan,
    timeout_s=ESCALATION_TIMEOUT_S, max_chase_pts=MAX_CHASE_PTS,
    through_ticks=1, market_cross_pts=0.5,
):
    """Simulate orderSweep.js resting LIMIT at model limit_px with 90s/8pt escalation to MARKET.

    Cancels as STOP_INVALIDATED or T1_MISSED if stop_px or real (non-placeholder) t1_px is hit before fill.
    Returns dict(mode: 'LIMIT'|'ESCALATED_MARKET'|'STOP_INVALIDATED'|'T1_MISSED'|'UNFILLED', filled, fill_px, t_fill).
    """
    if len(sec) == 0 or not np.isfinite(t_sub) or not np.isfinite(limit_px) or t_sub >= t_end:
        return {'mode': 'UNFILLED', 'filled': False, 'fill_px': np.nan, 't_fill': np.nan}

    i0 = int(np.searchsorted(sec, t_sub, side='left'))
    i_end = int(np.searchsorted(sec, t_end, side='right'))
    if i0 >= i_end:
        return {'mode': 'UNFILLED', 'filled': False, 'fill_px': np.nan, 't_fill': np.nan}

    thr = through_ticks * TICK
    has_real_t1 = np.isfinite(t1_px) and abs(t1_px - limit_px) < 1000.0
    t_esc = min(t_end, t_sub + timeout_s)
    i_esc = int(np.searchsorted(sec, t_esc, side='left'))

    def _scan(lo_idx, hi_idx, allow_improve):
        for idx in range(lo_idx, min(hi_idx, i_end)):
            p = float(px[idx])
            if np.isfinite(stop_px) and ((side_sign > 0 and p <= stop_px) or (side_sign < 0 and p >= stop_px)):
                return {'mode': 'STOP_INVALIDATED', 'filled': False, 'fill_px': np.nan, 't_fill': float(sec[idx])}
            if has_real_t1 and ((side_sign > 0 and p >= t1_px) or (side_sign < 0 and p <= t1_px)):
                return {'mode': 'T1_MISSED', 'filled': False, 'fill_px': np.nan, 't_fill': float(sec[idx])}
            if (side_sign > 0 and p <= limit_px - thr + 1e-9) or (side_sign < 0 and p >= limit_px + thr - 1e-9):
                fp = float(min(limit_px, p) if side_sign > 0 else max(limit_px, p)) if (allow_improve and idx == lo_idx) else float(limit_px)
                return {'mode': 'LIMIT', 'filled': True, 'fill_px': fp, 't_fill': float(sec[idx])}
        return None

    # 1. Check natural LIMIT fill before 90s timeout
    res1 = _scan(i0, i_esc, allow_improve=True)
    if res1 is not None:
        return res1

    # 2. At 90s, check 8-pt chase guard
    if t_sub + timeout_s < t_end and i_esc < i_end:
        p_90 = last_tick_px(sec, px, t_sub + timeout_s)
        chase = side_sign * (p_90 - limit_px)
        if np.isfinite(chase) and chase <= max_chase_pts:
            p_mkt = last_tick_px(sec, px, t_sub + timeout_s + 1.0)
            return {
                'mode': 'ESCALATED_MARKET',
                'filled': True,
                'fill_px': float(p_mkt + side_sign * market_cross_pts),
                't_fill': float(t_sub + timeout_s + 1.0),
            }

    # 3. Left resting past 90s until t_end
    if i_esc < i_end:
        res2 = _scan(i_esc, i_end, allow_improve=False)
        if res2 is not None:
            return res2

    return {'mode': 'UNFILLED', 'filled': False, 'fill_px': np.nan, 't_fill': np.nan}


def causal_rolling_threshold_mask(values, dates, q=0.75, min_prior=20, window=60):
    """Strict causal rolling quantile flag: True if values[i] > quantile(prior_values, q).

    Uses ONLY strictly prior entries (never same-row or future; warm-up returns False).
    """
    n = len(values)
    flags = np.zeros(n, dtype=bool)
    hist = []
    for i in range(n):
        v = values[i]
        if len(hist) >= min_prior and np.isfinite(v):
            thr = float(np.quantile(hist[-window:], q))
            flags[i] = bool(v > thr)
        if np.isfinite(v):
            hist.append(float(v))
    return flags


def day_block_mean_ci(values, dates, reps=BOOT_REPS, seed=BOOT_SEED):
    """Day-blocked bootstrap of mean(values) returning n, days, mean, ci80, ci95, p_two_sided."""
    arr = np.asarray(values, dtype=float)
    d_arr = np.asarray(dates, dtype=str)
    ok = np.isfinite(arr)
    arr = arr[ok]
    d_arr = d_arr[ok]
    n = len(arr)
    if n == 0:
        return {'n': 0, 'days': 0, 'thin': True, 'sum': 0.0, 'mean': None, 'median': None, 'ci80': None, 'ci95': None, 'p_two_sided': None}
    uniq_days = np.unique(d_arr)
    g = len(uniq_days)
    groups = [arr[d_arr == d] for d in uniq_days]
    mean_v = float(np.mean(arr))
    med_v = float(np.median(arr))
    sum_v = float(np.sum(arr))
    ci80 = ci95 = p_two = None
    if g >= 2:
        rng = np.random.default_rng(seed)
        boots = np.empty(reps, dtype=float)
        idx_mat = rng.integers(0, g, size=(reps, g))
        for b in range(reps):
            boots[b] = float(np.mean(np.concatenate([groups[i] for i in idx_mat[b]])))
        ci80 = [M.round2(np.quantile(boots, 0.10)), M.round2(np.quantile(boots, 0.90))]
        ci95 = [M.round2(np.quantile(boots, 0.025)), M.round2(np.quantile(boots, 0.975))]
        p_pos = float(np.mean(boots <= 0.0))
        p_neg = float(np.mean(boots >= 0.0))
        p_two = M.round4(min(1.0, 2.0 * min(p_pos, p_neg)))
    return {
        'n': int(n),
        'days': int(g),
        'thin': bool(n < 20),
        'sum': M.round2(sum_v),
        'mean': M.round2(mean_v),
        'median': M.round2(med_v),
        'ci80': ci80,
        'ci95': ci95,
        'p_two_sided': p_two,
    }


def enrich_with_ticks_and_timings(mkt_df, upd_df):
    """Join tick-level NQ & ES prices at each stage timestamp onto non-blind paired trades."""
    df = mkt_df.merge(upd_df[['setup_id', 'resolved_at', 'first_upd_at', 'fill_upd_at']], left_on='id', right_on='setup_id', how='left')
    nq_cache, es_cache = {}, {}
    rows = []

    for r in df.itertuples():
        sd = M.session_date_from_fired_at(r.fired_at)
        M.assert_window_clean([r.trade_date], 'tick_row')
        if sd not in nq_cache:
            nq_cache[sd] = store.load_session(sd, 'NQ')
        if sd not in es_cache:
            es_cache[sd] = store.load_session(sd, 'ES')
        nq = nq_cache[sd]
        es = es_cache[sd]

        open_us = store.session_open_utc_us(sd)
        t_fire = parse_ts_sec(r.fired_at, open_us)
        t_eff_fire = (t_fire + 60.0) if r.source_kind == 'acd' else t_fire
        t_cre = parse_ts_sec(r.created_at, open_us)
        t_sub = parse_ts_sec(r.submitted_at, open_us)
        t_ack = parse_ts_sec(r.first_upd_at, open_us)
        t_fill_upd = parse_ts_sec(r.fill_upd_at, open_us)
        t_last_upd = parse_ts_sec(r.last_update_at, open_us)
        t_res = parse_ts_sec(r.resolved_at, open_us)
        t_exp = parse_ts_sec(r.expires_at, open_us)
        t_end_cands = [x for x in (t_res, t_exp, t_sub + 600.0) if np.isfinite(x)]
        t_end = min(t_end_cands) if t_end_cands else (t_sub + 600.0)
        stop_px = float(r.stop_level) if pd.notna(r.stop_level) else np.nan
        t1_px = float(r.t1_level) if pd.notna(r.t1_level) else np.nan

        sg = 1.0 if r.paired_side == 'BUY' else -1.0
        model_px = float(r.entry_zone_low)
        brk_px = float(r.paired_entry_px)
        entry_r = float(r.entry_R) if pd.notna(r.entry_R) else np.nan
        entry_live = float(r.entry_LIVE) if pd.notna(r.entry_LIVE) else np.nan

        if nq is not None and len(nq) > 0:
            n_sec, n_px = nq['sec'].values, nq['price'].values
            p_fire = last_tick_px(n_sec, n_px, t_fire)
            p_eff_fire = last_tick_px(n_sec, n_px, t_eff_fire)
            p_cre = last_tick_px(n_sec, n_px, t_cre)
            p_cre_p05 = last_tick_px(n_sec, n_px, t_cre + 0.5)
            p_sub = last_tick_px(n_sec, n_px, t_sub)
            p_sub_p5 = last_tick_px(n_sec, n_px, t_sub + 5.0)
            p_sub_p15 = last_tick_px(n_sec, n_px, t_sub + 15.0)
            p_upd = last_tick_px(n_sec, n_px, t_last_upd)
            # 2s and 3s poll simulation from created_at (uniform random poll phase or worst/mean)
            # Wait phase on a 2s/3s clock: deterministic modulo-grid next tick >= t_cre
            t_p2 = np.ceil(t_cre / 2.0) * 2.0
            t_p3 = np.ceil(t_cre / 3.0) * 3.0
            p_poll2 = last_tick_px(n_sec, n_px, t_p2)
            p_poll3 = last_tick_px(n_sec, n_px, t_p3)
            # NQ moves in 1, 3, 5s before submit
            nq_m1 = last_tick_px(n_sec, n_px, t_sub - 1.0)
            nq_m3 = last_tick_px(n_sec, n_px, t_sub - 3.0)
            nq_m5 = last_tick_px(n_sec, n_px, t_sub - 5.0)
        else:
            p_fire = p_eff_fire = p_cre = p_cre_p05 = p_sub = p_sub_p5 = p_sub_p15 = p_upd = p_poll2 = p_poll3 = np.nan
            nq_m1 = nq_m3 = nq_m5 = np.nan

        if es is not None and len(es) > 0:
            e_sec, e_px = es['sec'].values, es['price'].values
            es_0 = last_tick_px(e_sec, e_px, t_sub)
            es_m1 = last_tick_px(e_sec, e_px, t_sub - 1.0)
            es_m3 = last_tick_px(e_sec, e_px, t_sub - 3.0)
            es_m5 = last_tick_px(e_sec, e_px, t_sub - 5.0)
            # Trailing 30-min session beta (NQ move / ES move) for Row 196 catch-up gap
            if nq is not None and len(nq) > 0:
                w0 = t_sub - 1800.0
                nq_w0 = last_tick_px(n_sec, n_px, w0)
                es_w0 = last_tick_px(e_sec, e_px, w0)
                es_abs = abs(es_0 - es_w0)
                beta = abs(p_sub - nq_w0) / es_abs if es_abs >= 0.5 else 4.0
                beta = float(np.clip(beta, 1.0, 10.0))
            else:
                beta = 4.0
        else:
            es_0 = es_m1 = es_m3 = es_m5 = np.nan
            beta = 4.0

        # Signed ES moves in ticks:
        #   es_with_Xs > 0 => ES moved IN entry direction (running away / chasing)
        #   es_against_Xs > 0 => ES moved OPPOSITE to entry direction (dip / opposing momentum)
        es_with_1s = sg * (es_0 - es_m1) / TICK if np.isfinite(es_0) and np.isfinite(es_m1) else np.nan
        es_with_3s = sg * (es_0 - es_m3) / TICK if np.isfinite(es_0) and np.isfinite(es_m3) else np.nan
        es_with_5s = sg * (es_0 - es_m5) / TICK if np.isfinite(es_0) and np.isfinite(es_m5) else np.nan
        nq_with_5s = sg * (p_sub - nq_m5) / TICK if np.isfinite(p_sub) and np.isfinite(nq_m5) else np.nan
        # Row 196 catch-up gap aligned with entry direction (>0 => ES ran ahead in entry direction, NQ hasn't caught up yet)
        es_gap_5s = (es_with_5s * beta - nq_with_5s) if (np.isfinite(es_with_5s) and np.isfinite(nq_with_5s)) else np.nan

        # Signed dollar drifts (positive = favorable to entry, negative = adverse slippage cost)
        mod_to_fire = sg * (model_px - p_fire) * DOLLARS_PER_POINT
        mod_to_eff_fire = sg * (model_px - p_eff_fire) * DOLLARS_PER_POINT
        fire_to_cre = sg * (p_fire - p_cre) * DOLLARS_PER_POINT
        eff_fire_to_cre = sg * (p_eff_fire - p_cre) * DOLLARS_PER_POINT
        cre_to_sub = sg * (p_cre - p_sub) * DOLLARS_PER_POINT
        sub_to_upd = sg * (p_sub - p_upd) * DOLLARS_PER_POINT
        upd_to_brk = sg * (p_upd - brk_px) * DOLLARS_PER_POINT
        sub_to_brk = sg * (p_sub - brk_px) * DOLLARS_PER_POINT
        mod_to_brk = sg * (model_px - brk_px) * DOLLARS_PER_POINT
        c1_R = sg * (entry_r - brk_px) * DOLLARS_PER_POINT if np.isfinite(entry_r) else np.nan
        c1_LIVE = sg * (entry_live - brk_px) * DOLLARS_PER_POINT if np.isfinite(entry_live) else np.nan
        sim_vs_mod = sg * (entry_r - model_px) * DOLLARS_PER_POINT if np.isfinite(entry_r) else np.nan

        # Counterfactuals on NQ ticks
        # 1. Event-driven: fill at created_at + same crossing cost (brk_px - p_sub)
        cross_pts_signed = sg * (brk_px - p_sub)  # >0 means paid spread/impact above p_sub
        p_event_fill = p_cre_p05 + sg * cross_pts_signed
        event_save_usd = sg * (brk_px - p_event_fill) * DOLLARS_PER_POINT
        # Also pure cre_to_sub (no 0.5s shift)
        p_poll2_fill = p_poll2 + sg * cross_pts_signed
        poll2_save_usd = sg * (brk_px - p_poll2_fill) * DOLLARS_PER_POINT
        p_poll3_fill = p_poll3 + sg * cross_pts_signed
        poll3_save_usd = sg * (brk_px - p_poll3_fill) * DOLLARS_PER_POINT

        # 2. ES delay counterfactuals (+5s and +15s from submitted_at, keeping crossing cost)
        delay5_save_usd = sg * (brk_px - (p_sub_p5 + sg * cross_pts_signed)) * DOLLARS_PER_POINT
        delay15_save_usd = sg * (brk_px - (p_sub_p15 + sg * cross_pts_signed)) * DOLLARS_PER_POINT

        # 3. Marketable-LIMIT counterfactuals (K ticks through touch at t_sub)
        mlim = {}
        if nq is not None and len(nq) > 0 and np.isfinite(p_sub):
            for k in (0, 1, 2, 4, 8):
                for win in (15.0, 90.0):
                    for thr in (1, 0):
                        res = simulate_marketable_limit(n_sec, n_px, t_sub, sg, p_sub + sg * k * TICK, window_s=win, through_ticks=thr)
                        mlim[f'mlim_k{k}_w{int(win)}_t{thr}_filled'] = res['filled']
                        mlim[f'mlim_k{k}_w{int(win)}_t{thr}_px'] = res['fill_px']
            # 4. Resting LIMIT at model_px + 90s/8pt escalation (exact orderSweep.js LIMIT path)
            rlim = simulate_resting_limit_with_escalation(
                n_sec, n_px, t_sub, t_end, sg, model_px,
                stop_px=stop_px, t1_px=t1_px,
                timeout_s=ESCALATION_TIMEOUT_S, max_chase_pts=MAX_CHASE_PTS,
                through_ticks=1, market_cross_pts=max(0.25, float(cross_pts_signed) if np.isfinite(cross_pts_signed) else 0.5),
            )
            rlim_t0 = simulate_resting_limit_with_escalation(
                n_sec, n_px, t_sub, t_end, sg, model_px,
                stop_px=stop_px, t1_px=t1_px,
                timeout_s=ESCALATION_TIMEOUT_S, max_chase_pts=MAX_CHASE_PTS,
                through_ticks=0, market_cross_pts=max(0.25, float(cross_pts_signed) if np.isfinite(cross_pts_signed) else 0.5),
            )
        else:
            rlim = {'mode': 'UNFILLED', 'filled': False, 'fill_px': np.nan}
            rlim_t0 = {'mode': 'UNFILLED', 'filled': False, 'fill_px': np.nan}

        row_dict = {
            'id': int(r.id),
            'trade_date': str(r.trade_date),
            'session_date': sd,
            'setup_type': str(r.setup_type),
            'family': str(r.family),
            'source_kind': str(r.source_kind),
            'session': str(r.session),
            'exec_substate': str(r.exec_substate),
            'paired_side': str(r.paired_side),
            'fill_mode_R': str(r.fill_mode_R),
            'broker_dollars': float(r.broker_dollars),
            'dollars_R': float(r.dollars_R) if pd.notna(r.dollars_R) else np.nan,
            'model_px': model_px,
            'brk_px': brk_px,
            'entry_r': entry_r,
            't_fire': t_fire,
            't_cre': t_cre,
            't_sub': t_sub,
            's2c_s': t_cre - t_fire,
            'eff_s2c_s': t_cre - t_eff_fire,
            'c2s_s': t_sub - t_cre,
            's2ack_s': t_ack - t_sub if np.isfinite(t_ack) else np.nan,
            's2fill_s': t_fill_upd - t_sub if np.isfinite(t_fill_upd) else (t_last_upd - t_sub),
            's2lu_s': t_last_upd - t_sub,
            'mod_to_fire_usd': mod_to_fire,
            'mod_to_eff_fire_usd': mod_to_eff_fire,
            'fire_to_cre_usd': fire_to_cre,
            'eff_fire_to_cre_usd': eff_fire_to_cre,
            'cre_to_sub_usd': cre_to_sub,
            'sub_to_upd_usd': sub_to_upd,
            'upd_to_brk_usd': upd_to_brk,
            'sub_to_brk_usd': sub_to_brk,
            'mod_to_brk_usd': mod_to_brk,
            'c1_R_usd': c1_R,
            'c1_LIVE_usd': c1_LIVE,
            'sim_vs_mod_usd': sim_vs_mod,
            'cross_ticks': cross_pts_signed / TICK if np.isfinite(cross_pts_signed) else np.nan,
            'es_with_1s': es_with_1s,
            'es_with_3s': es_with_3s,
            'es_with_5s': es_with_5s,
            'es_gap_5s': es_gap_5s,
            'event_save_usd': event_save_usd,
            'poll2_save_usd': poll2_save_usd,
            'poll3_save_usd': poll3_save_usd,
            'delay5_save_usd': delay5_save_usd,
            'delay15_save_usd': delay15_save_usd,
            'rlim_mode': rlim['mode'],
            'rlim_filled': rlim['filled'],
            'rlim_px': rlim['fill_px'],
            'rlim_save_usd': (sg * (brk_px - rlim['fill_px']) * DOLLARS_PER_POINT) if rlim['filled'] else np.nan,
            'rlim_t0_mode': rlim_t0['mode'],
            'rlim_t0_filled': rlim_t0['filled'],
            'rlim_t0_save_usd': (sg * (brk_px - rlim_t0['fill_px']) * DOLLARS_PER_POINT) if rlim_t0['filled'] else np.nan,
        }
        row_dict.update(mlim)
        rows.append(row_dict)

    return pd.DataFrame(rows)


def summarize_intervals(sub_df):
    """Return timing percentiles + interval drift sums/means/CI80 for a DataFrame slice."""
    n = len(sub_df)
    if n == 0:
        return {'n': 0}
    days = sub_df['trade_date'].values
    timings = {}
    for col in ('s2c_s', 'eff_s2c_s', 'c2s_s', 's2ack_s', 's2fill_s'):
        v = sub_df[col].dropna().values
        timings[col] = {
            'p50': M.round2(np.median(v)) if len(v) else None,
            'p90': M.round2(np.quantile(v, 0.90)) if len(v) else None,
            'mean': M.round2(np.mean(v)) if len(v) else None,
        }
    drifts = {}
    for col in ('mod_to_fire_usd', 'mod_to_eff_fire_usd', 'fire_to_cre_usd', 'eff_fire_to_cre_usd',
                'cre_to_sub_usd', 'sub_to_upd_usd', 'upd_to_brk_usd', 'sub_to_brk_usd',
                'mod_to_brk_usd', 'c1_R_usd', 'sim_vs_mod_usd'):
        drifts[col] = day_block_mean_ci(sub_df[col].values, days)
    closure_err = float(np.max(np.abs(
        (sub_df['mod_to_fire_usd'] + sub_df['fire_to_cre_usd'] + sub_df['cre_to_sub_usd'] + sub_df['sub_to_brk_usd'])
        - sub_df['mod_to_brk_usd']
    )))
    return {
        'n': int(n),
        'days': int(sub_df['trade_date'].nunique()),
        'thin': bool(n < 20),
        'timings': timings,
        'drifts': drifts,
        'closure_max_abs_err': round(closure_err, 6),
    }


def evaluate_proposals(dr, esc_dr):
    """Evaluate Proposals P1-P5 with CIs and missed-fill P&L checks."""
    n = len(dr)
    days = dr['trade_date'].values
    out = {}

    # P1: Event-driven entry submission (immediate sweep at created_at + 0.5s)
    p1_all = day_block_mean_ci(dr['event_save_usd'].values, days)
    p1_by_src = {k: day_block_mean_ci(g['event_save_usd'].values, g['trade_date'].values) for k, g in dr.groupby('source_kind')}
    p1_no_vac = dr[dr['family'] != 'VACUUM_EXP']
    p1_amt = dr[dr['family'] == 'AMT_TELL']
    out['P1_event_driven_submission'] = {
        'all_market_direct': p1_all,
        'cre_to_sub_raw_all': day_block_mean_ci(dr['cre_to_sub_usd'].values, days),
        'by_source': p1_by_src,
        'non_vacuum_exp': day_block_mean_ci(p1_no_vac['event_save_usd'].values, p1_no_vac['trade_date'].values),
        'amt_tell_only': day_block_mean_ci(p1_amt['event_save_usd'].values, p1_amt['trade_date'].values),
    }

    # P2: Shorter sweep cadence for market-entry rows only (2s / 3s clock)
    out['P2_shorter_sweep_cadence'] = {
        'poll_2s_all': day_block_mean_ci(dr['poll2_save_usd'].values, days),
        'poll_3s_all': day_block_mean_ci(dr['poll3_save_usd'].values, days),
        'poll_2s_amt_tell': day_block_mean_ci(p1_amt['poll2_save_usd'].values, p1_amt['trade_date'].values),
        'poll_3s_amt_tell': day_block_mean_ci(p1_amt['poll3_save_usd'].values, p1_amt['trade_date'].values),
    }

    # P3: Marketable-LIMIT (K ticks through touch at submit)
    mlim_res = {}
    sg = np.where(dr['paired_side'] == 'BUY', 1.0, -1.0)
    for k in (0, 1, 2, 4, 8):
        for win in (15, 90):
            for thr in (1, 0):
                key = f'k{k}_w{win}_t{thr}'
                f_mask = dr[f'mlim_{key}_filled'].values.astype(bool)
                f_px = dr[f'mlim_{key}_px'].values
                entry_save_filled = sg[f_mask] * (dr['brk_px'].values[f_mask] - f_px[f_mask]) * DOLLARS_PER_POINT
                # Net impact per intent: filled trades gain entry_save_filled; missed trades lose broker_dollars!
                net_per_intent = np.where(f_mask, sg * (dr['brk_px'].values - f_px) * DOLLARS_PER_POINT, -dr['broker_dollars'].values)
                missed_brk = dr.loc[~f_mask, 'broker_dollars'].values
                missed_days = dr.loc[~f_mask, 'trade_date'].values
                mlim_res[key] = {
                    'k_ticks': k,
                    'window_s': win,
                    'through_ticks': thr,
                    'fill_rate': M.round4(float(f_mask.mean())),
                    'n_filled': int(f_mask.sum()),
                    'n_missed': int((~f_mask).sum()),
                    'entry_saved_on_filled': day_block_mean_ci(entry_save_filled, days[f_mask]),
                    'missed_trades_actual_broker_pnl': day_block_mean_ci(missed_brk, missed_days),
                    'net_total_pnl_delta_per_intent': day_block_mean_ci(net_per_intent, days),
                }
    out['P3_marketable_limit'] = mlim_res

    # P4: ES 1-5s adverse-move delay / skip rules (causal rolling quantile, hr-003)
    dr_sorted = dr.sort_values(['trade_date', 't_sub', 'id']).reset_index(drop=True)
    p4_out = {}
    for sig_col, label in [
        ('es_with_3s', 'ES_moved_WITH_entry_3s'),
        ('es_with_5s', 'ES_moved_WITH_entry_5s'),
        ('es_gap_5s', 'ES_NQ_catchup_gap_5s'),
    ]:
        # Invert sign for "against" check too
        for q in (0.75, 0.85):
            flag = causal_rolling_threshold_mask(dr_sorted[sig_col].values, dr_sorted['trade_date'].values, q=q, min_prior=20, window=60)
            # Skip rule: net delta = -broker_dollars on flagged trades, 0 on unflagged
            skip_delta = np.where(flag, -dr_sorted['broker_dollars'].values, 0.0)
            # Delay 5s & 15s rule on flagged trades: entry_save = delay5_save_usd or delay15_save_usd
            d5_delta = np.where(flag, dr_sorted['delay5_save_usd'].values, 0.0)
            d15_delta = np.where(flag, dr_sorted['delay15_save_usd'].values, 0.0)
            f_days = dr_sorted.loc[flag, 'trade_date'].values
            p4_out[f'{label}_q{int(q*100)}'] = {
                'n_flagged': int(flag.sum()),
                'flagged_sub_to_brk_usd': day_block_mean_ci(dr_sorted.loc[flag, 'sub_to_brk_usd'].values, f_days),
                'unflagged_sub_to_brk_usd': day_block_mean_ci(dr_sorted.loc[~flag, 'sub_to_brk_usd'].values, dr_sorted.loc[~flag, 'trade_date'].values),
                'flagged_broker_pnl': day_block_mean_ci(dr_sorted.loc[flag, 'broker_dollars'].values, f_days),
                'skip_rule_net_delta_all': day_block_mean_ci(skip_delta, dr_sorted['trade_date'].values),
                'delay5s_entry_save_flagged': day_block_mean_ci(dr_sorted.loc[flag, 'delay5_save_usd'].values, f_days),
                'delay5s_entry_save_all': day_block_mean_ci(d5_delta, dr_sorted['trade_date'].values),
                'delay15s_entry_save_flagged': day_block_mean_ci(dr_sorted.loc[flag, 'delay15_save_usd'].values, f_days),
                'delay15s_entry_save_all': day_block_mean_ci(d15_delta, dr_sorted['trade_date'].values),
            }
    # Also report ES WITH vs FLAT vs AGAINST unthresholded split
    es_splits = {}
    for h in (1, 3, 5):
        col = f'es_with_{h}s'
        m_with = dr[col] > 0
        m_flat = dr[col] == 0
        m_opp = dr[col] < 0
        es_splits[f'{h}s'] = {
            'ES_WITH_entry': {
                'n': int(m_with.sum()),
                'sub_to_brk': day_block_mean_ci(dr.loc[m_with, 'sub_to_brk_usd'].values, dr.loc[m_with, 'trade_date'].values),
                'mod_to_brk': day_block_mean_ci(dr.loc[m_with, 'mod_to_brk_usd'].values, dr.loc[m_with, 'trade_date'].values),
                'broker_dollars': day_block_mean_ci(dr.loc[m_with, 'broker_dollars'].values, dr.loc[m_with, 'trade_date'].values),
            },
            'ES_FLAT': {
                'n': int(m_flat.sum()),
                'sub_to_brk': day_block_mean_ci(dr.loc[m_flat, 'sub_to_brk_usd'].values, dr.loc[m_flat, 'trade_date'].values),
                'mod_to_brk': day_block_mean_ci(dr.loc[m_flat, 'mod_to_brk_usd'].values, dr.loc[m_flat, 'trade_date'].values),
                'broker_dollars': day_block_mean_ci(dr.loc[m_flat, 'broker_dollars'].values, dr.loc[m_flat, 'trade_date'].values),
            },
            'ES_OPPOSITE_entry': {
                'n': int(m_opp.sum()),
                'sub_to_brk': day_block_mean_ci(dr.loc[m_opp, 'sub_to_brk_usd'].values, dr.loc[m_opp, 'trade_date'].values),
                'mod_to_brk': day_block_mean_ci(dr.loc[m_opp, 'mod_to_brk_usd'].values, dr.loc[m_opp, 'trade_date'].values),
                'broker_dollars': day_block_mean_ci(dr.loc[m_opp, 'broker_dollars'].values, dr.loc[m_opp, 'trade_date'].values),
            },
        }
    out['P4_es_lead_lag'] = {'unthresholded_splits': es_splits, 'causal_rolling_rules': p4_out}

    # P5: Selective market-entry routing (resting LIMIT at model_px + 90s/8pt escalation)
    p5_res = {}
    for label, g in [('ALL_MARKET_DIRECT', dr), ('VACUUM_EXP', dr[dr['family'] == 'VACUUM_EXP']),
                     ('AMT_TELL', dr[dr['family'] == 'AMT_TELL']), ('acd_all', dr[dr['source_kind'] == 'acd']),
                     ('POC_ROTATION_JOIN', dr[dr['family'] == 'POC_ROTATION_JOIN']),
                     ('STACK_VOL_BREAK', dr[dr['family'] == 'STACK_VOL_BREAK'])]:
        if len(g) == 0:
            continue
        f_lim = g['rlim_filled'].values.astype(bool)
        g_days = g['trade_date'].values
        net_delta = np.where(f_lim, g['rlim_save_usd'].values, -g['broker_dollars'].values)
        p5_res[label] = {
            'n': int(len(g)),
            'thin': bool(len(g) < 20),
            'mode_counts': g['rlim_mode'].value_counts().to_dict(),
            'fill_rate_thr1': M.round4(float(f_lim.mean())),
            'fill_rate_touch0': M.round4(float(g['rlim_t0_filled'].mean())),
            'entry_saved_on_filled': day_block_mean_ci(g.loc[f_lim, 'rlim_save_usd'].values, g_days[f_lim]),
            'missed_trades_actual_broker_pnl': day_block_mean_ci(g.loc[~f_lim, 'broker_dollars'].values, g_days[~f_lim]),
            'net_total_pnl_delta_per_intent': day_block_mean_ci(net_delta, g_days),
        }
    out['P5_selective_limit_routing'] = p5_res

    # %M escalations summary
    out['escalated_m_context'] = summarize_intervals(esc_dr) if len(esc_dr) else {'n': 0}
    return out


def run_all(out_json=None, out_md=None):
    intents, paired, sidecar, unfilled_updates, fs = M.load_data()
    df = M.enrich_intents(intents, paired, fs)
    upd_df = load_update_timings(df['trade_date'].unique())

    nb = df[df['is_active_cohort'] & (~df['is_blind']) & (df['trade_date'] >= POST_FIX_START)].copy()
    mkt_all = nb[(nb['exec_substate'] == 'MARKET_DIRECT')].copy()
    mkt_shared = nb[(nb['exec_substate'] == 'MARKET_DIRECT') & (nb['is_paired_closed']) & (nb['filled_R'] == True)].copy()
    esc_shared = nb[(nb['exec_substate'] == 'LIMIT_ESCALATED_MARKET') & (nb['is_paired_closed']) & (nb['filled_R'] == True)].copy()

    dr = enrich_with_ticks_and_timings(mkt_shared, upd_df)
    esc_dr = enrich_with_ticks_and_timings(esc_shared, upd_df)

    by_source = {k: summarize_intervals(g) for k, g in dr.groupby('source_kind')}
    by_session = {k: summarize_intervals(g) for k, g in dr.groupby('session')}
    by_family = {k: summarize_intervals(g) for k, g in dr.groupby('family')}
    by_fill_mode_R = {k: summarize_intervals(g) for k, g in dr.groupby('fill_mode_R')}

    # Crossing-cost distribution
    cross_ticks = dr['cross_ticks'].dropna().values
    cross_dist = {
        'n': int(len(cross_ticks)),
        'p10': M.round2(np.quantile(cross_ticks, 0.10)),
        'p25': M.round2(np.quantile(cross_ticks, 0.25)),
        'p50': M.round2(np.quantile(cross_ticks, 0.50)),
        'p75': M.round2(np.quantile(cross_ticks, 0.75)),
        'p90': M.round2(np.quantile(cross_ticks, 0.90)),
        'p95': M.round2(np.quantile(cross_ticks, 0.95)),
        'max': M.round2(np.max(cross_ticks)),
        'frac_gt_2_ticks': M.round4(float(np.mean(cross_ticks > 2.0))),
        'frac_gt_4_ticks': M.round4(float(np.mean(cross_ticks > 4.0))),
        'frac_gt_8_ticks': M.round4(float(np.mean(cross_ticks > 8.0))),
    }

    proposals = evaluate_proposals(dr, esc_dr)

    out = {
        'generated_at': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
        'window': f'{POST_FIX_START}..{M.WINDOW_END}',
        'cohort': {
            'post_oct19_non_blind_active': int(len(nb)),
            'market_direct_total': int(len(mkt_all)),
            'market_direct_shared_closed': int(len(dr)),
            'market_direct_unpaired_or_not_in_fs': int(len(mkt_all) - len(dr)),
            'escalated_m_shared_closed': int(len(esc_dr)),
            'blind_rows_excluded': int((df['is_active_cohort'] & df['is_blind'] & (df['trade_date'] >= POST_FIX_START)).sum()),
        },
        'overall_market_direct': summarize_intervals(dr),
        'crossing_ticks_distribution': cross_dist,
        'by_source_kind': by_source,
        'by_session': by_session,
        'by_family': by_family,
        'by_fill_mode_R': by_fill_mode_R,
        'proposals': proposals,
    }

    out_json = out_json or os.path.join(ROOT, 'reports', 'entry_latency_j128_2026-11-26.json')
    out_md = out_md or os.path.join(ROOT, 'reports', 'entry_latency_j128_2026-11-26.md')
    os.makedirs(os.path.dirname(out_json), exist_ok=True)
    with open(out_json + '.tmp', 'w') as f:
        json.dump(out, f, indent=2)
    os.replace(out_json + '.tmp', out_json)

    md_lines = [
        f"# J128 Entry Latency & Slippage Decomposition ({POST_FIX_START}..{M.WINDOW_END})",
        f"- **Generated:** {out['generated_at']}",
        f"- **Cohort:** `MARKET_DIRECT` shared closed non-blind N={out['cohort']['market_direct_shared_closed']} (total MARKET_DIRECT={out['cohort']['market_direct_total']}, blind excluded={out['cohort']['blind_rows_excluded']}); `%M` N={out['cohort']['escalated_m_shared_closed']}",
        '',
        '## Overall Decomposition ($; negative = cost)',
    ]
    ov = out['overall_market_direct']
    for k, v in ov['drifts'].items():
        md_lines.append(f"- `{k}`: sum=${v['sum']}, mean=${v['mean']}, CI80={v['ci80']}, p={v['p_two_sided']}")
    md_text = '\n'.join(md_lines)
    with open(out_md + '.tmp', 'w') as f:
        f.write(md_text)
    os.replace(out_md + '.tmp', out_md)
    print(json.dumps(out, indent=2)[:2000])
    print(f'\nWrote {out_json} and {out_md}')
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--out-json', default=None)
    ap.add_argument('--out-md', default=None)
    args = ap.parse_args()
    run_all(out_json=args.out_json, out_md=args.out_md)
