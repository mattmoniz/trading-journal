#!/usr/bin/env python3
"""Crude oil's last five minutes before the NYMEX settlement window (register row 537, prereg docs/CRUDE_SETTLE_LAST5_PREREG_20261214.md).
The sibling of gold's confirmed lead (rows 514 / 536: gold slips in the 5 minutes before the 10:30 London auction). Crude's front month settles to the
volume-weighted price of trades 14:28:00-14:30:00 New York. x = side * (P[14:28] - P[14:23]) / ADR20, P[T] = close of the bar that STARTED at T-1 minute
(gold_clock_times.price_at, at most 5 minutes old), ADR20 = gold_clock_times.adr20 on CL (earlier days only).
PICK (described, 2011-03-01..2018-12-31, the years stage C already described for this clock): side = sign of the mean step. CHECK (the 1 counted test,
2019-01-01..2025-05-16, never read for this clock): mean x > 0, one-sided stationary-bootstrap p <= 0.05 (validate.stationary_boot_p).
Stages: selftest (made-up bars) | counts (unsigned only) | run (the one look; refuses a second run).
Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/crude_settle_last5.py <stage>"""
import json, os, subprocess, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'quant'), os.path.join(ROOT, 'scripts', 'edge_plan')): sys.path.insert(0, p)
import gold_clock_times as G  # noqa: E402
import stage_ab  # noqa: E402
import validate as QV  # noqa: E402
import clock_step as CS  # noqa: E402  (shared with row 538; refactored after look 1452, no logic change)

FAMILY = CLAIM = 'crude_settle_last5_20261214'; PREREG, SCRIPT = 'docs/CRUDE_SETTLE_LAST5_PREREG_20261214.md', 'scripts/gold_crude/crude_settle_last5.py'
OUT = os.path.join(ROOT, 'scratch', 'gold_crude', 'crude_settle_last5'); NY = 'America/New_York'; ALPHA = 0.05
WARM, PICK, CHECK = '2010-12-01', ('2011-03-01', '2018-12-31'), ('2019-01-01', '2025-05-16')
CLOCK = (14, 28)                                   # settlement window opens 14:28 New York
CONTROLS = {'ctl_1328': (13, 28), 'ctl_1128': (11, 28)}
OFFS = (-15, -10, -5, 0, 2, 5, 10, 15, 30)          # minutes from the clock; 0 = 14:28, 2 = 14:30 (window end)
jd = lambda o: json.dumps(o, indent=1, default=lambda v: v.item() if hasattr(v, 'item') else str(v))   # noqa: E731


def load(a, b): return CS.load('CL', a, b)
def table(d, A, hh, mm, lo, hi): return CS.table(d, A, NY, hh, mm, lo, hi, OFFS)
def steps(T): return CS.steps(T, OFFS)
def context(d, T, x): return CS.context(d, T, x, 'VIX')
stat = CS.stat


def counts():
    os.makedirs(OUT, exist_ok=True); d = load(WARM, CHECK[1]); A = G.adr20(d); sp = stage_ab.spec('CL'); res = dict(cost_usd=sp['cost'], usd_per_pt=sp['usd'])
    for nm, (lo, hi) in (('pick', PICK), ('check', CHECK)):
        T = table(d, A, *CLOCK, lo, hi); a5 = ((T[0] - T[-5]) / T.adr); sd = float(a5.std())
        res[nm] = dict(days=int(len(T)), abs_step_median_adr=round(float(a5.abs().median()), 4), sd_adr=round(sd, 4), mde80_one_sided_05_adr=round(2.49 * sd / np.sqrt(len(T)), 5),
                       adr_median_pts=round(float(T.adr.median()), 3), cost_adr=round(float(sp['cost'] / sp['usd'] / T.adr.median()), 4))
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(jd(res))


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json')
    if os.path.exists(rp): sys.exit('refused: already run')
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, kind='EXPLORE', tests=1, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=FAMILY,
                            dataWindow=f'{PICK[0]}..{CHECK[1]} CL 1-min bars (pick {PICK[0]}..{PICK[1]} described; check {CHECK[0]}..{CHECK[1]} counted)',
                            label="Row 537: crude's last 5 minutes before the 14:28 NYMEX settlement window (gold row 536's sibling); side picked on 2011-18, 1 counted test on 2019-2025-05"))],
                           cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    d = load(WARM, CHECK[1]); A = G.adr20(d); sp = stage_ab.spec('CL')
    Tp = table(d, A, *CLOCK, *PICK); step_p = (Tp[0] - Tp[-5]) / Tp.adr; side = 1.0 if step_p.mean() > 0 else -1.0
    Tc = table(d, A, *CLOCK, *CHECK); x = side * (Tc[0] - Tc[-5]) / Tc.adr; c = stat(x)
    pts = side * (Tc[0] - Tc[-5]); usd = pts * sp['usd']; net = usd - sp['cost']
    ok = c.get('p_one', 1) <= ALPHA and c.get('mean', 0) > 0
    ctl = {}
    for nm, (h, m) in CONTROLS.items():
        Z = table(d, A, h, m, *CHECK); ctl[nm] = stat(side * (Z[0] - Z[-5]) / Z.adr)
    yr = {str(y): round(float(g.mean()), 5) for y, g in x.groupby(pd.DatetimeIndex(x.index).year)}
    res = dict(look=int(open(mk).read().strip()), side='LONG' if side > 0 else 'SHORT',
               pick=dict(stat(side * step_p), raw_mean_step=float(step_p.mean()), profile=steps(Tp)),
               counted=c, verdict='PASS' if ok else 'NOT SHOWN',
               beside=dict(check_profile=steps(Tc), into_window_end_14_30=stat(side * (Tc[2] - Tc[-5]) / Tc.adr), after_window_14_30_to_14_45=stat(side * (Tc[15] - Tc[2]) / Tc.adr),
                           usd_per_mcl=dict(gross=float(usd.mean()), net=float(net.mean()), cost=sp['cost'], t_net=float(QV.hac_mean_test(net.to_numpy(float))['t'])),
                           controls_same_side=ctl, by_year=yr, context_described_no_verdict=context(d, Tc, x)))
    Tc.assign(x=x, net=net).drop(columns=['t_fire']).to_parquet(os.path.join(OUT, 'days.parquet')); open(rp, 'w').write(jd(res)); print(jd(res))


