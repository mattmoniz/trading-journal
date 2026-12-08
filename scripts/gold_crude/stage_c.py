"""Gold / crude oil stage C (DISCOVERY 2011-03-01..2018-12-31, described only).
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/stage_c.py <selftest|run>"""
from datetime import datetime
import json, os, sys
from zoneinfo import ZoneInfo
import numpy as np, pandas as pd

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(REPO, 'scripts', 'gold_crude'))
sys.path.insert(0, os.path.join(REPO, 'scripts', 'quant'))
import stage_ab, validate  # noqa: E402

D0, D1, D_REP = pd.Timestamp('2010-12-01'), pd.Timestamp('2018-12-31'), pd.Timestamp('2011-03-01')
OUT = f'{REPO}/reports/gold_crude_stage_c_2026-12-08'
LON, NY = ZoneInfo('Europe/London'), ZoneInfo('America/New_York')
HALVES = [('2011-03..2018-12', pd.Timestamp('2011-03-01'), pd.Timestamp('2018-12-31')),
          ('2011-03..2014-12', pd.Timestamp('2011-03-01'), pd.Timestamp('2014-12-31')),
          ('2015-01..2018-12', pd.Timestamp('2015-01-01'), pd.Timestamp('2018-12-31'))]
C2_BLOCKS = {
    'GC': [('all', 0, 1380), ('asia', 0, stage_ab.off(3, 0)), ('europe', stage_ab.off(3, 0), stage_ab.off(8, 20)),
           ('pit', stage_ab.off(8, 20), stage_ab.off(13, 30)), ('after', stage_ab.off(13, 30), 1380)],
    'CL': [('all', 0, 1380), ('asia', 0, stage_ab.off(3, 0)), ('europe', stage_ab.off(3, 0), stage_ab.off(8, 20)),
           ('pit', stage_ab.off(9, 0), stage_ab.off(14, 30)), ('after', stage_ab.off(14, 30), 1380)],
}


def load_bars(root):
    cols = ['open', 'high', 'low', 'close', 'volume', 'bid_volume', 'ask_volume', 'trade_date']
    d = pd.read_parquet(f'{stage_ab.SC}/stitched_1m_{root}.parquet', columns=cols,
                        filters=[('trade_date', '>=', D0), ('trade_date', '<=', D1)])
    print(root, 'bars', len(d), 'min', d.trade_date.min().date(), 'max', d.trade_date.max().date(), flush=True)
    assert d.trade_date.max() <= D1
    return d


def build_grid(dates, of, o, h, l, c, v, bv, av):
    """Build (U, 1380) arrays per usable date: carry-forward P, first open O0, H, L, V, BV, AV, and ADR20."""
    udates = np.sort(np.unique(dates))
    u_idx, U = np.searchsorted(udates, dates), len(udates)
    P, H, L = np.full((U, 1380), np.nan), np.full((U, 1380), np.nan), np.full((U, 1380), np.nan)
    V, BV, AV, O0 = np.zeros((U, 1380)), np.zeros((U, 1380)), np.zeros((U, 1380)), np.full(U, np.nan)
    m = (of >= 0) & (of < 1380)
    ui, oi = u_idx[m], of[m]
    P[ui, oi], H[ui, oi], L[ui, oi] = c[m], h[m], l[m]
    V[ui, oi], BV[ui, oi], AV[ui, oi] = v[m], bv[m], av[m]
    m0 = m & (of == 0)
    O0[u_idx[m0]] = o[m0]
    P = pd.DataFrame(P).ffill(axis=1).to_numpy()
    adr20 = pd.Series(np.nanmax(H, axis=1) - np.nanmin(L, axis=1)).rolling(20).mean().shift(1).to_numpy()
    return dict(dates=pd.DatetimeIndex(udates), P=P, O0=O0, H=H, L=L, V=V, BV=BV, AV=AV, adr20=adr20)


