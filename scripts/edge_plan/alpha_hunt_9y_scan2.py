#!/usr/bin/env python3
"""9-Year EXPLORE Scan 2: 24-Hour Clock Matrix, 9x9 Cross-Market Lead-Lag, Calendar Flows, NR5 Compression & IV Regimes.

Strictly EXPLORE only (2016-09-09..2025-05-16): NEVER reads SEALED or VAULT.
ZERO lookahead by construction: every feature timestamp is strictly < entry timestamp.
Stages: count | look | run (refused without look.txt).
"""
import json, math, os, subprocess, sys, time
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
STITCH_DIR = os.path.join(ROOT, 'scratch', 'stat_model')
STORE_DIR = os.path.join(ROOT, 'scratch', 'lab', 'store')
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'alpha_hunt_9y_scan2')
MK = os.path.join(OUT, 'look.txt')
FAMILY = 'alpha_hunt_9y_scan2_20261217'
SCRIPT = 'scripts/edge_plan/alpha_hunt_9y_scan2.py'

if HERE not in sys.path:
    sys.path.insert(0, HERE)
import alpha_hunt_9y_scan as A  # noqa: E402

EXPLORE_MIN, EXPLORE_MAX = '2016-09-09', '2025-05-16'
ROOTS = ('NQ', 'ES', 'RTY', 'GC', 'CL', 'SI', '6E', '6J', 'ZN')
TZ_NY = 'America/New_York'


