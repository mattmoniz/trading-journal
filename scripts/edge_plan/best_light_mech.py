#!/usr/bin/env python
"""Row 591: row 588's 'best light' rule (best context picked on older fires, scored on unseen fires) for the remaining setups: every
non-level, non-blind setup type, priced by the tick replay. Imports the frozen row 588 machinery (best_light.py) unchanged.
Prereg docs/BEST_LIGHT_PREREG_20261215.md section 'Row 591'. Input scratch/edge_plan/best_light_mech/mech_fires.parquet (blind types
already masked by the export). Usage: best_light_mech.py --run"""
import os, sys, json
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import best_light as BL
OUT = os.path.join(BL.ROOT, 'scratch', 'edge_plan', 'best_light_mech')


def export():
    X = pd.read_parquet(os.path.join(OUT, 'mech_fires.parquet')); ts = pd.to_datetime(X.fired_at, format='mixed'); hm = ts.dt.hour * 60 + ts.dt.minute
    rth = (hm >= 575) & (hm < 960); has = X.setup_type.str.contains('LONG|SHORT'); X['setup_type'] = np.where(has, X.setup_type, X.setup_type + np.where(X.is_long.astype(int) == 1, '_LONG', '_SHORT'))
    X['px'] = X.price_at_detection.astype(float).fillna(X.entry_zone_low.astype(float)); X['sd'] = (ts + pd.Timedelta(hours=6)).dt.strftime('%Y-%m-%d'); X['f'] = ts.dt.strftime('%Y-%m-%d %H:%M:%S'); X['o'] = X.origin_status; X['pnl'] = X.dollars_LIVE.astype(float)
    cols = ['id', 'setup_type', 'o', 'f', 'sd', 'px', 'pnl']
    json.dump(json.loads(X[rth & X.px.notna()][cols].to_json(orient='records')), open(os.path.join(OUT, 'lvl_trades.json'), 'w')); json.dump(json.loads(X[~rth & X.px.notna()][cols].to_json(orient='records')), open(os.path.join(OUT, 'ovn_trades.json'), 'w'))
    return int(rth.sum()), int((~rth).sum()), int(X.px.isna().sum())


def cell_scan(F, kind, rng, reps=300):
    """In-sample: per setup (40+ fires), context cells whose mean is clear of zero (90% day-clustered) with the same sign before 10-11 and since 10-13, counted against a circular shift of the same fires."""
    U = {}
    for st, g in F.groupby('st'):
        if len(g) < 40: continue
        g = g.sort_values(['d', 'mins']); cuts = {c: tuple(np.nanquantile(g[c], [1 / 3, 2 / 3])) for c in ('away', 'used', 'adr')}; days, di = np.unique(g.d.to_numpy(), return_inverse=True)
        U[st] = dict(p=g.pnl.to_numpy(float), di=di, nd=len(days), post=(g.d >= BL.TEST_START).to_numpy(), cells=BL.cells_of(g, cuts, kind))
    def leads(shift):
        out = []
        for st, u in U.items():
            p = u['p'] if not shift else np.roll(u['p'], rng.integers(int(.2 * len(u['p'])), int(.8 * len(u['p']))))
            for lab, mk in u['cells'].items():
                n = int(mk.sum())
                if n < 20 or mk.mean() > 0.8: continue
                x = p[mk]; m = x.mean(); s = np.bincount(u['di'][mk], weights=x - m, minlength=u['nd']); se = np.sqrt((s ** 2).sum()) / n; nd = int((np.bincount(u['di'][mk], minlength=u['nd']) > 0).sum())
                a, b = p[mk & ~u['post']], p[mk & u['post']]
                if nd < 10 or len(a) < 6 or len(b) < 6 or not se > 0 or np.sign(a.mean()) != np.sign(m) or np.sign(b.mean()) != np.sign(m): continue
                if abs(m) > 1.645 * se: out.append(dict(setup=st, cell=lab, n=n, days=nd, usd=round(float(m), 1), lo=round(float(m - 1.645 * se), 1), hi=round(float(m + 1.645 * se), 1), before=round(float(a.mean()), 1), n_before=len(a), since=round(float(b.mean()), 1), n_since=len(b)))
        return out
    L = leads(False); nul = [leads(True) for _ in range(reps)]; ng = [sum(1 for x in z if x['usd'] > 0) for z in nul]; nb = [sum(1 for x in z if x['usd'] < 0) for z in nul]; g = [x for x in L if x['usd'] > 0]; b = [x for x in L if x['usd'] < 0]
    return dict(setups=len(U), cells=int(sum(len(u['cells']) for u in U.values())), good=g, bad=b, null_good_mean=round(float(np.mean(ng)), 1), null_good_95=float(np.quantile(ng, .95)), p_good=round(float(np.mean(np.array(ng) >= len(g))), 3), null_bad_mean=round(float(np.mean(nb)), 1), null_bad_95=float(np.quantile(nb, .95)), p_bad=round(float(np.mean(np.array(nb) >= len(b))), 3))


def run():
    counts = export(); BL.OUT = OUT; rng = np.random.default_rng(591); res = dict(export=dict(rth=counts[0], ovn=counts[1], no_price=counts[2]))
    Fs = {k: BL.features(k) for k in ('rth', 'ovn')}
    for k, F in Fs.items(): F['kind'] = k; res[k] = dict(trades=len(F), scan=cell_scan(F, k, rng))
    # the counted test: both sessions' setups as one family. units() needs one kind for its time buckets, so build per kind and merge.
    U = {}
    for k, F in Fs.items(): U.update({f'{st} [{k}]': u for st, u in BL.units(F, k).items()})
    res['counted'] = BL.evaluate(U, 'pnl') if U else None
    for k, F in Fs.items(): res[k]['family_as_one'] = BL.evaluate(BL.units(F.assign(st='ALL'), k), 'pnl')
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=str); print('saved')


if __name__ == '__main__':
    if '--run' in sys.argv: run()
