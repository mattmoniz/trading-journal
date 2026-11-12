"""Prereg amendment A4 (docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md): what entry delay costs on the vacuum's go-with rule.
For each explore RTH vacuum onset (single source: unified_exit_lock.vacuum_onsets), direction x (per-second last price at close + d seconds
minus the model entry, the next bar's open), in points. Positive = we pay more than the model. Descriptive, uncounted. Look 282.
Usage: ulimit -v 4000000; python3 scripts/fable_review_20261111/latency_markout.py"""
import os, sys, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..', '..')
sys.path.insert(0, os.path.join(HERE, '..', 'vacuum_sim'))
import unified_exit_lock as U
PX = os.path.join(ROOT, 'scratch', 'persec_px_20261021'); DELAYS = [0, 1, 2, 3, 4, 6, 9, 12, 15, 20, 25, 33]; ORIGIN = 21600.0   # bar times count from 18:00 ET
_cache = {}
def persec(date):
    if date not in _cache:
        _cache.clear(); fp = os.path.join(PX, date + '.tsv')
        if not os.path.exists(fp): _cache[date] = None
        else:
            a = np.loadtxt(fp, usecols=(0, 5)); _cache[date] = (a[:, 0], a[:, 1])
    return _cache[date]
rows = []; missing = 0
for e in U.vacuum_onsets():
    if e['pop'] != 'V_RTH': continue
    ps = persec(e['date'])
    if ps is None: missing += 1; continue
    sec, last = ps; a, s, ei = e['a'], e['s'], e['ei']; T = float(e['en'][a]) - ORIGIN; entry = float(e['o'][ei])
    slips = []
    for d in DELAYS:
        k = int(np.searchsorted(sec, np.floor(T + d), side='right')) - 1
        slips.append(np.nan if k < 0 else s * (float(last[k]) - entry))
    base, _, _ = U.sim_vac(e['o'], e['h'], e['l'], e['c'], ei, e['last'], s, e['sd'], None)
    k0 = int(np.searchsorted(sec, np.floor(T), side='right')) - 1
    rows.append((e['date'], float(e['dur_win'][-1]), base, abs(float(last[k0]) - float(e['c'][a])) if k0 >= 0 else np.nan, float(e['etr_a'])) + tuple(slips))
R = np.array([r[1:] for r in rows], dtype=float); dates = np.array([r[0] for r in rows]); N = len(R)
dur, base, par, etr = R[:, 0], R[:, 1], R[:, 2], R[:, 3]; S = R[:, 4:]
print(f'explore RTH vacuum onsets with a per-second file: {N} on {len(set(dates))} days (no file: {missing})')
print(f'sanity: |per-second last at the close second minus the bar close| median {np.nanmedian(par):.2f} pt, 90th pct {np.nanpercentile(par, 90):.2f}')
print(f'onset bar duration s: median {np.median(dur):.1f}, terciles {np.percentile(dur, 33.3):.1f} / {np.percentile(dur, 66.7):.1f};  average true range of a bar at onset: median {np.median(etr):.1f} pt')
print(f'model result of these trades (stop 2.5 x range, 30 bars, cost 2 pt): mean {base.mean():+.2f} pt, sd {base.std():.1f}')
ud = sorted(set(dates)); idx = {d: np.where(dates == d)[0] for d in ud}; rng = np.random.default_rng(20261111)
def boot(v, draws=4000):
    m = []
    for _ in range(draws):
        pick = rng.choice(len(ud), len(ud)); ii = np.concatenate([idx[ud[j]] for j in pick]); m.append(np.nanmean(v[ii]))
    return np.percentile(m, 5), np.percentile(m, 95)
print('\ndelay s |  mean slip [90% day-block]  | median | mean abs | 90th pct | share worse than model')
for j, d in enumerate(DELAYS):
    v = S[:, j]; lo, hi = boot(v)
    print(f'{d:7d} | {np.nanmean(v):+6.2f} [{lo:+.2f}, {hi:+.2f}] | {np.nanmedian(v):+6.2f} | {np.nanmean(np.abs(v)):7.2f} | {np.nanpercentile(v, 90):7.2f} | {np.nanmean(v > 0):.2f}')
col = {d: j for j, d in enumerate(DELAYS)}
print('\npaired saving from sending the order on detection (slip now minus slip then, points; positive = saved)')
for now, then in ((9, 3), (9, 4), (12, 3), (12, 4)):
    v = S[:, col[now]] - S[:, col[then]]; lo, hi = boot(v); print(f'  {now} s -> {then} s: mean {np.nanmean(v):+.2f} [{lo:+.2f}, {hi:+.2f}], sd {np.nanstd(v):.2f}, dollars per MNQ trade {2 * np.nanmean(v):+.2f}')
t1, t2 = np.percentile(dur, [33.3, 66.7])
print('\nby onset bar duration tercile (fast tape first): mean slip at 3 s / 9 s / 12 s, mean abs at 9 s, model mean')
for nm, m in (('fast', dur <= t1), ('mid', (dur > t1) & (dur <= t2)), ('slow', dur > t2)):
    print(f'  {nm:4s} N {m.sum():4d}: {np.nanmean(S[m, col[3]]):+.2f} / {np.nanmean(S[m, col[9]]):+.2f} / {np.nanmean(S[m, col[12]]):+.2f}; abs {np.nanmean(np.abs(S[m, col[9]])):.2f}; model {base[m].mean():+.2f}')
print('\nby year: mean slip at 9 s;  N')
for y in ('2023', '2024', '2025'):
    m = np.array([d.startswith(y) for d in dates]); print(f'  {y}: {np.nanmean(S[m, col[9]]):+.2f}; {m.sum()}')
