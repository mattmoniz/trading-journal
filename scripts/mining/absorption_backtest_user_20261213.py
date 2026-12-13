"""
Causal Institutional Absorption Backtest & Ablation Suite
Dependencies: numpy, pandas

Usage:
  python absorption_backtest.py --csv path/to/bars.csv
  python absorption_backtest.py --demo
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd


# =============================================================================
# 1. Pre-Registered Frozen Configuration
# =============================================================================

@dataclass(frozen=True)
class Config:
    # Causal rolling windows
    lookback_w: int = 100
    atr_len: int = 14
    swing_k: int = 5
    max_swl_keep: int = 12          # Keep most recent active unbroken swing lows

    # Frozen Stage 2-4 thresholds
    beta_max: float = 1.0           # Max sweep depth in ATR
    theta_eff: float = 1.5          # Min selling effort (x median |delta|)
    theta_abs: float = 2.5          # Min absorption score (effort / max(0.25, down_disp))
    m1_bars: int = 3                # Max bars after sweep for absorption
    theta_init: float = 0.75        # Min positive delta flip (x median |delta|)
    m2_bars: int = 4                # Max bars after absorption for initiative lift
    use_vol_spike_filter: bool = False  # Set True for time bars; False for fixed-volume bars
    vol_spike_mult: float = 1.5
    use_vwap_level: bool = True
    vwap_cooldown_bars: int = 20

    # Location placebo distance (in ATR)
    placebo_min_dist_atr: float = 1.5

    # Risk, fills, and instrument spec (MNQ defaults; change point_value=20.0 for NQ)
    tick_size: float = 0.25
    point_value: float = 2.0
    slippage_ticks: int = 1
    commission_rt: float = 1.24     # Round-trip commission per contract ($)
    stop_buffer_atr: float = 0.25
    min_stop_pts: float = 2.0
    max_stop_pts: float = 40.0
    rr_target: float = 1.5
    entry_mode: str = "market"      # "market" or "passive_retest"
    passive_ttl_bars: int = 3

    # Session filter (America/New_York)
    rth_entries_only: bool = True
    entry_start_min: int = 9 * 60 + 30    # 09:30 ET
    entry_cutoff_min: int = 16 * 60 + 15  # 16:15 ET
    flat_close_min: int = 16 * 60 + 45    # 16:45 ET

    # Bootstrap
    n_bootstrap: int = 5000
    seed: int = 42


# =============================================================================
# 2. Data Loading & Causal Feature Construction
# =============================================================================

def load_bars(csv_path: str, tz: str = "America/New_York") -> pd.DataFrame:
    """
    Expected columns (case-insensitive):
      timestamp, open, high, low, close, volume
      plus either (ask_volume, bid_volume) or delta.
    """
    df = pd.read_csv(csv_path)
    df.columns = [c.strip().lower() for c in df.columns]

    ts = pd.to_datetime(df["timestamp"], utc=False)
    if ts.dt.tz is None:
        ts = ts.dt.tz_localize(tz, ambiguous="infer", nonexistent="shift_forward")
    else:
        ts = ts.dt.tz_convert(tz)
    df["timestamp"] = ts
    df = df.sort_values("timestamp").reset_index(drop=True)

    if "delta" not in df.columns:
        if {"ask_volume", "bid_volume"}.issubset(df.columns):
            df["delta"] = df["ask_volume"].astype(float) - df["bid_volume"].astype(float)
        else:
            raise ValueError("CSV must contain 'delta' or both 'ask_volume' and 'bid_volume'.")

    for col in ("open", "high", "low", "close", "volume", "delta"):
        df[col] = df[col].astype(float)

    return df


def prepare_causal_arrays(df: pd.DataFrame, cfg: Config) -> Dict[str, np.ndarray]:
    """Compute strictly causal features shifted to t-1 where used as thresholds."""
    ts = df["timestamp"]
    # CME Globex trading date: 18:00 ET belongs to the next calendar day's session
    trading_day = (ts + pd.Timedelta(hours=6)).dt.date.to_numpy()
    minutes_et = (ts.dt.hour * 60 + ts.dt.minute).to_numpy(dtype=np.int32)

    o = df["open"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    v = df["volume"].to_numpy(dtype=np.float64)
    d = df["delta"].to_numpy(dtype=np.float64)

    # True Range & causal ATR(t-1)
    prev_c = np.roll(c, 1)
    prev_c[0] = c[0]
    tr = np.maximum(h - l, np.maximum(np.abs(h - prev_c), np.abs(l - prev_c)))
    atr_prev = pd.Series(tr).rolling(cfg.atr_len, min_periods=cfg.atr_len).mean().shift(1).to_numpy()

    # Trailing median |delta|(t-1) and volume(t-1)
    med_abs_d_prev = (
        pd.Series(np.abs(d))
        .rolling(cfg.lookback_w, min_periods=cfg.lookback_w)
        .median()
        .shift(1)
        .to_numpy()
    )
    med_vol_prev = (
        pd.Series(v)
        .rolling(cfg.lookback_w, min_periods=cfg.lookback_w)
        .median()
        .shift(1)
        .to_numpy()
    )

    # Effort, DownDisp, AbsScore (all strictly causal at bar t close)
    effort = np.maximum(0.0, -d) / np.maximum(1.0, med_abs_d_prev)
    down_disp = np.maximum(0.0, o - c) / np.where(atr_prev > 0, atr_prev, np.nan)
    abs_score = effort / np.maximum(0.25, down_disp)

    # Causal session VWAP(t-1) reset at each CME trading day
    tp = (h + l + c) / 3.0
    vwap_prev = np.full(len(df), np.nan, dtype=np.float64)
    cum_pv = 0.0
    cum_v = 0.0
    for i in range(len(df)):
        if i == 0 or trading_day[i] != trading_day[i - 1]:
            cum_pv = tp[i] * v[i]
            cum_v = v[i]
            vwap_prev[i] = np.nan
        else:
            vwap_prev[i] = cum_pv / cum_v if cum_v > 0 else np.nan
            cum_pv += tp[i] * v[i]
            cum_v += v[i]

    # Precompute causal PDL (prior day RTH low) and ONL (current day overnight low)
    # PDL is locked at prior RTH close; ONL is unlocked strictly at 09:30 ET of current day
    pdl_arr = np.full(len(df), np.nan, dtype=np.float64)
    onl_arr = np.full(len(df), np.nan, dtype=np.float64)

    rth_low_by_day: Dict[object, float] = {}
    on_low_by_day: Dict[object, float] = {}

    unique_days = pd.unique(trading_day)
    for day in unique_days:
        day_mask = trading_day == day
        rth_mask = day_mask & (minutes_et >= 9 * 60 + 30) & (minutes_et < 16 * 60)
        on_mask = day_mask & ((minutes_et >= 18 * 60) | (minutes_et < 9 * 60 + 30))
        if np.any(rth_mask):
            rth_low_by_day[day] = float(np.min(l[rth_mask]))
        if np.any(on_mask):
            on_low_by_day[day] = float(np.min(l[on_mask]))

    prev_rth_low = np.nan
    for day in unique_days:
        day_mask = trading_day == day
        if not np.isnan(prev_rth_low):
            pdl_arr[day_mask] = prev_rth_low
        if day in on_low_by_day:
            # ONL only becomes causally complete at 09:30 ET
            onl_unlock = day_mask & (minutes_et >= 9 * 60 + 30)
            onl_arr[onl_unlock] = on_low_by_day[day]
        if day in rth_low_by_day:
            prev_rth_low = rth_low_by_day[day]

    return {
        "ts": ts.to_numpy(),
        "day": trading_day,
        "min_et": minutes_et,
        "o": o,
        "h": h,
        "l": l,
        "c": c,
        "v": v,
        "d": d,
        "atr_prev": atr_prev,
        "med_d_prev": med_abs_d_prev,
        "med_v_prev": med_vol_prev,
        "effort": effort,
        "abs_score": abs_score,
        "vwap_prev": vwap_prev,
        "pdl": pdl_arr,
        "onl": onl_arr,
    }


# =============================================================================
# 3. State Machine & Backtest Engine
# =============================================================================

@dataclass
class LevelState:
    name: str
    price: float
    is_dynamic: bool = False
    state: str = "IDLE"         # IDLE -> ARMED -> ABSORBED
    t_sw: int = -1
    t_0: int = -1
    c_0: float = np.nan
    s_low: float = np.nan
    breaks_below: int = 0
    retired: bool = False
    cooldown_until: int = -1


@dataclass
class Trade:
    mode: str
    level_name: str
    trading_day: object
    signal_idx: int
    entry_idx: int
    exit_idx: int
    entry_price: float
    stop_price: float
    target_price: float
    exit_price: float
    exit_reason: str
    risk_pts: float
    pnl_pts: float
    pnl_usd: float
    r_mult: float
    mfe_5: float
    mae_5: float
    mfe_15: float
    mae_15: float
    mfe_30: float
    mae_30: float


def compute_mfe_mae(
    entry_idx: int,
    entry_price: float,
    atr_ref: float,
    h: np.ndarray,
    l: np.ndarray,
    day: np.ndarray,
    min_et: np.ndarray,
    flat_close_min: int,
) -> Tuple[float, float, float, float, float, float]:
    """Unconditional forward excursion (in ATR units) clipped at same-session flat close."""
    n = len(h)
    entry_day = day[entry_idx]
    out = []
    for horizon in (5, 15, 30):
        end = min(n, entry_idx + horizon)
        max_h = entry_price
        min_l = entry_price
        for j in range(entry_idx, end):
            if day[j] != entry_day or min_et[j] > flat_close_min:
                break
            if h[j] > max_h:
                max_h = h[j]
            if l[j] < min_l:
                min_l = l[j]
        denom = atr_ref if atr_ref > 0 else 1.0
        out.append((max_h - entry_price) / denom)
        out.append((min_l - entry_price) / denom)
    return tuple(out)  # type: ignore


def run_backtest(data: Dict[str, np.ndarray], cfg: Config, mode: str) -> List[Trade]:
    """
    mode:
      - 'MAIN': Full 4-stage causal strategy (Levels + Sweep + Absorption + Initiative Flip)
      - 'PLACEBO_LOCATION': Stages 3 & 4 fired strictly in mid-range (>= 1.5 ATR from levels)
      - 'CONTROL_DELTA_BLIND': Stages 1 & 2 + bullish reclaim above L (no delta/absorption)
    """
    o, h, l, c, v, d = data["o"], data["h"], data["l"], data["c"], data["v"], data["d"]
    atr_prev = data["atr_prev"]
    med_d_prev = data["med_d_prev"]
    med_v_prev = data["med_v_prev"]
    effort = data["effort"]
    abs_score = data["abs_score"]
    vwap_prev = data["vwap_prev"]
    pdl_arr = data["pdl"]
    onl_arr = data["onl"]
    day = data["day"]
    min_et = data["min_et"]

    n = len(c)
    slip = cfg.slippage_ticks * cfg.tick_size

    trades: List[Trade] = []
    active_levels: List[LevelState] = []
    vwap_level = LevelState(name="VWAP", price=np.nan, is_dynamic=True)

    # Open position & pending passive limit order
    pos: Optional[Dict] = None
    pending_limit: Optional[Dict] = None

    # Tracker for PLACEBO_LOCATION mode
    placebo_state = "IDLE"
    placebo_t0 = -1
    placebo_c0 = np.nan
    placebo_slow = np.nan

    cur_day = None
    added_pdl = False
    added_onl = False

    def in_entry_window(idx: int) -> bool:
        m = min_et[idx]
        if cfg.rth_entries_only:
            return cfg.entry_start_min <= m <= cfg.entry_cutoff_min
        return m <= cfg.entry_cutoff_min or m >= 18 * 60

    def try_schedule_entry(signal_idx: int, level_name: str, level_px: float, s_low: float) -> None:
        nonlocal pos, pending_limit
        if pos is not None or pending_limit is not None:
            return
        if signal_idx + 1 >= n:
            return
        if not in_entry_window(signal_idx + 1):
            return

        atr_val = atr_prev[signal_idx]
        stop_px = s_low - cfg.stop_buffer_atr * atr_val

        if cfg.entry_mode == "market":
            entry_idx = signal_idx + 1
            entry_px = o[entry_idx] + slip
            risk_pts = entry_px - stop_px
            if risk_pts < cfg.min_stop_pts or risk_pts > cfg.max_stop_pts:
                return
            pos = {
                "level_name": level_name,
                "signal_idx": signal_idx,
                "entry_idx": entry_idx,
                "entry_px": entry_px,
                "stop_px": stop_px,
                "target_px": entry_px + cfg.rr_target * risk_pts,
                "risk_pts": risk_pts,
                "atr_ref": atr_val,
            }
        elif cfg.entry_mode == "passive_retest":
            risk_pts = level_px - stop_px
            if risk_pts < cfg.min_stop_pts or risk_pts > cfg.max_stop_pts:
                return
            pending_limit = {
                "level_name": level_name,
                "signal_idx": signal_idx,
                "limit_px": level_px,
                "stop_px": stop_px,
                "target_px": level_px + cfg.rr_target * risk_pts,
                "risk_pts": risk_pts,
                "atr_ref": atr_val,
                "expires_at": signal_idx + cfg.passive_ttl_bars,
            }

    for t in range(n):
        # ------------------------------------------------------------------
        # A. Session rollover housekeeping
        # ------------------------------------------------------------------
        if day[t] != cur_day:
            cur_day = day[t]
            added_pdl = False
            added_onl = False
            # Retire prior-day PDL/ONL; keep recent unbroken SWLs
            active_levels = [lv for lv in active_levels if lv.name == "SWL" and not lv.retired]
            vwap_level = LevelState(name="VWAP", price=np.nan, is_dynamic=True)
            placebo_state = "IDLE"
            pending_limit = None

        # ------------------------------------------------------------------
        # B. Pending passive limit order check (strict trade-through only)
        # ------------------------------------------------------------------
        if pending_limit is not None and pos is None:
            if t > pending_limit["expires_at"] or not in_entry_window(t):
                pending_limit = None
            elif l[t] < pending_limit["limit_px"]:
                # Strict trade-through fill (never on exact touch)
                fill_px = min(o[t], pending_limit["limit_px"])
                pos = {
                    "level_name": pending_limit["level_name"],
                    "signal_idx": pending_limit["signal_idx"],
                    "entry_idx": t,
                    "entry_px": fill_px,
                    "stop_px": pending_limit["stop_px"],
                    "target_px": pending_limit["target_px"],
                    "risk_pts": fill_px - pending_limit["stop_px"],
                    "atr_ref": pending_limit["atr_ref"],
                }
                pending_limit = None

        # ------------------------------------------------------------------
        # C. Manage open position on bar t (conservative stop-first tie-break)
        # ------------------------------------------------------------------
        if pos is not None and t >= pos["entry_idx"]:
            exit_px = None
            exit_reason = ""

            # Gap open check (only on bars after entry bar)
            if t > pos["entry_idx"]:
                if o[t] <= pos["stop_px"]:
                    exit_px = o[t] - slip
                    exit_reason = "STOP_GAP"
                elif o[t] >= pos["target_px"]:
                    exit_px = o[t]
                    exit_reason = "TARGET_GAP"

            if exit_px is None:
                hit_stop = l[t] <= pos["stop_px"]
                hit_target = h[t] >= pos["target_px"]
                if hit_stop:
                    exit_px = pos["stop_px"] - slip
                    exit_reason = "STOP"
                elif hit_target:
                    exit_px = pos["target_px"]
                    exit_reason = "TARGET"
                elif min_et[t] >= cfg.flat_close_min and min_et[t] < 18 * 60:
                    exit_px = c[t] - slip
                    exit_reason = "EOD_FLAT"

            if exit_px is not None:
                pnl_pts = exit_px - pos["entry_px"]
                pnl_usd = pnl_pts * cfg.point_value - cfg.commission_rt
                r_mult = pnl_usd / (pos["risk_pts"] * cfg.point_value) if pos["risk_pts"] > 0 else 0.0
                excursions = compute_mfe_mae(
                    pos["entry_idx"], pos["entry_px"], pos["atr_ref"],
                    h, l, day, min_et, cfg.flat_close_min,
                )
                trades.append(
                    Trade(
                        mode=mode,
                        level_name=pos["level_name"],
                        trading_day=day[pos["entry_idx"]],
                        signal_idx=pos["signal_idx"],
                        entry_idx=pos["entry_idx"],
                        exit_idx=t,
                        entry_price=pos["entry_px"],
                        stop_price=pos["stop_px"],
                        target_price=pos["target_px"],
                        exit_price=exit_px,
                        exit_reason=exit_reason,
                        risk_pts=pos["risk_pts"],
                        pnl_pts=pnl_pts,
                        pnl_usd=pnl_usd,
                        r_mult=r_mult,
                        mfe_5=excursions[0],
                        mae_5=excursions[1],
                        mfe_15=excursions[2],
                        mae_15=excursions[3],
                        mfe_30=excursions[4],
                        mae_30=excursions[5],
                    )
                )
                pos = None

        # ------------------------------------------------------------------
        # D. Stage 1: Causal Level Pool Update
        # ------------------------------------------------------------------
        if not added_pdl and not np.isnan(pdl_arr[t]):
            active_levels.append(LevelState(name="PDL", price=float(pdl_arr[t])))
            added_pdl = True

        if not added_onl and not np.isnan(onl_arr[t]):
            active_levels.append(LevelState(name="ONL", price=float(onl_arr[t])))
            added_onl = True

        # Causal Swing Low confirmed at bar t for candidate bar s = t - k
        if t >= 2 * cfg.swing_k:
            s = t - cfg.swing_k
            win_lows = l[t - 2 * cfg.swing_k : t + 1]
            if l[s] == np.min(win_lows) and l[s] < l[s - 1] and l[s] <= l[s + 1]:
                active_levels.append(LevelState(name="SWL", price=float(l[s])))
                # Cap active SWL count
                swls = [lv for lv in active_levels if lv.name == "SWL" and not lv.retired]
                if len(swls) > cfg.max_swl_keep:
                    swls[0].retired = True

        if cfg.use_vwap_level and not np.isnan(vwap_prev[t]):
            vwap_level.price = float(vwap_prev[t])

        # Skip signal evaluation until baselines are warm
        if np.isnan(atr_prev[t]) or np.isnan(med_d_prev[t]) or atr_prev[t] <= 0:
            continue

        atr_t = atr_prev[t]
        med_d_t = med_d_prev[t]
        eff_t = effort[t]
        abs_t = abs_score[t]
        vol_ok = (not cfg.use_vol_spike_filter) or (v[t] >= cfg.vol_spike_mult * med_v_prev[t])

        # ------------------------------------------------------------------
        # E. Update Level Invalidation & Evaluate Mode Logic
        # ------------------------------------------------------------------
        eval_levels = [lv for lv in active_levels if not lv.retired]
        if cfg.use_vwap_level and not np.isnan(vwap_level.price):
            eval_levels.append(vwap_level)

        # Track structural breakdowns to retire dead static levels
        for lv in eval_levels:
            if not lv.is_dynamic:
                if c[t] < lv.price - cfg.beta_max * atr_t:
                    lv.breaks_below += 1
                    if lv.breaks_below >= 3:
                        lv.retired = True
                else:
                    lv.breaks_below = 0

        if mode == "PLACEBO_LOCATION":
            # Must be strictly mid-range (>= placebo_min_dist_atr from EVERY active level)
            min_dist = min((abs(l[t] - lv.price) for lv in eval_levels), default=np.inf)
            in_mid_range = min_dist >= cfg.placebo_min_dist_atr * atr_t

            if placebo_state == "ABSORBED":
                if t - placebo_t0 > cfg.m2_bars or c[t] < placebo_slow:
                    placebo_state = "IDLE"
                elif d[t] >= cfg.theta_init * med_d_t and c[t] > placebo_c0 and c[t] > o[t]:
                    try_schedule_entry(t, "MID_RANGE", placebo_c0, placebo_slow)
                    placebo_state = "IDLE"

            if placebo_state == "IDLE" and in_mid_range:
                if eff_t >= cfg.theta_eff and abs_t >= cfg.theta_abs:
                    placebo_state = "ABSORBED"
                    placebo_t0 = t
                    placebo_c0 = c[t]
                    placebo_slow = l[t]
            continue

        # MAIN and CONTROL_DELTA_BLIND iterate over causal levels
        for lv in eval_levels:
            if lv.retired or t < lv.cooldown_until:
                continue

            L = lv.price
            floor_px = L - cfg.beta_max * atr_t

            if mode == "CONTROL_DELTA_BLIND":
                if lv.state == "IDLE":
                    if floor_px <= l[t] < L and vol_ok:
                        lv.state = "ARMED"
                        lv.t_sw = t
                        lv.s_low = l[t]
                        if c[t] > L and c[t] > o[t]:
                            try_schedule_entry(t, lv.name, L, lv.s_low)
                            lv.state = "IDLE"
                            if lv.is_dynamic:
                                lv.cooldown_until = t + cfg.vwap_cooldown_bars
                            else:
                                lv.retired = True
                elif lv.state == "ARMED":
                    lv.s_low = min(lv.s_low, l[t])
                    if c[t] < floor_px or (t - lv.t_sw) > (cfg.m1_bars + cfg.m2_bars):
                        lv.state = "IDLE"
                    elif c[t] > L and c[t] > o[t]:
                        try_schedule_entry(t, lv.name, L, lv.s_low)
                        lv.state = "IDLE"
                        if lv.is_dynamic:
                            lv.cooldown_until = t + cfg.vwap_cooldown_bars
                        else:
                            lv.retired = True
                continue

            # ------------------ MAIN 4-STAGE STATE MACHINE ------------------
            if lv.state == "IDLE":
                # Stage 2: Bounded sweep
                if floor_px <= l[t] < L and vol_ok:
                    lv.state = "ARMED"
                    lv.t_sw = t
                    lv.s_low = l[t]
                    # Allow sweep bar itself to satisfy Stage 3
                    if eff_t >= cfg.theta_eff and abs_t >= cfg.theta_abs and c[t] >= floor_px:
                        lv.state = "ABSORBED"
                        lv.t_0 = t
                        lv.c_0 = c[t]

            elif lv.state == "ARMED":
                lv.s_low = min(lv.s_low, l[t])
                if c[t] < floor_px or (t - lv.t_sw) > cfg.m1_bars:
                    lv.state = "IDLE"
                elif eff_t >= cfg.theta_eff and abs_t >= cfg.theta_abs:
                    lv.state = "ABSORBED"
                    lv.t_0 = t
                    lv.c_0 = c[t]

            elif lv.state == "ABSORBED":
                if c[t] < floor_px or c[t] < lv.s_low or (t - lv.t_0) > cfg.m2_bars:
                    lv.state = "IDLE"
                elif d[t] >= cfg.theta_init * med_d_t and c[t] > L and c[t] > lv.c_0 and c[t] > o[t]:
                    try_schedule_entry(t, lv.name, L, lv.s_low)
                    lv.state = "IDLE"
                    if lv.is_dynamic:
                        lv.cooldown_until = t + cfg.vwap_cooldown_bars
                    else:
                        lv.retired = True

        # Prune retired static levels periodically
        if t % 500 == 0:
            active_levels = [lv for lv in active_levels if not lv.retired]

    return trades


# =============================================================================
# 4. Evaluation & Paired Day-Blocked Bootstrap
# =============================================================================

def summarize_trades(trades: List[Trade], all_days: np.ndarray, cfg: Config) -> Dict[str, float]:
    if not trades:
        return {"n_trades": 0}

    df_t = pd.DataFrame([t.__dict__ for t in trades])
    r = df_t["r_mult"].to_numpy()
    pnl = df_t["pnl_usd"].to_numpy()

    gross_win = float(np.sum(pnl[pnl > 0]))
    gross_loss = float(np.abs(np.sum(pnl[pnl < 0])))
    pf = gross_win / gross_loss if gross_loss > 0 else np.inf

    # Day-blocked bootstrap for mean R-multiple across all trading days with trades
    daily_r = df_t.groupby("trading_day")["r_mult"].agg(["sum", "count"])
    sums = daily_r["sum"].to_numpy()
    counts = daily_r["count"].to_numpy()
    rng = np.random.default_rng(cfg.seed)
    idx = rng.integers(0, len(sums), size=(cfg.n_bootstrap, len(sums)))
    boot_mean_r = sums[idx].sum(axis=1) / np.maximum(1, counts[idx].sum(axis=1))
    ci_lo, ci_hi = np.percentile(boot_mean_r, [2.5, 97.5])
    p_gt_zero = float(np.mean(boot_mean_r <= 0.0))

    # Max drawdown (closed-trade equity curve)
    eq = np.cumsum(pnl)
    peak = np.maximum.accumulate(np.insert(eq, 0, 0.0))[1:]
    max_dd = float(np.min(eq - peak))

    return {
        "n_trades": len(trades),
        "win_rate": float(np.mean(pnl > 0)),
        "mean_r": float(np.mean(r)),
        "ci95_lo_r": float(ci_lo),
        "ci95_hi_r": float(ci_hi),
        "p_val_r": p_gt_zero,
        "exp_usd": float(np.mean(pnl)),
        "total_usd": float(np.sum(pnl)),
        "profit_factor": pf,
        "max_dd_usd": max_dd,
        "mfe5_atr": float(df_t["mfe_5"].mean()),
        "mae5_atr": float(df_t["mae_5"].mean()),
        "mfe15_atr": float(df_t["mfe_15"].mean()),
        "mae15_atr": float(df_t["mae_15"].mean()),
        "mfe30_atr": float(df_t["mfe_30"].mean()),
        "mae30_atr": float(df_t["mae_30"].mean()),
    }


def paired_day_bootstrap(
    trades_a: List[Trade],
    trades_b: List[Trade],
    all_days: np.ndarray,
    cfg: Config,
) -> Tuple[float, float, float, float]:
    """Paired day-blocked bootstrap of daily net PnL difference (A - B)."""
    day_index = pd.Index(pd.unique(all_days))
    s_a = pd.Series(0.0, index=day_index)
    s_b = pd.Series(0.0, index=day_index)

    for tr in trades_a:
        s_a.loc[tr.trading_day] += tr.pnl_usd
    for tr in trades_b:
        s_b.loc[tr.trading_day] += tr.pnl_usd

    diff = (s_a - s_b).to_numpy()
    rng = np.random.default_rng(cfg.seed + 7)
    idx = rng.integers(0, len(diff), size=(cfg.n_bootstrap, len(diff)))
    boot_diff = diff[idx].mean(axis=1)
    ci_lo, ci_hi = np.percentile(boot_diff, [2.5, 97.5])
    p_val = float(np.mean(boot_diff <= 0.0))
    return float(np.mean(diff)), float(ci_lo), float(ci_hi), p_val


def print_report(results: Dict[str, List[Trade]], all_days: np.ndarray, cfg: Config) -> None:
    print("\n" + "=" * 78)
    print(f"CAUSAL ABSORPTION BACKTEST REPORT | Entry={cfg.entry_mode} | RR={cfg.rr_target}R")
    print("=" * 78)

    for name in ("MAIN", "PLACEBO_LOCATION", "CONTROL_DELTA_BLIND"):
        st = summarize_trades(results[name], all_days, cfg)
        print(f"\n[{name}]")
        if st["n_trades"] == 0:
            print("  No trades triggered.")
            continue
        print(
            f"  Trades: {st['n_trades']:4d} | WinRate: {st['win_rate']*100:5.1f}% | "
            f"PF: {st['profit_factor']:5.2f} | Total: ${st['total_usd']:9.2f} | "
            f"MaxDD: ${st['max_dd_usd']:9.2f}"
        )
        print(
            f"  Mean R: {st['mean_r']:+.3f}R  (Day-Blocked 95% CI: [{st['ci95_lo_r']:+.3f}R, "
            f"{st['ci95_hi_r']:+.3f}R], one-sided p={st['p_val_r']:.4f})"
        )
        print(
            f"  MFE/MAE (ATR) | +5b: {st['mfe5_atr']:+.2f} / {st['mae5_atr']:+.2f} | "
            f"+15b: {st['mfe15_atr']:+.2f} / {st['mae15_atr']:+.2f} | "
            f"+30b: {st['mfe30_atr']:+.2f} / {st['mae30_atr']:+.2f}"
        )

    print("\n" + "-" * 78)
    print("PAIRED DAY-BLOCKED ABLATION DIFFERENCES (Daily PnL $/day)")
    print("-" * 78)
    for label, other in (
        ("MAIN - PLACEBO_LOCATION (Proves Level Filter) ", "PLACEBO_LOCATION"),
        ("MAIN - CONTROL_DELTA_BLIND (Proves Delta Edge)", "CONTROL_DELTA_BLIND"),
    ):
        mean_d, lo, hi, p = paired_day_bootstrap(results["MAIN"], results[other], all_days, cfg)
        print(f"  {label}: {mean_d:+7.2f}/day | 95% CI [{lo:+7.2f}, {hi:+7.2f}] | p={p:.4f}")
    print("=" * 78 + "\n")


# =============================================================================
# 5. Synthetic Smoke-Test Generator (Null Check — Should Show ~0 Edge)
# =============================================================================

def generate_random_walk_bars(n_bars: int = 12000, seed: int = 123) -> pd.DataFrame:
    """Pure random-walk synthetic data for verifying zero lookahead bias."""
    rng = np.random.default_rng(seed)
    ts = pd.date_range("2025-01-06 09:30", periods=n_bars, freq="1min", tz="America/New_York")
    # Keep RTH-like schedule (skip overnight gaps cleanly for smoke test)
    ret = rng.normal(0.0, 2.2, size=n_bars)
    close = 21000.0 + np.cumsum(ret)
    open_ = np.roll(close, 1)
    open_[0] = 21000.0
    wick_up = np.abs(rng.normal(0.0, 1.5, size=n_bars))
    wick_dn = np.abs(rng.normal(0.0, 1.5, size=n_bars))
    high = np.maximum(open_, close) + wick_up
    low = np.minimum(open_, close) - wick_dn
    vol = rng.integers(300, 700, size=n_bars).astype(float)
    # Correlate delta loosely with bar direction + noise
    delta = (close - open_) * 18.0 + rng.normal(0.0, 90.0, size=n_bars)
    return pd.DataFrame(
        {"timestamp": ts, "open": open_, "high": high, "low": low, "close": close, "volume": vol, "delta": delta}
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Causal Absorption Backtest & Ablations")
    parser.add_argument("--csv", type=str, help="Path to bar CSV file")
    parser.add_argument("--demo", action="store_true", help="Run null smoke test on random-walk data")
    parser.add_argument("--entry", choices=["market", "passive_retest"], default="market")
    parser.add_argument("--rr", type=float, default=1.5)
    parser.add_argument("--point-value", type=float, default=2.0, help="2.0 for MNQ, 20.0 for NQ")
    args = parser.parse_args()

    cfg = Config(entry_mode=args.entry, rr_target=args.rr, point_value=args.point_value)

    if args.csv:
        df = load_bars(args.csv)
    elif args.demo:
        print("Running null smoke test on random-walk data (expected edge <= 0 after costs)...")
        df = generate_random_walk_bars()
    else:
        raise SystemExit("Provide --csv path/to/bars.csv or --demo")

    data = prepare_causal_arrays(df, cfg)
    all_days = data["day"]

    results = {
        "MAIN": run_backtest(data, cfg, "MAIN"),
        "PLACEBO_LOCATION": run_backtest(data, cfg, "PLACEBO_LOCATION"),
        "CONTROL_DELTA_BLIND": run_backtest(data, cfg, "CONTROL_DELTA_BLIND"),
    }
    print_report(results, all_days, cfg)


if __name__ == "__main__":
    main()
