"""Prereg amendment A52 of docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md (user 2026-11-12 "Do it"): fire the liquidity pull only on LARGE clock-time thrusts (NQ 10-bar move in minute-sigma units above the
explore 80th percentile), on the fresh window 2026-06-15..2026-11-12 (no sealed session loaded). 2 counted tests T42a (gated rule) and T42b (top fifth minus the rest on the live rule), Holm 0.10.
Stages: test | count (labels and parity, no outcome) | run (logs one look first).   Usage: ulimit -v 5500000; ./venv/bin/python3 scripts/fable_review_20261112/thrust_size_fresh.py <stage>"""
import os, sys, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in ('scripts/vacuum_sim', 'scripts/fable_review_20261111', 'scripts/fable_review_20261112'): sys.path.insert(0, os.path.join(ROOT, p))
from zlookback import boot_diff
from pace_absolute import holm
import es_shared as ESM
FIRST, HI = '2026-06-15', '2026-11-12'; SEALED = ('2025-05-17', '2026-06-14'); OUT = os.path.join(ROOT, 'scratch', 'fable_review_20261112'); LOCK = 30


def explore_cuts():
    """A52-C: frozen from CAUSAL explore nq_z (es_shared.zmove_causal on the explore onsets, no outcome computed): 80th percentile per track and the quintile edges."""
    import unified_exit_lock as U
    NQ = ESM.minute_frame(os.path.join(OUT, 'nq1m_explore_oc.csv')); recs = []
    for e in U.vacuum_onsets():
        a, n0, en = e['a'], e['n0'], e['en']
        if a - 10 < n0: continue
        z = ESM.zmove_causal(NQ, ESM.ts_of(e['date'], en[a - 10]), ESM.ts_of(e['date'], en[a]), e['s'])
        if z is not None: recs.append((e['pop'][2:], float(z)))
    E = pd.DataFrame(recs, columns=['track', 'nq_z'])
    return {t: float(np.quantile(E[E.track == t].nq_z, 0.8)) for t in ('RTH', 'GBX')}, {t: np.quantile(E[E.track == t].nq_z, [0.2, 0.4, 0.6, 0.8]) for t in ('RTH', 'GBX')}

def gate_lock(rows, cut, lock=LOCK):
    """rows of ONE session and track in time order (dicts with a, nz): keep nz > cut, then the live one-position lock (a fire is taken only when a >= the previous taken a + lock)."""
    keep = []; nxt = -1
    for r in rows:
        if r['nz'] is None or not r['nz'] > cut or r['a'] < nxt: continue
        keep.append(r); nxt = r['a'] + lock
    return keep

def run_tests():
    rows = [dict(a=0, nz=3.0), dict(a=10, nz=5.0), dict(a=31, nz=0.1), dict(a=40, nz=4.0), dict(a=69, nz=4.0), dict(a=70, nz=None), dict(a=71, nz=9.0)]
    assert [r['a'] for r in gate_lock(rows, 2.0)] == [0, 40, 71], 'small and missing thrusts do not block; the lock counts from the last taken fire'
    d = np.array(['a', 'b']); c = np.full(2, 2.0); assert np.allclose(boot_diff(d, c, d, 0 * c, draws=10), 2.0)
    assert FIRST > SEALED[1]
    ix = pd.date_range('2026-07-01 10:00', periods=70, freq='min'); G = pd.DataFrame(dict(open=np.arange(70.0), close=np.arange(70.0) + 0.5), index=ix); G['sig'] = 1.0
    t0, t1 = pd.Timestamp('2026-07-01 11:00:10'), pd.Timestamp('2026-07-01 11:03:20')
    assert ESM.zmove_causal(G, t0, t1, 1) == (62.5 - 60.0) and ESM.zmove(G, t0, t1, 1) == (63.5 - 60.0), 'causal ends at the 11:02 minute (complete at 11:03:00 <= t1); the old one used 11:03 (closes at 11:03:59)'
    assert ESM.zmove_causal(G, t0, pd.Timestamp('2026-07-01 11:00:50'), 1) is None, 'a window inside one minute has no complete minute: None'
    G2 = G.copy(); G2.loc[pd.Timestamp('2026-07-01 11:03'), 'close'] = 1e6; assert ESM.zmove_causal(G2, t0, t1, 1) == ESM.zmove_causal(G, t0, t1, 1), 'changing the minute that contains the signal must not change the causal value'
    print('unit tests: all pass')

