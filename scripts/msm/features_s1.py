"""MSM Head 2 Stage 1: guarded 1-second RTH book feature builder (OUTCOME-BLIND).

Reads no outcome, no forward price change, and no labels.
Second s (sec_utc) covers the half-open interval [s, s+1) in UTC seconds
(09:30:00-15:59:59 ET, 23,400 rows) and is usable from s+1 on.

Two public functions:
  ofi_reference(bbo):
    Exact vectorized re-implementation of build_bbo_and_ofi()'s per-second OFI
    (guards OFF; only seconds with a BBO change appear; snapshot handling as
    in scratch/msm/head2/stage0/reconstruct_stage0.py).
  features_1s(bbo, trades, date):
    Guarded 1-second features on the dense 23,400-second RTH grid for `date`.

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/msm/features_s1.py --list
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/msm/features_s1.py --date 2026-06-15
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/msm/features_s1.py --summary
"""
import argparse
import datetime
import glob
import json
import os
import sys
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
ET = ZoneInfo('America/New_York')
TICK_SIZE = 0.25
N_RTH_SECS = 23400
STALL_GAP_US = 5_000_000
STALL_MASK_POST_US = 60_000_000
TRADE_JITTER_MARGIN_US = 1_000

BBO_DIR = os.path.join(ROOT, 'scratch', 'msm', 'head2', 'stage1', 'bbo')
TICKS_DIR = os.path.join(ROOT, 'scratch', 'msm', 'ticks', 'NQ')
FEAT_DIR = os.path.join(ROOT, 'scratch', 'msm', 'head2', 'stage1', 'feat1s')


def _col(obj, name, dtype=None):
    """Extract a 1D numpy array for `name` from a dict, DataFrame, or Arrow Table."""
    if isinstance(obj, pa.Table):
        arr = obj[name].to_numpy(zero_copy_only=False)
    elif isinstance(obj, pd.DataFrame):
        arr = obj[name].to_numpy()
    else:
        arr = np.asarray(obj[name])
    if dtype is not None and arr.dtype != dtype:
        arr = arr.astype(dtype, copy=False)
    return arr


def rth_bounds_utc_s(date_str):
    """Return (rth_start_s, rth_end_s) in UTC epoch seconds for ET trade date `date_str`."""
    y, m, d = map(int, date_str.split('-'))
    start_dt = datetime.datetime(y, m, d, 9, 30, 0, tzinfo=ET)
    start_s = int(start_dt.timestamp())
    return start_s, start_s + N_RTH_SECS


