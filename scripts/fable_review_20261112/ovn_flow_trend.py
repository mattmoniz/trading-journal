"""Prereg amendment A44 of docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md (user 2026-11-12: "You can test the 6-9 pm midnight trade idea"): does the overnight order-flow trade work only
when the 18:00-21:00 flow AGREES with the 20-day trend? 2 counted tests on explore nights (<= 2025-05-16), Holm 0.10; a TREND-ONLY control; descriptive look at the already-seen nights from
2026-06-15 (the 2025-05-17..2026-06-14 nights are never read). Trade = A43's k 1.0 ADR arm via ovn_sim.sim. Stages: test | count (labels only) | run (logs one look first).
Usage: ./venv/bin/python3 scripts/fable_review_20261112/ovn_flow_trend.py <stage>"""
import os, sys, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'tell_context', 'research_20261103')); sys.path.insert(0, HERE)
from ovn_sim import sim, load_days, SLIP
from ovn_flow_stops import adr_of, boot
LAST, RECENT, SEALED_TO = '2025-05-16', '2026-06-15', '2026-06-14'; EXIT_M, EXIT_ON = 870, 569; TREND_N = 20; SEED = 20261112; OUT = os.path.join(ROOT, 'scratch', 'fable_review_20261112')


def rth_close(x):
    m = np.array(x['m']); k = np.where((m >= 570) & (m < 960))[0]; return float(np.array(x['c'])[k[-1]]) if len(k) > 300 else np.nan

def trend_of(closes, dates, i, n=TREND_N):
    """sign of (previous trade date's RTH close - the RTH close n trade dates before it); 0 if missing. Uses only dates before i (known before 18:00)."""
    if i - 1 - n < 0: return 0
    a, b = closes[dates[i - 1]], closes[dates[i - 1 - n]]; return int(np.sign(a - b)) if np.isfinite(a) and np.isfinite(b) else 0

def holm(ps):
    o = np.argsort(ps); adj = np.empty(len(ps)); mx = 0.0
    for r_, i in enumerate(o): mx = max(mx, min(1.0, ps[i] * (len(ps) - r_))); adj[i] = mx
    return adj

def run_tests():
    c = {f'd{i}': float(i) for i in range(25)}; ds = [f'd{i}' for i in range(25)]
    assert trend_of(c, ds, 22) == 1 and trend_of(c, ds, 20) == 0, 'needs n+1 earlier dates, uses only the past'
    c2 = dict(c); c2['d21'] = -5.0; assert trend_of(c2, ds, 22) == -1
    print('unit tests: all pass')

def build(DAY, use):
    dates = sorted(DAY); closes = {d: rth_close(DAY[d]) for d in dates}; rngs = {}
    for d in dates:
        x = DAY[d]; m = np.array(x['m']); k = (m >= 570) & (m < 960); rngs[d] = float(np.max(np.array(x['h'])[k]) - np.min(np.array(x['l'])[k])) if k.sum() > 300 else np.nan
    rows = []
    for i, d in enumerate(dates):
        if not use(d): continue
        x = DAY[d]; net = x['ask'] - x['bid']; adr = adr_of(rngs, dates, i); tr = trend_of(closes, dates, i)
        if adr is None or x['ask'] + x['bid'] <= 0 or net == 0 or tr == 0: continue
        s = 1 if net > 0 else -1; m = np.array(x['m']); j0 = int(np.argmax(m >= 0)); o0 = x['o'][j0]; r = dict(date=d, s=s, trend=tr, aligned=bool(s == tr))
        r['flow'] = sim(x, s, o0 + s * SLIP, adr, EXIT_M)[0]; r['trend_only'] = sim(x, tr, o0 + tr * SLIP, adr, EXIT_M)[0]
        r['flow_on'] = sim(x, s, o0 + s * SLIP, adr, EXIT_ON)[0]; r['trend_on'] = sim(x, tr, o0 + tr * SLIP, adr, EXIT_ON)[0]
        rows.append(r)
    return pd.DataFrame(rows)

