"""Register row 366 (family tpo_value_edge_20261207, its counted tests 4 and 5; plan docs/TPO_VALUE_EDGE_PREREG_20261207.md section 12). The user, 2026-12-07:
"sometimes it comes back once, twice, three times, and if you're not getting in on the first time, but you're waiting for a second or the third time ... if volume
is disappearing on one side versus the other, or there's some elements there at the tick level ... that would allow us to gain conviction".

A TEST of a floor (long frame; a ceiling is the mirror): price trades under a KNOWN EDGE from inside its range and a bar closes back above it within 30 minutes
(row 363 / 364's reclaimed poke). Four kinds of edge, each known before it is used: V5 the 5-session value range (row 364), S2 yesterday's value area, S1 the
overnight range (tests 09:30-09:59), S3 the first-hour range (tests from 10:30) (row 363's references). Tests of one edge are numbered through the day; a new test needs price to have moved AWAY from the edge by SEP
of ADR20 since the previous test ended (else it is the same visit); the sequence ends at a poke that is not reclaimed in time (the edge gave way).
Entry: the open of the bar after the reclaim. FLOW (tick store, aggressor side): over the APPROACH AND THE VISIT (from APPROACH minutes before the poke bar, not
earlier than the previous test's entry, up to this entry) the ATTACKERS' share of the aggressive volume (sells at a floor, buys at a ceiling). DRIED UP = a CLEAR drop in
that share against the previous test of the same edge: the change sits in the bottom third of the changes seen on EARLIER dates (at least MIN_PRIOR of them;
no fixed cutoff, hr-003; nothing from the same or a later date, hr-020). CLEAR RISE = the top third. The same entry bar and side reached through two kinds of edge counts once (V5, S2, S1, S3 order).
Outcome (first screen, no trade management): which comes first from the entry, DSH of ADR20 with the defenders or DSH against (same bar = against), else the
15:59 open; one contract, costs taken. Baseline: the same entry taken the other way.
T1 (the user's rule): later tests (2nd on) whose attack share dried up. T2 (does the tick reading sort): dried-up later tests minus clear-rise later tests.
Stages: selftest | count | flow (OUTCOME-BLIND: ticks up to each entry only) | power | null <lo> <hi> | dryrun | run (logs ONE look first, hr-023) | audit.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/edge_retest.py <stage>"""
import json
import os
import sys
import tempfile

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import tpo_value_edge as TV  # noqa: E402
import tpo_value_edge_managed as M  # noqa: E402  (dist(), _fine(): the exact random walk)

FB, GS, L, V = TV.FB, TV.GS, TV.L, TV.V
OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'edge_retest')
TICKS = os.path.join(V.ROOT, 'scratch', 'stat_model', 'ticks', 'NQ')
SEPS, SEP, DSH, ALPHA, FAMILY_TESTS, APPROACH, KINDS, MIN_PRIOR = (0.0, 0.03, 0.05, 0.10), 0.10, 0.15, 0.10, 5, 5, ('V5', 'S2', 'S1', 'S3'), 200
NAME = {('V5', 1): 'the 5-day value floor', ('V5', -1): 'the 5-day value ceiling', ('S2', 1): "yesterday's value floor", ('S2', -1): "yesterday's value ceiling",
        ('S1', 1): 'the overnight low', ('S1', -1): 'the overnight high', ('S3', 1): 'the first-hour low', ('S3', -1): 'the first-hour high'}   # plain names (pictures, the live watch flag)
usd = lambda v: round(float(v) * FB.ADR_NOW * 2, 2)


def tests(et, O, H, Lo, C, level, far, t0, t1, sep):
    """Pure, long frame, one session's cash bars. Returns [(n, k, j, away)]: test number, poke bar, reclaim bar, and how far (ticks) price got from the edge
    between the previous visit's end and this poke (None for the first). Entry would be the open of bar j + 1."""
    n_, out, k, last, num = len(et), [], 0, None, 0
    while k < n_:
        ref = C[k - 1] if k > 0 else O[0]
        if Lo[k] < level and level <= ref <= far and t0 <= et[k] <= t1:
            j = k
            while j < n_ and et[j] - et[k] <= FB.RECLAIM and not C[j] > level:
                j += 1
            if not (j < n_ and et[j] - et[k] <= FB.RECLAIM):
                break                                                              # not reclaimed in time: the edge gave way, the sequence ends
            away = None if last is None else int(H[last:k].max()) - level
            if last is None or away >= sep:
                num += 1; out.append((num, k, j, away))
            last = j; k = j + 1; continue
        k += 1
    return out


