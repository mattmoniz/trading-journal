#!/usr/bin/env python3
"""Crude after the Wednesday 10:30 government inventory report (EIA), held 11:01 -> 14:25 (register row 545, prereg docs/CRUDE_EIA_REACTION_PREREG_20261214.md).
r = P[11:00] - P[10:30] on an event Wednesday; y = sign(r) x (P[14:25] - P[11:01]) / ADR20. PICK 2011-03..2018 (described) sets D; CHECK 2019..2025-05-16 counted.
Reuses row 542's calendar filter (crude_api_overnight.week_ok) and the clock_step table / stat.
Stages: selftest | counts | run.  Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/crude_eia_reaction.py <stage>"""
import json, os, subprocess, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'quant'), os.path.join(ROOT, 'scripts', 'edge_plan')): sys.path.insert(0, p)
import gold_clock_times as G  # noqa: E402
import stage_ab  # noqa: E402
import validate as QV  # noqa: E402
import clock_step as CS  # noqa: E402
import crude_api_overnight as API  # noqa: E402

FAMILY = CLAIM = 'crude_eia_reaction_20261214'; PREREG, SCRIPT = 'docs/CRUDE_EIA_REACTION_PREREG_20261214.md', 'scripts/gold_crude/crude_eia_reaction.py'
OUT = os.path.join(ROOT, 'scratch', 'gold_crude', 'crude_eia_reaction'); NY = 'America/New_York'; ALPHA = 0.05; VOL_RATIO_MIN = 1.5
WARM, PICK, CHECK = '2010-12-01', ('2011-03-01', '2018-12-31'), ('2019-01-01', '2025-05-16')
CLOCK = (10, 30)
# minutes after 10:30: 0 = 10:30 (before), 30 = 11:00, 31 = entry 11:01, 41 = 11:11 (delayed-feed entry, beside), 90 = 12:00, 150 = 13:00, 235 = exit 14:25, 241 = 14:31
OFFS = (0, 30, 31, 41, 90, 150, 235, 241)
ENTRY, EXIT = 31, 235
jd = lambda o: json.dumps(o, indent=1, default=lambda v: v.item() if hasattr(v, 'item') else str(v))   # noqa: E731


def table(d, A, weekday, lo, hi, drop_years=()):
    days = API.event_days(A, weekday); days = days[~days.year.isin(list(drop_years))]
    return CS.table(d, A.reindex(days), NY, *CLOCK, lo, hi, OFFS, fire_off=ENTRY - 1)


def outcome(T, d_sign=1.0, entry_k=ENTRY, exit_k=EXIT):
    r = T[30] - T[0]; s = np.sign(r); keep = s != 0
    return (d_sign * s * (T[exit_k] - T[entry_k]) / T.adr)[keep], keep


def vol_clock(d):
    import context_pass as CP
    v = CP.et_window_sum(d.volume.astype(float), CLOCK, 5); v = v[v.index.isin(pd.DatetimeIndex(v.index)[API.week_ok(v.index)])]
    out = {}
    for y, g in v.groupby(pd.DatetimeIndex(v.index).year):
        we, tu = g[g.index.weekday == 2].median(), g[g.index.weekday == 1].median()
        out[str(y)] = round(float(we / tu), 2) if tu > 0 else None
    return out


