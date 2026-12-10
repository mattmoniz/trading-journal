"""Row 433: three VWAP ideas, each tested separately. FROZEN plan: docs/VWAP_THREE_IDEAS_PREREG_20261209.md (family vwap_three_ideas_20261209). NQ minute bars 2011-01..2020-12, explore only:
nothing after 2020-12-31 is ever read (hard guard). Counted tests (6, Holm 0.10): V1_RTH / V1_GLOBEX trend-day pullback to VWAP (with the trend), V2_RTH / V2_GLOBEX stretch from VWAP (fade back toward it),
V3_W / V3_X anchored VWAP bounce (week-open anchor; prior-session RTH-extreme anchors).
Reuses by IMPORT (hr-022): row 429 next_move_seq.py (time-ordered minute cache, session table, 15m bars + ATR14, flat clock, minute trade walk, look bridge), row 430 squeeze_flip_cvd.py (trade walk driver, sequencer,
arm stats with halves / years / RTH-Globex, day-block p, count rows, ATR as-of lookup). The only new logic here is the VWAP-from-an-anchor function (written ONCE: anchored_vwap) and the three signal rules.
Minute bars are stamped at their START (cv-118): a signal on minute t is known at t's close and acted on at minute t+1's open. Any resolved ambiguity is marked `AMBIG:` and listed in the hand-off report.
Stages (argv[1]):  selftest  synthetic checks only.   dry  OUTCOME-FREE counts per counted test (signals, trades possible, per week, by year, RTH vs Globex).
                   run  logs ONE EXPLORE look (6 tests) BEFORE reading any outcome, then the 6 tests + reported-only items, Holm, verdict lines, JSON. (NOT RUN BY ITS AUTHOR.)
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/vwap_three_ideas.py <stage>"""
import json
import os
import sys
import time

import numba as nb
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import next_move_seq as NM  # noqa: E402  (row 429: minute cache, 15m bars / ATR, flat clock, trade walk, look bridge)
import squeeze_flip_cvd as SQ  # noqa: E402  (row 430: walk / sequencer / arm_stats / count_row / atr_asof / win_days / reading)

LA = NM.LA; V = NM.V; REPO = NM.REPO
FAMILY, PREREG = 'vwap_three_ideas_20261209', 'docs/VWAP_THREE_IDEAS_PREREG_20261209.md'
OUTD = os.path.join(REPO, 'scratch', 'edge_plan', 'vwap_three_ideas')
LAST_OK = NM.LAST_OK                                                 # 2020-12-31: the hard guard
TEST_IDS = ['V1_RTH', 'V1_GLOBEX', 'V2_RTH', 'V2_GLOBEX', 'V3_W', 'V3_X']
assert len(TEST_IDS) == 6
# frozen numbers of the prereg (the only fixed numbers it allows; everything else is a rolling percentile of prior sessions, hr-003)
ONE_WAY, MIN_ELAPSED, EXC_ATR, BAND_ATR = 0.90, 90, 1.0, 0.10        # V1 / V3: >= 90% of closed minutes on one side after >= 90 minutes; 1.0 ATR excursion; touch band 0.10 ATR
Z_START_MIN, REF_N, REF_Q = 30, 60, 0.95                             # V2: z from 30 minutes after the VWAP start; 95th pct of |z| at the same slot over the prior 60 sessions
REF_MIN = 30                                                         # AMBIG: >= 30 of the prior 60 sessions must have a defined |z| at the slot, else no signal (hr-072 style floor)
TF = NM.TFS['15m']; HOLD_MIN = NM.H * TF                             # 15-minute bars; time exit after 12 of them = 180 minutes
RTH_START, RTH_END = NM.RTH_OPEN_M, 1320                             # minutes since the 18:00 open: 09:30 and 16:00
RTH_LAST_SIG = NM.FLAT_RTH_M - 2                                     # AMBIG: RTH-VWAP signals are 09:30-15:50 ENTRIES (entry minute < 15:50 = 1310): last signal minute 1308
GLOBEX_LAST_SIG = RTH_START - 1                                      # Globex VWAP is used only for signals 18:00-09:29 (entry may be 09:30:00)
ALL_LAST_SIG = NM.LAST_ENTRY_M - 1                                   # V3 is all hours: any minute whose next minute (entry) is still <= 16:58
NSLOT = NM.SES_MIN // TF                                             # 15-minute slots a session: bar k (1..92) closes at minute 15 k
LABELS = {'V1_RTH': 'V1 trend-day pullback, RTH VWAP', 'V1_GLOBEX': 'V1 trend-day pullback, Globex VWAP', 'V2_RTH': 'V2 stretch fade, RTH VWAP', 'V2_GLOBEX': 'V2 stretch fade, Globex VWAP',
          'V3_W': 'V3 anchored VWAP, week open', 'V3_X': 'V3 anchored VWAP, prior-session RTH extremes'}


def guard_all(*arrs):
    """Hard guard: no trade-date ordinal after 2020-12-31 reaches the data path."""
    for a in arrs:
        SQ.guard_ord(a)


# ------------------------------------------------------------------ the ONE VWAP-from-an-anchor function (hr-022: all anchors use it)
def anchored_vwap(h, l, c, v, a, e):
    """VWAP and volume-weighted standard deviation of price around it, per minute, for the global minute indices a..e (inclusive): cumulative sum(hlc3 x volume) / cumulative volume, updated with each CLOSED
    minute (the value at minute t includes minute t, cv-118). SD = sqrt(sum(v p^2) / sum(v) - vwap^2) of the same hlc3 prices (the chart's VWAP bands; computed about the first price for precision).
    NaN while the cumulative volume is 0. AMBIG: the price of a minute is its hlc3 for both VWAP and SD."""
    sl = slice(a, e + 1); w = v[sl].astype(np.float64); p = (h[sl] + l[sl] + c[sl]) / 3.0; p0 = p[0]; q = p - p0
    cv = np.cumsum(w); cq = np.cumsum(q * w); cqq = np.cumsum(q * q * w); ok = cv > 0
    with np.errstate(invalid='ignore', divide='ignore'):
        mu = cq / cv; var = cqq / cv - mu * mu
    return np.where(ok, p0 + mu, np.nan), np.where(ok, np.sqrt(np.maximum(var, 0.0)), np.nan)


def atr_minute(B15, M):
    """ATR14 of the 15-minute bars CLOSED by the end of each minute (bar m_end <= m + 1), row 429's cache + row 430's as-of lookup (bars continue across sessions; < 1 point or > 4 days old = NaN)."""
    return SQ.atr_asof(B15, M['dm'], M['m'].astype(np.int64) + 1)[0]


# ------------------------------------------------------------------ V1: one-way day, first pullback to VWAP (kernel over one VWAP segment, index 0 = the VWAP start)
@nb.njit(cache=False)
def v1_kernel(h, l, c, vw, atr, min_n, one_way, exc, band):
    """The FIRST minute t of the segment that satisfies, with the state of the closed minutes BEFORE t: at least `min_n` closed minutes, >= `one_way` of them closed on ONE side of that minute's VWAP, and price (the
    far extreme, AMBIG: high / low, not close) was >= `exc` ATR away from VWAP on that side at some minute; and minute t's own extreme (low for an up day, high for a down day) is within `band` ATR of VWAP
    (AMBIG: 'within' includes through: low <= vwap + band ATR). The VWAP / ATR at t are those known at t's close. At most one signal a segment. Returns (t, side) or (-1, 0); side +1 = up day (long)."""
    nup = 0; ndn = 0; mup = -1e18; mdn = -1e18
    for t in range(len(c)):
        if t >= min_n and np.isfinite(atr[t]) and np.isfinite(vw[t]):
            if nup >= one_way * t and mup >= exc and l[t] - vw[t] <= band * atr[t]:
                return t, 1
            if ndn >= one_way * t and mdn >= exc and vw[t] - h[t] <= band * atr[t]:
                return t, -1
        if np.isfinite(vw[t]):                           # AMBIG: every minute of the contiguous run counts (flat-filled empty minutes too); a close exactly on VWAP counts for neither side
            if c[t] > vw[t]:
                nup += 1
            elif c[t] < vw[t]:
                ndn += 1
            if np.isfinite(atr[t]):
                mup = max(mup, (h[t] - vw[t]) / atr[t]); mdn = max(mdn, (vw[t] - l[t]) / atr[t])
    return -1, 0


