#!/usr/bin/env python3
"""Register row 661 (explore, ONE counted test; prereg docs/ODTE_ORB_DOWN_WEEK_EXPLORE_20261217.md, look 1746): does ODTE_ORB's breakout earn more after a down week?
The trade is ODTE_ORB's own _trade_multi (scripts/vx_flow/odte_orb.py, hr-022), on NQ cash days 2016-09..2025-05 (calib). Week flag = break_down_week_vault.week_flag.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/odte_orb_down_week.py run"""
import json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'vx_flow'))
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'odte_orb_down_week'); HALF = '2021-01-01'; REPS = 3000


def trades(root):
    import opening_half_hour_vault as V
    import break_down_week_vault as BW
    import odte_orb as OD
    assert OD.MAX_ATT == 1 and OD.COST == 2.0
    B = V.frame(root, 'calib'); D = BW.week_flag(B); B = B[~B.thin].copy(); B['st'] = (B.clock - 1) % 1440
    R = B[(B.st >= 570) & (B.st <= 959)]; rows = []
    for d, g in R.groupby('trade_date', sort=True):
        if g.contract.nunique() != 1: continue
        day = pd.DataFrame({'o': g.open.values, 'h': g.high.values, 'l': g.low.values, 'c': g.close.values}, index=g.st.values)
        a = OD._trade_multi(day, 570, 600, 930, 955)
        if not a: continue
        rows.append(dict(trade_date=pd.Timestamp(d), side=int(a[0][0]), net=float(a[0][1]), how=a[0][2]))
    T = pd.DataFrame(rows).set_index('trade_date').join(D[['down', 'week']], how='left').dropna(subset=['down']).reset_index()
    T['root'] = root; return T


def diff(Z): return float(Z[Z.down == 1].net.mean() - Z[Z.down == 0].net.mean())


def test(Z, seed=661):
    obs = diff(Z); wk = Z.week.unique(); G = {k: v for k, v in Z.groupby('week')}; rng = np.random.default_rng(seed)
    bs = np.array([diff(pd.concat([G[k] for k in rng.choice(wk, len(wk))])) for _ in range(REPS)]); h = Z.trade_date < pd.Timestamp(HALF)
    return dict(n=int(len(Z)), n_down=int((Z.down == 1).sum()), after_down=float(Z[Z.down == 1].net.mean()), after_up=float(Z[Z.down == 0].net.mean()), diff=obs,
                ci90=[float(np.nanquantile(bs, .05)), float(np.nanquantile(bs, .95))], p_pos=float(np.nanmean(bs <= 0)), halves=[diff(Z[h]), diff(Z[~h])])


def cells(Z):
    out = {}
    for lab, m in (('after_down', Z.down == 1), ('after_up', Z.down == 0)):
        z = Z[m]; out[lab] = dict(n=int(len(z)), pts=round(float(z.net.mean()), 2), usd_mnq=round(float(z.net.mean() * 2), 2), win=round(float((z.net > 0).mean()), 3),
                                  long=round(float(z[z.side == 1].net.mean()), 2), n_long=int((z.side == 1).sum()), short=round(float(z[z.side == -1].net.mean()), 2), n_short=int((z.side == -1).sum()))
    return out


def run():
    os.makedirs(OUT, exist_ok=True)
    NQ = trades('NQ')
    print(f"NQ trades {len(NQ)} ({NQ.trade_date.min().date()}..{NQ.trade_date.max().date()})")
    r = test(NQ); passed = r['diff'] > 0 and r['p_pos'] <= 0.05 and min(r['halves']) > 0
    print(f"COUNTED NQ ODTE breakout after DOWN weeks {r['after_down']:+.2f} pts ({r['n_down']}) vs after UP {r['after_up']:+.2f}; diff {r['diff']:+.2f} pts = ${2 * r['diff']:+.2f} MNQ (90% {r['ci90'][0]:+.2f}..{r['ci90'][1]:+.2f}) p {r['p_pos']:.3f}; halves {r['halves'][0]:+.2f} / {r['halves'][1]:+.2f} -> {'PASS' if passed else 'NOT SHOWN'}")
    desc = {'NQ': cells(NQ)}; print('  NQ cells', json.dumps(desc['NQ']))
    ES = trades('ES'); desc['ES'] = cells(ES); desc['ES_test'] = test(ES); print('  ES cells', json.dumps(desc['ES']), f"diff {desc['ES_test']['diff']:+.2f} p {desc['ES_test']['p_pos']:.3f}")
    desc['NQ_by_year'] = {str(y): round(diff(g), 1) for y, g in NQ.groupby(NQ.trade_date.dt.year)}; print('  NQ diff by year', desc['NQ_by_year'])
    try:
        import daily_doors as DD
        F = DD.prepare(); F['r1d'] = F['VIX1D'] / F['VIX']; F['pct'] = DD.pct_trailing(F['r1d']); flag = {pd.Timestamp(d).normalize(): bool(p >= 2 / 3) for d, p in F.pct.items() if np.isfinite(p)}
        NQ['flag'] = NQ.trade_date.map(lambda d: flag.get(d.normalize())); Fz = NQ[NQ.flag == True]
        desc['flagged'] = cells(Fz); print(f"  0DTE-flagged NQ days ({len(Fz)}, {Fz.trade_date.min().date() if len(Fz) else '-'}..):", json.dumps(desc['flagged']))
    except Exception as e:
        print('  flagged-day description skipped:', e)
    json.dump(dict(main=r, desc=desc, passed=bool(passed)), open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=float)
    print('READING', json.dumps(dict(passed=bool(passed), diff=r['diff'], p=r['p_pos'])))


if __name__ == '__main__':
    if sys.argv[1:] == ['run']: run()
    else: print(__doc__)
