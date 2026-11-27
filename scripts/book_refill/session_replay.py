"""Single-session .depth + NQ tick replay for Order-Book Resilience (J124).

Reuses:
  - scripts/depth_absorption/depth_reader.py (detect_price_scale, read_depth_records, OrderBook)
  - scripts/msm/reconstruct_stage0.py (TrackedOrderBook / build_bbo_and_ofi semantics)
  - scripts/msm/features_s1.py (rth_bounds_utc_s, STALL_GAP_US, STALL_MASK_POST_US, TICK_SIZE)
  - scripts/msm/store.py (load_session, session_open_utc_us, session_close_utc_us)
  - scripts/msm/eval_head1.py (exclusions)

Hard hygiene:
  - Sealed window 2025-05-17..2026-06-14 is NEVER read.
  - Active blind forward depth window >= 2026-11-18 (and 2026-11-17) is NEVER read.
  - Processes .depth files ONE SESSION AT A TIME (hr-028).
"""
import csv
import datetime
import json
import os
import struct
import sys
from zoneinfo import ZoneInfo

import numpy as np
from numba import njit
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MAIN_ROOT = '/home/mmoniz/trading-journal'
DATA_ROOT = ROOT if os.path.exists(os.path.join(ROOT, 'scratch', 'msm', 'minutes')) else MAIN_ROOT

for _p in (
    os.path.join(ROOT, 'scripts', 'msm'),
    os.path.join(ROOT, 'scripts', 'depth_absorption'),
    os.path.join(DATA_ROOT, 'scratch', 'msm', 'head2', 'stage0'),
):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import eval_head1 as E1  # noqa: E402
import features_s1 as fs1  # noqa: E402
import store  # noqa: E402
from depth_reader import detect_price_scale, RECORD_SIZE  # noqa: E402

if not os.path.exists(store.TICKS) and os.path.exists(os.path.join(DATA_ROOT, 'scratch', 'msm', 'ticks')):
    store.TICKS = os.path.join(DATA_ROOT, 'scratch', 'msm', 'ticks')
if not os.path.exists(os.path.join(E1.ROOT, 'scratch', 'msm', 'validation')):
    E1.ROOT = DATA_ROOT

SEALED_START = '2025-05-17'
SEALED_END = '2026-06-14'
EXPLORE_START = '2026-06-15'
EXPLORE_END = '2026-11-16'
FORWARD_START = '2026-11-18'

EPOCH_SHIFT_US = 2209161600 * 1_000_000
DEPTH_DT = np.dtype([
    ('dt', '<i8'), ('cmd', 'u1'), ('flags', 'u1'), ('nord', '<u2'),
    ('price', '<f4'), ('qty', '<u4'), ('res', '<u4'),
])

BOOK_ARRAY_SIZE = 1 << 19  # tick index = round(px * 4), valid up to 131,071.75 pts
BURST_GAP_US = 100_000     # 100 ms inter-trade gap for aggressive sweep burst
SWEEP_BOOK_LAG_US = 100_000  # 100 ms window for book clear after trade burst
REFRACTORY_US = 1_000_000  # 1.0 s cooldown per side
REFILL_OBS_S = 5.0         # 5.0 s causal observation window
REFILL_OBS_US = 5_000_000
STALL_GAP_US = fs1.STALL_GAP_US            # 5_000_000
STALL_MASK_POST_US = fs1.STALL_MASK_POST_US  # 60_000_000


def assert_explore_depth_date(date_str):
    """Enforce explore-depth-era boundaries: refuse sealed (<= 2026-06-14) and >= 2026-11-17."""
    if SEALED_START <= date_str <= SEALED_END:
        raise ValueError(f'REFUSED sealed-window date: {date_str}')
    if date_str >= FORWARD_START or date_str == '2026-11-17':
        raise ValueError(f'REFUSED forward/incomplete depth date: {date_str}')
    if date_str < EXPLORE_START or date_str > EXPLORE_END:
        raise ValueError(f'REFUSED out-of-explore-era date: {date_str}')


