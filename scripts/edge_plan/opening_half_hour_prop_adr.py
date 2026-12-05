"""Pass odds of the registered opening rule at different sizes of the daily range (row 296 follow-up to look 867; descriptive, no new rule).
Look 867 put every trade at ONE size: ADR20 = 637.9 points, the median of 2026-06-15..2026-12-03. The rule's own ADR20 for 2026-12-07 is
about 910 points (November's wide days), so a stop on 1 MNQ is about 455 USD, not 321 USD. The evaluation limit and target are fixed in
dollars (2,000 trailing the best end-of-day balance, pass at +3,000), so the odds depend on how many stops fit inside them.
Same trades, same method and functions as look 867 (opening_half_hour_prop: run_path, bootstrap with 20-trade blocks, coin-flip baseline);
only the points-per-ADR20 conversion changes. History 2011-2025 joined (saved look-865 outcomes + the 2016-2025 trades), 1 MNQ.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/opening_half_hour_prop_adr.py"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import opening_half_hour_prop as P  # noqa: E402

V, COST, K = P.V, P.COST, P.SPEC['k']
ADRS = {'a quiet month (September 2026 median)': 390.0, 'the six-month median used so far': V.ADR_TODAY, 'the rule\'s own value for 2026-12-07': 910.4, 'late November\'s peak': 1069.0}
OUT = P.OUT


def main():
    mk = os.path.join(OUT, 'look_prop_adr.txt')
    if not os.path.exists(mk):
        lk = dict(family=V.FAMILY, dataWindow='2011-02..2016-09 (saved look-865 outcomes) + 2016-09..2025-05 NQ (explore history already read): the registered 09:59 rule only', kind='EXPLORE', tests=8,
                  label='Row 296 follow-up: pass odds under the stated evaluation rules at four sizes of the daily range (ADR20 390 / 638 / 910 / 1,069 points), two bands, 1 MNQ, joined history; same method as look 867',
                  script='scripts/edge_plan/opening_half_hour_prop_adr.py', prereg=V.PREREG, claimSlug=V.CLAIM, ref='opening_half_hour_20261204_prop_adr1', notes={'descriptive': True, 'adr_values': ADRS})
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=P.ROOT, capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit('look not logged, nothing read: ' + r.stderr[-300:])
        open(mk, 'w').write(r.stdout.strip().splitlines()[-1] + '\n')
    print('look', open(mk).read().strip(), flush=True)
    S = P.sequences(); X = pd.concat(list(S.values())).drop_duplicates('trade_date').sort_values('trade_date'); yrs = (X.trade_date.max() - X.trade_date.min()).days / 365.25; res = {}
    for lab, adr in ADRS.items():
        stop = 2.0 * (K * adr + COST)
        for band, Z in (('every one-sided opening', X[X.fifth]), ('only the most one-sided tenth', X[(X.p - 0.5).abs() >= 0.4])):
            pnl = 2.0 * (Z.gross.to_numpy(float) / Z.adr.to_numpy(float) * adr - COST); rng = np.random.default_rng(P.SEED); row = dict(adr=adr, stop_usd=stop, trades=int(len(pnl)), per_year=float(len(pnl) / yrs), usd_mean=float(pnl.mean()))
            for strict in (False, True):
                row['strict' if strict else 'closed'] = dict(boot=P.bootstrap(pnl, stop, strict, rng), no_edge=P.bootstrap(pnl, stop, strict, rng, flip=True, cost=2.0 * COST), chron=P.chronological(pnl, stop, strict))
            res[f'{lab} | {band}'] = row; b, s = row['closed'], row['strict']
            print(f"ADR20 {adr:.0f} ({lab}) | {band}: stop {stop:.0f} USD, {row['usd_mean']:+.1f} USD a trade, limit = {P.LIMIT / stop:.1f} stops, target = {P.TARGET / stop:.1f} stops | pass {b['boot']['passed']:.3f} (strict {s['boot']['passed']:.3f}), "
                  f"no edge {b['no_edge']['passed']:.3f} (strict {s['no_edge']['passed']:.3f}), median trades to pass {b['boot']['median_trades_to_pass']:.0f} = {b['boot']['median_trades_to_pass'] / row['per_year'] * 12:.1f} months | "
                  f"every start: passed {b['chron']['passed']:.3f} (strict {s['chron']['passed']:.3f})", flush=True)
    json.dump(res, open(os.path.join(OUT, 'prop_pass_odds_by_adr.json'), 'w'), indent=1)


if __name__ == '__main__':
    main()
