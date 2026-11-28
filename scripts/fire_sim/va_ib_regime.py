"""Causal va_ib regime (balance vs expansion) -- the ONE implementation (hr-022), shared by the research
(setup_capture_landing / setup_capture_arming / regime_forward) and the live L1 Sim1 gate's sidecar
(scripts/regime_live/regime_sidecar.py). numpy/pandas only, so it runs under the server's venv.
Moved verbatim from setup_capture_landing.py on 2026-11-27 (incl. the Opus audit MF-2 RTH mask fix)."""
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

ET = ZoneInfo('America/New_York')


def annotate_bars_eff_day(bars_df):
    """Add ts_sec, eff_d (CME session date: bars at/after 18:00 belong to the next trading day; Friday evening -> Monday)
    and et_min to 1-min bars (ts naive ET or tz-aware). Returns a new, sorted, de-duplicated frame."""
    bars_df = bars_df.copy()
    bars_df['ts'] = pd.to_datetime(bars_df['ts'])
    bars_df = bars_df.drop_duplicates(subset=['ts'], keep='last').sort_values('ts').reset_index(drop=True)
    if bars_df['ts'].dt.tz is None:
        ts_et = bars_df['ts'].dt.tz_localize(ET, ambiguous='infer', nonexistent='shift_forward')
    else:
        ts_et = bars_df['ts'].dt.tz_convert(ET)
    bars_df['ts_sec'] = (ts_et.dt.as_unit('ns').astype('int64') // 1_000_000_000).astype(np.int64)
    hm_b = ts_et.dt.hour * 60 + ts_et.dt.minute
    dow_b = ts_et.dt.dayofweek
    shift_days = np.where(hm_b >= 1080, np.where(dow_b == 4, 3, 1), np.where(dow_b == 6, 1, np.where(dow_b == 5, 2, 0)))
    bars_df['eff_d'] = (ts_et + pd.to_timedelta(shift_days, unit='D')).dt.date.astype(str)
    bars_df['et_min'] = hm_b.astype(np.int32)
    return bars_df


def bars_dict_by_eff_day(bars_df):
    """Annotated bars (annotate_bars_eff_day) -> {eff_d: {ts_sec, et_min, open, high, low, close, vol}}."""
    out = {}
    for d, g in bars_df.groupby('eff_d', sort=True):
        out[d] = {
            'ts_sec': g['ts_sec'].to_numpy(dtype=np.int64),
            'et_min': g['et_min'].to_numpy(dtype=np.int32),
            'open': g['open'].to_numpy(dtype=np.float64),
            'high': g['high'].to_numpy(dtype=np.float64),
            'low': g['low'].to_numpy(dtype=np.float64),
            'close': g['close'].to_numpy(dtype=np.float64),
            'vol': g['vol'].to_numpy(dtype=np.float64),
        }
    return out


def va_map_from_df(va_df):
    """developing_value_log rows -> {trade_date: {poc, vah, val, pdh, pdl, pdc}}."""
    va_map = {}
    for r in va_df.itertuples():
        va_map[str(r.trade_date)] = {
            'poc': float(r.poc), 'vah': float(r.vah), 'val': float(r.val),
            'pdh': float(r.session_high), 'pdl': float(r.session_low), 'pdc': float(r.session_close),
        }
    return va_map


def get_prior_va(va_map, sorted_va_dates, eff_d):
    """Return strictly prior session's developing_value_log row (trade_date < eff_d)."""
    idx = int(np.searchsorted(sorted_va_dates, eff_d, side='left')) - 1
    if idx < 0:
        return None
    return va_map[sorted_va_dates[idx]]


def compute_causal_va_ib(day_bars, prior_va, t_cut_sec, session_name, consec_n=15):
    """Causal va_ib regime using ONLY bars with ts_sec < t_cut_sec (floor_min(fired_at)).

    Returns (regime, sub_tag, meta_dict):
      - regime: 'EXPANSION' | 'BALANCE' | 'MISSING'
      - sub_tag: 'EXPANSION_UP' | 'EXPANSION_DN' | 'IN_PDVA_BALANCE' | 'SHIFTED_OR_CONTAINED_BALANCE' | 'MISSING'
    """
    if day_bars is None or prior_va is None:
        return 'MISSING', 'MISSING', {}

    ts_sec = day_bars['ts_sec']
    m = ts_sec < t_cut_sec
    if m.sum() == 0:
        return 'BALANCE', 'IN_PDVA_BALANCE', {}

    em = day_bars['et_min'][m]
    cl = day_bars['close'][m]
    hi = day_bars['high'][m]
    lo = day_bars['low'][m]

    if session_name == 'RTH':
        ms = (em >= 570) & (em < 1080)   # RTH-date bars only (Opus audit MF-2): the eff_d array starts with the prior evening's 18:00-23:59 bars (et_min >= 1080)
    else:
        ms = (em >= 1080) | (em < 570)
    if ms.sum() == 0:
        return 'BALANCE', 'IN_PDVA_BALANCE', {}

    cl_s = cl[ms]
    em_s = em[ms]
    last_close = float(cl_s[-1])
    last_em = int(em_s[-1])
    pd_val, pd_vah = float(prior_va['val']), float(prior_va['vah'])

    # Consecutive closes outside [pd_val, pd_vah] up to t_cut_sec
    consec_above = 0
    for c in cl_s[::-1]:
        if c > pd_vah:
            consec_above += 1
        else:
            break
    consec_below = 0
    for c in cl_s[::-1]:
        if c < pd_val:
            consec_below += 1
        else:
            break

    ib_high, ib_low = np.nan, np.nan
    if session_name == 'RTH' and last_em >= 630:
        m_ib = (em >= 570) & (em < 630)
        if m_ib.sum() > 0:
            ib_high = float(hi[m_ib].max())
            ib_low = float(lo[m_ib].min())

    # Causal va_ib rule (Amendment 2)
    is_exp_up = consec_above >= consec_n
    is_exp_dn = consec_below >= consec_n
    if session_name == 'RTH' and last_em >= 630 and not np.isnan(ib_high):
        is_exp_up = is_exp_up and (last_close > ib_high)
        is_exp_dn = is_exp_dn and (last_close < ib_low)

    if is_exp_up:
        return 'EXPANSION', 'EXPANSION_UP', {'ib_high': ib_high, 'ib_low': ib_low, 'consec_above': consec_above, 'consec_below': consec_below}
    if is_exp_dn:
        return 'EXPANSION', 'EXPANSION_DN', {'ib_high': ib_high, 'ib_low': ib_low, 'consec_above': consec_above, 'consec_below': consec_below}

    inside_pdva = (pd_val <= last_close <= pd_vah)
    sub_tag = 'IN_PDVA_BALANCE' if inside_pdva else 'SHIFTED_OR_CONTAINED_BALANCE'
    return 'BALANCE', sub_tag, {'ib_high': ib_high, 'ib_low': ib_low, 'consec_above': consec_above, 'consec_below': consec_below}
