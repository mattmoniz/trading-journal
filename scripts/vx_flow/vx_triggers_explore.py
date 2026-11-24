"""VIX divergence (T1) and VIX spike fade (T2) as NQ triggers. Prereg: docs/VX_TRIGGERS_NQ_PREREG_20261124.md.
Usage: scratch/.venv/bin/python -W ignore scripts/vx_flow/vx_triggers_explore.py [--window explore|sealed]
Feature-only warm-up: thresholds/terciles use the 20 sessions BEFORE the window (VX/NQ features only, never outcomes).
"""
import sys, os, json, numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import vx_flow_lead_explore as base

COST = 2.0; H = 30; LB = 60; CD = 30
WINDOWS = {'explore': ('2026-06-15', '2026-11-25'), 'sealed': ('2026-01-27', '2026-06-15')}

def sess_ok(t):
    hm = t.hour * 60 + t.minute
    if 600 <= hm <= 930: return 'RTH'
    if hm >= 1140 or hm <= 540: return 'GLX'
    return None

def scan(full, nc, ncon, vc, vsym, L):
    """Return per-minute candidate rows for T1 and T2 (features + outcome), no thresholds applied yet."""
    n = len(full); out = []
    for i in range(LB + 31 + L + 2, n - H):
        t = full[i]
        if t.minute % 1: continue
        s = sess_ok(t)
        if s is None: continue
        a, b, f = i - LB - 1, i - 1, i + H - 1
        seg = nc[a:b + 1]
        if np.isnan(seg).any() or np.isnan(nc[f]) or ncon[a] != ncon[f]: continue
        vi0, vi1 = i - LB - 1 - L, i - 1 - L
        vseg = vc[vi0:vi1 + 1]
        if np.isnan(vseg).any() or vsym[vi0] != vsym[vi1] or vsym[vi1 - 30] != vsym[vi1]: continue
        nq_low = nc[b] < seg[:-1].min(); nq_high = nc[b] > seg[:-1].max()
        vlo, vhi = vseg.min(), vseg.max(); rng = vhi - vlo
        vpos = 0.5 if rng <= 0 else (vseg[-1] - vlo) / rng
        dvx = vc[vi1] - vc[vi1 - 30]; dnq = nc[b] - nc[b - 30]
        fwd = nc[f] - nc[b]
        day = (t + pd.Timedelta(hours=6)).date()
        out.append((t, day, s, nq_low, nq_high, vpos, dvx, dnq, fwd))
    return pd.DataFrame(out, columns=['t', 'day', 'sess', 'nq_low', 'nq_high', 'vpos', 'dvx', 'dnq', 'fwd'])

def trailing(df, col_fn, q, days_back=20):
    """Per (sess, day): quantile(s) of col over the previous `days_back` session-days of the same session type (causal)."""
    res = {}
    for s, g in df.groupby('sess'):
        days = sorted(g['day'].unique()); byday = {d: col_fn(x) for d, x in g.groupby('day')}
        for k, d in enumerate(days):
            prev = days[max(0, k - days_back):k]
            if len(prev) < days_back: continue
            vals = np.concatenate([byday[p] for p in prev]) if prev else np.array([])
            vals = vals[~np.isnan(vals)]
            if len(vals) < 30: continue
            res[(s, d)] = np.quantile(vals, q)
    return res

def cooldown(ev):
    keep, last = [], {}
    for r in ev.sort_values('t').itertuples():
        k = (r.sess, r.day)
        if k in last and (r.t - last[k]) < pd.Timedelta(minutes=CD): continue
        last[k] = r.t; keep.append(r.Index)
    return ev.loc[keep]

def boot_mean(x, days, n=2000, seed=11):
    df = pd.DataFrame({'x': x, 'd': days}); g = {k: v['x'].values for k, v in df.groupby('d')}; ks = list(g)
    rng = np.random.default_rng(seed); obs = df['x'].mean(); bs = []
    for _ in range(n):
        smp = rng.choice(ks, len(ks)); bs.append(np.concatenate([g[k] for k in smp]).mean())
    bs = np.array(bs); p = 2 * min((bs <= 0).mean(), (bs >= 0).mean())
    return obs, np.percentile(bs, 5), np.percentile(bs, 95), max(p, 1 / n)

