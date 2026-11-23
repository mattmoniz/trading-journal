"""Market-Mechanics Candidates MM1..MM6 (docs/MM_CANDIDATES_PREREG_20261123.md).

Strictly causal (cv-118) 1-minute NQ triggers, trailing 20-session clock-bucket
quantiles (hr-003), bar-level realistic() parity replay (flushStudyLib.mjs),
and sealed-window guards (hr-023: 2025-05-17..2026-06-14 never loaded).
"""
from collections import defaultdict, deque
import datetime
import numpy as np
import pandas as pd

SEALED_START = '2025-05-17'
SEALED_END = '2026-06-14'

RTH_OPEN_S = 55800
RTH_IB_END_S = 59400
RTH_CLOSE_S = 79200
RTH_FLAT_S = 78900       # 15:55 ET
GBX_FLAT_MORNING_S = 55500  # 09:25 ET
GBX_FLAT_CLOSE_S = 82500    # 16:55 ET

DOLLARS_PER_POINT = 2.0
COMMISSION_RT = 2.0


def assert_no_sealed(dates_iter, label='data'):
    """Assert zero rows fall inside the sealed window 2025-05-17..2026-06-14."""
    for d in dates_iter:
        ds = str(d)
        if SEALED_START <= ds <= SEALED_END:
            raise RuntimeError(
                f'Sealed window violation ({SEALED_START}..{SEALED_END}) in {label}: {ds}'
            )


def nq_roll_week_dates(year):
    """Exact port of server/services/acdShared.js getNqRollWeekDates(year)."""
    excluded = set()
    for month in (3, 6, 9, 12):
        d = datetime.date(year, month, 1)
        thursdays = []
        fridays = []
        while d.month == month:
            wd = d.weekday()  # Mon=0 .. Sun=6; Thu=3, Fri=4
            if wd == 3:
                thursdays.append(d)
            elif wd == 4:
                fridays.append(d)
            d += datetime.timedelta(days=1)
        second_thu = thursdays[1]
        third_fri = fridays[2]
        monday_before = third_fri - datetime.timedelta(days=4)
        cur = second_thu
        while cur <= monday_before:
            excluded.add(cur.isoformat())
            cur += datetime.timedelta(days=1)
    return excluded


def is_inside_nq_roll_week(date_str):
    year = int(str(date_str)[:4])
    return str(date_str) in nq_roll_week_dates(year)


def compute_atr15(h, l, c):
    """Causal 15-bar rolling mean of 1m True Range within a session."""
    n = len(c)
    tr = np.empty(n, dtype=float)
    if n == 0:
        return tr
    tr[0] = float(h[0] - l[0])
    if n > 1:
        hl = h[1:] - l[1:]
        hc = np.abs(h[1:] - c[:-1])
        lc = np.abs(l[1:] - c[:-1])
        tr[1:] = np.maximum(hl, np.maximum(hc, lc))
    cs = np.cumsum(tr)
    atr = np.empty(n, dtype=float)
    for i in range(n):
        if i < 15:
            atr[i] = cs[i] / (i + 1)
        else:
            atr[i] = (cs[i] - cs[i - 15]) / 15.0
    return atr


def clamp(val, lo, hi):
    return max(lo, min(hi, val))


def realistic_bar_replay(o, h, l, c, sec, i_dec, side, entry_ref, stop_pts, tgt_pts, max_hold_s, close_cut_s, is_mirror=False):
    """Bar-level replay mirroring scripts/lib/flushStudyLib.mjs realistic().

    Entry at o[i_dec + 1], gap-aware stop-first tie-breaking, flat at close_cut_s.
    Returns dict(pnl, exit_sec, outcome, entry, exit) or None if no next bar.
    """
    i_ent = i_dec + 1
    if i_ent >= len(o) or sec[i_ent] >= close_cut_s:
        return None
    entry = float(o[i_ent])
    t_end = min(float(sec[i_dec] + 60.0 + max_hold_s), float(close_cut_s))

    stop = entry - side * stop_pts
    tgt = entry + side * tgt_pts

    # Check if already beyond stop at open (gap-aware)
    exit_px = None
    exit_sec = float(sec[i_ent])
    outcome = 'TIME_EXPIRED'

    last_idx = i_ent
    for k in range(i_ent, len(o)):
        if sec[k] >= t_end:
            break
        last_idx = k
        if side > 0:
            if o[k] <= stop:
                exit_px = float(o[k])
                exit_sec = float(sec[k])
                outcome = 'STOP_HIT'
                break
            if l[k] <= stop:
                exit_px = float(stop)
                exit_sec = float(sec[k])
                outcome = 'STOP_HIT'
                break
            if h[k] >= tgt:
                exit_px = float(max(tgt, o[k]))
                exit_sec = float(sec[k])
                outcome = 'TARGET_HIT'
                break
        else:
            if o[k] >= stop:
                exit_px = float(o[k])
                exit_sec = float(sec[k])
                outcome = 'STOP_HIT'
                break
            if h[k] >= stop:
                exit_px = float(stop)
                exit_sec = float(sec[k])
                outcome = 'STOP_HIT'
                break
            if l[k] <= tgt:
                exit_px = float(min(tgt, o[k]))
                exit_sec = float(sec[k])
                outcome = 'TARGET_HIT'
                break

    if exit_px is None:
        exit_px = float(c[last_idx])
        exit_sec = float(sec[last_idx] + 60.0)
        outcome = 'TIME_EXPIRED'

    pnl = side * (exit_px - entry) * DOLLARS_PER_POINT - COMMISSION_RT
    return dict(pnl=float(pnl), exit_sec=exit_sec, outcome=outcome, entry=entry, exit=exit_px)


