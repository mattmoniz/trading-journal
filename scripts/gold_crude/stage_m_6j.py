"""Row 561: GOLD'S FROZEN MONTHLY-LEVEL RULE, UNCHANGED, ON THE YEN. Prereg docs/GOLD_RULE_YEN_PREREG_20261214.md.
Stage M's composer (scripts/gold_crude/stage_m.py) imported UNCHANGED (hr-022); the yen's constants set exactly as stage M set the euro's: main session 08:20-15:00 ET,
micro MJY $1,250,000 a dollar, micro tick 0.000001 = $1.25, cost 2 micro ticks + $2 = $4.50, levels on the full 6J tick 0.0000005; bars from 2016-09-16, counted 2016-11..2025-05-16.
Stages: selftest | check | run (one look, 1 counted test, one-sided p <= 0.05).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/stage_m_6j.py <selftest|check|run>"""
import hashlib
import json
import os
import sys
from math import sqrt

import numpy as np
import pandas as pd

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
for p in ('scripts/gold_crude', 'scripts/quant', 'scripts/edge_plan'):
    sys.path.insert(0, os.path.join(REPO, p))
import stage_m as M  # noqa: E402
import stage_e  # noqa: E402
from stage_ab import off  # noqa: E402
import stage_m_si as SI  # noqa: E402   context_split (reads the root's own stitched volume)

FAMILY = CLAIM = 'gold_rule_yen_20261214'
SCRIPT, PREREG = 'scripts/gold_crude/stage_m_6j.py', 'docs/GOLD_RULE_YEN_PREREG_20261214.md'
OUT = f'{REPO}/scratch/gold_crude/stage_m_6j'; CHECK, RESULT = f'{OUT}/check.json', f'{OUT}/result.json'
ALPHA = 0.05
JY_SPEC = dict(tick=5e-7, usd=1_250_000.0, tick_usd=1.25, cost=4.50, full_usd=12_500_000.0, full_cost=17.30)
JY_CFG = dict(pit=((8, 20), (15, 0)), vault='2016-09-16', rep='2016-11-01')
CODE = [f'{REPO}/{SCRIPT}', f'{REPO}/scripts/gold_crude/stage_m_si.py'] + M.CODE

_prev_spec = M.spec_m   # stage_m_si already wrapped it for SI; chain


def spec_6j(root):
    return {k: JY_SPEC[k] for k in ('tick', 'usd', 'tick_usd', 'cost')} if root == '6J' else _prev_spec(root)


M.spec_m = spec_6j; M.CFG['6J'] = JY_CFG; M.NAME['6J'] = 'yen (MJY)'


def file_hash():
    h = hashlib.sha256()
    for p in CODE:
        h.update(open(p, 'rb').read())
    return h.hexdigest()


def selftest():
    s = spec_6j('6J'); assert abs(s['tick_usd'] - 1e-6 * s['usd']) < 1e-12 and abs(s['cost'] - (2 * 1.25 + 2)) < 1e-12
    assert abs(JY_SPEC['full_usd'] * 5e-7 - 6.25) < 1e-12 and abs(JY_SPEC['full_cost'] - (2 * 6.25 + 2 * 2.40)) < 1e-12
    assert {r: spec_6j(r)['cost'] for r in M.ROOTS} == M.FROZEN_COST and spec_6j('GC')['cost'] == 3.6 and spec_6j('SI')['cost'] == 11.60, 'other markets unchanged'
    assert M.pit_and_settle('6J') == M.pit_and_settle('6E') == (off(8, 20), off(15, 0), off(15, 0)), 'the euro session, unchanged'
    w = M.main_window('6J'); w6e = M.main_window('6E'); assert all(w[k] == w6e[k] for k in w), 'the euro window, unchanged'
    print('stage_m_6j selftest PASSED')


def check():
    os.makedirs(OUT, exist_ok=True); w = M.main_window('6J')
    r = pd.read_parquet(f'{M.SC}/roll_6J.parquet', columns=['trade_date', 'contract'], filters=[('trade_date', '>=', w['d0']), ('trade_date', '<=', w['d1'])])
    cons = sorted(set(r.contract)); gone = [c for c in cons if not os.path.exists(f'{M.SC}/bars_1m/{c}.parquet')]
    assert not gone and r.trade_date.max() <= M.MAIN_END, f'bar files missing {gone}'
    x = stage_e.day_sums(pd.read_parquet(f'{M.SAVED_E}/trades_GC.parquet').query('fresh')).to_numpy(float); es = x.mean() / x.std(ddof=1)
    from scipy.stats import norm
    n = 18 * (w['d1'] - w['rep']).days / 365.25; z = es * sqrt(n)
    power = {f'pass_{lab}_0.05': float(norm.cdf(f * z - norm.ppf(1 - ALPHA))) for lab, f in (('gold', 1.0), ('half', 0.5))}
    out = dict(passed=True, hash=file_hash(), at=pd.Timestamp.now().isoformat(), sessions=int(len(r)), contracts=len(cons), event_days_expected=round(n), effect_sd=es, **power)
    json.dump(out, open(CHECK, 'w'), indent=1, default=float); print(json.dumps(out, indent=1, default=float))


