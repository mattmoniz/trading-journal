#!/usr/bin/env python3
"""Register row 657 (explore, ONE counted test; prereg docs/VOL_WEEK_ONE_WAY_EXPLORE_20261217.md, look 1741): does last week's RISE in implied volatility
(VXN for NQ, VIX for ES) mark one-way cash days beyond the plain price-down week (row 647)? Row 647's own day table (stage 'calib', 2016-09..2025-05).
Stratified gap (vol-up minus vol-down one_way inside price-down weeks and inside price-up weeks, day-weighted), whole ISO weeks resampled.
Input: scratch/edge_plan/vol_week_one_way/iv_daily.csv (DB iv_daily_history export, written before the run).
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/vol_week_one_way.py selftest|run"""
import json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'vol_week_one_way'); HALF = '2021-01-01'; REPS = 3000; IVSYM = {'NQ': 'VXN', 'ES': 'VIX'}


def vol_up_by_week(iv):
    """{(symbol, ISO week of the trade): 1.0 if the PRIOR ISO week's last close > the last close of the week before it, else 0.0}."""
    out = {}
    for sym, g in iv.groupby('symbol'):
        g = g.sort_values('d'); g['week'] = pd.to_datetime(g.d).dt.strftime('%G-%V'); last = g.groupby('week', sort=True).c.last()
        wk = list(last.index); ch = last.diff()
        for j in range(1, len(wk) - 1):
            if np.isfinite(ch.iloc[j]) and ch.iloc[j] != 0: out[(sym, wk[j + 1])] = 1.0 if ch.iloc[j] > 0 else 0.0
    return out


def strat_gap(Z):
    tot, w = 0.0, 0
    for dv in (0.0, 1.0):
        z = Z[Z.down == dv]
        if z.vol_up.nunique() < 2: continue
        g = z[z.vol_up == 1].one_way.mean() - z[z.vol_up == 0].one_way.mean(); tot += g * len(z); w += len(z)
    return tot / w if w else float('nan')


def test(Z, seed=657):
    obs = strat_gap(Z); wk = Z.week.unique(); G = {k: v for k, v in Z.groupby('week')}; rng = np.random.default_rng(seed)
    bs = np.array([strat_gap(pd.concat([G[k] for k in rng.choice(wk, len(wk))])) for _ in range(REPS)]); h = Z.trade_date < pd.Timestamp(HALF)
    return dict(n=int(len(Z)), gap=float(obs), ci90=[float(np.nanquantile(bs, .05)), float(np.nanquantile(bs, .95))], p_one=float(np.nanmean(bs <= 0)), halves=[strat_gap(Z[h]), strat_gap(Z[~h])])


def table(Z):
    T = Z.groupby(['down', 'vol_up']).one_way.agg(['size', 'mean']).round(4)
    raw = lambda col: float(Z[Z[col] == 1].one_way.mean() - Z[Z[col] == 0].one_way.mean())  # noqa: E731
    return T, dict(gap_price_down=raw('down'), gap_vol_up=raw('vol_up'), agree=float((Z.down == Z.vol_up).mean()))


def selftest():
    rng = np.random.default_rng(1); rows = []
    for j in range(200):
        dn = float(j % 2); vu = float(rng.random() < (0.8 if dn else 0.2))
        for k in range(5): rows.append((pd.Timestamp('2017-01-02') + pd.Timedelta(days=7 * j + k), f'w{j}', dn, vu, 0.45 + 0.05 * vu + rng.normal(0, 0.05)))
    Z = pd.DataFrame(rows, columns=['trade_date', 'week', 'down', 'vol_up', 'one_way']); r = test(Z)
    ok1 = abs(r['gap'] - 0.05) < 0.01 and r['p_one'] < 0.01
    Z2 = Z.assign(one_way=0.45 + 0.05 * Z.down + rng.normal(0, 0.05, len(Z))); r2 = test(Z2); ok2 = abs(r2['gap']) < 0.02 and r2['p_one'] > 0.05   # price drives it, vol only correlated: stratified gap ~0
    print('selftest', 'planted vol effect found' if ok1 else 'FAIL1', '| price-only effect not credited to vol' if ok2 else f'| FAIL2 {r2}')
    return ok1 and ok2


def run():
    import down_week_one_way_vault as DW
    iv = pd.read_csv(os.path.join(OUT, 'iv_daily.csv')); vu = vol_up_by_week(iv); parts = []
    for root in ('NQ', 'ES'):
        T = DW.days(root, 'calib'); T['vol_up'] = [vu.get((IVSYM[root], w), np.nan) for w in T.week]; parts.append(T)
    Z = pd.concat(parts, ignore_index=True); nm = int(Z.vol_up.isna().sum()); Z = Z.dropna(subset=['vol_up', 'down'])
    print(f'days {len(Z)} (no vol reading {nm}); {Z.trade_date.min().date()}..{Z.trade_date.max().date()}')
    r = test(Z); passed = r['p_one'] <= 0.05 and all(np.isfinite(r['halves'])) and min(r['halves']) > 0
    print(f"COUNTED stratified vol-up gap {r['gap']:+.4f} one_way (90% {r['ci90'][0]:+.4f}..{r['ci90'][1]:+.4f}) p {r['p_one']:.3f}; halves {r['halves'][0]:+.4f} / {r['halves'][1]:+.4f} -> {'PASS' if passed else 'NOT SHOWN'}")
    T, raw = table(Z); print(T.to_string()); print('raw gaps', json.dumps({k: round(v, 4) for k, v in raw.items()}))
    per = {}
    for root in ('NQ', 'ES'):
        z = Z[Z.root == root]; rr = test(z); per[root] = rr; Tz, rz = table(z)
        print(f"  {root}: stratified {rr['gap']:+.4f} p {rr['p_one']:.3f} halves {rr['halves'][0]:+.4f}/{rr['halves'][1]:+.4f}; raw price {rz['gap_price_down']:+.4f} vol {rz['gap_vol_up']:+.4f}; agree {rz['agree']:.2f}")
    json.dump(dict(main=r, per_root=per, raw=raw, passed=bool(passed), table=T.reset_index().to_dict('records')), open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=float)
    print('READING', json.dumps(dict(passed=bool(passed), gap=r['gap'], p=r['p_one'])))


if __name__ == '__main__':
    if sys.argv[1:] == ['selftest']: sys.exit(0 if selftest() else 1)
    elif sys.argv[1:] == ['run']: run()
    else: print(__doc__)
