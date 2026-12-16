"""Gold auction short (10:25 London) held through the 08:30 reports (prereg docs/GOLD_AUCTION_HOLD_THROUGH_REPORTS_PREREG_20261215.md, row 574).
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/gold_auction_hold_reports.py <selftest|run>"""
import json, os, subprocess, sys
import numpy as np, pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'gold_crude')); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
import gold_clock_times as G  # noqa: E402
import gold_ppi_reaction as PR  # noqa: E402  (events(), window bounds)
import validate as QV  # noqa: E402

FAMILY = CLAIM = 'gold_auction_hold_reports_20261215'
PREREG, SCRIPT = 'docs/GOLD_AUCTION_HOLD_THROUGH_REPORTS_PREREG_20261215.md', 'scripts/gold_crude/gold_auction_hold_reports.py'
OUT = os.path.join(ROOT, 'scratch', 'gold_crude', 'auction_hold_reports'); os.makedirs(OUT, exist_ok=True)
WIN, HELD_FROM, COST, USD = PR.WIN, PR.HELD_FROM, 3.60, 10.0
LON, ET = 'Europe/London', 'America/New_York'
EXITS = {'E0_1030lon': (LON, 10, 30), 'E1_0825et': (ET, 8, 25), 'E2_0930et': (ET, 9, 30), 'E3_1030et': (ET, 10, 30)}


def inst(days, tz, h, m):
    return (pd.DatetimeIndex(days).tz_localize(tz) + pd.Timedelta(hours=h, minutes=m)).tz_convert('UTC')


def trades(d, A, days, stop_mult):
    days = pd.DatetimeIndex([x for x in days if x in A.index and np.isfinite(A.get(x, np.nan))])
    t_in = inst(days, LON, 10, 25); pin = G.price_at(d, t_in)
    rows = []
    for k, (tz, h, m) in EXITS.items():
        t_out = inst(days, tz, h, m); pout = G.price_at(d, t_out)
        for i, day in enumerate(days):
            if not (np.isfinite(pin[i]) and np.isfinite(pout[i])): continue
            adr = float(A[day]); stop = pin[i] + stop_mult * adr
            w = d.loc[(d.index >= t_in[i]) & (d.index < t_out[i])]
            if (w.high >= stop).any(): xp, st = stop, True
            else: xp, st = float(pout[i]), False
            rows.append(dict(day=day, exit=k, adr=adr, x=-(xp - pin[i]) / adr, stopped=st))
    return pd.DataFrame(rows)


def summ(T):
    x = T.x.to_numpy()
    if len(x) < 5: return dict(n=int(len(x)))
    h = QV.hac_mean_test(x)
    return dict(n=int(len(x)), mean=round(h['mean'], 4), t=round(h['t'], 2), p_one=round(h['p_one'], 4), win=round(float((x > 0).mean()), 3),
                usd=round(float((T.x * T.adr * USD - COST).mean()), 2), stopped=round(float(T.stopped.mean()), 3))


def log_look(w, tests, label):
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, kind='EXPLORE', tests=tests, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM,
                        ref=f'{FAMILY}_{w}', dataWindow=f'GC 1-min {WIN[w][0]}..{WIN[w][1]} (nothing on or after {HELD_FROM.date()})', label=label))], cwd=ROOT, capture_output=True, text=True)
    lid = json.loads(r.stdout.strip().splitlines()[-1]).get('id') if r.returncode == 0 else None
    if lid is None: sys.exit('look not logged, nothing read: ' + r.stdout[-300:] + r.stderr[-300:])
    return lid


