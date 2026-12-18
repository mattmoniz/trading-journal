#!/usr/bin/env python3
"""EXPLORE-ONLY (2016-09-09..2025-05-16) Anatomy Study of Post-OPEX Monday (NQ & ES).

Strictly NEVER touches VAULT (2010-2016) or SEALED (2025-2026).
Tests 4 clean mechanical levers:
  1. Causal Regime Gates (50d MA, 20d MA, OPEX-week sign, VIX<20, GEX>0, Overnight gap sign)
  2. Intraday Hour-by-Hour Curve (Overnight, 09:30-10:30, 10:30-12:00, 12:00-14:00, 14:00-15:58)
  3. 1m Bar-Walk Tail-Risk Stops (unstopped vs 0.35 / 0.50 / 0.75 / 1.00 ADR)
  4. Instrument Comparison (NQ vs ES vs 50/50 NQ+ES blend)
"""
import json, math, os, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
ROLL_DIR = os.path.join(ROOT, 'scratch', 'quant', 'roll')
STORE_DIR = os.path.join(ROOT, 'scratch', 'lab', 'store')
DIX_PATH = os.path.join(ROOT, 'data', 'external', 'squeezemetrics_DIX.csv')
OUT_DIR = os.path.join(ROOT, 'scratch', 'edge_plan', 'post_opex_anatomy')

EXP_A, EXP_B = '2016-09-09', '2025-05-16'
HALF = pd.Timestamp('2021-01-01')
COST_PTS = {'NQ': 1.0, 'ES': 0.25}


def load_context():
    iv = pd.read_parquet(os.path.join(STORE_DIR, 'iv_daily.parquet'))
    vix = iv[(iv['symbol'] == 'VIX') & (iv['trade_date'] <= pd.Timestamp(EXP_B))].sort_values('trade_date').copy()
    vix['avail_date'] = vix['trade_date'] + pd.Timedelta(days=1)
    vix = vix[['avail_date', 'close']].rename(columns={'close': 'vix_prev'})

    dix = pd.read_csv(DIX_PATH)
    dix['date'] = pd.to_datetime(dix['date'])
    dix = dix[dix['date'] <= pd.Timestamp(EXP_B)].sort_values('date').copy()
    dix['avail_date'] = dix['date'] + pd.Timedelta(days=1)
    dix = dix[['avail_date', 'gex', 'dix']]
    return vix, dix


