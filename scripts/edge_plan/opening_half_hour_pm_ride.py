"""The afternoon after a one-sided opening half hour, with a stop and a target (register row 300; FROZEN prereg
docs/OPENING_HALF_HOUR_AFTERNOON_RIDE_PREREG_20261205.md; family opening_half_hour_20261204). Row 299 found the afternoon's AVERAGE move
not different from zero but its SIGN with the opening on 53.8% of event days (a reading made after the look). One test, same history:
the registered events, entered at the open of the 11:59 bar in the opening's direction, +-0.25 ADR20 (the family's barrier), out at the
close of the 15:59 bar; the family's own scoring (opening_half_hour_vault.rides -> drop_anticipation.first_passage; hr-022).
It can be a LEAD at most here (the idea came from this history). 2016-09-09..2025-05-16 only; the held-back year and 2011-2016 never load.
Stages: selftest | run (logs the look before anything is loaded).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/opening_half_hour_pm_ride.py <stage>"""
import argparse
import gc
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import opening_half_hour_after as A  # noqa: E402

V = A.V; Q, ROOT = V.Q, V.ROOT
FAMILY, CLAIM = V.FAMILY, 'opening_half_hour_afternoon_ride_20261205'
PREREG = 'docs/OPENING_HALF_HOUR_AFTERNOON_RIDE_PREREG_20261205.md'
SPEC, ADR_TODAY = V.RULES['IN_BEFORE'], V.ADR_TODAY
DELAY, HORIZON, K, FLOOR, ALPHA, HALF = 120, 241, SPEC['k'], V.FLOOR, 0.05, '2021-01-01'      # the 11:59 bar's open .. the 15:59 bar's close
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'opening_half_hour_pm_ride')
LEAD = 'LEAD (found after looking, same history)'


def pm_rides(B, E):
    """E: the frozen rule's sessions. Adds the afternoon trade (entry, ride, gross) for every session that has a 15:59 bar."""
    start = E.ns.to_numpy() + (1 + DELAY) * V.NS; full = np.isin(start + (HORIZON - 1) * V.NS, B.ns.to_numpy())
    return V.rides(B, E[full].reset_index(drop=True), DELAY, K, HORIZON)


def both(B, E):
    """The afternoon trade joined to the registered morning trade of the same session (am_ride, am_gross)."""
    M = V.rides(B, E, SPEC['delay'], SPEC['k'], SPEC['horizon'])[['trade_date', 'ride', 'gross']].rename(columns={'ride': 'am_ride', 'gross': 'am_gross'})
    return pm_rides(B, E).merge(M, on='trade_date', how='left', validate='one_to_one')


def usd(Z):
    return float(2.0 * ((Z.gross / Z.adr).mean() * ADR_TODAY - Q.COST)) if len(Z) else float('nan')


def verdict(p, eff, h1, h2, es, dollars):
    return LEAD if (p < ALPHA and eff >= FLOOR and h1 > 0 and h2 > 0 and es > 0 and dollars > 0) else 'NOT SHOWN'


def analyse(Z, Zes, half=HALF):
    """Z: NQ sessions with the afternoon trade; Zes: the same on ES. The one test = the events' mean ride."""
    ev = Z.fifth.to_numpy(); dist = (Z.p - 0.5).abs().to_numpy(); mid, out = dist < 0.3, dist >= 0.4; s = Z.s.to_numpy(); r = Z.ride.to_numpy(float); d = Z.trade_date
    se0 = float(np.std(r) / np.sqrt(max(int(ev.sum()), 1)))                                   # from every session's spread, before the split
    power = dict(n=int(ev.sum()), spread=float(np.std(r)), se=se0, found_80pct=float((1.6449 + 0.8416) * se0), chance_at_005=float(1 - A.ND.cdf(1.6449 - 0.05 / se0)), chance_at_009=float(1 - A.ND.cdf(1.6449 - 0.09 / se0)))
    T = Z[ev]; p, ci, _ = V.p_one(T.ride, T.trade_date); wide = A.mean_stat(T.ride.to_numpy(float), T.trade_date.to_numpy()); h = pd.Timestamp(half)
    h1, h2 = float(T[T.trade_date <= h].ride.mean()), float(T[T.trade_date > h].ride.mean()); es = float(Zes[Zes.fifth].ride.mean()); eff = float(T.ride.mean())
    rng = np.random.default_rng(V.SEED + 11); pl = np.array([(T.ride.to_numpy() * rng.choice([-1.0, 1.0], len(T))).mean() for _ in range(2000)])
    al = np.where(s == 1, r, -r)                                                               # always long in the same window, every session
    trio = lambda q: [int(len(q)), float(q.ride.mean()) if len(q) else float('nan'), usd(q)]   # noqa: E731
    res = dict(power=power, effect=eff, p=float(p), ci90_day=ci, ci90_wider=[wide['lo'], wide['hi']], n=int(len(T)), barriers=[int((T.ride > 0).sum()), int((T.ride < 0).sum()), int((T.ride == 0).sum())],
               usd_today=usd(T), halves=[h1, h2], es=[int(Zes.fifth.sum()), es], verdict=verdict(p, eff, h1, h2, es, usd(T)), placebo_share_at_or_above=float((pl >= eff).mean()),
               bands={'outer tenth': trio(Z[out]), 'next tenth': trio(Z[ev & ~out]), 'ordinary (middle three fifths)': trio(Z[mid])},
               by_side={'long': trio(T[T.s == 1]), 'short': trio(T[T.s == -1])}, always_long_every_session=float(al.mean()),
               by_year={str(y): [int(len(q)), float(q.ride.mean())] for y, q in T.groupby(T.trade_date.dt.year)},
               by_morning={k: trio(T[T.am_ride == v]) for k, v in (('morning hit its target', 1.0), ('morning hit its stop', -1.0), ('morning hit neither', 0.0))},
               morning_ride_same_days=float(T.am_ride.mean()), ride_correlation=float(np.corrcoef(T.am_ride.fillna(0), T.ride)[0, 1]),
               day_usd_both=float(2.0 * (((T.gross + T.am_gross.fillna(0)) / T.adr).mean() * ADR_TODAY - 2 * Q.COST)), day_usd_morning_only=float(2.0 * ((T.am_gross.fillna(0) / T.adr).mean() * ADR_TODAY - Q.COST)))
    return res


