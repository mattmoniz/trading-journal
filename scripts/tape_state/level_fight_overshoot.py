"""Register row 457 amendment K: THE OVERSHOOT MODEL, i.e. how far price skids past a level, from how it comes in (the user's stop-sign picture, 12-11).
Target per touch: BACKUP (first close back on the approach side of the near edge within 60 min) and OVERSHOOT (max excursion beyond the far edge from the
touch to BACKUP, ADR). Inputs: approach trajectory from minute bars BEFORE the touch minute + the stage-1 GEOM inputs at the touch row.
Prereg docs/LEVEL_FIGHT_MODEL_PREREG_20261211.md amendment K. Usage: scratch/.venv/bin/python -W ignore scripts/tape_state/level_fight_overshoot.py --phase selftest | build | cv"""
import os, sys, json
import numpy as np, pandas as pd
from multiprocessing import Pool
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import level_fight as F, level_fight_inputs as FI, level_fight_models as M
L = F.L; T = F.T; NS = F.NS; WIN = 60
TRAJ = ['SP5', 'SP10', 'SP30', 'ACC', 'STRAIGHT', 'VOL10', 'SWING_DIST', 'APPR_SPEED', 'APPR_DELTA', 'APPR_DIST']
QK = np.array([0.5, 0.8, 0.9])


def traj(c, v, t, adr):
    """Approach trajectory from bars < t (minute t is the touch bar; cv-118)."""
    nan = {k: np.nan for k in TRAJ[:7]}
    if t < 31 or not np.isfinite(c[t - 1]): return nan
    sp = lambda a, b: abs(c[t - 1 - a] - c[t - 1 - b]) / (b - a) / adr if np.isfinite(c[t - 1 - a]) and np.isfinite(c[t - 1 - b]) else np.nan
    w = c[t - 11:t]; w = w[np.isfinite(w)]; path = np.abs(np.diff(w)).sum() if len(w) > 1 else np.nan
    vv = v[:t]; vv = vv[np.isfinite(vv)]; med = np.median(vv) if len(vv) > 30 else np.nan
    cc = c[t - 30:t]; cc = cc[np.isfinite(cc)]; s0 = sp(0, 5)
    return {'SP5': s0, 'SP10': sp(0, 10), 'SP30': sp(0, 30), 'ACC': s0 - sp(5, 10), 'STRAIGHT': (abs(w[-1] - w[0]) / path) if path and path > 0 else np.nan,
            'VOL10': (np.nansum(v[t - 10:t]) / (10 * med)) if med and med > 0 else np.nan,
            'SWING_DIST': (max(np.max(cc) - c[t - 1], c[t - 1] - np.min(cc)) / adr) if len(cc) else np.nan}


def target(h, l, c, e):
    """BACKUP within WIN minutes and OVERSHOOT (ADR). None when fewer than WIN minutes remain before the session cut."""
    s, t, adr = int(e['side']), int(e['t']), float(e['adr']); near, far = (e['hi'], e['lo']) if s > 0 else (e['lo'], e['hi'])
    if (T.cut_sec(t * 60) - (t + 1) * 60) / 60 < WIN or t + WIN >= NS: return None
    ext = 0.0
    for u in range(t, t + WIN + 1):
        if np.isfinite(h[u]): ext = max(ext, (far - l[u]) if s > 0 else (h[u] - far))
        if u > t and np.isfinite(c[u]) and s * (c[u] - near) >= 0: return {'backup': 1.0, 'over': max(0.0, ext) / adr, 'bk_min': float(u - t)}
    return {'backup': 0.0, 'over': np.nan, 'bk_min': np.nan}


