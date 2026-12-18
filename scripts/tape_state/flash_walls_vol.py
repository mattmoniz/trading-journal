"""A15 (docs/NQ_FLUSH_WALL_EXPLORE_20261216.md): the wall on the VOLUME CLOCK, as a 250-volume depth chart draws it. Brightness at p = sum over showings at p +- 1 tick of
peak lots x contracts traded (whole contract) during the showing; lookback = showings that started within the last VWIN contracts before the touch; rank among prices within
100 ticks; WALL250 = rank 1 and >= 20x the median lit price. Trade volume from the chart contract's own .scid. Reads the stored flash_lines scans; explore days only.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/tape_state/flash_walls_vol.py check | ROOT"""
import os
import re
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'stat_model'))
import wall_age_map as M  # noqa: E402
import flash_lines as FL  # noqa: E402
from ingest_scid import open_records  # noqa: E402

VWIN = {'NQ': 25_000, 'ES': 60_000}; SPAN = 100; XMED = 20.0
SCIDS = ['/mnt/c/SierraChart-DTC/Data', '/mnt/c/SierraChart/Data']


def scid_for(root, d):
    """The depth file's contract -> its .scid (NQU6 / NQU26 -> NQU26.scid)."""
    f = os.path.basename(M.files_for(root, d) or '')
    m = re.match(rf'^({root})([HMUZ])(\d+)', f)
    if not m: return None
    y = m.group(3)[-1]
    for D in SCIDS:
        p = os.path.join(D, f'{root}{m.group(2)}2{y}.scid')
        if os.path.exists(p): return p
    return None


