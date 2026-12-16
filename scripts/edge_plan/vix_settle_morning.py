#!/usr/bin/env python3
"""ES in the hour after the VIX settlement auction (register row 551, prereg docs/VIX_SETTLE_MORNING_PREREG_20261214.md).
y = (P[10:30] - P[09:35]) / ADR20 on ES; counted: D x (mean VIX-settlement Wednesday - mean other Wednesday), 2021..2025-05-16, one-sided Welch p <= 0.05; D picked 2016-09..2020.
Stages: selftest | counts | run.  Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/vix_settle_morning.py <stage>"""
import json, os, subprocess, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'gold_crude'), os.path.join(ROOT, 'scripts', 'quant')): sys.path.insert(0, p)
import gold_clock_times as G  # noqa: E402
import clock_step as CS  # noqa: E402
import gotobi_tokyo_fix as GT  # noqa: E402   welch()
import eurex_settle_window as EW  # noqa: E402   es_spec()

FAMILY = CLAIM = 'vix_settle_morning_20261214'; PREREG, SCRIPT = 'docs/VIX_SETTLE_MORNING_PREREG_20261214.md', 'scripts/edge_plan/vix_settle_morning.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'vix_settle_morning'); NY = 'America/New_York'; ALPHA = 0.05
WARM, PICK, CHECK = '2016-06-01', ('2016-09-12', '2020-12-31'), ('2021-01-01', '2025-05-16')
OFFS = (0, 5, 15, 60, 150)   # minutes after 09:30: 09:30, 09:35, 09:45, 10:30, 12:00
welch = GT.welch


def ny_sessions(a='2016-01-01', b='2026-03-31'):
    import exchange_calendars as xc
    return pd.DatetimeIndex(xc.get_calendar('XNYS', start=a, end=b).sessions).tz_localize(None).normalize()


def vix_settle_days(sess):
    """30 days before the next month's 3rd Friday (that Friday not a session: 30 days before the session before it); a non-session Wednesday moves to the session before."""
    out = set()
    for m in pd.period_range(sess.min(), sess.max() - pd.Timedelta(days=40), freq='M'):
        nxt = m + 1; f3 = pd.date_range(nxt.start_time, nxt.end_time, freq='W-FRI')[2]
        if f3 not in set(sess): f3 = sess[sess < f3][-1]
        w = f3 - pd.Timedelta(days=30)
        if w not in set(sess): w = sess[sess < w][-1]
        out.add(w)
    return pd.DatetimeIndex(sorted(out))


def tables(d, A, lo, hi):
    sess = ny_sessions(); ev = vix_settle_days(sess); ctl = sess[(sess.dayofweek == 2) & ~sess.isin(ev)]
    mk = lambda days: CS.table(d, A.reindex(A.index[A.index.isin(days)]), NY, 9, 30, lo, hi, OFFS, fire_off=5)   # noqa: E731
    return mk(ev), mk(ctl)


def y(T, a=5, b=60): return (T[b] - T[a]) / T.adr


def counts():
    os.makedirs(OUT, exist_ok=True); d = CS.load('ES', WARM, CHECK[1]); A = G.adr20(d); res = dict(cost_usd=EW.es_spec()['cost'])
    for nm, (lo, hi) in (('pick', PICK), ('check', CHECK)):
        Te, Tc = tables(d, A, lo, hi); se_, sc_ = float(y(Te).std()), float(y(Tc).std())
        res[nm] = dict(events=int(len(Te)), control=int(len(Tc)), sd_e=round(se_, 4), sd_c=round(sc_, 4), mde80_one_sided_05_adr=round(2.49 * np.sqrt(se_ ** 2 / len(Te) + sc_ ** 2 / len(Tc)), 4))
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json')
    if os.path.exists(rp): sys.exit('refused: already run')
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, kind='EXPLORE', tests=1, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=FAMILY,
                            dataWindow=f'{PICK[0]}..{CHECK[1]} ES (+ NQ described) 1-min bars 09:30-12:00 (pick described; check {CHECK[0]}..{CHECK[1]} counted)',
                            label='Row 551: ES 09:35 -> 10:30 on VIX settlement Wednesdays minus other Wednesdays; side picked 2016-20, 1 counted test 2021-2025-05'))], cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    d = CS.load('ES', WARM, CHECK[1]); A = G.adr20(d); sp = EW.es_spec()
    Pe, Pc = tables(d, A, *PICK); wp = welch(y(Pe), y(Pc)); D = 1.0 if wp['diff'] > 0 else -1.0
    Ce, Cc = tables(d, A, *CHECK); wc = welch(D * y(Ce), D * y(Cc)); ok = wc['p_one'] <= ALPHA and wc['diff'] > 0
    xe = D * y(Ce); net = xe * Ce.adr * sp['usd'] - sp['cost']
    try:
        dn = CS.load('NQ', WARM, CHECK[1]); An = G.adr20(dn); Ne, Nc = tables(dn, An, *CHECK); nq = welch(D * y(Ne), D * y(Nc))
    except Exception as e: nq = dict(error=str(e)[:200])
    res = dict(look=int(open(mk).read().strip()), direction='UP after the auction' if D > 0 else 'DOWN after the auction', pick=wp, counted=wc, verdict='PASS' if ok else 'NOT SHOWN',
               beside=dict(event_raw=CS.stat(xe), control_raw=CS.stat(D * y(Cc)), auction_0930_0945=welch(D * y(Ce, 0, 15), D * y(Cc, 0, 15)),
                           later_1030_1200=welch(D * y(Ce, 60, 150), D * y(Cc, 60, 150)), nq=nq, mes_usd=dict(gross=float((xe * Ce.adr * sp['usd']).mean()), net=float(net.mean())),
                           by_year={str(k): dict(n=int(len(g)), mean=round(float(g.mean()), 4)) for k, g in xe.groupby(pd.DatetimeIndex(xe.index).year)},
                           context_described_no_verdict=CS.context(d, Ce, xe, 'VIX')))
    open(rp, 'w').write(json.dumps(res, indent=1, default=float)); print(json.dumps(res, indent=1, default=float))


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    ev = vix_settle_days(ny_sessions('2018-01-01', '2026-03-31'))
    for s in ('2018-02-14', '2020-03-18', '2022-06-15', '2023-12-20', '2024-11-20', '2025-01-22'):
        chk(f'known VIX settlement {s}', pd.Timestamp(s) in ev)
    chk('2019-04-17 (Good Friday 04-19 shifts the May base? no: May 3rd Fri 05-17 -> 04-17)', pd.Timestamp('2019-04-17') in ev)
    chk('all Wednesdays or holiday-shifted earlier', ((ev.dayofweek == 2) | (ev.dayofweek == 1)).all())
    chk('12 a year', sum(ev.year == 2023) == 12)
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'counts': counts, 'run': run}[sys.argv[1]]()