def show(res):
    pw = res['power']
    print(f"POWER (from every session's spread, before the split): events {pw['n']}, a ride's spread {pw['spread']:.3f}, standard error {pw['se']:.4f}; found 80% of the time: +{pw['found_80pct']:.3f}; "
          f"a true +0.05 is found {pw['chance_at_005']:.0%} of the time, a true +0.09 {pw['chance_at_009']:.0%}")
    print(f"THE TEST: targets minus stops {res['effect']:+.4f} [90% day-block {res['ci90_day'][0]:+.4f}, {res['ci90_day'][1]:+.4f}; wider of day / month {res['ci90_wider'][0]:+.4f}, {res['ci90_wider'][1]:+.4f}] one-sided p {res['p']:.4f} n {res['n']} | "
          f"target / stop / neither {res['barriers']} | $ a trade at today's size {res['usd_today']:+.2f} | halves {res['halves'][0]:+.4f} / {res['halves'][1]:+.4f} | ES [n, ride] {res['es']} | coin-flip direction at or above {res['placebo_share_at_or_above']:.4f} | {res['verdict']}")
    print('   bands [n, ride, $ today]: ' + json.dumps({k: [v[0], round(v[1], 4), round(v[2], 2)] for k, v in res['bands'].items()}))
    print(f"   sides [n, ride, $ today]: {json.dumps({k: [v[0], round(v[1], 4), round(v[2], 2)] for k, v in res['by_side'].items()})} | always long in the same window, every session: {res['always_long_every_session']:+.4f}")
    print('   by year [n, ride]: ' + json.dumps({y: [v[0], round(v[1], 3)] for y, v in res['by_year'].items()}))
    print('   by how the morning trade ended [n, afternoon ride, $ today]: ' + json.dumps({k: [v[0], round(v[1], 4), round(v[2], 2)] for k, v in res['by_morning'].items()}))
    print(f"   the morning trade on the same days: ride {res['morning_ride_same_days']:+.4f}; correlation of the two rides {res['ride_correlation']:+.3f}; $ a day at today's size, morning only {res['day_usd_morning_only']:+.2f}, morning + afternoon {res['day_usd_both']:+.2f}", flush=True)


def run():
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look_pm_ride.txt')
    if not os.path.exists(mk):
        lk = dict(family=FAMILY, dataWindow='2016-09-09..2025-05-16 NQ+ES 1-min bars (explore history rows 290-299 already read): the registered 09:59 opening events, afternoon trade 11:59-15:59', kind='EXPLORE', tests=1,
                  label='Row 300: the afternoon after a one-sided opening with a stop and target (enter 11:59 with the opening, +-0.25 ADR20, out 15:59); ONE one-sided test on the events; idea taken from look 869 cells (sign 53.8%), so a lead at most; bands / sides / years / morning outcome descriptive',
                  script='scripts/edge_plan/opening_half_hour_pm_ride.py', prereg=PREREG, claimSlug=CLAIM, ref='opening_half_hour_20261204_pmride1', notes={'post_hoc_idea': True, 'delay': DELAY, 'horizon': HORIZON, 'k': K})
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit('look not logged, nothing read: ' + r.stderr[-300:])
        open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']) + '\n')
    print('look', open(mk).read().strip(), flush=True); X = {}
    for root in ('NQ', 'ES'):
        B = V.frame(root, 'calib'); E = V.table(B, SPEC['clock'], SPEC['reading']); X[root] = both(B, E); print(f'{root}: sessions with a reading {len(E)}, with a full afternoon {len(X[root])}, events {int(X[root].fifth.sum())}', flush=True)
        del B; gc.collect(); X[root].to_parquet(os.path.join(OUT, f'pm_ride_{root}.parquet'))
    res = {'NQ': analyse(X['NQ'], X['ES']), 'ES': analyse(X['ES'], X['NQ'])}
    print('===== NQ (the test)'); show(res['NQ']); print('===== ES (reported; its verdict line is not a test)'); show(res['ES'])
    json.dump(res, open(os.path.join(OUT, 'pm_ride.json'), 'w'), indent=1, default=float)


