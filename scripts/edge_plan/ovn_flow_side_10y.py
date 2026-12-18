"""Register row 638: does the 6-9pm ET buyer/seller balance (ask share of volume) call the 00:00 -> 14:30 ET move, on 10 years
of NQ 500V bars? Prereg docs/OVN_FLOW_SIDE_10Y_EXPLORE_20261217.md (frozen 10:31). Sealed window 2025-05-17..2026-06-14 never loaded.
Usage: scratch/.venv/bin/python -I -W ignore scripts/edge_plan/ovn_flow_side_10y.py"""
import os, sys, glob, json, subprocess
import numpy as np, pandas as pd
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CACHE = os.path.join(ROOT, 'scratch', 'volbars500_10y'); OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'ovn_flow_side_10y')
SEAL_LO, SEAL_HI = '2025-05-17', '2026-06-14'
COLS = ['idx', 's', 'e', 'o', 'h', 'l', 'c', 'v', 'bid', 'ask', 'n', 'done']

def night(path):
    b = pd.read_csv(path, sep='\t', header=None, names=COLS)
    if b.empty: return None
    ev = b[b.s < 3 * 3600]; mid = b[b.s >= 6 * 3600]; ex = b[b.s < 20.5 * 3600]
    if len(ev) < 5 or mid.empty or ex.empty or ex.s.iloc[-1] < 6 * 3600: return None
    a, d = ev.ask.sum(), ev.bid.sum()
    pre = b[b.s < 6 * 3600]
    return dict(share=a / (a + d), ev_vol=float(a + d), entry=float(mid.o.iloc[0]), exitp=float(ex.c.iloc[-1]),
                hi=float(b.h.max()), lo=float(b.l.min()), rng12=float(pre.h.max() - pre.l.min()))

def main():
    os.makedirs(OUT, exist_ok=True)
    files = sorted(glob.glob(os.path.join(CACHE, '*.bars.tsv')))
    rows = []
    for f in files:
        dt = os.path.basename(f)[:10]
        if SEAL_LO <= dt <= SEAL_HI: continue          # sealed: never loaded
        r = night(f)
        if r: rows.append(dict(d=dt, **r))
    T = pd.DataFrame(rows); T['d'] = pd.to_datetime(T.d)
    T['era'] = np.where(T.d < '2025-01-01', 'A', 'B')   # ADR20 restarts after the sealed gap
    T['rng'] = T.hi - T.lo
    T['adr'] = T.groupby('era').rng.transform(lambda x: x.shift(1).rolling(20, min_periods=15).mean())
    T['relvol'] = T.ev_vol / T.groupby('era').ev_vol.transform(lambda x: x.shift(1).rolling(20, min_periods=15).median())
    T = T.dropna(subset=['adr']).copy()
    T['side'] = np.where(T.share > 0.5, 1, -1)
    T['y'] = T.side * (T.exitp - T.entry) / T.adr
    T['right'] = T.y > 0
    T['rng12_adr'] = T.rng12 / T.adr
    def iv(s):
        x = pd.read_csv(os.path.join(ROOT, 'scratch', 'iv', f'iv_daily_{s}.csv'), parse_dates=['trade_date']).set_index('trade_date').close.sort_index()
        return pd.Series(np.interp(0, [0], [0]), index=[]) if x.empty else T.d.map(lambda t: x[x.index < t].iloc[-1] if (x.index < t).any() else np.nan)
    for s in ['VXN', 'VIX9D', 'VIX', 'VIX1D']: T[s] = iv(s).values
    T['term'] = T.VIX9D / T.VIX
    T.to_parquet(os.path.join(OUT, 'nights.parquet'))
    rng = np.random.default_rng(638)
    def ci(y):
        y = np.asarray(y); bs = rng.choice(y, (4000, len(y))).mean(1)
        return [round(float(y.mean()), 4), round(float(np.quantile(bs, .05)), 4), round(float(np.quantile(bs, .95)), 4), len(y), round(float((y > 0).mean()), 3)]
    ten = T[T.d <= '2025-05-16']; h1 = ten[ten.d < '2021-01-01']; h2 = ten[ten.d >= '2021-01-01']; rec = T[T.d >= '2026-06-15']
    res = dict(all10y=ci(ten.y), half1=ci(h1.y), half2=ci(h2.y), recent=ci(rec.y))
    res['PASS'] = bool(res['all10y'][1] > 0 and res['half1'][0] > 0 and res['half2'][0] > 0)
    res['by_year'] = {str(k): ci(g.y) for k, g in T.groupby(T.d.dt.year)}
    sp = {}
    for col in ['VXN', 'term', 'adr', 'rng12_adr', 'relvol', 'VIX1D']:
        cut = ten[col].dropna().quantile([1/3, 2/3]).values if col != 'VIX1D' else T[col].dropna().quantile([1/3, 2/3]).values
        lab = lambda v: 'low' if v <= cut[0] else ('high' if v > cut[1] else 'mid')
        out = {}
        for nm, g in [('h1', h1), ('h2', h2), ('recent', rec)]:
            g = g.dropna(subset=[col])
            out[nm] = {t: ci(gg.y) for t, gg in g.groupby(g[col].map(lab))} if len(g) else {}
        sp[col] = dict(cuts=[round(float(c), 3) for c in cut], cells=out)
    res['splits'] = sp
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1)
    print(json.dumps({k: res[k] for k in ['all10y', 'half1', 'half2', 'recent', 'PASS']}))
    print('cells: [mean y ADR20, ci5, ci95, n, share right]')
    for y, v in res['by_year'].items(): print(' ', y, v)
    for col, v in sp.items():
        print(col, v['cuts'])
        for nm, cells in v['cells'].items(): print('   ', nm, {k: cells[k] for k in ['low', 'mid', 'high'] if k in cells})

if __name__ == '__main__':
    main()
