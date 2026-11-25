"""Trade the 0DTE big-day flag: opening-range breakout on high-0DTE days. Prereg: docs/ODTE_ORB_PREREG_20261125.md.
Usage: scratch/.venv/bin/python -W ignore scripts/vx_flow/odte_orb.py [--window explore|sealed]"""
import os, sys, json, pickle, numpy as np, pandas as pd, psycopg2
sys.path.insert(0, os.path.dirname(__file__))
import vx_flow_lead_explore as base
import daily_doors as DD
COST = 2.0; SEALED = ('2025-05-17', '2026-06-15'); CACHE = 'scratch/odte_orb_bars.pkl'

def load_bars():
    if os.path.exists(CACHE): return pickle.load(open(CACHE, 'rb'))
    e = base.env(); c = psycopg2.connect(host=e.get('DB_HOST', 'localhost'), port=int(e.get('DB_PORT', 5432)), dbname=e['DB_NAME'], user=e['DB_USER'], password=e['DB_PASSWORD'])
    out = []
    for y0, y1 in [('2022-12-01', '2023-07-01'), ('2023-07-01', '2024-01-01'), ('2024-01-01', '2024-07-01'), ('2024-07-01', '2025-01-01'), ('2025-01-01', '2025-07-01'), ('2025-07-01', '2026-01-01'), ('2026-01-01', '2026-07-01'), ('2026-07-01', '2026-12-01')]:
        out.append(pd.read_sql("SELECT ts, contract, open::float o, high::float h, low::float l, close::float c FROM price_bars_primary WHERE ts >= %s AND ts < %s ORDER BY ts", c, params=(y0, y1)))
    c.close(); B = pd.concat(out).set_index('ts'); pickle.dump(B, open(CACHE, 'wb')); return B

MAX_ATT = int(sys.argv[sys.argv.index('--reentry') + 1]) if '--reentry' in sys.argv else 1

def trade(bars, t_or0, t_or1, t_last_entry, t_exit):
    """amendment 1: up to MAX_ATT attempts (re-entry after a stop). Returns (total_net_pts, first_side, attempts list[(side, net, how)]) or None."""
    r = _trade_multi(bars, t_or0, t_or1, t_last_entry, t_exit)
    if r is None: return None
    tot = sum(a[1] for a in r); return (tot, r[0][0] if r else 0, r)

def _trade_multi(bars, t_or0, t_or1, t_last_entry, t_exit):
    """ORB on one session's bars (DataFrame indexed by ts). Returns (net_pts, side) or (0.0, 0) if no breakout / invalid."""
    orb = bars[(bars.index >= t_or0) & (bars.index < t_or1)]
    if len(orb) < 25: return None
    hi, lo = orb.h.max(), orb.l.min()
    rest = bars[(bars.index >= t_or1) & (bars.index <= t_exit)]
    if len(rest) < 30: return None
    o, h, l, c = rest.o.values, rest.h.values, rest.l.values, rest.c.values; ts = rest.index
    atts = []; k = 0
    while k < len(rest) - 1 and len(atts) < MAX_ATT:
        if ts[k] > t_last_entry: break
        side = 1 if c[k] > hi else (-1 if c[k] < lo else 0)
        if side == 0: k += 1; continue
        entry = o[k + 1]; stop = lo if side == 1 else hi; done = None
        for m in range(k + 1, len(rest)):
            if m > k + 1 and ((side == 1 and o[m] <= stop) or (side == -1 and o[m] >= stop)): done = ((o[m] - entry) * side - COST, 'stop', m); break
            if (side == 1 and l[m] <= stop) or (side == -1 and h[m] >= stop): done = ((stop - entry) * side - COST, 'stop', m); break
        if done is None:
            atts.append((side, (c[-1] - entry) * side - COST, 'close')); break
        atts.append((side, done[0], done[1])); k = done[2] + 1
    return atts

