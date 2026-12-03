"""Order-book pulling / stacking (Sierra Chart GlobalTradeSettings definition) rebuilt
from .depth + NQ tick trades (prereg docs/PULL_STACK_PREREG_20261202.md, row 255, J207).

Computes per-minute additive pull/stack sums over inside 1, 5, and 10 levels (plus
rolled 5m and 2m convenience columns), strictly causal, with NO outcomes computed.
"""
import argparse
import datetime
import glob
import json
import os
import re
import sys
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from numba import njit, types
from numba.typed import Dict

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'vacuum_sim'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'depth_absorption'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'tick_microstructure'))

from depth_cache import DIRS as DEPTH_DIRS, dt as DEPTH_DTYPE
from depth_reader import (
    ADD_ASK,
    ADD_BID,
    CLEAR_BOOK,
    DELETE_ASK,
    DELETE_BID,
    FLAG_END_OF_BATCH,
    MODIFY_ASK,
    MODIFY_BID,
    detect_price_scale,
)

ET = ZoneInfo('America/New_York')
UTC = ZoneInfo('UTC')
SCID_EPOCH = datetime.datetime(1899, 12, 30, tzinfo=UTC)
UNIX_EPOCH = datetime.datetime(1970, 1, 1, tzinfo=UTC)
EPOCH_DIFF_US = int((UNIX_EPOCH - SCID_EPOCH).total_seconds() * 1_000_000)

SEALED_START = datetime.date(2025, 5, 17)
SEALED_END = datetime.date(2026, 6, 14)

TICK_SCALE = 4.0  # NQ 0.25 pt -> integer tick
GAP_THRESH_US = 5_000_000  # 5 seconds in depth stream -> reconnect reset
MIN_DEPTH_BYTES = 100_000_000  # skip stub/holiday files < 100 MB (reported in coverage)

TICKS_DIR = os.path.join(ROOT, 'scratch', 'stat_model', 'ticks', 'NQ')
OUT_DIR = os.path.join(ROOT, 'scratch', 'pull_stack')
STITCHED_PATH = (
    os.path.join(ROOT, 'scratch', 'stat_model', 'stitched_1m_NQ.parquet')
    if os.path.exists(os.path.join(ROOT, 'scratch', 'stat_model', 'stitched_1m_NQ.parquet'))
    else '/home/mmoniz/trading-journal/scratch/stat_model/stitched_1m_NQ.parquet'
)
INSIDE_TOL = 0.25
FLAG_INSIDE_THRESH = 0.90
EXCLUDE_INSIDE_THRESH = 0.80

_STITCHED_CACHE = None


def _get_stitched():
    """Load post-seal stitched_1m_NQ.parquet (ts_min_us, close, contract, et_date, et_min) once."""
    global _STITCHED_CACHE
    if _STITCHED_CACHE is None:
        st = pd.read_parquet(STITCHED_PATH, columns=['contract', 'close'])
        st = st[st.index >= pd.Timestamp('2026-06-15', tz='UTC')].copy()
        st_et = st.index.tz_convert(ET)
        st['ts_min_us'] = st.index.tz_convert('UTC').astype('datetime64[us, UTC]').astype('int64')
        st['et_date'] = st_et.date
        st['et_min'] = st_et.hour * 60 + st_et.minute
        _STITCHED_CACHE = st
    return _STITCHED_CACHE


def get_front_contract(date_str: str):
    """Return front contract code (e.g. 'NQZ26') for date_str from stitched RTH bars, fallback meta.json."""
    d = datetime.date.fromisoformat(date_str)
    st = _get_stitched()
    rth = st[(st['et_date'] == d) & (st['et_min'] >= 570) & (st['et_min'] < 960)]
    if len(rth) > 0:
        return str(rth['contract'].value_counts().index[0])
    meta_p = os.path.join(TICKS_DIR, f'{date_str}.meta.json')
    if os.path.exists(meta_p):
        with open(meta_p) as fh:
            return json.load(fh).get('code')
    return None


def _contract_aliases(contract: str):
    """Return regex-safe aliases for a contract like 'NQZ26' -> {'NQZ26', 'NQZ6'}."""
    aliases = {contract}
    if len(contract) == 5 and contract[3:].isdigit():
        aliases.add(contract[:3] + contract[4:])
    return sorted(aliases)


def depth_file_for_contract(date_str: str, contract: str):
    """Return (size_bytes, path) for the .depth file matching `contract` on `date_str`, or None."""
    aliases = '|'.join(re.escape(a) for a in _contract_aliases(contract))
    pat = re.compile(rf'^(?:{aliases})(?:\.CME)?\.{re.escape(date_str)}\.depth$')
    best = None
    for dr in DEPTH_DIRS:
        for f in glob.glob(os.path.join(dr, f'NQ*.{date_str}.depth')):
            if pat.match(os.path.basename(f)):
                s = os.path.getsize(f)
                if best is None or s > best[0]:
                    best = (s, f)
    return best


@njit
def _top_k_bids(bids):
    """Return (k1, k5, k10) highest bid ticks in bids dict (-1 if fewer than k)."""
    top = np.full(10, -1, dtype=np.int64)
    n = 0
    for p in bids:
        if n < 10 or p > top[9]:
            pos = n if n < 10 else 9
            while pos > 0 and p > top[pos - 1]:
                if pos < 10:
                    top[pos] = top[pos - 1]
                pos -= 1
            top[pos] = p
            if n < 10:
                n += 1
    k1 = top[0] if n >= 1 else -1
    k5 = top[4] if n >= 5 else (top[n - 1] if n > 0 else -1)
    k10 = top[9] if n >= 10 else (top[n - 1] if n > 0 else -1)
    return k1, k5, k10


