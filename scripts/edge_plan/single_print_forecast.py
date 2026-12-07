"""Register row 371 (the user's question, 2026-12-07): can a single print be seen coming from what happened before it that day and that night?
Plan: docs/SINGLE_PRINT_FORECAST_PREREG_20261207.md. NQ, 2016-09-09..2025-05-16, all hours. No trade is scored by the counted test.

Unit: every half-hour letter of every usable trade date at which row 369's strip rule could make a strip (the same 11 letters with 20 bars each).
Label: that letter made a strip (row 369's rule, `single_print.strips`, imported, both sides).
Forecast: ONE fixed gradient-boosting model on readings known at the letter's FIRST minute, trained walk-forward (each test year on the years before it).
Yardstick: the clock alone (how often that half-hour made a strip in the years before).
Yardstick of the counted test: the same kind of model on the clock and the strip's own geometry only (the last four hours' range and price's place in it): a
random walk with no memory beats the clock alone through that geometry (dry run), so the clock alone is only described.
ONE counted test, F1: among the top 5% of forecasts of each test year, strips per 100 flagged half-hours, full forecast minus that yardstick; calendar months
resampled together; family single_print_20261207 now three counted tests (x3 at 0.10). Everything else is described.
Stages: selftest | count | dryrun | run | audit"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import single_print as SP  # noqa: E402

ER, TV, FB, GS, L, M = SP.ER, SP.TV, SP.FB, SP.GS, SP.L, SP.M
OUT = os.path.join(SP.OUT, 'forecast')
BACK, AFTER, MIN_BARS, NL, BIG = SP.BACK, SP.AFTER, SP.MIN_BARS, SP.NLET, SP.BIG
SEED, FAMILY_TESTS, ALPHA, TOP, TOPS, YEARS, HALF_YEAR, NBOOT = 371, 3, 0.10, 0.05, (0.01, 0.05, 0.10), tuple(range(2019, 2026)), 2022, 2000
CONTEXT = ['r1', 'r4', 'rel1', 'edge_pos', 'sess', 'known', 'yday', 'poc3', 'box']
FEATS = ['p', 'clock'] + CONTEXT
DEFN, MEMORY = ['r4', 'edge_pos'], ['known', 'yday', 'poc3', 'box']
BASE = ['p', 'clock'] + DEFN                                                      # the yardstick of F1: the clock and the strip's own geometry (a walk with no memory has these)
BASE_WIDE = BASE + ['r1', 'sess']               # readings that enter the strip's own definition; readings from before the last hour
PARAMS = dict(n_estimators=300, learning_rate=0.03, num_leaves=8, min_child_samples=200, subsample=0.8, subsample_freq=1, colsample_bytree=0.8, random_state=SEED,
              n_jobs=2, verbose=-1, deterministic=True, force_row_wise=True)


def one_day(m, O, H, Lo, C, adr):
    """Pure. One trade date's bars in time order (m = minutes from the date's midnight, the evening negative). One dict per eligible letter p: the readings known
    at the letter's first minute (only letters before p) and, apart, what the letter then did (y, side, height, move)."""
    let = (m + 360) // SP.LET; cnt = np.bincount(let, minlength=NL); hi, lo = np.full(NL, -BIG), np.full(NL, BIG); np.maximum.at(hi, let, H); np.minimum.at(lo, let, Lo)
    start = np.searchsorted(let, np.arange(NL + 1)); has = cnt > 0; op, cl = np.full(NL, np.nan), np.full(NL, np.nan); op[has] = O[start[:-1][has]]; cl[has] = C[start[1:][has] - 1]
    up = {p: edge - far for p, k, edge, far in SP.strips(m, H, Lo, adr)}             # a pop: the strip is below price
    dn = {p: edge - far for p, k, edge, far in SP.strips(m, -Lo, -H, adr)}           # a drop: the mirror frame
    assert not set(up) & set(dn); made = sorted(list(up) + list(dn)); out = []
    for p in range(BACK, NL - AFTER):
        if cnt[p - BACK:p + AFTER + 1].min() < MIN_BARS:
            continue
        h1, l1, h4, l4 = hi[p - 2:p].max(), lo[p - 2:p].min(), hi[p - BACK:p].max(), lo[p - BACK:p].min(); hs, ls = hi[:p][has[:p]].max(), lo[:p][has[:p]].min(); last = cl[p - 1]
        out.append(dict(p=p, r1=(h1 - l1) / adr, r4=(h4 - l4) / adr, edge_pos=abs(2 * (last - l4) / (h4 - l4) - 1) if h4 > l4 else 0.0, sess=(hs - ls) / adr,
                        known=sum(1 for q in made if q + AFTER + 1 <= p), mom1=(last - op[p - 2]) / adr, last=float(last),
                        y=int(p in up or p in dn), side=int(p in up) - int(p in dn), height=(up.get(p, 0) + dn.get(p, 0)) / adr, move=(cl[p] - op[p]) / adr))
    return out


