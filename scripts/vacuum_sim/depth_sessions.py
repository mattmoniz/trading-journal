"""Shared loader of the real-depth sessions (2026-06-15 .. 2026-10-09), written 2026-11-12 for S4 (amendment A18). Same steps as depth_tell2.main() lines 72 to 97,
ratio_lead.part1() and gate_flip_timing.part1() (cv-079: those three copies predate this module; they were each run once and are left as run, see docs/OPEN_THREADS.md):
bar files from the three sources, priors per track from the previous 20 sessions, previous + current session joined by v2.continuous (bar times repeat: n0 = first index
of the current session), depth = previous session's cache (or NaN) + current, aligned by position and forward-filled. A date after HI is never loaded.
Usage: for X in depth_sessions(): X = dict(date, P, n0, reset, F, close, cont, prev_len)   or   dict(date, skip=reason)."""
import os, glob
import numpy as np
import features as Fm, v2
import depth_tell2 as DT                                                     # import only: its main() runs under __main__ only

LO, HI = DT.LO, DT.HI
assert (LO, HI) == ('2026-06-15', '2026-10-09')
SOURCES = ('scratch/volbars500_holdout_20261103/*.bars.tsv', 'scratch/amt_tell_live/*.split.bars.tsv', 'scratch/argon_vacuum_live/priors/*.bars.tsv')

def depth_sessions(sources=SOURCES):
    srcs = {}
    for pat in sources:
        for p in glob.glob(os.path.join(Fm.ROOT, pat)):
            d = os.path.basename(p)[:10]
            if '2026-04-15' <= d <= HI: srcs.setdefault(d, p)              # the priors need sessions before LO; nothing after HI is loaded
    dates = sorted(srcs); assert dates and max(dates) <= HI
    hist = {'RTH': [], 'GBX': []}; prevS = None; prevd = None
    for d in dates:
        S = Fm.load_full(srcs[d])
        if S is None:
            if LO <= d <= HI: yield dict(date=d, skip='bar file empty')
            continue
        tsp = Fm.track_split(S); close = Fm.EARLY_CLOSE if d in Fm.EARLY else Fm.CLOSE; prs = {}
        for name in ('RTH', 'GBX'):
            prev = hist[name][-Fm.K_PRIOR:]
            if len(prev) >= Fm.K_PRIOR: prs[name] = Fm.priors_of(prev)
        cp = os.path.join(DT.C2, f'{d}.npz')
        if LO <= d <= HI:
            if len(prs) < 2: yield dict(date=d, skip='fewer than K_PRIOR prior sessions on a track')
            elif not os.path.exists(cp): yield dict(date=d, skip='no depth_cache2 file')
            elif prevS is None: yield dict(date=d, skip='no previous session')
            else:
                assert LO <= d <= HI, d
                Fm.L_ROC = 10; P, n0, reset = v2.continuous(prevS, S); F = v2.feats(P, n0, reset, prs, close); F['etr'] = Fm.ema(F['tr'])
                dc = DT.depth_arrays(S['en'], np.load(cp)); pcp = os.path.join(DT.C2, f'{prevd}.npz'); dp = DT.depth_arrays(prevS['en'], np.load(pcp)) if os.path.exists(pcp) else None
                if dc is None: yield dict(date=d, skip='depth cache not aligned with the bar file')
                else:
                    cont = {k: np.concatenate([dp[k] if dp is not None else np.full(len(prevS['en']), np.nan), dc[k]]) for k in dc}
                    yield dict(date=d, P=P, n0=n0, reset=reset, F=F, close=close, cont=cont, prev_len=len(prevS['en']))
        for name, T in tsp.items(): hist[name].append(T)
        prevS = S; prevd = d

def ratio_z(F, cont, kind='ALL'):
    """(ratio, z) of the real Ratio for one book definition (ALL / TOP10 / TOP5 / BID / ASK), or None when real_ratio has fewer than 100 valid depth bars."""
    cols = dict(ALL=('bid_all', 'ask_all'), TOP10=('bid10', 'ask10'), TOP5=('bid5', 'ask5'), BID=('bid_all',), ASK=('ask_all',))[kind]
    tot = cont[cols[0]] if len(cols) == 1 else cont[cols[0]] + cont[cols[1]]
    rr = DT.real_ratio(F, DT.ffill(tot))
    return None if rr is None else (rr[0], rr[1])