class ClockQuantileStore:
    """Strictly causal trailing 20-session 30m clock-bucket quantile store."""

    def __init__(self, window_sessions=20, min_sessions=10, min_obs=20):
        self.window_sessions = window_sessions
        self.min_sessions = min_sessions
        self.min_obs = min_obs
        # metric -> cb -> deque of (date, np.ndarray)
        self.data = defaultdict(lambda: defaultdict(lambda: deque(maxlen=self.window_sessions)))
        self._cache = {}

    def get_quantile(self, metric, cb, q):
        key = (metric, cb, q)
        if key in self._cache:
            return self._cache[key]
        dq = self.data[metric].get(cb)
        if not dq or len(dq) < self.min_sessions:
            self._cache[key] = None
            return None
        arr = np.concatenate([x[1] for x in dq])
        if len(arr) < self.min_obs:
            self._cache[key] = None
            return None
        val = float(np.quantile(arr, q))
        self._cache[key] = val
        return val

    def add_session_metric(self, metric, date_str, cb_arr, val_arr):
        """Record completed session observations per cb after the session finishes."""
        self._cache.clear()
        if len(cb_arr) == 0:
            return
        df = pd.DataFrame({'cb': cb_arr, 'v': val_arr})
        for cb, grp in df.groupby('cb'):
            vals = grp['v'].dropna().values.astype(float)
            if len(vals) > 0:
                self.data[metric][int(cb)].append((date_str, vals))


def _session_arrays(sess_df):
    sec = sess_df['sec'].values.astype(np.int64)
    o = sess_df['o'].values.astype(float)
    h = sess_df['h'].values.astype(float)
    l = sess_df['l'].values.astype(float)
    c = sess_df['c'].values.astype(float)
    v = sess_df['v'].values.astype(float)
    buy = sess_df['buy'].values.astype(float)
    sell = sess_df['sell'].values.astype(float)
    atr15 = compute_atr15(h, l, c)
    cb = sec // 1800
    return dict(sec=sec, o=o, h=h, l=l, c=c, v=v, buy=buy, sell=sell, atr15=atr15, cb=cb)


def compute_session_metrics_for_quantiles(arr, prior_rth_hi=None, prior_rth_lo=None):
    """Compute per-bar metrics from a completed session to feed ClockQuantileStore."""
    sec, o, h, l, c, v, buy, sell = (
        arr['sec'], arr['o'], arr['h'], arr['l'], arr['c'], arr['v'], arr['buy'], arr['sell']
    )
    n = len(sec)
    cb = arr['cb']

    # vol1
    vol1 = v.copy()
    bar_rng = h - l

    # range15: max(h[i-15:i]) - min(l[i-15:i])
    range15 = np.full(n, np.nan)
    for i in range(15, n):
        range15[i] = float(np.max(h[i - 15:i]) - np.min(l[i - 15:i]))

    # absdelta3 and vol3 over [i-2, i-1, i]
    delta1 = buy - sell
    absdelta3 = np.full(n, np.nan)
    vol3 = np.full(n, np.nan)
    for i in range(2, n):
        absdelta3[i] = abs(float(delta1[i - 2] + delta1[i - 1] + delta1[i]))
        vol3[i] = float(v[i - 2] + v[i - 1] + v[i])

    # rth_range and disp930
    rth_range = np.full(n, np.nan)
    disp930 = np.full(n, np.nan)
    rth_idx = np.flatnonzero((sec >= RTH_OPEN_S) & (sec < RTH_CLOSE_S))
    if len(rth_idx) > 0:
        i0 = int(rth_idx[0])
        if 55800 <= sec[i0] < 56100:
            O_0 = o[i0]
            r_hi = h[i0]
            r_lo = l[i0]
            for i in rth_idx:
                if h[i] > r_hi:
                    r_hi = h[i]
                if l[i] < r_lo:
                    r_lo = l[i]
                rth_range[i] = r_hi - r_lo
                disp930[i] = max(r_hi - O_0, O_0 - r_lo)

    # gbx_range
    gbx_range = np.full(n, np.nan)
    gbx_idx = np.flatnonzero((sec >= 0) & (sec < RTH_OPEN_S))
    if len(gbx_idx) > 0:
        g_hi = h[gbx_idx[0]]
        g_lo = l[gbx_idx[0]]
        for i in gbx_idx:
            if h[i] > g_hi:
                g_hi = h[i]
            if l[i] < g_lo:
                g_lo = l[i]
            gbx_range[i] = g_hi - g_lo

    return dict(
        cb=cb,
        vol1=vol1,
        bar_range=bar_rng,
        range15=range15,
        absdelta3=absdelta3,
        vol3=vol3,
        rth_range=rth_range,
        disp930=disp930,
        gbx_range=gbx_range,
    )


