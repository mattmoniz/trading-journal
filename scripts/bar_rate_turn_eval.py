"""Evaluation of docs/BAR_RATE_TURN_PREREG_20261116.md (+ Amendment A1) on scratch/bar_rate_turn/events.csv (explore 500V bars only).
PRIMARY: DiD in R-units = stratified mean of (TURN - CONTINUE) / (2A) over F3 bursts (bar 3 moving with the burst) minus the same over matched controls (zero fast bars in the last 3, outside +/-20 bars of a burst); strata = decile of |3-bar net move| / V x a coarse clock group; burst counts as weights.
Positive = bursts turn more than the plain pattern; negative = they continue. Day-blocked bootstrap, two-sided, Holm 0.10 over the 4 counted cells. Usage: python3 scripts/bar_rate_turn_eval.py"""
import os
import numpy as np, pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..')); rng = np.random.default_rng(11); B = 5000
e = pd.read_csv(os.path.join(ROOT, 'scratch', 'bar_rate_turn', 'events.csv'))
e['cR'] = (e.pnl1_turn - e.pnl1_cont) / (2 * e.A); e['c1'] = e.pnl1_turn - e.pnl1_cont; e['c2R'] = (e.pnl2_turn - e.pnl2_cont) / (2 * e.A)
grp = lambda k, b: np.where(k == 'RTH', np.digitize(b, [6, 24]), np.digitize(b, [4, 16]))   # RTH: first hour / midday / afternoon; Globex: first 2h / night / early morning
e['g'] = grp(e.kind.values, e.bucket.values)

def prep(sub, col, weights=None):
    sub = sub.copy(); sub['dec'] = pd.qcut(sub['absNet3V'], 10, labels=False, duplicates='drop'); sub['st'] = sub['dec'].astype(int) * 3 + sub['g']; return sub

def mats(sub, col, equal_day=False):
    dates = np.array(sorted(sub.date.unique())); di = {d: i for i, d in enumerate(dates)}; S = int(sub.st.max()) + 1; M = np.zeros((4, len(dates), S))   # sumG, nG, sumC, nC
    sub = sub.assign(w=1.0)
    if equal_day: sub['w'] = 1.0 / sub.groupby(['date', 'type', 'st'])['cR'].transform('count')
    for t, off in (('F3', 0), ('CTRL', 2)):
        x = sub[sub.type == t]
        np.add.at(M[off], (x.date.map(di).values, x.st.values), (x[col] * x.w).values); np.add.at(M[off + 1], (x.date.map(di).values, x.st.values), x.w.values)
    return M

def stat(sums):   # sums = 4 x S
    sg, ng, sc, nc = sums; ok = (ng > 0) & (nc > 0); w = ng[ok] / ng[ok].sum(); return float((w * (sg[ok] / ng[ok] - sc[ok] / nc[ok])).sum())

def boot(M):
    nd = M.shape[1]; obs = stat(M.sum(1)); xs = np.empty(B)
    for b in range(B): cnt = np.bincount(rng.integers(0, nd, nd), minlength=nd); xs[b] = stat(np.tensordot(M, cnt, axes=([1], [0])))
    return obs, np.percentile(xs, [2.5, 97.5]), 2 * min((xs <= 0).mean(), (xs >= 0).mean())

def perm(sub, col, n=2000):   # label permutation within strata: the null of 'speed makes no difference'
    sub = sub[sub.type.isin(['F3', 'CTRL'])]; groups = [(x[col].values, (x.type == 'F3').values) for _, x in sub.groupby('st')]; nG = np.array([m.sum() for _, m in groups]); wts = nG / nG[(nG > 0)].sum(); out = []
    obs = sum(w * (v[m].mean() - v[~m].mean()) for (v, m), w in zip(groups, wts) if m.any() and (~m).any())
    for _ in range(n):
        t = 0.0
        for (v, m), w in zip(groups, wts):
            if m.any() and (~m).any(): p = rng.permutation(len(v)); t += w * (v[p][m].mean() - v[p][~m].mean())
        out.append(t)
    return obs, float((np.abs(out) >= abs(obs)).mean())

