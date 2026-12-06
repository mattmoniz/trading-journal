"""Row 333: the signal bench, batch 3 (prereg docs/SIGNAL_BENCH_B3_PREREG_20261206.md; family signal_bench_b3_20261206).
The user's own ideas (2026-12-05 about 23:12: "Weather and major news events? First day of spring?"): among the break trades the plain rule takes, do 15 inputs
about DAYLIGHT AND SEASONS, HOLIDAYS, THE 08:30 NEWS FOOTPRINT and NEW YORK WEATHER sort the better trades from the worse ones?  NQ + ES + RTY, 2016-09-09..2025-05-16.
Batch 2's method unchanged (signal_bench_b2: side, market and the picker's 31 inputs out first; HIGH / LOW split inside market-and-side cells). One-day-a-year
dates (the first day of spring, the Monday after a clock change) are read directly, never through the model.
No bar after 2025-05-16, none of 2010-2016.   Stages: selftest | feat (builds the inputs; no statistic on outcomes) | run (refuses a second run)
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/signal_bench_b3.py <stage>"""
import os
import sys

import numpy as np
import pandas as pd
from pandas.tseries.holiday import (AbstractHolidayCalendar, GoodFriday, Holiday, USLaborDay, USMartinLutherKingJr, USMemorialDay, USPresidentsDay, USThanksgivingDay,
                                    nearest_workday, sunday_to_monday)

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import opening_half_hour_sealed as S  # noqa: E402
import opening_half_hour_vault as V  # noqa: E402
import signal_bench as SB  # noqa: E402
import signal_bench_b2 as B2  # noqa: E402
import stacked_score as SS  # noqa: E402

FAMILY = CLAIM = 'signal_bench_b3_20261206'; PREREG = 'docs/SIGNAL_BENCH_B3_PREREG_20261206.md'; SCRIPT = 'scripts/edge_plan/signal_bench_b3.py'
OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'signal_bench_b3'); TABLE = os.path.join(OUT, 'pooled.parquet'); OLD, ROOTS, ALPHA = SB.OLD, SB.ROOTS, 0.05
WEATHER = os.path.join(V.ROOT, 'scripts', 'quant', 'data', 'nyc_weather_usw00094728_20160601_20250516.csv')
LAT, WET_IN, S0830, SEASONS = 40.71, 0.10, 870, ((3, 20), (6, 21), (9, 22), (12, 21))
FAM = {'daylight and seasons': ['daylen', 'lengthening', 'daylenS', 'lengtheningS', 'season_wk'], 'holidays': ['pre_hol', 'post_hol', 'pre_holS', 'post_holS'],
       'the 08:30 news footprint': ['news_spike', 'news_moveS'], 'New York weather': ['rain', 'rainS', 'temp_dev', 'temp_devS']}
NEW = [c for v in FAM.values() for c in v]
assert len(NEW) == 15 and not set(NEW) & set(OLD) and not set(NEW) & set(SB.NEW) and not set(NEW) & set(B2.NEW)


class Nyse(AbstractHolidayCalendar):
    """The exchange's regular full-day holidays (one-off closures are not listed)."""
    rules = [Holiday('NewYear', month=1, day=1, observance=sunday_to_monday), USMartinLutherKingJr, USPresidentsDay, GoodFriday, USMemorialDay,
             Holiday('Juneteenth', month=6, day=19, start_date='2022-06-19', observance=nearest_workday), Holiday('July4', month=7, day=4, observance=nearest_workday),
             USLaborDay, USThanksgivingDay, Holiday('Christmas', month=12, day=25, observance=nearest_workday)]


def look(name, tests, label, notes):
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, f'look_{name}.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow='2016-09-09..2025-05-16 NQ + ES + RTY 1-min bars (explore history; no bar after 2025-05-16, none of 2010-2016)', kind='EXPLORE',
                                                tests=tests, label=label, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_{name}', notes=notes))) + '\n')
    print('look', open(mk).read().strip(), flush=True); return open(mk).read().strip()


