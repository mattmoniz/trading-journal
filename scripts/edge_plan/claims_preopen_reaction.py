#!/usr/bin/env python3
"""ES after the Thursday 08:30 jobless-claims release, held 09:01 -> 10:00 (register row 553, prereg docs/CLAIMS_PREOPEN_REACTION_PREREG_20261214.md).
x = sign(P[09:00]-P[08:30]) x (P[10:00]-P[09:01]) / ADR20; counted D x (mean claims day - mean Tuesday), 2021..2025-05-16, one-sided Welch 0.05; D picked 2016-09..2020.
Stages: selftest | counts | run.  Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/claims_preopen_reaction.py <stage>"""
import json, os, subprocess, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'gold_crude'), os.path.join(ROOT, 'scripts', 'quant')): sys.path.insert(0, p)
import gold_clock_times as G  # noqa: E402
import clock_step as CS  # noqa: E402
import gotobi_tokyo_fix as GT  # noqa: E402   welch()
import eurex_settle_window as EW  # noqa: E402   es_spec()
import vix_settle_morning as VS  # noqa: E402   ny_sessions()

FAMILY = CLAIM = 'claims_preopen_reaction_20261214'; PREREG, SCRIPT = 'docs/CLAIMS_PREOPEN_REACTION_PREREG_20261214.md', 'scripts/edge_plan/claims_preopen_reaction.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'claims_preopen_reaction'); NY = 'America/New_York'; ALPHA = 0.05
WARM, PICK, CHECK = '2016-06-01', ('2016-09-12', '2020-12-31'), ('2021-01-01', '2025-05-16')
OFFS = (0, 30, 31, 59, 90, 150)   # minutes after 08:30: 08:30, 09:00, 09:01 entry, 09:29, 10:00 exit, 11:00
ENTRY, EXIT = 31, 90
welch = GT.welch


def claims_days(sess):
    """Every XNYS Thursday; a non-session Thursday moves to the Wednesday before (if that is a session)."""
    sset = set(sess); out = []
    for th in pd.date_range(sess.min(), sess.max(), freq='W-THU'):
        if th in sset: out.append(th)
        elif (th - pd.Timedelta(days=1)) in sset: out.append(th - pd.Timedelta(days=1))
    return pd.DatetimeIndex(out)


def tables(d, A, lo, hi):
    sess = VS.ny_sessions(); ev = claims_days(sess); ctl = sess[(sess.dayofweek == 1) & ~sess.isin(ev)]
    mk = lambda days: CS.table(d, A.reindex(A.index[A.index.isin(days)]), NY, 8, 30, lo, hi, OFFS, fire_off=ENTRY - 1)   # noqa: E731
    return mk(ev), mk(ctl)


def x(T, a=ENTRY, b=EXIT):
    r = T[30] - T[0]; s = np.sign(r); return (s * (T[b] - T[a]) / T.adr)[s != 0]


