"""Gold / crude oil stage I: rotation into a level, its cumulative delta, and level-free swings (DISCOVERY 2011-03-01..2018-12-31, described only).
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -W ignore scripts/gold_crude/stage_i.py <selftest|run>"""
import json, os, sys
import numpy as np, pandas as pd

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
MAIN_REPO = '/home/mmoniz/trading-journal'
sys.path.insert(0, os.path.join(REPO, 'scripts', 'gold_crude'))
import stage_ab, stage_c  # noqa: E402
if not os.path.exists(f'{stage_ab.SC}/stitched_1m_GC.parquet'):
    stage_ab.SC = f'{MAIN_REPO}/scratch/stat_model'
from stage_c import load_bars, build_grid, C2_BLOCKS, HALVES  # noqa: E402
from stage_d import find_touch, assign_thirds, summarize_series, summarize_diff, flat_row, FLOW_START  # noqa: E402
from stage_g import compute_levels, find_break, LEVELS, KIND_GROUP  # noqa: E402

OUT = f'{REPO}/reports/gold_crude_stage_i_2026-12-08'
LOOK = f'{MAIN_REPO}/scratch/gold_crude/stage_i_look.txt'
H_OUT, THETAS = (15, 30, 60), (0.15, 0.25, 0.40)


def calc_rotation(P_u, H_u, L_u, AV_u, BV_u, k, s, adr, usd, f_ok):
    w0 = max(0, k - 240)
    arr = L_u[w0:k + 1] if s == 1 else H_u[w0:k + 1]
    ext_val = float(np.nanmin(arr) if s == 1 else np.nanmax(arr))
    e = w0 + int(np.flatnonzero(arr == ext_val)[-1])
    rot_len = k - e
    if rot_len < 5:
        return None
    rot_size = s * (float(P_u[k]) - ext_val)
    av, bv = (float(AV_u[e + 1:k + 1].sum()), float(BV_u[e + 1:k + 1].sum())) if f_ok else (0.0, 0.0)
    rot_delta = s * (av - bv) / (av + bv) if av + bv > 0 else np.nan
    return dict(rot_len=rot_len, rot_size_pts=rot_size, rot_size_usd=rot_size * usd,
                rot_size_adr=rot_size / adr, rot_speed=(rot_size / adr) / rot_len, rot_delta=rot_delta)


def zigzag_day(u, P_u, AV_u, BV_u, pit0, pit1, adr, theta, f_ok):
    thr, valid = theta * adr, np.flatnonzero(~np.isnan(P_u[pit0:pit1]))
    if len(valid) == 0:
        return []
    m0 = pit0 + int(valid[0])
    d_cur, prev_m, prev_p = 0, m0, float(P_u[m0])
    hi_m, hi_p, lo_m, lo_p, ext_m, ext_p, ev = m0, prev_p, m0, prev_p, m0, prev_p, []

    def flow(a, b, sgn):
        if not f_ok:
            return np.nan
        av, bv = float(AV_u[a:b].sum()), float(BV_u[a:b].sum())
        return sgn * (av - bv) / (av + bv) if av + bv > 0 else np.nan

    def emit(c, n, em, ep, d_fin):
        if c + 60 <= 1379:
            ev.append(dict(u=u, k=c, theta=theta, n=n, ext_m=em, prev_m=prev_m,
                           leg_size=d_fin * (ep - prev_p) / adr, leg_delta=flow(prev_m, em + 1, d_fin),
                           retr_delta=flow(em + 1, c + 1, n), **{f'fwd_{h}': n * float(P_u[c + h] - P_u[c]) for h in H_OUT}))

    for m in range(m0 + 1, pit1):
        p = P_u[m]
        if np.isnan(p):
            continue
        p = float(p)
        if d_cur == 0:
            if p > hi_p: hi_m, hi_p = m, p
            if p < lo_p: lo_m, lo_p = m, p
            if p - lo_p >= thr - 1e-9:
                emit(m, 1, lo_m, lo_p, -1); prev_m, prev_p, d_cur, ext_m, ext_p = lo_m, lo_p, 1, m, p
            elif hi_p - p >= thr - 1e-9:
                emit(m, -1, hi_m, hi_p, 1); prev_m, prev_p, d_cur, ext_m, ext_p = hi_m, hi_p, -1, m, p
        elif d_cur == 1:
            if p > ext_p: ext_m, ext_p = m, p
            elif ext_p - p >= thr - 1e-9:
                emit(m, -1, ext_m, ext_p, 1); prev_m, prev_p, d_cur, ext_m, ext_p = ext_m, ext_p, -1, m, p
        else:
            if p < ext_p: ext_m, ext_p = m, p
            elif p - ext_p >= thr - 1e-9:
                emit(m, 1, ext_m, ext_p, -1); prev_m, prev_p, d_cur, ext_m, ext_p = ext_m, ext_p, 1, m, p
    return ev


