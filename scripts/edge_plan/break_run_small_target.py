"""The user 2026-12-08: 'What if we do .2 r with more size?' DESCRIPTION ONLY (tests = 0), the 4,063 saved break and run trades 2016-10-07..2025-05-16, nothing later.
Targets 0.2 / 0.3 / 0.5 / 1 R (R = D / 4, the stop unchanged, out at 16:00), the rule's own walk (break_run_reach.usd_at). Per target: hit share, dollars a trade on one MNQ
(ADR 941.4, cost 3), the hit share needed to break even, and per-day sd. Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/break_run_small_target.py"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import break_run_advisor as ADV  # noqa: E402
import break_run_reach as BRR  # noqa: E402
BRM = ADV.BRM; OUT = os.path.join(BRM.MAIN_ROOT, 'scratch', 'edge_plan', 'break_run_small_target'); os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look.txt')
if not os.path.exists(mk):
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family='break_run_model_20261208', dataWindow='2016-10-07..2025-05-16 NQ: the 4,063 saved break and run trades; nothing later', kind='EXPLORE', tests=0,
                        script='scripts/edge_plan/break_run_small_target.py', prereg='docs/BREAK_RUN_MODEL_DESIGN_20261208.md', claimSlug='break_run_model_20261208', ref='small target 0.2R 20261208',
                        label="the user's question: a 0.2R target with more size; description only", notes={}))], cwd=BRM.MAIN_ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
TR, _ = ADV._load_fit_frames(); E = ADV._load_saved_book()
B = BRM.V.frame('NQ', 'calib'); B = B[B.ns <= BRM.CUTOFF_NS].reset_index(drop=True); ns, o, h, l, c = (B[x].to_numpy() for x in ('ns', 'open', 'high', 'low', 'close')); del B
i0 = np.searchsorted(ns, E.ns.to_numpy()) + 1; i1 = np.searchsorted(ns, E.end_ns.to_numpy()) + 1; n = len(TR)
side, ent, risk, adr = TR.side.to_numpy(int), TR.entry.to_numpy(float), TR.risk.to_numpy(float), TR.adr.to_numpy(float); stp = ent - side * risk; unit = E.dist.to_numpy(float) / 4.0
td = pd.to_datetime(TR.trade_date)
print('look', open(mk).read().strip(), '| median R in points at ADR 941.4:', round(float(np.median(unit / adr * 941.4)), 1), '| at ADR 638:', round(float(np.median(unit / adr * 638)), 1))
for r_t in (0.2, 0.3, 0.5, 1.0, 4.0):
    u = np.array([BRR.usd_at(o, h, l, c, int(i0[k]), int(i1[k]), int(side[k]), ent[k], stp[k], adr[k], r_t, unit[k]) for k in range(n)])
    win = u > 0; s = pd.Series(u, index=td).groupby(level=0).sum()
    w, lo = u[win].mean(), u[~win].mean(); need = -lo / (w - lo)
    print(f'{r_t:>3}R: wins {win.mean():.1%} (needed {need:.1%} to break even) | avg win {w:+.0f} avg loss {lo:+.0f} | a trade {u.mean():+.2f} | 2019+ {u[td.dt.year >= 2019].mean():+.2f} | day sd {s.std():.0f}')
