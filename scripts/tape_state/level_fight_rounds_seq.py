"""Register row 457 amendment O: ROUNDS, i.e. shrinking recoils after a level touch (the user's D05 read, 12-11). Minute closes only.
Zigzag (0.5 R reversals) from the touch; after the 3rd confirmed recoil: RECOIL_TREND / PUSH_TREND (R per round, break frame) -> who wins next (held).
Prereg docs/LEVEL_FIGHT_MODEL_PREREG_20261211.md amendment O. Usage: scratch/.venv/bin/python -W ignore scripts/tape_state/level_fight_rounds_seq.py --phase selftest | learn"""
import os, sys
import numpy as np, pandas as pd
from multiprocessing import Pool
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import level_fight as F, level_fight_inputs as FI, level_fight_models as M
L = F.L; T = F.T; NS = F.NS; WIN, OUTW, HELDW, NR, REV = 60, 60, 30, 3, 0.5


def rounds(c, e):
    """Zigzag from the touch minute; returns the event at the NR-th recoil (or None)."""
    s, t, adr = int(e['side']), int(e['t']), float(e['adr']); R = max(F.R_FLOOR_TICKS * F.TICK, F.R_RES * adr); bd = -s
    near, far = (e['hi'], e['lo']) if s > 0 else (e['lo'], e['hi']); Nn, Ff = bd * near, bd * far; cut = T.cut_sec(t * 60)
    if not np.isfinite(c[t]): return None
    mode, ext, pushes, recs = 'push', bd * c[t], [], []
    for u in range(t + 1, min(NS, t + WIN)):
        if (u + 1) * 60 > cut + 60: return None
        if not np.isfinite(c[u]): continue
        y = bd * c[u]
        if y >= Ff + 2 * R or y <= Nn - 2 * R: return None                                   # decided before NR rounds
        if mode == 'push':
            if y > ext: ext = y
            elif ext - y >= REV * R: pushes.append(ext); mode, ext = 'recoil', y
        else:
            if y < ext: ext = y
            elif y - ext >= REV * R:
                recs.append(ext); mode, ext = 'push', y
                if len(recs) == NR:
                    x = np.arange(NR, dtype=float); sl = lambda v: float(np.polyfit(x, np.asarray(v[:NR]) / R, 1)[0])
                    return {'d': u, 'RECOIL_TREND': sl(recs), 'PUSH_TREND': sl(pushes), 'POS_d': (y - (Nn + Ff) / 2) / R, 'R': R, 'Nn': Nn, 'Ff': Ff, 'bd': bd}
    return None


def outcome(c, ev, t):
    """From d + 1: BREAK (close R past the far edge) / REJECT (R past the near edge, approach side) within OUTW; held = no return within HELDW."""
    d, R, Nn, Ff, bd = ev['d'], ev['R'], ev['Nn'], ev['Ff'], ev['bd']; cut = T.cut_sec(d * 60); res, r = None, None
    for u in range(d + 1, min(NS, d + 1 + OUTW)):
        if (u + 1) * 60 > cut + 60: break
        if not np.isfinite(c[u]): continue
        y = bd * c[u]
        if y >= Ff + R: res, r = 1.0, u; break
        if y <= Nn - R: res, r = 0.0, u; break
    if res is None: return {'brk': np.nan, 'held': np.nan}
    if (cut - (r + 1 + HELDW) * 60) < 0: return {'brk': res, 'held': np.nan}
    w = bd * c[r + 1:r + 1 + HELDW]; w = w[np.isfinite(w)]
    back = (w < Ff).any() if res == 1.0 else (w > Nn).any()
    return {'brk': res, 'held': float(not back)}


def selftest():
    ok = []; adr = 100.0; R = 6.0
    c = np.full(NS, np.nan)
    seq = [1010, 1003, 999, 1006, 997, 1001, 994, 999, 992, 996, 990, 993]       # zone 1000, from above: pushes to 999, 997, 994, 992 ...; recoils 1006, 1001, 999, 996
    c[100:100 + len(seq)] = seq; c[112:200] = np.linspace(990, 960, 88)
    e = {'t': 101, 'side': 1, 'lo': 1000.0, 'hi': 1000.0, 'adr': adr}
    ev = rounds(c, e)
    ok.append(('3 recoils found, shrinking toward the break (RECOIL_TREND > 0)', ev is not None and ev['RECOIL_TREND'] > 0 and ev['PUSH_TREND'] > 0))
    o = outcome(c, ev, 101) if ev else {}
    ok.append(('then breaks and holds', o.get('brk') == 1.0 and o.get('held') == 1.0))
    c2 = c.copy(); c2[101:200] = np.linspace(1003, 900, 99); ok.append(('a straight slice is decided before 3 rounds: no event', rounds(c2, e) is None))
    cc = c.copy(); cc[ev['d'] + 1:] = 5000.0 if ev else 0; ev2 = rounds(cc, e)
    ok.append(('the event uses no close after d', ev2 is not None and ev2 == ev))
    for nm, v in ok: print('PASS' if v else 'FAIL', nm)
    print(f'{sum(v for _, v in ok)}/{len(ok)} checks passed'); return all(v for _, v in ok)


G = {}


def _init(BB): G['BB'] = BB


