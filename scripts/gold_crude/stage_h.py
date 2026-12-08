"""Gold / crude oil stage H: weekly & monthly levels touched intraday (DISCOVERY 2011-03-01..2018-12-31, described only).
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/stage_h.py <selftest|run>"""
import json, os, sys
import numpy as np, pandas as pd

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
MAIN_SC = '/home/mmoniz/trading-journal/scratch/stat_model'
LOOK_PATH = '/home/mmoniz/trading-journal/scratch/gold_crude/stage_h_look.txt'
sys.path.insert(0, os.path.join(REPO, 'scripts', 'gold_crude'))
import stage_ab, stage_c, stage_d  # noqa: E402
from stage_ab import clock, off, sessions, spec  # noqa: E402
from stage_c import C2_BLOCKS, D_REP, HALVES, build_grid, ci90, load_bars  # noqa: E402
from stage_d import ROUND_STEP, find_touch, flat_row, round_tick, summarize_series  # noqa: E402

stage_ab.SC = MAIN_SC
OUT = f'{REPO}/reports/gold_crude_stage_h_2026-12-08'
W_LEVELS = ('WP', 'WR1', 'WS1', 'WR2', 'WS2', 'PWH', 'PWL')
M_LEVELS = ('MP', 'MR1', 'MS1', 'MR2', 'MS2', 'PMH', 'PML')
W_PIVOTS, M_PIVOTS = W_LEVELS[:5], M_LEVELS[:5]
TS_MAX = pd.Timestamp('2019-01-01', tz='UTC')


def calc_seven(H, L, C, tick, pfx):
    P = (H + L + C) / 3.0
    raw = {f'{pfx}P': P, f'{pfx}R1': 2 * P - L, f'{pfx}S1': 2 * P - H,
           f'{pfx}R2': P + (H - L), f'{pfx}S2': P - (H - L), f'P{pfx}H': H, f'P{pfx}L': L}
    return {k: float(round_tick(v, tick)) for k, v in raw.items()}


def daily_from_bars(df, settle_off):
    et = df.index.tz_convert(stage_ab.ET)
    _, of = clock(df.index)
    m = of < 1380
    df, of = df[m], of[m]
    td = (et[m] + pd.Timedelta(hours=6)).floor('D').tz_localize(None)
    wk = td.dayofweek < 5
    df, of, td = df[wk], of[wk], td[wk]
    if len(df) == 0:
        return pd.DataFrame(columns=['cnt', 'H', 'L', 'C', 'iy', 'iw', 'ym_y', 'ym_m'])
    tmp = pd.DataFrame({'td': td, 'h': df['high'].to_numpy(), 'l': df['low'].to_numpy(),
                        'c': df['close'].to_numpy(), 'of': of})
    agg = tmp.groupby('td', sort=True).agg(cnt=('h', 'size'), H=('h', 'max'), L=('l', 'min'))
    agg['C'] = tmp[tmp['of'] < settle_off].groupby('td', sort=True)['c'].last().reindex(agg.index)
    iso = agg.index.isocalendar()
    agg['iy'], agg['iw'] = iso.year.to_numpy(), iso.week.to_numpy()
    agg['ym_y'], agg['ym_m'] = agg.index.year, agg.index.month
    return agg


def load_contracts_daily(contracts, settle_off):
    out = {}
    for con in sorted(set(contracts)):
        assert 10 <= int(con[-2:]) <= 19, f'contract out of range: {con}'
        b = pd.read_parquet(f'{MAIN_SC}/bars_1m/{con}.parquet',
                            columns=['high', 'low', 'close'], filters=[('ts_utc', '<', TS_MAX)])
        assert b.index.max() < TS_MAX, f'{con} max ts_utc >= 2019-01-01'
        out[con] = daily_from_bars(b, settle_off)
    return out


def period_hlc(ddf, first_dt, is_week, min_days):
    if is_week:
        py, pw = (first_dt - pd.Timedelta(days=7)).isocalendar()[:2]
        sub = ddf[(ddf['iy'] == py) & (ddf['iw'] == pw) & (ddf['cnt'] >= 300)]
    else:
        prev = first_dt.replace(day=1) - pd.Timedelta(days=1)
        sub = ddf[(ddf['ym_y'] == prev.year) & (ddf['ym_m'] == prev.month) & (ddf['cnt'] >= 300)]
    if len(sub) < min_days:
        return None, 'lt_min_days'
    C = float(sub['C'].iloc[-1])
    return (None, 'missing_settle_close') if np.isnan(C) else ((float(sub['H'].max()), float(sub['L'].min()), C), None)


