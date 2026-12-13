"""
Causal Bidirectional Institutional Absorption Backtest & Ablation Suite
Dependencies: numpy, pandas, and psycopg (or psycopg2) for PostgreSQL loading.

Examples:
  # 1. Null check (random walk — should show <= 0R after costs)
  python absorption_backtest.py --demo --side both

  # 2. Pull directly from PostgreSQL (uses DATABASE_URL or --pg-dsn)
  python absorption_backtest.py --pg-dsn "postgresql://user:pass@localhost:5432/trading" \
      --pg-table price_bars --symbol MNQ --start 2025-01-01 --side both

  # 3. Custom SQL query (e.g., filtering by bar_type / timeframe)
  python absorption_backtest.py --pg-dsn "$DATABASE_URL" \
      --pg-query "SELECT ts AS timestamp, open, high, low, close, volume, ask_volume, bid_volume \
                  FROM price_bars WHERE symbol = 'MNQ' AND bar_type = '500v' ORDER BY ts"

  # 4. CSV fallback
  python absorption_backtest.py --csv mnq_500v.csv --side both --entry market --rr 1.5
"""

from __future__ import annotations

import argparse
import os
import re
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
    max_swing_keep: int = 12        # Per side (12 SWLs + 12 SWHs)

    # Frozen Stage 2-4 thresholds
    beta_max: float = 1.0           # Max sweep depth in ATR
    theta_eff: float = 1.5          # Min aggressive effort (x median |delta|)
    theta_abs: float = 2.5          # Min absorption score (effort / max(0.25, disp))
    m1_bars: int = 3                # Max bars after sweep for absorption
    theta_init: float = 0.75        # Min initiative delta flip (x median |delta|)
    m2_bars: int = 4                # Max bars after absorption for initiative lift
    use_vol_spike_filter: bool = False  # Set True for time bars; False for volume bars
    vol_spike_mult: float = 1.5
    use_vwap_level: bool = True
    vwap_cooldown_bars: int = 20

    # Location placebo distance (in ATR from ALL active levels)
    placebo_min_dist_atr: float = 1.5

    # Side control: "both", "long", "short"
    side_mode: str = "both"

    # Risk, fills, and instrument spec (MNQ defaults; use point_value=20.0 for NQ)
    tick_size: float = 0.25
    point_value: float = 2.0
    slippage_ticks: int = 1
    commission_rt: float = 1.24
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
# 2. Data Loading (PostgreSQL & CSV) & Normalization
# =============================================================================

COLUMN_ALIASES = {
    "timestamp": ("timestamp", "ts", "bar_time", "bar_ts", "datetime", "time", "dt"),
    "open": ("open", "o", "open_price"),
    "high": ("high", "h", "high_price"),
    "low": ("low", "l", "low_price"),
    "close": ("close", "c", "close_price"),
    "volume": ("volume", "vol", "v", "total_volume"),
    "ask_volume": ("ask_volume", "ask_vol", "askvol", "buy_volume", "buy_vol"),
    "bid_volume": ("bid_volume", "bid_vol", "bidvol", "sell_volume", "sell_vol"),
    "delta": ("delta", "bar_delta", "vol_delta", "volume_delta"),
}

_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)?$")


def _quote_ident(ident: str) -> str:
    if not _IDENT_RE.match(ident):
        raise ValueError(f"Invalid SQL identifier: {ident!r}")
    return ".".join(f'"{part}"' for part in ident.split("."))


def _resolve_col(available: List[str], canonical: str) -> Optional[str]:
    lower_map = {c.lower(): c for c in available}
    for alias in COLUMN_ALIASES[canonical]:
        if alias in lower_map:
            return lower_map[alias]
    return None


def _connect_pg(dsn: str):
    try:
        import psycopg  # type: ignore
        return psycopg.connect(dsn)
    except ImportError:
        try:
            import psycopg2  # type: ignore
            return psycopg2.connect(dsn)
        except ImportError as exc:
            raise ImportError(
                "Install PostgreSQL driver: pip install 'psycopg[binary]' or pip install psycopg2-binary"
            ) from exc


