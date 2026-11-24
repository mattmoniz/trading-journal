"""'Ready to boogie': VIX bid while NQ is quiet -> expansion (O1) + bracket breakout (O2). Prereg: docs/VX_BOOGIE_BREAKOUT_PREREG_20261124.md."""
import sys, os, json, numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import vx_flow_lead_explore as base
from vx_triggers_explore import trailing, cooldown, boot_diff, boot_mean, WINDOWS

COST = 2.0; H = 60; W = 30

def sess_of(t):
    hm = t.hour * 60 + t.minute
    if 600 <= hm <= 900: return 'RTH'
    if hm >= 1140 or hm <= 510: return 'GLX'
    return None

def bracket(path, top, bot):
    for j, p in enumerate(path):
        if p > top:
            for q in path[j + 1:]:
                if q < bot: return q - p - COST
            return path[-1] - p - COST
        if p < bot:
            for q in path[j + 1:]:
                if q > top: return p - q - COST
            return p - path[-1] - COST
    return 0.0

def scan(full, nc, ncon, vc, vsym, L):
    out = []
    for i in range(W + L + 40, len(full) - H):
        t = full[i]; s = sess_of(t)
        if s is None: continue
        past = nc[i - W - 1:i]; fut = nc[i:i + H]
        if np.isnan(past).any() or np.isnan(fut).any() or ncon[i - W - 1] != ncon[i + H - 1]: continue
        a, b = i - 1 - L - W, i - 1 - L
        if np.isnan(vc[a]) or np.isnan(vc[b]) or vsym[a] != vsym[b]: continue
        top, bot = past.max(), past.min()
        out.append((t, (t + pd.Timedelta(hours=6)).date(), s, top - bot, vc[b] - vc[a], fut.max() - fut.min(), bracket(fut, top, bot)))
    return pd.DataFrame(out, columns=['t', 'day', 'sess', 'qrng', 'dvx', 'frng', 'o2'])

def main():
    wname = sys.argv[sys.argv.index('--window') + 1] if '--window' in sys.argv else 'explore'
    lo, hi = WINDOWS[wname]; warm = str((pd.Timestamp(lo) - pd.Timedelta(days=35)).date())
    vx, _ = base.vx_front(); nq = base.nq_minutes(warm, hi)
    full = pd.date_range(warm, hi, freq='min', inclusive='left')
    V = vx.reindex(full); N = nq.reindex(full)
    vc = V['c'].ffill(limit=30).values.astype(float); vsym = V['sym'].ffill(limit=30).values
    nc = N['c'].values.astype(float); ncon = N['contract'].values
    res = {'window': wname, 'cells': []}
    for L in (15, 0):
        c = scan(full, nc, ncon, vc, vsym, L)
        qm = trailing(c, lambda x: x['qrng'].values, [0.5]); fm = trailing(c, lambda x: x['frng'].values, [0.5])
        vq = trailing(c, lambda x: x['dvx'].values, [0.25, 0.75, 0.90])
        k = list(zip(c.sess, c.day))
        c['qmed'] = [qm.get(z, [np.nan])[0] for z in k]; c['fmed'] = [fm.get(z, [np.nan])[0] for z in k]
        v = [vq.get(z, [np.nan] * 3) for z in k]; c['v25'] = [x[0] for x in v]; c['v75'] = [x[1] for x in v]; c['v90'] = [x[2] for x in v]
        c = c[(c.t >= pd.Timestamp(lo)) & c.qmed.notna() & c.fmed.notna() & c.v90.notna()].copy()
        c['o1'] = c.frng / c.fmed
        quiet = c.qrng <= c.qmed
        bo = cooldown_h(c[quiet & (c.dvx >= c.v90)]); ct = cooldown_h(c[quiet & (c.dvx >= c.v25) & (c.dvx <= c.v75)])
        for s in ('RTH', 'GLX'):
            b, k2 = bo[bo.sess == s], ct[ct.sess == s]
            for o in ('o2', 'o1'):
                d, l, h, p = boot_diff(b[o].values, b.day.values, k2[o].values, k2.day.values)
                days = sorted(b.day.unique()); th = np.array_split(days, 3)
                cell = {'outcome': o, 'tier': 'primary' if (o == 'o2' and L == 15) else 'secondary', 'lag': L, 'sess': s,
                        'boogie_minus_control': round(d, 3), 'ci90': [round(l, 3), round(h, 3)], 'p': round(p, 4),
                        'boogie_mean': round(b[o].mean(), 3), 'control_mean': round(k2[o].mean(), 3), 'n_boogie': len(b), 'n_control': len(k2),
                        'boogie_days': len(days), 'boogie_thirds': [round(b[b.day.isin(z)][o].mean(), 2) for z in th],
                        'boogie_break_rate': round(float((b.o2 != 0).mean()), 3) if o == 'o2' else None}
                res['cells'].append(cell); print(json.dumps(cell))
    prim = sorted([x for x in res['cells'] if x['tier'] == 'primary'], key=lambda x: x['p'])
    for i, x in enumerate(prim): x['holm_pass'] = all(pp['p'] <= 0.10 / (len(prim) - j) for j, pp in enumerate(prim[:i + 1]))
    out = f'reports/vx_boogie_breakout_{wname}_2026-11-24.json'; json.dump(res, open(out, 'w'), indent=1, default=str); print('wrote', out)
    print('HOLM', [(x['sess'], x['p'], x['holm_pass']) for x in prim])

def cooldown_h(ev, mins=60):
    keep, last = [], {}
    for r in ev.sort_values('t').itertuples():
        k = (r.sess, r.day)
        if k in last and (r.t - last[k]) < pd.Timedelta(minutes=mins): continue
        last[k] = r.t; keep.append(r.Index)
    return ev.loc[keep]

if __name__ == '__main__':
    main()
