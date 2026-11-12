"""A16 (docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md), written 2026-11-11 16:27 ET: does the Ratio break its band shortly BEFORE an ROC10 onset?  OUTCOME-BLIND: 0 counted tests, no ledger look.
No price move after any event and no P&L is read: this script never reads o/h/l/c after the features are computed and never calls a simulator; the only thing counted is whether an ROC10 onset FOLLOWS.
Part 1: real-depth sessions 2026-06-15..2026-10-09 (a date outside is refused), variants ALL / TOP10 / TOP5 (real resting depth), PROXY (F['zr']), FAST (F['user_fast']).  Part 2: explore sessions, PROXY / FAST / PROXY&FAST.
Stages: test | run.   Usage: ulimit -v 5500000; ./venv/bin/python3 scripts/fable_review_20261111/ratio_lead.py <stage>"""
import os, sys, glob, collections
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); VS = os.path.join(HERE, '..', 'vacuum_sim'); sys.path.insert(0, VS)
import features as Fm, v2
H = 10; NBOOT = 2000; SEED = 2026111116; LO, HI = '2026-06-15', '2026-10-09'
KEYS = ('n_elig', 'n_oa', 'r_n', 'r_hit', 'rc_n', 'rc_hit', 'o_n', 'o_cov', 'r_all')

def onset_of(m, valid):
    """First bar above after a bar not above; both the bar and the previous bar need a valid reading (a window or warm-up edge can never create an onset)."""
    m = m & valid; pv = np.r_[False, valid[:-1]]; pm = np.r_[False, m[:-1]]
    return m & pv & ~pm

def session_counts(elig, R, O, en, n0, H=H):
    """Counts of ONE session for one track and variant.  elig/R/O are bool arrays over the joined (previous + current) series; everything is restricted to idx >= n0 here (two-session trap).
    HIT/BASE need the full t+1..t+H window inside the array (t + H <= n - 1).  Returns (counts dict, leads list of (nearest_bars, earliest_bars, nearest_sec, earliest_sec))."""
    n = len(en); idx = np.arange(n); cur = idx >= n0; e = elig & cur; r = R & e; o = O & cur
    cs = np.r_[0, np.cumsum(o)]; obs = idx + H <= n - 1
    ahead = np.zeros(n, bool); ii = idx[obs]; ahead[obs] = (cs[ii + H + 1] - cs[ii + 1]) > 0          # an O in t+1..t+H
    behind = (cs[idx + 1] - cs[np.maximum(idx - H, 0)]) > 0                                           # an O in t-H..t (o is already zero below n0)
    cnt = dict(n_elig=int((e & obs).sum()), n_oa=int((e & obs & ahead).sum()), r_n=int((r & obs).sum()), r_hit=int((r & obs & ahead).sum()), rc_n=int((r & obs & ~behind).sum()),
               rc_hit=int((r & obs & ~behind & ahead).sum()), o_n=int(o.sum()), o_cov=0, r_all=int(r.sum())); leads = []
    for a in np.where(o)[0]:
        rs = np.where(r[max(a - H, n0):a])[0] + max(a - H, n0)                                        # R in a-H..a-1, same session only
        if len(rs):
            cnt['o_cov'] += 1; leads.append((int(a - rs.max()), int(a - rs.min()), float(en[a] - en[rs.max()]), float(en[a] - en[rs.min()])))
    return cnt, leads

def boot_lift(M, rng, nb=NBOOT):
    """M: sessions x 8 counts (KEYS order). Session-block bootstrap of LIFT = HIT/BASE and CLEAN LIFT = CLEAN HIT/BASE. Returns (lift, clean_lift) each as (lo5, hi95) over draws with a defined ratio."""
    S = len(M); out = {}
    if S == 0: return (None, None), (None, None)
    d = rng.integers(0, S, size=(nb, S)); T = M[d].sum(axis=1).astype(float)                          # nb x 8
    with np.errstate(divide='ignore', invalid='ignore'):
        base = T[:, 1] / T[:, 0]; lift = (T[:, 3] / T[:, 2]) / base; clean = (T[:, 5] / T[:, 4]) / base
    def ci(x):
        x = x[np.isfinite(x)]
        return (float(np.percentile(x, 5)), float(np.percentile(x, 95))) if len(x) else (None, None)
    return ci(lift), ci(clean)

