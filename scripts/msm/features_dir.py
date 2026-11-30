"""New input groups for the setup-free direction models (docs/DIRECTION_MODELS_RTH_GLX_PLAN_20261130.md section 3).
OUTCOME-BLIND: reads market data only (msm minute layer, per-minute EWMA sigma, developing_value_log, iv_daily_history).
Keyed by (date, dec_sec) like every msm feature table; dec_sec = seconds since the 18:00 ET open of the session `date`,
the decision is the CLOSE of the triggering minute, so a minute bar (stamped at its START, cv-118) is usable at t iff
bar.sec + 60 <= dec_sec.

  C8 VIX (daily, known before the session opens at 18:00 ET of the prior day): last values with trade_date < date.
  C9 market state: va_ib_regime.compute_causal_va_ib (the ONE implementation, also live) at the decision minute.
  C10 swings: causal zigzag on 1-minute closes, reversal size r x u (u = sigma_t x sqrt(60) x close_t), r in {0.5, 1.5};
      a swing is CONFIRMED only once price has reversed by the size (lags by construction). One continuous sequence
      (cv-098) across sessions (no reset at 09:30 or 18:00: yesterday's swings are real levels), reset at a contract change.
  C11: variance ratio (trend vs chop) and the RTH first-half-hour return (intraday momentum).

Usage: scratch/.venv/bin/python scripts/msm/features_dir.py --session RTH [--tag '' | _sealed | _fwd]
       -> scratch/msm/features/dir_new_{rth|glx}{tag}.parquet
"""
import argparse
import collections
import datetime
import math
import os
import sys
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'fire_sim'))
sys.path.insert(0, os.path.join(HERE, '..', 'ml_meta_labeling'))
import store  # noqa: E402
import va_ib_regime as VA  # noqa: E402
import features_2g as F2G  # noqa: E402
from db import get_connection  # noqa: E402

ROOT = store.ROOT
ERA_TO = {'': '2025-05-16', '_sealed': '2026-06-14', '_fwd': '2026-11-16'}
SIGMA_FILE = {'': 'sigma.parquet', '_sealed': 'sigma_sealed.parquet', '_fwd': 'sigma_fwd.parquet'}
SWING_R = (0.5, 1.5)   # legs of about 15 and 135 minutes at u = sigma x sqrt(60) (Opus critique S13)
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


def _pct(w, x):
    w = w[np.isfinite(w)]
    return float((w < x).mean() + 0.5 * (w == x).mean()) if len(w) >= 20 and x == x else np.nan


def _z(w, x):
    w = w[np.isfinite(w)]
    sd = float(np.std(w, ddof=1)) if len(w) >= 20 else 0.0
    return (x - float(np.mean(w))) / sd if sd > 0 and x == x else np.nan


