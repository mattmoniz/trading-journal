"""Row 610: price stretched past its VIX1D move by late morning: does it come back? FROZEN prereg docs/VIX1D_STRETCH_PREREG_20261216.md.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/vix1d_stretch.py selftest | run"""
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import ceiling_failed_poke as CF  # noqa: E402
import screen_lib as L  # noqa: E402

FAMILY = CLAIM = 'vix1d_stretch_20261216'; PREREG = 'docs/VIX1D_STRETCH_PREREG_20261216.md'
ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'vix1d_stretch')
LO, HI = '2022-05-16', '2025-05-16'; TIMES = (660, 780); COST = {'NQ': 6, 'ES': 3}; TICK = {'NQ': 0.25, 'ES': 0.25}; USD = {'NQ': 2.0, 'ES': 5.0}
STRETCH, CALM, BETA_N, BETA_MIN = 1.0, 0.5, 60, 40


def vix1d():
    v = pd.read_csv(os.path.join(ROOT, 'scratch', 'iv', 'iv_daily_VIX1D.csv'), parse_dates=['trade_date']).set_index('trade_date').close.sort_index()
    return v[~v.index.duplicated(keep='last')]


def days(B):
    """Per trade date: 09:30 open, 15:59 close, opens at the decision bars, high / low of the cash session up to each decision, and after it (outcome columns)."""
    R = B[(B.et >= 570) & (B.et <= 959)]; out = []
    for td, g in R.groupby('trade_date', sort=True):
        if len(g) < 380 or g.contract.nunique() != 1 or g.et.iat[0] != 570 or g.et.iat[-1] != 959:
            continue
        e = g.et.to_numpy(); r = dict(td=pd.Timestamp(td), o930=g.open.iat[0], c1559=g.close.iat[-1], k=g.contract.iat[0])
        for t in TIMES:
            k = np.flatnonzero(e == t)
            if not len(k):
                break
            k = k[0]; r[f'o{t}'] = g.open.iat[k]; r[f'hi{t}'] = g.high.iloc[:k].max(); r[f'lo{t}'] = g.low.iloc[:k].min()
            r[f'hiA{t}'] = g.high.iloc[k:].max(); r[f'loA{t}'] = g.low.iloc[k:].min()
        else:
            out.append(r)
    D = pd.DataFrame(out).set_index('td'); D['prev_c'] = D.c1559.shift(1).where(D.k.shift(1) == D.k); return D


def expected(D, v, beta=None):
    """E in ticks. VIX1D = the last close strictly BEFORE the trade date."""
    left = pd.DataFrame({'td': pd.to_datetime(D.index)}); right = pd.DataFrame({'vd': pd.to_datetime(v.index), 'vix': v.to_numpy(float)}).sort_values('vd')
    vi = pd.merge_asof(left, right, left_on='td', right_on='vd', allow_exact_matches=False).set_index('td')
    E = D.prev_c * vi.vix / 100 / np.sqrt(252)
    return E * beta if beta is not None else E, vi.vd


def table(root, D, E, T, adr_now):
    rows = []; adr = T.adr.to_dict(); cost = COST[root]
    for td, r in D.iterrows():
        a = adr.get(td, np.nan); e = E.get(td, np.nan)
        if not (np.isfinite(a) and np.isfinite(e) and e > 0):
            continue
        for t in TIMES:
            U = (r[f'o{t}'] - r.o930) / e; side = -np.sign(U) if U != 0 else 0.0
            rest = r.c1559 - r[f'o{t}']; g = side * rest
            rows.append(dict(root=root, td=td, t=t, U=U, E_ticks=e, adr=a, against_gross=g / a, against_net=(g - cost) / a, with_net=(-g - cost) / a,
                             rest_signed=np.sign(U) * rest / a if U != 0 else 0.0, budget=(e - (r[f'hi{t}'] - r[f'lo{t}'])) / a,
                             rest_range=(r[f'hiA{t}'] - r[f'loA{t}']) / a, new_ext=(r[f'hiA{t}'] > r[f'hi{t}']) if U > 0 else (r[f'loA{t}'] < r[f'lo{t}'])))
    return pd.DataFrame(rows)


def holm(ps):
    o = np.argsort(ps); adj = np.empty(len(ps)); m = 0
    for rank, k in enumerate(o):
        m = max(m, min(1.0, ps[k] * (len(ps) - rank))); adj[k] = m
    return adj


