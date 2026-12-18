#!/usr/bin/env python3
"""Row 680 (docs/GC_CL_VWAP_RESPECT_PREREG_20261217.md): does gold / crude respect its pit-session VWAP more than a shifted copy of it?
Stages: selftest | counts (no outcome) | run --look N (discovery 2011-03-01..2018-12-31).
Causal: the level a bar is compared with is the VWAP as of the PREVIOUS bar's close; arming uses completed bars; ADR20 from prior sessions only.
Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/gc_cl_vwap_respect.py <stage> [--look N]"""
import json
import os
import sys

import numpy as np
import pandas as pd

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(REPO, 'scripts', 'quant'))
import validate as QV  # noqa: E402

OUT = os.path.join(REPO, 'scratch', 'edge_plan', 'gc_cl_vwap_respect')
DATA = os.path.join(REPO, 'scratch', 'stat_model')
SPEC = {'GC': dict(tick=0.1, open=500, close=810, cost=0.36, usd=10.0), 'CL': dict(tick=0.01, open=540, close=870, cost=0.03, usd=100.0)}
WIN = ('2011-03-01', '2018-12-31')
HALF = pd.Timestamp('2015-01-01')
FIRST, ARM, SHIFT, H, LAST, ADR_N, ADR_MIN = 15, 0.05, 0.15, 30, 60, 20, 15
HELD_BACK = pd.Timestamp('2025-05-17')


def load(root, a=WIN[0], b=WIN[1]):
    """Pit grid (days x minutes) of o h l c v, tick-snapped, plus each day's pre-pit (18:00 -> pit open) sum of typical price x volume and volume (full-session VWAP)."""
    s = SPEC[root]; lo = pd.Timestamp(a) - pd.Timedelta(days=45); hi = pd.Timestamp(b); assert hi < HELD_BACK
    d = pd.read_parquet(os.path.join(DATA, f'stitched_1m_{root}.parquet'), columns=['contract', 'open', 'high', 'low', 'close', 'volume', 'trade_date'], filters=[('trade_date', '>=', lo), ('trade_date', '<=', hi)])
    assert pd.to_datetime(d.trade_date).max() <= hi
    ts = pd.DatetimeIndex(d.index); ts = (ts.tz_localize('UTC') if ts.tz is None else ts.tz_convert('UTC')).tz_convert('America/New_York')
    m = np.asarray(ts.hour * 60 + ts.minute); td = pd.to_datetime(d.trade_date).to_numpy()
    for c in ('open', 'high', 'low', 'close'): d[c] = np.rint(d[c].to_numpy(float) / s['tick']) * s['tick']
    tp = (d.high.to_numpy() + d.low.to_numpy() + d.close.to_numpy()) / 3.0; v = d.volume.to_numpy(float)
    pre = (m >= 1080) | (m < s['open'])                                              # 18:00 the evening before -> the pit open (same trade date)
    P = pd.DataFrame(dict(td=td[pre], pv=tp[pre] * v[pre], v=v[pre])).groupby('td').sum()
    pit = (m >= s['open']) & (m < s['close']); n = s['close'] - s['open']
    days = np.sort(np.unique(td[pit])); di = {x: i for i, x in enumerate(days)}
    nc = d[pit].groupby(td[pit]).contract.nunique(); mixed = set(nc[nc > 1].index)
    G = {c: np.full((len(days), n), np.nan) for c in ('open', 'high', 'low', 'close', 'volume')}
    r = np.array([di[x] for x in td[pit]]); col = m[pit] - s['open']
    for c in G: G[c][r, col] = d[c].to_numpy(float)[pit]
    ok = np.array([x not in mixed for x in days]) & (np.isfinite(G['close']).sum(1) >= n - 30)
    pre_pv = P.pv.reindex(days).fillna(0).to_numpy(); pre_v = P.v.reindex(days).fillna(0).to_numpy()
    return dict(days=pd.DatetimeIndex(days), ok=ok, pre_pv=pre_pv, pre_v=pre_v, **G)


def vwaps(g):
    """VWAP after each bar's close: pit (from the pit open) and full (from 18:00). Missing bars carry no volume; the VWAP is carried forward."""
    h, l, c, v = g['high'], g['low'], g['close'], np.nan_to_num(g['volume'])
    tp = np.where(np.isfinite(c), (h + l + c) / 3.0, 0.0); pv = np.cumsum(tp * v, 1); cv = np.cumsum(v, 1)
    with np.errstate(invalid='ignore', divide='ignore'):
        pit = np.where(cv > 0, pv / cv, np.nan); full = (pv + g['pre_pv'][:, None]) / (cv + g['pre_v'][:, None])
    return pd.DataFrame(pit).ffill(axis=1).to_numpy(), pd.DataFrame(full).ffill(axis=1).to_numpy()


