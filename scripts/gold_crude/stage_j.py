"""Gold / crude oil stage J: N-day range breaks in pit hours (DISCOVERY 2011-03-01..2018-12-31, described only).
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore <path>/stage_j.py <selftest|run>"""
import json, math, os, sys
from zoneinfo import ZoneInfo
import numpy as np, pandas as pd

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
MAIN_SC = '/home/mmoniz/trading-journal/scratch/stat_model'
LOOK_PATH = '/home/mmoniz/trading-journal/scratch/gold_crude/stage_j_look.txt'
COT_PATH = '/home/mmoniz/trading-journal/scratch/gold_crude/cot_disagg_GC_CL_2006_2018.parquet'
EV_DIR = '/home/mmoniz/trading-journal/scratch/gold_crude'
OUT = f'{REPO}/reports/gold_crude_stage_j_2026-12-08'
sys.path.insert(0, os.path.join(REPO, 'scripts', 'gold_crude'))
import stage_ab, stage_c, stage_h  # noqa: E402
from stage_ab import clock, off, sessions, spec  # noqa: E402
from stage_c import C2_BLOCKS, D_REP, HALVES, build_grid, ci90, load_bars  # noqa: E402
from stage_h import load_contracts_daily  # noqa: E402

stage_ab.SC = MAIN_SC
NY = ZoneInfo('America/New_York')
NS, BANDS = (5, 10, 20, 40, 60), ('5-9', '10-19', '20-39', '40-59', '60+')
BAND_MAP = {5: '5-9', 10: '10-19', 20: '20-39', 40: '40-59', 60: '60+'}
YR_SPAN = (stage_c.D1 - D_REP).days / 365.25


def compute_n_levels(r_dates, con, i, cdaily):
    ddf, out = cdaily.get(con), {}
    for n in NS:
        if ddf is None or i < n:
            out[n] = None; continue
        sub = ddf.reindex(r_dates[i - n:i])
        sub = sub[sub['cnt'] >= 300]
        out[n] = None if len(sub) < math.ceil(0.8 * n) else (float(sub['H'].max()), float(sub['L'].min()))
    return out


def first_pit_break(H_u, L_u, level, side, pit0, pit1):
    hits = (H_u[pit0:pit1] > level) if side == 1 else (L_u[pit0:pit1] < level)
    if not hits.any():
        return None
    k = pit0 + int(np.argmax(hits))
    fresh = not bool(np.any(H_u[:pit0] > level) if side == 1 else np.any(L_u[:pit0] < level))
    return k, fresh


def event_band(H_u, L_u, levels_d, side, k):
    best = 5
    for n in NS:
        lv = levels_d.get(n)
        if lv is not None:
            px = lv[0] if side == 1 else lv[1]
            if (np.any(H_u[:k + 1] > px) if side == 1 else np.any(L_u[:k + 1] < px)):
                best = n
    return best, BAND_MAP[best]