# ---------------------------------------------------------------- the day-level inputs (from the session date alone)
def day_length(dates):
    """Hours of daylight at New York's latitude (sun's declination by the usual cosine rule; no refraction)."""
    n = pd.DatetimeIndex(dates).dayofyear.to_numpy(float); decl = np.radians(-23.44) * np.cos(2 * np.pi * (n + 10) / 365.0)
    return 24.0 / np.pi * np.arccos(np.clip(-np.tan(np.radians(LAT)) * np.tan(decl), -1, 1))


def season_starts(days):
    """Per year and season: the first session on or after 20 March, 21 June, 22 September, 21 December. Returns the positions in `days`."""
    days = pd.DatetimeIndex(days); out = {}
    for y in range(days.year.min(), days.year.max() + 1):
        for k, (m, d) in enumerate(SEASONS):
            p = int(days.searchsorted(pd.Timestamp(year=y, month=m, day=d)))
            if p < len(days) and (days[p] - pd.Timestamp(year=y, month=m, day=d)).days <= 5:
                out[(y, k)] = p
    return out


def clock_change_mondays(years):
    """The Mondays after the US clock changes (second Sunday of March, first Sunday of November)."""
    out = []
    for y in years:
        mar = pd.date_range(f'{y}-03-01', f'{y}-03-31'); nov = pd.date_range(f'{y}-11-01', f'{y}-11-30')
        out += [mar[mar.weekday == 6][1] + pd.Timedelta(days=1), nov[nov.weekday == 6][0] + pd.Timedelta(days=1)]
    return pd.DatetimeIndex(out)


def day_table(days):
    """One row per session date: the day-level inputs before they are turned to a side, and the one-day-a-year flags for the direct readings."""
    days = pd.DatetimeIndex(np.sort(pd.DatetimeIndex(days).unique())); T = pd.DataFrame(index=days); dl = day_length(days); T['daylen'] = dl - 12.0
    T['lengthening'] = (day_length(days) > day_length(days - pd.Timedelta(days=1))).astype(float); st = season_starts(days); pos = np.arange(len(days)); near = np.zeros(len(days), bool)
    for p in st.values():
        near |= np.abs(pos - p) <= 2
    T['season_wk'] = near.astype(float); T['spring_day'] = 0.0; T['season_day'] = 0.0
    for (y, k), p in st.items():
        T.iloc[p, T.columns.get_loc('season_day')] = 1.0
        if k == 0:
            T.iloc[p, T.columns.get_loc('spring_day')] = 1.0
    hol = set(Nyse().holidays(days.min() - pd.Timedelta(days=10), days.max() + pd.Timedelta(days=10))); bd = pd.offsets.BDay(1)
    T['pre_hol'] = np.array([float((d + bd) in hol) for d in days]); T['post_hol'] = np.array([float((d - bd) in hol) for d in days]); T['is_hol'] = np.array([float(d in hol) for d in days])
    T['clock_mon'] = days.isin(clock_change_mondays(range(days.year.min(), days.year.max() + 1))).astype(float)
    W = pd.read_csv(WEATHER, parse_dates=['DATE']).set_index('DATE').sort_index(); W = W[~W.index.duplicated()]; full = W.reindex(pd.date_range(W.index.min(), W.index.max()))
    wet = ((full.PRCP >= WET_IN) | (full.SNOW > 0)).astype(float).where(full.PRCP.notna()); dev = (full.TMAX - full.TMAX.shift(1).rolling(30, min_periods=20).mean()) / 10.0
    T['rain'] = wet.reindex(days).to_numpy(); T['temp_dev'] = dev.reindex(days).to_numpy(); return T


def news_inputs(D, Tr):
    """The 08:30-08:34 bars of the trade's own market: their volume ranked among the same five minutes of the prior 60 sessions (minus one half), and their price move
    in ADR units turned to the trade's side. Both are an hour old when the first break trade can happen."""
    i = D['days'].get_indexer(pd.DatetimeIndex(Tr.trade_date)); assert (i >= 0).all(); t = (Tr.m.to_numpy(int) - 1080) % 1440 + 1; side = Tr.side.to_numpy(float)
    spike = SS.prior_rank(D, lambda j, b: D['cV'][j, S0830 + 5] - D['cV'][j, S0830], i, t) - 0.5
    return spike, (D['C'][i, S0830 + 4] - D['C'][i, S0830 - 1]) / D['adr'][i] * side


