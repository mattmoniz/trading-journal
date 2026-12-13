"""Register row 457 amendment H: ROUND NUMBERS AS TUSSLE AREAS (the user's D02 read, 12-11).
ROUND = 100-point multiples vs PLACEBO = the same grid shifted +37 / +63, through the stage-1 episode machine (level_fight.find_episodes, hr-022).
Prereg docs/LEVEL_FIGHT_MODEL_PREREG_20261211.md amendment H.
Usage: scratch/.venv/bin/python -W ignore scripts/tape_state/level_fight_rounds.py --phase selftest | learn"""
import os, sys
import numpy as np, pandas as pd
from multiprocessing import Pool
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import level_fight as F, level_fight_inputs as FI, level_fight_models as M
L = F.L; T = F.T; NS, RS = F.NS, F.RS
STEP, WIN_ADR, TUSS = 100.0, 3.0, 15
ARMS = {'ROUND': 0.0, 'PLC37': 37.0, 'PLC63': 63.0}


def grid(ref, adr, off):
    """Lines p = k * STEP + off within ref +- WIN_ADR x adr."""
    lo, hi = ref - WIN_ADR * adr, ref + WIN_ADR * adr
    k0, k1 = int(np.floor((lo - off) / STEP)), int(np.ceil((hi - off) / STEP))
    return {f'G{k}': k * STEP + off for k in range(k0, k1 + 1) if lo <= k * STEP + off <= hi}


def tussle_facts(c, v, e, adr):
    """Facts over the first TUSS minutes after the touch minute t (inclusive): tussle flag, crossings of the line, relative volume."""
    t = e['t']; mid = (e['lo'] + e['hi']) / 2; cut = T.cut_sec(t * 60); avail = (cut - (t + 1) * 60) / 60
    out = {'avail': avail, 'tussle': np.nan, 'cross': np.nan, 'rvol': np.nan, 'mins': np.nan}
    if avail < TUSS: return out
    out['tussle'] = float(e['res'] == 'NONE' or (e['t_res'] is not None and e['t_res'] - t > TUSS))
    w = c[t:t + TUSS]; s = np.sign(w[np.isfinite(w)] - mid); s = s[s != 0]; out['cross'] = float((np.diff(s) != 0).sum()) if len(s) > 1 else 0.0
    med = np.nanmedian(v[:t]) if t > 10 else np.nan; out['rvol'] = float(np.nansum(v[t:t + TUSS]) / med) if med and med > 0 else np.nan
    out['mins'] = float(min(e['t_res'] - t if e['t_res'] is not None else F.HOLD, F.HOLD, avail)); return out


def arm_day(B, k, off):
    b = B[k]; pr = [np.nanmax(x['h']) - np.nanmin(x['l']) for x in B[max(0, k - 20):k] if np.isfinite(x['h']).any()]
    if len(pr) < 20: return []
    adr = float(np.mean(pr)); pc = B[k - 1]['c']; pc = pc[np.isfinite(pc)]
    if not len(pc): return []
    Z = F.zones_of(grid(float(pc[-1]), adr, off), adr)
    def zone_at(t):
        sess = T.sess_of(t * 60)
        if sess == 'GLX' and b['eoc'] and t < RS: return sess, []
        return sess, Z
    eps = F.find_episodes(b['o'], b['h'], b['l'], b['c'], zone_at, adr)
    for e in eps:
        e.update({'td': b['d'], 'adr': adr, 'off': off}); e.update(tussle_facts(b['c'], b['v'], e, adr))
        e['k500'] = bool(off == 0 and round((e['lo']) % 500, 6) == 0)
    return eps


G = {}


def run(k):
    B = G['B']; out = []
    for arm, off in ARMS.items():
        for e in arm_day(B, k, off): e['arm'] = arm; out.append(e)
    return out


def _init(B): G['B'] = B


