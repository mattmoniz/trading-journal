"""New input groups for the setup-free direction models (docs/DIRECTION_MODELS_RTH_GLX_PLAN_20261130.md section 3).
OUTCOME-BLIND: reads market data only (msm minute layer, per-minute EWMA sigma, developing_value_log, iv_daily_history).
Keyed by (date, dec_sec) like every msm feature table; dec_sec = seconds since the 18:00 ET open of the session `date`,
the decision is the CLOSE of the triggering minute, so a minute bar (stamped at its START, cv-118) is usable at t iff
bar.sec + 60 <= dec_sec.

  C8 VIX (daily, known before the session opens at 18:00 ET of the prior day): last values with trade_date < date.
  C9 market state: va_ib_regime.compute_causal_va_ib (the ONE implementation, also live) at the decision minute.
  C10 swings: causal zigzag on 1-minute closes, reversal size r x u (u = sigma_t x sqrt(60) x close_t), r in {1.5, 3};
      a swing is CONFIRMED only once price has reversed by the size (lags by construction). One continuous sequence
      (cv-098), reset at a contract change.

Usage: scratch/.venv/bin/python scripts/msm/features_dir.py --session RTH [--tag '' | _sealed | _fwd]
       -> scratch/msm/features/dir_new_{rth|glx}{tag}.parquet
"""
import argparse
import collections
import math
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'fire_sim'))
sys.path.insert(0, os.path.join(HERE, '..', 'ml_meta_labeling'))
import store  # noqa: E402
import va_ib_regime as VA  # noqa: E402
from db import get_connection  # noqa: E402

ROOT = store.ROOT
ERA_TO = {'': '2025-05-16', '_sealed': '2026-06-14', '_fwd': '2026-11-16'}
SIGMA_FILE = {'': 'sigma.parquet', '_sealed': 'sigma_sealed.parquet', '_fwd': 'sigma_fwd.parquet'}
SWING_R = (1.5, 3.0)
VIX_SYMS = ('VIX', 'VIX1D', 'VIX9D', 'VXN', 'VVIX')


# ---------------------------------------------------------------- C8 VIX
def load_vix(max_date):
    c = get_connection()
    try:
        cur = c.cursor()
        cur.execute("""SELECT symbol, trade_date::text, close::float FROM iv_daily_history
                       WHERE symbol = ANY(%s) AND trade_date <= %s AND close IS NOT NULL ORDER BY symbol, trade_date""",
                    (list(VIX_SYMS), max_date))
        rows = cur.fetchall()
    finally:
        c.close()
    out = {}
    for s in VIX_SYMS:
        r = [(d, v) for (sym, d, v) in rows if sym == s]
        out[s] = (np.array([d for d, _ in r]), np.array([v for _, v in r], dtype=float))
    return out


def vix_features(dates, vix):
    """Per session date d: values from the last trade_date strictly before d (VIX closes 16:15 ET, before the 18:00
    open of session d's evening)."""
    rows = {}
    for d in sorted(set(dates)):
        f = {}
        last = {}
        for s in VIX_SYMS:
            ds, vs = vix[s]
            k = int(np.searchsorted(ds, d, side='left')) - 1
            last[s] = (k, vs)
        kv, vv = last['VIX']
        v = vv[kv] if kv >= 0 else np.nan
        get = lambda s: last[s][1][last[s][0]] if last[s][0] >= 0 else np.nan
        f['c8_vix'] = v
        f['c8_vix1d_vix'] = get('VIX1D') / v if v == v and v > 0 else np.nan
        f['c8_vix9d_vix'] = get('VIX9D') / v if v == v and v > 0 else np.nan
        f['c8_vxn_vix'] = get('VXN') / v if v == v and v > 0 else np.nan
        f['c8_vvix'] = get('VVIX')
        f['c8_vix_chg5'] = math.log(v / vv[kv - 5]) if kv >= 5 and vv[kv - 5] > 0 else np.nan
        k1, v1 = last['VIX1D']
        if k1 >= 60:
            w = v1[k1 - 59:k1 + 1]
            sd = float(np.std(w, ddof=1))
            f['c8_vix1d_z60'] = (v1[k1] - float(np.mean(w))) / sd if sd > 0 else np.nan
        else:
            f['c8_vix1d_z60'] = np.nan
        rows[d] = f
    return rows


# ---------------------------------------------------------------- C9 market state
def load_va_map(max_date):
    c = get_connection()
    try:
        cur = c.cursor()
        cur.execute("""SELECT trade_date::text, vah::float, val::float, poc::float FROM developing_value_log
                       WHERE trade_date <= %s AND vah IS NOT NULL AND val IS NOT NULL ORDER BY trade_date""", (max_date,))
        rows = cur.fetchall()
    finally:
        c.close()
    return {d: {'vah': vah, 'val': val, 'poc': poc} for d, vah, val, poc in rows}