def win_move(g, a, b, u_mask=None):
    idx = slice(None) if u_mask is None else u_mask
    return g['P'][idx, b - 1] - (g['O0'][idx] if a == 0 else g['P'][idx, a - 1])


def win_range(g, a, b, u_mask=None):
    idx = slice(None) if u_mask is None else u_mask
    hs, ls = g['H'][idx, a:b], g['L'][idx, a:b]
    has = np.any(~np.isnan(hs), axis=1)
    out = np.zeros(hs.shape[0])
    if has.any():
        out[has] = np.nanmax(hs[has], axis=1) - np.nanmin(ls[has], axis=1)
    return out


def ci90(x):
    if len(x) < 10:
        return [float('nan'), float('nan')]
    try:
        return validate.block_ci(x, level=0.90)
    except Exception:
        return [float('nan'), float('nan')]


def summarize_trades(x_usd, u_idx, dates, sp):
    """Summarize pair/event P&L across full period and halves; block_ci on per-date means."""
    rows = {}
    for pname, t0, t1 in HALVES:
        m = (dates[u_idx] >= t0) & (dates[u_idx] <= t1)
        xv, uv = x_usd[m], u_idx[m]
        if len(xv) == 0:
            rows[pname] = dict(pairs=0, dates=0, mean_usd=np.nan, net_usd=[np.nan] * 3, share_pos=np.nan, ci90=[np.nan, np.nan])
            continue
        dm = pd.Series(xv).groupby(uv, sort=True).mean().to_numpy()
        mu = float(np.mean(xv))
        rows[pname] = dict(pairs=int(len(xv)), dates=int(len(dm)), mean_usd=mu,
                           net_usd=[mu - c for c in sp['levels']], share_pos=float(np.mean(xv > 0)), ci90=ci90(dm))
    return rows


def run_c1(root, g):
    dates, rep = g['dates'], g['dates'] >= D_REP
    of_m = dates >= pd.Timestamp('2012-01-01' if root == 'GC' else '2013-01-01')
    tot_v, rows = float(g['V'][rep].sum()), []
    for s in range(46):
        a, b = s * 30, (s + 1) * 30
        hm = (18 * 60 + a) % 1440
        rng_sh = win_range(g, a, b, rep) / g['adr20'][rep]
        mv_sh = win_move(g, a, b, rep) / g['adr20'][rep]
        ok = ~np.isnan(mv_sh)
        av_s, bv_s = float(g['AV'][of_m, a:b].sum()), float(g['BV'][of_m, a:b].sum())
        imb = (av_s - bv_s) / (av_s + bv_s) if (av_s + bv_s) > 0 else np.nan
        ci = ci90(mv_sh[ok])
        rows.append(dict(slot=s, slot_et=f'{hm // 60:02d}:{hm % 60:02d}', n_rng=int(rep.sum()),
                         n_mv=int(ok.sum()), med_rng_adr=float(np.nanmedian(rng_sh)),
                         vol_share=float(g['V'][rep, a:b].sum() / tot_v), ask_minus_bid_share=imb,
                         mean_mv_adr=float(np.mean(mv_sh[ok])), ci90_lo=ci[0], ci90_hi=ci[1]))
    return rows


def top_third_mask(abs_mv):
    """True where |move| >= 2/3 quantile of prior 60 usable dates (>=40 valid)."""
    U, K = abs_mv.shape
    out = np.zeros((U, K), dtype=bool)
    for u in range(40, U):
        w = abs_mv[max(0, u - 60):u]
        ok = (np.sum(~np.isnan(w), axis=0) >= 40) & ~np.isnan(abs_mv[u])
        if ok.any():
            out[u, ok] = abs_mv[u, ok] >= np.nanquantile(w[:, ok], 2.0 / 3.0, axis=0)
    return out


