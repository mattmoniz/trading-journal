"""Prereg amendment A41 of docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md (user 2026-11-12: get the liquidity pull to take better Globex trades): Globex onsets of the live rule
fired at or after 21:00 ET, labelled WITH / AGAINST the 18:00-21:00 order-flow sign (ask minus bid volume, the overnight order-flow trade's own definition). 2 counted tests, Holm 0.10.
Explore only (trade dates <= 2025-05-16). Stages: test | count (labels only, no outcome) | run (logs one look first).
Usage: ulimit -v 5500000; ./venv/bin/python3 scripts/fable_review_20261112/globex_flow_with.py <stage>"""
import os, sys, json, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'vacuum_sim'))
SEED = 20261112; DRAWS = 10000; PERM = 1000; T21 = 10800.0; LAST = '2025-05-16'
FLOW = os.path.join(ROOT, 'scratch', 'ovn_orderflow_20261104', 'days.json'); OUT = os.path.join(ROOT, 'scratch', 'fable_review_20261112')


def flow_signs(days):
    """trade date -> (sign of 18:00-21:00 ask minus bid, |share|); nights with ask = bid or no volume are left out."""
    out = {}
    for d, x in days.items():
        a, b = float(x.get('ask') or 0), float(x.get('bid') or 0)
        if d <= LAST and a + b > 0 and a != b: out[d] = (1 if a > b else -1, abs(a - b) / (a + b))
    return out

def block(en):
    """entry block from seconds since 18:00 (en of the signal bar)."""
    h = (18 + en / 3600.0) % 24
    return '21-24' if 21 <= h < 24 else ('00-03' if h < 3 else ('03-06' if h < 6 else '06-09:25'))

def boot(dates, v, draws=DRAWS, seed=SEED):
    ud = np.array(sorted(set(dates))); k = np.searchsorted(ud, dates); s = np.bincount(k, weights=v, minlength=len(ud)); n = np.bincount(k, minlength=len(ud)).astype(float)
    pick = np.random.default_rng(seed).integers(0, len(ud), (draws, len(ud))); return s[pick].sum(1) / n[pick].sum(1)

def run_tests():
    f = flow_signs({'2024-01-02': {'ask': 10, 'bid': 5}, '2024-01-03': {'ask': 5, 'bid': 5}, '2025-06-01': {'ask': 9, 'bid': 1}, '2024-01-04': {'ask': 1, 'bid': 3}})
    assert f == {'2024-01-02': (1, 5 / 15), '2024-01-04': (-1, 0.5)}, f        # ties dropped, sealed-era date dropped
    assert block(10800) == '21-24' and block(21600) == '00-03' and block(32400) == '03-06' and block(43200) == '06-09:25'
    m = boot(np.array(['a', 'a', 'b']), np.array([1.0, 3.0, 5.0]), draws=2000); assert abs(np.median(m) - 3.0) < 1.01
    print('unit tests: all pass')

def collect(with_outcome):
    import unified_exit_lock as U
    fs = flow_signs(json.load(open(FLOW))); rows = []
    for e in U.vacuum_onsets():
        if e['pop'] != 'V_GBX' or e['date'] > LAST: continue
        en = float(e['en'][e['a']])
        if en < T21 or e['date'] not in fs: continue
        sg, sh = fs[e['date']]; r = dict(date=e['date'], s=e['s'], en=en, block=block(en), flow=sh, with_=bool(e['s'] == sg))
        if with_outcome: r['net'] = U.sim_vac(e['o'], e['h'], e['l'], e['c'], e['ei'], e['last'], e['s'], e['sd'], None)[0]
        rows.append(r)
    return pd.DataFrame(rows), fs

def holm(ps):
    o = np.argsort(ps); adj = np.empty(len(ps)); mx = 0.0
    for r_, i in enumerate(o): mx = max(mx, min(1.0, ps[i] * (len(ps) - r_))); adj[i] = mx
    return adj

