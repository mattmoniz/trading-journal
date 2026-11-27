"""VX aggressor-flow ratio as a lead for NQ direction. Prereg: docs/VX_FLOW_LEAD_NQ_PREREG_20261124.md.
Usage: scratch/.venv/bin/python scripts/vx_flow/vx_flow_lead_explore.py [--window explore|sealed]
"""
import os, sys, json, numpy as np, pandas as pd, psycopg2

DATA = '/mnt/c/SierraChart-DTC/Data'
CHAIN = ['VXF26', 'VXG26', 'VXH26', 'VXJ26', 'VXK26', 'VXM26', 'VXN26', 'VXQ26', 'VXU26', 'VXV26', 'VXX26', 'VXZ26', 'VXF27']
# F26..M26 added 2026-11-24 (user download); cutoff = last trade date in the .scid minus 3 days, volume cross normally rolls earlier
EXPIRY_CUTOFF = {'VXF26': '2026-01-18', 'VXG26': '2026-02-15', 'VXH26': '2026-03-15', 'VXJ26': '2026-04-12', 'VXK26': '2026-05-16', 'VXM26': '2026-06-14', 'VXN26': '2026-07-17', 'VXQ26': '2026-08-14', 'VXU26': '2026-09-11', 'VXV26': '2026-10-16', 'VXX26': '2026-11-13'}
WINDOWS = {'explore': ('2026-06-15', '2026-11-25'), 'sealed': ('2026-01-27', '2026-06-15')}
REC = np.dtype([('t', '<i8'), ('o', '<f4'), ('h', '<f4'), ('l', '<f4'), ('c', '<f4'), ('nt', '<u4'), ('v', '<u4'), ('bv', '<u4'), ('av', '<u4')])

def iter_scid_chunks(path, chunk_recs=500_000):
    """Yield valid VX .scid record chunks without loading the whole file into memory (hr-028)."""
    with open(path, 'rb') as f:
        f.seek(56)
        while True:
            a = np.fromfile(f, dtype=REC, count=chunk_recs)
            if len(a) == 0:
                break
            yield a[(a['c'] > 0) & (a['c'] < 200)]


