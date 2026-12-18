#!/usr/bin/env python3
"""EXPLORE-ONLY (2016-09-09..2025-05-16) Settlement & Cross-Session Forced-Flow Scan.

Strictly NEVER touches VAULT (2010-2016) or SEALED (2025-2026).
Tests 5 untouched institutional settlement / cross-session mechanics across 9 markets:
  S1: CL NYMEX 14:30 Settlement (14:00->14:28, 14:30->16:00, 14:30->Next 09:00; uncond + WITH/FADE day)
  S2: GC & SI COMEX 13:30 Settlement (13:00->13:28, 13:30->16:00, 13:30->Next 08:20; uncond + WITH/FADE day)
  S3: ZN 15:00 Bond Index Mark & Month-End Duration Extension (last 1-3 trading days of month Long ZN;
      14:30->15:00 pre-mark; 15:00->Next 08:20 overnight sovereign bid)
  S4: Overnight Follow-Through / Fade (16:00->Next 09:30) after Big RTH Days (|ret| >= 0.75 ADR) across NQ/ES/ZN/6E/6J/GC/CL
  S5: FX (6E & 6J) Cross-Session Flows (NY Close 16:00 -> London Open 03:00; London 03:00 -> NY 08:20; uncond + WITH/FADE prior NY)
"""
import json, math, os, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
ROLL_DIR = os.path.join(ROOT, 'scratch', 'quant', 'roll')
STAT_DIR = os.path.join(ROOT, 'scratch', 'stat_model')
OUT_DIR = os.path.join(ROOT, 'scratch', 'edge_plan', 'settlement_flows')

EXP_A, EXP_B = '2016-09-09', '2025-05-16'
HALF = pd.Timestamp('2021-01-01')
COST_PTS = {
    'NQ': 1.0, 'ES': 0.25, 'RTY': 0.2, 'ZN': 0.015625,
    '6E': 0.0001, '6J': 0.000001, 'GC': 0.2, 'CL': 0.02, 'SI': 0.01,
}


def parquet_path(sym):
    p = os.path.join(ROLL_DIR, f'stitched_1m_{sym}.parquet')
    return p if os.path.exists(p) else os.path.join(STAT_DIR, f'stitched_1m_{sym}.parquet')


def load_clocks(sym, clocks):
    path = parquet_path(sym)
    warm_a = (pd.Timestamp(EXP_A) - pd.Timedelta(days=45)).strftime('%Y-%m-%d')
    df = pd.read_parquet(
        path, columns=['open', 'high', 'low', 'trade_date', 'roll'],
        filters=[('trade_date', '>=', pd.Timestamp(warm_a)), ('trade_date', '<=', pd.Timestamp(EXP_B))],
    )
    assert df['trade_date'].max() <= pd.Timestamp(EXP_B)
    ts_ny = df.index.tz_convert('America/New_York')
    et = (ts_ny.hour * 60 + ts_ny.minute).to_numpy(np.int16)
    td = pd.to_datetime(df['trade_date']).to_numpy()
    op = df['open'].to_numpy(float); hi = df['high'].to_numpy(float)
    lo = df['low'].to_numpy(float); roll = df['roll'].fillna(False).to_numpy(bool)

    uniq_td, inv = np.unique(td, return_inverse=True)
    order = np.argsort(inv, kind='mergesort')
    inv_s = inv[order]
    starts = np.searchsorted(inv_s, np.arange(len(uniq_td)), side='left')
    ends = np.searchsorted(inv_s, np.arange(len(uniq_td)), side='right')

    rows = []
    for i in range(len(uniq_td)):
        sl = order[starts[i]:ends[i]]
        if len(sl) < 60:
            continue
        rm = et[sl]; ro = op[sl]; rh = hi[sl]; rl = lo[sl]
        rec = {'trade_date': uniq_td[i], 'roll': bool(roll[sl].any()),
               'day_rng': float(np.nanmax(rh) - np.nanmin(rl))}
        for c in clocks:
            ix = np.flatnonzero((rm >= c) & (rm <= c + 2))
            rec[f'm_{c}'] = float(ro[ix[0]]) if len(ix) else np.nan
        rows.append(rec)

    g = pd.DataFrame(rows).sort_values('trade_date').reset_index(drop=True)
    dt = pd.to_datetime(g['trade_date'])
    g['year'] = dt.dt.year; g['ym'] = dt.dt.to_period('M')
    g['adr20'] = g['day_rng'].shift(1).rolling(20, min_periods=15).mean()
    g['td_in_mo'] = g.groupby('ym').cumcount() + 1
    g['td_left_in_mo'] = g.groupby('ym')['trade_date'].transform('count') - g['td_in_mo']
    # Causal next-day non-roll check for overnight holds
    g['next_roll'] = g['roll'].shift(-1).fillna(True).astype(bool)
    return g


