"""Dealer gamma (SqueezeMetrics GEX) as an NQ regime. Prereg: docs/GEX_REGIME_NQ_PREREG_20261124.md.
Usage: scratch/.venv/bin/python -W ignore scripts/vx_flow/gex_regime_explore.py [--window explore|sealed]"""
import sys, os, json, numpy as np, pandas as pd, psycopg2
sys.path.insert(0, os.path.dirname(__file__))
import vx_flow_lead_explore as base

SEALED = ('2025-05-17', '2026-06-15')

def load_nq():
    e = base.env(); c = psycopg2.connect(host=e.get('DB_HOST', 'localhost'), port=int(e.get('DB_PORT', 5432)), dbname=e['DB_NAME'], user=e['DB_USER'], password=e['DB_PASSWORD'])
    chunks = []
    for y0, y1 in [('2022-12-01', '2023-07-01'), ('2023-07-01', '2024-01-01'), ('2024-01-01', '2024-07-01'), ('2024-07-01', '2025-01-01'), ('2025-01-01', '2025-07-01'), ('2025-07-01', '2026-01-01'), ('2026-01-01', '2026-07-01'), ('2026-07-01', '2026-12-01')]:
        chunks.append(pd.read_sql("SELECT ts, contract, close::float AS c FROM price_bars_primary WHERE ts >= %s AND ts < %s ORDER BY ts", c, params=(y0, y1)))
    vix = pd.read_sql("SELECT trade_date::date AS d, close::float AS vix FROM iv_daily_history WHERE symbol='VIX' ORDER BY 1", c)
    c.close()
    return pd.concat(chunks).set_index('ts'), vix

def daily(nq):
    rows = []
    for d, g in nq.groupby(nq.index.date):
        t = g.index; hm = t.hour * 60 + t.minute
        r = g[(hm >= 570) & (hm < 960)]
        if len(r) < 300 or r['contract'].nunique() != 1: continue
        def at(m):
            x = g[hm == m]; return x['c'].iloc[0] if len(x) else np.nan
        rows.append((pd.Timestamp(d), r['c'].max() - r['c'].min(), at(569), at(629), at(959), r['contract'].iloc[0]))
    D = pd.DataFrame(rows, columns=['d', 'rng', 'c0929', 'c1029', 'c1559', 'con']).set_index('d')
    # Globex after D: 18:00 D .. 09:29 next trading day
    gl = []
    days = list(D.index)
    for i in range(len(days) - 1):
        a, b = days[i] + pd.Timedelta(hours=18), days[i + 1] + pd.Timedelta(hours=9, minutes=30)
        x = nq[(nq.index >= a) & (nq.index < b)]
        gl.append(x['c'].max() - x['c'].min() if len(x) > 300 and x['contract'].nunique() == 1 else np.nan)
    D['glx_rng'] = gl + [np.nan]
    D['o1'] = D['rng'] / D['rng'].shift(1).rolling(20).median()
    D['o3'] = D['glx_rng'] / D['glx_rng'].shift(1).rolling(20, min_periods=10).median()   # J69 fix (see daily_doors.py)
    m1 = D['c1029'] - D['c0929']; D['o2'] = np.sign(m1) * (D['c1559'] - D['c1029']) - 2.0
    D['vol5'] = D['o1'].shift(1).rolling(5).mean()
    return D

def ols_contrast(df, y, ctl):
    X = [np.ones(len(df)), df['LOW'].values, df['HIGH'].values] + [((df[c] - df[c].mean()) / df[c].std()).values for c in ctl]
    b, *_ = np.linalg.lstsq(np.column_stack(X), df[y].values, rcond=None); return b[1] - b[2]

