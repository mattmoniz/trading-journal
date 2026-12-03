"""Do big Brk swings mean something? (user 2026-12-03: 'the larger spikes that go from 100% to 25-30% and 25-30% spiked up to 100 ... do those
pronounced changes imply a change in behavior or a larger movement'; 'Go'). Prereg docs/BRK_SWING_PREREG_20261203.md, family brk_swing_20261203.
No direction. Reuses row 249's code (hr-022): scripts/stat_model/next_tests/t5a_break_inside.py load / population / labels_fast / design /
walk_forward. Model B's break chance p is rebuilt walk-forward (2021-2026 test years, each year fit only on earlier years), with the sealed year
2025-05-17..2026-06-14 removed from BOTH the fitting and the scoring.
A swing = two consecutive readings in the same part of the same session: JUMP prev p <= 0.40 -> p >= 0.90; DROP prev p >= 0.90 -> p <= 0.40.
Outcomes, both measured against what the model already expected at the swing reading:
  size residual  = log(realized next-120-min range / ADR20) - the T5A size forecast   ("a larger movement than forecast?")
  break residual = 1 if the next 120 min broke the part's high / low else 0, minus p   ("did it behave differently than the model said?")
Each swing reading is compared with NON-swing readings in the same part and the same 0.05-wide p bin: d = residual - that bin's mean.
4 tests (S_JUMP, S_DROP, B_JUMP, B_DROP), Holm m = 4 on NQ, two-sided, stationary bootstrap over the swing readings in time order.
PASS per test: Holm p <= 0.05 AND ES the same sign AND |mean d| >= 0.05 (size, ~5%) or >= 0.03 (break, 3 points of probability).
Usage: --counts (frozen-model p, no outcome read) | --selftest | --run --user-go '<words>'"""
import argparse
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'stat_model', 'next_tests'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
import t5a_break_inside as BI  # noqa: E402
import validate as V  # noqa: E402

FAMILY = 'brk_swing_20261203'
PREREG = 'docs/BRK_SWING_PREREG_20261203.md'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'brk_swing.json')
FROZEN = os.path.join(ROOT, 'scratch', 'stat_model', 'v3', 'forward', 'break_inside_frozen.json')
SEALED = (pd.Timestamp('2025-05-17'), pd.Timestamp('2026-06-14'))
LO, HI, BIN = 0.40, 0.90, 0.05
MIN_SIZE, MIN_BRK = 0.05, 0.03
SEED = 268_001


def points(root):
    m, st = BI.load(root)
    pm, reasons = BI.population(m, st)
    td = pd.to_datetime(pm.trade_date)
    pm = pm[~((td >= SEALED[0]) & (td <= SEALED[1]))].reset_index(drop=True)
    assert not ((pd.to_datetime(pm.trade_date) >= SEALED[0]) & (pd.to_datetime(pm.trade_date) <= SEALED[1])).any()
    return pm, st


def swings(pm, p):
    """prev reading = the previous point of the same session part (trade_date, part) in time order, both with a finite p."""
    D = pd.DataFrame({'i': np.arange(len(pm)), 'td': pm.trade_date.to_numpy(), 'part': pm.part.to_numpy(), 'ts': pd.DatetimeIndex(pm.decision_ts), 'p': p})
    D = D[np.isfinite(D.p)].sort_values(['td', 'part', 'ts'])
    D['prev'] = D.groupby(['td', 'part'])['p'].shift(1)
    D['kind'] = np.where((D.prev <= LO) & (D.p >= HI), 'JUMP', np.where((D.prev >= HI) & (D.p <= LO), 'DROP', np.where(D.prev.notna(), 'OTHER', 'FIRST')))
    D['bin'] = np.minimum((D.p / BIN).astype(int), int(1 / BIN) - 1)
    return D.sort_values('ts').reset_index(drop=True)


def frozen_p(pm):
    """Live frozen model B (counts only: no outcome is read to compute it)."""
    fz = json.load(open(FROZEN)); mm = fz['models']['B']
    X, _ = BI.design(pm)
    Z = np.column_stack([X[c].to_numpy(float) if c in X.columns else np.zeros(len(X)) for c in mm['cols']])
    z = (Z - np.array(mm['mean'])) / np.array(mm['scale'])
    return 1 / (1 + np.exp(-(mm['intercept'] + z @ np.array(mm['coef']))))


