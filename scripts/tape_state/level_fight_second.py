"""Register row 457 amendment L: THE SECOND ATTEMPT (overshoot -> small recoil -> push again; the user's read, 12-11). A STUDY, not a trade rule.
Starts from amendment K's touches with a BACKUP after an overshoot > 0 (overshoot_learn.parquet). Minute bars only (box_break_location.day_pass).
Prereg docs/LEVEL_FIGHT_MODEL_PREREG_20261211.md amendment L. Usage: scratch/.venv/bin/python -W ignore scripts/tape_state/level_fight_second.py --phase selftest | learn"""
import os, sys
import numpy as np, pandas as pd
from multiprocessing import Pool
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import level_fight as F, level_fight_inputs as FI, level_fight_models as M
from level_fight_rounds import ci_rate
L = F.L; T = F.T; NS = F.NS; GAP, OUTW, HELDW = 30, 60, 30


def second(o, h, l, c, e):
    """e: td, t, side, lo, hi, adr, bk_min (BACKUP minute offset). Returns the attempt-2 facts."""
    s, t, adr = int(e['side']), int(e['t']), float(e['adr']); R = max(F.R_FLOOR_TICKS * F.TICK, F.R_RES * adr)
    near, far = (e['hi'], e['lo']) if s > 0 else (e['lo'], e['hi']); ub = t + int(e['bk_min']); cut = T.cut_sec(ub * 60)
    out = {'kind': 'DRIFTED', 'recoil': 0.0, 'gap': np.nan, 'res2': None, 'dur2': np.nan, 'held2': np.nan, 'brk2': np.nan, 'sp2': np.nan}
    rec = 0.0; a2 = None
    for u in range(ub + 1, min(NS, ub + 1 + GAP)):
        if (u + 1) * 60 > cut + 60: out['kind'] = 'CUT'; return out
        if not np.isfinite(h[u]): continue
        if (l[u] <= near) if s > 0 else (h[u] >= near): a2 = u; break
        rec = max(rec, (h[u] - near) if s > 0 else (near - l[u]))
        if np.isfinite(c[u]) and s * (c[u] - near) >= 2 * R: out.update(kind='ESCAPED', recoil=rec / adr); return out
    out['recoil'] = rec / adr
    if a2 is None: return out
    out.update(kind='ATTEMPT2', gap=float(a2 - ub)); cut2 = T.cut_sec(a2 * 60)
    if (cut2 - (a2 + 1) * 60) / 60 < OUTW: out['kind'] = 'ATTEMPT2_CUT'; return out
    if a2 >= 11 and np.isfinite(c[a2 - 1]) and np.isfinite(c[a2 - 11]): out['sp2'] = abs(c[a2 - 1] - c[a2 - 11]) / 10 / adr
    r2 = None; res = 'NONE2'
    for u in range(a2, a2 + OUTW):
        if not np.isfinite(c[u]): continue
        if s * (far - c[u]) >= R: res, r2 = 'BREAK2', u; break
        if s * (c[u] - near) >= R: res, r2 = 'REJECT2', u; break
    out.update(res2=res, dur2=float(r2 - a2) if r2 is not None else float(OUTW))
    if r2 is not None:
        out['brk2'] = float(res == 'BREAK2')
        if (cut2 - (r2 + 1 + HELDW) * 60) >= 0:
            w = c[r2 + 1:r2 + 1 + HELDW]; w = w[np.isfinite(w)]
            back = (s * (w - far) >= 0).any() if res == 'BREAK2' else (s * (w - near) <= 0).any()
            out['held2'] = float(not back)
    return out


