#!/usr/bin/env python3
"""EXPLORE-ONLY (2016-09-09..2025-05-16) Higher-Frequency Batch 3 Scan.

Strictly NEVER touches VAULT (2010-2016) or SEALED (2025-2026).
Tests 4 higher-frequency (~80-250/yr) mechanical intraday ideas:
  H1: First-Hour PDH/PDL Trap (09:30-10:30 sweeps PDH or PDL, 10:30 closes back inside -> FADE & WITH controls)
  H2: Coiled-Spring Quiet Morning Breakout (09:30-11:30 range < 0.35/0.40 ADR -> first break 11:30-14:30 WITH & FADE)
  H3: NQ vs ES First-Hour Divergence (|NQ_1h - ES_1h| >= 0.30/0.40 ADR -> laggard catch-up vs leader momentum 10:30-15:58)
  H4: Intraday ZN (10Y Bond) Morning Shock (09:30-11:00 |ZN| >= 0.40/0.55 ADR -> NQ & ES 11:00-15:58 WITH/AGAINST ZN)
"""
import json, math, os, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
ROLL_DIR = os.path.join(ROOT, 'scratch', 'quant', 'roll')
STAT_DIR = os.path.join(ROOT, 'scratch', 'stat_model')
OUT_DIR = os.path.join(ROOT, 'scratch', 'edge_plan', 'high_freq_batch3')

