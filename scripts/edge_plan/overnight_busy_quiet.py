"""Row 321 (docs/OVERNIGHT_BUSY_QUIET_PREREG_20261205.md): the overnight continuation ideas split by BUSY vs QUIET volume, and the trade shapes not tried before.
User 2026-12-05 about 18:27: "we need to test the right shape for it and differentiate busy volume vs not".

Events are NOT rebuilt: the event rows of looks 896 (good list), 920 (good list round 2, batch C) and 841 (quiet wake-up) are loaded from their saved tables,
event columns only (cell, ns, trade_date, adr, s); the outcome columns of those tables are never read. NQ is counted, ES gives the sign check.
  BREAK = prior-day high / low touched overnight, traded WITH the break      FLUSH  = Globex flush continuation
  MOPEN = monthly open touched overnight, traded with the break (NQ only)     WAKE   = quiet wake-up bursts outside cash hours
  NAMED = those four together                                                LEVELS = all eight overnight level cells, traded with the break
Busy reading (causal, no price): the volume of the 30 clock minutes ending at the trigger bar's close, ranked against the same clock window of the prior 60
traded, non-thin sessions (at least 30). BUSY = rank >= hi, QUIET = rank <= lo; lo / hi are fixed from counts by `describe`, before any outcome.
Stages: selftest | describe (counts only) | audit (ranks recounted by plain loops, no outcome) | screen (logs its look first) | recount (trades by plain loops).
"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import opening_half_hour_sealed as S  # noqa: E402
import opening_half_hour_vault as V  # noqa: E402

sys.path.insert(0, os.path.join(V.ROOT, 'scripts', 'quant'))
import validate as VAL  # noqa: E402

Q, DA, NS, NAN, BIG = V.Q, V.DA, V.NS, float('nan'), 10**9
FAMILY = CLAIM = 'overnight_busy_quiet_20261205'; PREREG = 'docs/OVERNIGHT_BUSY_QUIET_PREREG_20261205.md'; OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'overnight_busy_quiet')
WINDOW = V.WINDOWS['calib']; HALF, LATE, ADR_CAL, ADR_NOW = V.HALVES_AT['calib'], '2023-01-01', 637.9, 910.4
WIN, REF_N, REF_MIN, M_FIRST, M_LAST, M_EXIT = 30, 60, 30, 1, 899, 925           # session minutes count from 18:00 ET: entries 18:00..08:59, time exit at 09:25
K_M, HZ_M, K_C, HZ_C, KS, KT, FLOOR, ALPHA, REPS, SD_TRADE = 0.10, 120, 0.25, 120, 0.10, 0.30, 0.05, 0.10, 10000, 0.85
OVN = [f + '_O' for f in ('VA_PD', 'POC_PD', 'VA_PW', 'POC_PW', 'EXT_PW', 'FLOOR', 'CAM')] + ['EXT_PD_O']
IDEAS, COUNTED, HORIZONS, GROUPS = ('BREAK', 'FLUSH', 'MOPEN', 'WAKE'), ('NAMED', 'LEVELS'), (15, 30, 60, 120, 240), ('ALL', 'BUSY', 'MID', 'QUIET')
POPS = IDEAS + COUNTED; PARTS = (('evening 18:00-01:59', 1, 480), ('Europe 02:00-07:59', 481, 840), ('pre-open 08:00-08:59', 841, 899))
SRC = {'good': 'scratch/edge_plan/good_list/calib_{r}.parquet', 'mopen': 'scratch/edge_plan/good_list_r2/events_screenC.parquet', 'wake': 'scratch/edge_plan/quiet_wakeup/triggers_{r}.parquet'}


# ---------------------------------------------------------------- events and the busy reading (no outcome, no price after the trigger bar)
def sm(clock):
    """Session minute of a decision clock: minutes since 18:00 ET (the bar that starts 18:00 closes at minute 1)."""
    return (np.asarray(clock).astype(int) - 1080) % 1440


def load_events(root):
    """Event rows only: cell, ns (the trigger bar), trade_date, adr (ADR20), s = the TRADE's side (with the break / the burst)."""
    cols = ['cell', 'ns', 'trade_date', 'adr', 's']; G = pd.read_parquet(os.path.join(V.ROOT, SRC['good'].format(r=root)), columns=cols); lv = G[G.cell.isin(OVN)]; bk = lv[lv.cell == 'EXT_PD_O']
    out = [lv.assign(pop='LEVELS', s=-lv.s), bk.assign(pop='BREAK', s=-bk.s), G[G.cell == 'FLUSH_GLX_CONT'].assign(pop='FLUSH')]
    if root == 'NQ':
        M = pd.read_parquet(os.path.join(V.ROOT, SRC['mopen']), columns=cols); M = M[M.cell == 'MOPEN_O']; out.append(M.assign(pop='MOPEN', s=-M.s))
    W = pd.read_parquet(os.path.join(V.ROOT, SRC['wake'].format(r=root)), columns=['ns', 'trade_date', 'adr', 's', 'part']); W = W[W.part == 'GLX'].drop(columns='part')
    W = W[(pd.to_datetime(W.trade_date) >= pd.Timestamp(WINDOW[0])) & (pd.to_datetime(W.trade_date) <= pd.Timestamp(WINDOW[1]))]   # the saved wake-up table also holds 2026 rows of a later descriptive run: never used here
    out.append(W.assign(pop='WAKE', cell='WAKE_GLX'))
    E = pd.concat(out, ignore_index=True); E['trade_date'] = pd.to_datetime(E.trade_date); E = E[(E.adr > 0) & E.s.isin([-1, 1])].copy(); E['s'] = E.s.astype(int)
    assert E.trade_date.max() <= pd.Timestamp(WINDOW[1]) and E.trade_date.min() >= pd.Timestamp(WINDOW[0])
    return E.sort_values(['pop', 'ns']).reset_index(drop=True)


