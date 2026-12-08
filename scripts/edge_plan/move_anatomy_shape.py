"""Move anatomy: is the market a coin flip at every point of a move, or are there points where the next few points lean one way? (the user 2026-12-08: understand
the market's micro patterns 'with huge certainty' and size up at those points, 'like the .2R idea but with a better shape'; and 'it sounds like you're absolving
yourself of analyzing the moves yourself'). DESCRIPTION (tests = 0), NQ 1-minute bars 2016-10..2025-05-16 only, nothing later.
Every 5th minute of the cash session (bar closes 09:35..15:30), known at that bar's close (cv-118): the current swing (causal zigzag, reversal 0.10 ADR20, the SAME
function as break_run_move_position.py, hr-022), how far that swing has gone (/ ADR20) and how far price has pulled back from the swing's extreme (/ the reversal size).
Two trades from the next bar's open, each with a stop of 1 unit (u = 0.05 ADR20, ~20 points at today's ADR) and a target of t units (0.2 / 0.5 / 1 / 2):
  WITH  = in the swing's direction (continuation), AGAINST = the other way (fade). First touch on 1-minute bars; a bar touching both = a loss; out at 16:00.
A coin-flip market hits +t before -1 with probability 1 / (1 + t). Per bucket: hit rate vs that line, and net units a trade after $3 round trip (day-blocked 90 %).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/move_anatomy_shape.py selftest|run"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import break_run_model as BRM  # noqa: E402
import break_run_move_position as MP  # noqa: E402
QV = BRM.QV
ROOT = BRM.MAIN_ROOT; OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'move_anatomy_shape')
U_ADR, TARGETS, COST_USD, USD_PT = 0.05, (0.2, 0.5, 1.0, 2.0), 3.0, 2.0
FIRST_CLK, LAST_CLK, END_CLK, STEP = 575, 930, 960, 5


def walk(o, h, l, c, j, j1, side, u, t):
    """Trade from the open of bar j to the close of bar j1 (inclusive). Returns units: +t at target, -1 at stop (both in one bar = stop), else the 16:00 mark."""
    e = o[j]; hh, ll = h[j:j1 + 1], l[j:j1 + 1]
    if side == 1:
        hit_s = np.flatnonzero(ll <= e - u); hit_t = np.flatnonzero(hh >= e + t * u)
    else:
        hit_s = np.flatnonzero(hh >= e + u); hit_t = np.flatnonzero(ll <= e - t * u)
    ks = hit_s[0] if len(hit_s) else 10 ** 9; kt = hit_t[0] if len(hit_t) else 10 ** 9
    if ks == 10 ** 9 and kt == 10 ** 9:
        return side * (c[j1] - e) / u, 0
    return (-1.0, -1) if ks <= kt else (t, 1)


def selftest():
    o = np.array([100., 100, 100, 100]); h = np.array([100.5, 101, 102.5, 100]); l = np.array([99.5, 99.5, 99.8, 99])
    c = np.array([100., 100.5, 102, 99.5]); ok = []
    ok.append(('long t=2 u=1 hits the target on bar 2', walk(o, h, l, c, 0, 3, 1, 1.0, 2.0) == (2.0, 1)))
    ok.append(('long u=0.4: bar 0 low 99.5 is through the stop', walk(o, h, l, c, 0, 3, 1, 0.4, 2.0) == (-1.0, -1)))
    ok.append(('short t=1 u=1: bar 1 high 101 touches the stop first', walk(o, h, l, c, 0, 3, -1, 1.0, 1.0) == (-1.0, -1)))
    h2 = np.array([100.3, 100.3]); l2 = np.array([99.8, 99.8]); c2 = np.array([100.1, 100.2])
    ok.append(('neither: marked at the last close', abs(walk(np.array([100., 100]), h2, l2, c2, 0, 1, 1, 1.0, 1.0)[0] - 0.2) < 1e-12))
    h3 = np.array([101.5]); l3 = np.array([98.5])
    ok.append(('both in one bar = a loss', walk(np.array([100.]), h3, l3, np.array([100.]), 0, 0, 1, 1.0, 1.0) == (-1.0, -1)))
    for nm, v in ok:
        print('PASS' if v else 'FAIL', nm)
    sys.exit(0 if all(v for _, v in ok) else 1)


def ci(dates, x):
    s = pd.Series(np.asarray(x, float), index=pd.to_datetime(dates)).groupby(level=0).sum().sort_index(); k = len(s) / len(x)
    lo, hi = QV.block_ci(s.to_numpy(), 0.90); return [round(float(np.mean(x)), 3), round(lo * k, 3), round(hi * k, 3)]


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run'
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family='move_anatomy_20261208', dataWindow='2016-10..2025-05-16 NQ 1-minute bars (calib frame); nothing later', kind='EXPLORE', tests=0,
                            script='scripts/edge_plan/move_anatomy_shape.py', prereg='this file docstring (description only)', ref='move anatomy shape 20261208',
                            label='move anatomy: hit rate of +t before -1 (u = 0.05 ADR20) with / against the current swing, by swing size so far and pullback depth, vs the coin-flip line', notes={}))],
                           cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    B = BRM.V.frame('NQ', 'calib'); B = B[B.ns <= BRM.CUTOFF_NS].reset_index(drop=True); A = MP.adr20_table(B)
    td = pd.to_datetime(B.trade_date).to_numpy(); adr = pd.Series(pd.to_datetime(B.trade_date)).map(A).to_numpy(float)
    o, h, l, c, clk = (B[x].to_numpy(float) for x in ('open', 'high', 'low', 'close', 'clock'))
    thr = np.where(np.isfinite(adr), adr * MP.ZZ, np.inf); st, piv, ext, _, _ = MP.zigzag(h, l, thr)
    # last cash bar of each session (clock <= 960)
    cash = (clk >= 571) & (clk <= END_CLK); last = pd.Series(np.arange(len(B))[cash], index=td[cash]).groupby(level=0).max()
    end_of = pd.Series(td).map(last).to_numpy()
    dec = np.flatnonzero((clk >= FIRST_CLK) & (clk <= LAST_CLK) & (clk % STEP == 0) & np.isfinite(adr) & (st != 0) & (td >= np.datetime64('2016-10-01')))
    dec = dec[(dec + 1 < len(B))]; dec = dec[td[dec + 1] == td[dec]]
    rows = []
    for k in dec:
        j, j1, a = k + 1, int(end_of[k]), adr[k]; s = int(st[k]); u = U_ADR * a
        leg = abs(ext[k] - piv[k]) / a; pb = abs(ext[k] - c[k]) / thr[k]
        rec = dict(k=int(k), trade_date=td[k], clock=int(clk[k]), side=s, leg=leg, pullback=pb, u=u, cost_u=COST_USD / (USD_PT * u))
        for t in TARGETS:
            for nm, sd in (('with', s), ('against', -s)):
                v, hit = walk(o, h, l, c, j, j1, sd, u, t); rec[f'{nm}_{t}'] = v; rec[f'{nm}_{t}_hit'] = hit
        rows.append(rec)
    X = pd.DataFrame(rows); X.to_parquet(os.path.join(OUT, 'points.parquet'))
    lq = X.leg.quantile([.25, .5, .75]).to_numpy(); X['q_leg'] = pd.cut(X.leg, [-np.inf, *lq, np.inf], labels=['leg Q1 (young)', 'leg Q2', 'leg Q3', 'leg Q4 (long)'])
    X['q_pb'] = pd.cut(X.pullback, [-np.inf, 1 / 3, 2 / 3, np.inf], labels=['at the extreme', 'mid pullback', 'deep pullback'])
    res = dict(look=int(open(mk).read().strip()), n=int(len(X)), days=int(X.trade_date.nunique()), leg_cuts=[round(float(v), 3) for v in lq], median_cost_u=round(float(X.cost_u.median()), 3), cells={})

    def cell(S):
        out = dict(n=int(len(S)))
        for t in TARGETS:
            line = 1 / (1 + t)
            for nm in ('with', 'against'):
                hit = S[f'{nm}_{t}_hit']; res_ = hit != 0
                out[f'{nm}_{t}'] = dict(hit=round(float((hit == 1).mean()), 4), hit_resolved=round(float((hit[res_] == 1).mean()), 4) if res_.any() else None, line=round(line, 4),
                                       net_u=ci(S.trade_date, S[f'{nm}_{t}'] - S.cost_u))
        return out
    res['cells']['all'] = cell(X)
    for (a, b), S in X.groupby(['q_leg', 'q_pb'], observed=True):
        res['cells'][f'{a} | {b}'] = cell(S)
    for a, S in X.groupby('q_leg', observed=True):
        res['cells'][str(a)] = cell(S)
    for b, S in X.groupby('q_pb', observed=True):
        res['cells'][str(b)] = cell(S)
    json.dump(res, open(rp, 'w'), indent=1, default=str)
    print('look', res['look'], 'points', res['n'], 'days', res['days'], 'leg cuts (ADR)', res['leg_cuts'], 'median cost (units)', res['median_cost_u'])
    for nm, v in res['cells'].items():
        print('== %-36s n %6d' % (nm, v['n']))
        for t in TARGETS:
            w, ag = v[f'with_{t}'], v[f'against_{t}']
            print('   t=%.1f line %.3f | WITH hit %.3f (resolved %.3f) net %s | AGAINST hit %.3f (resolved %.3f) net %s' % (t, w['line'], w['hit'], w['hit_resolved'], w['net_u'], ag['hit'], ag['hit_resolved'], ag['net_u']))


if __name__ == '__main__':
    {'selftest': selftest, 'run': run}[sys.argv[1]]()
