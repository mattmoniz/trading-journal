#!/usr/bin/env python3
"""ES over the Eurex EURO STOXX 50 final-settlement averaging window, 11:50-12:00 CET on expiry Fridays (register row 550, prereg docs/EUREX_SETTLE_WINDOW_PREREG_20261214.md).
y = (P[12:00 CET] - P[11:50 CET]) / ADR20 on ES; counted: D x (mean expiry Friday - mean other XETR Friday) on 2021-01..2025-05-16, one-sided Welch p <= 0.05; D picked on 2016-09..2020.
Stages: selftest | counts | run.  Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/eurex_settle_window.py <stage>"""
import json, os, subprocess, sys
import numpy as np, pandas as pd
from scipy import stats as SS

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'gold_crude'), os.path.join(ROOT, 'scripts', 'quant')): sys.path.insert(0, p)
import gold_clock_times as G  # noqa: E402
import stage_ab  # noqa: E402
import clock_step as CS  # noqa: E402

FAMILY = CLAIM = 'eurex_settle_window_20261214'; PREREG, SCRIPT = 'docs/EUREX_SETTLE_WINDOW_PREREG_20261214.md', 'scripts/edge_plan/eurex_settle_window.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'eurex_settle_window'); BER = 'Europe/Berlin'; ALPHA = 0.05
WARM, PICK, CHECK = '2016-06-01', ('2016-09-12', '2020-12-31'), ('2021-01-01', '2025-05-16')
OFFS = (0, 10, 20, 50)   # minutes after 11:40 CET: 11:40, 11:50 (window start), 12:00 (window end / expiring futures close), 12:30
jd = lambda o: json.dumps(o, indent=1, default=lambda v: v.item() if hasattr(v, 'item') else str(v))   # noqa: E731


def es_spec():
    """stage_ab.spec() only knows NQ/GC/CL: same cost formula (2 ticks + both fees) on the MES row of the shared contract_specs.json."""
    m = stage_ab.SPEC['roots']['ES']['micro']; fee = stage_ab.SPEC['roots']['ES']['prop_lucid']['fee_per_side_usd']; return dict(usd=m['usd_per_point'], cost=2 * m['tick'] * m['usd_per_point'] + 2 * fee)


def sessions(code, a='2016-01-01', b='2025-12-31'):
    import exchange_calendars as xc
    return pd.DatetimeIndex(xc.get_calendar(code, start=a, end=b).sessions).tz_localize(None).normalize()


def third_fridays(sess):
    """Third Friday of each month that is itself a session of `sess` (a Friday that is closed is NOT moved: the Thursday expiry is left out)."""
    out = [pd.date_range(m.start_time, m.end_time, freq='W-FRI')[2] for m in pd.period_range(sess.min(), sess.max(), freq='M')]
    return pd.DatetimeIndex([x for x in out if x in set(sess)])


def tables(d, A, lo, hi):
    xe = sessions('XETR'); ev = third_fridays(xe); ctl = xe[(xe.dayofweek == 4) & ~xe.isin(ev)]
    mk = lambda days: CS.table(d, A.reindex(A.index[A.index.isin(days)]), BER, 11, 40, lo, hi, OFFS, fire_off=-5)   # noqa: E731
    return mk(ev), mk(ctl)


def y(T, a=10, b=20): return (T[b] - T[a]) / T.adr


def welch(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float); diff = float(a.mean() - b.mean()); se = float(np.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b)))
    t = diff / se; return dict(n_ev=int(len(a)), n_ctl=int(len(b)), diff=diff, t=t, p_one=float(SS.norm.sf(t)))


