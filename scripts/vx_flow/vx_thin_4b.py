"""Doors 5A (VIX thin side, trade proxy) and 4B (beta-residual VX surprise).
Preregs: docs/VX_THIN_SIDE_NQ_PREREG_20261124.md (amendment 1), docs/VX_BETA_RESIDUAL_4B_PREREG_20261124.md.
Usage: scratch/.venv/bin/python -W ignore scripts/vx_flow/vx_thin_4b.py --part 5A|4B [--window explore|sealed]"""
import sys, os, json, numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import vx_flow_lead_explore as base
from vx_triggers_explore import trailing, WINDOWS

def sess_of(t, h):
    hm = t.hour * 60 + t.minute
    if 585 <= hm <= 960 - h: return 'RTH'
    if hm >= 1110 or hm <= 570 - h: return 'GLX'
    return None

def build(L, lo, hi, warm):
    vx, _ = base.vx_front(); nq = base.nq_minutes(warm, hi)
    full = pd.date_range(warm, hi, freq='min', inclusive='left'); V = vx.reindex(full); N = nq.reindex(full)
    vc = V['c'].ffill(limit=30).values.astype(float); vsym = V['sym'].ffill(limit=30).values
    av = V['av'].fillna(0).values; bv = V['bv'].fillna(0).values
    dvc = np.r_[np.nan, np.diff(vc)]; same = np.r_[False, vsym[1:] == vsym[:-1]]; dvc = np.where(same, dvc, np.nan)
    up = np.nan_to_num(np.clip(dvc, 0, None)); dn = np.nan_to_num(np.clip(-dvc, 0, None))
    cu = lambda a: np.r_[0, np.cumsum(a)]
    CA, CB, CU, CD = cu(av), cu(bv), cu(up), cu(dn)
    nc = N['c'].values.astype(float); ncon = N['contract'].values
    rows = []
    for i in range(31 + L + 40, len(full) - 60):
        t = full[i]
        if t.minute % 15: continue
        s = sess_of(t, 60)
        if s is None: continue
        a0, a1 = i - L - 15, i - L                       # VX bars [t-L-15, t-L-1]
        b0 = i - L - 31
        if vsym[b0] != vsym[a1 - 1] or np.isnan(vc[b0]) or np.isnan(vc[a1 - 1]) or np.isnan(vc[a0 - 1]): continue
        seg = nc[i - 31:i + 60]
        if np.isnan(seg).any() or ncon[i - 31] != ncon[i + 59] or np.isnan(nc[b0]) or np.isnan(nc[a1 - 1]): continue
        A, B = CA[a1] - CA[a0], CB[a1] - CB[a0]; U, Dn = CU[a1] - CU[a0], CD[a1] - CD[a0]
        rows.append(dict(t=t, day=(t + pd.Timedelta(hours=6)).date(), sess=s, hour=t.hour, A=A, B=B, up_imp=U / A if A > 0 else np.nan, dn_imp=Dn / B if B > 0 else np.nan,
            flow=(A - B) / (A + B) if A + B > 0 else np.nan, vx_chg15=vc[a1 - 1] - vc[a0 - 1], nq_vxwin=nc[a1 - 1] - nc[a0 - 1], nq_since=nc[i - 1] - nc[a1 - 1],
            dvx30=vc[a1 - 1] - vc[b0], rnq30=nc[a1 - 1] - nc[b0], vxlvl=vc[a1 - 1], rng30=np.ptp(nc[i - 31:i]),
            fwd30=nc[i + 29] - nc[i - 1], frng60=np.ptp(nc[i:i + 60])))
    return pd.DataFrame(rows)

def add_trailing(df, col, q, name, key='sess'):
    tq = trailing(df.assign(sess=df[key]) if key != 'sess' else df, lambda x: x[col].values, q)
    k = list(zip(df[key], df.day)); vals = [tq.get(z, [np.nan] * len(q)) for z in k]
    for j, nm in enumerate(name): df[nm] = [v[j] for v in vals]

def wls(df, y, xs, fe=False, w=None):
    d = df[[y] + xs + ['day']].copy(); w = np.ones(len(d)) if w is None else np.asarray(w, float)
    keep = w > 0; d = d[keep]; w = w[keep]
    if fe:
        for c in [y] + xs:
            m = (d[c] * w).groupby(d['day']).transform('sum') / pd.Series(w, index=d.index).groupby(d['day']).transform('sum'); d[c] = d[c] - m
        X = d[xs].values
    else:
        X = np.column_stack([np.ones(len(d)), d[xs].values])
    sw = np.sqrt(w); b, *_ = np.linalg.lstsq(X * sw[:, None], d[y].values * sw, rcond=None)
    return b[0] if fe else b[1]

