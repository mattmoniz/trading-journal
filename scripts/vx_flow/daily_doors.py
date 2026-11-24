"""Daily options doors 2, 3, 4A, 6. Prereg: docs/DAILY_OPTIONS_DOORS_PREREG_20261124.md.
Usage: scratch/.venv/bin/python -W ignore scripts/vx_flow/daily_doors.py --door 2|3|4A|6 [--window explore|sealed]"""
import sys, os, json, pickle, numpy as np, pandas as pd, psycopg2
sys.path.insert(0, os.path.dirname(__file__))
import vx_flow_lead_explore as base
from gex_regime_explore import load_nq

SEALED = ('2025-05-17', '2026-06-15'); CACHE = 'scratch/vx_flow_daily_nq.pkl'

def build_daily():
    if os.path.exists(CACHE): return pickle.load(open(CACHE, 'rb'))
    nq, _ = load_nq(); rows = []
    for d, g in nq.groupby(nq.index.date):
        hm = g.index.hour * 60 + g.index.minute; r = g[(hm >= 570) & (hm < 960)]
        if len(r) < 300 or r['contract'].nunique() != 1: continue
        at = lambda m: (g[hm == m]['c'].iloc[0] if (hm == m).any() else np.nan)
        rows.append((pd.Timestamp(d), r['c'].max() - r['c'].min(), at(569), at(629), at(959), r['contract'].iloc[0]))
    D = pd.DataFrame(rows, columns=['d', 'rng', 'c0929', 'c1029', 'c1559', 'con']).set_index('d')
    days = list(D.index); gl = [np.nan]
    for i in range(1, len(days)):
        a, b = days[i - 1] + pd.Timedelta(hours=18), days[i] + pd.Timedelta(hours=9, minutes=30)
        x = nq[(nq.index >= a) & (nq.index < b)]
        gl.append(x['c'].max() - x['c'].min() if len(x) > 300 and x['contract'].nunique() == 1 else np.nan)
    D['glx_before'] = gl
    pickle.dump(D, open(CACHE, 'wb')); return D

def iv():
    e = base.env(); c = psycopg2.connect(host=e.get('DB_HOST', 'localhost'), port=int(e.get('DB_PORT', 5432)), dbname=e['DB_NAME'], user=e['DB_USER'], password=e['DB_PASSWORD'])
    x = pd.read_sql("SELECT trade_date::date AS d, symbol, close::float AS c FROM iv_daily_history ORDER BY 1", c); c.close()
    return x.pivot(index='d', columns='symbol', values='c').sort_index()

def prepare():
    D = build_daily().copy()
    med = D['rng'].shift(1).rolling(20).median()
    D['o1'] = D['rng'] / med
    D['o3'] = D['glx_before'] / D['glx_before'].shift(1).rolling(20, min_periods=10).median()   # J69 fix: one missing night no longer drops the next 20
    D['o2'] = np.sign(D['c1029'] - D['c0929']) * (D['c1559'] - D['c1029']) - 2.0
    D['oeff'] = (D['c1559'] - D['c0929']).abs() / D['rng']
    D['vol5'] = D['o1'].shift(1).rolling(5).mean()
    for k in (1, 3, 5):
        endc = D['c1559'].shift(-(k - 1)); samecon = D['con'].shift(-(k - 1)) == D['con']
        endd = pd.Series(D.index, index=D.index).shift(-(k - 1))
        crosses = (D.index < SEALED[0]) & (endd >= SEALED[0])          # J69: an explore outcome may not end inside the sealed window
        D[f'r{k}'] = np.where(samecon & ~crosses, (endc - D['c0929']) / med, np.nan)
    V = iv(); V.index = pd.to_datetime(V.index)
    prev = V.reindex(V.index.union(D.index)).ffill().shift(1).reindex(D.index)   # value of the previous available date
    # shift(1) above is on the union index; recompute strictly: last IV date < D
    pv = pd.DataFrame({col: [V[col][V.index < d].dropna().iloc[-1] if (V.index < d).any() and V[col][V.index < d].notna().any() else np.nan for d in D.index] for col in ['VIX', 'VIX1D', 'VIX9D', 'VXN', 'VVIX']}, index=D.index)
    prevprev = pd.DataFrame({'VIX_pp': [V['VIX'][V.index < d].dropna().iloc[-2] if (V.index < d).sum() > 1 else np.nan for d in D.index]}, index=D.index)
    D = D.join(pv).join(prevprev)
    D['vixchg'] = D['VIX'] - D['VIX_pp']
    # VIX stretch vs prior 20 closes (all strictly before D)
    st = []
    for d in D.index:
        s = V['VIX'][V.index < d].dropna()
        st.append((s.iloc[-1] - s.iloc[-21:-1].mean()) / s.iloc[-21:-1].std() if len(s) > 21 else np.nan)
    D['stretch'] = st
    return D

