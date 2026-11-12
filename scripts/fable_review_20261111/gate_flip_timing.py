"""S8b / amendment A20 (written 2026-11-11, OUTCOME-BLIND, 0 counted tests, no ledger look): when can a day-level 'low Ratio' gate flip?
A bar's variable is divided by the median of the SAME clock hour over the previous Fm.K_PRIOR sessions that have the variable (strictly earlier, no lookahead); state = ratio below 1 (bar duration: above 1).
Table A first appearance or tenth (STAY30 by run length), Table B when the day declares itself (SOFAR vs REST at 30-minute checkpoints), Table C known before the first RTH bar.
No open/high/low/close is read after the features are computed and no simulator is called; no price move and no P&L exist in this script.
Stages: test (unit tests, synthetic data), run (Part 1 real-depth sessions, Part 2 explore sessions)."""
import sys, os, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..', '..'); VS = os.path.join(ROOT, 'scripts', 'vacuum_sim'); sys.path.insert(0, VS)
import features as Fm, v2
import level_state as L
from scipy.stats import rankdata
OPEN_RTH, GBX_END, RTH_TAIL = 56100.0, 55500.0, 600.0      # the live rule's windows (unified_exit_lock.session_onsets): RTH en >= 56100 and en <= close - 600; Globex en <= 55500
GRID = (1, 2, 3, 5, 10, 20, 30, 50); KS = 30; B = 2000; SEED = 2026111120; STAY_TH = 0.5
CHECK = tuple(57600.0 + 1800.0 * k for k in range(11))    # 10:00 .. 15:00 ET period ends (seconds since 18:00 ET)
LO, HI = '2026-06-15', '2026-10-09'

def window_mask(en, n0, close, track):
    """Bars of ONE session inside the live rule's track window. P from v2.continuous holds the previous session first; bar times repeat, so index >= n0 is part of the window definition."""
    en = np.asarray(en, float); cur = np.arange(len(en)) >= n0
    if track == 'RTH': return cur & (en >= OPEN_RTH) & (en <= close - RTH_TAIL)
    return cur & (en <= GBX_END)

def spearman(x, y):
    if len(x) < 3: return np.nan
    rx = rankdata(x); ry = rankdata(y); rx = rx - rx.mean(); ry = ry - ry.mean(); d = np.sqrt((rx * rx).sum() * (ry * ry).sum())
    return float((rx * ry).sum() / d) if d > 0 else np.nan
def spearman_boot(x, y):
    m = len(x)
    if m < 3: return np.nan, np.nan, np.nan
    D = np.random.default_rng(SEED).integers(0, m, (B, m)); rx = rankdata(x[D], axis=1); ry = rankdata(y[D], axis=1); rx = rx - rx.mean(1, keepdims=True); ry = ry - ry.mean(1, keepdims=True)
    with np.errstate(divide='ignore', invalid='ignore'): r = (rx * ry).sum(1) / np.sqrt((rx * rx).sum(1) * (ry * ry).sum(1))
    r = r[np.isfinite(r)]
    return spearman(x, y), (float(np.percentile(r, 5)) if len(r) else np.nan), (float(np.percentile(r, 95)) if len(r) else np.nan)
def ratio_boot(num, den):
    """Point estimate and 90 percent session-block interval of sum(num)/sum(den) over sessions (arrays per session)."""
    ns = len(num)
    if ns == 0 or den.sum() <= 0: return np.nan, np.nan, np.nan
    D = np.random.default_rng(SEED).integers(0, ns, (B, ns)); dd = den[D].sum(1)
    with np.errstate(divide='ignore', invalid='ignore'): r = num[D].sum(1) / dd
    r = r[np.isfinite(r)]
    return float(num.sum() / den.sum()), float(np.percentile(r, 5)), float(np.percentile(r, 95))
def overlap(a, b): return not (a[1] > b[2] or b[1] > a[2])
def fi(t, d=3): return f'{t[0]:.{d}f} [{t[1]:.{d}f}, {t[2]:.{d}f}]'

