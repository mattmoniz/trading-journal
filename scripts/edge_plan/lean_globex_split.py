"""Row 426 follow-up (DESCRIPTIVE, tests=0; the user 2026-12-09: 'is it possible that a majority of that move happens during Globex ...
a different expectation for how far it will go during RTH, depending on how much it already went during Globex'). Per trading day d,
2020-01-02..2025-05-16: the lean a card knows before the 18:00 open (one_trade_a_day.lean_for), and NQ's move in ADR20 units over
Globex (first bar of d, 18:00 ET the evening before, to the 09:29 close), cash (09:30 open to 15:59 close) and the whole day."""
import sys, json, numpy as np, pandas as pd
sys.path.insert(0, 'scripts/edge_plan'); import one_trade_a_day as O, breadth_xray as X
sys.path.insert(0, 'scripts/quant'); import validate as V
look = int(sys.argv[1]) if len(sys.argv) > 1 else O.log_look(0, 'row 426 follow-up: where the lean move happens (Globex vs cash), descriptive', '2020-01-02..2025-05-16 NQ, all hours')
raw = X.nq_raw(); raw = raw[(raw.trade_date >= '2019-11-01') & (raw.trade_date <= '2025-05-16')]; L = X.session_levels(raw); lean = O.lean_table(); rows = []
for d, g in raw[raw.trade_date >= '2020-01-02'].groupby('trade_date'):
    g = g[g.contract == g.contract.iloc[-1]].sort_values('minute_et'); a = float(L.adr20.get(d, np.nan)); lf = O.lean_for(d, lean)
    glx = g[(g.clock >= 1080) | (g.clock < 570)]; rth = g[(g.clock >= 570) & (g.clock < 960)]
    if not len(glx) or len(rth) < 300 or not np.isfinite(a) or not np.isfinite(lf['s']) or lf['s'] == 0: continue
    s = np.sign(lf['s']); go, gc, ro, rc = glx.open.iloc[0], glx.close.iloc[-1], rth.open.iloc[0], rth.close.iloc[-1]
    rows.append(dict(date=d, side=s, g=s * (gc - go) / a, r=s * (rc - ro) / a, t=s * (rc - go) / a, graw=(gc - go) / a, rraw=(rc - ro) / a))
D = pd.DataFrame(rows); out = dict(look=look, n=len(D))
for k, nm in (('g', 'globex'), ('r', 'cash'), ('t', 'whole')):
    h = V.hac_mean_test(D[k].to_numpy(float), lag=5); out[nm] = dict(mean_adr=round(D[k].mean(), 4), t=round(h['t'], 2), right_pct=round(100 * (D[k] > 0).mean(), 1))
D['gt'] = pd.qcut(D.g, 3, labels=['against', 'flat', 'with'])
out['cash_by_globex_vs_lean'] = {str(k): dict(n=len(x), cash_mean_adr=round(x.r.mean(), 4), t=round(V.hac_mean_test(x.r.to_numpy(float), lag=5)['t'], 2), right_pct=round(100 * (x.r > 0).mean(), 1)) for k, x in D.groupby('gt', observed=True)}
D['cont'] = np.sign(D.graw) * D.rraw; D['gm'] = pd.qcut(D.graw.abs(), 3, labels=['small', 'middle', 'big'])
out['cash_continues_globex_by_size'] = {str(k): dict(n=len(x), cash_with_globex_adr=round(x.cont.mean(), 4), t=round(V.hac_mean_test(x.cont.to_numpy(float), lag=5)['t'], 2), abs_globex_adr=round(x.graw.abs().mean(), 3)) for k, x in D.groupby('gm', observed=True)}
print(json.dumps(out, indent=1)); json.dump(out, open('scratch/edge_plan/one_trade_a_day/globex_split.json', 'w'), indent=1)
