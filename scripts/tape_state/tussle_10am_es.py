"""Register row 469: the row-467 inside-the-tussle entry on ES, 10:00-10:59 ET entries (prereg docs/TUSSLE_10AM_ES_REPLICATION_PREREG_20261212.md).
ES boxes = back_break.py --sym ES (es_{confirm,discover}_v2_*.parquet; ES main, NQ companion, MIN_H scaled by the prior-20-day ES / NQ range ratio).
Entry: first in-box minute where OI_EP / ROUNDS / EDGE agree and each |value| is in the top third of ITS OWN market's in-box rows (both windows pooled,
sealed out); next minute's open, still inside the box, RTH; stop past the far edge, target 0.30 ADR20, held to the cut (the same walk as IL.build).
Costs: MES 1 tick + 0.40 pt. Before ES, the SAME code runs on the NQ boxes and must reproduce the explorer's NQ 10:00 hour (n 53, +21.0 pts).
Look 1314 was logged at registration; a second run refuses unless --force (a new look).
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -W ignore scripts/tape_state/tussle_10am_es.py [--selftest]"""
import os, sys, json, argparse, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
for p in (HERE, os.path.join(ROOT, 'scripts', 'quant')): sys.path.insert(0, p)
import tug_of_war as T, tussle_scaled_bracket as TS, tussle_inside_flow as TI, tussle_losers_export as TL, backtest_explorer_export as BE, validate as V  # noqa: E402
import tussle_news_minute as TN  # noqa: E402  (boot_diff, et_mod)
OUT = os.path.join(ROOT, 'scratch', 'tape_state', 'tussle_10am_es'); LOOK_ID = 1314; SEED = 20261212
MKT = {'NQ': {'pfx': '', 'cost': TS.COST}, 'ES': {'pfx': 'es_', 'cost': 2.0 / 5.0}}   # MNQ $2 RT / $2 pt = 1.0; MES $2 RT / $5 pt = 0.40
HOUR = (600, 660); KT = 0.30; KT_BASE = 0.10


def path(mkt, win, kind): return os.path.join(TS.BB, f"{MKT[mkt]['pfx']}{win}_v2_{kind}.parquet")


def unsealed(df): return df[(df.td < TS.SEALED[0]) | (df.td > TS.SEALED[1])]


def quantiles(mkt):
    P = pd.concat([pd.read_parquet(path(mkt, w, 'hazard'), columns=['td', 'sess'] + TI.FL) for w in BE.WINS], ignore_index=True); P = unsealed(P)
    return {f: P[f].abs().groupby(P.sess).quantile(TI.Q).to_dict() for f in TI.FL}


def trades_from(H, Dd, q, cost, win='', E=None):
    """Row-467 inside entries (RTH) from in-box hazard rows H and minute days Dd -> one row per trade; shared with the row-471 paper log.
    E: optional precomputed signal rows (same columns as TI.events: ep, td, t, lo, hi, b, adr, read, sess); row 474 passes its looser rules here."""
    if E is None: E = TI.events(H, q)
    E = E[E.sess == 'RTH']; out = []
    for r in E.itertuples():
        D = Dd.get(r.td); e = int(r.t) + 1
        if D is None or e >= TS.NS or D['sec'][e] > T.cut_sec(D['sec'][int(r.t)]) or not (r.lo <= D['o'][e] <= r.hi) or not r.adr > 0: continue
        side = int(r.read); px = D['o'][e]; stop = r.lo - r.b if side > 0 else r.hi + r.b; net = {}; why = {}
        for nm, kt in (('gold', KT), ('base', KT_BASE)):
            x, why[nm], _ = TL.walk_idx(D, e, side, stop, px + side * kt * r.adr)
            net[nm] = side * (x - (px + side * T.TICK)) - cost
        ps = -side; pstop = px - ps * abs(px - stop)                     # placebo: opposite side, same stop distance, same target, same hold
        xp, _, _ = TL.walk_idx(D, e, ps, pstop, px + ps * KT * r.adr)
        out.append({'win': win, 'td': r.td, 'ep': r.ep, 't': int(r.t), 'em': int(TN.et_mod(D['sec'][e])), 'side': side, 'px': float(px), 'stop': float(stop),
                    'adr': float(r.adr), 'net': float(net['gold']), 'why': why['gold'], 'net_base': float(net['base']), 'placebo': float(ps * (xp - (px + ps * T.TICK)) - cost)})
    return pd.DataFrame(out)


def trades(mkt, q, rp):
    out = []
    for w in BE.WINS:
        H = unsealed(pd.read_parquet(path(mkt, w, 'hazard'), columns=['td', 'ep', 'sess', 'lo', 'hi', 'H', 'b', 'adr', 't', 'y'] + TI.FL)); H = H[~H.td.isin(rp)]
        M = pd.read_parquet(path(mkt, w, 'minutes')); Dd = TS.mk_days(M[M.td.isin(set(H.td))])
        out.append(trades_from(H, Dd, q, MKT[mkt]['cost'], w))
    return pd.concat(out, ignore_index=True)


def one_sided(td, x, reps=4000, seed=SEED):
    m, bm = TI.boot_mean(td, x, reps, seed)
    return {'mean': m, 'p_one_sided': float(np.mean(bm <= 0)), 'ci90': [float(np.quantile(bm, 0.05)), float(np.quantile(bm, 0.95))]}