@njit
def _top_k_asks(asks):
    """Return (k1, k5, k10) lowest ask ticks in asks dict (-1 if fewer than k)."""
    INF = np.int64(9_000_000_000_000)
    top = np.full(10, INF, dtype=np.int64)
    n = 0
    for p in asks:
        if n < 10 or p < top[9]:
            pos = n if n < 10 else 9
            while pos > 0 and p < top[pos - 1]:
                if pos < 10:
                    top[pos] = top[pos - 1]
                pos -= 1
            top[pos] = p
            if n < 10:
                n += 1
    k1 = top[0] if n >= 1 else -1
    k5 = top[4] if n >= 5 else (top[n - 1] if n > 0 else -1)
    k10 = top[9] if n >= 10 else (top[n - 1] if n > 0 else -1)
    return k1, k5, k10


@njit
def _run_pull_stack_kernel(
    d_t_scid,
    d_cmd,
    d_fl,
    d_px,
    d_q,
    px_scale,
    epoch_diff_us,
    tr_t,
    tr_tick,
    tr_size,
    tr_side,
    min_starts_us,
    gap_thresh_us,
):
    """Stream depth records and trades chronologically and accumulate per-minute pull/stack."""
    n_mins = len(min_starts_us)
    pull_bid_1 = np.zeros(n_mins, dtype=np.int64)
    pull_bid_5 = np.zeros(n_mins, dtype=np.int64)
    pull_bid_10 = np.zeros(n_mins, dtype=np.int64)
    pull_ask_1 = np.zeros(n_mins, dtype=np.int64)
    pull_ask_5 = np.zeros(n_mins, dtype=np.int64)
    pull_ask_10 = np.zeros(n_mins, dtype=np.int64)
    best_bid_end = np.full(n_mins, np.nan, dtype=np.float64)
    best_ask_end = np.full(n_mins, np.nan, dtype=np.float64)
    n_depth_updates = np.zeros(n_mins, dtype=np.int64)
    n_trades = np.zeros(n_mins, dtype=np.int64)
    nq_volume = np.zeros(n_mins, dtype=np.int64)
    n_gaps = np.zeros(n_mins, dtype=np.int32)

    bids = Dict.empty(key_type=types.int64, value_type=types.int64)
    asks = Dict.empty(key_type=types.int64, value_type=types.int64)
    batch_bids = Dict.empty(key_type=types.int64, value_type=types.int64)
    batch_asks = Dict.empty(key_type=types.int64, value_type=types.int64)
    ps_bids = Dict.empty(key_type=types.int64, value_type=types.int64)
    ps_asks = Dict.empty(key_type=types.int64, value_type=types.int64)

    kth_bid_1 = np.int64(-1)
    kth_bid_5 = np.int64(-1)
    kth_bid_10 = np.int64(-1)
    kth_ask_1 = np.int64(-1)
    kth_ask_5 = np.int64(-1)
    kth_ask_10 = np.int64(-1)
    prev_bb = np.int64(-1)
    prev_ba = np.int64(-1)

    in_batch = False
    has_book = False
    just_reset = False
    prev_d_t = np.int64(-1)

    n_d = len(d_t_scid)
    n_tr = len(tr_t)
    di = 0
    ti = 0
    min_idx = 0

    while (di < n_d or ti < n_tr) and min_idx < n_mins:
        use_trade = False
        if ti < n_tr:
            if di >= n_d:
                use_trade = True
            else:
                dt_unix = np.int64(d_t_scid[di]) - epoch_diff_us
                if tr_t[ti] <= dt_unix:
                    use_trade = True

        if use_trade:
            t = tr_t[ti]
            tick = tr_tick[ti]
            sz = np.int64(tr_size[ti])
            sd = tr_side[ti]
            ti += 1

            while min_idx < n_mins and t >= min_starts_us[min_idx] + 60_000_000:
                if has_book and kth_bid_1 != -1:
                    best_bid_end[min_idx] = kth_bid_1 / TICK_SCALE
                if has_book and kth_ask_1 != -1:
                    best_ask_end[min_idx] = kth_ask_1 / TICK_SCALE
                min_idx += 1
            if min_idx >= n_mins:
                break
            if t < min_starts_us[min_idx]:
                continue

            n_trades[min_idx] += 1
            nq_volume[min_idx] += sz

            if has_book and not just_reset:
                if sd == -1:
                    ps_bids[tick] = ps_bids.get(tick, np.int64(0)) + sz
                    if kth_bid_10 != -1 and tick >= kth_bid_10:
                        pull_bid_10[min_idx] += sz
                    if kth_bid_5 != -1 and tick >= kth_bid_5:
                        pull_bid_5[min_idx] += sz
                    if kth_bid_1 != -1 and tick >= kth_bid_1:
                        pull_bid_1[min_idx] += sz
                elif sd == 1:
                    ps_asks[tick] = ps_asks.get(tick, np.int64(0)) + sz
                    if kth_ask_10 != -1 and tick <= kth_ask_10:
                        pull_ask_10[min_idx] += sz
                    if kth_ask_5 != -1 and tick <= kth_ask_5:
                        pull_ask_5[min_idx] += sz
                    if kth_ask_1 != -1 and tick <= kth_ask_1:
                        pull_ask_1[min_idx] += sz
        else:
            t = np.int64(d_t_scid[di]) - epoch_diff_us
            cmd = d_cmd[di]
            fl = d_fl[di]
            px = np.float64(d_px[di]) / px_scale
            q = np.int64(d_q[di])
            di += 1

            while min_idx < n_mins and t >= min_starts_us[min_idx] + 60_000_000:
                if has_book and kth_bid_1 != -1:
                    best_bid_end[min_idx] = kth_bid_1 / TICK_SCALE
                if has_book and kth_ask_1 != -1:
                    best_ask_end[min_idx] = kth_ask_1 / TICK_SCALE
                min_idx += 1
            if min_idx >= n_mins:
                break

            # Feed gap / reconnect check
            if prev_d_t != -1 and t - prev_d_t > gap_thresh_us:
                if t >= min_starts_us[min_idx]:
                    n_gaps[min_idx] += 1
                ps_bids.clear()
                ps_asks.clear()
                prev_bb = np.int64(-1)
                prev_ba = np.int64(-1)
                just_reset = True
            prev_d_t = t

            if t >= min_starts_us[min_idx]:
                n_depth_updates[min_idx] += 1

            if cmd == CLEAR_BOOK:
                in_batch = True
                batch_bids.clear()
                batch_asks.clear()
            elif in_batch:
                tick = np.int64(round(px * TICK_SCALE))
                if cmd == ADD_BID or cmd == MODIFY_BID:
                    if q > 0:
                        batch_bids[tick] = q
                    elif tick in batch_bids:
                        del batch_bids[tick]
                elif cmd == ADD_ASK or cmd == MODIFY_ASK:
                    if q > 0:
                        batch_asks[tick] = q
                    elif tick in batch_asks:
                        del batch_asks[tick]
                elif cmd == DELETE_BID:
                    if tick in batch_bids:
                        del batch_bids[tick]
                elif cmd == DELETE_ASK:
                    if tick in batch_asks:
                        del batch_asks[tick]

                if (fl & FLAG_END_OF_BATCH) != 0:
                    bids.clear()
                    for k in batch_bids:
                        bids[k] = batch_bids[k]
                    asks.clear()
                    for k in batch_asks:
                        asks[k] = batch_asks[k]
                    kth_bid_1, kth_bid_5, kth_bid_10 = _top_k_bids(bids)
                    kth_ask_1, kth_ask_5, kth_ask_10 = _top_k_asks(asks)
                    if just_reset or not has_book:
                        prev_bb = kth_bid_1
                        prev_ba = kth_ask_1
                        just_reset = False
                        has_book = True
                    else:
                        if kth_bid_1 != prev_bb:
                            if kth_bid_1 != -1:
                                ps_bids[kth_bid_1] = np.int64(0)
                            prev_bb = kth_bid_1
                        if kth_ask_1 != prev_ba:
                            if kth_ask_1 != -1:
                                ps_asks[kth_ask_1] = np.int64(0)
                            prev_ba = kth_ask_1
                    in_batch = False
            elif has_book:
                tick = np.int64(round(px * TICK_SCALE))
                if cmd == ADD_BID or cmd == MODIFY_BID or cmd == DELETE_BID:
                    new_q = np.int64(0) if (cmd == DELETE_BID or q == 0) else q
                    old_q = bids.get(tick, np.int64(0))
                    dq = new_q - old_q
                    was_in_1 = kth_bid_1 != -1 and tick >= kth_bid_1
                    was_in_5 = kth_bid_5 != -1 and tick >= kth_bid_5
                    was_in_10 = kth_bid_10 != -1 and tick >= kth_bid_10

                    if new_q > 0:
                        bids[tick] = new_q
                    elif old_q > 0:
                        del bids[tick]

                    if (old_q == 0 and new_q > 0) or (old_q > 0 and new_q == 0):
                        kth_bid_1, kth_bid_5, kth_bid_10 = _top_k_bids(bids)

                    if kth_bid_1 != prev_bb:
                        if kth_bid_1 != -1:
                            ps_bids[kth_bid_1] = np.int64(0)
                        if tick != kth_bid_1 and dq != 0:
                            ps_bids[tick] = ps_bids.get(tick, np.int64(0)) + dq
                            if t >= min_starts_us[min_idx] and not just_reset:
                                if was_in_1 or (kth_bid_1 != -1 and tick >= kth_bid_1):
                                    pull_bid_1[min_idx] += dq
                                if was_in_5 or (kth_bid_5 != -1 and tick >= kth_bid_5):
                                    pull_bid_5[min_idx] += dq
                                if was_in_10 or (kth_bid_10 != -1 and tick >= kth_bid_10):
                                    pull_bid_10[min_idx] += dq
                        prev_bb = kth_bid_1
                    else:
                        if dq != 0:
                            ps_bids[tick] = ps_bids.get(tick, np.int64(0)) + dq
                            if t >= min_starts_us[min_idx] and not just_reset:
                                if was_in_1 or (kth_bid_1 != -1 and tick >= kth_bid_1):
                                    pull_bid_1[min_idx] += dq
                                if was_in_5 or (kth_bid_5 != -1 and tick >= kth_bid_5):
                                    pull_bid_5[min_idx] += dq
                                if was_in_10 or (kth_bid_10 != -1 and tick >= kth_bid_10):
                                    pull_bid_10[min_idx] += dq

                elif cmd == ADD_ASK or cmd == MODIFY_ASK or cmd == DELETE_ASK:
                    new_q = np.int64(0) if (cmd == DELETE_ASK or q == 0) else q
                    old_q = asks.get(tick, np.int64(0))
                    dq = new_q - old_q
                    was_in_1 = kth_ask_1 != -1 and tick <= kth_ask_1
                    was_in_5 = kth_ask_5 != -1 and tick <= kth_ask_5
                    was_in_10 = kth_ask_10 != -1 and tick <= kth_ask_10

                    if new_q > 0:
                        asks[tick] = new_q
                    elif old_q > 0:
                        del asks[tick]

                    if (old_q == 0 and new_q > 0) or (old_q > 0 and new_q == 0):
                        kth_ask_1, kth_ask_5, kth_ask_10 = _top_k_asks(asks)

                    if kth_ask_1 != prev_ba:
                        if kth_ask_1 != -1:
                            ps_asks[kth_ask_1] = np.int64(0)
                        if tick != kth_ask_1 and dq != 0:
                            ps_asks[tick] = ps_asks.get(tick, np.int64(0)) + dq
                            if t >= min_starts_us[min_idx] and not just_reset:
                                if was_in_1 or (kth_ask_1 != -1 and tick <= kth_ask_1):
                                    pull_ask_1[min_idx] += dq
                                if was_in_5 or (kth_ask_5 != -1 and tick <= kth_ask_5):
                                    pull_ask_5[min_idx] += dq
                                if was_in_10 or (kth_ask_10 != -1 and tick <= kth_ask_10):
                                    pull_ask_10[min_idx] += dq
                        prev_ba = kth_ask_1
                    else:
                        if dq != 0:
                            ps_asks[tick] = ps_asks.get(tick, np.int64(0)) + dq
                            if t >= min_starts_us[min_idx] and not just_reset:
                                if was_in_1 or (kth_ask_1 != -1 and tick <= kth_ask_1):
                                    pull_ask_1[min_idx] += dq
                                if was_in_5 or (kth_ask_5 != -1 and tick <= kth_ask_5):
                                    pull_ask_5[min_idx] += dq
                                if was_in_10 or (kth_ask_10 != -1 and tick <= kth_ask_10):
                                    pull_ask_10[min_idx] += dq

    # Record end-of-book for the final minute if reached
    if min_idx < n_mins and has_book:
        if kth_bid_1 != -1:
            best_bid_end[min_idx] = kth_bid_1 / TICK_SCALE
        if kth_ask_1 != -1:
            best_ask_end[min_idx] = kth_ask_1 / TICK_SCALE

    return (
        pull_bid_1,
        pull_bid_5,
        pull_bid_10,
        pull_ask_1,
        pull_ask_5,
        pull_ask_10,
        best_bid_end,
        best_ask_end,
        n_depth_updates,
        n_trades,
        nq_volume,
        n_gaps,
        ps_bids,
        ps_asks,
    )