def selftest():
    ok = []; adr = 100.0
    c = np.full(NS, np.nan); c[60:100] = np.linspace(1080, 1001, 40); c[100:106] = [998, 990, 985, 988, 995, 1002]; c[106:200] = 1010.0
    h, l = c + 1, c - 1; v = np.full(NS, 5.0); v[90:100] = 20.0
    e = {'t': 100, 'side': 1, 'lo': 1000.0, 'hi': 1000.0, 'adr': adr}; g = target(h, l, c, e)
    ok.append(('skid to 984 then back above 1000: BACKUP, overshoot 0.16 ADR', g['backup'] == 1.0 and abs(g['over'] - 0.16) < 1e-9 and g['bk_min'] == 5))
    c2 = c.copy(); c2[100:200] = np.linspace(998, 900, 100); g2 = target(c2 + 1, c2 - 1, c2, e)
    ok.append(('went through: no backup within 60', g2['backup'] == 0.0 and np.isnan(g2['over'])))
    tr = traj(c, v, 100, adr); d = (1080 - 1001) / 39
    ok.append(('speed: 10-min speed = slope / ADR', abs(tr['SP10'] - d / adr) < 1e-9 and abs(tr['STRAIGHT'] - 1.0) < 1e-9))
    ok.append(('approach volume 4x the median', abs(tr['VOL10'] - 4.0) < 1e-9))
    cc = c.copy(); cc[100:] = 5000.0; vv = v.copy(); vv[100:] = 1e9
    ok.append(('trajectory uses no bar at or after the touch', traj(cc, vv, 100, adr) == tr))
    for nm, x in ok: print('PASS' if x else 'FAIL', nm)
    print(f'{sum(x for _, x in ok)}/{len(ok)} checks passed'); return all(x for _, x in ok)


G = {}


def _init(BB): G['BB'] = BB


def run(recs):
    out = []
    for e in recs:
        b = G['BB'].get(e['td'])
        if b is None: continue
        g = target(b['h'], b['l'], b['c'], e)
        if g is None: continue
        out.append(dict(e, **g, **traj(b['c'], b['v'], int(e['t']), float(e['adr']))))
    return out


def build():
    print('look', M.log_look('Row 457 amendment K build: overshoot / backup targets + approach trajectory for real + fake touches (feeds the K CV; K1 + K2 counted here)', 2), flush=True)
    a, z = FI.ERAS['learn']; path = os.path.join(F.ROOT, 'scratch', 'msm', 'ticks')
    allx = sorted(f[:-8] for f in os.listdir(os.path.join(path, 'NQ')) if f.endswith('.parquet') and f[:4].isdigit())
    with Pool(4, initializer=L._init, initargs=(path,)) as P: B = [x for x in P.map(L.day_pass, [x for x in allx if a <= x <= z], chunksize=4) if x is not None]
    BB = {b['d']: {k: b[k] for k in ('c', 'h', 'l', 'v')} for b in B}; del B; parts = []
    for tag in ('learn', 'learn_fake+0.37', 'learn_fake-0.37'):
        E = pd.read_parquet(os.path.join(M.OUT, f'{tag}_episodes.parquet'))[['td', 't', 'side', 'lo', 'hi', 'adr', 'sess', 'res']].copy(); E['grp'] = 'REAL' if tag == 'learn' else 'FAKE'
        H = pd.read_parquet(os.path.join(M.OUT, f'{tag}_hazard.parquet')); H = H[H.u == H.ep_t][['td', 'ep_t'] + M.GEOM + ['APPR_SPEED', 'APPR_DELTA', 'APPR_DIST']].rename(columns={'ep_t': 't'})
        E = E.merge(H, on=['td', 't'], how='inner', validate='one_to_one'); E['tag'] = tag; parts.append(E)
    X = pd.concat(parts, ignore_index=True); recs = X.to_dict('records')
    with Pool(4, initializer=_init, initargs=(BB,)) as P: Y = pd.DataFrame([r for x in P.map(run, [recs[i:i + 1000] for i in range(0, len(recs), 1000)]) for r in x])
    Y.to_parquet(os.path.join(M.OUT, 'overshoot_learn.parquet')); print('built', Y.groupby('grp').size().to_dict(), '| backup share', Y.groupby('grp').backup.mean().round(3).to_dict())


def qfit(tr, te, cols, q):
    m = M._lgb_fit(tr[cols].to_numpy(float), tr.over.to_numpy(), None, M.inner_valid(tr.td.to_numpy()), {'objective': 'quantile', 'alpha': float(q)})
    return m.predict(te[cols].to_numpy(float), num_iteration=m.best_iteration)


def bfit(tr, te, cols):
    m = M._lgb_fit(tr[cols].to_numpy(float), tr.backup.to_numpy(), None, M.inner_valid(tr.td.to_numpy()), {'objective': 'binary'})
    return m.predict(te[cols].to_numpy(float), num_iteration=m.best_iteration)


def pin(y, p, q): d = y - p; return np.maximum(q * d, (q - 1) * d)


