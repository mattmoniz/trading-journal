"""Row 620 follow-on (the user's multi-timeframe wall study, 2026-12-16): redraw Sierra's Market Depth Historical Graph from the recorded book.
Step 1 (this file, build): per 10-second slot, the MAX size held at each price within 100 levels of each best (the user's 'Use Last Quantity Instead Of Max' = No:
each bar block = the largest size at that price during the bar). Any bar size (500V from ticks, 5-min, 30-min) is then a max over its slots.
Book replay rules as scripts/tape_state/wall_age_map.py (sampled once a second). No outcome is read here.
  build ROOT [DATES]  -> scratch/tape_state/wall_chart/ROOT/DATE.npz  (slot_t = slot start us, rows = [slot, side 0 bid / 1 ask, price tick, max size])
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/tape_state/wall_chart_grid.py build ROOT [DATES]"""
import os
import struct
import sys

import numpy as np
from numba import njit

sys.path.insert(0, os.path.dirname(__file__))
import wall_age_map as M  # noqa: E402

OUT = os.path.join(M.ROOT, 'scratch', 'tape_state', 'wall_chart'); SLOT_US = 10_000_000; LEV = 100; MAXR = 6_000_000


@njit(cache=True)
def grid(t, cmd, fl, tk, q, B, A, TB, TA, st, mark, cmax, touched, out, slot_t):
    """st = [in_batch, prev_bb, prev_ba, next_sample, cur_slot_us, n_touched, n_out, n_slots, overflow]; mark / cmax shape (2, SIZE); touched rows = (side, level)."""
    for i in range(len(t)):
        c = cmd[i]; ix = tk[i]
        if c == 1:
            st[0] = 1; TB[:] = 0; TA[:] = 0
            continue
        tgtB = TB if st[0] == 1 else B; tgtA = TA if st[0] == 1 else A
        if 0 <= ix < M.SIZE:
            if c == 2 or c == 4: tgtB[ix] = q[i]
            elif c == 3 or c == 5: tgtA[ix] = q[i]
            elif c == 6: tgtB[ix] = 0
            elif c == 7: tgtA[ix] = 0
        if st[0] == 1:
            if fl[i] & 1:
                B[:] = TB; A[:] = TA; st[0] = 0
            continue
        now = t[i]
        if now < st[3]: continue
        st[3] = (now // M.SAMPLE_US + 1) * M.SAMPLE_US
        bb = M._scan_best_bid(B, st[1]); ba = M._scan_best_ask(A, st[2])
        if bb < LEV + 1 or ba < 0 or ba <= bb or ba > M.SIZE - LEV - 2: continue
        st[1] = bb; st[2] = ba
        sl = (now // SLOT_US) * SLOT_US
        if sl != st[4]:
            if st[4] > 0: _flush(st, mark, cmax, touched, out, slot_t)
            st[4] = sl
        for side in range(2):
            for off in range(LEV + 1):
                L = bb - off if side == 0 else ba + off; v = B[L] if side == 0 else A[L]
                if v <= 0: continue
                if mark[side, L] != sl:
                    mark[side, L] = sl; cmax[side, L] = v; k = st[5]
                    if k < len(touched): touched[k, 0] = side; touched[k, 1] = L; st[5] = k + 1
                elif v > cmax[side, L]: cmax[side, L] = v


@njit(cache=True)
def _flush(st, mark, cmax, touched, out, slot_t):
    s = st[7]
    if s < len(slot_t): slot_t[s] = st[4]
    for k in range(st[5]):
        side = touched[k, 0]; L = touched[k, 1]; r = st[6]
        if r < len(out): out[r, 0] = s; out[r, 1] = side; out[r, 2] = L; out[r, 3] = cmax[side, L]; st[6] = r + 1
        else: st[8] = 1
    st[5] = 0; st[7] = s + 1


def build_one(root, date):
    os.makedirs(os.path.join(OUT, root), exist_ok=True); out = os.path.join(OUT, root, f'{date}.npz')
    if os.path.exists(out): return 'cached'
    path = M.files_for(root, date)
    if not path or os.path.getsize(path) < 2e7: return 'missing/small'
    with open(path, 'rb') as f: _m, hs, rs, _v = struct.unpack('<4sIII', f.read(16))
    mm = np.memmap(path, dtype=M.REC, mode='r', offset=hs); sc = M.scale_of(root, path); tick = M.TICK[root]
    px0 = float(np.median(mm['px'][:200_000][mm['px'][:200_000] > 0])) / sc; base = int(round(px0 / tick)) - M.SIZE // 2
    B, A, TB, TA = (np.zeros(M.SIZE, np.int64) for _ in range(4)); st = np.array([0, -1, -1, 0, 0, 0, 0, 0, 0], np.int64)
    mark = np.zeros((2, M.SIZE), np.int64); cmax = np.zeros((2, M.SIZE), np.int64); touched = np.zeros((8000, 2), np.int64)
    rows = np.zeros((MAXR, 4), np.int64); slot_t = np.zeros(10_000, np.int64)
    for a in range(0, len(mm), 5_000_000):
        ch = mm[a:a + 5_000_000]; tk = (np.rint(ch['px'].astype(np.float64) / sc / tick) - base).astype(np.int64); tk[ch['px'] <= 0] = -1
        grid(np.ascontiguousarray(ch['t']), np.ascontiguousarray(ch['cmd']), np.ascontiguousarray(ch['fl']), tk, np.ascontiguousarray(ch['q']).astype(np.int64),
             B, A, TB, TA, st, mark, cmax, touched, rows, slot_t)
    if st[4] > 0: _flush(st, mark, cmax, touched, rows, slot_t)
    n, ns = int(st[6]), int(min(st[7], len(slot_t)))
    np.savez_compressed(out, slot_t=slot_t[:ns], rows=rows[:n].astype(np.int32), base=base, tick=tick, scale=sc, src=os.path.basename(path), overflow=int(st[8]))
    return f'slots {ns} rows {n} overflow {int(st[8])} ({os.path.basename(path)})'


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[:1] != ['build']: sys.exit(__doc__)
    for d in (a[2:] or M.all_dates(a[1])): print(d, build_one(a[1], d), flush=True)
