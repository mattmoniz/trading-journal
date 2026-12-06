#!/usr/bin/env python3
"""Register row 345 (docs/BREAK_AFTER_DOWN_WEEK_PREREG_20261206.md): does the break trade (row 325) earn more after a down week?
Reads the signal bench's own trade table (to 2025-05-16) and the week flag of rows 342 / 344. Stages: selftest | probe | run."""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
for _p in ('fire_sim', 'quant', 'grind_up', 'msm'):
    sys.path.insert(0, os.path.join(ROOT, 'scripts', _p))

FAMILY, PREREG = 'break_after_down_week_20261206', 'docs/BREAK_AFTER_DOWN_WEEK_PREREG_20261206.md'
SCRIPT = 'scripts/edge_plan/break_after_down_week.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'break_after_down_week')
HI, RECENT, SLIDE_WEEKS, P_PASS, P_LEAN = '2025-05-16', '2023-01-01', 4, 0.01, 0.05


def flags():
    """Per session: the week, the flag (1 = prior week down), the same flag 4 weeks earlier (placebo), the prior week's change, the day's one-way score."""
    import week_down_size_forecast as W
    T = W.day_week()
    wk = T.groupby('week').down.first()
    T['down_slid'] = T.week.map(wk.shift(SLIDE_WEEKS))
    return T[['day', 'week', 'down', 'down_slid', 'pnet', 'one_way']]


def trades(T):
    import signal_bench as SB
    P = pd.read_parquet(SB.TABLE, columns=['root', 'trade_date', 'ns', 'm', 'side', 'cell', 'y', 'rule'])
    P['day'] = pd.to_datetime(P.trade_date).dt.strftime('%Y-%m-%d')
    assert P.day.max() <= HI, 'a trade after the explore end is in the table'
    d = pd.to_datetime(P.trade_date)
    P['monday'] = d - pd.to_timedelta(d.dt.weekday, unit='D')
    return P.merge(T, on='day', how='left'), SB


def cmp(Q, col='down', ycol='yres'):
    """Down-week trades minus up-week trades, whole weeks resampled (the bench's difference test with the week's Monday as the block)."""
    import stacked_score as SS
    Q = Q[Q[col].notna()]
    a = (Q[col] == 1).to_numpy()
    if a.sum() < 30 or (~a).sum() < 30:
        return dict(n=[int(a.sum()), int((~a).sum())])
    r = SS.diff_one(Q[ycol].to_numpy(float), a, ~a, pd.DatetimeIndex(Q.monday))
    return dict(diff_usd=round(float(r['diff_usd']), 2), ci90=[round(float(v), 2) for v in r['ci90']], p_one=float(r['p_one']), n=[int(a.sum()), int((~a).sum())],
                raw_usd=[round(SS.usd(Q.y[a].to_numpy(float)), 2), round(SS.usd(Q.y[~a].to_numpy(float)), 2)], weeks=[int(Q.monday[a].nunique()), int(Q.monday[~a].nunique())])


def selftest():
    rng = np.random.default_rng(3)
    wk = np.repeat(np.arange(400), 12)
    Q = pd.DataFrame(dict(monday=pd.Timestamp('2017-01-02') + pd.to_timedelta(wk * 7, unit='D'), down=np.repeat(rng.integers(0, 2, 400), 12).astype(float)))
    Q['y'] = rng.normal(0, 0.25, len(Q))
    Q['yres'] = Q.y
    flat = cmp(Q)
    Q['yres'] = Q.y = Q.y + 0.05 * Q.down
    hit = cmp(Q)
    assert flat['p_one'] > 0.01 and hit['p_one'] < 0.001 and 60 < hit['diff_usd'] < 125, (flat, hit)
    print('selftest ok')


def probe():
    """Counts only: trades and weeks by flag. No result is read."""
    T = flags()
    P, _ = trades(T)
    Q = P[P.down.notna()]
    print(json.dumps(dict(trades=int(len(P)), with_flag=int(len(Q)), first=Q.day.min(), last=Q.day.max(), weeks=[int(Q.monday[Q.down == 1].nunique()), int(Q.monday[Q.down == 0].nunique())],
                          by_root={r: [int((g.down == 1).sum()), int((g.down == 0).sum())] for r, g in Q.groupby('root')}, placebo=[int((P.down_slid == 1).sum()), int((P.down_slid == 0).sum())])))


