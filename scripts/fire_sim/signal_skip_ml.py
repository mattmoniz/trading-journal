"""Phase 2: In-the-moment per-signal skip model (hr-031 Phase 2a, explore only).

Prereg: docs/SIGNAL_SKIP_ML_PREREG_20261125.md
Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/signal_skip_ml.py --run-explore
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/signal_skip_ml.py --shadow-latest
"""
import argparse
from collections import defaultdict
import datetime as dt
import json
import math
import os
import subprocess
import sys

import numpy as np
import pandas as pd
import psycopg2
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegressionCV
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MAIN_ROOT = '/home/mmoniz/trading-journal'
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'vacuum_sim'))

import engine_b_ml as eb
import first_two_tell as FT
import intraday_brakes as ib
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
N_BOOT_DRAWS = 2000
PRIMARY_Q = 0.85
SENSITIVITY_Q = 0.90
MIN_UNIT_TRAIN = 30
COUNTED_TESTS = 9

INTRADAY_FEATURE_COLS = [
    # Group A: Market speed & expansion (unsigned)
    'speed_5m_adr20', 'speed_15m_adr20', 'range_exp_5m', 'range_exp_15m',
    'ticks_rel_5m', 'dist_travelled_30m_adr20', 'net_dist_30m_adr20',
    # Group B: Approach character (stall vs slice, unsigned)
    'efficiency_5m', 'efficiency_15m', 'range_accel_5_15', 'bar_overlap_5m', 'stall_ratio_3m',
    # Group C: Pre-fill geometry
    'risk_pts_adr20', 'dist_to_entry_adr20', 'is_inside_entry',
    # Group D: Same-unit resolved today (exit_abs < fired_ts)
    'u_resolved_cnt_today', 'u_loss_cnt_today', 'u_ro_cnt_today', 'u_worked_cnt_today',
    'u_big_loss_flag_today', 'u_pnl_today_z', 'u_min_since_last_loss',
    'lvl_loss_cnt_today', 'lvl_worked_cnt_today',
    # Group E: Other families resolved today (exit_abs < fired_ts)
    'mkt_loss_cnt_today', 'mkt_worked_cnt_today', 'mkt_ro_cnt_today',
    'mkt_loss_rate_today', 'mkt_same_dir_loss_rate_today',
    # Group G (base metadata, excluding family one-hots)
    'tod_sin', 'tod_cos', 'min_from_sess_open', 'is_rth', 'is_long', 'is_fade',
]

PREOPEN_FEATURE_COLS = [
    'vix_level', 'vix_z20', 'vix_chg_1d', 'vix1d_vix_pct60',
    'prev_rth_range_adr20', 'vol5_adr20', 'glx_range_adr20',
    'overnight_gap_adr20', 'open_vs_va', 'is_event_day',
    'dow_sin', 'dow_cos', 'u_pnl_3d_z', 'u_pos_rate_10d',
]

RATIO_FEATURE_COLS = [
    'ratio_z_all', 'ratio_z_top10',
    'ratio_out_band_all', 'ratio_out_band_top10',
    'ratio_z_spd5_all', 'ratio_z_spd5_top10',
    'ratio_z_resid_all', 'ratio_z_resid_top10',
    'has_depth',
]


class DayBlockedTimeSeriesSplit:
    """Chronological day-blocked CV splitter grouping all fires of a session together."""

    def __init__(self, n_splits=3):
        self.n_splits = n_splits

    def get_n_splits(self, X=None, y=None, groups=None):
        return self.n_splits

    def split(self, X, y=None, groups=None):
        if groups is None:
            raise ValueError('DayBlockedTimeSeriesSplit requires groups=eff_session_date')
        g_arr = np.asarray(groups).astype(str)
        u_dates = np.array(sorted(set(g_arr.tolist())))
        if len(u_dates) < self.n_splits + 1:
            raise ValueError(f'Need >= {self.n_splits + 1} unique dates, got {len(u_dates)}')
        chunks = np.array_split(u_dates, self.n_splits + 1)
        for k in range(self.n_splits):
            tr_dates = set(np.concatenate(chunks[: k + 1]).tolist())
            va_dates = set(chunks[k + 1].tolist())
            tr_idx = np.where(np.isin(g_arr, list(tr_dates)))[0]
            va_idx = np.where(np.isin(g_arr, list(va_dates)))[0]
            if len(tr_idx) > 0 and len(va_idx) > 0:
                yield tr_idx, va_idx


def _to_naive_et_series(s):
    ts = pd.to_datetime(s, errors='coerce')
    if getattr(ts.dt, 'tz', None) is not None:
        ts = ts.dt.tz_convert('America/New_York').dt.tz_localize(None)
    return ts


def load_all_sources(bar_start=BACKFILL_MIN, bar_end='2026-12-31', load_depth=True):
    """Load macro sources, 1-min bars (with open, num_trades, volume), and 500V depth ratio series."""
    src = eb.load_macro_sources(bar_start=bar_start, bar_end=bar_end)
    e = eb.load_env()
    conn = psycopg2.connect(
        host=e.get('DB_HOST', 'localhost'),
        port=int(e.get('DB_PORT', 5432)),
        dbname=e['DB_NAME'],
        user=e['DB_USER'],
        password=e['DB_PASSWORD'],
    )
    try:
        bars_df = pd.read_sql(
            """
            SELECT ts, open::float AS open, high::float AS high, low::float AS low,
                   close::float AS close, num_trades::float AS num_trades, volume::float AS volume
            FROM price_bars_primary
            WHERE symbol = 'NQ'
              AND ts >= %s
              AND ts < %s
            ORDER BY ts
            """,
            conn,
            params=(bar_start, bar_end),
        )
        bars_df['ts'] = _to_naive_et_series(bars_df['ts'])
        bars_df = bars_df.sort_values('ts').reset_index(drop=True)
    finally:
        conn.close()
    src['bars'] = bars_df

    if load_depth:
        src['depth_bars'] = load_depth_ratio_bars(lo=BACKFILL_MIN, hi=bar_end[:10])
    else:
        src['depth_bars'] = _empty_depth_bars()
    return src


def _empty_depth_bars():
    return pd.DataFrame({
        'bar_end_ts': pd.to_datetime([]),
        'z_all': np.array([], dtype=float),
        'z_top10': np.array([], dtype=float),
        'etr_z': np.array([], dtype=float),
    })


def load_depth_ratio_bars(lo=BACKFILL_MIN, hi=WINDOW_END):
    """Load 500V real-depth ratio_z (ALL & TOP10) and etr_z from depth_sessions.LIVE_SOURCES."""
    vac_dir = os.path.join(ROOT, 'scripts', 'vacuum_sim')
    if vac_dir in sys.path:
        sys.path.remove(vac_dir)
    sys.path.insert(0, vac_dir)
    if 'features' in sys.modules and not getattr(sys.modules['features'], '__file__', '').startswith(vac_dir):
        del sys.modules['features']
    import depth_sessions as DS
    import features as Fm

    # Ensure Fm.ROOT points to MAIN_ROOT where scratch/ caches live
    Fm.ROOT = MAIN_ROOT
    rows = []
    for X in DS.bar_sessions(lo, hi, DS.LIVE_SOURCES, depth=True):
        if 'skip' in X:
            continue
        d_str = X['date']
        if SEALED_START <= d_str <= SEALED_END:
            continue
        rz_all = DS.ratio_z(X['F'], X['cont'], 'ALL')
        rz_top10 = DS.ratio_z(X['F'], X['cont'], 'TOP10')
        if rz_all is None and rz_top10 is None:
            continue
        n0 = int(X['n0'])
        en = X['P']['en'][n0:]
        d0 = pd.Timestamp(d_str) - pd.Timedelta(days=1) + pd.Timedelta(hours=18)
        bar_end_ts = d0 + pd.to_timedelta(en, unit='s')

        etr = X['F']['etr']
        em, es = Fm.sma_sd(etr)
        etr_z = (etr - em) / np.where(es > 1e-12, es, np.nan)

        z_all = rz_all[1][n0:] if rz_all is not None else np.full(len(en), np.nan)
        z_top10 = rz_top10[1][n0:] if rz_top10 is not None else np.full(len(en), np.nan)
        rows.append(pd.DataFrame({
            'bar_end_ts': bar_end_ts,
            'z_all': z_all.astype(float),
            'z_top10': z_top10.astype(float),
            'etr_z': etr_z[n0:].astype(float),
        }))
    if not rows:
        return _empty_depth_bars()
    out = pd.concat(rows, ignore_index=True).sort_values('bar_end_ts').reset_index(drop=True)
    return out


