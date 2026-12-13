"""Register row 457 amendment F: volume-profile SHELF edges as levels (the user's D02 read). ONP = overnight profile edges (RTH), PDP = prior RTH profile edges.
Reuses level_fight.find_episodes (stage 1) with zones from shelf edges; fakes shifted +-0.37 ADR20. Prereg docs/LEVEL_FIGHT_MODEL_PREREG_20261211.md amendment F.
Usage: scratch/.venv/bin/python -W ignore scripts/tape_state/level_fight_shelves.py --phase selftest | learn"""
import os, sys
import numpy as np, pandas as pd
from multiprocessing import Pool
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import level_fight as F, level_fight_inputs as FI, level_fight_models as M
L, T = F.L, F.T; NS, RS, TICK = F.NS, F.RS, F.TICK; RTH_END = L.RTH_END; SHIFT, CLEAN = 0.37, 0.06; G = {}


def profile(h, l, v):
    """Minute volume spread evenly across each bar's high-low range (hr-021) on a tick grid. Returns (p0, vol per tick bin)."""
    k = np.isfinite(h) & np.isfinite(l) & np.isfinite(v) & (v > 0)
    if k.sum() < 30: return None, None
    hi, lo, vv = np.rint(h[k] / TICK).astype(int), np.rint(l[k] / TICK).astype(int), v[k]; p0 = lo.min(); n = hi.max() - p0 + 1
    d = np.zeros(n + 1); w = vv / (hi - lo + 1); np.add.at(d, lo - p0, w); np.add.at(d, hi - p0 + 1, -w)
    return p0, np.cumsum(d)[:n]


def shelf_edges(p0, prof, adr):
    """LOCAL CONTRAST edges (amendment F revision): r(x) = log(mean volume in (x, x + w] / mean volume in [x - w, x)), w = 0.02 ADR20, on the profile
    smoothed with half-width 0.005 ADR20. Edges = local extrema of |r| (non-maximum suppression within w) in the top 5% of this profile's own |r| and at
    least log 2. thin_dir +1 = thin ABOVE (volume drops going up). Both windows must lie inside the profile."""
    if prof is None or len(prof) < 10: return []
    hw = max(1, int(round(0.005 * adr / TICK))); ker = np.r_[np.arange(1, hw + 2), np.arange(hw, 0, -1)].astype(float); ker /= ker.sum()
    S = np.convolve(prof, ker, mode='same') + 1e-9; w = max(2, int(round(0.02 * adr / TICK))); n = len(S)
    if n <= 2 * w + 2: return []
    c = np.r_[0.0, np.cumsum(S)]; x = np.arange(w, n - w); up = (c[x + w + 1] - c[x + 1]) / w; dn = (c[x] - c[x - w]) / w
    r = np.log(up / dn); a = np.abs(r); thr = max(np.log(2.0), np.quantile(a, 0.95)); out = []
    for i in np.argsort(-a):
        if a[i] < thr: break
        if any(abs(i - j) <= w for j, _ in out): continue
        out.append((i, -1 if r[i] > 0 else 1))                                        # volume rises going up -> thin below (-1)
    return [((p0 + x[i]) * TICK, d) for i, d in out]


def day_levels(B, k, adr):
    """{'RTH': [(px, thin, fam)], 'GLX': [...]} known before each session (ONP frozen at 09:30; PDP from the prior RTH, same contract)."""
    b = B[k]; p = B[k - 1]; out = {'RTH': [], 'GLX': []}
    if not b['eoc'] and np.isfinite(b['h'][:RS]).sum() >= 300:
        p0, pr = profile(b['h'][:RS], b['l'][:RS], b['v'][:RS]); out['RTH'] += [(x, d, 'ONP') for x, d in shelf_edges(p0, pr, adr)]
    if p['code'] == b['code']:
        p0, pr = profile(p['h'][RS:RTH_END], p['l'][RS:RTH_END], p['v'][RS:RTH_END]); e = [(x, d, 'PDP') for x, d in shelf_edges(p0, pr, adr)]
        out['RTH'] += e; out['GLX'] += e
    return out


def run_day(arg):
    k, sh = arg; B = G['B']; b = B[k]; pr = [np.nanmax(x['h']) - np.nanmin(x['l']) for x in B[max(0, k - 20):k] if np.isfinite(x['h']).any()]
    if len(pr) < 20 or k < 1: return []
    adr = float(np.mean(pr)); lv = day_levels(B, k, adr); real = {s: [x for x, _, _ in v] for s, v in lv.items()}; Z = {}
    for s, v in lv.items():
        lvl = {f'{fam}{"U" if d > 0 else "D"}_{i}': x + sh * adr for i, (x, d, fam) in enumerate(v)}
        if sh != 0: lvl = {n: x for n, x in lvl.items() if all(abs(x - r) >= CLEAN * adr for r in real[s])}
        Z[s] = F.zones_of(lvl, adr)
    def zone_at(t):
        s = T.sess_of(t * 60)
        if s == 'GLX' and b['eoc'] and t < RS: return s, []
        return s, Z.get(s, [])
    out = []
    for e in F.find_episodes(b['o'], b['h'], b['l'], b['c'], zone_at, adr):
        if e['res'] == 'NONE': continue
        nm = e['names'].split(','); fam = {n[:3] for n in nm}; thin = {1 if n[3] == 'U' else -1 for n in nm}
        out.append({'td': b['d'], 'sess': e['sess'], 'fam': fam.pop() if len(fam) == 1 else 'MIX', 'from_thin': (e['side'] in thin) if len(thin) == 1 else np.nan,
                    'rej': e['res'] == 'REJECT', 'dur': e['duration'], 'mfe': e.get('mfe_adr', np.nan), 'touch_n': e['touch_n']})
    return out


