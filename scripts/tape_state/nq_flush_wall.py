"""NQ: big resting orders around a fast flush (design: docs/NQ_FLUSH_WALL_EXPLORE_20261216.md + A1, written before any outcome). Described, no verdict.
Inputs: v3 1-s best bid / ask (scratch/tape_state/wall_age/v3/NQ) and the 10-s max-size-by-price grid (scratch/tape_state/wall_chart/NQ, 100 levels per side).
Flush = 3-min move (1-s mid vs its max / min over the prior 180 s) >= F, F = 95th pct of |3-min moves| (sampled each minute) over the prior 20 day-files; one event per 15 min per side.
TURN wall: a bid (drop) / offer (rise) at or beyond the running extreme, within 8 ticks of it, >= 8x the median non-empty level within 20 ticks in that 10-s slot, in >= 2 slots
within 120 s of the flush; known at the end of its 2nd slot (entry, turn side). PUSH wall (A1): an offer above a drop / bid under a rise, 8-60 ticks from the mid, same size rule,
appearing in >= 2 separate runs of slots (a flash) between 60 s before and 120 s after the flush; known at the end of the 2nd run's first slot (entry, with the move).
No-wall flushes = the control, entered at the median lag of the wall entries. Outcome: first passage +/- 0.75 U within 30 min on the 1-s mid (U = median 30-min NQ range over the
prior 48 half-hours of stitched bars), $ per MNQ after $4.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/tape_state/nq_flush_wall.py [selftest]"""
import glob
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wall_age_map as M  # noqa: E402
from wall_chart_grid import OUT as GOUT  # noqa: E402

TK = 0.25; SL = 10_000_000; HZ = 1_800; K = 0.75; NEAR_X, NB, RATIO = 8, 20, 8.0; PUSH_LO, PUSH_HI = 8, 60; GAP = 15 * 60
OUTD = os.path.join(M.ROOT, 'scratch', 'tape_state', 'nq_flush_wall'); EXPLORE_END = '2026-10-30'   # A7: Nov-Dec held back


def days():
    out = []
    for p in sorted(glob.glob(os.path.join(M.OUT, 'NQ', '*.npz'))):
        d = os.path.basename(p)[:10]; g = os.path.join(GOUT, 'NQ', f'{d}.npz')
        if os.path.exists(g): out.append((d, p, g))
    return out