def normalize_bars_df(df: pd.DataFrame, tz: str = "America/New_York") -> pd.DataFrame:
    """Standardize column names, timezone, sorting, and delta calculation."""
    df = df.copy()
    rename_map = {}
    cols = list(df.columns)
    for canonical in COLUMN_ALIASES:
        found = _resolve_col(cols, canonical)
        if found is not None and found != canonical:
            rename_map[found] = canonical
    df = df.rename(columns=rename_map)

    required = {"timestamp", "open", "high", "low", "close", "volume"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Missing required bar columns: {sorted(missing)} (found: {list(df.columns)})")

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
            raise ValueError("Data must contain 'delta' or both 'ask_volume' and 'bid_volume'.")

    for col in ("open", "high", "low", "close", "volume", "delta"):
        df[col] = df[col].astype(float)

    return df[["timestamp", "open", "high", "low", "close", "volume", "delta"]]


def load_bars_csv(csv_path: str, tz: str = "America/New_York") -> pd.DataFrame:
    df = pd.read_csv(csv_path)
    df.columns = [c.strip() for c in df.columns]
    return normalize_bars_df(df, tz=tz)


def load_bars_postgres(
    dsn: str,
    table: str = "price_bars",
    symbol: Optional[str] = None,
    start: Optional[str] = None,
    end: Optional[str] = None,
    custom_query: Optional[str] = None,
    tz: str = "America/New_York",
) -> pd.DataFrame:
    """Pull OHLCV + delta/bid/ask bars directly from PostgreSQL."""
    with _connect_pg(dsn) as conn:
        with conn.cursor() as cur:
            if custom_query:
                cur.execute(custom_query)
                rows = cur.fetchall()
                cols = [desc[0] for desc in cur.description]
                df = pd.DataFrame(rows, columns=cols)
                return normalize_bars_df(df, tz=tz)

            q_table = _quote_ident(table)
            cur.execute(f"SELECT * FROM {q_table} LIMIT 0")
            table_cols = [desc[0] for desc in cur.description]

            ts_col = _resolve_col(table_cols, "timestamp")
            o_col = _resolve_col(table_cols, "open")
            h_col = _resolve_col(table_cols, "high")
            l_col = _resolve_col(table_cols, "low")
            c_col = _resolve_col(table_cols, "close")
            v_col = _resolve_col(table_cols, "volume")
            d_col = _resolve_col(table_cols, "delta")
            ask_col = _resolve_col(table_cols, "ask_volume")
            bid_col = _resolve_col(table_cols, "bid_volume")

            if not all((ts_col, o_col, h_col, l_col, c_col, v_col)):
                raise ValueError(f"Could not map core OHLCV+timestamp columns in {table}: {table_cols}")

            select_parts = [
                f"{_quote_ident(ts_col)} AS timestamp",
                f"{_quote_ident(o_col)} AS open",
                f"{_quote_ident(h_col)} AS high",
                f"{_quote_ident(l_col)} AS low",
                f"{_quote_ident(c_col)} AS close",
                f"{_quote_ident(v_col)} AS volume",
            ]
            if d_col:
                select_parts.append(f"{_quote_ident(d_col)} AS delta")
            elif ask_col and bid_col:
                select_parts.append(f"{_quote_ident(ask_col)} AS ask_volume")
                select_parts.append(f"{_quote_ident(bid_col)} AS bid_volume")
            else:
                raise ValueError(f"Table {table} needs a delta column or ask/bid volume columns: {table_cols}")

            where_clauses: List[str] = []
            params: List[object] = []

            if symbol is not None:
                sym_col = next((col for col in table_cols if col.lower() in ("symbol", "ticker", "contract")), None)
                if sym_col is None:
                    raise ValueError(f"--symbol specified, but no symbol column found in {table}: {table_cols}")
                where_clauses.append(f"{_quote_ident(sym_col)} = %s")
                params.append(symbol)

            if start is not None:
                where_clauses.append(f"{_quote_ident(ts_col)} >= %s")
                params.append(start)

            if end is not None:
                where_clauses.append(f"{_quote_ident(ts_col)} <= %s")
                params.append(end)

            sql = f"SELECT {', '.join(select_parts)} FROM {q_table}"
            if where_clauses:
                sql += " WHERE " + " AND ".join(where_clauses)
            sql += f" ORDER BY {_quote_ident(ts_col)} ASC"

            cur.execute(sql, params)
            rows = cur.fetchall()
            cols = [desc[0] for desc in cur.description]

    df = pd.DataFrame(rows, columns=cols)
    if df.empty:
        raise ValueError("PostgreSQL query returned 0 rows.")
    return normalize_bars_df(df, tz=tz)


# =============================================================================
# 3. Causal Feature Construction (Long & Short Symmetric)
# =============================================================================

def prepare_causal_arrays(df: pd.DataFrame, cfg: Config) -> Dict[str, np.ndarray]:
    """Compute strictly causal features shifted to t-1 where used as thresholds."""
    ts = df["timestamp"]
    # CME Globex trading date: 18:00 ET starts the next trading day's session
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
    safe_atr = np.where(atr_prev > 0, atr_prev, np.nan)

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

    # Long absorption (aggressive selling absorbed by passive bids)
    sell_effort = np.maximum(0.0, -d) / np.maximum(1.0, med_abs_d_prev)
    down_disp = np.maximum(0.0, o - c) / safe_atr
    abs_score_long = sell_effort / np.maximum(0.25, down_disp)

    # Short absorption (aggressive buying absorbed by passive offers)
    buy_effort = np.maximum(0.0, d) / np.maximum(1.0, med_abs_d_prev)
    up_disp = np.maximum(0.0, c - o) / safe_atr
    abs_score_short = buy_effort / np.maximum(0.25, up_disp)

    # Causal session VWAP(t-1) reset at each CME Globex trading day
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

    # Causal PDL/PDH (prior RTH extremes) and ONL/ONH (current overnight extremes unlocked at 09:30 ET)
    pdl_arr = np.full(len(df), np.nan, dtype=np.float64)
    pdh_arr = np.full(len(df), np.nan, dtype=np.float64)
    onl_arr = np.full(len(df), np.nan, dtype=np.float64)
    onh_arr = np.full(len(df), np.nan, dtype=np.float64)

    rth_low_by_day: Dict[object, float] = {}
    rth_high_by_day: Dict[object, float] = {}
    on_low_by_day: Dict[object, float] = {}
    on_high_by_day: Dict[object, float] = {}

    unique_days = pd.unique(trading_day)
    for day in unique_days:
        day_mask = trading_day == day
        rth_mask = day_mask & (minutes_et >= 9 * 60 + 30) & (minutes_et < 16 * 60)
        on_mask = day_mask & ((minutes_et >= 18 * 60) | (minutes_et < 9 * 60 + 30))
        if np.any(rth_mask):
            rth_low_by_day[day] = float(np.min(l[rth_mask]))
            rth_high_by_day[day] = float(np.max(h[rth_mask]))
        if np.any(on_mask):
            on_low_by_day[day] = float(np.min(l[on_mask]))
            on_high_by_day[day] = float(np.max(h[on_mask]))

    prev_rth_low = np.nan
    prev_rth_high = np.nan
    for day in unique_days:
        day_mask = trading_day == day
        if not np.isnan(prev_rth_low):
            pdl_arr[day_mask] = prev_rth_low
        if not np.isnan(prev_rth_high):
            pdh_arr[day_mask] = prev_rth_high
        if day in on_low_by_day:
            on_unlock = day_mask & (minutes_et >= 9 * 60 + 30)
            onl_arr[on_unlock] = on_low_by_day[day]
            onh_arr[on_unlock] = on_high_by_day[day]
        if day in rth_low_by_day:
            prev_rth_low = rth_low_by_day[day]
            prev_rth_high = rth_high_by_day[day]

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
        "sell_effort": sell_effort,
        "abs_score_long": abs_score_long,
        "buy_effort": buy_effort,
        "abs_score_short": abs_score_short,
        "vwap_prev": vwap_prev,
        "pdl": pdl_arr,
        "pdh": pdh_arr,
        "onl": onl_arr,
        "onh": onh_arr,
    }


