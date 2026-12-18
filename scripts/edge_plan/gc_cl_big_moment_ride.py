#!/usr/bin/env python3
"""Row 679 (docs/GC_CL_BIG_MOMENT_RIDE_PREREG_20261217.md): gold and crude, get in on the day's BIG moment and ride it to the pit close.
Stages: selftest (synthetic only) | counts (no outcome) | run --look N (discovery 2011-03-01..2018-12-31) | confirm --look N (2019-01-01..2025-05-16, PASS / LEAN markets only).
Causal: the reading after bar t-1 closes uses closes of bars t-6 .. t-1 only (bars stamped at their START, cv-118); entry at bar t's open; thresholds use prior sessions only.
Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/gc_cl_big_moment_ride.py <stage> [--look N]"""
import json
import os
import sys

import numpy as np
import pandas as pd

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(REPO, 'scripts', 'quant'))
import validate as QV  # noqa: E402

OUT = os.path.join(REPO, 'scratch', 'edge_plan', 'gc_cl_big_moment_ride')
DATA = os.path.join(REPO, 'scratch', 'stat_model')
SPEC = {'GC': dict(tick=0.1, open=500, close=810, cost=0.36, usd=10.0), 'CL': dict(tick=0.01, open=540, close=870, cost=0.03, usd=100.0)}
WIN = {'run': ('2011-03-01', '2018-12-31'), 'confirm': ('2019-01-01', '2025-05-16')}
HALF = pd.Timestamp('2015-01-01')
LOOKBACK, LAG, LAST_GAP, Q_BIG, Q_LO, Q_HI, ADR_N, ADR_MIN, MINQ = 5, 1, 30, 0.80, 0.40, 0.60, 20, 15, 40
HELD_BACK = pd.Timestamp('2025-05-17')


def load(root, a, b):
    """Pit-hours grid: days x minutes arrays o h l c (tick-snapped), days, contract per day. Reads trade dates from a minus a 120-day warm-up to b; nothing on or after 2025-05-17."""
    s = SPEC[root]; lo = pd.Timestamp(a) - pd.Timedelta(days=130); hi = pd.Timestamp(b); assert hi < HELD_BACK
    d = pd.read_parquet(os.path.join(DATA, f'stitched_1m_{root}.parquet'), columns=['contract', 'open', 'high', 'low', 'close', 'trade_date'], filters=[('trade_date', '>=', lo), ('trade_date', '<=', hi)])
    assert pd.to_datetime(d.trade_date).max() <= hi
    ts = pd.DatetimeIndex(d.index); ts = (ts.tz_localize('UTC') if ts.tz is None else ts.tz_convert('UTC')).tz_convert('America/New_York')
    m = np.asarray(ts.hour * 60 + ts.minute); keep = (m >= s['open']) & (m < s['close'])
    d = d[keep].assign(et=m[keep], td=pd.to_datetime(d.trade_date[keep]).to_numpy())
    n = s['close'] - s['open']; days = np.sort(d.td.unique()); di = {x: i for i, x in enumerate(days)}
    nc = d.groupby('td').contract.nunique(); mixed = set(nc[nc > 1].index)
    A = {c: np.full((len(days), n), np.nan) for c in ('open', 'high', 'low', 'close')}
    r = np.array([di[x] for x in d.td.to_numpy()]); col = d.et.to_numpy() - s['open']
    for c in A: A[c][r, col] = np.rint(d[c].to_numpy(float) / s['tick']) * s['tick']
    ok = np.array([x not in mixed for x in days]) & (np.isfinite(A['close']).sum(1) >= n - 30)
    return dict(days=pd.DatetimeIndex(days), ok=ok, **A)