def collect(with_outcome):
    import depth_sessions as DS, unified_exit_lock as U
    NQ = ESM.minute_frame(os.path.join(OUT, 'nq1m_fresh_oc.csv')); rows = []; skips = {}
    for X in DS.bar_sessions(FIRST, HI, DS.LIVE_SOURCES, first=FIRST):
        d = X['date']; assert d >= FIRST and not (SEALED[0] <= d <= SEALED[1])
        if 'skip' in X: skips[X['skip']] = skips.get(X['skip'], 0) + 1; continue
        P, n0, F, close = X['P'], X['n0'], X['F'], X['close']; locked = {(e['pop'], e['a']) for e in U.session_onsets(d, P, n0, F, close)}
        for e in U.session_onsets(d, P, n0, F, close, apply_lock=False):
            a, en, s = e['a'], e['en'], e['s']; nz = None
            nz_old = None
            if a - 10 >= n0:
                t0, t1 = ESM.ts_of(d, en[a - 10]), ESM.ts_of(d, en[a]); nz = ESM.zmove_causal(NQ, t0, t1, s); nz_old = ESM.zmove(NQ, t0, t1, s)   # A52-C: test on causal, parity on the old one
            r = dict(date=d, track=e['pop'][2:], a=a, s=s, nz=None if nz is None else float(nz), nz_old=None if nz_old is None else float(nz_old), locked=(e['pop'], a) in locked)
            if with_outcome: r['net'] = U.sim_vac(e['o'], e['h'], e['l'], e['c'], e['ei'], e['last'], s, e['sd'], None)[0]
            rows.append(r)
    return pd.DataFrame(rows), skips

def gated(D, cuts):
    out = []
    for (d, t), g in D.sort_values(['date', 'track', 'a']).groupby(['date', 'track'], sort=False):
        out += gate_lock(g.to_dict('records'), cuts[t])
    return pd.DataFrame(out)

def parity(D):
    A = pd.read_csv(os.path.join(OUT, 'nq_only_fade_events.csv'), usecols=['date', 'track', 'a', 'nq_z'])
    M = D[D.locked & D.nz_old.notna()].merge(A, on=['date', 'track', 'a'], how='inner'); bad = (np.abs(M.nz_old - M.nq_z) > 0.01)
    return len(M), int(bad.sum()), float(np.abs(M.nz_old - M.nq_z).max()) if len(M) else float('nan')

