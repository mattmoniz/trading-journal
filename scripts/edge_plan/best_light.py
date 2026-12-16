#!/usr/bin/env python
"""Row 588: 'best light'. Pick each level setup's best context on OLDER data only, then score it on fires it never saw (since 2026-10-13).
Does firing only in that context beat firing every time the level is touched, and beat a context picked at random?
Prereg docs/BEST_LIGHT_PREREG_20261215.md. Usage: best_light.py --selftest | --run"""
import os, sys, json, argparse
import numpy as np, pandas as pd
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'best_light')
SPLIT_TRAIN_END, TEST_START = '2026-10-11', '2026-10-13'
MIN_TRAIN, MIN_TEST, CELL_N, CELL_DAYS, CELL_TEST = 60, 20, 25, 10, 5
NULL_REPS, SEED = 2000, 588
TIME_RTH = (('time 9:35-10:00', 5, 30), ('time 10:00-10:30', 30, 60), ('time 10:30-11:30', 60, 120), ('time 11:30-13:30', 120, 240), ('time 13:30-16:00', 240, 400))
TIME_OVN = (('time 18:05-20:00', 5, 120), ('time 20:00-00:00', 120, 360), ('time 00:00-03:00', 360, 540), ('time 03:00-07:00', 540, 780), ('time 07:00-08:30', 780, 870), ('time 08:30-09:30', 870, 930))


def features(kind):
    """One row per trade with causal context (bars strictly before the fire minute). kind 'rth' or 'ovn'."""
    T = pd.DataFrame(json.load(open(os.path.join(OUT, 'lvl_trades.json' if kind == 'rth' else 'ovn_trades.json')))); B = pd.read_csv(os.path.join(OUT, 'lvl_bars.csv' if kind == 'rth' else 'ovn_bars.csv'))
    hm = B.t.str[11:13].astype(int) * 60 + B.t.str[14:16].astype(int)
    if kind == 'rth': B['sd'] = B.t.str[:10]; B['m'] = hm - 570
    else: B['m'] = (hm - 1080) % 1440
    R = pd.DataFrame(json.load(open(os.path.join(OUT, 'rth_range.json')))); R = R[R.n.astype(int) >= 300]; R['d'] = pd.to_datetime(R.dte); R = R.set_index('d').sort_index(); adr = (R.hi.astype(float) - R.lo.astype(float)).rolling(20, min_periods=15).mean()
    vix = pd.read_csv(os.path.join(ROOT, 'scratch', 'iv', 'iv_daily_VIX.csv'), usecols=['trade_date', 'close']); vix['trade_date'] = pd.to_datetime(vix.trade_date); vix = vix.dropna().drop_duplicates('trade_date', keep='last').set_index('trade_date').close.sort_index()
    def prior(s, d): i = s.index.searchsorted(pd.Timestamp(d), 'left') - 1; return float(s.iloc[i]) if i >= 0 else np.nan
    G = {}
    for d, g in B.groupby('sd'):
        if len(g) < 300: continue
        g = g.sort_values('m'); tp = (g.h + g.l + g.c) / 3
        G[d] = dict(m=g.m.to_numpy(), h=g.h.to_numpy(), l=g.l.to_numpy(), cpv=np.cumsum((tp * g.v).to_numpy()), cv=np.cumsum(g.v.to_numpy()), hi=np.maximum.accumulate(g.h.to_numpy()), lo=np.minimum.accumulate(g.l.to_numpy()), A=prior(adr, d), V=prior(vix, d))
    ts = pd.to_datetime(T.f, format='mixed'); T['hm'] = ts.dt.hour * 60 + ts.dt.minute; rows = []
    for t in T.itertuples():
        d = t.f[:10] if kind == 'rth' else t.sd; g = G.get(d)
        if g is None or not np.isfinite(g['A']): continue
        fm = t.hm - 570 if kind == 'rth' else (t.hm - 1080) % 1440; k = int(np.searchsorted(g['m'], fm))
        side = 1 if 'LONG' in t.setup_type else -1 if 'SHORT' in t.setup_type else 0
        if k < 5 or side == 0: continue
        A, px = g['A'], t.px; vw = g['cpv'][k - 1] / g['cv'][k - 1] if g['cv'][k - 1] > 0 else np.nan
        rows.append((t.id, t.setup_type, d, t.o != 'BACKFILL', side, fm, int(((g['l'][:k] <= px) & (g['h'][:k] >= px)).sum()), ((g['hi'][k - 1] - px) if side > 0 else (px - g['lo'][k - 1])) / A, side * (vw - px) / A, (g['hi'][k - 1] - g['lo'][k - 1]) / A, A, g['V'], t.pnl))
    return pd.DataFrame(rows, columns=['id', 'st', 'd', 'real', 'side', 'mins', 'touches', 'away', 'vwap', 'used', 'adr', 'vix', 'pnl'])