def selftest():
    d = A.asynth(60, 1); B = V.frame_from(d); E = V.table(B, SPEC['clock'], SPEC['reading']); Z = pm_rides(B, E); z = Z.iloc[-1]; D = B[B.trade_date == z.trade_date]
    eb = D[D.clock == 720].iloc[0]; assert z.start_ns == int(eb.ns) and z.entry == float(eb.open)                    # the bar that starts 11:59
    W = D[(D.clock >= 720) & (D.clock <= 960)]; assert len(W) == HORIZON; up, dn = z.entry + K * z.adr, z.entry - K * z.adr; want = 0
    for hi, lo in zip(W.high.to_numpy(), W.low.to_numpy()):
        if hi >= up and lo <= dn:
            break
        if hi >= up or lo <= dn:
            want = int(z.s) if hi >= up else -int(z.s); break
    assert z.ride == want, (z.ride, want)
    day = E.trade_date.iloc[-3]; Bh = B[~((B.trade_date == day) & (B.clock > 781) & (B.clock <= 1020))]; Zh = pm_rides(Bh, V.table(Bh, SPEC['clock'], SPEC['reading']))
    assert day in set(Z.trade_date) and day not in set(Zh.trade_date) and len(Zh) == len(Z) - 1
    print('S1 the entry bar is the 11:59 bar, the walk ends at the 15:59 bar and matches a brute-force first passage; a half day (no bars after 13:00) is left out')
    pool = []
    for seed in range(11, 27):
        Bn = V.frame_from(A.asynth(160, seed)); Zn = pm_rides(Bn, V.table(Bn, SPEC['clock'], SPEC['reading'])); pool.append(Zn[Zn.fifth].ride.to_numpy(float))
    x = np.concatenate(pool); se = x.std() / np.sqrt(len(x)); print('S2 no signal, 16 seeds pooled: targets minus stops %+.4f (n %d, se %.4f)' % (x.mean(), len(x), se)); assert len(x) > 600 and abs(x.mean()) < 3 * se
    Bp, Bq = V.frame_from(A.asynth(400, 3, plant=True)), V.frame_from(A.asynth(400, 4, plant=True))
    res = analyse(both(Bp, V.table(Bp, SPEC['clock'], SPEC['reading'])), both(Bq, V.table(Bq, SPEC['clock'], SPEC['reading'])), half='2012-11-01')
    print('S3 planted afternoon carry: events %+.3f p %.4f %s | ordinary openings %+.3f' % (res['effect'], res['p'], res['verdict'], res['bands']['ordinary (middle three fifths)'][1]))
    assert res['verdict'] == LEAD and res['effect'] > 0.2 and res['bands']['ordinary (middle three fifths)'][1] < 0.5 * res['effect']
    assert verdict(0.01, 0.06, 0.02, 0.03, 0.01, 5.0) == LEAD and verdict(0.01, 0.04, 0.02, 0.03, 0.01, 5.0) == 'NOT SHOWN' and verdict(0.06, 0.08, 0.02, 0.03, 0.01, 5.0) == 'NOT SHOWN' and verdict(0.01, 0.08, -0.02, 0.2, 0.01, 5.0) == 'NOT SHOWN'
    T = pd.DataFrame({'gross': [10.0, -10.0], 'adr': [40.0, 40.0]}); assert abs(usd(T.iloc[:1]) - 2 * (10.0 / 40.0 * ADR_TODAY - Q.COST)) < 1e-9 and abs(usd(T) + 2 * Q.COST) < 1e-9
    print('S4 verdict rule and today\'s dollars ok (points / ADR20 x today\'s ADR20 x $2 less costs)')
    print('selftest: 4/4 pass')


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('stage', choices=['selftest', 'run']); a = ap.parse_args()
    {'selftest': selftest, 'run': run}[a.stage]()


if __name__ == '__main__':
    main()
