#!/usr/bin/env python3
"""NQ after the 13:00 Treasury auction result (register row 544, prereg docs/NQ_AUCTION_REACTION_PREREG_20261214.md). r = P[13:15] - P[13:00]; y = sign(r) x (P[15:49] - P[13:16]) / ADR20.
PICK 2016-09-12..2019-12-31 sets D; CHECK 2020-01-01..2025-05-16 counted. Auction days by zn_auction_concession.auction_days() (hr-022). Stages: selftest | counts | run."""
import json, os, subprocess, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'quant'), os.path.join(ROOT, 'scripts', 'gold_crude')): sys.path.insert(0, p)
import gold_clock_times as G  # noqa: E402
import stage_ab  # noqa: E402
import validate as QV  # noqa: E402
import clock_step as CS  # noqa: E402
import zn_auction_concession as ZA  # noqa: E402

FAMILY = CLAIM = 'nq_auction_reaction_20261214'; PREREG, SCRIPT = 'docs/NQ_AUCTION_REACTION_PREREG_20261214.md', 'scripts/edge_plan/nq_auction_reaction.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'nq_auction_reaction'); NY = 'America/New_York'; ALPHA = 0.05
WARM, PICK, CHECK = '2016-06-01', ('2016-09-12', '2019-12-31'), ('2020-01-01', '2025-05-16')
OFFS = (0, 15, 16, 60, 120, 169)     # minutes after 13:00: 13:00, 13:15, 13:16 entry, 14:00, 15:00, 15:49 exit
jd = lambda o: json.dumps(o, indent=1, default=lambda v: v.item() if hasattr(v, 'item') else str(v))   # noqa: E731


def table(d, A, days, lo, hi):
    days = pd.DatetimeIndex(days); return CS.table(d, A.reindex(A.index[A.index.isin(days)]), NY, 13, 0, lo, hi, OFFS, fire_off=-15)


def outcome(T, D=1.0, ex=169):
    r = T[15] - T[0]; s = np.sign(r); keep = s != 0
    return (D * s * (T[ex] - T[16]) / T.adr)[keep], keep


def days_sets(A):
    auc = pd.DatetimeIndex(sorted(ZA.auction_days())); allw = pd.DatetimeIndex(A.index[A.notna()]); allw = allw[allw.weekday < 5]
    return auc, allw[~allw.isin(auc)]


