"""Descriptive add-ons (uncounted) to the 2026-11-11 battery: (1) does the day's or the PREVIOUS day's size of move relate to library P&L, (2) how much per-trade edge the race needs at the real stream's shape, (3) race arithmetic for the post-hoc end-of-day reversal lead. Same inputs as library_selection.py / bar_tests.py."""
import re, numpy as np, pandas as pd
D = 'scratch/fable_review_20261111/'; rng = np.random.default_rng(7)
d = pd.read_csv(D + 'real_rows.csv'); d['resolved_at'] = pd.to_datetime(d.resolved_at, format='mixed'); d = d[d.actual_pnl.notna()]
bars = pd.read_csv(D + 'nq1m_real.csv', parse_dates=['ts']); bars['date'] = bars.ts.dt.date.astype(str); bars['m'] = bars.ts.dt.hour * 60 + bars.ts.dt.minute; r = bars[(bars.m >= 570) & (bars.m < 960)]
g = r.groupby('date').close.agg(['first', 'last', 'max', 'min']); g['chg'] = (g['last'] - g['first']).abs(); g['rng'] = g['max'] - g['min']; g['eff'] = g.chg / g.rng; g['rng_prev'] = g.rng.shift(1); g['rng_rel'] = g.rng / g.rng.rolling(20).median().shift(1); g['rng_rel_prev'] = g.rng_rel.shift(1)
for tag, x in (('ACTIVE+SHADOW RTH', d[d.is_rth == 't']), ('ACTIVE RTH', d[(d.is_rth == 't') & (d.origin_status == 'ACTIVE')])):
    p = x.groupby('trade_date').actual_pnl.agg(['sum', 'size', 'mean']).join(g, how='inner').dropna(subset=['rng_rel_prev'])
    c = lambda a, b: np.corrcoef(p[a].rank(), p[b].rank())[0, 1]
    print(f"{tag}: days {len(p)} | rank corr of day P&L with same-day: |open-to-close| {c('sum','chg'):+.2f}, range {c('sum','rng'):+.2f}, efficiency (|change|/range) {c('sum','eff'):+.2f}, range vs trailing-20 median {c('sum','rng_rel'):+.2f} | with PREVIOUS day's relative range {c('sum','rng_rel_prev'):+.2f} | per-row mean vs efficiency {c('mean','eff'):+.2f}")
    p['q'] = pd.qcut(p.eff, 3, labels=['rotational', 'middle', 'directional']); print('   by same-day efficiency tercile:', p.groupby('q', observed=True)['sum'].agg(['size', 'mean', 'median']).round(0).to_dict('index'))
    p['q2'] = pd.qcut(p.rng_rel_prev, 3, labels=['quiet yesterday', 'middle', 'wide yesterday']); print('   by PREVIOUS-day relative range tercile:', p.groupby('q2', observed=True)['sum'].agg(['size', 'mean', 'median']).round(0).to_dict('index'))

def race(seqs, n=4000, horizon=3000):
    cum = [np.cumsum(s) for s in seqs]; res = np.zeros(3); nd = []
    for _ in range(n):
        bal, best, k = 0.0, 0.0, 0
        while k < horizon:
            i = rng.integers(len(seqs)); floor = best - 2000; k += 1; c = cum[i] + bal
            ht = np.argmax(c >= 3000) if (c >= 3000).any() else 10**9; hf = np.argmax(c <= floor) if (c <= floor).any() else 10**9
            if ht < hf: res[0] += 1; break
            if hf < ht: res[1] += 1; break
            bal = c[-1]; best = max(best, bal)
        else: res[2] += 1
        nd.append(k)
    return res / n, np.median(nd)
a = d[d.origin_status == 'ACTIVE'].sort_values('resolved_at'); base = [x.actual_pnl.values for _, x in a.groupby('trade_date')]; mu = a.actual_pnl.mean(); sd = a.actual_pnl.std()
print(f"\nRace needs (ACTIVE-origin day shapes, sd ${sd:.0f}/row, 13.5 rows/day), pass probability by per-row mean:")
for sh in (0, 2, 4, 6, 8, 12): res, nd = race([s - mu + sh for s in base]); print(f"   mean ${sh:+d}/row ({sh/sd:.3f} sd): pass {res[0]:.3f} (median {nd:.0f} days)")
print('Same, taking only the first N rows of each day (fewer trades per day changes the day shape, not the edge):')
for nmax in (3, 6): res, nd = race([(s - mu + 4)[:nmax] for s in base]); print(f"   first {nmax} rows/day at +$4/row: pass {res[0]:.3f} (median {nd:.0f} days)")
e = pd.read_csv(D + 't1_days.csv').dropna(subset=['med60']); e = e[e.big]; rev = 2 * (-e.s.values - 1.5)
res, nd = race([np.array([v]) for v in rev]); print(f"\nPOST-HOC lead, end-of-day reversal on large-move days (explore): N={len(rev)} net ${rev.mean():+.2f}/trade sd ${rev.std():.0f} hit {np.mean(rev>0):.3f} worst ${rev.min():.0f} | race pass {res[0]:.3f} (median {nd:.0f} trading days of signals)")
print('   halves:', round(rev[:len(rev)//2].mean(), 2), round(rev[len(rev)//2:].mean(), 2), '| top-5 share of sum', round(np.sort(rev)[-5:].sum() / rev.sum(), 2), '| without top 5: mean', round(np.sort(rev)[:-5].mean(), 2))
