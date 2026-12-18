"""FLASH LINES (design: docs/NQ_FLUSH_WALL_EXPLORE_20261216.md A9, written before any outcome). The user 12-16: not single flashes but a PRICE that flashes again and again
(a line / wall), which price later comes back to as support or resistance; more weight when it sits on a known market level.
Stage 1 (numba replay, same book rebuild as book_signatures.py): every 0.1 s, a price within 60 ticks of the best on its side is BIG when its size >= 3x the median non-empty
level within 20 ticks on that side; a SHOWING = BIG on >= 3 consecutive reads (a > 1 s gap starts a new one). Stored per showing: side, price, start, end, peak ratio.
Stage 2: LINE = >= 3 showings at p +- 1 tick started in the prior 30 min. RETEST = price >= AWAY ticks from p, then within 2 ticks. Outcomes: HOLD (H pts back before H through,
30 min), DIR (points with the side at 300 s, no stop), $ (symmetric bracket H from entry, 30-min clock). Controls: 0-flash prices (known levels and 300 random prices a day).
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/tape_state/flash_lines.py scan ROOT [DATES] | describe ROOT | check"""
import os
import struct
import sys

import numpy as np
import pandas as pd
from numba import njit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wall_age_map as M  # noqa: E402
from book_signatures import SIZE, STEP, _best_bid, _best_ask, _med, _ratio, EXPLORE_END  # noqa: E402

W = 60; RBIG = 3.0; MINREADS = 3; MAXFL = 2_000_000
OUT = os.path.join(M.ROOT, 'scratch', 'tape_state', 'flash_lines')
PAR = {'NQ': dict(away=20, near=2, H=10.0, usd=2.0, cost=2.0, bow=4.0, thru=2.0, sthru=3.0, rnd=(100.0, 50.0)),
       'ES': dict(away=8, near=2, H=3.0, usd=5.0, cost=4.5, bow=1.0, thru=0.5, sthru=0.75, rnd=(50.0, 25.0)),   # A11
       'CL': dict(away=4, near=1, H=0.08, usd=100.0, cost=2.0, bow=0.03, thru=0.02, sthru=0.02, rnd=(1.0, 0.5)),   # A13: NQ distances x (median 5-min range ratio), MCL
       'GC': dict(away=9, near=1, H=1.8, usd=10.0, cost=2.0, bow=0.7, thru=0.4, sthru=0.5, rnd=(50.0, 25.0))}      # A13, MGC
UNIT = {'NQ': '/MNQ', 'ES': '/MES', 'CL': '/MCL', 'GC': '/MGC'}; IVSYM = {'NQ': 'VXN', 'ES': 'VIX', 'CL': 'OVX', 'GC': 'GVZ'}
DEPTH_DIR = '/mnt/c/SierraChart-DTC/Data/MarketDepthData'


def front_file(root, d):
    """A13: CL / GC use only the front contract's depth file (the stitched bars' contract for that trade date, file >= 50 MB)."""
    import glob
    f = pd.read_csv(os.path.join(OUT, f'front_{root}.csv')); r = f[f.d == d]
    if r.empty: return None
    c = glob.glob(os.path.join(DEPTH_DIR, f'{r.front.iloc[0]}*.{d}.depth'))
    return max(c, key=os.path.getsize) if c else None
LOOKBACK = 1800; NRAND = 300
TIMED = {'ONH': 570, 'ONL': 570, 'DAILY_OPEN': 570, 'OR5_HIGH': 575, 'OR5_LOW': 575, 'OR15_HIGH': 585, 'OR15_LOW': 585, 'OR30_HIGH': 600, 'OR30_LOW': 600,
         'IB_HIGH': 630, 'IB_LOW': 630}   # ET minute from which the level is known (RTH only); every other listed level is known for the whole session


@njit(cache=True)
def _close(FR, st, side, X, ons, seen, pk, pq):
    n = int(st[4])
    if seen - ons >= (MINREADS - 1) * STEP and n < FR.shape[0]:
        FR[n, 0] = side; FR[n, 1] = X; FR[n, 2] = ons; FR[n, 3] = seen; FR[n, 4] = int(pk * 100); FR[n, 5] = pq; st[4] += 1


