"""VIX spike-onset event study (frozen spec after Hydrogen J72). Prereg: docs/VX_SPIKE_ONSET_EVENT_STUDY_PREREG_20261125.md (FROZEN SPEC section).
Usage: scripts/msm/guard.sh 3000 scratch/.venv/bin/python -W ignore scripts/vx_flow/vx_spike_onset.py"""
import os, sys, json, numpy as np, pandas as pd, psycopg2
sys.path.insert(0, os.path.dirname(__file__))
import vx_flow_lead_explore as base
from vx_boogie_1a import events_days

LO, HI = '2026-06-15', '2026-11-25'; NPRIOR = 20; HS = (5, 15, 30, 60, 120, 240); SEED = 20261125
rng_glob = np.random.default_rng(SEED)

def win(hm, arm):
    if arm == 'A': return np.where((hm >= 600) & (hm <= 899), 'RTH', np.where((hm >= 1110) | (hm <= 509), 'GLX', None))
    return np.where((hm >= 600) & (hm <= 839), 'RTH', np.where((hm >= 1110) | (hm <= 449), 'GLX', None))

def trailing(df, key, col, fn):
    """(key value, day) -> fn(values of col over the previous NPRIOR session days of that key); days without NPRIOR priors are absent."""
    out = {}
    for k, g in df.groupby(key):
        days = sorted(g['day'].unique()); arr = {d: g.loc[g['day'] == d, col].values for d in days}
        for i, d in enumerate(days):
            prior = [p for p in days[:i] if np.isfinite(arr[p]).any()][-NPRIOR:]    # amendment 1 (J74): 20 prior days that HAVE values (no partial warm-up)
            if len(prior) < NPRIOR: continue
            v = np.concatenate([arr[p] for p in prior]); v = v[np.isfinite(v)]
            if len(v) >= 30: out[(k, d)] = fn(v)
    return out

def mapk(df, key, tab):
    return np.array([tab.get((k, d), np.nan) for k, d in zip(df[key], df['day'])])

def prior_vix_terc():
    e = base.env(); c = psycopg2.connect(host=e.get('DB_HOST', 'localhost'), port=int(e.get('DB_PORT', 5432)), dbname=e['DB_NAME'], user=e['DB_USER'], password=e['DB_PASSWORD'])
    v = pd.read_sql("SELECT trade_date::date AS d, close::float AS c FROM iv_daily_history WHERE symbol='VIX' AND trade_date >= %s ORDER BY 1", c, params=(LO,)); c.close()
    v['d'] = pd.to_datetime(v['d']).dt.date; out = {}
    def f(day):
        s = v[v.d < day].c.values
        if len(s) < 21: return None
        p = (s[:-1] < s[-1]).mean(); return 'H' if p >= 2 / 3 else ('L' if p < 1 / 3 else 'M')
    return f

