"""Register row 457 amendment S: THE HOLD TEST (the user's D21 "hang on while buyers keep getting stuffed").
Same stage-1 trades (entry at the open after resolution + 1 tick, stop tol past the zone, cap 90 min / cut); only the EXIT differs:
X_TIME (cap), X_T1 / X_T2 (1x / 2x stop targets), X_HOLD (market exit 250 ms after a BIG order on OUR side is trapped), X_RAND (placebo:
exit at a random draw from X_HOLD's signal times, same session family). BIG main = prior-session p99.9 order size; described p99 and 70 lots, X_HOLD2.
S1: X_HOLD - X_RAND > 0; S2: X_HOLD vs X_TIME / X_T1 / X_T2 (Holm). Net points / ADR20, 5-day-block bootstrap. Prereg docs/LEVEL_FIGHT_MODEL_PREREG_20261211.md amendment S.
Usage: scratch/.venv/bin/python -W ignore scripts/tape_state/level_fight_hold.py --phase selftest | build | count | rand | fit"""
import os, sys, json
import numpy as np, pandas as pd
from multiprocessing import Pool
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import level_fight as F, level_fight_models as M, level_fight_trapped as Q, bubbles as BU, store
sys.path.insert(0, os.path.join(F.ROOT, 'scripts', 'quant')); import validate as V
L = F.L
TICK, COST, SLIP, LAT_US = 0.25, 1.0, 0.25, 250_000                       # 1 pt round trip (MNQ $2 RT at $2/pt, hr-005), 0.25 pt slip per stop / market exit
TRAP_K, TRAP_W_US, HOLD_MIN = 0.25, 120_000_000, F.HOLD                   # Q's trap: 0.25 R within 120 s; cap 90 min
SIZES = {'p999': None, 'p99': None, 'l70': 70.0}
N_DRAWS, SEED = 20, 45719
OUT1, OUT2 = os.path.join(M.OUT, 'hold_learn.parquet'), os.path.join(M.OUT, 'hold_rand.parquet')
TPATH = os.path.join(F.ROOT, 'scratch', 'msm', 'ticks')


def order_q(d):
    s = store.load_session(d)
    if s is None or len(s) < 1000: return d, (np.nan, np.nan)
    _, _, osd, oq, _ = BU.orders(s['ts_us'].to_numpy(np.int64), s['price'].to_numpy(float), s['size'].to_numpy(float), s['side'].to_numpy(np.int64))
    q = oq[osd != 0]
    return d, (float(np.quantile(q, 0.99)), float(np.quantile(q, 0.999))) if len(q) else (np.nan, np.nan)


def sim_exits(t, p, wd, entry, stop, stop_pts, sig_us):
    """One trade on its tick slice t / p (entry .. cap). sig_us: {name: exit-signal time or None}. Returns {arm: (net pts, exit us, kind)} plus the stop time."""
    st = np.flatnonzero(wd * (p - stop) <= 0); i_st = int(st[0]) if len(st) else None
    net = lambda px: wd * (px - entry) - COST
    stop_x = (net(p[i_st] - wd * SLIP), int(t[i_st]), 'STOP') if i_st is not None else None
    cap_x = (net(p[-1] - wd * SLIP), int(t[-1]), 'CAP')
    out = {'X_TIME': stop_x or cap_x}
    y = wd * (p - entry)
    for k, nm in ((1, 'X_T1'), (2, 'X_T2')):
        h = np.flatnonzero(y >= k * stop_pts + TICK); i_t = int(h[0]) if len(h) else None
        if i_t is not None and (i_st is None or i_t < i_st): out[nm] = (net(entry + wd * k * stop_pts), int(t[i_t]), 'TARGET')
        else: out[nm] = stop_x or cap_x
    for nm, s_us in sig_us.items():
        i_s = int(np.searchsorted(t, s_us, 'left')) if s_us is not None else len(t)
        if i_st is not None and i_st <= i_s: out[nm] = stop_x
        elif i_s < len(t): out[nm] = (net(p[i_s] - wd * SLIP), int(t[i_s]), 'SIGNAL')
        else: out[nm] = cap_x
    return out, (int(t[i_st]) if i_st is not None else None)


