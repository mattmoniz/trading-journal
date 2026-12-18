"""Register row 618: a sharp 6J half-hour move in Asia hours, then NQ over the next 60 / 120 minutes, traded AGAINST the yen (carry unwind).
Explore note + frozen carry / check rules: docs/YEN_LEADS_NQ_EXPLORE_20261216.md. Reuses busy_push_map (load, boundaries, adr20, build, cell, iv_ctx); hr-022.
  map       row 613's saved half-hour table (2016-09-09..2020-12-31): 4 Asia cells + Europe / ES beside (logs an EXPLORE look first)
  rehearse  the check code on the MAP window: must reproduce the carried cell's map numbers (cv-111)
  check     ONE look, 2021-01-04..2025-05-16
Run: set -a; . ./.env; set +a; scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/yen_leads_nq.py <stage>"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import busy_push_map as BP  # noqa: E402

ROOT = BP.ROOT; OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'yen_leads_nq'); os.makedirs(OUT, exist_ok=True)
MAP_LO, MAP_HI, MAP_SPLIT = '2016-09-09', '2020-12-31', pd.Timestamp('2019-01-01'); CHK_LO, CHK_HI, CHK_SPLIT = '2021-01-04', '2025-05-16', pd.Timestamp('2023-01-01')
CELLS = [(q, h) for q in ('q80', 'q95') for h in (60, 120)]; COST_PTS = 2 * 0.25 + 0.5
MAP_JSON, CARRY_JSON, REH_JSON, CHECK_JSON = (os.path.join(OUT, f) for f in ('map.json', 'carried.json', 'rehearse_ok.json', 'check_read.json'))


def from_points(P, root):
    """Row 613's table has s_h = sign(m) x f_h; recover f_h (rows with m == 0 have no f and are dropped everywhere)."""
    Z = P[(P.root == root) & (P.m != 0) & P.m.notna()].copy(); sg = np.sign(Z.m)
    for h in (60, 120): Z[f'f{h}'] = Z[f's{h}'] / sg
    return Z


def events(J, N, q, h, block, split):
    """J = signal market rows (m, q80 / q95, block), N = outcome market rows (f60 / f120, adr). Same boundary instant 'end'."""
    base = N.groupby('clock')[f'f{h}'].mean()
    E = J[(J.block == block) & (J.m.abs() > J[q]) & J[q].notna()][['end', 'clock', 'trade_date', 'm']].merge(N[['end', f'f{h}', 'adr']], on='end', how='inner')
    E = E[E[f'f{h}'].notna()].copy(); side = -np.sign(E.m)
    E['tr'] = side * E[f'f{h}']; E['ex'] = E.tr - side * E.clock.map(base); E['net'] = E.tr - COST_PTS / E.adr; E['yen_up'] = E.m > 0
    return E


def describe(E, split):
    if len(E) < 20: return dict(n=int(len(E)))
    c = BP.cell(E.ex, E.trade_date); t = BP.cell(E.tr, E.trade_date); nt = BP.cell(E.net, E.trade_date)
    best = E.groupby('trade_date').tr.sum().sort_values().tail(5).index
    return dict(n=int(len(E)), days=c['days'], trade=t['mean'], net=nt['mean'], net_t=round(nt['mean'] / nt['se'], 2) if nt['se'] else None, excess=c['mean'],
                excess_t=round(c['mean'] / c['se'], 2) if c['se'] else None,
                halves_ex=[round(float(E[E.trade_date < split].ex.mean()), 4), round(float(E[E.trade_date >= split].ex.mean()), 4)],
                halves_net=[round(float(E[E.trade_date < split].net.mean()), 4), round(float(E[E.trade_date >= split].net.mean()), 4)],
                ex_without_5_best=round(float(E[~E.trade_date.isin(best)].ex.mean()), 4),
                yen_up_ex=round(float(E[E.yen_up].ex.mean()), 4), yen_down_ex=round(float(E[~E.yen_up].ex.mean()), 4), n_up=int(E.yen_up.sum()))


def log_look(family, window, label, tests):
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=family, dataWindow=window, kind='EXPLORE', tests=tests, script='scripts/edge_plan/yen_leads_nq.py',
                        prereg='docs/YEN_LEADS_NQ_EXPLORE_20261216.md', claimSlug=family, label=label))], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-400:]; return json.loads(r.stdout.strip().splitlines()[-1])['id']


