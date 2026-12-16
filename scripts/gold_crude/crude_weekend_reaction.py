#!/usr/bin/env python3
"""Crude after the weekend (register row 543, prereg docs/CRUDE_WEEKEND_REACTION_PREREG_20261214.md): r = P[Sun 18:30] - P[Fri 17:00]; y = sign(r) x (P[Mon 09:30] - P[Sun 18:35]) / ADR20.
Clock base = Monday 09:30 New York; offsets in minutes (same UTC offset Friday..Monday, so wall-clock exact). PICK 2011-18 sets D (with / against); CHECK 2019-01..2025-05-16 counted.
Stages: selftest | counts | run.  Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/crude_weekend_reaction.py <stage>"""
import json, os, subprocess, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'quant'), os.path.join(ROOT, 'scripts', 'edge_plan')): sys.path.insert(0, p)
import gold_clock_times as G  # noqa: E402
import stage_ab  # noqa: E402
import validate as QV  # noqa: E402
import clock_step as CS  # noqa: E402

FAMILY = CLAIM = 'crude_weekend_reaction_20261214'; PREREG, SCRIPT = 'docs/CRUDE_WEEKEND_REACTION_PREREG_20261214.md', 'scripts/gold_crude/crude_weekend_reaction.py'
OUT = os.path.join(ROOT, 'scratch', 'gold_crude', 'crude_weekend_reaction'); NY = 'America/New_York'; ALPHA = 0.05
WARM, PICK, CHECK = '2010-12-01', ('2011-03-01', '2018-12-31'), ('2019-01-01', '2025-05-16')
# minutes from Monday 09:30: Fri 17:00 = -(2 d + 16 h 30 m) = -3870; Sun 18:30 = -900; Sun 18:35 = -895; Mon 03:00 = -390; Mon 08:00 = -90; Mon 09:30 = 0; Mon 10:25 = 55
WK = dict(r0=-3870, r1=-900, e=-895, x=0, alt=(-390, -90, 55))
# placebo (weekday d, base d 09:30): day-before 17:00 = -990; 18:30 = -900; 18:35 = -895; same exits
PL = dict(r0=-990, r1=-900, e=-895, x=0, alt=(-390, -90, 55))
jd = lambda o: json.dumps(o, indent=1, default=lambda v: v.item() if hasattr(v, 'item') else str(v))   # noqa: E731


def sessions():
    import exchange_calendars as xc
    c = xc.get_calendar('XNYS', start='2010-01-01', end='2026-12-31'); return set(pd.DatetimeIndex(c.sessions).tz_localize(None).normalize())


def utcoff(day): return pd.Timestamp(day).tz_localize(NY).utcoffset()


def event_days(A, weekend=True, S=None):
    S = S or sessions(); days = pd.DatetimeIndex(A.index[A.notna()]); keep = []
    for dd in days:
        if weekend:
            fri = dd - pd.Timedelta(days=3)
            keep.append(dd.weekday() == 0 and dd in S and fri in S and utcoff(fri) == utcoff(dd))
        else:
            prev = dd - pd.Timedelta(days=1)
            keep.append(dd.weekday() in (1, 2, 3, 4) and dd in S and prev in S and utcoff(prev) == utcoff(dd))
    return days[np.array(keep, bool)]


def table(d, A, lo, hi, weekend=True, S=None):
    k = WK if weekend else PL; offs = (k['r0'], k['r1'], k['e'], k['x']) + k['alt']
    days = event_days(A, weekend, S)
    return CS.table(d, A.reindex(days), NY, 9, 30, lo, hi, offs, fire_off=k['r1']), k


def outcome(T, k, D=1.0, exit_k=None):
    r = T[k['r1']] - T[k['r0']]; s = np.sign(r); keep = s != 0; ex = k['x'] if exit_k is None else exit_k
    return (D * s * (T[ex] - T[k['e']]) / T.adr)[keep], keep


def load(root, a, b): return CS.load(root, a, b)


