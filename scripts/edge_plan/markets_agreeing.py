"""Markets agreeing (register row 320; FROZEN prereg docs/MARKETS_AGREEING_PREREG_20261205.md; family / claim markets_agreeing_20261205).
At a decision clock, NQ + ES + RTY each moved one way since the 09:30 open (rank against their own prior 60 sessions at or past the cut) and the
front VX contract moved the other way. Trade NQ with the move at the next bar's open, +-0.25 ADR20, 120 minutes (the family recipe, V.rides).
Cells: PM (14:00) and AM_NEW (09:59, sessions where the strong open did not fire that way). Window 2017-06-08..2025-05-16 only.
Stages: selftest (synthetic) | describe (COUNTS ONLY, fixes the cut, reads no outcome) | screen (logs its look first).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/markets_agreeing.py <stage>"""
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import opening_half_hour as OH  # noqa: E402
import opening_half_hour_sealed as S  # noqa: E402
import opening_half_hour_vault as V  # noqa: E402

sys.path.insert(0, os.path.join(V.ROOT, 'scripts', 'quant'))
import panel as P  # noqa: E402
import validate as VAL  # noqa: E402

Q = V.Q; FAMILY = CLAIM = 'markets_agreeing_20261205'; PREREG = 'docs/MARKETS_AGREEING_PREREG_20261205.md'; OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'markets_agreeing')
WINDOW = ('2017-06-08', '2025-05-16'); ROOTS = ('NQ', 'ES', 'RTY'); CLOCKS = {'AM': 599, 'PM': 840}
K, HZ, FLOOR, ALPHA, HALF, LATE, ADR_TODAY = 0.25, 120, 0.05, 0.05, '2021-06-01', '2023-01-01', 637.9
CUTS, MIN_PER_YEAR, MIN_N, SD_TRADE, EPS = (0.80, 0.70, 0.60), 60, 300, 0.85, 1e-9
OPEN_CLOCK, FIRST_TOL, LAST_TOL, VX_FIRST, VX_LAST, VX_MIN = 571, 4, 5, 580, 10, 10      # data availability, not trading thresholds


# ---------------------------------------------------------------- readings (bars closed by the decision clock only, hr-020)
def index_moves(B, T):
    """Per session: 09:30 bar open -> close of the last bar closed by clock T. clock = the bar's start + 1 minute (DA.minutes_frame)."""
    w = B[(B.clock >= OPEN_CLOCK) & (B.clock <= T)]
    d = w.groupby('trade_date', sort=True).agg(c0=('clock', 'first'), c1=('clock', 'last'), o=('open', 'first'), c=('close', 'last'), k0=('contract', 'first'), k1=('contract', 'last'), ns=('ns', 'last'))
    if 'thin' in B.columns:
        d['thin'] = w.groupby('trade_date', sort=True).thin.first().astype(bool)
    return d


def vx_minutes():
    """The front VX contract's RTH minutes (bar starts 09:30..13:59 ET) per trade date; front = the panel's daily row (sealed + vault dropped by load)."""
    D = P.load('VX', 'daily'); D = D[(D.index >= pd.Timestamp(WINDOW[0])) & (D.index <= pd.Timestamp(WINDOW[1]))]; files = P.contract_files('VX'); out = []
    for c in sorted(D.contract.dropna().unique()):
        m = P.minutes_frame(pd.read_parquet(files[c], columns=['open', 'close'])); m = m[(m.et_min >= 570) & (m.et_min < CLOCKS['PM'])]
        out.append(m[m.trade_date.isin(D.index[D.contract == c])][['trade_date', 'et_min', 'open', 'close']])
    X = pd.concat(out, ignore_index=True).sort_values(['trade_date', 'et_min']).reset_index(drop=True)
    assert len(X) and X.trade_date.max() <= pd.Timestamp(WINDOW[1]) and X.trade_date.min() >= pd.Timestamp(WINDOW[0])
    return X


def vx_moves(X, T):
    w = X[X.et_min + 1 <= T]; d = w.groupby('trade_date', sort=True).agg(c0=('et_min', 'first'), c1=('et_min', 'last'), o=('open', 'first'), c=('close', 'last'), n=('open', 'size'))
    return (d.c / d.o - 1).where((d.c0 + 1 <= VX_FIRST) & (d.c1 + 1 >= T - VX_LAST) & (d.n >= VX_MIN))


def ranked(mv):
    mv = mv.sort_index(); return pd.Series(OH.prior_pct(mv.to_numpy(float)), index=mv.index)


