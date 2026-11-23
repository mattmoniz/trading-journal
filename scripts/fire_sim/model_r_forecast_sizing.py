"""Model R Forward-Volatility Sizing Variants (H1_MAX, IV_RIDGE_MAX & GARCH_MAX) vs EWMA Baseline.

Spec: docs/MODEL_R_FORECAST_SIZING_PREREG_20261123.md (frozen J40 prereg, J41 build, Amendment A1 J42).
Shadow-only: NEVER modifies live orderSweep.js (K_cap = 1 MNQ stays unchanged) or
scripts/fire_sim/model_r_shadow.py.

Reuses existing helpers (hr-022):
  - scripts/fire_sim/model_r_shadow.py: EVAL_RULES, C_MAX_DEFAULT, KELLY_FRAC_DEFAULT,
    MIN_VAR_SAMPLES_DEFAULT, VAR_VETO_REASONS, build_ewma_sigma_lut, lookup_sigma_at_fire,
    compute_kill_buffer_per_contract, fit_var_hold, lookup_ev_and_trade_sd, size_fire,
    OpenLeg, EvaluationAccount, _simulate_fire_with_mtm, _fire_family, _ts_to_session_sec,
    _load_ewma_span, _merge_fire_geometry
  - scripts/fire_sim/leaderboard.py: load_clean_sim_data, leaderboard_as_of, per_trade_sd
  - scripts/fire_sim/forward_variants.py: load_head1_forecasts, _load_exclusions
  - scripts/msm/features.py, scripts/msm/features2.py, scripts/msm/learning_policy.py
  - scripts/msm/store.py: atomic_write, trading_days, session_open_utc_us, load_session
  - scripts/lib/iv_features.py

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/model_r_forecast_sizing.py --mode explore --from 2026-07-09 --to 2026-11-20
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/model_r_forecast_sizing.py --mode forward --forward-start 2026-11-24
"""
import argparse
import bisect
import datetime
import json
import math
import os
import pickle
import subprocess
import sys
import numpy as np
import pandas as pd
import psycopg2
from scipy import stats

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
DATA_ROOT = (
    ROOT
    if os.path.exists(os.path.join(ROOT, 'scratch', 'msm', 'minutes'))
    else os.path.abspath(os.path.join(ROOT, '..', 'trading-journal'))
)

MSM_DIR = os.path.join(ROOT, 'scripts', 'msm')
LIB_DIR = os.path.join(ROOT, 'scripts', 'lib')
for _p in (HERE, MSM_DIR, LIB_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# Load .env from DATA_ROOT if DB env vars are not already set
_ENV_PATH = os.path.join(DATA_ROOT, '.env')
if os.path.exists(_ENV_PATH):
    with open(_ENV_PATH, 'r', encoding='utf-8') as _ef:
        for _line in _ef:
            _line = _line.strip()
            if _line and not _line.startswith('#') and '=' in _line:
                _k, _v = _line.split('=', 1)
                os.environ.setdefault(_k.strip(), _v.strip().strip('"').strip("'"))

import store
if not os.path.exists(store.TICKS) and os.path.exists(os.path.join(DATA_ROOT, 'scratch', 'msm', 'ticks')):
    store.TICKS = os.path.join(DATA_ROOT, 'scratch', 'msm', 'ticks')

import events as EV
import features as F1
import features2 as F2
import features_2g as F2G
import fire_sim as FS
import forward_variants as FV
import iv_features as IVF
import leaderboard as LB
import learning_policy as LP
import model_r_shadow as MRS

if not os.path.exists(os.path.join(ROOT, 'node_modules')) and os.path.exists(os.path.join(DATA_ROOT, 'node_modules')):
    LB.ROOT = DATA_ROOT

# ---------------------------------------------------------------------------
# Frozen prereg constants (docs/MODEL_R_FORECAST_SIZING_PREREG_20261123.md)
# ---------------------------------------------------------------------------
KAPPA_H1 = 1.4333
KAPPA_IV = 1.7800
# Frozen on Explore 2023-08-03..2025-05-16 (N=455 sessions, sealed never read):
# median(scale(prior close) / (median_minutes(sigma_ewma) * sqrt(1380))) = 162.872848
# (mean=167.993058, IQR=[129.144504, 198.597916], corr(log_scale, log_ewma_med)=0.5477)
KAPPA_G = 162.8728
HEAD1_START_S = 56100   # 09:35 ET
HEAD1_END_S = 75600     # 15:00 ET

SEALED_START = MRS.SEALED_START   # 2025-05-17
SEALED_END = MRS.SEALED_END       # 2026-06-14

EXPLORE_START_DEFAULT = '2026-07-09'
EXPLORE_END_DEFAULT = '2026-11-20'
EXPLORE_H1_END = '2026-10-10'
EXPLORE_H2_START = '2026-10-13'

FORWARD_START_DEFAULT = '2026-11-24'
FUTILITY_CAP_DATE = '2027-01-04'
TARGET_FORWARD_SESSIONS = 60

PREREG_FAMILY = 'model_r_forecast_sizing_20261123'
N_TESTS_HOLM = 3

ARMS = ('BASELINE_EWMA', 'H1_MAX', 'IV_RIDGE_MAX', 'GARCH_MAX')
CANDIDATE_ARMS = ('H1_MAX', 'IV_RIDGE_MAX', 'GARCH_MAX')
K_CAP_PRIMARY = 10
K_CAP_SECONDARY = 1

B_OUTER_DEFAULT = 250
M_INNER_DEFAULT = 200
HORIZON_DAYS_DEFAULT = 250
B_FULL_MC_DEFAULT = 1000
MC_SEED_DEFAULT = 20261124

FROZEN_IV_RIDGE_PATH = os.path.join(ROOT, 'scripts', 'lib', 'data', 'iv_ridge_frozen_2023_2025.pkl')
ROLL_STITCHES_PATH = os.path.join(ROOT, 'scripts', 'lib', 'data', 'nq_roll_stitches.json')

# Forbidden keys in forward counts-only JSON (never expose outcomes during blind accumulation)
FORBIDDEN_COUNT_KEYS = (
    'p_breach',
    'p_pass',
    'cum_pnl',
    'total_pnl',
    'breaches',
    'intraday_kills',
)


def assert_no_sealed(dates, label='data'):
    """Raise RuntimeError if any date falls inside the sealed window 2025-05-17..2026-06-14."""
    if dates is None:
        return
    s = pd.Series(list(dates), dtype=str).str.slice(0, 10)
    bad = s[(s >= SEALED_START) & (s <= SEALED_END)]
    if len(bad) > 0:
        raise RuntimeError(f'SEALED VIOLATION in {label}: {len(bad)} rows in {SEALED_START}..{SEALED_END}')


def _existing_look_id(family, kind):
    conn = _connect_ro()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT id FROM research_looks WHERE family = %s AND window_kind = %s ORDER BY id ASC LIMIT 1",
            (family, kind),
        )
        row = cur.fetchone()
        return int(row[0]) if row else None
    finally:
        conn.close()


def log_look_via_node(family, data_window, kind, tests, label, script_rel, prereg_rel):
    """Log a look via the canonical Node bridge scripts/msm/log_look.mjs."""
    existing = _existing_look_id(family, kind)
    if existing is not None:
        return {'id': existing, 'already_logged': True}
    payload = json.dumps({
        'family': family,
        'dataWindow': data_window,
        'kind': kind,
        'tests': int(tests),
        'label': label,
        'script': script_rel,
        'prereg': prereg_rel,
    })
    res = subprocess.run(
        ['node', 'scripts/msm/log_look.mjs', payload],
        cwd=DATA_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0:
        raise RuntimeError(f'log_look.mjs failed ({res.returncode}): {res.stderr.strip() or res.stdout.strip()}')
    txt = res.stdout.strip()
    if txt:
        return json.loads(txt)
    return {'id': _existing_look_id(family, kind)}


# ---------------------------------------------------------------------------
# Pure unit-conversion & safety-floor helpers
# ---------------------------------------------------------------------------
def compute_sigma_h1(forecast_range_pts, price, kappa_h1=KAPPA_H1):
    """Convert Head 1 60m range forecast (pts) + price to 1-min sigma units."""
    if forecast_range_pts is None or price is None:
        return None
    try:
        fc = float(forecast_range_pts)
        px = float(price)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(fc) and math.isfinite(px) and fc > 0 and px > 0):
        return None
    return float((fc / px) / (float(kappa_h1) * math.sqrt(60.0)))


def compute_sigma_iv(y_hat_ridge, kappa_iv=KAPPA_IV):
    """Convert frozen IV Ridge log(rth_range_pct) prediction to 1-min sigma units."""
    if y_hat_ridge is None:
        return None
    try:
        y = float(y_hat_ridge)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(y):
        return None
    return float((math.exp(y) / 100.0) / (float(kappa_iv) * math.sqrt(390.0)))


def compute_sigma_garch(scale, kappa_g=KAPPA_G):
    """Convert daily GARCH_VOL_SCALE notes.scale to 1-min sigma units (1380 min/session)."""
    if scale is None:
        return None
    try:
        sc = float(scale)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(sc) and sc > 0):
        return None
    return float(sc / (float(kappa_g) * math.sqrt(1380.0)))


