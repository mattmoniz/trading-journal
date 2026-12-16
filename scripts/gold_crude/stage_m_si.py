"""Row 560: GOLD'S FROZEN MONTHLY-LEVEL RULE, UNCHANGED, ON SILVER. Prereg docs/GOLD_RULE_SILVER_PREREG_20261214.md.
Stage M's own composer (scripts/gold_crude/stage_m.py: first_touches / trades_for, stage H / stage E functions underneath) imported UNCHANGED (hr-022);
only silver's constants are added here: main session 08:25-13:25 ET (13:25 = the COMEX silver settlement minute), one micro SIL = $1,000 a dollar, tick 0.005,
cost 2 ticks + 2 x $0.80 = $11.60 (gold's house convention, fee unconfirmed for SIL).
Stages:
  selftest   spec / session / window arithmetic; the patched spec only answers for SI; gold's and the five markets' specs unchanged
  check      contract names only (no bar): every front contract's bar file exists; power from gold's confirm day sums; stores the code hash (cv-111)
  run        THE ONE LOOK (1 counted test, one-sided p <= 0.05) on 2011-07..2025-05-16; refused without a passing check of this exact code or if a result exists.
             Also described: halves, gold overlap, context splits, 2026-08..latest.
Never reads: the held-back window 2025-05-17..2026-06-14 (stage M's assert), any SI bar before 2011-05-27.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/stage_m_si.py <selftest|check|run>"""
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
import stage_c, stage_e  # noqa: E402
from stage_ab import off  # noqa: E402

FAMILY = CLAIM = 'gold_rule_silver_20261214'
SCRIPT, PREREG = 'scripts/gold_crude/stage_m_si.py', 'docs/GOLD_RULE_SILVER_PREREG_20261214.md'
OUT = f'{REPO}/scratch/gold_crude/stage_m_si'; CHECK, RESULT = f'{OUT}/check.json', f'{OUT}/result.json'
ALPHA = 0.05
SI_SPEC = dict(tick=0.005, usd=1000.0, tick_usd=5.0, fee_side=0.80, cost=11.60, fee_confirmed=False)
SI_CFG = dict(pit=((8, 25), (13, 25)), vault='2011-05-27', rep='2011-07-01')
CODE = [f'{REPO}/{SCRIPT}'] + M.CODE

_orig_spec = M.spec_m


def spec_si(root):
    return dict(SI_SPEC) if root == 'SI' else _orig_spec(root)


M.spec_m = spec_si          # module attribute: stage M's first_touches looks it up at call time
M.CFG['SI'] = SI_CFG        # pit_and_settle / main_window read CFG[root]
M.NAME['SI'] = 'silver (SIL)'


def file_hash():
    h = hashlib.sha256()
    for p in CODE:
        h.update(open(p, 'rb').read())
    return h.hexdigest()


def selftest():
    assert spec_si('SI')['cost'] == 2 * 5.0 + 2 * 0.80 == 11.60 and spec_si('SI')['usd'] * spec_si('SI')['tick'] == 5.0
    assert spec_si('GC') == _orig_spec('GC') and spec_si('GC')['cost'] == 3.6, 'gold unchanged'
    assert {r: spec_si(r)['cost'] for r in M.ROOTS} == M.FROZEN_COST, 'the five markets unchanged'
    assert M.pit_and_settle('SI') == (off(8, 25), off(13, 25), off(13, 25)) == (865, 1165, 1165)
    assert M.pit_and_settle('GC') == (off(8, 20), off(13, 30), off(13, 30)), 'gold session unchanged'
    w = M.main_window('SI'); assert str(w['d0'].date()) == '2011-05-27' and str(w['rep'].date()) == '2011-07-01' and w['d1'] == M.MAIN_END < M.SEALED[0]
    assert w['ts_lo'] == M.session_start_utc('2011-05-27')
    rng = np.random.default_rng(3); d = pd.bdate_range('2012-01-02', periods=250)
    mk = lambda mu: pd.DataFrame(dict(date=d, level='MP', side=1, fresh=True, k=900, pts=0.0, gross=rng.normal(mu + 11.6, 150, 250))).assign(net=lambda t: t.gross - 11.6)   # noqa: E731
    z = mk(0.0); z['net'] = z.net - z.net.mean()   # an exactly zero-mean sample (a single random zero draw passes 1 time in 20 by design, cv-120)
    assert stage_e.test(mk(60.0))['p'] <= ALPHA and stage_e.test(z)['p'] > 0.2, 'a +60 effect passes, an exact zero does not'
    print('stage_m_si selftest PASSED')


def check():
    os.makedirs(OUT, exist_ok=True); w = M.main_window('SI')
    r = pd.read_parquet(f'{M.SC}/roll_SI.parquet', columns=['trade_date', 'contract'], filters=[('trade_date', '>=', w['d0']), ('trade_date', '<=', w['d1'])])
    cons = sorted(set(r.contract)); gone = [c for c in cons if not os.path.exists(f'{M.SC}/bars_1m/{c}.parquet')]
    assert not gone and r.trade_date.max() <= M.MAIN_END, f'bar files missing {gone}'
    x = stage_e.day_sums(pd.read_parquet(f'{M.SAVED_E}/trades_GC.parquet').query('fresh')).to_numpy(float); es = x.mean() / x.std(ddof=1)
    from scipy.stats import norm
    n = 18 * (w['d1'] - w['rep']).days / 365.25; z = es * sqrt(n)
    power = {f'pass_{lab}_0.05': float(norm.cdf(f * z - norm.ppf(1 - ALPHA))) for lab, f in (('gold', 1.0), ('half', 0.5))}
    out = dict(passed=True, hash=file_hash(), at=pd.Timestamp.now().isoformat(), sessions=int(len(r)), contracts=len(cons), event_days_expected=round(n), effect_sd=es, **power)
    json.dump(out, open(CHECK, 'w'), indent=1, default=float); print(json.dumps(out, indent=1, default=float))


