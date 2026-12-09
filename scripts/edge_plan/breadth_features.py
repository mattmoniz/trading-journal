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
VERSION = 1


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
    }
    out[f'{p}ext_net15'] = out[f'{p}ext_hi15'] - out[f'{p}ext_lo15']
    return out


def hysteresis(er, on, off):
    """ON once er >= on, stays ON until er <= off (cutoffs per day from the prior sessions' distribution). NaN in -> hold state."""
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
    d = load_minutes(sym, ['mean', 'std', 'ext_hi_n', 'ext_lo_n', 'thr_ready'])
    parts = []
    for td, g in d.groupby('trade_date', sort=True):
        f = pd.DataFrame(day_tick(g, p), index=g.index)
        parts.append(f)
    d = pd.concat([d, pd.concat(parts)], axis=1)
    for c in ('mean', 'cum', 'std'):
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
    return d.drop(columns=['mean', 'std', 'ext_hi_n', 'ext_lo_n', 'thr_ready'])


def trin_family():
    d = load_minutes('TRIN-NQ', ['last'])
    d['r_last'] = d['last']
    d['r_mean15'] = d.groupby('trade_date')['last'].transform(lambda s: s.rolling(15, min_periods=1).mean())
    d['r_kama_slope5'] = d.groupby('trade_date')['last'].transform(lambda s: pd.Series(kama(s.to_numpy()), index=s.index).diff(5))
    d['r_last_zc'] = same_clock_z(d, 'r_last')
    return d.drop(columns=['last'])


def niss_family():
    d = load_minutes('NISS-NQ', ['last', 'high', 'low'])
    g = d.groupby('trade_date')
    d['n_last'] = d['last']
    d['n_chg_open'] = d['last'] - g['last'].transform('first')
    d['n_slope15'] = g['last'].transform(lambda s: s - s.shift(15))
    hi, lo = g['high'].cummax(), g['low'].cummin()
    d['n_rangepos'] = ((d['last'] - lo) / (hi - lo)).where(hi - lo > 0, 0.5)
    d['n_chg_open_zc'] = same_clock_z(d, 'n_chg_open')
    return d.drop(columns=['last', 'high', 'low'])


def nq_family():
    """NQ's RTH move since the 09:30 open, in ADR20 units (prior 20 sessions' RTH range, shifted one session). Same contract only."""
    st = pd.read_parquet(os.path.join(SM, 'stitched_1m_NQ.parquet'), columns=['contract', 'open', 'high', 'low', 'close', 'trade_date'])
    et = st.index.tz_convert('America/New_York').tz_localize(None)
    st = st.assign(minute_et=et, clock=et.hour * 60 + et.minute)
    st['trade_date'] = pd.to_datetime(st['trade_date'])
    st = cash_rth(st).copy()
    g = st.groupby('trade_date')
    rng = (g['high'].max() - g['low'].min())
    adr = rng.rolling(20, min_periods=10).mean().shift(1)
    first_c = g['contract'].transform('first')
    st = st[st.contract == first_c]            # a mid-session roll day keeps only the opening contract (no cross-contract move)
    o = st.groupby('trade_date')['open'].transform('first')
    st['q_ret_open_adr'] = (st['close'] - o) / st['trade_date'].map(adr)
    st['q_ret_open_zc'] = same_clock_z(st.reset_index(drop=True), 'q_ret_open_adr')
    return st[['minute_et', 'trade_date', 'clock', 'q_ret_open_adr', 'q_ret_open_zc']].reset_index(drop=True)


# ---------- assembly ----------
KEY = ['minute_et', 'trade_date', 'clock']


