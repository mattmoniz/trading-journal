"""T15 (prereg amendment A19): liquidity pull (live 500V ROC10 expansion rule), keep the live trigger, stop and hold; accept only fires that are (i) beyond the prior day's value area, (ii) on the trade's side of session VWAP, (iii) on fast tape.
STATE A = all three true at the signal bar a; STATE B = every other classified fire. Counted (one-sided, day-block bootstrap, 10,000 draws, seed 2026111119): (1) mean H30 net of A minus mean H30 net of B > 0; (2) mean H30 net of A minus mean net of the same A entries with the side flipped > 0.
Events and H30 results come from the shared onset loop and simulator (hr-022). EXPLORE only, no sealed data. RTH fires only (pop V_RTH).
Stages: test (unit tests, synthetic data) | count (events per state, NO outcome computed) | run (one pass, prints everything).   Usage: ulimit -v 5500000; ./venv/bin/python3 scripts/fable_review_20261111/vacuum_openair_fast.py <stage>
Two-session trap (v2.continuous): the arrays are previous session + current session, bar times NOT offset, n0 = first index of the current session. Previous-session bars (index < n0) are used in exactly ONE place: the 200-bar duration look-back of condition (iii), after the current session's RTH bars. Every other computation (VWAP, the bar a itself) is restricted to index >= n0."""
import sys, os, numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..', '..'); sys.path.insert(0, os.path.join(HERE, '..', 'vacuum_sim'))
import unified_exit_lock as U
import period_structure as PS
Fm = U.Fm
D = os.path.join(ROOT, 'scratch', 'fable_review_20261111'); SEED = 2026111119; NB = 10000; LOOKBACK = 200   # 200 = A19's own window length (the note's lookback), not a cutoff
LEVELS_CSV = os.path.join(ROOT, 'scratch', 'vacuum_ml_20261110', 'pd_levels.csv')   # the cache vacuum_location.py reads (level_prices PD_POC / PD_VAH / PD_VAL per trade date)
H1030, H1200, H1400 = 59400.0, 64800.0, 72000.0   # seconds after 18:00 ET: 10:30, 12:00, 14:00 (A19's clock blocks; 16:00 = Fm.CLOSE)
BLOCKS = ('to 10:30', '10:30-12:00', '12:00-14:00', '14:00-close')

def load_levels():
    """{(date, name): price} for dates up to LAST_EXPLORE only (the lookup vacuum_location.py builds)."""
    L = pd.read_csv(LEVELS_CSV); L = L[L.d <= Fm.LAST_EXPLORE]; assert L.d.max() <= Fm.LAST_EXPLORE
    return {(r.d, r.n): float(r.p) for r in L.itertuples() if r.p == r.p}

def rth_flags(en, n0):
    """Per bar: START time (= previous bar's end; the first bar of the current session has none) at or after OPEN and END time at or below CLOSE. Same start-time convention as period_structure.rth_vwap."""
    st = np.r_[-1.0, en[:-1]]; st[n0] = -1.0
    return (st >= Fm.OPEN) & (en <= Fm.CLOSE)

def lookback_median(en, dur, a, n0, W=LOOKBACK):
    """A19 (iii): median duration of the W RTH bars before a (index < a): the current session's RTH bars first (most recent first), then the previous session's RTH bars (index < n0, most recent first), never Globex. None if fewer than W exist."""
    rth = rth_flags(en, n0); cur = np.where(rth[n0:a])[0] + n0; prev = np.where(rth[:n0])[0]
    pick = np.r_[cur[::-1], prev[::-1]][:W].astype(int)
    if len(pick) < W: return None
    return float(np.median(dur[pick]))

