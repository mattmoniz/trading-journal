"""Breadth feature library (docs/BREADTH_HISTORY_PLAN_20261208.md, Step 1; Amendment 1 = Hydrogen J269).

OUTCOME-BLIND: reads the Step 0 breadth minute files (scratch/breadth/minutes_*.parquet, built by breadth_minutes.py) and NQ's stitched
1-minute bars (for the cap-vs-breadth dispersion features only); reads no forward return, label or trade, so it logs no look (hr-023).
Window: 2016-10-03 .. 2025-05-16 (plan rules; the held-back months after 2025-05-16 are never read: every input is cut at END).

ONE implementation (hr-022): research joins and any later live reader call `day_features()` / `build()` here, never a copy.

Causality (cv-118): a minute row is stamped at its START. The feature row for minute m uses breadth data through the end of m, so it is
known at m + 1 min (`avail_et`). A decision at time t may use only rows with avail_et <= t: use `asof_join()`. Every reference
distribution (same-clock z, hysteresis cutoffs) uses PRIOR sessions only (shifted one session; hr-003, no static thresholds).
`selftest` re-builds on data truncated at random cut points and demands identical features before each cut (a lookahead detector).

Feature families (prefix = source):
  t_  TICK-NQ   minute mean, its same-clock z, cumulative TICK since 09:30 (+ z, 15-min slope), KAMA(10,2,30) of cumulative TICK and its
                5-min slope, efficiency ratio (trend vs chop) over 10 / 30 min, a hysteresis trend state on ER30 with rolling cutoffs,
                15-min counts of extreme prints (Step 0's causal thresholds), within-minute agitation (std) z.
  y_  TICK-NYSE same core set (broad market).
  r_  TRIN-NQ   (already log-clipped per record in Step 0) last, same-clock z, 15-min mean, KAMA slope.
  n_  NISS-NQ   advance-decline: change since the open (+ z), 15-min slope, position in the day's range so far.
  d_  dispersion: NQ's move since the RTH open (in ADR20) as a same-clock z, minus NISS's / cumulative TICK's same-clock z
                (cap-weighted price vs equal-weight breadth; J269: never called index arbitrage); NYSE-minus-Nasdaq cumulative TICK z.
Usage: scratch/.venv/bin/python -I -W ignore scripts/edge_plan/breadth_features.py build | selftest | describe
"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
BD = os.path.join(REPO, 'scratch', 'breadth')
SM = os.path.join(REPO, 'scratch', 'stat_model')
OUT = os.path.join(BD, 'features_minute.parquet')
START = pd.Timestamp('2016-10-03')
END = pd.Timestamp('2025-05-16 23:59:59')
RTH0, RTH1 = 570, 960            # 09:30 .. 15:59 minute starts
ZWIN, ZMIN = 20, 10              # same-clock reference: prior 20 sessions, at least 10 (NaN-tolerant after half days, cv-134)
HYS_WIN = 20                     # hysteresis cutoffs: prior 20 sessions' ER30 distribution
HYS_ON_Q, HYS_OFF_Q = 0.70, 0.50  # quantiles of that ROLLING distribution (the cutoff values move with it; hr-003)
EPS = 1e-9
VERSION = 3   # v2 = J270 fixes (model group, sweeps, dispersion, roll-filter order, asof cap, selftest); v3 = TRIN-NYSE, NISS-NASDAQ slope / range position, scan combinations
# Deep scan (row 407) reading lists. SIGNED: positive = bullish breadth (TRIN is the other way round; the scan is two-sided).
SCAN_SIGNED = ['t_mean_zc', 't_cum_zc', 't_cum_slope15', 't_cum_slope15_zc', 't_kama_slope5', 't_ext_net15', 't_ext_run_net15', 't_er30_signed',
               'y_cum_zc', 'y_mean_zc', 'y_ext_net15', 'y_er30_signed',
               'r_mean15', 'r_kama_slope5', 'r_last_zc', 'ry_mean15', 'ry_last_zc',
               'n_chg_open_zc', 'n_slope15', 'n_slope15_zc', 'n_last', 'n_rangepos_c', 'nn_chg_open_zc', 'nn_slope15_zc', 'nn_rangepos_c',
               'd_nq_minus_niss', 'd_nq_minus_tick', 'd_nyse_minus_nq_tick', 'd_nq15_minus_niss15', 'd_nq15_minus_tick15', 'd_ndx_minus_nasdaq_ad']
SCAN_UNSIGNED = ['t_er10', 't_er30', 'y_er30', 't_std_zc', 't_ext_tot15', 't_ext_run_max15']
ASOF_MAX_STALE_MIN = 3   # asof_join: a breadth row older than this (feed gap) is treated as missing, not carried forward
# The candidate GROUP for question 6 (J270 1-2): breadth only (NQ-only q_* columns stay out except inside d_* dispersion), no raw
# non-stationary levels (t_cum, t_kama, y_cum, y_cum_slope15), no exact or near duplicates (t_ext_net15, r_last, t_trend_state /
# y_trend_state kept OUT of the model because they are step functions of er30, n_chg_open / t_mean kept only as their same-clock z).
# Implied up/down volume from NISS + TRIN (J270 3c) is NOT built: it needs the issue count per date, which Sierra does not give us.
MODEL_GROUP = ['t_mean_zc', 't_cum_zc', 't_cum_slope15', 't_cum_slope15_zc', 't_kama_slope5', 't_er10', 't_er30', 't_ext_hi15', 't_ext_lo15',
               't_ext_hi_run15', 't_ext_lo_run15', 't_std_zc',
               'y_cum_zc', 'y_er30', 'y_ext_net15', 'y_mean_zc',
               'r_mean15', 'r_kama_slope5', 'r_last_zc',
               'n_chg_open_zc', 'n_slope15', 'n_slope15_zc', 'n_rangepos', 'n_last',
               'd_nq_minus_niss', 'd_nq_minus_tick', 'd_nyse_minus_nq_tick', 'd_nq15_minus_niss15', 'd_nq15_minus_tick15', 'd_ndx_minus_nasdaq_ad']


# ---------- generic helpers (all within-day or prior-session only) ----------
def kama(x, n=10, fast=2, slow=30):
    """Kaufman adaptive moving average of one day's series (numpy, NaN-safe start)."""
    x = np.asarray(x, float)
    out = np.full(len(x), np.nan)
    fc, sc = 2.0 / (fast + 1), 2.0 / (slow + 1)
    prev = np.nan
    for i in range(len(x)):
        if np.isnan(x[i]):
            out[i] = prev
            continue
        if np.isnan(prev):
            prev = x[i]
        elif i >= n and not np.isnan(x[i - n]):
            change = abs(x[i] - x[i - n])
            vol = np.nansum(np.abs(np.diff(x[i - n:i + 1])))
            er = change / vol if vol > EPS else 0.0
            a = (er * (fc - sc) + sc) ** 2
            prev = prev + a * (x[i] - prev)
        out[i] = prev
    return out