def ofi_reference(bbo):
    """Exact vectorized re-implementation of build_bbo_and_ofi()'s per-second OFI.

    Guards are OFF (no backwards-timestamp clamp, no locked/crossed filter, no
    stall reset). Only seconds with at least one BBO change appear, grouped by
    consecutive runs of `ts_us // 1_000_000` to match the streaming loop.
    """
    ts_us = _col(bbo, 'ts_us', np.int64)
    bb = _col(bbo, 'bid_px', np.float64)
    bq = _col(bbo, 'bid_qty', np.int64)
    ba = _col(bbo, 'ask_px', np.float64)
    aq = _col(bbo, 'ask_qty', np.int64)
    snap = _col(bbo, 'in_snapshot', bool)

    n = len(ts_us)
    if n == 0:
        return {
            'sec_utc': np.empty(0, dtype=np.int64),
            'ofi': np.empty(0, dtype=np.int64),
            'n_bbo_changes': np.empty(0, dtype=np.int64),
            'mean_bid_qty': np.empty(0, dtype=np.float64),
            'mean_ask_qty': np.empty(0, dtype=np.float64),
            'snapshot_flag': np.empty(0, dtype=bool),
        }

    sec = ts_us // 1_000_000
    run_starts = np.empty(n, dtype=bool)
    run_starts[0] = True
    run_starts[1:] = sec[1:] != sec[:-1]
    starts_idx = np.flatnonzero(run_starts)
    out_sec = sec[starts_idx]
    group_id = np.cumsum(run_starts, dtype=np.int32) - 1
    n_groups = len(starts_idx)
    del sec, run_starts, starts_idx

    valid_bbo = (~np.isnan(bb)) & (~np.isnan(ba)) & (bq > 0) & (aq > 0)

    # CKS e_n for i >= 1 when not in_snapshot[i] and valid_bbo[i] and valid_bbo[i-1]
    can_ofi = np.zeros(n, dtype=bool)
    can_ofi[1:] = (~snap[1:]) & valid_bbo[1:] & valid_bbo[:-1]
    idx = np.flatnonzero(can_ofi)
    del can_ofi

    if len(idx) > 0:
        out_ofi = np.zeros(n_groups, dtype=np.int64)
        out_n = np.zeros(n_groups, dtype=np.int64)
        sum_bq = np.zeros(n_groups, dtype=np.float64)
        sum_aq = np.zeros(n_groups, dtype=np.float64)
        chunk = 2_000_000
        for s0 in range(0, len(idx), chunk):
            c_idx = idx[s0:s0 + chunk]
            e_n_vals = np.where(bb[c_idx] >= bb[c_idx - 1], bq[c_idx], 0)
            e_n_vals -= np.where(bb[c_idx] <= bb[c_idx - 1], bq[c_idx - 1], 0)
            e_n_vals -= np.where(ba[c_idx] <= ba[c_idx - 1], aq[c_idx], 0)
            e_n_vals += np.where(ba[c_idx] >= ba[c_idx - 1], aq[c_idx - 1], 0)
            g_idx = group_id[c_idx]
            out_ofi += np.rint(np.bincount(g_idx, weights=e_n_vals.astype(np.float64), minlength=n_groups)).astype(np.int64)
            out_n += np.bincount(g_idx, minlength=n_groups).astype(np.int64)
            sum_bq += np.bincount(g_idx, weights=bq[c_idx].astype(np.float64), minlength=n_groups)
            sum_aq += np.bincount(g_idx, weights=aq[c_idx].astype(np.float64), minlength=n_groups)
            del c_idx, e_n_vals, g_idx
    else:
        out_ofi = np.zeros(n_groups, dtype=np.int64)
        out_n = np.zeros(n_groups, dtype=np.int64)
        sum_bq = np.zeros(n_groups, dtype=np.float64)
        sum_aq = np.zeros(n_groups, dtype=np.float64)
    del idx

    snap_idx = np.flatnonzero(snap)
    out_snap_flag = np.bincount(group_id[snap_idx], minlength=n_groups) > 0 if len(snap_idx) > 0 else np.zeros(n_groups, dtype=bool)
    snap_v_idx = snap_idx[valid_bbo[snap_idx]] if len(snap_idx) > 0 else np.empty(0, dtype=np.int64)
    if len(snap_v_idx) > 0:
        gs = group_id[snap_v_idx]
        out_snap_n = np.bincount(gs, minlength=n_groups)
        sum_snap_bq = np.bincount(gs, weights=bq[snap_v_idx].astype(np.float64), minlength=n_groups)
        sum_snap_aq = np.bincount(gs, weights=aq[snap_v_idx].astype(np.float64), minlength=n_groups)
    else:
        out_snap_n = np.zeros(n_groups, dtype=np.int64)
        sum_snap_bq = np.zeros(n_groups, dtype=np.float64)
        sum_snap_aq = np.zeros(n_groups, dtype=np.float64)
    del snap_idx, snap_v_idx, valid_bbo, group_id

    out_mbq = np.full(n_groups, np.nan, dtype=np.float64)
    out_maq = np.full(n_groups, np.nan, dtype=np.float64)

    m_norm = out_n > 0
    out_mbq[m_norm] = sum_bq[m_norm] / out_n[m_norm]
    out_maq[m_norm] = sum_aq[m_norm] / out_n[m_norm]

    m_snap = (~m_norm) & (out_snap_n > 0)
    out_mbq[m_snap] = sum_snap_bq[m_snap] / out_snap_n[m_snap]
    out_maq[m_snap] = sum_snap_aq[m_snap] / out_snap_n[m_snap]

    return {
        'sec_utc': out_sec,
        'ofi': out_ofi,
        'n_bbo_changes': out_n,
        'mean_bid_qty': out_mbq,
        'mean_ask_qty': out_maq,
        'snapshot_flag': out_snap_flag,
    }


