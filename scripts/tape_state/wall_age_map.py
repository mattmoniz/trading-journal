"""Register row 620 (v3): resting depth that sits at one price as a pivot, judged on the RETURN: price tests the level or pulls away, then comes back (2nd / 3rd touch).
Explore note + frozen rules: docs/WALL_AGE_PIVOT_EXPLORE_20261216.md (A1, A2 written before any outcome). Book replay follows scripts/depth_absorption/depth_reader.py
(per-file price scale, CLEAR_BOOK batch committed atomically at FLAG_END_OF_BATCH, quantity 0 = delete), in numba over chunks.
v3 split: the replay writes only wall LIFETIMES (4 wall rules); the touch logic (touch / near, numbered, move-away between) and the mirror ghost run afterwards
on the 1-second best bid / ask series, so the event rules can be read without re-reading the depth files. No outcome is read at build time.
  selftest            synthetic book: a wall touched twice with a 30-tick move away between, then broken
  build ROOT [DATES]  per date -> scratch/tape_state/wall_age/v3/ROOT/DATE.npz
  map                 EXPLORE look first, wall vs ghost hold rates by rule x kind x touch number x move-away (NQ 2026-07-01..2026-10-31); crude / gold described beside
  rehearse / check    the frozen cell on NQ 2026-11-01..2026-12-15 (check = ONE look)
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/tape_state/wall_age_map.py <stage>"""
import glob
import json
import os
import re
import struct
import subprocess
import sys

import numpy as np
import pandas as pd
from numba import njit

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'depth_absorption'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # numba's cache pickles refer to this module as 'wall_age_map' (scratch imports): keep it importable when run as __main__
import depth_reader as DR  # noqa: E402

OUT = os.path.join(ROOT, 'scratch', 'tape_state', 'wall_age', 'v3'); DIRS = ['/mnt/c/SierraChart/Data/MarketDepthData', '/mnt/c/SierraChart-DTC/Data/MarketDepthData']
TICK = {'NQ': 0.25, 'CL': 0.01, 'GC': 0.10, 'VXF27': 0.05, 'VXZ26': 0.05, 'ES': 0.25}; USD_TICK = {'NQ': 0.5, 'CL': 1.0, 'GC': 1.0, 'VXF27': 50.0, 'VXZ26': 50.0, 'ES': 1.25}; COST = {'NQ': 4.0, 'CL': 3.0, 'GC': 3.6, 'VXF27': 0.0, 'VXZ26': 0.0, 'ES': 4.5}   # MNQ / MCL / MGC / MES (ES cost: $2 round trip + 1 tick each way); VIX futures (not traded: a proxy for NQ / ES, the user 12-16)
SIZE = 1 << 17; W, WMED, MIND, NEAR = 150, 40, 4, 8   # tracked window per side (ticks), median window, wall must start >= MIND ticks from the best, 'near' = within 8 ticks
NR = 4; RULES = ['r1_3x', 'r2_bright4h', 'r3_brightday', 'r4_2x']
GAPS = np.array([5_000_000, 120_000_000, 120_000_000, 120_000_000], np.int64)   # continuity: r1 as v1 (5 s); r2-r4 bright / big at least once every 2 min (the user's bars draw each bar's MAX size)
BRIGHT = 0.6; SAMPLE_US = 1_000_000; H4, HDAY = 14_400_000_000, 86_400_000_000
EPOCH = pd.Timestamp('1899-12-30', tz='UTC')
REC = np.dtype([('t', '<i8'), ('cmd', 'u1'), ('fl', 'u1'), ('no', '<u2'), ('px', '<f4'), ('q', '<u4'), ('r', '<u4')])
MAP_DATES, CHECK_DATES = ('2026-07-01', '2026-10-31'), ('2026-11-01', '2026-12-15')
MAXS, MAXW, MAXE = 200_000, 2_000_000, 4_000_000


@njit(cache=True)
def _scan_best_bid(b, prev):
    hi = SIZE - 1 if prev < 0 else min(prev + 400, SIZE - 1); lo = 0 if prev < 0 else max(prev - 4000, 0)
    for i in range(hi, lo - 1, -1):
        if b[i] > 0: return i
    return -1


@njit(cache=True)
def _scan_best_ask(a, prev):
    lo = 0 if prev < 0 else max(prev - 400, 0); hi = SIZE - 1 if prev < 0 else min(prev + 4000, SIZE - 1)
    for i in range(lo, hi + 1):
        if a[i] > 0: return i
    return -1


@njit(cache=True)
def _rmax(dq, st, hk, s_t, s_mx, now, span, n, mx):
    """Rolling max of s_mx over (now - span, now] incl. this sample; monotonic deque of sample indices, head / tail in st[hk], st[hk+1]."""
    cap = len(dq); h = st[hk]; tl = st[hk + 1]
    while h < tl and s_t[dq[h % cap]] < now - span: h += 1
    while tl > h and s_mx[dq[(tl - 1) % cap]] <= mx: tl -= 1
    dq[tl % cap] = n; tl += 1; st[hk] = h; st[hk + 1] = tl
    return s_mx[dq[h % cap]]


