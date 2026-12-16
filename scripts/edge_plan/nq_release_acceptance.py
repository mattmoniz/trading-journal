"""NQ after the 08:30 CPI / NFP / PPI reports: ACCEPT (outside the 08:00-08:29 range at 08:45 -> with it) and REJECT (spiked outside, back inside -> against it).
Prereg docs/NQ_RELEASE_ACCEPTANCE_PREREG_20261215.md, register row 575.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/nq_release_acceptance.py <selftest|run>"""
import json, os, subprocess, sys
import numpy as np, pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
for p in ('scripts/gold_crude', 'scripts/quant', 'scripts/edge_plan'): sys.path.insert(0, os.path.join(ROOT, p))
import gold_clock_times as G  # noqa: E402  (price_at, adr20 reused unchanged, hr-022)
import gold_ppi_reaction as PR  # noqa: E402  (events())
import stage_ab  # noqa: E402
import validate as QV  # noqa: E402

FAMILY = CLAIM = 'nq_release_acceptance_20261215'
PREREG, SCRIPT = 'docs/NQ_RELEASE_ACCEPTANCE_PREREG_20261215.md', 'scripts/edge_plan/nq_release_acceptance.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'nq_release_acceptance'); os.makedirs(OUT, exist_ok=True)
WIN = {'D': ('2016-10-01', '2020-12-31'), 'C': ('2021-01-01', '2025-05-16')}; LAST = pd.Timestamp('2025-05-16')
STOP, USD_PT, COST, ET = 0.25, 2.0, 2.0, 'America/New_York'
EXITS = {'0930': (9, 30), '1030': (10, 30), '1200': (12, 0)}


def load(a, b):
    d = pd.read_parquet(f'{stage_ab.SC}/stitched_1m_NQ.parquet', columns=['high', 'low', 'close', 'volume', 'trade_date'],
                        filters=[('trade_date', '>=', a - pd.Timedelta(days=45)), ('trade_date', '<=', b)])
    assert d.trade_date.max() <= b <= LAST and d.index.is_monotonic_increasing; d.index = d.index.as_unit('ns'); return d


def inst(day, h, m):
    return (pd.Timestamp(day).tz_localize(ET) + pd.Timedelta(hours=h, minutes=m)).tz_convert('UTC')


def trades(d, A, days):
    rows = []
    for day in days:
        if day not in A.index or not np.isfinite(A[day]): continue
        adr = float(A[day]); t0800, t0830, t0845 = inst(day, 8, 0), inst(day, 8, 30), inst(day, 8, 45)
        pre = d.loc[(d.index >= t0800) & (d.index < t0830)]; post = d.loc[(d.index >= t0830) & (d.index < t0845)]
        if len(pre) < 20 or len(post) < 10: continue
        hi, lo = float(pre.high.max()), float(pre.low.min())
        c = G.price_at(d, pd.DatetimeIndex([t0845]))[0]; pe = G.price_at(d, pd.DatetimeIndex([inst(day, 8, 46)]))[0]
        if not (np.isfinite(c) and np.isfinite(pe)): continue
        up_x, dn_x = float(post.high.max()) - hi, lo - float(post.low.min())
        if c > hi: arm, side = 'ACCEPT', 1
        elif c < lo: arm, side = 'ACCEPT', -1
        elif up_x > 0 or dn_x > 0: arm, side = 'REJECT', (-1 if up_x >= dn_x else 1)
        else: continue
        rec = dict(day=day, arm=arm, side=side, adr=adr, entry=pe, rv0845=float(post.volume.sum()))
        stop = pe - side * STOP * adr; tin = inst(day, 8, 46)
        for k, (h, m) in EXITS.items():
            tout = inst(day, h, m); w = d.loc[(d.index >= tin) & (d.index < tout)]
            hit = (w.low <= stop) if side > 0 else (w.high >= stop)
            px = G.price_at(d, pd.DatetimeIndex([tout]))[0]
            xp, st = (stop, True) if hit.any() else (px, False)
            rec[f'x{k}'] = side * (xp - pe) / adr if np.isfinite(xp) else np.nan; rec[f'stop{k}'] = st
        rows.append(rec)
    T = pd.DataFrame(rows)
    return T