def load_instrument(root, vix, dix):
    path = os.path.join(ROLL_DIR, f'stitched_1m_{root}.parquet')
    warm_a = (pd.Timestamp(EXP_A) - pd.Timedelta(days=100)).strftime('%Y-%m-%d')
    df = pd.read_parquet(
        path, columns=['open', 'high', 'low', 'close', 'trade_date', 'roll'],
        filters=[('trade_date', '>=', pd.Timestamp(warm_a)), ('trade_date', '<=', pd.Timestamp(EXP_B))],
    )
    assert df['trade_date'].max() <= pd.Timestamp(EXP_B), 'EXPLORE bound violated!'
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

    rows = []
    bars_by_date = {}
    for i in range(len(uniq_td)):
        sl = order[starts[i]:ends[i]]
        if len(sl) < 60:
            continue
        rm = et[sl]; ro = op[sl]; rh = hi[sl]; rl = lo[sl]; rc = cl[sl]
        rec = {'trade_date': uniq_td[i], 'roll': bool(roll[sl].any()),
               'day_rng': float(np.nanmax(rh) - np.nanmin(rl))}
        for c in (570, 630, 660, 720, 840, 958):
            ix = np.flatnonzero((rm >= c) & (rm <= c + 2))
            rec[f'm_{c}'] = float(ro[ix[0]]) if len(ix) else np.nan
        rows.append(rec)
        # Keep RTH 1m bars for bar-walk stop test
        rth_mask = (rm >= 570) & (rm <= 958)
        bars_by_date[pd.Timestamp(uniq_td[i])] = (rm[rth_mask], ro[rth_mask], rh[rth_mask], rl[rth_mask], rc[rth_mask])

    g = pd.DataFrame(rows).sort_values('trade_date').reset_index(drop=True)
    dt = pd.to_datetime(g['trade_date'])
    g['year'] = dt.dt.year; g['dom'] = dt.dt.day; g['dow'] = dt.dt.dayofweek
    g['adr20'] = g['day_rng'].shift(1).rolling(20, min_periods=15).mean()
    g['ma20'] = g['m_958'].shift(1).rolling(20, min_periods=15).mean()
    g['ma50'] = g['m_958'].shift(1).rolling(50, min_periods=40).mean()
    g['above_ma20'] = g['m_958'].shift(1) > g['ma20']
    g['above_ma50'] = g['m_958'].shift(1) > g['ma50']
    g['opex_wk_ret'] = g['m_958'].shift(1) - g['m_958'].shift(6)  # prior 5 trading days (OPEX week)
    g['gap_r'] = (g['m_570'] - g['m_958'].shift(1)) / g['adr20']
    g['ovn_r'] = (g['m_570'] - g['m_958'].shift(1) - COST_PTS[root]) / g['adr20']

    is_opex_fri = (g['dow'] == 4) & (g['dom'] >= 15) & (g['dom'] <= 21)
    g['trig'] = (~g['roll']) & is_opex_fri.shift(1).fillna(False).astype(bool) & np.isfinite(g['adr20'])

    g = pd.merge_asof(g.sort_values('trade_date'), vix, left_on='trade_date', right_on='avail_date', direction='backward')
    g = pd.merge_asof(g.sort_values('trade_date'), dix, left_on='trade_date', right_on='avail_date', direction='backward', suffixes=('', '_dix'))

    cost = COST_PTS[root]
    g['rth_r'] = (g['m_958'] - g['m_570'] - cost) / g['adr20']
    g['full_ovn_rth_r'] = (g['m_958'] - g['m_958'].shift(1) - cost) / g['adr20']
    g['s_0930_1030'] = (g['m_630'] - g['m_570'] - cost) / g['adr20']
    g['s_0930_1100'] = (g['m_660'] - g['m_570'] - cost) / g['adr20']
    g['s_0930_1200'] = (g['m_720'] - g['m_570'] - cost) / g['adr20']
    g['s_0930_1400'] = (g['m_840'] - g['m_570'] - cost) / g['adr20']
    g['s_1030_1200'] = (g['m_720'] - g['m_630'] - cost) / g['adr20']
    g['s_1200_1400'] = (g['m_840'] - g['m_720'] - cost) / g['adr20']
    g['s_1400_1558'] = (g['m_958'] - g['m_840'] - cost) / g['adr20']

    g = g[(g['trade_date'] >= pd.Timestamp(EXP_A)) & (g['trade_date'] <= pd.Timestamp(EXP_B))].reset_index(drop=True)
    return g[g['trig']].reset_index(drop=True), bars_by_date


def stats(df, r_arr, label=''):
    ok = np.isfinite(r_arr)
    x = np.asarray(r_arr[ok], float)
    d = pd.to_datetime(df['trade_date'].to_numpy()[ok])
    yrs = df['year'].to_numpy()[ok]
    n = len(x)
    if n < 5:
        return dict(label=label, n=n)
    mu = float(x.mean()); sd = float(x.std(ddof=1))
    t = float(mu / (sd / math.sqrt(n))) if sd > 1e-9 else 0.0
    sh = float(mu / sd * math.sqrt(12.0)) if sd > 1e-9 else 0.0  # annualized ~12 trades/yr
    wr = float(100.0 * (x > 0).mean())
    cum = np.cumsum(x)
    dd = float(np.max(np.maximum(0.0, np.maximum.accumulate(np.insert(cum, 0, 0.0))[1:] - cum)))
    h1 = float(x[d < HALF].mean()) if (d < HALF).any() else np.nan
    h2 = float(x[d >= HALF].mean()) if (d >= HALF).any() else np.nan
    yp = sum(1 for y in set(yrs.tolist()) if x[yrs == y].sum() > 0)
    yn = len(set(yrs.tolist()))
    return dict(
        label=label, n=n, mean_r=round(mu, 4), sum_r=round(float(x.sum()), 2),
        t=round(t, 2), ann_sh=round(sh, 2), wr=round(wr, 1),
        max_dd_r=round(dd, 2), worst_r=round(float(x.min()), 2),
        h1=round(h1, 3), h2=round(h2, 3), yrs=f'{yp}/{yn}',
    )


