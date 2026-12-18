#!/usr/bin/env python3
"""Register row 662 (explore, ONE counted test; prereg docs/LEVEL_FADES_DOWN_WEEK_EXPLORE_20261217.md, look 1747): do RTH level fades earn less after a down week?
Input: scratch/edge_plan/level_fades_down_week/fades_explore.csv (BACKFILL, cluster primary, RTH, 2023-11-16..2025-05-16 only). Week flag: down_week_one_way_vault.days('NQ','calib').
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/level_fades_down_week.py run"""
import json, os, re, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'level_fades_down_week'); HALF = '2024-08-01'; REPS = 3000; END = '2025-05-16'


def diff(Z): return float(Z[Z.down == 1].pnl.mean() - Z[Z.down == 0].pnl.mean())


def test(Z, seed=662):
    obs = diff(Z); wk = Z.week.unique(); G = {k: v for k, v in Z.groupby('week')}; rng = np.random.default_rng(seed)
    bs = np.array([diff(pd.concat([G[k] for k in rng.choice(wk, len(wk))])) for _ in range(REPS)]); h = Z.trade_date < pd.Timestamp(HALF)
    return dict(n=int(len(Z)), n_down=int((Z.down == 1).sum()), after_down=float(Z[Z.down == 1].pnl.mean()), after_up=float(Z[Z.down == 0].pnl.mean()), diff=obs,
                ci90=[float(np.nanquantile(bs, .05)), float(np.nanquantile(bs, .95))], p_neg=float(np.nanmean(bs >= 0)), halves=[diff(Z[h]), diff(Z[~h])], weeks=int(len(wk)))


def run():
    import down_week_one_way_vault as DW
    F = pd.read_csv(os.path.join(OUT, 'fades_explore.csv')); F['trade_date'] = pd.to_datetime(F.trade_date); assert F.trade_date.max() <= pd.Timestamp(END)
    T = DW.days('NQ', 'calib'); T['trade_date'] = pd.to_datetime(T.trade_date); T = T.sort_values('trade_date')
    T['adr'] = (T.hi - T.lo).rolling(20, min_periods=20).mean().shift(1); T['wsize'] = T.prev_net / T.adr
    Z = F.merge(T[['trade_date', 'down', 'week', 'wsize']], on='trade_date', how='inner').dropna(subset=['down'])
    Z['side'] = np.where(Z.setup_type.str.contains('_LONG'), 'long', np.where(Z.setup_type.str.contains('_SHORT'), 'short', '?'))
    Z['fam'] = Z.setup_type.str.replace(r'_(LONG|SHORT)(_.*)?$', '', regex=True)
    print(f"fade rows {len(F)} -> matched {len(Z)} ({Z.trade_date.min().date()}..{Z.trade_date.max().date()}); families {Z.fam.nunique()}; sides {Z.side.value_counts().to_dict()}")
    r = test(Z); passed = r['diff'] < 0 and r['p_neg'] <= 0.05 and max(r['halves']) < 0
    print(f"COUNTED fades after DOWN weeks ${r['after_down']:+.2f} ({r['n_down']}) vs after UP ${r['after_up']:+.2f}; diff ${r['diff']:+.2f} (90% {r['ci90'][0]:+.2f}..{r['ci90'][1]:+.2f}) p {r['p_neg']:.3f}; halves {r['halves'][0]:+.2f} / {r['halves'][1]:+.2f}; {r['weeks']} weeks -> {'PASS' if passed else 'NOT SHOWN'}")
    desc = {}
    for s in ('long', 'short'):
        z = Z[Z.side == s]; desc[s] = dict(n=int(len(z)), down=round(float(z[z.down == 1].pnl.mean()), 2), up=round(float(z[z.down == 0].pnl.mean()), 2), diff=round(diff(z), 2))
    print('  by side', json.dumps(desc))
    top = Z.fam.value_counts().head(10).index; desc['families'] = {f: dict(n=int((Z.fam == f).sum()), diff=round(diff(Z[Z.fam == f]), 2)) for f in top}
    print('  top families diff', json.dumps(desc['families'])); print('  families with negative diff', sum(v['diff'] < 0 for v in desc['families'].values()), 'of', len(top))
    U = Z[Z.down == 0].copy(); cut = U.drop_duplicates('week').wsize.quantile(2 / 3); U['big'] = U.wsize >= cut
    desc['up_weeks'] = dict(big=round(float(U[U.big].pnl.mean()), 2), n_big=int(U.big.sum()), other=round(float(U[~U.big].pnl.mean()), 2), n_other=int((~U.big).sum()))
    print('  after BIG up weeks vs other up weeks', json.dumps(desc['up_weeks']))
    json.dump(dict(main=r, desc=desc, passed=bool(passed)), open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=float)
    print('READING', json.dumps(dict(passed=bool(passed), diff=r['diff'], p=r['p_neg'])))


if __name__ == '__main__':
    if sys.argv[1:] == ['run']: run()
    else: print(__doc__)
