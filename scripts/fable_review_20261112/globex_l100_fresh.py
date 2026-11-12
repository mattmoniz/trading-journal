"""Prereg amendment A50 of docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md (user 2026-11-12 "then the 100v hint you found"): the A47 hint (Globex at a 100-bar z-score lookback) on a window FRESH for
this family, 2026-06-15 to 2026-11-12. Sessions are loaded only from 2026-06-15 (no sealed-window session, not even as a prior). 2 counted tests (Holm 0.10).
Stages: test | count (onsets only, no outcome) | run (logs one look first).   Usage: ulimit -v 5500000; ./venv/bin/python3 scripts/fable_review_20261112/globex_l100_fresh.py <stage>"""
import os, sys, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in ('scripts/vacuum_sim', 'scripts/fable_review_20261111', 'scripts/fable_review_20261112'): sys.path.insert(0, os.path.join(ROOT, p))
from zlookback import boot_diff
from pace_absolute import holm
FIRST, HI = '2026-06-15', '2026-11-12'; SEALED = ('2025-05-17', '2026-06-14'); LS = (50, 100); OUT = os.path.join(ROOT, 'scratch', 'fable_review_20261112')


def run_tests():
    d = np.array(['a', 'b', 'b']); c = np.full(3, 2.0); assert np.allclose(boot_diff(d, c, d, 0 * c, draws=20), 2.0)
    assert not (SEALED[0] <= FIRST <= SEALED[1]) and FIRST > SEALED[1]
    print('unit tests: all pass')

def collect(L, with_outcome):
    import features as Fm, unified_exit_lock as U, depth_sessions as DS
    orig = Fm.sma_sd; Fm.sma_sd = lambda x, w=L: orig(x, w); rows = []; skips = {}
    try:
        for X in DS.bar_sessions(FIRST, HI, DS.LIVE_SOURCES, first=FIRST):
            assert X['date'] >= FIRST and not (SEALED[0] <= X['date'] <= SEALED[1])
            if 'skip' in X: skips[X['skip']] = skips.get(X['skip'], 0) + 1; continue
            for e in U.session_onsets(X['date'], X['P'], X['n0'], X['F'], X['close']):
                r = dict(L=L, date=e['date'], track=e['pop'][2:], s=e['s'])
                if with_outcome: r['net'] = U.sim_vac(e['o'], e['h'], e['l'], e['c'], e['ei'], e['last'], e['s'], e['sd'], None)[0]
                rows.append(r)
    finally: Fm.sma_sd = orig
    return pd.DataFrame(rows), skips

def main():
    st = sys.argv[1] if len(sys.argv) > 1 else 'test'; run_tests()
    if st == 'test': return
    A = {}
    for L in LS:
        A[L], sk = collect(L, st == 'run'); D = A[L]
        print(f'L {L}: sessions scored {D.date.nunique()} ({D.date.min()}..{D.date.max()}), skipped {sk} | Globex {int((D.track == "GBX").sum())} on {D[D.track == "GBX"].date.nunique()} nights, RTH {int((D.track == "RTH").sum())}')
    if st != 'run': return
    r = subprocess.run(['node', '-e', "import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook({ family: 'fable_review_globex_l100_fresh_20261112', dataWindow: '2026-06-15..2026-11-12 fresh for the lookback family', kind: 'EXPLORE', tests: 2, label: 'A50 Globex liquidity pull at a 100-bar z-score lookback, fresh window (T40a-b)', script: 'scripts/fable_review_20261112/globex_l100_fresh.py', prereg: 'docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md#A50', claimSlug: 'fable_globex_l100_fresh_20261112', ref: 'globex_l100_fresh_20261112_run1' }); console.log('look logged: ' + id); process.exit(0); })"], cwd=ROOT, capture_output=True, text=True)
    print(r.stdout.strip().split('\n')[-1] if r.returncode == 0 else 'LOOK LOG FAILED: ' + r.stderr[-300:])
    if r.returncode != 0: return
    pd.concat(A.values()).to_csv(os.path.join(OUT, 'globex_l100_fresh_events.csv'), index=False)
    G = {L: A[L][A[L].track == 'GBX'] for L in LS}; g1, g0 = G[100], G[50]; mid = sorted(g0.date.unique())[g0.date.nunique() // 2]
    ma = boot_diff(g1.date.values, g1.net.values, g1.date.values, 0 * g1.net.values); pa = float(np.mean(ma <= 0))
    mb = boot_diff(g1.date.values, g1.net.values, g0.date.values, g0.net.values); pb = float(np.mean(mb <= 0)); adj = holm(np.array([pa, pb]))
    best = g1.groupby('date').net.sum().sort_values(ascending=False).index[:5]; nb1 = g1[~g1.date.isin(best)].net.mean()
    ha = [g1[g1.date < mid].net.mean(), g1[g1.date >= mid].net.mean()]; hb = [ha[0] - g0[g0.date < mid].net.mean(), ha[1] - g0[g0.date >= mid].net.mean()]
    print(f'\nCOUNTED T40a Globex L 100 mean net: {g1.net.mean():+.2f} [90%: {np.percentile(ma, 5):+.2f}, {np.percentile(ma, 95):+.2f}] (N {len(g1)} on {g1.date.nunique()} nights) p {pa:.4f} Holm {adj[0]:.4f} | halves {ha[0]:+.2f} / {ha[1]:+.2f} | without the 5 best nights {nb1:+.2f} | MDE {2.12 * ma.std():.2f} | LEAD {bool(adj[0] < 0.10 and min(ha) > 0 and nb1 > 0)}')
    print(f'COUNTED T40b Globex L 100 minus L 50: {g1.net.mean() - g0.net.mean():+.2f} [90%: {np.percentile(mb, 5):+.2f}, {np.percentile(mb, 95):+.2f}] (L 50 {g0.net.mean():+.2f}, N {len(g0)}) p {pb:.4f} Holm {adj[1]:.4f} | halves {hb[0]:+.2f} / {hb[1]:+.2f} | without L 100 5 best nights {nb1 - g0.net.mean():+.2f} | MDE {2.12 * mb.std():.2f} | LEAD {bool(adj[1] < 0.10 and min(hb) > 0 and nb1 - g0.net.mean() > 0)}')
    print('\nDESCRIPTIVE: ' + ' | '.join(f"L {L}: Globex {G[L].net.mean():+.2f} gross {G[L].net.mean() + 2:+.2f} ({len(G[L])}, {len(G[L]) / A[L].date.nunique():.2f}/night), RTH {A[L][A[L].track == 'RTH'].net.mean():+.2f} ({int((A[L].track == 'RTH').sum())})" for L in LS))
    print('  Globex by month (L 50 / L 100, N): ' + ', '.join(f"{mo} {G[50][G[50].date.str[:7] == mo].net.mean():+.1f} / {G[100][G[100].date.str[:7] == mo].net.mean():+.1f} ({int((G[100].date.str[:7] == mo).sum())})" for mo in sorted(set(G[100].date.str[:7]))))

if __name__ == '__main__': main()
