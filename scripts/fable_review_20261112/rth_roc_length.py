"""Prereg amendment A51 of docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md (user 2026-11-12: "So what if we try ROC1-9? For quicker firing"): the live rule on the RTH track with ROC length 1..9 against 10.
9 counted tests (Holm 0.10). Explore only (<= 2025-05-16). Stages: test | count (onsets and pre-trigger move, no outcome) | run (logs one look first).
Usage: ulimit -v 5500000; ./venv/bin/python3 scripts/fable_review_20261112/rth_roc_length.py <stage>"""
import os, sys, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in ('scripts/vacuum_sim', 'scripts/fable_review_20261112'): sys.path.insert(0, os.path.join(ROOT, p))
from zlookback import boot_diff
from pace_absolute import holm
LAST = '2025-05-16'; LS = tuple(range(1, 11)); OUT = os.path.join(ROOT, 'scratch', 'fable_review_20261112')


def run_tests():
    d = np.array(['a', 'b', 'b']); c = np.full(3, 2.0); assert np.allclose(boot_diff(d, c + 1, d, c, draws=20), 1.0)
    print('unit tests: all pass')

def collect(L, with_outcome):
    """onsets with ROC length L: explore_sessions sets Fm.L_ROC = 10 right before calling v2.feats, so the wrapper sets L inside the call."""
    import features as Fm, v2, unified_exit_lock as U
    orig = v2.feats
    def feats_L(*a, **k):
        Fm.L_ROC = L; return orig(*a, **k)
    v2.feats = feats_L; rows = []
    try:
        for e in U.vacuum_onsets():
            if e['date'] > LAST: continue
            a, s, c = e['a'], e['s'], e['c']; r = dict(L=L, date=e['date'], track=e['pop'][2:], pre10=float(s * (c[a] - c[a - 10])) if a - 10 >= 0 else np.nan)
            if with_outcome:
                r['net'] = U.sim_vac(e['o'], e['h'], e['l'], c, e['ei'], e['last'], s, e['sd'], None)[0]; r['drift30'] = float(s * (c[e['last']] - e['o'][e['ei']]))
            rows.append(r)
    finally: v2.feats = orig; Fm.L_ROC = 10
    return pd.DataFrame(rows)

def main():
    st = sys.argv[1] if len(sys.argv) > 1 else 'test'; run_tests()
    if st == 'test': return
    A = {L: collect(L, st == 'run') for L in LS}; n10 = int((A[10].track == 'RTH').sum()); assert n10 == 7118, f'L 10 must reproduce the 7,118 RTH onsets, got {n10}'
    print('L 10 reproduces the 7,118 explore RTH onsets')
    for L in LS:
        R = A[L][A[L].track == 'RTH']; print(f'  L {L:2d}: RTH onsets {len(R)} ({len(R) / R.date.nunique():.1f}/day), Globex {int((A[L].track == "GBX").sum())} | move in the 10 bars before the trigger (RTH, signed, points) median {R.pre10.median():+.1f}, mean {R.pre10.mean():+.1f}')
    if st != 'run': return
    r = subprocess.run(['node', '-e', "import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook({ family: 'fable_review_rth_roc_length_20261112', dataWindow: '2023-04..2025-05-16 explore', kind: 'EXPLORE', tests: 9, label: 'A51 RTH liquidity pull at ROC length 1..9 vs 10 (T41)', script: 'scripts/fable_review_20261112/rth_roc_length.py', prereg: 'docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md#A51', claimSlug: 'fable_rth_roc_length_20261112', ref: 'rth_roc_length_20261112_run1' }); console.log('look logged: ' + id); process.exit(0); })"], cwd=ROOT, capture_output=True, text=True)
    print(r.stdout.strip().split('\n')[-1] if r.returncode == 0 else 'LOOK LOG FAILED: ' + r.stderr[-300:])
    if r.returncode != 0: return
    pd.concat(A.values()).to_csv(os.path.join(OUT, 'rth_roc_length_events.csv'), index=False)
    B = A[10][A[10].track == 'RTH']; mid = sorted(B.date.unique())[B.date.nunique() // 2]; res = []
    for L in LS[:-1]:
        R = A[L][A[L].track == 'RTH']; m = boot_diff(R.date.values, R.net.values, B.date.values, B.net.values); res.append((L, R, m, float(np.mean(m <= 0))))
    adj = holm(np.array([x[3] for x in res]))
    print(f'\nBASELINE ROC10 RTH: {B.net.mean():+.2f} per trade (N {len(B)}), gross {B.net.mean() + 2:+.2f}, drift over the hold {B.drift30.mean():+.2f}')
    for (L, R, m, p), ad in zip(res, adj):
        h = [R[R.date < mid].net.mean() - B[B.date < mid].net.mean(), R[R.date >= mid].net.mean() - B[B.date >= mid].net.mean()]
        best = R.groupby('date').net.sum().sort_values(ascending=False).index[:5]; nb = R[~R.date.isin(best)].net.mean() - B.net.mean()
        print(f'COUNTED T41 L {L}: {R.net.mean():+.2f} (N {len(R)}, gross {R.net.mean() + 2:+.2f}, drift {R.drift30.mean():+.2f}) minus ROC10 = {R.net.mean() - B.net.mean():+.2f} [90%: {np.percentile(m, 5):+.2f}, {np.percentile(m, 95):+.2f}] p {p:.4f} Holm {ad:.4f} | halves {h[0]:+.2f} / {h[1]:+.2f} | without 5 best days {nb:+.2f} | MDE {2.12 * m.std():.2f} | LEAD {bool(ad < 0.10 and min(h) > 0 and nb > 0)}')
    print('\nDESCRIPTIVE Globex per L (row 37 already counted these): ' + ', '.join(f"L{L} {A[L][A[L].track == 'GBX'].net.mean():+.2f}" for L in LS))
    print('  RTH by year per L (2023 / 2024 / 2025): ' + '; '.join(f"L{L} " + ' / '.join(f"{A[L][(A[L].track == 'RTH') & (A[L].date.str[:4] == y)].net.mean():+.1f}" for y in ('2023', '2024', '2025')) for L in LS))

if __name__ == '__main__': main()
