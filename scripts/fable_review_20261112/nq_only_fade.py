"""Prereg amendment A27 (docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md): fade liquidity pull thrusts that ES did not join, on the window 2026-06-15..2026-10-09
(fresh for this idea). Labels by the A24 rule with the same functions (es_shared), trade = the flipped side of the live rule (sim_vac with -s). 2 counted tests, Holm 0.10.
Stages: test | count (labels only, no outcome) | run (one look, family fable_review_nq_only_fade_20261112).
Usage: ulimit -v 5500000; ./venv/bin/python3 scripts/fable_review_20261112/nq_only_fade.py <stage>"""
import os, sys, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'vacuum_sim')); sys.path.insert(0, HERE)
import es_shared as ESM
OUT = os.path.join(ROOT, 'scratch', 'fable_review_20261112'); SEED = 20261112; DRAWS = 10000; LOW_CUT = 1.4785; FORWARD = '2026-10-12'


def collect(with_outcome):
    import depth_sessions as DS, unified_exit_lock as U
    ES = ESM.minute_frame(os.path.join(OUT, 'es1m_front_depthwin.csv')); NQ = ESM.minute_frame(os.path.join(OUT, 'nq1m_depthwin_oc.csv'))
    recs = []; drop = dict(window=0, missing=0); used = 0; skipped = []
    for X in DS.bar_sessions(DS.LO, DS.HI, DS.SOURCES):
        d = X['date']; assert d < FORWARD, d
        if 'skip' in X: skipped.append((d, X['skip'])); continue
        used += 1; P, n0, F, close = X['P'], X['n0'], X['F'], X['close']
        for e in U.session_onsets(d, P, n0, F, close):
            a, en, s = e['a'], e['en'], e['s']
            if a - 10 < n0: drop['window'] += 1; continue
            t0, t1 = ESM.ts_of(d, en[a - 10]), ESM.ts_of(d, en[a]); ez, nz = ESM.zmove(ES, t0, t1, s), ESM.zmove(NQ, t0, t1, s)
            if ez is None or nz is None: drop['missing'] += 1; continue
            r = dict(date=d, track=e['pop'][2:], a=a, s=s, es_z=ez, nq_z=nz, lab=ESM.label(ez, nz))
            if with_outcome:
                o, h, l, c = e['o'], e['h'], e['l'], e['c']
                r['live'] = U.sim_vac(o, h, l, c, e['ei'], e['last'], s, e['sd'], None)[0]; r['fade'] = U.sim_vac(o, h, l, c, e['ei'], e['last'], -s, e['sd'], None)[0]
            recs.append(r)
    return pd.DataFrame(recs), drop, used, skipped

def boot(x, v):
    ud = np.array(sorted(x.date.unique())); k = np.searchsorted(ud, x.date.values); s = np.bincount(k, weights=v, minlength=len(ud)); n = np.bincount(k, minlength=len(ud)).astype(float)
    pick = np.random.default_rng(SEED).integers(0, len(ud), (DRAWS, len(ud))); return s[pick].sum(1) / n[pick].sum(1)

def line(x, tag):
    v = x.fade.values; m = boot(x, v); ud = sorted(x.date.unique()); h1 = x.date.values < ud[len(ud) // 2]
    best = x.groupby('date').fade.sum().sort_values(ascending=False).index[:5]; nb = x[~x.date.isin(best)].fade.mean()
    p = float(np.mean(m <= 0))
    print(f'  {tag:40s} N {len(x):4d} days {x.date.nunique():3d} | fade {v.mean():+6.2f} pt [{np.percentile(m, 5):+.2f}, {np.percentile(m, 95):+.2f}] p {p:.4f} | halves {v[h1].mean():+.2f} / {v[~h1].mean():+.2f} | without 5 best days {nb:+.2f} | MDE {2.12 * m.std():.2f} | live side {x.live.mean():+.2f}')
    return p, (v[h1].mean(), v[~h1].mean()), nb

def count(D, drop, used, skipped):
    print(f'sessions used {used}; skipped {len(skipped)}; onsets labelled {len(D)}; dropped window {drop["window"]}, missing minute / sigma / roll day {drop["missing"]}')
    for tr in ('RTH', 'GBX'):
        x = D[D.track == tr]; print(f'  {tr}: NQ_ONLY {int((x.lab == "NQ_ONLY").sum())} on {x[x.lab == "NQ_ONLY"].date.nunique()} days | NQ_ONLY with NQ_z <= {LOW_CUT}: {int(((x.lab == "NQ_ONLY") & (x.nq_z <= LOW_CUT)).sum())} | SHARED {int((x.lab == "SHARED").sum())}')

def report(D, drop, used, skipped):
    count(D, drop, used, skipped); R = D[D.track == 'RTH']; q = R.lab == 'NQ_ONLY'
    print('\nCOUNTED (RTH, flipped side of the live rule, points per trade):')
    pa, ha, na = line(R[q], 'T19a NQ_ONLY'); pb, hb, nb = line(R[q & (R.nq_z <= LOW_CUT)], f'T19b NQ_ONLY, NQ_z <= {LOW_CUT}')
    ps = np.array([pa, pb]); o = np.argsort(ps); adj = np.empty(2); mx = 0.0
    for r_, i in enumerate(o): mx = max(mx, min(1.0, ps[i] * (2 - r_))); adj[i] = mx
    for nm, a_, h, nb_ in (('T19a', adj[0], ha, na), ('T19b', adj[1], hb, nb)): print(f'  {nm}: Holm p {a_:.4f}; LEAD (Holm < 0.10, both halves > 0, positive without the 5 best days): {bool(a_ < 0.10 and min(h) > 0 and nb_ > 0)}')
    print('\nDESCRIPTIVE:'); line(R[~q], 'SHARED (flipped)')
    explore_cuts = (1.4785, None)
    line(R[q & (R.nq_z > LOW_CUT)], f'NQ_ONLY, NQ_z > {LOW_CUT}')
    G = D[D.track == 'GBX']
    if (G.lab == 'NQ_ONLY').sum() >= 5: line(G[G.lab == 'NQ_ONLY'], 'Globex NQ_ONLY (flipped)')

def run_tests():
    r = subprocess.run([sys.executable, os.path.join(HERE, 'es_shared.py'), 'test'], capture_output=True, text=True); assert r.returncode == 0 and 'all pass' in r.stdout, r.stdout + r.stderr
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'vacuum_sim', 'unified_exit_lock.py'), 'test'], capture_output=True, text=True); assert r.returncode == 0 and 'ALL PASS' in r.stdout, r.stdout[-300:]
    print('unit tests: all pass (es_shared labels + sim_vac / sim_exit_at)')


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else 'test'
    if st == 'test': run_tests()
    elif st == 'count': run_tests(); count(*collect(False))
    elif st == 'run': run_tests(); D, dr, u, sk = collect(True); D.to_csv(os.path.join(OUT, 'nq_only_fade_events.csv'), index=False); report(D, dr, u, sk)
    else: raise SystemExit('stage: test | count | run')