def attach(P, DT, news):
    """P = the trade table; DT = day_table; news = dict root -> (spike, move) aligned with P's rows of that root."""
    side = P.side.to_numpy(float); G = DT.reindex(pd.DatetimeIndex(P.trade_date)).reset_index(drop=True); F = {}
    for c in ('daylen', 'lengthening', 'pre_hol', 'post_hol', 'rain', 'temp_dev'):
        F[c] = G[c].to_numpy(float); F[c + 'S'] = F[c] * side
    F['season_wk'] = G.season_wk.to_numpy(float); F['news_spike'] = np.full(len(P), np.nan); F['news_moveS'] = np.full(len(P), np.nan)
    for root, (sp, mv) in news.items():
        m = (P.root == root).to_numpy(); F['news_spike'][m] = sp; F['news_moveS'][m] = mv
    X = pd.DataFrame(F)[NEW]
    for c in ('spring_day', 'season_day', 'clock_mon', 'is_hol'):
        X[c] = G[c].to_numpy(float)
    return X


# ---------------------------------------------------------------- stages
def feat():
    look('build', 0, 'Row 333 build: the 15 batch-3 inputs attached to the NQ / ES / RTY break-trade table; no statistic on outcomes computed or printed', {'stage': 'feat'})
    P = pd.read_parquet(B2.TABLE); N, E = SS.tables(); DD = {'NQ': N, 'ES': E, 'RTY': SS.link(SS.load('RTY'), E)}; DT = day_table(P.trade_date)
    news = {r: news_inputs(DD[r], P[P.root == r].reset_index(drop=True)) for r in ROOTS}; X = attach(P, DT, news); P = pd.concat([P, X], axis=1); os.makedirs(OUT, exist_ok=True); P.to_parquet(TABLE); R = P[P.rule]
    print(f'pooled {len(P)} trades, rule-true {len(R)}; sessions {len(DT)}', flush=True)
    print('input: share with a reading / mean / sd (rule-true trades)'); [print(f'  {c:12s} {np.isfinite(R[c]).mean():.3f}  {np.nanmean(R[c]):+.3f}  {np.nanstd(R[c]):.3f}') for c in NEW]
    print(f"hours of daylight: {DT.daylen.min() + 12:.2f} to {DT.daylen.max() + 12:.2f}; sessions: season starts {int(DT.season_day.sum())} (spring {int(DT.spring_day.sum())}), within two sessions of one {int(DT.season_wk.sum())}, "
          f"before a holiday {int(DT.pre_hol.sum())}, after one {int(DT.post_hol.sum())}, ON a holiday date {int(DT.is_hol.sum())}, Mondays after a clock change {int(DT.clock_mon.sum())}, wet days {int(np.nansum(DT.rain))} of {int(DT.rain.notna().sum())}", flush=True)
    print('rule-true trades on: ' + ', '.join(f'{k} {int((R[c] > 0).sum())}' for k, c in (('first day of spring', 'spring_day'), ('season starts', 'season_day'), ('clock-change Mondays', 'clock_mon'), ('holiday dates', 'is_hol'), ('the session before a holiday', 'pre_hol'), ('the session after', 'post_hol'), ('wet days', 'rain'))), flush=True)
    rng = np.random.default_rng(333_001); worst = 0.0
    for q in ROOTS:
        for k in ('O', 'H', 'L', 'C', 'V', 'AV', 'BV', 'cV'):
            DD[q][k] = np.array(DD[q][k])
    for root in ROOTS:
        Tm = P[P.root == root].reset_index(drop=True); D = DD[root]
        for a in rng.choice(len(Tm), 40, replace=False):
            sub = Tm.iloc[[a]].reset_index(drop=True); t = int((sub.m.iloc[0] - 1080) % 1440 + 1); j = int(D['days'].get_indexer(pd.DatetimeIndex(sub.trade_date))[0]); sv = {k: D[k][j].copy() for k in ('O', 'H', 'L', 'C', 'V', 'AV', 'BV', 'cV')}
            for k in ('O', 'H', 'L', 'C', 'V', 'AV', 'BV'):
                D[k][j, t:] = 9e9
            D['cV'][j, t + 1:] = 9e9; sp, mv = news_inputs(D, sub); w = sub[['news_spike', 'news_moveS']].to_numpy(float)[0]; g = np.array([sp[0], mv[0]]); assert (np.isnan(g) == np.isnan(w)).all(); worst = max(worst, float(np.nanmax(np.abs(g - w))) if np.isfinite(g).any() else 0.0)
            for k in sv:
                D[k][j] = sv[k]
    print(f'wrecked-bars check (the entry bar and every later bar of the session set to 9e9, 120 trades): largest change in a news input {worst:.2e} -> {"OK" if worst < 1e-9 else "FAIL"}', flush=True)
    open(os.path.join(OUT, 'feat.json'), 'w').write(SS.jd(dict(n=int(len(P)), rule_true=int(len(R)), wrecked_max=worst)))


