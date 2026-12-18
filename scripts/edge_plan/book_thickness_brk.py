#!/usr/bin/env python3
"""Register row 671 (explore, ONE counted test; prereg docs/BOOK_THICKNESS_BREAK_RUN_EXPLORE_20261217.md): do break-and-run trades entered in a thin book make more?
Entries + depth readings: scratch/edge_plan/book_thickness_brk/entries.parquet (outcome-blind, built by scratch/edge_plan/book_thickness_brk/build_entries.py).
Outcomes: break_run_forward.book_trades (the house counted trade), merged on (trade_date, cell).
Stages, each its own command:  look | run (refused without the look marker)
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/book_thickness_brk.py <stage>"""
import json, os, subprocess, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'book_thickness_brk'); MK = os.path.join(OUT, 'look.txt'); ENT = os.path.join(OUT, 'entries.parquet')
FAMILY = CLAIM = 'book_thickness_brk_20261217'; PREREG = 'docs/BOOK_THICKNESS_BREAK_RUN_EXPLORE_20261217.md'; SCRIPT = 'scripts/edge_plan/book_thickness_brk.py'
LO, HI, BOOT = '2026-07-23', '2026-12-16', 2000


def look():
    if os.path.exists(MK) and open(MK).read().strip() not in ('', 'None'): sys.exit('look already logged: ' + open(MK).read().strip())
    lk = dict(family=FAMILY, dataWindow=f'NQ house break-and-run book {LO}..{HI} (2026 bars after the held-back year) + per-second RTH book', kind='EXPLORE', tests=1,
              label='row 671: break and run trades entered in a thin book (z40) vs a thick book', script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=FAMILY, notes={'n_entries': 132})
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0: sys.exit('look not logged: ' + r.stderr[-400:])
    lid = json.loads(r.stdout.strip().splitlines()[-1])['id']; open(MK, 'w').write(str(lid) + '\n'); print('look', lid)


def gap_boot(X, seed=671):
    days = X.trade_date.unique(); idx = {d: np.flatnonzero(X.trade_date.to_numpy() == d) for d in days}; rng = np.random.default_rng(seed); out = []
    for _ in range(BOOT):
        Y = X.iloc[np.concatenate([idx[d] for d in rng.choice(days, len(days))])]; t = Y[Y.thin]; k = Y[~Y.thin]
        if len(t) and len(k): out.append(t.usd.mean() - k.usd.mean())
    return np.array(out)


def part(Y):
    return dict(n=int(len(Y)), usd=round(float(Y.usd.mean()), 2) if len(Y) else None, stop=round(float((Y.code == -1).mean()), 3) if len(Y) else None,
                target=round(float((Y.code == 1).mean()), 3) if len(Y) else None)


def run():
    assert os.path.exists(MK) and open(MK).read().strip() not in ('', 'None'), 'refused: log the look first'
    import break_run_forward as BRF
    B, N = BRF.tables('2026-06-15', HI); Tr = BRF.book_trades(B, N, LO, HI)
    O = pd.DataFrame({'trade_date': pd.to_datetime(Tr.trade_date), 'cell': Tr.cell.astype(str), 'gross': Tr.gross.astype(float), 'code': Tr.code.astype(int)})
    E = pd.read_parquet(ENT); E['trade_date'] = pd.to_datetime(E.trade_date); E = E.dropna(subset=['z40'])
    X = E.merge(O, on=['trade_date', 'cell'], how='left', validate='one_to_one'); assert X.gross.notna().all() and len(X) == 132, (len(X), X.gross.isna().sum())
    X['usd'] = BRF.USD_PT * (X.gross - BRF.COST_PTS); X['thin'] = X.z40 < X.z40.median()
    t, k = X[X.thin], X[~X.thin]; gap = float(t.usd.mean() - k.usd.mean()); bb = gap_boot(X); p = float((bb <= 0).mean())
    days = np.sort(X.trade_date.unique()); mid = days[len(days) // 2]; halves = []
    for m in (X.trade_date < mid, X.trade_date >= mid):
        Y = X[m]; halves.append(float(Y[Y.thin].usd.mean() - Y[~Y.thin].usd.mean()))
    passed = bool(gap > 0 and p <= 0.05 and min(halves) > 0)
    slope = float(np.polyfit(X.z40, X.usd, 1)[0]); X['thin10'] = X.z10 < X.z10.median()
    desc = dict(thin=part(t), thick=part(k), all=part(X), by_cell={c: dict(thin=part(X[(X.cell == c) & X.thin]), thick=part(X[(X.cell == c) & ~X.thin])) for c in sorted(X.cell.unique())},
                by_side={str(s): dict(thin=part(X[(X.side == s) & X.thin]), thick=part(X[(X.side == s) & ~X.thin])) for s in (1, -1)}, slope_usd_per_z=slope,
                near_book=dict(thin=part(X[X.thin10]), thick=part(X[~X.thin10])), sd_usd=float(X.usd.std()))
    res = dict(n=int(len(X)), gap=gap, ci90=[float(np.quantile(bb, 0.05)), float(np.quantile(bb, 0.95))], p_one=p, halves=halves, passed=passed, desc=desc, look=open(MK).read().strip())
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=float)
    print(f"COUNTED thin minus thick book at entry: {gap:+.2f} $/trade (90% {res['ci90'][0]:+.1f}..{res['ci90'][1]:+.1f}) p {p:.3f}; halves {halves[0]:+.1f} / {halves[1]:+.1f}; n {len(X)} -> {'PASS' if passed else 'NOT SHOWN'}")
    print('  thin', desc['thin'], '| thick', desc['thick'], '| all', desc['all'], '| sd $', round(desc['sd_usd'], 1))
    print('  by cell', json.dumps(desc['by_cell'])); print('  by side', json.dumps(desc['by_side'])); print('  near book', json.dumps(desc['near_book']), '| slope $/z', round(slope, 1))


if __name__ == '__main__':
    a = sys.argv[1:]; st = dict(look=look, run=run)
    if len(a) == 1 and a[0] in st: st[a[0]]()
    else: print(__doc__)
