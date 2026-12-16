#!/usr/bin/env python3
"""Silver in the last five minutes before the 12:00 London silver auction (register row 557, prereg docs/SILVER_AUCTION_LAST5_PREREG_20261214.md,
Amendment 1: the counted window starts when ADR20 has 20 prior sessions on the stitched SI data, first record 2011-05-26).
Gold's mechanism carried over (rows 514 / 536): dealers trade ahead of the fixed benchmark auction. Side FIXED by gold, no pick: short 1 SIL 11:55 -> 12:00 London.
x = (P[11:55 London] - P[12:00 London]) / ADR20 on SI; P[T] = close of the bar that STARTED at T-1 minute (gold_clock_times.price_at, via clock_step);
ADR20 = gold_clock_times.adr20 on SI (earlier days only). Days = XLON sessions that are SI sessions. Positive x = silver slipped.
COUNTED (1 test): mean x > 0 and one-sided stationary-bootstrap p <= 0.05 (validate.stationary_boot_p, the row 536 stat), 2011-06..2025-05-16.
Stages: selftest (made-up bars) | arrival (outcome-blind data checks) | counts (unsigned only) | run (the one look; refuses a second run).
Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/silver_auction_last5.py <stage>"""
import json, os, subprocess, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'quant'), os.path.join(ROOT, 'scripts', 'edge_plan')): sys.path.insert(0, p)
import gold_clock_times as G  # noqa: E402
import validate as QV  # noqa: E402
import clock_step as CS  # noqa: E402

FAMILY = CLAIM = 'silver_auction_last5_20261214'; PREREG, SCRIPT = 'docs/SILVER_AUCTION_LAST5_PREREG_20261214.md', 'scripts/gold_crude/silver_auction_last5.py'
OUT = os.path.join(ROOT, 'scratch', 'gold_crude', 'silver_auction_last5'); LDN = 'Europe/London'; ALPHA = 0.05
WARM, COUNT = '2011-05-27', ('2011-05-27', '2025-05-16')        # Amendment 1: table() drops days without a full ADR20, so the first counted day is ~late June 2011
CLOCK = (12, 0)                                                  # LBMA Silver Price auction, 12:00 London
PLACEBO = {'plc_1100': (11, 0), 'plc_1300': (13, 0)}             # 10:55 -> 11:00 and 12:55 -> 13:00 London
HALVES = (('2011-05-27', '2018-12-31'), ('2019-01-01', '2025-05-16'))
OFFS = (-15, -10, -5, -1, 0, 5, 15)
GOLD_CLOCK = (10, 30)                                            # gold's auction, for the same-day correlation (described)
# SIL (CME micro silver): 1,000 oz, tick 0.005 = $5. Fee ASSUMED = MGC's Lucid fee 0.80 a side (SIL fee not confirmed). Cost = 2 ticks + 2 fees (stage_ab convention).
SIL = dict(usd_per_pt=1000.0, tick=0.005, tick_usd=5.0, fee_side=0.80, fee_confirmed=False); SIL['cost'] = 2 * SIL['tick_usd'] + 2 * SIL['fee_side']
jd = lambda o: json.dumps(o, indent=1, default=lambda v: v.item() if hasattr(v, 'item') else str(v))   # noqa: E731
stat = CS.stat


def london_mask(days, want=True):
    import exchange_calendars as xc
    cal = xc.get_calendar('XLON'); s = set(pd.DatetimeIndex(cal.sessions).normalize())
    m = np.array([pd.Timestamp(x).normalize() in s for x in days])
    return m if want else ~m


def table(d, A, hh, mm, lo, hi, london=True):
    T = CS.table(d, A, LDN, hh, mm, lo, hi, OFFS)
    T = T[np.asarray(pd.DatetimeIndex(T.index).dayofweek < 5)]
    return T[london_mask(T.index, london)]


def xof(T): return (T[-5] - T[0]) / T.adr


