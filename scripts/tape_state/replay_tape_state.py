"""Tape State v2 replay: rebuild the per-bar inputs of the Sierra study ACS_Source/TapeStateV2.cpp from our own recordings, so its bar colors can be
seen (and checked) on past days before it is compiled. Reads the NQ tick store (scripts/msm/store.py) and the Sierra .depth file of the same trade date
(scripts/depth_absorption/depth_reader.py: format, price-scale detection, atomic CLEAR_BOOK batches). Streams the .depth file (hr-028).

Bars: 500-contract volume bars (a bar closes on the trade that takes it to >= 500; Sierra's own overshoot handling is not modelled) and 5-minute time bars.
Per bar, mirroring what the study reads from Sierra (c_ACSILDepthBars Last quantities = the book at the bar's end; VAP Bid/Ask volume per price):
  o h l c, vol, buy (at ask), sell (at bid), ntr, t0 (first trade), t1 (last trade)
  bb, ba            best bid / ask of the book at bar end (ticks of 0.25)
  bidK, askK        resting contracts on the K levels from the best bid down / best ask up at bar end (empty levels count as 0)
  askW_now, bidW_now  resting contracts NOW on the PREVIOUS bar's K-level windows (for the net liquidity flow: NAF = W_now + traded_in_W - W_prev)
  buyW, sellW       volume bought inside the previous bar's ask window / sold inside its bid window during this bar
  refA, refB        the price with the most traded-beyond-displayed volume on the ask / bid side: (price, traded there, max size shown there during the bar)
Output: scratch/tape_state/bars_<date>.json  ({'v500': [...], 'm5': [...], 'meta': {...}}). Reads NO outcome; it only rebuilds inputs.
Usage: scratch/.venv/bin/python scripts/tape_state/replay_tape_state.py 2026-12-08 [more dates]  (one process per date)"""
import os, sys, json, struct, datetime
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm')); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'depth_absorption'))
import store
from depth_reader import detect_price_scale, CLEAR_BOOK, ADD_BID, ADD_ASK, MODIFY_BID, MODIFY_ASK, DELETE_BID, DELETE_ASK, FLAG_END_OF_BATCH
from zoneinfo import ZoneInfo
ET = ZoneInfo('America/New_York')
K = 10                     # book levels per side (study input default)
VOL_BAR = 500
DEPTH_DIRS = ['/mnt/c/SierraChart-DTC/Data/MarketDepthData', '/mnt/c/SierraChart/Data/MarketDepthData']
OUT = os.path.join(ROOT, 'scratch', 'tape_state'); os.makedirs(OUT, exist_ok=True)
DEPTH_EPOCH_SHIFT_US = 25569 * 86400 * 1_000_000      # 1899-12-30 -> 1970-01-01
REC = np.dtype([('dt', '<i8'), ('cmd', 'u1'), ('fl', 'u1'), ('no', '<u2'), ('px', '<f4'), ('q', '<u4'), ('r', '<u4')])


def code_of(fname):
    """'NQU6.CME.2026-07-13.depth' -> 'NQU6'; 'NQZ26.2026-12-08.depth' -> 'NQZ6' (the tick store's one-digit-year code)."""
    c = fname.split('.')[0]
    return c[:3] + c[-1] if len(c) == 5 else c


def depth_file(d, code, min_bytes=50_000_000):
    """The largest .depth file of date d (either Sierra install) whose contract is `code` (the tick store's contract that day)."""
    best = None
    for dd in DEPTH_DIRS:
        if not os.path.isdir(dd): continue
        for f in os.listdir(dd):
            if f.endswith(f'.{d}.depth') and f.startswith('NQ') and code_of(f) == code:
                p = os.path.join(dd, f); z = os.path.getsize(p)
                if z > min_bytes and (best is None or z > best[2]): best = (p, f.split('.')[0], z)
    return (best[0], best[1]) if best else (None, None)