def main():
    wname = sys.argv[sys.argv.index('--window') + 1] if '--window' in sys.argv else 'explore'
    D = DD.prepare(); D['r1d'] = D['VIX1D'] / D['VIX']; D['pct'] = DD.pct_trailing(D['r1d'])
    B = load_bars(); rows = []
    for d in D.index:
        p = D.at[d, 'pct']
        if not np.isfinite(p): continue
        ds = d.strftime('%Y-%m-%d')
        insealed = SEALED[0] <= ds < SEALED[1]
        if (wname == 'sealed') != insealed: continue
        day = B[(B.index >= d - pd.Timedelta(hours=6)) & (B.index < d + pd.Timedelta(hours=16, minutes=1))]
        if len(day) == 0: continue
        rth = day[(day.index >= d + pd.Timedelta(hours=9, minutes=30))]
        if rth.contract.nunique() != 1: continue
        r = trade(rth, d + pd.Timedelta(hours=9, minutes=30), d + pd.Timedelta(hours=10), d + pd.Timedelta(hours=15, minutes=30), d + pd.Timedelta(hours=15, minutes=55))
        g = day[(day.index < d + pd.Timedelta(hours=9, minutes=30))]
        gr = None
        if len(g) and g.contract.nunique() == 1:
            gr = trade(g, d - pd.Timedelta(hours=6), d - pd.Timedelta(hours=5), d + pd.Timedelta(hours=8), d + pd.Timedelta(hours=9, minutes=25))
        rows.append(dict(day=d, flag=bool(p >= 2 / 3), rth=None if r is None else r[0], rth_side=None if r is None else r[1], glx=None if gr is None else gr[0], glx_side=None if gr is None else gr[1], rth_atts=None if r is None else r[2], glx_atts=None if gr is None else gr[2]))
    X = pd.DataFrame(rows); rng = np.random.default_rng(20261125); res = {'window': wname, 'n_days': len(X)}
    def block(v, n=5000, b=5):
        v = np.asarray(v); N = len(v); out = []
        for _ in range(n):
            idx = np.concatenate([np.arange(s, min(s + b, N)) for s in rng.integers(0, N, N // b + 1)])[:N]; out.append(v[idx].mean())
        return np.array(out)
    for sess in ('rth', 'glx'):
        x = X.dropna(subset=[sess]).sort_values('day'); T = x[x.flag]; O = x[~x.flag]
        b1 = block(T[sess].values); p1_lo = float(np.percentile(b1, 5))
        # P2: difference with a joint block bootstrap over the full calendar
        v = x[sess].values; f = x.flag.values; N = len(v); diffs = []
        for _ in range(3000):
            idx = np.concatenate([np.arange(s, min(s + 5, N)) for s in rng.integers(0, N, N // 5 + 1)])[:N]
            ff, vv = f[idx], v[idx]
            if ff.any() and (~ff).any(): diffs.append(vv[ff].mean() - vv[~ff].mean())
        diffs = np.array(diffs); obs = T[sess].mean() - O[sess].mean()
        perm = []
        for _ in range(2000):
            pf = rng.permutation(f); perm.append(v[pf].mean() - v[~pf].mean())
        perm = np.array(perm); mu = perm.mean(); p_perm = float(((np.abs(perm - mu) >= abs(obs - mu)).sum() + 1) / (len(perm) + 1))
        th = np.array_split(np.arange(len(T)), 3); dsum = T.set_index('day')[sess]; pos = dsum[dsum > 0].sort_values(ascending=False)
        top5 = float(pos.head(5).sum() / dsum.sum()) if dsum.sum() > 0 else None
        cell = {'session': sess, 'trade_days': len(T), 'other_days': len(O), 'P1_mean_net_pts': round(float(T[sess].mean()), 2), 'P1_ci90': [round(p1_lo, 2), round(float(np.percentile(b1, 95)), 2)],
                'P2_diff_vs_other_days': round(float(obs), 2), 'P2_ci90': [round(float(np.percentile(diffs, 5)), 2), round(float(np.percentile(diffs, 95)), 2)], 'P2_placebo_p': round(p_perm, 4),
                'other_days_mean': round(float(O[sess].mean()), 2), 'all_days_mean': round(float(x[sess].mean()), 2),
                'thirds_trade_days': [round(float(T[sess].values[t].mean()), 2) for t in th], 'top5_share': None if top5 is None else round(top5, 2),
                'long_mean': round(float(T[T[f'{sess}_side'] == 1][sess].mean()), 2), 'short_mean': round(float(T[T[f'{sess}_side'] == -1][sess].mean()), 2), 'no_break_share': round(float((T[f'{sess}_side'] == 0).mean()), 3),
                'win_rate': round(float((T[sess] > 0).mean()), 3)}
        cell['PASS'] = bool(p1_lo > 0 and cell['P2_ci90'][0] > 0 and p_perm <= 0.10 and all(t > 0 for t in cell['thirds_trade_days']) and top5 is not None and top5 < 0.45)
        A = [a for lst in T[f'{sess}_atts'] if lst for a in lst]; by = {}
        for lst in T[f'{sess}_atts']:
            for i, a in enumerate(lst or []): by.setdefault(i + 1, []).append(a[1])
        cell['attempts_per_trade_day'] = round(len(A) / max(len(T), 1), 2); cell['by_attempt_mean'] = {k: [round(float(np.mean(v)), 2), len(v)] for k, v in sorted(by.items())}
        cell['worst_day'] = round(float(T[sess].min()), 1); cell['cap_hit_share'] = round(float(np.mean([len(l or []) >= MAX_ATT and (l[-1][2] == 'stop') for l in T[f'{sess}_atts']])), 3)
        cell['other_days_by_attempt'] = {}
        for lst in O[f'{sess}_atts']:
            for i, a in enumerate(lst or []): cell['other_days_by_attempt'].setdefault(i + 1, []).append(a[1])
        cell['other_days_by_attempt'] = {k: [round(float(np.mean(v)), 2), len(v)] for k, v in sorted(cell['other_days_by_attempt'].items())}
        res[sess] = cell; print(json.dumps(cell), flush=True)
    json.dump(res, open(f'reports/odte_orb_{wname}{"_reentry" + str(MAX_ATT) if MAX_ATT > 1 else ""}_2026-11-25.json', 'w'), indent=1, default=str)

if __name__ == '__main__':
    main()
