"""Engine B-ML: Walk-forward day-level regime switching model (hr-031 Phase 2a, explore only).

Prereg: docs/ENGINE_B_ML_PREREG_20261125.md
Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/engine_b_ml.py
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/engine_b_ml.py --shadow-next
"""
import argparse
import datetime as dt
import json
import math
import os
import subprocess
import sys

import numpy as np
import pandas as pd
import psycopg2
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegressionCV
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MAIN_ROOT = '/home/mmoniz/trading-journal'
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm'))

import first_two_tell as FT
import intraday_brakes as ib
import leaderboard as LB
import onoff_shadow_journal as OSJ
import switch_day_replay as SD

WINDOW_START = '2026-07-09'
WINDOW_END = '2026-11-24'
SEALED_START = '2025-05-17'
SEALED_END = '2026-06-14'
BACKFILL_MIN = '2026-06-15'
H1_END = '2026-10-10'
H2_START = '2026-10-13'
WARMUP_SESSIONS = 40
N_PLACEBO_DRAWS = 1000

FEATURE_COLS = [
    'u_pnl_1d_z', 'u_pnl_3d_z', 'u_pnl_5d_z',
    'u_pos_rate_10d', 'u_consec_loss_days', 'u_fire_vol_ratio',
    'prev_sess_locked_cnt', 'prev_sess_locked_share',
    'is_rth', 'is_long', 'is_fade', 'is_event_day', 'dow_sin', 'dow_cos',
    'vix_level', 'vix_chg_1d', 'vix1d_vix_pct60', 'vol5_adr20',
    'glx_range_adr20', 'open_vs_va',
    'fade_vix_z20', 'cont_vix_z20',
    'fade_vix1d_ratio', 'cont_vix1d_ratio',
    'fade_prev_range', 'cont_prev_range',
    'fade_gap', 'cont_gap',
]

VIX_V1_TO_V2 = {
    'vix_level': 'vix_level_v2',
    'vix_chg_1d': 'vix_chg_1d_v2',
    'vix1d_vix_pct60': 'vix1d_vix_pct60_v2',
    'fade_vix_z20': 'fade_vix_z20_v2',
    'cont_vix_z20': 'cont_vix_z20_v2',
    'fade_vix1d_ratio': 'fade_vix1d_ratio_v2',
    'cont_vix1d_ratio': 'cont_vix1d_ratio_v2',
}
FEATURE_COLS_V2 = [VIX_V1_TO_V2.get(c, c) for c in FEATURE_COLS]


def assert_no_sealed_dates(dates, label='dates'):
    """Raise ValueError if any date falls in the sealed window 2025-05-17..2026-06-14."""
    s = pd.Series(dates).astype(str)
    bad = s[(s >= SEALED_START) & (s <= SEALED_END)]
    if len(bad) > 0:
        raise ValueError(f'SEALED WINDOW VIOLATION in {label}: {bad.iloc[0]} (count={len(bad)})')


def assert_no_backfill_in_oos(oos_dates, label='OOS'):
    """Raise ValueError if any OOS date precedes BACKFILL_MIN (2026-06-15)."""
    s = pd.Series(oos_dates).astype(str)
    bad = s[s < BACKFILL_MIN]
    if len(bad) > 0:
        raise ValueError(f'BACKFILL IN {label} VIOLATION: {bad.iloc[0]} (count={len(bad)})')


def load_env():
    """Load DB credentials from MAIN_ROOT/.env (or ROOT/.env)."""
    env = dict(os.environ)
    for base_dir in (ROOT, MAIN_ROOT):
        p = os.path.join(base_dir, '.env')
        if os.path.exists(p):
            with open(p) as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith('#') or '=' not in line:
                        continue
                    k, v = line.split('=', 1)
                    env.setdefault(k.strip(), v.strip().strip('"').strip("'"))
            break
    return env


def load_macro_sources(bar_start='2026-06-15', bar_end='2026-12-31'):
    """Load strictly non-sealed macro/bar/event tables from PostgreSQL (read-only SELECT)."""
    e = load_env()
    conn = psycopg2.connect(
        host=e.get('DB_HOST', 'localhost'),
        port=int(e.get('DB_PORT', 5432)),
        dbname=e['DB_NAME'],
        user=e['DB_USER'],
        password=e['DB_PASSWORD'],
    )
    try:
        iv_df = pd.read_sql(
            """
            SELECT trade_date::date AS trade_date, symbol, close::float AS close
            FROM iv_daily_history
            WHERE symbol IN ('VIX', 'VIX1D')
              AND (trade_date < %s OR trade_date >= %s)
            ORDER BY trade_date
            """,
            conn,
            params=(SEALED_START, BACKFILL_MIN),
        )
        iv_piv = iv_df.pivot(index='trade_date', columns='symbol', values='close').sort_index()
        iv_piv.index = pd.to_datetime(iv_piv.index)

        # Uninterrupted IV history (market index closes only, zero outcomes) for v2 60-day lookback
        iv_v2_df = pd.read_sql(
            """
            SELECT trade_date::date AS trade_date, symbol, close::float AS close
            FROM iv_daily_history
            WHERE symbol IN ('VIX', 'VIX1D')
              AND close > 0
            ORDER BY trade_date
            """,
            conn,
        )
        iv_v2_piv = iv_v2_df.pivot(index='trade_date', columns='symbol', values='close').sort_index()
        iv_v2_piv.index = pd.to_datetime(iv_v2_piv.index)

        ev_df = pd.read_sql(
            """
            SELECT DISTINCT event_date::date AS event_date
            FROM event_calendar
            WHERE event_type IN ('CPI', 'NFP', 'FOMC_DECISION')
            """,
            conn,
        )
        events = {str(d) for d in ev_df['event_date']}

        va_df = pd.read_sql(
            """
            SELECT trade_date::date AS trade_date, vah::float AS vah, val::float AS val, poc::float AS poc
            FROM developing_value_log
            WHERE trade_date >= %s
            ORDER BY trade_date
            """,
            conn,
            params=(BACKFILL_MIN,),
        )
        va_df['trade_date'] = va_df['trade_date'].astype(str)

        bars_df = pd.read_sql(
            """
            SELECT ts, high::float AS high, low::float AS low, close::float AS close
            FROM price_bars_primary
            WHERE symbol = 'NQ'
              AND ts >= %s
              AND ts < %s
            ORDER BY ts
            """,
            conn,
            params=(bar_start, bar_end),
        )
        bars_df['ts'] = pd.to_datetime(bars_df['ts'])
    finally:
        conn.close()
    return {'iv': iv_piv, 'iv_v2': iv_v2_piv, 'events': events, 'va': va_df, 'bars': bars_df}