res = []
print('=== PRIMARY (R-units): F3 bursts vs matched controls, TURN minus CONTINUE per event, 1R:1R, two-sided ===')
for kind in ['RTH', 'GLOBEX']:
    k = e[(e.kind == kind) & e.type.isin(['F3', 'CTRL'])]
    for lvl in (False, True):
        sub = prep(k[k.atLevel == 1] if lvl else k, 'cR'); g = sub[sub.type == 'F3']
        if len(g) < 30: print(f'{kind} {"at a level" if lvl else "all"}: only {len(g)} bursts'); continue
        M = mats(sub, 'cR'); obs, ci, p = boot(M); Md = mats(sub, 'cR', True); obsd, cid, pd_ = boot(Md); M1 = mats(sub.assign(cR=sub.c1), 'cR'); o1, ci1, _ = boot(M1)
        halves = [stat(mats(sub[sub.half == h], 'cR').sum(1)) for h in (1, 2)]; po, pp = perm(sub, 'cR')
        res.append(dict(kind=kind, lvl=lvl, p=p)); r = res[-1]
        r['line'] = f"{kind:7s} {'AT A LEVEL' if lvl else 'all bursts':10s} bursts {len(g):5d} on {g.date.nunique():3d} dates, controls {int((sub.type == 'CTRL').sum()):5d}: burst TURN {g.pnl1_turn.mean():+.2f} CONTINUE {g.pnl1_cont.mean():+.2f} dollars; DiD {obs:+.4f} R [{ci[0]:+.4f}, {ci[1]:+.4f}] (dollars {o1:+.2f} [{ci1[0]:+.2f}, {ci1[1]:+.2f}]) p {p:.4f}; day-equal {obsd:+.4f} [{cid[0]:+.4f}, {cid[1]:+.4f}]; halves {halves[0]:+.4f} / {halves[1]:+.4f}; label-permutation p {pp:.4f}"
ps = sorted([(r['p'], i) for i, r in enumerate(res)]); run = 0
for rank, (p, i) in enumerate(ps): run = max(run, min(1, p * (len(ps) - rank))); res[i]['holm'] = run
for r in res: print(r['line'] + f"  Holm {r['holm']:.3f}")
print('\n=== at a level, split by direction (F3 only, uncounted): the burst moving TOWARD the level vs AWAY from it; TURN minus CONTINUE per event in R, not differenced ===')
for kind in ['RTH', 'GLOBEX']:
    g = e[(e.kind == kind) & (e.type == 'F3') & (e.atLevel == 1)]
    for d, nm in ((1, 'toward'), (-1, 'away')): x = g[g.lvlDir == d]; print(f'{kind:7s} {nm:7s} N {len(x):4d}: TURN {x.pnl1_turn.mean():+.2f} CONTINUE {x.pnl1_cont.mean():+.2f} dollars, mean (TURN-CONT)/2A {x.cR.mean():+.4f}')
print('\n=== SENSITIVITY (uncounted): other burst definitions vs the same controls, DiD in R ===')
for kind in ['RTH', 'GLOBEX']:
    k = e[e.kind == kind]
    for t in ['F1', 'F2', 'F3', 'F3P5']:
        sub = prep(k[k.type.isin([t, 'CTRL'])].assign(type=lambda x: x.type.where(x.type == 'CTRL', 'F3')), 'cR'); g = sub[sub.type == 'F3']
        if len(g) < 30: print(f'{kind} {t}: only {len(g)}'); continue
        obs, ci, p = boot(mats(sub, 'cR')); obs2, ci2, _ = boot(mats(sub.assign(cR=sub.c2R), 'cR')); print(f'{kind:7s} {t:5s} events {len(g):5d}: DiD 1R:1R {obs:+.4f} [{ci[0]:+.4f}, {ci[1]:+.4f}]   A:2A {obs2:+.4f} [{ci2[0]:+.4f}, {ci2[1]:+.4f}]')
print('\nvolume reference: event counts', e.groupby(['kind', 'type']).size().to_dict())
