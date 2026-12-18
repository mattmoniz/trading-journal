"""Register row 643 (described): do slow macro / higher-timeframe states mark the overnight order-flow side's good stretches?
Night outcome y = side-signed 00:00 -> 14:30 move / ADR20 (row 638 nights.parquet). Features from the quant panel (daily marks, causal: only
rows with trade_date < the night's trade date) and CBOE VXN prior closes. Sealed window never loaded; trailing windows restart after it
(era B 2026-06-15.. gets the <= 120-day features only). Inference: calendar quarters are the resampling block (regimes are slow), and a
circular-shift family null over all features (max |rank corr|) for the best-of-N problem.
Usage: scratch/.venv/bin/python -I -W ignore scripts/edge_plan/ovn_flow_macro_regime.py"""
import os, sys, json
import numpy as np, pandas as pd
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant')); import panel as P  # noqa: E402
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'ovn_flow_side_10y')
USD = 872.1 * 2

def feats():
    def px(root):
        d = P.load(root); d = d[~d.thin_front] if 'thin_front' in d else d
        return d[['ret', 'px_ratio']].rename(columns=lambda c: f'{root}_{c}')
    D = px('NQ').join(px('ES'), how='left').join(px('ZN'), how='left').join(px('6E'), how='left')
    vx = P.load('VX'); D = D.join(vx[['vx_spread', 'mark']].rename(columns={'mark': 'vx1'}), how='left')
    iv = pd.read_csv(os.path.join(ROOT, 'scratch', 'iv', 'iv_daily_VXN.csv'), parse_dates=['trade_date']).set_index('trade_date').close
    D = D.join(iv.rename('vxn'), how='left'); D['era'] = np.where(D.index < '2025-06-01', 'A', 'B')
    out = []
    for era, g in D.groupby('era'):
        g = g.copy(); r = g.NQ_ret.fillna(0); p = (1 + r).cumprod()
        f = pd.DataFrame(index=g.index)
        f['trend200'] = p / p.rolling(200, min_periods=180).mean() - 1
        f['ret252'] = p / p.shift(252) - 1
        f['dd252'] = p / p.rolling(252, min_periods=200).max() - 1
        f['ret60'] = p / p.shift(60) - 1
        f['dd60'] = p / p.rolling(60).max() - 1
        f['rv60'] = r.rolling(60).std() * np.sqrt(252)
        f['rv_ratio'] = r.rolling(20).std() / r.rolling(120, min_periods=100).std()
        f['eff60'] = (p / p.shift(60) - 1).abs() / r.abs().rolling(60).sum()         # trend efficiency: 1 = straight line
        f['vxn60'] = g.vxn.rolling(60, min_periods=50).mean()
        zr = g.ZN_ret.fillna(0); f['zn_ret60'] = (1 + zr).cumprod().pipe(lambda q: q / q.shift(60) - 1)
        f['corr_nq_zn60'] = r.rolling(60).corr(zr)
        er = g.ES_ret.fillna(0); f['nq_vs_es60'] = f.ret60 - ((1 + er).cumprod().pipe(lambda q: q / q.shift(60) - 1))
        xr = g['6E_ret'].fillna(0); f['eur_ret60'] = (1 + xr).cumprod().pipe(lambda q: q / q.shift(60) - 1)
        f['vx_curve20'] = (g.vx_spread / g.vx1).rolling(20, min_periods=15).mean()
        out.append(f)
    return pd.concat(out).sort_index()

def main():
    N = pd.read_parquet(os.path.join(OUT, 'nights.parquet')).sort_values('d').reset_index(drop=True)
    F = feats()
    pos = F.index.searchsorted(N.d, 'left') - 1                                    # last panel row strictly before the night's trade date
    X = pd.concat([N[['d', 'y', 'side']].reset_index(drop=True), F.iloc[np.clip(pos, 0, None)].reset_index(drop=True)], axis=1)
    X.loc[pos < 0, F.columns] = np.nan
    X['usd'] = X.y * USD - 2; X['q'] = X.d.dt.to_period('Q')
    ten = X[X.d <= '2025-05-16'].copy(); rec = X[X.d >= '2026-06-15']
    cols = list(F.columns); h1 = ten.d < '2021-01-01'
    rng = np.random.default_rng(643)
    def rcorr(a, b):
        m = a.notna() & b.notna(); return a[m].rank().corr(b[m].rank())
    def qboot(df, f):
        qs = df.q.unique(); vals = []
        grp = {k: v for k, v in df.groupby('q')}
        for _ in range(1000):
            pick = rng.choice(qs, len(qs)); s = pd.concat([grp[k] for k in pick]); vals.append(rcorr(s[f], s.y))
        return np.nanquantile(vals, [.05, .95])
    rows = []
    for f in cols:
        c = rcorr(ten[f], ten.y); lo, hi = qboot(ten, f)
        cut = ten[f].quantile([1/3, 2/3]).values
        lab = lambda s: np.where(s <= cut[0], 'low', np.where(s > cut[1], 'high', 'mid'))
        t = {}
        for nm, g in (('h1', ten[h1]), ('h2', ten[~h1]), ('recent', rec)):
            g = g.dropna(subset=[f])
            t[nm] = {k: round(float(v), 1) for k, v in g.groupby(lab(g[f])).usd.mean().items()} if len(g) else {}
        rows.append(dict(feature=f, rank_corr=round(c, 3), q_ci=[round(lo, 3), round(hi, 3)], corr_h1=round(rcorr(ten[h1][f], ten[h1].y), 3),
                         corr_h2=round(rcorr(ten[~h1][f], ten[~h1].y), 3), corr_recent=round(rcorr(rec[f], rec.y), 3) if rec[f].notna().sum() > 30 else None,
                         usd_by_third=t, cuts=[round(float(x), 4) for x in cut]))
    obs = max(abs(r['rank_corr']) for r in rows)
    yv = ten.y.to_numpy(); null = []
    for _ in range(1000):
        k = rng.integers(120, len(yv) - 120); ys = pd.Series(np.roll(yv, k), index=ten.index)
        null.append(max(abs(rcorr(ten[f], ys)) for f in cols))
    fam_p = float((np.array(null) >= obs).mean())
    R = dict(rows=rows, best_abs_corr=round(obs, 3), family_p=round(fam_p, 3), nights_10y=len(ten), quarters=int(ten.q.nunique()))
    json.dump(R, open(os.path.join(OUT, 'macro_regime.json'), 'w'), indent=1, default=str)
    print('nights', len(ten), 'quarters', R['quarters'], 'best |rank corr|', R['best_abs_corr'], 'family p (circular shift)', R['family_p'])
    for r in rows:
        print(f"{r['feature']:14s} corr {r['rank_corr']:+.3f} q90 {r['q_ci']}  h1 {r['corr_h1']:+.3f} h2 {r['corr_h2']:+.3f} recent {r['corr_recent']}  $/night by third {r['usd_by_third']}")

if __name__ == '__main__':
    main()