def counts():
    os.makedirs(OUT, exist_ok=True); d = API.load(WARM, CHECK[1]); A = G.adr20(d); sp = stage_ab.spec('CL')
    vc = vol_clock(d); drop = sorted(int(y) for y, r in vc.items() if r is None or r < VOL_RATIO_MIN)
    res = dict(cost_usd=sp['cost'], usd_per_pt=sp['usd'], vol_ratio_wed_over_tue_1030_1034=vc, years_dropped=drop)
    for nm, (lo, hi) in (('pick', PICK), ('check', CHECK)):
        T = table(d, A, 2, lo, hi, drop); hold = (T[EXIT] - T[ENTRY]) / T.adr; sd = float(hold.std())
        res[nm] = dict(days=int(len(T)), zero_reaction_days=int(((T[30] - T[0]) == 0).sum()), abs_reaction_median_adr=round(float(((T[30] - T[0]) / T.adr).abs().median()), 4),
                       hold_sd_adr=round(sd, 4), mde80_one_sided_05_adr=round(2.49 * sd / np.sqrt(len(T)), 4),
                       adr_median_pts=round(float(T.adr.median()), 3), cost_adr=round(float(sp['cost'] / sp['usd'] / T.adr.median()), 4))
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(jd(res))


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp, cp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'), os.path.join(OUT, 'counts.json')
    if os.path.exists(rp): sys.exit('refused: already run')
    if not os.path.exists(cp): sys.exit('refused: run counts first (the volume clock check decides dropped years before the look)')
    drop = json.load(open(cp))['years_dropped']
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, kind='EXPLORE', tests=1, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=FAMILY,
                            dataWindow=f'{PICK[0]}..{CHECK[1]} CL 1-min bars (pick {PICK[0]}..{PICK[1]} described; check {CHECK[0]}..{CHECK[1]} counted)',
                            label="Row 545: crude after the Wednesday 10:30 government inventory report, 11:01 -> 14:25 with / against the 10:30-11:00 reaction; side picked on 2011-18, 1 counted test on 2019-2025-05"))],
                           cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    d = API.load(WARM, CHECK[1]); A = G.adr20(d); sp = stage_ab.spec('CL')
    Tp = table(d, A, 2, *PICK, drop); yp, kp = outcome(Tp); D = 1.0 if yp.mean() > 0 else -1.0
    Tc = table(d, A, 2, *CHECK, drop); x, kc = outcome(Tc, D); c = CS.stat(x); Tk = Tc[kc]
    pts = x * Tk.adr; usd = pts * sp['usd']; net = usd - sp['cost']
    ok = c.get('p_one', 1) <= ALPHA and c.get('mean', 0) > 0
    Tm = table(d, A, 1, *CHECK, drop); xm, _ = outcome(Tm, D); pm = CS.stat(xm)
    diff = float(x.mean() - xm.mean()); se = float(np.sqrt(x.var() / len(x) + xm.var() / len(xm)))
    rp_abs = ((Tp[30] - Tp[0]) / Tp.adr).abs()[kp]; q1, q2 = float(rp_abs.quantile(1 / 3)), float(rp_abs.quantile(2 / 3))
    rc_abs = ((Tk[30] - Tk[0]) / Tk.adr).abs()
    thirds = {nm: CS.stat(x[m]) for nm, m in (('small', rc_abs <= q1), ('mid', (rc_abs > q1) & (rc_abs <= q2)), ('big', rc_abs > q2))}
    exits = {f'exit_{k}': CS.stat(outcome(Tc, D, ENTRY, k)[0]) for k in (90, 150, 241)}
    yr = {str(y): dict(n=int(len(g)), mean=round(float(g.mean()), 4)) for y, g in x.groupby(pd.DatetimeIndex(x.index).year)}
    res = dict(look=int(open(mk).read().strip()), direction='WITH the reaction' if D > 0 else 'AGAINST the reaction', years_dropped=drop,
               pick=dict(CS.stat(D * yp), raw_mean_with=float(yp.mean())), counted=c, verdict='PASS' if ok else 'NOT SHOWN',
               beside=dict(placebo_tuesday_same_clocks=pm, event_minus_placebo=dict(diff=diff, welch_t=diff / se if se > 0 else None),
                           reaction_size_thirds_pick_cutoffs=dict(cut_adr=[round(q1, 4), round(q2, 4)], **thirds), other_exits=exits,
                           delayed_entry_1111=CS.stat(outcome(Tc, D, 41, EXIT)[0]),
                           usd_per_mcl=dict(gross=float(usd.mean()), net=float(net.mean()), cost=sp['cost'], t_net=float(QV.hac_mean_test(net.to_numpy(float))['t'])),
                           by_year=yr, context_described_no_verdict=CS.context(d, Tk, x, 'VIX')))
    Tk.assign(x=x, net=net).drop(columns=['t_fire']).to_parquet(os.path.join(OUT, 'days.parquet')); open(rp, 'w').write(jd(res)); print(jd(res))


