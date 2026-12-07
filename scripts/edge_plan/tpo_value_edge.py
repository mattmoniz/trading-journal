"""Register row 364: a multi-day TPO value edge that keeps refusing price (the user's idea, 2026-12-07: 'keep an eye on the 5 single day and 10 single day TPO rotations to
see if the market keeps having a hard time moving value past a certain level, it might be a good spot to go long or short from a larger market perspective'; and 'Use
documentation as to how to use TPO appropriately'). Plan: docs/TPO_VALUE_EDGE_PREREG_20261207.md. NQ cash sessions, 2016-09-09..2025-05-16 only.

The TPO profile is built by Sierra Chart's documented rule ('TPO Profile Chart' page): a letter each half hour at every price row traded; the point of control is the row
with the most letters (a tie: nearest the middle of the profile, then the lower); the value area is 70% of the letters, grown from the point of control one row above
against one row below, the larger joins and the other is kept for the next comparison, two equal rows both join, stop when the total reaches or exceeds 70%.

The edge: over the 5 (or 10) sessions before today, the CEILING of value is the highest value-area high and the FLOOR the lowest value-area low. An edge is CONTESTED when
a later session of that window traded past it (its own value, by construction, stayed inside): price went there, value did not follow. FRESH = set at least two sessions
ago and not traded past since. YESTERDAY = set by yesterday's value.

Two counted tests on the 5-session view (Holm 0.10): (1) the premise: when price trades past an old edge today, does today's value fail to follow more often at a
CONTESTED edge than at a FRESH one (compared inside the same time-of-day and distance-from-the-open group); (2) the trade: fade a failed test of a CONTESTED edge
(row 363's shape: a trade past the edge from inside, a one-minute close back inside within 30 minutes, in at the next open, wrong one tick past the poke, target twice
the risk, else the 15:59 open). The 10-session view, the sides, the volume value area and the rest are described only.

Stages: selftest | power | run | audit | dryrun"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import failed_breaks as FB  # noqa: E402  (row 363: pokes(), frames(), the constants; through it row 362's cash(), _exit(), compute_profile, mde and the house statistics)

GS, L, V = FB.GS, FB.L, FB.V
OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'tpo_value_edge')
LO, HI, HALF, ALPHA = FB.LO, FB.HI, FB.HALF, 0.10
NPER, BUCKET_SHARE, VA_NUM, VA_DEN = 13, 0.004, 70, 100                         # 13 half hours 09:30-15:59; a price row = 0.4% of ADR20; the value area = 70% of the letters
VIEWS, MAIN = (5, 10), 5
T0, T1 = 570, 900                                                               # a test of the edge may start 09:30-15:00
ARM_MIN, DESC_MIN, BOOT = 20, 30, 4000
ARMS = ('contested', 'fresh', 'yesterday')


# ---------------------------------------------------------------- the TPO profile (Sierra Chart's documented rule)
def bucket_for(adr_ticks):
    """Ticks in one price row: 0.4% of ADR20, at least one tick (so the profile has about the same number of rows in 2016 as in 2025)."""
    return max(1, int(np.floor(BUCKET_SHARE * float(adr_ticks) + 0.5)))


def profile_counts(period_hl, bucket):
    """Pure. period_hl: one (high, low) in ticks for each half hour, None for an empty one. Row r = floor(ticks / bucket). Each half hour prints one letter in every row its
    range touches. Returns (lowest row, letters in each row from the lowest to the highest row touched)."""
    spans = [(int(lo) // bucket, int(hi) // bucket) for (hi, lo) in (p for p in period_hl if p is not None)]
    if not spans:
        return None, np.zeros(0, int)
    r0, r1 = min(s[0] for s in spans), max(s[1] for s in spans); cnt = np.zeros(r1 - r0 + 1, int)
    for a, z in spans:
        cnt[a - r0:z - r0 + 1] += 1
    return r0, cnt


def poc_index(cnt):
    """Pure. The row with the most letters; a tie goes to the row nearest the middle of the profile, then to the lower one."""
    cand = np.flatnonzero(cnt == cnt.max()); dist = np.abs(cand - (len(cnt) - 1) / 2.0)
    return int(cand[dist == dist.min()].min())


def value_area_sierra(cnt, poc):
    """Pure. Rows (lowest, highest) of the value area by Sierra's rule."""
    n, total = len(cnt), int(cnt.sum()); lo = hi = int(poc); acc = int(cnt[poc])
    while acc * VA_DEN < VA_NUM * total and (lo > 0 or hi < n - 1):
        up, dn = (int(cnt[hi + 1]) if hi < n - 1 else None), (int(cnt[lo - 1]) if lo > 0 else None)
        if dn is None or (up is not None and up > dn):
            hi += 1; acc += up
        elif up is None or dn > up:
            lo -= 1; acc += dn
        else:
            hi += 1; lo -= 1; acc += up + dn
    return lo, hi


def tpo_day(et, high, low, adr):
    """Pure. One cash session's one-minute bars (New York minute of the day, highs and lows in ticks) -> (point of control, value-area high = the highest price inside value,
    value-area low = the lowest price inside value, row size), all in ticks."""
    per = (np.asarray(et) - FB.C0) // 30; ph = [None] * NPER
    for p in np.unique(per):
        if 0 <= p < NPER:
            m = per == p; ph[int(p)] = (int(np.asarray(high)[m].max()), int(np.asarray(low)[m].min()))
    b = bucket_for(adr); r0, cnt = profile_counts(ph, b); poc = poc_index(cnt); lo, hi = value_area_sierra(cnt, poc)
    return (r0 + poc) * b, (r0 + hi + 1) * b - 1, (r0 + lo) * b, b


