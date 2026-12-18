"""Register row 648 (described): the user 2026-12-17 'analyze the shape of the down weeks... one huge down day or two, the whole week, sequential down
days... a certain size, a certain standard deviation move'. Explore years only (2016-09..2025-05; 2010-16 already spent for this flag, rows 644 / 647).
Week shape from same-contract daily closes (break_down_week_vault.week_flag's cc); outcomes in the FOLLOWING week: the house break book ($ a trade, one MNQ at
today's NQ ADR20, ES in its own ADR units) and cash-day one-way (row 342 / 647). Family null: shapes shuffled across down weeks (2,000), max spread.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/down_week_shape.py"""
import os, sys, json
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
import opening_half_hour_vault as V  # noqa: E402
import older_years_checks as OYC  # noqa: E402
import globex_break_run as GBR  # noqa: E402
from break_down_week_vault import week_flag, ADR_NOW  # noqa: E402
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'down_week_shape'); os.makedirs(OUT, exist_ok=True)

def shapes(D):
    """Per ISO week: the shape features of THAT week (applied to the next week's trades)."""
    D = D.copy(); D['sd60'] = D.cc.rolling(60, min_periods=40).std().shift(1)      # daily move sd known before the week
    rng = D.groupby('week').agg(hi=('hi_s', 'max'), lo=('lo_s', 'min'))
    rows = []
    for wk, g in D.groupby('week', sort=True):
        cc = g.cc.to_numpy(); n = len(cc)
        if n < 4: continue
        net = cc.sum(); down = cc < 0; streak = best = 0
        for x in down: streak = streak + 1 if x else 0; best = max(best, streak)
        neg = -cc[cc < 0]; sd = g.sd60.iloc[0]
        hi, lo = rng.loc[wk, 'hi'], rng.loc[wk, 'lo']
        rows.append(dict(week=wk, n=n, net=net, sigma=net / (sd * np.sqrt(n)) if sd and sd > 0 else np.nan, adr_units=net / g.adr.iloc[0] if g.adr.iloc[0] > 0 else np.nan,
                         down_days=int(down.sum()), streak=best, big_day_share=(neg.max() / neg.sum()) if neg.sum() > 0 else np.nan,
                         last_down=float(cc[-1] < 0), close_loc=(g.c.iloc[-1] - lo) / (hi - lo) if hi > lo else np.nan,
                         range_adr=(hi - lo) / g.adr.iloc[0] if g.adr.iloc[0] > 0 else np.nan))
    W = pd.DataFrame(rows).set_index('week'); W['prev_down'] = (W.net.shift(1) < 0).astype(float)
    return W

def per_root(root):
    B = V.frame(root, 'calib'); D = week_flag(B)
    g = B[~B.thin].groupby('trade_date'); D = D.join(pd.DataFrame({'hi_s': g.high.max(), 'lo_s': g.low.min()}), how='left')
    D['adr'] = (D.hi_s - D.lo_s).shift(1).rolling(20, min_periods=15).mean()
    st = (B.clock - 1) % 1440; R = B[~B.thin & (st >= 570) & (st <= 959)]; r = R.groupby('trade_date')
    C = pd.DataFrame({'o': r.open.first(), 'c': r.close.last(), 'hi': r.high.max(), 'lo': r.low.min(), 'n': r.size()}); C = C[(C.n >= 60) & (C.hi > C.lo)]
    C['one_way'] = (C.c - C.o).abs() / (C.hi - C.lo)
    W = shapes(D); prev = dict(zip(W.index, W.index.to_series().shift(-1)))     # shape of week w applies to week after w (by order)
    nxt = {v: k for k, v in prev.items() if isinstance(v, str)}                  # next week -> its prior week
    Z = OYC.book(B)[1]; Z['day'] = pd.to_datetime(Z.trade_date); Z = Z[Z.day <= '2025-05-16']
    Z = Z.merge(D[['week']], left_on='day', right_index=True, how='left'); Z['usd'] = 2 * ADR_NOW * GBR.net(Z); Z['root'] = root
    C = C.join(D[['week']], how='left'); C['root'] = root
    for X in (Z, C):
        X['pw'] = X.week.map(nxt)
    Zs = Z.join(W, on='pw', rsuffix='_w'); Cs = C.join(W, on='pw', rsuffix='_w')
    return Zs, Cs

