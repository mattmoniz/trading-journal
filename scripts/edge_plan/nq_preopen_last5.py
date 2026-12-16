#!/usr/bin/env python3
"""NQ 09:25 -> 09:30 with / against the overnight move (register row 554, prereg docs/NQ_PREOPEN_LAST5_PREREG_20261214.md).
y = sign(P[09:25] - P[prev 16:00]) x (P[09:30] - P[09:25]) / ADR20; D picked 2016-09..2020; counted 2021..2025-05-16, one-sided p <= 0.05.
Stages: selftest | counts | run.  Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/nq_preopen_last5.py <stage>"""
import json, os, subprocess, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'gold_crude'), os.path.join(ROOT, 'scripts', 'quant')): sys.path.insert(0, p)
import gold_clock_times as G  # noqa: E402
import stage_ab  # noqa: E402
import clock_step as CS  # noqa: E402
import eurex_settle_window as EW  # noqa: E402   es_spec()
import vix_settle_morning as VS  # noqa: E402   ny_sessions()

FAMILY = CLAIM = 'nq_preopen_last5_20261214'; PREREG, SCRIPT = 'docs/NQ_PREOPEN_LAST5_PREREG_20261214.md', 'scripts/edge_plan/nq_preopen_last5.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'nq_preopen_last5'); NY = 'America/New_York'; ALPHA = 0.05
WARM, PICK, CHECK = '2016-06-01', ('2016-09-12', '2020-12-31'), ('2021-01-01', '2025-05-16')
OFFS = (-10, -5, 0, 5)   # minutes after 09:25: 09:15, 09:20, 09:25, 09:30


def table(d, A, lo, hi):
    """Sessions in [lo, hi] with ADR20: P at 09:15/09:20/09:25/09:30 and the previous XNYS session's P[16:00]."""
    sess = VS.ny_sessions(); days = sess[(sess >= pd.Timestamp(lo)) & (sess <= pd.Timestamp(hi))]
    prev = pd.Series(sess[:-1], index=sess[1:]).reindex(days)
    T = CS.table(d, A.reindex(A.index[A.index.isin(days)]), NY, 9, 25, lo, hi, OFFS, fire_off=0)
    pv = pd.DatetimeIndex(prev.reindex(T.index).to_numpy())
    T['pc'] = G.price_at(d, (pv.tz_localize(NY) + pd.Timedelta(hours=16)).tz_convert('UTC'))
    return T.dropna(subset=['pc'])


def y(T, a=0, b=5, ref=0):
    g = np.sign(T[ref] - T.pc); return (g * (T[b] - T[a]) / T.adr)[g != 0]


def counts():
    os.makedirs(OUT, exist_ok=True); d = CS.load('NQ', WARM, CHECK[1]); A = G.adr20(d); sp = stage_ab.spec('NQ'); res = dict(cost_usd=sp['cost'])
    for nm, (lo, hi) in (('pick', PICK), ('check', CHECK)):
        T = table(d, A, lo, hi); sd = float(((T[5] - T[0]) / T.adr).std())
        res[nm] = dict(days=int(len(T)), sd_adr=round(sd, 4), mde80_one_sided_05_adr=round(2.49 * sd / np.sqrt(len(T)), 4), adr_median=round(float(T.adr.median()), 1),
                       cost_adr=round(float(sp['cost'] / sp['usd'] / T.adr.median()), 4))
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json')
    if os.path.exists(rp): sys.exit('refused: already run')
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, kind='EXPLORE', tests=1, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=FAMILY,
                            dataWindow=f'{PICK[0]}..{CHECK[1]} NQ (+ ES described) 1-min bars 09:15-09:30 + prior 16:00 (pick described; check {CHECK[0]}..{CHECK[1]} counted)',
                            label='Row 554: NQ 09:25 -> 09:30 with / against the overnight move, into the opening auction; side picked 2016-20, 1 counted test 2021-2025-05'))], cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    d = CS.load('NQ', WARM, CHECK[1]); A = G.adr20(d); sp = stage_ab.spec('NQ')
    Tp = table(d, A, *PICK); yp = y(Tp); D = 1.0 if yp.mean() > 0 else -1.0
    Tc = table(d, A, *CHECK); x = D * y(Tc); c = CS.stat(x); ok = c.get('p_one', 1) <= ALPHA and c.get('mean', 0) > 0
    adr = Tc.adr.reindex(x.index); net = x * adr * sp['usd'] - sp['cost']
    gap = ((Tc[0] - Tc.pc) / Tc.adr).abs().reindex(x.index); big = gap > gap.median()
    try:
        de = CS.load('ES', WARM, CHECK[1]); Ae = G.adr20(de); Te = table(de, Ae, *CHECK); es = CS.stat(D * y(Te))
    except Exception as e: es = dict(error=str(e)[:200])
    res = dict(look=int(open(mk).read().strip()), direction='WITH the overnight move' if D > 0 else 'AGAINST the overnight move', pick=CS.stat(D * yp), counted=c,
               verdict='PASS' if ok else 'NOT SHOWN',
               beside=dict(unconditional_0925_0930=CS.stat((Tc[5] - Tc[0]) / Tc.adr), placebo_0915_0920=CS.stat(D * y(Tc, -10, -5, -10)),
                           es=es, big_gap_half=CS.stat(x[big]), small_gap_half=CS.stat(x[~big]),
                           mnq_usd=dict(gross=float((x * adr * sp['usd']).mean()), net=float(net.mean()), t_net=float(CS.stat(net)['t'])),
                           by_year={str(k): dict(n=int(len(g)), mean=round(float(g.mean()), 4)) for k, g in x.groupby(pd.DatetimeIndex(x.index).year)},
                           context_described_no_verdict=CS.context(d, Tc.reindex(x.index), x, 'VXN')))
    open(rp, 'w').write(json.dumps(res, indent=1, default=float)); print(json.dumps(res, indent=1, default=float))


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    T = pd.DataFrame({-10: [100.0] * 3, -5: [100.0] * 3, 0: [102.0, 98.0, 100.0], 5: [103.0, 97.0, 101.0], 'pc': [100.0, 100.0, 100.0], 'adr': [10.0] * 3})
    yy = y(T); chk('y: up night +1 -> +0.1; down night -1 -> +0.1; flat night dropped', len(yy) == 2 and np.allclose(yy.to_numpy(), [0.1, 0.1]))
    b = (pd.Timestamp('2023-03-10').tz_localize(NY) + pd.Timedelta(hours=9, minutes=25)).tz_convert('UTC'); chk('09:25 New York = 14:25 UTC in winter', b.hour == 14 and b.minute == 25)
    sess = VS.ny_sessions('2023-01-01', '2023-12-31'); prev = pd.Series(sess[:-1], index=sess[1:])
    chk('previous session of Tue 2023-01-03 is Fri 2022-12-30 (not in range) / of Wed 01-04 is Tue 01-03', prev.loc[pd.Timestamp('2023-01-04')] == pd.Timestamp('2023-01-03'))
    chk('previous session of Mon 2023-01-17 skips MLK day to Fri 01-13', prev.loc[pd.Timestamp('2023-01-17')] == pd.Timestamp('2023-01-13'))
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'counts': counts, 'run': run}[sys.argv[1]]()
