"""Audit of row 305 (look 880): (1) the net price change reading recounted from the raw bars by timestamps (close of the 09:58 bar minus close
of the 09:29 bar), compared with the runner's px on every session; (2) H3 (flow with vs against price) by halves and on the registered rule's
own events (ratio fifth), NQ and ES. Logs its own look first (it reads outcomes).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/opening_half_hour_ingredients_audit.py"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import opening_half_hour_ingredients as I  # noqa: E402

V, OUT = I.V, I.OUT


def main():
    mk = os.path.join(OUT, 'look_audit.txt')
    if not os.path.exists(mk):
        lk = dict(family=V.FAMILY, dataWindow='2016-09-09..2025-05-16 NQ+ES (same as look 880)', kind='EXPLORE', tests=0, label='Row 305 audit: independent recount of the net price change reading; H3 by halves and inside the ratio events (descriptive)',
                  script='scripts/edge_plan/opening_half_hour_ingredients_audit.py', prereg=I.PREREG, claimSlug=I.CLAIM, ref='opening_half_hour_20261204_ingredients_audit1', notes={'descriptive': True})
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=I.ROOT, capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit('look not logged: ' + r.stderr[-300:])
        open(mk, 'w').write(r.stdout.strip().splitlines()[-1] + '\n')
    print('look', open(mk).read().strip(), flush=True); h = pd.Timestamp(V.HALVES_AT['calib'])
    for root in ('NQ', 'ES'):
        B, T = I.sessions(root); R = I.rule_rides(B, T)
        et = pd.to_datetime(B.ns, utc=True).dt.tz_convert('America/New_York'); hm = et.dt.strftime('%H:%M')
        c = B.assign(hm=hm.to_numpy()).pivot_table(index='trade_date', columns='hm', values='close', aggfunc='last')
        cnt = B.assign(hm=hm.to_numpy()).groupby('trade_date').contract.nunique()
        px2 = (c['09:58'] - c['09:29']).rename('px2'); M = T['PRICE'].set_index('trade_date').join(px2)
        d = (M.px - M.px2).abs(); print(f'{root} price change recount: sessions {len(M)}, equal within 1e-6 on {int((d < 1e-6).sum())}, largest gap {d.max():.4f}', flush=True)
        for lab, src in (('travel events', 'TRAVEL'), ('ratio events (the registered rule)', 'RATIO'), ('price change events', 'PRICE')):
            X = R[src]; ev = X[X.fifth]; fp = R['FLOW'].set_index('trade_date').p.reindex(ev.trade_date).to_numpy(float); ok = np.isfinite(fp); ev, fp = ev[ok], fp[ok]
            same = np.sign(fp - 0.5) == ev.s.to_numpy(); out = []
            for nm, m in (('all', np.ones(len(ev), bool)), ('to 2020', (ev.trade_date <= h).to_numpy()), ('from 2021', (ev.trade_date > h).to_numpy())):
                a, b = ev[same & m], ev[~same & m]; out.append(f"{nm}: with {a.ride.mean():+.3f} (n {len(a)}) against {b.ride.mean():+.3f} (n {len(b)})")
            print(f'{root} {lab}: ' + ' | '.join(out), flush=True)


if __name__ == '__main__':
    main()
