#!/usr/bin/env python3
"""Row 544's post-hoc WITH lead on 2/3/5/7-year note auction days (register row 547, prereg docs/NQ_AUCTION_SHORT_NOTES_PREREG_20261214.md).
Row 544's own table / outcome (nq_auction_reaction, hr-022); WITH fixed (D = +1); COUNTED 2020-01-01..2025-05-16, one-sided p <= 0.05.
Stages: selftest | counts | run.  Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/nq_auction_short_notes.py <stage>"""
import json, os, subprocess, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'gold_crude'), os.path.join(ROOT, 'scripts', 'quant')): sys.path.insert(0, p)
import nq_auction_reaction as R  # noqa: E402

G, CS, ZA, QV, stage_ab = R.G, R.CS, R.ZA, R.QV, R.stage_ab
FAMILY = CLAIM = 'nq_auction_short_notes_20261214'; PREREG, SCRIPT = 'docs/NQ_AUCTION_SHORT_NOTES_PREREG_20261214.md', 'scripts/edge_plan/nq_auction_short_notes.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'nq_auction_short_notes'); ALPHA = 0.05
SRC = os.path.join(ROOT, 'scratch', 'edge_plan', 'forced_trader_five', 'dl', 'auctions.json')
TERMS = ('2-Year', '3-Year', '5-Year', '7-Year'); EARLY, COUNTED = ('2016-09-12', '2019-12-31'), ('2020-01-01', '2025-05-16')
jd = R.jd


def note_days(rows, big):
    """{date: sorted terms}: 2/3/5/7-year Notes closing 01:00 PM, minus any date in `big` (row 544's 10/20/30-year days)."""
    out = {}
    for r in rows:
        if r['original_security_term'] in TERMS and r['security_type'] == 'Note' and r['closing_time_comp'] == '01:00 PM':
            t = pd.Timestamp(r['auction_date'])
            if t not in big: out.setdefault(t, set()).add(r['original_security_term'])
    return {k: sorted(v) for k, v in sorted(out.items())}


def days():
    rows = json.load(open(SRC)); rows = rows.get('data', rows); big = set(pd.DatetimeIndex(list(ZA.auction_days())))
    return note_days(rows, big)


def counts():
    os.makedirs(OUT, exist_ok=True); d = CS.load('NQ', R.WARM, COUNTED[1]); A = G.adr20(d); nd = days(); sp = stage_ab.spec('NQ'); res = dict(cost_usd=sp['cost'], event_days=len(nd))
    for nm, (lo, hi) in (('early', EARLY), ('counted', COUNTED)):
        T = R.table(d, A, list(nd), lo, hi); hold = (T[169] - T[16]) / T.adr; sd = float(hold.std())
        res[nm] = dict(days=int(len(T)), zero_reaction=int(((T[15] - T[0]) == 0).sum()), hold_sd_adr=round(sd, 4), mde80_one_sided_05_adr=round(2.49 * sd / np.sqrt(len(T)), 4),
                       adr_median_pts=round(float(T.adr.median()), 1), terms={t: int(sum(t in nd[k] for k in T.index)) for t in TERMS})
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(jd(res))


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json')
    if os.path.exists(rp): sys.exit('refused: already run')
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, kind='EXPLORE', tests=1, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=FAMILY,
                            dataWindow=f'{EARLY[0]}..{COUNTED[1]} NQ (+ ES described) 1-min bars on 2/3/5/7-year note auction days (counted {COUNTED[0]}..{COUNTED[1]})',
                            label="Row 547: row 544's post-hoc WITH lead (NQ 13:16 -> 15:49 with the 13:00-13:15 reaction) on 2/3/5/7-year note auction days never read; 1 counted test 2020-2025-05"))],
                           cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    d = CS.load('NQ', R.WARM, COUNTED[1]); A = G.adr20(d); nd = days(); sp = stage_ab.spec('NQ')
    Tc = R.table(d, A, list(nd), *COUNTED); x, kc = R.outcome(Tc, 1.0); c = CS.stat(x); Tk = Tc[kc]; usd = x * Tk.adr * sp['usd']; net = usd - sp['cost']
    ok = c.get('p_one', 1) <= ALPHA and c.get('mean', 0) > 0
    Te = R.table(d, A, list(nd), *EARLY); xe, _ = R.outcome(Te, 1.0)
    per_term = {t: CS.stat(x[[t in nd[k] for k in x.index]]) for t in TERMS}
    try:
        de = CS.load('ES', R.WARM, COUNTED[1]); Ae = G.adr20(de); es = dict(counted_with=CS.stat(R.outcome(R.table(de, Ae, list(nd), *COUNTED), 1.0)[0]), early_with=CS.stat(R.outcome(R.table(de, Ae, list(nd), *EARLY), 1.0)[0]))
    except Exception as e: es = dict(error=str(e)[:200])
    res = dict(look=int(open(mk).read().strip()), counted=c, verdict='PASS' if ok else 'NOT SHOWN',
               beside=dict(early_2016_19_with=CS.stat(xe), per_term=per_term, es=es, exits={f'exit_{k}': CS.stat(R.outcome(Tc, 1.0, k)[0]) for k in (60, 120)},
                           usd_per_mnq=dict(gross=float(usd.mean()), net=float(net.mean()), t_net=float(QV.hac_mean_test(net.to_numpy(float))['t'])),
                           by_year={str(y): dict(n=int(len(g)), mean=round(float(g.mean()), 4)) for y, g in x.groupby(pd.DatetimeIndex(x.index).year)},
                           context_described_no_verdict=CS.context(d, Tk, x, 'VXN')))
    open(rp, 'w').write(jd(res)); print(jd(res))


def selftest():
    ok = []
    def chk(nm, cnd): ok.append(bool(cnd)); print(('PASS ' if cnd else 'FAIL ') + nm)
    rows = [dict(auction_date='2021-03-23', original_security_term='2-Year', security_type='Note', closing_time_comp='01:00 PM'),
            dict(auction_date='2021-03-23', original_security_term='2-Year', security_type='Note', closing_time_comp='11:30 AM'),
            dict(auction_date='2021-03-24', original_security_term='5-Year', security_type='Note', closing_time_comp='01:00 PM'),
            dict(auction_date='2021-03-10', original_security_term='3-Year', security_type='Note', closing_time_comp='01:00 PM'),
            dict(auction_date='2021-03-25', original_security_term='7-Year', security_type='Note', closing_time_comp='11:30 AM'),
            dict(auction_date='2021-03-26', original_security_term='10-Year', security_type='Note', closing_time_comp='01:00 PM')]
    nd = note_days(rows, {pd.Timestamp('2021-03-10')})
    chk('13:00 2-year and 5-year kept', pd.Timestamp('2021-03-23') in nd and pd.Timestamp('2021-03-24') in nd)
    chk('a day that is also a 10/20/30-year day dropped', pd.Timestamp('2021-03-10') not in nd)
    chk('11:30 close dropped, 10-year term ignored', pd.Timestamp('2021-03-25') not in nd and pd.Timestamp('2021-03-26') not in nd)
    chk('outcome is row 544s own function', R.outcome.__module__ == 'nq_auction_reaction' and R.table.__module__ == 'nq_auction_reaction')
    real = days(); big = set(pd.DatetimeIndex(list(ZA.auction_days())))
    chk('real event days never overlap row 544s days', not (set(real) & big))
    chk('real event days end before the held-back window', max(real) <= pd.Timestamp('2025-05-31'))
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'counts': counts, 'run': run}[sys.argv[1]]()
