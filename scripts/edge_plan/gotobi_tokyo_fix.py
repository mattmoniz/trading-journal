#!/usr/bin/env python3
"""NQ into the 09:55 Tokyo fix on gotobi days (register row 548, prereg docs/GOTOBI_TOKYO_FIX_NQ_PREREG_20261214.md).
y = (P[09:55 JST] - P[09:00 JST]) / ADR20; counted: D x (mean gotobi - mean non-gotobi) on 2021-01..2025-05-16, one-sided Welch p <= 0.05; D picked on 2016-09..2020.
Stages: selftest | counts | run.  Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/gotobi_tokyo_fix.py <stage>"""
import json, os, subprocess, sys
import numpy as np, pandas as pd
from scipy import stats as SS

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'gold_crude'), os.path.join(ROOT, 'scripts', 'quant')): sys.path.insert(0, p)
import gold_clock_times as G  # noqa: E402
import stage_ab  # noqa: E402
import clock_step as CS  # noqa: E402

FAMILY = CLAIM = 'gotobi_tokyo_fix_nq_20261214'; PREREG, SCRIPT = 'docs/GOTOBI_TOKYO_FIX_NQ_PREREG_20261214.md', 'scripts/edge_plan/gotobi_tokyo_fix.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'gotobi_tokyo_fix'); TKY = 'Asia/Tokyo'; ALPHA = 0.05
WARM, PICK, CHECK = '2016-06-01', ('2016-09-12', '2020-12-31'), ('2021-01-01', '2025-05-16')
OFFS = (0, 55, 120)   # minutes after 09:00 JST: 09:00, 09:55 fix, 11:00
jd = lambda o: json.dumps(o, indent=1, default=lambda v: v.item() if hasattr(v, 'item') else str(v))   # noqa: E731


def tokyo_sessions(a='2016-01-01', b='2025-12-31'):
    import exchange_calendars as xc
    return pd.DatetimeIndex(xc.get_calendar('XTKS', start=a, end=b).sessions).tz_localize(None).normalize()


def gotobi(sess):
    """Gotobi settlement dates: 5/10/15/20/25 and the 30th (or the month's last day), each moved to the previous XTKS session if not one."""
    sset = set(sess); out = set(); lo, hi = sess.min(), sess.max()
    for m in pd.period_range(lo, hi, freq='M'):
        last = m.days_in_month
        for dd in (5, 10, 15, 20, 25, min(30, last)):
            t = pd.Timestamp(year=m.year, month=m.month, day=dd)
            prev = sess[sess <= t]
            if len(prev) and t >= lo: out.add(prev[-1])
    return pd.DatetimeIndex(sorted(x for x in out if x in sset))


def tables(d, A, lo, hi):
    sess = tokyo_sessions(); g = gotobi(sess); n = sess[~sess.isin(g)]
    mk = lambda days: CS.table(d, A.reindex(A.index[A.index.isin(days)]), TKY, 9, 0, lo, hi, OFFS, fire_off=0)   # noqa: E731
    return mk(g), mk(n)


def y(T, a=0, b=55): return (T[b] - T[a]) / T.adr


def welch(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float); diff = float(a.mean() - b.mean()); se = float(np.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b)))
    t = diff / se; return dict(n_g=int(len(a)), n_non=int(len(b)), diff=diff, t=t, p_one=float(SS.norm.sf(t)))


