"""Row 347 addendum 4: a plain per-path recount of funded_payouts.run, written from section 14's words (not from the vectorized code)."""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (os.path.join(HERE, '..', 'quant'), HERE):
    sys.path.insert(0, _p)
import funded_payouts as FP  # noqa: E402
import size_on_proven as SP  # noqa: E402

RULES = {'50K': (50000.0, 2000.0, 150.0, 2000.0, 500.0, 2000.0, 2500.0), '100K': (100000.0, 3000.0, 200.0, 2500.0, 750.0, 2500.0, 3000.0), '150K': (150000.0, 4500.0, 250.0, 3000.0, 1000.0, 3000.0, 3500.0)}


def one(seq, stop, size, plan, cushion, flex_profit, strict):
    start, limit, day_min, flex_cap, goal, cap1, cap2 = RULES[size]; lock_at = start + 100.0; trail_end = start + limit + 100.0
    bal = start; best = bal; floor = start - limit; locked = False; q = 0; cyc = 0.0; big = 0.0; npay = 0; tot = 0.0; paid = []; lost = first = live = -1; on = True
    for t, v in enumerate(seq):
        if on and strict and bal - floor < stop:
            lost = t; on = False
        if on:
            bal += v
            if bal <= floor:
                lost = t; on = False
        if on:
            best = max(best, bal); locked = locked or best > trail_end; floor = lock_at if locked else best - limit; q += int(v >= day_min); cyc += v; big = max(big, v)
            if plan == 'flex':
                amt = min(flex_cap, 0.5 * (bal - start if flex_profit == 'total' else cyc), bal - lock_at - cushion); ok = q >= 5 and cyc > 0 and amt >= 500.0
            else:
                amt = min(cap1 if npay == 0 else cap2, bal - max(trail_end, lock_at + cushion)); ok = cyc >= goal and big <= 0.4 * cyc and amt >= 500.0
            if ok:
                bal -= amt; tot += 0.9 * amt; npay += 1; first = t if first < 0 else first; locked = True; floor = lock_at; q = 0; cyc = 0.0; big = 0.0
                if plan == 'flex' and npay >= 5:
                    live = t; on = False
        paid.append(tot)
    return paid, npay, lost, first, live


if __name__ == '__main__':
    D, _ = SP.days(); so = D.so.to_numpy(float); rng = np.random.default_rng(99); FP.PATHS = 300; _, ix = FP.paths(so, rng); X = so[ix]; bad = tot = 0
    for size, P in FP.SIZES.items():
        for k in (1, 2):
            for strict in (False, True):
                for plan, mult, fp in (('flex', 0.5, 'total'), ('flex', 1.5, 'total'), ('flex', 1.0, 'cycle'), ('pro', 1.0, 'total'), ('pro', 1.5, 'total')):
                    paid, npay, lost, first, live = FP.run(k * X, k * SP.SO_STOP, size, plan, mult * P['limit'], fp, strict)
                    for i in range(len(X)):
                        p, n, l, f, lv = one(k * X[i], k * SP.SO_STOP, size, plan, mult * P['limit'], fp, strict); tot += 1
                        bad += int(not (np.allclose(p, paid[i]) and n == npay[i] and l == lost[i] and f == first[i] and lv == live[i]))
    print(f'{tot - bad} of {tot} path-by-rule results equal the plain recount', 'audit clean' if bad == 0 else 'AUDIT FAILED')