def cells_of(g, cuts, kind):
    """bucket name -> boolean mask. cuts = {col: (q1, q2)} from the TRAIN rows only."""
    c = {}
    for lab, lo, hi in (TIME_RTH if kind == 'rth' else TIME_OVN): c[lab] = ((g.mins >= lo) & (g.mins < hi)).to_numpy()
    c['first touch'] = (g.touches == 0).to_numpy(); c['1-3 touches before'] = ((g.touches >= 1) & (g.touches <= 3)).to_numpy(); c['4+ touches before'] = (g.touches >= 4).to_numpy()
    c['VWAP against'] = (g.vwap < -0.02).to_numpy(); c['at VWAP'] = (g.vwap.abs() <= 0.02).to_numpy(); c['VWAP with trade'] = (g.vwap > 0.02).to_numpy()
    c['VIX <16'] = (g.vix < 16).to_numpy(); c['VIX 16-20'] = ((g.vix >= 16) & (g.vix < 20)).to_numpy(); c['VIX 20+'] = (g.vix >= 20).to_numpy()
    for col, nm in (('away', 'run away'), ('used', 'range used'), ('adr', 'ADR')):
        q1, q2 = cuts[col]; c[f'{nm} low'] = (g[col] < q1).to_numpy(); c[f'{nm} mid'] = ((g[col] >= q1) & (g[col] < q2)).to_numpy(); c[f'{nm} high'] = (g[col] >= q2).to_numpy()
    return c


def tstat(p, d):
    n = len(p)
    if n == 0: return 0, 0, np.nan, np.nan
    days, di = np.unique(d, return_inverse=True); m = p.mean(); se = np.sqrt((np.bincount(di, weights=p - m) ** 2).sum()) / n
    return n, len(days), m, (m / se if se > 0 else np.nan)


def units(F, kind):
    """Per setup type: train / test frames, the eligible cells (by TRAIN counts only) with their train t, and test masks."""
    U = {}
    for st, g in F.groupby('st'):
        tr, te = g[g.d < SPLIT_TRAIN_END], g[(g.d >= TEST_START) & g.real]
        if len(tr) < MIN_TRAIN or len(te) < MIN_TEST: continue
        cuts = {c: tuple(np.nanquantile(tr[c], [1 / 3, 2 / 3])) for c in ('away', 'used', 'adr')}; ctr, cte = cells_of(tr, cuts, kind), cells_of(te, cuts, kind); el = []
        p, d = tr.pnl.to_numpy(float), tr.d.to_numpy()
        for lab, mk in ctr.items():
            n, nd, m, t = tstat(p[mk], d[mk])
            if n >= CELL_N and nd >= CELL_DAYS and np.isfinite(t) and mk.mean() <= 0.8: el.append((lab, t, m, n))
        if len(el) < 3: continue
        U[st] = dict(train=tr, test=te, el=el, cte=cte, tr_all=tstat(p, d))
    return U


def score(U, pick, col='pnl'):
    """pick: {st: cell label}. Pooled over setups on the TEST fires: $ / trade in the picked cells, $ / trade firing every time, the uplift."""
    gp, gd, ap, ad = [], [], [], []
    for st, u in U.items():
        te = u['test']; mk = u['cte'][pick[st]]; x = te[col].to_numpy(float); ok = np.isfinite(x)
        ap.append(x[ok]); ad.append(te.d.to_numpy()[ok])
        if (mk & ok).sum() >= CELL_TEST: gp.append(x[mk & ok]); gd.append(te.d.to_numpy()[mk & ok])
    if not gp: return None
    gp, gd, ap, ad = np.concatenate(gp), np.concatenate(gd), np.concatenate(ap), np.concatenate(ad); n, nd, m, t = tstat(gp, gd); na, nda, ma, ta = tstat(ap, ad); se = m / t if t and np.isfinite(t) and t != 0 else np.nan
    return dict(n=int(n), days=int(nd), usd_trade=round(float(m), 2), lo=round(float(m - 1.645 * abs(se)), 2), hi=round(float(m + 1.645 * abs(se)), 2), total=round(float(gp.sum()), 0), every_n=int(na), every_usd_trade=round(float(ma), 2), every_total=round(float(ap.sum()), 0), uplift=round(float(m - ma), 2))


