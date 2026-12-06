"""Row 329: three checks on row 327's break-trade picker (prereg docs/STACKED_PICKER_CHECKS_PREREG_20261205.md; family stacked_picker_checks_20261205).
B (the test): row 327's walk-forward picker models, fitted only on NQ's past, scored on ES and RTY break trades of the same years; gap TAKEN - SKIPPED per market, Holm.
A (described): which plain rule the picker is closest to, on the NQ walk-forward trades.      C (described): the evaluation race with the strong open.
D (section 7, the second test): the plain rule (near half of yesterday's range) on ES and RTY, with an audit of its NQ figure.
No bar after 2025-05-16, none of 2010-2016.   Stages: parity | power | run (refuses a second run) | rule (refuses a second run) | race
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/stacked_picker_checks.py <stage>"""
import json
import math
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import older_years_checks as OYC  # noqa: E402
import opening_half_hour_sealed as S  # noqa: E402
import opening_half_hour_vault as V  # noqa: E402
import stacked_picker as SP  # noqa: E402
import stacked_score as SS  # noqa: E402

Q = V.Q
FAMILY = CLAIM = 'stacked_picker_checks_20261205'; PREREG = 'docs/STACKED_PICKER_CHECKS_PREREG_20261205.md'; SCRIPT = 'scripts/edge_plan/stacked_picker_checks.py'
OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'stacked_picker_checks'); PICK = os.path.join(SS.OUT, 'picker_NQ.parquet'); COLS = SS.FEATS + SS.EXTRA
MARKETS, ALPHA, ADR = ('ES', 'RTY'), 0.05, SS.ADR_NOW
RULES = {'with the night': lambda f: f.night > 0, 'beyond yesterday\'s cash range': lambda f: f.out_pd > 0, 'upper half of yesterday\'s range': lambda f: f.p_pd > 0,
         'beyond yesterday\'s close': lambda f: f.p_pdc > 0, 'night flow with the break': lambda f: f.flow_night > 0,
         'with the night AND beyond yesterday\'s close': lambda f: (f.night > 0) & (f.p_pdc > 0)}


def look(name, tests, label, notes):
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, f'look_{name}.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow='2016-09-09..2025-05-16 NQ + ES + RTY 1-min bars (explore history; no bar after 2025-05-16, none of 2010-2016)', kind='EXPLORE',
                                                tests=tests, label=label, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_{name}', notes=notes))) + '\n')
    print('look', open(mk).read().strip(), flush=True); return open(mk).read().strip()


def ns(dates):
    return pd.DatetimeIndex(dates).as_unit('ns').asi8


def nq():
    """Row 327's NQ trade table, exactly as its Test 2 built it."""
    N, E = SS.tables(); Tr, X, y = SS.t2_table(N, pd.read_parquet(SS.TRADES)); return N, E, Tr, X, y


def fold_models(X, y, dates):
    """walk_t2's blocks; one frozen-recipe model per block, fitted on the NQ trades before it (strictly earlier sessions). te = the block's own NQ rows;
    start = its first NQ session; last = the last NQ session of all."""
    dn = pd.DatetimeIndex(dates).asi8; dz = ns(dates); out = []
    for tr, te in SS.VAL.purged_walk_forward(dn, dn, n_folds=SS.NF, expanding=True, min_train=SS.MIN_TRAIN):
        assert dn[tr].max() < dn[te].min(); out.append(dict(te=te, start=int(dz[te].min()), last=int(dz.max()), fz=SP.fit(X[tr], y[tr])))
    return out


def score(models, X, dates):
    """Another market's trades: a block runs from its first NQ session to the day before the next block's first, so every trade is scored by a model fitted
    only on NQ sessions before the trade's own date."""
    dz = ns(dates); F = np.full(len(dz), np.nan); T = np.zeros(len(dz), bool)
    for k, mo in enumerate(models):
        hi = models[k + 1]['start'] if k + 1 < len(models) else mo['last'] + 1; m = (dz >= mo['start']) & (dz < hi)
        if m.any():
            F[m] = SP.forecast(X[m], mo['fz']); T[m] = F[m] >= mo['fz']['median']
    return F, T