@njit(cache=True)
def _end(S, walls, wt, st, r, sd, L, te, code):
    """Write a finished wall if price (or its ghost's) came within NEAR of it during its life; S = [since, ok, qmx, d0, lg, gok, mind, gmind]."""
    if code == 2 or S[6, r, sd, L] <= NEAR or (S[5, r, sd, L] == 1 and S[7, r, sd, L] <= NEAR):
        k = st[5]
        if k < walls.shape[0]:
            walls[k, 0] = r; walls[k, 1] = sd; walls[k, 2] = L; walls[k, 3] = S[2, r, sd, L]; walls[k, 4] = code; walls[k, 5] = S[3, r, sd, L]; walls[k, 6] = S[4, r, sd, L]; walls[k, 7] = S[5, r, sd, L]
            wt[k, 0] = S[0, r, sd, L]; wt[k, 1] = te; st[5] = k + 1
        else: st[12] = 1
    S[0, r, sd, L] = 0


@njit(cache=True)
def replay(t, cmd, fl, tk, q, B, A, TB, TA, st, s_t, s_bb, s_ba, s_nb, s_mx, dq4, dqd, S, walls, wt, gaps):
    """st = [in_batch, prev_bb, prev_ba, next_sample, n_samples, n_walls, h4, t4, hd, td, -, -, overflow]. sd 0 = bid wall (below price), 1 = ask wall (above).
    Wall rules per level, every second, over W ticks from each best: r1 size >= 3x the median non-empty level within WMED ticks of the best (v1 rule);
    r2 size >= 0.6 x the largest level (either side, W ticks) over the prior 4 h (the user's 500V / 5-min chart brightness); r3 the same over the file's day so far
    (the user's 30-min chart); r4 size >= 2x the median (dimmer but lasting; the user's 12-16 crude box). A wall starts only >= MIND ticks from the best,
    ends when it stops qualifying for longer than its gap (code 1, end = last qualifying second), when price trades through it (code 2), or at file end (code 3).
    Mirror ghost: at a wall's start, the level the same distance from the OTHER best on the other side (gok = 1 if that level is no wall under any rule then)."""
    tmp = np.empty(WMED + 1, np.int64)
    for i in range(len(t)):
        c = cmd[i]; ix = tk[i]
        if c == 1:
            st[0] = 1; TB[:] = 0; TA[:] = 0
            continue
        tgtB = TB if st[0] == 1 else B; tgtA = TA if st[0] == 1 else A
        if 0 <= ix < SIZE:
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
        st[3] = (now // SAMPLE_US + 1) * SAMPLE_US
        bb = _scan_best_bid(B, st[1]); ba = _scan_best_ask(A, st[2])
        if bb < W + 1 or ba < 0 or ba <= bb or ba > SIZE - W - 2: continue
        n = st[4]
        if n >= len(s_t): break
        s_t[n] = now; s_bb[n] = bb; s_ba[n] = ba; st[4] = n + 1
        pb = st[1]; pa = st[2]
        if pb > 0 and bb < pb:   # price traded down through bid levels: those bid walls are broken
            for L in range(bb + 1, pb + 1):
                for r in range(NR):
                    if S[0, r, 0, L] > 0: _end(S, walls, wt, st, r, 0, L, now, 2)
        if pa > 0 and ba > pa:
            for L in range(pa, ba):
                for r in range(NR):
                    if S[0, r, 1, L] > 0: _end(S, walls, wt, st, r, 1, L, now, 2)
        m = 0
        for L in range(bb - WMED, bb + 1):
            if B[L] > 0: tmp[m] = B[L]; m += 1
        medb = np.median(tmp[:m]) if m > 0 else 0.0
        m = 0
        for L in range(ba, ba + WMED + 1):
            if A[L] > 0: tmp[m] = A[L]; m += 1
        meda = np.median(tmp[:m]) if m > 0 else 0.0
        mx = 0; nb = 0
        for L in range(bb - W, bb + 1):
            if B[L] > mx: mx = B[L]
            if B[L] > 0: nb += 1
        for L in range(ba, ba + W + 1):
            if A[L] > mx: mx = A[L]
        s_mx[n] = mx; s_nb[n] = nb
        rm4 = _rmax(dq4, st, 6, s_t, s_mx, now, H4, n, mx); rmd = _rmax(dqd, st, 8, s_t, s_mx, now, HDAY, n, mx)
        for sd in range(2):
            for off in range(W + 1):
                if sd == 0:
                    L = bb - off; qL = B[L]; med = medb
                else:
                    L = ba + off; qL = A[L]; med = meda
                for r in range(NR):
                    if r == 0: qual = med > 0 and qL > 0 and qL >= 3.0 * med
                    elif r == 1: qual = rm4 > 0 and qL > 0 and qL >= BRIGHT * rm4
                    elif r == 2: qual = rmd > 0 and qL > 0 and qL >= BRIGHT * rmd
                    else: qual = med > 0 and qL > 0 and qL >= 2.0 * med
                    if S[0, r, sd, L] > 0:
                        if off < S[6, r, sd, L]: S[6, r, sd, L] = off
                        Lg = S[4, r, sd, L]; dg = (Lg - ba) if sd == 0 else (bb - Lg)
                        if dg < S[7, r, sd, L]: S[7, r, sd, L] = dg
                    if qual:
                        if S[0, r, sd, L] == 0:
                            if off >= MIND:
                                Lg = ba + off if sd == 0 else bb - off; g = 1
                                for rr in range(NR):
                                    if S[0, rr, 1 - sd, Lg] > 0: g = 0
                                S[0, r, sd, L] = now; S[1, r, sd, L] = now; S[2, r, sd, L] = qL; S[3, r, sd, L] = off; S[4, r, sd, L] = Lg; S[5, r, sd, L] = g
                                S[6, r, sd, L] = off; S[7, r, sd, L] = off
                        else:
                            S[1, r, sd, L] = now
                            if qL > S[2, r, sd, L]: S[2, r, sd, L] = qL
                    elif S[0, r, sd, L] > 0 and now - S[1, r, sd, L] > gaps[r]:
                        _end(S, walls, wt, st, r, sd, L, S[1, r, sd, L], 1)
        st[1] = bb; st[2] = ba


@njit(cache=True)
def flush(S, walls, wt, st, te):
    for r in range(NR):
        for sd in range(2):
            for L in range(SIZE):
                if S[0, r, sd, L] > 0: _end(S, walls, wt, st, r, sd, L, te, 3)


@njit(cache=True)
def wall_events(s_t, s_bb, s_ba, wl, near, out, push=8, wait_us=1_800_000_000):
    """wl rows = [sd, L, ts, te, wall_row, ghost]. Walk the 1-s series over each wall's life. d = ticks from the level to the best on its side (bid wall: bb - L).
    TOUCH (kind 0): d reaches 0; re-armed once price is >= near ticks off. NEAR (kind 1): d <= near; re-armed at >= 2 x near. Each kind numbered 1, 2, 3, ...
    'away' = the farthest price got from the level since the previous event of that kind (first event: since the wall started). A ghost ends when price trades through it.
    ENTRY (kind 2, A3, the user's trade): after a NEAR approach, price pushes `push` ticks back off the closest point it reached (the test / retest failed to break the level)
    within wait_us, the wall still live -> entry in the hold direction at that second; num / away = those of its approach (1 = push away after the first test, 2+ = a retest that failed).
    out rows = [row in wl, kind, num, away, age_us, sample_idx, t, d]."""
    k = 0
    for w in range(len(wl)):
        sd = wl[w, 0]; L = wl[w, 1]; ts = wl[w, 2]; te = wl[w, 3]
        j = np.searchsorted(s_t, ts)
        cT = 0; cN = 0; aT = 0; aN = 0; armT = True; armN = True; pend = False; dmin = 0; pdl = 0; pnum = 0; paway = 0
        for i in range(j, len(s_t)):
            if s_t[i] > te: break
            d = (s_bb[i] - L) if sd == 0 else (L - s_ba[i])
            if d < 0: break
            if i == j:
                armT = d > 0; armN = d > near
            if d > aT: aT = d
            if d > aN: aN = d
            if armT and d <= 0:
                cT += 1
                if k < len(out): out[k, 0] = w; out[k, 1] = 0; out[k, 2] = cT; out[k, 3] = aT; out[k, 4] = s_t[i] - ts; out[k, 5] = i; out[k, 6] = s_t[i]; out[k, 7] = d; k += 1
                armT = False; aT = 0
            elif not armT and d >= near: armT = True
            if pend:
                if d < dmin: dmin = d
                if s_t[i] > pdl: pend = False
                elif d >= dmin + push:
                    if k < len(out): out[k, 0] = w; out[k, 1] = 2; out[k, 2] = pnum; out[k, 3] = paway; out[k, 4] = s_t[i] - ts; out[k, 5] = i; out[k, 6] = s_t[i]; out[k, 7] = d; k += 1
                    pend = False
            if armN and d <= near:
                cN += 1
                if k < len(out): out[k, 0] = w; out[k, 1] = 1; out[k, 2] = cN; out[k, 3] = aN; out[k, 4] = s_t[i] - ts; out[k, 5] = i; out[k, 6] = s_t[i]; out[k, 7] = d; k += 1
                pend = True; dmin = d; pdl = s_t[i] + wait_us; pnum = cN; paway = aN
                armN = False; aN = 0
            elif not armN and d >= 2 * near: armN = True
    return k


@njit(cache=True)
def outcomes(s_t, s_mid, ev_t, ev_side, ev_L, ev_n):
    """Per event, relative to the LEVEL L (s = +1 for a bid level: hold = up): first passage for k = 8 / 20 / 40 ticks (+1 hold, -1 through, 0 neither within 900 s),
    signed mid at +60 / 300 / 900 / 3600 s, activity = mid range over the prior 300 s, x0 = signed mid at the event, trade20 = the k=20 exit (or the 900 s mark) relative to L."""
    ne = len(ev_t); fp = np.zeros((ne, 3), np.int8); mv = np.full((ne, 4), np.nan); act = np.zeros(ne); trade = np.full(ne, np.nan); x0 = np.zeros(ne)
    ks = np.array([8, 20, 40]); hs = np.array([60_000_000, 300_000_000, 900_000_000, 3_600_000_000])
    for e in range(ne):
        j = ev_n[e]; s = ev_side[e]; L = ev_L[e]; t0 = ev_t[e]; x0[e] = s * (s_mid[j] - L)
        lo = j; hi_m = s_mid[j]; lo_m = s_mid[j]
        while lo > 0 and s_t[lo - 1] >= t0 - 300_000_000:
            lo -= 1; hi_m = max(hi_m, s_mid[lo]); lo_m = min(lo_m, s_mid[lo])
        act[e] = hi_m - lo_m
        done = np.zeros(3, np.bool_); got = np.zeros(4, np.bool_); last = np.nan
        for i in range(j + 1, len(s_t)):
            dt = s_t[i] - t0
            if dt > hs[3]: break
            x = s * (s_mid[i] - L)
            if dt <= hs[2]: last = x
            for g in range(3):
                if not done[g] and dt <= hs[2]:
                    if x >= ks[g]: fp[e, g] = 1; done[g] = True
                    elif x <= -ks[g]: fp[e, g] = -1; done[g] = True
            for g in range(4):
                if not got[g] and dt >= hs[g]: mv[e, g] = x; got[g] = True
        trade[e] = 20.0 if fp[e, 1] == 1 else (-20.0 if fp[e, 1] == -1 else last)
    return fp, mv, act, trade, x0


def files_for(root, date):
    best = None; pat = {'NQ': r'^NQ[HMUZ]\d+(\.CME)?\.', 'ES': r'^ES[HMUZ]\d+(\.CME)?\.', 'CL': r'^CL[FGHJKMNQUVXZ]\d+(\.NYM)?\.', 'GC': r'^GC[GJMQVZ]\d+(\.CMX)?\.'}.get(root) or ('^' + root + r'_FUT_CFE\.')   # VX: one named contract, the _FUT_CFE feed only (the -CFE feed reports other sizes)
    for d in DIRS:
        for f in glob.glob(os.path.join(d, f'{root[:2] if root.startswith("VX") else root}*.{date}.depth')):
            if re.match(pat + date + r'\.depth$', os.path.basename(f)):
                s = os.path.getsize(f)
                if best is None or s > best[0]: best = (s, f)
    return best[1] if best else None


def all_dates(root):
    ds = set()
    for d in DIRS:
        for f in glob.glob(os.path.join(d, f'{root}*.depth')):
            m = re.search(r'\.(\d{4}-\d{2}-\d{2})\.depth$', f)
            if m: ds.add(m.group(1))
    return sorted(ds)


def scale_of(root, path):
    if root in ('NQ', 'ES'): return DR.detect_price_scale(path)
    with open(path, 'rb') as f:
        _m, hs, _rs, _v = struct.unpack('<4sIII', f.read(16)); f.seek(hs); a = np.frombuffer(f.read(REC.itemsize * 50_000), dtype=REC)
    p = np.median(a['px'][a['px'] > 0]); return 100.0 if p > {'CL': 1000, 'GC': 100_000}.get(root, 1000) else 1.0   # gold trades ~3,700 in real points (12-16 fix: 1000 mis-scaled GC)


def _state(ns):
    return dict(B=np.zeros(SIZE, np.int64), A=np.zeros(SIZE, np.int64), TB=np.zeros(SIZE, np.int64), TA=np.zeros(SIZE, np.int64), st=np.array([0, -1, -1] + [0] * 10, np.int64),
                s_t=np.zeros(ns, np.int64), s_bb=np.zeros(ns, np.int64), s_ba=np.zeros(ns, np.int64), s_nb=np.zeros(ns, np.int64), s_mx=np.zeros(ns, np.int64),
                dq4=np.zeros(1 << 15, np.int64), dqd=np.zeros(1 << 17, np.int64), S=np.zeros((8, NR, 2, SIZE), np.int64), walls=np.zeros((MAXW, 8), np.int64), wt=np.zeros((MAXW, 2), np.int64))


def _run(z, t, cmd, fl, tk, q):
    replay(t, cmd, fl, tk, q, z['B'], z['A'], z['TB'], z['TA'], z['st'], z['s_t'], z['s_bb'], z['s_ba'], z['s_nb'], z['s_mx'], z['dq4'], z['dqd'], z['S'], z['walls'], z['wt'], GAPS)


def build_one(root, date, ref_close=None):
    os.makedirs(os.path.join(OUT, root), exist_ok=True); out = os.path.join(OUT, root, f'{date}.npz')
    if os.path.exists(out): return 'cached'
    path = files_for(root, date)
    if not path or os.path.getsize(path) < 2e7: return 'missing/small'
    with open(path, 'rb') as f: _m, hs, rs, _v = struct.unpack('<4sIII', f.read(16))
    assert rs == REC.itemsize; mm = np.memmap(path, dtype=REC, mode='r', offset=hs); sc = scale_of(root, path); tick = TICK[root]
    px0 = float(np.median(mm['px'][:200_000][mm['px'][:200_000] > 0])) / sc
    if ref_close is not None and abs(px0 / ref_close - 1) > 0.02: return f'contract check failed (book {px0:.2f} vs bars {ref_close:.2f})'
    base = int(round(px0 / tick)) - SIZE // 2; z = _state(MAXS)
    for a in range(0, len(mm), 5_000_000):
        ch = mm[a:a + 5_000_000]; tk = (np.rint(ch['px'].astype(np.float64) / sc / tick) - base).astype(np.int64); tk[ch['px'] <= 0] = -1
        _run(z, np.ascontiguousarray(ch['t']), np.ascontiguousarray(ch['cmd']), np.ascontiguousarray(ch['fl']), tk, np.ascontiguousarray(ch['q']).astype(np.int64))
    st = z['st']; n = int(st[4])
    if n == 0: return 'no samples'
    flush(z['S'], z['walls'], z['wt'], st, z['s_t'][n - 1]); nw = int(st[5])
    np.savez_compressed(out, s_t=z['s_t'][:n], s_bb=z['s_bb'][:n].astype(np.int32), s_ba=z['s_ba'][:n].astype(np.int32), s_nb=z['s_nb'][:n].astype(np.int32),
                        walls=z['walls'][:nw].astype(np.int32), wt=z['wt'][:nw], base=base, tick=tick, scale=sc, src=os.path.basename(path), px0=px0, overflow=int(st[12]))
    W_ = z['walls'][:nw]
    return f"samples {n} walls kept {nw} by rule {np.bincount(W_[:, 0], minlength=NR).tolist()} ghost_ok {int(W_[:, 7].sum())} median bid levels {int(np.median(z['s_nb'][:n]))} overflow {int(st[12])} ({os.path.basename(path)}, scale {sc})"


def events_frame(z, root):
    """All touch / near events of kept walls (real) and of their mirror ghosts (gok = 1), with outcomes. Event rules use price only up to the event."""
    Wl = z['walls'].astype(np.int64); wt = z['wt']; s_t = z['s_t']; bb = z['s_bb'].astype(np.int64); ba = z['s_ba'].astype(np.int64)
    if len(Wl) == 0: return None
    g = np.where(Wl[:, 7] == 1)[0]
    wl = np.vstack([np.c_[Wl[:, 1], Wl[:, 2], wt[:, 0], wt[:, 1], np.arange(len(Wl)), np.zeros(len(Wl), np.int64)],
                    np.c_[1 - Wl[g, 1], Wl[g, 6], wt[g, 0], wt[g, 1], g, np.ones(len(g), np.int64)]]).astype(np.int64)
    out = np.zeros((MAXE, 8), np.int64); k = wall_events(s_t, bb, ba, wl, NEAR, out); E = out[:k]
    if k == 0: return None
    row = wl[E[:, 0]]; side = np.where(row[:, 0] == 0, 1, -1); mid = (bb + ba) / 2.0
    L = np.where(E[:, 1] == 2, mid[E[:, 5]], row[:, 1].astype(np.float64))   # entries (kind 2): first passage +/- 20 ticks from the ENTRY mid, not from the wall
    fp, mv, act, tr, x0 = outcomes(s_t, mid, E[:, 6], side, L, E[:, 5])
    wr = row[:, 4]
    T = pd.DataFrame({'t': E[:, 6], 'rule': Wl[wr, 0], 'ghost': row[:, 5], 'side': side, 'L': row[:, 1], 'kind': E[:, 1], 'num': E[:, 2], 'away': E[:, 3], 'age': E[:, 4] / 1e6,
                      'q': Wl[wr, 3], 'code': Wl[wr, 4], 'd0': Wl[wr, 5], 'gok': Wl[wr, 7], 'fp8': fp[:, 0], 'fp20': fp[:, 1], 'fp40': fp[:, 2],
                      'mv60': mv[:, 0], 'mv300': mv[:, 1], 'mv900': mv[:, 2], 'mv3600': mv[:, 3], 'act': act, 'x0': x0, 'trade': tr})
    T['usd'] = (T.trade - T.x0) * USD_TICK[root] - COST[root]   # in at the event's mid, out at L +/- 20 ticks or the 900 s mark
    return T


def selftest():
    """Bids 100..140 size 10 with a wall of 60 at 105; asks 141..181. Price walks down to 105 (touch 1), up 30 ticks, down to 105 (touch 2), up 30, down through 105 (break)."""
    recs = []; us = lambda s: int(s * 1e6); cur = {'b': 140, 'a': 141, 's': 700}
    recs.append((us(0), 1, 0, 0.0, 0))
    for L in range(100, 141): recs.append((us(0), 2, 0, float(L), 60 if L == 105 else 10))
    for L in range(141, 182): recs.append((us(0), 3, 1 if L == 181 else 0, float(L), 10))
    for s in range(1, 700): recs.append((us(s), 0, 0, 0.0, 0))

    def down(k):
        for _ in range(k):
            recs.append((us(cur['s']), 6, 0, float(cur['b']), 0)); recs.append((us(cur['s']), 3, 0, float(cur['b']), 10)); cur['b'] -= 1; cur['a'] -= 1; cur['s'] += 1

    def up(k):
        for _ in range(k):
            recs.append((us(cur['s']), 7, 0, float(cur['a']), 0)); recs.append((us(cur['s']), 2, 0, float(cur['a']), 10)); cur['b'] += 1; cur['a'] += 1; cur['s'] += 1
    down(35); up(30); down(30); up(30); down(31)
    for k in range(30): recs.append((us(cur['s'] + k), 0, 0, 0.0, 0))
    r = np.array(recs, dtype=object); t = r[:, 0].astype(np.int64); cmd = r[:, 1].astype(np.uint8); fl = r[:, 2].astype(np.uint8)
    tk = r[:, 3].astype(np.float64).astype(np.int64) + SIZE // 2; tk[cmd == 0] = -1; q = r[:, 4].astype(np.int64)
    z = _state(5000); _run(z, t, cmd, fl, tk, q); st = z['st']; n = int(st[4]); flush(z['S'], z['walls'], z['wt'], st, z['s_t'][n - 1]); nw = int(st[5])
    Wl = z['walls'][:nw]; L105 = 105 + SIZE // 2; w105 = Wl[(Wl[:, 1] == 0) & (Wl[:, 2] == L105)]
    print('walls at 105 (rule, code, d0, ghost level - base, gok):', [(int(a[0]), int(a[4]), int(a[5]), int(a[6]) - SIZE // 2, int(a[7])) for a in w105])
    zz = dict(walls=Wl, wt=z['wt'][:nw], s_t=z['s_t'][:n], s_bb=z['s_bb'][:n], s_ba=z['s_ba'][:n]); T = events_frame(zz, 'NQ')
    R = T[(T.ghost == 0) & (T.L == L105) & (T.rule == 0)]; tch = R[R.kind == 0].sort_values('num'); nr = R[R.kind == 1].sort_values('num')
    en = R[R.kind == 2].sort_values('num')
    print(tch[['num', 'away', 'age', 'fp20', 'x0', 'usd']].to_string()); print(nr[['num', 'away', 'fp20', 'x0']].to_string()); print(en[['num', 'away', 'fp20', 'x0', 'usd']].to_string())
    ok = [sorted(w105[:, 0].tolist()) == [0, 1, 2, 3], all(w105[:, 4] == 2), all(w105[:, 5] == 35), all(w105[:, 6] - SIZE // 2 == 141 + 35), all(w105[:, 7] == 1),
          tch.num.tolist() == [1, 2, 3], len(tch) >= 2 and abs(tch.away.iloc[0] - 35) <= 1 and abs(tch.away.iloc[1] - 30) <= 1,   # (1-s sampling sees each second after its first book update)
          tch.fp20.tolist()[:2] == [1, 1], nr.num.tolist()[:2] == [1, 2],
          len(T[(T.ghost == 1)]) == 0, en.num.tolist() == [1, 2], en.fp20.tolist() == [1, 1]]   # entries after the 1st test and the failed retest; the 3rd approach broke: no entry   # price never rose to the ghost at 176
    print('selftest', sum(bool(x) for x in ok), '/', len(ok)); sys.exit(0 if all(ok) else 1)


def ref_closes(root):
    if root != 'NQ': return {}
    d = pd.read_parquet(os.path.join(ROOT, 'scratch', 'stat_model', 'stitched_1m_NQ.parquet'), columns=['close', 'trade_date'], filters=[('trade_date', '>=', pd.Timestamp('2026-06-01'))])
    return {str(k.date()): float(v) for k, v in d.groupby('trade_date').close.median().items()}


def build(root, dates):
    rc = ref_closes(root)
    for d in dates:
        nxt = str((pd.Timestamp(d) + pd.Timedelta(days=1)).date()); ref = rc.get(d) or rc.get(nxt)
        print(d, build_one(root, d, ref), flush=True)



def vol_ratio():
    """Per minute (ET naive, bar START): volume of the prior 5 closed 1-min bars / median of the same over the prior 20 sessions at that clock (causal; stitched NQ)."""
    d = pd.read_parquet(os.path.join(ROOT, 'scratch', 'stat_model', 'stitched_1m_NQ.parquet'), columns=['volume', 'trade_date'], filters=[('trade_date', '>=', pd.Timestamp('2026-05-01'))])
    d.index = d.index.tz_convert('America/New_York').tz_localize(None); v5 = d.volume.rolling(5).sum().shift(1)
    f = pd.DataFrame({'v5': v5, 'clock': d.index.hour * 60 + d.index.minute})
    f['ref'] = f.groupby('clock').v5.transform(lambda x: x.rolling(20, min_periods=10).median().shift(1)); return (f.v5 / f.ref).rename('vr')


def busy_cut(vr):
    m = vr[(vr.index >= MAP_DATES[0]) & (vr.index < str((pd.Timestamp(MAP_DATES[1]) + pd.Timedelta(days=1)).date()))].dropna(); return float(np.quantile(m, 2 / 3))


def day_cells(root, path, vr, cut):
    """One date: events with outcomes -> per (cell, ghost) sums. Cell = rule/kind/num/away/vol (vol 'all' and, NQ only, 'busy')."""
    z = np.load(path); T = events_frame(z, root)
    if T is None: return None
    T = T[T.gok == 1]
    ts = (EPOCH + pd.to_timedelta(T.t, unit='us')).dt.tz_convert('America/New_York').dt.tz_localize(None); T = T.assign(ts=ts.values)
    T['date'] = (T.ts + pd.Timedelta(hours=6)).dt.normalize(); T['rth'] = ((ts.dt.hour * 60 + ts.dt.minute).between(570, 959)).values
    T['numg'] = np.where(T.num >= 3, '3+', T.num.astype(str)); T['awayg'] = np.where(T.away < 2.5 * NEAR, 'aS', np.where(T.away < 7.5 * NEAR, 'aM', 'aL'))
    T['base'] = np.array(RULES)[T.rule] + '/' + np.array(['touch', 'near', 'entry'])[T.kind] + '/' + T.numg + '/' + T.awayg
    T['res'] = (T.fp20 != 0).astype(int); T['hold'] = (T.fp20 == 1).astype(int)
    parts = [T.assign(cell=T.base + '/all')]
    if vr is not None:
        b = T.ts.dt.floor('min').map(vr) > cut; parts.append(T[b.values].assign(cell=T.base[b.values] + '/busy'))
    U = pd.concat(parts)
    g = U.groupby(['date', 'cell', 'ghost']).agg(n=('fp20', 'size'), fp20=('fp20', 'sum'), fp40=('fp40', 'sum'), usd=('usd', 'sum'), res=('res', 'sum'), hold=('hold', 'sum'),
                                                 mv300=('mv300', 'sum'), mv3600=('mv3600', lambda x: float(np.nansum(x))), rth=('rth', 'sum')).reset_index()
    return g


def aggregate(root, lo, hi):
    vr = vol_ratio() if root == 'NQ' else None; cut = busy_cut(vr) if root == 'NQ' else None; rows = []
    for p in sorted(glob.glob(os.path.join(OUT, root, '*.npz'))):
        d = os.path.basename(p)[:10]
        if lo <= d <= hi:
            g = day_cells(root, p, vr, cut)
            if g is not None: rows.append(g)
    G = pd.concat(rows, ignore_index=True)
    return G.groupby(['date', 'cell', 'ghost'], as_index=False).sum(), cut   # two files can touch one trading date (18:00 start)


def cell_stat(G, cell):
    """Wall minus ghost mean fp20 per trading date (dates with both), averaged over dates; t over dates."""
    X = G[G.cell == cell]
    w = X[X.ghost == 0].set_index('date'); h = X[X.ghost == 1].set_index('date'); D = w.join(h, lsuffix='_w', rsuffix='_g', how='inner')
    if len(D) == 0: return dict(n=int(w.n.sum()) if len(w) else 0, days=0)
    x = D.fp20_w / D.n_w - D.fp20_g / D.n_g; se = x.std(ddof=1) / np.sqrt(len(x)) if len(x) > 1 else np.nan
    return dict(n=int(D.n_w.sum()), n_ghost=int(D.n_g.sum()), days=int(len(D)), fp20_wall=round(float(D.fp20_w.sum() / D.n_w.sum()), 3), fp20_ghost=round(float(D.fp20_g.sum() / D.n_g.sum()), 3),
                excess=round(float(x.mean()), 3), t=round(float(x.mean() / se), 2) if se and se > 0 else None,
                hold_share_wall=round(float(D.hold_w.sum() / max(D.res_w.sum(), 1)), 3), hold_share_ghost=round(float(D.hold_g.sum() / max(D.res_g.sum(), 1)), 3),
                usd_wall=round(float(D.usd_w.sum() / D.n_w.sum()), 2), usd_ghost=round(float(D.usd_g.sum() / D.n_g.sum()), 2),
                mv3600_wall=round(float(D.mv3600_w.sum() / D.n_w.sum()), 1), mv3600_ghost=round(float(D.mv3600_g.sum() / D.n_g.sum()), 1), rth_share=round(float(D.rth_w.sum() / D.n_w.sum()), 2))


def stat_with_halves(G, cell):
    e = cell_stat(G, cell); days = sorted(G.date.unique()); mid = days[len(days) // 2]
    e['halves'] = [cell_stat(G[G.date < mid], cell).get('excess'), cell_stat(G[G.date >= mid], cell).get('excess')]; return e


def _look(family, window, tests, label):
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=family, dataWindow=window, kind='EXPLORE', tests=tests, script='scripts/tape_state/wall_age_map.py',
                        prereg='docs/WALL_AGE_PIVOT_EXPLORE_20261216.md', claimSlug=family, label=label))], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-300:]; return json.loads(r.stdout.strip().splitlines()[-1])['id']


def run_map():
    out = os.path.join(OUT, 'map.json'); assert not os.path.exists(out), 'refused: the map has run'
    look = _look('wall_age_map_20261216', f'NQ depth {MAP_DATES[0]}..{MAP_DATES[1]}; CLG27 / GCG27 all recorded days', 0,
                 'Row 620 v3 map: wall vs mirror-ghost hold rate by rule x touch/near x touch number x move-away x volume (A2)'); print('look', look)
    G, cut = aggregate('NQ', *MAP_DATES); res = dict(look=look, days=int(G.date.nunique()), busy_cut=cut, cells={})
    for c in sorted(G.cell.unique()): res['cells'][c] = stat_with_halves(G, c)
    ok = {k: v for k, v in res['cells'].items() if k.split('/')[1] == 'entry' and v.get('n', 0) >= 100 and v.get('days', 0) >= 30 and v.get('excess') is not None and v['excess'] >= 0.05
          and (v.get('t') or 0) >= 2.5 and all(h is not None and h > 0 for h in v['halves'])}
    res['passing'] = sorted(ok); res['carried'] = max(ok, key=lambda k: ok[k]['t']) if ok else None
    res['other'] = {}
    for root in ('CL', 'GC'):
        Gx, _ = aggregate(root, '2026-01-01', '2026-12-31'); res['other'][root] = {}
        for c in sorted(Gx.cell.unique()):
            p = c.split('/')
            if p[2] in ('2', '3+') and p[3] in ('aM', 'aL'):
                X = Gx[Gx.cell == c]; w = X[X.ghost == 0]; h = X[X.ghost == 1]
                res['other'][root][c] = dict(n=int(w.n.sum()), days=int(w.date.nunique()), fp20_wall=round(float(w.fp20.sum() / max(w.n.sum(), 1)), 3),
                                             n_ghost=int(h.n.sum()), fp20_ghost=round(float(h.fp20.sum() / max(h.n.sum(), 1)), 3) if h.n.sum() else None,
                                             usd_wall=round(float(w.usd.sum() / max(w.n.sum(), 1)), 2), mv3600_wall=round(float(w.mv3600.sum() / max(w.n.sum(), 1)), 1))
    json.dump(res, open(out, 'w'), indent=1, default=str); G.to_parquet(os.path.join(OUT, 'map_daycells.parquet'))
    print(json.dumps({k: v for k, v in res.items() if k not in ('cells', 'other')}, default=str))
    for k, v in res['cells'].items(): print(f'  {k:36s} {v}')
    for root, d in res['other'].items():
        for k, v in d.items(): print(f'  {root} {k:36s} {v}')


def rehearse():
    M = json.load(open(os.path.join(OUT, 'map.json'))); c = M['carried']; assert c, 'nothing carried: NOT SHOWN, no check'
    G, cut = aggregate('NQ', *MAP_DATES); e = stat_with_halves(G, c); m = M['cells'][c]; print(json.dumps(dict(rehearse=e, map=m)))
    if abs(e['n'] - m['n']) > 0.02 * m['n'] or abs(e['excess'] - m['excess']) > 0.01: sys.exit('rehearsal does NOT reproduce the map cell')
    json.dump(dict(ok=True, cell=c, busy_cut=cut), open(os.path.join(OUT, 'rehearse_ok.json'), 'w')); print('rehearsal OK')


def check():
    g = os.path.join(OUT, 'rehearse_ok.json'); rd = os.path.join(OUT, 'check_read.json'); assert os.path.exists(g) and not os.path.exists(rd), 'refused: rehearse first / already read'
    c = json.load(open(g))['cell']; look = _look('wall_age_check_20261216', f'NQ depth {CHECK_DATES[0]}..{CHECK_DATES[1]}', 1, f'Row 620 v3 check: {c}, frozen rule (A2)')
    G, _ = aggregate('NQ', *CHECK_DATES); e = stat_with_halves(G, c)   # busy cut is computed from the MAP window inside aggregate (frozen)
    from scipy import stats as SS
    p = float(SS.norm.sf(e['t'])) if e.get('t') is not None else 1.0; e.update(p_one=round(p, 4), look=look, cell=c)
    e['verdict'] = 'CONFIRMED' if e['excess'] > 0 and p <= 0.05 and e['usd_wall'] > 0 else ('LEAN' if e['excess'] > 0 and p <= 0.10 else 'NOT CONFIRMED')
    json.dump(e, open(rd, 'w'), indent=1, default=str); print(json.dumps(e, indent=1, default=str))


if __name__ == '__main__':
    a = sys.argv[1:] or ['']
    if a[0] == 'selftest': selftest()
    elif a[0] == 'build': build(a[1], a[2:] or all_dates(a[1]))
    elif a[0] == 'map': run_map()
    elif a[0] == 'rehearse': rehearse()
    elif a[0] == 'check': check()
    else: sys.exit(__doc__)