def _second(m, O, H, Lo, C, adr, p):
    """Second method for one letter: plain minute windows on a DataFrame, no letter arrays."""
    F = pd.DataFrame(dict(m=m, o=O, h=H, l=Lo, c=C)); t0 = 30 * p - 360; w = lambda a, b: F[(F.m >= a) & (F.m < b)]
    A1, A4, As, Ap = w(t0 - 60, t0), w(t0 - 240, t0), F[F.m < t0], w(t0, t0 + 30); last = float(As.c.iloc[-1]); h4, l4 = A4.h.max(), A4.l.min()
    return dict(r1=(A1.h.max() - A1.l.min()) / adr, r4=(h4 - l4) / adr, edge_pos=abs(2 * (last - l4) / (h4 - l4) - 1) if h4 > l4 else 0.0, sess=(As.h.max() - As.l.min()) / adr,
                mom1=(last - float(A1.o.iloc[0])) / adr, last=last, move=(float(Ap.c.iloc[-1]) - float(Ap.o.iloc[0])) / adr)


def letter_table(B, T, D=None, check=0):
    """Every eligible letter of every usable one-contract trade date, with the day-level readings joined (all from before the trade date's own 18:00 start)."""
    m_all = SP.rel_min(B.et.to_numpy()); td = pd.to_datetime(B.trade_date).to_numpy(); o, h, l, c = (B[x].to_numpy() for x in ('open', 'high', 'low', 'close'))
    Tt = T.copy(); Tt.index = pd.to_datetime(Tt.index); ok = set(Tt.index[Tt.usable & Tt.adr.notna()]); cut = np.flatnonzero(np.r_[True, td[1:] != td[:-1], True])
    one = B.groupby(pd.to_datetime(B.trade_date)).contract.nunique(); rows, spans = [], {}
    for a, b in zip(cut[:-1], cut[1:]):
        d = pd.Timestamp(td[a])
        if d not in ok or one[d] != 1:
            continue
        adr = float(Tt.adr[d]); spans[d] = (a, b, adr)
        for r in one_day(m_all[a:b], o[a:b], h[a:b], l[a:b], c[a:b], adr):
            r.update(trade_date=d, adr=adr); rows.append(r)
    G = pd.DataFrame(rows).sort_values(['trade_date', 'p'], kind='stable').reset_index(drop=True)
    G['rel1'] = G.r1 / G.groupby('p').r1.transform(lambda s: s.rolling(20, min_periods=10).median().shift(1))       # the last hour against the usual for this clock, prior sessions only
    G['yday'] = G.trade_date.map(Tt.rng.shift(1) / Tt.adr).astype(float)                                              # the session before, its range against ADR20
    G['poc3'], G['box'] = np.nan, np.nan
    if D is not None:                                                             # the three cash days before the trade date: spread of their points of control, and the box of their range
        Dd = D.assign(trade_date=pd.to_datetime(D.trade_date)).sort_values('trade_date').reset_index(drop=True); assert ((Dd.low <= Dd.poc) & (Dd.poc <= Dd.high)).all()
        sp = (Dd.poc.rolling(3).max() - Dd.poc.rolling(3).min()).to_numpy(); h3, l3 = Dd.high.rolling(3).max().to_numpy(), Dd.low.rolling(3).min().to_numpy()
        pos = np.searchsorted(Dd.trade_date.to_numpy(), G.trade_date.to_numpy(), side='left') - 1; okp = pos >= 2; pp = np.where(okp, pos, 0)
        G['poc3'] = np.where(okp, sp[pp], np.nan) / G.adr; G['box'] = np.where(okp, np.minimum(G['last'] - l3[pp], h3[pp] - G['last']), np.nan) / G.adr
    G['year'] = G.trade_date.dt.year; G['month'] = G.trade_date.dt.year * 100 + G.trade_date.dt.month; bad = 0
    if check:
        for i in np.random.default_rng(SEED).choice(len(G), size=min(check, len(G)), replace=False):
            r = G.iloc[int(i)]; a, b, adr = spans[r.trade_date]; s = _second(m_all[a:b], o[a:b], h[a:b], l[a:b], c[a:b], adr, int(r.p)); bad += int(any(not np.isclose(s[k], r[k]) for k in s))
    G.attrs['checked'], G.attrs['bad'] = int(check), bad
    return G