def main():
    st = sys.argv[1] if len(sys.argv) > 1 else 'test'; run_tests()
    if st == 'test': return
    D, fs = collect(st == 'run'); W = D[D.with_]; A = D[~D.with_]
    print(f'Globex onsets at/after 21:00 with a flow sign: {len(D)} on {D.date.nunique()} nights (flow nights available {len(fs)}) | WITH {len(W)} on {W.date.nunique()} | AGAINST {len(A)} on {A.date.nunique()}')
    print('  by block (WITH / AGAINST): ' + ', '.join(f"{b} {int((W.block == b).sum())}/{int((A.block == b).sum())}" for b in ['21-24', '00-03', '03-06', '06-09:25']))
    if st != 'run': return
    r = subprocess.run(['node', '-e', "import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook({ family: 'globex_flow_with_20261112', dataWindow: '2023-04..2025-05-16 explore', kind: 'EXPLORE', tests: 2, label: 'A41 Globex liquidity pull WITH vs AGAINST the 18-21 order flow (T32a, T32b)', script: 'scripts/fable_review_20261112/globex_flow_with.py', prereg: 'docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md#A41', claimSlug: 'fable_globex_flow_with_20261112', ref: 'globex_flow_with_20261112_run1' }); console.log('look logged: ' + id); process.exit(0); })"], cwd=ROOT, capture_output=True, text=True)
    print(r.stdout.strip().split('\n')[-1] if r.returncode == 0 else 'LOOK LOG FAILED: ' + r.stderr[-300:])
    if r.returncode != 0: return
    D.to_csv(os.path.join(OUT, 'globex_flow_with_events.csv'), index=False)
    ud = sorted(D.date.unique()); mid = ud[len(ud) // 2]
    mw = boot(W.date.values, W.net.values); pa = float(np.mean(mw <= 0))
    mb = boot(W.date.values, W.net.values) - boot(A.date.values, A.net.values, seed=SEED + 1); pb = float(np.mean(mb <= 0)); adj = holm(np.array([pa, pb]))
    def nb(df, v):  # without the 5 best days by day-sum
        best = pd.Series(v).groupby(df.date.values).sum().sort_values(ascending=False).index[:5]; return v[~df.date.isin(best).values]
    wh = [W[W.date < mid].net.mean(), W[W.date >= mid].net.mean()]; ah = [A[A.date < mid].net.mean(), A[A.date >= mid].net.mean()]
    nbw = nb(W, W.net.values).mean()
    print(f'\nCOUNTED T32a (WITH mean net, points): {W.net.mean():+.2f} [90%: {np.percentile(mw, 5):+.2f}, {np.percentile(mw, 95):+.2f}] p {pa:.4f} Holm {adj[0]:.4f} | halves {wh[0]:+.2f} / {wh[1]:+.2f} | without 5 best days {nbw:+.2f} | MDE {2.12 * mw.std():.2f}')
    print(f'   LEAD {bool(adj[0] < 0.10 and min(wh) > 0 and nbw > 0)}')
    dif = W.net.mean() - A.net.mean(); nbd = nbw - A.net.mean()
    print(f'COUNTED T32b (WITH minus AGAINST, points): {dif:+.2f} [90%: {np.percentile(mb, 5):+.2f}, {np.percentile(mb, 95):+.2f}] p {pb:.4f} Holm {adj[1]:.4f} | halves {wh[0] - ah[0]:+.2f} / {wh[1] - ah[1]:+.2f} | WITH without its 5 best days minus AGAINST {nbd:+.2f} | MDE {2.12 * mb.std():.2f}')
    print(f'   LEAD {bool(adj[1] < 0.10 and min(wh[0] - ah[0], wh[1] - ah[1]) > 0 and nbd > 0)}')
    print(f'\nDESCRIPTIVE: AGAINST mean {A.net.mean():+.2f}; all {D.net.mean():+.2f} points (cost 2.0 included)')
    rng = np.random.default_rng(SEED); nights = sorted(D.date.unique()); sg = np.array([fs[n][0] for n in nights]); perm = []
    for _ in range(PERM):
        mp = dict(zip(nights, rng.permutation(sg))); perm.append(D.net.values[(D.s.values == np.array([mp[d] for d in D.date.values]))].mean())
    print(f'  night-label permutation placebo for the WITH mean: observed {W.net.mean():+.2f}, placebo mean {np.mean(perm):+.2f}, observed above {100 * np.mean(np.array(perm) < W.net.mean()):.1f} percent of shuffles')
    q = pd.qcut(W.flow, 3, labels=['weak', 'mid', 'strong']); print('  WITH by flow strength: ' + ', '.join(f'{k} {g.net.mean():+.2f} (N {len(g)})' for k, g in W.groupby(q, observed=True)))
    for name, col in (('block', 'block'),):
        print(f'  by {name} WITH / AGAINST: ' + ', '.join(f"{b} {W[W[col] == b].net.mean():+.2f} ({int((W[col] == b).sum())}) / {A[A[col] == b].net.mean():+.2f} ({int((A[col] == b).sum())})" for b in ['21-24', '00-03', '03-06', '06-09:25']))
    D['yr'] = D.date.str[:4]; print('  by year WITH / AGAINST: ' + ', '.join(f"{y} {g[g.with_].net.mean():+.2f} ({int(g.with_.sum())}) / {g[~g.with_].net.mean():+.2f} ({int((~g.with_).sum())})" for y, g in D.groupby('yr')))
    print('  WITH long / short: ' + ', '.join(f"{'long' if s == 1 else 'short'} {g.net.mean():+.2f} ({len(g)})" for s, g in W.groupby('s')))

if __name__ == '__main__': main()
