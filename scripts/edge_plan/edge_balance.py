"""Register row 83 (docs/TPO_VALUE_EDGE_PREREG_20261207.md section 15): fading the defended edge on a RANGE-BOUND day.
The user, 2026-12-07: a balance day "is a range bound day"; "read about balance days by referencing volume profile shapes and TPO profile shapes". The documented
day types call a day range-bound when the first-hour range (the initial balance) holds for the session (normal day), when it stays narrow inside it (non-trend),
or when it extends both sides and closes in the middle (neutral). All three are known only at the close, so the test uses what is known when an edge is tested:

  ext   the furthest price has traded OUTSIDE the first-hour range (09:30-10:29) on either side, from the open up to the bar BEFORE the test's poke, over ADR20.
  bal   RANGE-BOUND SO FAR: the test starts at 10:30 or later and ext is at most 0.10 of ADR20 (the family's own "price has left the edge" unit; a poke, not a move).
  both  BOTH EDGES DEFENDED: a later test (2nd on) of one edge when the OTHER edge of the same range has already been tested and held that day (the user's
        earlier words: "tests a low, makes a high, defends both; then fade the edges").

The tests and their fade are row 366's own (edge_retest.find_all / score, imported: hr-022); the readings of row 368 come from edge_defence.
Counted (the family's tests 9, 10, 11; x11 at 0.10): B1 the fade on range-bound-so-far tests, above zero; B2 range-bound-so-far minus already-extended;
B3 the fade on both-edges-defended tests, above zero.
Stages: selftest | count (OUTCOME-BLIND) | null <lo> <hi> | dryrun | run (logs ONE look first, hr-023) | audit.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/edge_balance.py <stage>"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import edge_defence as ED  # noqa: E402

ER, TV, FB, GS, L, V, M = ED.ER, ED.TV, ED.FB, ED.GS, ED.L, ED.V, ED.M
OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'edge_balance')
FAMILY_TESTS, ALPHA, SEP, DSH = 11, 0.10, ER.SEP, ER.DSH


def outside_so_far(et, h, l, fh_end=FB.FH_END):
    """Pure, one cash session (raw prices). For each bar: how far price has traded above the first-hour high and below the first-hour low, from the open through
    that bar (0 while inside). NaN arrays when the session has no first-hour bar."""
    m = et < fh_end
    if not m.any():
        return np.full(len(et), np.nan), np.full(len(et), np.nan)
    ibh, ibl = h[m].max(), l[m].min()
    return np.maximum.accumulate(np.maximum(h - ibh, 0)).astype(float), np.maximum.accumulate(np.maximum(ibl - l, 0)).astype(float)


def other_edge_held(ik, ij_other):
    """Pure. True when the other edge of the same range has a held test whose reclaim bar comes before this test's poke bar."""
    return any(j < ik for j in ij_other)


def add_state(Z, D, X):
    """OUTCOME-BLIND. Each test with the day's state when its poke begins."""
    et, h, l = (Z[c].to_numpy() for c in ('et', 'high', 'low')); up, dn = np.full(len(Z), np.nan), np.full(len(Z), np.nan)
    for r in D.itertuples():
        up[r.i0:r.i1], dn[r.i0:r.i1] = outside_so_far(et[r.i0:r.i1], h[r.i0:r.i1], l[r.i0:r.i1])
    X = X.reset_index(drop=True); b4 = X.ik.to_numpy() - 1; late = X.et_k.to_numpy() >= FB.FH_END
    assert (Z.trade_date.to_numpy()[b4[late]] == X.trade_date.to_numpy()[late]).all()   # review J232, optional 2: the bar before a 10:30-or-later poke is in the same session
    X['up_adr'], X['dn_adr'] = np.where(late, up[b4] / X.adr, np.nan), np.where(late, dn[b4] / X.adr, np.nan); X['ext'] = np.fmax(X.up_adr, X.dn_adr)
    X['bal'] = late & (X.ext <= SEP); X['extended'] = late & (X.ext > SEP); X['two_sided'] = late & (X.up_adr > SEP) & (X.dn_adr > SEP)
    held = {k: g.ij.to_numpy() for k, g in X.groupby(['trade_date', 'kind', 'f'])}
    X['other_held'] = [other_edge_held(int(r.ik), held.get((r.trade_date, r.kind, -r.f), ())) for r in X.itertuples()]; X['both'] = X.other_held & (X.num >= 2)
    # second method: pandas group-by running extremes on the raw bars; a merge for the other edge
    S = pd.DataFrame({'td': Z.trade_date.to_numpy(), 'et': et, 'h': h, 'l': l}); fh = S[S.et < FB.FH_END].groupby('td').agg(ibh=('h', 'max'), ibl=('l', 'min')); S = S.join(fh, on='td')
    up2 = (S.h - S.ibh).clip(lower=0).groupby(S.td).cummax().to_numpy(); dn2 = (S.ibl - S.l).clip(lower=0).groupby(S.td).cummax().to_numpy()
    assert np.allclose(np.where(late, up2[b4] / X.adr, np.nan), X.up_adr, equal_nan=True) and np.allclose(np.where(late, dn2[b4] / X.adr, np.nan), X.dn_adr, equal_nan=True)
    O = X[['trade_date', 'kind', 'f', 'ij']].assign(f=lambda q: -q.f).groupby(['trade_date', 'kind', 'f']).ij.min().rename('first_other').reset_index()
    J = X.merge(O, on=['trade_date', 'kind', 'f'], how='left'); assert ((J.first_other < J.ik).to_numpy() == X.other_held.to_numpy()).all()
    return X


