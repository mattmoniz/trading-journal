"""Prereg amendment A49 of docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md (user 2026-11-12 "Run it"): the row 73 day-level split (DAYLOW = at least half of today's RTH bars so far below their usual
hourly level) on the explore liquidity pull, with the forward label's own functions. T39a ETR (the forward read's label), T39b proxy Ratio. 2 counted tests (Holm 0.10). Explore only (<= 2025-05-16).
Stages: test | count (labels only, no outcome) | run (logs one look first).   Usage: ulimit -v 5500000; ./venv/bin/python3 scripts/fable_review_20261112/daylow_explore.py <stage>"""
import os, sys, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in ('scripts/vacuum_sim', 'scripts/fable_review_20261111', 'scripts/fable_review_20261112'): sys.path.insert(0, os.path.join(ROOT, p))
from zlookback import boot_diff
from pace_absolute import holm
OUT = os.path.join(ROOT, 'scratch', 'fable_review_20261112'); LABELS = (('E', 'T39a ETR (forward label)'), ('R', 'T39b proxy Ratio'))


def run_tests():
    import features as Fm
    from vacuum_refill import day_low_share, rth_window, OPEN_RTH
    en = np.array([OPEN_RTH + 60.0 * i for i in range(6)]); rel = np.array([0.5, 2.0, 0.8, np.nan, 3.0, 0.1])
    assert abs(day_low_share(rel, en, 0, Fm.CLOSE, 2) - 2 / 3) < 1e-12 and abs(day_low_share(rel, en, 0, Fm.CLOSE, 4) - 0.5) < 1e-12, 'share of finite bars up to a with REL < 1'
    d = np.array(['a', 'b', 'b']); c = np.full(3, 2.0); assert np.allclose(boot_diff(d, c, d, 0 * c, draws=50), 2.0)   # a group against zeros = that group's mean (constant 2 whatever days are drawn)
    print('unit tests: all pass')

def collect(with_outcome):
    import features as Fm, unified_exit_lock as U
    from vacuum_refill import level_state, day_low_share, rth_window
    pe, pr, rows = [], [], []
    for X in U.explore_sessions():
        d, P, n0, F, close = X['date'], X['P'], X['n0'], X['F'], X['close']; en = np.asarray(P['en'], float); etr = Fm.ema(F['tr']); ratio = np.asarray(F['ratio'], float)
        rel = {'E': level_state(etr, en, n0, close, pe), 'R': level_state(ratio, en, n0, close, pr)}
        for e in U.session_onsets(d, P, n0, F, close):
            if e['pop'] != 'V_RTH': continue
            a = e['a']; r = dict(date=d)
            for k, rv in rel.items():
                sh = day_low_share(rv, en, n0, close, a) if rv is not None and np.isfinite(rv[a]) else float('nan')
                r[k] = bool(sh >= 0.5) if np.isfinite(sh) else None; r[k + '_share'] = sh
            if with_outcome: r['net'] = U.sim_vac(e['o'], e['h'], e['l'], e['c'], e['ei'], e['last'], e['s'], e['sd'], None)[0]
            rows.append(r)
        w = rth_window(en, n0, close); h = Fm.hour_et(en[w]); pe.append((h, etr[w])); pr.append((h, ratio[w])); pe, pr = pe[-Fm.K_PRIOR:], pr[-Fm.K_PRIOR:]
    return pd.DataFrame(rows)

