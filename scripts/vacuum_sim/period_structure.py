"""Shared period-structure functions of the liquidity pull research (S0a, 2026-11-11). Imports numpy only: the live detector (scripts/vacuum_live/shadow.py) loads this file with -I through _load().
session_ctx / sim_ph / struct_stop / TICK / K moved verbatim from scripts/fable_review_20261111/vacuum_period_hold.py (A12, A13);
OPEN / IB_END / side_ctx / classify moved verbatim from scripts/fable_review_20261111/vacuum_side_lock.py (A14).
New: rth_vwap, side_class, otf_class (A17, A19).
Two-session trap: the arrays are previous session + current session joined by v2.continuous with bar times NOT offset; n0 = first index of the current session. Every per-session function takes n0 and restricts to idx >= n0."""
import numpy as np

TICK = 0.25; K = 2
OPEN, IB_END = 55800.0, 59400.0   # seconds after 18:00 ET: 09:30 and 10:30

def session_ctx(en, h, l, c, n0):
    """Period lows / highs of the current session (bars from n0, by bar end time) and the bar-level state for K = 1, 2, 3."""
    n = len(en); per = (en // 1800).astype(int); pmin = int(per[n0]); q = per - pmin; npd = int(q[n - 1]) + 1
    lowP = np.full(npd, np.nan); highP = np.full(npd, np.nan)
    for t in range(n0, n):
        j = q[t]; lowP[j] = l[t] if np.isnan(lowP[j]) else min(lowP[j], l[t]); highP[j] = h[t] if np.isnan(highP[j]) else max(highP[j], h[t])
    st = {}
    for k in (1, 2, 3):
        up = np.zeros(npd, bool); dn = np.zeros(npd, bool)          # flags for a bar whose own period is p: periods p-k-1 .. p-1 are complete
        for p in range(k + 1, npd):
            lo = lowP[p - k - 1:p]; hi = highP[p - k - 1:p]
            if np.isnan(lo).any(): continue
            up[p] = bool(np.all(np.diff(lo) >= 0)); dn[p] = bool(np.all(np.diff(hi) <= 0))
        s = np.zeros(n, int); idx = np.arange(n0, n); p = q[idx]; pl = np.where(p >= 1, lowP[np.maximum(p - 1, 0)], np.nan); ph = np.where(p >= 1, highP[np.maximum(p - 1, 0)], np.nan)
        u = up[p] & (c[idx] > pl); d = dn[p] & (c[idx] < ph); s[idx] = np.where(u & ~d, 1, np.where(d & ~u, -1, 0)); st[k] = s
    return dict(q=q, lowP=lowP, highP=highP, st=st)

def sim_ph(o, h, l, c, q, lowP, highP, ei, flat, s, sd, cost=2.0, stop_px=None):
    """Period hold. Returns (net points, exit bar index, stopped, stop was moved by a period). stop_px (A13) replaces the initial stop price. The stop from a completed period takes effect on the next bar; a stop already beyond the open fills at the open."""
    entry = float(o[ei]); stop = entry - s * sd if stop_px is None else float(stop_px); moved = False
    for t in range(ei, flat + 1):
        if (s == 1 and l[t] <= stop) or (s == -1 and h[t] >= stop):
            px = (stop if t == ei else (min(stop, float(o[t])) if s == 1 else max(stop, float(o[t])))) - s * TICK
            return s * (px - entry) - cost, t, True, moved
        if t < flat and q[t + 1] > q[t]:
            cand = lowP[q[t]] - TICK if s == 1 else highP[q[t]] + TICK
            if not np.isnan(cand):
                ns = max(stop, cand) if s == 1 else min(stop, cand); moved = moved or ns != stop; stop = ns
    return s * (float(c[flat]) - entry) - cost, flat, False, moved

def struct_stop(entry, s, sd, qa, lowP, highP):
    """A13: one tick beyond the last completed period's low (long) / high (short), never closer than the live stop; the live stop if that level is missing or on the wrong side."""
    base = entry - s * sd
    if qa < 1: return base
    lvl = lowP[qa - 1] - TICK if s == 1 else highP[qa - 1] + TICK
    if np.isnan(lvl): return base
    if s == 1: return min(base, lvl) if lvl < entry else base
    return max(base, lvl) if lvl > entry else base

def side_ctx(en, h, l, c, a, n0=0):
    """IB high / low and session VWAP known at signal bar a (bars of the CURRENT session, index >= n0, that START at or after 09:30; equal-volume bars so the mean typical price is the VWAP). None if no complete IB.
    n0 matters: the arrays are previous session + current session with bar times NOT offset (v2.continuous). The first run of this script (16:12 ET 2026-11-11) omitted n0, so its IB and VWAP spanned two days; that output is kept as vacuum_side_lock.INVALID_two_session_bug.out."""
    st = np.r_[-1.0, en[:-1]]; st[n0] = -1.0; idx = np.arange(len(en)); rth = np.where((st >= OPEN) & (idx >= n0) & (idx <= a))[0]
    ib = rth[en[rth] <= IB_END]
    if len(ib) < 5 or en[a] <= IB_END: return None
    tp = (h[rth] + l[rth] + c[rth]) / 3.0
    return float(h[ib].max()), float(l[ib].min()), float(tp.mean())

def classify(px, ibh, ibl, vw):
    return 'ABOVE' if (px > ibh and px > vw) else 'BELOW' if (px < ibl and px < vw) else 'MIDDLE'

def rth_vwap(en, h, l, c, a, n0):
    """A19 (ii): mean typical price (h + l + c) / 3 of the current session's bars with index n0..a whose START time is at or after OPEN (start time as in side_ctx). None if there is no such bar."""
    st = np.r_[-1.0, en[:-1]]; st[n0] = -1.0; idx = np.arange(len(en)); rth = np.where((st >= OPEN) & (idx >= n0) & (idx <= a))[0]
    if len(rth) == 0: return None
    return float(((h[rth] + l[rth] + c[rth]) / 3.0).mean())

def side_class(s, px, ibh, ibl, vw):
    """A17: WITH when the signal close is beyond the IB extreme and VWAP on the trade's side, COUNTER when on the opposite side, else MIDDLE."""
    z = classify(px, ibh, ibl, vw)
    if (z == 'ABOVE' and s == 1) or (z == 'BELOW' and s == -1): return 'WITH'
    if (z == 'ABOVE' and s == -1) or (z == 'BELOW' and s == 1): return 'COUNTER'
    return 'MIDDLE'

def otf_class(s, state):
    """A17: one-time-framing state (session_ctx st[K][a]: 1, -1 or 0) against the trade side s."""
    if state == s: return 'WITH'
    if state == -s: return 'AGAINST'
    return 'NONE'
