"""Row 430: Bollinger squeeze, delta flip, CVD divergence, on price alone and at levels / with setups. FROZEN plan: docs/SQUEEZE_DELTA_FLIP_CVD_PREREG_20261209.md (family squeeze_flip_cvd_20261209).
Explore only: nothing after 2020-12-31 is ever read (hard guard). Reuses (hr-022, no re-implementation): row 429's minute-bar cache, time-bar aggregation, ATR, flat clock, trade walk (cv-030 gap fills), one-position sequencer
and look bridge pattern (next_move_seq.py); row 428's touch episodes (scratch/edge_plan/level_touch_measures/episodes.parquet); row 427's cost / day-vector / day-block p (level_absorb.py); the setups' own historical replays
for Part G (break and run = row 325: range_traverse.events + globex_break_run.trades; strong open = row 304: opening_half_hour_vault.table / rule_events IN_BEFORE). Never reads active_setups or any live / forward log.
Built to the prereg body + ADDENDUM 1 (squeeze = Bollinger inside Keltner >= 3 bars, fire on the RELEASE bar with the TTM momentum sign; Part G gate = squeeze ON or <= 2 bars after release; F-20 needs the bar's own sign; F / C entries 2 s after the 500V bar end on ticks; C = completed-swing-pivot divergence with a 3-bar confirmation).
Any resolved ambiguity is marked `AMBIG:` and listed in the hand-off report.
Stages (argv[1]):  selftest  synthetic checks only.   dry  OUTCOME-FREE counts per counted test (signals, trades possible, per week, by year, RTH vs Globex) + replay event checks.
                   run  logs ONE EXPLORE look (13 tests) BEFORE reading any outcome, then every part, Holm over 13, reported-only arms, JSON report. (NOT RUN BY ITS AUTHOR.)
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/squeeze_flip_cvd.py <stage>"""
import json
import os
import subprocess
import sys
import time

import numba as nb
import numpy as np
import pandas as pd
import pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import next_move_seq as NM  # noqa: E402  (row 429: minute cache, aggregation, ATR, flat clock, trade walk, sequencer)
import level_absorb as LA  # noqa: E402  (row 427: net_usd / day_vec / boot_p / roll_delta)

V = LA.V; ST = NM.ST; REPO = NM.REPO
FAMILY, PREREG = 'squeeze_flip_cvd_20261209', 'docs/SQUEEZE_DELTA_FLIP_CVD_PREREG_20261209.md'
OUTD = os.path.join(REPO, 'scratch', 'edge_plan', 'squeeze_flip_cvd'); EPIS = os.path.join(REPO, 'scratch', 'edge_plan', 'level_touch_measures', 'episodes.parquet')
LAST_OK, S_FIRST, P_FIRST = NM.LAST_OK, '2011-01-01', '2016-10-03'          # hard guard / Part S first trade date / Parts G, F, C first trade date (500V bars + row 428's build window start)
BB_N, BB_K, KC_N, KC_M = 20, 2.0, 20, 1.5                                    # textbook TTM band settings (the only fixed numbers the prereg allows)
MIN_SQ, GATE_AFTER = 3, 2                                                 # Addendum 1: squeeze ON for >= 3 bars; Part G gate = a 15m squeeze ON or within 2 bars (30 min) after its release
VOLZ_Q, VOLZ_N, VOLZ_MIN = 0.70, 250, 30                                     # AMBIG: S2 threshold = 70th pct of the prior up-to-250 breakout bars' volume z, needs >= 30 of them (hr-003 floor used in the repo)
FLIP_AFTER, DIV_W, PIV_K, CONF_BARS, FLIP_HOLD_TF = 3, 60, 3, 3, 15             # level flip window (bars after the touch bar), divergence look-backs, 15m = the F / C exit timeframe
RTH_LO, RTH_HI, RTH_SEG = 930, 1320, 930                                     # reporting RTH = entry minute 09:30..15:59 (since 18:00); CVD segments reset at 09:30 (minute 930) and at the 18:00 session open
SEED, PLACEBO_REPS, SEL_REPS, NULL_SEEDS = NM.SEED, 200, 2500, 40
TEST_IDS = [f'S_{tf}_{v}' for tf in ('4h', '1h', '15m') for v in ('S1', 'S2')] + ['G_BREAK', 'G_OPEN', 'F_LEVEL_BAR', 'F_LEVEL_20', 'F_ANY_20', 'C_LEVEL', 'C_ANY']
assert len(TEST_IDS) == 13


def day_ord(d):
    return NM.day_ord(d)


def ord_date(o):
    return str(np.datetime64('1970-01-01') + int(o))


def guard_ord(dm):
    """Hard guard on arrays of trade-date ordinals: nothing after 2020-12-31."""
    if len(dm) and int(np.max(dm)) > day_ord(LAST_OK):
        sys.exit(f'a date after {LAST_OK} reached the data path: refused')


def log_look(tests, label, window):
    payload = {'family': FAMILY, 'dataWindow': window, 'kind': 'EXPLORE', 'tests': tests, 'label': label, 'script': 'scripts/edge_plan/squeeze_flip_cvd.py', 'prereg': PREREG,
               'commit': subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=REPO, capture_output=True, text=True).stdout.strip()}
    r = subprocess.run(['node', os.path.join(REPO, 'scripts', 'msm', 'log_look.mjs'), json.dumps(payload)], cwd=REPO, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f'look not logged: {r.stderr}')
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


# ------------------------------------------------------------------ Bollinger / Keltner squeeze on time bars (row 429's bars); every value at bar t uses bars <= t only
def seg_ids(code_id):
    """Contract segment id (increments when the front contract changes between consecutive bars)."""
    return np.r_[0, np.cumsum(code_id[1:] != code_id[:-1])].astype(np.int64)


def window_ok(seg, n):
    """True where the n bars ending at each bar are all one contract (a band window never spans a roll gap; the NaN rows are skipped by the percentile)."""
    return (np.arange(len(seg)) - np.searchsorted(seg, seg, 'left') + 1) >= n


def atr_n(B, n):
    """Simple-mean ATR of length n via row 429's atr_series (its length is a module global, set for this call only)."""
    old = NM.ATR_N; NM.ATR_N = n
    try:
        return NM.atr_series(B)[0]
    finally:
        NM.ATR_N = old


def prior_q(x, n, q, minp):
    """Rolling quantile of the PRIOR n values only (shifted one): the value at t never sees x[t] (hr-003)."""
    return pd.Series(np.asarray(x, float)).shift(1).rolling(n, min_periods=minp).quantile(q).to_numpy()


@nb.njit(cache=False)
def run_lengths(on):
    r = np.zeros(len(on), np.int64)
    for t in range(len(on)):
        r[t] = (r[t - 1] + 1 if t > 0 else 1) if on[t] else 0
    return r


def release_bars(on, valid, min_sq):
    """The first bar that is not ON (bands valid) right after a run of >= min_sq ON bars."""
    return (~on) & valid & np.r_[False, on[:-1]] & (np.r_[0, run_lengths(on)[:-1]] >= min_sq)


def squeeze_series(B, min_sq=MIN_SQ):
    """Part S chain on one timeframe's bar dict (keys o h l c code_id), Addendum 1: squeeze ON = Bollinger(20, 2 SD) entirely inside Keltner(20, 1.5 x ATR20 of the same timeframe); no width filter. AMBIG: Bollinger SD is
    the population SD (ddof 0, Bollinger's own); the Keltner centre is the 20-bar SMA = the Bollinger midline (textbook TTM), so 'inside' = 2 SD < 1.5 ATR20. A run of >= min_sq ON bars is a squeeze; `end` = the RELEASE bar =
    the first bar that is not ON after such a run (its bands valid); fire = the release bar, direction = sign(close - 20-bar midline) (TTM momentum sign; a close exactly on the midline does not fire). `onn` = ON with a
    run of >= min_sq so far (Part G's 'squeeze is ON')."""
    c = B['c'].astype(float); mid = pd.Series(c).rolling(BB_N).mean().to_numpy(); sd = pd.Series(c).rolling(BB_N).std(ddof=0).to_numpy(); ok = window_ok(seg_ids(B['code_id']), BB_N) & np.isfinite(mid)
    mid, sd = np.where(ok, mid, np.nan), np.where(ok, sd, np.nan); ub, lb = mid + BB_K * sd, mid - BB_K * sd; a20 = atr_n(B, KC_N); uk, lk = mid + KC_M * a20, mid - KC_M * a20
    with np.errstate(invalid='ignore'):
        on = (ub < uk) & (lb > lk)
    rl = run_lengths(on); end = release_bars(on, np.isfinite(ub), min_sq); dirn = np.sign(c - mid)
    return dict(on=on, rl=rl, onn=on & (rl >= min_sq), end=end, fire=np.where(end & (dirn != 0), dirn, 0).astype(np.int8), ub=ub, lb=lb, mid=mid, a20=a20)


def s2_mask(fire, volz):
    """S2 = a fire bar whose volume z (same clock slot, prior 20 sessions: row 429's feature column 4) >= the 70th percentile of the volume z of the PRIOR up-to-250 fire bars (fires of either side, strictly earlier)."""
    fi = np.flatnonzero(fire != 0); vz = np.asarray(volz, float)[fi]; q = prior_q(vz, VOLZ_N, VOLZ_Q, VOLZ_MIN); m = np.zeros(len(fire), bool); m[fi] = np.isfinite(vz) & np.isfinite(q) & (vz >= q); return m


def last_end_index(end):
    """Index of the most recent squeeze-end bar at or before each bar (-1 = none)."""
    return np.maximum.accumulate(np.where(end, np.arange(len(end)), -1))


# ------------------------------------------------------------------ trade walk: row 429's symmetric walker for the primary exit; an asymmetric twin only for the reported 2 ATR arm
@nb.njit(cache=False)
def trade_gen(o, h, l, c, i0, i1, a_stop, a_tgt, side):
    """NM.trade_min with separate stop / target distances (a_tgt == a_stop reproduces it exactly: selftest). Stop and target in one minute = STOP; a gap through the stop at a later open fills at that open (cv-030)."""
    if i1 <= i0:
        return 0.0, -1, NM.X_NONE
    e = o[i0]; stop = e - side * a_stop; tgt = e + side * a_tgt
    for j in range(i0, i1):
        if j > i0 and side * (o[j] - stop) <= 0:
            return side * (o[j] - e), j, NM.X_STOP
        adv = l[j] if side == 1 else h[j]; fav = h[j] if side == 1 else l[j]
        if side * (adv - stop) <= 0:
            return -a_stop, j, NM.X_STOP
        if side * (fav - tgt) >= 0:
            return a_tgt, j, NM.X_TGT
    return side * (c[i1 - 1] - e), i1 - 1, NM.X_TIME


@nb.njit(cache=False)
def batch_sym(o, h, l, c, i0, i1, A, gu, ju, xu, gd, jd, xd):
    for k in range(len(i0)):
        gu[k], ju[k], xu[k] = NM.trade_min(o, h, l, c, i0[k], i1[k], A[k], 1)
        gd[k], jd[k], xd[k] = NM.trade_min(o, h, l, c, i0[k], i1[k], A[k], -1)


