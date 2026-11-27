#!/usr/bin/env python3
"""J131: Re-estimate J128 Lead 1 (Marketable-LIMIT Collar) $ Value & Fill Rate with Real ~1 s Price Source Lag.

Reads the exact non-blind MARKET_DIRECT cohort (N=281, 2026-10-19..2026-11-26) from entry_latency_j128.py
and evaluates the real :8906/health (.scid tailer, POLL_S = 1.0 s) behaviour at submit:
  1. Lagged reference price: last NQ trade at or before (t_sub - lag_s), rather than t_sub (0 s).
  2. Freshness fallback (matching computeMarketEntryCollar in orderSweep.js):
       - lastTick < fired_at (or < eff_fired_at? Note: orderSweep checks raw active_setups.fired_at) -> MARKET fallback ($0 delta)
       - t_sub - lastTick > 5.0 s -> MARKET fallback ($0 delta)
  3. Broker execution from t_sub onward:
       - If filled within 90 s (through_ticks=1 or 0):
           (a) J128 apples-to-apples (simulate_marketable_limit fill_px)
           (b) Conservative cap-only bound: keep actual brk_px whenever brk_px was inside collar,
               cap at limit_px only when brk_px slipped past limit_px (no spread-crossing optimism).
       - If NOT filled within 90 s:
           apply 90 s / 8 pt chase guard escalation (escalate to MARKET at t_sub+91s if chase <= 8 pt,
           else rest until t_end; missed fill counts -broker_dollars).

Strict compliance:
  - Read-only DB SELECTs (gemini_readonly). Zero production code edits, zero DB writes.
  - Sealed window (2025-05-17..2026-06-14) and >= 2026-11-27 strictly excluded & asserted.
  - Blind forward streams masked.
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
import missed_fill_gap as M  # noqa: E402
import entry_latency_j128 as J  # noqa: E402

MAIN_DATA_ROOT = '/home/mmoniz/trading-journal'
store.TICKS = os.path.join(MAIN_DATA_ROOT, 'scratch', 'msm', 'ticks')
M.DATA_ROOT = MAIN_DATA_ROOT

TICK = J.TICK
DOLLARS_PER_POINT = J.DOLLARS_PER_POINT


def last_tick_at_or_before(sec, px, t_cutoff):
    """Return (tick_sec, tick_px) for the last trade at or before t_cutoff, or (nan, nan)."""
    if len(sec) == 0 or not np.isfinite(t_cutoff):
        return np.nan, np.nan
    idx = int(np.searchsorted(sec, t_cutoff, side='right')) - 1
    if idx < 0:
        return np.nan, np.nan
    return float(sec[idx]), float(px[idx])


def round_to_tick(val):
    return float(np.round(val / TICK) * TICK)


def simulate_collar_trade(
    n_sec, n_px, t_fire, t_sub, t_end, sg, brk_px, broker_dollars,
    k_ticks=8, lag_s=1.0, max_age_s=5.0, window_s=90.0, max_chase_pts=8.0,
    through_ticks=1, cross_pts_fallback=0.5,
):
    """Simulate one collared market entry with real price-source lag and 5s/fired_at freshness fallback."""
    t_tick, p_ref = last_tick_at_or_before(n_sec, n_px, t_sub - lag_s)
    # Freshness check matching computeMarketEntryCollar:
    #   1) no tick or tick older than fired_at
    #   2) wall-clock tick age at submit > 5.0 s
    if not np.isfinite(t_tick) or not np.isfinite(p_ref):
        return {'mode': 'FALLBACK_NO_TICK', 'filled': True, 'fill_px': brk_px, 'cap_px': brk_px, 'fallback': True}
    if t_tick < t_fire - 1e-9:
        return {'mode': 'FALLBACK_PRE_FIRE', 'filled': True, 'fill_px': brk_px, 'cap_px': brk_px, 'fallback': True}
    if (t_sub - t_tick) > max_age_s + 1e-9:
        return {'mode': 'FALLBACK_STALE_5S', 'filled': True, 'fill_px': brk_px, 'cap_px': brk_px, 'fallback': True}

    limit_px = round_to_tick(p_ref + sg * k_ticks * TICK)
    res = J.simulate_marketable_limit(n_sec, n_px, t_sub, sg, limit_px, window_s=window_s, through_ticks=through_ticks)
    if res['filled']:
        # Apples-to-apples J128 fill price
        j128_px = float(res['fill_px'])
        # Conservative cap-only price: if actual brk_px was already at or better than limit_px, keep brk_px;
        # if brk_px was worse than limit_px, fill is capped at j128_px (or limit_px).
        brk_inside = (brk_px <= limit_px + 1e-9) if sg > 0 else (brk_px >= limit_px - 1e-9)
        cap_px = brk_px if brk_inside else j128_px
        return {'mode': 'COLLAR_FILLED', 'filled': True, 'fill_px': j128_px, 'cap_px': float(cap_px), 'fallback': False, 'limit_px': limit_px}

    # Rare non-fill past 90s: apply orderSweep.js chase guard against limit_px
    p_90 = J.last_tick_px(n_sec, n_px, t_sub + window_s)
    chase = sg * (p_90 - limit_px)
    if np.isfinite(chase) and chase <= max_chase_pts and (t_sub + window_s + 1.0) < t_end:
        p_mkt = J.last_tick_px(n_sec, n_px, t_sub + window_s + 1.0)
        esc_px = float(p_mkt + sg * max(0.25, cross_pts_fallback))
        return {'mode': 'ESCALATED_90S_M', 'filled': True, 'fill_px': esc_px, 'cap_px': esc_px, 'fallback': False, 'limit_px': limit_px}

    # Beyond 8 pt chase guard: left resting until t_end
    res_late = J.simulate_marketable_limit(n_sec, n_px, t_sub + window_s, sg, limit_px, window_s=max(0.0, t_end - (t_sub + window_s)), through_ticks=through_ticks)
    if res_late['filled']:
        return {'mode': 'LATE_REST_FILLED', 'filled': True, 'fill_px': float(res_late['fill_px']), 'cap_px': float(res_late['fill_px']), 'fallback': False, 'limit_px': limit_px}

    return {'mode': 'UNFILLED_MISSED', 'filled': False, 'fill_px': np.nan, 'cap_px': np.nan, 'fallback': False, 'limit_px': limit_px}


def run_reestimate(out_json=None):
    intents, paired, sidecar, unfilled_updates, fs = M.load_data()
    df = M.enrich_intents(intents, paired, fs)
    nb = df[df['is_active_cohort'] & (~df['is_blind']) & (df['trade_date'] >= J.POST_FIX_START)].copy()
    mkt_shared = nb[(nb['exec_substate'] == 'MARKET_DIRECT') & (nb['is_paired_closed']) & (nb['filled_R'] == True)].copy()
    upd_df = J.load_update_timings(df['trade_date'].unique())
    merged = mkt_shared.merge(upd_df[['setup_id', 'resolved_at']], left_on='id', right_on='setup_id', how='left')

    nq_cache = {}
    records = []
    for r in merged.itertuples():
        sd = M.session_date_from_fired_at(r.fired_at)
        M.assert_window_clean([r.trade_date], 'j131_reestimate')
        if sd not in nq_cache:
            nq_cache[sd] = store.load_session(sd, 'NQ')
        nq = nq_cache[sd]
        open_us = store.session_open_utc_us(sd)
        t_fire = J.parse_ts_sec(r.fired_at, open_us)
        t_sub = J.parse_ts_sec(r.submitted_at, open_us)
        t_res = J.parse_ts_sec(r.resolved_at, open_us)
        t_exp = J.parse_ts_sec(r.expires_at, open_us)
        t_end = min([x for x in (t_res, t_exp, t_sub + 600.0) if np.isfinite(x)])
        sg = 1.0 if r.paired_side == 'BUY' else -1.0
        brk_px = float(r.paired_entry_px)
        p_sub = J.last_tick_px(nq['sec'].values, nq['price'].values, t_sub)
        cross_pts = sg * (brk_px - p_sub) if np.isfinite(p_sub) else 0.5
        records.append({
            'id': int(r.id), 'trade_date': str(r.trade_date), 'family': str(r.family),
            'n_sec': nq['sec'].values, 'n_px': nq['price'].values,
            't_fire': t_fire, 't_sub': t_sub, 't_end': t_end, 'sg': sg,
            'brk_px': brk_px, 'broker_dollars': float(r.broker_dollars),
            'cross_pts': float(cross_pts) if np.isfinite(cross_pts) else 0.5,
        })

    results = {}
    days = np.array([rec['trade_date'] for rec in records])
    for k in (8, 4):
        for lag_s in (0.0, 0.5, 1.0, 1.5, 2.0):
            for thr in (1, 0):
                key = f'k{k}_lag{lag_s:.1f}s_thr{thr}'
                modes = []
                filled = []
                fallbacks = []
                j128_deltas = []
                cap_deltas = []
                for rec in records:
                    sim = simulate_collar_trade(
                        rec['n_sec'], rec['n_px'], rec['t_fire'], rec['t_sub'], rec['t_end'],
                        rec['sg'], rec['brk_px'], rec['broker_dollars'],
                        k_ticks=k, lag_s=lag_s, through_ticks=thr, cross_pts_fallback=rec['cross_pts'],
                    )
                    modes.append(sim['mode'])
                    filled.append(sim['filled'])
                    fallbacks.append(sim['fallback'])
                    if sim['filled']:
                        j128_deltas.append(rec['sg'] * (rec['brk_px'] - sim['fill_px']) * DOLLARS_PER_POINT)
                        cap_deltas.append(rec['sg'] * (rec['brk_px'] - sim['cap_px']) * DOLLARS_PER_POINT)
                    else:
                        j128_deltas.append(-rec['broker_dollars'])
                        cap_deltas.append(-rec['broker_dollars'])

                mode_counts = pd.Series(modes).value_counts().to_dict()
                n_collar_filled = mode_counts.get('COLLAR_FILLED', 0) + mode_counts.get('LATE_REST_FILLED', 0)
                n_esc = mode_counts.get('ESCALATED_90S_M', 0)
                n_fallback = int(sum(fallbacks))
                n_missed = mode_counts.get('UNFILLED_MISSED', 0)
                results[key] = {
                    'k_ticks': k,
                    'lag_s': lag_s,
                    'through_ticks': thr,
                    'n_total': len(records),
                    'n_collar_filled': int(n_collar_filled),
                    'n_escalated_90s': int(n_esc),
                    'n_fallback_market': int(n_fallback),
                    'n_missed': int(n_missed),
                    'fill_rate_total': M.round4(float(np.mean(filled))),
                    'collar_fill_rate_excl_fallback': M.round4(float(n_collar_filled / max(1, len(records) - n_fallback))),
                    'mode_counts': {str(mk): int(mv) for mk, mv in mode_counts.items()},
                    'j128_method_net_delta_usd': J.day_block_mean_ci(np.array(j128_deltas), days),
                    'cap_only_conservative_delta_usd': J.day_block_mean_ci(np.array(cap_deltas), days),
                }

    out = {
        'generated_at': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
        'cohort_n': len(records),
        'window': f'{J.POST_FIX_START}..{M.WINDOW_END}',
        'results': results,
    }
    if out_json:
        os.makedirs(os.path.dirname(out_json), exist_ok=True)
        with open(out_json + '.tmp', 'w') as f:
            json.dump(out, f, indent=2)
        os.replace(out_json + '.tmp', out_json)
    print(json.dumps(out, indent=2))
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--out-json', default=None)
    args = ap.parse_args()
    run_reestimate(out_json=args.out_json)
