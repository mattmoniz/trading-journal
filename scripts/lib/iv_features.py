"""Causal implied-volatility features (MODEL_SPEC_V3 section 6, Tier 1).

Uses ONLY CBOE daily closes strictly prior to the Globex session date of ts_et
(trade_date < session_date(ts_et)). Never looks at same-day closes, future dates,
or intraday/daily opens.

# TODO(MODEL_SPEC_V3 sec 6): Do NOT use same-day CBOE opens until a scheduled
# check verifies publication timing (e.g. published by 09:35 ET after the cv-057
# dead zone). Globex always uses prior closes only.
"""
from __future__ import annotations

import datetime
import math
from typing import Any, Mapping
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

ET = ZoneInfo('America/New_York')
ROLL_WINDOW_SESSIONS = 60
TRADING_DAYS_PER_YEAR = 252.0


def _to_et_datetime(ts_et: datetime.datetime | pd.Timestamp | str) -> datetime.datetime:
    """Normalize a naive-ET or tz-aware timestamp to an America/New_York datetime."""
    if isinstance(ts_et, pd.Timestamp):
        dt = ts_et.to_pydatetime()
    elif isinstance(ts_et, datetime.datetime):
        dt = ts_et
    elif isinstance(ts_et, str):
        dt = datetime.datetime.fromisoformat(ts_et)
    else:
        raise TypeError(f'Unsupported ts_et type: {type(ts_et)!r}')

    if dt.tzinfo is None:
        return dt.replace(tzinfo=ET)
    return dt.astimezone(ET)


def session_date_of(ts_et: datetime.datetime | pd.Timestamp | str) -> datetime.date:
    """Map an ET timestamp to its NQ Globex/RTH session trade date.

    Globex opens at 18:00 ET for the next trading day's session:
      - Mon-Thu >= 18:00 ET -> next calendar day (Tue-Fri)
      - Fri >= 18:00 ET, Saturday, or Sunday (including Sun >= 18:00 ET) -> Monday
      - Mon-Fri < 18:00 ET -> same calendar day
    Matches server/services/acdShared.js nextTradingDay / post-18:00 rollover.
    """
    dt = _to_et_datetime(ts_et)
    d = dt.date()
    wd = d.weekday()  # Mon=0 .. Sun=6

    if wd == 5:  # Saturday -> Monday
        return d + datetime.timedelta(days=2)
    if wd == 6:  # Sunday (both pre-18:00 closed and >= 18:00 Globex open) -> Monday
        return d + datetime.timedelta(days=1)
    if dt.hour >= 18:
        if wd == 4:  # Friday >= 18:00 ET -> Monday
            return d + datetime.timedelta(days=3)
        return d + datetime.timedelta(days=1)
    return d


def _normalize_trade_dates(series: pd.Series) -> pd.Series:
    """Convert date-like series to ISO 'YYYY-MM-DD' strings without TZ shifts."""
    if pd.api.types.is_datetime64_any_dtype(series):
        return series.dt.strftime('%Y-%m-%d')
    return series.astype(str).str.slice(0, 10)


def _extract_realised_sigma_series(
    realised_sigma_annual: Any,
    history_df: pd.DataFrame,
    session_iso: str,
) -> pd.Series | None:
    """Return strictly causal (trade_date < session_iso) annualised realised sigma series.

    Accepts a pd.Series or Mapping keyed by trade_date, or falls back to an optional
    'realised_sigma_annual' column on history_df if present. Returns None if only a
    scalar (or None) is provided without a historical series.
    """
    if isinstance(realised_sigma_annual, pd.Series):
        idx = _normalize_trade_dates(pd.Series(realised_sigma_annual.index))
        s = pd.Series(pd.to_numeric(realised_sigma_annual.values, errors='coerce'), index=idx.values)
        s = s[s.index < session_iso]
        s = s[~s.index.duplicated(keep='last')].sort_index()
        return s
    if isinstance(realised_sigma_annual, Mapping):
        if not realised_sigma_annual:
            return pd.Series(dtype=float)
        idx = _normalize_trade_dates(pd.Series(list(realised_sigma_annual.keys())))
        vals = pd.to_numeric(list(realised_sigma_annual.values()), errors='coerce')
        s = pd.Series(vals, index=idx.values)
        s = s[s.index < session_iso]
        s = s[~s.index.duplicated(keep='last')].sort_index()
        return s
    if 'realised_sigma_annual' in history_df.columns:
        sub = history_df[history_df['symbol'] == 'VXN'] if 'symbol' in history_df.columns else history_df
        sub = sub.copy()
        sub['_td'] = _normalize_trade_dates(sub['trade_date'])
        sub = sub[sub['_td'] < session_iso].sort_values('_td')
        s = pd.Series(
            pd.to_numeric(sub['realised_sigma_annual'].values, errors='coerce'),
            index=sub['_td'].values,
        )
        return s[~s.index.duplicated(keep='last')]
    return None