def _make_row(u, k, s, tbp, P, pit1, n_dates, contracts, lname):
    pu = P[u]
    return dict(
        u=u, level=lname, k=k, hour=((18 * 60 + k) // 60) % 24, s=s, tbp=tbp,
        rej_30=-s * float(pu[k + 30] - pu[k]) if k + 30 <= pit1 - 1 else np.nan,
        rej_60=-s * float(pu[k + 60] - pu[k]) if k + 60 <= pit1 - 1 else np.nan,
        rej_close=-s * float(pu[pit1 - 1] - pu[k]),
        rej_next=-s * float(P[u + 1, pit1 - 1] - pu[k]) if (u + 1 < n_dates and contracts[u + 1] == contracts[u]) else np.nan,
    )


def scan_touches(u_list, px, g, pit0, pit1, n_dates, contracts, lname):
    first, retouches, outside_before = None, [], False
    P, H, L = g['P'], g['H'], g['L']
    for u in u_list:
        res = find_touch(P[u], H[u], L[u], px, pit0, pit1)
        if first is None:
            if res is not None:
                first = _make_row(u, res[0], res[1], outside_before or res[2], P, pit1, n_dates, contracts, lname)
            elif np.any((L[u] <= px) & (px <= H[u])):
                outside_before = True
        elif res is not None:
            retouches.append(_make_row(u, res[0], res[1], False, P, pit1, n_dates, contracts, lname))
    return first, retouches


def excess_table(df_r, df_p, cuts, horizons, dates, sp, adr20, counts, family, min_events=1):
    rows = []
    for h in horizons:
        col = f'rej_{h}'
        dr = df_r[df_r[col].notna()].copy() if len(df_r) else df_r
        dp = df_p[df_p[col].notna()].copy() if len(df_p) else df_p
        if h in ('30', '60') and len(df_r):
            counts[f'{family}_drop_pass_pit_h{h}'] = int(df_r[col].isna().sum())
        if len(dp):
            cs = dp.groupby(['hour', 's']).agg(n=('u', 'size'), mp=(col, 'mean'))
            dr = dr.join(cs[cs['n'] >= 30][['mp']], on=['hour', 's'])
        else:
            dr['mp'] = np.nan
        counts[f'{family}_thin_cell_drop_h{h}'] = int(dr['mp'].isna().sum()) if len(dr) else 0
        drx = dr[dr['mp'].notna()].copy() if len(dr) else dr
        for cname, fn in cuts:
            mx = fn(drx) if len(drx) else np.zeros(0, dtype=bool)
            mr = fn(dr) if len(dr) else np.zeros(0, dtype=bool)
            mp = fn(dp) if len(dp) else np.zeros(0, dtype=bool)
            if int(mx.sum()) < min_events:
                continue
            sx = summarize_series((drx.loc[mx, col] - drx.loc[mx, 'mp']).to_numpy(),
                                  drx.loc[mx, 'u'].to_numpy(), dates, sp['usd'], adr20)
            rows.append(flat_row(dict(family=family, cut=cname, h=h), sx, dict(
                raw_real_events=int(mr.sum()),
                raw_real_usd=float(dr.loc[mr, col].mean() * sp['usd']) if mr.any() else np.nan,
                raw_pseudo_events=int(mp.sum()),
                raw_pseudo_usd=float(dp.loc[mp, col].mean() * sp['usd']) if mp.any() else np.nan)))
    return rows


def process_market(root):
    sp = spec(root)
    d = load_bars(root)
    r = sessions(root, d)
    r = r[(r.trade_date >= stage_c.D0) & (r.trade_date <= stage_c.D1)].sort_values('trade_date').reset_index(drop=True)
    _, of = clock(d.index)
    sel = d.trade_date.isin(r.trade_date[r.usable]).to_numpy() & (of < 1380)
    g = build_grid(d.trade_date.to_numpy('datetime64[D]')[sel], of[sel],
                   *(d[k].to_numpy()[sel] for k in ('open', 'high', 'low', 'close', 'volume', 'bid_volume', 'ask_volume')))
    del d, sel, of

    dates = g['dates']
    rmap = r.set_index('trade_date')['contract']
    contracts = [rmap[dt] for dt in dates]
    settle_off = off(13, 30) if root == 'GC' else off(14, 30)
    pit0, pit1 = next((a, b) for name, a, b in C2_BLOCKS[root] if name == 'pit')
    cdaily = load_contracts_daily([contracts[u] for u, dt in enumerate(dates) if dt >= D_REP], settle_off)

    w_groups, m_groups = {}, {}
    for u, dt in enumerate(dates):
        if dt >= D_REP:
            iy, iw = dt.isocalendar()[:2]
            w_groups.setdefault((iy, iw, contracts[u]), []).append(u)
            m_groups.setdefault((dt.year, dt.month, contracts[u]), []).append(u)

    counts = {f'{p}_{k}': 0 for p in ('w', 'm') for k in (
        'groups_total', 'with_levels', 'no_levels_lt_min_days', 'no_levels_missing_settle_close',
        'no_levels_nan_adr20', 'pseudo_generated', 'pseudo_kept', 'pseudo_drop_near_real', 'pseudo_drop_near_round')}
    w_levels, m_levels = {}, {}
    for fam, grps, lvls, is_wk, md, pfx in (('w', w_groups, w_levels, True, 3, 'W'), ('m', m_groups, m_levels, False, 12, 'M')):
        for gk, u_list in grps.items():
            counts[f'{fam}_groups_total'] += 1
            hlc, why = period_hlc(cdaily[gk[2]], dates[u_list[0]], is_wk, md)
            if why:
                counts[f'{fam}_no_levels_{why}'] += 1
            elif np.isnan(g['adr20'][u_list[0]]) or g['adr20'][u_list[0]] <= 0:
                counts[f'{fam}_no_levels_nan_adr20'] += 1
            else:
                counts[f'{fam}_with_levels'] += 1
                lvls[gk] = calc_seven(*hlc, sp['tick'], pfx)

    u_real_all = {}
    for u, dt in enumerate(dates):
        if dt < D_REP:
            continue
        con, (iy, iw) = contracts[u], dt.isocalendar()[:2]
        vals = list(w_levels.get((iy, iw, con), {}).values()) + list(m_levels.get((dt.year, dt.month, con), {}).values())
        u_real_all[u] = vals

    rnd, n_dates = ROUND_STEP[root], len(dates)
    data = {k: [] for k in ('w_r', 'w_p', 'w_re_r', 'w_re_p', 'm_r', 'm_p')}
    for fam, grps, lvls, lnames, rk, pk, rerk, repk in (
        ('w', w_groups, w_levels, W_LEVELS, 'w_r', 'w_p', 'w_re_r', 'w_re_p'),
        ('m', m_groups, m_levels, M_LEVELS, 'm_r', 'm_p', None, None),
    ):
        for gk, u_list in grps.items():
            if gk not in lvls:
                continue
            piv, adr = lvls[gk], float(g['adr20'][u_list[0]])
            lim, real_in_force = 0.1 * adr, np.unique([v for u in u_list for v in u_real_all[u]])
            d_int = int(dates[u_list[0]].strftime('%Y%m%d'))
            for li, lname in enumerate(lnames):
                f_row, re_rows = scan_touches(u_list, piv[lname], g, pit0, pit1, n_dates, contracts, lname)
                if f_row is not None:
                    data[rk].append(f_row)
                if rerk is not None:
                    data[rerk].extend(re_rows)
                for j in range(10):
                    counts[f'{fam}_pseudo_generated'] += 1
                    rng = np.random.default_rng(d_int * 1000 + 10 * li + j)
                    shift = (1 if rng.random() < 0.5 else -1) * rng.uniform(0.25, 0.9) * adr
                    px = float(round_tick(piv[lname] + shift, sp['tick']))
                    if len(real_in_force) and np.any(np.abs(px - real_in_force) <= lim):
                        counts[f'{fam}_pseudo_drop_near_real'] += 1
                    elif abs(px - round(px / rnd) * rnd) <= 3 * sp['tick'] + 1e-9:
                        counts[f'{fam}_pseudo_drop_near_round'] += 1
                    else:
                        counts[f'{fam}_pseudo_kept'] += 1
                        pf, pre = scan_touches(u_list, px, g, pit0, pit1, n_dates, contracts, lname)
                        if pf is not None:
                            data[pk].append(pf)
                        if repk is not None:
                            data[repk].extend(pre)

    dfs = {k: (pd.DataFrame(v).sort_values(['u', 'k', 'level']).reset_index(drop=True) if v else pd.DataFrame())
           for k, v in data.items()}
    counts['w_first_touches_per_level'] = {l: int((dfs['w_r']['level'] == l).sum()) if len(dfs['w_r']) else 0 for l in W_LEVELS}
    counts['m_first_touches_per_level'] = {l: int((dfs['m_r']['level'] == l).sum()) if len(dfs['m_r']) else 0 for l in M_LEVELS}
    for k in ('w_p', 'm_p', 'w_re_r', 'w_re_p'):
        counts[k] = int(len(dfs[k]))

    def mk_cuts(lnames, pnames):
        return ([('all_7_pooled', lambda df: np.ones(len(df), dtype=bool)),
                 ('pivots_5_pooled', lambda df: df['level'].isin(pnames)),
                 (f'level_{lnames[5]}', lambda df, l=lnames[5]: df['level'] == l),
                 (f'level_{lnames[6]}', lambda df, l=lnames[6]: df['level'] == l)] +
                [(f'level_{lv}', lambda df, l=lv: df['level'] == l) for lv in pnames] +
                [('side_below', lambda df: df['s'] == 1), ('side_above', lambda df: df['s'] == -1),
                 ('no_outside_pit_before', lambda df: ~df['tbp'])])

    w_cuts = mk_cuts(W_LEVELS, W_PIVOTS)
    m_all = mk_cuts(M_LEVELS, M_PIVOTS)
    m_pool, m_single = [c for c in m_all if c[0][6:] not in M_PIVOTS], [c for c in m_all if c[0][6:] in M_PIVOTS]

    h1 = excess_table(dfs['w_r'], dfs['w_p'], w_cuts, ('30', '60', 'close'), dates, sp, g['adr20'], counts, 'H1_weekly')
    h2 = (excess_table(dfs['m_r'], dfs['m_p'], m_pool, ('30', '60', 'close'), dates, sp, g['adr20'], counts, 'H2_monthly') +
          excess_table(dfs['m_r'], dfs['m_p'], m_single, ('30', '60', 'close'), dates, sp, g['adr20'], counts, 'H2_monthly', min_events=40))
    h3 = (excess_table(dfs['w_r'], dfs['w_p'], [('weekly_pooled', lambda df: np.ones(len(df), dtype=bool))], ('next',), dates, sp, g['adr20'], counts, 'H3_next_w') +
          excess_table(dfs['m_r'], dfs['m_p'], [('monthly_pooled', lambda df: np.ones(len(df), dtype=bool))], ('next',), dates, sp, g['adr20'], counts, 'H3_next_m') +
          excess_table(dfs['w_re_r'], dfs['w_re_p'], [('weekly_retouch_pooled', lambda df: np.ones(len(df), dtype=bool))], ('60', 'close'), dates, sp, g['adr20'], counts, 'H3_retouch_w'))
    del g
    return dict(spec=sp, counts=counts, h1=h1, h2=h2, h3=h3)


def fm(x):
    return '' if x is None or (isinstance(x, float) and np.isnan(x)) else (f'{x:.3g}' if isinstance(x, float) else str(x))


def tbl(rows):
    if not rows:
        return '_none_\n'
    cols = list(rows[0].keys())
    return '\n'.join(['| ' + ' | '.join(cols) + ' |', '| ' + ' | '.join(['---'] * len(cols)) + ' |'] +
                     ['| ' + ' | '.join(fm(r[c]) for c in cols) + ' |' for r in rows]) + '\n'


def render_md(res):
    lines = [f"# Gold & Crude Stage H: Weekly & Monthly Levels (look {res['look']})", '',
             'DISCOVERY only (2011-03-01..2018-12-31). Excess = real minus mean pseudo touch in same (ET hour, approach side) cell (min 30 pseudo touches).', '']
    for root in ('GC', 'CL'):
        r = res['markets'][root]
        lines += [f'## {root}', '', '### Counts', '```json', json.dumps(r['counts'], indent=2), '```', '',
                  '### H1 Weekly', tbl(r['h1']), '### H2 Monthly', tbl(r['h2']), '### H3 Context', tbl(r['h3'])]
    return '\n'.join(lines)


def selftest():
    idx, rows = [], []
    for day, nb, hi, lo, c_pre, c_at in [
        ('2018-01-02', 350, 1320.0, 1300.0, 1310.0, 1315.0),
        ('2018-01-03', 320, 1325.0, 1305.0, 1312.0, 1316.0),
        ('2018-01-04', 100, 1350.0, 1280.0, 1340.0, 1345.0),
        ('2018-01-05', 310, 1322.0, 1302.0, 1318.0, 1399.0),
    ]:
        base = pd.Timestamp(f'{day} 08:20:00', tz=stage_ab.ET)
        for m in range(nb - 2):
            idx.append((base + pd.Timedelta(minutes=m)).tz_convert('UTC'))
            rows.append((hi if m == 10 else lo + 1.0, lo if m == 20 else hi - 1.0, lo + 2.0))
        for hhmm, cl in (('13:29:00', c_pre), ('13:30:00', c_at)):
            idx.append(pd.Timestamp(f'{day} {hhmm}', tz=stage_ab.ET).tz_convert('UTC'))
            rows.append((lo + 3.0, lo + 1.0, cl))
    ddf = daily_from_bars(pd.DataFrame(rows, index=pd.DatetimeIndex(idx), columns=['high', 'low', 'close']), off(13, 30))
    hlc, why = period_hlc(ddf, pd.Timestamp('2018-01-08'), True, 3)
    assert why is None and hlc == (1325.0, 1300.0, 1318.0)
    lv = calc_seven(*hlc, 0.1, 'W')
    P = (1325.0 + 1300.0 + 1318.0) / 3.0
    assert lv == {k: round_tick(v, 0.1) for k, v in dict(WP=P, WR1=2 * P - 1300.0, WS1=2 * P - 1325.0, WR2=P + 25.0, WS2=P - 25.0, PWH=1325.0, PWL=1300.0).items()}
    ddf2 = daily_from_bars(pd.DataFrame(rows + [(1999.0, 999.0, 1500.0)],
        index=pd.DatetimeIndex(idx + [pd.Timestamp('2018-01-08 09:00:00', tz=stage_ab.ET).tz_convert('UTC')]),
        columns=['high', 'low', 'close']), off(13, 30))
    assert period_hlc(ddf2, pd.Timestamp('2018-01-08'), True, 3)[0] == hlc

    U, pit0, pit1 = 3, off(8, 20), off(13, 30)
    Pa, Ha, La = np.full((U, 1380), 100.0), np.full((U, 1380), 101.0), np.full((U, 1380), 99.0)
    Ha[0, pit0 + 10], Pa[0, pit0 + 10], Pa[0, pit0 + 40], Pa[0, pit1 - 1] = 106.0, 105.0, 103.0, 102.0
    Ha[2, pit0 + 5], Pa[2, pit0 + 5] = 106.0, 105.0
    fr, rer = scan_touches([0, 1, 2], 105.0, dict(P=Pa, H=Ha, L=La), pit0, pit1, U, ['GCG18'] * U, 'WR1')
    assert fr['u'] == 0 and fr['rej_close'] == 3.0 and fr['rej_30'] == 2.0 and len(rer) == 1 and rer[0]['u'] == 2
    Pa2 = Pa.copy(); Pa2[0, pit0 + 41:] = 999.0
    assert scan_touches([0, 1, 2], 105.0, dict(P=Pa2, H=Ha, L=La), pit0, pit1, U, ['GCG18'] * U, 'WR1')[0]['rej_30'] == fr['rej_30']
    print('stage_h selftest PASSED')


def run():
    assert os.path.exists(LOOK_PATH), f'missing look file: {LOOK_PATH}'
    look = open(LOOK_PATH).read().strip()
    res = dict(look=look, discovery_end='2018-12-31', markets={r: process_market(r) for r in ('GC', 'CL')})
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(f'{OUT}.json', 'w') as f:
        json.dump(res, f, indent=2)
    with open(f'{OUT}.md', 'w') as f:
        f.write(render_md(res))
    print('wrote', f'{OUT}.json', 'and', f'{OUT}.md')


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'selftest':
        selftest()
    elif cmd == 'run':
        run()
    else:
        raise SystemExit('usage: stage_h.py <selftest|run>')
