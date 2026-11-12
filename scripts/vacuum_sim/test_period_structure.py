"""Unit tests of scripts/vacuum_sim/period_structure.py (S0a, 2026-11-11). Tests 1-9: the bodies of vacuum_period_hold.unit_tests() (9 checks); 10-15: vacuum_side_lock.unit_tests() (6 asserts);
16-: rth_vwap, side_class, otf_class, each with a two-session array where ignoring n0 gives a different answer. Exit code 0 only if all pass.   Usage: ./venv/bin/python3 scripts/vacuum_sim/test_period_structure.py"""
import sys, os, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from period_structure import TICK, K, OPEN, IB_END, session_ctx, sim_ph, struct_stop, side_ctx, classify, rth_vwap, side_class, otf_class

ok = True; npass = 0; nfail = 0
def chk(name, cond, got=''):
    global ok, npass, nfail
    ok &= bool(cond); npass += bool(cond); nfail += (not cond); print(('PASS ' if cond else 'FAIL ') + name, '' if cond else got)

# ---- from vacuum_period_hold.unit_tests (verbatim bodies)
def mk(spec, n=12, per_len=4):
    o = np.full(n, 100.0); h = np.full(n, 100.5); l = np.full(n, 99.5); c = np.full(n, 100.0); en = np.array([1800.0 * (t // per_len) + 60 * (t % per_len) + 30 for t in range(n)])
    for k, v in spec.items(): o[k], h[k], l[k], c[k] = v
    return en, o, h, l, c

def period_hold_tests():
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

# ---- from vacuum_side_lock.unit_tests (the six asserts, one chk each)
EN = np.array([55700, 55810, 56000, 57000, 59000, 59300, 59390, 59500, 60000.]); H = np.array([99, 12, 14, 13, 15, 14, 13, 16, 17.]); L = np.array([1, 10, 11, 9, 12, 12, 11, 13, 15.]); C = np.array([50, 11, 13, 10, 14, 13, 12, 15, 16.])
def side_lock_tests():
    r = side_ctx(EN, H, L, C, 8)
    chk('10 side_ctx: bar 0 ends before the open, bar 1 straddles the open (starts 55700): both excluded; IB = bars 2..6 -> high 15, low 9', r is not None and r[0] == 15 and r[1] == 9, r)
    chk('11 side_ctx VWAP = mean typical price of bars 2..8', abs(r[2] - np.mean((H[2:9] + L[2:9] + C[2:9]) / 3)) < 1e-9, r)
    chk('12 side_ctx: signal bar inside the IB hour -> None', side_ctx(EN, H, L, C, 6) is None)
    chk('13 classify: ABOVE / BELOW / MIDDLE (above IB high but below VWAP; below IB high but above IB low)', classify(16, 15, 9, 13) == 'ABOVE' and classify(8, 15, 9, 13) == 'BELOW' and classify(16, 15, 9, 17) == 'MIDDLE' and classify(12, 15, 9, 11) == 'MIDDLE')
    en2 = np.r_[EN, EN]; h2 = np.r_[H + 500, H]; l2 = np.r_[L - 500, L]; c2 = np.r_[C + 300, C]; r2 = side_ctx(en2, h2, l2, c2, 9 + 8, 9)
    chk('14 two sessions: a previous session with far-away prices in front changes nothing (n0 = 9)', r2 is not None and r2[0] == 15 and r2[1] == 9 and abs(r2[2] - r[2]) < 1e-9, r2)
    r3 = side_ctx(en2, h2, l2, c2, 9 + 8, 0)
    chk('15 two sessions: without n0 the previous session leaks in (IB high differs from 15)', r3[0] != 15, r3)

# ---- new functions
def rth_vwap_tests():
    v = rth_vwap(EN, H, L, C, 8, 0)
    chk('16 rth_vwap single session: equals side_ctx VWAP (bars 2..8; bars 0 and 1 start before the open)', v is not None and abs(v - np.mean((H[2:9] + L[2:9] + C[2:9]) / 3)) < 1e-9, v)
    chk('17 rth_vwap equals side_ctx VWAP at the same bar', abs(v - side_ctx(EN, H, L, C, 8)[2]) < 1e-9)
    chk('18 rth_vwap with no bar starting at or after the open: bar 1 starts 55700 -> None', rth_vwap(EN, H, L, C, 1, 0) is None, rth_vwap(EN, H, L, C, 1, 0))
    en2 = np.r_[EN, EN]; h2 = np.r_[H + 500, H]; l2 = np.r_[L - 500, L]; c2 = np.r_[C + 300, C]
    v2 = rth_vwap(en2, h2, l2, c2, 9 + 8, 9); v3 = rth_vwap(en2, h2, l2, c2, 9 + 8, 0)
    chk('19 rth_vwap two sessions: with n0 = 9 the previous session changes nothing', v2 is not None and abs(v2 - v) < 1e-9, v2)
    chk('20 rth_vwap two sessions: ignoring n0 (0) gives a different value', v3 is not None and abs(v3 - v) > 1.0, v3)
    chk('21 rth_vwap two sessions: at the first bar of the current session (index n0, start forced to -1) and the previous session full of RTH bars -> None', rth_vwap(en2, h2, l2, c2, 9, 9) is None, rth_vwap(en2, h2, l2, c2, 9, 9))
    chk('22 rth_vwap ignoring n0 at that bar is not None (previous session leaks in)', rth_vwap(en2, h2, l2, c2, 9, 0) is not None)

def side_class_tests():
    chk('23 side_class: long above IB high and VWAP -> WITH; short below IB low and VWAP -> WITH', side_class(1, 16, 15, 9, 13) == 'WITH' and side_class(-1, 8, 15, 9, 13) == 'WITH')
    chk('24 side_class: short above IB high and VWAP -> COUNTER; long below IB low and VWAP -> COUNTER', side_class(-1, 16, 15, 9, 13) == 'COUNTER' and side_class(1, 8, 15, 9, 13) == 'COUNTER')
    chk('25 side_class: above the IB high but below VWAP / inside the IB -> MIDDLE for both sides', all(side_class(s, 16, 15, 9, 17) == 'MIDDLE' and side_class(s, 12, 15, 9, 11) == 'MIDDLE' for s in (1, -1)))
    en2 = np.r_[EN, EN]; h2 = np.r_[H + 500, H]; l2 = np.r_[L - 500, L]; c2 = np.r_[C + 300, C]; a = 9 + 8
    rr = side_ctx(en2, h2, l2, c2, a, 9); px = float(c2[a])                       # px 16: above the true IB high 15 and VWAP
    right = side_class(1, px, *rr); rw = side_ctx(en2, h2, l2, c2, a, 0); wrong = side_class(1, px, *rw)
    chk('26 side_class two sessions: with n0 a long at 16 is WITH; the leaked IB (no n0) gives another class', right == 'WITH' and wrong != 'WITH', (right, wrong, rr, rw))

def otf_tests():
    chk('27 otf_class: state equal to the side -> WITH, opposite -> AGAINST, 0 -> NONE (both sides)', otf_class(1, 1) == 'WITH' and otf_class(-1, -1) == 'WITH' and otf_class(1, -1) == 'AGAINST' and otf_class(-1, 1) == 'AGAINST' and otf_class(1, 0) == 'NONE' and otf_class(-1, 0) == 'NONE')
    up = mk({k: (100 + k, 101 + k, 100 + k - 0.5, 100.5 + k) for k in range(16)}, n=16); dn = mk({k: (300 - k, 300.5 - k, 299 - k, 299.5 - k) for k in range(16)}, n=16)
    en = np.r_[dn[0], up[0]]; o = np.r_[dn[1], up[1]]; h = np.r_[dn[2], up[2]]; l = np.r_[dn[3], up[3]]; c = np.r_[dn[4], up[4]]; n0 = 16; a = n0 + 12
    st_ok = int(session_ctx(en, h, l, c, n0)['st'][2][a]); st_bad = int(session_ctx(en, h, l, c, 0)['st'][2][a])
    chk('28 two sessions (falling session then rising session, bar times repeat): with n0 the rising session is UP (state 1) -> WITH for a long', st_ok == 1 and otf_class(1, st_ok) == 'WITH', st_ok)
    chk('29 same arrays with n0 = 0 give a different state', st_bad != st_ok, st_bad)
    st_dn = int(session_ctx(np.r_[up[0], dn[0]], np.r_[up[2], dn[2]], np.r_[up[3], dn[3]], np.r_[up[4], dn[4]], n0)['st'][2][a])
    chk('30 mirror (rising then falling session): the current falling session is DOWN (-1) -> AGAINST for a long, WITH for a short', st_dn == -1 and otf_class(1, st_dn) == 'AGAINST' and otf_class(-1, st_dn) == 'WITH', st_dn)

period_hold_tests(); side_lock_tests(); rth_vwap_tests(); side_class_tests(); otf_tests()
print(f'{npass} of {npass + nfail} pass'); print('ALL PASS' if ok else 'SOME FAILED'); sys.exit(0 if ok else 1)