def run():
    import fire_sequence_big_days as M
    os.makedirs(OUT, exist_ok=True)
    rp = os.path.join(OUT, 'result.json')
    if os.path.exists(rp):
        sys.exit('result.json exists: this look was already taken')
    lk = M.look(FAMILY, 'row 325 break trades NQ + ES + RTY 2016-10-07..2025-05-16 (the signal bench table); NQ week flag from stitched bars to 2025-05-16', 1,
                'Break trade after a down week vs after an up week (input 80 on this trade history; pass needs p < 0.01)', script=SCRIPT, out=OUT, prereg=PREREG,
                user_words='So what you think is best (the break trade after a down week)')
    T = flags()
    P, SB = trades(T)
    C, y = SB.controls(P), P.y.to_numpy(float)
    P['yres'] = y - C @ np.linalg.lstsq(C, y, rcond=None)[0]
    old, new = P[P.day < RECENT], P[P.day >= RECENT]
    res = dict(look=lk, primary=cmp(P), by_period={'to 2022': cmp(old), '2023-2025': cmp(new)}, placebo=cmp(P, 'down_slid'), raw_no_controls=cmp(P, ycol='y'),
               nq=cmp(P[P.root == 'NQ']), nq_by_period={'to 2022': cmp(old[old.root == 'NQ']), '2023-2025': cmp(new[new.root == 'NQ'])}, es=cmp(P[P.root == 'ES']), rty=cmp(P[P.root == 'RTY']),
               rule_true=cmp(P[P.rule]), longs=cmp(P[P.side > 0]), shorts=cmp(P[P.side < 0]), overnight_range=cmp(P[P.cell == 'ON_BO']), first_hour=cmp(P[P.cell == 'IB_BO']))
    import stacked_score as SS
    Q = P[P.down.notna()]
    res['by_year'] = {str(k): [round(SS.usd(g.y[g.down == 1].to_numpy(float)), 1), round(SS.usd(g.y[g.down == 0].to_numpy(float)), 1)] for k, g in Q.groupby(Q.day.str[:4])}
    wkn = T.dropna(subset=['pnet']).groupby('week').pnet.first()
    q = pd.qcut(wkn, 3, labels=['down most', 'middle', 'up most'])
    Q3 = P.assign(third=P.week.map(q))
    res['prior_week_thirds'] = {str(k): [int(len(g)), round(SS.usd(g.y.to_numpy(float)), 1)] for k, g in Q3.groupby('third', observed=True)}
    f2 = M.second_method_daily()
    P['down2'] = P.day.map(pd.Series(np.where(f2.pnet < 0, 1.0, np.where(f2.pnet > 0, 0.0, np.nan)), index=f2.index))
    res['second_path_flag'] = cmp(P, 'down2')
    dn = Q[Q.root == 'NQ'].drop_duplicates('day')
    res['one_way_of_trade_days'] = [round(float(dn.one_way[dn.down == 1].mean()), 3), round(float(dn.one_way[dn.down == 0].mean()), 3)]
    res['all_trades_usd'] = round(SS.usd(Q.y.to_numpy(float)), 2)
    pr, bp, pl = res['primary'], res['by_period'], res['placebo']
    both = all(v.get('diff_usd', -1) > 0 for v in bp.values())
    res['pass'] = bool(pr['p_one'] < P_PASS and pr['diff_usd'] > 0 and both and pl.get('diff_usd', 0) < 0.5 * pr['diff_usd'])
    res['lean'] = bool(not res['pass'] and pr['p_one'] < P_LEAN and pr['diff_usd'] > 0 and both)
    json.dump(res, open(rp, 'w'), indent=1, default=str)
    print(json.dumps(dict(look=lk, passed=res['pass'], lean=res['lean'])), 'written', rp)


if __name__ == '__main__':
    {'selftest': selftest, 'probe': probe, 'run': run}[sys.argv[1] if len(sys.argv) > 1 else 'selftest']()