# =============================================================================
# 4. Bidirectional State Machine & Backtest Engine
# =============================================================================

@dataclass
class LevelState:
    name: str
    side: str                   # "LONG" (support) or "SHORT" (resistance)
    price: float
    is_dynamic: bool = False
    state: str = "IDLE"         # IDLE -> ARMED -> ABSORBED
    t_sw: int = -1
    t_0: int = -1
    c_0: float = np.nan
    extreme: float = np.nan     # s_low for LONG, s_high for SHORT
    breaks_beyond: int = 0
    retired: bool = False
    cooldown_until: int = -1


@dataclass
class Trade:
    mode: str
    side: str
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
    side: str,
    entry_idx: int,
    entry_price: float,
    atr_ref: float,
    h: np.ndarray,
    l: np.ndarray,
    day: np.ndarray,
    min_et: np.ndarray,
    flat_close_min: int,
) -> Tuple[float, float, float, float, float, float]:
    """Unconditional forward excursion (ATR units, favorable >= 0, adverse <= 0)."""
    n = len(h)
    entry_day = day[entry_idx]
    denom = atr_ref if atr_ref > 0 else 1.0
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
        if side == "LONG":
            out.append((max_h - entry_price) / denom)
            out.append((min_l - entry_price) / denom)
        else:
            out.append((entry_price - min_l) / denom)
            out.append((entry_price - max_h) / denom)
    return tuple(out)  # type: ignore