def readings(g):
    """z[d, t] = (close[t-1] - close[t-1-LOOKBACK]) / ADR20[d] for decision bars t with t >= LOOKBACK + 1 and t <= n - LAST_GAP; ADR20 = mean pit high-low of the prior 20 ok sessions."""
    o, h, l, c = g['open'], g['high'], g['low'], g['close']; nd, n = c.shape
    rng = np.nanmax(h, 1) - np.nanmin(l, 1); rng[~g['ok']] = np.nan
    adr = pd.Series(rng).shift(1).rolling(ADR_N, min_periods=ADR_MIN).mean().to_numpy()   # NaN days (not ok) are skipped by min_periods counting
    z = np.full((nd, n), np.nan); t = np.arange(LOOKBACK + 1, n - LAST_GAP + 1)
    z[:, t] = (c[:, t - 1] - c[:, t - 1 - LOOKBACK]) / adr[:, None]
    z[~g['ok']] = np.nan
    dm = np.nanmax(np.abs(z), 1); dm[~np.isfinite(dm)] = np.nan
    S = pd.Series(dm).shift(1).rolling(60, min_periods=MINQ)
    return z, adr, dict(big=S.quantile(Q_BIG).to_numpy(), lo=S.quantile(Q_LO).to_numpy(), hi=S.quantile(Q_HI).to_numpy())


def events(g, z, q):
    """First big moment per day (|z| > q.big); on days without one, the control: first reading with q.lo <= |z| <= q.hi."""
    rows = []
    for d in range(len(g['days'])):
        if not g['ok'][d] or not np.isfinite(q['big'][d]): continue
        az = np.abs(z[d]); fin = np.isfinite(az)
        hit = np.flatnonzero(fin & (az > q['big'][d]))
        if len(hit): rows.append((d, int(hit[0]), 'BIG')); continue
        ctl = np.flatnonzero(fin & (az >= q['lo'][d]) & (az <= q['hi'][d]))
        if len(ctl): rows.append((d, int(ctl[0]), 'CONTROL'))
    return rows


def walk(o, l, h, c, t, side, stop, use_stop=True):
    """Entry = open of bar t. Long: first bar j >= t with low <= stop exits at min(stop, open[j]) (cv-030); short mirrored. Else the close of the last finished bar."""
    e = o[t]
    if not np.isfinite(e): return None
    for j in range(t, len(c)):
        if not np.isfinite(o[j]): continue
        if use_stop and ((side > 0 and l[j] <= stop) or (side < 0 and h[j] >= stop)):
            return e, (min(stop, o[j]) if side > 0 else max(stop, o[j])), 'stop', j
    last = np.flatnonzero(np.isfinite(c))[-1]; return e, c[last], 'close', int(last)


def trades(root, g, z, adr, q, a, b):
    s = SPEC[root]; rows = []
    for d, t, kind in events(g, z, q):
        day = g['days'][d]
        if not (pd.Timestamp(a) <= day <= pd.Timestamp(b)): continue
        o, h, l, c = (g[x][d] for x in ('open', 'high', 'low', 'close')); side = int(np.sign(z[d, t]))
        if side == 0: continue
        stop = c[t - 1 - LOOKBACK]; w = walk(o, l, h, c, t, side, stop); w2 = walk(o, l, h, c, t, side, stop, False)
        if w is None: continue
        e, x, how, j = w
        rows.append(dict(trade_date=day, kind=kind, side=side, et_min=s['open'] + t, dow=day.dayofweek, z=float(z[d, t]), adr=float(adr[d]), entry=e, exit=x, how=how,
                         pts=side * (x - e), pts_hold=side * (w2[1] - e)))
    T = pd.DataFrame(rows)
    if len(T): T['r'] = (T.pts - s['cost']) / T.adr; T['r_hold'] = (T.pts_hold - s['cost']) / T.adr; T['usd'] = (T.pts - s['cost']) * s['usd']
    return T