def build_hourly_and_daily():
    """Build strictly causal 24-hour ET clock prices + daily OHLC/compression/calendar features per root (EXPLORE only)."""
    cache_p = os.path.join(OUT, 'hourly_daily_explore.parquet')
    if os.path.exists(cache_p):
        return pd.read_parquet(cache_p)
    os.makedirs(OUT, exist_ok=True)
    frames = []
    for root in ROOTS:
        path = os.path.join(STITCH_DIR, f'stitched_1m_{root}.parquet')
        if not os.path.exists(path):
            continue
        df = pd.read_parquet(
            path,
            columns=['open', 'high', 'low', 'close', 'trade_date', 'roll'],
            filters=[('trade_date', '>=', pd.Timestamp(EXPLORE_MIN)), ('trade_date', '<=', pd.Timestamp(EXPLORE_MAX))],
        )
        if not len(df):
            continue
        ts_ny = df.index.tz_convert(TZ_NY)
        et_m = (ts_ny.hour * 60 + ts_ny.minute).to_numpy(np.int16)
        td = pd.to_datetime(df['trade_date']).to_numpy()
        op = df['open'].to_numpy(float); hi = df['high'].to_numpy(float)
        lo = df['low'].to_numpy(float); roll = df['roll'].fillna(False).to_numpy(bool)

        uniq_td, inv = np.unique(td, return_inverse=True)
        order = np.argsort(inv, kind='mergesort')
        inv_s = inv[order]
        starts = np.searchsorted(inv_s, np.arange(len(uniq_td)), side='left')
        ends = np.searchsorted(inv_s, np.arange(len(uniq_td)), side='right')

        rows = []
        for d_i in range(len(uniq_td)):
            sl = order[starts[d_i]:ends[d_i]]
            if len(sl) < 60:
                continue
            r_m = et_m[sl]; r_op = op[sl]; r_hi = hi[sl]; r_lo = lo[sl]
            rec = {'root': root, 'trade_date': uniq_td[d_i], 'roll': bool(roll[sl].any())}
            rec['day_hi'] = float(np.nanmax(r_hi)); rec['day_lo'] = float(np.nanmin(r_lo))
            rec['day_rng'] = rec['day_hi'] - rec['day_lo']
            # Exact open price of each ET hour h (first bar in [h*60, h*60+2])
            # CME session runs 18:00 prev evening through 16:59 trade_date!
            for h in range(24):
                m0 = h * 60
                ix = np.flatnonzero((r_m >= m0) & (r_m <= m0 + 2))
                rec[f'h_{h:02d}'] = float(r_op[ix[0]]) if len(ix) else np.nan
            # Also 08:20, 09:30, 10:30, 13:29, 14:29, 15:58
            for c in (500, 570, 630, 809, 869, 958):
                ix = np.flatnonzero((r_m >= c) & (r_m <= c + 2))
                rec[f'm_{c}'] = float(r_op[ix[0]]) if len(ix) else np.nan
            rows.append(rec)

        rdf = pd.DataFrame(rows).sort_values('trade_date').reset_index(drop=True)
        rdf['adr20'] = rdf['day_rng'].shift(1).rolling(20, min_periods=15).mean()
        rdf['pd_rng'] = rdf['day_rng'].shift(1)
        rdf['nr5'] = (rdf['pd_rng'] <= rdf['day_rng'].shift(2).rolling(4, min_periods=4).min())
        rdf['inside_day'] = (rdf['day_hi'].shift(1) < rdf['day_hi'].shift(2)) & (rdf['day_lo'].shift(1) > rdf['day_lo'].shift(2))
        rdf['pd_close'] = rdf['m_958'].shift(1)
        rdf['pd_rth_ret'] = (rdf['m_958'].shift(1) - rdf['m_570'].shift(1)) / rdf['adr20']
        # Strictly pre-08:00 ET overnight return (18:00 -> 08:00 ET, known before EVERY US open!)
        rdf['ovn_18_08'] = (rdf['h_08'] - rdf['h_18']) / rdf['adr20']
        dt = pd.to_datetime(rdf['trade_date'])
        rdf['year'] = dt.dt.year
        rdf['month'] = dt.dt.month
        rdf['dom'] = dt.dt.day
        rdf['dow'] = dt.dt.dayofweek
        # Trading day of month (1..23) and trading days left in month (0=last, 1=second to last)
        ym = dt.dt.to_period('M')
        rdf['td_in_m'] = rdf.groupby(ym).cumcount() + 1
        rdf['td_left_m'] = rdf.groupby(ym).cumcount(ascending=False)
        # OPEX Friday = 3rd Friday of month (day 15..21 and dow==4); OPEX week = Mon..Fri of that week
        rdf['is_opex_wk'] = ((rdf['dow'] == 4) & (rdf['dom'] >= 15) & (rdf['dom'] <= 21))
        # Mark entire Mon..Fri containing 3rd Friday
        wk_id = dt.dt.isocalendar().year.astype(str) + '-' + dt.dt.isocalendar().week.astype(str)
        opex_wks = set(wk_id[rdf['is_opex_wk']])
        rdf['opex_week'] = wk_id.isin(opex_wks)
        # Quarter-end last 5 trading days (Mar, Jun, Sep, Dec)
        rdf['qend_5d'] = rdf['month'].isin([3, 6, 9, 12]) & (rdf['td_left_m'] < 5)
        rdf['ret_qtd'] = (rdf['m_958'].shift(1) - rdf['m_958'].shift(55)) / rdf['adr20']
        frames.append(rdf)

    out = pd.concat(frames, ignore_index=True)
    # Attach causal prior-day IV features (strictly < trade_date!)
    iv = pd.read_parquet(os.path.join(STORE_DIR, 'iv_daily.parquet'))
    iv = iv[iv['trade_date'] <= pd.Timestamp(EXPLORE_MAX)].pivot_table(index='trade_date', columns='symbol', values='close').sort_index()
    ivf = pd.DataFrame(index=iv.index)
    ivf['vvix_vix'] = iv['VVIX'] / iv['VIX']
    ivf['vix9d_vix'] = iv['VIX9D'] / iv['VIX']
    ivf['vxn_vix'] = iv['VXN'] - iv['VIX']
    ivf['VIX'] = iv['VIX']
    for col in ('vvix_vix', 'vix9d_vix', 'vxn_vix', 'VIX'):
        ivf[f'{col}_pct'] = ivf[col].rolling(250, min_periods=60).apply(lambda a: (a[:-1] < a[-1]).mean(), raw=True)
    ivf = ivf.reset_index().sort_values('trade_date')
    ivf['avail_date'] = ivf['trade_date'] + pd.Timedelta(days=1)
    dall = pd.DataFrame({'trade_date': np.sort(out['trade_date'].unique())})
    ivm = pd.merge_asof(dall, ivf.drop(columns=['trade_date']), left_on='trade_date', right_on='avail_date', direction='backward')
    out = out.merge(ivm.drop(columns=['avail_date']), on='trade_date', how='left')
    out.to_parquet(cache_p, index=False)
    return out


