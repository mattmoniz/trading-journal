"""Register row 640: overnight order-flow trade, exit at 09:30 ET if behind vs hold to 14:30. Prereg docs/OVN_FLOW_930_CUT_PREREG_20261217.md
(frozen 10:43). Uses row 638's nights.parquet (side, ADR20, VIX) and re-walks each night's 500V bars. Sealed window never loaded.
Usage: scratch/.venv/bin/python -I -W ignore scripts/edge_plan/ovn_flow_930_cut.py"""
import os, json
import numpy as np, pandas as pd
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CACHE = os.path.join(ROOT, 'scratch', 'volbars500_10y'); OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'ovn_flow_side_10y')
COLS = ['idx', 's', 'e', 'o', 'h', 'l', 'c', 'v', 'bid', 'ask', 'n', 'done']
STOP_ADR, ADR_NOW = 400 / 872.1, 872.1
T_MID, T_930, T_1430 = 6 * 3600, 15.5 * 3600, 20.5 * 3600

def walk(b, side, adr, stop_on=True, cut=False):
    """Returns (pts, how). Bars from the entry bar through the last bar starting before 14:30."""
    w = b[(b.s >= T_MID) & (b.s < T_1430)]
    entry = float(w.o.iloc[0]); stop = entry - side * STOP_ADR * adr
    decided = False
    for o, h, l, c, s in zip(w.o.values, w.h.values, w.l.values, w.c.values, w.s.values):
        if cut and not decided and s >= T_930:
            decided = True
            if side * (o - entry) < 0: return side * (o - entry), 'cut'
        if stop_on:
            if side == 1 and l <= stop: return (min(o, stop) - entry), 'stop'
            if side == -1 and h >= stop: return -(max(o, stop) - entry), 'stop'
    return side * (float(w.c.iloc[-1]) - entry), 'clock'

def main():
    N = pd.read_parquet(os.path.join(OUT, 'nights.parquet')).sort_values('d').reset_index(drop=True)
    rows = []
    for r in N.itertuples():
        b = pd.read_csv(os.path.join(CACHE, f'{r.d.date()}.bars.tsv'), sep='\t', header=None, names=COLS)
        rec = dict(d=r.d, side=r.side, adr=r.adr, term=r.term, relvol=r.relvol)
        for nm, kw in (('hold', dict()), ('cut', dict(cut=True)), ('hold_ns', dict(stop_on=False)), ('cut_ns', dict(stop_on=False, cut=True))):
            p, how = walk(b, r.side, r.adr, **kw); rec[nm] = p / r.adr * ADR_NOW * 2 - 2; rec[nm + '_how'] = how
        w = b[(b.s >= T_930) & (b.s < T_1430)]
        rec['rest'] = r.side * (float(w.c.iloc[-1]) - float(w.o.iloc[0])) / r.adr * ADR_NOW * 2 if len(w) else np.nan   # 09:30 -> 14:30 leg, side-signed
        rows.append(rec)
    X = pd.DataFrame(rows); X.to_parquet(os.path.join(OUT, 'cut930.parquet'))
    rng = np.random.default_rng(640)
    def ci(v):
        v = np.asarray(v, float); v = v[~np.isnan(v)]; bs = rng.choice(v, (4000, len(v))).mean(1)
        return [round(float(v.mean()), 2), round(float(np.quantile(bs, .05)), 2), round(float(np.quantile(bs, .95)), 2), len(v)]
    ten = X[X.d <= '2025-05-16']; h1 = ten[ten.d < '2021-01-01']; h2 = ten[ten.d >= '2021-01-01']; rec = X[X.d >= '2026-06-15']
    res = {}
    for nm, g in (('10y', ten), ('h1', h1), ('h2', h2), ('recent', rec)):
        res[nm] = dict(D=ci(g.cut - g.hold), HOLD=ci(g.hold), CUT=ci(g.cut), D_nostop=ci(g.cut_ns - g.hold_ns),
                       cut_share=round(float((g.cut_how == 'cut').mean()), 3), stop_hold=round(float((g.hold_how == 'stop').mean()), 3),
                       cut_nights_rest=ci(g.loc[g.cut_how == 'cut', 'rest']))
    res['PASS'] = bool(res['10y']['D'][1] > 0 and res['h1']['D'][0] > 0 and res['h2']['D'][0] > 0)
    for col in ('term', 'relvol'):
        q = ten[col].quantile([1/3, 2/3]).values; lab = ten[col].map(lambda v: 'low' if v <= q[0] else ('high' if v > q[1] else 'mid'))
        res['split_' + col] = {k: ci((g.cut - g.hold)) for k, g in ten.groupby(lab)}
    res['by_year_D'] = {str(k): round(float((g.cut - g.hold).sum()), 0) for k, g in X.groupby(X.d.dt.year)}
    json.dump(res, open(os.path.join(OUT, 'cut930_result.json'), 'w'), indent=1)
    for k, v in res.items(): print(k, json.dumps(v))

if __name__ == '__main__':
    main()