def run():
    os.makedirs(OUT, exist_ok=True); mk = f'{OUT}/look_run.txt'
    if os.path.exists(RESULT):
        sys.exit('refused: the look was already taken (' + RESULT + ')')
    ok = json.load(open(CHECK)) if os.path.exists(CHECK) else {}
    if not ok.get('passed') or ok.get('hash') != file_hash():
        sys.exit('refused: run the separate `check` stage on this exact code first (cv-111)')
    if os.path.exists(mk):
        print('resuming under', open(mk).read().strip(), flush=True)
    else:
        a = M.log_look(dict(family=FAMILY, dataWindow='6J stitched 1-min bars 2016-09-16..2025-05-16 (counted 2016-11..); plus 2026-06-15..latest described',
                            kind='EXPLORE', tests=1, label="Row 561: gold's frozen fresh monthly level, with the move to the 15:00 FX settlement, on the yen (MJY); 1 one-sided test at 0.05",
                            script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_run', notes={'code_sha256': file_hash(), 'alpha': ALPHA}))
        open(mk, 'w').write(f'look {a}\n'); print(open(mk).read().strip(), flush=True)
    T, sp, counts = M.trades_for('6J', snapped=True, **M.main_window('6J')); T.to_parquet(f'{OUT}/trades_6J.parquet', index=False)
    F = T[T.fresh].reset_index(drop=True)
    t = stage_e.test(F); fresh = stage_e.describe(F); t['passed'] = bool(np.isfinite(t['p']) and t['p'] <= ALPHA)
    t['fragile'] = bool(t['passed'] and not fresh.get('net_a_day_without_3_best_days', float('nan')) > 0)
    t['verdict'] = ('PASS, FRAGILE' if t['fragile'] else 'PASS') if t['passed'] else 'NOT SHOWN'
    res = {'6J': dict(test=t, beside=stage_e.beside(F), fresh=fresh, not_fresh=stage_e.describe(T[~T.fresh].reset_index(drop=True)))}
    M.show(res, ('6J',), 'THE LOOK: yen, 2016-11..2025-05-16')
    full = dict(gross_full=float(F.gross.mean() * 10), net_full=float(F.gross.mean() * 10 - JY_SPEC['full_cost']))
    print('full 6J (described):', json.dumps(full))
    E = pd.read_parquet(f'{REPO}/scratch/gold_crude/stage_m/trades_6E.parquet'); E = E[E.fresh]
    j = F.merge(E[['date', 'side', 'net']], on='date', suffixes=('', '_6e'))
    on = pd.to_datetime(F.date).isin(set(pd.to_datetime(E.date))).to_numpy()
    overlap = dict(yen_days_with_euro_event=int(on.sum()), pairs=int(len(j)), same_side_share=float((j.side == j.side_6e).mean()) if len(j) else None,
                   net_on_euro_days=float(F.net[on].mean()) if on.any() else None, net_other=float(F.net[~on].mean()) if (~on).any() else None)
    print('euro overlap (described):', json.dumps(overlap, default=float))
    try:
        ctx = SI.context_split(F, root='6J')
    except Exception as e:
        ctx = dict(error=str(e)[:300])
    print('context (described):', json.dumps(ctx, default=float))
    R, _, rcounts = M.trades_for('6J', snapped=True, **M.recent_window('6J')); RF = R[R.fresh].reset_index(drop=True)
    recent = dict(fresh=stage_e.describe(RF))
    print('recent 2026-08..latest (described):', json.dumps(dict(trades=recent['fresh'].get('trades'), net=recent['fresh'].get('net_a_trade')), default=float))
    out = dict(look=open(mk).read().strip(), code_sha256=file_hash(), alpha=ALPHA, at=pd.Timestamp.now().isoformat(), spec=JY_SPEC, cfg=JY_CFG, counts=counts,
               market=res['6J'], full_6j=full, euro_overlap=overlap, context=ctx, recent=recent, recent_counts=rcounts)
    open(RESULT, 'w').write(json.dumps(out, indent=1, default=float)); print('wrote', RESULT)


if __name__ == '__main__':
    {'selftest': selftest, 'check': check, 'run': run}[sys.argv[1]]()