def cv():
    print('look', M.log_look('Row 457 amendment K CV: OVERSHOOT MODEL (skid depth q50/q80/q90 + P(backup) from the approach trajectory) vs GEOM vs rolling quantile, real + fake (tests counted at build)', 0), flush=True)
    Y = pd.read_parquet(os.path.join(M.OUT, 'overshoot_learn.parquet')); months = sorted(set(x[:7] for x in Y.td)); out = {}
    sets = {'TRAJ+GEOM': M.GEOM + TRAJ, 'GEOM': M.GEOM}
    for grp in ('REAL', 'FAKE'):
        D = Y[Y.grp == grp].reset_index(drop=True); f = M.fold_of(D.td.to_numpy(), months); O = D[D.backup == 1].reset_index(drop=True); fo = M.fold_of(O.td.to_numpy(), months)
        r = {'touches': int(len(D)), 'backup_share': float(D.backup.mean()), 'over_q': {str(q): float(O.over.quantile(q)) for q in QK}}
        PB = {nm: np.full(len(D), np.nan) for nm in sets}; PQ = {(nm, q): np.full(len(O), np.nan) for nm in sets for q in QK}; RQ = {q: np.full(len(O), np.nan) for q in QK}
        for k in range(M.NFOLD):
            for nm, cols in sets.items():
                PB[nm][f == k] = bfit(D[f != k], D[f == k], cols)
                for q in QK: PQ[(nm, q)][fo == k] = qfit(O[fo != k], O[fo == k], cols, q)
            print(f'  {grp} fold {k} done', flush=True)
        days = np.array(sorted(O.td.unique())); idx = {d: i for i, d in enumerate(days)}          # rolling unconditional: trailing 120 days, same session
        for i, d in enumerate(days):
            if i < M.BASE_MIN: continue
            pr = O[O.td.isin(days[max(0, i - M.BASE_DAYS):i])]
            for s, g in pr.groupby('sess'):
                m = (O.td == d) & (O.sess == s)
                for q in QK: RQ[q][m.to_numpy()] = g.over.quantile(q)
        y = O.over.to_numpy(); ok = np.isfinite(RQ[0.5])
        for q in QK:
            for a, b, la, lb in (('TRAJ+GEOM', 'GEOM', PQ[('TRAJ+GEOM', q)], PQ[('GEOM', q)]), ('GEOM', 'ROLLING', PQ[('GEOM', q)], RQ[q]), ('TRAJ+GEOM', 'ROLLING', PQ[('TRAJ+GEOM', q)], RQ[q])):
                _, A_, Wd = M.day_sums(O.td[ok], pin(y[ok], la[ok], q), np.ones(ok.sum())); _, B_, _ = M.day_sums(O.td[ok], pin(y[ok], lb[ok], q), np.ones(ok.sum()))
                r[f'q{q}_{a}_vs_{b}'] = M.block_ci(A_, B_, Wd)
            r[f'q{q}_cover_TRAJ+GEOM'] = float((y <= PQ[('TRAJ+GEOM', q)]).mean()); r[f'q{q}_cover_GEOM'] = float((y <= PQ[('GEOM', q)]).mean())
        yb = D.backup.to_numpy(); _, A_, Wd = M.day_sums(D.td, M.logloss(yb, PB['TRAJ+GEOM']), np.ones(len(D))); _, B_, _ = M.day_sums(D.td, M.logloss(yb, PB['GEOM']), np.ones(len(D)))
        r['backup_TRAJ+GEOM_vs_GEOM'] = M.block_ci(A_, B_, Wd)
        for q in QK: O[f'pq{int(q * 100)}_tg'] = PQ[('TRAJ+GEOM', q)]; O[f'pq{int(q * 100)}_g'] = PQ[('GEOM', q)]; O[f'rq{int(q * 100)}'] = RQ[q]
        D['pb_tg'] = PB['TRAJ+GEOM']; D['pb_g'] = PB['GEOM']
        O.to_parquet(os.path.join(M.OUT, f'overshoot_oof_{grp.lower()}.parquet')); D.to_parquet(os.path.join(M.OUT, f'overshoot_oofb_{grp.lower()}.parquet'))
        out[grp] = r; print(grp, json.dumps(r), flush=True)
    json.dump(out, open(os.path.join(M.OUT, 'overshoot_cv.json'), 'w'), indent=1)


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument('--phase', required=True, choices=['selftest', 'build', 'cv']); a = ap.parse_args()
    {'selftest': lambda: sys.exit(0 if selftest() else 1), 'build': build, 'cv': cv}[a.phase]()
