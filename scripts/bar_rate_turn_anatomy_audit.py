"""Audit of scripts/bar_rate_turn_anatomy.py after Hydrogen's review (2026-11-16): (1) resolved vs censored split, (2) replace the constant A/V by V, blocked K-fold AUC on resolved events across ALL RTH, (3) re-anchored fresh 1R:1R test from the close of the bar after the burst, by that bar's retrace (does confirmation add information beyond mechanical progress?). Exploratory, 0 counted tests."""
import os, numpy as np, pandas as pd
from sklearn.ensemble import GradientBoostingClassifier
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
e = pd.read_csv(os.path.join(ROOT, 'scratch', 'bar_rate_turn', 'abs_events.csv'))
rng = np.random.default_rng(3)
for kind in ['RTH', 'GLOBEX']:
    x = e[(e.kind == kind) & (e.type == 'EV') & (e['T'] == 15) & (e.k == 3)].copy()
    x['hit'] = x.turnSecs.notna(); x['cont'] = x.R_cont >= 1
    unres = ~x.hit & ~x.cont
    print(f'== {kind}: events {len(x)}; TURN hit {x.hit.mean():.3f}, TURN stopped (continue hit 1R) {x.cont.mean():.3f}, unresolved at the close (neither) {unres.mean():.3f}')
    secs = (18 * 3600 + x.en) % 86400; x['clock'] = secs / 3600
    x['acc'] = x.dt3.clip(lower=1) / x.dt1.clip(lower=1); x['rngA'] = x.rngLast / x.A
    r = x[~unres].copy(); feat = ['clock', 'dt1', 'dt2', 'dt3', 'dtPrev', 'acc', 'rngA', 'absNet3V', 'V', 'atLevel', 'lvlDir', 'b']
    dates = np.array(sorted(r.date.unique())); fold = {d: i % 5 for i, d in enumerate(rng.permutation(dates))}; r['f'] = r.date.map(fold)
    sc = np.zeros(len(r)); y = r.hit.astype(int).values
    for f in range(5):
        tr, te = r.f != f, r.f == f; m = GradientBoostingClassifier(n_estimators=100, max_depth=2, random_state=1).fit(r.loc[tr, feat], y[tr]); sc[te.values] = m.predict_proba(r.loc[te, feat])[:, 1]
    rk = pd.Series(sc).rank().values; n1 = y.sum(); auc = (rk[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * (len(y) - n1))
    ud = r.date.unique(); idx = {d: np.where(r.date.values == d)[0] for d in ud}; bs = []
    for _ in range(500):
        ii = np.concatenate([idx[d] for d in rng.choice(ud, len(ud))]); yy = y[ii]
        if 0 < yy.sum() < len(ii): q = pd.Series(sc[ii]).rank().values; a = yy.sum(); bs.append((q[yy == 1].sum() - a * (a + 1) / 2) / (a * (len(yy) - a)))
    print(f'   resolved events {len(r)}: 5-fold date-blocked AUC (V in, A/V out, ALL clock bins) {auc:.3f} [{np.percentile(bs, 2.5):.3f}, {np.percentile(bs, 97.5):.3f}]')
    f = x[x.freshRes.notna()].copy(); f = f[f.freshRes == 1]
    f['nr'] = pd.cut(f.nextRetrace, [-99, -0.01, 0.25, 0.5, 0.75, 1.0, 99], labels=['continued', '0-25%', '25-50%', '50-75%', '75-100%', '>100%'])
    print('   RE-ANCHORED fresh test (new entry = close of the bar after the burst, same stop A, 1R target; resolved only) by that bar\'s retrace:')
    print(f.groupby('nr', observed=True).agg(N=('freshHit', 'size'), fresh_turn_hit=('freshHit', 'mean'), original_turn_hit=('hit', 'mean')).round(3).to_string())