def score_window(state, valid, en_w):
    """One session's RTH window: Table A sums per run-length group and Table B shares per checkpoint. state is already False where invalid."""
    stay = L.stay_share_all(state, valid, KS); rl = L.run_length(state); elig = valid & np.isfinite(stay); gap = L.gap_inside(valid, KS)
    s0 = np.where(elig, stay, 0.0); ge = elig & (stay >= STAY_TH)
    def grp(m): return (int(m.sum()), float(s0[m].sum()), int(ge[m].sum()))
    A = {N: grp(elig & state & (rl >= N)) for N in GRID}; A['ALL'] = grp(elig); A['NOT'] = grp(elig & ~state)
    Bt = []
    for cp in CHECK:
        a = valid & (en_w <= cp); b = valid & (en_w > cp)
        Bt.append((float(state[a].mean()) if a.any() else np.nan, float(state[b].mean()) if b.any() else np.nan))
    return dict(A=A, B=Bt, share=float(state[valid].mean()) if valid.any() else np.nan, nelig=int(elig.sum()), ngap=int((gap & elig).sum()), ninvalid=int((~valid).sum()))

class Tracker:
    """One variable. kind 'LOW' (state rel < 1), 'SLOW' (rel > 1) or 'Z' (local state z <= 0, Table A only, scored on the sessions given by the caller)."""
    def __init__(self, name, kind): self.name = name; self.kind = kind; self.rth = []; self.gbx = []; self.rec = []; self.ref_only = []; self.skipped = []; self.prev_share = np.nan
    def skip(self, date, reason): self.skipped.append((date, reason)); self.prev_share = np.nan
    def process(self, date, en, n0, close, vals, force_score=None):
        rm = window_mask(en, n0, close, 'RTH'); gm = window_mask(en, n0, close, 'GBX'); hr = Fm.hour_et(en[rm]); v = np.asarray(vals, float)[rm]; hg = Fm.hour_et(en[gm]); vg = np.asarray(vals, float)[gm]
        if not np.isfinite(v).any(): self.skip(date, 'no finite value in the RTH window'); return False
        if self.kind == 'Z':
            if not force_score: self.ref_only.append(date); return False
            valid = np.isfinite(v); state = (v <= 0) & valid; r = score_window(state, valid, en[rm]); r['date'] = date; self.rec.append(r); return True
        scored = len(self.rth) >= Fm.K_PRIOR
        if scored:
            rel = L.rel_level(v, hr, L.hour_ref(self.rth)); valid = np.isfinite(rel); state = ((rel < 1) if self.kind == 'LOW' else (rel > 1)) & valid
            r = score_window(state, valid, en[rm]); r['date'] = date; r['prev'] = self.prev_share; r['gbx'] = np.nan
            if len(self.gbx) >= Fm.K_PRIOR and np.isfinite(vg).any():
                relg = L.rel_level(vg, hg, L.hour_ref(self.gbx)); vg_ok = np.isfinite(relg)
                if vg_ok.any(): r['gbx'] = float((((relg < 1) if self.kind == 'LOW' else (relg > 1)) & vg_ok)[vg_ok].mean())
            self.rec.append(r); self.prev_share = r['share']
        else: self.ref_only.append(date); self.prev_share = np.nan
        self.rth = (self.rth + [(hr, v)])[-Fm.K_PRIOR:]
        if np.isfinite(vg).any(): self.gbx = (self.gbx + [(hg, vg)])[-Fm.K_PRIOR:]
        return scored

def table_a(T, title):
    R = T.rec; print(f'\nTABLE A [{title}]: STAY30 by run length r (bars t in the state with >= {KS} scored bars after them; r = consecutive in-state bars ending at t); sessions scored {len(R)}')
    if not R: print('  no scored session'); return
    print(f'  {"group":<22}{"bars":>8}{"sessions":>9}   mean STAY30 [90% session-block]        share STAY30>=0.5 [90% session-block]')
    out = {}
    for key in list(GRID) + ['ALL', 'NOT']:
        cnt = np.array([r['A'][key][0] for r in R], float); sm = np.array([r['A'][key][1] for r in R]); ge = np.array([r['A'][key][2] for r in R], float)
        a = ratio_boot(sm, cnt); b = ratio_boot(ge, cnt); out[key] = a
        lab = {'ALL': 'ALL scored bars', 'NOT': 'bars NOT in the state'}.get(key, f'r >= {key}')
        print(f'  {lab:<22}{int(cnt.sum()):>8}{int((cnt > 0).sum()):>9}   {fi(a) if cnt.sum() else "n/a":<40}{fi(b) if cnt.sum() else "n/a"}')
    if all(np.isfinite(out[k][0]) for k in GRID):
        inside = out[10][1] <= out[1][0] <= out[10][2]; print(f'  mean STAY30 of r>=1 ({out[1][0]:.3f}) inside the interval of r>=10: {"yes" if inside else "no"}')
        print('  interval of r >= N overlaps the interval of every larger N in the grid: ' + ', '.join(f'N={N}: ' + ('yes' if all(overlap(out[N], out[M]) for M in GRID if M > N) else 'no') for N in GRID[:-1]))
    print(f'  diagnostics over the scored sessions: eligible bars {sum(r["nelig"] for r in R)}, invalid RTH-window bars {sum(r["ninvalid"] for r in R)}, eligible bars whose positional window t+1..t+{KS} holds an invalid bar {sum(r["ngap"] for r in R)}')

