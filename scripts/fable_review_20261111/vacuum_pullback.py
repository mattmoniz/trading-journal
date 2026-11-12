"""T13 (prereg amendment A15): liquidity pull (live 500V ROC10 expansion rule). PB = wait for ROC10 to cool (s x ROC10 <= 0) and bounce (s x ROC10 > 0) inside the live hold length (30 bars), then enter at the next open.
DELAY control (hr-042), FLIP placebo, FIRST-in-run vs LATER. Source: Argon fix 4 relayed by the user 2026-11-11. Events and H30 results come from the shared onset loop and simulator (hr-022). EXPLORE only, no sealed data.
Stages: test (unit tests, synthetic data) | count (events per group, NO outcome computed) | run (one pass, prints everything).   Usage: ulimit -v 5500000; ./venv/bin/python3 scripts/fable_review_20261111/vacuum_pullback.py <stage>
No function here takes n0: every window starts at the signal bar a (>= n0 by construction of the onset loop) and runs forward to the flat bar, so nothing reads the previous session; unit test 11 proves it on a two-session array."""
import sys, os, numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..', '..'); sys.path.insert(0, os.path.join(HERE, '..', 'vacuum_sim'))
import unified_exit_lock as U
D = os.path.join(ROOT, 'scratch', 'fable_review_20261111'); SEED = 2026111115; NB = 10000; NDRAW = 20; WAIT = 30   # WAIT = the live hold length (A15: no new number); NDRAW, NB, SEED fixed by A15

def find_pb(roc, s, a, flat):
    """A15 PB: COOL = first bar b in a+1..hi with s*roc[b] <= 0, hi = min(a+WAIT, flat-1); BOUNCE = first bar b2 in b+1..hi with s*roc[b2] > 0. Returns (b, b2) or None (a NaN roc is neither)."""
    hi = min(a + WAIT, flat - 1); b = None
    for t in range(a + 1, hi + 1):
        if s * roc[t] <= 0: b = t; break
    if b is None: return None
    for t in range(b + 1, hi + 1):
        if s * roc[t] > 0: return b, t
    return None

def pb_trade(o, h, l, c, etr, s, b2, flat):
    """Enter at the open of b2+1, side s, stop 2.5 x ETR[b2], exit 30 bars after the entry bar's signal bar b2 or at the flat bar: sim_vac(o,h,l,c, b2+1, min(b2+30, flat), s, 2.5*etr[b2])."""
    return U.sim_vac(o, h, l, c, b2 + 1, min(b2 + WAIT, flat), s, 2.5 * float(etr[b2]), None)[0]

def delay_trade(o, h, l, c, etr, s, a, flat, d):
    """DELAY control: enter at the open of a+1+d with side s, stop 2.5 x ETR[a+d], 30 bars (from a+d) or flat; None if a+1+d > flat-1."""
    ei = a + 1 + d
    if ei > flat - 1: return None
    return U.sim_vac(o, h, l, c, ei, min(a + d + WAIT, flat), s, 2.5 * float(etr[a + d]), None)[0]

class FirstLater:
    """FIRST = no earlier locked fire of this (session date, track), or the previous one had the opposite side; else LATER. Fed in the order the onset loop yields."""
    def __init__(self): self.last = {}
    def label(self, date, pop, s):
        prev = self.last.get((date, pop)); self.last[(date, pop)] = s
        return 'FIRST' if prev is None or prev != s else 'LATER'

