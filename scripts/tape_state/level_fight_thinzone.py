"""Register row 457 amendment R: THE THIN-ZONE RUN (the user's D12 / D15 / D24 "thin shelf, price will break through").
A thin zone = the gap between two volume-profile shelf edges facing each other (F's contrast detector, unchanged). ENTER = a minute close at least tol inside
the zone after a close on the thick side; CROSS = price reaches the far side before trading back out (90 min / cut). Fakes = the same zone shifted +-0.37 ADR20
(clean). R1 cross rate real - fake; R2 trade (stop back out, target far side) net / ADR20; R3 "gravitates": from 0.03-0.10 ADR20 outside, reach the edge in 60 min.
Prereg docs/LEVEL_FIGHT_MODEL_PREREG_20261211.md amendment R.
Usage: scratch/.venv/bin/python -W ignore scripts/tape_state/level_fight_thinzone.py --phase selftest | build | count | fit"""
import os, sys, json
import numpy as np, pandas as pd
from multiprocessing import Pool
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import level_fight as F, level_fight_inputs as FI, level_fight_models as M, level_fight_shelves as SH
L, T = F.L, F.T; RS, TICK, RTH_END = F.RS, F.TICK, F.L.RTH_END
SHIFT, CLEAN, MINW, HOLD, COST, SLIP = 0.37, 0.06, 0.02, 90, 1.0, 0.25
G = {}; OUT = os.path.join(M.OUT, 'thinzone_learn.parquet')


def zones(edges, adr):
    """Pairs of facing edges of the SAME family: thin above at x1 -> nearest thin-below edge above it (dir +1); mirror for dir -1. Width >= 0.02 ADR20."""
    out = []
    for fam in {f for _, _, f in edges}:
        E = sorted((x, d) for x, d, f in edges if f == fam)
        for x1, d in E:
            far = [x for x, dd in E if dd == -d and (x - x1) * d > 0]
            if not far: continue
            x2 = min(far, key=lambda x: abs(x - x1))
            if abs(x2 - x1) >= MINW * adr: out.append((x1, x2, d, fam))
    return out


def walk(o, h, l, c, z, s0, s1, tol, adr, cut):
    """ENTER events of zone z = (x1, x2, dir) in slots [s0, s1): each with CROSS (far side before back out, conservative on a shared bar), duration and the R2 trade."""
    x1, x2, d, _ = z; ev = []; k = s0 + 1
    while k < s1:
        if not (np.isfinite(c[k]) and np.isfinite(c[k - 1])) or not ((c[k - 1] - x1) * d < 0 and (c[k] - x1) * d >= tol and (x2 - c[k]) * d > 0): k += 1; continue
        end = min(k + HOLD, cut); cross = 0; dur = np.nan; j_end = k
        for j in range(k + 1, end + 1):
            if not np.isfinite(h[j]): continue
            far = (h[j] >= x2) if d > 0 else (l[j] <= x2); back = (l[j] <= x1 - tol) if d > 0 else (h[j] >= x1 + tol)
            if back: j_end = j; break
            if far: cross = 1; dur = j - k; j_end = j; break
            j_end = j
        r2 = trade(o, h, l, c, k + 1, end, d, x1 - d * tol, x2 - d * TICK)
        ev.append({'k': k, 'cross': cross, 'dur': dur, 'r2': r2 / adr if r2 is not None else np.nan})
        k = j_end + 1                                                             # one open event per zone; the next needs a fresh close on the thick side
    return ev


def trade(o, h, l, c, e, end, d, stop, tgt):
    """R2: entry open[e] + 1 tick; stop (gap -> the open, cv-030), limit target 1 tick through; stop first on a shared bar; cap = last close."""
    if e > end or not np.isfinite(o[e]): return None
    entry = o[e] + d * TICK
    if (entry - stop) * d <= 0 or (tgt - entry) * d <= 0: return None
    last = None
    for j in range(e, end + 1):
        if not np.isfinite(h[j]): continue
        hit_s = (l[j] <= stop) if d > 0 else (h[j] >= stop)
        if hit_s:
            px = stop if j == e or (o[j] - stop) * d > 0 else o[j]
            return d * (px - d * SLIP - entry) - COST
        if ((h[j] >= tgt + TICK) if d > 0 else (l[j] <= tgt - TICK)): return d * (tgt - entry) - COST
        last = c[j]
    return d * (last - d * SLIP - entry) - COST if last is not None else None


def gravit(h, l, c, z, s0, s1, adr):
    """R3: the first close in [s0, s1) on the thick side at 0.03-0.10 ADR20 from x1; 1 if price trades to x1 within 60 minutes."""
    x1, _, d, _ = z
    for k in range(s0, s1):
        if not np.isfinite(c[k]): continue
        dist = (x1 - c[k]) * d
        if 0.03 * adr <= dist <= 0.10 * adr:
            seg = range(k + 1, min(k + 60, RTH_END - 1) + 1)
            return int(any(np.isfinite(h[j]) and ((h[j] >= x1) if d > 0 else (l[j] <= x1)) for j in seg))
    return None


