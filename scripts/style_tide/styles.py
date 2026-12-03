"""Six mechanical intraday styles for the Style Tide premise test (row 256 / mining C4).

Prereg: docs/STYLE_TIDE_PREMISE_PREREG_20261202.md (section 2).
Conventions:
- Bars are stamped at their start (cv-118). Signal bar i closes at ts[i] + 60s; entry is at bar i+1 OPEN.
- One position per (style, session) at a time.
- Gross returns in ADR20 units: direction * (exit_price - entry_price) / adr20.
- RTH: 09:30-15:59 ET (m in 570..959). GLOBEX: 18:00-09:29 ET (m >= 1080 or m < 570).
- Styles:
  RTH:    S1, S2, S3, S4, S5, S6
  GLOBEX: S1, S2, S4
"""
from __future__ import annotations

import os
import numpy as np
import pandas as pd

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
SM_DIR = os.path.join(ROOT_DIR, 'scratch', 'stat_model')

RTH_STYLES = ('S1', 'S2', 'S3', 'S4', 'S5', 'S6')
GLOBEX_STYLES = ('S1', 'S2', 'S4')
ALL_ROOTS = ('NQ', 'ES', 'RTY')

DEFAULT_DATE_FROM = '2016-09-01'
DEFAULT_DATE_TO = '2022-12-31'
SEALED_FROM = '2025-05-17'
SEALED_TO = '2026-06-14'


def validate_date_window(date_from: str, date_to: str) -> None:
    """Enforce prereg date bounds: never 2023+ or the sealed window."""
    if date_to > DEFAULT_DATE_TO:
        raise ValueError(f'date_to={date_to} exceeds pre-2023 prereg cap {DEFAULT_DATE_TO}')
    if not (date_to < SEALED_FROM or date_from > SEALED_TO):
        raise ValueError(f'date window [{date_from}, {date_to}] overlaps sealed window [{SEALED_FROM}, {SEALED_TO}]')


def adr20_by_session(st: pd.DataFrame) -> pd.Series:
    """Causal 20-session rolling average daily range, matching scripts/stat_model/events.py."""
    rng = st.groupby('trade_date').agg(h=('high', 'max'), l=('low', 'min'))
    return (rng.h - rng.l).shift(1).rolling(20, min_periods=20).mean().rename('adr20')


def load_root_bars(
    root: str,
    date_from: str = DEFAULT_DATE_FROM,
    date_to: str = DEFAULT_DATE_TO,
) -> pd.DataFrame:
    """Load stitched 1m bars for one root with causal ADR20 and ET session tags."""
    validate_date_window(date_from, date_to)
    path = os.path.join(SM_DIR, f'stitched_1m_{root}.parquet')
    cols = ['open', 'high', 'low', 'close', 'volume', 'trade_date', 'contract', 'roll']
    st = pd.read_parquet(path, columns=cols)
    st = st[(st['trade_date'] >= date_from) & (st['trade_date'] <= date_to)].copy()
    adr = adr20_by_session(st)
    st = st.join(adr, on='trade_date')
    st = st[st['adr20'].notna() & (st['adr20'] > 0)].copy()

    et = st.index.tz_convert('America/New_York')
    m = (et.hour * 60 + et.minute).to_numpy(dtype=np.int16)
    st['et_min'] = m
    st['session'] = np.where(
        (m >= 570) & (m < 960),
        'RTH',
        np.where((m >= 1080) | (m < 570), 'GLOBEX', 'POST'),
    )
    return st


def _can_enter_next(i: int, n: int, contract: np.ndarray, roll: np.ndarray) -> bool:
    if i + 1 >= n:
        return False
    if contract[i + 1] != contract[i]:
        return False
    if roll is not None and roll[i + 1]:
        return False
    return True


