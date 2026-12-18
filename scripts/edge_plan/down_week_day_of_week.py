#!/usr/bin/env python3
"""Register row 660 (explore, ONE counted test; prereg docs/DOWN_WEEK_DAY_OF_WEEK_EXPLORE_20261217.md): is the down-week one-way gap bigger Mon-Tue than Thu-Fri?
Row 647's day table (stage 'calib'). Reading = (down - up one_way on Mon-Tue) - (down - up on Thu-Fri), whole ISO weeks resampled.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/down_week_day_of_week.py run"""
import json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'down_week_day_of_week'); HALF = '2021-01-01'; REPS = 3000


def g(z): return z[z.down == 1].one_way.mean() - z[z.down == 0].one_way.mean()


def stat(Z): return float(g(Z[Z.dow <= 1]) - g(Z[Z.dow >= 3]))


def test(Z, seed=660):
    obs = stat(Z); Z = Z.assign(wk=Z.root + Z.week.astype(str)); wk = Z.wk.unique(); G = {k: v for k, v in Z.groupby('wk')}; rng = np.random.default_rng(seed)
    bs = np.array([stat(pd.concat([G[k] for k in rng.choice(wk, len(wk))])) for _ in range(REPS)]); h = Z.trade_date < pd.Timestamp(HALF)
    return dict(n=int(len(Z)), diff=obs, early=float(g(Z[Z.dow <= 1])), late=float(g(Z[Z.dow >= 3])), ci90=[float(np.nanquantile(bs, .05)), float(np.nanquantile(bs, .95))],
                p_pos=float(np.nanmean(bs <= 0)), halves=[stat(Z[h]), stat(Z[~h])])


def run():
    import down_week_one_way_vault as DW
    os.makedirs(OUT, exist_ok=True)
    A = pd.concat([DW.days(r, 'calib') for r in ('NQ', 'ES')], ignore_index=True); A['trade_date'] = pd.to_datetime(A.trade_date); A['dow'] = A.trade_date.dt.dayofweek
    A = A[A.dow <= 4]
    print(f"days {len(A)} ({A.trade_date.min().date()}..{A.trade_date.max().date()}); after down weeks {int((A.down == 1).sum())}")
    r = test(A); passed = r['diff'] > 0 and r['p_pos'] <= 0.05 and min(r['halves']) > 0
    print(f"COUNTED down-week gap Mon-Tue {r['early']:+.4f} vs Thu-Fri {r['late']:+.4f}; difference {r['diff']:+.4f} (90% {r['ci90'][0]:+.4f}..{r['ci90'][1]:+.4f}) p {r['p_pos']:.3f}; halves {r['halves'][0]:+.4f} / {r['halves'][1]:+.4f} -> {'PASS' if passed else 'NOT SHOWN'}")
    names = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri']; desc = {}
    for root in ('NQ', 'ES', 'both'):
        Z = A if root == 'both' else A[A.root == root]
        desc[root] = {names[d]: dict(gap=round(float(g(z)), 4), after_down=round(float(z[z.down == 1].one_way.mean()), 3), after_up=round(float(z[z.down == 0].one_way.mean()), 3), n=int(len(z))) for d, z in Z.groupby('dow')}
        print(f"  {root}: " + '  '.join(f"{k} {v['gap']:+.3f} ({v['after_down']:.3f}/{v['after_up']:.3f})" for k, v in desc[root].items()))
    json.dump(dict(main=r, by_day=desc, passed=bool(passed)), open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=float)
    print('READING', json.dumps(dict(passed=bool(passed), diff=r['diff'], p=r['p_pos'])))


if __name__ == '__main__':
    if sys.argv[1:] == ['run']: run()
    else: print(__doc__)
