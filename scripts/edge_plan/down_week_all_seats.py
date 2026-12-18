#!/usr/bin/env python3
"""Register row 652 (explore, ONE counted test; prereg docs/DOWN_WEEK_ALL_SEATS_EXPLORE_20261217.md, look 1736): do the prop book's WITH-THE-MOVE seats
(noise band legs, strong open, OOB ORB, vol control close) earn more after a DOWN week, as break and run does (rows 345 / 644; mechanism row 647)?
Each seat standalone (row 579's build, dollars at today's ADR); week flag = break_down_week_vault.week_flag (NQ calib bars). Statistic = after-down minus
after-up $ a trade with each seat x side mean taken out (row 644's diff method), whole ISO weeks resampled. PASS = one-sided p <= 0.05 and both halves > 0.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/down_week_all_seats.py selftest|run"""
import json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
OUT = os.path.join(REPO, 'scratch', 'edge_plan', 'down_week_all_seats')
WITH = ('nb', 'so', 'oob', 'vcc'); HALF = '2021-01-01'; REPS = 4000


def gap_of(Z):
    if not len(Z) or Z.down.nunique() < 2: return float('nan')
    return float(Z[Z.down == 1].ures.mean() - Z[Z.down == 0].ures.mean())


def resid(Z):
    return Z.assign(ures=Z.u - Z.groupby(['seat', 'side']).u.transform('mean') + Z.u.mean())


def test(Z, seed=652):
    Z = resid(Z); obs = gap_of(Z); wk = Z.week.unique(); G = {k: v for k, v in Z.groupby('week')}; rng = np.random.default_rng(seed); bs = []
    for _ in range(REPS):
        bs.append(gap_of(pd.concat([G[k] for k in rng.choice(wk, len(wk))])))
    bs = np.array(bs); h = Z.day < pd.Timestamp(HALF)
    return dict(n=int(len(Z)), n_down=int((Z.down == 1).sum()), n_up=int((Z.down == 0).sum()), after_down=float(Z[Z.down == 1].u.mean()), after_up=float(Z[Z.down == 0].u.mean()),
                diff=obs, ci90=[float(np.nanquantile(bs, .05)), float(np.nanquantile(bs, .95))], p_one=float(np.nanmean(bs <= 0)),
                halves=[gap_of(resid(Z[h])), gap_of(resid(Z[~h]))], by_year={str(y): [float(g[g.down == 1].u.mean()), float(g[g.down == 0].u.mean())] for y, g in Z.groupby(Z.day.dt.year)})


def trades():
    import one_position_rule_book as OP, opening_half_hour_vault as V  # noqa: E401
    from break_down_week_vault import week_flag
    days, sess, gap, now = OP.build()
    D = week_flag(V.frame('NQ', 'calib')); D.index = pd.to_datetime(D.index)
    rows = []
    for i, d in enumerate(days):
        S = sess[i]
        for s, e, x, u in S['nb']: rows.append(('nb', d, int(s), float(u)))
        for k in ('so', 'oob', 'vcc'):
            if S[k]: rows.append((k, d, int(S[k][0]), float(S[k][3])))
        if d in gap: rows.append(('gap', d, int(gap[d][0]), float(gap[d][3])))
    T = pd.DataFrame(rows, columns=['seat', 'day', 'side', 'u'])
    T['down'] = T.day.map(D.down); T['week'] = T.day.map(D.week)
    return T, int(T.down.isna().sum())


def selftest():
    rng = np.random.default_rng(0); wk = [f'2020-{w:02d}' for w in range(1, 41)]; rows = []
    for j, w in enumerate(wk):
        dn = j % 2
        for k in range(5): rows.append(('nb', pd.Timestamp('2020-01-06') + pd.Timedelta(days=7 * j + k), 1 if k % 2 else -1, 10.0 * dn + rng.normal(0, 1), dn, w))
    Z = pd.DataFrame(rows, columns=['seat', 'day', 'side', 'u', 'down', 'week'])
    r = test(Z); ok1 = abs(r['diff'] - 10) < 1 and r['p_one'] < 0.01
    Z2 = Z.assign(u=rng.normal(0, 1, len(Z))); r2 = test(Z2); ok2 = r2['p_one'] > 0.05
    Z3 = Z.assign(u=np.where(Z.side == 1, 50.0, -50.0) + rng.normal(0, 1, len(Z)), down=(Z.side == 1).astype(float)); r3 = test(Z3); ok3 = abs(r3['diff']) < 2   # side taken out
    print('selftest', 'planted +10 found' if ok1 else 'FAIL1', '| null not found' if ok2 else '| FAIL2', '| side confound removed' if ok3 else '| FAIL3')
    return ok1 and ok2 and ok3


def run():
    os.makedirs(OUT, exist_ok=True)
    T, nmiss = trades(); T = T.dropna(subset=['down'])
    print(f'trades {len(T)} (no week reading: {nmiss}); down-week share {T.down.mean():.3f}; days {T.day.min().date()}..{T.day.max().date()}')
    W = T[T.seat.isin(WITH)]; main = test(W)
    passed = main['p_one'] <= 0.05 and all(np.isfinite(main['halves'])) and min(main['halves']) > 0
    print(f"COUNTED with-the-move pooled: n {main['n']} (down {main['n_down']} / up {main['n_up']}): after down ${main['after_down']:+.2f} vs after up ${main['after_up']:+.2f} a trade; "
          f"diff (side out) ${main['diff']:+.2f} 90% [{main['ci90'][0]:+.2f}, {main['ci90'][1]:+.2f}] p {main['p_one']:.3f}; halves {main['halves'][0]:+.2f} / {main['halves'][1]:+.2f} -> {'PASS' if passed else 'NOT SHOWN'}")
    per = {}
    for k in WITH + ('gap',):
        r = test(T[T.seat == k]); per[k] = r
        print(f"  {k:4s} n {r['n']:5d}: after down ${r['after_down']:+7.2f} vs up ${r['after_up']:+7.2f}; diff ${r['diff']:+7.2f} [{r['ci90'][0]:+.1f}, {r['ci90'][1]:+.1f}] p {r['p_one']:.3f}; halves {r['halves'][0]:+.1f} / {r['halves'][1]:+.1f}")
    print('  by year (with-move pooled, after down / after up $ a trade):', {y: [round(a, 1), round(b, 1)] for y, (a, b) in main['by_year'].items()})
    json.dump(dict(main=main, per_seat=per, passed=bool(passed), n_missing_week=nmiss), open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=float)
    print('READING', json.dumps(dict(passed=bool(passed), diff=main['diff'], p=main['p_one'], halves=main['halves'])))


if __name__ == '__main__':
    if sys.argv[1:] == ['selftest']: sys.exit(0 if selftest() else 1)
    elif sys.argv[1:] == ['run']: run()
    else: print(__doc__)
