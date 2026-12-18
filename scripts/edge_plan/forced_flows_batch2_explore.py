#!/usr/bin/env python3
"""EXPLORE-ONLY (2016-09-09..2025-05-16) Forced-Flow Batch 2 Scan.

Zero overlap with Claude's 673-row register. Zero VAULT, zero SEALED.
Tests 6 distinct institutional forced-flow mechanics with 2011-2016 VAULT coverage:
  M1: VIXperation (VIX futures expiration Wednesday SOQ + Tue before / Thu after)
  M2: SqueezeMetrics DIX (Dark Pool Index) institutional accumulation (causal T-1)
  M3: Negative GEX (dealer short gamma) x opening drive / overnight gap continuation vs High-GEX fade
  M4: Mid-month 401(k) payroll inflow (15th of month)
  M5: Quarterly IMM Roll Week (Mar/Jun/Sep/Dec) across NQ/ES/RTY/ZN/6E
  M6: Month-end / Turn-of-month RTY vs NQ relative-performance rebalance
"""
import datetime, json, math, os, subprocess, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
ROLL_DIR = os.path.join(ROOT, 'scratch', 'quant', 'roll')
DIX_PATH = os.path.join(ROOT, 'data', 'external', 'squeezemetrics_DIX.csv')
OUT_DIR = os.path.join(ROOT, 'scratch', 'edge_plan', 'forced_flows_batch2')

EXP_A, EXP_B = '2016-09-09', '2025-05-16'
HALF_CUT = pd.Timestamp('2021-01-01')
COST_PTS = {'NQ': 1.0, 'ES': 0.25, 'RTY': 0.2, 'ZN': 0.015625, '6E': 0.0001}


def vix_expiration_dates(y0=2010, y1=2026):
    """Exact CBOE VIX futures expiration: Wednesday 30 days prior to next month's 3rd Friday."""
    dates = set()
    for y in range(y0, y1 + 1):
        for m in range(1, 13):
            # 3rd Friday of (y, m)
            first = datetime.date(y, m, 1)
            # weekday(): Mon=0..Fri=4
            days_to_fri = (4 - first.weekday()) % 7
            third_fri = first + datetime.timedelta(days=days_to_fri + 14)
            vix_wed = third_fri - datetime.timedelta(days=30)
            dates.add(pd.Timestamp(vix_wed))
    return dates


def load_dix_causal(max_date):
    d = pd.read_csv(DIX_PATH)
    d['date'] = pd.to_datetime(d['date'])
    d = d[d['date'] <= pd.Timestamp(max_date)].sort_values('date').reset_index(drop=True)
    d['dix_pct252'] = d['dix'].rolling(252, min_periods=120).rank(pct=True)
    d['gex_pct252'] = d['gex'].rolling(252, min_periods=120).rank(pct=True)
    d['dix_3d_chg'] = d['dix'] - d['dix'].shift(3)
    d['avail_date'] = d['date'] + pd.Timedelta(days=1)
    return d[['avail_date', 'dix', 'gex', 'dix_pct252', 'gex_pct252', 'dix_3d_chg']]