def synthetic(seed=0, plant=0.0):
    """Random-walk crude with a planted drift of `plant` points in the 5 minutes before 14:28 New York."""
    rng = np.random.default_rng(seed); rows = []; px = 60.0
    for dy in pd.bdate_range('2011-01-03', '2012-12-31'):
        idx = pd.date_range(dy.tz_localize(NY) - pd.Timedelta(hours=6), periods=1380, freq='min').tz_convert('UTC')
        step = rng.normal(0, 0.02, 1380); ev = (dy.tz_localize(NY) + pd.Timedelta(hours=14, minutes=28)).tz_convert('UTC'); i = int((ev - idx[0]).total_seconds() // 60)
        step[i - 5:i] += plant / 5; c = px + np.cumsum(step); px = c[-1]
        rows.append(pd.DataFrame({'high': c + 0.01, 'low': c - 0.01, 'close': c, 'volume': 10.0, 'trade_date': dy}, index=idx))
    d = pd.concat(rows); d.index = d.index.as_unit('ns'); return d


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    d = synthetic(1); A = G.adr20(d); T = table(d, A, *CLOCK, '2011-03-01', '2012-12-31'); i = 100; dy = T.index[i]
    ev = (dy.tz_localize(NY) + pd.Timedelta(hours=14, minutes=28)).tz_convert('UTC')
    chk('P[14:28] = close of the bar that started 14:27', abs(T[0].iloc[i] - d.close[ev - pd.Timedelta(minutes=1)]) < 1e-12)
    chk('P[14:23] = close of the bar that started 14:22', abs(T[-5].iloc[i] - d.close[ev - pd.Timedelta(minutes=6)]) < 1e-12)
    chk('P[14:30] = close of the bar that started 14:29', abs(T[2].iloc[i] - d.close[ev + pd.Timedelta(minutes=1)]) < 1e-12)
    chk('14:28 New York in summer is 18:28 UTC, winter 19:28 UTC', (pd.Timestamp('2011-07-05').tz_localize(NY) + pd.Timedelta(hours=14, minutes=28)).tz_convert('UTC').hour == 18
        and (pd.Timestamp('2011-12-05').tz_localize(NY) + pd.Timedelta(hours=14, minutes=28)).tz_convert('UTC').hour == 19)
    x0 = (T[0] - T[-5]) / T.adr; chk('no plant: |t| < 3', abs(stat(x0)['t']) < 3)
    d2 = synthetic(1, -0.03); T2 = table(d2, G.adr20(d2), *CLOCK, '2011-03-01', '2012-12-31'); s2 = stat(-(T2[0] - T2[-5]) / T2.adr)
    chk('planted 3-tick slip found with the short side (t > 5, p < 0.01)', s2['t'] > 5 and s2['p_one'] < 0.01)
    Z = table(d2, G.adr20(d2), *CONTROLS['ctl_1328'], '2011-03-01', '2012-12-31'); chk('control clock shows no plant', abs(stat((Z[0] - Z[-5]) / Z.adr)['t']) < 3)
    gap = d.drop(d.index[(d.index >= ev - pd.Timedelta(minutes=12)) & (d.index < ev - pd.Timedelta(minutes=1))]); Tg = table(gap, G.adr20(gap), *CLOCK, '2011-03-01', '2012-12-31')
    chk('a day with no bar in the 5 minutes before 14:23 is dropped', dy not in Tg.index and len(Tg) == len(T) - 1)
    chk('ADR20 uses only earlier days', abs(A.loc[dy] - (d.groupby('trade_date').high.max() - d.groupby('trade_date').low.min()).loc[:dy].iloc[-21:-1].mean()) < 1e-12)
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'counts': counts, 'run': run}[sys.argv[1]]()
