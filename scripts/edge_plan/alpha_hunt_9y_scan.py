#!/usr/bin/env python3
"""9-Year EXPLORE Institutional Flow & Cross-Asset Alpha Hunt (2016-09-09..2025-05-16).

Strictly EXPLORE only: NEVER reads SEALED (2025-05-17..2026-06-14) or VAULT (<2016-09-09).
Scans 8 economically distinct, mechanically grounded institutional flow hypotheses across
9 futures markets (NQ, ES, RTY, ZN, 6E, 6J, GC, CL, SI) + VVIX / VXN / VIX9D / VIX +
9 years of 1-minute aggressive order-flow delta (ask_volume - bid_volume).

Every cell is judged after real micro fees + 1 tick/side slippage (contract_specs.json)
against a strict 6-gate 9-year survival bar (net>0, 1st & 2nd half >0, >=65% years >0,
day-blocked 90% CI >0, survives dropping top 5 days, N>=150).

Stages: count (outcome-free) | look (logs research_looks) | run (refused without look.txt).
"""
import json, math, os, subprocess, sys, time
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
STITCH_DIR = os.path.join(ROOT, 'scratch', 'stat_model')
STORE_DIR = os.path.join(ROOT, 'scratch', 'lab', 'store')
SPECS_PATH = os.path.join(ROOT, 'scripts', 'quant', 'contract_specs.json')
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'alpha_hunt_9y')
MK = os.path.join(OUT, 'look.txt')
FAMILY = 'alpha_hunt_9y_institutional_20261217'
SCRIPT = 'scripts/edge_plan/alpha_hunt_9y_scan.py'

EXPLORE_MIN = '2016-09-09'
EXPLORE_MAX = '2025-05-16'
ROOTS = ('NQ', 'ES', 'RTY', 'GC', 'CL', 'SI', '6E', '6J', 'ZN')
TZ_NY = 'America/New_York'
TZ_LON = 'Europe/London'

# Verified micro/tradeable specs (contract_specs.json + Lucid approved micros; SI=SIL $1000/pt, 6J=M6J $12500/pt provisional)
EXTRA_SPECS = {
    'SI': {'symbol': 'SIL', 'usd_per_point': 1000.0, 'tick': 0.005, 'fee_rt': 3.20},
    '6J': {'symbol': 'M6J', 'usd_per_point': 12500.0, 'tick': 0.000001, 'fee_rt': 2.00},
}


def get_spec(root):
    if root in EXTRA_SPECS:
        return dict(root=root, **EXTRA_SPECS[root])
    raw = json.load(open(SPECS_PATH))
    s = raw['roots'][root] if root in raw['roots'] else raw['outside_panel_specs'][root]
    micro, lucid = s['micro'], (s.get('prop_lucid') or {})
    fee = 2.0 * float(lucid['fee_per_side_usd']) if lucid.get('fee_per_side_usd') is not None else 2.0
    return dict(root=root, symbol=micro['symbol'], usd_per_point=float(micro['usd_per_point']),
                tick=float(micro['tick']), fee_rt=round(fee, 2))


