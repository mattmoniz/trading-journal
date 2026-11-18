"""Shared tick-level first-passage setup simulator (RTH and Globex).
Reuses store.py sessions and fills.py bands/dollars.
RTH fires pass t_close = min(expires_at, RTH_CLOSE_S) and rth=True.
Globex fires pass t_close = min(expires_at, session_close_s) and rth=False.
"""
import os
import sys
import datetime
from zoneinfo import ZoneInfo
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import store
from fills import TICK, dollars

ET = ZoneInfo('America/New_York')
GLOBEX_CLOSE_S = 23 * 3600.0  # 17:00 ET is 23h after 18:00 ET prior-day open


def _unfilled():
    return dict(
        filled=False, fill_mode='UNFILLED', outcome='UNFILLED',
        entry=np.nan, exit=np.nan, dollars=0.0,
        t_entry=np.nan, t_exit=np.nan, mae_pts=0.0, mfe_pts=0.0,
    )


def session_date_from_fired_at(fired_at_str):
    """Map an ET timestamp string to its store.py session trade date d (18:00 ET of d-1 .. 17:00 ET of d)."""
    dt = datetime.datetime.fromisoformat(str(fired_at_str))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=ET)
    else:
        dt = dt.astimezone(ET)
    d = dt.date()
    if dt.hour >= 18:
        d = d + datetime.timedelta(days=1)
    return d.isoformat()


def session_close_sec(session_date):
    """Session end (17:00 ET of session_date) in seconds since that session's 18:00 ET open."""
    return (store.session_close_utc_us(session_date) - store.session_open_utc_us(session_date)) / 1e6


def simulate_fire(sec, px, t_dec, t_close, side, entry_lo, entry_hi, stop, t1, band, rth=True):
    """Simulate a single setup fire on session tick arrays (sec, px) up to t_close."""
    t_end = float(t_close)
    t_ent = float(t_dec) + band.delay_s
    if t_ent >= t_end:
        return _unfilled()

    ie = int(np.searchsorted(sec, t_ent, side='left'))
    if ie >= len(sec) or sec[ie] >= t_end:
        return _unfilled()

    iend = int(np.searchsorted(sec, t_end, side='left'))
    p0 = float(px[ie])
    slip = band.slip(rth)
    thr = band.through_ticks * TICK

    if entry_lo <= p0 <= entry_hi:
        i_fill = ie
        entry = p0 + side * slip
        fill_mode = 'IMMEDIATE'
    elif (side > 0 and p0 < entry_lo) or (side < 0 and p0 > entry_hi):
        i_fill = ie
        entry = p0 + side * slip
        fill_mode = 'IMMEDIATE_IMPROVED'
    else:
        w_ent = px[ie:iend]
        if side > 0:
            hits = np.flatnonzero(w_ent <= entry_hi - thr)
            lim_px = float(entry_hi)
        else:
            hits = np.flatnonzero(w_ent >= entry_lo + thr)
            lim_px = float(entry_lo)
        if len(hits) == 0:
            return _unfilled()
        i_fill = ie + int(hits[0])
        entry = lim_px
        fill_mode = 'LIMIT'

    w = px[i_fill + 1:iend]
    if side > 0:
        s_hit = np.flatnonzero(w <= stop)
        t_hit = np.flatnonzero(w >= t1 + thr)
    else:
        s_hit = np.flatnonzero(w >= stop)
        t_hit = np.flatnonzero(w <= t1 - thr)

    fs = int(s_hit[0]) if len(s_hit) else None
    ft = int(t_hit[0]) if len(t_hit) else None

    if fs is not None and (ft is None or fs <= ft):
        j = i_fill + 1 + fs
        exit_px = float(px[j]) - side * slip
        outcome = 'STOP_HIT'
    elif ft is not None:
        j = i_fill + 1 + ft
        exit_px = float(t1)
        outcome = 'TARGET_HIT'
    else:
        j = min(iend, len(px) - 1)
        exit_px = float(px[j]) - side * slip
        outcome = 'TIME_EXPIRED'

    dol = float(dollars(side, entry, exit_px))
    path = px[i_fill:j + 1]
    fav = side * (path - entry)
    mfe_pts = max(0.0, float(fav.max()))
    mae_pts = max(0.0, float(-fav.min()))

    return dict(
        filled=True, fill_mode=fill_mode, outcome=outcome,
        entry=float(entry), exit=float(exit_px), dollars=dol,
        t_entry=float(sec[i_fill]), t_exit=float(sec[j]),
        mae_pts=mae_pts, mfe_pts=mfe_pts,
    )