def i0_table(df_rot, dates):
    rows, u_arr = [], df_rot['u'].to_numpy()
    groups = [('all', np.ones(len(df_rot), dtype=bool))] + [
        (kg, (df_rot['kind_group'] == kg).to_numpy()) for kg in ('prior_day', 'overnight', 'first_hour')]
    for gname, gm in groups:
        for pname, t0, t1 in HALVES:
            pm = gm & (dates[u_arr] >= t0) & (dates[u_arr] <= t1)
            ev_n, dt_n = int(pm.sum()), (int(df_rot.loc[pm, 'u'].nunique()) if pm.any() else 0)
            for col in ('rot_size_pts', 'rot_size_usd', 'rot_size_adr', 'rot_len'):
                qs = [float(x) for x in np.quantile(df_rot.loc[pm, col].to_numpy(), [0.25, 0.5, 0.75, 0.9])] if ev_n else [np.nan] * 4
                rows.append(dict(kind_group=gname, period=pname, metric=col, events=ev_n, dates=dt_n,
                                 p25=qs[0], p50=qs[1], p75=qs[2], p90=qs[3]))
    return rows


def i1_table(df_r, dates, usd, adr20):
    rows, df_b = [], df_r[df_r['has_break']]
    all_r, all_b = np.ones(len(df_r), dtype=bool), np.ones(len(df_b), dtype=bool)
    kg_groups = [('all', all_r, all_b)] + [
        (kg, (df_r['kind_group'] == kg).to_numpy(), (df_b['kind_group'] == kg).to_numpy()) for kg in ('prior_day', 'overnight', 'first_hour')]
    for feat, groups in [('rot_delta', kg_groups), ('rot_size_adr', [('all', all_r, all_b)]), ('rot_speed', [('all', all_r, all_b)])]:
        tc = 't_' + feat
        for gname, mr, mb in groups:
            for pfx, df_use, m_use in (('rej', df_r, mr), ('brk', df_b, mb)):
                for h in H_OUT:
                    col = f'{pfx}_{h}'
                    for tname, tv in (('top', 1.0), ('mid', 0.0), ('bot', -1.0)):
                        m = m_use & (df_use[tc] == tv).to_numpy()
                        rows.append(flat_row(dict(feature=feat, kind_group=gname, outcome=col, third=tname),
                                             summarize_series(df_use.loc[m, col].to_numpy(), df_use.loc[m, 'u'].to_numpy(), dates, usd, adr20)))
                    mt, mbot = m_use & (df_use[tc] == 1.0).to_numpy(), m_use & (df_use[tc] == -1.0).to_numpy()
                    rows.append(flat_row(dict(feature=feat, kind_group=gname, outcome=col, third='top_minus_bot'),
                                         summarize_diff(df_use.loc[mt, col].to_numpy(), df_use.loc[mt, 'u'].to_numpy(),
                                                        df_use.loc[mbot, col].to_numpy(), df_use.loc[mbot, 'u'].to_numpy(), dates, usd)))
    return rows


def i1b_table(df_r, usd):
    rows, df_b, lbls = [], df_r[df_r['has_break']], (('top', 1.0), ('mid', 0.0), ('bot', -1.0))
    for dn, dv in lbls:
        for sn, sv in lbls:
            mr = (df_r['t_rot_delta'] == dv) & (df_r['t_rot_size_adr'] == sv)
            mb = (df_b['t_rot_delta'] == dv) & (df_b['t_rot_size_adr'] == sv)
            rows.append(dict(delta_third=dn, size_third=sn,
                             rej_events=int(mr.sum()), rej_30_usd=float(df_r.loc[mr, 'rej_30'].mean() * usd) if mr.any() else np.nan,
                             brk_events=int(mb.sum()), brk_30_usd=float(df_b.loc[mb, 'brk_30'].mean() * usd) if mb.any() else np.nan))
    return rows


