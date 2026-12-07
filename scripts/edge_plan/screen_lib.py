#!/usr/bin/env python3
"""Shared pieces of the mechanism-first screens (register rows 360 and 361), built on the lessons of row 359 (withdrawn):
  - prices are INTEGER TICKS on every market (no float grid: dividing Russell prices by 0.4 missed 28% of one-tick breaks);
  - every clock comes from the bar's own start time, in New York and in London (the two change their clocks on different weekends);
  - a window may touch a vault only when the caller names it, and nothing after 2025-05-16 can be loaded;
  - one-minute bars are stamped at their START: a reading at time t uses bars that start before t (cv-118).
The forward move and the per-test summary are the self-tested functions of other_markets_raw_move.py (its own run stage is closed)."""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import opening_half_hour_sealed as S  # noqa: E402
import opening_half_hour_vault as V  # noqa: E402
import other_markets_raw_move as OM  # noqa: E402

MIN = 60_000_000_000
assert OM.NS == MIN
HI = '2025-05-16'
MANIFEST = os.path.join(V.ROOT, 'scratch', 'quant', 'panel', 'manifest.json')
TICK = {'6E': 0.00005, 'NQ': 0.25, 'ES': 0.25}
REF, MIN_REF, TOP = 60, 40, 2 / 3          # row 259's rank convention: share of the prior 60 usable sessions strictly below today's value (at least 40); top third = event
moves, one, log_look, p_one = OM.moves, OM.one, S.log_look, V.p_one


def to_ticks(px, tick):
    return np.rint(np.asarray(px, float) / tick).astype(np.int64)


def frame(d, root):
    """Pure: stitched rows (UTC index) -> ns (bar start), et and ldn (start minute of the day in New York / London), trade_date, contract, prices in integer ticks."""
    ts = pd.DatetimeIndex(d.index); ts = (ts.tz_localize('UTC') if ts.tz is None else ts.tz_convert('UTC')).as_unit('ns')          # cv-135: the unit is set before the integers are taken
    et, ld, t = ts.tz_convert('America/New_York'), ts.tz_convert('Europe/London'), TICK[root]
    B = pd.DataFrame({'ns': ts.asi8, 'et': np.asarray(et.hour * 60 + et.minute), 'ldn': np.asarray(ld.hour * 60 + ld.minute), 'trade_date': pd.to_datetime(d.trade_date).to_numpy(),
                      'contract': d.contract.to_numpy(), 'open': to_ticks(d.open, t), 'high': to_ticks(d.high, t), 'low': to_ticks(d.low, t), 'close': to_ticks(d.close, t)})
    B = B.sort_values('ns', kind='stable').reset_index(drop=True)
    assert B.ns.is_unique and bool((B.high >= B.low).all()) and bool((B.high >= B.open).all()) and bool((B.low <= B.close).all())
    return B


def load(root, lo, hi, vault=False):
    """The minutes of trade dates lo..hi. Refuses anything after 2025-05-16; refuses a window inside the vault unless vault=True, and with vault=True refuses anything outside it."""
    a, b = pd.Timestamp(lo), pd.Timestamp(hi); vb = pd.Timestamp(json.load(open(MANIFEST))['vault_before'][root])
    assert b <= pd.Timestamp(HI) and b < pd.Timestamp(V.SEALED[0]), 'refused: nothing after 2025-05-16 is read here'
    assert (b < vb) if vault else (a >= vb), f'refused: {root} window {lo}..{hi} against its vault date {vb.date()} (vault={vault})'
    d = pd.read_parquet(os.path.join(V.STITCHED, f'stitched_1m_{root}.parquet'), columns=['contract', 'open', 'high', 'low', 'close', 'trade_date'], filters=[('trade_date', '>=', a), ('trade_date', '<=', b)])
    td = pd.to_datetime(d.trade_date); assert len(d) and td.min() >= a and td.max() <= b
    cal = pd.read_parquet(os.path.join(V.STITCHED, f'roll_{root}.parquet'), columns=['trade_date', 'thin_front'])
    thin = set(pd.to_datetime(cal[cal.thin_front.astype(bool)].trade_date)); B = frame(d, root)
    return B[~B.trade_date.isin(thin)].reset_index(drop=True)