def _time_weighted_means(t0, t1, values, rth_start_us, n_secs=N_RTH_SECS):
    """Exact time-weighted means over [rth_start_us + s*1e6, rth_start_us + (s+1)*1e6).

    Inputs `t0`, `t1` are clipped to [rth_start_us, rth_start_us + n_secs*1e6)
    with `t1 > t0` (valid intervals only). `values` is a dict {col: 1D float64 array}.
    Returns (valid_time_us, {col: 1D float64 array of means, NaN if valid_time_us==0}).
    """
    valid_time = np.zeros(n_secs, dtype=np.float64)
    sums = {k: np.zeros(n_secs, dtype=np.float64) for k in values}

    if len(t0) == 0:
        means = {k: np.full(n_secs, np.nan, dtype=np.float64) for k in values}
        return valid_time, means

    sec_a = (t0 - rth_start_us) // 1_000_000
    sec_b = (t1 - 1 - rth_start_us) // 1_000_000

    same = sec_a == sec_b
    if np.any(same):
        dt_s = (t1[same] - t0[same]).astype(np.float64)
        sa = sec_a[same]
        np.add.at(valid_time, sa, dt_s)
        for k, v in values.items():
            np.add.at(sums[k], sa, dt_s * v[same])

    diff_m = ~same
    if np.any(diff_m):
        sa = sec_a[diff_m]
        sb = sec_b[diff_m]
        a_d = t0[diff_m]
        b_d = t1[diff_m]

        dt_head = (rth_start_us + (sa + 1) * 1_000_000 - a_d).astype(np.float64)
        dt_tail = (b_d - (rth_start_us + sb * 1_000_000)).astype(np.float64)

        np.add.at(valid_time, sa, dt_head)
        np.add.at(valid_time, sb, dt_tail)
        for k, v in values.items():
            vd = v[diff_m]
            np.add.at(sums[k], sa, dt_head * vd)
            np.add.at(sums[k], sb, dt_tail * vd)

        # Full intermediate seconds: sec_a + 1 <= s < sec_b
        span = sb > (sa + 1)
        if np.any(span):
            lo = sa[span] + 1
            hi = sb[span]
            d_time = np.zeros(n_secs + 1, dtype=np.float64)
            np.add.at(d_time, lo, 1_000_000.0)
            np.add.at(d_time, hi, -1_000_000.0)
            valid_time += np.cumsum(d_time[:-1])
            for k, v in values.items():
                vs = v[diff_m][span] * 1_000_000.0
                d_val = np.zeros(n_secs + 1, dtype=np.float64)
                np.add.at(d_val, lo, vs)
                np.add.at(d_val, hi, -vs)
                sums[k] += np.cumsum(d_val[:-1])

    means = {}
    nonzero = valid_time > 0
    for k, s_arr in sums.items():
        m = np.full(n_secs, np.nan, dtype=np.float64)
        m[nonzero] = s_arr[nonzero] / valid_time[nonzero]
        means[k] = m
    return valid_time, means


