#!/usr/bin/env python3
"""Crude oil in the five minutes before the close of the Platts market-on-close window, 16:30 London (register row 540, prereg docs/CRUDE_PLATTS_LAST5_PREREG_20261214.md).
Physical crude benchmarks (Dated Brent and the grades priced off it) are assessed from bids, offers and trades in the Platts window that ends 16:30 London
(about 11:30 New York). Traders who need the assessment to print a level must act in the window; the question is whether crude futures carry a push into
its end (the shape gold showed before its London auction, rows 514 / 536). x = side * (P[16:30] - P[16:25]) / ADR20 on CL, London wall clock.
PICK (described): 2011-03-01..2018-12-31, side = sign of the mean step. CHECK (the 1 counted test): 2019-01-01..2025-05-16; mean x > 0, one-sided
stationary-bootstrap p <= 0.05. London holidays dropped (no window). Controls, the minutes after, contexts described beside.
Stages: selftest | counts | run.  Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/crude_platts_last5.py <stage>"""
import json, os, subprocess, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
import clock_step as CS  # noqa: E402

FAMILY = CLAIM = 'crude_platts_last5_20261214'; PREREG, SCRIPT = 'docs/CRUDE_PLATTS_LAST5_PREREG_20261214.md', 'scripts/edge_plan/crude_platts_last5.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'crude_platts_last5'); TZ = 'Europe/London'; ALPHA = 0.05
WARM, PICK, CHECK = '2010-12-01', ('2011-03-01', '2018-12-31'), ('2019-01-01', '2025-05-16')
CLOCK = (16, 30); CONTROLS = {'ctl_1530_london': (15, 30), 'ctl_1730_london': (17, 30)}
OFFS = (-15, -10, -5, 0, 5, 10, 15)
COST = dict(usd=100.0, cost=2 * 1.0 + 2 * 0.50)      # MCL: 2 ticks + $0.50 a side (stage_ab.spec('CL'))
jd = lambda o: json.dumps(o, indent=1, default=lambda v: v.item() if hasattr(v, 'item') else str(v))   # noqa: E731


def london_open(days):
    import exchange_calendars as xc
    cal = xc.get_calendar('XLON'); d = pd.DatetimeIndex(days); s = cal.sessions_in_range(d.min(), d.max())
    s = pd.DatetimeIndex(s); s = s.tz_localize(None) if s.tz is not None else s
    return d.isin(s)


def frame(d, A, hh, mm, lo, hi):
    T = CS.table(d, A, TZ, hh, mm, lo, hi, OFFS); return T[london_open(T.index)]


def counts():
    os.makedirs(OUT, exist_ok=True); d = CS.load('CL', WARM, CHECK[1]); A = CS.adr20(d); res = dict(cost_usd=COST['cost'])
    for nm, (lo, hi) in (('pick', PICK), ('check', CHECK)):
        T = frame(d, A, *CLOCK, lo, hi); a5 = (T[0] - T[-5]) / T.adr; sd = float(a5.std())
        res[nm] = dict(days=int(len(T)), abs_step_median_adr=round(float(a5.abs().median()), 4), sd_adr=round(sd, 4), mde80_one_sided_05_adr=round(2.49 * sd / np.sqrt(len(T)), 5),
                       adr_median_pts=round(float(T.adr.median()), 3), cost_adr=round(COST['cost'] / COST['usd'] / float(T.adr.median()), 4))
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(jd(res))


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json')
    if os.path.exists(rp): sys.exit('refused: already run')
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, kind='EXPLORE', tests=1, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=FAMILY,
                            dataWindow=f'{PICK[0]}..{CHECK[1]} CL 1-min bars (pick {PICK[0]}..{PICK[1]} described; check {CHECK[0]}..{CHECK[1]} counted)',
                            label="Row 540: crude in the 5 minutes before the 16:30 London Platts market-on-close window ends; side picked on 2011-18, 1 counted test on 2019-2025-05"))],
                           cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    d = CS.load('CL', WARM, CHECK[1]); A = CS.adr20(d)
    Tp = frame(d, A, *CLOCK, *PICK); sp_step = (Tp[0] - Tp[-5]) / Tp.adr; side = 1.0 if sp_step.mean() > 0 else -1.0
    Tc = frame(d, A, *CLOCK, *CHECK); x = side * (Tc[0] - Tc[-5]) / Tc.adr; pts = side * (Tc[0] - Tc[-5]); net = pts * COST['usd'] - COST['cost']
    c = CS.stat(x)
    res = dict(look=int(open(mk).read().strip()), side='LONG' if side > 0 else 'SHORT', verdict='PASS' if c.get('p_one', 1) <= ALPHA and c.get('mean', 0) > 0 else 'NOT SHOWN',
               pick=dict(CS.stat(side * sp_step), raw_mean_step=float(sp_step.mean()), profile=CS.steps(Tp, OFFS)), counted=c,
               beside=dict(check_profile=CS.steps(Tc, OFFS), after_16_30_to_16_35=CS.stat(side * (Tc[5] - Tc[0]) / Tc.adr),
                           usd_per_mcl=dict(gross=float((pts * COST['usd']).mean()), net=float(net.mean()), cost=COST['cost']),
                           by_year={str(y): round(float(g.mean()), 5) for y, g in x.groupby(pd.DatetimeIndex(x.index).year)},
                           controls_same_side={nm: CS.stat(side * (Z[0] - Z[-5]) / Z.adr) for nm, Z in ((nm, frame(d, A, h, m, *CHECK)) for nm, (h, m) in CONTROLS.items())},
                           context_described_no_verdict=CS.context(d, Tc, x, 'VIX')))
    Tc.assign(x=x, net=net).drop(columns=['t_fire']).to_parquet(os.path.join(OUT, 'days.parquet')); open(rp, 'w').write(jd(res)); print(jd(res))