def arrival():
    """Outcome-blind: contracts per year, price scale, roll summary, sessions per year, share of London days with a 12:00 London bar. No step is computed."""
    import glob
    os.makedirs(OUT, exist_ok=True); res = {}
    files = sorted(glob.glob(os.path.join(ROOT, 'scratch', 'stat_model', 'bars_1m', 'SI[A-Z][0-9][0-9].meta.json')))
    yrs = {}
    for f in files:
        m = json.load(open(f)); yrs.setdefault('20' + os.path.basename(f)[3:5], []).append(m.get('price_scale'))
    res['contracts_per_year'] = {y: len(v) for y, v in sorted(yrs.items())}; res['price_scales'] = sorted({s for v in yrs.values() for s in v})
    cal = pd.read_parquet(os.path.join(ROOT, 'scratch', 'stat_model', 'roll_SI.parquet'))
    res['roll'] = dict(sessions=int(len(cal)), rolls=int((cal.contract != cal.contract.shift()).sum() - 1), thin_front=int(cal.thin_front.sum()))
    d = CS.load('SI', WARM, COUNT[1]); days = pd.DatetimeIndex(sorted(pd.to_datetime(d.trade_date.unique())))
    res['sessions_per_year'] = {str(y): int(n) for y, n in pd.Series(1, index=days).groupby(days.year).sum().items()}
    ld = days[(days.dayofweek < 5) & london_mask(days)]
    noon = (ld.tz_localize(LDN) + pd.Timedelta(hours=12)).tz_convert('UTC')
    have = pd.Series(G.price_at(d, noon)).notna().to_numpy()
    res['london_days'] = int(len(ld)); res['share_with_12_00_price'] = round(float(have.mean()), 4); res['pass_95pct'] = bool(have.mean() >= 0.95)
    json.dump(res, open(os.path.join(OUT, 'arrival.json'), 'w'), indent=1); print(jd(res))


def counts():
    os.makedirs(OUT, exist_ok=True); d = CS.load('SI', WARM, COUNT[1]); A = G.adr20(d); T = table(d, A, *CLOCK, *COUNT)
    a5 = (T[-5] - T[0]).abs() / T.adr; sd = float(((T[-5] - T[0]) / T.adr).std())
    res = dict(days=int(len(T)), first=str(T.index.min().date()), last=str(T.index.max().date()), abs_step_median_adr=round(float(a5.median()), 4), sd_adr=round(sd, 4),
               mde80_one_sided_05_adr=round(2.49 * sd / np.sqrt(len(T)), 5), adr_median_usd_per_oz=round(float(T.adr.median()), 4),
               cost_adr=round(float(SIL['cost'] / SIL['usd_per_pt'] / T.adr.median()), 4), sil=SIL)
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(jd(res))


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json')
    if os.path.exists(rp): sys.exit('refused: already run')
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, kind='EXPLORE', tests=1, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=FAMILY,
                            dataWindow=f'{COUNT[0]}..{COUNT[1]} SI 1-min bars (first record 2011-05-26; counted from the first day with a full ADR20)',
                            label="Row 557: silver's last 5 minutes before the 12:00 London silver auction, short (side fixed by gold rows 514 / 536), 1 counted test"))],
                           cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    d = CS.load('SI', WARM, COUNT[1]); A = G.adr20(d); T = table(d, A, *CLOCK, *COUNT); x = xof(T); c = stat(x)
    ok = c.get('p_one', 1) <= ALPHA and c.get('mean', 0) > 0
    pts = T[-5] - T[0]; usd = pts * SIL['usd_per_pt']; net = usd - SIL['cost']
    plc = {nm: stat(xof(table(d, A, h, m, *COUNT))) for nm, (h, m) in PLACEBO.items()}
    hol = table(d, A, *CLOCK, *COUNT, london=False); halves = {f'{a[:4]}-{b[:4]}': stat(xof(table(d, A, *CLOCK, a, b))) for a, b in HALVES}
    yr = {str(y): round(float(g.mean()), 5) for y, g in x.groupby(pd.DatetimeIndex(x.index).year)}
    g = CS.load('GC', WARM, COUNT[1]); Ag = G.adr20(g); Tg = CS.table(g, Ag, LDN, *GOLD_CLOCK, *COUNT, OFFS); xg = ((Tg[-5] - Tg[0]) / Tg.adr).reindex(x.index)
    both = xg.notna(); corr = float(np.corrcoef(x[both], xg[both])[0, 1]) if both.sum() > 30 else None
    res = dict(look=int(open(mk).read().strip()), side='SHORT (fixed by gold)', counted=c, verdict='PASS' if ok else 'NOT SHOWN',
               beside=dict(profile=CS.steps(T, OFFS), placebo_clocks=plc, london_holiday_weekdays=stat(xof(hol)), halves=halves, by_year=yr,
                           usd_per_sil=dict(gross=float(usd.mean()), net=float(net.mean()), cost=SIL['cost'], fee_confirmed=False, t_net=float(QV.hac_mean_test(net.to_numpy(float))['t'])),
                           corr_with_gold_same_day=dict(n=int(both.sum()), r=corr), context_described_no_verdict=CS.context(d, T, x, 'VIX')))
    T.assign(x=x, net=net).drop(columns=['t_fire']).to_parquet(os.path.join(OUT, 'days.parquet')); open(rp, 'w').write(jd(res)); print(jd(res))