def table_b(T, title):
    R = T.rec; print(f'\nTABLE B [{title}]: when the day declares itself (SOFAR = share of RTH-window bars up to the checkpoint in the state, REST = share after it); sessions scored {len(R)}')
    print(f'  {"checkpoint":<11}{"n":>4}  {"Spearman SOFAR~REST [90%]":<30}  REST>=0.5 given SOFAR>=0.5: share [90%] (N)       REST>=0.5 given SOFAR<0.5: share [90%] (N)       intervals overlap')
    for k, cp in enumerate(CHECK):
        so = np.array([r['B'][k][0] for r in R]); re = np.array([r['B'][k][1] for r in R]); m = np.isfinite(so) & np.isfinite(re); so, re = so[m], re[m]
        lab = f'{int((18 + cp // 3600) % 24):02d}:{int(cp % 3600 // 60):02d} ET'
        if len(so) < 3: print(f'  {lab:<11}{len(so):>4}  too few sessions'); continue
        sp = spearman_boot(so, re); hi = so >= 0.5; hit = re >= 0.5; ids = np.random.default_rng(SEED).integers(0, len(so), (B, len(so)))
        def sh(sel):
            den = sel.astype(float); num = (sel & hit).astype(float)
            with np.errstate(divide='ignore', invalid='ignore'): r = num[ids].sum(1) / den[ids].sum(1)
            r = r[np.isfinite(r)]; p = num.sum() / den.sum() if den.sum() else np.nan
            return (p, float(np.percentile(r, 5)) if len(r) else np.nan, float(np.percentile(r, 95)) if len(r) else np.nan), int(sel.sum())
        (a, na), (b, nb) = sh(hi), sh(~hi); ov = 'n/a' if not (np.isfinite(a[1]) and np.isfinite(b[1])) else ('yes' if overlap(a, b) else 'no')
        print(f'  {lab:<11}{len(so):>4}  {fi(sp):<30}  {fi(a) if na else "n/a":<46}({na:>3})  {fi(b) if nb else "n/a":<46}({nb:>3})  {ov}')

def table_c(T, title):
    R = T.rec; print(f'\nTABLE C [{title}]: known before the first RTH bar (Spearman, 90% session-block interval)')
    for lab, key in (('Globex-window share (own prior-20 hourly reference) vs RTH share, same session', 'gbx'), ("previous session's RTH share vs today's RTH share", 'prev')):
        x = np.array([r[key] for r in R]); y = np.array([r['share'] for r in R]); m = np.isfinite(x) & np.isfinite(y); x, y = x[m], y[m]
        print(f'  {lab}: n {len(x)}  ' + (fi(spearman_boot(x, y)) if len(x) >= 3 else 'too few sessions'))

def report_tracker(T, title, full=True):
    print(f'\n=== {title} === sessions scored {len(T.rec)}; reference-only {len(T.ref_only)}; skipped {len(T.skipped)}')
    for d, why in T.skipped: print(f'    skipped {d}: {why}')
    table_a(T, title)
    if full: table_b(T, title); table_c(T, title)