def day_table(Z, T):
    """One row a usable session that has an ADR20: its TPO value area (ticks), its volume value area (ticks, for the described comparison), high, low, open, where its
    bars sit in Z. A session's own value area is used as a SIGN only by later sessions; for its own events it is the premise test's outcome."""
    H, Lw, O, et = Z.high.to_numpy(), Z.low.to_numpy(), Z.open.to_numpy(), Z.et.to_numpy(); hp, lp, vol = H * 0.25, Lw * 0.25, Z.vol.to_numpy(); rows = []
    for td, g in Z.groupby('trade_date', sort=True):
        if not bool(T.usable.get(td, False)) or not np.isfinite(T.adr.get(td, np.nan)):
            continue
        i0, i1 = int(g.index[0]), int(g.index[-1]) + 1; adr = float(T.adr[td]); poc, vah, val, b = tpo_day(et[i0:i1], H[i0:i1], Lw[i0:i1], adr); v = GS.compute_profile(hp[i0:i1], lp[i0:i1], vol[i0:i1])
        rows.append(dict(trade_date=pd.Timestamp(td), i0=i0, i1=i1, adr=adr, bucket=b, poc=poc, vah=vah, val=val, vvah=np.nan if v is None else float(round(v[1] / 0.25)), vval=np.nan if v is None else float(round(v[2] / 0.25)),
                         high=int(H[i0:i1].max()), low=int(Lw[i0:i1].min()), open=int(O[i0])))
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- the multi-day edge
def edges_for(vah, val, high, low, n):
    """Pure. For each session, from the n sessions BEFORE it only (None when there are fewer, or a value area is missing): ceil = the highest value-area high, flr = the
    lowest value-area low; up_k = how many LATER sessions of the window traded above the ceiling (their value stayed at or under it by construction); dn_k likewise under
    the floor; up_age / dn_age = how many sessions ago the edge was set (1 = yesterday; with a tie the latest setter)."""
    vah, val, high, low = (np.asarray(x, float) for x in (vah, val, high, low)); out = []
    for t in range(len(vah)):
        w = slice(t - n, t)
        if t < n or np.isnan(vah[w]).any() or np.isnan(val[w]).any():
            out.append(None); continue
        a, z = int(np.flatnonzero(vah[w] == vah[w].max())[-1]), int(np.flatnonzero(val[w] == val[w].min())[-1]); c, f = float(vah[w][a]), float(val[w][z])
        out.append(dict(ceil=c, flr=f, up_k=int((high[w][a + 1:] > c).sum()), dn_k=int((low[w][z + 1:] < f).sum()), up_age=n - a, dn_age=n - z))
    return out


def arm_of(k, age):
    return 'contested' if k >= 1 else ('fresh' if age >= 2 else 'yesterday')


def first_cross(et, O, Lo, C, level, far, t0, t1):
    """Pure, long frame, one session's cash bars: the first bar k (t0 <= et[k] <= t1) that trades under the floor `level` when the bar before closed inside [level, far]
    (for the session's first bar its own open stands in). The same start as row 363's poke, with no reclaim asked. None if there is none."""
    for k in range(len(et)):
        if et[k] > t1:
            break
        ref = C[k - 1] if k > 0 else O[0]
        if et[k] >= t0 and Lo[k] < level and level <= ref <= far:
            return k
    return None


def find(Z, D, n, vah='vah', val='val'):
    """OUTCOME-BLIND. For each session and each side of the n-session value range: (a) REACHED: the first trade past the edge from inside (the premise test's events);
    (b) TRADE: the first failed test (a reclaimed poke, row 363's shape) whose entry comes by 15:30 and whose risk is at least 3% of ADR20. Prices are in the event's own
    frame (x f for real prices): f = +1 the floor (a long), f = -1 the ceiling (a short)."""
    fr = FB.frames(Z); et_all, ns_all = Z.et.to_numpy(), Z.ns.to_numpy(); E = edges_for(D[vah], D[val], D.high, D.low, n); tr, rc = [], []
    for r, e in zip(D.itertuples(), E):
        if e is None or not e['ceil'] > e['flr']:
            continue
        et = et_all[r.i0:r.i1]
        for f, level, far, k_, age in ((1, int(e['flr']), int(e['ceil']), e['dn_k'], e['dn_age']), (-1, -int(e['ceil']), -int(e['flr']), e['up_k'], e['up_age'])):
            O, H, Lo, C = (x[r.i0:r.i1] for x in fr[f]); base = dict(view=n, f=f, trade_date=r.trade_date, k=int(k_), age=int(age), arm=arm_of(k_, age), adr=r.adr, level=int(level))
            kx = first_cross(et, O, Lo, C, level, far, T0, T1)
            if kx is not None:
                rc.append(dict(base, ik=r.i0 + kx, et_k=int(et[kx]), open_gap=float((int(O[0]) - level) / r.adr)))
            for k, j in FB.pokes(et, O, Lo, C, level, far, T0, T1, False):
                if j + 1 >= len(et) or et[j + 1] > FB.LAST_ENTRY:
                    break
                entry, stop = int(O[j + 1]), int(Lo[k:j + 1].min()) - 1
                if entry - stop >= FB.MIN_RISK * r.adr:
                    tr.append(dict(base, ik=r.i0 + k, ij=r.i0 + j, ie=r.i0 + j + 1, ns_k=int(ns_all[r.i0 + k]), ns_j=int(ns_all[r.i0 + j]), ns_e=int(ns_all[r.i0 + j + 1]), et_k=int(et[k]), et_e=int(et[j + 1]),
                                   entry=entry, stop=stop, risk=entry - stop, risk_adr=(entry - stop) / r.adr, mins=int(et[j] - et[k]))); break
    return pd.DataFrame(tr), pd.DataFrame(rc)