def our_trap_signals(ts, px, oe, osd, oq, ovw, e_us, cap_us, wd, R, thr):
    """Exit-signal time per size variant: the first our-side BIG order (ending in [entry, cap)) trapped, + LAT; X_HOLD2 = first our-side trap at which
    our-side traps since entry >= other-side traps since entry (main size)."""
    sel = (oe >= e_us) & (oe < cap_us); oe_, osd_, oq_, ovw_ = oe[sel], osd[sel], oq[sel], ovw[sel]; out = {}
    for nm, th in thr.items():
        big = oq_ >= th
        if not big.any():
            out[nm] = None
            if nm == 'p999': out['p999_h2'] = None                              # 12-11 fix: no BIG order -> X_HOLD2 holds to the stop / cap (look 1259 dropped these rows)
            continue
        tt = Q.trap_times(ts, px, oe_[big], osd_[big], ovw_[big], np.full(big.sum(), TRAP_K * R), TRAP_W_US, True)
        sd = osd_[big]; ok = (tt >= 0) & (tt < cap_us)
        mine = np.sort(tt[ok & (sd == wd)]); out[nm] = int(mine[0] + LAT_US) if len(mine) else None
        if nm == 'p999':
            oth = np.sort(tt[ok & (sd == -wd)]); h2 = None
            for j, tm in enumerate(mine):
                if j + 1 >= int(np.searchsorted(oth, tm, 'right')): h2 = int(tm + LAT_US); break
            out['p999_h2'] = h2
    return out


def episodes(tag='learn'):
    E = pd.read_parquet(os.path.join(M.OUT, f'{tag}_episodes.parquet'))
    E = E[E.res.isin(['BREAK', 'REJECT']) & E.entry.notna() & (E.stop_pts > 0)].copy()
    if 'void' in E: E = E[E.void != True]
    E['eid'] = E.td + '#' + E.t.astype(int).astype(str); E = E[~E.eid.duplicated(keep=False)]
    E['entry_s'] = (E.t_res + 1) * 60; E['cap_s'] = np.minimum(E.entry_s + HOLD_MIN * 60, E.entry_s + E.to_cut_min * 60); E['R'] = F.R_RES * E.adr
    return E[E.cap_s > E.entry_s].reset_index(drop=True)


def day_job(arg):
    d, thr, eps = arg
    s = store.load_session(d)
    if s is None or len(s) < 1000: return []
    ts, px = s['ts_us'].to_numpy(np.int64), s['price'].to_numpy(float)
    a0, a1, osd, oq, ovw = BU.orders(ts, px, s['size'].to_numpy(float), s['side'].to_numpy(np.int64)); k = osd != 0
    oe, osd, oq, ovw = ts[a1[k]], osd[k], oq[k], ovw[k]; t0 = store.session_open_utc_us(d); rows = []
    for e in eps:
        e_us, cap_us = t0 + int(e['entry_s']) * 1_000_000, t0 + int(e['cap_s']) * 1_000_000
        a = int(np.searchsorted(ts, e_us, 'left')); z = int(np.searchsorted(ts, cap_us, 'right'))
        if z - a < 2: continue
        sig = our_trap_signals(ts, px, oe, osd, oq, ovw, e_us, cap_us, int(e['win_dir']), float(e['R']), thr)
        names = {'p999': 'X_HOLD', 'p99': 'X_HOLD_p99', 'l70': 'X_HOLD_l70', 'p999_h2': 'X_HOLD2'}
        ex, st_us = sim_exits(ts[a:z], px[a:z], int(e['win_dir']), float(e['entry']), float(e['stop']), float(e['stop_pts']), {names[n]: v for n, v in sig.items()})
        r = {'eid': e['eid'], 'td': d, 'e_us': e_us, 'cap_us': cap_us, 'stop_us': st_us, 'sig_us': sig.get('p999'), 'thr': thr['p999']}
        for arm, (pts, xu, kind) in ex.items(): r[arm] = pts; r[arm + '_kind'] = kind; r[arm + '_us'] = xu
        r['stop_net'] = ex['X_TIME'][0] if ex['X_TIME'][2] == 'STOP' else np.nan; r['cap_net'] = float(int(e['win_dir']) * (px[z - 1] - wd_slip(int(e['win_dir'])) - float(e['entry'])) - COST)
        rows.append(r)
    return rows


def wd_slip(wd): return wd * SLIP


