"""Depth LADDER replay for the blind picker (row 454): for every 500-volume bar of a trade date, the resting size at each price from best bid - 10 ticks to
best ask + 10 ticks, at the SAME snapshot point as scripts/tape_state/replay_tape_state.py (just before the next bar's first trade; the last bar of the day at
its t1 + 1 us). Same book rules as that script (CLEAR_BOOK .. END_OF_BATCH atomic batches, the 18:00-19:00 hour from the previous calendar day's file),
rewritten as a numba loop over numpy record chunks so one day takes seconds, not minutes. Streams the .depth files in 200k-record chunks (hr-028).
Output: scratch/tape_state/ladder/ladder_<date>.npz  {valid[n], bb[n], ba[n] (ticks), lev[n,22]: lev[:,0..10] = bid size at bb-k, lev[:,11..21] = ask size at ba+k,
  t0[n], t1[n] (us), bidK[n], askK[n] (sum of the first 10 levels, for the parity test against bars_<date>.json)}.
Usage (ONE date per process, never two depth replays at once): scratch/.venv/bin/python scripts/tape_state/ladder_replay.py 2026-12-08
        scratch/.venv/bin/python scripts/tape_state/ladder_replay.py --all    (runs every missing date of the picker window, one subprocess at a time)"""
import os, sys, struct, subprocess, datetime
import numpy as np
from numba import njit
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm')); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'depth_absorption')); sys.path.insert(0, HERE)
from depth_reader import detect_price_scale, CLEAR_BOOK, ADD_BID, ADD_ASK, MODIFY_BID, MODIFY_ASK, DELETE_BID, DELETE_ASK, FLAG_END_OF_BATCH
from replay_tape_state import depth_file, REC, DEPTH_EPOCH_SHIFT_US, VOL_BAR
OUT = os.path.join(ROOT, 'scratch', 'tape_state', 'ladder')
NLEV = 11; N = 1 << 18                                  # price array: 262,144 ticks = 65,536 points around the day's first price (asserted)


@njit(cache=True)
def bar_ids(sz, vol_bar):
    """Bar index of every tick: a bar closes on the trade that takes its cumulative volume to >= vol_bar (same rule as replay_tape_state.build_bars)."""
    ids = np.empty(len(sz), np.int64); cur = 0; cum = 0
    for i in range(len(sz)):
        ids[i] = cur; cum += sz[i]
        if cum >= vol_bar:
            cur += 1; cum = 0
    return ids


@njit(cache=True)
def _snap(j, bids, asks, bb, ba, base, valid, obb, oba, lev):
    if bb < 0 or ba >= len(asks):
        return
    valid[j] = 1; obb[j] = bb + base; oba[j] = ba + base
    for k in range(NLEV):
        if bb - k >= 0: lev[j, k] = bids[bb - k]
        if ba + k < len(asks): lev[j, NLEV + k] = asks[ba + k]


@njit(cache=True)
def run_chunk(tus, cmd, fl, pt, qq, base, bids, asks, nbids, nasks, st, sched, depth_first, valid, obb, oba, lev):
    """st = int64[8]: 0 in_batch, 1 si, 2 bb, 3 ba, 4 nbb, 5 nba, 6 out-of-range flag. Mirrors replay_tape_state.replay's record loop (a snapshot is taken
    BEFORE the record at time t is applied, for every bar whose end <= t; mid-batch the committed old book is what a snapshot sees)."""
    nsched = len(sched); n = len(bids)
    for k in range(len(tus)):
        t = tus[k]
        while st[1] < nsched and sched[st[1]] <= t:
            if sched[st[1]] >= depth_first: _snap(st[1], bids, asks, st[2], st[3], base, valid, obb, oba, lev)
            st[1] += 1
        c = cmd[k]
        if c == CLEAR_BOOK:
            st[0] = 1; nbids[:] = 0; nasks[:] = 0; st[4] = -1; st[5] = n; continue
        idx = pt[k] - base; q = qq[k]
        if (c >= ADD_BID and c <= DELETE_ASK) and (idx < 0 or idx >= n):
            st[6] += 1; continue      # junk prices far outside the day's range (a few hundred records in some files): ignored, counted
        if c == ADD_BID or c == MODIFY_BID or c == DELETE_BID:
            tb = nbids if st[0] == 1 else bids; slot = 4 if st[0] == 1 else 2
            if (c != DELETE_BID) and q > 0:
                tb[idx] = q
                if idx > st[slot]: st[slot] = idx
            else:
                tb[idx] = 0
                if idx == st[slot]:
                    b = idx - 1
                    while b >= 0 and tb[b] == 0: b -= 1
                    st[slot] = b
        elif c == ADD_ASK or c == MODIFY_ASK or c == DELETE_ASK:
            ta = nasks if st[0] == 1 else asks; slot = 5 if st[0] == 1 else 3
            if (c != DELETE_ASK) and q > 0:
                ta[idx] = q
                if idx < st[slot]: st[slot] = idx
            else:
                ta[idx] = 0
                if idx == st[slot]:
                    a = idx + 1
                    while a < n and ta[a] == 0: a += 1
                    st[slot] = a
        if st[0] == 1 and (fl[k] & FLAG_END_OF_BATCH):
            bids[:] = nbids; asks[:] = nasks; st[2] = st[4]; st[3] = st[5]; st[0] = 0
    return


