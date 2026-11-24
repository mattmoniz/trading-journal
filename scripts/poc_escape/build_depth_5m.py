"""Prereg docs/POC_ESCAPE_DEPTH_PREREG_20261124.md, step 1: resting book depth at the START of every 5-minute bar, from the Sierra .depth files.
Replays each file with the canonical depth_reader.OrderBook (atomic CLEAR_BOOK batches; hr-022: the real replay, not a copy) and, at the first record at or after each
5-minute boundary, records the COMMITTED book as it stood just before that record: summed quantity of the 10 best bid and 10 best ask levels, best bid / ask.
Streams the file (hr-028). Reads no outcome. File per date from scratch/hydrogen_msm/head2/depth_selected.csv; contract and price checked against the tick store (wl-126).
Output scratch/poc_escape/depth5m/<date>.parquet: bar (naive ET, bar START), bid10, ask10, bb, ba, crossed. Plus <date>.meta.json with the checks.
Usage: scratch/.venv/bin/python scripts/poc_escape/build_depth_5m.py [--dates d1 d2 ...] [--workers 4]"""
import os, sys, csv, json, struct, argparse, datetime
from multiprocessing import Pool
from zoneinfo import ZoneInfo
import numpy as np, pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'depth_absorption'))
import depth_reader as DR
SEL = os.path.join(ROOT, 'scratch', 'hydrogen_msm', 'head2', 'depth_selected.csv')
OUT = os.path.join(ROOT, 'scratch', 'poc_escape', 'depth5m')
TICKS = os.path.join(ROOT, 'scratch', 'msm', 'ticks', 'NQ')
ET = ZoneInfo('America/New_York'); LEVELS = 10; BAR_US = 300_000_000
EPOCH_OFFSET_US = int((DR.DEPTH_EPOCH - datetime.datetime(1970, 1, 1, tzinfo=datetime.timezone.utc)).total_seconds() * 1_000_000)


class Rec:
    __slots__ = ('command', 'flags', 'num_orders', 'price', 'quantity')


def contract_code(c):
    c = c.split('.')[0]
    return c[:3] + c[-1] if len(c) == 5 else c


def top(book_side, best_high):
    live = [(p, q) for p, (q, _n) in book_side.items() if q > 0]
    live.sort(key=lambda x: -x[0] if best_high else x[0])
    sel = live[:LEVELS]
    return (sum(q for _p, q in sel), sel[0][0] if sel else np.nan)


def build(row):
    d, path = row['date'], row['filepath']
    out = os.path.join(OUT, f'{d}.parquet')
    scale = DR.detect_price_scale(path)
    # Addendum (Argon checklist item 4): besides the bar-START snapshot, a TIME-WEIGHTED top-10 depth over each bar, sampled once per second
    # (the committed book as it stood at each second boundary; crossed / empty samples excluded and counted). Item 1: samples taken while a
    # non-CLEAR multi-record batch is still open (previous record without FLAG_END_OF_BATCH) are counted as mid-batch and excluded.
    book = DR.OrderBook(); rec = Rec(); nsec = None; rows = []; cur_bar = None; acc = None; last_flags_end = True
    def flush():
        if cur_bar is None: return
        sb, sa, n, nx, nm, snap = acc
        rows.append((cur_bar, snap[0], snap[1], snap[2], snap[3], sb / n if n else np.nan, sa / n if n else np.nan, n, nx, nm))
    with open(path, 'rb') as f:
        _m, header_size, _rs, _v = struct.unpack('<4sIII', f.read(16)); f.seek(header_size)
        while True:
            chunk = f.read(DR.RECORD_SIZE * 200_000)
            if not chunk: break
            for dt_us, cmd, flags, nord, price, qty, _r in DR.RECORD_STRUCT.iter_unpack(chunk[:len(chunk) // DR.RECORD_SIZE * DR.RECORD_SIZE]):
                ts = dt_us + EPOCH_OFFSET_US
                if nsec is None: nsec = (ts // 1_000_000 + 1) * 1_000_000
                while ts >= nsec:  # sample the committed book at each second boundary
                    b = nsec // BAR_US * BAR_US
                    b10, bb = top(book.bids, True); a10, ba = top(book.asks, False)
                    if b != cur_bar:
                        flush(); cur_bar = b; acc = [0.0, 0.0, 0, 0, 0, (b10, a10, bb, ba)] if nsec == b else [0.0, 0.0, 0, 0, 0, (np.nan, np.nan, np.nan, np.nan)]
                    if not last_flags_end: acc[4] += 1
                    elif not (np.isfinite(bb) and np.isfinite(ba)) or bb >= ba: acc[3] += 1
                    else: acc[0] += b10; acc[1] += a10; acc[2] += 1
                    nsec += 1_000_000
                rec.command, rec.flags, rec.num_orders, rec.price, rec.quantity = cmd, flags, nord, price / scale, qty
                book.apply(rec)
                last_flags_end = bool(flags & DR.FLAG_END_OF_BATCH) or cmd not in (2, 3, 4, 5, 6, 7) or book._in_batch
    flush()
    df = pd.DataFrame(rows, columns=['ts_us', 'bid10', 'ask10', 'bb', 'ba', 'bid10_tw', 'ask10_tw', 'n_tw', 'n_crossed', 'n_midbatch'])
    df['bar'] = pd.to_datetime(df.ts_us, unit='us', utc=True).dt.tz_convert(ET).dt.tz_localize(None).dt.strftime('%Y-%m-%d %H:%M:%S')
    df['crossed'] = (df.bb >= df.ba) | df.bb.isna() | df.ba.isna()
    # checks vs the tick store: contract code and median mid within 2 percent of the median trade price
    meta = {'date': d, 'file': path, 'scale': scale, 'contract': contract_code(row['contract']), 'n_snap': len(df), 'crossed_share': float(df.n_crossed.sum() / max(1, (df.n_tw + df.n_crossed + df.n_midbatch).sum())), 'midbatch_share': float(df.n_midbatch.sum() / max(1, (df.n_tw + df.n_crossed + df.n_midbatch).sum()))}
    tm = os.path.join(TICKS, f'{d}.meta.json')
    if os.path.exists(tm):
        tmeta = json.load(open(tm)); meta['tick_code'] = tmeta.get('code')
        tp = pd.read_parquet(os.path.join(TICKS, f'{d}.parquet'), columns=['price'])
        mid = ((df.bb + df.ba) / 2)[~df.crossed]
        meta['mid_vs_tick'] = float(mid.median() / tp.price.median()) if len(mid) else None
        meta['ok'] = bool(meta['tick_code'] == meta['contract'] and meta['mid_vs_tick'] is not None and abs(meta['mid_vs_tick'] - 1) < 0.02)
    else:
        meta['ok'] = False; meta['why'] = 'no tick store date'
    os.makedirs(OUT, exist_ok=True)
    df.drop(columns=['ts_us']).to_parquet(out + '.tmp', index=False); os.replace(out + '.tmp', out)
    json.dump(meta, open(os.path.join(OUT, f'{d}.meta.json'), 'w'))
    return meta


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--dates', nargs='*'); ap.add_argument('--workers', type=int, default=4); ap.add_argument('--force', action='store_true'); a = ap.parse_args()
    rows = [r for r in csv.DictReader(open(SEL)) if not r['error']]
    if a.dates: rows = [r for r in rows if r['date'] in a.dates]
    if not a.force: rows = [r for r in rows if not os.path.exists(os.path.join(OUT, f"{r['date']}.parquet"))]
    with Pool(a.workers) as p:
        for m in p.imap_unordered(build, rows): print(json.dumps(m), flush=True)