def i2_table(zz_by_theta, dates, usd, adr20):
    rows = []
    for theta in THETAS:
        df_z = pd.DataFrame(zz_by_theta[theta]).sort_values(['u', 'k']).reset_index(drop=True)
        df_z['t_leg_delta'], df_z['t_retr_delta'] = assign_thirds(df_z, 'leg_delta'), assign_thirds(df_z, 'retr_delta')
        u_z = df_z['u'].to_numpy()
        for h in H_OUT:
            col = f'fwd_{h}'
            rows.append(flat_row(dict(theta=theta, split='all', third='all', h=h),
                                 summarize_series(df_z[col].to_numpy(), u_z, dates, usd, adr20)))
            for feat in ('leg_delta', 'retr_delta'):
                tc = 't_' + feat
                for tname, tv in (('top', 1.0), ('bot', -1.0)):
                    m = (df_z[tc] == tv).to_numpy()
                    rows.append(flat_row(dict(theta=theta, split=feat, third=tname, h=h),
                                         summarize_series(df_z.loc[m, col].to_numpy(), u_z[m], dates, usd, adr20)))
                mt, mb = (df_z[tc] == 1.0).to_numpy(), (df_z[tc] == -1.0).to_numpy()
                rows.append(flat_row(dict(theta=theta, split=feat, third='top_minus_bot', h=h),
                                     summarize_diff(df_z.loc[mt, col].to_numpy(), u_z[mt],
                                                    df_z.loc[mb, col].to_numpy(), u_z[mb], dates, usd)))
    return rows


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
    counts = {k: 0 for k in ('with_levels', 'no_levels_diff_contract', 'no_levels_prev_lt_300',
                             'no_levels_missing_hlc', 'no_levels_nan_adr20', 'touches_total',
                             'touches_with_rot', 'touches_no_rot_lt_5min', 'touches_with_rot_delta', 'touches_with_break')}
    counts.update(rep_total=int((r.trade_date >= stage_c.D_REP).sum()),
                  usable_rep=int((dates >= stage_c.D_REP).sum()),
                  unusable_rep=int(((r.trade_date >= stage_c.D_REP) & ~r.usable).sum()))

    real_t, zz_by_theta = [], {th: [] for th in THETAS}
    for u, dt in enumerate(dates):
        if dt < stage_c.D_REP:
            continue
        adr = g['adr20'][u]
        if np.isnan(adr) or adr <= 0:
            counts['no_levels_nan_adr20'] += 1; continue
        P_u, H_u, L_u, AV_u, BV_u = g['P'][u], g['H'][u], g['L'][u], g['AV'][u], g['BV'][u]
        f_ok = dt >= FLOW_START[root]
        for th in THETAS:
            zz_by_theta[th].extend(zigzag_day(u, P_u, AV_u, BV_u, pit0, pit1, adr, th, f_ok))
        i = r_idx[dt]; prev = r.iloc[i - 1]
        if prev.contract != r.iloc[i].contract:
            counts['no_levels_diff_contract'] += 1; continue
        if prev.bars < 300:
            counts['no_levels_prev_lt_300'] += 1; continue
        ptd = prev.trade_date
        if ptd not in hl.index or ptd not in c_settle.index:
            counts['no_levels_missing_hlc'] += 1; continue
        counts['with_levels'] += 1
        lv = compute_levels(float(hl.at[ptd, 'H']), float(hl.at[ptd, 'L']), float(c_settle.at[ptd]), H_u, L_u, pit0)
        for lname in LEVELS:
            if lv[lname] is None:
                continue
            res = find_touch(P_u, H_u, L_u, lv[lname], pit0 + 60 if KIND_GROUP[lname] == 'first_hour' else pit0, pit1)
            if res is None or res[0] + 60 > 1379:
                continue
            k, s, _ = res
            counts['touches_total'] += 1
            rot = calc_rotation(P_u, H_u, L_u, AV_u, BV_u, k, s, adr, sp['usd'], f_ok)
            if rot is None:
                counts['touches_no_rot_lt_5min'] += 1
                rot = dict(rot_len=np.nan, rot_size_pts=np.nan, rot_size_usd=np.nan,
                           rot_size_adr=np.nan, rot_speed=np.nan, rot_delta=np.nan)
            else:
                counts['touches_with_rot'] += 1
                if not np.isnan(rot['rot_delta']):
                    counts['touches_with_rot_delta'] += 1
            rejs = {f'rej_{h}': -s * float(P_u[k + h] - P_u[k]) for h in H_OUT}
            m = find_break(P_u, H_u, k, s, lv[lname], pit1, sp['tick'])
            if m is not None:
                counts['touches_with_break'] += 1
            brks = {f'brk_{h}': (s * float(P_u[m + h] - P_u[m]) if m is not None else np.nan) for h in H_OUT}
            real_t.append(dict(u=u, level=lname, kind_group=KIND_GROUP[lname], k=k, s=s,
                               has_break=(m is not None), **rot, **rejs, **brks))

    df_r = pd.DataFrame(real_t).sort_values(['u', 'k', 'level']).reset_index(drop=True)
    for col in ('rot_delta', 'rot_size_adr', 'rot_speed'):
        df_r['t_' + col] = assign_thirds(df_r, col)
    counts['zz_events'] = {str(th): len(zz_by_theta[th]) for th in THETAS}
    i0 = i0_table(df_r[~df_r['rot_len'].isna()].copy(), dates)
    i1, i1b = i1_table(df_r, dates, sp['usd'], g['adr20']), i1b_table(df_r, sp['usd'])
    i2 = i2_table(zz_by_theta, dates, sp['usd'], g['adr20'])
    del g
    return dict(spec=sp, counts=counts, i0=i0, i1=i1, i1b=i1b, i2=i2)