def context_split(T, root='SI'):
    """Described only: per-trade net by VIX9D/VIX stress, VIX level, and the 15-minute relative volume before the touch (row 529's context_pass functions)."""
    import context_pass as CP
    days = pd.DatetimeIndex(pd.to_datetime(T.date)); st, iv = CP.vix_flags(days, 'VIX')
    t_fire = (pd.to_datetime(T.date).dt.tz_localize(M.ET) - pd.Timedelta(hours=6) + pd.to_timedelta(T.k.astype(int), unit='m')).dt.tz_convert('UTC')
    v = pd.read_parquet(f'{M.SC}/stitched_1m_{root}.parquet', columns=['volume'], filters=[('trade_date', '>=', M.main_window(root)['d0']), ('trade_date', '<=', M.MAIN_END)]).volume.astype(float)
    rv = CP.sge_rv(v, pd.DatetimeIndex(t_fire), pd.DatetimeIndex(t_fire))
    x = T.net.to_numpy(float)
    return {k: {nm: dict(n=int((np.asarray(f) == val).sum()), net=float(x[np.asarray(f) == val].mean()) if (np.asarray(f) == val).any() else None) for nm, val in (('high', 1.0), ('low', 0.0))}
            for k, f in (('stress_vix9d_over_vix', st), ('vix_level', iv), ('rel_volume_15min_before', rv))}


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
        a = M.log_look(dict(family=FAMILY, dataWindow='SI stitched 1-min bars 2011-05-27..2025-05-16 (counted 2011-07..); plus 2026-06-15..latest described; GC 2010-12..2025-05-16 (already read) for the overlap',
                            kind='EXPLORE', tests=1, label="Row 560: gold's frozen fresh monthly level, with the move to the 13:25 settlement, on silver (SIL); 1 one-sided test at 0.05",
                            script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_run', notes={'code_sha256': file_hash(), 'alpha': ALPHA}))
        open(mk, 'w').write(f'look {a}\n'); print(open(mk).read().strip(), flush=True)
    T, sp, counts = M.trades_for('SI', snapped=True, **M.main_window('SI')); T.to_parquet(f'{OUT}/trades_SI.parquet', index=False)
    F = T[T.fresh].reset_index(drop=True)
    t = stage_e.test(F); fresh = stage_e.describe(F); t['passed'] = bool(np.isfinite(t['p']) and t['p'] <= ALPHA)
    t['fragile'] = bool(t['passed'] and not fresh.get('net_a_day_without_3_best_days', float('nan')) > 0)
    t['verdict'] = ('PASS, FRAGILE' if t['fragile'] else 'PASS') if t['passed'] else 'NOT SHOWN'
    res = {'SI': dict(test=t, beside=stage_e.beside(F), fresh=fresh, not_fresh=stage_e.describe(T[~T.fresh].reset_index(drop=True)))}
    M.show(res, ('SI',), 'THE LOOK: silver, 2011-07..2025-05-16')
    # gold overlap (described): gold's trades over the same months, already read (rows 392 / 482)
    G, _, _ = M.trades_for('GC', snapped=True, d0=stage_c.D0, rep=stage_c.D_REP, d1=M.MAIN_END, ts_lo=None, ts_hi=M.MAIN_TS_HI); GF = G[G.fresh]
    gdays = set(pd.to_datetime(GF.date)); sdays = pd.to_datetime(F.date)
    on_gold = sdays.isin(gdays).to_numpy()
    overlap = dict(silver_event_days=int(sdays.nunique()), also_gold_event_days=int(sdays[on_gold].nunique()),
                   net_on_gold_days=float(F.net[on_gold].mean()) if on_gold.any() else None, n_on_gold_days=int(on_gold.sum()),
                   net_on_other_days=float(F.net[~on_gold].mean()) if (~on_gold).any() else None, n_other=int((~on_gold).sum()),
                   test_other_days=stage_e.test(F[~on_gold].reset_index(drop=True)))
    print('\ngold overlap (described):', json.dumps(overlap, default=float))
    try:
        ctx = context_split(F)
    except Exception as e:
        ctx = dict(error=str(e)[:300])
    print('context (described):', json.dumps(ctx, default=float))
    R, _, rcounts = M.trades_for('SI', snapped=True, **M.recent_window('SI')); RF = R[R.fresh].reset_index(drop=True)
    recent = dict(fresh=stage_e.describe(RF), not_fresh=stage_e.describe(R[~R.fresh].reset_index(drop=True)))
    print('recent 2026-08..latest (described):', json.dumps(dict(trades=recent['fresh'].get('trades'), net=recent['fresh'].get('net_a_trade')), default=float))
    out = dict(look=open(mk).read().strip(), code_sha256=file_hash(), alpha=ALPHA, at=pd.Timestamp.now().isoformat(), spec=SI_SPEC, cfg=SI_CFG, counts=counts,
               market=res['SI'], gold_overlap=overlap, context=ctx, recent=recent, recent_counts=rcounts)
    open(RESULT, 'w').write(json.dumps(out, indent=1, default=float)); print('wrote', RESULT)


if __name__ == '__main__':
    {'selftest': selftest, 'check': check, 'run': run}[sys.argv[1]]()
