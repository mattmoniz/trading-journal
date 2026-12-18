"""9-Year Multi-Instrument "Shoot Yourself Down" Gauntlet Engine.

Runs any OHLC/level/session setup across ~9 years of EXPLORE 1-minute data (2016-09-09..2025-05-16;
NEVER SEALED, NEVER VAULT), with selectable bar timeframe (1m/5m/15m/1h), vol-scaled (ADR20) or fixed
stops/targets, breakeven (cv-030 gap-safe), realistic costs + high-vol extra slippage, and an automatic
8-gate statistical gauntlet including 200x exact-geometry randomized-direction placebo (cv-029).
"""
import math
import os
import sys
import time

import numba as nb
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (os.path.join(ROOT, 'scripts', 'quant'), HERE):
    if p not in sys.path:
        sys.path.insert(0, p)

import explore_stats as S  # noqa: E402
import gauntlet_levels as GL  # noqa: E402

DOW_ORDER = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri']
THIRD_ORDER = ['Low third', 'Middle third', 'High third']

SETUPS = [
    {'id': 'PD_VAH', 'label': 'Prior Day VAH', 'group': 'Prior Day Levels', 'kind': 'level', 'rth_min': 575, 'globex_ok': True, 'side': 'high'},
    {'id': 'PD_VAL', 'label': 'Prior Day VAL', 'group': 'Prior Day Levels', 'kind': 'level', 'rth_min': 575, 'globex_ok': True, 'side': 'low'},
    {'id': 'PD_POC', 'label': 'Prior Day POC', 'group': 'Prior Day Levels', 'kind': 'level', 'rth_min': 575, 'globex_ok': True, 'side': 'mid'},
    {'id': 'PD_HIGH', 'label': 'Prior Day High', 'group': 'Prior Day Levels', 'kind': 'level', 'rth_min': 575, 'globex_ok': True, 'side': 'high'},
    {'id': 'PD_LOW', 'label': 'Prior Day Low', 'group': 'Prior Day Levels', 'kind': 'level', 'rth_min': 575, 'globex_ok': True, 'side': 'low'},
    {'id': 'ON_HIGH', 'label': 'Overnight High', 'group': 'Overnight Levels', 'kind': 'level', 'rth_min': 575, 'globex_ok': False, 'side': 'high'},
    {'id': 'ON_LOW', 'label': 'Overnight Low', 'group': 'Overnight Levels', 'kind': 'level', 'rth_min': 575, 'globex_ok': False, 'side': 'low'},
    {'id': 'OR5_HIGH', 'label': 'OR5 High (9:30–9:35)', 'group': 'Opening Range', 'kind': 'level', 'rth_min': 575, 'globex_ok': False, 'side': 'high'},
    {'id': 'OR5_LOW', 'label': 'OR5 Low (9:30–9:35)', 'group': 'Opening Range', 'kind': 'level', 'rth_min': 575, 'globex_ok': False, 'side': 'low'},
    {'id': 'OR5_MID', 'label': 'OR5 Midpoint', 'group': 'Opening Range', 'kind': 'level', 'rth_min': 575, 'globex_ok': False, 'side': 'mid'},
    {'id': 'IB_HIGH', 'label': 'IB High (9:30–10:30)', 'group': 'Initial Balance', 'kind': 'level', 'rth_min': 630, 'globex_ok': False, 'side': 'high'},
    {'id': 'IB_LOW', 'label': 'IB Low (9:30–10:30)', 'group': 'Initial Balance', 'kind': 'level', 'rth_min': 630, 'globex_ok': False, 'side': 'low'},
    {'id': 'IB_MID', 'label': 'IB Midpoint', 'group': 'Initial Balance', 'kind': 'level', 'rth_min': 630, 'globex_ok': False, 'side': 'mid'},
    {'id': 'RTH_VWAP', 'label': 'Intraday RTH VWAP', 'group': 'Intraday Dynamic', 'kind': 'vwap', 'rth_min': 585, 'globex_ok': False, 'side': 'mid'},
    {'id': 'GAP_FADE', 'label': 'Overnight Gap Fade (9:35)', 'group': 'Session Events', 'kind': 'event', 'rth_min': 575, 'globex_ok': False, 'side': 'both'},
    {'id': 'GAP_GO', 'label': 'Overnight Gap Go (9:35)', 'group': 'Session Events', 'kind': 'event', 'rth_min': 575, 'globex_ok': False, 'side': 'both'},
    {'id': 'OPEN_DRIVE_15M', 'label': '15m Opening Drive (9:45)', 'group': 'Session Events', 'kind': 'event', 'rth_min': 585, 'globex_ok': False, 'side': 'both'},
    {'id': 'SESSION_HOLD', 'label': 'Timed Session Entry', 'group': 'Session Events', 'kind': 'timed', 'rth_min': 570, 'globex_ok': True, 'side': 'both'},
]
SETUP_MAP = {s['id']: s for s in SETUPS}


