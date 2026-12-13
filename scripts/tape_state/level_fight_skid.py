"""Register row 457 amendment J: THE SKID, a stage-1 BREAK that backs up to the level (the user's stop-sign picture, 12-11).
Prereg docs/LEVEL_FIGHT_MODEL_PREREG_20261211.md amendment J. Minute bars only (box_break_location.day_pass), the episode tables of stages 1 / H.
Usage: scratch/.venv/bin/python -W ignore scripts/tape_state/level_fight_skid.py --phase selftest | learn"""
import os, sys
import numpy as np, pandas as pd
from multiprocessing import Pool
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import level_fight as F, level_fight_inputs as FI, level_fight_models as M
from level_fight_rounds import ci_rate
L = F.L; T = F.T; NS = F.NS; WIN = 30


def after(c, h, l, e):
    """Post-resolution path of one episode e (t, t_res, side, lo, hi, res, adr). Returns ret30, reclaim30, skid (ADR), speed (ADR / min)."""
    s, t, tr, adr = int(e['side']), int(e['t']), int(e['t_res']), float(e['adr']); R = max(F.R_FLOOR_TICKS * F.TICK, F.R_RES * adr)
    near, far = (e['hi'], e['lo']) if s > 0 else (e['lo'], e['hi'])
    sp = abs(c[t - 1] - c[t - 11]) / 10 / adr if t >= 11 and np.isfinite(c[t - 1]) and np.isfinite(c[t - 11]) else np.nan
    cut = T.cut_sec(tr * 60); ret = rec = 0.0; jr = None; n = 0
    for u in range(tr + 1, min(NS, tr + 1 + WIN)):
        if (u + 1) * 60 > cut + 60 or not np.isfinite(c[u]): break
        n += 1
        if e['res'] == 'BREAK':
            if jr is None and s * (c[u] - far) >= 0: ret = 1.0; jr = u
            if s * (c[u] - near) >= R: rec = 1.0
        else:                                                                      # REJECT mirror: the bounce comes back to the near edge
            if jr is None and s * (c[u] - near) <= 0: ret = 1.0; jr = u
    if n < WIN: return {'ret30': np.nan, 'rec30': np.nan, 'skid': np.nan, 'speed': sp}
    skid = np.nan
    if jr is not None and e['res'] == 'BREAK':
        seg = slice(t, jr + 1); ext = (far - np.nanmin(l[seg])) if s > 0 else (np.nanmax(h[seg]) - far); skid = max(0.0, ext) / adr
    return {'ret30': ret, 'rec30': (rec if e['res'] == 'BREAK' else np.nan), 'skid': skid, 'speed': sp}


def selftest():
    ok = []; adr = 100.0
    c = np.full(NS, np.nan); c[100:111] = np.linspace(1050, 1010, 11); c[111:116] = [1000, 995, 988, 985, 982]
    c[116:150] = np.r_[np.linspace(984, 1001, 10), np.full(24, 1002.0)]; h, l = c + 1, c - 1
    e = {'t': 111, 't_res': 113, 'side': 1, 'lo': 1000.0, 'hi': 1000.0, 'res': 'BREAK', 'adr': adr}
    a = after(c, h, l, e)
    ok.append(('skid past the sign and back: RETURN30, no reclaim', a['ret30'] == 1.0 and a['rec30'] == 0.0))
    ok.append(('skid depth = deepest low before the return (981 -> 0.19 ADR)', abs(a['skid'] - 0.19) < 1e-9))
    ok.append(('approach speed from the 10 min before the touch', abs(a['speed'] - (abs(c[110] - c[100]) / 10 / adr)) < 1e-9))
    c2 = c.copy(); c2[116:150] = np.linspace(980, 940, 34); a2 = after(c2, c2 + 1, c2 - 1, e)
    ok.append(('a real break: no return', a2['ret30'] == 0.0 and np.isnan(a2['skid'])))
    c3 = c.copy(); c3[116:150] = np.linspace(990, 1020, 34); a3 = after(c3, c3 + 1, c3 - 1, e)
    ok.append(('a failed break: RECLAIM30', a3['ret30'] == 1.0 and a3['rec30'] == 1.0))
    c4 = c.copy(); c4[130:] = np.nan; a4 = after(c4, c4 + 1, c4 - 1, e)
    ok.append(('fewer than 30 minutes after = no verdict', np.isnan(a4['ret30'])))
    for nm, x in ok: print('PASS' if x else 'FAIL', nm)
    print(f'{sum(x for _, x in ok)}/{len(ok)} checks passed'); return all(x for _, x in ok)


G = {}


def _init(BB): G['BB'] = BB


def run(recs):
    out = []
    for e in recs:
        b = G['BB'].get(e['td'])
        if b is None: continue
        out.append(dict(e, **after(b['c'], b['h'], b['l'], e)))
    return out