def build_macro_features_for_session(eff_session_date, sess, sources):
    """Compute strictly causal macro/bar/event features for (eff_session_date, sess).

    Causality rules:
    - Minute bars stamped at bar START (cv-118) -> only bars with ts <= dec_t - 1 min.
    - Legacy IV features (unchanged for frozen models): iv_daily_history < dec_t.date() (RTH < d; GLX < d - 1).
    - v2 IV features (hr-040): iv_daily_history < eff_session_date (16:15 ET close is known by 18:00 ET GLX open),
      with strict-less 60-day pct matching odteOrbOrders.computeDayFlag.
    - developing_value_log -> only trade_date < d.
    """
    d_str = str(eff_session_date)[:10]
    dec_t = SD.decision_time_for_session(d_str, sess)
    dec_date_str = str(dec_t.date())
    bar_cutoff = dec_t - pd.Timedelta(minutes=1)

    # 1. Legacy IV / VIX features (trade_date < dec_t.date() — kept unchanged for frozen models)
    iv = sources['iv']
    iv_vis = iv[iv.index < pd.Timestamp(dec_date_str)]
    vix_s = iv_vis['VIX'].dropna() if 'VIX' in iv_vis.columns else pd.Series(dtype=float)
    vix1d_s = iv_vis['VIX1D'].dropna() if 'VIX1D' in iv_vis.columns else pd.Series(dtype=float)

    vix_level = float(vix_s.iloc[-1]) if len(vix_s) >= 1 else np.nan
    vix_chg_1d = float(vix_s.iloc[-1] - vix_s.iloc[-2]) if len(vix_s) >= 2 else np.nan
    if len(vix_s) >= 21 and float(vix_s.iloc[-21:-1].std()) > 0:
        vix_z20 = float((vix_s.iloc[-1] - vix_s.iloc[-21:-1].mean()) / vix_s.iloc[-21:-1].std())
    else:
        vix_z20 = np.nan

    if len(vix1d_s) >= 1 and len(vix_s) >= 1:
        joined = iv_vis[['VIX1D', 'VIX']].dropna()
        if len(joined) >= 1:
            ratios = (joined['VIX1D'] / joined['VIX']).values
            vix1d_vix_ratio = float(ratios[-1])
            tail = ratios[-61:-1]
            vix1d_vix_pct60 = float((tail <= vix1d_vix_ratio).mean()) if len(tail) >= 10 else np.nan
        else:
            vix1d_vix_ratio = np.nan
            vix1d_vix_pct60 = np.nan
    else:
        vix1d_vix_ratio = np.nan
        vix1d_vix_pct60 = np.nan

    # 1b. v2 IV / VIX features (trade_date < eff_session_date; strict-less 60-day pct matching odteOrbOrders)
    iv_v2 = sources.get('iv_v2', iv)
    iv_vis_v2 = iv_v2[iv_v2.index < pd.Timestamp(d_str)]
    vix_s_v2 = iv_vis_v2['VIX'].dropna() if 'VIX' in iv_vis_v2.columns else pd.Series(dtype=float)
    vix_s_v2 = vix_s_v2[vix_s_v2 > 0]

    vix_level_v2 = float(vix_s_v2.iloc[-1]) if len(vix_s_v2) >= 1 else np.nan
    vix_chg_1d_v2 = float(vix_s_v2.iloc[-1] - vix_s_v2.iloc[-2]) if len(vix_s_v2) >= 2 else np.nan
    if len(vix_s_v2) >= 21 and float(vix_s_v2.iloc[-21:-1].std()) > 0:
        vix_z20_v2 = float((vix_s_v2.iloc[-1] - vix_s_v2.iloc[-21:-1].mean()) / vix_s_v2.iloc[-21:-1].std())
    else:
        vix_z20_v2 = np.nan

    if 'VIX1D' in iv_vis_v2.columns and 'VIX' in iv_vis_v2.columns:
        joined_v2 = iv_vis_v2[['VIX1D', 'VIX']].dropna()
        joined_v2 = joined_v2[(joined_v2['VIX1D'] > 0) & (joined_v2['VIX'] > 0)]
        if len(joined_v2) >= 1:
            ratios_v2 = (joined_v2['VIX1D'] / joined_v2['VIX']).values
            vix1d_vix_ratio_v2 = float(ratios_v2[-1])
            if len(ratios_v2) >= 61:
                tail_v2 = ratios_v2[-61:-1]
                vix1d_vix_pct60_v2 = float((tail_v2 < vix1d_vix_ratio_v2).mean())
                vix1d_high_v2 = 1.0 if vix1d_vix_pct60_v2 >= (2.0 / 3.0) else 0.0
            else:
                vix1d_vix_pct60_v2 = np.nan
                vix1d_high_v2 = 0.0
        else:
            vix1d_vix_ratio_v2 = np.nan
            vix1d_vix_pct60_v2 = np.nan
            vix1d_high_v2 = 0.0
    else:
        vix1d_vix_ratio_v2 = np.nan
        vix1d_vix_pct60_v2 = np.nan
        vix1d_high_v2 = 0.0

    # 2. Price bars (ts <= dec_t - 1 min)
    bars = sources['bars']
    b_vis = bars[bars['ts'] <= bar_cutoff]
    prev_rth_range_adr20 = np.nan
    vol5_adr20 = np.nan
    glx_range_adr20 = 0.0
    overnight_gap_adr20 = 0.0
    open_vs_va = 0.0

    if len(b_vis) > 0:
        hm = b_vis['ts'].dt.hour * 60 + b_vis['ts'].dt.minute
        rth_bars = b_vis[(hm >= 570) & (hm <= 959)].copy()
        if len(rth_bars) > 0:
            rth_bars['bdate'] = rth_bars['ts'].dt.date.astype(str)
            # A session date's RTH is complete only if 15:59 ET <= bar_cutoff
            max_complete_rth = (bar_cutoff - pd.Timedelta(hours=15, minutes=59)).date()
            rth_bars = rth_bars[rth_bars['bdate'] <= str(max_complete_rth)]
            if len(rth_bars) > 0:
                daily_rth = rth_bars.groupby('bdate', sort=True).agg(
                    hi=('high', 'max'),
                    lo=('low', 'min'),
                    cl=('close', 'last'),
                    n=('close', 'count'),
                )
                daily_rth = daily_rth[daily_rth['n'] >= 60]
                if len(daily_rth) > 0:
                    ranges = (daily_rth['hi'] - daily_rth['lo']).values
                    adr20 = float(np.median(ranges[-20:])) if len(ranges) >= 1 else np.nan
                    if np.isfinite(adr20) and adr20 > 0:
                        prev_rth_range_adr20 = float(ranges[-1] / adr20)
                        vol5_adr20 = float(np.mean(ranges[-5:]) / adr20)

                        if sess == 'RTH':
                            glx_start = pd.Timestamp(d_str) - pd.Timedelta(hours=6)
                            glx_bars = b_vis[(b_vis['ts'] >= glx_start) & (b_vis['ts'] <= bar_cutoff)]
                            if len(glx_bars) > 0:
                                glx_range_adr20 = float((glx_bars['high'].max() - glx_bars['low'].min()) / adr20)
                                px_open = float(glx_bars['close'].iloc[-1])
                                prev_cl = float(daily_rth['cl'].iloc[-1])
                                overnight_gap_adr20 = float((px_open - prev_cl) / adr20)
                                va_vis = sources['va'][sources['va']['trade_date'] < d_str]
                                if len(va_vis) > 0:
                                    last_va = va_vis.iloc[-1]
                                    va_w = max(float(last_va['vah']) - float(last_va['val']), 1.0)
                                    open_vs_va = float((px_open - float(last_va['poc'])) / va_w)

    dow = pd.Timestamp(d_str).weekday()
    return {
        'vix_level': vix_level,
        'vix_z20': vix_z20,
        'vix_chg_1d': vix_chg_1d,
        'vix1d_vix_ratio': vix1d_vix_ratio,
        'vix1d_vix_pct60': vix1d_vix_pct60,
        'vix_level_v2': vix_level_v2,
        'vix_z20_v2': vix_z20_v2,
        'vix_chg_1d_v2': vix_chg_1d_v2,
        'vix1d_vix_ratio_v2': vix1d_vix_ratio_v2,
        'vix1d_vix_pct60_v2': vix1d_vix_pct60_v2,
        'vix1d_high_v2': vix1d_high_v2,
        'prev_rth_range_adr20': prev_rth_range_adr20,
        'vol5_adr20': vol5_adr20,
        'glx_range_adr20': glx_range_adr20,
        'overnight_gap_adr20': overnight_gap_adr20,
        'open_vs_va': open_vs_va,
        'dow_sin': math.sin(2.0 * math.pi * dow / 5.0),
        'dow_cos': math.cos(2.0 * math.pi * dow / 5.0),
        'is_event_day': 1.0 if d_str in sources['events'] else 0.0,
    }


def prepare_all_fires(window_end=WINDOW_END):
    """Load clean simulable fires with direction-split unit_dir, blind masking, and L2 would_lock flags."""
    import tournament as T

    SD.WINDOW_END = window_end
    d = SD.prepare_fires()
    assert_no_sealed_dates(d['eff_session_date'], label='fires')
    bmask = T.compute_blind_mask(d)
    if bmask.any():
        d = d[~bmask].reset_index(drop=True)
    if T.compute_blind_mask(d).any():
        raise ValueError('BLIND FORWARD TEST VIOLATION in prepare_all_fires')
    d['dir'] = np.where(
        d['setup_type'].astype(str).str.contains('_LONG'),
        'LONG',
        np.where(d['setup_type'].astype(str).str.contains('_SHORT'), 'SHORT', 'NA'),
    )
    d['unit_dir'] = d['switching_family'].astype(str) + '|' + d['dir'] + '|' + d['sess'].astype(str)
    d['is_fade'] = d['bet_class'].astype(str).isin(['VALUE_FADE', 'GLOBEX_LEVEL']).astype(float)

    # Compute L2 would_lock per unit (switching_family|sess) for Engine A cross-link feature
    blocked_all = np.zeros(len(d), dtype=bool)
    for _, grp in d.groupby('unit', sort=False):
        blk, _ = SD.apply_l2_on_unit(grp.reset_index(drop=True))
        blocked_all[grp.index.values] = blk
    d['l2_blocked'] = blocked_all
    return d.sort_values(['eff_session_date', 'fired_ts', 'id'], kind='mergesort').reset_index(drop=True)