def build_daily_snapshots():
    """Extract clean causal intraday clock snapshots & aggressive delta per (root, trade_date) across 9Y EXPLORE."""
    cache_path = os.path.join(OUT, 'daily_snapshots_explore.parquet')
    if os.path.exists(cache_path):
        return pd.read_parquet(cache_path)

    os.makedirs(OUT, exist_ok=True)
    frames = []
    # Clocks in ET minutes:
    # 500=08:20(GC open), 540=09:00(CL open), 570=09:30(RTH open), 600=10:00, 630=10:30, 660=11:00,
    # 690=11:30, 750=12:30, 809=13:29(GC settle), 810=13:30, 869=14:29(CL settle), 870=14:30,
    # 900=15:00, 930=15:30, 945=15:45, 950=15:50, 958=15:58, 959=15:59
    CLOCKS = [500, 540, 570, 600, 630, 660, 690, 750, 809, 810, 869, 870, 900, 930, 945, 950, 958, 959]

    for root in ROOTS:
        path = os.path.join(STITCH_DIR, f'stitched_1m_{root}.parquet')
        if not os.path.exists(path):
            continue
        df = pd.read_parquet(
            path,
            columns=['open', 'high', 'low', 'close', 'volume', 'bid_volume', 'ask_volume', 'trade_date', 'roll'],
            filters=[('trade_date', '>=', pd.Timestamp(EXPLORE_MIN)), ('trade_date', '<=', pd.Timestamp(EXPLORE_MAX))],
        )
        if not len(df):
            continue
        ts_ny = df.index.tz_convert(TZ_NY)
        ts_lon = df.index.tz_convert(TZ_LON)
        et = (ts_ny.hour * 60 + ts_ny.minute).to_numpy(np.int16)
        lon_m = (ts_lon.hour * 60 + ts_lon.minute).to_numpy(np.int16)
        td = pd.to_datetime(df['trade_date']).to_numpy()
        op = df['open'].to_numpy(float)
        hi = df['high'].to_numpy(float)
        lo = df['low'].to_numpy(float)
        cl = df['close'].to_numpy(float)
        vol = df['volume'].to_numpy(float)
        delta = (df['ask_volume'].to_numpy(float) - df['bid_volume'].to_numpy(float))
        roll = df['roll'].fillna(False).to_numpy(bool)

        uniq_td, inv = np.unique(td, return_inverse=True)
        # Group boundaries
        order = np.argsort(inv, kind='mergesort')
        inv_s = inv[order]
        starts = np.searchsorted(inv_s, np.arange(len(uniq_td)), side='left')
        ends = np.searchsorted(inv_s, np.arange(len(uniq_td)), side='right')

        rows = []
        for d_i in range(len(uniq_td)):
            sl = order[starts[d_i]:ends[d_i]]
            if len(sl) < 60:
                continue
            r_et = et[sl]; r_lon = lon_m[sl]
            r_op = op[sl]; r_hi = hi[sl]; r_lo = lo[sl]; r_cl = cl[sl]
            r_vol = vol[sl]; r_del = delta[sl]; r_roll = bool(roll[sl].any())

            rec = {'root': root, 'trade_date': uniq_td[d_i], 'roll': r_roll}
            # Full day high/low for ADR20
            rec['day_rng'] = float(np.nanmax(r_hi) - np.nanmin(r_lo))
            # Globex open (first bar >= 18:00 ET)
            gbx = (r_et >= 1080) | (r_et < 570)
            if gbx.any():
                g_idx = np.flatnonzero(gbx)
                rec['gbx_open'] = float(r_op[g_idx[0]])
                rec['gbx_vol'] = float(r_vol[gbx].sum())
                rec['gbx_delta'] = float(r_del[gbx].sum())
            else:
                rec['gbx_open'] = np.nan; rec['gbx_vol'] = 0.0; rec['gbx_delta'] = 0.0

            # Exact clock prices (open of minute m, or first bar >= m within 3 min)
            for c in CLOCKS:
                ix = np.flatnonzero((r_et >= c) & (r_et <= c + 2))
                rec[f'p_{c}'] = float(r_op[ix[0]]) if len(ix) else np.nan
            # London 16:30 cash close (handles US/UK DST gap cleanly!)
            ix_lon = np.flatnonzero((r_lon >= 990) & (r_lon <= 992) & (r_et >= 600) & (r_et <= 780))
            rec['p_lon1630'] = float(r_op[ix_lon[0]]) if len(ix_lon) else np.nan
            ix_lon2h = np.flatnonzero((r_lon >= 1110) & (r_lon <= 1112) & (r_et >= 720) & (r_et <= 900))
            rec['p_lon1830'] = float(r_op[ix_lon2h[0]]) if len(ix_lon2h) else np.nan

            # Morning aggressive delta (09:30..10:59 ET) & (08:20..10:29 ET for commodities)
            am = (r_et >= 570) & (r_et < 660)
            rec['am_vol'] = float(r_vol[am].sum()) if am.any() else 0.0
            rec['am_delta'] = float(r_del[am].sum()) if am.any() else 0.0
            # Afternoon delta (11:00..14:59)
            mid_d = (r_et >= 660) & (r_et < 900)
            rec['mid_vol'] = float(r_vol[mid_d].sum()) if mid_d.any() else 0.0
            rec['mid_delta'] = float(r_del[mid_d].sum()) if mid_d.any() else 0.0
            # First 30m delta (09:30..09:59)
            f30 = (r_et >= 570) & (r_et < 600)
            rec['f30_vol'] = float(r_vol[f30].sum()) if f30.any() else 0.0
            rec['f30_delta'] = float(r_del[f30].sum()) if f30.any() else 0.0
            # 15:00..15:49 delta
            pre_moc = (r_et >= 900) & (r_et < 950)
            rec['premoc_vol'] = float(r_vol[pre_moc].sum()) if pre_moc.any() else 0.0
            rec['premoc_delta'] = float(r_del[pre_moc].sum()) if pre_moc.any() else 0.0
            rows.append(rec)

        rdf = pd.DataFrame(rows).sort_values('trade_date').reset_index(drop=True)
        # Strictly causal prior-day close & ADR20 (shifted by 1 day!)
        rdf['pd_close'] = rdf['p_959'].shift(1)
        rdf['adr20'] = rdf['day_rng'].shift(1).rolling(20, min_periods=15).mean()
        rdf['dow'] = pd.to_datetime(rdf['trade_date']).dt.dayofweek  # 0=Mon..4=Fri
        rdf['year'] = pd.to_datetime(rdf['trade_date']).dt.year
        # Causal rolling delta imbalance z-scores
        for pfx in ('gbx', 'am', 'f30'):
            imb = rdf[f'{pfx}_delta'] / rdf[f'{pfx}_vol'].replace(0, np.nan)
            rdf[f'{pfx}_imb'] = imb
            rdf[f'{pfx}_imb_z'] = (imb - imb.shift(1).rolling(60, min_periods=20).mean()) / imb.shift(1).rolling(60, min_periods=20).std()
        frames.append(rdf)

    out = pd.concat(frames, ignore_index=True)
    # Attach causal prior-day IV features (VIX, VIX9D, VVIX, VXN — strictly shifted by 1 trading day!)
    iv = pd.read_parquet(os.path.join(STORE_DIR, 'iv_daily.parquet'))
    iv = iv[iv['trade_date'] <= pd.Timestamp(EXPLORE_MAX)].pivot_table(index='trade_date', columns='symbol', values='close').sort_index()
    iv_feat = pd.DataFrame(index=iv.index)
    for col in ('VIX', 'VIX9D', 'VVIX', 'VXN'):
        if col in iv:
            iv_feat[col] = iv[col]
    iv_feat['vix9d_vix'] = iv['VIX9D'] / iv['VIX']
    iv_feat['vvix_vix'] = iv['VVIX'] / iv['VIX']
    iv_feat['vxn_vix'] = iv['VXN'] - iv['VIX']
    # Causal rolling 250d z-scores / percentiles (shifted so known BEFORE trade_date open!)
    for col in ('VIX', 'VVIX', 'vix9d_vix', 'vvix_vix', 'vxn_vix'):
        s = iv_feat[col]
        iv_feat[f'{col}_pct'] = s.rolling(250, min_periods=60).apply(lambda a: (a[:-1] < a[-1]).mean(), raw=True)
    # Shift by 1 trading day (merge_asof backward strictly < trade_date!)
    iv_feat = iv_feat.reset_index().sort_values('trade_date')
    iv_feat['avail_date'] = iv_feat['trade_date'] + pd.Timedelta(days=1)

    dates_all = pd.DataFrame({'trade_date': np.sort(out['trade_date'].unique())})
    iv_m = pd.merge_asof(dates_all, iv_feat.drop(columns=['trade_date']), left_on='trade_date', right_on='avail_date', direction='backward')
    out = out.merge(iv_m.drop(columns=['avail_date']), on='trade_date', how='left')
    out.to_parquet(cache_path, index=False)
    return out


