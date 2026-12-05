"""The user's ratio built up to the break, and stacked with the cumulative total (register row 294, FROZEN prereg
docs/RATIO_STACK_PREREG_20261204.md, family / claim ratio_stack_20261204). User 2026-12-04 20:05 ET, after row 293: "There is something to
that ratio idea. Im telling you"; earlier the same day: "keep that lead warm because it might be cumulative to the next one".
Three questions on the breaks, events and rides of rows 284 / 290 / 293 (their code is imported unchanged):
 R     the RATIO itself (up movement per contract bought at the ask against down movement per contract sold at the bid) cumulated over the
       four hours before a break and read 30 minutes before the trigger bar (LEAD; 15 carries a built-in bias): does its side go with the
       way it breaks?
       ER = MV - FL, MV = log(up movement / down movement), FL = log(bought / sold) (row 293's total in log form).
 STACK row 290's ratio events (30-minute ratio in its top / bottom 1 percent) that have row 293's four-hour total ONE-SIDED THE SAME WAY:
       ride the event's side (row 284's ride). Does the stack ride, and better than the ratio events without the total behind them?
 BRK   the trade at the break: row 284's wake-up ride for breaks that went WITH the side of the four-hour total against those that went
       AGAINST it.
SIDE of a cumulative reading = +1 at or above the 83.3rd percentile of the prior 20 sessions' readings in the same part, -1 at or below
the 16.7th (a third in all, centred on the reading's own recent level, hr-003).
R statistic = share of up-breaks when the reading says up minus the share when it says down (0 when unrelated, whatever share of breaks
are down; row 293's "matched vs a coin" is reported beside it).
Stages: selftest | count (events only) | run (logs ONE look first, hr-023).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/ratio_stack.py <stage>"""
import argparse
import gc
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (os.path.join(ROOT, 'scripts', 'quant'), HERE, os.path.join(ROOT, 'scripts', 'fable_review_20261112'), os.path.join(ROOT, 'scripts', 'vacuum_sim')):
    sys.path.insert(0, p)
import validate as V  # noqa: E402
import drop_anticipation as DA  # noqa: E402
import quiet_wakeup as Q  # noqa: E402
import wakeup_science as W  # noqa: E402
import ease_asym as EA  # noqa: E402
import slow_buildup as SB  # noqa: E402
import cum_before_break as C  # noqa: E402

FAMILY = 'ratio_stack_20261204'
PREREG = 'docs/RATIO_STACK_PREREG_20261204.md'
EXPLORE, ERAS, NS_MIN = Q.EXPLORE, W.ERAS, DA.NS_MIN
LKS = ('60', '120', '240', 'S')
TAIL, ASSOC_FLOOR, FLOOR, EPS, SEED = 1 / 6, 0.06, 0.05, 1e-6, 294_001
# Read time: the close of the bar LEAD minutes before the trigger bar. Row 293 used 15 (the start of the burst's own window). A trigger is the
# FIRST bar whose 15-minute move is extreme, so the minutes just before that window lean AGAINST the burst by construction (had they gone
# the same way the rule would have fired earlier): a first-passage bias that drags every before-the-break reading toward the wrong side
# even in pure noise (prereg section 2; selftest S3). Only returns after t-30 enter that selection, so a reading through t-30 is clean.
LEAD = 30
SIDED = ['ER' + k for k in LKS] + [r + k for r in ('MV', 'FL', 'PX', 'CD') for k in ('240', 'S')]
EXTRA = [r + k for r in ('ER', 'MV', 'FL') for k in LKS] + ['sd_' + c for c in SIDED]
ARMS = ('WITH', 'AGAINST', 'NEUTRAL')
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'ratio_stack')
NAN = float('nan')