def boot_diff(xa, da, xb, db, n=2000, seed=13):
    A = pd.DataFrame({'x': xa, 'd': da, 'g': 'a'}); B = pd.DataFrame({'x': xb, 'd': db, 'g': 'b'}); D = pd.concat([A, B])
    grp = {k: v for k, v in D.groupby('d')}; ks = list(grp); rng = np.random.default_rng(seed); bs = []
    obs = A['x'].mean() - B['x'].mean()
    for _ in range(n):
        s = pd.concat([grp[k] for k in rng.choice(ks, len(ks))]); a = s[s.g == 'a']['x']; b = s[s.g == 'b']['x']
        if len(a) and len(b): bs.append(a.mean() - b.mean())
    bs = np.array(bs); p = 2 * min((bs <= 0).mean(), (bs >= 0).mean())
    return obs, np.percentile(bs, 5), np.percentile(bs, 95), max(p, 1 / n)

def describe(x, days, t):
    days = np.asarray(days); u = sorted(set(days)); th = np.array_split(u, 3)
    thirds = [round(float(np.mean(x[np.isin(days, z)])), 2) if np.isin(days, z).any() else None for z in th]
    s = pd.Series(x).groupby(days).sum().sort_values(ascending=False)
    top5 = float(s.head(5).sum() / s.sum()) if s.sum() > 0 else None
    return {'n': int(len(x)), 'days': len(u), 'thirds': thirds, 'top5_share_of_total': None if top5 is None else round(top5, 2)}