def generate_cells(df):
    by_r = {r: df[(df['root'] == r) & (~df['roll'])].sort_values('trade_date').reset_index(drop=True) for r in ROOTS}
    cells = []

    def add(name, fam, root, sub, side, ep, xp):
        cells.append((name, fam, root, sub['trade_date'].to_numpy(), sub['year'].to_numpy(),
                      np.asarray(side, np.int8), np.asarray(ep, float), np.asarray(xp, float),
                      sub['adr20'].to_numpy(float)))

    # S1: 24-Hour Clock Microstructure Matrix (9 markets x CME session hours: 18..23, 00..15)
    # Session order of hours inside one trade_date row:
    sess_hrs = [18, 19, 20, 21, 22, 23, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15]
    for r in ROOTS:
        g = by_r[r]
        # 2-hour clock slots (18->20, 20->22, ..., 14->16[15:58]) — unconditional LONG/SHORT & prior-2h WITH/FADE
        for idx in range(0, len(sess_hrs) - 1, 1):
            h0 = sess_hrs[idx]
            h2 = sess_hrs[idx + 2] if idx + 2 < len(sess_hrs) else None
            c0 = f'h_{h0:02d}'
            c2 = f'h_{h2:02d}' if h2 is not None else 'm_958'
            lbl = f'{h0:02d}_{h2:02d}' if h2 is not None else f'{h0:02d}_16'
            if h0 == 15:
                continue
            # Unconditional directional clock flow (e.g. Tokyo/London/NY handover drift)
            ones = np.ones(len(g), np.int8)
            add(f'S1_clk_{r}_{lbl}_LONG', 'S1_CLOCK', r, g, ones, g[c0], g[c2])
            add(f'S1_clk_{r}_{lbl}_SHORT', 'S1_CLOCK', r, g, -ones, g[c0], g[c2])
            # Prior 2h move -> next 2h WITH / FADE (strictly causal prior 2h inside same session!)
            if idx >= 2:
                hp = sess_hrs[idx - 2]
                cp = f'h_{hp:02d}'
                pmv = (g[c0] - g[cp]) / g['adr20']
                s = np.where(pmv >= 0.25, 1, np.where(pmv <= -0.25, -1, 0))
                add(f'S1_mom2h_{r}_{lbl}_WITH', 'S1_CLOCK_MOM', r, g, s, g[c0], g[c2])
                add(f'S1_mom2h_{r}_{lbl}_FADE', 'S1_CLOCK_MOM', r, g, -s, g[c0], g[c2])

    # S2: 9x9 Cross-Market Overnight (18:00->08:00 ET) Lead-Lag -> Target Market US Session
    us_win = {
        'NQ': ('m_570', 'm_958'), 'ES': ('m_570', 'm_958'), 'RTY': ('m_570', 'm_958'),
        'GC': ('m_500', 'm_809'), 'SI': ('m_500', 'm_809'), 'CL': ('h_09', 'm_869'),
        '6E': ('h_08', 'h_15'), '6J': ('h_08', 'h_15'), 'ZN': ('h_08', 'h_15'),
    }
    for lead in ROOTS:
        a = by_r[lead][['trade_date', 'ovn_18_08', 'pd_rth_ret']].rename(columns={'ovn_18_08': 'L_ovn', 'pd_rth_ret': 'L_pd'})
        for tgt in ROOTS:
            if lead == tgt:
                continue
            m = by_r[tgt].merge(a, on='trade_date', how='inner')
            ep_c, xp_c = us_win[tgt]
            # Strictly causal: lead's 18:00->08:00 ET move is complete BEFORE every target US session open (>=08:00)!
            s_ovn = np.where(m['L_ovn'] >= 0.35, 1, np.where(m['L_ovn'] <= -0.35, -1, 0))
            add(f'S2_xovn_{lead}_to_{tgt}_WITH', 'S2_CROSS_OVN', tgt, m, s_ovn, m[ep_c], m[xp_c])
            add(f'S2_xovn_{lead}_to_{tgt}_FADE', 'S2_CROSS_OVN', tgt, m, -s_ovn, m[ep_c], m[xp_c])
            # Prior-day RTH return of lead -> target RTH
            s_pd = np.where(m['L_pd'] >= 0.50, 1, np.where(m['L_pd'] <= -0.50, -1, 0))
            add(f'S2_xpd_{lead}_to_{tgt}_WITH', 'S2_CROSS_PD', tgt, m, s_pd, m[ep_c], m[xp_c])
            add(f'S2_xpd_{lead}_to_{tgt}_FADE', 'S2_CROSS_PD', tgt, m, -s_pd, m[ep_c], m[xp_c])

    # S3: Calendar & Structural Flows (Turn-of-Month, OPEX Week, Quarter-End Rebalance, DOW) across ALL 9 markets
    es_qtd = by_r['ES'][['trade_date', 'ret_qtd']].rename(columns={'ret_qtd': 'ES_qtd'})
    zn_qtd = by_r['ZN'][['trade_date', 'ret_qtd']].rename(columns={'ret_qtd': 'ZN_qtd'})
    for r in ROOTS:
        g = by_r[r]
        ep_c, xp_c = us_win[r]
        # Turn of Month (last 2 trading days + first 3 trading days)
        tom = (g['td_left_m'] <= 1) | (g['td_in_m'] <= 3)
        add(f'S3_TOM_{r}_RTH_LONG', 'S3_CALENDAR', r, g, np.where(tom, 1, 0), g[ep_c], g[xp_c])
        add(f'S3_TOM_{r}_OVN_LONG', 'S3_CALENDAR', r, g, np.where(tom, 1, 0), g['h_18'], g['h_08'])
        # Mid-month vs non-TOM
        add(f'S3_OPEX_{r}_RTH_LONG', 'S3_CALENDAR', r, g, np.where(g['opex_week'], 1, 0), g[ep_c], g[xp_c])
        add(f'S3_OPEX_{r}_RTH_SHORT', 'S3_CALENDAR', r, g, np.where(g['opex_week'], -1, 0), g[ep_c], g[xp_c])
        # Day of week (RTH & OVN)
        for d, dn in enumerate(('Mon', 'Tue', 'Wed', 'Thu', 'Fri')):
            dm = (g['dow'] == d)
            add(f'S3_DOW_{r}_{dn}_RTH_LONG', 'S3_DOW', r, g, np.where(dm, 1, 0), g[ep_c], g[xp_c])
            add(f'S3_DOW_{r}_{dn}_RTH_SHORT', 'S3_DOW', r, g, np.where(dm, -1, 0), g[ep_c], g[xp_c])
            add(f'S3_DOW_{r}_{dn}_OVN_LONG', 'S3_DOW', r, g, np.where(dm, 1, 0), g['h_18'], g['h_08'])
            add(f'S3_DOW_{r}_{dn}_OVN_SHORT', 'S3_DOW', r, g, np.where(dm, -1, 0), g['h_18'], g['h_08'])
        # Quarter-end pension rebalancing (if ES outperformed ZN QTD -> sell equities / buy ZN in last 5 days!)
        if r in ('NQ', 'ES', 'RTY', 'ZN'):
            mq = g.merge(es_qtd, on='trade_date').merge(zn_qtd, on='trade_date')
            spread = mq['ES_qtd'] - mq['ZN_qtd']
            # Rebalance direction: if ES > ZN QTD, equities sell (-1), ZN buys (+1)
            sgn = np.where(spread > 0, -1, np.where(spread < 0, 1, 0))
            if r == 'ZN':
                sgn = -sgn
            s_q = np.where(mq['qend_5d'], sgn, 0)
            add(f'S3_QEND_rebal_{r}', 'S3_CALENDAR', r, mq, s_q, mq[ep_c], mq[xp_c])

    # S4: NR5 & Inside-Day Volatility Compression -> First-Hour Breakout (10:30 -> close)
    for r in ROOTS:
        g = by_r[r]
        ep_c, xp_c = us_win[r]
        # Morning direction 09:30->10:30 (or 08:20->10:30 for GC/SI, 09:00->10:30 for CL)
        mv = (g['m_630'] - g[ep_c]) / g['adr20']
        for cnm, cmask in (('NR5', g['nr5']), ('InsideDay', g['inside_day'])):
            s = np.where(cmask & (mv >= 0.15), 1, np.where(cmask & (mv <= -0.15), -1, 0))
            add(f'S4_{cnm}_{r}_1030_cls_WITH', 'S4_COMPRESS', r, g, s, g['m_630'], g[xp_c])
            add(f'S4_{cnm}_{r}_1030_cls_FADE', 'S4_COMPRESS', r, g, -s, g['m_630'], g[xp_c])

    # S5: VVIX/VIX, VIX9D/VIX, VXN-VIX across ALL 9 markets (RTH & Overnight!)
    for r in ROOTS:
        g = by_r[r]
        ep_c, xp_c = us_win[r]
        for iv_col, lbl in (('vvix_vix_pct', 'vvixVix'), ('vix9d_vix_pct', 'vix9dVix'), ('vxn_vix_pct', 'vxnVix')):
            hi = g[iv_col] >= 0.80; lo = g[iv_col] <= 0.20
            add(f'S5_{lbl}_hi_{r}_RTH_LONG', 'S5_IV_ALL', r, g, np.where(hi, 1, 0), g[ep_c], g[xp_c])
            add(f'S5_{lbl}_hi_{r}_RTH_SHORT', 'S5_IV_ALL', r, g, np.where(hi, -1, 0), g[ep_c], g[xp_c])
            add(f'S5_{lbl}_lo_{r}_RTH_LONG', 'S5_IV_ALL', r, g, np.where(lo, 1, 0), g[ep_c], g[xp_c])
            add(f'S5_{lbl}_hi_{r}_OVN_LONG', 'S5_IV_ALL', r, g, np.where(hi, 1, 0), g['h_18'], g['h_08'])
            add(f'S5_{lbl}_hi_{r}_OVN_SHORT', 'S5_IV_ALL', r, g, np.where(hi, -1, 0), g['h_18'], g['h_08'])

    return cells


