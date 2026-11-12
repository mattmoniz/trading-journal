"""Prereg amendment A45 of docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md: does the LIQUIDITY PULL (the rule live now) do worse in the afternoon after a big morning? A40's design on the
explore RTH onsets of the live rule (one position per track, so a day is what one MNQ would have done). 1 counted test. Explore only (<= 2025-05-16).
Stages: test | count (days only, no outcome) | run (logs one look first).   Usage: ulimit -v 5500000; ./venv/bin/python3 scripts/fable_review_20261112/vacuum_afternoon.py <stage>"""
import os, sys, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'vacuum_sim'))
SEED = 20261112; DRAWS = 10000; WARM = 20; PCT = 0.70; BURST_S = 900; LAST = '2025-05-16'
OPEN, NOON, CLOSE = 15.5 * 3600, 18 * 3600, 22 * 3600          # 09:30, 12:00, 16:00 as seconds since 18:00 of the previous day (the bars' en clock)
OUT = os.path.join(ROOT, 'scratch', 'fable_review_20261112')


def lin_q(a, p):
    v = np.sort(np.asarray(a, float)); k = (len(v) - 1) * p; lo, hi = int(np.floor(k)), int(np.ceil(k)); return v[lo] + (v[hi] - v[lo]) * (k - lo)

def good_mornings(ms, warm=WARM, pct=PCT):
    """A40's rule (scripts/fable_review_20261112/afternoon_giveback.mjs goodMornings): M > 0 and above the pct quantile (linear) of the previous warm mornings; None in warm-up."""
    return [None if i < warm else bool(ms[i] > 0 and ms[i] > lin_q(ms[i - warm:i], pct)) for i in range(len(ms))]

def classify(losers, burst=BURST_S):
    """A40's classes: losers = [(start_s, pnl)]."""
    gross = -sum(p for _, p in losers)
    if not gross > 0: return None
    if -min(p for _, p in losers) >= gross / 2: return 'ONE_TRADE'
    s = sorted(losers); near = [t for i, t in enumerate(s) if (i > 0 and t[0] - s[i - 1][0] <= burst) or (i < len(s) - 1 and s[i + 1][0] - t[0] <= burst)]
    return 'BURST' if -sum(p for _, p in near) >= gross / 2 else 'DRIP'

def boot_diff(a, b, draws=DRAWS, seed=SEED):
    rng = np.random.default_rng(seed); a, b = np.asarray(a), np.asarray(b)
    return a[rng.integers(0, len(a), (draws, len(a)))].mean(1) - b[rng.integers(0, len(b), (draws, len(b)))].mean(1)

def run_tests():
    ms = [i - 5.0 for i in range(20)] + [100.0, -3.0, 5.0]; g = good_mornings(ms)      # A40's own test vector
    assert g[19] is None and g[20] is True and g[21] is False and g[22] is False, g[19:]
    assert classify([(0, -100), (5000, -20), (9000, -30)]) == 'ONE_TRADE' and classify([(0, -40), (300, -40), (9000, -30)]) == 'BURST' and classify([(0, -40), (3000, -40), (9000, -30)]) == 'DRIP' and classify([(0, 5)]) is None
    print('unit tests: all pass')

def collect(with_outcome):
    import unified_exit_lock as U
    days = {}
    for e in U.vacuum_onsets():
        if e['pop'] != 'V_RTH' or e['date'] > LAST: continue
        en = e['en']; t0, t1 = float(en[e['a']]), float(en[e['last']]); d = days.setdefault(e['date'], dict(morning=[], afternoon=[]))
        net = U.sim_vac(e['o'], e['h'], e['l'], e['c'], e['ei'], e['last'], e['s'], e['sd'], None)[0] if with_outcome else 0.0
        if OPEN <= t0 < NOON and t1 <= NOON: d['morning'].append((t0, net))
        elif NOON <= t0 < CLOSE: d['afternoon'].append((t0, net))
    out = [dict(date=k, M=sum(p for _, p in v['morning']), A=sum(p for _, p in v['afternoon']), nM=len(v['morning']), nA=len(v['afternoon']), aft=v['afternoon']) for k, v in sorted(days.items())]
    return pd.DataFrame(out)