def compare(D, res_col):
    """d per swing reading = its residual minus the mean residual of OTHER readings in the same (part, p bin)."""
    ctrl = D[D.kind == 'OTHER'].groupby(['part', 'bin'])[res_col].mean()
    out = {}
    for k in ('JUMP', 'DROP'):
        S = D[D.kind == k]
        base = ctrl.reindex(pd.MultiIndex.from_arrays([S.part, S.bin])).to_numpy()
        d = (S[res_col].to_numpy(float) - base)
        d = d[np.isfinite(d)]
        if len(d) < 30:
            out[k] = dict(n=int(len(d))); continue
        p1 = V.stationary_boot_p(d, reps=5000, seed=SEED)
        out[k] = dict(n=int(len(d)), mean_d=float(d.mean()), p_two=float(min(1.0, 2 * min(p1, 1 - p1))), swing_mean=float(S[res_col].mean()))
    return out


def log_look(go, code):
    lk = dict(family=FAMILY, dataWindow='2021-2026 T5A / row 249 points minus sealed 2025-05-17..2026-06-14, walk-forward model B, NQ + ES', kind='EXPLORE',
              tests=4, label='Brk swings (<=40% <-> >=90% between consecutive readings): larger move or different break rate than expected? (no direction)',
              script='scripts/edge_plan/brk_swing.py', prereg=PREREG, claimSlug=FAMILY, notes={'user_go': go, 'code_sha256_16': code})
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged: ' + r.stderr[-300:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def run(go):
    import hashlib
    if os.path.exists(OUT):
        sys.exit(f'already run ({OUT})')
    if not go:
        sys.exit("needs --user-go with the user's words")
    code = {p: hashlib.sha256(open(os.path.join(ROOT, p), 'rb').read()).hexdigest()[:16] for p in ('scripts/edge_plan/brk_swing.py', PREREG)}
    pts = {r: points(r) for r in ('NQ', 'ES')}
    look = log_look(go, code)
    res = dict(look_id=look, code_sha256_16=code)
    for root, (pm, st) in pts.items():
        brk, up, dn, first = BI.labels_fast(pm, st)
        X, sets = BI.design(pm)
        p = BI.walk_forward(pm, X, brk, sets['B'])                    # test years 2021-2026, each fit on earlier years (sealed rows absent)
        yq = pd.read_parquet(os.path.join(BI.SM, 'v3', f't5a_preds_{root}.parquet'), columns=['eid', 'y']).set_index('eid')['y']
        ysz = yq.reindex(pm.eid).to_numpy(float)
        D = swings(pm, p)
        D['size_res'] = (ysz - pm.pred_model.to_numpy(float))[D.i]
        D['brk_res'] = brk[D.i] - D.p
        D['brk'] = brk[D.i]
        r = dict(points=int(len(D)), kinds=D.kind.value_counts().to_dict(), size=compare(D, 'size_res'), brk=compare(D, 'brk_res'))
        desc = {}
        for k in ('JUMP', 'DROP', 'OTHER'):
            S = D[D.kind == k]
            desc[k] = dict(n=int(len(S)), mean_p=float(S.p.mean()), break_rate=float(S.brk.mean()), size_res=float(np.nanmean(S.size_res)),
                           realized_over_forecast_median=float(np.exp(np.nanmedian(S.size_res))), rth_share=float((S.part == 'RTH').mean()))
        r['describe'] = desc
        # sensitivity (reported): any |change| >= 0.5 between consecutive readings, either direction
        big = D.prev.notna() & ((D.p - D.prev).abs() >= 0.5)
        r['sensitivity_abs_change_ge_0_5'] = dict(n=int(big.sum()), size_res=float(np.nanmean(D.size_res[big])), size_res_other=float(np.nanmean(D.size_res[D.prev.notna() & ~big])))
        res[root] = r
    tests = [('size', 'JUMP'), ('size', 'DROP'), ('brk', 'JUMP'), ('brk', 'DROP')]
    ps = [res['NQ'][a][b].get('p_two', 1.0) for a, b in tests]
    ph = V.holm(ps)
    verdict = {}
    for (a, b), padj in zip(tests, ph):
        nq, es = res['NQ'][a][b], res['ES'][a][b]
        floor = MIN_SIZE if a == 'size' else MIN_BRK
        ok = 'mean_d' in nq and 'mean_d' in es and padj <= 0.05 and np.sign(nq['mean_d']) == np.sign(es['mean_d']) and abs(nq['mean_d']) >= floor
        verdict[f'{a}_{b}'] = dict(p_holm=float(padj), nq_mean_d=nq.get('mean_d'), es_mean_d=es.get('mean_d'), PASS=bool(ok))
    res['verdict'] = verdict
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(res, open(OUT, 'w'), indent=1, default=str)
    print(json.dumps({'look': look, 'verdict': verdict, 'NQ_describe': res['NQ']['describe'], 'ES_describe': res['ES']['describe']}, indent=1, default=str))


