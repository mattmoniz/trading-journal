#!/usr/bin/env python3
"""EXPLORE-ONLY (2016-09-09..2025-05-16) Anatomy of Gold (GC) Post-COMEX Overnight Long (13:30->Next 08:20 ET).

STRICTLY NEVER touches SEALED (2025-05-17+).
Maps:
  1. Sub-session time-of-day blocks across the 24h Gold clock (13:30->16:58, 18:00->21:00, 21:00->01:00,
     01:00->03:00, 03:00->05:30, 05:30->08:20, plus NY Pit 08:20->13:30 Long & Short)
  2. Clean tradeable windows (13:30->08:20, 18:00->08:20, 18:00->03:00, 13:30->03:00, 13:30->05:30)
  3. Day-of-Week split (Mon, Tue, Wed, Thu, Fri->Mon weekend hold)
  4. 1m Bar-Walk Tail-Risk Stops (unstopped vs 0.50 / 0.75 / 1.00 / 1.50 ADR) on 13:30->08:20 and 18:00->08:20
"""
import json, math, os, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
STAT_DIR = os.path.join(ROOT, 'scratch', 'stat_model')
OUT_DIR = os.path.join(ROOT, 'scratch', 'edge_plan', 'gc_overnight_anatomy')

EXP_A, EXP_B = '2016-09-09', '2025-05-16'
HALF = pd.Timestamp('2021-01-01')
COST_PTS = 0.20


def load_gc_explore():
    path = os.path.join(STAT_DIR, 'stitched_1m_GC.parquet')
    warm_a = (pd.Timestamp(EXP_A) - pd.Timedelta(days=45)).strftime('%Y-%m-%d')
    df = pd.read_parquet(
        path, columns=['open', 'high', 'low', 'close', 'trade_date', 'roll'],
        filters=[('trade_date', '>=', pd.Timestamp(warm_a)), ('trade_date', '<=', pd.Timestamp(EXP_B))],
    )
    assert df['trade_date'].max() <= pd.Timestamp(EXP_B), 'EXPLORE bound violated!'
    ts_ny = df.index.tz_convert('America/New_York')
    et = (ts_ny.hour * 60 + ts_ny.minute).to_numpy(np.int16)
    td = pd.to_datetime(df['trade_date']).to_numpy()
    op = df['open'].to_numpy(float); hi = df['high'].to_numpy(float)
    lo = df['low'].to_numpy(float); roll = df['roll'].fillna(False).to_numpy(bool)

    # NOTE on CME trade_date convention:
    # A CME trade_date D runs from 18:00 ET on calendar day D-1 through 16:59 ET on calendar day D.
    # So for trade_date D:
    #   - et >= 1080 (18:00..23:59) is evening of D-1 (Globex open of trade_date D)
    #   - et < 1020  (00:00..16:59) is morning/afternoon of D (08:20=500, 13:30=810, 16:58=1018)
    # Therefore:
    #   - Afternoon of D: m_810 (13:30 on D) -> m_1015 (16:55 on D)
    #   - Overnight of D->D+1: starts at 13:30 on D (trade_date D), continues into Globex of trade_date D+1
    #     (18:00=1080, 21:00=1260, 01:00=60, 03:00=180, 05:30=330, 08:20=500 on trade_date D+1)!
    uniq_td, inv = np.unique(td, return_inverse=True)
    order = np.argsort(inv, kind='mergesort')
    inv_s = inv[order]
    starts = np.searchsorted(inv_s, np.arange(len(uniq_td)), side='left')
    ends = np.searchsorted(inv_s, np.arange(len(uniq_td)), side='right')

    rows = []
    # Store 1m bar slices per trade_date:
    #   pm_bars[D] = bars on trade_date D with 810 <= et <= 1019 (13:30..16:59)
    #   gbx_bars[D] = bars on trade_date D from 18:00 (et>=1080) through 08:20 (et<=500) in chronological order!
    pm_bars = {}
    gbx_bars = {}
    clocks = (60, 180, 330, 500, 810, 1015, 1080, 1260)

    for i in range(len(uniq_td)):
        sl = order[starts[i]:ends[i]]
        if len(sl) < 60:
            continue
        rm = et[sl]; ro = op[sl]; rh = hi[sl]; rl = lo[sl]
        rec = {'trade_date': uniq_td[i], 'roll': bool(roll[sl].any()),
               'day_rng': float(np.nanmax(rh) - np.nanmin(rl))}
        for c in clocks:
            ix = np.flatnonzero((rm >= c) & (rm <= c + 3))
            rec[f'm_{c}'] = float(ro[ix[0]]) if len(ix) else np.nan
        rows.append(rec)

        td_ts = pd.Timestamp(uniq_td[i])
        m_pm = (rm >= 810) & (rm <= 1019)
        pm_bars[td_ts] = (ro[m_pm], rh[m_pm], rl[m_pm])
        # Chronological overnight inside trade_date D: (et >= 1080) OR (et <= 500); sl is already chronological!
        m_gbx = (rm >= 1080) | (rm <= 500)
        gbx_bars[td_ts] = (ro[m_gbx], rh[m_gbx], rl[m_gbx])

    g = pd.DataFrame(rows).sort_values('trade_date').reset_index(drop=True)
    dt = pd.to_datetime(g['trade_date'])
    g['year'] = dt.dt.year; g['dow'] = dt.dt.dayofweek
    g['adr20'] = g['day_rng'].shift(1).rolling(20, min_periods=15).mean()
    g['next_roll'] = g['roll'].shift(-1).fillna(True).astype(bool)
    g['next_td'] = g['trade_date'].shift(-1)
    for c in (60, 180, 330, 500, 1080, 1260):
        g[f'nxt_{c}'] = g[f'm_{c}'].shift(-1)

    g = g[(g['trade_date'] >= pd.Timestamp(EXP_A)) & (g['trade_date'] <= pd.Timestamp(EXP_B))].reset_index(drop=True)
    ok = g[(~g['roll']) & (~g['next_roll']) & np.isfinite(g['adr20'])].reset_index(drop=True)
    return ok, pm_bars, gbx_bars


