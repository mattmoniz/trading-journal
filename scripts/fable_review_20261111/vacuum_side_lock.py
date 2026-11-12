"""T12 (prereg amendment A14, look 292): liquidity pull (live 500V ROC10 expansion rule) RTH fires after 10:30 ET, WITH vs COUNTER to the day's structure side
(signal close beyond the initial-balance extreme AND on the same side of session VWAP). Source: Argon fix 3 relayed by the user 2026-11-11.
Events and H30 results come from the shared onset loop and simulator (hr-022). EXPLORE only, no sealed data."""
import sys, os, numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..', '..'); sys.path.insert(0, os.path.join(HERE, '..', 'vacuum_sim'))
import unified_exit_lock as U
D = os.path.join(ROOT, 'scratch', 'fable_review_20261111'); rng = np.random.default_rng(2026111112); NB = 10000
from period_structure import OPEN, IB_END, side_ctx, classify   # moved to the shared module in S0a (2026-11-11), unchanged

def unit_tests():
    en = np.array([55700, 55810, 56000, 57000, 59000, 59300, 59390, 59500, 60000.]); h = np.array([99, 12, 14, 13, 15, 14, 13, 16, 17.]); l = np.array([1, 10, 11, 9, 12, 12, 11, 13, 15.]); c = np.array([50, 11, 13, 10, 14, 13, 12, 15, 16.])
    r = side_ctx(en, h, l, c, 8); assert r is not None and r[0] == 15 and r[1] == 9, r     # bar 0 ends before the open, bar 1 straddles the open (starts 55700): both excluded; IB = bars 2..6
    assert abs(r[2] - np.mean((h[2:9] + l[2:9] + c[2:9]) / 3)) < 1e-9
    assert side_ctx(en, h, l, c, 6) is None                                                 # signal bar inside the IB hour
    assert classify(16, 15, 9, 13) == 'ABOVE' and classify(8, 15, 9, 13) == 'BELOW' and classify(16, 15, 9, 17) == 'MIDDLE' and classify(12, 15, 9, 11) == 'MIDDLE'
    en2 = np.r_[en, en]; h2 = np.r_[h + 500, h]; l2 = np.r_[l - 500, l]; c2 = np.r_[c + 300, c]; r2 = side_ctx(en2, h2, l2, c2, 9 + 8, 9)      # a previous session with far-away prices in front must change nothing
    assert r2 is not None and r2[0] == 15 and r2[1] == 9 and abs(r2[2] - r[2]) < 1e-9, r2
    r3 = side_ctx(en2, h2, l2, c2, 9 + 8, 0); assert r3[0] != 15                                                                                  # and without n0 the previous session leaks in (the bug of the first run)
    print('unit tests: 6 of 6 pass')
unit_tests()