def counts():
    out = {}
    for root in ('NQ', 'ES'):
        pm, st = points(root)
        p = frozen_p(pm)
        te = pm.fold.isin(BI.TEST_YEARS).to_numpy()
        p = np.where(te, p, np.nan)
        D = swings(pm, p)
        out[root] = dict(points=int(len(D)), kinds=D.kind.value_counts().to_dict(),
                         jump_by_part=D[D.kind == 'JUMP'].part.value_counts().to_dict(), drop_by_part=D[D.kind == 'DROP'].part.value_counts().to_dict(),
                         jump_days=int(D[D.kind == 'JUMP'].td.nunique()), drop_days=int(D[D.kind == 'DROP'].td.nunique()), note='frozen model p (counts only)')
    print(json.dumps(out, indent=1, default=str))


def selftest(reps=200):
    rng = np.random.default_rng(5); res = []
    def fake(effect, n=40000):
        p = rng.uniform(0, 1, n); part = rng.choice(['RTH', 'GLOBEX'], n)
        td = np.repeat(np.arange(n // 20), 20)[:n]
        D = pd.DataFrame({'i': np.arange(n), 'td': td, 'part': part, 'ts': pd.date_range('2021-01-01', periods=n, freq='min'), 'p': p})
        D = D.sort_values(['td', 'part', 'ts']); D['prev'] = D.groupby(['td', 'part'])['p'].shift(1)
        D['kind'] = np.where((D.prev <= LO) & (D.p >= HI), 'JUMP', np.where((D.prev >= HI) & (D.p <= LO), 'DROP', np.where(D.prev.notna(), 'OTHER', 'FIRST')))
        D['bin'] = np.minimum((D.p / BIN).astype(int), int(1 / BIN) - 1)
        noise = rng.standard_t(5, len(D)) * 0.35
        D['size_res'] = noise + effect * (D.kind == 'JUMP') + 0.3 * (D.p - 0.5)      # a level effect the bin matching must remove
        return D.sort_values('ts').reset_index(drop=True)
    D = fake(0.0)
    c = compare(D, 'size_res')
    res.append(('bin matching removes a pure level effect (no swing effect -> mean d ~0)', abs(c['JUMP']['mean_d']) < 0.03, round(c['JUMP']['mean_d'], 4)))
    pw = {}
    for eff in (0.10, 0.05, 0.0):
        hit = 0
        for s in range(reps // 2 if eff else reps):
            D = fake(eff, n=20000); c = compare(D, 'size_res')
            hit += int(c['JUMP'].get('p_two', 1) <= 0.0125 and abs(c['JUMP'].get('mean_d', 0)) >= MIN_SIZE)
        pw[eff] = hit / (reps // 2 if eff else reps)
    res.append(('false pass at zero <= 0.05 (alpha 0.0125 = Holm rank 1 of 4)', pw[0.0] <= 0.05, pw))
    for name, ok, info in res:
        print(json.dumps({'test': name, 'ok': bool(ok), 'info': info}, default=str))
    print(json.dumps({'summary': 'PASS' if all(r[1] for r in res) else 'FAIL', 'passed': sum(bool(r[1]) for r in res), 'total': len(res)}))
    return all(r[1] for r in res)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--counts', action='store_true'); ap.add_argument('--selftest', action='store_true')
    ap.add_argument('--run', action='store_true'); ap.add_argument('--user-go', default=None)
    A = ap.parse_args()
    if A.selftest:
        sys.exit(0 if selftest() else 1)
    if A.counts:
        counts(); sys.exit(0)
    if A.run:
        run(A.user_go); sys.exit(0)
    ap.error('give --counts, --selftest or --run')