def run_day(k):
    B = G['B']; b = B[k]; pr = [np.nanmax(x['h']) - np.nanmin(x['l']) for x in B[max(0, k - 20):k] if np.isfinite(x['h']).any()]
    if len(pr) < 20 or k < 1: return []
    adr = float(np.mean(pr)); tol = F.tol_of(adr); lv = SH.day_levels(B, k, adr); o, h, l, c = b['o'], b['h'], b['l'], b['c']; rows = []
    win = {'GLX': (0, RS), 'RTH': (RS + 5, RTH_END)}
    for s, edges in lv.items():
        if s == 'GLX' and b['eoc']: continue
        real = [x for x, _, _ in edges]; s0, s1 = win[s]
        for kind, sh in (('real', 0.0), ('fake', SHIFT), ('fake', -SHIFT)):
            for z in zones(edges, adr):
                zz = (z[0] + sh * adr, z[1] + sh * adr, z[2], z[3])
                if sh != 0 and not all(min(abs(zz[0] - r), abs(zz[1] - r)) >= CLEAN * adr for r in real): continue
                base = {'td': b['d'], 'sess': s, 'fam': z[3], 'kind': kind, 'w_adr': abs(z[1] - z[0]) / adr}
                for n, e in enumerate(walk(o, h, l, c, zz, s0, s1, tol, adr, RTH_END - 1)):
                    rows.append(dict(base, test='R1', nth=n + 1, clock=e['k'], cross=e['cross'], dur=e['dur'], r2=e['r2']))
                g = gravit(h, l, c, zz, s0, s1, adr)
                if g is not None: rows.append(dict(base, test='R3', nth=1, clock=np.nan, cross=g, dur=np.nan, r2=np.nan))
    return rows


def build():
    print('look', F.log_look('Row 457 amendment R build: thin-zone ENTER events (cross to the far side, R2 trade) and gravitation (R3), real vs clean fake zones; outcomes in the same pass',
                             'NQ minute bars 2023-04..2025-06 (LEARN)', 0), flush=True)
    a, z = FI.ERAS['learn']; path = os.path.join(F.ROOT, 'scratch', 'msm', 'ticks')
    allx = sorted(f[:-8] for f in os.listdir(os.path.join(path, 'NQ')) if f.endswith('.parquet') and f[:4].isdigit())
    i0 = max(0, next(i for i, x in enumerate(allx) if x >= a) - 50); ds = [x for x in allx[i0:] if x <= z]
    with Pool(4, initializer=L._init, initargs=(path,)) as P: B = [x for x in P.map(L.day_pass, ds, chunksize=4) if x is not None]
    B.sort(key=lambda x: x['d']); G['B'] = B; SH.G['B'] = B; ks = [k for k, b in enumerate(B) if a <= b['d'] <= z]
    with Pool(4) as P: R = pd.DataFrame([x for r in P.map(run_day, ks, chunksize=8) for x in r])
    R.to_parquet(OUT); print('saved', len(R), R.groupby(['test', 'kind']).size().to_dict(), flush=True)


def count():
    """R0 before outcomes: events, zones per day, widths, by session; no cross / r2 column is read."""
    X = pd.read_parquet(OUT, columns=['td', 'sess', 'fam', 'kind', 'test', 'w_adr', 'nth']); r = {}
    for (t, k), g in X.groupby(['test', 'kind']):
        r[f'{t}_{k}'] = {'n': int(len(g)), 'days': int(g.td.nunique()), 'by_sess': g.sess.value_counts().to_dict(), 'by_fam': g.fam.value_counts().to_dict(),
                         'w_adr_median': round(float(g.w_adr.median()), 4), 'first_entries': int((g.nth == 1).sum())}
    json.dump(r, open(os.path.join(M.OUT, 'thinzone_count.json'), 'w'), indent=1); print(json.dumps(r, indent=1))


