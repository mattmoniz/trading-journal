"""Gold / crude oil stage G: levels the market made itself (DISCOVERY 2011-03-01..2018-12-31, described only).
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -W ignore scripts/gold_crude/stage_g.py <selftest|run>"""
import json, os, sys
import numpy as np, pandas as pd

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(REPO, 'scripts', 'gold_crude'))
import stage_ab, stage_c  # noqa: E402
from stage_c import load_bars, build_grid, C2_BLOCKS  # noqa: E402
from stage_d import (find_touch, touch_flow, assign_thirds, round_tick,  # noqa: E402
                     summarize_series, summarize_diff, flat_row, ROUND_STEP, FLOW_START)

OUT = f'{REPO}/reports/gold_crude_stage_g_2026-12-08'
LEVELS = ('PDH', 'PDL', 'PSET', 'ONH', 'ONL', 'IBH', 'IBL')
KIND_GROUP = {'PDH': 'prior_day', 'PDL': 'prior_day', 'PSET': 'prior_day',
              'ONH': 'overnight', 'ONL': 'overnight', 'IBH': 'first_hour', 'IBL': 'first_hour'}
FADE_H, BRK_H = (5, 15, 30, 60), (15, 30, 60)


def compute_levels(H_p, L_p, C_p, H_u, L_u, pit0):
    lv = {'PDH': H_p, 'PDL': L_p, 'PSET': C_p, 'ONH': None, 'ONL': None, 'IBH': None, 'IBL': None}
    if int(np.sum(~np.isnan(H_u[:pit0]))) >= 60:
        lv['ONH'], lv['ONL'] = float(np.nanmax(H_u[:pit0])), float(np.nanmin(L_u[:pit0]))
    if np.any(~np.isnan(H_u[pit0:pit0 + 60])):
        lv['IBH'], lv['IBL'] = float(np.nanmax(H_u[pit0:pit0 + 60])), float(np.nanmin(L_u[pit0:pit0 + 60]))
    return lv


def pseudo_drop(px, real_arr, lim, rnd, tick):
    if np.any(np.abs(px - real_arr) <= lim):
        return 'pseudo_drop_near_real'
    if abs(px - round(px / rnd) * rnd) <= 3 * tick + 1e-9:
        return 'pseudo_drop_near_round'
    return None


def find_break(P_u, H_u, k, s, X, win1, tick):
    for m in range(k, min(k + 31, win1)):
        if not np.isnan(H_u[m]) and s * (P_u[m] - X) >= tick - 1e-9:
            return m if m + 60 <= 1379 else None
    return None


