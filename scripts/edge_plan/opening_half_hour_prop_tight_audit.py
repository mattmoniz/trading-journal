"""Audit of register row 302 (look 876): the tight stop and target scored from EXACT FILLS. Descriptive, in-sample, logs its own look first.
Look 876 scored the tight form on one-minute bars. A tight trade is over in about five minutes, so minute bars are coarse for it. Look 863
saved the exact first passage from the raw trades for every 2016-2025 session (scratch/edge_plan/opening_half_hour/why_ticks_NQ.npz:
entry at the first trade at or after 09:59:00, +-0.25 and +-0.10 ADR20, 120 minutes; a stop fills at the first trade through it) and the
trade-level reading at 09:59 (why_reads_NQ.parquet, read 599). This recomputes the pass odds from those saved outcomes (no bar or trade
is read again) and sets them beside the minute-bar version. NQ 2016-09..2025-05 only; nothing from 2011-2016 or the held-back year.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/opening_half_hour_prop_tight_audit.py"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import opening_half_hour_prop as P  # noqa: E402
import opening_half_hour_prop_audit as AU  # noqa: E402

V, COST = P.V, P.COST
WHY = os.path.join(P.ROOT, 'scratch', 'edge_plan', 'opening_half_hour')
DELAYS = (-1200, -900, -600, -300, -120, -60, -30, -10, -1, 0, 1, 2, 5, 10, 30, 60, 120, 300, 600, 900, 1800)      # opening_half_hour_why.DELAYS (seconds from 10:00:00)
KS = (0.25, 0.10)                                                                                                 # opening_half_hour_why.KS
LIMIT, TARGET = 2000.0, 3000.0


def main():
    mk = os.path.join(P.OUT, 'look_prop_tight_audit.txt')
    if not os.path.exists(mk):
        lk = dict(family=V.FAMILY, dataWindow='saved exact-fill outcomes of look 863 (NQ 2016-09..2025-05, every trade 09:40-12:00 already read): the 09:59 events, entry 09:59:00, +-0.25 and +-0.10 ADR20', kind='EXPLORE', tests=4,
                  label='Row 302 audit: the tight stop and target from exact fills (saved look-863 outcomes): ride, dollars and pass odds at 1 MNQ on the 50K plan at ADR20 638 and 910, two bands, beside the minute-bar version of look 876',
                  script='scripts/edge_plan/opening_half_hour_prop_tight_audit.py', prereg=V.PREREG, claimSlug='opening_half_hour_tight_barrier_20261205', ref='opening_half_hour_20261204_prop_tight_audit1', notes={'descriptive': True, 'in_sample': True})
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=P.ROOT, capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit('look not logged, nothing read: ' + r.stderr[-300:])
        open(mk, 'w').write(r.stdout.strip().splitlines()[-1] + '\n')
    print('look', open(mk).read().strip(), flush=True)
    import opening_half_hour_why as W                                             # constants only: the saved arrays must have been built with these
    assert tuple(W.DELAYS) == DELAYS and tuple(W.KS) == KS
    Z = np.load(os.path.join(WHY, 'why_ticks_NQ.npz'), allow_pickle=False); pos = {d: i for i, d in enumerate(Z['date'])}; j = DELAYS.index(-60)
    R = pd.read_parquet(os.path.join(WHY, 'why_reads_NQ.parquet')); R = R[R['read'] == 599].sort_values('trade_date').reset_index(drop=True)
    idx = np.array([pos.get(d, -1) for d in R.trade_date.dt.strftime('%Y-%m-%d')]); R = R[idx >= 0].reset_index(drop=True); idx = idx[idx >= 0]; s = R.s.to_numpy(); yrs = (R.trade_date.max() - R.trade_date.min()).days / 365.25
    P.LIMIT, P.TARGET = LIMIT, TARGET; res = {}
    for q, k in enumerate(KS):
        fp = Z['rides'][idx, j, q, :]; a = np.where(s == 1, fp[:, 0], fp[:, 2]); pts = np.where(s == 1, fp[:, 1], fp[:, 3]); secs = fp[:, 4]; ok = np.isfinite(a)
        for band, m in (('every one-sided opening', R.fifth.to_numpy() & ok), ('only the most one-sided tenth', ((R.p_er - 0.5).abs() >= 0.4).to_numpy() & ok)):
            ride, g, adr0 = a[m], pts[m], R.adr.to_numpy(float)[m]
            print(f"exact fills, +-{k} ADR20 | {band}: n {int(m.sum())}, targets minus stops {ride.mean():+.4f}, target / stop / neither [{int((ride > 0).sum())}, {int((ride < 0).sum())}, {int((ride == 0).sum())}], median minutes held {np.median(secs[m]) / 60:.1f}", flush=True)
            for al, adr in (('six-month median', V.ADR_TODAY), ('the rule\'s value for 2026-12-07', 910.4)):
                stop = 2.0 * (k * adr + COST); pnl = 2.0 * (g / adr0 * adr - COST); rng = np.random.default_rng(P.SEED); rng2 = np.random.default_rng(302_777); row = dict(n=int(m.sum()), ride=float(ride.mean()), adr=adr, stop_usd=stop, usd_mean=float(pnl.mean()), edge_per_stop=float(pnl.mean() / stop))
                for strict in (False, True):
                    row['strict' if strict else 'closed'] = dict(block=P.bootstrap(pnl, stop, strict, rng)['passed'], block_no_edge=P.bootstrap(pnl, stop, strict, rng, flip=True, cost=2.0 * COST)['passed'], single=AU.odds(pnl, LIMIT, TARGET, stop, strict, rng2))
                tt = P.bootstrap(pnl, stop, False, np.random.default_rng(P.SEED))['median_trades_to_pass']; row['median_trades_to_pass'] = tt; res[f'{k} | {band} | {al}'] = row; c, st = row['closed'], row['strict']
                print(f"   ADR20 {adr:.0f}: stop {stop:.0f} USD = {LIMIT / stop:.1f} stops inside the limit, {row['usd_mean']:+.2f} USD a trade = {row['edge_per_stop']:+.3f} of a stop | pass: blocks {c['block']:.3f} (strict {st['block']:.3f}), single draws {c['single']:.3f} (strict {st['single']:.3f}) | "
                      f"no edge {c['block_no_edge']:.3f} (strict {st['block_no_edge']:.3f}) | median trades to pass {tt:.0f} = {tt / (m.sum() / yrs) * 12:.1f} months", flush=True)
    json.dump(res, open(os.path.join(P.OUT, 'prop_pass_odds_tight_exact.json'), 'w'), indent=1, default=float)


if __name__ == '__main__':
    main()