def fm(x):
    return '' if x is None or (isinstance(x, float) and np.isnan(x)) else (f'{x:.3g}' if isinstance(x, float) else str(x))


def tbl(rows):
    cols = list(rows[0].keys())
    return '\n'.join(['| ' + ' | '.join(cols) + ' |', '|' + '---|' * len(cols)] +
                     ['| ' + ' | '.join(fm(r.get(c)) for c in cols) + ' |' for r in rows]) + '\n'


def render_md(J):
    m = ['# Gold and crude oil: stage I (2011-03-01..2018-12-31, DISCOVERY)', '',
         f"Look `{J['look']}`. Described only, zero counted tests. Raw dollars of real touches; flow from 2012-01-01 (GC) and 2013-01-01 (CL).", '']
    for root in ('GC', 'CL'):
        R = J[root]
        m += [f'## {root}', '', '### Counts', '', f"```json\n{json.dumps(R['counts'], indent=2)}\n```", '',
              '### I0: Rotation sizes and lengths', '', tbl(R['i0']),
              '### I1: Rotation delta, size, and speed thirds (raw USD)', '', tbl(R['i1']),
              '### I1b: Rotation delta x size (3x3, mean USD at h=30)', '', tbl(R['i1b']),
              '### I2: Level-free zigzag swings (pit hours, raw USD)', '', tbl(R['i2'])]
    open(OUT + '.md', 'w').write('\n'.join(m))


