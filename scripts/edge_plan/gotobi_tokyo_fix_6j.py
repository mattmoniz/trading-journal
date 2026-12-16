#!/usr/bin/env python3
"""The yen (6J) into the 09:55 Tokyo fix on gotobi days (register row 558, prereg docs/GOTOBI_TOKYO_FIX_6J_PREREG_20261214.md).
Rows 548 / 555 dates / control / Welch imported unchanged (gotobi_tokyo_fix); direction fixed by the mechanism (dollar buying = 6J DOWN, D = -1);
counted 2016-09-12..2025-05-16 (or from the first full-ADR20 day if the history starts later: amendment in the prereg).
Stages: selftest | counts | run.  Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/gotobi_tokyo_fix_6j.py <stage>"""
import json, os, subprocess, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'gold_crude'), os.path.join(ROOT, 'scripts', 'quant')): sys.path.insert(0, p)
import gotobi_tokyo_fix as GT  # noqa: E402
G, CS = GT.G, GT.CS

FAMILY = CLAIM = 'gotobi_tokyo_fix_6j_20261214'; PREREG, SCRIPT = 'docs/GOTOBI_TOKYO_FIX_6J_PREREG_20261214.md', 'scripts/edge_plan/gotobi_tokyo_fix_6j.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'gotobi_tokyo_fix_6j'); ALPHA = 0.05; D = -1.0
WARM, WIN, HALF = '2016-06-01', ('2016-09-12', '2025-05-16'), pd.Timestamp('2021-01-01')
# Full 6J: 12,500,000 yen, tick 0.0000005 = $6.25 (prereg). Fee: the 6E Lucid $2.40 a side ASSUMED for 6J, not confirmed. Not in contract_specs.json.
SPEC = dict(usd=12_500_000, tick=5e-7, fee_side=2.40, fee_confirmed=False)
SPEC['cost'] = 2 * SPEC['tick'] * SPEC['usd'] + 2 * SPEC['fee_side']
jd = lambda o: json.dumps(o, indent=1, default=lambda v: v.item() if hasattr(v, 'item') else str(v))   # noqa: E731


def window(d, A):
    """Counted window start = max(WIN[0], first day with a full ADR20) (prereg amendment rule, data dates only)."""
    first = A.dropna().index.min(); lo = max(pd.Timestamp(WIN[0]), pd.Timestamp(first)); return str(lo.date()), WIN[1]


def counts():
    os.makedirs(OUT, exist_ok=True); d = CS.load('6J', WARM, WIN[1]); A = G.adr20(d); lo, hi = window(d, A); Tg, Tn = GT.tables(d, A, lo, hi)
    sg, sn = float(GT.y(Tg).std()), float(GT.y(Tn).std()); se = np.sqrt(sg ** 2 / len(Tg) + sn ** 2 / len(Tn))
    res = dict(window=[lo, hi], gotobi=int(len(Tg)), other=int(len(Tn)), first=str(Tg.index.min().date()), sd_g=round(sg, 4), sd_n=round(sn, 4),
               mde80_one_sided_05_adr=round(2.49 * se, 4), adr_median=float(Tg.adr.median()), cost_usd=round(SPEC['cost'], 2),
               cost_adr=round(float(SPEC['cost'] / SPEC['usd'] / Tg.adr.median()), 4), fee_confirmed=SPEC['fee_confirmed'])
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(jd(res))


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json')
    if os.path.exists(rp): sys.exit('refused: already run')
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, kind='EXPLORE', tests=1, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=FAMILY,
                            dataWindow=f'{WIN[0]}..{WIN[1]} 6J 1-min bars 09:00-11:00 Tokyo (direction fixed: yen down / dollar up; counted whole window)',
                            label='Row 558: 6J 09:00 -> 09:55 Tokyo on gotobi days minus other Tokyo sessions, 6J DOWN fixed by the mechanism; 1 counted test 2016-09..2025-05'))], cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    d = CS.load('6J', WARM, WIN[1]); A = G.adr20(d); lo, hi = window(d, A); Tg, Tn = GT.tables(d, A, lo, hi)
    xg, xn = D * GT.y(Tg), D * GT.y(Tn); c = GT.welch(xg, xn); ok = c['p_one'] <= ALPHA and c['diff'] > 0
    h = lambda s, early: s[(pd.DatetimeIndex(s.index) < HALF) == early]   # noqa: E731
    gross = xg * Tg.adr * SPEC['usd']; net = gross - SPEC['cost']; me = pd.DatetimeIndex(Tg.index).day >= 28
    try: ctx = CS.context(d, Tg, xg, 'VIX')
    except Exception as e: ctx = dict(error=str(e)[:200])
    res = dict(look=int(open(mk).read().strip()), window=[lo, hi], counted=c, verdict='PASS' if ok else 'NOT SHOWN',
               beside=dict(half_2016_20=GT.welch(h(xg, True), h(xn, True)), half_2021_25=GT.welch(h(xg, False), h(xn, False)),
                           gotobi_raw=CS.stat(xg), other_raw_dollar_up_sign=CS.stat(xn),
                           usd_per_6j=dict(gross=float(gross.mean()), net=float(net.mean()), cost=SPEC['cost'], fee_confirmed=SPEC['fee_confirmed']),
                           after_fix_0955_1100=GT.welch(D * GT.y(Tg, 55, 120), D * GT.y(Tn, 55, 120)), month_end=CS.stat(xg[me]), other_gotobi=CS.stat(xg[~me]),
                           by_year={str(k): dict(n=int(len(g)), diff=round(float(g.mean() - xn[pd.DatetimeIndex(xn.index).year == k].mean()), 4)) for k, g in xg.groupby(pd.DatetimeIndex(xg.index).year)},
                           context_described_no_verdict=ctx))
    open(rp, 'w').write(jd(res)); print(jd(res))


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    chk('cost = 2 ticks + 2 x $2.40 = $17.30', abs(SPEC['cost'] - 17.30) < 1e-9)
    chk('tick value $6.25', abs(SPEC['tick'] * SPEC['usd'] - 6.25) < 1e-9)
    chk('D = -1 (6J down = dollar up)', D == -1.0)
    sess = GT.tokyo_sessions('2023-01-01', '2023-12-31'); g = GT.gotobi(sess); chk('imported gotobi: 2023-02-03 in, 02-05 out', pd.Timestamp('2023-02-03') in g and pd.Timestamp('2023-02-05') not in g)
    idx = pd.date_range('2020-01-01', periods=40, freq='D'); A = pd.Series([np.nan] * 19 + [0.001] * 21, idx)
    chk('window starts at the first full ADR20 when later than WIN[0]', window(None, A)[0] == '2020-01-20')
    A2 = pd.Series([0.001] * 5, pd.date_range('2016-06-01', periods=5)); chk('window keeps WIN[0] when ADR is ready earlier', window(None, A2)[0] == WIN[0])
    T = pd.DataFrame({0: [0.00700, 0.00700], 55: [0.00699, 0.00701], 120: [0.007, 0.007], 'adr': [0.0001, 0.0001]})
    yy = D * GT.y(T); chk('a 6J fall into the fix scores positive', yy.iloc[0] > 0 and yy.iloc[1] < 0)
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'counts': counts, 'run': run}[sys.argv[1]]()
