#!/usr/bin/env python3
"""Setup Capture Report Card + Balance/Expansion Regime + Big-Day Factors (J154).

Prereg: docs/SETUP_CAPTURE_AND_BIG_DAY_PREREG_20261127.md (incl. Amendments 0, 1, 2)
Family: setup_capture_big_day_20261127 (Register row 209)

Strict rules observed:
- Never reads sealed window 2025-05-17..2026-06-14 or dates >= 2026-11-27.
- Blind forward streams masked via tournament.compute_blind_mask.
- Causal regime (va_ib) uses only bars with ts < floor_min(fired_at) and prior session's VA.
- Landing reversal threshold X = r * ADR20_sess(t-1) and tol = max(0.03*ADR20, 0.5*ATR15).
- hr-044 denominator floor: max(10.0, 0.05 * ADR20_sess(t-1)).
- Consistent net $ (1 MNQ: $2/pt - $2.00 RT commission) on both numerator and denominator.

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/setup_capture_landing.py --mode blind
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/setup_capture_landing.py --mode part2
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/setup_capture_landing.py --mode part1
"""
import argparse
import datetime as dt
import json
import math
import os
import subprocess
import sys
from collections import defaultdict
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MAIN_ROOT = '/home/mmoniz/trading-journal'
DATA_ROOT = ROOT if os.path.exists(os.path.join(ROOT, 'scratch', 'fire_sim', 'fires.parquet')) else MAIN_ROOT