def main():
    st = sys.argv[1] if len(sys.argv) > 1 else 'test'; run_tests()
    if st == 'test': return
    cuts, edges = explore_cuts(); D, sk = collect(st == 'run'); L = D[D.locked]
    print(f'frozen explore cutoffs (80th pct CAUSAL nq_z): RTH {cuts["RTH"]:.3f}, GBX {cuts["GBX"]:.3f} | sessions scored {D.date.nunique()} ({D.date.min()}..{D.date.max()}), skipped {sk}')
    n, nb, mx = parity(D); print(f'PARITY with A27 nq_z on shared onsets: {n} compared, {nb} above 0.01 (max diff {mx:.4f})'); assert n > 0 and nb <= 0.01 * n, 'parity failed: stop'
    for t in ('RTH', 'GBX'):
        Lt = L[L.track == t]; G = gated(D[D.track == t], cuts)
        print(f'  {t}: live-rule onsets {len(Lt)} (thrust size known {int(Lt.nz.notna().sum())}, top fifth {int((Lt.nz > cuts[t]).sum())} = {100 * (Lt.nz > cuts[t]).mean():.0f}%) | gated rule trades {len(G)} on {G.date.nunique() if len(G) else 0} days')
    if st != 'run': return
    r = subprocess.run(['node', '-e', "import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook({ family: 'fable_review_thrust_size_fresh_20261112', dataWindow: '2026-06-15..2026-11-12 fresh for the thrust-size family', kind: 'EXPLORE', tests: 2, label: 'A52-C (causal thrust size, run 1 had lookahead) liquidity pull only on large clock-time thrusts, fresh window (T42a, T42b)', script: 'scripts/fable_review_20261112/thrust_size_fresh.py', prereg: 'docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md#A52', claimSlug: 'fable_thrust_size_fresh_20261112', ref: 'thrust_size_fresh_20261112_run2_causal' }); console.log('look logged: ' + id); process.exit(0); })"], cwd=ROOT, capture_output=True, text=True)
    print(r.stdout.strip().split('\n')[-1] if r.returncode == 0 else 'LOOK LOG FAILED: ' + r.stderr[-300:])
    if r.returncode != 0: return
    D.to_csv(os.path.join(OUT, 'thrust_size_fresh_events.csv'), index=False)
    R = L[(L.track == 'RTH') & L.nz.notna()]; G = gated(D[D.track == 'RTH'], cuts); top, rest = R[R.nz > cuts['RTH']], R[R.nz <= cuts['RTH']]; mid = sorted(R.date.unique())[R.date.nunique() // 2]
    ma = boot_diff(G.date.values, G.net.values, G.date.values, 0 * G.net.values); pa = float(np.mean(ma <= 0))
    mb = boot_diff(top.date.values, top.net.values, rest.date.values, rest.net.values); pb = float(np.mean(mb <= 0)); adj = holm(np.array([pa, pb]))
    nb5 = lambda X: X[~X.date.isin(X.groupby('date').net.sum().sort_values(ascending=False).index[:5])].net.mean()
    ha = [G[G.date < mid].net.mean(), G[G.date >= mid].net.mean()]; hb = [top[top.date < mid].net.mean() - rest[rest.date < mid].net.mean(), top[top.date >= mid].net.mean() - rest[rest.date >= mid].net.mean()]
    print(f'\nLIVE RULE on this window, RTH: {R.net.mean():+.2f} per trade (N {len(R)}, {R.date.nunique()} days)')
    print(f'COUNTED T42a GATED RULE RTH (large thrusts only, own lock): {G.net.mean():+.2f} [90%: {np.percentile(ma, 5):+.2f}, {np.percentile(ma, 95):+.2f}] (N {len(G)} on {G.date.nunique()} days, {len(G) / R.date.nunique():.1f}/day) p {pa:.4f} Holm {adj[0]:.4f} | halves {ha[0]:+.2f} / {ha[1]:+.2f} | without 5 best days {nb5(G):+.2f} | MDE {2.12 * ma.std():.2f} | LEAD {bool(adj[0] < 0.10 and min(ha) > 0 and nb5(G) > 0)}')
    print(f'COUNTED T42b TOP FIFTH minus REST (live rule, RTH): {top.net.mean():+.2f} (N {len(top)}) minus {rest.net.mean():+.2f} (N {len(rest)}) = {top.net.mean() - rest.net.mean():+.2f} [90%: {np.percentile(mb, 5):+.2f}, {np.percentile(mb, 95):+.2f}] p {pb:.4f} Holm {adj[1]:.4f} | halves {hb[0]:+.2f} / {hb[1]:+.2f} | without top 5 best days {nb5(top) - rest.net.mean():+.2f} | MDE {2.12 * mb.std():.2f} | LEAD {bool(adj[1] < 0.10 and min(hb) > 0 and nb5(top) - rest.net.mean() > 0)}')
    for t in ('RTH', 'GBX'):
        X = L[(L.track == t) & L.nz.notna()].copy(); X['q'] = np.searchsorted(edges[t], X.nz.values) + 1
        print(f'\nDESCRIPTIVE {t} by explore-edge quintile (1 smallest): ' + ', '.join(f"Q{k} {X[X.q == k].net.mean():+.2f} ({int((X.q == k).sum())})" for k in range(1, 6)))
        Gt = gated(D[D.track == t], cuts); print(f'  gated {t}: {Gt.net.mean():+.2f} (N {len(Gt)}) vs live rule {X.net.mean():+.2f} | by month gated / live: ' + ', '.join(f"{mo} {Gt[Gt.date.str[:7] == mo].net.mean():+.1f} ({int((Gt.date.str[:7] == mo).sum())}) / {X[X.date.str[:7] == mo].net.mean():+.1f}" for mo in sorted(set(X.date.str[:7]))))

if __name__ == '__main__': main()