def thresholds(tds):
    allx = sorted(f[:-8] for f in os.listdir(os.path.join(TPATH, 'NQ')) if f.endswith('.parquet') and f[:4].isdigit())
    back = {d: allx[max(0, allx.index(d) - 4):allx.index(d)][::-1] for d in tds if d in allx and allx.index(d) > 0}
    with Pool(4, initializer=L._init, initargs=(TPATH,)) as P: QQ = dict(P.map(order_q, sorted(set(x for v in back.values() for x in v)), chunksize=4))
    prev = {d: next((x for x in v if np.isfinite(QQ.get(x, (np.nan,))[0])), None) for d, v in back.items()}   # nearest earlier REAL session (Q's Monday fix)
    return {d: {'p999': QQ[x][1], 'p99': QQ[x][0], 'l70': 70.0} for d, x in prev.items() if x is not None}


def build():
    print('look', F.log_look('Row 457 amendment S build: exit paths (time / 1x / 2x target / our-side trapped big order) for stage-1 LEARN trades, outcomes computed in the same pass',
                             'NQ ticks 2023-04-04..2025-06-30 (LEARN)', 0), flush=True)
    E = episodes(); TH = thresholds(sorted(E.td.unique()))
    t9 = np.array([v['p999'] for v in TH.values()]); t1 = np.array([v['p99'] for v in TH.values()])
    print('BIG p99.9 (prior session): median', np.median(t9), 'p10', np.percentile(t9, 10), 'p90', np.percentile(t9, 90), '| p99 median', np.median(t1), flush=True)
    cols = ['eid', 'entry_s', 'cap_s', 'win_dir', 'entry', 'stop', 'stop_pts', 'R']
    args = [(d, TH[d], g[cols].to_dict('records')) for d, g in E.groupby('td') if d in TH]
    print('days', len(args), 'trades', sum(len(a[2]) for a in args), 'of', len(E), flush=True); rows = []
    with Pool(4, initializer=L._init, initargs=(TPATH,)) as P:
        for n, r in enumerate(P.imap(day_job, args, chunksize=2)):
            rows += r
            if n % 100 == 0: print('days', n, 'rows', len(rows), flush=True)
    out = pd.DataFrame(rows).merge(E[['eid', 'sess', 'touch_n', 'res', 'adr', 'win_dir', 'entry', 'stop_pts']], on='eid', how='inner', validate='one_to_one')
    out.to_parquet(OUT1); print('saved', len(out), flush=True)


def count():
    """S0 before outcomes: trades, threshold, share with an our-side trap signal before the cap, MDE from the pre-outcome risk scale. No net column is read."""
    X = pd.read_parquet(OUT1, columns=['eid', 'td', 'sess', 'e_us', 'cap_us', 'sig_us', 'thr', 'stop_pts', 'adr'])
    risk = (X.stop_pts / X.adr); n = len(X); nd = X.td.nunique()
    r = {'trades': n, 'days': nd, 'by_sess': X.sess.value_counts().to_dict(), 'thr_p999_median': float(X.thr.median()),
         'share_with_signal': float(X.sig_us.notna().mean()), 'by_sess_signal': X.groupby('sess').sig_us.apply(lambda v: float(v.notna().mean())).to_dict(),
         'median_signal_min': float(((X.sig_us - X.e_us) / 60e6).median()), 'median_cap_min': float(((X.cap_us - X.e_us) / 60e6).median()),
         'risk_scale_adr_median': float(risk.median()),
         'mde_adr_paired': float(2.8 * risk.median() * 0.5 / np.sqrt(n) * np.sqrt(n / nd) ** 0.5 * 1.5)}   # paired-diff sd ~ half the risk scale, day clustering
    json.dump(r, open(os.path.join(M.OUT, 'hold_count.json'), 'w'), indent=1); print(json.dumps(r, indent=1))


def rand_job(arg):
    d, items = arg
    s = store.load_session(d)
    if s is None: return []
    ts, px = s['ts_us'].to_numpy(np.int64), s['price'].to_numpy(float); out = []
    for eid, wd, entry, cap_us, st_us, st_net, cap_net, xs in items:
        v = []
        for x in xs:
            if st_us is not None and st_us == st_us and st_us <= x: v.append(st_net)
            elif x >= cap_us: v.append(cap_net)
            else:
                i = int(np.searchsorted(ts, x, 'left')); v.append(wd * (px[min(i, len(px) - 1)] - wd * SLIP - entry) - COST)
        out.append({'eid': eid, 'X_RAND': float(np.mean(v)), 'X_RAND_sd': float(np.std(v))})
    return out


