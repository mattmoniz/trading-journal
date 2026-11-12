"""Prereg amendment A6 (T5, T6): model result of the vacuum (points) and the tell (dollars) for signals 09:35-11:00 ET versus 11:00-15:50,
explore only, day-block bootstrap of the difference. Look 284.  Usage: ulimit -v 4000000; python3 scripts/fable_review_20261111/time_split.py"""
import os, sys, numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..', '..'); sys.path.insert(0, os.path.join(HERE, '..', 'vacuum_sim'))
import unified_exit_lock as U
ORIGIN = 21600.0; A0, A1, B1 = 9 * 3600 + 35 * 60, 11 * 3600, 15 * 3600 + 50 * 60
def split(dates, sod, val, unit, seed=20261111):
    dates = np.asarray(dates); sod = np.asarray(sod, float); val = np.asarray(val, float)
    e = (sod >= A0) & (sod < A1); l = (sod >= A1) & (sod <= B1); ud = sorted(set(dates)); idx = {d: np.where(dates == d)[0] for d in ud}; rng = np.random.default_rng(seed); dr = []
    for _ in range(4000):
        ii = np.concatenate([idx[ud[j]] for j in rng.choice(len(ud), len(ud))]); ee, ll = e[ii], l[ii]
        if ee.sum() and ll.sum(): dr.append(val[ii][ee].mean() - val[ii][ll].mean())
    dr = np.array(dr); obs = val[e].mean() - val[l].mean()
    def ci(m):
        b = [val[np.concatenate([idx[ud[j]] for j in rng.choice(len(ud), len(ud))])] for _ in range(0)]; return None
    se = lambda m: val[m].std() / np.sqrt(m.sum())
    print(f'  early N {e.sum()} mean {val[e].mean():+.2f} {unit} (naive se {se(e):.2f}) | late N {l.sum()} mean {val[l].mean():+.2f} (naive se {se(l):.2f})')
    print(f'  early minus late {obs:+.2f} {unit}, 90% day-block [{np.percentile(dr, 5):+.2f}, {np.percentile(dr, 95):+.2f}], one-sided p {np.mean(dr <= 0):.4f}')
    for y in ('2023', '2024', '2025'):
        m = np.array([d.startswith(y) for d in dates]); print(f'    {y}: early {val[m & e].mean():+.2f} (N {(m & e).sum()}) late {val[m & l].mean():+.2f} (N {(m & l).sum()})')
rows = []
for o in U.vacuum_onsets():
    if o['pop'] != 'V_RTH': continue
    base, _, _ = U.sim_vac(o['o'], o['h'], o['l'], o['c'], o['ei'], o['last'], o['s'], o['sd'], None); rows.append((o['date'], float(o['en'][o['a']]) - ORIGIN, base))
print('T5 vacuum, explore RTH onsets, model net points (cost 2 pt)'); split([r[0] for r in rows], [r[1] for r in rows], [r[2] for r in rows], 'pt')
T = pd.read_csv(os.path.join(ROOT, 'scratch', 'unified_exit_lock_20261110', 'tell_pairs.csv'))
print('T6 tell, explore entries, stored model net dollars'); split(T.date.values, T.end_sec.values - ORIGIN, T.base_net.values, 'USD')