def evaluate(U, col='pnl', seed=SEED):
    best = {st: max(u['el'], key=lambda e: e[1])[0] for st, u in U.items()}; worst = {st: min(u['el'], key=lambda e: e[1])[0] for st, u in U.items()}
    b, w = score(U, best, col), score(U, worst, col); rng = np.random.default_rng(seed); nul = []
    for _ in range(NULL_REPS):
        s = score(U, {st: u['el'][rng.integers(len(u['el']))][0] for st, u in U.items()}, col)
        if s: nul.append(s['uplift'])
    nul = np.array(nul); r = dict(setups=len(U), best=b, worst_cell=w, null_mean=round(float(nul.mean()), 2), null_95=round(float(np.quantile(nul, .95)), 2), p=round(float((nul >= b['uplift']).mean()), 4) if b else None)
    # per-setup: did the picked cell beat that setup's own every-time result on the test fires?
    rows = []
    for st, u in U.items():
        te = u['test']; x = te[col].to_numpy(float); mk = u['cte'][best[st]] & np.isfinite(x); e = max(u['el'], key=lambda e: e[1])
        rows.append(dict(setup=st, cell=best[st], train_t=round(float(e[1]), 2), train_usd=round(float(e[2]), 1), train_n=int(e[3]), train_all_usd=round(float(u['tr_all'][2]), 1), test_n=int(mk.sum()), test_usd=round(float(x[mk].mean()), 1) if mk.sum() else None, test_every_n=int(np.isfinite(x).sum()), test_every_usd=round(float(np.nanmean(x)), 1)))
    r['per_setup'] = rows; ok = [q for q in rows if q['test_n'] >= CELL_TEST]; r['setups_scored'] = len(ok); r['setups_cell_beats_every'] = int(sum(q['test_usd'] > q['test_every_usd'] for q in ok)); r['setups_cell_positive'] = int(sum(q['test_usd'] > 0 for q in ok))
    return r


def run():
    res = {}
    O = pd.read_parquet(os.path.join(ROOT, 'scratch', 'fire_sim', 'fire_sim_outcomes.parquet'))[['id', 'dollars_LIVE', 'filled_LIVE']]; O = O[O.filled_LIVE == True]
    for kind in ('rth', 'ovn'):
        F = features(kind).merge(O[['id', 'dollars_LIVE']], on='id', how='left'); F.to_parquet(os.path.join(OUT, f'features_{kind}.parquet')); U = units(F, kind)
        res[kind] = dict(trades=len(F), stored=evaluate(U, 'pnl'), tick_replay=evaluate(U, 'dollars_LIVE'))
        FF = F.assign(st='ALL'); res[kind]['family_as_one'] = dict(stored=evaluate(units(FF, kind), 'pnl'), tick_replay=evaluate(units(FF, kind), 'dollars_LIVE'))
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=str); print('saved')


def selftest():
    ok = 0; rng = np.random.default_rng(3); rows = []
    # a planted context that pays in train AND test must be picked and must beat the random pick; pure noise must not
    for st, plant in (('A_LONG', True), ('B_LONG', True), ('C_LONG', False), ('D_LONG', False)):
        for i in range(900):
            d = pd.Timestamp('2026-03-01') + pd.Timedelta(days=int(i // 3)); mins = int(rng.integers(5, 390)); pnl = rng.normal(0, 40) + (30 if plant and mins < 30 else 0)
            rows.append((i, st, str(d.date()), True, 1, mins, int(rng.integers(0, 6)), rng.random(), rng.normal(0, .05), rng.random(), 400 + rng.random() * 100, 14 + rng.random() * 10, pnl))
    F = pd.DataFrame(rows, columns=['id', 'st', 'd', 'real', 'side', 'mins', 'touches', 'away', 'vwap', 'used', 'adr', 'vix', 'pnl']); U = units(F, 'rth'); assert len(U) == 4; ok += 1
    r = evaluate(U); ps = {q['setup']: q['cell'] for q in r['per_setup']}; assert ps['A_LONG'] == 'time 9:35-10:00' and ps['B_LONG'] == 'time 9:35-10:00', ps; ok += 1
    assert r['best']['uplift'] > 5 and r['p'] < 0.05, r['best']; ok += 1
    Un = {k: v for k, v in U.items() if k in ('C_LONG', 'D_LONG')}; rn = evaluate(Un); assert abs(rn['best']['uplift']) < 12 and rn['p'] > 0.02, (rn['best'], rn['p']); ok += 1
    # train cuts never read test rows: changing test features leaves the eligible list and its train t unchanged
    F2 = F.copy(); m = F2.d >= TEST_START; F2.loc[m, 'away'] = F2.loc[m, 'away'] * 50; U2 = units(F2, 'rth'); assert all(U[k]['el'] == U2[k]['el'] for k in U); ok += 1
    print(f'selftest {ok}/5 passed')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--selftest', action='store_true'); ap.add_argument('--run', action='store_true'); a = ap.parse_args()
    if a.selftest: selftest()
    elif a.run: run()
