"""Model G (Stage 2G) causal Globex 1-minute feature builder (docs/MODEL_SPEC_V3_GLOBEX_TRADE_MGMT_RISK_20261122.md sections 3 & 9 A1.6).
Per-minute Globex features for 18:00-09:29 ET, keyed by (date, dec_sec) with dec_sec = seconds since the 18:00 ET open (cv-119).
Strictly causal (cv-118): at decision time t, uses only 1-minute bars with bar.sec <= floor(t/60)*60 - 60 (closed before t) and prior sessions (< date).
Reads NO outcomes.

Reuses existing helpers (hr-022):
  - scripts/msm/store.py:10,25-27,33-50,53-59,62-72 (RTH_OPEN_S, day_meta, load_session, minute_bars, atomic_write, trading_days)
  - scripts/msm/events.py:22-28,31-36,39-46,49-56 (session_returns, ewma_var, build_all, sigma_series)
  - scripts/msm/features2.py:24-31,177 (daily_table, developing_value_log read-only query pattern)
  - scripts/lib/nq_roll_stitch.py:12-13,26-28 (load, bad_dates)
  - scripts/ml_meta_labeling/db.py:18-24 (get_connection, read-only SELECT)
"""
import os
import sys
import json
import math
import datetime
import numpy as np
import pandas as pd
from arch import arch_model
from statsmodels.tsa.stattools import adfuller

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
DATA_ROOT = ROOT if os.path.exists(os.path.join(ROOT, 'scratch', 'msm', 'ticks')) else os.path.abspath(os.path.join(ROOT, '..', 'trading-journal'))

if HERE not in sys.path:
    sys.path.insert(0, HERE)
LIB_DIR = os.path.join(ROOT, 'scripts', 'lib')
if LIB_DIR not in sys.path:
    sys.path.insert(0, LIB_DIR)
SCRIPTS_DIR = os.path.join(ROOT, 'scripts')
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

import store
if not os.path.exists(store.TICKS) and os.path.exists(os.path.join(DATA_ROOT, 'scratch', 'msm', 'ticks')):
    store.TICKS = os.path.join(DATA_ROOT, 'scratch', 'msm', 'ticks')

import events as EV
import features2 as F2
import nq_roll_stitch as NRS
from ml_meta_labeling.db import get_connection

GLOBEX_OPEN_S = 0
GLOBEX_END_S = store.RTH_OPEN_S  # 55800 s = 09:30 ET (store.py:10)

SEGMENTS = (
    ('early', 0, 7200),       # 18:00-19:59 ET
    ('asia', 7200, 28800),    # 20:00-01:59 ET
    ('london', 28800, 50400), # 02:00-07:59 ET
    ('pre_rth', 50400, 55800),# 08:00-09:29 ET
)

FEATURE_COLS = [
    'seg_id',
    'on_rng_adr',
    'on_vwap_dist',
    'va_pos',
    'vs_va',
    'ewma_sigma',
    'log_ewma_sigma',
    'garch_sigma',
    'log_garch_sigma',
    'ffd_close',
]

HMM_FEATURE_COLS = [
    'log_ewma_sigma',
    'log_garch_sigma',
    'on_rng_adr',
    'on_vwap_dist',
    'ffd_close',
]


def load_ewma_span():
    """Load the frozen Head 1 EWMA span from scratch/msm/events/params.json."""
    pf = os.path.join(DATA_ROOT, 'scratch', 'msm', 'events', 'params.json')
    return int(json.load(open(pf))['span'])


def load_minutes(era_to='2025-05-16', sym='NQ'):
    """Load prebuilt 1-minute bars capped at era_to (never touches sealed/forward unless requested)."""
    p = os.path.join(DATA_ROOT, 'scratch', 'msm', 'minutes', f'{sym}_minutes.parquet')
    mn = pd.read_parquet(p)
    if era_to is not None:
        mn = mn[mn['date'] <= era_to].copy()
    return mn


def load_bad_dates():
    """Load bad_dates from scripts/lib/data/nq_roll_stitches.json via nq_roll_stitch.py:12."""
    data = NRS.load()
    return {x['date'] for x in data.get('bad_dates', [])}