def adr20(g):
    rng = np.nanmax(g['high'], 1) - np.nanmin(g['low'], 1); rng[~g['ok']] = np.nan
    return pd.Series(rng).shift(1).rolling(ADR_N, min_periods=ADR_MIN).mean().to_numpy()


def first_touches(h, l, L, A, n):
    """One day. L[t] = the level after bar t's close. Armed from above when a completed bar's low >= L[t] + ARM*A (below: high <= L[t] - ARM*A), from bar FIRST on.
    The touch = the first later bar j whose range reaches L[j-1]. Returns {side: j} with side +1 = approached from above (holding = up), -1 from below. j <= n - LAST - 1."""
    out = {}; armed = {1: False, -1: False}
    for t in range(FIRST, n - LAST):
        if not np.isfinite(L[t - 1]) or not np.isfinite(h[t]):
            continue
        for sd in (1, -1):
            if sd in out: continue
            if armed[sd] and ((sd == 1 and l[t] <= L[t - 1]) or (sd == -1 and h[t] >= L[t - 1])): out[sd] = t; continue
        if np.isfinite(L[t]):
            if l[t] >= L[t] + ARM * A: armed[1] = True
            if h[t] <= L[t] - ARM * A: armed[-1] = True
        if len(out) == 2: break
    return out


def touches(g, A, which='pit'):
    """All first touches: rows (day index, variant 'REAL' / 'UP' / 'DN', side, j)."""
    VP, VF = vwaps(g); V = VP if which == 'pit' else VF; n = V.shape[1]; rows = []
    for d in range(len(g['days'])):
        if not g['ok'][d] or not np.isfinite(A[d]): continue
        for var, off in (('REAL', 0.0), ('UP', SHIFT), ('DN', -SHIFT)):
            for sd, j in first_touches(g['high'][d], g['low'][d], V[d] + off * A[d], A[d], n).items(): rows.append((d, var, sd, j))
    return rows


def outcomes(g, A, rows, root):
    c = g['close']; s = SPEC[root]; out = []
    for d, var, sd, j in rows:
        x = {k: (sd * (c[d, j + k] - c[d, j]) / A[d]) if np.isfinite(c[d, j + k]) and np.isfinite(c[d, j]) else np.nan for k in (15, 30, 60)}
        out.append(dict(trade_date=g['days'][d], var=var, side=sd, j=j, r15=x[15], r30=x[30], r60=x[60], adr=A[d], cost_r=s['cost'] / A[d]))
    return pd.DataFrame(out)


def per_session(O, col='r30'):
    O = O[np.isfinite(O[col])]; real = O[O['var'] == 'REAL'].groupby('trade_date')[col].mean(); sh = O[O['var'] != 'REAL'].groupby('trade_date')[col].mean()
    D = pd.concat([real.rename('real'), sh.rename('shifted')], axis=1).dropna().sort_index(); D['diff'] = D.real - D.shifted; return D


def summ(x, dates):
    x = np.asarray(x, float); dates = pd.DatetimeIndex(dates); h1 = dates < HALF
    if len(x) < 10: return dict(n=int(len(x)))
    return dict(n=int(len(x)), mean=float(x.mean()), p=QV.stationary_boot_p(x), ci90=QV.block_ci(x), halves=[float(x[h1].mean()), float(x[~h1].mean())])


def counts():
    res = {}
    for root in SPEC:
        g = load(root); A = adr20(g); R = pd.DataFrame(touches(g, A), columns=['d', 'var', 'side', 'j']); inwin = g['days'][R.d] >= pd.Timestamp(WIN[0]); R = R[np.asarray(inwin)]
        res[root] = dict(sessions=int(g['ok'][g['days'] >= WIN[0]].sum()), touches={k: int(v) for k, v in R.groupby('var').size().items()},
                         real_from_above=int(((R['var'] == 'REAL') & (R.side == 1)).sum()), real_from_below=int(((R['var'] == 'REAL') & (R.side == -1)).sum()),
                         real_minute_quartiles=[int(x) for x in np.percentile(R[R['var'] == 'REAL'].j + SPEC[root]['open'], [25, 50, 75])])
    os.makedirs(OUT, exist_ok=True); json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