@nb.njit(cache=False)
def batch_asym(o, h, l, c, i0, i1, A, tm, gu, ju, xu, gd, jd, xd):
    for k in range(len(i0)):
        gu[k], ju[k], xu[k] = trade_gen(o, h, l, c, i0[k], i1[k], A[k], A[k] * tm, 1)
        gd[k], jd[k], xd[k] = trade_gen(o, h, l, c, i0[k], i1[k], A[k], A[k] * tm, -1)


def walk(sig, M, tgt_mult=1.0):
    """Both directions of every signal on the minute table (the real side is picked by the caller; the placebo picks at random). Returns arrays gu / gd (points), exit clocks eu / ed (minutes since the 18:00 open,
    -1 = no path), exit codes xu / xd."""
    k = len(sig['dm']); r = dict(gu=np.zeros(k), ju=np.zeros(k, np.int64), xu=np.zeros(k, np.int8), gd=np.zeros(k), jd=np.zeros(k, np.int64), xd=np.zeros(k, np.int8)); A = sig['atr'].astype(np.float64)
    if tgt_mult == 1.0:
        batch_sym(M['o'], M['h'], M['l'], M['c'], sig['i0'], sig['i1'], A, r['gu'], r['ju'], r['xu'], r['gd'], r['jd'], r['xd'])
    else:
        batch_asym(M['o'], M['h'], M['l'], M['c'], sig['i0'], sig['i1'], A, float(tgt_mult), r['gu'], r['ju'], r['xu'], r['gd'], r['jd'], r['xd'])
    m = M['m'].astype(np.float64)
    for s in ('u', 'd'):
        r['e' + s] = np.where(r['j' + s] >= 0, m[np.maximum(r['j' + s], 0)] + 1, -1.0)
    return r


def pick_side(sig, R, side=None):
    """Gross points / exit clock / exit code of each signal in direction `side` (default the signal's own)."""
    s = sig['side'] if side is None else side; up = s == 1
    return np.where(up, R['gu'], R['gd']), np.where(up, R['eu'], R['ed']), np.where(up, R['xu'], R['xd'])


def sequence_mask(sig, ex, cand=None):
    """One position at a time per session (row 429's sequencer) in time order: signals must be sorted by (dm, entry minute)."""
    cand = np.ones(len(sig['dm']), bool) if cand is None else cand
    return NM.sequence(cand, sig['dm'].astype(np.int32), sig['m_in'].astype(np.float64), ex.astype(np.float64))


def time_order(sig):
    """Order of signals by (trade date, entry minute, original position): the sequencer needs chronological input."""
    return np.lexsort((np.arange(len(sig['dm'])), sig['m_in'], sig['dm']))


def take(sig, ix):
    return {k: v[ix] if isinstance(v, np.ndarray) and len(v) == len(sig['dm']) else v for k, v in sig.items()}


# ------------------------------------------------------------------ signal containers: dm (trade-date ordinal), m_in (signal / entry minute since 18:00), side, atr (points), occ (outcome-free occupancy end: minute the trade is certainly over)
# minute-path signals (Part S) carry i0 / i1 (minute-table path); tick signals (Parts F, C: Addendum 1) carry sec (signal bar end, seconds since 18:00) and hend (time-exit second)
def sig_from_time_bars(B, idx, side, sess_last):
    """Part S: entry = the open of the minute that starts at the signal bar's close (cv-118); path / bounds exactly row 429's min_bounds (12 bars, flat clock, session end)."""
    i0, i1 = NM.min_bounds(B, idx, sess_last[idx]); return dict(dm=B['dm'][idx].astype(np.int32), m_in=B['m_end'][idx].astype(np.int32), side=np.asarray(side, np.int8), i0=i0, i1=i1, atr=B['atr'][idx].astype(np.float64),
                                                                occ=(B['m_end'][idx] + (i1 - i0)).astype(np.float64), bar=idx)


def session_arrays(S):
    S = S.sort_values('ord'); return dict(ord=S.ord.to_numpy(np.int64), off=S.off.to_numpy(np.int64))


def atr_asof(B15, dm, m_in):
    """ATR14 of the last 15m bar whose CLOSE is at or before minute m_in (row 429's convention: bars continue across sessions; a bar more than 4 days old, or an ATR under the data floor, = no signal)."""
    key = B15['dm'].astype(np.int64) * 10000 + B15['m_end'].astype(np.int64); j = np.searchsorted(key, np.asarray(dm, np.int64) * 10000 + np.asarray(m_in, np.int64), 'right') - 1; jj = np.maximum(j, 0)
    a = B15['atr'][jj].astype(np.float64); ok = (j >= 0) & ((np.asarray(dm) - B15['dm'][jj]) <= 4) & np.isfinite(a) & (a >= NM.MIN_ATR_PTS); return np.where(ok, a, np.nan), ok


def sig_from_ticks(B15, dm, sec, side, extra=None):
    """Parts F, C (Addendum 1): signal = the end of a 500V bar (seconds since 18:00); entry = the first tick 2 s later (row 427's latency, LA.LAT_PRIMARY); exit distances = the 15m ATR14 closed by the signal minute;
    time exit after 12 x 15 minutes, never past the flat clock (15:50 for 09:30-15:50 signals, else 16:59: NM.flat_minute at the signal minute). A signal after 16:58, without a usable ATR or without time left = dropped."""
    dm = np.asarray(dm, np.int32); sec = np.asarray(sec, float); atr, ok2 = atr_asof(B15, dm, np.floor(sec / 60.0).astype(np.int64)); hend = np.minimum(sec + NM.H * FLIP_HOLD_TF * 60.0, NM.flat_minute(sec / 60.0) * 60.0)
    ok = ok2 & (sec / 60.0 <= NM.LAST_ENTRY_M) & (hend > sec + LA.LAT_PRIMARY + 1.0); out = dict(dm=dm[ok], m_in=(sec / 60.0)[ok], sec=sec[ok], side=np.asarray(side, np.int8)[ok], hend=hend[ok], atr=atr[ok], occ=(hend / 60.0)[ok])
    for k, v in (extra or {}).items():
        out[k] = np.asarray(v)[ok]
    return out, ok


@nb.njit(cache=False)
def tick_gen(ts, px, e, hend, a_stop, a_tgt, lat, side):
    """NM.tick_label_trade (side +-1) with separate stop / target distances (equal distances reproduce it exactly: selftest): entry = first tick at / after e + lat; a tick through the stop fills AT THAT TICK (cv-030);
    a resting target fills at the target; time exit at the last tick at / before hend. Returns (gross points, exit second, code)."""
    n = len(ts); i0 = np.searchsorted(ts, e + lat, side='left')
    if i0 >= n or ts[i0] >= hend:
        return 0.0, -1.0, NM.X_NONE
    en = px[i0]; stop = en - side * a_stop; tgt = en + side * a_tgt; i = i0 + 1; last = i0
    while i < n and ts[i] <= hend:
        if side * (px[i] - stop) <= 0:
            return side * (px[i] - en), ts[i], NM.X_STOP
        if side * (px[i] - tgt) >= 0:
            return a_tgt, ts[i], NM.X_TGT
        last = i; i += 1
    return side * (px[last] - en), ts[last], NM.X_TIME


@nb.njit(cache=False)
def batch_ticks(ts, px, e, hend, A, tm, lat, gu, tu, xu, gd, td, xd):
    for k in range(len(e)):
        if tm == 1.0:
            gu[k], tu[k], xu[k] = NM.tick_label_trade(ts, px, e[k], hend[k], 0.0, A[k], lat, 1); gd[k], td[k], xd[k] = NM.tick_label_trade(ts, px, e[k], hend[k], 0.0, A[k], lat, -1)
        else:
            gu[k], tu[k], xu[k] = tick_gen(ts, px, e[k], hend[k], A[k], A[k] * tm, lat, 1); gd[k], td[k], xd[k] = tick_gen(ts, px, e[k], hend[k], A[k], A[k] * tm, lat, -1)


def walk_ticks_sets(sigs, tms=(1.0, 2.0)):
    """Both directions of every tick signal of every set, ticks streamed day by day (hr-028), one pass for all sets: {set: {tm: R}} with R in the minute walker's layout (gu, gd, eu, ed exit clocks in minutes, xu, xd).
    A day without a tick file leaves its signals without a path (counted). Sets must be sorted by trade date."""
    ST.TICKS = os.path.join(NM.SM, 'ticks'); R = {nm: {tm: dict(gu=np.zeros(len(s['dm'])), tu=np.full(len(s['dm']), -1.0), xu=np.zeros(len(s['dm']), np.int8), gd=np.zeros(len(s['dm'])), td=np.full(len(s['dm']), -1.0),
                                                                    xd=np.zeros(len(s['dm']), np.int8)) for tm in tms} for nm, s in sigs.items()}; nofile = {nm: 0 for nm in sigs}
    for d in np.unique(np.concatenate([s['dm'] for s in sigs.values()])):
        ds = ord_date(d); NM.guard_date(ds); sess = ST.load_session(ds, 'NQ'); sl = {nm: (np.searchsorted(s['dm'], d, 'left'), np.searchsorted(s['dm'], d, 'right')) for nm, s in sigs.items()}
        if sess is None or len(sess) == 0:
            for nm, (a, b) in sl.items():
                nofile[nm] += b - a
            continue
        ts, px = sess.sec.to_numpy(float), sess.price.to_numpy(float)
        for nm, (a, b) in sl.items():
            if b > a:
                s = sigs[nm]
                for tm in tms:
                    r = R[nm][tm]; batch_ticks(ts, px, s['sec'][a:b], s['hend'][a:b], s['atr'][a:b], float(tm), LA.LAT_PRIMARY, r['gu'][a:b], r['tu'][a:b], r['xu'][a:b], r['gd'][a:b], r['td'][a:b], r['xd'][a:b])
    for nm in R:
        for tm, r in R[nm].items():
            r['eu'] = np.where(r['xu'] > 0, r['tu'] / 60.0, -1.0); r['ed'] = np.where(r['xd'] > 0, r['td'] / 60.0, -1.0)
    return R, nofile


# ------------------------------------------------------------------ 500V bars: delta flips, CVD, swing-pivot divergence (every value at bar t uses bars <= t only)
def day_starts(dm):
    return np.r_[0, np.flatnonzero(np.diff(dm)) + 1, len(dm)]


def flip_bar_dir(dm, buy):
    """F-bar (unchanged by Addendum 1): the bar's own delta changes sign vs the previous bar's (strictly opposite signs, same trading day). Returns +1 (negative -> positive) / -1 / 0."""
    s = np.sign(2.0 * np.asarray(buy, float) - NM.VB); prev = np.r_[0.0, s[:-1]]; same = np.r_[False, dm[1:] == dm[:-1]]
    return np.where(same & (s * prev < 0), s, 0).astype(np.int8)


def flip20_dir(dm, buy, n=20):
    """F-20 (Addendum 1): the rolling 20-bar delta (row 427's roll_delta, restarted at each trading day's first bar, so the first 19 bars of a day have none) crosses zero AND the signal bar's own delta has the new sign
    (a big bar rolling off the window cannot make a flip alone). AMBIG: a window sum of exactly 0 keeps the previous non-zero sign (a touch of zero is not a cross). Returns +1 (crossed up) / -1 / 0."""
    sg = np.full(len(dm), np.nan); st = day_starts(dm)
    for a, b in zip(st[:-1], st[1:]):
        r = np.sign(LA.roll_delta(np.asarray(buy[a:b], float), n)); r[r == 0] = np.nan; sg[a:b] = pd.Series(r).ffill().to_numpy()
    prev = np.r_[np.nan, sg[:-1]]; same = np.r_[False, dm[1:] == dm[:-1]]; own = np.sign(2.0 * np.asarray(buy, float) - NM.VB); f = same & np.isfinite(sg) & np.isfinite(prev) & (sg != prev) & (own == sg)
    return np.where(f, sg, 0).astype(np.int8)