def build(L):
    vx, rolls = base.vx_front(confirm_days=2); nq = base.nq_minutes(LO, HI)
    full = pd.date_range(LO, HI, freq='min', inclusive='left'); V = vx.reindex(full); N = nq.reindex(full)
    vc = V['c'].ffill(limit=30); vsym = V['sym'].ffill(limit=30); traded = V['c'].notna().astype(float); vol = V['v'].fillna(0)
    mu = vc.rolling(60).mean(); sd = vc.rolling(60).std(); cnt = vc.rolling(60).count(); trd = traded.rolling(60).sum(); v5 = vol.rolling(5).sum()
    same = (vsym == vsym.shift(59)); up = vc > vc.shift(1); dn = vc < vc.shift(1)
    nc = N['c']; ncon = N['contract']
    hm = full.hour * 60 + full.minute; sessA = win(hm, 'A'); sessB = win(hm, 'B')
    idx = np.where(sessA != None)[0]; idx = idx[(idx > 100 + L) & (idx < len(full) - 300)]
    j = idx - 1 - L
    C = pd.DataFrame({'i': idx, 't': full[idx], 'sess': sessA[idx], 'inB': sessB[idx] != None, 'hour': full[idx].hour})
    C['day'] = [(t + pd.Timedelta(hours=6)).date() for t in C.t]
    C['vc'] = vc.values[j]; C['vc1'] = vc.values[j - 1]; C['mu'] = mu.values[j]; C['mu1'] = mu.values[j - 1]; C['sd'] = sd.values[j]; C['sd1'] = sd.values[j - 1]
    C['ok_vx'] = (cnt.values[j] == 60) & same.values[j] & (vsym.values[j - 60] == vsym.values[j])
    C['trd'] = trd.values[j]; C['v5'] = v5.values[j]; C['up'] = up.values[j]; C['dn'] = dn.values[j]
    ncv = nc.values; conv = ncon.values
    rmax31 = nc.rolling(31).max().values; rmin31 = nc.rolling(31).min().values
    C['rngpre'] = rmax31[idx - 1] - rmin31[idx - 1]; C['rpre'] = ncv[idx - 1] - ncv[idx - 31]
    hmv = hm.values if hasattr(hm, 'values') else np.asarray(hm)
    endhm = np.where(C.sess == 'RTH', 959, 569)
    for h in HS:
        rmax = nc.rolling(h + 1).max().values; rmin = nc.rolling(h + 1).min().values; e = idx + h - 1
        hm_e = hmv[e]; inside = np.where(C.sess == 'RTH', (hm_e <= 959) & (hm_e >= 600), (hm_e <= 569) | (hm_e >= 1080))
        okc = (conv[idx - 31] == conv[e])
        C[f'g{h}'] = np.where(inside & okc, rmax[e] - rmin[e], np.nan); C[f's{h}'] = np.where(inside & okc, ncv[e] - ncv[idx - 1], np.nan)
    C['okc60'] = conv[idx - 31] == conv[idx + 59]
    C = C[C.ok_vx & C.okc60 & np.isfinite(C.rngpre)].copy()
    # trailing statistics (prior 20 session days of the same session type; data >= LO only)
    C['sh'] = C.sess + '_' + C.hour.astype(str)
    C['sdflr'] = mapk(C, 'sess', trailing(C, 'sess', 'sd', np.median))
    C['z'] = (C.vc - C.mu) / np.maximum(C.sd, C.sdflr); C['z1'] = (C.vc1 - C.mu1) / np.maximum(C.sd1, C.sdflr)
    C['k95'] = mapk(C, 'sess', trailing(C, 'sess', 'z', lambda v: np.quantile(v, .95)))
    C['k05'] = mapk(C, 'sess', trailing(C, 'sess', 'z', lambda v: np.quantile(v, .05)))
    C['az'] = C.z.abs(); C['azmed'] = mapk(C, 'sess', trailing(C, 'sess', 'az', np.median))
    C['rpmed'] = mapk(C, 'sh', trailing(C, 'sh', 'rngpre', np.median))
    C['Rng_pre'] = C.rngpre / C.rpmed; C['R_pre'] = C.rpre / C.rpmed
    C['rngP50'] = mapk(C, 'sess', trailing(C, 'sess', 'Rng_pre', np.median))
    for q in (7, 13, 20): C[f'rP{q}'] = mapk(C, 'sess', trailing(C, 'sess', 'R_pre', lambda v, q=q: np.quantile(v, q / 100)))
    for h in HS:
        md = mapk(C, 'sh', trailing(C, 'sh', f'g{h}', np.median)); C[f'G{h}'] = C[f'g{h}'] / md; C[f'S{h}'] = C[f's{h}'] / md
    C = C[np.isfinite(C.k95) & np.isfinite(C.rpmed) & np.isfinite(C.G60)].copy()
    C['yA'] = C[['G15', 'G30', 'G60']].mean(axis=1); C['yB'] = C[['S30', 'S60', 'S120']].mean(axis=1)
    # onsets, 60-min cooldown per (sess, day)
    def onset_mask(cond):
        out = np.zeros(len(C), bool); last = {}
        for k, (ok, t, s, d) in enumerate(zip(cond, C.t, C.sess, C.day)):
            if not ok: continue
            if (s, d) in last and (t - last[(s, d)]) < pd.Timedelta(minutes=60): continue
            out[k] = True; last[(s, d)] = t
        return out
    act = (C.trd >= 10) & (C.v5 > 0)
    C['on'] = onset_mask(((C.z >= C.k95) & (C.z1 < C.k95) & C.up & act).values)
    C['coll'] = onset_mask(((C.z <= C.k05) & (C.z1 > C.k05) & C.dn & act).values)
    return C

def dist_ok(C, mins, col='on'):
    """amendment 1 (J74): CAUSAL only - a row is excluded if an onset happened in the previous `mins` minutes (no conditioning on future onsets)."""
    ok = np.ones(len(C), bool); on = C[C[col]]
    for (s, d), g in C.groupby(['sess', 'day']):
        ts = on[(on.sess == s) & (on.day == d)].t.values
        if len(ts) == 0: continue
        dm = (g.t.values[:, None] - ts[None, :]) / np.timedelta64(1, 'm')
        ok[C.index.get_indexer(g.index)] = ~np.any((dm >= 0) & (dm < mins), axis=1)
    return ok

