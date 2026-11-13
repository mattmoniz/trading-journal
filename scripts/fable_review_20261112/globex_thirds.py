"""Prereg amendment A53 of docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md (user 2026-11-12: test Globex in thirds and wait for a faster-than-normal session): the liquidity pull's Globex fires by window
(ASIA 18:00-02:59, LONDON 03:00-06:59, PRE 07:00-09:25 ET) and by session speed state (median pace of the last 30 bars < 0.5 = FAST). 6 counted tests on explore, replication 2026-06-15..11-12.
Stages: test | count | run (logs one look first).   Usage: ulimit -v 5500000; ./venv/bin/python3 scripts/fable_review_20261112/globex_thirds.py <stage>"""
import os, sys, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in ('scripts/vacuum_sim', 'scripts/fable_review_20261111', 'scripts/fable_review_20261112'): sys.path.insert(0, os.path.join(ROOT, p))
from zlookback import boot_diff
from pace_absolute import holm
LAST = '2025-05-16'; SEALED = ('2025-05-17', '2026-06-14'); OUT = os.path.join(ROOT, 'scratch', 'fable_review_20261112'); W = 30


def window_of(en):
    """en = seconds since 18:00 ET of the previous day (bar end). ASIA < 03:00 ET (9 h), LONDON < 07:00 (13 h), PRE otherwise."""
    return 'ASIA' if en < 9 * 3600 else ('LONDON' if en < 13 * 3600 else 'PRE')

def state_of(pace, a, w=W):
    """median pace of the w bars ending at a (causal); NaN-only window -> None; FAST when below 0.5."""
    v = np.asarray(pace[max(0, a - w + 1):a + 1], float); v = v[np.isfinite(v)]
    return None if not len(v) else ('FAST' if float(np.median(v)) < 0.5 else 'SLOW')

def run_tests():
    assert window_of(0) == 'ASIA' and window_of(9 * 3600 - 1) == 'ASIA' and window_of(9 * 3600) == 'LONDON' and window_of(13 * 3600) == 'PRE' and window_of(55500) == 'PRE'
    p = np.array([0.9, 0.9, 0.1, 0.2, 0.3, np.nan]); assert state_of(p, 4, 3) == 'FAST' and state_of(p, 1, 2) == 'SLOW' and state_of(np.array([np.nan]), 0) is None
    assert state_of(np.array([0.9, 0.1]), 0, 30) == 'SLOW', 'uses only bars up to a'
    d = np.array(['a', 'b']); c = np.full(2, 2.0); assert np.allclose(boot_diff(d, c, d, 0 * c, draws=10), 2.0)
    print('unit tests: all pass')

def collect(with_outcome):
    import unified_exit_lock as U, depth_sessions as DS
    rows = []
    def add(X, corpus):
        F = X['F']
        for e in U.session_onsets(X['date'], X['P'], X['n0'], F, X['close']):
            if e['pop'] != 'V_GBX': continue
            a = e['a']; r = dict(corpus=corpus, date=e['date'], win=window_of(float(e['en'][a])), state=state_of(F['pace'], a))
            if with_outcome: r['net'] = U.sim_vac(e['o'], e['h'], e['l'], e['c'], e['ei'], e['last'], e['s'], e['sd'], None)[0]
            rows.append(r)
    for X in U.explore_sessions():
        if X['date'] <= LAST: add(X, 'EXPLORE')
    for X in DS.bar_sessions('2026-06-15', '2026-11-12', DS.LIVE_SOURCES, first='2026-06-15'):
        assert not (SEALED[0] <= X['date'] <= SEALED[1])
        if 'skip' not in X: add(X, 'G2026')
    return pd.DataFrame(rows)