def load_rule():
    P = pd.read_parquet(TABLE); R = P[P.rule].reset_index(drop=True); return P, R, R[NEW].to_numpy(float), SB.controls(R), R[OLD].to_numpy(float), R.y.to_numpy(float), pd.to_datetime(R.trade_date.to_numpy()), B2.cells(R)


def direct(R, y, d, mask, tag):
    """A flag read directly on every rule-true trade: flagged against the rest, days resampled whole; and NQ alone."""
    mask = np.asarray(mask, bool); nq = (R.root == 'NQ').to_numpy(); late = np.asarray(d >= pd.Timestamp(SS.LATE)); g = SB.gap(y, mask, d) if mask.sum() >= 5 else dict(diff_usd=float('nan'), ci90=[float('nan')] * 2, p_one=float('nan'))
    r = dict(n=int(mask.sum()), sessions=int(pd.DatetimeIndex(d[mask]).nunique()), usd=SS.usd(y[mask]), rest=SS.usd(y[~mask]), gap=g['diff_usd'], ci90=g['ci90'], n_nq=int((mask & nq).sum()), usd_nq=SS.usd(y[mask & nq]), rest_nq=SS.usd(y[~mask & nq]), late=SS.usd(y[mask & late]), n_late=int((mask & late).sum()))
    print(f"   {tag}: {r['usd']:+.1f} a trade (n {r['n']}, {r['sessions']} sessions) vs {r['rest']:+.1f} the rest; gap {r['gap']:+.1f} [{r['ci90'][0]:+.1f}, {r['ci90'][1]:+.1f}]; NQ alone {r['usd_nq']:+.1f} (n {r['n_nq']}) vs {r['rest_nq']:+.1f}; 2023-25 {r['late']:+.1f} (n {r['n_late']})", flush=True)
    return r