def eff_ratio(x, n):
    """|x_t - x_{t-n}| / sum |dx| over the same n steps: 1 = straight line, 0 = pure chop. Within one day."""
    s = pd.Series(np.asarray(x, float))
    num = (s - s.shift(n)).abs()
    den = s.diff().abs().rolling(n, min_periods=n).sum()
    return (num / (den + EPS)).where(den > EPS, 0.0).where(num.notna()).to_numpy()


def same_clock_z(df, col):
    """Robust z of df[col] vs the same clock minute over the PRIOR ZWIN sessions (median / 1.4826*MAD; shift one session)."""
    pv = df.pivot_table(index='trade_date', columns='clock', values=col, aggfunc='first')
    med = pv.rolling(ZWIN, min_periods=ZMIN).median().shift(1)
    # MAD of the prior window: median over the window of |x - window median|. Computed explicitly per session to stay causal.
    arr = pv.to_numpy(float)
    madv = np.full_like(arr, np.nan)
    for i in range(1, len(arr)):
        w = arr[max(0, i - ZWIN):i]
        ok = (~np.isnan(w)).sum(axis=0) >= ZMIN
        if not ok.any():
            continue
        m = np.nanmedian(w[:, ok], axis=0)
        madv[i, ok] = np.nanmedian(np.abs(w[:, ok] - m), axis=0)
    mad = pd.DataFrame(madv, index=pv.index, columns=pv.columns)
    z = (pv - med) / (1.4826 * mad + EPS)
    zz = z.stack().rename('_z').reset_index()
    j = df[['trade_date', 'clock']].merge(zz, on=['trade_date', 'clock'], how='left')['_z'].to_numpy()
    return j


_CLOSE = None


