#!/usr/bin/env python3
"""Row 521 addendum (describe only, 0 counted tests): a broker-side safety stop for the gap seat (the order path needs one working stop; row 519 had none).
Trades = row 521's live-realistic book (NQ range-sized signal read on the 09:29 close, entry at the 09:30 open, out at the 09:59 bar close).
Stop at k x ADR20 from the entry, walked bar by bar 09:30..09:59: a bar opening beyond the stop fills at its open (cv-030), else at the stop; +1 tick slippage.
Usage: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/authors_gap_stop.py"""
import json, os, subprocess, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'quant'))
import authors_gap_preopen as GP  # noqa: E402
import authors_gap_reversal as AG  # noqa: E402
import noise_band_momentum as NB  # noqa: E402
OUT = os.path.join(GP.ROOT, 'scratch', 'edge_plan', 'authors_gap_stop'); os.makedirs(OUT, exist_ok=True)
r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family='authors_gap_preopen_20261214', dataWindow='2016-09-29..2025-05-16 NQ 1-minute bars; nothing later', kind='EXPLORE', tests=0,
                    script='scripts/edge_plan/authors_gap_stop.py', prereg=GP.PREREG, claimSlug='authors_gap_preopen_20261214', ref='authors gap stop 20261214',
                    label='Row 521 addendum, describe only: safety stop k x ADR20 on the gap seat book (09:29 signal, 09:30 entry, 10:00 exit)'))], cwd=GP.ROOT, capture_output=True, text=True)
assert r.returncode == 0, r.stderr[-300:]; look = json.loads(r.stdout.strip().splitlines()[-1])['id']
g, F, idx, days, sp = AG.setup('NQ'); A = NB.adr20(g, F); z, cut = AG.pct_cut(g, idx, A); O, C, K = GP.preopen('NQ', g['days'][idx])
b = GP.book(g, idx, A, O, C, 570, 'T3', cut)       # T = 09:30: signal on the 09:29 close, entry at the 09:30 open (e930 == entry)
pos = {day: i for i, day in enumerate(g['days'])}; tick, usd, cost = sp['tick'], sp['usd'], sp['cost']; res = dict(look=look, n=int(len(b)))
mae = []
for _, t in b.iterrows():
    d = pos[t.day]; lo, hi = g['low'][d][:30], g['high'][d][:30]
    mae.append(((t.entry - np.nanmin(lo)) if t.side > 0 else (np.nanmax(hi) - t.entry)) / A[d])
res['mae_adr'] = dict(median=float(np.median(mae)), p75=float(np.quantile(mae, .75)), p90=float(np.quantile(mae, .9)), max=float(np.max(mae)))
for k in (None, 0.25, 0.35, 0.5, 0.75):
    pts, hit = [], 0
    for _, t in b.iterrows():
        d = pos[t.day]; s = t.side; px = t.exit
        if k is not None:
            st = t.entry - s * k * A[d]
            for m in range(30):
                o, h, l = g['open'][d][m], g['high'][d][m], g['low'][d][m]
                if s > 0 and np.isfinite(l) and l <= st: px = min(o, st) - tick; hit += 1; break
                if s < 0 and np.isfinite(h) and h >= st: px = max(o, st) + tick; hit += 1; break
        pts.append(s * (px - t.entry))
    net = np.array(pts) * usd - cost
    res[f'k_{k}'] = dict(stopped=hit, mean=float(net.mean()), worst=float(net.min()), sum=float(net.sum()))
json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1); print(json.dumps(res, indent=1))