def weights(score, frac):
    """Pure. Weight 1 for the rows in the top `frac` by score, 0 below; a tie group that straddles the cut shares what is left equally (the expected value of a
    random tie-break). The weights sum to frac * n."""
    s = np.asarray(score, float); k = frac * len(s); u, inv, cnt = np.unique(-s, return_inverse=True, return_counts=True); before = np.cumsum(cnt) - cnt
    return np.clip((k - before) / cnt, 0.0, 1.0)[inv]


def walk(G, feats, years=YEARS, base=None):
    """Walk-forward: each test year is forecast by a model fitted on the calendar years before it. Returns the test rows with f (forecast), clock (the clock alone),
    with `base` also b (the yardstick model on the `base` readings only), and the top weights of each inside its own year."""
    import lightgbm as lgb
    out = []
    for yr in years:
        tr, te = G[G.year < yr], G[G.year == yr].copy()
        if not len(te):
            continue
        rate = tr.groupby('p').y.mean(); tr = tr.assign(clock=tr.p.map(rate)); te['clock'] = te.p.map(rate).fillna(tr.y.mean())
        te['f'] = lgb.LGBMClassifier(**PARAMS).fit(tr[feats], tr.y).predict_proba(te[feats])[:, 1]
        if base:
            te['b'] = lgb.LGBMClassifier(**PARAMS).fit(tr[base], tr.y).predict_proba(te[base])[:, 1]
        for t in TOPS:
            te[f'wf{t}'], te[f'wc{t}'] = weights(te.f.to_numpy(), t), weights(te.clock.to_numpy(), t)
            if base:
                te[f'wb{t}'] = weights(te.b.to_numpy(), t)
        out.append(te)
    return pd.concat(out, ignore_index=True)


def prec(y, w):
    return float((y * w).sum() / w.sum()) if w.sum() > 0 else float('nan')


def gain_boot(W, t=TOP, n_boot=NBOOT, ref='wb'):
    """Strips per flagged half-hour, forecast minus the yardstick `ref` (wb the clock and geometry model, wc the clock alone), calendar months resampled together.
    One-sided p for gain <= 0."""
    a, b, c, d = ((W.y * W[f'wf{t}']), W[f'wf{t}'], (W.y * W[f'{ref}{t}']), W[f'{ref}{t}']); S = pd.DataFrame(dict(a=a, b=b, c=c, d=d)).groupby(W.month.to_numpy()).sum().to_numpy()
    rng = np.random.default_rng(SEED); idx = rng.integers(0, len(S), size=(n_boot, len(S))); R = S[idx].sum(axis=1); g = R[:, 0] / R[:, 1] - R[:, 2] / R[:, 3]
    return dict(forecast=prec(W.y, W[f'wf{t}']), yardstick=prec(W.y, W[f'{ref}{t}']), gain=float(a.sum() / b.sum() - c.sum() / d.sum()), p=float((g <= 0).mean()), ci90=[float(np.quantile(g, 0.05)), float(np.quantile(g, 0.95))])


def auc(y, s):
    from sklearn.metrics import roc_auc_score
    return float(roc_auc_score(y, s))