def compare(R, Fk, lab, days, rng, col='rej'):
    A = R.groupby('td')[col].agg(['sum', 'count']).reindex(days).fillna(0).to_numpy(); B_ = Fk.groupby('td')[col].agg(['sum', 'count']).reindex(days).fillna(0).to_numpy()
    st = np.arange(0, len(days), 5); bs = []
    for _ in range(2000):
        ix = np.concatenate([np.arange(x, min(x + 5, len(days))) for x in rng.choice(st, len(st))]); bs.append(A[ix, 0].sum() / A[ix, 1].sum() - B_[ix, 0].sum() / B_[ix, 1].sum())
    lo, hi = np.percentile(bs, [2.5, 97.5])
    print(f'{lab:34s} real {A[:,0].sum()/A[:,1].sum():.3f} (n {int(A[:,1].sum()):5d})  clean fake {B_[:,0].sum()/B_[:,1].sum():.3f} (n {int(B_[:,1].sum()):5d})  diff {A[:,0].sum()/A[:,1].sum()-B_[:,0].sum()/B_[:,1].sum():+.3f} CI {lo:+.3f} {hi:+.3f}', flush=True)
    return lo, hi


def selftest():
    ok = []
    h = np.r_[np.full(60, 110.0), np.full(10, 125.0), np.full(60, 140.0)]; l = h - 5; v = np.r_[np.full(60, 100.0), np.full(10, 5.0), np.full(60, 100.0)]
    p0, pr = profile(h, l, v)
    ok.append(('profile conserves volume (spread over the bar range)', abs(pr.sum() - v.sum()) < 1e-6))
    E = shelf_edges(p0, pr, 100.0)
    ok.append(('two shelves (105-110, 135-140) with a thin gap: an edge near 110 thin above, an edge near 135 thin below',
               any(abs(x - 110) <= 2 and d == 1 for x, d in E) and any(abs(x - 135) <= 2 and d == -1 for x, d in E)))
    ok.append(('profile extremes are not edges (both windows must lie inside the profile)', all(106 < x < 139 for x, _ in E)))
    for nm, v_ in ok: print('PASS' if v_ else 'FAIL', nm)
    print(f'{sum(v_ for _, v_ in ok)}/{len(ok)} checks passed'); return all(v_ for _, v_ in ok)


def learn():
    print('look', M.log_look('Row 457 amendment F: PROFILE SHELF edges (ONP overnight, PDP prior RTH) real vs clean-fake hold, from the thin side (H1 / H2)', 2), flush=True)
    a, z = FI.ERAS['learn']; path = os.path.join(F.ROOT, 'scratch', 'msm', 'ticks')
    allx = sorted(f[:-8] for f in os.listdir(os.path.join(path, 'NQ')) if f.endswith('.parquet') and f[:4].isdigit())
    i0 = max(0, next(i for i, x in enumerate(allx) if x >= a) - 50); ds = [x for x in allx[i0:] if x <= z]
    with Pool(4, initializer=L._init, initargs=(path,)) as P: B = [x for x in P.map(L.day_pass, ds, chunksize=4) if x is not None]
    B.sort(key=lambda x: x['d']); G['B'] = B; ks = [k for k, b in enumerate(B) if a <= b['d'] <= z]
    with Pool(4) as P:
        R = pd.DataFrame([x for r in P.map(run_day, [(k, 0.0) for k in ks], chunksize=8) for x in r])
        Fk = pd.DataFrame([x for sh in (SHIFT, -SHIFT) for r in P.map(run_day, [(k, sh) for k in ks], chunksize=8) for x in r])
    R.to_parquet(os.path.join(M.OUT, 'shelves_learn_real.parquet')); Fk.to_parquet(os.path.join(M.OUT, 'shelves_learn_fake.parquet'))
    days = np.array(sorted(set(R.td) | set(Fk.td))); rng = np.random.default_rng(11)
    for x in (R, Fk): x['rej'] = x.rej.astype(float)
    sel = lambda X, fam, s, th: X[(X.fam == fam) & (X.sess == s) & (X.from_thin == th)]
    print('H1 (primary):'); compare(sel(R, 'ONP', 'RTH', True), sel(Fk, 'ONP', 'RTH', True), 'ONP RTH from thin', days, rng)
    print('H2:')
    for s in ('RTH', 'GLX'): compare(sel(R, 'PDP', s, True), sel(Fk, 'PDP', s, True), f'PDP {s} from thin', days, rng)
    print('described:')
    for fam, s in (('ONP', 'RTH'), ('PDP', 'RTH'), ('PDP', 'GLX')): compare(sel(R, fam, s, False), sel(Fk, fam, s, False), f'{fam} {s} from thick', days, rng)
    for fam, s in (('ONP', 'RTH'), ('PDP', 'RTH'), ('PDP', 'GLX')):
        for th in (True, False):
            r, f = sel(R, fam, s, th), sel(Fk, fam, s, th)
            print(f'  {fam} {s} from {"thin " if th else "thick"} duration median real {r.dur.median():.0f} fake {f.dur.median():.0f} | mean MFE real {r.mfe.mean():.4f} fake {f.mfe.mean():.4f} ADR')


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument('--phase', required=True, choices=['selftest', 'learn']); a = ap.parse_args()
    if a.phase == 'selftest': sys.exit(0 if selftest() else 1)
    learn()