def on_grid(root, lo, hi, vault=False):
    """Share of raw prices that sit on the market's tick grid (a check of the tick size, no outcome)."""
    a, b = pd.Timestamp(lo), pd.Timestamp(hi); assert b <= pd.Timestamp(HI); vb = pd.Timestamp(json.load(open(MANIFEST))['vault_before'][root]); assert (b < vb) if vault else (a >= vb)
    d = pd.read_parquet(os.path.join(V.STITCHED, f'stitched_1m_{root}.parquet'), columns=['close'], filters=[('trade_date', '>=', a), ('trade_date', '<=', b)])
    q = d.close.to_numpy(float) / TICK[root]
    return float((np.abs(q - np.rint(q)) < 0.02).mean())          # within a fiftieth of a tick: the euro file carries storage noise of about 0.001 tick


def sessions(B, mask=None, min_bars=900):
    """One row a trade date: bars, contracts, range in ticks over the masked bars, usable flag, and adr = the mean range of the prior 20 sessions (at least 15 usable), known
    before the session starts."""
    Z = B if mask is None else B[mask]; g = Z.groupby('trade_date', sort=True)
    T = pd.DataFrame({'bars': g.size(), 'contracts': g.contract.nunique(), 'rng': (g.high.max() - g.low.min()).astype(float)})
    T['usable'] = (T.bars >= min_bars) & (T.contracts == 1)
    T['adr'] = T.rng.where(T.usable).shift(1).rolling(20, min_periods=15).mean()
    return T


def prior_rank(v, ref=REF, min_ref=MIN_REF):
    """rank[i] = share of the prior `ref` finite values strictly below v[i]; NaN with fewer than min_ref. Causal: v[i] and later values are not in its reference."""
    v = np.asarray(v, float); out = np.full(len(v), np.nan); idx = np.flatnonzero(np.isfinite(v))
    for k, i in enumerate(idx):
        r = v[idx[max(0, k - ref):k]]
        if len(r) >= min_ref:
            out[i] = float((r < v[i]).mean())
    return out


def at_clock(B, col, lo, hi, what, which):
    """Per trade date: `what` ('close' / 'open' / 'ns' / 'contract') of the last / first bar whose start minute (column `col`: 'et' or 'ldn') is in lo..hi inclusive."""
    Z = B[(B[col] >= lo) & (B[col] <= hi)]; g = Z.groupby('trade_date', sort=True)[what]
    return g.last() if which == 'last' else g.first()


def diff_boot(xa, da, xb, db, n=10000, seed=V.SEED):
    """One-sided p that mean(a) - mean(b) <= 0 with calendar months resampled together for both groups, the 90% interval of the difference, and the difference."""
    xa, xb = np.asarray(xa, float), np.asarray(xb, float)
    ma, mb = (pd.to_datetime(pd.Series(np.asarray(d))).dt.to_period('M').astype(str).to_numpy() for d in (da, db)); months = np.unique(np.r_[ma, mb])
    A, Bm = (pd.DataFrame({'x': x}).groupby(m).x.agg(['sum', 'count']).reindex(months).fillna(0.0).to_numpy() for x, m in ((xa, ma), (xb, mb)))
    pick = np.random.default_rng(seed).integers(0, len(months), size=(n, len(months))); sa, sb = A[pick].sum(1), Bm[pick].sum(1); ok = (sa[:, 1] > 0) & (sb[:, 1] > 0)
    diff = sa[ok, 0] / sa[ok, 1] - sb[ok, 0] / sb[ok, 1]
    return max(float((diff <= 0).mean()), 1.0 / n), [float(np.percentile(diff, 5)), float(np.percentile(diff, 95))], float(xa.mean() - xb.mean())