def run_backtest(data: Dict[str, np.ndarray], cfg: Config, mode: str) -> List[Trade]:
    """
    mode:
      - 'MAIN': Full 4-stage causal strategy (Levels + Sweep + Absorption + Initiative Flip)
      - 'PLACEBO_LOCATION': Stages 3 & 4 fired strictly in mid-range (>= 1.5 ATR from ALL active levels)
      - 'CONTROL_DELTA_BLIND': Stages 1 & 2 + reclaim across L (no delta/absorption logic)
    """
    o, h, l, c, v, d = data["o"], data["h"], data["l"], data["c"], data["v"], data["d"]
    atr_prev = data["atr_prev"]
    med_d_prev = data["med_d_prev"]
    med_v_prev = data["med_v_prev"]
    sell_eff = data["sell_effort"]
    abs_long = data["abs_score_long"]
    buy_eff = data["buy_effort"]
    abs_short = data["abs_score_short"]
    vwap_prev = data["vwap_prev"]
    pdl_arr, pdh_arr = data["pdl"], data["pdh"]
    onl_arr, onh_arr = data["onl"], data["onh"]
    day = data["day"]
    min_et = data["min_et"]

    allow_long = cfg.side_mode in ("both", "long")
    allow_short = cfg.side_mode in ("both", "short")

    n = len(c)
    slip = cfg.slippage_ticks * cfg.tick_size

    trades: List[Trade] = []
    active_levels: List[LevelState] = []
    vwap_long = LevelState(name="VWAP", side="LONG", price=np.nan, is_dynamic=True)
    vwap_short = LevelState(name="VWAP", side="SHORT", price=np.nan, is_dynamic=True)

    pos: Optional[Dict] = None
    pending_limit: Optional[Dict] = None

    # Independent mid-range placebo trackers for LONG and SHORT
    pl_long = {"state": "IDLE", "t0": -1, "c0": np.nan, "extreme": np.nan}
    pl_short = {"state": "IDLE", "t0": -1, "c0": np.nan, "extreme": np.nan}

    cur_day = None
    added_pdl = added_pdh = added_onl = added_onh = False

    def in_entry_window(idx: int) -> bool:
        m = min_et[idx]
        if cfg.rth_entries_only:
            return cfg.entry_start_min <= m <= cfg.entry_cutoff_min
        return m <= cfg.entry_cutoff_min or m >= 18 * 60

    def try_schedule_entry(side: str, signal_idx: int, level_name: str, level_px: float, extreme: float) -> None:
        nonlocal pos, pending_limit
        if pos is not None or pending_limit is not None:
            return
        if signal_idx + 1 >= n or not in_entry_window(signal_idx + 1):
            return

        atr_val = atr_prev[signal_idx]
        if side == "LONG":
            stop_px = extreme - cfg.stop_buffer_atr * atr_val
            if cfg.entry_mode == "market":
                entry_idx = signal_idx + 1
                entry_px = o[entry_idx] + slip
                risk_pts = entry_px - stop_px
                if risk_pts < cfg.min_stop_pts or risk_pts > cfg.max_stop_pts:
                    return
                pos = {
                    "side": "LONG",
                    "level_name": level_name,
                    "signal_idx": signal_idx,
                    "entry_idx": entry_idx,
                    "entry_px": entry_px,
                    "stop_px": stop_px,
                    "target_px": entry_px + cfg.rr_target * risk_pts,
                    "risk_pts": risk_pts,
                    "atr_ref": atr_val,
                }
            else:
                risk_pts = level_px - stop_px
                if risk_pts < cfg.min_stop_pts or risk_pts > cfg.max_stop_pts:
                    return
                pending_limit = {
                    "side": "LONG",
                    "level_name": level_name,
                    "signal_idx": signal_idx,
                    "limit_px": level_px,
                    "stop_px": stop_px,
                    "target_px": level_px + cfg.rr_target * risk_pts,
                    "atr_ref": atr_val,
                    "expires_at": signal_idx + cfg.passive_ttl_bars,
                }
        else:
            stop_px = extreme + cfg.stop_buffer_atr * atr_val
            if cfg.entry_mode == "market":
                entry_idx = signal_idx + 1
                entry_px = o[entry_idx] - slip
                risk_pts = stop_px - entry_px
                if risk_pts < cfg.min_stop_pts or risk_pts > cfg.max_stop_pts:
                    return
                pos = {
                    "side": "SHORT",
                    "level_name": level_name,
                    "signal_idx": signal_idx,
                    "entry_idx": entry_idx,
                    "entry_px": entry_px,
                    "stop_px": stop_px,
                    "target_px": entry_px - cfg.rr_target * risk_pts,
                    "risk_pts": risk_pts,
                    "atr_ref": atr_val,
                }
            else:
                risk_pts = stop_px - level_px
                if risk_pts < cfg.min_stop_pts or risk_pts > cfg.max_stop_pts:
                    return
                pending_limit = {
                    "side": "SHORT",
                    "level_name": level_name,
                    "signal_idx": signal_idx,
                    "limit_px": level_px,
                    "stop_px": stop_px,
                    "target_px": level_px - cfg.rr_target * risk_pts,
                    "atr_ref": atr_val,
                    "expires_at": signal_idx + cfg.passive_ttl_bars,
                }

    for t in range(n):
        # ------------------------------------------------------------------
        # A. Session rollover housekeeping
        # ------------------------------------------------------------------
        if day[t] != cur_day:
            cur_day = day[t]
            added_pdl = added_pdh = added_onl = added_onh = False
            active_levels = [lv for lv in active_levels if lv.name in ("SWL", "SWH") and not lv.retired]
            vwap_long = LevelState(name="VWAP", side="LONG", price=np.nan, is_dynamic=True)
            vwap_short = LevelState(name="VWAP", side="SHORT", price=np.nan, is_dynamic=True)
            pl_long["state"] = "IDLE"
            pl_short["state"] = "IDLE"
            pending_limit = None

        # ------------------------------------------------------------------
        # B. Pending passive limit order check (strict trade-through only)
        # ------------------------------------------------------------------
        if pending_limit is not None and pos is None:
            if t > pending_limit["expires_at"] or not in_entry_window(t):
                pending_limit = None
            else:
                pside = pending_limit["side"]
                filled = (l[t] < pending_limit["limit_px"]) if pside == "LONG" else (h[t] > pending_limit["limit_px"])
                if filled:
                    fill_px = (
                        min(o[t], pending_limit["limit_px"])
                        if pside == "LONG"
                        else max(o[t], pending_limit["limit_px"])
                    )
                    risk_pts = (
                        fill_px - pending_limit["stop_px"]
                        if pside == "LONG"
                        else pending_limit["stop_px"] - fill_px
                    )
                    pos = {
                        "side": pside,
                        "level_name": pending_limit["level_name"],
                        "signal_idx": pending_limit["signal_idx"],
                        "entry_idx": t,
                        "entry_px": fill_px,
                        "stop_px": pending_limit["stop_px"],
                        "target_px": pending_limit["target_px"],
                        "risk_pts": max(cfg.tick_size, risk_pts),
                        "atr_ref": pending_limit["atr_ref"],
                    }
                    pending_limit = None

        # ------------------------------------------------------------------
        # C. Manage open position on bar t (conservative stop-first tie-break)
        # ------------------------------------------------------------------
        if pos is not None and t >= pos["entry_idx"]:
            exit_px = None
            exit_reason = ""
            pside = pos["side"]

            if t > pos["entry_idx"]:
                if pside == "LONG":
                    if o[t] <= pos["stop_px"]:
                        exit_px = o[t] - slip
                        exit_reason = "STOP_GAP"
                    elif o[t] >= pos["target_px"]:
                        exit_px = o[t]
                        exit_reason = "TARGET_GAP"
                else:
                    if o[t] >= pos["stop_px"]:
                        exit_px = o[t] + slip
                        exit_reason = "STOP_GAP"
                    elif o[t] <= pos["target_px"]:
                        exit_px = o[t]
                        exit_reason = "TARGET_GAP"

            if exit_px is None:
                if pside == "LONG":
                    if l[t] <= pos["stop_px"]:
                        exit_px = min(pos["entry_px"], pos["stop_px"]) - slip
                        exit_reason = "STOP"
                    elif h[t] >= pos["target_px"]:
                        exit_px = pos["target_px"]
                        exit_reason = "TARGET"
                    elif min_et[t] >= cfg.flat_close_min and min_et[t] < 18 * 60:
                        exit_px = c[t] - slip
                        exit_reason = "EOD_FLAT"
                else:
                    if h[t] >= pos["stop_px"]:
                        exit_px = max(pos["entry_px"], pos["stop_px"]) + slip
                        exit_reason = "STOP"
                    elif l[t] <= pos["target_px"]:
                        exit_px = pos["target_px"]
                        exit_reason = "TARGET"
                    elif min_et[t] >= cfg.flat_close_min and min_et[t] < 18 * 60:
                        exit_px = c[t] + slip
                        exit_reason = "EOD_FLAT"

            if exit_px is not None:
                pnl_pts = (exit_px - pos["entry_px"]) if pside == "LONG" else (pos["entry_px"] - exit_px)
                pnl_usd = pnl_pts * cfg.point_value - cfg.commission_rt
                r_mult = pnl_usd / (pos["risk_pts"] * cfg.point_value) if pos["risk_pts"] > 0 else 0.0
                excursions = compute_mfe_mae(
                    pside, pos["entry_idx"], pos["entry_px"], pos["atr_ref"],
                    h, l, day, min_et, cfg.flat_close_min,
                )
                trades.append(
                    Trade(
                        mode=mode,
                        side=pside,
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
        # D. Stage 1: Causal Support & Resistance Pool Update
        # ------------------------------------------------------------------
        if not added_pdl and not np.isnan(pdl_arr[t]):
            active_levels.append(LevelState(name="PDL", side="LONG", price=float(pdl_arr[t])))
            added_pdl = True
        if not added_pdh and not np.isnan(pdh_arr[t]):
            active_levels.append(LevelState(name="PDH", side="SHORT", price=float(pdh_arr[t])))
            added_pdh = True
        if not added_onl and not np.isnan(onl_arr[t]):
            active_levels.append(LevelState(name="ONL", side="LONG", price=float(onl_arr[t])))
            added_onl = True
        if not added_onh and not np.isnan(onh_arr[t]):
            active_levels.append(LevelState(name="ONH", side="SHORT", price=float(onh_arr[t])))
            added_onh = True

        # Causal Swing Low (SWL) & Swing High (SWH) confirmed at bar t for s = t - k
        if t >= 2 * cfg.swing_k:
            s = t - cfg.swing_k
            win_l = l[t - 2 * cfg.swing_k : t + 1]
            if l[s] == np.min(win_l) and l[s] < l[s - 1] and l[s] <= l[s + 1]:
                active_levels.append(LevelState(name="SWL", side="LONG", price=float(l[s])))
                swls = [lv for lv in active_levels if lv.name == "SWL" and not lv.retired]
                if len(swls) > cfg.max_swing_keep:
                    swls[0].retired = True

            win_h = h[t - 2 * cfg.swing_k : t + 1]
            if h[s] == np.max(win_h) and h[s] > h[s - 1] and h[s] >= h[s + 1]:
                active_levels.append(LevelState(name="SWH", side="SHORT", price=float(h[s])))
                swhs = [lv for lv in active_levels if lv.name == "SWH" and not lv.retired]
                if len(swhs) > cfg.max_swing_keep:
                    swhs[0].retired = True

        if cfg.use_vwap_level and not np.isnan(vwap_prev[t]):
            vwap_long.price = float(vwap_prev[t])
            vwap_short.price = float(vwap_prev[t])

        if np.isnan(atr_prev[t]) or np.isnan(med_d_prev[t]) or atr_prev[t] <= 0:
            continue

        atr_t = atr_prev[t]
        med_d_t = med_d_prev[t]
        vol_ok = (not cfg.use_vol_spike_filter) or (v[t] >= cfg.vol_spike_mult * med_v_prev[t])

        # ------------------------------------------------------------------
        # E. Level Invalidation & Mode Evaluation
        # ------------------------------------------------------------------
        all_eval_levels = [lv for lv in active_levels if not lv.retired]
        if cfg.use_vwap_level and not np.isnan(vwap_long.price):
            all_eval_levels.extend((vwap_long, vwap_short))

        for lv in all_eval_levels:
            if not lv.is_dynamic:
                broken = (
                    c[t] < lv.price - cfg.beta_max * atr_t
                    if lv.side == "LONG"
                    else c[t] > lv.price + cfg.beta_max * atr_t
                )
                if broken:
                    lv.breaks_beyond += 1
                    if lv.breaks_beyond >= 3:
                        lv.retired = True
                else:
                    lv.breaks_beyond = 0

        if mode == "PLACEBO_LOCATION":
            # Strictly mid-range: >= placebo_min_dist_atr from EVERY active support/resistance level
            if allow_long:
                min_d_l = min((abs(l[t] - lv.price) for lv in all_eval_levels if not lv.retired), default=np.inf)
                if pl_long["state"] == "ABSORBED":
                    if t - pl_long["t0"] > cfg.m2_bars or c[t] < pl_long["extreme"]:
                        pl_long["state"] = "IDLE"
                    elif d[t] >= cfg.theta_init * med_d_t and c[t] > pl_long["c0"] and c[t] > o[t]:
                        try_schedule_entry("LONG", t, "MID_RANGE", pl_long["c0"], pl_long["extreme"])
                        pl_long["state"] = "IDLE"
                if pl_long["state"] == "IDLE" and min_d_l >= cfg.placebo_min_dist_atr * atr_t:
                    if sell_eff[t] >= cfg.theta_eff and abs_long[t] >= cfg.theta_abs:
                        pl_long.update({"state": "ABSORBED", "t0": t, "c0": c[t], "extreme": l[t]})

            if allow_short:
                min_d_h = min((abs(h[t] - lv.price) for lv in all_eval_levels if not lv.retired), default=np.inf)
                if pl_short["state"] == "ABSORBED":
                    if t - pl_short["t0"] > cfg.m2_bars or c[t] > pl_short["extreme"]:
                        pl_short["state"] = "IDLE"
                    elif d[t] <= -cfg.theta_init * med_d_t and c[t] < pl_short["c0"] and c[t] < o[t]:
                        try_schedule_entry("SHORT", t, "MID_RANGE", pl_short["c0"], pl_short["extreme"])
                        pl_short["state"] = "IDLE"
                if pl_short["state"] == "IDLE" and min_d_h >= cfg.placebo_min_dist_atr * atr_t:
                    if buy_eff[t] >= cfg.theta_eff and abs_short[t] >= cfg.theta_abs:
                        pl_short.update({"state": "ABSORBED", "t0": t, "c0": c[t], "extreme": h[t]})
            continue

        # MAIN and CONTROL_DELTA_BLIND
        for lv in all_eval_levels:
            if lv.retired or t < lv.cooldown_until:
                continue
            if lv.side == "LONG" and not allow_long:
                continue
            if lv.side == "SHORT" and not allow_short:
                continue

            L = lv.price

            if lv.side == "LONG":
                bound = L - cfg.beta_max * atr_t
                if mode == "CONTROL_DELTA_BLIND":
                    if lv.state == "IDLE":
                        if bound <= l[t] < L and vol_ok:
                            lv.state, lv.t_sw, lv.extreme = "ARMED", t, l[t]
                            if c[t] > L and c[t] > o[t]:
                                try_schedule_entry("LONG", t, lv.name, L, lv.extreme)
                                lv.state = "IDLE"
                                if lv.is_dynamic:
                                    lv.cooldown_until = t + cfg.vwap_cooldown_bars
                                else:
                                    lv.retired = True
                    elif lv.state == "ARMED":
                        lv.extreme = min(lv.extreme, l[t])
                        if c[t] < bound or (t - lv.t_sw) > (cfg.m1_bars + cfg.m2_bars):
                            lv.state = "IDLE"
                        elif c[t] > L and c[t] > o[t]:
                            try_schedule_entry("LONG", t, lv.name, L, lv.extreme)
                            lv.state = "IDLE"
                            if lv.is_dynamic:
                                lv.cooldown_until = t + cfg.vwap_cooldown_bars
                            else:
                                lv.retired = True
                else:
                    if lv.state == "IDLE":
                        if bound <= l[t] < L and vol_ok:
                            lv.state, lv.t_sw, lv.extreme = "ARMED", t, l[t]
                            if sell_eff[t] >= cfg.theta_eff and abs_long[t] >= cfg.theta_abs and c[t] >= bound:
                                lv.state, lv.t_0, lv.c_0 = "ABSORBED", t, c[t]
                    elif lv.state == "ARMED":
                        lv.extreme = min(lv.extreme, l[t])
                        if c[t] < bound or (t - lv.t_sw) > cfg.m1_bars:
                            lv.state = "IDLE"
                        elif sell_eff[t] >= cfg.theta_eff and abs_long[t] >= cfg.theta_abs:
                            lv.state, lv.t_0, lv.c_0 = "ABSORBED", t, c[t]
                    elif lv.state == "ABSORBED":
                        if c[t] < bound or c[t] < lv.extreme or (t - lv.t_0) > cfg.m2_bars:
                            lv.state = "IDLE"
                        elif d[t] >= cfg.theta_init * med_d_t and c[t] > L and c[t] > lv.c_0 and c[t] > o[t]:
                            try_schedule_entry("LONG", t, lv.name, L, lv.extreme)
                            lv.state = "IDLE"
                            if lv.is_dynamic:
                                lv.cooldown_until = t + cfg.vwap_cooldown_bars
                            else:
                                lv.retired = True

            else:  # SHORT (mirrored distribution / resistance sweep)
                bound = L + cfg.beta_max * atr_t
                if mode == "CONTROL_DELTA_BLIND":
                    if lv.state == "IDLE":
                        if L < h[t] <= bound and vol_ok:
                            lv.state, lv.t_sw, lv.extreme = "ARMED", t, h[t]
                            if c[t] < L and c[t] < o[t]:
                                try_schedule_entry("SHORT", t, lv.name, L, lv.extreme)
                                lv.state = "IDLE"
                                if lv.is_dynamic:
                                    lv.cooldown_until = t + cfg.vwap_cooldown_bars
                                else:
                                    lv.retired = True
                    elif lv.state == "ARMED":
                        lv.extreme = max(lv.extreme, h[t])
                        if c[t] > bound or (t - lv.t_sw) > (cfg.m1_bars + cfg.m2_bars):
                            lv.state = "IDLE"
                        elif c[t] < L and c[t] < o[t]:
                            try_schedule_entry("SHORT", t, lv.name, L, lv.extreme)
                            lv.state = "IDLE"
                            if lv.is_dynamic:
                                lv.cooldown_until = t + cfg.vwap_cooldown_bars
                            else:
                                lv.retired = True
                else:
                    if lv.state == "IDLE":
                        if L < h[t] <= bound and vol_ok:
                            lv.state, lv.t_sw, lv.extreme = "ARMED", t, h[t]
                            if buy_eff[t] >= cfg.theta_eff and abs_short[t] >= cfg.theta_abs and c[t] <= bound:
                                lv.state, lv.t_0, lv.c_0 = "ABSORBED", t, c[t]
                    elif lv.state == "ARMED":
                        lv.extreme = max(lv.extreme, h[t])
                        if c[t] > bound or (t - lv.t_sw) > cfg.m1_bars:
                            lv.state = "IDLE"
                        elif buy_eff[t] >= cfg.theta_eff and abs_short[t] >= cfg.theta_abs:
                            lv.state, lv.t_0, lv.c_0 = "ABSORBED", t, c[t]
                    elif lv.state == "ABSORBED":
                        if c[t] > bound or c[t] > lv.extreme or (t - lv.t_0) > cfg.m2_bars:
                            lv.state = "IDLE"
                        elif d[t] <= -cfg.theta_init * med_d_t and c[t] < L and c[t] < lv.c_0 and c[t] < o[t]:
                            try_schedule_entry("SHORT", t, lv.name, L, lv.extreme)
                            lv.state = "IDLE"
                            if lv.is_dynamic:
                                lv.cooldown_until = t + cfg.vwap_cooldown_bars
                            else:
                                lv.retired = True

        if t % 500 == 0:
            active_levels = [lv for lv in active_levels if not lv.retired]

    return trades


# =============================================================================
# 5. Evaluation & Paired Day-Blocked Bootstrap
# =============================================================================

def summarize_trades(trades: List[Trade], cfg: Config) -> Dict[str, float]:
    if not trades:
        return {"n_trades": 0}

    df_t = pd.DataFrame([tr.__dict__ for tr in trades])
    r = df_t["r_mult"].to_numpy()
    pnl = df_t["pnl_usd"].to_numpy()

    gross_win = float(np.sum(pnl[pnl > 0]))
    gross_loss = float(np.abs(np.sum(pnl[pnl < 0])))
    pf = gross_win / gross_loss if gross_loss > 0 else np.inf

    daily_r = df_t.groupby("trading_day")["r_mult"].agg(["sum", "count"])
    sums = daily_r["sum"].to_numpy()
    counts = daily_r["count"].to_numpy()
    rng = np.random.default_rng(cfg.seed)
    idx = rng.integers(0, len(sums), size=(cfg.n_bootstrap, len(sums)))
    boot_mean_r = sums[idx].sum(axis=1) / np.maximum(1, counts[idx].sum(axis=1))
    ci_lo, ci_hi = np.percentile(boot_mean_r, [2.5, 97.5])
    p_gt_zero = float(np.mean(boot_mean_r <= 0.0))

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
        "total_usd": float(np.sum(pnl)),
        "profit_factor": pf,
        "max_dd_usd": max_dd,
        "mfe5": float(df_t["mfe_5"].mean()),
        "mae5": float(df_t["mae_5"].mean()),
        "mfe15": float(df_t["mfe_15"].mean()),
        "mae15": float(df_t["mae_15"].mean()),
        "mfe30": float(df_t["mfe_30"].mean()),
        "mae30": float(df_t["mae_30"].mean()),
    }


def paired_day_bootstrap(
    trades_a: List[Trade],
    trades_b: List[Trade],
    all_days: np.ndarray,
    cfg: Config,
) -> Tuple[float, float, float, float]:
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


def _print_block(label: str, trades: List[Trade], cfg: Config) -> None:
    st = summarize_trades(trades, cfg)
    print(f"\n[{label}]")
    if st["n_trades"] == 0:
        print("  No trades triggered.")
        return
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
        f"  MFE/MAE (ATR) | +5b: {st['mfe5']:+.2f} / {st['mae5']:+.2f} | "
        f"+15b: {st['mfe15']:+.2f} / {st['mae15']:+.2f} | "
        f"+30b: {st['mfe30']:+.2f} / {st['mae30']:+.2f}"
    )


