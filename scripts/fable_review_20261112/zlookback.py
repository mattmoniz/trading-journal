"""Prereg amendment A47 of docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md (user 2026-11-12: "compare the last 75 100 150 bars of 10 bar moves to see if it helps in slow markets"): the lookback of the
z-score the ROC10 trigger is measured against, L = 50 today (features.L_BB), against 75 / 100 / 150. 3 counted tests (Holm 0.10), explore only (<= 2025-05-16). SLOW MARKET = Globex track + RTH onsets in the SLOW rolling
tercile of absolute tape speed (A42's classes). Stages: test | count (onset counts and speeds, no outcome) | run (logs one look first).
Usage: ulimit -v 5500000; ./venv/bin/python3 scripts/fable_review_20261112/zlookback.py <stage>"""
import os, sys, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'vacuum_sim')); sys.path.insert(0, HERE)
from pace_absolute import speed, rolling_class, holm
SEED = 20261112; DRAWS = 10000; LAST = '2025-05-16'; LS = (50, 75, 100, 150); OUT = os.path.join(ROOT, 'scratch', 'fable_review_20261112')
ORIGIN = 21600.0


def day_arrays(dates, v, days):
    """per-day sum and count of v aligned to the sorted day list `days`."""
    k = np.searchsorted(days, dates); return np.bincount(k, weights=v, minlength=len(days)), np.bincount(k, minlength=len(days)).astype(float)

def boot_diff(dates_a, va, dates_b, vb, draws=DRAWS, seed=SEED):
    """day-block bootstrap of mean(a) - mean(b): resample days jointly, each arm's sum / N over the drawn days."""
    days = np.array(sorted(set(dates_a) | set(dates_b))); sa, na = day_arrays(dates_a, va, days); sb, nb = day_arrays(dates_b, vb, days)
    pick = np.random.default_rng(seed).integers(0, len(days), (draws, len(days)))
    return sa[pick].sum(1) / np.maximum(na[pick].sum(1), 1) - sb[pick].sum(1) / np.maximum(nb[pick].sum(1), 1)

def run_tests():
    import features as Fm
    x = np.array([1.0, 2, 3, 4, 5, 6]); m, s = Fm.sma_sd(x, 3); assert np.allclose(m[2:], [2, 3, 4, 5]) and np.isnan(m[1])
    d = np.array(['a', 'a', 'b']); v = np.array([1.0, 3, 5]); b = boot_diff(d, v, d, v, draws=50); assert np.allclose(b, 0)      # identical arms: zero difference every draw
    b2 = boot_diff(d, v + 1, d, v, draws=50); assert np.allclose(b2, 1.0)                                                      # a constant +1 shift is +1 whatever days are drawn
    print('unit tests: all pass')

def collect(L, with_outcome):
    """All taken onsets with the z-score window set to L. The patch replaces the DEFAULT window of Fm.sma_sd, which v2.feats calls with no window for roc, ratio and duration."""
    import features as Fm
    import unified_exit_lock as U
    orig = Fm.sma_sd; Fm.sma_sd = lambda x, w=L: orig(x, w)
    try:
        rows = []
        for e in U.vacuum_onsets():
            if e['date'] > LAST: continue
            r = dict(L=L, date=e['date'], track=e['pop'][2:], s=e['s'], en=float(e['en'][e['a']]), sp=speed(e['dur'], e['a']), z=float(abs(e['zroc'][e['a']])))
            if with_outcome: r['net'] = U.sim_vac(e['o'], e['h'], e['l'], e['c'], e['ei'], e['last'], e['s'], e['sd'], None)[0]
            rows.append(r)
    finally: Fm.sma_sd = orig
    D = pd.DataFrame(rows)
    D['abs_t'] = pd.to_datetime(D.date) - pd.Timedelta(hours=6) + pd.to_timedelta(D.en, unit='s')
    D = D.sort_values('abs_t', kind='stable').reset_index(drop=True); D['cls'] = rolling_class(D.sp.values); return D

def slow_union(D): return D[(D.track == 'GBX') | ((D.track == 'RTH') & (D.cls == 'SLOW'))]

