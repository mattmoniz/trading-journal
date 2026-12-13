"""Register row 457 amendment N: THE COUNTER GETS RUN OVER (the user's direction tell at the recoil, 12-11).
At the first fight minute with real price progress (|dp| >= 0.5 R) and heavy aggression (|dd| >= rolling THR): does price keep going more often when the
aggression is AGAINST it (run-over) than when it agrees (confirm)? Uses the stage-2 rows (OI_EP = dd, POS change = dp); no new inputs.
Prereg docs/LEVEL_FIGHT_MODEL_PREREG_20261211.md amendment N. Usage: scratch/.venv/bin/python -W ignore scripts/tape_state/level_fight_runover.py --phase selftest | learn"""
import os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import level_fight_models as M
from level_fight_rounds import ci_rate
DP_MIN, ROLL, ROLL_MIN = 0.5, 60, 20


def events(H):
    """H: hazard rows with eid, td, ep_t, u, POS, OI_EP, yb (1 = BREAK wins), held (1 / 0 / NaN). One event per episode (or none)."""
    H = H.sort_values(['eid', 'u']).copy(); H['dp'] = H.POS - H.groupby('eid').POS.transform('first'); H['dd'] = H.OI_EP
    Q = H[(H.u >= H.ep_t + 2) & (H.dp.abs() >= DP_MIN) & H.dd.notna()]
    days = np.array(sorted(H.td.unique())); per = Q.assign(a=Q.dd.abs()).groupby('td').a.apply(np.array).reindex(days); thr = {}
    for i, d in enumerate(days):
        prev = [x for x in per.iloc[max(0, i - ROLL):i] if isinstance(x, np.ndarray)]
        if i >= ROLL_MIN and prev: thr[d] = float(np.median(np.concatenate(prev)))
    Q = Q[Q.td.map(thr).notna()]; Q = Q[Q.dd.abs() >= Q.td.map(thr)]
    E = Q.groupby('eid').head(1).copy()
    E['kind'] = np.where(np.sign(E.dd) == -np.sign(E.dp), 'RUNOVER', 'CONFIRM'); E['correct'] = ((E.dp > 0) == (E.yb == 1)).astype(float)
    return E, thr


def selftest():
    ok = []
    rows = []
    for k in range(30):                                            # 30 days, one episode a day: price goes down the break way, aggression against it
        d = f'2024-01-{k + 1:02d}' if k < 31 else None
        for j, (pos, oi) in enumerate([(0.0, 0.0), (0.2, -0.1), (0.3, -0.3), (0.7, -0.6), (1.0, -0.6)]):
            rows.append({'eid': f'{d}#100', 'td': d, 'ep_t': 100, 'u': 100 + j, 'POS': pos, 'OI_EP': oi, 'yb': 1})
    H = pd.DataFrame(rows); E, thr = events(H)
    ok.append(('rolling THR needs 20 prior days', len(thr) == 10 and min(thr) == '2024-01-21'))
    ok.append(('first qualifying minute u = t + 3 (|dp| 0.7, |dd| 0.6 >= THR), RUNOVER, correct', len(E) == 10 and (E.u == 103).all() and (E.kind == 'RUNOVER').all() and (E.correct == 1).all()))
    H2 = H.copy(); H2['OI_EP'] = -H2.OI_EP; E2, _ = events(H2)
    ok.append(('aggression with price = CONFIRM', (E2.kind == 'CONFIRM').all()))
    H3 = H.copy(); H3.loc[(H3.u == 104) & (H3.td == '2024-01-30'), 'OI_EP'] = 99.0; E3, _ = events(H3)
    ok.append(('a later minute of the same day does not change that day\'s event', (E3.u == E.u.values).all() and (E3.dd == E.dd.values).all()))
    for nm, v in ok: print('PASS' if v else 'FAIL', nm)
    print(f'{sum(v for _, v in ok)}/{len(ok)} checks passed'); return all(v for _, v in ok)