def counts():
    os.makedirs(OUT, exist_ok=True); d = CS.load('NQ', WARM, CHECK[1]); A = G.adr20(d); auc, _ = days_sets(A); sp = stage_ab.spec('NQ'); res = dict(cost_usd=sp['cost'])
    for nm, (lo, hi) in (('pick', PICK), ('check', CHECK)):
        T = table(d, A, auc, lo, hi); hold = (T[169] - T[16]) / T.adr; sd = float(hold.std())
        res[nm] = dict(days=int(len(T)), hold_sd_adr=round(sd, 4), mde80_one_sided_05_adr=round(2.49 * sd / np.sqrt(len(T)), 4), adr_median_pts=round(float(T.adr.median()), 1),
                       cost_adr=round(float(sp['cost'] / sp['usd'] / T.adr.median()), 4))
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(jd(res))


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json')
    if os.path.exists(rp): sys.exit('refused: already run')
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, kind='EXPLORE', tests=1, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=FAMILY,
                            dataWindow=f'{PICK[0]}..{CHECK[1]} NQ (+ ES described) 1-min bars (pick described; check {CHECK[0]}..{CHECK[1]} counted)',
                            label='Row 544: NQ with / against the 13:00-13:15 reaction to the Treasury auction result, 13:16 -> 15:49; side picked on 2016-19, 1 counted test on 2020-2025-05'))], cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    d = CS.load('NQ', WARM, CHECK[1]); A = G.adr20(d); auc, ctl = days_sets(A); sp = stage_ab.spec('NQ')
    Tp = table(d, A, auc, *PICK); yp, kp = outcome(Tp); D = 1.0 if yp.mean() > 0 else -1.0
    Tc = table(d, A, auc, *CHECK); x, kc = outcome(Tc, D); c = CS.stat(x); Tk = Tc[kc]; net = x * Tk.adr * sp['usd'] - sp['cost']
    ok = c.get('p_one', 1) <= ALPHA and c.get('mean', 0) > 0
    Tq = table(d, A, ctl, *CHECK); xq, _ = outcome(Tq, D); pq = CS.stat(xq); diff = float(x.mean() - xq.mean()); se = float(np.sqrt(x.var() / len(x) + xq.var() / len(xq)))
    rp_ = ((Tp[15] - Tp[0]) / Tp.adr).abs()[kp]; q1, q2 = float(rp_.quantile(1 / 3)), float(rp_.quantile(2 / 3)); ra = ((Tk[15] - Tk[0]) / Tk.adr).abs()
    thirds = {nm: CS.stat(x[m]) for nm, m in (('small', ra <= q1), ('mid', (ra > q1) & (ra <= q2)), ('big', ra > q2))}
    yr = {str(y): dict(n=int(len(g)), mean=round(float(g.mean()), 4)) for y, g in x.groupby(pd.DatetimeIndex(x.index).year)}
    try:
        de = CS.load('ES', WARM, CHECK[1]); Ae = G.adr20(de); es = dict(pick_with=CS.stat(outcome(table(de, Ae, auc, *PICK))[0]), check_D=CS.stat(outcome(table(de, Ae, auc, *CHECK), D)[0]))
    except Exception as e: es = dict(error=str(e)[:200])
    res = dict(look=int(open(mk).read().strip()), direction='WITH the reaction' if D > 0 else 'AGAINST the reaction', pick=dict(CS.stat(D * yp), raw_mean_with=float(yp.mean())), counted=c,
               verdict='PASS' if ok else 'NOT SHOWN',
               beside=dict(placebo_non_auction_days=pq, auction_minus_placebo=dict(diff=diff, welch_t=diff / se if se > 0 else None), reaction_thirds=dict(cut_adr=[round(q1, 4), round(q2, 4)], **thirds),
                           exits={f'exit_{e}': CS.stat(outcome(Tc, D, e)[0]) for e in (60, 120)}, usd_per_mnq=dict(gross=float((x * Tk.adr * sp['usd']).mean()), net=float(net.mean()), t_net=float(QV.hac_mean_test(net.to_numpy(float))['t'])),
                           by_year=yr, es_described=es, context_described_no_verdict=CS.context(d, Tk, x, 'VXN')))
    open(rp, 'w').write(jd(res)); print(jd(res))


def selftest():
    import crude_api_overnight as API
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    d = API.synthetic(1); A = G.adr20(d); days = pd.DatetimeIndex(A.index[A.notna()])[::3]; T = table(d, A, days, '2011-03-01', '2012-12-31'); i = 10; dy = T.index[i]
    u = lambda h, mi: (dy.tz_localize(NY) + pd.Timedelta(hours=h, minutes=mi)).tz_convert('UTC')   # noqa: E731
    m1 = pd.Timedelta(minutes=1)
    chk('only the given days', set(T.index) <= set(days))
    chk('P[13:00], P[13:15], P[13:16], P[15:49] are the right bars', all(abs(T[k].iloc[i] - d.close[u(13, 0) + pd.Timedelta(minutes=k) - m1]) < 1e-12 for k in (0, 15, 16, 169)))
    chk('no plant: |t| < 3', abs(CS.stat(outcome(T)[0])['t']) < 3)
    auc = ZA.auction_days(); chk('auction calendar loads, 10/20/30-year, inside 2016-09-12..2025-05-16', len(auc) > 200 and min(auc) >= pd.Timestamp('2016-09-12') and max(auc) <= pd.Timestamp('2025-05-16'))
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'counts': counts, 'run': run}[sys.argv[1]]()
