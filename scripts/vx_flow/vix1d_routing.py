"""Door 7: fade vs follow fires by VIX1D/VIX tercile (+ 1-min ROC strength). Prereg: docs/VIX1D_ROUTING_FIRES_PREREG_20261124.md."""
import sys, os, json, numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import vx_flow_lead_explore as base
import daily_doors as dd

def load_fires():
    f = pd.read_parquet('scratch/fire_sim/fire_sim_outcomes.parquet')
    f = f[f.is_cluster_primary & f.pass_real & f.valid_geometry & (f.filled_LIVE == True) & f.strategy_family.isin(['CONTINUATION', 'MEAN_REVERSION'])].copy()
    f['fired_at'] = pd.to_datetime(f.fired_at, format='mixed')
    added = pd.to_datetime(f.sim_forward_added_date, errors='coerce', format='mixed')
    blind = f.is_sim_forward.fillna(False).astype(bool) & added.notna() & (f.fired_at >= added)
    f = f[~blind]
    hm = f.fired_at.dt.hour * 60 + f.fired_at.dt.minute
    flood = (f.fired_at >= '2026-07-09') & (f.fired_at < '2026-09-17') & (hm >= 960) & (hm < 1080)
    f = f[~flood].copy(); f['sd'] = pd.to_datetime(f.session_date)
    return f

def roc_against(f):
    nq = base.nq_minutes(str((f.fired_at.min() - pd.Timedelta(days=3)).date()), str((f.fired_at.max() + pd.Timedelta(days=1)).date()))
    c = nq['c']; roc = c - c.shift(10); m = roc.rolling(50).mean(); s = roc.rolling(50).std()
    out = []
    for t, d in zip(f.fired_at, f.direction):
        k = t.floor('min') - pd.Timedelta(minutes=1)          # last bar fully closed before the fire (cv-118)
        if k not in roc.index or np.isnan(s.get(k, np.nan)): out.append(np.nan); continue
        r, mu, sd = roc[k], m[k], s[k]
        out.append(float(r < mu - 2 * sd) if d == 'LONG' else float(r > mu + 2 * sd))
    return out

def boot_days(df, fn, n=2000, seed=17):
    """Day-block bootstrap: resample session days; fn is evaluated on a weighted frame (weight = times the day was drawn)."""
    ks = np.array(sorted(df.sd.unique())); rng = np.random.default_rng(seed); obs = fn(df); bs = []
    day_idx = {k: i for i, k in enumerate(ks)}; di = df.sd.map(day_idx).values
    for _ in range(n):
        w = np.bincount(rng.integers(0, len(ks), len(ks)), minlength=len(ks))[di]
        v = fn(df.assign(_w=w))
        if v is not None and not np.isnan(v): bs.append(v)
    bs = np.array(bs); p = max(2 * min((bs <= 0).mean(), (bs >= 0).mean()), 1 / n)
    return {'est': round(float(obs), 2), 'ci90': [round(float(np.percentile(bs, 5)), 2), round(float(np.percentile(bs, 95)), 2)], 'p': round(float(p), 4), 'days': len(ks), 'n': len(df)}

def mean_or_nan(x):
    """Mean of x['y'] or of a Series, honouring bootstrap weights _w when present."""
    if isinstance(x, pd.DataFrame):
        w = x['_w'].values if '_w' in x else np.ones(len(x)); return np.sum(w * x['y'].values) / np.sum(w) if np.sum(w) > 0 else np.nan
    return x.mean() if len(x) else np.nan

def inter(df):
    h, l = df[df.terc == 'HIGH'], df[df.terc == 'LOW']
    return (mean_or_nan(h[h.fam == 'CONTINUATION']) - mean_or_nan(h[h.fam == 'MEAN_REVERSION'])) - (mean_or_nan(l[l.fam == 'CONTINUATION']) - mean_or_nan(l[l.fam == 'MEAN_REVERSION']))

def hl(fam):
    return lambda df: mean_or_nan(df[(df.fam == fam) & (df.terc == 'HIGH')]) - mean_or_nan(df[(df.fam == fam) & (df.terc == 'LOW')])