rows = []
for o in U.vacuum_onsets():
    if o['pop'] != 'V_RTH': continue
    a = o['a']; r = side_ctx(o['en'], o['h'], o['l'], o['c'], a, o['n0'])
    if r is None: continue
    ibh, ibl, vw = r; px = float(o['c'][a]); net, _, _ = U.sim_vac(o['o'], o['h'], o['l'], o['c'], o['ei'], o['last'], o['s'], o['sd'], None)
    rows.append(dict(date=o['date'], s=o['s'], net=net, zone=classify(px, ibh, ibl, vw), v=1 if px > vw else -1, ib=1 if px > ibh else -1 if px < ibl else 0, hhmm=int(o['en'][a] // 60)))
T = pd.DataFrame(rows).sort_values(['date', 'hhmm']).reset_index(drop=True); T.to_csv(os.path.join(D, 't12_events.csv'), index=False)
z = np.where(T.zone == 'ABOVE', 1, np.where(T.zone == 'BELOW', -1, 0)); s = T.s.values; net = T.net.values
cls = np.where(z == 0, 'MIDDLE', np.where(z == s, 'WITH', 'COUNTER')); T['cls'] = cls; nd = T.date.nunique()
print(f"RTH fires after 10:30 on explore: N {len(T)} on {nd} days | all net {net.mean():+.2f} pt | zone counts {T.zone.value_counts().to_dict()}")
for k in ('WITH', 'COUNTER', 'MIDDLE'):
    m = cls == k; print(f"   {k}: N {m.sum()} ({m.mean():.1%}) net {net[m].mean():+.2f} median {np.median(net[m]):+.2f} win share {np.mean(net[m] > 0):.3f} sd {net[m].std():.1f} | long N {(m & (s == 1)).sum()} net {net[m & (s == 1)].mean():+.2f} | short N {(m & (s == -1)).sum()} net {net[m & (s == -1)].mean():+.2f}")
print(f"   Argon's exact veto, short while ABOVE the IB high and VWAP: N {((z == 1) & (s == -1)).sum()} net {net[(z == 1) & (s == -1)].mean():+.2f} | mirror, long while BELOW: N {((z == -1) & (s == 1)).sum()} net {net[(z == -1) & (s == 1)].mean():+.2f}")
ud = T.date.unique(); idx = {d: np.where(T.date.values == d)[0] for d in ud}; hh = T.date.values <= np.sort(ud)[len(ud) // 2 - 1]; allidx = np.arange(len(T))
def boot(f):
    out = np.empty(NB)
    for k in range(NB): out[k] = f(np.concatenate([idx[d] for d in rng.choice(ud, len(ud))]))
    return out
tests = (('(1) WITH minus COUNTER > 0', lambda ii: net[ii][cls[ii] == 'WITH'].mean() - net[ii][cls[ii] == 'COUNTER'].mean()),
         ('(2) kept fires minus vetoed COUNTER fires > 0', lambda ii: net[ii][cls[ii] != 'COUNTER'].mean() - net[ii][cls[ii] == 'COUNTER'].mean()))
res = []
for lab, f in tests:
    obs = f(allidx); bs = boot(f); p = float(np.mean(bs <= 0)); h1, h2 = f(allidx[hh]), f(allidx[~hh])
    print(f"TEST {lab}: {obs:+.2f} pt, 90% day-block [{np.percentile(bs, 5):+.2f}, {np.percentile(bs, 95):+.2f}], p {p:.4f} | halves {h1:+.2f} / {h2:+.2f} | boot se {bs.std():.2f} (MDE ~{2.12 * bs.std():.2f})"); res.append((p, lab, obs, h1, h2))
res.sort(); adj = 0
for i, (p, lab, obs, h1, h2) in enumerate(res):
    adj = max(adj, min(1, p * (2 - i))); print(f"   Holm: {lab}: p {p:.4f} adjusted {adj:.4f} same-sign halves {np.sign(h1) == np.sign(h2)} -> {'LEAD' if adj < .10 and np.sign(h1) == np.sign(h2) else 'NOT SHOWN'}")
live = net.sum() / nd; kept = net[cls != 'COUNTER'].sum() / nd
print(f"DESCRIPTIVE track, points per day (locked live population, lock not re-run after a veto): live {live:+.2f} | COUNTER vetoed {kept:+.2f} | trades removed per day {np.mean(cls == 'COUNTER') * len(T) / nd:.2f}")
T['yr'] = T.date.str[:4]; print('   by year (WITH / COUNTER / MIDDLE net, N):', {y: [(round(g.net[g.cls == k].mean(), 2), int((g.cls == k).sum())) for k in ('WITH', 'COUNTER', 'MIDDLE')] for y, g in T.groupby('yr')})
v = T.v.values; ib = T.ib.values
print(f"   VWAP only: with side N {(v == s).sum()} net {net[v == s].mean():+.2f} | counter N {(v != s).sum()} net {net[v != s].mean():+.2f}")
print(f"   IB only: with (beyond the IB extreme, same side) N {((ib != 0) & (ib == s)).sum()} net {net[(ib != 0) & (ib == s)].mean():+.2f} | counter N {((ib != 0) & (ib == -s)).sum()} net {net[(ib != 0) & (ib == -s)].mean():+.2f} | inside the IB N {(ib == 0).sum()} net {net[ib == 0].mean():+.2f}")
for lab, m in (('10:30-12:00', T.hhmm < 1080), ('12:00-14:00', (T.hhmm >= 1080) & (T.hhmm < 1200)), ('14:00-close', T.hhmm >= 1200)):
    m = m.values; print(f"   {lab}: WITH {net[m & (cls == 'WITH')].mean():+.2f} (N {(m & (cls == 'WITH')).sum()}) COUNTER {net[m & (cls == 'COUNTER')].mean():+.2f} (N {(m & (cls == 'COUNTER')).sum()}) MIDDLE {net[m & (cls == 'MIDDLE')].mean():+.2f} (N {(m & (cls == 'MIDDLE')).sum()})")