# ------------------------------------------------------------------ V3: touch machine on an anchored VWAP series (also the session-VWAP baseline)
@nb.njit(cache=False)
def touch_kernel(h, l, c, A, atr, exc, band, allow_long, allow_short, out_t, out_s):
    """Fresh-excursion touches of the series A. arm_hi = price has been >= `exc` ATR ABOVE A since the last touch (AMBIG: by the minute's high); arm_lo = >= `exc` ATR below (by the low). A touch = a minute whose
    range meets the band A +- `band` ATR while armed (state from earlier minutes only); it resets BOTH arms (a new touch needs a new excursion). Coming from above the bounce is up (long, support), from below it is down
    (short, resistance); a flag can forbid a direction (the touch still resets the arms). A minute lying wholly beyond the band disarms the far side (price passed through without a touch, a gap).
    Both armed at a touch: the previous close decides where price came from. Writes (minute index, side) to out_t / out_s, returns how many."""
    k = 0; arm_hi = False; arm_lo = False
    for t in range(len(c)):
        a = A[t]; r = atr[t]
        if not (np.isfinite(a) and np.isfinite(r)):
            continue
        z = band * r
        if (arm_hi or arm_lo) and h[t] >= a - z and l[t] <= a + z:
            above = arm_hi if not (arm_hi and arm_lo) else (t > 0 and c[t - 1] >= a)
            if above and allow_long:
                out_t[k] = t; out_s[k] = 1; k += 1
            elif (not above) and allow_short:
                out_t[k] = t; out_s[k] = -1; k += 1
            arm_hi = False; arm_lo = False
            continue
        if h[t] < a - z:
            arm_hi = False
        if l[t] > a + z:
            arm_lo = False
        if h[t] - a >= exc * r:
            arm_hi = True
        if a - l[t] >= exc * r:
            arm_lo = True
    return k


def touches(h, l, c, A, atr, allow_long=True, allow_short=True):
    """Python wrapper of touch_kernel: (local minute indices, sides)."""
    ot = np.empty(len(c), np.int64); os_ = np.empty(len(c), np.int8); k = touch_kernel(h, l, c, A, atr, EXC_ATR, BAND_ATR, allow_long, allow_short, ot, os_); return ot[:k], os_[:k]


# ------------------------------------------------------------------ V2: z of the stretch and the same-slot percentile of PRIOR sessions
def slot_quantile(Z):
    """[sessions, slots] |z| -> the REF_Q quantile of |z| at the same slot over the PRIOR REF_N sessions only (shift 1: row i never sees row i; needs >= REF_MIN defined values). Rows = sessions in date order."""
    return pd.DataFrame(np.abs(Z)).shift(1).rolling(REF_N, min_periods=REF_MIN).quantile(REF_Q).to_numpy()


def v2_pick(z, q, ok):
    """One session: z[k], q[k] per slot, ok[k] = the slot is in this regime's signal window. The first slot per side with |z| >= q (both finite): returns [(slot, side)] with side = the FADE direction (toward VWAP:
    price above VWAP -> short -1). At most one signal per side a session."""
    hit = ok & np.isfinite(z) & np.isfinite(q) & (np.abs(z) >= q) & (z != 0); out = []
    for sgn in (1, -1):
        ks = np.flatnonzero(hit & (np.sign(z) == sgn))
        if len(ks):
            out.append((int(ks[0]), -sgn))
    return out


# ------------------------------------------------------------------ anchors: week open, prior-session RTH extremes, session starts
def week_segments(S):
    """Week-open anchor (Sunday 18:00 ET = the start of the week's Monday trade-date session). Returns ([(first_row, last_row)], info): one segment per trade week, anchored at the week's FIRST session in the table, running
    through the week's last session but cut BEFORE the first session whose front contract differs from the anchor's (a roll: the week's VWAP is undefined from there on, 'the week is skipped from the roll on').
    AMBIG: a week whose first session is not a Monday trade date (a holiday Monday: the data has no Sunday-evening session, e.g. 2011-02-22 starts Monday 18:00 = the Tuesday trade date; 49 such weeks 2011-2020) is
    anchored at that first session (the week's first print, where a chart's weekly VWAP resets) and counted in `first_not_monday`; the alternative, skipping those weeks, would drop 9% of them. Holidays inside a week
    do not break the VWAP."""
    o = S.ord.to_numpy(np.int64); code = S.code.to_numpy(); wk = (o + 3) // 7                      # 1970-01-05 (ordinal 4) is a Monday: (ord + 3) % 7 == 0
    st = np.flatnonzero(np.r_[True, wk[1:] != wk[:-1]]); en = np.r_[st[1:], len(o)] - 1; segs = []; info = dict(weeks=int(len(st)), first_not_monday=0, cut_by_roll=0)
    for s, e in zip(st, en):
        info['first_not_monday'] += int((o[s] + 3) % 7 != 0); k = s
        while k < e and code[k + 1] == code[s]:
            k += 1
        info['cut_by_roll'] += int(k < e); segs.append((int(s), int(k)))
    return segs, info


def prior_extreme_anchors(M, S, si):
    """Anchors of session si from the PRIOR session's RTH (09:30-15:59 minutes): (global index of its first RTH-high minute, of its first RTH-low minute), or (None, why). The prior session is the previous row of the
    session table when it is <= 4 days earlier (AMBIG: 4 allows a long weekend) and on the SAME front contract; on a roll day (different contract) the session is skipped, as is one with no RTH minutes."""
    if si < 1:
        return None, 'no_prior'
    if int(S.ord[si]) - int(S.ord[si - 1]) > 4:
        return None, 'prior_too_old'
    if S.code[si] != S.code[si - 1]:
        return None, 'roll'
    off, f, l = int(S.off[si - 1]), int(S.first_m[si - 1]), int(S.last_m[si - 1]); lo_m, hi_m = max(RTH_START, f), min(RTH_END - 1, l)
    if hi_m < lo_m:
        return None, 'no_prior_rth'
    lo, hi = off + lo_m - f, off + hi_m - f + 1
    return (lo + int(np.argmax(M['h'][lo:hi])), lo + int(np.argmin(M['l'][lo:hi]))), 'ok'


def session_vwaps(M, S, si):
    """The two session VWAPs of session si, each (anchor global index, vwap, sd) running to the session's last minute: Globex from the first present minute (AMBIG: normally 18:00; a late-starting session starts at its
    first minute) and RTH from 09:30 (None when the session has no 09:30 minute)."""
    off, n, f, l = int(S.off[si]), int(S.n[si]), int(S.first_m[si]), int(S.last_m[si]); h, lo, c, v = M['h'], M['l'], M['c'], M['v']
    g = (off,) + anchored_vwap(h, lo, c, v, off, off + n - 1); r = None
    if f <= RTH_START <= l:
        ar = off + RTH_START - f; r = (ar,) + anchored_vwap(h, lo, c, v, ar, off + n - 1)
    return g, r


