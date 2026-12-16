#!/usr/bin/env python3
"""The S&P in the five minutes before Europe's closing auctions (register row 538, prereg docs/EURO_CLOSE_LAST5_PREREG_20261214.md).
Xetra, Euronext and the London Stock Exchange all start their closing auction call at the same instant: 17:30 Frankfurt / Paris = 16:30 London
(about 11:30 New York). Index trackers and funds marked to the European close must trade in those auctions; the question is whether US index futures
carry a push into them (the shape gold showed before its London auction, rows 514 / 536).
x = side * (P[17:30] - P[17:25]) / ADR20 on ES, Frankfurt wall clock (clock_step.table, gold_clock_times.price_at / adr20).
PICK (described): 2016-11-01..2020-12-31, side = sign of the mean step. CHECK (the 1 counted test): 2021-01-01..2025-05-16; mean x > 0, one-sided
stationary-bootstrap p <= 0.05. NQ, the auction call itself, controls, index-review Fridays, month-ends and contexts are described beside.
Stages: selftest | counts | run.  Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/euro_close_last5.py <stage>"""
import json, os, subprocess, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
import clock_step as CS  # noqa: E402

FAMILY = CLAIM = 'euro_close_last5_20261214'; PREREG, SCRIPT = 'docs/EURO_CLOSE_LAST5_PREREG_20261214.md', 'scripts/edge_plan/euro_close_last5.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'euro_close_last5'); TZ = 'Europe/Berlin'; ALPHA = 0.05
WARM, PICK, CHECK = '2016-09-09', ('2016-11-01', '2020-12-31'), ('2021-01-01', '2025-05-16')
CLOCK = (17, 30); CONTROLS = {'ctl_1630_berlin': (16, 30), 'ctl_1830_berlin': (18, 30)}
OFFS = (-15, -10, -5, 0, 6, 10, 15, 30)              # 0 = 17:30 call start; 6 = 17:36, the auction price is set by then
COST = {'ES': dict(usd=5.0, cost=2 * 1.25 + 2 * 0.50), 'NQ': dict(usd=2.0, cost=2.0)}   # MES: 2 ticks + $0.50 a side (stage_ab's assumption); MNQ: house $2
jd = lambda o: json.dumps(o, indent=1, default=lambda v: v.item() if hasattr(v, 'item') else str(v))   # noqa: E731


def third_fridays(days):
    d = pd.DatetimeIndex(days); return (d.dayofweek == 4) & (d.day >= 15) & (d.day <= 21) & d.month.isin([3, 6, 9, 12])


def month_end(days):
    d = pd.DatetimeIndex(days); s = pd.Series(d, index=d); last = s.groupby(d.to_period('M')).transform('max'); return (s == last).to_numpy()


def counts():
    os.makedirs(OUT, exist_ok=True); d = CS.load('ES', WARM, CHECK[1]); A = CS.adr20(d); res = dict(cost_usd=COST['ES']['cost'])
    for nm, (lo, hi) in (('pick', PICK), ('check', CHECK)):
        T = CS.table(d, A, TZ, *CLOCK, lo, hi, OFFS); a5 = (T[0] - T[-5]) / T.adr; sd = float(a5.std())
        res[nm] = dict(days=int(len(T)), abs_step_median_adr=round(float(a5.abs().median()), 4), sd_adr=round(sd, 4), mde80_one_sided_05_adr=round(2.49 * sd / np.sqrt(len(T)), 5),
                       adr_median_pts=round(float(T.adr.median()), 2), cost_adr=round(COST['ES']['cost'] / COST['ES']['usd'] / float(T.adr.median()), 4),
                       index_review_fridays=int(third_fridays(T.index).sum()), month_ends=int(month_end(T.index).sum()))
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(jd(res))


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json')
    if os.path.exists(rp): sys.exit('refused: already run')
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, kind='EXPLORE', tests=1, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=FAMILY,
                            dataWindow=f'{PICK[0]}..{CHECK[1]} ES + NQ 1-min bars (pick {PICK[0]}..{PICK[1]} described; check {CHECK[0]}..{CHECK[1]} counted, ES)',
                            label="Row 538: the S&P in the 5 minutes before Europe's 17:30 Frankfurt closing auctions; side picked on 2016-20, 1 counted test on 2021-2025-05"))],
                           cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    res = dict(look=int(open(mk).read().strip())); side = None
    for root in ('ES', 'NQ'):
        d = CS.load(root, WARM, CHECK[1]); A = CS.adr20(d); sp = COST[root]
        Tp = CS.table(d, A, TZ, *CLOCK, *PICK, OFFS); sp_step = (Tp[0] - Tp[-5]) / Tp.adr
        if root == 'ES': side = 1.0 if sp_step.mean() > 0 else -1.0
        Tc = CS.table(d, A, TZ, *CLOCK, *CHECK, OFFS); x = side * (Tc[0] - Tc[-5]) / Tc.adr; pts = side * (Tc[0] - Tc[-5]); net = pts * sp['usd'] - sp['cost']
        r = dict(pick=dict(CS.stat(side * sp_step), raw_mean_step=float(sp_step.mean()), profile=CS.steps(Tp, OFFS)), check=CS.stat(x), check_profile=CS.steps(Tc, OFFS),
                 auction_call_17_30_to_17_36=CS.stat(side * (Tc[6] - Tc[0]) / Tc.adr),
                 usd_per_micro=dict(gross=float((pts * sp['usd']).mean()), net=float(net.mean()), cost=sp['cost']),
                 index_review_fridays=CS.stat(x[third_fridays(Tc.index)]), month_ends=CS.stat(x[month_end(Tc.index)]),
                 by_year={str(y): round(float(g.mean()), 5) for y, g in x.groupby(pd.DatetimeIndex(x.index).year)},
                 controls_same_side={nm: CS.stat(side * (Z[0] - Z[-5]) / Z.adr) for nm, Z in ((nm, CS.table(d, A, TZ, h, m, *CHECK, OFFS)) for nm, (h, m) in CONTROLS.items())},
                 context_described_no_verdict=CS.context(d, Tc, x, 'VIX' if root == 'ES' else 'VXN'))
        res[root] = r
        if root == 'ES': Tc.assign(x=x, net=net).drop(columns=['t_fire']).to_parquet(os.path.join(OUT, 'days_ES.parquet'))
    c = res['ES']['check']; res['side'] = 'LONG' if side > 0 else 'SHORT'; res['verdict'] = 'PASS' if c.get('p_one', 1) <= ALPHA and c.get('mean', 0) > 0 else 'NOT SHOWN'
    open(rp, 'w').write(jd(res)); print(jd({k: v for k, v in res.items() if k != 'NQ'})); print('NQ check', jd(res['NQ']['check']))


