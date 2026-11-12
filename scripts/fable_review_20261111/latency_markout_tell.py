"""Prereg amendment A5: entry-delay markout for the 1,760 stored explore tell entries. direction x (per-second last price at the signal
bar's close + d seconds minus the last price at the close second), in points and as a fraction of the trade's planned risk.
Positive = we pay more than the model. Descriptive, uncounted. Look 283.  Usage: python3 scripts/fable_review_20261111/latency_markout_tell.py"""
import os, numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..', '..')
PX = os.path.join(ROOT, 'scratch', 'persec_px_20261021'); DELAYS = [1, 2, 3, 4, 6, 9, 12, 15, 20, 25, 33]; ORIGIN = 21600.0
T = pd.read_csv(os.path.join(ROOT, 'scratch', 'unified_exit_lock_20261110', 'tell_pairs.csv')); assert T.date.max() <= '2025-05-16'
rows = []; missing = 0
for date, g in T.groupby('date'):
    fp = os.path.join(PX, date + '.tsv')
    if not os.path.exists(fp): missing += len(g); continue
    a = np.loadtxt(fp, usecols=(0, 5)); sec, last = a[:, 0], a[:, 1]
    for _, t in g.iterrows():
        t0 = float(t.end_sec) - ORIGIN; k0 = int(np.searchsorted(sec, np.floor(t0), side='right')) - 1
        if k0 < 0: continue
        ref = float(last[k0]); sl = [int(t.dir) * (float(last[int(np.searchsorted(sec, np.floor(t0 + d), side='right')) - 1]) - ref) for d in DELAYS]
        rows.append([date, float(t.risk_pts), float(t.base_net), float(t.adr20)] + sl)
D = pd.DataFrame(rows, columns=['date', 'risk', 'base', 'adr'] + [f's{d}' for d in DELAYS]); N = len(D)
print(f'explore tell entries with a per-second file: {N} on {D.date.nunique()} days (no file: {missing})')
print(f'planned risk pt: median {D.risk.median():.1f}; model net per trade (stored, dollars): mean {D.base.mean():+.2f}, sd {D.base.std():.1f}')
ud = sorted(D.date.unique()); idx = {d: np.where(D.date.values == d)[0] for d in ud}; rng = np.random.default_rng(20261111)
def boot(v, draws=4000):
    m = []
    for _ in range(draws):
        pick = rng.choice(len(ud), len(ud)); ii = np.concatenate([idx[ud[j]] for j in pick]); m.append(np.nanmean(v[ii]))
    return np.percentile(m, 5), np.percentile(m, 95)
print('\ndelay s |  mean slip [90% day-block]  | median | mean abs | 90th pct | 99th pct | mean abs as share of planned risk | share of entries slipping more than half the risk')
for d in DELAYS:
    v = D[f's{d}'].values; lo, hi = boot(v); fr = np.abs(v) / D.risk.values
    print(f'{d:7d} | {v.mean():+6.2f} [{lo:+.2f}, {hi:+.2f}] | {np.median(v):+6.2f} | {np.abs(v).mean():7.2f} | {np.percentile(v, 90):7.2f} | {np.percentile(v, 99):7.2f} | {fr.mean():.3f} | {(v / D.risk.values > 0.5).mean():.4f}')
print('\npaired saving (slip now minus slip then, points; positive = saved)')
for now, then in ((12, 3), (12, 4), (20, 4)):
    v = (D[f's{now}'] - D[f's{then}']).values; lo, hi = boot(v); print(f'  {now} s -> {then} s: mean {v.mean():+.2f} [{lo:+.2f}, {hi:+.2f}], sd {v.std():.2f}, dollars per MNQ trade {2 * v.mean():+.2f}')
q1, q2 = D.adr.quantile([1 / 3, 2 / 3])
print('\nby the day\'s 20-session range tercile (quiet first): mean slip at 12 s, mean abs at 12 s, 99th pct at 12 s, N')
for nm, m in (('quiet', D.adr <= q1), ('mid', (D.adr > q1) & (D.adr <= q2)), ('wide', D.adr > q2)):
    v = D.loc[m, 's12'].values; print(f'  {nm:5s}: {v.mean():+.2f}, {np.abs(v).mean():.2f}, {np.percentile(v, 99):.2f}, {m.sum()}')
v = D['s12'].values; print(f'\nworst 5 slips at 12 s (points): {np.sort(v)[-5:][::-1].round(2).tolist()};  largest ever at 25 s: {D["s25"].max():.2f}')