def eval_cell(name, family, root, dates, years, side, entry_px, exit_px, adr, slip_ticks=1.0):
    """Score one strategy cell cleanly after costs with all 6 survival gates + sign-flip placebo."""
    spec = get_spec(root)
    valid = np.isfinite(entry_px) & np.isfinite(exit_px) & np.isfinite(adr) & (adr > 0) & (side != 0)
    if valid.sum() < 40:
        return None
    dates = dates[valid]; years = years[valid]; side = side[valid]
    ep = entry_px[valid]; xp = exit_px[valid]; adr = adr[valid]
    n = int(len(ep))
    upp, tick, fee = spec['usd_per_point'], spec['tick'], spec['fee_rt']
    cost_pts = (fee / upp) + 2.0 * slip_ticks * tick
    stress_pts = cost_pts + 2.0 * tick

    gross_pts = side * (xp - ep)
    net_pts = gross_pts - cost_pts
    net_r = net_pts / adr
    net_usd = net_pts * upp
    stress_r = (gross_pts - stress_pts) / adr

    mean_r = float(net_r.mean())
    sum_r = float(net_r.sum())
    mean_usd = float(net_usd.mean())
    tot_usd = float(net_usd.sum())
    wr = float((net_pts > 0).mean() * 100.0)
    gw = float(net_usd[net_usd > 0].sum())
    gl = float(abs(net_usd[net_usd < 0].sum()))
    pf = round(gw / gl, 2) if gl > 0 else 99.0

    # Annual Sharpe & top-5 jackknife
    dr = pd.Series(net_r).groupby(dates, sort=True).sum()
    nd = int(len(dr))
    sd = float(dr.std(ddof=1)) if nd > 1 else 0.0
    sharpe = round(float(dr.mean() / sd * math.sqrt(252.0)), 2) if sd > 1e-9 else 0.0
    t_stat = round(float(dr.mean() / (sd / math.sqrt(nd))), 2) if (sd > 1e-9 and nd > 5) else 0.0
    ex_top5 = float(sum_r - dr.nlargest(5).sum()) if nd >= 10 else sum_r

    # Year-by-year + 1st/2nd half (2016..2020 vs 2021..2025)
    yr_s = pd.Series(net_r).groupby(years).sum()
    yrs_pos = int((yr_s > 0).sum()); yrs_n = int(len(yr_s))
    h1 = float(net_r[years < 2021].mean()) if (years < 2021).any() else np.nan
    h2 = float(net_r[years >= 2021].mean()) if (years >= 2021).any() else np.nan

    # Long vs Short split
    lm = (side == 1); sm = (side == -1)
    l_r = round(float(net_r[lm].mean()), 4) if lm.any() else None
    s_r = round(float(net_r[sm].mean()), 4) if sm.any() else None

    # Day-blocked bootstrap 90% CI & p-value (500 resamples)
    rng = np.random.default_rng(101)
    d_sum = dr.to_numpy(float)
    d_cnt = pd.Series(net_r).groupby(dates, sort=True).size().to_numpy(float)
    idx = rng.integers(0, nd, size=(600, nd))
    bm = d_sum[idx].sum(axis=1) / np.maximum(d_cnt[idx].sum(axis=1), 1.0)
    ci90 = [round(float(np.quantile(bm, 0.05)), 4), round(float(np.quantile(bm, 0.95)), 4)]
    p_boot = round(float((1 + np.sum(bm <= 0)) / 601.0), 4)

    # Exact-window random-direction placebo (200x): catches drift illusion (e.g. always-long equities!)
    raw_move = (xp - ep)
    r_long = (raw_move - cost_pts) / adr
    r_short = (-raw_move - cost_pts) / adr
    pl_rng = np.random.default_rng(202)
    flips = pl_rng.integers(0, 2, size=(200, n))
    pl_means = np.where(flips == 1, r_long[None, :], r_short[None, :]).mean(axis=1)
    p_dir_pl = round(float((1 + np.sum(pl_means >= mean_r)) / 201.0), 4)
    # Also compute always-long benchmark over the EXACT same days (crucial for equities!)
    long_bench_r = round(float(r_long.mean()), 4)

    strict_pass = bool(
        n >= 150
        and mean_r > 0
        and float(stress_r.mean()) > 0
        and ci90[0] > 0
        and p_boot <= 0.025
        and p_dir_pl <= 0.025
        and np.isfinite(h1) and np.isfinite(h2) and h1 > 0 and h2 > 0
        and yrs_n >= 6 and (yrs_pos / yrs_n) >= 0.65
        and ex_top5 > 0
    )

    return dict(
        name=name, family=family, root=root, symbol=spec['symbol'],
        n=n, days=nd, mean_r=round(mean_r, 4), sum_r=round(sum_r, 2),
        mean_usd=round(mean_usd, 2), tot_usd=round(tot_usd, 0),
        wr=round(wr, 1), pf=pf, sharpe=sharpe, t_stat=t_stat,
        ci90=ci90, p_boot=p_boot, p_dir_pl=p_dir_pl, long_bench_r=long_bench_r,
        h1_r=round(h1, 4) if np.isfinite(h1) else None,
        h2_r=round(h2, 4) if np.isfinite(h2) else None,
        yrs_pos=yrs_pos, yrs_n=yrs_n, ex_top5_r=round(ex_top5, 2),
        stress_r=round(float(stress_r.mean()), 4),
        long_n=int(lm.sum()), long_r=l_r, short_n=int(sm.sum()), short_r=s_r,
        yr_map={str(k): round(float(v), 2) for k, v in yr_s.items()},
        strict_pass=strict_pass,
    )


