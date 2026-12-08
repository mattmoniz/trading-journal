"""Gold / crude oil stage F: announcement windows and volatility filter (DISCOVERY 2011-03-01..2018-12-31, described only).
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/stage_f.py <selftest|run>"""
import json, os, sys
import numpy as np, pandas as pd

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(REPO, 'scripts', 'gold_crude'))
import stage_ab, stage_c  # noqa: E402

OUT = f'{REPO}/reports/gold_crude_stage_f_2026-12-08'
FOMC_CSV = f'{REPO}/scripts/quant/data/fomc_scheduled_2010_2025.csv'


def release_mask(g, T):
    """True where minute T range >= 2/3 quantile of prior 60 usable dates (>=40 valid)."""
    U = len(g['dates'])
    rng = np.where(np.isnan(g['H'][:, T]), 0.0, g['H'][:, T] - g['L'][:, T])
    out = np.zeros(U, dtype=bool)
    for u in range(40, U):
        out[u] = rng[u] >= np.quantile(rng[max(0, u - 60):u], 2.0 / 3.0)
    return out


def active_mask(g):
    """True where mean full-date range of prior 5 usable dates > median of prior 60 (>=40 valid)."""
    U = len(g['dates'])
    fr = np.nanmax(g['H'], axis=1) - np.nanmin(g['L'], axis=1)
    out = np.zeros(U, dtype=bool)
    for u in range(40, U):
        out[u] = np.mean(fr[u - 5:u]) > np.median(fr[max(0, u - 60):u])
    return out


def run_f1_group(g, u_list, T_list, w, usd):
    """Simulate F1 pre-announcement range break for (u, T) pairs at wait w."""
    H, L, P = g['H'], g['L'], g['P']
    drop_oob, drop_lt10, no_tr = 0, 0, 0
    ev_u, tr_u, pnls, helds, stops = [], [], [], [], []
    for u, T in zip(u_list, T_list):
        if T < 30 or T + 60 > 1379:
            drop_oob += 1
            continue
        hs, ls = H[u, T - 30:T], L[u, T - 30:T]
        if int(np.sum(~np.isnan(hs))) < 10:
            drop_lt10 += 1
            continue
        ev_u.append(u)
        r_hi, r_lo = float(np.nanmax(hs)), float(np.nanmin(ls))
        mid = 0.5 * (r_hi + r_lo)
        side, em = 0, -1
        for m in range(T + w, T + 46):
            if not np.isnan(H[u, m]):
                pm = P[u, m]
                if pm > r_hi:
                    side, em = 1, m
                    break
                if pm < r_lo:
                    side, em = -1, m
                    break
        if side == 0:
            no_tr += 1
            continue
        entry = float(P[u, em])
        ex_m, stopped = T + 60, False
        for n in range(em + 1, T + 61):
            pn = P[u, n]
            if (side == 1 and pn < mid) or (side == -1 and pn > mid):
                ex_m, stopped = n, True
                break
        ex_p = float(P[u, ex_m])
        tr_u.append(u)
        pnls.append(side * (ex_p - entry) * usd)
        helds.append(ex_m - em)
        stops.append(stopped)
    return dict(drop_oob=drop_oob, drop_lt10=drop_lt10, no_trade=no_tr, ev_u=np.array(ev_u, dtype=int),
                tr_u=np.array(tr_u, dtype=int), pnls=np.array(pnls, dtype=float),
                helds=np.array(helds, dtype=float), stops=np.array(stops, dtype=bool))