def counts():
    os.makedirs(OUT, exist_ok=True); d = CS.load('ES', WARM, CHECK[1]); A = G.adr20(d); sp = es_spec(); res = dict(cost_usd=sp['cost'])
    for nm, (lo, hi) in (('pick', PICK), ('check', CHECK)):
        Te, Tc = tables(d, A, lo, hi); se_, sc = float(y(Te).std()), float(y(Tc).std()); se = np.sqrt(se_ ** 2 / len(Te) + sc ** 2 / len(Tc))
        res[nm] = dict(expiry_fridays=int(len(Te)), other_xetr_fridays=int(len(Tc)), sd_ev=round(se_, 4), sd_ctl=round(sc, 4), mde80_one_sided_05_adr=round(2.49 * se, 4), adr_median=round(float(Te.adr.median()), 1),
                       quarterly=int(pd.DatetimeIndex(Te.index).month.isin((3, 6, 9, 12)).sum()), dst_mismatch_ET_0650=int((pd.DatetimeIndex(Te.t_fire).tz_convert('America/New_York').hour == 6).sum()))
    xe, xn = sessions('XETR'), sessions('XNYS'); tf = third_fridays(xn); res['us_expiry_fridays_europe_closed'] = [str(x.date()) for x in tf if x not in set(xe) and CHECK[0] <= str(x.date()) <= CHECK[1]]
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(jd(res))


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json')
    if os.path.exists(rp): sys.exit('refused: already run')
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, kind='EXPLORE', tests=1, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=FAMILY,
                            dataWindow=f'{PICK[0]}..{CHECK[1]} ES (+ NQ described) 1-min bars, 11:40-12:30 CET (pick described; check {CHECK[0]}..{CHECK[1]} counted)',
                            label='Row 550: ES 11:50 -> 12:00 CET on Eurex expiry Fridays minus other XETR Fridays (EURO STOXX 50 settlement window); side picked 2016-20, 1 counted test 2021-2025-05'))], cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    d = CS.load('ES', WARM, CHECK[1]); A = G.adr20(d); sp = es_spec()
    Pe, Pc = tables(d, A, *PICK); wp = welch(y(Pe), y(Pc)); D = 1.0 if wp['diff'] > 0 else -1.0
    Ce, Cc = tables(d, A, *CHECK); wc = welch(D * y(Ce), D * y(Cc)); ok = wc['p_one'] <= ALPHA and wc['diff'] > 0
    xe = D * y(Ce); xc = D * y(Cc); net = xe * Ce.adr * sp['usd'] - sp['cost']; q = pd.DatetimeIndex(Ce.index).month.isin((3, 6, 9, 12))
    dn = CS.load('NQ', WARM, CHECK[1]); An = G.adr20(dn); Ne, Nc = tables(dn, An, *CHECK); nq = welch(D * y(Ne), D * y(Nc))
    us = sessions('XNYS'); xet = sessions('XETR'); odd = third_fridays(us); odd = odd[~odd.isin(xet)]
    Ue = CS.table(d, A.reindex(A.index[A.index.isin(odd)]), BER, 11, 40, *CHECK, OFFS, fire_off=-5); us_only = dict(n=int(len(Ue)), dates=[str(x.date()) for x in Ue.index]) if len(Ue) else dict(n=0, note='no US expiry Friday with Europe closed in the check window')
    if len(Ue): us_only.update(CS.stat(D * y(Ue)))
    res = dict(look=int(open(mk).read().strip()), direction='UP in the window' if D > 0 else 'DOWN in the window', pick=wp, counted=wc, verdict='PASS' if ok else 'NOT SHOWN',
               beside=dict(ev_raw=CS.stat(xe), ctl_raw=CS.stat(xc), trade_usd=dict(gross=float((xe * Ce.adr * sp['usd']).mean()), net=float(net.mean())),
                           before_1140_1150=welch(D * y(Ce, 0, 10), D * y(Cc, 0, 10)), after_1200_1230=welch(D * y(Ce, 20, 50), D * y(Cc, 20, 50)),
                           quarterly=CS.stat(xe[q]), monthly_only=CS.stat(xe[~q]), quarterly_minus_monthly=welch(xe[q], xe[~q]), nq=nq, us_expiry_europe_closed=us_only,
                           by_year={str(k): dict(n=int(len(g)), diff=round(float(g.mean() - xc[pd.DatetimeIndex(xc.index).year == k].mean()), 4)) for k, g in xe.groupby(pd.DatetimeIndex(xe.index).year)},
                           context_described_no_verdict=CS.context(d, Ce, xe, 'VIX')))
    open(rp, 'w').write(jd(res)); print(jd(res))


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    xe = sessions('XETR', '2022-01-01', '2023-12-31'); tf = third_fridays(xe); has = lambda s: pd.Timestamp(s) in tf   # noqa: E731
    chk('2023-03-17, 06-16, 09-15, 12-15 expiry', all(has(s) for s in ('2023-03-17', '2023-06-16', '2023-09-15', '2023-12-15')))
    chk('2022-04-15 (Good Friday, XETR closed) is NOT an event', not has('2022-04-15') and pd.Timestamp('2022-04-15') not in xe)
    chk('one a month except the Good Friday month (23 in 2022-23)', len(tf) == 23)
    chk('2023-01-20 expiry (3rd Fri)', has('2023-01-20'))
    cv = lambda s: (pd.Timestamp(s).tz_localize(BER) + pd.Timedelta(hours=11, minutes=50)).tz_convert('America/New_York')   # noqa: E731
    chk('winter 2023-01-20: 11:50 CET = 05:50 ET', (cv('2023-01-20').hour, cv('2023-01-20').minute) == (5, 50))
    chk('summer 2023-06-16: 05:50 ET', cv('2023-06-16').hour == 5)
    chk('DST mismatch week 2023-03-17 (US EDT since 03-12, CET to 03-26): 06:50 ET', (cv('2023-03-17').hour, cv('2023-03-17').minute) == (6, 50))
    chk('control Fridays exclude events', not (set(xe[xe.dayofweek == 4][~xe[xe.dayofweek == 4].isin(tf)]) & set(tf)))
    w = welch(np.random.default_rng(0).normal(0.1, 0.05, 50), np.random.default_rng(1).normal(0, 0.05, 200)); chk('welch finds a planted gap', w['t'] > 5)
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'counts': counts, 'run': run}[sys.argv[1]]()