def pct_trailing(series, n=60):
    return series.rolling(n + 1).apply(lambda x: (x[:-1] < x[-1]).mean(), raw=True)

def ols_coef(df, y, xs):
    X = np.column_stack([np.ones(len(df))] + [df[x].values for x in xs])
    b, *_ = np.linalg.lstsq(X, df[y].values, rcond=None); return b

def boot(df, y, xs, fn, n=2000, block=20, seed=9):
    df = df.dropna(subset=[y] + xs); N = len(df); rng = np.random.default_rng(seed); obs = fn(ols_coef(df, y, xs)); bs = []
    for _ in range(n):
        idx = np.concatenate([np.arange(s, min(s + block, N)) for s in rng.integers(0, N, N // block + 1)])[:N]
        bs.append(fn(ols_coef(df.iloc[idx], y, xs)))
    bs = np.array(bs); p = max(2 * min((bs <= 0).mean(), (bs >= 0).mean()), 1 / n)
    th = np.array_split(np.arange(N), 3)
    return {'est': round(float(obs), 4), 'ci90': [round(float(np.percentile(bs, 5)), 4), round(float(np.percentile(bs, 95)), 4)], 'p': round(p, 4), 'n_days': N,
            'thirds': [round(float(fn(ols_coef(df.iloc[t], y, xs))), 4) for t in th]}

def z(D, cols):
    for c in cols: D['z_' + c] = (D[c] - D[c].mean()) / D[c].std()
    return ['z_' + c for c in cols]

def tercile_test(D, sig, y, extra_ctl=()):
    D = D.copy(); D['pct'] = pct_trailing(D[sig]); D = D.dropna(subset=['pct'])
    D['LOW'] = (D.pct < 1 / 3).astype(float); D['HIGH'] = (D.pct >= 2 / 3).astype(float)
    ctl = z(D, ['VIX', 'vol5'] + list(extra_ctl))
    r = boot(D, y, ['LOW', 'HIGH'] + ctl, lambda b: b[2] - b[1])
    r.update({'mean_LOW': round(float(D[D.LOW == 1][y].mean()), 3), 'mean_HIGH': round(float(D[D.HIGH == 1][y].mean()), 3)})
    return r

def main():
    door = sys.argv[sys.argv.index('--door') + 1]
    wname = sys.argv[sys.argv.index('--window') + 1] if '--window' in sys.argv else 'explore'
    D = prepare()
    ins = (D.index >= SEALED[0]) & (D.index < SEALED[1])
    res = {'door': door, 'window': wname, 'cells': []}
    def add(name, tier, r): r.update({'cell': name, 'tier': tier}); res['cells'].append(r); print(json.dumps(r))
    if door in ('2', '4A'):
        # percentiles computed on the full series (causal, trailing) BEFORE the window split
        if door == '2':
            D['r1d'] = D['VIX1D'] / D['VIX']; D['r9d'] = D['VIX9D'] / D['VIX']
            for sig in ('r1d', 'r9d'): D[sig + '_pct'] = pct_trailing(D[sig])
        else:
            D['vxn'] = D['VXN'] / D['VIX']; D['vvix'] = D['VVIX'] / D['VIX']
            for sig in ('vxn', 'vvix'): D[sig + '_pct'] = pct_trailing(D[sig])
    W = D[ins] if wname == 'sealed' else D[~ins]
    def terc(sig, y, extra=()):
        X = W.dropna(subset=[sig + '_pct', y]).copy(); X['LOW'] = (X[sig + '_pct'] < 1 / 3).astype(float); X['HIGH'] = (X[sig + '_pct'] >= 2 / 3).astype(float)
        ctl = z(X, ['VIX', 'vol5'] + list(extra)); r = boot(X, y, ['LOW', 'HIGH'] + ctl, lambda b: b[2] - b[1])
        r.update({'mean_LOW': round(float(X[X.LOW == 1][y].mean()), 3), 'mean_HIGH': round(float(X[X.HIGH == 1][y].mean()), 3), 'n_LOW': int(X.LOW.sum()), 'n_HIGH': int(X.HIGH.sum())}); return r
    if door == '2' and '--frozen' in sys.argv:      # joint sealed confirm: ONLY the frozen survivor cells (prereg amendment)
        for y in ('o1', 'o3'): add(f'r1d HIGH-LOW {y}', 'primary', terc('r1d', y, ['vixchg']))
    elif door == '2':
        for y in ('o1', 'o3', 'o2'): add(f'r1d HIGH-LOW {y}', 'primary', terc('r1d', y, ['vixchg']))
        add('r9d HIGH-LOW o1', 'secondary', terc('r9d', 'o1', ['vixchg']))
    elif door == '4A':
        for sig in ('vxn', 'vvix'):
            for y in ('o1', 'oeff'): add(f'{sig} HIGH-LOW {y}', 'primary', terc(sig, y))
    elif door == '3':
        X = W.copy(); idx = X.index
        def third_fri(y, m):
            d = pd.Timestamp(y, m, 1); f = d + pd.Timedelta(days=(4 - d.weekday()) % 7) + pd.Timedelta(days=14); return f
        opex = []
        for y in range(2022, 2027):
            for m in range(1, 13):
                f = third_fri(y, m)
                if f.date() == pd.Timestamp('2025-04-18').date(): f = pd.Timestamp('2025-04-17')
                opex.append(f)
        opex = pd.DatetimeIndex(opex)
        def wk(d): return d - pd.Timedelta(days=d.weekday())
        opex_weeks = set(wk(f) for f in opex); post_weeks = set(wk(f) + pd.Timedelta(days=7) for f in opex)
        vix_exp = set()
        for i in range(len(opex) - 1): vix_exp.add(wk(opex[i + 1] - pd.Timedelta(days=30)))
        X['wk'] = [wk(d) for d in idx]; X['dow'] = idx.weekday
        X['PRE'] = X.wk.isin(opex_weeks) & (X.dow <= 3); X['POST'] = X.wk.isin(post_weeks) & (X.dow <= 2)
        X['CTRL'] = ~X.wk.isin(opex_weeks) & ~X.wk.isin(post_weeks)
        X['VEXP'] = X.wk.isin(vix_exp) & X.dow.isin([1, 2])
        for arm, dows in (('POST', [0, 1, 2]), ('PRE', [0, 1, 2, 3])):
            for y in ('o1', 'oeff'):
                S = X[(X[arm] | X.CTRL) & X.dow.isin(dows)].dropna(subset=[y, 'VIX', 'vol5']).copy(); S['A'] = S[arm].astype(float)
                ctl = z(S, ['VIX', 'vol5']); r = boot(S, y, ['A'] + ctl, lambda b: b[1])
                r.update({'mean_arm': round(float(S[S.A == 1][y].mean()), 3), 'mean_ctrl': round(float(S[S.A == 0][y].mean()), 3), 'n_arm': int(S.A.sum())})
                add(f'{arm} - CONTROL {y}', 'primary', r)
        S = X[(X.VEXP | X.CTRL) & X.dow.isin([1, 2])].dropna(subset=['o1', 'VIX', 'vol5']).copy(); S['A'] = S.VEXP.astype(float)
        ctl = z(S, ['VIX', 'vol5']); r = boot(S, 'o1', ['A'] + ctl, lambda b: b[1]); r['n_arm'] = int(S.A.sum()); add('VIX-expiry Tue-Wed - CONTROL o1', 'secondary', r)
    elif door == '6':
        X = W.dropna(subset=['stretch', 'VIX', 'vol5']).copy(); ctl = z(X, ['stretch', 'VIX', 'vol5'])
        for k in (1, 3, 5): add(f'stretch -> R{k}', 'primary', boot(X.dropna(subset=[f'r{k}']), f'r{k}', ctl, lambda b: b[1]))
        X['INV'] = (X['VIX9D'] > X['VIX']).astype(float); add('inversion -> R3', 'secondary', boot(X.dropna(subset=['r3', 'VIX9D']), 'r3', ['INV'] + ctl[1:], lambda b: b[1]))
        X['sq'] = pd.qcut(X['stretch'], 5, labels=False); res['stretch_quintile_R3'] = X.groupby('sq')['r3'].agg(['size', 'mean']).round(3).reset_index().to_dict('records'); print('quintiles R3', res['stretch_quintile_R3'])
    prim = sorted([c for c in res['cells'] if c['tier'] == 'primary'], key=lambda c: c['p'])
    for i, c in enumerate(prim): c['holm_pass'] = all(pp['p'] <= 0.10 / (len(prim) - j) for j, pp in enumerate(prim[:i + 1]))
    print('HOLM', [(c['cell'], c['p'], c['holm_pass']) for c in prim])
    out = f'reports/daily_door{door}_{wname}{"_frozen" if "--frozen" in sys.argv else ""}_2026-11-24.json'; json.dump(res, open(out, 'w'), indent=1, default=str); print('wrote', out)

if __name__ == '__main__':
    main()