def rand():
    X = pd.read_parquet(OUT1); rng = np.random.default_rng(SEED)
    X['off'] = np.where(X.sig_us.notna(), X.sig_us - X.e_us, X.cap_us - X.e_us)
    pools = {s: g.off.to_numpy() for s, g in X.groupby('sess')}; items = {}
    for r in X.sort_values('eid').itertuples():
        xs = (r.e_us + rng.choice(pools[r.sess], N_DRAWS)).astype(np.int64)
        st = None if pd.isna(r.stop_us) else int(r.stop_us)
        items.setdefault(r.td, []).append((r.eid, int(r.win_dir), float(r.entry), int(r.cap_us), st, float(r.stop_net) if st is not None else np.nan, float(r.cap_net), xs))
    rows = []
    with Pool(4, initializer=L._init, initargs=(TPATH,)) as P:
        for r in P.imap(rand_job, sorted(items.items()), chunksize=4): rows += r
    pd.DataFrame(rows).to_parquet(OUT2); print('rand saved', len(rows), flush=True)


def boot(D, col, reps=2000, blk=5, seed=7):
    """Paired mean of col (per trade) with a 5-day moving-block bootstrap over trading days: (mean, lo, hi, p two-sided)."""
    g = D.groupby('td')[col].agg(['sum', 'count']).sort_index(); S, C = g['sum'].to_numpy(), g['count'].to_numpy(); nd = len(g)
    rng = np.random.default_rng(seed); nb = int(np.ceil(nd / blk)); m = S.sum() / C.sum(); bs = np.empty(reps)
    for k in range(reps):
        st = rng.integers(0, nd - blk + 1, nb); idx = (st[:, None] + np.arange(blk)).ravel()[:nd]; bs[k] = S[idx].sum() / C[idx].sum()
    lo, hi = np.percentile(bs, [2.5, 97.5]); p = float(min(1.0, 2 * min((bs <= 0).mean(), (bs >= 0).mean())))
    return [round(float(m), 5), round(float(lo), 5), round(float(hi), 5), round(p, 4)]