def run():
    rp = os.path.join(OUT, 'result.json')
    if os.path.exists(rp):
        sys.exit('refused: stage run is done (' + rp + ')')
    lk = look('run', 1, 'Row 333 the test: among rule-true NQ / ES / RTY break trades, a walk-forward ridge on the 15 batch-3 inputs (daylight and seasons, holidays, the 08:30 news footprint, New York weather; batch 2\'s controls and split): gap HIGH - LOW above zero, one-sided 0.05; groups, direct readings of the dated flags, weights, placebo described', {'stage': 'run'})
    P, R, Xn, C, Z, y, d, cell = load_rule(); res = dict(look=lk); W = B2.walk(Xn, C, Z, y, d, cell); r = B2.report(R, y, W, cell, 'THE TEST, all 15 inputs'); res['test'] = r
    r['label'] = 'ADDS TO THE RULE' if (r['diff_usd'] > 0 and r['p_one'] <= ALPHA) else ('LEANS' if r['diff_usd'] > 0 else 'NOT SHOWN'); print('VERDICT:', r['label'], flush=True)
    print(f"   by market (gap, n): " + '; '.join(f'{k} {v[0]:+.1f} ({v[1]})' for k, v in r['by_market'].items()) + f" | inside longs {r['by_side']['long']:+.1f}, inside shorts {r['by_side']['short']:+.1f}", flush=True)
    print('   by year: ' + '; '.join(f'{k} {v:+.0f}' for k, v in r['by_year'].items()), flush=True); res['families'] = {}
    for name, cols in FAM.items():
        j = [NEW.index(c) for c in cols]; a = B2.report(R, y, B2.walk(Xn[:, j], C, Z, y, d, cell), cell, f'   alone: {name} ({len(cols)})'); k = [n for n in range(len(NEW)) if n not in j]; Wk = B2.walk(Xn[:, k], C, Z, y, d, cell)
        a['batch_without_usd'] = SB.plain(y[Wk['oos']], Wk['H'][Wk['oos']]); res['families'][name] = a; print(f"      the batch without it: gap {a['batch_without_usd']:+.1f}", flush=True)
    B = np.array([f['beta'] for f in W['folds']]); last = B[-1]; res['weights'] = {c: dict(last=float(last[n]), same_sign=float((np.sign(B[:, n]) == np.sign(last[n])).mean())) for n, c in enumerate(NEW)}; res['lams'] = [f['lam'] for f in W['folds']]
    print('   weights of the last model (per standard deviation, dollars; share of the blocks with the same sign): ' + ', '.join(f"{c} {2 * SS.ADR_NOW * w['last']:+.1f} ({w['same_sign']:.0%})" for c, w in sorted(res['weights'].items(), key=lambda kv: -abs(kv[1]['last']))), flush=True)
    print('   penalties by block:', res['lams'], flush=True); print('direct readings (every rule-true trade; flagged against the rest):', flush=True); side = R.side.to_numpy(float); res['direct'] = {}
    for tag, m in (('the first day of spring', R.spring_day > 0), ('the four season starts', R.season_day > 0), ('within two sessions of a season start', R.season_wk > 0), ('the Monday after a clock change', R.clock_mon > 0),
                   ('a holiday date itself', R.is_hol > 0), ('the session before a holiday', R.pre_hol > 0), ('the session after a holiday', R.post_hol > 0), ('wet days in New York', R.rain > 0),
                   ('longs on dry days and shorts on wet days', ((R.rain == 0) & (side > 0)) | ((R.rain > 0) & (side < 0))), ('days are lengthening', R.lengthening > 0), ('longs while days lengthen, shorts while they shorten', ((R.lengthening > 0) & (side > 0)) | ((R.lengthening == 0) & (side < 0))),
                   ('the 08:30 volume in the top tenth of the last 60 sessions', R.news_spike >= 0.4), ('the trade goes with the 08:30 move', R.news_moveS > 0),
                   ('top-tenth 08:30 volume AND the trade goes with that move', (R.news_spike >= 0.4) & (R.news_moveS > 0)), ('top-tenth 08:30 volume AND the trade goes against that move', (R.news_spike >= 0.4) & (R.news_moveS < 0))):
        res['direct'][tag] = direct(R, y, d, np.asarray(m), tag)
    rng = np.random.default_rng(333_003); pl = []
    for _ in range(20):
        ys = y.copy()
        for k in ROOTS:
            m = np.flatnonzero((R.root == k).to_numpy()); ys[m] = np.roll(y[m], int(rng.integers(250, len(m) - 250)))
        Wp = B2.walk(Xn, C, Z, ys, d, cell); pl.append(SB.plain(ys[Wp['oos']], Wp['H'][Wp['oos']]))
    res['placebo'] = dict(mean=float(np.mean(pl)), sd=float(np.std(pl)), max=float(np.max(pl)), n_at_or_above=int(sum(v >= r['diff_usd'] for v in pl)))
    print(f"   placebo (outcomes shifted within each market, 20 runs): mean gap {np.mean(pl):+.1f}, sd {np.std(pl):.1f}, largest {np.max(pl):+.1f}; at or above the real gap: {res['placebo']['n_at_or_above']} of 20", flush=True)
    pd.DataFrame(dict(root=R.root, trade_date=R.trade_date, ns=R.ns, cell=R.cell, f=W['F'], high=W['H'], oos=W['oos'])).to_parquet(os.path.join(OUT, 'forecast.parquet')); open(rp, 'w').write(SS.jd(res))