def selftest():
    ok = []; adr = 100.0; R = 6.0
    c = np.full(NS, np.nan); c[90:100] = np.linspace(1040, 1002, 10); c[100:104] = [995, 985, 992, 1001]          # attempt 1: skid to 985, back above at 103
    c[104:110] = [1004, 1005, 1003, 1001, 999, 996]; c[110:200] = np.linspace(990, 900, 90)                       # small recoil, attempt 2 at 108, breaks
    o = np.r_[np.nan, c[:-1]]; h, l = np.fmax(o, c) + 0.5, np.fmin(o, c) - 0.5
    e = {'t': 100, 'side': 1, 'lo': 1000.0, 'hi': 1000.0, 'adr': adr, 'bk_min': 3}
    x = second(o, h, l, c, e)
    ok.append(('recoil then attempt 2 breaks and holds', x['kind'] == 'ATTEMPT2' and x['res2'] == 'BREAK2' and x['held2'] == 1.0 and 0.04 < x['recoil'] < 0.07))
    c2 = c.copy(); c2[104:200] = np.linspace(1004, 1100, 96); o2 = np.r_[np.nan, c2[:-1]]
    x2 = second(o2, np.fmax(o2, c2) + 0.5, np.fmin(o2, c2) - 0.5, c2, e)
    ok.append(('recoil runs 2R away: ESCAPED', x2['kind'] == 'ESCAPED'))
    c3 = c.copy(); c3[104:200] = 1004.0; o3 = np.r_[np.nan, c3[:-1]]; x3 = second(o3, np.fmax(o3, c3) + 0.5, np.fmin(o3, c3) - 0.5, c3, e)
    ok.append(('hovers above without returning: DRIFTED', x3['kind'] == 'DRIFTED'))
    c4 = c.copy(); c4[110:200] = np.r_[np.linspace(997, 996, 5), np.linspace(997, 1030, 85)]; o4 = np.r_[np.nan, c4[:-1]]
    x4 = second(o4, np.fmax(o4, c4) + 0.5, np.fmin(o4, c4) - 0.5, c4, e)
    ok.append(('attempt 2 rejected up', x4['res2'] == 'REJECT2' and x4['brk2'] == 0.0))
    for nm, v in ok: print('PASS' if v else 'FAIL', nm)
    print(f'{sum(v for _, v in ok)}/{len(ok)} checks passed'); return all(v for _, v in ok)


G = {}


def _init(BB): G['BB'] = BB


def run(recs):
    out = []
    for e in recs:
        b = G['BB'].get(e['td'])
        if b is not None: out.append(dict(e, **second(b['o'], b['h'], b['l'], b['c'], e)))
    return out