# ---------------------------------------------------------------- readings and events (no outcome)
def ratio_readings(B):
    """Row 293's cumulative readings (cum_before_break.cum_readings, unchanged) plus, over the same lookbacks (60 / 120 / 240 minutes by the
    clock and the trade date so far), the ratio ER and its halves MV and FL, the SIDE of each reading, and the market state (qs)."""
    R = C.cum_readings(B)
    ns = R.ns.to_numpy(); val = R.askv.notna().to_numpy(); i = np.arange(len(R))
    cs = {c: np.r_[0.0, np.cumsum(np.where(val, R[c].to_numpy(float), 0.0))] for c in ('upm', 'dnm', 'askv', 'bidv')}
    cn = np.r_[0, np.cumsum(val)]
    starts = {str(L): (np.searchsorted(ns, ns - L * NS_MIN, 'right'), L // 2) for L in C.WINS}
    starts['S'] = (pd.Series(i).groupby(R.trade_date.to_numpy()).transform('min').to_numpy(), C.SES_MIN)
    for k, (j, minc) in starts.items():
        w = {c: v[i + 1] - v[j] for c, v in cs.items()}
        ok = ((cn[i + 1] - cn[j]) >= minc) & (w['upm'] > EPS) & (w['dnm'] > EPS) & (w['askv'] > EPS) & (w['bidv'] > EPS)
        with np.errstate(invalid='ignore', divide='ignore'):
            R['MV' + k] = np.where(ok, np.log(w['upm'] / w['dnm']), np.nan)
            R['FL' + k] = np.where(ok, np.log(w['askv'] / w['bidv']), np.nan)
        R['ER' + k] = R['MV' + k] - R['FL' + k]
    for c in SIDED:
        q = Q.prior_quantiles(R, c, [TAIL, 1 - TAIL]); x = R[c].to_numpy(float)
        with np.errstate(invalid='ignore'):
            R['sd_' + c] = np.where(x >= q[:, 1], 1, np.where(x <= q[:, 0], -1, 0)).astype(np.int8)
    ql = Q.prior_quantiles(R, 'q', [1 / 3, 2 / 3]); qv = R.q.to_numpy(float)
    with np.errstate(invalid='ignore'):
        R['qs'] = np.where(qv <= ql[:, 0], 'Q', np.where(qv >= ql[:, 1], 'B', 'M'))
    return R


def read_at(R, trig, lead=LEAD):
    """Every wake-up trigger with every cumulative reading at the close of the bar `lead` minutes before its trigger bar. lead = 15 is row
    293's table (cum_before_break.break_table) exactly (selftest S1); this row reads at 30, see LEAD."""
    ns = R.ns.to_numpy(); t = trig.ns.to_numpy() - lead * NS_MIN
    ri = np.clip(np.searchsorted(ns, t), 0, len(ns) - 1); ok = ns[ri] == t
    X = trig[['ns', 'trade_date', 'part', 's', 'origin', 'z15', 'sigma', 'adr']].copy().reset_index(drop=True)
    X['burst'] = X.z15.abs() * X.sigma * np.sqrt(15) / X.adr
    X['ri'] = np.where(ok, ri, -1)
    for c in C.KEYS + ['PX' + k[2:] for k in C.KEYS] + [c for c in EXTRA if c[:3] != 'sd_' and c in R]:   # R may be row 293's own frame (amendment A1)
        X[c] = np.where(ok, R[c].to_numpy(float)[ri], np.nan)
    for k in C.KEYS:
        X['one_' + k] = np.where(ok, R['one_' + k].to_numpy()[ri], False)
    for c in SIDED:
        if 'sd_' + c in R:
            X['sd_' + c] = np.where(ok, R['sd_' + c].to_numpy()[ri], 0)
    return X


def break_table(B, R, trig, with_outcome=False, lead=LEAD):
    """read_at() and, with_outcome, row 284's ride of the break itself (entry at the next bar's open, in the break's direction)."""
    X = read_at(R, trig, lead)
    if with_outcome:
        rd = Q.ride(B, trig)
        X['ride_a'], X['usd'] = rd.ride_a.to_numpy(float), rd.usd.to_numpy(float)
    return X


def stack_events(B, R):
    """Row 290's ER events (ease_asym.events, unchanged) with the arm set by row 293's 240-minute total at the event bar: WITH = one-sided
    the event's way, AGAINST = one-sided the other way, NEUTRAL = not one-sided (or no reading)."""
    T = EA.events(B); T = T[T.kind == 'ER'].reset_index(drop=True)
    ns = R.ns.to_numpy(); pos = np.searchsorted(ns, T.ns.to_numpy())
    assert (ns[pos] == T.ns.to_numpy()).all()
    cd, one, sg = R.CD240.to_numpy(float)[pos], R.one_CD240.to_numpy().astype(bool)[pos], T.s.to_numpy()
    T['CD240'], T['PX240'], T['qs'] = cd, R.PX240.to_numpy(float)[pos], R.qs.to_numpy()[pos]
    with np.errstate(invalid='ignore'):
        T['arm'] = np.where(one & (np.sign(cd) == sg), 'WITH', np.where(one & (np.sign(cd) == -sg), 'AGAINST', 'NEUTRAL'))
    return T


def reverse_events(R, er30):
    """Descriptive, the stack the other way round: row 293's quiet-market ride events with the sign of the 30-minute ratio at that bar."""
    T = C.ride_events(R); T = T[T.kind == 'Q'].reset_index(drop=True)
    T['er30'] = er30[np.searchsorted(R.ns.to_numpy(), T.ns.to_numpy())]
    T['ratio_agrees'] = (np.sign(T.er30) == T.s).to_numpy()
    return T


def prep(root, with_outcome=False):
    B = EA.frame(root)
    trig = Q.triggers(B); er30 = EA.readings(B).er.to_numpy(float); gc.collect()
    R = ratio_readings(B)
    return B, R, break_table(B, R, trig, with_outcome), stack_events(B, R), reverse_events(R, er30), read_at(R, trig, 15)


def counts(X, T):
    out = {}
    for p in ('RTH', 'GLX'):
        Xp, Tp = X[X.part == p], T[T.part == p]; both = (Xp.sd_ER240 != 0) & Xp.one_CD240.astype(bool) & (Xp.CD240 != 0)
        out[p] = dict(breaks=int(len(Xp)), ratio_one_sided={k: int((Xp['sd_ER' + k] != 0).sum()) for k in LKS},
                      ratio_says_up={k: int((Xp['sd_ER' + k] == 1).sum()) for k in LKS},
                      ratio_and_total_both_one_sided=int(both.sum()), of_those_same_side=int((both & (np.sign(Xp.CD240) == Xp.sd_ER240)).sum()),
                      breaks_with_total_sign=int((Xp.CD240.notna() & (Xp.CD240 != 0)).sum()),
                      ratio_events=int(len(Tp)), arms={a: int((Tp.arm == a).sum()) for a in ARMS},
                      stacked_per_year={str(y): int(n) for y, n in Tp[Tp.arm == 'WITH'].trade_date.dt.year.value_counts().sort_index().items()})
    return out


def describe(R):
    """Outcome-free: what the four-hour ratio is made of (every 30th minute)."""
    out = {}
    for p in ('RTH', 'GLX'):
        Z = R[(R.part == p) & R.ER240.notna()].iloc[::30]
        sp = lambda a, b: float(Z[[a, b]].corr(method='spearman').iloc[0, 1])    # noqa: E731
        out[p] = dict(n=int(len(Z)), median_ER240=float(Z.ER240.median()), share_ER240_above_0=float((Z.ER240 > 0).mean()),
                      sd={c: float(Z[c].std()) for c in ('ER240', 'MV240', 'FL240')},
                      rank_corr_with_ER240={c: sp('ER240', c) for c in ('MV240', 'FL240', 'PX240', 'CD240')}, rank_corr_MV_FL=sp('MV240', 'FL240'))
    return out


def count_stage():
    out = {}
    for root in ('NQ', 'ES'):
        B, R, X, T, Rv, _ = prep(root)
        out[root] = dict(with_ticks=float(B.askv.notna().mean()), made_of=describe(R), **counts(X, T))
        del B, R; gc.collect()
    json.dump(out, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1)
    print(json.dumps(out, indent=1))


# ---------------------------------------------------------------- outcomes and tests
def log_look(notes):
    js = ("import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook(" + json.dumps(dict(
        family=FAMILY, dataWindow=f'NQ+ES 1-min bars + per-minute by-side trade sums {EXPLORE[0]}..{EXPLORE[1]}; breaks of row 284, ratio events of row 290, totals of row 293', kind='EXPLORE', tests=6,
        label='The ratio built up to the break and stacked with the cumulative total: side of the 240-minute ratio vs the break direction (R), row 290 ratio events with the 240-minute total one-sided the same way (STACK, row 284 ride), wake-up ride with vs against the total (BRK); RTH, Globex; two-sided',
        script='scripts/edge_plan/ratio_stack.py', prereg=PREREG, claimSlug=FAMILY, ref='ratio_stack_20261204_run1', notes=notes)) + "); console.log('look ' + id); process.exit(0); })")
    p = subprocess.run(['node', '-e', js], cwd=ROOT, capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit('LOOK LOG FAILED, nothing read: ' + p.stderr[-400:])
    return p.stdout.strip().split('\n')[-1]


def assoc(up, side):
    """Share of up-breaks when the reading says up minus the share when it says down."""
    up = np.asarray(up, float); side = np.asarray(side); a, b = side == 1, side == -1
    return float(up[a].mean() - up[b].mean()) if a.any() and b.any() else NAN


def assoc_boot(up, side, dates, n=10000):
    """Block bootstrap of assoc(): by day, then by month. Returns the larger two-sided p, the day-block 90% interval and sd."""
    up = np.asarray(up, float); side = np.asarray(side); d = pd.to_datetime(pd.Series(np.asarray(dates))); ms = []
    for blocks in (d.to_numpy(), d.dt.to_period('M').astype(str).to_numpy()):
        u, inv = np.unique(blocks, return_inverse=True); pk = np.random.default_rng(SEED).integers(0, len(u), (n, len(u)))
        s = [np.bincount(inv, weights=w, minlength=len(u))[pk].sum(1) for w in ((side == 1) * up, (side == 1) * 1.0, (side == -1) * up, (side == -1) * 1.0)]
        ms.append(s[0] / np.maximum(s[1], 1) - s[2] / np.maximum(s[3], 1))
    return max(EA.two_sided(ms[0]), EA.two_sided(ms[1])), [float(np.percentile(ms[0], 5)), float(np.percentile(ms[0], 95))], float(np.std(ms[0]))


def sided(X, col):
    Z = X[X['sd_' + col] != 0]
    return Z, (Z.s == 1).to_numpy(float), Z['sd_' + col].to_numpy()


def cell(X, col):
    """[n, matched the break, association] for one reading under the common side rule."""
    Z, up, sd = sided(X, col)
    return [int(len(Z)), float((sd == Z.s).mean()) if len(Z) else NAN, assoc(up, sd)]


def anatomy(X, n=2000):
    """Descriptive: up-break (0 / 1) regressed on the ranks of the ratio's two halves over the four hours. The ratio idea says FLOW enters
    negatively once TRAVEL is held fixed (more buying for the same travel = the harder side); flow leading says positively. Each number is
    the change in the up-break share from the lowest to the highest rank, with a day-block 90% interval."""
    Z = X[X.MV240.notna() & X.FL240.notna()]
    if len(Z) < 50:
        return None
    A = np.c_[np.ones(len(Z)), Z.MV240.rank(pct=True) - 0.5, Z.FL240.rank(pct=True) - 0.5]; y = (Z.s == 1).to_numpy(float)
    fit = lambda idx: np.linalg.lstsq(A[idx], y[idx], rcond=None)[0][1:]         # noqa: E731
    u, inv = np.unique(pd.to_datetime(Z.trade_date).to_numpy(), return_inverse=True); rng = np.random.default_rng(SEED)
    rows = [np.flatnonzero(inv == k) for k in range(len(u))]
    bs = np.array([fit(np.concatenate([rows[k] for k in rng.integers(0, len(u), len(u))])) for _ in range(n)]); b = fit(np.arange(len(Z)))
    tri = lambda k: [float(b[k]), float(np.percentile(bs[:, k], 5)), float(np.percentile(bs[:, k], 95))]   # noqa: E731
    return dict(n=int(len(Z)), travel=tri(0), flow=tri(1), rank_corr_travel_flow=float(Z[['MV240', 'FL240']].corr(method='spearman').iloc[0, 1]))


def r_stat(X, Y, X15, key='ER240'):
    Z, up, sd = sided(X, key); p, ci, sdv = assoc_boot(up, sd, Z.trade_date); d = pd.to_datetime(Z.trade_date).to_numpy()
    era = lambda lo, hi: assoc(up[(d >= np.datetime64(lo)) & (d <= np.datetime64(hi))], sd[(d >= np.datetime64(lo)) & (d <= np.datetime64(hi))])   # noqa: E731
    Zy, upy, sdy = sided(Y, key)
    Bt = Z[Z.one_CD240.astype(bool) & (Z.CD240 != 0)]; cs, es_, ub = np.sign(Bt.CD240).to_numpy(), Bt['sd_' + key].to_numpy(), (Bt.s == 1).to_numpy(float)
    cl = lambda m: [int(m.sum()), float(ub[m].mean()) if m.any() else NAN]       # noqa: E731
    return dict(effect=assoc(up, sd), hit=float((sd == Z.s).mean()), ci90=ci, p=p, n=int(len(Z)), mde=2.80 * sdv, eras={k: era(lo, hi) for k, lo, hi in ERAS}, es=assoc(upy, sdy),
                up_share={'ratio says up': [int((sd == 1).sum()), float(up[sd == 1].mean())], 'ratio says down': [int((sd == -1).sum()), float(up[sd == -1].mean())],
                          'all breaks': [int(len(X)), float((X.s == 1).mean())]},
                same_pass={c: cell(X, c) for c in SIDED},
                with_total={'both say up': cl((es_ == 1) & (cs == 1)), 'both say down': cl((es_ == -1) & (cs == -1)),
                            'ratio up, total down': cl((es_ == 1) & (cs == -1)), 'ratio down, total up': cl((es_ == -1) & (cs == 1))},
                read_at_15={c: cell(X15, c) for c in ('ER240', 'MV240', 'FL240', 'PX240', 'CD240')},
                by_origin={o: cell(X[X.origin == o], key) for o in ('QUIET', 'MID', 'BUSY')}, anatomy=anatomy(X))


def trio(Z):
    return [int(len(Z)), float(Z.ride_a.mean()) if len(Z) else NAN, float(Z.usd.mean()) if len(Z) else NAN]


def diff_boot(A, D):
    """Bootstrap of mean ride(A) - mean ride(D): day blocks and month blocks (drawn jointly for the two arms)."""
    from zlookback import boot_diff
    mo = lambda Z: Z.trade_date.dt.to_period('M').astype(str).to_numpy()         # noqa: E731
    a, d = A.ride_a.to_numpy(float), D.ride_a.to_numpy(float)
    return boot_diff(A.trade_date.to_numpy(), a, D.trade_date.to_numpy(), d, seed=SEED), boot_diff(mo(A), a, mo(D), d, seed=SEED)


def era_diff(A, D):
    return {k: float(A[(A.trade_date >= lo) & (A.trade_date <= hi)].ride_a.mean() - D[(D.trade_date >= lo) & (D.trade_date <= hi)].ride_a.mean()) for k, lo, hi in ERAS}


def stack_stat(Tx, Ty, Rv):
    A, O = Tx[Tx.arm == 'WITH'], Tx[Tx.arm != 'WITH']; Ay, Oy = Ty[Ty.arm == 'WITH'], Ty[Ty.arm != 'WITH']
    m = Q.boot_mean(A.ride_a.to_numpy(float), A.trade_date.to_numpy(), seed=SEED)
    mm = Q.boot_mean(A.ride_a.to_numpy(float), A.trade_date.dt.to_period('M').astype(str).to_numpy(), seed=SEED)
    dd, dm = diff_boot(A, O); rth = bool(len(Tx)) and Tx.part.iloc[0] == 'RTH'
    with np.errstate(invalid='ignore'):
        lean, px = np.sign(Tx.CD240) == Tx.s, np.sign(A.PX240) == A.s
    clock = ({'before noon': trio(A[A.clock < 720]), 'noon on': trio(A[A.clock >= 720])} if rth else
             {'evening (to midnight)': trio(A[A.clock > 1080]), 'after midnight': trio(A[A.clock <= 1080])})
    return dict(effect=float(A.ride_a.mean()), ci90=[float(np.percentile(m, 5)), float(np.percentile(m, 95))], p=max(EA.two_sided(m), EA.two_sided(mm)), n=int(len(A)),
                days=int(A.trade_date.nunique()), usd=float(A.usd.mean()), usd_rev=float(A.usd_rev.mean()), mde=2.80 * float(np.std(m)), eras=SB.era_means(A.trade_date, A.ride_a),
                es=float(Ay.ride_a.mean()),
                lift=dict(effect=float(A.ride_a.mean() - O.ride_a.mean()), ci90=[float(np.percentile(dd, 5)), float(np.percentile(dd, 95))], p=max(EA.two_sided(dd), EA.two_sided(dm)),
                          eras=era_diff(A, O), es=float(Ay.ride_a.mean() - Oy.ride_a.mean())),
                arms={a: trio(Tx[Tx.arm == a]) for a in ARMS}, es_arms={a: trio(Ty[Ty.arm == a]) for a in ARMS}, all_ratio_events=trio(Tx),
                by_side={'ratio says up (long)': trio(A[A.s == 1]), 'ratio says down (short)': trio(A[A.s == -1])}, by_clock=clock,
                by_state={'quiet third': trio(A[A.qs == 'Q']), 'middle': trio(A[A.qs == 'M']), 'busy third': trio(A[A.qs == 'B'])},
                by_price={'price had gone that way over the four hours': trio(A[px]), 'price flat or the other way': trio(A[~px])},
                lean_only={'total leans the same way (any size)': trio(Tx[lean]), 'total leans the other way or no reading': trio(Tx[~lean])},
                reverse={'ratio agrees': trio(Rv[Rv.ratio_agrees]), 'ratio disagrees or no reading': trio(Rv[~Rv.ratio_agrees])})


def brk_arms(X, how='CD240'):
    """Breaks with a ride, split by whether the break went WITH or AGAINST the build-up's side. how: CD240 / CDS = sign of the total;
    one_CD240 = the same among one-sided totals only; ER240 = the ratio's side; PX240 = the sign of the price change over the four hours."""
    Z = X[X.ride_a.notna()]
    if how[:4] == 'one_':
        Z = Z[Z[how].astype(bool)]; how = how[4:]
    side = Z['sd_' + how].to_numpy() if how[:2] == 'ER' else np.sign(Z[how].to_numpy(float))
    ok = np.isfinite(side) & (side != 0); Z, side = Z[ok], side[ok]
    w = side == Z.s.to_numpy()
    return Z[w], Z[~w]


def brk_stat(X, Y):
    A, D = brk_arms(X); Ay, Dy = brk_arms(Y); dd, dm = diff_boot(A, D)
    pair = lambda a, d: {'with': trio(a), 'against': trio(d)}                    # noqa: E731
    return dict(effect=float(A.ride_a.mean() - D.ride_a.mean()), ci90=[float(np.percentile(dd, 5)), float(np.percentile(dd, 95))], p=max(EA.two_sided(dd), EA.two_sided(dm)),
                mde=2.80 * float(np.std(dd)), n=int(len(A) + len(D)), arms=pair(A, D), eras=era_diff(A, D), es=float(Ay.ride_a.mean() - Dy.ride_a.mean()), es_arms=pair(Ay, Dy),
                all_breaks=trio(X[X.ride_a.notna()]), one_sided_third=pair(*brk_arms(X, 'one_CD240')),
                by_origin={o: pair(A[A.origin == o], D[D.origin == o]) for o in ('QUIET', 'MID', 'BUSY')},
                by_break={'up-breaks': pair(A[A.s == 1], D[D.s == 1]), 'down-breaks': pair(A[A.s == -1], D[D.s == -1])},
                other_build_ups={'trade date total': pair(*brk_arms(X, 'CDS')), 'the ratio side (four hours)': pair(*brk_arms(X, 'ER240')),
                                 'price over the four hours': pair(*brk_arms(X, 'PX240'))})


def tests(Xn, Xe, Tn, Te, Rv, X15):
    res = {}
    for p in ('RTH', 'GLX'):
        res[f'R240_{p}'] = r_stat(Xn[Xn.part == p], Xe[Xe.part == p], X15[X15.part == p])
        res[f'STACK_{p}'] = stack_stat(Tn[Tn.part == p], Te[Te.part == p], Rv[Rv.part == p])
        res[f'BRK_{p}'] = brk_stat(Xn[Xn.part == p], Xe[Xe.part == p])
    for (k, r), a in zip(res.items(), V.holm([r['p'] for r in res.values()])):
        sg = np.sign(r['effect']); same = all(np.sign(v) == sg for v in r['eras'].values()) and np.sign(r['es']) == sg
        r['holm'] = float(a)
        if k[0] == 'R':
            r['pass'] = bool(a < 0.10 and abs(r['effect']) >= ASSOC_FLOOR and same)
            r['direction'] = 'it breaks the way the ratio points' if sg > 0 else 'it breaks against the ratio'
        elif k[0] == 'S':
            r['lead'] = bool(a < 0.10 and abs(r['effect']) >= FLOOR and same and (r['usd'] if sg > 0 else r['usd_rev']) > 0)
            r['adds'] = bool(r['lift']['ci90'][0] > 0)
            r['direction'] = 'with the ratio' if sg > 0 else 'against the ratio'
        else:
            r['pass'] = bool(a < 0.10 and same)
            r['direction'] = 'breaks with the build-up ride better' if sg > 0 else 'breaks against the build-up ride better'
    return res


def main_run():
    mk = os.path.join(OUT, 'look.txt')
    if os.path.exists(mk) and not os.path.exists(os.path.join(OUT, 'result.json')):
        print('resuming under', open(mk).read().strip(), flush=True)           # the look is in the ledger and no outcome was saved: no second look
    else:
        look = log_look(json.load(open(os.path.join(OUT, 'counts.json')))); open(mk, 'w').write(look + '\n'); print(look, flush=True)
    Xs, Ts, Rvs, X15s = {}, {}, {}, {}
    for root in ('NQ', 'ES'):
        B, R, X, T, Rv, X15s[root] = prep(root, with_outcome=True)
        Xs[root], Ts[root], Rvs[root] = X, EA.with_rides(B, T), EA.with_rides(B, Rv)
        for nm, Z in (('breaks', X), ('events', Ts[root]), ('reverse', Rvs[root])):
            Z.to_parquet(os.path.join(OUT, f'{nm}_{root}.parquet'))
        del B, R; gc.collect()
    res = tests(Xs['NQ'], Xs['ES'], Ts['NQ'], Ts['ES'], Rvs['NQ'], X15s['NQ'])
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=str)
    e3 = lambda d: json.dumps({k: round(v, 3) for k, v in d.items()})                   # noqa: E731
    for k, r in res.items():
        if k[0] == 'R':
            print(f"{k}: up-break share when the ratio says up minus when it says down {r['effect']:+.3f} [90% {r['ci90'][0]:+.3f}, {r['ci90'][1]:+.3f}] p {r['p']:.4f} Holm {r['holm']:.3f} n {r['n']} "
                  f"MDE {r['mde']:.3f} | matched the break {r['hit']:.3f} | eras {e3(r['eras'])} ES {r['es']:+.3f} | [n, up-break share] {r['up_share']} | with the total {r['with_total']} | "
                  f"origin [n, matched, assoc] {r['by_origin']} | anatomy {r['anatomy']} | PASS {r['pass']} ({r['direction']})")
            rnd = lambda d: json.dumps({c: [v[0], round(v[1], 3), round(v[2], 3)] for c, v in d.items()})   # noqa: E731
            print('   same pass, read 30 min before [n, matched, assoc]: ' + rnd(r['same_pass']))
            print('   read 15 min before, as row 293 did [n, matched, assoc]: ' + rnd(r['read_at_15']))
        elif k[0] == 'S':
            print(f"{k}: stacked ride {r['effect']:+.3f} [90% {r['ci90'][0]:+.3f}, {r['ci90'][1]:+.3f}] p {r['p']:.4f} Holm {r['holm']:.3f} n {r['n']} / {r['days']} d $ with {r['usd']:+.2f} / against {r['usd_rev']:+.2f} "
                  f"MDE {r['mde']:.3f} eras {e3(r['eras'])} ES {r['es']:+.3f} | LIFT over the other ratio events {r['lift']['effect']:+.3f} [90% {r['lift']['ci90'][0]:+.3f}, {r['lift']['ci90'][1]:+.3f}] p {r['lift']['p']:.4f} "
                  f"eras {e3(r['lift']['eras'])} ES {r['lift']['es']:+.3f} | arms [n, ride, $] {r['arms']} | ES arms {r['es_arms']} | all ratio events {r['all_ratio_events']} | {r['by_side']} | {r['by_clock']} | "
                  f"{r['by_state']} | {r['by_price']} | {r['lean_only']} | reverse (row 293 ride events) {r['reverse']} | LEAD {r['lead']} ADDS {r['adds']} ({r['direction']})")
        else:
            print(f"{k}: ride of breaks WITH the total minus AGAINST {r['effect']:+.3f} [90% {r['ci90'][0]:+.3f}, {r['ci90'][1]:+.3f}] p {r['p']:.4f} Holm {r['holm']:.3f} n {r['n']} MDE {r['mde']:.3f} | "
                  f"arms [n, ride, $] {r['arms']} | eras {e3(r['eras'])} ES {r['es']:+.3f} {r['es_arms']} | all breaks {r['all_breaks']} | one-sided third {r['one_sided_third']} | origin {r['by_origin']} | "
                  f"{r['by_break']} | other build-ups {r['other_build_ups']} | PASS {r['pass']} ({r['direction']})")


# ---------------------------------------------------------------- selftest (synthetic only)
def rsynth(n_days, seed, plant=None, lam=0.02):
    """RTH-only 10-second buckets (389 minutes a day): sv ~ N(0, 10), dp = lam x sv + noise, the same lam for buying and selling. Plants, on
    about half the days, at a random minute m0 with a random side h:
      'ratio': for four hours h is the cheap side (1.5 x the movement per contract) while the OTHER side trades more, so price goes nowhere
               and the total points away from h; then a 15-minute burst toward h.
      'stack': 30 cheap minutes toward h (a 30-minute ratio extreme); on half of those days four hours of flow toward h stand behind it and
               price carries on for an hour, on the other half nothing stands behind it and nothing follows.
      'brk':   four hours of flow toward h, then a 15-minute burst: toward h on half the days (and it carries on), against h on the other
               half (and it comes back)."""
    rng = np.random.default_rng(seed); nm = n_days * 389; nb = nm * 6
    sv = rng.normal(0, 10, nb).round(); k = np.full(nb, lam); extra = np.zeros(nb)
    for d in range(n_days if plant else 0):
        if rng.random() >= 0.5:
            continue
        b0 = (d * 389 + int(rng.integers(270, 300))) * 6; h = rng.choice([-1.0, 1.0]); b4, b30 = slice(b0 - 1440, b0), slice(b0 - 180, b0)
        if plant == 'ratio':
            sv[b4] -= h * 1.6; k[b4] = np.where(np.sign(sv[b4]) == h, 1.5 * lam, lam); extra[b0:b0 + 90] += h * 0.12
        elif plant == 'stack':
            if rng.random() < 0.5:
                sv[b4] += h * 1.0; extra[b0:b0 + 360] += h * 0.05
            k[b30] = np.where(np.sign(sv[b30]) == h, 2 * lam, lam)
        elif plant == 'brk':
            sv[b4] += h * 1.0; b = h if rng.random() < 0.5 else -h
            extra[b0:b0 + 90] += b * 0.12; extra[b0 + 90:b0 + 450] += h * 0.05
    dp = k * sv + rng.normal(0, 0.15, nb) + extra
    M = EA.side_agg(pd.DataFrame({'b': np.arange(nb), 'close': 20000.0 + np.cumsum(dp), 'vol': np.abs(sv) + 4, 'sv': sv}))
    return W.bars_from(dp.reshape(nm, 6).sum(1), n_days, seed=seed).assign(**{c: M[c].to_numpy() for c in EA.SUMS})


def sprep(B):
    R = ratio_readings(B)
    return R, break_table(B, R, Q.triggers(B), with_outcome=True), EA.with_rides(B, stack_events(B, R))


def selftest():
    B = rsynth(40, 1); R = ratio_readings(B); i = 39 * 389 + 330; ns = R.ns.to_numpy()
    M = (ns > ns[i] - 240 * NS_MIN) & (ns <= ns[i]); D = (R.trade_date == R.trade_date.iloc[i]).to_numpy() & (ns <= ns[i])
    S = lambda c, m: float(R[c][m].sum())                                              # noqa: E731
    er = lambda m: float(np.log((S('upm', m) / S('askv', m)) / (S('dnm', m) / S('bidv', m))))   # noqa: E731
    r = R.iloc[i]
    assert abs(r.ER240 - er(M)) < 1e-9 and abs(r.ERS - er(D)) < 1e-9 and M.sum() == 240
    assert abs(r.MV240 - np.log(S('upm', M) / S('dnm', M))) < 1e-9 and abs(r.ER240 - (r.MV240 - r.FL240)) < 1e-12
    assert abs(r.FL240 - np.log((1 + r.CD240) / (1 - r.CD240))) < 1e-9
    trig = Q.triggers(B); X15, X293 = read_at(R, trig, 15), C.break_table(R, trig); cols = [c for c in X293.columns if c[:4] != 'one_']
    assert len(trig) > 20 and np.allclose(X15[cols].drop(columns=['part', 'origin', 'trade_date']).to_numpy(float), X293[cols].drop(columns=['part', 'origin', 'trade_date']).to_numpy(float), equal_nan=True)
    assert all((X15['one_' + k].astype(bool) == X293['one_' + k].astype(bool)).all() for k in C.KEYS)
    X30 = read_at(R, trig, 30); n0 = int(np.flatnonzero(X30.ri.to_numpy() >= 0)[0])
    assert ns[X30.ri.iloc[n0]] == trig.ns.iloc[n0] - 30 * NS_MIN and X30.ER240.iloc[n0] == R.ER240.iloc[X30.ri.iloc[n0]]
    print('S1 the ratio and its halves exact against a brute-force recount (240 minutes; trade date so far); ER = MV - FL; FL is row 293 total in log form; read 15 min before = row 293 table exactly; read 30 min before lands on the right bar')
    B2 = B.copy(); late = B2.ns > ns[i]
    B2.loc[late, EA.SUMS] *= 3; B2.loc[late, 'upm'] += 5; B2.loc[late, ['open', 'high', 'low', 'close']] += 30
    R2 = ratio_readings(B2)
    assert np.allclose(R[EXTRA].iloc[:i + 1].to_numpy(float), R2[EXTRA].iloc[:i + 1].to_numpy(float), equal_nan=True) and (R.qs.iloc[:i + 1] == R2.qs.iloc[:i + 1]).all()
    print('S2 causal ok')
    R, X, T = sprep(rsynth(260, 2))
    Z, up, sd = sided(X, 'ER240'); se = np.sqrt(0.25 / (sd == 1).sum() + 0.25 / (sd == -1).sum())
    A, O = T[T.arm == 'WITH'], T[T.arm != 'WITH']; Wb, Ab = brk_arms(X)
    sdiff = lambda a, o: np.sqrt(a.ride_a.var() / len(a) + o.ride_a.var() / len(o))      # noqa: E731
    print('S3 null: ratio side vs break %+.3f (n %d, se %.3f); stacked ride %+.3f (n %d) vs the rest %+.3f (n %d); breaks with %+.3f (n %d) vs against %+.3f (n %d)' % (
        assoc(up, sd), len(Z), se, A.ride_a.mean(), len(A), O.ride_a.mean(), len(O), Wb.ride_a.mean(), len(Wb), Ab.ride_a.mean(), len(Ab)))
    assert len(Z) >= 40 and abs(assoc(up, sd)) < 3.5 * se and len(A) >= 15 and abs(A.ride_a.mean() - O.ride_a.mean()) < 3.5 * sdiff(A, O)
    assert min(len(Wb), len(Ab)) >= 40 and abs(Wb.ride_a.mean() - Ab.ride_a.mean()) < 3.5 * sdiff(Wb, Ab)
    R, X, T = sprep(rsynth(260, 3, plant='ratio'))
    Z, up, sd = sided(X, 'ER240'); pv = assoc_boot(up, sd, Z.trade_date, n=2000)[0]; cdc = cell(X, 'CD240')
    print('S4a planted ratio (cheap side, price flat, total the other way, then a burst toward the cheap side): ratio %+.3f (n %d, p %.4f), matched %.3f; the total under the same rule %+.3f' % (
        assoc(up, sd), len(Z), pv, (sd == Z.s).mean(), cdc[2]))
    assert assoc(up, sd) > 0.5 and pv < 0.01 and cdc[2] < 0
    R, X, T = sprep(rsynth(260, 4, plant='stack'))
    A, O = T[T.arm == 'WITH'], T[T.arm != 'WITH']; dd, dm = diff_boot(A, O)
    print('S4b planted stack (a 30-minute ratio extreme carries on only with four hours of flow behind it): stacked %+.3f (n %d), the rest %+.3f (n %d), lift 90%% [%+.3f, %+.3f]' % (
        A.ride_a.mean(), len(A), O.ride_a.mean(), len(O), np.percentile(dd, 5), np.percentile(dd, 95)))
    assert len(A) >= 20 and A.ride_a.mean() - O.ride_a.mean() > 0.2 and np.percentile(dd, 5) > 0 and np.percentile(dm, 5) > 0
    R, X, T = sprep(rsynth(260, 5, plant='brk'))
    Wb, Ab = brk_arms(X); dd, dm = diff_boot(Wb, Ab)
    print('S4c planted break trade (bursts with the four-hour flow carry on, bursts against it come back): with %+.3f (n %d), against %+.3f (n %d), p %.4f' % (
        Wb.ride_a.mean(), len(Wb), Ab.ride_a.mean(), len(Ab), max(EA.two_sided(dd), EA.two_sided(dm))))
    assert Wb.ride_a.mean() - Ab.ride_a.mean() > 0.5 and max(EA.two_sided(dd), EA.two_sided(dm)) < 0.01
    rng = np.random.default_rng(6); n = 3000; dts = pd.bdate_range('2020-01-01', periods=n)
    side = np.where(rng.random(n) < 0.67, -1, 1); up0 = (rng.random(n) < 0.33).astype(float)             # unrelated, but both lopsided toward 'down'
    up1 = np.where(rng.random(n) < 0.3, (side == 1).astype(float), up0)                                    # 30% of breaks follow the reading
    p0, p1 = assoc_boot(up0, side, dts, n=2000)[0], assoc_boot(up1, side, dts, n=2000)[0]
    print('S5 base rates: an unrelated reading "matches" %.3f of lopsided breaks yet its association is %+.3f (p %.3f); a real link reads %+.3f (p %.4f)' % (
        (side == np.where(up0 == 1, 1, -1)).mean(), assoc(up0, side), p0, assoc(up1, side), p1))
    assert (side == np.where(up0 == 1, 1, -1)).mean() > 0.53 and abs(assoc(up0, side)) < 0.06 and p0 > 0.05 and assoc(up1, side) > 0.2 and p1 < 0.01
    print('selftest: 5/5 pass')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('stage', choices=['selftest', 'count', 'run'])
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    {'selftest': selftest, 'count': count_stage, 'run': main_run}[a.stage]()


if __name__ == '__main__':
    main()
