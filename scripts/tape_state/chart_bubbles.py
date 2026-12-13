"""Big-trade bubbles for the loss-review chart pages: aggregated same-side orders (bubbles.orders, <= 1 ms chain) of >= 30 lots,
the same rule the replay picker draws. Display only. bubbles_for(td, anchor_min, m0, m1) -> [[minute offset at the order's end, vwap, lots, side], ...]"""
import os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm'))
import store, bubbles as BU  # noqa: E402
MIN_LOTS = 30; _cache = {}
OLD_TICKS = os.path.join(ROOT, 'scratch', 'stat_model', 'ticks'); NEW_FROM = '2023-03-07'   # the 2016-2022 tick store (back_break.STORES['confirm'])

def _load(td):
    if td not in _cache:
        _cache.clear()                                   # one day at a time (hr-028)
        keep = store.TICKS
        try:
            if td < NEW_FROM: store.TICKS = OLD_TICKS
            s = store.load_session(td)
        finally:
            store.TICKS = keep
        if s is None: _cache[td] = None
        else:
            ts = s['ts_us'].to_numpy(np.int64); px = s['price'].to_numpy(float); sz = s['size'].to_numpy(float); sdv = s['side'].to_numpy(np.int64)
            a0, a1, sd, q, vw = BU.orders(ts, px, sz, sdv)
            k = (q >= MIN_LOTS) & (sd != 0)
            _cache[td] = dict(orders=((ts[a1[k]] - store.session_open_utc_us(td)) / 60e6, vw[k], q[k], sd[k]),
                              ticks=((ts - store.session_open_utc_us(td)) // 60_000_000, px, sz, sdv))
    return _cache[td]

def _orders(td):
    c = _load(td); return None if c is None else c['orders']

def bars_for(td, anchor_min, m0, m1):
    """Minute bars from the tick store: [[minute offset, o, h, l, c, volume, buy - sell], ...] for session minutes anchor+m0 .. anchor+m1-1.
    Used where the minute-bar store has no volume (before 2023-03)."""
    c = _load(td)
    if c is None: return []
    mn, px, sz, sdv = c['ticks']; rel = mn - anchor_min; k = (rel >= m0) & (rel < m1)
    if not k.any(): return []
    rel, px, sz, sdv = rel[k], px[k], sz[k], sdv[k]; out = []
    cuts = np.flatnonzero(np.diff(rel)) + 1
    for a, z in zip(np.r_[0, cuts], np.r_[cuts, len(rel)]):
        p = px[a:z]; v = sz[a:z]; d = sdv[a:z]
        out.append([int(rel[a]), round(float(p[0]), 2), round(float(p.max()), 2), round(float(p.min()), 2), round(float(p[-1]), 2), int(v.sum()), int((v * (d > 0)).sum() - (v * (d < 0)).sum())])
    return out

def bubbles_for(td, anchor_min, m0, m1):
    o = _orders(td)
    if o is None: return []
    mins, vw, q, sd = o; m = mins - anchor_min; k = (m >= m0) & (m < m1)
    return [[round(float(a), 2), round(float(b), 2), int(round(c)), 1 if d > 0 else -1] for a, b, c, d in zip(m[k], vw[k], q[k], sd[k])]

def _session(td):
    """One session's ticks from the right store (2016-2022 or 2023+), not cached (the zoom builder holds two sessions at once, ~1 M rows each)."""
    keep = store.TICKS
    try:
        if td < NEW_FROM: store.TICKS = OLD_TICKS
        return store.load_session(td)
    finally:
        store.TICKS = keep

def _prev_day(td):
    import datetime
    d0 = (datetime.date.fromisoformat(td) - datetime.timedelta(days=10)).isoformat()
    ds = [d for d in store.trading_days(d0, td) if d < td]
    return ds[-1] if ds else None

def _min_bars(s, td):
    """1-minute bars of one session: rows [abs UTC minute, o, h, l, c, v, buy - sell, ET clock minute of day, session minute]."""
    op = store.session_open_utc_us(td); ts = s['ts_us'].to_numpy(np.int64); px = s['price'].to_numpy(float); sz = s['size'].to_numpy(float); sd = s['side'].to_numpy(np.int64)
    m = (ts - op) // 60_000_000; cuts = np.flatnonzero(np.diff(m)) + 1; out = []
    for a, z in zip(np.r_[0, cuts], np.r_[cuts, len(m)]):
        p = px[a:z]; v = sz[a:z]; d = sd[a:z]; mm = int(m[a])
        out.append([op // 60_000_000 + mm, p[0], p.max(), p.min(), p[-1], v.sum(), (v * (d > 0)).sum() - (v * (d < 0)).sum(), (18 * 60 + mm) % 1440, mm])
    return np.array(out, float)

def _orders_abs(s):
    ts = s['ts_us'].to_numpy(np.int64); a0, a1, sd, q, vw = BU.orders(ts, s['price'].to_numpy(float), s['size'].to_numpy(float), s['side'].to_numpy(np.int64))
    k = (q >= MIN_LOTS) & (sd != 0)
    return ts[a1[k]] / 60e6, vw[k], q[k], sd[k]

def zoom_context(td, anchor_min, end_rel):
    """Zoomed-out views for one chart, minutes relative to the chart's own anchor (session minute anchor_min of td, the same anchor as its 'bars'):
    z6 = 1-minute bars from 6 h before the anchor to end_rel (bubbles >= 30 lots); z24 = 5-minute bars over the last 24 TRADING hours before the anchor
    (into the previous session; the daily and weekend breaks are skipped, not drawn as empty time) to end_rel (bubbles >= 70 lots).
    Bars: [rel minute, o, h, l, c, volume, buy - sell, ET clock minute]. Levels: prior RTH high / low / close and the overnight high / low up to the anchor.
    Display only; uses nothing after end_rel."""
    cur = _session(td)
    if cur is None: return None
    pd_ = _prev_day(td); prv = _session(pd_) if pd_ else None
    Bc = _min_bars(cur, td); Bp = _min_bars(prv, pd_) if prv is not None and len(prv) else np.zeros((0, 9))
    anc = store.session_open_utc_us(td) // 60_000_000 + anchor_min
    B = np.vstack([Bp, Bc]); rel = B[:, 0] - anc; B = B[rel <= end_rel]; rel = rel[rel <= end_rel]
    lv = {}
    if len(Bp):
        r = (Bp[:, 8] >= 930) & (Bp[:, 8] < 1320)
        if r.any(): lv.update(pdh=float(Bp[r, 2].max()), pdl=float(Bp[r, 3].min()), pdc=float(Bp[r, 4][-1]))
    on = Bc[(Bc[:, 8] < min(930, anchor_min))]
    if len(on): lv.update(onh=float(on[:, 2].max()), onl=float(on[:, 3].min()))
    row = lambda r_, b: [int(r_), round(b[1], 2), round(b[2], 2), round(b[3], 2), round(b[4], 2), int(b[5]), int(b[6]), int(b[7])]  # noqa: E731
    k6 = rel >= -360; z6 = [row(r_, b) for r_, b in zip(rel[k6], B[k6])]
    before = np.flatnonzero(rel < 0); start = rel[before[-1440]] if len(before) >= 1440 else (rel[0] if len(rel) else 0)
    k24 = rel >= start; B24, r24 = B[k24], rel[k24]; z24 = []
    if len(B24):
        key = (B24[:, 0] // 5).astype(np.int64); cuts = np.flatnonzero(np.diff(key)) + 1
        for a, z in zip(np.r_[0, cuts], np.r_[cuts, len(key)]):
            g = B24[a:z]; b0 = int(key[a] * 5)
            z24.append([b0 - int(anc), round(g[0, 1], 2), round(g[:, 2].max(), 2), round(g[:, 3].min(), 2), round(g[-1, 4], 2), int(g[:, 5].sum()), int(g[:, 6].sum()), int((g[0, 7] - (g[0, 0] - b0)) % 1440)])
    bub6, bub24 = [], []
    for s in (prv, cur):
        if s is None or not len(s): continue
        t_, vw, q, sd = _orders_abs(s); r_ = t_ - anc
        for a, b, c, d in zip(r_, vw, q, sd):
            if a > end_rel + 1: continue
            if a >= -360: bub6.append([round(float(a), 2), round(float(b), 2), int(round(c)), 1 if d > 0 else -1])
            if a >= start and c >= 70: bub24.append([round(float(a), 1), round(float(b), 2), int(round(c)), 1 if d > 0 else -1])
    return dict(z6=dict(bars=z6, bub=bub6, w=1), z24=dict(bars=z24, bub=bub24, w=5), lv={k: round(v, 2) for k, v in lv.items()})

def write_context(path, td, anchor_min, end_rel):
    import json
    z = zoom_context(td, anchor_min, end_rel)
    if z is not None:
        os.makedirs(os.path.dirname(path), exist_ok=True); json.dump(z, open(path, 'w'), separators=(',', ':'))
    return z is not None

def selftest():
    import pandas as pd
    d = store.trading_days('2024-03-04', '2024-03-08')[1]; b = bubbles_for(d, 930, 0, 60)   # 09:30 = minute 930 from 18:00
    ok = len(b) > 0 and all(0 <= r[0] < 60 and r[2] >= MIN_LOTS and r[3] in (1, -1) for r in b)
    print('selftest', d, len(b), 'bubbles 09:30-10:30, ok' if ok else 'FAIL', b[:3]); return ok

if __name__ == '__main__':
    selftest()