def score(df, r_arr, label, extra=None):
    ok = np.isfinite(r_arr)
    x = np.asarray(r_arr[ok], float)
    d = pd.to_datetime(df['trade_date'].to_numpy()[ok])
    yrs = df['year'].to_numpy()[ok]
    n = len(x)
    mu = float(x.mean()); sd = float(x.std(ddof=1))
    t = float(mu / (sd / math.sqrt(n))) if sd > 1e-9 else 0.0
    sh = float(mu / sd * math.sqrt(252.0)) if sd > 1e-9 else 0.0
    wr = float(100.0 * (x > 0).mean())
    cum = np.cumsum(x)
    dd = float(np.max(np.maximum(0.0, np.maximum.accumulate(np.insert(cum, 0, 0.0))[1:] - cum)))
    h1 = float(x[d < HALF].mean()); h2 = float(x[d >= HALF].mean())
    yp = sum(1 for y in set(yrs.tolist()) if x[yrs == y].sum() > 0)
    yn = len(set(yrs.tolist()))
    ex5 = float(x.sum() - np.sort(x)[-5:].sum())
    row = dict(
        label=label, n=n, mean_r=round(mu, 4), sum_r=round(float(x.sum()), 2),
        t=round(t, 2), sh=round(sh, 2), wr=round(wr, 1),
        dd_r=round(dd, 2), min_r=round(float(x.min()), 2),
        h1=round(h1, 4), h2=round(h2, 4), yrs=f'{yp}/{yn}', ex5=round(ex5, 2),
    )
    if extra:
        row.update(extra)
    return row


def walk_stops(ok, pm_bars, gbx_bars, start_mode, stop_adr):
    """Bar-walk 1m overnight hold: start_mode='1330' or '1800', exit=next 08:20."""
    res = []
    stopped = 0
    for row in ok.itertuples():
        td = pd.Timestamp(row.trade_date)
        ntd = pd.Timestamp(row.next_td)
        adr = float(row.adr20)
        entry = float(row.m_810) if start_mode == '1330' else float(row.nxt_1080)
        exit_eod = float(row.nxt_500)
        if not (np.isfinite(entry) and np.isfinite(exit_eod)) or ntd not in gbx_bars:
            res.append(np.nan); continue
        if stop_adr is None:
            res.append((exit_eod - entry - COST_PTS) / adr); continue

        stop_px = entry - stop_adr * adr
        if start_mode == '1330' and td in pm_bars:
            o1, h1, l1 = pm_bars[td]
            o2, h2, l2 = gbx_bars[ntd]
            ro = np.concatenate([o1, o2]); rl = np.concatenate([l1, l2])
        else:
            ro, _, rl = gbx_bars[ntd]

        ex = exit_eod
        hit = False
        for k in range(len(ro)):
            if rl[k] <= stop_px:
                ex = min(ro[k], stop_px)  # gap-safe fill
                hit = True
                break
        if hit:
            stopped += 1
        res.append((ex - entry - COST_PTS) / adr)
    arr = np.array(res, float)
    n_ok = int(np.isfinite(arr).sum())
    return arr, round(100.0 * stopped / max(1, n_ok), 1)


