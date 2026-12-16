#!/usr/bin/env python3
"""NQ in the five minutes before Nasdaq's 09:30 opening cross, with the overnight gap (register row 539, prereg docs/OPEN_CROSS_LAST5_PREREG_20261214.md).
Market-on-open orders (index funds, rebalancers, overnight news executed at the cross) meet in the opening cross; Nasdaq publishes the imbalance from
09:25. Row 521 saw the gap stretch further 09:25 -> 09:30 on row 519's big-gap days. Side fixed in advance: WITH the gap.
gap = P[09:25] - prior cash close (close of the bar that started 15:59 New York on the previous trade date). x = sign(gap) * (P[09:30] - P[09:25]) / ADR20.
P[T] = close of the bar that started T-1 minute (clock_step / gold_clock_times.price_at, at most 5 minutes old). ADR20 = gold_clock_times.adr20.
COUNTED (1 test): NQ, 2016-11-01..2025-05-16, days that are NOT row 519's gap-reversal days (T1 or T3, from gap_reversal_held_back.book, the seat's
own function); mean x > 0, one-sided stationary-bootstrap p <= 0.05. Beside: ES, row 519's days (already seen by row 521), gap-size thirds, halves,
controls 09:15 -> 09:20 and 08:55 -> 09:00 (with the gap at that time), contexts.
Stages: selftest | counts | run.  Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/open_cross_last5.py <stage>"""
import json, os, subprocess, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
import clock_step as CS  # noqa: E402

FAMILY = CLAIM = 'open_cross_last5_20261214'; PREREG, SCRIPT = 'docs/OPEN_CROSS_LAST5_PREREG_20261214.md', 'scripts/edge_plan/open_cross_last5.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'open_cross_last5'); NY = 'America/New_York'; ALPHA = 0.05
WARM, LO, HI, HALF = '2016-09-09', '2016-11-01', '2025-05-16', '2021-01-01'
OFFS = (-35, -30, -15, -10, -5, 0, 5)              # minutes from 09:30; -5 = 09:25 (entry), 0 = 09:30 (exit)
COST = {'NQ': dict(usd=2.0, cost=2.0), 'ES': dict(usd=5.0, cost=2 * 1.25 + 2 * 0.50)}
jd = lambda o: json.dumps(o, indent=1, default=lambda v: v.item() if hasattr(v, 'item') else str(v))   # noqa: E731


def prior_close(d):
    """Close of the bar that STARTED 15:59 New York, per trade date, shifted to the NEXT trade date in the bar store (strictly earlier session)."""
    et = d.index.tz_convert(NY); m = (et.hour == 15) & (et.minute == 59)
    c = d.close[m].groupby(pd.DatetimeIndex(d.trade_date[m])).last()
    td = pd.DatetimeIndex(sorted(pd.DatetimeIndex(d.trade_date).unique()))
    return c.reindex(td).shift(1)


def frame(d, A, lo, hi):
    T = CS.table(d, A, NY, 9, 30, lo, hi, OFFS)
    T['pc'] = prior_close(d).reindex(T.index).to_numpy()
    T = T.dropna(subset=['pc'])
    for e in (-5, -15, -35): T[f'g{e}'] = T[e] - T.pc
    return T


def xs(T, e_in, e_out):
    g = np.sign(T[f'g{e_in}']); return (g * (T[e_out] - T[e_in]) / T.adr)[g != 0]


def event_days(root, lo, hi):
    import gap_reversal_held_back as GH
    b = GH.book(root, WARM, lo, hi, False); return set(pd.DatetimeIndex(b['U'].day))