def volume_table(B):
    """Per session the cumulative volume by session minute: cum[i, m] = volume of the bars closed by 18:00 + m minutes (m 0..1380); thin = thin-front session."""
    idx, days = pd.factorize(B.trade_date, sort=True); m = sm(B.clock.to_numpy()); ok = (m >= 1) & (m <= 1380); A = np.zeros((len(days), 1381))
    np.add.at(A, (idx[ok], m[ok]), B.volume.to_numpy(float)[ok])
    return pd.DatetimeIndex(days), np.cumsum(A, axis=1), B.groupby('trade_date', sort=True).thin.first().to_numpy(bool)


def busy_rank(days, cum, thin, td, m, win=WIN):
    """Each event's window volume ranked among the same clock window of the prior REF_N traded, non-thin sessions (ties count half); NaN under REF_MIN.
    win None = the session so far (18:00 to the trigger bar's close)."""
    pos = days.get_indexer(pd.DatetimeIndex(td)); valid = np.flatnonzero(~thin & (cum[:, -1] > 0)); out = np.full(len(pos), np.nan); vol = np.full(len(pos), np.nan)
    for n, (i, mt) in enumerate(zip(pos, np.asarray(m, int))):
        if i < 0:
            continue
        m0 = 0 if win is None else max(mt - win, 0); w = cum[i, mt] - cum[i, m0]; p = np.searchsorted(valid, i); j = valid[max(0, p - 3 * REF_N):p]; ref = cum[j, mt] - cum[j, m0]; ref = ref[ref > 0][-REF_N:]; vol[n] = w
        if len(ref) >= REF_MIN and w > 0:
            out[n] = float((ref < w).mean() + 0.5 * (ref == w).mean())
    return out, vol


def tag(B, E):
    """Keeps overnight entries (18:00..08:59 ET) of non-thin sessions, adds the two busy ranks, appends the NAMED rows. Returns the table and the counts before the filter."""
    days, cum, thin = volume_table(B); ck = pd.Series(B.clock.to_numpy(), index=B.ns.to_numpy()); E = E.assign(clock=ck.reindex(E.ns.to_numpy()).to_numpy(float)); n0 = E.groupby('pop').size().to_dict()
    E = E[E.clock.notna()].copy(); E['m'] = sm(E.clock.to_numpy()); pos = days.get_indexer(E.trade_date); E = E[pos >= 0].copy(); E['thin'] = thin[pos[pos >= 0]]
    E = E[(E.m >= M_FIRST) & (E.m <= M_LAST) & ~E.thin].copy()
    E['rank'], E['vol'] = busy_rank(days, cum, thin, E.trade_date, E.m.to_numpy()); E['rank_sess'], _ = busy_rank(days, cum, thin, E.trade_date, E.m.to_numpy(), None)
    N = E[E['pop'].isin(IDEAS)].drop_duplicates(['ns', 's']).assign(pop='NAMED')
    return pd.concat([E, N], ignore_index=True).sort_values(['pop', 'ns']).reset_index(drop=True), n0


def grp(rank, cuts):
    r = np.asarray(rank, float); return np.where(r >= cuts[1], 'BUSY', np.where(r <= cuts[0], 'QUIET', np.where(np.isfinite(r), 'MID', 'NONE')))


def cuts_of(pop, cuts):
    return cuts[pop if pop in COUNTED else 'NAMED']                                # the four ideas are parts of NAMED and use its cuts


# ---------------------------------------------------------------- trades
def walk(B, E, ks, kt):
    """Entry at the open of the bar after the trigger bar; stop ks x ADR20 against the trade; target kt x ADR20 with it (None = no target); otherwise out at the
    close of the last bar that starts before 09:25 ET of that session (same contract only). Fills: the barrier, or the bar's open if it opened beyond it
    (cv-030); stop and target inside one bar = the stop. code +1 target, -1 stop, 0 time; gross = points in the trade's direction before costs; held = minutes."""
    ns, o, h, l, c, kk = (B[x].to_numpy() for x in ('ns', 'open', 'high', 'low', 'close', 'contract')); g = pd.factorize(B.trade_date)[0]; m = sm(B.clock.to_numpy())
    st = np.r_[0, np.flatnonzero(np.diff(g)) + 1]; en = np.r_[st[1:], len(g)]; cut = np.array([a + np.searchsorted(m[a:b], M_EXIT, 'right') for a, b in zip(st, en)])
    start = E.ns.to_numpy() + NS; i0 = np.searchsorted(ns, start); side = E.s.to_numpy(); A = E.adr.to_numpy(float); n_ev = len(E)
    code, gross, entry, held = (np.full(n_ev, np.nan) for _ in range(4))
    for n in range(n_ev):
        a = i0[n]
        if a >= len(ns) or ns[a] != start[n]:
            continue
        b = cut[g[a]]
        if b <= a:
            continue
        same = kk[a:b] == kk[a]
        if not same.all():
            b = a + int(np.argmin(same))
        e, s = float(o[a]), side[n]; stop = e - s * ks * A[n]; hs = (l[a:b] <= stop) if s == 1 else (h[a:b] >= stop); fs = int(np.argmax(hs)) if hs.any() else BIG; ft = BIG
        if kt is not None:
            tg = e + s * kt * A[n]; ht = (h[a:b] >= tg) if s == 1 else (l[a:b] <= tg); ft = int(np.argmax(ht)) if ht.any() else BIG
        if fs <= ft and fs < BIG:
            code[n] = -1; px = min(stop, o[a + fs]) if s == 1 else max(stop, o[a + fs]); j = fs
        elif ft < fs:
            code[n] = 1; px = max(tg, o[a + ft]) if s == 1 else min(tg, o[a + ft]); j = ft
        else:
            code[n] = 0; px = c[b - 1]; j = b - 1 - a
        entry[n], gross[n], held[n] = e, s * (px - e), j + 1
    Z = E.assign(entry=entry, code=code, gross=gross, held=held)
    return Z[Z.code.notna()].reset_index(drop=True)