def strata(Rc):
    """Pure, outcome-blind. The premise test compares like with like: the time of day the edge was first traded past (first hour / to 13:00 / later) x how far inside the
    edge the session opened (at or under the median of that view's old-edge events, or farther). Old edges only (contested or fresh)."""
    X = Rc[Rc.arm.isin(('contested', 'fresh'))].copy()
    if not len(X):
        return X.assign(stratum=[])
    tb = np.where(X.et_k < FB.FH_END, 0, np.where(X.et_k < 780, 1, 2)); med = X.groupby('view').open_gap.transform('median'); X['stratum'] = tb * 2 + (X.open_gap > med).astype(int)
    return X


def build(B, Vv):
    """OUTCOME-BLIND: the day table, the trades and the reached events of both views (entries, stops and signs only)."""
    Z = GS.cash(B, Vv); T = L.sessions(B, mask=(B.et >= FB.C0) & (B.et <= FB.C1), min_bars=300); D = day_table(Z, T); tr, rc = [], []
    for n in VIEWS:
        a, b = find(Z, D, n); tr.append(a); rc.append(b)
    a, _ = find(Z, D, MAIN, 'vvah', 'vval'); Tr = pd.concat(tr, ignore_index=True); Rc = strata(pd.concat(rc, ignore_index=True))
    return Tr, Rc, a.assign(view=-MAIN) if len(a) else a, D, Z


# ---------------------------------------------------------------- outcomes (only after the look is logged)
def score(Z, D, Tr, Rc, Vt):
    """The outcomes. Trades: row 363's walk (stop, target at twice the risk, else the 15:59 open; and stop only). Reached events: y = 1 when today's own TPO value area did
    NOT move past the edge (the ceiling: today's value-area high at or under it; the floor: today's value-area low at or above it)."""
    fr, et, td = FB.frames(Z), Z.et.to_numpy(), Z.trade_date.to_numpy(); out = []
    for X in (Tr, Vt):
        rows = []
        for r in X.itertuples():
            O, H, Lo, C = fr[r.f]; px, why, _ = GS._exit(O, H, Lo, C, et, td, r.ie, r.stop, r.entry + int(FB.RR * r.risk)); pso, _, _ = GS._exit(O, H, Lo, C, et, td, r.ie, r.stop, None)
            rows.append(dict(pnl=px - r.entry, pnl_why=why, pnl_stop_only=pso - r.entry))
        if not len(X):
            out.append(X); continue
        X = pd.concat([X.reset_index(drop=True), pd.DataFrame(rows)], axis=1); X['gross'], X['gross_stop_only'], X['R'] = X.pnl / X.adr, X.pnl_stop_only / X.adr, X.pnl / X.risk; out.append(X)
    own = D.set_index('trade_date'); fv = np.where(Rc.f == 1, own.val.reindex(Rc.trade_date).to_numpy(), -own.vah.reindex(Rc.trade_date).to_numpy())
    return out[0], Rc.assign(y=(fv >= Rc.level.to_numpy()).astype(float)), out[1]


def strat_diff(y, g, s):
    """Pure. y = 0 / 1 outcome, g = 1 contested / 0 fresh, s = the group label. The difference of rates inside each group, averaged with Cochran-Mantel-Haenszel weights
    (n1 x n0 / (n1 + n0)); a group missing one arm is left out. Returns (difference, contested used, fresh used)."""
    y, g, s = np.asarray(y, float), np.asarray(g, int), np.asarray(s); num = den = 0.0; n1 = n0 = 0
    for v in np.unique(s):
        a, b = y[(s == v) & (g == 1)], y[(s == v) & (g == 0)]
        if len(a) and len(b):
            w = len(a) * len(b) / (len(a) + len(b)); num += w * (a.mean() - b.mean()); den += w; n1 += len(a); n0 += len(b)
    return (num / den if den else float('nan')), n1, n0


def strat_boot(y, g, s, days, n=BOOT, seed=V.SEED):
    """The stratified difference with calendar months resampled together (the house block): (difference, one-sided p that it is <= 0, its 90% band)."""
    y, g, s = np.asarray(y, float), np.asarray(g, int), np.asarray(s); mo = pd.to_datetime(pd.Series(np.asarray(days))).dt.to_period('M').astype(str).to_numpy(); u, inv = np.unique(mo, return_inverse=True)
    idx = [np.flatnonzero(inv == i) for i in range(len(u))]; rng = np.random.default_rng(seed); d0 = strat_diff(y, g, s)[0]; out = []
    for _ in range(n):
        ii = np.concatenate([idx[i] for i in rng.integers(len(u), size=len(u))]); out.append(strat_diff(y[ii], g[ii], s[ii])[0])
    out = np.array(out); out = out[np.isfinite(out)]
    return float(d0), max(float((out <= 0).mean()), 1.0 / n), [float(np.percentile(out, 5)), float(np.percentile(out, 95))]


def premise(X):
    """One view's premise test from its scored reached events (old edges only)."""
    g = (X.arm == 'contested').to_numpy().astype(int); y, s, d = X.y.to_numpy(), X.stratum.to_numpy(), X.trade_date.to_numpy()
    if g.sum() < 5 or (1 - g).sum() < 5:
        return dict(n=[int(g.sum()), int((1 - g).sum())], too_few_to_read=True)
    diff, p, ci = strat_boot(y, g, s, d); h = (pd.to_datetime(pd.Series(d)) < pd.Timestamp(HALF)).to_numpy(); se = (ci[1] - ci[0]) / 3.29
    cells = {str(int(v)): [int(((s == v) & (g == 1)).sum()), float(y[(s == v) & (g == 1)].mean()) if ((s == v) & (g == 1)).any() else None, int(((s == v) & (g == 0)).sum()), float(y[(s == v) & (g == 0)].mean()) if ((s == v) & (g == 0)).any() else None]
             for v in np.unique(s)}
    return dict(n=[int(g.sum()), int((1 - g).sum())], rate_contested=float(y[g == 1].mean()), rate_fresh=float(y[g == 0].mean()), raw_diff=float(y[g == 1].mean() - y[g == 0].mean()), diff=diff, p_one=p, ci90=ci,
                found_80pct=float(2.1232 * se), halves=[float(strat_diff(y[h], g[h], s[h])[0]), float(strat_diff(y[~h], g[~h], s[~h])[0])], cells=cells,
                sides={nm: [int((X.f == f).sum()), float(strat_diff(y[(X.f == f).to_numpy()], g[(X.f == f).to_numpy()], s[(X.f == f).to_numpy()])[0])] for nm, f in (('floor', 1), ('ceiling', -1))})