def counts():
    os.makedirs(OUT, exist_ok=True); res = {}
    for root in ('NQ', 'ES'):
        d = CS.load(root, WARM, HI); A = CS.adr20(d); T = frame(d, A, LO, HI); ev = event_days(root, LO, HI); keep = ~T.index.isin(list(ev))
        a5 = ((T[0] - T[-5]) / T.adr)[keep]; sd = float(a5.std())
        res[root] = dict(days=int(len(T)), event_days_excluded=int((~keep).sum()), counted_days=int(keep.sum()), abs_step_median_adr=round(float(a5.abs().median()), 4), sd_adr=round(sd, 4),
                         mde80_one_sided_05_adr=round(2.49 * sd / np.sqrt(keep.sum()), 5), adr_median_pts=round(float(T.adr.median()), 1),
                         cost_adr=round(COST[root]['cost'] / COST[root]['usd'] / float(T.adr.median()), 4), zero_gap_days=int((T['g-5'] == 0).sum()))
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(jd(res))


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json')
    if os.path.exists(rp): sys.exit('refused: already run')
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, kind='EXPLORE', tests=1, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=FAMILY,
                            dataWindow=f'{LO}..{HI} NQ + ES 1-min bars (counted: NQ, non-gap-reversal days)',
                            label="Row 539: NQ in the 5 minutes before the 09:30 opening cross, with the overnight gap (side fixed a priori from row 521 + mechanism); 1 counted test"))],
                           cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    res = dict(look=int(open(mk).read().strip()))
    for root in ('NQ', 'ES'):
        d = CS.load(root, WARM, HI); A = CS.adr20(d); sp = COST[root]; T = frame(d, A, LO, HI); ev = event_days(root, LO, HI)
        keep = ~T.index.isin(list(ev)); Tk = T[keep]; x = xs(Tk, -5, 0)
        g = np.sign(Tk['g-5']); pts = (g * (Tk[0] - Tk[-5]))[g != 0]; net = pts * sp['usd'] - sp['cost']
        gsz = (Tk['g-5'].abs() / Tk.adr)[g != 0]; thirds = pd.qcut(gsz, 3, labels=['small', 'mid', 'big'])
        r = dict(counted=CS.stat(x), usd_per_micro=dict(gross=float((pts * sp['usd']).mean()), net=float(net.mean()), cost=sp['cost'], t_net=float(CS.QV.hac_mean_test(net.to_numpy(float))['t'])),
                 halves=dict(before_2021=CS.stat(x[x.index < pd.Timestamp(HALF)]), from_2021=CS.stat(x[x.index >= pd.Timestamp(HALF)])),
                 gap_thirds={str(k): CS.stat(x[thirds == k]) for k in ('small', 'mid', 'big')},
                 gap_up=CS.stat(x[(Tk['g-5'] > 0).reindex(x.index)]), gap_down=CS.stat(x[(Tk['g-5'] < 0).reindex(x.index)]),
                 unconditional_long=CS.stat(((Tk[0] - Tk[-5]) / Tk.adr)), event_days_seen_by_row_521=CS.stat(xs(T[~keep], -5, 0)),
                 controls_with_gap=dict(c0915_0920=CS.stat(xs(Tk, -15, -10)), c0855_0900=CS.stat(xs(Tk, -35, -30))),
                 after_0930_0935_same_side=CS.stat(xs(Tk, -5, 5) - xs(Tk, -5, 0)),
                 by_year={str(y): round(float(v.mean()), 5) for y, v in x.groupby(pd.DatetimeIndex(x.index).year)},
                 context_described_no_verdict=CS.context(d, Tk.loc[x.index], x, 'VXN' if root == 'NQ' else 'VIX'))
        res[root] = r
        if root == 'NQ': Tk.loc[x.index].assign(x=x, net=net).drop(columns=['t_fire']).to_parquet(os.path.join(OUT, 'days_NQ.parquet'))
    c = res['NQ']['counted']; res['verdict'] = 'PASS' if c.get('p_one', 1) <= ALPHA and c.get('mean', 0) > 0 else 'NOT SHOWN'
    open(rp, 'w').write(jd(res)); print(jd(res))


def synthetic(seed=0, plant=0.0):
    """Random walk; on each day the 5 minutes before 09:30 move `plant` points in the direction of (P[09:25] - prior 15:59 close)."""
    rng = np.random.default_rng(seed); rows = []; px = 5000.0; prev_c = None
    for dy in pd.bdate_range('2016-09-12', '2017-12-29'):
        idx = pd.date_range(dy.tz_localize(NY) - pd.Timedelta(hours=6), periods=1380, freq='min').tz_convert('UTC')
        step = rng.normal(0, 1.0, 1380); c = px + np.cumsum(step)
        i = int(((dy.tz_localize(NY) + pd.Timedelta(hours=9, minutes=30)).tz_convert('UTC') - idx[0]).total_seconds() // 60)
        if prev_c is not None:
            s = np.sign(c[i - 6] - prev_c); c[i - 5:] += s * plant * np.minimum(np.arange(1, len(c) - i + 6), 5) / 5
        j = int(((dy.tz_localize(NY) + pd.Timedelta(hours=15, minutes=59)).tz_convert('UTC') - idx[0]).total_seconds() // 60); prev_c = c[j]; px = c[-1]
        rows.append(pd.DataFrame({'high': c + 0.25, 'low': c - 0.25, 'close': c, 'volume': 10.0, 'trade_date': dy}, index=idx))
    d = pd.concat(rows); d.index = d.index.as_unit('ns'); return d


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    d = synthetic(1); A = CS.adr20(d); T = frame(d, A, '2016-11-01', '2017-12-29'); i = 40; dy = T.index[i]
    ev = (dy.tz_localize(NY) + pd.Timedelta(hours=9, minutes=30)).tz_convert('UTC')
    chk('P[09:30] = close of the bar that started 09:29', abs(T[0].iloc[i] - d.close[ev - pd.Timedelta(minutes=1)]) < 1e-12)
    chk('P[09:25] = close of the bar that started 09:24', abs(T[-5].iloc[i] - d.close[ev - pd.Timedelta(minutes=6)]) < 1e-12)
    prev = T.index[i - 1]; pc_t = (prev.tz_localize(NY) + pd.Timedelta(hours=15, minutes=59)).tz_convert('UTC')
    chk("prior close = the previous trade date's 15:59 bar close", abs(T.pc.iloc[i] - d.close[pc_t]) < 1e-12)
    chk('no plant: |t| < 3', abs(CS.stat(xs(T, -5, 0))['t']) < 3)
    d2 = synthetic(1, 3.0); T2 = frame(d2, CS.adr20(d2), '2016-11-01', '2017-12-29'); s2 = CS.stat(xs(T2, -5, 0))
    chk('planted 3-point with-gap push found (t > 5)', s2['t'] > 5)
    chk('control 09:15 -> 09:20 shows no plant', abs(CS.stat(xs(T2, -15, -10))['t']) < 3)
    dd = d.drop(d.index[(d.index >= pc_t - pd.Timedelta(minutes=10)) & (d.index <= pc_t)]); Td = frame(dd, CS.adr20(dd), '2016-11-01', '2017-12-29')
    chk('a missing prior 15:59 bar drops the next day', dy not in Td.index)
    chk('MNQ cost $2, MES $3.50', COST['NQ']['cost'] == 2.0 and abs(COST['ES']['cost'] - 3.5) < 1e-12)
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'counts': counts, 'run': run}[sys.argv[1]]()