def load_prior_va_map(max_date='2025-05-16'):
    """Read-only SELECT from developing_value_log (reuses features2.py:177 schema)."""
    c = get_connection()
    try:
        cur = c.cursor()
        cur.execute(
            """SELECT trade_date::text, vah::float, val::float, poc::float
               FROM developing_value_log
               WHERE trade_date <= %s AND vah IS NOT NULL AND val IS NOT NULL
               ORDER BY trade_date""",
            (max_date,),
        )
        rows = cur.fetchall()
    finally:
        c.close()
    return [(r[0], float(r[1]), float(r[2]), float(r[3]) if r[3] is not None else np.nan) for r in rows]


def segment_of(dec_sec):
    """Map dec_sec (seconds since 18:00 ET open, cv-119) -> (seg_id, seg_name)."""
    for idx, (name, lo, hi) in enumerate(SEGMENTS):
        if lo <= dec_sec < hi:
            return idx, name
    if dec_sec == GLOBEX_END_S:
        return 3, 'pre_rth'
    return -1, 'out_of_globex'


def cutoff_bar_sec(t):
    """cv-118 bar cutoff: at decision time t (sec), only bars starting at sec <= floor(t/60)*60 - 60 have closed."""
    return int(math.floor(float(t) / 60.0)) * 60 - 60


def session_meta_code(d, fallback=None):
    """Canonical contract code from store.day_meta(d)['code'] (A1.6), with optional fallback."""
    m = store.day_meta(d)
    if m and not m.get('missing') and m.get('code'):
        return m['code']
    return fallback


def is_segment_break(prev_d, d, prev_code, code, bad_dates, td_index):
    """A1.6 hard reset rule: contract code change, gap > 1 trading day, or bad_dates entry."""
    if prev_d is None:
        return True
    if d in bad_dates or prev_d in bad_dates:
        return True
    if not code or not prev_code or code != prev_code:
        return True
    if prev_d not in td_index or d not in td_index:
        return True
    if (td_index[d] - td_index[prev_d]) > 1:
        return True
    return False


# --- FFD (Model 1A, AFML ch. 5.5 + A1.6 hard reset) ---

def ffd_weights(d, thresh=1e-4):
    """Fixed-width window FFD weights w_0=1, w_k=-w_{k-1}(d-k+1)/k truncated at |w_k| < thresh."""
    w = [1.0]
    k = 1
    while True:
        wk = -w[-1] * (float(d) - k + 1) / k
        if abs(wk) < thresh:
            break
        w.append(wk)
        k += 1
    return np.asarray(w, dtype=np.float64)


def apply_ffd_segment(log_close, w):
    """Apply causal FFD weights w ([w_0, w_1, ..., w_{L-1}]) to a single contiguous log-close array.
    Returns array of same length with NaN for the first L-1 warm-up bars.
    """
    n = len(log_close)
    L = len(w)
    out = np.full(n, np.nan, dtype=np.float64)
    if n >= L:
        # np.convolve(x, w, 'valid')[j] = sum_{k=0}^{L-1} w[k] * x[j + L - 1 - k]
        out[L - 1:] = np.convolve(log_close, w, mode='valid')
    return out


def compute_ffd_by_session(sessions_with_meta, d_ffd, thresh=1e-4, bad_dates=None, td_index=None):
    """Compute FFD of log close across sessions with A1.6 hard resets on contract change, gap > 1 TD, or bad_date.
    sessions_with_meta: list of (date, grid, close, r, code) sorted by date.
    Returns:
      ffd_map: {(date, int(sec)): float}
      seg_id_map: {date: int} (contiguous FFD segment index)
    """
    if bad_dates is None:
        bad_dates = set()
    if td_index is None:
        if sessions_with_meta:
            tds = store.trading_days(sessions_with_meta[0][0], sessions_with_meta[-1][0])
            td_index = {d: i for i, d in enumerate(tds)}
        else:
            td_index = {}

    w = ffd_weights(d_ffd, thresh=thresh)
    ffd_map = {}
    seg_id_map = {}

    # Group into contiguous valid segments
    segments = []
    cur_seg = []
    prev_d = None
    prev_code = None
    for item in sessions_with_meta:
        d, grid, close, r, code = item
        if d in bad_dates:
            if cur_seg:
                segments.append(cur_seg)
                cur_seg = []
            # bad_date itself produces NaNs and breaks continuity
            for s_sec in grid:
                ffd_map[(d, int(s_sec))] = np.nan
            seg_id_map[d] = -1
            prev_d = d
            prev_code = code
            continue
        if is_segment_break(prev_d, d, prev_code, code, bad_dates, td_index):
            if cur_seg:
                segments.append(cur_seg)
                cur_seg = []
        cur_seg.append(item)
        prev_d = d
        prev_code = code
    if cur_seg:
        segments.append(cur_seg)

    for s_idx, seg in enumerate(segments):
        log_c = np.concatenate([np.log(np.maximum(item[2], 1e-6)) for item in seg])
        vals = apply_ffd_segment(log_c, w)
        pos = 0
        for item in seg:
            d, grid, close, r, code = item
            n = len(grid)
            seg_vals = vals[pos:pos + n]
            pos += n
            seg_id_map[d] = s_idx
            for s_sec, val in zip(grid, seg_vals):
                ffd_map[(d, int(s_sec))] = float(val) if np.isfinite(val) else np.nan
    return ffd_map, seg_id_map


