"""Gold after the 08:30 PPI release, WITH gold's first reaction, held to 10:30 ET (prereg docs/GOLD_PPI_REACTION_PREREG_20261215.md).
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/gold_ppi_reaction.py <selftest|run>"""
import json, os, subprocess, sys
import numpy as np, pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'gold_crude')); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
import gold_clock_times as G  # noqa: E402
import validate as QV  # noqa: E402

FAMILY = CLAIM = 'gold_ppi_reaction_20261215'
PREREG, SCRIPT = 'docs/GOLD_PPI_REACTION_PREREG_20261215.md', 'scripts/gold_crude/gold_ppi_reaction.py'
OUT = os.path.join(ROOT, 'scratch', 'gold_crude', 'ppi_reaction'); os.makedirs(OUT, exist_ok=True)
WIN = {'A': ('2011-03-01', '2018-12-31'), 'B': ('2019-01-01', '2025-05-16')}
HELD_FROM = pd.Timestamp('2025-05-17')
STOP_MULT, COST, USD_PT = 0.25, 3.60, 10.0
ET = 'America/New_York'


def events():
    ppi = pd.to_datetime(pd.read_csv(os.path.join(ROOT, 'scripts/gold_crude/data/ppi_release_dates.csv')).release_date)
    cal = pd.read_csv(os.path.join(ROOT, 'scripts/stat_model/data/event_calendar_2016_2022.csv'))
    cal['event_date'] = pd.to_datetime(cal.event_date)
    db = pd.DataFrame(columns=['event_date', 'event_type'])
    r = subprocess.run(['node', '-e', "import('./server/db.js').then(async m=>{const r=await m.query(\"SELECT event_date::text d, event_type t FROM event_calendar\");console.log(JSON.stringify(r.rows));process.exit(0)})"],
                       cwd=ROOT, capture_output=True, text=True, env={**os.environ})
    if r.returncode == 0:
        rows = json.loads([l for l in r.stdout.splitlines() if l.startswith('[')][-1])
        db = pd.DataFrame({'event_date': pd.to_datetime([x['d'] for x in rows]), 'event_type': [x['t'] for x in rows]})
    allc = pd.concat([cal[['event_date', 'event_type']], db])
    cpi = set(allc.event_date[allc.event_type == 'CPI']); other = set(allc.event_date[allc.event_type.isin(['CPI', 'NFP', 'FOMC_DECISION', 'FOMC_UNSCHED'])])
    return set(ppi), cpi, other, bool(r.returncode == 0)


def at(d, days, hh, mm):
    base = (pd.DatetimeIndex(days).tz_localize(ET) + pd.Timedelta(hours=hh, minutes=mm)).tz_convert('UTC')
    return G.price_at(d, base)


def trades(d, A, days):
    """One row per day: side from the 08:30->08:35 reaction, entry 08:36, stop 0.25 ADR20 walked on minute high/low, exits 09:30 / 10:30 / 13:30."""
    days = pd.DatetimeIndex([x for x in days if x in A.index and np.isfinite(A.get(x, np.nan))])
    p0, p5, pe = at(d, days, 8, 30), at(d, days, 8, 35), at(d, days, 8, 36)
    ex = {k: at(d, days, h, m) for k, (h, m) in {'0930': (9, 30), '1030': (10, 30), '1330': (13, 30)}.items()}
    rows = []
    for i, day in enumerate(days):
        if not (np.isfinite(p0[i]) and np.isfinite(p5[i]) and np.isfinite(pe[i])): continue
        s = np.sign(p5[i] - p0[i])
        if s == 0: continue
        adr = float(A[day]); stop = pe[i] - s * STOP_MULT * adr
        t0 = (pd.Timestamp(day).tz_localize(ET) + pd.Timedelta(hours=8, minutes=36)).tz_convert('UTC')
        rec = dict(day=day, side=int(s), adr=adr, entry=float(pe[i]), react=float(p5[i] - p0[i]))
        for k, (h, m) in {'0930': (9, 30), '1030': (10, 30), '1330': (13, 30)}.items():
            t1 = (pd.Timestamp(day).tz_localize(ET) + pd.Timedelta(hours=h, minutes=m)).tz_convert('UTC')
            w = d.loc[(d.index >= t0) & (d.index < t1)]
            hit = (w.low <= stop) if s > 0 else (w.high >= stop)
            if hit.any(): xp, st = stop, True
            elif np.isfinite(ex[k][i]): xp, st = float(ex[k][i]), False
            else: xp, st = np.nan, False
            rec[f'x{k}'] = s * (xp - pe[i]) / adr; rec[f'stop{k}'] = st
        rows.append(rec)
    T = pd.DataFrame(rows)
    if len(T): T['usd1030'] = T.x1030 * T.adr * USD_PT - COST
    return T


