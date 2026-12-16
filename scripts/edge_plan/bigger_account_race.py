import json, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, '/home/mmoniz/trading-journal/scripts/edge_plan')
import trimmed_book as TB, seat_book_today as SB, seat_book_gap as SG, noise_band_prop as NP, opening_half_hour_prop as PR
S = pd.read_parquet(os.path.join(SB.OUT, 'sessions.parquet')); now = float(json.load(open(os.path.join(SB.OUT, 'result.json')))['now'])
G = SG.gap_points(); G = G[G.day.isin(set(pd.DatetimeIndex(S.day)))].set_index('day')
gap = pd.Series(SB.usd_of(G.pts.to_numpy(float), G.adr.to_numpy(float), now), index=G.index).reindex(pd.DatetimeIndex(S.day)).fillna(0.0).to_numpy()
ser = {k: S[f'{k}_usd_drops'].to_numpy(float) for k in SB.SEATS}; ser['gap'] = gap; on = pd.DatetimeIndex(S.day).isin(G.index)
for k in ('so','oob'): ser[k] = np.where(on, 0.0, ser[k])
fresh = sum(TB.cut(ser[k], TB.FRESH[k]) for k in TB.SEATS)
base = TB.book({**ser, '_on': on}, TB.SEATS)['race_fresh']
noedge = fresh - fresh.mean()
print('fresh book: mean %.2f sd %.0f  (gate: race_fresh %s)' % (fresh.mean(), fresh.std(), base))
def race(x, limit, target, hz=63):
    PR.LIMIT, PR.TARGET = limit, target
    z = NP.race(np.asarray(x, float), hz, np.random.default_rng(NP.SEED)); return z['passed'], z['failed']
rows = [('50K today: target 3000, loss 2000, size x1', 2000, 3000, 1),
        ('same target, loss room 3000, x1', 3000, 3000, 1),
        ('same target, loss room 4500, x1', 4500, 3000, 1),
        ('2x account proportional: 6000 / 4000, size x2', 4000, 6000, 2),
        ('2x target, 1.5x room: 6000 / 3000, size x2', 3000, 6000, 2),
        ('2x target, 1.5x room: 6000 / 3000, size x1', 3000, 6000, 1),
        ('3x target: 9000 / 4500, size x3', 4500, 9000, 3),
        ('3x target: 9000 / 4500, size x2', 4500, 9000, 2)]
for lab, L, T, m in rows:
    p, f = race(fresh * m, L, T); p0, f0 = race(noedge * m, L, T)
    print(f'{lab:48s} pass {p:5.1%} fail {f:5.1%} | no-edge luck pass {p0:5.1%}')
for lab, L, T, m in rows[:1]+rows[3:5]:
    p, f = race(fresh * m, L, T, hz=126); print(f'6 months: {lab:40s} pass {p:5.1%} fail {f:5.1%}')