def main():
    st = sys.argv[1] if len(sys.argv) > 1 else 'test'; run_tests()
    if st == 'test': return
    D = collect(st == 'run'); print(f'RTH days {len(D)} (scored after {WARM}: {max(0, len(D) - WARM)}); morning onsets {int(D.nM.sum())}, afternoon onsets {int(D.nA.sum())}')
    if st != 'run': return
    r = subprocess.run(['node', '-e', "import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook({ family: 'vacuum_afternoon_20261112', dataWindow: '2023-04..2025-05-16 explore', kind: 'EXPLORE', tests: 1, label: 'A45 liquidity pull afternoon after a good morning (T35)', script: 'scripts/fable_review_20261112/vacuum_afternoon.py', prereg: 'docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md#A45', claimSlug: 'fable_vacuum_afternoon_20261112', ref: 'vacuum_afternoon_20261112_run1' }); console.log('look logged: ' + id); process.exit(0); })"], cwd=ROOT, capture_output=True, text=True)
    print(r.stdout.strip().split('\n')[-1] if r.returncode == 0 else 'LOOK LOG FAILED: ' + r.stderr[-300:])
    if r.returncode != 0: return
    D['G'] = good_mornings(D.M.tolist()); D.drop(columns='aft').to_csv(os.path.join(OUT, 'vacuum_afternoon_days.csv'), index=False)
    S = D[D.G.notna()]; G, N = S[S.G == True], S[S.G == False]; h = S.date.iloc[len(S) // 2]
    m = boot_diff(G.A.values, N.A.values); p = float(np.mean(m >= 0)); diff = G.A.mean() - N.A.mean()
    half = lambda f: G[f(G)].A.mean() - N[f(N)].A.mean(); h1, h2 = half(lambda x: x.date < h), half(lambda x: x.date >= h)
    nb = G.sort_values('A').iloc[5:].A.mean() - N.A.mean()
    print(f'\nscored days {len(S)}, good mornings {len(G)} | afternoon points/day after a good morning {G.A.mean():+.2f}, other days {N.A.mean():+.2f}')
    print(f'COUNTED T35: difference {diff:+.2f} [90%: {np.percentile(m, 5):+.2f}, {np.percentile(m, 95):+.2f}] one-sided p {p:.4f} | halves {h1:+.2f} / {h2:+.2f} | without the 5 worst good-morning afternoons {nb:+.2f} | MDE {2.12 * m.std():.2f} | LEAD {bool(p < 0.10 and h1 < 0 and h2 < 0 and nb < 0)}')
    pt = lambda X: (X.A.sum() / X.nA.sum()) if X.nA.sum() else float('nan')
    print(f'  per afternoon trade {pt(G):+.2f} vs {pt(N):+.2f} | afternoon trades/day {G.nA.mean():.2f} vs {N.nA.mean():.2f} | morning points/day {G.M.mean():+.2f} vs {N.M.mean():+.2f}')
    print(f'DESCRIPTIVE all scored days: morning {S.M.sum() / S.nM.sum():+.2f} per trade ({int(S.nM.sum())}), afternoon {S.A.sum() / S.nA.sum():+.2f} per trade ({int(S.nA.sum())})')
    for lab, X in (('after a good morning', G), ('other days', N)):
        L = X[X.A < 0]; cls = {'ONE_TRADE': 0, 'BURST': 0, 'DRIP': 0}
        for _, row in L.iterrows():
            c = classify([t for t in row.aft if t[1] < 0]) if any(t[1] < 0 for t in row.aft) else None
            if c: cls[c] += 1
        print(f'  {lab}: losing afternoons {len(L)} of {len(X)}, classes {cls}')

if __name__ == '__main__': main()