def selftest():
    ok = []
    g = grid(20290.0, 100.0, 0.0); ok.append(('grid: 100s within +-300 of 20290', sorted(g.values()) == [20000.0 + 100 * i for i in range(6)]))
    g2 = grid(20290.0, 100.0, 37.0); ok.append(('placebo grid shifted +37', all(round(p % 100, 6) == 37 for p in g2.values()) and len(g2) == 6))
    c = np.full(NS, np.nan); c[100:200] = 1000 + 3 * np.sin(np.arange(100) / 2); v = np.full(NS, 10.0)
    e = {'t': 150, 'lo': 1000.0, 'hi': 1000.0, 'res': 'NONE', 't_res': None}
    f = tussle_facts(c, v, e, 100.0); ok.append(('chop at the line = tussle with crossings', f['tussle'] == 1.0 and f['cross'] >= 3 and abs(f['rvol'] - 15.0) < 1e-9))
    e2 = dict(e, res='BREAK', t_res=155); f2 = tussle_facts(c, v, e2, 100.0); ok.append(('resolved in 5 min = no tussle', f2['tussle'] == 0.0 and f2['mins'] == 5))
    v3 = v.copy(); v3[165:] = 1e6; f3 = tussle_facts(c, v3, e, 100.0)
    ok.append(('volume window is exactly t..t+14', abs(f3['rvol'] - 15.0) < 1e-9))
    for nm, x in ok: print('PASS' if x else 'FAIL', nm)
    print(f'{sum(x for _, x in ok)}/{len(ok)} checks passed'); return all(x for _, x in ok)


def ci_rate(A, B_, col, days, rng):
    a = A.groupby('td')[col].agg(['sum', 'count']).reindex(days).fillna(0).to_numpy(); b = B_.groupby('td')[col].agg(['sum', 'count']).reindex(days).fillna(0).to_numpy()
    st = np.arange(0, len(days), 5); bs = []
    for _ in range(2000):
        ix = np.concatenate([np.arange(x, min(x + 5, len(days))) for x in rng.choice(st, len(st))]); bs.append(a[ix, 0].sum() / a[ix, 1].sum() - b[ix, 0].sum() / b[ix, 1].sum())
    return a[:, 0].sum() / a[:, 1].sum(), b[:, 0].sum() / b[:, 1].sum(), np.percentile(bs, [2.5, 97.5])