def run_map():
    assert not os.path.exists(MAP_JSON), 'refused: the map has run'
    look = log_look('yen_leads_nq_map_20261216', f'{MAP_LO}..{MAP_HI}', 'Row 618 map: 6J half-hour big move (Asia / Europe hours) -> NQ / ES next 60 / 120 min against the yen', 4)
    P = pd.read_parquet(os.path.join(ROOT, 'scratch', 'edge_plan', 'busy_push_map', 'points.parquet')); J = from_points(P, '6J'); res = dict(look=look, cells={})
    for out in ('NQ', 'ES'):
        N = from_points(P, out)
        for block in ('asia', 'europe'):
            for q, h in CELLS: res['cells'][f'{out}/{block}/{q}/{h}'] = describe(events(J, N, q, h, block, MAP_SPLIT), MAP_SPLIT)
    asia = {k: v for k, v in res['cells'].items() if k.startswith('NQ/asia') and v.get('excess_t') is not None}
    ok = [k for k, v in asia.items() if v['excess_t'] >= 2 and min(v['halves_ex']) > 0 and v['ex_without_5_best'] > 0 and v['yen_up_ex'] > 0 and v['yen_down_ex'] > 0]
    carried = max(ok, key=lambda k: asia[k]['excess_t']) if ok else None; res['carried'] = carried
    json.dump(res, open(MAP_JSON, 'w'), indent=1); json.dump(carried, open(CARRY_JSON, 'w'))
    for k, v in res['cells'].items(): print(f'{k:22s} {json.dumps(v)}')
    print('CARRIED:', carried)


def check_events(lo, hi, q, h, split):
    Z = {}
    for root in ('6J', 'NQ'):
        B = BP.load(root, lo, hi); Z[root] = BP.build(BP.boundaries(B), BP.adr20(B), lo); del B
    J, N = Z['6J'], Z['NQ']; N = N[(N.m != 0) & N.m.notna()]; J = J[(J.m != 0) & J.m.notna()]
    return events(J, N, q, h, 'asia', split)


def rehearse():
    carried = json.load(open(CARRY_JSON)); assert carried, 'nothing carried: NOT SHOWN, no check'
    _, _, q, h = carried.split('/'); E = check_events(MAP_LO, MAP_HI, q, int(h), MAP_SPLIT); d = describe(E, MAP_SPLIT); m = json.load(open(MAP_JSON))['cells'][carried]
    print(json.dumps(dict(rehearse=d, map=m)))
    if d['n'] != m['n'] or abs(d['excess'] - m['excess']) > 1e-4: sys.exit('rehearsal does NOT reproduce the map')
    json.dump(dict(ok=True, cell=carried), open(REH_JSON, 'w')); print('rehearsal OK')


def check():
    assert os.path.exists(REH_JSON) and not os.path.exists(CHECK_JSON), 'refused: rehearse first / already run'
    carried = json.load(open(CARRY_JSON)); _, _, q, h = carried.split('/')
    look = log_look('yen_leads_nq_check_20261216', f'{CHK_LO}..{CHK_HI}', f'Row 618 check: {carried} on 2021-01..2025-05-16, frozen rule', 1)
    E = check_events(CHK_LO, CHK_HI, q, int(h), CHK_SPLIT); d = describe(E, CHK_SPLIT)
    from scipy import stats as SS
    p = float(SS.norm.sf(d['net_t'])) if d.get('net_t') is not None else 1.0; d['p_one'] = round(p, 4)
    d['verdict'] = 'CONFIRMED' if d['net'] > 0 and p <= 0.05 and d['excess'] > 0 and min(d['halves_net']) > 0 else ('LEAN' if d['net'] > 0 and p <= 0.10 else 'NOT CONFIRMED')
    ctx = BP.iv_ctx(E.trade_date); E['hi'] = E.trade_date.map(ctx); d['vix9d_over_vix'] = {'high': round(float(E[E.hi == True].net.mean()), 4), 'low': round(float(E[E.hi == False].net.mean()), 4)}  # noqa: E712
    d['look'] = look; d['usd_trade_at_median_adr'] = round(float(d['net'] * E.adr.median() * 2.0), 2)
    json.dump(d, open(CHECK_JSON, 'w'), indent=1); print(json.dumps(d, indent=1))


if __name__ == '__main__':
    {'map': run_map, 'rehearse': rehearse, 'check': check}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: sys.exit(__doc__))()