def print_report(results: Dict[str, List[Trade]], all_days: np.ndarray, cfg: Config) -> None:
    print("\n" + "=" * 82)
    print(f"CAUSAL ABSORPTION REPORT | Side={cfg.side_mode.upper()} | Entry={cfg.entry_mode} | RR={cfg.rr_target}R")
    print("=" * 82)

    for name in ("MAIN", "PLACEBO_LOCATION", "CONTROL_DELTA_BLIND"):
        _print_block(name, results[name], cfg)

    if cfg.side_mode == "both":
        print("\n" + "-" * 82)
        print("MAIN BREAKDOWN BY SIDE")
        print("-" * 82)
        _print_block("MAIN :: LONG (Support Absorption)", [t for t in results["MAIN"] if t.side == "LONG"], cfg)
        _print_block("MAIN :: SHORT (Resistance Distribution)", [t for t in results["MAIN"] if t.side == "SHORT"], cfg)

    print("\n" + "-" * 82)
    print("PAIRED DAY-BLOCKED ABLATION DIFFERENCES (Daily PnL $/day)")
    print("-" * 82)
    for label, other in (
        ("MAIN - PLACEBO_LOCATION (Proves Level Filter) ", "PLACEBO_LOCATION"),
        ("MAIN - CONTROL_DELTA_BLIND (Proves Delta Edge)", "CONTROL_DELTA_BLIND"),
    ):
        mean_d, lo, hi, p = paired_day_bootstrap(results["MAIN"], results[other], all_days, cfg)
        print(f"  {label}: {mean_d:+7.2f}/day | 95% CI [{lo:+7.2f}, {hi:+7.2f}] | p={p:.4f}")
    print("=" * 82 + "\n")