EXP_A, EXP_B = '2016-09-09', '2025-05-16'
HALF = pd.Timestamp('2021-01-01')
COST_PTS = {'NQ': 1.0, 'ES': 0.25, 'RTY': 0.2, 'GC': 0.2, 'CL': 0.02, 'ZN': 0.015625}
# Pit/RTH windows per market (in ET minutes): [open, 1h_end, 2h_end, breakout_cut, close]
SESS = {
    'NQ':  (570, 630, 690, 870, 958),
    'ES':  (570, 630, 690, 870, 958),
    'RTY': (570, 630, 690, 870, 958),
    'ZN':  (570, 630, 690, 870, 958),
    'GC':  (500, 560, 620, 750, 805),   # 08:20 -> 13:25 COMEX pit
    'CL':  (540, 600, 660, 810, 865),   # 09:00 -> 14:25 NYMEX pit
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
    assert df['trade_date'].max() <= pd.Timestamp(EXP_B), f'{sym} EXPLORE bound violated!'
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

    t0, t1h, t2h, tcut, tend = SESS[sym]
    rows = []
    # Also store afternoon 1m bars [t2h..tend] for H2 breakout bar walk
    pm_bars = {}
    for i in range(len(uniq_td)):
        sl = order[starts[i]:ends[i]]
        if len(sl) < 60:
            continue
        rm = et[sl]; ro = op[sl]; rh = hi[sl]; rl = lo[sl]; rc = cl[sl]
        # Full day high/low (for ADR20 and PDH/PDL)
        rth_m = (rm >= t0) & (rm <= tend)
        if rth_m.sum() < 30:
            continue
        h1_m = (rm >= t0) & (rm < t1h)
        h2_m = (rm >= t0) & (rm < t2h)
        rec = {
            'trade_date': uniq_td[i],
            'roll': bool(roll[sl].any()),
            'day_rng': float(np.nanmax(rh) - np.nanmin(rl)),
            'rth_hi': float(np.nanmax(rh[rth_m])),
            'rth_lo': float(np.nanmin(rl[rth_m])),
            'h1_hi': float(np.nanmax(rh[h1_m])) if h1_m.any() else np.nan,
            'h1_lo': float(np.nanmin(rl[h1_m])) if h1_m.any() else np.nan,
            'h2_hi': float(np.nanmax(rh[h2_m])) if h2_m.any() else np.nan,
            'h2_lo': float(np.nanmin(rl[h2_m])) if h2_m.any() else np.nan,
        }
        for tag, c in [('p0', t0), ('p1h', t1h), ('p2h', t2h), ('p11', 660), ('p1230', 750), ('pend', tend)]:
            ix = np.flatnonzero((rm >= c) & (rm <= c + 2))
            rec[tag] = float(ro[ix[0]]) if len(ix) else np.nan
        rows.append(rec)
        pm_m = (rm >= t2h) & (rm <= tend)
        pm_bars[pd.Timestamp(uniq_td[i])] = (rm[pm_m], ro[pm_m], rh[pm_m], rl[pm_m], rc[pm_m])

    g = pd.DataFrame(rows).sort_values('trade_date').reset_index(drop=True)
    dt = pd.to_datetime(g['trade_date'])
    g['year'] = dt.dt.year
    g['adr20'] = g['day_rng'].shift(1).rolling(20, min_periods=15).mean()
    g['pdh'] = g['rth_hi'].shift(1)
    g['pdl'] = g['rth_lo'].shift(1)
    g['h2_rng_r'] = (g['h2_hi'] - g['h2_lo']) / g['adr20']
    g['mv_1h_r'] = (g['p1h'] - g['p0']) / g['adr20']
    g['mv_0930_1100_r'] = (g['p11'] - g['p0']) / g['adr20']

    g = g[(g['trade_date'] >= pd.Timestamp(EXP_A)) & (g['trade_date'] <= pd.Timestamp(EXP_B))].reset_index(drop=True)
    return g, pm_bars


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
    data = {}
    bars = {}
    for sym in ('NQ', 'ES', 'RTY', 'GC', 'CL', 'ZN'):
        data[sym], bars[sym] = load_market(sym)

    results = []
    def add(r):
        if r is not None:
            results.append(r)

    # H1: First-Hour PDH / PDL Trap (09:30-10:30 sweeps PDH/PDL, 10:30 back inside)
    for sym in ('NQ', 'ES', 'RTY', 'GC', 'CL'):
        g = data[sym]; cl = g[~g['roll'] & np.isfinite(g['adr20']) & np.isfinite(g['pdh']) & np.isfinite(g['pdl'])].copy()
        cost = COST_PTS[sym]
        # Swept PDH in 1st hour & 10:30 open back below PDH (and did not also sweep PDL)
        up_trap = (cl['h1_hi'] > cl['pdh']) & (cl['p1h'] < cl['pdh']) & (cl['h1_lo'] > cl['pdl'])
        dn_trap = (cl['h1_lo'] < cl['pdl']) & (cl['p1h'] > cl['pdl']) & (cl['h1_hi'] < cl['pdh'])
        both = cl[up_trap | dn_trap].copy()
        fade_side = np.where(up_trap.loc[both.index], -1.0, 1.0)
        for exit_col, tag in [('pend', 'Close'), ('p1230', '2h')]:
            if sym in ('GC', 'CL') and exit_col == 'p1230':
                continue
            r_fade = (fade_side * (both[exit_col] - both['p1h']) - cost) / both['adr20']
            r_with = (-fade_side * (both[exit_col] - both['p1h']) - cost) / both['adr20']
            add(score(both['trade_date'], both['year'], r_fade.to_numpy(), f'PDH_PDL_Trap_FADE_{tag}', 'H1_Trap', sym))
            add(score(both['trade_date'], both['year'], r_with.to_numpy(), f'PDH_PDL_Trap_WITH_{tag}', 'H1_Trap', sym))
            # Split Long (PDL trap fade) vs Short (PDH trap fade)
            if exit_col == 'pend':
                sub_l = cl[dn_trap]
                sub_s = cl[up_trap]
                add(score(sub_l['trade_date'], sub_l['year'], ((sub_l['pend'] - sub_l['p1h'] - cost) / sub_l['adr20']).to_numpy(), 'PDL_Trap_LONG_Close', 'H1_Trap', sym))
                add(score(sub_s['trade_date'], sub_s['year'], ((sub_s['p1h'] - sub_s['pend'] - cost) / sub_s['adr20']).to_numpy(), 'PDH_Trap_SHORT_Close', 'H1_Trap', sym))

    # H2: Coiled-Spring Quiet Morning Breakout (2h range < thr ADR -> 1st break after t2h, next-bar open)
    for sym in ('NQ', 'ES', 'RTY', 'GC', 'CL'):
        g = data[sym]; pm = bars[sym]
        t0, t1h, t2h, tcut, tend = SESS[sym]
        cost = COST_PTS[sym]
        cl = g[~g['roll'] & np.isfinite(g['adr20']) & np.isfinite(g['h2_rng_r'])].copy()
        for thr in (0.35, 0.45):
            sub = cl[cl['h2_rng_r'] <= thr]
            dts, yrs, r_with_u, r_with_s, r_fade_u = [], [], [], [], []
            for row in sub.itertuples():
                td = pd.Timestamp(row.trade_date)
                if td not in pm:
                    continue
                rm, ro, rh, rl, rc = pm[td]
                if len(rm) < 5:
                    continue
                hi2, lo2, adr = float(row.h2_hi), float(row.h2_lo), float(row.adr20)
                # Find first bar before tcut closing outside [lo2, hi2]
                trig_k, side = -1, 0.0
                for k in range(len(rm) - 2):
                    if rm[k] > tcut:
                        break
                    if rc[k] > hi2:
                        trig_k, side = k, 1.0; break
                    if rc[k] < lo2:
                        trig_k, side = k, -1.0; break
                if trig_k < 0:
                    continue
                entry = ro[trig_k + 1]
                exit_eod = rc[-1]
                dts.append(td); yrs.append(int(row.year))
                r_with_u.append((side * (exit_eod - entry) - cost) / adr)
                r_fade_u.append((-side * (exit_eod - entry) - cost) / adr)
                # With 0.35 ADR stop
                stp = entry - side * 0.35 * adr
                ex_s = exit_eod
                for j in range(trig_k + 1, len(rm)):
                    if side > 0 and rl[j] <= stp:
                        ex_s = min(ro[j], stp); break
                    if side < 0 and rh[j] >= stp:
                        ex_s = max(ro[j], stp); break
                r_with_s.append((side * (ex_s - entry) - cost) / adr)
            add(score(dts, yrs, np.array(r_with_u), f'Coil<={thr}_WITH_Unstp', 'H2_Coil', sym))
            add(score(dts, yrs, np.array(r_with_s), f'Coil<={thr}_WITH_Stp35', 'H2_Coil', sym))
            add(score(dts, yrs, np.array(r_fade_u), f'Coil<={thr}_FADE_Unstp', 'H2_Coil', sym))

    # H3: NQ vs ES First-Hour Divergence (10:30 -> 15:58)
    nq = data['NQ'][['trade_date', 'year', 'roll', 'adr20', 'mv_1h_r', 'p1h', 'pend']].rename(
        columns={'roll': 'nq_roll', 'adr20': 'nq_adr', 'mv_1h_r': 'nq_1h', 'p1h': 'nq_p1h', 'pend': 'nq_pend'})
    es = data['ES'][['trade_date', 'roll', 'adr20', 'mv_1h_r', 'p1h', 'pend']].rename(
        columns={'roll': 'es_roll', 'adr20': 'es_adr', 'mv_1h_r': 'es_1h', 'p1h': 'es_p1h', 'pend': 'es_pend'})
    m3 = pd.merge(nq, es, on='trade_date')
    m3 = m3[(~m3['nq_roll']) & (~m3['es_roll']) & np.isfinite(m3['nq_1h']) & np.isfinite(m3['es_1h'])].copy()
    m3['diff'] = m3['nq_1h'] - m3['es_1h']
    m3['nq_pm_l'] = (m3['nq_pend'] - m3['nq_p1h'] - COST_PTS['NQ']) / m3['nq_adr']
    m3['nq_pm_s'] = (m3['nq_p1h'] - m3['nq_pend'] - COST_PTS['NQ']) / m3['nq_adr']
    m3['es_pm_l'] = (m3['es_pend'] - m3['es_p1h'] - COST_PTS['ES']) / m3['es_adr']
    m3['es_pm_s'] = (m3['es_p1h'] - m3['es_pend'] - COST_PTS['ES']) / m3['es_adr']
    for thr in (0.25, 0.35):
        sub = m3[m3['diff'].abs() >= thr]
        # Catch-up: buy the laggard; Fade leader: short the leader; Momentum: buy leader; NQ-only trade toward ES
        buy_lag = np.where(sub['diff'] > 0, sub['es_pm_l'], sub['nq_pm_l'])
        buy_lead = np.where(sub['diff'] > 0, sub['nq_pm_l'], sub['es_pm_l'])
        nq_toward_es = np.where(sub['diff'] > 0, sub['nq_pm_s'], sub['nq_pm_l'])
        nq_with_div = np.where(sub['diff'] > 0, sub['nq_pm_l'], sub['nq_pm_s'])
        add(score(sub['trade_date'], sub['year'], buy_lag, f'Div>={thr}_BuyLaggard', 'H3_NQ_ES_Div', 'NQ/ES'))
        add(score(sub['trade_date'], sub['year'], buy_lead, f'Div>={thr}_BuyLeader', 'H3_NQ_ES_Div', 'NQ/ES'))
        add(score(sub['trade_date'], sub['year'], nq_toward_es, f'Div>={thr}_NQ_RevertToES', 'H3_NQ_ES_Div', 'NQ'))
        add(score(sub['trade_date'], sub['year'], nq_with_div, f'Div>={thr}_NQ_FollowDiv', 'H3_NQ_ES_Div', 'NQ'))

    # H4: Intraday ZN (10Y Bond) Morning Shock (09:30-11:00) -> Afternoon NQ & ES (11:00-15:58)
    zn = data['ZN'][['trade_date', 'roll', 'mv_0930_1100_r']].rename(columns={'roll': 'zn_roll', 'mv_0930_1100_r': 'zn_am'})
    for sym in ('NQ', 'ES'):
        g = data[sym][['trade_date', 'year', 'roll', 'adr20', 'p11', 'pend']]
        m4 = pd.merge(g, zn, on='trade_date')
        m4 = m4[(~m4['roll']) & (~m4['zn_roll']) & np.isfinite(m4['zn_am']) & np.isfinite(m4['p11']) & np.isfinite(m4['pend'])].copy()
        cost = COST_PTS[sym]
        for thr in (0.35, 0.50):
            sub = m4[m4['zn_am'].abs() >= thr]
            s = np.sign(sub['zn_am'].to_numpy(float))
            r_with = (s * (sub['pend'] - sub['p11']) - cost) / sub['adr20']
            r_ag = (-s * (sub['pend'] - sub['p11']) - cost) / sub['adr20']
            add(score(sub['trade_date'], sub['year'], r_with.to_numpy(), f'ZN_AM>={thr}_WITH_ZN', 'H4_ZN_Shock', sym))
            add(score(sub['trade_date'], sub['year'], r_ag.to_numpy(), f'ZN_AM>={thr}_AGAINST_ZN', 'H4_ZN_Shock', sym))

    results.sort(key=lambda x: (-int(x['both_h']), -x['t']))
    json.dump(results, open(os.path.join(OUT_DIR, 'scan_results.json'), 'w'), indent=1)
    print(f'Total cells tested (EXPLORE 2016-2025): {len(results)}')
    print('\n=== TOP 20 CELLS (both halves > 0, sorted by t) ===')
    for r in [x for x in results if x['both_h'] and x['t'] >= 1.5][:20]:
        print(f"  {r['fam']:13s} | {r['sym']:5s} | {r['label']:26s} | N={r['n']:4d} | mu={r['mean_r']:+.4f} | t={r['t']:+.2f} | Sh={r['sh']:+.2f} | WR={r['wr']:4.1f}% | H={r['h1']:+.3f}/{r['h2']:+.3f} | yrs={r['yrs']} | ex5={r['ex5']:+.2f}")


if __name__ == '__main__':
    main()
