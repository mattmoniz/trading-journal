#!/usr/bin/env python3
"""Row 584 (docs/TREND_SEAT_BREAK_STRENGTH_PREREG_20261215.md): do trend-seat entries with no strength behind the break (low volume / weak push in the
30 minutes before the check) do worse? Trades = the seat as it runs (row 505 stage 2: 0.25 x cash ADR20 stop, 2 stop-outs a session), NQ 2016-09..2025-05-16.
Stages: selftest | run."""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'quant'))
import noise_band_momentum as NB  # noqa: E402
import zn_auction_concession as ZC  # noqa: E402

ROOT = NB.ROOT; FAMILY = CLAIM = 'trend_seat_break_strength_20261215'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'trend_seat_break_strength')
TRADES = os.path.join(ROOT, 'scratch', 'edge_plan', 'noise_band_stop', 'trades_NQ_s025_cap2.parquet')
WIN, LOOK, MIN_PRIOR, REPS, SEED, HALF, USD, COST = 30, 20, 150, 5000, 11, '2021-01-01', 2.0, None


def window_sum(cv, k):
    """Sum of bars k-WIN .. k-1 from a per-day cumulative array (columns = minutes from 09:30)."""
    return cv[:, k - 1] - (cv[:, k - WIN - 1] if k - WIN - 1 >= 0 else 0.0)


def rel_vol_table(V, usable):
    """day x check: the window's volume / the mean of the same window over the LOOK prior usable sessions (current excluded)."""
    cv = np.cumsum(np.nan_to_num(V), axis=1); out = {}
    u = np.flatnonzero(usable)
    for c in NB.CHECKS:
        k = c - NB.M0; s = window_sum(cv, k); ref = np.full(len(s), np.nan)
        su = pd.Series(s[u]).rolling(LOOK, min_periods=LOOK).mean().shift(1).to_numpy(); ref[u] = su
        with np.errstate(invalid='ignore', divide='ignore'): out[c] = s / ref
    return out


def causal_weak(x, min_prior=MIN_PRIOR):
    """WEAK = below the 1/3 quantile of all EARLIER values (expanding); NaN while fewer than min_prior earlier finite values."""
    x = np.asarray(x, float); w = np.full(len(x), np.nan); seen = []
    for i, v in enumerate(x):
        if len(seen) >= min_prior and np.isfinite(v): w[i] = float(v < np.quantile(seen, 1 / 3))
        if np.isfinite(v): seen.append(v)
    return w


def day_boot_p(pts, weak, day, reps=REPS, seed=SEED):
    """Statistic = mean(rest) - mean(weak) (> 0 is the hypothesis). One-sided p = share of day-blocked resamples with the statistic <= 0."""
    df = pd.DataFrame(dict(p=pts, w=weak, d=day)).dropna(); g = df.groupby('d')
    S = np.array([[x.p[x.w == 1].sum(), (x.w == 1).sum(), x.p[x.w == 0].sum(), (x.w == 0).sum()] for _, x in g], float)
    obs = S[:, 2].sum() / S[:, 3].sum() - S[:, 0].sum() / S[:, 1].sum(); rng = np.random.default_rng(seed); n = len(S); b = np.empty(reps)
    for r in range(reps):
        s = S[rng.integers(0, n, n)].sum(axis=0); b[r] = s[2] / s[3] - s[0] / s[1]
    return float(obs), float((b <= 0).mean())


def measures(T, g, F):
    di = pd.Series(np.arange(len(g['days'])), index=g['days']); d = di.reindex(pd.DatetimeIndex(T.day)).to_numpy(); assert np.isfinite(d).all(); d = d.astype(int)
    C = pd.DataFrame(g['close']).ffill(axis=1).to_numpy(); A = NB.adr20(g, F); RV = rel_vol_table(g['volume'], F['usable'])
    rel, push, ext, beyond = [], [], [], []
    for i, (dd, side, em) in enumerate(zip(d, T.side.to_numpy(), T.entry_min.to_numpy())):
        k = em - NB.M0; j = NB.CHECKS.index(em); price = C[dd, k - 1]; ref = C[dd, k - WIN - 1] if k - WIN - 1 >= 0 else g['open'][dd, 0]; a = A[dd]
        rel.append(RV[em][dd]); push.append(side * (price - ref) / a)
        hi, lo = np.nanmax(g['high'][dd, :k]), np.nanmin(g['low'][dd, :k]); extreme = hi if side > 0 else lo
        ext.append(side * (price - extreme) / a); band = F['UB'][dd, j] if side > 0 else F['LB'][dd, j]; beyond.append(side * (price - band) / a)
    return pd.DataFrame(dict(rel_vol=rel, push=push, extreme=ext, beyond=beyond), index=T.index)


def ctx(T):
    days = pd.DatetimeIndex(T.day); out = {}
    v9, vx, vn = ZC.iv_close('VIX9D'), ZC.iv_close('VIX'), ZC.iv_close('VXN')
    out['vix9d_over_vix_high'] = ZC.prior_flag((v9 / vx).dropna(), days, 60); out['vxn_over_vix_high'] = ZC.prior_flag((vn / vx).dropna(), days, 60)
    return out


def summarize(T, col):
    w = T[f'weak_{col}']; h = pd.DatetimeIndex(T.day) < pd.Timestamp(HALF); r = {}
    for nm, m in (('all', np.ones(len(T), bool)), ('first_half', h), ('second_half', ~h), ('long', T.side > 0), ('short', T.side < 0)):
        a, b = T.pts[m & (w == 1)], T.pts[m & (w == 0)]; r[nm] = dict(n_weak=int(a.size), weak_pts=round(float(a.mean()), 2), n_rest=int(b.size), rest_pts=round(float(b.mean()), 2), gap=round(float(b.mean() - a.mean()), 2))
    return r