def _run_bar_trade_loop(
    o: np.ndarray,
    h: np.ndarray,
    l: np.ndarray,
    c: np.ndarray,
    contract: np.ndarray,
    roll: np.ndarray,
    adr: float,
    signal_fn,
    stop_dist: float | None = None,
    target_dist: float | None = None,
    time_exit_bars: int | None = None,
    vwap: np.ndarray | None = None,
    fixed_stop_px_fn=None,
    fixed_target_px_fn=None,
    time_exit_mask: np.ndarray | None = None,
    max_trades: int | None = None,
    count_only: bool = False,
) -> tuple[int, float]:
    """Generic single-position-at-a-time trade simulator on one session part.

    signal_fn(i) -> 0 (no signal), +1 (long), -1 (short) at close of bar i.
    Entry is ALWAYS at o[i + 1] (next bar open, cv-118).
    """
    n = len(c)
    pos = 0
    entry_idx = -1
    entry_px = 0.0
    stop_px = np.nan
    target_px = np.nan
    entry_contract = None
    n_trades = 0
    tot_ret = 0.0

    for i in range(n):
        # 1. Manage open position on bar i
        if pos != 0:
            if contract[i] != entry_contract:
                # Roll boundary: exit at prior close (bar i-1)
                if not count_only:
                    tot_ret += pos * (c[i - 1] - entry_px) / adr
                pos = 0
            else:
                exited = False
                exit_px = c[i]

                # Check gap past fixed stop/target on entry bar itself
                if i == entry_idx:
                    if fixed_stop_px_fn is not None:
                        if (pos == 1 and o[i] <= stop_px) or (pos == -1 and o[i] >= stop_px):
                            exit_px = o[i]
                            exited = True
                    if not exited and fixed_target_px_fn is not None:
                        if (pos == 1 and o[i] >= target_px) or (pos == -1 and o[i] <= target_px):
                            exit_px = o[i]
                            exited = True

                # Intra-bar stop first (conservative)
                if not exited and np.isfinite(stop_px):
                    if (pos == 1 and l[i] <= stop_px) or (pos == -1 and h[i] >= stop_px):
                        exit_px = stop_px
                        exited = True

                # Target (fixed or dynamic VWAP)
                if not exited:
                    tgt = vwap[i] if vwap is not None else target_px
                    if np.isfinite(tgt):
                        if (pos == 1 and h[i] >= tgt) or (pos == -1 and l[i] <= tgt):
                            exit_px = tgt
                            exited = True

                # Time exit or session-part end
                if not exited:
                    bars_held = i - entry_idx + 1
                    hit_time = (time_exit_bars is not None and bars_held >= time_exit_bars)
                    hit_mask = (time_exit_mask is not None and bool(time_exit_mask[i]))
                    if hit_time or hit_mask or (i == n - 1):
                        exit_px = c[i]
                        exited = True

                if exited:
                    if not count_only:
                        tot_ret += pos * (exit_px - entry_px) / adr
                    pos = 0

        # 2. Check for new signal at close of bar i if flat
        if pos == 0:
            if max_trades is not None and n_trades >= max_trades:
                continue
            sig = signal_fn(i)
            if sig != 0 and _can_enter_next(i, n, contract, roll):
                # Cannot enter on a bar that is already past a time_exit_mask?
                # If time_exit_mask is True at i, we shouldn't enter at i+1 for an expired window.
                if time_exit_mask is not None and bool(time_exit_mask[i]):
                    continue
                pos = sig
                entry_idx = i + 1
                entry_px = float(o[entry_idx])
                entry_contract = contract[entry_idx]
                n_trades += 1
                if fixed_stop_px_fn is not None:
                    stop_px = fixed_stop_px_fn(sig, entry_px)
                elif stop_dist is not None:
                    stop_px = entry_px - sig * stop_dist
                else:
                    stop_px = np.nan

                if fixed_target_px_fn is not None:
                    target_px = fixed_target_px_fn(sig, entry_px)
                elif target_dist is not None:
                    target_px = entry_px + sig * target_dist
                else:
                    target_px = np.nan

    return n_trades, (0.0 if count_only else float(tot_ret))


