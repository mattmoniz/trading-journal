"""Phase A1 of docs/MARKET_STATE_MODEL_PLAN_20261116.md: per-ET-calendar-date tick store for NQ (front month) as Parquet.
Reads each date with the SAME contract / layout / price-scale logic as the existing extractor (scripts/tick_microstructure/extract_cells_20261020.py iter_day, candidate_codes, scid_paths, CAL), never a second reader,
and streams record by record (hr-028: never a whole .scid in memory). Reads NO outcome of any kind.
Output: scratch/msm/ticks/NQ/<date>.parquet  columns ts_us (int64, UTC microseconds since the Unix epoch), price (float64), size (int32), side (int8: +1 buyer aggressor, -1 seller, 0 unknown), nsub (int16, merged sub-trades)
        scratch/msm/ticks/NQ/<date>.meta.json   contract code, file, layout, n_trades, volume, RTH volume (09:30-16:00 ET), unknown-side share, backwards timestamps, first / last ts
Usage: scratch/.venv/bin/python scripts/msm/tick_store.py [--sym NQ|ES] [--from 2023-03-07] [--to 2026-11-13] [--workers 8] [--dates d1 d2 ...] [--contracts cal|roll]"""
import os, sys, json, argparse, datetime, array
from multiprocessing import Pool
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'tick_microstructure'))
import extract_cells_20261020 as X          # CAL (contract by date), candidate_codes, scid_paths, iter_day, _sniff_layout
import pyarrow as pa, pyarrow.parquet as pq
SYM = os.environ.get('MSM_SYM', 'NQ')            # NQ (default) or ES; set by --sym before the worker pool forks
# MSM_CONTRACTS=roll (--contracts roll; Statistical Edge Model, docs/NQ_STAT_MODEL_PHASE0_AUDIT_20261130.md section 9 item 1): the contract of each date comes
# from the causal latched roll (scripts/stat_model/roll.py -> scratch/stat_model/roll_<SYM>.parquet, full 2-digit names such as NQZ16), the file is exactly
# /mnt/c/SierraChart-DTC/Data/<contract>.scid (no neighbouring-quarter fallback, and never X.scid_paths: its 1-digit codes make NQZ16 and NQZ26 the same name),
# and the store goes to scratch/stat_model/ticks/<SYM>. Default (cal) is unchanged.
ROLL = os.environ.get('MSM_CONTRACTS', 'cal') == 'roll'
OUT = os.path.join(ROOT, 'scratch', 'stat_model', 'ticks', SYM) if ROLL else os.path.join(ROOT, 'scratch', 'msm', 'ticks', SYM)
EPOCH = datetime.datetime(1970, 1, 1, tzinfo=datetime.timezone.utc)
# The calendar X.CAL lists trading days (Mon-Fri) only; the Globex session of a trading day starts at 18:00 ET of the PREVIOUS calendar day, so a Sunday (or a holiday) evening is
# stored as its own calendar date with the contract of the next trading day.
CONTRACT = dict(X.CAL)
for _d in sorted(X.CAL):
    _p = (datetime.date.fromisoformat(_d) - datetime.timedelta(days=1)).isoformat()
    if _p not in X.CAL: CONTRACT[_p] = X.CAL[_d]
if SYM == 'ES':
    # ES front month = the RTH-volume leader table es_front_calendar (codes already in 'ESM3' form, every calendar day); stored for the same calendar dates as NQ (trade dates + evenings)
    sys.path.insert(0, os.path.join(ROOT, 'scripts'))
    from ml_meta_labeling.db import get_connection
    _c = get_connection(); _cur = _c.cursor(); _cur.execute("SELECT trade_date::text, contract FROM es_front_calendar"); _es = dict(_cur.fetchall()); _c.close()
    _nq = CONTRACT; CONTRACT = {}
    for _d in _nq:
        _n = (datetime.date.fromisoformat(_d) + datetime.timedelta(days=0 if _d in X.CAL else 1)).isoformat()      # an evening file takes the contract of the next trade date
        if _n in _es: CONTRACT[_d] = _es[_n]
        else:                                                                    # es_front_calendar not updated yet: the DB's own ES bars decide (front = the RTH-volume leader that day)
            _c = get_connection(); _cur = _c.cursor()
            _cur.execute("SELECT contract FROM price_bars_es WHERE ts >= %s::date + time '09:30' AND ts < %s::date + time '16:00' GROUP BY 1 ORDER BY sum(volume) DESC LIMIT 1", (_n, _n)); _r = _cur.fetchone(); _c.close()
            if _r: CONTRACT[_d] = _r[0]


if ROLL:
    import pandas as _pd
    _r = _pd.read_parquet(os.path.join(ROOT, 'scratch', 'stat_model', f'roll_{SYM}.parquet'), columns=['trade_date', 'contract'])
    _roll = {d.date().isoformat(): c for d, c in zip(_r.trade_date, _r.contract)}
    CONTRACT = {}
    for _d in sorted(_roll):          # same calendar convention as above: a trade date maps to its own contract, a non-trade evening before it to the next trade date's
        CONTRACT[_d] = _roll[_d]
        _p = (datetime.date.fromisoformat(_d) - datetime.timedelta(days=1)).isoformat()
        if _p not in _roll: CONTRACT[_p] = _roll[_d]


