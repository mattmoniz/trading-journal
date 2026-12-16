"""Does the dealer-gamma regime (SqueezeMetrics daily GEX, prior close) decide whether an NYSE TICK extreme carries on (GEX < 0) or fades (GEX > 0)?
Prereg docs/TICK_GAMMA_REGIME_PREREG_20261215.md, register row 577.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/tick_gamma_regime.py <selftest|run>"""
import json, os, subprocess, sys
import numpy as np, pandas as pd
from scipy import stats
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
for p in ('scripts/gold_crude', 'scripts/quant', 'scripts/edge_plan'): sys.path.insert(0, os.path.join(ROOT, p))
import gold_clock_times as G  # noqa: E402
import nq_release_acceptance as NA  # noqa: E402  (load, ET)

FAMILY = CLAIM = 'tick_gamma_regime_20261215'
PREREG, SCRIPT = 'docs/TICK_GAMMA_REGIME_PREREG_20261215.md', 'scripts/edge_plan/tick_gamma_regime.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'tick_gamma_regime'); os.makedirs(OUT, exist_ok=True)
WIN = {'D': ('2016-04-05', '2020-12-31'), 'C': ('2021-01-01', '2025-05-16')}
GEX_CSV = os.path.join(ROOT, 'scratch/downloads/squeeze_dix_20261215/DIX.csv')
USD_PT, COST, HOLD = 2.0, 2.0, 30


def gex_prior():
    g = pd.read_csv(GEX_CSV); g['date'] = pd.to_datetime(g.date); g = g.dropna(subset=['gex']).sort_values('date')
    return g.set_index('date').gex


def gex_for(days, gs):
    idx = gs.index.searchsorted(pd.DatetimeIndex(days), side='left') - 1   # last date strictly BEFORE the session (causal)
    return pd.Series(np.where(idx >= 0, gs.to_numpy()[np.clip(idx, 0, None)], np.nan), index=pd.DatetimeIndex(days))


def tick_events(tk):
    """First TICK extreme per side per session, 10:00-14:59, thresholds from the prior 20 sessions' RTH minutes."""
    tk = tk[(tk.clock >= 570) & (tk.clock < 960)]
    days = sorted(tk.trade_date.unique()); by = {d: g for d, g in tk.groupby('trade_date')}; ev = []
    for i, d in enumerate(days):
        if i < 20: continue
        prior = [by[x] for x in days[i - 20:i]]
        U = np.percentile(np.concatenate([p.high.to_numpy() for p in prior]), 97.5); L = np.percentile(np.concatenate([p.low.to_numpy() for p in prior]), 2.5)
        g = by[d]; w = g[(g.clock >= 600) & (g.clock < 900)]
        for side, hit in ((1, w.high >= U), (-1, w.low <= L)):
            if hit.any():
                r = w[hit].iloc[0]; ev.append(dict(day=pd.Timestamp(d), side=side, minute_et=pd.Timestamp(r.minute_et), U=U, L=L))
    return pd.DataFrame(ev)


def outcomes(E, d, A):
    idx = d.index; vol = d.volume.to_numpy(float); rows = []
    for e in E.itertuples():
        if e.day not in A.index or not np.isfinite(A[e.day]): continue
        t = pd.Timestamp(e.minute_et).tz_localize(NA.ET).tz_convert('UTC')
        p0, p1 = G.price_at(d, pd.DatetimeIndex([t + pd.Timedelta(minutes=1), t + pd.Timedelta(minutes=1 + HOLD)]))
        if not (np.isfinite(p0) and np.isfinite(p1)): continue
        a, b = idx.searchsorted(t - pd.Timedelta(minutes=30)), idx.searchsorted(t)
        rows.append(dict(day=e.day, side=e.side, adr=float(A[e.day]), cont=e.side * (p1 - p0) / float(A[e.day]), clock=t.tz_convert(NA.ET).hour * 60 + t.tz_convert(NA.ET).minute, v30=float(vol[a:b].sum())))
    O = pd.DataFrame(rows)
    if len(O):   # relative volume: the same clock over the prior 20 sessions (median), causal
        O = O.sort_values(['clock', 'day']); O['v30_med'] = O.groupby('clock').v30.transform(lambda s: s.rolling(20, min_periods=5).median().shift(1)); O = O.sort_values(['day', 'side'])
    return O