def mid_series(p):
    z = np.load(p); ok = (z['s_bb'] > 0) & (z['s_ba'] > z['s_bb'])
    return (z['s_t'][ok] // 1_000_000).astype(np.int64), (z['s_bb'][ok].astype(np.float64) + z['s_ba'][ok]) / 2.0 + int(z['base']), int(z['base'])


def moves3(ts, m):
    s = pd.Series(m, index=ts); s = s[~s.index.duplicated()]; full = s.reindex(np.arange(ts[0], ts[-1] + 1)).ffill()
    return full


def unit_series():
    b = pd.read_parquet(os.path.join(M.ROOT, 'scratch', 'stat_model', 'stitched_1m_NQ.parquet'), columns=['high', 'low'], filters=[('trade_date', '>=', pd.Timestamp('2026-06-01'))])
    us = ((b.index - M.EPOCH).total_seconds().astype('int64') * 1_000_000); hh = 1_800_000_000
    return (b.high.groupby(us // hh).max() - b.low.groupby(us // hh).min()) / TK


def unit_at(H, t_s):
    prior = H[H.index < (t_s * 1_000_000) // 1_800_000_000].tail(48); return float(prior.median()) if len(prior) >= 24 else np.nan


def grid_frame(g, base):
    z = np.load(g); r = z['rows'].astype(np.int64)
    return pd.DataFrame({'slot': z['slot_t'][r[:, 0]] // 1_000_000, 'side': r[:, 1], 'L': r[:, 2] + base, 'q': r[:, 3]})


def big_levels(G, s0, s1, side):
    """Rows (slot start s, L, q, ratio) where a level on `side` is >= RATIO x the median non-empty level within NB ticks, slots in [s0, s1)."""
    X = G[(G.slot >= s0) & (G.slot < s1) & (G.side == side) & (G.q > 0)]; out = []
    for s, x in X.groupby('slot'):
        L = x.L.values; q = x.q.values.astype(float); o = np.argsort(L); L, q = L[o], q[o]
        for i in np.where(q >= RATIO)[0]:
            lo, hi = np.searchsorted(L, L[i] - NB), np.searchsorted(L, L[i] + NB, 'right'); nb = np.r_[q[lo:i], q[i + 1:hi]]
            if len(nb) >= 5 and q[i] >= RATIO * np.median(nb): out.append((s, L[i], q[i], q[i] / np.median(nb)))
    return pd.DataFrame(out, columns=['slot', 'L', 'q', 'ratio'])


def first_passage(full, t, sg, k):
    x0 = full.get(t, np.nan)
    if not np.isfinite(x0): return None
    w = sg * (full.loc[t + 1:t + HZ].values - x0); up = np.where(w >= k)[0]; dn = np.where(w <= -k)[0]
    a = up[0] if len(up) else 10**9; b = dn[0] if len(dn) else 10**9
    if a < b: return 1, k
    if b < a: return -1, -k
    return 0, float(w[-1]) if len(w) else 0.0


def scan(D, H, F):
    rows = []
    for d, p, g in D:
        if d not in F or not np.isfinite(F[d]): continue
        ts, m, base = mid_series(p); full = moves3(ts, m); hi3 = full.rolling(180, min_periods=60).max(); lo3 = full.rolling(180, min_periods=60).min()
        G = grid_frame(g, base); last = {+1: -10**12, -1: -10**12}
        for side_mv, dev in ((-1, full - hi3), (+1, full - lo3)):   # -1 = a drop (fall from the 3-min high), +1 = a rise
            hit = dev.index[(side_mv * dev.values) >= F[d]]
            for te in hit:
                if te - last[side_mv] < GAP: continue
                last[side_mv] = te
                ext_path = full.loc[te:te + 120]; run_ext = ext_path.cummin() if side_mv == -1 else ext_path.cummax()
                # TURN: bids under a drop (side 0) / offers over a rise (side 1), at or beyond the running extreme within NEAR_X ticks, >= 2 slots
                tside = 0 if side_mv == -1 else 1; s0 = (te // 10) * 10
                B = big_levels(G, s0, te + 120, tside); tw = None; tq = tr = np.nan
                if len(B):
                    B['ext'] = [run_ext.loc[:s + 9].iloc[-1] if len(run_ext.loc[:s + 9]) else np.nan for s in B.slot]
                    dist = (B.ext - B.L) if side_mv == -1 else (B.L - B.ext); B = B[(dist >= 0) & (dist <= NEAR_X)]
                    for L, x in B.groupby('L'):
                        if len(x) >= 2:
                            c = int(x.slot.iloc[1]) + 10
                            if tw is None or c < tw: tw, tq, tr = c, float(x.q.max()), float(x.ratio.max())
                # PUSH: offers above a drop (side 1) / bids under a rise (side 0), PUSH_LO-PUSH_HI ticks from the mid, >= 2 separate appearances
                pside = 1 - tside; P = big_levels(G, s0 - 60, te + 120, pside); pw = None; pq = np.nan
                if len(P):
                    mids = full.reindex(P.slot.values + 9).values; dist = (P.L.values - mids) if side_mv == -1 else (mids - P.L.values)
                    P = P[(dist >= PUSH_LO) & (dist <= PUSH_HI)]
                    for L, x in P.groupby('L'):
                        sl = np.sort(x.slot.unique()); runs = np.r_[0, np.where(np.diff(sl) > 10)[0] + 1]
                        if len(runs) >= 2:
                            c = int(sl[runs[1]]) + 10
                            if c >= te and (pw is None or c < pw): pw, pq = c, float(x.q.max())
                u = unit_at(H, te); et = (M.EPOCH + pd.Timedelta(seconds=int(te))).tz_convert('America/New_York'); mn = et.hour * 60 + et.minute
                rows.append(dict(date=d, te=int(te), move=side_mv, F=F[d], U=u, tw=tw, tq=tq, tratio=tr, pw=pw, pq=pq,
                                 sess='close' if 950 <= mn < 970 else ('rth' if 570 <= mn < 960 else 'globex'), _full=full))
    return rows


def outcomes(rows):
    lag_t = int(np.nanmedian([r['tw'] - r['te'] for r in rows if r['tw'] is not None] or [60])); lag_p = int(np.nanmedian([r['pw'] - r['te'] for r in rows if r['pw'] is not None] or [30]))
    out = []
    for r in rows:
        full, k = r.pop('_full'), K * r['U']
        if not np.isfinite(k): continue
        t1 = r['tw'] if r['tw'] is not None else r['te'] + lag_t; o1 = first_passage(full, t1, -r['move'], k)            # turn side = against the flush
        t2 = r['pw'] if r['pw'] is not None else r['te'] + lag_p; o2 = first_passage(full, t2, r['move'], k)             # push side = with the flush
        out.append(dict(r, turn_wall=r['tw'] is not None, push_wall=r['pw'] is not None, fp_turn=o1[0] if o1 else np.nan, usd_turn=(o1[1] / TK * 0.5 - 4) if o1 else np.nan,
                        fp_push=o2[0] if o2 else np.nan, usd_push=(o2[1] / TK * 0.5 - 4) if o2 else np.nan, lag_t=lag_t, lag_p=lag_p))
    return pd.DataFrame(out)


def thresholds(D):
    samp = {}
    for d, p, g in D:
        ts, m, _ = mid_series(p); full = moves3(ts, m); x = full.values; samp[d] = np.abs(x[180::60] - x[:-180:60][:len(x[180::60])])
    ds = sorted(samp); F = {}
    for i, d in enumerate(ds):
        prior = [samp[e] for e in ds[max(0, i - 20):i]]
        F[d] = float(np.percentile(np.concatenate(prior), 95)) if len(prior) >= 10 else np.nan
    return F


def describe(T):
    print(f'flush events {len(T)} over {T.date.nunique()} days (F median {T.F.median():.0f} ticks, U median {T.U.median():.0f} ticks); turn walls {int(T.turn_wall.sum())}, push walls {int(T.push_wall.sum())}; '
          f'control entry lags: turn {T.lag_t.iloc[0]} s, push {T.lag_p.iloc[0]} s')
    for lab, m in (('all', T.date.notna()), ('16:00 close (15:50-16:10)', T.sess == 'close'), ('other RTH', T.sess == 'rth'), ('Globex', T.sess == 'globex'),
                   ('drops', T.move == -1), ('rises', T.move == 1)):
        X = T[m]
        if not len(X): continue
        a, b = X[X.turn_wall], X[~X.turn_wall]; c, e = X[X.push_wall], X[~X.push_wall]
        print(f'  {lab:28s} TURN wall {a.fp_turn.mean():+.3f} n {len(a):4d} ${a.usd_turn.mean():+7.2f} | no wall {b.fp_turn.mean():+.3f} n {len(b):4d} || '
              f'PUSH wall {c.fp_push.mean():+.3f} n {len(c):4d} ${c.usd_push.mean():+7.2f} | no wall {e.fp_push.mean():+.3f} n {len(e):4d}')
    a = T[T.turn_wall]
    if len(a) >= 9:
        a = a.assign(tt=pd.qcut(a.tratio, 3, labels=['small', 'mid', 'large']))
        print('  TURN wall by size vs neighbours:', ', '.join(f'{k} {g.fp_turn.mean():+.3f} ({len(g)})' for k, g in a.groupby('tt', observed=True)))
    dd = T.groupby('date').apply(lambda x: pd.Series({'w': x[x.turn_wall].fp_turn.mean(), 'c': x[~x.turn_wall].fp_turn.mean()})).dropna()
    print(f'  TURN days with both: wall ahead {int((dd.w > dd.c).sum())}/{len(dd)}')


if __name__ == '__main__':
    D = days()
    if sys.argv[1:2] == ['selftest']:
        D = [x for x in D if x[0] in ('2026-12-15',)] or D[-1:]
        print('selftest on', [x[0] for x in D], '(counts only; F fixed at 120 ticks for the test)')
        rows = scan(D, unit_series(), {D[0][0]: 120.0})
        for r in rows: r.pop('_full'); print({k: r[k] for k in ('te', 'move', 'tw', 'tq', 'tratio', 'pw', 'pq', 'sess')})
        sys.exit(0)
    F = thresholds(D); D = [x for x in D if x[0] <= EXPLORE_END]; print('explore days with grid + 1-s:', len(D), D[0][0], '..', D[-1][0])
    rows = scan(D, unit_series(), F); T = outcomes(rows)
    os.makedirs(OUTD, exist_ok=True); T.to_parquet(os.path.join(OUTD, 'events.parquet')); describe(T)