def filt_exp(g):
    return g[(g['trade_date'] >= pd.Timestamp(EXP_A)) & (g['trade_date'] <= pd.Timestamp(EXP_B))].reset_index(drop=True)


def score(df, r_vals, label, fam, sym):
    ok = np.isfinite(r_vals)
    x = np.asarray(r_vals[ok], float)
    d = pd.to_datetime(df['trade_date'].to_numpy()[ok])
    yrs = df['year'].to_numpy()[ok]
    n = len(x)
    if n < 40:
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

    # S1: CL NYMEX 14:30 Settlement (540=09:00, 840=14:00, 868=14:28, 870=14:30, 960=16:00)
    cl = load_clocks('CL', (540, 840, 868, 870, 960))
    cl['next_540'] = cl['m_540'].shift(-1)
    cl = filt_exp(cl)
    c = COST_PTS['CL']
    ok = cl[~cl['roll'] & np.isfinite(cl['adr20'])].copy()
    ok['day_s'] = np.sign(ok['m_840'] - ok['m_540'])
    add(score(ok, ((ok['m_868'] - ok['m_840'] - c) / ok['adr20']).to_numpy(), 'PreSettle_1400_1428_Long', 'S1_CL_Settle', 'CL'))
    add(score(ok, ((ok['m_840'] - ok['m_868'] - c) / ok['adr20']).to_numpy(), 'PreSettle_1400_1428_Short', 'S1_CL_Settle', 'CL'))
    add(score(ok, ((ok['day_s'] * (ok['m_868'] - ok['m_840']) - c) / ok['adr20']).to_numpy(), 'PreSettle_1400_1428_WITH', 'S1_CL_Settle', 'CL'))
    add(score(ok, ((-ok['day_s'] * (ok['m_868'] - ok['m_840']) - c) / ok['adr20']).to_numpy(), 'PreSettle_1400_1428_FADE', 'S1_CL_Settle', 'CL'))
    add(score(ok, ((ok['m_960'] - ok['m_870'] - c) / ok['adr20']).to_numpy(), 'PostSettle_1430_1600_Long', 'S1_CL_Settle', 'CL'))
    add(score(ok, ((-ok['day_s'] * (ok['m_960'] - ok['m_870']) - c) / ok['adr20']).to_numpy(), 'PostSettle_1430_1600_FADE', 'S1_CL_Settle', 'CL'))
    ok_n = ok[~ok['next_roll']]
    add(score(ok_n, ((ok_n['next_540'] - ok_n['m_870'] - c) / ok_n['adr20']).to_numpy(), 'Ovn_1430_Next0900_Long', 'S1_CL_Settle', 'CL'))
    add(score(ok_n, ((ok_n['m_870'] - ok_n['next_540'] - c) / ok_n['adr20']).to_numpy(), 'Ovn_1430_Next0900_Short', 'S1_CL_Settle', 'CL'))

    # S2: GC & SI COMEX 13:30 Settlement (500=08:20, 780=13:00, 808=13:28, 810=13:30, 960=16:00)
    for sym in ('GC', 'SI'):
        g = load_clocks(sym, (500, 780, 808, 810, 960))
        g['next_500'] = g['m_500'].shift(-1)
        g = filt_exp(g)
        c = COST_PTS[sym]
        ok = g[~g['roll'] & np.isfinite(g['adr20'])].copy()
        ok['day_s'] = np.sign(ok['m_780'] - ok['m_500'])
        add(score(ok, ((ok['m_808'] - ok['m_780'] - c) / ok['adr20']).to_numpy(), 'PreSettle_1300_1328_Long', 'S2_COMEX_Settle', sym))
        add(score(ok, ((ok['m_780'] - ok['m_808'] - c) / ok['adr20']).to_numpy(), 'PreSettle_1300_1328_Short', 'S2_COMEX_Settle', sym))
        add(score(ok, ((ok['day_s'] * (ok['m_808'] - ok['m_780']) - c) / ok['adr20']).to_numpy(), 'PreSettle_1300_1328_WITH', 'S2_COMEX_Settle', sym))
        add(score(ok, ((ok['m_960'] - ok['m_810'] - c) / ok['adr20']).to_numpy(), 'PostSettle_1330_1600_Long', 'S2_COMEX_Settle', sym))
        add(score(ok, ((ok['m_810'] - ok['m_960'] - c) / ok['adr20']).to_numpy(), 'PostSettle_1330_1600_Short', 'S2_COMEX_Settle', sym))
        ok_n = ok[~ok['next_roll']]
        add(score(ok_n, ((ok_n['next_500'] - ok_n['m_810'] - c) / ok_n['adr20']).to_numpy(), 'Ovn_1330_Next0820_Long', 'S2_COMEX_Settle', sym))
        add(score(ok_n, ((ok_n['m_810'] - ok_n['next_500'] - c) / ok_n['adr20']).to_numpy(), 'Ovn_1330_Next0820_Short', 'S2_COMEX_Settle', sym))

    # S3: ZN 15:00 Bond Index Mark & Month-End Duration Extension (500=08:20, 840=14:00, 870=14:30, 900=15:00)
    zn = load_clocks('ZN', (500, 840, 870, 900))
    zn['next_500'] = zn['m_500'].shift(-1)
    zn = filt_exp(zn)
    c = COST_PTS['ZN']
    ok = zn[~zn['roll'] & np.isfinite(zn['adr20'])].copy()
    ok['day_s'] = np.sign(ok['m_870'] - ok['m_500'])
    add(score(ok, ((ok['m_900'] - ok['m_870'] - c) / ok['adr20']).to_numpy(), 'PreMark_1430_1500_Long', 'S3_ZN_Bond', 'ZN'))
    add(score(ok, ((ok['m_870'] - ok['m_900'] - c) / ok['adr20']).to_numpy(), 'PreMark_1430_1500_Short', 'S3_ZN_Bond', 'ZN'))
    add(score(ok, ((ok['day_s'] * (ok['m_900'] - ok['m_870']) - c) / ok['adr20']).to_numpy(), 'PreMark_1430_1500_WITH', 'S3_ZN_Bond', 'ZN'))
    ok_n = ok[~ok['next_roll']]
    add(score(ok_n, ((ok_n['next_500'] - ok_n['m_900'] - c) / ok_n['adr20']).to_numpy(), 'Ovn_1500_Next0820_Long', 'S3_ZN_Bond', 'ZN'))
    add(score(ok_n, ((ok_n['m_900'] - ok_n['next_500'] - c) / ok_n['adr20']).to_numpy(), 'Ovn_1500_Next0820_Short', 'S3_ZN_Bond', 'ZN'))
    # Month-end duration extension: last 1, 2, 3 trading days of month Long ZN
    for k in (1, 2, 3):
        me = ok[ok['td_left_in_mo'] < k]
        add(score(me, ((me['m_900'] - me['m_500'] - c) / me['adr20']).to_numpy(), f'MoEnd_Last{k}d_0820_1500_Long', 'S3_ZN_MoEnd', 'ZN'))
        add(score(me, ((me['m_900'] - me['m_840'] - c) / me['adr20']).to_numpy(), f'MoEnd_Last{k}d_1400_1500_Long', 'S3_ZN_MoEnd', 'ZN'))

    # S4: Overnight Follow-Through / Fade (15:58 -> Next 09:30) after Big RTH Days (|ret| >= 0.70 ADR)
    for sym in ('NQ', 'ES', 'RTY', 'ZN', '6E', '6J', 'GC', 'CL'):
        g = load_clocks(sym, (570, 958))
        g['next_570'] = g['m_570'].shift(-1)
        g['rth_mv'] = (g['m_958'] - g['m_570']) / g['adr20']
        g = filt_exp(g)
        c = COST_PTS[sym]
        ok = g[(~g['roll']) & (~g['next_roll']) & np.isfinite(g['adr20']) & np.isfinite(g['rth_mv'])].copy()
        # Unconditional overnight drift
        add(score(ok, ((ok['next_570'] - ok['m_958'] - c) / ok['adr20']).to_numpy(), 'Ovn_1558_0930_Long', 'S4_Ovn', sym))
        add(score(ok, ((ok['m_958'] - ok['next_570'] - c) / ok['adr20']).to_numpy(), 'Ovn_1558_0930_Short', 'S4_Ovn', sym))
        # Big RTH day -> overnight WITH vs FADE
        big = ok[ok['rth_mv'].abs() >= 0.70]
        sb = np.sign(big['rth_mv'].to_numpy(float))
        add(score(big, ((sb * (big['next_570'] - big['m_958']) - c) / big['adr20']).to_numpy(), 'BigRTH>=0.7_Ovn_WITH', 'S4_Ovn', sym))
        add(score(big, ((-sb * (big['next_570'] - big['m_958']) - c) / big['adr20']).to_numpy(), 'BigRTH>=0.7_Ovn_FADE', 'S4_Ovn', sym))

    # S5: FX (6E, 6J) Cross-Session Flows (180=03:00 London Open, 500=08:20 NY Open, 960=16:00 NY Close)
    for sym in ('6E', '6J'):
        g = load_clocks(sym, (180, 500, 960))
        g['next_180'] = g['m_180'].shift(-1)
        g['ny_s'] = np.sign(g['m_960'] - g['m_500'])
        g['prev_ny_s'] = g['ny_s'].shift(1)
        g = filt_exp(g)
        c = COST_PTS[sym]
        ok = g[~g['roll'] & np.isfinite(g['adr20'])].copy()
        ok_n = ok[~ok['next_roll']]
        add(score(ok_n, ((ok_n['next_180'] - ok_n['m_960'] - c) / ok_n['adr20']).to_numpy(), 'NYClose1600_Lon0300_Long', 'S5_FX_Sess', sym))
        add(score(ok_n, ((ok_n['m_960'] - ok_n['next_180'] - c) / ok_n['adr20']).to_numpy(), 'NYClose1600_Lon0300_Short', 'S5_FX_Sess', sym))
        add(score(ok_n, ((ok_n['ny_s'] * (ok_n['next_180'] - ok_n['m_960']) - c) / ok_n['adr20']).to_numpy(), 'NYClose1600_Lon0300_WITH_NY', 'S5_FX_Sess', sym))
        add(score(ok_n, ((-ok_n['ny_s'] * (ok_n['next_180'] - ok_n['m_960']) - c) / ok_n['adr20']).to_numpy(), 'NYClose1600_Lon0300_FADE_NY', 'S5_FX_Sess', sym))
        add(score(ok, ((ok['m_500'] - ok['m_180'] - c) / ok['adr20']).to_numpy(), 'Lon0300_NY0820_Long', 'S5_FX_Sess', sym))
        add(score(ok, ((ok['m_180'] - ok['m_500'] - c) / ok['adr20']).to_numpy(), 'Lon0300_NY0820_Short', 'S5_FX_Sess', sym))
        add(score(ok, ((-ok['prev_ny_s'] * (ok['m_500'] - ok['m_180']) - c) / ok['adr20']).to_numpy(), 'Lon0300_NY0820_FADE_PrevNY', 'S5_FX_Sess', sym))

    results.sort(key=lambda x: (-int(x['both_h']), -x['t']))
    json.dump(results, open(os.path.join(OUT_DIR, 'scan_results.json'), 'w'), indent=1)
    print(f'Total cells tested (EXPLORE 2016-2025): {len(results)}')
    print('\n=== TOP 20 CELLS (both halves > 0, sorted by t) ===')
    for r in [x for x in results if x['both_h'] and x['t'] >= 1.5][:20]:
        print(f"  {r['fam']:15s} | {r['sym']:3s} | {r['label']:28s} | N={r['n']:4d} | mu={r['mean_r']:+.4f} | t={r['t']:+.2f} | Sh={r['sh']:+.2f} | WR={r['wr']:4.1f}% | H={r['h1']:+.3f}/{r['h2']:+.3f} | yrs={r['yrs']} | ex5={r['ex5']:+.2f}")


if __name__ == '__main__':
    main()