def main():
    st = sys.argv[1] if len(sys.argv) > 1 else 'test'; run_tests()
    if st == 'test': return
    A = {L: collect(L, st == 'run') for L in LS}
    assert int((A[50].track == 'RTH').sum()) == 7118, f'L=50 must reproduce the 7,118 explore RTH onsets, got {int((A[50].track == "RTH").sum())}'
    print('L=50 reproduces the explore RTH onset count (7,118)')
    for L in LS:
        D = A[L]; S = slow_union(D); print(f'  L {L:3d}: onsets {len(D)} (RTH {int((D.track == "RTH").sum())}, GBX {int((D.track == "GBX").sum())}) | slow union {len(S)} (GBX {int((S.track == "GBX").sum())}, RTH SLOW {int((S.track == "RTH").sum())}) | median |z| at trigger {D.z.median():.2f}')
    if st != 'run': return
    r = subprocess.run(['node', '-e', "import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook({ family: 'fable_review_zlookback_20261112', dataWindow: '2023-04..2025-05-16 explore', kind: 'EXPLORE', tests: 3, label: 'A47 z-score lookback 75/100/150 vs 50 in slow markets (T37a-c)', script: 'scripts/fable_review_20261112/zlookback.py', prereg: 'docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md#A47', claimSlug: 'fable_zlookback_20261112', ref: 'zlookback_20261112_run1' }); console.log('look logged: ' + id); process.exit(0); })"], cwd=ROOT, capture_output=True, text=True)
    print(r.stdout.strip().split('\n')[-1] if r.returncode == 0 else 'LOOK LOG FAILED: ' + r.stderr[-300:])
    if r.returncode != 0: return
    pd.concat(A.values()).drop(columns='abs_t').to_csv(os.path.join(OUT, 'zlookback_events.csv'), index=False)
    B = slow_union(A[50]); mid = sorted(B.date.unique())[len(B.date.unique()) // 2]; res = []
    print(f'\nBASELINE L 50: slow union mean net {B.net.mean():+.2f} (N {len(B)}), Globex {B[B.track == "GBX"].net.mean():+.2f} (N {int((B.track == "GBX").sum())}), RTH SLOW {B[B.track == "RTH"].net.mean():+.2f} (N {int((B.track == "RTH").sum())}), all RTH {A[50][A[50].track == "RTH"].net.mean():+.2f}')
    for L in LS[1:]:
        S = slow_union(A[L]); m = boot_diff(S.date.values, S.net.values, B.date.values, B.net.values); p = float(np.mean(m <= 0)); res.append((L, S, m, p))
    adj = holm(np.array([x[3] for x in res]))
    for (L, S, m, p), ad in zip(res, adj):
        hh = lambda X, f: X[f(X)].net.mean(); h1 = hh(S, lambda X: X.date < mid) - hh(B, lambda X: X.date < mid); h2 = hh(S, lambda X: X.date >= mid) - hh(B, lambda X: X.date >= mid)
        best = S.groupby('date').net.sum().sort_values(ascending=False).index[:5]; nb = S[~S.date.isin(best)].net.mean() - B.net.mean(); diff = S.net.mean() - B.net.mean()
        print(f'COUNTED T37 L {L}: slow union {S.net.mean():+.2f} (N {len(S)}) minus L50 {B.net.mean():+.2f}: {diff:+.2f} [90%: {np.percentile(m, 5):+.2f}, {np.percentile(m, 95):+.2f}] p {p:.4f} Holm {ad:.4f} | halves {h1:+.2f} / {h2:+.2f} | without the 5 best days {nb:+.2f} | MDE {2.12 * m.std():.2f} | LEAD {bool(ad < 0.10 and h1 > 0 and h2 > 0 and nb > 0)}')
    print('\nDESCRIPTIVE by cut (mean net per trade, N, trades/day):')
    for L in LS:
        D = A[L]; nd = D.date.nunique(); g = D[D.track == 'GBX']; rs = D[(D.track == 'RTH') & (D.cls == 'SLOW')]; ra = D[D.track == 'RTH']
        print(f'  L {L:3d}: Globex {g.net.mean():+.2f} ({len(g)}, {len(g) / nd:.2f}/day, gross {g.net.mean() + 2:+.2f}) | RTH SLOW {rs.net.mean():+.2f} ({len(rs)}) | RTH all {ra.net.mean():+.2f} ({len(ra)}, {len(ra) / nd:.2f}/day, gross {ra.net.mean() + 2:+.2f}) | RTH FAST {D[(D.track == "RTH") & (D.cls == "FAST")].net.mean():+.2f}')
    print('  by year, slow union (L50 / 75 / 100 / 150): ' + ', '.join(f"{y} " + ' / '.join(f"{slow_union(A[L])[slow_union(A[L]).date.str[:4] == y].net.mean():+.1f}" for L in LS) for y in ('2023', '2024', '2025')))

if __name__ == '__main__': main()
