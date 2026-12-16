#!/usr/bin/env python3
"""The euro (6E) into the 09:55 Tokyo fix on gotobi days (register row 555, prereg docs/GOTOBI_TOKYO_FIX_6E_PREREG_20261214.md).
Row 548's dates / control / Welch imported unchanged; direction fixed by the mechanism (euro DOWN, D = -1); counted 2016-09..2025-05-16.
Stages: counts | run.  Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/gotobi_tokyo_fix_6e.py <stage>"""
import json, os, subprocess, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'gold_crude'), os.path.join(ROOT, 'scripts', 'quant')): sys.path.insert(0, p)
import gotobi_tokyo_fix as GT  # noqa: E402
G, CS, stage_ab = GT.G, GT.CS, GT.stage_ab

FAMILY = CLAIM = 'gotobi_tokyo_fix_6e_20261214'; PREREG, SCRIPT = 'docs/GOTOBI_TOKYO_FIX_6E_PREREG_20261214.md', 'scripts/edge_plan/gotobi_tokyo_fix_6e.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'gotobi_tokyo_fix_6e'); ALPHA = 0.05; D = -1.0
WARM, WIN, HALF = '2016-06-01', ('2016-09-12', '2025-05-16'), pd.Timestamp('2021-01-01')


def spec():
    r = stage_ab.SPEC['roots']['6E']; f = r['full']; return dict(usd=f['usd_per_point'], cost=2 * f['tick'] * f['usd_per_point'] + 2 * r['prop_lucid']['fee_per_side_usd'])


def counts():
    os.makedirs(OUT, exist_ok=True); d = CS.load('6E', WARM, WIN[1]); A = G.adr20(d); Tg, Tn = GT.tables(d, A, *WIN); sp = spec()
    sg, sn = float(GT.y(Tg).std()), float(GT.y(Tn).std()); se = np.sqrt(sg ** 2 / len(Tg) + sn ** 2 / len(Tn))
    res = dict(gotobi=int(len(Tg)), other=int(len(Tn)), first=str(Tg.index.min().date()), sd_g=round(sg, 4), sd_n=round(sn, 4), mde80_one_sided_05_adr=round(2.49 * se, 4),
               adr_median=float(Tg.adr.median()), cost_usd=round(sp['cost'], 2), cost_adr=round(float(sp['cost'] / sp['usd'] / Tg.adr.median()), 4))
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json')
    if os.path.exists(rp): sys.exit('refused: already run')
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, kind='EXPLORE', tests=1, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=FAMILY,
                            dataWindow=f'{WIN[0]}..{WIN[1]} 6E 1-min bars 09:00-11:00 Tokyo (direction fixed: euro down; counted whole window)',
                            label='Row 555: 6E 09:00 -> 09:55 Tokyo on gotobi days minus other Tokyo sessions, euro DOWN fixed by the mechanism; 1 counted test 2016-09..2025-05'))], cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    d = CS.load('6E', WARM, WIN[1]); A = G.adr20(d); sp = spec(); Tg, Tn = GT.tables(d, A, *WIN)
    xg, xn = D * GT.y(Tg), D * GT.y(Tn); c = GT.welch(xg, xn); ok = c['p_one'] <= ALPHA and c['diff'] > 0
    h = lambda s, early: s[(pd.DatetimeIndex(s.index) < HALF) == early]   # noqa: E731
    net = xg * Tg.adr * sp['usd'] - sp['cost']; me = pd.DatetimeIndex(Tg.index).day >= 28
    res = dict(look=int(open(mk).read().strip()), counted=c, verdict='PASS' if ok else 'NOT SHOWN',
               beside=dict(half_2016_20=GT.welch(h(xg, True), h(xn, True)), half_2021_25=GT.welch(h(xg, False), h(xn, False)),
                           gotobi_raw=CS.stat(xg), other_raw=CS.stat(xn), usd_per_6e=dict(gross=float((xg * Tg.adr * sp['usd']).mean()), net=float(net.mean()), cost=sp['cost']),
                           after_fix_0955_1100=GT.welch(D * GT.y(Tg, 55, 120), D * GT.y(Tn, 55, 120)), month_end=CS.stat(xg[me]), other_gotobi=CS.stat(xg[~me]),
                           by_year={str(k): dict(n=int(len(g)), diff=round(float(g.mean() - xn[pd.DatetimeIndex(xn.index).year == k].mean()), 4)) for k, g in xg.groupby(pd.DatetimeIndex(xg.index).year)}))
    open(rp, 'w').write(json.dumps(res, indent=1, default=float)); print(json.dumps(res, indent=1, default=float))


if __name__ == '__main__':
    {'counts': counts, 'run': run}[sys.argv[1]]()