def counts():
    os.makedirs(OUT, exist_ok=True); d = load('CL', WARM, CHECK[1]); A = G.adr20(d); sp = stage_ab.spec('CL'); S = sessions(); res = dict(cost_usd=sp['cost'])
    for nm, (lo, hi) in (('pick', PICK), ('check', CHECK)):
        T, k = table(d, A, lo, hi, True, S); hold = (T[k['x']] - T[k['e']]) / T.adr; sd = float(hold.std())
        res[nm] = dict(weekends=int(len(T)), zero_reaction=int(((T[k['r1']] - T[k['r0']]) == 0).sum()), abs_reaction_median_adr=round(float(((T[k['r1']] - T[k['r0']]) / T.adr).abs().median()), 4),
                       hold_sd_adr=round(sd, 4), mde80_one_sided_05_adr=round(2.49 * sd / np.sqrt(len(T)), 4), adr_median_pts=round(float(T.adr.median()), 3), cost_adr=round(float(sp['cost'] / sp['usd'] / T.adr.median()), 4))
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(jd(res))


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json')
    if os.path.exists(rp): sys.exit('refused: already run')
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, kind='EXPLORE', tests=1, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=FAMILY,
                            dataWindow=f'{PICK[0]}..{CHECK[1]} CL (+ GC, NQ described) 1-min bars (pick {PICK[0]}..{PICK[1]} described; check {CHECK[0]}..{CHECK[1]} counted)',
                            label="Row 543: crude's Sunday-evening reaction (Fri 17:00 -> Sun 18:30) held 18:35 -> Mon 09:30; side picked on 2011-18, 1 counted test on 2019-2025-05"))], cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    S = sessions(); d = load('CL', WARM, CHECK[1]); A = G.adr20(d); sp = stage_ab.spec('CL')
    Tp, k = table(d, A, *PICK, True, S); yp, kp = outcome(Tp, k); D = 1.0 if yp.mean() > 0 else -1.0
    Tc, _ = table(d, A, *CHECK, True, S); x, kc = outcome(Tc, k, D); c = CS.stat(x); Tk = Tc[kc]
    net = x * Tk.adr * sp['usd'] - sp['cost']; ok = c.get('p_one', 1) <= ALPHA and c.get('mean', 0) > 0
    Tq, kq = table(d, A, *CHECK, False, S); xq, _ = outcome(Tq, kq, D); pq = CS.stat(xq)
    diff = float(x.mean() - xq.mean()); se = float(np.sqrt(x.var() / len(x) + xq.var() / len(xq)))
    ra_p = ((Tp[k['r1']] - Tp[k['r0']]) / Tp.adr).abs()[kp]; q1, q2 = float(ra_p.quantile(1 / 3)), float(ra_p.quantile(2 / 3)); ra = ((Tk[k['r1']] - Tk[k['r0']]) / Tk.adr).abs()
    thirds = {nm: CS.stat(x[m]) for nm, m in (('small', ra <= q1), ('mid', (ra > q1) & (ra <= q2)), ('big', ra > q2))}
    exits = {f'exit_{e}': CS.stat(outcome(Tc, k, D, e)[0]) for e in k['alt']}
    yr = {str(y): dict(n=int(len(g)), mean=round(float(g.mean()), 4)) for y, g in x.groupby(pd.DatetimeIndex(x.index).year)}
    other = {}
    for root in ('GC', 'NQ'):
        try:
            d2 = load(root, WARM, CHECK[1]); A2 = G.adr20(d2); P2, _ = table(d2, A2, *PICK, True, S); C2, _ = table(d2, A2, *CHECK, True, S)
            other[root] = dict(pick_with=CS.stat(outcome(P2, k)[0]), check_with=CS.stat(outcome(C2, k)[0]))
        except Exception as e: other[root] = dict(error=str(e)[:200])
    res = dict(look=int(open(mk).read().strip()), direction='WITH the weekend reaction' if D > 0 else 'AGAINST the weekend reaction', pick=dict(CS.stat(D * yp), raw_mean_with=float(yp.mean())),
               counted=c, verdict='PASS' if ok else 'NOT SHOWN',
               beside=dict(placebo_weekday_same_clocks=pq, weekend_minus_placebo=dict(diff=diff, welch_t=diff / se if se > 0 else None), reaction_thirds=dict(cut_adr=[round(q1, 4), round(q2, 4)], **thirds),
                           other_exits=exits, usd_per_mcl=dict(gross=float((x * Tk.adr * sp['usd']).mean()), net=float(net.mean()), t_net=float(QV.hac_mean_test(net.to_numpy(float))['t'])),
                           by_year=yr, other_markets_with_described=other, context_described_no_verdict=CS.context(d, Tk, x, 'VIX')))
    open(rp, 'w').write(jd(res)); print(jd(res))


