"""Pause-anatomy explore read (docs/PAUSE_ANATOMY_PREREG_20261130.md sections 3-4). Counted mode logs the ledger look
FIRST (hr-023), then reads prices after P. --dry: random outcomes (no price after P, no look) to check the path and state
the resolution.
Usage: scratch/.venv/bin/python scripts/pause_anatomy/read.py [--dry] [--seed 1]"""
import argparse
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm'))
import store  # noqa: E402

PREREG = 'docs/PAUSE_ANATOMY_PREREG_20261130.md'
D0, D1 = '2023-03-07', '2025-05-16'
FEATS = ['F1_delta_descent', 'F2_delta_pause', 'F3_delta_shift', 'F4_vol_ratio', 'F5_against_at_extreme', 'F6_big_with', 'F7_pace']
NB, SEED, HORIZON = 5000, 642, 5400
RTH0, RTH1 = store.RTH_OPEN_S, store.RTH_CLOSE_S


def rolling_pct(E, col):
    """percentile of each pause's feature within the same side's pauses of the prior 20 sessions (>= 10; causal)."""
    out = pd.Series(np.nan, index=E.index)
    for side, g in E.groupby('side'):
        days = sorted(g.date.unique())
        by = {d: g.loc[g.date == d, col].to_numpy(float) for d in days}
        for k, d in enumerate(days):
            if k < 10:
                continue
            ref = np.concatenate([by[x] for x in days[max(0, k - 20):k]])
            ref = ref[np.isfinite(ref)]
            if len(ref) < 20:
                continue
            v = by[d]
            out.loc[g.index[g.date == d]] = np.where(np.isfinite(v), [(ref < x).mean() for x in v], np.nan)
    return out


def block_diff(a, ga, b, gb, rng, nb=NB):
    days = np.unique(np.concatenate([ga, gb]))
    ia = {d: np.flatnonzero(ga == d) for d in days}
    ib = {d: np.flatnonzero(gb == d) for d in days}
    bs = []
    for _ in range(nb):
        dd = rng.choice(days, len(days))
        xa, xb = np.concatenate([ia[d] for d in dd]), np.concatenate([ib[d] for d in dd])
        if len(xa) and len(xb):
            bs.append(a[xa].mean() - b[xb].mean())
    bs = np.array(bs)
    p2 = float(2 * min((bs <= 0).mean(), (bs >= 0).mean()))
    return dict(diff=float(a.mean() - b.mean()), n_a=int(len(a)), n_b=int(len(b)), ci95=[float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))],
                p_two_sided=p2, p_le0=float((bs <= 0).mean()))


def log_look():
    o = dict(family='pause_anatomy_20261130', dataWindow=f'{D0}..{D1} (explore, NQ ticks + 1-minute bars, RTH pauses 10:00-15:00)', kind='EXPLORE',
             tests=8, label='Pause anatomy: order-flow fingerprint of resumed vs failed pullback pauses + walk-forward real-time call',
             script='scripts/pause_anatomy/read.py', prereg=PREREG)
    r = subprocess.run(['node', os.path.join(ROOT, 'scripts', 'msm', 'log_look.mjs'), json.dumps(o)], capture_output=True, text=True, cwd=ROOT)
    if r.returncode != 0:
        sys.exit('LOOK NOT LOGGED: ' + r.stderr)
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def outcomes(E, mn):
    """RESUME / FAIL / TIMEOUT from 1-minute bars after P (a bar touching both: FAIL, conservative); M60 from the close at P;
    USD of the long-at-P / stop-below-the-low / 60-minute trade (stop fills at the bar open if it gapped through, cv-030)."""
    by = {d: (g.sec.to_numpy(), g.o.to_numpy(float), g.h.to_numpy(float), g.l.to_numpy(float), g.c.to_numpy(float)) for d, g in mn.groupby('date')}
    res, m60, usd = [], [], []
    for d, s, P, cP, u, ext in zip(E.date, E.side, E.P, E.close_P, E.u_P, E.ext):
        sec, o, h, l, c = by[d]
        j0 = np.searchsorted(sec, P)                       # first bar starting at or after P
        j1 = np.searchsorted(sec, min(P + HORIZON, RTH1))
        tgt, stp = cP + s * u, ext - s * store_tick()
        out = 'TIMEOUT'
        for j in range(j0, j1):
            hit_stop = (l[j] <= stp) if s == 1 else (h[j] >= stp)
            hit_tgt = (h[j] >= tgt) if s == 1 else (l[j] <= tgt)
            if hit_stop:
                out = 'FAIL'
                break
            if hit_tgt:
                out = 'RESUME'
                break
        res.append(out)
        k60 = np.searchsorted(sec, min(P + 3600, RTH1) - 60, 'right') - 1
        m60.append(s * (c[k60] - cP) / u)
        px = c[k60]
        for j in range(j0, min(k60 + 1, len(sec))):
            if (s == 1 and l[j] <= stp) or (s == -1 and h[j] >= stp):
                px = min(o[j], stp) if s == 1 else max(o[j], stp)
                break
        usd.append(s * (px - cP) * 2.0 - 2.0)
    return np.array(res), np.array(m60), np.array(usd)