def unit_tests():
    n = 60; z = np.zeros(n); o = np.full(n, 100.0); h = np.full(n, 100.5); l = np.full(n, 99.5); c = np.full(n, 100.0); etr = np.full(n, 2.0)
    r = z.copy(); r[10] = 5; r[11] = 3; r[12] = 2; r[13] = -1; r[14] = 0.5; r[15] = 2          # long: signal bar 10; roc 3,2 stay positive, 13 is the first cool bar, 14 is the bounce
    assert find_pb(r, 1, 10, 50) == (13, 14), find_pb(r, 1, 10, 50)
    r2 = z.copy(); r2[10] = 5; r2[11:] = 1; r2[13] = 0.0; r2[14:] = -1                          # cool at 13 (zero counts as cool), never positive again
    assert find_pb(r2, 1, 10, 50) is None
    r3 = z.copy(); r3[10] = 5; r3[11:40] = 1                                                    # never cools
    assert find_pb(r3, 1, 10, 50) is None
    r4 = z.copy(); r4[11] = 1; r4[12] = 1; r4[13] = -1; r4[14] = 1                              # cool 13, bounce 14, wait window a=10 .. min(40, flat-1)
    assert find_pb(r4, 1, 10, 15) == (13, 14); assert find_pb(r4, 1, 10, 14) is None            # flat=14: window ends at 13, the bounce bar is cut; flat=15: bounce at 14 = flat-1 is allowed
    r5 = z.copy(); r5[11] = -1; r5[45] = 1                                                      # bounce beyond a+30 is cut by the 30-bar wait even though flat is far away
    assert find_pb(r5, 1, 10, 55) is None; r5[40] = 1; assert find_pb(r5, 1, 10, 55) == (11, 40)
    rs = z.copy(); rs[10] = -5; rs[11] = -3; rs[12] = 0.5; rs[13] = -1                          # short: cool when roc >= 0 (bar 12), bounce when roc < 0 (bar 13)
    assert find_pb(rs, -1, 10, 50) == (12, 13)
    rn = z.copy(); rn[11] = np.nan; rn[12] = -1; rn[13] = np.nan; rn[14] = 1                    # NaN is neither cool nor bounce
    assert find_pb(rn, 1, 10, 50) == (12, 14)
    # trade mechanics on a path: entry at open of b2+1, stop 2.5 x ETR[b2] (= 5), cost 2
    o2, h2, l2, c2 = U._bars({15: (100, 100.5, 99.5, 100), 16: (101, 103, 100.5, 102)}, 60)
    assert abs(pb_trade(o2, h2, l2, c2, etr, 1, 14, 59) - U.sim_vac(o2, h2, l2, c2, 15, 44, 1, 5.0, None)[0]) < 1e-12
    assert abs(pb_trade(o2, h2, l2, c2, etr, 1, 14, 30) - U.sim_vac(o2, h2, l2, c2, 15, 30, 1, 5.0, None)[0]) < 1e-12   # cut by the flat bar
    o3, h3, l3, c3 = U._bars({16: (100, 100.5, 90, 91)}, 60); assert abs(pb_trade(o3, h3, l3, c3, etr, 1, 14, 59) - (-5.25 - 2.0)) < 1e-9   # stop hit: fills at stop minus 0.25 slippage? (sim_vac convention)
    # DELAY control never enters after flat-1
    for flat in range(12, 45):
        for d in range(0, 41):
            res = delay_trade(o, h, l, c, etr, 1, 10, flat, d)
            if 10 + 1 + d > flat - 1: assert res is None, (flat, d)
            else: assert res is not None, (flat, d)
    assert delay_trade(o, h, l, c, etr, 1, 10, 30, 18) is not None and delay_trade(o, h, l, c, etr, 1, 10, 30, 19) is None
    # FIRST / LATER: side change, same side, session change, track change
    fl = FirstLater(); got = [fl.label(d, p, s) for d, p, s in (('d1', 'V_RTH', 1), ('d1', 'V_RTH', 1), ('d1', 'V_RTH', -1), ('d1', 'V_RTH', -1), ('d1', 'V_RTH', 1), ('d1', 'V_GBX', 1), ('d2', 'V_RTH', 1), ('d2', 'V_RTH', 1), ('d1', 'V_GBX', 1))]
    assert got == ['FIRST', 'LATER', 'FIRST', 'LATER', 'FIRST', 'FIRST', 'FIRST', 'LATER', 'LATER'], got
    # two-session array: a previous session of wild values in front changes nothing once all indices are shifted
    k = 25; rr = np.r_[np.full(k, 9.0), r]; oo = np.r_[np.full(k, 5.0), o2]; hh_ = np.r_[np.full(k, 900.0), h2]; ll = np.r_[np.full(k, -900.0), l2]; cc = np.r_[np.full(k, 7.0), c2]; ee = np.r_[np.full(k, 30.0), etr]
    assert find_pb(rr, 1, 10 + k, 50 + k) == (13 + k, 14 + k)
    assert abs(pb_trade(oo, hh_, ll, cc, ee, 1, 14 + k, 59 + k) - pb_trade(o2, h2, l2, c2, etr, 1, 14, 59)) < 1e-12
    assert abs(delay_trade(oo, hh_, ll, cc, ee, 1, 10 + k, 40 + k, 3) - delay_trade(o2, h2, l2, c2, etr, 1, 10, 40, 3)) < 1e-12
    print('unit tests: 11 of 11 pass')

