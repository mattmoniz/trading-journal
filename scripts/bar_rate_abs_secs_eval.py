"""POST HOC follow-up evaluation (scripts/bar_rate_abs_secs_build.mjs): TURN minus CONTINUE after k consecutive bars at or under T seconds versus matched controls (no bar <= 30 s in the last 3), DiD in R-units, decile x clock-group strata, day-blocked bootstrap. EXPLORATORY: 48 cells, Holm over all, nothing promoted.
Usage: python3 scripts/bar_rate_abs_secs_eval.py"""
import os
import numpy as np, pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..')); rng = np.random.default_rng(5); B = 1500
e = pd.read_csv(os.path.join(ROOT, 'scratch', 'bar_rate_turn', 'abs_events.csv')); e['cR'] = (e.pnl1_turn - e.pnl1_cont) / (2 * e.A)
e['g'] = np.where(e.kind == 'RTH', np.digitize(e.bucket, [6, 24]), np.digitize(e.bucket, [4, 16]))
def stat(sums):
    sg, ng, sc, nc = sums; ok = (ng > 0) & (nc > 0)
    return float((ng[ok] / ng[ok].sum() * (sg[ok] / ng[ok] - sc[ok] / nc[ok])).sum()) if ok.any() else np.nan
res = []
for kind in ['RTH', 'GLOBEX']:
    k0 = e[e.kind == kind].copy(); k0['st'] = pd.qcut(k0.absNet3V, 10, labels=False, duplicates='drop').astype(int) * 3 + k0.g; ctrl = k0[k0.type == 'CTRL']
    dates = np.array(sorted(k0.date.unique())); di = {d: i for i, d in enumerate(dates)}; S = int(k0.st.max()) + 1
    Mc = np.zeros((2, len(dates), S)); np.add.at(Mc[0], (ctrl.date.map(di).values, ctrl.st.values), ctrl.cR.values); np.add.at(Mc[1], (ctrl.date.map(di).values, ctrl.st.values), 1.0)
    for T in (10, 15, 30):
        for k in range(1, 9):
            g = k0[(k0.type == 'EV') & (k0['T'] == T) & (k0.k == k)]
            if len(g) < 40: continue
            Mg = np.zeros((2, len(dates), S)); np.add.at(Mg[0], (g.date.map(di).values, g.st.values), g.cR.values); np.add.at(Mg[1], (g.date.map(di).values, g.st.values), 1.0); M = np.concatenate([Mg, Mc]); obs = stat(M.sum(1)); xs = np.empty(B)
            for b in range(B): cnt = np.bincount(rng.integers(0, len(dates), len(dates)), minlength=len(dates)); xs[b] = stat(np.tensordot(M, cnt, axes=([1], [0])))
            xs = xs[~np.isnan(xs)]; lo, hi = np.percentile(xs, [2.5, 97.5]); p = 2 * min((xs <= 0).mean(), (xs >= 0).mean())
            res.append(dict(kind=kind, T=T, k=k, n=len(g), dates=g.date.nunique(), did=obs, lo=lo, hi=hi, p=p, tt=g.pnl1_turn.mean(), cc=g.pnl1_cont.mean(), hit=(g.pnl1_turn > 0).mean()))
ps = sorted([(r['p'], i) for i, r in enumerate(res)]); run = 0
for rank, (p, i) in enumerate(ps): run = max(run, min(1, p * (len(ps) - rank))); res[i]['holm'] = run
print(f'{len(res)} cells (Holm over all of them; exploratory). DiD = (TURN - CONTINUE) / 2A, burst minus control; negative = the burst CONTINUES more than the plain pattern, positive = it TURNS more.')
for kind in ['RTH', 'GLOBEX']:
    print(f'\n=== {kind} ===  T(s) k  events dates | TURN$ CONT$ (1R:1R) | TURN reaches 1R | DiD R [95% CI] | p | Holm')
    for r in res:
        if r['kind'] != kind: continue
        flag = ' <- CI above 0 (TURNS)' if r['lo'] > 0 else (' <- CI below 0 (CONTINUES)' if r['hi'] < 0 else '')
        print(f"   <= {r['T']:2d}s  k={r['k']}  {r['n']:5d} {r['dates']:4d} | {r['tt']:+7.2f} {r['cc']:+7.2f} | {100 * r['hit']:4.1f}% | {r['did']:+.3f} [{r['lo']:+.3f}, {r['hi']:+.3f}] | {r['p']:.3f} | {r['holm']:.2f}{flag}")