def generate_cells(df):
    """Build all 8 hypothesis families (outcome-free structure returns cell specs; run evaluates them)."""
    by_r = {r: df[(df['root'] == r) & (~df['roll'])].sort_values('trade_date').reset_index(drop=True) for r in ROOTS}
    cells = []

    def add(name, fam, root, sub, side, ep_col, xp_col):
        cells.append((name, fam, root, sub['trade_date'].to_numpy(), sub['year'].to_numpy(),
                      np.asarray(side, np.int8), sub[ep_col].to_numpy(float), sub[xp_col].to_numpy(float),
                      sub['adr20'].to_numpy(float)))

    # H1: Leveraged ETF Rebalancing into Cash Close (15:00/15:30/15:45/15:50 -> 15:58)
    for r in ('NQ', 'ES', 'RTY'):
        g = by_r[r]
        for ent, nm_w in (('p_900', '1500_1558'), ('p_930', '1530_1558'), ('p_945', '1545_1558'), ('p_950', '1550_1558')):
            day_mv = (g[ent] - g['pd_close']) / g['adr20']
            for thr, tlbl in ((0.0, 'all'), (0.50, 'mv05'), (0.85, 'mv085')):
                s = np.where(day_mv >= thr, 1, np.where(day_mv <= -thr, -1, 0))
                if thr == 0.0:
                    s = np.where(day_mv > 0, 1, np.where(day_mv < 0, -1, 0))
                add(f'H1_lev_etf_{r}_{nm_w}_{tlbl}_WITH', 'H1_LEV_ETF_CLOSE', r, g, s, ent, 'p_958')
                add(f'H1_lev_etf_{r}_{nm_w}_{tlbl}_FADE', 'H1_LEV_ETF_CLOSE', r, g, -s, ent, 'p_958')
            # High VIX / inverted term structure amplifier
            hi_v = (g['vix9d_vix'] >= 1.0) | (g['VIX_pct'] >= 0.67)
            s_hv = np.where(hi_v & (day_mv >= 0.5), 1, np.where(hi_v & (day_mv <= -0.5), -1, 0))
            add(f'H1_lev_etf_{r}_{nm_w}_hiVol_WITH', 'H1_LEV_ETF_CLOSE', r, g, s_hv, ent, 'p_958')

    # H2: Gao-Han-Li-Zhou Intraday Momentum (first 30m return pd_close->10:00 predicts last 30m 15:30->15:58)
    for r in ('NQ', 'ES', 'RTY'):
        g = by_r[r]
        r1 = (g['p_600'] - g['pd_close']) / g['adr20']
        r1_open = (g['p_600'] - g['p_570']) / g['adr20']
        for sig_nm, sig in (('pd2_1000', r1), ('open2_1000', r1_open)):
            for thr, tlbl in ((0.0, 'all'), (0.35, 'big')):
                s = np.where(sig > thr, 1, np.where(sig < -thr, -1, 0))
                add(f'H2_intraday_mom_{r}_{sig_nm}_{tlbl}_WITH', 'H2_INTRADAY_MOM', r, g, s, 'p_930', 'p_958')
                add(f'H2_intraday_mom_{r}_{sig_nm}_{tlbl}_FADE', 'H2_INTRADAY_MOM', r, g, -s, 'p_930', 'p_958')

    # H3: Cross-Asset Intraday Divergence / Catch-Up (RTY vs NQ, ES vs NQ, GC vs SI)
    for lead, lag, c_ent, c_ext, tag in (
        ('NQ', 'RTY', 'p_630', 'p_958', '1030_1558'),
        ('NQ', 'RTY', 'p_690', 'p_958', '1130_1558'),
        ('RTY', 'NQ', 'p_630', 'p_958', '1030_1558'),
        ('ES', 'NQ', 'p_630', 'p_958', '1030_1558'),
        ('NQ', 'ES', 'p_630', 'p_958', '1030_1558'),
        ('GC', 'SI', 'p_630', 'p_809', '1030_1329'),
        ('SI', 'GC', 'p_630', 'p_809', '1030_1329'),
        ('GC', 'SI', 'p_570', 'p_809', '0930_1329'),
    ):
        lcols = list(dict.fromkeys(['trade_date', 'pd_close', c_ent, 'adr20']))
        a = by_r[lead][lcols].rename(columns=lambda c: c if c == 'trade_date' else f'L_{c}')
        m = by_r[lag].merge(a, on='trade_date', how='inner')
        r_lead = (m[f'L_{c_ent}'] - m['L_pd_close']) / m['L_adr20']
        r_lag = (m[c_ent] - m['pd_close']) / m['adr20']
        diff = r_lead - r_lag  # positive => leader outperformed laggard => catch-up = LONG laggard
        for thr, tlbl in ((0.25, 'd25'), (0.45, 'd45')):
            s = np.where(diff >= thr, 1, np.where(diff <= -thr, -1, 0))
            add(f'H3_xdiv_{lead}_to_{lag}_{tag}_{tlbl}_CATCHUP', 'H3_CROSS_DIV', lag, m, s, c_ent, c_ext)
            add(f'H3_xdiv_{lead}_to_{lag}_{tag}_{tlbl}_CONTDIV', 'H3_CROSS_DIV', lag, m, -s, c_ent, c_ext)

    # H4: European Equity Cash Close (16:30 London exact DST-adjusted!) -> next 2h & to US close
    for r in ('NQ', 'ES', 'RTY', '6E', 'GC', 'CL'):
        g = by_r[r]
        am_mv = (g['p_lon1630'] - g['p_570']) / g['adr20']
        on_mv = (g['p_lon1630'] - g['pd_close']) / g['adr20']
        ext_col = 'p_869' if r == 'CL' else ('p_809' if r == 'GC' else 'p_958')
        for snm, mv in (('from0930', am_mv), ('fromPD', on_mv)):
            for thr, tlbl in ((0.25, 'm25'), (0.50, 'm50')):
                s = np.where(mv >= thr, -1, np.where(mv <= -thr, 1, 0))  # FADE morning European flow
                add(f'H4_lonclose_{r}_{snm}_{tlbl}_FADE_2h', 'H4_LON_CLOSE', r, g, s, 'p_lon1630', 'p_lon1830')
                add(f'H4_lonclose_{r}_{snm}_{tlbl}_WITH_2h', 'H4_LON_CLOSE', r, g, -s, 'p_lon1630', 'p_lon1830')
                add(f'H4_lonclose_{r}_{snm}_{tlbl}_FADE_cls', 'H4_LON_CLOSE', r, g, s, 'p_lon1630', ext_col)
                add(f'H4_lonclose_{r}_{snm}_{tlbl}_WITH_cls', 'H4_LON_CLOSE', r, g, -s, 'p_lon1630', ext_col)

    # H5: VVIX / VIX & VXN - VIX Volatility Structure (Untouched IV data!)
    for r in ('NQ', 'ES', 'RTY'):
        g = by_r[r]
        # High VVIX/VIX (tail hedging before crack) vs Low VVIX/VIX
        s_vv_hi = np.where(g['vvix_vix_pct'] >= 0.80, -1, 0)
        s_vv_lo = np.where(g['vvix_vix_pct'] <= 0.20, 1, 0)
        add(f'H5_vvix_hiShort_{r}_RTH', 'H5_IV_STRUCT', r, g, s_vv_hi, 'p_570', 'p_958')
        add(f'H5_vvix_hiLong_{r}_RTH', 'H5_IV_STRUCT', r, g, -s_vv_hi, 'p_570', 'p_958')
        add(f'H5_vvix_loLong_{r}_RTH', 'H5_IV_STRUCT', r, g, s_vv_lo, 'p_570', 'p_958')
        # VXN - VIX spread extreme
        s_vxn_hi = np.where(g['vxn_vix_pct'] >= 0.80, 1, np.where(g['vxn_vix_pct'] <= 0.20, -1, 0))
        add(f'H5_vxn_vix_{r}_RTH_WITH', 'H5_IV_STRUCT', r, g, s_vxn_hi, 'p_570', 'p_958')
        add(f'H5_vxn_vix_{r}_RTH_FADE', 'H5_IV_STRUCT', r, g, -s_vxn_hi, 'p_570', 'p_958')
        # VVIX high -> RTH intraday momentum (10:00 -> 15:58)
        r30 = (g['p_600'] - g['p_570']) / g['adr20']
        s_vvmom = np.where((g['vvix_vix_pct'] >= 0.70) & (r30 > 0.15), 1,
                           np.where((g['vvix_vix_pct'] >= 0.70) & (r30 < -0.15), -1, 0))
        add(f'H5_vvix_amMom_{r}_1000_1558', 'H5_IV_STRUCT', r, g, s_vvmom, 'p_600', 'p_958')

    # H6: Commodity Settlement Clock Mechanics (CL 14:30 NYMEX, GC/SI 13:30 COMEX)
    for r, pit_o, pre_s, set_c, post_e in (
        ('CL', 'p_540', 'p_810', 'p_869', 'p_958'),   # 09:00->13:30 predicts 13:30->14:29 settle & 14:30->15:58 post
        ('GC', 'p_500', 'p_750', 'p_809', 'p_958'),   # 08:20->12:30 predicts 12:30->13:29 settle & 13:30->15:58 post
        ('SI', 'p_500', 'p_750', 'p_809', 'p_958'),
    ):
        g = by_r[r]
        mv_pre = (g[pre_s] - g[pit_o]) / g['adr20']
        mv_set = (g[set_c] - g[pit_o]) / g['adr20']
        for thr, tlbl in ((0.20, 'm20'), (0.45, 'm45')):
            sp = np.where(mv_pre >= thr, 1, np.where(mv_pre <= -thr, -1, 0))
            add(f'H6_settle_{r}_into_{tlbl}_WITH', 'H6_COMMOD_SETTLE', r, g, sp, pre_s, set_c)
            add(f'H6_settle_{r}_into_{tlbl}_FADE', 'H6_COMMOD_SETTLE', r, g, -sp, pre_s, set_c)
            sa = np.where(mv_set >= thr, -1, np.where(mv_set <= -thr, 1, 0))  # post-settle snapback
            post_start = 'p_870' if r == 'CL' else 'p_810'
            add(f'H6_settle_{r}_post_{tlbl}_FADE', 'H6_COMMOD_SETTLE', r, g, sa, post_start, post_e)
            add(f'H6_settle_{r}_post_{tlbl}_WITH', 'H6_COMMOD_SETTLE', r, g, -sa, post_start, post_e)

    # H7: 9-Year Intraday Aggressive Order-Flow Delta Absorption vs Exhaustion (09:30->11:00 -> 11:00->Close)
    for r in ('NQ', 'ES', 'RTY', 'GC', 'CL', 'SI', '6E', '6J', 'ZN'):
        g = by_r[r]
        ext = 'p_869' if r == 'CL' else ('p_809' if r in ('GC', 'SI') else 'p_958')
        am_px = (g['p_660'] - g['p_570']) / g['adr20']
        z_del = g['am_imb_z']
        # Pure high delta imbalance continuation vs fade
        s_del = np.where(z_del >= 1.0, 1, np.where(z_del <= -1.0, -1, 0))
        add(f'H7_amDelta_{r}_1100_cls_WITH', 'H7_AM_DELTA', r, g, s_del, 'p_660', ext)
        add(f'H7_amDelta_{r}_1100_cls_FADE', 'H7_AM_DELTA', r, g, -s_del, 'p_660', ext)
        # Delta vs Price DIVERGENCE (aggressive buyers trapped as price drops, or sellers trapped as price rises!)
        # If delta strongly positive (z>=0.8) but price DOWN (am_px < -0.10): trapped buyers -> SHORT (-1); mirror LONG (+1)
        s_trap = np.where((z_del >= 0.75) & (am_px < -0.10), -1,
                          np.where((z_del <= -0.75) & (am_px > 0.10), 1, 0))
        add(f'H7_amDivTrap_{r}_1100_cls_WITH_PX', 'H7_AM_DELTA', r, g, s_trap, 'p_660', ext)
        add(f'H7_amDivTrap_{r}_1100_cls_WITH_DEL', 'H7_AM_DELTA', r, g, -s_trap, 'p_660', ext)
        # First 30m delta divergence -> 10:00..15:58
        f30_px = (g['p_600'] - g['p_570']) / g['adr20']
        s_f30 = np.where(g['f30_imb_z'] >= 1.0, 1, np.where(g['f30_imb_z'] <= -1.0, -1, 0))
        add(f'H7_f30Delta_{r}_1000_cls_WITH', 'H7_AM_DELTA', r, g, s_f30, 'p_600', ext)
        add(f'H7_f30Delta_{r}_1000_cls_FADE', 'H7_AM_DELTA', r, g, -s_f30, 'p_600', ext)

    # H8: Overnight Move & Overnight Delta -> US Cash Session Across ALL 9 Markets
    for r in ('NQ', 'ES', 'RTY', 'GC', 'CL', 'SI', '6E', '6J', 'ZN'):
        g = by_r[r]
        ent = 'p_540' if r == 'CL' else ('p_500' if r in ('GC', 'SI') else 'p_570')
        ext = 'p_869' if r == 'CL' else ('p_809' if r in ('GC', 'SI') else 'p_958')
        on_mv = (g[ent] - g['pd_close']) / g['adr20']
        for thr, tlbl in ((0.35, 'm35'), (0.60, 'm60')):
            s = np.where(on_mv >= thr, -1, np.where(on_mv <= -thr, 1, 0))  # FADE overnight move
            add(f'H8_ovn_{r}_{tlbl}_FADE', 'H8_OVN_CASH', r, g, s, ent, ext)
            add(f'H8_ovn_{r}_{tlbl}_WITH', 'H8_OVN_CASH', r, g, -s, ent, ext)
        # Overnight delta imbalance -> US cash session
        sd = np.where(g['gbx_imb_z'] >= 1.0, 1, np.where(g['gbx_imb_z'] <= -1.0, -1, 0))
        add(f'H8_ovnDelta_{r}_WITH', 'H8_OVN_CASH', r, g, sd, ent, ext)
        add(f'H8_ovnDelta_{r}_FADE', 'H8_OVN_CASH', r, g, -sd, ent, ext)

    return cells