def _tick_meta_code(date_str: str):
    """Return `code` from ticks/NQ/<date>.meta.json, or None if missing."""
    meta_p = os.path.join(TICKS_DIR, f'{date_str}.meta.json')
    if not os.path.exists(meta_p):
        return None
    with open(meta_p) as fh:
        return json.load(fh).get('code')


def _load_ticks_for_depth_span(date_str: str, contract: str, first_unix_us: int, last_unix_us: int):
    """Load NQ trades from tick store covering [first_unix_us, last_unix_us], matching `contract`."""
    d = datetime.date.fromisoformat(date_str)
    prev_d = d - datetime.timedelta(days=1)
    dfs = []
    for ds in (prev_d.isoformat(), date_str):
        p = os.path.join(TICKS_DIR, f'{ds}.parquet')
        if os.path.exists(p):
            meta_code = _tick_meta_code(ds)
            if meta_code != contract:
                continue
            df = pd.read_parquet(p, columns=['ts_us', 'price', 'size', 'side'])
            df = df[(df['ts_us'] >= first_unix_us) & (df['ts_us'] <= last_unix_us)]
            if len(df):
                dfs.append(df)
    if not dfs:
        return None
    full = pd.concat(dfs, ignore_index=True)
    full.sort_values('ts_us', kind='mergesort', inplace=True)
    return (
        full['ts_us'].to_numpy(dtype=np.int64),
        np.rint(full['price'].to_numpy(dtype=np.float64) * TICK_SCALE).astype(np.int64),
        full['size'].to_numpy(dtype=np.int32),
        full['side'].to_numpy(dtype=np.int8),
    )