def run_stop_walk(sub, bars_by_date, root, stop_adr=None, tgt_adr=None):
    cost = COST_PTS[root]
    res = []
    stopped = 0
    for row in sub.itertuples():
        td = pd.Timestamp(row.trade_date)
        adr = float(row.adr20)
        entry = float(row.m_570)
        if not np.isfinite(entry) or td not in bars_by_date:
            res.append(np.nan); continue
        rm, ro, rh, rl, rc = bars_by_date[td]
        if len(rm) == 0:
            res.append(np.nan); continue
        stop_px = entry - stop_adr * adr if stop_adr is not None else -1e18
        tgt_px = entry + tgt_adr * adr if tgt_adr is not None else 1e18
        exit_px = float(row.m_958)
        hit_stop = False
        for k in range(len(rm)):
            # Pessimistic order: check stop first
            if rl[k] <= stop_px:
                exit_px = min(ro[k], stop_px)
                hit_stop = True
                break
            if rh[k] >= tgt_px:
                exit_px = max(ro[k], tgt_px)
                break
        if hit_stop:
            stopped += 1
        res.append((exit_px - entry - cost) / adr)
    return np.array(res, float), stopped


def ptab(title, rows):
    print(f'\n=== {title} ===')
    for r in rows:
        if 'mean_r' not in r:
            print(f"  {r['label']:28s} | N={r['n']}")
            continue
        extra = f" | stop%={r['stop_pct']:4.1f}%" if 'stop_pct' in r else ''
        print(f"  {r['label']:28s} | N={r['n']:2d} | mu={r['mean_r']:+.4f} | sum={r['sum_r']:+5.2f}R | t={r['t']:+.2f} | annSh={r['ann_sh']:+.2f} | WR={r['wr']:4.1f}% | DD={r['max_dd_r']:4.2f}R | min={r['worst_r']:+.2f}R | H={r['h1']:+.3f}/{r['h2']:+.3f} | yrs={r['yrs']}{extra}")


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    vix, dix = load_context()
    nq, nq_bars = load_instrument('NQ', vix, dix)
    es, es_bars = load_instrument('ES', vix, dix)

    # 1. Regime gates on NQ & ES
    for sym, sub in [('NQ', nq), ('ES', es)]:
        reg_rows = [
            stats(sub, sub['rth_r'].to_numpy(), 'ALL Post-OPEX Mon'),
            stats(sub[sub['above_ma50']], sub[sub['above_ma50']]['rth_r'].to_numpy(), 'Above 50d MA'),
            stats(sub[~sub['above_ma50']], sub[~sub['above_ma50']]['rth_r'].to_numpy(), 'Below 50d MA'),
            stats(sub[sub['above_ma20']], sub[sub['above_ma20']]['rth_r'].to_numpy(), 'Above 20d MA'),
            stats(sub[~sub['above_ma20']], sub[~sub['above_ma20']]['rth_r'].to_numpy(), 'Below 20d MA'),
            stats(sub[sub['opex_wk_ret'] > 0], sub[sub['opex_wk_ret'] > 0]['rth_r'].to_numpy(), 'OPEX-Week UP'),
            stats(sub[sub['opex_wk_ret'] <= 0], sub[sub['opex_wk_ret'] <= 0]['rth_r'].to_numpy(), 'OPEX-Week DN'),
            stats(sub[sub['vix_prev'] < 20], sub[sub['vix_prev'] < 20]['rth_r'].to_numpy(), 'VIX < 20'),
            stats(sub[sub['vix_prev'] >= 20], sub[sub['vix_prev'] >= 20]['rth_r'].to_numpy(), 'VIX >= 20'),
            stats(sub[sub['gex'] > 0], sub[sub['gex'] > 0]['rth_r'].to_numpy(), 'GEX > 0 (Long Gamma)'),
            stats(sub[sub['gex'] <= 0], sub[sub['gex'] <= 0]['rth_r'].to_numpy(), 'GEX <= 0 (Short Gamma)'),
            stats(sub[sub['gap_r'] > 0], sub[sub['gap_r'] > 0]['rth_r'].to_numpy(), 'Overnight Gap UP'),
            stats(sub[sub['gap_r'] <= 0], sub[sub['gap_r'] <= 0]['rth_r'].to_numpy(), 'Overnight Gap DN'),
        ]
        ptab(f'LEVER 1 — REGIME GATES ({sym}, EXPLORE 2016-2025)', reg_rows)

    # 2. Intraday timing curve
    for sym, sub in [('NQ', nq), ('ES', es)]:
        t_rows = [
            stats(sub, sub['ovn_r'].to_numpy(), 'Overnight (Fri 15:58->09:30)'),
            stats(sub, sub['full_ovn_rth_r'].to_numpy(), 'Full (Fri 15:58->Mon 15:58)'),
            stats(sub, sub['s_0930_1030'].to_numpy(), '09:30 -> 10:30'),
            stats(sub, sub['s_1030_1200'].to_numpy(), '10:30 -> 12:00'),
            stats(sub, sub['s_1200_1400'].to_numpy(), '12:00 -> 14:00'),
            stats(sub, sub['s_1400_1558'].to_numpy(), '14:00 -> 15:58'),
            stats(sub, sub['s_0930_1100'].to_numpy(), 'Cumul 09:30 -> 11:00'),
            stats(sub, sub['s_0930_1200'].to_numpy(), 'Cumul 09:30 -> 12:00'),
            stats(sub, sub['s_0930_1400'].to_numpy(), 'Cumul 09:30 -> 14:00'),
            stats(sub, sub['rth_r'].to_numpy(), 'Cumul 09:30 -> 15:58'),
        ]
        ptab(f'LEVER 2 — INTRADAY TIMING ({sym}, EXPLORE 2016-2025)', t_rows)

    # 3. Tail-risk stops (1m bar walk)
    for sym, sub, bars in [('NQ', nq, nq_bars), ('ES', es, es_bars)]:
        s_rows = []
        for label, stp, tgt in [
            ('Unstopped (09:30->15:58)', None, None),
            ('Stop 0.35 ADR', 0.35, None),
            ('Stop 0.50 ADR', 0.50, None),
            ('Stop 0.75 ADR', 0.75, None),
            ('Stop 1.00 ADR', 1.00, None),
            ('Stop 0.50 + Target 1.00 ADR', 0.50, 1.00),
            ('Stop 0.75 + Target 1.00 ADR', 0.75, 1.00),
        ]:
            arr, cnt = run_stop_walk(sub, bars, sym, stp, tgt)
            row = stats(sub, arr, label)
            row['stop_pct'] = round(100.0 * cnt / max(1, row['n']), 1)
            s_rows.append(row)
        ptab(f'LEVER 3 — 1m BAR-WALK STOPS ({sym}, EXPLORE 2016-2025)', s_rows)

    # 4. Instrument comparison: NQ vs ES vs 50/50 blend on common dates
    m = pd.merge(nq[['trade_date', 'year', 'rth_r']], es[['trade_date', 'rth_r']], on='trade_date', suffixes=('_nq', '_es'))
    m['blend'] = 0.5 * (m['rth_r_nq'] + m['rth_r_es'])
    ptab('LEVER 4 — INSTRUMENT COMPARISON (Common Post-OPEX Mondays, EXPLORE)', [
        stats(m, m['rth_r_nq'].to_numpy(), 'NQ only (09:30->15:58)'),
        stats(m, m['rth_r_es'].to_numpy(), 'ES only (09:30->15:58)'),
        stats(m, m['blend'].to_numpy(), '50/50 NQ + ES Blend'),
    ])


if __name__ == '__main__':
    main()