def build(save=True):
    t = tick_family('TICK-NQ', 't_')
    y = tick_family('TICK-NYSE', 'y_')
    y = y[KEY + ['y_cum', 'y_cum_zc', 'y_cum_slope15', 'y_er30', 'y_trend_state', 'y_ext_net15', 'y_mean_zc']]
    F = t.merge(y, on=KEY, how='left').merge(trin_family(), on=KEY, how='left').merge(niss_family(), on=KEY, how='left')
    F = F.merge(nq_family(), on=KEY, how='left')
    F['d_nq_minus_niss'] = F['q_ret_open_zc'] - F['n_chg_open_zc']
    F['d_nq_minus_tick'] = F['q_ret_open_zc'] - F['t_cum_zc']
    F['d_nyse_minus_nq_tick'] = F['y_cum_zc'] - F['t_cum_zc']
    F['avail_et'] = F['minute_et'] + pd.Timedelta(minutes=1)
    F = F.sort_values('minute_et').reset_index(drop=True)
    assert F['minute_et'].is_unique, 'duplicate minutes'
    assert F['minute_et'].max() <= END and F['minute_et'].min() >= START, 'window breach'
    if save:
        F.to_parquet(OUT, index=False)
        feats = [c for c in F.columns if c not in KEY + ['avail_et']]
        man = dict(version=VERSION, rows=len(F), days=int(F.trade_date.nunique()), first=str(F.minute_et.min()), last=str(F.minute_et.max()),
                   features=feats, nan_share={c: round(float(F[c].isna().mean()), 4) for c in feats},
                   params=dict(ZWIN=ZWIN, ZMIN=ZMIN, HYS_WIN=HYS_WIN, HYS_ON_Q=HYS_ON_Q, HYS_OFF_Q=HYS_OFF_Q, kama=[10, 2, 30]))
        json.dump(man, open(os.path.join(BD, 'features_manifest.json'), 'w'), indent=1)
    return F


def asof_join(decisions_et, F=None):
    """For each decision time (naive ET), the latest feature row with avail_et <= t (cv-118). Different trade date -> NaN row."""
    F = pd.read_parquet(OUT) if F is None else F
    q = pd.DataFrame({'decision_et': pd.to_datetime(pd.Series(decisions_et)).values}).reset_index()
    j = pd.merge_asof(q.sort_values('decision_et'), F, left_on='decision_et', right_on='avail_et', direction='backward')
    same_day = j['minute_et'].dt.normalize() == j['decision_et'].dt.normalize()
    cols = [c for c in F.columns if c not in ('minute_et', 'avail_et')]
    j.loc[~same_day, cols] = np.nan
    return j.sort_values('index').drop(columns='index').reset_index(drop=True)


# ---------- checks ----------
def selftest():
    """Lookahead detector: rebuild with every input cut at a random point; features before the cut must match the full build exactly.
    The cut is applied by moving END (all loaders honour it), so the truncated build sees nothing after the cut."""
    global END
    full = build(save=False)
    rng = np.random.default_rng(20261209)
    days = sorted(full.trade_date.unique())
    cuts = [pd.Timestamp(days[i]) + pd.Timedelta(minutes=int(m)) for i, m in
            zip(rng.integers(60, len(days) - 5, 3), rng.integers(RTH0 + 20, RTH1 - 5, 3))]
    keep_end, bad = END, []
    feats = [c for c in full.columns if c not in KEY + ['avail_et']]
    for cut in cuts:
        END = cut
        part = build(save=False)
        END = keep_end
        a = full[full.minute_et <= cut].set_index('minute_et')[feats]
        b = part.set_index('minute_et')[feats].reindex(a.index)
        diff = ~(np.isclose(a.to_numpy(float), b.to_numpy(float), equal_nan=True, rtol=1e-9, atol=1e-9))
        nbad = diff.any(axis=0)
        print(f'cut {cut}: rows {len(a)}, features differing {int(nbad.sum())}', [f for f, x in zip(feats, nbad) if x][:8])
        if nbad.any():
            bad.append(str(cut))
    # unit checks of the pure helpers
    assert np.allclose(eff_ratio(np.arange(40.0), 10)[10:], 1.0), 'ER of a straight line must be 1'
    zig = np.tile([0.0, 1.0], 20)
    assert np.all(eff_ratio(zig, 10)[10:] < 0.11), 'ER of a zig-zag must be ~0'
    assert list(hysteresis(np.array([0.1, 0.7, 0.55, 0.45, 0.65, 0.2]), 0.6, 0.5)) == [0, 1, 1, 0, 1, 0], 'hysteresis'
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