def session_close_clock():
    """NYSE cash session close (ET minute of day) per date from exchange_calendars XNYS: 960 normally, 780 on early-close days.
    Breadth keeps printing near-frozen values after a 13:00 close (seen 2024-12-24 etc.), so those minutes are dropped; dates that are
    not cash sessions are dropped too."""
    global _CLOSE
    if _CLOSE is None:
        import exchange_calendars as xc
        s = xc.get_calendar('XNYS').schedule.loc[str(START.date()):str(END.date())]
        cl = s['close'].dt.tz_convert('America/New_York')
        _CLOSE = pd.Series((cl.dt.hour * 60 + cl.dt.minute).to_numpy(), index=pd.to_datetime(s.index.date))
    return _CLOSE


def cash_rth(d):
    """Keep window + cash-session minutes only (RTH0 .. that date's close)."""
    close = d['trade_date'].map(session_close_clock())
    return d[(d.minute_et >= START) & (d.minute_et <= END) & (d.clock >= RTH0) & (d.clock < RTH1) & (d.clock < close)]


def load_minutes(sym, cols):
    d = pd.read_parquet(os.path.join(BD, f'minutes_{sym}.parquet'), columns=['minute_et', 'trade_date', 'clock'] + cols)
    d = cash_rth(d)
    return d.sort_values('minute_et').reset_index(drop=True)


# ---------- per-day features (pure functions of one day's rows; shared with any later live reader) ----------
def day_tick(g, p):
    """g = one RTH day of a TICK minute frame (sorted). Returns within-day features with prefix p."""
    cum = g['mean'].cumsum().to_numpy()
    k = kama(cum)
    er30 = eff_ratio(cum, 30)
    out = {
        f'{p}mean': g['mean'].to_numpy(),
        f'{p}cum': cum,
        f'{p}cum_slope15': cum - pd.Series(cum).shift(15).to_numpy(),
        f'{p}kama': k,
        f'{p}kama_slope5': k - pd.Series(k).shift(5).to_numpy(),
        f'{p}er10': eff_ratio(cum, 10),
        f'{p}er30': er30,
        f'{p}ext_hi15': g['ext_hi_n'].rolling(15, min_periods=1).sum().to_numpy(),
        f'{p}ext_lo15': g['ext_lo_n'].rolling(15, min_periods=1).sum().to_numpy(),
        f'{p}std': g['std'].to_numpy(),
        f'{p}ext_hi_run15': g['ext_hi_run'].rolling(15, min_periods=1).max().to_numpy(),   # longest extreme sweep (s) in the last 15 min
        f'{p}ext_lo_run15': g['ext_lo_run'].rolling(15, min_periods=1).max().to_numpy(),
    }
    out[f'{p}ext_net15'] = out[f'{p}ext_hi15'] - out[f'{p}ext_lo15']
    return out


def hysteresis(er, on, off):
    """ON once er >= on, stays ON until er <= off (cutoffs per day from the prior sessions' distribution). NaN in -> hold state."""
    if np.isnan(on):
        return np.full(len(er), np.nan)          # warm-up: no prior distribution yet -> unknown, not 'off' (J270)
    st, s = np.zeros(len(er)), 0.0
    for i, v in enumerate(er):
        if not np.isnan(v) and not np.isnan(on):
            if s == 0.0 and v >= on:
                s = 1.0
            elif s == 1.0 and v <= off:
                s = 0.0
        st[i] = s
    return st


def tick_family(sym, p):
    d = load_minutes(sym, ['mean', 'std', 'ext_hi_n', 'ext_lo_n', 'ext_hi_run', 'ext_lo_run', 'thr_ready'])
    parts = []
    for td, g in d.groupby('trade_date', sort=True):
        f = pd.DataFrame(day_tick(g, p), index=g.index)
        parts.append(f)
    d = pd.concat([d, pd.concat(parts)], axis=1)
    for c in ('mean', 'cum', 'std', 'cum_slope15'):
        d[f'{p}{c}_zc'] = same_clock_z(d, f'{p}{c}')
    # hysteresis cutoffs: quantiles of ER30 over all RTH minutes of the PRIOR HYS_WIN sessions
    q = d.groupby('trade_date')[f'{p}er30'].agg(list)
    on, off = {}, {}
    dates = list(q.index)
    for i, td in enumerate(dates):
        prior = [v for lst in q.iloc[max(0, i - HYS_WIN):i] for v in lst if v == v]
        if i >= ZMIN and prior:
            on[td], off[td] = np.quantile(prior, HYS_ON_Q), np.quantile(prior, HYS_OFF_Q)
        else:
            on[td] = off[td] = np.nan
    st = []
    for td, g in d.groupby('trade_date', sort=True):
        st.append(pd.Series(hysteresis(g[f'{p}er30'].to_numpy(), on[td], off[td]), index=g.index))
    d[f'{p}trend_state'] = pd.concat(st)
    return d.drop(columns=['mean', 'std', 'ext_hi_n', 'ext_lo_n', 'ext_hi_run', 'ext_lo_run', 'thr_ready'])


