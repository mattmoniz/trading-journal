"""Audit of row 307's screen (look 885), 2016-2025 NQ, in-sample re-read; logs its own look first. (1) POSITIVE CONTROL: the same code
pointed at the 09:30 New York open must reproduce the known 09:59 travel rule (row 305: 923 events, +0.093). (2) Each clock in points:
barrier trades against time exits. Descriptive; changes no verdict.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/clock_times_audit.py"""
import json
import os
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import clock_times as C  # noqa: E402

OV = C.OV


def main():
    mk = os.path.join(C.OUT, 'look_audit.txt')
    if not os.path.exists(mk):
        lk = dict(family=C.FAMILY, dataWindow='2016-09-09..2025-05-16 NQ 1-min bars (in-sample re-read)', kind='EXPLORE', tests=0, label='Row 307 audit: positive control at the 09:30 open (must reproduce the 09:59 travel rule) and each clock split into barrier trades and time exits, in points',
                  script='scripts/edge_plan/clock_times_audit.py', prereg=C.PREREG, claimSlug=C.CLAIM, ref='clock_times_20261205_audit1', notes={'post_hoc': True})
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=OV.ROOT, capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit('look not logged: ' + r.stderr[-300:])
        open(mk, 'w').write(r.stdout.strip().splitlines()[-1] + '\n')
    print('look', open(mk).read().strip(), flush=True)
    B = OV.frame('NQ', 'calib')
    Z = OV.rides(B, C.clock_table(B, 'America/New_York', 570), 0, C.K, C.HORIZON); Z = Z[Z.fifth]
    R = OV.rides(B, OV.table(B, 599, 'mv'), 0, C.K, C.HORIZON); R = R[R.fifth]; M = Z.merge(R[['trade_date', 'ride', 's']], on='trade_date', suffixes=('', '_v'))
    print(f'POSITIVE CONTROL 09:30 open via clock_times: events {len(Z)}, targets minus stops {Z.ride.mean():+.4f} | the vault module travel rule: events {len(R)}, {R.ride.mean():+.4f} | '
          f'same days {len(M)}, same side and outcome on {int(((M.s == M.s_v) & (M.ride == M.ride_v)).sum())}')
    for n, (tz, m) in C.CLOCKS.items():
        X = OV.rides(B, C.clock_table(B, tz, m), 0, C.K, C.HORIZON); X = X[X.fifth]; g = X.gross / X.adr * C.ADR_NOW; hit = X.ride != 0
        print(f'{n}: mean points a trade at ADR20 910 before costs {g.mean():+.2f} (barrier trades {int(hit.sum())}: {g[hit].mean():+.1f}; time exits {int((~hit).sum())}: {g[~hit].mean():+.2f}); '
              f'median absolute move of a time exit {np.median(np.abs(g[~hit])):.0f} points; barrier distance {C.K * C.ADR_NOW:.0f}')


if __name__ == '__main__':
    main()