def _skip_reason(date_str: str):
    """Determine skip reason for a date without rebuilding."""
    contract = get_front_contract(date_str)
    if contract is None:
        return None, 'no_front_contract'
    df_info = depth_file_for_contract(date_str, contract)
    if df_info is None:
        return contract, f'no_matching_depth_file ({contract})'
    fsize, _ = df_info
    if fsize < MIN_DEPTH_BYTES:
        return contract, f'small_depth_file ({fsize}B, {contract})'
    ticks_today = os.path.join(TICKS_DIR, f'{date_str}.parquet')
    if not os.path.exists(ticks_today):
        return contract, 'no_ticks_parquet'
    meta_code = _tick_meta_code(date_str)
    if meta_code != contract:
        return contract, f'ticks_contract_mismatch (meta={meta_code}, front={contract})'
    return contract, 'empty_or_no_ticks_in_span'


def process_date(date_str: str, force: bool = False):
    """Process one date and write scratch/pull_stack/<date>.parquet. Returns status dict."""
    d = datetime.date.fromisoformat(date_str)
    if SEALED_START <= d <= SEALED_END:
        raise ValueError(f'Refusing sealed-window date {date_str}')

    os.makedirs(OUT_DIR, exist_ok=True)
    out_path = os.path.join(OUT_DIR, f'{date_str}.parquet')
    if os.path.exists(out_path) and not force:
        return {'date': date_str, 'status': 'cached'}

    contract = get_front_contract(date_str)
    if contract is None:
        return {'date': date_str, 'status': 'skipped', 'reason': 'no_front_contract'}

    df_info = depth_file_for_contract(date_str, contract)
    if df_info is None:
        return {'date': date_str, 'status': 'skipped', 'contract': contract, 'reason': f'no_matching_depth_file ({contract})'}
    fsize, fpath = df_info
    if fsize < MIN_DEPTH_BYTES:
        return {'date': date_str, 'status': 'skipped', 'contract': contract, 'reason': f'small_depth_file ({fsize}B, {contract})'}

    ticks_today = os.path.join(TICKS_DIR, f'{date_str}.parquet')
    if not os.path.exists(ticks_today):
        return {'date': date_str, 'status': 'skipped', 'contract': contract, 'reason': 'no_ticks_parquet'}

    meta_code = _tick_meta_code(date_str)
    if meta_code != contract:
        return {'date': date_str, 'status': 'skipped', 'contract': contract, 'reason': f'ticks_contract_mismatch (meta={meta_code}, front={contract})'}

    px_scale = detect_price_scale(fpath)
    mm = np.memmap(fpath, dtype=DEPTH_DTYPE, mode='r', offset=64)
    if len(mm) == 0:
        return {'date': date_str, 'status': 'skipped', 'contract': contract, 'reason': 'empty_depth_file'}

    first_unix_us = int(mm['t'][0]) - EPOCH_DIFF_US
    last_unix_us = int(mm['t'][-1]) - EPOCH_DIFF_US
    ticks_tuple = _load_ticks_for_depth_span(date_str, contract, first_unix_us, last_unix_us)
    if ticks_tuple is None:
        return {'date': date_str, 'status': 'skipped', 'contract': contract, 'reason': 'no_ticks_in_span'}

    tr_t, tr_tick, tr_size, tr_side = ticks_tuple

    # Build minute grid covering [floor_min(first_unix_us), floor_min(last_unix_us)]
    min_0 = (first_unix_us // 60_000_000) * 60_000_000
    min_1 = (last_unix_us // 60_000_000) * 60_000_000
    min_starts_us = np.arange(min_0, min_1 + 60_000_000, 60_000_000, dtype=np.int64)

    (
        pb1, pb5, pb10,
        pa1, pa5, pa10,
        bb_end, ba_end,
        n_du, n_tr, nq_vol, n_gaps,
        _ps_b, _ps_a,
    ) = _run_pull_stack_kernel(
        mm['t'],
        mm['cmd'],
        mm['fl'],
        mm['px'],
        mm['q'],
        float(px_scale),
        EPOCH_DIFF_US,
        tr_t,
        tr_tick,
        tr_size,
        tr_side,
        min_starts_us,
        GAP_THRESH_US,
    )

    # Convert minute starts to ET metadata
    ts_et = pd.to_datetime(min_starts_us, unit='us', utc=True).tz_convert(ET)
    et_min = ts_et.hour * 60 + ts_et.minute
    is_rth = (et_min >= 570) & (et_min < 960) & (ts_et.date == d)

    out_df = pd.DataFrame({
        'date': date_str,
        'ts_min_us': min_starts_us,
        'et_dt': ts_et.strftime('%Y-%m-%d %H:%M'),
        'et_min': et_min.astype(np.int16),
        'is_rth': is_rth.astype(bool),
        'pull_bid_1': pb1,
        'pull_bid_5': pb5,
        'pull_bid_10': pb10,
        'pull_ask_1': pa1,
        'pull_ask_5': pa5,
        'pull_ask_10': pa10,
        'best_bid': bb_end,
        'best_ask': ba_end,
        'n_depth_updates': n_du,
        'n_trades': n_tr,
        'nq_volume': nq_vol,
        'n_gaps': n_gaps,
    })

    # Convenience causal rolling sums over prior 5 and prior 2 minutes (strictly inside minute rows)
    out_df['PULL_BID_5'] = out_df['pull_bid_5'].rolling(5, min_periods=5).sum()
    out_df['PULL_ASK_5'] = out_df['pull_ask_5'].rolling(5, min_periods=5).sum()
    out_df['PULL_BID_5_2m'] = out_df['pull_bid_5'].rolling(2, min_periods=2).sum()
    out_df['PULL_ASK_5_2m'] = out_df['pull_ask_5'].rolling(2, min_periods=2).sum()
    out_df['valid'] = (
        (out_df['n_depth_updates'] > 0)
        & np.isfinite(out_df['best_bid'])
        & np.isfinite(out_df['best_ask'])
    )

    tmp_path = out_path + '.tmp.parquet'
    out_df.to_parquet(tmp_path, index=False)
    os.replace(tmp_path, out_path)

    rth_valid = int(out_df.loc[out_df['is_rth'], 'valid'].sum())
    rth_total = int(out_df['is_rth'].sum())
    total_gaps = int(out_df['n_gaps'].sum())
    rth_gaps = int(out_df.loc[out_df['is_rth'], 'n_gaps'].sum())
    return {
        'date': date_str,
        'status': 'ok',
        'contract': contract,
        'file': os.path.basename(fpath),
        'rth_valid': rth_valid,
        'rth_total': rth_total,
        'total_gaps': total_gaps,
        'rth_gaps': rth_gaps,
    }


def run_unit_tests():
    """Synthetic unit tests reproducing Sierra's Pull/Stack doc examples."""
    t0 = 1_700_000_040_000_000  # 40s into a minute
    # Wait: ensure minute starts cleanly at multiple of 60s
    m0 = (t0 // 60_000_000) * 60_000_000
    min_starts = np.array([m0], dtype=np.int64)

    def _run_seq(depth_recs, trades):
        n_d = len(depth_recs)
        d_t = np.array([r[0] + EPOCH_DIFF_US for r in depth_recs], dtype=np.int64)
        d_cmd = np.array([r[1] for r in depth_recs], dtype=np.uint8)
        d_fl = np.array([r[2] for r in depth_recs], dtype=np.uint8)
        d_px = np.array([r[3] for r in depth_recs], dtype=np.float32)
        d_q = np.array([r[4] for r in depth_recs], dtype=np.uint32)
        if trades:
            tr_t = np.array([t[0] for t in trades], dtype=np.int64)
            tr_tick = np.array([int(round(t[1] * TICK_SCALE)) for t in trades], dtype=np.int64)
            tr_size = np.array([t[2] for t in trades], dtype=np.int32)
            tr_side = np.array([t[3] for t in trades], dtype=np.int8)
        else:
            tr_t = np.zeros(0, dtype=np.int64)
            tr_tick = np.zeros(0, dtype=np.int64)
            tr_size = np.zeros(0, dtype=np.int32)
            tr_side = np.zeros(0, dtype=np.int8)
        return _run_pull_stack_kernel(
            d_t, d_cmd, d_fl, d_px, d_q, 1.0, EPOCH_DIFF_US,
            tr_t, tr_tick, tr_size, tr_side, min_starts, GAP_THRESH_US,
        )

    # Test 1: 100 -> 50 = -50
    snap = [
        (m0 + 1_000, CLEAR_BOOK, 0, 0.0, 0),
        (m0 + 1_000, ADD_BID, 0, 20000.00, 100),
        (m0 + 1_000, ADD_ASK, FLAG_END_OF_BATCH, 20000.25, 100),
        (m0 + 2_000, MODIFY_BID, 0, 20000.00, 50),
    ]
    res1 = _run_seq(snap, [])
    pb1, pb5, pb10, pa1, pa5, pa10, bb, ba, *_rest, ps_b, ps_a = res1
    assert pb1[0] == -50 and ps_b[int(20000.0 * 4)] == -50, f'Test 1 failed: pb1={pb1[0]}'
    print('PASS Test 1 (100 -> 50 = -50): pull_bid_1 =', pb1[0], 'ps_bids[20000.00] =', ps_b[int(20000.0 * 4)])

    # Test 2: 50 -> 40 with a trade of 5 at that price = -5
    seq2 = snap + [
        (m0 + 3_000, MODIFY_BID, 0, 20000.00, 40),
    ]
    tr2 = [(m0 + 2_500, 20000.00, 5, -1)]
    res2 = _run_seq(seq2, tr2)
    pb1_2, *_, ps_b2, _ = res2
    assert pb1_2[0] == -55 and ps_b2[int(20000.0 * 4)] == -55, f'Test 2 failed: pb1={pb1_2[0]}'
    # Check incremental delta from Test 1 (-50) to Test 2 (-55) is -5
    assert pb1_2[0] - pb1[0] == -5
    print('PASS Test 2 (50 -> 40 with trade 5 = -5): delta =', pb1_2[0] - pb1[0], 'cumulative =', pb1_2[0])

    # Test 3: best-bid change resets the best level
    seq3 = snap + [
        (m0 + 3_000, ADD_BID, 0, 20000.25, 25),  # new best bid -> resets 20000.25 to 0
    ]
    res3 = _run_seq(seq3, [])
    pb1_3, *_, ps_b3, _ = res3
    assert ps_b3[int(20000.25 * 4)] == 0 and pb1_3[0] == -50, f'Test 3 failed: ps={ps_b3[int(20000.25 * 4)]}, pb1={pb1_3[0]}'
    print('PASS Test 3 (best-bid change resets best level): ps_bids[20000.25] =', ps_b3[int(20000.25 * 4)], 'pull_bid_1 =', pb1_3[0])

    # Test 4: reconnect (gap > 5s) resets all
    seq4 = snap + [
        (m0 + 10_000_000, CLEAR_BOOK, 0, 0.0, 0),  # 10s gap > 5s
        (m0 + 10_000_000, ADD_BID, 0, 20000.00, 80),
        (m0 + 10_000_000, ADD_ASK, FLAG_END_OF_BATCH, 20000.25, 80),
    ]
    res4 = _run_seq(seq4, [])
    pb1_4, *_, n_gaps4, ps_b4, ps_a4 = res4
    assert n_gaps4[0] == 1 and len(ps_b4) == 0 and len(ps_a4) == 0, f'Test 4 failed: gaps={n_gaps4[0]}, len(ps_b)={len(ps_b4)}'
    print('PASS Test 4 (reconnect >5s resets all): n_gaps =', n_gaps4[0], 'len(ps_bids) =', len(ps_b4), 'len(ps_asks) =', len(ps_a4))


def run_book_validation():
    """Run reconstruct_and_validate's existing checks on 2 real dates."""
    from reconstruct_and_validate import validate_day
    import json
    for contract, ds in [('NQU6.CME', '2026-09-01'), ('NQU6.CME', '2026-09-02')]:
        res = validate_day(contract, ds)
        out = {k: v for k, v in res.items() if k != 'offset_by_aggressor_side'}
        print(json.dumps(out))


def _compute_inside_stats(df: pd.DataFrame, st: pd.DataFrame):
    """Compute RTH and Globex close-inside-[best_bid-0.25, best_ask+0.25] shares."""
    valid_df = df[df['valid']].copy()
    m = valid_df.merge(st[['ts_min_us', 'close']], on='ts_min_us', how='inner')
    m['inside'] = (m['close'] >= m['best_bid'] - INSIDE_TOL) & (m['close'] <= m['best_ask'] + INSIDE_TOL)
    rth_m = m[m['is_rth']]
    gbx_m = m[~m['is_rth']]
    rth_n = int(len(rth_m))
    gbx_n = int(len(gbx_m))
    rth_share = float(rth_m['inside'].mean()) if rth_n > 0 else 0.0
    gbx_share = float(gbx_m['inside'].mean()) if gbx_n > 0 else float('nan')
    return rth_share, rth_n, gbx_share, gbx_n, rth_m


def _explain_low_inside(df: pd.DataFrame, rth_m: pd.DataFrame, rth_share: float, rth_n: int):
    """Build a concise diagnostic reason for RTH inside_share < 0.90."""
    reasons = []
    rth_all = df[df['is_rth']]
    if rth_n == 0:
        return 'no_valid_rth_minutes'
    if rth_n < 380:
        first_et = rth_m['et_dt'].iloc[0][-5:] if len(rth_m) else '?'
        last_et = rth_m['et_dt'].iloc[-1][-5:] if len(rth_m) else '?'
        reasons.append(f'partial_rth ({rth_n}/390 valid, {first_et}-{last_et})')
    rth_gaps = int(rth_all['n_gaps'].sum()) if len(rth_all) else 0
    if rth_gaps > 0:
        reasons.append(f'rth_gaps={rth_gaps}')
    spread_med = float((rth_m['best_ask'] - rth_m['best_bid']).median())
    out = rth_m[~rth_m['inside']]
    if len(out):
        dist = np.minimum((out['close'] - out['best_ask']).abs(), (out['close'] - out['best_bid']).abs())
        dist_med = float(dist.median())
        reasons.append(f'med_spread={spread_med:.2f}pt, out_med_dist={dist_med:.2f}pt')
    return '; '.join(reasons) if reasons else f'inside={rth_share:.3f}'


def audit_and_build_manifest(start_date: str, end_date: str):
    """Audit all dates in [start_date, end_date], exclude <0.80, write scratch/pull_stack/manifest.csv."""
    st = _get_stitched()
    d = datetime.date.fromisoformat(start_date)
    end = datetime.date.fromisoformat(end_date)
    rows = []
    flagged = []
    excluded = []

    print(f'=== PER-DATE AUDIT ({start_date} .. {end_date}) ===')
    print(f'{"Date":<12} {"Contract":<8} {"RTH_in":>7} {"RTH_N":>6} {"Gbx_in":>7} {"Gbx_N":>6} {"Status":<10} {"Note"}')

    while d <= end:
        ds = d.isoformat()
        p = os.path.join(OUT_DIR, f'{ds}.parquet')
        if os.path.exists(p):
            df = pd.read_parquet(p)
            contract = get_front_contract(ds) or _tick_meta_code(ds) or ''
            rth_share, rth_n, gbx_share, gbx_n, rth_m = _compute_inside_stats(df, st)
            if rth_n == 0 or rth_share < EXCLUDE_INSIDE_THRESH:
                status = 'excluded'
                reason = _explain_low_inside(df, rth_m, rth_share, rth_n)
                os.remove(p)
                excluded.append((ds, contract, rth_share, rth_n, reason))
            elif rth_share < FLAG_INSIDE_THRESH:
                status = 'ok'
                reason = 'flagged_lt_0.90: ' + _explain_low_inside(df, rth_m, rth_share, rth_n)
                flagged.append((ds, contract, rth_share, rth_n, reason))
            else:
                status = 'ok'
                reason = ''
            gbx_str = f'{gbx_share:7.3f}' if np.isfinite(gbx_share) else '    nan'
            print(f'{ds:<12} {contract:<8} {rth_share:7.3f} {rth_n:6d} {gbx_str} {gbx_n:6d} {status:<10} {reason}')
            rows.append({
                'date': ds,
                'contract': contract,
                'inside_share': round(rth_share, 6),
                'n_valid_minutes': rth_n,
                'status': status,
                'reason': reason,
                'globex_inside_share': round(gbx_share, 6) if np.isfinite(gbx_share) else np.nan,
                'globex_valid_minutes': gbx_n,
            })
        else:
            if d.weekday() < 5:
                contract, reason = _skip_reason(ds)
                print(f'{ds:<12} {str(contract or ""):<8}     nan      0     nan      0 {"skipped":<10} {reason}')
                rows.append({
                    'date': ds,
                    'contract': contract or '',
                    'inside_share': np.nan,
                    'n_valid_minutes': 0,
                    'status': 'skipped',
                    'reason': reason,
                    'globex_inside_share': np.nan,
                    'globex_valid_minutes': 0,
                })
        d += datetime.timedelta(days=1)

    manifest_path = os.path.join(OUT_DIR, 'manifest.csv')
    pd.DataFrame(rows).to_csv(manifest_path, index=False)
    print(f'\nWrote manifest: {manifest_path} ({len(rows)} weekday/processed rows)')
    print(f'Included (ok): {sum(1 for r in rows if r["status"] == "ok")}')
    print(f'Flagged (<{FLAG_INSIDE_THRESH:.2f}): {len(flagged)}')
    for item in flagged:
        print('  FLAG:', item)
    print(f'Excluded (<{EXCLUDE_INSIDE_THRESH:.2f}): {len(excluded)}')
    for item in excluded:
        print('  EXCL:', item)


def run_summary(start_date: str, end_date: str):
    """Print coverage table and outcome-blind summaries (30-min ET buckets & ACT vs NQ volume)."""
    d = datetime.date.fromisoformat(start_date)
    end = datetime.date.fromisoformat(end_date)
    dfs = []
    skipped = []
    processed = 0
    manifest_p = os.path.join(OUT_DIR, 'manifest.csv')
    manifest_map = {}
    if os.path.exists(manifest_p):
        mdf = pd.read_csv(manifest_p)
        manifest_map = {row['date']: row for _, row in mdf.iterrows()}

    while d <= end:
        ds = d.isoformat()
        p = os.path.join(OUT_DIR, f'{ds}.parquet')
        if os.path.exists(p):
            df = pd.read_parquet(p)
            dfs.append(df)
            processed += 1
        else:
            if ds in manifest_map:
                row = manifest_map[ds]
                reason = f'{row["status"]}: {row["reason"]}'
            else:
                _, reason = _skip_reason(ds)
            skipped.append((ds, reason))
        d += datetime.timedelta(days=1)

    if not dfs:
        print('No parquet files found in', OUT_DIR)
        return

    all_df = pd.concat(dfs, ignore_index=True)
    rth = all_df[all_df['is_rth'] & all_df['valid']].copy()
    globex = all_df[(~all_df['is_rth']) & all_df['valid']].copy()

    print(f'=== COVERAGE SUMMARY ({start_date} .. {end_date}) ===')
    print(f'Dates processed: {processed}')
    print(f'Dates skipped: {len(skipped)} (weekdays only: {sum(1 for ds, _ in skipped if datetime.date.fromisoformat(ds).weekday() < 5)})')
    for ds, rsn in skipped:
        if datetime.date.fromisoformat(ds).weekday() < 5:
            print(f'  weekday skipped {ds}: {rsn}')
    print(f'RTH valid minutes: {len(rth)} / {int(all_df["is_rth"].sum())} (mean {len(rth)/processed:.1f}/date)')
    print(f'Globex valid minutes: {len(globex)}')
    print(f'Total depth gaps (>5s): {int(all_df["n_gaps"].sum())} (RTH: {int(all_df.loc[all_df["is_rth"], "n_gaps"].sum())})')

    # Outcome-blind summaries on RTH rows with valid 5m rolled features
    r5 = rth.dropna(subset=['PULL_BID_5', 'PULL_ASK_5']).copy()
    r5['IMB'] = r5['PULL_BID_5'] - r5['PULL_ASK_5']
    r5['ACT'] = r5['PULL_BID_5'].abs() + r5['PULL_ASK_5'].abs()
    r5['bucket_30m'] = (r5['et_min'] // 30) * 30

    print('\n=== 30-MIN ET BUCKET DISTRIBUTION (RTH, outcome-blind) ===')
    print(f'{"Bucket":>8} {"N":>6} {"PULL_BID_5 med (IQR)":>24} {"PULL_ASK_5 med (IQR)":>24} {"IMB med (IQR)":>20} {"ACT med (IQR)":>20}')
    for b, grp in r5.groupby('bucket_30m'):
        hh, mm = divmod(int(b), 60)
        lbl = f'{hh:02d}:{mm:02d}'
        def _fmt(s):
            q25, q50, q75 = s.quantile([0.25, 0.50, 0.75])
            return f'{q50:7.0f} ({q75-q25:6.0f})'
        print(f'{lbl:>8} {len(grp):6d} {_fmt(grp["PULL_BID_5"]):>24} {_fmt(grp["PULL_ASK_5"]):>24} {_fmt(grp["IMB"]):>20} {_fmt(grp["ACT"]):>20}')

    # Correlation of ACT with NQ volume per minute (RTH, and per-minute |pull_bid_5|+|pull_ask_5| vs nq_volume)
    r5['act_1m'] = r5['pull_bid_5'].abs() + r5['pull_ask_5'].abs()
    r5['vol_5m'] = rth.groupby('date')['nq_volume'].rolling(5, min_periods=5).sum().reset_index(level=0, drop=True).reindex(r5.index)
    corr_5m_1m = r5['ACT'].corr(r5['nq_volume'])
    corr_5m_5m = r5['ACT'].corr(r5['vol_5m'])
    corr_1m_1m = r5['act_1m'].corr(r5['nq_volume'])
    print('\n=== CORRELATION ACT vs NQ VOLUME (RTH, outcome-blind) ===')
    print(f'corr(ACT_5m, nq_volume_1m) = {corr_5m_1m:.4f} (N={len(r5)})')
    print(f'corr(ACT_5m, nq_volume_5m) = {corr_5m_5m:.4f} (N={r5["vol_5m"].notna().sum()})')
    print(f'corr(act_1m, nq_volume_1m) = {corr_1m_1m:.4f} (N={len(r5)})')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--start-date', default='2026-06-15')
    ap.add_argument('--end-date', default='2026-12-02')
    ap.add_argument('--date', default=None)
    ap.add_argument('--force', action='store_true')
    ap.add_argument('--unit-test', action='store_true')
    ap.add_argument('--validate-book', action='store_true')
    ap.add_argument('--audit', action='store_true')
    ap.add_argument('--summary', action='store_true')
    args = ap.parse_args()

    if args.unit_test:
        run_unit_tests()
        return
    if args.validate_book:
        run_book_validation()
        return
    if args.audit:
        audit_and_build_manifest(args.start_date, args.end_date)
        return
    if args.summary:
        run_summary(args.start_date, args.end_date)
        return

    if args.date:
        print(process_date(args.date, force=args.force), flush=True)
        return

    d = datetime.date.fromisoformat(args.start_date)
    end = datetime.date.fromisoformat(args.end_date)
    while d <= end:
        res = process_date(d.isoformat(), force=args.force)
        print(res, flush=True)
        d += datetime.timedelta(days=1)


if __name__ == '__main__':
    main()