def build_unit_day_panel(fires_df, sources):
    """Build strictly causal (unit_dir, eff_session_date) feature + target panel."""
    assert_no_sealed_dates(fires_df['eff_session_date'], label='panel fires')
    df = fires_df.copy()
    df['eff_d'] = df['eff_session_date'].astype(str)

    # Precompute macro features once per (eff_d, sess)
    macro_cache = {}
    for (d_str, sess) in sorted({(r.eff_d, str(r.sess)) for r in df.itertuples()}):
        macro_cache[(d_str, sess)] = build_macro_features_for_session(d_str, sess, sources)

    # Precompute per-(eff_d, sess) fire stats for Engine A cross-link
    sess_groups = {}
    for (d_str, sess), g in df.groupby(['eff_d', 'sess'], sort=True):
        lkeys = np.where(g['l2_blocked'].values, g['level_lock_key'].fillna('').astype(str).values, '')
        sess_groups[(d_str, str(sess))] = (
            g['exit_abs'].values,
            g['l2_blocked'].values.astype(bool),
            lkeys,
        )
    all_sess_keys = sorted(sess_groups.keys())

    rows = []
    for unit_dir, ug in df.groupby('unit_dir', sort=True):
        sess = str(ug['sess'].iloc[0])
        is_rth = 1.0 if sess == 'RTH' else 0.0
        dir_str = str(ug['dir'].iloc[0])
        is_long = 1.0 if dir_str == 'LONG' else 0.0
        is_fade = float(ug['is_fade'].iloc[0])
        is_cont = 1.0 - is_fade
        sw_fam = str(ug['switching_family'].iloc[0])

        day_list = []
        for d_str, dg in ug.groupby('eff_d', sort=True):
            day_list.append((
                d_str,
                dg['exit_abs'].values,
                dg['y'].values.astype(float),
                pd.Timestamp(dg['exit_abs'].max()),
            ))

        for idx, (d_str, _, y_cur, max_ex) in enumerate(day_list):
            dec_t = SD.decision_time_for_session(d_str, sess).to_datetime64()

            # Causal prior active days for this unit_dir
            hist = []
            for p_d, p_ex, p_y, _ in day_list[:idx]:
                res_m = p_ex < dec_t
                if res_m.any():
                    hist.append((p_d, float(p_y[res_m].sum()), int(res_m.sum())))

            pnls = np.array([h[1] for h in hist], dtype=float)
            cnts = np.array([h[2] for h in hist], dtype=float)
            sd_60 = float(pnls[-60:].std(ddof=1)) if len(pnls) >= 5 and float(pnls[-60:].std(ddof=1)) > 0 else 100.0

            u_pnl_1d_z = float(pnls[-1] / sd_60) if len(pnls) >= 1 else 0.0
            u_pnl_3d_z = float(pnls[-3:].sum() / (sd_60 * math.sqrt(min(len(pnls), 3)))) if len(pnls) >= 1 else 0.0
            u_pnl_5d_z = float(pnls[-5:].sum() / (sd_60 * math.sqrt(min(len(pnls), 5)))) if len(pnls) >= 1 else 0.0
            u_pos_rate_10d = float((pnls[-10:] > 0).mean()) if len(pnls) >= 1 else 0.5
            consec = 0
            for v in reversed(pnls):
                if v < 0:
                    consec += 1
                else:
                    break
            avg_5 = float(cnts[-5:].mean()) if len(cnts) >= 1 else 1.0
            avg_60 = float(cnts[-60:].mean()) if len(cnts) >= 1 else 1.0
            u_fire_vol_ratio = avg_5 / max(avg_60, 1e-6)

            # Engine A cross-link: most recent completed session (< dec_t)
            prev_locked_cnt = 0.0
            prev_locked_share = 0.0
            for sk in reversed(all_sess_keys):
                if sk[0] >= d_str:
                    continue
                s_ex, s_blk, s_lk = sess_groups[sk]
                res_m = s_ex < dec_t
                if res_m.any():
                    blk_res = s_blk[res_m]
                    lk_res = {k for k, b in zip(s_lk[res_m], blk_res) if b and k}
                    prev_locked_cnt = float(len(lk_res))
                    prev_locked_share = float(blk_res.mean())
                    break

            mac = macro_cache[(d_str, sess)]
            vix_z = mac['vix_z20'] if np.isfinite(mac['vix_z20']) else 0.0
            vix_r = mac['vix1d_vix_ratio'] if np.isfinite(mac['vix1d_vix_ratio']) else 1.0
            vix_z_v2 = mac['vix_z20_v2'] if np.isfinite(mac['vix_z20_v2']) else 0.0
            vix_r_v2 = mac['vix1d_vix_ratio_v2'] if np.isfinite(mac['vix1d_vix_ratio_v2']) else 1.0
            prev_rng = mac['prev_rth_range_adr20'] if np.isfinite(mac['prev_rth_range_adr20']) else 1.0
            gap = mac['overnight_gap_adr20']

            day_pnl = float(y_cur.sum())
            rows.append({
                'unit_dir': unit_dir,
                'unit': f'{sw_fam}|{sess}',
                'switching_family': sw_fam,
                'dir': dir_str,
                'sess': sess,
                'eff_session_date': d_str,
                'n_fires': int(len(y_cur)),
                'day_pnl': day_pnl,
                'y_bin': int(day_pnl > 0.0),
                'max_exit_abs': max_ex,
                'u_pnl_1d_z': u_pnl_1d_z,
                'u_pnl_3d_z': u_pnl_3d_z,
                'u_pnl_5d_z': u_pnl_5d_z,
                'u_pos_rate_10d': u_pos_rate_10d,
                'u_consec_loss_days': float(consec),
                'u_fire_vol_ratio': u_fire_vol_ratio,
                'prev_sess_locked_cnt': prev_locked_cnt,
                'prev_sess_locked_share': prev_locked_share,
                'is_rth': is_rth,
                'is_long': is_long,
                'is_fade': is_fade,
                'is_event_day': mac['is_event_day'],
                'dow_sin': mac['dow_sin'],
                'dow_cos': mac['dow_cos'],
                'vix_level': mac['vix_level'],
                'vix_chg_1d': mac['vix_chg_1d'],
                'vix1d_vix_pct60': mac['vix1d_vix_pct60'],
                'vix_level_v2': mac['vix_level_v2'],
                'vix_chg_1d_v2': mac['vix_chg_1d_v2'],
                'vix1d_vix_pct60_v2': mac['vix1d_vix_pct60_v2'],
                'vol5_adr20': mac['vol5_adr20'],
                'glx_range_adr20': mac['glx_range_adr20'],
                'open_vs_va': mac['open_vs_va'],
                'fade_vix_z20': is_fade * vix_z,
                'cont_vix_z20': is_cont * vix_z,
                'fade_vix1d_ratio': is_fade * vix_r,
                'cont_vix1d_ratio': is_cont * vix_r,
                'fade_vix_z20_v2': is_fade * vix_z_v2,
                'cont_vix_z20_v2': is_cont * vix_z_v2,
                'fade_vix1d_ratio_v2': is_fade * vix_r_v2,
                'cont_vix1d_ratio_v2': is_cont * vix_r_v2,
                'fade_prev_range': is_fade * prev_rng,
                'cont_prev_range': is_cont * prev_rng,
                'fade_gap': is_fade * gap,
                'cont_gap': is_cont * gap,
            })

    panel = pd.DataFrame(rows)
    return panel.sort_values(['eff_session_date', 'unit_dir'], kind='mergesort').reset_index(drop=True)


def make_logistic_model():
    return Pipeline([
        ('imp', SimpleImputer(strategy='median')),
        ('sc', StandardScaler()),
        ('clf', LogisticRegressionCV(
            Cs=[0.005, 0.01, 0.05, 0.1, 0.5],
            cv=TimeSeriesSplit(n_splits=3),
            l1_ratios=(0.0,),
            max_iter=1000,
            random_state=42,
        )),
    ])


def make_gbm_model():
    return HistGradientBoostingClassifier(
        max_depth=2,
        min_samples_leaf=30,
        l2_regularization=10.0,
        learning_rate=0.03,
        max_iter=80,
        random_state=42,
    )


def apply_hysteresis(panel_oos, p_col, lo_col, hi_col):
    """Sequential per-unit_dir probability hysteresis: ON if p >= p_hi, BENCHED if p <= p_lo, else hold."""
    out = np.ones(len(panel_oos), dtype=bool)
    for _, grp in panel_oos.groupby('unit_dir', sort=False):
        state = True
        for idx in grp.index.values:
            p = float(panel_oos.at[idx, p_col])
            lo = float(panel_oos.at[idx, lo_col])
            hi = float(panel_oos.at[idx, hi_col])
            if p >= hi:
                state = True
            elif p <= lo:
                state = False
            out[idx] = state
    return out


