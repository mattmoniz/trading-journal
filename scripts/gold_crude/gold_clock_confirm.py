"""Gold's written clock effects on the RESERVED confirm years (register row 513, prereg docs/GOLD_CLOCK_CONFIRM_PREREG_20261214.md).
ONE look at 2019-01-01..2025-05-16, the years row 497 set aside and never read. Row 497's functions are reused unchanged
(gold_clock_times: load, adr20, table); only the date window differs (hr-022).
Counted (2, Holm 0.10, one-sided, signs fixed by row 497's discovery years 2011-03..2018-12):
  T1  gold slips in the 30 minutes before the 10:30 London auction          x = -(P[T] - P[T-30]) / ADR20
  T2  after the 13:30 New York settlement the next 15 minutes undo part of   x = -sign(P[T] - P[T-15]) * (P[T+15] - P[T]) / ADR20
      the last 15 (the 'against' trade)
Described beside them: the 15:00 London auction, the last-10-minute slip, both control clocks, halves, years, range thirds, dollars on one
micro gold after the 3.60 cost at each day's own range.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/gold_clock_confirm.py <selftest|counts|run>"""
import json, os, subprocess, sys
import numpy as np, pandas as pd
from scipy.stats import norm

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'gold_crude')); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
import gold_clock_times as G  # noqa: E402
import stage_ab  # noqa: E402
import validate as QV  # noqa: E402

FAMILY = CLAIM = 'gold_clock_confirm_20261214'
PREREG, SCRIPT = 'docs/GOLD_CLOCK_CONFIRM_PREREG_20261214.md', 'scripts/gold_crude/gold_clock_confirm.py'
OUT = os.path.join(ROOT, 'scratch', 'gold_crude', 'clock_confirm')
C0, C_REP, C1, C_HALF = pd.Timestamp('2018-10-01'), pd.Timestamp('2019-01-01'), pd.Timestamp('2025-05-16'), pd.Timestamp('2022-03-01')
TESTS = {'T1_am_slip30': ('london_am_1030', 'slip30', 'ctl_london_1230'), 'T2_settle_giveback15': ('comex_settle_1330', 'giveback15', 'ctl_ny_1145')}
DISCOVERY = {'T1_am_slip30': dict(mean=0.0081, halves=[0.0116, 0.0048]), 'T2_settle_giveback15': dict(mean=0.0074, halves=[0.0054, 0.0094])}  # row 497, look 1380
ALL = {**G.CLOCKS, **G.CONTROLS}


def set_window():
    """Point row 497's module at the confirm years. The warm-up for ADR20 starts 2018-10; nothing after 2025-05-16 is loaded."""
    G.D0, G.D_REP, G.D1 = C0, C_REP, C1


def load():
    set_window(); d = G.load()
    assert d.trade_date.max() <= C1 and d.trade_date.min() >= C0 and G.D_REP == C_REP, 'window guard'
    return d


def per_day(T):
    """Per-day values in ADR20 units, signed so that POSITIVE = the discovery effect is there. Also the same trades in points."""
    adr = T.adr; pre15 = T[0] - T[-15]; side = -np.sign(pre15); m = side != 0
    return dict(slip30=-(T[0] - T[-30]) / adr, slip10=-(T[0] - T[-10]) / adr, post15=(T[15] - T[0]) / adr, post30=(T[30] - T[0]) / adr,
                giveback15=(side * (T[15] - T[0]) / adr)[m]), dict(slip30=-(T[0] - T[-30]), slip10=-(T[0] - T[-10]), giveback15=(side * (T[15] - T[0]))[m])


def stats(x, half=C_HALF):
    """Mean with a one-sided test for mean > 0: stationary-bootstrap p (the counted one), Newey-West t beside it, both halves, years."""
    x = x.dropna(); v = x.to_numpy(float); h = QV.hac_mean_test(v); a, b = x[x.index < half], x[x.index >= half]
    return dict(n=int(len(v)), mean=float(v.mean()), t=round(h['t'], 2), p_hac=float(h['p_one']), p_one=QV.stationary_boot_p(v), ci90=[round(c, 5) for c in QV.block_ci(v)],
                halves=[float(a.mean()) if len(a) else None, float(b.mean()) if len(b) else None], n_halves=[int(len(a)), int(len(b))], win=float((v > 0).mean()),
                by_year={int(y): round(float(g.mean()), 5) for y, g in x.groupby(x.index.year)})