def _tests_second(et, o, h, l, c, level, far, t0, t1, sep, floor):
    """Second method on REAL prices, the two sides written out. Returns [(n, k, j)]."""
    out, num, last, k, n_ = [], 0, None, 0, len(et)
    while k < n_:
        ref = c[k - 1] if k > 0 else o[0]; poke = (l[k] < level and level <= ref <= far) if floor else (h[k] > level and far <= ref <= level)
        if poke and t0 <= et[k] <= t1:
            j = None
            for q in range(k, n_):
                if et[q] - et[k] > FB.RECLAIM:
                    break
                if (c[q] > level) if floor else (c[q] < level):
                    j = q; break
            if j is None:
                break
            ext = None if last is None else (h[last:k].max() - level if floor else level - l[last:k].min())
            if last is None or ext >= sep:
                num += 1; out.append((num, k, j))
            last = j; k = j + 1; continue
        k += 1
    return out


def edge_list(D, R, T):
    """Per session: (kind, floor, ceiling, window, arm of the floor, arm of the ceiling) in ticks, each known before the session's cash open (S3: by 10:30)."""
    E5 = TV.edges_for(D.vah, D.val, D.high, D.low, TV.MAIN); ok = set(T.index[T.usable & T.adr.notna()]); out = []
    for r, e in zip(D.itertuples(), E5):
        L_ = []
        if e is not None and e['ceil'] > e['flr']:
            L_.append(('V5', int(e['flr']), int(e['ceil']), (TV.T0, TV.T1), TV.arm_of(e['dn_k'], e['dn_age']), TV.arm_of(e['up_k'], e['up_age'])))
        ref = R.get(r.trade_date) if r.trade_date in ok else None
        for kind in ('S2', 'S1', 'S3'):
            x = None if ref is None else FB.edges(kind, ref)
            if x is not None and int(x[1]) > int(x[0]):
                L_.append((kind, int(x[0]), int(x[1]), FB.WIN[kind], '', ''))
        out.append(L_)
    return out


def find_all(Z, D, R, T, sep_share=SEP, check=True):
    """OUTCOME-BLIND: every numbered test of every known edge whose entry comes by 15:30. With `check`, each edge-day's sequence is rebuilt by the second method."""
    fr = FB.frames(Z); et_all = Z.et.to_numpy(); o, h, l, c = (Z[x].to_numpy() for x in ('open', 'high', 'low', 'close')); rows, bad, n = [], 0, 0
    for r, L_ in zip(D.itertuples(), edge_list(D, R, T)):
        et = et_all[r.i0:r.i1]; sl = slice(r.i0, r.i1)
        for kind, flr, ceil, (t0, t1), arm_f, arm_c in L_:
            for f, level, far, arm in ((1, flr, ceil, arm_f), (-1, -ceil, -flr, arm_c)):
                O, H, Lo, C = (x[sl] for x in fr[f]); ts = tests(et, O, H, Lo, C, level, far, t0, t1, sep_share * r.adr); prev = None
                if check:
                    n += 1; bad += [t[:3] for t in ts] != _tests_second(et, o[sl], h[sl], l[sl], c[sl], f * level, f * far, t0, t1, sep_share * r.adr, f == 1)
                for num, k, j, away in ts:
                    if j + 1 >= len(et) or et[j + 1] > FB.LAST_ENTRY:
                        break
                    rows.append(dict(kind=kind, f=f, trade_date=r.trade_date, arm=arm, adr=r.adr, level=level, num=num, ik=r.i0 + k, ij=r.i0 + j, ie=r.i0 + j + 1, et_k=int(et[k]), et_e=int(et[j + 1]),
                                     prev_et_e=np.nan if prev is None else float(et[prev + 1]), away_adr=np.nan if away is None else away / r.adr))
                    prev = j
    assert bad == 0, f'second method: {bad} of {n} edge-days differ'
    X = pd.DataFrame(rows); X.attrs['edge_days_checked'] = n
    return X


def uniq(Y):
    """One entry bar and side counts once (V5, S2, S1, S3 order)."""
    return Y.assign(_p=Y.kind.map({k: i for i, k in enumerate(KINDS)})).sort_values(['trade_date', 'f', 'ie', '_p'], kind='stable').drop_duplicates(['trade_date', 'f', 'ie']).drop(columns='_p')


