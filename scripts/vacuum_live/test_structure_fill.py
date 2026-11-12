"""Unit tests of scripts/vacuum_live/structure_fill.py (S1, 2026-11-11): the pure class / hang-on column computation shared by shadow.py fill_structure and backfill_structure_20261111.py. Synthetic data only. Exit code 0 only if all pass.
Usage: ./venv/bin/python3 scripts/vacuum_live/test_structure_fill.py"""
import sys, os, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'vacuum_sim'))
import structure_fill as SF
import period_structure as PS
ok = True; npass = 0
def chk(name, cond, got=''):
    global ok, npass
    ok &= bool(cond); npass += bool(cond); print(('PASS ' if cond else 'FAIL ') + name, '' if cond else got)

def rth_session(N=120, base=100.0, slope=0.5):
    """bar 0 ends at 55790 (09:29:50, starts before the open and is excluded); bars 1..N end 60 s apart: bar i ends 55790 + 60 i; IB (end <= 59400, start >= 55800) = bars 2..60. A steady ramp up. Returns en, mid, h, l, c, o."""
    i = np.arange(N + 1); en = 55790.0 + 60.0 * i; mid = base + slope * i
    return en, mid, mid + 0.4, mid - 0.4, mid + 0.1, mid - 0.1     # en, o, h, l, c with o = mid-0.1... order below
def arrays(N=120, base=100.0, slope=0.5):
    en, mid, h, l, c, o = rth_session(N, base, slope); return en, o, h, l, c