def synthetic(seed=0, plant_r=0.0, plant_c=0.0):
    """Random-walk crude, bars Sun/weekday 18:00 -> 17:00 per trade date. Mondays: a reaction of plant_r (random side) over the bars starting Sun 18:00-18:29 and plant_c on that side
    over the bars starting Sun 18:35 .. Mon 09:29."""
    rng = np.random.default_rng(seed); rows = []; px = 60.0
    for dy in pd.bdate_range('2011-01-03', '2012-12-31'):
        idx = pd.date_range(dy.tz_localize(NY) - pd.Timedelta(hours=6), periods=1380, freq='min').tz_convert('UTC'); step = rng.normal(0, 0.02, 1380)
        if dy.weekday() == 0:
            sg = float(rng.choice([-1.0, 1.0])); step[0:30] += plant_r * sg / 30; step[35:930] += plant_c * sg / 895
        c = px + np.cumsum(step); px = c[-1]
        rows.append(pd.DataFrame({'high': c + 0.01, 'low': c - 0.01, 'close': c, 'volume': 10.0, 'trade_date': dy}, index=idx))
    d = pd.concat(rows); d.index = d.index.as_unit('ns'); return d


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    lo, hi = '2011-03-01', '2012-12-31'; S = sessions(); m1 = pd.Timedelta(minutes=1)
    d = synthetic(1); A = G.adr20(d); T, k = table(d, A, lo, hi, True, S); i = 20; mon = T.index[i]
    u = lambda day, h, mi: (pd.Timestamp(day).tz_localize(NY) + pd.Timedelta(hours=h, minutes=mi)).tz_convert('UTC')   # noqa: E731
    chk('every event is a Monday', (pd.DatetimeIndex(T.index).weekday == 0).all())
    chk('P[Fri 17:00] = close of the Friday bar that started 16:59', abs(T[k['r0']].iloc[i] - d.close[u(mon - pd.Timedelta(days=3), 17, 0) - m1]) < 1e-12)
    chk('P[Sun 18:30] = close of the bar that started Sun 18:29', abs(T[k['r1']].iloc[i] - d.close[u(mon - pd.Timedelta(days=1), 18, 30) - m1]) < 1e-12)
    chk('P[Sun 18:35] and P[Mon 09:30] are the right bars', abs(T[k['e']].iloc[i] - d.close[u(mon - pd.Timedelta(days=1), 18, 35) - m1]) < 1e-12 and abs(T[k['x']].iloc[i] - d.close[u(mon, 9, 30) - m1]) < 1e-12)
    chk('Labor Day 2011-09-05 dropped; the clock-change Monday 2011-03-14 and 2011-11-07 dropped', all(pd.Timestamp(x) not in T.index for x in ('2011-09-05', '2011-03-14', '2011-11-07')) and pd.Timestamp('2011-09-12') in T.index)
    chk('no plant: |t| < 3', abs(CS.stat(outcome(T, k)[0])['t']) < 3)
    d2 = synthetic(1, 0.3, 0.5); A2 = G.adr20(d2); T2, _ = table(d2, A2, lo, hi, True, S); chk('planted continuation found WITH (t > 3)', CS.stat(outcome(T2, k)[0])['t'] > 3)
    d3 = synthetic(1, 0.3, -0.5); T3, _ = table(d3, G.adr20(d3), lo, hi, True, S); y3 = outcome(T3, k)[0]; D3 = 1.0 if y3.mean() > 0 else -1.0
    chk('planted give-back picks AGAINST and is found (t > 3)', D3 < 0 and CS.stat(outcome(T3, k, D3)[0])['t'] > 3)
    Tq, kq = table(d2, A2, lo, hi, False, S); chk('weekday placebo: Tue-Fri only and shows no plant', set(pd.DatetimeIndex(Tq.index).weekday) <= {1, 2, 3, 4} and abs(CS.stat(outcome(Tq, kq)[0])['t']) < 3)
    chk('placebo P[prev 17:00] = close of the previous day bar that started 16:59', abs(Tq[kq['r0']].iloc[5] - d2.close[u(Tq.index[5] - pd.Timedelta(days=1), 17, 0) - m1]) < 1e-12)
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'counts': counts, 'run': run}[sys.argv[1]]()
