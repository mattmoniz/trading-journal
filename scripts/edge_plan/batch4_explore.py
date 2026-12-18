#!/usr/bin/env python3
"""EXPLORE-ONLY (2016-09-09..2025-05-16) Batch 4 Scan — 4 Fresh Intraday & Multi-Day Mechanics.

Strictly NEVER touches VAULT (2010-2016) or SEALED (2025-2026).
Markets: NQ, ES, RTY, GC, CL, ZN, 6E.
  B4-1: Open Outside Prior Day Range (> PDH or < PDL at 09:30/pit open) -> WITH vs FADE to close
  B4-2: Multi-Day Streak Exhaustion (3+ consecutive green/red RTH days -> next day FADE vs WITH)
  B4-3: Big Morning Move (>= 0.50 / 0.70 ADR by midday) -> Afternoon FADE vs WITH
  B4-4: Inside-Day Breakout (prior day strictly inside 2-days-ago range -> next day 1st 1m break WITH vs FADE)
"""
import json, math, os, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
ROLL_DIR = os.path.join(ROOT, 'scratch', 'quant', 'roll')
STAT_DIR = os.path.join(ROOT, 'scratch', 'stat_model')
OUT_DIR = os.path.join(ROOT, 'scratch', 'edge_plan', 'batch4_explore')

EXP_A, EXP_B = '2016-09-09', '2025-05-16'
HALF = pd.Timestamp('2021-01-01')
COST_PTS = {'NQ': 1.0, 'ES': 0.25, 'RTY': 0.2, 'GC': 0.2, 'CL': 0.02, 'ZN': 0.015625, '6E': 0.0001}
# [open, mid, breakout_cut, close] in ET minutes
SESS = {
    'NQ':  (570, 720, 840, 958),
    'ES':  (570, 720, 840, 958),
    'RTY': (570, 720, 840, 958),
    'ZN':  (500, 690, 810, 900),   # 08:20 -> 15:00 Treasury cash
    '6E':  (500, 690, 810, 958),   # 08:20 -> 15:58
    'GC':  (500, 650, 750, 805),   # 08:20 -> 13:25 COMEX pit
    'CL':  (540, 690, 810, 865),   # 09:00 -> 14:25 NYMEX pit
}


def parquet_path(sym):
    p = os.path.join(ROLL_DIR, f'stitched_1m_{sym}.parquet')
    return p if os.path.exists(p) else os.path.join(STAT_DIR, f'stitched_1m_{sym}.parquet')