def find_e1(P_u, level, side, k, pit1):
    for b in range((k // 5 + 1) * 5, pit1 - 4, 5):
        m = b + 4
        px = P_u[m]
        if not np.isnan(px) and ((side == 1 and px > level) or (side == -1 and px < level)):
            return m, float(px)
    return None, np.nan


def find_e2(P_u, H_u, L_u, level, side, k, pit1, adr):
    if np.isnan(adr):
        return None, np.nan
    for m in range(k + 1, min(k + 61, pit1)):
        if side == 1 and L_u[m] <= level + 0.02 * adr and P_u[m] >= level - 0.10 * adr:
            return m, float(P_u[m])
        if side == -1 and H_u[m] >= level - 0.02 * adr and P_u[m] <= level + 0.10 * adr:
            return m, float(P_u[m])
    return None, np.nan


def prepare_cot(root):
    df = pd.read_parquet(COT_PATH)
    df = df[df['root'] == root].sort_values('as_of').reset_index(drop=True)
    vals = df['mm_net_oi'].to_numpy(dtype=float)
    ranks = np.full(len(df), np.nan)
    for j in range(104, len(df)):
        ranks[j] = float(np.mean(vals[max(0, j - 156):j] <= vals[j]))
    df['rank'] = ranks
    df['avail_et'] = pd.to_datetime((df['as_of'] + pd.Timedelta(days=7)).dt.strftime('%Y-%m-%d') + ' 18:00:00').dt.tz_localize(NY)
    return df[['as_of', 'avail_et', 'rank']].copy()


def cot_for_dates(cot_df, dates):
    avail_ns, ranks = cot_df['avail_et'].astype('int64').to_numpy(), cot_df['rank'].to_numpy()
    out_r, out_g = np.full(len(dates), np.nan), np.array(['none'] * len(dates), dtype=object)
    out_av = np.full(len(dates), -1, dtype=np.int64)
    sess_opens = [pd.Timestamp((d - pd.Timedelta(days=1)).strftime('%Y-%m-%d') + ' 18:00:00', tz=NY) for d in dates]
    for u, so in enumerate(sess_opens):
        idx = int(np.searchsorted(avail_ns, so.value, side='right')) - 1
        if idx >= 0 and not np.isnan(ranks[idx]):
            rk = float(ranks[idx])
            out_r[u], out_av[u] = rk, int(avail_ns[idx])
            out_g[u] = 'crowded_long' if rk >= 0.8 else ('crowded_short' if rk <= 0.2 else 'middle')
            assert avail_ns[idx] <= so.value, f'COT lookahead at {dates[u]}'
    return out_r, out_g, sess_opens, out_av


def summarize(xv, uv, dates):
    ev = int(len(xv))
    if ev == 0:
        return {k: (0 if k in ('events', 'dates') else (0.0 if k == 'events_yr' else np.nan))
                for k in ('events', 'dates', 'events_yr', 'mean_usd', 'median_usd', 'share_pos', 'mean_ex3_usd', 'ci90_lo', 'ci90_hi', 'h1_usd', 'h2_usd')}
    d_sum = pd.Series(xv).groupby(uv, sort=True).sum().to_numpy()
    nd, c = int(len(d_sum)), ci90(d_sum)
    sc = nd / ev
    _, (_, t1a, t1b), (_, t2a, t2b) = HALVES
    du = dates[uv]
    m1, m2 = (du >= t1a) & (du <= t1b), (du >= t2a) & (du <= t2b)
    return dict(
        events=ev, dates=nd, events_yr=round(ev / YR_SPAN, 2),
        mean_usd=float(np.mean(xv)), median_usd=float(np.median(xv)), share_pos=float(np.mean(xv > 0)),
        mean_ex3_usd=float(np.mean(np.sort(xv)[:-3])) if ev > 3 else np.nan,
        ci90_lo=float(c[0] * sc) if not np.isnan(c[0]) else np.nan,
        ci90_hi=float(c[1] * sc) if not np.isnan(c[1]) else np.nan,
        h1_usd=float(np.mean(xv[m1])) if m1.any() else np.nan,
        h2_usd=float(np.mean(xv[m2])) if m2.any() else np.nan,
    )


def add_row(rows, tag, df_sub, col, dates):
    m = df_sub[col].notna().to_numpy() if len(df_sub) else np.zeros(0, dtype=bool)
    rows.append({**tag, **summarize(df_sub.loc[m, col].to_numpy(float), df_sub.loc[m, 'u'].to_numpy(int), dates)})


def process_market(root):
    usd = spec(root)['usd']
    d = load_bars(root)
    r = sessions(root, d)
    r = r[(r.trade_date >= stage_c.D0) & (r.trade_date <= stage_c.D1)].sort_values('trade_date').reset_index(drop=True)
    _, of = clock(d.index)
    sel = d.trade_date.isin(r.trade_date[r.usable]).to_numpy() & (of < 1380)
    g = build_grid(d.trade_date.to_numpy('datetime64[D]')[sel], of[sel],
                   *(d[k].to_numpy()[sel] for k in ('open', 'high', 'low', 'close', 'volume', 'bid_volume', 'ask_volume')))
    del d, sel, of
    dates, P, H, L, adr20 = g['dates'], g['P'], g['H'], g['L'], g['adr20']
    contracts = [r.set_index('trade_date')['contract'][dt] for dt in dates]
    settle_off = off(13, 30) if root == 'GC' else off(14, 30)
    pit0, pit1 = next((a, b) for name, a, b in C2_BLOCKS[root] if name == 'pit')
    cdaily = load_contracts_daily([contracts[u] for u, dt in enumerate(dates) if dt >= D_REP], settle_off)
    cot_rank, cot_grp, _, _ = cot_for_dates(prepare_cot(root), dates)
    r_dates, r_idx = pd.DatetimeIndex(r['trade_date']).to_numpy(), {td: i for i, td in enumerate(r['trade_date'])}
    no_lvl, rep_usable, j1_rows, ev5_rows = {str(n): 0 for n in NS}, 0, [], []

    for u, dt in enumerate(dates):
        if dt < D_REP:
            continue
        rep_usable += 1
        i, con = r_idx[dt], contracts[u]
        lvls = compute_n_levels(r_dates, con, i, cdaily)
        for n in NS:
            no_lvl[str(n)] += int(lvls[n] is None)
        ddf, adr, pu, hu, lu = cdaily.get(con), float(adr20[u]), P[u], H[u], L[u]
        p_close, t20 = float(pu[pit1 - 1]), np.nan
        if ddf is not None and i >= 20:
            c1, c20 = ddf['C'].get(r_dates[i - 1], np.nan), ddf['C'].get(r_dates[i - 20], np.nan)
            if not np.isnan(c1) and not np.isnan(c20):
                t20 = int(np.sign(c1 - c20))
        for n in NS:
            if lvls[n] is None:
                continue
            for side in (1, -1):
                px = lvls[n][0] if side == 1 else lvls[n][1]
                res = first_pit_break(hu, lu, px, side, pit0, pit1)
                if res is None:
                    continue
                k, fresh = res
                e0 = float(pu[k])
                w30 = side * (float(pu[k + 30]) - e0) * usd if k + 30 <= pit1 - 1 else np.nan
                w60 = side * (float(pu[k + 60]) - e0) * usd if k + 60 <= pit1 - 1 else np.nan
                wc = side * (p_close - e0) * usd
                k1, e1 = find_e1(pu, px, side, k, pit1)
                k2, e2 = find_e2(pu, hu, lu, px, side, k, pit1, adr)
                j1_rows.append(dict(u=u, n=n, side=side, fresh=fresh, k=k, level=px, w_30=w30, w_60=w60, w_close=wc,
                                    w_e1_close=side * (p_close - e1) * usd if not np.isnan(e1) else np.nan,
                                    w_e2_close=side * (p_close - e2) * usd if not np.isnan(e2) else np.nan))
                if n == 5:
                    bn, bname = event_band(hu, lu, lvls, side, k)
                    bpx = lvls[bn][0] if side == 1 else lvls[bn][1]
                    bk1, be1 = find_e1(pu, bpx, side, k, pit1)
                    bk2, be2 = find_e2(pu, hu, lu, bpx, side, k, pit1, adr)
                    dn = int((np.abs(ddf.reindex(r_dates[i - 5:i])['C'].dropna() - bpx) <= 0.5 * adr).sum()) if (ddf is not None and i >= 5 and not np.isnan(adr)) else np.nan
                    ev5_rows.append(dict(
                        u=u, trade_date=dt, contract=con, side=side, band=bname, band_n=bn, fresh=fresh, k=k,
                        hour=((18 * 60 + k) // 60) % 24, level=bpx, adr20=adr, e0=e0, w_30=w30, w_60=w60, w_close=wc,
                        e1=be1, k1=bk1 if bk1 is not None else -1, w_e1_close=side * (p_close - be1) * usd if not np.isnan(be1) else np.nan,
                        e2=be2, k2=bk2 if bk2 is not None else -1, w_e2_close=side * (p_close - be2) * usd if not np.isnan(be2) else np.nan,
                        days_near=dn, trend20=t20, cot_rank=float(cot_rank[u]), cot_group=str(cot_grp[u])))

    df_n, df_b = pd.DataFrame(j1_rows), pd.DataFrame(ev5_rows)
    df_b.to_parquet(f'{EV_DIR}/j_events_{root}.parquet', index=False)

    j1_tbl, j2_tbl, j3_tbl, j4_tbl = [], [], [], []
    for gtype, keys, src, ck in (('N', NS, df_n, 'n'), ('band', BANDS, df_b, 'band')):
        for ky in keys:
            sub = src[src[ck] == ky]
            for h in ('w_30', 'w_60', 'w_close'):
                for flab, fv in (('fresh', True), ('not_fresh', False)):
                    add_row(j1_tbl, dict(group_type=gtype, key=str(ky), h=h, fresh=flab, side='all'), sub[sub['fresh'] == fv], h, dates)
                for s in (1, -1):
                    add_row(j1_tbl, dict(group_type=gtype, key=str(ky), h=h, fresh='fresh', side=s), sub[(sub['fresh']) & (sub['side'] == s)], h, dates)
    for gtype, keys, src, ck in (('N', (20, 40, 60), df_n, 'n'), ('band', BANDS, df_b, 'band')):
        for ky in keys:
            sub = src[(src[ck] == ky) & (src['fresh'])]
            add_row(j2_tbl, dict(group_type=gtype, key=str(ky), entry='E0_all'), sub, 'w_close', dates)
            for ename, ecol in (('E1', 'w_e1_close'), ('E2', 'w_e2_close')):
                add_row(j2_tbl, dict(group_type=gtype, key=str(ky), entry=ename), sub[sub[ecol].notna()], ecol, dates)
                add_row(j2_tbl, dict(group_type=gtype, key=str(ky), entry=f'no_{ename}_E0'), sub[sub[ecol].isna()], 'w_close', dates)

    fb20 = df_b[(df_b['fresh']) & (df_b['band'].isin(BANDS[2:]))]
    for bkey, sub in [('pooled_20+', fb20)] + [(b, fb20[fb20['band'] == b]) for b in BANDS[2:]]:
        for dlab, m in (('0', sub['days_near'] == 0), ('1-2', sub['days_near'].isin([1, 2])), ('3+', sub['days_near'] >= 3)):
            add_row(j3_tbl, dict(band=bkey, factor='days_near', level=dlab), sub[m], 'w_close', dates)
        vt = sub[sub['trend20'].notna()]
        add_row(j3_tbl, dict(band=bkey, factor='trend20', level='agree'), vt[vt['trend20'] == vt['side']], 'w_close', dates)
        add_row(j3_tbl, dict(band=bkey, factor='trend20', level='disagree'), vt[vt['trend20'] != vt['side']], 'w_close', dates)

    wm = ((fb20['side'] == 1) & (fb20['cot_group'] == 'crowded_long')) | ((fb20['side'] == -1) & (fb20['cot_group'] == 'crowded_short'))
    am = ((fb20['side'] == 1) & (fb20['cot_group'] == 'crowded_short')) | ((fb20['side'] == -1) & (fb20['cot_group'] == 'crowded_long'))
    for glab, m in (('WITH', wm), ('AGAINST', am), ('NEITHER', fb20['cot_group'] == 'middle')):
        add_row(j4_tbl, dict(table='events_20+', group=glab), fb20[m], 'w_close', dates)
    df_ctx = pd.DataFrame([dict(u=u, cot_group=str(cot_grp[u]), chg=float(P[u + 5, pit1 - 1] - P[u, pit1 - 1]) * usd)
                           for u, dt in enumerate(dates) if dt >= D_REP and u + 5 < len(dates) and contracts[u + 5] == contracts[u]])
    for glab in ('crowded_long', 'middle', 'crowded_short'):
        add_row(j4_tbl, dict(table='context_5d_pit', group=glab), df_ctx[df_ctx['cot_group'] == glab], 'chg', dates)

    rep_m = dates >= D_REP
    cot_yr = [dict(year=yr, n=int(len(v := cot_rank[rep_m & (dates.year == yr) & ~np.isnan(cot_rank)])),
                   q25=float(np.quantile(v, 0.25)) if len(v) else np.nan,
                   q50=float(np.quantile(v, 0.50)) if len(v) else np.nan,
                   q75=float(np.quantile(v, 0.75)) if len(v) else np.nan) for yr in range(2011, 2019)]
    counts = dict(rep_usable_dates=rep_usable, dates_with_levels={str(n): rep_usable - no_lvl[str(n)] for n in NS},
                  dates_no_levels=no_lvl, n5_events=int(len(df_b)), n5_fresh=int(df_b['fresh'].sum()),
                  events_by_band={b: int((df_b['band'] == b).sum()) for b in BANDS},
                  fresh_by_band={b: int(((df_b['band'] == b) & df_b['fresh']).sum()) for b in BANDS},
                  cot_no_rank_dates=int((cot_grp[rep_m] == 'none').sum()))
    return dict(counts=counts, j1=j1_tbl, j2=j2_tbl, j3=j3_tbl, j4=j4_tbl, cot_quartiles_by_year=cot_yr)


def selftest():
    tds = pd.date_range('2011-01-03', periods=10, freq='B')
    ddf = pd.DataFrame({'cnt': [400]*10, 'H': np.arange(100, 110, dtype=float), 'L': np.arange(90, 100, dtype=float)}, index=tds)
    l1 = compute_n_levels(tds.to_numpy(), 'GCJ11', 5, {'GCJ11': ddf})[5]
    ddf.iloc[5:, 1] = 999.0
    assert l1 == compute_n_levels(tds.to_numpy(), 'GCJ11', 5, {'GCJ11': ddf})[5] == (104.0, 90.0)
    P_u, H_u, L_u = np.full(1380, 100.0), np.full(1380, 100.0), np.full(1380, 100.0)
    pit0, pit1 = 860, 1170
    H_u[870], P_u[870], P_u[1169] = 105.0, 104.0, 108.0
    assert first_pit_break(H_u, L_u, 104.0, 1, pit0, pit1) == (870, True) and (P_u[pit1 - 1] - P_u[870]) == 4.0
    H_u[100] = 104.5
    assert first_pit_break(H_u, L_u, 104.0, 1, pit0, pit1) == (870, False)
    L_u[880], P_u[880], P_u[1169] = 95.0, 96.0, 91.0
    assert first_pit_break(H_u, L_u, 96.0, -1, pit0, pit1) == (880, True) and -(P_u[pit1 - 1] - P_u[880]) == 5.0
    H2, L2 = np.full(1380, 100.0), np.full(1380, 100.0)
    lv = {5: (102.0, 98.0), 10: (102.0, 98.0), 20: (105.0, 95.0), 40: (110.0, 90.0), 60: (110.0, 90.0)}
    H2[870], H2[900] = 103.0, 106.0
    assert event_band(H2, L2, lv, 1, 870) == (10, '10-19') and event_band(H2, L2, lv, 1, 900) == (20, '20-39')
    P3, H3, L3 = np.full(1380, 102.0), np.full(1380, 103.0), np.full(1380, 103.0)
    P3[874], P3[879], P3[884] = 102.5, 101.5, 102.3
    assert find_e1(P3, 102.0, 1, 870, pit1) == (884, 102.3)
    L3[890], P3[890] = 102.1, 102.2
    assert find_e2(P3, H3, L3, 102.0, 1, 870, pit1, 10.0) == (890, 102.2)
    L3[890] = 103.0
    assert find_e2(P3, H3, L3, 102.0, 1, 870, pit1, 10.0)[0] is None
    _, _, sess_opens, avail = cot_for_dates(prepare_cot('GC'), pd.DatetimeIndex(['2011-03-01', '2011-03-02', '2018-12-31']))
    assert all(av <= so.value for so, av in zip(sess_opens, avail) if av >= 0)
    P4 = P_u.copy(); P4[pit1:] = 9999.0
    assert (P4[pit1 - 1] - P4[870]) == (P_u[pit1 - 1] - P_u[870])
    print('SELFTEST PASS')


def _fmt_tbl(rows, cols, hdrs):
    lines = ['| ' + ' | '.join(hdrs) + ' |', '|---' * len(cols) + '|']
    for x in rows:
        vals = [f"{x[c]:.2f}" if isinstance(x[c], float) and not np.isnan(x[c]) else ('nan' if isinstance(x[c], float) else str(x[c])) for c in cols]
        lines.append('| ' + ' | '.join(vals) + ' |')
    return lines


def render_md(res):
    lines = ['# Gold & Crude Stage J: N-day Range Breaks in Pit Hours (DISCOVERY 2011-03-01..2018-12-31)',
             f"\nLook: `{res['look']}`. Gross dollars on 1 micro (MGC $10/pt, MCL $100/pt). Ranges are day-summed 90% CI scaled by dates/events.\n"]
    stat_c = ['events', 'dates', 'events_yr', 'mean_usd', 'median_usd', 'share_pos', 'mean_ex3_usd', 'ci90_lo', 'ci90_hi', 'h1_usd', 'h2_usd']
    stat_h = ['Ev', 'Dates', 'Ev/Yr', 'Mean$', 'Med$', '>0', 'Ex3$', 'CI90_lo', 'CI90_hi', 'H1$', 'H2$']
    for root in ('GC', 'CL'):
        r = res[root]; c = r['counts']
        lines += [f"## {root}", f"Usable dates: {c['rep_usable_dates']}. Dates with levels: {c['dates_with_levels']}. N=5 events: {c['n5_events']} (fresh {c['n5_fresh']}). Bands: {c['events_by_band']} (fresh {c['fresh_by_band']}). COT no-rank dates: {c['cot_no_rank_dates']}.\n"]
        lines += ['### J1 (w_close, fresh & not_fresh; w_30/w_60 fresh all)'] + _fmt_tbl(
            [x for x in r['j1'] if x['h'] == 'w_close' or (x['fresh'] == 'fresh' and x['side'] == 'all')],
            ['group_type', 'key', 'h', 'fresh', 'side'] + stat_c, ['Type', 'Key', 'H', 'Fresh', 'Side'] + stat_h) + ['']
        lines += ['### J2 (Waiting: E1, E2, missed E0)'] + _fmt_tbl(r['j2'], ['group_type', 'key', 'entry'] + stat_c, ['Type', 'Key', 'Entry'] + stat_h) + ['']
        lines += ['### J3 (days_near & trend20, fresh bands 20+)'] + _fmt_tbl(r['j3'], ['band', 'factor', 'level'] + stat_c, ['Band', 'Factor', 'Level'] + stat_h) + ['']
        lines += ['### J4 (COT, fresh bands 20+ & 5d context)'] + _fmt_tbl(r['j4'], ['table', 'group'] + stat_c, ['Table', 'Group'] + stat_h) + ['']
        lines += ['### J4 COT Rank Quartiles by Year'] + _fmt_tbl(r['cot_quartiles_by_year'], ['year', 'n', 'q25', 'q50', 'q75'], ['Year', 'N', 'Q25', 'Q50', 'Q75']) + ['']
    return '\n'.join(lines)


def run():
    assert os.path.exists(LOOK_PATH), f'Missing {LOOK_PATH}'
    res = {'look': open(LOOK_PATH).read().strip()}
    for root in ('GC', 'CL'):
        res[root] = process_market(root)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(f'{OUT}.json', 'w') as f:
        json.dump(res, f, indent=2, default=lambda o: None if (isinstance(o, float) and np.isnan(o)) else o)
    with open(f'{OUT}.md', 'w') as f:
        f.write(render_md(res))
    print('DONE', f'{OUT}.json', f'{OUT}.md', flush=True)


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'selftest'
    if cmd == 'selftest': selftest()
    elif cmd == 'run': run()
    else: raise ValueError(f'Unknown stage: {cmd}')