def trin_family(sym='TRIN-NQ', p='r_'):
    """TRIN (log-clipped per record in Step 0): high = volume concentrated in falling stocks. TRIN-NQ = Nasdaq-100, TRIN-NYSE = NYSE."""
    d = load_minutes(sym, ['last'])
    d[f'{p}last'] = d['last']
    d[f'{p}mean15'] = d.groupby('trade_date')['last'].transform(lambda s: s.rolling(15, min_periods=1).mean())
    d[f'{p}kama_slope5'] = d.groupby('trade_date')['last'].transform(lambda s: pd.Series(kama(s.to_numpy()), index=s.index).diff(5))
    d[f'{p}last_zc'] = same_clock_z(d, f'{p}last')
    return d.drop(columns=['last'])


def niss_family(sym='NISS-NQ', p='n_'):
    """Advance-decline. NISS-NQ = Nasdaq-100 members; NISS-NASDAQ = all Nasdaq issues (~3,000), used only through its z (scale differs)."""
    d = load_minutes(sym, ['last', 'high', 'low'])
    g = d.groupby('trade_date')
    d[f'{p}last'] = d['last']
    d[f'{p}chg_open'] = d['last'] - g['last'].transform('first')
    d[f'{p}slope15'] = g['last'].transform(lambda s: s - s.shift(15))
    hi, lo = g['high'].cummax(), g['low'].cummin()
    d[f'{p}rangepos'] = ((d['last'] - lo) / (hi - lo)).where(hi - lo > 0, 0.5)
    d[f'{p}chg_open_zc'] = same_clock_z(d, f'{p}chg_open')
    d[f'{p}slope15_zc'] = same_clock_z(d, f'{p}slope15')
    return d.drop(columns=['last', 'high', 'low'])


def nq_family():
    """NQ's RTH move since the 09:30 open, in ADR20 units (prior 20 sessions' RTH range, shifted one session). Same contract only."""
    st = pd.read_parquet(os.path.join(SM, 'stitched_1m_NQ.parquet'), columns=['contract', 'open', 'high', 'low', 'close', 'trade_date'])
    et = st.index.tz_convert('America/New_York').tz_localize(None)
    st = st.assign(minute_et=et, clock=et.hour * 60 + et.minute)
    st['trade_date'] = pd.to_datetime(st['trade_date'])
    st = cash_rth(st).copy()
    first_c = st.groupby('trade_date')['contract'].transform('first')
    st = st[st.contract == first_c].copy()     # a mid-session roll day keeps only the opening contract (none in the window; J270 4)
    g = st.groupby('trade_date')
    rng = (g['high'].max() - g['low'].min())
    adr = rng.rolling(20, min_periods=10).mean().shift(1)
    a = st['trade_date'].map(adr)
    o = g['open'].transform('first')
    st['q_ret_open_adr'] = (st['close'] - o) / a
    st['q_ret15_adr'] = g['close'].transform(lambda s: s - s.shift(15)) / a
    st = st.reset_index(drop=True)
    st['q_ret_open_zc'] = same_clock_z(st, 'q_ret_open_adr')
    st['q_ret15_zc'] = same_clock_z(st, 'q_ret15_adr')
    return st[['minute_et', 'trade_date', 'clock', 'q_ret_open_adr', 'q_ret15_adr', 'q_ret_open_zc', 'q_ret15_zc']]


# ---------- assembly ----------
KEY = ['minute_et', 'trade_date', 'clock']