def load_market(root):
    path = os.path.join(ROLL_DIR, f'stitched_1m_{root}.parquet')
    warm_a = (pd.Timestamp(EXP_A) - pd.Timedelta(days=60)).strftime('%Y-%m-%d')
    df = pd.read_parquet(
        path, columns=['open', 'high', 'low', 'trade_date', 'roll'],
        filters=[('trade_date', '>=', pd.Timestamp(warm_a)), ('trade_date', '<=', pd.Timestamp(EXP_B))],
    )
    assert df['trade_date'].max() <= pd.Timestamp(EXP_B), 'EXPLORE bound violated!'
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
        for c in (570, 600, 660, 958):
            ix = np.flatnonzero((rm >= c) & (rm <= c + 2))
            rec[f'm_{c}'] = float(ro[ix[0]]) if len(ix) else np.nan
        rows.append(rec)

    g = pd.DataFrame(rows).sort_values('trade_date').reset_index(drop=True)
    dt = pd.to_datetime(g['trade_date'])
    g['year'] = dt.dt.year; g['month'] = dt.dt.month; g['dom'] = dt.dt.day; g['dow'] = dt.dt.dayofweek
    g['ym'] = dt.dt.to_period('M')
    g['adr20'] = g['day_rng'].shift(1).rolling(20, min_periods=15).mean()
    g['ret_1d'] = (g['m_958'].shift(1) - g['m_958'].shift(2)) / g['adr20']
    g['gap_r'] = (g['m_570'] - g['m_958'].shift(1)) / g['adr20']
    g['open30_r'] = (g['m_600'] - g['m_570']) / g['adr20']

    # Causal MTD return as of prior close
    g['m_open_ref'] = g.groupby('ym')['m_570'].transform('first')
    g['mtd_ret_prev'] = (g['m_958'].shift(1) - g['m_open_ref'].shift(1)) / g['m_open_ref'].shift(1)

    # Trading day rank from start/end of month (causal using calendar or trading-day index)
    g['td_in_mo'] = g.groupby('ym').cumcount() + 1
    g['td_left_in_mo'] = g.groupby('ym')['trade_date'].transform('count') - g['td_in_mo']  # 0 = last trading day

    cost = COST_PTS[root]
    g['rth_r'] = (g['m_958'] - g['m_570'] - cost) / g['adr20']
    g['rth_r_short'] = (g['m_570'] - g['m_958'] - cost) / g['adr20']
    g['am_r'] = (g['m_660'] - g['m_570'] - cost) / g['adr20']
    g['am_r_short'] = (g['m_570'] - g['m_660'] - cost) / g['adr20']
    g['post30_long'] = (g['m_958'] - g['m_600'] - cost) / g['adr20']
    g['post30_short'] = (g['m_600'] - g['m_958'] - cost) / g['adr20']

    # VIXperation flags
    vix_d = vix_expiration_dates()
    g['is_vixper'] = g['trade_date'].isin(vix_d)
    g['is_vixper_pre'] = g['trade_date'].isin({d - pd.Timedelta(days=1) for d in vix_d})
    g['is_vixper_post'] = g['trade_date'].isin({d + pd.Timedelta(days=1) for d in vix_d})

    # Quarterly IMM roll week: Mon-Thu of 3rd-Friday week in Mar/Jun/Sep/Dec
    is_q_opex = (g['month'].isin([3, 6, 9, 12])) & (g['dow'] == 4) & (g['dom'] >= 15) & (g['dom'] <= 21)
    # 1..4 trading days before quarterly OPEX
    g['is_q_roll_wk'] = (
        is_q_opex.shift(-1).fillna(False) | is_q_opex.shift(-2).fillna(False) |
        is_q_opex.shift(-3).fillna(False) | is_q_opex.shift(-4).fillna(False)
    )
    # Purely calendar-defined IMM roll week (no lookahead): Mar/Jun/Sep/Dec, Mon-Thu, dom 11..20, week of 3rd Fri
    # 3rd Friday is dom 15..21 -> Mon of that week is dom 11..17, Thu is 14..20
    # More exact: find exact 3rd Friday of each (year, month) in {3,6,9,12}
    q_roll_days = set()
    for y in range(2010, 2027):
        for m in (3, 6, 9, 12):
            first = datetime.date(y, m, 1)
            third_fri = first + datetime.timedelta(days=(4 - first.weekday()) % 7 + 14)
            for k in (1, 2, 3, 4):
                q_roll_days.add(pd.Timestamp(third_fri - datetime.timedelta(days=k)))
    g['is_q_roll_wk'] = g['trade_date'].isin(q_roll_days)

    # Mid-month 401k payroll day: first trading day of month with dom >= 15
    g['is_midmo_1st'] = (g['dom'] >= 15) & (g.groupby('ym')['dom'].shift(1).fillna(0) < 15)
    g['is_midmo_2d'] = (g['dom'] >= 15) & (g['dom'] <= 16)

    # Merge causal DIX/GEX
    dix = load_dix_causal(EXP_B)
    g = pd.merge_asof(g.sort_values('trade_date'), dix, left_on='trade_date', right_on='avail_date', direction='backward')

    return g[(g['trade_date'] >= pd.Timestamp(EXP_A)) & (g['trade_date'] <= pd.Timestamp(EXP_B))].reset_index(drop=True)