def cooldown(df, mins=60):
    keep, last = [], {}
    for r in df.sort_values('t').itertuples():
        k = (r.sess, r.day)
        if k in last and (r.t - last[k]) < pd.Timedelta(minutes=mins): continue
        last[k] = r.t; keep.append(r.Index)
    return df.loc[keep]

def summarize_days(diff, n=5000):
    v = diff.values; days = list(diff.index)
    bs = np.array([rng_glob.choice(v, len(v)).mean() for _ in range(n)]); p = max(2 * min((bs <= 0).mean(), (bs >= 0).mean()), 1 / n)
    th = np.array_split(np.arange(len(v)), 3); pos = diff[diff > 0].sort_values(ascending=False)
    top5 = float(pos.head(5).sum() / diff.sum()) if diff.sum() > 0 else None
    return {'est': round(float(v.mean()), 4), 'ci90': [round(float(np.percentile(bs, 5)), 4), round(float(np.percentile(bs, 95)), 4)], 'p': round(float(p), 4), 'days': len(v),
            'thirds': [round(float(v[t].mean()), 4) for t in th], 'top5_share': None if top5 is None else round(top5, 2)}

def armA(C, s, mask_days=None, onset_col='on'):
    x = C[(C.sess == s)]
    if mask_days is not None: x = x[~x.day.isin(mask_days)]
    on = x[x[onset_col] & (x.Rng_pre <= x.rngP50)]
    ctl = cooldown(x[(~x.on) & (~x.coll) & (x.Rng_pre <= x.rngP50) & (x.az <= x.azmed) & x.distA])
    a = on.groupby('day').yA.mean(); b = ctl.groupby('day').yA.mean(); days = a.index.intersection(b.index)
    return on, ctl, (a[days] - b[days])

def placebo_A(ctl, on, n=2000):
    """pseudo-onsets drawn from each day's own control pool (same count as real quiet onsets that day)."""
    per = {d: g.yA.values for d, g in ctl.groupby('day')}; k = on.groupby('day').size()
    days = [d for d in k.index if d in per and len(per[d]) > k[d]]
    out = []
    for _ in range(n):
        diffs = []
        for d in days:
            v = per[d]; pick = rng_glob.choice(len(v), k[d], replace=False); m = np.ones(len(v), bool); m[pick] = False
            diffs.append(v[pick].mean() - v[m].mean())
        out.append(np.mean(diffs))
    return np.array(out)

def armB(C, s, vt):
    x = C[(C.sess == s) & C.inB & np.isfinite(C.yB)].copy()
    x['vt'] = [vt(d) for d in x.day]; x = x[x.vt.notna()]
    x['bin'] = np.where(x.R_pre <= x.rP7, 0, np.where(x.R_pre <= x.rP13, 1, 2))
    on = x[x.on & (x.R_pre <= x.rP20)]
    ctl = cooldown(x[(~x.on) & (x.R_pre <= x.rP20) & (x.z < x.k95) & x.distB & x.noRecent])
    def stat(on_, ctl_):
        num = den = 0.0
        for key, g in on_.groupby(['vt', 'bin']):
            c = ctl_[(ctl_.vt == key[0]) & (ctl_.bin == key[1])]
            if len(c) == 0: continue
            num += len(g) * (g.yB.mean() - c.yB.mean()); den += len(g)
        return num / den if den else np.nan
    obs = stat(on, ctl); days = np.array(sorted(set(on.day) | set(ctl.day))); bs = []
    for _ in range(2000):
        pick = rng_glob.choice(days, len(days)); cnt = pd.Series(pick).value_counts()
        o = pd.concat([on[on.day == d] for d in cnt.index for _ in range(cnt[d])]) if len(on) else on
        c = pd.concat([ctl[ctl.day == d] for d in cnt.index for _ in range(cnt[d])])
        v = stat(o, c)
        if np.isfinite(v): bs.append(v)
    bs = np.array(bs); p = max(2 * min((bs <= 0).mean(), (bs >= 0).mean()), 1 / 2000)
    return {'est': round(float(obs), 4), 'ci90': [round(float(np.percentile(bs, 5)), 4), round(float(np.percentile(bs, 95)), 4)], 'p': round(float(p), 4),
            'n_onsets': len(on), 'n_controls': len(ctl), 'onset_days': int(on.day.nunique()), 'R_pre_mean_onset': round(float(on.R_pre.mean()), 3), 'R_pre_mean_ctrl': round(float(ctl.R_pre.mean()), 3),
            'raw_pts_onset_S60': round(float(on.s60.mean()), 1), 'raw_pts_ctrl_S60': round(float(ctl.s60.mean()), 1)}