def boot(df, y, xs, fe=False, n=1500, seed=31):
    df = df.replace([np.inf, -np.inf], np.nan).dropna(subset=[y] + xs).reset_index(drop=True)
    for c in xs: df[c] = (df[c] - df[c].mean()) / df[c].std()
    days = np.array(sorted(df.day.unique())); di = df.day.map({d: i for i, d in enumerate(days)}).values; rng = np.random.default_rng(seed)
    obs = wls(df, y, xs, fe); bs = []
    for _ in range(n):
        w = np.bincount(rng.integers(0, len(days), len(days)), minlength=len(days))[di].astype(float)
        bs.append(wls(df, y, xs, fe, w))
    bs = np.array(bs); p = max(2 * min((bs <= 0).mean(), (bs >= 0).mean()), 1 / n)
    th = np.array_split(days, 3)
    thirds = [round(float(wls(df[df.day.isin(t)].reset_index(drop=True), y, xs, fe)), 4) for t in th]
    return {'est': round(float(obs), 4), 'ci90': [round(float(np.percentile(bs, 5)), 4), round(float(np.percentile(bs, 95)), 4)], 'p': round(float(p), 4), 'n': len(df), 'days': len(days), 'thirds': thirds}

def main():
    part = sys.argv[sys.argv.index('--part') + 1]
    wname = sys.argv[sys.argv.index('--window') + 1] if '--window' in sys.argv else 'explore'
    lo, hi = WINDOWS[wname]; warm = str((pd.Timestamp(lo) - pd.Timedelta(days=35)).date())
    res = {'part': part, 'window': wname, 'cells': []}
    for L in (15, 0):
        df = build(L, lo, hi, warm)
        add_trailing(df, 'rng30', [0.5], ['rng30_med']); df['y30'] = np.where(df.rng30_med > 0, df.fwd30 / df.rng30_med, np.nan)
        df['sh'] = df.sess + '_' + df.hour.astype(str); add_trailing(df, 'frng60', [0.5], ['hmed'], key='sh'); df['o1'] = np.where(df.hmed > 0, df.frng60 / df.hmed, np.nan)
        if part == '5A':
            add_trailing(df, 'A', [0.25], ['A25']); add_trailing(df, 'B', [0.25], ['B25'])
            df['imp_sum'] = df.up_imp + df.dn_imp; add_trailing(df, 'imp_sum', [0.5], ['imp_med'])
            df = df[(df.A >= df.A25) & (df.B >= df.B25)].copy()
            e = df.imp_med / 2; df['thin'] = np.log((df.up_imp + e) / (df.dn_imp + e)); df['thin_x_flow'] = df.thin * df.flow
        else:
            # trailing beta per session type from prior 20 session-days (decision points only)
            betas = {}
            for s, g in df.groupby('sess'):
                days = sorted(g.day.unique()); byd = {d: x for d, x in g.groupby('day')}
                for k, d in enumerate(days):
                    prev = days[max(0, k - 20):k]
                    if len(prev) < 20: continue
                    x = pd.concat([byd[p] for p in prev]); x = x[np.isfinite(x.rnq30) & np.isfinite(x.dvx30)]
                    betas[(s, d)] = np.polyfit(x.rnq30, x.dvx30, 1)[0] if len(x) > 30 else np.nan
            df['beta'] = [betas.get((s, d), np.nan) for s, d in zip(df.sess, df.day)]; df['e_vx'] = df.dvx30 - df.beta * df.rnq30
        df = df[(df.t >= pd.Timestamp(lo))]
        for s in ('RTH', 'GLX'):
            d = df[df.sess == s]; tier = 'primary' if L == 15 else 'secondary'
            if part == '5A':
                ctl = ['nq_vxwin', 'nq_since', 'vx_chg15', 'flow'] if L else ['nq_vxwin', 'vx_chg15', 'flow']
                r = boot(d, 'y30', ['thin'] + ctl); r.update(cell=f'{s} L{L} THIN_ABOVE -> 30m return', tier=tier); res['cells'].append(r); print(json.dumps(r))
                r = boot(d, 'y30', ['thin_x_flow', 'thin'] + ctl); r.update(cell=f'{s} L{L} flow x THIN_ABOVE -> 30m return', tier=tier); res['cells'].append(r); print(json.dumps(r))
            else:
                # amendment 1 (J69): dvx30 / rnq30 removed, they cancel e_vx exactly
                r = boot(d, 'o1', ['e_vx', 'vxlvl'], fe=True); r.update(cell=f'{s} L{L} e_vx -> next-hour range (day FE)', tier=tier); res['cells'].append(r); print(json.dumps(r))
                ctl = ['vxlvl'] + (['nq_since'] if L else [])   # amendment 1 (J69)
                r = boot(d, 'y30', ['e_vx'] + ctl); r.update(cell=f'{s} L{L} e_vx -> 30m return', tier=tier); res['cells'].append(r); print(json.dumps(r))
    prim = sorted([c for c in res['cells'] if c['tier'] == 'primary'], key=lambda c: c['p'])
    for i, c in enumerate(prim): c['holm_pass'] = all(pp['p'] <= 0.10 / (len(prim) - j) for j, pp in enumerate(prim[:i + 1]))
    print('HOLM', [(c['cell'], c['est'], c['p'], c['holm_pass']) for c in prim])
    json.dump(res, open(f'reports/vx_{part}_{wname}{"_amend1" if part == "4B" else ""}_2026-11-24.json', 'w'), indent=1, default=str)

if __name__ == '__main__':
    main()