def parity_ok(models, Tr, X):
    """The block models, scored on their own NQ rows, must reproduce row 327's saved walk-forward forecasts and TAKEN flags exactly."""
    K = pd.read_parquet(PICK); assert (K.ns.to_numpy() == Tr.ns.to_numpy()).all() and (K.cell.to_numpy() == Tr.cell.to_numpy()).all()
    F = np.full(len(Tr), np.nan); T = np.zeros(len(Tr), bool); o = K.oos.to_numpy()
    for mo in models:
        F[mo['te']] = SP.forecast(X[mo['te']], mo['fz']); T[mo['te']] = F[mo['te']] >= mo['fz']['median']
    ok = bool((np.isfinite(F) == o).all() and np.allclose(F[o], K.f.to_numpy(float)[o], atol=1e-12) and (T[o] == K.taken.to_numpy()[o]).all())
    print(f'parity with row 327: {int(o.sum())} forecasts, max difference {np.abs(F[o] - K.f.to_numpy(float)[o]).max():.2e}, TAKEN flags equal {bool((T[o] == K.taken.to_numpy()[o]).all())} -> {"OK" if ok else "FAIL"}', flush=True)
    return ok, K


def market(root, E):
    """A market's break trades (row 325's functions) and their signals (row 327's functions). ES is already linked to NQ; RTY is linked to ES."""
    D = E if root == 'ES' else SS.link(SS.load(root), E); B = V.frame(root, 'calib'); _, Z, _, _, _ = OYC.book(B); del B
    return SS.t2_table(D, Z)


def gap(y, a, days):
    return SS.diff_one(y, a, ~a, days)


def plain(y, a):
    return float(SS.usd(y[a]) - SS.usd(y[~a])) if a.any() and (~a).any() else float('nan')


def holm(ps):
    order = sorted(ps, key=ps.get); out = {}; alive = True
    for k, name in enumerate(order):
        alive = alive and ps[name] <= ALPHA / (len(order) - k); out[name] = alive
    return out


def power():
    lk = look('power', 0, 'Row 329 power from the spreads only: the standard error of a TAKEN - SKIPPED gap on ES and RTY break trades (no gap is printed)', {'stage': 'power'})
    N, E, Tr, X, y = nq(); models = fold_models(X, y, Tr.trade_date); ok, _ = parity_ok(models, Tr, X); assert ok; res = dict(look=lk); z = lambda p: {0.05: 1.6449, 0.025: 1.96}[p]   # noqa: E731
    for root in MARKETS:
        Tm, Xm, ym = market(root, E); F, T = score(models, Xm, Tm.trade_date); o = np.isfinite(F); yy, tt, d = ym[o], T[o], ns(Tm.trade_date)[o]; ud, inv = np.unique(d, return_inverse=True)
        rng = np.random.default_rng(329_001); g = []
        for _ in range(600):                                                         # day-block bootstrap of the gap; only its spread is kept
            w = np.bincount(rng.integers(0, len(ud), len(ud)), minlength=len(ud))[inv].astype(float); a, b = (w * tt).sum(), (w * ~tt).sum()
            g.append((w * tt * yy).sum() / a - (w * ~tt * yy).sum() / b)
        se = float(2 * ADR * np.std(g)); pw = {f'{e}@{p}': 0.5 * (1 + math.erf((e / se - z(p)) / math.sqrt(2))) for e in (33.5, 17.0) for p in (0.05, 0.025)}
        res[root] = dict(n=int(o.sum()), first=str(pd.Timestamp(Tm.trade_date[o].min()).date()), last=str(pd.Timestamp(Tm.trade_date[o].max()).date()), taken_share=float(tt.mean()), sd_usd=float(2 * ADR * yy.std()), se_gap_usd=se, power=pw)
        print(f"{root}: {res[root]['n']} trades {res[root]['first']}..{res[root]['last']}, TAKEN share {tt.mean():.2f}, spread {res[root]['sd_usd']:.0f}, standard error of the gap {se:.1f}; "
              f"a gap of 33.5 found {100 * pw['33.5@0.05']:.0f}% (bar 0.05) / {100 * pw['33.5@0.025']:.0f}% (bar 0.025); a gap of 17 found {100 * pw['17.0@0.05']:.0f}% / {100 * pw['17.0@0.025']:.0f}%", flush=True)
    open(os.path.join(OUT, 'power.json'), 'w').write(SS.jd(res))


