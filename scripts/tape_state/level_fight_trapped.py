"""Register row 457 amendment Q: THE TRAPPED BIG ORDER (the user's D10 "buyers get stuffed").
A big 1 ms order on the side losing the recoil is TRAPPED when price trades 0.25 R through its VWAP (against it) within 120 s, before 0.25 R in its favour.
TRAP_NET at the end of fight minute u = sum of (-side * bd) over orders trapped by then (> 0 = trapped against the break -> the break side should win).
Q1: on REAL attempt-2 episode-minutes, logistic held_break ~ POS + sign(TRAP_NET); Q2 FAKE attempt 2s; Q3 REAL attempt 1s. Q0 counts before outcomes.
Prereg docs/LEVEL_FIGHT_MODEL_PREREG_20261211.md amendment Q.
Usage: scratch/.venv/bin/python -W ignore scripts/tape_state/level_fight_trapped.py --phase selftest | build | count | fit"""
import os, sys, json
import numpy as np, pandas as pd
from multiprocessing import Pool
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import level_fight as F, level_fight_inputs as FI, level_fight_models as M, level_fight_rounds_seq as RS_, bubbles as BU, store
L = F.L
MIN_US, LAG = FI.MIN_US, FI.ORDER_LAG_US
VARIANTS = {'main': (0.25, 120, None), 'k15': (0.15, 120, None), 'k40': (0.40, 120, None), 'w60': (0.25, 60, None), 'w300': (0.25, 300, None),
            'l30': (0.25, 120, 30), 'l70': (0.25, 120, 70), 'late': (0.25, 300, None)}
NO_FIRST = {'late'}                                                          # addendum 2: trapped even if the order was in profit first                 # (trap depth in R, window s, fixed lot size or None = the BIG_IMB threshold)
GROUPS = {'A2_REAL': 'a2_real_hazard', 'A2_FAKE': 'a2_fake_hazard', 'A1_REAL': 'learn_hazard'}
OUTP = os.path.join(M.OUT, 'trapped_learn.parquet')


def trap_times(ts, px, oe, osd, ovw, depth, W_us, first_rule=True):
    """Per order: the time of the first tick after its end (within W_us) at or beyond vwap - side * depth, if no tick reached vwap + side * depth first; else -1."""
    out = np.full(len(oe), -1, np.int64)
    for j in range(len(oe)):
        a = int(np.searchsorted(ts, oe[j], 'right')); z = int(np.searchsorted(ts, oe[j] + W_us, 'right'))
        if z <= a: continue
        y = (px[a:z] - ovw[j]) * osd[j]                                             # > 0 = price moved in the order's favour
        bad = np.flatnonzero(y <= -depth[j]); good = np.flatnonzero(y >= depth[j])
        if len(bad) and (not first_rule or not len(good) or bad[0] < good[0]): out[j] = ts[a + bad[0]]
    return out


