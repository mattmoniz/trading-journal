"""Phase A2 of docs/MARKET_STATE_MODEL_PLAN_20261116.md: validate every stored tick day against the database 1-minute bars (price_bars_primary, symbol NQ, both time bounds, cv-009).
Minute bars from ticks are stamped at the minute START in naive ET (cv-118 convention, same as the DB). Price is the check (hr-070: DB RTH volume is inflated on some mid-2025 dates); volume and the
buy / sell split are reported, not used to fail a day. Reads NO outcome.
FAIL RULES (fixed 2026-11-16 in the plan, before any run): a day FAILS when, over its RTH minutes (09:30-15:59 ET), more than 2% of minutes have |high diff| > 0.25 or |low diff| > 0.25, or more than 1% of
the DB's RTH minutes have no ticks, or the unknown-aggressor share of volume exceeds 2%. Globex minutes of the same calendar date get the same statistics and a separate flag (globex_flag when > 2% mismatch),
used later to exclude that night's Globex session; it does not fail the day.
Output: scratch/msm/validation/<SYM>_ticks_vs_db.csv (ES: vs price_bars_es of the same contract) (one row per date) and a printed summary. Usage: scratch/.venv/bin/python scripts/msm/validate_ticks.py [--workers 8]"""
import os, sys, json, glob, argparse, datetime
from multiprocessing import Pool
import numpy as np, pandas as pd, pyarrow.parquet as pq
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
from ml_meta_labeling.db import get_connection
sys.path.insert(0, HERE); from store import atomic_write as store_atomic
TRADE_DATES = set(json.load(open(os.path.join(ROOT, 'scratch', 'contract_by_date_20261020.json'))))
SYM = os.environ.get('MSM_SYM', 'NQ')
TICKS = os.path.join(ROOT, 'scratch', 'msm', 'ticks', SYM); OUT = os.path.join(ROOT, 'scratch', 'msm', 'validation'); TOL = 0.25


def tick_minutes(d):
    t = pq.read_table(os.path.join(TICKS, d + '.parquet')).to_pandas()
    et = pd.to_datetime(t.ts_us, unit='us', utc=True).dt.tz_convert('America/New_York').dt.tz_localize(None)
    t['m'] = et.dt.floor('min'); t['buy'] = np.where(t.side > 0, t['size'], 0); t['sell'] = np.where(t.side < 0, t['size'], 0)
    g = t.groupby('m', sort=True)
    return pd.DataFrame({'o': g.price.first(), 'h': g.price.max(), 'l': g.price.min(), 'c': g.price.last(), 'v': g['size'].sum(), 'buy': g.buy.sum(), 'sell': g.sell.sum()})


def stats(j):
    if len(j) == 0: return dict(n=0)
    hi = (j.h - j.high).abs() > TOL; lo = (j.l - j.low).abs() > TOL; oc = ((j.o - j.open).abs() > TOL) | ((j.c - j.close).abs() > TOL)
    return dict(n=len(j), hl_mismatch=float((hi | lo).mean()), oc_mismatch=float(oc.mean()), vol_ratio=float(j.v.sum() / max(j.volume.sum(), 1)),
                buy_vs_askvol=float(j.buy.sum() / max(j.ask_volume.sum(), 1)), sell_vs_bidvol=float(j.sell.sum() / max(j.bid_volume.sum(), 1)))