def build_bars(s):
    """s: session tick frame. Returns two lists of bars (dicts) with per-price buy/sell maps (ticks)."""
    ts = s['ts_us'].to_numpy(); px = np.rint(s['price'].to_numpy() * 4).astype(np.int64); sz = s['size'].to_numpy(); sd = s['side'].to_numpy()
    out = {}
    for kind in ('v500', 'm5'):
        bars = []; cur = None; cum = 0; slot = None
        for i in range(len(ts)):
            t = int(ts[i]); p = int(px[i]); z = int(sz[i]); side = int(sd[i])
            if kind == 'm5':
                sl = t // 300_000_000
                if cur is None or sl != slot:
                    cur = None; slot = sl
            if cur is None:
                cur = {'t0': t, 't1': t, 'o': p, 'h': p, 'l': p, 'c': p, 'vol': 0, 'buy': 0, 'sell': 0, 'ntr': 0, 'vap': {}}
                if kind == 'm5': cur['slot0'] = slot * 300_000_000
                bars.append(cur); cum = 0
            cur['t1'] = t; cur['c'] = p
            if p > cur['h']: cur['h'] = p
            if p < cur['l']: cur['l'] = p
            cur['vol'] += z; cur['ntr'] += 1
            v = cur['vap'].setdefault(p, [0, 0])
            if side > 0: cur['buy'] += z; v[0] += z
            elif side < 0: cur['sell'] += z; v[1] += z
            cum += z
            if kind == 'v500' and cum >= VOL_BAR: cur = None
        out[kind] = bars
    return out