def main():
    st = sys.argv[1] if len(sys.argv) > 1 else 'test'; run_tests()
    if st == 'test': return
    DAY = load_days(); DAY = {d: x for d, x in DAY.items() if d <= LAST or d >= RECENT}          # the sealed nights are dropped before anything is computed
    assert not any(LAST < d <= SEALED_TO for d in DAY)
    if st == 'count':
        E = build(DAY, lambda d: d <= LAST); print(f'explore nights {len(E)}: ALIGNED {int(E.aligned.sum())}, MISALIGNED {int((~E.aligned).sum())}'); return
    r = subprocess.run(['node', '-e', "import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook({ family: 'ovn_flow_trend_20261112', dataWindow: '2023-03..2025-05-16 explore + 2026-06-15.. already seen', kind: 'EXPLORE', tests: 2, label: 'A44 6-9 pm flow trade ALIGNED with the 20-day trend (T34a, T34b) + trend-only control', script: 'scripts/fable_review_20261112/ovn_flow_trend.py', prereg: 'docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md#A44', claimSlug: 'fable_ovn_flow_trend_20261112', ref: 'ovn_flow_trend_20261112_run1' }); console.log('look logged: ' + id); process.exit(0); })"], cwd=ROOT, capture_output=True, text=True)
    print(r.stdout.strip().split('\n')[-1] if r.returncode == 0 else 'LOOK LOG FAILED: ' + r.stderr[-300:])
    if r.returncode != 0: return
    E = build(DAY, lambda d: d <= LAST); R = build(DAY, lambda d: d >= RECENT); E.to_csv(os.path.join(OUT, 'ovn_flow_trend_explore.csv'), index=False); R.to_csv(os.path.join(OUT, 'ovn_flow_trend_recent.csv'), index=False)
    A, M = E[E.aligned], E[~E.aligned]; h = sorted(E.date)[len(E) // 2]
    ma = boot(A.date.values, A.flow.values); pa = float(np.mean(ma <= 0)); mb = boot(A.date.values, A.flow.values) - boot(M.date.values, M.flow.values, seed=SEED + 1); pb = float(np.mean(mb <= 0)); adj = holm(np.array([pa, pb]))
    def nb(df, col): best = df.sort_values(col, ascending=False).date.values[:5]; return df[~df.date.isin(best)][col].mean()
    ha = [A[A.date < h].flow.mean(), A[A.date >= h].flow.mean()]; hm = [M[M.date < h].flow.mean(), M[M.date >= h].flow.mean()]
    print(f'explore nights {len(E)} ({E.date.min()}..{E.date.max()}): ALIGNED {len(A)}, MISALIGNED {len(M)}')
    print(f'COUNTED T34a (ALIGNED mean, dollars): {A.flow.mean():+.2f} [90%: {np.percentile(ma, 5):+.1f}, {np.percentile(ma, 95):+.1f}] p {pa:.4f} Holm {adj[0]:.4f} | halves {ha[0]:+.1f} / {ha[1]:+.1f} | without 5 best nights {nb(A, "flow"):+.1f} | MDE {2.12 * ma.std():.1f} | LEAD {bool(adj[0] < 0.10 and min(ha) > 0 and nb(A, "flow") > 0)}')
    print(f'COUNTED T34b (ALIGNED minus MISALIGNED): {A.flow.mean() - M.flow.mean():+.2f} [90%: {np.percentile(mb, 5):+.1f}, {np.percentile(mb, 95):+.1f}] p {pb:.4f} Holm {adj[1]:.4f} | halves {ha[0] - hm[0]:+.1f} / {ha[1] - hm[1]:+.1f} | MDE {2.12 * mb.std():.1f} | LEAD {bool(adj[1] < 0.10 and min(ha[0] - hm[0], ha[1] - hm[1]) > 0 and nb(A, "flow") - M.flow.mean() > 0)}')
    print(f'CONTROL trend-only, same nights: all {E.trend_only.mean():+.2f}, on the ALIGNED nights {A.trend_only.mean():+.2f} (= the flow trade there), on the MISALIGNED nights {M.trend_only.mean():+.2f} | flow trade all nights {E.flow.mean():+.2f}')
    print(f'DESCRIPTIVE exit 09:29 (overnight only): flow ALIGNED {A.flow_on.mean():+.2f}, MISALIGNED {M.flow_on.mean():+.2f}, trend-only {E.trend_on.mean():+.2f}, flow all {E.flow_on.mean():+.2f}')
    E['yr'] = E.date.str[:4]; print('  by year ALIGNED / MISALIGNED / trend-only: ' + ', '.join(f"{y} {g[g.aligned].flow.mean():+.1f} ({int(g.aligned.sum())}) / {g[~g.aligned].flow.mean():+.1f} ({int((~g.aligned).sum())}) / {g.trend_only.mean():+.1f}" for y, g in E.groupby('yr')))
    RA, RM = R[R.aligned], R[~R.aligned]
    print(f'\nRECENT nights from {RECENT} (already seen, descriptive): {len(R)} nights, trend up on {int((R.trend == 1).sum())}, ALIGNED share {R.aligned.mean():.2f} | flow trade {R.flow.mean():+.1f} (ALIGNED {RA.flow.mean():+.1f} N {len(RA)}, MISALIGNED {RM.flow.mean():+.1f} N {len(RM)}) | trend-only {R.trend_only.mean():+.1f} | always long {R.apply(lambda r: r.flow if r.s == 1 else (r.trend_only if r.trend == 1 else np.nan), axis=1).mean():+.1f} (approx, nights where a long was taken)')
    print(f'  flow direction on recent nights: LONG {int((R.s == 1).sum())}, SHORT {int((R.s == -1).sum())}; flow trade LONG {R[R.s == 1].flow.mean():+.1f}, SHORT {R[R.s == -1].flow.mean():+.1f}')

if __name__ == '__main__': main()