def main():
    wname = sys.argv[sys.argv.index('--window') + 1] if '--window' in sys.argv else 'explore'
    lo, hi = WINDOWS[wname]
    warm = str((pd.Timestamp(lo) - pd.Timedelta(days=35)).date())
    vx, rolls = base.vx_front(); nq = base.nq_minutes(warm, hi)
    full = pd.date_range(warm, hi, freq='min', inclusive='left')
    V = vx.reindex(full); N = nq.reindex(full)
    vc, vsym = V['c'].ffill(limit=30).values.astype(float), V['sym'].ffill(limit=30).values   # last VX trade carried <= 30 min (sparse Globex prints)
    nc, ncon = N['c'].values.astype(float), N['contract'].values
    res = {'window': wname, 'range': [lo, hi], 'cells': []}
    for L in (15, 0):
        cand = scan(full, nc, ncon, vc, vsym, L)
        inwin = cand['t'] >= pd.Timestamp(lo)
        # ---- T1 divergence
        ext = cand[cand.nq_low | cand.nq_high].copy()
        ext['c'] = np.where(ext.nq_low, ext.vpos, 1 - ext.vpos)       # 1 = VX confirms the NQ extreme
        ext['sfwd'] = np.where(ext.nq_low, ext.fwd, -ext.fwd) - COST
        ext = cooldown(ext)
        terc = trailing(ext, lambda x: x['c'].values, [1 / 3, 2 / 3])
        ext['lo3'] = [terc.get((s, d), [np.nan, np.nan])[0] for s, d in zip(ext.sess, ext.day)]
        ext['hi3'] = [terc.get((s, d), [np.nan, np.nan])[1] for s, d in zip(ext.sess, ext.day)]
        ext = ext[(ext.t >= pd.Timestamp(lo)) & ext.lo3.notna()]
        # ---- T2 spike fade
        thr = trailing(cand, lambda x: x['dvx'].values, [0.05, 0.95])
        nthr = trailing(cand, lambda x: x['dnq'].values, [0.05, 0.95])
        c2 = cand[inwin].copy()
        c2['p5'] = [thr.get((s, d), [np.nan, np.nan])[0] for s, d in zip(c2.sess, c2.day)]
        c2['p95'] = [thr.get((s, d), [np.nan, np.nan])[1] for s, d in zip(c2.sess, c2.day)]
        c2['n5'] = [nthr.get((s, d), [np.nan, np.nan])[0] for s, d in zip(c2.sess, c2.day)]
        c2['n95'] = [nthr.get((s, d), [np.nan, np.nan])[1] for s, d in zip(c2.sess, c2.day)]
        c2 = c2[c2.p5.notna() & c2.n5.notna()]
        up, dn = c2.dvx >= c2.p95, c2.dvx <= c2.p5
        sp = c2[up | dn].copy(); sp['dirn'] = np.where(sp.dvx >= sp.p95, 1, -1)
        sp['sfwd'] = sp.dirn * sp.fwd - COST; sp = cooldown(sp)
        nqx = c2[~(up | dn) & ((c2.dnq <= c2.n5) | (c2.dnq >= c2.n95))].copy()
        nqx['dirn'] = np.where(nqx.dnq <= nqx.n5, 1, -1); nqx['sfwd'] = nqx.dirn * nqx.fwd - COST; nqx = cooldown(nqx)
        for s in ('RTH', 'GLX'):
            e = ext[ext.sess == s]; dv = e[e.c <= e.lo3]; cf = e[e.c >= e.hi3]
            o, l, h, p = boot_diff(dv.sfwd.values, dv.day.values, cf.sfwd.values, cf.day.values)
            om, lm, hm, pm = boot_mean(dv.sfwd.values, dv.day.values)
            res['cells'].append({'test': 'T1_divergence', 'tier': 'primary' if L == 15 else 'secondary', 'lag': L, 'sess': s,
                'diverge_minus_confirm': round(o, 2), 'ci90': [round(l, 2), round(h, 2)], 'p': round(p, 4),
                'diverge_net_mean': round(om, 2), 'diverge_net_ci90': [round(lm, 2), round(hm, 2)], 'confirm_net_mean': round(cf.sfwd.mean(), 2),
                'diverge': describe(dv.sfwd.values, dv.day.values, dv.t), 'n_confirm': len(cf)})
            print(json.dumps(res['cells'][-1]))
            g = sp[sp.sess == s]
            base_mean = (c2[c2.sess == s].fwd.mean())                     # unconditional drift per minute-event
            adj = g.sfwd.values - g.dirn.values * base_mean               # drift control for the direction mix
            o2, l2, h2, p2 = boot_mean(adj, g.day.values)
            gq = nqx[nqx.sess == s]
            o3, l3, h3, p3 = boot_diff(g.sfwd.values, g.day.values, gq.sfwd.values, gq.day.values)
            res['cells'].append({'test': 'T2_spike_fade', 'tier': 'primary' if L == 15 else 'secondary', 'lag': L, 'sess': s,
                'net_mean_drift_adj': round(o2, 2), 'ci90': [round(l2, 2), round(h2, 2)], 'p': round(p2, 4),
                'net_mean_raw': round(g.sfwd.mean(), 2), 'long_n': int((g.dirn == 1).sum()), 'short_n': int((g.dirn == -1).sum()),
                'long_net': round(g[g.dirn == 1].sfwd.mean(), 2), 'short_net': round(g[g.dirn == -1].sfwd.mean(), 2),
                'vs_nq_only': {'diff': round(o3, 2), 'ci90': [round(l3, 2), round(h3, 2)], 'p': round(p3, 4), 'nq_only_net': round(gq.sfwd.mean(), 2), 'nq_only_n': len(gq)},
                'detail': describe(adj, g.day.values, g.t)})
            print(json.dumps(res['cells'][-1]))
    prim = sorted([c for c in res['cells'] if c['tier'] == 'primary'], key=lambda c: c['p'])
    for i, c in enumerate(prim):
        c['holm_pass'] = all(pp['p'] <= 0.10 / (len(prim) - j) for j, pp in enumerate(prim[:i + 1]))
    out = f'reports/vx_triggers_nq_{wname}_2026-11-24.json'; json.dump(res, open(out, 'w'), indent=1, default=str); print('wrote', out)
    print('HOLM', [(c['test'], c['sess'], c['p'], c['holm_pass']) for c in prim])

if __name__ == '__main__':
    main()
