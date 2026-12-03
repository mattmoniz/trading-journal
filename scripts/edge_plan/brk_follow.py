"""After a high-Brk break, does a DRIFT reading taken before it pick out the breaks that follow through? (user 2026-12-03, after row 269
showed follow-through is a coin flip and Gemini's direction formulas were discussed: 'Go on the follow through'). Prereg
docs/BRK_FOLLOW_PREREG_20261203.md, family brk_follow_20261203, register row 270.
Trades = row 269's own frozen trade list (scratch/edge_plan/brk_run_trades_{NQ,ES}.parquet, look 823; sha256 pinned in the prereg): stop entry
at the broken edge after a Brk >= 95% reading, ~60-min hold, net of slippage + commission; c = net points in the break direction / ADR20.
Two drift readings, each from the 1-minute bars that CLOSED by the reading (bar start <= decision - 1 min, cv-118), signed by the break side s:
  D1 order flow  (OFI / VPIN sign, Gemini #1-2): a1 = s * sum(ask_vol - bid_vol) / sum(volume) over the 30 bars before the reading
  D2 FPT drift   (Gemini's first-passage mu / sigma): a2 = s * (close[-1] - close[-61]) / (sd of 1-min close changes * sqrt(60)) over 60 bars
  A window must sit in one contract and have >= 20 (D1) / >= 40 (D2) bars, else that trade has no reading (counted).
Statistic per reading (changed after the outcome-blind counts, before any look: a1 > 0 on 86% and a2 > 0 on 92% of NQ trades, so an
aligned / opposed SIGN split cannot separate anything): STRENGTH terciles with CAUSAL cutoffs = the 1/3 and 2/3 quantiles of the reading over all
EARLIER trades (>= 300 earlier readings, else the trade is not scored). diff = mean c of the TOP third (strongest drift with the break) - mean c of
the BOTTOM third; stationary bootstrap over the scored trades in time order on x = c * (top/pi_t - bottom/pi_b) (its mean is the difference).
Holm m = 2 on NQ, one-sided. PASS per reading: Holm p <= 0.05 AND NQ top-third mean c >= 0.010 ADR20 (~3-4 pts net) AND ES diff > 0.
The sign split (aligned vs opposed) is reported, never gating.
Usage: --counts (no outcome read) | --selftest | --run --user-go '<words>'"""
import argparse
import hashlib
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
import validate as V  # noqa: E402

FAMILY = 'brk_follow_20261203'
PREREG = 'docs/BRK_FOLLOW_PREREG_20261203.md'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'brk_follow.json')
TRADES = os.path.join(ROOT, 'scratch', 'edge_plan', 'brk_run_trades_{}.parquet')
SM = os.path.join(ROOT, 'scratch', 'stat_model')
W1, W2, MIN1, MIN2 = 30, 60, 20, 40
FLOOR = 0.010
SEED = 270_001


def bars(root):
    s = pd.read_parquet(os.path.join(SM, f'stitched_1m_{root}.parquet'), columns=['contract', 'close', 'volume', 'bid_volume', 'ask_volume'])
    return s[s.index >= pd.Timestamp('2020-10-01', tz='UTC')].sort_index()


def readings(T, st):
    """a1, a2 per trade from bars with start in [dec - W, dec - 1 min] (all closed by dec). Never reads a bar starting at or after dec."""
    ts = st.index.as_unit('ms').asi8
    con = st.contract.to_numpy(); cl = st.close.to_numpy(float)
    imb = (st.ask_volume - st.bid_volume).to_numpy(float); vol = st.volume.to_numpy(float)
    a1 = np.full(len(T), np.nan); a2 = np.full(len(T), np.nan)
    dec = pd.DatetimeIndex(T.dec).as_unit('ms').asi8
    side = T.side.to_numpy(int)
    for j in range(len(T)):
        e = np.searchsorted(ts, dec[j] - 60_000, 'right')          # bars starting <= dec - 1 min
        s1 = np.searchsorted(ts, dec[j] - W1 * 60_000, 'left')
        if e - s1 >= MIN1 and (con[s1:e] == con[e - 1]).all() and vol[s1:e].sum() > 0:
            a1[j] = side[j] * imb[s1:e].sum() / vol[s1:e].sum()
        s2 = np.searchsorted(ts, dec[j] - (W2 + 1) * 60_000, 'left')
        if e - s2 >= MIN2 and (con[s2:e] == con[e - 1]).all():
            d = np.diff(cl[s2:e]); sd = d.std(ddof=1)
            if sd > 0:
                a2[j] = side[j] * (cl[e - 1] - cl[s2]) / (sd * np.sqrt(len(d)))
    return a1, a2


