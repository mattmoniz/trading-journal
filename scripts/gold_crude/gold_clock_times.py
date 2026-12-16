"""Gold around its written clock times (register row 497, prereg docs/GOLD_CLOCK_TIMES_PREREG_20261213.md).
DISCOVERY years only (2011-03-01..2018-12-31, described). Clocks: London gold auctions 10:30 and 15:00 London time,
COMEX gold settlement 13:30 New York time (settlement minute 13:29-13:30). Control clocks: 12:30 London, 11:45 New York.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/gold_clock_times.py <selftest|counts|run>"""
import json, os, subprocess, sys
import numpy as np, pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'gold_crude'))
import stage_ab  # noqa: E402

FAMILY = CLAIM = 'gold_clock_times_20261213'
OUT = os.path.join(ROOT, 'scratch', 'gold_crude', 'clock_times')
D0, D_REP, D1 = pd.Timestamp('2010-12-01'), pd.Timestamp('2011-03-01'), pd.Timestamp('2018-12-31')
CLOCKS = {'london_am_1030': ('Europe/London', 10, 30), 'london_pm_1500': ('Europe/London', 15, 0), 'comex_settle_1330': ('America/New_York', 13, 30)}
CONTROLS = {'ctl_london_1230': ('Europe/London', 12, 30), 'ctl_ny_1145': ('America/New_York', 11, 45)}
HALVES = [('2011-03..2018-12', '2011-03-01', '2018-12-31'), ('2011-03..2014-12', '2011-03-01', '2014-12-31'), ('2015-01..2018-12', '2015-01-01', '2018-12-31')]
KS = list(range(-60, 65, 5))  # minutes around the clock
TOL = 5  # a price may be at most 5 minutes old


def load():
    d = pd.read_parquet(f'{stage_ab.SC}/stitched_1m_GC.parquet', columns=['high', 'low', 'close', 'trade_date', 'contract'],
                        filters=[('trade_date', '>=', D0), ('trade_date', '<=', D1)])
    assert d.trade_date.max() <= D1 and d.index.is_monotonic_increasing
    return d


def adr20(d):
    g = d.groupby('trade_date'); r = (g.high.max() - g.low.min())
    return r.rolling(20).mean().shift(1)


def price_at(d, when):
    """Last trade before each instant: close of the newest bar that STARTED at or before when-1min, at most TOL minutes old, same contract not required
    (stitched prices are continuous). `when` = tz-aware UTC DatetimeIndex."""
    s = pd.DataFrame({'t': d.index.as_unit('ns') + pd.Timedelta(minutes=1), 'p': d.close.to_numpy()})  # bar end = time the close is known
    q = pd.DataFrame({'t': pd.DatetimeIndex(when).as_unit('ns'), 'i': np.arange(len(when))}).sort_values('t')
    m = pd.merge_asof(q, s, on='t', tolerance=pd.Timedelta(minutes=TOL), direction='backward').sort_values('i')
    return m.p.to_numpy()


def table(d, A, tz, hh, mm):
    """One row per trade date: prices at clock + k minutes for k in KS, in the clock's own time zone on the trade date's calendar day."""
    days = A.index[(A.index >= D_REP) & A.notna()]
    base = (pd.DatetimeIndex(days).tz_localize(tz) + pd.Timedelta(hours=hh, minutes=mm)).tz_convert('UTC')
    T = pd.DataFrame(index=days)
    for k in KS:
        T[k] = price_at(d, base + pd.Timedelta(minutes=k))
    T['adr'] = A.reindex(days).to_numpy()
    return T.dropna()


def tstat(x):
    x = np.asarray(x, float); x = x[np.isfinite(x)]
    return (float(x.mean()), float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))) if len(x) > 2 and x.std() > 0 else float('nan'), int(len(x)))


def profile(T):
    """Mean 5-minute step (in ADR20) at each offset: the step ENDING at clock+k."""
    out = {}
    for a, b in zip(KS[:-1], KS[1:]):
        m, t, n = tstat((T[b] - T[a]) / T.adr); out[str(b)] = dict(mean=round(m, 5), t=round(t, 2))
    return out


