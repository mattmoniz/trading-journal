"""The break trade's context table (the user 2026-12-08: 'What if there was no run-up? What if it's starting at the beginning of a move or some other context,
what should it be then? ... This was also for retests'). DESCRIPTION ONLY (tests = 0) on the 4,063 saved break and run trades (2016-10-07..2025-05-16, nothing later)
and the same breaks entered on a retest (row 386's own `retest`). Frozen before reading:
  Trigger = the first 1-minute bar that CLOSES at or beyond +1R (R = entry to the original stop), the live stop-mover's rule. From the next bar:
    hold = today's rule; breakeven = stop to the entry (out at the open if already through it); bank = out at the next open.
  Per context bucket (thirds of the whole book unless yes / no): trades, today's rule a trade, share that close beyond +1R, and on those:
    breakeven minus hold and bank minus hold (day-blocked 90 % range), the share that still ends a loser under hold.
  Contexts, all known at the break: run-up (range of the 30 minutes before / ADR20), day's range used, both low ('fresh') / both high ('late'), clock, target size / ADR20,
  volume pace, VIX, touches of the edge, ES confirming, side, which range.
About a dozen cuts on years already searched: one or two will look good by chance. LEADS, never results.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/break_run_context_table.py table"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import break_run_advisor as ADV  # noqa: E402
import expand_retest as XR  # noqa: E402
BRM = ADV.BRM; QV = BRM.QV; GBR = XR.GBR
ROOT = BRM.MAIN_ROOT; OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'break_run_context_table'); FAMILY = CLAIM = 'break_run_model_20261208'


def walk(o, h, l, c, j, i1, side, e, stp, tg, intrabar=False, trig_r=1.0):
    """One trade from bar j (the entry bar) to i1 (exclusive). Returns gross points for hold, breakeven, bank, and whether a bar closed beyond +trig_r R before any exit.
    Stop before target inside a bar; a stop through the open fills at the open; on an intrabar (limit) fill the target does not count on the fill bar and the stop fills at its price."""
    s = side; R = abs(e - stp); lvl = e + s * trig_r * R

    def rest(k0, stop):
        for k in range(k0, i1):
            if s * (o[k] - stop) <= 0 and k > j:
                return s * (o[k] - e)
            if (l[k] <= stop) if s == 1 else (h[k] >= stop):
                return s * ((stop if (k == j and intrabar) else (min(stop, o[k]) if s == 1 else max(stop, o[k]))) - e)
            if not (k == j and intrabar) and ((h[k] >= tg) if s == 1 else (l[k] <= tg)):
                return s * ((max(tg, o[k]) if s == 1 else min(tg, o[k])) - e)
        return s * (c[i1 - 1] - e)

    for k in range(j, i1):
        if (l[k] <= stp) if s == 1 else (h[k] >= stp):
            g = s * ((stp if (k == j and intrabar) else (min(stp, o[k]) if s == 1 else max(stp, o[k]))) - e); return g, g, g, False
        if not (k == j and intrabar) and ((h[k] >= tg) if s == 1 else (l[k] <= tg)):
            g = s * ((max(tg, o[k]) if s == 1 else min(tg, o[k])) - e); return g, g, g, False
        if s * (c[k] - lvl) >= 0:
            if k + 1 >= i1:
                g = s * (c[i1 - 1] - e); return g, g, g, False
            return rest(k + 1, stp), rest(k + 1, e), s * (o[k + 1] - e), True
    g = s * (c[i1 - 1] - e); return g, g, g, False


def selftest():
    z = np.full(8, 100.0); o = z.copy(); h = z + 0.5; l = z - 0.5; c = z.copy(); c[1] = 102.0; h[1] = 102.2; o[2] = 101.5; l[3] = 99.0; o[3] = 100.5
    g = walk(o, h, l, c, 0, 8, 1, 100.0, 98.0, 108.0); ok = [('closes beyond +1R, dips to 99: hold rides to the last close (0), breakeven 0, bank +1.5', g == (0.0, 0.0, 1.5, True))]
    l2 = l.copy(); l2[4] = 97.0; g2 = walk(o, h, l2, c, 0, 8, 1, 100.0, 98.0, 108.0); ok.append(('hold is stopped at -2 while breakeven is flat', g2[0] == -2.0 and g2[1] == 0.0 and g2[2] == 1.5))
    g3 = walk(-o, -l, -h, -c, 0, 8, -1, -100.0, -98.0, -108.0); ok.append(('a short mirrors it', g3[:3] == g[:3]))
    for n, v in ok:
        print('PASS' if v else 'FAIL', n)
    sys.exit(0 if all(v for _, v in ok) else 1)


def ci(dates, x):
    x = np.asarray(x, float); s = pd.Series(x, index=pd.to_datetime(np.asarray(dates))).groupby(level=0).sum().sort_index()
    if len(s) < 30:
        return [round(float(x.mean()), 1) if len(x) else None, None, None]
    lo, hi = QV.block_ci(s.to_numpy(), 0.90); k = len(s) / len(x); return [round(float(x.mean()), 1), round(lo * k, 1), round(hi * k, 1)]


def bucket_row(S):
    T = S[S.trig]
    return dict(n=int(len(S)), rule=ci(S.trade_date, S.u_hold), close_1r=round(float(S.trig.mean()), 3), n_1r=int(len(T)), be_minus_hold=ci(T.trade_date, T.u_be - T.u_hold),
                bank_minus_hold=ci(T.trade_date, T.u_bank - T.u_hold), loser_after_1r=round(float((T.u_hold < 0).mean()), 3) if len(T) else None,
                be_by_half=[round(float((x.u_be - x.u_hold).mean()), 1) if len(x) else None for x in (T[T.yr <= 2020], T[T.yr >= 2021])])


def thirds(S, col, names):
    v = S[col]; q1, q2 = (float(x) for x in v.quantile([1 / 3, 2 / 3])); g = np.where(~np.isfinite(v), 'na', np.where(v <= q1, names[0], np.where(v <= q2, names[1], names[2])))
    return {'cuts': [round(q1, 4), round(q2, 4)], **{n: bucket_row(S[g == n]) for n in names}}


def table():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json')
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow='2016-10-07..2025-05-16 NQ: the 4,063 saved break and run trades, the same breaks entered on a retest, the row 393 map factors; nothing later',
                            kind='EXPLORE', tests=0, script='scripts/edge_plan/break_run_context_table.py', prereg='docs/BREAK_RUN_MODEL_DESIGN_20261208.md', claimSlug=CLAIM, ref='break trade context table 20261208',
                            label="the user's context question: breakeven / bank at a +1R close against hold, by what is known at the break, market entry and retest entry; description only",
                            notes={'reads': 'saved book, calib bars to 2025-05-16, map_factors.parquet'}))], cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    TR, _ = ADV._load_fit_frames(); E = ADV._load_saved_book(); assert (TR.ns.to_numpy() == E.ns.to_numpy()).all() and len(TR) == 4063
    B = BRM.V.frame('NQ', 'calib'); B = B[B.ns <= BRM.CUTOFF_NS].reset_index(drop=True); ns, o, h, l, c = (B[x].to_numpy() for x in ('ns', 'open', 'high', 'low', 'close')); del B
    i0 = np.searchsorted(ns, E.ns.to_numpy()) + 1; i1 = np.searchsorted(ns, E.end_ns.to_numpy()) + 1; n = len(TR)
    side, ent, adr, D = TR.side.to_numpy(int), TR.entry.to_numpy(float), TR.adr.to_numpy(float), E.dist.to_numpy(float)
    M = pd.read_parquet(os.path.join(ROOT, 'scratch', 'edge_plan', 'trade_path_map', 'map_factors.parquet'), columns=['cell', 'ns', 'pre30_range_adr', 'range_used', 'entry_min_et', 'rvol30', 'vix', 'touches', 'es_confirm'])
    F = TR[['cell', 'ns', 'trade_date']].merge(M, on=['cell', 'ns'], how='left', validate='one_to_one'); F['d_adr'] = D / adr; F['side'] = side; F['yr'] = pd.to_datetime(F.trade_date).dt.year.to_numpy()

    def book(j, e, stp, tg, intr, keep):
        G = np.full((n, 3), np.nan); trig = np.zeros(n, bool)
        for k in np.flatnonzero(keep):
            a, b_, c_, t = walk(o, h, l, c, int(j[k]), int(i1[k]), int(side[k]), float(e[k]), float(stp[k]), float(tg[k]), bool(intr[k])); G[k] = (a, b_, c_); trig[k] = t
        X = F.copy(); X['u_hold'], X['u_be'], X['u_bank'] = (BRM._to_usd(G[:, q], adr) for q in range(3)); X['trig'] = trig; return X[keep].copy(), G

    up = side == 1; tg = np.array([GBR.grid(ent[k] + side[k] * D[k], up[k]) for k in range(n)]); stp = np.array([GBR.grid(ent[k] - side[k] * GBR.F * D[k], not up[k]) for k in range(n)])
    MK, G = book(i0, ent, stp, tg, np.zeros(n, bool), np.ones(n, bool)); assert np.allclose(MK.u_hold.to_numpy(), TR.usd_p0.to_numpy(float), atol=1e-6), 'the market-entry walk does not reproduce the saved book'
    fill, e2, cd2, g2, r2, wb = XR.retest(ns, o, h, l, c, E); j2 = (i0 + np.nan_to_num(wb, nan=0)).astype(int); far = np.where(up, E.L.to_numpy(float), E.H.to_numpy(float)); D2 = side * (e2 - far)
    edge = np.where(up, E.H.to_numpy(float), E.L.to_numpy(float)); intr = fill & (e2 == edge) & ~(side * (o[np.clip(j2, 0, len(o) - 1)] - edge) < 0)
    tg2 = np.array([GBR.grid(e2[k] + side[k] * D2[k], up[k]) if fill[k] else np.nan for k in range(n)]); st2 = np.array([GBR.grid(e2[k] - side[k] * GBR.F * D2[k], not up[k]) if fill[k] else np.nan for k in range(n)])
    RT, G2 = book(j2, e2, st2, tg2, intr, fill); assert np.allclose(G2[fill, 0], g2[fill], atol=1e-9), 'the retest walk does not reproduce row 386'
    res = dict(look=int(open(mk).read().strip()), market_entry={}, retest_entry={})
    for name, X in (('market_entry', MK), ('retest_entry', RT)):
        R = res[name]; R['all'] = bucket_row(X); R['run_up'] = thirds(X, 'pre30_range_adr', ('quiet', 'middle', 'big'))
        R['side'] = {a: bucket_row(X[X.side == s]) for a, s in (('long', 1), ('short', -1))}
        R['run_up_by_side'] = {a: thirds(X[X.side == s], 'pre30_range_adr', ('quiet', 'middle', 'big')) for a, s in (('long', 1), ('short', -1))}
        if name == 'retest_entry':
            continue
        R['range_used'] = thirds(X, 'range_used', ('little', 'middle', 'most')); R['clock'] = thirds(X, 'entry_min_et', ('early', 'mid', 'late')); R['target_size'] = thirds(X, 'd_adr', ('near', 'middle', 'far'))
        R['volume_pace'] = thirds(X, 'rvol30', ('slow', 'middle', 'fast')); R['vix'] = thirds(X, 'vix', ('low', 'middle', 'high')); R['touches'] = thirds(X, 'touches', ('few', 'middle', 'many'))
        R['es_confirm'] = {a: bucket_row(X[X.es_confirm == v]) for a, v in (('yes', 1), ('no', 0))}; R['range'] = {a: bucket_row(X[X.cell == v]) for a, v in (('overnight', 'ON_BO'), ('first_hour', 'IB_BO'))}
        ru, us = X.pre30_range_adr, X.range_used; a1, a2 = ru.quantile([1 / 3, 2 / 3]); b1, b2 = us.quantile([1 / 3, 2 / 3])
        R['fresh_or_late'] = dict(fresh_quiet_run_little_used=bucket_row(X[(ru <= a1) & (us <= b1)]), late_big_run_most_used=bucket_row(X[(ru > a2) & (us > b2)]))
    json.dump(res, open(rp, 'w'), indent=1); MK.to_parquet(os.path.join(OUT, 'market_entry.parquet')); RT.to_parquet(os.path.join(OUT, 'retest_entry.parquet'))

    def pr(tag, d):
        f = lambda v: '%s [%s, %s]' % tuple(v)   # noqa: E731
        print('%-34s n %4d rule %-22s close1R %.2f n %4d | BE-hold %-22s halves %s | bank-hold %-24s | loser %s' % (tag, d['n'], f(d['rule']), d['close_1r'], d['n_1r'], f(d['be_minus_hold']), d['be_by_half'], f(d['bank_minus_hold']), d['loser_after_1r']))
    for name in ('market_entry', 'retest_entry'):
        print('==', name)
        for k, v in res[name].items():
            if 'n' in v:
                pr(k, v); continue
            for kk, vv in v.items():
                if kk == 'cuts':
                    print('  ', k, 'cuts', vv)
                elif 'n' in vv:
                    pr(k + ':' + kk, vv)
                else:
                    for k3, v3 in vv.items():
                        if k3 != 'cuts':
                            pr(k + ':' + kk + ':' + k3, v3)


if __name__ == '__main__':
    {'selftest': selftest, 'table': table}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: sys.exit(__doc__))()
