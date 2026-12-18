"""Register row 649 (described): the user 2026-12-17 'If the losses of the down week change anything with regards to how the [break and run] trades,
make sure you account for that'. Explore years only (2016-09..2025-05; 2010-16 already spent on the down-week flag). After a down week, grouped by how big the
loss was (standard deviations of daily moves, and daily ranges), does break and run trade differently: target / stop / time mix, longs vs shorts, and does a
different stop (0.25 / 0.5 / 1.0 x the range distance) or target (1 / 1.5 / 2 x) suit the bigger losses better than the live 0.25 / 1.0?
Family null: the loss size shuffled across down weeks (500), the largest group-specific gain over the live terms beyond the all-down-weeks gain.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/down_week_loss_trade_shape.py"""
import os, sys, json
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
import opening_half_hour_vault as V  # noqa: E402
import older_years_checks as OYC  # noqa: E402
import globex_break_run as GBR  # noqa: E402
import range_traverse as RT  # noqa: E402
from break_down_week_vault import week_flag, ADR_NOW  # noqa: E402
from down_week_shape import shapes  # noqa: E402
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'down_week_loss_trade_shape'); os.makedirs(OUT, exist_ok=True)
STOPS, TARGETS, LIVE = (0.25, 0.5, 1.0), (1.0, 1.5, 2.0), (0.25, 1.0)
COMBOS = [(f, t) for f in STOPS for t in TARGETS]
KEY = ['cell', 'trade_date', 'ns']

def per_root(root):
    B = V.frame(root, 'calib'); D = week_flag(B)
    g = B[~B.thin].groupby('trade_date'); D = D.join(pd.DataFrame({'hi_s': g.high.max(), 'lo_s': g.low.min()}), how='left')
    D['adr'] = (D.hi_s - D.lo_s).shift(1).rolling(20, min_periods=15).mean()
    W = shapes(D); nxt = {v: k for k, v in dict(zip(W.index, W.index.to_series().shift(-1))).items() if isinstance(v, str)}
    E, _ = RT.events(B, P={}); X = E[E.cell.isin(OYC.CELLS)].reset_index(drop=True)
    base = None
    for f, t in COMBOS:
        Z = GBR.trades(B, X, f, True, t); Z = Z.assign(**{f'u_{f}_{t}': 2 * ADR_NOW * GBR.net(Z), f'c_{f}_{t}': Z.code})
        keep = KEY + [f'u_{f}_{t}', f'c_{f}_{t}']
        base = Z[KEY + ['side', 'adr', 'risk', 'dist']].join(Z[keep[3:]]) if base is None else base.merge(Z[keep], on=KEY, how='inner')
    del B
    base['day'] = pd.to_datetime(base.trade_date); base = base[base.day <= '2025-05-16']
    base = base.merge(D[['week']], left_on='day', right_index=True, how='left'); base['pw'] = base.week.map(nxt); base['root'] = root
    return base.join(W[['net', 'sigma', 'adr_units']], on='pw')

def tertile(x, wk):
    q = pd.Series(x.values, index=wk.values).groupby(level=0).first().quantile([1/3, 2/3]).values
    return pd.Series(np.where(x <= q[0], '1 biggest falls', np.where(x > q[1], '3 smallest falls', '2 middle')), index=x.index)

def table(Z, grp):
    """Per group: exits at the live terms, longs / shorts, and every stop / target combo ($ a trade, halves)."""
    out = {}; lv = f'{LIVE[0]}_{LIVE[1]}'
    for k, g in Z.groupby(grp):
        hh = g.day < pd.Timestamp('2021-01-01'); c = g[f'c_{lv}']
        out[k] = dict(weeks=int(g.pw.nunique()), trades=int(len(g)),
                      exits=dict(target=round(float((c == 1).mean()), 3), stop=round(float((c == -1).mean()), 3), time=round(float((c == 0).mean()), 3)),
                      long=[int((g.side > 0).sum()), round(float(g[g.side > 0][f'u_{lv}'].mean()), 1)], short=[int((g.side < 0).sum()), round(float(g[g.side < 0][f'u_{lv}'].mean()), 1)],
                      risk_adr=round(float((g.risk / g.adr).median()), 3),
                      combos={f'{f}/{t}': [round(float(g[f'u_{f}_{t}'].mean()), 1), round(float(g[hh][f'u_{f}_{t}'].mean()), 1), round(float(g[~hh][f'u_{f}_{t}'].mean()), 1)] for f, t in COMBOS})
    return out

def stat(Z, grp):
    """Largest group-specific gain of any combo over the live terms, beyond that combo's gain on all down weeks; and the largest long-minus-short swing vs all."""
    lv = f'u_{LIVE[0]}_{LIVE[1]}'; allg = {c: Z[f'u_{c[0]}_{c[1]}'].mean() - Z[lv].mean() for c in COMBOS}
    ls_all = Z[Z.side > 0][lv].mean() - Z[Z.side < 0][lv].mean(); best = side = 0.0
    for _, g in Z.groupby(grp):
        if len(g) < 100: continue
        for c in COMBOS: best = max(best, (g[f'u_{c[0]}_{c[1]}'].mean() - g[lv].mean()) - allg[c])
        side = max(side, abs((g[g.side > 0][lv].mean() - g[g.side < 0][lv].mean()) - ls_all))
    return best, side

def main():
    Z = pd.concat([per_root(r) for r in ('NQ', 'ES')], ignore_index=True); Z = Z[Z.net.notna()]
    Z.to_parquet(os.path.join(OUT, 'trades.parquet'))
    dz, uz = Z[Z.net < 0].copy(), Z[Z.net > 0].copy(); res = {'after_up_weeks': table(uz.assign(g='all'), 'g'), 'after_down_weeks': table(dz.assign(g='all'), 'g')}
    print(f"after DOWN weeks {len(dz)} trades, after UP weeks {len(uz)}")
    obs = {}
    for f in ('sigma', 'adr_units'):
        dz[f'g_{f}'] = tertile(dz[f], dz.pw); res[f] = table(dz, f'g_{f}'); obs[f] = stat(dz, f'g_{f}')
    W = dz.drop_duplicates('pw').set_index('pw')[['sigma', 'adr_units']]; rng = np.random.default_rng(649); nb, ns = [], []
    for _ in range(500):
        perm = dict(zip(W.index, rng.permutation(W.index))); d2 = dz.copy(); d2[['sigma', 'adr_units']] = W.loc[d2.pw.map(perm)].to_numpy(); b = s = 0.0
        for f in ('sigma', 'adr_units'):
            gb, gs = stat(d2, tertile(d2[f], d2.pw)); b = max(b, gb); s = max(s, gs)
        nb.append(b); ns.append(s)
    ob = max(v[0] for v in obs.values()); osd = max(v[1] for v in obs.values())
    res['family'] = dict(best_terms_gain=round(ob, 1), p_terms=round(float((np.array(nb) >= ob).mean()), 3), side_swing=round(osd, 1), p_side=round(float((np.array(ns) >= osd).mean()), 3))
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=float)
    for k in ('after_up_weeks', 'after_down_weeks', 'sigma', 'adr_units'):
        print(f"\n== {k}")
        for g, v in sorted(res[k].items()):
            print(f"  {g}: weeks {v['weeks']} trades {v['trades']} exits {v['exits']} long {v['long']} short {v['short']} risk {v['risk_adr']}")
            print('     ' + ' | '.join(f"{c} {x[0]:+.1f} [{x[1]:+.1f},{x[2]:+.1f}]" for c, x in v['combos'].items()))
    print('\nfamily', res['family'])

if __name__ == '__main__':
    main()