def run():
    rp = os.path.join(OUT, 'result.json')
    if os.path.exists(rp):
        sys.exit('refused: the one scoring is done (' + rp + ')')
    lk = look('run', 2, 'Row 329: NQ-trained walk-forward picker models on ES and RTY break trades (gap TAKEN - SKIPPED above zero, one-sided, Holm 0.05 across the two markets); plain rules and the race described', {'stage': 'run'})
    N, E, Tr, X, y = nq(); models = fold_models(X, y, Tr.trade_date); ok, K = parity_ok(models, Tr, X); assert ok
    half, late = pd.Timestamp(SS.HALF), pd.Timestamp(SS.LATE); res = dict(look=lk, A={}, B={}); fz = SP.load()
    # ---- B: other markets
    nqk = pd.DataFrame({'trade_date': pd.to_datetime(Tr.trade_date.to_numpy()), 'cell': Tr.cell.to_numpy(), 'nq_y': y, 'nq_taken': K.taken.to_numpy(), 'nq_oos': K.oos.to_numpy()})
    for root in MARKETS:
        Tm, Xm, ym = market(root, E); F, T = score(models, Xm, Tm.trade_date); o = np.isfinite(F); d = pd.to_datetime(Tm.trade_date.to_numpy()); r = gap(ym[o], T[o], d[o])
        own = F >= np.nanmedian(F[o]); full = SP.forecast(Xm, fz) >= fz['median']
        M = pd.DataFrame({'trade_date': d[o], 'cell': Tm.cell.to_numpy()[o], 'y': ym[o], 'taken': T[o]}).merge(nqk[nqk.nq_oos], on=['trade_date', 'cell'], how='inner')
        r.update(halves=[plain(ym[o & (d < half)], T[o & (d < half)]), plain(ym[o & (d >= half)], T[o & (d >= half)])], late=plain(ym[o & (d >= late)], T[o & (d >= late)]), taken_share=float(T[o].mean()),
                 own_median_gap=plain(ym[o], own[o]), full_sample_weights_gap=plain(ym[o], full[o]), book_usd=SS.usd(ym[o]),
                 by_cell={c: plain(ym[o & (Tm.cell.to_numpy() == c)], T[o & (Tm.cell.to_numpy() == c)]) for c in ('ON_BO', 'IB_BO')},
                 by_side={s: plain(ym[o & (Tm.side.to_numpy() == v)], T[o & (Tm.side.to_numpy() == v)]) for s, v in (('long', 1.0), ('short', -1.0))},
                 with_nq=dict(matched=int(len(M)), outcome_corr=float(np.corrcoef(M.y, M.nq_y)[0, 1]), same_tag=float((M.taken == M.nq_taken).mean()),
                              gap_where_nq_skipped=plain(M.y.to_numpy()[~M.nq_taken.to_numpy()], M.taken.to_numpy()[~M.nq_taken.to_numpy()])))
        res['B'][root] = r
    hp = holm({m: res['B'][m]['p_one'] for m in MARKETS})
    for root in MARKETS:
        r = res['B'][root]; r['holm'] = bool(hp[root]); r['label'] = 'REPLICATES' if hp[root] else ('LEANS THE SAME WAY' if r['diff_usd'] > 0 else 'NOT SHOWN')
        print(f"B {root}: TAKEN {r['taken_usd']:+.2f} (n {r['n'][0]}) vs SKIPPED {r['skipped_usd']:+.2f} (n {r['n'][1]}); gap {r['diff_usd']:+.2f} [{r['ci90'][0]:+.2f}, {r['ci90'][1]:+.2f}] p {r['p_one']:.4f} -> {r['label']}; "
              f"halves {r['halves'][0]:+.1f} / {r['halves'][1]:+.1f}, 2023-25 {r['late']:+.1f}; ranges ON {r['by_cell']['ON_BO']:+.1f} / IB {r['by_cell']['IB_BO']:+.1f}; long {r['by_side']['long']:+.1f} / short {r['by_side']['short']:+.1f}; "
              f"own-median cut {r['own_median_gap']:+.1f}; full-sample weights (flattered) {r['full_sample_weights_gap']:+.1f}; beside NQ: outcomes move together {r['with_nq']['outcome_corr']:+.2f}, same tag {100 * r['with_nq']['same_tag']:.0f}%, "
              f"gap where NQ's trade was SKIPPED {r['with_nq']['gap_where_nq_skipped']:+.1f}", flush=True)
    # ---- A: plain rules on the NQ walk-forward trades
    o = K.oos.to_numpy(); f = pd.DataFrame(X[o], columns=COLS); yy = y[o]; tk = K.taken.to_numpy()[o]; d = pd.to_datetime(Tr.trade_date.to_numpy())[o]; base = gap(yy, tk, d)
    print(f"A picker itself: gap {base['diff_usd']:+.2f} on {len(yy)} trades (row 327: +33.50)", flush=True)
    for name, fn in RULES.items():
        a = fn(f).to_numpy(bool); r = gap(yy, a, d)
        r.update(share=float(a.mean()), agree=float((a == tk).mean()), halves=[plain(yy[d < half], a[d < half]), plain(yy[d >= half], a[d >= half])], late=plain(yy[d >= late], a[d >= late]),
                 picker_inside=[plain(yy[a], tk[a]), plain(yy[~a], tk[~a])], part_of_picker_gap=float(r['diff_usd'] / base['diff_usd']))
        res['A'][name] = r
        print(f"A {name}: takes {100 * r['share']:.0f}%, agrees with the picker {100 * r['agree']:.0f}%; rule-true {r['taken_usd']:+.2f} vs rule-false {r['skipped_usd']:+.2f}, gap {r['diff_usd']:+.2f} [{r['ci90'][0]:+.2f}, {r['ci90'][1]:+.2f}] "
              f"(p {r['p_one']:.3f}, described); halves {r['halves'][0]:+.1f} / {r['halves'][1]:+.1f}, 2023-25 {r['late']:+.1f}; picker still adds {r['picker_inside'][0]:+.1f} inside / {r['picker_inside'][1]:+.1f} outside", flush=True)
    open(rp, 'w').write(SS.jd(res))