def point(M):
    T = M.sum(axis=0).astype(float)
    def r(a, b): return float(a / b) if b > 0 else None
    base = r(T[1], T[0]); hit = r(T[3], T[2]); chit = r(T[5], T[4]); cover = r(T[7], T[6])
    return dict(base=base, hit=hit, chit=chit, cover=cover, lift=(hit / base if hit is not None and base else None), clean_lift=(chit / base if chit is not None and base else None), T=T)

def fmt(x, nd=4): return 'NA' if x is None else f'{x:.{nd}f}'

# ---------------------------------------------------------------- windows and event series of one session
def windows(P, n0, F, close):
    """The live rule's track windows exactly as unified_exit_lock.session_onsets builds them (ok = idx >= n0 and a valid ROC z)."""
    en = P['en']; n = len(en); idx = np.arange(n); ok = (idx >= n0) & ~np.isnan(F['zroc'])
    return dict(GBX=ok & (en <= 55500.0), RTH=ok & (en >= 56100.0) & (en <= close - 600.0))

def variant_events(kind, F, zV=None):
    """Returns (valid, event) bool arrays over the joined series for one variant."""
    if kind == 'FAST':
        valid = np.ones(len(F['tr']), bool); m = F['user_fast'].astype(bool)
    elif kind == 'PROXY&FAST':
        valid = ~np.isnan(F['zr']); m = np.nan_to_num(F['zr'], nan=-9.0) > Fm.Z_RATIO
        m = m & F['user_fast'].astype(bool)
    else:
        valid = ~np.isnan(zV); m = np.nan_to_num(zV, nan=-9.0) > Fm.Z_RATIO
    return valid, onset_of(m, valid)

def score_session(acc, kinds, P, n0, F, close, onsets, zs):
    """Add this session's counts for each variant in kinds and each track to acc[(kind, track)] (lists of count rows and leads)."""
    en = P['en']; n = len(en); W = windows(P, n0, F, close); Ob = dict(GBX=np.zeros(n, bool), RTH=np.zeros(n, bool))
    for e in onsets:
        tr = e['pop'][2:]; assert W[tr][e['a']], ('onset outside its own track window', e['date'], e['a'], tr); Ob[tr][e['a']] = True
    for kind in kinds:
        valid, ev = variant_events(kind, F, zs.get(kind))
        for tr in ('RTH', 'GBX'):
            elig = W[tr] & valid; cnt, leads = session_counts(elig, ev, Ob[tr], en, n0)
            a = acc[(kind, tr)]; a['rows'].append([cnt[k] for k in KEYS[:8]]); a['r_all'].append(cnt['r_all']); a['leads'].extend(leads); a['dates'].append(F_date(P))
def F_date(P): return P['date']
def new_acc(kinds): return {(k, t): dict(rows=[], r_all=[], leads=[], dates=[]) for k in kinds for t in ('RTH', 'GBX')}

