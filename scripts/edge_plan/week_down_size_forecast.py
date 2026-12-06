#!/usr/bin/env python3
"""Register row 344 (docs/GAP_SIGN_AND_WEEK_DOWN_PREREG_20261206.md Part 2): does "last week was down" add to the move-size forecast?
T1 / T2 read the T5A forecast's own saved out-of-sample predictions (rows after 2025-05-16 dropped first); T3 is a plain day-size
forecast on NQ bars to 2025-05-16. Stages: selftest | probe | run."""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
for _p in ('fire_sim', 'quant', 'grind_up', 'msm'):
    sys.path.insert(0, os.path.join(ROOT, 'scripts', _p))

FAMILY, PREREG = 'week_down_size_forecast_20261206', 'docs/GAP_SIGN_AND_WEEK_DOWN_PREREG_20261206.md'
SCRIPT = 'scripts/edge_plan/week_down_size_forecast.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'week_down_size_forecast')
PREDS = os.path.join(ROOT, 'scratch', 'stat_model', 'v3', 't5a_preds_{}.parquet')
HI, C_FROM, RECENT, DM_LAG, FIRST_TEST_YEAR = '2025-05-16', '2016-10-03', '2023', 20, 2018


def day_week():
    """Day table to 2025-05-16 with the flag: 1 = the prior calendar week (4+ sessions) closed lower, 0 = higher (row 342's definition)."""
    import big_days_anatomy as B
    import fire_sequence_big_days as M
    bars, code = M.bars_10y()
    T = B.day_table(bars, sorted(bars), since='2016-09-01').reset_index()
    T['roll'] = T.day.map(code).ne(T.day.map(code).shift(1))
    T['gap_adj'] = np.where(T.roll, 0.0, T.gap.fillna(0.0))
    wk, P = M.week_table(T)
    pn = P.net.reindex(wk.to_numpy()).to_numpy()
    T['week'], T['pnet'], T['down'] = wk.to_numpy(), pn, np.where(pn < 0, 1.0, np.where(pn > 0, 0.0, np.nan))
    return T


def preds(root, T):
    Q = pd.read_parquet(PREDS.format(root), columns=['eid', 'trade_date', 'y', 'session', 'v2pop', 'pred_model', 'pred_base', 'fold'])
    Q['day'] = pd.to_datetime(Q.trade_date).dt.strftime('%Y-%m-%d')
    Q = Q[Q.day <= HI].copy()
    assert Q.day.max() <= HI, 'a row after the explore end was kept'
    Q['fold'] = Q.fold.map(lambda v: v.decode() if isinstance(v, bytes) else str(v))
    Q = Q.merge(T[['day', 'week', 'down']], on='day', how='left').sort_values(['trade_date', 'eid']).reset_index(drop=True)
    Q['fresh'] = (Q.session == 'RTH') & ~Q.v2pop.astype(bool)
    return Q[Q.down.notna()].reset_index(drop=True)


def t1(Q, col):
    """The forecast's miss after a down week minus after an up week; weeks as the unit."""
    import fire_sequence_big_days as M
    e = (Q.y - Q[col]).to_numpy()
    d = (Q.down == 1).to_numpy()
    r = M.boot_two(e, d, ~d, Q.week.to_numpy(), iid=True)
    r.update(actual=[round(float(Q.y[d].mean()), 4), round(float(Q.y[~d].mean()), 4)], predicted=[round(float(Q[col][d].mean()), 4), round(float(Q[col][~d].mean()), 4)],
             weeks=[int(Q.week[d].nunique()), int(Q.week[~d].nunique())])
    return r


def t2(Q, col):
    """Walk-forward: shift the prediction by the earlier folds' miss, with the flag (candidate) and without it (base), in the same pass."""
    import validate as V
    e, d, f = (Q.y - Q[col]).to_numpy(), Q.down.to_numpy(), Q.fold.to_numpy()
    base, cand, g_by = np.full(len(Q), np.nan), np.full(len(Q), np.nan), {}
    for k in sorted(set(f))[1:]:
        tr, te = f < k, f == k
        up, dn = e[tr & (d == 0)].mean(), e[tr & (d == 1)].mean()
        base[te], cand[te] = Q[col].to_numpy()[te] + e[tr].mean(), Q[col].to_numpy()[te] + np.where(d[te] == 1, dn, up)
        g_by[str(k)] = round(float(dn - up), 4)
    ok = np.isfinite(base)
    y = Q.y.to_numpy()
    l0, l1 = (y - base) ** 2, (y - cand) ** 2
    half = lambda m: round(float(1 - l1[m].mean() / l0[m].mean()), 5) if m.any() else None
    dm = V.dm_test(l0[ok], l1[ok], lag=DM_LAG)
    return dict(n=int(ok.sum()), mse_base=round(float(l0[ok].mean()), 5), mse_flag=round(float(l1[ok].mean()), 5), reduction=half(ok), p=float(dm['p_one']), t=round(float(dm['t']), 2),
                reduction_2021_2022=half(ok & (f < RECENT)), reduction_2023_2025=half(ok & (f >= RECENT)), shift_by_fold=g_by)