@nb.njit(cache=True)
def _walk_exit(open_, high, low, close, et_min, start_k, end_k, entry_px, side,
               stop_dist, tgt_dist, be_dist, hold_bars, cutoff_min):
    """Conservative 1m exit walk from start_k..end_k-1. Stop checked before target; BE gap-safe (cv-030)."""
    stop_px = entry_px - side * stop_dist
    tgt_px = entry_px + side * tgt_dist
    be_armed = False
    mfe = 0.0
    mae = 0.0
    last_k = min(end_k, start_k + hold_bars)
    if start_k >= end_k:
        return 0.0, 0, 0.0, 0.0  # pts, outcome (1=T, -1=S, 0=TIME), mfe, mae

    for k in range(start_k, last_k):
        m = et_min[k]
        # Never hold past session cutoff (15:59 RTH or 09:29 Globex)
        if cutoff_min == 959 and m >= 959:
            pts = side * (open_[k] - entry_px)
            return pts, 0, mfe, mae
        if cutoff_min == 569 and (569 <= m < 1080):
            pts = side * (open_[k] - entry_px)
            return pts, 0, mfe, mae

        o, h, l, c = open_[k], high[k], low[k], close[k]
        eff_stop = entry_px if be_armed else stop_px

        # Gap-through stop fills at bar open (cv-030)
        if side == 1 and o <= eff_stop:
            pts = o - entry_px
            if -pts > mae:
                mae = -pts
            return pts, -1, mfe, mae
        if side == -1 and o >= eff_stop:
            pts = entry_px - o
            if -pts > mae:
                mae = -pts
            return pts, -1, mfe, mae

        # Update excursions
        fav = (h - entry_px) if side == 1 else (entry_px - l)
        adv = (entry_px - l) if side == 1 else (h - entry_px)
        if fav > mfe:
            mfe = fav
        if adv > mae:
            mae = adv

        # Conservative: stop hit checked before target hit on same 1m bar
        if side == 1 and l <= eff_stop:
            return eff_stop - entry_px, -1, mfe, mae
        if side == -1 and h >= eff_stop:
            return entry_px - eff_stop, -1, mfe, mae

        if side == 1 and h >= tgt_px:
            return tgt_px - entry_px, 1, mfe, mae
        if side == -1 and l <= tgt_px:
            return entry_px - tgt_px, 1, mfe, mae

        # Arm breakeven for NEXT bar (cv-030)
        if be_dist > 0.0 and not be_armed and fav >= be_dist:
            be_armed = True

    ex_k = last_k - 1
    pts = side * (close[ex_k] - entry_px)
    return pts, 0, mfe, mae