def detect_mm1_triggers(arr, qstore, evening_missing=False, mode='RTH', pd_high=None, pd_low=None):
    """MM1: ON/IB Breakout That Builds Acceptance (RTH) or PD_HIGH/PD_LOW (Globex).

    Strictly causal: at bar i, reads only <= i.
    """
    sec, o, h, l, c, v, atr15, cb = (
        arr['sec'], arr['o'], arr['h'], arr['l'], arr['c'], arr['v'], arr['atr15'], arr['cb']
    )
    n = len(sec)
    triggers = []
    controls = []

    if mode == 'RTH':
        onh = onl = None
        if not evening_missing:
            on_mask = (sec >= 0) & (sec < RTH_OPEN_S)
            if np.any(on_mask):
                onh = float(np.max(h[on_mask]))
                onl = float(np.min(l[on_mask]))
        ibh = ibl = None
        ib_hi_run = -np.inf
        ib_lo_run = np.inf
        ib_started = False

        fired_pairs = set()
        for i in range(2, n):
            s = int(sec[i])
            if RTH_OPEN_S <= s < RTH_IB_END_S:
                ib_started = True
                if h[i] > ib_hi_run:
                    ib_hi_run = float(h[i])
                if l[i] < ib_lo_run:
                    ib_lo_run = float(l[i])
            if s >= RTH_IB_END_S and ib_started and ibh is None:
                ibh = ib_hi_run
                ibl = ib_lo_run

            if not (56160 <= s <= 76500):
                continue
            p50_vol = qstore.get_quantile('vol1', int(cb[i]), 0.50)
            if p50_vol is None or atr15[i] <= 0:
                continue

            bounds = []
            if onh is not None:
                bounds.append(('ONH', onh, 1))
                bounds.append(('ONL', onl, -1))
            if ibh is not None and s >= 59460:
                bounds.append(('IBH', ibh, 1))
                bounds.append(('IBL', ibl, -1))

            for bname, L, side in bounds:
                if (bname, side) in fired_pairs:
                    continue
                if side == 1:
                    cond = (
                        c[i - 2] <= L and c[i - 1] > L and c[i] > L
                        and h[i] > h[i - 1] and (v[i] + v[i - 1]) > 2.0 * p50_vol
                    )
                    ctrl_cond = (
                        i >= 3 and c[i - 2] <= L and c[i - 1] > L and not (
                            c[i] > L and h[i] > h[i - 1] and (v[i] + v[i - 1]) > 2.0 * p50_vol
                        )
                    )
                else:
                    cond = (
                        c[i - 2] >= L and c[i - 1] < L and c[i] < L
                        and l[i] < l[i - 1] and (v[i] + v[i - 1]) > 2.0 * p50_vol
                    )
                    ctrl_cond = (
                        i >= 3 and c[i - 2] >= L and c[i - 1] < L and not (
                            c[i] < L and l[i] < l[i - 1] and (v[i] + v[i - 1]) > 2.0 * p50_vol
                        )
                    )

                if cond:
                    fired_pairs.add((bname, side))
                    raw_dist = abs(c[i] - L) + 0.5 * atr15[i]
                    r_pts = clamp(raw_dist, 0.75 * atr15[i], 2.0 * atr15[i])
                    triggers.append(dict(
                        i=i, sec=s, side=side, entry_ref=float(c[i]),
                        r_pts=float(r_pts), tgt_mult=2.0, max_hold_s=2700,
                        close_cut_s=RTH_FLAT_S, boundary=bname, level=float(L),
                        atr15=float(atr15[i]),
                    ))
                elif ctrl_cond:
                    raw_dist = abs(c[i] - L) + 0.5 * atr15[i]
                    r_pts = clamp(raw_dist, 0.75 * atr15[i], 2.0 * atr15[i])
                    controls.append(dict(
                        i=i, sec=s, side=side, entry_ref=float(c[i]),
                        r_pts=float(r_pts), tgt_mult=2.0, max_hold_s=2700,
                        close_cut_s=RTH_FLAT_S, boundary=bname, level=float(L),
                    ))
    else:
        # Globex: 18:30-09:15 ET (1800 <= sec <= 54900) on PD_HIGH / PD_LOW
        if pd_high is None or pd_low is None:
            return triggers, controls
        fired_pairs = set()
        for i in range(2, n):
            s = int(sec[i])
            if not (1800 <= s <= 54900):
                continue
            p50_vol = qstore.get_quantile('vol1', int(cb[i]), 0.50)
            if p50_vol is None or atr15[i] <= 0:
                continue
            for bname, L, side in (('PD_HIGH', pd_high, 1), ('PD_LOW', pd_low, -1)):
                if (bname, side) in fired_pairs:
                    continue
                if side == 1:
                    cond = (
                        c[i - 2] <= L and c[i - 1] > L and c[i] > L
                        and h[i] > h[i - 1] and (v[i] + v[i - 1]) > 2.0 * p50_vol
                    )
                else:
                    cond = (
                        c[i - 2] >= L and c[i - 1] < L and c[i] < L
                        and l[i] < l[i - 1] and (v[i] + v[i - 1]) > 2.0 * p50_vol
                    )
                if cond:
                    fired_pairs.add((bname, side))
                    raw_dist = abs(c[i] - L) + 0.5 * atr15[i]
                    r_pts = clamp(raw_dist, 0.75 * atr15[i], 2.0 * atr15[i])
                    triggers.append(dict(
                        i=i, sec=s, side=side, entry_ref=float(c[i]),
                        r_pts=float(r_pts), tgt_mult=2.0, max_hold_s=2700,
                        close_cut_s=GBX_FLAT_MORNING_S, boundary=bname, level=float(L),
                        atr15=float(atr15[i]),
                    ))
    return triggers, controls


