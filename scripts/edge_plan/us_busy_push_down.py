"""Register row 619: US hours, after a big busy half-hour push, short CL (MCL) / RTY (M2K) for 60 minutes. FROZEN prereg docs/US_BUSY_PUSH_DOWN_CHECK_PREREG_20261216.md.
Reuses busy_push_map (load, boundaries, adr20, build, iv_ctx); hr-022.
  rehearse  the check code on the MAP window 2016-09-09..2020-12-31: must reproduce row 613's map (CL n 864 -0.0199, RTY n 395 -0.0276) -> gate file (cv-111)
  check     ONE look on 2021-01-04..2025-05-16
Run: set -a; . ./.env; set +a; scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/us_busy_push_down.py <stage>"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd
from scipy import stats as SS

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import busy_push_map as BP  # noqa: E402

ROOT = BP.ROOT; OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'us_busy_push_down'); os.makedirs(OUT, exist_ok=True)
FAMILY = 'us_busy_push_down_20261216'; CUT = {'CL': 1.838, 'RTY': 1.933}; COST_PTS = {'CL': 0.03, 'RTY': 0.4}; USD_PT = {'CL': 100.0, 'RTY': 5.0}
EXPECT = {'CL': (864, -0.0199), 'RTY': (395, -0.0276)}; GATE, READ = os.path.join(OUT, 'rehearse_ok.json'), os.path.join(OUT, 'check_read.json')
MAP_WIN, CHK_WIN, CHK_SPLIT = ('2016-09-09', '2020-12-31'), ('2021-01-04', '2025-05-16'), pd.Timestamp('2023-01-01')


def frame(root, lo, hi):
    B = BP.load(root, lo, hi); Z = BP.build(BP.boundaries(B), BP.adr20(B), lo); del B
    U = Z[(Z.block == 'us') & Z.m.notna() & (Z.m != 0)].copy(); U['p60'] = U.s60 * np.sign(U.m); U['p30'] = U.s30 * np.sign(U.m); U['p120'] = U.s120 * np.sign(U.m)
    U['base60'] = U.groupby('clock').p60.transform('mean'); U['sig'] = (U.m.abs() > U.q80) & (U.busy > CUT[root])
    U['net'] = -U.p60 - COST_PTS[root] / U.adr; return U


def clus(x, d):
    x = pd.Series(np.asarray(x, float)); d = pd.Series(np.asarray(d)); ok = x.notna(); x, d = x[ok], d[ok]; pm = x.groupby(d.to_numpy()).mean()
    se = float(pm.std(ddof=1) / np.sqrt(len(pm))); return float(x.mean()), se, int(len(x)), int(len(pm))


def summary(U, root, split):
    S = U[U.sig & U.p60.notna()]; m, se, n, days = clus(S.net, S.trade_date); t = m / se; best = S.groupby('trade_date').net.sum().sort_values().tail(5).index
    h0, h1 = S[S.trade_date < split].net.mean(), S[S.trade_date >= split].net.mean()
    return dict(root=root, n=n, days=days, raw_p60=round(float(S.p60.mean()), 4), net=round(m, 4), t=round(t, 2), p_one=float(SS.norm.sf(t)), halves=[round(float(h0), 4), round(float(h1), 4)],
                without_5_best=round(float(S[~S.trade_date.isin(best)].net.mean()), 4), excess_vs_clock=round(float(-(S.p60 - S.base60).mean()), 4),
                down_push=round(float(-S[S.m < 0].p60.mean()), 4), up_push=round(float(-S[S.m > 0].p60.mean()), 4), n_down=int((S.m < 0).sum()),
                short_30=round(float(-S.p30.mean()), 4), short_120=round(float(-S.p120.mean()), 4), usd_trade=round(float((S.net * S.adr).mean() * USD_PT[root]), 2),
                by_year={int(y): round(float(g.net.mean()), 4) for y, g in S.groupby(S.trade_date.dt.year)}, adr_median=round(float(S.adr.median()), 3))


def rehearse():
    out = {}
    for root in ('CL', 'RTY'):
        U = frame(root, *MAP_WIN); S = U[U.sig & U.p60.notna()]; out[root] = (len(S), round(float(S.p60.mean()), 4))
    print(out); bad = [r for r in out if out[r][0] != EXPECT[r][0] or abs(out[r][1] - EXPECT[r][1]) > 1e-4]
    if bad: sys.exit(f'rehearsal does NOT reproduce row 613: {bad}')
    json.dump(out, open(GATE, 'w')); print('rehearsal OK')


def check():
    assert os.path.exists(GATE) and not os.path.exists(READ), 'refused: rehearse first / already read'
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow='2021-01-04..2025-05-16 CL RTY 1-min', kind='EXPLORE', tests=2, script='scripts/edge_plan/us_busy_push_down.py',
                        prereg='docs/US_BUSY_PUSH_DOWN_CHECK_PREREG_20261216.md', claimSlug=FAMILY, label='Row 619 check: US-hours big busy push -> short MCL / M2K 60 min'))], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-300:]; look = json.loads(r.stdout.strip().splitlines()[-1])['id']
    res = {}; Us = {}
    for root in ('CL', 'RTY'): Us[root] = frame(root, *CHK_WIN); res[root] = summary(Us[root], root, CHK_SPLIT)
    ps = [res[k]['p_one'] for k in ('CL', 'RTY')]; adj = [min(1, 2 * min(ps)), max(min(1, 2 * min(ps)), max(ps))]; order = np.argsort(ps)
    holm = {('CL', 'RTY')[order[0]]: adj[0], ('CL', 'RTY')[order[1]]: adj[1]}
    for k in ('CL', 'RTY'):
        v = res[k]; v['p_holm'] = round(holm[k], 4); good = v['net'] > 0 and min(v['halves']) > 0 and v['without_5_best'] > 0
        v['verdict'] = 'CONFIRMED' if good and v['p_holm'] <= 0.10 else ('LEAN' if v['net'] > 0 and v['p_one'] <= 0.10 else 'NOT CONFIRMED')
        S = Us[k][Us[k].sig & Us[k].p60.notna()].copy(); ctx = BP.iv_ctx(S.trade_date); S['hi'] = S.trade_date.map(ctx)
        v['vix9d_over_vix'] = {'high': round(float(S[S.hi == True].net.mean()), 4), 'low': round(float(S[S.hi == False].net.mean()), 4)}  # noqa: E712
    res['look'] = look; json.dump(res, open(READ, 'w'), indent=1); print(json.dumps(res, indent=1))


if __name__ == '__main__':
    {'rehearse': rehearse, 'check': check}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: sys.exit(__doc__))()
