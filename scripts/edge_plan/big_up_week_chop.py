#!/usr/bin/env python3
"""Register row 659 (explore, ONE counted test; prereg docs/BIG_UP_WEEK_CHOP_EXPLORE_20261217.md, look 1743): are cash days less one-way after a BIG up week?
Row 647's day table (stage 'calib'), prior-week size = prev_net / ADR20 (20 prior sessions' cash ranges), BIG = top third of up weeks per root.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/big_up_week_chop.py run"""
import json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'big_up_week_chop'); HALF = '2021-01-01'; REPS = 3000


def gap(Z): return float(Z[Z.big == 1].one_way.mean() - Z[Z.big == 0].one_way.mean())


def test(Z, seed=659):
    obs = gap(Z); wk = Z.week.unique(); G = {k: v for k, v in Z.groupby('week')}; rng = np.random.default_rng(seed)
    bs = np.array([gap(pd.concat([G[k] for k in rng.choice(wk, len(wk))])) for _ in range(REPS)]); h = Z.trade_date < pd.Timestamp(HALF)
    return dict(n=int(len(Z)), n_big=int((Z.big == 1).sum()), big=float(Z[Z.big == 1].one_way.mean()), other=float(Z[Z.big == 0].one_way.mean()), gap=obs,
                ci90=[float(np.nanquantile(bs, .05)), float(np.nanquantile(bs, .95))], p_neg=float(np.nanmean(bs >= 0)), halves=[gap(Z[h]), gap(Z[~h])])


def table(root):
    import down_week_one_way_vault as DW
    T = DW.days(root, 'calib').sort_values('trade_date').reset_index(drop=True)
    T['adr'] = (T.hi - T.lo).rolling(20, min_periods=20).mean().shift(1); T['wsize'] = T.prev_net / T.adr
    T = T.dropna(subset=['wsize']); up = T[T.wsize > 0]; cut = up.drop_duplicates('week')['wsize'].quantile(2 / 3)
    T['big'] = np.where(T['wsize'] > 0, (T['wsize'] >= cut).astype(float), np.nan); T['root'] = root
    return T, float(cut)


def run():
    os.makedirs(OUT, exist_ok=True)
    parts, cuts = [], {}
    for root in ('NQ', 'ES'):
        T, c = table(root); parts.append(T); cuts[root] = c
    A = pd.concat(parts, ignore_index=True); U = A[A.big.notna()]
    print(f"days {len(A)} ({A.trade_date.min().date()}..{A.trade_date.max().date()}); after up weeks {len(U)}; big-up cut (prior week / ADR20) {json.dumps({k: round(v, 3) for k, v in cuts.items()})}")
    r = test(U); passed = r['gap'] < 0 and r['p_neg'] <= 0.05 and max(r['halves']) < 0
    print(f"COUNTED after BIG up weeks one_way {r['big']:.4f} ({r['n_big']}) vs other up weeks {r['other']:.4f}; gap {r['gap']:+.4f} (90% {r['ci90'][0]:+.4f}..{r['ci90'][1]:+.4f}) p {r['p_neg']:.3f}; halves {r['halves'][0]:+.4f} / {r['halves'][1]:+.4f} -> {'PASS' if passed else 'NOT SHOWN'}")
    A['fifth'] = A.groupby('root')['wsize'].transform(lambda s: pd.qcut(s, 5, labels=False))
    print('one_way by prior-week size fifth (0 = biggest drop, 4 = biggest rise):'); print(A.groupby(['root', 'fifth']).agg(n=('one_way', 'size'), one_way=('one_way', 'mean'), size=('wsize', 'mean')).round(3).to_string())
    per = {root: test(U[U.root == root]) for root in ('NQ', 'ES')}
    for root, rr in per.items(): print(f"  {root}: big {rr['big']:.4f} vs other {rr['other']:.4f}, gap {rr['gap']:+.4f} p {rr['p_neg']:.3f} halves {rr['halves'][0]:+.4f}/{rr['halves'][1]:+.4f}")
    json.dump(dict(main=r, per_root=per, cuts=cuts, passed=bool(passed)), open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=float)
    print('READING', json.dumps(dict(passed=bool(passed), gap=r['gap'], p=r['p_neg'])))


if __name__ == '__main__':
    if sys.argv[1:] == ['run']: run()
    else: print(__doc__)
