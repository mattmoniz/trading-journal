"""Register row 457 amendment G: LEVEL MEMORY, what happened the last time price was at this zone (the user's D02 overnight-shelf story).
Bars only (minute o / h / l / c / v of the previous + current session). Prereg docs/LEVEL_FIGHT_MODEL_PREREG_20261211.md amendment G.
Usage: scratch/.venv/bin/python -W ignore scripts/tape_state/level_fight_memory.py --phase selftest | learn"""
import os, sys
import numpy as np, pandas as pd
from multiprocessing import Pool
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import level_fight as F, level_fight_inputs as FI, level_fight_models as M
L = F.L; NS = F.NS; GAP = 10


def memory(h, l, t, blo, bhi, R):
    """h / l = bars of the window (previous session then current), t = the touch index in the window, band [blo, bhi].
    Returns dict(kind CONT / REV / EDGE / NONE, dwell, depart, age, j_first, j_last)."""
    out = {'kind': 'NONE', 'dwell': np.nan, 'depart': np.nan, 'age': np.nan, 'j_first': -1, 'j_last': -1}
    fin = np.isfinite(h) & np.isfinite(l); touch = fin & (l <= bhi) & (h >= blo); away = fin & ((l >= bhi + R) | (h <= blo - R))
    side = np.where(l >= bhi + R, 1, np.where(h <= blo - R, -1, 0))
    jf = np.flatnonzero(away[:t]); 
    if not len(jf): return out
    jf = jf[-1]; jl = np.flatnonzero(touch[:jf])
    if not len(jl): return out
    jl = jl[-1]; j0 = jl; k = jl - 1; gap = 0
    while k >= 0:
        if touch[k]: j0 = k; gap = 0
        elif away[k] or not fin[k] and gap >= GAP: break
        else:
            gap += 1
            if gap > GAP: break
        k -= 1
    pre = np.flatnonzero(away[:j0])
    if not len(pre): kind = 'EDGE'
    else: kind = 'REV' if side[pre[-1]] == side[jf] else 'CONT'
    ja = jl + 1 + int(np.argmax(away[jl + 1:jf + 1]))                                  # the first minute after the visit that got R away (the launch)
    out.update(kind=kind, dwell=float(jl - j0 + 1), depart=float(ja - jl), age=float(t - jl), j_first=int(j0), j_last=int(jl)); return out


def selftest():
    ok = []; R = 2.0
    # price 90 -> rises through a zone at 100 (pauses 100-101 for 10 min) -> leaves up to 120 -> returns from above to touch at t
    c = np.r_[np.linspace(90, 99.5, 20), np.full(10, 100.5), np.linspace(101, 120, 10), np.linspace(120, 103, 20), [100.5]]
    h, l = c + 0.5, c - 0.5; t = len(c) - 1; m = memory(h, l, t, 99.0, 102.0, R)
    ok.append(('CONT: entered from below, left up, returning from above (D02)', m['kind'] == 'CONT' and m['dwell'] >= 10 and m['depart'] <= 5))
    c2 = np.r_[np.linspace(120, 101, 20), np.full(5, 100.5), np.linspace(101, 120, 10), np.linspace(120, 103, 20), [100.5]]; m2 = memory(c2 + .5, c2 - .5, len(c2) - 1, 99.0, 102.0, R)
    ok.append(('REV: came down, turned up at the zone, comes back down', m2['kind'] == 'REV'))
    c3 = np.r_[np.linspace(120, 104, 30), [100.5]]; m3 = memory(c3 + .5, c3 - .5, len(c3) - 1, 99.0, 102.0, R)
    ok.append(('NONE: never visited before', m3['kind'] == 'NONE'))
    hh = h.copy(); hh[t:] = np.nan; m4 = memory(hh, l, t, 99.0, 102.0, R)
    ok.append(('uses no bar at or after the touch', m4 == m))
    for nm, v in ok: print('PASS' if v else 'FAIL', nm)
    print(f'{sum(v for _, v in ok)}/{len(ok)} checks passed'); return all(v for _, v in ok)


G = {}
def run(args):
    tag, rows = args; B = G['B']; out = []
    for r in rows:
        k = G['idx'].get(r['td'])
        if k is None or k == 0: continue
        b, p = B[k], B[k - 1]; h = np.r_[p['h'], b['h']]; l = np.r_[p['l'], b['l']]; v = np.r_[p['v'], b['v']]
        R = max(F.R_FLOOR_TICKS * F.TICK, F.R_RES * r['adr']); tol = F.tol_of(r['adr']); t = NS + int(r['t'])
        m = memory(h, l, t, r['lo'] - tol, r['hi'] + tol, R)
        vol = np.nan
        if m['j_last'] >= 0:
            med = np.nanmedian(v[:t]); vol = np.nansum(v[m['j_first']:m['j_last'] + 1]) / med if med > 0 else np.nan
        out.append({'tag': tag, 'td': r['td'], 't': int(r['t']), 'sess': r['sess'], 'touch_n': r['touch_n'], 'rej': float(r['res'] == 'REJECT') if r['res'] != 'NONE' else np.nan, 'kind': m['kind'], 'dwell': m['dwell'],
                    'dwell_vol': vol, 'depart': m['depart'], 'age': m['age']})
    return out