def print_tables(title, acc, kinds, sess_info):
    rng = np.random.default_rng(SEED)
    print('=' * 100); print(title); print('=' * 100)
    for kind in kinds:
        for tr in ('RTH', 'GBX'):
            a = acc[(kind, tr)]; M = np.array(a['rows'], dtype=np.int64).reshape(-1, 8); p = point(M); (l_lo, l_hi), (c_lo, c_hi) = boot_lift(M, rng)
            used = int((M[:, 0] > 0).sum()); ra = np.array(a['r_all'], float); ld = a['leads']
            print(f'--- {kind} | {tr} | sessions with eligible bars {used} of {len(M)} scored ---')
            print(f"  eligible bars (full t+{H} window) {int(p['T'][0])} | with O ahead {int(p['T'][1])} | BASE {fmt(p['base'])}")
            print(f"  R events (observable) {int(p['T'][2])} | with O ahead {int(p['T'][3])} | HIT {fmt(p['hit'])} | LIFT {fmt(p['lift'], 3)} [90% session-block {fmt(l_lo, 3)} , {fmt(l_hi, 3)}]")
            print(f"  CLEAN R events (no O in t-{H}..t) {int(p['T'][4])} | with O ahead {int(p['T'][5])} | CLEAN HIT {fmt(p['chit'])} | CLEAN LIFT {fmt(p['clean_lift'], 3)} [90% session-block {fmt(c_lo, 3)} , {fmt(c_hi, 3)}]")
            if ld:
                L = np.array(ld, float); print(f"  COVER: O {int(p['T'][6])} | with an R in a-{H}..a-1 {int(p['T'][7])} | COVER {fmt(p['cover'])} | median lead to the nearest R: {np.median(L[:, 0]):.1f} bars, {np.median(L[:, 2]):.1f} s | to the earliest R: {np.median(L[:, 1]):.1f} bars, {np.median(L[:, 3]):.1f} s")
            else: print(f"  COVER: O {int(p['T'][6])} | with an R in a-{H}..a-1 {int(p['T'][7])} | COVER {fmt(p['cover'])} | median lead: NA (no covered O)")
            if len(ra): print(f'  R events per session (all, incl. the last {H} bars of the array): median {np.median(ra):.1f} | 90th percentile {np.percentile(ra, 90):.1f} | total {int(ra.sum())}')
    print(sess_info)

# ---------------------------------------------------------------- unit tests
def unit_tests():
    ok = True
    def chk(name, cond, got=''):
        nonlocal ok; ok &= bool(cond); print(('PASS ' if cond else 'FAIL ') + name + ('' if cond else f'   got {got}'))
    # two-session array: prior session bars 0..9 (n0 = 10), current 10..29.  O at 5 (prior) and 15 (current).  R at 3, 7 (prior), 11, 12, 18, 25 (current).
    n = 30; n0 = 10; en = np.arange(n) * 60.0; elig = np.ones(n, bool); O = np.zeros(n, bool); O[[5, 15]] = True; R = np.zeros(n, bool); R[[3, 7, 11, 12, 18, 25]] = True
    cnt, leads = session_counts(elig, R, O, en, n0)
    chk('eligible observable bars = current bars 10..19 (t+10 <= 29): 10', cnt['n_elig'] == 10, cnt)
    chk('BASE numerator: O at 15 only (prior-session O at 5 ignored) -> t = 10..14: 5', cnt['n_oa'] == 5, cnt)
    chk('R observable = 11, 12, 18 (3 and 7 are prior session; 25 has no full window): 3', cnt['r_n'] == 3, cnt)
    chk('R hits: 11 and 12 see O at 15, 18 does not: 2', cnt['r_hit'] == 2, cnt)
    chk('CLEAN R: 11 and 12 (the prior-session O at 5 is not in their window), 18 has O at 15 behind it: 2', cnt['rc_n'] == 2 and cnt['rc_hit'] == 2, cnt)
    chk('O count 1 and covered 1 (prior-session O at 5 ignored, prior R at 7 ignored)', cnt['o_n'] == 1 and cnt['o_cov'] == 1, cnt)
    chk('lead: nearest R 12 -> 3 bars 180 s, earliest R 11 -> 4 bars 240 s', leads == [(3, 4, 180.0, 240.0)], leads)
    chk('R events per session (all, current) = 11, 12, 18, 25: 4', cnt['r_all'] == 4, cnt)
    # the same array with the n0 restriction removed would count prior-session bars: confirm the function really depends on n0
    cnt0, _ = session_counts(elig, R, O, en, 0)
    chk('ignoring n0 (n0 = 0) gives a different answer', cnt0 != cnt, cnt0)
    # no covered O when the R is 11 bars before
    R2 = np.zeros(n, bool); R2[3 + 10] = True; O2 = np.zeros(n, bool); O2[24] = True; c2, l2 = session_counts(elig, R2, O2, en, n0)
    chk('R 11 bars before O (13 vs 24): not covered; R 10 bars before (14 vs 24): covered', c2['o_cov'] == 0, c2)
    R3 = np.zeros(n, bool); R3[14] = True; c3, l3 = session_counts(elig, R3, O2, en, n0)
    chk('R at a-10 covered, lead 10 bars 600 s', c3['o_cov'] == 1 and l3 == [(10, 10, 600.0, 600.0)], (c3, l3))
    # onset_of
    m = np.array([0, 1, 1, 0, 1, 1, 1], bool); v = np.ones(7, bool); chk('onset_of: first bar above after a bar not above', list(np.where(onset_of(m, v))[0]) == [1, 4], np.where(onset_of(m, v))[0])
    v2_ = v.copy(); v2_[0] = False; m2 = np.array([1, 1, 0, 0, 0, 0, 0], bool)
    chk('onset_of: no onset on the first valid bar (previous reading invalid), onset on the next fresh break', list(np.where(onset_of(m2, v2_))[0]) == [], np.where(onset_of(m2, v2_))[0])
    # bootstrap: identical sessions collapse the interval to the point estimate
    M = np.tile(np.array([[10, 5, 4, 2, 3, 2, 3, 1]]), (7, 1)); rng = np.random.default_rng(1); (a, b), (c, d) = boot_lift(M, rng); p = point(M)
    chk('point: BASE 0.5, HIT 0.5, LIFT 1.0, CLEAN HIT 2/3, CLEAN LIFT 4/3', abs(p['base'] - 0.5) < 1e-12 and abs(p['hit'] - 0.5) < 1e-12 and abs(p['lift'] - 1.0) < 1e-12 and abs(p['clean_lift'] - 4 / 3) < 1e-12, p)
    chk('bootstrap of identical sessions: interval = point', abs(a - 1.0) < 1e-9 and abs(b - 1.0) < 1e-9 and abs(c - 4 / 3) < 1e-9 and abs(d - 4 / 3) < 1e-9, (a, b, c, d))
    # variant_events on a hand-built series: z over the band for bars 3,4 then 8: onsets at 3 and 8
    z = np.full(12, np.nan); z[2:] = [0, 2, 2, 0, 0, 0, 0, 2, 0, 0]; valid, ev = variant_events('ALL', {'tr': z}, z)
    chk('variant_events: onsets at 3 and 9', list(np.where(ev)[0]) == [3, 9], np.where(ev)[0])
    print('ALL PASS' if ok else 'SOME FAILED'); return ok

