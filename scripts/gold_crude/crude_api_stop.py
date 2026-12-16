#!/usr/bin/env python3
"""Row 542 Sim1 seat: hard-stop calibration, DESCRIBED (no counted test) on the years already read (2019-01-01..2026-12-08: looks 1458 / 1460 / 1461).
For each event Tuesday WITH the 16:30-17:00 reaction, 1 MCL 18:05 -> Wed 10:25: the worst move against the trade from the 18:05 price through the bars starting
18:05..10:24 (highs / lows), in ADR20. For stop k x ADR20 from the 18:05 price: touch rate and mean x if stopped at the stop price (cv-030: a bar that OPENS beyond
the stop exits at its open). Prices / days / ADR20 by row 542's own functions (crude_api_overnight.table / outcome, gold_clock_times.adr20; hr-022).
Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/crude_api_stop.py"""
import json, os, subprocess, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'edge_plan')): sys.path.insert(0, p)
import crude_api_overnight as API  # noqa: E402
import gold_clock_times as G  # noqa: E402
import clock_step as CS  # noqa: E402
OUT = os.path.join(ROOT, 'scratch', 'gold_crude', 'crude_api_stop'); WIN = ('2019-01-01', '2026-12-08'); KS = (0.25, 0.35, 0.45, 0.5, 0.6, 0.75, 1.0)

def main():
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look.txt')
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family='crude_api_overnight_seat_stop_20261214', kind='EXPLORE', tests=0, script='scripts/gold_crude/crude_api_stop.py',
                            prereg='docs/CRUDE_API_SIM1_DESIGN_20261214.md', claimSlug='crude_api_overnight_seat_stop_20261214', ref='crude_api_overnight_seat_stop_20261214',
                            dataWindow=f'{WIN[0]}..{WIN[1]} CL 1-min bars (already read by looks 1458 / 1460 / 1461)', label='Row 542 Sim1 seat: hard-stop size, described (touch rate and cost by stop multiple)'))],
                           cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[-300:]; open(mk, 'w').write(json.loads(r.stdout.strip().splitlines()[-1])['id'].__str__())
    d = CS.load('CL', '2018-10-01', WIN[1]); A = G.adr20(d); T = API.table(d, A, 1, *WIN); x, k = API.outcome(T); T = T[k]
    side = np.sign(T[30] - T[0]); NY = 'America/New_York'; rows = []
    for day, t in T.iterrows():
        a = (day.tz_localize(NY) + pd.Timedelta(hours=18, minutes=5)).tz_convert('UTC'); b = ((day + pd.Timedelta(days=1)).tz_localize(NY) + pd.Timedelta(hours=10, minutes=24)).tz_convert('UTC')
        w = d.loc[a:b]; s = side[day]; e = t[95]
        adv = ((e - w.low) if s > 0 else (w.high - e)) / t.adr; opn = ((e - w.close.shift(1).fillna(e)) if s > 0 else (w.close.shift(1).fillna(e) - e)) / t.adr
        rows.append(dict(day=day, x=float(x[day]), adr=float(t.adr), adv=adv.to_numpy(), opn=opn.to_numpy()))
    res = dict(look=int(open(mk).read()), n=len(rows), window=WIN, worst_adverse_pct={q: float(np.percentile([r['adv'].max() for r in rows], q)) for q in (50, 90, 95, 99)}, by_k={})
    for kk in KS:
        xs, hit = [], 0
        for r in rows:
            i = np.argmax(r['adv'] >= kk) if (r['adv'] >= kk).any() else -1
            if i < 0: xs.append(r['x']); continue
            hit += 1; xs.append(-max(kk, r['opn'][i]))     # gapped through: out at the (approx.) open, never better than the stop
        xs = np.array(xs); res['by_k'][str(kk)] = dict(touch_rate=hit / len(rows), mean_x=float(xs.mean()), t=float(CS.stat(xs)['t']), mean_x_no_stop=float(np.mean([r['x'] for r in rows])))
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1); print(json.dumps(res, indent=1))

if __name__ == '__main__': main()
