# Independent re-derivation (cv-020): no build_panel / prep / fwl_t; raw bars + feature file, different statistic (group means, day bootstrap, rank correlation).
import sys, json, numpy as np, pandas as pd
sys.path.insert(0, '/home/mmoniz/trading-journal/scripts/edge_plan')
import breadth_features as BF, breadth_xray as X, breadth_scan as S
look = S.log_look(0, 'Breadth deep scan: independent re-derivation + lean diagnostics on already-read rows (no new test)', '2016-10-03..2025-05-16 NQ cash session, breadth v3')
raw = X.nq_raw(); st = X.nq_minutes(raw); L = X.session_levels(raw)
F = pd.read_parquet(BF.OUT, columns=['minute_et', 'trade_date', 'clock', 't_cum_zc', 't_std_zc', 'q_ret_open_zc'])
cand = json.load(open('/home/mmoniz/trading-journal/scratch/breadth/scan/candidates.json'))
sc = [c for c in cand if c['reading'] == 't_cum_zc'][0]['scales']['t_cum_zc']
o = st[st.clock == 590].set_index('trade_date').open; c = st[st.clock == 619].set_index('trade_date').close
x = F[F.clock == 589].set_index('trade_date').t_cum_zc / sc
D = pd.DataFrame({'x': x, 'pts': c - o, 'adr': L.adr20}).dropna()
D['y'] = D.pts / D.adr
rng = np.random.default_rng(7)
for name, d in (('DISCOVERY 2016-10..2020-12', D[D.index <= S.DISC_END]), ('CONFIRMATION 2021-01..2025-05', D[D.index >= S.CONF_START])):
    lo, hi = d[d.x <= -1], d[d.x >= 1]
    diff = lo.y.mean() - hi.y.mean()
    bs = [d.sample(len(d), replace=True, random_state=int(s)) for s in rng.integers(0, 1e9, 2000)]
    bd = np.array([b[b.x <= -1].y.mean() - b[b.x >= 1].y.mean() for b in bs])
    tr = pd.concat([lo.assign(usd=lo.pts * 2 - 4), hi.assign(usd=-hi.pts * 2 - 4)]).sort_index()
    top5 = tr.usd.sort_values(ascending=False).head(5).sum()
    print(f'{name}: days {len(d)} | weak-TICK days next-30-min {lo.y.mean():+.4f} ADR (n {len(lo)}), strong-TICK days {hi.y.mean():+.4f} (n {len(hi)}), gap {diff:+.4f}, bootstrap p {float((bd <= 0).mean()):.3f}')
    print(f'   rule: trades {len(tr)}, mean ${tr.usd.mean():.2f}, median ${tr.usd.median():.2f}, win {float((tr.usd > 0).mean()):.2f}, total ${tr.usd.sum():.0f}, top-5 trades ${top5:.0f}, total without them ${tr.usd.sum() - top5:.0f}')
    print('   by year mean $:', tr.groupby(tr.index.year).usd.agg(['size', 'mean', 'sum']).round(1).to_dict(orient='index'))
    print('   in ADR units by year:', pd.concat([lo.y, -hi.y]).groupby(lambda i: i.year).mean().round(4).to_dict())
# SIZE: rank correlation of TICK agitation with the next 5-minute range, per decision minute, confirmation half
g = st.sort_values(['trade_date', 'clock'])
g['rng5f'] = (g.groupby('trade_date').high.transform(lambda s: s[::-1].rolling(5, min_periods=5).max()[::-1]) - g.groupby('trade_date').low.transform(lambda s: s[::-1].rolling(5, min_periods=5).min()[::-1]))
g['rng5p'] = (g.groupby('trade_date').high.transform(lambda s: s.rolling(5, min_periods=5).max().shift(1)) - g.groupby('trade_date').low.transform(lambda s: s.rolling(5, min_periods=5).min().shift(1)))
Fs = F[['trade_date', 'clock', 't_std_zc']].copy(); Fs['clock'] += 1
m = g[g.clock.isin(S.GRID) & (g.trade_date >= S.CONF_START)].merge(Fs, on=['trade_date', 'clock']).dropna(subset=['rng5f', 'rng5p', 't_std_zc'])
m['adr'] = m.trade_date.map(L.adr20); m = m.dropna(subset=['adr'])
print('SIZE confirmation rows', len(m), '| rank corr(TICK agitation, next 5-min range/ADR)', round(m[['t_std_zc']].corrwith(m.rng5f / m.adr, method='spearman').iloc[0], 3),
      '| rank corr(NQ own last 5-min range, next 5-min range)', round((m.rng5p / m.adr).corr(m.rng5f / m.adr, method='spearman'), 3))
r1 = (np.log(m.rng5f / m.adr + 1e-9)); own = np.log(m.rng5p / m.adr + 1e-9)
b = np.polyfit(own, r1, 1); res = r1 - np.polyval(b, own)
print('   after removing NQ own last-5-min range only: corr(TICK agitation, what is left)', round(np.corrcoef(m.t_std_zc.clip(-5, 5), res)[0, 1], 3), '| look', look)