def _sim_s1(o, h, l, c, ct, roll, adr, count_only=False):
    """S1 fade extension: close beyond prior 60-bar high/low by >= 0.05 ADR20 -> fade."""
    n = len(c)
    if n <= 61:
        return 0, 0.0
    thresh = 0.05 * adr

    def sig(i: int) -> int:
        if i < 60:
            return 0
        hi60 = float(np.max(h[i - 60 : i]))
        lo60 = float(np.min(l[i - 60 : i]))
        if c[i] >= hi60 + thresh:
            return -1
        if c[i] <= lo60 - thresh:
            return 1
        return 0

    return _run_bar_trade_loop(
        o, h, l, c, ct, roll, adr,
        signal_fn=sig,
        stop_dist=0.15 * adr,
        target_dist=0.15 * adr,
        time_exit_bars=30,
        count_only=count_only,
    )


def _sim_s2(o, h, l, c, m, ct, roll, adr, session: str, count_only=False):
    """S2 follow break: first close beyond session part's high/low so far, from 10:30 RTH / 18:30 Globex."""
    n = len(c)
    if n < 2:
        return 0, 0.0
    part_hi = np.empty(n, dtype=float)
    part_lo = np.empty(n, dtype=float)
    cur_hi = -np.inf
    cur_lo = np.inf
    for i in range(n):
        part_hi[i] = cur_hi
        part_lo[i] = cur_lo
        if h[i] > cur_hi:
            cur_hi = h[i]
        if l[i] < cur_lo:
            cur_lo = l[i]

    if session == 'RTH':
        active = m >= 630  # 10:30 ET
    else:
        active = (m >= 1110) | (m < 570)  # 18:30 ET onward

    def sig(i: int) -> int:
        if i == 0 or not active[i]:
            return 0
        if c[i] > part_hi[i]:
            return 1
        if c[i] < part_lo[i]:
            return -1
        return 0

    return _run_bar_trade_loop(
        o, h, l, c, ct, roll, adr,
        signal_fn=sig,
        stop_dist=0.15 * adr,
        target_dist=0.30 * adr,
        time_exit_bars=60,
        max_trades=1,
        count_only=count_only,
    )


def _sim_s3(o, h, l, c, m, ct, roll, adr, count_only=False):
    """S3 opening range follow (RTH): first close beyond 09:30-10:00 range -> follow; exit 12:00."""
    or_mask = (m >= 570) & (m < 600)
    if not np.any(or_mask):
        return 0, 0.0
    or_hi = float(np.max(h[or_mask]))
    or_lo = float(np.min(l[or_mask]))
    exit_mask = m >= 719  # 11:59 bar close = 12:00 ET

    def sig(i: int) -> int:
        if m[i] < 600 or m[i] >= 719:
            return 0
        if c[i] > or_hi:
            return 1
        if c[i] < or_lo:
            return -1
        return 0

    def stop_fn(side: int, entry_px: float) -> float:
        if side == 1:
            return max(or_lo, entry_px - 0.20 * adr)
        return min(or_hi, entry_px + 0.20 * adr)

    return _run_bar_trade_loop(
        o, h, l, c, ct, roll, adr,
        signal_fn=sig,
        fixed_stop_px_fn=stop_fn,
        time_exit_mask=exit_mask,
        max_trades=1,
        count_only=count_only,
    )