def arm_stats(v):
    w, l = v[v > 0], v[v <= 0]; srt = np.sort(v)[::-1]; top = srt[:max(1, len(v) // 10)]
    return {'n': int(len(v)), 'mean_pts': round(float(v.mean()), 3), 'median_pts': round(float(np.median(v)), 3), 'win_rate': round(float((v > 0).mean()), 4),
            'avg_win': round(float(w.mean()), 2) if len(w) else None, 'avg_loss': round(float(l.mean()), 2) if len(l) else None,
            'top10_share_of_gains': round(float(top[top > 0].sum() / w.sum()), 3) if len(w) else None}


def fit():
    print('look', F.log_look('Row 457 amendment S fit: S1 X_HOLD vs X_RAND, S2 vs time / 1x / 2x target (Holm), described splits', 'hold_learn + hold_rand (LEARN)', 0), flush=True)
    X = pd.read_parquet(OUT1).merge(pd.read_parquet(OUT2), on='eid', how='inner', validate='one_to_one')
    arms = ['X_TIME', 'X_T1', 'X_T2', 'X_HOLD', 'X_RAND', 'X_HOLD_p99', 'X_HOLD_l70', 'X_HOLD2']
    for a in arms: X[a + '_a'] = X[a] / X.adr
    def block(D):
        r = {'arms_pts': {a: arm_stats(D[a].to_numpy()) for a in arms}, 'exit_kinds': {a: D[a + '_kind'].value_counts().to_dict() for a in arms if a + '_kind' in D}}
        for b in ['X_RAND', 'X_TIME', 'X_T1', 'X_T2']:
            D['_d'] = D.X_HOLD_a - D[b + '_a']; r['HOLD_minus_' + b] = boot(D, '_d')
        for a in ['X_HOLD_p99', 'X_HOLD_l70', 'X_HOLD2']:
            for b in ['X_TIME', 'X_T2']: D['_d'] = D[a + '_a'] - D[b + '_a']; r[a + '_minus_' + b] = boot(D, '_d', reps=500)
        return r
    out = {'ALL': block(X.copy())}
    ps = [out['ALL']['HOLD_minus_' + b][3] for b in ['X_TIME', 'X_T1', 'X_T2']]; out['S2_holm'] = dict(zip(['X_TIME', 'X_T1', 'X_T2'], [round(float(x), 4) for x in V.holm(ps)]))
    out['S1_pass'] = bool(out['ALL']['HOLD_minus_X_RAND'][1] > 0)
    out['S2_pass'] = {k: bool(v < 0.05 and out['ALL']['HOLD_minus_' + k][0] > 0) for k, v in out['S2_holm'].items()}
    for nm, m in [('RTH', X.sess == 'RTH'), ('GLX', X.sess == 'GLX'), ('touch2', X.touch_n == 2), ('BREAK', X.res == 'BREAK'), ('REJECT', X.res == 'REJECT')]:
        out[nm] = block(X[m].copy())
    json.dump(out, open(os.path.join(M.OUT, 'hold_fit.json'), 'w'), indent=1)
    for k in ['ALL', 'RTH', 'GLX', 'touch2', 'BREAK', 'REJECT']:
        print(k, json.dumps({kk: vv for kk, vv in out[k].items() if kk.startswith(('HOLD_', 'X_HOLD'))}), flush=True)
        print('  arms', json.dumps({a: (s['mean_pts'], s['median_pts'], s['win_rate'], s['avg_win'], s['avg_loss']) for a, s in out[k]['arms_pts'].items()}), flush=True)
    print('S1_pass', out['S1_pass'], 'S2_holm', out['S2_holm'], 'S2_pass', out['S2_pass'])


def selftest():
    ok = []
    t = np.arange(0, 20) * 1_000_000; p = np.array([100, 101, 102, 103, 104, 105, 106, 107, 108, 109, 110, 110.25, 111, 111, 111, 111, 111, 111, 111, 111.5], float)
    ex, st = sim_exits(t, p, 1, 100.0, 95.0, 5.0, {'H': None})
    ok.append(('long: 2x target fills at 110 (net 9) on the first tick 1 tick through', ex['X_T2'][0] == 9.0 and ex['X_T2'][2] == 'TARGET'))
    ok.append(('long: 1x target at 105 needs 105.25: first at 106 -> net 4', ex['X_T1'][0] == 4.0))
    ok.append(('long: time exit at the last tick less slip and cost', abs(ex['X_TIME'][0] - (111.5 - .25 - 100 - 1)) < 1e-9 and ex['H'][2] == 'CAP' and st is None))
    p2 = np.array([100, 99, 97, 94.5, 96, 104, 112, 112], float); t2 = np.arange(8) * 1_000_000
    ex2, st2 = sim_exits(t2, p2, 1, 100.0, 95.0, 5.0, {'H': int(1.5e6), 'G': int(5e6)})
    ok.append(('long: stop fills at the first tick through it (94.5) less slip', abs(ex2['X_TIME'][0] - (94.5 - .25 - 100 - 1)) < 1e-9 and st2 == 3_000_000 and ex2['X_T2'][2] == 'STOP'))
    ok.append(('signal before the stop exits at the next tick (97) less slip', abs(ex2['H'][0] - (97 - .25 - 100 - 1)) < 1e-9 and ex2['H'][2] == 'SIGNAL'))
    ok.append(('signal after the stop -> the stop', ex2['G'][2] == 'STOP'))
    p3 = 200 - (p - 100); ex3, _ = sim_exits(t, p3, -1, 200.0, 205.0, 5.0, {})
    ok.append(('short mirrors long (2x target net 9)', ex3['X_T2'][0] == 9.0))
    # our-side trap: long (wd +1); a 50-lot BUY ends at 1 s with vwap 100, price hits 99 at 2 s (R 4 -> depth 1) -> trapped -> signal 2.25 s
    ts = np.array([0, 1, 2, 3, 4, 5]) * 1_000_000; px = np.array([100, 100, 99, 99, 98, 98], float)
    oe = np.array([1_000_000, 500_000]); osd = np.array([1, -1]); oq = np.array([50.0, 60.0]); ovw = np.array([100.0, 100.0])
    s = our_trap_signals(ts, px, oe, osd, oq, ovw, 0, 5_000_000, 1, 4.0, {'p999': 40.0, 'p99': 10.0, 'l70': 70.0})
    ok.append(('our-side BUY trapped at 2 s -> signal 2.25 s; the 60-lot SELL (other side) moving in its favour is ignored', s['p999'] == 2_250_000 and s['l70'] is None))
    ok.append(('X_HOLD2: 1 our-side trap vs 0 other-side -> exits at the same signal', s['p999_h2'] == 2_250_000))
    for nm, v in ok: print(('PASS ' if v else 'FAIL ') + nm)
    print(f'{sum(v for _, v in ok)}/{len(ok)}'); return all(v for _, v in ok)


if __name__ == '__main__':
    ph = sys.argv[sys.argv.index('--phase') + 1] if '--phase' in sys.argv else 'selftest'
    {'selftest': selftest, 'build': build, 'count': count, 'rand': rand, 'fit': fit}[ph]()