def stats(G, W, extra=True):
    r = gain_boot(W); h1, h2 = W[W.year < HALF_YEAR], W[W.year >= HALF_YEAR]; halves = [prec(h.y, h[f'wf{TOP}']) - prec(h.y, h[f'wb{TOP}']) for h in (h1, h2)]
    fam = min(1.0, FAMILY_TESTS * r['p']); ok = r['gain'] > 0 and min(halves) > 0
    r.update(halves=[float(x) for x in halves], family_p=fam, verdict='SHOWN' if ok and fam <= ALPHA else 'LEAN' if ok and r['p'] <= ALPHA else 'NOT SHOWN', n_rows=len(W), n_strips=int(W.y.sum()),
             flagged=float(W[f'wf{TOP}'].sum()), base_rate=float(W.y.mean())); res = dict(F1=r); D_ = {}
    D_['auc'] = dict(forecast=auc(W.y, W.f), clock_and_geometry=auc(W.y, W.b), clock=auc(W.y, W.clock)); D_['against the clock alone, top 5%'] = gain_boot(W, ref='wc')
    D_['strips per flagged half-hour'] = {f'top {int(t * 100)}%': dict(forecast=prec(W.y, W[f'wf{t}']), clock_and_geometry=prec(W.y, W[f'wb{t}']), clock=prec(W.y, W[f'wc{t}']), share_of_all_strips_caught=float((W.y * W[f'wf{t}']).sum() / W.y.sum())) for t in TOPS}
    D_['high probability bar (top 1% at 50 in 100 or more)'] = bool(prec(W.y, W[f'wf{TOPS[0]}']) >= 0.50)
    D_['by test year, top 5%'] = {int(yr): dict(forecast=prec(g.y, g[f'wf{TOP}']), clock_and_geometry=prec(g.y, g[f'wb{TOP}']), clock=prec(g.y, g[f'wc{TOP}']), n=len(g)) for yr, g in W.groupby('year')}
    F = W[W[f'wf{TOP}'] > 0.5]; cash = (F.p >= 31) & (F.p <= 43); D_['the flagged half-hours (top 5%)'] = dict(n=len(F), cash_hours=int(cash.sum()), globex=int((~cash).sum()), at_0930=int((F.p == 31).sum()), at_1000=int((F.p == 32).sum()),
                                                                                         strips_cash=float(F.y[cash].mean()), strips_globex=float(F.y[~cash].mean()) if (~cash).any() else None,
                                                                                         median_height_hits=float(F.height[F.y == 1].median()), median_height_all_strips=float(W.height[W.y == 1].median()))
    Gx = W[(W.p < 31) | (W.p > 43)]; wg = np.concatenate([weights(g.f.to_numpy(), TOP) for _, g in Gx.groupby('year')]); wcg = np.concatenate([weights(g.clock.to_numpy(), TOP) for _, g in Gx.groupby('year')])
    yg = np.concatenate([g.y.to_numpy() for _, g in Gx.groupby('year')]); D_['Globex half-hours only, their own top 5%'] = dict(forecast=prec(yg, wg), clock=prec(yg, wcg), base_rate=float(yg.mean()), n=len(yg))
    last = W[W.year >= YEARS[1]].copy(); cutv = W.groupby('year').f.quantile(1 - TOP); last['thr'] = (last.year - 1).map(cutv); Lf = last[last.f >= last.thr]
    D_['live-style flag (cut-off = last year\'s top 5% line), 2020 on'] = dict(n=len(Lf), share_of_half_hours=float(len(Lf) / len(last)), strips=float(Lf.y.mean()))
    sg = np.sign(F.mom1); nz = F[sg != 0]; s2 = np.sign(nz.mom1); hit = nz[nz.y == 1]
    D_['direction at flagged half-hours (described)'] = dict(n=len(nz), half_hour_went_with_the_last_hour=float((np.sign(nz.move) == s2).mean()), usd_with_last_hour_30min_after_costs=float(ER.usd((s2 * nz.move).mean() - FB.COST_NOW)),
                                                            strips=len(hit), strip_side_with_the_last_hour=float((hit.side == np.sign(hit.mom1)).mean()), strips_up=float((hit.side == 1).mean()))
    if extra:
        for name, drop in (('without the readings in the strip\'s own definition (4-hour range, place in it)', DEFN), ('without the memory readings (earlier strips, yesterday, 3-day build)', MEMORY), ('clock and last hour only', [x for x in CONTEXT if x not in ('r1', 'rel1')])):
            W2 = walk(G, [f for f in FEATS if f not in drop]); D_[name] = {f'top {int(t * 100)}%': prec(W2.y, W2[f'wf{t}']) for t in TOPS} | dict(auc=auc(W2.y, W2.f))
        days = G.trade_date.drop_duplicates().to_numpy(); perm = pd.Series(np.random.default_rng(SEED).permutation(days), index=days)
        Gs = G.drop(columns='y').assign(src=G.trade_date.map(perm).to_numpy()).merge(G[['trade_date', 'p', 'y']].rename(columns={'trade_date': 'src'}), on=['src', 'p'], how='left'); Gs['y'] = Gs.y.fillna(0).astype(int); assert len(Gs) == len(G)
        Ws = walk(Gs, FEATS); D_['control: each day given another day\'s labels (the clock is kept, the context is broken)'] = dict(forecast=prec(Ws.y, Ws[f'wf{TOP}']), clock=prec(Ws.y, Ws[f'wc{TOP}']))
        import lightgbm as lgb
        tr = G.assign(clock=G.p.map(G.groupby('p').y.mean())); mdl = lgb.LGBMClassifier(**PARAMS).fit(tr[FEATS], tr.y); imp = pd.Series(mdl.booster_.feature_importance('gain'), index=FEATS); D_['what the model leans on (share of gain, fitted on all years)'] = (imp / imp.sum()).round(3).sort_values(ascending=False).to_dict()
        Q = G[G.year >= YEARS[0]].copy(); Q['when'] = np.where(Q.p == 31, '09:30', np.where((Q.p >= 32) & (Q.p <= 43), 'rest of cash hours', 'Globex'))
        for col, lab in (('r4', 'last 4 hours\' range'), ('rel1', 'last hour against usual'), ('yday', 'yesterday\'s range'), ('poc3', '3-day spread of the points of control'), ('known', 'single prints already made today')):
            rk = Q.groupby('p')[col].rank(pct=True); Q['third'] = np.where(Q.known > 0, 'one or more', 'none') if col == 'known' else np.where(rk.isna(), 'unknown', np.where(rk <= 1 / 3, 'low', np.where(rk <= 2 / 3, 'mid', 'high')))
            D_[f'how often, by {lab} (thirds for that time of day; 2019 on)'] = {w: {str(k): [int(len(g)), round(float(g.y.mean()), 3)] for k, g in q.groupby('third', observed=True)} for w, q in Q.groupby('when')}
        Q['inbox'] = np.where(Q.box.isna(), 'unknown', np.where(Q.box >= 0, 'inside the 3-day box', 'outside it')); D_['how often, inside or outside the last three days\' range'] = {w: {k: [int(len(g)), round(float(g.y.mean()), 3)] for k, g in q.groupby('inbox')} for w, q in Q.groupby('when')}
    res['described'] = D_
    return res