def _groups(Y):
    A = ER.uniq(Y[Y.et_k >= FB.FH_END])                                            # one entry bar once, THEN split: the two B2 groups cannot share an entry
    return A, A[A.bal], A[A.extended], ER.uniq(Y[Y.both])                          # B3: its own cases first, so none is lost to another kind's row on the same bar


def count():
    Z, D, R, T = ER._load(); X = add_state(Z, D, pd.read_parquet(os.path.join(ED.OUT, 'tests_readings.parquet'))); assert len(X) == 11816
    os.makedirs(OUT, exist_ok=True); X.to_parquet(os.path.join(OUT, 'tests_state.parquet')); A, Bal, Ext, Both = _groups(X); yrs = (pd.Timestamp(TV.HI) - pd.Timestamp(TV.LO)).days / 365.25; out = {}
    from scipy.stats import norm
    z = norm.ppf(1 - ALPHA / FAMILY_TESTS) + norm.ppf(0.80)
    def line(lab, G):                                                              # noqa: E306
        d = int(G.trade_date.nunique()); out[lab] = dict(n=len(G), days=d, a_year=round(len(G) / yrs, 1)); print(f"{lab:52s} n {len(G):5d}  days {d:4d}  a year {len(G) / yrs:6.1f}")
    line('tests from 10:30 on, one entry bar once', A); line('  range-bound so far (B1)', Bal); line('  already extended', Ext); line('    extended on both sides (neutral so far)', A[A.two_sided])
    for k in ER.KINDS:
        line(f'  range-bound so far at {k}', Bal[Bal.kind == k])
    line('  range-bound so far, 1st test', Bal[Bal.num == 1]); line('  range-bound so far, later tests', Bal[Bal.num >= 2])
    line('both edges defended, later tests (B3)', Both); line('  any test with the other edge held', ER.uniq(X[X.other_held]))
    for k in ER.KINDS:
        line(f'  both edges defended at {k}', Both[Both.kind == k])
    line('  both edges defended and range-bound so far', Both[Both.bal])
    mde = lambda d1, d2=None: float(z * DSH * (1 / d1 + (0 if d2 is None else 1 / d2)) ** 0.5)   # noqa: E731
    for lab, m in (('B1 range-bound so far, above zero', mde(out['  range-bound so far (B1)']['days'])), ('B2 range-bound minus extended', mde(out['  range-bound so far (B1)']['days'], out['  already extended']['days'])),
                   ('B3 both edges defended, above zero', mde(out['both edges defended, later tests (B3)']['days']))):
        out[lab] = dict(mde_adr=round(m, 4), hold_rate_points=round(100 * m / (2 * DSH), 1)); print(f"{lab:52s} smallest findable {m:.4f} of ADR20 = a hold rate from {50 + 100 * m / (2 * DSH):.1f} in 100" if 'minus' not in lab else f"{lab:52s} smallest findable gap {m:.4f} of ADR20 = {100 * m / (2 * DSH):.1f} in 100")
    json.dump(out, open(os.path.join(OUT, 'count.json'), 'w'), indent=1)