def cvd_series(dm, m_start, buy):
    """CVD = cumulative delta, reset at the 18:00 session open (Globex) and at 09:30 (RTH). AMBIG: a bar belongs to the RTH segment when it STARTS at or after 09:30. Returns (cvd, position in its segment, 0-based)."""
    delta = 2.0 * np.asarray(buy, float) - NM.VB; key = dm.astype(np.int64) * 2 + (np.asarray(m_start) >= RTH_SEG)
    return pd.Series(delta).groupby(key, sort=False).cumsum().to_numpy(), pd.Series(np.ones(len(delta))).groupby(key, sort=False).cumsum().to_numpy().astype(np.int64) - 1


@nb.njit(cache=False)
def pivot_divergence(h, l, c, cvd, pos, W, K, CB, any_pivot):
    """Addendum 1 CVD divergence against a COMPLETED swing pivot, all inside the current CVD session. A pivot high p has K lower highs on each side (its K later bars are closed before the new extreme bar t: p <= t - K - 1) and
    lies in the session's last W bars (p >= t - W, p - K inside the session). Bearish extreme at t: h[t] > h[p] and cvd[t] < cvd[p]. any_pivot False: only the MOST RECENT completed pivot is tested (price-only form);
    True: any pivot in the window may be the one (level form; the highest qualifying pivot is used). Bullish = mirrored on lows with cvd[t] > cvd[p]. A bar that qualifies both ways is dropped. Confirmation: the first
    bar in t .. t + CB (same session) whose close is back beyond the pivot (below the pivot high / above the pivot low). Returns per bar t: dir (-1 bearish, +1 bullish, 0), pivot price, confirmation bar (-1 = none)."""
    n = len(h); dr = np.zeros(n, np.int8); pv = np.full(n, np.nan); cf = np.full(n, -1, np.int64)
    for t in range(n):
        if pos[t] < 2 * K + 1:
            continue
        lo = max(t - W, t - pos[t] + K); bear = False; bull = False; pb = 0.0; pl = 0.0; fh = False; fl = False
        for p in range(t - K - 1, lo - 1, -1):
            if p - K < 0:
                break
            hp = True; lp = True
            for k in range(1, K + 1):
                if h[p - k] >= h[p] or h[p + k] >= h[p]:
                    hp = False
                if l[p - k] <= l[p] or l[p + k] <= l[p]:
                    lp = False
            if hp and (any_pivot or not fh):
                fh = True
                if h[t] > h[p] and cvd[t] < cvd[p] and ((not bear) or h[p] > pb):
                    bear = True; pb = h[p]
            if lp and (any_pivot or not fl):
                fl = True
                if l[t] < l[p] and cvd[t] > cvd[p] and ((not bull) or l[p] < pl):
                    bull = True; pl = l[p]
            if (not any_pivot) and fh and fl:
                break
        if bear == bull:
            continue
        dr[t] = -1 if bear else 1; pv[t] = pb if bear else pl
        for k in range(0, CB + 1):
            u = t + k
            if u >= n or pos[u] != pos[t] + k:
                break
            if (bear and c[u] < pv[t]) or ((not bear) and c[u] > pv[t]):
                cf[t] = u; break
    return dr, pv, cf


def load_500v(frame=None):
    """500V bars 2016-10-03..2020-12-31 with the derived series (row 429's loader, sorted by (date, bar end)). dv_any / dv_last = pivot_divergence for the level form / the price-only form.
    `frame` (row 431): a ready 500V frame of live tick days (tape_burst.day_bars) in place of bars500.parquet; every derived series is computed by the same code."""
    B = NM.bars_500v(frame); guard_ord(B['dm']); B['sec_end'] = np.asarray(B['sec_end'], float); B['fb'] = flip_bar_dir(B['dm'], B['buy']); B['f20'] = flip20_dir(B['dm'], B['buy'])
    B['cvd'], B['pos'] = cvd_series(B['dm'], B['m_start'], B['buy']); a = (np.asarray(B[k], float) for k in ('h', 'l', 'c', 'cvd')); h, l, c, cv = a
    B['dv_any'] = pivot_divergence(h, l, c, cv, B['pos'], DIV_W, PIV_K, CONF_BARS, True); B['dv_last'] = pivot_divergence(h, l, c, cv, B['pos'], DIV_W, PIV_K, CONF_BARS, False); return B


def confirm_dirs(dv, n):
    """Per-bar direction of the CONFIRMATION bars of a divergence result (the bar where the signal is known); an earlier extreme claims a bar first."""
    dr, _, cf = dv; out = np.zeros(n, np.int8)
    for t in np.flatnonzero(cf >= 0):
        if out[cf[t]] == 0:
            out[cf[t]] = dr[t]
    return out


def episodes_on_bars(B5, E=None):
    """Row 428's touch episodes (outcome-free columns only) mapped to indices of the 500V arrays; a row whose bar time does not match is dropped (counted by the caller).
    `E` (row 431): the same five columns built for live days by level_touch_measures.episode_keys, in place of the saved parquet."""
    if E is None:
        E = pq.read_table(EPIS, columns=['date', 'bar', 'level', 'side', 'end_sec']).to_pandas()
    E = E[(E.date >= P_FIRST) & (E.date <= LAST_OK)].reset_index(drop=True)
    dm = (pd.to_datetime(E.date).to_numpy().astype('datetime64[D]') - np.datetime64('1970-01-01')).astype(np.int64); st = np.searchsorted(B5['dm'], dm, 'left'); cnt = np.searchsorted(B5['dm'], dm, 'right') - st
    g = st + E.bar.to_numpy(); gg = np.minimum(g, len(B5['dm']) - 1); ok = (E.bar.to_numpy() < cnt) & (np.abs(B5['sec_end'][gg] - E.end_sec.to_numpy()) < 1e-3) & (B5['dm'][gg] == dm)
    return dict(g=g[ok], dm=dm[ok].astype(np.int32), side=E.side.to_numpy()[ok].astype(np.int8), level=E.level.to_numpy()[ok]), int((~ok).sum())


def level_signals(B5, EP, kind, B15):
    """Per-episode tick signals for the level tests, ALL episodes (arms are masks over them); the trade is the bounce direction (= the episode's side).
    'F-bar' / 'F-20': flag = a flip in the bounce direction on one of the 3 bars after the touch bar; entry = 2 s after the END OF BAR i+3 for every episode (AMBIG: one common entry time for both arms, so the arms
    differ only in the flip: hr-041 / hr-042; an episode without bar i+3 on its date is dropped).
    'C': flag = an Addendum-1 divergence EXTREME on the touch bar i in the bounce direction (bearish at a resistance, bullish at a support; pivot anywhere in the 60-bar window) that is CONFIRMED within 3 bars; flagged
    entry = 2 s after the confirmation bar's end. AMBIG: the unflagged arm enters after bar i + d, d = the median confirmation delay of the flagged episodes (outcome-free), so the arms' entry timing matches."""
    g, n = EP['g'], len(B5['dm']); extra = {}
    if kind == 'C':
        dr, _, cf = B5['dv_any']; flag = (dr[g] == EP['side']) & (cf[g] >= 0); d = int(np.round(np.median(cf[g][flag] - g[flag]))) if flag.any() else 0; b = np.where(flag, cf[g], g + d); extra['delay'] = np.full(len(g), d)
    else:
        fd = B5['fb'] if kind == 'F-bar' else B5['f20']; flag = np.zeros(len(g), bool)
        for k in range(1, FLIP_AFTER + 1):
            gk = np.minimum(g + k, n - 1); flag |= (g + k < n) & (B5['dm'][gk] == EP['dm']) & (fd[gk] == EP['side'])
        b = g + FLIP_AFTER
    ok0 = (b < n) & (B5['dm'][np.minimum(b, n - 1)] == EP['dm']); bb = np.minimum(b, n - 1); extra.update(flag=flag, ok0=ok0, level=EP['level'], touch_bar=g)
    sig, ok = sig_from_ticks(B15, EP['dm'], B5['sec_end'][bb], EP['side'], extra); sig = take(sig, np.flatnonzero(sig['ok0'])); return take(sig, time_order(sig))


def anywhere_signals(B5, dirs, B15):
    """Signals for 'anywhere' tests: every bar with a non-zero direction in `dirs` (flip / confirmed divergence direction), trade in that direction, entry 2 s after the bar's end."""
    idx = np.flatnonzero(dirs != 0); sig, ok = sig_from_ticks(B15, B5['dm'][idx], B5['sec_end'][idx], dirs[idx]); return take(sig, time_order(sig))


# ------------------------------------------------------------------ statistics: arms, day-block p (row 427's boot_p), difference p (same bootstrap recipe), halves, RTH / Globex, years
def years_of(dm):
    return (np.datetime64('1970-01-01') + np.asarray(dm).astype('timedelta64[D]')).astype('datetime64[Y]').astype(int) + 1970


def sub_R(R, ix):
    return {k: v[ix] for k, v in R.items()}


def trades_from(sig, R):
    """Pick the real side from walk results R aligned with `sig` (sorted by (dm, m_in): every builder sorts) -> one position at a time. Returns the trade dict of the taken signals."""
    g, ex, x = pick_side(sig, R); keep = sequence_mask(sig, ex); tr = dict(dm=sig['dm'][keep], m_in=sig['m_in'][keep], gross=g[keep], x=x[keep], atr=sig['atr'][keep], side=sig['side'][keep])
    tr['net'] = LA.net_usd(tr['gross'], 1, LA.SLIP_BASE); tr['net7'] = LA.net_usd(tr['gross'], 1, LA.SLIP_STRESS); return tr


def arm_from_replay(dm, m_in, gross, x=None):
    """A trade dict from a setup replay's own gross points (Part G): $4 / $7 costs as every part."""
    gross = np.asarray(gross, float); return dict(dm=np.asarray(dm, np.int32), m_in=np.asarray(m_in, np.int32), gross=gross, x=np.zeros(len(gross), np.int8) if x is None else np.asarray(x), atr=np.full(len(gross), np.nan),
                                                  side=np.zeros(len(gross), np.int8), net=LA.net_usd(gross, 1, LA.SLIP_BASE), net7=LA.net_usd(gross, 1, LA.SLIP_STRESS))


def mean_or_none(x):
    return float(np.mean(x)) if len(x) else None


