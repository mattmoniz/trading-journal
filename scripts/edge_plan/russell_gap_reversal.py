#!/usr/bin/env python3
"""Row 523 (docs/RUSSELL_GAP_REVERSAL_PREREG_20261214.md): row 519's gap reversal, UNCHANGED, on the Russell (1 M2K). The wrapper adds no rule logic:
it only gives the noise-band loader the Russell's first explore day and tick (as row 517 did) and calls row 519's / row 521's own functions (hr-022).
Stages: selftest | counts (no signed outcome) | run (logs the look first)."""
import json, os, subprocess, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'quant'))
import noise_band_momentum as NB  # noqa: E402
import authors_gap_reversal as AG  # noqa: E402
import authors_gap_preopen as GP  # noqa: E402
import validate as QV  # noqa: E402
ROOT = NB.ROOT; R = 'RTY'; FAMILY = CLAIM = 'russell_gap_reversal_20261214'; PREREG = 'docs/RUSSELL_GAP_REVERSAL_PREREG_20261214.md'; SCRIPT = 'scripts/edge_plan/russell_gap_reversal.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'russell_gap_reversal'); LO = '2017-06-08'
NB.LO[R] = LO; NB.L.TICK.setdefault(R, 0.1)


def books():
    g, F, idx, days, sp = AG.setup(R); A = NB.adr20(g, F); pc = AG.pct_cut(g, idx, A)
    T1 = AG.build(g, idx)[0]; T3 = AG.build(g, idx, pct=pc)[0]
    O, C, K = GP.preopen(R, g['days'][idx]); L1 = GP.book(g, idx, A, O, C, 570, 'T1', pc[1]); L3 = GP.book(g, idx, A, O, C, 570, 'T3', pc[1])
    return g, F, idx, days, sp, dict(T1=T1, T3=T3), dict(live_T1=L1, live_T3=L3)


def counts():
    os.makedirs(OUT, exist_ok=True); g, F, idx, days, sp, B, Lv = books(); res = dict(sessions=int(len(days)), first=str(days.min().date()), last=str(days.max().date()), usd=sp['usd'], cost=sp['cost'])
    for k, T in B.items():
        sd = float(((T.exit - T.entry) * sp['usd']).std(ddof=1)) if len(T) > 1 else float('nan')
        res[k] = dict(trades=int(len(T)), per_year=AG.per_year(T), long_share=round(float((T.side > 0).mean()), 3) if len(T) else None, sd_usd=round(sd, 2), finds_80pct_usd_trade=round(2.49 * sd / np.sqrt(max(len(T), 1)), 2))
    for k, T in Lv.items(): res[k] = dict(trades=int(len(T)))
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run'
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow=f'{LO}..2025-05-16 RTY 1-minute bars; nothing later', kind='EXPLORE', tests=2, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM,
                            ref='russell gap reversal 20261214', label="Row 523: row 519's gap reversal unchanged on 1 M2K (2% rule and range-sized): mean net dollars a trade, 2 counted one-sided tests"))], cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    res = dict(look=int(open(mk).read().strip())); g, F, idx, days, sp, B, Lv = books()
    for k, T in B.items():
        res[k] = AG.one(T, days, sp); res[k]['entry_0935'] = AG.one(AG.build(g, idx, entry=AG.E5, pct=(AG.pct_cut(g, idx, NB.adr20(g, F)) if k == 'T3' else None))[0], days, sp)
        res[k]['by_year'] = {str(y): [int(len(v)), round(float((v.pts * sp['usd'] - sp['cost']).mean()), 2)] for y, v in T.groupby(pd.DatetimeIndex(T.day).year)}
        pts = (T.exit - T.entry).to_numpy(); sg = np.random.default_rng(20261214).choice([-1.0, 1.0], size=(2000, len(pts))); pm = (sg * pts).mean(axis=1) * sp['usd'] - sp['cost']
        res[k]['placebo_share_ge_real'] = float((pm >= res[k]['mean']).mean()) if res[k]['mean'] is not None else None
    for k, T in Lv.items(): res[k] = dict(n=int(len(T)), mean=float((T.pts * sp['usd'] - sp['cost']).mean()) if len(T) else None)
    hp = QV.holm([res['T1']['p_one'], res['T3']['p_one']])
    for k, p in zip(('T1', 'T3'), hp):
        x = res[k]; x['holm_p'] = float(p); both = all(h > 0 for h in x['halves']); pos = x['mean'] is not None and x['mean'] > 0
        x['verdict'] = 'PASS' if (p <= 0.10 and pos and both) else 'LEAN' if (x['p_one'] <= 0.10 and pos and both) else 'NOT SHOWN'
    json.dump(res, open(rp, 'w'), indent=1, default=str)
    for k in ('T1', 'T3'):
        x = res[k]; print(f"RTY {k}: {x['verdict']} | ${x['mean']:+.2f} a trade (t {x['t']:+.2f}, p {x['p_one']:.4f}, Holm {x['holm_p']:.4f}) halves {x['halves'][0]:+.2f} / {x['halves'][1]:+.2f} | n {x['n']} | 09:35 entry ${x['entry_0935']['mean']} | placebo>=real {x['placebo_share_ge_real']} | by year {x['by_year']}")
    for k in ('live_T1', 'live_T3'): print(k, res[k])


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    chk('RTY tick 0.10 = the micro spec tick', NB.L.TICK[R] == NB.SPEC[R]['micro']['tick'] == 0.1)
    chk('only NB.LO gained RTY; NQ / ES untouched', NB.LO.get('NQ') == '2016-09-09' and NB.LO.get('ES') == '2016-09-09' and NB.LO.get(R) == LO)
    sp = NB.spec(R); chk(f'M2K dollars: usd/pt from the spec ({sp["usd"]}), cost {sp["cost"]}', sp['usd'] > 0 and sp['cost'] > 0)
    chk('the rule is row 519\'s: threshold 0.02, entry 09:30 bar, exit 09:59 bar close', AG.THR == 0.02 and AG.E0 == 0 and AG.X0959 == 29)
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'counts': counts, 'run': run}[sys.argv[1]]()
