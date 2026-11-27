"""Causal simulation engine for J126: Volatility Clock vs Stop (Replace or Widen).

Reuses simulate_fires.simulate_fire_by_model, sigma_time_engine, time_in_trade_engine,
flip_stale_engine, and tournament (hr-022). Zero lookahead (cv-118), next-bar-open clock
exits (cv-030), fixed stops only (no trailing/profit-lock, user rule 2026-10-20), $2/pt, $2 RT.
"""
import math
import os
import sys
from collections import defaultdict

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in (HERE, os.path.join(ROOT, 'scripts', 'msm')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import flip_stale_engine as FSE  # noqa: E402
import sigma_time_engine as STE  # noqa: E402
import time_in_trade_engine as TITE  # noqa: E402
from fills import live_band  # noqa: E402
from simulate_fires import simulate_fire_by_model  # noqa: E402

H1_END = '2026-10-10'
H2_START = '2026-10-13'


def half_of(eff_d):
    return 'H1' if str(eff_d) <= H1_END else ('H2' if str(eff_d) >= H2_START else 'MID')


def compute_new_stop(rec, stop_mult):
    """Compute fixed stop level for multiplier stop_mult (None => no stop)."""
    entry_px = rec['entry_px']
    orig_stop = rec['stop_level']
    side = int(rec['side'])
    if not (math.isfinite(entry_px) and math.isfinite(orig_stop)):
        return orig_stop, float('nan'), False
    risk_pts = float(side) * (float(entry_px) - float(orig_stop))
    valid_risk = math.isfinite(risk_pts) and risk_pts > 0.0
    if stop_mult is None:
        return (-1e9 if side > 0 else 1e9), risk_pts, valid_risk
    if abs(float(stop_mult) - 1.0) < 1e-12:
        return float(orig_stop), risk_pts, valid_risk
    if not valid_risk:
        return float(orig_stop), risk_pts, False
    return float(entry_px) - float(side) * float(stop_mult) * risk_pts, risk_pts, True


def simulate_with_stop(tsess, rec, new_stop, t_close_cap=None):
    """Run real fire_sim path simulator with fixed stop=new_stop and optional t_close_cap."""
    if tsess is None or not rec['filled']:
        return None
    t_close = rec['t_close_orig'] if t_close_cap is None else min(rec['t_close_orig'], float(t_close_cap))
    res = simulate_fire_by_model(
        tsess['sec'],
        tsess['px'],
        tsess['size'],
        rec['t_dec_s'],
        t_close,
        rec['side'],
        rec['entry_lo'],
        rec['entry_hi'],
        float(new_stop),
        rec['t1_level'],
        live_band(rec['delay_s']),
        rec['exit_model'],
        rth=rec['is_rth'],
    )
    if not res['filled']:
        return None
    open_us = tsess['open_us']
    t_ex_s = float(res['t_exit'])
    et_ex_ns = FSE.sec_to_et_ns(open_us, t_ex_s)
    return {
        'y': float(res['dollars']),
        'et_exit_ns': int(et_ex_ns),
        't_exit_s': t_ex_s,
        'outcome': str(res['outcome']),
        'mae_pts': float(res.get('mae_pts', 0.0) or 0.0),
    }


def find_arm_clock_events(
    rec,
    et_exit_limit_ns,
    d_pts,
    bar_idx,
    k_val,
    clock_mode,
    mfe_lt=0.10,
    r_open_le=-0.50,
):
    """Find causal sigma>=k crossing (for placebo) and arm trigger crossing (before et_exit_limit_ns).

    clock_mode:
      - 'NONE': no clock exit
      - 'MFE_LT': sigma_elapsed >= k_val AND r_mfe < mfe_lt (using designed risk_pts)
      - 'OPEN_LE': sigma_elapsed >= k_val AND r_open <= r_open_le (checked bar-by-bar)
    Returns dict with 'k_state' (first sigma>=k bar) and 'trig_state' (first bar meeting full condition).
    """
    out = {'k_state': None, 'trig_state': None}
    if clock_mode == 'NONE' or not rec['filled']:
        return out
    if d_pts is None or not math.isfinite(d_pts) or d_pts <= 0.0:
        return out
    entry_px = rec['entry_px']
    if not (math.isfinite(entry_px) and math.isfinite(rec['stop_level'])):
        return out
    side = int(rec['side'])
    dir_sign = float(rec['dir_sign'])
    risk_pts = dir_sign * (entry_px - rec['stop_level'])
    if not (math.isfinite(risk_pts) and risk_pts > 0.0):
        return out

    ts_arr = bar_idx['ts_ns']
    cum_abs = bar_idx['cum_abs_move']
    hi_arr = bar_idx['high']
    lo_arr = bar_idx['low']
    cl_arr = bar_idx['close']
    if len(ts_arr) == 0:
        return out

    i0 = int(np.searchsorted(ts_arr, rec['et_entry_ns'], side='left'))
    i_end = int(np.searchsorted(ts_arr, int(et_exit_limit_ns) - FSE.NS_PER_MIN, side='left'))
    if i_end <= i0:
        return out

    base_cum = cum_abs[i0]
    s_slice = cum_abs[i0 + 1:i_end + 1] - base_cum
    sigma_slice = s_slice / float(d_pts)

    pos_k = int(np.searchsorted(sigma_slice, float(k_val), side='left'))
    if pos_k >= len(sigma_slice):
        return out

    if side > 0:
        run_ext = np.maximum.accumulate(hi_arr[i0:i_end])
        mfe_slice = np.maximum(0.0, run_ext - entry_px)
    else:
        run_ext = np.minimum.accumulate(lo_arr[i0:i_end])
        mfe_slice = np.maximum(0.0, entry_px - run_ext)

    def _state_at(pos_rel):
        p = i0 + pos_rel
        t_trig = int(ts_arr[p]) + FSE.NS_PER_MIN
        ex_bar_ns = FSE.next_bar_open_ns(t_trig)
        mfe_pts = float(mfe_slice[pos_rel])
        r_mfe = mfe_pts / risk_pts
        px_p = float(cl_arr[p])
        open_pts = dir_sign * (px_p - entry_px) if math.isfinite(px_p) else float('nan')
        r_open = (open_pts / risk_pts) if math.isfinite(open_pts) else float('nan')
        return {
            't_ns': t_trig,
            'ex_bar_ns': int(ex_bar_ns),
            'sigma_elapsed': float(sigma_slice[pos_rel]),
            'r_mfe': r_mfe,
            'r_open': r_open,
            'elapsed_min': max(0.0, (t_trig - rec['et_entry_ns']) / float(FSE.NS_PER_MIN)),
        }

    k_st = _state_at(pos_k)
    if k_st['t_ns'] < int(et_exit_limit_ns) and k_st['ex_bar_ns'] < int(et_exit_limit_ns):
        out['k_state'] = k_st

    if clock_mode == 'MFE_LT':
        # Both sigma_elapsed and r_mfe are monotone non-decreasing, so first bar >= k is exact
        if out['k_state'] is not None and out['k_state']['r_mfe'] < float(mfe_lt):
            out['trig_state'] = out['k_state']
        return out

    if clock_mode == 'OPEN_LE':
        # r_open is non-monotonic: walk bars from pos_k onward until first r_open <= r_open_le
        for pos_rel in range(pos_k, len(sigma_slice)):
            p = i0 + pos_rel
            t_trig = int(ts_arr[p]) + FSE.NS_PER_MIN
            ex_bar_ns = FSE.next_bar_open_ns(t_trig)
            if t_trig >= int(et_exit_limit_ns) or ex_bar_ns >= int(et_exit_limit_ns):
                break
            px_p = float(cl_arr[p])
            if not math.isfinite(px_p):
                continue
            r_open = (dir_sign * (px_p - entry_px)) / risk_pts
            if r_open <= float(r_open_le):
                out['trig_state'] = _state_at(pos_rel)
                break
        return out

    raise ValueError(f'Unknown clock_mode: {clock_mode}')


def build_arm_records_and_clock_maps(
    records,
    arm_spec,
    b_denom_map,
    bar_idx,
    tick_cache,
    blind_mask,
    preclock_cache=None,
):
    """Build modified records + clock_exit_map + k_landmark_map for an arm spec.

    For stop_mult == 1.0 (A0/A1), preserves exact orig_* fields from fire_sim_outcomes.parquet
    for 0-mismatch J115 parity, and calls TITE.resim_exit_with_mae on clock exits.
    For other stop_mult values, re-simulates each non-TELL filled fire under new_stop using
    simulate_fire_by_model, then evaluates the clock causally up to the new pre-clock exit.
    """
    stop_mult = arm_spec['stop_mult']
    clock_mode = arm_spec['clock_mode']
    k_val = arm_spec.get('k', 2.0)
    mfe_lt = arm_spec.get('mfe_lt', 0.10)
    r_open_le = arm_spec.get('r_open_le', -0.50)

    is_orig_stop = (stop_mult is not None) and (abs(float(stop_mult) - 1.0) < 1e-12)
    stop_key = 'ORIG' if is_orig_stop else ('NONE' if stop_mult is None else f'{float(stop_mult):.2f}')

    if preclock_cache is None:
        preclock_cache = {}

    arm_records = [dict(r) for r in records]
    clock_exit_map = {}
    clock_state_map = {}
    k_landmark_map = {}
    k_state_map = {}
    stop_changed_mask = np.zeros(len(records), dtype=bool)
    mae_cache = {}

    # Group indices by session_date for single-pass tick loading when stop changes
    by_sess = defaultdict(list)
    for idx, rec in enumerate(records):
        if blind_mask[idx] or rec['is_demoted'] or rec['is_exempt_tell'] or not rec['filled']:
            continue
        by_sess[rec['session_date']].append(idx)

    for sess_d in sorted(by_sess.keys()):
        tsess = None if is_orig_stop else tick_cache.get_session(sess_d)
        for idx in by_sess[sess_d]:
            rec = records[idx]
            new_stop, _, _ = compute_new_stop(rec, stop_mult)
            if is_orig_stop:
                pre = {
                    'y': rec['orig_y'],
                    'et_exit_ns': rec['et_exit_ns'],
                    't_exit_s': rec['t_exit_s'],
                    'outcome': rec['orig_outcome'],
                    'mae_pts': rec.get('orig_mae_pts', 0.0),
                }
            else:
                ck = (stop_key, idx)
                if ck not in preclock_cache:
                    pre_sim = simulate_with_stop(tsess, rec, new_stop)
                    if pre_sim is None:
                        pre_sim = {
                            'y': rec['orig_y'],
                            'et_exit_ns': rec['et_exit_ns'],
                            't_exit_s': rec['t_exit_s'],
                            'outcome': rec['orig_outcome'],
                            'mae_pts': rec.get('orig_mae_pts', 0.0),
                        }
                    preclock_cache[ck] = pre_sim
                pre = preclock_cache[ck]

            # Update arm record to reflect the pre-clock stop regime
            arec = arm_records[idx]
            arec['orig_y'] = pre['y']
            arec['et_exit_ns'] = pre['et_exit_ns']
            arec['orig_book_exit_ns'] = pre['et_exit_ns']
            arec['t_exit_s'] = pre['t_exit_s']
            arec['orig_outcome'] = pre['outcome']
            arec['orig_mae_pts'] = pre['mae_pts']
            arec['active_stop_level'] = new_stop
            if abs(pre['y'] - rec['orig_y']) > 1e-6 or pre['et_exit_ns'] != rec['et_exit_ns']:
                stop_changed_mask[idx] = True

            if clock_mode == 'NONE':
                continue

            d_rec = b_denom_map.get((rec['unit_dir'], rec['eff_d']))
            d_pts = d_rec['d_pts'] if d_rec else None
            ev = find_arm_clock_events(
                arec, pre['et_exit_ns'], d_pts, bar_idx, k_val, clock_mode,
                mfe_lt=mfe_lt, r_open_le=r_open_le,
            )

            # Resolve clock exit & landmark exit on the active stop regime
            def _resim_at(ex_bar_ns):
                if is_orig_stop:
                    ny, net, nbk, _, nmae, mod = TITE.resim_exit_with_mae(tick_cache, mae_cache, arec, ex_bar_ns)
                    return (ny, net, nbk, nmae, mod)
                open_us = tsess['open_us'] if tsess is not None else FSE.store.session_open_utc_us(sess_d)
                ex_s = FSE.ts_ns_to_session_sec(ex_bar_ns, open_us)
                if ex_s >= pre['t_exit_s'] or ex_s >= rec['t_close_orig']:
                    return None
                sim_c = simulate_with_stop(tsess, rec, new_stop, t_close_cap=ex_s)
                if sim_c is None:
                    return None
                return (sim_c['y'], sim_c['et_exit_ns'], sim_c['et_exit_ns'], sim_c['mae_pts'], True)

            if ev['k_state'] is not None:
                res_k = _resim_at(ev['k_state']['ex_bar_ns'])
                if res_k is not None and res_k[4]:
                    k_landmark_map[idx] = res_k
                    k_state_map[idx] = ev['k_state']

            if ev['trig_state'] is not None:
                if ev['k_state'] is not None and ev['trig_state']['ex_bar_ns'] == ev['k_state']['ex_bar_ns'] and idx in k_landmark_map:
                    clock_exit_map[idx] = k_landmark_map[idx]
                    clock_state_map[idx] = ev['trig_state']
                else:
                    res_t = _resim_at(ev['trig_state']['ex_bar_ns'])
                    if res_t is not None and res_t[4]:
                        clock_exit_map[idx] = res_t
                        clock_state_map[idx] = ev['trig_state']

    return {
        'arm_records': arm_records,
        'clock_exit_map': clock_exit_map,
        'clock_state_map': clock_state_map,
        'k_landmark_map': k_landmark_map,
        'k_state_map': k_state_map,
        'stop_changed_mask': stop_changed_mask,
    }


def apply_arm_to_fixed_b0(b0_taken, arm_records, clock_exit_map):
    """Score arm on the EXACT same A0 b0_taken trade set (zero cascade confound)."""
    n = len(arm_records)
    taken = np.asarray(b0_taken, dtype=bool).copy()
    eff_pnl = np.zeros(n, dtype=float)
    eff_exit_et = np.zeros(n, dtype=np.int64)
    eff_mae_pts = np.zeros(n, dtype=float)
    eff_outcome = np.full(n, 'UNTAKEN', dtype=object)
    clock_exited = np.zeros(n, dtype=bool)
    clock_events = []

    for i in range(n):
        arec = arm_records[i]
        eff_exit_et[i] = arec['et_exit_ns']
        eff_mae_pts[i] = arec.get('orig_mae_pts', 0.0)
        if not taken[i]:
            continue
        eff_outcome[i] = arec['orig_outcome']
        if arec['is_exempt_tell']:
            eff_pnl[i] = arec['orig_y']
            continue
        y_i = arec['orig_y']
        if clock_exit_map and i in clock_exit_map:
            ny, net, _, nmae, mod = clock_exit_map[i]
            if mod:
                y_i = float(ny)
                eff_exit_et[i] = int(net)
                eff_mae_pts[i] = float(nmae)
                eff_outcome[i] = 'CLOCK_EXIT'
                clock_exited[i] = True
                clock_events.append({
                    'idx': i,
                    'eff_d': arec['eff_d'],
                    'sess': arec['sess'],
                    'preclock_y': arec['orig_y'],
                    'new_y': y_i,
                    'hold_saved_min': max(0.0, (arec['et_exit_ns'] - net) / float(FSE.NS_PER_MIN)),
                })
        eff_pnl[i] = y_i

    return {
        'taken': taken,
        'eff_pnl': eff_pnl,
        'eff_exit_et': eff_exit_et,
        'eff_mae_pts': eff_mae_pts,
        'eff_outcome': eff_outcome,
        'clock_exited': clock_exited,
        'events': clock_events,
    }


def simulate_arm_cascade_b0(records, arm_records, day_mask_b0, day_reasons_b0, blind_mask, orig_sig_cls, clock_exit_map):
    """Run TITE.simulate_book_landmark with causally adjusted sig_cls for the arm's stop regime."""
    arm_sig_cls = list(orig_sig_cls)
    for idx, arec in enumerate(arm_records):
        orig_rec = records[idx]
        if arec['is_exempt_tell'] or arec['is_demoted'] or blind_mask[idx]:
            continue
        if abs(arec['orig_y'] - orig_rec['orig_y']) > 1e-6:
            arm_sig_cls[idx] = FSE._effective_sig_class(orig_sig_cls[idx], orig_rec['orig_y'], arec['orig_y'], True)
    return TITE.simulate_book_landmark(
        arm_records, day_mask_b0, day_reasons_b0, blind_mask, arm_sig_cls, early_exit_map=clock_exit_map,
    )