def money(pts, adr, sp):
    """The same trades as dollars on ONE micro gold after the round-trip cost, at each day's own range. Range thirds are cut on this window (described)."""
    pts = pts.dropna(); adr = adr.reindex(pts.index); usd = pts * sp['usd'] - sp['cost']; q = adr.quantile([1 / 3, 2 / 3]).to_numpy()
    third = np.where(adr <= q[0], 'low', np.where(adr <= q[1], 'mid', 'high'))
    return dict(n=int(len(pts)), pts_mean=float(pts.mean()), usd_before=float(pts.mean() * sp['usd']), usd_after=float(usd.mean()), t_after=round(QV.hac_mean_test(usd.to_numpy(float))['t'], 2),
                by_year_usd_after={int(y): round(float(g.mean()), 2) for y, g in usd.groupby(usd.index.year)}, adr_median_pts=round(float(adr.median()), 2),
                by_range_third={k: dict(n=int((third == k).sum()), adr_median=round(float(adr[third == k].median()), 2), pts=round(float(pts[third == k].mean()), 4), share=round(float((pts / adr)[third == k].mean()), 5),
                                        usd_after=round(float(usd[third == k].mean()), 2)) for k in ('low', 'mid', 'high')})


def paired(x, c):
    """Event minus control on the days both exist: is the event's number beyond the ordinary one at a clock with no written event?"""
    i = x.dropna().index.intersection(c.dropna().index); dlt = (x.reindex(i) - c.reindex(i)).to_numpy(float); h = QV.hac_mean_test(dlt)
    return dict(n=int(len(i)), event=float(x.reindex(i).mean()), control=float(c.reindex(i).mean()), diff=float(dlt.mean()), t=round(h['t'], 2), p_one=float(h['p_one']))


def second_route(d, A, tz, hh, mm, key):
    """The counted per-day values again by another code path (cv-020): numpy searchsorted on bar END times, no merge_asof, no table()."""
    end = (d.index.as_unit('ns') + pd.Timedelta(minutes=1)).asi8; close = d.close.to_numpy(float)
    days = A.index[(A.index >= G.D_REP) & A.notna()]; base = (pd.DatetimeIndex(days).tz_localize(tz) + pd.Timedelta(hours=hh, minutes=mm)).tz_convert('UTC').as_unit('ns').asi8

    def px(k):
        when = base + k * 60_000_000_000; j = np.searchsorted(end, when, side='right') - 1; ok = (j >= 0) & (when - end[np.clip(j, 0, None)] <= G.TOL * 60_000_000_000)
        return np.where(ok, close[np.clip(j, 0, None)], np.nan)
    adr = A.reindex(days).to_numpy(float)
    if key == 'slip30':
        p0, pm = px(0), px(-30); x = -(p0 - pm) / adr; need = [px(k) for k in G.KS]
    else:
        p0, pm, pp = px(0), px(-15), px(15); side = -np.sign(p0 - pm); x = np.where(side != 0, side * (pp - p0) / adr, np.nan); need = [px(k) for k in G.KS]
    full = np.all(np.isfinite(np.vstack(need)), axis=0)  # table() keeps a day only when every offset has a price
    return pd.Series(np.where(full, x, np.nan), index=days).dropna()


def px_at(d, days, tz, hh, mm, k):
    """Price k minutes after the clock on each day (last trade before it, at most TOL minutes old), for offsets that table() does not carry (e.g. +1)."""
    end = (d.index.as_unit('ns') + pd.Timedelta(minutes=1)).asi8; close = d.close.to_numpy(float)
    when = (pd.DatetimeIndex(days).tz_localize(tz) + pd.Timedelta(hours=hh, minutes=mm)).tz_convert('UTC').as_unit('ns').asi8 + k * 60_000_000_000
    j = np.searchsorted(end, when, side='right') - 1; ok = (j >= 0) & (when - end[np.clip(j, 0, None)] <= G.TOL * 60_000_000_000)
    return pd.Series(np.where(ok, close[np.clip(j, 0, None)], np.nan), index=days)