def load_market(sym):
    path = parquet_path(sym)
    warm_a = (pd.Timestamp(EXP_A) - pd.Timedelta(days=45)).strftime('%Y-%m-%d')
    df = pd.read_parquet(
        path, columns=['open', 'high', 'low', 'close', 'trade_date', 'roll'],
        filters=[('trade_date', '>=', pd.Timestamp(warm_a)), ('trade_date', '<=', pd.Timestamp(EXP_B))],
    )
    assert df['trade_date'].max() <= pd.Timestamp(EXP_B)
    ts_ny = df.index.tz_convert('America/New_York')
    et = (ts_ny.hour * 60 + ts_ny.minute).to_numpy(np.int16)
    td = pd.to_datetime(df['trade_date']).to_numpy()
    op = df['open'].to_numpy(float); hi = df['high'].to_numpy(float)
    lo = df['low'].to_numpy(float); cl = df['close'].to_numpy(float)
    roll = df['roll'].fillna(False).to_numpy(bool)

    uniq_td, inv = np.unique(td, return_inverse=True)
    order = np.argsort(inv, kind='mergesort')
    inv_s = inv[order]
    starts = np.searchsorted(inv_s, np.arange(len(uniq_td)), side='left')
    ends = np.searchsorted(inv_s, np.arange(len(uniq_td)), side='right')

    t0, tmid, tcut, tend = SESS[sym]
    rows = []
    rth_bars = {}
    for i in range(len(uniq_td)):
        sl = order[starts[i]:ends[i]]
        if len(sl) < 60:
            continue
        rm = et[sl]; ro = op[sl]; rh = hi[sl]; rl = lo[sl]; rc = cl[sl]
        m = (rm >= t0) & (rm <= tend)
        if m.sum() < 30:
            continue
        rec = {
            'trade_date': uniq_td[i], 'roll': bool(roll[sl].any()),
            'day_rng': float(np.nanmax(rh) - np.nanmin(rl)),
            'rth_hi': float(np.nanmax(rh[m])), 'rth_lo': float(np.nanmin(rl[m])),
        }
        for tag, c in [('p0', t0), ('pmid', tmid), ('pend', tend)]:
            ix = np.flatnonzero((rm >= c) & (rm <= c + 2))
            rec[tag] = float(ro[ix[0]]) if len(ix) else np.nan
        rows.append(rec)
        rth_bars[pd.Timestamp(uniq_td[i])] = (rm[m], ro[m], rh[m], rl[m], rc[m])

    g = pd.DataFrame(rows).sort_values('trade_date').reset_index(drop=True)
    dt = pd.to_datetime(g['trade_date'])
    g['year'] = dt.dt.year
    g['adr20'] = g['day_rng'].shift(1).rolling(20, min_periods=15).mean()
    g['pdh'] = g['rth_hi'].shift(1); g['pdl'] = g['rth_lo'].shift(1)
    g['pdh2'] = g['rth_hi'].shift(2); g['pdl2'] = g['rth_lo'].shift(2)
    g['is_inside_prev'] = (g['pdh'] < g['pdh2']) & (g['pdl'] > g['pdl2'])

    # Causal consecutive daily RTH green/red streak as of prior close
    dret = g['pend'] - g['p0']
    sgn = np.sign(dret.shift(1).to_numpy(float))
    stk = np.zeros(len(g), dtype=int)
    for i in range(len(g)):
        if not np.isfinite(sgn[i]) or sgn[i] == 0:
            stk[i] = 0
        elif i > 0 and np.sign(stk[i - 1]) == sgn[i]:
            stk[i] = stk[i - 1] + int(sgn[i])
        else:
            stk[i] = int(sgn[i])
    g['streak'] = stk
    g['am_mv_r'] = (g['pmid'] - g['p0']) / g['adr20']

    g = g[(g['trade_date'] >= pd.Timestamp(EXP_A)) & (g['trade_date'] <= pd.Timestamp(EXP_B))].reset_index(drop=True)
    return g, rth_bars