def summ(T, col='x1030'):
    if len(T) == 0: return dict(n=0)
    x = T[col].dropna().to_numpy()
    if len(x) < 5: return dict(n=int(len(x)))
    h = QV.hac_mean_test(x); usd = (T[col] * T.adr * USD_PT - COST).dropna().mean()
    return dict(n=int(len(x)), mean=round(h['mean'], 4), t=round(h['t'], 2), p_one=round(h['p_one'], 4), win=round(float((x > 0).mean()), 3), usd=round(float(usd), 2))


def log_look(w, tests, label):
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, kind='EXPLORE', tests=tests, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM,
                        ref=f'{FAMILY}_{w}', dataWindow=f'NQ 1-min {WIN[w][0]}..{WIN[w][1]} (nothing after {LAST.date()})', label=label))], cwd=ROOT, capture_output=True, text=True)
    lid = json.loads(r.stdout.strip().splitlines()[-1]).get('id') if r.returncode == 0 else None
    if lid is None: sys.exit('look not logged, nothing read: ' + r.stdout[-300:] + r.stderr[-300:])
    return lid


def splits(T, days_idx):
    import zn_auction_concession as ZN
    vix, v9, vxn = ZN.iv_close('VIX'), ZN.iv_close('VIX9D'), ZN.iv_close('VXN'); r9 = (v9 / vix).dropna()
    F = pd.DataFrame(index=T.index)
    F['stress_VIX9D_over_VIX'] = ZN.prior_flag(r9, T.day); F['VXN_level'] = ZN.prior_flag(vxn, T.day)
    med = T.rv0845.rolling(20, min_periods=10).median().shift(1); F['rel_volume_0830_0845'] = (T.rv0845 > med).astype(float).where(med.notna())
    out = {}
    for c in F.columns:
        out[c] = {lab: summ(T[F[c] == v]) for lab, v in (('high', 1.0), ('low', 0.0))}
    return out