def run():
    os.makedirs(OUT, exist_ok=True)
    lk = L.log_look(dict(family=FAMILY, dataWindow=f'{LO}..{HI} ES+NQ 1-min bars + VIX1D daily', kind='EXPLORE', tests=4,
                         label='Row 610: stretched past the VIX1D move by 11:00 / 13:00 -> trade the comeback to 15:59 (ES, NQ; Holm 4) vs calm-morning control',
                         script='scripts/edge_plan/vix1d_stretch.py', prereg=PREREG, claimSlug=CLAIM, ref='register row 610 run', notes={}))
    assert lk is not None; print('look', lk, flush=True)
    v = vix1d(); adr_now = {k: x['full_adr20_pts'] for k, x in CF.today_adr().items() if k in ('NQ', 'ES')}; Dd, TT = {}, {}
    for root in ('ES', 'NQ'):
        B = L.load(root, LO, HI); TT[root] = L.sessions(B, min_bars=900); Dd[root] = days(B)
    rE = Dd['ES'].c1559.pct_change().where(Dd['ES'].k == Dd['ES'].k.shift(1)); rN = Dd['NQ'].c1559.pct_change().where(Dd['NQ'].k == Dd['NQ'].k.shift(1))
    j = pd.concat([rE.rename('es'), rN.rename('nq')], axis=1).dropna()
    beta = (j.nq.rolling(BETA_N, min_periods=BETA_MIN).std() / j.es.rolling(BETA_N, min_periods=BETA_MIN).std()).shift(1).reindex(Dd['NQ'].index)
    X = []
    for root in ('ES', 'NQ'):
        E, vd = expected(Dd[root], v, beta if root == 'NQ' else None); X.append(table(root, Dd[root], E, TT[root], adr_now[root]))
    X = pd.concat(X, ignore_index=True); X.to_parquet(os.path.join(OUT, 'days.parquet'))
    half = '2023-11-15'; res = []
    for root in ('ES', 'NQ'):
        for t in TIMES:
            Z = X[(X.root == root) & (X.t == t)]; S = Z[Z.U.abs() >= STRETCH]; C = Z[Z.U.abs() < CALM]
            o = L.one(S.against_net.to_numpy(), S.td.to_numpy(), half) if len(S) > 10 else dict(n=len(S), mean=np.nan, p_one=1.0, halves=[None, None], found_80pct=np.nan)
            dp, dci, dd = L.diff_boot(S.against_net, S.td, C.rest_signed * -1 - COST[root] / C.adr, C.td) if len(S) > 10 else (1.0, None, np.nan)
            res.append(dict(root=root, t=t, n=len(S), days_total=len(Z), share=len(S) / max(1, len(Z)), mean=o['mean'], p=o['p_one'], halves=o['halves'], mde=o.get('found_80pct'),
                            gross=float(S.against_gross.mean()), pts_today_gross=float(S.against_gross.mean() * adr_now[root]), usd_today=float((S.against_gross.mean() * adr_now[root] - COST[root] * TICK[root]) * USD[root]),
                            excess=dd, excess_p=dp, with_net=float(S.with_net.mean()), new_ext=float(S.new_ext.mean()) if len(S) else np.nan,
                            ctrl_n=len(C), ctrl_against=float((C.rest_signed * -1).mean())))
    adj = holm([r['p'] for r in res])
    for r, a in zip(res, adj):
        r['p_holm'] = a; ok = r['mean'] > 0 and a <= 0.05 and r['excess'] > 0 and r['excess_p'] <= 0.05 and all(h is not None and h > 0 for h in r['halves'])
        r['verdict'] = 'PASS' if ok else ('LEAN' if r['mean'] > 0 and r['p'] <= 0.10 and all(h is not None and h > 0 for h in r['halves']) else 'NOT SHOWN')
    L.jd(dict(look=lk, adr_now=adr_now, results=res), os.path.join(OUT, 'read.json')); show(X, res, adr_now)


def show(X, res, adr_now):
    print(f"\ntoday's ADR20: {adr_now}")
    for r in res:
        print(f"\n{r['root']} {r['t'] // 60}:{r['t'] % 60:02d}  stretched days {r['n']} of {r['days_total']} ({r['share']:.0%})  AGAINST (comeback) net {r['mean']:+.4f} ADR20 p {r['p']:.3f} Holm {r['p_holm']:.3f} halves {[round(h, 4) if h is not None else None for h in r['halves']]}"
              f"  -> {r['verdict']}\n   before cost {r['gross']:+.4f} ADR20 = {r['pts_today_gross']:+.1f} pts today = ${r['usd_today']:+.0f}/micro after real cost; vs calm control excess {r['excess']:+.4f} (p {r['excess_p']:.3f}); 80%-power gap {r['mde']:.3f}"
              f"\n   WITH the stretch instead: net {r['with_net']:+.4f}; stretched days that made a NEW extreme after: {r['new_ext']:.0%}; calm-morning control (n {r['ctrl_n']}) against {r['ctrl_against']:+.4f}")
    print('\nDESCRIBED: rest-of-day move in the stretch direction by U decile (all days, both times), ADR20')
    for root in ('ES', 'NQ'):
        Z = X[X.root == root]; q = pd.qcut(Z.U, 10, duplicates='drop')
        print(f' {root}:', Z.groupby(q, observed=True).agg(n=('U', 'size'), rest_with_stretch=('rest_signed', 'mean')).round(4).to_string().replace('\n', '\n   '))
    print('\nDESCRIBED: rest-of-day RANGE by the budget left (E minus the range so far), fifths, ADR20')
    for root in ('ES', 'NQ'):
        Z = X[X.root == root]; q = pd.qcut(Z.budget, 5, labels=['budget used up', '2', '3', '4', 'most budget left'])
        print(f' {root}:', Z.groupby(q, observed=True).agg(n=('budget', 'size'), budget=('budget', 'mean'), rest_range=('rest_range', 'mean')).round(3).to_string().replace('\n', '\n   '))


def selftest():
    v = pd.Series([20.0, 30.0], index=pd.to_datetime(['2024-01-02', '2024-01-03']))
    D = pd.DataFrame({'prev_c': [16000.0, 16000.0]}, index=pd.Index(pd.to_datetime(['2024-01-03', '2024-01-04']), name='td'))
    E, vd = expected(D, v); assert vd.iloc[0] == pd.Timestamp('2024-01-02') and vd.iloc[1] == pd.Timestamp('2024-01-03'), vd   # never the same day's VIX1D
    assert abs(E.iloc[0] - 16000 * 0.20 / np.sqrt(252)) < 1e-9
    assert list(holm([0.01, 0.04, 0.03, 0.5])) == [0.04, 0.09, 0.09, 0.5]
    print('selftest OK')


if __name__ == '__main__':
    run() if (sys.argv[1:] or ['selftest'])[0] == 'run' else selftest()
