"""Order-book SIGNATURES around fast moves, replayed event by event from Sierra .depth files (design: docs/NQ_FLUSH_WALL_EXPLORE_20261216.md A2-A6, written before any
outcome). Every book change is applied in order (CLEAR batches committed at end-of-batch as wall_age_map.replay); the book is read every 0.1 s. A price is BIG when its size >= R x
the median non-empty level among the 40 nearest the best on its side (the user: pulsing orders are smaller, so 2-4x). Signals fire the instant their pattern completes,
using only the book and prices up to that moment. Ask-side patterns -> SHORT, bid-side mirror -> LONG.
  c PARK: price trades >= 2 ticks through price X and falls back; within 5 s an order >= 3x appears AT X; a retest comes within 8 ticks of X without trading through, then turns
    4 ticks away with the order still there -> entry. Stop 1 tick past the poke extreme.            control: the same poke / fall back / retest / turn at X = the prior high
    (low) of the last 15-120 s with NO >= 3x order within 1 tick of X.
  e OVERSHOOT-RECLAIM: an order >= 4x at X that has shown >= 5 s; price trades through X; the overshoot stays within 24 ticks; within 15 s price trades back through X -> entry.
    Stop 1 tick past the overshoot extreme.                                                          control: the same break / overshoot / reclaim of the prior 15-120 s high
    (low) with NO >= 4x order within 1 tick of it in the 5 s before.
  d PULL-RELOAD: an order >= 2x at X vanishes while price is within 2 ticks of X and has not traded at X; it shows again within 3 s; on the 2nd such reload -> entry (no control;
    described). Stop 4 ticks past X.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/tape_state/book_signatures.py check | scan ROOT [DATES]"""
import os
import struct
import sys

import numpy as np
import pandas as pd
from numba import njit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wall_age_map as M  # noqa: E402

SIZE = 1 << 17; STEP = 100_000; W = 60; NMED = 40; MAXEV = 200_000
OUT = os.path.join(M.ROOT, 'scratch', 'tape_state', 'book_signatures')
EVCOLS = ['typ', 'sg', 't', 'X', 'q', 'ratio100', 'stop', 'ctrl', 'aux', 'bb', 'ba']


@njit(cache=True)
def _best_bid(B, prev):
    k = min(SIZE - 1, prev + 400) if prev > 0 else SIZE - 1
    while k > 0 and B[k] == 0: k -= 1
    return k


@njit(cache=True)
def _best_ask(A, prev):
    k = max(0, prev - 400) if prev > 0 else 0
    while k < SIZE - 1 and A[k] == 0: k += 1
    return k