# ---------------- unit tests ----------------
def unit_tests():
    ok = True
    def chk(name, cond, got=''):
        nonlocal ok
        print(('PASS ' if cond else 'FAIL ') + name + ('' if cond else f'  got {got}')); ok = ok and bool(cond)
    # window_mask on a two-session array: prev session bars repeat the same clock times
    en = np.r_[np.array([56000., 56200, 60000, 70000, 79000]), np.array([55000., 56200, 60000, 70000, 78700])]; n0 = 5
    m = window_mask(en, n0, 79200.0, 'RTH')
    chk('1 RTH mask: current-session bars only (index >= n0), en >= 56100 and en <= close-600 (78600): idx 6,7,8 in; 5 (55000) out; 9 (78700) out; the previous session bars 1..4 (same clock times) out', list(np.where(m)[0]) == [6, 7, 8], np.where(m)[0])
    chk('2 ignoring n0 would select 6 bars (so the test discriminates)', int(((en >= 56100) & (en <= 78600)).sum()) == 6)
    g = window_mask(en, n0, 79200.0, 'GBX'); chk('3 Globex mask: only the current session, en <= 55500: idx 5 only', list(np.where(g)[0]) == [5], np.where(g)[0])
    chk('4 early close 69300: RTH tail limit 68700 excludes 70000', list(np.where(window_mask(en, n0, 69300.0, 'RTH'))[0]) == [6, 7], np.where(window_mask(en, n0, 69300.0, 'RTH'))[0])
    # Spearman
    x = np.array([1., 2, 3, 4, 5, 6]); chk('5 Spearman monotone = 1, reversed = -1, ties handled (average ranks)', abs(spearman(x, x ** 3) - 1) < 1e-12 and abs(spearman(x, -x) + 1) < 1e-12 and abs(spearman(np.array([1., 1, 2, 3]), np.array([1., 2, 3, 4])) - 0.9486832980505138) < 1e-9, spearman(np.array([1., 1, 2, 3]), np.array([1., 2, 3, 4])))
    r1 = spearman_boot(x, x[::-1] ** 2 + 0.1 * x); r2 = spearman_boot(x, x[::-1] ** 2 + 0.1 * x); chk('6 bootstrap is deterministic (same seed, same result)', r1 == r2)
    p = ratio_boot(np.array([1., 2, 3]), np.array([2., 2, 2])); chk('7 ratio_boot point = sum/sum = 1.0 and the interval brackets it', abs(p[0] - 1.0) < 1e-12 and p[1] <= 1.0 <= p[2], p)
    # end-to-end tracker on a two-session synthetic series: 20 reference sessions (value 2.0 everywhere), one scored session
    T = Tracker('synthetic', 'LOW'); close = 79200.0; nb = 100; enw = 56100.0 + 60.0 * np.arange(nb); K = Fm.K_PRIOR
    for i in range(K):
        e = np.r_[enw[:3] , enw]; vv = np.r_[np.full(3, 99.0), np.full(nb, 2.0)]; sc = T.process(f'ref{i}', e, 3, close, vv)
        if sc: ok = False; print('FAIL a reference session was scored')
    chk('8 the first 20 sessions are reference-only, none scored', len(T.ref_only) == K and len(T.rec) == 0, (len(T.ref_only), len(T.rec)))
    vals = np.r_[np.full(40, 1.0), np.full(60, 3.0)]; e = np.r_[enw[:3], enw]; vv = np.r_[np.full(3, 0.001), vals]       # 3 previous-session bars with value 0.001 (LOW) that must be ignored
    sc = T.process('scored', e, 3, close, vv); r = T.rec[0]
    chk('9 the 21st session is scored', sc and len(T.rec) == 1)
    # brute-force expected values (independent loops)
    stt = vals < 2.0; cnt10 = 0; sum10 = 0.0; rl = 0; cnt1 = 0
    for t in range(nb):
        rl = rl + 1 if stt[t] else 0
        if t + KS <= nb - 1 and stt[t]:
            s = float(np.mean(stt[t + 1:t + KS + 1])); cnt1 += 1
            if rl >= 10: cnt10 += 1; sum10 += s
    chk('10 Table A r>=1 and r>=10: bar counts and STAY30 sums equal a brute-force loop (the previous-session LOW bars are ignored)', r['A'][1][0] == cnt1 and r['A'][10][0] == cnt10 and abs(r['A'][10][1] - sum10) < 1e-9, (r['A'][1], r['A'][10], cnt1, cnt10, sum10))
    chk('11 the hand value: r>=1 has 40 state bars, 70 eligible t = 0..69 so state bars t=0..39 are all eligible: count 40', r['A'][1][0] == 40 and r['A']['ALL'][0] == 70 and r['A']['NOT'][0] == 30, (r['A'][1], r['A']['ALL'], r['A']['NOT']))
    k25 = int(np.where(enw <= 57600.0)[0].max()) + 1
    chk('12 Table B at 10:00: SOFAR = 1.0 (bars 0..25 in the state), REST = 14/74', abs(r['B'][0][0] - 1.0) < 1e-12 and abs(r['B'][0][1] - (40 - k25) / (nb - k25)) < 1e-12, r['B'][0])
    chk('13 session share = 0.4; Table C previous-session share is NaN (the previous session was reference-only); Globex share NaN (no Globex bars in this synthetic)', abs(r['share'] - 0.4) < 1e-12 and np.isnan(r['prev']) and np.isnan(r['gbx']), (r['share'], r['prev'], r['gbx']))
    sc2 = T.process('scored2', e, 3, close, vv); chk('14 the next session carries prev = the scored session share 0.4', abs(T.rec[1]['prev'] - 0.4) < 1e-12, T.rec[1]['prev'])
    T.skip('gap', 'x'); T.process('after_gap', e, 3, close, vv); chk('15 a skipped session breaks the previous-session link (prev NaN)', np.isnan(T.rec[2]['prev']))
    # SLOW state flips the comparison; ties (rel == 1) are in neither state
    S = Tracker('slow', 'SLOW')
    for i in range(K): S.process(f'r{i}', e, 3, close, np.r_[np.full(3, 9.), np.full(nb, 2.0)])
    S.process('s', e, 3, close, np.r_[np.full(3, 9.), np.r_[np.full(40, 3.0), np.full(30, 2.0), np.full(30, 1.0)]]); chk('16 SLOW: state = rel > 1 (40 bars of 3.0); the 30 tie bars (rel = 1) and the 30 faster bars are not in the state', abs(S.rec[0]['share'] - 0.4) < 1e-12, S.rec[0]['share'])
    Z = Tracker('z', 'Z'); zz = np.r_[np.full(3, -5.), np.r_[np.full(10, -1.0), np.full(90, 1.0)]]; Z.process('z', e, 3, close, zz, force_score=True)
    chk('17 Z contrast: state z <= 0; 10 state bars; scored only when the caller says so', Z.rec[0]['A'][1][0] == 10 and (Z.process('z2', e, 3, close, zz, force_score=False) is False) and len(Z.rec) == 1, Z.rec[0]['A'][1])
    # Globex share (Table C input) on a two-session array: previous-session bars carry value 0.001 and must not count
    G = Tracker('gbx', 'LOW'); ge = 1000.0 + 60.0 * np.arange(120); ee = np.r_[ge[:5], enw[:5], ge, enw]; n0g = 10
    for i in range(K): G.process(f'g{i}', ee, n0g, close, np.r_[np.full(10, 0.001), np.full(120, 2.0), np.full(nb, 2.0)])
    G.process('gs', ee, n0g, close, np.r_[np.full(10, 0.001), np.r_[np.full(30, 1.0), np.full(90, 3.0)], np.full(nb, 2.0)])
    chk('18 Globex-window share = 30/120 = 0.25 from the current session only (RTH values equal their reference: share 0)', abs(G.rec[0]['gbx'] - 0.25) < 1e-12 and G.rec[0]['share'] == 0.0, (G.rec[0]['gbx'], G.rec[0]['share']))
    print('ALL PASS' if ok else 'SOME FAILED'); return ok