def stats(Tr, Rc, Vt):
    def S(X, extra=None):
        x = X.gross.to_numpy(); r = L.summary(x, np.full(len(X), FB.COST_NOW), X.trade_date.to_numpy(), HALF, (), X.adr.to_numpy(), extra); w = X.pnl_why; net = x - FB.COST_NOW
        r.update(R_mean=float(X.R.mean()), target=float((w == 'target').mean()), stop=float((w == 'stop').mean()), timed=float((w == 'time').mean()), usd_today=float(net.mean() * FB.ADR_NOW * 2.0),
                 win_usd_today=float(net[net > 0].mean() * FB.ADR_NOW * 2.0) if (net > 0).any() else None, loss_usd_today=float(net[net <= 0].mean() * FB.ADR_NOW * 2.0) if (net <= 0).any() else None, winners=float((net > 0).mean()),
                 stop_only_net=float(X.gross_stop_only.mean() - FB.COST_NOW), ladder_net_today={f'{p:g} pt': float((x - p / FB.ADR_NOW).mean()) for p in FB.LADDER_PTS}, risk_adr_median=float(X.risk_adr.median()),
                 without_best_10_usd=float(np.sort(net)[:-10].mean() * FB.ADR_NOW * 2.0) if len(net) > 10 else None,
                 eras={n: [int(k.sum()), float(x[k].mean() - FB.COST_NOW) if k.any() else None] for n, a, b in FB.ERAS for k in [((X.trade_date >= pd.Timestamp(a)) & (X.trade_date <= pd.Timestamp(b))).to_numpy()]})
        return r

    def Sn(X):
        return S(X) if len(X) >= DESC_MIN else dict(n=int(len(X)), too_few_to_read=True)

    def Dd(Xa, Xb):
        if len(Xa) < DESC_MIN or len(Xb) < DESC_MIN:
            return dict(diff=None, p=1.0, ci90=None, n=[int(len(Xa)), int(len(Xb))])
        p, ci, d = L.diff_boot(Xa.gross.to_numpy(), Xa.trade_date.to_numpy(), Xb.gross.to_numpy(), Xb.trade_date.to_numpy()); return dict(diff=float(d), p=float(p), ci90=ci, n=[int(len(Xa)), int(len(Xb))])

    res = dict(premise={str(v): premise(Rc[Rc.view == v]) for v in VIEWS}, trade={}, beside={})
    for v in VIEWS:
        X = Tr[Tr.view == v]; A, F = X[X.arm == 'contested'], X[X.arm == 'fresh']; ex = Dd(A, F)
        res['trade'][str(v)] = dict(contested=S(A, dict(excess=ex['diff'] if ex['diff'] is not None else -1.0, excess_p=ex['p'], excess_ci90=ex['ci90'])) if len(A) >= ARM_MIN else dict(n=int(len(A)), too_few_to_read=True),
                                    fresh=Sn(F), yesterday=Sn(X[X.arm == 'yesterday']), every_old_edge=Sn(X[X.arm != 'yesterday']), floor_minus_ceiling=Dd(A[A.f == 1], A[A.f == -1]),
                                    contested_floor=Sn(A[A.f == 1]), contested_ceiling=Sn(A[A.f == -1]), tested_twice_or_more=Sn(A[A.k >= 2]))
    res['beside']['volume_value_area_contested'] = Sn(Vt[Vt.arm == 'contested']) if len(Vt) else dict(n=0)
    P, Tt = res['premise'][str(MAIN)], res['trade'][str(MAIN)]['contested']; ps = [P.get('p_one', 1.0), Tt.get('p_one', 1.0)]; order = np.argsort(ps); run_ = 0.0; holm = [None, None]
    for rank, i in enumerate(order):
        run_ = max(run_, min(1.0, (len(ps) - rank) * ps[i])); holm[i] = run_
    P['holm_p'], Tt['holm_p'] = holm
    if 'diff' in P:
        both = all(h is not None and np.isfinite(h) and h > 0 for h in P['halves'])
        P['verdict'] = 'PASSES THE RAW SCREEN' if (P['diff'] > 0 and P['holm_p'] <= ALPHA and both) else ('LEAN' if (P['diff'] > 0 and P['p_one'] <= ALPHA and both) else 'NOT SHOWN')
    else:
        P['verdict'] = 'NOT SHOWN'
    Tt['verdict'] = L.verdict(Tt, ALPHA) if 'mean' in Tt else 'NOT SHOWN'
    return res


