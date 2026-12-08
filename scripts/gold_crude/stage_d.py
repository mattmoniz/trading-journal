"""Gold / crude oil stage D (DISCOVERY 2011-03-01..2018-12-31, described only).
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/stage_d.py <selftest|run>"""
from collections import deque
import json, os, sys
import numpy as np, pandas as pd

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(REPO, 'scripts', 'gold_crude'))
import stage_ab, stage_c  # noqa: E402
from stage_c import load_bars, build_grid, win_move, ci90, london_off, HALVES, C2_BLOCKS  # noqa: E402

OUT = f'{REPO}/reports/gold_crude_stage_d_2026-12-08'
LEVELS, HORIZONS = ('P', 'R1', 'S1', 'R2', 'S2'), (5, 15, 30, 60)
ROUND_STEP = {'GC': 5.0, 'CL': 0.5}
FLOW_START = {'GC': pd.Timestamp('2012-01-01'), 'CL': pd.Timestamp('2013-01-01')}


def round_tick(x, tick):
    return np.round(np.round(x / tick) * tick, 6)


def calc_pivots(H, L, C, tick):
    P = (H + L + C) / 3.0
    raw = {'P': P, 'R1': 2 * P - L, 'S1': 2 * P - H, 'R2': P + (H - L), 'S2': P - (H - L)}
    return {k: float(round_tick(v, tick)) for k, v in raw.items()}


def find_touch(P_u, H_u, L_u, X, pit0, pit1):
    in_rng = (L_u[pit0:pit1] <= X) & (X <= H_u[pit0:pit1])
    prev_p = P_u[pit0 - 1:pit1 - 1]
    valid = in_rng & (~np.isnan(prev_p)) & (prev_p != X)
    if not valid.any():
        return None
    k = pit0 + int(np.argmax(valid))
    s = 1 if P_u[k - 1] < X else -1
    return k, s, bool(np.any((L_u[:pit0] <= X) & (X <= H_u[:pit0])))


def pseudo_reason(px, real_arr, hlc_arr, lim, rnd, tick):
    if np.any(np.abs(px - real_arr) <= lim):
        return 'pseudo_drop_near_real'
    if np.any(np.abs(px - hlc_arr) <= lim):
        return 'pseudo_drop_near_hlc'
    if abs(px - round(px / rnd) * rnd) <= 3 * tick + 1e-9:
        return 'pseudo_drop_near_round'
    return None


def assign_thirds(df, col):
    out, buf = np.full(len(df), np.nan), deque(maxlen=60)
    for _, grp in df.groupby(['u', 'k'], sort=True):
        if len(buf) >= 40:
            arr = np.fromiter(buf, dtype=float)
            valid = arr[~np.isnan(arr)]
            if len(valid) >= 40:
                q1, q2 = np.quantile(valid, [1.0 / 3.0, 2.0 / 3.0])
                for idx in grp.index:
                    v = df.at[idx, col]
                    if not np.isnan(v):
                        out[idx] = 1.0 if v >= q2 else (-1.0 if v <= q1 else 0.0)
        for idx in grp.index:
            buf.append(df.at[idx, col])
    return out


def summarize_series(vals, u_idx, dates, usd, adr):
    out = {}
    for pname, t0, t1 in HALVES:
        m = (dates[u_idx] >= t0) & (dates[u_idx] <= t1)
        if not m.any():
            out[pname] = dict(events=0, dates=0, mean_usd=np.nan, mean_adr=np.nan, share_pos=np.nan, ci90=[np.nan, np.nan])
            continue
        xv, uv = vals[m] * usd, u_idx[m]
        dm = pd.Series(xv).groupby(uv, sort=True).mean().to_numpy()
        out[pname] = dict(events=int(len(xv)), dates=int(len(dm)), mean_usd=float(np.mean(xv)),
                          mean_adr=float(np.mean(vals[m] / adr[uv])), share_pos=float(np.mean(xv > 0)), ci90=ci90(dm))
    return out