def _sim_s4(o, h, l, c, v, ct, roll, adr, count_only=False):
    """S4 VWAP reversion: close >= 0.25 ADR20 from session-part VWAP -> fade toward VWAP."""
    tp = (h + l + c) / 3.0
    cum_v = np.cumsum(v.astype(float))
    cum_pv = np.cumsum(tp * v.astype(float))
    vwap = np.where(cum_v > 0, cum_pv / np.where(cum_v > 0, cum_v, 1.0), np.nan)
    thresh = 0.25 * adr

    def sig(i: int) -> int:
        vw = vwap[i]
        if not np.isfinite(vw):
            return 0
        if c[i] >= vw + thresh:
            return -1
        if c[i] <= vw - thresh:
            return 1
        return 0

    return _run_bar_trade_loop(
        o, h, l, c, ct, roll, adr,
        signal_fn=sig,
        stop_dist=0.15 * adr,
        vwap=vwap,
        time_exit_bars=60,
        count_only=count_only,
    )


def _sim_s5(o, h, l, c, m, ct, roll, adr, prior_rth_close: float | None, prior_rth_contract, count_only=False):
    """S5 gap fade (RTH): at 09:31, if |open - prior RTH close| >= 0.10 ADR20, fade toward prior close."""
    if prior_rth_close is None or not np.isfinite(prior_rth_close):
        return 0, 0.0
    idx_0930 = np.where(m == 570)[0]
    if len(idx_0930) == 0:
        return 0, 0.0
    i0 = int(idx_0930[0])
    if prior_rth_contract is not None and ct[i0] != prior_rth_contract:
        return 0, 0.0
    rth_open = float(o[i0])
    gap = rth_open - prior_rth_close
    if abs(gap) < 0.10 * adr:
        return 0, 0.0

    exit_mask = m >= 659  # 10:59 bar close = 11:00 ET

    def sig(i: int) -> int:
        if i != i0:
            return 0
        return -1 if gap > 0 else 1

    def stop_fn(side: int, _entry_px: float) -> float:
        return rth_open + 0.15 * adr if side == -1 else rth_open - 0.15 * adr

    def tgt_fn(_side: int, _entry_px: float) -> float:
        return float(prior_rth_close)

    return _run_bar_trade_loop(
        o, h, l, c, ct, roll, adr,
        signal_fn=sig,
        fixed_stop_px_fn=stop_fn,
        fixed_target_px_fn=tgt_fn,
        time_exit_mask=exit_mask,
        max_trades=1,
        count_only=count_only,
    )


def _sim_s6(o, h, l, c, m, ct, roll, adr, count_only=False):
    """S6 close momentum (RTH): at 15:30 follow sign of 09:30-15:30 return; exit 16:00."""
    idx_0930 = np.where(m == 570)[0]
    idx_1529 = np.where(m == 929)[0]
    if len(idx_0930) == 0 or len(idx_1529) == 0:
        return 0, 0.0
    i0 = int(idx_0930[0])
    i_sig = int(idx_1529[0])
    if i_sig <= i0:
        return 0, 0.0
    rth_open = float(o[i0])
    ret_day = float(c[i_sig]) - rth_open
    if ret_day == 0.0:
        return 0, 0.0
    exit_mask = m >= 959  # 15:59 bar close = 16:00 ET

    def sig(i: int) -> int:
        if i != i_sig:
            return 0
        return 1 if ret_day > 0 else -1

    return _run_bar_trade_loop(
        o, h, l, c, ct, roll, adr,
        signal_fn=sig,
        time_exit_mask=exit_mask,
        max_trades=1,
        count_only=count_only,
    )