def show(res):
    line = lambda v: (f"n {v['n']} (too few to read)" if 'mean' not in v else f"n {v['n']} after cost {v['mean']:+.4f} (p {v['p_one']:.3f}) | R {v['R_mean']:+.3f} | target {v['target']:.3f} | today {v['usd_today']:+.2f} dollars "
                      f"(win {v['win_usd_today']}, loss {v['loss_usd_today']}) | without best 10 {v['without_best_10_usd']} | stop only {v['stop_only_net']:+.4f} | halves {v['halves']} | eras {v['eras']}")
    for v in VIEWS:
        P = res['premise'][str(v)]; tag = 'COUNTED' if v == MAIN else 'described'
        if 'diff' in P:
            print(f"PREMISE {v}-session view ({tag}): value did not follow at a contested edge {P['rate_contested']:.3f} (n {P['n'][0]}) against a fresh edge {P['rate_fresh']:.3f} (n {P['n'][1]}); raw gap {P['raw_diff']:+.3f}; "
                  f"like-for-like gap {P['diff']:+.4f} (90% {P['ci90'][0]:+.3f} to {P['ci90'][1]:+.3f}), p {P['p_one']:.4f}" + (f", Holm {P['holm_p']:.4f}" if v == MAIN else '') + f" | finds from {P['found_80pct']:.3f} | halves {P['halves']} | sides {P['sides']}")
            print('     cells (group: contested n, rate, fresh n, rate):', P['cells'])
        else:
            print(f'PREMISE {v}-session view ({tag}): too few to read', P['n'])
        if v == MAIN:
            print('     VERDICT premise:', P['verdict'])
        Tt = res['trade'][str(v)]; c = Tt['contested']
        print(f"TRADE {v}-session view ({tag}), contested edge: {line(c)}" + (f" | Holm {c['holm_p']:.4f} | against FRESH {c['excess']:+.4f} (p {c['excess_p']:.4f}) | finds from {c['found_80pct']:.4f}" if 'mean' in c and v == MAIN else ''))
        if v == MAIN:
            print('     VERDICT trade:', c.get('verdict'))
        for k in ('fresh', 'yesterday', 'every_old_edge', 'contested_floor', 'contested_ceiling', 'tested_twice_or_more'):
            print(f'     beside {k}: {line(Tt[k])}')
        print('     beside floor_minus_ceiling:', Tt['floor_minus_ceiling'])
    print('beside the volume value area, contested edge, 5-session view:', line(res['beside']['volume_value_area_contested']))


def load_all():
    return L.load('NQ', LO, HI), GS.volumes('NQ', LO, HI)


def counts(Tr, Rc, Vt):
    out = dict(trades={}, reached={})
    for v in VIEWS:
        X = Tr[Tr.view == v]; out['trades'][str(v)] = {a: dict(n=int((X.arm == a).sum()), floor=int(((X.arm == a) & (X.f == 1)).sum()), ceiling=int(((X.arm == a) & (X.f == -1)).sum()),
                                                                 by_year={str(int(y)): int(c) for y, c in X[X.arm == a].trade_date.dt.year.value_counts().sort_index().items()},
                                                                 risk_adr_median=float(X.risk_adr[X.arm == a].median()) if (X.arm == a).any() else None, finds=GS.mde(X.risk_adr[X.arm == a].to_numpy(float)) if (X.arm == a).sum() >= 10 else None) for a in ARMS}
        out['trades'][str(v)]['tested_twice_or_more'] = int(((X.arm == 'contested') & (X.k >= 2)).sum()); out['trades'][str(v)]['sessions_with_both_sides'] = int(X.groupby('trade_date').f.nunique().eq(2).sum())
        Y = Rc[Rc.view == v]; n1, n0 = int((Y.arm == 'contested').sum()), int((Y.arm == 'fresh').sum())
        out['reached'][str(v)] = dict(contested=n1, fresh=n0, cells={str(int(s)): [int(((Y.stratum == s) & (Y.arm == 'contested')).sum()), int(((Y.stratum == s) & (Y.arm == 'fresh')).sum())] for s in sorted(Y.stratum.unique())},
                                      finds_gap_at_even_odds=float(2.1232 * np.sqrt(0.25 / max(n1, 1) + 0.25 / max(n0, 1))))
    out['volume_value_area_contested_trades'] = int((Vt.arm == 'contested').sum()) if len(Vt) else 0
    return out


def power():
    """OUTCOME-BLIND: entries, stops and signs only. No result is computed."""
    os.makedirs(OUT, exist_ok=True); Tr, Rc, Vt, D, _ = build(*load_all()); assert D.trade_date.max() <= pd.Timestamp(HI)
    res = dict(window=[LO, HI], sessions=int(len(D)), counts=counts(Tr, Rc, Vt), adr_now=FB.ADR_NOW, cost_now=FB.COST_NOW); L.jd(res, os.path.join(OUT, 'power.json')); print(json.dumps(res, indent=1))


def run():
    assert os.path.exists(os.path.join(OUT, 'power.json')), 'run the power stage first'; rp = os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'refused: this look is spent (result.json exists)'
    lk = os.path.join(OUT, 'look.txt'); assert not os.path.exists(lk), 'refused: a look was already logged for this family (look.txt); outcomes are not read twice'
    Tr, Rc, Vt, D, Z = build(*load_all()); assert D.trade_date.max() <= pd.Timestamp(HI)                             # outcome-blind: entries, stops and signs only
    A, Y = Tr[Tr.view == MAIN], Rc[Rc.view == MAIN]
    assert min((A.arm == 'contested').sum(), (A.arm == 'fresh').sum(), (Y.arm == 'contested').sum(), (Y.arm == 'fresh').sum()) >= ARM_MIN, f'refused BEFORE the look: a counted arm has under {ARM_MIN} events'
    look = L.log_look(dict(family='tpo_value_edge_20261207', dataWindow=f'{LO}..{HI}', kind='EXPLORE', tests=2, label="row 364: the user's 5 / 10 day TPO idea (a value edge that keeps refusing price): the premise and the trade",
                           script='scripts/edge_plan/tpo_value_edge.py', prereg='docs/TPO_VALUE_EDGE_PREREG_20261207.md', claimSlug='tpo_value_edge_20261207', ref='register row 364', notes='NQ cash sessions; Sierra-rule TPO value areas; 2 counted tests, Holm 0.10'))
    open(lk, 'w').write(str(look)); print('look', look); Tr, Rc, Vt = score(Z, D, Tr, Rc, Vt)
    Tr.to_parquet(os.path.join(OUT, 'trades.parquet')); Rc.to_parquet(os.path.join(OUT, 'reached.parquet')); Vt.to_parquet(os.path.join(OUT, 'trades_volume_va.parquet')); D.to_parquet(os.path.join(OUT, 'days.parquet'))
    res = stats(Tr, Rc, Vt); res.update(look=look, counts=counts(Tr, Rc, Vt)); L.jd(res, rp); show(res)