def score(dates, years, r_vals, label, fam, sym):
    ok = np.isfinite(r_vals)
    x = np.asarray(r_vals[ok], float)
    d = pd.to_datetime(np.asarray(dates)[ok])
    yrs = np.asarray(years)[ok]
    n = len(x)
    if n < 60:
        return None
    mu = float(x.mean()); sd = float(x.std(ddof=1))
    if sd < 1e-9:
        return None
    t = float(mu / (sd / math.sqrt(n)))
    sh = float(mu / sd * math.sqrt(252.0))
    wr = float(100.0 * (x > 0).mean())
    h1 = float(x[d < HALF].mean()) if (d < HALF).any() else np.nan
    h2 = float(x[d >= HALF].mean()) if (d >= HALF).any() else np.nan
    yp = sum(1 for y in set(yrs.tolist()) if x[yrs == y].sum() > 0)
    yn = len(set(yrs.tolist()))
    ex5 = float(x.sum() - np.sort(x)[-5:].sum()) if n > 10 else float(x.sum())
    return dict(
        fam=fam, sym=sym, label=label, n=n,
        mean_r=round(mu, 4), t=round(t, 2), sh=round(sh, 2), wr=round(wr, 1),
        h1=round(h1, 4), h2=round(h2, 4), yrs=f'{yp}/{yn}', ex5=round(ex5, 2),
        both_h=bool(h1 > 0 and h2 > 0),
    )


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    results = []
    def add(r):
        if r is not None:
            results.append(r)

    for sym in ('NQ', 'ES', 'RTY', 'GC', 'CL', 'ZN', '6E'):
        g, rbars = load_market(sym)
        cost = COST_PTS[sym]
        t0, tmid, tcut, tend = SESS[sym]
        cl = g[~g['roll'] & np.isfinite(g['adr20']) & np.isfinite(g['p0']) & np.isfinite(g['pend'])].copy()

        # B4-1: Open Outside Prior Day Range (> PDH or < PDL)
        out_up = cl['p0'] > cl['pdh']
        out_dn = cl['p0'] < cl['pdl']
        sub = cl[out_up | out_dn]
        s = np.where(out_up.loc[sub.index], 1.0, -1.0)
        add(score(sub['trade_date'], sub['year'], ((s * (sub['pend'] - sub['p0']) - cost) / sub['adr20']).to_numpy(), 'OpenOutPDR_WITH', 'B4_1_OutPDR', sym))
        add(score(sub['trade_date'], sub['year'], ((-s * (sub['pend'] - sub['p0']) - cost) / sub['adr20']).to_numpy(), 'OpenOutPDR_FADE', 'B4_1_OutPDR', sym))

        # B4-2: Multi-Day Streak Exhaustion (|streak| >= 3)
        st = cl[cl['streak'].abs() >= 3]
        ss = np.sign(st['streak'].to_numpy(float))
        add(score(st['trade_date'], st['year'], ((-ss * (st['pend'] - st['p0']) - cost) / st['adr20']).to_numpy(), 'Streak>=3_FADE', 'B4_2_Streak', sym))
        add(score(st['trade_date'], st['year'], ((ss * (st['pend'] - st['p0']) - cost) / st['adr20']).to_numpy(), 'Streak>=3_WITH', 'B4_2_Streak', sym))

        # B4-3: Big Morning Move -> Afternoon FADE vs WITH
        for thr in (0.50, 0.70):
            am = cl[cl['am_mv_r'].abs() >= thr]
            sa = np.sign(am['am_mv_r'].to_numpy(float))
            add(score(am['trade_date'], am['year'], ((sa * (am['pend'] - am['pmid']) - cost) / am['adr20']).to_numpy(), f'AM>={thr}_PM_WITH', 'B4_3_AM_PM', sym))
            add(score(am['trade_date'], am['year'], ((-sa * (am['pend'] - am['pmid']) - cost) / am['adr20']).to_numpy(), f'AM>={thr}_PM_FADE', 'B4_3_AM_PM', sym))

        # B4-4: Inside-Day Breakout (1st 1m close outside prior day [pdl, pdh] before tcut, next-bar open)
        ins = cl[cl['is_inside_prev']]
        dts, yrs, rw, rf = [], [], [], []
        for row in ins.itertuples():
            td = pd.Timestamp(row.trade_date)
            if td not in rbars:
                continue
            rm, ro, rh, rl, rc = rbars[td]
            if len(rm) < 5:
                continue
            pdh, pdl, adr = float(row.pdh), float(row.pdl), float(row.adr20)
            tk, side = -1, 0.0
            for k in range(len(rm) - 2):
                if rm[k] > tcut:
                    break
                if rc[k] > pdh:
                    tk, side = k, 1.0; break
                if rc[k] < pdl:
                    tk, side = k, -1.0; break
            if tk < 0:
                continue
            ent = ro[tk + 1]; ex = rc[-1]
            dts.append(td); yrs.append(int(row.year))
            rw.append((side * (ex - ent) - cost) / adr)
            rf.append((-side * (ex - ent) - cost) / adr)
        add(score(dts, yrs, np.array(rw), 'InsideDay_Brk_WITH', 'B4_4_Inside', sym))
        add(score(dts, yrs, np.array(rf), 'InsideDay_Brk_FADE', 'B4_4_Inside', sym))

    results.sort(key=lambda x: (-int(x['both_h']), -x['t']))
    json.dump(results, open(os.path.join(OUT_DIR, 'scan_results.json'), 'w'), indent=1)
    print(f'Total cells tested (EXPLORE 2016-2025): {len(results)}')
    print('\n=== TOP 20 CELLS (both halves > 0, sorted by t) ===')
    for r in [x for x in results if x['both_h'] and x['t'] >= 1.5][:20]:
        print(f"  {r['fam']:12s} | {r['sym']:3s} | {r['label']:22s} | N={r['n']:4d} | mu={r['mean_r']:+.4f} | t={r['t']:+.2f} | Sh={r['sh']:+.2f} | WR={r['wr']:4.1f}% | H={r['h1']:+.3f}/{r['h2']:+.3f} | yrs={r['yrs']} | ex5={r['ex5']:+.2f}")


if __name__ == '__main__':
    main()