def summ(T, col='x1030'):
    x = T[col].dropna().to_numpy()
    if len(x) < 5: return dict(n=int(len(x)))
    h = QV.hac_mean_test(x)
    return dict(n=int(len(x)), mean=round(h['mean'], 4), t=round(h['t'], 2), p_one=round(h['p_one'], 4), win=round(float((x > 0).mean()), 3),
                usd=round(float((T.loc[T[col].notna(), col] * T.loc[T[col].notna(), 'adr'] * USD_PT - COST).mean()), 2))


def log_look(kind, tests, window, label):
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, kind=kind, tests=tests, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM,
                        ref=f'{FAMILY}_{window}', dataWindow=f'GC 1-min {WIN[window][0]}..{WIN[window][1]} (nothing on or after {HELD_FROM.date()})', label=label))],
                       cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0: sys.exit('look not logged, nothing read: ' + r.stderr[-400:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def window(w, ppi, cpi, other):
    a, b = pd.Timestamp(WIN[w][0]), pd.Timestamp(WIN[w][1]); assert b < HELD_FROM
    G.D0, G.D_REP, G.D1 = a - pd.Timedelta(days=45), a, b
    d = G.load(); assert d.trade_date.max() <= b
    A = G.adr20(d); A = A[(A.index >= a) & (A.index <= b)]
    days = A.index[A.notna()]; wk = days[pd.DatetimeIndex(days).dayofweek < 5]
    P = trades(d, A, [x for x in wk if x in ppi]); C = trades(d, A, [x for x in wk if x not in ppi and x not in other])
    Q = trades(d, A, [x for x in wk if x in cpi])
    return P, C, Q


def run():
    ppi, cpi, other, dbok = events(); res = dict(db_calendar_read=dbok)
    lA = log_look('EXPLORE', 0, 'A', 'Gold PPI reaction look A 2011-03..2018-12 (described)')
    P, C, Q = window('A', ppi, cpi, other)
    res['A'] = dict(look=lA, ppi=summ(P), control=summ(C), cpi=summ(Q), ppi_0930=summ(P, 'x0930'), ppi_1330=summ(P, 'x1330'),
                    stopped_1030=round(float(P.stop1030.mean()), 3) if len(P) else None,
                    halves=[summ(P[P.day <= pd.Timestamp('2014-12-31')]), summ(P[P.day > pd.Timestamp('2014-12-31')])])
    sd = float(P.x1030.std()); n_b = 76; mde = 2.49 * sd / np.sqrt(n_b)
    res['power_before_B'] = dict(sd_A=round(sd, 4), n_B_expected=n_b, mde_80pct_one_sided=round(mde, 4))
    print(json.dumps({k: res[k] for k in ('A', 'power_before_B')}, indent=1, default=str), flush=True)
    lB = log_look('EXPLORE', 1, 'B', 'Gold PPI reaction look B 2019-01..2025-05-16 (COUNTED, one test)')
    P, C, Q = window('B', ppi, cpi, other)
    pb, cb = summ(P), summ(C)
    verdict = 'PASS' if (pb.get('p_one', 1) < 0.05 and pb['mean'] > cb.get('mean', 0)) else ('LEAN' if pb.get('mean', 0) > 0 else 'NOT SHOWN')
    res['B'] = dict(look=lB, ppi=pb, control=cb, cpi=summ(Q), ppi_0930=summ(P, 'x0930'), ppi_1330=summ(P, 'x1330'), stopped_1030=round(float(P.stop1030.mean()), 3),
                    halves=[summ(P[P.day <= pd.Timestamp('2021-12-31')]), summ(P[P.day > pd.Timestamp('2021-12-31')])], verdict=verdict)
    P.to_parquet(os.path.join(OUT, 'ppi_B.parquet'))
    print(json.dumps(res['B'], indent=1, default=str))
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=str)


def splits():
    """Context splits DESCRIBED beside (house rule 2026-12-14; not counted): equity vol (VIX9D/VIX stress, VIX level), gold's own vol (ADR20 vs its trailing-250
    median), relative volume of the 08:30-08:35 reaction window vs the previous 20 PPI events, and the reaction's size vs the previous 20 PPI events. All causal."""
    sys.path.insert(0, os.path.join(ROOT, 'scripts', 'edge_plan')); import zn_auction_concession as ZN; import stage_ab  # noqa: E401,E402
    ppi, cpi, other, _ = events(); lk = 1515   # logged by hand 2026-12-15 (ref gold_ppi_reaction_20261215_splits): log_look() keys its ref by window, so a second B look returned no id; out = dict(look=lk)
    vix, v9 = ZN.iv_close('VIX'), ZN.iv_close('VIX9D'); r9 = (v9 / vix).dropna()
    for w in ('A', 'B'):
        a, b = pd.Timestamp(WIN[w][0]), pd.Timestamp(WIN[w][1]); assert b < HELD_FROM
        G.D0, G.D_REP, G.D1 = a - pd.Timedelta(days=400), a, b
        d = G.load(); A = G.adr20(d); gmed = A.rolling(250, min_periods=125).median().shift(1)
        A = A[(A.index >= a) & (A.index <= b)]; days = [x for x in A.index[A.notna()] if x in ppi and x.dayofweek < 5]
        T = trades(d, A, days).set_index('day')
        vol = pd.read_parquet(f'{stage_ab.SC}/stitched_1m_GC.parquet', columns=['volume', 'trade_date'], filters=[('trade_date', '>=', a - pd.Timedelta(days=400)), ('trade_date', '<=', b)]).volume.astype(float)
        et = vol.index.tz_convert(ET); m = et.hour * 60 + et.minute; wv = vol[(m >= 510) & (m < 515)]
        rvol = wv.groupby(pd.DatetimeIndex(et[(m >= 510) & (m < 515)].normalize().tz_localize(None))).sum()
        allp = sorted(x for x in ppi if x <= b); rv_ser = rvol.reindex(pd.DatetimeIndex(allp))
        rv_flag = (rv_ser / rv_ser.rolling(20, min_periods=10).median().shift(1) > 1).astype(float).where(rv_ser.rolling(20, min_periods=10).median().shift(1).notna())
        T['ab'] = (T.react.abs() / T.adr); sz = T.ab.rolling(20, min_periods=10).median().shift(1)
        F = pd.DataFrame(index=T.index)
        F['equity_stress_VIX9D_over_VIX'] = ZN.prior_flag(r9, T.index); F['equity_VIX_level'] = ZN.prior_flag(vix, T.index)
        F['gold_vol_ADR20_high'] = (A.reindex(T.index) > gmed.reindex(T.index)).astype(float).where(gmed.reindex(T.index).notna())
        F['rel_volume_0830_0835'] = rv_flag.reindex(T.index).to_numpy()
        F['big_reaction'] = (T.ab > sz).astype(float).where(sz.notna())
        res = {}
        for c in F.columns:
            r = {}
            for lab, v in (('high', 1.0), ('low', 0.0)):
                sub = T[F[c] == v]; r[lab] = dict(n=int(len(sub)), x1030=summ(sub.reset_index()).get('mean'), t1030=summ(sub.reset_index()).get('t'),
                                                  x0930=summ(sub.reset_index(), 'x0930').get('mean'), t0930=summ(sub.reset_index(), 'x0930').get('t'))
            res[c] = r
        out[w] = res
    print(json.dumps(out, indent=1, default=str)); json.dump(out, open(os.path.join(OUT, 'splits.json'), 'w'), indent=1, default=str)


def selftest():
    idx = pd.date_range('2020-01-02 13:00', '2020-01-02 19:00', freq='1min', tz='UTC')
    px = np.full(len(idx), 100.0); t = (idx.tz_convert(ET).hour * 60 + idx.tz_convert(ET).minute).to_numpy()
    px[t >= 8 * 60 + 31] = 101.0; px[t >= 9 * 60] = 103.0
    d = pd.DataFrame({'high': px + 0.1, 'low': px - 0.1, 'close': px, 'trade_date': pd.Timestamp('2020-01-02'), 'contract': 'X'}, index=idx)
    A = pd.Series([20.0], index=[pd.Timestamp('2020-01-02')])
    T = trades(d, A, [pd.Timestamp('2020-01-02')])
    assert len(T) == 1 and T.side[0] == 1 and abs(T.entry[0] - 101.0) < 1e-9, T
    assert abs(T.x1030[0] - (103.0 - 101.0) / 20) < 1e-9 and not T.stop1030[0]
    px2 = px.copy(); px2[t >= 9 * 60] = 95.0
    d2 = d.assign(close=px2, high=px2 + 0.1, low=px2 - 0.1); T2 = trades(d2, A, [pd.Timestamp('2020-01-02')])
    assert T2.stop1030[0] and abs(T2.x1030[0] - (-0.25)) < 1e-9
    print('selftest ok')


if __name__ == '__main__':
    {'selftest': selftest, 'run': run, 'splits': splits}[sys.argv[1]]()