def summarize_f1(group, w, res, dates, costs):
    """Build summary dict for one F1 group + wait (or F2a split)."""
    ev_u, tr_u, pnls = res['ev_u'], res['tr_u'], res['pnls']
    n_ev, n_tr = len(ev_u), len(tr_u)
    mu = float(np.mean(pnls)) if n_tr else np.nan
    dm = pd.Series(pnls).groupby(tr_u, sort=True).mean().to_numpy() if n_tr else np.array([])
    ci = stage_c.ci90(dm)
    halves = {}
    for hname, t0, t1 in stage_c.HALVES[1:]:
        mh = (dates[tr_u] >= t0) & (dates[tr_u] <= t1) if n_tr else np.zeros(0, dtype=bool)
        halves[hname] = float(np.mean(pnls[mh])) if mh.any() else np.nan
    row = dict(group=group, w=w, events=n_ev, trades=n_tr, drop_oob=res['drop_oob'], drop_lt10=res['drop_lt10'],
               no_trade=res['no_trade'], trade_share=(n_tr / n_ev) if n_ev else np.nan, gross_usd=mu)
    for c in costs:
        row[f'net_{c:g}'] = (mu - c) if not np.isnan(mu) else np.nan
    row.update(share_pos=float(np.mean(pnls > 0)) if n_tr else np.nan,
               med_held_min=float(np.median(res['helds'])) if n_tr else np.nan,
               share_mid_stop=float(np.mean(res['stops'])) if n_tr else np.nan,
               ci90_lo=ci[0], ci90_hi=ci[1],
               h1_gross=halves[stage_c.HALVES[1][0]], h2_gross=halves[stage_c.HALVES[2][0]])
    return row


def load_fomc():
    """Load scheduled FOMC dates <= 2018-12-31 using event_date and release_et."""
    f = pd.read_csv(FOMC_CSV)
    f = f[f['event_date'] <= '2018-12-31'].copy()
    assert f['event_date'].max() <= '2018-12-31'
    out = {}
    for _, row in f.iterrows():
        hh, mm = map(int, str(row['release_et']).split(':'))
        out[pd.Timestamp(row['event_date'])] = stage_ab.off(hh, mm)
    return out


def build_events(root, g, fomc_map):
    """Return list of (group_name, u_array, T_array) for reported window D_REP..D1."""
    dates = g['dates']
    rep = dates >= stage_c.D_REP
    assert int(np.flatnonzero(rep)[0]) >= 40, 'need >=40 prior usable dates for D_REP'
    evs = []
    if root == 'GC':
        for label, hh, mm in (('GC_0830', 8, 30), ('GC_1000', 10, 0)):
            T = stage_ab.off(hh, mm)
            rel = release_mask(g, T)
            for tag, m in (('RELEASE', rep & rel), ('OTHER', rep & ~rel)):
                us = np.flatnonzero(m)
                evs.append((f'{label}_{tag}', us, np.full(len(us), T, dtype=int)))
        us_fed, ts_fed = [], []
        for u in np.flatnonzero(rep):
            d = dates[u]
            if d in fomc_map:
                us_fed.append(u)
                ts_fed.append(fomc_map[d])
        evs.append(('GC_Fed', np.array(us_fed, dtype=int), np.array(ts_fed, dtype=int)))
    else:
        T_wed = stage_ab.off(10, 30)
        us_wed = np.flatnonzero(rep & (dates.dayofweek == 2))
        evs.append(('CL_Wed_1030', us_wed, np.full(len(us_wed), T_wed, dtype=int)))
        T_830 = stage_ab.off(8, 30)
        rel = release_mask(g, T_830)
        for tag, m in (('RELEASE', rep & rel), ('OTHER', rep & ~rel)):
            us = np.flatnonzero(m)
            evs.append((f'CL_0830_{tag}', us, np.full(len(us), T_830, dtype=int)))
    return evs


def run_f2b(root, g, act, usd):
    """Stage C pit-hours 30-minute carry split by ACTIVE / QUIET."""
    dates = g['dates']
    rep = dates >= stage_c.D_REP
    K = 1380 // 30
    mv = np.column_stack([stage_c.win_move(g, i * 30, (i + 1) * 30) for i in range(K)])
    s0, s1 = next((a, b) for k, a, b in stage_c.C2_BLOCKS[root] if k == 'pit')
    valid_i = [i for i in range(K - 1) if i * 30 >= s0 and (i + 2) * 30 <= s1]
    rows = []
    for reg, rmask in (('ACTIVE', act), ('QUIET', ~act)):
        xs, us, zeros = [], [], 0
        for i in valid_i:
            mb = rep & rmask & ~np.isnan(mv[:, i]) & ~np.isnan(mv[:, i + 1])
            zeros += int((mb & (mv[:, i] == 0)).sum())
            nz = mb & (mv[:, i] != 0)
            if nz.any():
                xs.append(np.sign(mv[nz, i]) * mv[nz, i + 1] * usd)
                us.append(np.flatnonzero(nz))
        x_all = np.concatenate(xs) if xs else np.array([])
        u_all = np.concatenate(us) if us else np.array([], dtype=int)
        order = np.argsort(u_all, kind='stable')
        x_all, u_all = x_all[order], u_all[order]
        dm = pd.Series(x_all).groupby(u_all, sort=True).mean().to_numpy() if len(x_all) else np.array([])
        ci = stage_c.ci90(dm)
        halves = {}
        for hname, t0, t1 in stage_c.HALVES[1:]:
            mh = (dates[u_all] >= t0) & (dates[u_all] <= t1) if len(x_all) else np.zeros(0, dtype=bool)
            halves[hname] = float(np.mean(x_all[mh])) if mh.any() else np.nan
        rows.append(dict(market=root, regime=reg, pairs=int(len(x_all)), zero_skipped=zeros, dates=int(len(dm)),
                         gross_usd=float(np.mean(x_all)) if len(x_all) else np.nan, ci90_lo=ci[0], ci90_hi=ci[1],
                         h1_gross=halves[stage_c.HALVES[1][0]], h2_gross=halves[stage_c.HALVES[2][0]]))
    return rows