TRAIL = 2 * WAIT   # control and PB entries never read beyond a + 2 x WAIT (b2 <= a+30, last <= b2+30): the stored slice is a .. min(flat, a+60)

def collect(outcomes):
    """One pass over the locked live population. count (outcomes=False): events and fills only, no simulator is called. run (outcomes=True): H30, PB, FLIP computed; per fire only scalars and a <=61-bar slice are kept."""
    rows, keep, fl = [], [], FirstLater()
    for o in U.vacuum_onsets():
        assert o['date'] <= U.Fm.LAST_EXPLORE, o['date']
        a, s, flat, en = o['a'], o['s'], o['flat'], o['en']; pb = find_pb(o['roc'], s, a, flat)
        r = dict(date=o['date'], pop=o['pop'], a=a, s=s, flat=flat, hhmm=int(en[a] // 60), lab=fl.label(o['date'], o['pop'], s), filled=pb is not None,
                 b=pb[0] if pb else -1, b2=pb[1] if pb else -1, delay=pb[1] - a if pb else -1, delay_s=float(en[pb[1]] - en[a]) if pb else np.nan,
                 h30=np.nan, pb_net=np.nan, flip_net=np.nan, ctrl_sum=0.0, ctrl_n=0)
        if outcomes:
            r['h30'] = U.sim_vac(o['o'], o['h'], o['l'], o['c'], o['ei'], o['last'], s, o['sd'], None)[0]
            if pb:
                b2 = pb[1]; r['pb_net'] = pb_trade(o['o'], o['h'], o['l'], o['c'], o['etr'], s, b2, flat)
                r['flip_net'] = U.sim_vac(o['o'], o['h'], o['l'], o['c'], b2 + 1, min(b2 + WAIT, flat), -s, 2.5 * float(o['etr'][b2]), None)[0]
            L = min(flat, a + TRAIL) + 1; keep.append(tuple(np.array(x[a:L], float) for x in (o['o'], o['h'], o['l'], o['c'], o['etr'])) + (flat - a,))
        rows.append(r)
    return rows, keep

def add_control(rows, keep):
    """Second pass (after all PB delays are known): per signal NDRAW seeded draws from the empirical PB delay (b2 - a) of the same track; each non-skipped draw is one control entry."""
    dl = {p: np.array([r['delay'] for r in rows if r['pop'] == p and r['filled']], int) for p in ('V_RTH', 'V_GBX')}; rngd = np.random.default_rng(SEED)
    for r, (o, h, l, c, e, fl) in zip(rows, keep):
        if len(dl[r['pop']]) == 0: continue
        for d in rngd.choice(dl[r['pop']], NDRAW):
            x = delay_trade(o, h, l, c, e, r['s'], 0, fl, int(d))
            if x is not None: r['ctrl_sum'] += x; r['ctrl_n'] += 1
    return dl

def count(rows):
    T = pd.DataFrame(rows); print('COUNT (no net computed). Explore 2023-04-04..2025-05-16, locked live population (vacuum_onsets), PB per A15')
    for p in ('V_RTH', 'V_GBX'):
        t = T[T['pop'] == p]; f = t[t.filled]
        print(f"{p}: signals {len(t)} on {t.date.nunique()} days | fills {len(f)} on {f.date.nunique()} days | fill share {len(f) / len(t):.3f} | FIRST {int((t.lab == 'FIRST').sum())} LATER {int((t.lab == 'LATER').sum())} | longs {int((t.s == 1).sum())} shorts {int((t.s == -1).sum())}")
        print(f"   filled: FIRST {int((f.lab == 'FIRST').sum())} LATER {int((f.lab == 'LATER').sum())} | delay bars min {f.delay.min()} median {f.delay.median():.0f} max {f.delay.max()}")

def mean(x): return float(np.mean(x)) if len(x) else float('nan')
def pct(x, q): return float(np.percentile(x, q)) if len(x) else float('nan')

def table(R, lab):
    """Descriptive rows of one subset R of the track table (PB per fill, H30 per signal)."""
    f = R[R.filled]
    return f"{lab}: signals {len(R)} fills {len(f)} ({len(f) / max(len(R), 1):.1%}) | PB net per fill {mean(f.pb_net):+.2f} (median {pct(f.pb_net, 50):+.2f}, win share {mean(f.pb_net > 0):.3f}) | H30 per signal {mean(R.h30):+.2f} | H30 on the filled signals {mean(f.h30):+.2f} | PB per signal (unfilled = 0) {f.pb_net.sum() / max(len(R), 1):+.2f} | control per entry {R.ctrl_sum.sum() / max(R.ctrl_n.sum(), 1):+.2f} (entries {int(R.ctrl_n.sum())}) | flip per fill {mean(f.flip_net):+.2f}"

def ex5(R):
    f = R[R.filled]; ds = f.groupby('date').pb_net.sum().sort_values(ascending=False); keep = f[~f.date.isin(ds.index[:5])]
    return mean(keep.pb_net), len(keep)

def describe(T, pop):
    R = T[T['pop'] == pop].reset_index(drop=True); f = R[R.filled]; ud = np.sort(R.date.unique()); half = R.date <= ud[len(ud) // 2 - 1]
    print(f"\n=== DESCRIPTIVE {pop} ({'counted population' if pop == 'V_RTH' else 'Globex, descriptive only'}) ===")
    print(table(R, 'all'))
    m5, n5 = ex5(R); print(f"   without the 5 best PB days: PB net per fill {m5:+.2f} (fills {n5})")
    print(f"   PB delay (b2 - a, bars): mean {mean(f.delay):.2f} median {pct(f.delay, 50):.0f} p10 {pct(f.delay, 10):.0f} p25 {pct(f.delay, 25):.0f} p75 {pct(f.delay, 75):.0f} p90 {pct(f.delay, 90):.0f} max {f.delay.max() if len(f) else 'nan'} | seconds (bar end times): mean {mean(f.delay_s):.0f} median {pct(f.delay_s, 50):.0f} p90 {pct(f.delay_s, 90):.0f}")
    W = R[R.h30 > 0]; Lz = R[R.h30 <= 0]; print(f"   adverse selection: PB fill share among H30 winners (net > 0) {mean(W.filled):.3f} (N {len(W)}) vs H30 losers (net <= 0) {mean(Lz.filled):.3f} (N {len(Lz)})")
    for k in ('FIRST', 'LATER'): print('   ' + table(R[R.lab == k], k) + f" | H30 per signal N {int((R.lab == k).sum())}")
    for sd_, nm in ((1, 'long'), (-1, 'short')): print('   ' + table(R[R.s == sd_], nm))
    for y, g in R.groupby(R.date.str[:4]): print('   ' + table(g, 'year ' + y))
    print('   ' + table(R[half], 'first half of days')); print('   ' + table(R[~half], 'second half of days'))

def run_tests(T):
    R = T[T['pop'] == 'V_RTH'].reset_index(drop=True); ud = np.sort(R.date.unique()); nd = len(ud); pos = {d: i for i, d in enumerate(ud)}; di = R.date.map(pos).values
    cols = np.zeros((nd, 8)); fl_ = R.filled.values; pbn = np.nan_to_num(R.pb_net.values)
    for name, ix, vals in ((0, fl_, pbn), (2, np.ones(len(R), bool), R.ctrl_sum.values)): np.add.at(cols[:, name], di[ix], vals[ix])
    np.add.at(cols[:, 1], di[fl_], 1.0); np.add.at(cols[:, 3], di, R.ctrl_n.values.astype(float))
    for k, c0 in (('FIRST', 4), ('LATER', 6)):
        m = (R.lab == k).values; np.add.at(cols[:, c0], di[m], R.h30.values[m]); np.add.at(cols[:, c0 + 1], di[m], 1.0)
    hh = np.array([d <= ud[nd // 2 - 1] for d in ud])
    def sf(M, i, j): return M[..., i] / M[..., j]
    tests = (('(1) PB mean net per fill > 0', lambda M: sf(M, 0, 1)),
             ('(2) PB per fill minus DELAY control per entry > 0', lambda M: sf(M, 0, 1) - sf(M, 2, 3)),
             ('(3) FIRST minus LATER mean H30 net > 0', lambda M: sf(M, 4, 5) - sf(M, 6, 7)))
    rng = np.random.default_rng(SEED); idx = rng.integers(0, nd, size=(NB, nd)); res = []
    with np.errstate(divide='ignore', invalid='ignore'):
        for lab, f in tests:
            obs = float(f(cols.sum(0))); bs = np.concatenate([f(cols[idx[k:k + 500]].sum(1)) for k in range(0, NB, 500)]); nn = int(np.isnan(bs).sum()); ok = ~np.isnan(bs)
            p = float(np.mean(bs[ok] <= 0)); h1, h2 = float(f(cols[hh].sum(0))), float(f(cols[~hh].sum(0)))
            print(f"TEST {lab}: {obs:+.2f} pt, 90% day-block [{np.percentile(bs[ok], 5):+.2f}, {np.percentile(bs[ok], 95):+.2f}], p {p:.4f} | halves {h1:+.2f} / {h2:+.2f} | boot se {bs[ok].std():.2f} (MDE ~{2.12 * bs[ok].std():.2f}) | days {nd}, draws {NB}, undefined draws {nn}"); res.append((p, lab, obs, h1, h2))
    m5, n5 = ex5(R); print(f"   test (1) without the 5 best PB days: {m5:+.2f} pt per fill (fills {n5})")
    res.sort(); adj = 0
    for i, (p, lab, obs, h1, h2) in enumerate(res):
        adj = max(adj, min(1, p * (3 - i))); extra = (m5 > 0) if lab.startswith('(1)') else True; same = np.sign(h1) == np.sign(h2)
        print(f"   Holm: {lab}: p {p:.4f} adjusted {adj:.4f} same-sign halves {same}" + (f" positive without the 5 best days {m5 > 0}" if lab.startswith('(1)') else '') + f" -> {'LEAD' if adj < .10 and same and extra else 'NOT SHOWN'}")

def run():
    rows, keep = collect(True); dl = add_control(rows, keep); T = pd.DataFrame(rows); T.to_csv(os.path.join(D, 'pullback_events.csv'), index=False)
    print(f"RUN: explore 2023-04-04..2025-05-16, seed {SEED}, {NB} day-block draws, {NDRAW} delay draws per signal, wait {WAIT} bars, cost 2.0 pt, rows {len(T)}")
    for p in ('V_RTH', 'V_GBX'): print(f"   {p}: delay pool (PB b2 - a over fills) N {len(dl[p])}")
    run_tests(T); describe(T, 'V_RTH'); describe(T, 'V_GBX')

if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else 'test'
    if st == 'test': unit_tests()
    elif st == 'count': count(collect(False)[0])
    elif st == 'run': run()
    else: print('stage: test | count | run'); sys.exit(2)