@njit(cache=True)
def record(t, cmd, fl, tk, q, B, A, TB, TA, st, s1, on, ons, seen, pk, pq, FR):
    """st: [in_batch, bb, ba, next_snap, n_fl, n_sec, last_sec]. s1 rows per second: [sec, bb_open, ba_open, bb_min, ba_max]."""
    tmp = np.empty(40, np.int64); tmp2 = np.empty(41, np.int64)
    for i in range(len(t)):
        now = t[i]
        if st[3] == 0: st[3] = (now // STEP + 1) * STEP
        while now >= st[3]:
            ts = st[3]; st[3] += STEP
            if st[0] == 1: continue
            bb = _best_bid(B, int(st[1])); ba = _best_ask(A, int(st[2]))
            if bb <= 0 or ba >= SIZE - 1 or ba <= bb: continue
            st[1] = bb; st[2] = ba; sec = ts // 1_000_000
            if sec != st[6]:
                if st[5] < s1.shape[0]:
                    r = int(st[5]); s1[r, 0] = sec; s1[r, 1] = bb; s1[r, 2] = ba; s1[r, 3] = bb; s1[r, 4] = ba; st[5] += 1
                st[6] = sec
            else:
                r = int(st[5]) - 1
                if r >= 0:
                    if bb < s1[r, 3]: s1[r, 3] = bb
                    if ba > s1[r, 4]: s1[r, 4] = ba
            medB = _med(B, bb, -1, tmp); medA = _med(A, ba, 1, tmp)
            if medB <= 0 or medA <= 0: continue
            for side in range(2):
                Bk = B if side == 0 else A; med = medB if side == 0 else medA; best = bb if side == 0 else ba
                for d in range(W):
                    X = best - d if side == 0 else best + d
                    if X <= 1 or X >= SIZE - 1: continue
                    qx = Bk[X]
                    ratio = _ratio(Bk, X, qx, med, tmp2) if qx > 0 else 0.0
                    if ratio >= RBIG:
                        if on[side, X] == 1 and ts - seen[side, X] > 1_000_000:
                            _close(FR, st, side, X, ons[side, X], seen[side, X], pk[side, X], pq[side, X]); on[side, X] = 0
                        if on[side, X] == 0:
                            on[side, X] = 1; ons[side, X] = ts; pk[side, X] = ratio; pq[side, X] = qx
                        else:
                            if ratio > pk[side, X]: pk[side, X] = ratio
                            if qx > pq[side, X]: pq[side, X] = qx
                        seen[side, X] = ts
                    elif on[side, X] == 1:
                        _close(FR, st, side, X, ons[side, X], seen[side, X], pk[side, X], pq[side, X]); on[side, X] = 0
        c = cmd[i]; ix = tk[i]
        if c == 1:
            st[0] = 1; TB[:] = 0; TA[:] = 0
            continue
        if 0 <= ix < SIZE:
            if st[0] == 1:
                if c == 2 or c == 4: TB[ix] = q[i]
                elif c == 3 or c == 5: TA[ix] = q[i]
                elif c == 6: TB[ix] = 0
                elif c == 7: TA[ix] = 0
            else:
                if c == 2 or c == 4: B[ix] = q[i]
                elif c == 3 or c == 5: A[ix] = q[i]
                elif c == 6: B[ix] = 0
                elif c == 7: A[ix] = 0
        if st[0] == 1 and (fl[i] & 1):
            B[:] = TB; A[:] = TA; st[0] = 0


def replay(root, path, t0=None, t1=None):
    """-> flashes DataFrame (side 0 bid / 1 ask, X absolute ticks, t0/t1 us, peak ratio), per-second array [sec, bb, ba, bb_min, ba_max] absolute ticks, tick size."""
    with open(path, 'rb') as f: _m, hs, rs, _v = struct.unpack('<4sIII', f.read(16))
    mm = np.memmap(path, dtype=M.REC, mode='r', offset=hs); sc = M.scale_of(root, path); tick = M.TICK[root]
    px0 = float(np.median(mm['px'][:200_000][mm['px'][:200_000] > 0])) / sc; base = int(round(px0 / tick)) - SIZE // 2
    a0 = 0 if t0 is None else max(0, int(np.searchsorted(mm['t'], t0)) - 2_000_000); a1 = len(mm) if t1 is None else int(np.searchsorted(mm['t'], t1))
    B = np.zeros(SIZE, np.int64); A = np.zeros(SIZE, np.int64); TB = np.zeros(SIZE, np.int64); TA = np.zeros(SIZE, np.int64); st = np.zeros(8, np.int64)
    s1 = np.zeros((100_000, 5), np.int64); FR = np.zeros((MAXFL, 6), np.int64)
    on = np.zeros((2, SIZE), np.int64); ons = np.zeros((2, SIZE), np.int64); seen = np.zeros((2, SIZE), np.int64); pk = np.zeros((2, SIZE), np.float64); pq = np.zeros((2, SIZE), np.int64)
    for a in range(a0, a1, 5_000_000):
        ch = mm[a:min(a + 5_000_000, a1)]; tk = (np.rint(ch['px'].astype(np.float64) / sc / tick) - base).astype(np.int64); tk[ch['px'] <= 0] = -1
        record(np.ascontiguousarray(ch['t']), np.ascontiguousarray(ch['cmd']), np.ascontiguousarray(ch['fl']), tk, np.ascontiguousarray(ch['q']).astype(np.int64),
               B, A, TB, TA, st, s1, on, ons, seen, pk, pq, FR)
    for side in range(2):
        for X in np.where(on[side] == 1)[0]: _close(FR, st, side, X, ons[side, X], seen[side, X], pk[side, X], pq[side, X])
    F = pd.DataFrame(FR[:int(st[4])], columns=['side', 'X', 't0', 't1', 'pk100', 'lots']); F['X'] += base
    S = s1[:int(st[5])].copy(); S[:, 1:] += base
    if t0 is not None: F = F[F.t1 >= t0]
    return F.sort_values('t0').reset_index(drop=True), S, tick


@njit(cache=True)
def _touches(ba_hi, bb_lo, ba0, bb0, p, away, near):
    """Retests of price p (ticks) on the 1-s grid: armed once the ask is <= p - away (price below) or the bid >= p + away (above); fires the first second the high ask comes
    within `near` of p from below (resistance, side -1 = SHORT) or the low bid from above (support, +1 = LONG); then re-arms only after going away again."""
    out = np.empty((4096, 2), np.int64); n = 0; state = 0
    for i in range(len(ba0)):
        if state == 1 and ba_hi[i] >= p - near:
            if n < 4096: out[n, 0] = i; out[n, 1] = -1; n += 1
            state = 0
        elif state == -1 and bb_lo[i] <= p + near:
            if n < 4096: out[n, 0] = i; out[n, 1] = 1; n += 1
            state = 0
        if ba0[i] <= p - away: state = 1
        elif bb0[i] >= p + away: state = -1
    return out[:n]


@njit(cache=True)
def _outcome(i, sg, p, H, bb0, ba0, bb_lo, ba_hi, mid, tick1, clock):
    """HOLD (1 / 0 / -1 unresolved, resolve index) from the line; bracket points from entry at second i+1 (ask + 1 tick long, bid - 1 tick short), stop checked first."""
    n = len(mid); j0 = i + 1
    if j0 >= n: return -1, -1, np.nan
    hold = -1; hix = -1
    for j in range(j0, min(n, j0 + clock)):
        dm = sg * (mid[j] - p)
        if dm >= H: hold = 1; hix = j; break
        if dm <= -H: hold = 0; hix = j; break
    x0 = ba0[j0] + tick1 if sg == 1 else bb0[j0] - tick1; tg = x0 + sg * H; sp = x0 - sg * H; pnl = np.nan
    for j in range(j0 + 1, min(n, j0 + clock)):
        if sg == 1:
            if bb_lo[j] <= sp: pnl = (sp - tick1) - x0; break
            if ba_hi[j] - tick1 >= tg: pnl = tg - x0; break
        else:
            if ba_hi[j] >= sp: pnl = x0 - (sp + tick1); break
            if bb_lo[j] + tick1 <= tg: pnl = x0 - tg; break
    if np.isnan(pnl):
        k = min(n - 1, j0 + clock - 1); pnl = sg * (mid[k] - x0)
    return hold, hix, pnl


@njit(cache=True)
def _bow(i, sg, p, mid, sec, bow, thru, win):
    """A11 bow-away: after the retest at second i, the first second within `win` s where the mid is >= bow ticks back on the approach side of p, unless it first went > thru
    ticks through p. -> index or -1."""
    for j in range(i + 1, len(mid)):
        if sec[j] - sec[i] > win: return -1
        dm = sg * (mid[j] - p)
        if dm < -thru: return -1
        if dm >= bow: return j
    return -1


@njit(cache=True)
def _bracket(j0, sg, up, dn, bb0, ba0, bb_lo, ba_hi, mid, sec, tick1, clock):
    """Entry the second after j0 at ask + 1 tick (long) / bid - 1 tick (short); target up ticks, stop dn ticks from entry (dn < 0 = stop given as the absolute price -dn); stop
    checked first each second; exit at the mid after `clock` s. -> (pnl ticks, entry price ticks)."""
    j = j0 + 1
    if j >= len(mid): return np.nan, np.nan
    x0 = ba0[j] + tick1 if sg == 1 else bb0[j] - tick1
    sp = -dn if dn < 0 else x0 - sg * dn
    tg = x0 + sg * up if up > 0 else x0 + sg * 2.0 * abs(x0 - sp)
    for k in range(j + 1, len(mid)):
        if sec[k] - sec[j] > clock: return sg * (mid[k - 1] - x0), x0
        if sg == 1:
            if bb_lo[k] <= sp: return (sp - tick1) - x0, x0
            if ba_hi[k] - tick1 >= tg: return tg - x0, x0
        else:
            if ba_hi[k] >= sp: return x0 - (sp + tick1), x0
            if bb_lo[k] + tick1 <= tg: return x0 - tg, x0
    return sg * (mid[len(mid) - 1] - x0), x0


def known_levels(root):
    f = os.path.join(OUT, f'known_levels_{root.lower()}.csv')
    return pd.read_csv(f) if os.path.exists(f) else pd.DataFrame(columns=['trade_date', 'name', 'price'])


def events_for_day(root, d, F, S, tick, KL, seed=11):
    P = PAR[root]; away, near = P['away'], P['near']; H = P['H'] / tick
    sec = S[:, 0]; bb0 = S[:, 1].astype(np.float64); ba0 = S[:, 2].astype(np.float64); bb_lo = S[:, 3].astype(np.float64); ba_hi = S[:, 4].astype(np.float64)
    mid = (bb0 + ba0) / 2.0
    et = (M.EPOCH + pd.to_timedelta(sec, unit='s')).tz_convert('America/New_York'); emin = np.asarray(et.hour * 60 + et.minute)
    tdate = np.asarray((et + pd.Timedelta(hours=6)).strftime('%Y-%m-%d'))
    # candidates: flash prices, known levels, random prices
    cand = {int(x): set() for x in np.unique(F.X.values)}
    lv = KL[KL.trade_date.isin(set(tdate))]
    for r in lv.itertuples():
        x = int(round(r.price / tick)); cand.setdefault(x, set()).add((r.trade_date, r.name))
    rng = np.random.default_rng(seed + int(d.replace('-', '')))
    lo, hi = int(bb0.min()), int(ba0.max())
    for x in rng.integers(lo, hi + 1, NRAND): cand.setdefault(int(x), set())
    Ft0 = {}; FL = {}
    for x, g in F.groupby('X'):
        g = g.sort_values('t0'); Ft0[int(x)] = g.t0.values // 1_000_000; FL[int(x)] = (g.t0.values // 1_000_000, g.t1.values // 1_000_000, g.lots.values, g.pk100.values)
    rows = []
    for p, kn in cand.items():
        T = _touches(ba_hi, bb_lo, ba0, bb0, float(p), away, near)
        if len(T) == 0: continue
        fl = np.sort(np.concatenate([Ft0.get(p + k, np.empty(0, np.int64)) for k in (-1, 0, 1)]))
        Ts = sec[T[:, 0]]
        for k_, (i, sg) in enumerate(T):
            s = sec[i]; appr = int(np.sum((Ts[:k_] >= s - 3600))) + 1; nfl = int(np.searchsorted(fl, s) - np.searchsorted(fl, s - LOOKBACK))
            last = s - fl[np.searchsorted(fl, s) - 1] if np.searchsorted(fl, s) > 0 else -1
            known = []
            for (td, nm) in kn:
                if td == tdate[i] and (nm not in TIMED or (570 <= emin[i] < 960 and emin[i] >= TIMED[nm])): known.append(nm)
            rows.append((int(i), int(sg), int(p), nfl, int(last), ';'.join(known), appr))
    if not rows: return pd.DataFrame()
    E = pd.DataFrame(rows, columns=['i', 'sg', 'p', 'nfl', 'last_fl_s', 'known_at', 'appr']).sort_values(['i', 'p']).reset_index(drop=True)
    # a known level in effect within 4 ticks of p at that second
    E['known4'] = False; ti = tdate[E.i.values]; em = emin[E.i.values]
    for r in lv.itertuples():
        x = int(round(r.price / tick)); ok = (ti == r.trade_date) & (np.abs(E.p.values - x) <= 4)
        if r.name in TIMED: ok &= (em >= TIMED[r.name]) & (em < 960)
        E.loc[ok, 'known4'] = True
    # standout: flashes at p (+-1 tick) vs the same count at the neighbouring prices 2-20 ticks away (the bright line against its background), same 30 min
    nb = np.zeros(len(E)); keys = np.array(sorted(Ft0)); cnt = lambda x, s_: (np.searchsorted(Ft0[x], s_) - np.searchsorted(Ft0[x], s_ - LOOKBACK)) if x in Ft0 else 0
    for n, r in enumerate(E.itertuples()):
        s_ = sec[r.i]; lo_, hi_ = np.searchsorted(keys, r.p - 20), np.searchsorted(keys, r.p + 21)
        tot = sum(cnt(int(x), s_) for x in keys[lo_:hi_] if abs(int(x) - r.p) >= 2)
        nb[n] = 3.0 * tot / 38.0
    E['nb3'] = nb; E['standout'] = E.nfl / (nb + 1.0)
    # one event per neighbourhood (non-max suppression): strongest first (flashes, then known level); drop any later touch on the same side within 4 ticks and 10 s of a kept one;
    # the kept touch is flagged known if any touch it absorbed sat on a known level
    E = E.sort_values(['nfl', 'known4', 'i'], ascending=[False, False, True]).reset_index(drop=True)
    kept = {}; keep = np.zeros(len(E), bool); kany = np.zeros(len(E), bool); owner = {}
    for n, r in enumerate(E.itertuples()):
        hit = -1
        for bk in (r.i // 10 - 1, r.i // 10, r.i // 10 + 1):
            for m in kept.get((r.sg, bk), ()):
                if abs(E.p.iat[m] - r.p) <= 4 and abs(E.i.iat[m] - r.i) <= 10: hit = m; break
            if hit >= 0: break
        if hit < 0: keep[n] = True; kany[n] = r.known4; kept.setdefault((r.sg, r.i // 10), []).append(n)
        elif r.known4: kany[hit] = True
    E['k_any'] = kany; E = E[keep].copy()
    out = [_outcome(int(r.i), int(r.sg), float(r.p), H, bb0, ba0, bb_lo, ba_hi, mid, 1.0, 1800) for r in E.itertuples()]
    E['hold'] = [o[0] for o in out]; E['hold_ix'] = [o[1] for o in out]; E['br_pts'] = [o[2] * tick for o in out]
    j0 = np.minimum(E.i.values + 1, len(mid) - 1); j3 = np.searchsorted(sec, sec[j0] + 300, 'right') - 1
    E['dir300'] = E.sg.values * (mid[j3] - mid[j0]) * tick; E.loc[sec[j0] + 300 > sec[-1], 'dir300'] = np.nan
    E['usd'] = E.br_pts * P['usd'] - P['cost']
    E['sec'] = sec[E.i.values]; E['emin'] = emin[E.i.values]; E['tdate'] = tdate[E.i.values]; E['date'] = d; E['tick'] = tick; E['px'] = E.p * tick
    E['sess'] = np.where((E.emin >= 950) & (E.emin < 970), 'close', np.where((E.emin >= 570) & (E.emin < 960), 'rth', 'globex'))
    # earlier HELD retests of the same line (+- 1 tick) that resolved before this touch, same day
    E = E.sort_values('i').reset_index(drop=True); hb = np.zeros(len(E), np.int64)
    rs = E[E.hold == 1][['p', 'hold_ix']].values
    for n, r in enumerate(E.itertuples()):
        if len(rs): hb[n] = int(((np.abs(rs[:, 0] - r.p) <= 1) & (rs[:, 1] < r.i)).sum())
    E['held_before'] = hb
    # A11: flash size, bow-away entry, exits, re-flash, round numbers, speed
    bow, thru, sthru = P['bow'] / tick, P['thru'] / tick, P['sthru'] / tick
    mx_l = np.zeros(len(E)); mx_r = np.zeros(len(E)); ent = np.full(len(E), -1); rfl = np.zeros(len(E), bool)
    for n, r in enumerate(E.itertuples()):
        s_ = sec[r.i]; parts = [FL[x] for x in (r.p - 1, r.p, r.p + 1) if x in FL]
        if parts:
            t0_ = np.concatenate([a[0] for a in parts]); t1_ = np.concatenate([a[1] for a in parts]); lt = np.concatenate([a[2] for a in parts]); pk_ = np.concatenate([a[3] for a in parts])
            w = (t0_ < s_) & (t0_ >= s_ - LOOKBACK)
            if w.any(): mx_l[n] = lt[w].max(); mx_r[n] = pk_[w].max() / 100.0
        j = _bow(int(r.i), int(r.sg), float(r.p), mid, sec, bow, thru, 120)
        ent[n] = j
        if j >= 0 and parts: rfl[n] = bool(((t1_ >= s_) & (t0_ <= sec[j])).any())
    E['max_lots'] = mx_l; E['max_ratio'] = mx_r; E['entry_i'] = ent; E['reflash'] = rfl
    sc_, st_, d3 = [], [], []
    for r in E.itertuples():
        if r.entry_i < 0: sc_.append(np.nan); st_.append(np.nan); d3.append(np.nan); continue
        a, _ = _bracket(int(r.entry_i), int(r.sg), H, H, bb0, ba0, bb_lo, ba_hi, mid, sec, 1.0, 1800); sc_.append(a * tick)
        sp = float(r.p) - r.sg * sthru
        b, x0 = _bracket(int(r.entry_i), int(r.sg), 0.0, -sp, bb0, ba0, bb_lo, ba_hi, mid, sec, 1.0, 1800); st_.append(b * tick)
        j1 = min(int(r.entry_i) + 1, len(mid) - 1); j3_ = np.searchsorted(sec, sec[j1] + 300, 'right') - 1
        d3.append(np.nan if sec[j1] + 300 > sec[-1] else r.sg * (mid[j3_] - mid[j1]) * tick)
    E['scalp_pts'] = sc_; E['struct_pts'] = st_; E['e_dir300'] = d3
    E['usd_scalp'] = E.scalp_pts * P['usd'] - P['cost']; E['usd_struct'] = E.struct_pts * P['usd'] - P['cost']
    pxp = E.p.values * tick; r100, r50 = P['rnd']
    E['round100'] = np.abs(pxp - np.round(pxp / r100) * r100) <= 4 * tick
    E['round50'] = (~E.round100) & (np.abs(pxp - np.round(pxp / r50) * r50) <= 4 * tick)
    k60 = np.searchsorted(sec, sec[E.i.values] - 60); E['speed60'] = np.abs(mid[E.i.values] - mid[np.maximum(k60, 0)]) * tick
    return E


def scan_day(args):
    root, d = args
    out = os.path.join(OUT, root, f'{d}.parquet')
    if os.path.exists(out): return d, 'cached'
    path = front_file(root, d) if root in ('CL', 'GC') else M.files_for(root, d)
    if not path or os.path.getsize(path) < (1e8 if root == 'ES' else 5e7 if root in ('CL', 'GC') else 2e7): return d, 'missing/small'
    F, S, tick = replay(root, path)
    os.makedirs(os.path.dirname(out), exist_ok=True); F.to_parquet(out.replace('.parquet', '.flashes.parquet'))
    E = events_for_day(root, d, F, S, tick, known_levels(root))
    if E.empty: return d, 'no events'
    E.to_parquet(out); np.save(out.replace('.parquet', '.S.npy'), S); return d, f'{len(F)} showings, {len(E)} retests'


def explore_days(root):
    if root in ('CL', 'GC'):
        f = pd.read_csv(os.path.join(OUT, f'front_{root}.csv')); return sorted(f[(f['size'] >= 5e7) & (f.d <= EXPLORE_END)].d.tolist())
    if root == 'ES':
        import glob
        return sorted({m for m in (os.path.basename(f).split('.')[-2] for f in glob.glob('/mnt/c/SierraChart-DTC/Data/MarketDepthData/ESZ26*.depth')) if '2026-09-14' <= m <= EXPLORE_END})
    import glob
    return sorted(d for d in (os.path.basename(p)[:10] for p in glob.glob(os.path.join(M.OUT, root, '*.npz'))) if d <= EXPLORE_END)


def _load(root):
    import glob
    ds = set(explore_days(root))
    fs = [f for f in sorted(glob.glob(os.path.join(OUT, root, '*.parquet'))) if not f.endswith('.flashes.parquet') and os.path.basename(f)[:10] in ds]
    E = pd.concat([pd.read_parquet(f) for f in fs], ignore_index=True)
    E['line'] = (E.nfl >= 3) & (E.standout >= 2.5); E['bg'] = E.standout < 1.0
    E['sbin'] = pd.cut(E.standout, [-1, 1, 2.5, 4, 6, 1e9], right=False, labels=['<1', '1-2.5', '2.5-4', '4-6', '6+'])
    return E


def _row(lbl, X, P):
    r = X[X.hold >= 0]
    return (f"  {lbl:40s} n {len(X):7d} days {X.date.nunique():3d}  HOLD {100 * r.hold.mean():5.1f}% (unres {100 * (X.hold < 0).mean():4.1f}%)  DIR300 {X.dir300.mean():+6.2f}"
            f"  ${'/MNQ' if P['usd'] == 2.0 else '/MES'} {X.usd.mean():+6.2f}")


def _vs(lbl, A, B):
    """day-level line minus background: HOLD points and DIR300; days ahead (DIR); t of the day differences."""
    ga = A.groupby('date').agg(h=('hold', lambda v: (v[v >= 0] == 1).mean()), d=('dir300', 'mean'), n=('hold', 'size'))
    gb = B.groupby('date').agg(h=('hold', lambda v: (v[v >= 0] == 1).mean()), d=('dir300', 'mean'))
    j = ga.join(gb, rsuffix='_b', how='inner').dropna()
    if len(j) < 5: return f'  {lbl:40s} too few days ({len(j)})'
    dh = 100 * (j.h - j.h_b); dd = j.d - j.d_b; t = lambda v: v.mean() / (v.std() / np.sqrt(len(v))) if v.std() > 0 else np.nan
    return (f'  {lbl:40s} line - background: HOLD {dh.mean():+5.1f} pts (t {t(dh):+.1f})  DIR300 {dd.mean():+5.2f} (t {t(dd):+.1f})  ahead {int((dd > 0).sum())}/{len(j)} days'
            f'  [line n {len(A)}]')


def describe(root):
    E = _load(root); P = PAR[root]; H = P['H']
    print(f"{root} flash lines: {E.date.nunique()} explore days, {len(E)} retests; HOLD = {H} pts back before {H} through (30 min); DIR300 = points with the side at 5 min, no stop;"
          f" $ = {H}-pt bracket from entry after cost")
    print('-- by standout (how much brighter than the prices around it); lines need >= 3 showings')
    for b in ['<1', '1-2.5', '2.5-4', '4-6', '6+']:
        X = E[(E.sbin == b) & ((E.nfl >= 3) | (b in ('<1', '1-2.5')))]; print(_row(f'standout {b}', X, P))
    print(_row('LINE (>= 3 showings, standout >= 2.5)', E[E.line], P)); print(_row('background (standout < 1)', E[E.bg], P))
    print('-- line vs background, same cell (day-level)')
    for sess in ('all', 'close', 'rth', 'globex'):
        for kn in ((None, True, False) if root == 'NQ' else (None,)):
            m = np.ones(len(E), bool) if sess == 'all' else (E.sess == sess).values
            if kn is not None: m &= (E.k_any == kn).values
            lab = f"{sess}{'' if kn is None else (' at known level' if kn else ' not at a known level')}"
            print(_vs(lab, E[m & E.line.values], E[m & E.bg.values]))
    if root == 'NQ':
        print('-- 2 x 2: flashes x known level')
        for kn in (True, False):
            for ln, nm in ((E.line, 'line'), (E.bg, 'background')):
                print(_row(f"{nm} {'AT a known level' if kn else 'no known level'}", E[ln & (E.k_any == kn)], P))
    print('-- lines by earlier held retests of the same line today (a line that has held)')
    for lo, hi in ((0, 0), (1, 1), (2, 3), (4, 999)):
        print(_row(f'held before {lo}-{hi}', E[E.line & (E.held_before >= lo) & (E.held_before <= hi)], P))
    print('-- lines by side / session')
    for sg, nm in ((1, 'support -> long'), (-1, 'resistance -> short')): print(_row(nm, E[E.line & (E.sg == sg)], P))
    for sess in ('close', 'rth', 'globex'): print(_row(f'line {sess}', E[E.line & (E.sess == sess)], P)); print(_row(f'background {sess}', E[E.bg & (E.sess == sess)], P))


def context(root, E):
    """A11 context, known before the entry: relvol15 / relrange30 from stitched 1-min bars (bar stamped at start; the last COMPLETE bar before the entry second), each over its
    same-clock median of the prior 20 sessions; VIX9D / VIX and VXN (ES: VIX) prior-close flags vs their 250-day medians."""
    b = pd.read_parquet(os.path.join(M.ROOT, 'scratch', 'stat_model', f'stitched_1m_{root}.parquet'), columns=['high', 'low', 'volume', 'trade_date'])
    b = b[b.index >= pd.Timestamp('2026-04-01', tz='UTC')].copy()
    b['vol15'] = b.volume.rolling(15, min_periods=12).sum(); b['rng30'] = b.high.rolling(30, min_periods=25).max() - b.low.rolling(30, min_periods=25).min()
    et = b.index.tz_convert('America/New_York'); b['clock'] = et.hour * 60 + et.minute; b['td'] = pd.to_datetime(b.trade_date)
    for c in ('vol15', 'rng30'):
        pv = b.pivot_table(index='td', columns='clock', values=c, aggfunc='last').sort_index()
        ref = pv.rolling(20, min_periods=10).median().shift(1).stack().rename(c + '_ref')
        b = b.join(ref, on=['td', 'clock'])
    b['relvol'] = b.vol15 / b.vol15_ref; b['relrng'] = b.rng30 / b.rng30_ref
    es = E.sec.values.astype(np.int64); j = (E.entry_i >= 0).values
    se = np.where(j, E.entry_sec.values, es) if 'entry_sec' in E else es
    key = pd.DatetimeIndex(M.EPOCH + pd.to_timedelta((se // 60) * 60 - 60, unit='s')).as_unit(b.index.unit)   # depth seconds count from Sierra's 1899-12-30 epoch
    look = b[['relvol', 'relrng']].reindex(key)
    E = E.copy(); E['relvol'] = look.relvol.values; E['relrng'] = look.relrng.values
    sys.path.insert(0, os.path.join(M.ROOT, 'scripts', 'edge_plan')); import zn_auction_concession as Z
    vix, v9 = Z.iv_close('VIX'), Z.iv_close('VIX9D'); iv = Z.iv_close(IVSYM[root])
    days = sorted(E.tdate.unique()); dd = pd.DatetimeIndex(days)
    f1 = dict(zip(days, Z.prior_flag((v9 / vix).dropna(), dd))); f2 = dict(zip(days, Z.prior_flag(iv, dd)))
    E['v9_hi'] = E.tdate.map(f1); E['iv_hi'] = E.tdate.map(f2)
    return E


def _vs2(lbl, A, B, col):
    ga = A.groupby('date')[col].mean(); gb = B.groupby('date')[col].mean(); j = pd.concat([ga, gb], axis=1, keys=['a', 'b']).dropna()
    if len(j) < 5: return f'  {lbl:44s} too few days'
    dd = j.a - j.b; t = dd.mean() / (dd.std() / np.sqrt(len(dd))) if dd.std() > 0 else np.nan
    return f'  {lbl:44s} {col}: line {A[col].mean():+6.2f} (n {A[col].notna().sum():6d})  bg {B[col].mean():+6.2f} (n {B[col].notna().sum():6d})  diff/day {dd.mean():+5.2f} t {t:+.1f}  ahead {int((dd > 0).sum())}/{len(j)}'


def describe11(root):
    E = _load(root); P = PAR[root]
    E['entry_sec'] = np.where(E.entry_i >= 0, E.sec + 0, E.sec)   # entry second ~ the retest second + bow time (bow <= 120 s); context uses the retest minute (conservative)
    E = context(root, E)
    T = E[E.entry_i >= 0].copy(); T['abin'] = pd.cut(T.appr, [0, 1, 4, 1e9], labels=['1', '2-4', '5+'])
    L, Bg = T[T.line], T[T.bg]
    unit = UNIT[root]
    print(f"{root} A11 bow-away trades: {E.date.nunique()} explore days; retests {len(E)}, bow-away entries {len(T)} (lines {len(L)}, background {len(Bg)}); $ {unit} after cost")
    def blk(title, masks):
        print('-- ' + title)
        for lbl, m in masks:
            A, B = L[m(L)], Bg[m(Bg)]
            for col in ('e_dir300', 'usd_scalp', 'usd_struct'): print(_vs2(f'{lbl}', A, B, col))
    blk('PRIMARY: approaches 2-4', [('approach 2-4', lambda X: X.abin == '2-4')])
    blk('approach number', [('approach 1', lambda X: X.abin == '1'), ('approach 5+', lambda X: X.abin == '5+')])
    blk('session (approach 2-4)', [(s_, (lambda s2: lambda X: (X.abin == '2-4') & (X.sess == s2))(s_)) for s_ in ('close', 'rth', 'globex')])
    blk('side (approach 2-4)', [('support -> long', lambda X: (X.abin == '2-4') & (X.sg == 1)), ('resistance -> short', lambda X: (X.abin == '2-4') & (X.sg == -1))])
    print('-- lines only, approach 2-4: by flash size (peak lots, terciles within session), level, re-flash, context')
    A = L[L.abin == '2-4'].copy()
    A['lot_t'] = A.groupby('sess').max_lots.transform(lambda v: pd.qcut(v.rank(method='first'), 3, labels=False))
    A['spd_t'] = A.groupby('sess').speed60.transform(lambda v: pd.qcut(v.rank(method='first'), 3, labels=False))
    A['lvl'] = np.where(A.k_any, 'known level', np.where(A.round100, '100-pt number', np.where(A.round50, '50-pt number', 'none')))
    def row(lbl, X):
        return (f'  {lbl:34s} n {len(X):6d} days {X.date.nunique():3d}  dir300 {X.e_dir300.mean():+6.2f}  scalp ${X.usd_scalp.mean():+6.2f} (win {100 * (X.scalp_pts > 0).mean():4.1f}%)'
                f'  struct ${X.usd_struct.mean():+6.2f} (win {100 * (X.struct_pts > 0).mean():4.1f}%)  |move| 5 min {X.e_dir300.abs().mean():5.1f}')
    for v, nm in ((0, 'small'), (1, 'mid'), (2, 'large')): print(row(f'size {nm} lots', A[A.lot_t == v]))
    print(f"     (lots terciles overall: {A.max_lots.quantile([1 / 3, 2 / 3]).round(0).tolist()}; top 5% >= {A.max_lots.quantile(.95):.0f})"); print(row('size top 5% lots', A[A.max_lots >= A.max_lots.quantile(.95)]))
    for v in ('known level', '100-pt number', '50-pt number', 'none'): print(row(f'level: {v}', A[A.lvl == v]))
    print(row('re-flash before entry', A[A.reflash])); print(row('no re-flash', A[~A.reflash]))
    for v, nm in ((0, 'slow'), (1, 'mid'), (2, 'fast')): print(row(f'speed 60 s {nm}', A[A.spd_t == v]))
    for c, nm in (('relvol', 'relative volume 15 min'), ('relrng', 'relative range 30 min')):
        print(row(f'{nm} > 1', A[A[c] > 1])); print(row(f'{nm} <= 1', A[A[c] <= 1]))
    for c, nm in (('v9_hi', 'VIX9D/VIX high'), ('iv_hi', IVSYM[root] + ' high')):
        print(row(nm, A[A[c] == 1])); print(row(nm.replace('high', 'low'), A[A[c] == 0]))
    print('-- background, approach 2-4, same context splits (for comparison)')
    Bq = Bg[Bg.abin == '2-4']
    for c, nm in (('relvol', 'relative volume 15 min'), ('relrng', 'relative range 30 min')):
        print(row(f'bg {nm} > 1', Bq[Bq[c] > 1])); print(row(f'bg {nm} <= 1', Bq[Bq[c] <= 1]))
    return E


def score_mark(root, d, hhmm, price):
    """The user's live mark: at d hh:mm ET, is `price` a flashing LINE (showings, standout, biggest lots), and what did every later re-approach (+- 1 tick, same day) do:
    approach number, bow-away entry, 5-min points with the side, fixed 10/10 result. Uses the day's stored scan, or replays the depth file (today's file: up to now)."""
    out = os.path.join(OUT, root, f'{d}.parquet')
    if not os.path.exists(out): print(scan_day((root, d)))
    E = pd.read_parquet(out); tick = float(E.tick.iloc[0]); p = int(round(price / tick))
    t = int((pd.Timestamp(f'{d} {hhmm}', tz='America/New_York').tz_convert('UTC') - M.EPOCH).total_seconds())
    F = pd.read_parquet(out.replace('.parquet', '.flashes.parquet')); F['s0'] = F.t0 // 1_000_000
    at = F[(F.X - p).abs() <= 1]; w = at[(at.s0 < t) & (at.s0 >= t - LOOKBACK)]
    nb = F[((F.X - p).abs() >= 2) & ((F.X - p).abs() <= 20) & (F.s0 < t) & (F.s0 >= t - LOOKBACK)]
    stand = len(w) / (3.0 * len(nb) / 38.0 + 1.0)
    print(f'{root} {price} at {d} {hhmm} ET: {len(w)} showings in the prior 30 min (bid {int((w.side == 0).sum())} / ask {int((w.side == 1).sum())}), standout {stand:.1f}x its neighbours, '
          f"biggest {int(w.lots.max()) if len(w) else 0} lots -> {'a LINE' if len(w) >= 3 and stand >= 2.5 else 'not a line by the frozen rule'}")
    R = E[((E.p - p).abs() <= 1) & (E.sec >= t)].sort_values('sec')
    for r in R.itertuples():
        tt = (M.EPOCH + pd.Timedelta(seconds=int(r.sec))).tz_convert('America/New_York').strftime('%H:%M:%S')
        side = 'support -> long' if r.sg == 1 else 'resistance -> short'
        ent = (f'bow-away entry: 5-min {r.e_dir300:+.2f} pts, 10/10 {r.usd_scalp:+.2f} $' if r.entry_i >= 0 else 'no bow-away (no trade)')
        print(f'  {tt} re-approach #{r.appr} {side:20s} showings {r.nfl:3d} standout {r.standout:4.1f}  held {"yes" if r.hold == 1 else "no" if r.hold == 0 else "?"}  {ent}')
    if R.empty: print('  no re-approach after the mark (yet)')


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[:1] == ['scan']:
        from multiprocessing import Pool
        root = a[1]; ds = a[2:] or explore_days(root); print(root, len(ds), 'days', ds[0], '..', ds[-1], flush=True)
        with Pool(4) as P_:
            for d, msg in P_.imap_unordered(scan_day, [(root, d) for d in ds]): print(d, msg, flush=True)
    elif a[:1] == ['one']:
        import time; t_ = time.time(); print(scan_day((a[1], a[2])), round(time.time() - t_, 1), 's')
    elif a[:1] == ['describe']:
        describe11(a[1])
    elif a[:1] == ['describe9']:
        describe(a[1])
    elif a[:1] == ['mark']:
        score_mark(a[1], a[2], a[3], float(a[4]))