def main():
    st = sys.argv[1] if len(sys.argv) > 1 else 'test'; run_tests()
    if st == 'test': return
    D = collect(st == 'run'); assert len(D) == 7118, f'must be the 7,118 explore RTH onsets, got {len(D)}'
    for k, lab in LABELS:
        S = D[D[k].notna()]; print(f'{lab}: labelled {len(S)} of {len(D)} | DAYLOW {int((S[k] == True).sum())} on {S[S[k] == True].date.nunique()} days, not DAYLOW {int((S[k] == False).sum())} on {S[S[k] == False].date.nunique()} days')
    print(f'  both labels agree on {100 * (D.E == D.R)[D.E.notna() & D.R.notna()].mean():.1f}% of fires')
    if st != 'run': return
    r = subprocess.run(['node', '-e', "import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook({ family: 'fable_review_daylow_explore_20261112', dataWindow: '2023-04..2025-05-16 explore', kind: 'EXPLORE', tests: 2, label: 'A49 row 73 day-level split on explore: ETR (T39a) and proxy Ratio (T39b)', script: 'scripts/fable_review_20261112/daylow_explore.py', prereg: 'docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md#A49', claimSlug: 'fable_daylow_explore_20261112', ref: 'daylow_explore_20261112_run1' }); console.log('look logged: ' + id); process.exit(0); })"], cwd=ROOT, capture_output=True, text=True)
    print(r.stdout.strip().split('\n')[-1] if r.returncode == 0 else 'LOOK LOG FAILED: ' + r.stderr[-300:])
    if r.returncode != 0: return
    D.to_csv(os.path.join(OUT, 'daylow_explore_events.csv'), index=False); res = []; mid = sorted(D.date.unique())[D.date.nunique() // 2]
    for k, lab in LABELS:
        S = D[D[k].notna()]; Lw, Nt = S[S[k] == True], S[S[k] == False]; m = boot_diff(Nt.date.values, Nt.net.values, Lw.date.values, Lw.net.values); p = float(np.mean(m >= 0))
        h = [Nt[Nt.date < mid].net.mean() - Lw[Lw.date < mid].net.mean(), Nt[Nt.date >= mid].net.mean() - Lw[Lw.date >= mid].net.mean()]
        best = Lw.groupby('date').net.sum().sort_values(ascending=False).index[:5]; nb = Nt.net.mean() - Lw[~Lw.date.isin(best)].net.mean(); res.append((k, lab, Lw, Nt, m, p, h, nb))
    adj = holm(np.array([x[5] for x in res]))
    for (k, lab, Lw, Nt, m, p, h, nb), ad in zip(res, adj):
        z = boot_diff(Lw.date.values, Lw.net.values, Lw.date.values, 0 * Lw.net.values)
        print(f'\nCOUNTED {lab}: not DAYLOW {Nt.net.mean():+.2f} (N {len(Nt)}) minus DAYLOW {Lw.net.mean():+.2f} (N {len(Lw)}) = {Nt.net.mean() - Lw.net.mean():+.2f} [90%: {np.percentile(m, 5):+.2f}, {np.percentile(m, 95):+.2f}] p {p:.4f} Holm {ad:.4f} | halves {h[0]:+.2f} / {h[1]:+.2f} | without DAYLOW 5 best days {nb:+.2f} | MDE {2.12 * m.std():.2f} | LEAD {bool(ad < 0.10 and max(h) < 0 and nb < 0)} | forward bar (<= -5) met: {bool(Nt.net.mean() - Lw.net.mean() <= -5)}')
        print(f'  DAYLOW alone {Lw.net.mean():+.2f} [90%: {np.percentile(z, 5):+.2f}, {np.percentile(z, 95):+.2f}] (gross {Lw.net.mean() + 2:+.2f}) | share of fires DAYLOW {100 * len(Lw) / (len(Lw) + len(Nt)):.0f}% | by year (DAYLOW / not): ' + ', '.join(f"{y} {Lw[Lw.date.str[:4] == y].net.mean():+.2f} / {Nt[Nt.date.str[:4] == y].net.mean():+.2f}" for y in ('2023', '2024', '2025')))
        q = pd.qcut(pd.concat([Lw, Nt])[k + '_share'], 4, duplicates='drop'); X = pd.concat([Lw, Nt]).assign(q=q)
        print('  by day-low share quartile (low share = thin/high-range day): ' + ', '.join(f'{iv} {g.net.mean():+.2f} ({len(g)})' for iv, g in X.groupby('q', observed=True)))

if __name__ == '__main__': main()