def run_c2(root, g, sp):
    dates, rep, rows = g['dates'], g['dates'] >= D_REP, []
    for tf in (5, 15, 30, 60, 240):
        K = 1380 // tf
        mv = np.column_stack([win_move(g, i * tf, (i + 1) * tf) for i in range(K)])
        top3 = top_third_mask(np.abs(mv))
        for sc_name, s0, s1 in ([('all', 0, 1380)] if tf == 240 else C2_BLOCKS[root]):
            valid_i = [i for i in range(K - 1) if i * tf >= s0 and (i + 2) * tf <= s1]
            for tbl_name, use_top3 in (('all', False), ('top_third', True)):
                xs, us, zeros = [], [], {p[0]: 0 for p in HALVES}
                for i in valid_i:
                    mb = rep & ~np.isnan(mv[:, i]) & ~np.isnan(mv[:, i + 1]) & (top3[:, i] if use_top3 else True)
                    z = mb & (mv[:, i] == 0)
                    for pname, t0, t1 in HALVES:
                        zeros[pname] += int((z & (dates >= t0) & (dates <= t1)).sum())
                    nz = mb & (mv[:, i] != 0)
                    if nz.any():
                        xs.append(np.sign(mv[nz, i]) * mv[nz, i + 1] * sp['usd'])
                        us.append(np.flatnonzero(nz))
                x_all = np.concatenate(xs) if xs else np.array([])
                u_all = np.concatenate(us) if us else np.array([], dtype=int)
                order = np.argsort(u_all, kind='stable')
                summ = summarize_trades(x_all[order], u_all[order], dates, sp)
                for pname, _, _ in HALVES:
                    s = summ[pname]
                    rows.append(dict(table=tbl_name, tf=tf, scope=sc_name, period=pname, pairs=s['pairs'],
                                     zero_skipped=zeros[pname], dates=s['dates'], mean_usd=s['mean_usd'],
                                     net_usd_0=s['net_usd'][0], net_usd_1=s['net_usd'][1], net_usd_2=s['net_usd'][2],
                                     share_pos=s['share_pos'], ci90_lo=s['ci90'][0], ci90_hi=s['ci90'][1]))
    return rows


def london_off(dates, h, m):
    return np.array([stage_ab.off(dt.hour, dt.minute) for dt in
                     (datetime(d.year, d.month, d.day, h, m, tzinfo=LON).astimezone(NY) for d in dates.date)])