# ---------------------------------------------------------------- run
def part1(kinds_depth):
    import depth_tell2 as D                                                                           # module only: its main() is guarded by __main__
    assert D.LO == LO and D.HI == HI
    srcs = {}
    for pat in ('scratch/volbars500_holdout_20261103/*.bars.tsv', 'scratch/amt_tell_live/*.split.bars.tsv', 'scratch/argon_vacuum_live/priors/*.bars.tsv'):
        for p in glob.glob(os.path.join(Fm.ROOT, pat)):
            d = os.path.basename(p)[:10]
            if '2026-04-15' <= d <= HI: srcs.setdefault(d, p)
    dates = sorted(srcs); assert max(dates) <= HI and '2026-11-06' not in dates
    import unified_exit_lock as U
    kinds = list(kinds_depth) + ['PROXY', 'FAST']; acc = new_acc(kinds); hist = {'RTH': [], 'GBX': []}; prevS = None; prevd = None; used = []; skipped = []; var_skip = collections.defaultdict(list); Fm.L_ROC = 10
    for d in dates:
        S = Fm.load_full(srcs[d])
        if S is None: skipped.append((d, 'bar file empty')); continue
        tsp = Fm.track_split(S); close = Fm.EARLY_CLOSE if d in Fm.EARLY else Fm.CLOSE; prs = {}
        for name in ('RTH', 'GBX'):
            prev = hist[name][-Fm.K_PRIOR:]
            if len(prev) >= Fm.K_PRIOR: prs[name] = Fm.priors_of(prev)
        cp = os.path.join(D.C2, f'{d}.npz')
        if LO <= d <= HI:
            reason = None
            if len(prs) < 2: reason = 'fewer than K_PRIOR prior sessions on a track'
            elif not os.path.exists(cp): reason = 'no depth_cache2 file'
            elif prevS is None: reason = 'no previous session'
            if reason is None:
                assert LO <= d <= HI, d
                P, n0, reset = v2.continuous(prevS, S); F = v2.feats(P, n0, reset, prs, close); n = len(P['c'])
                onsets = list(U.session_onsets(d, P, n0, F, close, apply_lock=False)); F['etr'] = Fm.ema(F['tr'])        # onsets BEFORE any real-depth value; etr as depth_tell2.main()
                dc = D.depth_arrays(S['en'], np.load(cp)); pcp = os.path.join(D.C2, f'{prevd}.npz'); dp = D.depth_arrays(prevS['en'], np.load(pcp)) if os.path.exists(pcp) else None
                if dc is None: reason = 'depth cache not aligned with the bar file'
                else:
                    cont = {k: np.concatenate([dp[k] if dp is not None else np.full(len(prevS['en']), np.nan), dc[k]]) for k in dc}
                    zs = {}; defs = dict(ALL=('bid_all', 'ask_all'), TOP10=('bid10', 'ask10'), TOP5=('bid5', 'ask5'))
                    for kd in kinds_depth:
                        rr = D.real_ratio(F, D.ffill(cont[defs[kd][0]] + cont[defs[kd][1]]))
                        if rr is None: var_skip[kd].append(d)
                        else: zs[kd] = rr[1]
                    zs['PROXY'] = F['zr']
                    if 'ALL' not in zs: reason = 'real_ratio (ALL) has fewer than 100 valid depth bars'
                    else:
                        ks = [k for k in kinds if k in zs or k == 'FAST']; sub = {(k, t): acc[(k, t)] for k in ks for t in ('RTH', 'GBX')}
                        score_session(sub, ks, P, n0, F, close, onsets, zs); used.append(d)
            if reason is not None: skipped.append((d, reason))
        for name, T in tsp.items(): hist[name].append(T)
        prevS = S; prevd = d
    cache_in_range = sorted(os.path.basename(p)[:10] for p in glob.glob(os.path.join(D.C2, '*.npz')) if LO <= os.path.basename(p)[:10] <= HI)
    info = [f'Part 1 sessions used (n={len(used)}): ' + ', '.join(used), f'Part 1 sessions skipped (n={len(skipped)}): ' + '; '.join(f'{d} [{r}]' for d, r in skipped),
            f'depth_cache2 files dated {LO}..{HI}: {len(cache_in_range)}; bar-file dates in that window: {sum(1 for d in dates if LO <= d <= HI)}; cache files without a bar file: ' + (', '.join(sorted(set(cache_in_range) - set(dates))) or 'none'),
            'variants skipped (real_ratio None): ' + (str(dict(var_skip)) if var_skip else 'none')]
    return acc, kinds, '\n'.join(info)

