"""Target grid for the three NQ Sim1 setups (the user 2026-12-08: 'How do these numbers look with [the retest] and the strong open setups ... under different targets').
DESCRIPTION ONLY (tests = 0), NQ 2016-10..2025-05-16, nothing later. Stop unchanged in every row; only the target moves (in R = the stop distance); 'none' = no target,
out at the setup's own clock exit (break and run 16:00, strong open the 120th minute). Dollars on ONE MNQ after a 3 dollar round trip, at today's size (each book's own
ADR scaling). Walks: break and run / retest with break_run_context_table.walk (the same walk that reproduces both books, hr-022); the strong open with the same walk
over its own 120-minute window (stop before target inside a bar).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/target_grid_nq_setups.py run"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import break_run_context_table as CT  # noqa: E402
import roster_priority as RP  # noqa: E402
ADV, BRM, XR, GBR = CT.ADV, CT.BRM, CT.XR, CT.GBR
ROOT = BRM.MAIN_ROOT; OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'target_grid_nq_setups')
BR_K = (0.5, 1.0, 2.0, 3.0, 4.0, 6.0, 8.0, None); SO_K = (0.5, 1.0, 1.5, 2.0, 3.0, None)


def ci(dates, x):
    return CT.ci(dates, x)


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run'
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family='target_grid_20261208', dataWindow='2016-10..2025-05-16 NQ: break and run book (4,063), its retest entries, the strong open book (926); nothing later', kind='EXPLORE', tests=0,
                            script='scripts/edge_plan/target_grid_nq_setups.py', prereg='this file docstring (description only)', ref='target grid nq setups 20261208',
                            label="the user's question: break and run, the retest and the strong open under different targets (stop unchanged); description only", notes={}))], cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    TR, _ = ADV._load_fit_frames(); E = ADV._load_saved_book(); assert (TR.ns.to_numpy() == E.ns.to_numpy()).all() and len(TR) == 4063
    B = BRM.V.frame('NQ', 'calib'); B = B[B.ns <= BRM.CUTOFF_NS].reset_index(drop=True)
    ns, o, h, l, c, kc = (B[x].to_numpy() for x in ('ns', 'open', 'high', 'low', 'close', 'contract'))
    i0 = np.searchsorted(ns, E.ns.to_numpy()) + 1; i1 = np.searchsorted(ns, E.end_ns.to_numpy()) + 1; n = len(TR)
    side, ent, adr, D = TR.side.to_numpy(int), TR.entry.to_numpy(float), TR.adr.to_numpy(float), E.dist.to_numpy(float); up = side == 1
    td = pd.to_datetime(E.trade_date).to_numpy()
    res = dict(look=int(open(mk).read().strip()), break_run={}, retest={}, strong_open={})

    def grid_book(name, j, e, stp, intr, keep, i_end, dates, to_usd):
        R = np.abs(e - stp)
        for k in BR_K if name != 'strong_open' else SO_K:
            G = np.full(len(e), np.nan)
            for q in np.flatnonzero(keep):
                s = int(sd[q]); tg = (e[q] + s * k * R[q]) if k is not None else (e[q] + s * 1e9)
                if name != 'strong_open' and k is not None:
                    tg = GBR.grid(tg, s == 1)
                G[q] = CT.walk(o, h, l, c, int(j[q]), int(i_end[q]), s, float(e[q]), float(stp[q]), float(tg), bool(intr[q]))[0]
            u = to_usd(G[keep], q_adr[keep]); d = dates[keep]
            res[name]['none' if k is None else f'{k:g}R'] = dict(n=int(keep.sum()), win=round(float((G[keep] > 0).mean()), 3), usd=CT.ci(d, u))

    # break and run, market entry (4R must reproduce the saved book)
    sd, q_adr = side, adr
    stp = np.array([GBR.grid(ent[k] - side[k] * GBR.F * D[k], not up[k]) for k in range(n)])
    grid_book('break_run', i0, ent, stp, np.zeros(n, bool), np.ones(n, bool), i1, td, BRM._to_usd)
    # the retest (row 386's own entries)
    fill, e2, cd2, g2, r2, wb = XR.retest(ns, o, h, l, c, E); j2 = (i0 + np.nan_to_num(wb, nan=0)).astype(int); far = np.where(up, E.L.to_numpy(float), E.H.to_numpy(float)); D2 = side * (e2 - far)
    edge = np.where(up, E.H.to_numpy(float), E.L.to_numpy(float)); intr = fill & (e2 == edge) & ~(side * (o[np.clip(j2, 0, len(o) - 1)] - edge) < 0)
    st2 = np.array([GBR.grid(e2[k] - side[k] * GBR.F * D2[k], not up[k]) if fill[k] else np.nan for k in range(n)])
    grid_book('retest', j2, np.where(fill, e2, np.nan), st2, intr, fill, i1, td, BRM._to_usd)
    # the strong open: stop and the current target 0.25 ADR (its own adr), 120 minutes
    S = pd.read_parquet(RP.SO_BOOK); S = S[S.fifth.astype(bool)].reset_index(drop=True); S = S[pd.to_datetime(S.trade_date) <= pd.Timestamp(RP.HI)].reset_index(drop=True)
    j = np.searchsorted(ns, S.start_ns.to_numpy()); assert (ns[j] == S.start_ns.to_numpy()).all()
    iend = np.searchsorted(ns, S.start_ns.to_numpy() + RP.SO_HORIZON * RP.NS)
    for q in range(len(S)):
        br = np.flatnonzero(kc[j[q]:iend[q]] != kc[j[q]])
        if len(br):
            iend[q] = j[q] + br[0]
    sd = S.s.to_numpy(int); q_adr = S.adr.to_numpy(float); e = S.entry.to_numpy(float); stp = e - sd * RP.SO_K * q_adr
    so_usd = lambda g, a: 2.0 * (g / a * RP.ADR_NOW) - 3.0  # noqa: E731
    grid_book('strong_open', j, e, stp, np.zeros(len(S), bool), np.ones(len(S), bool), iend, pd.to_datetime(S.trade_date).to_numpy(), so_usd)
    res['parity'] = dict(break_run_4R_on_file=round(float(TR.usd_p0.mean()), 2), strong_open_1R_on_file_cost2=48.30)
    json.dump(res, open(rp, 'w'), indent=1)
    print('look', res['look'], 'parity', res['parity'])
    for nm in ('break_run', 'retest', 'strong_open'):
        print('==', nm)
        for k, v in res[nm].items():
            print('   %-5s n %4d win %.3f  $/trade %+.2f [%+.2f, %+.2f]' % (k, v['n'], v['win'], *v['usd']))


if __name__ == '__main__':
    {'run': run}[sys.argv[1]]()
