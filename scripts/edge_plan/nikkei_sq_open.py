#!/usr/bin/env python3
"""NQ over the Tokyo opening auction on Nikkei 225 SQ days (register row 549, prereg docs/NIKKEI_SQ_OPEN_PREREG_20261214.md).
y = (P[09:30 JST] - P[09:00 JST]) / ADR20; counted: D x (mean SQ day - mean other XTKS Friday) on 2021-01..2025-05-16, one-sided Welch p <= 0.05; D picked on 2016-09..2020.
Stages: selftest | counts | run.  Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/nikkei_sq_open.py <stage>"""
import json, os, subprocess, sys
import numpy as np, pandas as pd
from scipy import stats as SS

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'gold_crude'), os.path.join(ROOT, 'scripts', 'quant')): sys.path.insert(0, p)
import gold_clock_times as G  # noqa: E402
import stage_ab  # noqa: E402
import clock_step as CS  # noqa: E402

FAMILY = CLAIM = 'nikkei_sq_open_20261214'; PREREG, SCRIPT = 'docs/NIKKEI_SQ_OPEN_PREREG_20261214.md', 'scripts/edge_plan/nikkei_sq_open.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'nikkei_sq_open'); TKY = 'Asia/Tokyo'; ALPHA = 0.05
WARM, PICK, CHECK = '2016-06-01', ('2016-09-12', '2020-12-31'), ('2021-01-01', '2025-05-16')
OFFS = (0, 30, 120)   # minutes after 09:00 JST: 09:00 open, 09:30, 11:00
jd = lambda o: json.dumps(o, indent=1, default=lambda v: v.item() if hasattr(v, 'item') else str(v))   # noqa: E731


def tokyo_sessions(a='2016-01-01', b='2025-12-31'):
    import exchange_calendars as xc
    return pd.DatetimeIndex(xc.get_calendar('XTKS', start=a, end=b).sessions).tz_localize(None).normalize()


def sq_days(sess):
    """JPX Nikkei 225 SQ day: last trading day = business day before the 2nd Friday (2nd Friday not a business day: the one before it); SQ day = the business day after the last trading day."""
    out = []
    for m in pd.period_range(sess.min(), sess.max(), freq='M'):
        fr = pd.date_range(m.start_time, m.end_time, freq='W-FRI'); f2 = fr[1]
        f2 = sess[sess <= f2][-1]                      # 2nd Friday, or the business day before it
        ltd = sess[sess < f2][-1]; out.append(sess[sess > ltd][0])
    return pd.DatetimeIndex(sorted(set(x for x in out if sess.min() < x)))


def tables(d, A, lo, hi):
    sess = tokyo_sessions(); sq = sq_days(sess); fri = sess[(sess.dayofweek == 4) & ~sess.isin(sq)]
    mk = lambda days: CS.table(d, A.reindex(A.index[A.index.isin(days)]), TKY, 9, 0, lo, hi, OFFS, fire_off=0)   # noqa: E731
    return mk(sq), mk(fri)


def y(T, a=0, b=30): return (T[b] - T[a]) / T.adr


def welch(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float); diff = float(a.mean() - b.mean()); se = float(np.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b)))
    t = diff / se; return dict(n_ev=int(len(a)), n_ctl=int(len(b)), diff=diff, t=t, p_one=float(SS.norm.sf(t)))