# ------------------------------------------------------------------ the raw signal builder (outcome-free): global signal-minute indices + sides for every set
def build_raw(M, S, atr_min, wlo, whi):
    """{set: (global minute indices, sides)} for V1 / V2 / V3 + diagnostics. wlo / whi = first / last trade-date ordinal of the test window; sessions before wlo are used only as references (the V2 percentile)."""
    h, l, c = M['h'], M['l'], M['c']; nS = len(S); Sd = {k: S[k].to_numpy() for k in ('off', 'n', 'first_m', 'last_m', 'ord')}; ks = np.arange(1, NSLOT + 1); mm = TF * ks - 1
    raw = {k: ([], []) for k in ('V1_RTH', 'V1_GLOBEX', 'V2_RTH', 'V2_GLOBEX', 'V3_W', 'V3_X', 'V3_X_BOTH', 'V3_BASE')}; diag = dict(v1_sessions=0, x_ok=0, x_skip={}, base_sessions=0)
    Z = np.full((nS, NSLOT + 1), np.nan); G = np.full((nS, NSLOT + 1), -1, np.int64)
    def put(name, idx, side):
        raw[name][0].extend(np.asarray(idx, np.int64).tolist()); raw[name][1].extend(np.asarray(side).tolist())
    for si in range(nS):
        off, n, f, l_ = int(Sd['off'][si]), int(Sd['n'][si]), int(Sd['first_m'][si]), int(Sd['last_m'][si]); inwin = wlo <= Sd['ord'][si] <= whi
        (_, vwg, sdg), rth = session_vwaps(M, S, si); present = (mm >= f) & (mm <= l_); pos = off + mm - f; zrow = np.full(NSLOT + 1, np.nan)
        kg = present & (TF * ks <= RTH_START) & (TF * ks >= f + Z_START_MIN)                      # Globex-regime slots: the bar closes by 09:30 and >= 30 minutes after the VWAP start
        j = pos[kg] - off; zg = (c[pos[kg]] - vwg[j]) / np.where(sdg[j] > 0, sdg[j], np.nan); zrow[ks[kg]] = zg
        if rth is not None:
            ar, vwr, sdr = rth; kr = present & (TF * ks > RTH_START) & (TF * ks >= RTH_START + Z_START_MIN); j = pos[kr] - ar; zrow[ks[kr]] = (c[pos[kr]] - vwr[j]) / np.where(sdr[j] > 0, sdr[j], np.nan)
        Z[si] = zrow; G[si, 1:] = np.where(present, pos, -1)
        if not inwin:
            continue
        if f <= GLOBEX_LAST_SIG:                                                                 # V1 Globex: VWAP from the session start, signals through 09:29
            e = off + min(n - 1, GLOBEX_LAST_SIG - f); t, s = v1_kernel(h[off:e + 1], l[off:e + 1], c[off:e + 1], vwg[:e - off + 1], atr_min[off:e + 1], MIN_ELAPSED, ONE_WAY, EXC_ATR, BAND_ATR)
            if t >= 0:
                put('V1_GLOBEX', [off + t], [s])
        if rth is not None and RTH_LAST_SIG >= RTH_START:
            ar, vwr, sdr = rth; e = off + min(n - 1, RTH_LAST_SIG - f)
            if e >= ar:
                sl = slice(ar, e + 1); t, s = v1_kernel(h[sl], l[sl], c[sl], vwr[:e - ar + 1], atr_min[sl], MIN_ELAPSED, ONE_WAY, EXC_ATR, BAND_ATR); diag['v1_sessions'] += 1
                if t >= 0:
                    put('V1_RTH', [ar + t], [s])
                ti, sd_ = touches(h[sl], l[sl], c[sl], vwr[:e - ar + 1], atr_min[sl]); put('V3_BASE', ar + ti, sd_); diag['base_sessions'] += 1      # baseline: the V3 touch rule on the RTH session VWAP
        anc, why = prior_extreme_anchors(M, S, si)                                               # V3-X: both anchors, scanned over the current session only (state resets at its start)
        if anc is None:
            diag['x_skip'][why] = diag['x_skip'].get(why, 0) + 1
        else:
            diag['x_ok'] += 1; e = off + min(n - 1, ALL_LAST_SIG - f); sl = slice(off, e + 1)
            if e >= off:
                for a, role in ((anc[0], 'hi'), (anc[1], 'lo')):
                    vw, _ = anchored_vwap(h, l, c, M['v'], a, e); A = vw[off - a:]
                    ti, sd_ = touches(h[sl], l[sl], c[sl], A, atr_min[sl], allow_long=(role == 'lo'), allow_short=(role == 'hi')); put('V3_X', off + ti, sd_)    # high anchor = resistance (short), low anchor = support (long)
                    ti, sd_ = touches(h[sl], l[sl], c[sl], A, atr_min[sl]); put('V3_X_BOTH', off + ti, sd_)                                                 # AMBIG reading, reported only: either role from either side
    Q = slot_quantile(Z); gl = (TF * np.arange(NSLOT + 1) <= RTH_START); rt = (TF * np.arange(NSLOT + 1) > RTH_START) & (TF * np.arange(NSLOT + 1) <= RTH_LAST_SIG + 1); gl[0] = rt[0] = False
    for si in range(nS):
        if wlo <= Sd['ord'][si] <= whi:
            for name, ok in (('V2_GLOBEX', gl), ('V2_RTH', rt)):
                for k, s in v2_pick(Z[si], Q[si], ok):
                    put(name, [G[si, k]], [s])
    diag['q_defined_share_window'] = float(np.isfinite(Q[(Sd['ord'] >= wlo) & (Sd['ord'] <= whi)][:, 1:]).mean())
    segs, winfo = week_segments(S); diag['weeks'] = winfo
    for a_row, e_row in segs:                                                                    # V3-W: one anchored VWAP a week, scanned across the whole week (state persists across sessions)
        a = int(Sd['off'][a_row]); e = int(Sd['off'][e_row] + Sd['n'][e_row] - 1)
        if Sd['ord'][e_row] < wlo or Sd['ord'][a_row] > whi:
            continue
        vw, _ = anchored_vwap(h, l, c, M['v'], a, e); sl = slice(a, e + 1); ti, sd_ = touches(h[sl], l[sl], c[sl], vw, atr_min[sl]); put('V3_W', a + ti, sd_)
    return raw, diag


def make_sig(M, S, atr_min, g, side, wlo, whi):
    """Raw signal minutes -> the signal container row 430's walker / sequencer / counters use (dm, m_in = entry minute since 18:00, side, i0 / i1 minute path, atr, occ), sorted by (date, entry minute). Entry = the OPEN
    of the minute after the signal minute (i0 = g + 1); stop = target = 1 x the ATR14 of the 15m bars closed by the signal minute's end; time exit after 12 fifteen-minute bars; flat clock 15:50 for entries
    09:30-15:49, else 16:59 (NM.flat_minute). Dropped (counted): signal date outside the window, no usable ATR, entry after 16:58, no minute left in the session. Returns (sig, dropped counts)."""
    g = np.asarray(g, np.int64); side = np.asarray(side, np.int8); dm = M['dm'][g]; m_in = M['m'][g].astype(np.int64) + 1; si = np.searchsorted(S.off.to_numpy(), g, 'right') - 1; last = (S.off.to_numpy() + S.n.to_numpy() - 1)[si]
    atr = atr_min[g]; i0 = g + 1; i1 = np.minimum(i0 + np.minimum(HOLD_MIN, NM.flat_minute(m_in) - m_in), last + 1)
    win = (dm >= wlo) & (dm <= whi); okatr = np.isfinite(atr); late = m_in <= NM.LAST_ENTRY_M; path = i1 > i0; ok = win & okatr & late & path
    drop = dict(raw=int(len(g)), outside_window=int((~win).sum()), no_atr=int((win & ~okatr).sum()), after_16_58=int((win & okatr & ~late).sum()), no_path=int((win & okatr & late & ~path).sum()))
    g, side, dm, m_in, atr, i0, i1 = (a[ok] for a in (g, side, dm, m_in, atr, i0, i1)); o = np.lexsort((np.arange(len(g)), m_in, dm))
    sig = dict(dm=dm[o].astype(np.int32), m_in=m_in[o].astype(np.int32), side=side[o], i0=i0[o], i1=i1[o], atr=atr[o].astype(np.float64), occ=(m_in[o] + (i1[o] - i0[o])).astype(np.float64), g=g[o]); return sig, drop


def build_all(M, S, atr_min, wlo, whi):
    """{set name: signal container} for the six counted tests and the reported-only arms, + diagnostics (raw / dropped counts per set)."""
    raw, diag = build_raw(M, S, atr_min, wlo, whi); sets = {}; diag['dropped'] = {}
    for name, (g, s) in raw.items():
        sets[name], diag['dropped'][name] = make_sig(M, S, atr_min, np.array(g, np.int64), np.array(s, np.int8), wlo, whi)
    return sets, diag


# ------------------------------------------------------------------ context (outcome-free inputs), counts, statistics
REPORTED = ['V3_BASE', 'V3_X_BOTH']                                   # reported only, never counted: the V3 baseline (same touch rule on the RTH session VWAP) and X with either role from either side


def window_ords():
    return NM.day_ord(SQ.S_FIRST), NM.day_ord(LAST_OK)


def context():
    ctx = SQ.context(); B15 = SQ.tf_bars(ctx, '15m'); guard_all(ctx['M']['dm'], B15['dm']); ctx['atr'] = atr_minute(B15, ctx['M']); ctx['win'] = window_ords(); return ctx


def count_table(sets, ctx, names):
    days, _ = SQ.win_days(ctx['SA'], 'S'); return [SQ.count_row(sets[k], days, k) for k in names]