def holm(ps, alpha=0.10):
    order = np.argsort(ps); ok = [False] * len(ps)
    for k, i in enumerate(order):
        if ps[i] <= alpha / (len(ps) - k): ok[i] = True
        else: break
    return ok


def desc(x, adr):
    x = np.asarray(x, float); s = np.sort(x)[::-1]
    return {'n': int(len(x)), 'mean': float(x.mean()) if len(x) else None, 'win': float((x > 0).mean()) if len(x) else None,
            'mean_adr': float(np.mean(x / np.asarray(adr, float))) if len(x) else None, 'total': float(x.sum()),
            'top5_share': float(s[:5].sum() / x.sum()) if len(x) and x.sum() > 0 else None}


def summarize(A, test):
    hr = (A.em >= HOUR[0]) & (A.em < HOUR[1]); h = A[hr]; res = {'all': desc(A.net, A.adr), 'hour10': desc(h.net, h.adr), 'rest': desc(A[~hr].net, A[~hr].adr)}
    res['hour10_base_bracket'] = desc(h.net_base, h.adr)
    res['by_window'] = {w: desc(g.net, g.adr) for w, g in h.groupby('win')}
    res['by_hour'] = {f'{hh // 60:02d}:00': desc(g.net, g.adr) for hh, g in A.groupby((A.em // 60) * 60)}
    if test:
        p1 = one_sided(h.td, h.net); p2 = TN.boot_diff(A.td, A.net, hr)
        hp = holm([p1['p_one_sided'], p2['p_one_sided']]); res['P1'] = {**p1, 'pass': p1['p_one_sided'] <= 0.05}; res['P2'] = {**p2, 'pass_holm_0.10': hp[1]}
        res['underpowered'] = len(h) < 40
        res['verdict'] = ('PASS' if res['P1']['pass'] else ('UNDERPOWERED' if res['underpowered'] else ('NOT SHOWN (mean > 0)' if p1['mean'] > 0 else 'FAIL (mean <= 0)')))
    return res


def selftest():
    ok = []
    ok.append(('holm: both small pass', holm([0.01, 0.04]) == [True, True]))
    ok.append(('holm: second needs <= 0.10, first <= 0.05', holm([0.06, 0.09]) == [False, False] and holm([0.04, 0.09]) == [True, True] and holm([0.04, 0.2]) == [True, False]))
    ok.append(('ES cost = 0.40 pt, NQ = 1.0 pt', abs(MKT['ES']['cost'] - 0.4) < 1e-12 and MKT['NQ']['cost'] == 1.0))
    rng = np.random.default_rng(2); td = np.repeat([f'd{i}' for i in range(100)], 1); r = one_sided(td, rng.normal(1, 1, 100), reps=1000)
    ok.append(('one_sided finds a clear positive mean', r['p_one_sided'] < 0.01))
    for n, v in ok: print('PASS' if v else 'FAIL', n)
    print(f'{sum(v for _, v in ok)}/{len(ok)}'); return all(v for _, v in ok)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--selftest', action='store_true'); ap.add_argument('--force', action='store_true'); a = ap.parse_args()
    if not selftest() or a.selftest: return
    os.makedirs(OUT, exist_ok=True); resf = os.path.join(OUT, 'result.json')
    if os.path.exists(resf) and not a.force: sys.exit('result.json exists: the one look (1314) is spent; --force logs a new look')
    for w in BE.WINS:
        for k in ('hazard', 'breaks', 'minutes'):
            if not os.path.exists(path('ES', w, k)): sys.exit(f'missing {path("ES", w, k)}: run back_break.py --sym ES first')
    rp = BE.picker_days()
    N = trades('NQ', quantiles('NQ'), rp); nh = N[(N.em >= HOUR[0]) & (N.em < HOUR[1])]
    print('NQ parity: all', len(N), round(N.net.mean(), 3), '| 10:00 hour', len(nh), round(nh.net.mean(), 3), flush=True)
    if not (len(N) == 313 and len(nh) == 53 and abs(nh.net.mean() - 21.0) < 0.06): sys.exit('NQ parity FAILED: this code does not reproduce the explorer; stop before ES')
    look = LOOK_ID
    if a.force:
        lk = {'family': 'tussle_10am_es_20261212', 'dataWindow': 'ES RTH both windows minus sealed, minus picker days', 'kind': 'EXPLORE', 'tests': 2, 'label': 'Row 469 rerun (--force)',
              'script': 'scripts/tape_state/tussle_10am_es.py', 'prereg': 'docs/TUSSLE_10AM_ES_REPLICATION_PREREG_20261212.md', 'claimSlug': 'tussle_10am_es_20261212'}
        look = subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip().split('\n')[-1]
    qe = quantiles('ES'); E = trades('ES', qe, rp); E.to_parquet(os.path.join(OUT, 'es_trades.parquet'))
    res = {'look': look, 'es_quantiles': qe, 'ES': summarize(E, True), 'NQ_same_code': summarize(N, False)}
    json.dump(res, open(resf, 'w'), indent=1, default=float); print(json.dumps(res, indent=1, default=float))


if __name__ == '__main__':
    main()