def selftest():
    ok = []; dl = day_length(pd.DatetimeIndex(['2024-06-21', '2024-12-21', '2024-03-20'])); ok.append(('hours of daylight: about 14.9 in June, 9.1 in December, 12 in March', bool(abs(dl[0] - 14.9) < 0.15 and abs(dl[1] - 9.1) < 0.15 and abs(dl[2] - 12) < 0.25)))
    days = pd.bdate_range('2024-01-02', '2024-12-31'); hol = Nyse().holidays('2024-01-01', '2024-12-31'); days = days[~days.isin(hol)]
    if not os.path.exists(WEATHER):
        print('FAIL the weather file is missing'); sys.exit(1)
    T = day_table(days); f = lambda d, c: float(T.loc[pd.Timestamp(d), c])   # noqa: E731
    ok.append(('holidays: 3 July and the day before Good Friday are before one, 5 July after one, 10 holidays in 2024', bool(f('2024-07-03', 'pre_hol') == 1 and f('2024-03-28', 'pre_hol') == 1 and f('2024-07-05', 'post_hol') == 1 and f('2024-07-08', 'post_hol') == 0 and len(hol) == 10)))
    ok.append(('seasons: 20 March is the first day of spring, 22 March is within two sessions, 27 March is not; four starts a year', bool(f('2024-03-20', 'spring_day') == 1 and f('2024-03-22', 'season_wk') == 1 and f('2024-03-27', 'season_wk') == 0 and T.season_day.sum() == 4)))
    ok.append(('days lengthen in February and shorten in September; clock-change Mondays are 11 March and 4 November', bool(f('2024-02-15', 'lengthening') == 1 and f('2024-09-16', 'lengthening') == 0 and f('2024-03-11', 'clock_mon') == 1 and f('2024-11-04', 'clock_mon') == 1 and T.clock_mon.sum() == 2)))
    W = pd.read_csv(WEATHER, parse_dates=['DATE']).set_index('DATE'); d0 = pd.Timestamp('2024-06-26'); want = float((W.PRCP[d0] >= WET_IN) or (W.SNOW[d0] > 0)); dev = (W.TMAX[d0] - W.TMAX[d0 - pd.Timedelta(days=30):d0 - pd.Timedelta(days=1)].mean()) / 10
    ok.append(('weather: the wet flag and the temperature against its last 30 days match a hand count', bool(f(d0, 'rain') == want and abs(f(d0, 'temp_dev') - dev) < 1e-9)))
    dd = pd.DatetimeIndex(pd.bdate_range('2024-01-02', periods=80)); n = len(dd); D = dict(days=dd, adr=np.full(n, 100.0), valid=np.ones(n, bool), C=np.full((n, SS.NS), 100.0), cV=np.zeros((n, SS.NS + 1)))
    vol = np.ones((n, SS.NS)); vol[:, S0830:S0830 + 5] = np.arange(1, n + 1)[:, None]; D['cV'] = np.c_[np.zeros((n, 1)), np.cumsum(vol, axis=1)]; D['C'][70, S0830:] = 103.0
    sp, mv = news_inputs(D, pd.DataFrame(dict(trade_date=[dd[70]], m=[600], side=[-1.0]))); ok.append(('news footprint: the busiest 08:30 of the last 60 ranks at the top, and a 3-point jump against a short reads -0.03', bool(abs(sp[0] - 0.5) < 1e-12 and abs(mv[0] + 0.03) < 1e-12)))
    for name, v in ok:
        print(('PASS ' if v else 'FAIL ') + name)
    print(f'selftest {sum(bool(v) for _, v in ok)} of {len(ok)}'); sys.exit(0 if all(v for _, v in ok) else 1)


if __name__ == '__main__':
    {'feat': feat, 'run': run, 'selftest': selftest}[sys.argv[1]]()