def run_walk_forward(panel, warmup_sessions=WARMUP_SESSIONS, feature_cols=None):
    """Weekly expanding-window walk-forward with strict training exit_abs < week_start GLX cutoff."""
    fcols = list(feature_cols) if feature_cols is not None else FEATURE_COLS
    assert_no_sealed_dates(panel['eff_session_date'], label='walk-forward panel')
    all_dates = sorted(panel['eff_session_date'].astype(str).unique())
    if len(all_dates) <= warmup_sessions:
        raise ValueError(f'Not enough sessions ({len(all_dates)}) for warmup={warmup_sessions}')

    oos_dates = all_dates[warmup_sessions:]
    assert_no_backfill_in_oos(oos_dates, label='walk-forward OOS')

    # Group OOS dates by ISO week
    weeks = []
    cur_wk = None
    cur_list = []
    for d in oos_dates:
        iso = pd.Timestamp(d).isocalendar()
        wk = (int(iso.year), int(iso.week))
        if wk != cur_wk:
            if cur_list:
                weeks.append(cur_list)
            cur_wk = wk
            cur_list = [d]
        else:
            cur_list.append(d)
    if cur_list:
        weeks.append(cur_list)

    oos_frames = []
    last_log_model = None
    for wk_dates in weeks:
        wk_start = wk_dates[0]
        train_cutoff = SD.decision_time_for_session(wk_start, 'GLX')
        tr = panel[
            (panel['eff_session_date'].astype(str) < wk_start)
            & (panel['max_exit_abs'] < train_cutoff)
        ]
        te = panel[panel['eff_session_date'].astype(str).isin(wk_dates)].copy()
        if len(tr) < 30 or tr['y_bin'].nunique() < 2 or len(te) == 0:
            continue

        X_tr = tr[fcols].values
        y_tr = tr['y_bin'].values
        X_te = te[fcols].values

        m_log = make_logistic_model()
        m_log.fit(X_tr, y_tr)
        p_tr_log = m_log.predict_proba(X_tr)[:, 1]
        te['p_log'] = m_log.predict_proba(X_te)[:, 1]
        te['p_lo_log'] = float(np.quantile(p_tr_log, 0.45))
        te['p_hi_log'] = float(np.quantile(p_tr_log, 0.55))

        m_gbm = make_gbm_model()
        m_gbm.fit(X_tr, y_tr)
        p_tr_gbm = m_gbm.predict_proba(X_tr)[:, 1]
        te['p_gbm'] = m_gbm.predict_proba(X_te)[:, 1]
        te['p_lo_gbm'] = float(np.quantile(p_tr_gbm, 0.45))
        te['p_hi_gbm'] = float(np.quantile(p_tr_gbm, 0.55))

        oos_frames.append(te)
        last_log_model = m_log

    oos = pd.concat(oos_frames, ignore_index=True).sort_values(['eff_session_date', 'unit_dir']).reset_index(drop=True)
    oos['ml_on'] = apply_hysteresis(oos, 'p_log', 'p_lo_log', 'p_hi_log')
    oos['gbm_on'] = apply_hysteresis(oos, 'p_gbm', 'p_lo_gbm', 'p_hi_gbm')
    return oos, last_log_model


def compute_comparators(fires_df, oos_panel):
    """Compute ALWAYS_ON, SIMPLE_RULE (W5/C5/U7), OFF_FOR_DAY, ML_PLUS_OFF_FOR_DAY on exact OOS rows."""
    all_days = sorted(fires_df['eff_session_date'].astype(str).unique())

    # 1. SIMPLE_RULE (W5/C5/U7) via switch_day_replay.simulate_day_switch
    simple_map = {}
    for udir, g in fires_df.groupby('unit_dir', sort=False):
        day_df, _ = SD.simulate_day_switch(g.reset_index(drop=True), w_down=5, c_min=5, w_up=7, all_trading_days=all_days)
        for r in day_df.itertuples():
            simple_map[(udir, str(r.eff_session_date))] = bool(r.on)

    # 2. OFF_FOR_DAY via first_two_tell + onoff_shadow_journal addition 2 (1 RO OR 2 losses OR 1 big loss)
    e = FT.classify_signals_causally(FT.load_enriched_fires())
    e['dir'] = np.where(
        e['setup_type'].astype(str).str.contains('_LONG'),
        'LONG',
        np.where(e['setup_type'].astype(str).str.contains('_SHORT'), 'SHORT', 'NA'),
    )
    e['unit_dir'] = e['switching_family'].astype(str) + '|' + e['dir'] + '|' + e['sess'].astype(str)
    e = e.sort_values(['eff_session_date', 'fired_ts', 'id']).reset_index(drop=True)
    e['is_loss'] = e['sig_class_2d'].isin(['RUN_OVER', 'FAIR-FIGHT'])
    big = np.zeros(len(e), dtype=bool)
    for _, g in e.groupby('dist_pool'):
        sess_sorted = sorted(g['eff_session_date'].astype(str).unique())
        for sd_ in sess_sorted:
            prior = g[(g['eff_session_date'].astype(str) < sd_) & g['is_loss']]['y']
            if len(prior) < 15:
                continue
            thr = np.quantile(-prior.values, 0.90)
            idx = g.index[(g['eff_session_date'].astype(str) == sd_) & g['is_loss'] & (-g['y'] > thr)]
            big[idx] = True
    e['big_loss'] = big
    e['sig_class_mix'] = np.where(e['big_loss'], 'RUN_OVER', e['sig_class_2d'])
    e['unit_session_dir'] = e['unit_dir'] + '|' + e['eff_session_date'].astype(str)
    sim_ft = FT.simulate_unit_session_arms(e, 'unit_session_dir', sig_class_col='sig_class_mix')
    off_day_pnl = sim_ft.groupby(['unit_dir', 'eff_session_date'], sort=False)['dollars_BASE_PLUS_RO1'].sum().to_dict()

    out = oos_panel.copy()
    out['simple_on'] = [simple_map.get((r.unit_dir, str(r.eff_session_date)), True) for r in out.itertuples()]
    out['simple_pnl'] = np.where(out['simple_on'], out['day_pnl'], 0.0)
    out['ml_pnl'] = np.where(out['ml_on'], out['day_pnl'], 0.0)
    out['gbm_pnl'] = np.where(out['gbm_on'], out['day_pnl'], 0.0)
    out['off_day_pnl'] = [float(off_day_pnl.get((r.unit_dir, str(r.eff_session_date)), r.day_pnl)) for r in out.itertuples()]
    out['ml_plus_off_pnl'] = np.where(out['ml_on'], out['off_day_pnl'], 0.0)
    return out


def summarize_unit(unit_name, g, group_col='unit_dir'):
    """Compute full comparator stats, halves, placebo pct, and three-bucket verdict for one unit."""
    n_days = int(g['eff_session_date'].nunique())
    n_fires = int(g['n_fires'].sum())
    h1 = g[g['eff_session_date'].astype(str) <= H1_END]
    h2 = g[g['eff_session_date'].astype(str) >= H2_START]
    h1_days = int(h1['eff_session_date'].nunique())
    h2_days = int(h2['eff_session_date'].nunique())

    # Aggregate to daily series if group_col is pooled (e.g., family|sess)
    d_agg = g.groupby('eff_session_date', sort=True).agg(
        day_pnl=('day_pnl', 'sum'),
        simple_pnl=('simple_pnl', 'sum'),
        ml_pnl=('ml_pnl', 'sum'),
        gbm_pnl=('gbm_pnl', 'sum'),
        off_day_pnl=('off_day_pnl', 'sum'),
        ml_plus_off_pnl=('ml_plus_off_pnl', 'sum'),
        ml_on=('ml_on', 'mean'),
    )
    a0 = float(d_agg['day_pnl'].sum())
    sim = float(d_agg['simple_pnl'].sum())
    ml = float(d_agg['ml_pnl'].sum())
    gbm = float(d_agg['gbm_pnl'].sum())
    off_d = float(d_agg['off_day_pnl'].sum())
    ml_off = float(d_agg['ml_plus_off_pnl'].sum())

    a0_dd = ib._equity_stats(d_agg['day_pnl'])['max_drawdown']
    ml_dd = ib._equity_stats(d_agg['ml_pnl'])['max_drawdown']
    dd_red = round((a0_dd - ml_dd) / a0_dd * 100.0, 1) if a0_dd > 0 else 0.0

    h1_d = round(float(h1['ml_pnl'].sum() - h1['day_pnl'].sum()), 2)
    h2_d = round(float(h2['ml_pnl'].sum() - h2['day_pnl'].sum()), 2)
    on_share = round(float(g['ml_on'].mean()), 2)

    if group_col == 'unit_dir':
        pct = SD.day_placebo_pct(g['day_pnl'].values, g['ml_on'].values, n_draws=N_PLACEBO_DRAWS)
    else:
        pct = None

    if h1_days < 20 or h2_days < 20 or n_fires < 60:
        bucket = "CAN'T TELL YET"
    else:
        beats_a0 = (ml > a0) or (a0 > 0 and ml >= 0.80 * a0 and dd_red >= 25.0)
        beats_simple = ml > sim
        beats_placebo = (pct is not None and pct >= 90.0) if group_col == 'unit_dir' else True
        both_halves = (h1_d > 0) and (h2_d > 0)
        bucket = 'WORKS' if (beats_a0 and beats_simple and beats_placebo and both_halves) else "DOESN'T WORK (ENOUGH DATA)"

    return {
        'unit': unit_name,
        'n_fires': n_fires,
        'n_days': n_days,
        'h1_days': h1_days,
        'h2_days': h2_days,
        'always_on': round(a0, 2),
        'simple_rule': round(sim, 2),
        'ml_logistic': round(ml, 2),
        'ml_gbm': round(gbm, 2),
        'off_for_day': round(off_d, 2),
        'ml_plus_off_for_day': round(ml_off, 2),
        'delta_vs_a0': round(ml - a0, 2),
        'delta_vs_simple': round(ml - sim, 2),
        'halves_delta_vs_a0': [h1_d, h2_d],
        'placebo_pct': pct,
        'on_share': on_share,
        'dd_red_pct': dd_red,
        'bucket': bucket,
    }


