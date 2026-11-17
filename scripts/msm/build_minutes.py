"""1-minute bars for every stored session from the msm tick store (store.minute_bars; stamped at the minute START, cv-118). Reads no outcome.
Output scratch/msm/minutes/NQ_minutes.parquet: date (trade date), sec (minute start, seconds since the 18:00 ET open), o h l c v buy sell n, evening_missing, code (contract).
Usage: scratch/.venv/bin/python scripts/msm/build_minutes.py [--sym NQ|ES] [--to YYYY-MM-DD] [--workers 8]  (output <SYM>_minutes.parquet)"""
import os, sys, glob, argparse
from multiprocessing import Pool
import pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import store
OUT = os.path.join(store.ROOT, 'scratch', 'msm', 'minutes')


SYM = 'NQ'


def work(d):
    s = store.load_session(d, SYM)
    if s is None or len(s) == 0: return None
    m = store.minute_bars(s).reset_index(); m.insert(0, 'date', d); m['evening_missing'] = s.attrs['evening_missing']; m['code'] = s.attrs['code']
    return m


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--workers', type=int, default=8); ap.add_argument('--sym', default='NQ'); ap.add_argument('--to', default='2099-12-31'); A = ap.parse_args(); os.makedirs(OUT, exist_ok=True)
    SYM = A.sym
    cal = set(store.json.load(open(os.path.join(store.ROOT, 'scratch', 'contract_by_date_20261020.json'))))     # trade dates only (Sunday / holiday evening files are read as part of the next session)
    dates = sorted(d for d in (os.path.basename(p)[:10] for p in glob.glob(os.path.join(store.TICKS, SYM, '*.parquet'))) if d in cal and d <= A.to)
    with Pool(A.workers) as pool: parts = [x for x in pool.imap(work, dates) if x is not None]
    df = pd.concat(parts, ignore_index=True); store.atomic_write(os.path.join(OUT, f'{SYM}_minutes.parquet'), lambda t: df.to_parquet(t, compression='zstd'))
    print('sessions', df.date.nunique(), 'minutes', len(df), 'evening missing', df.drop_duplicates('date').evening_missing.sum())