# ---------------------------------------------------------------- a second method on the raw files (checks before and after the look)
def _raw():
    raw = pd.read_parquet(os.path.join(V.STITCHED, 'stitched_1m_NQ.parquet'), columns=['open', 'high', 'low', 'close', 'trade_date'], filters=[('trade_date', '>=', pd.Timestamp(LO)), ('trade_date', '<=', pd.Timestamp(HI))]).sort_index()
    td = pd.to_datetime(raw.trade_date); assert td.min() >= pd.Timestamp(LO) and td.max() <= pd.Timestamp(HI); raw['t'] = raw.index.tz_convert('America/New_York').strftime('%H:%M')
    return dict(tuple(raw[(raw.t >= '09:30') & (raw.t <= '15:59')].groupby('trade_date')))


def _tpo_second(t, hi, lo, adr):
    """Second method, float prices and clock strings: the letters as a set of (half hour, row) pairs, the value area grown over a dictionary. Returns (poc, vah, val) ticks."""
    b = max(1, int(BUCKET_SHARE * adr + 0.5)); seen = set()
    for s, h, l in zip(t, hi, lo):
        for r in range(int(round(l / 0.25)) // b, int(round(h / 0.25)) // b + 1):
            seen.add(((int(s[:2]) * 60 + int(s[3:]) - 570) // 30, r))
    cnt = {}
    for _, r in seen:
        cnt[r] = cnt.get(r, 0) + 1
    rows = sorted(cnt); lo_r, hi_r = rows[0], rows[-1]; best = max(cnt.values()); poc = min((r for r in rows if cnt[r] == best), key=lambda r: (abs(r - (lo_r + hi_r) / 2), r)); total = sum(cnt.values()); a = z = poc; acc = cnt[poc]
    while acc * 100 < 70 * total and (a > lo_r or z < hi_r):
        up, dn = (cnt.get(z + 1, 0) if z < hi_r else None), (cnt.get(a - 1, 0) if a > lo_r else None)
        if up is not None and (dn is None or up > dn):
            z += 1; acc += up
        elif dn is not None and (up is None or dn > up):
            a -= 1; acc += dn
        else:
            z += 1; a -= 1; acc += up + dn
    return poc * b, (z + 1) * b - 1, a * b


def _event_second(t, o, h, l, c, lv, far, long, min_risk_ticks):
    """Second method, real long / short logic on float prices: (first bar past the edge from inside or None, the first failed test that qualifies or None)."""
    mins = lambda s: int(s[:2]) * 60 + int(s[3:]); n, k, first, trade = len(t), 0, None, None
    ins = (lambda x: lv <= x <= far) if long else (lambda x: far <= x <= lv); past = (lambda q: l[q] < lv) if long else (lambda q: h[q] > lv); back = (lambda q: c[q] > lv) if long else (lambda q: c[q] < lv)
    for q in range(n):
        if '09:30' <= t[q] <= '15:00' and past(q) and ins(c[q - 1] if q else o[0]):
            first = t[q]; break
    while k < n and trade is None:
        if '09:30' <= t[k] <= '15:00' and past(k) and ins(c[k - 1] if k else o[0]):
            j = k
            while j < n and mins(t[j]) - mins(t[k]) <= 30 and not back(j):
                j += 1
            if j < n and mins(t[j]) - mins(t[k]) <= 30:
                if j + 1 >= n or t[j + 1] > '15:30':
                    break
                e = o[j + 1]; stop = (l[k:j + 1].min() - 0.25) if long else (h[k:j + 1].max() + 0.25)
                if round(((e - stop) if long else (stop - e)) / 0.25) >= min_risk_ticks:
                    trade = dict(tk=t[k], te=t[j + 1], entry=e, stop=stop, j=j); break
                k = j + 1; continue
        k += 1
    return first, trade


def _result_second(t, o, h, l, c, j, e, stop, long):
    risk = abs(e - stop); tg = e + FB.RR * risk if long else e - FB.RR * risk; px = None
    for q in range(j + 1, len(t)):
        if t[q] >= '15:59':
            px = o[q]; break
        if q > j + 1 and (o[q] <= stop if long else o[q] >= stop):
            px = o[q]; break
        if (l[q] <= stop) if long else (h[q] >= stop):
            px = stop; break
        if (h[q] >= tg) if long else (l[q] <= tg):
            px = tg; break
    px = c[-1] if px is None else px; return (px - e if long else e - px) / 0.25


def _second(with_results):
    """Every day's value area, every edge, every reached event and every trade rebuilt by the second method and compared. with_results=False is OUTCOME-BLIND (before the
    look); True also compares each trade's result and each reached event's outcome with the look's saved files (after the look)."""
    by = _raw(); Tr, Rc, Vt, D, Z = build(*load_all()); hm = lambda m: f'{m // 60:02d}:{m % 60:02d}'; bad = dict(value_area=0, edges=0, reached=0, trades=0, results=0, outcomes=0); n = dict(days=len(D), edges=0, reached=0, trades=0)
    va = {}
    for r in D.itertuples():
        g = by[r.trade_date]; va[r.trade_date] = _tpo_second(list(g.t), g.high.to_numpy(), g.low.to_numpy(), r.adr); bad['value_area'] += va[r.trade_date] != (r.poc, r.vah, r.val)
    if with_results:
        Tr, Rc = pd.read_parquet(os.path.join(OUT, 'trades.parquet')), pd.read_parquet(os.path.join(OUT, 'reached.parquet'))
    gt = {(r.view, r.f, r.trade_date): r for r in Tr.itertuples()}; gr = {(r.view, r.f, r.trade_date): r for r in Rc.itertuples()}; dates = list(D.trade_date)
    for view in VIEWS:
        for i in range(view, len(D)):
            td = dates[i]; w = [va[d] for d in dates[i - view:i]]; hs, ls = list(D.high.iloc[i - view:i]), list(D.low.iloc[i - view:i]); ceil, flr = max(x[1] for x in w), min(x[2] for x in w)
            pc, pf = max(q for q in range(view) if w[q][1] == ceil), max(q for q in range(view) if w[q][2] == flr); g = by[td]; t = list(g.t); o, h, l, c = (g[x].to_numpy() for x in ('open', 'high', 'low', 'close')); adr = float(D.adr.iloc[i])
            for long, lv, far, k_, age in ((True, flr, ceil, sum(x < flr for x in ls[pf + 1:]), view - pf), (False, ceil, flr, sum(x > ceil for x in hs[pc + 1:]), view - pc)):
                f = 1 if long else -1; arm = arm_of(k_, age); first, trade = _event_second(t, o, h, l, c, lv * 0.25, far * 0.25, long, FB.MIN_RISK * adr); n['edges'] += 1
                r = gt.get((view, f, td)); n['trades'] += trade is not None
                ok = (trade is None and r is None) or (trade is not None and r is not None and r.arm == arm and r.k == k_ and r.age == age and hm(r.et_k) == trade['tk'] and hm(r.et_e) == trade['te']
                                                       and abs(trade['entry'] / 0.25 - f * r.entry) < 0.02 and abs(trade['stop'] / 0.25 - f * r.stop) < 0.02)
                bad['trades'] += not ok
                if with_results and ok and trade is not None:
                    bad['results'] += abs(_result_second(t, o, h, l, c, trade['j'], trade['entry'], trade['stop'], long) - r.pnl) >= 0.02
                if arm != 'yesterday':
                    q = gr.get((view, f, td)); n['reached'] += first is not None; okr = (first is None and q is None) or (first is not None and q is not None and q.arm == arm and hm(q.et_k) == first); bad['reached'] += not okr
                    if with_results and okr and first is not None:
                        bad['outcomes'] += float((va[td][2] >= flr) if long else (va[td][1] <= ceil)) != q.y
    missing = sum(1 for k in gt if k[2] not in set(dates[VIEWS[0]:])) + sum(1 for k in gr if k[2] not in set(dates[VIEWS[0]:]))
    res = dict(compared=n, mismatch={k: int(v) for k, v in bad.items()}, script_trades=int(len(Tr)), script_reached=int(len(Rc)), script_events_on_unvisited_dates=int(missing)); print(json.dumps(res)); return res


def precheck():
    os.makedirs(OUT, exist_ok=True); L.jd(_second(False), os.path.join(OUT, 'precheck.json'))


def audit():
    assert os.path.exists(os.path.join(OUT, 'result.json')), 'the look has not been run'; L.jd(_second(True), os.path.join(OUT, 'audit.json'))


# ---------------------------------------------------------------- self-test (made-up numbers only) and dry run
def selftest():
    ok, A = [], np.array
    def chk(name, cond):
        ok.append(bool(cond)); print('ok  ' if cond else 'FAIL', name)
    chk('value area: equal rows both join, twice', value_area_sierra(A([1, 2, 3, 5, 3, 2, 1]), 3) == (1, 5))
    chk('value area: the smaller row is kept for the next comparison', value_area_sierra(A([1, 4, 2, 6, 3, 1, 1]), 3) == (1, 4))
    chk('value area: a tie adds both rows even when one would do', value_area_sierra(A([3, 4, 3]), 1) == (0, 2))
    chk('value area: at the bottom of the profile only the row above can join', value_area_sierra(A([5, 1, 1, 1]), 0) == (0, 1))
    chk('value area: 70% reached exactly at the point of control', value_area_sierra(A([7, 3]), 0) == (0, 0))
    chk('point of control tie: equidistant from the middle, the lower', poc_index(A([1, 5, 2, 5, 1])) == 1)
    chk('point of control tie: nearest the middle', poc_index(A([5, 1, 1, 5, 1, 1, 1])) == 3)
    r0, cnt = profile_counts([(19, 8), (13, 12), None], 4); chk('letters: one a half hour in every row its range touches', r0 == 2 and list(cnt) == [1, 2, 1])
    chk('row size: 0.4% of ADR20, at least one tick', bucket_for(3642) == 15 and bucket_for(100) == 1 and bucket_for(1000) == 4)
    et, hi, lo = A([570, 600, 630]), A([1019, 1015, 1011]), A([1000, 1008, 1004]); chk('a toy session: point of control 1008, value 1004 to 1015', tpo_day(et, hi, lo, 1000.0) == (1008, 1015, 1004, 4))
    chk('the second method agrees on the toy session', _tpo_second(['09:30', '10:00', '10:30'], hi * 0.25, lo * 0.25, 1000.0) == (1008, 1015, 1004))
    E = edges_for([100, 120, 110, 115], [80, 90, 70, 85], [130, 140, 125, 119], [75, 85, 60, 69], 3)
    chk('edges: none before the window is full', E[:3] == [None, None, None])
    chk('edges: ceiling 120 set two sessions ago and traded past once since; floor 70 set yesterday', E[3] == dict(ceil=120.0, flr=70.0, up_k=1, dn_k=0, up_age=2, dn_age=1))
    chk('edges: a tie goes to the latest setter', edges_for([120, 100, 120, 0], [1, 1, 1, 0], [150, 150, 150, 0], [0, 0, 0, 0], 3)[3]['up_age'] == 1)
    chk('edges: a missing value area gives no edge', edges_for([120, np.nan, 120, 0], [1, 1, 1, 0], [1, 1, 1, 0], [0, 0, 0, 0], 3)[3] is None)
    chk('arms', (arm_of(0, 1), arm_of(0, 3), arm_of(2, 3), arm_of(1, 2)) == ('yesterday', 'fresh', 'contested', 'contested'))
    e4, O4, C4, L4 = A([570, 571, 572, 573]), A([105, 104, 101, 99]), A([104, 101, 99, 102]), A([103, 100, 97, 98])
    chk('first trade past the edge: a touch is not past it; the bar before must have closed inside', first_cross(e4, O4, L4, C4, 100, 110, 570, 900) == 2)
    chk('first trade past the edge: not from outside the value range', first_cross(e4, O4, L4, C4, 100, 100.5, 570, 900) is None)
    chk('first trade past the edge: the window', first_cross(e4, O4, L4, C4, 100, 110, 573, 900) is None)
    d, n1, n0 = strat_diff([1, 1, 0, 0, 1, 0, 1, 0, 1], [1, 1, 0, 0, 1, 1, 0, 0, 1], [0, 0, 0, 0, 1, 1, 1, 1, 2]); chk('like-for-like gap: averaged inside groups, a group with one arm left out', abs(d - 0.5) < 1e-12 and (n1, n0) == (4, 4))
    # one toy session after three made-up days: the ceiling 120 was set two days ago and traded past once since (contested); today pokes above it and closes back under
    day = pd.Timestamp('2020-01-06'); Z = pd.DataFrame({'trade_date': day, 'et': [570, 571, 572, 573, 574, 575], 'ns': np.arange(6) * L.MIN, 'open': [110, 112, 119, 124, 117, 114], 'high': [113, 119, 126, 125, 118, 115],
                                                         'low': [109, 111, 118, 116, 113, 112], 'close': [112, 119, 124, 117, 114, 113]})
    D = pd.DataFrame({'trade_date': [day - pd.Timedelta(days=k) for k in (3, 2, 1, 0)], 'i0': [0, 0, 0, 0], 'i1': [0, 0, 0, 6], 'adr': 100.0, 'vah': [100, 120, 110, 118], 'val': [80, 90, 70, 112], 'vvah': np.nan, 'vval': np.nan,
                      'high': [130, 140, 125, 126], 'low': [75, 85, 69, 109], 'open': [0, 0, 0, 110]})
    Tr, Rc = find(Z, D, 3); t = Tr.iloc[0] if len(Tr) == 1 else None
    chk('toy: one trade, a short at the contested ceiling', t is not None and (t.f, t.arm, t.k, t.age, t.entry, t.stop, t.risk, t.et_k, t.et_e, t.mins) == (-1, 'contested', 1, 2, -117, -127, 10, 572, 574, 1))
    chk('toy: the edge was first traded past at 09:32, 10% of ADR from the open', len(Rc) == 1 and Rc.iloc[0].et_k == 572 and abs(Rc.iloc[0].open_gap - 0.10) < 1e-12)
    T2, R2, _ = score(Z, D, Tr, strata(Rc), Tr.iloc[:0]); chk('toy: the short is 4 ticks ahead at the last bar; value did not follow (118 against 120)', len(T2) == 1 and T2.iloc[0].pnl == 4 and T2.iloc[0].pnl_why == 'time' and R2.iloc[0].y == 1.0)
    D2 = D.copy(); D2.loc[3, 'vah'] = 123; chk('toy: value followed when today\'s value-area high ends above the ceiling', score(Z, D2, Tr, strata(Rc), Tr.iloc[:0])[1].iloc[0].y == 0.0)
    f1, t1 = _event_second(['09:30', '09:31', '09:32', '09:33', '09:34', '09:35'], *(Z[x].to_numpy() * 0.25 for x in ('open', 'high', 'low', 'close')), 120 * 0.25, 70 * 0.25, False, 3.0)
    chk('toy: the second method finds the same event', f1 == '09:32' and t1 is not None and (t1['tk'], t1['te'], t1['entry'] / 0.25, t1['stop'] / 0.25) == ('09:32', '09:34', 117, 127))
    chk('the loader refuses anything after 2025-05-16', _refuses())
    print(f'{sum(ok)} of {len(ok)} passed'); return all(ok)


def _refuses():
    try:
        L.load('NQ', LO, '2025-05-17'); return False
    except AssertionError:
        return True


def dryrun():
    """The whole power and run path on made-up bars: no market data, no look."""
    import tempfile
    global OUT, load_all, ARM_MIN
    ARM_MIN = 1; OUT = tempfile.mkdtemp(prefix='tpo_value_edge_dry_', dir=os.environ.get('DRY_DIR')); B = L.synthetic('NQ', n_days=900, seed=41, step=6.0)
    Vv = pd.DataFrame({'ns': B.ns, 'vol': np.random.default_rng(12).integers(50, 500, len(B)).astype(float)}); load_all = lambda: (B, Vv); L.log_look = lambda lk: 0
    Tr, Rc, Vt, D, _ = build(B, Vv); L.jd(dict(counts=counts(Tr, Rc, Vt)), os.path.join(OUT, 'power.json')); run(); r = json.load(open(os.path.join(OUT, 'result.json')))
    assert r['premise'][str(MAIN)]['verdict'] in ('PASSES THE RAW SCREEN', 'LEAN', 'NOT SHOWN') and r['trade'][str(MAIN)]['contested']['verdict'] in ('PASSES THE RAW SCREEN', 'LEAN', 'NOT SHOWN')
    print('DRY RUN OK (made-up bars; the numbers above mean nothing):', OUT)


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else ''
    if st == 'selftest':
        sys.exit(0 if selftest() else 1)
    {'power': power, 'run': run, 'audit': audit, 'precheck': precheck, 'dryrun': dryrun}[st]()