def excess_rows(df_r, df_p, col_pfx, horizons, group_cols, cut_list, dates, usd, adr):
    cell = df_p.groupby(group_cols).agg(n=('u', 'size'), **{f'm{h}': (f'{col_pfx}_{h}', 'mean') for h in horizons})
    df_rx = df_r.join(cell[cell['n'] >= 30][[f'm{h}' for h in horizons]], on=group_cols)
    dropped = int(df_rx[f'm{horizons[0]}'].isna().sum())
    df_rx = df_rx[~df_rx[f'm{horizons[0]}'].isna()].copy()
    rows = []
    for tag, mx, mr, mp in cut_list(df_rx, df_r, df_p):
        ux = df_rx.loc[mx, 'u'].to_numpy()
        for h in horizons:
            sx = summarize_series((df_rx.loc[mx, f'{col_pfx}_{h}'] - df_rx.loc[mx, f'm{h}']).to_numpy(), ux, dates, usd, adr)
            rows.append(flat_row(dict(tag, h=h), sx, dict(
                raw_real_events=int(mr.sum()), raw_real_usd=float(df_r.loc[mr, f'{col_pfx}_{h}'].mean() * usd) if mr.any() else np.nan,
                raw_pseudo_events=int(mp.sum()), raw_pseudo_usd=float(df_p.loc[mp, f'{col_pfx}_{h}'].mean() * usd) if mp.any() else np.nan)))
    return rows, dropped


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
    r_idx = {td: i for i, td in enumerate(r.trade_date)}
    counts = {k: 0 for k in ('with_levels', 'dates_with_on_levels', 'dates_with_ib_levels',
                             'no_levels_diff_contract', 'no_levels_prev_lt_300', 'no_levels_missing_hlc',
                             'no_levels_nan_adr20', 'pseudo_generated', 'pseudo_kept',
                             'pseudo_drop_near_real', 'pseudo_drop_near_round')}
    counts.update(rep_total=int((r.trade_date >= stage_c.D_REP).sum()),
                  usable_rep=int((dates >= stage_c.D_REP).sum()),
                  unusable_rep=int(((r.trade_date >= stage_c.D_REP) & ~r.usable).sum()))

    real_t, pseudo_t, real_b, pseudo_b = [], [], [], []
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
        P_u, H_u, L_u, AV_u, BV_u = g['P'][u], g['H'][u], g['L'][u], g['AV'][u], g['BV'][u]
        lv = compute_levels(float(hl.at[ptd, 'H']), float(hl.at[ptd, 'L']), float(c_settle.at[ptd]), H_u, L_u, pit0)
        if lv['ONH'] is not None:
            counts['dates_with_on_levels'] += 1
        if lv['IBH'] is not None:
            counts['dates_with_ib_levels'] += 1
        f_ok = dt >= FLOW_START[root]

        def record(tlst, blst, lname, px, win0):
            res = find_touch(P_u, H_u, L_u, px, win0, pit1)
            if res is None or res[0] + 60 > 1379:
                return
            k, s, tbp = res
            kg = KIND_GROUP[lname]
            rejs = {f'rej_{h}': -s * float(P_u[k + h] - P_u[k]) for h in FADE_H}
            f_pre, _ = touch_flow(AV_u, BV_u, k, s) if f_ok else (np.nan, np.nan)
            tlst.append(dict(u=u, level=lname, kind_group=kg, k=k, hour=((18 * 60 + k) // 60) % 24,
                             s=s, tbp=tbp if kg == 'prior_day' else False, flow_pre=f_pre, **rejs))
            m = find_break(P_u, H_u, k, s, px, pit1, sp['tick'])
            if m is not None:
                brks = {f'brk_{h}': s * float(P_u[m + h] - P_u[m]) for h in BRK_H}
                blst.append(dict(u=u, level=lname, kind_group=kg, k=k, m=m, mins=m - k,
                                 m_hour=((18 * 60 + m) // 60) % 24, s=s, **brks))

        for lname in LEVELS:
            if lv[lname] is not None:
                record(real_t, real_b, lname, lv[lname], pit0 + 60 if KIND_GROUP[lname] == 'first_hour' else pit0)
        real_arr = np.array([lv[l] for l in LEVELS if lv[l] is not None])
        lim, d_int, rnd = 0.06 * adr, int(dt.strftime('%Y%m%d')), ROUND_STEP[root]
        for li, lname in enumerate(LEVELS):
            if lv[lname] is None:
                continue
            win0 = pit0 + 60 if KIND_GROUP[lname] == 'first_hour' else pit0
            for j in range(10):
                counts['pseudo_generated'] += 1
                rng = np.random.default_rng(d_int * 100 + 10 * li + j)
                shift = (1 if rng.random() < 0.5 else -1) * rng.uniform(0.12, 0.45) * adr
                px = float(round_tick(lv[lname] + shift, sp['tick']))
                why = pseudo_drop(px, real_arr, lim, rnd, sp['tick'])
                if why:
                    counts[why] += 1
                else:
                    counts['pseudo_kept'] += 1
                    record(pseudo_t, pseudo_b, lname, px, win0)

    df_r = pd.DataFrame(real_t).sort_values(['u', 'k', 'level']).reset_index(drop=True)
    df_p = pd.DataFrame(pseudo_t).sort_values(['u', 'k', 'level']).reset_index(drop=True)
    df_rb = pd.DataFrame(real_b).sort_values(['u', 'm', 'level']).reset_index(drop=True)
    df_pb = pd.DataFrame(pseudo_b).sort_values(['u', 'm', 'level']).reset_index(drop=True)
    df_r['t_flow_pre'] = assign_thirds(df_r, 'flow_pre')
    df_p['t_flow_pre'] = assign_thirds(df_p, 'flow_pre')

    def g1_cuts(rx, r0, p0):
        out = [(dict(cut=f'level_{lv}'), rx['level'] == lv, r0['level'] == lv, p0['level'] == lv) for lv in LEVELS]
        for lv in LEVELS:
            for sname, sv in (('below', 1), ('above', -1)):
                out.append((dict(cut=f'level_{lv}_{sname}'), (rx['level'] == lv) & (rx['s'] == sv),
                            (r0['level'] == lv) & (r0['s'] == sv), (p0['level'] == lv) & (p0['s'] == sv)))
        return out

    g1_rows, drop_g1 = excess_rows(df_r, df_p, 'rej', FADE_H, ['kind_group', 'hour', 's'], g1_cuts, dates, sp['usd'], g['adr20'])
    g1_rows = [r for r in g1_rows if r['cut'].count('_') == 1 or r['h'] in (15, 30)]

    g2_rows, drop_g2 = excess_rows(
        df_rb, df_pb, 'brk', BRK_H, ['kind_group', 'm_hour', 's'],
        lambda rx, r0, p0: [(dict(level=lv), rx['level'] == lv, r0['level'] == lv, p0['level'] == lv) for lv in LEVELS],
        dates, sp['usd'], g['adr20'])
    g2_summary = []
    for lv in LEVELS:
        nt, nb = int((df_r['level'] == lv).sum()), int((df_rb['level'] == lv).sum())
        mm = float(df_rb.loc[df_rb['level'] == lv, 'mins'].mean()) if nb else np.nan
        g2_summary.append(dict(level=lv, touches=nt, breaks=nb, share_break=nb / nt if nt else np.nan, mean_mins_to_break=mm))

    g4_rows = []
    for kind, dfk in (('real', df_r), ('pseudo', df_p)):
        groups = [('all', np.ones(len(dfk), dtype=bool))] + (
            [(kg, (dfk['kind_group'] == kg).to_numpy()) for kg in ('prior_day', 'overnight', 'first_hour')] if kind == 'real' else [])
        for gname, gm in groups:
            for h in (15, 30):
                for tname, tv in (('top', 1.0), ('bot', -1.0)):
                    m = gm & (dfk['t_flow_pre'] == tv).to_numpy()
                    g4_rows.append(flat_row(dict(kind=kind, kind_group=gname, third=tname, h=h),
                                            summarize_series(dfk.loc[m, f'rej_{h}'].to_numpy(), dfk.loc[m, 'u'].to_numpy(), dates, sp['usd'], g['adr20'])))
                mt, mb = gm & (dfk['t_flow_pre'] == 1.0).to_numpy(), gm & (dfk['t_flow_pre'] == -1.0).to_numpy()
                g4_rows.append(flat_row(dict(kind=kind, kind_group=gname, third='top_minus_bot', h=h),
                                        summarize_diff(dfk.loc[mt, f'rej_{h}'].to_numpy(), dfk.loc[mt, 'u'].to_numpy(),
                                                       dfk.loc[mb, f'rej_{h}'].to_numpy(), dfk.loc[mb, 'u'].to_numpy(), dates, sp['usd'])))

    counts.update(real_touches_per_level={l: int((df_r['level'] == l).sum()) for l in LEVELS},
                  pseudo_touches_total=int(len(df_p)), real_dropped_cell_lt_30_pseudo=drop_g1,
                  real_breaks_total=int(len(df_rb)), pseudo_breaks_total=int(len(df_pb)),
                  real_breaks_dropped_cell_lt_30_pseudo=drop_g2)
    del g
    return dict(spec=sp, counts=counts, g1=g1_rows, g2_summary=g2_summary, g2=g2_rows, g4=g4_rows)


def fm(x):
    return '' if x is None or (isinstance(x, float) and np.isnan(x)) else (f'{x:.3g}' if isinstance(x, float) else str(x))


def tbl(rows):
    cols = list(rows[0].keys())
    return '\n'.join(['| ' + ' | '.join(cols) + ' |', '|' + '---|' * len(cols)] +
                     ['| ' + ' | '.join(fm(r.get(c)) for c in cols) + ' |' for r in rows]) + '\n'


def render_md(J):
    m = ['# Gold and crude oil: stage G (2011-03-01..2018-12-31, DISCOVERY)', '',
         f"Look `{J['look']}`. Described only, zero counted tests. Costs: MGC 3.60/6/9, MCL 3.00/6/9. "
         "Flow readings start 2012-01-01 (GC) and 2013-01-01 (CL).", '']
    for root in ('GC', 'CL'):
        R = J[root]
        m += [f'## {root}', '', '### Counts', '', f"```json\n{json.dumps(R['counts'], indent=2)}\n```", '',
              '### G1: Excess fade vs pseudo-levels', '', tbl(R['g1']),
              '### G2: Break summary', '', tbl(R['g2_summary']),
              '### G2: Excess break vs pseudo-levels', '', tbl(R['g2']),
              '### G4: Flow before touch (mean rejection USD)', '', tbl(R['g4'])]
    open(OUT + '.md', 'w').write('\n'.join(m))


def selftest():
    ok = []
    chk = lambda name, cond: (ok.append(bool(cond)), print(('PASS ' if cond else 'FAIL ') + name, flush=True))
    p0, s_off = stage_ab.off(8, 20), stage_ab.off(13, 30)
    on_of = np.arange(60)
    dts = np.r_[np.repeat(pd.Timestamp('2017-01-02').to_datetime64(), 4),
                np.repeat(pd.Timestamp('2017-01-03').to_datetime64(), 60 + 8)]
    of = np.r_[np.array([10, 200, s_off - 1, s_off + 5]), on_of, np.array([p0 - 1, p0, p0 + 1, p0 + 59, p0 + 60, p0 + 61, p0 + 91, p0 + 92])]
    o = np.r_[np.array([100., 99., 102., 120.]), np.full(60, 101.), np.array([101., 102., 103., 104., 104.5, 106., 110., 111.])]
    h = np.r_[np.array([105., 100., 103., 121.]), np.full(60, 104.), np.array([102., 103., 106., 105., 107., 109., 112., 115.])]
    l = np.r_[np.array([95., 92., 101., 119.]), np.full(60, 99.), np.array([100., 101., 102., 103., 104., 105., 109., 110.])]
    c = np.r_[np.array([101., 94., 102.5, 120.5]), np.full(60, 101.5), np.array([101.5, 102.5, 105., 104.5, 106., 108., 111., 114.])]
    v = np.full(len(of), 10.)
    g1 = build_grid(dts, of, o, h, l, c, v, v, v)
    lv = compute_levels(105., 92., 102.5, g1['H'][1], g1['L'][1], p0)
    chk('seven levels on 2-day series (ON/IB windows)',
        lv == {'PDH': 105., 'PDL': 92., 'PSET': 102.5, 'ONH': 104., 'ONL': 99., 'IBH': 106., 'IBL': 101.})
    t_ibh = find_touch(g1['P'][1], g1['H'][1], g1['L'][1], lv['IBH'], p0 + 60, s_off)
    chk('IBH touch cannot occur before pit0+60', t_ibh is not None and t_ibh[0] == p0 + 60 and t_ibh[1] == 1)
    m_brk = find_break(g1['P'][1], g1['H'][1], p0 + 60, 1, 106.0, s_off, 0.1)
    m_brk_exact = find_break(np.where(np.arange(1380) == p0 + 61, 106.0, g1['P'][1]), g1['H'][1], p0 + 60, 1, 106.0, s_off, 0.1)
    brk30 = 1 * float(g1['P'][1, m_brk + 30] - g1['P'][1, m_brk])
    c_mod = c.copy(); c_mod[-1] = 999.0
    g2 = build_grid(dts, of, o, h, l, c_mod, v, v, v)
    brk30_mod = 1 * float(g2['P'][1, m_brk + 30] - g2['P'][1, m_brk])
    chk('break rule (exact vs 1-tick beyond), brk_h sign, no bar after m+h changes brk_h',
        m_brk == p0 + 61 and m_brk_exact is None and abs(brk30 - 3.0) < 1e-9 and brk30 == brk30_mod)
    P_dn = g1['P'][1].copy(); P_dn[p0 + 61] = 100.9; P_dn[p0 + 91] = 98.0
    m_dn = find_break(P_dn, g1['H'][1], p0 + 60, -1, 101.0, s_off, 0.1)
    chk('downside brk_h sign', m_dn == p0 + 61 and abs(-1 * float(P_dn[m_dn + 30] - P_dn[m_dn]) - 2.9) < 1e-9)
    chk('pseudo near real dropped',
        pseudo_drop(105.5, np.array([105., 92., 102.5, 104., 99., 106., 101.]), 0.6, 5.0, 0.1) == 'pseudo_drop_near_real')
    print('SELFTEST', 'PASS' if all(ok) else 'FAIL', f'{sum(ok)}/{len(ok)}', flush=True)
    return all(ok)


def run_all():
    assert os.path.exists('scratch/gold_crude/stage_g_look.txt')
    J = dict(look=open('scratch/gold_crude/stage_g_look.txt').read().strip(), window='2011-03-01..2018-12-31')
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