def run(look):
    assert look, 'run needs --look <id>'
    res = dict(look=look, markets={}); ps = []
    for root in SPEC:
        g = load(root); A = adr20(g); O = outcomes(g, A, touches(g, A), root); O = O[O.trade_date >= pd.Timestamp(WIN[0])]
        O.to_parquet(os.path.join(OUT, f'run_{root}.parquet')) if os.makedirs(OUT, exist_ok=True) is None else None
        D = per_session(O); m = dict(test=summ(D['diff'], D.index), real=summ(D.real, D.index), shifted=summ(D.shifted, D.index))
        for k in ('r15', 'r60'): Dk = per_session(O, k); m[f'diff_{k}'] = summ(Dk['diff'], Dk.index)
        Rl = O[(O['var'] == 'REAL') & np.isfinite(O.r30)].sort_values('trade_date')
        m['bounce_trade_net_r'] = summ(Rl.r30 - Rl.cost_r, Rl.trade_date); m['through_trade_net_r'] = summ(-Rl.r30 - Rl.cost_r, Rl.trade_date)
        m['held_share_real'] = float((Rl.r30 > -ARM).mean()); Sh = O[(O['var'] != 'REAL') & np.isfinite(O.r30)]; m['held_share_shifted'] = float((Sh.r30 > -ARM).mean())
        for sd, nm in ((1, 'from_above'), (-1, 'from_below')): q = Rl[Rl.side == sd]; m[f'real_{nm}'] = summ(q.r30, q.trade_date)
        yr = Rl.trade_date.dt.year; m['real_by_year'] = {str(y): [int((yr == y).sum()), round(float(Rl.r30[yr == y].mean()), 4)] for y in sorted(set(yr))}
        Of = outcomes(g, A, touches(g, A, 'full'), root); Of = Of[Of.trade_date >= pd.Timestamp(WIN[0])]; Df = per_session(Of); m['full_session_vwap_diff'] = summ(Df['diff'], Df.index)
        res['markets'][root] = m; ps.append(m['test'].get('p', 1.0))
    for root, hp in zip(SPEC, QV.holm(ps)):
        m = res['markets'][root]; t = m['test']; m['holm_p'] = float(hp); both = all(v > 0 for v in t['halves'])
        m['verdict'] = 'PASS' if (t['mean'] > 0 and hp <= 0.05 and both) else ('LEAN' if (t['mean'] > 0 and t['p'] <= 0.05) else 'NOT SHOWN')
    json.dump(res, open(os.path.join(OUT, 'run.json'), 'w'), indent=1, default=str)
    for root, m in res['markets'].items():
        t = m['test']; print(f"{root}: real minus shifted at 30 min {t['mean']:+.4f} ADR20 on {t['n']} sessions, p {t['p']:.3f}, Holm {m['holm_p']:.3f}, CI [{t['ci90'][0]:+.4f}, {t['ci90'][1]:+.4f}], halves {t['halves'][0]:+.4f}/{t['halves'][1]:+.4f} -> {m['verdict']}")
        print(f"   real {m['real']['mean']:+.4f} shifted {m['shifted']['mean']:+.4f} | 15 min {m['diff_r15']['mean']:+.4f} 60 min {m['diff_r60']['mean']:+.4f} | held real {m['held_share_real']:.1%} vs shifted {m['held_share_shifted']:.1%}")
        print(f"   bounce trade net {m['bounce_trade_net_r']['mean']:+.4f} R, through trade net {m['through_trade_net_r']['mean']:+.4f} R | from above {m['real_from_above']['mean']:+.4f} from below {m['real_from_below']['mean']:+.4f} | full-session VWAP diff {m['full_session_vwap_diff']['mean']:+.4f}")
        print('   by year (real, 30 min):', m['real_by_year'])


def selftest():
    ok = []
    n = 120; c = np.full(n, 100.0); c[16:40] = 110.0; c[40:] = 99.0; h = c + 0.2; l = c - 0.2; L = np.full(n, 100.0)
    tt = first_touches(h, l, L, 10.0, n); ok.append(('armed from above, touched when price came back', tt.get(1) == 40))
    l2 = l.copy(); l2[41:] = 50; tt2 = first_touches(h, l2, L, 10.0, n); ok.append(('bars after the touch do not move it (causal)', tt2.get(1) == 40))
    tt3 = first_touches(h, l, L, 200.0, n); ok.append(('not armed when never far enough away', 1 not in tt3))
    g = dict(high=np.array([[11.0, 13.0]]), low=np.array([[9.0, 11.0]]), close=np.array([[10.0, 12.0]]), volume=np.array([[1.0, 3.0]]), pre_pv=np.array([0.0]), pre_v=np.array([0.0]))
    VP, VF = vwaps(g); ok.append(('VWAP weights typical price by volume', abs(VP[0, 1] - (10 * 1 + 12 * 3) / 4) < 1e-12 and abs(VP[0, 0] - 10) < 1e-12))
    g['pre_pv'] = np.array([20.0 * 4]); g['pre_v'] = np.array([4.0]); VP, VF = vwaps(g); ok.append(('full-session VWAP includes the night', abs(VF[0, 0] - (80 + 10) / 5) < 1e-12))
    for nm, v in ok: print(('PASS ' if v else 'FAIL ') + nm)
    print(f"SELFTEST {'PASS' if all(v for _, v in ok) else 'FAIL'} {sum(v for _, v in ok)}/{len(ok)}")


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else ''
    look = int(sys.argv[sys.argv.index('--look') + 1]) if '--look' in sys.argv else None
    if st == 'selftest': selftest()
    elif st == 'counts': counts()
    elif st == 'run': run(look)
    else: sys.exit(__doc__)