def drift(B, Z):
    """Signed move from the entry to the close of the bar that ends h minutes later (same contract), in ADR20 units; no stop, no costs."""
    ns, c, kk = B.ns.to_numpy(), B.close.to_numpy(float), B.contract.to_numpy(); start = Z.ns.to_numpy() + NS; a = np.searchsorted(ns, start); out = {}
    for hz in HORIZONS:
        j = np.searchsorted(ns, start + hz * NS) - 1; ok = (j >= a) & (kk[np.maximum(j, 0)] == kk[a])
        out[hz] = np.where(ok, Z.s.to_numpy() * (c[np.maximum(j, 0)] - Z.entry.to_numpy(float)) / Z.adr.to_numpy(float), np.nan)
    return out


# ---------------------------------------------------------------- statistics
def usd(ga, adr_ref):
    """Dollars a trade on one MNQ: the mean gross as a share of ADR20, at a reference ADR20, less 1.0 point of costs."""
    return float(2.0 * (np.mean(ga) * adr_ref - Q.COST)) if len(ga) else NAN


def cell(Z, col):
    """One group under one shape. col 'ride' = targets minus stops per trade; 'ga' = gross as a share of ADR20."""
    if len(Z) < 20:
        return dict(n=int(len(Z)))
    ga = (Z.gross / Z.adr).to_numpy(float); x = Z.ride.to_numpy(float) if col == 'ride' else ga; d = Z.trade_date; h = (d < pd.Timestamp(HALF)).to_numpy(); late = (d >= pd.Timestamp(LATE)).to_numpy()
    p, ci, _ = V.p_one(x, d.to_numpy()); mm = lambda q: float(q.mean()) if len(q) else NAN                                      # noqa: E731
    r = dict(n=int(len(x)), effect=mm(x), ci90=ci, p_one=float(p), halves=[mm(x[h]), mm(x[~h])], late=[int(late.sum()), mm(x[late])], usd_cal=usd(ga, ADR_CAL), usd_now=usd(ga, ADR_NOW),
             usd_halves=[usd(ga[h], ADR_CAL), usd(ga[~h], ADR_CAL)], usd_late=usd(ga[late], ADR_CAL), long=[int((Z.s == 1).sum()), mm(x[(Z.s == 1).to_numpy()])], short=[int((Z.s == -1).sum()), mm(x[(Z.s == -1).to_numpy()])])
    if col == 'ride':
        r.update(won=int((x > 0).sum()), lost=int((x < 0).sum()), neither=int((x == 0).sum()))
    else:
        r.update(target=float((Z.code == 1).mean()), stop=float((Z.code == -1).mean()), time=float((Z.code == 0).mean()), held=float(Z.held.median()))
    return r


def diff_test(x, a, b, days, reps=REPS, seed=321_001):
    """Mean of x over rows a minus rows b. Days (then months) are resampled whole with both groups together; two-sided p = the larger of the two block p values."""
    x = np.asarray(x, float); a, b = np.asarray(a, bool), np.asarray(b, bool); d = pd.to_datetime(pd.Series(np.asarray(days))); draws = []
    for key in (d.to_numpy(), d.dt.to_period('M').astype(str).to_numpy()):
        u, inv = np.unique(key, return_inverse=True); f = lambda w: np.bincount(inv, weights=w, minlength=len(u))               # noqa: E731
        sa, na, sb, nb = f(x * a), f(a.astype(float)), f(x * b), f(b.astype(float)); rng = np.random.default_rng(seed); out = np.empty(reps)
        for k in range(0, reps, 500):
            pk = rng.integers(0, len(u), (min(500, reps - k), len(u))); out[k:k + len(pk)] = sa[pk].sum(1) / np.maximum(na[pk].sum(1), 1) - sb[pk].sum(1) / np.maximum(nb[pk].sum(1), 1)
        draws.append(out)
    p = max(max(2.0 * min(float((q <= 0).mean()), float((q >= 0).mean())), 2.0 / reps) for q in draws); dd = draws[0]
    return dict(diff=float(x[a].mean() - x[b].mean()), ci90=[float(np.percentile(dd, 5)), float(np.percentile(dd, 95))], p_two=float(min(p, 1.0)), mde80=float(2.80 * np.std(dd)), n=[int(a.sum()), int(b.sum())])