def prepare_clean_fires(window_end=WINDOW_END, sim_path=None, fires_path=None):
    """Load clean simulable fires with causal payoff geometry, sig_class_2d, and unit_dir."""
    SD.WINDOW_END = window_end
    d = FT.load_enriched_fires(sim_path=sim_path, fires_path=fires_path)
    eb.assert_no_sealed_dates(d['eff_session_date'], label='signal_skip fires')
    d = FT.classify_signals_causally(d)
    d['dir'] = np.where(
        d['setup_type'].astype(str).str.contains('_LONG'),
        'LONG',
        np.where(d['setup_type'].astype(str).str.contains('_SHORT'), 'SHORT', 'NA'),
    )
    d['unit_dir'] = d['switching_family'].astype(str) + '|' + d['dir'] + '|' + d['sess'].astype(str)
    d['is_fade'] = d['bet_class'].astype(str).isin(['VALUE_FADE', 'GLOBEX_LEVEL']).astype(float)
    d['is_long_flag'] = np.where(pd.to_numeric(d['is_long'], errors='coerce') == 1, 1.0, 0.0)
    d['fired_ts'] = _to_naive_et_series(d['fired_ts'])
    d['exit_abs'] = _to_naive_et_series(d['exit_abs'])
    d['dollars_LIVE'] = pd.to_numeric(d['dollars_LIVE'], errors='coerce').fillna(0.0)
    d['y_skip'] = d['sig_class_2d'].isin(['RUN_OVER', 'FAIR-FIGHT']).astype(int)

    # Causal big_loss flag per dist_pool (trailing P90 of prior-session losses, >= 15 prior losses)
    d = d.sort_values(['eff_session_date', 'fired_ts', 'id'], kind='mergesort').reset_index(drop=True)
    is_loss = d['sig_class_2d'].isin(['RUN_OVER', 'FAIR-FIGHT']).values
    big = np.zeros(len(d), dtype=bool)
    for _, g in d.groupby('dist_pool', sort=False):
        sess_sorted = sorted(g['eff_session_date'].astype(str).unique())
        for sd_ in sess_sorted:
            prior = g[(g['eff_session_date'].astype(str) < sd_) & g['sig_class_2d'].isin(['RUN_OVER', 'FAIR-FIGHT'])]['dollars_LIVE']
            if len(prior) < 15:
                continue
            thr = float(np.quantile(-prior.values, 0.90))
            idx = g.index[(g['eff_session_date'].astype(str) == sd_) & g['sig_class_2d'].isin(['RUN_OVER', 'FAIR-FIGHT']) & (-g['dollars_LIVE'] > thr)]
            big[idx] = True
    d['big_loss'] = big
    d['sig_class_mix'] = np.where(d['big_loss'], 'RUN_OVER', d['sig_class_2d'])
    return d


