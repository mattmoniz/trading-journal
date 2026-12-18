#!/usr/bin/env python3
"""Register row 665 (explore, ONE counted test; prereg docs/ON_EXTREME_POKE_FAIL_DEPTH_EXPLORE_20261217.md, look 1748): overnight high / low poke-and-fail
in the cash session, and whether the order book (scratch/pull_stack, resistance minus support stack over the poke) picks the fails that reach value.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/on_extreme_poke_fail_depth.py run"""
import json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
PS = os.path.join(ROOT, 'scratch', 'pull_stack'); OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'on_extreme_poke_fail_depth')
TICK, HALF, REPS = 0.25, '2026-09-15', 3000


def db():
    import psycopg2
    env = {}
    for line in open(os.path.join(ROOT, '.env')):
        if '=' in line and not line.strip().startswith('#'): k, v = line.strip().split('=', 1); env[k] = v.strip().strip('"').strip("'")
    return psycopg2.connect(host=env.get('DB_HOST', 'localhost'), port=int(env.get('DB_PORT', 5432)), dbname=env['DB_NAME'], user=env['DB_USER'], password=env['DB_PASSWORD'])


def bars(cur, d):
    D = pd.Timestamp(d)
    cur.execute("SELECT ts, contract, open::float, high::float, low::float, close::float FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= %s AND ts < %s ORDER BY ts",
                ((D - pd.Timedelta(hours=6)).to_pydatetime(), (D + pd.Timedelta(hours=16)).to_pydatetime()))
    B = pd.DataFrame(cur.fetchall(), columns=['ts', 'contract', 'o', 'h', 'l', 'c']); B['ts'] = pd.to_datetime(B.ts); return B


def events_for(d, B, P, contract):
    D = pd.Timestamp(d); ON = B[(B.ts >= D - pd.Timedelta(hours=6)) & (B.ts < D + pd.Timedelta(hours=9, minutes=30))]
    R = B[(B.ts >= D + pd.Timedelta(hours=9, minutes=30)) & (B.ts < D + pd.Timedelta(hours=16))].reset_index(drop=True)
    if len(ON) < 600 or len(R) < 380 or B.contract.nunique() != 1 or str(B.contract.iloc[0]) != contract: return [], 'skip'
    onh, onl = ON.h.max(), ON.l.min(); mid = (onh + onl) / 2; R['m'] = (R.ts - D).dt.total_seconds() // 60
    ps = P.set_index('et_min'); out = []
    for side in ('ONH', 'ONL'):
        s = -1 if side == 'ONH' else 1                                # the trade side if the poke fails (short at ONH, long at ONL)
        lvl = onh if side == 'ONH' else onl
        beyond = (R.h >= lvl + TICK) if side == 'ONH' else (R.l <= lvl - TICK)
        cand = R.index[beyond & (R.m >= 575) & (R.m <= 900)]
        if not len(cand): continue
        p = int(cand[0]); f = None; ext = None
        for k in range(p, min(p + 15, len(R))):
            x = R.h[k] if side == 'ONH' else R.l[k]
            ext = x if ext is None else (max(ext, x) if side == 'ONH' else min(ext, x))
            if (side == 'ONH' and R.c[k] < lvl) or (side == 'ONL' and R.c[k] > lvl): f = k; break
        res = 'Ask' if side == 'ONH' else 'Bid'; sup = 'Bid' if side == 'ONH' else 'Ask'
        last = f if f is not None else min(p + 14, len(R) - 1); mins = R.m[p:last + 1].astype(int).tolist()
        sub = ps.reindex(mins); book = float((sub[f'pull_{res.lower()}_5'] - sub[f'pull_{sup.lower()}_5']).sum()) if sub.valid.fillna(False).all() and len(sub) else np.nan
        ev = dict(date=d, side=side, poke_min=int(R.m[p]), poke_depth=float(abs(ext - lvl)), failed=f is not None, book=book, onh=onh, onl=onl)
        if f is None or f + 1 >= len(R): out.append(ev); continue
        entry = float(R.o[f + 1]); stop = (ext + TICK) if side == 'ONH' else (ext - TICK); tgt = mid
        ds, dt = (stop - entry) * -s, (entry - tgt) * -s                 # distances: to the stop, to the target (positive when price is between them)
        if ds <= 0 or dt <= 0: ev.update(degenerate=True); out.append(ev); continue
        win, px = None, None
        for k in range(f + 1, len(R)):
            if R.m[k] >= 955: px = float(R.c[k - 1]); break
            o, h, l = R.o[k], R.h[k], R.l[k]
            if (side == 'ONH' and o >= stop) or (side == 'ONL' and o <= stop): win, px = 0, float(o); break
            if (side == 'ONH' and h >= stop) or (side == 'ONL' and l <= stop): win, px = 0, stop; break
            if (side == 'ONH' and l <= tgt) or (side == 'ONL' and h >= tgt): win, px = 1, tgt; break
        ev.update(entry=entry, stop=stop, target=tgt, d_stop=ds, d_target=dt, noskill=ds / (ds + dt), win=win, usd=None if px is None else (px - entry) * s * 2.0 - 2.0)
        out.append(ev)
    return out, 'ok'