def split(Z, col, cuts, rank='rank'):
    """The four groups of one population under one shape, and BUSY minus QUIET."""
    g = grp(Z[rank], cuts); x = Z.ride.to_numpy(float) if col == 'ride' else (Z.gross / Z.adr).to_numpy(float)
    r = {k: cell(Z if k == 'ALL' else Z[g == k], col) for k in GROUPS}
    r['busy_minus_quiet'] = diff_test(x, g == 'BUSY', g == 'QUIET', Z.trade_date.to_numpy()) if min((g == 'BUSY').sum(), (g == 'QUIET').sum()) >= 20 else dict(n=[int((g == 'BUSY').sum()), int((g == 'QUIET').sum())])
    return r


def show(tag_, r, col):
    for k in GROUPS:
        v = r[k]
        if v.get('n', 0) < 20:
            print(f"   {tag_:22s} {k:5s} n {v.get('n', 0)} (too few)"); continue
        tail = f"targets / stops / neither {v['won']} / {v['lost']} / {v['neither']}" if col == 'ride' else f"target {v['target']:.2f} stop {v['stop']:.2f} time {v['time']:.2f}, median held {v['held']:.0f} min"
        print(f"   {tag_:22s} {k:5s} n {v['n']:5d} | {v['effect']:+.4f} [90% {v['ci90'][0]:+.3f}, {v['ci90'][1]:+.3f}] | halves {v['halves'][0]:+.3f} / {v['halves'][1]:+.3f} | 2023-25 n {v['late'][0]} {v['late'][1]:+.3f} | "
              f"$ per MNQ at ADR {ADR_CAL} {v['usd_cal']:+.2f} (halves {v['usd_halves'][0]:+.2f} / {v['usd_halves'][1]:+.2f}, 2023-25 {v['usd_late']:+.2f}), at {ADR_NOW} {v['usd_now']:+.2f} | {tail}")
    d = r['busy_minus_quiet']
    if 'diff' in d:
        unit = '' if col == 'ride' else f" (= ${2 * d['diff'] * ADR_CAL:+.2f} a trade at ADR {ADR_CAL})"
        print(f"   {tag_:22s} BUSY minus QUIET {d['diff']:+.4f}{unit} [90% {d['ci90'][0]:+.4f}, {d['ci90'][1]:+.4f}] two-sided p {d['p_two']:.4f}" + (f" Holm {d['holm']:.4f} -> {d['verdict']}" if 'holm' in d else ''), flush=True)


# ---------------------------------------------------------------- stages
def describe():
    """COUNTS ONLY. Builds the event tables with their busy ranks, fixes the cuts (each counted population's own thirds, rounded to 0.05) and states the power."""
    os.makedirs(OUT, exist_ok=True); res = {'cuts': {}, 'cuts_sess': {}, 'counts': {}}
    for root in ('NQ', 'ES'):
        B = V.frame(root, 'calib'); E, n0 = tag(B, load_events(root)); E.to_parquet(os.path.join(OUT, f'events_{root}.parquet')); del B
        if root == 'NQ':
            for pop in COUNTED:
                for key, col in (('cuts', 'rank'), ('cuts_sess', 'rank_sess')):
                    q = E[E['pop'] == pop][col].dropna().quantile([1 / 3, 2 / 3]).to_numpy(); res[key][pop] = [round(float(round(q[0] / 0.05) * 0.05), 2), round(float(round(q[1] / 0.05) * 0.05), 2)]
        for pop in POPS:
            X = E[E['pop'] == pop]
            if not len(X):
                continue
            g = grp(X['rank'], cuts_of(pop, res['cuts'])); c = {k: int((g == k).sum()) for k in ('BUSY', 'MID', 'QUIET', 'NONE')}; yrs = X.assign(g=g).groupby([X.trade_date.dt.year, 'g']).size().unstack(fill_value=0)
            parts = {name: {k: int(((X.m >= a) & (X.m <= b) & (g == k)).sum()) for k in ('BUSY', 'MID', 'QUIET')} for name, a, b in PARTS}
            pairs = {k: int(X[g == k].drop_duplicates(['trade_date', 's']).shape[0]) for k in ('BUSY', 'QUIET')}
            res['counts'][f'{root}_{pop}'] = dict(saved=int(n0.get(pop, len(X))), kept=int(len(X)), groups=c, session_side_pairs=pairs, long=int((X.s == 1).sum()), short=int((X.s == -1).sum()), parts=parts,
                                                 rank_median=float(X['rank'].median()), by_year={str(y): {k: int(v) for k, v in row.items()} for y, row in yrs.iterrows()})
            print(f"{root} {pop}: saved {n0.get(pop, len(X))}, overnight non-thin {len(X)} | cuts {cuts_of(pop, res['cuts'])} -> {c} | session-side pairs {pairs} | long {int((X.s == 1).sum())} short {int((X.s == -1).sum())} | median rank {X['rank'].median():.2f}")
            print('      by part: ' + ' | '.join(f'{k}: {v}' for k, v in parts.items()))
            print('      by year (BUSY / MID / QUIET): ' + ', '.join(f"{y} {row.get('BUSY', 0)}/{row.get('MID', 0)}/{row.get('QUIET', 0)}" for y, row in yrs.iterrows()), flush=True)
    for pop in COUNTED:
        c = res['counts'][f'NQ_{pop}']; nb, nq = c['groups']['BUSY'], c['groups']['QUIET']; pb, pq = c['session_side_pairs']['BUSY'], c['session_side_pairs']['QUIET']
        se, se2 = SD_TRADE * np.sqrt(1 / nb + 1 / nq), SD_TRADE * np.sqrt(1 / pb + 1 / pq); res[f'power_{pop}'] = dict(n=[nb, nq], se_independent=float(se), se_one_per_session_side=float(se2), found_80pct=[float(3.08 * se), float(3.08 * se2)])
        print(f"POWER {pop}: BUSY {nb} vs QUIET {nq}; standard error of the difference {se:.3f} (every event independent) to {se2:.3f} (one per session and side); found 80% of the time at Holm's first step (two-sided 0.05): {3.08 * se:+.3f} to {3.08 * se2:+.3f}")
    json.dump(res, open(os.path.join(OUT, 'describe.json'), 'w'), indent=1)


