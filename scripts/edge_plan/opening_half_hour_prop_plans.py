"""Pass odds of the registered opening rule by evaluation plan size (row 296 follow-up to looks 867 / 873; descriptive, no new rule).
Plan numbers are from Lucid's help pages as fetched 2026-12-05 (LucidFlex page dated 2026-10-19, LucidPro 2026-08-26): profit target /
maximum loss per account size. NOT confirmed by the user, and the pages do not state the drawdown type or the lock rule on those pages:
this uses the rule the user stated on 2026-11-02 (the limit trails the best END-OF-DAY balance) for every size.
Same trades, method and functions as look 867 (opening_half_hour_prop.run_path / bootstrap, joined history 2011-2025, 1 MNQ), at two sizes
of the daily range: the six-month median (ADR20 638) and the rule's own value for 2026-12-07 (910).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/opening_half_hour_prop_plans.py"""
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
PLANS = {'25K': (1000.0, 1250.0), '50K': (2000.0, 3000.0), '100K': (3000.0, 6000.0), '150K': (4500.0, 9000.0)}      # (maximum loss, profit target) USD
ADRS = {'six-month median': V.ADR_TODAY, 'the rule\'s value for 2026-12-07': 910.4}
OUT = P.OUT


def main():
    mk = os.path.join(OUT, 'look_prop_plans.txt')
    if not os.path.exists(mk):
        lk = dict(family=V.FAMILY, dataWindow='2011-02..2016-09 (saved look-865 outcomes) + 2016-09..2025-05 NQ (explore history already read): the registered 09:59 rule only', kind='EXPLORE', tests=16,
                  label='Row 296 follow-up: pass odds by evaluation plan size (Lucid help-page targets / loss limits for 25K, 50K, 100K, 150K; unconfirmed by the user) at ADR20 638 and 910, two bands, 1 MNQ, joined history; same method as look 867',
                  script='scripts/edge_plan/opening_half_hour_prop_plans.py', prereg=V.PREREG, claimSlug=V.CLAIM, ref='opening_half_hour_20261204_prop_plans1', notes={'descriptive': True, 'plans_usd_loss_target': PLANS, 'adr_values': ADRS})
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=P.ROOT, capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit('look not logged, nothing read: ' + r.stderr[-300:])
        open(mk, 'w').write(r.stdout.strip().splitlines()[-1] + '\n')
    print('look', open(mk).read().strip(), flush=True)
    S = P.sequences(); X = pd.concat(list(S.values())).drop_duplicates('trade_date').sort_values('trade_date'); yrs = (X.trade_date.max() - X.trade_date.min()).days / 365.25; res = {}
    for plan, (limit, target) in PLANS.items():
        P.LIMIT, P.TARGET = limit, target                                                       # run_path reads the module's limit and target
        for lab, adr in ADRS.items():
            stop = 2.0 * (K * adr + COST)
            for band, Z in (('every one-sided opening', X[X.fifth]), ('only the most one-sided tenth', X[(X.p - 0.5).abs() >= 0.4])):
                pnl = 2.0 * (Z.gross.to_numpy(float) / Z.adr.to_numpy(float) * adr - COST); rng = np.random.default_rng(P.SEED); row = dict(limit=limit, target=target, adr=adr, stop_usd=stop, per_year=float(len(pnl) / yrs), best_day_share_of_target=float(pnl.max() / target))
                for strict in (False, True):
                    row['strict' if strict else 'closed'] = dict(boot=P.bootstrap(pnl, stop, strict, rng), no_edge=P.bootstrap(pnl, stop, strict, rng, flip=True, cost=2.0 * COST))
                res[f'{plan} | {lab} | {band}'] = row; b, s = row['closed'], row['strict']
                print(f"{plan} (limit {limit:.0f}, target {target:.0f}) | ADR20 {adr:.0f} | {band}: stop {stop:.0f} USD = {limit / stop:.1f} stops inside the limit, {target / stop:.1f} to the target | pass {b['boot']['passed']:.3f} (strict {s['boot']['passed']:.3f}), "
                      f"no edge {b['no_edge']['passed']:.3f} (strict {s['no_edge']['passed']:.3f}), undecided after 3,000 trades {b['boot']['undecided']:.3f} | median trades to pass {b['boot']['median_trades_to_pass']:.0f} = {b['boot']['median_trades_to_pass'] / row['per_year'] * 12:.1f} months | "
                      f"a target day = {row['best_day_share_of_target']:.0%} of the profit target", flush=True)
    json.dump(res, open(os.path.join(OUT, 'prop_pass_odds_by_plan.json'), 'w'), indent=1)


if __name__ == '__main__':
    main()