MIN_PRIOR = 300


def causal_terciles(a):
    """-1 bottom / 0 middle / +1 top third by cutoffs from EARLIER finite readings only (trades in time order); nan = not scored."""
    g = np.full(len(a), np.nan); seen = []
    for j, v in enumerate(a):
        if np.isfinite(v):
            if len(seen) >= MIN_PRIOR:
                q1, q2 = np.quantile(seen, [1 / 3, 2 / 3])
                g[j] = -1 if v <= q1 else (1 if v > q2 else 0)
            seen.append(v)
    return g


def diff_test(c, g, seed):
    """g: -1 / 0 / +1 groups (nan = unscored). diff = mean c(top) - mean c(bottom)."""
    ok = np.isfinite(g) & (g != 0)
    c, top = c[ok], g[ok] > 0
    if top.sum() < 30 or (~top).sum() < 30:
        return dict(n=int(ok.sum()))
    pi = top.mean()
    x = c * (top / pi - (~top) / (1 - pi))
    return dict(n=int(len(c)), n_top=int(top.sum()), mean_top=float(c[top].mean()), mean_bottom=float(c[~top].mean()),
                diff=float(c[top].mean() - c[~top].mean()), p_one=V.stationary_boot_p(x, reps=5000, seed=seed))


def sign_split(c, a):
    ok = np.isfinite(a) & (a != 0); al = a[ok] > 0; cc = c[ok]
    return dict(aligned_share=float(al.mean()), mean_aligned=float(cc[al].mean()), mean_opposed=float(cc[~al].mean()), n_opposed=int((~al).sum()))


def describe(T, a, name):
    ok = np.isfinite(a)
    D = T[ok].assign(a=a[ok])
    out = {}
    D['terc'] = pd.Series(causal_terciles(a)[ok], index=D.index).map({-1.0: 'bottom_third', 0.0: 'middle_third', 1.0: 'top_third'})
    for k, g in D.groupby('terc'):
        out[k] = dict(n=int(len(g)), mean_c=float(g.c.mean()), pts=float(g.c_pts.mean()), win=float((g.c_pts > 0).mean()), a_mean=float(g.a.mean()))
    for k, g in (('rth', D[D.part == 'RTH']), ('globex', D[D.part == 'GLOBEX']), ('morning', D[D.morning])):
        tp = g[g.terc == 'top_third']; bt = g[g.terc == 'bottom_third']
        out[k] = dict(n=int(len(g)), top=float(tp.c.mean()), bottom=float(bt.c.mean()), top_pts=float(tp.c_pts.mean()),
                      top_win=float((tp.c_pts > 0).mean()), n_top=int(len(tp)))
    out['by_year_diff'] = {int(y): float(g[g.terc == 'top_third'].c.mean() - g[g.terc == 'bottom_third'].c.mean()) for y, g in D.groupby(pd.to_datetime(D.td).dt.year)}
    out['missing'] = int((~ok).sum())
    return out


def code_hashes():
    f = ['scripts/edge_plan/brk_follow.py', PREREG] + [os.path.relpath(TRADES.format(r), ROOT) for r in ('NQ', 'ES')]
    return {p: hashlib.sha256(open(os.path.join(ROOT, p), 'rb').read()).hexdigest()[:16] for p in f}