def run():
    ppi, cpi, other, dbok = PR.events()
    cal = pd.read_csv(os.path.join(ROOT, 'scripts/stat_model/data/event_calendar_2016_2022.csv')); cal['event_date'] = pd.to_datetime(cal.event_date)
    r = subprocess.run(['node', '-e', "import('./server/db.js').then(async m=>{const r=await m.query(\"SELECT event_date::text d FROM event_calendar WHERE event_type='NFP'\");console.log(JSON.stringify(r.rows));process.exit(0)})"],
                       cwd=ROOT, capture_output=True, text=True, env={**os.environ})
    nfp = set(cal.event_date[cal.event_type == 'NFP']) | set(pd.to_datetime([x['d'] for x in json.loads([l for l in r.stdout.splitlines() if l.startswith('[')][-1])]))
    rel = ppi | cpi | nfp; kind = {**{x: 'PPI' for x in ppi}, **{x: 'NFP' for x in nfp}, **{x: 'CPI' for x in cpi}}
    res = dict(db_calendar=dbok)
    for w, tests in (('D', 0), ('C', 2)):
        lid = log_look(w, tests, f'NQ release acceptance / rejection, window {w}' + (' (COUNTED, 2 tests)' if tests else ' (described)'))
        a, b = pd.Timestamp(WIN[w][0]), pd.Timestamp(WIN[w][1]); d = load(a, b)
        A = G.adr20(d); A = A[(A.index >= a) & (A.index <= b)]; wk = [x for x in A.index[A.notna()] if x.dayofweek < 5]
        Tr = trades(d, A, [x for x in wk if x in rel]); Tc = trades(d, A, [x for x in wk if x not in rel and x not in other])
        Tr['kind'] = Tr.day.map(kind); R = dict(look=lid, release_days=len([x for x in wk if x in rel]))
        for arm in ('ACCEPT', 'REJECT'):
            ra, ca = Tr[Tr.arm == arm], Tc[Tc.arm == arm]; mid = a + (b - a) / 2
            R[arm] = dict(release=summ(ra), control=summ(ca), r0930=summ(ra, 'x0930'), r1200=summ(ra, 'x1200'),
                          stopped_1030=round(float(ra.stop1030.mean()), 3) if len(ra) else None,
                          by_kind={k: summ(ra[ra.kind == k]) for k in ('CPI', 'NFP', 'PPI')}, halves=[summ(ra[ra.day <= mid]), summ(ra[ra.day > mid])],
                          splits=splits(ra.reset_index(drop=True), None) if len(ra) > 20 else None)
        if w == 'D':
            R['power_C'] = {arm: round(2.49 * float(Tr[Tr.arm == arm].x1030.std()) / np.sqrt(max(1, len(Tr[Tr.arm == arm]))), 4) for arm in ('ACCEPT', 'REJECT')}
        res[w] = R
        Tr.to_parquet(os.path.join(OUT, f'release_{w}.parquet'))
    ps = [res['C'][a]['release'].get('p_one', 1.0) for a in ('ACCEPT', 'REJECT')]; adj = QV.holm(ps)
    for a, pa in zip(('ACCEPT', 'REJECT'), adj):
        rr, cc = res['C'][a]['release'], res['C'][a]['control']
        res['C'][a]['holm_p'] = round(float(pa), 4)
        res['C'][a]['verdict'] = 'PASS' if (pa < 0.10 and rr.get('mean', 0) > cc.get('mean', 0)) else ('LEAN' if rr.get('mean', 0) > 0 else 'NOT SHOWN')
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=str)
    for w in ('D', 'C'):
        for a in ('ACCEPT', 'REJECT'):
            R = res[w][a]; print(w, a, 'REL', R['release'], '| CTL', R['control'], '| 09:30', R['r0930'], '| 12:00', R['r1200'], '| stopped', R['stopped_1030'])
            print('   by kind', R['by_kind']); print('   halves', R['halves'])
            if R.get('splits'): print('   splits', json.dumps(R['splits']))
            if w == 'C': print('   HOLM', R['holm_p'], 'VERDICT', R['verdict'])
        if w == 'D': print('POWER (MDE, 80%) for C:', res['D']['power_C'])


def selftest():
    idx = pd.date_range('2020-01-02 12:30', '2020-01-02 18:00', freq='1min', tz='UTC')
    et = idx.tz_convert(ET); mm = et.hour * 60 + et.minute
    px = np.where(mm < 510, 100.0, 104.0); px = np.where(mm >= 600, 108.0, px)
    d = pd.DataFrame({'high': px + 0.5, 'low': px - 0.5, 'close': px, 'volume': 10.0, 'trade_date': pd.Timestamp('2020-01-02')}, index=idx.as_unit('ns'))
    A = pd.Series([40.0], index=[pd.Timestamp('2020-01-02')]); T = trades(d, A, [pd.Timestamp('2020-01-02')])
    assert T.arm[0] == 'ACCEPT' and T.side[0] == 1 and abs(T.x1030[0] - 0.1) < 1e-9, T
    px2 = np.where((mm >= 510) & (mm < 515), 104.0, 100.0); px2 = np.where(mm >= 600, 96.0, px2)
    T2 = trades(d.assign(close=px2, high=px2 + 0.5, low=px2 - 0.5), A, [pd.Timestamp('2020-01-02')])
    assert T2.arm[0] == 'REJECT' and T2.side[0] == -1 and abs(T2.x1030[0] - 0.1) < 1e-9, T2
    print('selftest ok')


if __name__ == '__main__':
    {'selftest': selftest, 'run': run}[sys.argv[1]]()
