"""NQ after the 08:30 CPI / NFP / PPI reports, the fuller 'pro' acceptance read at 09:25: an hour outside the 08:00-08:29 range +
volume building outside + a held retest -> with it; a probe rejected on volume -> against it.
Prereg docs/NQ_RELEASE_PRO_ACCEPTANCE_PREREG_20261215.md, register row 576.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/nq_release_pro_acceptance.py <selftest|run>"""
import json, os, subprocess, sys
import numpy as np, pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
for p in ('scripts/gold_crude', 'scripts/quant', 'scripts/edge_plan'): sys.path.insert(0, os.path.join(ROOT, p))
import gold_clock_times as G  # noqa: E402  (price_at, adr20 reused unchanged, hr-022)
import gold_ppi_reaction as PR  # noqa: E402  (events())
import nq_release_acceptance as NA  # noqa: E402  (load, inst, calendars: same as row 575)
import validate as QV  # noqa: E402

FAMILY = CLAIM = 'nq_release_pro_acceptance_20261215'
PREREG, SCRIPT = 'docs/NQ_RELEASE_PRO_ACCEPTANCE_PREREG_20261215.md', 'scripts/edge_plan/nq_release_pro_acceptance.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'nq_release_pro_acceptance'); os.makedirs(OUT, exist_ok=True)
WIN = NA.WIN; LAST = NA.LAST
STOP, USD_PT, COST, E_TOL = 0.25, 2.0, 2.0, 0.05
EXITS = {'1030': (10, 30), '1200': (12, 0), '1555': (15, 55)}
inst = NA.inst


def classify(pre, W, adr, c):
    """Return dict of flags using only bars 08:00..09:24 (W = bars starting 08:30..09:24) and c = P(09:25)."""
    hi, lo, e = float(pre.high.max()), float(pre.low.min()), E_TOL * adr
    h, l, cl, v = W.high.to_numpy(float), W.low.to_numpy(float), W.close.to_numpy(float), W.volume.to_numpy(float)
    rng = h - l; flat = rng <= 0; safe = np.where(flat, 1.0, rng)
    up = np.where(flat, (cl > hi).astype(float), np.clip((h - np.maximum(l, hi)) / safe, 0, 1))
    dn = np.where(flat, (cl < lo).astype(float), np.clip((np.minimum(h, lo) - l) / safe, 0, 1))
    vt = v.sum(); vup, vdn = (float((v * up).sum() / vt), float((v * dn).sum() / vt)) if vt > 0 else (np.nan, np.nan)
    vin = 1 - vup - vdn if vt > 0 else np.nan
    S = 1 if c > hi else (-1 if c < lo else 0)
    f = dict(S=S, vup=vup, vdn=vdn, vin=vin, hi=hi, lo=lo, time=False, vol=False, retest=False, rej=False, rej_side=0)
    if S != 0:
        beyond = (cl > hi) if S > 0 else (cl < lo)
        f['time'] = bool(beyond.mean() >= 0.60)
        f['vol'] = bool((vup if S > 0 else vdn) >= 0.50)
        first = int(np.argmax(beyond)) if beyond.any() else len(cl)
        hold = (cl >= hi - e) if S > 0 else (cl <= lo + e)
        suffix_hold = np.flip(np.minimum.accumulate(np.flip(hold.astype(int)))).astype(bool)  # all closes from k onward hold
        touch = (l <= hi + e) if S > 0 else (h >= lo - e)
        ks = np.arange(len(cl)); f['retest'] = bool(((ks > first) & touch & suffix_hold).any())
    else:
        ux, dx = float(h.max()) - hi, lo - float(l.min())
        pu, pd_ = ux >= e, dx >= e
        if (pu or pd_) and np.isfinite(vin) and vin >= 0.60:
            f['rej'] = True
            f['rej_side'] = -1 if (pu and (not pd_ or ux >= dx)) else 1
    return f


def trades(d, A, days):
    rows = []
    for day in days:
        if day not in A.index or not np.isfinite(A[day]): continue
        adr = float(A[day]); t0800, t0830, t0925 = inst(day, 8, 0), inst(day, 8, 30), inst(day, 9, 25)
        pre = d.loc[(d.index >= t0800) & (d.index < t0830)]; W = d.loc[(d.index >= t0830) & (d.index < t0925)]
        if len(pre) < 20 or len(W) < 45: continue
        c = G.price_at(d, pd.DatetimeIndex([t0925]))[0]; tin = inst(day, 9, 26); pe = G.price_at(d, pd.DatetimeIndex([tin]))[0]
        if not (np.isfinite(c) and np.isfinite(pe)): continue
        f = classify(pre, W, adr, c)
        side = f['S'] if f['S'] != 0 else f['rej_side']
        if side == 0: continue
        rec = dict(day=day, adr=adr, entry=pe, side=side, rvW=float(W.volume.sum()),
                   OUT0925=f['S'] != 0, TIME=f['S'] != 0 and f['time'], TIMEVOL=f['S'] != 0 and f['time'] and f['vol'],
                   PRO_ACCEPT=f['S'] != 0 and f['time'] and f['vol'] and f['retest'], PRO_REJECT=f['rej'],
                   vin=f['vin'], retest=f['retest'])
        stop = pe - side * STOP * adr
        for k, (hh, mm) in EXITS.items():
            tout = inst(day, hh, mm); w = d.loc[(d.index >= tin) & (d.index < tout)]
            hit = (w.low <= stop) if side > 0 else (w.high >= stop)
            px = G.price_at(d, pd.DatetimeIndex([tout]))[0]
            xp, st = (stop, True) if hit.any() else (px, False)
            rec[f'x{k}'] = side * (xp - pe) / adr if np.isfinite(xp) else np.nan; rec[f'stop{k}'] = st
        rows.append(rec)
    return pd.DataFrame(rows)