def load_a2(grp):
    H = pd.read_parquet(os.path.join(M.OUT, f'a2_{grp.lower()}_hazard.parquet')); H['eid'] = H.td + '#' + H.ep_t.astype(int).astype(str)
    bad = H[H.duplicated(['eid', 'u'], keep=False)].eid.unique(); H = H[~H.eid.isin(bad) & H.res.isin(['BREAK', 'REJECT'])].copy()
    H['yb'] = (H.res == 'BREAK').astype(int); H['held'] = H.held2; return H


def load_a1():
    H, _, _ = M.load('learn'); H = H[H.res.isin(['BREAK', 'REJECT'])].copy(); H['yb'] = (H.res == 'BREAK').astype(int)
    S = pd.read_parquet(os.path.join(M.OUT, 'skid_learn.parquet')); S = S[(S.grp == 'REAL') & S.ret30.notna()]
    held = pd.Series(1.0 - S.ret30.to_numpy(), index=S.td + '#' + S.t.astype(int).astype(str)); H['held'] = held.reindex(H.eid).to_numpy(); return H


def learn():
    print('look', M.log_look('Row 457 amendment N: THE COUNTER GETS RUN OVER: run-over minus confirm accuracy of the price-direction call, attempt 2 real (N1) / fake (N2) / attempt 1 (N3)', 3), flush=True)
    res = {}
    for lab, H in (('A2_REAL', load_a2('REAL')), ('A2_FAKE', load_a2('FAKE')), ('A1_REAL', load_a1())):
        E, _ = events(H); E = E.merge(H.groupby('eid').sess.first().rename('sess_'), left_on='eid', right_index=True); res[lab] = E
        days = np.array(sorted(E.td.unique())); rng = np.random.default_rng(41)
        def show(nm, A_, B_):
            A_, B_ = A_[A_.correct.notna()], B_[B_.correct.notna()]; ra, rb, ci = ci_rate(A_, B_, 'correct', days, rng)
            print(f'{lab:8s} {nm:34s} RUNOVER {ra:.3f} (n {len(A_):5d}) vs CONFIRM {rb:.3f} (n {len(B_):5d})  diff {ra-rb:+.3f} CI {ci[0]:+.3f} {ci[1]:+.3f}', flush=True)
        Hd = E[E.held == 1]
        show('held outcome' + ('  (N1 PRIMARY)' if lab == 'A2_REAL' else '  (N2)' if lab == 'A2_FAKE' else '  (N3)'), Hd[Hd.kind == 'RUNOVER'], Hd[Hd.kind == 'CONFIRM'])
        show('raw outcome', E[E.kind == 'RUNOVER'], E[E.kind == 'CONFIRM'])
        for s in ('RTH', 'GLX'): g = Hd[Hd.sess_ == s]; show(f'held, {s}', g[g.kind == 'RUNOVER'], g[g.kind == 'CONFIRM'])
        q = Hd.dd.abs().quantile([1 / 3, 2 / 3]).to_numpy()
        for nm, m in (('|dd| top third', Hd.dd.abs() >= q[1]), ('|dd| bottom third', Hd.dd.abs() <= q[0])): g = Hd[m]; show(f'held, {nm}', g[g.kind == 'RUNOVER'], g[g.kind == 'CONFIRM'])
        print(f'{lab:8s} price-direction call accuracy, all events (held): {Hd.correct.mean():.3f}  (n {len(Hd)}); RUN-OVER share of events {(Hd.kind == "RUNOVER").mean():.3f}', flush=True)
    pd.concat([v.assign(set=k) for k, v in res.items()]).to_parquet(os.path.join(M.OUT, 'runover_learn.parquet'))


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument('--phase', required=True, choices=['selftest', 'learn']); a = ap.parse_args()
    if a.phase == 'selftest': sys.exit(0 if selftest() else 1)
    learn()