def part2():
    import unified_exit_lock as U
    assert U.Fm is Fm
    kinds = ['PROXY', 'FAST', 'PROXY&FAST']; acc = new_acc(kinds); used = []
    for X in U.explore_sessions():
        d, P, n0, F, close = X['date'], X['P'], X['n0'], X['F'], X['close']; assert d <= Fm.LAST_EXPLORE, d
        onsets = list(U.session_onsets(d, P, n0, F, close, apply_lock=False)); P = dict(P); P['date'] = d
        score_session(acc, kinds, P, n0, F, close, onsets, {'PROXY': F['zr']}); used.append(d)
        del X, P, F, onsets
    return acc, kinds, f'Part 2 explore sessions scored (n={len(used)}): {used[0]} .. {used[-1]}'

def run():
    acc1, k1, info1 = part1(('ALL', 'TOP10', 'TOP5')); print_tables('PART 1: real-depth sessions 2026-06-15..2026-10-09 (A16)', acc1, k1, info1); sys.stdout.flush(); del acc1
    acc2, k2, info2 = part2(); print_tables('PART 2: explore sessions (A16)', acc2, k2, info2)

if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else 'test'
    if st == 'test': sys.exit(0 if unit_tests() else 1)
    elif st == 'run': run()
    else: print('stage: test | run'); sys.exit(2)
