"""The user 2026-12-08: 'During a high-VIX moment, would that be a situation to extend a target or go for a longer target?' DESCRIPTION ONLY (tests = 0), the 4,063 saved
break and run trades 2016-10-07..2025-05-16, nothing later. By the map's VIX reading at the break (thirds of the book) and by VIX1D / VIX (thirds, where present, from
2022-05): share of trades whose run reaches 4R / 6R / 8R (R = D / 4, the stop unchanged), and dollars a trade on one MNQ (ADR 941.4, cost 3) for targets 3 / 4 / 6 / 8 R
and no target (out at 16:00). Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/break_run_vix_target.py"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import break_run_advisor as ADV  # noqa: E402
import break_run_reach as BRR  # noqa: E402
BRM = ADV.BRM; QV = BRM.QV; ROOT = BRM.MAIN_ROOT
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'break_run_vix_target'); os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look.txt')
if not os.path.exists(mk):
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family='break_run_model_20261208', dataWindow='2016-10-07..2025-05-16 NQ: the 4,063 saved break and run trades + map VIX readings; nothing later', kind='EXPLORE', tests=0,
                        script='scripts/edge_plan/break_run_vix_target.py', prereg='docs/BREAK_RUN_MODEL_DESIGN_20261208.md', claimSlug='break_run_model_20261208', ref='vix and the target 20261208',
                        label="the user's question: extend the break and run target when VIX is high; description only", notes={}))], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
TR, _ = ADV._load_fit_frames(); E = ADV._load_saved_book()
M = pd.read_parquet(os.path.join(ROOT, 'scratch', 'edge_plan', 'trade_path_map', 'map_factors.parquet'), columns=['cell', 'ns', 'vix', 'vix1d_ratio'])
F = TR[['cell', 'ns', 'trade_date']].merge(M, on=['cell', 'ns'], how='left', validate='one_to_one')
B = BRM.V.frame('NQ', 'calib'); B = B[B.ns <= BRM.CUTOFF_NS].reset_index(drop=True); ns, o, h, l, c = (B[x].to_numpy() for x in ('ns', 'open', 'high', 'low', 'close')); del B
i0 = np.searchsorted(ns, E.ns.to_numpy()) + 1; i1 = np.searchsorted(ns, E.end_ns.to_numpy()) + 1; n = len(TR)
side, ent, risk, adr = TR.side.to_numpy(int), TR.entry.to_numpy(float), TR.risk.to_numpy(float), TR.adr.to_numpy(float); stp = ent - side * risk; unit = E.dist.to_numpy(float) / 4.0
reach = np.array([BRR.reach_r(h, l, int(i0[k]), int(i1[k]), int(side[k]), ent[k], stp[k], unit[k]) for k in range(n)])
U = {t: np.array([BRR.usd_at(o, h, l, c, int(i0[k]), int(i1[k]), int(side[k]), ent[k], stp[k], adr[k], t, unit[k]) for k in range(n)]) for t in (3.0, 4.0, 6.0, 8.0, 1e6)}
assert np.allclose(U[4.0], TR.usd_p0.to_numpy(float), atol=1e-6)
td = pd.to_datetime(F.trade_date)


def ci(idx, x):
    s = pd.Series(x[idx], index=td[idx]).groupby(level=0).sum().sort_index(); lo, hi = QV.block_ci(s.to_numpy(), 0.90); k = len(s) / idx.sum(); return '%+.1f [%+.1f, %+.1f]' % (x[idx].mean(), lo * k, hi * k)


print('look', open(mk).read().strip())
for col, names in (('vix', ('low', 'middle', 'high')), ('vix1d_ratio', ('low', 'middle', 'high'))):
    v = F[col].to_numpy(float); ok = np.isfinite(v); q = np.quantile(v[ok], [1 / 3, 2 / 3]); g = np.where(~ok, 'na', np.where(v <= q[0], names[0], np.where(v <= q[1], names[1], names[2])))
    print(f'== {col} (cuts {q[0]:.2f} / {q[1]:.2f}; {ok.sum()} trades with a reading)')
    for nm in names:
        k = g == nm
        print(f'  {nm:6s} n {k.sum():4d} | reach 4R {np.mean(reach[k] >= 4):.0%} 6R {np.mean(reach[k] >= 6):.0%} 8R {np.mean(reach[k] >= 8):.0%} | rule 4R {ci(k, U[4.0])} | 6R minus rule {ci(k, U[6.0] - U[4.0])} | 8R minus rule {ci(k, U[8.0] - U[4.0])} | no target minus rule {ci(k, U[1e6] - U[4.0])} | 3R minus rule {ci(k, U[3.0] - U[4.0])}')