def dry():
    t0 = time.time(); os.makedirs(OUTD, exist_ok=True); ctx = context(); M, S = ctx['M'], ctx['S']; wlo, whi = ctx['win']; sets, diag = build_all(M, S, ctx['atr'], wlo, whi); days, _ = SQ.win_days(ctx['SA'], 'S'); wk = len(days) / 5.0
    print(f'inputs built {time.time() - t0:.0f}s; window {SQ.S_FIRST}..{LAST_OK}: {len(days)} sessions = {wk:.0f} weeks (sessions / 5, the repo convention); minute table {len(S)} sessions, {len(M["c"]):,} minutes')
    rows = count_table(sets, ctx, TEST_IDS + REPORTED); print('\nCOUNTS (outcome-free). possible = one position at a time with every trade held its MAXIMUM time (a lower bound on the trades the run will take). rth / globex = by ENTRY minute (09:30-15:59 = rth).')
    SQ.print_counts(rows)
    print('\nraw -> usable signals (dropped: signal date outside the window, no ATR >= 1 point, entry after 16:58, no minute left in the session):')
    for k, d in diag['dropped'].items():
        print(f'  {k:10s} {d}')
    print(f"\nV3 weeks: {diag['weeks']}; V3-X sessions with anchors {diag['x_ok']}, skipped {diag['x_skip']}; V1 / baseline RTH sessions evaluated {diag['v1_sessions']} / {diag['base_sessions']}; V2 share of (session, slot) cells with a defined percentile {diag['q_defined_share_window']:.3f}")
    low = [r['label'] for r in rows[:len(TEST_IDS)] if r['per_week'] < 0.5]
    print('counted tests whose POSSIBLE trades a week (lower bound) are < 0.5: ' + (', '.join(low) if low else 'none') + '; signals a week: ' + ', '.join(f"{r['label']} {r['signals'] / wk:.2f}" for r in rows[:len(TEST_IDS)]))
    json.dump(dict(counts=rows, dropped=diag['dropped'], weeks=diag['weeks'], x_ok=diag['x_ok'], x_skip=diag['x_skip'], sessions_in_window=int(len(days))), open(os.path.join(OUTD, 'dry_counts.json'), 'w'), indent=1, default=float); print(f'done {time.time() - t0:.0f}s')


def eval_arm(sig, ctx, M):
    """One arm: walk both directions on the minute table, pick the signal's side, one position at a time, stats (row 430's arm_stats: n, per week, mean net $4 / $7, gross, exits, halves, years, RTH / Globex, day-block p)."""
    days, mid = SQ.win_days(ctx['SA'], 'S'); R = SQ.walk(sig, M); tr = SQ.trades_from(sig, R); st = SQ.arm_stats(tr, days, mid)
    res = dict(kind='net', stats=st, p=st.get('p_net_gt0', 1.0), halves=[st['halves']['first'][1], st['halves']['second'][1]], per_week=st['per_week']); g, _, _ = SQ.pick_side(sig, R)
    res['unsequenced'] = dict(n=int(len(g)), mean_net_base=float(LA.net_usd(g, 1, LA.SLIP_BASE).mean()) if len(g) else None); res['reading'] = SQ.reading(res); return res


def reach_rate(M, S, sig, regime):
    """Reported only (V2): the share of signals whose price touches the regime's VWAP (as it evolves) before the session's flat clock (NM.flat_minute of the entry; AMBIG: not capped at the 12-bar time exit).
    Side +1 (long, price was below VWAP): the minute high >= VWAP; side -1: the minute low <= VWAP."""
    if not len(sig['g']):
        return dict(n=0, share=None)
    si = np.searchsorted(S.off.to_numpy(), sig['g'], 'right') - 1; hit = np.zeros(len(si), bool); cur, cv = -1, None; off_, n_ = S.off.to_numpy(), S.n.to_numpy()
    for k in range(len(si)):
        s = int(si[k])
        if s != cur:
            cur, cv = s, session_vwaps(M, S, s)
        (ao, vwg, _), rth = cv; a, vw = (ao, vwg) if regime == 'GLOBEX' else (rth[0], rth[1]); i0 = int(sig['i0'][k]); m_in = int(sig['m_in'][k]); end = min(i0 + int(NM.flat_minute(m_in)) - m_in, int(off_[s] + n_[s])); j = np.arange(i0, end)
        if len(j):
            hit[k] = bool((M['h'][j] >= vw[j - a]).any()) if sig['side'][k] == 1 else bool((M['l'][j] <= vw[j - a]).any())
    return dict(n=int(len(hit)), share=float(hit.mean()))


def verdicts(res):
    """Holm at 0.10 over the 6 counted tests (V.holm). PASS = Holm p < 0.10 AND a positive mean net in BOTH halves of 2011-2020 (2011-2015, 2016-2020) AND >= 0.5 trades a week. Same rule as
    squeeze_flip_cvd.verdicts, which hard-codes its own 13 ids (not importable for another family). Each test gets `failed` = what failed, in words."""
    ids = [t for t in TEST_IDS if t in res]; adj = V.holm([res[t]['p'] for t in ids])
    for t, a in zip(ids, adj):
        r = res[t]; r['holm_p'] = float(a); why = []
        if not a < 0.10:
            why.append(f'Holm p {a:.3f} >= 0.10')
        if not all(h is not None and h > 0 for h in r['halves']):
            why.append(f"a half is not positive (2011-15 {r['halves'][0]}, 2016-20 {r['halves'][1]})")
        if not (r['per_week'] is not None and r['per_week'] >= 0.5):
            why.append(f"{r['per_week']} trades a week < 0.5")
        r['PASS'] = not why; r['failed'] = why
    return {t: dict(PASS=res[t]['PASS'], failed=res[t]['failed'], reading=res[t]['reading']) for t in ids}


def run_stage():
    os.makedirs(OUTD, exist_ok=True); rf = os.path.join(OUTD, 'look.json')
    if os.path.exists(rf):
        look = json.load(open(rf))['id']; print(f'reusing look {look} (a rerun after an interruption is not a new look)')
    else:
        look = NM.log_look(len(TEST_IDS), 'row 433: three VWAP ideas tested separately (V1 trend-day pullback to VWAP RTH/Globex, V2 stretch from VWAP fade RTH/Globex, V3 anchored VWAP week-open / prior-extreme bounce); '
                           'net $ per trade, day-block p, Holm 0.10 over 6', f'{NM.START}..{LAST_OK} NQ explore (trade dates 2011-01..2020-12)', script='scripts/edge_plan/vwap_three_ideas.py', family=FAMILY, prereg=PREREG)
        json.dump(dict(id=look), open(rf, 'w'))
    t0 = time.time(); ctx = context(); M, S = ctx['M'], ctx['S']; wlo, whi = ctx['win']; sets, diag = build_all(M, S, ctx['atr'], wlo, whi); res = {}
    for tid in TEST_IDS + REPORTED:
        res[tid] = eval_arm(sets[tid], ctx, M)
    for tid, reg in (('V2_RTH', 'RTH'), ('V2_GLOBEX', 'GLOBEX')):
        res[tid]['reach_vwap'] = reach_rate(M, S, sets[tid], reg)
    parts = verdicts(res); out = dict(look=look, family=FAMILY, tests={t: res[t] for t in TEST_IDS}, reported={t: res[t] for t in REPORTED}, verdicts=parts, diag={k: v for k, v in diag.items()},
                                       note='explore only: a PASS earns one look on 2021-01..2025-05-16 on the user\'s go; V3_BASE = the V3 touch rule on the RTH session VWAP, V3_X_BOTH = X with either role from either side (AMBIG reading); neither is counted')
    json.dump(out, open(os.path.join(OUTD, 'result.json'), 'w'), indent=1, default=float)
    for t in TEST_IDS:
        r = res[t]; s = r['stats']
        print(f"{t:10s} n {s['n']:5d} per_wk {r['per_week']:.2f} net$4 {s['mean_net_base']} net$7 {s['mean_net_stress']} gross$ {s['gross_usd']} p {r['p']:.4f} holm {r['holm_p']:.3f} halves {r['halves']} PASS {r['PASS']} | {r['reading']}" + ('' if r['PASS'] else f" | FAILED: {'; '.join(r['failed'])}"))
        print(f"           by year {s['by_year']}; RTH {s['rth']} Globex {s['globex']}; exits {s['exits']}" + (f"; price reached VWAP before flat: {r['reach_vwap']}" if 'reach_vwap' in r else ''))
    for t in REPORTED:
        s = res[t]['stats']; print(f"reported {t}: n {s['n']} per_wk {res[t]['per_week']:.2f} net$4 {s['mean_net_base']} net$7 {s['mean_net_stress']} p {res[t]['p']:.4f} | {res[t]['reading']}")
    print({t: v['PASS'] for t, v in parts.items()}, f'done {time.time() - t0:.0f}s')