def sec_volume(path, s_lo, s_hi):
    """Cumulative traded contracts by second (Sierra-epoch seconds s_lo .. s_hi), chunked over the memmap (no full load)."""
    R, _ = open_records(path); t = R['dt']
    a, b = np.searchsorted(t, s_lo * 1_000_000), np.searchsorted(t, (s_hi + 1) * 1_000_000)
    vol = np.zeros(s_hi - s_lo + 1, np.float64)
    for k in range(a, b, 5_000_000):
        ch = R[k:min(k + 5_000_000, b)]; tr = (ch['o'] == 0) & (ch['c'] != 0)
        np.add.at(vol, (ch['dt'][tr] // 1_000_000 - s_lo).astype(np.int64), ch['tv'][tr].astype(np.float64))
    return np.cumsum(vol)


def day_tables(root, d):
    F = pd.read_parquet(os.path.join(FL.OUT, root, f'{d}.flashes.parquet')); F['s0'] = F.t0 // 1_000_000; F['s1'] = F.t1 // 1_000_000
    s_lo, s_hi = int(F.s0.min()) - 7200, int(F.s1.max()) + 10
    cv = sec_volume(scid_for(root, d), s_lo, s_hi)
    F['vol'] = cv[F.s1.values - s_lo] - cv[np.maximum(F.s0.values - s_lo - 1, 0)]
    F['lv'] = F.lots * F.vol
    return F.sort_values('s0'), cv, s_lo


def bright_at(F, cv, s_lo, s, p, vwin):
    """WALL250 measure at second s for price p: (rank, x median lit)."""
    c_now = cv[min(s - s_lo - 1, len(cv) - 1)]; s_start = s_lo + int(np.searchsorted(cv, c_now - vwin))
    s0 = F.s0.values; a, b = np.searchsorted(s0, s_start), np.searchsorted(s0, s)
    x = F.X.values[a:b]; m = np.abs(x - p) <= SPAN + 1
    if not m.any(): return 999, 0.0
    v = np.bincount(x[m] - (p - SPAN - 1), weights=F.lv.values[a:b][m], minlength=2 * SPAN + 3)
    v3 = np.convolve(v, np.ones(3), 'same')[1:-1]; me = v3[SPAN]; lit = v3[v3 > 0]
    return (int((v3 > me).sum()) + 1, me / np.median(lit)) if me > 0 else (999, 0.0)


def bright_overlap(F, cv, s_lo, s, p, vwin):
    """A16: showings OVERLAPPING the last vwin contracts before s, each weighted by peak lots x contracts traded inside the window while it showed."""
    c_now = cv[min(s - s_lo - 1, len(cv) - 1)]; s_start = s_lo + int(np.searchsorted(cv, c_now - vwin))
    s0 = F.s0.values; a, b = np.searchsorted(s0, s_start - 3600), np.searchsorted(s0, s)
    x = F.X.values[a:b]; e = F.s1.values[a:b]; st = s0[a:b]; m = (np.abs(x - p) <= SPAN + 1) & (e >= s_start)
    if not m.any(): return 999, 0.0
    lo = np.maximum(st[m], s_start); hi = np.minimum(e[m], s - 1)
    vol = cv[np.clip(hi - s_lo, 0, len(cv) - 1)] - cv[np.clip(lo - s_lo - 1, 0, len(cv) - 1)]
    w = F.lots.values[a:b][m] * np.maximum(vol, 0)
    v = np.bincount(x[m] - (p - SPAN - 1), weights=w, minlength=2 * SPAN + 3)
    v3 = np.convolve(v, np.ones(3), 'same')[1:-1]; me = v3[SPAN]; lit = v3[v3 > 0]
    return (int((v3 > me).sum()) + 1, me / np.median(lit)) if me > 0 else (999, 0.0)


def check(fn=None, vwin=None):
    """Calibration on the user's 12-16 marks (structure only)."""
    fn = fn or bright_at; vwin = vwin or VWIN['NQ']
    F, cv, s_lo = day_tables('NQ', '2026-12-16')
    for hm, px in (('15:52', 26630), ('15:58', 26629.75), ('16:02', 26450), ('16:05', 26520), ('15:59', 26590), ('15:55', 26598), ('15:51', 26584), ('16:02', 26460), ('16:05', 26507.5)):
        s = int((pd.Timestamp(f'2026-12-16 {hm}', tz='America/New_York').tz_convert('UTC') - M.EPOCH).total_seconds())
        r, x = fn(F, cv, s_lo, s, int(round(px / 0.25)), vwin)
        print(f'  {px} at {hm}: volume-clock rank {r}, {x:.1f}x the median lit price')


def report(root, fn=None, vw=None, tag='250'):
    fn = fn or bright_at; vw = vw or VWIN
    T = pd.read_parquet(os.path.join(FL.OUT, f'{root}_brackets_explore.parquet')); out = []
    for d, g in T.groupby('date'):
        if not scid_for(root, d): continue
        F, cv, s_lo = day_tables(root, d)
        rr = [fn(F, cv, s_lo, int(s), int(p), vw[root]) for s, p in zip(g.sec.values, g.p.values)]
        out.append(g.assign(vrank=[r[0] for r in rr], vx=[r[1] for r in rr]))
    T = pd.concat(out, ignore_index=True); T.to_parquet(os.path.join(FL.OUT, f'{root}_walls{tag}_explore.parquet'))
    T['wall'] = (T.vrank == 1) & (T.vx >= XMED); nd = T.date.nunique()
    print(f'{root} {tag}V volume-clock walls: {nd} days, {len(T)} bow-away entries, walls {int(T.wall.sum())} ({T.wall.sum() / nd:.1f} a day, all approaches); $ {FL.UNIT[root]}')
    cols = (('e_dir300', 'dir300'), ('usd_scalp', 'fixed bracket'), ('usd_fs', 'F-scalp'), ('usd_fst', 'F-structure'), ('usd_fr', 'F-runner'))
    for ab in ('2-4', '1', '5+'):
        L, B = T[T.wall & (T.abin == ab)], T[T.bg & (T.abin == ab)]
        print(f'-- approach {ab}: walls n {len(L)} on {L.date.nunique()} days')
        for c, lab in cols: print(FL._vs2(lab, L, B, c) + f'  win wall {100 * (L[c] > 0).mean():4.1f}%')
    L3 = T[(T.vrank <= 3) & (T.vx >= XMED) & (T.abin == '2-4')]; B0 = T[T.bg & (T.abin == '2-4')]
    if tag == '10': L3 = T[(T.vrank == 1) & (T.vx >= 5) & (T.abin == '2-4')]
    print(f"-- described only: {'rank 1 at >= 5x' if tag == '10' else 'top 3 on the screen, >= 20x'}, approach 2-4: n {len(L3)}")
    for c, lab in cols: print(FL._vs2(lab, L3, B0, c))
    W, B = T[T.wall & (T.abin == '2-4')], T[T.bg & (T.abin == '2-4')]
    for s in ('close', 'rth', 'globex'):
        X, Y = W[W.sess == s], B[B.sess == s]
        print(f'  {s:7s} n {len(X):5d} dir300 {X.e_dir300.mean():+.2f} vs bg {Y.e_dir300.mean():+.2f}  F-scalp ${X.usd_fs.mean():+.2f} vs {Y.usd_fs.mean():+.2f}  F-runner ${X.usd_fr.mean():+.2f}')
    for sg, nm in ((1, 'bid wall -> long'), (-1, 'offer wall -> short')):
        X = W[W.sg == sg]; print(f'  {nm:20s} n {len(X):5d} dir300 {X.e_dir300.mean():+.2f}  F-scalp ${X.usd_fs.mean():+.2f}  F-runner ${X.usd_fr.mean():+.2f}')
    dd = sorted(W.date.unique()); h = dd[len(dd) // 2]
    for nm, X in (('first half', W[W.date < h]), ('second half', W[W.date >= h])):
        print(f'  {nm}: n {len(X)} dir300 {X.e_dir300.mean():+.2f}  F-scalp ${X.usd_fs.mean():+.2f}')
    return T


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[:1] == ['check']: check()
    elif a[:1] == ['check10']: check(bright_overlap, 1000)
    elif a[:1] == ['v10']:
        for r in a[1:]: report(r, bright_overlap, {'NQ': 1000, 'ES': 2400}, '10')
    else:
        for r in a: report(r)