def summ(T, col='x1030', full=False):
    if len(T) == 0: return dict(n=0)
    T = T[T[col].notna()]; x = T[col].to_numpy()
    if len(x) < 5: return dict(n=int(len(x)), mean=round(float(x.mean()), 4) if len(x) else None)
    hq = QV.hac_mean_test(x); usd = (T[col] * T.adr * USD_PT - COST)
    o = dict(n=int(len(x)), mean=round(hq['mean'], 4), t=round(hq['t'], 2), p_one=round(hq['p_one'], 4), win=round(float((x > 0).mean()), 3), usd=round(float(usd.mean()), 2))
    if full:
        s = usd.sort_values(ascending=False); o['usd_total'] = round(float(s.sum()), 0); o['top5_usd'] = round(float(s.head(5).sum()), 0)
        o['usd_without_top5'] = round(float(s.iloc[5:].mean()), 2) if len(s) > 5 else None; o['usd_median'] = round(float(s.median()), 2)
    return o


def log_look(w, tests, label):
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, kind='EXPLORE', tests=tests, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM,
                        ref=f'{FAMILY}_{w}', dataWindow=f'NQ 1-min {WIN[w][0]}..{WIN[w][1]} (nothing after {LAST.date()})', label=label))], cwd=ROOT, capture_output=True, text=True)
    lid = json.loads(r.stdout.strip().splitlines()[-1]).get('id') if r.returncode == 0 else None
    if lid is None: sys.exit('look not logged, nothing read: ' + r.stdout[-300:] + r.stderr[-300:])
    return lid


def splits(T):
    import zn_auction_concession as ZN
    T = T.reset_index(drop=True)
    vix, v9, vxn = ZN.iv_close('VIX'), ZN.iv_close('VIX9D'), ZN.iv_close('VXN'); r9 = (v9 / vix).dropna()
    F = pd.DataFrame(index=T.index)
    F['stress_VIX9D_over_VIX'] = ZN.prior_flag(r9, T.day); F['VXN_level'] = ZN.prior_flag(vxn, T.day)
    med = T.rvW.rolling(20, min_periods=10).median().shift(1); F['rel_volume_0830_0925'] = (T.rvW > med).astype(float).where(med.notna())
    return {c: {lab: summ(T[F[c] == v]) for lab, v in (('high', 1.0), ('low', 0.0))} for c in F.columns}


def calendars():
    ppi, cpi, other, dbok = PR.events()
    cal = pd.read_csv(os.path.join(ROOT, 'scripts/stat_model/data/event_calendar_2016_2022.csv')); cal['event_date'] = pd.to_datetime(cal.event_date)
    r = subprocess.run(['node', '-e', "import('./server/db.js').then(async m=>{const r=await m.query(\"SELECT event_date::text d FROM event_calendar WHERE event_type='NFP'\");console.log(JSON.stringify(r.rows));process.exit(0)})"],
                       cwd=ROOT, capture_output=True, text=True, env={**os.environ})
    nfp = set(cal.event_date[cal.event_type == 'NFP']) | set(pd.to_datetime([x['d'] for x in json.loads([l for l in r.stdout.splitlines() if l.startswith('[')][-1])]))
    kind = {**{x: 'PPI' for x in ppi}, **{x: 'NFP' for x in nfp}, **{x: 'CPI' for x in cpi}}
    return ppi | cpi | nfp, other, kind, dbok


ARMS = ('OUT0925', 'TIME', 'TIMEVOL', 'PRO_ACCEPT', 'PRO_REJECT')