def day_bars_from_minutes(g, d):
    """msm minute rows of session d -> the dict compute_causal_va_ib expects (ts_sec epoch of the bar START)."""
    o = store.session_open_utc_us(d) // 1_000_000
    sec = g['sec'].to_numpy(dtype=np.int64)
    return {'ts_sec': o + sec, 'et_min': ((1080 + sec // 60) % 1440).astype(np.int32),
            'open': g['o'].to_numpy(float), 'high': g['h'].to_numpy(float), 'low': g['l'].to_numpy(float),
            'close': g['c'].to_numpy(float), 'vol': g['v'].to_numpy(float)}


def state_features(day_bars, prior_va, d, dec_sec, session):
    o = store.session_open_utc_us(d) // 1_000_000
    t_cut = int(o + dec_sec)   # bars with ts_sec < t_cut closed at or before the decision
    reg, sub, meta = VA.compute_causal_va_ib(day_bars, prior_va, t_cut, 'RTH' if session == 'RTH' else 'GLX')
    if reg == 'MISSING':
        return {'c9_exp': np.nan, 'c9_in_pdva': np.nan, 'c9_consec_above': np.nan, 'c9_consec_below': np.nan, 'c9_ib_break': np.nan}
    m = day_bars['ts_sec'] < t_cut
    last = float(day_bars['close'][m][-1]) if m.any() else np.nan
    ibh, ibl = meta.get('ib_high', np.nan), meta.get('ib_low', np.nan)
    ib = np.nan
    if ibh == ibh and ibl == ibl and last == last:
        ib = 1.0 if last > ibh else (-1.0 if last < ibl else 0.0)
    return {'c9_exp': 1.0 if sub == 'EXPANSION_UP' else (-1.0 if sub == 'EXPANSION_DN' else 0.0),
            'c9_in_pdva': 1.0 if sub == 'IN_PDVA_BALANCE' else 0.0,
            'c9_consec_above': float(meta.get('consec_above', np.nan)), 'c9_consec_below': float(meta.get('consec_below', np.nan)),
            'c9_ib_break': ib}


# ---------------------------------------------------------------- C10 swings
SW_COLS = ['dist_sh', 'dist_sl', 'age_sh', 'age_sl', 'leg', 'n_sw120', 'hh', 'll']


class Zigzag:
    """Causal zigzag with a per-bar reversal threshold. update() takes one CLOSED bar; snapshot() describes the state."""

    def __init__(self, r):
        self.r = r
        self.reset()

    def reset(self):
        self.dir, self.ext, self.ext_t = 0, None, None
        self.hi, self.hi_t, self.lo, self.lo_t = None, None, None, None   # running extremes before the first swing
        self.sh, self.psh, self.sl, self.psl = None, None, None, None     # (price, extreme time)
        self.last_swing = None
        self.conf = collections.deque()

    def update(self, c, thr, t_start):
        t_close = t_start + 60
        if self.dir == 0:
            if self.hi is None:
                self.hi, self.hi_t, self.lo, self.lo_t = c, t_start, c, t_start
                return
            if c > self.hi:
                self.hi, self.hi_t = c, t_start
            if c < self.lo:
                self.lo, self.lo_t = c, t_start
            if c >= self.lo + thr:
                self._confirm_low(self.lo, self.lo_t, t_close)
                self.dir, self.ext, self.ext_t = 1, c, t_start
            elif c <= self.hi - thr:
                self._confirm_high(self.hi, self.hi_t, t_close)
                self.dir, self.ext, self.ext_t = -1, c, t_start
            return
        if self.dir == 1:
            if c > self.ext:
                self.ext, self.ext_t = c, t_start
            elif c <= self.ext - thr:
                self._confirm_high(self.ext, self.ext_t, t_close)
                self.dir, self.ext, self.ext_t = -1, c, t_start
        else:
            if c < self.ext:
                self.ext, self.ext_t = c, t_start
            elif c >= self.ext + thr:
                self._confirm_low(self.ext, self.ext_t, t_close)
                self.dir, self.ext, self.ext_t = 1, c, t_start

    def _confirm_high(self, p, t, tc):
        self.psh, self.sh = self.sh, (p, t)
        self.last_swing = p
        self.conf.append(tc)

    def _confirm_low(self, p, t, tc):
        self.psl, self.sl = self.sl, (p, t)
        self.last_swing = p
        self.conf.append(tc)

    def snapshot(self, c, u, T):
        while self.conf and self.conf[0] <= T - 7200:
            self.conf.popleft()
        nan = np.nan
        ok = u == u and u > 0 and c == c
        return {
            'dist_sh': (c - self.sh[0]) / u if ok and self.sh else nan,
            'dist_sl': (c - self.sl[0]) / u if ok and self.sl else nan,
            'age_sh': (T - self.sh[1]) / 60.0 if self.sh else nan,
            'age_sl': (T - self.sl[1]) / 60.0 if self.sl else nan,
            'leg': (c - self.last_swing) / u if ok and self.last_swing is not None else nan,
            'n_sw120': float(len(self.conf)),
            'hh': (1.0 if self.sh[0] > self.psh[0] else 0.0) if self.sh and self.psh else nan,
            'll': (1.0 if self.sl[0] < self.psl[0] else 0.0) if self.sl and self.psl else nan,
        }


def swing_features(mn, sig, ev_T, ev_order):
    """Walk every minute bar once (cv-098); before bar i is applied, emit events whose decision time T < bar close
    (bar i is not usable for them). Returns {event index: {c10_r{r}_{col}: value}}."""
    zz = {r: Zigzag(r) for r in SWING_R}
    out = {}
    last_c, last_u, last_code = np.nan, np.nan, None
    k = 0
    n_ev = len(ev_order)
    t_start = mn['t_start'].to_numpy(np.int64)
    cl = mn['c'].to_numpy(float)
    sg = sig
    codes = mn['code'].to_numpy(object)

    def emit(T):
        return {f'c10_r{r}_{col}': v for r in SWING_R for col, v in zz[r].snapshot(last_c, last_u, T).items()}

    for i in range(len(t_start)):
        while k < n_ev and ev_T[ev_order[k]] < t_start[i] + 60:
            out[ev_order[k]] = emit(ev_T[ev_order[k]])
            k += 1
        if codes[i] != last_code:
            for z in zz.values():
                z.reset()
            last_code = codes[i]
        u = sg[i] * math.sqrt(60.0) * cl[i] if sg[i] == sg[i] else last_u
        for r, z in zz.items():
            if u == u:
                z.update(cl[i], r * u, int(t_start[i]))
        last_c, last_u = cl[i], u
    while k < n_ev:
        out[ev_order[k]] = emit(ev_T[ev_order[k]])
        k += 1
    return out


# ---------------------------------------------------------------- build
def load_inputs(tag):
    era_to = ERA_TO[tag]
    mn = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'),
                         columns=['date', 'sec', 'o', 'h', 'l', 'c', 'v', 'code'])
    mn = mn[mn.date <= era_to].sort_values(['date', 'sec'], kind='mergesort').reset_index(drop=True)
    opens = {d: store.session_open_utc_us(d) // 1_000_000 for d in mn.date.unique()}
    mn['t_start'] = mn.date.map(opens).astype(np.int64) + mn.sec.astype(np.int64)
    mn = mn.sort_values('t_start', kind='mergesort').reset_index(drop=True)
    sg = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'events', SIGMA_FILE[tag]), columns=['date', 'sec', 'sigma'])
    sig = mn[['date', 'sec']].merge(sg, on=['date', 'sec'], how='left')['sigma'].to_numpy(float)
    return mn, sig, era_to


