#!/usr/bin/env python3
"""Register row 658 (explore, ONE counted test; prereg docs/CALM_DOWN_WEEK_BREAK_EXPLORE_20261217.md, look 1742): break and run after CALM down weeks
(implied vol fell over the prior week) vs PANICKY ones (vol rose). Row 644's explore book and diff() exactly; calm flag from row 657's vol_up_by_week.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/calm_down_week_break.py run"""
import json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
import break_down_week_vault as BDV  # noqa: E402  (sets the quant / fire_sim / msm paths)
from vol_week_one_way import vol_up_by_week, IVSYM  # noqa: E402
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'calm_down_week_break'); IV = os.path.join(ROOT, 'scratch', 'edge_plan', 'vol_week_one_way', 'iv_daily.csv')


def book(root, vu):
    B = BDV.V.frame(root, 'calib'); D = BDV.week_flag(B); Z = BDV.attach(BDV.OYC.book(B)[1], D).assign(root=root); del B
    Z['vol_up'] = [vu.get((IVSYM[root], w), np.nan) for w in Z.week]
    return Z.dropna(subset=['vol_up'])


def run():
    os.makedirs(OUT, exist_ok=True)
    vu = vol_up_by_week(pd.read_csv(IV)); Z = pd.concat([book('NQ', vu), book('ES', vu)], ignore_index=True)
    u = 2 * BDV.ADR_NOW * BDV.GBR.net(Z); Z = Z.assign(u=u)
    print(f"trades {len(Z)} ({Z.day.min().date()}..{Z.day.max().date()}); after down {int((Z.down == 1).sum())} (calm {int(((Z.down == 1) & (Z.vol_up == 0)).sum())})")
    cells = Z.groupby(['down', 'vol_up']).u.agg(['size', 'mean']).round(2); print(cells.to_string())
    Zd = Z[Z.down == 1].assign(down=lambda z: 1.0 - z.vol_up)          # diff() compares 'down' == 1 vs 0: here 1 = CALM down week, 0 = panicky
    R = BDV.diff(Zd, BDV.HALF['calib']); passed = R['p_one'] <= 0.05 and min(R['halves']) > 0
    print(f"COUNTED calm minus panicky (down weeks only): calm ${R['after_down']:+.2f} ({R['n_down']}) vs panicky ${R['after_up']:+.2f} ({R['n_up']}) a trade; "
          f"side out {R['diff']:+.2f} (90% {R['ci90'][0]:+.2f}..{R['ci90'][1]:+.2f}) p {R['p_one']:.3f}; halves {R['halves'][0]:+.2f} / {R['halves'][1]:+.2f} -> {'PASS' if passed else 'NOT SHOWN'}")
    per = {}
    for root in ('NQ', 'ES'):
        r = BDV.diff(Zd[Zd.root == root], BDV.HALF['calib']); per[root] = r
        print(f"  {root}: calm ${r['after_down']:+.2f} ({r['n_down']}) vs panicky ${r['after_up']:+.2f} ({r['n_up']}); side out {r['diff']:+.2f} p {r['p_one']:.3f} halves {r['halves'][0]:+.1f}/{r['halves'][1]:+.1f}")
    print('  by year (calm / panicky $ a trade):', {y: [round(a, 1) if np.isfinite(a) else None, round(b, 1) if np.isfinite(b) else None] for y, (a, b) in R['by_year'].items()})
    json.dump(dict(main=R, per_root=per, passed=bool(passed), cells=cells.reset_index().to_dict('records')), open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=float)
    print('READING', json.dumps(dict(passed=bool(passed), diff=R['diff'], p=R['p_one'], halves=R['halves'])))


if __name__ == '__main__':
    if sys.argv[1:] == ['run']: run()
    else: print(__doc__)