def run_c3(root, g, sp):
    dates, rep = g['dates'], g['dates'] >= D_REP
    usable_set = set(dates.date)
    is_hol = np.array([any((d - pd.Timedelta(days=d.weekday() - k)) not in usable_set for k in (0, 1, 2)) for d in dates.date])
    all_30m_med = float(np.nanmedian(np.concatenate([win_range(g, s * 30, (s + 1) * 30, rep) / g['adr20'][rep] for s in range(46)])))
    fx = lambda h, m, mask=None: (np.full(len(dates), stage_ab.off(h, m)), (rep if mask is None else rep & mask))
    wd = dates.dayofweek
    clocks = ([('08:30', *fx(8, 30)), ('09:30', *fx(9, 30)), ('10:00', *fx(10, 0)),
               ('London_10:30', london_off(dates, 10, 30), rep), ('London_15:00', london_off(dates, 15, 0), rep),
               ('13:30_settle', *fx(13, 30)), ('14:00', *fx(14, 0))] if root == 'GC' else
              [('09:00', *fx(9, 0)), ('09:30', *fx(9, 30)), ('10:00', *fx(10, 0)),
               ('Wed_10:30_reg', *fx(10, 30, (wd == 2) & ~is_hol)), ('Wed_10:30_hol', *fx(10, 30, (wd == 2) & is_hol)),
               ('Thu_11:00_hol', *fx(11, 0, (wd == 3) & is_hol)), ('14:30_settle', *fx(14, 30)), ('Tue_16:30', *fx(16, 30, wd == 1))])
    rng_rows, tr_rows = [], []
    for cname, T_arr, cmask in clocks:
        idx = np.flatnonzero(cmask)
        r5 = np.array([win_range(g, int(T_arr[u]), int(T_arr[u]) + 5, slice(u, u + 1))[0] / g['adr20'][u] for u in idx])
        r30 = np.array([win_range(g, int(T_arr[u]), int(T_arr[u]) + 30, slice(u, u + 1))[0] / g['adr20'][u] for u in idx])
        rng_rows.append(dict(clock=cname, n=int(len(idx)), med_rng5_adr=float(np.nanmedian(r5)),
                             med_rng30_adr=float(np.nanmedian(r30)), all_30m_med_adr=all_30m_med))
        for cut, a1, b1, a2, b2 in (('b_5to30', -1, 4, 4, 29), ('b_5to60', -1, 4, 4, 59), ('c_pre30to30', -31, -1, -1, 29)):
            xs, us, zeros = [], [], {p[0]: 0 for p in HALVES}
            for u in idx:
                T = int(T_arr[u])
                if T + b2 >= 1380 or T + a1 < 0:
                    continue
                p1a, p1b, p2a, p2b = g['P'][u, T + a1], g['P'][u, T + b1], g['P'][u, T + a2], g['P'][u, T + b2]
                if np.isnan(p1a) or np.isnan(p1b) or np.isnan(p2a) or np.isnan(p2b):
                    continue
                sig = p1b - p1a
                if sig == 0:
                    for pname, t0, t1 in HALVES:
                        if t0 <= dates[u] <= t1:
                            zeros[pname] += 1
                    continue
                xs.append(np.sign(sig) * (p2b - p2a) * sp['usd'])
                us.append(u)
            summ = summarize_trades(np.array(xs), np.array(us, dtype=int), dates, sp)
            for pname, _, _ in HALVES:
                s = summ[pname]
                tr_rows.append(dict(clock=cname, cut=cut, period=pname, events=s['pairs'], zero_skipped=zeros[pname],
                                    mean_usd=s['mean_usd'], net_usd_0=s['net_usd'][0], net_usd_1=s['net_usd'][1],
                                    net_usd_2=s['net_usd'][2], share_pos=s['share_pos'], ci90_lo=s['ci90'][0], ci90_hi=s['ci90'][1]))
    return dict(all_30m_med_adr=all_30m_med, range_rows=rng_rows, trade_rows=tr_rows)


def fm(x):
    return '' if x is None or (isinstance(x, float) and np.isnan(x)) else (f'{x:.4g}' if isinstance(x, float) else str(x))


def tbl(rows):
    if not rows:
        return '(none)\n'
    cols = list(rows[0].keys())
    return '\n'.join(['| ' + ' | '.join(cols) + ' |', '|' + '---|' * len(cols)] +
                     ['| ' + ' | '.join(fm(r.get(c)) for c in cols) + ' |' for r in rows]) + '\n'


def render_md(J):
    m = ['# Gold and crude oil: stage C (2011-03-01..2018-12-31, DISCOVERY)', '',
         f"Look `{J['look']}`. Described only, zero counted tests. Costs: MGC 3.60/6/9, MCL 3.00/6/9.", '']
    for root in ('GC', 'CL'):
        R = J[root]
        m += [f'## {root} (usable sessions: {R["usable_sessions_rep"]} reported, {R["usable_sessions_total"]} loaded)',
              '', '### C1: Half-hour rhythm', '', tbl(R['c1']),
              '### C2: Consecutive bins (all)', '', tbl([r for r in R['c2'] if r['table'] == 'all']),
              '### C2: Consecutive bins (top third prior 60d)', '', tbl([r for r in R['c2'] if r['table'] == 'top_third']),
              '### C3: Clocks (range)', '', tbl(R['c3']['range_rows']),
              '### C3: Clocks (carry/reverse)', '', tbl(R['c3']['trade_rows'])]
    open(OUT + '.md', 'w').write('\n'.join(m))