for _p in (HERE, os.path.join(ROOT, 'scripts', 'msm')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import engine_b_ml as EB  # noqa: E402
import leaderboard as LB  # noqa: E402
import ovn_orderflow_full_review as OVN  # noqa: E402
import profit_capture as PC  # noqa: E402
import switch_day_replay as SD  # noqa: E402
import tournament as T  # noqa: E402

ET = ZoneInfo('America/New_York')
SEALED_START = '2025-05-17'
SEALED_END = '2026-06-14'
FORWARD_CUTOFF = '2026-11-27'
FIRE_SIM_START = '2026-07-09'
FIRE_SIM_END = '2026-11-25'
DISCOVERY_END = '2024-07-02'
CONFIRM_SPLIT_2026 = '2026-01-01'

PT_DOLLARS = 2.0
RT_COMM = 2.0
TRAILING_ADR_N = 20
BOOT_SEED = 20261127
N_BOOT = 1000
BLOCK_DAYS = 5


def assert_non_sealed_and_pre_cutoff(dates, label='dates', forward_cutoff=FORWARD_CUTOFF):
    """Raise ValueError if any date is in sealed window or >= forward_cutoff (when set)."""
    s = pd.Series(list(dates)).astype(str).str.slice(0, 10)
    bad_seal = s[(s >= SEALED_START) & (s <= SEALED_END)]
    if len(bad_seal) > 0:
        raise ValueError(f'SEALED WINDOW VIOLATION in {label}: {bad_seal.iloc[0]} (n={len(bad_seal)})')
    if forward_cutoff is not None:
        bad_fwd = s[s >= forward_cutoff]
        if len(bad_fwd) > 0:
            raise ValueError(f'FORWARD CUTOFF VIOLATION in {label}: {bad_fwd.iloc[0]} (n={len(bad_fwd)})')


def _pg_connect():
    e = EB.load_env()
    import psycopg2
    return psycopg2.connect(
        host=e.get('DB_HOST', 'localhost'),
        port=int(e.get('DB_PORT', 5432)),
        dbname=e['DB_NAME'],
        user=e['DB_USER'],
        password=e['DB_PASSWORD'],
    )


def load_early_close_map(start_date='2023-01-01', end_date='2026-11-26'):
    """Load early close minutes (e.g. 780 for 13:00 ET) from server/services/marketCalendar.js."""
    cal_path = os.path.join(ROOT, 'server', 'services', 'marketCalendar.js')
    days = []
    cur = dt.date.fromisoformat(start_date)
    end_d = dt.date.fromisoformat(end_date)
    while cur <= end_d:
        if cur.weekday() < 5:
            days.append(cur.isoformat())
        cur += dt.timedelta(days=1)
    js = (
        f"import {{ getEarlyCloseMinute }} from {json.dumps('file://' + cal_path)};"
        f"const days = {json.dumps(days)};"
        "const out = {};"
        "for (const d of days) { const m = getEarlyCloseMinute(d); if (m !== null) out[d] = m; }"
        "console.log(JSON.stringify(out));"
    )
    res = subprocess.run(['node', '--input-type=module', '-e', js], capture_output=True, text=True, check=True)
    return {k: int(v) for k, v in json.loads(res.stdout.strip()).items()}


def load_causal_tables(forward_cutoff=FORWARD_CUTOFF):
    """Load non-sealed bars, developing_value_log, acd_daily_log, iv_daily_history, event_calendar."""
    fc_limit = forward_cutoff if forward_cutoff is not None else '2099-12-31'
    bar_ts_limit = '2026-11-26 18:00:00' if forward_cutoff == FORWARD_CUTOFF else f'{fc_limit} 18:00:00'
    conn = _pg_connect()
    try:
        va_df = pd.read_sql(
            """
            SELECT trade_date::text AS trade_date,
                   poc::float AS poc, vah::float AS vah, val::float AS val,
                   session_high::float AS session_high, session_low::float AS session_low,
                   session_close::float AS session_close
            FROM developing_value_log
            WHERE (trade_date < %s OR trade_date >= %s)
              AND trade_date < %s
            ORDER BY trade_date
            """,
            conn,
            params=(SEALED_START, '2026-06-15', fc_limit),
        )
        acd_df = pd.read_sql(
            """
            SELECT trade_date::text AS trade_date, day_type, profile_shape
            FROM acd_daily_log
            WHERE (trade_date < %s OR trade_date >= %s)
              AND trade_date < %s
            ORDER BY trade_date
            """,
            conn,
            params=(SEALED_START, '2026-06-15', fc_limit),
        )
        iv_df = pd.read_sql(
            """
            SELECT trade_date::text AS trade_date, symbol, close::float AS close
            FROM iv_daily_history
            WHERE symbol IN ('VIX', 'VIX1D', 'VIX9D')
              AND close > 0
              AND trade_date < %s
            ORDER BY trade_date
            """,
            conn,
            params=(fc_limit,),
        )
        ev_df = pd.read_sql(
            """
            SELECT event_date::text AS event_date, event_type
            FROM event_calendar
            WHERE event_date < %s
            ORDER BY event_date
            """,
            conn,
            params=(fc_limit,),
        )
        bars_df = pd.read_sql(
            """
            SELECT ts, open::float AS open, high::float AS high, low::float AS low,
                   close::float AS close,
                   COALESCE(bid_volume, 0)::float + COALESCE(ask_volume, 0)::float AS vol
            FROM price_bars_primary
            WHERE symbol = 'NQ'
              AND ts >= '2023-03-01 00:00:00'
              AND ts < %s
              AND (ts < '2025-05-16 18:00:00' OR ts >= '2026-06-14 18:00:00')
            ORDER BY ts ASC
            """,
            conn,
            params=(bar_ts_limit,),
        )
    finally:
        conn.close()

    assert_non_sealed_and_pre_cutoff(va_df['trade_date'], 'developing_value_log', forward_cutoff=forward_cutoff)
    assert_non_sealed_and_pre_cutoff(acd_df['trade_date'], 'acd_daily_log', forward_cutoff=forward_cutoff)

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
    bars_df = bars_df[~((bars_df['eff_d'] >= SEALED_START) & (bars_df['eff_d'] <= SEALED_END))].reset_index(drop=True)
    if forward_cutoff is not None:
        bars_df = bars_df[bars_df['eff_d'] < forward_cutoff].reset_index(drop=True)
    assert_non_sealed_and_pre_cutoff(bars_df['eff_d'], 'bars_eff_d', forward_cutoff=forward_cutoff)

    # Index bars by eff_d
    bars_by_day = {}
    for d, g in bars_df.groupby('eff_d', sort=True):
        bars_by_day[d] = {
            'ts_sec': g['ts_sec'].to_numpy(dtype=np.int64),
            'et_min': g['et_min'].to_numpy(dtype=np.int32),
            'open': g['open'].to_numpy(dtype=np.float64),
            'high': g['high'].to_numpy(dtype=np.float64),
            'low': g['low'].to_numpy(dtype=np.float64),
            'close': g['close'].to_numpy(dtype=np.float64),
            'vol': g['vol'].to_numpy(dtype=np.float64),
        }

    va_map = {}
    for r in va_df.itertuples():
        va_map[str(r.trade_date)] = {
            'poc': float(r.poc), 'vah': float(r.vah), 'val': float(r.val),
            'pdh': float(r.session_high), 'pdl': float(r.session_low), 'pdc': float(r.session_close),
        }

    acd_map = {}
    for r in acd_df.itertuples():
        acd_map[str(r.trade_date)] = {
            'day_type': str(r.day_type or ''),
            'profile_shape': str(r.profile_shape or ''),
        }

    iv_piv = iv_df.pivot(index='trade_date', columns='symbol', values='close').sort_index()
    ec_end = '2026-11-26' if forward_cutoff == FORWARD_CUTOFF else '2027-12-31'
    early_close_map = load_early_close_map('2023-01-01', ec_end)

    ev_map = defaultdict(set)
    for r in ev_df.itertuples():
        ev_map[str(r.event_date)].add(str(r.event_type))

    return {
        'bars_by_day': bars_by_day,
        'va_map': va_map,
        'acd_map': acd_map,
        'iv_piv': iv_piv,
        'ev_map': ev_map,
        'early_close_map': early_close_map,
    }


def compute_session_stats_and_causal_adr(bars_by_day, early_close_map):
    """Compute per-day RTH/GLX ranges, causal ADR20(t-1), and causal ATR15(t-1)."""
    sorted_days = sorted(bars_by_day.keys())
    rth_ranges = {}
    glx_ranges = {}
    rth_atr15_med = {}
    glx_atr15_med = {}

    for d in sorted_days:
        b = bars_by_day[d]
        em = b['et_min']
        ec = early_close_map.get(d, 960)
        m_rth = (em >= 570) & (em < ec)
        m_glx = (em >= 1080) | (em < 570)
        if m_rth.sum() >= 30:
            rth_ranges[d] = float(b['high'][m_rth].max() - b['low'][m_rth].min())
            # 15-min bar ranges within RTH
            bk = (em[m_rth] - 570) // 15
            hi_r, lo_r = b['high'][m_rth], b['low'][m_rth]
            b15 = [float(hi_r[bk == k].max() - lo_r[bk == k].min()) for k in np.unique(bk) if (bk == k).sum() >= 5]
            if b15:
                rth_atr15_med[d] = float(np.median(b15))
        if m_glx.sum() >= 60:
            glx_ranges[d] = float(b['high'][m_glx].max() - b['low'][m_glx].min())
            ts_g = b['ts_sec'][m_glx]
            bk = (ts_g - ts_g[0]) // 900
            hi_g, lo_g = b['high'][m_glx], b['low'][m_glx]
            b15 = [float(hi_g[bk == k].max() - lo_g[bk == k].min()) for k in np.unique(bk) if (bk == k).sum() >= 5]
            if b15:
                glx_atr15_med[d] = float(np.median(b15))

    causal = {}
    rth_hist, glx_hist = [], []
    rth_atr_hist, glx_atr_hist = [], []
    for d in sorted_days:
        causal[d] = {
            'adr20_rth': float(np.median(rth_hist[-TRAILING_ADR_N:])) if len(rth_hist) >= 5 else np.nan,
            'adr20_glx': float(np.median(glx_hist[-TRAILING_ADR_N:])) if len(glx_hist) >= 5 else np.nan,
            'atr15_rth': float(np.median(rth_atr_hist[-TRAILING_ADR_N:])) if len(rth_atr_hist) >= 5 else np.nan,
            'atr15_glx': float(np.median(glx_atr_hist[-TRAILING_ADR_N:])) if len(glx_atr_hist) >= 5 else np.nan,
            'rth_range': rth_ranges.get(d, np.nan),
            'glx_range': glx_ranges.get(d, np.nan),
        }
        # Append strictly AFTER recording causal[d] so today never leaks into ADR20(t-1)!
        if d in rth_ranges and d not in early_close_map:
            rth_hist.append(rth_ranges[d])
        if d in glx_ranges:
            glx_hist.append(glx_ranges[d])
        if d in rth_atr15_med and d not in early_close_map:
            rth_atr_hist.append(rth_atr15_med[d])
        if d in glx_atr15_med:
            glx_atr_hist.append(glx_atr15_med[d])
    return causal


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
        ms = em >= 570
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


def compute_landing_and_return(
    day_bars,
    t_start_sec,
    t_end_sec,
    session_end_sec,
    entry_px,
    side,
    adr20,
    atr15,
    prior_va,
    ib_levels,
    on_levels,
    r_mult=0.25,
):
    """Compute stop-survived/raw landing spot, structural match, and post-landing return metrics.

    Strictly uses bars in [t_start_sec, t_end_sec] for landing and (t_land, session_end_sec] for return.
    """
    out = {
        'avail_pts': 0.0, 'avail_net': -RT_COMM,
        'land_pts': 0.0, 'land_net': -RT_COMM,
        't_land_sec': np.nan, 'p_land': np.nan, 'censored_at_end': True,
        'land_struct': 'BELOW_FLOOR', 'land_dist_pts': np.nan, 'land_dist_adr': np.nan,
        'retrace_30m': np.nan, 'retrace_60m': np.nan, 'retrace_end': np.nan,
        'reentered_pdva_30m': np.nan, 'reentered_pdva_60m': np.nan, 'reentered_pdva_end': np.nan,
        'returned_poc_end': np.nan, 'returned_entry_end': np.nan,
        'time_to_reenter_pdva_min': np.nan,
    }
    if day_bars is None or np.isnan(adr20) or adr20 <= 0 or t_end_sec <= t_start_sec:
        return out

    ts = day_bars['ts_sec']
    hi = day_bars['high']
    lo = day_bars['low']
    cl = day_bars['close']

    m_path = (ts >= t_start_sec) & (ts <= t_end_sec)
    if m_path.sum() == 0:
        return out

    ts_p = ts[m_path]
    hi_p = hi[m_path]
    lo_p = lo[m_path]
    cl_p = cl[m_path]

    # Available favourable move on path
    if side > 0:
        fav_p = hi_p - entry_px
        max_fav = float(np.maximum(0.0, fav_p.max()))
    else:
        fav_p = entry_px - lo_p
        max_fav = float(np.maximum(0.0, fav_p.max()))

    out['avail_pts'] = max_fav
    out['avail_net'] = max_fav * PT_DOLLARS - RT_COMM

    # Peak-before-reversal landing spot (X = r_mult * adr20)
    rev_x = float(r_mult * adr20)
    run_ext = entry_px
    t_land_sec = int(ts_p[0])
    censored = True
    for i in range(len(ts_p)):
        if side > 0:
            if hi_p[i] > run_ext:
                run_ext = float(hi_p[i])
                t_land_sec = int(ts_p[i])
            if (run_ext - float(lo_p[i])) >= rev_x and run_ext > entry_px:
                censored = False
                break
        else:
            if lo_p[i] < run_ext:
                run_ext = float(lo_p[i])
                t_land_sec = int(ts_p[i])
            if (float(hi_p[i]) - run_ext) >= rev_x and run_ext < entry_px:
                censored = False
                break

    land_pts = max(0.0, (run_ext - entry_px) * side)
    out['land_pts'] = land_pts
    out['land_net'] = land_pts * PT_DOLLARS - RT_COMM
    out['t_land_sec'] = t_land_sec
    out['p_land'] = run_ext
    out['censored_at_end'] = bool(censored)

    floor_pts = max(10.0, 0.05 * adr20)
    if land_pts < floor_pts:
        return out

    # Map P_land to causal structure within tol = max(0.03*ADR20, 0.5*ATR15)
    atr_eff = float(atr15) if not np.isnan(atr15) else 0.0
    tol = max(0.03 * adr20, 0.5 * atr_eff)
    candidates = []
    if prior_va is not None:
        pd_val, pd_vah, pd_poc = prior_va['val'], prior_va['vah'], prior_va['poc']
        opp_edge = pd_vah if side > 0 else pd_val
        near_edge = pd_val if side > 0 else pd_vah
        candidates.append((1, 'OPP_PDVA_EDGE', opp_edge))
        candidates.append((2, 'PD_POC', pd_poc))
        candidates.append((3, 'NEAR_PDVA_EDGE', near_edge))
        candidates.append((4, 'PD_HIGH_LOW', prior_va['pdh'] if side > 0 else prior_va['pdl']))
    if ib_levels is not None and not np.isnan(ib_levels[0]):
        ib_h, ib_l = ib_levels
        ib_r = ib_h - ib_l
        candidates.append((5, 'IB_EDGE', ib_h if side > 0 else ib_l))
        for k_ext in (0.5, 1.0, 1.5, 2.0):
            lvl = (ib_h + k_ext * ib_r) if side > 0 else (ib_l - k_ext * ib_r)
            candidates.append((6, f'IB_EXT_{k_ext:.1f}', lvl))
    if on_levels is not None and not np.isnan(on_levels[0]):
        on_h, on_l = on_levels
        candidates.append((7, 'ONH_ONL', on_h if side > 0 else on_l))

    best = None
    for prio, name, lvl in candidates:
        dist = abs(run_ext - lvl)
        if dist <= tol:
            key = (round(dist, 4), prio)
            if best is None or key < best[0]:
                best = (key, name, run_ext - lvl)
    if best is not None:
        out['land_struct'] = best[1]
        out['land_dist_pts'] = float(best[2])
        out['land_dist_adr'] = float(best[2] / adr20)
    else:
        overshoot_adr = land_pts / adr20
        if overshoot_adr < 0.25:
            z = 'UNMAPPED_<0.25ADR'
        elif overshoot_adr < 0.50:
            z = 'UNMAPPED_0.25-0.5ADR'
        elif overshoot_adr < 1.00:
            z = 'UNMAPPED_0.5-1.0ADR'
        else:
            z = 'UNMAPPED_>1.0ADR'
        out['land_struct'] = z
        out['land_dist_pts'] = float(land_pts)
        out['land_dist_adr'] = float(overshoot_adr)

    # RETURN metrics (only on uncensored landings clearing floor)
    if not censored:
        m_ret = (ts > t_land_sec) & (ts <= session_end_sec)
        if m_ret.sum() > 0:
            ts_r = ts[m_ret]
            cl_r = cl[m_ret]
            for h_name, h_sec in (('30m', 1800), ('60m', 3600), ('end', int(session_end_sec - t_land_sec))):
                t_lim = min(t_land_sec + h_sec, session_end_sec)
                mh = ts_r <= t_lim
                if mh.sum() == 0:
                    continue
                c_last = float(cl_r[mh][-1])
                retrace = ((run_ext - c_last) * side) / land_pts
                out[f'retrace_{h_name}'] = float(retrace)
                if prior_va is not None:
                    pd_val, pd_vah, pd_poc = prior_va['val'], prior_va['vah'], prior_va['poc']
                    outside_at_land = (run_ext > pd_vah) or (run_ext < pd_val)
                    if outside_at_land:
                        in_va = (cl_r[mh] >= pd_val) & (cl_r[mh] <= pd_vah)
                        out[f'reentered_pdva_{h_name}'] = bool(in_va.any())
                        if h_name == 'end' and in_va.any():
                            first_idx = int(np.argmax(in_va))
                            out['time_to_reenter_pdva_min'] = float((ts_r[mh][first_idx] - t_land_sec) / 60.0)
                    if h_name == 'end':
                        if side > 0:
                            out['returned_poc_end'] = bool((cl_r[mh] <= pd_poc).any())
                            out['returned_entry_end'] = bool((cl_r[mh] <= entry_px).any())
                        else:
                            out['returned_poc_end'] = bool((cl_r[mh] >= pd_poc).any())
                            out['returned_entry_end'] = bool((cl_r[mh] >= entry_px).any())
    return out


def load_clean_fire_sim_universe(include_outcomes=False):
    """Load clean, cluster-primary, unmasked fire_sim fires (2026-07-09..2026-11-25)."""
    f_path = os.path.join(DATA_ROOT, 'scratch', 'fire_sim', 'fires.parquet')
    df = pd.read_parquet(f_path)
    df['eff_session_date'] = df['session_date'].fillna(df['trade_date']).astype(str).str.slice(0, 10)
    df = df[(df['eff_session_date'] >= FIRE_SIM_START) & (df['eff_session_date'] <= FIRE_SIM_END)].copy()
    assert_non_sealed_and_pre_cutoff(df['eff_session_date'], 'fires.parquet')

    # Clean unmasked filters (Amendment 1 & 2, matching leaderboard.py)
    basis_cols = [
        'ib_window_stale_basis', 'stale_entry_price_basis',
        'late_fill_past_expiry_basis', 'bad_bars_basis', 'stale_levels_basis',
    ]
    mask = (
        df['origin_status'].isin(['ACTIVE', 'SHADOW'])
        & df['is_cluster_primary'].fillna(False).astype(bool)
        & df['pass_real'].fillna(False).astype(bool)
        & (df['create_lag_min'].isna() | (df['create_lag_min'] <= 5.0))
        & (df['sim_exit_model'] != 'PLACEHOLDER_TARGET')
        & (df['eff_session_date'] >= FIRE_SIM_START)
        & (df['eff_session_date'] <= FIRE_SIM_END)
    )
    for bc in basis_cols:
        if bc in df.columns:
            mask &= ~df[bc].fillna(False).astype(bool)

    df = df[mask].copy().reset_index(drop=True)
    bm = T.compute_blind_mask(df)
    df = df[~bm].copy().reset_index(drop=True)

    # Setup family mapping via leaderboard.py
    cls_map = LB.load_setup_classification(df['setup_type'].unique().tolist())
    def _fam(row):
        st = str(row['setup_type'])
        info = cls_map.get(st, {})
        kind = info.get('kind', str(row.get('kind', 'OTHER')))
        if kind == 'MARKET_MECHANICS':
            return info.get('mm_family') or st
        return f"{kind}|{row.get('bet_class', 'UNCLASSIFIED')}"
    df['setup_family'] = df.apply(_fam, axis=1)

    o_path = os.path.join(DATA_ROOT, 'scratch', 'fire_sim', 'fire_sim_outcomes.parquet')
    if include_outcomes:
        o_cols = [
            'id', 'valid_geometry', 'filled_LIVE', 'fill_mode_LIVE', 'outcome_LIVE',
            'dollars_LIVE', 'entry_LIVE', 'exit_LIVE', 't_entry_LIVE', 't_exit_LIVE',
            'mae_pts_LIVE', 'mfe_pts_LIVE',
        ]
    else:
        # Outcome-blind: ONLY filled_LIVE for fill-rate reporting (no P&L, no exit, no MFE/MAE)
        o_cols = ['id', 'valid_geometry', 'filled_LIVE']
    o_df = pd.read_parquet(o_path, columns=o_cols).drop_duplicates(subset=['id'])
    df = df.merge(o_df, on='id', how='inner')
    df = df[df['valid_geometry'].fillna(False).astype(bool)].copy().reset_index(drop=True)
    return df


def ts_to_et_sec(ts_series):
    """Convert timestamp series (UTC or naive ET) to unix epoch seconds."""
    s = pd.to_datetime(ts_series, format='mixed')
    if s.dt.tz is None:
        s = s.dt.tz_localize(ET, ambiguous='infer', nonexistent='shift_forward')
    else:
        s = s.dt.tz_convert(ET)
    return (s.dt.as_unit('ns').astype('int64') // 1_000_000_000).to_numpy(dtype=np.int64)


def session_end_unix_sec(eff_d, session_name, early_close_map):
    """Return session end unix seconds (RTH: min(16:00, early_close) ET; GLX: 09:30 ET)."""
    d_obj = dt.date.fromisoformat(eff_d)
    if session_name == 'RTH':
        ec_min = early_close_map.get(eff_d, 960)
        hh, mm = ec_min // 60, ec_min % 60
        return int(dt.datetime(d_obj.year, d_obj.month, d_obj.day, hh, mm, 0, tzinfo=ET).timestamp())
    return int(dt.datetime(d_obj.year, d_obj.month, d_obj.day, 9, 30, 0, tzinfo=ET).timestamp())


def run_blind_mode(ctx):
    """Step 1: Outcome-blind regime counts, day-label distributions, and fill rates."""
    print('=== STEP 1: OUTCOME-BLIND TABLES (ZERO P&L / OUTCOME READS) ===')
    causal = compute_session_stats_and_causal_adr(ctx['bars_by_day'], ctx['early_close_map'])
    sorted_va_dates = sorted(ctx['va_map'].keys())

    # 1. Day-label distribution across J125 Discovery / Confirm 2024-25 / Confirm 2026
    mf_path = os.path.join(DATA_ROOT, 'scratch', 'situation_discovery', 'minute_features.parquet')
    mf_days = pd.read_parquet(mf_path, columns=['eff_session_date', 'split']).drop_duplicates()
    mf_days['eff_session_date'] = mf_days['eff_session_date'].astype(str)
    assert_non_sealed_and_pre_cutoff(mf_days['eff_session_date'], 'minute_features_days')

    rows_d = []
    for r in mf_days.itertuples():
        d = r.eff_session_date
        if d in ctx['early_close_map']:
            continue
        c = causal.get(d, {})
        rth_r, adr_r = c.get('rth_range', np.nan), c.get('adr20_rth', np.nan)
        glx_r, adr_g = c.get('glx_range', np.nan), c.get('adr20_glx', np.nan)
        era = 'DISCOVERY' if r.split == 'DISCOVERY' else ('CONFIRM_2026' if d >= CONFIRM_SPLIT_2026 else 'CONFIRM_2024_25')
        rows_d.append({
            'eff_session_date': d,
            'era': era,
            'rth_norm': rth_r / adr_r if (not np.isnan(rth_r) and not np.isnan(adr_r) and adr_r > 0) else np.nan,
            'glx_norm': glx_r / adr_g if (not np.isnan(glx_r) and not np.isnan(adr_g) and adr_g > 0) else np.nan,
        })
    ddf = pd.DataFrame(rows_d)
    disc_rth = ddf.loc[ddf['era'] == 'DISCOVERY', 'rth_norm'].dropna()
    disc_glx = ddf.loc[ddf['era'] == 'DISCOVERY', 'glx_norm'].dropna()
    rth_q33, rth_q67 = float(np.quantile(disc_rth, 1/3)), float(np.quantile(disc_rth, 2/3))
    glx_q33, glx_q67 = float(np.quantile(disc_glx, 1/3)), float(np.quantile(disc_glx, 2/3))
    print(f'\n[Day Labels] DISCOVERY-frozen RTH cuts: P33={rth_q33:.3f}, P67={rth_q67:.3f} | GLX cuts: P33={glx_q33:.3f}, P67={glx_q67:.3f}')
    for col, q33, q67, lbl in (('rth_norm', rth_q33, rth_q67, 'RTH'), ('glx_norm', glx_q33, glx_q67, 'GLX')):
        print(f'  {lbl} Terciles (excl. early closes):')
        for era in ('DISCOVERY', 'CONFIRM_2024_25', 'CONFIRM_2026'):
            sub = ddf.loc[ddf['era'] == era, col].dropna()
            s_cnt = int((sub < q33).sum())
            m_cnt = int(((sub >= q33) & (sub < q67)).sum())
            b_cnt = int((sub >= q67).sum())
            print(f'    {era:16s}: N={len(sub):3d} -> SMALL={s_cnt:3d}, MID={m_cnt:3d}, BIG={b_cnt:3d}')

    # 2. Fire-sim regime counts & fill rates
    fires = load_clean_fire_sim_universe(include_outcomes=False)
    fired_sec = ts_to_et_sec(fires['fired_at'])
    floor_sec = (fired_sec // 60) * 60
    regimes = []
    for i in range(len(fires)):
        d = str(fires['eff_session_date'].iloc[i])
        sess = str(fires['session'].iloc[i])
        pva = get_prior_va(ctx['va_map'], sorted_va_dates, d)
        reg, _, _ = compute_causal_va_ib(ctx['bars_by_day'].get(d), pva, int(floor_sec[i]), sess)
        regimes.append(reg)
    fires['va_ib'] = regimes

    print(f'\n[Fire_sim Regime Counts & Fill Rates] Clean unmasked primaries: N={len(fires)}')
    for (orig, sess), g in fires.groupby(['origin_status', 'session']):
        vc = g['va_ib'].value_counts().to_dict()
        fr = float(g['filled_LIVE'].mean() * 100.0)
        fr_lim = float(g.loc[g['wants_market_entry'] == 0, 'filled_LIVE'].mean() * 100.0) if (g['wants_market_entry'] == 0).any() else np.nan
        print(f'  {orig:6s} {sess:6s}: N={len(g):4d} | va_ib={vc} | fill_rate={fr:.1f}% (limit-only={fr_lim:.1f}%)')

    print('\n[Regime Counts by Setup Family (N>=20 total, ACTIVE+SHADOW combined)]')
    for (sess, fam), g in fires.groupby(['session', 'setup_family']):
        if len(g) < 20:
            continue
        vc = g['va_ib'].value_counts().to_dict()
        act_n = int((g['origin_status'] == 'ACTIVE').sum())
        shd_n = int((g['origin_status'] == 'SHADOW').sum())
        fr = float(g['filled_LIVE'].mean() * 100.0)
        print(f'  {sess:6s} | {fam:32s} | N={len(g):4d} (A={act_n:3d}/S={shd_n:4d}) | BAL={vc.get("BALANCE",0):4d} EXP={vc.get("EXPANSION",0):4d} | fill={fr:5.1f}%')


# ---------------------------------------------------------------------------
# PART 2: Pre-Open & 10:00 Factors Predicting Big Days & Expansion Days
# ---------------------------------------------------------------------------

def _block_boot_delta(y, p0, p1, dates, metric='r2', n_boot=N_BOOT, seed=BOOT_SEED):
    """5-day block bootstrap for OOS delta R2 or delta AUC (M1 - M0)."""
    rng = np.random.default_rng(seed)
    n = len(y)
    # Build contiguous 5-day blocks
    blocks = [np.arange(i, min(i + BLOCK_DAYS, n)) for i in range(0, n, BLOCK_DAYS)]
    nb = len(blocks)

    def _score(idx):
        yi, p0i, p1i = y[idx], p0[idx], p1[idx]
        if metric == 'r2':
            tss = np.sum((yi - yi.mean()) ** 2)
            if tss <= 0:
                return 0.0
            r2_0 = 1.0 - np.sum((yi - p0i) ** 2) / tss
            r2_1 = 1.0 - np.sum((yi - p1i) ** 2) / tss
            return float(r2_1 - r2_0)
        if len(np.unique(yi)) < 2:
            return 0.0
        return float(roc_auc_score(yi, p1i) - roc_auc_score(yi, p0i))

    obs = _score(np.arange(n))
    boots = np.empty(n_boot, dtype=float)
    for b in range(n_boot):
        pick = rng.integers(0, nb, size=nb)
        idx = np.concatenate([blocks[k] for k in pick])
        boots[b] = _score(idx)
    ci_lo, ci_hi = float(np.quantile(boots, 0.025)), float(np.quantile(boots, 0.975))
    # Two-sided bootstrap p-value around 0
    p_val = float(2.0 * min((boots <= 0).mean(), (boots >= 0).mean()))
    p_val = min(1.0, max(p_val, 1.0 / (n_boot + 1)))
    return obs, ci_lo, ci_hi, p_val


def build_part2_day_factors(ctx, causal=None):
    """Build causal Part 2 day-level factor DataFrame (reused by Part 2, Part 3 arming, and regime_forward)."""
    if causal is None:
        causal = compute_session_stats_and_causal_adr(ctx['bars_by_day'], ctx['early_close_map'])
    sorted_va_dates = sorted(ctx['va_map'].keys())

    mf_path = os.path.join(DATA_ROOT, 'scratch', 'situation_discovery', 'minute_features.parquet')
    mf = pd.read_parquet(mf_path, columns=['eff_session_date', 'sess_min', 'is_rth', 'speed_dur_z', 'velocity_30m_z', 'range_so_far_z', 'vix1d_vix_pct_v2', 'volume_rel_z', 'split'])
    mf['eff_session_date'] = mf['eff_session_date'].astype(str)
    assert_non_sealed_and_pre_cutoff(mf['eff_session_date'], 'minute_features')

    # Extract T0 (sess_min == 929) and T1 (sess_min == 959) snapshots
    t0_mf = mf[mf['sess_min'] == 929].drop_duplicates('eff_session_date').set_index('eff_session_date')
    t1_mf = mf[mf['sess_min'] == 959].drop_duplicates('eff_session_date').set_index('eff_session_date')
    day_meta = mf[['eff_session_date', 'split']].drop_duplicates('eff_session_date').sort_values('eff_session_date')

    iv_piv = ctx['iv_piv']
    iv_dates = iv_piv.index.astype(str).tolist()
    sorted_acd_dates = sorted(ctx['acd_map'].keys())

    records = []
    for r in day_meta.itertuples():
        d = r.eff_session_date
        if d in ctx['early_close_map']:
            continue
        b = ctx['bars_by_day'].get(d)
        c = causal.get(d, {})
        pva = get_prior_va(ctx['va_map'], sorted_va_dates, d)
        if b is None or pva is None or np.isnan(c.get('adr20_rth', np.nan)):
            continue
        adr_rth = c['adr20_rth']
        adr_glx = c['adr20_glx']
        rth_r = c['rth_range']
        glx_r = c['glx_range']
        if np.isnan(rth_r) or adr_rth <= 0:
            continue

        em = b['et_min']
        hi, lo, cl = b['high'], b['low'], b['close']
        m_or = (em >= 570) & (em < 600)
        m_post10 = (em >= 600) & (em < 960)
        or_range = float(hi[m_or].max() - lo[m_or].min()) if m_or.sum() > 0 else np.nan
        post10_range = float(hi[m_post10].max() - lo[m_post10].min()) if m_post10.sum() > 0 else np.nan

        # Day-level va_ib expansion label (did RTH achieve va_ib == EXPANSION at any minute in RTH / post-10:00?)
        m_rth = (em >= 570) & (em < 960)
        em_rth = em[m_rth]
        cl_rth = cl[m_rth]
        hi_rth = hi[m_rth]
        lo_rth = lo[m_rth]
        m_ib = (em_rth >= 570) & (em_rth < 630)
        ib_h = float(hi_rth[m_ib].max()) if m_ib.sum() > 0 else np.nan
        ib_l = float(lo_rth[m_ib].min()) if m_ib.sum() > 0 else np.nan

        exp_any, exp_post10 = 0, 0
        ca, cb = 0, 0
        for j in range(len(cl_rth)):
            cj, ej = float(cl_rth[j]), int(em_rth[j])
            ca = ca + 1 if cj > pva['vah'] else 0
            cb = cb + 1 if cj < pva['val'] else 0
            is_exp = (ca >= 15 and (ej < 630 or np.isnan(ib_h) or cj > ib_h)) or (cb >= 15 and (ej < 630 or np.isnan(ib_l) or cj < ib_l))
            if is_exp:
                exp_any = 1
                if ej >= 600:
                    exp_post10 = 1

        # Pre-open T0 factors (strictly prior close for IV & prior day type)
        k_iv = int(np.searchsorted(iv_dates, d, side='left')) - 1
        vix9d_vix = np.nan
        if k_iv >= 0:
            iv_row = iv_piv.iloc[k_iv]
            if pd.notna(iv_row.get('VIX9D')) and pd.notna(iv_row.get('VIX')) and iv_row['VIX'] > 0:
                vix9d_vix = float(iv_row['VIX9D'] / iv_row['VIX'])

        k_acd = int(np.searchsorted(sorted_acd_dates, d, side='left')) - 1
        prior_dt = ctx['acd_map'][sorted_acd_dates[k_acd]]['day_type'] if k_acd >= 0 else ''
        prior_trend = 1.0 if prior_dt == 'TREND' else 0.0

        m_pre = em < 570
        px_0929 = float(cl[m_pre][-1]) if m_pre.sum() > 0 else float(b['open'][m_rth][0])
        gap_abs_adr = abs(px_0929 - pva['pdc']) / adr_rth
        open_out_va = 1.0 if (px_0929 > pva['vah'] or px_0929 < pva['val']) else 0.0

        evs = ctx['ev_map'].get(d, set())
        is_macro = 1.0 if any(x in evs for x in ('CPI', 'NFP', 'FOMC_DECISION')) else 0.0
        dow = dt.date.fromisoformat(d).weekday()

        t0_r = t0_mf.loc[d] if d in t0_mf.index else None
        t1_r = t1_mf.loc[d] if d in t1_mf.index else None

        records.append({
            'eff_session_date': d,
            'split': str(r.split),
            'is_2026': d >= CONFIRM_SPLIT_2026,
            'log_rth_norm': math.log(max(rth_r / adr_rth, 1e-4)),
            'rth_norm': rth_r / adr_rth,
            'log_post10_norm': math.log(max(post10_range / adr_rth, 1e-4)) if not np.isnan(post10_range) else np.nan,
            'log_glx_norm': math.log(max(glx_r / adr_glx, 1e-4)) if (not np.isnan(glx_r) and not np.isnan(adr_glx) and adr_glx > 0) else np.nan,
            'exp_any': exp_any,
            'exp_post10': exp_post10,
            'vix1d_vix_pct_v2': float(t0_r['vix1d_vix_pct_v2']) if t0_r is not None else np.nan,
            'vix9d_vix': vix9d_vix,
            'ovn_range_z': float(t0_r['range_so_far_z']) if t0_r is not None else np.nan,
            'ovn_rvol_z': float(t0_r['volume_rel_z']) if t0_r is not None else np.nan,
            'gap_abs_adr': gap_abs_adr,
            'open_out_va': open_out_va,
            'prior_trend': prior_trend,
            'is_macro': is_macro,
            'is_mon_fri': 1.0 if dow in (0, 4) else 0.0,
            'or_size_adr': (or_range / adr_rth) if not np.isnan(or_range) else np.nan,
            'early_bar_rate_z': float(t1_r['speed_dur_z']) if t1_r is not None else np.nan,
            'early_rvol_z': float(t1_r['volume_rel_z']) if t1_r is not None else np.nan,
            'early_vel30_abs_z': abs(float(t1_r['velocity_30m_z'])) if t1_r is not None else np.nan,
        })

    df = pd.DataFrame(records).sort_values('eff_session_date').reset_index(drop=True)
    disc = df[df['split'] == 'DISCOVERY'].copy()
    q67_rth = float(np.quantile(disc['rth_norm'], 2.0 / 3.0))
    df['is_big_rth'] = (df['rth_norm'] >= q67_rth).astype(int)
    return df


def _fit_ols_standardized(disc_df, features, target):
    """Fit OLS on DISCOVERY rows only with DISCOVERY-only standardization and tercile cut points."""
    sub = disc_df[list(features) + [target]].dropna()
    if len(sub) < 20:
        raise ValueError(f'Insufficient DISCOVERY rows ({len(sub)}) for {target}')
    means = {f: float(sub[f].mean()) for f in features}
    stds = {f: max(float(sub[f].std()), 1e-8) for f in features}
    X = np.column_stack([np.ones(len(sub))] + [(sub[f].to_numpy(dtype=float) - means[f]) / stds[f] for f in features])
    y = sub[target].to_numpy(dtype=float)
    beta = np.linalg.lstsq(X, y, rcond=None)[0]
    preds = X @ beta
    q33, q67 = float(np.quantile(preds, 1.0 / 3.0)), float(np.quantile(preds, 2.0 / 3.0))
    return {
        'features': list(features),
        'target': target,
        'means': means,
        'stds': stds,
        'beta': [float(b) for b in beta],
        'q33': q33,
        'q67': q67,
        'n_disc': int(len(sub)),
    }


def _predict_ols_tercile(df, model):
    """Score rows using a frozen DISCOVERY-fit OLS model and DISCOVERY tercile cut points."""
    feats = model['features']
    n = len(df)
    preds = np.full(n, np.nan, dtype=float)
    terc = np.full(n, np.nan, dtype=float)
    ok = np.ones(n, dtype=bool)
    for f in feats:
        ok &= pd.to_numeric(df[f], errors='coerce').notna().to_numpy()
    if ok.any():
        cols = [np.ones(int(ok.sum()))]
        for f in feats:
            vals = pd.to_numeric(df.loc[ok, f], errors='coerce').to_numpy(dtype=float)
            cols.append((vals - model['means'][f]) / model['stds'][f])
        X = np.column_stack(cols)
        p = X @ np.asarray(model['beta'], dtype=float)
        preds[ok] = p
        t = np.where(p <= model['q33'], 1.0, np.where(p >= model['q67'], 3.0, 2.0))
        terc[ok] = t
    return preds, terc


def fit_t0_t1_models(day_df):
    """Fit Amendment 3 T0 and T1 OLS models + tercile cut points on DISCOVERY days only."""
    disc = day_df[day_df['split'] == 'DISCOVERY'].copy()
    m_t0 = _fit_ols_standardized(disc, ('vix1d_vix_pct_v2', 'ovn_rvol_z'), 'log_rth_norm')
    m_t1 = _fit_ols_standardized(disc, ('vix1d_vix_pct_v2', 'ovn_rvol_z', 'or_size_adr', 'early_rvol_z'), 'log_post10_norm')
    return {'t0': m_t0, 't1': m_t1}


def score_t0_t1_days(day_df, models):
    """Return copy of day_df with t0_pred, t0_tercile, t1_pred, t1_tercile."""
    out = day_df.copy()
    p0, t0 = _predict_ols_tercile(out, models['t0'])
    p1, t1 = _predict_ols_tercile(out, models['t1'])
    out['t0_pred'] = p0
    out['t0_tercile'] = t0
    out['t1_pred'] = p1
    out['t1_tercile'] = t1
    return out


def compute_vix1d_vix_pct_v2_map(iv_piv):
    """Compute strict-less 60-day prior-close VIX1D/VIX percentile per trade_date."""
    if iv_piv is None or 'VIX1D' not in iv_piv.columns or 'VIX' not in iv_piv.columns:
        return {}
    joined = iv_piv[['VIX1D', 'VIX']].dropna()
    ratios = (joined['VIX1D'] / joined['VIX']).astype(float)
    dates = np.array(ratios.index, dtype=str)
    vals = ratios.values
    out = {}
    for i, d_str in enumerate(dates):
        if i >= 61:
            cur = vals[i - 1]
            tail = vals[i - 61:i - 1]
            out[d_str] = float(np.mean(tail < cur))
    return out


def compute_session_rvol_z_map(bars_by_day, cutoff_min, lookback=20):
    """Causal log1p(cum_vol) z-score up to cutoff_min (e.g. 570 for <09:30, 600 for <10:00) over prior sessions."""
    sorted_days = sorted(bars_by_day.keys())
    hist = []
    out = {}
    for d in sorted_days:
        b = bars_by_day[d]
        em = b['et_min']
        m = (em >= 1080) | (em < cutoff_min)
        lv = float(np.log1p(max(0.0, float(b['vol'][m].sum())))) if m.sum() > 0 else np.nan
        if len(hist) >= 10 and np.isfinite(lv):
            arr = np.asarray(hist[-lookback:], dtype=float)
            sd = float(np.std(arr, ddof=1))
            if sd > 1e-6:
                out[d] = float(np.clip((lv - float(np.mean(arr))) / sd, -6.0, 6.0))
        if np.isfinite(lv):
            hist.append(lv)
    return out


def run_part2(ctx):
    """Step 4: Part 2 day-predictor nested tests beyond VIX1D/VIX."""
    print('=== PART 2: CAUSAL PREDICTORS OF BIG DAYS & EXPANSION DAYS ===')
    df = build_part2_day_factors(ctx)
    disc = df[df['split'] == 'DISCOVERY'].copy()
    conf = df[df['split'] != 'DISCOVERY'].copy()

    print(f'Days: DISCOVERY={len(disc)}, CONFIRM={len(conf)} (2024-25={int((~conf["is_2026"]).sum())}, 2026={int(conf["is_2026"].sum())})')
    print(f'RTH EXPANSION base rate: DISCOVERY={disc["exp_any"].mean()*100:.1f}%, CONFIRM={conf["exp_any"].mean()*100:.1f}%')

    t0_factors = ['vix9d_vix', 'ovn_range_z', 'ovn_rvol_z', 'gap_abs_adr', 'open_out_va', 'prior_trend', 'is_macro', 'is_mon_fri']
    t1_factors = ['or_size_adr', 'early_bar_rate_z', 'early_rvol_z', 'early_vel30_abs_z']

    test_specs = []
    for fac in t0_factors:
        test_specs.append(('T0', 'log_rth_norm', 'r2', fac))
        test_specs.append(('T0', 'is_big_rth', 'auc', fac))
        test_specs.append(('T0', 'exp_any', 'auc', fac))
    for fac in t1_factors:
        test_specs.append(('T1_10:00', 'log_post10_norm', 'r2', fac))
        test_specs.append(('T1_10:00', 'exp_post10', 'auc', fac))

    results = []
    for cp, target, metric, fac in test_specs:
        sub_d = disc[['vix1d_vix_pct_v2', fac, target]].dropna()
        sub_c = conf[['eff_session_date', 'is_2026', 'vix1d_vix_pct_v2', fac, target]].dropna()
        if len(sub_d) < 50 or len(sub_c) < 50:
            continue
        # Standardize on DISCOVERY only
        mu0, sd0 = sub_d['vix1d_vix_pct_v2'].mean(), max(sub_d['vix1d_vix_pct_v2'].std(), 1e-8)
        mu1, sd1 = sub_d[fac].mean(), max(sub_d[fac].std(), 1e-8)

        Xd0 = np.column_stack([np.ones(len(sub_d)), (sub_d['vix1d_vix_pct_v2'] - mu0) / sd0])
        Xd1 = np.column_stack([Xd0, (sub_d[fac] - mu1) / sd1])
        Xc0 = np.column_stack([np.ones(len(sub_c)), (sub_c['vix1d_vix_pct_v2'] - mu0) / sd0])
        Xc1 = np.column_stack([Xc0, (sub_c[fac] - mu1) / sd1])

        yd = sub_d[target].to_numpy(dtype=float)
        yc = sub_c[target].to_numpy(dtype=float)

        b0 = np.linalg.lstsq(Xd0, yd, rcond=None)[0]
        b1 = np.linalg.lstsq(Xd1, yd, rcond=None)[0]
        p0 = Xc0 @ b0
        p1 = Xc1 @ b1

        obs, lo, hi, pval = _block_boot_delta(yc, p0, p1, sub_c['eff_session_date'].values, metric=metric)
        # Sub-era sign check
        m24 = ~sub_c['is_2026'].values
        m26 = sub_c['is_2026'].values
        if metric == 'r2':
            def _r2d(m):
                tss = np.sum((yc[m] - yc[m].mean()) ** 2)
                return ((1 - np.sum((yc[m] - p1[m])**2)/tss) - (1 - np.sum((yc[m] - p0[m])**2)/tss)) if tss > 0 else 0.0
            d24, d26 = _r2d(m24), _r2d(m26)
        else:
            d24 = roc_auc_score(yc[m24], p1[m24]) - roc_auc_score(yc[m24], p0[m24])
            d26 = roc_auc_score(yc[m26], p1[m26]) - roc_auc_score(yc[m26], p0[m26])

        results.append({
            'cp': cp, 'target': target, 'metric': metric, 'factor': fac,
            'beta1_disc': float(b1[2]), 'delta_oos': obs, 'ci_lo': lo, 'ci_hi': hi,
            'p_raw': pval, 'd24': float(d24), 'd26': float(d26), 'n_conf': len(sub_c),
        })

    res_df = pd.DataFrame(results)
    res_df['p_holm'] = PC.holm_adjust(res_df['p_raw'].to_numpy())
    os.makedirs(os.path.join(ROOT, 'reports'), exist_ok=True)
    res_df.to_csv(os.path.join(ROOT, 'reports', 'setup_capture_part2_2026-11-27.csv'), index=False)
    print('\n[Nested OOS Results on CONFIRM (M1 = M0(VIX1D/VIX) + factor)]')
    for r in res_df.sort_values('p_raw').itertuples():
        sig = 'PASS' if (r.p_holm <= 0.10 and r.d24 > 0 and r.d26 > 0) else ('SAME_SIGN' if (r.d24 > 0 and r.d26 > 0 and r.ci_lo > 0) else 'NULL')
        print(f'  {r.cp:8s} | {r.target:15s} | {r.factor:18s} | b_disc={r.beta1_disc:+.3f} | dOOS={r.delta_oos:+.4f} [{r.ci_lo:+.4f},{r.ci_hi:+.4f}] | 24-25={r.d24:+.4f} 26={r.d26:+.4f} | p_holm={r.p_holm:.3f} | {sig}')

    # Also print M0 (VIX1D/VIX alone) OOS performance
    for target, metric in (('log_rth_norm', 'r2'), ('is_big_rth', 'auc'), ('exp_any', 'auc')):
        sd0 = disc[['vix1d_vix_pct_v2', target]].dropna()
        sc0 = conf[['vix1d_vix_pct_v2', target]].dropna()
        b = np.linalg.lstsq(np.column_stack([np.ones(len(sd0)), sd0['vix1d_vix_pct_v2']]), sd0[target], rcond=None)[0]
        p = np.column_stack([np.ones(len(sc0)), sc0['vix1d_vix_pct_v2']]) @ b
        if metric == 'r2':
            val = 1.0 - np.sum((sc0[target] - p)**2) / np.sum((sc0[target] - sc0[target].mean())**2)
        else:
            val = roc_auc_score(sc0[target], p)
        print(f'  [M0 baseline VIX1D/VIX alone] {target:15s} OOS {metric.upper()} = {val:.4f}')


# ---------------------------------------------------------------------------
# PART 1: Capture, Landing Spot, Return & Parity Checks
# ---------------------------------------------------------------------------

def _summarize_group(df_g, label):
    """Summarize capture, landing spot, return, and exit-vs-landing for a group of fires."""
    n = len(df_g)
    if n == 0:
        return None
    filled = df_g[df_g['filled_LIVE'].astype(bool)]
    nf = len(filled)
    fill_rate = nf / n

    # Intent-to-treat (incl. UNFILLED = $0)
    itt_cap = df_g['captured_net'].to_numpy(dtype=float)
    itt_avail_a = df_g['avail_a_net'].to_numpy(dtype=float)
    itt_land = df_g['land_net'].to_numpy(dtype=float)
    den_itt_a = float(np.maximum(itt_avail_a, 0).sum())
    den_itt_l = float(np.maximum(itt_land, 0).sum())
    pooled_itt_cap_a = float(np.maximum(itt_cap, 0).sum() / den_itt_a) if den_itt_a > 0 else np.nan
    pooled_itt_cap_land = float(np.maximum(itt_cap, 0).sum() / den_itt_l) if den_itt_l > 0 else np.nan

    # Filled-only
    if nf > 0:
        f_cap = filled['captured_net'].to_numpy(dtype=float)
        f_avail_a = filled['avail_a_net'].to_numpy(dtype=float)
        f_land = filled['land_net'].to_numpy(dtype=float)
        den_f_a = float(np.maximum(f_avail_a, 0).sum())
        den_f_l = float(np.maximum(f_land, 0).sum())
        pooled_f_cap_a = float(np.maximum(f_cap, 0).sum() / den_f_a) if den_f_a > 0 else np.nan
        pooled_f_cap_land = float(np.maximum(f_cap, 0).sum() / den_f_l) if den_f_l > 0 else np.nan
        mean_net = float(f_cap.mean())
        giveback_med = float(filled['giveback_net'].median())
        post_exit_med = float(filled['post_exit_net'].median())

        fl = filled[filled['clears_floor'].astype(bool)]
        if len(fl) > 0:
            ratios = fl['captured_net'].to_numpy(dtype=float) / np.maximum(fl['land_net'].to_numpy(dtype=float), 1.0)
            med_cap_pct = float(np.median(ratios) * 100.0)
            share_50 = float((ratios >= 0.50).mean() * 100.0)
        else:
            med_cap_pct, share_50 = np.nan, np.nan
    else:
        pooled_f_cap_a = pooled_f_cap_land = mean_net = giveback_med = post_exit_med = med_cap_pct = share_50 = np.nan

    # Landing structure & return (on all fires clearing floor, raw path or stop-survived path)
    fl_all = df_g[df_g['raw_clears_floor'].astype(bool)]
    uncens = fl_all[~fl_all['raw_censored'].astype(bool)]
    top_struct = fl_all['raw_land_struct'].value_counts().index[0] if len(fl_all) > 0 else 'NONE'
    top_struct_pct = float((fl_all['raw_land_struct'] == top_struct).mean() * 100.0) if len(fl_all) > 0 else 0.0
    opp_hit_pct = float((fl_all['raw_land_struct'] == 'OPP_PDVA_EDGE').mean() * 100.0) if len(fl_all) > 0 else 0.0
    ret_60_med = float(uncens['raw_retrace_60m'].median() * 100.0) if len(uncens) > 0 and uncens['raw_retrace_60m'].notna().any() else np.nan
    reenter_end_pct = float(uncens['raw_reentered_pdva_end'].dropna().mean() * 100.0) if len(uncens) > 0 and uncens['raw_reentered_pdva_end'].notna().any() else np.nan
    t_ret_med = float(uncens['raw_time_to_reenter_pdva_min'].dropna().median()) if len(uncens) > 0 and uncens['raw_time_to_reenter_pdva_min'].notna().any() else np.nan

    return {
        'label': label, 'N': n, 'N_filled': nf, 'fill_rate': fill_rate * 100.0,
        'mean_net': mean_net, 'pooled_f_cap_a': pooled_f_cap_a * 100.0 if not np.isnan(pooled_f_cap_a) else np.nan,
        'pooled_itt_cap_a': pooled_itt_cap_a * 100.0,
        'pooled_f_cap_land': pooled_f_cap_land * 100.0 if not np.isnan(pooled_f_cap_land) else np.nan,
        'pooled_itt_cap_land': pooled_itt_cap_land * 100.0,
        'med_cap_pct': med_cap_pct, 'share_50': share_50,
        'giveback_med': giveback_med, 'post_exit_med': post_exit_med,
        'top_struct': top_struct, 'top_struct_pct': top_struct_pct, 'opp_hit_pct': opp_hit_pct,
        'raw_clears_floor': len(fl_all), 'censored_pct': float(fl_all['raw_censored'].mean() * 100.0) if len(fl_all) > 0 else np.nan,
        'land_dist_adr_med': float(fl_all['raw_land_dist_adr'].dropna().median()) if len(fl_all) > 0 and fl_all['raw_land_dist_adr'].notna().any() else np.nan,
        'n_uncens': len(uncens),
        'ret_30_med': float(uncens['raw_retrace_30m'].median() * 100.0) if len(uncens) > 0 and uncens['raw_retrace_30m'].notna().any() else np.nan,
        'ret_60_med': ret_60_med,
        'ret_end_med': float(uncens['raw_retrace_end'].median() * 100.0) if len(uncens) > 0 and uncens['raw_retrace_end'].notna().any() else np.nan,
        'reenter_30_pct': float(uncens['raw_reentered_pdva_30m'].dropna().mean() * 100.0) if len(uncens) > 0 and uncens['raw_reentered_pdva_30m'].notna().any() else np.nan,
        'reenter_60_pct': float(uncens['raw_reentered_pdva_60m'].dropna().mean() * 100.0) if len(uncens) > 0 and uncens['raw_reentered_pdva_60m'].notna().any() else np.nan,
        'reenter_end_pct': reenter_end_pct,
        'ret_poc_pct': float(uncens['raw_returned_poc_end'].dropna().mean() * 100.0) if len(uncens) > 0 and uncens['raw_returned_poc_end'].notna().any() else np.nan,
        'ret_entry_pct': float(uncens['raw_returned_entry_end'].dropna().mean() * 100.0) if len(uncens) > 0 and uncens['raw_returned_entry_end'].notna().any() else np.nan,
        't_ret_med': t_ret_med,
    }


def run_long_replays_part1(ctx, causal, sorted_va_dates):
    """Run Part 1 landing, return, and capture on the 3 validated long replays separately."""
    print('\n=== PART 1B: VALIDATED LONG REPLAYS (SEPARATE FROM FIRE_SIM) ===')
    # 1. OVN J119 (65 nights)
    ovn_ctx = OVN.load_causal_context_tables()
    ovn_lookups = OVN.build_causal_lookup_maps(ovn_ctx)
    ovn_rec = OVN.reconstruct_non_sealed_ovn_orderflow(ovn_ctx, ovn_lookups, end_date=FIRE_SIM_END)
    ovn_base = PC.build_j119_tick_baseline(ovn_rec)
    diff_ovn = int((np.abs(ovn_base['tick_y'] - ovn_base['j119_bar_y']) > 500.0).sum())
    print(f'[PARITY] OVN J119 reconstructed: N={len(ovn_base)} (expected 65), large tick-vs-bar diffs={diff_ovn}')

    # 2. MAJOR_PIVOT J142 (112 events)
    j142_payload = PC.load_j142_events()
    j142_events = j142_payload['events']
    print(f'[PARITY] MAJOR_PIVOT J142 events: N={len(j142_events)} (expected 112), baseline_pts_nonnull={sum(1 for e in j142_events if e.get("baseline_pts") is not None)}')

    # 3. ODTE_ORB recon (248 events)
    odte_specs = PC.reconstruct_odte_orb_specs(end_date=FIRE_SIM_END)
    print(f'[PARITY] ODTE_ORB recon specs: N={len(odte_specs)} (expected 248)')

    # Evaluate OVN J119 by causal va_ib at 00:00 ET
    ovn_rows = []
    for r in ovn_base.itertuples():
        d = str(r.eff_session_date)
        b = ctx['bars_by_day'].get(d)
        c = causal.get(d, {})
        pva = get_prior_va(ctx['va_map'], sorted_va_dates, d)
        d_obj = dt.date.fromisoformat(d)
        t_dec_sec = int(dt.datetime(d_obj.year, d_obj.month, d_obj.day, 0, 0, 0, tzinfo=ET).timestamp())
        sess_end_sec = session_end_unix_sec(d, 'GLOBEX', ctx['early_close_map'])
        reg, _, _ = compute_causal_va_ib(b, pva, t_dec_sec, 'GLOBEX')
        t_close_sec = min(t_dec_sec + 5400, sess_end_sec)  # 00:00..01:30 or 09:30
        land = compute_landing_and_return(
            b, t_dec_sec, sess_end_sec, sess_end_sec, float(r.tick_entry), int(r.dir_sign),
            c.get('adr20_glx', np.nan), c.get('atr15_glx', np.nan), pva, None, None,
        )
        ovn_rows.append({
            'va_ib': reg, 'filled_LIVE': bool(r.tick_filled), 'captured_net': float(r.tick_y),
            'avail_a_net': land['avail_net'], 'land_net': land['land_net'],
            'giveback_net': max(0.0, float(r.tick_mfe_pts) * PT_DOLLARS - RT_COMM - float(r.tick_y)),
            'post_exit_net': max(0.0, land['avail_net'] - (float(r.tick_mfe_pts) * PT_DOLLARS - RT_COMM)),
            'clears_floor': land['land_pts'] >= max(10.0, 0.05 * c.get('adr20_glx', 100.0)),
            'raw_clears_floor': land['land_pts'] >= max(10.0, 0.05 * c.get('adr20_glx', 100.0)),
            'raw_censored': land['censored_at_end'], 'raw_land_struct': land['land_struct'],
            'raw_land_dist_adr': land['land_dist_adr'],
            'raw_retrace_30m': land['retrace_30m'], 'raw_retrace_60m': land['retrace_60m'], 'raw_retrace_end': land['retrace_end'],
            'raw_reentered_pdva_30m': land['reentered_pdva_30m'], 'raw_reentered_pdva_60m': land['reentered_pdva_60m'],
            'raw_reentered_pdva_end': land['reentered_pdva_end'],
            'raw_returned_poc_end': land['returned_poc_end'], 'raw_returned_entry_end': land['returned_entry_end'],
            'raw_time_to_reenter_pdva_min': land['time_to_reenter_pdva_min'],
        })
    ovn_df = pd.DataFrame(ovn_rows)
    long_summary = []
    for reg, g in ovn_df.groupby('va_ib'):
        s = _summarize_group(g, f'OVN_J119|{reg}')
        long_summary.append(s)
        print(f"  {s['label']:28s} | N={s['N']:3d} | mean=${s['mean_net']:+6.1f} | cap_land={s['pooled_f_cap_land']:5.1f}% | top={s['top_struct']} ({s['top_struct_pct']:.0f}%) | ret60={s['ret_60_med']:.0f}% | reenter={s['reenter_end_pct']:.0f}%")

    # Evaluate ODTE_ORB recon by causal va_ib at entry
    odte_rows = []
    for sp in odte_specs:
        d = str(sp['eff_d'])
        b = ctx['bars_by_day'].get(d)
        c = causal.get(d, {})
        pva = get_prior_va(ctx['va_map'], sorted_va_dates, d)
        if b is None:
            continue
        tsess = PC.store.load_session(d, 'NQ')
        if tsess is None or len(tsess) == 0:
            continue
        em = b['et_min']
        ib_h = float(b['high'][(em >= 570) & (em < 630)].max()) if ((em >= 570) & (em < 630)).sum() > 0 else np.nan
        ib_l = float(b['low'][(em >= 570) & (em < 630)].min()) if ((em >= 570) & (em < 630)).sum() > 0 else np.nan
        o_us = PC.store.session_open_utc_us(d)
        t_dec_sec = int(o_us // 1_000_000 + sp['t_dec'])
        t_close_sec = session_end_unix_sec(d, 'RTH', ctx['early_close_map'])
        reg, _, _ = compute_causal_va_ib(b, pva, (t_dec_sec // 60) * 60, 'RTH')
        res = PC.simulate_timed_profit_lock(
            tsess['sec'].values, tsess['price'].values, sp['t_dec'], sp['t_close'], sp['side'],
            sp['entry_lo'], sp['entry_hi'], sp['stop'], PC.FILLS.live_band(0.0), rth=True, contracts=1, mode='BASELINE',
        )
        land = compute_landing_and_return(
            b, t_dec_sec, t_close_sec, t_close_sec, float(res['entry']) if res['filled'] else float(sp['entry_px_raw']),
            int(sp['side']), c.get('adr20_rth', np.nan), c.get('atr15_rth', np.nan), pva, (ib_h, ib_l), None,
        )
        odte_rows.append({
            'va_ib': reg, 'filled_LIVE': bool(res['filled']), 'captured_net': float(res['dollars']),
            'avail_a_net': land['avail_net'], 'land_net': land['land_net'],
            'giveback_net': max(0.0, float(res['mfe_pts']) * PT_DOLLARS - RT_COMM - float(res['dollars'])),
            'post_exit_net': max(0.0, land['avail_net'] - (float(res['mfe_pts']) * PT_DOLLARS - RT_COMM)),
            'clears_floor': land['land_pts'] >= max(10.0, 0.05 * c.get('adr20_rth', 100.0)),
            'raw_clears_floor': land['land_pts'] >= max(10.0, 0.05 * c.get('adr20_rth', 100.0)),
            'raw_censored': land['censored_at_end'], 'raw_land_struct': land['land_struct'],
            'raw_land_dist_adr': land['land_dist_adr'],
            'raw_retrace_30m': land['retrace_30m'], 'raw_retrace_60m': land['retrace_60m'], 'raw_retrace_end': land['retrace_end'],
            'raw_reentered_pdva_30m': land['reentered_pdva_30m'], 'raw_reentered_pdva_60m': land['reentered_pdva_60m'],
            'raw_reentered_pdva_end': land['reentered_pdva_end'],
            'raw_returned_poc_end': land['returned_poc_end'], 'raw_returned_entry_end': land['returned_entry_end'],
            'raw_time_to_reenter_pdva_min': land['time_to_reenter_pdva_min'],
        })
    odte_df = pd.DataFrame(odte_rows)
    for reg, g in odte_df.groupby('va_ib'):
        s = _summarize_group(g, f'ODTE_ORB|{reg}')
        long_summary.append(s)
        print(f"  {s['label']:28s} | N={s['N']:3d} | mean=${s['mean_net']:+6.1f} | cap_land={s['pooled_f_cap_land']:5.1f}% | top={s['top_struct']} ({s['top_struct_pct']:.0f}%) | ret60={s['ret_60_med']:.0f}% | reenter={s['reenter_end_pct']:.0f}%")

    # Evaluate MAJOR_PIVOT J142 (112 events)
    avail_dates = PC.available_non_sealed_tick_dates()
    mp_rows = []
    for ev in j142_events:
        d = str(ev['date'])
        sess = str(ev['session'])
        b = ctx['bars_by_day'].get(d)
        c = causal.get(d, {})
        pva = get_prior_va(ctx['va_map'], sorted_va_dates, d)
        dt_e = dt.datetime.strptime(ev['entry_time'], '%Y-%m-%d %H:%M:%S').replace(tzinfo=ET)
        t_dec_sec = int(dt_e.timestamp())
        sess_end_sec = session_end_unix_sec(d, sess, ctx['early_close_map'])
        reg, _, _ = compute_causal_va_ib(b, pva, (t_dec_sec // 60) * 60, sess)
        adr = c.get('adr20_rth' if sess == 'RTH' else 'adr20_glx', np.nan)
        atr = c.get('atr15_rth' if sess == 'RTH' else 'atr15_glx', np.nan)
        sp = PC.load_j142_tick_span(ev['entry_time'], ev['live_hold_min'], avail_dates=avail_dates)
        if sp is None:
            continue
        res = PC.simulate_timed_profit_lock(
            sp['sec'], sp['px'], sp['t_dec'], sp['t_close'], int(ev['side']),
            -1e9, 1e9, float(ev['stop']), PC.FILLS.live_band(0.0), rth=(sess == 'RTH'), contracts=1, mode='BASELINE',
        )
        land = compute_landing_and_return(
            b, t_dec_sec, min(t_dec_sec + int(ev['live_hold_min']) * 60, sess_end_sec), sess_end_sec,
            float(res['entry']) if res['filled'] else float(ev['entry_price']), int(ev['side']), adr, atr, pva, None, None,
        )
        y_net = float(res['dollars'])
        mp_rows.append({
            'sess': sess, 'va_ib': reg, 'filled_LIVE': bool(res['filled']), 'captured_net': y_net,
            'avail_a_net': land['avail_net'], 'land_net': land['land_net'],
            'giveback_net': max(0.0, float(res['mfe_pts']) * PT_DOLLARS - RT_COMM - y_net),
            'post_exit_net': max(0.0, land['avail_net'] - (float(res['mfe_pts']) * PT_DOLLARS - RT_COMM)),
            'clears_floor': land['land_pts'] >= max(10.0, 0.05 * (adr if not np.isnan(adr) else 100.0)),
            'raw_clears_floor': land['land_pts'] >= max(10.0, 0.05 * (adr if not np.isnan(adr) else 100.0)),
            'raw_censored': land['censored_at_end'], 'raw_land_struct': land['land_struct'],
            'raw_land_dist_adr': land['land_dist_adr'],
            'raw_retrace_30m': land['retrace_30m'], 'raw_retrace_60m': land['retrace_60m'], 'raw_retrace_end': land['retrace_end'],
            'raw_reentered_pdva_30m': land['reentered_pdva_30m'], 'raw_reentered_pdva_60m': land['reentered_pdva_60m'],
            'raw_reentered_pdva_end': land['reentered_pdva_end'],
            'raw_returned_poc_end': land['returned_poc_end'], 'raw_returned_entry_end': land['returned_entry_end'],
            'raw_time_to_reenter_pdva_min': land['time_to_reenter_pdva_min'],
        })
    mp_df = pd.DataFrame(mp_rows)
    for (sess, reg), g in mp_df.groupby(['sess', 'va_ib']):
        s = _summarize_group(g, f'MAJOR_PIVOT|{sess}|{reg}')
        long_summary.append(s)
        print(f"  {s['label']:28s} | N={s['N']:3d} | mean=${s['mean_net']:+6.1f} | cap_land={s['pooled_f_cap_land']:5.1f}% | top={s['top_struct']} ({s['top_struct_pct']:.0f}%) | ret60={s['ret_60_med']:.0f}% | reenter={s['reenter_end_pct']:.0f}%")
    os.makedirs(os.path.join(ROOT, 'reports'), exist_ok=True)
    pd.DataFrame(long_summary).to_csv(os.path.join(ROOT, 'reports', 'setup_capture_long_replays_2026-11-27.csv'), index=False)


def run_part1(ctx):
    """Step 5: Part 1 Capture Report Card + Landing Spot + Return + Parity."""
    print('=== PART 1: CAPTURE REPORT CARD, LANDING SPOT & RETURN ===')
    causal = compute_session_stats_and_causal_adr(ctx['bars_by_day'], ctx['early_close_map'])
    sorted_va_dates = sorted(ctx['va_map'].keys())

    fires = load_clean_fire_sim_universe(include_outcomes=True)
    # 0-mismatch parity check vs fire_sim_outcomes.parquet
    fso = pd.read_parquet(os.path.join(DATA_ROOT, 'scratch', 'fire_sim', 'fire_sim_outcomes.parquet'), columns=['id', 'dollars_LIVE']).drop_duplicates('id')
    pm = fires[['id', 'dollars_LIVE']].merge(fso, on='id', suffixes=('_f', '_p'))
    diff_fso = int((np.abs(pm['dollars_LIVE_f'].fillna(0.0) - pm['dollars_LIVE_p'].fillna(0.0)) > 1e-6).sum())
    print(f'[PARITY] fire_sim_outcomes.parquet dollars_LIVE mismatches: {diff_fso} / {len(pm)}')

    fired_sec = ts_to_et_sec(fires['fired_at'])
    floor_sec = (fired_sec // 60) * 60
    exp_sec = ts_to_et_sec(fires['expires_at'])
    sess_open_map = {d: int(PC.store.session_open_utc_us(d) // 1_000_000) for d in fires['eff_session_date'].unique()}
    sess_open_sec = np.array([sess_open_map[str(d)] for d in fires['eff_session_date']], dtype=np.int64)
    t_entry_sec = np.where(fires['t_entry_LIVE'].notna(), sess_open_sec + np.round(fires['t_entry_LIVE'].fillna(0.0)).astype(np.int64), fired_sec)
    t_exit_sec = np.where(fires['t_exit_LIVE'].notna(), sess_open_sec + np.round(fires['t_exit_LIVE'].fillna(0.0)).astype(np.int64), fired_sec)
    tell_sec = np.where(fires['tell_exit_at'].notna(), ts_to_et_sec(fires['tell_exit_at'].fillna(fires['expires_at'])), exp_sec)

    sorted_bar_dates = sorted(ctx['bars_by_day'].keys())
    rows = []
    for i in range(len(fires)):
        r = fires.iloc[i]
        d = str(r['eff_session_date'])
        sess = str(r['session'])
        side = 1 if bool(r['is_long']) else -1
        filled = bool(r['filled_LIVE'])
        entry_px = float(r['entry_LIVE']) if filled and pd.notna(r['entry_LIVE']) else float(r['price_at_detection'])
        t_start = int(t_entry_sec[i]) if filled else int(fired_sec[i])

        sess_end_sec = session_end_unix_sec(d, sess, ctx['early_close_map'])
        d_eval = d
        if sess == 'GLOBEX' and t_start >= sess_end_sec:
            idx_n = int(np.searchsorted(sorted_bar_dates, d, side='right'))
            if idx_n < len(sorted_bar_dates):
                d_eval = sorted_bar_dates[idx_n]
                sess_end_sec = session_end_unix_sec(d_eval, sess, ctx['early_close_map'])

        b = ctx['bars_by_day'].get(d_eval)
        c = causal.get(d_eval, {})
        pva = get_prior_va(ctx['va_map'], sorted_va_dates, d_eval)
        adr = c.get('adr20_rth' if sess == 'RTH' else 'adr20_glx', np.nan)
        atr = c.get('atr15_rth' if sess == 'RTH' else 'atr15_glx', np.nan)

        reg, sub_tag, meta = compute_causal_va_ib(b, pva, int(floor_sec[i]), sess)
        outcome = str(r['outcome_LIVE'])
        exit_mod = str(r['sim_exit_model'])

        # Exit-model-specific horizon (a)
        if exit_mod == 'TELL_DETECTOR_EXIT':
            t_close = min(int(tell_sec[i]), sess_end_sec)
        elif exit_mod == 'TIMED_VOLBAR_30':
            t_close = min(int(t_exit_sec[i]) if filled else int(exp_sec[i]), sess_end_sec)
        else:
            t_close = min(int(exp_sec[i]), sess_end_sec)

        t_stop_lim = int(t_exit_sec[i]) if (filled and outcome == 'STOP_HIT') else t_close
        t_end_ss = min(t_stop_lim, t_close)

        # ONH/ONL for RTH fires
        on_lvl = None
        if b is not None and sess == 'RTH':
            m_on = (b['et_min'] >= 1080) | (b['et_min'] < 570)
            if m_on.sum() > 0:
                on_lvl = (float(b['high'][m_on].max()), float(b['low'][m_on].min()))
        ib_lvl = (meta.get('ib_high', np.nan), meta.get('ib_low', np.nan)) if meta else None

        # Stop-survived path (a)
        ss = compute_landing_and_return(b, t_start, t_end_ss, sess_end_sec, entry_px, side, adr, atr, pva, ib_lvl, on_lvl)
        # Raw session path (b)
        raw = compute_landing_and_return(b, t_start, sess_end_sec, sess_end_sec, entry_px, side, adr, atr, pva, ib_lvl, on_lvl)

        cap_net = float(r['dollars_LIVE']) if filled and pd.notna(r['dollars_LIVE']) else 0.0
        mfe_net = (float(r['mfe_pts_LIVE']) * PT_DOLLARS - RT_COMM) if filled and pd.notna(r['mfe_pts_LIVE']) else 0.0
        giveback_net = max(0.0, mfe_net - cap_net) if filled else 0.0
        post_exit_net = max(0.0, ss['avail_net'] - mfe_net) if filled else 0.0

        # Retrospective exit-vs-landing timing (stratified by outcome, descriptive only)
        if not filled:
            exit_timing = 'UNFILLED'
        elif np.isnan(ss['t_land_sec']):
            exit_timing = 'NO_LAND'
        elif int(t_exit_sec[i]) < int(ss['t_land_sec']) - 600:
            exit_timing = 'BEFORE_LANDING'
        elif abs(int(t_exit_sec[i]) - int(ss['t_land_sec'])) <= 600:
            exit_timing = 'NEAR_LANDING'
        else:
            exit_timing = 'AFTER_LANDING'

        floor_pts = max(10.0, 0.05 * adr) if not np.isnan(adr) else 10.0
        rows.append({
            'origin_status': str(r['origin_status']),
            'session': sess,
            'sim_exit_model': exit_mod,
            'bet_class': str(r['bet_class']),
            'setup_family': str(r['setup_family']),
            'setup_type': str(r['setup_type']),
            'va_ib': reg,
            'filled_LIVE': filled,
            'outcome_LIVE': outcome,
            'captured_net': cap_net,
            'avail_a_net': ss['avail_net'],
            'avail_b_net': raw['avail_net'],
            'land_net': ss['land_net'],
            'giveback_net': giveback_net,
            'post_exit_net': post_exit_net,
            'clears_floor': ss['land_pts'] >= floor_pts,
            'raw_clears_floor': raw['land_pts'] >= floor_pts,
            'raw_censored': raw['censored_at_end'],
            'raw_land_struct': raw['land_struct'],
            'raw_land_dist_adr': raw['land_dist_adr'],
            'raw_retrace_30m': raw['retrace_30m'],
            'raw_retrace_60m': raw['retrace_60m'],
            'raw_retrace_end': raw['retrace_end'],
            'raw_reentered_pdva_30m': raw['reentered_pdva_30m'],
            'raw_reentered_pdva_60m': raw['reentered_pdva_60m'],
            'raw_reentered_pdva_end': raw['reentered_pdva_end'],
            'raw_returned_poc_end': raw['returned_poc_end'],
            'raw_returned_entry_end': raw['returned_entry_end'],
            'raw_time_to_reenter_pdva_min': raw['time_to_reenter_pdva_min'],
            'exit_timing': exit_timing,
        })

    df = pd.DataFrame(rows)
    print(f'Evaluated {len(df)} clean unmasked fires.')

    report_rows = []
    print('\n--- [1] BY ORIGIN x SESSION x REGIME ---')
    for (orig, sess, reg), g in df.groupby(['origin_status', 'session', 'va_ib']):
        if reg == 'MISSING':
            continue
        s = _summarize_group(g, f'{orig}|{sess}|{reg}')
        report_rows.append({'group_type': 'ORIGIN_SESSION_REGIME', **s})
        print(f"  {s['label']:22s} | N={s['N']:4d} (fill={s['fill_rate']:4.1f}%) | $/tr=${s['mean_net']:+6.1f} | cap_a={s['pooled_f_cap_a']:4.1f}% (ITT={s['pooled_itt_cap_a']:4.1f}%) | cap_land={s['pooled_f_cap_land']:4.1f}% | give=${s['giveback_med']:4.0f} post=${s['post_exit_med']:4.0f} | top={s['top_struct']}({s['top_struct_pct']:.0f}%, d={s['land_dist_adr_med']:+.2f}ADR) opp={s['opp_hit_pct']:.0f}% | cens={s['censored_pct']:.0f}% ret30/60/end={s['ret_30_med']:.0f}/{s['ret_60_med']:.0f}/{s['ret_end_med']:.0f}% reent30/60/end={s['reenter_30_pct']:.0f}/{s['reenter_60_pct']:.0f}/{s['reenter_end_pct']:.0f}% (t={s['t_ret_med']:.0f}m)")

    print('\n--- [1B] BY ORIGIN x SESSION x SIM_EXIT_MODEL x REGIME (N >= 20) ---')
    for (orig, sess, emod, reg), g in df.groupby(['origin_status', 'session', 'sim_exit_model', 'va_ib']):
        if len(g) < 20 or reg == 'MISSING':
            continue
        s = _summarize_group(g, f'{orig}|{sess}|{emod}|{reg}')
        report_rows.append({'group_type': 'EXIT_MODEL', **s})
        print(f"  {s['label']:44s} | N={s['N']:4d} | $/tr=${s['mean_net']:+6.1f} | avail_a=${g['avail_a_net'].median():4.0f} avail_b=${g['avail_b_net'].median():4.0f} | cap_a={s['pooled_f_cap_a']:4.1f}% | give=${s['giveback_med']:4.0f} post=${s['post_exit_med']:4.0f}")

    print('\n--- [2] ACTIVE SETUP FAMILIES (N >= 20 in cell) ---')
    act = df[df['origin_status'] == 'ACTIVE']
    for (sess, fam, reg), g in act.groupby(['session', 'setup_family', 'va_ib']):
        if len(g) < 20 or reg == 'MISSING':
            continue
        s = _summarize_group(g, f'{sess}|{fam}|{reg}')
        report_rows.append({'group_type': 'ACTIVE_FAMILY', **s})
        print(f"  {s['label']:44s} | N={s['N']:3d} (fill={s['fill_rate']:4.1f}%) | $/tr=${s['mean_net']:+6.1f} | cap_land={s['pooled_f_cap_land']:4.1f}% (ITT={s['pooled_itt_cap_land']:4.1f}%) | top={s['top_struct']}({s['top_struct_pct']:.0f}%) | ret60={s['ret_60_med']:.0f}% reent={s['reenter_end_pct']:.0f}%")

    print('\n--- [2B] ACTIVE SETUP TYPES (N >= 20 in cell) ---')
    for (sess, st, reg), g in act.groupby(['session', 'setup_type', 'va_ib']):
        if len(g) < 20 or reg == 'MISSING':
            continue
        s = _summarize_group(g, f'{sess}|{st}|{reg}')
        report_rows.append({'group_type': 'ACTIVE_SETUP_TYPE', **s})
        print(f"  {s['label']:48s} | N={s['N']:3d} (fill={s['fill_rate']:4.1f}%) | $/tr=${s['mean_net']:+6.1f} | cap_land={s['pooled_f_cap_land']:4.1f}% (ITT={s['pooled_itt_cap_land']:4.1f}%) | give=${s['giveback_med']:4.0f} post=${s['post_exit_med']:4.0f} | top={s['top_struct']}({s['top_struct_pct']:.0f}%) | ret60={s['ret_60_med']:.0f}%")

    print('\n--- [3] SHADOW SETUP FAMILIES (N >= 20 in cell) ---')
    shd = df[df['origin_status'] == 'SHADOW']
    for (sess, fam, reg), g in shd.groupby(['session', 'setup_family', 'va_ib']):
        if len(g) < 20 or reg == 'MISSING':
            continue
        s = _summarize_group(g, f'{sess}|{fam}|{reg}')
        report_rows.append({'group_type': 'SHADOW_FAMILY', **s})
        print(f"  {s['label']:44s} | N={s['N']:4d} (fill={s['fill_rate']:4.1f}%) | $/tr=${s['mean_net']:+6.1f} | cap_land={s['pooled_f_cap_land']:4.1f}% (ITT={s['pooled_itt_cap_land']:4.1f}%) | top={s['top_struct']}({s['top_struct_pct']:.0f}%) | ret60={s['ret_60_med']:.0f}% reent={s['reenter_end_pct']:.0f}%")

    print('\n--- [3B] SHADOW SETUP TYPES (N >= 20 in cell, top 30 by N) ---')
    shd_types = []
    for (sess, st, reg), g in shd.groupby(['session', 'setup_type', 'va_ib']):
        if len(g) < 20 or reg == 'MISSING':
            continue
        s = _summarize_group(g, f'{sess}|{st}|{reg}')
        report_rows.append({'group_type': 'SHADOW_SETUP_TYPE', **s})
        shd_types.append(s)
    for s in sorted(shd_types, key=lambda x: -x['N'])[:30]:
        print(f"  {s['label']:48s} | N={s['N']:4d} (fill={s['fill_rate']:4.1f}%) | $/tr=${s['mean_net']:+6.1f} | cap_land={s['pooled_f_cap_land']:4.1f}% | give=${s['giveback_med']:4.0f} post=${s['post_exit_med']:4.0f} | top={s['top_struct']}({s['top_struct_pct']:.0f}%) | ret60={s['ret_60_med']:.0f}%")
    print(f'  (Total SHADOW setup_type x regime cells with N>=20: {len(shd_types)})')

    os.makedirs(os.path.join(ROOT, 'reports'), exist_ok=True)
    pd.DataFrame(report_rows).to_csv(os.path.join(ROOT, 'reports', 'setup_capture_report_card_2026-11-27.csv'), index=False)
    print(f'\nSaved {len(report_rows)} summary rows to reports/setup_capture_report_card_2026-11-27.csv')

    print('\n--- [4] EXIT-VS-LANDING TIMING BY RESOLUTION (DESCRIPTIVE ONLY) ---')
    for (orig, res, etim), g in df[df['filled_LIVE']].groupby(['origin_status', 'outcome_LIVE', 'exit_timing']):
        if len(g) < 20:
            continue
        print(f"  {orig:6s} | {res:12s} | {etim:14s} | N={len(g):4d} | mean=${g['captured_net'].mean():+6.1f} | give=${g['giveback_net'].median():4.0f} | post=${g['post_exit_net'].median():4.0f}")

    # Long replays separately
    run_long_replays_part1(ctx, causal, sorted_va_dates)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--mode', choices=['blind', 'part2', 'part1'], required=True)
    args = ap.parse_args()
    ctx = load_causal_tables()
    if args.mode == 'blind':
        run_blind_mode(ctx)
    elif args.mode == 'part2':
        run_part2(ctx)
    elif args.mode == 'part1':
        run_part1(ctx)


if __name__ == '__main__':
    main()