def compute_ladder(files, sched, nb, tmax_us=None):
    """Stream the depth `files` and snapshot the book at every time in `sched` (sorted us). tmax_us drops every record later than that (the truncation test:
    a snapshot can only depend on records up to its own time). Returns (valid, bb, ba, lev, n_ignored_records)."""
    valid = np.zeros(nb, np.int8); obb = np.zeros(nb, np.int64); oba = np.zeros(nb, np.int64); lev = np.zeros((nb, 2 * NLEV), np.int32)
    bids = np.zeros(N, np.int32); asks = np.zeros(N, np.int32); nbids = np.zeros(N, np.int32); nasks = np.zeros(N, np.int32)
    st = np.zeros(8, np.int64); st[2] = -1; st[3] = N; st[4] = -1; st[5] = N
    base = None; depth_first = None
    for fpath in files:
        fscale = detect_price_scale(fpath)
        with open(fpath, 'rb') as f:
            _m, hs, _rs, _v = struct.unpack('<4sIII', f.read(16)); f.seek(hs)
            while st[1] < nb:
                buf = f.read(24 * 200_000)
                if not buf: break
                arr = np.frombuffer(buf[:len(buf) // 24 * 24], dtype=REC)
                tus = (arr['dt'] - DEPTH_EPOCH_SHIFT_US).astype(np.int64)
                if tmax_us is not None:
                    keep = tus <= tmax_us; arr = arr[keep]; tus = tus[keep]
                    if len(tus) == 0: break
                pt = np.rint(arr['px'].astype(np.float64) / fscale * 4).astype(np.int64)
                if depth_first is None: depth_first = int(tus[0])
                if base is None: base = int(np.median(pt[pt > 0])) - N // 2
                run_chunk(tus, arr['cmd'].copy(), arr['fl'].copy(), pt, arr['q'].astype(np.int64), base, bids, asks, nbids, nasks, st, sched, depth_first, valid, obb, oba, lev)
    return valid, obb, oba, lev, int(st[6])


def day_inputs(d):
    """(depth files, tick arrays, bar ids, bar t0/t1 us, snapshot schedule, contract) of trade date d."""
    import store
    s = store.load_session(d)
    if s is None: raise SystemExit(f'{d}: no tick store file')
    code = s.attrs.get('code'); dp, contract = depth_file(d, code)
    if dp is None: raise SystemExit(f'{d}: no depth file for the tick contract {code}')
    prev = (datetime.date.fromisoformat(d) - datetime.timedelta(days=1)).isoformat()
    pp, _pc = depth_file(prev, code, min_bytes=1000)
    files = ([pp] if pp else []) + [dp]
    ts = s['ts_us'].to_numpy(np.int64); sz = s['size'].to_numpy(np.int64); ids = bar_ids(sz, VOL_BAR); nb = int(ids[-1]) + 1
    first = np.searchsorted(ids, np.arange(nb), 'left'); last = np.searchsorted(ids, np.arange(nb), 'right') - 1
    t0 = ts[first]; t1 = ts[last]
    sched = np.empty(nb, np.int64); sched[:-1] = t0[1:]; sched[-1] = t1[-1] + 1
    return files, ts, ids, t0, t1, sched, contract


def ladder_for_date(d):
    files, _ts, _ids, t0, t1, sched, contract = day_inputs(d); nb = len(t0)
    valid, obb, oba, lev, ign = compute_ladder(files, sched, nb)
    print(f'{d} ignored out-of-range records: {ign}')
    bidK = lev[:, :10].sum(1); askK = lev[:, NLEV:NLEV + 10].sum(1)
    os.makedirs(OUT, exist_ok=True); tmp = os.path.join(OUT, f'ladder_{d}.tmp.npz')
    np.savez_compressed(tmp, valid=valid, bb=obb, ba=oba, lev=lev, t0=t0, t1=t1, bidK=bidK, askK=askK)
    os.replace(tmp, os.path.join(OUT, f'ladder_{d}.npz'))
    print(f'{d} {contract} bars={nb} with ladder={int(valid.sum())}', flush=True)


def main():
    args = sys.argv[1:]
    if args == ['--all']:
        from export_replay_picker import EXP_FROM, EXP_TO
        import store
        for d in [x for x in store.trading_days(EXP_FROM, EXP_TO)]:
            if not os.path.exists(os.path.join(OUT, f'ladder_{d}.npz')):
                subprocess.run([sys.executable, os.path.abspath(__file__), d], check=True)      # one date per process, strictly one after another
        return
    for d in args: ladder_for_date(d)


if __name__ == '__main__':
    main()