def first_passage(B, start_ns, side, adr, minutes=120, up=0.25, dn=0.25):
    """From the OPEN of the bar that starts at start_ns, inside `minutes` and the same trade date: +1 when the move with the side reaches +up x adr before -dn x adr, -1 for
    the stop first (a bar that touches both counts as the stop), 0 for neither; and the result as a share of adr (+up, -dn, or the move at the last bar's close)."""
    ns, o, h, l, c, td = (B[x].to_numpy() for x in ('ns', 'open', 'high', 'low', 'close', 'trade_date')); out, res = [], []
    for s0, sd, a in zip(np.asarray(start_ns, np.int64), np.asarray(side, float), np.asarray(adr, float)):
        i = int(np.searchsorted(ns, s0))
        if i >= len(ns) or ns[i] != s0 or not np.isfinite(a):
            out.append(np.nan); res.append(np.nan); continue
        j = int(np.searchsorted(ns, s0 + minutes * MIN)); j = i + int((td[i:j] == td[i]).sum()); e = o[i]
        fav = (h[i:j] - e) if sd > 0 else (e - l[i:j]); adv = (e - l[i:j]) if sd > 0 else (h[i:j] - e); t, s = np.flatnonzero(fav >= up * a), np.flatnonzero(adv >= dn * a)
        ft, fs = (t[0] if len(t) else 10 ** 9), (s[0] if len(s) else 10 ** 9)
        if fs <= ft and fs < 10 ** 9:
            out.append(-1.0); res.append(-dn)
        elif ft < fs:
            out.append(1.0); res.append(up)
        else:
            out.append(0.0); res.append(float(sd * (c[j - 1] - e) / a))
    return np.array(out), np.array(res)


def summary(gross, cost, days, half, ladder_ticks, adr, extra=None):
    """One test: the move after costs (mean, 90% band, one-sided p, what the test finds 80% of the time, halves), the move before costs, the cost, and the cost ladder."""
    gross, cost, adr = np.asarray(gross, float), np.asarray(cost, float), np.asarray(adr, float); r = one(gross - cost, days, half)
    r.update(gross=float(gross.mean()), cost=float(cost.mean()), gross_p=float(p_one(gross, pd.to_datetime(pd.Series(np.asarray(days))).to_numpy())[0]),
             ladder_net={f'{t:g} ticks': float((gross - t / adr).mean()) for t in ladder_ticks},
             by_year={str(y): [int(k.sum()), float(gross[k].mean())] for y in sorted(set(pd.to_datetime(pd.Series(np.asarray(days))).dt.year)) for k in [(pd.to_datetime(pd.Series(np.asarray(days))).dt.year == y).to_numpy()]})
    r.update(extra or {})
    return r


def verdict(r, alpha=0.10):
    """Frozen order. PASS needs the Holm p, the baseline and both halves; LEAN needs the raw p, a positive excess over the baseline and both halves (row 359's LEAN ignored the baseline)."""
    both = all(h is not None and h > 0 for h in r['halves'])
    if r['mean'] > 0 and r['holm_p'] <= alpha and r['excess'] > 0 and r['excess_p'] <= alpha and both:
        return 'PASSES THE RAW SCREEN'
    if r['mean'] > 0 and r['p_one'] <= alpha and r['excess'] > 0 and both:
        return 'LEAN'
    return 'NOT SHOWN'


def jd(o, p):
    json.dump(o, open(p, 'w'), indent=1, default=lambda x: x.item() if hasattr(x, 'item') else str(x))


def synthetic(root, n_days=220, seed=5, start='2020-06-01', step=1.6):
    """Made-up random-walk minutes shaped like the stitched file (every minute of each trade date, 18:00 the evening before to 16:59 New York), as a lib frame.
    For dry runs only: it lets the whole run path execute before a look is logged. No market data."""
    rng = np.random.default_rng(seed); t = TICK[root]; px = {'6E': 22000, 'NQ': 80000, 'ES': 20000}[root]; parts = []
    for d in pd.bdate_range(start, periods=n_days):
        idx = pd.date_range(pd.Timestamp(d - pd.Timedelta(days=1)).replace(hour=18, minute=0).tz_localize('America/New_York'), periods=1380, freq='min').tz_convert('UTC')
        c = px + np.cumsum(np.rint(rng.normal(0, step, 1380))).astype(np.int64); o = np.r_[px, c[:-1]]; w = np.abs(np.rint(rng.normal(0, step, (2, 1380)))).astype(np.int64); px = int(c[-1])
        parts.append(pd.DataFrame({'contract': 'SYN', 'open': o * t, 'high': (np.maximum(o, c) + w[0]) * t, 'low': (np.minimum(o, c) - w[1]) * t, 'close': c * t, 'trade_date': pd.Timestamp(d)}, index=idx))
    return frame(pd.concat(parts), root)