# =============================================================================
# 6. Synthetic Random-Walk Smoke Test & CLI
# =============================================================================

def generate_random_walk_bars(n_bars: int = 12000, seed: int = 123) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    ts = pd.date_range("2025-01-06 09:30", periods=n_bars, freq="1min", tz="America/New_York")
    ret = rng.normal(0.0, 2.2, size=n_bars)
    close = 21000.0 + np.cumsum(ret)
    open_ = np.roll(close, 1)
    open_[0] = 21000.0
    high = np.maximum(open_, close) + np.abs(rng.normal(0.0, 1.5, size=n_bars))
    low = np.minimum(open_, close) - np.abs(rng.normal(0.0, 1.5, size=n_bars))
    vol = rng.integers(300, 700, size=n_bars).astype(float)
    delta = (close - open_) * 18.0 + rng.normal(0.0, 90.0, size=n_bars)
    return pd.DataFrame(
        {"timestamp": ts, "open": open_, "high": high, "low": low, "close": close, "volume": vol, "delta": delta}
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Causal Bidirectional Absorption Backtest & Ablations")
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--pg-dsn", type=str, help="PostgreSQL DSN (or set DATABASE_URL and pass --pg-dsn '')")
    src.add_argument("--csv", type=str, help="Path to bar CSV file")
    src.add_argument("--demo", action="store_true", help="Run null smoke test on random-walk data")

    # PostgreSQL options
    parser.add_argument("--pg-table", type=str, default="price_bars", help="Source table (default: price_bars)")
    parser.add_argument("--pg-query", type=str, default=None, help="Custom SQL query returning OHLCV + delta/bid/ask")
    parser.add_argument("--symbol", type=str, default=None, help="Optional symbol filter (e.g. MNQ)")
    parser.add_argument("--start", type=str, default=None, help="Optional start timestamp (ISO-8601)")
    parser.add_argument("--end", type=str, default=None, help="Optional end timestamp (ISO-8601)")

    # Strategy options
    parser.add_argument("--side", choices=["both", "long", "short"], default="both")
    parser.add_argument("--entry", choices=["market", "passive_retest"], default="market")
    parser.add_argument("--rr", type=float, default=1.5)
    parser.add_argument("--point-value", type=float, default=2.0, help="2.0 for MNQ, 20.0 for NQ")
    parser.add_argument("--vol-filter", action="store_true", help="Enable 1.5x median volume spike filter (time bars)")
    parser.add_argument("--export-trades", type=str, default=None, help="Optional CSV path to save MAIN trade log")
    args = parser.parse_args()

    cfg = Config(
        side_mode=args.side,
        entry_mode=args.entry,
        rr_target=args.rr,
        point_value=args.point_value,
        use_vol_spike_filter=args.vol_filter,
    )

    if args.demo:
        print("Running bidirectional null smoke test on random-walk data...")
        df = generate_random_walk_bars()
    elif args.csv:
        df = load_bars_csv(args.csv)
    else:
        dsn = args.pg_dsn or os.environ.get("DATABASE_URL")
        if not dsn:
            raise SystemExit("Pass a valid --pg-dsn or set DATABASE_URL in your environment.")
        df = load_bars_postgres(
            dsn=dsn,
            table=args.pg_table,
            symbol=args.symbol,
            start=args.start,
            end=args.end,
            custom_query=args.pg_query,
        )

    print(f"Loaded {len(df):,} bars | {df['timestamp'].iloc[0]} -> {df['timestamp'].iloc[-1]}")
    data = prepare_causal_arrays(df, cfg)
    all_days = data["day"]

    results = {
        "MAIN": run_backtest(data, cfg, "MAIN"),
        "PLACEBO_LOCATION": run_backtest(data, cfg, "PLACEBO_LOCATION"),
        "CONTROL_DELTA_BLIND": run_backtest(data, cfg, "CONTROL_DELTA_BLIND"),
    }
    print_report(results, all_days, cfg)

    if args.export_trades and results["MAIN"]:
        pd.DataFrame([t.__dict__ for t in results["MAIN"]]).to_csv(args.export_trades, index=False)
        print(f"Saved {len(results['MAIN'])} MAIN trades to {args.export_trades}")


if __name__ == "__main__":
    main()