def blocks(T, sp):
    """Counted descriptions per clock: drift in the 30 minutes before, drift in the 30 minutes after, and the 15-minute move after against the
    15-minute move before (the 'against' trade: enter at the clock opposite to the last 15 minutes, out 15 minutes later)."""
    pre30, post30 = (T[0] - T[-30]) / T.adr, (T[30] - T[0]) / T.adr
    pre15, post15 = T[0] - T[-15], T[15] - T[0]
    side = -np.sign(pre15); tr = (side * post15)[side != 0]
    m, t, n = tstat(tr / T.adr[side != 0])
    big = (pre15.abs() / T.adr) >= (pre15.abs() / T.adr).median(); trb = (side * post15)[big & (side != 0)]
    return dict(n_days=int(len(T)), pre30=dict(zip(('mean', 't', 'n'), tstat(pre30))), post30=dict(zip(('mean', 't', 'n'), tstat(post30))),
                against15=dict(mean_adr=m, t=t, n=n, pts=float(tr.mean()), usd_before=float(tr.mean() * sp['usd']), usd_after=float(tr.mean() * sp['usd'] - sp['cost']), win=float((tr > 0).mean()),
                               corr=float(np.corrcoef(pre15, post15)[0, 1])),
                against15_big=dict(n=int(len(trb)), pts=float(trb.mean()), usd_after=float(trb.mean() * sp['usd'] - sp['cost']), t=tstat(trb)[1]))


def measure(d, A, sp):
    res = {}
    for nm, (tz, hh, mm) in {**CLOCKS, **CONTROLS}.items():
        T = table(d, A, tz, hh, mm); res[nm] = {}
        for lab, a, b in HALVES:
            Z = T[(T.index >= pd.Timestamp(a)) & (T.index <= pd.Timestamp(b))]
            res[nm][lab] = dict(**blocks(Z, sp), profile=profile(Z))
    return res


def counts():
    """Unsigned only: days per clock, size of a 15- and 30-minute move, the smallest average effect the sample can find, the cost in the same unit."""
    os.makedirs(OUT, exist_ok=True); d = load(); A = adr20(d); sp = stage_ab.spec('GC'); res = dict(cost_usd=sp['cost'], usd_per_pt=sp['usd'])
    for nm, (tz, hh, mm) in {**CLOCKS, **CONTROLS}.items():
        T = table(d, A, tz, hh, mm); a15, a30 = ((T[15] - T[0]).abs() / T.adr), ((T[30] - T[0]).abs() / T.adr); sd15 = float(((T[15] - T[0]) / T.adr).std())
        res[nm] = dict(days=int(len(T)), first=str(T.index.min().date()), last=str(T.index.max().date()), adr_median_pts=round(float(T.adr.median()), 2), abs15_median_adr=round(float(a15.median()), 4), abs30_median_adr=round(float(a30.median()), 4),
                       mde15_adr=round(2.8 * sd15 / np.sqrt(len(T)), 4), cost_adr=round(float(sp['cost'] / sp['usd'] / T.adr.median()), 4))
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run'
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow='2011-03-01..2018-12-31 GC 1-minute bars (gold DISCOVERY years); nothing later', kind='EXPLORE', tests=9,
                            script='scripts/gold_crude/gold_clock_times.py', prereg='docs/GOLD_CLOCK_TIMES_PREREG_20261213.md', claimSlug=CLAIM, ref='gold clock times 20261213',
                            label='Row 497: gold around its written clock times (London auctions 10:30 / 15:00 London, COMEX settlement 13:30 New York): drift before, drift after, and the move after against the move before; 3 clocks x 3 descriptions, discovery years only'))],
                           cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    d = load(); res = dict(look=int(open(mk).read().strip()), **measure(d, adr20(d), stage_ab.spec('GC')))
    json.dump(res, open(rp, 'w'), indent=1, default=str); print(json.dumps(res, indent=1, default=str))


