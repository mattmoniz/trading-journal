"""A52-C audit (2026-11-12): (1) independent re-derivation of the corrected fresh-window gated rule from its event file; (2) the explore thrust-size quintiles that started A52 (A51 post-hoc, look 299 events)
recomputed with the CAUSAL thrust size (es_shared.zmove_causal), descriptive, 0 counted tests, one look logged first. Usage: ulimit -v 5500000; ./venv/bin/python3 scripts/fable_review_20261112/thrust_size_explore_causal.py"""
import os, sys, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in ('scripts/vacuum_sim', 'scripts/fable_review_20261112'): sys.path.insert(0, os.path.join(ROOT, p))
import es_shared as ESM
OUT = os.path.join(ROOT, 'scratch', 'fable_review_20261112')
r = subprocess.run(['node', '-e', "import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook({ family: 'fable_review_thrust_size_fresh_20261112', dataWindow: '2023-04..2025-05-16 explore', kind: 'EXPLORE', tests: 0, label: 'A52-C audit: explore thrust-size quintiles with the causal measure (descriptive)', script: 'scripts/fable_review_20261112/thrust_size_explore_causal.py', prereg: 'docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md#A52', claimSlug: 'fable_thrust_size_fresh_20261112', ref: 'thrust_size_explore_causal_20261112' }); console.log('look logged: ' + id); process.exit(0); })"], cwd=ROOT, capture_output=True, text=True)
print(r.stdout.strip().split('\n')[-1] if r.returncode == 0 else 'LOOK LOG FAILED: ' + r.stderr[-300:]); assert r.returncode == 0
D = pd.read_csv(os.path.join(OUT, 'thrust_size_fresh_events.csv')); R = D[D.track == 'RTH'].sort_values(['date', 'a']); cut = None
import unified_exit_lock as U
NQ = ESM.minute_frame(os.path.join(OUT, 'nq1m_explore_oc.csv')); rows = []
for e in U.vacuum_onsets():
    a, n0, en = e['a'], e['n0'], e['en']
    if a - 10 < n0: continue
    t0, t1 = ESM.ts_of(e['date'], en[a - 10]), ESM.ts_of(e['date'], en[a]); zc = ESM.zmove_causal(NQ, t0, t1, e['s']); zo = ESM.zmove(NQ, t0, t1, e['s'])
    rows.append(dict(date=e['date'], track=e['pop'][2:], zc=zc, zo=zo, net=U.sim_vac(e['o'], e['h'], e['l'], e['c'], e['ei'], e['last'], e['s'], e['sd'], None)[0]))
X = pd.DataFrame(rows); cut = float(np.quantile(X[(X.track == 'RTH') & X.zc.notna()].zc, 0.8))
taken = []                                                    # (1) independent gated rule: own loop, own lock arithmetic
for (d,), g in R.groupby(['date']):
    busy = -10 ** 9
    for _, row in g.iterrows():
        if pd.notna(row.nz) and row.nz > cut and row.a >= busy: taken.append(row.net); busy = row.a + 30
print(f'(1) gated RTH re-derived (cutoff {cut:.3f} recomputed here): {np.mean(taken):+.2f} per trade, N {len(taken)}')
for t in ('RTH', 'GBX'):
    for col, lab in (('zo', 'OLD (lookahead)'), ('zc', 'CAUSAL')):
        Y = X[(X.track == t) & X[col].notna()].copy(); Y['q'] = pd.qcut(Y[col], 5, labels=False) + 1; mid = sorted(Y.date.unique())[Y.date.nunique() // 2]; q5 = Y[Y.q == 5]
        print(f'(2) explore {t} {lab}: ' + ', '.join(f'Q{k} {Y[Y.q == k].net.mean():+.2f}' for k in range(1, 6)) + f' | top fifth halves {q5[q5.date < mid].net.mean():+.2f} / {q5[q5.date >= mid].net.mean():+.2f} | top minus rest {q5.net.mean() - Y[Y.q < 5].net.mean():+.2f} (N {len(Y)})')
print(f'   share of explore RTH onsets where the causal measure is missing (signal window inside one minute): {X[X.track == "RTH"].zc.isna().mean():.3f}; corr(old, causal) {X[["zo", "zc"]].dropna().corr().iloc[0, 1]:.3f}')
