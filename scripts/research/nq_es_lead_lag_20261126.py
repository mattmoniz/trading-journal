#!/usr/bin/env python3
"""Does ES lead NQ second by second? (prereg docs/NQ_ES_LEAD_LAG_PREREG_20261126.md, look 568). Explore only, read-only."""
import os, sys, json, random
import numpy as np, pandas as pd
ROOT = '/home/mmoniz/trading-journal'
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm'))
import store  # noqa: E402

SEALED = ('2025-05-17', '2026-06-14')
RTH_A, RTH_B = 55800, 79200          # sec since 18:00 ET open (09:30, 16:00)
HS = (1, 5, 15, 60)
TICK = 0.25

def days_available():
    es = {f[:10] for f in os.listdir(os.path.join(store.TICKS, 'ES')) if f.endswith('.parquet')}
    nq = {f[:10] for f in os.listdir(os.path.join(store.TICKS, 'NQ')) if f.endswith('.parquet')}
    return sorted(d for d in es & nq if '2023-03-07' <= d <= '2025-05-16' and not (SEALED[0] <= d <= SEALED[1]))

def sec_series(d, sym):
    s = store.load_session(d, sym=sym)
    if s is None or len(s) == 0: return None
    s = s[(s.sec >= RTH_A) & (s.sec < RTH_B)]
    if len(s) < 1000: return None
    last = s.groupby(s.sec.astype(int))['price'].last()
    idx = np.arange(RTH_A, RTH_B)
    return last.reindex(idx).ffill().bfill().values

def day_stats(d):
    es, nq = sec_series(d, 'ES'), sec_series(d, 'NQ')
    if es is None or nq is None: return None
    out = {}
    for h in HS:
        e = es[::h]; n = nq[::h]
        de = np.diff(e) / TICK; dn = np.diff(nq[::h]) / TICK
        # aligned: past ES/NQ move over [t-h,t] vs NQ next move over [t,t+h]
        pe, pn, fn = de[:-1], dn[:-1], dn[1:]
        fe = de[1:]
        ok = np.isfinite(pe) & np.isfinite(pn) & np.isfinite(fn)
        pe, pn, fn, fe2 = pe[ok], pn[ok], fn[ok], fe[ok]
        if len(fn) < 50: continue
        X = np.column_stack([np.ones(len(pe)), pe, pn])
        try:
            beta = np.linalg.lstsq(X, fn, rcond=None)[0]
        except Exception:
            continue
        # catch-up gap with a within-session causal size ratio (first 30 min of the session as the ratio warm-up)
        warm = max(1, (1800 // h))
        ratio = (np.abs(dn[:warm]).mean() / max(np.abs(de[:warm]).mean(), 1e-9)) if warm < len(dn) else np.nan
        gap = pe[warm:] * ratio - pn[warm:]
        out[h] = {
            'n': int(len(fn)),
            'sxy_lead': float(np.sum((pe - pe.mean()) * (fn - fn.mean()))), 'sxx_e': float(np.sum((pe - pe.mean())**2)), 'syy_n': float(np.sum((fn - fn.mean())**2)),
            'corr_lead': float(np.corrcoef(pe, fn)[0, 1]) if pe.std() > 0 and fn.std() > 0 else np.nan,
            'corr_rev': float(np.corrcoef(pn, fe2)[0, 1]) if pn.std() > 0 and fe2.std() > 0 else np.nan,
            'corr_own': float(np.corrcoef(pn, fn)[0, 1]) if pn.std() > 0 and fn.std() > 0 else np.nan,
            'b_es': float(beta[1]), 'b_nq': float(beta[2]),
            'gap': gap.tolist() if np.isfinite(ratio) else [], 'gap_next': fn[warm:].tolist() if np.isfinite(ratio) else [],
        }
    return out

def boot(vals, n=2000, seed=0):
    v = np.array([x for x in vals if np.isfinite(x)])
    if len(v) < 5: return (np.nan, np.nan, np.nan)
    r = np.random.default_rng(seed); b = np.array([v[r.integers(0, len(v), len(v))].mean() for _ in range(n)])
    return (float(v.mean()), float(np.percentile(b, 10)), float(np.percentile(b, 90)))

def run(days, label):
    per = {}; skipped = 0
    for d in days:
        st = day_stats(d)
        if not st: skipped += 1; continue
        per[d] = st
    print(f'\n== {label}: {len(per)} days used, {skipped} skipped')
    thr_pool = {h: [] for h in HS}
    for h in HS:
        rows = [per[d][h] for d in sorted(per) if h in per[d]]
        print(f' h={h:>2}s  lead corr(ES past, NQ next) mean/CI80 {np.round(boot([r["corr_lead"] for r in rows]),4)}'
              f' | reverse corr(NQ past, ES next) {np.round(boot([r["corr_rev"] for r in rows]),4)}'
              f' | NQ own autocorr {np.round(boot([r["corr_own"] for r in rows]),4)}')
        print(f'        partial ES coef (NQ ticks per ES tick, beyond NQ own) {np.round(boot([r["b_es"] for r in rows]),4)}  NQ own coef {np.round(boot([r["b_nq"] for r in rows]),4)}')
        # catch-up: top 1% |gap| using the PRIOR 20 days' gap distribution (causal), NQ next move in gap direction in points
        dd = sorted(d for d in per if h in per[d]); daily = []
        for i, d in enumerate(dd):
            prior = [abs(g) for p in dd[max(0, i - 20):i] for g in per[p][h]['gap']]
            if len(prior) < 500: continue
            thr = np.percentile(prior, 99)
            g = np.array(per[d][h]['gap']); nx = np.array(per[d][h]['gap_next'])
            sel = np.abs(g) >= thr
            if sel.sum() == 0: continue
            daily.append(float(np.mean(np.sign(g[sel]) * nx[sel]) * TICK))   # points per signal, averaged per day
        m = boot(daily)
        print(f'        catch-up at top-1% gap: NQ next-{h}s move in gap direction = {m[0]:.3f} pt (CI80 {m[1]:.3f}..{m[2]:.3f}) on {len(daily)} days; cost to trade = 1.0 pt round trip')
    return per

if __name__ == '__main__':
    days = days_available()
    r1, r2 = random.Random(1126), random.Random(2611)
    disc = sorted(r1.sample(days, 80)); rest = [d for d in days if d not in set(disc)]
    conf = sorted(r2.sample(rest, 80))
    print('explore days available', len(days))
    run(disc, 'DISCOVERY'); run(conf, 'CONFIRM')