def counts():
    os.makedirs(OUT, exist_ok=True); d = CS.load('NQ', WARM, CHECK[1]); A = G.adr20(d); sp = stage_ab.spec('NQ'); res = dict(cost_usd=sp['cost'])
    for nm, (lo, hi) in (('pick', PICK), ('check', CHECK)):
        Tg, Tn = tables(d, A, lo, hi); sg, sn = float(y(Tg).std()), float(y(Tn).std())
        se = np.sqrt(sg ** 2 / len(Tg) + sn ** 2 / len(Tn))
        res[nm] = dict(gotobi=int(len(Tg)), non=int(len(Tn)), sd_g=round(sg, 4), sd_n=round(sn, 4), mde80_one_sided_05_adr=round(2.49 * se, 4), adr_median=round(float(Tg.adr.median()), 1),
                       winter_share=round(float((pd.DatetimeIndex(Tg.t_fire).tz_convert('America/New_York').hour == 19).mean()), 3))
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(jd(res))


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json')
    if os.path.exists(rp): sys.exit('refused: already run')
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, kind='EXPLORE', tests=1, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=FAMILY,
                            dataWindow=f'{PICK[0]}..{CHECK[1]} NQ (+ ES described) 1-min bars, 09:00-11:00 Tokyo (pick described; check {CHECK[0]}..{CHECK[1]} counted)',
                            label='Row 548: NQ 09:00 -> 09:55 Tokyo on gotobi days minus other Tokyo sessions (the Tokyo fix dollar buying); side picked 2016-20, 1 counted test 2021-2025-05'))], cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    d = CS.load('NQ', WARM, CHECK[1]); A = G.adr20(d); sp = stage_ab.spec('NQ')
    Pg, Pn = tables(d, A, *PICK); wp = welch(y(Pg), y(Pn)); D = 1.0 if wp['diff'] > 0 else -1.0
    Cg, Cn = tables(d, A, *CHECK); wc = welch(D * y(Cg), D * y(Cn)); ok = wc['p_one'] <= ALPHA and wc['diff'] > 0
    xg = D * y(Cg); net = xg * Cg.adr * sp['usd'] - sp['cost']
    after = welch(D * y(Cg, 55, 120), D * y(Cn, 55, 120))
    dd = pd.DatetimeIndex(Cg.index).day; me = dd >= 28
    try:
        de = CS.load('ES', WARM, CHECK[1]); Ae = G.adr20(de); Eg, En = tables(de, Ae, *CHECK); es = welch(D * y(Eg), D * y(En))
    except Exception as e: es = dict(error=str(e)[:200])
    res = dict(look=int(open(mk).read().strip()), direction='UP into the fix' if D > 0 else 'DOWN into the fix', pick=wp, counted=wc, verdict='PASS' if ok else 'NOT SHOWN',
               beside=dict(gotobi_raw=CS.stat(xg), non_raw=CS.stat(D * y(Cn)), trade_usd=dict(gross=float((xg * Cg.adr * sp['usd']).mean()), net=float(net.mean())),
                           after_fix_0955_1100=after, month_end=CS.stat(xg[me]), other_gotobi=CS.stat(xg[~me]), es=es,
                           by_year={str(k): dict(n=int(len(g)), diff=round(float(g.mean() - (D * y(Cn))[pd.DatetimeIndex(Cn.index).year == k].mean()), 4)) for k, g in xg.groupby(pd.DatetimeIndex(xg.index).year)},
                           context_described_no_verdict=CS.context(d, Cg, xg, 'VXN')))
    open(rp, 'w').write(jd(res)); print(jd(res))


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    sess = tokyo_sessions('2023-01-01', '2023-12-31'); g = gotobi(sess)
    chk('2023-01-05 (Thu) is gotobi', pd.Timestamp('2023-01-05') in g)
    chk('2023-02-05 (Sun) moves to Fri 2023-02-03', pd.Timestamp('2023-02-03') in g and pd.Timestamp('2023-02-05') not in g)
    chk('Feb month-end = 28th (Tue)', pd.Timestamp('2023-02-28') in g)
    chk('2023-04-30 (Sun) moves to Fri 04-28', pd.Timestamp('2023-04-28') in g)
    chk('2023-01-10 (Tue) gotobi; 01-09 (holiday Coming of Age) not a session', pd.Timestamp('2023-01-10') in g and pd.Timestamp('2023-01-09') not in sess)
    chk('about 6 a month', 60 <= len(g) <= 75)
    base = (pd.Timestamp('2023-01-05').tz_localize(TKY) + pd.Timedelta(hours=9)).tz_convert('America/New_York')
    chk('09:00 JST on 01-05 = 19:00 ET 01-04', base.hour == 19 and base.day == 4)
    b2 = (pd.Timestamp('2023-07-05').tz_localize(TKY) + pd.Timedelta(hours=9)).tz_convert('America/New_York'); chk('summer: 20:00 ET', b2.hour == 20)
    w = welch(np.r_[np.ones(50) * 0.1 + np.random.default_rng(0).normal(0, 0.05, 50)], np.random.default_rng(1).normal(0, 0.05, 500)); chk('welch finds a planted gap', w['t'] > 5)
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'counts': counts, 'run': run}[sys.argv[1]]()