en, o, h, l, c = arrays(); n0 = 0
# 1. RTH long after the IB on a steady ramp up: the close is above the IB high and above VWAP -> WITH; one-time-framing up -> WITH
a = 100; X = PS.session_ctx(en, h, l, c, n0); x = SF.class_columns(en, h, l, c, n0, a, 1, True, X)
ib = np.arange(2, 61); rth = np.arange(2, a + 1)      # bar 1 starts at 55790, before the open: excluded
vw = float(np.mean((h[rth] + l[rth] + c[rth]) / 3.0))
chk('1 ramp up, long at bar 100: otf WITH (state 1), side WITH, IB high / low / VWAP are the hand values', x['otf_state'] == 1 and x['otf_class'] == 'WITH' and x['side_class'] == 'WITH' and x['ib_high'] == round(float(h[ib].max()), 2) and x['ib_low'] == round(float(l[ib].min()), 2) and x['sess_vwap'] == round(vw, 2), x)
x = SF.class_columns(en, h, l, c, n0, a, -1, True, X)
chk('2 same bar, short: otf AGAINST, side COUNTER', x['otf_class'] == 'AGAINST' and x['side_class'] == 'COUNTER', x)
# 3. before 10:30 -> PRE_IB with no IB numbers
x = SF.class_columns(en, h, l, c, n0, 30, 1, True)
chk('3 signal bar 30 is inside the IB hour: side_class PRE_IB and the three numbers are None', x['side_class'] == 'PRE_IB' and x['ib_high'] is None and x['ib_low'] is None and x['sess_vwap'] is None, x)
# 4. Globex track: side_class and the numbers stay None, otf is still stored
x = SF.class_columns(en, h, l, c, n0, a, 1, False)
chk('4 Globex track: side_class None, IB / VWAP None, otf_class stored', x['side_class'] is None and x['ib_high'] is None and x['otf_class'] == 'WITH', x)
# 5. flat tape -> otf NONE
fl = np.full(len(en), 100.0); x = SF.class_columns(en, fl + 0.1, fl - 0.1, fl, 0, 100, 1, True)
chk('5 flat tape: state 0 -> NONE; close inside the IB -> MIDDLE', x['otf_state'] == 0 and x['otf_class'] == 'NONE' and x['side_class'] == 'MIDDLE', x)
# 6. no lookahead: bars after a can be replaced by anything without changing the class columns
h2, l2, c2 = h.copy(), l.copy(), c.copy(); h2[a + 1:] += 900; l2[a + 1:] -= 900; c2[a + 1:] += 500
x0 = SF.class_columns(en, h, l, c, 0, a, 1, True); x1 = SF.class_columns(en, h2, l2, c2, 0, a, 1, True); x2 = SF.class_columns(en[:a + 1], h[:a + 1], l[:a + 1], c[:a + 1], 0, a, 1, True)
chk('6 no lookahead: wrecking every bar after a, or cutting the arrays at a, leaves the class columns unchanged', x0 == x1 == x2, (x0, x1, x2))
# 7. two sessions: a falling previous session with far-away prices in front (bar times repeat) changes nothing with n0, and ignoring n0 changes the answer
n1 = len(en); pen = en.copy(); ph = 400.0 - 0.5 * np.arange(n1) + 0.4; pl = ph - 0.8; pc = ph - 0.3; po = ph - 0.1
EN = np.r_[pen, en]; H = np.r_[ph, h]; L = np.r_[pl, l]; C = np.r_[pc, c]; O = np.r_[po, o]; A = n1 + a
xa = SF.class_columns(EN, H, L, C, n1, A, 1, True); xb = SF.class_columns(EN, H, L, C, 0, A, 1, True)
chk('7 two sessions: with n0 the class columns equal the single-session ones; with n0 = 0 they differ (the previous session leaks in)', xa == x0 and xb != x0, (xa, xb, x0))
# 8. outcome: the columns equal a direct call of the shared functions on a hand-built case; sh_exit_bar is relative to n0, sh_held_min from the entry bar end
flat = 110; sd = 2.5 * 3.0; ei = a + 1
X = PS.session_ctx(en, h, l, c, 0); entry = float(o[ei]); sp = PS.struct_stop(entry, 1, sd, int(X['q'][a]), X['lowP'], X['highP']); net, xt, stp, _ = PS.sim_ph(o, h, l, c, X['q'], X['lowP'], X['highP'], ei, flat, 1, sd, stop_px=sp)
y = SF.outcome_columns(o, h, l, c, en, 0, a, 1, sd, flat)
chk('8 outcome_columns equals struct_stop + sim_ph called directly (rounded), exit bar relative to n0, held minutes = (end of exit bar - end of entry bar) / 60', y == dict(sh_stop=round(float(sp), 2), sh_net=round(float(net), 2), sh_exit_bar=int(xt), sh_held_min=round(float(en[xt] - en[ei]) / 60.0, 1), sh_stopped=bool(stp)), (y, sp, net, xt))
chk('9 ramp up long on a steady tape is not stopped, exits at the flat bar 110 (net = close 110 - open 101 - 2), held (110 - 101) minutes', y['sh_stopped'] is False and y['sh_exit_bar'] == 110 and abs(y['sh_net'] - (float(c[110]) - float(o[ei]) - 2.0)) < 0.006 and y['sh_held_min'] == 9.0, y)
# 10. a stop: a drop through the structure stop after entry
cd = c.copy(); hd = h.copy(); ld = l.copy(); od = o.copy(); ld[105:] = 40.0; cd[105:] = 41.0; hd[105:] = 41.5; od[105] = 80.0
y = SF.outcome_columns(od, hd, ld, cd, en, 0, a, 1, sd, flat)
chk('10 a crash at bar 105: stopped True, exit bar 105, a loss', y['sh_stopped'] is True and y['sh_exit_bar'] == 105 and y['sh_net'] < 0, y)
# 11. entry after the flat bar -> None
chk('11 ei = a + 1 > flat: None', SF.outcome_columns(o, h, l, c, en, 0, 110, 1, sd, 110) is None and SF.outcome_columns(o, h, l, c, en, 0, 110, 1, sd, 111) is not None)
# 12. two-session outcome: with n0 the numbers equal the single-session ones (exit bar relative to n0); ignoring n0 changes them
ya = SF.outcome_columns(O, H, L, C, EN, n1, A, 1, sd, n1 + flat); yb = SF.outcome_columns(O, H, L, C, EN, 0, A, 1, sd, n1 + flat)
y0 = SF.outcome_columns(o, h, l, c, en, 0, a, 1, sd, flat)
chk('12 two sessions: outcome with n0 equals the single-session outcome; with n0 = 0 it differs', ya == y0 and yb != y0, (ya, yb, y0))
# 13. short mirror: a falling session, short WITH
rev = 2 * 100.0 + 60.0 - o; hs = 2 * 100.0 + 60.0 - l; ls = 2 * 100.0 + 60.0 - h; cs = 2 * 100.0 + 60.0 - c
xs = SF.class_columns(en, hs, ls, cs, 0, a, -1, True)
chk('13 mirrored falling session, short at bar 100: otf WITH, side WITH', xs['otf_class'] == 'WITH' and xs['side_class'] == 'WITH' and xs['otf_state'] == -1, xs)
print(f'{npass} passed' if ok else 'FAILURES'); sys.exit(0 if ok else 1)