def ci(A, B_, days, rng):
    a = A.groupby('td').rej.agg(['sum', 'count']).reindex(days).fillna(0).to_numpy(); b = B_.groupby('td').rej.agg(['sum', 'count']).reindex(days).fillna(0).to_numpy()
    st = np.arange(0, len(days), 5); bs = []
    for _ in range(2000):
        ix = np.concatenate([np.arange(x, min(x + 5, len(days))) for x in rng.choice(st, len(st))]); bs.append(a[ix, 0].sum() / a[ix, 1].sum() - b[ix, 0].sum() / b[ix, 1].sum())
    return a[:, 0].sum() / a[:, 1].sum(), b[:, 0].sum() / b[:, 1].sum(), np.percentile(bs, [2.5, 97.5])


def learn():
    print('look', M.log_look('Row 457 amendment G: LEVEL MEMORY (last visit kind CONT / REV, launch speed, dwell) vs hold, real + fake zones pooled (G1, G2)', 2), flush=True)
    a, z = FI.ERAS['learn']; path = os.path.join(F.ROOT, 'scratch', 'msm', 'ticks')
    allx = sorted(f[:-8] for f in os.listdir(os.path.join(path, 'NQ')) if f.endswith('.parquet') and f[:4].isdigit())
    i0 = max(0, next(i for i, x in enumerate(allx) if x >= a) - 2); ds = [x for x in allx[i0:] if x <= z]
    with Pool(4, initializer=L._init, initargs=(path,)) as P: B = [x for x in P.map(L.day_pass, ds, chunksize=4) if x is not None]
    B.sort(key=lambda x: x['d']); G['B'] = B; G['idx'] = {b['d']: i for i, b in enumerate(B)}
    jobs = []
    for tag in ('learn', 'learn_fake+0.37', 'learn_fake-0.37'):
        E = pd.read_parquet(os.path.join(M.OUT, f'{tag}_episodes.parquet')); E = E[E.res.isin(['BREAK', 'REJECT'])] if tag != 'learn' else E[E.res.isin(['BREAK', 'REJECT', 'NONE'])]
        recs = E[['td', 't', 'lo', 'hi', 'adr', 'sess', 'touch_n', 'res']].to_dict('records'); jobs += [(tag, recs[i:i + 500]) for i in range(0, len(recs), 500)]
    with Pool(4) as P: X = pd.DataFrame([x for r in P.map(run, jobs) for x in r])
    X.to_parquet(os.path.join(M.OUT, 'memory_learn.parquet')); X = X[X.kind.notna() & ~((X.tag == 'learn') & (X.rej.isna()))]; days = np.array(sorted(X.td.unique())); rng = np.random.default_rng(17)
    print('kinds:', X.kind.value_counts().to_dict())
    def show(lab, A, B_):
        ra, rb, c = ci(A, B_, days, rng); print(f'{lab:46s} {ra:.3f} (n {len(A):5d}) vs {rb:.3f} (n {len(B_):5d})  diff {ra-rb:+.3f} CI {c[0]:+.3f} {c[1]:+.3f}', flush=True)
    print('G1 (primary): REV vs CONT, all zones'); show('REV vs CONT', X[X.kind == 'REV'], X[X.kind == 'CONT'])
    f = X[X.kind.isin(['REV', 'CONT'])]; q = f.depart.quantile([1 / 3, 2 / 3]).to_numpy()
    print(f'G2: fast departure (<= {q[0]:.0f} min) vs slow (>= {q[1]:.0f} min)'); show('FAST vs SLOW launch', f[f.depart <= q[0]], f[f.depart >= q[1]])
    print('described:')
    show('REV vs NONE', X[X.kind == 'REV'], X[X.kind == 'NONE']); show('CONT vs NONE', X[X.kind == 'CONT'], X[X.kind == 'NONE'])
    qd = f.dwell_vol.quantile([1 / 3, 2 / 3]).to_numpy(); show('long business (dwell vol top third) vs short', f[f.dwell_vol >= qd[1]], f[f.dwell_vol <= qd[0]])
    t1 = X[X.touch_n == 1]; show('touch 1: REV vs CONT', t1[t1.kind == 'REV'], t1[t1.kind == 'CONT'])
    t1f = t1[t1.kind.isin(['REV', 'CONT'])]; q1 = t1f.depart.quantile([1 / 3, 2 / 3]).to_numpy(); show('touch 1: FAST vs SLOW launch', t1f[t1f.depart <= q1[0]], t1f[t1f.depart >= q1[1]])
    t1c = t1[t1.kind == 'CONT']; qc = t1c.depart.quantile([1 / 3, 2 / 3]).to_numpy(); show('touch 1 CONT (D02 type): fast vs slow launch', t1c[t1c.depart <= qc[0]], t1c[t1c.depart >= qc[1]])
    for tg, lab in (('learn', 'REAL zones'), ('fake', 'FAKE zones')):
        g = X[X.tag.str.contains('fake')] if tg == 'fake' else X[X.tag == 'learn']; show(f'{lab}: REV vs CONT', g[g.kind == 'REV'], g[g.kind == 'CONT'])
    for s in ('RTH', 'GLX'): g = X[X.sess == s]; show(f'{s}: REV vs CONT', g[g.kind == 'REV'], g[g.kind == 'CONT'])


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument('--phase', required=True, choices=['selftest', 'learn']); a = ap.parse_args()
    if a.phase == 'selftest': sys.exit(0 if selftest() else 1)
    learn()