def summarize_diff(vals_a, u_a, vals_b, u_b, dates, usd):
    out = {}
    for pname, t0, t1 in HALVES:
        ma, mb = (dates[u_a] >= t0) & (dates[u_a] <= t1), (dates[u_b] >= t0) & (dates[u_b] <= t1)
        if not ma.any() or not mb.any():
            out[pname] = dict(dates=0, mean_usd=np.nan, share_pos=np.nan, ci90=[np.nan, np.nan])
            continue
        sa = pd.Series(vals_a[ma] * usd).groupby(u_a[ma], sort=True).mean()
        sb = pd.Series(vals_b[mb] * usd).groupby(u_b[mb], sort=True).mean()
        diff = (sa - sb).dropna().sort_index()
        if len(diff) == 0:
            out[pname] = dict(dates=0, mean_usd=np.nan, share_pos=np.nan, ci90=[np.nan, np.nan])
            continue
        dv = diff.to_numpy()
        out[pname] = dict(dates=int(len(dv)), mean_usd=float(np.mean(dv)), share_pos=float(np.mean(dv > 0)), ci90=ci90(dv))
    return out


def flat_row(tag, summ, extra=None):
    f, h1, h2 = summ[HALVES[0][0]], summ[HALVES[1][0]], summ[HALVES[2][0]]
    row = dict(tag)
    row.update(events=f.get('events', f['dates']), dates=f['dates'], mean_usd=f['mean_usd'],
               share_pos=f['share_pos'], ci90_lo=f['ci90'][0], ci90_hi=f['ci90'][1],
               h1_usd=h1['mean_usd'], h2_usd=h2['mean_usd'])
    if 'mean_adr' in f:
        row['mean_adr'] = f['mean_adr']
    if extra:
        row.update(extra)
    return row


def touch_flow(AV_u, BV_u, k, s):
    avp, bvp = float(AV_u[k - 5:k].sum()), float(BV_u[k - 5:k].sum())
    avt, bvt = float(AV_u[k]), float(BV_u[k])
    f_pre = s * (avp - bvp) / (avp + bvp) if avp + bvp > 0 else np.nan
    f_tch = s * (avt - bvt) / (avt + bvt) if avt + bvt > 0 else np.nan
    return f_pre, f_tch