def log_explore_look(
    tests_count,
    ref='engine_b_ml_20261125_explore_v1',
    label='J86 Engine B-ML day-level walk-forward explore (L2 logistic + shallow GBM challenger)',
    prereg='docs/ENGINE_B_ML_PREREG_20261125.md',
):
    """Log ONE EXPLORE look via scripts/msm/log_look.mjs in MAIN_ROOT."""
    payload = {
        'family': 'engine_b_ml_20261125',
        'dataWindow': f'{WINDOW_START}..{WINDOW_END}',
        'kind': 'EXPLORE',
        'tests': int(tests_count),
        'label': label,
        'script': 'scripts/fire_sim/engine_b_ml.py',
        'prereg': prereg,
        'ref': ref,
    }
    log_js = os.path.join(MAIN_ROOT, 'scripts', 'msm', 'log_look.mjs')
    r = subprocess.run(['node', log_js, json.dumps(payload)], capture_output=True, text=True, cwd=MAIN_ROOT)
    if r.returncode != 0:
        raise RuntimeError(f'log_look.mjs failed: {r.stderr or r.stdout}')
    return json.loads(r.stdout.strip().splitlines()[-1])


def day_blocked_ci_and_jackknife(dates, delta_vals, n_boot=2000, seed=42):
    """Compute day-clustered sum delta, day-blocked CI80/CI95, p_boot, and leave-best-day-out jackknife."""
    s = pd.Series(np.asarray(delta_vals, dtype=float)).groupby(pd.Series(dates).astype(str).values, sort=True).sum()
    day_d = s.values.astype(float)
    g_days = int(len(day_d))
    tot = float(day_d.sum())
    if g_days == 0:
        return {'n_days': 0, 'delta': 0.0, 'ci80': None, 'ci95': None, 'p_boot': None, 'jackknife_delta': None}
    best_idx = int(np.argmax(day_d))
    best_day_date = str(s.index[best_idx])
    best_day_delta = float(day_d[best_idx])
    jk = float(tot - best_day_delta) if g_days >= 2 else None
    if g_days >= 2:
        rng = np.random.default_rng(seed)
        idx = rng.integers(0, g_days, size=(n_boot, g_days))
        boots = day_d[idx].sum(axis=1)
        ci80 = [round(float(x), 2) for x in np.percentile(boots, [10.0, 90.0])]
        ci95 = [round(float(x), 2) for x in np.percentile(boots, [2.5, 97.5])]
        p_boot = round(float((1 + np.sum(boots <= 0.0)) / (n_boot + 1)), 4)
    else:
        ci80, ci95, p_boot = None, None, None
    return {
        'n_days': g_days,
        'delta': round(tot, 2),
        'ci80': ci80,
        'ci95': ci95,
        'p_boot': p_boot,
        'jackknife_delta': round(jk, 2) if jk is not None else None,
        'best_day_date': best_day_date,
        'best_day_delta': round(best_day_delta, 2),
    }


def _summarize_arm(name, pnl_arr, on_arr, oos_df, placebo_draws=N_PLACEBO_DRAWS):
    """Summarize an arm across ALL_POOLED, H1, H2, DD, day-blocked CI/JK vs ALWAYS_ON and vs SIMPLE_RULE."""
    dates = oos_df['eff_session_date'].astype(str).values
    a0_arr = oos_df['day_pnl'].values.astype(float)
    sim_arr = oos_df['simple_pnl'].values.astype(float)
    h1_m = dates <= H1_END
    h2_m = dates >= H2_START

    d_df = pd.DataFrame({'d': dates, 'pnl': pnl_arr, 'a0': a0_arr, 'sim': sim_arr})
    d_agg = d_df.groupby('d', sort=True).sum()
    net = float(d_agg['pnl'].sum())
    a0 = float(d_agg['a0'].sum())
    sim = float(d_agg['sim'].sum())
    a0_dd = ib._equity_stats(d_agg['a0'])['max_drawdown']
    arm_dd = ib._equity_stats(d_agg['pnl'])['max_drawdown']
    dd_red = round((a0_dd - arm_dd) / a0_dd * 100.0, 1) if a0_dd > 0 else 0.0

    h1_d_a0 = round(float(pnl_arr[h1_m].sum() - a0_arr[h1_m].sum()), 2)
    h2_d_a0 = round(float(pnl_arr[h2_m].sum() - a0_arr[h2_m].sum()), 2)
    h1_d_sim = round(float(pnl_arr[h1_m].sum() - sim_arr[h1_m].sum()), 2)
    h2_d_sim = round(float(pnl_arr[h2_m].sum() - sim_arr[h2_m].sum()), 2)

    ci_a0 = day_blocked_ci_and_jackknife(dates, pnl_arr - a0_arr)
    ci_sim = day_blocked_ci_and_jackknife(dates, pnl_arr - sim_arr)
    on_share = round(float(np.mean(on_arr)), 3) if on_arr is not None else 1.0

    # Unit-day placebo count: how many powered unit_dir (n_fires >= 60, h1>=20, h2>=20) beat 90th pct
    powered_total = 0
    powered_90 = 0
    if on_arr is not None:
        tmp = oos_df[['unit_dir', 'eff_session_date', 'n_fires', 'day_pnl']].copy()
        tmp['on'] = np.asarray(on_arr, dtype=bool)
        for _, ug in tmp.groupby('unit_dir', sort=False):
            ud = ug['eff_session_date'].astype(str)
            if (ud <= H1_END).sum() >= 20 and (ud >= H2_START).sum() >= 20 and int(ug['n_fires'].sum()) >= 60:
                powered_total += 1
                pct = SD.day_placebo_pct(ug['day_pnl'].values, ug['on'].values, n_draws=placebo_draws)
                if pct is not None and pct >= 90.0:
                    powered_90 += 1

    return {
        'arm': name,
        'net': round(net, 2),
        'max_dd': round(arm_dd, 2),
        'dd_red_vs_a0_pct': dd_red,
        'on_share': on_share,
        'delta_vs_a0': round(net - a0, 2),
        'h1_delta_vs_a0': h1_d_a0,
        'h2_delta_vs_a0': h2_d_a0,
        'ci_vs_a0': ci_a0,
        'delta_vs_simple': round(net - sim, 2),
        'h1_delta_vs_simple': h1_d_sim,
        'h2_delta_vs_simple': h2_d_sim,
        'ci_vs_simple': ci_sim,
        'powered_units_p90': f'{powered_90}/{powered_total}',
    }