def vix_features(dates, vix, lag=1):
    """Per session date d: values from the lag-th trade_date strictly before d (lag 1 = the prior trading day's close).
    RTH uses lag 1 (that close is ingested ~08:45 ET, before the 09:35 first decision); Globex uses lag 2 because the
    prior close is not yet in iv_daily_history at 18:30 ET live (ingested_at checked 2026-11-29: next morning 08:45),
    so research sees what live sees (cv-031). Live: if the 08:45 load is late, the value is NaN (no fallback). Forms are percentiles / z-scores over the trailing 60 rows of a
    date-aligned table (the raw level would act as a calendar index; Opus critique S15). VIX / VIX1D are S&P measures;
    VXN is the Nasdaq-100 one."""
    tab = pd.DataFrame({s: pd.Series(vix[s][1], index=vix[s][0]) for s in VIX_SYMS}).sort_index()
    tab = tab.dropna()   # only dates where all five symbols exist: VIX-only market-holiday rows must not count as a lag row (Opus review SF-2)
    idx = np.array(tab.index)
    r1 = (tab['VIX1D'] / tab['VIX']).to_numpy()
    lv = np.log(tab['VIX'].to_numpy())
    ch1 = np.r_[np.nan, np.diff(lv)]
    ch5 = np.r_[[np.nan] * 5, lv[5:] - lv[:-5]]
    vxn, vvix = tab['VXN'].to_numpy(), tab['VVIX'].to_numpy()
    r9 = (tab['VIX9D'] / tab['VIX']).to_numpy()
    rows = {}
    for d in sorted(set(dates)):
        k = int(np.searchsorted(idx, d, side='left')) - lag
        if k < 0:
            rows[d] = {c: np.nan for c in ('c8_vix1d_vix_pct60', 'c8_vix9d_vix', 'c8_vix_chg1_z60', 'c8_vix_chg5_z60', 'c8_vxn_pct60', 'c8_vvix_pct60')}
            continue
        w = slice(max(0, k - 60), k)          # the 60 rows BEFORE row k (row k itself is the value being ranked)
        rows[d] = {'c8_vix1d_vix_pct60': _pct(r1[w], r1[k]), 'c8_vix9d_vix': r9[k],
                   'c8_vix_chg1_z60': _z(ch1[w], ch1[k]), 'c8_vix_chg5_z60': _z(ch5[w], ch5[k]),
                   'c8_vxn_pct60': _pct(vxn[w], vxn[k]), 'c8_vvix_pct60': _pct(vvix[w], vvix[k])}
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
    """C9 at the decision minute. Mirror classes (Opus critique M3): c9_exp NEG, c9_ib_break NEG, c9_fdiff30/60 (share of
    the session's last 30 / 60 closes above prior VAH minus share below VAL) NEG, c9_fsum30/60 and c9_in_pdva UNSIGNED.
    The 15-close categorical is the live L1 / ODTE label (kept as c9_exp); the fractions are its continuous form (S14)."""
    nan = {'c9_exp': np.nan, 'c9_in_pdva': np.nan, 'c9_fdiff30': np.nan, 'c9_fsum30': np.nan, 'c9_fdiff60': np.nan, 'c9_fsum60': np.nan, 'c9_ib_break': np.nan}
    o = store.session_open_utc_us(d) // 1_000_000
    t_cut = int(o + dec_sec)   # bars with ts_sec < t_cut closed at or before the decision
    reg, sub, meta = VA.compute_causal_va_ib(day_bars, prior_va, t_cut, 'RTH' if session == 'RTH' else 'GLX')
    if reg == 'MISSING':
        return nan
    m = day_bars['ts_sec'] < t_cut
    em = day_bars['et_min'][m]
    ms = ((em >= 570) & (em < 1080)) if session == 'RTH' else ((em >= 1080) | (em < 570))
    cl = day_bars['close'][m][ms]
    vah, val = float(prior_va['vah']), float(prior_va['val'])
    fr = lambda n: (float((cl[-n:] > vah).mean()), float((cl[-n:] < val).mean())) if len(cl) else (np.nan, np.nan)
    a30, b30 = fr(30)
    a60, b60 = fr(60)
    last = float(cl[-1]) if len(cl) else np.nan
    ibh, ibl = meta.get('ib_high', np.nan), meta.get('ib_low', np.nan)
    ib = np.nan
    if session == 'RTH' and ibh == ibh and ibl == ibl and last == last:
        ib = 1.0 if last > ibh else (-1.0 if last < ibl else 0.0)
    return {'c9_exp': 1.0 if sub == 'EXPANSION_UP' else (-1.0 if sub == 'EXPANSION_DN' else 0.0),
            'c9_in_pdva': 1.0 if sub == 'IN_PDVA_BALANCE' else 0.0,
            'c9_fdiff30': a30 - b30, 'c9_fsum30': a30 + b30, 'c9_fdiff60': a60 - b60, 'c9_fsum60': a60 + b60, 'c9_ib_break': ib}