def process_market(root):
    sp = stage_ab.spec(root)
    d = load_bars(root)
    r = stage_ab.sessions(root, d)
    r = r[(r.trade_date >= stage_c.D0) & (r.trade_date <= stage_c.D1)].sort_values('trade_date').reset_index(drop=True)
    _, of = stage_ab.clock(d.index)
    settle_off = stage_ab.off(13, 30) if root == 'GC' else stage_ab.off(14, 30)
    d_in = d[of < 1380]
    hl = d_in.groupby('trade_date').agg(H=('high', 'max'), L=('low', 'min'))
    c_settle = d_in[of[of < 1380] < settle_off].groupby('trade_date')['close'].last()
    sel = d.trade_date.isin(r.trade_date[r.usable]).to_numpy() & (of < 1380)
    g = build_grid(d.trade_date.to_numpy('datetime64[D]')[sel], of[sel],
                   *(d[k].to_numpy()[sel] for k in ('open', 'high', 'low', 'close', 'volume', 'bid_volume', 'ask_volume')))
    del d, d_in, sel, of

    dates = g['dates']
    pit0, pit1 = next((a, b) for name, a, b in C2_BLOCKS[root] if name == 'pit')
    lon15 = london_off(dates, 15, 0) if root == 'GC' else None
    busy_base = ([stage_ab.off(8, 30), stage_ab.off(9, 30), stage_ab.off(10, 0)] if root == 'GC'
                 else [stage_ab.off(9, 0), stage_ab.off(9, 30), stage_ab.off(10, 0)])
    r_idx = {td: i for i, td in enumerate(r.trade_date)}
    counts = {k: 0 for k in ('with_levels', 'no_levels_diff_contract', 'no_levels_prev_lt_300',
                             'no_levels_missing_hlc', 'no_levels_nan_adr20', 'pseudo_generated',
                             'pseudo_kept', 'pseudo_drop_near_real', 'pseudo_drop_near_hlc', 'pseudo_drop_near_round')}
    counts.update(rep_total=int((r.trade_date >= stage_c.D_REP).sum()),
                  usable_rep=int((dates >= stage_c.D_REP).sum()),
                  unusable_rep=int(((r.trade_date >= stage_c.D_REP) & ~r.usable).sum()))

    real_rows, pseudo_rows = [], []
    for u, dt in enumerate(dates):
        if dt < stage_c.D_REP:
            continue
        i = r_idx[dt]
        prev = r.iloc[i - 1]
        if prev.contract != r.iloc[i].contract:
            counts['no_levels_diff_contract'] += 1; continue
        if prev.bars < 300:
            counts['no_levels_prev_lt_300'] += 1; continue
        ptd = prev.trade_date
        if ptd not in hl.index or ptd not in c_settle.index:
            counts['no_levels_missing_hlc'] += 1; continue
        adr = g['adr20'][u]
        if np.isnan(adr) or adr <= 0:
            counts['no_levels_nan_adr20'] += 1; continue
        counts['with_levels'] += 1
        H_p, L_p, C_p = float(hl.at[ptd, 'H']), float(hl.at[ptd, 'L']), float(c_settle.at[ptd])
        piv = calc_pivots(H_p, L_p, C_p, sp['tick'])
        b_starts = list(busy_base) + ([int(lon15[u])] if root == 'GC' else ([stage_ab.off(10, 30)] if dt.dayofweek == 2 else []))
        P_u, H_u, L_u, AV_u, BV_u = g['P'][u], g['H'][u], g['L'][u], g['AV'][u], g['BV'][u]
        f_ok = dt >= FLOW_START[root]

        def record_touch(lst, lname, px):
            res = find_touch(P_u, H_u, L_u, px, pit0, pit1)
            if res is None or res[0] + 60 > 1379:
                return
            k, s, tbp = res
            rejs = {f'rej_{h}': -s * float(P_u[k + h] - P_u[k]) for h in HORIZONS}
            f_pre, f_tch = touch_flow(AV_u, BV_u, k, s) if f_ok else (np.nan, np.nan)
            lst.append(dict(u=u, level=lname, k=k, hour=((18 * 60 + k) // 60) % 24, s=s, tbp=tbp,
                            in_busy=any(bs <= k < bs + 30 for bs in b_starts), flow_pre=f_pre,
                            flow_touch=f_tch, close_back=bool(s * (P_u[k] - px) < 0), **rejs))

        for lname in LEVELS:
            record_touch(real_rows, lname, piv[lname])
        real_arr, hlc_arr = np.array([piv[l] for l in LEVELS]), np.array([H_p, L_p, C_p])
        lim, d_int, rnd = 0.06 * adr, int(dt.strftime('%Y%m%d')), ROUND_STEP[root]
        for j in range(10):
            rng = np.random.default_rng(d_int * 10 + j)
            shift = (1 if rng.random() < 0.5 else -1) * rng.uniform(0.12, 0.45) * adr
            for lname in LEVELS:
                counts['pseudo_generated'] += 1
                px = float(round_tick(piv[lname] + shift, sp['tick']))
                why = pseudo_reason(px, real_arr, hlc_arr, lim, rnd, sp['tick'])
                if why:
                    counts[why] += 1
                else:
                    counts['pseudo_kept'] += 1
                    record_touch(pseudo_rows, lname, px)

    df_r = pd.DataFrame(real_rows).sort_values(['u', 'k', 'level']).reset_index(drop=True)
    df_p = pd.DataFrame(pseudo_rows).sort_values(['u', 'k', 'level']).reset_index(drop=True)
    for col in ('flow_pre', 'flow_touch'):
        df_r['t_' + col] = assign_thirds(df_r, col)
        df_p['t_' + col] = assign_thirds(df_p, col)
    counts.update(real_touches_per_level={l: int((df_r['level'] == l).sum()) for l in LEVELS},
                  pseudo_touches_total=int(len(df_p)),
                  real_touches_by_hour={int(k): int(v) for k, v in df_r['hour'].value_counts().sort_index().items()},
                  pseudo_touches_by_hour={int(k): int(v) for k, v in df_p['hour'].value_counts().sort_index().items()})

    cell_stats = df_p.groupby(['hour', 's']).agg(n=('u', 'size'), **{f'm{h}': (f'rej_{h}', 'mean') for h in HORIZONS})
    df_r = df_r.join(cell_stats[cell_stats['n'] >= 30][[f'm{h}' for h in HORIZONS]], on=['hour', 's'])
    counts['real_dropped_cell_lt_30_pseudo'] = int(df_r['m5'].isna().sum())
    df_rx = df_r[~df_r['m5'].isna()].copy()

    cuts = [('all', np.ones(len(df_rx), dtype=bool), np.ones(len(df_r), dtype=bool), np.ones(len(df_p), dtype=bool))]
    cuts += [(f'level_{lv}', df_rx['level'] == lv, df_r['level'] == lv, df_p['level'] == lv) for lv in LEVELS]
    cuts += [('side_below', df_rx['s'] == 1, df_r['s'] == 1, df_p['s'] == 1),
             ('side_above', df_rx['s'] == -1, df_r['s'] == -1, df_p['s'] == -1),
             ('busy_in', df_rx['in_busy'], df_r['in_busy'], df_p['in_busy']),
             ('busy_out', ~df_rx['in_busy'], ~df_r['in_busy'], ~df_p['in_busy']),
             ('no_overnight_touch', ~df_rx['tbp'], ~df_r['tbp'], ~df_p['tbp'])]
    d1_rows = []
    for cname, mx, mr, mp in cuts:
        ux = df_rx.loc[mx, 'u'].to_numpy()
        for h in HORIZONS:
            sx = summarize_series((df_rx.loc[mx, f'rej_{h}'] - df_rx.loc[mx, f'm{h}']).to_numpy(), ux, dates, sp['usd'], g['adr20'])
            d1_rows.append(flat_row(dict(cut=cname, h=h), sx, dict(
                raw_real_events=int(mr.sum()), raw_real_usd=float(df_r.loc[mr, f'rej_{h}'].mean() * sp['usd']),
                raw_pseudo_events=int(mp.sum()), raw_pseudo_usd=float(df_p.loc[mp, f'rej_{h}'].mean() * sp['usd']))))

    d2_rows, d3_rows = [], []
    for kind, dfk in (('real', df_r), ('pseudo', df_p)):
        for fcol in ('flow_pre', 'flow_touch'):
            tc = 't_' + fcol
            for h in (15, 30, 60):
                for tname, tval in (('top', 1.0), ('mid', 0.0), ('bot', -1.0)):
                    m = dfk[tc] == tval
                    d2_rows.append(flat_row(dict(kind=kind, flow=fcol, third=tname, h=h),
                                            summarize_series(dfk.loc[m, f'rej_{h}'].to_numpy(), dfk.loc[m, 'u'].to_numpy(), dates, sp['usd'], g['adr20'])))
                mt, mb = dfk[tc] == 1.0, dfk[tc] == -1.0
                d2_rows.append(flat_row(dict(kind=kind, flow=fcol, third='top_minus_bot', h=h),
                                        summarize_diff(dfk.loc[mt, f'rej_{h}'].to_numpy(), dfk.loc[mt, 'u'].to_numpy(),
                                                       dfk.loc[mb, f'rej_{h}'].to_numpy(), dfk.loc[mb, 'u'].to_numpy(), dates, sp['usd'])))
        has_f = ~dfk['t_flow_touch'].isna()
        is_abs, is_oth = has_f & (dfk['t_flow_touch'] == 1.0) & dfk['close_back'], has_f & ~(has_f & (dfk['t_flow_touch'] == 1.0) & dfk['close_back'])
        for h in (15, 30, 60):
            d3_rows.append(flat_row(dict(kind=kind, group='absorption', h=h),
                                    summarize_series(dfk.loc[is_abs, f'rej_{h}'].to_numpy(), dfk.loc[is_abs, 'u'].to_numpy(), dates, sp['usd'], g['adr20'])))
            d3_rows.append(flat_row(dict(kind=kind, group='other_with_flow', h=h),
                                    summarize_series(dfk.loc[is_oth, f'rej_{h}'].to_numpy(), dfk.loc[is_oth, 'u'].to_numpy(), dates, sp['usd'], g['adr20'])))
            d3_rows.append(flat_row(dict(kind=kind, group='abs_minus_other', h=h),
                                    summarize_diff(dfk.loc[is_abs, f'rej_{h}'].to_numpy(), dfk.loc[is_abs, 'u'].to_numpy(),
                                                   dfk.loc[is_oth, f'rej_{h}'].to_numpy(), dfk.loc[is_oth, 'u'].to_numpy(), dates, sp['usd'])))
    del g
    return dict(spec=sp, counts=counts, d1=d1_rows, d2=d2_rows, d3=d3_rows)


def fm(x):
    return '' if x is None or (isinstance(x, float) and np.isnan(x)) else (f'{x:.3g}' if isinstance(x, float) else str(x))


def tbl(rows):
    cols = list(rows[0].keys())
    return '\n'.join(['| ' + ' | '.join(cols) + ' |', '|' + '---|' * len(cols)] +
                     ['| ' + ' | '.join(fm(r.get(c)) for c in cols) + ' |' for r in rows]) + '\n'


def render_md(J):
    m = ['# Gold and crude oil: stage D (2011-03-01..2018-12-31, DISCOVERY)', '',
         f"Look `{J['look']}`. Described only, zero counted tests. Costs: MGC 3.60/6/9, MCL 3.00/6/9. "
         "Flow readings start 2012-01-01 (GC) and 2013-01-01 (CL).", '']
    for root in ('GC', 'CL'):
        R = J[root]
        m += [f'## {root}', '', '### Counts', '', f"```json\n{json.dumps(R['counts'], indent=2)}\n```", '',
              '### D1: Excess rejection vs pseudo-pivots', '', tbl(R['d1']),
              '### D2: Flow thirds (mean rejection USD)', '', tbl(R['d2']),
              '### D3: Absorption (mean rejection USD)', '', tbl(R['d3'])]
    open(OUT + '.md', 'w').write('\n'.join(m))


def selftest():
    ok = []
    chk = lambda name, cond: (ok.append(bool(cond)), print(('PASS ' if cond else 'FAIL ') + name, flush=True))
    chk('pivots from hand-made H=100,L=90,C=96',
        calc_pivots(100.0, 90.0, 96.0, 0.1) == {'P': 95.3, 'R1': 100.7, 'S1': 90.7, 'R2': 105.3, 'S2': 85.3})
    so = stage_ab.off(13, 30)
    offs, cls = np.array([so - 2, so - 1, so, so + 10]), np.array([95.0, 96.0, 120.0, 130.0])
    chk('C ignores bar at/after settlement', float(cls[offs < so][-1]) == 96.0)
    dts = np.repeat(pd.Timestamp('2017-01-03').to_datetime64(), 6)
    p0 = stage_ab.off(8, 20)
    of, o, h, l, c = (np.array([10, p0 - 1, p0, p0 + 1, p0 + 5, p0 + 10]), np.array([99., 93., 94., 96., 93., 99.]),
                      np.array([101., 94., 96., 97., 94., 105.]), np.array([98., 92., 93.5, 95.5, 92., 98.]),
                      np.array([100., 94., 95.8, 96.5, 92.5, 104.]))
    av, bv = np.array([10., 10., 30., 10., 10., 99.]), np.array([5., 5., 10., 10., 10., 1.])
    g1 = build_grid(dts, of, o, h, l, c, av + bv, bv, av)
    t1 = find_touch(g1['P'][0], g1['H'][0], g1['L'][0], 95.3, p0, p0 + 310)
    t2 = find_touch(g1['P'][0], g1['H'][0], g1['L'][0], 99.5, p0, p0 + 310)
    rej5_1 = -t1[1] * (g1['P'][0, t1[0] + 5] - g1['P'][0, t1[0]])
    fp1, ft1 = touch_flow(g1['AV'][0], g1['BV'][0], t1[0], t1[1])
    c_mod, av_mod = c.copy(), av.copy(); c_mod[5], av_mod[5] = 200.0, 999.0
    g2 = build_grid(dts, of, o, h, l, c_mod, av_mod + bv, bv, av_mod)
    rej5_2 = -t1[1] * (g2['P'][0, t1[0] + 5] - g2['P'][0, t1[0]])
    fp2, ft2 = touch_flow(g2['AV'][0], g2['BV'][0], t1[0], t1[1])
    chk('first touch + approach side + overnight flag + rej_5 + flow no lookahead',
        t1 == (p0, 1, False) and t2 == (p0 + 10, 1, True) and abs(rej5_1 - 3.3) < 1e-9 and rej5_1 == rej5_2
        and (fp1, ft1) == (fp2, ft2) and abs(ft1 - 0.5) < 1e-9)
    rows_a = [dict(u=i, k=100, flow_pre=float(i)) for i in range(45)]
    rows_b = [dict(u=i, k=100, flow_pre=(999.0 if i == 44 else float(i))) for i in range(45)]
    ta, tb = assign_thirds(pd.DataFrame(rows_a), 'flow_pre'), assign_thirds(pd.DataFrame(rows_b), 'flow_pre')
    chk('thirds strictly causal', np.isnan(ta[39]) and not np.isnan(ta[40]) and ta[44] == 1.0 and np.array_equal(ta[:44], tb[:44], equal_nan=True))
    chk('pseudo near real dropped', pseudo_reason(95.4, np.array([95.3]), np.array([100., 90., 96.]), 0.6, 5.0, 0.1) == 'pseudo_drop_near_real')
    print('SELFTEST', 'PASS' if all(ok) else 'FAIL', f'{sum(ok)}/{len(ok)}', flush=True)
    return all(ok)


def run_all():
    assert os.path.exists('scratch/gold_crude/stage_d_look.txt')
    J = dict(look=open('scratch/gold_crude/stage_d_look.txt').read().strip(), window='2011-03-01..2018-12-31')
    for root in ('GC', 'CL'):
        J[root] = process_market(root)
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