# ---------------- run ----------------
def part1():
    """Real-depth sessions, loaded as depth_tell2.main() lines 72 to 97 (A16): previous + current price session joined, depth = previous session's depth (or NaN) + current, forward-filled; real Ratio = EMA10(TR) / EMA10(depth)."""
    import glob, depth_tell2 as DT                       # import only: depth_tell2.main() runs under __main__ only
    srcs = {}
    for pat in ('scratch/volbars500_holdout_20261103/*.bars.tsv', 'scratch/amt_tell_live/*.split.bars.tsv', 'scratch/argon_vacuum_live/priors/*.bars.tsv'):
        for p in glob.glob(os.path.join(Fm.ROOT, pat)):
            d = os.path.basename(p)[:10]
            if '2026-04-15' <= d <= HI: srcs.setdefault(d, p)   # dates after HI are not loaded at all
    dates = sorted(srcs); assert max(dates) <= HI and '2026-11-06' not in dates
    V = {k: Tracker(k, 'LOW') for k in ('ALL', 'TOP10', 'TOP5')}; Z = Tracker('Z_ALL', 'Z'); hist = {'RTH': [], 'GBX': []}; prevS = None; prevd = None; nload = 0; allT = list(V.values()) + [Z]
    def skip_all(d, why):
        for T in allT: T.skip(d, why)
    for d in dates:
        S = Fm.load_full(srcs[d])
        if S is None: continue
        tsp = Fm.track_split(S); close = Fm.EARLY_CLOSE if d in Fm.EARLY else Fm.CLOSE; prs = {}
        for name in ('RTH', 'GBX'):
            prev = hist[name][-Fm.K_PRIOR:]
            if len(prev) >= Fm.K_PRIOR: prs[name] = Fm.priors_of(prev)
        cp = os.path.join(DT.C2, f'{d}.npz')
        if LO <= d <= HI:
            if len(prs) < 2: skip_all(d, 'fewer than 20 prior price sessions per track')
            elif not os.path.exists(cp): skip_all(d, 'no depth cache file')
            elif prevS is None: skip_all(d, 'no previous price session')
            else:
                assert LO <= d <= HI
                P, n0, reset = v2.continuous(prevS, S); F = v2.feats(P, n0, reset, prs, close); F['etr'] = Fm.ema(F['tr'])
                dc = DT.depth_arrays(S['en'], np.load(cp)); pcp = os.path.join(DT.C2, f'{prevd}.npz'); dp = DT.depth_arrays(prevS['en'], np.load(pcp)) if os.path.exists(pcp) else None
                if dc is None: skip_all(d, 'depth cache bar times do not match the price bars')
                else:
                    cont = {k: np.concatenate([dp[k] if dp is not None else np.full(len(prevS['en']), np.nan), dc[k]]) for k in dc}; nload += 1; allscored = None
                    for name, (kb, ka) in (('ALL', ('bid_all', 'ask_all')), ('TOP10', ('bid10', 'ask10')), ('TOP5', ('bid5', 'ask5'))):
                        rr = DT.real_ratio(F, DT.ffill(cont[kb] + cont[ka]))
                        if rr is None: V[name].skip(d, 'fewer than 100 valid depth bars'); 
                        else:
                            sc = V[name].process(d, P['en'], n0, close, rr[0])
                            if name == 'ALL':
                                if sc is not None: Z.process(d, P['en'], n0, close, rr[1], force_score=bool(sc))
                        if rr is None and name == 'ALL': Z.skip(d, 'ALL ratio unavailable')
                    del P, F, cont
        for name, T in tsp.items(): hist[name].append(T)
        prevS = S; prevd = d
    print(f'PART 1 real-depth sessions {LO}..{HI}: price+depth sessions loaded {nload}')
    for k in ('ALL', 'TOP10', 'TOP5'): report_tracker(V[k], f'Part 1 real Ratio {k}, state = ratio below its own hourly reference')
    report_tracker(Z, 'Part 1 contrast: local state z <= 0 of the ALL Ratio (scored on the same sessions as ALL)', full=False)

