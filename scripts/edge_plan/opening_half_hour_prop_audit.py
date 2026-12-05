"""Audit of looks 873 / 874 (pass odds by range and by plan): an INDEPENDENT recount by another method (cv-020). Descriptive, tests 0, logs
its own look first. The looks used opening_half_hour_prop's path-by-path loop over 20-trade blocks. This draws single trades at random
(no blocks) for 50,000 paths at once with array arithmetic, written separately, a different seed. If the two agree, the loop is right and
streaks matter little; a gap would be the effect of streaks. Also prints the trade-to-trade correlation of the dollars.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/opening_half_hour_prop_audit.py"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import opening_half_hour_prop as P  # noqa: E402   only for the saved trade sequences and the constants (its loop is NOT used here)

V, COST, K, N, CAP = P.V, P.COST, P.SPEC['k'], 50_000, 3000


def odds(pnl, limit, target, stop, strict, rng):
    """Share of N evaluations that reach +target before the balance falls to (best end-of-day balance - limit); one trade a day."""
    bal = np.zeros(N); best = np.zeros(N); alive = np.ones(N, bool); won = np.zeros(N, bool)
    for _ in range(CAP):
        idx = np.flatnonzero(alive)
        if not len(idx):
            break
        if strict:
            room = bal[idx] - (best[idx] - limit); out = room < stop; alive[idx[out]] = False; idx = idx[~out]
        bal[idx] += pnl[rng.integers(0, len(pnl), len(idx))]
        lost = bal[idx] <= best[idx] - limit; alive[idx[lost]] = False; idx = idx[~lost]
        hit = bal[idx] >= target; won[idx[hit]] = True; alive[idx[hit]] = False; idx = idx[~hit]
        best[idx] = np.maximum(best[idx], bal[idx])
    return float(won.mean())


def main():
    mk = os.path.join(P.OUT, 'look_prop_audit.txt')
    if not os.path.exists(mk):
        lk = dict(family=V.FAMILY, dataWindow='the saved outcomes of the registered 09:59 rule, 2011-2025 joined (already read by looks 865 / 867 / 873 / 874)', kind='EXPLORE', tests=0,
                  label='Audit of looks 873 / 874: independent recount of the pass odds (single-trade draws, array arithmetic, another seed) against the 20-trade block bootstrap; lag-1 correlation of trade dollars',
                  script='scripts/edge_plan/opening_half_hour_prop_audit.py', prereg=V.PREREG, claimSlug=V.CLAIM, ref='opening_half_hour_20261204_prop_audit1', notes={'descriptive': True})
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=P.ROOT, capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit('look not logged, nothing read: ' + r.stderr[-300:])
        open(mk, 'w').write(r.stdout.strip().splitlines()[-1] + '\n')
    print('look', open(mk).read().strip(), flush=True)
    S = P.sequences(); X = pd.concat(list(S.values())).drop_duplicates('trade_date').sort_values('trade_date')
    saved = {**json.load(open(os.path.join(P.OUT, 'prop_pass_odds_by_plan.json')))}; rng = np.random.default_rng(874_555); worst = 0.0
    for plan, (limit, target) in (('50K', (2000.0, 3000.0)), ('150K', (4500.0, 9000.0)), ('25K', (1000.0, 1250.0))):
        for lab, adr in (('six-month median', V.ADR_TODAY), ('the rule\'s value for 2026-12-07', 910.4)):
            stop = 2.0 * (K * adr + COST)
            for band, Z in (('every one-sided opening', X[X.fifth]), ('only the most one-sided tenth', X[(X.p - 0.5).abs() >= 0.4])):
                pnl = 2.0 * (Z.gross.to_numpy(float) / Z.adr.to_numpy(float) * adr - COST); a, b = odds(pnl, limit, target, stop, False, rng), odds(pnl, limit, target, stop, True, rng)
                sv = saved[f'{plan} | {lab} | {band}']; s0, s1 = sv['closed']['boot']['passed'], sv['strict']['boot']['passed']; worst = max(worst, abs(a - s0), abs(b - s1))
                print(f'{plan} | ADR20 {adr:.0f} | {band}: single-trade draws {a:.3f} (strict {b:.3f}) | block bootstrap {s0:.3f} (strict {s1:.3f}) | difference {a - s0:+.3f} ({b - s1:+.3f}) | lag-1 correlation of trade dollars {np.corrcoef(pnl[:-1], pnl[1:])[0, 1]:+.3f}', flush=True)
    print(f'largest difference between the two methods: {worst:.3f}')


if __name__ == '__main__':
    main()