def detect_mm2_triggers(arr, mode='RTH'):
    """MM2: Developing Session High/Low Liquidity Sweep & Reclaim."""
    sec, o, h, l, c, atr15 = arr['sec'], arr['o'], arr['h'], arr['l'], arr['c'], arr['atr15']
    n = len(sec)
    triggers = []
    controls = []

    start_track_s = RTH_OPEN_S if mode == 'RTH' else 0
    win_lo, win_hi = (57600, 76800) if mode == 'RTH' else (3600, 54000)
    close_cut_s = RTH_FLAT_S if mode == 'RTH' else GBX_FLAT_MORNING_S

    # History of SH/SL and their age before each bar
    sh_hist = []
    sl_hist = []
    age_sh_hist = []
    age_sl_hist = []

    sh = -np.inf
    sl = np.inf
    age_sh = 0
    age_sl = 0
    started = False

    for i in range(n):
        s = int(sec[i])
        if s >= start_track_s and not started:
            started = True
            sh = float(h[i])
            sl = float(l[i])
            age_sh = 0
            age_sl = 0
            sh_hist.append(sh)
            sl_hist.append(sl)
            age_sh_hist.append(age_sh)
            age_sl_hist.append(age_sl)
            continue

        if not started:
            sh_hist.append(sh)
            sl_hist.append(sl)
            age_sh_hist.append(0)
            age_sl_hist.append(0)
            continue

        # Record SH/SL strictly BEFORE bar i updates them
        sh_hist.append(sh)
        sl_hist.append(sl)
        age_sh_hist.append(age_sh)
        age_sl_hist.append(age_sl)

        if win_lo <= s <= win_hi and atr15[i] > 0:
            rng_i = max(h[i] - l[i], 0.25)
            # Check k in {1, 2, 3}
            fired_short = False
            for k in (1, 2, 3):
                idx0 = i - k + 1
                if idx0 < 0:
                    continue
                sh_pre = sh_hist[idx0]
                age_pre = age_sh_hist[idx0]
                if not np.isfinite(sh_pre) or age_pre < 20:
                    continue
                sw_hi = float(np.max(h[idx0:i + 1]))
                if sw_hi > sh_pre + 0.15 * atr15[i] and c[i] < sh_pre and (h[i] - c[i]) / rng_i >= 0.50:
                    stop_px = sw_hi + 0.25 * atr15[i]
                    r_pts = clamp(abs(c[i] - stop_px), 0.5 * atr15[i], 2.0 * atr15[i])
                    triggers.append(dict(
                        i=i, sec=s, side=-1, entry_ref=float(c[i]),
                        r_pts=float(r_pts), tgt_mult=1.5, max_hold_s=2700,
                        close_cut_s=close_cut_s, age=int(age_pre), k=k,
                        atr15=float(atr15[i]),
                    ))
                    fired_short = True
                    break

            if not fired_short and i >= 3:
                # Same-day control: 3 bars ago broke SH_{i-3} by >0.15*ATR15 and did NOT reclaim
                idx_b = i - 3
                sh_pre = sh_hist[idx_b]
                age_pre = age_sh_hist[idx_b]
                if np.isfinite(sh_pre) and age_pre >= 20 and h[idx_b] > sh_pre + 0.15 * atr15[idx_b]:
                    if np.all(c[idx_b:i + 1] >= sh_pre):
                        sw_hi = float(np.max(h[idx_b:i + 1]))
                        stop_px = sw_hi + 0.25 * atr15[i]
                        r_pts = clamp(abs(c[i] - stop_px), 0.5 * atr15[i], 2.0 * atr15[i])
                        controls.append(dict(
                            i=i, sec=s, side=-1, entry_ref=float(c[i]),
                            r_pts=float(r_pts), tgt_mult=1.5, max_hold_s=2700,
                            close_cut_s=close_cut_s,
                        ))

            fired_long = False
            for k in (1, 2, 3):
                idx0 = i - k + 1
                if idx0 < 0:
                    continue
                sl_pre = sl_hist[idx0]
                age_pre = age_sl_hist[idx0]
                if not np.isfinite(sl_pre) or age_pre < 20:
                    continue
                sw_lo = float(np.min(l[idx0:i + 1]))
                if sw_lo < sl_pre - 0.15 * atr15[i] and c[i] > sl_pre and (c[i] - l[i]) / rng_i >= 0.50:
                    stop_px = sw_lo - 0.25 * atr15[i]
                    r_pts = clamp(abs(c[i] - stop_px), 0.5 * atr15[i], 2.0 * atr15[i])
                    triggers.append(dict(
                        i=i, sec=s, side=1, entry_ref=float(c[i]),
                        r_pts=float(r_pts), tgt_mult=1.5, max_hold_s=2700,
                        close_cut_s=close_cut_s, age=int(age_pre), k=k,
                        atr15=float(atr15[i]),
                    ))
                    fired_long = True
                    break

            if not fired_long and i >= 3:
                idx_b = i - 3
                sl_pre = sl_hist[idx_b]
                age_pre = age_sl_hist[idx_b]
                if np.isfinite(sl_pre) and age_pre >= 20 and l[idx_b] < sl_pre - 0.15 * atr15[idx_b]:
                    if np.all(c[idx_b:i + 1] <= sl_pre):
                        sw_lo = float(np.min(l[idx_b:i + 1]))
                        stop_px = sw_lo - 0.25 * atr15[i]
                        r_pts = clamp(abs(c[i] - stop_px), 0.5 * atr15[i], 2.0 * atr15[i])
                        controls.append(dict(
                            i=i, sec=s, side=1, entry_ref=float(c[i]),
                            r_pts=float(r_pts), tgt_mult=1.5, max_hold_s=2700,
                            close_cut_s=close_cut_s,
                        ))

        # Update SH/SL strictly AFTER checking bar i
        if h[i] > sh:
            sh = float(h[i])
            age_sh = 0
        else:
            age_sh += 1
        if l[i] < sl:
            sl = float(l[i])
            age_sl = 0
        else:
            age_sl += 1

    return triggers, controls