def build(save=True):
    t = tick_family('TICK-NQ', 't_')
    y = tick_family('TICK-NYSE', 'y_')
    y = y[KEY + ['y_cum', 'y_cum_zc', 'y_cum_slope15', 'y_er30', 'y_trend_state', 'y_ext_net15', 'y_mean_zc']]
    F = t.merge(y, on=KEY, how='left').merge(trin_family(), on=KEY, how='left').merge(niss_family(), on=KEY, how='left')
    nn = niss_family('NISS-NASDAQ', 'nn_')[KEY + ['nn_chg_open_zc', 'nn_slope15_zc', 'nn_rangepos']]
    ry = trin_family('TRIN-NYSE', 'ry_')[KEY + ['ry_mean15', 'ry_last_zc']]
    F = F.merge(nn, on=KEY, how='left').merge(ry, on=KEY, how='left').merge(nq_family(), on=KEY, how='left')
    # v3 (deep scan, row 407): simple combinations kept HERE so research and any live reader share them (hr-022)
    F['t_ext_run_net15'] = F['t_ext_hi_run15'] - F['t_ext_lo_run15']
    F['t_ext_run_max15'] = F[['t_ext_hi_run15', 't_ext_lo_run15']].max(axis=1)
    F['t_ext_tot15'] = F['t_ext_hi15'] + F['t_ext_lo15']
    F['n_rangepos_c'] = F['n_rangepos'] - 0.5
    F['nn_rangepos_c'] = F['nn_rangepos'] - 0.5
    F['t_er30_signed'] = F['t_er30'] * np.sign(F['t_cum_slope15'])
    F['y_er30_signed'] = F['y_er30'] * np.sign(F['y_cum_slope15'])
    F['d_nq_minus_niss'] = F['q_ret_open_zc'] - F['n_chg_open_zc']
    F['d_nq15_minus_niss15'] = F['q_ret15_zc'] - F['n_slope15_zc']        # short-horizon divergence (J270 3b)
    F['d_nq15_minus_tick15'] = F['q_ret15_zc'] - F['t_cum_slope15_zc']
    F['d_ndx_minus_nasdaq_ad'] = F['n_chg_open_zc'] - F['nn_chg_open_zc']  # top-100 vs all Nasdaq issues (J270 3a)
    F['d_nq_minus_tick'] = F['q_ret_open_zc'] - F['t_cum_zc']
    F['d_nyse_minus_nq_tick'] = F['y_cum_zc'] - F['t_cum_zc']
    F['avail_et'] = F['minute_et'] + pd.Timedelta(minutes=1)
    F = F.sort_values('minute_et').reset_index(drop=True)
    assert F['minute_et'].is_unique, 'duplicate minutes'
    assert F['minute_et'].max() <= END and F['minute_et'].min() >= START, 'window breach'
    if save:
        F.to_parquet(OUT, index=False)
        feats = [c for c in F.columns if c not in KEY + ['avail_et']]
        man = dict(version=VERSION, model_group=MODEL_GROUP, rows=len(F), days=int(F.trade_date.nunique()), first=str(F.minute_et.min()), last=str(F.minute_et.max()),
                   features=feats, nan_share={c: round(float(F[c].isna().mean()), 4) for c in feats},
                   params=dict(ZWIN=ZWIN, ZMIN=ZMIN, HYS_WIN=HYS_WIN, HYS_ON_Q=HYS_ON_Q, HYS_OFF_Q=HYS_OFF_Q, kama=[10, 2, 30]))
        json.dump(man, open(os.path.join(BD, 'features_manifest.json'), 'w'), indent=1)
    return F


def asof_join(decisions_et, F=None):
    """For each decision time (naive ET), the latest feature row with avail_et <= t (cv-118). Different trade date -> NaN row."""
    F = pd.read_parquet(OUT) if F is None else F
    t = pd.to_datetime(pd.Series(decisions_et))
    if t.dt.tz is not None:                                   # tz-aware (e.g. UTC decision_ts) -> naive ET (J270 4)
        t = t.dt.tz_convert('America/New_York').dt.tz_localize(None)
    q = pd.DataFrame({'decision_et': t.astype('datetime64[us]').values}).reset_index()
    Fj = F.assign(avail_et=F['avail_et'].astype('datetime64[us]'))
    j = pd.merge_asof(q.sort_values('decision_et'), Fj, left_on='decision_et', right_on='avail_et', direction='backward')
    same_day = (j['minute_et'].dt.normalize() == j['decision_et'].dt.normalize()) & \
               (j['decision_et'] - j['avail_et'] <= pd.Timedelta(minutes=ASOF_MAX_STALE_MIN))
    cols = [c for c in F.columns if c not in ('minute_et', 'avail_et')]
    j.loc[~same_day, cols] = np.nan
    return j.sort_values('index').drop(columns='index').reset_index(drop=True)