def plain_rank(byday, order, thin, td, m, win):
    """The busy rank again by plain loops: mask sums per session, walking back one session at a time."""
    def vol(day):
        mm, vv = byday[day]; return float(vv[(mm > (m - win if win else 0)) & (mm <= m)].sum())
    w = vol(td); ref = []; i = order.index(td) - 1
    while i >= 0 and len(ref) < REF_N:
        if not thin[order[i]]:
            x = vol(order[i])
            if x > 0:
                ref.append(x)
        i -= 1
    ref = np.array(ref); return float((ref < w).mean() + 0.5 * (ref == w).mean()) if len(ref) >= REF_MIN and w > 0 else NAN


def audit(n=300):
    """No outcome: the stored ranks of random events against the plain-loop recount."""
    bad = 0
    for root in ('NQ', 'ES'):
        B = V.frame(root, 'calib'); E = pd.read_parquet(os.path.join(OUT, f'events_{root}.parquet')); m = sm(B.clock.to_numpy()); ok = (m >= 1) & (m <= 1380)
        byday = {d: (g.m.to_numpy(), g.volume.to_numpy(float)) for d, g in B[ok].assign(m=m[ok]).groupby('trade_date')}; order = sorted(byday); thin = B.groupby('trade_date').thin.first().to_dict()
        pick = E.sample(min(n, len(E)), random_state=321_007)
        for col, win in (('rank', WIN), ('rank_sess', None)):
            r = np.array([plain_rank(byday, order, thin, row.trade_date, int(row.m), win) for row in pick.itertuples()]); s = pick[col].to_numpy(float)
            eq = int(((np.abs(r - s) < 1e-12) | (np.isnan(r) & np.isnan(s))).sum()); bad += len(pick) - eq; print(f'{root} {col}: {eq} of {len(pick)} ranks equal the plain-loop recount', flush=True)
        del B
    sys.exit(1 if bad else 0)