def block_boot(df, y, ctl, n=2000, block=20, seed=5):
    rng = np.random.default_rng(seed); N = len(df); obs = ols_contrast(df, y, ctl); bs = []
    for _ in range(n):
        idx = np.concatenate([np.arange(s, min(s + block, N)) for s in rng.integers(0, N, N // block + 1)])[:N]
        bs.append(ols_contrast(df.iloc[idx], y, ctl))
    bs = np.array(bs); p = 2 * min((bs <= 0).mean(), (bs >= 0).mean())
    return obs, np.percentile(bs, 5), np.percentile(bs, 95), max(p, 1 / n)

def main():
    wname = sys.argv[sys.argv.index('--window') + 1] if '--window' in sys.argv else 'explore'
    gex = pd.read_csv('data/external/squeezemetrics_DIX.csv', parse_dates=['date']).sort_values('date').reset_index(drop=True)
    gex['pct'] = gex['gex'].rolling(250).apply(lambda x: (x[:-1] < x[-1]).mean() if len(x) else np.nan, raw=True)
    nq, vix = load_nq(); D = daily(nq)
    gd = gex.set_index('date'); vx = vix.set_index(pd.to_datetime(vix['d']))['vix']
    def prev(series, d):
        s = series[series.index < d]; return s.iloc[-1] if len(s) else np.nan
    D['gpct'] = [prev(gd['pct'], d) for d in D.index]; D['graw'] = [prev(gd['gex'], d) for d in D.index]; D['vixp'] = [prev(vx, d) for d in D.index]
    D = D.dropna(subset=['gpct', 'vixp', 'vol5'])
    ins = (D.index >= SEALED[0]) & (D.index < SEALED[1])
    D = D[ins] if wname == 'sealed' else D[~ins]
    D['LOW'] = (D['gpct'] < 1 / 3).astype(float); D['HIGH'] = (D['gpct'] >= 2 / 3).astype(float)
    res = {'window': wname, 'days': int(len(D)), 'range': [str(D.index.min().date()), str(D.index.max().date())], 'cells': []}
    for y in ('o1', 'o2', 'o3'):
        d = D.dropna(subset=[y])
        for tier, ctl in (('primary', ['vixp', 'vol5']), ('secondary_raw', [])):
            o, l, h, p = block_boot(d, y, ctl)
            th = np.array_split(np.arange(len(d)), 3)
            cell = {'y': y, 'tier': tier, 'n_days': len(d), 'low_minus_high': round(o, 3), 'ci90': [round(l, 3), round(h, 3)], 'p': round(p, 4),
                    'thirds': [round(ols_contrast(d.iloc[t], y, ctl), 3) for t in th],
                    'mean_LOW': round(d[d.LOW == 1][y].mean(), 3), 'mean_MID': round(d[(d.LOW == 0) & (d.HIGH == 0)][y].mean(), 3), 'mean_HIGH': round(d[d.HIGH == 1][y].mean(), 3),
                    'n_LOW': int(d.LOW.sum()), 'n_HIGH': int(d.HIGH.sum())}
            res['cells'].append(cell); print(json.dumps(cell))
    for y in ('o1', 'o2'):
        d = D.dropna(subset=[y]); neg = d['graw'] < 0
        res['cells'].append({'y': y, 'tier': 'secondary_sign', 'neg_mean': round(d[neg][y].mean(), 3), 'pos_mean': round(d[~neg][y].mean(), 3), 'n_neg': int(neg.sum())}); print(json.dumps(res['cells'][-1]))
    print('corr(gpct, vixp) =', round(D['gpct'].corr(D['vixp'], method='spearman'), 3), ' corr(gpct, vol5) =', round(D['gpct'].corr(D['vol5'], method='spearman'), 3))
    prim = sorted([c for c in res['cells'] if c['tier'] == 'primary'], key=lambda c: c['p'])
    for i, c in enumerate(prim): c['holm_pass'] = all(pp['p'] <= 0.10 / (len(prim) - j) for j, pp in enumerate(prim[:i + 1]))
    print('HOLM', [(c['y'], c['p'], c['holm_pass']) for c in prim])
    out = f'reports/gex_regime_nq_{wname}_2026-11-24.json'; json.dump(res, open(out, 'w'), indent=1, default=str); print('wrote', out)

if __name__ == '__main__':
    main()