def synthetic(seed=0, plant=0.0):
    """Random-walk gold with a planted reversal after 15:00 London: the 15 minutes after undo `plant` of the 15 minutes before."""
    rng = np.random.default_rng(seed); days = pd.bdate_range('2011-01-03', '2012-12-31'); rows = []; px = 1500.0
    for dy in days:
        idx = pd.date_range(dy.tz_localize('America/New_York') - pd.Timedelta(hours=6), periods=1380, freq='min').tz_convert('UTC')
        step = rng.normal(0, 0.25, 1380); ev = (dy.tz_localize('Europe/London') + pd.Timedelta(hours=15)).tz_convert('UTC'); i = int((ev - idx[0]).total_seconds() // 60)
        step[i:i + 15] -= plant * step[i - 15:i]
        c = px + np.cumsum(step); px = c[-1]
        rows.append(pd.DataFrame({'high': c + 0.1, 'low': c - 0.1, 'close': c, 'trade_date': dy.tz_localize(None), 'contract': 'X'}, index=idx))
    d = pd.concat(rows); d.index = d.index.as_unit('ms'); d.index.name = 'ts_utc'; d['trade_date'] = d.trade_date.astype('datetime64[us]'); return d


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    sp = dict(usd=10.0, cost=3.6)
    global D_REP; keep = D_REP; D_REP = pd.Timestamp('2011-02-01')
    d = synthetic(1, 0.0); A = adr20(d); T = table(d, A, 'Europe/London', 15, 0)
    i = 300; dy = T.index[i]; ev = (dy.tz_localize('Europe/London') + pd.Timedelta(hours=15)).tz_convert('UTC')
    chk('price at the clock = close of the bar that started one minute earlier', abs(T[0].iloc[i] - d.close[ev - pd.Timedelta(minutes=1)]) < 1e-9)
    chk('price 15 minutes later = close of the bar starting at +14', abs(T[15].iloc[i] - d.close[ev + pd.Timedelta(minutes=14)]) < 1e-9)
    chk('ADR20 uses only earlier days', abs(A.loc[dy] - (d.groupby('trade_date').high.max() - d.groupby('trade_date').low.min()).loc[:dy].iloc[-21:-1].mean()) < 1e-9)
    summer, winter = pd.Timestamp('2011-07-05'), pd.Timestamp('2011-12-05')
    f = lambda dy: (dy.tz_localize('Europe/London') + pd.Timedelta(hours=15)).tz_convert('America/New_York').hour
    g = lambda dy: (pd.Timestamp('2011-03-21').tz_localize('Europe/London') + pd.Timedelta(hours=15)).tz_convert('America/New_York').hour
    chk('15:00 London = 10:00 New York in summer and winter, 11:00 in the March gap weeks', f(summer) == 10 and f(winter) == 10 and g(None) == 11)
    b0 = blocks(T, sp); chk('no planted effect: against trade near zero (|t| < 3)', abs(b0['against15']['t']) < 3)
    d2 = synthetic(1, 0.3); T2 = table(d2, adr20(d2), 'Europe/London', 15, 0); b2 = blocks(T2, sp)
    chk('planted 30% reversal is found (t > 5) and corr negative', b2['against15']['t'] > 5 and b2['against15']['corr'] < -0.15)
    T3 = table(d2, adr20(d2), 'Europe/London', 12, 30); chk('control clock shows no planted effect', abs(blocks(T3, sp)['against15']['t']) < 3)
    chk('usd after cost = pts x 10 - cost', abs(b2['against15']['usd_after'] - (b2['against15']['pts'] * 10 - 3.6)) < 1e-9)
    gap = d.drop(d.index[(d.index >= ev - pd.Timedelta(minutes=20)) & (d.index < ev)]); Tg = table(gap, adr20(gap), 'Europe/London', 15, 0)
    chk('a day with no trade in the 5 minutes before the clock is dropped', dy not in Tg.index and len(Tg) == len(T) - 1)
    D_REP = keep; print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'counts': counts, 'run': run}[sys.argv[1]]()