def summ(T, col='r'):
    if len(T) < 10: return dict(n=int(len(T)), mean=float(T[col].mean()) if len(T) else None)
    T = T.sort_values('trade_date'); x = T[col].to_numpy(float); h1 = (T.trade_date < HALF).to_numpy(); yr = T.trade_date.dt.year.to_numpy()
    return dict(n=int(len(x)), mean=float(x.mean()), p=QV.stationary_boot_p(x), ci90=QV.block_ci(x), halves=[float(x[h1].mean()) if h1.any() else None, float(x[~h1].mean()) if (~h1).any() else None],
                usd=float(T.usd.mean()) if col == 'r' else None, stop_share=float((T.how == 'stop').mean()), long=[int((T.side > 0).sum()), float(x[T.side.to_numpy() > 0].mean()) if (T.side > 0).any() else None],
                short=[int((T.side < 0).sum()), float(x[T.side.to_numpy() < 0].mean()) if (T.side < 0).any() else None], by_year={str(y): [int((yr == y).sum()), round(float(x[yr == y].mean()), 4)] for y in sorted(set(yr))})


def market(root, stage):
    a, b = WIN[stage]; g = load(root, a, b); z, adr, q = readings(g); T = trades(root, g, z, adr, q, a, b); return g, T


def counts():
    """No outcome: days, moments, control days, minute-of-day spread, per year (events only; no bar after an entry is read)."""
    res = {}
    for root in SPEC:
        a, b = WIN['run']; g = load(root, a, b); z, adr, q = readings(g); s = SPEC[root]
        E = pd.DataFrame([dict(trade_date=g['days'][d], kind=k, et_min=s['open'] + t, side=int(np.sign(z[d, t]))) for d, t, k in events(g, z, q) if pd.Timestamp(a) <= g['days'][d] <= pd.Timestamp(b)])
        B = E[E.kind == 'BIG']
        res[root] = dict(days_ok=int(g['ok'][(g['days'] >= a) & (g['days'] <= b)].sum()), big=int(len(B)), control=int((E.kind == 'CONTROL').sum()), big_share_of_days=round(len(B) / max(1, len(E)), 3),
                         big_by_year={str(k): int(v) for k, v in B.groupby(B.trade_date.dt.year).size().items()},
                         big_minute_quartiles=[int(x) for x in np.percentile(B.et_min, [25, 50, 75])], long_share=round(float((B.side > 0).mean()), 3))
    os.makedirs(OUT, exist_ok=True); json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


def judge(stage, look):
    assert look, f'{stage} needs --look <id>'
    res = dict(look=look, stage=stage, markets={}); ps = []
    roots = list(SPEC) if stage == 'run' else [r for r in SPEC if json.load(open(os.path.join(OUT, 'run.json')))['markets'][r]['verdict'] in ('PASS', 'LEAN')]
    for root in roots:
        g, T = market(root, stage); B, C = T[T.kind == 'BIG'], T[T.kind == 'CONTROL']; m = dict(big=summ(B), control=summ(C), big_hold_no_stop=summ(B, 'r_hold'))
        if root == 'GC': w = (B.et_min >= 510) & (B.et_min < 525); m['big_0830_0844'] = summ(B[w]); m['big_other'] = summ(B[~w])
        else: w = (B.dow == 2) & (B.et_min >= 630) & (B.et_min < 645); m['big_wed_1030_1044'] = summ(B[w]); m['big_other'] = summ(B[~w])
        res['markets'][root] = m; ps.append(m['big'].get('p', 1.0))
        T.to_parquet(os.path.join(OUT, f'{stage}_{root}.parquet'))
    hp = QV.holm(ps) if stage == 'run' else ps
    for root, h in zip(roots, hp):
        m = res['markets'][root]; bg = m['big']; m['holm_p'] = float(h); hv = bg.get('halves', [None, None]); mean = bg.get('mean') or 0
        both = all(v is not None and v > 0 for v in hv)
        if stage == 'run': m['verdict'] = 'PASS' if (mean > 0 and h <= 0.05 and both) else ('LEAN' if (mean > 0 and (bg.get('p', 1) <= 0.05 or h <= 0.05)) else 'NOT SHOWN')
        else: m['verdict'] = 'CONFIRMED' if (mean > 0 and bg.get('p', 1) <= 0.05) else 'NOT CONFIRMED'
    os.makedirs(OUT, exist_ok=True); json.dump(res, open(os.path.join(OUT, f'{stage}.json'), 'w'), indent=1, default=str)
    for root, m in res['markets'].items():
        bg, ct = m['big'], m['control']
        print(f"{root} BIG: n {bg['n']} mean {bg['mean']:+.4f} R p {bg['p']:.3f} Holm {m['holm_p']:.3f} CI [{bg['ci90'][0]:+.4f}, {bg['ci90'][1]:+.4f}] halves {bg['halves']} ${bg['usd']:+.2f}/trade stops {bg['stop_share']:.0%} -> {m['verdict']}")
        print(f"   control (ordinary move): n {ct['n']} mean {ct['mean']:+.4f} p {ct.get('p', float('nan')):.3f} | hold, no stop {m['big_hold_no_stop']['mean']:+.4f} | long {bg['long']} short {bg['short']}")
        for k in m:
            if k.startswith('big_') and k != 'big_hold_no_stop' and m[k].get('n', 0): print(f"   {k}: n {m[k]['n']} mean {m[k]['mean']:+.4f}")
        print('   by year:', bg['by_year'])
    return res