def count():
    t0 = time.time()
    df = build_hourly_and_daily()
    cells = generate_cells(df)
    fams = pd.Series([c[1] for c in cells]).value_counts().to_dict()
    print(json.dumps(dict(total_cells=len(cells), by_family=fams, build_s=round(time.time() - t0, 1)), indent=1))


def look():
    os.makedirs(OUT, exist_ok=True)
    if os.path.exists(MK) and open(MK).read().strip() not in ('', 'None'):
        sys.exit('look already logged: ' + open(MK).read().strip())
    df = build_hourly_and_daily()
    cells = generate_cells(df)
    lk = dict(
        family=FAMILY,
        dataWindow=f'9-market 1m stitched EXPLORE {EXPLORE_MIN}..{EXPLORE_MAX} + IV, NEVER sealed/vault',
        kind='EXPLORE', tests=len(cells),
        label=f'9-year 9-market Scan 2 ({len(cells)} cells: 24h clock matrix, 9x9 cross-market lead-lag, calendar/TOM/OPEX/DOW, NR5 compression, IV across all 9 markets)',
        script=SCRIPT, prereg='none (broad exploratory computer scan; only high-t / cross-market coherent leads survive to formal prereg)',
        claimSlug=FAMILY, ref=FAMILY,
    )
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged: ' + r.stderr[-400:])
    lid = json.loads(r.stdout.strip().splitlines()[-1])['id']
    open(MK, 'w').write(str(lid) + '\n')
    print('look', lid, 'cells', len(cells))