def main():
    f = load_fires()
    D = dd.prepare(); D['r1d'] = D['VIX1D'] / D['VIX']; D['pct'] = dd.pct_trailing(D['r1d'])
    D['terc'] = np.where(D.pct >= 2 / 3, 'HIGH', np.where(D.pct < 1 / 3, 'LOW', 'MID'))
    f = f.merge(D[['terc']], left_on='sd', right_index=True, how='left').dropna(subset=['terc'])
    f['fam'] = f.strategy_family; f['y'] = f.dollars_LIVE.astype(float); f['sess'] = np.where(f.session == 'RTH', 'RTH', 'GLX')
    f['roc_against'] = roc_against(f)
    res = {'n_fires': len(f), 'counts': f.groupby(['sess', 'fam', 'terc']).size().to_dict(), 'cells': []}
    res['counts'] = {str(k): int(v) for k, v in res['counts'].items()}
    def add(name, tier, df, fn):
        r = boot_days(df, fn); r.update({'cell': name, 'tier': tier})
        h1, h2 = df[df.sd < '2026-10-11'], df[df.sd >= '2026-10-13']
        r['halves'] = [round(float(fn(h1)), 2) if len(h1) else None, round(float(fn(h2)), 2) if len(h2) else None]
        res['cells'].append(r); print(json.dumps(r))
    for s in ('RTH', 'GLX'):
        d = f[f.sess == s]
        add(f'{s} interaction (follow-fade) HIGH minus LOW', 'primary', d, inter)
        add(f'{s} fade HIGH - LOW', 'primary', d, hl('MEAN_REVERSION'))
        add(f'{s} follow HIGH - LOW', 'secondary', d, hl('CONTINUATION'))
        dr = d[(d.fam == 'MEAN_REVERSION') & d.roc_against.notna()]
        add(f'{s} fade: ROC strong against minus not (1-min proxy)', 'secondary', dr, lambda x: mean_or_nan(x[x.roc_against == 1]) - mean_or_nan(x[x.roc_against == 0]))
    # Amendment 1 breakdown (pre-registered before any output): bet_class x session, >= 20 fires in both HIGH and LOW
    for (s_, bc), d in f.groupby(['sess', 'bet_class']):
        fam = 'CONTINUATION' if bc == 'CONTINUATION_LEGACY' else 'MEAN_REVERSION'
        d = d[d.fam == fam]
        nh, nl = int((d.terc == 'HIGH').sum()), int((d.terc == 'LOW').sum())
        if nh < 20 or nl < 20: continue
        add(f'{s_} {bc} ({fam}) HIGH - LOW', 'breakdown', d, hl(fam))
    for t in ('HIGH', 'LOW'):
        x = f[f.terc == t]; c = x.groupby('sd').size().sort_values(ascending=False)
        res[f'top5_days_share_{t}'] = round(float(c.head(5).sum() / c.sum()), 3)
    print('concentration', {k: v for k, v in res.items() if k.startswith('top5')})
    print('mean $ by sess/fam/terc:'); print(f.groupby(['sess', 'fam', 'terc']).y.agg(['size', 'mean']).round(2))
    prim = sorted([c for c in res['cells'] if c['tier'] == 'primary'], key=lambda c: c['p'])
    for i, c in enumerate(prim): c['holm_pass'] = all(pp['p'] <= 0.10 / (len(prim) - j) for j, pp in enumerate(prim[:i + 1]))
    print('HOLM', [(c['cell'], c['est'], c['p'], c['holm_pass']) for c in prim])
    bd = sorted([c for c in res['cells'] if c['tier'] == 'breakdown'], key=lambda c: c['p'])
    for i, c in enumerate(bd): c['holm_pass'] = all(pp['p'] <= 0.10 / (len(bd) - j) for j, pp in enumerate(bd[:i + 1]))
    print('BREAKDOWN HOLM', [(c['cell'], c['est'], c['p'], c['holm_pass']) for c in bd])
    json.dump(res, open('reports/vix1d_routing_fires_explore_2026-11-24.json', 'w'), indent=1, default=str)

if __name__ == '__main__':
    main()