def _prepare_bar_arrays(bars_df):
    """Precompute rolling 1-min arrays and causal trailing-60-session 15-min TOD medians."""
    b = bars_df.copy()
    b['ts'] = _to_naive_et_series(b['ts'])
    b = b.sort_values('ts').reset_index(drop=True)
    n = len(b)
    if n == 0:
        return None

    o = b['open'].values.astype(float)
    h = b['high'].values.astype(float)
    l = b['low'].values.astype(float)
    c = b['close'].values.astype(float)
    nt = pd.to_numeric(b['num_trades'], errors='coerce').values.astype(float) if 'num_trades' in b.columns else np.full(n, np.nan)
    vol = pd.to_numeric(b['volume'], errors='coerce').values.astype(float) if 'volume' in b.columns else np.full(n, np.nan)
    fb = (~np.isfinite(nt)) | (nt <= 0)
    ticks = np.where(fb, np.where(np.isfinite(vol), vol, 0.0), nt)

    s_h = pd.Series(h)
    s_l = pd.Series(l)
    s_t = pd.Series(ticks)
    r5 = (s_h.rolling(5, min_periods=5).max() - s_l.rolling(5, min_periods=5).min()).values
    r15 = (s_h.rolling(15, min_periods=15).max() - s_l.rolling(15, min_periods=15).min()).values
    t5 = s_t.rolling(5, min_periods=5).sum().values

    hm = b['ts'].dt.hour.values * 60 + b['ts'].dt.minute.values
    is_rth = (hm >= 570) & (hm <= 959)
    tod_bucket = (hm // 15) * 15
    eff_d = np.where(hm >= 1080, (b['ts'] + pd.Timedelta(days=1)).dt.date.astype(str), b['ts'].dt.date.astype(str))

    tmp = pd.DataFrame({
        'eff_d': eff_d,
        'sess': np.where(is_rth, 'RTH', 'GLX'),
        'tod': tod_bucket,
        'r5': r5,
        'r15': r15,
        't5': t5,
    })
    sess_med = tmp.groupby(['sess', 'tod', 'eff_d'], sort=True).agg(
        r5=('r5', 'median'), r15=('r15', 'median'), t5=('t5', 'median'),
    ).reset_index()

    # Causal trailing-60-session median per (sess, tod, eff_d) using strictly prior dates
    tod_norm = {}
    for (sess, tod), g in sess_med.groupby(['sess', 'tod'], sort=False):
        g = g.sort_values('eff_d')
        ds = g['eff_d'].values
        r5v, r15v, t5v = g['r5'].values, g['r15'].values, g['t5'].values
        for i, d_str in enumerate(ds):
            lo_i = max(0, i - 60)
            if i == 0:
                continue
            m_r5 = float(np.nanmedian(r5v[lo_i:i])) if np.isfinite(r5v[lo_i:i]).any() else np.nan
            m_r15 = float(np.nanmedian(r15v[lo_i:i])) if np.isfinite(r15v[lo_i:i]).any() else np.nan
            m_t5 = float(np.nanmedian(t5v[lo_i:i])) if np.isfinite(t5v[lo_i:i]).any() else np.nan
            tod_norm[(sess, int(tod), str(d_str))] = (m_r5, m_r15, m_t5)

    # Causal trailing-20d RTH ADR20 per eff_d (strictly prior completed RTH dates)
    rth_only = b[is_rth].copy()
    rth_only['bdate'] = rth_only['ts'].dt.date.astype(str)
    daily_rth = rth_only.groupby('bdate', sort=True).agg(hi=('high', 'max'), lo=('low', 'min'), n=('close', 'count'))
    daily_rth = daily_rth[daily_rth['n'] >= 60]
    adr_map = {}
    rth_dates = daily_rth.index.values
    rth_rng = (daily_rth['hi'] - daily_rth['lo']).values
    all_eff_dates = sorted(set(eff_d.tolist()))
    for d_str in all_eff_dates:
        # Prior RTH dates strictly < d_str (for GLX of d_str, RTH of d_str hasn't happened yet; for RTH of d_str, prior < d_str)
        pos = np.searchsorted(rth_dates, d_str, side='left')
        if pos > 0:
            lo_i = max(0, pos - 20)
            adr_map[d_str] = float(np.median(rth_rng[lo_i:pos]))

    return {
        'ts_ns': b['ts'].values.astype('datetime64[ns]').astype(np.int64),
        'o': o, 'h': h, 'l': l, 'c': c, 'ticks': ticks, 'fb': fb,
        'r5': r5, 'r15': r15, 't5': t5,
        'tod_norm': tod_norm,
        'adr_map': adr_map,
    }


def _causal_ols_resid(z_arr, etr_arr, idx, window=200, min_obs=30):
    """Fit z ~ a + b * etr_z on strictly prior bars [idx-window : idx) and return residual at idx."""
    if idx < 0 or not (np.isfinite(z_arr[idx]) and np.isfinite(etr_arr[idx])):
        return np.nan
    lo = max(0, idx - window)
    zx = z_arr[lo:idx]
    ex = etr_arr[lo:idx]
    m = np.isfinite(zx) & np.isfinite(ex)
    if int(m.sum()) < min_obs:
        return np.nan
    xv = ex[m]
    yv = zx[m]
    vx = float(np.var(xv))
    if vx <= 1e-12:
        return np.nan
    mx = float(np.mean(xv))
    my = float(np.mean(yv))
    b = float(np.mean((xv - mx) * (yv - my)) / vx)
    a = my - b * mx
    return float(z_arr[idx] - (a + b * etr_arr[idx]))


def build_fire_feature_table(fires_df, sources):
    """Build strictly causal per-fire feature matrix keyed by active_setups.id."""
    eb.assert_no_sealed_dates(fires_df['eff_session_date'], label='feature fires')
    df = fires_df.sort_values(['eff_session_date', 'fired_ts', 'id'], kind='mergesort').reset_index(drop=True)

    # Precompute macro features once per (eff_session_date, sess)
    macro_cache = {}
    for d_str, sess in sorted({(str(r.eff_session_date), str(r.sess)) for r in df.itertuples()}):
        macro_cache[(d_str, sess)] = eb.build_macro_features_for_session(d_str, sess, sources)

    # Precompute unit_dir trailing-60d SD and prior-session stats (strictly exit_abs < dec_t)
    unit_pre_cache = {}
    for unit_dir, ug in df.groupby('unit_dir', sort=True):
        sess = str(ug['sess'].iloc[0])
        day_list = []
        for d_str, dg in ug.groupby('eff_session_date', sort=True):
            day_list.append((str(d_str), dg['exit_abs'].values, dg['dollars_LIVE'].values.astype(float)))
        for idx, (d_str, _, _) in enumerate(day_list):
            dec_t = SD.decision_time_for_session(d_str, sess).to_datetime64()
            hist = []
            for _, p_ex, p_y in day_list[:idx]:
                res_m = p_ex < dec_t
                if res_m.any():
                    hist.append(float(p_y[res_m].sum()))
            pnls = np.array(hist, dtype=float)
            sd_60 = float(pnls[-60:].std(ddof=1)) if len(pnls) >= 5 and float(pnls[-60:].std(ddof=1)) > 0 else 100.0
            u_pnl_3d_z = float(pnls[-3:].sum() / (sd_60 * math.sqrt(min(len(pnls), 3)))) if len(pnls) >= 1 else 0.0
            u_pos_rate_10d = float((pnls[-10:] > 0).mean()) if len(pnls) >= 1 else 0.5
            unit_pre_cache[(unit_dir, d_str)] = (sd_60, u_pnl_3d_z, u_pos_rate_10d)

    bar_arr = _prepare_bar_arrays(sources['bars'])
    db_df = sources.get('depth_bars', _empty_depth_bars())
    if len(db_df) > 0:
        db_df = db_df.sort_values('bar_end_ts').reset_index(drop=True)
        db_ts_ns = _to_naive_et_series(db_df['bar_end_ts']).values.astype('datetime64[ns]').astype(np.int64)
        db_z_all = db_df['z_all'].values.astype(float)
        db_z_top10 = db_df['z_top10'].values.astype(float)
        db_etr_z = db_df['etr_z'].values.astype(float)
    else:
        db_ts_ns = np.array([], dtype=np.int64)
        db_z_all = db_z_top10 = db_etr_z = np.array([], dtype=float)

    # Group resolved fires per session for Group D/E (strictly exit_abs < fired_ts, keyed by id)
    sess_fires = {}
    for d_str, g in df.groupby('eff_session_date', sort=False):
        sess_fires[str(d_str)] = (
            g['id'].values,
            g['unit_dir'].astype(str).values,
            g['level_unit_key'].astype(str).values,
            g['dir'].astype(str).values,
            g['exit_abs'].values.astype('datetime64[ns]').astype(np.int64),
            g['sig_class_2d'].astype(str).values,
            g['big_loss'].values.astype(bool),
            g['dollars_LIVE'].values.astype(float),
        )

    rows = []
    eps = 1e-6
    for r in df.itertuples():
        fid = int(r.id)
        d_str = str(r.eff_session_date)
        sess = str(r.sess)
        udir = str(r.unit_dir)
        lkey = str(r.level_unit_key)
        fdir = str(r.dir)
        fts = pd.Timestamp(r.fired_ts)
        fts_ns = int(fts.to_datetime64().astype('datetime64[ns]').astype(np.int64))

        # Session start & TOD
        sess_start = pd.Timestamp(d_str) - pd.Timedelta(hours=6)
        min_from_open = float((fts - sess_start).total_seconds() / 60.0)
        frac = max(0.0, min(1.0, min_from_open / (23.0 * 60.0)))
        tod_sin = math.sin(2.0 * math.pi * frac)
        tod_cos = math.cos(2.0 * math.pi * frac)

        # ADR20 (prior completed RTH days)
        adr20 = bar_arr['adr_map'].get(d_str, np.nan) if bar_arr is not None else np.nan
        if not (np.isfinite(adr20) and adr20 > 0):
            adr20 = 200.0

        # Group A & B: 1-min bars with ts <= floor(fired_ts) - 1 min
        t_end = fts.floor('min') - pd.Timedelta(minutes=1)
        t_end_ns = int(t_end.to_datetime64().astype('datetime64[ns]').astype(np.int64))
        speed_5m = speed_15m = rexp_5m = rexp_15m = ticks_rel_5m = np.nan
        dist_30m = net_30m = eff_5m = eff_15m = raccel = overlap_5m = stall_3m = np.nan
        bar_lag_min = np.nan
        ticks_fb = 0.0

        if bar_arr is not None and len(bar_arr['ts_ns']) > 0:
            b_idx = int(np.searchsorted(bar_arr['ts_ns'], t_end_ns, side='right')) - 1
            if b_idx >= 0:
                bar_lag_min = float((t_end_ns - bar_arr['ts_ns'][b_idx]) / 60e9)
            if b_idx >= 30 and bar_lag_min <= 5.0:
                c = bar_arr['c']
                o = bar_arr['o']
                h = bar_arr['h']
                l = bar_arr['l']
                ticks_fb = 1.0 if bar_arr['fb'][max(0, b_idx - 4):b_idx + 1].any() else 0.0

                speed_5m = abs(c[b_idx] - c[b_idx - 5]) / adr20
                speed_15m = abs(c[b_idx] - c[b_idx - 15]) / adr20
                r5_cur = bar_arr['r5'][b_idx]
                r15_cur = bar_arr['r15'][b_idx]
                t5_cur = bar_arr['t5'][b_idx]

                hm_end = t_end.hour * 60 + t_end.minute
                tod_b = (hm_end // 15) * 15
                norm = bar_arr['tod_norm'].get((sess, tod_b, d_str))
                if norm is not None:
                    m_r5, m_r15, m_t5 = norm
                    if np.isfinite(m_r5) and m_r5 > eps:
                        rexp_5m = float(r5_cur / m_r5)
                    if np.isfinite(m_r15) and m_r15 > eps:
                        rexp_15m = float(r15_cur / m_r15)
                    if np.isfinite(m_t5) and m_t5 > eps:
                        ticks_rel_5m = float(t5_cur / m_t5)

                dc = np.abs(np.diff(c[b_idx - 30:b_idx + 1]))
                dist_30m = float(dc.sum() / adr20)
                net_30m = float(abs(c[b_idx] - c[b_idx - 30]) / adr20)

                rng_5 = np.maximum(h[b_idx - 4:b_idx + 1] - l[b_idx - 4:b_idx + 1], 0.0)
                rng_15 = np.maximum(h[b_idx - 14:b_idx + 1] - l[b_idx - 14:b_idx + 1], 0.0)
                eff_5m = float(abs(c[b_idx] - o[b_idx - 4]) / max(float(rng_5.sum()), eps))
                eff_15m = float(abs(c[b_idx] - o[b_idx - 14]) / max(float(rng_15.sum()), eps))
                raccel = float(r5_cur / max(r15_cur / 3.0, eps))

                # Mean pairwise overlap fraction across last 5 bars
                ov_sum = 0.0
                ov_cnt = 0
                for p in range(b_idx - 4, b_idx + 1):
                    for q in range(p + 1, b_idx + 1):
                        inter = max(0.0, min(h[p], h[q]) - max(l[p], l[q]))
                        uni = max(h[p], h[q]) - min(l[p], l[q])
                        ov_sum += inter / max(uni, eps)
                        ov_cnt += 1
                overlap_5m = float(ov_sum / max(ov_cnt, 1))
                rng_3 = np.maximum(h[b_idx - 2:b_idx + 1] - l[b_idx - 2:b_idx + 1], 0.0)
                stall_3m = float(abs(c[b_idx] - o[b_idx - 2]) / max(float(rng_3.sum()), eps))

        # Group C: Pre-fill geometry (zero *_LIVE fields)
        pad = float(r.price_at_detection) if np.isfinite(r.price_at_detection) else np.nan
        ezl = float(r.entry_zone_low) if np.isfinite(r.entry_zone_low) else np.nan
        ezh = float(r.entry_zone_high) if np.isfinite(r.entry_zone_high) else np.nan
        entry_ref = pad if np.isfinite(pad) else 0.5 * (ezl + ezh)
        risk_pts_adr20 = float(r.R_pts) / adr20
        if np.isfinite(pad) and np.isfinite(ezl) and np.isfinite(ezh):
            dist_to_entry_adr20 = float(abs(pad - 0.5 * (ezl + ezh)) / adr20)
        else:
            dist_to_entry_adr20 = 0.0
        is_inside = 1.0 if str(getattr(r, 'entry_kind', '')) == 'INSIDE' else 0.0

        # Group D & E: Same-day resolved trades (strictly exit_abs < fired_ts, exclude self id)
        sd_60, u_pnl_3d_z, u_pos_rate_10d = unit_pre_cache[(udir, d_str)]
        s_ids, s_udirs, s_lkeys, s_dirs, s_ex, s_cls, s_big, s_dol = sess_fires[d_str]
        res_m = (s_ex < fts_ns) & (s_ids != fid)

        u_m = res_m & (s_udirs == udir)
        u_res_cnt = float(u_m.sum())
        u_loss_m = u_m & np.isin(s_cls, ['RUN_OVER', 'FAIR-FIGHT'])
        u_loss_cnt = float(u_loss_m.sum())
        u_ro_cnt = float((u_m & (s_cls == 'RUN_OVER')).sum())
        u_worked_cnt = float((u_m & (s_cls == 'WORKED')).sum())
        u_big_flag = 1.0 if (u_m & s_big).any() else 0.0
        u_pnl_today_z = float(s_dol[u_m].sum() / sd_60) if u_m.any() else 0.0
        if u_loss_m.any():
            last_loss_ns = int(s_ex[u_loss_m].max())
            u_min_since_loss = float((fts_ns - last_loss_ns) / 60e9)
        else:
            u_min_since_loss = 1440.0

        lvl_m = res_m & (s_lkeys == lkey)
        lvl_loss_cnt = float((lvl_m & np.isin(s_cls, ['RUN_OVER', 'FAIR-FIGHT'])).sum())
        lvl_worked_cnt = float((lvl_m & (s_cls == 'WORKED')).sum())

        oth_m = res_m & (s_udirs != udir)
        mkt_loss_cnt = float((oth_m & np.isin(s_cls, ['RUN_OVER', 'FAIR-FIGHT'])).sum())
        mkt_worked_cnt = float((oth_m & (s_cls == 'WORKED')).sum())
        mkt_ro_cnt = float((oth_m & (s_cls == 'RUN_OVER')).sum())
        mkt_loss_rate = float(mkt_loss_cnt / oth_m.sum()) if oth_m.any() else 0.5
        same_dir_m = oth_m & (s_dirs == fdir)
        if same_dir_m.any():
            mkt_same_dir_loss_rate = float((same_dir_m & np.isin(s_cls, ['RUN_OVER', 'FAIR-FIGHT'])).sum() / same_dir_m.sum())
        else:
            mkt_same_dir_loss_rate = 0.5

        # Group H: 500V real-depth ratio features strictly closed before floor(fired_ts) - 1 min
        rz_all = rz_top10 = rob_all = rob_top10 = np.nan
        rspd_all = rspd_top10 = rres_all = rres_top10 = np.nan
        has_depth = 0.0
        if len(db_ts_ns) > 0:
            # strictly < t_end_ns (floor(fired_ts) - 1 min)
            d_idx = int(np.searchsorted(db_ts_ns, t_end_ns, side='left')) - 1
            if d_idx >= 0 and (t_end_ns - db_ts_ns[d_idx]) <= int(4 * 3600 * 1e9):
                va = db_z_all[d_idx]
                vt = db_z_top10[d_idx]
                if np.isfinite(va) or np.isfinite(vt):
                    has_depth = 1.0
                if np.isfinite(va):
                    rz_all = float(va)
                    rob_all = 1.0 if abs(va) >= 2.0 else 0.0
                    if d_idx >= 5 and np.isfinite(db_z_all[d_idx - 5]) and (db_ts_ns[d_idx] - db_ts_ns[d_idx - 5]) <= int(4 * 3600 * 1e9):
                        rspd_all = float(abs(va - db_z_all[d_idx - 5]))
                    rres_all = _causal_ols_resid(db_z_all, db_etr_z, d_idx)
                if np.isfinite(vt):
                    rz_top10 = float(vt)
                    rob_top10 = 1.0 if abs(vt) >= 2.0 else 0.0
                    if d_idx >= 5 and np.isfinite(db_z_top10[d_idx - 5]) and (db_ts_ns[d_idx] - db_ts_ns[d_idx - 5]) <= int(4 * 3600 * 1e9):
                        rspd_top10 = float(abs(vt - db_z_top10[d_idx - 5]))
                    rres_top10 = _causal_ols_resid(db_z_top10, db_etr_z, d_idx)

        mac = macro_cache[(d_str, sess)]
        rows.append({
            'id': fid,
            'eff_session_date': d_str,
            'fired_ts': fts,
            'exit_abs': pd.Timestamp(r.exit_abs),
            'unit_dir': udir,
            'unit': f'{r.switching_family}|{sess}',
            'switching_family': str(r.switching_family),
            'sess': sess,
            'dir': fdir,
            'y_skip': int(r.y_skip),
            'dollars_LIVE': float(r.dollars_LIVE),
            'sig_class_mix': str(r.sig_class_mix),
            'bar_lag_min': bar_lag_min,
            'ticks_fallback_used': ticks_fb,
            # Group A
            'speed_5m_adr20': speed_5m,
            'speed_15m_adr20': speed_15m,
            'range_exp_5m': rexp_5m,
            'range_exp_15m': rexp_15m,
            'ticks_rel_5m': ticks_rel_5m,
            'dist_travelled_30m_adr20': dist_30m,
            'net_dist_30m_adr20': net_30m,
            # Group B
            'efficiency_5m': eff_5m,
            'efficiency_15m': eff_15m,
            'range_accel_5_15': raccel,
            'bar_overlap_5m': overlap_5m,
            'stall_ratio_3m': stall_3m,
            # Group C
            'risk_pts_adr20': risk_pts_adr20,
            'dist_to_entry_adr20': dist_to_entry_adr20,
            'is_inside_entry': is_inside,
            # Group D
            'u_resolved_cnt_today': u_res_cnt,
            'u_loss_cnt_today': u_loss_cnt,
            'u_ro_cnt_today': u_ro_cnt,
            'u_worked_cnt_today': u_worked_cnt,
            'u_big_loss_flag_today': u_big_flag,
            'u_pnl_today_z': u_pnl_today_z,
            'u_min_since_last_loss': u_min_since_loss,
            'lvl_loss_cnt_today': lvl_loss_cnt,
            'lvl_worked_cnt_today': lvl_worked_cnt,
            # Group E
            'mkt_loss_cnt_today': mkt_loss_cnt,
            'mkt_worked_cnt_today': mkt_worked_cnt,
            'mkt_ro_cnt_today': mkt_ro_cnt,
            'mkt_loss_rate_today': mkt_loss_rate,
            'mkt_same_dir_loss_rate_today': mkt_same_dir_loss_rate,
            # Group F
            'vix_level': mac['vix_level'],
            'vix_z20': mac['vix_z20'],
            'vix_chg_1d': mac['vix_chg_1d'],
            'vix1d_vix_pct60': mac['vix1d_vix_pct60'],
            'prev_rth_range_adr20': mac['prev_rth_range_adr20'],
            'vol5_adr20': mac['vol5_adr20'],
            'glx_range_adr20': mac['glx_range_adr20'],
            'overnight_gap_adr20': mac['overnight_gap_adr20'],
            'open_vs_va': mac['open_vs_va'],
            'is_event_day': mac['is_event_day'],
            'dow_sin': mac['dow_sin'],
            'dow_cos': mac['dow_cos'],
            'u_pnl_3d_z': u_pnl_3d_z,
            'u_pos_rate_10d': u_pos_rate_10d,
            # Group G
            'tod_sin': tod_sin,
            'tod_cos': tod_cos,
            'min_from_sess_open': min_from_open,
            'is_rth': 1.0 if sess == 'RTH' else 0.0,
            'is_long': float(r.is_long_flag),
            'is_fade': float(r.is_fade),
            # Group H
            'ratio_z_all': rz_all,
            'ratio_z_top10': rz_top10,
            'ratio_out_band_all': rob_all,
            'ratio_out_band_top10': rob_top10,
            'ratio_z_spd5_all': rspd_all,
            'ratio_z_spd5_top10': rspd_top10,
            'ratio_z_resid_all': rres_all,
            'ratio_z_resid_top10': rres_top10,
            'has_depth': has_depth,
        })

    out = pd.DataFrame(rows)
    # Add switching_family one-hots
    fams = sorted(out['switching_family'].unique().tolist())
    fam_cols = []
    for fam in fams:
        col = f'fam_{fam}'
        out[col] = (out['switching_family'] == fam).astype(float)
        fam_cols.append(col)
    out.attrs['fam_cols'] = fam_cols
    return out


def get_feature_sets(df):
    fam_cols = [c for c in df.columns if c.startswith('fam_')]
    full_cols = INTRADAY_FEATURE_COLS + PREOPEN_FEATURE_COLS + RATIO_FEATURE_COLS + fam_cols
    no_fam_cols = INTRADAY_FEATURE_COLS + PREOPEN_FEATURE_COLS + RATIO_FEATURE_COLS
    no_ratio_cols = INTRADAY_FEATURE_COLS + PREOPEN_FEATURE_COLS + fam_cols
    intraday_only_cols = INTRADAY_FEATURE_COLS + RATIO_FEATURE_COLS + fam_cols
    return {
        'FULL': full_cols,
        'NO_FAM': no_fam_cols,
        'NO_RATIO': no_ratio_cols,
        'INTRADAY_ONLY': intraday_only_cols,
    }


def make_p2_logistic(cv=3):
    return Pipeline([
        ('imp', SimpleImputer(strategy='median')),
        ('sc', StandardScaler()),
        ('clf', LogisticRegressionCV(
            Cs=[0.005, 0.01, 0.05, 0.1, 0.5],
            cv=cv,
            l1_ratios=(0.0,),
            max_iter=1000,
            random_state=42,
        )),
    ])


def make_p2_gbm():
    return HistGradientBoostingClassifier(
        max_depth=2,
        min_samples_leaf=50,
        l2_regularization=15.0,
        learning_rate=0.03,
        max_iter=80,
        random_state=42,
    )


def make_p2_gbm_dollars():
    return HistGradientBoostingRegressor(
        loss='squared_error',
        max_depth=2,
        min_samples_leaf=50,
        l2_regularization=15.0,
        learning_rate=0.03,
        max_iter=80,
        random_state=42,
    )


def within_unit_quantile_thresholds(tr_df, score_tr, te_df, q=PRIMARY_Q, min_rows=MIN_UNIT_TRAIN):
    """Compute strictly training-fold per-unit_dir quantile threshold (fallback unit -> global)."""
    glob_q = float(np.quantile(score_tr, q))
    unit_q = {}
    for u, grp in tr_df.groupby('unit', sort=False):
        if len(grp) >= min_rows:
            unit_q[u] = float(np.quantile(score_tr[grp.index], q))
    udir_q = {}
    for ud, grp in tr_df.groupby('unit_dir', sort=False):
        if len(grp) >= min_rows:
            udir_q[ud] = float(np.quantile(score_tr[grp.index], q))
    return np.array([
        udir_q.get(r.unit_dir, unit_q.get(r.unit, glob_q))
        for r in te_df.itertuples()
    ], dtype=float)


def compute_edol_scores(tr_df, p_tr, te_df, p_te, eb_prior=20.0):
    """Compute E[dollars | x] using training-fold empirical-Bayes shrunk win/loss means per unit_dir."""
    nl_mask = tr_df['y_skip'].values == 0
    l_mask = tr_df['y_skip'].values == 1
    dol = tr_df['dollars_LIVE'].values
    g_nl = float(dol[nl_mask].mean()) if nl_mask.any() else 0.0
    g_l = float(dol[l_mask].mean()) if l_mask.any() else 0.0

    mu_nl_map = {}
    mu_l_map = {}
    for ud, grp in tr_df.groupby('unit_dir', sort=False):
        idx = grp.index.values
        nl_u = dol[idx][tr_df['y_skip'].values[idx] == 0]
        l_u = dol[idx][tr_df['y_skip'].values[idx] == 1]
        mu_nl_map[ud] = (len(nl_u) * (float(nl_u.mean()) if len(nl_u) else g_nl) + eb_prior * g_nl) / (len(nl_u) + eb_prior)
        mu_l_map[ud] = (len(l_u) * (float(l_u.mean()) if len(l_u) else g_l) + eb_prior * g_l) / (len(l_u) + eb_prior)

    tr_nl = np.array([mu_nl_map.get(u, g_nl) for u in tr_df['unit_dir']])
    tr_l = np.array([mu_l_map.get(u, g_l) for u in tr_df['unit_dir']])
    te_nl = np.array([mu_nl_map.get(u, g_nl) for u in te_df['unit_dir']])
    te_l = np.array([mu_l_map.get(u, g_l) for u in te_df['unit_dir']])
    return (1.0 - p_tr) * tr_nl + p_tr * tr_l, (1.0 - p_te) * te_nl + p_te * te_l


def run_walk_forward(feat_df, warmup_sessions=WARMUP_SESSIONS):
    """Weekly expanding-window walk-forward across all 9 counted arms + q=0.90 sensitivity."""
    eb.assert_no_sealed_dates(feat_df['eff_session_date'], label='wf panel')
    all_dates = sorted(feat_df['eff_session_date'].astype(str).unique())
    if len(all_dates) <= warmup_sessions:
        raise ValueError(f'Not enough sessions ({len(all_dates)}) for warmup={warmup_sessions}')
    oos_dates = all_dates[warmup_sessions:]
    eb.assert_no_backfill_in_oos(oos_dates, label='wf OOS')

    fsets = get_feature_sets(feat_df)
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
    last_artifacts = {}
    for wk_dates in weeks:
        wk_start = wk_dates[0]
        train_cutoff = SD.decision_time_for_session(wk_start, 'GLX')
        tr = feat_df[
            (feat_df['eff_session_date'].astype(str) < wk_start)
            & (feat_df['exit_abs'] < train_cutoff)
        ].reset_index(drop=True)
        te = feat_df[feat_df['eff_session_date'].astype(str).isin(wk_dates)].copy().reset_index(drop=True)
        if len(tr) < 50 or tr['y_skip'].nunique() < 2 or len(te) == 0:
            continue

        y_tr = tr['y_skip'].values
        groups_tr = tr['eff_session_date'].astype(str).values
        dol_tr = tr['dollars_LIVE'].values.astype(float)
        p01, p99 = np.quantile(dol_tr, [0.01, 0.99])
        dol_tr_win = np.clip(dol_tr, p01, p99)

        # 1. FULL feature set: P2_LOGISTIC, P2_GBM, P2_GBM_DOLLARS
        X_tr_full = tr[fsets['FULL']].values
        X_te_full = te[fsets['FULL']].values
        day_cv = list(DayBlockedTimeSeriesSplit(n_splits=3).split(X_tr_full, y_tr, groups_tr))

        m_log = make_p2_logistic(cv=day_cv)
        m_log.fit(X_tr_full, y_tr)
        p_tr_log = m_log.predict_proba(X_tr_full)[:, 1]
        p_te_log = m_log.predict_proba(X_te_full)[:, 1]
        thr_log = within_unit_quantile_thresholds(tr, p_tr_log, te, q=PRIMARY_Q)
        thr_log_90 = within_unit_quantile_thresholds(tr, p_tr_log, te, q=SENSITIVITY_Q)

        m_gbm = make_p2_gbm()
        m_gbm.fit(X_tr_full, y_tr)
        p_tr_gbm = m_gbm.predict_proba(X_tr_full)[:, 1]
        p_te_gbm = m_gbm.predict_proba(X_te_full)[:, 1]
        thr_gbm = within_unit_quantile_thresholds(tr, p_tr_gbm, te, q=PRIMARY_Q)
        thr_gbm_90 = within_unit_quantile_thresholds(tr, p_tr_gbm, te, q=SENSITIVITY_Q)

        # E_DOLLARS challengers
        ed_tr_log, ed_te_log = compute_edol_scores(tr, p_tr_log, te, p_te_log)
        thr_ed_log = within_unit_quantile_thresholds(tr, ed_tr_log, te, q=1.0 - PRIMARY_Q)
        ed_tr_gbm, ed_te_gbm = compute_edol_scores(tr, p_tr_gbm, te, p_te_gbm)
        thr_ed_gbm = within_unit_quantile_thresholds(tr, ed_tr_gbm, te, q=1.0 - PRIMARY_Q)

        # P2_GBM_DOLLARS
        m_dol = make_p2_gbm_dollars()
        m_dol.fit(X_tr_full, dol_tr_win)
        d_tr_pred = m_dol.predict(X_tr_full)
        d_te_pred = m_dol.predict(X_te_full)
        thr_dol = within_unit_quantile_thresholds(tr, d_tr_pred, te, q=1.0 - PRIMARY_Q)

        # 2. Ablations
        m_nf = make_p2_gbm()
        m_nf.fit(tr[fsets['NO_FAM']].values, y_tr)
        p_tr_nf = m_nf.predict_proba(tr[fsets['NO_FAM']].values)[:, 1]
        p_te_nf = m_nf.predict_proba(te[fsets['NO_FAM']].values)[:, 1]
        thr_nf = within_unit_quantile_thresholds(tr, p_tr_nf, te, q=PRIMARY_Q)

        m_nr_gbm = make_p2_gbm()
        m_nr_gbm.fit(tr[fsets['NO_RATIO']].values, y_tr)
        p_tr_nr_gbm = m_nr_gbm.predict_proba(tr[fsets['NO_RATIO']].values)[:, 1]
        p_te_nr_gbm = m_nr_gbm.predict_proba(te[fsets['NO_RATIO']].values)[:, 1]
        thr_nr_gbm = within_unit_quantile_thresholds(tr, p_tr_nr_gbm, te, q=PRIMARY_Q)

        m_nr_log = make_p2_logistic(cv=day_cv)
        m_nr_log.fit(tr[fsets['NO_RATIO']].values, y_tr)
        p_tr_nr_log = m_nr_log.predict_proba(tr[fsets['NO_RATIO']].values)[:, 1]
        p_te_nr_log = m_nr_log.predict_proba(te[fsets['NO_RATIO']].values)[:, 1]
        thr_nr_log = within_unit_quantile_thresholds(tr, p_tr_nr_log, te, q=PRIMARY_Q)

        m_io = make_p2_gbm()
        m_io.fit(tr[fsets['INTRADAY_ONLY']].values, y_tr)
        p_tr_io = m_io.predict_proba(tr[fsets['INTRADAY_ONLY']].values)[:, 1]
        p_te_io = m_io.predict_proba(te[fsets['INTRADAY_ONLY']].values)[:, 1]
        thr_io = within_unit_quantile_thresholds(tr, p_tr_io, te, q=PRIMARY_Q)

        te['p_log'] = p_te_log
        te['thr_log'] = thr_log
        te['skip_P2_LOGISTIC'] = p_te_log >= thr_log
        te['skip_P2_LOGISTIC_Q90'] = p_te_log >= thr_log_90

        te['p_gbm'] = p_te_gbm
        te['thr_gbm'] = thr_gbm
        te['skip_P2_GBM'] = p_te_gbm >= thr_gbm
        te['skip_P2_GBM_Q90'] = p_te_gbm >= thr_gbm_90

        te['skip_P2_LOGISTIC_EDOL'] = ed_te_log <= thr_ed_log
        te['skip_P2_GBM_EDOL'] = ed_te_gbm <= thr_ed_gbm
        te['skip_P2_GBM_DOLLARS'] = d_te_pred <= thr_dol
        te['skip_P2_GBM_NO_FAM_FEATS'] = p_te_nf >= thr_nf
        te['skip_P2_GBM_NO_RATIO'] = p_te_nr_gbm >= thr_nr_gbm
        te['skip_P2_LOGISTIC_NO_RATIO'] = p_te_nr_log >= thr_nr_log
        te['skip_P2_GBM_INTRADAY_ONLY'] = p_te_io >= thr_io

        oos_frames.append(te)
        last_artifacts = {
            'm_log': m_log, 'm_gbm': m_gbm,
            'full_cols': fsets['FULL'],
            'X_te_full': X_te_full, 'y_te': te['y_skip'].values,
        }

    oos = pd.concat(oos_frames, ignore_index=True).sort_values(['eff_session_date', 'fired_ts', 'id'], kind='mergesort').reset_index(drop=True)
    return oos, last_artifacts


def cluster_collapsed_day_bootstrap_ci(oos_df, arm_dol, base_dol, n_draws=N_BOOT_DRAWS, seed=17):
    """Cluster-collapsed per-event and daily-sum 2,000-draw day-blocked 95% bootstrap CIs (cv-025)."""
    work = pd.DataFrame({
        'd': oos_df['eff_session_date'].astype(str).values,
        'fts': oos_df['fired_ts'].values,
        'delta': arm_dol - base_dol,
    })
    # 1. Portfolio daily-sum delta CI
    daily_s = work.groupby('d', sort=True)['delta'].sum()
    d_vals = daily_s.values.astype(float)
    n_days = len(d_vals)
    if n_days == 0:
        return {'daily_ci95': [0.0, 0.0], 'event_ci95': [0.0, 0.0], 'p_one_sided': 1.0}
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n_days, size=(n_draws, n_days))
    boot_daily = d_vals[idx].sum(axis=1)
    daily_ci = [round(float(np.percentile(boot_daily, 2.5)), 2), round(float(np.percentile(boot_daily, 97.5)), 2)]
    p_one = float(np.mean(boot_daily <= 0.0))

    # 2. Cluster-collapsed per-event delta CI (collapse simultaneous (d, fts) by mean)
    ev = work.groupby(['d', 'fts'], sort=False)['delta'].mean().reset_index()
    ev_day = ev.groupby('d', sort=True)['delta'].agg(['sum', 'count'])
    ev_sums = ev_day['sum'].values.astype(float)
    ev_cnts = ev_day['count'].values.astype(float)
    boot_ev = (ev_sums[idx].sum(axis=1)) / np.maximum(ev_cnts[idx].sum(axis=1), 1.0)
    event_ci = [round(float(np.percentile(boot_ev, 2.5)), 2), round(float(np.percentile(boot_ev, 97.5)), 2)]
    return {'daily_ci95': daily_ci, 'event_ci95': event_ci, 'p_one_sided': round(p_one, 4)}


def unit_day_placebo_pct(oos_df, skip_mask, n_draws=N_PLACEBO_DRAWS, seed=43):
    """Within-(unit_dir, eff_session_date) count-matched random-skip placebo percentile."""
    dol = oos_df['dollars_LIVE'].values.astype(float)
    arm_net = float(np.where(skip_mask, 0.0, dol).sum())
    groups = []
    for (_, _), grp in oos_df.groupby(['unit_dir', 'eff_session_date'], sort=False):
        idxs = grp.index.values
        k = int(skip_mask[idxs].sum())
        if k > 0 and k < len(idxs):
            groups.append((dol[idxs], k))
        elif k >= len(idxs):
            groups.append((dol[idxs], len(idxs)))

    base_total = float(dol.sum())
    rng = np.random.default_rng(seed)
    dropped = np.zeros(n_draws, dtype=float)
    for vals, k in groups:
        m = len(vals)
        if k >= m:
            dropped += float(vals.sum())
        else:
            rk = rng.random((n_draws, m))
            di = np.argpartition(rk, k, axis=1)[:, :k]
            dropped += vals[di].sum(axis=1)
    nets = base_total - dropped
    return round(float((nets < arm_net).mean() * 100.0), 1)


def simulate_model_plus_rule(oos_df, model_skip_mask):
    """Sequential chronological replay per (unit_dir, eff_session_date): skip if model_skip OR OFF_FOR_DAY."""
    df = oos_df.copy()
    df['_m_skip'] = model_skip_mask
    # Chronological order within (unit_dir, eff_session_date)
    df = df.sort_values(['unit_dir', 'eff_session_date', 'fired_ts', 'id'], kind='mergesort')
    rule_blocked = np.zeros(len(df), dtype=bool)
    plus_blocked = np.zeros(len(df), dtype=bool)

    # Claude audit fix 2026-11-25: the rule may only react to losses that have CLOSED
    # (exit_abs < this fire's fired_ts); the J88 original reacted to any earlier fire's
    # outcome in fire order, i.e. before it resolved (lookahead, inflated OFF_FOR_DAY).
    def _replay(idxs, skip_first):
        blocked = {}
        pending = []  # (exit_ns, sig_class) of fires actually taken, unresolved so far
        off = False
        losses = 0
        for idx in idxs:
            f_ns = df.at[idx, 'fired_ts'].value
            still = []
            for ex_ns, sc in sorted(pending):
                if ex_ns < f_ns:
                    if sc == 'RUN_OVER':
                        off = True
                    elif sc == 'FAIR-FIGHT':
                        losses += 1
                        if losses >= 2:
                            off = True
                else:
                    still.append((ex_ns, sc))
            pending = still
            if off or (skip_first and df.at[idx, '_m_skip']):
                blocked[idx] = True
                continue
            pending.append((df.at[idx, 'exit_abs'].value, df.at[idx, 'sig_class_mix']))
        return blocked

    for (_, _), grp in df.groupby(['unit_dir', 'eff_session_date'], sort=False):
        idxs = grp.index.values
        for idx in _replay(idxs, False):
            rule_blocked[idx] = True
        for idx in _replay(idxs, True):
            plus_blocked[idx] = True

    return rule_blocked, plus_blocked


def incremental_delta_placebo_pct(oos_df, rule_blocked, plus_blocked, n_draws=N_PLACEBO_DRAWS, seed=44):
    """Hold OFF_FOR_DAY blocks fixed and randomly skip exact extra K_extra_d fires per day."""
    extra_mask = plus_blocked & (~rule_blocked)
    dol = oos_df['dollars_LIVE'].values.astype(float)
    plus_net = float(np.where(plus_blocked, 0.0, dol).sum())
    rule_net = float(np.where(rule_blocked, 0.0, dol).sum())

    avail_by_day = []
    for d_str, grp in oos_df.groupby('eff_session_date', sort=False):
        idxs = grp.index.values
        k_extra = int(extra_mask[idxs].sum())
        avail = idxs[~rule_blocked[idxs]]
        if k_extra > 0 and len(avail) > 0:
            avail_by_day.append((dol[avail], min(k_extra, len(avail))))

    rng = np.random.default_rng(seed)
    dropped = np.zeros(n_draws, dtype=float)
    for vals, k in avail_by_day:
        m = len(vals)
        if k >= m:
            dropped += float(vals.sum())
        else:
            rk = rng.random((n_draws, m))
            di = np.argpartition(rk, k, axis=1)[:, :k]
            dropped += vals[di].sum(axis=1)
    nets = rule_net - dropped
    return round(float((nets < plus_net).mean() * 100.0), 1)


def evaluate_all_arms(oos_df, arm_cols):
    """Evaluate ALWAYS_ON, OFF_FOR_DAY, all ML arms, and MODEL_PLUS_RULE on exact same OOS fires."""
    all_sessions = sorted(oos_df['eff_session_date'].astype(str).unique())
    dol = oos_df['dollars_LIVE'].values.astype(float)
    zero_mask = np.zeros(len(oos_df), dtype=bool)
    rule_blocked, _ = simulate_model_plus_rule(oos_df, zero_mask)

    a0_daily = pd.Series(dol).groupby(oos_df['eff_session_date'].astype(str).values).sum().reindex(all_sessions, fill_value=0.0)
    a0_stats = ib._equity_stats(a0_daily)
    a0_net = a0_stats['net_dollars']
    a0_dd = a0_stats['max_drawdown']

    rule_dol = np.where(rule_blocked, 0.0, dol)
    rule_net = float(rule_dol.sum())

    h1_m = oos_df['eff_session_date'].astype(str).values <= H1_END
    h2_m = oos_df['eff_session_date'].astype(str).values >= H2_START
    no_vf_m = oos_df['unit_dir'].astype(str).values != 'LEVEL|VALUE_FADE|LONG|RTH'
    no_poc_m = oos_df['switching_family'].astype(str).values != 'POC_ROTATION_JOIN'

    main_rows = []
    stacked_rows = []

    def _eval_one(name, skip_m, is_ml=True):
        arm_dol = np.where(skip_m, 0.0, dol)
        arm_daily = pd.Series(arm_dol).groupby(oos_df['eff_session_date'].astype(str).values).sum().reindex(all_sessions, fill_value=0.0)
        st = ib._equity_stats(arm_daily)
        net = st['net_dollars']
        dd = st['max_drawdown']
        dd_red = round((a0_dd - dd) / a0_dd * 100.0, 1) if a0_dd > 0 else 0.0
        delta_a0 = round(net - a0_net, 2)
        delta_rule = round(net - rule_net, 2)
        h1_d = round(float(arm_dol[h1_m].sum() - dol[h1_m].sum()), 2)
        h2_d = round(float(arm_dol[h2_m].sum() - dol[h2_m].sum()), 2)
        d_novf = round(float(arm_dol[no_vf_m].sum() - dol[no_vf_m].sum()), 2)
        d_nopoc = round(float(arm_dol[no_poc_m].sum() - dol[no_poc_m].sum()), 2)
        ci = cluster_collapsed_day_bootstrap_ci(oos_df, arm_dol, dol)
        p_day = ib._random_skip_placebo(oos_df, skip_m, all_sessions, a0_dd, n_draws=N_PLACEBO_DRAWS)['net_pct_rank'] if skip_m.any() else 50.0
        p_ud = unit_day_placebo_pct(oos_df, skip_m) if skip_m.any() else 50.0

        h1_days = int(oos_df.loc[h1_m, 'eff_session_date'].nunique())
        h2_days = int(oos_df.loc[h2_m, 'eff_session_date'].nunique())
        h1_sk = int(skip_m[h1_m].sum())
        h2_sk = int(skip_m[h2_m].sum())
        tot_sk = int(skip_m.sum())

        _, plus_m = simulate_model_plus_rule(oos_df, skip_m)
        plus_dol = np.where(plus_m, 0.0, dol)
        plus_net = float(plus_dol.sum())
        inc_d = round(plus_net - rule_net, 2)
        inc_h1 = round(float(plus_dol[h1_m].sum() - rule_dol[h1_m].sum()), 2)
        inc_h2 = round(float(plus_dol[h2_m].sum() - rule_dol[h2_m].sum()), 2)
        inc_pct = incremental_delta_placebo_pct(oos_df, rule_blocked, plus_m) if is_ml else 50.0

        if not is_ml:
            bucket = 'BASELINE'
        elif h1_days < 20 or h2_days < 20 or h1_sk < 20 or h2_sk < 20 or len(oos_df) < 60:
            bucket = "CAN'T TELL YET"
        else:
            c1 = ((net > a0_net) or (a0_net > 0 and net >= 0.80 * a0_net and dd_red >= 25.0)) and (ci['daily_ci95'][0] > 0 or ci['p_one_sided'] < 0.05)
            c2 = (net > rule_net) or (plus_net > rule_net and inc_pct >= 90.0)
            c3 = (p_day >= 90.0) and (p_ud >= 90.0)
            c4 = (h1_d > 0) and (h2_d > 0)
            c5 = d_novf > 0
            bucket = 'WORKS' if (c1 and c2 and c3 and c4 and c5) else "DOESN'T WORK (ENOUGH DATA)"

        main_rows.append({
            'arm': name,
            'oos_fires': int(len(oos_df)),
            'skipped_n': tot_sk,
            'skipped_pct': round(tot_sk / max(len(oos_df), 1) * 100.0, 1),
            'net_dollars': round(net, 2),
            'delta_vs_a0': delta_a0,
            'ci95_daily': ci['daily_ci95'],
            'ci95_event': ci['event_ci95'],
            'p_one_sided': ci['p_one_sided'],
            'delta_vs_rule': delta_rule,
            'h1_delta': h1_d,
            'h2_delta': h2_d,
            'max_dd': dd,
            'dd_red_pct': dd_red,
            'day_placebo_pct': p_day,
            'unit_day_placebo_pct': p_ud,
            'delta_excl_vf_long_rth': d_novf,
            'delta_excl_poc_rot': d_nopoc,
            'bucket': bucket,
        })
        if is_ml:
            stacked_rows.append({
                'arm': f'{name}+RULE',
                'extra_skipped_n': int((plus_m & (~rule_blocked)).sum()),
                'net_dollars': round(plus_net, 2),
                'inc_delta_vs_rule': inc_d,
                'h1_inc_delta': inc_h1,
                'h2_inc_delta': inc_h2,
                'inc_placebo_pct': inc_pct,
                'bucket': bucket,
            })

    _eval_one('ALWAYS_ON', zero_mask, is_ml=False)
    _eval_one('OFF_FOR_DAY', rule_blocked, is_ml=False)
    for arm_name, col in arm_cols:
        _eval_one(arm_name, oos_df[col].values.astype(bool), is_ml=True)
    return main_rows, stacked_rows


def summarize_per_unit_and_calibration(oos_df, arm_col='skip_P2_GBM', p_col='p_gbm'):
    """Per-powered-unit_dir table and calibration decile table."""
    unit_rows = []
    for udir, g in oos_df.groupby('unit_dir', sort=True):
        h1 = g[g['eff_session_date'].astype(str) <= H1_END]
        h2 = g[g['eff_session_date'].astype(str) >= H2_START]
        if len(h1) < 20 or len(h2) < 20:
            continue
        sk = g[arm_col].values.astype(bool)
        dol = g['dollars_LIVE'].values.astype(float)
        arm_d = np.where(sk, 0.0, dol)
        unit_rows.append({
            'unit_dir': udir,
            'n_fires': int(len(g)),
            'h1_n': int(len(h1)),
            'h2_n': int(len(h2)),
            'skipped_n': int(sk.sum()),
            'a0_net': round(float(dol.sum()), 2),
            'arm_net': round(float(arm_d.sum()), 2),
            'delta_vs_a0': round(float(arm_d.sum() - dol.sum()), 2),
            'h1_delta': round(float(arm_d[g['eff_session_date'].astype(str).values <= H1_END].sum() - h1['dollars_LIVE'].sum()), 2),
            'h2_delta': round(float(arm_d[g['eff_session_date'].astype(str).values >= H2_START].sum() - h2['dollars_LIVE'].sum()), 2),
        })

    cal_rows = []
    tmp = pd.DataFrame({
        'p': oos_df[p_col].values.astype(float),
        'y': oos_df['y_skip'].values.astype(int),
        'dol': oos_df['dollars_LIVE'].values.astype(float),
    })
    tmp['decile'] = pd.qcut(tmp['p'].rank(method='first'), 10, labels=False) + 1
    for dec, g in tmp.groupby('decile', sort=True):
        cal_rows.append({
            'decile': int(dec),
            'n': int(len(g)),
            'mean_p_skip': round(float(g['p'].mean()), 4),
            'emp_loss_rate': round(float(g['y'].mean()), 4),
            'mean_dollars_LIVE': round(float(g['dol'].mean()), 2),
        })
    return unit_rows, cal_rows


def log_explore_look(tests_count=COUNTED_TESTS):
    """Log ONE EXPLORE look via scripts/msm/log_look.mjs in MAIN_ROOT (idempotent by ref)."""
    ref = 'signal_skip_ml_20261125_explore_v1'
    e = eb.load_env()
    conn = psycopg2.connect(
        host=e.get('DB_HOST', 'localhost'),
        port=int(e.get('DB_PORT', 5432)),
        dbname=e['DB_NAME'],
        user=e['DB_USER'],
        password=e['DB_PASSWORD'],
    )
    try:
        cur = conn.cursor()
        cur.execute("SELECT id FROM research_looks WHERE ref = %s ORDER BY id DESC LIMIT 1", (ref,))
        row = cur.fetchone()
        if row:
            return {'id': int(row[0]), 'reused': True}
    finally:
        conn.close()

    payload = {
        'family': 'signal_skip_ml_20261125',
        'dataWindow': f'{WINDOW_START}..{WINDOW_END}',
        'kind': 'EXPLORE',
        'tests': int(tests_count),
        'label': 'J88 Phase 2a per-signal skip model explore (WITHIN_UNIT_Q q=0.85, E_DOLLARS, P2_GBM_DOLLARS, ratio features)',
        'script': 'scripts/fire_sim/signal_skip_ml.py',
        'prereg': 'docs/SIGNAL_SKIP_ML_PREREG_20261125.md',
        'ref': ref,
    }
    log_js = os.path.join(MAIN_ROOT, 'scripts', 'msm', 'log_look.mjs')
    r = subprocess.run(['node', log_js, json.dumps(payload)], capture_output=True, text=True, cwd=MAIN_ROOT)
    if r.returncode != 0:
        raise RuntimeError(f'log_look.mjs failed: {r.stderr or r.stdout}')
    return json.loads(r.stdout.strip().splitlines()[-1])


def run_explore():
    """Execute full preregistered explore run (logs ONE look first, then runs)."""
    look_res = log_explore_look(COUNTED_TESTS)
    fires = prepare_clean_fires(window_end=WINDOW_END)
    sources = load_all_sources(bar_start=BACKFILL_MIN, bar_end='2026-12-01', load_depth=True)
    feat_df = build_fire_feature_table(fires, sources)
    oos, art = run_walk_forward(feat_df, warmup_sessions=WARMUP_SESSIONS)

    arm_cols = [
        ('P2_LOGISTIC', 'skip_P2_LOGISTIC'),
        ('P2_GBM', 'skip_P2_GBM'),
        ('P2_LOGISTIC_EDOL', 'skip_P2_LOGISTIC_EDOL'),
        ('P2_GBM_EDOL', 'skip_P2_GBM_EDOL'),
        ('P2_GBM_DOLLARS', 'skip_P2_GBM_DOLLARS'),
        ('P2_GBM_NO_FAM_FEATS', 'skip_P2_GBM_NO_FAM_FEATS'),
        ('P2_GBM_NO_RATIO', 'skip_P2_GBM_NO_RATIO'),
        ('P2_LOGISTIC_NO_RATIO', 'skip_P2_LOGISTIC_NO_RATIO'),
        ('P2_GBM_INTRADAY_ONLY', 'skip_P2_GBM_INTRADAY_ONLY'),
        ('P2_LOGISTIC_Q90_SENS', 'skip_P2_LOGISTIC_Q90'),
        ('P2_GBM_Q90_SENS', 'skip_P2_GBM_Q90'),
    ]
    assert (oos.index.values == np.arange(len(oos))).all(), 'oos index must be 0..n-1 (positional masks)'
    _sv = [c for c in oos.columns if c.startswith('skip_') or c.startswith('p_')] + ['id', 'eff_session_date', 'unit_dir', 'fired_ts', 'exit_abs', 'sig_class_mix', 'dollars_LIVE']
    os.makedirs(os.path.join(ROOT, 'scratch', 'fire_sim'), exist_ok=True)
    oos[[c for c in dict.fromkeys(_sv) if c in oos.columns]].to_parquet(os.path.join(ROOT, 'scratch', 'fire_sim', 'signal_skip_oos_rows.parquet'))  # Claude audit: keep rows for independent recompute
    main_rows, stacked_rows = evaluate_all_arms(oos, arm_cols)
    unit_rows, cal_rows = summarize_per_unit_and_calibration(oos, 'skip_P2_GBM', 'p_gbm')

    # Top logistic coefs & GBM permutation importance on final OOS week
    full_cols = art['full_cols']
    coefs = art['m_log'].named_steps['clf'].coef_[0]
    top_log = sorted(
        [{'feature': f, 'coef': round(float(c), 4)} for f, c in zip(full_cols, coefs)],
        key=lambda x: abs(x['coef']), reverse=True,
    )[:15]
    perm = permutation_importance(art['m_gbm'], art['X_te_full'], art['y_te'], n_repeats=10, random_state=42)
    top_gbm = sorted(
        [{'feature': f, 'importance': round(float(imp), 5)} for f, imp in zip(full_cols, perm.importances_mean)],
        key=lambda x: x['importance'], reverse=True,
    )[:15]

    out = {
        'look': look_res,
        'window': f'{WINDOW_START}..{WINDOW_END}',
        'oos_window': f"{oos['eff_session_date'].min()}..{oos['eff_session_date'].max()}",
        'oos_sessions': int(oos['eff_session_date'].nunique()),
        'oos_fires': int(len(oos)),
        'has_depth_pct': round(float(oos['has_depth'].mean() * 100.0), 1),
        'ticks_fallback_pct': round(float(oos['ticks_fallback_used'].mean() * 100.0), 2),
        'main_table': main_rows,
        'stacked_table': stacked_rows,
        'per_unit_table': unit_rows,
        'calibration_deciles_gbm': cal_rows,
        'top_logistic_coefs': top_log,
        'top_gbm_permutation_importance': top_gbm,
    }
    rep_dir = os.path.join(ROOT, 'reports')
    os.makedirs(rep_dir, exist_ok=True)
    rep_path = os.path.join(rep_dir, f'signal_skip_ml_explore_{dt.date.today().isoformat()}.json')
    with open(rep_path, 'w') as fh:
        json.dump(out, fh, indent=2)
    print(f'EXPLORE DONE look_id={look_res.get("id")} report={rep_path}')
    for r in main_rows:
        print(f"  {r['arm']:22s} | skip={r['skipped_n']:4d} ({r['skipped_pct']:4.1f}%) | net=${r['net_dollars']:8.2f} | dA0=${r['delta_vs_a0']:+8.2f} | H1=${r['h1_delta']:+7.2f} H2=${r['h2_delta']:+7.2f} | pDay={r['day_placebo_pct']:5.1f} pUD={r['unit_day_placebo_pct']:5.1f} | {r['bucket']}")


def run_shadow_latest():
    """Write shadow-only per-fire tags for the last completed session to MAIN_ROOT/scratch/onoff_journal/signal_skip_tags.jsonl."""
    today = dt.date.today().isoformat()
    fires = prepare_clean_fires(window_end=today)
    if len(fires) == 0:
        print('signal_skip_tags: no fires')
        return
    last_sd = str(fires['eff_session_date'].astype(str).max())
    sources = load_all_sources(bar_start=BACKFILL_MIN, bar_end=str((pd.Timestamp(last_sd) + pd.Timedelta(days=2)).date()), load_depth=True)
    feat_df = build_fire_feature_table(fires, sources)
    fsets = get_feature_sets(feat_df)

    train_cutoff = SD.decision_time_for_session(last_sd, 'GLX')
    tr = feat_df[(feat_df['eff_session_date'].astype(str) < last_sd) & (feat_df['exit_abs'] < train_cutoff)].reset_index(drop=True)
    te = feat_df[feat_df['eff_session_date'].astype(str) == last_sd].copy().reset_index(drop=True)
    if len(tr) < 50 or len(te) == 0:
        print(f'signal_skip_tags: insufficient data for {last_sd}')
        return

    X_tr = tr[fsets['FULL']].values
    y_tr = tr['y_skip'].values
    X_te = te[fsets['FULL']].values

    day_cv = list(DayBlockedTimeSeriesSplit(n_splits=3).split(X_tr, y_tr, tr['eff_session_date'].astype(str).values))
    m_log = make_p2_logistic(cv=day_cv)
    m_log.fit(X_tr, y_tr)
    p_tr_log = m_log.predict_proba(X_tr)[:, 1]
    p_te_log = m_log.predict_proba(X_te)[:, 1]
    thr_log = within_unit_quantile_thresholds(tr, p_tr_log, te, q=PRIMARY_Q)

    m_gbm = make_p2_gbm()
    m_gbm.fit(X_tr, y_tr)
    p_tr_gbm = m_gbm.predict_proba(X_tr)[:, 1]
    p_te_gbm = m_gbm.predict_proba(X_te)[:, 1]
    thr_gbm = within_unit_quantile_thresholds(tr, p_tr_gbm, te, q=PRIMARY_Q)

    # Load rule lookup from inday_rule_tags.jsonl if present
    out_dir = os.path.join(MAIN_ROOT, 'scratch', 'onoff_journal')
    os.makedirs(out_dir, exist_ok=True)
    inday_path = os.path.join(out_dir, 'inday_rule_tags.jsonl')
    rule_map = {}
    if os.path.exists(inday_path):
        with open(inday_path) as f:
            for line in f:
                if line.strip():
                    rec = json.loads(line)
                    rule_map[int(rec['id'])] = bool(rec.get('rule_would_turn_off', False))

    tag_path = os.path.join(out_dir, 'signal_skip_tags.jsonl')
    have_ids = OSJ.load_keys(tag_path, lambda r: int(r['id']))

    # Deterministic day-matched & within-unit random skip flags matching GBM skip counts
    sk_gbm = p_te_gbm >= thr_gbm
    rng = np.random.default_rng(int(last_sd.replace('-', '')))
    rand_day = np.zeros(len(te), dtype=bool)
    k_day = int(sk_gbm.sum())
    if k_day > 0:
        rand_day[rng.choice(len(te), size=min(k_day, len(te)), replace=False)] = True
    rand_ud = np.zeros(len(te), dtype=bool)
    for _, grp in te.groupby('unit_dir', sort=False):
        idxs = grp.index.values
        ku = int(sk_gbm[idxs].sum())
        if ku > 0:
            rand_ud[rng.choice(idxs, size=min(ku, len(idxs)), replace=False)] = True

    n_written = 0
    now_iso = dt.datetime.now().isoformat(timespec='seconds')
    with open(tag_path, 'a') as fh:
        for i, r in enumerate(te.itertuples()):
            fid = int(r.id)
            if fid in have_ids:
                continue
            r_off = rule_map.get(fid, False)
            w_gbm = bool(sk_gbm[i])
            w_log = bool(p_te_log[i] >= thr_log[i])
            rec = {
                'id': fid,
                'session_date': last_sd,
                'fired_at': pd.Timestamp(r.fired_ts).isoformat(),
                'unit_dir': str(r.unit_dir),
                'p_skip_gbm': round(float(p_te_gbm[i]), 4),
                'p_skip_log': round(float(p_te_log[i]), 4),
                'q_thr_gbm': round(float(thr_gbm[i]), 4),
                'q_thr_log': round(float(thr_log[i]), 4),
                'would_skip_gbm': w_gbm,
                'would_skip_log': w_log,
                'rule_would_turn_off': r_off,
                'model_plus_rule_would_skip': bool(w_gbm or r_off),
                'random_skip': bool(rand_day[i]),
                'within_unit_random_skip': bool(rand_ud[i]),
                'bar_lag_min': None if not np.isfinite(r.bar_lag_min) else round(float(r.bar_lag_min), 2),
                'has_depth': int(r.has_depth),
                'decided_at': now_iso,
                'source': 'signal_skip_ml --shadow-latest (shadow; no orders; no P&L)',
            }
            fh.write(json.dumps(rec) + '\n')
            n_written += 1
    print(f'signal_skip_tags: wrote {n_written} rows for {last_sd} (total_fires={len(te)}, gbm_skip={k_day})')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run-explore', action='store_true', help='Log ONE EXPLORE look and run walk-forward explore')
    ap.add_argument('--shadow-latest', action='store_true', help='Write shadow tags for last completed session (no P&L)')
    args = ap.parse_args()
    if args.run_explore:
        run_explore()
    elif args.shadow_latest:
        run_shadow_latest()
    else:
        ap.print_help()


if __name__ == '__main__':
    main()
