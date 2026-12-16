"""Row 562: METALS OVERNIGHT - a fresh monthly level first touched overnight (18:01 ET -> the pit open), held to the pit open. Prereg
docs/METALS_OVERNIGHT_MONTHLY_LEVEL_PREREG_20261214.md. Stage M's composer (stage_m.first_touches / trades_for; stage H scan_touches / stage D find_touch;
stage E to_trades / test / describe) imported UNCHANGED (hr-022); only the touch window is set to the overnight hours through stage M's own pit_and_settle hook.
The window starts at 18:01 (minute 1), not 18:00: stage D's find_touch reads the prior minute's close, which minute 0 does not have; a level traded in the 18:00
minute counts as 'traded before' for that day's later touch (conservative). Exit = the close of the last minute before the pit open (stage H's rej_close at pit1 - 1).
Stages: selftest | pick (gold 2011-03..2018-12, described, sets the side) | check (silver names + power; code hash) | run (THE ONE counted test, silver 2019-01..2025-05-16).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/stage_on_metals.py <selftest|pick|check|run>"""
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
import stage_m_si as SI  # noqa: E402   registers silver's spec / session in stage M
import stage_c, stage_e, stage_h  # noqa: E402
from stage_ab import off  # noqa: E402

M = SI.M
FAMILY = CLAIM = 'metals_overnight_monthly_level_20261214'
SCRIPT, PREREG = 'scripts/gold_crude/stage_on_metals.py', 'docs/METALS_OVERNIGHT_MONTHLY_LEVEL_PREREG_20261214.md'
OUT = f'{REPO}/scratch/gold_crude/stage_on_metals'; PICK, CHECK, RESULT = f'{OUT}/pick.json', f'{OUT}/check.json', f'{OUT}/result.json'
ALPHA = 0.05
SETTLE = {'GC': off(13, 30), 'SI': off(13, 25)}
PIT_OPEN = {'GC': off(8, 20), 'SI': off(8, 25)}
CODE = [f'{REPO}/{SCRIPT}', f'{REPO}/scripts/gold_crude/stage_m_si.py', f'{REPO}/scripts/gold_crude/stage_d.py'] + M.CODE
_orig_pit = M.pit_and_settle


def pit_overnight(root):
    """Touch window = 18:01 ET -> the pit open; levels still use the real settlement minute."""
    return 1, PIT_OPEN[root], SETTLE[root]


def file_hash():
    h = hashlib.sha256()
    for p in CODE:
        h.update(open(p, 'rb').read())
    return h.hexdigest()


def trades(root, **w):
    M.pit_and_settle = pit_overnight
    try:
        T, sp, counts = M.trades_for(root, snapped=True, **w)
    finally:
        M.pit_and_settle = _orig_pit
    return T, sp, counts


def on_side(T, side, sp):
    """side = +1 WITH the move (stage E's convention), -1 AGAINST."""
    T = T.copy(); T['pts'] = side * T.pts; T['gross'] = T.pts * sp['usd']; T['net'] = T.gross - sp['cost']; return T


def gold_disc():
    return dict(d0=stage_c.D0, rep=stage_c.D_REP, d1=stage_c.D1, ts_lo=None, ts_hi=stage_h.TS_MAX)


def silver_conf():
    d0 = pd.Timestamp('2018-11-01')
    return dict(d0=d0, rep=pd.Timestamp('2019-01-01'), d1=M.MAIN_END, ts_lo=M.session_start_utc(d0), ts_hi=M.MAIN_TS_HI)


def silver_early():
    return M.main_window('SI') | dict(d1=pd.Timestamp('2018-12-31'), ts_hi=pd.Timestamp('2019-01-01', tz='UTC'))


def selftest():
    assert pit_overnight('GC') == (1, 860, 1170) and pit_overnight('SI') == (1, 865, 1165)
    assert M.pit_and_settle('SI') == (865, 1165, 1165) and M.pit_and_settle('GC') == (860, 1170, 1170), 'stage M hook restored'
    sp = dict(usd=10.0, cost=3.6); T = pd.DataFrame(dict(date=pd.to_datetime(['2012-01-03']), pts=[2.0], gross=[20.0], net=[16.4]))
    a = on_side(T, -1, sp); assert a.pts.iloc[0] == -2.0 and a.net.iloc[0] == -23.6 and on_side(T, 1, sp).net.iloc[0] == 16.4
    w = silver_conf(); assert w['rep'] > stage_c.D1 and w['d1'] < M.SEALED[0]
    print('stage_on_metals selftest PASSED')