def run(recs):
    out = []
    for e in recs:
        b = G['BB'].get(e['td'])
        if b is None: continue
        ev = rounds(b['c'], e)
        if ev is None: continue
        o = outcome(b['c'], ev, int(e['t'])); out.append({**e, **{k: ev[k] for k in ('d', 'RECOIL_TREND', 'PUSH_TREND', 'POS_d')}, **o})
    return out


def coef_ci(D, cols, days, rng, n=2000, wcol=None):
    """Logistic held_brk ~ cols; 95% CI from 5-day blocks. wcol (optional) = a row-weight column (amendment Q: 1 / episode minutes); None = unweighted (amendment O)."""
    from sklearn.linear_model import LogisticRegression
    X, y = D[cols].to_numpy(float), D.held_brk.to_numpy(int); w = D[wcol].to_numpy(float) if wcol else np.ones(len(D))
    fit = lambda X_, y_, w_: LogisticRegression(C=1e6, max_iter=500).fit(X_, y_, sample_weight=w_).coef_[0]
    b0 = fit(X, y, w); idx = D.groupby('td').indices; st = np.arange(0, len(days), 5); bs = []
    for _ in range(n):
        dd = np.concatenate([days[x:x + 5] for x in rng.choice(st, len(st))]); ix = np.concatenate([idx[d] for d in dd if d in idx])
        if len(set(y[ix])) == 2: bs.append(fit(X[ix], y[ix], w[ix]))
    bs = np.array(bs); return {c: (round(float(b0[i]), 3), round(float(np.percentile(bs[:, i], 2.5)), 3), round(float(np.percentile(bs[:, i], 97.5)), 3)) for i, c in enumerate(cols)}


def learn():
    print('look', M.log_look('Row 457 amendment O: ROUNDS: shrinking recoils (RECOIL_TREND over 3 zigzag rounds) -> held winner, controlling position; real (O1) vs fake (O2); + PUSH_TREND (O3)', 3), flush=True)
    a, z = FI.ERAS['learn']; path = os.path.join(F.ROOT, 'scratch', 'msm', 'ticks')
    allx = sorted(f[:-8] for f in os.listdir(os.path.join(path, 'NQ')) if f.endswith('.parquet') and f[:4].isdigit())
    with Pool(4, initializer=L._init, initargs=(path,)) as P: B = [x for x in P.map(L.day_pass, [x for x in allx if a <= x <= z], chunksize=4) if x is not None]
    BB = {b['d']: {'c': b['c']} for b in B}; del B; parts = []
    for tg in ('learn', 'learn_fake+0.37', 'learn_fake-0.37'):
        E = pd.read_parquet(os.path.join(M.OUT, f'{tg}_episodes.parquet'), columns=['td', 't', 'side', 'lo', 'hi', 'adr', 'sess']); E['grp'] = 'REAL' if tg == 'learn' else 'FAKE'; parts.append(E)
    recs = pd.concat(parts, ignore_index=True).to_dict('records')
    with Pool(4, initializer=_init, initargs=(BB,)) as P: X = pd.DataFrame([r for x in P.map(run, [recs[i:i + 1000] for i in range(0, len(recs), 1000)]) for r in x])
    X['held_brk'] = np.where(X.held == 1, X.brk, np.nan); X.to_parquet(os.path.join(M.OUT, 'rounds_seq_learn.parquet'))
    print('events', X.groupby('grp').size().to_dict(), '| resolved + held', X[X.held_brk.notna()].groupby('grp').size().to_dict(), flush=True)
    rng = np.random.default_rng(47)
    for grp, lab in (('REAL', 'O1'), ('FAKE', 'O2')):
        D = X[(X.grp == grp) & X.held_brk.notna()].reset_index(drop=True); days = np.array(sorted(D.td.unique()))
        print(f'{lab} {grp} n {len(D)} held-break share {D.held_brk.mean():.3f}  POS_d + RECOIL_TREND:', coef_ci(D, ['POS_d', 'RECOIL_TREND'], days, rng), flush=True)
        if grp == 'REAL': print(f'O3 REAL POS_d + RECOIL_TREND + PUSH_TREND:', coef_ci(D, ['POS_d', 'RECOIL_TREND', 'PUSH_TREND'], days, rng), flush=True)
        q = D.RECOIL_TREND.quantile([1 / 3, 2 / 3]).to_numpy()
        print(f'   {grp} held-break share by RECOIL_TREND tercile: growing {D[D.RECOIL_TREND <= q[0]].held_brk.mean():.3f}  flat {D[(D.RECOIL_TREND > q[0]) & (D.RECOIL_TREND < q[1])].held_brk.mean():.3f}  shrinking {D[D.RECOIL_TREND >= q[1]].held_brk.mean():.3f}  (cuts {q[0]:+.2f} / {q[1]:+.2f} R/round)')
        for s in ('RTH', 'GLX'):
            Ds = D[D.sess == s]; print(f'   {grp} {s} n {len(Ds)}:', coef_ci(Ds, ['POS_d', 'RECOIL_TREND'], np.array(sorted(Ds.td.unique())), rng, 500), flush=True)


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument('--phase', required=True, choices=['selftest', 'learn']); a = ap.parse_args()
    if a.phase == 'selftest': sys.exit(0 if selftest() else 1)
    learn()
