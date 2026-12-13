"""Blind picker (row 454): SHELF EDGE lines and the "LAST TIME HERE" readout. Reuses, never re-implements (hr-022):
  level_fight_shelves.day_levels(B, k, adr)   -> ONP (overnight 18:00-09:29, RTH only) and PDP (prior RTH, same contract) shelf edges [(price, thin_dir, fam)]
  level_fight_memory.memory(h, l, t, blo, bhi, R) -> kind CONT / REV / EDGE / NONE, dwell, depart, age, j_first, j_last on minute bars of previous + current session
  level_fight.tol_of(adr), R = max(R_FLOOR_TICKS x TICK, R_RES x adr), ADR20 = mean full-session range of the prior 20 sessions (as level_fight.day_episodes).
CAUSALITY. For a picker bar i with first trade at start_sec (seconds from the 18:00 open) and close c: the band is c +- tol; memory() sees only the minute bars
whose index is < floor(start_sec / 60) (every minute that ENDS before bar i starts; the minute holding bar i's first trade is excluded); the visit statistics use
only ticks / orders inside the minutes [j_first, j_last] returned by memory (so before bar i). ONP edges use minutes 0..929 of the current session (frozen at
09:29) and PDP the prior RTH: both known before 09:30, and the page shows ONP only from 09:30. Nothing reads a minute, tick or bar at or after bar i's start
(tested by truncation, scripts/tape_state/test_replay_picker_lasthere.py).
Roll guard: the previous session is dropped (NaN) when its contract differs from the current one (prices differ by the roll spread); a current session whose evening
is missing (evening_other_contract) simply has no evening minutes (store.load_session)."""
import os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'msm'), os.path.join(ROOT, 'scripts', 'quant')): sys.path.insert(0, p)
import store
import bubbles as BUB
import level_fight as F
import level_fight_shelves as SH
import level_fight_memory as MEM
import box_break_location as L
NS, RS = F.NS, F.RS                                       # 1380 minutes per session; 930 = 09:30
KIND = {'CONT': 1, 'REV': 2, 'EDGE': 3}
BUBBLE_MIN = 30


def load_B(first_day, last_day, back=26, workers=4):
    """Minute-bar day passes (box_break_location.day_pass, the same builder the research uses) for every tick-store day from `back` days before first_day to last_day."""
    from multiprocessing import Pool
    allx = sorted(f[:-8] for f in os.listdir(os.path.join(store.TICKS, 'NQ')) if f.endswith('.parquet') and f[:4].isdigit())
    i0 = max(0, next(i for i, x in enumerate(allx) if x >= first_day) - back); ds = [x for x in allx[i0:] if x <= last_day]
    with Pool(workers, initializer=L._init, initargs=(store.TICKS,)) as P: B = [x for x in P.map(L.day_pass, ds, chunksize=4) if x is not None]
    B.sort(key=lambda x: x['d']); return B


def adr20(B, k):
    pr = [np.nanmax(x['h']) - np.nanmin(x['l']) for x in B[max(0, k - 20):k] if np.isfinite(x['h']).any()]
    return float(np.mean(pr)) if len(pr) >= 20 else None


def shelf_lines(B, k):
    """[(price, thin_dir, fam)] known from the first bar (PDP) and from 09:30 (ONP); None when there is no ADR20 or no previous session."""
    adr = adr20(B, k)
    if adr is None or k < 1: return None
    return SH.day_levels(B, k, adr)['RTH']


