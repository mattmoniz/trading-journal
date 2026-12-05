"""Amendment A1 to register row 293 (docs/CUM_BEFORE_BREAK_PREREG_20261204.md section 8, FROZEN before this re-read): the read time of the
four H tests moves from 15 to 30 minutes before the trigger bar.
Why: a trigger is the FIRST bar whose 15-minute move is extreme, so the minutes just before that window lean AGAINST the burst by
construction (had they gone the same way the rule would have fired earlier). A reading that ends at t-15 is therefore dragged toward the
wrong side even in pure noise: on 24 synthetic no-signal seeds the one-sided total matched 45.6% of breaks read at t-15 and 50.9% read at
t-30 (ratio_stack.py selftest notes). Only returns after t-30 enter that selection, so a reading through t-30 is clean.
Everything else is row 293's frozen test: the same breaks, readings, one-sided rule and statistic (cum_before_break.h_stat, unchanged), Holm
over the same six with the two RIDE p-values of look 856 (the RIDE has no before-the-break reading and is not re-read).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/cum_before_break_amend.py"""
import gc
import json
import os
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (os.path.join(ROOT, 'scripts', 'quant'), HERE, os.path.join(ROOT, 'scripts', 'fable_review_20261112'), os.path.join(ROOT, 'scripts', 'vacuum_sim')):
    sys.path.insert(0, p)
import validate as V  # noqa: E402
import quiet_wakeup as Q  # noqa: E402
import ease_asym as EA  # noqa: E402
import cum_before_break as C  # noqa: E402
import ratio_stack as RS  # noqa: E402

LEAD, OUT = RS.LEAD, C.OUT


def log_look():
    js = ("import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook(" + json.dumps(dict(
        family=C.FAMILY, dataWindow=f'NQ+ES 1-min bars + per-minute bought-at-ask / sold-at-bid sums {C.EXPLORE[0]}..{C.EXPLORE[1]}', kind='EXPLORE', tests=4,
        label='Amendment A1 of row 293: the four H tests (side of the one-sided 240-minute / trade-date total vs the break direction; RTH, Globex) re-read 30 instead of 15 minutes before the trigger bar, after a first-passage bias was found on synthetic data; everything else as frozen',
        script='scripts/edge_plan/cum_before_break_amend.py', prereg=C.PREREG, claimSlug=C.FAMILY, ref='cum_before_break_20261204_amend1',
        notes={'read_minutes_before_trigger_bar': LEAD, 'was': C.LEADB, 'synthetic_no_signal_matched': {'t-15': 0.456, 't-30': 0.509}})) + "); console.log('look ' + id); process.exit(0); })")
    p = subprocess.run(['node', '-e', js], cwd=ROOT, capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit('LOOK LOG FAILED, nothing read: ' + p.stderr[-400:])
    return p.stdout.strip().split('\n')[-1]


def sides(Z, key):
    """[n, share that broke the flow's way] for buying-led and selling-led one-sided build-ups, and the share of up-breaks among all breaks."""
    up, dn = Z[Z[key] > 0], Z[Z[key] < 0]
    return {'buying had led -> broke up': [int(len(up)), float((up.s == 1).mean()) if len(up) else float('nan')],
            'selling had led -> broke down': [int(len(dn)), float((dn.s == -1).mean()) if len(dn) else float('nan')]}


def main():
    mk, out = os.path.join(OUT, 'look_amend.txt'), os.path.join(OUT, 'result_amend.json')
    if os.path.exists(mk) and not os.path.exists(out):
        print('resuming under', open(mk).read().strip(), flush=True)           # the look is in the ledger and no outcome was saved: no second look
    else:
        look = log_look(); open(mk, 'w').write(look + '\n'); print(look, flush=True)
    Xs = {}
    for root in ('NQ', 'ES'):
        B = EA.frame(root); R = C.cum_readings(B)
        Xs[root] = RS.read_at(R, Q.triggers(B), LEAD); Xs[root].to_parquet(os.path.join(OUT, f'breaks_amend_{root}.parquet'))
        del B, R; gc.collect()
    old = json.load(open(os.path.join(OUT, 'result.json'))); res = {}
    for p in ('RTH', 'GLX'):
        X, Y = Xs['NQ'][Xs['NQ'].part == p], Xs['ES'][Xs['ES'].part == p]
        for nm, key in (('H240', 'CD240'), ('HSES', 'CDS')):
            r = C.h_stat(X, Y, key); Z, _ = C.hit_rows(X, key); Zy, _ = C.hit_rows(Y, key)
            r.update(by_flow_side=sides(Z, key), es_by_flow_side=sides(Zy, key), up_breaks_among_all=float((X.s == 1).mean()),
                     assoc=RS.assoc((Z.s == 1).to_numpy(float), np.sign(Z[key]).to_numpy()), was_at_15=dict(hit=old[f'{nm}_{p}']['hit'], n=old[f'{nm}_{p}']['n']))
            res[f'{nm}_{p}'] = r
    keys = list(res); ps = [res[k]['p'] for k in keys] + [old['RIDE_RTH']['p'], old['RIDE_GLX']['p']]
    for k, a in zip(keys, V.holm(ps)[:len(keys)]):
        r = res[k]; sg = np.sign(r['effect'])
        r['holm'] = float(a)
        r['pass'] = bool(a < 0.10 and abs(r['effect']) >= C.HIT_FLOOR and all(np.sign(v) == sg for v in r['eras'].values()) and np.sign(r['es']) == sg)
    json.dump(res, open(out, 'w'), indent=1, default=str)
    e3 = lambda d: json.dumps({k: round(v, 3) for k, v in d.items()})                   # noqa: E731
    for k, r in res.items():
        print(f"{k}: read {LEAD} min before, one-sided build-up matched the break {r['hit']:.3f} ({r['effect']:+.3f} vs a coin) [90% {r['ci90'][0]:+.3f}, {r['ci90'][1]:+.3f}] p {r['p']:.4f} Holm {r['holm']:.3f} n {r['n']} "
              f"MDE {r['mde']:.3f} eras {e3(r['eras'])} ES {r['es']:+.3f} | was at 15 min {r['was_at_15']} | all breaks {r['all_breaks']} | {r['by_flow_side']} (up-breaks among all {r['up_breaks_among_all']:.3f}) | "
              f"ES {r['es_by_flow_side']} | association {r['assoc']:+.3f} | origin {r['by_origin']} | burst {r['by_burst']} | {r['by_price']} | lookbacks {r['other_lookbacks']} | PASS {r['pass']}")


if __name__ == '__main__':
    main()
