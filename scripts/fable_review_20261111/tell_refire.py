"""Prereg amendment A8 (T7): is a repeated same-side tell entry worse than the first of the day? Explore tells only (stored model net). Look 286."""
import numpy as np, pandas as pd
T = pd.read_csv('scratch/unified_exit_lock_20261110/tell_pairs.csv'); assert T.date.max() <= '2025-05-16'
T = T.sort_values(['date', 'end_sec']).reset_index(drop=True); T['k'] = T.groupby(['date', 'dir']).cumcount() + 1
rng = np.random.default_rng(20261111); days = sorted(T.date.unique()); idx = {d: g.index.values for d, g in T.groupby('date')}; v = T.base_net.values; k = T.k.values
obs = v[k == 1].mean() - v[k >= 3].mean(); dr = []
for _ in range(4000):
    ii = np.concatenate([idx[days[j]] for j in rng.integers(0, len(days), len(days))]); a = v[ii][k[ii] == 1]; b = v[ii][k[ii] >= 3]
    if len(a) and len(b): dr.append(a.mean() - b.mean())
dr = np.array(dr)
print(f"T7 first minus third-or-later: {obs:+.2f} USD, 90% day-block [{np.percentile(dr, 5):+.2f}, {np.percentile(dr, 95):+.2f}], one-sided p {np.mean(dr <= 0):.4f}")
for lab, m in (('1st', k == 1), ('2nd', k == 2), ('3rd', k == 3), ('4th+', k >= 4)): print(f"  {lab}: N {m.sum()} mean {v[m].mean():+.2f} sd {v[m].std():.0f} win share {np.mean(v[m] > 0):.2f}")
c = T.groupby(['date', 'dir']).size(); print('  day-sides by number of same-side entries:', c.value_counts().sort_index().to_dict())
big = c[c >= 4].index; m = T.set_index(['date', 'dir']).index.isin(big); print(f"  day-sides with 4 or more same-side entries: {len(big)}; their entries N {m.sum()} mean {v[m].mean():+.2f}; all other entries mean {v[~m].mean():+.2f} (hindsight split, description only)")
from math import comb
for p in (0.18, 0.20, 0.22): print(f"  binomial: P(4 or fewer range breaks in 49 fires | rate {p}) = {sum(comb(49, i) * p**i * (1-p)**(49-i) for i in range(5)):.3f}")