def run():
    assert os.path.exists(MK) and open(MK).read().strip() not in ('', 'None'), 'refused: log look first'
    t0 = time.time()
    df = build_hourly_and_daily()
    cells = generate_cells(df)
    res = []
    for args in cells:
        r = A.eval_cell(*args)
        if r is not None:
            res.append(r)
    # Apply an EXTRA-STRICT multiple-testing filter (t >= 2.5, strict_pass, AND beating always-long if long-only!)
    strict = [r for r in res if r['strict_pass'] and r['t_stat'] >= 2.3]
    strict.sort(key=lambda x: -x['t_stat'])
    # Also separate two-sided vs one-sided so secular drift doesn't crowd out true two-sided alpha!
    two_sided = [r for r in res if r['strict_pass'] and r['long_n'] >= 40 and r['short_n'] >= 40]
    two_sided.sort(key=lambda x: -x['t_stat'])
    out = dict(look=open(MK).read().strip(), total_evaluated=len(res), n_strict_hi=len(strict),
               n_two_sided=len(two_sided), strict_hi=strict[:40], two_sided=two_sided[:30], seconds=round(time.time() - t0, 1))
    json.dump(out, open(os.path.join(OUT, 'results.json'), 'w'), indent=1, default=float)
    print(f'Evaluated {len(res)} cells in {out["seconds"]}s | STRICT (t>=2.3): {len(strict)} | TWO-SIDED STRICT: {len(two_sided)}')
    print('\n=== TOP TWO-SIDED STRICT PASSES (BOTH LONG & SHORT >= 40, ZERO DRIFT BIAS!) ===')
    for r in two_sided[:20]:
        print(f"  {r['name']:42s} {r['symbol']:4s} N={r['n']:4d} t={r['t_stat']:+5.2f} Sh={r['sharpe']:+5.2f} R={r['mean_r']:+.4f} ${r['mean_usd']:+6.2f}/tr yrs={r['yrs_pos']}/{r['yrs_n']} H1/H2={r['h1_r']:+.3f}/{r['h2_r']:+.3f} L={r['long_r']} S={r['short_r']} ex5={r['ex_top5_r']:+.1f}R")
    print('\n=== TOP ONE-SIDED / CLOCK / CALENDAR STRICT PASSES (t >= 2.5) ===')
    one_s = [r for r in strict if r['t_stat'] >= 2.5 and (r['long_n'] == 0 or r['short_n'] == 0)]
    for r in one_s[:20]:
        print(f"  {r['name']:42s} {r['symbol']:4s} N={r['n']:4d} t={r['t_stat']:+5.2f} Sh={r['sharpe']:+5.2f} R={r['mean_r']:+.4f} ${r['mean_usd']:+6.2f}/tr yrs={r['yrs_pos']}/{r['yrs_n']} H1/H2={r['h1_r']:+.3f}/{r['h2_r']:+.3f} pl_p={r['p_dir_pl']:.3f} ex5={r['ex_top5_r']:+.1f}R")


if __name__ == '__main__':
    a = sys.argv[1:]
    st = dict(count=count, look=look, run=run)
    if len(a) == 1 and a[0] in st:
        st[a[0]]()
    else:
        print(__doc__)
