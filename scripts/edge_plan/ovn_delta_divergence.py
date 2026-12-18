"""Register row 645 (described): the user's idea 2026-12-17 'cumulative delta lean one way versus price going the other as the night progresses'.
Per night, known by 00:00 ET: D = cumulative (ask - bid) volume 18:00-24:00, P = price 18:00 open -> 00:00; divergence = opposite signs.
Hour by hour: of the six evening hours, how many had hourly delta and hourly price change opposite. Outcome: 00:00 -> 14:30 move / ADR20, signed WITH PRICE
(= against the flow on divergence nights). Sealed never loaded. Usage: scratch/.venv/bin/python -I -W ignore scripts/edge_plan/ovn_delta_divergence.py"""
import os, json
import numpy as np, pandas as pd
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CACHE = os.path.join(ROOT, 'scratch', 'volbars500_10y'); OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'ovn_flow_side_10y')
COLS = ['idx', 's', 'e', 'o', 'h', 'l', 'c', 'v', 'bid', 'ask', 'n', 'done']; H = 3600; USD = 872.1 * 2

def night(d):
    b = pd.read_csv(os.path.join(CACHE, f'{d}.bars.tsv'), sep='\t', header=None, names=COLS); pre = b[b.s < 6 * H]
    hd, hp = [], []
    for k in range(6):
        w = pre[(pre.s >= k * H) & (pre.s < (k + 1) * H)]
        if len(w): hd.append(float(w.ask.sum() - w.bid.sum())); hp.append(float(w.c.iloc[-1] - w.o.iloc[0]))
    cum = (pre.ask - pre.bid).cumsum().to_numpy(); px = pre.c.to_numpy()
    rc = float(np.corrcoef(cum, px)[0, 1]) if len(pre) > 5 and np.std(cum) > 0 and np.std(px) > 0 else np.nan   # path co-movement of cum delta and price
    return dict(D=float(pre.ask.sum() - pre.bid.sum()), V=float(pre.v.sum()), P=float(pre.c.iloc[-1] - pre.o.iloc[0]),
                hours_div=int(sum(1 for a, p in zip(hd, hp) if a * p < 0)), hours=len(hd), path_corr=rc)

def main():
    N = pd.read_parquet(os.path.join(OUT, 'nights.parquet')).sort_values('d').reset_index(drop=True)
    F = pd.DataFrame([night(str(d.date())) for d in N.d]); T = pd.concat([N[['d', 'entry', 'exitp', 'adr', 'share', 'VXN', 'term', 'relvol']], F], axis=1)
    T['move'] = (T.exitp - T.entry) / T.adr
    T['with_price'] = np.sign(T.P) * T.move * USD - 2          # trade with the evening's price direction
    T['with_flow'] = np.sign(T.D) * T.move * USD - 2           # trade with the evening's cumulative delta
    T['div'] = np.sign(T.D) * np.sign(T.P) < 0
    T['Dn'] = T.D / T.V; T['Pn'] = T.P / T.adr
    T.to_parquet(os.path.join(OUT, 'delta_div.parquet'))
    rng = np.random.default_rng(645)
    def ci(v):
        v = np.asarray(v, float); v = v[~np.isnan(v)]
        if len(v) < 20: return [round(float(v.mean()), 1) if len(v) else None, None, None, len(v)]
        bs = rng.choice(v, (4000, len(v))).mean(1); return [round(float(v.mean()), 1), round(float(np.quantile(bs, .05)), 1), round(float(np.quantile(bs, .95)), 1), len(v)]
    ten = T[T.d <= '2025-05-16']; h1 = ten.d < '2021-01-01'; rec = T[T.d >= '2026-06-15']
    def block(name, m_ten, m_rec):
        a = ten[m_ten]; r = rec[m_rec]
        print(f"{name:42s} with PRICE 10y {ci(a.with_price)}  h1 {ci(a[h1[m_ten]].with_price)[0]} h2 {ci(a[~h1[m_ten]].with_price)[0]}  recent {ci(r.with_price)[:1] + [len(r)]}")
    print('$/night one MNQ, today ADR; [mean, 90% lo, hi, n]; with PRICE = trade the evening price direction (on divergence nights = AGAINST the flow)')
    block('ALL nights', ten.d.notna(), rec.d.notna())
    block('AGREE (delta and price same way)', ~ten['div'], ~rec['div'])
    block('DIVERGE (delta one way, price other)', ten['div'], rec['div'])
    big = lambda X: (X.Dn.abs() > ten.Dn.abs().quantile(2/3)) & (X.Pn.abs() > ten.Pn.abs().quantile(2/3))
    block('DIVERGE, strong delta AND strong price', ten['div'] & big(ten), rec['div'] & big(rec))
    for k in (3, 4, 5):
        block(f'hour by hour: >= {k} of 6 hours diverge', ten.hours_div >= k, rec.hours_div >= k)
    block('path: cum delta vs price corr < -0.5', ten.path_corr < -0.5, rec.path_corr < -0.5)
    block('path: cum delta vs price corr > +0.5', ten.path_corr > 0.5, rec.path_corr > 0.5)
    d = ten[ten['div']]
    print('\nDIVERGE nights, context thirds (10y with price):')
    for col in ('VXN', 'term', 'relvol'):
        q = ten[col].quantile([1/3, 2/3]).values
        print(' ', col, {k: ci(g.with_price) for k, g in d.groupby(np.where(d[col] <= q[0], 'low', np.where(d[col] > q[1], 'high', 'mid')))})
    print('share of nights diverging', round(float(ten['div'].mean()), 3), '; >=4 of 6 hours', round(float((ten.hours_div >= 4).mean()), 3))

if __name__ == '__main__':
    main()
