"""Shared helpers for the next tests of the Statistical Edge Model (docs/STAT_MODEL_NEXT_TESTS_PREREG_20261201.md + Amendment 1, family
stat_model_next_20261201). Ledger looks (kind EXPLORE: spent data) go through scripts/msm/log_look.mjs (hr-023) BEFORE any outcome column is read.
Statistics (Amendment 1): moving-block bootstraps over the sorted trade dates (5-day blocks; T5 uses 20), centred one-sided p for "> 0";
estimators may be UNIT-weighted (e.g. each session's mean first, then the mean over sessions); halves are fixed calendar splits."""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
SM = os.path.join(ROOT, 'scratch', 'stat_model')
OUT = os.path.join(SM, 'next_tests')
FAMILY = 'stat_model_next_20261201'
PREREG = 'docs/STAT_MODEL_NEXT_TESTS_PREREG_20261201.md'
SEED = 1201
N_BOOT = 5000
BLOCK = 5


def log_look(test, label, window, tests=1, extra=None):
    """Log one EXPLORE ledger look for `test` before reading outcomes; returns the look id."""
    payload = {'family': FAMILY, 'dataWindow': window, 'kind': 'EXPLORE', 'tests': tests, 'label': f'{test}: {label}',
               'script': os.path.relpath(os.path.abspath(sys.argv[0]), ROOT), 'prereg': PREREG,
               'commit': subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True).stdout.strip()}
    if extra:
        payload.update(extra)
    r = subprocess.run(['node', os.path.join(ROOT, 'scripts', 'msm', 'log_look.mjs'), json.dumps(payload)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f'look not logged: {r.stderr}')
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def _unit_frame(values, days, units=None):
    """Rows -> one row per unit (unit mean) with its day; without units every row is its own unit."""
    d = pd.DataFrame({'v': np.asarray(values, float), 'day': pd.to_datetime(pd.Series(np.asarray(days))).dt.strftime('%Y-%m-%d').to_numpy()})
    if units is not None:
        d['u'] = np.asarray(units).astype(str)
        d = d.dropna(subset=['v']).groupby('u', sort=False).agg(v=('v', 'mean'), day=('day', 'first')).reset_index(drop=True)
    return d.dropna(subset=['v'])


def _block_index(n_days, n, block, rng):
    nb = int(np.ceil(n_days / block))
    starts = rng.integers(0, max(1, n_days - block + 1), size=(n, nb))
    return ((starts[:, :, None] + np.arange(block)).reshape(n, -1)[:, :n_days]) % n_days


def _sums(frames, day_list):
    ix = {x: i for i, x in enumerate(day_list)}
    out = []
    for f in frames:
        k = f.day.map(ix).to_numpy()
        out.append((np.bincount(k, weights=f.v.to_numpy(), minlength=len(day_list)), np.bincount(k, minlength=len(day_list)).astype(float)))
    return out


def _p_and_bounds(boots, obs):
    boots = boots[np.isfinite(boots)]
    return dict(lo90=float(np.quantile(boots, 0.10)), lo95=float(np.quantile(boots, 0.025)), hi95=float(np.quantile(boots, 0.975)),
                p=float((np.sum((boots - obs) >= obs) + 1) / (len(boots) + 1)))


def mean_ci(values, days, units=None, block=BLOCK, n=N_BOOT, seed=SEED):
    """Mean (unit-weighted if units given) with a moving-block bootstrap over sorted days; one-sided p for mean > 0."""
    f = _unit_frame(values, days, units)
    if len(f) == 0:
        return dict(n=0, mean=np.nan, p=np.nan)
    dl = np.array(sorted(f.day.unique()))
    (s, c), = _sums([f], dl)
    idx = _block_index(len(dl), n, block, np.random.default_rng(seed))
    with np.errstate(invalid='ignore', divide='ignore'):
        boots = s[idx].sum(1) / c[idx].sum(1)
    obs = float(f.v.mean())
    return dict(n=int(len(f)), days=int(len(dl)), mean=obs, **_p_and_bounds(boots, obs))


def diff_ci(a, b, block=BLOCK, n=N_BOOT, seed=SEED):
    """a, b = (values, days, units or None). mean(a) - mean(b), both unit-weighted, days resampled jointly in moving blocks; one-sided p > 0."""
    fa, fb = _unit_frame(*a), _unit_frame(*b)
    if len(fa) == 0 or len(fb) == 0:
        return dict(diff=np.nan, p=np.nan, n_a=len(fa), n_b=len(fb))
    dl = np.array(sorted(set(fa.day) | set(fb.day)))
    (sa, ca), (sb, cb) = _sums([fa, fb], dl)
    idx = _block_index(len(dl), n, block, np.random.default_rng(seed))
    with np.errstate(invalid='ignore', divide='ignore'):
        boots = sa[idx].sum(1) / ca[idx].sum(1) - sb[idx].sum(1) / cb[idx].sum(1)
    obs = float(fa.v.mean() - fb.v.mean())
    return dict(diff=obs, n_a=int(len(fa)), n_b=int(len(fb)), mean_a=float(fa.v.mean()), mean_b=float(fb.v.mean()), **_p_and_bounds(boots, obs))


def halves_cal(df, col, cut, date_col='trade_date', units=None):
    """Fixed calendar halves: mean (unit-weighted if `units` names a column) before `cut` and from `cut` on."""
    d = pd.to_datetime(df[date_col])
    out = {}
    for name, m in (('first', d < pd.Timestamp(cut)), ('second', d >= pd.Timestamp(cut))):
        x = df[m.to_numpy()]
        if units:
            x = x.groupby(units)[col].mean()
        else:
            x = x[col]
        out[name] = float(x.mean()) if len(x) else np.nan
        out[f'n_{name}'] = int(len(x))
    out['cut'] = cut
    return out


def top5_share(df, col, date_col='trade_date'):
    s = df.groupby(date_col)[col].sum()
    return float(s.abs().sort_values(ascending=False).head(5).sum() / s.abs().sum()) if len(s) and s.abs().sum() else np.nan


def holm(pvals, alpha=0.10):
    """Holm step-down: dict name -> (p, adjusted p, reject). A missing p (None / NaN) counts as 1 (Amendment 1, M14)."""
    clean = {k: (1.0 if v is None or not np.isfinite(v) else float(v)) for k, v in pvals.items()}
    items = sorted(clean.items(), key=lambda kv: kv[1]); m = len(items); out = {}; run = 0.0
    for i, (k, p) in enumerate(items):
        adj = min(1.0, max(run, (m - i) * p)); run = adj; out[k] = (p, adj, adj < alpha)
    return out


def write_series(mid, name, status, dates, usd_vals, note):
    """Add / replace one line of the comparison chart (dollars per 1 MNQ-equivalent at STRESS, Amendment 1 S14) in next_tests/compare_series.json."""
    p = os.path.join(OUT, 'compare_series.json')
    cur = json.load(open(p)) if os.path.exists(p) else {}
    v = np.asarray(usd_vals, float)
    wk = pd.to_datetime(pd.Series(dates)).dt.to_period('W-FRI').dt.end_time.dt.strftime('%Y-%m-%d')
    g = pd.DataFrame({'date': wk.to_numpy(), 'v': v}).groupby('date', sort=True).v.sum().cumsum()
    cur[mid] = {'id': mid, 'name': name, 'status': status, 'n': int(len(v)), 'meanUsd': round(float(v.mean()), 2) if len(v) else None,
                'totalUsd': round(float(v.sum()), 0) if len(v) else None, 'note': note,
                'weekly': [{'date': d, 'cumUsd': round(float(x), 0)} for d, x in g.items()]}
    os.makedirs(OUT, exist_ok=True)
    json.dump(cur, open(p, 'w'), indent=1)


_NQ_ADR = None


def mnq_usd_per_R(w):
    """Dollars of ONE R for a 1-MNQ trade with bracket width w x ADR20: w x NQ's 250-session median ADR20 (train_v2.adr_cost) x $2 / point.
    The comparison chart's unit for every model (Amendment 1 S14); R itself differs by model (width, instrument)."""
    global _NQ_ADR
    if _NQ_ADR is None:
        sys.path.insert(0, os.path.join(ROOT, 'scripts', 'stat_model'))
        import train_v2 as V
        _NQ_ADR = V.adr_cost(pd.read_parquet(os.path.join(SM, 'events_NQ.parquet')))
    return float(w) * _NQ_ADR * 2.0


def by_year(df, col, date_col='trade_date', units=None, group_col=None, min_n=20, n=2000, seed=SEED, block=BLOCK):
    """Addendum D (reported only): mean of `col` per test year (group_col, e.g. 'fold'; else calendar year), groups with < min_n rows (units)
    skipped, and the OLS slope of the yearly means on the year index with a moving-block bootstrap over days (Amendment-1 code review MF4).
    fading = the 90% UPPER bound of the slope is below 0."""
    d = df.copy()
    d['_g'] = d[group_col].astype(str) if group_col else pd.to_datetime(d[date_col]).dt.year.astype(str)
    d['_day'] = pd.to_datetime(d[date_col]).dt.strftime('%Y-%m-%d')
    raw_cnt = d.groupby('_g').size()                                      # min_n counts ROWS (Addendum D), before collapsing to units
    if units:
        d = d.groupby(units).agg(v=(col, 'mean'), _g=('_g', 'first'), _day=('_day', 'first')).reset_index(drop=True)
    else:
        d = d.rename(columns={col: 'v'})[['v', '_g', '_day']]
    d = d.dropna(subset=['v'])
    keep = sorted(g for g in raw_cnt[raw_cnt >= min_n].index if g in set(d._g))
    d = d[d._g.isin(keep)]
    out = dict(by_year={g: dict(mean=float(d[d._g == g].v.mean()), n=int((d._g == g).sum())) for g in keep}, years=len(keep))
    if len(keep) < 3:
        return dict(out, slope_per_year=None, fading=False, note='fewer than 3 years with >= %d rows' % min_n)
    days = np.array(sorted(d._day.unique())); di = {x: i for i, x in enumerate(days)}; gi = {g: i for i, g in enumerate(keep)}
    S = np.zeros((len(keep), len(days))); N = np.zeros_like(S)
    np.add.at(S, (d._g.map(gi).to_numpy(), d._day.map(di).to_numpy()), d.v.to_numpy()); np.add.at(N, (d._g.map(gi).to_numpy(), d._day.map(di).to_numpy()), 1)
    x = np.arange(len(keep)) - (len(keep) - 1) / 2

    def slope(s_, n_):
        with np.errstate(invalid='ignore', divide='ignore'):
            m = s_ / n_
        ok = np.isfinite(m)
        return float(np.polyfit(x[ok], m[ok], 1)[0]) if ok.sum() >= 3 else np.nan
    obs = slope(S.sum(1), N.sum(1))
    idx = _block_index(len(days), n, block, np.random.default_rng(seed))
    boots = np.array([slope(S[:, r].sum(1), N[:, r].sum(1)) for r in idx]); boots = boots[np.isfinite(boots)]
    hi90 = float(np.quantile(boots, 0.90)) if len(boots) else np.nan
    return dict(out, slope_per_year=obs, slope_hi90=hi90, slope_lo90=float(np.quantile(boots, 0.10)) if len(boots) else np.nan,
                fading=bool(np.isfinite(hi90) and hi90 < 0))


def bh_q(pvals):
    p = np.asarray(pvals, float); n = np.isfinite(p).sum(); q = np.full(len(p), np.nan)
    if n == 0:
        return q
    idx = np.where(np.isfinite(p))[0]; order = idx[np.argsort(p[idx])]
    ranked = p[order] * n / (np.arange(n) + 1)
    q[order] = np.minimum.accumulate(ranked[::-1])[::-1].clip(max=1)
    return q


def slice_table(T, col, F=None, train_end=None, date_col='trade_date', ts_col='decision_ts'):
    """Addendum E (reported only): mean / N / one-sided block p / BH q of `col` by hour, dow, week of month, month, and terciles of rv_60,
    vb_speed_5_20, rvol_60 (cut points from rows dated < train_end: causal). F = event features indexed by eid (needs an 'eid' column in T)."""
    d = T.copy()
    ts = pd.to_datetime(d[ts_col]); ts = ts.dt.tz_convert('America/New_York') if ts.dt.tz is not None else ts.dt.tz_localize('UTC').dt.tz_convert('America/New_York')
    dt = pd.to_datetime(d[date_col])
    dims = {'hour_et': ts.dt.hour.to_numpy(), 'dow': dt.dt.day_name().str.slice(0, 3).to_numpy(),
            'week_of_month': np.minimum((dt.dt.day.to_numpy() - 1) // 7 + 1, 4), 'month': dt.dt.month.to_numpy()}
    if F is not None and 'eid' in d.columns:
        Fd = F.set_index('eid').decision_ts.reindex(d.eid)
        td = pd.to_datetime(d[ts_col]); td = td.dt.tz_convert('UTC') if td.dt.tz is not None else td.dt.tz_localize('UTC')
        ok = Fd.notna().to_numpy()
        if ok.sum() == 0 or (Fd[ok].dt.tz_convert('UTC').to_numpy() != td[ok].to_numpy()).any() or ok.mean() < 0.95:
            raise ValueError('slice_table: T.eid does not match F (wrong root or variant): eid / decision_ts misaligned')
        for c in ('rv_60', 'vb_speed_5_20', 'rvol_60'):
            if c in F.columns:
                x = F.set_index('eid')[c].reindex(d.eid).to_numpy()
                ref = F[pd.to_datetime(F.trade_date) < pd.Timestamp(train_end)][c].dropna() if train_end else F[c].dropna()
                lo, hi = np.quantile(ref, [1 / 3, 2 / 3]) if len(ref) else (np.nan, np.nan)
                dims[c + '_tercile'] = np.where(np.isnan(x), 'na', np.where(x < lo, 'low', np.where(x < hi, 'mid', 'high')))
    rows = []
    for dim, v in dims.items():
        for lev in pd.unique(v):
            m = v == lev
            if m.sum() < 20:
                continue
            r = mean_ci(d[col].to_numpy()[m], d[date_col].to_numpy()[m], n=2000)
            rows.append(dict(dim=dim, level=str(lev), n=int(m.sum()), mean=r['mean'], p=r['p']))
    q = bh_q([r['p'] for r in rows])
    for r, qq in zip(rows, q):
        r['q'] = float(qq)
    return dict(cells=rows, n_cells=len(rows), expected_chance_cells_p10=round(0.10 * len(rows), 1))