def table(F, X, T, cut):
    """One row per NQ session with every reading at clock T: moves, ranks, agree (+1 / -1 / 0), nq_side (NQ's own condition), ns = NQ's decision bar."""
    cols = {}
    for r in ROOTS:
        d = index_moves(F[r], T); ok = (d.c0 <= OPEN_CLOCK + FIRST_TOL) & (d.k0 == d.k1) & ((d.c1 == T) if r == 'NQ' else (d.c1 >= T - LAST_TOL))
        if r == 'NQ':
            ok &= ~d.thin; base = d
        mv = (d.c / d.o - 1).where(ok); cols['m' + r] = mv; cols['p' + r] = ranked(mv)
    mv = vx_moves(X, T); cols['mVX'] = mv; cols['pVX'] = ranked(mv)
    E = pd.DataFrame(cols).join(base[['ns', 'k1']].rename(columns={'k1': 'contract'})); E['adr'] = Q.adr20(F['NQ']).reindex(E.index)
    E = E.dropna(); E = E[(E.adr > 0) & (E.index >= pd.Timestamp(WINDOW[0])) & (E.index <= pd.Timestamp(WINDOW[1]))]
    hi, lo = cut - EPS, 1 - cut + EPS
    up = (E.mNQ > 0) & (E.mES > 0) & (E.mRTY > 0) & (E.mVX < 0) & (E.pNQ >= hi) & (E.pES >= hi) & (E.pRTY >= hi) & (E.pVX <= lo)
    dn = (E.mNQ < 0) & (E.mES < 0) & (E.mRTY < 0) & (E.mVX > 0) & (E.pNQ <= lo) & (E.pES <= lo) & (E.pRTY <= lo) & (E.pVX >= hi)
    E['agree'] = np.where(up, 1, np.where(dn, -1, 0)); E['nq_side'] = np.where((E.mNQ > 0) & (E.pNQ >= hi), 1, np.where((E.mNQ < 0) & (E.pNQ <= lo), -1, 0))
    E['ns'] = E.ns.astype('int64'); E.index.name = 'trade_date'
    return E.reset_index()


def strong_open(B):
    """The registered strong-open rule's direction per session (0 = no event); the frozen table (hr-022)."""
    t = V.table(B, V.CFG['rules']['IN_BEFORE']['clock'], V.CFG['rules']['IN_BEFORE']['reading'])
    return pd.Series(np.where(t.fifth, t.s, 0), index=pd.to_datetime(t.trade_date))


def cells(E, tag, so=None):
    """Named event sets at one clock: each a frame with s = the trade's direction."""
    a = E[E.agree != 0].assign(s=lambda d: d.agree); al = E[(E.nq_side != 0) & (E.agree == 0)].assign(s=lambda d: d.nq_side); out = {f'{tag}_ALL': a, f'{tag}_NQ_ALONE': al, f'{tag}_ALWAYS_LONG': E.assign(s=1)}
    if so is not None:
        d = so.reindex(a.trade_date).fillna(0).to_numpy(); out[f'{tag}_NEW'] = a[d != a.s.to_numpy()]; out[f'{tag}_IN_STRONG_OPEN'] = a[d == a.s.to_numpy()]
        sd = so.reindex(E.trade_date).fillna(0).to_numpy(); x = E.assign(s=sd.astype(int)); x = x[x.s != 0]
        out['SO_WITH_AGREEMENT'] = x[x.agree == x.s]; out['SO_WITHOUT_AGREEMENT'] = x[x.agree != x.s]
    return {k: v.sort_values('ns').reset_index(drop=True) for k, v in out.items()}


# ---------------------------------------------------------------- statistics
def stat(Z):
    x = Z.ride.to_numpy(float); p, ci, mde = V.p_one(x, Z.trade_date.to_numpy()); h = (Z.trade_date < pd.Timestamp(HALF)).to_numpy(); late = (Z.trade_date >= pd.Timestamp(LATE)).to_numpy()
    flips = np.random.default_rng(320_001).choice([-1.0, 1.0], (10000, len(x))); m = lambda q: float(q.mean()) if len(q) else float('nan')      # noqa: E731
    return dict(n=int(len(x)), effect=m(x), ci90=ci, p=float(p), mde80=float(mde), won=int((x > 0).sum()), lost=int((x < 0).sum()), neither=int((x == 0).sum()), halves=[m(x[h]), m(x[~h])], late=[int(late.sum()), m(x[late])],
                usd=float(2 * ((Z.gross / Z.adr).mean() * ADR_TODAY - Q.COST)), coin=float(((flips * x).mean(1) >= x.mean()).mean()), long=[int((Z.s == 1).sum()), m(x[(Z.s == 1).to_numpy()])], short=[int((Z.s == -1).sum()), m(x[(Z.s == -1).to_numpy()])],
                by_year={str(y): [int(len(g)), float(g.ride.mean())] for y, g in Z.groupby(Z.trade_date.dt.year)})