def select_ffd_d(sessions_with_meta, d_grid=None, thresh=1e-4, bad_dates=None, td_index=None, maxlag=5):
    """Choose smallest d in d_grid whose pooled valid training-fold FFD series rejects unit root at 5% ADF."""
    if d_grid is None:
        d_grid = np.round(np.arange(0.05, 1.01, 0.05), 2)
    if bad_dates is None:
        bad_dates = set()
    if td_index is None and sessions_with_meta:
        tds = store.trading_days(sessions_with_meta[0][0], sessions_with_meta[-1][0])
        td_index = {d: i for i, d in enumerate(tds)}

    # Build contiguous clean log-close segments once
    segs = []
    cur = []
    prev_d = None
    prev_code = None
    for d, grid, close, r, code in sessions_with_meta:
        if d in bad_dates:
            if cur:
                segs.append(np.concatenate(cur))
                cur = []
            prev_d, prev_code = d, code
            continue
        if is_segment_break(prev_d, d, prev_code, code, bad_dates, td_index):
            if cur:
                segs.append(np.concatenate(cur))
                cur = []
        cur.append(np.log(np.maximum(close, 1e-6)))
        prev_d, prev_code = d, code
    if cur:
        segs.append(np.concatenate(cur))

    diag = []
    for d in d_grid:
        w = ffd_weights(float(d), thresh=thresh)
        pieces = []
        for s in segs:
            v = apply_ffd_segment(s, w)
            ok = v[np.isfinite(v)]
            if len(ok):
                pieces.append(ok)
        if not pieces:
            continue
        pooled = np.concatenate(pieces)
        if len(pooled) < max(100, maxlag + 10):
            continue
        res_adf = adfuller(pooled, maxlag=maxlag, autolag=None)
        adf_stat, pval, _, _, crit = res_adf[:5]
        diag.append((float(d), float(adf_stat), float(crit['5%']), float(pval), len(w), len(pooled)))
        if adf_stat < crit['5%']:
            return float(d), diag
    return float(d_grid[-1]), diag


# --- EWMA sigma (reusing events.py:39-56) ---

def compute_ewma_lut(sessions, span):
    """Causal EWMA sigma after each closed 1-minute bar (reuses events.py:49-56 + features_head3.py:60-68).
    Returns dict {date: (grid, sigma_after)} for O(1) lookup and exact empty-minute decay.
    """
    lam = 1.0 - 2.0 / (span + 1.0)
    lut = {}
    for d, grid, c, r, s in EV.sigma_series(sessions, span):
        sa = np.sqrt(lam * s * s + (1.0 - lam) * r * r)
        lut[d] = (grid, sa)
    return lut