def pick():
    os.makedirs(OUT, exist_ok=True)
    if os.path.exists(PICK):
        print(open(PICK).read()); return
    a = M.log_look(dict(family=FAMILY, dataWindow='GC stitched 1-min bars 2010-12..2018-12 (stage C discovery window, already read); overnight first touches',
                        kind='EXPLORE', tests=0, label='Row 562 pick (described): gold discovery years, fresh monthly level first touched overnight, held to the pit open: sets WITH / AGAINST',
                        script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_pick', notes={'code_sha256': file_hash()}))
    T, sp, counts = trades('GC', **gold_disc()); F = T[T.fresh].reset_index(drop=True)
    side = 1 if F.pts.mean() >= 0 else -1
    out = dict(look=a, side=side, side_name='WITH' if side > 0 else 'AGAINST', fresh_trades=int(len(F)), with_pts_mean=float(F.pts.mean()), with_gross_usd=float(F.gross.mean()),
               picked=stage_e.describe(on_side(F, side, sp)), not_fresh_with_gross=float(T[~T.fresh].gross.mean()) if (~T.fresh).any() else None, counts=counts)
    json.dump(out, open(PICK, 'w'), indent=1, default=float); print(json.dumps({k: out[k] for k in ('look', 'side_name', 'fresh_trades', 'with_pts_mean', 'with_gross_usd')}, default=float))
    d = out['picked']; print(f"gold, picked side: net {d['net_a_trade']:+.2f} a MGC, halves {d['first_half']['net']:+.1f} / {d['second_half']['net']:+.1f}")


def check():
    os.makedirs(OUT, exist_ok=True); assert os.path.exists(PICK), 'run pick first'
    w = silver_conf(); r = pd.read_parquet(f'{M.SC}/roll_SI.parquet', columns=['trade_date', 'contract'], filters=[('trade_date', '>=', w['d0']), ('trade_date', '<=', w['d1'])])
    cons = sorted(set(r.contract)); gone = [c for c in cons if not os.path.exists(f'{M.SC}/bars_1m/{c}.parquet')]; assert not gone, gone
    x = stage_e.day_sums(pd.read_parquet(f'{M.SAVED_E}/trades_GC.parquet').query('fresh')).to_numpy(float); es = x.mean() / x.std(ddof=1)
    pk = json.load(open(PICK)); per_year = pk['fresh_trades'] / ((stage_c.D1 - stage_c.D_REP).days / 365.25)
    from scipy.stats import norm
    n = per_year * (w['d1'] - w['rep']).days / 365.25; z = es * sqrt(n)
    out = dict(passed=True, hash=file_hash(), at=pd.Timestamp.now().isoformat(), side=pk['side'], event_days_expected=round(n), effect_sd=es,
               pass_gold_pit_size=float(norm.cdf(z - norm.ppf(1 - ALPHA))), pass_half=float(norm.cdf(0.5 * z - norm.ppf(1 - ALPHA))))
    json.dump(out, open(CHECK, 'w'), indent=1, default=float); print(json.dumps(out, indent=1, default=float))


def run():
    os.makedirs(OUT, exist_ok=True); mk = f'{OUT}/look_run.txt'
    if os.path.exists(RESULT):
        sys.exit('refused: already run')
    ok = json.load(open(CHECK)) if os.path.exists(CHECK) else {}
    if not ok.get('passed') or ok.get('hash') != file_hash():
        sys.exit('refused: run `check` on this exact code first (cv-111)')
    side = json.load(open(PICK))['side']
    if not os.path.exists(mk):
        a = M.log_look(dict(family=FAMILY, dataWindow='SI stitched 1-min bars 2018-11..2025-05-16 (counted 2019-01..), 2011-05..2018-12 described; 2026-06-15..latest described',
                            kind='EXPLORE', tests=1, label=f"Row 562: silver fresh monthly level first touched overnight, {'WITH' if side > 0 else 'AGAINST'} the move to the 08:24 pit open; 1 one-sided test at 0.05, 2019-01..2025-05-16",
                            script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_run', notes={'code_sha256': file_hash(), 'side': side}))
        open(mk, 'w').write(f'look {a}\n')
    print(open(mk).read().strip(), flush=True)
    T, sp, counts = trades('SI', **silver_conf()); T = on_side(T, side, sp); F = T[T.fresh].reset_index(drop=True); F.to_parquet(f'{OUT}/trades_SI_counted.parquet', index=False)
    t = stage_e.test(F); fresh = stage_e.describe(F); t['passed'] = bool(np.isfinite(t['p']) and t['p'] <= ALPHA)
    t['fragile'] = bool(t['passed'] and not fresh.get('net_a_day_without_3_best_days', float('nan')) > 0)
    t['verdict'] = ('PASS, FRAGILE' if t['fragile'] else 'PASS') if t['passed'] else 'NOT SHOWN'
    res = {'SI': dict(test=t, beside=stage_e.beside(F), fresh=fresh, not_fresh=stage_e.describe(T[~T.fresh].reset_index(drop=True)))}
    M.show(res, ('SI',), f"THE LOOK: silver overnight, {'WITH' if side > 0 else 'AGAINST'}, 2019-01..2025-05-16")
    E, _, _ = trades('SI', **silver_early()); E = on_side(E, side, sp); EF = E[E.fresh]
    early = dict(trades=int(len(EF)), net=float(EF.net.mean()) if len(EF) else None, test=stage_e.test(EF.reset_index(drop=True)))
    print('silver 2011-18 (described):', json.dumps(early, default=float))
    try:
        ctx = SI.context_split(F)
    except Exception as e:
        ctx = dict(error=str(e)[:300])
    print('context (described):', json.dumps(ctx, default=float))
    M.pit_and_settle = pit_overnight
    try:
        R, _, _ = M.trades_for('SI', snapped=True, **M.recent_window('SI'))
    finally:
        M.pit_and_settle = _orig_pit
    R = on_side(R, side, sp); RF = R[R.fresh]
    recent = dict(trades=int(len(RF)), net=float(RF.net.mean()) if len(RF) else None)
    print('recent 2026-08..latest (described):', json.dumps(recent, default=float))
    out = dict(look=open(mk).read().strip(), side=side, code_sha256=file_hash(), at=pd.Timestamp.now().isoformat(), counts=counts, market=res['SI'], silver_2011_18=early, context=ctx, recent=recent)
    open(RESULT, 'w').write(json.dumps(out, indent=1, default=float)); print('wrote', RESULT)


if __name__ == '__main__':
    {'selftest': selftest, 'pick': pick, 'check': check, 'run': run}[sys.argv[1]]()