def learn():
    print('look', M.log_look('Row 457 amendment H: ROUND NUMBERS (100-pt grid) vs +37/+63 placebo grid: tussle15 (H1), hold (H2), real levels containing a 100 (H3)', 3), flush=True)
    a, z = FI.ERAS['learn']; path = os.path.join(F.ROOT, 'scratch', 'msm', 'ticks')
    allx = sorted(f[:-8] for f in os.listdir(os.path.join(path, 'NQ')) if f.endswith('.parquet') and f[:4].isdigit())
    i0 = max(0, next(i for i, x in enumerate(allx) if x >= a) - 22); ds = [x for x in allx[i0:] if x <= z]
    with Pool(4, initializer=L._init, initargs=(path,)) as P: B = [x for x in P.map(L.day_pass, ds, chunksize=4) if x is not None]
    B.sort(key=lambda x: x['d']); ks = [k for k, b in enumerate(B) if a <= b['d'] <= z and k > 0]
    with Pool(4, initializer=_init, initargs=(B,)) as P: X = pd.DataFrame([e for r in P.map(run, ks, chunksize=8) for e in r])
    X['rej'] = np.where(X.res == 'NONE', np.nan, (X.res == 'REJECT').astype(float))
    X.to_parquet(os.path.join(M.OUT, 'rounds_learn.parquet'))
    Y = X[X.tussle.notna()]; days = np.array(sorted(X.td.unique())); rng = np.random.default_rng(23)
    print('episodes per arm:', X.arm.value_counts().to_dict(), '| with 15 min available:', Y.arm.value_counts().to_dict())
    def show(lab, A, B_, col):
        A, B_ = A[A[col].notna()], B_[B_[col].notna()]; ra, rb, c = ci_rate(A, B_, col, days, rng)
        print(f'{lab:52s} {ra:.3f} (n {len(A):6d}) vs {rb:.3f} (n {len(B_):6d})  diff {ra-rb:+.3f} CI {c[0]:+.3f} {c[1]:+.3f}', flush=True)
    R_, P_ = Y[Y.arm == 'ROUND'], Y[Y.arm != 'ROUND']
    print('H1 (primary): TUSSLE15 share, ROUND vs PLACEBO'); show('H1 tussle15 ROUND vs PLACEBO', R_, P_, 'tussle')
    print('H2: hold (REJECT share of resolved), ROUND vs PLACEBO'); show('H2 hold ROUND vs PLACEBO', X[X.arm == 'ROUND'], X[X.arm != 'ROUND'], 'rej')
    print('described:')
    for s in ('RTH', 'GLX'):
        show(f'{s} tussle15', R_[R_.sess == s], P_[P_.sess == s], 'tussle'); show(f'{s} hold', X[(X.arm == 'ROUND') & (X.sess == s)], X[(X.arm != 'ROUND') & (X.sess == s)], 'rej')
    show('500s vs PLACEBO tussle15', R_[R_.k500], P_, 'tussle'); show('other 100s vs PLACEBO tussle15', R_[~R_.k500], P_, 'tussle')
    show('500s vs PLACEBO hold', X[(X.arm == 'ROUND') & X.k500], X[X.arm != 'ROUND'], 'rej')
    show('touch 1 tussle15', R_[R_.touch_n == 1], P_[P_.touch_n == 1], 'tussle'); show('touch 2+ tussle15', R_[R_.touch_n > 1], P_[P_.touch_n > 1], 'tussle')
    mid = days[len(days) // 2]
    show('first half tussle15', R_[R_.td < mid], P_[P_.td < mid], 'tussle'); show('second half tussle15', R_[R_.td >= mid], P_[P_.td >= mid], 'tussle')
    for col in ('mins', 'cross', 'rvol'):
        print(f'  mean {col:5s}: ROUND {R_[col].mean():.2f}  PLACEBO {P_[col].mean():.2f}  (medians {R_[col].median():.2f} / {P_[col].median():.2f})')
    print('H3: real list-level episodes whose zone holds a 100-multiple vs not')
    E = pd.read_parquet(os.path.join(M.OUT, 'learn_episodes.parquet')); E = E[(E.td >= a) & (E.td <= z)].copy()
    tol = np.maximum(F.TOL_TICKS * F.TICK, F.TOL_ADR * E.adr); E['has100'] = np.floor((E.hi + tol) / STEP) * STEP >= E.lo - tol
    BB = {b['d']: b for b in B}; tf = [tussle_facts(BB[r.td]['c'], BB[r.td]['v'], {'t': int(r.t), 'lo': r.lo, 'hi': r.hi, 'res': r.res, 't_res': (None if pd.isna(r.t_res) else int(r.t_res))}, r.adr) if r.td in BB else {}
                                      for r in E.itertuples()]
    E = pd.concat([E.reset_index(drop=True), pd.DataFrame(tf)], axis=1); E['rej'] = np.where(E.res == 'NONE', np.nan, (E.res == 'REJECT').astype(float))
    print('  real episodes with a 100 in the zone:', int(E.has100.sum()), 'of', len(E))
    show('H3 tussle15 has100 vs not', E[E.has100], E[~E.has100], 'tussle'); show('H3 hold has100 vs not', E[E.has100], E[~E.has100], 'rej')
    S = E[E.lo == E.hi]; show('H3 single-price zones tussle15', S[S.has100], S[~S.has100], 'tussle'); show('H3 single-price zones hold', S[S.has100], S[~S.has100], 'rej')
    E.to_parquet(os.path.join(M.OUT, 'rounds_learn_real.parquet'))


# ---------------- amendment I: the round number as an AREA ----------------
ARM_ADR, WIN = 0.05, 60
AREA_CFG = [('500', w, off) for w in (0.08, 0.12, 0.16) for off in (0.0, 137.0, 263.0, 363.0)] + [('100', 0.06, off) for off in (0.0, 50.0)]


def area_events(o, h, l, c, p, W, A, R, gate):
    """One line p with area p +- W. gate(t) -> False to skip (roll guard). Events: entry minute t, approach side, DWELL60, CROSS60, exit kind / minute."""
    out = []; armed = False; t = 1
    while t < NS:
        if np.isfinite(c[t - 1]) and abs(c[t - 1] - p) >= W + A: armed = True
        if armed and np.isfinite(h[t]) and np.isfinite(l[t]) and h[t] >= p - W and l[t] <= p + W and np.isfinite(c[t - 1]) and gate(t):
            side = 1 if c[t - 1] > p else -1; armed = False
            avail = (T.cut_sec(t * 60) - (t + 1) * 60) / 60
            if avail >= WIN and t + WIN <= NS:
                w = c[t:t + WIN]; f = np.isfinite(w); d = np.abs(w - p)
                s = np.sign(w[f] - p); s = s[s != 0]
                ex = np.flatnonzero(f & (d >= W + R)); kind, em = 'STAYED', np.nan
                if len(ex): em = float(ex[0]); kind = 'THROUGH' if np.sign(w[ex[0]] - p) == -side else 'BACK'
                out.append({'t': t, 'side': side, 'dwell': float((f & (d <= W)).sum()), 'cross': float((np.diff(s) != 0).sum()) if len(s) > 1 else 0.0,
                            'exit': kind, 'exit_min': em, 'thru': (np.nan if kind == 'STAYED' else float(kind == 'THROUGH'))})
            t += WIN; continue
        t += 1
    return out


def run_area(k):
    B = G['B']; b = B[k]; pr = [np.nanmax(x['h']) - np.nanmin(x['l']) for x in B[max(0, k - 20):k] if np.isfinite(x['h']).any()]
    if len(pr) < 20: return []
    adr = float(np.mean(pr)); pc = B[k - 1]['c']; pc = pc[np.isfinite(pc)]
    if not len(pc): return []
    ref = float(pc[-1]); R = max(F.R_FLOOR_TICKS * F.TICK, F.R_RES * adr); A = ARM_ADR * adr; out = []
    gate = lambda t: not (T.sess_of(t * 60) == 'GLX' and b['eoc'] and t < RS)
    for grid_name, wf, off in AREA_CFG:
        step = 500.0 if grid_name == '500' else 100.0; W = wf * adr
        k0, k1 = int(np.floor((ref - 3 * adr - off) / step)), int(np.ceil((ref + 3 * adr - off) / step))
        for kk in range(k0, k1 + 1):
            p = kk * step + off
            if abs(p - ref) > 3 * adr: continue
            for e in area_events(b['o'], b['h'], b['l'], b['c'], p, W, A, R, gate):
                e.update({'td': b['d'], 'adr': adr, 'grid': grid_name, 'wf': wf, 'off': off, 'p': p, 'sess': T.sess_of(e['t'] * 60),
                          'k1000': bool(off == 0 and grid_name == '500' and round(p % 1000, 6) == 0)}); out.append(e)
    return out


def area_selftest():
    ok = []; p, W, A, R = 1000.0, 30.0, 10.0, 15.0; g = lambda t: True
    c = np.full(NS, np.nan); c[100:120] = np.linspace(1100, 1035, 20); n = 80; c[120:200] = p + 25 * np.sin(np.arange(n) / 4)
    o = np.r_[np.nan, c[:-1]]; h, l = np.fmax(o, c) + 1, np.fmin(o, c) - 1; E = area_events(o, h, l, c, p, W, A, R, g)
    e = E[0] if E else {}
    ok.append(('area fight: one event, stays inside, many crossings', len(E) == 1 and e['exit'] == 'STAYED' and e['dwell'] >= 55 and e['cross'] >= 4 and e['side'] == 1))
    c2 = c.copy(); c2[120:200] = np.linspace(1030, 800, 80); o2 = np.r_[np.nan, c2[:-1]]; E2 = area_events(o2, np.fmax(o2, c2) + 1, np.fmin(o2, c2) - 1, c2, p, W, A, R, g)
    ok.append(('slice through: THROUGH exit, short dwell', len(E2) >= 1 and E2[0]['exit'] == 'THROUGH' and E2[0]['dwell'] < 25))
    c3 = c.copy(); c3[120:200] = np.r_[np.linspace(1030, 1010, 10), np.linspace(1012, 1090, 70)]; o3 = np.r_[np.nan, c3[:-1]]; E3 = area_events(o3, np.fmax(o3, c3) + 1, np.fmin(o3, c3) - 1, c3, p, W, A, R, g)
    ok.append(('turn back: BACK exit', len(E3) >= 1 and E3[0]['exit'] == 'BACK'))
    cc = c.copy(); cc[200:] = np.nan; E4 = area_events(np.r_[np.nan, cc[:-1]], h, l, cc, p, W, A, R, g)
    ok.append(('window is exactly the 60 minutes from entry', bool(E4) and E4[0]['dwell'] == e.get('dwell')))
    for nm, x in ok: print('PASS' if x else 'FAIL', nm)
    print(f'{sum(x for _, x in ok)}/{len(ok)} area checks passed'); return all(x for _, x in ok)


def area_learn():
    print('look', M.log_look('Row 457 amendment I: ROUND NUMBER AS AN AREA (500s +- 0.12 ADR) vs +137/+263/+363 placebo: dwell60 (I1), crossings (I2), through share (I3)', 3), flush=True)
    a, z = FI.ERAS['learn']; path = os.path.join(F.ROOT, 'scratch', 'msm', 'ticks')
    allx = sorted(f[:-8] for f in os.listdir(os.path.join(path, 'NQ')) if f.endswith('.parquet') and f[:4].isdigit())
    i0 = max(0, next(i for i, x in enumerate(allx) if x >= a) - 22); ds = [x for x in allx[i0:] if x <= z]
    with Pool(4, initializer=L._init, initargs=(path,)) as P: B = [x for x in P.map(L.day_pass, ds, chunksize=4) if x is not None]
    B.sort(key=lambda x: x['d']); ks = [k for k, b in enumerate(B) if a <= b['d'] <= z and k > 0]
    with Pool(4, initializer=_init, initargs=(B,)) as P: X = pd.DataFrame([e for r in P.map(run_area, ks, chunksize=8) for e in r])
    X.to_parquet(os.path.join(M.OUT, 'rounds_area_learn.parquet')); days = np.array(sorted(X.td.unique())); rng = np.random.default_rng(29)
    def show(lab, A_, B_, col):
        A_, B_ = A_[A_[col].notna()], B_[B_[col].notna()]; ra, rb, ci = ci_rate(A_, B_, col, days, rng)
        print(f'{lab:46s} {ra:7.3f} (n {len(A_):5d}) vs {rb:7.3f} (n {len(B_):5d})  diff {ra-rb:+.3f} CI {ci[0]:+.3f} {ci[1]:+.3f}', flush=True)
    for wf in (0.12, 0.08, 0.16):
        S = X[(X.grid == '500') & (X.wf == wf)]; Rr, Pp = S[S.off == 0], S[S.off != 0]
        print(f'--- 500 grid, W = {wf} ADR' + ('  (PRIMARY)' if wf == 0.12 else '  (described)'))
        show('I1 dwell60 (minutes inside the area)', Rr, Pp, 'dwell'); show('I2 cross60 (side changes)', Rr, Pp, 'cross'); show('I3 through share of exits', Rr, Pp, 'thru')
        print(f'   exit mix ROUND {Rr.exit.value_counts(normalize=True).round(3).to_dict()}  PLACEBO {Pp.exit.value_counts(normalize=True).round(3).to_dict()}')
        if wf == 0.12:
            show('1000s dwell60', Rr[Rr.k1000], Pp, 'dwell'); show('other 500s dwell60', Rr[~Rr.k1000], Pp, 'dwell')
            for s in ('RTH', 'GLX'): show(f'{s} dwell60', Rr[Rr.sess == s], Pp[Pp.sess == s], 'dwell'); show(f'{s} through', Rr[Rr.sess == s], Pp[Pp.sess == s], 'thru')
            mid = days[len(days) // 2]; show('first half dwell60', Rr[Rr.td < mid], Pp[Pp.td < mid], 'dwell'); show('second half dwell60', Rr[Rr.td >= mid], Pp[Pp.td >= mid], 'dwell')
    S = X[X.grid == '100']; print('--- 100 grid, W = 0.06 ADR, placebo +50 (described)')
    show('dwell60', S[S.off == 0], S[S.off != 0], 'dwell'); show('cross60', S[S.off == 0], S[S.off != 0], 'cross'); show('through', S[S.off == 0], S[S.off != 0], 'thru')


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument('--phase', required=True, choices=['selftest', 'learn', 'area_selftest', 'area']); a = ap.parse_args()
    if a.phase == 'selftest': sys.exit(0 if selftest() else 1)
    if a.phase == 'area_selftest': sys.exit(0 if area_selftest() else 1)
    if a.phase == 'area': area_learn()
    else: learn()