def store_tick():
    return 0.25


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry', action='store_true')
    ap.add_argument('--seed', type=int, default=1)
    A = ap.parse_args()
    E = pd.read_parquet(os.path.join(ROOT, 'scratch', 'pause_anatomy', f'events_{D0}_{D1}.parquet'))
    E = E.sort_values(['date', 'P']).reset_index(drop=True)
    for c in FEATS:
        E['q_' + c] = rolling_pct(E, c)
    rng = np.random.default_rng(A.seed if A.dry else SEED)
    look = None
    if A.dry:
        E['out'] = np.where(rng.random(len(E)) < 0.45, 'RESUME', np.where(rng.random(len(E)) < 0.8, 'FAIL', 'TIMEOUT'))
        E['m60'] = rng.normal(0, 1, len(E))
        E['usd'] = E.m60 * E.u_P
        E['base60'] = 0.0
    else:
        look = log_look()
        mn = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'), columns=['date', 'sec', 'o', 'h', 'l', 'c'])
        mn = mn[(mn.date >= D0) & (mn.date <= D1) & (mn.sec >= RTH0) & (mn.sec < RTH1)].sort_values(['date', 'sec'])
        E['out'], E['m60'], E['usd'] = outcomes(E, mn)
        b = json.load(open(os.path.join(ROOT, 'scratch', 'pause_anatomy', 'base60.json'))) if os.path.exists(
            os.path.join(ROOT, 'scratch', 'pause_anatomy', 'base60.json')) else None
        if b is None:     # the same-clock long baseline (grind_up definition): mean 60-minute long move from each RTH minute, all sessions
            sg = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'events', 'sigma_sealed.parquet'), columns=['date', 'sec', 'sigma'])
            x = mn.merge(sg, on=['date', 'sec'], how='left')
            pv = x.pivot_table(index='date', columns='sec', values='c').sort_index().ffill(axis=1)
            pu = x.assign(u=x.c * x.sigma * np.sqrt(60)).pivot_table(index='date', columns='sec', values='u').sort_index().ffill(axis=1)
            sh = pv.shift(-60, axis=1)
            sh.iloc[:, -60:] = np.repeat(pv.iloc[:, -1].to_numpy()[:, None], 60, axis=1)
            b = {str(int(k)): float(v) for k, v in ((sh - pv) / pu).mean(axis=0).items()}
        E['base60'] = (E.P - 60).map(lambda t: b.get(str(int(t)), np.nan))
    E['ex60'] = E.m60 - E.side * E.base60
    res = dict(mode='DRY' if A.dry else 'COUNTED', look=look, n=len(E), by_side=E.groupby('side').size().to_dict(),
               outcome_counts=E.groupby(['side', 'out']).size().unstack(fill_value=0).to_dict('index'))
    L = E[E.side == 1].reset_index(drop=True)
    # ---- A: fingerprint, RESUME minus FAIL on rolling percentiles, Holm over 7
    fa, ps = {}, []
    for c in FEATS:
        q = L['q_' + c].to_numpy(float)
        r_, f_ = (L.out == 'RESUME').to_numpy() & np.isfinite(q), (L.out == 'FAIL').to_numpy() & np.isfinite(q)
        if r_.sum() > 10 and f_.sum() > 10:
            fa[c] = block_diff(q[r_], L.date.to_numpy(object)[r_], q[f_], L.date.to_numpy(object)[f_], rng)
            fa[c]['raw_median_resume'] = float(np.nanmedian(L.loc[r_, c]))
            fa[c]['raw_median_fail'] = float(np.nanmedian(L.loc[f_, c]))
            ps.append((c, fa[c]['p_two_sided']))
    ps.sort(key=lambda x: x[1])
    run = 0.0
    for i, (c, p) in enumerate(ps):
        run = max(run, min(1.0, (len(ps) - i) * p))
        fa[c]['p_holm'] = run
    res['A_fingerprint_long'] = fa
    res['base_resume_rate_long'] = float((L.out == 'RESUME').mean())
    # ---- B: walk-forward logistic, long side
    Xq = L[['q_' + c for c in FEATS]].to_numpy(float)
    Xq = np.where(np.isfinite(Xq), Xq, 0.5)
    y = (L.out == 'RESUME').astype(int).to_numpy()
    lab = (L.out != 'TIMEOUT').to_numpy() & L[['q_' + c for c in FEATS]].notna().any(axis=1).to_numpy()
    months = L.date.str[:7].to_numpy()
    prob = np.full(len(L), np.nan)
    for m in sorted(set(months)):
        if m < '2023-09':
            continue
        tr = (months < m) & lab
        if len(np.unique(L.date[months < m])) < 60 or len(np.unique(y[tr])) < 2:
            continue
        te = months == m
        mdl = LogisticRegression(C=1.0, max_iter=1000).fit(Xq[tr], y[tr])
        prob[te] = mdl.predict_proba(Xq[te])[:, 1]
    days = sorted(L.date.unique())
    call = np.full(len(L), np.nan)
    for k, d in enumerate(days):
        idx = np.flatnonzero(L.date.to_numpy() == d)
        ref = prob[np.isin(L.date.to_numpy(), days[max(0, k - 60):k])]
        ref = ref[np.isfinite(ref)]
        if len(ref) < 100:
            continue
        call[idx] = np.where(np.isfinite(prob[idx]), (prob[idx] >= np.median(ref)).astype(float), np.nan)
    ex = L.ex60.to_numpy(float)
    dd = L.date.to_numpy(object)
    c1, c0 = (call == 1) & np.isfinite(ex), (call == 0) & np.isfinite(ex)
    B = dict(called_minus_uncalled_ex60=block_diff(ex[c1], dd[c1], ex[c0], dd[c0], rng) if c1.any() and c0.any() else None,
             n_scored=int(np.isfinite(call).sum()))
    if c1.any():
        mid = np.sort(np.unique(dd[c1]))[len(np.unique(dd[c1])) // 2]
        B['halves'] = [float(ex[c1 & (dd < mid)].mean() - ex[c0 & (dd < mid)].mean()), float(ex[c1 & (dd >= mid)].mean() - ex[c0 & (dd >= mid)].mean())]
        B['called_resume_rate'] = float((L.out.to_numpy()[c1] == 'RESUME').mean())
        B['uncalled_resume_rate'] = float((L.out.to_numpy()[c0] == 'RESUME').mean())
        B['called_usd_per_trade'] = float(L.usd.to_numpy(float)[c1].mean())
        B['all_long_pauses_usd_per_trade'] = float(L.usd.to_numpy(float)[np.isfinite(call)].mean())
        bd = B['called_minus_uncalled_ex60']
        B['PASS'] = bool(bd and bd['ci95'][0] > 0 and min(B['halves']) > 0)
    res['B_realtime_call_long'] = B
    Mx = E[E.side == -1]
    res['mirror_down_trend_pauses'] = dict(n=len(Mx), resume_rate=float((Mx.out == 'RESUME').mean()), mean_ex60=float(Mx.ex60.mean()))
    out = os.path.join(ROOT, 'scratch', 'pause_anatomy', f"read_{res['mode']}{'_seed' + str(A.seed) if A.dry else ''}.json")
    json.dump(res, open(out, 'w'), indent=1, default=float)
    print(json.dumps(res, indent=1, default=float))


if __name__ == '__main__':
    main()
