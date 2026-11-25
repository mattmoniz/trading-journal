"""R1: the user's 500V real-depth Ratio lower band (WALL), ETR-only control, ROC10 strength against, on fire_sim fires. Prereg: docs/R1_RATIO_ROC_GATE_PREREG_20261125.md.
Usage (from repo root): scripts/msm/guard.sh 5500 scratch/.venv/bin/python -W ignore scripts/vx_flow/r1_ratio_roc_gate.py"""
import os, sys, json, numpy as np, pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'vacuum_sim')); sys.path.insert(0, os.path.dirname(__file__))
import features as Fm
import depth_sessions as DS
from vix1d_routing import load_fires

def feats_for_session(X):
    P, n0, F, cont = X['P'], X['n0'], X['F'], X['cont']
    rz = DS.ratio_z(F, cont, 'ALL')
    if rz is None: return None
    etr = F['etr']; m, s = Fm.sma_sd(etr); ez = (etr - m) / np.where(s > 1e-12, s, np.nan)
    return dict(en=np.asarray(P['en'], float), n0=n0, zr=rz[1], ez=ez, zroc=F['zroc'])

def main():
    f = load_fires(); f = f[(f.sd >= '2026-07-09') & (f.sd <= '2026-10-09')].copy()
    f['y'] = f.dollars_LIVE.astype(float); f['sess'] = np.where(f.session == 'RTH', 'RTH', 'GLX')
    byday = {str(k.date()): v for k, v in f.groupby('sd')}
    rows, used = [], []
    for X in DS.depth_sessions():
        d = X['date']
        if 'skip' in X or d not in byday: continue
        S = feats_for_session(X)
        if S is None: continue
        used.append(d); origin = pd.Timestamp(d) - pd.Timedelta(hours=6)          # 18:00 ET of the previous day
        en, n0 = S['en'], S['n0']
        for r in byday[d].itertuples():
            t = (r.fired_at - origin).total_seconds()
            cand = np.where((np.arange(len(en)) >= n0) & (en <= t))[0]
            if len(cand) == 0: continue
            i = cand[-1]
            zr, ez, zq = S['zr'][i], S['ez'][i], S['zroc'][i]
            if not (np.isfinite(zr) and np.isfinite(ez) and np.isfinite(zq)): continue
            against = (zq <= -2.0) if r.direction == 'LONG' else (zq >= 2.0)
            rows.append(dict(id=r.id, day=d, sess=r.sess, fam=r.strategy_family, y=r.y, zr=zr, ez=ez, zroc=zq,
                             WALL=float(zr <= -1.5), ETR_LOW=float(ez <= -1.5), ROC_AGAINST=float(against)))
        del X
    D = pd.DataFrame(rows); D.to_parquet(os.path.join(ROOT, 'scratch', 'r1_ratio_roc_rows.parquet'))
    print('depth sessions used', len(used), 'fires matched', len(D)); print(D.groupby(['sess', 'fam'])[['WALL', 'ETR_LOW', 'ROC_AGAINST']].agg(['mean', 'sum']).round(3))
    rng = np.random.default_rng(20261125); res = {'sessions': len(used), 'n': len(D), 'cells': []}
    def ols(df, xs, w=None):
        X = np.column_stack([np.ones(len(df))] + [df[x].values for x in xs]); w = np.ones(len(df)) if w is None else w; sw = np.sqrt(w)
        b, *_ = np.linalg.lstsq(X * sw[:, None], df['y'].values * sw, rcond=None); return b
    def boot(df, xs, j):
        days = np.array(sorted(df.day.unique())); di = df.day.map({d: i for i, d in enumerate(days)}).values
        obs = ols(df, xs)[j]; bs = []
        for _ in range(3000):
            w = np.bincount(rng.integers(0, len(days), len(days)), minlength=len(days))[di].astype(float)
            if w[df[xs[j - 1]].values == 1].sum() == 0: continue
            bs.append(ols(df, xs, w)[j])
        bs = np.array(bs); p = max(2 * min((bs <= 0).mean(), (bs >= 0).mean()), 1 / 3000)
        th = np.array_split(days, 3); thirds = []
        for t in th:
            sub = df[df.day.isin(t)]; thirds.append(round(float(ols(sub, xs)[j]), 2) if sub[xs[j - 1]].sum() >= 3 else None)
        return {'est': round(float(obs), 2), 'ci90': [round(float(np.percentile(bs, 5)), 2), round(float(np.percentile(bs, 95)), 2)], 'p': round(float(p), 4), 'thirds': thirds, 'days': len(days)}
    def add(name, tier, df, xs, j):
        k = xs[j - 1]; r = boot(df, xs, j); r.update(cell=name, tier=tier, n=len(df), n_flag=int(df[k].sum()), mean_flag=round(float(df[df[k] == 1].y.mean()), 2) if df[k].sum() else None, mean_other=round(float(df[df[k] == 0].y.mean()), 2))
        if r['n_flag'] < 20: r['note'] = 'flag group < 20 fires: directional only (hr-008)'
        res['cells'].append(r); print(json.dumps(r))
    full = ['WALL', 'ETR_LOW', 'ROC_AGAINST']
    for s in ('RTH', 'GLX'):
        fd = D[(D.sess == s) & (D.fam == 'MEAN_REVERSION')]; cd = D[(D.sess == s) & (D.fam == 'CONTINUATION')]
        add(f'{s} fades: WALL (ETR_LOW + ROC controls)', 'primary', fd, full, 1)
        add(f'{s} fades: ROC_AGAINST (WALL + ETR controls)', 'secondary', fd, full, 3)
        add(f'{s} fades: WALL without ETR control', 'secondary', fd, ['WALL'], 1)
        if cd.WALL.sum() >= 3: add(f'{s} follow: WALL (+ controls)', 'secondary', cd, full, 1)
    prim = sorted([c for c in res['cells'] if c['tier'] == 'primary'], key=lambda c: c['p'])
    for i, c in enumerate(prim): c['holm_pass'] = all(pp['p'] <= 0.10 / (len(prim) - j) for j, pp in enumerate(prim[:i + 1]))
    print('HOLM', [(c['cell'], c['est'], c['p'], c['holm_pass']) for c in prim])
    json.dump(res, open(os.path.join(ROOT, 'reports', 'r1_ratio_roc_gate_explore_2026-11-25.json'), 'w'), indent=1, default=str)

if __name__ == '__main__':
    main()