def candidates(mapped):
    if ROLL: return [mapped]
    return X.candidate_codes(mapped) if SYM == 'NQ' else [mapped]


def paths_for(code):
    if ROLL:
        p = f'/mnt/c/SierraChart-DTC/Data/{code}.scid'
        return [p] if os.path.exists(p) else []
    return X.scid_paths(code)
SIDE = {'BUY': 1, 'SELL': -1}


def trade_row(t):
    """One logical trade (price already scaled by X.iter_day / the caller) -> the stored fields (ts_us, price, size, side, nsub). The ONE conversion: read_day and the live sidecar's incremental tail both use it."""
    return ((t.ts_utc - EPOCH) // datetime.timedelta(microseconds=1), round(t.price * 4) / 4, int(t.size), SIDE.get(t.aggressor, 0),
            min(int(t.num_sub_trades) if hasattr(t, 'num_sub_trades') else 1, 32767))


def read_day(path, dd):
    ts, px, sz, sd, ns = array.array('q'), array.array('d'), array.array('i'), array.array('b'), array.array('h')
    vol = rth = unk = back = 0; last = None
    for t in X.iter_day(path, dd):
        us, p_, z_, s, n_ = trade_row(t)
        if last is not None and us < last: back += 1
        last = us
        ts.append(us); px.append(p_); sz.append(z_); sd.append(s); ns.append(n_)
        vol += t.size; unk += t.size if s == 0 else 0
        m = t.ts_et.hour * 60 + t.ts_et.minute
        if 570 <= m < 960: rth += t.size
    return ts, px, sz, sd, ns, dict(volume=vol, rth_volume=rth, unknown_share=(unk / vol if vol else None), backwards=back, n_trades=len(ts))


OVERWRITE = False


def work(d):
    fp = os.path.join(OUT, d + '.parquet'); fm = os.path.join(OUT, d + '.meta.json')
    if os.path.exists(fp) and os.path.exists(fm) and not OVERWRITE: return d, 'exists'
    if d not in CONTRACT: return d, 'SKIP no contract mapping (holiday / weekend without an evening session)'
    dd = datetime.date.fromisoformat(d); mapped = CONTRACT[d]; tried = []
    for k, code in enumerate(candidates(mapped)):
        for p in paths_for(code):
            try: lay = X._sniff_layout(p, dd)
            except Exception as e: tried.append((p, 'error ' + str(e)[:80])); continue
            if lay in ('empty', 'other'): tried.append((p, lay)); continue
            try: ts, px, sz, sd, ns, meta = read_day(p, dd)
            except ValueError as e: tried.append((p, 'refused ' + str(e)[:80])); continue
            if meta['n_trades'] < 1000: tried.append((p, f"thin {meta['n_trades']}")); continue
            tbl = pa.table({'ts_us': pa.array(ts, pa.int64()), 'price': pa.array(px, pa.float64()), 'size': pa.array(sz, pa.int32()), 'side': pa.array(sd, pa.int8()), 'nsub': pa.array(ns, pa.int16())})
            pq.write_table(tbl, fp + '.tmp', compression='zstd'); os.replace(fp + '.tmp', fp)
            meta.update(date=d, mapped_contract=mapped, code=code, used_mapped=(k == 0), file=p, layout=lay, first_ts_us=ts[0], last_ts_us=ts[-1], tried=tried)
            json.dump(meta, open(fm + '.tmp', 'w')); os.replace(fm + '.tmp', fm)
            return d, f"{code} {meta['n_trades']} trades vol {meta['volume']} unk {meta['unknown_share']:.4f}" + ('' if k == 0 else ' NOT MAPPED')
    json.dump(dict(date=d, mapped_contract=mapped, missing=True, tried=tried), open(fm + '.tmp', 'w')); os.replace(fm + '.tmp', fm)
    return d, 'MISSING ' + json.dumps(tried)[:200]


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--from', dest='a', default='2023-03-07'); ap.add_argument('--to', dest='b', default='2026-11-13'); ap.add_argument('--workers', type=int, default=8); ap.add_argument('--dates', nargs='*'); ap.add_argument('--sym', default='NQ'); ap.add_argument('--overwrite', action='store_true'); ap.add_argument('--contracts', choices=['cal', 'roll'], default='cal')
    A = ap.parse_args()
    if A.sym != SYM or (A.contracts == 'roll') != ROLL:     # re-exec so the module-level SYM / OUT / CONTRACT are built for that symbol and contract source
        os.environ['MSM_SYM'] = A.sym; os.environ['MSM_CONTRACTS'] = A.contracts; os.execv(sys.executable, [sys.executable] + sys.argv)
    os.makedirs(OUT, exist_ok=True); OVERWRITE = A.overwrite      # --overwrite re-extracts a day (e.g. a file written before its evening ticks existed)
    dates = A.dates or [d for d in sorted(CONTRACT) if A.a <= d <= A.b]
    n = 0
    with Pool(A.workers) as pool:
        for d, s in pool.imap_unordered(work, dates):
            n += 1
            if n % 25 == 0 or 'MISSING' in s or 'NOT MAPPED' in s or n <= 3: print(n, d, s, flush=True)
    print('done', n, flush=True)