def learn():
    print('look', M.log_look('Row 457 amendment J: THE SKID: stage-1 BREAKs that back up to the level within 30 min, real vs fake (J1), reclaim (J2), round vs placebo (J3)', 3), flush=True)
    a, z = FI.ERAS['learn']; path = os.path.join(F.ROOT, 'scratch', 'msm', 'ticks')
    allx = sorted(f[:-8] for f in os.listdir(os.path.join(path, 'NQ')) if f.endswith('.parquet') and f[:4].isdigit())
    ds = [x for x in allx if a <= x <= z]
    with Pool(4, initializer=L._init, initargs=(path,)) as P: B = [x for x in P.map(L.day_pass, ds, chunksize=4) if x is not None]
    BB = {b['d']: {k: b[k] for k in ('c', 'h', 'l')} for b in B}; del B
    cols = ['td', 't', 't_res', 'side', 'lo', 'hi', 'res', 'adr', 'sess']; parts = []
    for tag in ('learn', 'learn_fake+0.37', 'learn_fake-0.37'):
        E = pd.read_parquet(os.path.join(M.OUT, f'{tag}_episodes.parquet')); E = E[E.res.isin(['BREAK', 'REJECT'])][cols].copy(); E['grp'] = 'REAL' if tag == 'learn' else 'FAKE'; parts.append(E)
    H = pd.read_parquet(os.path.join(M.OUT, 'rounds_learn.parquet')); H = H[H.res.isin(['BREAK', 'REJECT'])][cols + ['arm']].copy(); H['grp'] = np.where(H.arm == 'ROUND', 'ROUND', 'PLACEBO')
    parts.append(H.drop(columns='arm')); X = pd.concat(parts, ignore_index=True); recs = X.to_dict('records')
    with Pool(4, initializer=_init, initargs=(BB,)) as P: Y = pd.DataFrame([r for x in P.map(run, [recs[i:i + 1000] for i in range(0, len(recs), 1000)]) for r in x])
    Y.to_parquet(os.path.join(M.OUT, 'skid_learn.parquet')); days = np.array(sorted(Y.td.unique())); rng = np.random.default_rng(31)
    def show(lab, A_, B_, col):
        A_, B_ = A_[A_[col].notna()], B_[B_[col].notna()]; ra, rb, ci = ci_rate(A_, B_, col, days, rng)
        print(f'{lab:46s} {ra:.3f} (n {len(A_):5d}) vs {rb:.3f} (n {len(B_):5d})  diff {ra-rb:+.3f} CI {ci[0]:+.3f} {ci[1]:+.3f}', flush=True)
    Bk = Y[Y.res == 'BREAK']; g = lambda k: Bk[Bk.grp == k]
    print('base: share of stage-1 BREAKs that back up to the level within 30 min:', {k: round(float(g(k).ret30.mean()), 3) for k in ('REAL', 'FAKE', 'ROUND', 'PLACEBO')},
          '| reclaim:', {k: round(float(g(k).rec30.mean()), 3) for k in ('REAL', 'FAKE', 'ROUND', 'PLACEBO')})
    show('J1 RETURN30 REAL vs FAKE (primary)', g('REAL'), g('FAKE'), 'ret30'); show('J2 RECLAIM30 REAL vs FAKE', g('REAL'), g('FAKE'), 'rec30')
    show('J3 RETURN30 ROUND vs PLACEBO', g('ROUND'), g('PLACEBO'), 'ret30')
    print('described:')
    for s in ('RTH', 'GLX'):
        show(f'{s} RETURN30 REAL vs FAKE', g('REAL')[g('REAL').sess == s], g('FAKE')[g('FAKE').sess == s], 'ret30')
    for k in ('REAL', 'FAKE'):
        G_ = g(k); q = G_.speed.quantile([1 / 3, 2 / 3]).to_numpy()
        for lab, m in (('slow', G_.speed <= q[0]), ('mid', (G_.speed > q[0]) & (G_.speed < q[1])), ('fast', G_.speed >= q[1])):
            S = G_[m]; print(f'  {k} {lab:4s} approach: return30 {S.ret30.mean():.3f}  median skid {S.skid.median():.3f} ADR  (n {len(S)})')
    Rj = Y[Y.res == 'REJECT']; show('mirror: REJECT bounce returns to the level, REAL vs FAKE', Rj[Rj.grp == 'REAL'], Rj[Rj.grp == 'FAKE'], 'ret30')
    print('  mirror base rates:', {k: round(float(Rj[Rj.grp == k].ret30.mean()), 3) for k in ('REAL', 'FAKE')})


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument('--phase', required=True, choices=['selftest', 'learn']); a = ap.parse_args()
    if a.phase == 'selftest': sys.exit(0 if selftest() else 1)
    learn()