def fm(x):
    return '' if x is None or (isinstance(x, float) and np.isnan(x)) else (f'{x:.4g}' if isinstance(x, float) else str(x))


def tbl(rows):
    if not rows:
        return '(none)\n'
    cols = list(rows[0].keys())
    return '\n'.join(['| ' + ' | '.join(cols) + ' |', '|' + '---|' * len(cols)] +
                     ['| ' + ' | '.join(fm(r.get(c)) for c in cols) + ' |' for r in rows]) + '\n'


def render_md(J):
    m = ['# Gold and crude oil: stage F, announcement windows (2011-03-01..2018-12-31, DISCOVERY)', '',
         f"Look `{J['look']}`. Described only, zero counted tests. FOMC uses `event_date` and `release_et` (ET) from `scripts/quant/data/fomc_scheduled_2010_2025.csv`.",
         '']
    for root in ('GC', 'CL'):
        R = J[root]
        m += [f'## {root} (usable sessions: {R["usable_sessions_rep"]} reported, {R["usable_sessions_total"]} loaded)',
              '', '### F1: Break of pre-announcement range (w = 0, 2, 5)', '', tbl(R['f1']),
              '### F2(a): F1 at w = 2 split ACTIVE / QUIET', '', tbl(R['f2a'])]
    m += ['## F2(b): Pit-hours 30-minute carry split ACTIVE / QUIET', '', tbl(J['f2b'])]
    open(OUT + '.md', 'w').write('\n'.join(m))