def learn():
    print('look', M.log_look('Row 457 amendment L: THE SECOND ATTEMPT after overshoot + recoil: attempt-2 share (L1), held break2 share (L2), real vs fake; attempt-2 fight length (L3)', 3), flush=True)
    a, z = FI.ERAS['learn']; path = os.path.join(F.ROOT, 'scratch', 'msm', 'ticks')
    allx = sorted(f[:-8] for f in os.listdir(os.path.join(path, 'NQ')) if f.endswith('.parquet') and f[:4].isdigit())
    with Pool(4, initializer=L._init, initargs=(path,)) as P: B = [x for x in P.map(L.day_pass, [x for x in allx if a <= x <= z], chunksize=4) if x is not None]
    BB = {b['d']: {k: b[k] for k in ('o', 'h', 'l', 'c')} for b in B}; del B
    K = pd.read_parquet(os.path.join(M.OUT, 'overshoot_learn.parquet')); K = K[(K.backup == 1) & (K.over > 0)].copy()
    dur = pd.concat([pd.read_parquet(os.path.join(M.OUT, f'{tg}_episodes.parquet'), columns=['td', 't', 'duration', 'res']).assign(tag=tg) for tg in ('learn', 'learn_fake+0.37', 'learn_fake-0.37')])
    K = K.merge(dur.rename(columns={'res': 'res1'}), on=['tag', 'td', 't'], how='left', validate='one_to_one')
    recs = K[['td', 't', 'side', 'lo', 'hi', 'adr', 'bk_min', 'sess', 'grp', 'over', 'SP10', 'res1', 'duration']].to_dict('records')
    with Pool(4, initializer=_init, initargs=(BB,)) as P: X = pd.DataFrame([r for x in P.map(run, [recs[i:i + 1000] for i in range(0, len(recs), 1000)]) for r in x])
    X['att2'] = np.where(X.kind.isin(['ATTEMPT2', 'ATTEMPT2_CUT', 'ESCAPED', 'DRIFTED']), X.kind.str.startswith('ATTEMPT2').astype(float), np.nan)
    X['hb2'] = np.where(X.held2.notna(), ((X.res2 == 'BREAK2') & (X.held2 == 1)).astype(float), np.nan)
    X.to_parquet(os.path.join(M.OUT, 'second_learn.parquet')); days = np.array(sorted(X.td.unique())); rng = np.random.default_rng(37)
    def show(lab, A_, B_, col):
        A_, B_ = A_[A_[col].notna()], B_[B_[col].notna()]; ra, rb, ci = ci_rate(A_, B_, col, days, rng)
        print(f'{lab:50s} {ra:7.3f} (n {len(A_):5d}) vs {rb:7.3f} (n {len(B_):5d})  diff {ra-rb:+.3f} CI {ci[0]:+.3f} {ci[1]:+.3f}', flush=True)
    Rl, Fk = X[X.grp == 'REAL'], X[X.grp == 'FAKE']
    print('kinds:', {g: X[X.grp == g].kind.value_counts(normalize=True).round(3).to_dict() for g in ('REAL', 'FAKE')})
    show('L1 attempt-2 share REAL vs FAKE (primary)', Rl, Fk, 'att2')
    A2r, A2f = Rl[Rl.kind == 'ATTEMPT2'], Fk[Fk.kind == 'ATTEMPT2']
    show('L2 held BREAK2 share among held attempt-2 REAL vs FAKE', A2r[A2r.held2 == 1], A2f[A2f.held2 == 1], 'brk2')
    show('   raw BREAK2 share (first R close) REAL vs FAKE', A2r, A2f, 'brk2')
    print('   attempt-2 outcomes REAL', A2r.res2.value_counts(normalize=True).round(3).to_dict(), '| FAKE', A2f.res2.value_counts(normalize=True).round(3).to_dict())
    print('   held shares: REAL', round(float(A2r.held2.mean()), 3), 'FAKE', round(float(A2f.held2.mean()), 3))
    print(f'L3 fight length: attempt 2 mean {A2r.dur2.mean():.1f} min (median {A2r.dur2.median():.0f}) vs attempt 1 (same touches) mean {A2r.duration.mean():.1f} (median {A2r.duration.median():.0f})')
    d = A2r.dur2 - A2r.duration; dd = A2r.assign(d=d).groupby('td').d.agg(['sum', 'count']).reindex(days).fillna(0).to_numpy(); st = np.arange(0, len(days), 5); bs = []
    for _ in range(2000):
        ix = np.concatenate([np.arange(x, min(x + 5, len(days))) for x in rng.choice(st, len(st))]); bs.append(dd[ix, 0].sum() / dd[ix, 1].sum())
    print(f'   attempt 2 minus attempt 1 minutes: {d.mean():+.2f} CI {np.percentile(bs, 2.5):+.2f} {np.percentile(bs, 97.5):+.2f}')
    print('described (REAL attempt 2): BREAK2 share by ...')
    for col, lab in (('over', 'overshoot depth'), ('recoil', 'recoil size'), ('gap', 'minutes backup -> attempt 2')):
        q = A2r[col].quantile([1 / 3, 2 / 3]).to_numpy()
        parts = [('low', A2r[A2r[col] <= q[0]]), ('mid', A2r[(A2r[col] > q[0]) & (A2r[col] < q[1])]), ('high', A2r[A2r[col] >= q[1]])]
        print(f'  {lab:28s} ' + '  '.join(f'{nm} {g.brk2.mean():.3f} (n {g.brk2.notna().sum()})' for nm, g in parts) + f'   cuts {q[0]:.3f} / {q[1]:.3f}')
    A2r = A2r.assign(ratio=A2r.sp2 / A2r.SP10); q = A2r.ratio.quantile([1 / 3, 2 / 3]).to_numpy()
    print('  attempt-2 speed / attempt-1 speed: weaker 2nd push', round(float(A2r[A2r.ratio <= q[0]].brk2.mean()), 3), '| stronger', round(float(A2r[A2r.ratio >= q[1]].brk2.mean()), 3), f'(cuts {q[0]:.2f} / {q[1]:.2f})')
    for s in ('RTH', 'GLX'):
        show(f'{s} attempt-2 share REAL vs FAKE', Rl[Rl.sess == s], Fk[Fk.sess == s], 'att2'); show(f'{s} raw BREAK2 REAL vs FAKE', A2r[A2r.sess == s], A2f[A2f.sess == s], 'brk2')
    near500 = lambda D: np.abs(((D.lo + D.hi) / 2 + 250) % 500 - 250) <= 0.12 * D.adr
    show('round 500 area vs not: raw BREAK2 (REAL)', A2r[near500(A2r)], A2r[~near500(A2r)], 'brk2')


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument('--phase', required=True, choices=['selftest', 'learn']); a = ap.parse_args()
    if a.phase == 'selftest': sys.exit(0 if selftest() else 1)
    learn()