def selftest():
    ok = []
    chk = lambda name, cond: (ok.append(bool(cond)), print(('PASS ' if cond else 'FAIL ') + name, flush=True))
    dts, p0 = np.repeat(pd.Timestamp('2017-01-03').to_datetime64(), 12), stage_ab.off(8, 20)
    of = np.array([p0 + i for i in range(12)])
    c = np.array([105., 102., 100., 101., 100., 101., 102., 103., 104., 106., 107., 108.])
    h, l = c + 0.5, np.array([104., 101., 99., 100., 99., 100.5, 101.5, 102.5, 103.5, 105.5, 106.5, 107.5])
    av = np.array([10., 10., 10., 10., 10., 30., 30., 30., 30., 30., 99., 99.])
    bv = np.array([10., 10., 10., 10., 10., 10., 10., 10., 10., 10., 1., 1.])
    g1 = build_grid(dts, of, c, h, l, c, av + bv, bv, av)
    r_up = calc_rotation(g1['P'][0], g1['H'][0], g1['L'][0], g1['AV'][0], g1['BV'][0], p0 + 9, 1, 10.0, 10.0, True)
    c_mod, av_mod = c.copy(), av.copy(); c_mod[10], av_mod[10] = 999., 9999.
    g2 = build_grid(dts, of, c_mod, c_mod + 0.5, l, c_mod, av_mod + bv, bv, av_mod)
    r_up2 = calc_rotation(g2['P'][0], g2['H'][0], g2['L'][0], g2['AV'][0], g2['BV'][0], p0 + 9, 1, 10.0, 10.0, True)
    chk('rot s=+1 tie=latest, size, len, delta, no post-k change',
        r_up is not None and r_up['rot_len'] == 5 and abs(r_up['rot_size_pts'] - 7.0) < 1e-9
        and abs(r_up['rot_delta'] - 0.5) < 1e-9 and r_up == r_up2)
    chk('rot_len < 5 returns None', calc_rotation(g1['P'][0], g1['H'][0], g1['L'][0], g1['AV'][0], g1['BV'][0], p0 + 7, 1, 10.0, 10.0, True) is None)
    h_dn = np.array([100., 105., 108., 106., 108., 107., 106., 105., 104., 102., 101., 100.])
    c_dn = h_dn - 0.5
    g_dn = build_grid(dts, of, c_dn, h_dn, c_dn - 0.5, c_dn, av + bv, bv, av)
    r_dn = calc_rotation(g_dn['P'][0], g_dn['H'][0], g_dn['L'][0], g_dn['AV'][0], g_dn['BV'][0], p0 + 9, -1, 10.0, 10.0, True)
    chk('rot s=-1 tie=latest, size, delta',
        r_dn is not None and r_dn['rot_len'] == 5 and abs(r_dn['rot_size_pts'] - 6.5) < 1e-9 and abs(r_dn['rot_delta'] + 0.5) < 1e-9)
    z_of, z_c = np.arange(p0, p0 + 70), np.full(70, 100.0)
    z_c[1], z_c[2], z_c[3], z_c[4], z_c[5] = 101., 103., 104., 102., 101.5
    z_c[20], z_c[35], z_c[65] = 100.0, 99.0, 97.0
    z_av, z_bv = np.full(70, 10.), np.full(70, 10.)
    z_av[:4], z_bv[:4], z_av[4:6], z_bv[4:6] = 30., 10., 10., 30.
    gz = build_grid(np.repeat(pd.Timestamp('2017-01-03').to_datetime64(), 70), z_of, z_c, z_c, z_c, z_c, z_av + z_bv, z_bv, z_av)
    zv = zigzag_day(0, gz['P'][0], gz['AV'][0], gz['BV'][0], p0, p0 + 10, 10.0, 0.25, True)
    chk('zigzag confirm minute, finished leg, fwd_h sign',
        len(zv) == 2 and zv[0]['k'] == p0 + 2 and zv[0]['n'] == 1 and zv[1]['k'] == p0 + 5 and zv[1]['n'] == -1
        and zv[1]['ext_m'] == p0 + 3 and abs(zv[1]['leg_size'] - 0.4) < 1e-9 and abs(zv[1]['leg_delta'] - 0.5) < 1e-9
        and abs(zv[1]['retr_delta'] - 0.5) < 1e-9 and abs(zv[1]['fwd_15'] - 1.5) < 1e-9)
    rows_a = [dict(u=i, k=100, x=float(i)) for i in range(45)]
    rows_b = [dict(u=i, k=100, x=(999.0 if i == 44 else float(i))) for i in range(45)]
    ta, tb = assign_thirds(pd.DataFrame(rows_a), 'x'), assign_thirds(pd.DataFrame(rows_b), 'x')
    chk('thirds strictly causal', np.isnan(ta[39]) and not np.isnan(ta[40]) and np.array_equal(ta[:44], tb[:44], equal_nan=True))
    print('SELFTEST', 'PASS' if all(ok) else 'FAIL', f'{sum(ok)}/{len(ok)}', flush=True)
    return all(ok)


def run_all():
    assert os.path.exists(LOOK), f'Missing look marker {LOOK}'
    J = dict(look=open(LOOK).read().strip(), window='2011-03-01..2018-12-31')
    for root in ('GC', 'CL'):
        J[root] = process_market(root)
        print('done', root, flush=True)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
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