def synthetic(seed=0, plant=0.0):
    rng = np.random.default_rng(seed); rows = []; px = 2500.0
    for dy in pd.bdate_range('2016-09-12', '2017-12-29'):
        idx = pd.date_range(dy.tz_localize('America/New_York') - pd.Timedelta(hours=6), periods=1380, freq='min').tz_convert('UTC')
        step = rng.normal(0, 0.5, 1380); ev = (dy.tz_localize(TZ) + pd.Timedelta(hours=17, minutes=30)).tz_convert('UTC'); i = int((ev - idx[0]).total_seconds() // 60)
        step[i - 5:i] += plant / 5; c = px + np.cumsum(step); px = c[-1]
        rows.append(pd.DataFrame({'high': c + 0.25, 'low': c - 0.25, 'close': c, 'volume': 10.0, 'trade_date': dy}, index=idx))
    d = pd.concat(rows); d.index = d.index.as_unit('ns'); return d


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    d = synthetic(1); A = CS.adr20(d); T = CS.table(d, A, TZ, *CLOCK, '2016-11-01', '2017-12-29', OFFS); i = 50; dy = T.index[i]
    ev = (dy.tz_localize(TZ) + pd.Timedelta(hours=17, minutes=30)).tz_convert('UTC')
    chk('P[17:30] = close of the bar that started 17:29 Frankfurt', abs(T[0].iloc[i] - d.close[ev - pd.Timedelta(minutes=1)]) < 1e-12)
    chk('P[17:25] = close of the bar that started 17:24', abs(T[-5].iloc[i] - d.close[ev - pd.Timedelta(minutes=6)]) < 1e-12)
    ny = lambda s: (pd.Timestamp(s).tz_localize(TZ) + pd.Timedelta(hours=17, minutes=30)).tz_convert('America/New_York')   # noqa: E731
    chk('17:30 Frankfurt = 11:30 New York in January and July, 12:30 in the late-March gap week', ny('2017-01-10').hour == 11 and ny('2017-07-10').hour == 11 and ny('2017-03-20').hour == 12)
    chk('no plant: |t| < 3', abs(CS.stat((T[0] - T[-5]) / T.adr)['t']) < 3)
    d2 = synthetic(1, 2.0); T2 = CS.table(d2, CS.adr20(d2), TZ, *CLOCK, '2016-11-01', '2017-12-29', OFFS); s2 = CS.stat((T2[0] - T2[-5]) / T2.adr)
    chk('planted 2-point push found (t > 5)', s2['t'] > 5)
    Z = CS.table(d2, CS.adr20(d2), TZ, *CONTROLS['ctl_1630_berlin'], '2016-11-01', '2017-12-29', OFFS); chk('control clock shows no plant', abs(CS.stat((Z[0] - Z[-5]) / Z.adr)['t']) < 3)
    tf = third_fridays(pd.DatetimeIndex(['2017-03-17', '2017-03-10', '2017-04-21', '2017-06-16'])); chk('index-review Fridays = third Friday of Mar/Jun/Sep/Dec', list(tf) == [True, False, False, True])
    me = month_end(pd.DatetimeIndex(['2017-01-30', '2017-01-31', '2017-02-27', '2017-02-28'])); chk('month-end = last trading day in the sample month', list(me) == [False, True, False, True])
    chk('MES cost = 2 ticks + $1 fees = $3.50', abs(COST['ES']['cost'] - 3.5) < 1e-12)
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'counts': counts, 'run': run}[sys.argv[1]]()