def simulate_timed_fire(sec, px, t_dec, t_close, side, entry_lo, entry_hi, stop, band, rth=True):
    """Simulate a target-less timed-exit setup fire (stop + time exit at t_close)."""
    t_end = float(t_close)
    t_ent = float(t_dec) + band.delay_s
    if t_ent >= t_end:
        return _unfilled()

    ie = int(np.searchsorted(sec, t_ent, side='left'))
    if ie >= len(sec) or sec[ie] >= t_end:
        return _unfilled()

    iend = int(np.searchsorted(sec, t_end, side='left'))
    p0 = float(px[ie])
    slip = band.slip(rth)
    thr = band.through_ticks * TICK

    if entry_lo <= p0 <= entry_hi:
        i_fill = ie
        entry = p0 + side * slip
        fill_mode = 'IMMEDIATE'
    elif (side > 0 and p0 < entry_lo) or (side < 0 and p0 > entry_hi):
        i_fill = ie
        entry = p0 + side * slip
        fill_mode = 'IMMEDIATE_IMPROVED'
    else:
        w_ent = px[ie:iend]
        if side > 0:
            hits = np.flatnonzero(w_ent <= entry_hi - thr)
            lim_px = float(entry_hi)
        else:
            hits = np.flatnonzero(w_ent >= entry_lo + thr)
            lim_px = float(entry_lo)
        if len(hits) == 0:
            return _unfilled()
        i_fill = ie + int(hits[0])
        entry = lim_px
        fill_mode = 'LIMIT'

    w = px[i_fill + 1:iend]
    s_hit = np.flatnonzero(w <= stop) if side > 0 else np.flatnonzero(w >= stop)

    if len(s_hit):
        j = i_fill + 1 + int(s_hit[0])
        exit_px = float(px[j]) - side * slip
        outcome = 'STOP_HIT'
    else:
        j = min(iend, len(px) - 1)
        exit_px = float(px[j]) - side * slip
        outcome = 'TIME_EXPIRED'

    dol = float(dollars(side, entry, exit_px))
    path = px[i_fill:j + 1]
    fav = side * (path - entry)
    mfe_pts = max(0.0, float(fav.max()))
    mae_pts = max(0.0, float(-fav.min()))

    return dict(
        filled=True, fill_mode=fill_mode, outcome=outcome,
        entry=float(entry), exit=float(exit_px), dollars=dol,
        t_entry=float(sec[i_fill]), t_exit=float(sec[j]),
        mae_pts=mae_pts, mfe_pts=mfe_pts,
    )


def volbar_end_sec(sec, size, t_dec, t_close, vol_per_bar=500, hold_bars=30):
    """Return timestamp (sec) when hold_bars * vol_per_bar cumulative volume completes after t_dec, clamped to t_close."""
    i0 = int(np.searchsorted(sec, float(t_dec), side='right'))
    iend = int(np.searchsorted(sec, float(t_close), side='left'))
    if i0 >= iend:
        return float(t_close)
    cum = np.cumsum(size[i0:iend])
    hits = np.flatnonzero(cum >= hold_bars * vol_per_bar)
    if len(hits) == 0:
        return float(t_close)
    return min(float(t_close), float(sec[i0 + int(hits[0])]))


def simulate_volbar_timed_fire(sec, px, size, t_dec, t_close, side, entry_lo, entry_hi, stop, band, vol_per_bar=500, hold_bars=30, rth=True):
    """Simulate a volume-bar timed-exit setup (e.g. VACUUM_EXP_ 30 x 500V bars) with stop + clamped hard flat."""
    t_end = volbar_end_sec(sec, size, t_dec, t_close, vol_per_bar=vol_per_bar, hold_bars=hold_bars)
    return simulate_timed_fire(sec, px, t_dec, t_end, side, entry_lo, entry_hi, stop, band, rth=rth)