def show(res):
    print('F1', json.dumps({k: (round(v, 4) if isinstance(v, float) else v) for k, v in res['F1'].items()}))
    for k, v in res['described'].items():
        print(' ', k + ':', json.dumps(v, default=lambda x: round(float(x), 4))[:900])


def _load():
    Bq, Vv = TV.load_all()[:2]; Z = GS.cash(Bq, Vv); B = Bq[(Bq.et < 1020) | (Bq.et >= 1080)].reset_index(drop=True)
    assert pd.Timestamp(B.trade_date.max()) <= pd.Timestamp(TV.HI) and pd.Timestamp(B.trade_date.min()) >= pd.Timestamp(TV.LO)
    T = L.sessions(B, mask=(B.et >= FB.C0) & (B.et <= FB.C1), min_bars=300); D = TV.day_table(Z, T); assert pd.Timestamp(D.trade_date.max()) <= pd.Timestamp(TV.HI)
    return B, T, D


def count():
    """OUTCOME-BLIND: builds the table, checks the readings by the second method and the labels against row 369's own strip list. Fits nothing."""
    B, T, D = _load(); G = letter_table(B, T, D, check=600); os.makedirs(OUT, exist_ok=True); S = pd.read_parquet(os.path.join(SP.OUT, 'strips.parquet'))
    mine = set(zip(G.trade_date[G.y == 1], G.p[G.y == 1], G.side[G.y == 1])); theirs = set(zip(pd.to_datetime(S.trade_date), S.p.astype(int), S.strip_f.astype(int)))
    assert mine == theirs, (len(mine), len(theirs), len(mine ^ theirs)); assert G.attrs['bad'] == 0, G.attrs
    G.to_parquet(os.path.join(OUT, 'letters.parquet')); te = G[G.year >= YEARS[0]]; k = TOP * len(te); se = float(np.sqrt(2 * 0.16 * 0.84 / k) * 1.3)
    from scipy.stats import norm
    out = dict(rows=len(G), days=int(G.trade_date.nunique()), letters_a_day=round(len(G) / G.trade_date.nunique(), 1), labels_equal_row_369_strips=len(mine), readings_rebuilt=G.attrs['checked'], mismatches=G.attrs['bad'],
               test_rows_2019_on=len(te), flagged_top5=round(k), train_rows_first_fold=int((G.year < YEARS[0]).sum()), smallest_gain_seen_points_in_100=round(100 * (norm.ppf(1 - ALPHA / FAMILY_TESTS) + norm.ppf(0.80)) * se, 1),
               medians={c: round(float(G[c].median()), 3) for c in CONTEXT}, missing={c: int(G[c].isna().sum()) for c in CONTEXT})
    json.dump(out, open(os.path.join(OUT, 'count.json'), 'w'), indent=1); print(json.dumps(out))