def vx_minutes(sym):
    parts = []
    for a in iter_scid_chunks(f'{DATA}/{sym}_FUT_CFE.scid'):
        if len(a) == 0:
            continue
        ts = pd.to_datetime(a['t'] // 1_000_000, unit='s', origin=pd.Timestamp('1899-12-30')).tz_localize('UTC').tz_convert('America/New_York').tz_localize(None)
        df = pd.DataFrame({'m': ts.floor('min'), 'c': a['c'].astype(float), 'v': a['v'].astype(np.int64), 'bv': a['bv'].astype(np.int64), 'av': a['av'].astype(np.int64)})
        parts.append(df.groupby('m').agg(c=('c', 'last'), v=('v', 'sum'), bv=('bv', 'sum'), av=('av', 'sum')))
    if not parts:
        return pd.DataFrame(columns=['c', 'v', 'bv', 'av'])
    return pd.concat(parts).groupby(level=0).agg(c=('c', 'last'), v=('v', 'sum'), bv=('bv', 'sum'), av=('av', 'sum'))


def vx_front_schedule(confirm_days=2, chain=CHAIN):
    """Return (per_sym_minutes, rolls_ts_idx, rolls_readable) for front-month VX contract.

    confirm_days=2 (2026-11-25, J69/J135): the next contract must out-trade the current one on 2 consecutive RTH days
    (or the expiry cutoff is reached); avoids the one-day holiday flip VXN26 -> VXQ26 on 2026-06-19 (Juneteenth).
    """
    per = {s: vx_minutes(s) for s in chain}
    rth = {}
    for s, g in per.items():
        if len(g) == 0:
            rth[s] = pd.Series(dtype=np.int64)
            continue
        hm = g.index.hour * 60 + g.index.minute
        r = g[(hm >= 570) & (hm < 960)]
        rth[s] = r.groupby(r.index.date)['v'].sum()
    dates = sorted(set().union(*[set(x.index) for x in rth.values()]))
    k, rolls, streak = 0, [], 0
    for d in dates:
        if k + 1 >= len(chain):
            break
        cur, nxt = chain[k], chain[k + 1]
        vc, vn = rth[cur].get(d, 0), rth[nxt].get(d, 0)
        streak = streak + 1 if (vn > vc and vn > 0) else 0
        if streak >= confirm_days or str(d) >= EXPIRY_CUTOFF.get(cur, '2099'):
            rolls.append((pd.Timestamp(f'{d} 18:00'), k + 1))
            k += 1
            streak = 0
    return per, rolls, [(str(t), chain[i]) for t, i in rolls]


def vx_front(confirm_days=1):
    """confirm_days=1 reproduces rows 158-169. confirm_days=2 uses vx_front_schedule."""
    per, rolls, readable = vx_front_schedule(confirm_days=confirm_days)
    parts, start, idx = [], pd.Timestamp('2000-01-01'), 0
    for ts, ni in rolls + [(pd.Timestamp('2100-01-01'), None)]:
        g = per[CHAIN[idx]]
        parts.append(g[(g.index >= start) & (g.index < ts)].assign(sym=CHAIN[idx]))
        start, idx = ts, (ni if ni is not None else idx)
    return pd.concat(parts), readable

def env():
    e = {}
    for line in open('.env'):
        if '=' in line and not line.startswith('#'):
            k, v = line.strip().split('=', 1); e[k] = v.strip('"')
    return e

def nq_minutes(lo, hi):
    e = env()
    c = psycopg2.connect(host=e.get('DB_HOST', 'localhost'), port=int(e.get('DB_PORT', 5432)), dbname=e['DB_NAME'], user=e['DB_USER'], password=e['DB_PASSWORD'])
    df = pd.read_sql("SELECT ts, contract, close::float AS c FROM price_bars_primary WHERE ts >= %s AND ts < %s ORDER BY ts", c, params=(lo, hi))
    c.close()
    return df.set_index('ts')

def session_of(t):
    hm = t.hour * 60 + t.minute
    if 570 <= hm < 960: return 'RTH'
    if hm >= 1080 or hm < 570: return 'GLX'
    return None

def build(vx, nq, k, h, L, lo, hi):
    full = pd.date_range(lo, hi, freq='min', inclusive='left')
    V = vx.reindex(full); N = nq.reindex(full)
    av, bv = V['av'].fillna(0).values, V['bv'].fillna(0).values
    vc = V['c'].ffill().values; vsym = V['sym'].ffill().values
    nc, ncon = N['c'].values, N['contract'].values
    pos = {t: i for i, t in enumerate(full)}
    rows = []
    for i, t in enumerate(full):
        if t.minute % 15: continue
        s = session_of(t)
        if s is None: continue
        hm = t.hour * 60 + t.minute
        if s == 'RTH' and not (585 <= hm <= 960 - h): continue
        if s == 'GLX' and not (hm >= 1110 or hm <= 570 - h): continue
        a0, a1 = i - L - k, i - L          # VX bars [t-L-k, t-L-1]
        b0, b1 = i - k - 1, i - 1           # NQ close t-k-1 .. t-1 (past return over k)
        f1 = i + h - 1                      # NQ close t+h-1
        if a0 < 1 or f1 >= len(full): continue
        A, B = av[a0:a1].sum(), bv[a0:a1].sum()
        if A + B < 20: continue
        if np.isnan(nc[b0]) or np.isnan(nc[b1]) or np.isnan(nc[f1]): continue
        if not (ncon[b0] == ncon[b1] == ncon[f1]): continue
        if vsym[a0 - 1] != vsym[a1 - 1] or np.isnan(vc[a0 - 1]) or np.isnan(vc[a1 - 1]): continue
        # session date: Globex evening belongs to the next trading day
        d = (t + pd.Timedelta(hours=6)).date()
        w0, w1 = a0 - 1, a1 - 1             # NQ close over the SAME window as the VX flow (confound control, amendment 1)
        if np.isnan(nc[w0]) or np.isnan(nc[w1]) or ncon[w0] != ncon[b1]: continue
        rows.append((t, d, s, (A - B) / (A + B), nc[b1] - nc[b0], vc[a1 - 1] - vc[a0 - 1], nc[f1] - nc[b1], nc[w1] - nc[w0], nc[b1] - nc[w1]))
    return pd.DataFrame(rows, columns=['t', 'day', 'sess', 'flow', 'nq_past', 'vx_chg', 'fwd', 'nq_vxwin', 'nq_since'])

CTL = ['nq_past', 'vx_chg']
def fit(df, ctl=None):
    z = lambda x: (x - x.mean()) / x.std()
    cols = [z(df['flow'])] + [z(df[c]) for c in (ctl or CTL) if df[c].std() > 0]
    X = np.column_stack([np.ones(len(df))] + cols)
    beta, *_ = np.linalg.lstsq(X, df['fwd'].values, rcond=None)
    return beta[1]

def boot(df, n=2000, seed=7):
    rng = np.random.default_rng(seed); days = df['day'].unique(); g = {d: x for d, x in df.groupby('day')}
    out = [fit(pd.concat([g[d] for d in rng.choice(days, len(days))])) for _ in range(n)]
    obs = fit(df); out = np.array(out)
    p = 2 * min((out <= 0).mean(), (out >= 0).mean())
    return obs, np.percentile(out, 5), np.percentile(out, 95), max(p, 1 / n)

def main():
    global CTL
    if '--ctl2' in sys.argv: CTL = ['nq_past', 'vx_chg', 'nq_vxwin', 'nq_since']
    wname = sys.argv[sys.argv.index('--window') + 1] if '--window' in sys.argv else 'explore'
    lo, hi = WINDOWS[wname]
    vx, rolls = vx_front(); nq = nq_minutes(lo, hi)
    vx = vx[(vx.index >= lo) & (vx.index < hi)]
    res = {'window': wname, 'range': [lo, hi], 'rolls': rolls, 'cells': []}
    if '--frozen-cell' in sys.argv:   # amendment 2: the ONE sealed run, k15 h30 L15 RTH only
        d = build(vx, nq, 15, 30, 15, lo, hi); d = d[d['sess'] == 'RTH'].copy()
        obs, cl, ch, p = boot(d)
        d['q'] = pd.qcut(d['flow'], 5, labels=False)
        tb = d[d.q == 4]['fwd'].mean() - d[d.q == 0]['fwd'].mean()
        days = sorted(d['day'].unique()); th = np.array_split(days, 3)
        r = {'cell': 'k15 h30 L15 RTH ctl2', 'n': len(d), 'days': len(days), 'pts_per_sd': round(obs, 3), 'ci90': [round(cl, 3), round(ch, 3)], 'p': round(p, 4),
             'thirds': [round(fit(d[d['day'].isin(x)]), 2) for x in th], 'top_minus_bottom_quintile': round(tb, 2),
             'quintile_means': d.groupby('q')['fwd'].mean().round(2).tolist(), 'PASS': bool(obs > 0 and cl > 0 and tb > 0)}
        res['frozen'] = r; print(json.dumps(r))
        out = f'reports/vx_flow_lead_nq_{wname}_frozen_2026-11-24.json'; json.dump(res, open(out, 'w'), indent=1, default=str); print('wrote', out); return
    for k, h, tier in [(15, 30, 'primary'), (5, 15, 'secondary')]:
        for L in (0, 15):
            df = build(vx, nq, k, h, L, lo, hi)
            for s in ('RTH', 'GLX'):
                d = df[df['sess'] == s]
                obs, cl, ch, p = boot(d)
                days = sorted(d['day'].unique()); th = np.array_split(days, 3)
                thirds = [round(fit(d[d['day'].isin(x)]), 2) for x in th]
                rho = d['flow'].corr(d['fwd'], method='spearman')
                res['cells'].append({'tier': tier, 'k': k, 'h': h, 'lag': L, 'sess': s, 'n': len(d), 'days': len(days),
                    'pts_per_sd': round(obs, 3), 'ci90': [round(cl, 3), round(ch, 3)], 'p': round(p, 4), 'thirds': thirds, 'spearman_raw': round(rho, 4),
                    'fwd_sd_pts': round(d['fwd'].std(), 1)})
                print(json.dumps(res['cells'][-1]))
    prim = sorted([c for c in res['cells'] if c['tier'] == 'primary'], key=lambda c: c['p'])
    m = len(prim)
    for i, c in enumerate(prim):
        c['holm_pass'] = all(pp['p'] <= 0.10 / (m - j) for j, pp in enumerate(prim[:i + 1]))
    os.makedirs('reports', exist_ok=True)
    out = f'reports/vx_flow_lead_nq_{wname}{"_ctl2" if "--ctl2" in sys.argv else ""}_2026-11-24.json'
    json.dump(res, open(out, 'w'), indent=1, default=str); print('wrote', out)

if __name__ == '__main__':
    main()