def classify(en, dur, h, l, c, a, n0, s, lev):
    """Returns dict(state 'A'/'B'/None, reason, i, ii, iii). lev = dict with PD_VAH / PD_VAL / PD_POC for the trade date (missing keys = unclassified). VWAP via period_structure.rth_vwap (current session only, index n0..a); previous-session bars enter only through lookback_median."""
    poc, vah, val = lev.get('PD_POC'), lev.get('PD_VAH'), lev.get('PD_VAL'); no_lev = poc is None or vah is None or val is None
    med = lookback_median(en, dur, a, n0); no_lb = med is None; vw = PS.rth_vwap(en, h, l, c, a, n0)
    if no_lev or no_lb or vw is None:
        return dict(state=None, reason='both' if (no_lev and no_lb) else 'level_missing' if no_lev else 'lookback_lt200' if no_lb else 'no_vwap_bar', i=None, ii=None, iii=None)
    px = float(c[a]); i = bool(px > max(vah, poc)) if s == 1 else bool(px < min(val, poc)); ii = bool(px > vw) if s == 1 else bool(px < vw); iii = bool(dur[a] <= med)
    return dict(state='A' if (i and ii and iii) else 'B', reason='', i=i, ii=ii, iii=iii)

def collect(outcomes):
    """One pass over the locked live RTH population. count (outcomes=False): classification only, no simulator is called. run (outcomes=True): H30 and the side-flipped net are computed for state A, H30 for state B; only scalars are kept per fire."""
    LV = load_levels(); rows = []
    for o in U.vacuum_onsets():
        assert o['date'] <= Fm.LAST_EXPLORE, o['date']
        if o['pop'] != 'V_RTH': continue
        a, s, n0 = o['a'], o['s'], o['n0']; en = o['en']; assert a >= n0
        lev = {nm: LV[(o['date'], nm)] for nm in ('PD_VAH', 'PD_VAL', 'PD_POC') if (o['date'], nm) in LV}
        k = classify(en, o['dur'], o['h'], o['l'], o['c'], a, n0, s, lev); t = float(en[a])
        r = dict(date=o['date'], a=a, s=s, state=k['state'], reason=k['reason'], i=k['i'], ii=k['ii'], iii=k['iii'], en_a=t, block=0 if t < H1030 else 1 if t < H1200 else 2 if t < H1400 else 3, h30=np.nan, flip=np.nan)
        if outcomes and k['state'] is not None:
            r['h30'] = U.sim_vac(o['o'], o['h'], o['l'], o['c'], o['ei'], o['last'], s, o['sd'], None)[0]
            if k['state'] == 'A': r['flip'] = U.sim_vac(o['o'], o['h'], o['l'], o['c'], o['ei'], o['last'], -s, o['sd'], None)[0]
        rows.append(r)
    return rows

def count(rows):
    T = pd.DataFrame(rows); print('COUNT (no net computed). Explore 2023-04-04..2025-05-16, locked live RTH population (vacuum_onsets, pop V_RTH), A19 states')
    print(f"RTH fires {len(T)} on {T.date.nunique()} days; longs {int((T.s == 1).sum())} shorts {int((T.s == -1).sum())}")
    for st in ('A', 'B'): g = T[T.state == st]; print(f"state {st}: N {len(g)} on {g.date.nunique()} days (longs {int((g.s == 1).sum())} shorts {int((g.s == -1).sum())})")
    u = T[T.state.isna()]; print(f"unclassified: N {len(u)} on {u.date.nunique()} days")
    for rs in ('level_missing', 'lookback_lt200', 'both', 'no_vwap_bar'): g = u[u.reason == rs]; print(f"   reason {rs}: N {len(g)} on {g.date.nunique()} days")
    cl = T[T.state.notna()]; print('classified fires by (i open air, ii VWAP side, iii fast tape):')
    for i in (True, False):
        for ii in (True, False):
            for iii in (True, False): g = cl[(cl.i == i) & (cl.ii == ii) & (cl.iii == iii)]; print(f"   i={int(i)} ii={int(ii)} iii={int(iii)}: N {len(g)} on {g.date.nunique()} days")

def mean(x): return float(np.mean(x)) if len(x) else float('nan')

def tab(R, lab):
    """Descriptive line of one subset of classified fires: state A against state B, and A against its side-flipped twin."""
    A = R[R.state == 'A']; B = R[R.state == 'B']
    return f"{lab}: A N {len(A)} ({A.date.nunique()}d) mean {mean(A.h30):+.2f} | B N {len(B)} ({B.date.nunique()}d) mean {mean(B.h30):+.2f} | A-B {mean(A.h30) - mean(B.h30):+.2f} | A flipped mean {mean(A.flip):+.2f} | A-flip {mean(A.h30 - A.flip):+.2f}"