def compare_to_b0_day_switch(fires_df, oos_v2):
    """Compare ML v2/v1 & SIMPLE_RULE to tournament B0 day switch (s2) on the exact same OOS population."""
    import adaptive_switch as AS
    import tournament as T

    all_days = sorted(fires_df['eff_session_date'].astype(str).unique())
    oos_dates = sorted(oos_v2['eff_session_date'].astype(str).unique())
    oos_f = fires_df[fires_df['eff_session_date'].astype(str).isin(oos_dates)].copy().reset_index(drop=True)

    # 1. Standalone day-switch layer comparison on exact OOS fires (no intraday brake / DLL)
    s2_all_mask = AS.run_s2_day_switch(fires_df, all_days, k_scale=T.S2_K_SCALE, cap_at_s1=T.S2_CAP_AT_S1)
    s2_map = {}
    for udir, d_str, m in zip(fires_df['unit_dir'].astype(str), fires_df['eff_session_date'].astype(str), s2_all_mask):
        s2_map[(udir, d_str)] = bool(m)

    b0_ds_on = np.array([s2_map[(r.unit_dir, str(r.eff_session_date))] for r in oos_v2.itertuples()], dtype=bool)
    b0_ds_pnl = np.where(b0_ds_on, oos_v2['day_pnl'].values.astype(float), 0.0)

    # 2. Full B0 book replay on OOS fires vs B0 with day_switch replaced by ML_GBM_V2 / ML_LOGISTIC_V2 / ML_GBM_V1 / SIMPLE_RULE
    unit_stats = T.compute_causal_unit_stats_by_day(fires_df, all_days=all_days)
    sig_class_map = T.build_sig_class_mix_map(fires_df)
    bmask_oos = T.compute_blind_mask(oos_f)

    # Precompute B0 baseline on oos_f (using full fires_df s2 state carried into OOS, then simulate_book on oos_f)
    b0_spec = dict(T.DEFAULT_CHAMPION_SPEC)
    b0_taken = T.simulate_book(
        oos_f, all_days, b0_spec, unit_stats,
        sig_class_map=sig_class_map, blind_mask=bmask_oos,
    )
    b0_y = np.where(b0_taken, oos_f['y'].values.astype(float), 0.0)
    b0_dd = ib._equity_stats(pd.Series(b0_y).groupby(oos_f['eff_session_date'].astype(str)).sum())['max_drawdown']

    def _replay_book_with_day_map(label, on_col):
        on_map = {(r.unit_dir, str(r.eff_session_date)): bool(getattr(r, on_col)) for r in oos_v2.itertuples()}
        is_ex = np.array([T.is_exempt_frozen_setup(st) for st in oos_f['setup_type']], dtype=bool)
        day_ok = np.array([on_map.get((r.unit_dir, str(r.eff_session_date)), True) for r in oos_f.itertuples()], dtype=bool)
        elig = day_ok | is_ex
        spec_no_ds = dict(b0_spec, day_switch='none')
        sub_taken = np.zeros(len(oos_f), dtype=bool)
        if elig.any():
            sub_df = oos_f[elig].copy().reset_index(drop=True)
            sub_m = T.simulate_book(
                sub_df, all_days, spec_no_ds, unit_stats,
                sig_class_map=sig_class_map, blind_mask=T.compute_blind_mask(sub_df),
            )
            sub_taken[elig] = sub_m
        sub_y = np.where(sub_taken, oos_f['y'].values.astype(float), 0.0)
        sub_dd = ib._equity_stats(pd.Series(sub_y).groupby(oos_f['eff_session_date'].astype(str)).sum())['max_drawdown']
        sc = T.score_challenger_vs_champion(oos_f, sub_taken, b0_taken, b0_dd, sub_dd)
        h1_f = oos_f['eff_session_date'].astype(str).values <= H1_END
        h2_f = oos_f['eff_session_date'].astype(str).values >= H2_START
        return {
            'arm': label,
            'net': round(float(sub_y.sum()), 2),
            'max_dd': round(float(sub_dd), 2),
            'b0_net': round(float(b0_y.sum()), 2),
            'b0_max_dd': round(float(b0_dd), 2),
            'h1_delta_vs_b0': round(float(sub_y[h1_f].sum() - b0_y[h1_f].sum()), 2),
            'h2_delta_vs_b0': round(float(sub_y[h2_f].sum() - b0_y[h2_f].sum()), 2),
            'vs_b0': sc,
        }

    # Also score B0 (exact S2 via simulate_book) vs standalone S2 day switch
    b0_s2_standalone = _summarize_arm('B0_DAY_SWITCH_S2', b0_ds_pnl, b0_ds_on, oos_v2)
    book_comparisons = [
        _replay_book_with_day_map('B0_WITH_ML_GBM_V2', 'gbm_v2_on'),
        _replay_book_with_day_map('B0_WITH_ML_LOGISTIC_V2', 'log_v2_on'),
        _replay_book_with_day_map('B0_WITH_ML_GBM_V1', 'gbm_on'),
        _replay_book_with_day_map('B0_WITH_SIMPLE_RULE', 'simple_on'),
    ]
    return {
        'b0_day_switch_standalone': b0_s2_standalone,
        'b0_ds_on': b0_ds_on,
        'b0_ds_pnl': b0_ds_pnl,
        'book_comparisons': book_comparisons,
    }