def log_look(go, code):
    lk = dict(family=FAMILY, dataWindow="row 269 trade list (look 823): 2021-2026 minus sealed 2025-05-17..2026-06-14, NQ + ES, 1m stitched bars",
              kind='EXPLORE', tests=2, label='Among high-Brk break trades, does the strongest third of pre-reading drift with the break (D1 order-flow imbalance 30m, D2 FPT mu/sigma 60m; causal terciles) follow through more than the weakest third?',
              script='scripts/edge_plan/brk_follow.py', prereg=PREREG, claimSlug=FAMILY, notes={'user_go': go, 'code_sha256_16': code})
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged: ' + r.stderr[-300:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def run(go):
    if os.path.exists(OUT):
        sys.exit(f'already run ({OUT})')
    if not go:
        sys.exit("needs --user-go with the user's words")
    code = code_hashes()
    data = {}
    for root in ('NQ', 'ES'):
        T = pd.read_parquet(TRADES.format(root)).sort_values('dec').reset_index(drop=True)
        data[root] = (T, readings(T, bars(root)))
    look = log_look(go, code)
    res = dict(look_id=look, code_sha256_16=code)
    for root, (T, (a1, a2)) in data.items():
        c = T.c.to_numpy(float)
        res[root] = dict(n_trades=int(len(T)), D1=diff_test(c, causal_terciles(a1), SEED), D2=diff_test(c, causal_terciles(a2), SEED + 10),
                         sign_split=dict(D1=sign_split(c, a1), D2=sign_split(c, a2)),
                         describe=dict(D1=describe(T, a1, 'D1'), D2=describe(T, a2, 'D2')),
                         corr_a1_a2=float(pd.Series(a1).corr(pd.Series(a2), method='spearman')))
    ph = V.holm([res['NQ']['D1'].get('p_one', 1.0), res['NQ']['D2'].get('p_one', 1.0)])
    verdict = {}
    for t, padj in zip(('D1', 'D2'), ph):
        nq, es = res['NQ'][t], res['ES'][t]
        ok = 'diff' in nq and 'diff' in es and padj <= 0.05 and nq['mean_top'] >= FLOOR and es['diff'] > 0
        verdict[t] = dict(p_holm=float(padj), nq_diff=nq.get('diff'), nq_top=nq.get('mean_top'), es_diff=es.get('diff'), PASS=bool(ok))
    res['verdict'] = verdict
    json.dump(res, open(OUT, 'w'), indent=1, default=str)
    print(json.dumps(res, indent=1, default=str))


def counts():
    out = {}
    for root in ('NQ', 'ES'):
        T = pd.read_parquet(TRADES.format(root), columns=['dec', 'side', 'part', 'td']).sort_values('dec').reset_index(drop=True)
        a1, a2 = readings(T, bars(root))
        out[root] = dict(trades=int(len(T)), D1_missing=int(np.isnan(a1).sum()), D2_missing=int(np.isnan(a2).sum()),
                         D1_aligned_share=float(np.nanmean(a1 > 0)), D2_aligned_share=float(np.nanmean(a2 > 0)),
                         spearman_a1_a2=float(pd.Series(a1).corr(pd.Series(a2), method='spearman')), note='drift readings + break side only; c not read')
    print(json.dumps(out, indent=1))
    return out


def selftest(reps=100):
    rng = np.random.default_rng(11); res = []
    # 1. readings never use a bar starting at or after the decision, and respect the contract guard
    idx = pd.date_range('2022-01-03 14:00', periods=200, freq='min', tz='UTC')
    st = pd.DataFrame({'contract': 'A', 'close': 100 + np.cumsum(rng.normal(0, 1, 200)), 'volume': 100.0,
                       'bid_volume': 40.0, 'ask_volume': 60.0}, index=idx)
    T = pd.DataFrame({'dec': [idx[100]], 'side': [1]})
    a = readings(T, st)
    st2 = st.copy(); st2.iloc[100:, 1:] = [9e9, 100.0, 100.0, 0.0]
    b = readings(T, st2)
    res.append(('no bar at or after the decision is read', np.allclose(a[0], b[0]) and np.allclose(a[1], b[1]) and abs(a[0][0] - 0.2) < 1e-12, [a[0][0], a[1][0]]))
    st3 = st.copy(); st3.iloc[90:, 0] = 'B'
    c3 = readings(T, st3)
    res.append(('a window that crosses a contract roll gives no reading', np.isnan(c3[0][0]) and np.isnan(c3[1][0]), None))
    # 2. difference statistic: null false pass and planted power (n like the real NQ list)
    fp = pw = 0
    for r in range(reps):
        n = 5500; av = rng.normal(0, 1, n); noise = rng.standard_t(4, n) * 0.06
        g = causal_terciles(av)
        t0 = diff_test(noise, g, r)
        fp += int(t0['p_one'] <= 0.025 and t0['mean_top'] >= FLOOR)
        t1 = diff_test(noise + 0.012 * np.clip(av, -1.5, 1.5), g, r)
        pw += int(t1['p_one'] <= 0.025 and t1['mean_top'] >= FLOOR)
    res.append(('false pass at zero <= 0.05 (alpha 0.025 = Holm rank 1 of 2, plus the floor)', fp / reps <= 0.05, fp / reps))
    res.append(('planted c = +0.012 x drift (top third ~ +0.013) is found (power >= 0.8)', pw / reps >= 0.8, pw / reps))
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
        json.dump(counts(), open(os.path.join(ROOT, 'scratch', 'edge_plan', 'brk_follow_counts.json'), 'w'), indent=1); sys.exit(0)
    if A.run:
        run(A.user_go); sys.exit(0)
    ap.error('give --counts, --selftest or --run')