def skip_one(d, T, tz, hh, mm):
    """T2 again WITHOUT the shared print (critique, 2026-12-14): the side still comes from P[T] - P[T-15], but the trade runs from T+1 to T+15, so the price at the
    clock is not on both sides of the product. A positive mean that lives only in the clock print (bounce, a noisy settlement minute) vanishes here."""
    p1 = px_at(d, T.index, tz, hh, mm, 1); side = -np.sign(T[0] - T[-15]); m = (side != 0) & p1.notna()
    return (side * (T[15] - p1) / T.adr)[m], (side * (T[15] - p1))[m]


def measure(d, A, sp):
    res = dict(tests={}, described={}, window=f'{C_REP.date()}..{C1.date()}', half=str(C_HALF.date()))
    V = {}
    for nm, (tz, hh, mm) in ALL.items():
        T = G.table(d, A, tz, hh, mm); assert T.index.min() >= C_REP and T.index.max() <= C1
        xs, ps = per_day(T); V[nm] = (T, xs, ps)
        res['described'][nm] = dict(n_days=int(len(T)), **{k: stats(v) for k, v in xs.items()}, profile=G.profile(T))
    for tn, (clock, key, ctl) in TESTS.items():
        T, xs, ps = V[clock]; tz, hh, mm = ALL[clock]; x2 = second_route(d, A, tz, hh, mm, key); x1 = xs[key].dropna()
        same = bool(x1.index.equals(x2.index) and np.allclose(x1.to_numpy(float), x2.to_numpy(float), atol=1e-12, rtol=0))
        res['tests'][tn] = dict(clock=clock, **stats(xs[key]), money=money(ps[key], T.adr, sp), vs_control=paired(xs[key], V[ctl][1][key]),
                                second_route=dict(days=int(len(x2)), same_days_and_values=same, mean=float(x2.mean())), discovery=DISCOVERY[tn])
        if key == 'giveback15':
            sx, sp_ = skip_one(d, T, tz, hh, mm); cx, _ = skip_one(d, V[ctl][0], *ALL[ctl])
            res['tests'][tn]['skip_one'] = dict(**stats(sx), money=money(sp_, T.adr, sp), vs_control=paired(sx, cx))
    res['described']['london_am_1030']['money_slip10'] = money(V['london_am_1030'][2]['slip10'], V['london_am_1030'][0].adr, sp)
    res['described']['london_pm_1500']['money_slip30'] = money(V['london_pm_1500'][2]['slip30'], V['london_pm_1500'][0].adr, sp)
    return res


def judge(res):
    """Frozen reading (prereg section 5 and the amendment in section 9). PERSISTS: Holm p <= 0.10 and both halves the discovery sign. LEAN: raw p <= 0.10 and both halves.
    Else NOT CONFIRMED. T2 keeps a verdict only if the 13:31 version also has mean > 0, p <= 0.10. CLOCK EFFECT: a verdict that is also beyond the control clock
    (paired Newey-West p <= 0.10), for T2 in BOTH versions. A second-route disagreement gives NO VERDICT without raising: the years are spent and the file is on disk."""
    names = list(TESTS); hp = QV.holm([res['tests'][n]['p_one'] for n in names]); out = {}
    for n, h in zip(names, hp):
        r = res['tests'][n]
        if not r['second_route']['same_days_and_values']:
            out[n] = dict(holm_p=float(h), verdict='NO VERDICT (second route disagrees)', clock_effect=False); continue
        both = all(v is not None and v > 0 for v in r['halves']); sk = r.get('skip_one')
        guard = True if sk is None else bool(sk['mean'] > 0 and sk['p_one'] <= 0.10)  # T2 only: the effect must survive without the shared clock print
        v = 'PERSISTS' if (h <= 0.10 and r['mean'] > 0 and both) else 'LEAN' if (r['p_one'] <= 0.10 and r['mean'] > 0 and both) else 'NOT CONFIRMED'
        if v != 'NOT CONFIRMED' and not guard: v = 'NOT CONFIRMED (only in the clock print)'
        beyond = bool(r['vs_control']['p_one'] <= 0.10 and (sk is None or sk['vs_control']['p_one'] <= 0.10)); tm = r['money'] if sk is None else sk['money']  # T2: the 13:31 version is the tradeable one
        out[n] = dict(holm_p=float(h), verdict=v, skip_guard=guard, beyond_control=beyond, clock_effect=bool(v in ('PERSISTS', 'LEAN') and beyond),
                      pays_at_own_range=bool(r['money']['usd_after'] > 0), pays_at_own_range_tradeable=bool(tm['usd_after'] > 0),
                      high_range_third_share=r['money']['by_range_third']['high'].get('share'), tradeable_high_third_share=tm['by_range_third']['high'].get('share'))
    return out