def diff_ci(A, B2):
    """Mean ride of A minus B2 with a 90% day-block interval (the two sets never share a day)."""
    a, b = Q.boot_mean(A.ride.to_numpy(float), A.trade_date.to_numpy(), seed=320_002), Q.boot_mean(B2.ride.to_numpy(float), B2.trade_date.to_numpy(), seed=320_003); d = a - b
    return [float(A.ride.mean() - B2.ride.mean()), float(np.percentile(d, 5)), float(np.percentile(d, 95)), float((d <= 0).mean())]


def show(name, r):
    print(f"{name}: n {r['n']} | targets minus stops {r['effect']:+.3f} [90% {r['ci90'][0]:+.3f}, {r['ci90'][1]:+.3f}] one-sided p {r['p']:.4f}" + (f" Holm {r['holm']:.4f}" if 'holm' in r else '') +
          f" | targets / stops / neither {r['won']} / {r['lost']} / {r['neither']} | halves {r['halves'][0]:+.3f} / {r['halves'][1]:+.3f} | 2023-25: n {r['late'][0]}, {r['late'][1]:+.3f} | $ per MNQ at ADR {ADR_TODAY} {r['usd']:+.2f} | "
          f"long n {r['long'][0]} {r['long'][1]:+.3f}, short n {r['short'][0]} {r['short'][1]:+.3f} | coin-flip reaches it {r['coin']:.3f}" + (f" -> {r['verdict']}" if 'verdict' in r else ''), flush=True)


def load():
    F = {r: V.frame(r, 'calib') for r in ROOTS}
    for r in ROOTS:
        assert F[r].trade_date.max() <= pd.Timestamp(WINDOW[1])
    return F, vx_minutes()


# ---------------------------------------------------------------- stages
def describe():
    """COUNTS ONLY: sessions with readings and events per cut and clock; fixes the cut by the prereg's rule. No ride, no price after the decision bar."""
    F, X = load(); so = strong_open(F['NQ']); res = {'cuts': {}}; os.makedirs(OUT, exist_ok=True)
    for cut in CUTS:
        row = {}
        for tag, T in CLOCKS.items():
            E = table(F, X, T, cut); yrs = len(E) / 252.0; C = cells(E, tag, so if tag == 'AM' else None); a = C[f'{tag}_ALL']
            row[tag] = dict(sessions=int(len(E)), first=str(E.trade_date.min().date()), last=str(E.trade_date.max().date()), events=int(len(a)), per_year=float(len(a) / yrs), long=int((a.s == 1).sum()), short=int((a.s == -1).sum()), nq_alone=int(len(C[f'{tag}_NQ_ALONE'])))
            if tag == 'AM':
                row[tag].update(new=int(len(C['AM_NEW'])), in_strong_open=int(len(C['AM_IN_STRONG_OPEN'])), strong_open_events=int(len(C['SO_WITH_AGREEMENT']) + len(C['SO_WITHOUT_AGREEMENT'])), so_with=int(len(C['SO_WITH_AGREEMENT'])))
            print(f"cut {cut:.2f} {tag}: {json.dumps(row[tag])}", flush=True)
        res['cuts'][f'{cut:.2f}'] = row
    ok = [c for c in CUTS if res['cuts'][f'{c:.2f}']['PM']['per_year'] >= MIN_PER_YEAR]; cut = max(ok) if ok else min(CUTS); res['cut'] = cut; res['rule_met'] = bool(ok); r = res['cuts'][f'{cut:.2f}']
    counted = ['PM'] + (['AM_NEW'] if r['AM']['new'] >= MIN_N else []); res['counted'] = counted
    for c, n in (('PM', r['PM']['events']), ('AM_NEW', r['AM']['new'])):
        se = SD_TRADE / np.sqrt(max(n, 1)); z = 1.96 if len(counted) > 1 else 1.645; res[f'power_{c}'] = dict(n=n, se=float(se), found_80pct=float((z + 0.84) * se))
        print(f"{c}: n {n} | standard error about {se:.3f} | a true effect of {(z + 0.84) * se:+.3f} is found 80% of the time ({'counted' if c in counted else 'described only: under ' + str(MIN_N)})")
    print(f"CUT FIXED BY COUNTS: {cut:.2f} (rule met: {bool(ok)}); counted cells: {counted}")
    json.dump(res, open(os.path.join(OUT, 'describe.json'), 'w'), indent=1)