def compute_styles_for_bars(
    df: pd.DataFrame,
    root: str,
    count_only: bool = False,
) -> pd.DataFrame:
    """Compute daily style returns (or trade counts only when count_only=True) for one root.

    Required columns in df: open, high, low, close, volume, trade_date, contract, roll, adr20, et_min, session.
    Returns DataFrame with columns:
      If count_only=True:  [trade_date, root, session, style, n_trades]
      If count_only=False: [trade_date, root, session, style, n_trades, has_trade, ret_adr, mkt_ret_adr]
    """
    rows = []
    prior_rth_close = None
    prior_rth_contract = None

    for td, day_df in df.groupby('trade_date', sort=True):
        adr = float(day_df['adr20'].iloc[0])
        if not np.isfinite(adr) or adr <= 0:
            continue

        rth_df = day_df[day_df['session'] == 'RTH']
        glx_df = day_df[day_df['session'] == 'GLOBEX']

        # Market return (RTH open-to-close in ADR20 units), omitted in count_only mode
        mkt_ret = np.nan
        if len(rth_df) > 0:
            rth_o = rth_df['open'].to_numpy(dtype=float)
            rth_h = rth_df['high'].to_numpy(dtype=float)
            rth_l = rth_df['low'].to_numpy(dtype=float)
            rth_c = rth_df['close'].to_numpy(dtype=float)
            rth_v = rth_df['volume'].to_numpy(dtype=float)
            rth_m = rth_df['et_min'].to_numpy(dtype=np.int16)
            rth_ct = rth_df['contract'].to_numpy(dtype=object)
            rth_rl = rth_df['roll'].to_numpy(dtype=bool)

            if not count_only:
                mkt_ret = float((rth_c[-1] - rth_o[0]) / adr)

            rth_res = {
                'S1': _sim_s1(rth_o, rth_h, rth_l, rth_c, rth_ct, rth_rl, adr, count_only),
                'S2': _sim_s2(rth_o, rth_h, rth_l, rth_c, rth_m, rth_ct, rth_rl, adr, 'RTH', count_only),
                'S3': _sim_s3(rth_o, rth_h, rth_l, rth_c, rth_m, rth_ct, rth_rl, adr, count_only),
                'S4': _sim_s4(rth_o, rth_h, rth_l, rth_c, rth_v, rth_ct, rth_rl, adr, count_only),
                'S5': _sim_s5(rth_o, rth_h, rth_l, rth_c, rth_m, rth_ct, rth_rl, adr, prior_rth_close, prior_rth_contract, count_only),
                'S6': _sim_s6(rth_o, rth_h, rth_l, rth_c, rth_m, rth_ct, rth_rl, adr, count_only),
            }
            for st_name, (nt, ret) in rth_res.items():
                if count_only:
                    rows.append((td, root, 'RTH', st_name, nt))
                else:
                    rows.append((td, root, 'RTH', st_name, nt, nt > 0, ret, mkt_ret))

            prior_rth_close = float(rth_c[-1])
            prior_rth_contract = rth_ct[-1]

        if len(glx_df) > 0:
            glx_o = glx_df['open'].to_numpy(dtype=float)
            glx_h = glx_df['high'].to_numpy(dtype=float)
            glx_l = glx_df['low'].to_numpy(dtype=float)
            glx_c = glx_df['close'].to_numpy(dtype=float)
            glx_v = glx_df['volume'].to_numpy(dtype=float)
            glx_m = glx_df['et_min'].to_numpy(dtype=np.int16)
            glx_ct = glx_df['contract'].to_numpy(dtype=object)
            glx_rl = glx_df['roll'].to_numpy(dtype=bool)

            glx_res = {
                'S1': _sim_s1(glx_o, glx_h, glx_l, glx_c, glx_ct, glx_rl, adr, count_only),
                'S2': _sim_s2(glx_o, glx_h, glx_l, glx_c, glx_m, glx_ct, glx_rl, adr, 'GLOBEX', count_only),
                'S4': _sim_s4(glx_o, glx_h, glx_l, glx_c, glx_v, glx_ct, glx_rl, adr, count_only),
            }
            for st_name, (nt, ret) in glx_res.items():
                if count_only:
                    rows.append((td, root, 'GLOBEX', st_name, nt))
                else:
                    rows.append((td, root, 'GLOBEX', st_name, nt, nt > 0, ret, mkt_ret))

    if count_only:
        return pd.DataFrame(rows, columns=['trade_date', 'root', 'session', 'style', 'n_trades'])
    return pd.DataFrame(rows, columns=['trade_date', 'root', 'session', 'style', 'n_trades', 'has_trade', 'ret_adr', 'mkt_ret_adr'])