def main():
    st = sys.argv[1] if len(sys.argv) > 1 else 'test'; run_tests()
    if st == 'test': return
    D = collect(st == 'run')
    for c, g in D.groupby('corpus'): print(f'{c}: Globex fires {len(g)} on {g.date.nunique()} nights | by window ' + ', '.join(f"{w} {int((g.win == w).sum())} (FAST {int(((g.win == w) & (g.state == 'FAST')).sum())})" for w in ('ASIA', 'LONDON', 'PRE')) + f" | state unknown {int(g.state.isna().sum())}")
    if st != 'run': return
    r = subprocess.run(['node', '-e', "import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook({ family: 'fable_review_globex_thirds_20261112', dataWindow: '2023-04..2025-05-16 explore + 2026-06-15..11-12 replication', kind: 'EXPLORE', tests: 6, label: 'A53 Globex liquidity pull by window and session speed state (T46a-f)', script: 'scripts/fable_review_20261112/globex_thirds.py', prereg: 'docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md#A53', claimSlug: 'fable_globex_thirds_20261112', ref: 'globex_thirds_20261112_run1' }); console.log('look logged: ' + id); process.exit(0); })"], cwd=ROOT, capture_output=True, text=True)
    print(r.stdout.strip().split('\n')[-1] if r.returncode == 0 else 'LOOK LOG FAILED: ' + r.stderr[-300:])
    if r.returncode != 0: return
    D.to_csv(os.path.join(OUT, 'globex_thirds_events.csv'), index=False); E, G = D[D.corpus == 'EXPLORE'], D[D.corpus == 'G2026']; mid = sorted(E.date.unique())[E.date.nunique() // 2]; res = []
    for w in ('ASIA', 'LONDON', 'PRE'):
        for fast in (False, True):
            X = E[(E.win == w) & ((E.state == 'FAST') if fast else True)]; Y = G[(G.win == w) & ((G.state == 'FAST') if fast else True)]
            m = boot_diff(X.date.values, X.net.values, X.date.values, 0 * X.net.values); best = X.groupby('date').net.sum().sort_values(ascending=False).index[:5]
            res.append((f"{w}{' FAST' if fast else ''}", X, Y, m, float(np.mean(m <= 0)), [X[X.date < mid].net.mean(), X[X.date >= mid].net.mean()], X[~X.date.isin(best)].net.mean()))
    order = [0, 2, 4, 1, 3, 5]; adj = holm(np.array([res[i][4] for i in order])); tests = 'abcdef'
    for t, (i, ad) in zip(tests, zip(order, adj)):
        lab, X, Y, m, p, h, nb = res[i]
        print(f"COUNTED T46{t} {lab}: explore {X.net.mean():+.2f} points [90%: {np.percentile(m, 5):+.2f}, {np.percentile(m, 95):+.2f}] (N {len(X)} on {X.date.nunique()} nights, gross {X.net.mean() + 2:+.2f}) p {p:.4f} Holm {ad:.4f} | halves {h[0]:+.2f} / {h[1]:+.2f} | without 5 best nights {nb:+.2f} | MDE {2.12 * m.std():.2f} | 2026 {Y.net.mean():+.2f} (N {len(Y)}) | LEAD {bool(ad < 0.10 and min(h) > 0 and nb > 0 and Y.net.mean() > 0)}")
    print('\nDESCRIPTIVE window x state (explore / 2026, N):')
    for w in ('ASIA', 'LONDON', 'PRE'):
        print(f'  {w}: ' + ' | '.join(f"{s} {E[(E.win == w) & (E.state == s)].net.mean():+.2f} ({int(((E.win == w) & (E.state == s)).sum())}) / {G[(G.win == w) & (G.state == s)].net.mean():+.2f} ({int(((G.win == w) & (G.state == s)).sum())})" for s in ('FAST', 'SLOW')))
    print(f"  all Globex: explore {E.net.mean():+.2f} (N {len(E)}), 2026 {G.net.mean():+.2f} (N {len(G)}); fires per night explore {len(E) / E.date.nunique():.2f}")

if __name__ == '__main__': main()