# ------------------------------------------------------------------ stage selftest: synthetic only, no market data, no outcomes
def synth(nsess=100, seed=1, roll_every=42):
    """Row 429's synthetic minute table with WEEKDAY-ALIGNED trade dates (session 0 = a Monday; five sessions a week) and a contract roll every `roll_every` sessions (42 = mid-week, a Wednesday)."""
    M, S = NM.synth_minutes(nsess, seed=seed, roll_every=roll_every); ords = 14004 + (np.arange(nsess) // 5) * 7 + np.arange(nsess) % 5
    M['dm'] = np.repeat(ords, NM.SES_MIN).astype(np.int32); S['ord'] = ords; S['date'] = [str(np.datetime64('1970-01-01') + int(o)) for o in ords]; return M, S


def synth_inputs(M, S):
    B15 = NM.time_bars_full('15m', M, S); return atr_minute(B15, M)


def brute_vwap(h, l, c, v, a, t):
    """Independent (slice-and-sum) VWAP and volume-weighted SD at minute t of an anchor a."""
    p = (h[a:t + 1] + l[a:t + 1] + c[a:t + 1]) / 3.0; w = v[a:t + 1].astype(float); s = w.sum()
    if s <= 0:
        return np.nan, np.nan
    mu = (p * w).sum() / s; return mu, float(np.sqrt(((p - mu) ** 2 * w).sum() / s))


def brute_v1(h, l, c, vw, atr):
    """Independent V1 (plain loops, the prereg sentences): the first minute t, with >= 90 closed minutes before it, >= 90% of those closed on one side of their VWAP, a >= 1 ATR excursion by the far extreme, and t's own near extreme within 0.10 ATR."""
    for t in range(MIN_ELAPSED, len(c)):
        if not (np.isfinite(atr[t]) and np.isfinite(vw[t])):
            continue
        up = sum(1 for s in range(t) if c[s] > vw[s]); dn = sum(1 for s in range(t) if c[s] < vw[s]); eu = max((h[s] - vw[s]) / atr[s] for s in range(t) if np.isfinite(vw[s]) and np.isfinite(atr[s])); ed = max((vw[s] - l[s]) / atr[s] for s in range(t) if np.isfinite(vw[s]) and np.isfinite(atr[s]))
        if up >= ONE_WAY * t and eu >= EXC_ATR and l[t] - vw[t] <= BAND_ATR * atr[t]:
            return t, 1
        if dn >= ONE_WAY * t and ed >= EXC_ATR and vw[t] - h[t] <= BAND_ATR * atr[t]:
            return t, -1
    return -1, 0


def hand_day(kind, n=400, atr=3.0):
    """h, l, c, v, atr of a hand-built session: 'up' = steady climb then a fall back through VWAP, 'down' mirrored, 'two' = oscillation around the open."""
    t = np.arange(n, dtype=float)
    if kind == 'up':
        c = np.where(t < 200, 100 + 0.15 * t, 130 - 0.5 * (t - 200))
    elif kind == 'down':
        c = np.where(t < 200, 100 - 0.15 * t, 70 + 0.5 * (t - 200))
    else:
        c = 100 + 6 * np.sin(t / 7.0)
    return c + 0.2, c - 0.2, c, np.full(n, 100.0), np.full(n, atr)


def _sim(M, S, g, side, a):
    """Independent trade simulation for the wiring check: entry = open of minute g+1, stop = target = a points, time exit after 180 minutes or the flat clock (15:50 for entries 09:30-15:49, else 16:59), session end;
    stop and target in one minute = stop; a later minute opening beyond the stop fills at that open. Returns gross points."""
    si = int(np.searchsorted(S.off.to_numpy(), g, 'right') - 1); last = int(S.off[si] + S.n[si] - 1); m_in = int(M['m'][g]) + 1; flat = 1310 if 930 <= m_in < 1310 else 1379; end = min(g + 1 + min(180, flat - m_in), last + 1)
    e = M['o'][g + 1]; stop, tgt = e - side * a, e + side * a
    for j in range(g + 1, end):
        if j > g + 1 and side * (M['o'][j] - stop) <= 0:
            return side * (M['o'][j] - e)
        if side * ((M['l'][j] if side == 1 else M['h'][j]) - stop) <= 0:
            return -a
        if side * ((M['h'][j] if side == 1 else M['l'][j]) - tgt) >= 0:
            return a
    return side * (M['c'][end - 1] - e)


def selftest():
    res = []

    def chk(name, ok):
        res.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + name)

    def refuses(d):
        try:
            SQ.guard_ord(np.array([NM.day_ord(d)])); return False
        except SystemExit:
            return True
    rg = np.random.default_rng(11)
    chk('guard: a trade-date ordinal after 2020-12-31 is refused (2021-01-04, 2025-05-16), 2020-12-31 accepted; context() guards the minute and 15m arrays', refuses('2021-01-04') and refuses('2025-05-16') and not refuses('2020-12-31') and window_ords()[1] == NM.day_ord('2020-12-31'))
    chk('frozen numbers: 90% / 90 min / 1 ATR / 0.10 ATR; z from 30 min, 95th pct of 60 prior sessions; 15m bars, 12 of them = 180 min; 6 counted tests; RTH signal minutes 09:30..15:48 (entry < 15:50), Globex ..09:29',
        (ONE_WAY, MIN_ELAPSED, EXC_ATR, BAND_ATR, Z_START_MIN, REF_Q, REF_N, TF, HOLD_MIN) == (0.9, 90, 1.0, 0.10, 30, 0.95, 60, 15, 180) and len(TEST_IDS) == 6 and RTH_LAST_SIG == 1308 and GLOBEX_LAST_SIG == 929 and NSLOT == 92)
    # ---- VWAP and its volume-weighted SD against a slice-and-sum brute force
    n = 300; hh = 100 + rg.normal(0, 3, n); ll = hh - np.abs(rg.normal(0, 1, n)); cc = ll + rg.uniform(0, 1, n) * (hh - ll); vv = rg.integers(0, 50, n).astype(float); vv[40:46] = 0; a, e = 37, 250
    vw, sd = anchored_vwap(hh, ll, cc, vv, a, e); bf = np.array([brute_vwap(hh, ll, cc, vv, a, t) for t in range(a, e + 1)])
    chk('VWAP and volume-weighted SD from an anchor minute = a slice-and-sum brute force at every minute (incl. a zero-volume stretch)', np.allclose(vw, bf[:, 0], equal_nan=True) and np.allclose(sd, bf[:, 1], equal_nan=True))
    v0 = np.zeros(n); v0[60:] = 5.0; vw0, _ = anchored_vwap(hh, ll, cc, v0, 40, 100); chk('no volume yet -> NaN, then the first traded minute is its own hlc3', np.isnan(vw0[:20]).all() and abs(vw0[20] - (hh[60] + ll[60] + cc[60]) / 3) < 1e-9)
    # ---- anchors: week open, roll cut, prior-extreme minute, RTH / Globex starts
    Sw = pd.DataFrame(dict(ord=[4, 5, 6, 7, 8, 11, 12, 13, 14, 15, 19, 20, 25, 26], code=list('AAAAA') + list('AB') + list('BBB') + ['B', 'B'] + ['B', 'B']))
    segs, info = week_segments(Sw); chk('week-open anchor: a segment per week (rows 0-4; rows 5-5 cut BEFORE the roll session; rows 10-11 = the Tuesday-first holiday week, anchored at its first session; rows 12-13); info counts weeks / non-Monday firsts / roll cuts',
                                         segs == [(0, 4), (5, 5), (10, 11), (12, 13)] and info == dict(weeks=4, first_not_monday=1, cut_by_roll=1))
    Ms = dict(h=np.full(3 * 1380, 100.0), l=np.full(3 * 1380, 99.0), c=np.full(3 * 1380, 99.5), v=np.full(3 * 1380, 10.0)); Ms['h'][100] = 150; Ms['h'][1000] = 120; Ms['h'][1330] = 140; Ms['h'][1005] = 120; Ms['l'][200] = 50; Ms['l'][1100] = 80; Ms['l'][1300] = 80; Ms['l'][1340] = 20
    S3 = pd.DataFrame(dict(off=[0, 1380, 2760], n=[1380] * 3, first_m=[0] * 3, last_m=[1379] * 3, ord=[100, 101, 104], code=['X', 'X', 'X'])); an, why = prior_extreme_anchors(Ms, S3, 1)
    chk('prior-session RTH extreme anchors: the high is the FIRST max over 09:30-15:59 only (not the 150 overnight, not the 140 after 16:00), the low the first min (80, not the 50 / 20 outside RTH)', an == (1000, 1100) and why == 'ok')
    chk('prior-extreme anchors: none for the first session, a prior session > 4 days earlier, or when the front contract differs (the roll day)', prior_extreme_anchors(Ms, S3, 0)[1] == 'no_prior' and prior_extreme_anchors(Ms, S3.assign(ord=[100, 101, 106]), 2)[1] == 'prior_too_old' and prior_extreme_anchors(Ms, S3.assign(code=['X', 'X', 'Y']), 2)[1] == 'roll'
        and prior_extreme_anchors(Ms, S3, 2)[1] == 'ok')
    Mr, Sr = synth(12, seed=3); (go, vwg, sdg), rth = session_vwaps(Mr, Sr, 4); off = int(Sr.off[4]); b930 = brute_vwap(Mr['h'], Mr['l'], Mr['c'], Mr['v'], off + 930, off + 1100); b0 = brute_vwap(Mr['h'], Mr['l'], Mr['c'], Mr['v'], off, off + 500)
    chk('session anchors: Globex VWAP starts at the first minute (18:00), RTH VWAP at minute 930 (09:30); both equal the brute force', go == off and rth[0] == off + 930 and abs(rth[1][170] - b930[0]) < 1e-9 and abs(vwg[500] - b0[0]) < 1e-9 and abs(rth[2][170] - b930[1]) < 1e-9)
    # ---- V1 on hand-built days
    h, l, c, v, at = hand_day('up'); vw1, _ = anchored_vwap(h, l, c, v, 0, len(c) - 1); t1, s1 = v1_kernel(h, l, c, vw1, at, MIN_ELAPSED, ONE_WAY, EXC_ATR, BAND_ATR)
    chk('V1 up day: one-way up (no minute closes below VWAP), a >= 1 ATR excursion, then the pullback: the FIRST minute whose low is within 0.10 ATR of VWAP, long; the minute before it was further away',
        s1 == 1 and t1 > 200 and l[t1] - vw1[t1] <= 0.3 and l[t1 - 1] - vw1[t1 - 1] > 0.3 and (t1, s1) == brute_v1(h, l, c, vw1, at))
    h2, l2, c2, v2, a2 = hand_day('down'); vw2, _ = anchored_vwap(h2, l2, c2, v2, 0, len(c2) - 1); t2, s2 = v1_kernel(h2, l2, c2, vw2, a2, MIN_ELAPSED, ONE_WAY, EXC_ATR, BAND_ATR)
    chk('V1 down day (mirror): short at the first high within 0.10 ATR of VWAP', s2 == -1 and t2 > 200 and vw2[t2] - h2[t2] <= 0.3 and (t2, s2) == brute_v1(h2, l2, c2, vw2, a2))
    h3, l3, c3, v3, a3 = hand_day('two'); vw3, _ = anchored_vwap(h3, l3, c3, v3, 0, len(c3) - 1)
    chk('V1: a two-sided (oscillating) day gives NO signal', v1_kernel(h3, l3, c3, vw3, a3, MIN_ELAPSED, ONE_WAY, EXC_ATR, BAND_ATR)[0] == -1 and brute_v1(h3, l3, c3, vw3, a3)[0] == -1)
    chk('V1: no signal when the excursion never reaches 1 ATR (ATR 100), none when the touch comes before 90 minutes (cut at 80 minutes), none while ATR is NaN',
        v1_kernel(h, l, c, vw1, np.full(len(c), 100.0), MIN_ELAPSED, ONE_WAY, EXC_ATR, BAND_ATR)[0] == -1 and v1_kernel(h[:80], l[:80], c[:80], vw1[:80], at[:80], MIN_ELAPSED, ONE_WAY, EXC_ATR, BAND_ATR)[0] == -1 and v1_kernel(h, l, c, vw1, np.full(len(c), np.nan), MIN_ELAPSED, ONE_WAY, EXC_ATR, BAND_ATR)[0] == -1)
    chk('V1 causal: cutting the day at the signal minute gives the same signal, cutting one minute before gives none; mutating everything after it changes nothing',
        v1_kernel(h[:t1 + 1], l[:t1 + 1], c[:t1 + 1], vw1[:t1 + 1], at[:t1 + 1], MIN_ELAPSED, ONE_WAY, EXC_ATR, BAND_ATR) == (t1, 1) and v1_kernel(h[:t1], l[:t1], c[:t1], vw1[:t1], at[:t1], MIN_ELAPSED, ONE_WAY, EXC_ATR, BAND_ATR)[0] == -1
        and v1_kernel(np.r_[h[:t1 + 1], h[t1 + 1:] * 3], np.r_[l[:t1 + 1], l[t1 + 1:] * 3], np.r_[c[:t1 + 1], c[t1 + 1:] * 3], vw1, at, MIN_ELAPSED, ONE_WAY, EXC_ATR, BAND_ATR) == (t1, 1))
    ok = True; nsig = 0
    for k in range(60):                                    # kernel vs the independent loop on random trending / choppy days
        n_ = 260; drift = rg.choice([0.0, 0.12, -0.12, 0.3]); cc_ = 100 + np.cumsum(rg.normal(drift, 0.8, n_)); hh_ = cc_ + np.abs(rg.normal(0, 0.4, n_)); ll_ = cc_ - np.abs(rg.normal(0, 0.4, n_)); vv_ = rg.integers(1, 60, n_).astype(float); aa_ = np.full(n_, rg.uniform(1.5, 6.0))
        vv1_, _ = anchored_vwap(hh_, ll_, cc_, vv_, 0, n_ - 1); ok &= v1_kernel(hh_, ll_, cc_, vv1_, aa_, MIN_ELAPSED, ONE_WAY, EXC_ATR, BAND_ATR) == brute_v1(hh_, ll_, cc_, vv1_, aa_); nsig += brute_v1(hh_, ll_, cc_, vv1_, aa_)[0] >= 0
    chk(f'V1 kernel = the independent brute-force loop on 60 random days (trending up / down / flat / strong drift; {nsig} of them carry a signal)', ok and nsig >= 3)
    # ---- V2: percentile of PRIOR sessions only, z, fade direction
    Zt = rg.normal(0, 1.5, (200, 8)); Zt[rg.random((200, 8)) < 0.3] = np.nan; Qt = slot_quantile(Zt); ok = True
    for i in (10, 29, 30, 31, 90, 199):
        prev = np.abs(Zt[max(0, i - REF_N):i]); ref = np.array([np.quantile(prev[:, j][np.isfinite(prev[:, j])], REF_Q) if np.isfinite(prev[:, j]).sum() >= REF_MIN else np.nan for j in range(8)]); ok &= bool(np.allclose(Qt[i], ref, equal_nan=True))
    Z2 = Zt.copy(); Z2[90, 3] = 99.0; Q2 = slot_quantile(Z2)
    chk('V2 percentile: = the 95th pct of |z| over the prior up-to-60 sessions at the same slot (>= 30 defined), brute-forced; STRICTLY prior (changing row 90 leaves Q[90] and everything before unchanged, moves a later row)',
        ok and np.allclose(Qt[:91], Q2[:91], equal_nan=True) and not np.allclose(Qt[91:, 3], Q2[91:, 3], equal_nan=True))
    zr = np.array([0, 3.0, -4.0, 2.0, 5.0, -1.0, 0.0, np.nan]); qr = np.array([1.0, 2.5, 2.0, 3.0, 4.0, 2.0, 1.0, 1.0]); okm = np.array([False, True, True, True, True, True, True, True])
    chk('V2 pick: first slot per side with |z| >= q (slot 1 +3 >= 2.5 -> SHORT back toward VWAP; slot 2 -4 -> LONG); slot 4 (+5) is the second ABOVE signal and is not taken; outside the regime window, NaN z or z == 0 never fires',
        v2_pick(zr, qr, okm) == [(1, -1), (2, 1)] and v2_pick(zr, qr, np.array([False, False, False, True, True, False, False, False])) == [(4, -1)] and v2_pick(np.zeros(8), np.ones(8), okm) == [])
    # ---- V3 touch machine on a constant anchor (A = 100, ATR 5: band +-0.5, excursion 5)
    def run3(cl, lo_=None, hi_=None, **kw):
        cl = np.asarray(cl, float); lo = cl - 0.2 if lo_ is None else np.asarray(lo_, float); hi = cl + 0.2 if hi_ is None else np.asarray(hi_, float); ti, sd_ = touches(hi, lo, cl, np.full(len(cl), 100.0), np.full(len(cl), 5.0), **kw); return list(zip(ti.tolist(), sd_.tolist()))
    p = [100, 96, 94, 97, 99.8, 100, 100.2, 99.9, 94, 97, 100.1, 106, 103, 100.3, 100, 100.2]                # below (94) -> touch from below at 4 -> short; stays at 100 (no fresh excursion) -> nothing; 94 again -> touch at 10 -> short; 106 -> touch at 13 -> long
    chk('V3 touch: needs a FRESH >= 1 ATR excursion: from below -> bounce down (short) at idx 4, none while price sits at the anchor, a new excursion re-arms (short at 10, long at 13 from above)', run3(p) == [(4, -1), (10, -1), (13, 1)])
    chk('V3 side flags: a resistance-only anchor (short only) skips the from-above touch but the touch still resets the arms; a support-only anchor (long only) keeps only that one', run3(p, allow_long=False) == [(4, -1), (10, -1)] and run3(p, allow_short=False) == [(13, 1)])
    chk('V3: a touch inside 1 ATR only (no excursion) never fires; the touch band is the minute RANGE (a wick reaching 100.4 touches with close 98)', run3([100, 98, 98.5, 99.0, 100.0]) == [] and run3([100, 94, 94, 98, 98], hi_=[100.2, 94.2, 94.2, 98.2, 100.4]) == [(4, -1)])
    p2 = [106, 90, 90, 94, 99.9]; lo2 = np.array(p2) - 0.2; hi2 = np.array(p2) + 0.2
    chk('V3: price gapping THROUGH the anchor (106 -> 90, no minute in the band) disarms the far side: the later approach from below (new excursion at 90) shorts, there is no spurious long', run3(p2, lo2, hi2) == [(4, -1)])
    cz = np.array([100, 94, 96, 99.8, 100]); chk('V3 causal: the touch signal at minute t does not change when everything after t is replaced', run3(cz) == run3(np.r_[cz[:4], 500, -500]) == [(3, -1)])
    # ---- pipeline on a synthetic market (100 weekday-aligned sessions, rolls at sessions 42 and 84 = mid-week)
    M, S = synth(100, seed=7, roll_every=42); atr = synth_inputs(M, S); wlo, whi = int(S.ord.min()), int(S.ord.max()); sets, diag = build_all(M, S, atr, wlo, whi)
    cnt = {k: int(len(v['dm'])) for k, v in sets.items()}; print('  synthetic signal counts:', cnt, '| week info', diag['weeks'], '| x skips', diag['x_skip'])
    chk('synthetic pipeline: V2 (both regimes), V3 week-open, V3 prior-extreme and the baseline all produce signals (the causality / roll checks below are not vacuous)', all(cnt[k] > 0 for k in ('V2_RTH', 'V2_GLOBEX', 'V3_W', 'V3_X', 'V3_BASE')))
    ok = all(((s['dm'][:-1] < s['dm'][1:]) | ((s['dm'][:-1] == s['dm'][1:]) & (s['m_in'][:-1] <= s['m_in'][1:]))).all() for s in sets.values() if len(s['dm']) > 1) and all(len(s['i0']) == len(s['dm']) == len(s['g']) for s in sets.values())
    chk('signal containers are sorted by (trade date, entry minute) (the sequencer needs chronological input); entry = the minute after the signal minute (i0 = g + 1, m_in = m + 1) for every set',
        ok and all(((s['i0'] == s['g'] + 1) & (s['m_in'] == M['m'][s['g']].astype(int) + 1)).all() for s in sets.values()))
    v2r, v2g = sets['V2_RTH'], sets['V2_GLOBEX']; chk('regime windows: V2-RTH entries 09:45..15:45 on 15m closes at >= 09:30 + 30 min (m_in 960..1305, multiples of 15), V2-Globex entries <= 09:30 (m_in 30..930); V1 / base RTH signals are 09:30..15:48 minutes, V1-Globex <= 09:29',
        (v2r['m_in'] >= 960).all() and (v2r['m_in'] <= 1305).all() and (v2r['m_in'] % 15 == 0).all() and (v2g['m_in'] >= 30).all() and (v2g['m_in'] <= 930).all() and (v2g['m_in'] % 15 == 0).all()
        and ((sets['V3_BASE']['m_in'] - 1 >= RTH_START) & (sets['V3_BASE']['m_in'] - 1 <= RTH_LAST_SIG)).all())
    # V2 against a slice-and-sum recomputation of z and of the prior-60-session percentile (independent of anchored_vwap / slot_quantile)
    so, sn = S.off.to_numpy(), S.n.to_numpy(); ok = True; nchk = 0
    for name, st_m in (('V2_RTH', RTH_START), ('V2_GLOBEX', 0)):
        sg = sets[name]
        for k in np.linspace(0, len(sg['g']) - 1, min(8, len(sg['g']))).astype(int):
            g = int(sg['g'][k]); si = int(np.searchsorted(so, g, 'right') - 1); slot = (int(M['m'][g]) + 1) // TF

            def zat(s_):
                gg = int(so[s_]) + TF * slot - 1; a_ = int(so[s_]) + st_m; mu, sd_ = brute_vwap(M['h'], M['l'], M['c'], M['v'], a_, gg); return (M['c'][gg] - mu) / sd_ if sd_ > 0 else np.nan
            z0 = zat(si); ref = np.array([abs(zat(s_)) for s_ in range(max(0, si - REF_N), si)]); ref = ref[np.isfinite(ref)]; q0 = np.quantile(ref, REF_Q) if len(ref) >= REF_MIN else np.nan
            ok &= bool(np.isfinite(q0) and abs(z0) >= q0 and np.sign(z0) == -sg['side'][k]); nchk += 1
    chk(f'V2 signals ({nchk} sampled, both regimes): z = (close - VWAP) / volume-weighted SD, |z| >= the 95th pct of |z| at the same slot over the 60 PRIOR sessions (recomputed by slice-and-sum), and the trade is toward VWAP (z > 0 -> short)', ok and nchk > 0)
    # V3-X: each signal sits in a session with a valid prior-extreme anchor on the same contract
    xs = sets['V3_X']; sess_x = np.searchsorted(so, xs['g'], 'right') - 1
    chk('roll handling: V3-X has no signal on the two roll days (sessions 42, 84: prior session on another contract), and the diagnostics count exactly those two skips; the week of session 42 is cut to sessions 40-41 and its VWAP never reaches a minute of the new contract',
        not np.isin(sess_x, [42, 84]).any() and diag['x_skip'].get('roll') == 2 and (40, 41) in week_segments(S)[0] and (80, 83) in week_segments(S)[0]
        and not np.isin(np.searchsorted(so, sets['V3_W']['g'], 'right') - 1, [42, 43, 44, 84]).any())
    # V3 signals vs an independent recomputation: the anchored VWAP from the anchor to the signal minute (slice-and-sum), the minute range meets VWAP +- 0.10 ATR, an earlier minute was >= 1 ATR away on the side price came from
    def v3_ok(a, g, side):
        vw, _ = anchored_vwap(M['h'], M['l'], M['c'], M['v'], a, g); t_ = vw[-1]; bf_ = brute_vwap(M['h'], M['l'], M['c'], M['v'], a, g)[0]; A_ = atr[a:g + 1]
        ex = ((M['h'][a:g + 1] - vw) / A_) if side == 1 else ((vw - M['l'][a:g + 1]) / A_)
        return bool(abs(t_ - bf_) < 1e-9 and M['h'][g] >= t_ - BAND_ATR * atr[g] and M['l'][g] <= t_ + BAND_ATR * atr[g] and np.nanmax(ex[:-1]) >= EXC_ATR)
    segs_, _i = week_segments(S); okw = True; okx = True; nw = nx = 0
    for g_, s_ in list(zip(sets['V3_W']['g'], sets['V3_W']['side']))[:40]:
        si_ = int(np.searchsorted(so, g_, 'right') - 1); a_ = int([int(S.off[x]) for x, y in segs_ if x <= si_ <= y][0]); okw &= v3_ok(a_, int(g_), int(s_)); nw += 1
    for g_, s_ in list(zip(xs['g'], xs['side']))[:40]:
        si_ = int(np.searchsorted(so, g_, 'right') - 1); anc_, _w = prior_extreme_anchors(M, S, si_); okx &= v3_ok(int(anc_[0] if s_ == -1 else anc_[1]), int(g_), int(s_)); nx += 1      # high anchor -> short only, low anchor -> long only
    chk(f'V3 signals vs an independent recomputation ({nw} week-open, {nx} prior-extreme): VWAP from the anchor = slice-and-sum, the signal minute meets the 0.10 ATR band, an earlier minute was >= 1 ATR away on the side price came from; X shorts come from the HIGH anchor, longs from the LOW anchor', okw and okx and nw > 20 and nx > 20)
    # entry at the next minute's open, symmetric exit, flat clock: the real walker vs an independent simulation on every kind of set
    ok = True; nsim = 0
    for name in ('V2_RTH', 'V2_GLOBEX', 'V3_W', 'V3_X', 'V3_BASE'):
        sg = take_n(sets[name], 40); R = SQ.walk(sg, M); gs, _, _ = SQ.pick_side(sg, R)
        for k in range(len(sg['g'])):
            ok &= abs(gs[k] - _sim(M, S, int(sg['g'][k]), int(sg['side'][k]), float(sg['atr'][k]))) < 1e-9; nsim += 1
    chk(f'trade wiring ({nsim} signals): gross points of the real walker = an independent simulation (entry = open of the minute after the signal, stop = target = 1 ATR at the signal, 180-minute / flat-clock time exit, stop first when both, gap at the open fills at it)', ok and nsim > 100)
    gm = np.array([int(S.off[10]) + 1299, int(S.off[10]) + 100, int(S.off[10]) + 1329, int(S.off[10]) + 1379, int(S.off[10]) + 1378]); sgx, dr = make_sig(M, S, atr, gm, np.ones(5, np.int8), wlo, whi); span = (sgx['i1'] - sgx['i0']).tolist()
    chk('flat clock / path bounds (sorted by entry minute): entry 100 -> 180 min (12 bars), entry minute 1300 (15:40 ET) -> 10 min to the 15:50 flat, entry 1330 (16:10) -> 49 min to 16:59; the last two minutes of the session have no entry / no path and are dropped',
        sorted(sgx['m_in'].tolist()) == [101, 1300, 1330] and span == [180, 10, 49] and dr['after_16_58'] + dr['no_path'] == 2)
    # causality of the whole pipeline: mutate every minute after t, rebuild ATR and every signal, compare everything at or before t
    t = int(S.off[60]) + 700; M2 = {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in M.items()}
    for k in ('o', 'h', 'l', 'c'):
        M2[k][t + 1:] = M2[k][t + 1:] * 1.31 + 7.0 * np.sin(np.arange(len(M2[k]) - t - 1))
    M2['v'][t + 1:] = M2['v'][t + 1:] * 2 + 3; M2['h'] = np.maximum(M2['h'], np.maximum(M2['o'], M2['c'])); M2['l'] = np.minimum(M2['l'], np.minimum(M2['o'], M2['c'])); atr2 = synth_inputs(M2, S); sets2, _ = build_all(M2, S, atr2, wlo, whi)
    same = lambda a, b: len(a['g']) == len(b['g']) and (a['g'] == b['g']).all() and (a['side'] == b['side']).all() and np.allclose(a['atr'], b['atr'])        # noqa: E731
    cut = lambda s: {k: v[s['g'] <= t] for k, v in s.items()}                                                                                            # noqa: E731
    chk('causality (whole pipeline): mutating every minute after t (and rebuilding the 15m ATR) leaves every signal at or before t unchanged in all 8 sets (same minutes, sides, ATR), while later signals do change',
        all(same(cut(sets[k]), cut(sets2[k])) for k in sets) and any(not same(sets[k], sets2[k]) for k in sets) and sum(len(cut(sets[k])['g']) for k in sets) > 20)
    # V1 inside the pipeline: a hand-built trend day injected into session 50 (RTH), found at the brute-force minute, and only there
    M3 = {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in M.items()}; off = int(S.off[50]); tt = np.arange(NM.SES_MIN - RTH_START, dtype=float); cl = M3['c'][off + RTH_START - 1] + np.where(tt < 200, 0.4 * tt, 80 - 0.9 * (tt - 200))
    sl = slice(off + RTH_START, off + NM.SES_MIN); M3['c'][sl] = cl; M3['o'][sl] = np.r_[M3['c'][off + RTH_START - 1], cl[:-1]]; M3['h'][sl] = np.maximum(M3['o'][sl], cl) + 0.2; M3['l'][sl] = np.minimum(M3['o'][sl], cl) - 0.2; M3['v'][sl] = 100.0
    atr3 = synth_inputs(M3, S); sets3, _ = build_all(M3, S, atr3, wlo, whi); ar = off + RTH_START; e = off + RTH_LAST_SIG; vwx, _ = anchored_vwap(M3['h'], M3['l'], M3['c'], M3['v'], ar, e); tb, sb = brute_v1(M3['h'][ar:e + 1], M3['l'][ar:e + 1], M3['c'][ar:e + 1], vwx, atr3[ar:e + 1])
    gv = sets3['V1_RTH']['g'][sets3['V1_RTH']['dm'] == S.ord[50]]
    chk('V1 in the pipeline: the injected trend-then-pullback day (session 50) yields exactly one V1-RTH signal, at the brute-force minute, long; one signal per session at most in any set',
        tb > 0 and sb == 1 and len(gv) == 1 and int(gv[0]) == ar + tb and all(np.bincount(np.searchsorted(so, sets3[k]['g'], 'right') - 1).max(initial=0) <= 1 for k in ('V1_RTH', 'V1_GLOBEX')))
    # ---- statistics plumbing (run-stage code paths on the SYNTHETIC market: eval_arm, reach_rate, verdicts; the real run is never called here)
    old_w = SQ.WINDOWS['S']; SQ.WINDOWS['S'] = (str(S.date.iloc[0]), str(S.date.iloc[-1]))
    try:
        ctx_s = dict(SA=SQ.session_arrays(S)); r_all = {t: eval_arm(sets[t], ctx_s, M) for t in TEST_IDS + REPORTED}; rr = reach_rate(M, S, sets['V2_RTH'], 'RTH'); rg_ = reach_rate(M, S, sets['V2_GLOBEX'], 'GLOBEX'); vv_ = verdicts(r_all)
    finally:
        SQ.WINDOWS['S'] = old_w
    st_ = r_all['V2_RTH']['stats']; ok_stat = all(0 <= r_all[t]['p'] <= 1 and r_all[t]['stats']['n'] <= r_all[t]['unsequenced']['n'] for t in r_all) and 0 <= rr['share'] <= 1 and 0 <= rg_['share'] <= 1 and set(vv_) == set(TEST_IDS) and r_all['V3_W']['stats']['n'] > 0
    chk(f"run-stage plumbing on the synthetic market: every arm gets stats (n sequenced <= n signals, p in [0,1], exits, halves, years, RTH / Globex), the V2 reach-VWAP share is a share, verdicts name every test (V2-RTH here: n {st_['n']}, reach {rr['share']:.2f})", ok_stat)
    # ---- statistics plumbing
    chk('Holm over 6: p = .001 .01 .02 .03 .5 .9 -> .006 .05 .08 .09 1.0 1.0 (V.holm); cost $4 base / $7 stress; 1 ATR break-even',
        np.allclose(V.holm([0.001, 0.01, 0.02, 0.03, 0.5, 0.9]), [0.006, 0.05, 0.08, 0.09, 1.0, 1.0]) and LA.net_usd(10, 1, LA.SLIP_BASE) == 16.0 and LA.net_usd(10, 1, LA.SLIP_STRESS) == 13.0)
    mk = lambda p, hv, pw: dict(p=p, halves=hv, per_week=pw, reading='r')                                                                                  # noqa: E731
    vd = verdicts(dict(V1_RTH=mk(0.001, [1.0, 2.0], 1.0), V1_GLOBEX=mk(0.001, [1.0, -2.0], 1.0), V2_RTH=mk(0.001, [1.0, 2.0], 0.3), V2_GLOBEX=mk(0.04, [1.0, 2.0], 1.0), V3_W=mk(0.5, [1.0, 2.0], 1.0), V3_X=mk(0.9, [None, 2.0], 1.0)))
    chk('verdict: PASS needs Holm < 0.10 AND both halves positive AND >= 0.5 a week; each failure is named (one test per failure kind)',
        vd['V1_RTH']['PASS'] and not vd['V1_GLOBEX']['PASS'] and 'half' in vd['V1_GLOBEX']['failed'][0] and not vd['V2_RTH']['PASS'] and '< 0.5' in vd['V2_RTH']['failed'][0] and not vd['V2_GLOBEX']['PASS'] and 'Holm' in vd['V2_GLOBEX']['failed'][0]
        and len(vd['V3_X']['failed']) == 2)
    sd0 = dict(dm=np.zeros(0, np.int32), m_in=np.zeros(0, np.int32), side=np.zeros(0, np.int8), i0=np.zeros(0, np.int64), i1=np.zeros(0, np.int64), atr=np.zeros(0), occ=np.zeros(0), g=np.zeros(0, np.int64)); sge, _ = make_sig(M, S, atr, np.zeros(0, np.int64), np.zeros(0, np.int8), wlo, whi)
    chk('an empty signal set is handled (make_sig and the counters return zero rows, no crash)', len(sge['dm']) == 0 and SQ.count_row(sge, np.arange(5), 'x')['signals'] == 0 and sd0['dm'].shape == (0,))
    print(f'{sum(res)}/{len(res)} checks passed'); sys.exit(0 if all(res) else 1)


def take_n(sig, n):
    """The first n signals of a container (for the wiring check)."""
    return {k: (v[:n] if isinstance(v, np.ndarray) and len(v) == len(sig['dm']) else v) for k, v in sig.items()}


if __name__ == '__main__':
    stage = sys.argv[1] if len(sys.argv) > 1 else ''
    {'selftest': selftest, 'dry': dry, 'run': run_stage}.get(stage, lambda: sys.exit('usage: vwap_three_ideas.py selftest | dry | run'))()