def replay(d):
    s = store.load_session(d)
    if s is None: raise SystemExit(f'{d}: no tick store file')
    code = s.attrs.get('code')
    dp, contract = depth_file(d, code)
    if dp is None: raise SystemExit(f'{d}: no depth file for the tick contract {code}')
    # Sierra splits .depth files at 19:00 ET (UTC midnight): the session's 18:00-19:00 hour sits in the PREVIOUS calendar day's file,
    # so that file is streamed first (from its own start snapshot) when it holds the same contract (parity review 2026-12-10, item 1)
    prev = (datetime.date.fromisoformat(d) - datetime.timedelta(days=1)).isoformat()
    pp, pc = depth_file(prev, code, min_bytes=1000)
    files = ([pp] if pp else []) + [dp]
    scale = detect_price_scale(dp)
    bars = build_bars(s)
    # snapshot schedule: every bar end = just before the next bar's first trade (the last bar of a series ends at its own last trade)
    sched = []
    for kind, bl in bars.items():
        for j, b in enumerate(bl):
            tend = bl[j + 1]['t0'] if j + 1 < len(bl) else b['t1'] + 1
            sched.append((tend, kind, j))
    sched.sort()
    bids, asks = {}, {}; bb_ = ba_ = None
    in_batch = False; nb = na = None
    prev_win = {'v500': None, 'm5': None}      # (ba, bb) of the previous bar end per series
    maxA = {'v500': {}, 'm5': {}}; maxB = {'v500': {}, 'm5': {}}   # max displayed size per price during the current bar (seeded with the book at bar start)
    si = 0; nsched = len(sched); depth_first_us = None
    def snap(kind, j):
        b = bars[kind][j]
        lb = [p for p, q in bids.items() if q > 0]; la = [p for p, q in asks.items() if q > 0]
        if not lb or not la:
            b['bb'] = b['ba'] = None; prev_win[kind] = None; return
        bb = max(lb); ba = min(la)
        b['bb'], b['ba'] = bb, ba
        b['bidK'] = sum(bids.get(bb - k, 0) for k in range(K)); b['askK'] = sum(asks.get(ba + k, 0) for k in range(K))
        b['bidK_n'] = sum(1 for k in range(K) if bids.get(bb - k, 0) > 0); b['askK_n'] = sum(1 for k in range(K) if asks.get(ba + k, 0) > 0)
        pw = prev_win[kind]
        if pw is not None:
            pba, pbb = pw
            b['askW_now'] = sum(asks.get(pba + k, 0) for k in range(K)); b['bidW_now'] = sum(bids.get(pbb - k, 0) for k in range(K))
            b['buyW'] = sum(v[0] for p, v in b['vap'].items() if pba <= p < pba + K)
            b['sellW'] = sum(v[1] for p, v in b['vap'].items() if pbb - K < p <= pbb)
        prev_win[kind] = (ba, bb)
        # refill marks: per price, traded volume vs the most size ever displayed there during the bar
        ma, mb = maxA[kind], maxB[kind]
        ra = [(p, v[0], ma.get(p, 0)) for p, v in b['vap'].items() if v[0] > 0]
        rb = [(p, v[1], mb.get(p, 0)) for p, v in b['vap'].items() if v[1] > 0]
        # best = largest (traded - 2 x shown), ties -> larger traded, then lower price (same rule as TapeLens.cpp)
        b['refA'] = max(ra, key=lambda x: (x[1] - 2 * x[2], x[1], -x[0])) if ra else None     # (price, bought there, max ask shown there)
        b['refB'] = max(rb, key=lambda x: (x[1] - 2 * x[2], x[1], -x[0])) if rb else None
        maxA[kind] = {p: q for p, q in asks.items() if ba <= p < ba + 40}; maxB[kind] = {p: q for p, q in bids.items() if bb - 40 < p <= bb}
    for fpath in files:
      fscale = detect_price_scale(fpath)
      with open(fpath, 'rb') as f:
        _m, hs, rs, _v = struct.unpack('<4sIII', f.read(16)); f.seek(hs)
        while si < nsched:
            buf = f.read(24 * 200_000)
            if not buf: break
            arr = np.frombuffer(buf[:len(buf) // 24 * 24], dtype=REC)
            tus = (arr['dt'] - DEPTH_EPOCH_SHIFT_US).tolist(); cmd = arr['cmd'].tolist(); fl = arr['fl'].tolist()
            pt = np.rint(arr['px'].astype(np.float64) / fscale * 4).astype(np.int64).tolist(); qq = arr['q'].tolist()
            if depth_first_us is None: depth_first_us = tus[0]
            for k in range(len(tus)):
                t = tus[k]
                while si < nsched and sched[si][0] <= t:
                    # a bar that ended before the file's first record has no book; mid-batch, the committed (old) book is what a query sees
                    if sched[si][0] >= depth_first_us: snap(sched[si][1], sched[si][2])
                    si += 1
                c = cmd[k]
                if c == CLEAR_BOOK:
                    in_batch = True; nb = {}; na = {}; continue
                tb, ta = (nb, na) if in_batch else (bids, asks)
                p = pt[k]; q = qq[k]
                if c == ADD_BID or c == MODIFY_BID:
                    if q > 0: tb[p] = q
                    else: tb.pop(p, None)
                elif c == ADD_ASK or c == MODIFY_ASK:
                    if q > 0: ta[p] = q
                    else: ta.pop(p, None)
                elif c == DELETE_BID: tb.pop(p, None)
                elif c == DELETE_ASK: ta.pop(p, None)
                if q > 0 and not in_batch and (c == ADD_ASK or c == MODIFY_ASK or c == ADD_BID or c == MODIFY_BID):
                    for kd in ('v500', 'm5'):
                        m = maxA[kd] if (c == ADD_ASK or c == MODIFY_ASK) else maxB[kd]
                        if q > m.get(p, 0): m[p] = q
                if in_batch and (fl[k] & FLAG_END_OF_BATCH):
                    bids, asks = nb, na; in_batch = False
                    for kd in ('v500', 'm5'):      # a resnapshot's levels count as displayed size
                        for p2, q2 in asks.items():
                            if q2 > maxA[kd].get(p2, 0): maxA[kd][p2] = q2
                        for p2, q2 in bids.items():
                            if q2 > maxB[kd].get(p2, 0): maxB[kd][p2] = q2
    res = {'meta': {'date': d, 'contract': contract, 'files': files, 'tick_code': code, 'price_scale': scale, 'K': K, 'vol_bar': VOL_BAR,
                    'depth_first_et': datetime.datetime.fromtimestamp(depth_first_us / 1e6, ET).isoformat() if depth_first_us else None}}
    for kind, bl in bars.items():
        rows = []
        for b in bl:
            b = dict(b); b.pop('vap', None); rows.append(b)
        res[kind] = rows
    json.dump(res, open(os.path.join(OUT, f'bars_{d}.json.tmp'), 'w'))
    os.replace(os.path.join(OUT, f'bars_{d}.json.tmp'), os.path.join(OUT, f'bars_{d}.json'))
    n_ok = sum(1 for b in res['v500'] if b.get('askW_now') is not None)
    print(f"{d} {contract} scale={scale} v500={len(res['v500'])} (with book {n_ok}) m5={len(res['m5'])} depth_from={res['meta']['depth_first_et']}", flush=True)


if __name__ == '__main__':
    for d in sys.argv[1:]: replay(d)