def run():
    rel, other, kind, dbok = calendars(); res = dict(db_calendar=dbok)
    for w, tests in (('D', 0), ('C', 2)):
        lid = log_look(w, tests, f'NQ release PRO acceptance (hour + volume + retest), window {w}' + (' (COUNTED, 2 tests)' if tests else ' (described)'))
        a, b = pd.Timestamp(WIN[w][0]), pd.Timestamp(WIN[w][1]); d = NA.load(a, b)
        A = G.adr20(d); A = A[(A.index >= a) & (A.index <= b)]; wk = [x for x in A.index[A.notna()] if x.dayofweek < 5]
        Tr = trades(d, A, [x for x in wk if x in rel]); Tc = trades(d, A, [x for x in wk if x not in rel and x not in other])
        Tr['kind'] = Tr.day.map(kind); R = dict(look=lid, release_days=len([x for x in wk if x in rel])); mid = a + (b - a) / 2
        for arm in ARMS:
            ra, ca = Tr[Tr[arm]], Tc[Tc[arm]]
            R[arm] = dict(release=summ(ra, full=True), control=summ(ca), r1200=summ(ra, 'x1200'), r1555=summ(ra, 'x1555'),
                          stopped_1030=round(float(ra.stop1030.mean()), 3) if len(ra) else None,
                          by_kind={k: summ(ra[ra.kind == k]) for k in ('CPI', 'NFP', 'PPI')}, halves=[summ(ra[ra.day <= mid]), summ(ra[ra.day > mid])],
                          splits=splits(ra) if arm in ('PRO_ACCEPT', 'PRO_REJECT') and len(ra) > 20 else None)
        if w == 'D':
            R['power_C'] = {arm: round(2.49 * float(Tr[Tr[arm]].x1030.std()) / np.sqrt(max(1, int(Tr[arm].sum()))), 4) for arm in ('PRO_ACCEPT', 'PRO_REJECT')}
        res[w] = R; Tr.to_parquet(os.path.join(OUT, f'release_{w}.parquet')); Tc.to_parquet(os.path.join(OUT, f'control_{w}.parquet'))
    ps = [res['C'][x]['release'].get('p_one', 1.0) or 1.0 for x in ('PRO_ACCEPT', 'PRO_REJECT')]; adj = QV.holm(ps)
    for x, pa in zip(('PRO_ACCEPT', 'PRO_REJECT'), adj):
        rr, cc = res['C'][x]['release'], res['C'][x]['control']; res['C'][x]['holm_p'] = round(float(pa), 4)
        res['C'][x]['verdict'] = 'PASS' if (pa < 0.10 and (rr.get('mean') or 0) > (cc.get('mean') or 0)) else ('LEAN' if (rr.get('mean') or 0) > 0 else 'NOT SHOWN')
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=str)
    for w in ('D', 'C'):
        if w == 'D': print('POWER (MDE, 80%) for C:', res['D']['power_C'])
        for x in ARMS:
            R = res[w][x]; print(w, x, 'REL', R['release'], '| CTL', R['control'], '| 12:00', R['r1200'], '| 15:55', R['r1555'], '| stopped', R['stopped_1030'])
            print('   by kind', R['by_kind']); print('   halves', R['halves'])
            if R.get('splits'): print('   splits', json.dumps(R['splits']))
            if w == 'C' and 'verdict' in R: print('   HOLM', R['holm_p'], 'VERDICT', R['verdict'])


def selftest():
    idx = pd.date_range('2020-01-02 12:30', '2020-01-02 21:00', freq='1min', tz='UTC')
    et = idx.tz_convert(NA.ET); mm = et.hour * 60 + et.minute
    # pre 08:00-08:29 at 100 (range 99.5-100.5); 08:30 jumps to 104, retest at 09:00 down to 101 (edge 100.5 + e 2.0), back up 104; 10:00 -> 108
    px = np.where(mm < 510, 100.0, 104.0); px = np.where(mm >= 600, 108.0, px)
    lo = px - 0.5; lo = np.where(mm == 540, 101.0, lo)
    d = pd.DataFrame({'high': px + 0.5, 'low': lo, 'close': px, 'volume': 10.0, 'trade_date': pd.Timestamp('2020-01-02')}, index=idx.as_unit('ns'))
    A = pd.Series([40.0], index=[pd.Timestamp('2020-01-02')]); day = [pd.Timestamp('2020-01-02')]
    T = trades(d, A, day); r = T.iloc[0]
    assert r.PRO_ACCEPT and r.side == 1 and abs(r.x1030 - 0.1) < 1e-9, T
    T0 = trades(d.assign(low=px - 0.5), A, day); assert T0.iloc[0].TIMEVOL and not T0.iloc[0].PRO_ACCEPT, T0  # no retest
    # reject: probe to 104 for 5 min, back inside at 100 with most volume inside; 10:00 -> 96
    p2 = np.where((mm >= 510) & (mm < 515), 104.0, 100.0); p2 = np.where(mm >= 600, 96.0, p2)
    T2 = trades(d.assign(close=p2, high=p2 + 0.5, low=p2 - 0.5), A, day); r2 = T2.iloc[0]
    assert r2.PRO_REJECT and r2.side == -1 and abs(r2.x1030 - 0.1) < 1e-9, T2
    # causality: changing bars after 09:25 must not change the classification
    d3 = d.copy(); d3.loc[d3.index >= inst(day[0], 9, 25), ['high', 'low', 'close']] = 50.0
    assert bool(trades(d3, A, day).iloc[0].PRO_ACCEPT), 'classification used post-09:25 bars'
    print('selftest ok')


if __name__ == '__main__':
    {'selftest': selftest, 'run': run}[sys.argv[1]]()