def counts():
    os.makedirs(OUT, exist_ok=True); d = CS.load('ES', WARM, CHECK[1]); A = G.adr20(d); res = dict(cost_usd=EW.es_spec()['cost'])
    for nm, (lo, hi) in (('pick', PICK), ('check', CHECK)):
        Te, Tc = tables(d, A, lo, hi); se_, sc_ = float(((Te[EXIT] - Te[ENTRY]) / Te.adr).std()), float(((Tc[EXIT] - Tc[ENTRY]) / Tc.adr).std())
        res[nm] = dict(events=int(len(Te)), control=int(len(Tc)), zero_reaction=int(((Te[30] - Te[0]) == 0).sum()), sd_e=round(se_, 4), sd_c=round(sc_, 4),
                       mde80_one_sided_05_adr=round(2.49 * np.sqrt(se_ ** 2 / len(Te) + sc_ ** 2 / len(Tc)), 4), adr_median=round(float(Te.adr.median()), 1))
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json')
    if os.path.exists(rp): sys.exit('refused: already run')
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, kind='EXPLORE', tests=1, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=FAMILY,
                            dataWindow=f'{PICK[0]}..{CHECK[1]} ES (+ NQ described) 1-min bars 08:30-11:00 (pick described; check {CHECK[0]}..{CHECK[1]} counted)',
                            label='Row 553: ES with / against the 08:30-09:00 reaction to the Thursday jobless-claims release, 09:01 -> 10:00, minus Tuesdays; side picked 2016-20, 1 counted test 2021-2025-05'))], cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    d = CS.load('ES', WARM, CHECK[1]); A = G.adr20(d); sp = EW.es_spec()
    Pe, Pc = tables(d, A, *PICK); wp = welch(x(Pe), x(Pc)); D = 1.0 if wp['diff'] > 0 else -1.0
    Ce, Cc = tables(d, A, *CHECK); xe, xc = D * x(Ce), D * x(Cc); wc = welch(xe, xc); ok = wc['p_one'] <= ALPHA and wc['diff'] > 0
    adr = Ce.adr.reindex(xe.index); net = xe * adr * sp['usd'] - sp['cost']
    rab = ((Ce[30] - Ce[0]) / Ce.adr).abs().reindex(xe.index); big = rab > rab.median()
    try:
        dn = CS.load('NQ', WARM, CHECK[1]); An = G.adr20(dn); Ne, Nc = tables(dn, An, *CHECK); nq = welch(D * x(Ne), D * x(Nc))
    except Exception as e: nq = dict(error=str(e)[:200])
    res = dict(look=int(open(mk).read().strip()), direction='WITH the reaction' if D > 0 else 'AGAINST the reaction', pick=wp, counted=wc, verdict='PASS' if ok else 'NOT SHOWN',
               beside=dict(event_raw=CS.stat(xe), control_raw=CS.stat(xc), mes_usd=dict(gross=float((xe * adr * sp['usd']).mean()), net=float(net.mean())),
                           exit_0929=welch(D * x(Ce, ENTRY, 59), D * x(Cc, ENTRY, 59)), exit_1100=welch(D * x(Ce, ENTRY, 150), D * x(Cc, ENTRY, 150)),
                           big_half=CS.stat(xe[big]), small_half=CS.stat(xe[~big]), nq=nq,
                           by_year={str(k): dict(n=int(len(g)), mean=round(float(g.mean()), 4)) for k, g in xe.groupby(pd.DatetimeIndex(xe.index).year)},
                           context_described_no_verdict=CS.context(d, Ce.reindex(xe.index), xe, 'VIX')))
    open(rp, 'w').write(json.dumps(res, indent=1, default=float)); print(json.dumps(res, indent=1, default=float))


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    ev = claims_days(VS.ny_sessions('2018-01-01', '2024-12-31'))
    chk('Thanksgiving 2018-11-22 moves to Wed 11-21', pd.Timestamp('2018-11-21') in ev and pd.Timestamp('2018-11-22') not in ev)
    chk('July 4 2019 (Thu) moves to Wed 07-03', pd.Timestamp('2019-07-03') in ev)
    chk('Christmas 2025? not in range; 2020-12-24 Thu (a session) kept', pd.Timestamp('2020-12-24') in ev)
    chk('an ordinary Thursday 2023-03-09 kept', pd.Timestamp('2023-03-09') in ev)
    chk('about 52 a year', 50 <= sum(ev.year == 2023) <= 53)
    T = pd.DataFrame({0: [100.0, 100.0, 100.0], 30: [101.0, 99.0, 100.0], 31: [101.0, 99.0, 100.0], 90: [103.0, 98.0, 100.0], 'adr': [10.0, 10.0, 10.0]})
    xx = x(T); chk('x: with up = +0.2, with down = +0.1, zero reaction dropped', len(xx) == 2 and abs(xx.iloc[0] - 0.2) < 1e-12 and abs(xx.iloc[1] - 0.1) < 1e-12)
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'counts': counts, 'run': run}[sys.argv[1]]()