def compute_features_and_stats(bbo, trades, date_str):
    """Compute guarded 1-second RTH features and per-date QA / gap statistics.

    Second s (sec_utc) covers [s, s+1) and is usable from s+1 on.
    Returns (DataFrame of 23,400 rows, stats_dict).
    """
    rth_start_s, rth_end_s = rth_bounds_utc_s(date_str)
    rth_start_us = rth_start_s * 1_000_000
    rth_end_us = rth_end_s * 1_000_000
    sec_grid = rth_start_s + np.arange(N_RTH_SECS, dtype=np.int64)
    sec_end_us = (sec_grid + 1) * 1_000_000

    ts_raw = _col(bbo, 'ts_us', np.int64)
    bb = _col(bbo, 'bid_px', np.float64)
    bq = _col(bbo, 'bid_qty', np.int64)
    ba = _col(bbo, 'ask_px', np.float64)
    aq = _col(bbo, 'ask_qty', np.int64)
    snap = _col(bbo, 'in_snapshot', bool)

    n = len(ts_raw)
    if n > 0:
        ts = np.maximum.accumulate(ts_raw)
        n_backwards_total = int(np.sum(ts > ts_raw))
    else:
        ts = ts_raw
        n_backwards_total = 0

    valid = (
        np.isfinite(bb)
        & np.isfinite(ba)
        & (bq > 0)
        & (aq > 0)
        & (bb < ba)
    )
    invalid = ~valid

    # Inter-change gaps and CKS e_n
    ofi_1s = np.zeros(N_RTH_SECS, dtype=np.int64)
    stall_flag = np.zeros(N_RTH_SECS, dtype=bool)
    rth_gaps_us = np.empty(0, dtype=np.int64)

    if n > 1:
        dt_us = ts[1:] - ts[:-1]
        can_ofi = valid[1:] & valid[:-1] & (~snap[1:]) & (dt_us < STALL_GAP_US)
        idx = np.flatnonzero(can_ofi) + 1
        del can_ofi
        idx_rth = idx[(ts[idx] >= rth_start_us) & (ts[idx] < rth_end_us)]
        del idx
        if len(idx_rth) > 0:
            e_n_rth = np.where(bb[idx_rth] >= bb[idx_rth - 1], bq[idx_rth], 0)
            e_n_rth -= np.where(bb[idx_rth] <= bb[idx_rth - 1], bq[idx_rth - 1], 0)
            e_n_rth -= np.where(ba[idx_rth] <= ba[idx_rth - 1], aq[idx_rth], 0)
            e_n_rth += np.where(ba[idx_rth] >= ba[idx_rth - 1], aq[idx_rth - 1], 0)
            sec_ofi = (ts[idx_rth] - rth_start_us) // 1_000_000
            ofi_1s = np.rint(np.bincount(sec_ofi, weights=e_n_rth.astype(np.float64), minlength=N_RTH_SECS)).astype(np.int64)
            del e_n_rth, sec_ofi
        del idx_rth

        # Stall mask: [gap_start, gap_end + 60s) for dt_us >= 5s
        stall_idx = np.flatnonzero(dt_us >= STALL_GAP_US) + 1
        if len(stall_idx) > 0:
            g_start = ts[stall_idx - 1]
            g_end = ts[stall_idx] + STALL_MASK_POST_US
            # Overlaps RTH [rth_start_us, rth_end_us)
            ov = (g_start < rth_end_us) & (g_end > rth_start_us)
            if np.any(ov):
                s_lo = np.clip((g_start[ov] - rth_start_us) // 1_000_000, 0, N_RTH_SECS)
                s_hi = np.clip((g_end[ov] - rth_start_us + 999_999) // 1_000_000, 0, N_RTH_SECS)
                diff_s = np.zeros(N_RTH_SECS + 1, dtype=np.int64)
                np.add.at(diff_s, s_lo, 1)
                np.add.at(diff_s, s_hi, -1)
                stall_flag = np.cumsum(diff_s[:-1]) > 0
        del stall_idx

        # RTH inter-change gaps (both endpoints inside RTH)
        in_rth_pair = (ts[:-1] >= rth_start_us) & (ts[1:] < rth_end_us)
        rth_gaps_us = dt_us[in_rth_pair]
        del dt_us, in_rth_pair

    # Per-second counts inside RTH [rth_start_us, rth_end_us)
    n_valid = np.zeros(N_RTH_SECS, dtype=np.int64)
    n_invalid = np.zeros(N_RTH_SECS, dtype=np.int64)
    snapshot_flag = np.zeros(N_RTH_SECS, dtype=bool)

    rth_mask = (ts >= rth_start_us) & (ts < rth_end_us)
    n_backwards_rth = int(np.sum(ts[rth_mask] > ts_raw[rth_mask])) if n > 0 else 0
    if np.any(rth_mask):
        sec_idx = (ts[rth_mask] - rth_start_us) // 1_000_000
        n_valid = np.bincount(sec_idx, weights=valid[rth_mask].astype(np.int64), minlength=N_RTH_SECS).astype(np.int64)
        n_invalid = np.bincount(sec_idx, weights=invalid[rth_mask].astype(np.int64), minlength=N_RTH_SECS).astype(np.int64)
        snapshot_flag = np.bincount(sec_idx, weights=snap[rth_mask].astype(np.int64), minlength=N_RTH_SECS) > 0
        del sec_idx
    del rth_mask, ts_raw, snap

    # End-of-second state: last VALID state with ts < sec_end_us (forward-filled)
    bid_px_end = np.full(N_RTH_SECS, np.nan, dtype=np.float64)
    ask_px_end = np.full(N_RTH_SECS, np.nan, dtype=np.float64)
    bid_qty_end = np.full(N_RTH_SECS, np.nan, dtype=np.float64)
    ask_qty_end = np.full(N_RTH_SECS, np.nan, dtype=np.float64)

    if np.any(valid):
        v_ts = ts[valid]
        v_bb = bb[valid]
        v_ba = ba[valid]
        v_bq = bq[valid]
        v_aq = aq[valid]
        pos = np.searchsorted(v_ts, sec_end_us, side='left') - 1
        has_v = pos >= 0
        bid_px_end[has_v] = v_bb[pos[has_v]]
        ask_px_end[has_v] = v_ba[pos[has_v]]
        bid_qty_end[has_v] = v_bq[pos[has_v]].astype(np.float64)
        ask_qty_end[has_v] = v_aq[pos[has_v]].astype(np.float64)

    # Time-weighted features over valid intervals in RTH
    if n > 0:
        t0 = ts
        t1 = np.empty(n, dtype=np.int64)
        if n > 1:
            t1[:-1] = ts[1:]
        t1[-1] = max(ts[-1], rth_end_us)
        a_clip = np.maximum(t0, rth_start_us)
        b_clip = np.minimum(t1, rth_end_us)
        keep = valid & (b_clip > a_clip)
        if np.any(keep):
            ka = a_clip[keep]
            kb = b_clip[keep]
            k_bb = bb[keep]
            k_ba = ba[keep]
            k_bq = bq[keep].astype(np.float64)
            k_aq = aq[keep].astype(np.float64)
            k_depth = k_bq + k_aq
            tw_vals = {
                'tw_spread_ticks': (k_ba - k_bb) / TICK_SIZE,
                'tw_mp_mid': (k_bq - k_aq) / k_depth,
                'tw_depth': k_depth,
            }
            _, tw_means = _time_weighted_means(ka, kb, tw_vals, rth_start_us, N_RTH_SECS)
        else:
            tw_means = {
                'tw_spread_ticks': np.full(N_RTH_SECS, np.nan, dtype=np.float64),
                'tw_mp_mid': np.full(N_RTH_SECS, np.nan, dtype=np.float64),
                'tw_depth': np.full(N_RTH_SECS, np.nan, dtype=np.float64),
            }
    else:
        tw_means = {
            'tw_spread_ticks': np.full(N_RTH_SECS, np.nan, dtype=np.float64),
            'tw_mp_mid': np.full(N_RTH_SECS, np.nan, dtype=np.float64),
            'tw_depth': np.full(N_RTH_SECS, np.nan, dtype=np.float64),
        }

    # Derived end-of-second features
    depth_end = bid_qty_end + ask_qty_end
    spread_end = ask_px_end - bid_px_end
    spread_ticks_end = spread_end / TICK_SIZE
    mp_mid_end = (bid_qty_end - ask_qty_end) / depth_end
    micro_end = (bid_px_end * ask_qty_end + ask_px_end * bid_qty_end) / depth_end

    # Trades: last trade with ts_us < second_end - 1000 us
    tr_ts_raw = _col(trades, 'ts_us', np.int64)
    tr_px = _col(trades, 'price', np.float64)
    mp_div_last_end = np.full(N_RTH_SECS, np.nan, dtype=np.float64)
    last_age_s = np.full(N_RTH_SECS, np.nan, dtype=np.float64)

    if len(tr_ts_raw) > 0:
        tr_ts = np.maximum.accumulate(tr_ts_raw)
        cutoff = sec_end_us - TRADE_JITTER_MARGIN_US
        tpos = np.searchsorted(tr_ts, cutoff, side='left') - 1
        has_tr = tpos >= 0
        last_age_s[has_tr] = (sec_end_us[has_tr] - tr_ts[tpos[has_tr]]) / 1e6

        both = has_tr & np.isfinite(micro_end) & (spread_end > 0)
        if np.any(both):
            half_sp = 0.5 * spread_end[both]
            last_px = tr_px[tpos[both]]
            mp_div_last_end[both] = np.clip((micro_end[both] - last_px) / half_sp, -1.0, 1.0)

    df = pd.DataFrame({
        'sec_utc': sec_grid,
        'ofi_1s': ofi_1s,
        'n_valid': n_valid,
        'n_invalid': n_invalid,
        'snapshot_flag': snapshot_flag,
        'stall_flag': stall_flag,
        'bid_px': bid_px_end,
        'ask_px': ask_px_end,
        'bid_qty': bid_qty_end,
        'ask_qty': ask_qty_end,
        'spread_ticks_end': spread_ticks_end,
        'tw_spread_ticks': tw_means['tw_spread_ticks'],
        'tw_mp_mid': tw_means['tw_mp_mid'],
        'mp_mid_end': mp_mid_end,
        'tw_depth': tw_means['tw_depth'],
        'micro_end': micro_end,
        'mp_div_last_end': mp_div_last_end,
        'last_age_s': last_age_s,
    })

    no_valid_secs = int(np.sum(np.isnan(bid_px_end)))
    n_inv_rth = int(n_invalid.sum())
    n_inv_total = int(invalid.sum())
    stall_secs = int(stall_flag.sum())
    med_sp = float(np.nanmedian(spread_ticks_end)) if no_valid_secs < N_RTH_SECS else float('nan')
    med_dp = float(np.nanmedian(tw_means['tw_depth'])) if np.any(np.isfinite(tw_means['tw_depth'])) else float('nan')
    finite_mdl = mp_div_last_end[np.isfinite(mp_div_last_end)]
    clip_share = float(np.mean(np.abs(finite_mdl) == 1.0)) if len(finite_mdl) > 0 else float('nan')

    gap_stats = {}
    if len(rth_gaps_us) > 0:
        qs = np.quantile(rth_gaps_us / 1e6, [0.50, 0.90, 0.95, 0.99, 0.999, 0.9999, 1.0])
        gap_stats = {
            'n_rth_gaps': int(len(rth_gaps_us)),
            'gap_p50_s': round(float(qs[0]), 6),
            'gap_p90_s': round(float(qs[1]), 6),
            'gap_p95_s': round(float(qs[2]), 6),
            'gap_p99_s': round(float(qs[3]), 6),
            'gap_p999_s': round(float(qs[4]), 6),
            'gap_p9999_s': round(float(qs[5]), 6),
            'gap_max_s': round(float(qs[6]), 6),
            'n_gap_ge_1s': int(np.sum(rth_gaps_us >= 1_000_000)),
            'n_gap_ge_2s': int(np.sum(rth_gaps_us >= 2_000_000)),
            'n_gap_ge_5s': int(np.sum(rth_gaps_us >= 5_000_000)),
            'n_gap_ge_10s': int(np.sum(rth_gaps_us >= 10_000_000)),
            'n_gap_ge_30s': int(np.sum(rth_gaps_us >= 30_000_000)),
            'n_gap_ge_60s': int(np.sum(rth_gaps_us >= 60_000_000)),
        }
    else:
        gap_stats = {
            'n_rth_gaps': 0,
            'gap_p50_s': float('nan'), 'gap_p90_s': float('nan'), 'gap_p95_s': float('nan'),
            'gap_p99_s': float('nan'), 'gap_p999_s': float('nan'), 'gap_p9999_s': float('nan'),
            'gap_max_s': float('nan'),
            'n_gap_ge_1s': 0, 'n_gap_ge_2s': 0, 'n_gap_ge_5s': 0,
            'n_gap_ge_10s': 0, 'n_gap_ge_30s': 0, 'n_gap_ge_60s': 0,
        }

    stats = {
        'date': date_str,
        'rows': len(df),
        'no_valid_state_secs': no_valid_secs,
        'n_invalid_rth': n_inv_rth,
        'n_invalid_total': n_inv_total,
        'backwards_clamps_total': n_backwards_total,
        'backwards_clamps_rth': n_backwards_rth,
        'stall_secs': stall_secs,
        'median_spread_ticks': round(med_sp, 4) if np.isfinite(med_sp) else float('nan'),
        'median_tw_depth': round(med_dp, 2) if np.isfinite(med_dp) else float('nan'),
        'mp_div_last_clip_share': round(clip_share, 5) if np.isfinite(clip_share) else float('nan'),
        **gap_stats,
    }
    return df, stats


def features_1s(bbo, trades, date):
    """Guarded 1-second RTH features on the dense 23,400-second grid [s, s+1).

    Usable from s+1 on. See module docstring and compute_features_and_stats().
    """
    df, _ = compute_features_and_stats(bbo, trades, date)
    return df


def eligible_dates():
    """Return sorted list of dates with build_<date>.json having scale_check=='OK' and has_rth==True."""
    out = []
    for p in sorted(glob.glob(os.path.join(BBO_DIR, 'build_*.json'))):
        with open(p) as f:
            m = json.load(f)
        if m.get('scale_check') == 'OK' and m.get('has_rth') is True:
            out.append(m['date'])
    return out


def run_date(date_str, overwrite=False):
    os.makedirs(FEAT_DIR, exist_ok=True)
    out_p = os.path.join(FEAT_DIR, f'feat_{date_str}.parquet')
    stat_p = os.path.join(FEAT_DIR, f'stats_{date_str}.json')
    if os.path.exists(out_p) and os.path.exists(stat_p) and not overwrite:
        print(f'{date_str}: exists, skipping')
        return

    bbo_p = os.path.join(BBO_DIR, f'bbo_{date_str}.parquet')
    tr_p = os.path.join(TICKS_DIR, f'{date_str}.parquet')
    bbo = pq.read_table(bbo_p)
    trades = pq.read_table(tr_p, columns=['ts_us', 'price'])

    df, stats = compute_features_and_stats(bbo, trades, date_str)
    tmp_p = out_p + '.tmp'
    pq.write_table(pa.Table.from_pandas(df, preserve_index=False), tmp_p, compression='snappy')
    os.replace(tmp_p, out_p)

    tmp_s = stat_p + '.tmp'
    with open(tmp_s, 'w') as f:
        json.dump(stats, f)
    os.replace(tmp_s, stat_p)
    print(f"{date_str}: rows={stats['rows']} no_valid={stats['no_valid_state_secs']} "
          f"inv_rth={stats['n_invalid_rth']} back={stats['backwards_clamps_total']} "
          f"stall={stats['stall_secs']} med_sp={stats['median_spread_ticks']} "
          f"med_dp={stats['median_tw_depth']} clip={stats['mp_div_last_clip_share']}")


def write_summary():
    os.makedirs(FEAT_DIR, exist_ok=True)
    rows = []
    for p in sorted(glob.glob(os.path.join(FEAT_DIR, 'stats_*.json'))):
        with open(p) as f:
            rows.append(json.load(f))
    if not rows:
        print('No stats files found.')
        return
    df = pd.DataFrame(rows).sort_values('date')
    sum_p = os.path.join(FEAT_DIR, 'summary.csv')
    tmp_p = sum_p + '.tmp'
    df.to_csv(tmp_p, index=False)
    os.replace(tmp_p, sum_p)
    print(f'Wrote {len(df)} dates -> {sum_p}')


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--list', action='store_true', help='List eligible dates not yet built')
    ap.add_argument('--date', default=None, help='Build one date YYYY-MM-DD')
    ap.add_argument('--overwrite', action='store_true')
    ap.add_argument('--summary', action='store_true', help='Aggregate stats_*.json into summary.csv')
    args = ap.parse_args()

    if args.list:
        for d in eligible_dates():
            out_p = os.path.join(FEAT_DIR, f'feat_{d}.parquet')
            stat_p = os.path.join(FEAT_DIR, f'stats_{d}.json')
            if args.overwrite or not (os.path.exists(out_p) and os.path.exists(stat_p)):
                print(d)
    elif args.date:
        run_date(args.date, overwrite=args.overwrite)
    elif args.summary:
        write_summary()
    else:
        ap.print_help()
        sys.exit(1)