def arm_stats(tr, days, mid, p=True, reps=LA.REPS):
    """One arm: n, per week, mean net (sum / N, hr-062) at $4 and $7, gross $ a trade (before costs), hit rate, exit mix, gross R, halves, years, RTH vs Globex, day-block one-sided p of mean net > 0 (zero-trade days included)."""
    n = len(tr['dm']); wk = len(days) / 5.0; r = dict(n=int(n), per_week=n / wk if wk else None, mean_net_base=mean_or_none(tr['net']), mean_net_stress=mean_or_none(tr['net7']), gross_usd=mean_or_none(2.0 * tr['gross']),
                                                       win_rate_net=float((tr['net'] > 0).mean()) if n else None, exits={k: int((tr['x'] == v).sum()) for k, v in (('stop', NM.X_STOP), ('target', NM.X_TGT), ('time', NM.X_TIME))},
                                                       gross_R=float(np.nanmean(tr['gross'] / tr['atr'])) if n and np.isfinite(tr['atr']).any() else None)
    h1 = tr['dm'] <= mid; rth = (tr['m_in'] >= RTH_LO) & (tr['m_in'] < RTH_HI); r['halves'] = dict(first=[int(h1.sum()), mean_or_none(tr['net'][h1])], second=[int((~h1).sum()), mean_or_none(tr['net'][~h1])])
    r['rth'] = [int(rth.sum()), mean_or_none(tr['net'][rth])]; r['globex'] = [int((~rth).sum()), mean_or_none(tr['net'][~rth])]; yr = years_of(tr['dm']) if n else np.array([], int)
    r['by_year'] = {int(y): [int((yr == y).sum()), mean_or_none(tr['net'][yr == y])] for y in sorted(set(yr.tolist()))}
    if p and n:
        s, c = LA.day_vec(pd.DataFrame(dict(date=tr['dm'], net=tr['net'])), days); r['p_net_gt0'] = float(LA.boot_p(s, c, 1, reps=reps))
    return r


