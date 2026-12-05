"""The tight stop and target (+-0.10 ADR20) as a sizing lever for the opening rule (register row 302; plan in
docs/OPENING_HALF_HOUR_VAULT_PREREG_20261204.md section 11, written before the run). DESCRIPTIVE and IN-SAMPLE: NQ 2016-09-09..2025-05-16
only (the history the rule was found on; the tight barrier was one of several looked at there in look 863). 2011-2016 is never loaded.
Same events, entry, horizon, costs and scoring as the registered rule (opening_half_hour_vault.rides); only the barrier changes. Pass odds
at 1 MNQ on the 50K plan by the two methods of section 10 (opening_half_hour_prop.bootstrap and opening_half_hour_prop_audit.odds).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/opening_half_hour_prop_tight.py"""
import json
import os
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import opening_half_hour_prop as P  # noqa: E402
import opening_half_hour_prop_audit as AU  # noqa: E402

V, COST, SPEC = P.V, P.COST, P.SPEC
BARRIERS = {'registered (0.25 ADR20)': SPEC['k'], 'tight (0.10 ADR20)': 0.10}
ADRS = {'six-month median': V.ADR_TODAY, 'the rule\'s value for 2026-12-07': 910.4}
LIMIT, TARGET = 2000.0, 3000.0


def main():
    mk = os.path.join(P.OUT, 'look_prop_tight.txt')
    if not os.path.exists(mk):
        lk = dict(family=V.FAMILY, dataWindow='2016-09-09..2025-05-16 NQ 1-min bars (explore history already read; the tight barrier was read there by look 863)', kind='EXPLORE', tests=4,
                  label='Row 302: the tight stop and target (+-0.10 ADR20) as a sizing lever, in-sample: ride, dollars and pass odds at 1 MNQ on the 50K plan at ADR20 638 and 910, two bands, beside the registered barrier on the same history',
                  script='scripts/edge_plan/opening_half_hour_prop_tight.py', prereg=V.PREREG, claimSlug='opening_half_hour_tight_barrier_20261205', ref='opening_half_hour_20261204_prop_tight1', notes={'descriptive': True, 'in_sample': True, 'barriers': BARRIERS})
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=P.ROOT, capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit('look not logged, nothing read: ' + r.stderr[-300:])
        open(mk, 'w').write(r.stdout.strip().splitlines()[-1] + '\n')
    print('look', open(mk).read().strip(), flush=True)
    B = V.frame('NQ', 'calib'); E = V.table(B, SPEC['clock'], SPEC['reading']); yrs = (E.trade_date.max() - E.trade_date.min()).days / 365.25; res = {}; P.LIMIT, P.TARGET = LIMIT, TARGET
    for bl, k in BARRIERS.items():
        X = V.rides(B, E, SPEC['delay'], k, SPEC['horizon'])
        for band, Z in (('every one-sided opening', X[X.fifth]), ('only the most one-sided tenth', X[(X.p - 0.5).abs() >= 0.4])):
            p, ci, _ = V.p_one(Z.ride, Z.trade_date); base = dict(n=int(len(Z)), ride=float(Z.ride.mean()), ci90=ci, p_one_sided=float(p), barriers=[int((Z.ride > 0).sum()), int((Z.ride < 0).sum()), int((Z.ride == 0).sum())],
                                                              by_year_positive=[int((Z.groupby(Z.trade_date.dt.year).ride.mean() > 0).sum()), int(Z.trade_date.dt.year.nunique())])
            print(f"{bl} | {band}: n {base['n']}, targets minus stops {base['ride']:+.4f} [90% {ci[0]:+.4f}, {ci[1]:+.4f}] (in-sample), target / stop / neither {base['barriers']}, years above zero {base['by_year_positive'][0]} of {base['by_year_positive'][1]}", flush=True)
            for al, adr in ADRS.items():
                stop = 2.0 * (k * adr + COST); pnl = 2.0 * (Z.gross.to_numpy(float) / Z.adr.to_numpy(float) * adr - COST); rng = np.random.default_rng(P.SEED); rng2 = np.random.default_rng(302_555); row = dict(base, adr=adr, stop_usd=stop, usd_mean=float(pnl.mean()), edge_per_stop=float(pnl.mean() / stop))
                for strict in (False, True):
                    row['strict' if strict else 'closed'] = dict(block=P.bootstrap(pnl, stop, strict, rng)['passed'], block_no_edge=P.bootstrap(pnl, stop, strict, rng, flip=True, cost=2.0 * COST)['passed'], single=AU.odds(pnl, LIMIT, TARGET, stop, strict, rng2))
                tt = P.bootstrap(pnl, stop, False, np.random.default_rng(P.SEED))['median_trades_to_pass']; row['median_trades_to_pass'] = tt; res[f'{bl} | {band} | {al}'] = row; c, s = row['closed'], row['strict']
                print(f"   ADR20 {adr:.0f}: stop {stop:.0f} USD = {LIMIT / stop:.1f} stops inside the limit, {row['usd_mean']:+.2f} USD a trade = {row['edge_per_stop']:+.3f} of a stop | pass: blocks {c['block']:.3f} (strict {s['block']:.3f}), single draws {c['single']:.3f} (strict {s['single']:.3f}) | "
                      f"no edge {c['block_no_edge']:.3f} (strict {s['block_no_edge']:.3f}) | median trades to pass {tt:.0f} = {tt / (len(Z) / yrs) * 12:.1f} months", flush=True)
    json.dump(res, open(os.path.join(P.OUT, 'prop_pass_odds_tight.json'), 'w'), indent=1, default=float)


if __name__ == '__main__':
    main()