def money(T, col, sp):
    keep = T[f'weak_{col}'] != 1; days = sorted(T.day.unique()); out = {}
    for nm, X in (('all trades', T), ('weak dropped', T[keep])):
        net = (X.pts * USD - sp['cost']).groupby(X.day).sum().reindex(days).fillna(0.0); eq = net.cumsum(); dd = float((eq.cummax().clip(lower=0) - eq).max())
        out[nm] = dict(trades=int(len(X)), usd_session=round(float(net.mean()), 2), total=round(float(net.sum()), 0), max_drawdown=round(dd, 0), worst_day=round(float(net.min()), 0))
    return out


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run'
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow='2016-09..2025-05-16 NQ 1-minute bars; seat trades row 505 s025 cap2; nothing later', kind='EXPLORE', tests=2,
                            script='scripts/edge_plan/trend_seat_break_strength.py', prereg='docs/TREND_SEAT_BREAK_STRENGTH_PREREG_20261215.md', claimSlug=CLAIM, ref='trend seat break strength 20261215',
                            label='Row 584: trend seat entries with weak volume / weak push in the 30 min before the check vs the rest, 2 counted one-sided tests'))], cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    T = pd.read_parquet(TRADES).sort_values(['day', 'entry_min']).reset_index(drop=True); g = NB.load('NQ'); F = NB.features(g); sp = NB.spec('NQ')
    M = measures(T, g, F); T = pd.concat([T, M], axis=1)
    for col in ('rel_vol', 'push', 'extreme', 'beyond'): T[f'weak_{col}'] = causal_weak(T[col].to_numpy())
    res = dict(look=int(open(mk).read().strip()), trades=int(len(T)), sessions=int(T.day.nunique()), mean_pts=round(float(T.pts.mean()), 2), cost_usd=sp['cost'],
               corr=T[['rel_vol', 'push', 'extreme', 'beyond']].corr(method='spearman').round(2).to_dict())
    ps = []
    for col in ('rel_vol', 'push'):
        obs, p = day_boot_p(T.pts.to_numpy(), T[f'weak_{col}'].to_numpy(), T.day.to_numpy()); res[col] = dict(gap_pts=round(obs, 2), p_one=p, split=summarize(T, col), money=money(T, col, sp)); ps.append(p)
    for col, hp in zip(('rel_vol', 'push'), NB.QV.holm(ps)):
        r = res[col]; r['holm_p'] = float(hp); both = r['split']['first_half']['gap'] > 0 and r['split']['second_half']['gap'] > 0
        r['verdict'] = 'PASS' if (hp <= 0.10 and r['gap_pts'] > 0 and both) else 'LEAN' if (r['p_one'] <= 0.10 and r['gap_pts'] > 0 and both) else 'NOT SHOWN'
    for col in ('extreme', 'beyond'):
        obs, p = day_boot_p(T.pts.to_numpy(), T[f'weak_{col}'].to_numpy(), T.day.to_numpy()); res[col] = dict(described=True, gap_pts=round(obs, 2), p_one=p, split=summarize(T, col), money=money(T, col, sp))
    C = ctx(T); res['context'] = {}
    for col in ('rel_vol', 'push'):
        for nm, f in C.items():
            for val in (1.0, 0.0):
                m = f == val; a, b = T.pts[m & (T[f'weak_{col}'] == 1)], T.pts[m & (T[f'weak_{col}'] == 0)]
                res['context'][f'{col} | {nm}={int(val)}'] = dict(n_weak=int(a.size), weak=round(float(a.mean()), 2), rest=round(float(b.mean()), 2), gap=round(float(b.mean() - a.mean()), 2))
    by_third = {}
    for col in ('rel_vol', 'push', 'extreme'):
        q = pd.qcut(T[col], 3, labels=['low', 'mid', 'high']); by_third[col] = {str(k): [int(v.size), round(float(v.mean()), 2)] for k, v in T.groupby(q, observed=True).pts}
    res['by_third_full_sample_described'] = by_third
    T.to_parquet(os.path.join(OUT, 'trades_with_measures.parquet')); json.dump(res, open(rp, 'w'), indent=1, default=str); print(json.dumps(res, indent=1, default=str))


def selftest():
    ok = 0
    w = causal_weak(np.r_[np.arange(10.0), [0.5, 9.5]], min_prior=10); assert np.isnan(w[:10]).all() and w[10] == 1 and w[11] == 0; ok += 1
    V = np.ones((25, NB.NB)); V[24, 60:90] = 2.0; usable = np.ones(25, bool); rv = rel_vol_table(V, usable)
    assert np.isnan(rv[600][19]) and abs(rv[600][20] - 1) < 1e-12 and abs(rv[660][24] - 2) < 1e-12 and abs(rv[630][24] - 1) < 1e-12, rv[660][24]; ok += 1
    cv = np.cumsum(np.ones((1, 60)), axis=1); assert window_sum(cv, 30)[0] == 30 and window_sum(cv, 45)[0] == 30; ok += 1
    pts = np.r_[np.full(50, -5.0), np.full(100, 5.0)]; weak = np.r_[np.ones(50), np.zeros(100)]; day = np.arange(150) // 3
    obs, p = day_boot_p(pts, weak, day, reps=300); assert abs(obs - 10) < 1e-9 and p < 0.01; ok += 1
    obs, p = day_boot_p(pts, 1 - weak, day, reps=300); assert obs < 0 and p > 0.99; ok += 1
    print(f'selftest {ok}/5 OK')


if __name__ == '__main__':
    {'selftest': selftest, 'run': run}[sys.argv[1]]()