def stats(Y):
    A, Bal, Ext, Both = _groups(Y); res = dict(B1=ED._arm(Bal, FAMILY_TESTS), B2=ED._gap(Bal, Ext, n_tests=FAMILY_TESTS), B3=ED._arm(Both, FAMILY_TESTS)); D_ = {}
    D_['tests from 10:30 on, all'] = ED._desc(A); D_['range-bound so far'] = ED._desc(Bal); D_['already extended'] = ED._desc(Ext); D_['extended one side only'] = ED._desc(Ext[~Ext.two_sided]); D_['extended on both sides (neutral so far)'] = ED._desc(A[A.two_sided])
    D_['both edges defended'] = ED._desc(Both); D_['both edges defended and range-bound so far'] = ED._desc(Both[Both.bal]); D_['later tests without the other edge held'] = ED._desc(ER.uniq(Y[(Y.num >= 2) & ~Y.other_held]))
    for lab, m in (('range-bound: 1st test', Bal.num == 1), ('range-bound: later tests', Bal.num >= 2), ('range-bound: floors', Bal.f == 1), ('range-bound: ceilings', Bal.f == -1), ('range-bound: after a narrow day', Bal.exp_y == -1),
                   ('range-bound: after an expansion day', Bal.exp_y == 1), ('range-bound: with the 5-day direction', Bal.with5 == 1), ('range-bound: against it', Bal.with5 == -1)) + tuple((f'range-bound at {k}', Bal.kind == k) for k in ER.KINDS):
        D_[lab] = ED._desc(Bal[m])
    for k in ER.KINDS:
        D_[f'both edges at {k}'] = ED._desc(Both[Both.kind == k])
    for lab, m in (('extended: 1st test', Ext.num == 1), ('extended: later tests', Ext.num >= 2)) + tuple((f'extended at {k}', Ext.kind == k) for k in ER.KINDS):   # review J232, optional 1
        D_[lab] = ED._desc(Ext[m])
    D_['range-bound by era'] = ED._eras(Bal); D_['extended by era'] = ED._eras(Ext); D_['both edges by era'] = ED._eras(Both); res['described'] = D_
    return res


def show(res):
    for t in ('B1', 'B2', 'B3'):
        print(t, json.dumps(res[t]))
    for k, v in res['described'].items():
        print(f'  {k}:', json.dumps(v))


def _syn(seed):
    B = M._fine(seed); rng = np.random.default_rng(seed); Vv = pd.DataFrame({'ns': B.ns, 'vol': rng.integers(50, 500, len(B)).astype(float)}); Z = GS.cash(B, Vv)
    T = L.sessions(B, mask=(B.et >= FB.C0) & (B.et <= FB.C1), min_bars=300); D = TV.day_table(Z, T)
    return Z, add_state(Z, D, ED.add_readings(Z, D, ER.find_all(Z, D, FB.refs(B, Z, T), T)))


def _score(Z, X):
    Y = ER.score(Z, X); Y['adv'] = ED.adverse(Z, Y)
    return Y


def null(lo, hi):
    """No-skill check on exact random walks: every arm should read about zero before costs."""
    YS, bad, n = [], 0, 0
    for seed in range(lo, hi):
        Z, X = _syn(seed); Y = _score(Z, X); b, k = ER.audit_frame(Z, Y); bad += b; n += k; Y['seed'] = seed; YS.append(Y)
    Y = pd.concat(YS, ignore_index=True); print('seeds', hi - lo, 'tests', len(Y), '| second method: results rebuilt', n, 'mismatches', bad)
    for lab, A in (('range-bound so far', Y[Y.bal]), ('already extended', Y[Y.extended]), ('both edges defended', Y[Y.both]), ('later, other edge not held', Y[(Y.num >= 2) & ~Y.other_held])):
        R = A.pnl / A.d; per = R.groupby(A.seed).mean(); print(f"{lab:28s} n {len(A):6d} | mean {R.mean():+.4f} of the distance (se over seeds {per.std(ddof=1) / np.sqrt(len(per)):.4f}) | held {np.mean(A.why == 'target'):.3f} broke {np.mean(A.why == 'stop'):.3f}")
    assert bad == 0