def synthetic(seed=0, plant=0.0):
    """Random-walk silver with a planted move of `plant` dollars in the 5 minutes before 12:00 London (negative = a fall into the auction)."""
    rng = np.random.default_rng(seed); rows = []; px = 30.0
    for dy in pd.bdate_range('2011-05-02', '2012-12-31'):
        idx = pd.date_range(dy.tz_localize('America/New_York') - pd.Timedelta(hours=6), periods=1380, freq='min').tz_convert('UTC')
        step = rng.normal(0, 0.01, 1380); ev = (dy.tz_localize(LDN) + pd.Timedelta(hours=12)).tz_convert('UTC'); i = int((ev - idx[0]).total_seconds() // 60)
        step[i - 5:i] += plant / 5; c = px + np.cumsum(step); px = c[-1]
        rows.append(pd.DataFrame({'high': c + 0.005, 'low': c - 0.005, 'close': c, 'volume': 10.0, 'trade_date': dy}, index=idx))
    d = pd.concat(rows); d.index = d.index.as_unit('ns'); return d


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    d = synthetic(1); A = G.adr20(d); T = table(d, A, *CLOCK, '2011-06-01', '2012-12-31'); i = 100; dy = T.index[i]
    ev = (dy.tz_localize(LDN) + pd.Timedelta(hours=12)).tz_convert('UTC')
    chk('P[12:00 London] = close of the bar that started 11:59 London', abs(T[0].iloc[i] - d.close[ev - pd.Timedelta(minutes=1)]) < 1e-12)
    chk('P[11:55 London] = close of the bar that started 11:54 London', abs(T[-5].iloc[i] - d.close[ev - pd.Timedelta(minutes=6)]) < 1e-12)
    chk('12:00 London is 11:00 UTC in summer, 12:00 UTC in winter', (pd.Timestamp('2011-07-05').tz_localize(LDN) + pd.Timedelta(hours=12)).tz_convert('UTC').hour == 11
        and (pd.Timestamp('2011-12-05').tz_localize(LDN) + pd.Timedelta(hours=12)).tz_convert('UTC').hour == 12)
    chk('London holidays dropped (2011-08-29 summer bank holiday, 2012-06-04/05 jubilee)', not any(pd.Timestamp(x) in set(T.index) for x in ('2011-08-29', '2012-06-04', '2012-06-05')))
    hol = table(d, A, *CLOCK, '2011-06-01', '2012-12-31', london=False); chk('the holiday placebo holds those weekdays', pd.Timestamp('2011-08-29') in set(hol.index))
    chk('weekends never appear', (pd.DatetimeIndex(T.index).dayofweek < 5).all())
    chk('no plant: |t| < 3', abs(stat(xof(T))['t']) < 3)
    d2 = synthetic(1, -0.02); A2 = G.adr20(d2); T2 = table(d2, A2, *CLOCK, '2011-06-01', '2012-12-31'); s2 = stat(xof(T2))
    chk('planted fall into 12:00 reads POSITIVE x (the short side), t > 5, p < 0.01', s2['mean'] > 0 and s2['t'] > 5 and s2['p_one'] < 0.01)
    Z = table(d2, A2, *PLACEBO['plc_1300'], '2011-06-01', '2012-12-31'); chk('placebo 12:55 -> 13:00 shows no plant', abs(stat(xof(Z))['t']) < 3)
    chk('ADR20 uses only earlier days', abs(A.loc[dy] - (d.groupby('trade_date').high.max() - d.groupby('trade_date').low.min()).loc[:dy].iloc[-21:-1].mean()) < 1e-12)
    chk('first counted day needs a full ADR20 (Amendment 1)', T.index.min() >= sorted(d.trade_date.unique())[20])
    chk('SIL cost = 2 ticks + 2 fees = 11.60', abs(SIL['cost'] - 11.6) < 1e-9)
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'arrival': arrival, 'counts': counts, 'run': run}[sys.argv[1]]()
