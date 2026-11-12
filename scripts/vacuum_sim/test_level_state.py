"""Unit tests for level_state.py (task S8a). Exit code 0 only if all pass."""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import level_state as L
ok = True
def chk(name, cond, got=''):
    global ok
    print(('PASS ' if cond else 'FAIL ') + name + ('' if cond else f'  got {got}')); ok = ok and bool(cond)

prev = [(np.array([9, 9, 10]), np.array([1.0, 3.0, 5.0])), (np.array([9, 10, 10]), np.array([5.0, np.nan, 7.0]))]
ref = L.hour_ref(prev)
chk('1 hour_ref: hour 9 pools 1,3,5 -> 3; hour 10 pools 5,7 (the NaN is dropped) -> 6', ref == {9: 3.0, 10: 6.0}, ref)
chk('2 hour_ref of an empty list is {}', L.hour_ref([]) == {})
r = L.rel_level(np.array([6.0, 3.0, 9.0, np.nan, 4.0]), np.array([9, 9, 10, 10, 11]), ref)
chk('3 rel_level: 6/3=2, 3/3=1, 9/6=1.5, NaN value -> NaN, hour 11 has no reference -> NaN', np.allclose(r[:3], [2, 1, 1.5]) and np.isnan(r[3]) and np.isnan(r[4]), r)
r0 = L.rel_level(np.array([1.0]), np.array([9]), {9: 0.0})
chk('4 rel_level: a zero reference gives NaN, not inf', np.isnan(r0[0]), r0)
chk('5 run_length [T,T,F,T,T,T,F] -> [1,2,0,1,2,3,0]', list(L.run_length(np.array([1, 1, 0, 1, 1, 1, 0], bool))) == [1, 2, 0, 1, 2, 3, 0])
chk('6 run_length of an empty array is empty', len(L.run_length(np.array([], bool))) == 0)
st = np.array([1, 1, 1, 0, 0, 1, 0, 0, 0, 1], bool); va = np.ones(10, bool)
chk('7 stay_share k=3 at t=2: bars 3,4,5 = F,F,T -> 1/3', abs(L.stay_share(st, va, 2, 3) - 1 / 3) < 1e-12, L.stay_share(st, va, 2, 3))
chk('8 stay_share k=3 at t=6: bars 7,8,9 = F,F,T -> 1/3; at t=7 only 2 bars remain -> None', abs(L.stay_share(st, va, 6, 3) - 1 / 3) < 1e-12 and L.stay_share(st, va, 7, 3) is None)
chk('9 stay_share k=2 at t=0: bars 1,2 both T -> 1.0', L.stay_share(st, va, 0, 2) == 1.0)
vb = va.copy(); vb[[3, 5]] = False
chk('10 stay_share skips invalid bars: k=3 at t=2, next valid are 4,6,7 = F,F,F -> 0.0', L.stay_share(st, vb, 2, 3) == 0.0, L.stay_share(st, vb, 2, 3))
chk('11 stay_share: fewer than k valid bars remain -> None (valid bars after t=2: 4,6,7,8,9; k=6)', L.stay_share(st, vb, 2, 6) is None)
rng = np.random.default_rng(5); good = True
for _ in range(200):
    n = int(rng.integers(5, 60)); s = rng.random(n) < 0.5; v = rng.random(n) < 0.8; k = int(rng.integers(1, 8)); A = L.stay_share_all(s, v, k)
    for t in range(n):
        x = L.stay_share(s, v, t, k)
        if (x is None) != bool(np.isnan(A[t])) or (x is not None and abs(x - A[t]) > 1e-12): good = False
chk('12 stay_share_all equals stay_share at every index on 200 random arrays', good)
g = L.gap_inside(vb, 3)
chk('13 gap_inside: valid=[1,1,1,0,1,0,1,1,1,1], k=3: window of t=2 is 3..5 (holds invalid) True; t=6 window 7..9 all valid False; t=7 window past the end False', bool(g[2]) and not g[6] and not g[7], g)
# hand-built HIT case: 12 bars, hour 9; ref median 2.0 ; values below 2 are LOW; STAY with k=3
vals = np.array([1, 1, 3, 1, 1, 1, 3, 3, 1, 1, 1, 1.0]); hrs = np.full(12, 9); ref2 = L.hour_ref([(np.full(3, 9), np.array([1.0, 2.0, 3.0]))])
rel = L.rel_level(vals, hrs, ref2); low = rel < 1; valid = np.isfinite(rel); rl = L.run_length(low & valid); S = L.stay_share_all(low & valid, valid, 3)
chk('14 hand-built: ref 2.0, LOW = value < 2; run lengths [1,2,0,1,2,3,0,0,1,2,3,4]', list(rl) == [1, 2, 0, 1, 2, 3, 0, 0, 1, 2, 3, 4], rl)
chk('15 hand-built STAY3 at t=1: bars 2,3,4 = F,T,T -> 2/3; at t=5: bars 6,7,8 = F,F,T -> 1/3; at t=9: bars 10,11 only -> NaN', abs(S[1] - 2 / 3) < 1e-12 and abs(S[5] - 1 / 3) < 1e-12 and np.isnan(S[9]), S)
# two-session case: the caller must pass ONE session's window; pooled across sessions the reference is the pooled median
s1 = (np.array([9, 9, 9]), np.array([1.0, 1.0, 1.0])); s2 = (np.array([9, 9, 9]), np.array([10.0, 10.0, 10.0]))
chk('16 two prior sessions pool by value (median of 6 values 1,1,1,10,10,10 = 5.5), not by session mean order', L.hour_ref([s1, s2])[9] == 5.5, L.hour_ref([s1, s2]))
print('ALL PASS' if ok else 'SOME FAILED'); sys.exit(0 if ok else 1)