def screen():
    D = json.load(open(os.path.join(OUT, 'describe.json'))); cut, counted = D['cut'], D['counted']; mk = os.path.join(OUT, 'look_screen.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow=f'{WINDOW[0]}..{WINDOW[1]} NQ + ES + RTY stitched 1-min bars, front VX 1-min bars', kind='EXPLORE', tests=len(counted),
                                                 label=f'Row 320: markets agreeing (NQ + ES + RTY one way, VX the other), cut {cut}, counted cells {", ".join(counted)}, one-sided, Holm 0.05', script='scripts/edge_plan/markets_agreeing.py',
                                                 prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_screen1', notes=dict(k=K, horizon=HZ, cut=cut)))) + '\n')
    print('look', open(mk).read().strip(), flush=True)
    F, X = load(); so = strong_open(F['NQ']); res = {}; Zs = {}
    for tag, T in CLOCKS.items():
        E = table(F, X, T, cut); E.to_parquet(os.path.join(OUT, f'table_{tag}.parquet'))
        for name, ev in cells(E, tag, so if tag == 'AM' else None).items():
            Z = V.rides(F['NQ'], ev, 0, K, HZ); Z.to_parquet(os.path.join(OUT, f'rides_{name}.parquet')); Zs[name] = Z; res[name] = stat(Z)
        for r in ('ES', 'RTY'):                                                   # the same events, that market's own bars and range (targets minus stops only)
            d = index_moves(F[r], T); d = d[d.c1 == T]; a = Zs[f'{tag}_NEW' if tag == 'AM' else f'{tag}_ALL'][['trade_date', 's']].merge(d[['ns', 'k1']].rename(columns={'k1': 'contract'}).reset_index(), on='trade_date')
            a['adr'] = Q.adr20(F[r]).reindex(a.trade_date).to_numpy(float); a = a[a.adr > 0].sort_values('ns').reset_index(drop=True); x = V.rides(F[r], a, 0, K, HZ).ride
            res[f'{tag}_{r}'] = dict(n=int(len(x)), effect=float(x.mean())); print(f"{tag} events on {r}: n {len(x)}, targets minus stops {x.mean():+.3f}")
    key = lambda c: 'PM_ALL' if c == 'PM' else c                                 # noqa: E731  (the PM cell = every agreement event at 14:00)
    for c, hp in zip(counted, VAL.holm([res[key(c)]['p'] for c in counted])):
        r = res[key(c)]; r['holm'] = float(hp); r['survives'] = bool(hp < ALPHA and r['effect'] >= FLOOR and min(r['halves']) > 0 and r['late'][1] > 0 and r['usd'] > 0); r['verdict'] = 'SURVIVES THE SCREEN (a lead)' if r['survives'] else 'NOT SHOWN'
    for name in sorted(res):
        if 'ci90' in res[name]:
            show(name, res[name]); print('   by year:', ', '.join(f"{y} {v[1]:+.3f} (n {v[0]})" for y, v in res[name]['by_year'].items()))
    for a, b in (('PM_ALL', 'PM_NQ_ALONE'), ('AM_ALL', 'AM_NQ_ALONE'), ('SO_WITH_AGREEMENT', 'SO_WITHOUT_AGREEMENT')):
        d = diff_ci(Zs[a], Zs[b]); res[f'{a}_minus_{b}'] = d; print(f"{a} minus {b}: {d[0]:+.3f} [90% {d[1]:+.3f}, {d[2]:+.3f}], share of draws at or below zero {d[3]:.3f} (described)")
    json.dump(dict(cut=cut, counted=counted, look=open(mk).read().strip(), cells=res), open(os.path.join(OUT, 'screen.json'), 'w'), indent=1, default=float)


# ---------------------------------------------------------------- selftest (synthetic only)
def synth(n_days=260, seed=0, plant=0.0, T=CLOCKS['PM']):
    """Four synthetic markets on one common factor (VX loads negatively). plant = extra NQ drift per minute after clock T, in the direction of NQ's move so far."""
    rng = np.random.default_rng(seed); days = pd.bdate_range('2020-01-01', periods=n_days); F = {r: [] for r in ROOTS}; xs = []; px = {r: 10000.0 for r in ROOTS}; vx = 20.0
    for d in days:
        f = rng.normal(0, 1.0, 390) * 1e-4; base = int(d.value) + 570 * 60 * 10**9
        for r, beta in zip(ROOTS, (1.2, 1.0, 1.1)):
            ret = beta * f + rng.normal(0, 4e-5, 390)
            if r == 'NQ' and plant:
                ret[T - 570:] += plant * np.sign(ret[:T - 570].sum())
            c = px[r] * np.exp(np.cumsum(ret)); o = np.concatenate([[px[r]], c[:-1]]); px[r] = c[-1]
            F[r].append(pd.DataFrame({'ns': base + np.arange(390) * 60 * 10**9, 'trade_date': d, 'clock': np.arange(571, 961), 'contract': 'X', 'open': o, 'high': np.maximum(o, c) * 1.00005, 'low': np.minimum(o, c) * 0.99995, 'close': c, 'thin': False}))
        rv = -5.0 * f + rng.normal(0, 2e-4, 390); c = vx * np.exp(np.cumsum(rv)); o = np.concatenate([[vx], c[:-1]]); vx = c[-1]
        xs.append(pd.DataFrame({'trade_date': d, 'et_min': np.arange(570, 960), 'open': o, 'close': c}))
    return {r: pd.concat(v, ignore_index=True) for r, v in F.items()}, pd.concat(xs, ignore_index=True)


def selftest():
    T, cut, ok = CLOCKS['PM'], 0.60, []
    F, X = synth(seed=1); E = table(F, X, T, cut); n_ev = int((E.agree != 0).sum()); ok.append(('events exist on synthetic data', n_ev > 30 and (E.agree == 1).any() and (E.agree == -1).any()))
    F2 = {r: b.copy() for r, b in F.items()}; X2 = X.copy()                                      # no lookahead: scramble everything at or after the decision clock
    for r in ROOTS:
        m = F2[r].clock > T; F2[r].loc[m, ['open', 'high', 'low', 'close']] *= 1.37
    X2.loc[X2.et_min + 1 > T, ['open', 'close']] *= 0.61; E2 = table(F2, X2, T, cut); cols = ['mNQ', 'mES', 'mRTY', 'mVX', 'pNQ', 'pES', 'pRTY', 'pVX', 'agree', 'nq_side']
    ok.append(('bars after the decision clock change no reading', E[cols].equals(E2[cols])))
    F3 = {r: b.copy() for r, b in F.items()}; last = F3['NQ'].trade_date.max()                    # ranks use earlier sessions only: change the last session
    for r in ROOTS:
        m = F3[r].trade_date == last; F3[r].loc[m, ['open', 'high', 'low', 'close']] = F3[r].loc[m, ['open', 'high', 'low', 'close']].to_numpy()[::-1]
    E3 = table(F3, X, T, cut); ok.append(('a later session changes no earlier row', E[E.trade_date < last][cols].equals(E3[E3.trade_date < last][cols])))
    Fm = {}                                                                                       # mirror: reciprocal prices flip every move and reverse every rank
    for r in ROOTS:
        b = F[r].copy(); b['open'], b['close'], b['high'], b['low'] = 1e8 / F[r].open, 1e8 / F[r].close, 1e8 / F[r].low, 1e8 / F[r].high; Fm[r] = b
    Xm = X.assign(open=400.0 / X.open, close=400.0 / X.close); Em = table(Fm, Xm, T, cut); ok.append(('the mirror market gives the mirror events', len(E) == len(Em) and (E.agree.to_numpy() == -Em.agree.to_numpy()).all()))
    d = vx_moves(X[(X.et_min < 575) | (X.et_min > 600)], CLOCKS['AM']); ok.append(('a VX window with too few bars has no reading', bool(d.isna().all())))
    for plant, name in ((0.0, 'no plant gives about zero'), (6e-5, 'a planted continuation is found')):
        Fp, Xp = synth(n_days=420, seed=7, plant=plant); Ep = table(Fp, Xp, T, cut); a = cells(Ep, 'PM')['PM_ALL']; Z = V.rides(Fp['NQ'], a, 0, K, HZ); r = stat(Z); se = r['mde80'] / 2.8
        ok.append((f"{name} (n {r['n']}, {r['effect']:+.3f}, p {r['p']:.4f})", (abs(r['effect']) < 3 * se) if plant == 0 else (r['p'] < 0.01 and r['effect'] > 0.2)))
    for name, good in ok:
        print('ok  ' if good else 'FAIL', name)
    sys.exit(0 if all(g for _, g in ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'describe': describe, 'screen': screen}[sys.argv[1]]()
