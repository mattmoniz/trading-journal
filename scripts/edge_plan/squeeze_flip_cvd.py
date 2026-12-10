"""Row 430: Bollinger squeeze, delta flip, CVD divergence, on price alone and at levels / with setups. FROZEN plan: docs/SQUEEZE_DELTA_FLIP_CVD_PREREG_20261209.md (family squeeze_flip_cvd_20261209).
Explore only: nothing after 2020-12-31 is ever read (hard guard). Reuses (hr-022, no re-implementation): row 429's minute-bar cache, time-bar aggregation, ATR, flat clock, trade walk (cv-030 gap fills), one-position sequencer
and look bridge pattern (next_move_seq.py); row 428's touch episodes (scratch/edge_plan/level_touch_measures/episodes.parquet); row 427's cost / day-vector / day-block p (level_absorb.py); the setups' own historical replays
for Part G (break and run = row 325: range_traverse.events + globex_break_run.trades; strong open = row 304: opening_half_hour_vault.table / rule_events IN_BEFORE). Never reads active_setups or any live / forward log.
Built to the prereg body + ADDENDUM 1 (squeeze = Bollinger inside Keltner >= 3 bars, fire on the RELEASE bar with the TTM momentum sign; Part G gate = squeeze ON or <= 2 bars after release; F-20 needs the bar's own sign; F / C entries 2 s after the 500V bar end on ticks; C = completed-swing-pivot divergence with a 3-bar confirmation).
Any resolved ambiguity is marked `AMBIG:` and listed in the hand-off report.
BUG-FIX ADDENDUM (2026-12-09 night, after an independent review of this script; the coordinator's decisions, to be written into the prereg before the rerun):
 (1) C at levels: an episode with a bounce-direction extreme that is NOT confirmed leaves the rest arm (its membership was only knowable 3 bars after its entry) and is reported as its own arm; rest = touch bars with no
     bounce-direction extreme. The counted 'above rest' leg compares the flagged arm with the rest arm entered 0 / 1 / 2 / 3 bars late, the four means weighted by the flagged arm's own delay shares (hr-042); days are
     resampled once and both arms recomputed inside each resample (hr-041). Reported only: rest at delay 0, and the old rest arm (rest + unconfirmed at delay 0).
 (2) A divergence needs a NEW extreme: the bar's high above EVERY high since the pivot (mirrored for lows), in the price-only and the level form. The old loose reading (any bar beyond the pivot) is reported only.
 (3) C at levels also needs the flagged arm's own mean positive in both halves. (4) The day list of the 2016-10.. parts = minute-cache sessions + the 500V dates (a trade outside the day list is refused, not dropped).
 (5) Every as-of lookup refuses keys that are not strictly increasing; level episodes -> signals (and ATR / gate resolution) is printed and fails hard below 99%. (6) F-bar carries the sign through an exactly-zero bar.
 (7) Selftests that could not fail were replaced. `run` refuses to reuse a look once a result exists (see resolve_look).
Stages (argv[1]):  selftest  synthetic checks only.   dry  OUTCOME-FREE counts per counted test (signals, trades possible, per week, by year, RTH vs Globex) + resolution + replay event checks.
                   run [--rerun-look <label>]  logs ONE EXPLORE look (13 tests) BEFORE reading any outcome, then every part, Holm over 13, reported-only arms, JSON report. (NOT RUN BY ITS AUTHOR.)
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/squeeze_flip_cvd.py <stage>"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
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
SEED, PLACEBO_REPS, SEL_REPS, NULL_SEEDS = NM.SEED, 200, 2500, 300                 # 300 no-effect seeds: the binomial 99.9% bound at alpha 0.10 then catches a DOUBLED false-positive rate with > 95% power (selftest prints it)
RESOLVE_MIN = 0.99                                                           # hard floor (bug-fix addendum 5): share of level episodes that become signals, of tick candidates with an ATR, of Part G events with a gate bar
PREFIX_COPY = 'result_prefix_20261209.json'                                  # the pre-fix result is copied here (once) before a rerun overwrites result.json
LOOK_LABEL = ('row 430: Bollinger/Keltner squeeze release (S 4h/1h/15m x plain/volume), squeeze as a gate on break-and-run + strong open (G), delta flips at levels and anywhere (F), CVD pivot divergence at levels and '
              'anywhere (C); net $ per trade, day-block p, Holm 0.10 over 13')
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


def need_sorted(key, what, strict=True):
    """Hard stop when an array an as-of lookup (np.searchsorted) runs on is out of order: on an unordered key the lookup returns a WRONG row without any error (the 2026-12-09 cache-order failure: ~70% of the level
    episodes silently lost their 15m ATR). strict = strictly increasing (no duplicate key either)."""
    d = np.diff(np.asarray(key).astype(np.int64)); bad = int((d <= 0).sum() if strict else (d < 0).sum())
    if bad:
        sys.exit(f'{what}: not in {"strictly " if strict else ""}increasing order ({bad} breaks): refused (an as-of lookup on it would silently return wrong rows)')


def bar_key(B):
    """(trade date, bar-close minute) key of a time-bar dict, checked strictly increasing before any lookup runs on it."""
    key = B['dm'].astype(np.int64) * 10000 + B['m_end'].astype(np.int64); need_sorted(key, 'time bars (trade date, close minute)'); return key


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
    """ATR14 of the last 15m bar whose CLOSE is at or before minute m_in (row 429's convention: bars continue across sessions; a bar more than 4 days old, or an ATR under the data floor, = no signal).
    The bar key is checked strictly increasing first (bar_key): the lookup is only an as-of on ordered bars."""
    key = bar_key(B15); j = np.searchsorted(key, np.asarray(dm, np.int64) * 10000 + np.asarray(m_in, np.int64), 'right') - 1; jj = np.maximum(j, 0)
    a = B15['atr'][jj].astype(np.float64); ok = (j >= 0) & ((np.asarray(dm) - B15['dm'][jj]) <= 4) & np.isfinite(a) & (a >= NM.MIN_ATR_PTS); return np.where(ok, a, np.nan), ok


def sig_from_ticks(B15, dm, sec, side, extra=None):
    """Parts F, C (Addendum 1): signal = the end of a 500V bar (seconds since 18:00); entry = the first tick 2 s later (row 427's latency, LA.LAT_PRIMARY); exit distances = the 15m ATR14 closed by the signal minute;
    time exit after 12 x 15 minutes, never past the flat clock (15:50 for 09:30-15:50 signals, else 16:59: NM.flat_minute at the signal minute). A signal after 16:58, without a usable ATR or without time left = dropped;
    out['drops'] counts every dropped candidate by its first failing reason (a plain dict: take() carries it along unchanged), so a silent loss is visible (bug-fix addendum 5)."""
    dm = np.asarray(dm, np.int32); sec = np.asarray(sec, float); atr, ok2 = atr_asof(B15, dm, np.floor(sec / 60.0).astype(np.int64)); hend = np.minimum(sec + NM.H * FLIP_HOLD_TF * 60.0, NM.flat_minute(sec / 60.0) * 60.0)
    late = sec / 60.0 > NM.LAST_ENTRY_M; short = ~(hend > sec + LA.LAT_PRIMARY + 1.0); ok = ok2 & ~late & ~short
    out = dict(dm=dm[ok], m_in=(sec / 60.0)[ok], sec=sec[ok], side=np.asarray(side, np.int8)[ok], hend=hend[ok], atr=atr[ok], occ=(hend / 60.0)[ok])
    for k, v in (extra or {}).items():
        out[k] = np.asarray(v)[ok]
    out['drops'] = dict(candidates=int(len(sec)), no_atr=int((~ok2).sum()), after_last_entry=int((ok2 & late).sum()), no_time_left=int((ok2 & ~late & short).sum()), kept=int(ok.sum()))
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
    for nm, s in sigs.items():
        need_sorted(s['dm'], f'tick signal set {nm} (trade date)', strict=False)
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
    """F-bar: the bar's own delta has the OPPOSITE sign of the last earlier bar of the same trading day whose delta was not exactly zero. Bug-fix addendum 6: an exactly-zero bar carries the previous sign (as F-20
    already did), so +, 0, - is a flip on the third bar ('delta goes from positive to negative or the reverse'). AMBIG: the carried sign restarts each trading day and a zero bar itself never flips.
    Returns +1 (negative -> positive) / -1 / 0."""
    dm = np.asarray(dm); s = np.sign(2.0 * np.asarray(buy, float) - NM.VB); carried = pd.Series(np.where(s != 0, s, np.nan)).groupby(dm, sort=False).ffill().to_numpy()
    same = np.r_[False, dm[1:] == dm[:-1]]; prev = np.where(same, np.r_[np.nan, carried[:-1]], np.nan)
    with np.errstate(invalid='ignore'):
        return np.where((s != 0) & np.isfinite(prev) & (s * prev < 0), s, 0).astype(np.int8)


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


def pivot_divergence(h, l, c, cvd, pos, W, K, CB, any_pivot, strict=True):
    """CVD divergence against a completed swing pivot (see _pivot_div). strict=True (bug-fix addendum 2, the counted definition): the extreme bar must make a NEW extreme, its high above EVERY high since the pivot
    (h[t] > max(h[p+1 .. t-1]); mirrored for lows). strict=False = the old loose reading (any bar beyond the pivot), reported only."""
    f = lambda a: np.ascontiguousarray(a, np.float64)  # noqa: E731
    return _pivot_div(f(h), f(l), f(c), f(cvd), np.ascontiguousarray(pos, np.int64), int(W), int(K), int(CB), bool(any_pivot), bool(strict))


@nb.njit(cache=False)
def _pivot_div(h, l, c, cvd, pos, W, K, CB, any_pivot, strict):
    """Addendum 1 CVD divergence against a COMPLETED swing pivot, all inside the current CVD session. A pivot high p has K lower highs on each side (its K later bars are closed before the new extreme bar t: p <= t - K - 1) and
    lies in the session's last W bars (p >= t - W, p - K inside the session). Bearish extreme at t: h[t] > h[p] and cvd[t] < cvd[p], and (strict) h[t] above every high of the bars between p and t (mx below).
    any_pivot False: only the MOST RECENT completed pivot is tested (price-only form);
    True: any pivot in the window may be the one (level form; the highest qualifying pivot is used). Bullish = mirrored on lows with cvd[t] > cvd[p]. A bar that qualifies both ways is dropped. Confirmation: the first
    bar in t .. t + CB (same session) whose close is back beyond the pivot (below the pivot high / above the pivot low). Returns per bar t: dir (-1 bearish, +1 bullish, 0), pivot price, confirmation bar (-1 = none)."""
    n = len(h); dr = np.zeros(n, np.int8); pv = np.full(n, np.nan); cf = np.full(n, -1, np.int64)
    for t in range(n):
        if pos[t] < 2 * K + 1:
            continue
        lo = max(t - W, t - pos[t] + K); bear = False; bull = False; pb = 0.0; pl = 0.0; fh = False; fl = False; mx = h[t - 1]; mn = l[t - 1]
        for q in range(t - K, t - 1):                                         # mx / mn = highest high / lowest low of the bars strictly between the candidate pivot p and t
            mx = max(mx, h[q]); mn = min(mn, l[q])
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
                if h[t] > h[p] and (h[t] > mx or not strict) and cvd[t] < cvd[p] and ((not bear) or h[p] > pb):
                    bear = True; pb = h[p]
            if lp and (any_pivot or not fl):
                fl = True
                if l[t] < l[p] and (l[t] < mn or not strict) and cvd[t] > cvd[p] and ((not bull) or l[p] < pl):
                    bull = True; pl = l[p]
            if (not any_pivot) and fh and fl:
                break
            mx = max(mx, h[p]); mn = min(mn, l[p])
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
    B['dv_any'] = pivot_divergence(h, l, c, cv, B['pos'], DIV_W, PIV_K, CONF_BARS, True); B['dv_last'] = pivot_divergence(h, l, c, cv, B['pos'], DIV_W, PIV_K, CONF_BARS, False)       # counted: a NEW extreme (strict)
    B['dv_any_loose'] = pivot_divergence(h, l, c, cv, B['pos'], DIV_W, PIV_K, CONF_BARS, True, False); B['dv_last_loose'] = pivot_divergence(h, l, c, cv, B['pos'], DIV_W, PIV_K, CONF_BARS, False, False); return B   # reported only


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
    E = E[(E.date >= P_FIRST) & (E.date <= LAST_OK)].reset_index(drop=True); need_sorted(B5['dm'], '500V bars (trade date)', strict=False)
    dm =(pd.to_datetime(E.date).to_numpy().astype('datetime64[D]') - np.datetime64('1970-01-01')).astype(np.int64); st = np.searchsorted(B5['dm'], dm, 'left'); cnt = np.searchsorted(B5['dm'], dm, 'right') - st
    g = st + E.bar.to_numpy(); gg = np.minimum(g, len(B5['dm']) - 1); ok = (E.bar.to_numpy() < cnt) & (np.abs(B5['sec_end'][gg] - E.end_sec.to_numpy()) < 1e-3) & (B5['dm'][gg] == dm)
    return dict(g=g[ok], dm=dm[ok].astype(np.int32), side=E.side.to_numpy()[ok].astype(np.int8), level=E.level.to_numpy()[ok]), int((~ok).sum())


def level_signals(B5, EP, kind, B15, dv=None):
    """Per-episode tick signals for the level tests, ALL episodes (arms are masks over them); the trade is the bounce direction (= the episode's side).
    'F-bar' / 'F-20': flag = a flip in the bounce direction on one of the 3 bars after the touch bar; entry = 2 s after the END OF BAR i+3 for every episode (AMBIG: one common entry time for both arms, so the arms
    differ only in the flip: hr-041 / hr-042; an episode without bar i+3 on its date is dropped).
    'C': flag = an Addendum-1 divergence EXTREME on the touch bar i in the bounce direction (bearish at a resistance, bullish at a support; pivot anywhere in the 60-bar window) that is CONFIRMED within 3 bars; flagged
    entry = 2 s after the confirmation bar's end.
    BUG-FIX ADDENDUM: for 'C' this one-set form (kept for the tracking tournament, which trades the flagged rows) enters every unflagged episode at the touch bar; the research test uses c_level_sets. `dv` = a
    pivot_divergence result in place of B5['dv_any']. Every returned set carries sig['resolve'] (episodes -> signals accounting)."""
    g, n = EP['g'], len(B5['dm']); every = np.ones(len(g), bool)
    if kind == 'C':
        flag, ext, delay = c_flags(B5, EP, dv); return episode_sig(B5, EP, B15, every, np.where(flag, g + delay, g), dict(flag=flag, ext=ext, delay=delay))
    fd = B5['fb'] if kind == 'F-bar' else B5['f20']; flag = np.zeros(len(g), bool)
    for k in range(1, FLIP_AFTER + 1):
        gk = np.minimum(g + k, n - 1); flag |= (g + k < n) & (B5['dm'][gk] == EP['dm']) & (fd[gk] == EP['side'])
    return episode_sig(B5, EP, B15, every, g + FLIP_AFTER, dict(flag=flag))


def episode_sig(B5, EP, B15, sel, b, extra=None):
    """Tick signals of the episodes `sel` (boolean over EP), each entered 2 s after the end of 500V bar b (a bar on another trading day / past the data = dropped), trade = the bounce direction. sig['resolve'] counts
    what happened to every selected episode, outcome-free (bug-fix addendum 5: nothing is dropped silently)."""
    n = len(B5['dm']); ix = np.flatnonzero(sel); bb = np.asarray(b, np.int64)[ix]; ok0 = (bb < n) & (B5['dm'][np.minimum(bb, n - 1)] == EP['dm'][ix]); ix, bb = ix[ok0], bb[ok0]
    ex = dict(level=np.asarray(EP['level'])[ix], touch_bar=EP['g'][ix]); ex.update({k: np.asarray(v)[ix] for k, v in (extra or {}).items()})
    sig, _ = sig_from_ticks(B15, EP['dm'][ix], B5['sec_end'][bb], EP['side'][ix], ex); d = sig['drops']
    sig['resolve'] = dict(episodes=int(np.sum(sel)), no_bar=int((~ok0).sum()), no_atr=d['no_atr'], after_last_entry=d['after_last_entry'], no_time_left=d['no_time_left'], signals=d['kept'])
    return take(sig, time_order(sig))


def c_flags(B5, EP, dv=None):
    """Per episode: ext = a divergence EXTREME on the touch bar in the bounce direction; flag = ext AND confirmed within CONF_BARS; delay = confirmation bar - touch bar for the flagged (0 otherwise)."""
    dr, _, cf = B5['dv_any'] if dv is None else dv; g = EP['g']; ext = dr[g] == EP['side']; flag = ext & (cf[g] >= 0); return flag, ext, np.where(flag, cf[g] - g, 0).astype(np.int64)


def c_level_sets(B5, EP, B15, dv=None):
    """The arms of C at levels (bug-fix addendum 1) as separate tick signal sets: 'flag' = confirmed bounce-direction extreme, entered after its confirmation bar (column delay = 0..3 bars); 'unconf' = an extreme
    that is NOT confirmed within 3 bars, entered at the touch bar (its own reported arm: that it is unconfirmed is only known 3 bars after this entry, so it is in no comparison); 'rest0'..'rest3' = touch bars with
    NO bounce-direction extreme, the same episodes entered 0 / 1 / 2 / 3 bars after the touch bar (AMBIG: a rest episode without bar i+k on its trading day is missing from delay k only);
    'old_rest' = the old rest arm (rest + unconf at the touch bar), reported only."""
    flag, ext, delay = c_flags(B5, EP, dv); g = EP['g']; S = dict(flag=episode_sig(B5, EP, B15, flag, g + delay, dict(delay=delay)), unconf=episode_sig(B5, EP, B15, ext & ~flag, g))
    for k in range(CONF_BARS + 1):
        S[f'rest{k}'] = episode_sig(B5, EP, B15, ~ext, g + k)
    S['old_rest'] = episode_sig(B5, EP, B15, ~flag, g); return S


def anywhere_signals(B5, dirs, B15):
    """Signals for 'anywhere' tests: every bar with a non-zero direction in `dirs` (flip / confirmed divergence direction), trade in that direction, entry 2 s after the bar's end."""
    idx = np.flatnonzero(dirs != 0); sig, ok = sig_from_ticks(B15, B5['dm'][idx], B5['sec_end'][idx], dirs[idx]); return take(sig, time_order(sig))


# ------------------------------------------------------------------ statistics: arms, day-block p (row 427's boot_p), difference p (same bootstrap recipe), halves, RTH / Globex, years
def years_of(dm):
    return (np.datetime64('1970-01-01') + np.asarray(dm).astype('timedelta64[D]')).astype('datetime64[Y]').astype(int) + 1970


def sub_R(R, ix):
    return {k: v[ix] for k, v in R.items()}


def trades_from(sig, R, cols=()):
    """Pick the real side from walk results R aligned with `sig` (sorted by (dm, m_in): every builder sorts) -> one position at a time. Returns the trade dict of the taken signals (+ the signal columns `cols`)."""
    g, ex, x = pick_side(sig, R); keep = sequence_mask(sig, ex); tr = dict(dm=sig['dm'][keep], m_in=sig['m_in'][keep], gross=g[keep], x=x[keep], atr=sig['atr'][keep], side=sig['side'][keep])
    tr.update({c: sig[c][keep] for c in cols})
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
        s, c = day_vec(tr, days); r['p_net_gt0'] = float(LA.boot_p(s, c, 1, reps=reps))
    return r


def day_vec(tr, days):
    """LA.day_vec (per-day net sum and trade count over `days`) on a trade dict, with the guard it lacks: a trade on a date outside `days` would silently leave the bootstrap while still counting in n and the
    mean (bug-fix addendum 4) -> refused."""
    if len(tr['dm']) and not bool(np.isin(tr['dm'], days).all()):
        sys.exit(f"{int((~np.isin(tr['dm'], days)).sum())} trades fall on dates outside the day list: refused (they would be left out of the day-block bootstrap)")
    return LA.day_vec(pd.DataFrame(dict(date=tr['dm'], net=tr['net'])), days)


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
    sa, ca = day_vec(A, days); sb, cb = day_vec(Bc, days)
    p, obs = boot_diff_p(sa, ca, sb, cb, reps) if len(A['dm']) and len(Bc['dm']) else (1.0, float('nan')); out = dict(arm_flagged=arm_stats(A, days, mid, p=False), arm_rest=arm_stats(Bc, days, mid, p=False), diff=obs, p_diff=p)
    dd = lambda ma, mb: (float(A['net'][ma].mean() - Bc['net'][mb].mean()) if ma.any() and mb.any() else None)  # noqa: E731
    out['diff_halves'] = dict(first=dd(A['dm'] <= mid, Bc['dm'] <= mid), second=dd(A['dm'] > mid, Bc['dm'] > mid)); ra, rb = [(T['m_in'] >= RTH_LO) & (T['m_in'] < RTH_HI) for T in (A, Bc)]
    out['diff_rth'] = dd(ra, rb); out['diff_globex'] = dd(~ra, ~rb); return out


# ------------------------------------------------------------------ C at levels (bug-fix addendum 1): flagged arm vs the rest arm entered with the flagged arm's own delay mix
def matched_stat(A, C, F, S_, N_):
    """mean(flagged) - sum_k (share of the flagged trades entered k bars late) x mean(rest entered k bars late), from sums: A / C = flagged net / count, F[k] = flagged count at delay k, S_[k] / N_[k] = rest net /
    count at delay k. Scalars (observed) or [reps] arrays (resamples)."""
    Cs = np.maximum(C, 1); return A / Cs - sum((F[k] / Cs) * (S_[k] / np.maximum(N_[k], 1)) for k in range(len(F)))


def boot_matched_p(sa, ca, fk, sr, cr, reps=LA.REPS, seed=SEED):
    """One-sided p for matched_stat > 0. Days are resampled ONCE per draw (validate.py's index generator, mean block 1 = whole days, as LA.boot_p) and the flagged arm, the four rest arms AND the delay weights are
    all recomputed from those same resampled days in the same pass (hr-041); centred like LA.boot_p. fk / sr / cr = [K, days] arrays. Returns (p, observed difference)."""
    rng = np.random.default_rng(seed); K = len(fk); nb_ = max(reps // 2500, 1); ge = 0
    obs = float(matched_stat(sa.sum(), ca.sum(), [fk[k].sum() for k in range(K)], [sr[k].sum() for k in range(K)], [cr[k].sum() for k in range(K)]))
    for _ in range(nb_):
        ix = V._stationary_idx(len(sa), 1, 2500, rng)
        d = matched_stat(sa[ix].sum(1), ca[ix].sum(1), [fk[k][ix].sum(1) for k in range(K)], [sr[k][ix].sum(1) for k in range(K)], [cr[k][ix].sum(1) for k in range(K)]); ge += int(((d - obs) >= obs).sum())
    return (1 + ge) / (nb_ * 2500 + 1), obs


def delay_counts(tr, days, K):
    """[K, days] number of the trades entered k bars late on each day (`days` ascending; every trade date is in it: day_vec checks)."""
    pos = np.searchsorted(days, tr['dm']); return np.stack([np.bincount(pos[tr['delay'] == k], minlength=len(days)).astype(float) for k in range(K)])


def matched_from(trF, trR, sel_f=None, sel_r=None):
    """(difference, delay-matched rest mean, weights) from trade dicts, optionally inside boolean masks (the halves). None when the flagged arm is empty or a needed rest delay has no trade."""
    K = len(trR); f = np.ones(len(trF['dm']), bool) if sel_f is None else sel_f
    if not f.any():
        return None, None, None
    w = [float((trF['delay'][f] == k).mean()) for k in range(K)]; r = [trR[k]['net'] if sel_r is None else trR[k]['net'][sel_r[k]] for k in range(K)]
    if any(w[k] > 0 and not len(r[k]) for k in range(K)):
        return None, None, w
    m = float(sum(w[k] * r[k].mean() for k in range(K) if w[k] > 0)); return float(trF['net'][f].mean() - m), m, w


def c_level_eval(sets, Rt, days, mid, reps=LA.REPS):
    """C at levels. Counted p = the larger of (flagged arm net > 0) and (flagged > delay-matched rest). AMBIG: the delay weights are the shares of the flagged arm's TAKEN trades (after its own one-position
    sequencing), recomputed inside every resample and inside each half; each of the four rest-delay arms is sequenced on its own like every arm. halves = [matched difference first, second, flagged net first, second]:
    all four must be positive (bug-fix addendum 3). Reported only: the unconfirmed-extreme arm, each rest delay, flagged vs rest at delay 0, flagged vs the OLD rest arm (rest + unconfirmed at delay 0)."""
    K = CONF_BARS + 1; T = lambda nm, cols=(): trades_from(sets[nm], Rt[nm][1.0], cols)  # noqa: E731
    trF, trU, trO = T('flag', ('delay',)), T('unconf'), T('old_rest'); trR = [T(f'rest{k}') for k in range(K)]; sa, ca = day_vec(trF, days); fk = delay_counts(trF, days, K); v = [day_vec(t, days) for t in trR]
    sr, cr = np.stack([x[0] for x in v]), np.stack([x[1].astype(float) for x in v]); d_all, m_all, w = matched_from(trF, trR); fs = arm_stats(trF, days, mid, reps=reps); p_f = fs.get('p_net_gt0', 1.0)
    p_d, obs = boot_matched_p(sa.astype(float), ca.astype(float), fk, sr, cr, reps) if d_all is not None else (1.0, float('nan'))
    hd = [matched_from(trF, trR, m_(trF['dm']), [m_(t['dm']) for t in trR])[0] for m_ in ((lambda x: x <= mid), (lambda x: x > mid))]
    rep = {}
    for nm, B_ in (('rest_delay0', trR[0]), ('old_rest_delay0', trO)):
        ds = diff_stats(trF, B_, days, mid, reps); rep[nm] = {k: ds[k] for k in ('arm_rest', 'diff', 'p_diff', 'diff_halves')}
    uns = {}
    for nm in sets:
        g, _, x = pick_side(sets[nm], Rt[nm][1.0]); nt = LA.net_usd(g[x > 0], 1, LA.SLIP_BASE); uns[nm] = [int(len(nt)), float(nt.mean()) if len(nt) else None]
    res = dict(kind='clevel', p=float(max(p_d, p_f)), p_diff_matched=float(p_d), p_flagged_gt0=float(p_f), diff_matched=obs, matched_rest_mean=m_all, delay_weights=w, flagged_stats=fs,
               halves=[hd[0], hd[1], fs['halves']['first'][1], fs['halves']['second'][1]], halves_labels=['matched difference, first half', 'matched difference, second half', 'flagged net, first half', 'flagged net, second half'],
               per_week=fs['per_week'], rest_by_delay={k: arm_stats(trR[k], days, mid, p=False) for k in range(K)}, unconfirmed_arm=arm_stats(trU, days, mid, reps=reps), reported=rep, unsequenced=uns,
               resolve={nm: s.get('resolve') for nm, s in sets.items()})
    if 2.0 in Rt['flag']:
        res['arm_2atr_with_placebo'] = asym_arm(sets['flag'], Rt['flag'][2.0])
    return res


# ------------------------------------------------------------------ context (outcome-free inputs) and the signal sets of every counted test
def context():
    M, S, _ = NM.load_minutes(); guard_ord(M['dm']); need_sorted(M['dm'].astype(np.int64) * 10000 + M['m'].astype(np.int64), 'minute table (trade date, minute)'); return dict(M=M, S=S, SA=session_arrays(S), tf={})


def tf_bars(ctx, name):
    """One timeframe's bars (loaded once); their (trade date, close minute) key is checked strictly increasing the first time they are handed out, whoever supplied them."""
    if name not in ctx['tf']:
        B = NM.load_tf(name); guard_ord(B['dm']); ctx['tf'][name] = B
    if name not in ctx.setdefault('key_ok', set()):
        bar_key(ctx['tf'][name]); ctx['key_ok'].add(name)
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
    return dict(key=bar_key(B15), le=last_end_index(sq['end']), onn=sq['onn'], dm=B15['dm'])


def gate_lookup(gi, dm, m_sig):
    """(index of the latest 15m bar closed by the signal minute, found = such a bar exists and is at most 4 days old); the key is checked strictly increasing first."""
    need_sorted(gi['key'], 'gate bars (trade date, close minute)'); dm = np.asarray(dm, np.int64); j = np.searchsorted(gi['key'], dm * 10000 + np.asarray(m_sig, np.int64), 'right') - 1; jj = np.maximum(j, 0)
    return jj, (j >= 0) & ((dm - gi['dm'][jj]) <= 4)


def gate_at(gi, dm, m_sig):
    """Addendum 1: True when, at the signal (trade date dm, signal time = minute m_sig since 18:00), the latest 15m bar CLOSED by then shows a squeeze ON (>= 3 bars) or is at most 2 bars after a release bar (the
    release bar and the two after it: AMBIG, 'within 2 bars')."""
    jj, ok = gate_lookup(gi, dm, m_sig); e = gi['le'][jj]; return ok & (gi['onn'][jj] | ((e >= 0) & ((jj - e) <= GATE_AFTER)))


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


def win_days(SA, w, extra=None):
    """(ascending day list, date midpoint) of a window. `extra` = further trade-date ordinals to include (bug-fix addendum 4: the 500V dates, 15 of which are not minute-cache sessions)."""
    a, b = (day_ord(x) for x in WINDOWS[w]); o = np.asarray(SA['ord'], np.int64) if extra is None else np.union1d(np.asarray(SA['ord'], np.int64), np.asarray(extra, np.int64)); return o[(o >= a) & (o <= b)], (a + b) // 2


def ctx_days(ctx, w):
    """This script's day list of a window: window P (Parts G, F, C) = minute-cache sessions + the 500V dates; window S = the minute-cache sessions."""
    return win_days(ctx['SA'], w, ctx.get('days500') if w == 'P' else None)


def resolution_rows(specs):
    """Outcome-free accounting of every tick signal set (bug-fix addendum 5). Level sets: episodes of the arm -> signals. 'Anywhere' sets: candidate bars -> a usable 15m ATR found (a candidate after 16:58 or
    without time left is a legitimate drop, shown but not judged)."""
    rows = []
    for tid, sp in specs.items():
        for nm, s in (sp['sets'].items() if 'sets' in sp else [('', sp['sig'])]):
            if 'resolve' in s:
                r = s['resolve']; rows.append(dict(set=f'{tid} {nm}'.strip(), basis='episodes -> signals', n=r['episodes'], ok=r['signals'], detail={k: r[k] for k in ('no_bar', 'no_atr', 'after_last_entry', 'no_time_left')}))
            elif 'drops' in s:
                d = s['drops']; rows.append(dict(set=tid, basis='candidates -> ATR found', n=d['candidates'], ok=d['candidates'] - d['no_atr'], detail={k: d[k] for k in ('no_atr', 'after_last_entry', 'no_time_left')}))
    for r in rows:
        r['share'] = r['ok'] / r['n'] if r['n'] else 1.0
    return rows


def check_resolution(rows, floor=RESOLVE_MIN):
    """Hard failure when any set resolves under the floor (the 2026-12-09 failure resolved 30% and printed nothing)."""
    bad = [r for r in rows if r['share'] < floor]
    if bad:
        sys.exit('RESOLUTION FAILURE (refused, nothing is read further): ' + '; '.join(f"{r['set']}: {r['ok']} of {r['n']} ({r['share']:.4f}) {r['basis']} {r['detail']}" for r in bad))


def print_resolution(rows):
    for r in rows:
        print(f"  {r['set']:24s} {r['basis']:24s} {r['ok']:7d} of {r['n']:7d} ({r['share']:.5f})  {r['detail']}")


def check_days(ctx, specs):
    """Outcome-free refusal (bug-fix addendum 4): every signal's trade date must be in its window's day list, or its trades would be left out of the day-block bootstrap."""
    for tid, sp in specs.items():
        days, _ = ctx_days(ctx, sp['win'])
        for nm, s in (sp['sets'].items() if 'sets' in sp else [('', sp['sig'])]):
            bad = int((~np.isin(s['dm'], days)).sum())
            if bad:
                sys.exit(f'{tid} {nm}: {bad} signals on trade dates outside the window {sp["win"]} day list: refused')


def build_signals(ctx):
    """{test id: spec} for every counted test except Part G (see g_build), plus the reported-only sets: F_ANY_BAR, and C_ANY_LOOSE / C_LEVEL_LOOSE = the two C tests under the OLD loose divergence reading (bug-fix
    addendum 2). spec = dict(part, kind, win, sig) or, for C at levels (kind 'clevel'), dict(part, kind, win, sets = c_level_sets). Reads no outcome. Ends with the outcome-free refusals: a set that resolves under
    the floor (check_resolution), a signal date outside its window's day list (check_days)."""
    out = {}
    for tf in ('4h', '1h', '15m'):
        sg, sq = part_s(ctx, tf)
        for v in ('S1', 'S2'):
            out[f'S_{tf}_{v}'] = dict(part='S', kind='net', win='S', sig=sg[v])
        if tf == '15m':
            ctx['sq15'] = sq
    B5 = load_500v(); ctx['B5'] = B5; ctx['days500'] = np.unique(B5['dm']).astype(np.int64); EP, dropped = episodes_on_bars(B5); ctx['ep_dropped'] = dropped; ctx['n_episodes'] = int(len(EP['g'])); B15 = tf_bars(ctx, '15m')
    n = len(B5['dm']); cdir = confirm_dirs(B5['dv_last'], n); cloose = confirm_dirs(B5['dv_last_loose'], n); ctx['div_counts'] = {}
    for nm, key in (('any', 'dv_any'), ('last', 'dv_last'), ('any_loose', 'dv_any_loose'), ('last_loose', 'dv_last_loose')):
        ctx['div_counts'][f'extremes_{nm}'] = int((B5[key][0] != 0).sum()); ctx['div_counts'][f'confirmed_{nm}'] = int((B5[key][2] >= 0).sum())
    out['F_LEVEL_BAR'] = dict(part='F', kind='diff', win='P', sig=level_signals(B5, EP, 'F-bar', B15)); out['F_LEVEL_20'] = dict(part='F', kind='diff', win='P', sig=level_signals(B5, EP, 'F-20', B15))
    out['F_ANY_20'] = dict(part='F', kind='net', win='P', sig=anywhere_signals(B5, B5['f20'], B15)); out['C_LEVEL'] = dict(part='C', kind='clevel', win='P', sets=c_level_sets(B5, EP, B15, B5['dv_any']))
    out['C_ANY'] = dict(part='C', kind='net', win='P', sig=anywhere_signals(B5, cdir, B15)); out['F_ANY_BAR'] = dict(part='F', kind='reported', win='P', sig=anywhere_signals(B5, B5['fb'], B15))
    out['C_ANY_LOOSE'] = dict(part='C', kind='reported', win='P', sig=anywhere_signals(B5, cloose, B15)); out['C_LEVEL_LOOSE'] = dict(part='C', kind='clevel', win='P', sets=c_level_sets(B5, EP, B15, B5['dv_any_loose']))
    ctx['resolution'] = resolution_rows(out); check_resolution(ctx['resolution']); check_days(ctx, out); return out


def gate_resolution(gi, sets):
    """Outcome-free: the share of each Part G event set that finds a closed 15m bar (at most 4 days old) to read the gate from (bug-fix addendum 5). sets = {name: (dm, signal minute)}."""
    rows = []
    for nm, (dm, m) in sets.items():
        f = gate_lookup(gi, dm, m)[1]; rows.append(dict(set=nm, basis='events -> gate bar found', n=int(len(f)), ok=int(f.sum()), detail={}, share=float(f.mean()) if len(f) else 1.0))
    return rows


def g_build(ctx):
    """Part G, outcome-free: the replay events, their signal times and the 15m-squeeze gate. Returns (frame, E, O, spec, times, gate flags, gate info); ctx['g_resolution'] = the gate lookups' accounting (refused under the floor)."""
    Bf = frame_g(); E, O, spec = g_events(Bf); (dmb, mb), (dmo, mo) = g_signal_times(E, O, spec); gi = gate_info(tf_bars(ctx, '15m'), ctx['sq15'])
    ctx['g_resolution'] = gate_resolution(gi, dict(G_BREAK=(dmb, mb), G_OPEN=(dmo, mo))); check_resolution(ctx['g_resolution'])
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


C_SET_LABELS = (('flag', 'flagged (confirmed)'), ('unconf', 'unconfirmed extreme'), ('rest0', 'rest, entry bar i'), ('rest1', 'rest, entry bar i+1'), ('rest2', 'rest, entry bar i+2'), ('rest3', 'rest, entry bar i+3'),
                ('old_rest', 'OLD rest (rest + unconfirmed), bar i'))


def dry():
    t0 = time.time(); os.makedirs(OUTD, exist_ok=True); ctx = context(); specs = build_signals(ctx); rows = []
    print(f'inputs built {time.time() - t0:.0f}s; 500V bars {len(ctx["B5"]["dm"]):,}; touch episodes mapped {ctx["n_episodes"]:,}, unmapped {ctx["ep_dropped"]}')
    print(f'divergence counts (counted = a NEW extreme since the pivot; *_loose = the old reading, reported only): {ctx["div_counts"]}'); dP, dPm = ctx_days(ctx, 'P')[0], win_days(ctx['SA'], 'P')[0]
    print(f'day lists: window S {len(ctx_days(ctx, "S")[0]):,} minute-cache sessions; window P {len(dP):,} = {len(dPm):,} minute-cache sessions + {int((~np.isin(dP, dPm)).sum())} 500V dates that are not minute-cache sessions')
    print(f'\nRESOLUTION (outcome-free; a set under {RESOLVE_MIN:.0%} is a hard failure; every signal date is in its day list):'); print_resolution(ctx['resolution'])
    for tid, sp in specs.items():
        days, mid = ctx_days(ctx, sp['win'])
        if sp['kind'] == 'clevel':
            rows += [count_row(sp['sets'][nm], days, f'{tid} {lab}') for nm, lab in C_SET_LABELS]
        elif sp['kind'] == 'diff':
            sg = sp['sig']; fl = sg['flag']; rows += [count_row(take(sg, np.flatnonzero(fl)), days, tid + ' flagged'), count_row(take(sg, np.flatnonzero(~fl)), days, tid + ' rest')]
        else:
            rows.append(count_row(sp['sig'], days, tid))
    print('\nCOUNTS (outcome-free). window S = 2011-01-01..2020-12-31, others 2016-10-03..2020-12-31. possible = one position at a time with every trade held its MAXIMUM time (a lower bound). *_LOOSE and F_ANY_BAR are reported only.')
    print_counts(rows)
    for tid in ('C_LEVEL', 'C_LEVEL_LOOSE'):
        f = specs[tid]['sets']['flag']
        if len(f['dm']):
            sg, k = possible_mask(f); a, b = np.bincount(f['delay'], minlength=CONF_BARS + 1), np.bincount(sg['delay'][k], minlength=CONF_BARS + 1)
            print(f'{tid} flagged arm, entry delay 0/1/2/3 bars after the touch bar: signals {a.tolist()}, trades possible {b.tolist()} (shares {np.round(b / max(b.sum(), 1), 3).tolist()}: the rest arm is weighted the same way, from the TAKEN trades)')
    Bf, E, O, spec, tm, gate, gi = g_build(ctx); gr = []
    for name, (dm, m) in tm.items():
        g = gate[name]; days, _ = ctx_days(ctx, 'P'); wk = len(days) / 5.0; rth = (m >= RTH_LO) & (m < RTH_HI); yr = years_of(dm)
        for lab, mk in (('gated', g), ('ungated', ~g)):
            gr.append(dict(label=f'G_{name.upper()} {lab}', signals=int(mk.sum()), possible=int(mk.sum()), per_week=float(mk.sum() / wk), rth=int((mk & rth).sum()), globex=int((mk & ~rth).sum()), by_year={int(y): int((mk & (yr == y)).sum()) for y in sorted(set(yr.tolist()))}))
    print('\nPART G events (no sequencing: the replays\' own trades, split by the gate):'); print_counts(gr); print_resolution(ctx['g_resolution'])
    print(f'signal minutes: break events {np.unique(tm["brk"][1])[:3]}..{tm["brk"][1].max()}; strong open {np.unique(tm["open"][1])} (959 = 09:59)')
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


def fmt_usd(v):
    return 'n/a' if v is None or not np.isfinite(v) else f'{v:+.2f}'


def reading(res):
    """Plain wording of what a test showed (the prereg's 'say what failed')."""
    if res['kind'] == 'net':
        st = res['stats']
        if not st['n']:
            return 'no trades'
        if st['mean_net_base'] > 0:
            return f"positive after $4 costs ({st['mean_net_base']:+.2f} a trade, n {st['n']})"
        return (f"went the right way before costs ({st['gross_usd']:+.2f} gross) but not after $4 ({st['mean_net_base']:+.2f})" if st['gross_usd'] > 0 else f"wrong way even before costs ({st['gross_usd']:+.2f} gross, {st['mean_net_base']:+.2f} net)")
    if res['kind'] == 'clevel':
        f = res['flagged_stats']
        return (f"flagged {fmt_usd(f['mean_net_base'])} a trade (n {f['n']}, gross {fmt_usd(f['gross_usd'])}; above zero p {res['p_flagged_gt0']:.4f}) vs the rest entered equally late {fmt_usd(res['matched_rest_mean'])}; "
                f"difference {fmt_usd(res['diff_matched'])} (p {res['p_diff_matched']:.4f}); unconfirmed extremes {fmt_usd(res['unconfirmed_arm']['mean_net_base'])} (n {res['unconfirmed_arm']['n']})")
    a, b = res['diff_stats']['arm_flagged'], res['diff_stats']['arm_rest']; return f"flagged {a['mean_net_base']} (n {a['n']}, gross {a['gross_usd']}) vs rest {b['mean_net_base']} (n {b['n']}); difference {res['diff_stats']['diff']:+.2f} a trade"


def eval_test(tid, sp, ctx, Rt, reps=LA.REPS):
    """One counted test. net: Rt = {target multiple: walk results aligned with sp['sig']}; mean net $ of the one-at-a-time trades > 0 (day-block p). diff: flagged arm minus rest arm on the same population, each arm
    sequenced separately (the unsequenced difference is reported too). clevel (C at levels): Rt = {set name: {target multiple: R}}; see c_level_eval. The day list is ctx_days (bug-fix addendum 4)."""
    days, mid = ctx_days(ctx, sp['win'])
    if sp['kind'] == 'clevel':
        res = c_level_eval(sp['sets'], Rt, days, mid, reps); res['reading'] = reading(res); return res
    sig = sp['sig']; kind = 'net' if sp['kind'] in ('net', 'reported') else 'diff'
    if kind == 'net':
        tr = trades_from(sig, Rt[1.0]); st = arm_stats(tr, days, mid, reps=reps); res = dict(kind='net', stats=st, p=st.get('p_net_gt0', 1.0), halves=[st['halves']['first'][1], st['halves']['second'][1]], per_week=st['per_week'])
        g, _, _ = pick_side(sig, Rt[1.0]); res['unsequenced'] = dict(n=int(len(g)), mean_net_base=float(LA.net_usd(g, 1, LA.SLIP_BASE).mean()) if len(g) else None)
    else:
        fl = sig['flag']; ia, ib = np.flatnonzero(fl), np.flatnonzero(~fl); trA = trades_from(take(sig, ia), sub_R(Rt[1.0], ia)); trB = trades_from(take(sig, ib), sub_R(Rt[1.0], ib)); ds = diff_stats(trA, trB, days, mid, reps)
        res = dict(kind='diff', diff_stats=ds, p=ds['p_diff'], halves=[ds['diff_halves']['first'], ds['diff_halves']['second']], per_week=ds['arm_flagged']['per_week'])
        g, _, _ = pick_side(sig, Rt[1.0]); nt = LA.net_usd(g, 1, LA.SLIP_BASE); res['unsequenced'] = dict(flagged=[int(fl.sum()), float(nt[fl].mean()) if fl.any() else None], rest=[int((~fl).sum()), float(nt[~fl].mean()) if (~fl).any() else None])
    if 2.0 in Rt:
        ia = np.flatnonzero(sig['flag']) if kind == 'diff' else np.arange(len(sig['dm'])); res['arm_2atr_with_placebo'] = asym_arm(take(sig, ia), sub_R(Rt[2.0], ia))
    res['reading'] = reading(res); return res


def g_run(ctx, built=None):
    """Part G with outcomes: the replays' own trades, split by the 15m squeeze gate; the replay check against the saved runs now includes the outcome columns. `built` = a g_build result made before the look."""
    import globex_break_run as GBR
    import opening_half_hour_vault as OHV
    Bf, E, O, spec, tm, gate, gi = g_build(ctx) if built is None else built; Zb = GBR.trades(Bf, E, GBR.F, True); X = OHV.rule_events(Bf, spec); X = X[X.fifth & (X.trade_date >= pd.Timestamp(P_FIRST))].reset_index(drop=True)
    days, mid = ctx_days(ctx, 'P')
    chk = dict(break_=check_subset(Zb, saved_break(['cell', 'ns', 'trade_date', 'gross', 'code', 'entry']), ['cell', 'ns', 'trade_date'], ['gross', 'code', 'entry']),
               open_=check_subset(X, saved_open(['ns', 'trade_date', 'fifth', 'gross', 'ride', 'entry']).query('fifth').drop(columns='fifth'), ['ns', 'trade_date'], ['gross', 'ride', 'entry'])); out = {}; (dmb, mb), (dmo, mo) = g_signal_times(Zb, X, spec)
    check_resolution(gate_resolution(gi, dict(G_BREAK_trades=(dmb, mb), G_OPEN_trades=(dmo, mo))))
    for tid, (dm, m, gross, code, gt) in {'G_BREAK': (dmb, mb, Zb.gross.to_numpy(float), Zb.code.to_numpy(), gate_at(gi, dmb, mb)), 'G_OPEN': (dmo, mo, X.gross.to_numpy(float), X.ride.to_numpy(), gate_at(gi, dmo, mo))}.items():
        xx = code_to_x(code); A = arm_from_replay(dm[gt], m[gt], gross[gt], xx[gt]); Bc = arm_from_replay(dm[~gt], m[~gt], gross[~gt], xx[~gt]); ds = diff_stats(A, Bc, days, mid)
        res = dict(kind='diff', diff_stats=ds, p=ds['p_diff'], halves=[ds['diff_halves']['first'], ds['diff_halves']['second']], per_week=ds['arm_flagged']['per_week']); res['reading'] = reading(res); out[tid] = res
    return out, chk


def verdicts(res):
    """Holm at 0.10 over the 13 counted tests (V.holm); a test PASSES with Holm p < 0.10 AND every entry of its `halves` positive AND >= 0.5 trades a week; parts pass when any of their tests does. halves = the mean
    (the difference, for difference tests) in each half; C at levels carries four: its delay-matched difference AND its flagged arm's own mean, each half (bug-fix addendum 3)."""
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


RUN_USAGE = 'usage: squeeze_flip_cvd.py run [--rerun-look <label>]   (no other argument is accepted)'


def parse_run_args(argv):
    """`run` takes nothing, or exactly `--rerun-look <label>`. Anything else is refused: an unknown flag must never start a run that reads outcomes (co-026)."""
    if not argv:
        return None
    if len(argv) == 2 and argv[0] == '--rerun-look' and argv[1].strip() and not argv[1].startswith('-'):
        return argv[1].strip()
    sys.exit(RUN_USAGE)


def look_plan(outd, rerun):
    """What `run` may do about the ledger look; touches nothing. ('reuse', id): a look was logged and its run never finished (look.json marked pending, or an old look.json with no result.json). ('new', None): no look and
    no result yet. ('rerun', prior id): result.json exists and --rerun-look <label> was given. REFUSED: result.json exists and no label (a finished look must not be read again for free); a label with nothing to
    rerun; a label that differs from the pending look's. AMBIG: a pending look is reused whether or not the label is repeated."""
    rf, res = os.path.join(outd, 'look.json'), os.path.join(outd, 'result.json'); cur = json.load(open(rf)) if os.path.exists(rf) else None
    if cur is not None and cur.get('pending'):
        if rerun is not None and cur.get('rerun') != rerun:
            sys.exit(f"refused: look {cur['id']} is pending (its run did not finish) under the label {cur.get('rerun')!r}; run again without --rerun-look, or with that same label")
        return 'reuse', cur['id']
    if os.path.exists(res):
        if rerun is None:
            sys.exit(f"refused: {res} exists, so look {cur['id'] if cur else '?'} has been spent. Reading the outcomes again is a NEW look: run with --rerun-look <label> (the reason for the rerun)")
        return 'rerun', (cur['id'] if cur else None)
    if rerun is not None:
        sys.exit('refused: --rerun-look given but there is no result.json to rerun')
    return ('reuse', cur['id']) if cur is not None else ('new', None)


def resolve_look(outd, rerun, logger=None, window=None):
    """Carry out look_plan: reuse the pending look, or log a NEW look BEFORE any outcome is read (a rerun's label carries the --rerun-look text, and the existing result.json is first copied to PREFIX_COPY unless
    that copy is already there). look.json is written with pending=True; close_look clears it once the new result.json is on disk. Returns (look id, 'reuse' / 'new' / 'rerun')."""
    how, prior = look_plan(outd, rerun); rf = os.path.join(outd, 'look.json')
    if how == 'reuse':
        return prior, how
    logger = log_look if logger is None else logger; window = window or f'{NM.START}..{LAST_OK} NQ explore (S 2011-01..2020-12; G/F/C 2016-10..2020-12)'; rec = dict(pending=True)
    if how == 'rerun':
        cp = os.path.join(outd, PREFIX_COPY)
        if not os.path.exists(cp):
            shutil.copyfile(os.path.join(outd, 'result.json'), cp)
        rec.update(rerun=rerun, prior_look=prior)
    look = logger(13, LOOK_LABEL + (f' | RERUN: {rerun}' if how == 'rerun' else ''), window); rec['id'] = look
    with open(rf, 'w') as f:
        json.dump(rec, f)
    return look, how


def close_look(outd):
    rf = os.path.join(outd, 'look.json'); rec = json.load(open(rf)); rec['pending'] = False
    with open(rf, 'w') as f:
        json.dump(rec, f)


def run_stage(argv=()):
    rerun = parse_run_args(list(argv)); os.makedirs(OUTD, exist_ok=True); look_plan(OUTD, rerun)                       # refusals first, before any work
    t0 = time.time(); ctx = context(); specs = build_signals(ctx); gb = g_build(ctx); M = ctx['M']; Rall = {}; tick_sets = {}   # outcome-free; resolution / day-list refusals happen here, BEFORE the look is logged
    look, how = resolve_look(OUTD, rerun); print(f'look {look} ({how}' + (f': {rerun}' if rerun else '') + ')', flush=True)
    for t, sp in specs.items():
        if 'sets' in sp:
            tick_sets.update({f'{t}|{nm}': s for nm, s in sp['sets'].items()})
        elif 'sec' in sp['sig']:
            tick_sets[t] = sp['sig']
    Rt, nofile = walk_ticks_sets(tick_sets); print(f'inputs + tick walks {time.time() - t0:.0f}s; signals without a tick file: {nofile}', flush=True)
    for t, sp in specs.items():
        Rall[t] = {nm: Rt[f'{t}|{nm}'] for nm in sp['sets']} if 'sets' in sp else Rt[t] if t in Rt else {tm: walk(sp['sig'], M, tm) for tm in (1.0, 2.0)}
    res = {t: eval_test(t, sp, ctx, Rall[t]) for t, sp in specs.items()}; gres, chk = g_run(ctx, gb); res.update(gres); parts = verdicts({t: v for t, v in res.items() if t in TEST_IDS})
    out = dict(look=look, look_kind=how, rerun_label=rerun, family=FAMILY, tests=res, parts=parts, replay_check=chk, tick_signals_without_file=nofile, episodes_unmapped=ctx['ep_dropped'], divergence_counts=ctx['div_counts'],
               resolution=ctx['resolution'] + ctx['g_resolution'], day_lists={w: int(len(ctx_days(ctx, w)[0])) for w in WINDOWS}, reported_only=[t for t in res if t not in TEST_IDS],
               note='explore only: a PASS earns one look on 2021-01..2025-05-16 on the user\'s go. Built to the prereg + Addendum 1, 2 + the bug-fix addendum in this script\'s header')
    with open(os.path.join(OUTD, 'result.json'), 'w') as f:
        json.dump(out, f, indent=1, default=float)
    close_look(OUTD)
    for t in TEST_IDS:
        r = res[t]; print(f"{t:12s} p {r['p']:.4f} holm {r['holm_p']:.3f} per_wk {r['per_week']:.2f} halves {r['halves']} PASS {r['PASS']} | {r['reading']}")
    for t in out['reported_only']:
        print(f"{t:14s} (reported only, not counted) p {res[t]['p']:.4f} | {res[t]['reading']}")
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


def ref_divergence(h, l, c, cvd, pos, W, K, CB, anyp, strict):
    """Selftest reference for _pivot_div, written independently (plain lists, slices): same rule, no shared code."""
    n = len(h); dr = np.zeros(n, np.int8); pv = np.full(n, np.nan); cf = np.full(n, -1, np.int64)
    for t in range(n):
        if pos[t] < 2 * K + 1:
            continue
        ps = [p for p in range(max(t - W, t - pos[t] + K, K), t - K)]
        ph = [p for p in ps if all(h[p - k] < h[p] and h[p + k] < h[p] for k in range(1, K + 1))]; pl = [p for p in ps if all(l[p - k] > l[p] and l[p + k] > l[p] for k in range(1, K + 1))]
        if not anyp:
            ph, pl = ph[-1:], pl[-1:]
        qb = [p for p in ph if h[t] > h[p] and cvd[t] < cvd[p] and (not strict or h[t] > h[p + 1:t].max())]; qu = [p for p in pl if l[t] < l[p] and cvd[t] > cvd[p] and (not strict or l[t] < l[p + 1:t].min())]
        if bool(qb) == bool(qu):
            continue
        dr[t] = -1 if qb else 1; pv[t] = max(h[p] for p in qb) if qb else min(l[p] for p in qu)
        for u in range(t, min(t + CB, n - 1) + 1):
            if pos[u] != pos[t] + (u - t):
                break
            if (qb and c[u] < pv[t]) or (qu and c[u] > pv[t]):
                cf[t] = u; break
    return dr, pv, cf


def exits(fn):
    try:
        fn(); return False
    except SystemExit:
        return True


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
    # ---- squeeze: planted release fires on the right bar and side
    rgq = np.random.default_rng(1); cq = 15000 + 0.9 * np.cumsum(rgq.normal(0, 1, 3000)) + rgq.normal(0, 3, 3000); oq = np.r_[cq[0], cq[:-1]]; wq = np.abs(rgq.normal(0, 1, 3000))
    qv = squeeze_series(dict(o=oq, h=np.maximum(oq, cq) + wq, l=np.minimum(oq, cq) - wq, c=cq, code_id=np.zeros(3000, np.int16))); r2, r3, r4 = (release_bars(qv['on'], np.isfinite(qv['ub']), k) for k in (2, 3, 4))
    chk(f'the counted family and the Addendum-1 squeeze length, by behaviour: 13 distinct test ids split S 6 / G 2 / F 3 / C 2; squeeze_series releases exactly where a 3-bar minimum does, on a 3,000-bar noisy series that also has 2-bar ON runs '
        f'(release only under a 2-bar minimum) and 3-bar runs (no release under a 4-bar minimum): releases {int(r2.sum())} > {int(r3.sum())} > {int(r4.sum())}',
        len(set(TEST_IDS)) == 13 and [sum(t.startswith(p) for t in TEST_IDS) for p in 'SGFC'] == [6, 2, 3, 2] and np.array_equal(qv['end'], r3) and r2.sum() > r3.sum() > r4.sum())
    B = synth_sq(40.0); q = squeeze_series(B)
    chk('squeeze: a planted 60-bar quiet stretch (ON >= 3 bars) then a +40 bar: the release is bar 460 and it fires UP (close above the midline)', bool(q['end'][460]) and q['fire'][460] == 1 and q['on'][459] and not q['on'][460] and q['rl'][459] >= 40)
    Bm = synth_sq(-40.0); qm = squeeze_series(Bm); chk('squeeze: mirrored (-40 bar) fires DOWN on the same bar', bool(qm['end'][460]) and qm['fire'][460] == -1)
    q0 = squeeze_series(synth_sq(0.0))
    chk('squeeze: exactly one fire in 450..470 with the +40 bar; the control WITHOUT a breakout bar (same seed, last bar +0) is still ON at its last bar and has no release and no fire from bar 430 on',
        int((q['fire'][450:471] != 0).sum()) == 1 and bool(q0['on'][455:].all()) and not q0['end'][430:].any() and not (q0['fire'][430:] != 0).any())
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
    zb = lambda d, b: flip_bar_dir(np.array(d, np.int32), np.array(b, float) * NM.VB / 500.0).tolist()  # noqa: E731
    chk('F-bar zero carry (bug-fix 6): delta +, 0, - flips on the third bar (-1); +, 0, + does not; -, 0, 0, + flips on the fourth (+1), a zero bar itself never flips; the carried sign restarts each trading day (+ | 0, - on the next day: no flip)',
        zb([1, 1, 1], [300, 250, 200]) == [0, 0, -1] and zb([1, 1, 1], [300, 250, 300]) == [0, 0, 0] and zb([1, 1, 1, 1], [200, 250, 250, 300]) == [0, 0, 0, 1] and zb([1, 2, 2], [300, 250, 200]) == [0, 0, 0])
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
    h4 = h.copy(); h4[14] = 23.0; h4[17] = 21.0; d4s = pivot_divergence(h4, h4 - 1, h4 - 0.5, cvd, pos, 60, 3, 3, True)[0]; d4l = pivot_divergence(h4, h4 - 1, h4 - 0.5, cvd, pos, 60, 3, 3, True, False)[0]
    chk('divergence needs a NEW extreme (bug-fix 2): highs 23 at bar 14 then 21 at bar 17, both above the pivot 20 with lower CVD: bar 14 is an extreme either way; bar 17 (below the 23 made since the pivot) is one only under the old loose reading',
        d4s[14] == -1 and d4s[17] == 0 and d4l[14] == -1 and d4l[17] == -1)
    rr = np.random.default_rng(12); nR = 600; hR = 100 + np.cumsum(rr.normal(0, 1, nR)); lR = hR - rr.uniform(0.2, 1.5, nR); cR = lR + (hR - lR) * rr.uniform(0, 1, nR); vR = np.cumsum(rr.normal(0, 50, nR)); pR = np.r_[np.arange(250), np.arange(350)]
    agree = True; cR_ = {}
    for anyp in (True, False):
        for st_ in (True, False):
            a_ = pivot_divergence(hR, lR, cR, vR, pR, 60, 3, 3, anyp, st_); b_ = ref_divergence(hR, lR, cR, vR, pR, 60, 3, 3, anyp, st_); agree &= all(_same(x, y) for x, y in zip(a_, b_)); cR_[(anyp, st_)] = (int((a_[0] != 0).sum()), int((a_[2] >= 0).sum()))
    chk(f'pivot_divergence = an independently written reference on a 600-bar random series with a session reset, all four forms (level / price-only x new-extreme / loose): extremes, pivots and confirmations identical; '
        f'(extremes, confirmed) {cR_}; the new-extreme rule removes signals', agree and 0 < cR_[(True, True)][0] < cR_[(True, False)][0] and 0 < cR_[(False, True)][0] < cR_[(False, False)][0] and cR_[(True, True)][1] > 0)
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
    chk('tick signals: every dropped candidate is counted by its reason (the 4 above: 1 after 16:58, 3 kept; a candidate 9 days past the last bar = no ATR)', sg['drops'] == dict(candidates=4, no_atr=0, after_last_entry=1, no_time_left=0, kept=3)
        and sig_from_ticks(B15, [int(B15['dm'].max()) + 9], [40000.0], [1])[0]['drops'] == dict(candidates=1, no_atr=1, after_last_entry=0, no_time_left=0, kept=0))
    rq = np.random.default_rng(8); qi = rq.integers(100, len(B15['dm']), 300); qd = B15['dm'][qi].astype(np.int64); qd[:30] = int(B15['dm'].max()) + rq.integers(1, 12, 30); qm = rq.integers(0, 1380, 300); kb = B15['dm'].astype(np.int64) * 10000 + B15['m_end']
    brute = np.array([np.flatnonzero(kb <= d * 10000 + m)[-1] for d, m in zip(qd, qm)]); av, ao = atr_asof(B15, qd, qm); ex_ = B15['atr'][brute].astype(float); eok = (qd - B15['dm'][brute] <= 4) & np.isfinite(ex_) & (ex_ >= NM.MIN_ATR_PTS)
    j6 = 600; d6, m6 = int(B15['dm'][j6]), int(B15['m_end'][j6]); bnd = atr_asof(B15, [d6] * 3, [m6 - 1, m6, m6 + 14])[0]
    chk(f'ATR as-of = a brute-force scan over every bar on 300 random (date, minute) queries ({int(eok.sum())} found, {int((~eok).sum())} refused as more than 4 days old); boundary: one minute before a bar closes reads the PREVIOUS bar, '
        'its close minute and 14 minutes later read that bar', np.array_equal(ao, eok) and _same(av[ao], ex_[eok]) and eok.sum() > 100 and (~eok).sum() > 5 and float(B15['atr'][j6 - 1]) != float(B15['atr'][j6])
        and bnd[0] == float(B15['atr'][j6 - 1]) and bnd[1] == float(B15['atr'][j6]) and bnd[2] == float(B15['atr'][j6]))
    Bsw = {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in B15.items()}; Bdu = {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in B15.items()}; Bdu['dm'][301] = Bdu['dm'][300]; Bdu['m_end'][301] = Bdu['m_end'][300]
    for k in ('dm', 'm_end', 'atr'):
        Bsw[k][[300, 301]] = Bsw[k][[301, 300]]
    zq = dict(end=np.zeros(len(B15['dm']), bool), onn=np.zeros(len(B15['dm']), bool))
    chk('ordering guard (bug-fix 5): two swapped 15m bars, or a duplicated bar key, are REFUSED by atr_asof, gate_info and tf_bars; an unordered gate key by gate_lookup; tick sets out of date order by walk_ticks_sets; the ordered bars pass',
        exits(lambda: atr_asof(Bsw, [d0], [666])) and exits(lambda: atr_asof(Bdu, [d0], [666])) and exits(lambda: gate_info(Bsw, zq)) and exits(lambda: tf_bars(dict(tf={'15m': Bsw}), '15m')) and exits(lambda: gate_lookup(dict(key=np.array([3, 2, 5]), dm=np.zeros(3)), [0], [1]))
        and exits(lambda: walk_ticks_sets({'t': dict(dm=np.array([5, 4], np.int32))})) and exits(lambda: need_sorted([1, 1, 2], 'x')) and not exits(lambda: need_sorted([1, 1, 2], 'x', strict=False))
        and not exits(lambda: atr_asof(B15, [d0], [666])) and not exits(lambda: gate_info(B15, zq)) and not exits(lambda: tf_bars(dict(tf={'15m': B15}), '15m')))
    gi = dict(key=np.arange(1, 11) * 15 + 10 * 10000, le=last_end_index(np.isin(np.arange(10), [6])), onn=np.isin(np.arange(10), [3, 4, 5]), dm=np.full(10, 10))
    gg = gate_at(gi, [10] * 6, [60, 100, 105, 135, 150, 20]); chk('Part G gate (Addendum 1): squeeze ON at the last closed 15m bar, or the release bar and the two after it; 3 bars after the release and before any squeeze = no', list(gg) == [True, True, True, True, False, False])
    gl = gate_lookup(gi, [10, 10, 20], [10, 60, 60])[1].tolist(); chk('Part G gate lookup: an event before the first closed 15m bar, or more than 4 days after the last one, has NO gate bar (counted by gate_resolution, gate = no)',
                                                                      gl == [False, True, False] and gate_at(gi, [10, 20], [10, 60]).tolist() == [False, False] and gate_resolution(gi, dict(a=([10, 10, 20], [10, 60, 60])))[0]['ok'] == 1)
    fake = lambda ds, root='NQ': pd.DataFrame(dict(sec=np.arange(0, 80000, 0.5), price=100.0 + np.where(np.arange(0, 80000, 0.5) < 40010, 0.0, 30.0)))  # noqa: E731
    old = ST.load_session; ST.load_session = fake
    try:
        d1 = day_ord('2016-10-04'); sgn = dict(dm=np.full(4, d1, np.int32), sec=np.array([39990.0, 40007.5, 40008.0, 40100.0]), hend=np.full(4, 50000.0), atr=np.full(4, 5.0))
        Rw, nf_ = walk_ticks_sets({'t': sgn}, (1.0, 2.0))
    finally:
        ST.load_session = old
    r1 = Rw['t'][1.0]
    chk('walk_ticks_sets on a fake tick day (a tick every 0.5 s; price 100, 130 from t = 40010): the entry is the first tick AT or AFTER signal + 2 s: signals at 39990 and 40007.5 (entry tick 40009.5) fill 100 and take the +5 target at the '
        '40010 tick; signals at 40008 (entry tick 40010) and 40100 fill 130 and see no move (time exit 0); shorts from 100 stop out at the tick (-30); exit clocks in minutes; the 2 ATR target pays +10',
        r1['gu'].tolist() == [5.0, 5.0, 0.0, 0.0] and r1['xu'].tolist() == [NM.X_TGT, NM.X_TGT, NM.X_TIME, NM.X_TIME] and r1['gd'].tolist() == [-30.0, -30.0, 0.0, 0.0] and r1['xd'][0] == NM.X_STOP and abs(r1['eu'][0] - 40010.0 / 60) < 1e-9
        and Rw['t'][2.0]['gu'][1] == 10.0 and nf_['t'] == 0)
    # level signals
    n = 40; dmx = 14500; secx = 36000.0 + 30.0 * np.arange(n); Bx = dict(dm=np.full(n, dmx, np.int32), sec_end=secx, fb=np.zeros(n, np.int8), f20=np.zeros(n, np.int8), dv_any=(np.zeros(n, np.int8), np.full(n, np.nan), np.full(n, -1, np.int64)))
    Bq = dict(dm=np.full(90, dmx, np.int32), m_end=(15 * np.arange(1, 91)).astype(np.int32), atr=np.full(90, 5.0, np.float32)); Bx['fb'][12] = 1; Bx['fb'][22] = 1
    EP = dict(g=np.array([10, 20, 38]), dm=np.full(3, dmx, np.int32), side=np.array([1, -1, 1], np.int8), level=np.array(['a', 'b', 'c']))
    ls = level_signals(Bx, EP, 'F-bar', Bq); chk('F-bar at levels: a + flip on bar 12 is in the bounce direction of the support episode at 10 (flagged), the + flip on 22 is AGAINST the resistance episode at 20 (not flagged); an episode without bar i+3 is dropped; entry = bar i+3 end, same for both arms',
                                                    list(ls['flag']) == [True, False] and list(ls['sec']) == [secx[13], secx[23]] and len(ls['dm']) == 2)
    Bx['f20'][11] = 1; Bx['f20'][14] = 1; l2 = level_signals(Bx, EP, 'F-20', Bq); chk('F-20 at levels: flips on the 3 bars AFTER the touch only (11 counts for episode 10, 14 is outside 11..13)', list(l2['flag']) == [True, False])
    dr_, pv_, cf_ = Bx['dv_any']; dr_[10], cf_[10] = 1, 12; dr_[20], cf_[20] = -1, -1; Bx['dv_any'] = (dr_, pv_, cf_); lc = level_signals(Bx, EP, 'C', Bq)
    chk('C at levels, one-set form (the tracking tournament trades its flagged rows): only a CONFIRMED bounce-direction extreme is flagged and it enters at its confirmation bar (12) end, delay 2; every other episode enters at its own '
        'touch bar (20 = an unconfirmed extreme, 38 = no extreme)', lc['flag'].tolist() == [True, False, False] and lc['ext'].tolist() == [True, True, False] and lc['sec'].tolist() == [secx[12], secx[20], secx[38]] and lc['delay'].tolist() == [2, 0, 0])
    cs_ = c_level_sets(Bx, EP, Bq); secs = {k: v['sec'].tolist() for k, v in cs_.items()}
    chk('C at levels, research arms (bug-fix 1): flagged = bar 12; the unconfirmed extreme is its OWN arm (bar 20) and is in no rest arm; rest = the no-extreme episode entered at bar i and i+1 (38, 39) and dropped, counted as no_bar, '
        'where the bar does not exist (i+2, i+3); the old rest arm = rest + unconfirmed at bar i', secs == dict(flag=[secx[12]], unconf=[secx[20]], rest0=[secx[38]], rest1=[secx[39]], rest2=[], rest3=[], old_rest=[secx[20], secx[38]])
        and cs_['flag']['delay'].tolist() == [2] and cs_['rest2']['resolve'] == dict(episodes=1, no_bar=1, no_atr=0, after_last_entry=0, no_time_left=0, signals=0) and cs_['flag']['resolve']['signals'] == 1)
    rr_ = resolution_rows(dict(X=dict(sets=cs_), Y=dict(sig=ls), Z=dict(sig=sg))); row = lambda ok: [dict(set='a', basis='b', n=1000, ok=ok, share=ok / 1000.0, detail={})]  # noqa: E731
    chk('resolution (bug-fix 5): one row per tick set (7 level arms + 1 level set by episodes -> signals, 1 plain set by candidates -> ATR found); the 99% floor REFUSES the sets that lost episodes here, refuses 989 of 1,000 and accepts 995',
        len(rr_) == 9 and rr_[-1]['share'] == 1.0 and [r['share'] for r in rr_[:7]] == [1.0, 1.0, 1.0, 1.0, 0.0, 0.0, 1.0] and exits(lambda: check_resolution(rr_)) and exits(lambda: check_resolution(row(989))) and not exits(lambda: check_resolution(row(995))))
    # replay check helper, bootstrap, holm, sequencing, plumbing
    mine = pd.DataFrame(dict(k=[1, 2, 3], v=[1.0, 2.0, 3.0])); svd = pd.DataFrame(dict(k=[1, 2, 4], v=[1.0, 2.5, 4.0])); cs = check_subset(mine, svd, ['k'], ['v'])
    chk('replay check helper: 2 of 3 saved rows found, 1 equal, 1 differs, 1 missing', cs['saved'] == 3 and cs['found'] == 2 and cs['equal'] == 1)
    sq_ = dict(dm=np.array([1, 1, 1, 2], np.int32), m_in=np.array([10, 20, 130, 20], np.int32)); chk('one position at a time: a signal while the earlier trade is open is skipped, the next after its exit is taken, a new session is independent',
                                                                                                    list(sequence_mask(sq_, np.array([100.0, 60.0, 200.0, 50.0]))) == [True, False, True, True])
    rg = np.random.default_rng(5); days_ = np.arange(14000, 14300); mk = lambda nn, mu: dict(dm=np.sort(rg.choice(days_, nn)).astype(np.int32), m_in=np.full(nn, 600, np.int32), net=rg.normal(mu, 20, nn), net7=np.zeros(nn), gross=np.zeros(nn), x=np.zeros(nn, np.int8), atr=np.full(nn, np.nan), side=np.zeros(nn, np.int8))
    A_, B_ = mk(900, 6.0), mk(900, 0.0); ds = diff_stats(A_, B_, days_, 14150, reps=5000); chk(f'difference test finds a planted +6 $ / trade gap (obs {ds["diff"]:+.2f}, p {ds["p_diff"]:.4f})', ds['p_diff'] < 0.01 and ds['diff_halves']['first'] > 0 and ds['diff_halves']['second'] > 0)
    from scipy.stats import binom
    bound = int(binom.ppf(0.999, NULL_SEEDS, 0.10)); power = float(1 - binom.cdf(bound, NULL_SEEDS, 0.20)); fp = 0; fpm = 0; K_ = CONF_BARS + 1
    for k in range(NULL_SEEDS):
        r_ = np.random.default_rng(100 + k); a_ = dict(A_, dm=np.sort(r_.choice(days_, 300)).astype(np.int32), net=r_.normal(0, 20, 300)); b_ = dict(B_, dm=np.sort(r_.choice(days_, 300)).astype(np.int32), net=r_.normal(0, 20, 300))
        sa, ca = LA.day_vec(pd.DataFrame(dict(date=a_['dm'], net=a_['net'])), days_); sb, cb = LA.day_vec(pd.DataFrame(dict(date=b_['dm'], net=b_['net'])), days_); fp += int(boot_diff_p(sa, ca, sb, cb, 2500, seed=k)[0] < 0.10)
        fk_ = delay_counts(dict(dm=a_['dm'], delay=r_.integers(0, K_, 300)), days_, K_); rs = [LA.day_vec(pd.DataFrame(dict(date=np.sort(r_.choice(days_, 300)), net=r_.normal(0, 20, 300))), days_) for _ in range(K_)]
        fpm += int(boot_matched_p(sa.astype(float), ca.astype(float), fk_, np.stack([x[0] for x in rs]).astype(float), np.stack([x[1] for x in rs]).astype(float), 2500, seed=k)[0] < 0.10)
    chk(f'false-positive rate at alpha 0.10 on {NULL_SEEDS} no-effect seeds each: plain difference test {fp}, delay-matched difference test {fpm}; allowed <= {bound} (binomial 99.9% bound); a test with a DOUBLED false-positive '
        f'rate (0.20) would exceed it with probability {power:.3f} (required >= 0.95)', fp <= bound and fpm <= bound and power >= 0.95)
    tF = [dict(mk(600, 0.0), delay=dl) for dl in (np.full(600, 3), np.full(600, 0), np.arange(600) % 4)]; tR = [mk(600, -2.0 * k) for k in range(K_)]; rm = [float(t['net'].mean()) for t in tR]; mf = [matched_from(t, tR) for t in tF]
    vR_ = [day_vec(t, days_) for t in tR]; sF, cF = day_vec(tF[0], days_); p3, o3 = boot_matched_p(sF.astype(float), cF.astype(float), delay_counts(tF[0], days_, K_), np.stack([x[0] for x in vR_]).astype(float), np.stack([x[1] for x in vR_]).astype(float), 5000)
    chk(f'delay-matched rest (bug-fix 1b, hr-042): planted rest arms that lose 2 $ more per bar of entry delay (means {np.round(rm, 2).tolist()}): a flagged arm entered 3 bars late is compared with the rest entered 3 bars late '
        f'(difference {mf[0][0]:+.2f}, p {p3:.4f}), one entered at bar i with the rest at bar i ({mf[1][0]:+.2f}), an even mix with the even mix of the four; the bootstrap statistic is that same number',
        mf[0][2] == [0.0, 0.0, 0.0, 1.0] and abs(mf[0][1] - rm[3]) < 1e-9 and abs(mf[1][1] - rm[0]) < 1e-9 and abs(mf[2][1] - float(np.mean(rm))) < 1e-9 and abs(o3 - mf[0][0]) < 1e-9 and p3 < 0.01 and mf[0][0] - mf[1][0] > 3.0
        and abs((mf[0][0] - mf[1][0]) - (tF[0]['net'].mean() - tF[1]['net'].mean()) - (rm[0] - rm[3])) < 1e-9)
    one = np.r_[[0.005], np.full(12, 0.9)]; chk('Holm over 13: p = 0.005 among twelve 0.9s adjusts to 0.065 (passes 0.10), p = 0.01 to 0.13 (does not)', abs(V.holm(one)[0] - 0.065) < 1e-9 and V.holm(np.r_[[0.01], np.full(12, 0.9)])[0] > 0.10)
    oldw = dict(WINDOWS)
    try:
        WINDOWS['P'] = WINDOWS['S'] = (ord_date(14000), ord_date(14100)); SA_ = dict(ord=np.array([14000, 14001, 14003])); cxd = dict(SA=SA_, days500=np.array([14002, 14003, 14200])); t1 = dict(dm=np.array([14002], np.int32), net=np.array([7.0]))
        dl_ok = (win_days(SA_, 'P')[0].tolist() == [14000, 14001, 14003] and ctx_days(cxd, 'P')[0].tolist() == [14000, 14001, 14002, 14003] and ctx_days(cxd, 'S')[0].tolist() == [14000, 14001, 14003]
                 and exits(lambda: day_vec(t1, win_days(SA_, 'P')[0])) and day_vec(t1, ctx_days(cxd, 'P')[0])[0].sum() == 7.0 and exits(lambda: check_days(cxd, dict(T=dict(win='S', sig=t1)))) and not exits(lambda: check_days(cxd, dict(T=dict(win='P', sig=t1)))))
    finally:
        WINDOWS.clear(); WINDOWS.update(oldw)
    chk('day list (bug-fix 4): the 2016-10.. window = minute-cache sessions + the 500V dates inside the window (a 500V date after the window is not added; window S is unchanged); a trade or a signal on a date outside the '
        'day list is REFUSED instead of silently leaving the bootstrap', dl_ok)
    with tempfile.TemporaryDirectory() as td, tempfile.TemporaryDirectory() as td2, tempfile.TemporaryDirectory() as td3:
        calls = []; lg = lambda n_, label, window: (calls.append(label), 100 + len(calls))[1]; rd = lambda d_=td, f_='look.json': json.load(open(os.path.join(d_, f_)))  # noqa: E731
        wr = lambda d_, f_, obj: json.dump(obj, open(os.path.join(d_, f_), 'w'))  # noqa: E731
        a1 = resolve_look(td, None, lg, 'w'); s1_ = rd(); a2 = resolve_look(td, None, lg, 'w'); n2 = len(calls); wr(td, 'result.json', dict(v='prefix')); close_look(td); r3 = exits(lambda: resolve_look(td, None, lg, 'w')); n3 = len(calls)
        a4 = resolve_look(td, 'bug fix', lg, 'w'); s4 = rd(); c4_ = rd(td, PREFIX_COPY); a5 = resolve_look(td, None, lg, 'w'); a5b = resolve_look(td, 'bug fix', lg, 'w'); r6 = exits(lambda: resolve_look(td, 'other', lg, 'w')); n6 = len(calls)
        wr(td, 'result.json', dict(v='postfix')); close_look(td); a7 = resolve_look(td, 'second', lg, 'w'); c7 = rd(td, PREFIX_COPY); wr(td2, 'look.json', dict(id=7)); b1 = resolve_look(td2, None, lg, 'w'); wr(td2, 'result.json', dict(v='old'))
        b2 = exits(lambda: resolve_look(td2, None, lg, 'w')); nb2 = len(calls); b3 = resolve_look(td2, 'fix', lg, 'w'); sb3 = rd(td2); b4 = exits(lambda: resolve_look(td3, 'nothing to rerun', lg, 'w')); b5 = os.path.exists(os.path.join(td3, 'look.json'))
    chk('look reuse: a first run logs one look (pending) and an interrupted run reuses it; once result.json exists a plain run is REFUSED and logs nothing; --rerun-look <label> copies the old result once, logs a NEW look whose label carries '
        'the text, records the prior look; an interrupted rerun reuses its look (a different label is refused); a later rerun does not overwrite the saved pre-fix copy; an old look.json with a result behaves the same; a label with nothing to rerun is refused',
        a1 == (101, 'new') and s1_ == dict(pending=True, id=101) and a2 == (101, 'reuse') and n2 == 1 and r3 and n3 == 1 and a4 == (102, 'rerun') and s4 == dict(pending=True, rerun='bug fix', prior_look=101, id=102) and c4_ == dict(v='prefix')
        and calls[1] == LOOK_LABEL + ' | RERUN: bug fix' and calls[0] == LOOK_LABEL and a5 == (102, 'reuse') and a5b == (102, 'reuse') and r6 and n6 == 2 and a7 == (103, 'rerun') and c7 == dict(v='prefix') and b1 == (7, 'reuse') and b2 and nb2 == 3
        and b3 == (104, 'rerun') and sb3['prior_look'] == 7 and b4 and not b5)
    chk('run arguments: nothing or exactly --rerun-look <label>; --help, a bare --rerun-look, an extra word, a flag as the label and any unknown flag are refused before anything runs',
        parse_run_args([]) is None and parse_run_args(['--rerun-look', 'bug fix 1']) == 'bug fix 1' and all(exits(lambda a=a: parse_run_args(a)) for a in (['--help'], ['--rerun-look'], ['--rerun-look', 'a', 'b'], ['--rerun-look', '--x'], ['x'], ['--rerun-look', ' '])))
    old_pr, old_sf = globals()['PLACEBO_REPS'], globals()['S_FIRST']; globals()['PLACEBO_REPS'] = 5; oldw = dict(WINDOWS)
    try:
        Mx, Sx = NM.synth_minutes(130, seed=5); Bf = NM.aggregate(Mx, 15); F, atr, okk = NM.features(Bf, NM.delta_time_bars(Bf, Sx), NM.slot_vol_z(Bf)); so = Sx.off.to_numpy(); si = np.searchsorted(so, Bf['gm'], 'right') - 1; Bf['sess_last'] = (so + Sx.n.to_numpy() - 1)[si]
        Bf['F'], Bf['atr'], Bf['valid'] = F, atr, NM.sample_flags(Bf, F, okk, atr); qq = squeeze_series(Bf); idx = np.flatnonzero(Bf['valid'])[::37]; sgx = sig_from_time_bars(Bf, idx, np.where(np.arange(len(idx)) % 2 == 0, 1, -1), Bf['sess_last']); sgx = take(sgx, np.flatnonzero(sgx['i1'] > sgx['i0']))
        Rx = {tm: walk(sgx, Mx, tm) for tm in (1.0, 2.0)}; trx = trades_from(sgx, Rx[1.0]); dayx = np.unique(Mx['dm']); stx = arm_stats(trx, dayx, int(np.median(dayx)), reps=2500); amx = asym_arm(sgx, Rx[2.0])
        i0n, i1n = NM.min_bounds(Bf, idx, Bf['sess_last'][idx]); plumb = stx['n'] > 0 and np.isfinite(stx['mean_net_base']) and 0 <= stx['p_net_gt0'] <= 1 and amx['n'] == stx['n'] and (sgx['i0'] >= 0).all() and (sgx['m_in'] <= NM.LAST_ENTRY_M + 60).all() and len(i0n) == len(idx)
        globals()['S_FIRST'] = ord_date(int(dayx.min())); WINDOWS['S'] = (ord_date(int(dayx.min())), ord_date(int(dayx.max()))); cx = dict(M=Mx, S=Sx, tf={'15m': Bf}, SA=dict(ord=dayx.astype(np.int64)))
        ps_, _q = part_s(cx, '15m'); s1 = ps_['S1']; qs, qneg = part_s_plumbing(Bf, Mx, s1); qs = qs and bool(np.isin(ps_['S2']['bar'], s1['bar']).all()) and bool((qq['fire'][s1['bar']] == s1['side']).all()); n_s1 = len(s1['dm'])
        fl = np.arange(len(sgx['dm'])) % 3 == 0; ia_, ib_ = np.flatnonzero(fl), np.flatnonzero(~fl); ev = {kd: eval_test('T', dict(part='S', kind=kd, win='S', sig=dict(sgx, flag=fl)), cx, Rx, reps=2500) for kd in ('net', 'diff')}
        tA, tB = trades_from(take(sgx, ia_), sub_R(Rx[1.0], ia_)), trades_from(take(sgx, ib_), sub_R(Rx[1.0], ib_))
        ev_ok = (ev['net']['kind'] == 'net' and abs(ev['net']['stats']['mean_net_base'] - float(trx['net'].mean())) < 1e-9 and abs(ev['net']['p'] - stx['p_net_gt0']) < 0.05 and ev['diff']['kind'] == 'diff'
                 and abs(ev['diff']['diff_stats']['diff'] - float(tA['net'].mean() - tB['net'].mean())) < 1e-9 and ev['diff']['diff_stats']['arm_flagged']['n'] == len(tA['dm']) and all('arm_2atr_with_placebo' in ev[k] and isinstance(ev[k]['reading'], str) for k in ev))
    finally:
        globals()['PLACEBO_REPS'] = old_pr; globals()['S_FIRST'] = old_sf; WINDOWS.clear(); WINDOWS.update(oldw)
    chk(f'end-to-end plumbing on synthetic bars (squeeze -> signals -> walk -> sequencing -> stats -> 2 ATR arm + placebo): runs, shapes consistent, n {stx["n"]}', plumb)
    chk(f'Part S on synthetic 15m bars through part_s itself ({n_s1} S1 signals): every path starts at the minute that STARTS at the signal bar\'s close, in the same session (cv-118), ends before the flat clock and within 12 bars, carries that '
        'bar\'s ATR and release direction; S2 is a subset of S1; the same check FAILS when every entry is moved one minute early', n_s1 > 0 and qs and not qneg)
    chk('eval_test: the net kind returns the sequenced arm\'s own mean and day-block p; the difference kind returns flagged minus rest of the separately sequenced arms; both carry the 2 ATR arm + placebo and a reading', ev_ok)
    dayc = np.arange(14000, 14600)

    def cset(mu, seed, delay=None, nn=400):
        r_ = np.random.default_rng(seed); g_ = r_.normal(mu, 5.0, nn); s_ = dict(dm=np.sort(r_.choice(dayc, nn, replace=False)).astype(np.int32), m_in=np.full(nn, 600.0), side=np.ones(nn, np.int8), atr=np.full(nn, 5.0))
        if delay is not None:
            s_['delay'] = np.full(nn, delay) if np.isscalar(delay) else delay
        return s_, {1.0: dict(gu=g_, gd=-g_, eu=np.full(nn, 610.0), ed=np.full(nn, 610.0), xu=np.full(nn, NM.X_TGT, np.int8), xd=np.full(nn, NM.X_STOP, np.int8))}

    def ccase(mu_flag, mu_rest, delay, seed):
        d_ = {'flag': cset(mu_flag, seed, delay), 'unconf': cset(0.0, seed + 1), 'old_rest': cset(mu_rest[0], seed + 2)}; d_.update({f'rest{k}': cset(mu_rest[k], seed + 3 + k) for k in range(4)})
        return c_level_eval({k: v[0] for k, v in d_.items()}, {k: v[1] for k, v in d_.items()}, dayc, 14300, reps=2500)
    cA = ccase(5.0, [0.0] * 4, np.arange(400) % 4, 50); cB = ccase(-1.0, [-4.0] * 4, np.arange(400) % 4, 60); cC = ccase(0.0, [0.0, -1.0, -2.0, -3.0], 3, 70); cst = float(LA.net_usd(np.zeros(1), 1, LA.SLIP_BASE)[0])
    chk(f'C at levels, counted test on planted arms (net = 2 x points {cst:+.0f}): A flagged +5 pt vs rest 0 pt at every delay: both legs significant (p {cA["p"]:.4f}), four positive halves; B flagged -1 pt but above a rest of -4 pt: the '
        f'difference leg is significant ({cB["p_diff_matched"]:.4f}) yet the counted p is the flagged-above-zero leg ({cB["p"]:.4f}) and the flagged halves are negative; C flagged 0 pt entered 3 bars late, rest losing 1 pt more per bar of delay: '
        f'the delay-matched difference is {cC["diff_matched"]:+.2f} $ (about +6) while the reported delay-0 comparison is {cC["reported"]["rest_delay0"]["diff"]:+.2f} (about 0)',
        cA['p'] < 0.01 and all(v > 0 for v in cA['halves']) and len(cA['halves']) == 4 and cB['p_diff_matched'] < 0.01 and cB['p_flagged_gt0'] > 0.9 and cB['p'] == cB['p_flagged_gt0'] and cB['halves'][0] > 0 and cB['halves'][1] > 0 and cB['halves'][2] < 0
        and cB['halves'][3] < 0 and 4.5 < cC['diff_matched'] < 7.5 and abs(cC['reported']['rest_delay0']['diff']) < 1.5 and cC['delay_weights'] == [0.0, 0.0, 0.0, 1.0] and cA['unconfirmed_arm']['n'] == 400 and isinstance(reading(cA), str))
    fake = {t: dict(p=0.9, halves=[1.0, 1.0], per_week=1.0, reading='x') for t in TEST_IDS}; fake['S_4h_S1']['p'] = 0.001; fake['C_LEVEL'] = dict(cB, p=0.0001, reading='x'); vd = verdicts(fake); fB = (fake['C_LEVEL']['PASS'], fake['C_LEVEL']['holm_p'] < 0.10)
    fk2 = {t: dict(p=0.9, halves=[1.0, 1.0], per_week=1.0, reading='x') for t in TEST_IDS}; fk2['C_LEVEL'] = dict(cA, p=0.0001, reading='x'); fk2['F_ANY_20'] = dict(p=0.0001, halves=[1.0, 1.0], per_week=0.4, reading='x'); vd2 = verdicts(fk2)
    chk('verdicts (Holm 0.10 over the 13, parts): a lone p = 0.001 passes its part (S) and no other; C at levels with a tiny p but NEGATIVE flagged-arm halves does NOT pass (bug-fix 3) and passes with four positive halves; '
        'a tiny p under 0.5 trades a week does not pass', vd['S']['PASS'] and not vd['G']['PASS'] and fake['S_4h_S1']['holm_p'] < 0.10 and fB == (False, True) and not vd['C']['PASS'] and fk2['C_LEVEL']['PASS'] and vd2['C']['PASS']
        and not fk2['F_ANY_20']['PASS'] and not vd2['F']['PASS'])
    print(f'{sum(res)}/{len(res)} checks passed'); sys.exit(0 if all(res) else 1)


def part_s_plumbing(B, M, sg):
    """Selftest helper: (ok, the same check after moving every entry one minute EARLY = its negative control). ok = every Part S signal's minute path starts at the minute that STARTS at its signal bar's close (cv-118:
    minute-table m == the bar's close minute, same session), ends before the flat clock of that entry and within 12 bars, and the signal carries its bar's own close minute and ATR."""
    def good(i0):
        return bool(len(i0) and (M['m'][i0] == sg['m_in']).all() and (M['dm'][i0] == sg['dm']).all() and (M['dm'][sg['i1'] - 1] == sg['dm']).all() and (M['m'][sg['i1'] - 1] < NM.flat_minute(sg['m_in'])).all()
                    and ((sg['i1'] - sg['i0']) <= NM.H * int(B['tf'][0])).all() and (sg['i1'] > sg['i0']).all())
    return good(sg['i0']) and bool((B['m_end'][sg['bar']] == sg['m_in']).all()) and bool((B['atr'][sg['bar']].astype(np.float64) == sg['atr']).all()), good(sg['i0'] - 1)


if __name__ == '__main__':
    stage = sys.argv[1] if len(sys.argv) > 1 else ''
    if stage == 'run':
        run_stage(sys.argv[2:])
    else:
        {'selftest': selftest, 'dry': dry}.get(stage, lambda: sys.exit('usage: squeeze_flip_cvd.py selftest | dry | run [--rerun-look <label>]'))()