def score(df, r_vals, label, family, market, bench=0.0):
    ok = np.isfinite(r_vals)
    x = np.asarray(r_vals[ok], float)
    d = pd.to_datetime(df['trade_date'].to_numpy()[ok])
    yrs = df['year'].to_numpy()[ok]
    n = len(x)
    if n < 25:
        return None
    mu = float(x.mean()); sd = float(x.std(ddof=1))
    if sd < 1e-9:
        return None
    t = float(mu / (sd / math.sqrt(n)))
    sh = float(mu / sd * math.sqrt(252.0))
    wr = float(100.0 * (x > 0).mean())
    h1 = float(x[d < HALF_CUT].mean()) if (d < HALF_CUT).any() else np.nan
    h2 = float(x[d >= HALF_CUT].mean()) if (d >= HALF_CUT).any() else np.nan
    yp = sum(1 for y in set(yrs.tolist()) if x[yrs == y].sum() > 0)
    yn = len(set(yrs.tolist()))
    ex5 = float(x.sum() - np.sort(x)[-5:].sum()) if n > 10 else float(x.sum())
    return dict(
        family=family, market=market, label=label, n=n,
        mean_r=round(mu, 4), excess_r=round(mu - bench, 4),
        t=round(t, 2), sh=round(sh, 2), wr=round(wr, 1),
        h1=round(h1, 4), h2=round(h2, 4),
        yrs=f'{yp}/{yn}', ex5=round(ex5, 2),
        both_h=bool(h1 > 0 and h2 > 0),
    )


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    mkt = {r: load_market(r) for r in ('NQ', 'ES', 'RTY', 'ZN', '6E')}
    results = []

    def add(res):
        if res is not None:
            results.append(res)

    # M1: VIXperation (NQ, ES, RTY)
    for r in ('NQ', 'ES', 'RTY'):
        g = mkt[r]
        cl = g[~g['roll']]
        b_rth = float(cl['rth_r'].dropna().mean())
        b_am = float(cl['am_r'].dropna().mean())
        for tag, mask in [('VIXper_Wed', cl['is_vixper']), ('VIXper_TuePre', cl['is_vixper_pre']), ('VIXper_ThuPost', cl['is_vixper_post'])]:
            sub = cl[mask]
            add(score(sub, sub['rth_r'].to_numpy(), f'{tag}_RTH_Long', 'M1_VIXper', r, b_rth))
            add(score(sub, sub['rth_r_short'].to_numpy(), f'{tag}_RTH_Short', 'M1_VIXper', r, -b_rth))
            add(score(sub, sub['am_r'].to_numpy(), f'{tag}_AM_Long', 'M1_VIXper', r, b_am))
            add(score(sub, sub['am_r_short'].to_numpy(), f'{tag}_AM_Short', 'M1_VIXper', r, -b_am))

    # M2: DIX (Dark Pool Index) institutional accumulation (NQ, ES, RTY)
    for r in ('NQ', 'ES', 'RTY'):
        g = mkt[r]; cl = g[~g['roll']]
        b_rth = float(cl['rth_r'].dropna().mean())
        b_am = float(cl['am_r'].dropna().mean())
        for tag, mask, col, b in [
            ('DIX>=0.45_RTH_Long', cl['dix'] >= 0.45, 'rth_r', b_rth),
            ('DIX>=0.45_AM_Long', cl['dix'] >= 0.45, 'am_r', b_am),
            ('DIX_p85_RTH_Long', cl['dix_pct252'] >= 0.85, 'rth_r', b_rth),
            ('DIX_p85+RedDay_RTH_Long', (cl['dix_pct252'] >= 0.85) & (cl['ret_1d'] < 0), 'rth_r', b_rth),
            ('DIX>=0.45+RedDay_RTH_Long', (cl['dix'] >= 0.45) & (cl['ret_1d'] < 0), 'rth_r', b_rth),
            ('DIX_3dSurge_RTH_Long', cl['dix_3d_chg'] >= 0.04, 'rth_r', b_rth),
            ('DIX_p15_RTH_Short', cl['dix_pct252'] <= 0.15, 'rth_r_short', -b_rth),
        ]:
            sub = cl[mask]
            add(score(sub, sub[col].to_numpy(), tag, 'M2_DIX', r, b))

    # M3: Negative GEX x Opening Drive / Overnight Gap Continuation vs High GEX Fade (NQ, ES, RTY)
    for r in ('NQ', 'ES', 'RTY'):
        g = mkt[r]; cl = g[~g['roll']]
        cost = COST_PTS[r]
        # Opening drive 09:30->10:00 >= 0.15 ADR
        drv = cl[cl['open30_r'].abs() >= 0.15].copy()
        s_drv = np.sign(drv['open30_r'].to_numpy(float))
        drv['with_r'] = (s_drv * (drv['m_958'] - drv['m_600']) - cost) / drv['adr20']
        drv['fade_r'] = (-s_drv * (drv['m_958'] - drv['m_600']) - cost) / drv['adr20']
        for tag, m, col in [
            ('GEX<0_Open30_WITH', drv['gex'] < 0, 'with_r'),
            ('GEX_p20_Open30_WITH', drv['gex_pct252'] <= 0.20, 'with_r'),
            ('GEX_p80_Open30_FADE', drv['gex_pct252'] >= 0.80, 'fade_r'),
        ]:
            sub = drv[m]
            add(score(sub, sub[col].to_numpy(), tag, 'M3_GEX_Drive', r, 0.0))

        # Overnight gap >= 0.20 ADR -> 09:30->15:58
        gp = cl[cl['gap_r'].abs() >= 0.20].copy()
        s_gp = np.sign(gp['gap_r'].to_numpy(float))
        gp['with_r'] = (s_gp * (gp['m_958'] - gp['m_570']) - cost) / gp['adr20']
        gp['fade_r'] = (-s_gp * (gp['m_958'] - gp['m_570']) - cost) / gp['adr20']
        for tag, m, col in [
            ('GEX<0_Gap20_WITH', gp['gex'] < 0, 'with_r'),
            ('GEX_p20_Gap20_WITH', gp['gex_pct252'] <= 0.20, 'with_r'),
            ('GEX_p80_Gap20_FADE', gp['gex_pct252'] >= 0.80, 'fade_r'),
        ]:
            sub = gp[m]
            add(score(sub, sub[col].to_numpy(), tag, 'M3_GEX_Gap', r, 0.0))

    # M4: Mid-Month 401(k) Payroll Inflow (15th of month)
    for r in ('NQ', 'ES', 'RTY'):
        g = mkt[r]; cl = g[~g['roll']]
        b_rth = float(cl['rth_r'].dropna().mean())
        b_am = float(cl['am_r'].dropna().mean())
        for tag, mask in [('MidMo_1stDay', cl['is_midmo_1st']), ('MidMo_15_16', cl['is_midmo_2d'])]:
            sub = cl[mask]
            add(score(sub, sub['rth_r'].to_numpy(), f'{tag}_RTH_Long', 'M4_401k_MidMo', r, b_rth))
            add(score(sub, sub['am_r'].to_numpy(), f'{tag}_AM_Long', 'M4_401k_MidMo', r, b_am))

    # M5: Quarterly IMM Roll Week (Mar/Jun/Sep/Dec) across NQ, ES, RTY, ZN, 6E
    for r in ('NQ', 'ES', 'RTY', 'ZN', '6E'):
        g = mkt[r]; cl = g[~g['roll']]
        b_rth = float(cl['rth_r'].dropna().mean())
        sub = cl[cl['is_q_roll_wk']]
        add(score(sub, sub['rth_r'].to_numpy(), 'Q_IMM_RollWk_RTH_Long', 'M5_IMM_Roll', r, b_rth))
        add(score(sub, sub['rth_r_short'].to_numpy(), 'Q_IMM_RollWk_RTH_Short', 'M5_IMM_Roll', r, -b_rth))

    # M6: Month-End / Start-of-Month RTY vs NQ Relative-Performance Rebalance
    nq = mkt['NQ'][['trade_date', 'mtd_ret_prev', 'rth_r', 'rth_r_short', 'roll', 'year', 'td_in_mo', 'td_left_in_mo']].rename(
        columns={'mtd_ret_prev': 'nq_mtd', 'rth_r': 'nq_long', 'rth_r_short': 'nq_short', 'roll': 'nq_roll'})
    rty = mkt['RTY'][['trade_date', 'mtd_ret_prev', 'rth_r', 'rth_r_short', 'roll']].rename(
        columns={'mtd_ret_prev': 'rty_mtd', 'rth_r': 'rty_long', 'rth_r_short': 'rty_short', 'roll': 'rty_roll'})
    m6 = pd.merge(nq, rty, on='trade_date', how='inner')
    m6 = m6[(~m6['nq_roll']) & (~m6['rty_roll'])].copy()
    m6['spread_mtd'] = m6['nq_mtd'] - m6['rty_mtd']  # >0 means NQ beat RTY MTD
    for win_tag, wmask in [('Last3d_Mo', m6['td_left_in_mo'] <= 2), ('First2d_Mo', m6['td_in_mo'] <= 2)]:
        sub = m6[wmask & np.isfinite(m6['spread_mtd'])].copy()
        # Buy the MTD laggard (rebalance) vs Buy the MTD winner (window dressing)
        lag_r = np.where(sub['spread_mtd'] > 0, sub['rty_long'], sub['nq_long'])
        win_r = np.where(sub['spread_mtd'] > 0, sub['nq_long'], sub['rty_long'])
        big = sub[sub['spread_mtd'].abs() >= 0.025]
        lag_big = np.where(big['spread_mtd'] > 0, big['rty_long'], big['nq_long'])
        win_big = np.where(big['spread_mtd'] > 0, big['nq_long'], big['rty_long'])
        add(score(sub, lag_r, f'{win_tag}_BuyLaggard', 'M6_RTY_NQ_Rebal', 'NQ/RTY', 0.015))
        add(score(sub, win_r, f'{win_tag}_BuyWinner', 'M6_RTY_NQ_Rebal', 'NQ/RTY', 0.015))
        add(score(big, lag_big, f'{win_tag}_Spread>=2.5%_BuyLaggard', 'M6_RTY_NQ_Rebal', 'NQ/RTY', 0.015))
        add(score(big, win_big, f'{win_tag}_Spread>=2.5%_BuyWinner', 'M6_RTY_NQ_Rebal', 'NQ/RTY', 0.015))

    results.sort(key=lambda x: (-int(x['both_h']), -x['t']))
    json.dump(results, open(os.path.join(OUT_DIR, 'scan_results.json'), 'w'), indent=1)
    print(f'Total cells tested (EXPLORE 2016-2025): {len(results)}')
    print('\n=== TOP 20 CELLS (both halves > 0, sorted by t) ===')
    for row in [x for x in results if x['both_h'] and x['t'] >= 1.5][:20]:
        print(f"  {row['family']:15s} | {row['market']:6s} | {row['label']:32s} | N={row['n']:4d} | mu={row['mean_r']:+.4f} (ex={row['excess_r']:+.4f}) | t={row['t']:+.2f} | WR={row['wr']:4.1f}% | H={row['h1']:+.3f}/{row['h2']:+.3f} | yrs={row['yrs']} | ex5={row['ex5']:+.2f}")


if __name__ == '__main__':
    main()