def selftest():
    ok = []
    chk = lambda name, cond: (ok.append(bool(cond)), print(('PASS ' if cond else 'FAIL ') + name, flush=True))
    dts = np.repeat(pd.Timestamp('2017-01-03').to_datetime64(), 4)
    of, o, h, l, c = np.array([0, 2, 5, 10]), np.array([100., 101., 103., 105.]), np.array([101.5, 102., 104., 106.]), np.array([99.5, 100.5, 102.5, 104.5]), np.array([101., 102., 104., 105.5])
    z = np.zeros(4)
    g1 = build_grid(dts, of, o, h, l, c, z, z, z)
    chk('grid carry-forward + a=0 open', g1['P'][0, 4] == 102.0 and win_move(g1, 0, 5)[0] == 2.0 and win_move(g1, 5, 10)[0] == 2.0)
    c2, h2 = c.copy(), h.copy(); c2[3], h2[3] = 999.0, 999.0
    g2 = build_grid(dts, of, o, h2, l, c2, z, z, z)
    chk('no bar after window end changes window', win_move(g2, 0, 6)[0] == win_move(g1, 0, 6)[0] and win_range(g2, 0, 6)[0] == win_range(g1, 0, 6)[0])
    g_p = build_grid(dts[:3], np.array([0, 29, 59]), np.array([100., 101., 102.]), np.array([102.] * 3), np.array([100.] * 3), np.array([101., 105., 102.]), z[:3], z[:3], z[:3])
    m0, m1 = win_move(g_p, 0, 30)[0], win_move(g_p, 30, 60)[0]
    chk('bin pair x on hand-made series', m0 == 5.0 and m1 == -3.0 and np.sign(m0) * m1 == -3.0)
    lo = london_off(pd.DatetimeIndex(['2017-06-15', '2017-03-20']), 15, 0)
    chk('London 15:00 -> 10:00 ET (2017-06-15) & 11:00 ET (2017-03-20)', list(lo) == [stage_ab.off(10, 0), stage_ab.off(11, 0)])
    arr = np.arange(61, dtype=float)[:, None]; arr[60, 0] = 0.0
    t3_a = top_third_mask(arr)
    arr_f = arr.copy(); arr_f[60, 0] = 1e6
    t3_b = top_third_mask(arr_f)
    chk('top-third rank uses prior dates only', (not t3_a[60, 0]) and t3_b[60, 0] and np.array_equal(t3_a[:60], t3_b[:60]))
    print('SELFTEST', 'PASS' if all(ok) else 'FAIL', f'{sum(ok)}/{len(ok)}', flush=True)
    return all(ok)


def run_all():
    assert os.path.exists('scratch/gold_crude/stage_c_look.txt')
    J = dict(look=open('scratch/gold_crude/stage_c_look.txt').read().strip(), window='2011-03-01..2018-12-31')
    for root in ('GC', 'CL'):
        sp = stage_ab.spec(root)
        d = load_bars(root)
        r = stage_ab.sessions(root, d)
        r = r[(r.trade_date >= D0) & (r.trade_date <= D1)]
        u_dates = r.trade_date[r.usable]
        _, of = stage_ab.clock(d.index)
        sel = d.trade_date.isin(u_dates).to_numpy() & (of < 1380)
        g = build_grid(d.trade_date.to_numpy('datetime64[D]')[sel], of[sel],
                       *(d[k].to_numpy()[sel] for k in ('open', 'high', 'low', 'close', 'volume', 'bid_volume', 'ask_volume')))
        del d, r, sel, of
        J[root] = dict(spec=sp, usable_sessions_total=len(g['dates']),
                       usable_sessions_rep=int((g['dates'] >= D_REP).sum()),
                       c1=run_c1(root, g), c2=run_c2(root, g, sp), c3=run_c3(root, g, sp))
        del g
        print('done', root, flush=True)
    json.dump(J, open(OUT + '.json', 'w'), indent=2)
    render_md(J)
    print('wrote', OUT + '.json', OUT + '.md', flush=True)


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'selftest':
        sys.exit(0 if selftest() else 1)
    elif cmd == 'run':
        run_all()
    else:
        raise ValueError(cmd)