def day_cols(R, di, nd):
    """Per-day sums: 0 A net, 1 A count, 2 B net, 3 B count, 4 sum(A net - A flipped net)."""
    cols = np.zeros((nd, 5)); a = (R.state == 'A').values; b = ~a; h = R.h30.values; fl = R.flip.values
    np.add.at(cols[:, 0], di[a], h[a]); np.add.at(cols[:, 1], di[a], 1.0); np.add.at(cols[:, 2], di[b], h[b]); np.add.at(cols[:, 3], di[b], 1.0); np.add.at(cols[:, 4], di[a], h[a] - fl[a])
    return cols

def run_tests(R):
    ud = np.sort(R.date.unique()); nd = len(ud); pos = {d: i for i, d in enumerate(ud)}; di = R.date.map(pos).values; cols = day_cols(R, di, nd); hh = np.array([d <= ud[nd // 2 - 1] for d in ud])
    def sf(M, i, j): return M[..., i] / M[..., j]
    tests = (('(1) A minus B mean H30 net > 0', lambda M: sf(M, 0, 1) - sf(M, 2, 3)), ('(2) A minus A-side-flipped mean net > 0', lambda M: sf(M, 4, 1)))
    rng = np.random.default_rng(SEED); idx = rng.integers(0, nd, size=(NB, nd)); res = []; extra = {}
    with np.errstate(divide='ignore', invalid='ignore'):
        for lab, f in tests:
            obs = float(f(cols.sum(0))); bs = np.concatenate([f(cols[idx[k:k + 500]].sum(1)) for k in range(0, NB, 500)]); nn = int(np.isnan(bs).sum()); ok = ~np.isnan(bs)
            p = float(np.mean(bs[ok] <= 0)); h1, h2 = float(f(cols[hh].sum(0))), float(f(cols[~hh].sum(0))); se = bs[ok].std()
            print(f"TEST {lab}: {obs:+.2f} pt, 90% day-block [{np.percentile(bs[ok], 5):+.2f}, {np.percentile(bs[ok], 95):+.2f}], p {p:.4f} | halves {h1:+.2f} / {h2:+.2f} | boot se {se:.2f} (MDE ~{2.12 * se:.2f}) | days {nd}, draws {NB}, undefined draws {nn}"); res.append((p, lab, obs, h1, h2))
        fa = lambda M: sf(M, 0, 1); bs = np.concatenate([fa(cols[idx[k:k + 500]].sum(1)) for k in range(0, NB, 500)]); ok = ~np.isnan(bs); obs = float(fa(cols.sum(0)))
        print(f"A mean net against zero: {obs:+.2f} pt per trade (N {int(cols[:, 1].sum())}), 90% day-block [{np.percentile(bs[ok], 5):+.2f}, {np.percentile(bs[ok], 95):+.2f}], 95% [{np.percentile(bs[ok], 2.5):+.2f}, {np.percentile(bs[ok], 97.5):+.2f}], share of draws <= 0 {np.mean(bs[ok] <= 0):.4f}, undefined draws {int((~ok).sum())}")
    res.sort(); adj = 0
    for i, (p, lab, obs, h1, h2) in enumerate(res):
        adj = max(adj, min(1, p * (2 - i))); same = np.sign(h1) == np.sign(h2)
        print(f"   Holm: {lab}: p {p:.4f} adjusted {adj:.4f} same-sign halves {same} -> {'LEAD' if adj < .10 and same else 'NOT SHOWN'}")

def describe(T):
    R = T[T.state.notna()].reset_index(drop=True); ud = np.sort(R.date.unique()); print(f"\n=== DESCRIPTIVE (classified fires {len(R)} on {len(ud)} days) ===")
    print(tab(R, 'all'))
    A = R[R.state == 'A']; ds = A.groupby('date').h30.sum().sort_values(ascending=False); top = list(ds.index[:5]); K = R[~R.date.isin(top)]
    print(f"   without the 5 best A days ({', '.join(top)}): " + tab(K, 'rest'))
    print('2 x 2 x 2 of the three conditions (classified fires; mean H30 net):')
    for i in (True, False):
        for ii in (True, False):
            for iii in (True, False): g = R[(R.i == i) & (R.ii == ii) & (R.iii == iii)]; print(f"   i={int(i)} ii={int(ii)} iii={int(iii)}: N {len(g)} on {g.date.nunique()} days, mean net {mean(g.h30):+.2f}")
    for sd_, nm in ((1, 'long'), (-1, 'short')): print('   ' + tab(R[R.s == sd_], 'side ' + nm))
    for y, g in R.groupby(R.date.str[:4]): print('   ' + tab(g, 'year ' + y))
    for b, nm in enumerate(BLOCKS): print('   ' + tab(R[R.block == b], 'clock ' + nm))
    half = R.date <= ud[len(ud) // 2 - 1]; print('   ' + tab(R[half], 'first half of days')); print('   ' + tab(R[~half], 'second half of days'))
    u = T[T.state.isna()]; print(f"unclassified N by reason: level_missing {int((u.reason == 'level_missing').sum())} lookback_lt200 {int((u.reason == 'lookback_lt200').sum())} both {int((u.reason == 'both').sum())} no_vwap_bar {int((u.reason == 'no_vwap_bar').sum())} (total {len(u)})")

def run():
    T = pd.DataFrame(collect(True)); T.to_csv(os.path.join(D, 'openair_fast_events.csv'), index=False); assert T.date.max() <= Fm.LAST_EXPLORE
    print(f"RUN: explore 2023-04-04..2025-05-16, seed {SEED}, {NB} day-block draws, cost 2.0 pt, RTH fires {len(T)} (classified {int(T.state.notna().sum())}, state A {int((T.state == 'A').sum())}, state B {int((T.state == 'B').sum())})")
    R = T[T.state.notna()].reset_index(drop=True); run_tests(R); describe(T)

# ---------------------------------------------------------------- unit tests (synthetic arrays)
def _expected_pick(en, a, n0, W=LOOKBACK):
    """Independent re-derivation of the look-back set: walk backwards from a-1, current session first (index >= n0), then the previous session (index < n0); a bar qualifies when its own start (previous bar's end) >= OPEN and its end <= CLOSE; the first bar of a session has no start."""
    got = []
    for i in list(range(a - 1, n0 - 1, -1)) + list(range(n0 - 1, -1, -1)):
        first = (i == n0) or (i == 0)
        if first: continue
        if en[i - 1] >= Fm.OPEN and en[i] <= Fm.CLOSE: got.append(i)
        if len(got) == W: break
    return got

def _session(g, m, tail, rng, base=100.0):
    """One synthetic session: g Globex bars (end times 1000, 2000, ...), m RTH bars (step 60 s from 09:30 + 60), tail bars after 16:00. Returns en, dur, o, h, l, c. Globex and after-close durations are 1e6 (wild)."""
    en = np.r_[np.arange(1, g + 1) * 1000.0, Fm.OPEN + np.arange(1, m + 1) * 60.0, Fm.CLOSE + 100.0 * np.arange(1, tail + 1)]; n = len(en)
    dur = np.r_[np.full(g, 1e6), rng.uniform(1.0, 50.0, m), np.full(tail, 1e6)]
    c = np.full(n, base); return en, dur, c.copy(), c.copy(), c.copy(), c

def unit_tests():
    rng = np.random.default_rng(7); ok = []
    def chk(name, cond, got=''):
        assert cond, (name, got); ok.append(name)
    # --- 1. look-back median: two sessions, current session has FEWER than 200 RTH bars before a -> fills from the previous session's RTH bars only
    pe, pd_, po, ph, pl, pc = _session(120, 300, 2, rng, 100.0); ce, cd, co, ch, cl, cc = _session(50, 60, 0, rng, 100.0)
    en = np.r_[pe, ce]; dur = np.r_[pd_, cd]; n0 = len(pe); a = n0 + 50 + 59       # a = the last bar of the session (index n0+109): 58 qualifying cur RTH bars before it (the first RTH bar starts at 50000 < 09:30)
    pick = _expected_pick(en, a, n0); chk('1a expected pick: 58 current + 142 previous RTH bars', len(pick) == 200 and sum(1 for i in pick if i >= n0) == 58 and all(i < len(pe) for i in pick if i < n0), (len(pick), sum(1 for i in pick if i >= n0)))
    chk('1b no Globex / after-close / straddling bar is picked', all(dur[i] < 1e5 for i in pick))
    m0 = lookback_median(en, dur, a, n0); chk('1c median equals the independent derivation', abs(m0 - float(np.median(dur[pick]))) < 1e-12, (m0, np.median(dur[pick])))
    d2 = dur.copy(); d2[:n0][dur[:n0] >= 1e5] = 5.0; chk('1d previous-session Globex / after-close durations changed to 5.0: look-back median unchanged', lookback_median(en, d2, a, n0) == m0)
    d3 = dur.copy(); d3[n0:][dur[n0:] >= 1e5] = 5.0; chk('1e current-session Globex durations changed: unchanged', lookback_median(en, d3, a, n0) == m0)
    d4 = dur.copy(); oldest = [i for i in range(len(pe)) if i not in pick and rth_flags(en, n0)[i]]; d4[oldest] = 777.0
    chk('1f previous-session RTH bars NOT in the 200 (older ones) changed: unchanged', len(oldest) > 0 and lookback_median(en, d4, a, n0) == m0, len(oldest))
    pp = [i for i in pick if i < n0]
    d6 = dur.copy(); d6[pp] = 1e5; chk('1h all previous-session picked bars set wild: median differs (they are used)', lookback_median(en, d6, a, n0) != m0)
    chk('1i bar a itself and later bars are not in the look-back', a not in pick and all(i < a for i in pick))
    # current session alone (n0 = 0): 58 qualifying bars < 200 -> None
    chk('1j no previous session and fewer than 200 RTH bars -> None', lookback_median(ce, cd, 50 + 59, 0) is None)
    # --- 2. current session has >= 200 RTH bars before a: previous session is not read at all
    ce2, cd2, co2, ch2, cl2, cc2 = _session(50, 260, 0, rng, 100.0); en2 = np.r_[pe, ce2]; dur2 = np.r_[pd_, cd2]; a2 = n0 + 50 + 259
    pk2 = _expected_pick(en2, a2, n0); chk('2a all 200 picks are current-session bars', len(pk2) == 200 and all(i >= n0 for i in pk2))
    mm = lookback_median(en2, dur2, a2, n0); dz = dur2.copy(); dz[:n0] = 123456.0; chk('2b every previous-session duration changed: unchanged', lookback_median(en2, dz, a2, n0) == mm and abs(mm - float(np.median(dur2[pk2]))) < 1e-12)
    ez = en2.copy(); ez[:n0] = 99999.0; chk('2c previous-session end times garbled: unchanged', lookback_median(ez, dur2, a2, n0) == mm)
    # --- 3. classify: truth table, long and short, with a two-session array whose previous session is wild in price
    LEV = dict(PD_VAH=102.0, PD_VAL=98.0, PD_POC=100.0)
    def build(side, c_a, cur_c, d_a):
        pe_, pd__, po_, ph_, pl_, pc_ = _session(120, 300, 2, np.random.default_rng(3), 100.0); ph_[:] = 1000.0; pl_[:] = -1000.0; pc_[:] = 1000.0     # wild previous-session prices: any use in the VWAP would be seen
        ce_, cd_, co_, ch_, cl_, cc_ = _session(50, 60, 0, np.random.default_rng(4), 100.0); dd = np.r_[pd__, cd_]; e_ = np.r_[pe_, ce_]; h_ = np.r_[ph_, ch_]; l_ = np.r_[pl_, cl_]; c_ = np.r_[pc_, cc_]; n0_ = len(pe_); a_ = n0_ + 50 + 59
        rthc = np.where(rth_flags(e_, n0_))[0]; rthc = rthc[(rthc >= n0_) & (rthc < a_)]; c_[rthc] = cur_c; h_[rthc] = cur_c; l_[rthc] = cur_c; c_[a_] = c_a; h_[a_] = c_a; l_[a_] = c_a; dd = dd.copy(); dd[a_] = d_a
        return e_, dd, h_, l_, c_, a_, n0_
    def cls(side, c_a, cur_c, d_a, lev=LEV):
        e_, dd, h_, l_, c_, a_, n0_ = build(side, c_a, cur_c, d_a); return classify(e_, dd, h_, l_, c_, a_, n0_, side, lev), (e_, dd, h_, l_, c_, a_, n0_)
    # the look-back durations are uniform(1, 50) in the current session plus the previous session's: dur 0.5 is below every one of them, dur 60 above every one
    for side, c_hi, c_in, c_vw in ((1, 105.0, 101.0, 110.0), (-1, 95.0, 99.0, 90.0)):
        k, _ = cls(side, c_hi, 100.0, 0.5); chk(f'3a side {side}: open air, VWAP side, fast -> A', k['state'] == 'A' and k['i'] and k['ii'] and k['iii'], k)
        k, _ = cls(side, c_hi, 100.0, 60.0); chk(f'3b side {side}: slow bar -> B (iii false only)', k['state'] == 'B' and k['i'] and k['ii'] and not k['iii'], k)
        k, _ = cls(side, c_in, 100.0, 0.5); chk(f'3c side {side}: inside the value area / not beyond POC -> B (i false)', k['state'] == 'B' and not k['i'], k)
        k, _ = cls(side, c_hi, c_vw, 0.5); chk(f'3d side {side}: VWAP on the other side of the close -> B (ii false)', k['state'] == 'B' and k['i'] and not k['ii'] and k['iii'], k)
        k, _ = cls(side, c_in, c_vw, 60.0); chk(f'3e side {side}: all three false -> B', k['state'] == 'B' and not (k['i'] or k['ii'] or k['iii']), k)
    k, _ = cls(1, 101.5, 100.0, 0.5, dict(PD_VAH=101.0, PD_VAL=98.0, PD_POC=102.0)); chk('3f long above VAH but below POC -> i false (beyond max(VAH, POC))', not k['i'] and k['state'] == 'B', k)
    k, _ = cls(-1, 98.5, 100.0, 0.5, dict(PD_VAH=102.0, PD_VAL=99.0, PD_POC=98.0)); chk('3g short below VAL but above POC -> i false (beyond min(VAL, POC))', not k['i'] and k['state'] == 'B', k)
    k, _ = cls(1, 102.0, 100.0, 0.5); chk('3h close equal to VAH -> i false (strict)', not k['i'], k)
    # unclassified reasons
    k, _ = cls(1, 105.0, 100.0, 0.5, dict(PD_VAH=102.0, PD_VAL=98.0)); chk('3i a missing level -> unclassified level_missing', k['state'] is None and k['reason'] == 'level_missing', k)
    # previous session fully absent (n0 = 0) -> fewer than 200 -> unclassified; both
    e_, dd, h_, l_, c_, a_, n0_ = build(1, 105.0, 100.0, 0.5); kk = classify(e_[n0_:], dd[n0_:], h_[n0_:], l_[n0_:], c_[n0_:], a_ - n0_, 0, 1, LEV); chk('3j fewer than 200 RTH bars -> unclassified lookback_lt200', kk['state'] is None and kk['reason'] == 'lookback_lt200', kk)
    kk = classify(e_[n0_:], dd[n0_:], h_[n0_:], l_[n0_:], c_[n0_:], a_ - n0_, 0, 1, dict(PD_VAH=1.0)); chk('3k both missing -> reason both', kk['reason'] == 'both', kk)
    # --- 4. restriction to index >= n0: previous-session prices and times change nothing in the VWAP / classification; previous durations change it only through the look-back
    k0, (e_, dd, h_, l_, c_, a_, n0_) = cls(1, 105.0, 100.0, 0.5)
    h2_, l2_, c2_ = h_.copy(), l_.copy(), c_.copy(); h2_[:n0_] = 5.0; l2_[:n0_] = -5.0; c2_[:n0_] = 3.0
    chk('4a previous-session prices changed: identical classification (VWAP and close read index >= n0 only)', classify(e_, dd, h2_, l2_, c2_, a_, n0_, 1, LEV) == k0)
    vw = PS.rth_vwap(e_, h_, l_, c_, a_, n0_); chk('4b VWAP equals the mean typical price of the current-session RTH bars only', abs(vw - float(np.mean([(h_[i] + l_[i] + c_[i]) / 3 for i in range(n0_, a_ + 1) if i > n0_ and e_[i - 1] >= Fm.OPEN]))) < 1e-12 and vw < 105.0, vw)
    # --- 5. no lookahead: everything after the signal bar changed -> same classification
    e3, d3_, h3_, l3_, c3_ = e_.copy(), dd.copy(), h_.copy(), l_.copy(), c_.copy(); e3[a_ + 1:] = 1e9; d3_[a_ + 1:] = 1e9; h3_[a_ + 1:] = 1e9; l3_[a_ + 1:] = -1e9; c3_[a_ + 1:] = 1e9
    chk('5a bars after the signal bar altered: identical classification', classify(e3, d3_, h3_, l3_, c3_, a_, n0_, 1, LEV) == k0)
    a_mid = a_ - 20; e4, d4_, h4_, l4_, c4_ = e_.copy(), dd.copy(), h_.copy(), l_.copy(), c_.copy(); e4[a_mid + 1:] = np.maximum(e4[a_mid + 1:], 1.0) + 7.0; d4_[a_mid + 1:] = 3.0; c4_[a_mid + 1:] = 500.0; h4_[a_mid + 1:] = 500.0
    chk('5b the same for a mid-session signal bar (a - 20): classification identical', classify(e_, dd, h_, l_, c_, a_mid, n0_, 1, LEV) == classify(e4, d4_, h4_, l4_, c4_, a_mid, n0_, 1, LEV))
    # --- 6. the simulator and the side flip (shared sim_vac): rising path stops the short, holds the long
    o6, h6, l6, c6 = U._bars({3: (100, 106, 99.5, 105)}, 20); o6[1] = 100.0
    nl = U.sim_vac(o6, h6, l6, c6, 1, 5, 1, 5.0, None)[0]; ns = U.sim_vac(o6, h6, l6, c6, 1, 5, -1, 5.0, None)[0]
    chk('6a flipped side is the same entry with the opposite side: long -2.00 (held to c[5] = 100), short stopped at 105 + 0.25: -7.25', abs(nl + 2.0) < 1e-9 and abs(ns + 7.25) < 1e-9, (nl, ns))
    # --- 7. per-day sums feed the tests: A-B and A-flip from day_cols equal the direct values
    T = pd.DataFrame(dict(date=['d1', 'd1', 'd2', 'd2', 'd3', 'd3'], state=['A', 'B', 'A', 'B', 'B', 'A'], h30=[4.0, 1.0, -2.0, 3.0, 5.0, 0.0], flip=[-1.0, np.nan, 2.0, np.nan, np.nan, -3.0]))
    ud = np.sort(T.date.unique()); di = T.date.map({d: i for i, d in enumerate(ud)}).values; cs = day_cols(T, di, len(ud)).sum(0)
    chk('7a day_cols: A-B', abs(cs[0] / cs[1] - cs[2] / cs[3] - (T[T.state == 'A'].h30.mean() - T[T.state == 'B'].h30.mean())) < 1e-12)
    chk('7b day_cols: A minus flipped A', abs(cs[4] / cs[1] - (T[T.state == 'A'].h30 - T[T.state == 'A'].flip).mean()) < 1e-12)
    print(f'unit tests: {len(ok)} of {len(ok)} pass')

if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else 'test'
    if st == 'test': unit_tests()
    elif st == 'count': count(collect(False))
    elif st == 'run': run()
    else: print('stage: test | count | run'); sys.exit(2)