def boot_diff_p(sa, ca, sb, cb, reps=LA.REPS, seed=SEED):
    """One-sided p for mean(A) - mean(B) > 0, per-arm mean = sum / count over the resampled days: the same centred day-block recipe as LA.boot_p (validate.py's stationary-bootstrap index generator, mean block 1 = days);
    both arms are resampled with the SAME day indices."""
    rng = np.random.default_rng(seed); obs = sa.sum() / max(ca.sum(), 1) - sb.sum() / max(cb.sum(), 1); ge = 0
    for _ in range(max(reps // 2500, 1)):
        ix = V._stationary_idx(len(sa), 1, 2500, rng); d = sa[ix].sum(1) / np.maximum(ca[ix].sum(1), 1) - sb[ix].sum(1) / np.maximum(cb[ix].sum(1), 1); ge += int(((d - obs) >= obs).sum())
    return (1 + ge) / (max(reps // 2500, 1) * 2500 + 1), float(obs)


def diff_stats(A, Bc, days, mid, reps=LA.REPS):
    """Arm A (the flagged / gated / flip / divergent trades) vs arm B (the rest), same population, each arm sequenced on its own. Returns both arms' stats and the difference test (A - B, $ a trade, one-sided day-block p),
    its halves, RTH / Globex and per-year differences."""
    sa, ca = LA.day_vec(pd.DataFrame(dict(date=A['dm'], net=A['net'])), days); sb, cb = LA.day_vec(pd.DataFrame(dict(date=Bc['dm'], net=Bc['net'])), days)
    p, obs = boot_diff_p(sa, ca, sb, cb, reps) if len(A['dm']) and len(Bc['dm']) else (1.0, float('nan')); out = dict(arm_flagged=arm_stats(A, days, mid, p=False), arm_rest=arm_stats(Bc, days, mid, p=False), diff=obs, p_diff=p)
    dd = lambda ma, mb: (float(A['net'][ma].mean() - Bc['net'][mb].mean()) if ma.any() and mb.any() else None)  # noqa: E731
    out['diff_halves'] = dict(first=dd(A['dm'] <= mid, Bc['dm'] <= mid), second=dd(A['dm'] > mid, Bc['dm'] > mid)); ra, rb = [(T['m_in'] >= RTH_LO) & (T['m_in'] < RTH_HI) for T in (A, Bc)]
    out['diff_rth'] = dd(ra, rb); out['diff_globex'] = dd(~ra, ~rb); return out


# ------------------------------------------------------------------ context (outcome-free inputs) and the signal sets of every counted test
def context():
    M, S, _ = NM.load_minutes(); guard_ord(M['dm']); return dict(M=M, S=S, SA=session_arrays(S), tf={})


def tf_bars(ctx, name):
    if name not in ctx['tf']:
        B = NM.load_tf(name); guard_ord(B['dm']); ctx['tf'][name] = B
    return ctx['tf'][name]


def part_s(ctx, tf):
    """Part S signals of one timeframe: {'S1': sig, 'S2': sig} over trade dates 2011-01-01..2020-12-31 (bars before 2011 only warm the percentiles up), plus the squeeze series (the 15m one feeds Part G). A signal needs a bar
    that closes by 16:58, a defined ATR14 above row 429's data-resolution floor (hr-044) and a minute path."""
    B = tf_bars(ctx, tf); sq = squeeze_series(B); f = sq['fire']; s2 = s2_mask(f, B['F'][:, 4]); d0, d1 = day_ord(S_FIRST), day_ord(LAST_OK)
    base = (f != 0) & (B['m_end'] <= NM.LAST_ENTRY_M) & np.isfinite(B['atr']) & (B['atr'] >= NM.MIN_ATR_PTS) & (B['dm'] >= d0) & (B['dm'] <= d1); out = {}
    for v, m in (('S1', base), ('S2', base & s2)):
        idx = np.flatnonzero(m); sg = sig_from_time_bars(B, idx, f[idx], B['sess_last']); out[v] = take(sg, np.flatnonzero(sg['i1'] > sg['i0']))
    return out, sq


# ------------------------------------------------------------------ Part G: the setups' own historical replays (row 325 break trade, row 304 strong open) with the 15m squeeze as a gate
GFRAME_FROM = '2016-09-09'                                                  # the replays' own frame start (row 325's / row 296's 'calib' window start); trades are kept from 2016-10-03


def frame_g():
    """The replays' minute frame (stitched NQ, same builder as opening_half_hour_vault.frame) over 2016-09-09..2020-12-31 ONLY; the sealed / vault years are never read."""
    import opening_half_hour_vault as OHV
    a, b = pd.Timestamp(GFRAME_FROM), pd.Timestamp(LAST_OK)
    d = pd.read_parquet(os.path.join(OHV.STITCHED, 'stitched_1m_NQ.parquet'), columns=['contract', 'open', 'high', 'low', 'close', 'volume', 'bid_volume', 'ask_volume', 'trade_date'], filters=[('trade_date', '>=', a), ('trade_date', '<=', b)])
    td = pd.to_datetime(d.trade_date); assert len(d) and td.min() >= a and td.max() <= b
    cal = pd.read_parquet(os.path.join(OHV.STITCHED, 'roll_NQ.parquet'), columns=['trade_date', 'thin_front']); return OHV.frame_from(d, cal[cal.thin_front.astype(bool)].trade_date)


def g_events(B):
    """Outcome-free event tables: row 325's first breaks of the overnight range and the first hour (cells ON_BO / IB_BO, row 322's events unchanged) and row 304's strong-open events (rule IN_BEFORE: top / bottom fifth of the
    opening ratio at 09:59). No bar after a break bar / the decision bar is read here."""
    import opening_half_hour_vault as OHV
    import range_traverse as RT
    E, _ = RT.events(B, P={}); E = E[E.cell.isin(('ON_BO', 'IB_BO')) & (E.trade_date >= pd.Timestamp(P_FIRST))].reset_index(drop=True); spec = OHV.RULES['IN_BEFORE']
    O = OHV.table(B, spec['clock'], spec['reading']); O = O[O.fifth & (O.trade_date >= pd.Timestamp(P_FIRST))].reset_index(drop=True); return E, O, spec


def ns_minute(trade_date, ns):
    """Minute (since the 18:00 open) that starts at / contains the nanosecond stamp ns of a bar of session trade_date."""
    op = {d: ST.session_open_utc_us(str(d)[:10]) * 1000 for d in pd.unique(pd.to_datetime(trade_date))}; o = pd.to_datetime(trade_date).map(op).to_numpy(np.int64); return (np.asarray(ns, np.int64) - o) // 60_000_000_000


def gate_info(B15, sq):
    return dict(key=B15['dm'].astype(np.int64) * 10000 + B15['m_end'].astype(np.int64), le=last_end_index(sq['end']), onn=sq['onn'], dm=B15['dm'])


def gate_at(gi, dm, m_sig):
    """Addendum 1: True when, at the signal (trade date dm, signal time = minute m_sig since 18:00), the latest 15m bar CLOSED by then shows a squeeze ON (>= 3 bars) or is at most 2 bars after a release bar (the
    release bar and the two after it: AMBIG, 'within 2 bars')."""
    dm = np.asarray(dm, np.int64); j = np.searchsorted(gi['key'], dm * 10000 + np.asarray(m_sig, np.int64), 'right') - 1; jj = np.maximum(j, 0); e = gi['le'][jj]
    return (j >= 0) & ((dm - gi['dm'][jj]) <= 4) & (gi['onn'][jj] | ((e >= 0) & ((jj - e) <= GATE_AFTER)))


def code_to_x(code):
    return np.select([np.asarray(code) == -1, np.asarray(code) == 1], [NM.X_STOP, NM.X_TGT], NM.X_TIME).astype(np.int8)


def g_signal_times(E, O, spec):
    """(dm, signal minute) of the break events (signal = the break bar's close) and of the strong-open events (signal = the 09:59 decision / entry minute)."""
    dmb = (pd.to_datetime(E.trade_date).to_numpy().astype('datetime64[D]') - np.datetime64('1970-01-01')).astype(np.int64); mb = ns_minute(E.trade_date, E.ns) + 1
    dmo = (pd.to_datetime(O.trade_date).to_numpy().astype('datetime64[D]') - np.datetime64('1970-01-01')).astype(np.int64); mo = ns_minute(O.trade_date, O.ns) + 1 + spec['delay']; return (dmb, mb), (dmo, mo)


def check_subset(mine, saved, keys, cols):
    """Replay check: every row of `saved` (the saved run of the same code on 2016-2025, restricted to this window) is in `mine` on `keys` with equal `cols`. Returns counts."""
    m = saved.merge(mine, on=keys, how='left', suffixes=('_s', '_m'), indicator=True); found = m[m._merge == 'both']; eq = np.ones(len(found), bool)
    for c in cols:
        a, b = found[c + '_s'].to_numpy(), found[c + '_m'].to_numpy(); eq &= (np.isclose(a.astype(float), b.astype(float), equal_nan=True, rtol=0, atol=1e-9) if a.dtype.kind in 'fiu' else a == b)
    return dict(saved=int(len(saved)), found=int(len(found)), equal=int(eq.sum()), mine_total=int(len(mine)), mine_not_in_saved=int(len(mine) - len(found)))


def saved_break(cols):
    s = pq.read_table(os.path.join(REPO, 'scratch', 'edge_plan', 'older_years_checks', 'calib_trades_NQ.parquet'), columns=cols).to_pandas(); return s[(s.trade_date >= pd.Timestamp(P_FIRST)) & (s.trade_date <= pd.Timestamp(LAST_OK))]


def saved_open(cols):
    s = pq.read_table(os.path.join(REPO, 'scratch', 'edge_plan', 'opening_half_hour_vault', 'calib_NQ_IN_BEFORE.parquet'), columns=cols).to_pandas(); return s[(s.trade_date >= pd.Timestamp(P_FIRST)) & (s.trade_date <= pd.Timestamp(LAST_OK))]


# ------------------------------------------------------------------ the 13 counted tests (+ one reported-only) as outcome-free signal sets
WINDOWS = {'S': (S_FIRST, LAST_OK), 'P': (P_FIRST, LAST_OK)}


def win_days(SA, w):
    a, b = (day_ord(x) for x in WINDOWS[w]); o = SA['ord']; return o[(o >= a) & (o <= b)], (a + b) // 2


def build_signals(ctx):
    """{test id: dict(part, kind, win, sig)} for every counted test except Part G (see g_build), plus 'F_ANY_BAR' (reported only). Reads no outcome."""
    out = {}
    for tf in ('4h', '1h', '15m'):
        sg, sq = part_s(ctx, tf)
        for v in ('S1', 'S2'):
            out[f'S_{tf}_{v}'] = dict(part='S', kind='net', win='S', sig=sg[v])
        if tf == '15m':
            ctx['sq15'] = sq
    B5 = load_500v(); ctx['B5'] = B5; EP, dropped = episodes_on_bars(B5); ctx['ep_dropped'] = dropped; ctx['n_episodes'] = int(len(EP['g'])); B15 = tf_bars(ctx, '15m'); n = len(B5['dm'])
    ctx['both'] = None; cdir = confirm_dirs(B5['dv_last'], n); ctx['div_counts'] = dict(extremes_any=int((B5['dv_any'][0] != 0).sum()), confirmed_any=int((B5['dv_any'][2] >= 0).sum()), extremes_last=int((B5['dv_last'][0] != 0).sum()),
                                                                                          confirmed_last=int((B5['dv_last'][2] >= 0).sum()))
    out['F_LEVEL_BAR'] = dict(part='F', kind='diff', win='P', sig=level_signals(B5, EP, 'F-bar', B15)); out['F_LEVEL_20'] = dict(part='F', kind='diff', win='P', sig=level_signals(B5, EP, 'F-20', B15))
    out['F_ANY_20'] = dict(part='F', kind='net', win='P', sig=anywhere_signals(B5, B5['f20'], B15)); out['C_LEVEL'] = dict(part='C', kind='iut', win='P', sig=level_signals(B5, EP, 'C', B15))
    out['C_ANY'] = dict(part='C', kind='net', win='P', sig=anywhere_signals(B5, cdir, B15)); out['F_ANY_BAR'] = dict(part='F', kind='reported', win='P', sig=anywhere_signals(B5, B5['fb'], B15)); return out


def g_build(ctx):
    """Part G, outcome-free: the replay events, their signal times and the 15m-squeeze gate. Returns (frame, E, O, spec, times, gate flags)."""
    Bf = frame_g(); E, O, spec = g_events(Bf); (dmb, mb), (dmo, mo) = g_signal_times(E, O, spec); gi = gate_info(tf_bars(ctx, '15m'), ctx['sq15'])
    return Bf, E, O, spec, dict(brk=(dmb, mb), open=(dmo, mo)), dict(brk=gate_at(gi, dmb, mb), open=gate_at(gi, dmo, mo)), gi


def possible_mask(sig):
    """Outcome-free 'trades possible': the one-position rule with every trade held its MAXIMUM time (a lower bound: real exits are earlier)."""
    sg = take(sig, time_order(sig)); return sg, sequence_mask(sg, sg['occ'].astype(np.float64))


def count_row(sig, days, label):
    """Outcome-free counts of one signal set: signals, trades possible, per week (possible), RTH / Globex split of the possible trades, by year."""
    if not len(sig['dm']):
        return dict(label=label, signals=0, possible=0, per_week=0.0, rth=0, globex=0, by_year={})
    sg, k = possible_mask(sig); rth = (sg['m_in'][k] >= RTH_LO) & (sg['m_in'][k] < RTH_HI); yr = years_of(sg['dm'][k]); wk = len(days) / 5.0
    return dict(label=label, signals=int(len(sg['dm'])), possible=int(k.sum()), per_week=float(k.sum() / wk), rth=int(rth.sum()), globex=int((~rth).sum()), by_year={int(y): int((yr == y).sum()) for y in sorted(set(yr.tolist()))})


def print_counts(rows):
    df = pd.DataFrame([{k: v for k, v in r.items() if k != 'by_year'} for r in rows]); df['per_week'] = df.per_week.round(2); print(df.to_string(index=False))
    for r in rows:
        print(f"  by year {r['label']}: " + ' '.join(f'{y}:{n}' for y, n in r['by_year'].items()))


def dry():
    t0 = time.time(); os.makedirs(OUTD, exist_ok=True); ctx = context(); specs = build_signals(ctx); rows = []; print(f'inputs built {time.time() - t0:.0f}s; 500V bars {len(ctx["B5"]["dm"]):,}; touch episodes mapped {ctx["n_episodes"]:,}, unmapped {ctx["ep_dropped"]}; '
                                                                                                                   f'divergence counts {ctx["div_counts"]}; C_LEVEL unflagged-arm delay {int(np.unique(specs["C_LEVEL"]["sig"]["delay"])[0])} bars')
    for tid, sp in specs.items():
        days, mid = win_days(ctx['SA'], sp['win']); sg = sp['sig']
        if sp['kind'] in ('diff', 'iut'):
            fl = sg['flag']; rows += [count_row(take(sg, np.flatnonzero(fl)), days, tid + ' flagged'), count_row(take(sg, np.flatnonzero(~fl)), days, tid + ' rest')]
        else:
            rows.append(count_row(sg, days, tid))
    print('\nCOUNTS (outcome-free). window S = 2011-01-01..2020-12-31, others 2016-10-03..2020-12-31. possible = one position at a time with every trade held its MAXIMUM time (a lower bound).'); print_counts(rows)
    Bf, E, O, spec, tm, gate, gi = g_build(ctx); gr = []
    for name, (dm, m) in tm.items():
        g = gate[name]; days, _ = win_days(ctx['SA'], 'P'); wk = len(days) / 5.0; rth = (m >= RTH_LO) & (m < RTH_HI); yr = years_of(dm)
        for lab, mk in (('gated', g), ('ungated', ~g)):
            gr.append(dict(label=f'G_{name.upper()} {lab}', signals=int(mk.sum()), possible=int(mk.sum()), per_week=float(mk.sum() / wk), rth=int((mk & rth).sum()), globex=int((mk & ~rth).sum()), by_year={int(y): int((mk & (yr == y)).sum()) for y in sorted(set(yr.tolist()))}))
    print('\nPART G events (no sequencing: the replays\' own trades, split by the gate):'); print_counts(gr); print(f'signal minutes: break events {np.unique(tm["brk"][1])[:3]}..{tm["brk"][1].max()}; strong open {np.unique(tm["open"][1])} (959 = 09:59)')
    sb = check_subset(E, saved_break(['cell', 'ns', 'trade_date', 'H', 'L', 'W', 'adr', 'd', 'm']), ['cell', 'ns', 'trade_date'], ['H', 'L', 'W', 'adr', 'd', 'm']); so = check_subset(O, saved_open(['ns', 'trade_date', 's', 'p', 'fifth', 'adr']).query('fifth'), ['ns', 'trade_date'], ['s', 'p', 'adr'])
    print(f'REPLAY EVENT CHECK vs the saved 2016-2025 runs of the same code, restricted to this window (event / reading columns only, no outcome): break {sb}; strong open {so}'); print(f'done {time.time() - t0:.0f}s')


# ------------------------------------------------------------------ stage run: outcomes are read here, AFTER the look is logged (NOT RUN BY ITS AUTHOR)
def asym_arm(sig, R2, seed=SEED + 7):
    """Reported only (cv-029): the 2 ATR target / 1 ATR stop arm in the signal's own direction and its random-direction placebo (same signals, same structure, per-signal direction drawn at random, PLACEBO_REPS draws)."""
    g, ex, x = pick_side(sig, R2); keep = sequence_mask(sig, ex); net = LA.net_usd(g[keep], 1, LA.SLIP_BASE); obs = float(net.mean()) if len(net) else float('nan'); rng = np.random.default_rng(seed); pl = []
    for _ in range(PLACEBO_REPS):
        sd = rng.choice(np.array([-1, 1], np.int8), len(sig['dm'])); g2, e2, _x = pick_side(sig, R2, sd); k2 = sequence_mask(sig, e2); pl.append(float(LA.net_usd(g2[k2], 1, LA.SLIP_BASE).mean()) if k2.any() else float('nan'))
    pl = np.array(pl); fin = pl[np.isfinite(pl)]; return dict(n=int(keep.sum()), mean_net_base=obs, target_share=float((x[keep] == NM.X_TGT).mean()) if keep.any() else None, placebo_mean=float(fin.mean()) if len(fin) else None,
                                                              placebo_sd=float(fin.std()) if len(fin) else None, share_placebo_ge_real=float((1 + (fin >= obs).sum()) / (1 + len(fin))) if len(fin) else None)


def reading(res):
    """Plain wording of what a test showed (the prereg's 'say what failed')."""
    if res['kind'] == 'net':
        st = res['stats']
        if not st['n']:
            return 'no trades'
        if st['mean_net_base'] > 0:
            return f"positive after $4 costs ({st['mean_net_base']:+.2f} a trade, n {st['n']})"
        return (f"went the right way before costs ({st['gross_usd']:+.2f} gross) but not after $4 ({st['mean_net_base']:+.2f})" if st['gross_usd'] > 0 else f"wrong way even before costs ({st['gross_usd']:+.2f} gross, {st['mean_net_base']:+.2f} net)")
    a, b = res['diff_stats']['arm_flagged'], res['diff_stats']['arm_rest']; return f"flagged {a['mean_net_base']} (n {a['n']}, gross {a['gross_usd']}) vs rest {b['mean_net_base']} (n {b['n']}); difference {res['diff_stats']['diff']:+.2f} a trade"


def eval_test(tid, sp, ctx, Rt):
    """One counted test. Rt = {target multiple: walk results aligned with sp['sig']}. net: mean net $ of the one-at-a-time trades > 0 (day-block p). diff: flagged arm minus rest arm on the same population, each arm sequenced
    separately (the unsequenced difference is reported too). iut (C at levels): p = the larger of (flagged arm > 0) and (flagged > rest)."""
    sig = sp['sig']; days, mid = win_days(ctx['SA'], sp['win']); kind = 'net' if sp['kind'] in ('net', 'reported') else 'diff'
    if kind == 'net':
        tr = trades_from(sig, Rt[1.0]); st = arm_stats(tr, days, mid); res = dict(kind='net', stats=st, p=st.get('p_net_gt0', 1.0), halves=[st['halves']['first'][1], st['halves']['second'][1]], per_week=st['per_week'])
        g, _, _ = pick_side(sig, Rt[1.0]); res['unsequenced'] = dict(n=int(len(g)), mean_net_base=float(LA.net_usd(g, 1, LA.SLIP_BASE).mean()) if len(g) else None)
    else:
        fl = sig['flag']; ia, ib = np.flatnonzero(fl), np.flatnonzero(~fl); trA = trades_from(take(sig, ia), sub_R(Rt[1.0], ia)); trB = trades_from(take(sig, ib), sub_R(Rt[1.0], ib)); ds = diff_stats(trA, trB, days, mid)
        res = dict(kind='diff', diff_stats=ds, p=ds['p_diff'], halves=[ds['diff_halves']['first'], ds['diff_halves']['second']], per_week=ds['arm_flagged']['per_week'])
        g, _, _ = pick_side(sig, Rt[1.0]); nt = LA.net_usd(g, 1, LA.SLIP_BASE); res['unsequenced'] = dict(flagged=[int(fl.sum()), float(nt[fl].mean()) if fl.any() else None], rest=[int((~fl).sum()), float(nt[~fl].mean()) if (~fl).any() else None])
        if sp['kind'] == 'iut':
            sa = arm_stats(trA, days, mid); res['p_flagged_gt0'] = sa.get('p_net_gt0', 1.0); res['p_diff_only'] = res['p']; res['p'] = max(res['p'], res['p_flagged_gt0']); res['flagged_stats'] = sa
    if 2.0 in Rt:
        ia = np.flatnonzero(sig['flag']) if kind == 'diff' else np.arange(len(sig['dm'])); res['arm_2atr_with_placebo'] = asym_arm(take(sig, ia), sub_R(Rt[2.0], ia))
    res['reading'] = reading(res); return res


def g_run(ctx):
    """Part G with outcomes: the replays' own trades, split by the 15m squeeze gate; the replay check against the saved runs now includes the outcome columns."""
    import globex_break_run as GBR
    import opening_half_hour_vault as OHV
    Bf, E, O, spec, tm, gate, gi = g_build(ctx); Zb = GBR.trades(Bf, E, GBR.F, True); X = OHV.rule_events(Bf, spec); X = X[X.fifth & (X.trade_date >= pd.Timestamp(P_FIRST))].reset_index(drop=True); days, mid = win_days(ctx['SA'], 'P')
    chk = dict(break_=check_subset(Zb, saved_break(['cell', 'ns', 'trade_date', 'gross', 'code', 'entry']), ['cell', 'ns', 'trade_date'], ['gross', 'code', 'entry']),
               open_=check_subset(X, saved_open(['ns', 'trade_date', 'fifth', 'gross', 'ride', 'entry']).query('fifth').drop(columns='fifth'), ['ns', 'trade_date'], ['gross', 'ride', 'entry'])); out = {}; (dmb, mb), (dmo, mo) = g_signal_times(Zb, X, spec)
    for tid, (dm, m, gross, code, gt) in {'G_BREAK': (dmb, mb, Zb.gross.to_numpy(float), Zb.code.to_numpy(), gate_at(gi, dmb, mb)), 'G_OPEN': (dmo, mo, X.gross.to_numpy(float), X.ride.to_numpy(), gate_at(gi, dmo, mo))}.items():
        xx = code_to_x(code); A = arm_from_replay(dm[gt], m[gt], gross[gt], xx[gt]); Bc = arm_from_replay(dm[~gt], m[~gt], gross[~gt], xx[~gt]); ds = diff_stats(A, Bc, days, mid)
        res = dict(kind='diff', diff_stats=ds, p=ds['p_diff'], halves=[ds['diff_halves']['first'], ds['diff_halves']['second']], per_week=ds['arm_flagged']['per_week']); res['reading'] = reading(res); out[tid] = res
    return out, chk


def verdicts(res):
    """Holm at 0.10 over the 13 counted tests (V.holm); a test PASSES with Holm p < 0.10 AND a positive mean (difference, for difference tests) in both halves AND >= 0.5 trades a week; parts pass when any of their tests does."""
    ids = [t for t in TEST_IDS if t in res]; adj = V.holm([res[t]['p'] for t in ids])
    for t, a in zip(ids, adj):
        r = res[t]; r['holm_p'] = float(a); hs = r['halves']; why = []
        if not a < 0.10:
            why.append(f'Holm p {a:.3f} >= 0.10')
        if not all(h is not None and h > 0 for h in hs):
            why.append(f'a half is not positive ({hs})')
        if not (r['per_week'] is not None and r['per_week'] >= 0.5):
            why.append(f"{r['per_week']} trades a week < 0.5")
        r['PASS'] = not why; r['failed'] = why
    parts = {}
    for t in ids:
        parts.setdefault(t[0], []).append(t)
    return {p: dict(tests=ts, PASS=any(res[t]['PASS'] for t in ts), readings={t: res[t]['reading'] for t in ts}) for p, ts in parts.items()}


def run_stage():
    os.makedirs(OUTD, exist_ok=True); rf = os.path.join(OUTD, 'look.json')
    if os.path.exists(rf):
        look = json.load(open(rf))['id']; print(f'reusing look {look} (a rerun after an interruption is not a new look)')
    else:
        look = log_look(13, 'row 430: Bollinger/Keltner squeeze release (S 4h/1h/15m x plain/volume), squeeze as a gate on break-and-run + strong open (G), delta flips at levels and anywhere (F), CVD pivot divergence at levels and anywhere (C); '
                        'net $ per trade, day-block p, Holm 0.10 over 13', f'{NM.START}..{LAST_OK} NQ explore (S 2011-01..2020-12; G/F/C 2016-10..2020-12)'); json.dump(dict(id=look), open(rf, 'w'))
    t0 = time.time(); ctx = context(); specs = build_signals(ctx); M = ctx['M']; Rall = {}
    tick_sets = {t: sp['sig'] for t, sp in specs.items() if 'sec' in sp['sig']}; Rt, nofile = walk_ticks_sets(tick_sets); print(f'inputs + tick walks {time.time() - t0:.0f}s; signals without a tick file: {nofile}', flush=True)
    for t, sp in specs.items():
        Rall[t] = Rt[t] if t in Rt else {tm: walk(sp['sig'], M, tm) for tm in (1.0, 2.0)}
    res = {t: eval_test(t, sp, ctx, Rall[t]) for t, sp in specs.items()}; gres, chk = g_run(ctx); res.update(gres); parts = verdicts({t: v for t, v in res.items() if t in TEST_IDS})
    out = dict(look=look, family=FAMILY, tests=res, parts=parts, replay_check=chk, tick_signals_without_file=nofile, episodes_unmapped=ctx['ep_dropped'], divergence_counts=ctx['div_counts'], note='explore only: a PASS earns one look on 2021-01..2025-05-16 on the user\'s go')
    json.dump(out, open(os.path.join(OUTD, 'result.json'), 'w'), indent=1, default=float)
    for t in TEST_IDS:
        r = res[t]; print(f"{t:12s} p {r['p']:.4f} holm {r['holm_p']:.3f} per_wk {r['per_week']:.2f} halves {r['halves']} PASS {r['PASS']} | {r['reading']}")
    print({p: v['PASS'] for p, v in parts.items()}, f'replay check {chk}', f'done {time.time() - t0:.0f}s')


# ------------------------------------------------------------------ stage selftest: synthetic only, no market data, no outcomes
def synth_sq(jump=40.0, quiet=60, seed=3, ramp=False):
    """A bar dict: 400 noisy bars (iid around 15000), then `quiet` near-flat bars, then ONE breakout bar of size `jump` (ramp=True: instead 100 steep ramp bars: sd of closes >> ATR, never a squeeze)."""
    rg = np.random.default_rng(seed); c = 15000 + rg.normal(0, 3, 400); w = np.abs(rg.normal(0, 1, 400))
    if ramp:
        c = np.r_[c, 15000 + 5.0 * np.arange(1, 101)]; w = np.r_[w, np.full(100, 0.05)]
    else:
        c = np.r_[c, 15000 + rg.normal(0, 0.05, quiet), 15000 + jump]; w = np.r_[w, np.full(quiet, 0.05), 0.2]
    o = np.r_[c[0], c[:-1]]; return dict(o=o, h=np.maximum(o, c) + w, l=np.minimum(o, c) - w, c=c, code_id=np.zeros(len(c), np.int16))


def _same(a, b):
    return np.array_equal(np.asarray(a, float), np.asarray(b, float), equal_nan=True)


def selftest():
    res = []

    def chk(name, ok):
        res.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + name)

    def refuses(d):
        try:
            guard_ord(np.array([day_ord(d)])); return False
        except SystemExit:
            return True
    chk('guard: a trade-date ordinal after 2020-12-31 is refused (2021-01-04, 2025-05-16), 2020-12-31 accepted; the minute / 15m / 500V loaders call it', refuses('2021-01-04') and refuses('2025-05-16') and not refuses('2020-12-31'))
    chk('constants (Addendum 1): squeeze >= 3 bars, gate = ON or within 2 bars, 13 counted tests, 2 s latency', MIN_SQ == 3 and GATE_AFTER == 2 and len(TEST_IDS) == 13 and LA.LAT_PRIMARY == 2.0 and PIV_K == 3 and CONF_BARS == 3 and DIV_W == 60)
    # ---- squeeze: planted release fires on the right bar and side
    B = synth_sq(40.0); q = squeeze_series(B)
    chk('squeeze: a planted 60-bar quiet stretch (ON >= 3 bars) then a +40 bar: the release is bar 460 and it fires UP (close above the midline)', bool(q['end'][460]) and q['fire'][460] == 1 and q['on'][459] and not q['on'][460] and q['rl'][459] >= 40)
    Bm = synth_sq(-40.0); qm = squeeze_series(Bm); chk('squeeze: mirrored (-40 bar) fires DOWN on the same bar', bool(qm['end'][460]) and qm['fire'][460] == -1)
    chk('squeeze: the fire is the RELEASE bar only (exactly one fire in 450..470; no fire while ON)', int((q['fire'][450:471] != 0).sum()) == 1 and not (q['fire'][q['on']] != 0).any())
    Br = synth_sq(ramp=True); qr = squeeze_series(Br); chk('no squeeze, no release: 100 steep ramp bars (sd of closes >> ATR) give no ON, no release, no fire once the 20-bar window is all ramp (bar 425 on)', not qr['on'][425:].any() and not qr['end'][425:].any() and not (qr['fire'][425:] != 0).any())
    on = np.array([0, 1, 1, 0, 0, 1, 1, 1, 0, 1, 0], bool); val = np.ones(len(on), bool)
    chk('release_bars: a 2-bar ON run does NOT release (min 3), a 3-bar run releases on the first OFF bar (index 8); an invalid-band OFF bar does not release', list(np.flatnonzero(release_bars(on, val, 3))) == [8] and list(np.flatnonzero(release_bars(on, val, 2))) == [3, 8]
        and not release_bars(on, np.where(np.arange(len(on)) == 8, False, True), 3).any())
    t = 455; B2 = {k: v.copy() for k, v in B.items()}
    for k in ('o', 'h', 'l', 'c'):
        B2[k][t + 1:] = B2[k][t + 1:] * 1.3 + 5
    B2['c'][t + 1:] += np.random.default_rng(9).normal(0, 20, len(B2['c']) - t - 1); q2 = squeeze_series(B2)
    chk('causality: mutating every bar after t=455 leaves on / release / fire / bands / ATR20 at <= t unchanged', all(_same(q[k][:t + 1], q2[k][:t + 1]) for k in ('on', 'end', 'fire', 'ub', 'lb', 'mid', 'a20')) and not _same(q['ub'][t + 1:], q2['ub'][t + 1:]))
    cid = np.r_[np.zeros(300, np.int16), np.ones(len(B['c']) - 300, np.int16)]; ub_ = squeeze_series(dict(B, code_id=cid))['ub']
    chk('a band window never spans a contract roll: the 19 bars after a roll (300..318) have no band, bar 319 has one', np.isnan(ub_[300:319]).all() and np.isfinite(ub_[319]))
    # ---- S2 volume confirmation: threshold = 70th pct of the PRIOR fires' volume z
    nf = 60; fire = np.zeros(nf, np.int8); fire[:] = 1; vzu = np.arange(nf, dtype=float); vzd = nf - np.arange(nf, dtype=float)
    chk('S2: with rising volume z every fire from the 31st on is >= its prior 70th pct (confirmed), the first 30 never (needs >= 30 prior), falling volume z never', s2_mask(fire, vzu)[:30].sum() == 0 and s2_mask(fire, vzu)[30:].all() and not s2_mask(fire, vzd).any())
    xs = np.random.default_rng(4).normal(size=400); xs[50] = -1e6; x2 = xs.copy(); x2[50] = 1e6; qa, qb = prior_q(xs, 250, 0.7, 30), prior_q(x2, 250, 0.7, 30)
    chk('rolling percentile is STRICTLY prior: changing x[50] leaves its own threshold unchanged and moves later ones', _same(qa[:51], qb[:51]) and not _same(qa[51:], qb[51:]))
    # ---- delta flips and CVD
    dm = np.r_[np.ones(60), np.full(30, 2)].astype(np.int32); buy = np.r_[np.full(25, 300.0), np.full(35, 200.0), np.full(30, 300.0)]; fb, f20 = flip_bar_dir(dm, buy), flip20_dir(dm, buy)
    chk('F-bar: the sign change at bar 25 (+ to -) flags -1 and nothing else on day 1; no flag across the day boundary (bar 60: - to +)', list(np.flatnonzero(fb)) == [25] and fb[25] == -1 and fb[60] == 0)
    chk('F-20: 25 buys then sells: the 20-bar delta is exactly 0 at bar 34 (no cross), negative at 35 -> one -1 flip at bar 35; nothing across the day boundary', list(np.flatnonzero(f20)) == [35] and f20[35] == -1)
    dl = np.r_[np.full(15, 100.0), 1000.0, np.full(19, -40.0), 100.0, np.full(24, -40.0)]; f20c = flip20_dir(np.ones(len(dl), np.int32), (dl + NM.VB) / 2.0); sgn = np.sign(pd.Series(dl).rolling(20).sum().to_numpy())
    chk('F-20 (Addendum 1): a big bar rolling off turns the 20-bar sum negative at bar 35 while that bar\'s own delta is POSITIVE: the sum does cross (sign +1 at 34, -1 at 35) but there is NO flip', sgn[34] == 1 and sgn[35] == -1 and not (f20c != 0).any())
    ms = np.array([925, 927, 929, 930, 931, 933, 0, 2.0]); cv, ps = cvd_series(np.array([1, 1, 1, 1, 1, 1, 2, 2]), ms, np.full(8, 300.0))
    chk('CVD resets at 09:30 (bar starting 930) and at the next session open; positions restart', list(cv) == [100, 200, 300, 100, 200, 300, 100, 200] and list(ps) == [0, 1, 2, 0, 1, 2, 0, 1])
    # ---- pivot divergence (hand case: K=3; pivot highs at 3 (h 20, cvd 500) and 10 (h 14, cvd 100); new extreme at 17)
    h = np.array([10, 11, 12, 20, 12, 11, 10, 11, 12, 13, 14, 13, 12, 11, 12, 11, 10, 25, 19, 18.]); l = h - 1; c = h - 0.5; c[17] = 24.0; c[18] = 19.0; cvd = np.full(20, 200.0); cvd[3], cvd[10], cvd[17] = 500., 100., 300.; pos = np.arange(20)
    dr, pv, cf = pivot_divergence(h, l, c, cvd, pos, 60, 3, 3, True); dl, _, cl = pivot_divergence(h, l, c, cvd, pos, 60, 3, 3, False)
    chk('divergence (levels, any pivot): new high 25 above the completed pivot 20 with lower CVD (300 < 500) = bearish extreme at 17, pivot 20, confirmed at bar 18 (close 19 < 20)', dr[17] == -1 and pv[17] == 20.0 and cf[17] == 18 and (dr != 0).sum() == 1)
    chk('divergence (price-only, most recent pivot only): the most recent completed pivot (14, CVD 100) is not diverged (300 > 100) -> no signal', (dl != 0).sum() == 0)
    c2 = c.copy(); c2[17:] = 24.0; chk('no confirmation when no close comes back below the pivot within 3 bars: extreme kept, confirmation -1', pivot_divergence(h, l, c2, cvd, pos, 60, 3, 3, True)[2][17] == -1)
    c3 = c.copy(); c3[17] = 19.0; chk('the extreme bar itself may close back beyond the pivot (confirmation on the same bar)', pivot_divergence(h, l, c3, cvd, pos, 60, 3, 3, True)[2][17] == 17)
    pr = pos.copy(); pr[10:] = np.arange(10); chk('session rule: a CVD reset at bar 10 hides the pivots before it (no signal at 17: pos 7 has no completed pivot inside the session)', (pivot_divergence(h, l, c, cvd, pr, 60, 3, 3, True)[0] != 0).sum() == 0)
    chk('window: a pivot older than the last 60 bars is not used (W = 10 hides pivot 3 at t = 17)', (pivot_divergence(h, l, c, cvd, pos, 10, 3, 3, True)[0] != 0).sum() == 0)
    hm, cm = h.copy(), c.copy(); hm[19:] += 50; cm[19:] -= 30; chk('causality: mutating bars after the confirmation bar leaves the extreme, pivot and confirmation unchanged', all(_same(a[:18], b[:18]) for a, b in zip(pivot_divergence(hm, hm - 1, cm, cvd, pos, 60, 3, 3, True), (dr, pv, cf))) and pivot_divergence(hm, hm - 1, cm, cvd, pos, 60, 3, 3, True)[0][19] == -1)
    hb = 30.0 - h; lb_ = hb - 1; cb = hb + 0.5; cb[17] = 5.0; cb[18] = 10.5; cvb = np.full(20, 200.0); cvb[3], cvb[10], cvb[17] = -500., -100., -300.
    drb, pvb, cfb = pivot_divergence(hb, lb_, cb, cvb, pos, 60, 3, 3, True); chk('mirror: a new low below the pivot low with HIGHER CVD is a bullish extreme (+1), confirmed by a close back above the pivot low', drb[17] == 1 and cfb[17] == 18)
    cdr = confirm_dirs((dr, pv, cf), 20); chk('confirm_dirs: the signal lives on the confirmation bar (18), direction -1', list(np.flatnonzero(cdr)) == [18] and cdr[18] == -1)
    # ---- tick walker (entry 2 s after the bar end; stop fills at the tick, target at the target)
    ts = np.array([0.0, 1.0, 3.0, 4.0, 5.0, 6.0, 9.0]); px = np.array([100, 100, 105, 111, 89, 100, 100.])
    chk('ticks: entry = first tick at/after e + 2 s (105 at t=3, not the t=1 tick); stop 95 (A 10) is gapped by the 89 tick = fill 89 (-16)', tick_gen(ts, px, 0.0, 9.0, 10.0, 10.0, 2.0, 1) == (-16.0, 5.0, NM.X_STOP))
    chk('ticks: a smaller target (A_tgt 5 -> 110) fills AT the target (+5) when the 111 tick comes first; short side mirrored', tick_gen(ts, px, 0.0, 9.0, 10.0, 5.0, 2.0, 1) == (5.0, 4.0, NM.X_TGT) and tick_gen(ts, px, 0.0, 9.0, 10.0, 10.0, 2.0, -1)[2] == NM.X_TGT)
    rg = np.random.default_rng(1); same = True
    for _ in range(300):
        t_ = np.sort(rg.uniform(0, 300, 200)); p_ = 100 + np.cumsum(rg.normal(0, 3, 200)); e_ = float(rg.uniform(0, 100)); A_ = float(rg.uniform(2, 15)); sd_ = int(rg.choice([-1, 1]))
        same &= tick_gen(t_, p_, e_, 280.0, A_, A_, 2.0, sd_) == NM.tick_label_trade(t_, p_, e_, 280.0, 0.0, A_, 2.0, sd_)
    chk('tick_gen with equal stop / target distances reproduces NM.tick_label_trade on 300 random paths (row 429 / 427 walker)', same)
    chk('tick entry with no tick after e + 2 s (or none before the time exit) = no trade', tick_gen(ts, px, 8.5, 9.0, 10.0, 10.0, 2.0, 1)[2] == NM.X_NONE)
    # ---- minute walker twin
    same = True
    for _ in range(300):
        n_ = 40; o_ = 100 + np.cumsum(rg.normal(0, 2, n_)); h_ = o_ + np.abs(rg.normal(0, 2, n_)); l_ = o_ - np.abs(rg.normal(0, 2, n_)); c_ = (h_ + l_) / 2; A_ = float(rg.uniform(1, 8)); sd_ = int(rg.choice([-1, 1]))
        same &= trade_gen(o_, h_, l_, c_, 0, n_, A_, A_, sd_) == NM.trade_min(o_, h_, l_, c_, 0, n_, A_, sd_)
    chk('trade_gen with equal distances reproduces NM.trade_min exactly on 300 random minute paths', same)
    o_ = np.full(4, 100.0); chk('2 ATR arm: target 2A=20 reached -> +20; stop and target in one minute -> STOP -10; a later gap open through the stop fills at the open (-20)',
                                trade_gen(o_, np.array([100, 121, 100, 100.]), np.array([100, 99, 100, 100.]), o_, 0, 4, 10.0, 20.0, 1) == (20.0, 1, NM.X_TGT) and trade_gen(o_, np.array([100, 121.]), np.array([100, 89.]), o_[:2], 0, 2, 10.0, 20.0, 1)[0] == -10.0
                                and trade_gen(np.array([100, 100, 80.]), np.array([100, 100, 82.]), np.array([100, 100, 78.]), np.array([100, 100, 80.]), 0, 3, 10.0, 20.0, 1) == (-20.0, 2, NM.X_STOP))
    # ---- signal builders on synthetic bars
    Ms, Ss = NM.synth_minutes(40, seed=2); B15 = NM.aggregate(Ms, 15); a15, _p = NM.atr_series(B15); B15['atr'] = a15.astype(np.float32); d0 = int(B15['dm'][600]); mm = np.floor(np.array([36000.0]) / 60)
    sg, ok = sig_from_ticks(B15, [d0, d0, d0, d0], [40000.0, 60 * 940.0, 60 * 1260.0, 60 * 1379.5], [1, -1, 1, 1])
    jj = np.searchsorted(B15['dm'].astype(np.int64) * 10000 + B15['m_end'], d0 * 10000 + 666, 'right') - 1
    chk('tick signals: ATR = the 15m ATR14 closed by the signal minute (as of minute 666); hold = 180 min, RTH flat 15:50 (second-by-second: 09:40 + 3h = 12:40; 15:00 -> 15:50), a signal after 16:58 is dropped',
        len(sg['dm']) == 3 and abs(sg['atr'][0] - float(B15['atr'][jj])) < 1e-6 and list(sg['hend'][:3] - sg['sec'][:3]) == [10800.0, 10800.0, 78600.0 - 60 * 1260.0] and list(ok) == [True, True, True, False])
    Bt = B15['dm'].copy(); chk('ATR as-of: a bar more than 4 days old is no signal', not atr_asof(B15, [int(B15['dm'].max()) + 9], [600])[1][0] and atr_asof(B15, [int(B15['dm'][600])], [666])[1][0])
    gi = dict(key=np.arange(1, 11) * 15 + 10 * 10000, le=last_end_index(np.isin(np.arange(10), [6])), onn=np.isin(np.arange(10), [3, 4, 5]), dm=np.full(10, 10))
    gg = gate_at(gi, [10] * 6, [60, 100, 105, 135, 150, 20]); chk('Part G gate (Addendum 1): squeeze ON at the last closed 15m bar, or the release bar and the two after it; 3 bars after the release and before any squeeze = no', list(gg) == [True, True, True, True, False, False])
    fake = lambda ds, root='NQ': pd.DataFrame(dict(sec=np.arange(0, 80000, 1.0), price=100.0 + np.where(np.arange(0, 80000) < 40010, 0.0, 30.0)))  # noqa: E731
    old = ST.load_session; ST.load_session = fake
    try:
        d1 = day_ord('2016-10-04'); sgn = dict(dm=np.full(2, d1, np.int32), sec=np.array([39990.0, 40100.0]), hend=np.array([50000.0, 50000.0]), atr=np.array([5.0, 5.0]))
        Rw, nf_ = walk_ticks_sets({'t': sgn}, (1.0, 2.0))
    finally:
        ST.load_session = old
    r1 = Rw['t'][1.0]; chk('walk_ticks_sets on a fake tick day (price 100, +30 from t = 40010): the long entered at 40010 (after e + 2 s) ... first signal fills 100 and hits the +5 target (+5); the second (entry 100+30) sees no move (time exit 0); shorts stop out at the tick; exit clocks in minutes',
                           r1['gu'][0] == 5.0 and r1['xu'][0] == NM.X_TGT and r1['gu'][1] == 0.0 and r1['xu'][1] == NM.X_TIME and r1['gd'][0] == -30.0 and r1['xd'][0] == NM.X_STOP and abs(r1['eu'][0] - 40010.0 / 60) < 1e-9 and Rw['t'][2.0]['gu'][0] == 10.0
                           and nf_['t'] == 0)
    # level signals
    n = 40; dmx = 14500; secx = 36000.0 + 30.0 * np.arange(n); Bx = dict(dm=np.full(n, dmx, np.int32), sec_end=secx, fb=np.zeros(n, np.int8), f20=np.zeros(n, np.int8), dv_any=(np.zeros(n, np.int8), np.full(n, np.nan), np.full(n, -1, np.int64)))
    Bq = dict(dm=np.full(90, dmx, np.int32), m_end=(15 * np.arange(1, 91)).astype(np.int32), atr=np.full(90, 5.0, np.float32)); Bx['fb'][12] = 1; Bx['fb'][22] = 1
    EP = dict(g=np.array([10, 20, 38]), dm=np.full(3, dmx, np.int32), side=np.array([1, -1, 1], np.int8), level=np.array(['a', 'b', 'c']))
    ls = level_signals(Bx, EP, 'F-bar', Bq); chk('F-bar at levels: a + flip on bar 12 is in the bounce direction of the support episode at 10 (flagged), the + flip on 22 is AGAINST the resistance episode at 20 (not flagged); an episode without bar i+3 is dropped; entry = bar i+3 end, same for both arms',
                                                    list(ls['flag']) == [True, False] and list(ls['sec']) == [secx[13], secx[23]] and len(ls['dm']) == 2)
    Bx['f20'][11] = 1; Bx['f20'][14] = 1; l2 = level_signals(Bx, EP, 'F-20', Bq); chk('F-20 at levels: flips on the 3 bars AFTER the touch only (11 counts for episode 10, 14 is outside 11..13)', list(l2['flag']) == [True, False])
    dr_, pv_, cf_ = Bx['dv_any']; dr_[10], cf_[10] = 1, 12; dr_[20], cf_[20] = -1, -1; Bx['dv_any'] = (dr_, pv_, cf_); lc = level_signals(Bx, EP, 'C', Bq)
    chk('C at levels: only a divergence extreme in the bounce direction WITH a confirmation is flagged and enters at the confirmation bar (12) end; the unflagged arm enters after bar i + the flagged median delay (2)', list(lc['flag']) == [True, False] and list(lc['sec']) == [secx[12], secx[22]] and int(lc['delay'][0]) == 2)
    # replay check helper, bootstrap, holm, sequencing, plumbing
    mine = pd.DataFrame(dict(k=[1, 2, 3], v=[1.0, 2.0, 3.0])); svd = pd.DataFrame(dict(k=[1, 2, 4], v=[1.0, 2.5, 4.0])); cs = check_subset(mine, svd, ['k'], ['v'])
    chk('replay check helper: 2 of 3 saved rows found, 1 equal, 1 differs, 1 missing', cs['saved'] == 3 and cs['found'] == 2 and cs['equal'] == 1)
    sq_ = dict(dm=np.array([1, 1, 1, 2], np.int32), m_in=np.array([10, 20, 130, 20], np.int32)); chk('one position at a time: a signal while the earlier trade is open is skipped, the next after its exit is taken, a new session is independent',
                                                                                                    list(sequence_mask(sq_, np.array([100.0, 60.0, 200.0, 50.0]))) == [True, False, True, True])
    rg = np.random.default_rng(5); days_ = np.arange(14000, 14300); mk = lambda nn, mu: dict(dm=np.sort(rg.choice(days_, nn)).astype(np.int32), m_in=np.full(nn, 600, np.int32), net=rg.normal(mu, 20, nn), net7=np.zeros(nn), gross=np.zeros(nn), x=np.zeros(nn, np.int8), atr=np.full(nn, np.nan), side=np.zeros(nn, np.int8))
    A_, B_ = mk(900, 6.0), mk(900, 0.0); ds = diff_stats(A_, B_, days_, 14150, reps=5000); chk(f'difference test finds a planted +6 $ / trade gap (obs {ds["diff"]:+.2f}, p {ds["p_diff"]:.4f})', ds['p_diff'] < 0.01 and ds['diff_halves']['first'] > 0 and ds['diff_halves']['second'] > 0)
    from scipy.stats import binom
    fp = 0
    for k in range(NULL_SEEDS):
        r_ = np.random.default_rng(100 + k); a_ = dict(A_, dm=np.sort(r_.choice(days_, 300)).astype(np.int32), net=r_.normal(0, 20, 300)); b_ = dict(B_, dm=np.sort(r_.choice(days_, 300)).astype(np.int32), net=r_.normal(0, 20, 300))
        sa, ca = LA.day_vec(pd.DataFrame(dict(date=a_['dm'], net=a_['net'])), days_); sb, cb = LA.day_vec(pd.DataFrame(dict(date=b_['dm'], net=b_['net'])), days_); fp += int(boot_diff_p(sa, ca, sb, cb, 2500, seed=k)[0] < 0.10)
    bound = int(binom.ppf(0.999, NULL_SEEDS, 0.10)); chk(f'difference test on {NULL_SEEDS} no-effect seeds: {fp} p < 0.10 (binomial 99.9% bound {bound})', fp <= bound)
    one = np.r_[[0.005], np.full(12, 0.9)]; chk('Holm over 13: p = 0.005 among twelve 0.9s adjusts to 0.065 (passes 0.10), p = 0.01 to 0.13 (does not)', abs(V.holm(one)[0] - 0.065) < 1e-9 and V.holm(np.r_[[0.01], np.full(12, 0.9)])[0] > 0.10)
    old_pr = globals()['PLACEBO_REPS']; globals()['PLACEBO_REPS'] = 5
    try:
        Mx, Sx = NM.synth_minutes(130, seed=5); Bf = NM.aggregate(Mx, 15); F, atr, okk = NM.features(Bf, NM.delta_time_bars(Bf, Sx), NM.slot_vol_z(Bf)); so = Sx.off.to_numpy(); si = np.searchsorted(so, Bf['gm'], 'right') - 1; Bf['sess_last'] = (so + Sx.n.to_numpy() - 1)[si]
        Bf['F'], Bf['atr'], Bf['valid'] = F, atr, NM.sample_flags(Bf, F, okk, atr); qq = squeeze_series(Bf); idx = np.flatnonzero(Bf['valid'])[::37]; sgx = sig_from_time_bars(Bf, idx, np.where(np.arange(len(idx)) % 2 == 0, 1, -1), Bf['sess_last']); sgx = take(sgx, np.flatnonzero(sgx['i1'] > sgx['i0']))
        Rx = {tm: walk(sgx, Mx, tm) for tm in (1.0, 2.0)}; trx = trades_from(sgx, Rx[1.0]); dayx = np.unique(Mx['dm']); stx = arm_stats(trx, dayx, int(np.median(dayx)), reps=2500); amx = asym_arm(sgx, Rx[2.0])
        i0n, i1n = NM.min_bounds(Bf, idx, Bf['sess_last'][idx]); plumb = stx['n'] > 0 and np.isfinite(stx['mean_net_base']) and 0 <= stx['p_net_gt0'] <= 1 and amx['n'] == stx['n'] and (sgx['i0'] >= 0).all() and (sgx['m_in'] <= NM.LAST_ENTRY_M + 60).all() and len(i0n) == len(idx)
        qs = part_s_plumbing(Bf, qq); oldw = dict(WINDOWS); WINDOWS['S'] = (ord_date(int(dayx.min())), ord_date(int(dayx.max()))); cx = dict(SA=dict(ord=dayx.astype(np.int64)))
        fl = np.arange(len(sgx['dm'])) % 3 == 0; ev = {}
        for kd in ('net', 'iut'):
            sp_ = dict(part='S', kind=kd, win='S', sig=dict(sgx, flag=fl) if kd == 'iut' else sgx); ev[kd] = eval_test('T', sp_, cx, Rx)
        WINDOWS.update(oldw); fake = {t: dict(p=0.9, halves=[1.0, 1.0], per_week=1.0, reading='x') for t in TEST_IDS}; fake['S_4h_S1']['p'] = 0.001; vd = verdicts(fake)
        ev_ok = ev['net']['p'] <= 1 and 0 <= ev['iut']['p'] <= 1 and ev['iut']['p'] >= ev['iut']['p_diff_only'] and 'arm_2atr_with_placebo' in ev['iut'] and vd['S']['PASS'] and not vd['G']['PASS'] and fake['S_4h_S1']['holm_p'] < 0.10 and all(isinstance(ev[k]['reading'], str) for k in ev)
    finally:
        globals()['PLACEBO_REPS'] = old_pr
    chk(f'end-to-end plumbing on synthetic bars (squeeze -> signals -> walk -> sequencing -> stats -> 2 ATR arm + placebo): runs, shapes consistent, n {stx["n"]}; every entry minute is a bar CLOSE (cv-118)', plumb and qs)
    chk('eval_test (net and intersection-union kinds), 2 ATR arm + placebo, readings and verdicts() (Holm 0.10 over the ids, parts) run on synthetic signals; iut p = the larger of its two p-values', ev_ok)
    print(f'{sum(res)}/{len(res)} checks passed'); sys.exit(0 if all(res) else 1)


def part_s_plumbing(B, q):
    """The Part S selection on a synthetic bar dict: the S2 mask is a subset of the S1 fires and every selected bar closes before the last-entry minute."""
    f = q['fire']; s2 = s2_mask(f, B['F'][:, 4]); return bool((~s2 | (f != 0)).all()) and bool((B['m_end'][f != 0] % 15 == 0).all())


if __name__ == '__main__':
    stage = sys.argv[1] if len(sys.argv) > 1 else ''
    {'selftest': selftest, 'dry': dry, 'run': run_stage}.get(stage, lambda: sys.exit('usage: squeeze_flip_cvd.py selftest | dry | run'))()
