"""Audit of row 306 (look 883), post hoc, from the SAVED 2011-2016 rides (no 2011-2016 bar is read again) plus an in-sample re-read of
2016-2025 for the pooled pass odds. Logs its own look first. Descriptive: nothing here changes the verdict.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/opening_half_hour_tight_vault_audit.py"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import opening_half_hour_tight_vault as T  # noqa: E402
import opening_half_hour_prop as P  # noqa: E402
import opening_half_hour_prop_audit as AU  # noqa: E402

V, K, LIMIT, TARGET = T.V, T.K_TIGHT, 2000.0, 3000.0


def main():
    mk = os.path.join(T.OUT, 'look_audit.txt')
    if not os.path.exists(mk):
        lk = dict(family=V.FAMILY, dataWindow='saved rides of look 883 (2011-02..2016-09-08) and look 865; 2016-09-09..2025-05-16 NQ re-read (in-sample)', kind='EXPLORE', tests=0,
                  label='Row 306 audit: ordinary days by band and year, tight vs registered on the same sessions, when the tight trade ends, pass odds at 1 MNQ on 2011-2016 / 2016-2025 / pooled',
                  script='scripts/edge_plan/opening_half_hour_tight_vault_audit.py', prereg=T.PREREG, claimSlug=T.CLAIM, ref='opening_half_hour_20261204_tight_audit1', notes={'post_hoc': True, 'descriptive': True})
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=V.ROOT, capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit('look not logged: ' + r.stderr[-300:])
        open(mk, 'w').write(r.stdout.strip().splitlines()[-1] + '\n')
    print('look', open(mk).read().strip(), flush=True)
    Z = pd.read_parquet(os.path.join(T.OUT, 'vault_NQ_tight.parquet')); R = pd.read_parquet(os.path.join(V.OUT, 'vault_NQ_IN_BEFORE.parquet'))
    M = Z.merge(R[['trade_date', 'ride']].rename(columns={'ride': 'ride_reg'}), on='trade_date'); d = (M.p - 0.5).abs(); se = lambda x: x.std() / np.sqrt(len(x))  # noqa: E731
    print('A. 2011-2016, every session by how one-sided the opening was (tight | registered barrier):')
    for lo, hi in ((0, .1), (.1, .2), (.2, .3), (.3, .4), (.4, .51)):
        q = M[(d >= lo) & (d < hi)]; print(f'   |pct - 0.5| {lo:.1f}-{hi:.1f}: n {len(q)}, tight {q.ride.mean():+.4f} (se {se(q.ride):.3f}) | registered {q.ride_reg.mean():+.4f}')
    mid = M[d < 0.3]; print('   ordinary days (middle three fifths) by year, tight: ' + ', '.join(f'{y} {q.ride.mean():+.3f} ({len(q)})' for y, q in mid.groupby(mid.trade_date.dt.year)))
    print(f'   ordinary days long {mid[mid.s == 1].ride.mean():+.4f} ({int((mid.s == 1).sum())}) / short {mid[mid.s == -1].ride.mean():+.4f} ({int((mid.s == -1).sum())}); registered barrier on them {mid.ride_reg.mean():+.4f}')
    ev = M[M.fifth]
    print('B. events, tight outcome against registered outcome (rows tight -1 / 0 / +1, columns registered -1 / 0 / +1):'); print(pd.crosstab(ev.ride, ev.ride_reg).to_string())
    print('C. events, when the tight trade ends (bar 1 = the 09:59 bar, bar 2 = the 10:00 bar):')
    for lab, q in (('in bar 1', ev[ev.bars_to_exit == 1]), ('in bar 2', ev[ev.bars_to_exit == 2]), ('bars 3-10', ev[(ev.bars_to_exit >= 3) & (ev.bars_to_exit <= 10)]), ('after bar 10', ev[ev.bars_to_exit > 10]), ('never', ev[ev.bars_to_exit.isna()])):
        print(f'   {lab}: n {len(q)}, targets minus stops {q.ride.mean() if len(q) else float("nan"):+.4f}, share of the net count {q.ride.sum() / ev.ride.sum():.3f}')
    print(f'   barrier size in points then: median {K * ev.adr.median():.1f} (5th-95th pct {K * ev.adr.quantile(.05):.1f} to {K * ev.adr.quantile(.95):.1f}); cost 1.0 point a round trip')
    era = (ev.gross - V.Q.COST); print(f'   at the sizes of the time: {2 * era.mean():+.2f} USD a trade on 1 MNQ after costs, {int((era > 0).sum())} winners / {int((era <= 0).sum())} losers')
    # D. pass odds, 1 MNQ, 50K plan: 2011-2016 (untouched until look 883), 2016-2025 (in-sample), pooled
    B = V.frame('NQ', 'calib'); C = V.rides(B, V.table(B, T.SPEC['clock'], T.SPEC['reading']), T.SPEC['delay'], K, T.SPEC['horizon']); C = C[C.fifth]; del B
    P.LIMIT, P.TARGET = LIMIT, TARGET; res = {}
    for name, Q in (('2011-2016', ev), ('2016-2025 (in-sample)', C), ('pooled 2011-2025', pd.concat([ev[['trade_date', 'gross', 'adr', 'ride', 'p']], C[['trade_date', 'gross', 'adr', 'ride', 'p']]]).sort_values('trade_date'))):
        yrs = (Q.trade_date.max() - Q.trade_date.min()).days / 365.25
        for band, S in (('every event', Q), ('outer tenth', Q[(Q.p - 0.5).abs() >= 0.4])):
            for adr in (T.ADR_NOW, T.ADR_MED):
                stop = 2.0 * (K * adr + V.Q.COST); pnl = 2.0 * (S.gross.to_numpy(float) / S.adr.to_numpy(float) * adr - V.Q.COST); o = {}
                for strict in (False, True):
                    rng, rng2 = np.random.default_rng(P.SEED), np.random.default_rng(306_555)
                    o['strict' if strict else 'closed'] = (P.bootstrap(pnl, stop, strict, rng)['passed'], AU.odds(pnl, LIMIT, TARGET, stop, strict, rng2), P.bootstrap(pnl, stop, strict, rng, flip=True, cost=2.0 * V.Q.COST)['passed'])
                tt = P.bootstrap(pnl, stop, False, np.random.default_rng(P.SEED))['median_trades_to_pass']; c, s = o['closed'], o['strict']
                res[f'{name} | {band} | {adr:.0f}'] = dict(n=int(len(S)), ride=float(S.ride.mean()), usd=float(pnl.mean()), stop=stop, closed=c, strict=s, trades_to_pass=tt, months=tt / (len(S) / yrs) * 12)
                print(f'D. {name} | {band} | ADR20 {adr:.0f}: n {len(S)}, {S.ride.mean():+.4f}, {pnl.mean():+.2f} USD a trade, stop {stop:.0f} | pass {c[0]:.3f} / {c[1]:.3f} (strict {s[0]:.3f} / {s[1]:.3f}) | no edge {c[2]:.3f} (strict {s[2]:.3f}) | {tt:.0f} trades = {tt / (len(S) / yrs) * 12:.1f} months', flush=True)
    json.dump(res, open(os.path.join(T.OUT, 'audit_pass_odds.json'), 'w'), indent=1, default=float)


if __name__ == '__main__':
    main()