def thirds_gap(Z):
    q = Z.book.rank(pct=True); return float(Z[q > 2 / 3].win.mean() - Z[q <= 1 / 3].win.mean())


def test(Z, seed=665):
    obs = thirds_gap(Z); G = {k: v for k, v in Z.groupby('date')}; ks = list(G); rng = np.random.default_rng(seed)
    bs = np.array([thirds_gap(pd.concat([G[k] for k in rng.choice(ks, len(ks))])) for _ in range(REPS)]); h = Z.date < HALF
    return dict(n=int(len(Z)), sessions=len(ks), gap=obs, ci90=[float(np.nanquantile(bs, .05)), float(np.nanquantile(bs, .95))], p_pos=float(np.nanmean(bs <= 0)), halves=[thirds_gap(Z[h]), thirds_gap(Z[~h])])


def run():
    os.makedirs(OUT, exist_ok=True)
    M = pd.read_csv(os.path.join(PS, 'manifest.csv')); M = M[M.status == 'ok']
    con = db(); cur = con.cursor(); E = []; skipped = 0
    for d, contract in zip(M.date.astype(str), M.contract.astype(str)):
        f = os.path.join(PS, f'{d}.parquet')
        if not os.path.exists(f): continue
        P = pd.read_parquet(f); P = P[P.is_rth == True]
        ev, st = events_for(d, bars(cur, d), P, contract)
        skipped += st == 'skip'; E += ev
    con.close(); A = pd.DataFrame(E); A.to_csv(os.path.join(OUT, 'events.csv'), index=False)
    print(f"sessions {len(M)} ok in manifest, skipped (contract / short) {skipped}; pokes {len(A)}; failed within 15 min {int(A.failed.sum())} ({A.failed.mean():.0%})")
    Z = A[A.failed & A.win.notna() & A.book.notna()].copy()
    r = test(Z); passed = r['gap'] > 0 and r['p_pos'] <= 0.05 and min(r['halves']) > 0
    print(f"COUNTED race win top third (wall holding) minus bottom third (wall pulled): {r['gap']:+.3f} (90% {r['ci90'][0]:+.3f}..{r['ci90'][1]:+.3f}) p {r['p_pos']:.3f}; halves {r['halves'][0]:+.3f} / {r['halves'][1]:+.3f}; n {r['n']} on {r['sessions']} sessions -> {'PASS' if passed else 'NOT SHOWN'}")
    q = Z.book.rank(pct=True); desc = {}
    for lab, m in (('holding_top', q > 2 / 3), ('middle', (q > 1 / 3) & (q <= 2 / 3)), ('pulled_bottom', q <= 1 / 3), ('all', q > -1)):
        z = Z[m]; desc[lab] = dict(n=int(len(z)), win=round(float(z.win.mean()), 3), noskill=round(float(z.noskill.mean()), 3), usd=round(float(z.usd.mean()), 2))
    for sd in ('ONH', 'ONL'):
        z = Z[Z.side == sd]; desc[sd] = dict(n=int(len(z)), win=round(float(z.win.mean()), 3), noskill=round(float(z.noskill.mean()), 3), usd=round(float(z.usd.mean()), 2))
    desc['unresolved'] = int((A.failed & A.win.isna() & ~A.get('degenerate', pd.Series(False, index=A.index)).fillna(False)).sum()); desc['degenerate'] = int(A.get('degenerate', pd.Series(False, index=A.index)).fillna(False).sum())
    desc['median_poke_pts'] = float(A.poke_depth.median())
    print('  described', json.dumps(desc))
    json.dump(dict(main=r, desc=desc, passed=bool(passed)), open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=float)
    print('READING', json.dumps(dict(passed=bool(passed), gap=r['gap'], p=r['p_pos'])))


if __name__ == '__main__':
    if sys.argv[1:] == ['run']: run()
    else: print(__doc__)