def ptab(title, rows):
    print(f'\n=== {title} ===')
    for r in rows:
        sp = f" | stp={r['stop_pct']:4.1f}%" if 'stop_pct' in r else ''
        print(f"  {r['label']:28s} | N={r['n']:4d} | mu={r['mean_r']:+.4f} | sum={r['sum_r']:+6.2f}R | t={r['t']:+.2f} | Sh={r['sh']:+.2f} | WR={r['wr']:4.1f}% | DD={r['dd_r']:5.2f}R | min={r['min_r']:+.2f}R | H={r['h1']:+.3f}/{r['h2']:+.3f} | yrs={r['yrs']}{sp}")


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    ok, pm_bars, gbx_bars = load_gc_explore()
    adr = ok['adr20'].to_numpy(float)

    # 1. Sub-session blocks across the 24h Gold clock
    blocks = [
        ('13:30->16:55 (NY Post-Settle)', (ok['m_1015'] - ok['m_810'] - COST_PTS) / adr),
        ('16:55->18:00 (Maint Gap)',      (ok['nxt_1080'] - ok['m_1015'] - COST_PTS) / adr),
        ('18:00->21:00 (Early Asia)',     (ok['nxt_1260'] - ok['nxt_1080'] - COST_PTS) / adr),
        ('21:00->01:00 (Shanghai Core)',  (ok['nxt_60'] - ok['nxt_1260'] - COST_PTS) / adr),
        ('01:00->03:00 (Late Asia)',      (ok['nxt_180'] - ok['nxt_60'] - COST_PTS) / adr),
        ('03:00->05:30 (London AM Fix)',  (ok['nxt_330'] - ok['nxt_180'] - COST_PTS) / adr),
        ('05:30->08:20 (London->COMEX)',  (ok['nxt_500'] - ok['nxt_330'] - COST_PTS) / adr),
        ('08:20->13:30 (NY Pit LONG)',    (ok['m_810'] - ok['m_500'] - COST_PTS) / adr),
        ('08:20->13:30 (NY Pit SHORT)',   (ok['m_500'] - ok['m_810'] - COST_PTS) / adr),
    ]
    ptab('1. 24-HOUR GOLD CLOCK BREAKDOWN (EXPLORE 2016-2025)', [score(ok, arr.to_numpy(), lbl) for lbl, arr in blocks])

    # 2. Clean tradeable overnight windows
    wins = [
        ('13:30 -> Next 08:20 (Full)',    (ok['nxt_500'] - ok['m_810'] - COST_PTS) / adr),
        ('18:00 -> Next 08:20 (Globex)',  (ok['nxt_500'] - ok['nxt_1080'] - COST_PTS) / adr),
        ('13:30 -> 03:00 (NY+Asia)',      (ok['nxt_180'] - ok['m_810'] - COST_PTS) / adr),
        ('18:00 -> 03:00 (Asia Only)',    (ok['nxt_180'] - ok['nxt_1080'] - COST_PTS) / adr),
        ('13:30 -> 05:30 (To Lon Fix)',   (ok['nxt_330'] - ok['m_810'] - COST_PTS) / adr),
        ('18:00 -> 05:30 (Gbx->LonFix)',  (ok['nxt_330'] - ok['nxt_1080'] - COST_PTS) / adr),
    ]
    ptab('2. OVERNIGHT SUB-WINDOWS (EXPLORE 2016-2025)', [score(ok, arr.to_numpy(), lbl) for lbl, arr in wins])

    # 3. Day-of-Week breakdown of Full Overnight (13:30 -> Next 08:20)
    full_r = ((ok['nxt_500'] - ok['m_810'] - COST_PTS) / adr).to_numpy()
    dow_rows = []
    for d, nm in [(0, 'Mon 13:30 -> Tue 08:20'), (1, 'Tue 13:30 -> Wed 08:20'), (2, 'Wed 13:30 -> Thu 08:20'),
                  (3, 'Thu 13:30 -> Fri 08:20'), (4, 'Fri 13:30 -> Mon 08:20 (Wknd)')]:
        m = ok['dow'].to_numpy() == d
        dow_rows.append(score(ok[m], full_r[m], nm))
    m_nowk = ok['dow'].to_numpy() != 4
    dow_rows.append(score(ok[m_nowk], full_r[m_nowk], 'Mon-Thu ONLY (No Weekend)'))
    ptab('3. DAY-OF-WEEK SPLIT (13:30 -> Next 08:20, EXPLORE)', dow_rows)

    # 4. 1m Bar-Walk Tail-Risk Stops
    for mode, title in [('1330', '4A. STOPS ON 13:30 -> 08:20 (EXPLORE)'), ('1800', '4B. STOPS ON 18:00 -> 08:20 (EXPLORE)')]:
        s_rows = []
        for stp in (None, 0.50, 0.75, 1.00, 1.50):
            lbl = 'Unstopped' if stp is None else f'Stop {stp:.2f} ADR'
            arr, spct = walk_stops(ok, pm_bars, gbx_bars, mode, stp)
            s_rows.append(score(ok, arr, lbl, extra={'stop_pct': spct}))
        ptab(title, s_rows)


if __name__ == '__main__':
    main()