@njit(cache=True)
def _med(Bk, best, d, tmp):
    n = 0; k = best; steps = 0
    while n < NMED and 0 <= k < SIZE and steps < 400:
        if Bk[k] > 0: tmp[n] = Bk[k]; n += 1
        k += d; steps += 1
    if n < 5: return 0.0
    s = np.sort(tmp[:n]); return s[n // 2] * 1.0 if n % 2 == 1 else (s[n // 2 - 1] + s[n // 2]) / 2.0


@njit(cache=True)
def _emit(ev, st, typ, sg, ts, X, qx, ratio, stop, ctrl, aux):
    n = int(st[4])
    if n < ev.shape[0]:
        ev[n, 0] = typ; ev[n, 1] = sg; ev[n, 2] = ts; ev[n, 3] = X; ev[n, 4] = qx; ev[n, 5] = int(ratio * 100); ev[n, 6] = stop; ev[n, 7] = ctrl; ev[n, 8] = aux
        ev[n, 9] = st[1]; ev[n, 10] = st[2]; st[4] += 1


@njit(cache=True)
def _ratio(Bk, X, qx, med, tmp):
    """Size vs the median non-empty level within 20 ticks of X on its side (design A2); screened by the side median first for speed."""
    if qx < 1.5 * med: return qx / med
    n = 0
    for k in range(max(0, X - 20), min(SIZE, X + 21)):
        if k != X and Bk[k] > 0 and n < tmp.shape[0]: tmp[n] = Bk[k]; n += 1
    if n < 5: return qx / med
    s = np.sort(tmp[:n]); m = s[n // 2] * 1.0 if n % 2 == 1 else (s[n // 2 - 1] + s[n // 2]) / 2.0
    return qx / m


@njit(cache=True)
def scan(t, cmd, fl, tk, q, B, A, TB, TA, st, ev, s1, sec_hi, sec_lo, on, ons, seen, lr, pull, pullT, pkS, pkT, pkPoke, pkRet, bkT, bkOver, bkRec, offT, bkR, cool):
    """Per-level state arrays have shape (2, SIZE): index 0 = bid side (patterns -> LONG), 1 = ask side (-> SHORT).
    st: [in_batch, bb, ba, next_snap_t, n_ev, n_sec, last_sec, ctrl side0 7..14, ctrl side1 15..22]. s1 rows per second: [sec, bb, ba]. cool (2, 5) per side: c, e, d, ctrl c, ctrl e."""
    tmp = np.empty(NMED, np.int64); tmp2 = np.empty(41, np.int64)
    for i in range(len(t)):
        now = t[i]
        if st[3] == 0: st[3] = (now // STEP + 1) * STEP
        while now >= st[3]:
            ts = st[3]; st[3] += STEP
            if st[0] == 1: continue
            bb = _best_bid(B, int(st[1])); ba = _best_ask(A, int(st[2]))
            if bb <= 0 or ba >= SIZE - 1 or ba <= bb: continue
            st[1] = bb; st[2] = ba; sec = ts // 1_000_000; sl = sec % 120
            if sec != st[6]:
                if st[5] < s1.shape[0]:
                    r = int(st[5]); s1[r, 0] = sec; s1[r, 1] = bb; s1[r, 2] = ba; s1[r, 3] = bb; s1[r, 4] = ba; st[5] += 1
                st[6] = sec; sec_hi[sl] = bb; sec_lo[sl] = ba
            else:
                if bb > sec_hi[sl]: sec_hi[sl] = bb
                if ba < sec_lo[sl]: sec_lo[sl] = ba
                r = int(st[5]) - 1
                if r >= 0:
                    if bb < s1[r, 3]: s1[r, 3] = bb
                    if ba > s1[r, 4]: s1[r, 4] = ba
            hi5 = 0; lo5 = SIZE; hiP = 0; loP = SIZE
            for back in range(120):
                s2 = (sec - back) % 120
                if back < 5:
                    if sec_hi[s2] > hi5: hi5 = sec_hi[s2]
                    if sec_lo[s2] < lo5 and sec_lo[s2] > 0: lo5 = sec_lo[s2]
                elif back >= 15:
                    if sec_hi[s2] > hiP: hiP = sec_hi[s2]
                    if sec_lo[s2] < loP and sec_lo[s2] > 0: loP = sec_lo[s2]
            medB = _med(B, bb, -1, tmp); medA = _med(A, ba, 1, tmp)
            if medB <= 0 or medA <= 0: continue
            # ---- levels in the window on each side: big / pulled / reloaded / parked / retested
            for side in range(2):
                Bk = B if side == 0 else A; med = medB if side == 0 else medA; sg = 1 if side == 0 else -1; best = bb if side == 0 else ba
                for d in range(W):
                    X = best - d if side == 0 else best + d
                    if X <= 1 or X >= SIZE - 1: continue
                    qx = Bk[X]; ratio = _ratio(Bk, X, qx, med, tmp2); big = ratio >= 2.0
                    if big:
                        seen[side, X] = ts
                        if ratio > lr[side, X]: lr[side, X] = ratio                     # peak size during this showing (calibration fix 1)
                        if on[side, X] == 0:
                            on[side, X] = 1; ons[side, X] = ts; lr[side, X] = ratio
                            if pull[side, X] > 0:                                   # d: back within 3 s of a pull
                                if ts - pullT[side, X] <= 3_000_000:
                                    pull[side, X] += 1
                                    if pull[side, X] >= 3:
                                        if ts - cool[side, 2] > 10_000_000:
                                            _emit(ev, st, 3, sg, ts, X, qx, ratio, X + 4 if side == 1 else X - 4, 0, pull[side, X] - 1); cool[side, 2] = ts
                                        pull[side, X] = 0
                                else: pull[side, X] = 0
                            poked = (side == 1 and hi5 >= X + 2) or (side == 0 and lo5 <= X - 2)   # c: price was >= 2 ticks past X within the last 5 s
                            if poked and ratio >= 3.0 and pkS[side, X] == 0:
                                pkS[side, X] = 1; pkT[side, X] = ts; pkPoke[side, X] = hi5 if side == 1 else lo5; pkRet[side, X] = bb if side == 1 else ba
                    elif on[side, X] == 1:
                        on[side, X] = 0; offT[side, X] = ts
                        near = (side == 1 and ba >= X - 2) or (side == 0 and bb <= X + 2)
                        if near: pull[side, X] = max(pull[side, X], 1); pullT[side, X] = ts
                        else: pull[side, X] = 0
                        pkS[side, X] = 0
                    if pkS[side, X] > 0:                                           # c: pending PARK
                        if ts - pkT[side, X] > 120_000_000: pkS[side, X] = 0
                        else:
                            p = bb if side == 1 else ba; dist = (X - p) if side == 1 else (p - X)
                            if pkS[side, X] == 2 and ((side == 1 and p <= pkRet[side, X] - 4) or (side == 0 and p >= pkRet[side, X] + 4)):
                                if on[side, X] == 1 and ratio >= 3.0 and ts - cool[side, 0] > 10_000_000:
                                    _emit(ev, st, 1, sg, ts, X, qx, ratio, pkPoke[side, X] + (1 if side == 1 else -1), 0, abs(X - pkRet[side, X])); cool[side, 0] = ts
                                pkS[side, X] = 0
                            elif dist <= 8:
                                pkS[side, X] = 2
                                if (side == 1 and p > pkRet[side, X]) or (side == 0 and p < pkRet[side, X]): pkRet[side, X] = p
            # ---- levels price has traded through: start BREAKs (e), cancel PARKs
            for side in range(2):
                sg = 1 if side == 0 else -1
                if side == 1: lo_k = max(2, bb - 40); hi_k = bb + 1
                else: lo_k = ba; hi_k = min(SIZE - 2, ba + 41)
                for X in range(lo_k, hi_k):
                    pkS[side, X] = 0
                    if on[side, X] == 1 or (lr[side, X] > 0 and ts - offT[side, X] <= 2_000_000):   # big now, or gone within 2 s (eaten / pulled on arrival; fix 3)
                        if bkT[side, X] == 0 and lr[side, X] >= 4.0 and seen[side, X] - ons[side, X] >= 5_000_000:
                            bkT[side, X] = ts; bkOver[side, X] = bb if side == 1 else ba; bkR[side, X] = lr[side, X]
                        on[side, X] = 0; lr[side, X] = 0.0
                lo_k = max(2, (bb if side == 1 else ba) - 40); hi_k = min(SIZE - 2, (bb if side == 1 else ba) + 41)
                for X in range(lo_k, hi_k):
                    if bkT[side, X] == 0: continue
                    back = (side == 1 and bb <= X - 1) or (side == 0 and ba >= X + 1)        # reclaim must HOLD 1 s (calibration fix 2)
                    if side == 1 and bb > bkOver[side, X]: bkOver[side, X] = bb
                    if side == 0 and ba < bkOver[side, X]: bkOver[side, X] = ba
                    if abs(bkOver[side, X] - X) > 24 or (ts - bkT[side, X] > 16_000_000): bkT[side, X] = 0; bkRec[side, X] = 0
                    elif back:
                        if bkRec[side, X] == 0: bkRec[side, X] = ts
                        elif ts - bkRec[side, X] >= 1_000_000:
                            if ts - cool[side, 1] > 10_000_000:
                                _emit(ev, st, 2, sg, ts, X, 0, bkR[side, X], bkOver[side, X] + (1 if side == 1 else -1), 0, abs(bkOver[side, X] - X)); cool[side, 1] = ts
                            bkT[side, X] = 0; bkRec[side, X] = 0
                    else: bkRec[side, X] = 0
            # ---- controls: X = the prior 15-120 s high (ask side) / low (bid side) with no order >= 3x within 1 tick of it
            for side in range(2):
                sg = 1 if side == 0 else -1; Xp = hiP if side == 1 else loP
                if Xp <= 1 or Xp >= SIZE - 2: continue
                Bk = A if side == 1 else B; med = medA if side == 1 else medB; b0 = 7 + side * 8; p = bb if side == 1 else ba
                bigc = Bk[Xp - 1] >= 3 * med or Bk[Xp] >= 3 * med or Bk[Xp + 1] >= 3 * med
                if st[b0] == 0:
                    poked = (side == 1 and hi5 >= Xp + 2 and p < Xp) or (side == 0 and lo5 <= Xp - 2 and p > Xp)
                    if poked and not bigc:
                        st[b0] = 1; st[b0 + 1] = ts; st[b0 + 2] = Xp; st[b0 + 3] = p; st[b0 + 7] = hi5 if side == 1 else lo5
                else:
                    X = int(st[b0 + 2]); dist = (X - p) if side == 1 else (p - X)
                    if ts - st[b0 + 1] > 120_000_000 or dist <= 0: st[b0] = 0
                    elif st[b0] == 2 and ((side == 1 and p <= st[b0 + 3] - 4) or (side == 0 and p >= st[b0 + 3] + 4)):
                        if ts - cool[side, 3] > 10_000_000:
                            _emit(ev, st, 1, sg, ts, X, 0, 0.0, int(st[b0 + 7]) + (1 if side == 1 else -1), 1, abs(X - int(st[b0 + 3]))); cool[side, 3] = ts
                        st[b0] = 0
                    elif dist <= 8:
                        st[b0] = 2
                        if (side == 1 and p > st[b0 + 3]) or (side == 0 and p < st[b0 + 3]): st[b0 + 3] = p
                if st[b0 + 4] == 0:
                    if ((side == 1 and p >= Xp) or (side == 0 and p <= Xp)) and not bigc:
                        st[b0 + 4] = ts; st[b0 + 5] = Xp; st[b0 + 6] = p
                else:
                    X = int(st[b0 + 5])
                    if (side == 1 and p > st[b0 + 6]) or (side == 0 and p < st[b0 + 6]): st[b0 + 6] = p
                    if ts - st[b0 + 4] > 16_000_000 or abs(st[b0 + 6] - X) > 24: st[b0 + 4] = 0; st[23 + side] = 0
                    elif (side == 1 and p <= X - 1) or (side == 0 and p >= X + 1):
                        if st[23 + side] == 0: st[23 + side] = ts
                        elif ts - st[23 + side] >= 1_000_000:
                            if ts - cool[side, 4] > 10_000_000:
                                _emit(ev, st, 2, sg, ts, X, 0, 0.0, int(st[b0 + 6]) + (1 if side == 1 else -1), 1, abs(int(st[b0 + 6]) - X)); cool[side, 4] = ts
                            st[b0 + 4] = 0; st[23 + side] = 0
                    else: st[23 + side] = 0
        c = cmd[i]; ix = tk[i]
        if c == 1:
            st[0] = 1; TB[:] = 0; TA[:] = 0
            continue
        if 0 <= ix < SIZE:
            if st[0] == 1:
                if c == 2 or c == 4: TB[ix] = q[i]
                elif c == 3 or c == 5: TA[ix] = q[i]
                elif c == 6: TB[ix] = 0
                elif c == 7: TA[ix] = 0
            else:
                if c == 2 or c == 4: B[ix] = q[i]
                elif c == 3 or c == 5: A[ix] = q[i]
                elif c == 6: B[ix] = 0
                elif c == 7: A[ix] = 0
        if st[0] == 1 and (fl[i] & 1):
            B[:] = TB; A[:] = TA; st[0] = 0


def run_file(root, path, t0=None, t1=None):
    """Replay one depth file; returns (events DataFrame with absolute tick prices, per-second [sec, bb, ba] absolute ticks, tick size)."""
    with open(path, 'rb') as f: _m, hs, rs, _v = struct.unpack('<4sIII', f.read(16))
    mm = np.memmap(path, dtype=M.REC, mode='r', offset=hs); sc = M.scale_of(root, path); tick = M.TICK[root]
    px0 = float(np.median(mm['px'][:200_000][mm['px'][:200_000] > 0])) / sc; base = int(round(px0 / tick)) - SIZE // 2
    a0 = 0 if t0 is None else max(0, int(np.searchsorted(mm['t'], t0)) - 2_000_000); a1 = len(mm) if t1 is None else int(np.searchsorted(mm['t'], t1))
    B = np.zeros(SIZE, np.int64); A = np.zeros(SIZE, np.int64); TB = np.zeros(SIZE, np.int64); TA = np.zeros(SIZE, np.int64); st = np.zeros(26, np.int64)
    ev = np.zeros((MAXEV, 11), np.int64); s1 = np.zeros((100_000, 5), np.int64); sh = np.zeros(120, np.int64); slo = np.zeros(120, np.int64)
    z2 = lambda dt: np.zeros((2, SIZE), dt)
    on, ons, seen, lr, pull, pullT, pkS, pkT, pkPoke, pkRet, bkT, bkOver, bkRec = (z2(np.int64), z2(np.int64), z2(np.int64), z2(np.float64), z2(np.int64), z2(np.int64),
                                                                                   z2(np.int64), z2(np.int64), z2(np.int64), z2(np.int64), z2(np.int64), z2(np.int64), z2(np.int64)); offT = z2(np.int64); bkR = z2(np.float64)
    cool = np.zeros((2, 5), np.int64)
    for a in range(a0, a1, 5_000_000):
        ch = mm[a:min(a + 5_000_000, a1)]; tk = (np.rint(ch['px'].astype(np.float64) / sc / tick) - base).astype(np.int64); tk[ch['px'] <= 0] = -1
        scan(np.ascontiguousarray(ch['t']), np.ascontiguousarray(ch['cmd']), np.ascontiguousarray(ch['fl']), tk, np.ascontiguousarray(ch['q']).astype(np.int64),
             B, A, TB, TA, st, ev, s1, sh, slo, on, ons, seen, lr, pull, pullT, pkS, pkT, pkPoke, pkRet, bkT, bkOver, bkRec, offT, bkR, cool)
    E = pd.DataFrame(ev[:int(st[4])], columns=EVCOLS); S = s1[:int(st[5])].copy()
    for c in ('X', 'stop', 'bb', 'ba'): E[c] = E[c] + base
    S[:, 1:] += base
    if t0 is not None: E = E[E.t >= t0]
    return E, S, tick


def outcomes(E, S, tick, slip=1):
    """Entry at the event snapshot: long buys that ask + slip ticks, short sells that bid - slip. Stop: exit 1 tick past the stop when the bid (long) / ask (short) reaches it,
    checked on each later second's lowest bid / highest ask (the rest of the entry second is not checked). P&L in points at 60 / 300 / 900 s (to the mid) or at the stop."""
    sec = S[:, 0]; bb = S[:, 1].astype(float); ba = S[:, 2].astype(float); bmin = S[:, 3].astype(float); amax = S[:, 4].astype(float); mid = (bb + ba) / 2; out = []
    for r in E.itertuples():
        i = np.searchsorted(sec, r.t // 1_000_000)
        if i >= len(sec) - 1: out.append([np.nan] * 4); continue
        x0 = r.ba + slip if r.sg == 1 else r.bb - slip; res = []
        for H in (60, 300, 900):
            j = np.searchsorted(sec, sec[i] + H, 'right'); hit = np.where((bmin[i + 1:j] <= r.stop) if r.sg == 1 else (amax[i + 1:j] >= r.stop))[0]
            if len(hit): pnl = ((r.stop - 1) - x0) if r.sg == 1 else (x0 - (r.stop + 1))
            else: pnl = r.sg * (mid[j - 1] - x0)
            res.append(pnl * tick)
        out.append(res + [abs(x0 - r.stop) * tick])
    return E.assign(**{k: np.array(out)[:, n] for n, k in enumerate(['pts60', 'pts300', 'pts900', 'risk'])})


def et(us):
    return (M.EPOCH + pd.to_timedelta(us, unit='us')).dt.tz_convert('America/New_York')


TYP = {1: 'park after poke', 2: 'overshoot-reclaim', 3: 'pull-reload'}


EXPLORE_END = '2026-10-30'


def scan_day(args):
    root, d = args
    out = os.path.join(OUT, root, f'{d}.parquet')
    if os.path.exists(out): return d, 'cached'
    path = M.files_for(root, d)
    if not path or os.path.getsize(path) < 2e7: return d, 'missing/small'
    E, S, tick = run_file(root, path)
    if E.empty: return d, 'no events'
    E = outcomes(E, S, tick); E['date'] = d; E['tick'] = tick; E['src'] = os.path.basename(path)
    os.makedirs(os.path.dirname(out), exist_ok=True); E.to_parquet(out); np.save(out[:-8] + '.S.npy', S); return d, f'{len(E)} events'


def explore_days(root):
    src = os.path.join(M.OUT, root)
    ds = sorted(os.path.basename(p)[:10] for p in __import__('glob').glob(os.path.join(src, '*.npz'))) if os.path.isdir(src) else sorted(M.all_dates(root))
    return [d for d in ds if d <= EXPLORE_END]


def describe(root):
    import glob
    E = pd.concat([pd.read_parquet(p) for p in sorted(glob.glob(os.path.join(OUT, root, '*.parquet'))) if os.path.basename(p)[:10] <= EXPLORE_END], ignore_index=True)
    E['type'] = E.typ.map(TYP); tm = et(E.t); mn = tm.dt.hour * 60 + tm.dt.minute
    E['sess'] = np.where((mn >= 950) & (mn < 970), 'close', np.where((mn >= 570) & (mn < 960), 'rth', 'globex'))
    E['usd300'] = E.pts300 * 2 - 2; E['round'] = ((E.X * E.tick) % 5 == 0)
    print(f'{root}: {E.date.nunique()} explore days, {len(E)} signals ({int((E.ctrl == 0).sum())} real, {int((E.ctrl == 1).sum())} control)')
    def row(lab, X):
        if not len(X): return
        print(f'  {lab:44s} n {len(X):6d}  60s {X.pts60.mean():+6.2f}  300s {X.pts300.mean():+6.2f}  900s {X.pts900.mean():+6.2f}  >0@300 {100 * (X.pts300 > 0).mean():4.1f}%  risk {X.risk.mean():5.2f}  $/MNQ {X.usd300.mean():+6.2f}')
    for ty in (1, 2, 3):
        R = E[(E.typ == ty) & (E.ctrl == 0)]; C = E[(E.typ == ty) & (E.ctrl == 1)]
        print(f' -- {TYP[ty]}'); row('real', R); row('control (no order)', C)
        if len(C):
            dd = pd.concat([R.groupby('date').pts300.mean().rename('r'), C.groupby('date').pts300.mean().rename('c')], axis=1).dropna()
            print(f'     days real ahead of control at 300 s: {int((dd.r > dd.c).sum())}/{len(dd)}')
        for sess in ('close', 'rth', 'globex'):
            row(f'real {sess}', R[R.sess == sess]); row(f'control {sess}', C[C.sess == sess]) if len(C) else None
        for sg, lab in ((1, 'long'), (-1, 'short')): row(f'real {lab}', R[R.sg == sg])
        if R.ratio100.gt(0).sum() >= 30:
            q = pd.qcut(R.ratio100.where(R.ratio100 > 0).rank(method='first'), 3, labels=['small', 'mid', 'large'])
            for k in ['small', 'mid', 'large']: row(f'real size {k}', R[q == k])
        row('real at round price (multiple of 5 pts)', R[R['round']]); row('real other price', R[~R['round']])
    return E


def zigzag(t, x, R):
    """Turning points of x (ticks) that were followed by a reversal of >= R ticks: list of (t, price, +1 high / -1 low). Hindsight: a map, never a signal."""
    piv = []; d = 0; ext_i = 0
    for i in range(1, len(x)):
        if d >= 0 and x[i] > x[ext_i]: ext_i = i if d == 1 or d == 0 else ext_i
        if d <= 0 and x[i] < x[ext_i]: ext_i = i if d == -1 or d == 0 else ext_i
        if d == 0:
            if x[i] - x[0] >= R: d = 1; ext_i = int(np.argmax(x[:i + 1]))
            elif x[0] - x[i] >= R: d = -1; ext_i = int(np.argmin(x[:i + 1]))
        elif d == 1:
            if x[i] > x[ext_i]: ext_i = i
            elif x[ext_i] - x[i] >= R: piv.append((t[ext_i], x[ext_i], 1)); d = -1; ext_i = i
        else:
            if x[i] < x[ext_i]: ext_i = i
            elif x[i] - x[ext_i] >= R: piv.append((t[ext_i], x[ext_i], -1)); d = 1; ext_i = i
    return piv


def pivot_map(root, Rpts=(10, 20), pre=30, post=60, seed=7):
    """Share of real turning points with a matching signature (high -> a SHORT signal, low -> a LONG signal) from `pre` s before to `post` s after the extreme,
    against the same window at random seconds of the same day (base rate). Real signals and no-order controls separately."""
    import glob
    rng = np.random.default_rng(seed); rows = []; prec = []
    for p in sorted(glob.glob(os.path.join(OUT, root, '*.parquet'))):
        d = os.path.basename(p)[:10]
        if d > EXPLORE_END: continue
        v = os.path.join(M.OUT, root, f'{d}.npz')
        if not os.path.exists(v): continue
        z = np.load(v); ok = (z['s_bb'] > 0) & (z['s_ba'] > z['s_bb']); ts = z['s_t'][ok] // 1_000_000; x = (z['s_bb'][ok].astype(float) + z['s_ba'][ok]) / 2.0
        E = pd.read_parquet(p); E['sec'] = E.t // 1_000_000; tick = float(E.tick.iloc[0])
        for R in Rpts:
            P = zigzag(ts, x, R / tick)
            if not P: continue
            # precision: of the signals, how many sit at a matching turn (extreme within -post..+pre s of the signal)
            for sd in (1, -1):
                pt = np.array([q[0] for q in P if q[2] == sd], dtype=np.int64)
                Z = E[E.sg == -sd]
                if len(pt) == 0 or len(Z) == 0: continue
                j = np.searchsorted(pt, Z.sec.values - post)
                hit = (j < len(pt)) & (pt[np.minimum(j, len(pt) - 1)] <= Z.sec.values + pre)
                for (ty, c), g in pd.DataFrame({'ty': Z.typ.values, 'c': Z.ctrl.values, 'h': hit}).groupby(['ty', 'c']):
                    prec.append(dict(date=d, R=R, ty=ty, c=c, n=len(g), h=int(g.h.sum())))
            rnd = rng.choice(ts[(ts > ts[0] + 600) & (ts < ts[-1] - 600)], size=len(P) * 3)
            for kind, times, sides in (('pivot', [q[0] for q in P], [q[2] for q in P]), ('random', list(rnd), list(rng.choice([1, -1], size=len(rnd))))):
                for tp, sd in zip(times, sides):
                    W_ = E[(E.sec >= tp - pre) & (E.sec <= tp + post) & (E.sg == -sd)]
                    et_ = (M.EPOCH + pd.Timedelta(seconds=int(tp))).tz_convert('America/New_York'); mn = et_.hour * 60 + et_.minute
                    sess = 'close' if 950 <= mn < 970 else ('rth' if 570 <= mn < 960 else 'globex')
                    rec = dict(date=d, R=R, kind=kind, sess=sess)
                    for ty in (1, 2, 3):
                        for c in (0, 1):
                            Y = W_[(W_.typ == ty) & (W_.ctrl == c)]
                            rec[f'{ty}_{c}'] = int(len(Y) > 0)
                    rows.append(rec)
    T = pd.DataFrame(rows)
    print(f'pivot map {root}: {T.date.nunique()} days; window {pre} s before to {post} s after the extreme; matching side (high -> short signal, low -> long)')
    for R in Rpts:
        for sess in ('all', 'close', 'rth', 'globex'):
            X = T[T.R == R] if sess == 'all' else T[(T.R == R) & (T.sess == sess)]
            Pv, Rd = X[X.kind == 'pivot'], X[X.kind == 'random']
            if len(Pv) < 20: continue
            parts = []
            for ty in (1, 2, 3):
                for c in ((0, 1) if ty < 3 else (0,)):
                    k = f'{ty}_{c}'; a, b = Pv[k].mean(), Rd[k].mean()
                    parts.append(f"{TYP[ty][:9]}{'(ctl)' if c else ''} {100 * a:4.1f}% vs {100 * b:4.1f}% x{(a / b if b > 0 else np.nan):.2f}")
            print(f'  turns >= {R} pts, {sess:6s} n {len(Pv):5d}: ' + ' | '.join(parts))
    Q = pd.DataFrame(prec)
    print('precision: share of signals with a matching turn (extreme within 60 s before .. 30 s after the signal); per day signals')
    for R in Rpts:
        g = Q[Q.R == R].groupby(['ty', 'c'])[['n', 'h']].sum()
        for (ty, c), r in g.iterrows():
            print(f"  turns >= {R} pts  {TYP[ty]:18s} {'control' if c else 'real   '} signals {int(r.n):7d} ({r.n / Q.date.nunique():6.0f}/day)  at a turn {100 * r.h / r.n:5.1f}%")
    return T


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[:1] == ['check']:
        us = lambda s: int((pd.Timestamp(s, tz='America/New_York').tz_convert('UTC') - M.EPOCH).total_seconds() * 1e6)
        E, S, tick = run_file('NQ', M.files_for('NQ', '2026-12-16'), us('2026-12-16 15:30'), us('2026-12-16 16:06'))
        E = outcomes(E, S, tick); E['time'] = et(E.t).dt.strftime('%H:%M:%S.%f').str[:10]; E['price'] = E.X * tick; E['stop_px'] = E.stop * tick
        E['type'] = E.typ.map(TYP); E['side'] = np.where(E.sg == 1, 'LONG', 'SHORT'); E['ratio'] = E.ratio100 / 100
        print(E[['time', 'type', 'ctrl', 'side', 'price', 'q', 'ratio', 'stop_px', 'aux', 'risk', 'pts60', 'pts300']].to_string(index=False))
    elif a[:1] == ['scan']:
        from multiprocessing import Pool
        root = a[1]; ds = a[2:] or explore_days(root); print(root, len(ds), 'days', ds[0], '..', ds[-1], flush=True)
        with Pool(4) as P:
            for d, msg in P.imap_unordered(scan_day, [(root, d) for d in ds]): print(d, msg, flush=True)
    elif a[:1] == ['describe']:
        describe(a[1])
    elif a[:1] == ['pivots']:
        pivot_map(a[1])