# ---------------------------------------------------------------- the tick reading (outcome-blind)
def us_of(trade_date, et_min):
    return int(pd.Timestamp(trade_date).tz_localize('America/New_York').value // 1000) + int(et_min) * 60_000_000


def flow_of(ts_us, size, side, t0, t1, f):
    """Pure. Aggressor contracts inside [t0, t1): (attack, defend). Attack = the side pushing through the edge: sells at a floor (f = 1), buys at a ceiling."""
    a, b = np.searchsorted(ts_us, [t0, t1]); sz, sd = size[a:b], side[a:b]
    return int(sz[sd == -f].sum()), int(sz[sd == f].sum())


def flow_second(T, t0, t1, f):
    W = T[(T.ts_us >= t0) & (T.ts_us < t1)]; g = W.groupby('side')['size'].sum()
    return int(g.get(-f, 0)), int(g.get(f, 0))


def add_flow(Z, X):
    """Reads each test day's tick file once, never past a test's entry. `aligned`: the ticks of the poke minute span the bar's own high-low range."""
    hi, lo = Z.high.to_numpy(), Z.low.to_numpy(); X = X.reset_index(drop=True); N = len(X); A, B, A0, B0, A1, B1 = (np.zeros(N, np.int64) for _ in range(6)); ok, mins, bad2 = np.zeros(N, bool), np.zeros(N), 0
    day = pd.to_datetime(X.trade_date).dt.strftime('%Y-%m-%d').to_numpy(); f_, k_, e_, p_, ik_ = X.f.to_numpy(), X.et_k.to_numpy(), X.et_e.to_numpy(), X.prev_et_e.to_numpy(), X.ik.to_numpy()
    for d in np.unique(day):
        assert d <= TV.HI, d; p = os.path.join(TICKS, d + '.parquet'); idx = np.flatnonzero(day == d)
        if not os.path.exists(p):
            continue
        T = pd.read_parquet(p, columns=['ts_us', 'price', 'size', 'side']).sort_values('ts_us', kind='stable'); ts, px, sz, sd = (T[c].to_numpy() for c in ('ts_us', 'price', 'size', 'side'))
        for i in idx:
            m0 = k_[i] - APPROACH if np.isnan(p_[i]) else max(k_[i] - APPROACH, p_[i]); t0, tk, t1 = us_of(d, m0), us_of(d, k_[i]), us_of(d, e_[i]); f = int(f_[i]); mins[i] = e_[i] - m0
            A[i], B[i] = flow_of(ts, sz, sd, t0, t1, f); A0[i], B0[i] = flow_of(ts, sz, sd, tk, t1, f); A1[i], B1[i] = flow_of(ts, sz, sd, t0, tk, f); a, b = np.searchsorted(ts, [tk, tk + 60_000_000])
            ok[i] = b > a and int(round((px[a:b].max() - px[a:b].min()) * 4)) == int(hi[ik_[i]] - lo[ik_[i]]); bad2 += (A[i], B[i]) != flow_second(T, t0, t1, f); bad2 += (A0[i], B0[i]) != flow_second(T, tk, t1, f); bad2 += (A1[i], B1[i]) != flow_second(T, t0, tk, f)
    assert bad2 == 0, bad2
    X['att'], X['dfd'], X['aligned'], X['win_min'] = A, B, ok, mins; X['a'] = np.where(ok & (A + B > 0), A / np.maximum(A + B, 1), np.nan)
    X['a_visit'] = np.where(ok & (A0 + B0 > 0), A0 / np.maximum(A0 + B0, 1), np.nan); X['a_app'] = np.where(ok & (A1 + B1 > 0), A1 / np.maximum(A1 + B1, 1), np.nan);   # a_app: the approach only, before the poke bar (review J229)
    X['rate'] = np.where(ok, A / np.maximum(mins, 1), np.nan)
    return with_prev(X)


def thirds(dates, chg, min_prior=MIN_PRIOR):
    """Pure, causal. For each change: -1 if it is at or under the lower-third cut of the changes on EARLIER dates, +1 if at or over the upper-third cut, 0 between,
    NaN when the change is missing or fewer than min_prior earlier changes exist. `dates` sortable; ties in date never see each other."""
    dates, chg = np.asarray(dates), np.asarray(chg, float); out = np.full(len(chg), np.nan); order = np.argsort(dates, kind='stable'); seen = []; i = 0
    while i < len(order):
        j = i
        while j < len(order) and dates[order[j]] == dates[order[i]]:
            j += 1
        today = order[i:j]
        if len(seen) >= min_prior:
            lo, hi = np.quantile(seen, [1 / 3, 2 / 3])
            for k in today:
                if np.isfinite(chg[k]):
                    out[k] = -1.0 if chg[k] <= lo else (1.0 if chg[k] >= hi else 0.0)
        seen.extend(float(chg[k]) for k in today if np.isfinite(chg[k])); i = j
    return out


def with_prev(X):
    """Each reading against the previous test of the SAME edge that day. `third`: -1 DRIED UP (a clear drop of the attack share), +1 a clear rise, 0 between."""
    g = X.sort_values('num', kind='stable').groupby(['trade_date', 'f', 'kind'])
    for col, name in (('a', 'smaller'), ('a_visit', 'smaller_visit'), ('a_app', 'smaller_app'), ('rate', 'rate_fell')):
        X['prev_' + col] = g[col].shift(1); prev = X['prev_' + col]; X[name] = np.where(X[col].notna() & prev.notna(), (X[col] < prev).astype(float), np.nan)   # the assignment aligns on the index
    X['chg'] = X.a - X.prev_a; X['third'] = thirds(pd.to_datetime(X.trade_date).to_numpy(), np.where(X.num >= 2, X.chg, np.nan))
    return X


# ---------------------------------------------------------------- outcomes (read only after the look is logged)
def score(Z, X):
    fr, et, td = FB.frames(Z), Z.et.to_numpy(), Z.trade_date.to_numpy(); rows = []
    for r in X.itertuples():
        d = M.dist('adr', DSH, r.adr); res = dict(d=d)
        for name, f in (('', r.f), ('m_', -r.f)):
            O, H, Lo, C = fr[f]; e = int(O[r.ie]); px, why, q = GS._exit(O, H, Lo, C, et, td, r.ie, e - d, e + d); res.update({name + 'pnl': int(px - e), name + 'why': why, name + 'q': int(q)})
        rows.append(res)
    Y = pd.concat([X.reset_index(drop=True), pd.DataFrame(rows)], axis=1); Y['gross'], Y['m_gross'] = Y.pnl / Y.adr, Y.m_pnl / Y.adr
    return Y


def _exit_second(o, h, l, c, et, td, i, d, long):
    """Second method on REAL prices, the two sides written out. Returns (signed result in ticks, why)."""
    e = int(o[i]); q = i
    while q < len(o) and td[q] == td[i]:
        if et[q] >= GS.EXIT_ET:
            return (int(o[q]) - e) * (1 if long else -1), 'time'
        if long:
            if q > i and o[q] <= e - d:
                return int(o[q]) - e, 'stop'
            if l[q] <= e - d:
                return -d, 'stop'
            if h[q] >= e + d:
                return d, 'target'
        else:
            if q > i and o[q] >= e + d:
                return e - int(o[q]), 'stop'
            if h[q] >= e + d:
                return -d, 'stop'
            if l[q] <= e - d:
                return d, 'target'
        q += 1
    return (int(c[q - 1]) - e) * (1 if long else -1), 'time'


def audit_frame(Z, Y):
    o, h, l, c, et, td = (Z[x].to_numpy() for x in ('open', 'high', 'low', 'close', 'et', 'trade_date')); bad = 0
    for r in Y.itertuples():
        bad += _exit_second(o, h, l, c, et, td, r.ie, r.d, r.f == 1) != (r.pnl, r.why); bad += _exit_second(o, h, l, c, et, td, r.ie, r.d, r.f != 1) != (r.m_pnl, r.m_why)
    return bad, 2 * len(Y)


# ---------------------------------------------------------------- statistics
def desc(Y):
    if len(Y) < 20:
        return dict(n=len(Y), note='under 20: not described')
    net = Y.gross.to_numpy() - FB.COST_NOW
    return dict(n=len(Y), days=int(Y.trade_date.nunique()), held=round(float((Y.why == 'target').mean()), 3), broke=round(float((Y.why == 'stop').mean()), 3), usd=usd(net.mean()),
                win_usd=usd(net[net > 0].mean()) if (net > 0).any() else None, loss_usd=usd(net[net <= 0].mean()) if (net <= 0).any() else None, other_way_usd=usd((Y.m_gross - FB.COST_NOW).mean()))


def groups(Y):
    Lt = uniq(Y[(Y.num >= 2) & Y.third.notna()]); T1, T0 = Lt[Lt.third == -1], Lt[Lt.third == 1]; d = pd.to_datetime(T1.trade_date).dt.strftime('%Y-%m-%d'); F = uniq(Y[Y.num == 1]); La = uniq(Y[Y.num >= 2])
    G = {'test 1': F, 'test 2': uniq(Y[Y.num == 2]), 'test 3': uniq(Y[Y.num == 3]), 'test 4+': uniq(Y[Y.num >= 4]), 'later, all': La, 'later, dried up (T1)': T1, 'later, in between': Lt[Lt.third == 0], 'later, clear rise': T0,
         'later, share smaller than last time (any size)': La[La.smaller == 1], 'later, share not smaller': La[La.smaller == 0],
         'later, defenders the aggressors': La[La.a < 0.5], 'later, attackers the aggressors': La[La.a >= 0.5], 'first, defenders the aggressors': F[F.a < 0.5], 'first, attackers the aggressors': F[F.a >= 0.5],
         'later, visit-only share smaller': La[La.smaller_visit == 1], 'later, visit-only share not': La[La.smaller_visit == 0], 'later, approach-only share smaller': La[La.smaller_app == 1], 'later, approach-only share not': La[La.smaller_app == 0], 'later, attack volume a minute fell': La[La.rate_fell == 1], 'later, attack volume a minute did not': La[La.rate_fell == 0],
         'T1 floor longs': T1[T1.f == 1], 'T1 ceiling shorts': T1[T1.f == -1], 'third or later, dried up': T1[T1.num >= 3]}
    G.update({f'T1 at {k}': T1[T1.kind == k] for k in KINDS}); G.update({f'T1 {e[0]}': T1[((d >= e[1]) & (d <= e[2])).to_numpy()] for e in FB.ERAS})
    return G, T1, T0


def stats(Y):
    G, T1, T0 = groups(Y); r = L.summary(T1.gross.to_numpy(), np.full(len(T1), FB.COST_NOW), T1.trade_date.to_numpy(), TV.HALF, (), T1.adr.to_numpy(), None)
    ex = L.diff_boot(T1.gross.to_numpy(), T1.trade_date.to_numpy(), T1.m_gross.to_numpy(), T1.trade_date.to_numpy()); df = L.diff_boot(T1.gross.to_numpy(), T1.trade_date.to_numpy(), T0.gross.to_numpy(), T0.trade_date.to_numpy())
    net = np.sort(T1.gross.to_numpy() - FB.COST_NOW); halves = [None if x is None else float(x) for x in r['halves']]; both = all(x is not None and x > 0 for x in halves)
    p1, h1 = float(r['p_one']), min(1.0, FAMILY_TESTS * float(r['p_one'])); base = r['mean'] > 0 and ex[2] > 0 and both
    v1 = 'SHOWN' if base and h1 <= ALPHA and ex[0] <= ALPHA else ('LEAN' if base and p1 <= ALPHA and ex[0] <= ALPHA else 'NOT SHOWN')   # LEAN = the plan's wording (12.5): the same conditions with the raw p
    p2, h2 = float(df[0]), min(1.0, FAMILY_TESTS * float(df[0])); v2 = 'SHOWN' if df[2] > 0 and h2 <= ALPHA else ('LEAN' if df[2] > 0 and p2 <= ALPHA else 'NOT SHOWN')
    return dict(T1=dict(verdict=v1, n=len(T1), days=int(T1.trade_date.nunique()), net_adr=round(float(r['mean']), 4), usd=usd(r['mean']), p=round(p1, 4), family_p=round(h1, 4), ci90_usd=[usd(x) for x in r['ci90']],
                        halves=[None if x is None else round(x, 4) for x in halves], other_way_gap_usd=usd(ex[2]), other_way_gap_p=round(float(ex[0]), 4), without_best10_usd=usd(net[:-10].mean()) if len(net) > 30 else None),
                T2=dict(verdict=v2, n_dried=len(T1), n_rise=len(T0), diff_usd=usd(df[2]), p=round(p2, 4), family_p=round(h2, 4), ci90_usd=[usd(x) for x in df[1]]),
                described={k: desc(v) for k, v in G.items()})


def show(res):
    for t in ('T1', 'T2'):
        print(t, json.dumps(res[t]))
    for k, v in res['described'].items():
        print(f'  {k}:', json.dumps(v))


# ---------------------------------------------------------------- stages
def _load():
    B, Vv = TV.load_all(); Z = GS.cash(B, Vv); T = L.sessions(B, mask=(B.et >= FB.C0) & (B.et <= FB.C1), min_bars=300); D = TV.day_table(Z, T); R = FB.refs(B, Z, T)
    assert pd.Timestamp(D.trade_date.max()) <= pd.Timestamp(TV.HI)
    return Z, D, R, T


def count():
    os.makedirs(OUT, exist_ok=True); Z, D, R, T = _load(); out = {}
    for sep in SEPS:
        X = find_all(Z, D, R, T, sep, check=sep == SEP); res = {}
        for k in KINDS + ('all, one entry bar once',):
            Y = uniq(X[X.num >= 2]) if k.startswith('all') else X[X.kind == k]; Lt = Y[Y.num >= 2]; res[k] = dict(tests=len(Y), later=len(Lt), later_days=int(Lt.trade_date.nunique()), gap_min_median=float((Lt.et_k - Lt.prev_et_e).median()) if len(Lt) else None)
        out[f'sep_{sep}'] = res; print(f'sep {sep}', json.dumps(res), flush=True)
    json.dump(out, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1)


def flow():
    os.makedirs(OUT, exist_ok=True); Z, D, R, T = _load(); X0 = find_all(Z, D, R, T); n_chk = X0.attrs['edge_days_checked']; X = add_flow(Z, X0); X.to_parquet(os.path.join(OUT, 'tests_flow.parquet'))
    ns_ok = np.mean([us_of(r.trade_date, r.et_k) == int(Z.ns.to_numpy()[r.ik]) // 1000 for r in X.head(400).itertuples()]); Lt = X[X.num >= 2]
    print('tests', len(X), '| edge-days rebuilt by the second method', n_chk, 'mismatches 0 | aligned', round(float(X.aligned.mean()), 4), '| bar clock = tick clock on', round(float(ns_ok), 4))
    print('attack share median', round(float(X.a.median()), 4), '| window minutes median', float(X.win_min.median()), '| contracts in a window: median', float((X.att + X.dfd).median()), 'p10', float((X.att + X.dfd).quantile(0.1)),
          '| later tests whose share moved under 0.02:', round(float(((Lt.a - Lt.prev_a).abs() < 0.02).mean()), 3), '| change of the share, later tests: p33', round(float(Lt.chg.quantile(1 / 3)), 4), 'p67', round(float(Lt.chg.quantile(2 / 3)), 4)); power(X)


def power(X=None):
    X = pd.read_parquet(os.path.join(OUT, 'tests_flow.parquet')) if X is None else X; Lt = uniq(X[(X.num >= 2) & X.third.notna()]); out = {}; z = 2.054 + 0.842          # one-sided 0.02 (0.10 / 5), 80% power
    G = [('later with a reading', Lt), ('dried up (T1)', Lt[Lt.third == -1]), ('clear rise', Lt[Lt.third == 1]), ('in between', Lt[Lt.third == 0]), ('later, no reading', uniq(X[(X.num >= 2) & X.third.isna()]))] + [(f'T1 at {k}', Lt[(Lt.third == -1) & (Lt.kind == k)]) for k in KINDS]
    for k, Y in G:
        n, days = len(Y), int(Y.trade_date.nunique()); se = 1 / np.sqrt(max(days, 1)); out[k] = dict(n=n, days=days, first_half=int((pd.to_datetime(Y.trade_date) < TV.HALF).sum()), y2023_25=int((pd.to_datetime(Y.trade_date) >= '2023-01-01').sum()),
                                                                                                   finds_hold_rate_from=round(0.5 + z * se / 2, 3), usd_at_that_rate=usd((2 * (0.5 + z * se / 2) - 1) * DSH - FB.COST_NOW))
        print(k, json.dumps(out[k]))
    a, b = out['dried up (T1)']['days'], out['clear rise']['days']; out['T2 finds a hold-rate gap from'] = round(z * np.sqrt(1 / max(a, 1) + 1 / max(b, 1)) / 2, 3); print('T2 finds a hold-rate gap from', out['T2 finds a hold-rate gap from'])
    json.dump(out, open(os.path.join(OUT, 'power.json'), 'w'), indent=1)


def _syn(seed):
    B = M._fine(seed); rng = np.random.default_rng(seed); Vv = pd.DataFrame({'ns': B.ns, 'vol': rng.integers(50, 500, len(B)).astype(float)}); Z = GS.cash(B, Vv)
    T = L.sessions(B, mask=(B.et >= FB.C0) & (B.et <= FB.C1), min_bars=300); D = TV.day_table(Z, T); X = find_all(Z, D, FB.refs(B, Z, T), T)
    for c in ('a', 'a_visit', 'a_app', 'rate'):
        X[c] = rng.uniform(0.3, 0.7, len(X))
    X['aligned'] = True
    return Z, with_prev(X)


def null(lo, hi):
    """No-skill check on exact random walks: every test number should read about zero before costs (the same-bar rule costs a little)."""
    YS, bad, n = [], 0, 0
    for seed in range(lo, hi):
        Z, X = _syn(seed); Y = score(Z, X); b, k = audit_frame(Z, Y); bad += b; n += k; Y['seed'] = seed; YS.append(Y)
    Y = pd.concat(YS, ignore_index=True); Y['R'] = Y.pnl / Y.d; print('seeds', hi - lo, 'tests', len(Y), '| second method: results rebuilt', n, 'mismatches', bad)
    for lab, m in (('test 1', Y.num == 1), ('test 2', Y.num == 2), ('test 3+', Y.num >= 3), ('later, dried up', (Y.num >= 2) & (Y.third == -1)), ('later, clear rise', (Y.num >= 2) & (Y.third == 1))) + tuple((f'later at {k}', (Y.num >= 2) & (Y.kind == k)) for k in KINDS):
        A = Y[m]; per = A.groupby('seed').R.mean(); print(f"{lab}: n {len(A)} | mean {A.R.mean():+.4f} of the distance (se over seeds {per.std(ddof=1) / np.sqrt(len(per)):.4f}) | held {np.mean(A.why == 'target'):.3f} broke {np.mean(A.why == 'stop'):.3f}")
    assert bad == 0


def dryrun():
    YS = []
    for seed in (900, 901, 902, 903):
        Z, X = _syn(seed); Y = score(Z, X); assert audit_frame(Z, Y)[0] == 0; Y['trade_date'] = Y.trade_date + pd.Timedelta(days=200 * (seed - 900)); YS.append(Y)
    res = stats(pd.concat(YS, ignore_index=True)); show(res); json.dumps(res); print('dryrun ok (made-up walks, made-up flow; nothing saved)')


def run():
    lk, fp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'tests_flow.parquet'); assert os.path.exists(fp), 'run the flow stage first'; assert not os.path.exists(os.path.join(OUT, 'result.json')), 'the look is spent'
    Z, D, R, T = _load(); X = pd.read_parquet(fp); assert pd.to_datetime(X.trade_date).max() <= pd.Timestamp(TV.HI)
    look = int(open(lk).read()) if os.path.exists(lk) else L.log_look(dict(family='tpo_value_edge_20261207', dataWindow=f'{TV.LO}..{TV.HI}', kind='EXPLORE', tests=2,
                           label="row 366: the user's later tests (2nd on) of a known edge with the attackers' share of aggressive volume drying up; T1 the rule, T2 does the tick reading sort",
                           script='scripts/edge_plan/edge_retest.py', prereg='docs/TPO_VALUE_EDGE_PREREG_20261207.md', claimSlug='edge_retest_flow_20261207', ref='register row 366',
                           notes="the family's counted tests 4 and 5 (x5 on both); first-passage 0.15 ADR20 each way; NQ only; ticks read only up to each entry"))
    if look is None:
        sys.exit('look not logged (the ledger keeps one row per ref), nothing read')
    open(lk, 'w').write(str(look)); print('look', look); Y = score(Z, X); Y.to_parquet(os.path.join(OUT, 'scored.parquet')); res = stats(Y); res['look'] = str(look)
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=str); show(res)


def audit():
    Z, D, R, T = _load(); Y = pd.read_parquet(os.path.join(OUT, 'scored.parquet')); bad, n = audit_frame(Z, Y); X2 = find_all(Z, D, R, T)
    same = len(X2) == len(Y) and (X2[['ik', 'ij', 'ie', 'num', 'f']].to_numpy() == Y[['ik', 'ij', 'ie', 'num', 'f']].to_numpy()).all() and (X2.kind.to_numpy() == Y.kind.to_numpy()).all()
    out = dict(results_rebuilt=n, mismatches=int(bad), tests_rebuilt=len(X2), tests_identical=bool(same)); json.dump(out, open(os.path.join(OUT, 'audit.json'), 'w'), indent=1); print(out); assert bad == 0 and same


def selftest():
    et = np.arange(570, 600); level, far = 100, 200; C = np.full(30, 110); Lo = np.full(30, 108); H = np.full(30, 112); O = np.full(30, 110)
    for k in (2, 6, 7, 15):                                                        # pokes at bars 2, 6, 7, 15, each reclaimed in its own bar
        Lo[k] = 98
    H[3:6] = 130; H[8:15] = 150                                                   # away 30 before the bar-6 poke, nothing new before bar 7, away 50 before bar 15
    assert [t[:3] for t in tests(et, O, H, Lo, C, level, far, 570, 900, 0)] == [(1, 2, 2), (2, 6, 6), (3, 7, 7), (4, 15, 15)]
    assert [t[:3] for t in tests(et, O, H, Lo, C, level, far, 570, 900, 25)] == [(1, 2, 2), (2, 6, 6), (3, 15, 15)], 'bar 7 is the same visit as bar 6'
    assert [t[:3] for t in tests(et, O, H, Lo, C, level, far, 570, 900, 40)] == [(1, 2, 2), (2, 15, 15)], 'bars 6 and 7 never left the edge by 40'
    C2 = C.copy(); C2[6:] = 95; Lo2 = Lo.copy(); Lo2[6:] = 90                     # the bar-6 poke is never reclaimed: the sequence ends there
    assert [t[:3] for t in tests(et, O, H, Lo2, C2, level, far, 570, 900, 0)] == [(1, 2, 2)]
    C3 = C.copy(); C3[2] = 99; C3[3] = 99; C3[4] = 105                            # a poke reclaimed two bars later
    assert tests(et, O, H, Lo, C3, level, far, 570, 900, 0)[0][:3] == (1, 2, 4)
    C4 = C.copy(); C4[1] = 250                                                    # the bar before closed beyond the far edge: not 'from inside', no test at bar 2
    assert [t[:3] for t in tests(et, O, H, Lo, C4, level, far, 570, 900, 0)][0] == (1, 6, 6)
    for sep in (0, 25, 40):                                                       # the written-out second method agrees, as a floor and (mirrored prices) as a ceiling
        for cc, ll in ((C, Lo), (C2, Lo2), (C3, Lo), (C4, Lo)):
            want = [t[:3] for t in tests(et, O, H, ll, cc, level, far, 570, 900, sep)]
            assert want == _tests_second(et, O, H, ll, cc, level, far, 570, 900, sep, True) == _tests_second(et, -O, -ll, -H, -cc, -level, -far, 570, 900, sep, False), sep
    th = thirds(np.array([1, 1, 2, 2, 3, 3, 3, 4]), np.array([-3.0, 3.0, -2.0, 2.0, -5.0, 0.0, np.nan, 9.0]), min_prior=4)
    assert np.isnan(th[:4]).all() and th[4] == -1 and th[5] == 0 and np.isnan(th[6]) and th[7] == 1, 'no cut before 4 earlier changes; day 3 is judged on days 1-2 only; a missing change has no label'
    assert np.isnan(thirds(np.array([1, 1, 1, 1, 1]), np.array([1.0, 2, 3, 4, 5]), min_prior=4)).all(), 'changes of the same date never judge each other'
    U = uniq(pd.DataFrame({'kind': ['S3', 'V5', 'S2'], 'f': [1, 1, 1], 'trade_date': ['d', 'd', 'd'], 'ie': [5, 5, 9]})); assert U.kind.tolist() == ['V5', 'S2']
    ts = np.array([10, 20, 30, 40, 50, 60]); sz = np.array([1, 2, 3, 4, 5, 6]); sd = np.array([-1, 1, -1, 0, 1, -1]); T = pd.DataFrame({'ts_us': ts, 'size': sz, 'side': sd})
    assert flow_of(ts, sz, sd, 20, 60, 1) == (3, 7) == flow_second(T, 20, 60, 1), 'floor: attack = sells (3), defend = buys (2 + 5); the end is excluded; side 0 is ignored'
    assert flow_of(ts, sz, sd, 10, 61, -1) == (7, 10) == flow_second(T, 10, 61, -1), 'ceiling: attack = buys'
    assert us_of('2020-01-15', 570) == int(pd.Timestamp('2020-01-15 14:30', tz='UTC').value // 1000) and us_of('2020-07-15', 570) == int(pd.Timestamp('2020-07-15 13:30', tz='UTC').value // 1000)
    td = np.zeros(8, int); et2 = np.array([600, 601, 602, 603, 604, 605, 958, 959]); o = np.array([100, 100, 100, 100, 100, 100, 100, 104]); h = o + 2; l = o - 2; c = o.copy()
    assert _exit_second(o, h, l, c, et2, td, 0, 10, True) == (4, 'time') and _exit_second(o, h, l, c, et2, td, 0, 10, False) == (-4, 'time')
    h2 = h.copy(); h2[2] = 111; l2 = l.copy(); l2[2] = 89                         # one bar touches both: against, for either side
    assert _exit_second(o, h2, l2, c, et2, td, 0, 10, True) == (-10, 'stop') and _exit_second(o, h2, l2, c, et2, td, 0, 10, False) == (-10, 'stop')
    h3 = h.copy(); h3[3] = 110                                                    # +10 reached: the long's target, the short's stop
    assert _exit_second(o, h3, l, c, et2, td, 0, 10, True) == (10, 'target') and _exit_second(o, h3, l, c, et2, td, 0, 10, False) == (-10, 'stop')
    o4 = o.copy(); o4[4] = 85; l4 = l.copy(); l4[4] = 83; h4 = h.copy(); h4[4] = 87   # a gap through the long's stop fills at the open; the short's target fills at its price
    assert _exit_second(o4, h4, l4, c, et2, td, 0, 10, True) == (-15, 'stop') and _exit_second(o4, h4, l4, c, et2, td, 0, 10, False) == (10, 'target')
    for long in (True, False):                                                    # the house walker on the mirrored frame agrees with the written-out one
        s = 1 if long else -1
        for oo, hh, ll in ((o, h, l), (o, h2, l2), (o, h3, l), (o4, h4, l4)):
            fo, fh, fl, fc = (oo, hh, ll, c) if long else (-oo, -ll, -hh, -c); e = int(fo[0]); px, why, q = GS._exit(fo, fh, fl, fc, et2, td, 0, e - 10, e + 10)
            assert (int(px - e), why) == _exit_second(oo, hh, ll, c, et2, td, 0, 10, long), (long, why)
    print('selftest: 50 cases pass')


if __name__ == '__main__':
    st = {'selftest': selftest, 'count': count, 'flow': flow, 'power': power, 'dryrun': dryrun, 'run': run, 'audit': audit}
    null(int(sys.argv[2]), int(sys.argv[3])) if sys.argv[1] == 'null' else st[sys.argv[1]]()