def dryrun():
    YS = []
    for seed in (900, 901, 902, 903):
        Z, X = _syn(seed); Y = _score(Z, X); assert ER.audit_frame(Z, Y)[0] == 0; Y['trade_date'] = Y.trade_date + pd.Timedelta(days=200 * (seed - 900)); YS.append(Y)
    res = stats(pd.concat(YS, ignore_index=True)); show(res); json.dumps(res); print('dryrun ok (made-up walks; nothing saved)')


def run():
    lk, fx = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'tests_state.parquet'); assert os.path.exists(fx), 'run the count stage first'; assert not os.path.exists(os.path.join(OUT, 'result.json')), 'the look is spent'
    Z, D, R, T = ER._load(); X = pd.read_parquet(fx); assert pd.to_datetime(X.trade_date).max() <= pd.Timestamp(TV.HI)
    look = int(open(lk).read()) if os.path.exists(lk) else L.log_look(dict(family='tpo_value_edge_20261207', dataWindow=f'{TV.LO}..{TV.HI}', kind='EXPLORE', tests=3,
                           label="row 83: fading a tested edge on a range-bound day: range-bound so far (no move outside the first-hour range), against already extended, and both edges of the range tested and held",
                           script='scripts/edge_plan/edge_balance.py', prereg='docs/TPO_VALUE_EDGE_PREREG_20261207.md', claimSlug='edge_balance_20261207', ref='register row 83',
                           notes="the family's counted tests 9, 10 and 11 (x11 on each); the fade of row 366 (first-passage 0.15 ADR20 each way); NQ only; the day's state read only up to the bar before each test's poke"))
    if look is None:
        sys.exit('look not logged (the ledger keeps one row per ref), nothing read')
    open(lk, 'w').write(str(look)); print('look', look); Y = _score(Z, X); Y.to_parquet(os.path.join(OUT, 'scored.parquet')); res = stats(Y); res['look'] = str(look)
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=str); show(res)


def audit():
    Z, D, R, T = ER._load(); Y = pd.read_parquet(os.path.join(OUT, 'scored.parquet')); b, n = ER.audit_frame(Z, Y); S = pd.read_parquet(os.path.join(ER.OUT, 'scored.parquet')); key = ['kind', 'f', 'trade_date', 'num']
    J = Y.merge(S[key + ['pnl', 'why', 'm_pnl']], on=key, suffixes=('', '_366')); same = int(((J.pnl == J.pnl_366) & (J.why == J.why_366) & (J.m_pnl == J.m_pnl_366)).sum())
    X2 = add_state(Z, D, pd.read_parquet(os.path.join(ED.OUT, 'tests_readings.parquet'))); cols = ['bal', 'extended', 'two_sided', 'other_held', 'both']; st = bool((X2[cols].to_numpy() == Y[cols].to_numpy()).all())
    print(f'results rebuilt by the second method: {n} mismatches {b} | equal to row 366 saved results: {same} of {len(Y)} | day states rebuilt equal: {st}'); assert b == 0 and same == len(Y) == len(J) and st


def selftest():
    n = 0; et = np.array([570, 600, 629, 630, 640, 650, 660])                      # first hour = the bars before 10:30 (630): high 110, low 100
    h = np.array([105, 110, 108, 109, 113, 111, 120]); l = np.array([100, 104, 103, 102, 107, 97, 99]); up, dn = outside_so_far(et, h, l)
    assert up.tolist() == [0, 0, 0, 0, 3, 3, 10] and dn.tolist() == [0, 0, 0, 0, 0, 3, 3], (up, dn); n += 1        # 113 - 110 = 3 at 640; 100 - 97 = 3 at 650; 120 - 110 = 10 at 660
    u2, d2 = outside_so_far(np.array([640, 650]), np.array([5, 6]), np.array([1, 2])); assert np.isnan(u2).all() and np.isnan(d2).all(); n += 1   # no first-hour bar: no state
    assert other_edge_held(50, [60, 49]) and not other_edge_held(50, [50, 70]) and not other_edge_held(50, []); n += 1   # the other edge's reclaim must come BEFORE this poke
    print('selftest:', n, 'cases pass')


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else ''
    if st == 'null':
        null(int(sys.argv[2]), int(sys.argv[3]))
    else:
        {'selftest': selftest, 'count': count, 'dryrun': dryrun, 'run': run, 'audit': audit}.get(st, lambda: sys.exit(__doc__))()