def t3(T):
    """Day level: log(cash range / ADR20) from yesterday's size and the 5-day mean, with and without the flag; refit each calendar year."""
    import validate as V
    D = T.copy()
    D['ly'] = np.log(D['size'])
    D['l1'], D['m5'] = D.ly.shift(1), D.ly.shift(1).rolling(5).mean()
    D = D[(D.day >= C_FROM) & D[['ly', 'l1', 'm5', 'down']].notna().all(axis=1) & np.isfinite(D.ly)].reset_index(drop=True)
    yr = D.day.str[:4].astype(int).to_numpy()
    X0 = np.column_stack([np.ones(len(D)), D.l1, D.m5])
    X1 = np.column_stack([X0, D.down])
    y = D.ly.to_numpy()
    p0, p1 = np.full(len(D), np.nan), np.full(len(D), np.nan)
    for k in range(FIRST_TEST_YEAR, yr.max() + 1):
        tr, te = yr < k, yr == k
        p0[te] = X0[te] @ np.linalg.lstsq(X0[tr], y[tr], rcond=None)[0]
        p1[te] = X1[te] @ np.linalg.lstsq(X1[tr], y[tr], rcond=None)[0]
    ok = np.isfinite(p0)
    l0, l1 = (y - p0) ** 2, (y - p1) ** 2
    half = lambda m: round(float(1 - l1[m].mean() / l0[m].mean()), 5)
    dm = V.dm_test(l0[ok], l1[ok])
    d = D.down.to_numpy() == 1
    beta = np.linalg.lstsq(X1, y, rcond=None)[0]
    return dict(n=int(ok.sum()), sessions=int(len(D)), reduction=half(ok), p=float(dm['p_one']), t=round(float(dm['t']), 2), reduction_2018_2022=half(ok & (yr < int(RECENT))),
                reduction_2023_2025=half(ok & (yr >= int(RECENT))), size_after_down_up=[round(float(D['size'][d].mean()), 3), round(float(D['size'][~d].mean()), 3)],
                abs_move_after_down_up=[round(float(D.move.abs()[d].mean()), 3), round(float(D.move.abs()[~d].mean()), 3)], flag_coefficient_full_sample=round(float(beta[3]), 4))