@nb.njit(cache=True)
def _simulate_all_days(
    open_, high, low, close, vol, et_min,
    day_start, day_end, day_valid, day_level, day_rth_open, day_pd_close, day_adr,
    setup_kind,   # 0=level, 1=vwap, 2=gap_fade, 3=gap_go, 4=open_drive, 5=timed
    play_mode,    # 0=fade, 1=breakout
    dir_filter,   # 0=both, 1=long, -1=short
    sess_mode,    # 0=RTH, 1=GLOBEX, 2=BOTH
    entry_mode,   # 0=touch, 1=tf_close
    tf_min,       # 1, 5, 15, 60
    t_from, t_to, # ET minutes window
    rth_earliest, # earliest ET minute level is valid
    stop_val, tgt_val, size_is_adr, be_frac, hold_bars, max_fires_day,
):
    """Run causal 9-year bar simulation. Returns parallel trade arrays + BOTH long & short outcomes for placebo."""
    n_days = len(day_start)
    cap = n_days * max_fires_day + 16
    out_day = np.empty(cap, np.int32)
    out_min = np.empty(cap, np.int16)
    out_sess = np.empty(cap, np.int8)   # 0=RTH, 1=GLOBEX
    out_side = np.empty(cap, np.int8)
    out_entry = np.empty(cap, np.float64)
    out_pts = np.empty(cap, np.float64)
    out_pts_l = np.empty(cap, np.float64)
    out_pts_s = np.empty(cap, np.float64)
    out_res = np.empty(cap, np.int8)
    out_mfe = np.empty(cap, np.float64)
    out_mae = np.empty(cap, np.float64)
    cnt = 0

    for d in range(n_days):
        if not day_valid[d]:
            continue
        adr = day_adr[d]
        if np.isnan(adr) or adr <= 0.0:
            continue
        s0, s1 = day_start[d], day_end[d]
        if s0 < 0 or s1 <= s0 + 5:
            continue

        stop_d = stop_val * adr if size_is_adr else stop_val
        tgt_d = tgt_val * adr if size_is_adr else tgt_val
        be_d = be_frac * tgt_d if be_frac > 0.0 else 0.0
        if stop_d <= 0.0 or tgt_d <= 0.0:
            continue

        fires_today = 0

        # Event setups (once per day)
        if setup_kind in (2, 3, 4, 5):
            target_m = rth_earliest
            if setup_kind == 5:
                target_m = t_from if t_from >= 0 else (1080 if sess_mode == 1 else 600)
            entry_k = -1
            for k in range(s0, s1):
                if et_min[k] == target_m:
                    entry_k = k
                    break
            if entry_k < 0 or entry_k + 1 >= s1:
                continue
            em = et_min[entry_k]
            is_gbx = (em >= 1080 or em < 570)
            if sess_mode == 0 and is_gbx:
                continue
            if sess_mode == 1 and not is_gbx:
                continue

            side = 0
            if setup_kind == 2 or setup_kind == 3:
                ro = day_rth_open[d]
                pc = day_pd_close[d]
                if np.isnan(ro) or np.isnan(pc):
                    continue
                gap = ro - pc
                if abs(gap) < 0.12 * adr:
                    continue
                gap_dir = 1 if gap > 0 else -1
                side = -gap_dir if setup_kind == 2 else gap_dir
            elif setup_kind == 4:
                ro = day_rth_open[d]
                if np.isnan(ro):
                    continue
                mv = open_[entry_k] - ro
                if abs(mv) < 0.08 * adr:
                    continue
                side = 1 if mv > 0 else -1
            else:
                side = 1 if dir_filter >= 0 else -1

            if dir_filter != 0 and side != dir_filter:
                continue
            epx = open_[entry_k]
            cutoff = 569 if is_gbx else 959
            pts_l, res_l, mfe_l, mae_l = _walk_exit(open_, high, low, close, et_min, entry_k, s1, epx, 1, stop_d, tgt_d, be_d, hold_bars, cutoff)
            pts_s, res_s, mfe_s, mae_s = _walk_exit(open_, high, low, close, et_min, entry_k, s1, epx, -1, stop_d, tgt_d, be_d, hold_bars, cutoff)
            out_day[cnt] = d
            out_min[cnt] = em
            out_sess[cnt] = 1 if is_gbx else 0
            out_side[cnt] = side
            out_entry[cnt] = epx
            out_pts_l[cnt] = pts_l
            out_pts_s[cnt] = pts_s
            if side == 1:
                out_pts[cnt] = pts_l; out_res[cnt] = res_l; out_mfe[cnt] = mfe_l; out_mae[cnt] = mae_l
            else:
                out_pts[cnt] = pts_s; out_res[cnt] = res_s; out_mfe[cnt] = mfe_s; out_mae[cnt] = mae_s
            cnt += 1
            continue

        # Level & VWAP setups: iterate in tf_min buckets within the day
        lvl_static = day_level[d]
        if setup_kind == 0 and np.isnan(lvl_static):
            continue

        cum_pv = 0.0
        cum_v = 0.0
        prev_close = np.nan
        cooldown_until = s0
        k = s0
        while k < s1 and fires_today < max_fires_day:
            # Update causal RTH VWAP incrementally through this tf bar
            b_start = k
            b_m0 = et_min[k]
            bucket_id = b_m0 // tf_min
            bo = open_[k]
            bh = high[k]
            bl = low[k]
            bc = close[k]
            while k < s1 and (et_min[k] // tf_min) == bucket_id and ((et_min[k] >= 1080) == (b_m0 >= 1080)):
                if high[k] > bh:
                    bh = high[k]
                if low[k] < bl:
                    bl = low[k]
                bc = close[k]
                if 570 <= et_min[k] < 960:
                    vk = float(vol[k]) if vol[k] > 0 else 1.0
                    cum_pv += ((high[k] + low[k] + close[k]) / 3.0) * vk
                    cum_v += vk
                k += 1
            b_end = k  # next 1m bar after this tf bar

            lvl = lvl_static
            if setup_kind == 1:
                if cum_v <= 0.0:
                    prev_close = bc
                    continue
                lvl = cum_pv / cum_v

            if b_start < cooldown_until or np.isnan(prev_close):
                prev_close = bc
                continue

            is_gbx = (b_m0 >= 1080 or b_m0 < 570)
            if sess_mode == 0 and is_gbx:
                prev_close = bc
                continue
            if sess_mode == 1 and not is_gbx:
                prev_close = bc
                continue
            if not is_gbx and (b_m0 < rth_earliest or b_m0 >= 945):
                prev_close = bc
                continue
            if is_gbx and (b_m0 >= 555 and b_m0 < 1080):
                prev_close = bc
                continue

            # Time-of-day filter
            if t_from >= 0 and t_to >= 0 and t_from != t_to:
                if t_from < t_to:
                    if not (t_from <= b_m0 < t_to):
                        prev_close = bc
                        continue
                else:
                    if not (b_m0 >= t_from or b_m0 < t_to):
                        prev_close = bc
                        continue

            # Check causal approach & trigger
            touched = (bl <= lvl <= bh)
            if not touched:
                prev_close = bc
                continue

            # Approach side: prev_close > lvl means approaching from ABOVE (fade = LONG, breakout = SHORT)
            approached_above = prev_close > lvl
            side = (1 if approached_above else -1) if play_mode == 0 else (-1 if approached_above else 1)

            if entry_mode == 1:
                # Bar close confirm/reject on chosen tf_min bar
                if play_mode == 0:
                    if approached_above and bc < lvl:
                        prev_close = bc; continue
                    if (not approached_above) and bc > lvl:
                        prev_close = bc; continue
                else:
                    if approached_above and bc > lvl:
                        prev_close = bc; continue
                    if (not approached_above) and bc < lvl:
                        prev_close = bc; continue
                epx = bc
            else:
                epx = lvl

            prev_close = bc
            if dir_filter != 0 and side != dir_filter:
                continue
            if b_end >= s1:
                continue

            cutoff = 569 if is_gbx else 959
            pts_l, res_l, mfe_l, mae_l = _walk_exit(open_, high, low, close, et_min, b_end, s1, epx, 1, stop_d, tgt_d, be_d, hold_bars, cutoff)
            pts_s, res_s, mfe_s, mae_s = _walk_exit(open_, high, low, close, et_min, b_end, s1, epx, -1, stop_d, tgt_d, be_d, hold_bars, cutoff)

            if cnt >= cap:
                break
            out_day[cnt] = d
            out_min[cnt] = b_m0
            out_sess[cnt] = 1 if is_gbx else 0
            out_side[cnt] = side
            out_entry[cnt] = epx
            out_pts_l[cnt] = pts_l
            out_pts_s[cnt] = pts_s
            if side == 1:
                out_pts[cnt] = pts_l; out_res[cnt] = res_l; out_mfe[cnt] = mfe_l; out_mae[cnt] = mae_l
            else:
                out_pts[cnt] = pts_s; out_res[cnt] = res_s; out_mfe[cnt] = mfe_s; out_mae[cnt] = mae_s
            cnt += 1
            fires_today += 1
            cooldown_until = b_end + min(hold_bars, 30)

    return (
        out_day[:cnt], out_min[:cnt], out_sess[:cnt], out_side[:cnt], out_entry[:cnt],
        out_pts[:cnt], out_pts_l[:cnt], out_pts_s[:cnt], out_res[:cnt], out_mfe[:cnt], out_mae[:cnt],
    )


def get_meta(root='NQ'):
    data = GL.load_root(root)
    def _rng(arr):
        v = arr[np.isfinite(arr)]
        if not len(v):
            return None
        return {'min': round(float(v.min()), 2), 'p50': round(float(np.median(v)), 2), 'max': round(float(v.max()), 2)}
    return {
        'root': data['root'],
        'roots': [GL.load_instrument_spec(r) for r in GL.SUPPORTED_ROOTS],
        'spec': data['spec'],
        'date_min': str(data['date_strs'][0]),
        'date_max': str(data['date_strs'][-1]),
        'n_days': int(data['n_days']),
        'setups': SETUPS,
        'ranges': {
            'vix_level': _rng(data['vix_level']),
            'vix1d_vix': _rng(data['vix1d_vix']),
            'pdr_ratio': _rng(data['pdr_ratio']),
            'adr20': _rng(data['adr20']),
        },
        'dows': DOW_ORDER,
        'thirds': THIRD_ORDER,
    }


def _parse_hhmm(s):
    if not s or ':' not in s:
        return -1
    try:
        h, m = s.split(':', 1)
        return int(h) * 60 + int(m)
    except ValueError:
        return -1


def run_gauntlet(q):
    t0 = time.time()
    get1 = lambda k, d='': (q.get(k, [d])[0] or d).strip()
    get_f = lambda k, d=None: (float(get1(k)) if get1(k) != '' else d)
    get_i = lambda k, d=None: (int(float(get1(k))) if get1(k) != '' else d)
    get_list = lambda k: [x.strip() for x in get1(k).replace('|', ',').split(',') if x.strip()]

    root = get1('root', 'NQ').upper()
    setup_id = get1('setup', 'PD_VAH').upper()
    if setup_id not in SETUP_MAP:
        raise ValueError(f'unknown setup {setup_id}')
    scfg = SETUP_MAP[setup_id]
    data = GL.load_root(root)
    spec = data['spec']

    play = get1('play', 'fade').lower()
    play_mode = 1 if play == 'breakout' else 0
    direction = get1('direction', 'ALL').upper()
    dir_filter = 1 if direction == 'LONG' else (-1 if direction == 'SHORT' else 0)
    session = get1('session', 'RTH').upper()
    sess_mode = 0 if session == 'RTH' else (1 if session == 'GLOBEX' else 2)
    if not scfg['globex_ok']:
        sess_mode = 0
        session = 'RTH'
    entry_mode = 1 if get1('entry_mode', 'touch').lower() == 'close' else 0
    tf_min = get_i('tf_min', 5)
    if tf_min not in (1, 5, 15, 60):
        tf_min = 5
    size_unit = get1('size_unit', 'adr').lower()
    size_is_adr = (size_unit == 'adr')
    stop_val = max(0.02, get_f('stop_val', 0.15 if size_is_adr else 25.0))
    tgt_val = max(0.02, get_f('tgt_val', 0.25 if size_is_adr else 40.0))
    be_frac = max(0.0, min(0.95, get_f('be_frac', 0.0)))
    hold_bars = max(5, min(600, get_i('hold_min', 120)))
    max_fires_day = max(1, min(5, get_i('max_fires_day', 1)))

    # Costs & volatility stress
    fee_rt = get_f('fee_rt', spec['lucid_fee_rt'])
    slip_ticks = max(0.0, get_f('slip_ticks', 1.0))
    hv_slip_ticks = max(0.0, get_f('hv_slip_ticks', 0.0))

    # Day-level causal filters (date, DOW, VIX, VIX1D/VIX, PDR, ADR, 4H VA, skip roll days)
    n_days = data['n_days']
    day_valid = ~data['day_roll']
    date_from = get1('date_from', GL.EXPLORE_MIN)
    date_to = min(get1('date_to', GL.EXPLORE_MAX) or GL.EXPLORE_MAX, GL.EXPLORE_MAX)
    day_valid &= (data['date_strs'] >= date_from) & (data['date_strs'] <= date_to)

    dows = get_list('dows')
    if dows and len(dows) < 5:
        day_valid &= np.isin(data['dows'], dows)

    for p_bkt, arr_bkt in (
        ('vix_buckets', data['vix_level_b']),
        ('vix1d_buckets', data['vix1d_vix_b']),
        ('pdr_buckets', data['pdr_b']),
        ('adr_buckets', data['adr20_b']),
        ('va_mig', data['va4h_migration']),
        ('va_acc', data['va4h_acceptance']),
    ):
        sel = get_list(p_bkt)
        if sel:
            day_valid &= np.isin(arr_bkt, sel)

    for pmin, pmax, arr in (
        ('vix_min', 'vix_max', data['vix_level']),
        ('adr_min', 'adr_max', data['adr20']),
    ):
        lo, hi = get_f(pmin), get_f(pmax)
        if lo is not None:
            day_valid &= np.isfinite(arr) & (arr >= lo)
        if hi is not None:
            day_valid &= np.isfinite(arr) & (arr <= hi)

    kind_map = {'level': 0, 'vwap': 1, 'event': 2, 'timed': 5}
    sk = kind_map[scfg['kind']]
    if setup_id == 'GAP_GO':
        sk = 3
    elif setup_id == 'OPEN_DRIVE_15M':
        sk = 4

    day_level = data['levels'].get(setup_id, np.full(n_days, np.nan))
    t_from = _parse_hhmm(get1('time_from'))
    t_to = _parse_hhmm(get1('time_to'))

    (
        t_day, t_min, t_sess, t_side, t_entry,
        t_pts, t_pts_l, t_pts_s, t_res, t_mfe, t_mae,
    ) = _simulate_all_days(
        data['open'], data['high'], data['low'], data['close'], data['vol'], data['et_min'],
        data['day_start'], data['day_end'], day_valid, day_level,
        data['levels']['RTH_OPEN'], data['levels']['PD_CLOSE'], data['adr20'],
        sk, play_mode, dir_filter, sess_mode, entry_mode, tf_min,
        t_from, t_to, scfg['rth_min'],
        stop_val, tgt_val, size_is_adr, be_frac, hold_bars, max_fires_day,
    )

    n = int(len(t_day))
    upp = spec['usd_per_point']
    tick_pts = spec['tick']
    cost_base_pts = (fee_rt / upp) + 2.0 * slip_ticks * tick_pts
    hv_day = (data['vix_level_b'] == 'High third') | (data['adr20_b'] == 'High third')
    t_hv = hv_day[t_day] if n else np.array([], bool)
    cost_pts = cost_base_pts + np.where(t_hv, 2.0 * hv_slip_ticks * tick_pts, 0.0)
    stress_cost_pts = cost_pts + 2.0 * tick_pts  # +1 tick/side extra slippage stress check

    t_adr = data['adr20'][t_day] if n else np.array([], float)
    net_pts = t_pts - cost_pts
    net_r = net_pts / t_adr if n else np.array([], float)
    net_usd = net_pts * upp
    stress_r = (t_pts - stress_cost_pts) / t_adr if n else np.array([], float)

    # Exact-geometry 200x randomized-direction placebo (cv-029), day-clustered signs
    pl_l_r = (t_pts_l - cost_pts) / t_adr if n else np.array([], float)
    pl_s_r = (t_pts_s - cost_pts) / t_adr if n else np.array([], float)
    n_pl = 200
    pl_means = np.zeros(n_pl)
    pl_curves_yr = {}
    if n >= 5:
        rng = np.random.default_rng(17)
        uniq_d, inv_d = np.unique(t_day, return_inverse=True)
        day_signs = rng.integers(0, 2, size=(n_pl, len(uniq_d)))  # 1=long, 0=short per day
        tr_signs = day_signs[:, inv_d]
        pl_mat = np.where(tr_signs == 1, pl_l_r[None, :], pl_s_r[None, :])
        pl_means = pl_mat.mean(axis=1)
        pl_median_r = float(np.median(pl_means))
        pl_p10_r = float(np.quantile(pl_means, 0.10))
        pl_p90_r = float(np.quantile(pl_means, 0.90))
        obs_r = float(net_r.mean())
        pl_p = float((1 + np.sum(pl_means >= obs_r)) / (n_pl + 1))
        # Year-by-year placebo median
        t_yrs = data['years'][t_day]
        for yr in sorted(set(t_yrs.tolist())):
            ym = (t_yrs == yr)
            pl_curves_yr[int(yr)] = round(float(np.median(pl_mat[:, ym].mean(axis=1))), 4)
    else:
        pl_median_r = pl_p10_r = pl_p90_r = pl_p = None

    # Day-blocked bootstrap 90% CI on R/trade (hr-038)
    boot = {'ci90_lo': None, 'ci90_hi': None, 'p_value': None}
    if n >= 10:
        df_b = pd.DataFrame({'d': t_day, 'r': net_r})
        gb = df_b.groupby('d', sort=True)
        d_sum = gb['r'].sum().to_numpy(float)
        d_cnt = gb['r'].size().to_numpy(float)
        nd = len(d_sum)
        if nd >= 5:
            rng = np.random.default_rng(42)
            idx = rng.integers(0, nd, size=(400, nd))
            b_means = d_sum[idx].sum(axis=1) / np.maximum(d_cnt[idx].sum(axis=1), 1.0)
            lo, hi = np.quantile(b_means, [0.05, 0.95])
            obs = float(net_r.mean())
            pv = float((1 + np.sum(b_means <= 0 if obs >= 0 else b_means >= 0)) / 401.0) * 2.0
            boot = {'ci90_lo': round(float(lo), 4), 'ci90_hi': round(float(hi), 4), 'p_value': round(min(1.0, pv), 4)}

    # Core summary metrics
    t_dates = data['date_strs'][t_day] if n else np.array([], str)
    t_years = data['years'][t_day] if n else np.array([], int)
    t_dows = data['dows'][t_day] if n else np.array([], str)
    wins = int((net_pts > 0).sum()) if n else 0
    gw = float(net_usd[net_usd > 0].sum()) if wins else 0.0
    gl = float(abs(net_usd[net_usd < 0].sum())) if (n and (net_usd < 0).any()) else 0.0
    pf = round(gw / gl, 2) if gl > 0 else (99.0 if gw > 0 else None)

    cum_r = np.cumsum(net_r) if n else np.array([])
    cum_usd = np.cumsum(net_usd) if n else np.array([])
    dd_r = float(np.max(np.maximum(0.0, np.maximum.accumulate(np.insert(cum_r, 0, 0.0))[1:] - cum_r))) if n else 0.0
    dd_usd = float(np.max(np.maximum(0.0, np.maximum.accumulate(np.insert(cum_usd, 0, 0.0))[1:] - cum_usd))) if n else 0.0

    # Daily aggregation for Sharpe, jackknife (ex top 5 days), and monthly equity curve
    daily_r = pd.Series(net_r).groupby(t_dates, sort=True).sum() if n else pd.Series(dtype=float)
    daily_usd = pd.Series(net_usd).groupby(t_dates, sort=True).sum() if n else pd.Series(dtype=float)
    d_sd = float(daily_r.std(ddof=1)) if len(daily_r) > 1 else 0.0
    sharpe = round(float(daily_r.mean() / d_sd * math.sqrt(252.0)), 2) if d_sd > 1e-9 else None
    top5_r = float(daily_r.nlargest(5).sum()) if len(daily_r) >= 5 else (float(daily_r.sum()) if len(daily_r) else 0.0)
    ex_top5_r = float(net_r.sum() - top5_r) if n else 0.0

    # Year-by-year + 1st/2nd half stability
    by_year = []
    if n:
        for yr in sorted(set(t_years.tolist())):
            ym = (t_years == yr)
            yn = int(ym.sum())
            yr_r = float(net_r[ym].mean())
            yr_sum_r = float(net_r[ym].sum())
            yr_usd = float(net_usd[ym].sum())
            yr_wr = round(100.0 * float((net_pts[ym] > 0).sum()) / yn, 1)
            by_year.append({
                'label': str(yr), 'n': yn, 'mean_r': round(yr_r, 4), 'sum_r': round(yr_sum_r, 2),
                'net_usd': round(yr_usd, 0), 'wr': yr_wr, 'placebo_r': pl_curves_yr.get(int(yr), 0.0),
            })
    yrs_pos = sum(1 for y in by_year if y['sum_r'] > 0)
    yrs_n = len(by_year)
    mid_yr = 2021
    h1_r = float(net_r[t_years < mid_yr].mean()) if (n and (t_years < mid_yr).any()) else None
    h2_r = float(net_r[t_years >= mid_yr].mean()) if (n and (t_years >= mid_yr).any()) else None

    # Monthly equity curve (clean ~100 points over 9 years!)
    curve = []
    if n:
        months = np.array([d[:7] for d in t_dates])
        m_df = pd.DataFrame({'m': months, 'r': net_r, 'u': net_usd, 'pl': 0.5 * (pl_l_r + pl_s_r)})
        cr, cu, cpl, pr, pu = 0.0, 0.0, 0.0, 0.0, 0.0
        for m, g in m_df.groupby('m', sort=True):
            mr, mu, mpl = float(g['r'].sum()), float(g['u'].sum()), float(g['pl'].sum())
            cr += mr; cu += mu; cpl += mpl
            pr = max(pr, cr); pu = max(pu, cu)
            curve.append({
                'month': m, 'n': int(len(g)),
                'cum_r': round(cr, 3), 'pl_cum_r': round(cpl, 3), 'dd_r': round(-(pr - cr), 3),
                'cum_usd': round(cu, 0), 'dd_usd': round(-(pu - cu), 0), 'month_r': round(mr, 3), 'month_usd': round(mu, 0),
            })

    # 8-Gate "Shoot It Down" Scorecard
    mean_r = float(net_r.mean()) if n else 0.0
    stress_mean_r = float(stress_r.mean()) if n else 0.0
    gates = [
        {'id': 'net', 'label': 'Positive After Costs',
         'status': 'PASS' if (n > 0 and mean_r > 0 and float(net_usd.sum()) > 0) else 'FAIL',
         'detail': f'{mean_r:+.4f} R/trade (${float(net_usd.sum()):+,.0f} total net)'},
        {'id': 'placebo', 'label': 'Beats Random-Direction Placebo (200×)',
         'status': 'FAIL' if (pl_p is None or pl_p > 0.10 or (mean_r - (pl_median_r or 0)) <= 0) else ('PASS' if pl_p <= 0.05 else 'WARN'),
         'detail': f'edge {(mean_r - (pl_median_r or 0)):+.4f} R vs coin-flip (p={pl_p:.3f})' if pl_p is not None else 'too few trades'},
        {'id': 'boot', 'label': 'Day-Blocked 90% CI > 0',
         'status': 'PASS' if (boot['ci90_lo'] is not None and boot['ci90_lo'] > 0) else ('WARN' if (boot['ci90_lo'] is not None and mean_r > 0 and (boot['p_value'] or 1) <= 0.15) else 'FAIL'),
         'detail': f"[{boot['ci90_lo']:+.4f}, {boot['ci90_hi']:+.4f}] R (p={boot['p_value']})" if boot['ci90_lo'] is not None else 'too few days'},
        {'id': 'years', 'label': 'Year-by-Year Consistency (≥60%)',
         'status': 'PASS' if (yrs_n >= 4 and yrs_pos / yrs_n >= 0.60) else ('WARN' if (yrs_n >= 2 and yrs_pos / yrs_n >= 0.50) else 'FAIL'),
         'detail': f'{yrs_pos} / {yrs_n} years positive'},
        {'id': 'halves', 'label': '1st Half (16–20) & 2nd Half (21–25) Agree',
         'status': 'PASS' if (h1_r is not None and h2_r is not None and h1_r > 0 and h2_r > 0) else 'FAIL',
         'detail': f'1st {h1_r:+.4f} R · 2nd {h2_r:+.4f} R' if (h1_r is not None and h2_r is not None) else 'missing one half'},
        {'id': 'jackknife', 'label': 'Survives Dropping Top 5 Best Days',
         'status': 'PASS' if (n > 0 and ex_top5_r > 0) else 'FAIL',
         'detail': f'{ex_top5_r:+.2f} R remaining without top 5 days'},
        {'id': 'sample', 'label': 'Sample Size (N ≥ 100)',
         'status': 'PASS' if n >= 100 else ('WARN' if n >= 30 else 'FAIL'),
         'detail': f'N = {n:,} trades across {len(daily_r)} days'},
        {'id': 'stress', 'label': '+1 Tick Extra Slippage Stress',
         'status': 'PASS' if (n > 0 and stress_mean_r > 0) else 'FAIL',
         'detail': f'{stress_mean_r:+.4f} R/trade with +1t extra slip/side'},
    ]

    fails = [g for g in gates if g['status'] == 'FAIL']
    hard_fail = any(g['status'] == 'FAIL' for g in gates if g['id'] in ('net', 'placebo', 'jackknife', 'sample'))
    if hard_fail or len(fails) >= 3:
        verdict = 'SHOT DOWN'
        reasons = '; '.join(f"{g['label']} ({g['detail']})" for g in fails[:3])
        why = f'Shot down on {len(fails)}/8 checks: {reasons}.'
    elif len(fails) == 0:
        verdict = 'SURVIVES GAUNTLET'
        why = f'Passes all 8 multi-year checks across {n:,} trades ({yrs_pos}/{yrs_n} yrs positive, placebo p={pl_p:.3f}). Worth sending to Claude for a sealed-year prereg.'
    else:
        verdict = 'FRAGILE — NEEDS WORK'
        reasons = '; '.join(f"{g['label']} ({g['detail']})" for g in fails)
        why = f'Shows raw signal but fails {len(fails)} check(s): {reasons}.'

    # Breakdowns
    def _bd(keys, order=None):
        if not n:
            return []
        df_k = pd.DataFrame({'k': keys, 'r': net_r, 'u': net_usd, 'w': (net_pts > 0).astype(float)})
        rows = []
        for k, g in df_k.groupby('k', sort=True):
            ks = str(k)
            if ks in ('None', 'nan', 'NaN'):
                continue
            rows.append({
                'label': ks, 'n': int(len(g)), 'mean_r': round(float(g['r'].mean()), 4),
                'sum_r': round(float(g['r'].sum()), 2), 'net_usd': round(float(g['u'].sum()), 0),
                'wr': round(100.0 * float(g['w'].mean()), 1),
            })
        if order:
            pos = {k: i for i, k in enumerate(order)}
            rows.sort(key=lambda r: (pos.get(r['label'], 999), r['label']))
        return rows

    hrs = np.array([f'{int(m // 60):02d}:00' for m in t_min]) if n else np.array([], str)
    breakdowns = {
        'by_year': by_year,
        'by_dow': _bd(t_dows, DOW_ORDER),
        'by_hour': _bd(hrs, [f'{h:02d}:00' for h in range(24)]),
        'by_vix': _bd(data['vix_level_b'][t_day] if n else [], THIRD_ORDER),
        'by_pdr': _bd(data['pdr_b'][t_day] if n else [], THIRD_ORDER),
        'by_adr': _bd(data['adr20_b'][t_day] if n else [], THIRD_ORDER),
        'by_va_mig': _bd(data['va4h_migration'][t_day] if n else []),
        'by_side': _bd(np.where(t_side == 1, 'LONG', 'SHORT') if n else [], ['LONG', 'SHORT']),
    }

    # Sample newest 150 trades
    res_lbl = {1: 'TARGET', -1: 'STOP', 0: 'TIME'}
    trades = []
    if n:
        for i in range(n - 1, max(-1, n - 151), -1):
            d_i = int(t_day[i])
            trades.append({
                'date': str(data['date_strs'][d_i]),
                'dow': str(data['dows'][d_i]),
                'time': f'{int(t_min[i] // 60):02d}:{int(t_min[i] % 60):02d}',
                'dir': 'LONG' if t_side[i] == 1 else 'SHORT',
                'entry': round(float(t_entry[i]), 2),
                'outcome': res_lbl.get(int(t_res[i]), 'TIME'),
                'net_pts': round(float(net_pts[i]), 2),
                'net_r': round(float(net_r[i]), 4),
                'net_usd': round(float(net_usd[i]), 2),
                'mfe': round(float(t_mfe[i]), 2),
                'mae': round(float(t_mae[i]), 2),
                'vix': round(float(data['vix_level'][d_i]), 1) if np.isfinite(data['vix_level'][d_i]) else None,
                'adr20': round(float(data['adr20'][d_i]), 0) if np.isfinite(data['adr20'][d_i]) else None,
            })

    return S.nan_none({
        'root': root, 'symbol': spec['symbol'], 'setup': scfg,
        'window': {'from': date_from, 'to': date_to, 'days_eligible': int(day_valid.sum()), 'days_traded': int(len(daily_r))},
        'verdict': verdict, 'why': why, 'gates': gates,
        'summary': {
            'n': n, 'win_rate': round(100.0 * wins / n, 1) if n else None,
            'mean_r': round(mean_r, 4) if n else None,
            'sum_r': round(float(net_r.sum()), 2) if n else 0.0,
            'net_usd': round(float(net_usd.sum()), 0) if n else 0.0,
            'per_trade_usd': round(float(net_usd.mean()), 2) if n else None,
            'profit_factor': pf, 'max_dd_r': round(dd_r, 2), 'max_dd_usd': round(dd_usd, 0),
            'sharpe_ann': sharpe, 'ex_top5_r': round(ex_top5_r, 2),
            'avg_mfe': round(float(t_mfe.mean()), 2) if n else None,
            'avg_mae': round(float(t_mae.mean()), 2) if n else None,
            'boot': boot,
            'placebo': {'n': n_pl, 'median_r': round(pl_median_r, 4) if pl_median_r is not None else None,
                        'p10_r': round(pl_p10_r, 4) if pl_p10_r is not None else None,
                        'p90_r': round(pl_p90_r, 4) if pl_p90_r is not None else None,
                        'p_value': round(pl_p, 4) if pl_p is not None else None,
                        'edge_r': round(mean_r - pl_median_r, 4) if pl_median_r is not None else None},
            'halves': {'h1_r': round(h1_r, 4) if h1_r is not None else None, 'h2_r': round(h2_r, 4) if h2_r is not None else None},
            'years_pos': yrs_pos, 'years_n': yrs_n,
        },
        'curve': curve, 'breakdowns': breakdowns, 'trades': trades,
        'ms': round((time.time() - t0) * 1000.0, 1),
    })