def _syn_table(seeds):
    Gs = []
    for i, seed in enumerate(seeds):
        B = M._fine(seed).reset_index(drop=True); T = L.sessions(B, mask=(B.et >= FB.C0) & (B.et <= FB.C1), min_bars=300); G = letter_table(B, T, None, check=40); assert G.attrs['bad'] == 0
        G['year'] = 2016 + i; G['month'] = G.year * 100 + (G.groupby('trade_date').ngroup() // 25) + 1; G['trade_date'] = G.trade_date + pd.Timedelta(days=800 * i); Gs.append(G)
    return pd.concat(Gs, ignore_index=True)


def dryrun(n=10):
    """Made-up walks, end to end, nothing saved. A walk has no clock and no memory: what a forecast finds there is what the strip's own geometry gives (a narrow last
    four hours is easier to leave). F1's yardstick must leave NO gain on walks: both candidate yardsticks are shown on disjoint sets of walks."""
    lo = int(sys.argv[2]) if len(sys.argv) > 2 else 0; G = _syn_table(range(900 + lo, 900 + lo + n)); yrs = tuple(range(2019, 2016 + n))
    for name, base in (('clock + geometry (4-hour range, place in it)', BASE), ('the same + last hour and session range', BASE_WIDE)):
        W = walk(G, FEATS, years=yrs, base=base); r, rc = gain_boot(W), gain_boot(W, ref='wc')
        print(f"walks {900 + lo}..{900 + lo + n - 1} rows {len(G)} strips {int(G.y.sum())} | yardstick {name}: top 5% forecast {r['forecast']:.4f} yardstick {r['yardstick']:.4f} gain {r['gain']:+.4f} p {r['p']:.3f} | against the clock alone {rc['gain']:+.4f} | auc {auc(W.y, W.f):.3f} / {auc(W.y, W.b):.3f}", flush=True)


def run():
    lk, fx = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'letters.parquet'); assert os.path.exists(fx), 'run the count stage first'; assert not os.path.exists(os.path.join(OUT, 'result.json')), 'the look is spent'
    G = pd.read_parquet(fx); assert G.trade_date.max() <= pd.Timestamp(TV.HI)
    look = int(open(lk).read()) if os.path.exists(lk) else L.log_look(dict(family='single_print_20261207', dataWindow=f'{TV.LO}..{TV.HI}', kind='EXPLORE', tests=1,
                           label='row 371: can a single print be seen coming (walk-forward forecast of each half-hour from readings known at its first minute; F1 the top 5% of forecasts against a clock-and-geometry model)',
                           script='scripts/edge_plan/single_print_forecast.py', prereg='docs/SINGLE_PRINT_FORECAST_PREREG_20261207.md', claimSlug='single_print_forecast_20261207', ref='register row 371'))
    assert look is not None, 'the look was not logged: nothing is read'; open(lk, 'w').write(str(look)); print('look', look, flush=True)
    W = walk(G, FEATS, base=BASE); res = stats(G, W); res['look'] = int(look); W.to_parquet(os.path.join(OUT, 'forecasts.parquet')); json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=lambda x: float(x)); show(res)


