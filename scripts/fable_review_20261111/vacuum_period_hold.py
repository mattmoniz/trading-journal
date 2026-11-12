"""T11 (prereg amendment A12, look 290): the liquidity pull (live 500V ROC10 expansion rule) with a day-aware exit on EXPLORE, RTH and Globex.
H30 = the live exit (30 bars, stop 2.5 x ETR). PH = period hold: same entry and initial stop, no bar limit, the stop follows the low (long) / high (short) of each completed
30-minute period, flat at the track's flat time. STATE at the fire = one-time-framing up / down over the last K completed periods. Onsets and the baseline come from the
shared loop and simulator (hr-022). No sealed data.   Usage: ulimit -v 5000000; python3 scripts/fable_review_20261111/vacuum_period_hold.py [test]"""
import sys, os, numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..', '..'); sys.path.insert(0, os.path.join(HERE, '..', 'vacuum_sim'))
import unified_exit_lock as U
from period_structure import TICK, K, session_ctx, sim_ph, struct_stop   # moved to the shared module in S0a (2026-11-11), unchanged
D = os.path.join(ROOT, 'scratch', 'fable_review_20261111'); rng = np.random.default_rng(2026111112); rng2 = np.random.default_rng(2026111113); NB = 10000; NDRAW = 20

def unit_tests():
    ok = True
    def chk(name, cond, got=''):
        nonlocal ok; ok &= bool(cond); print(('PASS ' if cond else 'FAIL ') + name, '' if cond else got)
    def mk(spec, n=12, per_len=4):
        o = np.full(n, 100.0); h = np.full(n, 100.5); l = np.full(n, 99.5); c = np.full(n, 100.0); en = np.array([1800.0 * (t // per_len) + 60 * (t % per_len) + 30 for t in range(n)])
        for k, v in spec.items(): o[k], h[k], l[k], c[k] = v
        return en, o, h, l, c
    en, o, h, l, c = mk({}); X = session_ctx(en, h, l, c, 0); r = sim_ph(o, h, l, c, X['q'], X['lowP'], X['highP'], 1, 11, 1, 25.0)
    chk('1 flat tape, period lows 99.5: stop moves to 99.25, never traded: exit at the flat close 100, net -2', abs(r[0] + 2.0) < 1e-9 and r[1] == 11 and not r[2], r)
    sp = {4: (104, 106, 104, 105), 5: (105, 106, 104.5, 105), 6: (105, 107, 104.5, 106), 7: (106, 107, 105, 106), 8: (106, 106.5, 105, 105), 9: (105, 105.5, 103, 103.5)}
    en, o, h, l, c = mk(sp); X = session_ctx(en, h, l, c, 0); r = sim_ph(o, h, l, c, X['q'], X['lowP'], X['highP'], 1, 11, 1, 25.0)
    chk('2 period 1 low 104 -> stop 103.75 from bar 8; bar 9 opens 105 and trades 103 -> fill 103.5: net +1.5, exit bar 9', abs(r[0] - 1.5) < 1e-9 and r[1] == 9 and r[2], r)
    sp2 = dict(sp); sp2[8] = (101, 102, 100.5, 101)
    en, o, h, l, c = mk(sp2); X = session_ctx(en, h, l, c, 0); r = sim_ph(o, h, l, c, X['q'], X['lowP'], X['highP'], 1, 11, 1, 25.0)
    chk('3 bar 8 opens at 101, already below the stop 103.75 -> fills at the open minus a tick 100.75: net -1.25', abs(r[0] + 1.25) < 1e-9 and r[1] == 8 and r[2], r)
    sp3 = {5: (100, 100.5, 97, 98)}; en, o, h, l, c = mk(sp3); X = session_ctx(en, h, l, c, 0); r = sim_ph(o, h, l, c, X['q'], X['lowP'], X['highP'], 1, 11, 1, 25.0)
    chk('4 period 0 low 99.5 -> stop 99.25 from bar 4; bar 5 trades 97 with the open 100 -> fill 99.0: net -3.0 (a later lower period low never loosens it)', abs(r[0] + 3.0) < 1e-9 and r[1] == 5, r)
    sp4 = {4: (96, 96, 94, 95), 5: (95, 95.5, 94, 95), 6: (95, 95.5, 93, 94), 7: (94, 95, 93, 94), 8: (94, 95, 93.5, 95), 9: (95, 97, 94.5, 96.5)}
    en, o, h, l, c = mk(sp4); X = session_ctx(en, h, l, c, 0); r = sim_ph(o, h, l, c, X['q'], X['lowP'], X['highP'], 1, 11, -1, 25.0)
    chk('5 short: period 1 high 96 -> stop 96.25 from bar 8; bar 9 trades 97 with the open 95 -> fill 96.5: net 100 - 96.5 - 2 = +1.5', abs(r[0] - 1.5) < 1e-9 and r[1] == 9 and r[2], r)
    en, o, h, l, c = mk({k: (100 + k, 101 + k, 100 + k - 0.5, 100.5 + k) for k in range(16)}, n=16); X = session_ctx(en, h, l, c, 0)
    chk('6 rising tape: state at bar 12 (period 3, K=2 needs periods 0-2) is UP, at bar 8 (period 2) is 0 for K=2 and UP for K=1', X['st'][2][12] == 1 and X['st'][2][8] == 0 and X['st'][1][8] == 1, (X['st'][2][12], X['st'][2][8], X['st'][1][8]))
    chk('7 structure stop long: entry 100, live stop 80 (sd 20), last completed period low 70 -> 69.75; low 90 -> stays 80; low 101 (wrong side) -> 80', struct_stop(100.0, 1, 20.0, 1, np.array([70.0]), np.array([0.0])) == 69.75 and struct_stop(100.0, 1, 20.0, 1, np.array([90.0]), np.array([0.0])) == 80.0 and struct_stop(100.0, 1, 20.0, 1, np.array([101.0]), np.array([0.0])) == 80.0)
    chk('8 structure stop short: entry 100, live stop 120, last completed period high 130 -> 130.25; high 110 -> 120', struct_stop(100.0, -1, 20.0, 1, np.array([0.0]), np.array([130.0])) == 130.25 and struct_stop(100.0, -1, 20.0, 1, np.array([0.0]), np.array([110.0])) == 120.0)
    en, o, h, l, c = mk({5: (100, 100.5, 97, 98)}); X = session_ctx(en, h, l, c, 0); r = sim_ph(o, h, l, c, X['q'], X['lowP'], X['highP'], 1, 11, 1, 25.0, stop_px=60.0)
    chk('9 stop_px 60 with period 0 low 99.5: the period trail still takes over at 99.25 and bar 5 exits at 99.0 (moved flag set)', abs(r[0] + 3.0) < 1e-9 and r[3], r)
    print('ALL PASS' if ok else 'SOME FAILED'); return ok

if len(sys.argv) > 1 and sys.argv[1] == 'test': sys.exit(0 if unit_tests() else 1)
assert unit_tests()

rows = []; ctrl = []; ctrl2 = []; sysday = {}; skipped = {'V_RTH': 0, 'V_GBX': 0}
def process(sess):
    """All raw onsets of one session (both tracks)."""
    o0 = sess[0]; en, o, h, l, c, n0 = o0['en'], o0['o'], o0['h'], o0['l'], o0['c'], o0['n0']; X = session_ctx(en, h, l, c, n0); q, lowP, highP = X['q'], X['lowP'], X['highP']
    lockA = {'V_RTH': -1, 'V_GBX': -1}; lockB = {'V_RTH': -1, 'V_GBX': -1}; lockC = {'V_RTH': -1, 'V_GBX': -1}
    for e in sess:
        a, s, ei, last, flat, sd, pop = e['a'], e['s'], e['ei'], e['last'], e['flat'], e['sd'], e['pop']; args = (o, h, l, c, ei, last)
        st = {k: int(X['st'][k][a]) * s for k in (1, 2, 3)}; w = st[K] == 1; h30 = None; key = (e['date'], pop); sysday.setdefault(key, [0.0, 0.0, 0.0])
        takenA = a >= lockA[pop]; takenB = a >= lockB[pop]; takenC = a >= lockC[pop]
        if not (takenA or takenB or takenC): continue
        h30, _, _ = U.sim_vac(*args, s, sd, None); ph, xt, stp, mv = sim_ph(o, h, l, c, q, lowP, highP, ei, flat, s, sd)
        entry = float(o[ei]); sp = struct_stop(entry, s, sd, int(q[a]), lowP, highP); sh, xs, sstp, _ = sim_ph(o, h, l, c, q, lowP, highP, ei, flat, s, sd, stop_px=sp)
        if takenC:
            if w: sysday[key][2] += sh; lockC[pop] = max(xs, a + 30)
            else: sysday[key][2] += h30; lockC[pop] = a + 30
        if takenB:
            if w: sysday[key][1] += ph; lockB[pop] = max(xt, a + 30)
            else: sysday[key][1] += h30; lockB[pop] = a + 30
        elif takenA: skipped[pop] += 1
        if takenA:
            lockA[pop] = a + 30; sysday[key][0] += h30
            h30f, _, _ = U.sim_vac(*args, -s, sd, None); phf, _, _, _ = sim_ph(o, h, l, c, q, lowP, highP, ei, flat, -s, sd); shf, _, _, _ = sim_ph(o, h, l, c, q, lowP, highP, ei, flat, -s, sd, stop_px=struct_stop(entry, -s, sd, int(q[a]), lowP, highP))
            rows.append(dict(date=e['date'], pop=pop, a=a, x=int(en[a] // 60), s=s, st1=st[1], st2=st[2], st3=st[3], h30=h30, ph=ph, h30f=h30f, phf=phf, stopped=stp, flat_exit=(not stp), held_min=(en[xt] - en[ei]) / 60.0, h30_min=(en[last] - en[ei]) / 60.0, bars_ph=xt - ei, ph_init_stop=bool(stp and not mv), sh=sh, shf=shf, risk=abs(entry - sp), live_risk=sd, sh_min=(en[xs] - en[ei]) / 60.0, sh_flat=(not sstp)))
            if w:                                                    # entry-only control: random bars of the same session, track window, state and side
                lim = e['lim']; win = (np.arange(len(en)) >= n0) & e['ok'] & ((en <= 55500.0) if pop == 'V_GBX' else ((en >= 56100.0) & (en <= lim - 300.0)))
                cand = np.where(win & (X['st'][K] == s))[0]; cand = cand[(cand + 1 <= flat) & (cand != a)]
                if len(cand):
                    for b in rng.choice(cand, NDRAW):
                        cn, cx, _, _ = sim_ph(o, h, l, c, q, lowP, highP, int(b) + 1, flat, s, 2.5 * float(e['etr'][b])); ctrl.append(dict(date=e['date'], pop=pop, net=cn, held_min=(en[cx] - en[b + 1]) / 60.0))
                    for b in rng2.choice(cand, NDRAW):
                        b = int(b); sdb = 2.5 * float(e['etr'][b]); eb = float(o[b + 1]); cn, cx, _, _ = sim_ph(o, h, l, c, q, lowP, highP, b + 1, flat, s, sdb, stop_px=struct_stop(eb, s, sdb, int(q[b]), lowP, highP)); ctrl2.append(dict(date=e['date'], pop=pop, net=cn, held_min=(en[cx] - en[b + 1]) / 60.0))
sess = []; cur = None
for e in U.vacuum_onsets(apply_lock=False):
    if e['date'] != cur and sess: process(sess); sess = []
    cur = e['date']; sess.append(e)
if sess: process(sess)
T = pd.DataFrame(rows); T.to_csv(os.path.join(D, 't11_events.csv'), index=False); C = pd.DataFrame(ctrl)
ref = pd.read_csv(os.path.join(D, 't10_events.csv')); print(f"locked onsets {len(T)} (T10 file {len(ref)}) | base sum {T.h30.sum():.2f} (T10 file {ref.base.sum():.2f}) | by track {T['pop'].value_counts().to_dict()}")
assert len(T) == len(ref) and abs(T.h30.sum() - ref.base.sum()) < 1e-6, 'parity with the locked live-rule population failed'

def boot(day_arrays, f, g=None):
    """day_arrays: per-day vectors (same day order); f(list of resampled column sums as NB-vectors) -> NB-vector. Day-block bootstrap."""
    nd = len(day_arrays[0]); draws = (g or rng).integers(0, nd, (NB, nd)); return f([a[draws].sum(axis=1) for a in day_arrays])
def perday(t, days, col, mask):
    g = t[mask].groupby('date')[col].agg(['sum', 'count']).reindex(days).fillna(0.0); return g['sum'].values, g['count'].values
A12P = []
def line(lab, obs, bs, h1, h2, extra=''):
    p = float(np.mean(bs <= 0)); print(f"   TEST {lab}: {obs:+.2f}, 90% day-block [{np.percentile(bs, 5):+.2f}, {np.percentile(bs, 95):+.2f}], one-sided p {p:.4f} | halves {h1:+.2f} / {h2:+.2f} | MDE ~{2.12 * bs.std():.2f} {extra}"); return p
res = []
for pop, nm in (('V_RTH', 'RTH'), ('V_GBX', 'GLOBEX')):
    t = T[T['pop'] == pop].reset_index(drop=True); days = np.sort(t.date.unique()); half = days[len(days) // 2 - 1]; w = (t.st2 == 1).values; ag = (t.st2 == -1).values; d = (t.ph - t.h30).values; df = (t.phf - t.h30f).values; t['d'] = d; t['df'] = df; t['dd'] = d - df
    print(f"\n===== {nm}: N {len(t)} on {len(days)} days | H30 net {t.h30.mean():+.2f} | PH net {t.ph.mean():+.2f} | state WITH {w.sum()} ({w.mean():.1%}) AGAINST {ag.sum()} NONE {(~w & ~ag).sum()}")
    for lab, m in (('WITH', w), ('AGAINST', ag), ('NONE', ~w & ~ag)):
        u = t[m]; print(f"   {lab}: N {len(u)} | H30 net {u.h30.mean():+.2f} | PH net {u.ph.mean():+.2f} (median {u.ph.median():+.2f}, win share {np.mean(u.ph > 0):.3f}, sd {u.ph.std():.1f}) | PH minus H30 {u.d.mean():+.2f} | flipped side: H30 {u.h30f.mean():+.2f} PH {u.phf.mean():+.2f} | held min PH median {u.held_min.median():.0f} mean {u.held_min.mean():.0f} (H30 median {u.h30_min.median():.0f}) | PH exits at the flat time {u.flat_exit.mean():.1%}")
    # (a) PH minus H30 on WITH fires
    s1, c1 = perday(t, days, 'd', w); bs = boot([s1, c1], lambda z: z[0] / np.maximum(z[1], 1)); hh = t.date.values <= half
    pa = line('(a) WITH fires, PH minus H30 per trade (pt)', d[w].mean(), bs, d[w & hh].mean(), d[w & ~hh].mean()); s2, _ = perday(t, days, 'dd', w); bp = boot([s2, c1], lambda z: z[0] / np.maximum(z[1], 1))
    plb = float(np.percentile(bp, 5)); print(f"      placebo gate: (PH - H30) with the trade minus the same with the side flipped {t.dd[w].mean():+.2f}, 90% lower bound {plb:+.2f} -> {'above zero' if plb > 0 else 'NOT above zero'}")
    res.append((pa, f'{nm} (a) PH minus H30 on WITH fires', d[w].mean(), d[w & hh].mean(), d[w & ~hh].mean(), plb > 0))
    # (b) PH on WITH minus PH on the rest
    sw, cw = perday(t, days, 'ph', w); sr, cr = perday(t, days, 'ph', ~w); bs = boot([sw, cw, sr, cr], lambda z: z[0] / np.maximum(z[1], 1) - z[2] / np.maximum(z[3], 1)); f = lambda m: t.ph[w & m].mean() - t.ph[~w & m].mean()
    pb = line('(b) PH on WITH minus PH on the other fires (pt)', f(np.ones(len(t), bool)), bs, f(hh), f(~hh)); res.append((pb, f'{nm} (b) PH WITH minus PH others', f(np.ones(len(t), bool)), f(hh), f(~hh), True))
    # (c) system level, points per day
    keys = sorted(k for k in sysday if k[1] == pop); dA = np.array([sysday[k][0] for k in keys]); dB = np.array([sysday[k][1] for k in keys]); dz = dB - dA; kd = np.array([k[0] for k in keys]); h2 = kd <= half
    bs = boot([dz, np.ones(len(dz))], lambda z: z[0] / z[1]); pc = line('(c) day-aware track minus live track (pt per day)', dz.mean(), bs, dz[h2].mean(), dz[~h2].mean(), f"| live track {dA.mean():+.2f} pt/day, day-aware {dB.mean():+.2f} pt/day on {len(keys)} days | live fires skipped by the longer lock {skipped[pop]}")
    bsB = boot([dB, np.ones(len(dB))], lambda z: z[0] / z[1]); print(f"      day-aware track net per day 90% [{np.percentile(bsB, 5):+.2f}, {np.percentile(bsB, 95):+.2f}] (practical bar: above zero)")
    res.append((pc, f'{nm} (c) day-aware track minus live track', dz.mean(), dz[h2].mean(), dz[~h2].mean(), True))
    # descriptive
    for k in (1, 3):
        m = (t[f'st{k}'] == 1).values; print(f"   state with {k} period(s): WITH N {m.sum()} | PH {t.ph[m].mean():+.2f} H30 {t.h30[m].mean():+.2f} diff {d[m].mean():+.2f} | others PH {t.ph[~m].mean():+.2f}")
    byd = t[w].groupby('date').d.sum().sort_values(); top = set(byd.index[-5:]); m5 = w & ~t.date.isin(top).values
    print(f"   WITH: PH minus H30 without the 5 best days {d[m5].mean():+.2f} | median {np.median(d[w]):+.2f} | PH net without its 5 best days {t.ph[w & ~t.date.isin(set(t[w].groupby('date').ph.sum().sort_values().index[-5:])).values].mean():+.2f}")
    t['yr'] = t.date.str[:4]; print('   WITH by year (N, H30, PH):', {y: (int(g.st2.eq(1).sum()), round(g.h30[g.st2 == 1].mean(), 2), round(g.ph[g.st2 == 1].mean(), 2)) for y, g in t.groupby('yr')})
    print('   WITH long / short (N, H30, PH):', {int(sv): (int((w & (t.s == sv)).sum()), round(t.h30[w & (t.s == sv)].mean(), 2), round(t.ph[w & (t.s == sv)].mean(), 2)) for sv in (1, -1)})
    cc = C[C['pop'] == pop]; print(f"   entry-only control (random bars, same day / window / state / side, {NDRAW} draws each): N {len(cc)} PH net {cc.net.mean():+.2f} (median {cc.net.median():+.2f}, held min mean {cc.held_min.mean():.0f}) vs WITH fires PH net {t.ph[w].mean():+.2f}")
    if pop == 'V_RTH':
        for lab, m in (('09:35-10:30', t.x < 990), ('10:30-13:00', (t.x >= 990) & (t.x < 1140)), ('13:00-15:50', t.x >= 1140)): print(f"   {lab}: WITH N {(w & m).sum()} H30 {t.h30[w & m].mean():+.2f} PH {t.ph[w & m].mean():+.2f}")
res.sort(key=lambda r: r[0]); adj = 0; print('\nHolm at 0.10 across the six:')
for i, (p, lab, obs, h1, h2, gate) in enumerate(res):
    adj = max(adj, min(1, p * (6 - i))); lead = adj < .10 and np.sign(h1) == np.sign(h2) and obs > 0 and gate; print(f"   {lab}: {obs:+.2f} p {p:.4f} Holm-adjusted {adj:.4f} | same sign halves {np.sign(h1) == np.sign(h2)} | placebo gate {gate} -> {'LEAD' if lead else 'NOT SHOWN'}")

# ---------------------------------------------------------------- A13 (post-hoc variant, written after A12 was read): structure hold. Separate random stream (rng2).
print('\n\n########## A13: STRUCTURE HOLD (stop beyond the last completed period, period trail) on WITH fires; post-hoc variant ##########'); C2 = pd.DataFrame(ctrl2); res13 = []
for pop, nm in (('V_RTH', 'RTH'), ('V_GBX', 'GLOBEX')):
    t = T[T['pop'] == pop].reset_index(drop=True); days = np.sort(t.date.unique()); half = days[len(days) // 2 - 1]; hh = t.date.values <= half; w = (t.st2 == 1).values
    t['e'] = (t.sh - t.h30).values; t['ee'] = ((t.sh - t.h30) - (t.shf - t.h30f)).values; u = t[w]
    print(f"\n===== {nm}: WITH fires N {len(u)} | A12 PH exits that were the untouched initial stop {u.ph_init_stop.mean():.1%} (all fires {t.ph_init_stop.mean():.1%})")
    print(f"   SH net {u.sh.mean():+.2f} (median {u.sh.median():+.2f}, win share {np.mean(u.sh > 0):.3f}, sd {u.sh.std():.1f}, worst {u.sh.min():+.1f}, best {u.sh.max():+.1f}) | H30 net {u.h30.mean():+.2f} (win share {np.mean(u.h30 > 0):.3f}, sd {u.h30.std():.1f}) | PH net {u.ph.mean():+.2f}")
    print(f"   initial risk points: SH median {u.risk.median():.1f}, 95th pct {u.risk.quantile(.95):.1f}, max {u.risk.max():.1f} | live stop median {u.live_risk.median():.1f} | stop widened on {np.mean(u.risk > u.live_risk + 1e-9):.1%} of WITH fires")
    print(f"   minutes held: SH median {u.sh_min.median():.0f}, mean {u.sh_min.mean():.0f}, 90th pct {u.sh_min.quantile(.9):.0f} | H30 median {u.h30_min.median():.0f} | SH exits at the flat time {u.sh_flat.mean():.1%} | flipped side SH {u.shf.mean():+.2f}")
    sd_, cd_ = perday(t, days, 'sh', w); bs = boot([sd_, cd_], lambda z: z[0] / np.maximum(z[1], 1), rng2); pd_ = float(np.mean(bs <= 0))
    print(f"   TEST (d) SH net on WITH fires > 0: {u.sh.mean():+.2f} pt, 90% day-block [{np.percentile(bs, 5):+.2f}, {np.percentile(bs, 95):+.2f}], one-sided p {pd_:.4f} | halves {t.sh[w & hh].mean():+.2f} / {t.sh[w & ~hh].mean():+.2f} | MDE ~{2.12 * bs.std():.2f}")
    res13.append((pd_, f'{nm} (d) SH net on WITH fires', u.sh.mean(), t.sh[w & hh].mean(), t.sh[w & ~hh].mean(), True))
    se_, _ = perday(t, days, 'e', w); bs = boot([se_, cd_], lambda z: z[0] / np.maximum(z[1], 1), rng2); pe_ = float(np.mean(bs <= 0)); sp_, _ = perday(t, days, 'ee', w); bp = boot([sp_, cd_], lambda z: z[0] / np.maximum(z[1], 1), rng2); plb = float(np.percentile(bp, 5))
    print(f"   TEST (e) SH minus H30 on WITH fires > 0: {u.e.mean():+.2f} pt, 90% day-block [{np.percentile(bs, 5):+.2f}, {np.percentile(bs, 95):+.2f}], one-sided p {pe_:.4f} | halves {t.e[w & hh].mean():+.2f} / {t.e[w & ~hh].mean():+.2f} | MDE ~{2.12 * bs.std():.2f} | placebo gate (minus the flipped side) {u.ee.mean():+.2f}, lower bound {plb:+.2f} -> {'above zero' if plb > 0 else 'NOT above zero'}")
    res13.append((pe_, f'{nm} (e) SH minus H30 on WITH fires', u.e.mean(), t.e[w & hh].mean(), t.e[w & ~hh].mean(), plb > 0))
    top = set(u.groupby('date').sh.sum().sort_values().index[-5:]); print(f"   SH net without its 5 best days {u.sh[~u.date.isin(top)].mean():+.2f} | share of the total from the 5 best days {u.sh[u.date.isin(top)].sum():+.0f} of {u.sh.sum():+.0f} pt")
    print('   by year (N, H30, SH):', {y: (len(g), round(g.h30.mean(), 2), round(g.sh.mean(), 2)) for y, g in u.groupby(u.date.str[:4])}, '| long / short (N, H30, SH):', {int(sv): (int((u.s == sv).sum()), round(u.h30[u.s == sv].mean(), 2), round(u.sh[u.s == sv].mean(), 2)) for sv in (1, -1)})
    m3 = (t.st3 == 1).values; print(f"   3-period state: N {m3.sum()} SH {t.sh[m3].mean():+.2f} H30 {t.h30[m3].mean():+.2f} | AGAINST fires (N {(t.st2 == -1).sum()}) SH {t.sh[t.st2 == -1].mean():+.2f} | NONE fires SH {t.sh[t.st2 == 0].mean():+.2f}")
    cc = C2[C2['pop'] == pop]; cs, cn_ = perday(cc, days, 'net', np.ones(len(cc), bool)); bc = boot([cs, cn_], lambda z: z[0] / np.maximum(z[1], 1), rng2)
    print(f"   entry-only control with the SH rule (random bars, same day / window / state / side): N {len(cc)} net {cc.net.mean():+.2f} 90% day-block [{np.percentile(bc, 5):+.2f}, {np.percentile(bc, 95):+.2f}] (median {cc.net.median():+.2f}, win share {np.mean(cc.net > 0):.3f}, held min mean {cc.held_min.mean():.0f})")
    keys = sorted(k for k in sysday if k[1] == pop); dA = np.array([sysday[k][0] for k in keys]); dC = np.array([sysday[k][2] for k in keys]); bz = boot([dC - dA, np.ones(len(dA))], lambda z: z[0] / z[1], rng2)
    print(f"   day-aware track with SH: {dC.mean():+.2f} pt per day vs live {dA.mean():+.2f}; difference {np.mean(dC - dA):+.2f} [{np.percentile(bz, 5):+.2f}, {np.percentile(bz, 95):+.2f}]")
allp = sorted(res + res13, key=lambda r: r[0]); adj = 0; print('\nHolm at 0.10 across all 10 (A12 six + A13 four):')
for i, (p, lab, obs, h1, h2, gate) in enumerate(allp):
    adj = max(adj, min(1, p * (10 - i))); lead = adj < .10 and np.sign(h1) == np.sign(h2) and obs > 0 and gate; print(f"   {lab}: {obs:+.2f} p {p:.4f} Holm-adjusted {adj:.4f} | same sign halves {np.sign(h1) == np.sign(h2)} | placebo gate {gate} -> {'LEAD' if lead else 'NOT SHOWN'}")