def synthetic(seed=0, plant=0.0):
    rng = np.random.default_rng(seed); rows = []; px = 60.0
    for dy in pd.bdate_range('2011-01-03', '2012-12-31'):
        idx = pd.date_range(dy.tz_localize('America/New_York') - pd.Timedelta(hours=6), periods=1380, freq='min').tz_convert('UTC')
        step = rng.normal(0, 0.02, 1380); ev = (dy.tz_localize(TZ) + pd.Timedelta(hours=16, minutes=30)).tz_convert('UTC'); i = int((ev - idx[0]).total_seconds() // 60)
        step[i - 5:i] += plant / 5; c = px + np.cumsum(step); px = c[-1]
        rows.append(pd.DataFrame({'high': c + 0.01, 'low': c - 0.01, 'close': c, 'volume': 10.0, 'trade_date': dy}, index=idx))
    d = pd.concat(rows); d.index = d.index.as_unit('ns'); return d


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    d = synthetic(1); A = CS.adr20(d); T = frame(d, A, *CLOCK, '2011-03-01', '2012-12-31'); i = 60; dy = T.index[i]
    ev = (dy.tz_localize(TZ) + pd.Timedelta(hours=16, minutes=30)).tz_convert('UTC')
    chk('P[16:30] = close of the bar that started 16:29 London', abs(T[0].iloc[i] - d.close[ev - pd.Timedelta(minutes=1)]) < 1e-12)
    chk('P[16:25] = close of the bar that started 16:24', abs(T[-5].iloc[i] - d.close[ev - pd.Timedelta(minutes=6)]) < 1e-12)
    chk('London holidays dropped (2011-08-29, 2012-12-26)', pd.Timestamp('2011-08-29') not in T.index and pd.Timestamp('2012-12-26') not in T.index and pd.Timestamp('2011-08-30') in T.index)
    chk('no plant: |t| < 3', abs(CS.stat((T[0] - T[-5]) / T.adr)['t']) < 3)
    d2 = synthetic(1, 0.03); T2 = frame(d2, CS.adr20(d2), *CLOCK, '2011-03-01', '2012-12-31'); chk('planted 3-tick push found (t > 5)', CS.stat((T2[0] - T2[-5]) / T2.adr)['t'] > 5)
    Z = frame(d2, CS.adr20(d2), *CONTROLS['ctl_1530_london'], '2011-03-01', '2012-12-31'); chk('control clock shows no plant', abs(CS.stat((Z[0] - Z[-5]) / Z.adr)['t']) < 3)
    chk('MCL cost $3', COST['cost'] == 3.0)
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'counts': counts, 'run': run}[sys.argv[1]]()