def counts():
    """Unsigned only (no signed mean is printed): days, range by year, the spread of the two counted series, what the sample can find, cost in range units."""
    os.makedirs(OUT, exist_ok=True); d = load(); A = G.adr20(d); sp = stage_ab.spec('GC'); res = dict(window=f'{C_REP.date()}..{C1.date()}', cost_usd=sp['cost'], usd_per_pt=sp['usd'])
    yr = A[A.index >= C_REP].groupby(A[A.index >= C_REP].index.year).median()
    res['adr20_median_pts_by_year'] = {int(y): round(float(v), 1) for y, v in yr.items()}; res['cost_in_adr_by_year'] = {int(y): round(float(sp['cost'] / sp['usd'] / v), 4) for y, v in yr.items()}
    for tn, (clock, key, ctl) in TESTS.items():
        T = G.table(d, A, *ALL[clock]); x = per_day(T)[0][key].dropna(); sd, n = float(x.std(ddof=1)), int(len(x)); se = sd / np.sqrt(n); dm = DISCOVERY[tn]
        res[tn] = dict(clock=clock, days=n, first=str(x.index.min().date()), last=str(x.index.max().date()), n_halves=[int((x.index < C_HALF).sum()), int((x.index >= C_HALF).sum())], sd_adr=round(sd, 4),
                       finds_80pct_adr=round(2.8 * se, 4), power_at_discovery_mean=round(float(norm.cdf(dm['mean'] / se - 1.645)), 2), power_at_weaker_discovery_half=round(float(norm.cdf(min(dm['halves']) / se - 1.645)), 2),
                       adr_median_pts=round(float(T.adr.median()), 1), cost_adr_at_median=round(float(sp['cost'] / sp['usd'] / T.adr.median()), 4), discovery_mean_adr=dm['mean'])
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run: the confirm years are spent once'
    sp = stage_ab.spec('GC'); assert sp['usd'] == 10 and abs(sp['cost'] - 3.6) < 1e-9, 'not the ONE MICRO gold spec (10 dollars a point, 3.60 round trip): nothing logged, nothing read'
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow=f'{C_REP.date()}..{C1.date()} GC 1-minute bars (gold CONFIRM years reserved by row 497, read once); nothing later', kind='EXPLORE', tests=2,
                            script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref='gold clock confirm 20261214',
                            label='Row 513: gold clock effects on the reserved confirm years: the slip before the 10:30 London auction and the give-back after the 13:30 New York settlement, signs fixed by row 497; 2 counted tests, Holm 0.10, one-sided'))],
                           cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]
        lid = json.loads(r.stdout.strip().splitlines()[-1])['id']; assert lid is not None, 'look not logged (the ref exists already): nothing read'; open(mk, 'w').write(str(lid))
    d = load(); res = measure(d, G.adr20(d), sp); res = dict(look=int(open(mk).read().strip()), **res)
    json.dump(res, open(rp, 'w'), indent=1, default=str)  # saved BEFORE judging: from this line the years are spent and no later error can cause a second read
    res = dict(verdicts=judge(res), **res); json.dump(res, open(rp, 'w'), indent=1, default=str); print(json.dumps(res, indent=1, default=str))