# ---------- checks ----------
def selftest():
    """Lookahead detector: rebuild with every input cut at a random point; features before the cut must match the full build exactly.
    The cut is applied by moving END (all loaders honour it), so the truncated build sees nothing after the cut."""
    global END, _CLOSE
    full = build(save=False)
    rng = np.random.default_rng(20261209)
    days = sorted(full.trade_date.unique())
    cuts = [pd.Timestamp(days[i]) + pd.Timedelta(minutes=int(m)) for i, m in
            zip(rng.integers(60, len(days) - 5, 2), rng.integers(RTH0 + 20, RTH1 - 5, 2))]
    cuts += [pd.Timestamp(days[400]) + pd.Timedelta(minutes=575),        # 09:35 (J270 5)
             pd.Timestamp(days[900]) + pd.Timedelta(minutes=958),        # 15:58
             pd.Timestamp('2024-12-24') + pd.Timedelta(minutes=760)]     # a half day, 12:40
    keep_end, bad = END, []
    feats = [c for c in full.columns if c not in KEY + ['avail_et']]
    for cut in cuts:
        END, _CLOSE = cut, None
        try:
            part = build(save=False)
        finally:
            END, _CLOSE = keep_end, None
        a = full[full.minute_et <= cut].set_index('minute_et')[feats]
        b = part.set_index('minute_et')[feats].reindex(a.index)
        diff = ~(np.isclose(a.to_numpy(float), b.to_numpy(float), equal_nan=True, rtol=1e-9, atol=1e-9))
        nbad = diff.any(axis=0)
        print(f'cut {cut}: rows {len(a)}, features differing {int(nbad.sum())}', [f for f, x in zip(feats, nbad) if x][:8])
        if nbad.any():
            bad.append(str(cut))
    # asof_join: a decision at 10:00:30 gets the 09:59 row (known 10:00), never the 10:00 row; 09:30:20 gets nothing; UTC input works
    d0 = pd.Timestamp(days[500])
    probe = [d0 + pd.Timedelta(minutes=600, seconds=30), d0 + pd.Timedelta(minutes=570, seconds=20)]
    j = asof_join(probe, full)
    assert j.loc[0, 'clock'] == 599 and np.isnan(j.loc[1, 'clock']), 'asof_join timing'
    ju = asof_join(pd.Series(probe).dt.tz_localize('America/New_York').dt.tz_convert('UTC'), full)
    assert ju.loc[0, 'clock'] == 599, 'asof_join utc'
    assert set(MODEL_GROUP + SCAN_SIGNED + SCAN_UNSIGNED) <= set(full.columns), f'group column missing {sorted(set(MODEL_GROUP + SCAN_SIGNED + SCAN_UNSIGNED) - set(full.columns))}'
    # unit checks of the pure helpers
    assert np.allclose(eff_ratio(np.arange(40.0), 10)[10:], 1.0), 'ER of a straight line must be 1'
    zig = np.tile([0.0, 1.0], 20)
    assert np.all(eff_ratio(zig, 10)[10:] < 0.11), 'ER of a zig-zag must be ~0'
    assert list(hysteresis(np.array([0.1, 0.7, 0.55, 0.45, 0.65, 0.2]), 0.6, 0.5)) == [0, 1, 1, 0, 1, 0], 'hysteresis'
    assert np.isnan(hysteresis(np.array([0.9]), np.nan, np.nan)).all(), 'hysteresis warm-up must be NaN'
    k = kama(np.r_[np.zeros(15), np.ones(15) * 10])
    assert k[-1] > 9 and k[14] == 0.0, 'kama'
    res = dict(cuts=[str(c) for c in cuts], lookahead_fail=bad, ok=not bad)
    json.dump(res, open(os.path.join(BD, 'features_selftest.json'), 'w'), indent=1)
    print('SELFTEST', 'PASS' if not bad else f'FAIL {bad}')
    return not bad


def describe():
    F = pd.read_parquet(OUT)
    feats = [c for c in F.columns if c not in KEY + ['avail_et']]
    print(F[feats].describe(percentiles=[0.05, 0.5, 0.95]).T.round(3).to_string())


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'build':
        F = build()
        print('built', len(F), 'rows', F.trade_date.nunique(), 'days ->', OUT)
    elif cmd == 'selftest':
        sys.exit(0 if selftest() else 1)
    elif cmd == 'describe':
        describe()
    else:
        print('commands: build | selftest | describe')