def run_explore_v2(look_id=None):
    """J132: Refit Engine B-ML on v2 VIX inputs & corrected simulator labels, compare against frozen v1, simple rule, placebo, and B0."""
    fires = prepare_all_fires(window_end=WINDOW_END)
    if (fires['eff_session_date'].astype(str) >= '2026-11-27').any():
        raise ValueError('DATE GUARD VIOLATION: fires >= 2026-11-27')
    sources = load_macro_sources(bar_start=BACKFILL_MIN, bar_end='2026-12-01')
    panel = build_unit_day_panel(fires, sources)

    n_units = int(panel['unit_dir'].nunique())
    if look_id is not None:
        look_res = {'id': int(look_id)}
    else:
        look_res = log_explore_look(
            tests_count=n_units * 2,
            ref='engine_b_ml_20261125_v2_explore',
            label='J132 Engine B-ML v2 refit on v2 VIX + corrected simulator labels (L2 logistic + shallow GBM)',
            prereg='docs/ENGINE_B_ML_PREREG_20261125.md#amendment-a4-j132--v2-vix-inputs--corrected-simulator-labels-2026-11-27',
        )
    print(f'Logged explore look: {look_res}', flush=True)

    oos_v1, last_log_v1 = run_walk_forward(panel, warmup_sessions=WARMUP_SESSIONS, feature_cols=FEATURE_COLS)
    oos_v2, last_log_v2 = run_walk_forward(panel, warmup_sessions=WARMUP_SESSIONS, feature_cols=FEATURE_COLS_V2)

    # Verify identical OOS rows
    if len(oos_v1) != len(oos_v2) or not (oos_v1['unit_dir'].values == oos_v2['unit_dir'].values).all() or not (oos_v1['eff_session_date'].values == oos_v2['eff_session_date'].values).all():
        raise RuntimeError('OOS row mismatch between v1 and v2 walk-forward!')

    oos = compute_comparators(fires, oos_v1)
    oos['p_log_v2'] = oos_v2['p_log'].values
    oos['p_gbm_v2'] = oos_v2['p_gbm'].values
    oos['log_v2_on'] = oos_v2['ml_on'].values
    oos['gbm_v2_on'] = oos_v2['gbm_on'].values
    oos['log_v2_pnl'] = np.where(oos['log_v2_on'], oos['day_pnl'], 0.0)
    oos['gbm_v2_pnl'] = np.where(oos['gbm_v2_on'], oos['day_pnl'], 0.0)
    oos['gbm_v2_plus_off_pnl'] = np.where(oos['gbm_v2_on'], oos['off_day_pnl'], 0.0)
    oos['log_v2_plus_off_pnl'] = np.where(oos['log_v2_on'], oos['off_day_pnl'], 0.0)

    b0_cmp = compare_to_b0_day_switch(fires, oos)
    oos['b0_ds_on'] = b0_cmp['b0_ds_on']
    oos['b0_ds_pnl'] = b0_cmp['b0_ds_pnl']

    arms = [
        _summarize_arm('ALWAYS_ON', oos['day_pnl'].values, np.ones(len(oos), dtype=bool), oos),
        _summarize_arm('SIMPLE_RULE_W5C5U7', oos['simple_pnl'].values, oos['simple_on'].values, oos),
        b0_cmp['b0_day_switch_standalone'],
        _summarize_arm('ML_LOGISTIC_V1_FROZEN', oos['ml_pnl'].values, oos['ml_on'].values, oos),
        _summarize_arm('ML_GBM_V1_FROZEN', oos['gbm_pnl'].values, oos['gbm_on'].values, oos),
        _summarize_arm('ML_LOGISTIC_V2', oos['log_v2_pnl'].values, oos['log_v2_on'].values, oos),
        _summarize_arm('ML_GBM_V2', oos['gbm_v2_pnl'].values, oos['gbm_v2_on'].values, oos),
        _summarize_arm('OFF_FOR_DAY', oos['off_day_pnl'].values, None, oos),
        _summarize_arm('ML_GBM_V2_PLUS_OFF_FOR_DAY', oos['gbm_v2_plus_off_pnl'].values, oos['gbm_v2_on'].values, oos),
        _summarize_arm('ML_LOG_V2_PLUS_OFF_FOR_DAY', oos['log_v2_plus_off_pnl'].values, oos['log_v2_on'].values, oos),
    ]

    # Agreement & paired v2 vs v1 / v2 vs B0_DS
    dates = oos['eff_session_date'].astype(str).values
    paired = {
        'gbm_v2_vs_gbm_v1': day_blocked_ci_and_jackknife(dates, oos['gbm_v2_pnl'].values - oos['gbm_pnl'].values),
        'log_v2_vs_log_v1': day_blocked_ci_and_jackknife(dates, oos['log_v2_pnl'].values - oos['ml_pnl'].values),
        'gbm_v2_vs_b0_ds': day_blocked_ci_and_jackknife(dates, oos['gbm_v2_pnl'].values - oos['b0_ds_pnl'].values),
        'log_v2_vs_b0_ds': day_blocked_ci_and_jackknife(dates, oos['log_v2_pnl'].values - oos['b0_ds_pnl'].values),
        'gbm_agreement_v1_v2': round(float((oos['gbm_on'].values == oos['gbm_v2_on'].values).mean()), 4),
        'log_agreement_v1_v2': round(float((oos['ml_on'].values == oos['log_v2_on'].values).mean()), 4),
    }

    # Unit-dir breakdown for GBM_V2
    unit_dir_rows = []
    for u, g in oos.groupby('unit_dir', sort=True):
        g = g.reset_index(drop=True)
        ud = g['eff_session_date'].astype(str)
        h1_m = ud <= H1_END
        h2_m = ud >= H2_START
        a0 = float(g['day_pnl'].sum())
        sim = float(g['simple_pnl'].sum())
        gv2 = float(g['gbm_v2_pnl'].sum())
        gv1 = float(g['gbm_pnl'].sum())
        pct = SD.day_placebo_pct(g['day_pnl'].values, g['gbm_v2_on'].values, n_draws=N_PLACEBO_DRAWS)
        unit_dir_rows.append({
            'unit_dir': u,
            'n_fires': int(g['n_fires'].sum()),
            'n_days': int(g['eff_session_date'].nunique()),
            'h1_days': int(h1_m.sum()),
            'h2_days': int(h2_m.sum()),
            'always_on': round(a0, 2),
            'simple_rule': round(sim, 2),
            'ml_gbm_v1': round(gv1, 2),
            'ml_gbm_v2': round(gv2, 2),
            'delta_vs_a0': round(gv2 - a0, 2),
            'delta_vs_simple': round(gv2 - sim, 2),
            'h1_delta_vs_a0': round(float(g.loc[h1_m, 'gbm_v2_pnl'].sum() - g.loc[h1_m, 'day_pnl'].sum()), 2),
            'h2_delta_vs_a0': round(float(g.loc[h2_m, 'gbm_v2_pnl'].sum() - g.loc[h2_m, 'day_pnl'].sum()), 2),
            'placebo_pct': pct,
            'on_share': round(float(g['gbm_v2_on'].mean()), 2),
        })

    # Calibration deciles for p_gbm_v2 and p_log_v2
    def _cal(col):
        dec_s = pd.qcut(oos[col], 10, labels=False, duplicates='drop')
        res = []
        for dec, g in oos.groupby(dec_s, sort=True):
            res.append({
                'decile': int(dec),
                'n': int(len(g)),
                'mean_p_hat': round(float(g[col].mean()), 4),
                'emp_pos_rate': round(float(g['y_bin'].mean()), 4),
                'mean_day_pnl': round(float(g['day_pnl'].mean()), 2),
            })
        return res

    coefs_v2 = {}
    if last_log_v2 is not None:
        w = last_log_v2.named_steps['clf'].coef_[0]
        coefs_v2 = {c: round(float(v), 4) for c, v in sorted(zip(FEATURE_COLS_V2, w), key=lambda x: -abs(x[1]))}

    out_dir = os.path.join(ROOT, 'reports')
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, 'engine_b_ml_v2_explore_2026-11-27.json')
    payload = {
        'prereg': 'docs/ENGINE_B_ML_PREREG_20261125.md#amendment-a4-j132--v2-vix-inputs--corrected-simulator-labels-2026-11-27',
        'look': look_res,
        'window': f'{WINDOW_START}..{WINDOW_END}',
        'oos_window': f"{oos['eff_session_date'].min()}..{oos['eff_session_date'].max()}",
        'n_oos_sessions': int(oos['eff_session_date'].nunique()),
        'n_oos_obs': int(len(oos)),
        'n_oos_fires': int(oos['n_fires'].sum()),
        'arms': arms,
        'paired': paired,
        'b0_book_comparisons': b0_cmp['book_comparisons'],
        'unit_dir_gbm_v2': unit_dir_rows,
        'calibration_gbm_v2': _cal('p_gbm_v2'),
        'calibration_log_v2': _cal('p_log_v2'),
        'logistic_v2_coefs': coefs_v2,
    }
    with open(out_path, 'w') as f:
        json.dump(payload, f, indent=2)
    print(f'Wrote {out_path} (sessions={payload["n_oos_sessions"]}, obs={payload["n_oos_obs"]}, fires={payload["n_oos_fires"]})')
    for a in arms:
        print(
            f"  {a['arm']:26s} | net=${a['net']:+9.2f} | dA0=${a['delta_vs_a0']:+8.2f} "
            f"(H1=${a['h1_delta_vs_a0']:+7.2f}, H2=${a['h2_delta_vs_a0']:+7.2f}) | "
            f"dSim=${a['delta_vs_simple']:+8.2f} (H1=${a['h1_delta_vs_simple']:+7.2f}, H2=${a['h2_delta_vs_simple']:+7.2f}) | "
            f"on={a['on_share']:.2f} | p90={a['powered_units_p90']}"
        )
    return payload