def counts():
    os.makedirs(OUT, exist_ok=True); d = CS.load('NQ', WARM, CHECK[1]); A = G.adr20(d); sp = stage_ab.spec('NQ'); res = dict(cost_usd=sp['cost'])
    for nm, (lo, hi) in (('pick', PICK), ('check', CHECK)):
        Te, Tc = tables(d, A, lo, hi); se_, sc = float(y(Te).std()), float(y(Tc).std()); se = np.sqrt(se_ ** 2 / len(Te) + sc ** 2 / len(Tc))
        res[nm] = dict(sq_days=int(len(Te)), other_fridays=int(len(Tc)), sd_sq=round(se_, 4), sd_ctl=round(sc, 4), mde80_one_sided_05_adr=round(2.49 * se, 4), adr_median=round(float(Te.adr.median()), 1),
                       quarterly_sq=int(pd.DatetimeIndex(Te.index).month.isin((3, 6, 9, 12)).sum()))
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(jd(res))


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json')
    if os.path.exists(rp): sys.exit('refused: already run')
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, kind='EXPLORE', tests=1, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=FAMILY,
                            dataWindow=f'{PICK[0]}..{CHECK[1]} NQ (+ ES described) 1-min bars, 09:00-11:00 Tokyo (pick described; check {CHECK[0]}..{CHECK[1]} counted)',
                            label='Row 549: NQ 09:00 -> 09:30 Tokyo on Nikkei 225 SQ days minus other XTKS Fridays (the SQ opening auction); side picked 2016-20, 1 counted test 2021-2025-05'))], cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    d = CS.load('NQ', WARM, CHECK[1]); A = G.adr20(d); sp = stage_ab.spec('NQ')
    Pe, Pc = tables(d, A, *PICK); wp = welch(y(Pe), y(Pc)); D = 1.0 if wp['diff'] > 0 else -1.0
    Ce, Cc = tables(d, A, *CHECK); wc = welch(D * y(Ce), D * y(Cc)); ok = wc['p_one'] <= ALPHA and wc['diff'] > 0
    xe = D * y(Ce); xc = D * y(Cc); net = xe * Ce.adr * sp['usd'] - sp['cost']; q = pd.DatetimeIndex(Ce.index).month.isin((3, 6, 9, 12))
    try:
        de = CS.load('ES', WARM, CHECK[1]); Ae = G.adr20(de); Ee, Ec = tables(de, Ae, *CHECK); es = welch(D * y(Ee), D * y(Ec))
    except Exception as e: es = dict(error=str(e)[:200])
    res = dict(look=int(open(mk).read().strip()), direction='UP over the open' if D > 0 else 'DOWN over the open', pick=wp, counted=wc, verdict='PASS' if ok else 'NOT SHOWN',
               beside=dict(sq_raw=CS.stat(xe), ctl_raw=CS.stat(xc), trade_usd=dict(gross=float((xe * Ce.adr * sp['usd']).mean()), net=float(net.mean())),
                           quarterly=CS.stat(xe[q]), other_months=CS.stat(xe[~q]), quarterly_minus_other=welch(xe[q], xe[~q]),
                           after_0930_1100=welch(D * y(Ce, 30, 120), D * y(Cc, 30, 120)), es=es,
                           by_year={str(k): dict(n=int(len(g)), diff=round(float(g.mean() - xc[pd.DatetimeIndex(xc.index).year == k].mean()), 4)) for k, g in xe.groupby(pd.DatetimeIndex(xe.index).year)},
                           context_described_no_verdict=CS.context(d, Ce, xe, 'VXN')))
    open(rp, 'w').write(jd(res)); print(jd(res))


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    sess = tokyo_sessions('2022-01-01', '2023-12-31'); sq = sq_days(sess); has = lambda s: pd.Timestamp(s) in sq   # noqa: E731
    chk('2023-03-10 (2nd Fri) SQ', has('2023-03-10')); chk('2023-06-09 SQ', has('2023-06-09')); chk('2023-09-08 SQ', has('2023-09-08')); chk('2023-12-08 SQ', has('2023-12-08'))
    chk('2023-01-13 (2nd Fri) SQ', has('2023-01-13'))
    chk('2022-01-14 (2nd Fri) SQ', has('2022-01-14'))
    hol = pd.Timestamp('2023-07-14') in sess; chk('2023-07-14 SQ (2nd Fri a session)', has('2023-07-14') and hol)
    chk('2022-02-11 (National Foundation Day, 2nd Fri) shifts to Thu 02-10', has('2022-02-10') and not has('2022-02-11') and pd.Timestamp('2022-02-11') not in sess)
    chk('one SQ a month (2023)', len([x for x in sq if x.year == 2023]) == 12)
    base = (pd.Timestamp('2023-01-13').tz_localize(TKY) + pd.Timedelta(hours=9)).tz_convert('America/New_York'); chk('winter: 09:00 JST 01-13 = 19:00 ET 01-12', base.hour == 19 and base.day == 12)
    b2 = (pd.Timestamp('2023-07-14').tz_localize(TKY) + pd.Timedelta(hours=9)).tz_convert('America/New_York'); chk('summer: 20:00 ET', b2.hour == 20)
    chk('control excludes SQ days', not (set(sess[(sess.dayofweek == 4) & ~sess.isin(sq)]) & set(sq)))
    w = welch(np.random.default_rng(0).normal(0.1, 0.05, 50), np.random.default_rng(1).normal(0, 0.05, 200)); chk('welch finds a planted gap', w['t'] > 5)
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'counts': counts, 'run': run}[sys.argv[1]]()