def selftest():
    rng = np.random.default_rng(4)
    n = 6000
    Q = pd.DataFrame(dict(eid=np.arange(n), fold=np.repeat(['2020', '2021', '2022', '2023', '2024', '2025'], n // 6), week=np.repeat(np.arange(n // 20), 20)))
    Q['down'] = np.repeat(rng.integers(0, 2, n // 20), 20).astype(float)
    Q['pred_model'] = rng.normal(0, 0.3, n)
    Q['y'] = Q.pred_model + rng.normal(0, 0.4, n)
    flat = t2(Q, 'pred_model')
    Q['y'] = Q.y + 0.2 * Q.down
    hit = t2(Q, 'pred_model')
    assert abs(flat['reduction']) < 0.01 and flat['p'] > 0.01 and hit['reduction'] > 0.03 and hit['p'] < 0.001, (flat, hit)
    assert t1(Q, 'pred_model')['diff'] > 0.15
    print('selftest ok')


def probe():
    """Counts only: events by fold, population and flag. No outcome is read."""
    T = day_week()
    Q = preds('NQ', T)
    print(json.dumps(dict(events=int(len(Q)), fresh=int(Q.fresh.sum()), first=Q.day.min(), last=Q.day.max(), weeks=int(Q.week.nunique()),
                          by_fold={k: [int((g.down == 1).sum()), int((g.down == 0).sum())] for k, g in Q[Q.fresh].groupby('fold')},
                          sessions_flag=[int((T.down == 1).sum()), int((T.down == 0).sum())])))


def run():
    import fire_sequence_big_days as M
    os.makedirs(OUT, exist_ok=True)
    rp = os.path.join(OUT, 'result.json')
    if os.path.exists(rp):
        sys.exit('result.json exists: this look was already taken')
    lk = M.look(FAMILY, 'T5A saved out-of-sample predictions NQ / ES 2019-12..2025-05-16; NQ stitched 1-minute bars 2016-09..2025-05-16 (explore)', 3,
                'Does the prior week closing lower add to the move-size forecast: the miss by flag (T1), walk-forward shift (T2), plain day-size forecast (T3)',
                script=SCRIPT, out=OUT, prereg=PREREG, user_words='Do both (does last week was down add to the move-size forecast)')
    T = day_week()
    res = dict(look=lk)
    for root in ('NQ', 'ES'):
        Q = preds(root, T)
        res[root] = {pop: {col: dict(T1=t1(q, col), T2=t2(q, col)) for col in ('pred_model', 'pred_base')} for pop, q in (('fresh_day', Q[Q.fresh].reset_index(drop=True)), ('all_hours', Q))}
    res['T3'] = t3(T)
    a = res['NQ']['fresh_day']['pred_model']
    res['adds'] = bool(a['T1'].get('p_one', 1) < 0.05 and a['T1'].get('diff', 0) > 0 and a['T2']['p'] < 0.05 and (a['T2']['reduction_2021_2022'] or -1) > 0 and (a['T2']['reduction_2023_2025'] or -1) > 0)
    res['useful'] = bool(res['adds'] and a['T2']['reduction'] >= 0.01)
    res['T3_pass'] = bool(res['T3']['p'] < 0.05 and res['T3']['reduction_2018_2022'] > 0 and res['T3']['reduction_2023_2025'] > 0)
    json.dump(res, open(rp, 'w'), indent=1, default=str)
    print(json.dumps(dict(look=lk, adds=res['adds'], useful=res['useful'], T3_pass=res['T3_pass'])), 'written', rp)


def audit():
    """After the read: the flag rebuilt by a second path (daily bars cut by New York clock time, week change in points) and the miss by that flag."""
    import fire_sequence_big_days as M
    T = day_week()
    G = M.second_method_daily()
    f2 = pd.Series(np.where(G.pnet < 0, 1.0, np.where(G.pnet > 0, 0.0, np.nan)), index=G.index)
    both = pd.DataFrame(dict(a=T.set_index('day').down, b=f2)).dropna()
    out = dict(flag_sessions=int(len(both)), flag_agrees=int((both.a == both.b).sum()))
    for root in ('NQ', 'ES'):
        Q = preds(root, T)
        Q = Q[Q.fresh].copy()
        Q['d2'] = Q.day.map(f2)
        Q = Q[Q.d2.notna()]
        e = Q.y - Q.pred_model
        wk = Q.assign(e=e).groupby(['week', 'd2']).agg(e=('e', 'mean'), y=('y', 'mean'), p=('pred_model', 'mean')).reset_index()
        out[root] = dict(events=int(len(Q)), miss_down_up=[round(float(e[Q.d2 == 1].mean()), 4), round(float(e[Q.d2 == 0].mean()), 4)],
                         weekly_mean_miss_down_up=[round(float(wk.e[wk.d2 == 1].mean()), 4), round(float(wk.e[wk.d2 == 0].mean()), 4)],
                         actual_down_up=[round(float(Q.y[Q.d2 == 1].mean()), 4), round(float(Q.y[Q.d2 == 0].mean()), 4)], predicted_down_up=[round(float(Q.pred_model[Q.d2 == 1].mean()), 4), round(float(Q.pred_model[Q.d2 == 0].mean()), 4)],
                         miss_diff_by_fold={k: round(float(e[(Q.fold == k) & (Q.d2 == 1)].mean() - e[(Q.fold == k) & (Q.d2 == 0)].mean()), 4) for k in sorted(Q.fold.unique())})
    json.dump(out, open(os.path.join(OUT, 'audit.json'), 'w'), indent=1, default=str)
    for k, x in out.items():
        print(k, json.dumps(x, default=str))


if __name__ == '__main__':
    {'selftest': selftest, 'probe': probe, 'run': run, 'audit': audit}[sys.argv[1] if len(sys.argv) > 1 else 'selftest']()