def run():
    ppi, cpi, other, _ = PR.events(); rep = ppi | {x for x in other if x in cpi} ; res = {}
    # NFP is in `other` with FOMC; split them: report = PPI | CPI | NFP (08:30), other days = none of PPI / CPI / NFP / FOMC
    cal = pd.read_csv(os.path.join(ROOT, 'scripts/stat_model/data/event_calendar_2016_2022.csv')); cal['event_date'] = pd.to_datetime(cal.event_date)
    nfp = set(cal.event_date[cal.event_type == 'NFP'])
    r = subprocess.run(['node', '-e', "import('./server/db.js').then(async m=>{const r=await m.query(\"SELECT event_date::text d FROM event_calendar WHERE event_type='NFP'\");console.log(JSON.stringify(r.rows));process.exit(0)})"],
                       cwd=ROOT, capture_output=True, text=True, env={**os.environ})
    nfp |= set(pd.to_datetime([x['d'] for x in json.loads([l for l in r.stdout.splitlines() if l.startswith('[')][-1])]))
    rep = ppi | cpi | nfp
    for w, tests in (('A', 0), ('B', 1)):
        lid = log_look(w, tests, f'Gold auction short held through 08:30 reports, window {w}' + (' (COUNTED, one test)' if tests else ' (described)'))
        a, b = pd.Timestamp(WIN[w][0]), pd.Timestamp(WIN[w][1]); assert b < HELD_FROM
        G.D0, G.D_REP, G.D1 = a - pd.Timedelta(days=45), a, b
        d = G.load(); A = G.adr20(d); A = A[(A.index >= a) & (A.index <= b)]
        wk = [x for x in A.index[A.notna()] if x.dayofweek < 5]
        R = {}
        for sm in (0.10, 0.25):
            Tr = trades(d, A, [x for x in wk if x in rep], sm); To = trades(d, A, [x for x in wk if x not in rep and x not in other], sm)
            Tp = trades(d, A, [x for x in wk if x in ppi], sm)
            R[f'stop_{sm}'] = {k: dict(report=summ(Tr[Tr.exit == k]), other=summ(To[To.exit == k]), ppi_only=summ(Tp[Tp.exit == k])) for k in EXITS}
            if sm == 0.10:
                e3 = Tr[Tr.exit == 'E3_1030et']; mid = a + (b - a) / 2
                R['halves_report_E3'] = [summ(e3[e3.day <= mid]), summ(e3[e3.day > mid])]
        R['look'] = lid; res[w] = R
        if w == 'B':
            rr, oo = R['stop_0.1']['E3_1030et']['report'], R['stop_0.1']['E3_1030et']['other']
            res['verdict'] = 'PASS' if (rr.get('p_one', 1) < 0.05 and rr['mean'] > oo.get('mean', 0)) else ('LEAN' if rr.get('mean', 0) > 0 else 'NOT SHOWN')
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=str)
    for w in ('A', 'B'):
        for sm in ('stop_0.1', 'stop_0.25'):
            for k, v in res[w][sm].items():
                print(w, sm, f'{k:11s}', 'REPORT', v['report'], '| OTHER', v['other'], '| PPI', v['ppi_only'])
        print(w, 'halves report E3', res[w]['halves_report_E3'])
    print('VERDICT', res['verdict'])


def selftest():
    idx = pd.date_range('2020-01-02 09:00', '2020-01-02 16:00', freq='1min', tz='UTC')
    px = np.full(len(idx), 100.0); px[idx >= pd.Timestamp('2020-01-02 10:26', tz='UTC')] = 99.0; px[idx >= pd.Timestamp('2020-01-02 14:00', tz='UTC')] = 97.0
    d = pd.DataFrame({'high': px + 0.05, 'low': px - 0.05, 'close': px, 'trade_date': pd.Timestamp('2020-01-02'), 'contract': 'X'}, index=idx)
    A = pd.Series([20.0], index=[pd.Timestamp('2020-01-02')]); T = trades(d, A, [pd.Timestamp('2020-01-02')], 0.10)
    e0 = T[T.exit == 'E0_1030lon'].x.iloc[0]; e3 = T[T.exit == 'E3_1030et'].x.iloc[0]
    assert abs(e0 - 0.05) < 1e-9 and abs(e3 - 0.15) < 1e-9, (e0, e3)
    px2 = px.copy(); px2[idx >= pd.Timestamp('2020-01-02 12:00', tz='UTC')] = 103.0
    T2 = trades(d.assign(close=px2, high=px2 + 0.05, low=px2 - 0.05), A, [pd.Timestamp('2020-01-02')], 0.10)
    assert T2[T2.exit == 'E3_1030et'].stopped.iloc[0] and abs(T2[T2.exit == 'E3_1030et'].x.iloc[0] + 0.10) < 1e-9
    print('selftest ok')


if __name__ == '__main__':
    {'selftest': selftest, 'run': run}[sys.argv[1]]()
