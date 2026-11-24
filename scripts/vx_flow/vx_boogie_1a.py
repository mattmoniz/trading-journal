"""Door 1a: boogie expansion vs SAME-DAY control, hour-normalised. Prereg: docs/VX_BOOGIE_1A_SAMEDAY_PREREG_20261124.md.
Usage: scratch/.venv/bin/python -W ignore scripts/vx_flow/vx_boogie_1a.py [--window explore|sealed] [--cells RTH:15,GLX:15]"""
import sys, os, json, numpy as np, pandas as pd, psycopg2
sys.path.insert(0, os.path.dirname(__file__))
import vx_flow_lead_explore as base
from vx_triggers_explore import trailing, WINDOWS
from vx_boogie_explore import scan, cooldown_h

def events_days():
    e = base.env(); c = psycopg2.connect(host=e.get('DB_HOST', 'localhost'), port=int(e.get('DB_PORT', 5432)), dbname=e['DB_NAME'], user=e['DB_USER'], password=e['DB_PASSWORD'])
    d = pd.read_sql("SELECT DISTINCT event_date FROM event_calendar WHERE event_type IN ('CPI','NFP','FOMC_DECISION')", c); c.close()
    return set(pd.to_datetime(d['event_date']).dt.date)

def sameday(b, k, n=2000, seed=21):
    gb = b.groupby('day')['y'].mean(); gk = k.groupby('day')['y'].mean()
    days = gb.index.intersection(gk.index); d = (gb[days] - gk[days])
    if len(d) < 5: return None
    rng = np.random.default_rng(seed); v = d.values
    bs = np.array([rng.choice(v, len(v)).mean() for _ in range(n)])
    p = max(2 * min((bs <= 0).mean(), (bs >= 0).mean()), 1 / n)
    th = np.array_split(np.arange(len(v)), 3)
    pos = d[d > 0].sort_values(ascending=False); top5 = float(pos.head(5).sum() / d.sum()) if d.sum() > 0 else None
    return {'mean_diff': round(float(v.mean()), 3), 'ci90': [round(float(np.percentile(bs, 5)), 3), round(float(np.percentile(bs, 95)), 3)], 'p': round(p, 4),
            'days': int(len(v)), 'thirds': [round(float(v[t].mean()), 3) for t in th], 'top5_share': None if top5 is None else round(top5, 2)}

def main():
    wname = sys.argv[sys.argv.index('--window') + 1] if '--window' in sys.argv else 'explore'
    cells = None
    if '--cells' in sys.argv: cells = {tuple([x.split(':')[0], int(x.split(':')[1])]) for x in sys.argv[sys.argv.index('--cells') + 1].split(',')}
    lo, hi = WINDOWS[wname]; warm = str((pd.Timestamp(lo) - pd.Timedelta(days=35)).date())
    vx, _ = base.vx_front(); nq = base.nq_minutes(warm, hi)
    full = pd.date_range(warm, hi, freq='min', inclusive='left'); V = vx.reindex(full); N = nq.reindex(full)
    vc = V['c'].ffill(limit=30).values.astype(float); vsym = V['sym'].ffill(limit=30).values
    nc = N['c'].values.astype(float); ncon = N['contract'].values
    ev = events_days(); res = {'window': wname, 'cells': []}
    for L in (15, 0):
        if cells is not None and not any(l == L for _, l in cells): continue
        c = scan(full, nc, ncon, vc, vsym, L); c['hour'] = c.t.dt.hour
        c['sh'] = c.sess + '_' + c.hour.astype(str)
        qm = trailing(c, lambda x: x['qrng'].values, [0.5]); vq = trailing(c, lambda x: x['dvx'].values, [0.25, 0.75, 0.90])
        hm = trailing(c.assign(sess=c.sh), lambda x: x['frng'].values, [0.5])
        k = list(zip(c.sess, c.day)); kh = list(zip(c.sh, c.day))
        c['qmed'] = [qm.get(z, [np.nan])[0] for z in k]; c['hmed'] = [hm.get(z, [np.nan])[0] for z in kh]
        v = [vq.get(z, [np.nan] * 3) for z in k]; c['v25'] = [x[0] for x in v]; c['v75'] = [x[1] for x in v]; c['v90'] = [x[2] for x in v]
        c = c[(c.t >= pd.Timestamp(lo)) & c.qmed.notna() & c.hmed.notna() & c.v90.notna() & (c.hmed > 0)].copy()
        c['y'] = c.frng / c.hmed; quiet = c.qrng <= c.qmed
        bo = cooldown_h(c[quiet & (c.dvx >= c.v90)]); ct = cooldown_h(c[quiet & (c.dvx >= c.v25) & (c.dvx <= c.v75)])
        for s in ('RTH', 'GLX'):
            if cells is not None and (s, L) not in cells: continue
            b, kk = bo[bo.sess == s], ct[ct.sess == s]
            r = sameday(b, kk); tier = 'primary' if L == 15 else 'secondary'
            cell = {'tier': tier, 'lag': L, 'sess': s, 'subset': 'all_days', 'n_boogie': len(b), 'n_control': len(kk), **(r or {'note': 'too few paired days'})}
            res['cells'].append(cell); print(json.dumps(cell))
            r2 = sameday(b[~b.day.isin(ev)], kk[~kk.day.isin(ev)])
            cell2 = {'tier': 'secondary', 'lag': L, 'sess': s, 'subset': 'non_event_days', **(r2 or {'note': 'too few'})}
            res['cells'].append(cell2); print(json.dumps(cell2))
    prim = sorted([x for x in res['cells'] if x['tier'] == 'primary' and 'p' in x], key=lambda x: x['p'])
    for i, x in enumerate(prim): x['holm_pass'] = all(pp['p'] <= 0.10 / (len(prim) - j) for j, pp in enumerate(prim[:i + 1]))
    for x in prim: x['gatekeeper'] = bool(x['holm_pass'] and all(t > 0 for t in x['thirds']) and (x['top5_share'] is not None and x['top5_share'] < 0.45) and x['mean_diff'] >= 0.10)
    print('PRIMARY', [(x['sess'], x['mean_diff'], x['p'], x['holm_pass'], x['gatekeeper']) for x in prim])
    out = f'reports/vx_boogie_1a_{wname}_2026-11-24.json'; json.dump(res, open(out, 'w'), indent=1, default=str); print('wrote', out)

if __name__ == '__main__':
    main()