def detect_mm3_triggers(arr, qstore, mode='RTH'):
    """MM3: Micro-Balance Compression Squeeze -> Volume-Confirmed Breakout."""
    sec, h, l, c, v, atr15, cb = (
        arr['sec'], arr['h'], arr['l'], arr['c'], arr['v'], arr['atr15'], arr['cb']
    )
    n = len(sec)
    triggers = []
    controls = []
    win_lo, win_hi = (57000, 76800) if mode == 'RTH' else (1800, 54000)
    close_cut_s = RTH_FLAT_S if mode == 'RTH' else GBX_FLAT_MORNING_S

    for i in range(15, n):
        s = int(sec[i])
        if not (win_lo <= s <= win_hi) or atr15[i] <= 0:
            continue
        p15_rng = qstore.get_quantile('range15', int(cb[i]), 0.15)
        p75_vol = qstore.get_quantile('vol1', int(cb[i]), 0.75)
        p50_vol = qstore.get_quantile('vol1', int(cb[i]), 0.50)
        if p15_rng is None or p75_vol is None or p50_vol is None:
            continue

        box_hi = float(np.max(h[i - 15:i]))
        box_lo = float(np.min(l[i - 15:i]))
        box_rng = box_hi - box_lo
        if box_rng > p15_rng:
            continue

        clv = (c[i] - l[i]) / max(h[i] - l[i], 0.25)
        side = 0
        if c[i] > box_hi and clv >= 0.70:
            side = 1
        elif c[i] < box_lo and clv <= 0.30:
            side = -1
        if side == 0:
            continue

        stop_px = (box_lo - 0.25 * atr15[i]) if side == 1 else (box_hi + 0.25 * atr15[i])
        r_pts = clamp(abs(c[i] - stop_px), 0.5 * atr15[i], 2.0 * atr15[i])
        if v[i] >= p75_vol:
            triggers.append(dict(
                i=i, sec=s, side=side, entry_ref=float(c[i]),
                r_pts=float(r_pts), tgt_mult=2.0, max_hold_s=2700,
                close_cut_s=close_cut_s, atr15=float(atr15[i]),
            ))
        elif v[i] < p50_vol:
            controls.append(dict(
                i=i, sec=s, side=side, entry_ref=float(c[i]),
                r_pts=float(r_pts), tgt_mult=2.0, max_hold_s=2700,
                close_cut_s=close_cut_s,
            ))
    return triggers, controls