def rth_range(d, A):
    et = d.index.tz_convert(NA.ET); mm = et.hour * 60 + et.minute; r = d[(mm >= 570) & (mm < 960)]
    g = r.groupby('trade_date').agg(h=('high', 'max'), l=('low', 'min')); g['rng'] = (g.h - g.l) / A.reindex(g.index); return g.rng


def daydiff(O):
    ds = O.groupby('day').agg(score=('cont', 'mean'), reg=('reg', 'first')).dropna()
    a, b = ds[ds.reg == 'AMPLIFY'].score, ds[ds.reg == 'DAMP'].score
    if len(a) < 5 or len(b) < 5: return dict(n_amp=int(len(a)), n_damp=int(len(b)))
    t = stats.ttest_ind(a, b, equal_var=False, alternative='greater')
    return dict(n_amp=int(len(a)), n_damp=int(len(b)), amp=round(float(a.mean()), 4), damp=round(float(b.mean()), 4), diff=round(float(a.mean() - b.mean()), 4), t=round(float(t.statistic), 2), p_one=round(float(t.pvalue), 4),
                amp_t=round(float(stats.ttest_1samp(a, 0).statistic), 2), damp_t=round(float(stats.ttest_1samp(b, 0).statistic), 2))


def dollars(O):
    s = np.where(O.reg == 'AMPLIFY', 1, -1); usd = s * O.cont * O.adr * USD_PT - COST
    return dict(n=int(len(O)), usd=round(float(usd.mean()), 2), amp_usd=round(float(usd[O.reg == 'AMPLIFY'].mean()), 2), damp_usd=round(float(usd[O.reg == 'DAMP'].mean()), 2))


def log_look(w, tests, label):
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, kind='EXPLORE', tests=tests, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_{w}_r2',   # r1 crashed in window D before printing anything (prior_flag returns an array); only its D look (0 tests) was logged
                        dataWindow=f'NYSE TICK + NQ 1-min + GEX {WIN[w][0]}..{WIN[w][1]}', label=label))], cwd=ROOT, capture_output=True, text=True)
    lid = json.loads(r.stdout.strip().splitlines()[-1]).get('id') if r.returncode == 0 else None
    if lid is None: sys.exit('look not logged, nothing read: ' + r.stdout[-300:] + r.stderr[-300:])
    return lid