def main():
    ev = events_days(); vt = prior_vix_terc(); res = {'cells': [], 'curves': {}}
    for L in (15, 0):
        C = build(L); C = C.reset_index(drop=True)
        C['distA'] = dist_ok(C, 60) & dist_ok(C, 60, 'coll'); C['distB'] = dist_ok(C, 120)   # amendment 1 (J74): causal; Arm A controls also clear of collapse onsets
        onl = C[C.on]; nr = np.ones(len(C), bool)
        for (s, d), g in C.groupby(['sess', 'day']):
            ts = onl[(onl.sess == s) & (onl.day == d)].t.values
            if len(ts) == 0: continue
            dm = (g.t.values[:, None] - ts[None, :]) / np.timedelta64(1, 'm'); nr[g.index] = ~np.any((dm >= 0) & (dm <= 60), axis=1)
        C['noRecent'] = nr
        print(f'L{L}: candidates {len(C)}, onsets', C.groupby('sess').on.sum().to_dict(), 'collapse', C.groupby('sess').coll.sum().to_dict(), flush=True)
        for s in ('RTH', 'GLX'):
            on, ctl, diff = armA(C, s); r = summarize_days(diff); pl = placebo_A(ctl, on); mu = pl.mean()
            r.update(cell=f'ArmA {s} L{L} spike-before-move expansion (mean G15/30/60, same-day)', tier='primary' if L == 15 else 'secondary', n_onsets=len(on), n_controls=len(ctl),
                     placebo_mean=round(float(mu), 4), p_placebo=round(float(((np.abs(pl - mu) >= abs(r['est'] - mu)).sum() + 1) / (len(pl) + 1)), 4),
                     onset_mean_yA=round(float(on.yA.mean()), 3), control_mean_yA=round(float(ctl.yA.mean()), 3))
            res['cells'].append(r); print(json.dumps(r), flush=True)
            _, _, d2 = armA(C, s, mask_days=ev); r2 = summarize_days(d2); r2.update(cell=f'ArmA {s} L{L} non-event days', tier='secondary'); res['cells'].append(r2); print(json.dumps(r2), flush=True)
            if L == 15:
                curve = {}
                for h in HS:
                    gcol = f'G{h}'; scol = f'S{h}'
                    curve[h] = {'G_onset': round(float(on[gcol].mean()), 3), 'G_ctrl': round(float(ctl[gcol].mean()), 3), 'S_onset': round(float(on[scol].mean()), 3), 'S_ctrl': round(float(ctl[scol].mean()), 3), 'n_onset': int(on[gcol].notna().sum())}
                res['curves'][f'ArmA_{s}'] = curve; print('curve', s, curve, flush=True)
                rb = armB(C, s, vt); rb.update(cell=f'ArmB {s} L{L} move-finished rebound (mean S30/60/120, long)', tier='secondary', structural_bar=0.25); res['cells'].append(rb); print(json.dumps(rb), flush=True)
                oc, cc, dc = armA(C, s, onset_col='coll'); rc = summarize_days(dc); rc.update(cell=f'Collapse {s} L{L} expansion after VIX collapse onset', tier='secondary', n_onsets=len(oc)); res['cells'].append(rc); print(json.dumps(rc), flush=True)
    prim = sorted([c for c in res['cells'] if c['tier'] == 'primary'], key=lambda c: c['p'])
    for i, c in enumerate(prim):
        c['holm_pass'] = all(pp['p'] <= 0.10 / (len(prim) - j) for j, pp in enumerate(prim[:i + 1]))
        c['gatekeeper'] = bool(c['holm_pass'] and c['p_placebo'] <= 0.10 and all(t > 0 for t in c['thirds']) and c['top5_share'] is not None and c['top5_share'] < 0.45 and c['est'] >= 0.10)
    print('PRIMARY', [(c['cell'], c['est'], c['p'], c.get('p_placebo'), c['holm_pass'], c['gatekeeper']) for c in prim])
    json.dump(res, open('reports/vx_spike_onset_explore_amend1_2026-11-25.json', 'w'), indent=1, default=str)

if __name__ == '__main__':
    main()