def effective_session_date(ts):
    """Map a timestamp to its NQ session date (Globex >= 18:00 ET belongs to next session)."""
    t = pd.Timestamp(ts)
    if t.tzinfo is not None:
        t = t.tz_convert('America/New_York').tz_localize(None)
    return (t + pd.Timedelta(hours=6)).strftime('%Y-%m-%d')


def apply_safety_floor(sigma_ewma, sigma_forecast):
    """Safety-first floor: max(sigma_ewma, sigma_forecast) when forecast is valid, else sigma_ewma."""
    if sigma_ewma is None:
        return None
    try:
        se = float(sigma_ewma)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(se) and se > 0):
        return None
    if sigma_forecast is None:
        return se
    try:
        sf = float(sigma_forecast)
    except (TypeError, ValueError):
        return se
    if not (math.isfinite(sf) and sf > 0):
        return se
    return float(max(se, sf))


# ---------------------------------------------------------------------------
# ARM_1 (H1_MAX): Causal live JSONL + historical RANDOM replay
# ---------------------------------------------------------------------------
def load_head1_live_forecasts_with_price(jsonl_path, expected_date=None, max_dec_sec=None):
    """Load Head 1 causal minute forecasts {m_sec: (forecast_range_pts, price)} from live JSONL.

    Enforces cv-118: when max_dec_sec is provided, strictly ignores records with dec_sec > max_dec_sec.
    """
    if not jsonl_path or not os.path.exists(jsonl_path):
        return {}
    # Verify basic forecast availability using forward_variants.load_head1_forecasts
    _ = FV.load_head1_forecasts(jsonl_path, expected_date=expected_date)
    out = {}
    with open(jsonl_path, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if expected_date is not None and rec.get('date') is not None:
                if str(rec.get('date')) != str(expected_date):
                    continue
            dec_sec = rec.get('dec_sec')
            fc = rec.get('forecast_range_pts')
            px = rec.get('price')
            if px is None and isinstance(rec.get('inputs'), dict):
                px = rec['inputs'].get('close')
            if dec_sec is None or fc is None or px is None:
                continue
            try:
                sec_f = float(dec_sec)
                fc_f = float(fc)
                px_f = float(px)
            except (TypeError, ValueError):
                continue
            if not (math.isfinite(sec_f) and math.isfinite(fc_f) and math.isfinite(px_f)):
                continue
            if max_dec_sec is not None and sec_f > float(max_dec_sec):
                continue
            m_sec = int(math.floor(sec_f / 60.0) * 60)
            if m_sec not in out:
                out[m_sec] = (fc_f, px_f)
    return out


def lookup_h1_forecast_at_fire(m_fire, session_is_rth, session_excluded, live_map):
    """Causal Head 1 sigma lookup at m_fire = floor(t_dec / 60) * 60 (cv-118)."""
    if not session_is_rth or session_excluded:
        return None
    if m_fire < HEAD1_START_S or m_fire > HEAD1_END_S:
        return None
    entry = live_map.get(int(m_fire))
    if entry is None:
        return None
    fc, px = entry
    return compute_sigma_h1(fc, px)


def build_historical_h1_forecasts(
    fires_df,
    minutes_df,
    es_minutes_df,
    ewma_lut,
    span,
    excluded_dates,
    live_dir=None,
    workers=2,
):
    """Causally score Head 1 (RANDOM) for clean RTH fire minutes lacking live JSONL."""
    live_dir = live_dir or os.path.join(DATA_ROOT, 'scratch', 'msm', 'live')
    needed_pairs = set()
    live_by_date = {}

    for r in fires_df.itertuples():
        d = str(r.session_date)
        if str(r.session) != 'RTH' or d in excluded_dates:
            continue
        if d not in live_by_date:
            jp = os.path.join(live_dir, f'{d}.jsonl')
            live_by_date[d] = load_head1_live_forecasts_with_price(jp, expected_date=d) if os.path.exists(jp) else None
        if live_by_date[d] is not None:
            continue
        open_us = store.session_open_utc_us(d)
        t_dec = MRS._ts_to_session_sec(r.fired_at, open_us)
        m_fire = int(math.floor(t_dec / 60.0) * 60)
        if HEAD1_START_S <= m_fire <= HEAD1_END_S:
            needed_pairs.add((d, m_fire))

    if not needed_pairs:
        return {d: v for d, v in live_by_date.items() if v is not None}

    # Build synthetic events DataFrame for missing historical dates using strictly closed bars (sec + 60 <= m_fire)
    mn_by_date = {str(d): g.sort_values('sec') for d, g in minutes_df.groupby('date')}
    ev_rows = []
    for d, m_fire in sorted(needed_pairs):
        g = mn_by_date.get(d)
        if g is None or len(g) == 0:
            continue
        closed = g[g['sec'].astype(int) + 60 <= int(m_fire)]
        if len(closed) == 0:
            continue
        close_px = float(closed['c'].iloc[-1])
        entry = ewma_lut.get(d)
        if entry is None:
            continue
        c_sec = F2G.cutoff_bar_sec(float(m_fire))
        sigma = F2G.lookup_decayed_ewma(entry, c_sec, span)
        if sigma is None or not math.isfinite(sigma) or sigma <= 0:
            continue
        ev_rows.append({
            'date': d,
            'dec_sec': float(m_fire),
            'kind': 'RANDOM',
            'cusum_dir': 0,
            'sigma': float(sigma),
            'close': close_px,
        })

    if not ev_rows:
        return {d: v for d, v in live_by_date.items() if v is not None}

    ev_df = pd.DataFrame(ev_rows)
    max_hist_date = str(ev_df['date'].max())
    min_hist_date = str(ev_df['date'].min())

    # Temporarily point store.ROOT / F2.ROOT to DATA_ROOT if needed for reading scratch/msm
    old_store_root = store.ROOT
    old_f2_root = F2.ROOT
    old_lp_root = LP.ROOT
    try:
        store.ROOT = DATA_ROOT
        F2.ROOT = DATA_ROOT
        LP.ROOT = DATA_ROOT
        f1 = F1.build(ev_df, minutes_df[minutes_df['date'].astype(str) <= max_hist_date])
        f2 = F2.build_step2(
            ev=ev_df,
            workers=workers,
            era_to=max_hist_date,
            mn_df=minutes_df[minutes_df['date'].astype(str) <= max_hist_date],
            esm_df=es_minutes_df[es_minutes_df['date'].astype(str) <= max_hist_date],
        )
        merged = f1.merge(f2, on=['date', 'dec_sec'], how='inner')
        merged = merged.merge(ev_df[['date', 'dec_sec', 'close']], on=['date', 'dec_sec'], how='left')

        tag = '_live' if os.path.exists(os.path.join(DATA_ROOT, 'scratch', 'msm', 'features', 'head1_rth_live.parquet')) else '_fwd'
        policy_rows = LP.load_rows(tag=tag, to=max_hist_date, kind='RANDOM')
        cache_dir = os.path.join(DATA_ROOT, 'scratch', 'msm', 'policy', 'models')
        pol = LP.Policy(policy_rows, cache_dir=cache_dir, tag='RANDOM_')
        live_walk = pol.walk(min_hist_date, max_hist_date)
        preds = pol.predict(live_walk, merged)
    finally:
        store.ROOT = old_store_root
        F2.ROOT = old_f2_root
        LP.ROOT = old_lp_root

    hist_map = {d: v for d, v in live_by_date.items() if v is not None}
    for idx, row in merged.iterrows():
        y_pred = preds[idx]
        px = float(row['close'])
        if np.isfinite(y_pred) and np.isfinite(px) and px > 0:
            fc = math.exp(float(y_pred)) * px
            d = str(row['date'])
            m_sec = int(row['dec_sec'])
            hist_map.setdefault(d, {})[m_sec] = (fc, px)
    return hist_map


# ---------------------------------------------------------------------------
# ARM_2 (IV_RIDGE_MAX): Frozen 2023-2025 Pre-Open IV + Globex Ridge
# ---------------------------------------------------------------------------
def _connect_ro():
    conn = psycopg2.connect(
        host=os.environ.get('DB_HOST', 'localhost'),
        port=int(os.environ.get('DB_PORT', 5432)),
        dbname=os.environ.get('DB_NAME'),
        user=os.environ.get('DB_USER'),
        password=os.environ.get('DB_PASSWORD'),
    )
    conn.set_session(readonly=True)
    return conn


def compute_iv_ridge_features_from_frames(nq, es, es_cal, iv, nq_roll_sessions, target_dates=None):
    """Pure causal feature builder for the frozen 16-feature IV Ridge model.

    Strictly enforces:
      - assert_no_sealed on all input frames
      - iv_daily_history trade_date < session_date
      - Globex bars strictly < 09:30:00 ET on session_date
      - Prior RTH baselines via .shift(1) / [:i] strictly < session_date
    """
    if len(nq) > 0:
        assert_no_sealed(pd.to_datetime(nq['ts']).dt.strftime('%Y-%m-%d'), 'nq_iv_ridge')
    if len(es) > 0:
        assert_no_sealed(pd.to_datetime(es['ts']).dt.strftime('%Y-%m-%d'), 'es_iv_ridge')
    if len(es_cal) > 0:
        assert_no_sealed(es_cal['sd'], 'es_cal_iv_ridge')
    if len(iv) > 0:
        assert_no_sealed(iv['trade_date'], 'iv_history_iv_ridge')

    es_cal_s = es_cal.sort_values('sd').copy()
    es_cal_s['prev_c'] = es_cal_s['contract'].shift(1)
    es_roll = set(es_cal_s.loc[(es_cal_s['prev_c'].notna()) & (es_cal_s['contract'] != es_cal_s['prev_c']), 'sd'])
    roll_sessions = set(nq_roll_sessions) | es_roll

    nq_c = nq.copy()
    es_c = es.copy()
    for df in (nq_c, es_c):
        df['ts'] = pd.to_datetime(df['ts'])
        df['sd'] = (df['ts'] + pd.Timedelta(hours=6)).dt.strftime('%Y-%m-%d')
        df['mod'] = df['ts'].dt.hour * 60 + df['ts'].dt.minute

    rth_nq = nq_c[(nq_c['mod'] >= 570) & (nq_c['mod'] < 960)].copy()
    rth_es = es_c[(es_c['mod'] >= 570) & (es_c['mod'] < 960)].copy()
    glx_nq = nq_c[(nq_c['mod'] >= 1080) | (nq_c['mod'] < 570)].copy()
    glx_es = es_c[(es_c['mod'] >= 1080) | (es_c['mod'] < 570)].copy()

    nq_day = rth_nq.groupby('sd').agg(
        nq_bars=('close', 'count'), nq_open=('open', 'first'), nq_high=('high', 'max'),
        nq_low=('low', 'min'), nq_close=('close', 'last'), nq_vol=('vol', 'sum'),
    )
    es_day = rth_es.groupby('sd').agg(
        es_bars=('close', 'count'), es_open=('open', 'first'), es_high=('high', 'max'),
        es_low=('low', 'min'), es_close=('close', 'last'), es_vol=('vol', 'sum'),
    )
    glx_nq_s = glx_nq.groupby('sd').agg(
        glx_nq_open=('open', 'first'), glx_nq_high=('high', 'max'), glx_nq_low=('low', 'min'),
        glx_nq_close=('close', 'last'), glx_nq_vol=('vol', 'sum'),
    )
    glx_es_s = glx_es.groupby('sd').agg(
        glx_es_open=('open', 'first'), glx_es_high=('high', 'max'), glx_es_low=('low', 'min'),
        glx_es_close=('close', 'last'),
    )
    glx_nq['ret1m'] = glx_nq.groupby('sd')['close'].pct_change()
    glx_ewma = glx_nq.groupby('sd')['ret1m'].apply(
        lambda s: float(np.sqrt(s.dropna().pow(2).ewm(halflife=30).mean().iloc[-1]) * 10000.0) if s.dropna().shape[0] > 30 else np.nan
    ).rename('glx_end_ewma_bp')

    all_sds = sorted(set(nq_day.index) | set(glx_nq_s.index))
    daily = pd.DataFrame(index=pd.Index(all_sds, name='sd'))
    daily = daily.join(nq_day, how='left').join(es_day, how='left').join(glx_nq_s, how='left').join(glx_es_s, how='left').join(glx_ewma, how='left')
    daily['is_roll_session'] = daily.index.isin(roll_sessions)

    # Prior RTH baselines (only completed RTH sessions >= 380 bars contribute to trailing ADR/realised)
    full_rth = (daily['nq_bars'].fillna(0) >= 380) & (daily['es_bars'].fillna(0) >= 380)
    rth_range_pct = ((daily['nq_high'] - daily['nq_low']) / daily['nq_open'] * 100.0).where(full_rth)
    es_range_pct = ((daily['es_high'] - daily['es_low']) / daily['es_open'] * 100.0).where(full_rth)
    cc_ret = np.log(daily['nq_close'] / daily['nq_close'].shift(1)).where(full_rth & ~daily['is_roll_session'])

    # Note: realised_20 on day d uses cc_ret up to d, but iv_rows only aligns realised_map for trade_date < sd!
    realised_20 = cc_ret.rolling(20, min_periods=15).std() * math.sqrt(252.0) * 100.0
    daily['adr20_pct'] = rth_range_pct.rolling(20, min_periods=15).mean().shift(1)
    daily['es_adr20_pct'] = es_range_pct.rolling(20, min_periods=15).mean().shift(1)
    daily['prev_rth_range_ratio'] = (rth_range_pct / daily['adr20_pct']).shift(1)

    daily['glx_nq_range_pct'] = (daily['glx_nq_high'] - daily['glx_nq_low']) / daily['glx_nq_open'] * 100.0
    daily['glx_es_range_pct'] = (daily['glx_es_high'] - daily['glx_es_low']) / daily['glx_es_open'] * 100.0
    daily['glx_nq_ret_pct'] = (daily['glx_nq_close'] - daily['glx_nq_open']) / daily['glx_nq_open'] * 100.0
    daily['glx_es_ret_pct'] = (daily['glx_es_close'] - daily['glx_es_open']) / daily['glx_es_open'] * 100.0
    for c in ('glx_nq_range_pct', 'glx_es_range_pct', 'glx_nq_ret_pct', 'glx_es_ret_pct', 'glx_end_ewma_bp'):
        daily.loc[daily['is_roll_session'], c] = np.nan

    daily['glx_nq_range_ratio'] = daily['glx_nq_range_pct'] / daily['adr20_pct']
    daily['glx_es_range_ratio'] = daily['glx_es_range_pct'] / daily['es_adr20_pct']
    daily['glx_nq_es_ret_diff'] = daily['glx_nq_ret_pct'] - daily['glx_es_ret_pct']
    daily['glx_nq_es_div_z'] = daily['glx_nq_es_ret_diff'] / daily['glx_nq_es_ret_diff'].rolling(60, min_periods=15).std().shift(1)
    daily['glx_nq_close_pos'] = (daily['glx_nq_close'] - daily['glx_nq_low']) / (daily['glx_nq_high'] - daily['glx_nq_low']).replace(0, np.nan)
    daily['glx_vol_ratio'] = daily['glx_nq_vol'] / daily['glx_nq_vol'].rolling(20, min_periods=15).mean().shift(1)

    iv_c = iv.copy()
    iv_c['trade_date'] = IVF._normalize_trade_dates(iv_c['trade_date'])
    iv_piv = iv_c.pivot_table(index='trade_date', columns='symbol', values='close', aggfunc='last').sort_index().ffill()
    realised_map = realised_20.dropna().to_dict()

    eval_sds = sorted(set(target_dates) & set(daily.index)) if target_dates is not None else list(daily.index)
    iv_rows = []
    for sd in eval_sds:
        row_d = {'sd': sd}
        prior = iv_piv[iv_piv.index < sd]
        if not prior.empty:
            last = prior.iloc[-1]
            vxn = float(last['VXN']) if 'VXN' in last and pd.notna(last['VXN']) else np.nan
            vix = float(last['VIX']) if 'VIX' in last and pd.notna(last['VIX']) else np.nan
            vix9d = float(last['VIX9D']) if 'VIX9D' in last and pd.notna(last['VIX9D']) else np.nan

            iv_raw_sub = iv_c[iv_c['trade_date'] < sd]
            piv_raw = iv_raw_sub.pivot_table(index='trade_date', columns='symbol', values='close', aggfunc='last').sort_index()
            ratio_s = (
                (piv_raw['VIX1D'] / piv_raw['VIX']).replace([np.inf, -np.inf], np.nan).dropna()
                if ('VIX1D' in piv_raw.columns and 'VIX' in piv_raw.columns)
                else pd.Series(dtype=float)
            )
            vvix_s = piv_raw['VVIX'].dropna() if 'VVIX' in piv_raw.columns else pd.Series(dtype=float)
            vxn_s = piv_raw['VXN'].dropna() if 'VXN' in piv_raw.columns else pd.Series(dtype=float)

            sig_s = pd.Series(realised_map, dtype=float)
            if len(sig_s) > 0:
                sig_s = sig_s[sig_s.index < sd]
            aligned = pd.concat([vxn_s.rename('v'), sig_s.rename('s')], axis=1, join='inner').dropna().sort_index()
            vrp_z = np.nan
            if len(aligned) >= 20:
                vrp_w = (aligned['v'] - aligned['s']).iloc[-60:]
                sd_v = float(vrp_w.std(ddof=1))
                if sd_v > 0:
                    vrp_z = float((vrp_w.iloc[-1] - vrp_w.mean()) / sd_v)

            term_pct60 = float((ratio_s.iloc[-60:] <= ratio_s.iloc[-1]).mean()) if len(ratio_s) >= 20 else np.nan
            vvix_pct60 = float((vvix_s.iloc[-60:] <= vvix_s.iloc[-1]).mean()) if len(vvix_s) >= 20 else np.nan
            row_d.update({
                'iv_exp_move_pct': vxn / math.sqrt(252.0) if np.isfinite(vxn) else np.nan,
                'iv_term_ratio': float(ratio_s.iloc[-1]) if len(ratio_s) else np.nan,
                'iv_term_ratio_pct_roll60': term_pct60,
                'vxn_vix_spread': vxn - vix if (np.isfinite(vxn) and np.isfinite(vix)) else np.nan,
                'iv_slope_9d_30d': vix9d / vix if (np.isfinite(vix9d) and np.isfinite(vix) and vix > 0) else np.nan,
                'vvix_pct_roll60': vvix_pct60,
                'vrp_z': vrp_z,
                'glx_vs_iv_exp': daily.loc[sd, 'glx_nq_range_pct'] / (vxn / math.sqrt(252.0)) if (np.isfinite(vxn) and vxn > 0) else np.nan,
            })
        iv_rows.append(row_d)

    if not iv_rows:
        return pd.DataFrame()
    iv_df = pd.DataFrame(iv_rows).set_index('sd')
    return daily.loc[iv_df.index].join(iv_df)


def compute_iv_ridge_sigma_by_date(start_date, end_date, warmup_start='2026-06-15', model_path=FROZEN_IV_RIDGE_PATH):
    """Load frozen 2023-2025 Ridge model and compute causal pre-open sigma_IV_RIDGE per session_date."""
    assert_no_sealed([warmup_start, start_date, end_date], 'iv_ridge_range')
    if not os.path.exists(model_path):
        raise FileNotFoundError(f'Missing frozen IV Ridge artifact: {model_path}')
    with open(model_path, 'rb') as f:
        art = pickle.load(f)
    feat_cols = art['feat_cols']
    scaler = art['scaler']
    ridge = art['ridge']

    nq_roll_sessions = set()
    if os.path.exists(ROLL_STITCHES_PATH):
        with open(ROLL_STITCHES_PATH, 'r', encoding='utf-8') as f:
            stitches = json.load(f)
        for st in stitches.get('stitches', []):
            sd = (pd.Timestamp(st['ts']) + pd.Timedelta(hours=6)).strftime('%Y-%m-%d')
            nq_roll_sessions.add(sd)

    conn = _connect_ro()
    try:
        nq = pd.read_sql(
            """
            SELECT ts, open::float, high::float, low::float, close::float, COALESCE(volume, 0)::float AS vol
            FROM price_bars_primary
            WHERE symbol = 'NQ' AND ts >= %s::date AND ts < (%s::date + INTERVAL '1 day')
            ORDER BY ts ASC
            """,
            conn,
            params=(warmup_start, end_date),
        )
        es = pd.read_sql(
            """
            SELECT trade_date::text AS es_sd, contract, ts,
                   open::float, high::float, low::float, close::float, COALESCE(volume, 0)::float AS vol
            FROM price_bars_es_front
            WHERE ts >= %s::date AND ts < (%s::date + INTERVAL '1 day')
            ORDER BY ts ASC
            """,
            conn,
            params=(warmup_start, end_date),
        )
        es_cal = pd.read_sql(
            """
            SELECT trade_date::text AS sd, contract
            FROM es_front_calendar
            WHERE trade_date >= %s::date AND trade_date <= %s::date
            ORDER BY trade_date ASC
            """,
            conn,
            params=(warmup_start, end_date),
        )
        iv = pd.read_sql(
            """
            SELECT symbol, trade_date::text AS trade_date, close::float
            FROM iv_daily_history
            WHERE trade_date >= %s::date AND trade_date < %s::date
            ORDER BY trade_date ASC
            """,
            conn,
            params=(warmup_start, end_date),
        )
    finally:
        conn.close()

    feats = compute_iv_ridge_features_from_frames(nq, es, es_cal, iv, nq_roll_sessions)
    if feats.empty:
        return {}
    feats = feats[(feats.index >= str(start_date)) & (feats.index <= str(end_date))]

    out = {}
    for sd, row in feats.iterrows():
        if bool(row.get('is_roll_session', False)):
            out[str(sd)] = None
            continue
        vals = row[feat_cols].to_numpy(dtype=float)
        if not np.all(np.isfinite(vals)):
            out[str(sd)] = None
            continue
        y_hat = float(ridge.predict(scaler.transform(vals.reshape(1, -1)))[0])
        out[str(sd)] = compute_sigma_iv(y_hat)
    return out


# ---------------------------------------------------------------------------
# ARM_3 (GARCH_MAX): Causal daily GARCH_VOL_SCALE from performance_audit
# ---------------------------------------------------------------------------
def compute_kappa_g_from_inputs(garch_by_date, ewma_lut, start_date='2023-08-03', end_date='2025-05-16'):
    """Compute kappa_G strictly on Explore sessions (<= 2025-05-16; sealed never read)."""
    if str(end_date) >= SEALED_START:
        raise RuntimeError(f'SEALED VIOLATION: compute_kappa_g end_date {end_date} >= {SEALED_START}')
    assert_no_sealed([start_date, end_date], 'kappa_g_range')

    # Strictly filter inputs to <= end_date so no post-2025-05-16 data can ever affect kappa_G
    garch_dates = sorted(d for d in garch_by_date.keys() if str(d) <= str(end_date))
    assert_no_sealed(garch_dates, 'kappa_g_garch_dates')
    sessions = sorted(d for d in ewma_lut.keys() if str(start_date) <= str(d) <= str(end_date))
    assert_no_sealed(sessions, 'kappa_g_sessions')

    ratios = []
    for d in sessions:
        idx = bisect.bisect_left(garch_dates, d) - 1
        if idx < 0:
            continue
        sc = garch_by_date.get(garch_dates[idx])
        if sc is None or not (math.isfinite(float(sc)) and float(sc) > 0):
            continue
        _, sig_arr = ewma_lut[d]
        arr = np.asarray(sig_arr, dtype=float)
        arr = arr[np.isfinite(arr) & (arr > 0)]
        if len(arr) == 0:
            continue
        med_ewma = float(np.median(arr))
        ratios.append(float(sc) / (med_ewma * math.sqrt(1380.0)))

    if not ratios:
        raise RuntimeError('No valid explore sessions for compute_kappa_g_from_inputs')
    return float(np.median(ratios))


def load_garch_vol_scale_by_date(max_date=None):
    """Load per-date GARCH_VOL_SCALE notes.scale from performance_audit (sealed never read)."""
    conn = _connect_ro()
    try:
        cur = conn.cursor()
        if max_date is not None:
            cur.execute(
                """
                SELECT signal_name, notes
                FROM performance_audit
                WHERE signal_type = 'GARCH_VOL_SCALE'
                  AND signal_name ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
                  AND NOT (signal_name >= %s AND signal_name <= %s)
                  AND signal_name < %s
                ORDER BY signal_name ASC
                """,
                (SEALED_START, SEALED_END, str(max_date)),
            )
        else:
            cur.execute(
                """
                SELECT signal_name, notes
                FROM performance_audit
                WHERE signal_type = 'GARCH_VOL_SCALE'
                  AND signal_name ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
                  AND NOT (signal_name >= %s AND signal_name <= %s)
                ORDER BY signal_name ASC
                """,
                (SEALED_START, SEALED_END),
            )
        out = {}
        for sname, notes_raw in cur.fetchall():
            if notes_raw is None:
                continue
            d = json.loads(notes_raw) if isinstance(notes_raw, str) else notes_raw
            sc = d.get('scale') if isinstance(d, dict) else None
            if sc is None:
                continue
            try:
                sc_f = float(sc)
            except (TypeError, ValueError):
                continue
            if math.isfinite(sc_f) and sc_f > 0:
                out[str(sname)] = sc_f
        assert_no_sealed(list(out.keys()), 'garch_vol_scale')
        return out
    finally:
        conn.close()


def lookup_garch_forecast_for_session(session_date, garch_by_date, sorted_dates=None, kappa_g=KAPPA_G):
    """Causal GARCH sigma lookup: latest date strictly before session_date (< session_date)."""
    if not garch_by_date:
        return None
    dates = sorted_dates if sorted_dates is not None else sorted(garch_by_date.keys())
    idx = bisect.bisect_left(dates, str(session_date)) - 1
    if idx < 0:
        return None
    return compute_sigma_garch(garch_by_date.get(dates[idx]), kappa_g=kappa_g)


# ---------------------------------------------------------------------------
# Causal per-fire preparation & paired EvaluationAccount MC
# ---------------------------------------------------------------------------
def prepare_causal_session_records(
    sim_df,
    eval_dates,
    minutes_df,
    ewma_lut,
    span,
    h1_forecasts_by_date,
    iv_sigma_by_date,
    excluded_dates,
    sim_path,
    fires_path,
    garch_by_date=None,
    train_start=None,
    min_var_samples=MRS.MIN_VAR_SAMPLES_DEFAULT,
    tick_loader=None,
    mtm_overrides=None,
    kill_buffer_override=None,
):
    """Pre-compute strictly causal per-fire records for all 4 arms across eval_dates."""
    loader = tick_loader or (lambda d: store.load_session(d, 'NQ'))
    mtm_overrides = mtm_overrides or {}
    garch_by_date = garch_by_date or {}
    garch_sorted = sorted(garch_by_date.keys())

    base_sim = sim_df
    if train_start is not None:
        base_sim = sim_df[sim_df['session_date'].astype(str) >= str(train_start)]

    records_by_day = {}
    for d in sorted(eval_dates):
        sess_fires = sim_df[sim_df['session_date'].astype(str) == d]
        if len(sess_fires) == 0:
            continue

        train_df = base_sim[base_sim['session_date'].astype(str) < d]
        lb_dict = LB.leaderboard_as_of(d, sim_path=sim_path, fires_path=fires_path)
        lb_sim = base_sim[base_sim['session_date'].astype(str) < d]
        kind_trade_sd_map = {
            k: LB.per_trade_sd(lb_sim[lb_sim['kind'] == k])
            for k in ('MARKET_MECHANICS', 'LEVEL', 'STRUCTURE', 'OTHER')
        }
        kill_buf_1ct = (
            float(kill_buffer_override)
            if kill_buffer_override is not None
            else MRS.compute_kill_buffer_per_contract(minutes_df, d)
        )

        open_us = store.session_open_utc_us(d)
        sess_close_s = FS.session_close_sec(d)
        sess_ticks = None
        if not mtm_overrides or any(int(r.id) not in mtm_overrides for r in sess_fires.itertuples()):
            sess_ticks = loader(d)

        fires_list = list(sess_fires.itertuples())
        fires_list.sort(key=lambda r: (MRS._ts_to_session_sec(r.fired_at, open_us), int(r.id)))

        live_map = h1_forecasts_by_date.get(d, {})
        sigma_iv_d = iv_sigma_by_date.get(d)
        sigma_garch_d = lookup_garch_forecast_for_session(d, garch_by_date, garch_sorted)
        is_excl = d in excluded_dates

        day_recs = []
        for r in fires_list:
            fid = int(r.id)
            t_dec = MRS._ts_to_session_sec(r.fired_at, open_us)
            m_fire = int(math.floor(t_dec / 60.0) * 60)
            is_rth = (str(r.session) == 'RTH')

            sigma_ewma = float(r.sigma_at_fire) if (r.sigma_at_fire is not None and pd.notna(r.sigma_at_fire)) else None
            sigma_h1 = lookup_h1_forecast_at_fire(m_fire, is_rth, is_excl, live_map)
            sigma_iv = sigma_iv_d if is_rth else None
            sigma_garch = sigma_garch_d  # applies to ALL clean fires (RTH and Globex)

            sigma_eff = {
                'BASELINE_EWMA': apply_safety_floor(sigma_ewma, None),
                'H1_MAX': apply_safety_floor(sigma_ewma, sigma_h1),
                'IV_RIDGE_MAX': apply_safety_floor(sigma_ewma, sigma_iv),
                'GARCH_MAX': apply_safety_floor(sigma_ewma, sigma_garch),
            }

            var_holds = {}
            for arm in ARMS:
                vh, _ = MRS.fit_var_hold(
                    train_df, r.family, r.kind, sigma_eff[arm], min_var_samples=min_var_samples,
                )
                var_holds[arm] = vh

            shrunk_mean, trade_sd = MRS.lookup_ev_and_trade_sd(
                lb_dict, kind_trade_sd_map, str(r.setup_type), str(r.kind), str(r.family), str(r.base_level),
            )

            sim_res = mtm_overrides.get(fid)
            if sim_res is None:
                sim_res = MRS._simulate_fire_with_mtm(r, sess_ticks, open_us, sess_close_s)

            day_recs.append({
                'id': fid,
                'session_date': d,
                'rth': is_rth,
                't_dec': float(t_dec),
                'sigma_ewma': sigma_ewma,
                'sigma_h1': sigma_h1,
                'sigma_iv': sigma_iv,
                'sigma_garch': sigma_garch,
                'sigma_eff': sigma_eff,
                'var_hold': var_holds,
                'shrunk_mean': shrunk_mean,
                'trade_sd': trade_sd,
                'filled': bool(sim_res is not None and sim_res.get('filled')),
                't_entry': float(sim_res['t_entry']) if (sim_res and sim_res.get('filled')) else 0.0,
                't_exit': float(sim_res['t_exit']) if (sim_res and sim_res.get('filled')) else 0.0,
                'dollars_1ct': float(sim_res['dollars']) if (sim_res and sim_res.get('filled')) else 0.0,
                'mtm_path': sim_res.get('mtm_path', []) if (sim_res and sim_res.get('filled')) else [],
            })

        records_by_day[d] = {
            'kill_buf_1ct': kill_buf_1ct,
            'fires': day_recs,
        }
    return records_by_day


def run_chronological_pass(
    records_by_day,
    arm,
    k_cap,
    c_max=MRS.C_MAX_DEFAULT,
    kelly_frac=MRS.KELLY_FRAC_DEFAULT,
):
    """Run a single chronological pass over sorted days for one (arm, k_cap)."""
    acct = MRS.EvaluationAccount()
    veto_counts = {r: 0 for r in MRS.VAR_VETO_REASONS}
    k_shadow_dist = {}
    k_taken_dist = {}
    taken_fires = 0
    total_fires = 0
    halt_count = 0
    k_taken_sum_all = 0
    k_taken_sum_taken = 0
    k_shadow_sum_all = 0

    for d in sorted(records_by_day.keys()):
        day = records_by_day[d]
        kb = day['kill_buf_1ct']
        for rec in day['fires']:
            total_fires += 1
            acct.advance_to(rec['t_dec'], kill_buffer_per_contract=kb)
            sz = MRS.size_fire(
                cushion_before=acct.cushion(),
                open_var_sum=acct.open_var_sum(),
                halted=acct.halted,
                var_hold=rec['var_hold'][arm],
                shrunk_mean=rec['shrunk_mean'],
                trade_sd=rec['trade_sd'],
                c_max=c_max,
                k_cap=k_cap,
                kelly_frac=kelly_frac,
            )
            was_halted = acct.halted
            acct.halted = sz['halted_after']
            if sz['decision'] == 'EVALUATION_HALT' and not was_halted:
                halt_count += 1

            k_sh = int(sz['K_shadow'])
            k_tk = int(sz['K_taken'])
            k_shadow_dist[str(k_sh)] = k_shadow_dist.get(str(k_sh), 0) + 1
            k_taken_dist[str(k_tk)] = k_taken_dist.get(str(k_tk), 0) + 1
            k_shadow_sum_all += k_sh
            k_taken_sum_all += k_tk

            if sz['decision'] == 'TAKEN':
                taken_fires += 1
                k_taken_sum_taken += k_tk
                if rec['filled']:
                    acct.add_leg(MRS.OpenLeg(
                        fire_id=rec['id'],
                        k_taken=k_tk,
                        var_hold=rec['var_hold'][arm],
                        t_entry=rec['t_entry'],
                        t_exit=rec['t_exit'],
                        dollars_1ct=rec['dollars_1ct'],
                        mtm_path=rec['mtm_path'],
                        rth=rec['rth'],
                    ))
            elif sz['decision'] == 'VAR_VETO':
                rsn = sz['reason']
                veto_counts[rsn] = veto_counts.get(rsn, 0) + 1

        acct.end_of_session(kill_buffer_per_contract=kb)

    return {
        'fires': total_fires,
        'sessions': len(records_by_day),
        'taken': taken_fires,
        'halts': halt_count,
        'breaches': int(acct.breach_count),
        'intraday_kills': int(acct.intraday_kill_count),
        'mean_k_taken_all': round(k_taken_sum_all / total_fires, 4) if total_fires else 0.0,
        'mean_k_taken_taken': round(k_taken_sum_taken / taken_fires, 4) if taken_fires else 0.0,
        'mean_k_shadow_all': round(k_shadow_sum_all / total_fires, 4) if total_fires else 0.0,
        'k_shadow_dist': k_shadow_dist,
        'k_taken_dist': k_taken_dist,
        'var_veto_by_reason': veto_counts,
        'final_realized_equity': round(float(acct.realized_equity), 2),
    }


def _replay_mc_attempt(day_list, day_indices, arm, k_cap, c_max, kelly_frac):
    """Replay one paired EvaluationAccount attempt over a sequence of day indices."""
    acct = MRS.EvaluationAccount()
    k_taken_sum = 0
    k_taken_n = 0
    n_fires = 0

    for idx in day_indices:
        kb, fires = day_list[idx]
        for rec in fires:
            n_fires += 1
            if acct.open_legs:
                acct.advance_to(rec['t_dec'], kill_buffer_per_contract=kb)
            sz = MRS.size_fire(
                cushion_before=acct.cushion(),
                open_var_sum=acct.open_var_sum(),
                halted=acct.halted,
                var_hold=rec['var_hold'][arm],
                shrunk_mean=rec['shrunk_mean'],
                trade_sd=rec['trade_sd'],
                c_max=c_max,
                k_cap=k_cap,
                kelly_frac=kelly_frac,
            )
            acct.halted = sz['halted_after']
            k_tk = int(sz['K_taken'])
            if sz['decision'] == 'TAKEN':
                k_taken_sum += k_tk
                k_taken_n += 1
                if rec['filled']:
                    acct.add_leg(MRS.OpenLeg(
                        fire_id=rec['id'],
                        k_taken=k_tk,
                        var_hold=rec['var_hold'][arm],
                        t_entry=rec['t_entry'],
                        t_exit=rec['t_exit'],
                        dollars_1ct=rec['dollars_1ct'],
                        mtm_path=rec['mtm_path'],
                        rth=rec['rth'],
                    ))
        acct.end_of_session(kill_buffer_per_contract=kb)
        if acct.breached:
            return 'BREACH', acct.intraday_kill_count, k_taken_sum, k_taken_n, n_fires
        if acct.best_eod_equity >= acct.rules['trail_stop_equity']:
            return 'PASS', acct.intraday_kill_count, k_taken_sum, k_taken_n, n_fires
        if acct.halted:
            return 'HALTED', acct.intraday_kill_count, k_taken_sum, k_taken_n, n_fires

    return 'UNDECIDED', acct.intraday_kill_count, k_taken_sum, k_taken_n, n_fires


def evaluate_paired_day_block_mc(
    records_by_day,
    k_cap,
    b_outer=B_OUTER_DEFAULT,
    m_inner=M_INNER_DEFAULT,
    horizon_days=HORIZON_DAYS_DEFAULT,
    b_full=B_FULL_MC_DEFAULT,
    seed=MC_SEED_DEFAULT,
    c_max=MRS.C_MAX_DEFAULT,
    kelly_frac=MRS.KELLY_FRAC_DEFAULT,
    progress=False,
):
    """Run paired outer day-block bootstrap (B_outer x M_inner) + full-sample B_full MC."""
    dates = sorted(records_by_day.keys())
    g = len(dates)
    if g < 2:
        return {'error': 'insufficient_sessions', 'sessions': g}

    # Pre-filter fires per day to those with valid EV/trade_sd/var_hold in at least one arm
    # (fires with ev <= 0 or missing trade_sd or missing var_hold in all arms always VAR_VETO identically).
    day_list = []
    for d in dates:
        day = records_by_day[d]
        eligible = [
            rec for rec in day['fires']
            if (
                rec['shrunk_mean'] is not None and rec['shrunk_mean'] > 0
                and rec['trade_sd'] is not None and rec['trade_sd'] > 0
                and any(rec['var_hold'][a] is not None and rec['var_hold'][a] > 0 for a in ARMS)
            )
        ]
        day_list.append((day['kill_buf_1ct'], eligible))

    rng = np.random.default_rng(seed)

    # 1. Full-sample B_full MC point estimates (paired across arms)
    full_idx_mat = rng.integers(0, g, size=(b_full, horizon_days))
    full_summary = {}
    for arm in ARMS:
        st_counts = {'BREACH': 0, 'PASS': 0, 'HALTED': 0, 'UNDECIDED': 0}
        kills = 0
        k_sum = 0
        k_n = 0
        for m_i in range(b_full):
            st, k_cnt, kt_sum, kt_n, _ = _replay_mc_attempt(
                day_list, full_idx_mat[m_i], arm, k_cap, c_max, kelly_frac,
            )
            st_counts[st] += 1
            kills += k_cnt
            k_sum += kt_sum
            k_n += kt_n
        full_summary[arm] = {
            'p_breach': round(st_counts['BREACH'] / b_full, 4),
            'p_pass': round(st_counts['PASS'] / b_full, 4),
            'p_halted': round(st_counts['HALTED'] / b_full, 4),
            'p_undecided': round(st_counts['UNDECIDED'] / b_full, 4),
            'mean_kills': round(kills / b_full, 4),
            'mean_k_taken': round(k_sum / k_n, 4) if k_n > 0 else 0.0,
        }
        if progress:
            print(f'[MC] {arm}: full_mc {b_full}/{b_full} paths done', flush=True)

    # 2. Outer day-block bootstrap (B_outer x M_inner) paired across arms
    outer_p_breach = {a: np.zeros(b_outer, dtype=float) for a in ARMS}
    outer_p_pass = {a: np.zeros(b_outer, dtype=float) for a in ARMS}
    outer_p_halted = {a: np.zeros(b_outer, dtype=float) for a in ARMS}
    outer_p_undecided = {a: np.zeros(b_outer, dtype=float) for a in ARMS}
    outer_kills = {a: np.zeros(b_outer, dtype=float) for a in ARMS}
    outer_mean_k = {a: np.zeros(b_outer, dtype=float) for a in ARMS}

    for b_i in range(b_outer):
        block_days = rng.integers(0, g, size=g)
        inner_pos = rng.integers(0, g, size=(m_inner, horizon_days))
        inner_idx_mat = block_days[inner_pos]
        for arm in ARMS:
            br = pa = ha = un = ki = kt_s = kt_c = 0
            for m_i in range(m_inner):
                st, k_cnt, kt_sum, kt_n, _ = _replay_mc_attempt(
                    day_list, inner_idx_mat[m_i], arm, k_cap, c_max, kelly_frac,
                )
                if st == 'BREACH':
                    br += 1
                elif st == 'PASS':
                    pa += 1
                elif st == 'HALTED':
                    ha += 1
                else:
                    un += 1
                ki += k_cnt
                kt_s += kt_sum
                kt_c += kt_n
            outer_p_breach[arm][b_i] = br / m_inner
            outer_p_pass[arm][b_i] = pa / m_inner
            outer_p_halted[arm][b_i] = ha / m_inner
            outer_p_undecided[arm][b_i] = un / m_inner
            outer_kills[arm][b_i] = ki / m_inner
            outer_mean_k[arm][b_i] = (kt_s / kt_c) if kt_c > 0 else 0.0
        if progress and ((b_i + 1) % max(1, b_outer // 5) == 0 or (b_i + 1) == b_outer):
            print(f'[MC] day_block outer {b_i + 1}/{b_outer} done across {len(ARMS)} arms', flush=True)

    arm_stats = {}
    for arm in ARMS:
        arm_stats[arm] = {
            'p_breach': round(float(outer_p_breach[arm].mean()), 4),
            'p_pass': round(float(outer_p_pass[arm].mean()), 4),
            'p_halted': round(float(outer_p_halted[arm].mean()), 4),
            'p_undecided': round(float(outer_p_undecided[arm].mean()), 4),
            'mean_kills': round(float(outer_kills[arm].mean()), 4),
            'mean_k_taken': round(float(outer_mean_k[arm].mean()), 4),
        }
        if progress:
            print(f'[MC] {arm}: day_block {b_outer}x{m_inner} complete', flush=True)

    paired = {}
    raw_pvals = {}
    z_mde = float(stats.norm.ppf(1.0 - 0.05 / N_TESTS_HOLM) + stats.norm.ppf(0.80))
    for arm in CANDIDATE_ARMS:
        db = outer_p_breach[arm] - outer_p_breach['BASELINE_EWMA']
        dp = outer_p_pass[arm] - outer_p_pass['BASELINE_EWMA']
        dk = outer_kills[arm] - outer_kills['BASELINE_EWMA']

        db_mean = float(db.mean())
        db_se = float(np.std(db, ddof=1)) if b_outer > 1 else 0.0
        db_ci = [float(np.quantile(db, 0.025)), float(np.quantile(db, 0.975))]
        # One-sided p-value for delta P(breach) < 0 via normal approx on day-block SE
        if db_se > 0:
            z_stat = db_mean / db_se
            p_one = float(stats.norm.cdf(z_stat))
        else:
            p_one = 1.0 if db_mean >= 0 else 0.0
        raw_pvals[arm] = p_one

        dp_mean = float(dp.mean())
        dp_ci = [float(np.quantile(dp, 0.025)), float(np.quantile(dp, 0.975))]
        paired[arm] = {
            'delta_p_breach': round(db_mean, 4),
            'delta_p_breach_se': round(db_se, 4),
            'delta_p_breach_ci95': [round(db_ci[0], 4), round(db_ci[1], 4)],
            'p_one_sided': round(p_one, 6),
            'delta_p_pass': round(dp_mean, 4),
            'delta_p_pass_ci95': [round(dp_ci[0], 4), round(dp_ci[1], 4)],
            'delta_mean_kills': round(float(dk.mean()), 4),
            'mde_80_holm': round(z_mde * db_se, 4),
        }

    # Holm step-down across m = 3 (N_TESTS_HOLM)
    ordered = sorted(raw_pvals.items(), key=lambda kv: kv[1])
    prev_adj = 0.0
    for rank, (arm, pval) in enumerate(ordered):
        mult = N_TESTS_HOLM - rank
        adj = min(1.0, max(prev_adj, pval * mult))
        prev_adj = adj
        paired[arm]['p_holm'] = round(adj, 6)

    return {
        'sessions': g,
        'b_outer': b_outer,
        'm_inner': m_inner,
        'horizon_days': horizon_days,
        'full_mc_1000': full_summary,
        'day_block': arm_stats,
        'paired_vs_baseline': paired,
    }


def compute_futility_status(delta_p_breach, se_1, n_sessions, target_sessions=TARGET_FORWARD_SESSIONS):
    """Blind Lan-Wittes conditional power futility check per prereg section 5."""
    if n_sessions < 20 or se_1 is None or se_1 <= 0:
        return 'CONTINUE'
    t_cap = min(0.9999, float(n_sessions) / float(target_sessions))
    z_1 = (-float(delta_p_breach)) / float(se_1)
    cp_obs = float(stats.norm.cdf((z_1 / math.sqrt(t_cap) - 1.960) / math.sqrt(1.0 - t_cap)))
    return 'STOPPED FOR FUTILITY' if cp_obs < 0.10 else 'CONTINUE'


# ---------------------------------------------------------------------------
# Modes: explore, forward, confirm-read
# ---------------------------------------------------------------------------
def _load_sim_and_minutes(sim_path=None, fires_path=None, minutes_path=None, es_minutes_path=None):
    sim_path = sim_path or os.path.join(DATA_ROOT, 'scratch', 'fire_sim', 'fire_sim_outcomes.parquet')
    fires_path = fires_path or os.path.join(DATA_ROOT, 'scratch', 'fire_sim', 'fires.parquet')
    minutes_path = minutes_path or os.path.join(DATA_ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet')
    es_minutes_path = es_minutes_path or os.path.join(DATA_ROOT, 'scratch', 'msm', 'minutes', 'ES_minutes.parquet')

    loaded = LB.load_clean_sim_data(sim_path, fires_path=fires_path)
    sim_df = loaded['simulable_df'].copy()
    if len(sim_df) > 0:
        assert_no_sealed(sim_df['session_date'], 'sim_df')
    sim_df = MRS._merge_fire_geometry(sim_df, fires_path)
    if len(sim_df) > 0:
        sim_df['family'] = [MRS._fire_family(r) for r in sim_df.itertuples()]
    else:
        sim_df['family'] = pd.Series(dtype=str)

    minutes_df = pd.read_parquet(minutes_path) if os.path.exists(minutes_path) else pd.DataFrame()
    if len(minutes_df) > 0:
        minutes_df = minutes_df[minutes_df['date'].astype(str) >= '2026-06-15'].copy()
        assert_no_sealed(minutes_df['date'], 'NQ_minutes')
    es_minutes_df = pd.read_parquet(es_minutes_path) if os.path.exists(es_minutes_path) else pd.DataFrame()
    if len(es_minutes_df) > 0:
        es_minutes_df = es_minutes_df[es_minutes_df['date'].astype(str) >= '2026-06-15'].copy()
        assert_no_sealed(es_minutes_df['date'], 'ES_minutes')

    # Exclude sealed window before building EWMA LUT if minutes_df only has post-seal, or filter strictly
    if len(minutes_df) > 0 and len(sim_df) > 0:
        max_sd = str(sim_df['session_date'].max())
        minutes_df = minutes_df[minutes_df['date'].astype(str) <= max_sd].copy()
    if len(es_minutes_df) > 0 and len(sim_df) > 0:
        max_sd = str(sim_df['session_date'].max())
        es_minutes_df = es_minutes_df[es_minutes_df['date'].astype(str) <= max_sd].copy()

    span = MRS._load_ewma_span()
    ewma_lut = MRS.build_ewma_sigma_lut(minutes_df, span)
    if len(sim_df) > 0:
        sim_df['sigma_at_fire'] = [MRS.lookup_sigma_at_fire(r, ewma_lut, span) for r in sim_df.itertuples()]
    else:
        sim_df['sigma_at_fire'] = pd.Series(dtype=float)

    if len(minutes_df) > 0:
        import eval_head1 as E1
        bad, unsafe, roll, thin = E1.exclusions(minutes_df)
        excl = bad | unsafe | roll | thin
    else:
        excl = set()
    return sim_df, minutes_df, es_minutes_df, ewma_lut, span, excl, sim_path, fires_path


def run_explore(args):
    """Run exploratory replay (2026-07-09..2026-11-20) after logging EXPLORE look."""
    look = log_look_via_node(
        family=PREREG_FAMILY,
        data_window=f'{args.from_date}..{args.to_date}',
        kind='EXPLORE',
        tests=N_TESTS_HOLM,
        label='J42 exploratory replay: H1_MAX, IV_RIDGE_MAX & GARCH_MAX vs BASELINE_EWMA',
        script_rel='scripts/fire_sim/model_r_forecast_sizing.py',
        prereg_rel='docs/MODEL_R_FORECAST_SIZING_PREREG_20261123.md',
    )
    print(f'Logged EXPLORE look id={look["id"]}')

    sim_df, minutes_df, es_minutes_df, ewma_lut, span, excl, sim_path, fires_path = _load_sim_and_minutes()
    win_df = sim_df[
        (sim_df['session_date'].astype(str) >= args.from_date)
        & (sim_df['session_date'].astype(str) <= args.to_date)
    ].copy()
    eval_dates = sorted(win_df['session_date'].astype(str).unique())

    h1_by_date = build_historical_h1_forecasts(
        win_df, minutes_df, es_minutes_df, ewma_lut, span, excl, workers=2,
    )
    iv_by_date = compute_iv_ridge_sigma_by_date(args.from_date, args.to_date)
    garch_by_date = load_garch_vol_scale_by_date(max_date=args.to_date)

    records_by_day = prepare_causal_session_records(
        sim_df=sim_df,
        eval_dates=eval_dates,
        minutes_df=minutes_df,
        ewma_lut=ewma_lut,
        span=span,
        h1_forecasts_by_date=h1_by_date,
        iv_sigma_by_date=iv_by_date,
        excluded_dates=excl,
        sim_path=sim_path,
        fires_path=fires_path,
        garch_by_date=garch_by_date,
        train_start=args.from_date,
    )

    # Coverage diagnostics
    all_fires = [r for d in records_by_day.values() for r in d['fires']]
    n_tot = len(all_fires)
    n_rth = sum(1 for r in all_fires if r['rth'])
    n_h1_cov = sum(1 for r in all_fires if r['sigma_h1'] is not None)
    n_h1_act = sum(1 for r in all_fires if r['sigma_h1'] is not None and r['sigma_ewma'] is not None and r['sigma_h1'] > r['sigma_ewma'])
    n_iv_cov = sum(1 for r in all_fires if r['sigma_iv'] is not None)
    n_iv_act = sum(1 for r in all_fires if r['sigma_iv'] is not None and r['sigma_ewma'] is not None and r['sigma_iv'] > r['sigma_ewma'])
    n_garch_cov = sum(1 for r in all_fires if r['sigma_garch'] is not None)
    n_garch_miss = n_tot - n_garch_cov
    n_garch_act = sum(1 for r in all_fires if r['sigma_garch'] is not None and r['sigma_ewma'] is not None and r['sigma_garch'] > r['sigma_ewma'])

    results = {
        'look_id': look['id'],
        'window': f'{args.from_date}..{args.to_date}',
        'sessions': len(records_by_day),
        'total_fires': n_tot,
        'rth_fires': n_rth,
        'coverage': {
            'H1_MAX': {'covered': n_h1_cov, 'active_gt_ewma': n_h1_act},
            'IV_RIDGE_MAX': {'covered': n_iv_cov, 'active_gt_ewma': n_iv_act},
            'GARCH_MAX': {'covered': n_garch_cov, 'missing': n_garch_miss, 'active_gt_ewma': n_garch_act},
        },
        'regimes': {},
    }

    for k_cap in (K_CAP_PRIMARY, K_CAP_SECONDARY):
        chrono = {arm: run_chronological_pass(records_by_day, arm, k_cap) for arm in ARMS}
        mc_full = evaluate_paired_day_block_mc(
            records_by_day,
            k_cap=k_cap,
            b_outer=args.b_outer,
            m_inner=args.m_inner,
            horizon_days=args.horizon_days,
            b_full=args.b_full,
            seed=MC_SEED_DEFAULT,
        )
        h1_recs = {d: v for d, v in records_by_day.items() if d <= EXPLORE_H1_END}
        h2_recs = {d: v for d, v in records_by_day.items() if d >= EXPLORE_H2_START}
        mc_h1 = evaluate_paired_day_block_mc(
            h1_recs, k_cap=k_cap, b_outer=args.b_outer, m_inner=args.m_inner,
            horizon_days=args.horizon_days, b_full=args.b_full, seed=MC_SEED_DEFAULT + 1,
        )
        mc_h2 = evaluate_paired_day_block_mc(
            h2_recs, k_cap=k_cap, b_outer=args.b_outer, m_inner=args.m_inner,
            horizon_days=args.horizon_days, b_full=args.b_full, seed=MC_SEED_DEFAULT + 2,
        )
        results['regimes'][f'k_cap_{k_cap}'] = {
            'chronological': chrono,
            'day_block_mc': mc_full,
            'h1_lte_20261010': mc_h1,
            'h2_gte_20261013': mc_h2,
        }

    out_path = os.path.join(ROOT, 'reports', 'model_r_forecast_sizing_explore_20261123.json')
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    store.atomic_write(out_path, lambda t: json.dump(results, open(t, 'w'), indent=2))
    print(f'Wrote {out_path}')
    print(json.dumps({
        'sessions': results['sessions'],
        'total_fires': results['total_fires'],
        'coverage': results['coverage'],
        'k_cap_10_day_block': results['regimes']['k_cap_10']['day_block_mc']['day_block'],
        'k_cap_10_paired': results['regimes']['k_cap_10']['day_block_mc']['paired_vs_baseline'],
        'k_cap_1_day_block': results['regimes']['k_cap_1']['day_block_mc']['day_block'],
        'k_cap_1_paired': results['regimes']['k_cap_1']['day_block_mc']['paired_vs_baseline'],
    }, indent=2))
    return results


def build_counts_only_payload(records_by_day, forward_start, watermark=None):
    """Build strictly counts-only forward telemetry JSON (ZERO outcome/P&L/breach/kill keys)."""
    sessions = len(records_by_day)
    total_fires = sum(len(d['fires']) for d in records_by_day.values())
    arms_counts = {}
    for arm in ARMS:
        by_cap = {}
        for k_cap in (K_CAP_PRIMARY, K_CAP_SECONDARY):
            c = run_chronological_pass(records_by_day, arm, k_cap)
            by_cap[f'k_cap_{k_cap}'] = {
                'fires': c['fires'],
                'sessions': c['sessions'],
                'taken': c['taken'],
                'halts': c['halts'],
                'K_shadow_dist': c['k_shadow_dist'],
                'K_taken_dist': c['k_taken_dist'],
                'VAR_VETO_by_reason': c['var_veto_by_reason'],
                'mean_k_taken_all': c['mean_k_taken_all'],
                'mean_k_shadow_all': c['mean_k_shadow_all'],
            }
        arms_counts[arm] = by_cap

    payload = {
        'state': 'OK',
        'prereg': 'docs/MODEL_R_FORECAST_SIZING_PREREG_20261123.md',
        'forward_start': str(forward_start),
        'target_sessions': TARGET_FORWARD_SESSIONS,
        'watermark': watermark,
        'sessions': sessions,
        'fires': total_fires,
        'arms': arms_counts,
        'generated_at': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
    }
    return payload


def run_forward(args):
    """Nightly blind forward accumulation: counts-only JSON + cache parquet (zero outcome exposure)."""
    sim_df, minutes_df, es_minutes_df, ewma_lut, span, excl, sim_path, fires_path = _load_sim_and_minutes()
    fwd_df = sim_df[sim_df['session_date'].astype(str) >= str(args.forward_start)].copy()
    eval_dates = sorted(fwd_df['session_date'].astype(str).unique())

    if len(eval_dates) > 0:
        h1_by_date = build_historical_h1_forecasts(
            fwd_df, minutes_df, es_minutes_df, ewma_lut, span, excl, workers=2,
        )
        iv_by_date = compute_iv_ridge_sigma_by_date(eval_dates[0], eval_dates[-1])
        garch_by_date = load_garch_vol_scale_by_date(max_date=eval_dates[-1])
        records_by_day = prepare_causal_session_records(
            sim_df=sim_df,
            eval_dates=eval_dates,
            minutes_df=minutes_df,
            ewma_lut=ewma_lut,
            span=span,
            h1_forecasts_by_date=h1_by_date,
            iv_sigma_by_date=iv_by_date,
            excluded_dates=excl,
            sim_path=sim_path,
            fires_path=fires_path,
            garch_by_date=garch_by_date,
        )
        watermark = eval_dates[-1]
    else:
        records_by_day = {}
        watermark = None

    counts_payload = build_counts_only_payload(records_by_day, args.forward_start, watermark=watermark)
    counts_path = os.path.join(ROOT, 'scratch', 'fire_sim', 'model_r_forecast_sizing_counts.json')
    os.makedirs(os.path.dirname(counts_path), exist_ok=True)
    store.atomic_write(counts_path, lambda t: json.dump(counts_payload, open(t, 'w'), indent=2))

    # Write per-fire cache parquet (sigma_eff, var_hold, K_shadow, decision — no P&L summary)
    cache_rows = []
    for d in sorted(records_by_day.keys()):
        for rec in records_by_day[d]['fires']:
            cache_rows.append({
                'id': rec['id'],
                'session_date': d,
                'rth': rec['rth'],
                'sigma_ewma': rec['sigma_ewma'],
                'sigma_h1': rec['sigma_h1'],
                'sigma_iv': rec['sigma_iv'],
                'sigma_garch': rec['sigma_garch'],
                'var_hold_base': rec['var_hold']['BASELINE_EWMA'],
                'var_hold_h1': rec['var_hold']['H1_MAX'],
                'var_hold_iv': rec['var_hold']['IV_RIDGE_MAX'],
                'var_hold_garch': rec['var_hold']['GARCH_MAX'],
            })
    cache_path = os.path.join(ROOT, 'scratch', 'fire_sim', 'model_r_forecast_sizing_cache.parquet')
    cache_df = pd.DataFrame(cache_rows)
    store.atomic_write(cache_path, lambda t: cache_df.to_parquet(t, index=False))

    print(json.dumps(counts_payload, indent=2))
    return counts_payload


def run_cap_check(args):
    """Dedicated blind futility cap check (runs only when watermark >= 2027-01-04 or --cap-check)."""
    sim_df, minutes_df, es_minutes_df, ewma_lut, span, excl, sim_path, fires_path = _load_sim_and_minutes()
    fwd_df = sim_df[sim_df['session_date'].astype(str) >= str(args.forward_start)].copy()
    eval_dates = sorted(fwd_df['session_date'].astype(str).unique())
    watermark = eval_dates[-1] if eval_dates else None

    if not args.cap_check and (watermark is None or watermark < FUTILITY_CAP_DATE):
        print(f'CAP_CHECK skipped: watermark={watermark} < {FUTILITY_CAP_DATE}')
        return {'skipped': True, 'watermark': watermark}

    if len(eval_dates) < 2:
        print(f'CAP_CHECK skipped: insufficient sessions ({len(eval_dates)})')
        return {'skipped': True, 'watermark': watermark, 'sessions': len(eval_dates)}

    h1_by_date = build_historical_h1_forecasts(
        fwd_df, minutes_df, es_minutes_df, ewma_lut, span, excl, workers=2,
    )
    iv_by_date = compute_iv_ridge_sigma_by_date(eval_dates[0], eval_dates[-1])
    garch_by_date = load_garch_vol_scale_by_date(max_date=eval_dates[-1])
    records_by_day = prepare_causal_session_records(
        sim_df=sim_df,
        eval_dates=eval_dates,
        minutes_df=minutes_df,
        ewma_lut=ewma_lut,
        span=span,
        h1_forecasts_by_date=h1_by_date,
        iv_sigma_by_date=iv_by_date,
        excluded_dates=excl,
        sim_path=sim_path,
        fires_path=fires_path,
        garch_by_date=garch_by_date,
    )

    mc = evaluate_paired_day_block_mc(
        records_by_day, k_cap=K_CAP_PRIMARY,
        b_outer=args.b_outer, m_inner=args.m_inner,
        horizon_days=args.horizon_days, b_full=args.b_full,
        progress=True,
    )
    statuses = {}
    for arm in CANDIDATE_ARMS:
        p = mc.get('paired_vs_baseline', {}).get(arm, {})
        status = compute_futility_status(
            p.get('delta_p_breach', 0.0), p.get('delta_p_breach_se'), len(eval_dates),
        )
        statuses[arm] = status
        print(f'CAP_CHECK {arm}: {status}', flush=True)
    return statuses


def run_confirm_read(args):
    """Confirmatory forward read (ONLY callable once >= 60 forward sessions exist or --force)."""
    sim_df, minutes_df, es_minutes_df, ewma_lut, span, excl, sim_path, fires_path = _load_sim_and_minutes()
    fwd_df = sim_df[sim_df['session_date'].astype(str) >= str(args.forward_start)].copy()
    eval_dates = sorted(fwd_df['session_date'].astype(str).unique())
    if len(eval_dates) < TARGET_FORWARD_SESSIONS and not args.force:
        raise RuntimeError(
            f'Confirm read blocked: only {len(eval_dates)}/{TARGET_FORWARD_SESSIONS} clean forward sessions exist.'
        )

    look = log_look_via_node(
        family=PREREG_FAMILY,
        data_window=f'{eval_dates[0]}..{eval_dates[-1]}',
        kind='FORWARD',
        tests=N_TESTS_HOLM,
        label='J42 confirmatory forward read (>= 60 sessions)',
        script_rel='scripts/fire_sim/model_r_forecast_sizing.py',
        prereg_rel='docs/MODEL_R_FORECAST_SIZING_PREREG_20261123.md',
    )
    print(f'Logged CONFIRM FORWARD look id={look["id"]}')

    h1_by_date = build_historical_h1_forecasts(
        fwd_df, minutes_df, es_minutes_df, ewma_lut, span, excl, workers=2,
    )
    iv_by_date = compute_iv_ridge_sigma_by_date(eval_dates[0], eval_dates[-1])
    garch_by_date = load_garch_vol_scale_by_date(max_date=eval_dates[-1])
    records_by_day = prepare_causal_session_records(
        sim_df=sim_df, eval_dates=eval_dates, minutes_df=minutes_df, ewma_lut=ewma_lut, span=span,
        h1_forecasts_by_date=h1_by_date, iv_sigma_by_date=iv_by_date, excluded_dates=excl,
        sim_path=sim_path, fires_path=fires_path, garch_by_date=garch_by_date,
    )
    res = {
        'look_id': look['id'],
        'sessions': len(eval_dates),
        'k_cap_10': evaluate_paired_day_block_mc(records_by_day, k_cap=K_CAP_PRIMARY),
        'k_cap_1': evaluate_paired_day_block_mc(records_by_day, k_cap=K_CAP_SECONDARY),
    }
    out_path = os.path.join(ROOT, 'reports', 'model_r_forecast_sizing_confirm_20261123.json')
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    store.atomic_write(out_path, lambda t: json.dump(res, open(t, 'w'), indent=2))
    print(f'Wrote {out_path}')
    return res


def main():
    ap = argparse.ArgumentParser(description='Model R Forward-Volatility Sizing Variants (J41/J42)')
    ap.add_argument('--mode', choices=('explore', 'forward', 'cap-check', 'confirm-read'), required=True)
    ap.add_argument('--from', dest='from_date', default=EXPLORE_START_DEFAULT)
    ap.add_argument('--to', dest='to_date', default=EXPLORE_END_DEFAULT)
    ap.add_argument('--forward-start', default=FORWARD_START_DEFAULT)
    ap.add_argument('--cap-check', action='store_true')
    ap.add_argument('--force', action='store_true')
    ap.add_argument('--b-outer', type=int, default=B_OUTER_DEFAULT)
    ap.add_argument('--m-inner', type=int, default=M_INNER_DEFAULT)
    ap.add_argument('--horizon-days', type=int, default=HORIZON_DAYS_DEFAULT)
    ap.add_argument('--b-full', type=int, default=B_FULL_MC_DEFAULT)
    args = ap.parse_args()

    if args.mode == 'explore':
        run_explore(args)
    elif args.mode == 'forward':
        run_forward(args)
    elif args.mode == 'cap-check':
        run_cap_check(args)
    elif args.mode == 'confirm-read':
        run_confirm_read(args)


if __name__ == '__main__':
    main()
