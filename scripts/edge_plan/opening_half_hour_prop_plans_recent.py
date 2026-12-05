"""Pass odds by evaluation plan size IF THE EDGE IS WHAT THE LAST 18 MONTHS SHOWED (row 298 follow-up; user 2026-12-05: plan size by
'the highest, most probable success rate'). The 164 held-back trades of the registered rule (saved rides of looks 888 / 889; no bar is
read again), resampled with the same functions as look 874 (opening_half_hour_prop.bootstrap, opening_half_hour_prop_audit.odds), the
same plan numbers (Lucid help pages, unconfirmed by the user; end-of-day trailing as the user stated), 1 MNQ. Descriptive: 164 trades
is a small sample, so these are 'if the next stretch looks like the last one' figures, not estimates of the truth.
Usage: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/opening_half_hour_prop_plans_recent.py"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import opening_half_hour_prop_plans as PP  # noqa: E402
import opening_half_hour_prop_audit as AU  # noqa: E402

P, V, COST, K = PP.P, PP.V, PP.COST, PP.K
SEALED_OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'opening_half_hour_sealed')


def main():
    mk = os.path.join(SEALED_OUT, 'look_plans_recent.txt')
    if not os.path.exists(mk):
        lk = dict(family=V.FAMILY, dataWindow='saved rides of looks 888 / 889 (held-back 2025-05-19..2026-12-04, 164 NQ events; no bar re-read)', kind='EXPLORE', tests=0,
                  label='Row 298 follow-up: pass odds by Lucid plan size (25K / 50K / 100K / 150K, help-page numbers) resampling the 164 held-back trades, 1 MNQ, ADR20 910 and 638',
                  script='scripts/edge_plan/opening_half_hour_prop_plans_recent.py', prereg='docs/OPENING_HALF_HOUR_FORWARD_PREREG_20261204.md', claimSlug='opening_half_hour_sealed_20261204', ref='opening_half_hour_20261204_plans_recent1', notes={'post_hoc': True, 'descriptive': True})
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=V.ROOT, capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit('look not logged: ' + r.stderr[-300:])
        open(mk, 'w').write(r.stdout.strip().splitlines()[-1] + '\n')
    print('look', open(mk).read().strip(), flush=True)
    Z = pd.read_parquet(os.path.join(SEALED_OUT, 'sealed_NQ.parquet')); Z = Z[Z.fifth].sort_values('trade_date'); yrs = (Z.trade_date.max() - Z.trade_date.min()).days / 365.25; res = {}
    for plan, (limit, target) in PP.PLANS.items():
        P.LIMIT, P.TARGET = limit, target
        for adr in (910.4, V.ADR_TODAY):
            stop = 2.0 * (K * adr + COST); pnl = 2.0 * (Z.gross.to_numpy(float) / Z.adr.to_numpy(float) * adr - COST); o = {}
            for strict in (False, True):
                b = P.bootstrap(pnl, stop, strict, np.random.default_rng(P.SEED)); o['strict' if strict else 'closed'] = (b['passed'], AU.odds(pnl, limit, target, stop, strict, np.random.default_rng(298_555)), b['median_trades_to_pass'], b['undecided'])
            c, s = o['closed'], o['strict']; res[f'{plan} | {adr:.0f}'] = dict(limit=limit, target=target, stop=stop, usd=float(pnl.mean()), closed=c[:2], strict=s[:2], trades=c[2], months=c[2] / (len(Z) / yrs) * 12, undecided=c[3])
            print(f'{plan} (limit {limit:.0f}, target {target:.0f}) | ADR20 {adr:.0f}: {pnl.mean():+.2f} USD a trade, stop {stop:.0f} = {limit / stop:.1f} inside the limit | pass {c[0]:.3f} / {c[1]:.3f} (strict {s[0]:.3f} / {s[1]:.3f}) | '
                  f'undecided after 3,000 trades {c[3]:.3f} | median trades to pass {c[2]:.0f} = {c[2] / (len(Z) / yrs) * 12:.1f} months', flush=True)
    json.dump(res, open(os.path.join(SEALED_OUT, 'plans_recent.json'), 'w'), indent=1, default=float)


if __name__ == '__main__':
    main()