def run():
    import zn_auction_concession as ZN
    tk = pd.read_parquet(os.path.join(ROOT, 'scratch/breadth/minutes_TICK-NYSE.parquet'), columns=['minute_et', 'high', 'low', 'trade_date', 'clock'])
    tk['trade_date'] = pd.to_datetime(tk.trade_date); E = tick_events(tk); gs = gex_prior(); res = {}
    vix, v9, vxn = ZN.iv_close('VIX'), ZN.iv_close('VIX9D'), ZN.iv_close('VXN')
    for w, tests in (('D', 0), ('C', 1)):
        lid = log_look(w, tests, f'TICK extreme x GEX regime, window {w}' + (' (COUNTED, 1 test)' if tests else ' (described)'))
        a, b = pd.Timestamp(WIN[w][0]), pd.Timestamp(WIN[w][1]); d = NA.load(a, b); A = G.adr20(d)
        Ew = E[(E.day >= a) & (E.day <= b)]; O = outcomes(Ew, d, A)
        gx = gex_for(O.day, gs); O['gex'] = gx.to_numpy(); O = O[O.gex.notna() & (O.gex != 0)].copy(); O['reg'] = np.where(O.gex < 0, 'AMPLIFY', 'DAMP')
        O['vix_hi'] = np.asarray(ZN.prior_flag(vix, O.day), float); O['stress'] = np.asarray(ZN.prior_flag((v9 / vix).dropna(), O.day), float); O['vxn_hi'] = np.asarray(ZN.prior_flag(vxn, O.day), float)
        O['rv_hi'] = np.where(O.v30_med.notna(), (O.v30 > O.v30_med).astype(float), np.nan)
        mid = a + (b - a) / 2; terc = pd.qcut(O.gex.rank(method='first'), 3, labels=['low', 'mid', 'high'])
        rng = rth_range(d, A); dd = pd.DataFrame({'rng': rng}); dd['gex'] = gex_for(dd.index, gs).to_numpy(); dd = dd[(dd.index >= a) & (dd.index <= b)].dropna()
        R = dict(look=lid, events=int(len(O)), days=int(O.day.nunique()), amplify_share_days=round(float((O.groupby('day').reg.first() == 'AMPLIFY').mean()), 3),
                 main=daydiff(O), dollars=dollars(O), halves=[daydiff(O[O.day <= mid]), daydiff(O[O.day > mid])],
                 high_vix_only=daydiff(O[O.vix_hi == 1]), low_vix_only=daydiff(O[O.vix_hi == 0]),
                 by_gex_tercile={k: dict(n=int((terc == k).sum()), cont=round(float(O.cont[terc == k].mean()), 4)) for k in ('low', 'mid', 'high')},
                 by_side={s: daydiff(O[O.side == s]) for s in (1, -1)},
                 splits={c: {'high': daydiff(O[O[c] == 1]), 'low': daydiff(O[O[c] == 0])} for c in ('stress', 'vxn_hi', 'rv_hi')},
                 range_check=dict(amp=round(float(dd.rng[dd.gex < 0].mean()), 3), damp=round(float(dd.rng[dd.gex > 0].mean()), 3), n_amp=int((dd.gex < 0).sum()), n_damp=int((dd.gex > 0).sum())))
        if w == 'D':
            ds = O.groupby('day').agg(score=('cont', 'mean'), reg=('reg', 'first')); sd = ds.score.std(); na = max(1, (ds.reg == 'AMPLIFY').sum()); nb = max(1, (ds.reg == 'DAMP').sum())
            R['power_C_mde'] = round(float(2.49 * sd * np.sqrt(1 / na + 1 / nb)), 4)
        if w == 'C':
            m = R['main']; R['verdict'] = 'PASS' if (m.get('p_one', 1) < 0.10 and m.get('diff', 0) > 0) else ('LEAN' if m.get('diff', 0) > 0 else 'NOT SHOWN')
        res[w] = R; O.to_parquet(os.path.join(OUT, f'events_{w}.parquet')); print(w, json.dumps(R, default=str))
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=str)


def selftest():
    gs = pd.Series([1.0, -1.0, 2.0], index=pd.to_datetime(['2020-01-02', '2020-01-03', '2020-01-06']))
    g = gex_for(pd.to_datetime(['2020-01-03', '2020-01-06', '2020-01-07', '2020-01-02']), gs)
    assert list(g.iloc[:3]) == [1.0, -1.0, 2.0] and np.isnan(g.iloc[3]), g   # prior date only, never same-day
    rows = []
    for i, day in enumerate(pd.bdate_range('2020-02-03', periods=22)):
        for c in range(570, 960):
            if i == 21: hi, lo = (1000.0 if c == 700 else 0.0), 0.0
            else: hi, lo = float(c % 101), -float(c % 101)
            rows.append(dict(minute_et=day + pd.Timedelta(minutes=c), high=hi, low=lo, trade_date=day, clock=c))
    E = tick_events(pd.DataFrame(rows)); E = E[E.day == E.day.max()].reset_index(drop=True)
    assert len(E) == 1 and E.side[0] == 1 and E.minute_et[0].hour * 60 + E.minute_et[0].minute == 700, E
    print('selftest ok')


if __name__ == '__main__':
    {'selftest': selftest, 'run': run}[sys.argv[1]]()