def look_once(name, tests, label, notes):
    mk = os.path.join(OUT, f'look_{name}.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow=f'{WINDOW[0]}..{WINDOW[1]} NQ + ES stitched 1-min bars', kind='EXPLORE', tests=tests, label=label, script='scripts/edge_plan/overnight_busy_quiet.py',
                                                 prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_{name}', notes=notes))) + '\n')
    print('look', open(mk).read().strip(), flush=True); return open(mk).read().strip()


def shapes(B, E):
    """MATCH +-0.10 / 120 min (counted) | CASH +-0.25 / 120 min (the forward logs' shape) | ASYM stop 0.10, target 0.30, out 09:25 | RUN stop 0.10, no target,
    out 09:25 | HOLD no stop, out 09:25 | ASYM_FLIPPED = ASYM with every direction turned (cv-029)."""
    return dict(MATCH=(V.rides(B, E, 0, K_M, HZ_M), 'ride'), CASH=(V.rides(B, E, 0, K_C, HZ_C), 'ride'), ASYM=(walk(B, E, KS, KT), 'ga'), RUN=(walk(B, E, KS, None), 'ga'), HOLD=(walk(B, E, 1e6, None), 'ga'),
                ASYM_FLIPPED=(walk(B, E.assign(s=-E.s), KS, KT), 'ga'))


def screen():
    D = json.load(open(os.path.join(OUT, 'describe.json'))); cuts = D['cuts']
    look = look_once('screen', len(COUNTED), f'Row 321: overnight continuation ideas, BUSY minus QUIET volume (30-min window vs the same clock on the prior 60 sessions), +-{K_M} ADR20 / {HZ_M} min, populations {", ".join(COUNTED)}, two-sided, Holm {ALPHA}; other shapes described',
                     dict(cuts=cuts, k=K_M, horizon=HZ_M, shapes_described=['CASH', 'ASYM', 'RUN', 'HOLD']))
    res = {'cuts': cuts, 'look': look, 'NQ': {}, 'ES': {}, 'drift': {}}
    B = V.frame('NQ', 'calib'); E = pd.read_parquet(os.path.join(OUT, 'events_NQ.parquet')); SH = shapes(B, E)
    for name, (Z, col) in SH.items():
        Z.to_parquet(os.path.join(OUT, f'rides_NQ_{name}.parquet'))
    for pop in POPS:
        res['NQ'][pop] = {name: split(Z[Z['pop'] == pop], col, cuts_of(pop, cuts)) for name, (Z, col) in SH.items()}
    Zm = SH['MATCH'][0]
    for pop in COUNTED:
        X = Zm[Zm['pop'] == pop]; g = grp(X['rank'], cuts[pop]); res['NQ'][pop]['MATCH | session-so-far volume'] = split(X, 'ride', D['cuts_sess'][pop], 'rank_sess')
        for name, a, b in PARTS:
            res['NQ'][pop][f'MATCH | {name}'] = split(X[(X.m >= a) & (X.m <= b)], 'ride', cuts[pop])
        res['NQ'][pop]['by_year'] = {str(y): {k: [int((q.g == k).sum()), float(q.ride[q.g == k].mean()) if (q.g == k).any() else NAN] for k in ('BUSY', 'QUIET')} for y, q in X.assign(g=g).groupby(X.trade_date.dt.year)}
    Zh = SH['HOLD'][0]; dr = drift(B, Zh); dr['to 09:25'] = (Zh.gross / Zh.adr).to_numpy(float)
    for pop in POPS:
        mk = (Zh['pop'] == pop).to_numpy(); g = grp(Zh['rank'][mk], cuts_of(pop, cuts)); res['drift'][pop] = {}
        for k in GROUPS:
            sel = np.ones(mk.sum(), bool) if k == 'ALL' else (g == k); res['drift'][pop][k] = {str(hz): [float(np.nanmean(v[mk][sel])), float(np.nanmedian(v[mk][sel]))] if sel.sum() >= 20 else [NAN, NAN] for hz, v in dr.items()}
    del B
    B = V.frame('ES', 'calib'); E = pd.read_parquet(os.path.join(OUT, 'events_ES.parquet')); Ze = V.rides(B, E, 0, K_M, HZ_M); Ze.to_parquet(os.path.join(OUT, 'rides_ES_MATCH.parquet')); del B
    for pop in POPS:
        if (Ze['pop'] == pop).any():
            res['ES'][pop] = {'MATCH': split(Ze[Ze['pop'] == pop], 'ride', cuts_of(pop, cuts))}
    for pop, hp in zip(COUNTED, VAL.holm([res['NQ'][pop]['MATCH']['busy_minus_quiet']['p_two'] for pop in COUNTED])):
        r = res['NQ'][pop]['MATCH']; d = r['busy_minus_quiet']; win = 'BUSY' if d['diff'] > 0 else 'QUIET'; w = r[win]; es = res['ES'][pop]['MATCH']['busy_minus_quiet'].get('diff', NAN)
        d.update(holm=float(hp), winner=win, es_diff=float(es))
        d['lead'] = bool(hp < ALPHA and w['effect'] >= FLOOR and min(w['halves']) > 0 and w['late'][1] > 0 and w['usd_cal'] > 0 and w['usd_late'] > 0 and np.sign(es) == np.sign(d['diff']))
        d['verdict'] = f'LEAD ({win} side)' if d['lead'] else 'NOT SHOWN'
    for pop in POPS:
        print(f'===== NQ {pop} (cuts {cuts_of(pop, cuts)}) =====')
        for name in res['NQ'][pop]:
            if name != 'by_year':
                show(name, res['NQ'][pop][name], 'ride' if name.startswith(('MATCH', 'CASH')) else 'ga')
        if pop in res['ES']:
            show('ES MATCH', res['ES'][pop]['MATCH'], 'ride')
        if 'by_year' in res['NQ'][pop]:
            print('   by year, MATCH, BUSY | QUIET [n, targets minus stops]: ' + ', '.join(f"{y} {v['BUSY'][0]} {v['BUSY'][1]:+.3f} | {v['QUIET'][0]} {v['QUIET'][1]:+.3f}" for y, v in res['NQ'][pop]['by_year'].items()))
        print('   drift after the entry, mean (median) share of ADR20, no stop: ' + ' || '.join(f"{k}: " + ', '.join(f"{hz} {v[0]:+.4f} ({v[1]:+.4f})" for hz, v in res['drift'][pop][k].items()) for k in ('ALL', 'BUSY', 'QUIET')), flush=True)
    json.dump(res, open(os.path.join(OUT, 'screen.json'), 'w'), indent=1, default=float)


def plain_trade(ns, o, h, l, c, kk, td, m, a, s, A, ks, kt, minutes):
    """One trade bar by bar from the prereg text. minutes = a fixed horizon (both barriers in one bar = no result, out at that bar's close: the house's
    symmetric rule), None = out at the 09:25 close (both barriers in one bar = the stop). Returns code, gross, bars held."""
    e = o[a]; stop = e - s * ks * A; tg = e + s * kt * A if kt is not None else None; j = a; last = a
    while j < len(ns) and kk[j] == kk[a] and ((ns[j] < ns[a] + minutes * NS) if minutes else (td[j] == td[a] and m[j] <= M_EXIT)):
        hit_s = l[j] <= stop if s == 1 else h[j] >= stop; hit_t = False if tg is None else (h[j] >= tg if s == 1 else l[j] <= tg)
        if hit_s and hit_t and minutes:
            return 0, s * (c[j] - e), j - a + 1
        if hit_s:
            return -1, s * ((min(stop, o[j]) if s == 1 else max(stop, o[j])) - e), j - a + 1
        if hit_t:
            return 1, s * ((max(tg, o[j]) if s == 1 else min(tg, o[j])) - e), j - a + 1
        last = j; j += 1
    return 0, s * (c[last] - e), last - a + 1


def recount_ok(B, Z, ks, kt, minutes, n=300, seed=321_009):
    ns, o, h, l, c, kk, td = (B[x].to_numpy() for x in ('ns', 'open', 'high', 'low', 'close', 'contract', 'trade_date')); m = sm(B.clock.to_numpy()); pick = Z.sample(min(n, len(Z)), random_state=seed); good = 0
    for row in pick.itertuples():
        a = int(np.searchsorted(ns, row.ns + NS)); code, gross, _ = plain_trade(ns, o, h, l, c, kk, td, m, a, int(row.s), float(row.adr), ks, kt, minutes)
        good += int(code == (row.ride if minutes else row.code) and abs(gross - row.gross) < 1e-9)
    return good, len(pick)


def recount():
    B = V.frame('NQ', 'calib'); bad = 0
    for name, ks, kt, minutes in (('MATCH', K_M, K_M, HZ_M), ('CASH', K_C, K_C, HZ_C), ('ASYM', KS, KT, None), ('RUN', KS, None, None)):
        g, n = recount_ok(B, pd.read_parquet(os.path.join(OUT, f'rides_NQ_{name}.parquet')), ks, kt, minutes); bad += n - g; print(f'{name}: {g} of {n} trades equal the bar-by-bar recount', flush=True)
    sys.exit(1 if bad else 0)


# ---------------------------------------------------------------- selftest (synthetic only)
def synth(n_days=150, seed=0, plant=0.0, bars=1000):
    """Sessions of `bars` one-minute bars from 18:00; one event a session at a random minute, side = the last 15 minutes' move; half the sessions get 3x volume in
    the 30 minutes ending at the event (busy). plant = drift per minute after the event, WITH it in busy sessions and AGAINST it in the others."""
    rng = np.random.default_rng(seed); days = pd.bdate_range('2020-01-01', periods=n_days); rows, ev = [], []; px = 10000.0
    for di, d in enumerate(days):
        r = rng.normal(0, 1.0, bars); j0 = int(rng.integers(120, 700)); busy = bool(rng.random() < 0.5); c0 = np.cumsum(r[:j0 + 1]); side = 1 if c0[j0] >= c0[j0 - 15] else -1
        r[j0 + 1:] += plant * side * (1 if busy else -1); c = px + np.cumsum(r); o = np.concatenate([[px], c[:-1]]); px = float(c[-1]); vol = rng.lognormal(5.0, 0.3, bars)
        if busy:
            vol[j0 - 29:j0 + 1] *= 3.0
        ns = (di * 1440 + np.arange(bars)) * NS
        rows.append(pd.DataFrame({'ns': ns, 'trade_date': d, 'clock': (1081 + np.arange(bars)) % 1440, 'contract': 'X', 'open': o, 'high': np.maximum(o, c) + 0.25, 'low': np.minimum(o, c) - 0.25, 'close': c, 'volume': vol, 'thin': False}))
        ev.append(dict(cell='SYN', ns=int(ns[j0]), trade_date=d, adr=100.0, s=side, pop='LEVELS', busy=busy))
    return pd.concat(rows, ignore_index=True), pd.DataFrame(ev)


def mini(over, contract_from=None):
    """One flat session at 100 (930 bars from 18:00) with some bars overridden: {bar index: (open, high, low, close)}. The trigger bar is index 0."""
    n = 930; o, h, l, c = (np.full(n, 100.0) for _ in range(4))
    for j, (a, b, c2, d) in over.items():
        o[j], h[j], l[j], c[j] = a, b, c2, d
    k = np.array(['X'] * n, dtype=object)
    if contract_from is not None:
        k[contract_from:] = 'Y'
    return pd.DataFrame({'ns': np.arange(n) * NS, 'trade_date': pd.Timestamp('2020-01-02'), 'clock': (1081 + np.arange(n)) % 1440, 'contract': k, 'open': o, 'high': h, 'low': l, 'close': c, 'volume': 1.0, 'thin': False})


def selftest():
    ok = []; B, E0 = synth(seed=1); E, _ = tag(B, E0); days, cum, thin = volume_table(B); rng = np.random.default_rng(5); m_all = sm(B.clock.to_numpy()); good = True
    for _ in range(50):
        i, mt = int(rng.integers(0, len(days))), int(rng.integers(40, 900)); q = B[(B.trade_date == days[i]) & (m_all > mt - WIN) & (m_all <= mt)].volume.sum(); good &= abs(q - (cum[i, mt] - cum[i, mt - WIN])) < 1e-6
    ok.append(('window volumes equal a brute-force sum', bool(good)))
    Eb = E; r = Eb['rank']; ok.append(('the first sessions have no rank; later ones do', bool(r[Eb.trade_date < days[REF_MIN]].isna().all() and r[Eb.trade_date >= days[REF_MIN]].notna().all())))
    ok.append(('a 3x window ranks at the top, an ordinary one in the middle', bool((r[Eb.busy & r.notna()] >= 0.9).mean() > 0.95 and 0.35 < r[~Eb.busy & r.notna()].mean() < 0.65)))
    last = days[-1]; ml = int(E[E.trade_date == last].m.iloc[0]); B2 = B.copy(); B2.loc[(B2.trade_date == last) & (m_all > ml), 'volume'] *= 7.0; E2, _ = tag(B2, E0)
    ok.append(('volume after the trigger bar changes no rank', bool(np.allclose(E['rank'], E2['rank'], equal_nan=True) and np.allclose(E['rank_sess'], E2['rank_sess'], equal_nan=True))))
    B3 = B.copy(); B3.loc[B3.trade_date >= days[-10], 'volume'] *= 7.0; E3, _ = tag(B3, E0); early = (E.trade_date < days[-10]).to_numpy()
    ok.append(('later sessions change no earlier rank', bool(np.allclose(E['rank'][early], E3['rank'][early], equal_nan=True))))
    B4 = B.copy(); B4['thin'] = B4.trade_date.isin(days[60:65]); E4, _ = tag(B4, E0); mm = sm(B4.clock.to_numpy()); byday = {d: (g.m.to_numpy(), g.volume.to_numpy(float)) for d, g in B4.assign(m=mm).groupby('trade_date')}
    pr = np.array([plain_rank(byday, sorted(byday), B4.groupby('trade_date').thin.first().to_dict(), row.trade_date, int(row.m), WIN) for row in E4.itertuples()])
    ok.append(('thin sessions carry no event and no reference; ranks equal the plain loop', bool(not E4.trade_date.isin(days[60:65]).any() and np.allclose(pr, E4['rank'], equal_nan=True))))
    ev = lambda s: pd.DataFrame([dict(ns=0, trade_date=pd.Timestamp('2020-01-02'), adr=100.0, s=s)])                              # noqa: E731
    w = lambda over, s=1, kt=KT, cf=None: walk(mini(over, cf), ev(s), KS, kt).iloc[0]                                              # noqa: E731
    a = w({1: (100, 105, 95, 104), 2: (104, 131, 103, 130)}); ok.append(('target first: +30 after two bars', a.code == 1 and abs(a.gross - 30) < 1e-9 and a.held == 2))
    a = w({1: (100, 101, 89, 90)}); ok.append(('stop first: -10', a.code == -1 and abs(a.gross + 10) < 1e-9))
    a = w({1: (100, 131, 89, 100)}); ok.append(('stop and target in one bar = the stop', a.code == -1 and abs(a.gross + 10) < 1e-9))
    a = w({1: (100, 101, 95, 96), 2: (85, 86, 84, 85)}); ok.append(('a bar opening past the stop fills at its open', a.code == -1 and abs(a.gross + 15) < 1e-9))
    a = w({924: (100, 103, 100, 103), 925: (500, 500, 500, 500)}); ok.append(('time exit at the 09:25 close; later bars are not read', a.code == 0 and abs(a.gross - 3) < 1e-9 and a.held == 924))
    a = w({5: (100, 104, 100, 104), 6: (500, 500, 500, 500)}, cf=6); ok.append(('a contract change ends the trade at the last bar before it', a.code == 0 and abs(a.gross - 4) < 1e-9))
    a = w({1: (100, 105, 95, 96), 2: (96, 97, 69, 70)}, s=-1); ok.append(('the short mirror: target +30', a.code == 1 and abs(a.gross - 30) < 1e-9))
    a = w({1: (100, 150, 95, 150), 2: (150, 150, 89, 89)}, kt=None); ok.append(('no target: rides until the stop', a.code == -1 and abs(a.gross + 10) < 1e-9 and a.held == 2))
    Zm, Za = V.rides(B, E, 0, K_M, HZ_M), walk(B, E, KS, KT); g1, n1 = recount_ok(B, Zm, K_M, K_M, HZ_M); g2, n2 = recount_ok(B, Za, KS, KT, None)
    ok.append((f'the bar-by-bar recount equals both trade walkers ({g1} / {n1}, {g2} / {n2})', g1 == n1 and g2 == n2))
    hits = 0
    for k in range(200):                                                                                                         # the difference test on day-clustered noise with no difference
        r2 = np.random.default_rng(1000 + k); dn = np.repeat(np.arange(120), 4); x = r2.normal(0, 1, 120)[dn] * 0.5 + r2.choice([-1.0, 0.0, 1.0], len(dn)); gq = r2.random(len(dn))
        hits += diff_test(x, gq > 0.66, gq < 0.33, pd.Timestamp('2020-01-01') + pd.to_timedelta(dn, 'D'), reps=1000, seed=k)['p_two'] < 0.10
    ok.append((f'the difference test rejects at 0.10 on {hits} of 200 null draws (bound 34)', hits <= 34))
    for plant, name in ((0.0, 'no plant: no difference'), (0.08, 'a planted busy-continues / quiet-reverses effect is found')):
        Bp, Ep0 = synth(n_days=260, seed=11, plant=plant); Ep, _ = tag(Bp, Ep0); Z = V.rides(Bp, Ep, 0, K_M, HZ_M); g = grp(Z['rank'], (0.4, 0.8)); d = diff_test(Z.ride.to_numpy(float), g == 'BUSY', g == 'QUIET', Z.trade_date.to_numpy(), reps=2000)
        ok.append((f"{name} (BUSY {d['n'][0]}, QUIET {d['n'][1]}, {d['diff']:+.3f}, p {d['p_two']:.4f})", d['p_two'] > 0.05 if plant == 0 else (d['p_two'] < 0.01 and d['diff'] > 0.3)))
    for name, good in ok:
        print('ok  ' if good else 'FAIL', name)
    sys.exit(0 if all(g for _, g in ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'describe': describe, 'audit': audit, 'screen': screen, 'recount': recount}[sys.argv[1]]()