def race():
    """Described, no verdict: the 50K evaluation race on row 327's forecast years, one MNQ each, same calendar (a day with no trade = 0), at ADR20 910.4."""
    import opening_half_hour_prop as PR
    import opening_half_hour_prop_plans as PP
    lk = look('race', 0, 'Row 329 (no verdict): the 50K evaluation race for the strong open, TAKEN breaks, the break book and the two pairs, 1 MNQ each, on the forecast years', {'stage': 'race'})
    K = pd.read_parquet(PICK); T0 = pd.read_parquet(SS.TRADES); T0 = T0[np.isfinite(T0.gross)].sort_values(['trade_date', 'ns']).reset_index(drop=True); assert (T0.ns.to_numpy() == K.ns.to_numpy()).all()
    Z = T0.assign(taken=K.taken.to_numpy(), oos=K.oos.to_numpy()); Z = Z[Z.oos].copy(); Z['usd'] = 2.0 * (Z.gross / Z.adr * ADR - Q.COST); Z['risk_usd'] = 2.0 * Z.risk / Z.adr * ADR
    Xo = pd.concat(list(PR.sequences().values())).drop_duplicates('trade_date'); Xo = Xo[Xo.fifth]
    so = pd.Series(2.0 * (Xo.gross.to_numpy(float) / Xo.adr.to_numpy(float) * ADR - Q.COST), index=pd.to_datetime(Xo.trade_date.to_numpy())); srisk = 2.0 * (PR.SPEC['k'] * ADR + Q.COST)
    d0, d1 = pd.Timestamp(Z.trade_date.min()), pd.Timestamp(Z.trade_date.max()); so = so[(so.index >= d0) & (so.index <= d1)]; cal = pd.DatetimeIndex(sorted(set(pd.to_datetime(Z.trade_date)) | set(so.index)))
    day = lambda G: G.groupby('trade_date').usd.sum().reindex(cal).fillna(0.0).to_numpy()   # noqa: E731
    RU = pd.read_parquet(os.path.join(OUT, 'rule_NQ.parquet')); Z = Z.merge(RU[['ns', 'cell', 'rule']], on=['ns', 'cell'], how='left'); Z['rule'] = Z.rule.fillna(False).astype(bool)
    ru = day(Z[Z.rule]); rrisk = float(Z[Z.rule].groupby('trade_date').risk_usd.sum().median())
    bk, tk, o = day(Z), day(Z[Z.taken]), so.reindex(cal).fillna(0.0).to_numpy(); brisk = float(Z.groupby('trade_date').risk_usd.sum().median()); trisk = float(Z[Z.taken].groupby('trade_date').risk_usd.sum().median())
    PR.LIMIT, PR.TARGET = PP.PLANS['50K']; res = dict(look=lk, link=dict(strong_open_vs_taken=float(np.corrcoef(o, tk)[0, 1]), strong_open_vs_book=float(np.corrcoef(o, bk)[0, 1])))
    print(f"sessions {len(cal)} ({cal.min().date()}..{cal.max().date()}); strong open trades {int((o != 0).sum())}; TAKEN days {int((tk != 0).sum())}; day-to-day link strong open vs TAKEN {res['link']['strong_open_vs_taken']:+.3f}, vs the book {res['link']['strong_open_vs_book']:+.3f}")
    for name, pnl, stop in (('strong open alone', o, srisk), ('TAKEN breaks alone', tk, trisk), ('break book alone', bk, brisk), ('strong open + TAKEN breaks', o + tk, srisk + trisk), ('strong open + break book', o + bk, srisk + brisk),
                            ('rule-true breaks alone', ru, rrisk), ('strong open + rule-true breaks', o + ru, srisk + rrisk)):
        for per, m in (('2017-09..2025-05', np.ones(len(cal), bool)), ('2023-25', np.asarray(cal >= pd.Timestamp('2023-01-01')))):
            x = pnl[m]; rng = np.random.default_rng(329_300); a, c = PR.bootstrap(x, stop, False, rng), PR.bootstrap(x, stop, True, rng)
            res[f'{name}|{per}'] = dict(usd_day=float(x.mean()), sd_day=float(x.std()), pass_plain=a['passed'], pass_strict=c['passed'], days_to_pass=a['median_trades_to_pass'], undecided=a['undecided'])
            print(f"{name}, {per}: $ a session {x.mean():+.2f}, spread ${x.std():.0f} | pass {100 * a['passed']:.1f}% (strict {100 * c['passed']:.1f}%) | typical sessions to pass {a['median_trades_to_pass']:.0f}", flush=True)
    open(os.path.join(OUT, 'race.json'), 'w').write(SS.jd(res))