def audit():
    """After the look: the table rebuilt from the bars equals the saved one; the forecasts refitted equal the saved ones; F1's two rates recomputed by a second method."""
    B, T, D = _load(); G2 = letter_table(B, T, D, check=300); G = pd.read_parquet(os.path.join(OUT, 'letters.parquet')); W = pd.read_parquet(os.path.join(OUT, 'forecasts.parquet'))
    same = len(G) == len(G2) and all(np.allclose(G[c].to_numpy(float), G2[c].to_numpy(float), equal_nan=True) for c in CONTEXT + ['y', 'p', 'move', 'mom1']); W2 = walk(G, FEATS, base=BASE); refit = bool(np.allclose(W.f, W2.f) and np.allclose(W.b, W2.b))
    k_f = h_f = k_c = h_c = h_b = 0.0
    for yr, g in W.groupby('year'):                                                # second method: explicit sort and head; the clock by whole half-hours in order of their rate
        k = TOP * len(g); top = g.sort_values('f', ascending=False, kind='stable').head(int(round(k))); k_f += len(top); h_f += top.y.sum(); left = k; h_b += g.sort_values('b', ascending=False, kind='stable').head(int(round(k))).y.sum()
        for rate, q in sorted(((r, q) for r, q in g.groupby('clock')), key=lambda x: -x[0]):
            take = min(left, len(q)); k_c += take; h_c += take * q.y.mean(); left -= take
            if left <= 0:
                break
    R = json.load(open(os.path.join(OUT, 'result.json')))['F1']
    print('table rebuilt equal:', same, '| readings rebuilt', G2.attrs['checked'], 'mismatches', G2.attrs['bad'], '| forecasts refitted equal:', refit, '| top 5% by the second method: forecast', round(h_f / k_f, 4), 'clock + geometry', round(h_b / k_f, 4), 'clock', round(h_c / k_c, 4), '| saved', round(R['forecast'], 4), round(R['yardstick'], 4))


def selftest():
    w = weights([3, 3, 2, 2, 2, 1], 0.5); assert np.allclose(w, [1, 1, 1 / 3, 1 / 3, 1 / 3, 0]) and np.isclose(w.sum(), 3)                    # 1 a tie group shares the cut
    assert np.allclose(weights([5, 4, 3, 2], 0.5), [1, 1, 0, 0]) and np.isclose(prec(np.array([1, 0, 1, 1]), np.array([1, 1, 0, 0])), 0.5)     # 2 no ties; the rate
    m = np.arange(-360, 1020); let = (m + 360) // 30; n = len(m); H = np.full(n, 102); Lo = np.full(n, 98); O = np.full(n, 100); C = np.full(n, 100)
    up = let >= 20; H[up] += 40; Lo[up] += 40; O[up] += 40; C[up] += 40; H[let == 20] = 142; Lo[let == 20] = 98; O[let == 20] = 100                # letter 20 runs from 100 to 140 and stays: a strip 102..138
    R = {r['p']: r for r in one_day(m, O, H, Lo, C, 400.0)}; assert R[20]['y'] == 1 and R[20]['side'] == 1 and np.isclose(R[20]['height'], 36 / 400) and sum(r['y'] for r in R.values()) == 1   # 3 the label and its height
    assert min(R) == 8 and max(R) == 43 and np.isclose(R[20]['r1'], 4 / 400) and np.isclose(R[20]['r4'], 4 / 400) and np.isclose(R[20]['move'], 40 / 400)   # 4 eligible letters; readings before the fast letter see nothing of it
    assert R[22]['known'] == 0 and R[23]['known'] == 1 and np.isclose(R[21]['r1'], 44 / 400) and np.isclose(R[21]['mom1'], 40 / 400)              # 5 the strip is known from the letter after the second letter after; the last hour's move
    assert np.isclose(R[21]['edge_pos'], 1 - 2 * 2 / 44) and np.isclose(R[21]['sess'], 44 / 400) and R[21]['y'] == 0                             # 6 place in the 4-hour range; the session's range so far
    for p in (20, 21, 30):                                                         # 7 the second method on the same day
        s = _second(m, O, H, Lo, C, 400.0, p); assert all(np.isclose(s[k], R[p][k]) for k in s), (p, s)
    Rm = {r['p']: r for r in one_day(m, -O, -Lo, -H, -C, 400.0)}; assert Rm[20]['y'] == 1 and Rm[20]['side'] == -1 and np.isclose(Rm[21]['mom1'], -40 / 400)   # 8 the mirror: a drop
    cut = m[let != 15]; k = let != 15; Rc = {r['p'] for r in one_day(cut, O[k], H[k], Lo[k], C[k], 400.0)}; assert not (Rc & set(range(13, 24))) and 12 in Rc and 24 in Rc   # 9 a missing letter removes the 11 letters that need it
    print('selftest: 9 cases pass')


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else 'selftest'
    {'selftest': selftest, 'count': count, 'dryrun': dryrun, 'run': run, 'audit': audit}[st]()