def work(d):
    meta = json.load(open(os.path.join(TICKS, d + '.meta.json')))
    if meta.get('missing'): return dict(date=d, status='MISSING_TICKS')
    tm = tick_minutes(d); c = get_connection(); cur = c.cursor()
    nd = (datetime.date.fromisoformat(d) + datetime.timedelta(days=1)).isoformat()
    if SYM == 'NQ': cur.execute("SELECT ts, open, high, low, close, volume, bid_volume, ask_volume FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= %s AND ts < %s ORDER BY ts", (d, nd))
    else: cur.execute("SELECT ts, open, high, low, close, volume, bid_volume, ask_volume FROM price_bars_es WHERE contract = %s AND ts >= %s AND ts < %s ORDER BY ts", (meta['code'], d, nd))   # ES: the same contract's own bars
    db = pd.DataFrame(cur.fetchall(), columns=['ts', 'open', 'high', 'low', 'close', 'volume', 'bid_volume', 'ask_volume']); c.close()
    if db.empty: return dict(date=d, status='NO_DB_BARS', code=meta['code'])
    for k in ['open', 'high', 'low', 'close']: db[k] = db[k].astype(float)
    for k in ['volume', 'bid_volume', 'ask_volume']: db[k] = db[k].fillna(0).astype(float)
    db = db.set_index('ts'); mins = db.index.hour * 60 + db.index.minute; rth = (mins >= 570) & (mins < 960)
    out = dict(date=d, code=meta['code'], used_mapped=meta['used_mapped'], layout=meta['layout'], n_trades=meta['n_trades'], unknown_share=meta['unknown_share'], backwards=meta['backwards'])
    for nm, mask in (('rth', rth), ('gbx', ~rth)):
        dbs = db[mask]; j = dbs.join(tm, how='inner'); s = stats(j)
        s['missing_in_ticks'] = float(1 - len(j) / len(dbs)) if len(dbs) else None; s['db_minutes'] = int(len(dbs))
        for k, v in s.items(): out[f'{nm}_{k}'] = v
    fails = []
    out['globex_flag'] = bool(out['gbx_db_minutes'] and (out.get('gbx_hl_mismatch', 0) > 0.02 or (out['gbx_missing_in_ticks'] or 0) > 0.02))
    if d not in TRADE_DATES:                     # a Sunday / holiday evening file: only Globex minutes exist; judged by the Globex flag alone
        out['status'] = 'EVENING_FLAG' if out['globex_flag'] else 'EVENING_OK'; return out
    if out['rth_db_minutes'] == 0: fails.append('no_rth_db')
    else:
        if out.get('rth_hl_mismatch', 1) > 0.02: fails.append('rth_high_low')
        if out['rth_missing_in_ticks'] > 0.01: fails.append('rth_missing')
    if (meta['unknown_share'] or 0) > 0.02: fails.append('aggressor')
    out['status'] = 'FAIL:' + '+'.join(fails) if fails else 'OK'
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--workers', type=int, default=8); ap.add_argument('--sym', default='NQ'); A = ap.parse_args()
    if A.sym != SYM: os.environ['MSM_SYM'] = A.sym; os.execv(sys.executable, [sys.executable] + sys.argv)
    os.makedirs(OUT, exist_ok=True)
    dates = sorted(os.path.basename(p)[:10] for p in glob.glob(os.path.join(TICKS, '*.meta.json')))
    with Pool(A.workers) as pool: rows = list(pool.imap_unordered(work, dates))
    df = pd.DataFrame(rows).sort_values('date'); store_atomic(os.path.join(OUT, f'{SYM}_ticks_vs_db.csv'), lambda t: df.to_csv(t, index=False))
    print('dates', len(df)); print(df.status.value_counts().to_string())
    ok = df[df.status == 'OK']
    print('OK days: RTH high/low mismatch median %.4f max %.4f; RTH vol ratio median %.3f; buy/askvol median %.3f; globex flagged %d' % (ok.rth_hl_mismatch.median(), ok.rth_hl_mismatch.max(), ok.rth_vol_ratio.median(), ok.rth_buy_vs_askvol.median(), ok.globex_flag.sum()))
    for era, a, b in (('explore', '2023-03-07', '2025-05-16'), ('sealed', '2025-05-17', '2026-06-14'), ('forward', '2026-06-15', '2026-12-31')):
        e = df[(df.date >= a) & (df.date <= b) & df.date.isin(TRADE_DATES)]; print(f'{era}: {len(e)} dates, OK {int((e.status == "OK").sum())}, failed {int((e.status != "OK").sum())} ({(e.status != "OK").mean():.1%})')
    print('evening files:', df[~df.date.isin(TRADE_DATES)].status.value_counts().to_dict())
    print(df[df.date.isin(TRADE_DATES) & (df.status != 'OK')][['date', 'code', 'status', 'rth_hl_mismatch', 'rth_missing_in_ticks', 'rth_vol_ratio']].to_string(max_rows=80))
