"""Prereg amendment A37: when a liquidity pull trade shoots off fast in its first 4 bars (above the rolling 80th percentile of the previous 200 fires), hold it
45 bars (30 x 1.5, the existing WIDER_TARGET_MULT) instead of 30. Explore, locked RTH fires, shared onsets and sim_vac. 1 counted test.
Stages: test | count | run.   Usage: ulimit -v 5500000; ./venv/bin/python3 scripts/fable_review_20261112/fast_start_hold.py <stage>"""
import os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'vacuum_sim'))
SEED = 20261112; DRAWS = 10000; EARLY = 4; Q = 0.80; WIN = 200; HOLD, EXT = 30, 45


def mfe_early(o, h, l, ei, s, etr_a, k=EARLY):
    """Best favourable excursion over bars ei .. ei+k-1 from the entry open, in ETR units."""
    entry = float(o[ei]); seg = slice(ei, ei + k)
    return (float(np.max(h[seg])) - entry) / etr_a if s == 1 else (entry - float(np.min(l[seg]))) / etr_a

def run_tests():
    o = np.array([100, 100, 101, 103, 102, 104.0]); h = o + 1; l = o - 1
    assert abs(mfe_early(o, h, l, 1, 1, 2.0) - 2.0) < 1e-12 and abs(mfe_early(o, h, l, 1, -1, 2.0) - 0.5) < 1e-12
    print('unit tests: all pass')

def collect(with_outcome):
    import unified_exit_lock as U
    rows = []
    for e in U.vacuum_onsets():
        if e['pop'] != 'V_RTH' or e['ei'] + EARLY - 1 > e['last']: continue
        o, h, l, c = e['o'], e['h'], e['l'], e['c']; r = dict(date=e['date'], mfe4=mfe_early(o, h, l, e['ei'], e['s'], e['etr_a']))
        if with_outcome:
            r['live'] = U.sim_vac(o, h, l, c, e['ei'], e['last'], e['s'], e['sd'], None)[0]
            r['ext'] = U.sim_vac(o, h, l, c, e['ei'], min(e['a'] + EXT, e['flat']), e['s'], e['sd'], None)[0]
        rows.append(r)
    D = pd.DataFrame(rows); hist = D.mfe4.values; fast = np.zeros(len(D), bool)
    for i in range(WIN, len(D)): fast[i] = hist[i] > np.quantile(hist[i - WIN:i], Q)
    D['fast'] = fast; D['scored'] = np.arange(len(D)) >= WIN; return D

def boot(df, v):
    ud = np.array(sorted(df.date.unique())); k = np.searchsorted(ud, df.date.values); s = np.bincount(k, weights=v, minlength=len(ud)); n = np.bincount(k, minlength=len(ud)).astype(float)
    pick = np.random.default_rng(SEED).integers(0, len(ud), (DRAWS, len(ud))); return s[pick].sum(1) / n[pick].sum(1)

def main():
    st = sys.argv[1] if len(sys.argv) > 1 else 'test'; run_tests()
    if st == 'test': return
    D = collect(st == 'run'); S = D[D.scored]; F = S[S.fast]
    print(f'RTH fires {len(D)} (scored after {WIN}: {len(S)}); FAST {len(F)} on {F.date.nunique()} days')
    if st != 'run': return
    D.to_csv(os.path.join(ROOT, 'scratch', 'fable_review_20261112', 'fast_start_hold_events.csv'), index=False)
    v = (F.ext - F.live).values; m = boot(F, v); ud = sorted(F.date.unique()); h1 = F.date.values < ud[len(ud) // 2]
    best = pd.Series(v).groupby(F.date.values).sum().sort_values(ascending=False).index[:5]; nb = v[~F.date.isin(best).values].mean(); p = float(np.mean(m <= 0))
    print(f'\nCOUNTED T28 (FAST fires, hold 45 minus hold 30, points): {v.mean():+.2f} [{np.percentile(m, 5):+.2f}, {np.percentile(m, 95):+.2f}] p {p:.4f} | halves {v[h1].mean():+.2f} / {v[~h1].mean():+.2f} | without 5 best days {nb:+.2f} | MDE {2.12 * m.std():.2f}')
    print(f'LEAD by the A37 rule: {bool(p < 0.10 and v[h1].mean() > 0 and v[~h1].mean() > 0 and nb > 0)}')
    N = S[~S.fast]; print(f'\nDESCRIPTIVE: FAST fires live {F.live.mean():+.2f} vs the rest {N.live.mean():+.2f} points; the same extension on the rest (placebo) {(N.ext - N.live).mean():+.2f}')

if __name__ == '__main__': main()