# ---------------------------------------------------------------- C10 swings
SW_COLS = ['dist_sh', 'dist_sl', 'age_diff', 'age_min', 'leg', 'dd_leg', 'n_sw120', 'hhll', 'hhll_sum']
# mirror classes: (dist_sh, dist_sl) PAIR; age_diff, leg, dd_leg, hhll NEG; age_min, n_sw120, hhll_sum UNSIGNED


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
        """State at decision time T (every bar used has closed by T). Counts use CONFIRMATION time (<= T), never pivot
        time; thresholds were applied with each bar's own u as it arrived (incremental, live-identical)."""
        while self.conf and self.conf[0] <= T - 7200:
            self.conf.popleft()
        nan = np.nan
        ok = u == u and u > 0 and c == c
        a_h = (T - self.sh[1]) / 60.0 if self.sh else nan
        a_l = (T - self.sl[1]) / 60.0 if self.sl else nan
        hh = (1.0 if self.sh[0] > self.psh[0] else 0.0) if self.sh and self.psh else nan
        ll = (1.0 if self.sl[0] < self.psl[0] else 0.0) if self.sl and self.psl else nan
        return {
            'dist_sh': (c - self.sh[0]) / u if ok and self.sh else nan,
            'dist_sl': (c - self.sl[0]) / u if ok and self.sl else nan,
            'age_diff': a_h - a_l, 'age_min': min(a_h, a_l) if a_h == a_h and a_l == a_l else nan,
            'leg': (c - self.last_swing) / u if ok and self.last_swing is not None else nan,
            'dd_leg': (c - self.ext) / u if ok and self.dir != 0 and self.ext is not None else nan,
            'n_sw120': float(len(self.conf)),
            'hhll': hh - ll, 'hhll_sum': hh + ll,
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


def c11_features(us, dec_sec, session, u, prev_rth_close):
    """C11 (Opus critique C4 / literature): c11_vr120 = variance ratio of non-overlapping 5-minute vs 1-minute log returns
    over the last 120 closed minutes (Lo-MacKinlay; > 1 trending, < 1 mean-reverting), UNSIGNED. c11_first30 (RTH only,
    from 10:00) = (10:00 close - prior RTH close) / u, the first-half-hour return of Gao, Han, Li and Zhou (2018), NEG."""
    cl = us['c'].to_numpy(float)[-121:]
    vr = np.nan
    if len(cl) == 121 and (cl > 0).all():
        r1 = np.diff(np.log(cl))
        r5 = r1.reshape(24, 5).sum(axis=1)
        v1 = float(np.var(r1, ddof=1))
        vr = float(np.var(r5, ddof=1) / (5.0 * v1)) if v1 > 0 else np.nan
    f30 = np.nan
    if session == 'RTH' and dec_sec >= 57600 and prev_rth_close == prev_rth_close and u == u and u > 0:
        b10 = us[us['sec'] == 57540]
        if len(b10):
            f30 = float((b10['c'].iloc[0] - prev_rth_close) / u)
    return {'c11_vr120': vr, 'c11_first30': f30}


def c12_features(T, dec_sec):
    """C12 Globex clocks (Opus critique S6), all UNSIGNED: minutes from the nearest Tokyo cash open (09:00 JST = 00:00 UTC,
    no DST) and from the nearest European cash open (09:00 Europe/Berlin, DST-aware; the US / EU DST mismatch weeks move
    it by an hour in ET), each in [-720, 720); and the features_2g segment id (early / asia / london / pre_rth, hr-022)."""
    utc = datetime.datetime.fromtimestamp(int(T), datetime.timezone.utc)
    m_tk = utc.hour * 60 + utc.minute
    eu = utc.astimezone(ZoneInfo('Europe/Berlin'))
    m_eu = eu.hour * 60 + eu.minute - 540
    wrap = lambda m: float(((m + 720) % 1440) - 720)
    return {'c12_tokyo_rel': wrap(m_tk), 'c12_eu_rel': wrap(m_eu), 'c12_seg': float(F2G.segment_of(dec_sec)[0])}


def build(events, session, tag):
    mn, sig, era_to = load_inputs(tag)
    ev = events.reset_index(drop=True)
    ev_T = (ev.date.map(lambda d: store.session_open_utc_us(d) // 1_000_000).astype(np.int64) + ev.dec_sec.astype(np.int64)).to_numpy()
    order = np.argsort(ev_T, kind='mergesort')
    sw = swing_features(mn, sig, ev_T, order)
    vix = vix_features(ev.date.tolist(), load_vix(era_to), lag=1 if session == 'RTH' else 2)
    rth = mn[(mn.sec >= store.RTH_OPEN_S) & (mn.sec < store.RTH_CLOSE_S)]
    last_rth = rth.groupby('date').agg(c=('c', 'last'), code=('code', 'first'))
    sess_code = mn.groupby('date')['code'].first()
    dlist = list(last_rth.index)
    prev_close = {}
    for k in range(1, len(dlist)):
        prev_close[dlist[k]] = float(last_rth.c.iloc[k - 1]) if last_rth.code.iloc[k - 1] == last_rth.code.iloc[k] else np.nan
    va_map = load_va_map(era_to)
    va_dates = sorted(va_map)
    rows = []
    for d, g in ev.groupby('date', sort=True):
        bars = day_bars_from_minutes(mn[mn.date == d].sort_values('sec'), d)
        pva = VA.get_prior_va(va_map, va_dates, d)
        mb = mn[mn.date == d].sort_values('sec')
        pc = prev_close.get(d, np.nan)
        if session != 'RTH':   # Globex session d: the prior RTH close is that of the previous trade date (same contract)
            k = dlist.index(d) if d in dlist else -1
            pc = float(last_rth.c.iloc[k - 1]) if k >= 1 and last_rth.code.iloc[k - 1] == sess_code.get(d) else np.nan
        for i, r in g.iterrows():
            us = mb[mb.sec + 60 <= r.dec_sec]
            u = float(r.sigma * np.sqrt(60) * r.close) if 'sigma' in g.columns else np.nan
            row = {'date': d, 'dec_sec': r.dec_sec, **vix[d], **state_features(bars, pva, d, r.dec_sec, session), **sw[i],
                   **c11_features(us, r.dec_sec, session, u, pc), **c12_features(store.session_open_utc_us(d) // 1_000_000 + r.dec_sec, r.dec_sec)}
            rows.append(row)
    return pd.DataFrame(rows).drop_duplicates(['date', 'dec_sec'])   # a CUSUM and a RANDOM event can share a minute: features are per minute


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--session', choices=['RTH', 'GLX'], required=True)
    ap.add_argument('--tag', default='', choices=list(ERA_TO))
    ap.add_argument('--events', default=None, help='events parquet (default: the msm events file for the session/tag)')
    a = ap.parse_args()
    s = a.session.lower()
    evp = a.events or os.path.join(ROOT, 'scratch', 'msm', 'events', f'events_{s}{a.tag}.parquet')
    ev = pd.read_parquet(evp, columns=['date', 'dec_sec', 'sigma', 'close'])
    out = build(ev, a.session, a.tag)
    p = os.path.join(ROOT, 'scratch', 'msm', 'features', f'dir_new_{s}{a.tag}.parquet')
    store.atomic_write(p, lambda tmp: out.to_parquet(tmp, index=False))
    print(f'{len(out)} rows, {out.date.nunique()} sessions -> {p}')
    print(out.drop(columns=['date', 'dec_sec']).describe().T[['count', 'mean', 'std', 'min', 'max']].round(3).to_string())


if __name__ == '__main__':
    main()
