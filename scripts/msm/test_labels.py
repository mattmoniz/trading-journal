"""Hand-traced tests for scripts/msm/labels.py (plan section 4: hand-traced paths, mirror symmetry, prefix invariance). Usage: scratch/.venv/bin/python scripts/msm/test_labels.py"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from labels import activity_label, trade_label, excursions
from fills import REALISTIC, STRESS, Band
ZERO = Band('ZERO', 0.0, 0, 0, 1)
ok = 0


def check(name, got, want):
    global ok
    assert got == want, f'{name}: got {got}, want {want}'
    ok += 1


# path: decision at t=100; prints every 10 s; u = 4 points
sec = np.arange(0, 2000, 10, dtype=float); base = np.full(len(sec), 100.0)
# 1) long hits target 2u = 8 points (needs 1-tick through: 108.25) before stop
p = base.copy(); p[12:] = 101; p[15:] = 108.25; p[16:] = 90
r = trade_label(sec, p, 100.0, 15, 4.0, +1, 2.0, ZERO, True)
check('long target', (r['outcome'], r['exit'], r['entry']), (1, 108.0, 100.0))
# 2) exactly at the target without a through: no fill; then the stop at 96 is hit at 90 (gap) -> fills at the gap print
p = base.copy(); p[15:] = 108.0; p[16:] = 90
r = trade_label(sec, p, 100.0, 15, 4.0, +1, 2.0, ZERO, True)
check('no through then gap stop', (r['outcome'], r['exit']), (-1, 90.0))
# 3) neither: time exit at the first print at or after t_dec + 900 s
p = base.copy(); p[50:] = 102.0
r = trade_label(sec, p, 100.0, 15, 4.0, +1, 2.0, ZERO, True)
check('time exit', (r['outcome'], r['exit'], r['t_exit']), (0, 102.0, 1000.0))
# 4) mirror symmetry: flip prices around 100 and the side -> same outcome and dollars
for seed in range(20):
    rng = np.random.default_rng(seed); q = 100 + np.cumsum(rng.choice([-0.25, 0, 0.25], len(sec))); m = 200 - q
    for k in (1.0, 2.0, 3.0):
        for band in (REALISTIC, STRESS):
            a = trade_label(sec, q, 100.0, 15, 1.0, +1, k, band, True); b = trade_label(sec, m, 100.0, 15, 1.0, -1, k, band, True)
            check('mirror', (a['outcome'], round(a['dollars'], 6)), (b['outcome'], round(b['dollars'], 6)))
    la = activity_label(sec, q, 100.0, 15, 1.0); lb = activity_label(sec, m, 100.0, 15, 1.0)
    check('mirror activity', (la[1], la[2], la[3]), (lb[2], lb[1], lb[3]))
# 5) prefix invariance: prints after the vertical barrier cannot change a label
for seed in range(20):
    rng = np.random.default_rng(100 + seed); q = 100 + np.cumsum(rng.choice([-0.25, 0, 0.25], len(sec))); q2 = q.copy(); q2[sec >= 100 + 900 + 10] += rng.normal(0, 50, (sec >= 1010).sum())
    a = trade_label(sec, q, 100.0, 15, 1.0, +1, 2.0, REALISTIC, True); b = trade_label(sec, q2, 100.0, 15, 1.0, +1, 2.0, REALISTIC, True)
    check('prefix trade', a, b)
    check('prefix activity', activity_label(sec, q, 100.0, 15, 1.0), activity_label(sec, q2, 100.0, 15, 1.0))
# 6) prints BEFORE the decision cannot change a label either (no lookback leakage)
q = base.copy(); q2 = base.copy(); q2[:10] = 50
check('no lookback', trade_label(sec, q, 100.0, 15, 4.0, +1, 2.0, REALISTIC, True), trade_label(sec, q2, 100.0, 15, 4.0, +1, 2.0, REALISTIC, True))
# 7) REALISTIC entry: first print at or after decision + 15 s, plus 1 tick
p = base.copy(); p[12] = 101
r = trade_label(sec, p, 100.0, 15, 4.0, +1, 2.0, REALISTIC, True)
check('delay+slip', (r['t_entry'], r['entry']), (120.0, 101.25))
# 8) activity: a 1u touch up only
p = base.copy(); p[20] = 104.0
check('activity up', activity_label(sec, p, 100.0, 15, 4.0)[1:], (True, False, False))
# 9) excursions
p = base.copy(); p[20] = 106; p[30] = 98
check('excursions', excursions(sec, p, 100.0, 15, 4.0, +1, ZERO), (1.5, 0.5))
print('all', ok, 'checks passed')