def iv_features_at(
    ts_et: datetime.datetime | pd.Timestamp | str,
    nq_price: float,
    realised_sigma_annual: float | pd.Series | Mapping[Any, float] | None,
    history_df: pd.DataFrame,
) -> dict[str, float]:
    """Compute causal Tier 1 IV features at timestamp ts_et.

    Parameters
    ----------
    ts_et : datetime | pd.Timestamp | str
        Evaluation timestamp in ET (naive assumed ET; tz-aware converted to ET).
    nq_price : float
        Current NQ price used to convert annualised VXN % into daily expected points.
    realised_sigma_annual : pd.Series | Mapping | float | None
        Annualised realised volatility in VXN percentage points (e.g. 22.5 for 22.5%).
        To compute vrp_z (a rolling 60-session z-score), pass a date-indexed Series or
        mapping of prior daily annualised realised sigmas (only dates < session_date
        are read), or provide a 'realised_sigma_annual' column in history_df. If only
        a scalar is passed without historical daily values, vrp_z is NaN.
    history_df : pd.DataFrame
        Daily IV history with columns ('trade_date', 'symbol', 'close').

    Returns
    -------
    dict with keys:
      - iv_expected_move_pts: nq_price * (prior_VXN_close / 100) / sqrt(252)
      - iv_term_ratio: prior_VIX1D_close / prior_VIX_close (same latest usable date)
      - iv_term_ratio_pct_roll60: causal empirical percentile in (0, 1] over the last
        60 finite sessions of iv_term_ratio (< session_date); NaN until 60 sessions exist
      - vrp_z: rolling 60-session z-score of (VXN_close - realised_sigma_annual) over
        sessions < session_date; NaN until 60 aligned finite sessions exist
    """
    out = {
        'iv_expected_move_pts': np.nan,
        'iv_term_ratio': np.nan,
        'iv_term_ratio_pct_roll60': np.nan,
        'vrp_z': np.nan,
    }

    if history_df is None or history_df.empty:
        return out

    session_iso = session_date_of(ts_et).isoformat()

    # Strictly causal filter: ONLY daily closes with trade_date < session_date(ts_et).
    # Never read open/high/low (same-day open publication time is unverified).
    df = history_df[['trade_date', 'symbol', 'close']].copy()
    df['trade_date'] = _normalize_trade_dates(df['trade_date'])
    df = df[df['trade_date'] < session_iso]
    if df.empty:
        return out

    df['close'] = pd.to_numeric(df['close'], errors='coerce')
    df = df.sort_values('trade_date')
    closes = df.pivot_table(index='trade_date', columns='symbol', values='close', aggfunc='last').sort_index()

    # 1. Expected move in NQ points from latest prior VXN close
    vxn_series = closes['VXN'].dropna() if 'VXN' in closes.columns else pd.Series(dtype=float)
    if not vxn_series.empty and nq_price is not None and np.isfinite(nq_price) and float(nq_price) > 0:
        vxn_last = float(vxn_series.iloc[-1])
        if np.isfinite(vxn_last) and vxn_last > 0:
            out['iv_expected_move_pts'] = float(nq_price) * (vxn_last / 100.0) / math.sqrt(TRADING_DAYS_PER_YEAR)

    # 2 & 3. Term ratio (VIX1D / VIX) and causal 60-session rolling percentile
    # Pair VIX1D and VIX on common dates; ignore VIX-only US equity holiday rows
    # (e.g. Labor Day 2026-09-07 where CBOE published VIX but neither VIX1D nor VXN).
    if 'VIX1D' in closes.columns and 'VIX' in closes.columns:
        valid_vix = closes['VIX'].where(closes['VIX'] > 0)
        ratio_series = (closes['VIX1D'] / valid_vix).replace([np.inf, -np.inf], np.nan).dropna()
        latest_vxn_date = vxn_series.index[-1] if not vxn_series.empty else None
        if not ratio_series.empty and (latest_vxn_date is None or ratio_series.index[-1] >= latest_vxn_date):
            cur_ratio = float(ratio_series.iloc[-1])
            out['iv_term_ratio'] = cur_ratio
            if len(ratio_series) >= ROLL_WINDOW_SESSIONS:
                win = ratio_series.iloc[-ROLL_WINDOW_SESSIONS:].to_numpy(dtype=float)
                out['iv_term_ratio_pct_roll60'] = float(np.mean(win <= cur_ratio))

    # 4. VRP z-score: rolling 60-session z-score of (VXN - annualised realised sigma)
    if 'VXN' in closes.columns:
        sigma_series = _extract_realised_sigma_series(realised_sigma_annual, history_df, session_iso)
        if sigma_series is not None and not sigma_series.empty:
            vxn_s = closes['VXN'].dropna()
            aligned = pd.concat([vxn_s.rename('vxn'), sigma_series.rename('sig')], axis=1, join='inner').dropna()
            aligned = aligned.sort_index()
            if len(aligned) >= ROLL_WINDOW_SESSIONS:
                vrp = (aligned['vxn'] - aligned['sig']).iloc[-ROLL_WINDOW_SESSIONS:]
                cur_vrp = float(vrp.iloc[-1])
                if (
                    realised_sigma_annual is not None
                    and not isinstance(realised_sigma_annual, (pd.Series, Mapping))
                    and np.isfinite(realised_sigma_annual)
                ):
                    # If caller passed scalar current realised sigma alongside history_df column
                    cur_vrp = float(aligned['vxn'].iloc[-1]) - float(realised_sigma_annual)
                sd = float(vrp.std(ddof=1))
                if np.isfinite(sd) and sd > 0:
                    out['vrp_z'] = float((cur_vrp - float(vrp.mean())) / sd)

    return out