def lookup_decayed_ewma(ewma_entry, c_sec, span):
    """Lookup EWMA sigma at c_sec, decaying forward with r=0 across empty minutes if c_sec > grid[-1] (prefix-invariant)."""
    if ewma_entry is None:
        return np.nan
    grid, sa = ewma_entry
    idx = int(np.searchsorted(grid, c_sec, side='right')) - 1
    if idx < 0:
        return np.nan
    s_val = float(sa[idx])
    if grid[idx] == c_sec:
        return s_val
    gap_mins = max(0, (c_sec - int(grid[idx])) // 60)
    lam = 1.0 - 2.0 / (span + 1.0)
    return float(s_val * (lam ** (0.5 * gap_mins)))


# --- GARCH(1,1) sigma fitted on prior sessions only ---

def fit_garch_params(sessions_train, bad_dates=None, min_sessions=10, max_sessions=None):
    """Fit GARCH(1,1) (Student-t innovations for 1-min fat tails) on 1-min returns of sessions strictly BEFORE test."""
    if bad_dates is None:
        bad_dates = set()
    clean = [s for s in sessions_train if s[0] not in bad_dates and len(s[3]) > 2]
    if max_sessions is not None and len(clean) > max_sessions:
        clean = clean[-max_sessions:]
    if len(clean) < min_sessions:
        return None
    r_cat = np.concatenate([s[3][1:] for s in clean]) * 100.0
    scale = float(np.std(r_cat))
    if not np.isfinite(scale) or scale <= 1e-12:
        return None
    r_scaled = r_cat / scale
    try:
        am = arch_model(r_scaled, vol='Garch', p=1, q=1, mean='Zero', dist='t', rescale=False)
        res = am.fit(disp='off', show_warning=False)
        omega = float(res.params['omega'])
        alpha = float(res.params['alpha[1]'])
        beta = float(res.params['beta[1]'])
        nu = float(res.params.get('nu', 8.0))
        if omega <= 0 or alpha < 0 or beta < 0 or (alpha + beta) >= 0.999:
            return None
        uncond_var = omega / max(1.0 - alpha - beta, 1e-4)
        return dict(omega=omega, alpha=alpha, beta=beta, nu=nu, scale=scale, uncond_var=uncond_var, n_obs=len(r_scaled), n_sess=len(clean))
    except Exception:
        return None


def filter_garch_session(r, garch_params, prev_var=None):
    """Causal minute-by-minute GARCH(1,1) variance filter within one session using parameters fitted on prior sessions."""
    if garch_params is None or len(r) == 0:
        return np.full(len(r), np.nan, dtype=np.float64), prev_var
    omega = garch_params['omega']
    alpha = garch_params['alpha']
    beta = garch_params['beta']
    scale = garch_params['scale']
    h = garch_params['uncond_var'] if (prev_var is None or not np.isfinite(prev_var)) else float(prev_var)

    # Winsorise r[0] at 5 sigma before updating variance (mirrors EV.sigma_series:54)
    r_eff = r.copy()
    sig0 = (math.sqrt(h) * scale) / 100.0
    if sig0 > 0:
        lim = 5.0 * sig0
        r_eff[0] = float(np.clip(r_eff[0], -lim, lim))

    r_s = (r_eff * 100.0) / scale
    h_after = np.empty(len(r), dtype=np.float64)
    for i in range(len(r)):
        h = omega + alpha * (r_s[i] * r_s[i]) + beta * h
        h_after[i] = h
    sig_after = (np.sqrt(h_after) * scale) / 100.0
    return sig_after, float(h_after[-1])


def lookup_decayed_garch(garch_entry, c_sec, garch_params):
    """Lookup causal GARCH sigma at c_sec, propagating zero-return variance decay if c_sec > grid[-1]."""
    if garch_entry is None or garch_params is None:
        return np.nan
    grid, sig_after = garch_entry
    idx = int(np.searchsorted(grid, c_sec, side='right')) - 1
    if idx < 0:
        return np.nan
    s_val = float(sig_after[idx])
    if grid[idx] == c_sec:
        return s_val
    gap_mins = max(0, (c_sec - int(grid[idx])) // 60)
    if gap_mins == 0:
        return s_val
    scale = garch_params['scale']
    omega = garch_params['omega']
    beta = garch_params['beta']
    h = ((s_val * 100.0) / scale) ** 2
    for _ in range(gap_mins):
        h = omega + beta * h
    return float((math.sqrt(h) * scale) / 100.0)


# --- Session & Dataset Feature Builders ---

def prepare_sessions(mn, bad_dates=None):
    """Build (date, grid, close, r, code) list from minute DataFrame, resolving contract code via store.day_meta (A1.6)."""
    if bad_dates is None:
        bad_dates = load_bad_dates()
    raw = EV.build_all(mn)
    mn_codes = mn.drop_duplicates('date').set_index('date')['code'].to_dict()
    out = []
    prev_code = None
    for d, grid, c, r in raw:
        code = session_meta_code(d, fallback=mn_codes.get(d))
        r2 = r.copy()
        if prev_code is not None and code != prev_code:
            r2[0] = 0.0
        out.append((d, grid, c, r2, code))
        prev_code = code
    return out


def build_causal_garch_by_session(sessions_with_meta, bad_dates=None, refit_monthly=True, min_sessions=15):
    """Walk-forward GARCH(1,1) strictly fitted on sessions < current cutoff (monthly or per-session).
    Returns:
      garch_lut: {date: (grid, sig_after)}
      params_by_date: {date: garch_params_used}
    """
    if bad_dates is None:
        bad_dates = set()
    garch_lut = {}
    params_by_date = {}
    cur_month = None
    cur_params = None
    prev_var = None
    prev_code = None
    prev_d = None
    tds = store.trading_days(sessions_with_meta[0][0], sessions_with_meta[-1][0]) if sessions_with_meta else []
    td_index = {d: i for i, d in enumerate(tds)}

    for i, (d, grid, c, r, code) in enumerate(sessions_with_meta):
        mo = d[:7]
        if refit_monthly:
            if mo != cur_month:
                cur_month = mo
                # strictly sessions before month start (d[:7] < mo)
                train_sess = [s for s in sessions_with_meta[:i] if s[0][:7] < mo]
                new_p = fit_garch_params(train_sess, bad_dates=bad_dates, min_sessions=min_sessions)
                if new_p is not None:
                    cur_params = new_p
        else:
            new_p = fit_garch_params(sessions_with_meta[:i], bad_dates=bad_dates, min_sessions=min_sessions)
            if new_p is not None:
                cur_params = new_p

        if is_segment_break(prev_d, d, prev_code, code, bad_dates, td_index):
            prev_var = None
        if cur_params is not None:
            sig_after, prev_var = filter_garch_session(r, cur_params, prev_var=prev_var)
            garch_lut[d] = (grid, sig_after)
            params_by_date[d] = cur_params
        else:
            garch_lut[d] = (grid, np.full(len(grid), np.nan, dtype=np.float64))
            params_by_date[d] = None
        prev_d, prev_code = d, code
    return garch_lut, params_by_date


def session_features(d, mb, prior_ctx, dec_secs, ewma_entry, span, garch_entry, garch_params, ffd_map):
    """Compute per-minute Globex features for session d at decision times dec_secs (cv-118, cv-119)."""
    gbx = mb[mb['sec'] < GLOBEX_END_S].sort_values('sec')
    secs = gbx['sec'].values.astype(np.int64)
    hs = gbx['h'].values.astype(np.float64)
    ls = gbx['l'].values.astype(np.float64)
    cs = gbx['c'].values.astype(np.float64)
    vs = gbx['v'].values.astype(np.float64)

    adr20 = prior_ctx.get('adr20', np.nan)
    pvah = prior_ctx.get('pvah', np.nan)
    pval = prior_ctx.get('pval', np.nan)
    has_va = np.isfinite(pvah) and np.isfinite(pval) and pvah > pval
    has_adr = np.isfinite(adr20) and adr20 > 0

    # Precompute cumulative running max/min/vwap over gbx bars for O(1) prefix lookups
    if len(secs):
        run_h = np.maximum.accumulate(hs)
        run_l = np.minimum.accumulate(ls)
        cum_cv = np.cumsum(cs * vs)
        cum_v = np.cumsum(vs)

    rows = []
    for t in dec_secs:
        c_sec = cutoff_bar_sec(t)
        seg_id, seg_name = segment_of(t)
        ew_sig = lookup_decayed_ewma(ewma_entry, c_sec, span)
        ga_sig = lookup_decayed_garch(garch_entry, c_sec, garch_params)
        ffd_val = ffd_map.get((d, int(c_sec)), np.nan)

        idx = int(np.searchsorted(secs, c_sec, side='right')) - 1 if len(secs) else -1
        if idx >= 0:
            close_p = float(cs[idx])
            on_rng = float(run_h[idx] - run_l[idx])
            on_rng_adr = float(on_rng / adr20) if has_adr else np.nan
            vtot = float(cum_v[idx])
            if vtot > 0 and np.isfinite(ew_sig) and ew_sig > 0:
                vwap = float(cum_cv[idx] / vtot)
                u60 = close_p * ew_sig * math.sqrt(60.0)
                on_vwap_dist = float((close_p - vwap) / u60) if u60 > 0 else np.nan
            else:
                on_vwap_dist = np.nan
            if has_va:
                va_pos = float((close_p - pval) / (pvah - pval))
                vs_va = 1.0 if close_p > pvah else (-1.0 if close_p < pval else 0.0)
            else:
                va_pos = np.nan
                vs_va = np.nan
        else:
            close_p = np.nan
            on_rng_adr = np.nan
            on_vwap_dist = np.nan
            va_pos = np.nan
            vs_va = np.nan

        rows.append({
            'date': d,
            'dec_sec': float(t),
            'seg_id': seg_id,
            'segment': seg_name,
            'close': close_p,
            'adr20': float(adr20) if np.isfinite(adr20) else np.nan,
            'on_rng_adr': on_rng_adr,
            'on_vwap_dist': on_vwap_dist,
            'va_pos': va_pos,
            'vs_va': vs_va,
            'ewma_sigma': ew_sig,
            'log_ewma_sigma': float(math.log(ew_sig)) if np.isfinite(ew_sig) and ew_sig > 0 else np.nan,
            'garch_sigma': ga_sig,
            'log_garch_sigma': float(math.log(ga_sig)) if np.isfinite(ga_sig) and ga_sig > 0 else np.nan,
            'ffd_close': float(ffd_val) if np.isfinite(ffd_val) else np.nan,
        })
    return rows


def build_globex_features(
    mn=None,
    era_to='2025-05-16',
    ffd_d=None,
    ffd_fit_end=None,
    ffd_thresh=1e-4,
    va_list=None,
    dec_secs=None,
    bad_dates=None,
    min_garch_sessions=15,
):
    """Build per-minute Globex features for all dates in mn (up to era_to).
    If ffd_d is None, fits d on training sessions (< ffd_fit_end or all sessions if specified) via select_ffd_d.
    """
    if mn is None:
        mn = load_minutes(era_to=era_to)
    elif era_to is not None:
        mn = mn[mn['date'] <= era_to].copy()
    if bad_dates is None:
        bad_dates = load_bad_dates()
    if va_list is None:
        va_list = load_prior_va_map(max_date=era_to or '2099-12-31')
    if dec_secs is None:
        dec_secs = np.arange(60, GLOBEX_END_S, 60, dtype=np.float64)  # 18:01..09:29 ET (first closed Globex bar at t=60)

    span = load_ewma_span()
    dt = F2.daily_table(mn)
    adr20_ser = (dt['rth_h'] - dt['rth_l']).shift(1).rolling(20, min_periods=15).mean()

    sessions_meta = prepare_sessions(mn, bad_dates=bad_dates)
    raw_sessions = [(d, g, c, r) for d, g, c, r, _ in sessions_meta]
    ewma_lut = compute_ewma_lut(raw_sessions, span)
    garch_lut, params_by_date = build_causal_garch_by_session(
        sessions_meta, bad_dates=bad_dates, refit_monthly=True, min_sessions=min_garch_sessions
    )

    tds = store.trading_days(sessions_meta[0][0], sessions_meta[-1][0]) if sessions_meta else []
    td_index = {d: i for i, d in enumerate(tds)}

    if ffd_d is None:
        train_sess = [s for s in sessions_meta if ffd_fit_end is None or s[0] < ffd_fit_end]
        ffd_d, _ = select_ffd_d(train_sess, thresh=ffd_thresh, bad_dates=bad_dates, td_index=td_index)

    ffd_map, seg_id_map = compute_ffd_by_session(
        sessions_meta, d_ffd=ffd_d, thresh=ffd_thresh, bad_dates=bad_dates, td_index=td_index
    )

    va_dates = [x[0] for x in va_list]
    by_date = {d: g for d, g in mn.groupby('date', sort=True)}
    all_rows = []
    for d, _, _, _, code in sessions_meta:
        vi = int(np.searchsorted(va_dates, d, side='left')) - 1
        pvah, pval, ppoc = (va_list[vi][1], va_list[vi][2], va_list[vi][3]) if vi >= 0 else (np.nan, np.nan, np.nan)
        prior_ctx = dict(
            adr20=float(adr20_ser.get(d, np.nan)),
            pvah=pvah,
            pval=pval,
            ppoc=ppoc,
        )
        rows = session_features(
            d=d,
            mb=by_date[d],
            prior_ctx=prior_ctx,
            dec_secs=dec_secs,
            ewma_entry=ewma_lut.get(d),
            span=span,
            garch_entry=garch_lut.get(d),
            garch_params=params_by_date.get(d),
            ffd_map=ffd_map,
        )
        s_idx = seg_id_map.get(d, -1)
        for row in rows:
            row['code'] = code
            row['ffd_seg'] = s_idx
        all_rows.extend(rows)
    df = pd.DataFrame(all_rows)
    df.attrs['ffd_d'] = ffd_d
    df.attrs['ewma_span'] = span
    return df