def _session_ticks(s, off):
    """(minute index + off, price, size, side) of the ticks of minutes < NS, plus the >= BUBBLE_MIN-lot orders (end-minute index, VWAP, lots, side)."""
    ts = s['ts_us'].to_numpy(np.int64); px = s['price'].to_numpy(float); sz = s['size'].to_numpy(float); sd = s['side'].to_numpy(np.int64); sl = (s['sec'].to_numpy() // 60).astype(np.int64)
    a0, a1, so, q, vw = BUB.orders(ts, px, sz, sd); keep = (q >= BUBBLE_MIN) & (so != 0) & (sl[a1] < NS) & (sl[a1] >= 0)
    k = (sl >= 0) & (sl < NS)
    return (sl[k] + off, px[k], sz[k], sd[k]), (sl[a1][keep] + off, vw[keep], q[keep], so[keep])


class Ctx:
    """Everything one day needs to answer 'last time here' for any bar: concatenated previous + current minute bars (h, l), ticks and orders by minute index."""
    def __init__(self, B, k, sp, sc):
        b, p = B[k], B[k - 1]; self.adr = adr20(B, k); self.ok = self.adr is not None and k >= 1
        if not self.ok: return
        same = p['code'] == b['code']; self.prior_used = same
        self.h = np.r_[p['h'] if same else np.full(NS, np.nan), b['h']]; self.l = np.r_[p['l'] if same else np.full(NS, np.nan), b['l']]
        self.R = max(F.R_FLOOR_TICKS * F.TICK, F.R_RES * self.adr); self.tol = F.tol_of(self.adr)
        parts = [_session_ticks(sc, NS)]
        if same and sp is not None: parts.insert(0, _session_ticks(sp, 0))
        self.tk = tuple(np.concatenate([x[0][i] for x in parts]) for i in range(4)); self.od = tuple(np.concatenate([x[1][i] for x in parts]) for i in range(4))


def record(cx, close, start_sec, offset_ticks):
    """'Last time here' for a bar with this close (points) whose first trade is start_sec after the 18:00 open. Returns None (no memory available), 0 (first visit in
    the two sessions) or [kind 1 CONT / 2 REV / 3 EDGE, j_first, j_last (minute index, previous session 0..1379, current 1380..), age minutes (trading clock + the 60 min
    halt between sessions), dwell minutes, depart minutes, depart side +1/-1, visit lots in the band, delta (buy - sell) in the band, biggest buy lots, price (ticks, disguised),
    biggest sell lots, price]."""
    if not cx.ok: return None
    t = NS + int(start_sec // 60); blo, bhi = close - cx.tol, close + cx.tol
    m = MEM.memory(cx.h, cx.l, t, blo, bhi, cx.R)
    if m['kind'] == 'NONE': return 0
    jf, jl = m['j_first'], m['j_last']; i0, i1 = np.searchsorted(cx.tk[0], jf, 'left'), np.searchsorted(cx.tk[0], jl, 'right')
    px, sz, sd = cx.tk[1][i0:i1], cx.tk[2][i0:i1], cx.tk[3][i0:i1]; inb = (px >= blo - 1e-9) & (px <= bhi + 1e-9)
    vol = int(round(sz[inb].sum())); delta = int(round((sz[inb] * sd[inb]).sum()))
    o0, o1 = np.searchsorted(cx.od[0], jf, 'left'), np.searchsorted(cx.od[0], jl, 'right'); ov, ol, os_ = cx.od[1][o0:o1], cx.od[2][o0:o1], cx.od[3][o0:o1]; ob = (ov >= blo - 1e-9) & (ov <= bhi + 1e-9)
    big = []
    for sidev in (1, -1):
        mk = ob & (os_ == sidev)
        if mk.any(): j = int(np.argmax(np.where(mk, ol, -1))); big += [int(round(ol[j])), round(float(ov[j]) * 4 - offset_ticks, 1)]
        else: big += [0, None]
    ja = jl + int(m['depart']); dep = 1 if cx.l[ja] >= bhi + cx.R else -1
    age = int(m['age']) + (60 if (jl < NS and t >= NS) else 0)
    return [KIND[m['kind']], int(jf), int(jl), age, int(m['dwell']), int(m['depart']), dep, vol, delta] + big


def day_records(cx, closes, starts, offset_ticks):
    return [record(cx, float(c), float(s), offset_ticks) for c, s in zip(closes, starts)]