def count():
    t0 = time.time()
    df = build_daily_snapshots()
    cells = generate_cells(df)
    fams = pd.Series([c[1] for c in cells]).value_counts().to_dict()
    print(json.dumps(dict(
        roots=list(df['root'].unique()),
        date_min=str(df['trade_date'].min().date()),
        date_max=str(df['trade_date'].max().date()),
        total_cells=len(cells), by_family=fams, build_s=round(time.time() - t0, 1),
    ), indent=1))


def look():
    os.makedirs(OUT, exist_ok=True)
    if os.path.exists(MK) and open(MK).read().strip() not in ('', 'None'):
        sys.exit('look already logged: ' + open(MK).read().strip())
    df = build_daily_snapshots()
    cells = generate_cells(df)
    lk = dict(
        family=FAMILY,
        dataWindow=f'9-market 1m stitched EXPLORE {EXPLORE_MIN}..{EXPLORE_MAX} + IV (VVIX/VXN/VIX9D/VIX), NEVER sealed/vault',
        kind='EXPLORE', tests=len(cells),
        label=f'9-year 9-market institutional flow scan ({len(cells)} cells across 8 flow families: LevETF, IntradayMom, CrossDiv, LonClose, IVStruct, CommodSettle, AMDelta, OvnCash)',
        script=SCRIPT, prereg='none (exploratory multi-market scan; any surviving lead gets its own prereg + vault/sealed check)',
        claimSlug=FAMILY, ref=FAMILY,
        notes={'strict_bar': 'N>=150, net>0, stress+1t>0, boot_p<=0.025, dir_placebo_p<=0.025, H1&H2>0, >=65% yrs>0, ex_top5>0'},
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
    df = build_daily_snapshots()
    cells = generate_cells(df)
    results = []
    for args in cells:
        r = eval_cell(*args)
        if r is not None:
            results.append(r)
    results.sort(key=lambda x: (-int(x['strict_pass']), -x['t_stat']))
    passed = [r for r in results if r['strict_pass']]
    # Also track top near-misses (positive both halves, N>=100, t>=1.8)
    near = [r for r in results if (not r['strict_pass']) and r['n'] >= 100 and r['t_stat'] >= 1.8 and (r['h1_r'] or 0) > 0 and (r['h2_r'] or 0) > 0]
    out = dict(look=open(MK).read().strip(), total_evaluated=len(results), n_strict_pass=len(passed),
               strict_passes=passed, near_misses=near[:25], all_top40=results[:40], seconds=round(time.time() - t0, 1))
    json.dump(out, open(os.path.join(OUT, 'results.json'), 'w'), indent=1, default=float)
    print(f'Evaluated {len(results)} cells in {out["seconds"]}s | STRICT PASSES: {len(passed)} | NEAR MISSES: {len(near)}')
    print('\n=== STRICT PASSES ===')
    for r in passed:
        print(f"  {r['name']:46s} {r['symbol']:4s} N={r['n']:4d} t={r['t_stat']:+5.2f} Sh={r['sharpe']:+5.2f} R={r['mean_r']:+.4f} ${r['mean_usd']:+6.2f}/tr tot=${r['tot_usd']:+8.0f} WR={r['wr']:4.1f}% yrs={r['yrs_pos']}/{r['yrs_n']} H1/H2={r['h1_r']:+.3f}/{r['h2_r']:+.3f} pl_p={r['p_dir_pl']:.3f} ex5={r['ex_top5_r']:+.1f}R")
    print('\n=== TOP NEAR MISSES ===')
    for r in near[:15]:
        print(f"  {r['name']:46s} {r['symbol']:4s} N={r['n']:4d} t={r['t_stat']:+5.2f} Sh={r['sharpe']:+5.2f} R={r['mean_r']:+.4f} ${r['mean_usd']:+6.2f}/tr tot=${r['tot_usd']:+8.0f} WR={r['wr']:4.1f}% yrs={r['yrs_pos']}/{r['yrs_n']} H1/H2={r['h1_r']:+.3f}/{r['h2_r']:+.3f} pl_p={r['p_dir_pl']:.3f} ex5={r['ex_top5_r']:+.1f}R")


if __name__ == '__main__':
    a = sys.argv[1:]
    st = dict(count=count, look=look, run=run)
    if len(a) == 1 and a[0] in st:
        st[a[0]]()
    else:
        print(__doc__)
