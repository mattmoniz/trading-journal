"""VIX book (VX .depth) per-minute features for door 5B. OUTCOME-BLIND: reads only VX depth files, never NQ.
Prereg: docs/VX_THIN_SIDE_NQ_PREREG_20261124.md Part B (+ amendment 1) and docs/VIX_OPTIONS_TEST_PROGRAM_20261124.md door 5B.
Per ET minute (state at the END of the minute, exchange timestamps): best bid / ask, bid / ask size within 10 ticks (0.50) of the touch,
total size within 2.0 pts each side, the largest bid / ask level within 1.0 pt (price, size), and WALL PULLS: an ask (bid) level within 1.0 pt
holding >= the trailing-20-session P95 level size at the previous minute end that is gone (or < 20% of its size) at this minute end while the
best ask (bid) never reached it during the minute (= pulled, not traded). Stub prices outside (0, 200), crossed or > 0.50-wide books are ignored.
Usage: scratch/.venv/bin/python -W ignore scripts/vx_flow/vx_book_features.py [--all]   (default: only depth files not yet processed)"""
import os, sys, glob, json, numpy as np, pandas as pd
DEPTH_DIR = '/mnt/c/SierraChart-DTC/Data/MarketDepthData'
# 2026-11-25: the user opened the VXF27 depth chart in the OTHER Sierra install (C:\\SierraChart), so read both; file names carry the contract, no clash.
DEPTH_DIRS = [DEPTH_DIR, '/mnt/c/SierraChart/Data/MarketDepthData']
OUT = os.path.join(os.path.dirname(__file__), '..', '..', 'scratch', 'vx_book'); os.makedirs(OUT, exist_ok=True)
DT = np.dtype([('t', '<i8'), ('cmd', 'u1'), ('fl', 'u1'), ('no', '<u2'), ('p', '<f4'), ('q', '<u4'), ('r', '<u4')])
TICK = 0.05

def process(path):
    a = np.fromfile(path, dtype=DT, offset=64)
    if len(a) == 0: return None
    scale = 100.0 if np.median(a['p'][a['p'] > 0]) > 1000 else 1.0
    et = (pd.Timestamp('1899-12-30') + pd.to_timedelta(a['t'], unit='us')).tz_localize('UTC').tz_convert('America/New_York').tz_localize(None)
    mins = et.floor('min').values; px = np.round(a['p'] / scale, 2); q = a['q']; cmd = a['cmd']
    bids, asks = {}, {}; rows = []; cur = mins[0]; prev_big = {'ask': {}, 'bid': {}}; hi_ask_seen = np.inf; lo_bid_seen = -np.inf; maxbid_seen = -np.inf; minask_seen = np.inf
    def snap(m):
        b = {k: v for k, v in bids.items() if 0 < k < 200 and v > 0}; s = {k: v for k, v in asks.items() if 0 < k < 200 and v > 0}
        if not b or not s: return None
        bb, ba = max(b), min(s)
        if ba <= bb or ba - bb > 0.50 + 1e-9: return None
        r = dict(minute=pd.Timestamp(m), bid=bb, ask=ba,
                 bid10=sum(v for k, v in b.items() if k >= bb - 10 * TICK + 1e-9), ask10=sum(v for k, v in s.items() if k <= ba + 10 * TICK - 1e-9),
                 bid2pt=sum(v for k, v in b.items() if k >= bb - 2.0), ask2pt=sum(v for k, v in s.items() if k <= ba + 2.0))
        nb = {k: v for k, v in b.items() if k >= bb - 1.0}; na = {k: v for k, v in s.items() if k <= ba + 1.0}
        kb = max(nb, key=nb.get); ka = max(na, key=na.get)
        r.update(maxbid_px=kb, maxbid_sz=nb[kb], maxask_px=ka, maxask_sz=na[ka])
        return r, nb, na
    snaps = []
    for i in range(len(a)):
        m = mins[i]
        if m != cur:
            sn = snap(cur)
            if sn is not None:
                r, nb, na = sn; r['ask_levels'] = json.dumps({f'{k:.2f}': int(v) for k, v in na.items()}); r['bid_levels'] = json.dumps({f'{k:.2f}': int(v) for k, v in nb.items()})
                r['best_ask_max_in_min'] = maxbid_seen if np.isfinite(maxbid_seen) else r['ask']; r['best_bid_min_in_min'] = minask_seen if np.isfinite(minask_seen) else r['bid']
                snaps.append(r)
            cur = m; maxbid_seen = -np.inf; minask_seen = np.inf
        c = cmd[i]; P = px[i]; Q = int(q[i])
        if c == 1: bids.clear(); asks.clear()
        elif c in (2, 4): bids[P] = Q
        elif c in (3, 5): asks[P] = Q
        elif c == 6: bids.pop(P, None)
        elif c == 7: asks.pop(P, None)
        if (c in (2, 3, 4, 5, 6, 7)) and (i % 200 == 0 or True):
            if asks:
                ba = min(k for k in asks if 0 < k < 200) if any(0 < k < 200 for k in asks) else None
                if ba is not None: maxbid_seen = max(maxbid_seen, ba)        # highest best-ask seen this minute (how far price was lifted)
            if bids:
                bb = max(k for k in bids if 0 < k < 200) if any(0 < k < 200 for k in bids) else None
                if bb is not None: minask_seen = min(minask_seen, bb)        # lowest best-bid seen this minute
    sn = snap(cur)
    if sn is not None:
        r, nb, na = sn; r['ask_levels'] = json.dumps({f'{k:.2f}': int(v) for k, v in na.items()}); r['bid_levels'] = json.dumps({f'{k:.2f}': int(v) for k, v in nb.items()})
        r['best_ask_max_in_min'] = r['ask']; r['best_bid_min_in_min'] = r['bid']; snaps.append(r)
    D = pd.DataFrame(snaps)
    if len(D) == 0: return D
    m = D.minute; dow = m.dt.weekday; hm = m.dt.hour * 60 + m.dt.minute
    trading = ~((dow == 5) | ((dow == 6) & (hm < 1080)) | ((dow == 4) & (hm >= 1020)) | ((hm >= 1020) & (hm < 1080)))   # CFE VX: Sun 18:00 -> Fri 17:00 ET, daily halt 17:00-18:00
    return D[trading].reset_index(drop=True)

def main():
    done = set(os.path.basename(p).replace('.parquet', '') for p in glob.glob(os.path.join(OUT, '*.parquet')))
    files = sorted({os.path.basename(f): f for d in DEPTH_DIRS for f in glob.glob(os.path.join(d, 'VX*_FUT_CFE.*.depth'))}.values(), key=os.path.basename)
    import time
    for f in files:
        key = os.path.basename(f).replace('.depth', '')
        if key in done and '--all' not in sys.argv: continue
        if time.time() - os.path.getmtime(f) < 3600: continue     # still being written (modified within the last hour)
        df = process(f)
        if df is None or len(df) == 0: print('empty', key); continue
        df.to_parquet(os.path.join(OUT, key + '.parquet')); print(key, len(df), 'minutes', df.minute.min(), '->', df.minute.max(), flush=True)

if __name__ == '__main__':
    main()