def planted(seed, slip=0.0, rev=0.0):
    """Row 497's synthetic gold plus a planted slip before 10:30 London (points per minute over the last 30) and a planted reversal after 13:30 New York."""
    rng = np.random.default_rng(seed); days = pd.bdate_range('2011-01-03', '2012-12-31'); rows = []; px = 1500.0
    for dy in days:
        idx = pd.date_range(dy.tz_localize('America/New_York') - pd.Timedelta(hours=6), periods=1380, freq='min').tz_convert('UTC'); step = rng.normal(0, 0.25, 1380)
        a = int(((dy.tz_localize('Europe/London') + pd.Timedelta(hours=10, minutes=30)).tz_convert('UTC') - idx[0]).total_seconds() // 60); step[a - 30:a] -= slip
        s = int(((dy.tz_localize('America/New_York') + pd.Timedelta(hours=13, minutes=30)).tz_convert('UTC') - idx[0]).total_seconds() // 60); step[s:s + 15] -= rev * step[s - 15:s]
        c = px + np.cumsum(step); px = c[-1]; rows.append(pd.DataFrame({'high': c + 0.1, 'low': c - 0.1, 'close': c, 'trade_date': dy.tz_localize(None), 'contract': 'X'}, index=idx))
    d = pd.concat(rows); d.index = d.index.as_unit('ms'); d.index.name = 'ts_utc'; d['trade_date'] = d.trade_date.astype('datetime64[us]'); return d


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    sp = dict(usd=10.0, cost=3.6); keep = (G.D0, G.D_REP, G.D1); half = pd.Timestamp('2012-01-01')
    set_window(); chk('window points at the confirm years only', (G.D0, G.D_REP, G.D1) == (C0, C_REP, C1) and C1 == pd.Timestamp('2025-05-16') and C_REP == pd.Timestamp('2019-01-01'))
    G.D_REP = pd.Timestamp('2011-02-01')
    d0 = planted(3); A0 = G.adr20(d0); Ta = G.table(d0, A0, *ALL['london_am_1030']); Ts = G.table(d0, A0, *ALL['comex_settle_1330']); xa, pa = per_day(Ta); xs, ps = per_day(Ts)
    chk('nothing planted: neither counted series shows an effect (|t| < 3)', abs(stats(xa['slip30'], half)['t']) < 3 and abs(stats(xs['giveback15'], half)['t']) < 3)
    d1 = planted(3, slip=0.02, rev=0.3); A1 = G.adr20(d1); Ta1 = G.table(d1, A1, *ALL['london_am_1030']); Ts1 = G.table(d1, A1, *ALL['comex_settle_1330']); xa1, pa1 = per_day(Ta1); xs1, ps1 = per_day(Ts1)
    sa, ss = stats(xa1['slip30'], half), stats(xs1['giveback15'], half)
    chk('planted slip before 10:30 London is found with the POSITIVE sign (t > 5, p small)', sa['t'] > 5 and sa['p_one'] <= 0.01 and sa['mean'] > 0)
    chk('planted give-back after 13:30 New York is found with the POSITIVE sign (t > 5)', ss['t'] > 5 and ss['p_one'] <= 0.01 and ss['mean'] > 0)
    d2 = planted(3, slip=-0.02); xa2 = per_day(G.table(d2, G.adr20(d2), *ALL['london_am_1030']))[0]
    chk('a planted RISE before the auction gives a one-sided p near 1 (wrong sign is not counted as a find)', stats(xa2['slip30'], half)['p_one'] > 0.95)
    i = 200; dy = Ta1.index[i]; chk('slip30 = -(price at the clock - price 30 minutes earlier) / ADR20', abs(xa1['slip30'].iloc[i] + (Ta1[0].iloc[i] - Ta1[-30].iloc[i]) / Ta1.adr.iloc[i]) < 1e-12)
    j = 200; pre, post = Ts1[0].iloc[j] - Ts1[-15].iloc[j], Ts1[15].iloc[j] - Ts1[0].iloc[j]
    chk('giveback15 = the next 15 minutes taken against the last 15', abs(xs1['giveback15'].loc[Ts1.index[j]] - (-np.sign(pre) * post / Ts1.adr.iloc[j])) < 1e-12)
    for nm, T, x, key in (('slip', Ta1, xa1['slip30'], 'slip30'), ('give-back', Ts1, xs1['giveback15'], 'giveback15')):
        clock = 'london_am_1030' if key == 'slip30' else 'comex_settle_1330'; x2 = second_route(d1, A1, *ALL[clock], key); x1 = x.dropna()
        chk(f'second route equals the first, day by day ({nm})', x1.index.equals(x2.index) and np.allclose(x1.to_numpy(float), x2.to_numpy(float), atol=1e-12, rtol=0))
    gap = d1.drop(d1.index[(d1.index >= d1.index[0] + pd.Timedelta(days=60)) & (d1.index < d1.index[0] + pd.Timedelta(days=60, hours=20))]); Ag = G.adr20(gap)
    xg1 = per_day(G.table(gap, Ag, *ALL['london_am_1030']))[0]['slip30'].dropna(); xg2 = second_route(gap, Ag, *ALL['london_am_1030'], 'slip30')
    chk('second route drops the same days as the first when bars are missing', xg1.index.equals(xg2.index) and len(xg1) < len(xa1['slip30'].dropna()))
    m = money(pa1['slip30'], Ta1.adr, sp); chk('dollars after cost = points x 10 - 3.60', abs(m['usd_after'] - (m['pts_mean'] * 10 - 3.6)) < 1e-9 and sum(v['n'] for v in m['by_range_third'].values()) == m['n'])
    pc = paired(xs1['giveback15'], per_day(G.table(d1, A1, *ALL['ctl_ny_1145']))[0]['giveback15']); chk('planted give-back is beyond the control clock (paired p small)', pc['p_one'] <= 0.01 and pc['diff'] > 0)
    st = stats(xa1['slip30'], half); chk('halves split at the half date and add up', sum(st['n_halves']) == st['n'] and all(v > 0 for v in st['halves']))
    sx1, _ = skip_one(d1, Ts1, *ALL['comex_settle_1330']); chk('planted give-back survives without the shared clock print (skip-one t > 5)', stats(sx1, half)['t'] > 5)
    rng = np.random.default_rng(9); dn = planted(3); A_n = G.adr20(dn); Tn = G.table(dn, A_n, *ALL['comex_settle_1330']); Tn2 = Tn.copy(); Tn2[0] = Tn2[0] + rng.normal(0, 1.0, len(Tn2))  # noise on the clock print only; sd 1.0 against a 15-minute move of ~0.97 gives an expected t near 9 on 500 days (0.6 gave ~4.9, under the bar by construction)
    xn = per_day(Tn2)[0]['giveback15']; sn = (-np.sign(Tn2[0] - Tn2[-15]) * (Tn2[15] - px_at(dn, Tn2.index, *ALL['comex_settle_1330'], 1)) / Tn2.adr)
    chk('noise on the clock print alone fakes a give-back in the shared-print version (t > 5) and NOT in the skip-one version (|t| < 3)', stats(xn, half)['t'] > 5 and abs(stats(sn, half)['t']) < 3)
    chk('px_at(+15) equals the table price at +15', np.allclose(px_at(d1, Ts1.index, *ALL['comex_settle_1330'], 15).to_numpy(float), Ts1[15].to_numpy(float), atol=1e-12, rtol=0))
    third = dict(low=dict(share=0.001), mid=dict(share=0.002), high=dict(share=0.003)); skm = dict(usd_after=0.2, by_range_third=dict(high=dict(share=0.0011)))
    T1, T2 = 'T1_am_slip30', 'T2_settle_giveback15'
    fake = dict(tests={T1: dict(p_one=0.01, mean=0.005, halves=[0.004, 0.006], second_route=dict(same_days_and_values=True), vs_control=dict(p_one=0.02), money=dict(usd_after=-1.0, by_range_third=third)),
                       T2: dict(p_one=0.08, mean=0.003, halves=[0.004, -0.001], second_route=dict(same_days_and_values=True), vs_control=dict(p_one=0.5), money=dict(usd_after=0.5, by_range_third=third),
                                skip_one=dict(mean=0.002, p_one=0.04, vs_control=dict(p_one=0.03), money=skm))})
    jv = judge(fake); chk('reading rule: Holm pass + both halves = PERSISTS; one half wrong = NOT CONFIRMED', jv[T1]['verdict'] == 'PERSISTS' and jv[T2]['verdict'] == 'NOT CONFIRMED' and abs(jv[T1]['holm_p'] - 0.02) < 1e-12)
    chk('today arithmetic reads the 13:31 version for T2 and the plain one for T1', jv[T2]['tradeable_high_third_share'] == 0.0011 and jv[T1]['tradeable_high_third_share'] == 0.003
        and jv[T2]['pays_at_own_range_tradeable'] is True and jv[T1]['pays_at_own_range_tradeable'] is False)
    fake['tests'][T2]['halves'] = [0.004, 0.001]; fake['tests'][T1]['p_one'] = 0.2
    jv = judge(fake); chk('reading rule: raw p <= 0.10 but Holm above = LEAN; not beyond the control = not a clock effect', jv[T2]['verdict'] == 'LEAN' and jv[T1]['verdict'] == 'NOT CONFIRMED' and jv[T2]['clock_effect'] is False)
    fake['tests'][T2]['vs_control'] = dict(p_one=0.02); fake['tests'][T2]['skip_one']['vs_control'] = dict(p_one=0.5)
    jv = judge(fake); chk('reading rule: T2 beyond the control in the plain version only is NOT a clock effect', jv[T2]['verdict'] == 'LEAN' and jv[T2]['clock_effect'] is False)
    fake['tests'][T2]['skip_one']['vs_control'] = dict(p_one=0.03)
    jv = judge(fake); chk('reading rule: T2 beyond the control in both versions IS a clock effect', jv[T2]['verdict'] == 'LEAN' and jv[T2]['clock_effect'] is True)
    fake['tests'][T2]['skip_one'] = dict(mean=0.002, p_one=0.30, vs_control=dict(p_one=0.03), money=skm)
    jv = judge(fake); chk('reading rule: T2 that fails the skip-one guard is NOT CONFIRMED (only in the clock print)', jv[T2]['verdict'].startswith('NOT CONFIRMED') and jv[T2]['skip_guard'] is False and jv[T2]['clock_effect'] is False)
    fake['tests'][T1]['second_route'] = dict(same_days_and_values=False)
    jv = judge(fake); chk('a second-route disagreement gives NO VERDICT for that test without raising', jv[T1]['verdict'].startswith('NO VERDICT') and jv[T1]['clock_effect'] is False and T2 in jv)
    tzc, hc, mc = ALL['comex_settle_1330']; dayk = Ts1.index[150]; inst = (pd.Timestamp(dayk).tz_localize(tzc) + pd.Timedelta(hours=hc, minutes=mc)).tz_convert('UTC')
    bar0 = float(d1.close[d1.index.tz_convert('UTC') == inst].iloc[0]); barm1 = float(d1.close[d1.index.tz_convert('UTC') == inst - pd.Timedelta(minutes=1)].iloc[0])
    chk('bar stamps: the price AT the clock is the close of the bar that STARTS one minute before it, and px_at(+1) is the close of the bar that starts at the clock',
        abs(Ts1[0].loc[dayk] - barm1) < 1e-12 and abs(px_at(d1, Ts1.index, tzc, hc, mc, 1).loc[dayk] - bar0) < 1e-12 and abs(bar0 - barm1) > 1e-9)
    spr = stage_ab.spec('GC'); chk('the real contract spec is ONE MICRO gold: 10 dollars a point, 3.60 a round trip', spr['usd'] == 10 and abs(spr['cost'] - 3.6) < 1e-9)
    G.D0, G.D_REP, G.D1 = keep; print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'counts': counts, 'run': run}[sys.argv[1]]()