def contract_code(c):
    c = str(c).split('.')[0]
    return c[:3] + c[-1] if len(c) == 5 else c


def select_explore_sessions():
    """Return (clean_sessions, all_depth_meta_by_date) using outcome-blind checks only."""
    mn = pd.read_parquet(os.path.join(DATA_ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'))
    bad, unsafe, roll, thin = E1.exclusions(mn)
    excl = bad | unsafe | roll | thin

    ds_path = os.path.join(DATA_ROOT, 'scratch', 'hydrogen_msm', 'head2', 'depth_selected.csv')
    bbo_dir = os.path.join(DATA_ROOT, 'scratch', 'msm', 'head2', 'stage1', 'bbo')

    by_date = {}
    with open(ds_path) as f:
        for r in csv.DictReader(f):
            d = r['date']
            if d < EXPLORE_START or d > EXPLORE_END:
                continue
            assert_explore_depth_date(d)
            bp = os.path.join(bbo_dir, f'build_{d}.json')
            bmeta = json.load(open(bp)) if os.path.exists(bp) else {}
            by_date[d] = {
                'date': d,
                'contract': r['contract'],
                'code': contract_code(r['contract']),
                'filepath': r['filepath'],
                'error': r['error'],
                'has_rth': r['has_rth'] == 'True',
                'has_globex': r['has_globex'] == 'True',
                'rth_gaps_gt_60s': int(r['rth_gaps_gt_60s']) if r['rth_gaps_gt_60s'] else 999,
                'rth_missing_open_s': float(r['rth_missing_open_s']) if r['rth_missing_open_s'] else 99999.0,
                'rth_missing_close_s': float(r['rth_missing_close_s']) if r['rth_missing_close_s'] else 99999.0,
                'scale_check': bmeta.get('scale_check'),
                'price_scale': bmeta.get('price_scale'),
            }

    clean = []
    for d in sorted(by_date):
        info = by_date[d]
        if info['error']:
            continue
        if not info['has_rth']:
            continue
        if info['rth_gaps_gt_60s'] > 0 or info['rth_missing_open_s'] > 60.0 or info['rth_missing_close_s'] > 60.0:
            continue
        if info['scale_check'] != 'OK':
            continue
        if d in excl:
            continue
        tp = os.path.join(store.TICKS, 'NQ', f'{d}.parquet')
        if not os.path.exists(tp):
            continue
        clean.append(info)
    return clean, by_date


def _read_depth_header(filepath):
    with open(filepath, 'rb') as f:
        magic, header_size, record_size, version = struct.unpack('<4sIII', f.read(16))
    if magic != b'SCDD':
        raise ValueError(f'{filepath}: bad magic {magic!r}')
    if record_size != RECORD_SIZE:
        raise ValueError(f'{filepath}: bad record_size {record_size}')
    return header_size


def load_depth_arrays(filepath, min_ts_us=None, max_ts_us=None, anchor_clear_before=False):
    """Memory-map a .depth file using depth_reader.detect_price_scale() and return (ts_us, cmd, flags, px_tick, qty)."""
    scale = detect_price_scale(filepath)
    header_size = _read_depth_header(filepath)
    dm = np.memmap(filepath, dtype=DEPTH_DT, mode='r', offset=header_size)
    raw_ts = dm['dt'].astype(np.int64) - EPOCH_SHIFT_US

    lo = 0
    hi = len(raw_ts)
    if min_ts_us is not None:
        i0 = int(np.searchsorted(raw_ts, min_ts_us, side='left'))
        if anchor_clear_before:
            search_lo = max(0, i0 - 3_000_000)
            seg_cmd = dm['cmd'][search_lo:i0]
            clr = np.flatnonzero(seg_cmd == 1)
            lo = search_lo + int(clr[-1]) if len(clr) else i0
        else:
            lo = i0
    if max_ts_us is not None:
        hi = int(np.searchsorted(raw_ts, max_ts_us, side='left'))

    sl = dm[lo:hi]
    ts_us = (sl['dt'].astype(np.int64) - EPOCH_SHIFT_US)
    cmd = sl['cmd'].astype(np.uint8)
    flags = sl['flags'].astype(np.uint8)
    px_tick = np.rint((sl['price'].astype(np.float64) / scale) * 4.0).astype(np.int32)
    qty = sl['qty'].astype(np.int32)
    return ts_us, cmd, flags, px_tick, qty


def load_session_depth_arrays(date_str, by_date):
    """Load stitched depth arrays for CME session `date_str` ([18:00 ET prev, 17:00 ET d))."""
    assert_explore_depth_date(date_str)
    info = by_date[date_str]
    sess_open_us = store.session_open_utc_us(date_str)
    sess_close_us = store.session_close_utc_us(date_str)

    d_ts, d_cmd, d_flg, d_px, d_qty = load_depth_arrays(
        info['filepath'], min_ts_us=None, max_ts_us=sess_close_us
    )
    first_d_ts = int(d_ts[0]) if len(d_ts) else sess_close_us

    prev_d = (datetime.date.fromisoformat(date_str) - datetime.timedelta(days=1)).isoformat()
    prev_info = by_date.get(prev_d)
    evening_stitched = False
    if (
        prev_info is not None
        and prev_d >= EXPLORE_START
        and not prev_info['error']
        and prev_info['scale_check'] == 'OK'
        and prev_info['code'] == info['code']
        and os.path.exists(prev_info['filepath'])
    ):
        p_ts, p_cmd, p_flg, p_px, p_qty = load_depth_arrays(
            prev_info['filepath'],
            min_ts_us=sess_open_us,
            max_ts_us=first_d_ts,
            anchor_clear_before=True,
        )
        if len(p_ts) > 0:
            d_ts = np.concatenate([p_ts, d_ts])
            d_cmd = np.concatenate([p_cmd, d_cmd])
            d_flg = np.concatenate([p_flg, d_flg])
            d_px = np.concatenate([p_px, d_px])
            d_qty = np.concatenate([p_qty, d_qty])
            evening_stitched = True

    return d_ts, d_cmd, d_flg, d_px, d_qty, sess_open_us, sess_close_us, evening_stitched


@njit(cache=True)
def replay_session_sweeps_and_grid(
    d_ts, d_cmd, d_flg, d_px, d_qty,
    t_ts, t_px, t_sz, t_side,
    sess_open_us, n_secs, rth_start_us, rth_end_us,
):
    """Stream depth + ticks chronologically for one CME session.

    Returns:
      1) Per-sweep arrays (all strictly inside [sess_open_us, sess_open_us + n_secs*1e6)):
         sw_ts, sw_dir (+1 ask sweep / -1 bid sweep), sw_p0, sw_q0, sw_p1, sw_qnext_pre,
         sw_v_exec, sw_ticks_swept, sw_rth (1/0), sw_ref_p0_s (0..5s, or -1 if >5s),
         sw_ref_pair_s (0..5s, or -1 if >5s), sw_mid_pre (0.5*(bb+ba) before sweep)
      2) Per-second 1s grid arrays of length n_secs (row s = [sess_open_us + s*1e6, +(s+1)*1e6)):
         g_mid_end, g_mid_high, g_mid_low, g_stall (uint8)
    """
    bid = np.zeros(BOOK_ARRAY_SIZE, np.int32)
    ask = np.zeros(BOOK_ARRAY_SIZE, np.int32)
    tb = np.zeros(BOOK_ARRAY_SIZE, np.int32)
    ta = np.zeros(BOOK_ARRAY_SIZE, np.int32)
    bb = -1
    ba = -1
    in_batch = False

    nd = len(d_ts)
    nt = len(t_ts)
    i = 0
    j = 0
    last_d_ts = np.int64(0)
    stall_until = np.int64(0)

    # Grid state
    g_mid_end = np.full(n_secs, np.nan, np.float64)
    g_mid_high = np.full(n_secs, np.nan, np.float64)
    g_mid_low = np.full(n_secs, np.nan, np.float64)
    g_stall = np.zeros(n_secs, np.uint8)

    cur_sec = 0
    cur_mid = np.nan
    sec_hi = np.nan
    sec_lo = np.nan
    sec_stalled = np.uint8(0)

    # Burst trackers
    a_armed = False
    a_last = np.int64(0)
    a_vol = 0
    a_p0 = -1
    a_q0 = 0
    a_pnext = -1
    a_qnext = 0
    a_mid_pre = np.nan

    b_armed = False
    b_last = np.int64(0)
    b_vol = 0
    b_p0 = -1
    b_q0 = 0
    b_pnext = -1
    b_qnext = 0
    b_mid_pre = np.nan

    last_ask_sw = np.int64(-10_000_000_000)
    last_bid_sw = np.int64(-10_000_000_000)

    MAX_SW = 262144
    sw_ts = np.empty(MAX_SW, np.int64)
    sw_dir = np.empty(MAX_SW, np.int8)
    sw_p0 = np.empty(MAX_SW, np.int32)
    sw_q0 = np.empty(MAX_SW, np.int32)
    sw_p1 = np.empty(MAX_SW, np.int32)
    sw_qnext_pre = np.empty(MAX_SW, np.int32)
    sw_v = np.empty(MAX_SW, np.int32)
    sw_ticks = np.empty(MAX_SW, np.int32)
    sw_rth = np.empty(MAX_SW, np.int8)
    sw_ref_p0 = np.full(MAX_SW, -1.0, np.float64)
    sw_ref_pair = np.full(MAX_SW, -1.0, np.float64)
    sw_mid_pre = np.empty(MAX_SW, np.float64)
    n_sw = 0

    MAX_W = 512
    w_idx = np.full(MAX_W, -1, np.int32)
    nw = 0

    while i < nd or j < nt:
        take_d = (j >= nt) or (i < nd and d_ts[i] <= t_ts[j])
        if take_d:
            t = d_ts[i]
            if t < last_d_ts:
                t = last_d_ts
            if last_d_ts > 0 and (t - last_d_ts) >= STALL_GAP_US:
                stall_until = t + STALL_MASK_POST_US
            last_d_ts = t
        else:
            t = t_ts[j]

        if t >= sess_open_us:
            if t < stall_until:
                sec_stalled = np.uint8(1)
            sec = int((t - sess_open_us) // 1_000_000)
            while cur_sec < sec and cur_sec < n_secs:
                g_mid_end[cur_sec] = cur_mid
                g_mid_high[cur_sec] = sec_hi if not np.isnan(sec_hi) else cur_mid
                g_mid_low[cur_sec] = sec_lo if not np.isnan(sec_lo) else cur_mid
                g_stall[cur_sec] = sec_stalled
                cur_sec += 1
                sec_hi = cur_mid
                sec_lo = cur_mid
                sec_stalled = np.uint8(1) if (t < stall_until) else np.uint8(0)
            if cur_sec >= n_secs:
                break

        if take_d:
            c = d_cmd[i]
            fl = d_flg[i]
            px_i = d_px[i]
            qty = d_qty[i]
            i += 1
            if c == 1:
                in_batch = True
                tb[:] = 0
                ta[:] = 0
            elif in_batch:
                if (c == 2 or c == 4) and 0 < px_i < BOOK_ARRAY_SIZE - 1:
                    tb[px_i] = qty
                elif (c == 3 or c == 5) and 0 < px_i < BOOK_ARRAY_SIZE - 1:
                    ta[px_i] = qty
                if fl & 1:
                    bid[:] = tb
                    ask[:] = ta
                    in_batch = False
                    bb = -1
                    ba = -1
                    for k in range(BOOK_ARRAY_SIZE - 1, -1, -1):
                        if bid[k] > 0:
                            bb = k
                            break
                    for k in range(BOOK_ARRAY_SIZE):
                        if ask[k] > 0:
                            ba = k
                            break
                    if bb > 0 and ba > 0 and bb < ba and t >= sess_open_us:
                        cur_mid = 0.125 * (bb + ba)
                        if np.isnan(sec_hi) or cur_mid > sec_hi:
                            sec_hi = cur_mid
                        if np.isnan(sec_lo) or cur_mid < sec_lo:
                            sec_lo = cur_mid
                        sec_stalled = np.uint8(1)  # snapshot second flagged
            elif 0 < px_i < BOOK_ARRAY_SIZE - 1:
                if c == 2 or c == 4:
                    bid[px_i] = qty
                    if qty > 0 and px_i > bb:
                        bb = px_i
                    elif qty == 0 and px_i == bb:
                        while bb > 0 and bid[bb] == 0:
                            bb -= 1
                        if bid[bb] == 0:
                            bb = -1
                elif c == 6:
                    bid[px_i] = 0
                    if px_i == bb:
                        while bb > 0 and bid[bb] == 0:
                            bb -= 1
                        if bid[bb] == 0:
                            bb = -1
                elif c == 3 or c == 5:
                    ask[px_i] = qty
                    if qty > 0 and (ba < 0 or px_i < ba):
                        ba = px_i
                    elif qty == 0 and px_i == ba:
                        lim = min(BOOK_ARRAY_SIZE - 1, ba + 20000)
                        while ba < lim and ask[ba] == 0:
                            ba += 1
                        if ask[ba] == 0:
                            ba = -1
                elif c == 7:
                    ask[px_i] = 0
                    if px_i == ba:
                        lim = min(BOOK_ARRAY_SIZE - 1, ba + 20000)
                        while ba < lim and ask[ba] == 0:
                            ba += 1
                        if ask[ba] == 0:
                            ba = -1

                valid = (bb > 0 and ba > 0 and bb < ba)
                if valid and t >= sess_open_us:
                    cur_mid = 0.125 * (bb + ba)
                    if np.isnan(sec_hi) or cur_mid > sec_hi:
                        sec_hi = cur_mid
                    if np.isnan(sec_lo) or cur_mid < sec_lo:
                        sec_lo = cur_mid
                    if t < stall_until:
                        sec_stalled = np.uint8(1)

                if valid and t >= stall_until and t >= sess_open_us:
                    # Ask sweep check
                    if a_armed and (t - a_last <= SWEEP_BOOK_LAG_US) and ba > a_p0 and ask[a_p0] == 0:
                        min_req = (a_q0 + 1) // 2
                        if min_req < 1:
                            min_req = 1
                        if a_vol >= min_req and (t - last_ask_sw >= REFRACTORY_US):
                            if n_sw < MAX_SW:
                                idx_s = n_sw
                                n_sw += 1
                                sw_ts[idx_s] = t
                                sw_dir[idx_s] = 1
                                sw_p0[idx_s] = a_p0
                                sw_q0[idx_s] = a_q0
                                pnext_use = a_pnext if a_pnext > a_p0 else ba
                                sw_p1[idx_s] = pnext_use
                                sw_qnext_pre[idx_s] = a_qnext
                                sw_v[idx_s] = a_vol
                                sw_ticks[idx_s] = ba - a_p0
                                sw_rth[idx_s] = 1 if (rth_start_us <= t < rth_end_us) else 0
                                sw_mid_pre[idx_s] = a_mid_pre
                                if ask[a_p0] + ask[pnext_use] >= a_q0 + a_qnext and ba <= pnext_use:
                                    sw_ref_pair[idx_s] = 0.0
                                if nw < MAX_W:
                                    w_idx[nw] = idx_s
                                    nw += 1
                                last_ask_sw = t
                            a_armed = False
                    # Bid sweep check
                    if b_armed and (t - b_last <= SWEEP_BOOK_LAG_US) and bb < b_p0 and bid[b_p0] == 0:
                        min_req = (b_q0 + 1) // 2
                        if min_req < 1:
                            min_req = 1
                        if b_vol >= min_req and (t - last_bid_sw >= REFRACTORY_US):
                            if n_sw < MAX_SW:
                                idx_s = n_sw
                                n_sw += 1
                                sw_ts[idx_s] = t
                                sw_dir[idx_s] = -1
                                sw_p0[idx_s] = b_p0
                                sw_q0[idx_s] = b_q0
                                pnext_use = b_pnext if (0 < b_pnext < b_p0) else bb
                                sw_p1[idx_s] = pnext_use
                                sw_qnext_pre[idx_s] = b_qnext
                                sw_v[idx_s] = b_vol
                                sw_ticks[idx_s] = b_p0 - bb
                                sw_rth[idx_s] = 1 if (rth_start_us <= t < rth_end_us) else 0
                                sw_mid_pre[idx_s] = b_mid_pre
                                if bid[b_p0] + bid[pnext_use] >= b_q0 + b_qnext and bb >= pnext_use:
                                    sw_ref_pair[idx_s] = 0.0
                                if nw < MAX_W:
                                    w_idx[nw] = idx_s
                                    nw += 1
                                last_bid_sw = t
                            b_armed = False

                    # Update pending refill watchers
                    keep = 0
                    for wi in range(nw):
                        s_i = w_idx[wi]
                        dt_s = (t - sw_ts[s_i]) / 1e6
                        if dt_s > REFILL_OBS_S:
                            continue
                        sd = sw_dir[s_i]
                        q0 = sw_q0[s_i]
                        qpair = q0 + sw_qnext_pre[s_i]
                        p0 = sw_p0[s_i]
                        p1 = sw_p1[s_i]
                        if sd == 1:
                            if sw_ref_p0[s_i] < 0.0 and ask[p0] >= q0 and ba <= p0:
                                sw_ref_p0[s_i] = dt_s
                            if sw_ref_pair[s_i] < 0.0 and (ask[p0] + ask[p1]) >= qpair and ba <= p1:
                                sw_ref_pair[s_i] = dt_s
                        else:
                            if sw_ref_p0[s_i] < 0.0 and bid[p0] >= q0 and bb >= p0:
                                sw_ref_p0[s_i] = dt_s
                            if sw_ref_pair[s_i] < 0.0 and (bid[p0] + bid[p1]) >= qpair and bb >= p1:
                                sw_ref_pair[s_i] = dt_s
                        if sw_ref_p0[s_i] < 0.0 or sw_ref_pair[s_i] < 0.0:
                            w_idx[keep] = s_i
                            keep += 1
                    nw = keep
        else:
            t_tr = t_ts[j]
            px_i = t_px[j]
            sz = t_sz[j]
            sd = t_side[j]
            j += 1
            if in_batch or bb <= 0 or ba <= 0 or bb >= ba or t_tr < stall_until or t_tr < sess_open_us:
                continue
            if sd == 1 and px_i >= ba:
                if (not a_armed) or (t_tr - a_last > BURST_GAP_US):
                    qn = 0
                    pn = -1
                    lim = min(BOOK_ARRAY_SIZE - 1, ba + 40)
                    for k in range(ba + 1, lim):
                        if ask[k] > 0:
                            qn = ask[k]
                            pn = k
                            break
                    a_armed = True
                    a_last = t_tr
                    a_vol = sz
                    a_p0 = ba
                    a_q0 = ask[ba]
                    a_pnext = pn
                    a_qnext = qn
                    a_mid_pre = 0.125 * (bb + ba)
                else:
                    a_last = t_tr
                    a_vol += sz
            elif sd == -1 and px_i <= bb:
                if (not b_armed) or (t_tr - b_last > BURST_GAP_US):
                    qn = 0
                    pn = -1
                    lim = max(0, bb - 40)
                    for k in range(bb - 1, lim, -1):
                        if bid[k] > 0:
                            qn = bid[k]
                            pn = k
                            break
                    b_armed = True
                    b_last = t_tr
                    b_vol = sz
                    b_p0 = bb
                    b_q0 = bid[bb]
                    b_pnext = pn
                    b_qnext = qn
                    b_mid_pre = 0.125 * (bb + ba)
                else:
                    b_last = t_tr
                    b_vol += sz

    while cur_sec < n_secs:
        g_mid_end[cur_sec] = cur_mid
        g_mid_high[cur_sec] = sec_hi if not np.isnan(sec_hi) else cur_mid
        g_mid_low[cur_sec] = sec_lo if not np.isnan(sec_lo) else cur_mid
        g_stall[cur_sec] = sec_stalled
        cur_sec += 1
        sec_hi = cur_mid
        sec_lo = cur_mid

    return (
        sw_ts[:n_sw], sw_dir[:n_sw], sw_p0[:n_sw], sw_q0[:n_sw],
        sw_p1[:n_sw], sw_qnext_pre[:n_sw], sw_v[:n_sw], sw_ticks[:n_sw],
        sw_rth[:n_sw], sw_ref_p0[:n_sw], sw_ref_pair[:n_sw], sw_mid_pre[:n_sw],
        g_mid_end, g_mid_high, g_mid_low, g_stall,
    )


def extract_one_session(date_str, by_date):
    """Process one explore-era session (.depth + ticks) and return (sweeps_dict, grid_dict, meta_dict)."""
    assert_explore_depth_date(date_str)
    d_ts, d_cmd, d_flg, d_px, d_qty, sess_open_us, sess_close_us, ev_stitched = load_session_depth_arrays(
        date_str, by_date
    )
    ticks = store.load_session(date_str, 'NQ')
    if ticks is None:
        raise RuntimeError(f'Missing ticks for {date_str}')

    n_secs = int((sess_close_us - sess_open_us) // 1_000_000)
    rth_start_s, rth_end_s = fs1.rth_bounds_utc_s(date_str)
    rth_start_us = int(rth_start_s * 1_000_000)
    rth_end_us = int(rth_end_s * 1_000_000)

    t_ts = ticks['ts_us'].to_numpy(np.int64)
    t_px = np.rint(ticks['price'].to_numpy(np.float64) * 4.0).astype(np.int32)
    t_sz = ticks['size'].to_numpy(np.int32)
    t_sd = ticks['side'].to_numpy(np.int8)

    res = replay_session_sweeps_and_grid(
        d_ts, d_cmd, d_flg, d_px, d_qty,
        t_ts, t_px, t_sz, t_sd,
        np.int64(sess_open_us), np.int64(n_secs), np.int64(rth_start_us), np.int64(rth_end_us),
    )
    (
        sw_ts, sw_dir, sw_p0, sw_q0, sw_p1, sw_qnext_pre,
        sw_v, sw_ticks, sw_rth, sw_ref_p0, sw_ref_pair, sw_mid_pre,
        g_mid_end, g_mid_high, g_mid_low, g_stall,
    ) = res

    sweeps = {
        'ts_us': sw_ts,
        'dir': sw_dir,
        'p0': sw_p0,
        'q0': sw_q0,
        'p1': sw_p1,
        'qnext_pre': sw_qnext_pre,
        'v_exec': sw_v,
        'ticks_swept': sw_ticks,
        'is_rth': sw_rth,
        'refill_p0_s': sw_ref_p0,
        'refill_pair_s': sw_ref_pair,
        'mid_pre': sw_mid_pre,
    }
    grid = {
        'sess_open_us': np.int64(sess_open_us),
        'rth_start_sec': np.int32((rth_start_us - sess_open_us) // 1_000_000),
        'rth_end_sec': np.int32((rth_end_us - sess_open_us) // 1_000_000),
        'mid_end': g_mid_end,
        'mid_high': g_mid_high,
        'mid_low': g_mid_low,
        'stall': g_stall,
    }
    meta = {
        'date': date_str,
        'n_sweeps': int(len(sw_ts)),
        'n_rth': int((sw_rth == 1).sum()),
        'n_globex': int((sw_rth == 0).sum()),
        'evening_stitched': ev_stitched,
        'n_secs': n_secs,
    }
    return sweeps, grid, meta