def main():
    Zs, Cs = zip(*[per_root(r) for r in ('NQ', 'ES')]); Z = pd.concat(Zs, ignore_index=True); C = pd.concat(Cs, ignore_index=True)
    Z = Z[Z.net.notna()]; C = C[C.net.notna()]
    Z['ures'] = Z.usd - Z.groupby(['root', 'side']).usd.transform('mean') + Z.usd.mean()
    Z.to_parquet(os.path.join(OUT, 'trades.parquet')); C.to_parquet(os.path.join(OUT, 'days.parquet'))
    dz, dc = Z[Z.net < 0], C[C.net < 0]; h = lambda X: X.day < pd.Timestamp('2021-01-01') if 'day' in X else X.index.to_series().lt(pd.Timestamp('2021-01-01'))
    print(f"after DOWN weeks: {len(dz)} break trades ${dz.usd.mean():+.2f} a trade, one-way {dc.one_way.mean():.3f} | after UP weeks: {len(Z[Z.net > 0])} trades ${Z[Z.net > 0].usd.mean():+.2f}, one-way {C[C.net > 0].one_way.mean():.3f}")
    feats = {'sigma': 'size in standard deviations (more negative = bigger fall)', 'adr_units': 'size in daily ranges', 'down_days': 'number of down days',
             'streak': 'longest run of down days in a row', 'big_day_share': 'share of the fall from the single worst day', 'last_down': 'last day of the week down',
             'close_loc': 'week closed where in its own range (0 = at the low)', 'range_adr': "week's range in daily ranges", 'prev_down': 'week before was ALSO down'}
    res = {}; spreads = []
    wk_d = dz.pw.unique()
    for f, lab in feats.items():
        x = dz[f]
        if x.nunique() <= 3: grp = x.astype(int).astype(str) if f in ('down_days', 'streak') else x.astype(str)
        else:
            q = dz.drop_duplicates('pw').set_index('pw')[f].quantile([1/3, 2/3]).values; grp = pd.Series(np.where(x <= q[0], '1 low', np.where(x > q[1], '3 high', '2 mid')), index=dz.index)
        if f in ('down_days', 'streak'): grp = grp.replace({'0': '0-1', '1': '0-1'}).where(~grp.isin(['4', '5', '6']), '4+')
        cells = {}
        for k, g in dz.groupby(grp):
            gc = dc[dc.pw.isin(g.pw.unique())]; hh = g.day < pd.Timestamp('2021-01-01')
            cells[k] = dict(weeks=int(g.pw.nunique()), trades=int(len(g)), usd=round(float(g.usd.mean()), 1), halves=[round(float(g[hh].usd.mean()), 1), round(float(g[~hh].usd.mean()), 1)], one_way=round(float(gc.one_way.mean()), 3))
        res[f] = dict(label=lab, cells=cells); u = [c['usd'] for c in cells.values() if c['trades'] >= 100]; spreads.append(max(u) - min(u) if len(u) > 1 else 0)
        print(f"\n{lab}:"); [print(f"   {k:6s} {v}") for k, v in sorted(cells.items())]
    # family null: shuffle week shapes among down weeks, recompute the max spread over features
    W = dz.drop_duplicates('pw').set_index('pw')[list(feats)]; rng = np.random.default_rng(648); null = []
    for _ in range(500):
        perm = dict(zip(W.index, rng.permutation(W.index))); d2 = dz.copy(); d2[list(feats)] = W.loc[d2.pw.map(perm)].to_numpy(); s = []
        for f in feats:
            x = d2[f]
            if x.nunique() <= 3: grp = x.astype(str)
            elif f in ('down_days', 'streak'): grp = x.astype(int).clip(1, 4).astype(str)
            else:
                q = W[f].quantile([1/3, 2/3]).values; grp = pd.Series(np.where(x <= q[0], 'a', np.where(x > q[1], 'c', 'b')), index=d2.index)
            m = d2.groupby(grp).usd.agg(['mean', 'size']); m = m[m['size'] >= 100]['mean']; s.append(m.max() - m.min() if len(m) > 1 else 0)
        null.append(max(s))
    obs = max(spreads); res['family'] = dict(best_spread=round(obs, 1), p=round(float((np.array(null) >= obs).mean()), 3))
    print(f"\nlargest $ spread across shape groups {obs:.1f}; family null (shapes shuffled across down weeks) p {res['family']['p']}")
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=float)

if __name__ == '__main__':
    main()
