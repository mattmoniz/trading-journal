#!/usr/bin/env python3
"""Register row 684 follow-up: FORWARD paper log of the LEAN version V3 (no orders).

OOB ORB, the live scanner's fire, stop 0.14 x cash-hours ADR20 from the fill (fits the $200 cap on 1 MNQ), no target, out at the 15:54 close.
Prereg docs/OOB_ORB_TIGHT_STOP_PREREG_20261217.md (Forward section). The same fire, ADR and walker as the explore run (oob_tight_stop.py, hr-022).
  log   nightly: sessions from 2026-12-18 -> trades.parquet; BLIND counts -> public/forward_shadow_counts.json key oobTightStopPaper
  read  the ONE read at 60 forward trades or 2027-09-30: mean real $/trade (1 MNQ, $3 cost) > 0, stationary bootstrap one-sided p <= 0.05 (logs a FORWARD look first)
Power: SD ~ $270 a trade, so 60 trades see only ~ $110 a trade (80%); the read is a broken-or-not check, it cannot confirm a ~ $20 edge.
Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/statbook/oob_tight_stop_forward.py <stage>"""
import datetime, json, os, subprocess, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import oob_tight_stop as OT  # noqa: E402
OUT = os.path.join(OT.REPO, 'scratch', 'statbook', 'oob_tight_stop_forward'); COUNTS = os.path.join(OT.REPO, 'public', 'forward_shadow_counts.json')
KEY, FWD_FROM, READ_N, READ_BY, VERSION = 'oobTightStopPaper', '2026-12-18', 60, '2027-09-30', 'V3'


def trades():
    OT.LO, OT.HI = pd.Timestamp(FWD_FROM), pd.Timestamp(datetime.date.today())
    F, D, states, n_sess = OT.fires(); F = F[F.a_day.notna()].reset_index(drop=True)
    if not len(F): return F, states, n_sess
    W = OT.walk_all(F, D, VERSION, now=0.0)   # now=0 switches the fit test off (V3's 0.14 A stop always fits); pts are raw points
    F['pts'] = [w[0] for w in W]; F['stop_pts'] = [OT.bracket(VERSION, r.e, r.side, r.orh, r.orl, r.a_day)[2] for r in F.itertuples()]
    F['how'] = [w[2] for w in W]; F['usd'] = OT.USD_PT * F.pts - OT.USD_PT * OT.SLIP_PT - OT.COMM
    return F, states, n_sess


def log():
    os.makedirs(OUT, exist_ok=True); F, states, n_sess = trades()
    if len(F): F.to_parquet(os.path.join(OUT, 'trades.parquet'))
    n = int(F.pts.notna().sum()) if len(F) else 0; due = (n >= READ_N or datetime.date.today().isoformat() >= READ_BY) and not os.path.exists(os.path.join(OUT, 'read.json'))
    blk = dict(row=684, since=FWD_FROM, sessions=int(n_sess), trades=n, target=READ_N, read_by=READ_BY, ready_for_read=bool(due),
               last_trade=str(F.day.max().date()) if len(F) else None, updated=datetime.datetime.now().astimezone().isoformat(timespec='seconds'))
    try: cur = json.load(open(COUNTS))
    except (OSError, ValueError): cur = {}
    cur[KEY] = blk; tmp = f'{COUNTS}.ots.{os.getpid()}.tmp'; json.dump(cur, open(tmp, 'w'), indent=1); os.replace(tmp, COUNTS); print('counts', json.dumps(blk))


def read():
    import validate as QV
    mk = os.path.join(OUT, 'look_read.txt')
    if not os.path.exists(mk): sys.exit('no look marker: log the FORWARD look first, then write its id to ' + mk)
    F = pd.read_parquet(os.path.join(OUT, 'trades.parquet')); u = F.usd.dropna().to_numpy()
    p = QV.stationary_boot_p(u, reps=4000); res = dict(look=int(open(mk).read()), n=len(u), usd=float(u.mean()), p_one=p, ci90=QV.block_ci(u),
                                                     verdict='CONFIRMED' if (p <= 0.05 and u.mean() > 0) else ('SAME SIGN' if u.mean() > 0 else 'BROKEN'))
    json.dump(res, open(os.path.join(OUT, 'read.json'), 'w'), indent=1); print(json.dumps(res))


if __name__ == '__main__':
    {'log': log, 'read': read}[sys.argv[1] if len(sys.argv) > 1 else 'log']()