def selftest():
    ok = []
    o = np.array([100, 100, 100, 100, 100, 100, 101, 102, 103, 104, 105], float); h = o + 0.5; l = o - 0.5; c = o.copy()
    e, x, how, j = walk(o, l, h, c, 6, 1, 99.0); ok.append(('long rides to the close', e == 101 and x == 105 and how == 'close'))
    o2 = o.copy(); o2[8] = 95; l2 = o2 - 0.5; e, x, how, j = walk(o2, l2, o2 + 0.5, o2, 6, 1, 99.0); ok.append(('stop gapped past fills at the open (cv-030)', how == 'stop' and x == 95 and j == 8))
    e, x, how, j = walk(o, l, h, c, 6, -1, 103.0); ok.append(('short stopped at its price', how == 'stop' and x == 103.0))
    rng = np.random.default_rng(1); n = 310; nd = 120
    C = 1000 + np.cumsum(rng.normal(0, 0.3, (nd, n)), 1); g = dict(days=pd.date_range('2012-01-02', periods=nd, freq='B'), ok=np.ones(nd, bool), open=C - 0.05, high=C + 0.4, low=C - 0.4, close=C)
    z, adr, q = readings(g); ev = events(g, z, q); d, t, kind = next(r for r in ev if r[2] == 'BIG')
    g2 = {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in g.items()}
    for k in ('open', 'high', 'low', 'close'): g2[k][d, t:] = g2[k][d, t:] + 50.0
    z2, _, q2 = readings(g2); ev2 = [r for r in events(g2, z2, q2) if r[0] == d]
    ok.append(('bars from the entry on do not change the moment (causal)', ev2 and ev2[0][1] == t and ev2[0][2] == 'BIG'))
    ok.append(('thresholds use prior days only', np.isnan(q['big'][:MINQ]).all()))
    ok.append(('ADR uses prior days only', np.isnan(adr[:ADR_MIN]).all() and np.isfinite(adr[ADR_MIN])))
    for nm, v in ok: print(('PASS ' if v else 'FAIL ') + nm)
    print(f"SELFTEST {'PASS' if all(v for _, v in ok) else 'FAIL'} {sum(v for _, v in ok)}/{len(ok)}")


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else ''
    look = int(sys.argv[sys.argv.index('--look') + 1]) if '--look' in sys.argv else None
    {'selftest': selftest, 'counts': counts}.get(st, lambda: judge(st, look) if st in WIN else sys.exit(__doc__))()