def ep_trap_net(us, t_open, w0_us, bd, R, ts, px, oe, osd, oq, ovw, thr):
    """TRAP_NET per variant at the end of each minute in us (causal: trap time < minute end - LAG), plus the first main-variant trap minute."""
    out = {}; last_dec = t_open + (int(max(us)) + 1) * MIN_US
    sel = (oe >= w0_us) & (oe < last_dec); oe_, osd_, oq_, ovw_ = oe[sel], osd[sel], oq[sel], ovw[sel]
    decs = t_open + (np.asarray(us, np.int64) + 1) * MIN_US - LAG; first = None
    for nm, (k, Ws, lots) in VARIANTS.items():
        big = oq_ >= (lots if lots else thr)
        if not big.any():
            out[nm] = np.zeros(len(us))
            if nm == 'main': out['last'] = np.zeros(len(us)); out['both'] = np.zeros(len(us))
            continue
        tt = trap_times(ts, px, oe_[big], osd_[big], ovw_[big], np.full(big.sum(), k * R), Ws * 1_000_000, nm not in NO_FIRST)
        ok = tt >= 0; tt, sg = tt[ok], (-osd_[big][ok] * bd).astype(float); o = np.argsort(tt); tt, sg = tt[o], sg[o]
        cum = np.r_[0.0, np.cumsum(sg)]; q = np.searchsorted(tt, decs, 'left'); out[nm] = cum[q]
        if nm == 'main':
            first = int((tt[0] - t_open) // MIN_US) if len(tt) else None
            out['last'] = np.where(q > 0, np.r_[0.0, sg][q], 0.0)                         # addendum: sign of the MOST RECENT trap by the end of each minute
            out['both'] = np.array([float((sg[:k] > 0).any() and (sg[:k] < 0).any()) for k in q])    # trapped orders on both sides so far (a flip)
    return out, first


def day_job(arg):
    d, thr, eps = arg                                                                # eps: list of (grp, eid, w0_min, us, bd, R)
    s = store.load_session(d)
    if s is None or len(s) < 1000: return []
    ts, px = s['ts_us'].to_numpy(np.int64), s['price'].to_numpy(float)
    a0, a1, osd, oq, ovw = BU.orders(ts, px, s['size'].to_numpy(float), s['side'].to_numpy(np.int64)); k = osd != 0
    oe, osd, oq, ovw = ts[a1[k]], osd[k], oq[k], ovw[k]; t_open = store.session_open_utc_us(d); rows = []
    for grp, eid, w0, us, bd, R in eps:
        net, first = ep_trap_net(us, t_open, t_open + int(w0) * MIN_US, bd, R, ts, px, oe, osd, oq, ovw, thr)
        for i, u in enumerate(us):
            r = {'grp': grp, 'eid': eid, 'u': int(u), 'first_trap_u': first}; r.update({f'TN_{nm}': float(v[i]) for nm, v in net.items()}); rows.append(r)
    return rows


def episodes():
    """Episode-minute rows per group with POS, bd, R, session, held-break label and the order window start (backup minute for attempt 2, touch for attempt 1)."""
    out = {}
    for grp, f in GROUPS.items():
        H = pd.read_parquet(os.path.join(M.OUT, f'{f}.parquet')); H['eid'] = H.td + '#' + H.ep_t.astype(int).astype(str)
        if grp.startswith('A2'):
            H = H[H.held2 == 1]; H['held_brk'] = (H.res == 'BREAK').astype(float); H['w0'] = H.ep_t - H.A2_GAP
        else:
            E = pd.read_parquet(os.path.join(M.OUT, 'learn_episodes.parquet'), columns=['td', 't', 'res']).rename(columns={'t': 'ep_t'})
            S = pd.read_parquet(os.path.join(M.OUT, 'skid_learn.parquet')); S = S[S.grp == 'REAL'][['td', 't', 'ret30']].rename(columns={'t': 'ep_t'})
            S = S[~S.duplicated(['td', 'ep_t'], keep=False)]; E = E[~E.duplicated(['td', 'ep_t'], keep=False)]
            H = H.merge(E, on=['td', 'ep_t'], how='inner').merge(S, on=['td', 'ep_t'], how='inner')
            H = H[H.res.isin(['BREAK', 'REJECT']) & (H.ret30 == 0)]; H['held_brk'] = (H.res == 'BREAK').astype(float); H['w0'] = H.ep_t
        bad = H[H.duplicated(['eid', 'u'], keep=False)].eid.unique(); H = H[~H.eid.isin(bad)]
        H = H[H.res.isin(['BREAK', 'REJECT'])] if 'res' in H else H
        H = H[H.POS.notna()]                                                         # a minute without a position (43 / 45 attempt-2 rows) cannot enter the POS-controlled fit
        out[grp] = H[['td', 'eid', 'ep_t', 'u', 'POS', 'bd', 'R', 'sess', 'held_brk', 'w0'] + (['BIG_IMB'] if 'BIG_IMB' in H else [])].reset_index(drop=True)
    return out


def build():
    print('look', F.log_look('Row 457 amendment Q build: trapped big orders (TRAP_NET per fight minute) on attempt-2 REAL / FAKE and attempt-1 REAL episode-minutes, held labels joined',
                             'NQ ticks 2023-03-07..2025-06-30 (LEARN)', 0), flush=True)
    EPS = episodes(); path = os.path.join(F.ROOT, 'scratch', 'msm', 'ticks')
    allx = sorted(f[:-8] for f in os.listdir(os.path.join(path, 'NQ')) if f.endswith('.parquet') and f[:4].isdigit())
    tds = sorted(set().union(*[set(D.td) for D in EPS.values()]))
    back = {d: allx[max(0, allx.index(d) - 4):allx.index(d)][::-1] for d in tds if d in allx and allx.index(d) > 0}    # up to 4 earlier files, nearest first
    with Pool(4, initializer=L._init, initargs=(path,)) as P: P99 = dict(P.map(FI.order_p99, sorted(set(x for v in back.values() for x in v)), chunksize=4))
    prev = {d: next((x for x in v if np.isfinite(P99.get(x, np.nan))), None) for d, v in back.items()}   # the previous REAL session (a Sunday file has no orders: 12-11 fix, Mondays were dropped)
    prev = {d: x for d, x in prev.items() if x is not None}
    thr = np.array([P99[x] for x in prev.values()]); print('BIG threshold (prior-session p99 order size): median', np.median(thr), 'p10', np.percentile(thr, 10), 'p90', np.percentile(thr, 90), flush=True)
    jobs = {}
    for grp, D in EPS.items():
        for eid, g in D.groupby('eid'):
            d = g.td.iloc[0]
            if d not in prev or not np.isfinite(P99.get(prev[d], np.nan)): continue
            jobs.setdefault(d, []).append((grp, eid, int(g.w0.iloc[0]), np.sort(g.u.to_numpy()), int(g.bd.iloc[0]), float(g.R.iloc[0])))
    args = [(d, P99[prev[d]], v) for d, v in sorted(jobs.items())]; print('days', len(args), 'episodes', sum(len(v) for _, _, v in args), flush=True); rows = []
    with Pool(4, initializer=L._init, initargs=(path,)) as P:
        for n, r in enumerate(P.imap(day_job, args, chunksize=2)):
            rows += r
            if n % 100 == 0: print('days', n, 'rows', len(rows), flush=True)
    T_ = pd.DataFrame(rows); out = pd.concat([D.assign(grp=g) for g, D in EPS.items()], ignore_index=True).merge(T_, on=['grp', 'eid', 'u'], how='inner', validate='one_to_one')
    out.to_parquet(OUTP); print('saved', len(out), 'rows', out.groupby('grp').eid.nunique().to_dict(), flush=True)


def count():
    """Q0: trap counts and the minimum detectable effect, BEFORE any outcome is read (no label column is touched here)."""
    X = pd.read_parquet(OUTP, columns=['grp', 'eid', 'u', 'ep_t', 'sess', 'first_trap_u', 'TN_main']); out = {}
    for grp, g in X.groupby('grp'):
        e = g.groupby('eid').agg(sess=('sess', 'first'), anynz=('TN_main', lambda v: bool((v != 0).any())), last=('u', 'max'), ft=('first_trap_u', 'first'), ep=('ep_t', 'first'))
        n_call = int((e.ft.notna() & (np.maximum(e.ft.fillna(-1), e.ep) <= e['last'])).sum()); n_nz = int(e.anynz.sum())
        mde = 2.8 * np.sqrt(0.25 / max(n_call, 1)) * 1.2                            # accuracy-difference MDE (80% power, 2-sided 5%, day-cluster design effect 1.2)
        out[grp] = {'episodes': int(len(e)), 'with_nonzero_trap_net': n_nz, 'with_trap_call_in_fight': n_call, 'by_sess_nonzero': e[e.anynz].sess.value_counts().to_dict(),
                    'mde_accuracy_pp': round(100 * mde, 1), 'underpowered': bool(grp == 'A2_REAL' and n_nz < 150)}
        print(grp, json.dumps(out[grp]), flush=True)
    json.dump(out, open(os.path.join(M.OUT, 'trapped_count.json'), 'w'), indent=1); return out


def call_rows(g):
    """One row per episode at its decision minute = max(first trap minute, episode start), if that is still inside the fight."""
    g = g.copy(); g['dm'] = np.maximum(g.first_trap_u.fillna(-1), g.ep_t); return g[(g.first_trap_u.notna()) & (g.u == g.dm)]


def fit():
    print('look', M.log_look('Row 457 amendment Q fit: TRAPPED BIG ORDERS -> held winner, controlling price position; A2 REAL (Q1, Q1b), A2 FAKE (Q2), A1 REAL (Q3), described variants', 4), flush=True)
    from sklearn.linear_model import LogisticRegression
    X = pd.read_parquet(OUTP); rng = np.random.default_rng(57); out = {}
    for grp, g in X.groupby('grp'):
        g = g.copy(); g['w'] = 1.0 / g.groupby('eid').u.transform('size'); days = np.array(sorted(g.td.unique())); r = {}
        g['TRAP'] = np.sign(g.TN_main); r['Q_coef'] = RS_.coef_ci(g, ['POS', 'TRAP'], days, rng, wcol='w')
        lr = LogisticRegression(C=1e6, max_iter=500).fit(g[['POS']].to_numpy(), g.held_brk.to_numpy(int), sample_weight=g.w.to_numpy())
        C = call_rows(g); C = C[np.sign(C.TN_main) != 0].copy()
        C['ok_trap'] = ((C.TN_main > 0) == (C.held_brk == 1)).astype(float); C['ok_pos'] = ((lr.predict_proba(C[['POS']].to_numpy())[:, 1] > 0.5) == (C.held_brk == 1)).astype(float)
        dd = C.groupby('td')[['ok_trap', 'ok_pos']].agg(['sum', 'count']); st = np.arange(0, len(dd), 5); bs = []
        a, b, n = dd[('ok_trap', 'sum')].to_numpy(), dd[('ok_pos', 'sum')].to_numpy(), dd[('ok_trap', 'count')].to_numpy()
        for _ in range(2000):
            ix = np.concatenate([np.arange(s, min(s + 5, len(dd))) for s in rng.choice(st, len(st))]); bs.append((a[ix].sum() - b[ix].sum()) / n[ix].sum())
        r['Q1b'] = {'calls': int(len(C)), 'trap_acc': round(100 * a.sum() / n.sum(), 1), 'pos_acc': round(100 * b.sum() / n.sum(), 1),
                    'diff_pp': round(100 * (a.sum() - b.sum()) / n.sum(), 1), 'ci_pp': [round(100 * np.percentile(bs, 2.5), 1), round(100 * np.percentile(bs, 97.5), 1)],
                    'against_break_calls': int((C.TN_main > 0).sum()), 'break_side_calls': int((C.TN_main < 0).sum())}
        g['TLAST'] = g.TN_last; r['last_coef'] = RS_.coef_ci(g, ['POS', 'TLAST'], days, rng, n=500, wcol='w')['TLAST']
        fl = g.groupby('eid').TN_both.max(); r['flip_share_of_trap_eps'] = round(float(fl[g.groupby('eid').TN_main.apply(lambda v: (v != 0).any()) | (fl > 0)].mean()), 3) if len(fl) else None
        Lc = g[g.TN_both > 0].groupby('eid').tail(1); Lc = Lc[Lc.TN_last != 0]
        if len(Lc): r['flip_last_vs_net'] = {'eps': int(len(Lc)), 'last_acc': round(100 * float(((Lc.TN_last > 0) == (Lc.held_brk == 1)).mean()), 1),
                                             'net_acc': round(100 * float(((Lc.TN_main > 0) == (Lc.held_brk == 1))[Lc.TN_main != 0].mean()), 1) if (Lc.TN_main != 0).any() else None}
        for s in ('RTH', 'GLX'):
            gs = g[g.sess == s]
            if gs.held_brk.nunique() == 2 and gs.TRAP.abs().sum() > 0: r[f'coef_{s}'] = RS_.coef_ci(gs, ['POS', 'TRAP'], np.array(sorted(gs.td.unique())), rng, n=500, wcol='w')['TRAP']
        for nm in VARIANTS:
            if nm == 'main': continue
            g['TV'] = np.sign(g[f'TN_{nm}']); r[f'var_{nm}'] = RS_.coef_ci(g, ['POS', 'TV'], days, rng, n=500, wcol='w')['TV']
        if 'BIG_IMB' in g and g.BIG_IMB.notna().mean() > 0.9:
            gb = g[g.BIG_IMB.notna()]; r['with_BIG_IMB'] = RS_.coef_ci(gb, ['POS', 'TRAP', 'BIG_IMB'], np.array(sorted(gb.td.unique())), rng, n=500, wcol='w')
        out[grp] = r; print(grp, json.dumps(r, default=str), flush=True)
    json.dump(out, open(os.path.join(M.OUT, 'trapped_fit.json'), 'w'), indent=1, default=str); return out


def selftest():
    ok = []; S = 1_000_000
    ts = np.array([1, 2, 3], np.int64) * S; px = np.array([99.9, 99.5, 99.0])
    ok.append(('trap_times: a buy at 100 is trapped at the first tick 1.0 below it (3 s after its end)', trap_times(ts, px, np.array([0]), np.array([1]), np.array([100.0]), np.array([1.0]), 120 * S)[0] == 3 * S))
    px2 = np.array([101.0, 99.5, 99.0])
    ok.append(('trap_times: price reaches +depth first -> not trapped', trap_times(ts, px2, np.array([0]), np.array([1]), np.array([100.0]), np.array([1.0]), 120 * S)[0] == -1))
    ok.append(('addendum 2 (late): in profit first, then -depth -> trapped at that tick', trap_times(ts, px2, np.array([0]), np.array([1]), np.array([100.0]), np.array([1.0]), 300 * S, False)[0] == 3 * S))
    ts3 = np.array([130], np.int64) * S; px3 = np.array([98.0])
    ok.append(('trap_times: outside the 120 s window -> not trapped', trap_times(ts3, px3, np.array([0]), np.array([1]), np.array([100.0]), np.array([1.0]), 120 * S)[0] == -1))
    t_open = 0; MI = MIN_US
    tk = np.array([5 * MI + 10 * S, 5 * MI + 30 * S, 5 * MI + 31 * S], np.int64); pk = np.array([100.0, 99.0, 98.9])
    oe = np.array([5 * MI + 10 * S, 2 * MI], np.int64); osd = np.array([1, 1]); oq = np.array([40.0, 40.0]); ovw = np.array([100.0, 100.0])
    net, first = ep_trap_net([4, 5, 6], t_open, 3 * MI, -1, 4.0, tk, pk, oe, osd, oq, ovw, 35.0)
    ok.append(('TRAP_NET: a buy trapped at 5:30 (break down) = 0 at the end of minute 4, +1 at the end of minute 5; first trap minute 5', list(net['main']) == [0, 1, 1] and first == 5))
    ok.append(('TRAP_NET: an order ending before the window start (minute 2 < 3) is ignored; 40 lots counts at 30, not at 70', list(net['l30']) == [0, 1, 1] and list(net['l70']) == [0, 0, 0]))
    net2, _ = ep_trap_net([4, 5, 6], t_open, 3 * MI, 1, 4.0, tk, pk, oe, osd, oq, ovw, 35.0)
    ok.append(('TRAP_NET: the same trapped buy with the break UP counts -1 (the break side got trapped)', list(net2['main']) == [0, -1, -1]))
    tf = np.array([5 * MI + 10 * S, 5 * MI + 30 * S, 6 * MI + 10 * S, 6 * MI + 20 * S], np.int64); pf = np.array([100.0, 101.5, 101.0, 99.0])
    nf, ff = ep_trap_net([4, 5, 6, 7], 0, 3 * MI, -1, 4.0, tf, pf, np.array([5 * MI + 10 * S, 6 * MI + 10 * S], np.int64), np.array([-1, 1]), np.array([40.0, 40.0]), np.array([100.0, 101.0]), 35.0)
    ok.append(('addendum flip (D11): a trapped sell then a trapped buy -> net 0, last = +1 (the newer trap), both flagged', list(nf['main']) == [0, -1, 0, 0] and list(nf['last']) == [0, -1, 1, 1] and list(nf['both']) == [0, 0, 1, 1] and ff == 5))
    rng = np.random.default_rng(1); n = 600; D = pd.DataFrame({'td': [f'2024-01-{1 + i % 28:02d}' for i in range(n)], 'POS': rng.normal(size=n), 'TRAP': rng.choice([-1, 0, 1], n)})
    D['held_brk'] = (rng.random(n) < 1 / (1 + np.exp(-(D.POS + 0.8 * D.TRAP)))).astype(int); D['one'] = 1.0; days = np.array(sorted(D.td.unique()))
    a = RS_.coef_ci(D, ['POS', 'TRAP'], days, np.random.default_rng(3), n=50); b = RS_.coef_ci(D, ['POS', 'TRAP'], days, np.random.default_rng(3), n=50, wcol='one')
    ok.append(('coef_ci: weights of 1 give the unweighted result (amendment O unchanged); planted TRAP effect recovered > 0', a == b and a['TRAP'][1] > 0))
    for nm, v in ok: print('PASS' if v else 'FAIL', nm)
    print(f'{sum(v for _, v in ok)}/{len(ok)} checks passed'); return all(v for _, v in ok)


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument('--phase', required=True, choices=['selftest', 'build', 'count', 'fit']); a = ap.parse_args()
    if a.phase == 'selftest': sys.exit(0 if selftest() else 1)
    {'build': build, 'count': count, 'fit': fit}[a.phase]()