def detect_mm4_triggers(arr, qstore):
    """MM4: First Orderly Pullback-Resumption After Morning Displacement (RTH 09:45-11:15 ET only)."""
    sec, o, h, l, c, atr15, cb = (
        arr['sec'], arr['o'], arr['h'], arr['l'], arr['c'], arr['atr15'], arr['cb']
    )
    n = len(sec)
    triggers = []
    controls = []

    idx_0930 = None
    for i in range(n):
        if 55800 <= sec[i] < 56100:
            idx_0930 = i
            break
    if idx_0930 is None:
        return triggers, controls

    O_0 = float(o[idx_0930])
    run_hi = float(h[idx_0930])
    run_lo = float(l[idx_0930])
    armed_side = 0
    pb_extreme = None
    fired = False

    for i in range(idx_0930 + 1, n):
        s = int(sec[i])
        if h[i] > run_hi:
            run_hi = float(h[i])
        if l[i] < run_lo:
            run_lo = float(l[i])

        if not (56700 <= s <= 62100):
            continue
        if fired or atr15[i] <= 0:
            continue

        p75_disp = qstore.get_quantile('disp930', int(cb[i]), 0.75)
        if p75_disp is None:
            continue

        fav_up = run_hi - O_0
        fav_dn = O_0 - run_lo

        if armed_side == 0:
            if fav_up >= p75_disp and fav_up >= 2.0 * max(fav_dn, 1.0):
                armed_side = 1
                pb_extreme = float(l[i])
            elif fav_dn >= p75_disp and fav_dn >= 2.0 * max(fav_up, 1.0):
                armed_side = -1
                pb_extreme = float(h[i])

        if armed_side == 1:
            if l[i] < pb_extreme:
                pb_extreme = float(l[i])
            pb_peak = run_hi
            denom = pb_peak - O_0
            if denom > 0 and i > idx_0930:
                retrace = (pb_peak - c[i - 1]) / denom
                if 0.25 <= retrace <= 0.70 and c[i] > h[i - 1] and c[i] > O_0:
                    stop_px = pb_extreme - 0.25 * atr15[i]
                    r_pts = clamp(abs(c[i] - stop_px), 0.5 * atr15[i], 2.0 * atr15[i])
                    triggers.append(dict(
                        i=i, sec=s, side=1, entry_ref=float(c[i]),
                        r_pts=float(r_pts), tgt_mult=2.0, max_hold_s=3600,
                        close_cut_s=RTH_FLAT_S, atr15=float(atr15[i]),
                    ))
                    fired = True
        elif armed_side == -1:
            if h[i] > pb_extreme:
                pb_extreme = float(h[i])
            pb_trough = run_lo
            denom = O_0 - pb_trough
            if denom > 0 and i > idx_0930:
                retrace = (c[i - 1] - pb_trough) / denom
                if 0.25 <= retrace <= 0.70 and c[i] < l[i - 1] and c[i] < O_0:
                    stop_px = pb_extreme + 0.25 * atr15[i]
                    r_pts = clamp(abs(c[i] - stop_px), 0.5 * atr15[i], 2.0 * atr15[i])
                    triggers.append(dict(
                        i=i, sec=s, side=-1, entry_ref=float(c[i]),
                        r_pts=float(r_pts), tgt_mult=2.0, max_hold_s=3600,
                        close_cut_s=RTH_FLAT_S, atr15=float(atr15[i]),
                    ))
                    fired = True

    if not fired:
        # Same-day control on non-impulse / non-trigger days: mid-window bar in dominant 09:30-to-t direction
        cand_bars = [i for i in range(idx_0930 + 1, n) if 56700 <= sec[i] <= 62100 and atr15[i] > 0]
        if cand_bars:
            ic = cand_bars[len(cand_bars) // 2]
            side = 1 if c[ic] >= O_0 else -1
            r_pts = clamp(atr15[ic], 0.5 * atr15[ic], 2.0 * atr15[ic])
            controls.append(dict(
                i=ic, sec=int(sec[ic]), side=side, entry_ref=float(c[ic]),
                r_pts=float(r_pts), tgt_mult=2.0, max_hold_s=3600,
                close_cut_s=RTH_FLAT_S,
            ))

    return triggers, controls


def detect_mm5_triggers(arr, qstore, mode='RTH'):
    """MM5: Afternoon Exhaustion Snapback (RTH 13:30-15:15 ET) or Globex 00:00-07:30 ET."""
    sec, o, h, l, c, atr15, cb = (
        arr['sec'], arr['o'], arr['h'], arr['l'], arr['c'], arr['atr15'], arr['cb']
    )
    n = len(sec)
    triggers = []
    controls = []

    start_track_s = RTH_OPEN_S if mode == 'RTH' else 0
    win_lo, win_hi = (70200, 76500) if mode == 'RTH' else (21600, 48600)
    rng_metric = 'rth_range' if mode == 'RTH' else 'gbx_range'
    close_cut_s = RTH_FLAT_S if mode == 'RTH' else GBX_FLAT_MORNING_S

    run_hi = -np.inf
    run_lo = np.inf
    started = False

    for i in range(30, n):
        s = int(sec[i])
        if s >= start_track_s:
            if not started:
                started = True
                run_hi = float(h[i])
                run_lo = float(l[i])
            else:
                if h[i] > run_hi:
                    run_hi = float(h[i])
                if l[i] < run_lo:
                    run_lo = float(l[i])

        if not started or not (win_lo <= s <= win_hi) or atr15[i] <= 0:
            continue

        p60_sess = qstore.get_quantile(rng_metric, int(cb[i]), 0.60)
        p50_bar = qstore.get_quantile('bar_range', int(cb[i]), 0.50)
        if p60_sess is None or p50_bar is None:
            continue

        if (run_hi - run_lo) < p60_sess:
            continue

        rng_i = h[i] - l[i]
        hi30 = float(np.max(h[i - 30:i]))
        lo30 = float(np.min(l[i - 30:i]))

        if rng_i >= p50_bar:
            up_wick = (h[i] - max(o[i], c[i])) / max(rng_i, 0.25)
            dn_wick = (min(o[i], c[i]) - l[i]) / max(rng_i, 0.25)

            if (h[i] > hi30 or h[i - 1] > hi30) and c[i] < c[i - 1] and c[i] < o[i] and up_wick >= 0.35:
                stop_px = max(h[i], h[i - 1]) + 0.25 * atr15[i]
                r_pts = clamp(abs(c[i] - stop_px), 0.5 * atr15[i], 1.5 * atr15[i])
                triggers.append(dict(
                    i=i, sec=s, side=-1, entry_ref=float(c[i]),
                    r_pts=float(r_pts), tgt_mult=1.5, max_hold_s=2700,
                    close_cut_s=close_cut_s, atr15=float(atr15[i]),
                ))
            elif (l[i] < lo30 or l[i - 1] < lo30) and c[i] > c[i - 1] and c[i] > o[i] and dn_wick >= 0.35:
                stop_px = min(l[i], l[i - 1]) - 0.25 * atr15[i]
                r_pts = clamp(abs(c[i] - stop_px), 0.5 * atr15[i], 1.5 * atr15[i])
                triggers.append(dict(
                    i=i, sec=s, side=1, entry_ref=float(c[i]),
                    r_pts=float(r_pts), tgt_mult=1.5, max_hold_s=2700,
                    close_cut_s=close_cut_s, atr15=float(atr15[i]),
                ))
            elif h[i] > hi30 and up_wick < 0.35:
                stop_px = max(h[i], h[i - 1]) + 0.25 * atr15[i]
                r_pts = clamp(abs(c[i] - stop_px), 0.5 * atr15[i], 1.5 * atr15[i])
                controls.append(dict(
                    i=i, sec=s, side=-1, entry_ref=float(c[i]),
                    r_pts=float(r_pts), tgt_mult=1.5, max_hold_s=2700,
                    close_cut_s=close_cut_s,
                ))
            elif l[i] < lo30 and dn_wick < 0.35:
                stop_px = min(l[i], l[i - 1]) - 0.25 * atr15[i]
                r_pts = clamp(abs(c[i] - stop_px), 0.5 * atr15[i], 1.5 * atr15[i])
                controls.append(dict(
                    i=i, sec=s, side=1, entry_ref=float(c[i]),
                    r_pts=float(r_pts), tgt_mult=1.5, max_hold_s=2700,
                    close_cut_s=close_cut_s,
                ))
    return triggers, controls


def detect_mm6_triggers(arr, qstore, mode='RTH'):
    """MM6: High-Effort / Zero-Progress 1-Minute Bid/Ask Absorption Trap."""
    sec, o, h, l, c, v, buy, sell, atr15, cb = (
        arr['sec'], arr['o'], arr['h'], arr['l'], arr['c'], arr['v'],
        arr['buy'], arr['sell'], arr['atr15'], arr['cb']
    )
    n = len(sec)
    triggers = []
    controls = []
    win_lo, win_hi = (56700, 76800) if mode == 'RTH' else (1800, 54000)
    close_cut_s = RTH_FLAT_S if mode == 'RTH' else GBX_FLAT_MORNING_S

    for i in range(2, n):
        s = int(sec[i])
        if not (win_lo <= s <= win_hi) or atr15[i] <= 0:
            continue
        p80_d3 = qstore.get_quantile('absdelta3', int(cb[i]), 0.80)
        p67_v3 = qstore.get_quantile('vol3', int(cb[i]), 0.67)
        if p80_d3 is None or p67_v3 is None:
            continue

        delta3 = float((buy[i - 2] - sell[i - 2]) + (buy[i - 1] - sell[i - 1]) + (buy[i] - sell[i]))
        vol3 = float(v[i - 2] + v[i - 1] + v[i])
        if abs(delta3) < p80_d3 or vol3 < p67_v3:
            continue

        hi3 = float(max(h[i - 2], h[i - 1], h[i]))
        lo3 = float(min(l[i - 2], l[i - 1], l[i]))
        rng3 = max(hi3 - lo3, 0.25)
        net3 = float(c[i] - o[i - 2])

        if delta3 > 0 and net3 <= 0.15 * atr15[i] and c[i] < hi3 - 0.50 * rng3:
            stop_px = hi3 + 0.25 * atr15[i]
            r_pts = clamp(abs(c[i] - stop_px), 0.5 * atr15[i], 1.5 * atr15[i])
            triggers.append(dict(
                i=i, sec=s, side=-1, entry_ref=float(c[i]),
                r_pts=float(r_pts), tgt_mult=1.5, max_hold_s=2700,
                close_cut_s=close_cut_s, atr15=float(atr15[i]),
            ))
        elif delta3 < 0 and net3 >= -0.15 * atr15[i] and c[i] > lo3 + 0.50 * rng3:
            stop_px = lo3 - 0.25 * atr15[i]
            r_pts = clamp(abs(c[i] - stop_px), 0.5 * atr15[i], 1.5 * atr15[i])
            triggers.append(dict(
                i=i, sec=s, side=1, entry_ref=float(c[i]),
                r_pts=float(r_pts), tgt_mult=1.5, max_hold_s=2700,
                close_cut_s=close_cut_s, atr15=float(atr15[i]),
            ))
        elif np.sign(delta3) * net3 >= 0.75 * atr15[i]:
            side_fade = -1 if delta3 > 0 else 1
            stop_px = (hi3 + 0.25 * atr15[i]) if side_fade == -1 else (lo3 - 0.25 * atr15[i])
            r_pts = clamp(abs(c[i] - stop_px), 0.5 * atr15[i], 1.5 * atr15[i])
            controls.append(dict(
                i=i, sec=s, side=side_fade, entry_ref=float(c[i]),
                r_pts=float(r_pts), tgt_mult=1.5, max_hold_s=2700,
                close_cut_s=close_cut_s,
            ))
    return triggers, controls