def run_shadow_next(ml_path=None):
    """Write next session's per-unit ML call (frozen v1 + new v2 keys) to ml_decisions.jsonl."""
    today = dt.date.today().isoformat()
    fires = prepare_all_fires(window_end=today)
    if len(fires) == 0:
        print('no fires')
        return
    last_sd = str(fires['eff_session_date'].astype(str).max())
    target = OSJ.next_trading_day(max(last_sd, today) if dt.datetime.now().hour >= 16 else last_sd)
    sources = load_macro_sources(bar_start=BACKFILL_MIN, bar_end=str((pd.Timestamp(target) + pd.Timedelta(days=2)).date()))
    panel = build_unit_day_panel(fires, sources)

    train_cutoff = SD.decision_time_for_session(target, 'GLX')
    tr = panel[panel['max_exit_abs'] < train_cutoff]
    m_log = make_logistic_model()
    m_log.fit(tr[FEATURE_COLS].values, tr['y_bin'].values)
    p_tr = m_log.predict_proba(tr[FEATURE_COLS].values)[:, 1]
    p_lo = float(np.quantile(p_tr, 0.45))
    p_hi = float(np.quantile(p_tr, 0.55))
    # Claude audit 2026-11-25: also log the GBM challenger (the only ML arm ahead of always-on in BOTH halves in the J86 explore run)
    m_gbm = make_gbm_model()
    m_gbm.fit(tr[FEATURE_COLS].values, tr['y_bin'].values)
    pg_tr = m_gbm.predict_proba(tr[FEATURE_COLS].values)[:, 1]
    g_lo = float(np.quantile(pg_tr, 0.45))
    g_hi = float(np.quantile(pg_tr, 0.55))

    # J132 v2 models (new keys only; never overwrite frozen v1 models)
    m_log_v2 = make_logistic_model()
    m_log_v2.fit(tr[FEATURE_COLS_V2].values, tr['y_bin'].values)
    p_tr_v2 = m_log_v2.predict_proba(tr[FEATURE_COLS_V2].values)[:, 1]
    p_lo_v2 = float(np.quantile(p_tr_v2, 0.45))
    p_hi_v2 = float(np.quantile(p_tr_v2, 0.55))

    m_gbm_v2 = make_gbm_model()
    m_gbm_v2.fit(tr[FEATURE_COLS_V2].values, tr['y_bin'].values)
    pg_tr_v2 = m_gbm_v2.predict_proba(tr[FEATURE_COLS_V2].values)[:, 1]
    g_lo_v2 = float(np.quantile(pg_tr_v2, 0.45))
    g_hi_v2 = float(np.quantile(pg_tr_v2, 0.55))

    # Load rule decisions for agrees_with_rule
    dd_path = os.path.join(MAIN_ROOT, 'scratch', 'onoff_journal', 'decisions_by_direction.jsonl')
    rule_map = {}
    if os.path.exists(dd_path):
        with open(dd_path) as f:
            for line in f:
                if line.strip():
                    rec = json.loads(line)
                    rule_map[(rec['unit'], rec['session_date'])] = rec['state']

    # Build dummy target rows for every active unit_dir in last 45 days (matching onoff_shadow_journal.py)
    if ml_path is None:
        out_dir = os.path.join(MAIN_ROOT, 'scratch', 'onoff_journal')
        os.makedirs(out_dir, exist_ok=True)
        ml_path = os.path.join(out_dir, 'ml_decisions.jsonl')
    else:
        os.makedirs(os.path.dirname(os.path.abspath(ml_path)), exist_ok=True)
    have = OSJ.load_keys(ml_path, lambda r: (r['unit'], r['session_date']))

    # Append dummy row per unit_dir and recompute causal features for target
    dummies = []
    cutoff_45 = str((pd.Timestamp(target) - pd.Timedelta(days=45)).date())
    for unit_dir, g in fires.groupby('unit_dir'):
        if len(g[g['eff_session_date'].astype(str) >= cutoff_45]) == 0 or (unit_dir, target) in have:
            continue
        dum = g.iloc[[-1]].copy()
        dum['eff_session_date'] = target
        dum['y'] = 0.0
        dum['exit_abs'] = pd.Timestamp('2100-01-01')
        dum['id'] = -1
        dummies.append(dum)

    if not dummies:
        print(f'ml_decisions: 0 new rows for {target} (already written or no recent units)')
        return

    aug_fires = pd.concat([fires] + dummies, ignore_index=True)
    aug_panel = build_unit_day_panel(aug_fires, sources)
    target_rows = aug_panel[aug_panel['eff_session_date'].astype(str) == target].copy()
    target_rows['p_hat'] = m_log.predict_proba(target_rows[FEATURE_COLS].values)[:, 1]
    target_rows['p_gbm'] = m_gbm.predict_proba(target_rows[FEATURE_COLS].values)[:, 1]
    target_rows['p_hat_v2'] = m_log_v2.predict_proba(target_rows[FEATURE_COLS_V2].values)[:, 1]
    target_rows['p_gbm_v2'] = m_gbm_v2.predict_proba(target_rows[FEATURE_COLS_V2].values)[:, 1]

    # Previous ML state from prior ml_decisions.jsonl if present
    prev_state = {}
    prev_gbm = {}
    prev_log_v2 = {}
    prev_gbm_v2 = {}
    if os.path.exists(ml_path):
        with open(ml_path) as f:
            for line in f:
                if line.strip():
                    rec = json.loads(line)
                    if rec['session_date'] < target:
                        prev_state[rec['unit']] = rec['ml_state']
                        if rec.get('gbm_state'):
                            prev_gbm[rec['unit']] = rec['gbm_state']
                        if rec.get('log_v2_state'):
                            prev_log_v2[rec['unit']] = rec['log_v2_state']
                        if rec.get('gbm_v2_state'):
                            prev_gbm_v2[rec['unit']] = rec['gbm_v2_state']

    n_written = 0
    with open(ml_path, 'a') as fh:
        for r in target_rows.itertuples():
            if (r.unit_dir, target) in have:
                continue
            p_hat = float(r.p_hat)
            st = prev_state.get(r.unit_dir, 'ON')
            if p_hat >= p_hi:
                st = 'ON'
            elif p_hat <= p_lo:
                st = 'BENCHED'
            pg = float(r.p_gbm)
            gst = prev_gbm.get(r.unit_dir, 'ON')
            if pg >= g_hi:
                gst = 'ON'
            elif pg <= g_lo:
                gst = 'BENCHED'
            p_v2 = float(r.p_hat_v2)
            st_v2 = prev_log_v2.get(r.unit_dir, 'ON')
            if p_v2 >= p_hi_v2:
                st_v2 = 'ON'
            elif p_v2 <= p_lo_v2:
                st_v2 = 'BENCHED'
            pg_v2 = float(r.p_gbm_v2)
            gst_v2 = prev_gbm_v2.get(r.unit_dir, 'ON')
            if pg_v2 >= g_hi_v2:
                gst_v2 = 'ON'
            elif pg_v2 <= g_lo_v2:
                gst_v2 = 'BENCHED'
            rule_st = rule_map.get((r.unit_dir, target))
            rec = {
                'session_date': target,
                'unit': r.unit_dir,
                'p_hat': round(p_hat, 4),
                'ml_state': st,
                'rule_state': rule_st,
                'agrees_with_rule': (st == rule_st) if rule_st is not None else None,
                'p_lo': round(p_lo, 4),
                'p_hi': round(p_hi, 4),
                'model': 'ML_LOGISTIC',
                'gbm_p_hat': round(pg, 4),
                'gbm_state': gst,
                'gbm_p_lo': round(g_lo, 4),
                'gbm_p_hi': round(g_hi, 4),
                'log_v2_p_hat': round(p_v2, 4),
                'log_v2_state': st_v2,
                'log_v2_p_lo': round(p_lo_v2, 4),
                'log_v2_p_hi': round(p_hi_v2, 4),
                'gbm_v2_p_hat': round(pg_v2, 4),
                'gbm_v2_state': gst_v2,
                'gbm_v2_p_lo': round(g_lo_v2, 4),
                'gbm_v2_p_hi': round(g_hi_v2, 4),
                'vix_version': 'v2',
                'decided_at': dt.datetime.now().isoformat(timespec='seconds'),
                'source': 'engine_b_ml --shadow-next (shadow; no orders)',
            }
            fh.write(json.dumps(rec) + '\n')
            n_written += 1
    print(f'ml_decisions: wrote {n_written} rows for {target} (p_lo={p_lo:.4f}, p_hi={p_hi:.4f})')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--shadow-next', action='store_true', help='Write next session shadow ML calls to ml_decisions.jsonl')
    ap.add_argument('--run-explore-v2', action='store_true', help='J132: run v2 VIX + corrected sim explore and compare vs v1/simple/placebo/B0')
    ap.add_argument('--look-id', type=int, default=None, help='Reuse an already-logged look id for this run')
    args = ap.parse_args()
    if args.shadow_next:
        run_shadow_next()
        return
    if args.run_explore_v2:
        run_explore_v2(look_id=args.look_id)
        return

    fires = prepare_all_fires(window_end=WINDOW_END)
    sources = load_macro_sources(bar_start=BACKFILL_MIN, bar_end='2026-12-01')
    panel = build_unit_day_panel(fires, sources)

    # Log ONE look before running OOS evaluation
    n_units = int(panel['unit_dir'].nunique())
    look_res = log_explore_look(tests_count=n_units * 2)
    print(f'Logged explore look: {look_res}', flush=True)

    oos, last_model = run_walk_forward(panel, warmup_sessions=WARMUP_SESSIONS)
    oos = compute_comparators(fires, oos)

    unit_dir_rows = [summarize_unit(u, g.reset_index(drop=True), 'unit_dir') for u, g in oos.groupby('unit_dir', sort=True)]
    pooled_rows = [summarize_unit(u, g.reset_index(drop=True), 'unit') for u, g in oos.groupby('unit', sort=True)]

    # Overall portfolio summary across all OOS unit_dir rows
    overall = summarize_unit('ALL_POOLED', oos, 'unit')

    # Calibration by p_hat decile
    oos['decile'] = pd.qcut(oos['p_log'], 10, labels=False, duplicates='drop')
    cal = []
    for dec, g in oos.groupby('decile', sort=True):
        cal.append({
            'decile': int(dec),
            'n': int(len(g)),
            'mean_p_hat': round(float(g['p_log'].mean()), 4),
            'emp_pos_rate': round(float(g['y_bin'].mean()), 4),
            'mean_day_pnl': round(float(g['day_pnl'].mean()), 2),
        })

    # Logistic coefficients from final expanding fold
    coefs = {}
    if last_model is not None:
        w = last_model.named_steps['clf'].coef_[0]
        coefs = {c: round(float(v), 4) for c, v in sorted(zip(FEATURE_COLS, w), key=lambda x: -abs(x[1]))}

    out_dir = os.path.join(ROOT, 'reports')
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, 'engine_b_ml_explore_2026-11-25.json')
    payload = {
        'prereg': 'docs/ENGINE_B_ML_PREREG_20261125.md',
        'look': look_res,
        'window': f'{WINDOW_START}..{WINDOW_END}',
        'oos_window': f"{oos['eff_session_date'].min()}..{oos['eff_session_date'].max()}",
        'n_oos_obs': int(len(oos)),
        'overall': overall,
        'unit_dir': unit_dir_rows,
        'pooled_family_session': pooled_rows,
        'calibration_deciles': cal,
        'logistic_coefs': coefs,
    }
    with open(out_path, 'w') as f:
        json.dump(payload, f, indent=2)
    print(f'Wrote {out_path} (n_oos_obs={len(oos)}, overall={overall})')


if __name__ == '__main__':
    main()