def synthetic(seed=0, plant_r=0.0, plant_c=0.0):
    """Random-walk crude, one 23h session per business day starting 18:00 the evening before. Wednesdays: a reaction of plant_r points (random side) over the
    bars starting 10:30-10:59, then plant_c points on that side over the bars starting 11:01..14:24; Wednesday 10:30-10:34 volume is 5x."""
    rng = np.random.default_rng(seed); rows = []; px = 60.0
    for dy in pd.bdate_range('2011-01-03', '2012-12-31'):
        idx = pd.date_range(dy.tz_localize(NY) - pd.Timedelta(hours=6), periods=1380, freq='min').tz_convert('UTC')
        step = rng.normal(0, 0.02, 1380); vol = np.full(1380, 10.0)
        if dy.weekday() == 2:
            s = float(rng.choice([-1.0, 1.0])); a = 16 * 60 + 30   # minutes from 18:00 the evening before to 10:30
            step[a:a + 30] += plant_r * s / 30; step[a + 31:a + 235] += plant_c * s / 204; vol[a:a + 5] = 50.0
        c = px + np.cumsum(step); px = c[-1]
        rows.append(pd.DataFrame({'high': c + 0.01, 'low': c - 0.01, 'close': c, 'volume': vol, 'trade_date': dy}, index=idx))
    d = pd.concat(rows); d.index = d.index.as_unit('ns'); return d


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    lo, hi = '2011-03-01', '2012-12-31'
    d = synthetic(1); A = G.adr20(d); T = table(d, A, 2, lo, hi); i = 40; dy = T.index[i]; m1 = pd.Timedelta(minutes=1)
    at = lambda h, m: (dy.tz_localize(NY) + pd.Timedelta(hours=h, minutes=m)).tz_convert('UTC')   # noqa: E731
    chk('P[10:30] = close of the bar that started 10:29', abs(T[0].iloc[i] - d.close[at(10, 30) - m1]) < 1e-12)
    chk('P[11:00] = close of the bar that started 10:59', abs(T[30].iloc[i] - d.close[at(11, 0) - m1]) < 1e-12)
    chk('P[11:01] = close of the bar that started 11:00', abs(T[31].iloc[i] - d.close[at(11, 1) - m1]) < 1e-12)
    chk('P[14:25] = close of the bar that started 14:24', abs(T[235].iloc[i] - d.close[at(14, 25) - m1]) < 1e-12)
    chk('every event day is a Wednesday', (pd.DatetimeIndex(T.index).weekday == 2).all())
    chk('Labor Day week Wednesday 2011-09-07 dropped, 2011-09-14 kept', pd.Timestamp('2011-09-07') not in T.index and pd.Timestamp('2011-09-14') in T.index)
    x0, _ = outcome(T); chk('no plant: |t| < 3', abs(CS.stat(x0)['t']) < 3)
    d2 = synthetic(1, 0.3, 0.5); A2 = G.adr20(d2); T2 = table(d2, A2, 2, lo, hi); s2 = CS.stat(outcome(T2)[0])
    chk('planted continuation found WITH the reaction (t > 3)', s2['t'] > 3 and s2['p_one'] < 0.01)
    d3 = synthetic(1, 0.3, -0.5); T3 = table(d3, G.adr20(d3), 2, lo, hi); y3 = outcome(T3)[0]; D3 = 1.0 if y3.mean() > 0 else -1.0
    chk('planted give-back picks AGAINST and is found (t > 3)', D3 < 0 and CS.stat(outcome(T3, D3)[0])['t'] > 3)
    Tm = table(d2, A2, 1, lo, hi); chk('Tuesday placebo shows no plant', abs(CS.stat(outcome(Tm)[0])['t']) < 3)
    chk('volume clock check finds the 10:30 report (ratio > 1.5 in 2011)', (vol_clock(d2).get('2011') or 0) > VOL_RATIO_MIN)
    chk('volume ratio reads the planted 5x spike as 5.0', abs((vol_clock(d).get('2011') or 0) - 5.0) < 0.01)
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'counts': counts, 'run': run}[sys.argv[1]]()
