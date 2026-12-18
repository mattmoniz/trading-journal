"""A14 (docs/NQ_FLUSH_WALL_EXPLORE_20261216.md): the WALL = the brightest price on the screen. Brightness at p = sum of peak lots x seconds shown over showings at p +- 1 tick
that started in the prior 30 min; ranked among all prices within 100 ticks. WALL = rank 1 and >= 20x the median lit price. Reads the stored flash_lines scans (flashes + the
A12 brackets table of bow-away entries); explore days only.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/tape_state/flash_walls_bright.py ROOT"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import flash_lines as FL  # noqa: E402

SPAN = 100; LOOK = 1800; XMED = 20.0


def brightness(root):
    T = pd.read_parquet(os.path.join(FL.OUT, f'{root}_brackets_explore.parquet'))
    out = []
    for d, g in T.groupby('date'):
        F = pd.read_parquet(os.path.join(FL.OUT, root, f'{d}.flashes.parquet')); F['s0'] = F.t0 // 1_000_000; F['lv'] = F.lots * ((F.t1 - F.t0) / 1e6 + 0.1)
        F = F.sort_values('s0'); s0 = F.s0.values; X = F.X.values; lv = F.lv.values
        rk = np.zeros(len(g), np.int64); rx = np.zeros(len(g)); br = np.zeros(len(g))
        for n, (s, p) in enumerate(zip(g.sec.values, g.p.values)):
            a, b = np.searchsorted(s0, s - LOOK), np.searchsorted(s0, s)
            x = X[a:b]; m = np.abs(x - p) <= SPAN + 1
            if not m.any(): rk[n] = 999; continue
            v = np.bincount(x[m] - (p - SPAN - 1), weights=lv[a:b][m], minlength=2 * SPAN + 3)
            v3 = np.convolve(v, np.ones(3), 'same')[1:-1]          # prices p-100 .. p+100, each with its +- 1 tick
            me = v3[SPAN]; lit = v3[v3 > 0]
            br[n] = me; rk[n] = int((v3 > me).sum()) + 1 if me > 0 else 999; rx[n] = me / np.median(lit) if me > 0 else 0.0
        out.append(g.assign(bright=br, brank=rk, bx=rx))
    return pd.concat(out, ignore_index=True)


def report(root):
    T = brightness(root); T.to_parquet(os.path.join(FL.OUT, f'{root}_walls_explore.parquet'))
    T['wall'] = (T.brank == 1) & (T.bx >= XMED); T['wall10'] = (T.brank == 1) & (T.bx >= 10) & (T.bx < XMED)
    unit = FL.UNIT[root]; nd = T.date.nunique()
    print(f'{root} A14 walls: {nd} explore days, {len(T)} bow-away entries; walls (rank 1, >= 20x) {int(T.wall.sum())} = {T.wall.sum() / nd:.1f} a day (all approaches); $ {unit}')
    cols = (('e_dir300', 'dir300'), ('usd_scalp', 'fixed bracket'), ('usd_fs', 'F-scalp'), ('usd_fst', 'F-structure'), ('usd_fr', 'F-runner'))
    for ab, nm in (('2-4', 'PRIMARY approach 2-4'), ('1', 'approach 1'), ('5+', 'approach 5+')):
        L, B = T[T.wall & (T.abin == ab)], T[T.bg & (T.abin == ab)]
        print(f'-- {nm}: walls n {len(L)} on {L.date.nunique()} days')
        for c, lab in cols: print(FL._vs2(lab, L, B, c) + f'  win wall {100 * (L[c] > 0).mean():4.1f}%')
    L = T[T.wall10 & (T.abin == '2-4')]; B = T[T.bg & (T.abin == '2-4')]
    print(f'-- rank 1 at 10-20x, approach 2-4: n {len(L)}')
    for c, lab in cols[:3]: print(FL._vs2(lab, L, B, c))
    W = T[T.wall & (T.abin == '2-4')]
    print('-- walls approach 2-4 by session / side')
    for s in ('close', 'rth', 'globex'):
        X = W[W.sess == s]; print(f'  {s:7s} n {len(X):5d} dir300 {X.e_dir300.mean():+.2f}  fixed ${X.usd_scalp.mean():+.2f}  F-scalp ${X.usd_fs.mean():+.2f}  F-runner ${X.usd_fr.mean():+.2f}')
    for sg, nm in ((1, 'bid wall -> long'), (-1, 'offer wall -> short')):
        X = W[W.sg == sg]; print(f'  {nm:20s} n {len(X):5d} dir300 {X.e_dir300.mean():+.2f}  fixed ${X.usd_scalp.mean():+.2f}  F-scalp ${X.usd_fs.mean():+.2f}  F-runner ${X.usd_fr.mean():+.2f}')
    return T


if __name__ == '__main__':
    for r in (sys.argv[1:] or ['NQ']): report(r)