def selftest():
    ok = []
    chk = lambda name, cond: (ok.append(bool(cond)), print(('PASS ' if cond else 'FAIL ') + name, flush=True))
    dts = np.repeat(pd.Timestamp('2017-01-03').to_datetime64(), 14)
    T = 100
    of = np.array([70, 73, 76, 79, 82, 85, 88, 91, 94, 97, T + 1, T + 2, T + 6, T + 7])
    o = np.full(14, 102.0)
    h = np.concatenate([np.full(10, 104.0), np.array([105.5, 103.5, 102.5, 102.5])])
    l = np.concatenate([np.full(10, 100.0), np.array([101.5, 101.5, 100.5, 98.5])])
    c = np.concatenate([np.full(10, 102.0), np.array([105.0, 103.0, 101.0, 99.0])])
    z = np.zeros(14)
    g1 = stage_c.build_grid(dts, of, o, h, l, c, z, z, z)
    r0 = run_f1_group(g1, [0], [T], 0, 10.0)
    r5 = run_f1_group(g1, [0], [T], 5, 10.0)
    chk('w=0 takes T+1 break, mid exit at T+6',
        len(r0['pnls']) == 1 and r0['pnls'][0] == -40.0 and r0['helds'][0] == 5 and bool(r0['stops'][0]))
    chk('w=5 misses T+1 break, takes later T+7 break',
        len(r5['pnls']) == 1 and r5['pnls'][0] == 0.0 and r5['helds'][0] == 53 and (not bool(r5['stops'][0])))
    g_miss = stage_c.build_grid(dts[:13], of[:13], o[:13], h[:13], l[:13], c[:13], z[:13], z[:13], z[:13])
    chk('w=5 has no trade when no minute >= T+5 closes beyond R',
        len(run_f1_group(g_miss, [0], [T], 5, 10.0)['pnls']) == 0)
    c_mod, h_mod, l_mod = c.copy(), h.copy(), l.copy()
    c_mod[13], h_mod[13], l_mod[13] = 999.0, 999.0, 1.0
    g2 = stage_c.build_grid(dts, of, o, h_mod, l_mod, c_mod, z, z, z)
    r0_mod = run_f1_group(g2, [0], [T], 0, 10.0)
    chk('no bar after exit minute changes trade',
        np.array_equal(r0['pnls'], r0_mod['pnls']) and np.array_equal(r0['helds'], r0_mod['helds']) and np.array_equal(r0['stops'], r0_mod['stops']))
    dts_m = pd.date_range('2017-01-01', periods=61, freq='B').to_numpy('datetime64[D]')
    H_m, L_m = np.full((61, 1380), np.nan), np.full((61, 1380), np.nan)
    H_m[:, 100] = np.arange(1, 62, dtype=float)
    L_m[:, 100] = 0.0
    H_m[55:61, 100] = 0.0
    g_m1 = dict(dates=pd.DatetimeIndex(dts_m), H=H_m, L=L_m)
    H_m2 = H_m.copy(); H_m2[60, 100] = 1e6
    g_m2 = dict(dates=pd.DatetimeIndex(dts_m), H=H_m2, L=L_m)
    rel1, rel2 = release_mask(g_m1, 100), release_mask(g_m2, 100)
    H_m3 = H_m.copy(); H_m3[59, 100] = 1e6
    g_m3 = dict(dates=pd.DatetimeIndex(dts_m), H=H_m3, L=L_m)
    act1, act2, act3 = active_mask(g_m1), active_mask(g_m2), active_mask(g_m3)
    chk('RELEASE and ACTIVE use earlier dates only',
        (not rel1[60]) and rel2[60] and np.array_equal(rel1[:60], rel2[:60]) and
        (not act1[60]) and (not act2[60]) and (not act3[59]) and act3[60] and np.array_equal(act1[:60], act3[:60]))
    print('SELFTEST', 'PASS' if all(ok) else 'FAIL', f'{sum(ok)}/{len(ok)}', flush=True)
    return all(ok)


def run_all():
    assert os.path.exists('scratch/gold_crude/stage_f_look.txt')
    look = open('scratch/gold_crude/stage_f_look.txt').read().strip()
    fomc_map = load_fomc()
    J = dict(look=look, window='2011-03-01..2018-12-31', fomc_csv_rows_le_2018=len(fomc_map), f2b=[])
    for root in ('GC', 'CL'):
        sp = stage_ab.spec(root)
        costs = sp['levels'] + [12.0]
        d = stage_c.load_bars(root)
        r = stage_ab.sessions(root, d)
        r = r[(r.trade_date >= stage_c.D0) & (r.trade_date <= stage_c.D1)]
        u_dates = r.trade_date[r.usable]
        _, of = stage_ab.clock(d.index)
        sel = d.trade_date.isin(u_dates).to_numpy() & (of < 1380)
        g = stage_c.build_grid(d.trade_date.to_numpy('datetime64[D]')[sel], of[sel],
                               *(d[k].to_numpy()[sel] for k in ('open', 'high', 'low', 'close', 'volume', 'bid_volume', 'ask_volume')))
        del d, r, sel, of
        act = active_mask(g)
        evs = build_events(root, g, fomc_map)
        f1_rows, f2a_rows = [], []
        for gname, us, Ts in evs:
            for w in (0, 2, 5):
                f1_rows.append(summarize_f1(gname, w, run_f1_group(g, us, Ts, w, sp['usd']), g['dates'], costs))
            for reg, rflag in (('ACTIVE', True), ('QUIET', False)):
                m = act[us] == rflag
                f2a_rows.append(summarize_f1(f'{gname}_{reg}', 2, run_f1_group(g, us[m], Ts[m], 2, sp['usd']), g['dates'], costs))
        J['f2b'].extend(run_f2b(root, g, act, sp['usd']))
        J[root] = dict(spec=sp, costs=costs, usable_sessions_total=len(g['dates']),
                       usable_sessions_rep=int((g['dates'] >= stage_c.D_REP).sum()),
                       f1=f1_rows, f2a=f2a_rows)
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