def rule_stage():
    """Section 7: the plain rule (p_pd turned to the trade's side above zero) audited on NQ and tested on ES and RTY. One run."""
    rp = os.path.join(OUT, 'rule.json')
    if os.path.exists(rp):
        sys.exit('refused: stage rule is done (' + rp + ')')
    lk = look('rule', 2, "Row 329 section 7: the plain rule (break made in the half of yesterday's cash range on the break's side) on ES and RTY break trades, gap rule-true - rule-false above zero, Holm 0.05; audit of the NQ figure (post hoc)", {'stage': 'rule'})
    N, E, Tr, X, y = nq(); half, late = pd.Timestamp(SS.HALF), pd.Timestamp(SS.LATE); jp = COLS.index('p_pd'); res = dict(look=lk, markets={})

    def one(root, Tm, Xm, ym):
        p = Xm[:, jp]; ok = np.isfinite(p); a = p[ok] > 0; yy = ym[ok]; d = pd.to_datetime(Tm.trade_date.to_numpy())[ok]; side = Tm.side.to_numpy(float)[ok]; cell = Tm.cell.to_numpy()[ok]; r = gap(yy, a, d)
        yr = d.year.to_numpy(); R = (Tm.gross.to_numpy(float) / Tm.risk.to_numpy(float))[ok]; code = Tm.code.to_numpy(float)[ok]; band = np.digitize(p[ok], [-0.5, 0.0, 0.5])
        r.update(n_all=int(len(yy)), share=float(a.mean()), halves=[plain(yy[d < half], a[d < half]), plain(yy[d >= half], a[d >= half])], late=plain(yy[d >= late], a[d >= late]),
                 by_side={s: [SS.usd(yy[(side == v) & a]), SS.usd(yy[(side == v) & ~a]), int(((side == v) & ~a).sum())] for s, v in (('long', 1.0), ('short', -1.0))},
                 by_cell={c: [SS.usd(yy[(cell == c) & a]), SS.usd(yy[(cell == c) & ~a]), int(((cell == c) & ~a).sum())] for c in ('ON_BO', 'IB_BO')},
                 by_year={int(v): [round(SS.usd(yy[(yr == v) & a]), 1), round(SS.usd(yy[(yr == v) & ~a]), 1), int(((yr == v) & ~a).sum())] for v in np.unique(yr)},
                 bands={nm: [int((band == k).sum()), SS.usd(yy[band == k])] for k, nm in enumerate(('beyond the far side', 'far half', 'near half', 'beyond the near side'))},
                 gap_in_risk=float(np.nanmean(R[a]) - np.nanmean(R[~a])), per_risk=[float(np.nanmean(R[a])), float(np.nanmean(R[~a]))],
                 exits={nm: [float((code[a] == v).mean()), float((code[~a] == v).mean())] for nm, v in (('target', 1.0), ('stop', -1.0), ('time', 0.0))})
        yrs_ahead = sum(1 for v in r['by_year'].values() if v[0] > v[1]); r['years_rule_true_ahead'] = [yrs_ahead, len(r['by_year'])]
        print(f"{root}: rule-true {r['taken_usd']:+.2f} (n {r['n'][0]}) vs rule-false {r['skipped_usd']:+.2f} (n {r['n'][1]}); gap {r['diff_usd']:+.2f} [{r['ci90'][0]:+.2f}, {r['ci90'][1]:+.2f}] p {r['p_one']:.4f}; halves {r['halves'][0]:+.1f} / {r['halves'][1]:+.1f}, "
              f"2023-25 {r['late']:+.1f}; rule-true ahead in {yrs_ahead} of {len(r['by_year'])} years; per unit of risk {r['per_risk'][0]:+.3f} vs {r['per_risk'][1]:+.3f}", flush=True)
        print('   long true/false/n-false ' + ' / '.join(f'{v:+.1f}' if isinstance(v, float) else str(v) for v in r['by_side']['long']) + ' | short ' + ' / '.join(f'{v:+.1f}' if isinstance(v, float) else str(v) for v in r['by_side']['short'])
              + ' | ON ' + ' / '.join(f'{v:+.1f}' if isinstance(v, float) else str(v) for v in r['by_cell']['ON_BO']) + ' | IB ' + ' / '.join(f'{v:+.1f}' if isinstance(v, float) else str(v) for v in r['by_cell']['IB_BO']), flush=True)
        print('   bands (n, $ a trade): ' + '; '.join(f'{k} {v[0]}, {v[1]:+.1f}' for k, v in r['bands'].items()) + ' | exits true vs false: ' + ', '.join(f"{k} {100 * v[0]:.0f}% vs {100 * v[1]:.0f}%" for k, v in r['exits'].items()), flush=True)
        print('   by year (true, false, n-false): ' + '; '.join(f'{k} {v[0]:+.0f} / {v[1]:+.0f} / {v[2]}' for k, v in r['by_year'].items()), flush=True)
        return r, ok, a
    r, ok, a = one('NQ (audit, all trades)', Tr, X, y); res['markets']['NQ'] = r
    pd.DataFrame(dict(trade_date=Tr.trade_date.to_numpy()[ok], ns=Tr.ns.to_numpy()[ok], cell=Tr.cell.to_numpy()[ok], rule=a)).to_parquet(os.path.join(OUT, 'rule_NQ.parquet'))
    # recount on raw bars by plain pandas: yesterday's cash high / low (bars starting 09:30..15:59) and the break bar's close
    B = V.frame('NQ', 'calib'); cash = B[(B.clock >= 571) & (B.clock <= 960)].groupby('trade_date').agg(h=('high', 'max'), l=('low', 'min')); days = cash.index.sort_values(); prev = dict(zip(days[1:], days[:-1]))
    cl = B.drop_duplicates('ns').set_index('ns').close; rng = np.random.default_rng(329_700); idx = rng.choice(np.flatnonzero(ok), 300, replace=False); same = 0; checked = 0
    for j in idx:
        dj = pd.Timestamp(Tr.trade_date.iloc[j]); pj = prev.get(dj)
        if pj is None or int(Tr.ns.iloc[j]) not in cl.index:
            continue
        mid = (cash.h[pj] + cash.l[pj]) / 2; mine = (float(cl[int(Tr.ns.iloc[j])]) - mid) * float(Tr.side.iloc[j]) > 0; checked += 1; same += int(mine == bool(X[j, jp] > 0))
    del B; res['recount'] = dict(checked=checked, same=same); print(f'recount from the raw bars: {same} of {checked} trades give the same rule reading', flush=True)
    ps = {}
    for root in MARKETS:
        Tm, Xm, ym = market(root, E); r, _, _ = one(root, Tm, Xm, ym); res['markets'][root] = r; ps[root] = r['p_one']
    hp = holm(ps)
    for root in MARKETS:
        r = res['markets'][root]; r['holm'] = bool(hp[root]); r['label'] = 'REPLICATES' if hp[root] else ('LEANS THE SAME WAY' if r['diff_usd'] > 0 else 'NOT SHOWN'); print(f"D {root}: {r['label']} (p {r['p_one']:.4f})", flush=True)
    open(rp, 'w').write(SS.jd(res))


def parity():
    N, E, Tr, X, y = nq(); ok, _ = parity_ok(fold_models(X, y, Tr.trade_date), Tr, X); sys.exit(0 if ok else 1)


if __name__ == '__main__':
    {'parity': parity, 'power': power, 'run': run, 'rule': rule_stage, 'race': race}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: sys.exit(__doc__))()