def part2():
    import unified_exit_lock as U
    V = {'PROXY_RATIO': Tracker('PROXY_RATIO', 'LOW'), 'ETR': Tracker('ETR', 'LOW'), 'DUR': Tracker('DUR', 'SLOW')}; nses = 0
    for X in U.explore_sessions():
        assert X['date'] <= Fm.LAST_EXPLORE; nses += 1; P, n0, F, close = X['P'], X['n0'], X['F'], X['close']; etr = Fm.ema(F['tr'])
        V['PROXY_RATIO'].process(X['date'], P['en'], n0, close, F['ratio']); V['ETR'].process(X['date'], P['en'], n0, close, etr); V['DUR'].process(X['date'], P['en'], n0, close, F['dur'])
        del X, P, F, etr
    print(f'\n\nPART 2 explore sessions (<= {Fm.LAST_EXPLORE}): sessions yielded by explore_sessions() {nses}')
    for k, lab in (('PROXY_RATIO', 'proxy Ratio (F[ratio]), state = below its hourly reference'), ('ETR', 'ETR (EMA10 of TR), state = below its hourly reference'), ('DUR', 'bar duration (F[dur]), state SLOW = above its hourly reference')):
        report_tracker(V[k], f'Part 2 {lab}')

if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else ''
    if st == 'test': sys.exit(0 if unit_tests() else 1)
    elif st == 'run':
        assert unit_tests(), 'unit tests must pass first'
        print(f'S8b gate_flip_timing run: STAY window {KS} bars, grid {GRID}, bootstrap {B} draws seed {SEED}, session reference length {Fm.K_PRIOR}'); part1(); part2()
    else: print('usage: gate_flip_timing.py test|run'); sys.exit(2)