def fit():
    print('look', F.log_look('Row 457 amendment R fit: R1 cross rate real - fake, R2 trade net / ADR20, R3 gravitation; described splits', 'thinzone_learn (LEARN)', 0), flush=True)
    X = pd.read_parquet(OUT); X['cross'] = X.cross.astype(float); days = np.array(sorted(X.td.unique())); out = {}
    def cmp(lab, D, col):
        rng = np.random.default_rng(11); Rr, Fk = D[D.kind == 'real'], D[D.kind == 'fake']
        Rr, Fk = Rr[Rr[col].notna()], Fk[Fk[col].notna()]
        if len(Rr) < 30 or len(Fk) < 30: print(lab, 'too few', len(Rr), len(Fk)); return None
        lo, hi = SH.compare(Rr, Fk, lab, days, rng, col=col)
        out[lab] = {'real': round(float(Rr[col].mean()), 5), 'n_real': int(len(Rr)), 'fake': round(float(Fk[col].mean()), 5), 'n_fake': int(len(Fk)),
                    'diff': round(float(Rr[col].mean() - Fk[col].mean()), 5), 'ci': [round(float(lo), 5), round(float(hi), 5)]}
        return lo
    R1, R3 = X[X.test == 'R1'], X[X.test == 'R3']
    print('R1 (primary): cross rate'); lo1 = cmp('R1 all', R1, 'cross')
    print('R2: trade net / ADR20'); cmp('R2 all', R1, 'r2')
    print('R3: gravitation'); cmp('R3 all', R3, 'cross')
    print('described:')
    for s in ('RTH', 'GLX'):
        for lab, D, col in (('R1', R1, 'cross'), ('R2', R1, 'r2'), ('R3', R3, 'cross')): cmp(f'{lab} {s}', D[D.sess == s], col)
    for fam in ('ONP', 'PDP'): cmp(f'R1 {fam}', R1[R1.fam == fam], 'cross'); cmp(f'R2 {fam}', R1[R1.fam == fam], 'r2')
    q = R1.w_adr.quantile([1 / 3, 2 / 3]).to_numpy()
    for nm, m in (('narrow', R1.w_adr <= q[0]), ('mid', (R1.w_adr > q[0]) & (R1.w_adr <= q[1])), ('wide', R1.w_adr > q[1])): cmp(f'R1 width {nm}', R1[m], 'cross'); cmp(f'R2 width {nm}', R1[m], 'r2')
    cmp('R1 first entry', R1[R1.nth == 1], 'cross'); cmp('R1 later entries', R1[R1.nth > 1], 'cross')
    for k in ('real', 'fake'): out[f'dur_median_{k}'] = float(R1[(R1.kind == k) & (R1.cross == 1)].dur.median())
    out['R1_pass'] = bool(lo1 is not None and lo1 > 0)
    json.dump(out, open(os.path.join(M.OUT, 'thinzone_fit.json'), 'w'), indent=1); print('R1_pass', out['R1_pass'], '| median minutes to cross real / fake', out['dur_median_real'], out['dur_median_fake'])


def selftest():
    ok = []
    E = [(100.0, 1, 'ONP'), (120.0, -1, 'ONP'), (90.0, -1, 'PDP'), (130.0, 1, 'ONP')]
    Z = zones(E, 100.0)
    ok.append(('zones pair facing edges of the same family: (100 -> 120, up) and (120 -> 100, down); PDP edge alone makes none',
               sorted((a, b, d) for a, b, d, _ in Z) == [(100.0, 120.0, 1), (120.0, 100.0, -1)]))
    n = 40; c = np.full(n, 98.0); c[5] = 102.0; c[6:10] = [104, 108, 112, 116]; h = c + 1; l = c - 1; o = c.copy(); h[9] = 121
    ev = walk(o, h, l, c, (100.0, 120.0, 1, 'ONP'), 1, n - 1, 1.5, 100.0, n - 1)
    ok.append(('entry at the close 2 inside after a thick-side close; crosses to 120 at bar 9', len(ev) >= 1 and ev[0]['k'] == 5 and ev[0]['cross'] == 1 and ev[0]['dur'] == 4))
    c2 = np.full(n, 98.0); c2[5] = 102.0; c2[6] = 97.0; h2 = c2 + 1; l2 = c2 - 1; o2 = c2.copy()
    ev2 = walk(o2, h2, l2, c2, (100.0, 120.0, 1, 'ONP'), 1, n - 1, 1.5, 100.0, n - 1)
    ok.append(('back out below 98.5 first -> not crossed', len(ev2) == 1 and ev2[0]['cross'] == 0))
    r = trade(o, h, l, c, 6, n - 1, 1, 98.5, 119.75)
    ok.append(('R2: entry 104.25, target 119.75 hit (h 121 >= 120) -> net 15.5 - 1 = 14.5', r is not None and abs(r - (119.75 - 104.25 - 1.0)) < 1e-9))
    rs = trade(o2, h2, l2, c2, 6, n - 1, 1, 98.5, 119.75)
    ok.append(('R2: entry at 97.25 already past the stop -> void', rs is None))
    g = gravit(h, l, c, (105.0, 120.0, 1, 'ONP'), 0, n - 1, 100.0)
    ok.append(('R3: close 98 is 7 (0.07 ADR) below x1 105 -> reaches 105 later -> 1', g == 1))
    for nm, v in ok: print(('PASS ' if v else 'FAIL ') + nm)
    print(f'{sum(v for _, v in ok)}/{len(ok)}'); return all(v for _, v in ok)


if __name__ == '__main__':
    ph = sys.argv[sys.argv.index('--phase') + 1] if '--phase' in sys.argv else 'selftest'
    {'selftest': selftest, 'build': build, 'count': count, 'fit': fit}[ph]()