def build(events, session, tag):
    mn, sig, era_to = load_inputs(tag)
    ev = events.reset_index(drop=True)
    ev_T = (ev.date.map(lambda d: store.session_open_utc_us(d) // 1_000_000).astype(np.int64) + ev.dec_sec.astype(np.int64)).to_numpy()
    order = np.argsort(ev_T, kind='mergesort')
    sw = swing_features(mn, sig, ev_T, order)
    vix = vix_features(ev.date.tolist(), load_vix(era_to))
    va_map = load_va_map(era_to)
    va_dates = sorted(va_map)
    rows = []
    for d, g in ev.groupby('date', sort=True):
        bars = day_bars_from_minutes(mn[mn.date == d].sort_values('sec'), d)
        pva = VA.get_prior_va(va_map, va_dates, d)
        for i, r in g.iterrows():
            row = {'date': d, 'dec_sec': r.dec_sec, **vix[d], **state_features(bars, pva, d, r.dec_sec, session), **sw[i]}
            rows.append(row)
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--session', choices=['RTH', 'GLX'], required=True)
    ap.add_argument('--tag', default='', choices=list(ERA_TO))
    ap.add_argument('--events', default=None, help='events parquet (default: the msm events file for the session/tag)')
    a = ap.parse_args()
    s = a.session.lower()
    evp = a.events or os.path.join(ROOT, 'scratch', 'msm', 'events', f'events_{s}{a.tag}.parquet')
    ev = pd.read_parquet(evp, columns=['date', 'dec_sec'])
    out = build(ev, a.session, a.tag)
    p = os.path.join(ROOT, 'scratch', 'msm', 'features', f'dir_new_{s}{a.tag}.parquet')
    store.atomic_write(p, lambda tmp: out.to_parquet(tmp, index=False))
    print(f'{len(out)} rows, {out.date.nunique()} sessions -> {p}')
    print(out.drop(columns=['date', 'dec_sec']).describe().T[['count', 'mean', 'std', 'min', 'max']].round(3).to_string())


if __name__ == '__main__':
    main()
