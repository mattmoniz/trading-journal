"""Stat book step 1 (register row 475): OUTCOME-BLIND front-month 1-minute series for NQ / ES / RTY / ZN, 2010 -> today.
Reads the per-contract 1-minute files (scratch/quant/bars_1m_all, vault included on the user's go 2026-12-12 'Go back 2010 on all the data')
and the causal latched front-month calendar (scratch/quant/roll/roll_<ROOT>.parquet, the panel's own). For each contract it keeps its
front days PLUS the 3 trade dates before its first front day, so every 'prior day' level is read from the SAME contract (no roll gap).
Writes scratch/statbook/min_<ROOT>.parquet: ts_utc (bar START), trade_date, et_min (0..1439 ET clock), contract, is_front, o h l c v.
No labels, no returns: no ledger look (hr-023). One contract file at a time (hr-028).
"""
import os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(REPO, 'scripts', 'quant'))
import panel as P  # noqa: E402  (contract_files, off_schedule, trade_date_of: the panel's own definitions, hr-022)
OUT = os.path.join(REPO, 'scratch', 'statbook')

def build(root):
    cal = pd.read_parquet(os.path.join(P.ROLL_DIR, f'roll_{root}.parquet'))[['trade_date', 'contract']]
    cal['trade_date'] = pd.to_datetime(cal.trade_date)
    keep = {}
    for c, g in cal.groupby('contract'):
        keep[c] = (set(g.trade_date), g.trade_date.min())
    parts = []
    for c, p in P.contract_files(root).items():
        if c not in keep: continue
        front, first = keep[c]
        df = pd.read_parquet(p, columns=['open', 'high', 'low', 'close', 'volume'])
        df = df[~P.off_schedule(df.index)]
        if df.empty: continue
        td = P.trade_date_of(df.index)
        tdi = td.to_numpy().astype('datetime64[D]').astype(np.int64)
        fi = np.array(sorted(pd.DatetimeIndex(list(front)).to_numpy().astype('datetime64[D]').astype(np.int64)))
        uniq = np.unique(tdi); pre = uniq[uniq < fi.min()][-3:]
        m = np.isin(tdi, np.r_[fi, pre])
        df = df[m]; td = td[m]; tdi = tdi[m]
        et = df.index.tz_convert(P.ET)
        parts.append(pd.DataFrame({'ts_utc': df.index, 'trade_date': td, 'et_min': (et.hour * 60 + et.minute).astype('int16'),
                                   'contract': c, 'is_front': np.isin(tdi, fi), 'o': df.open.to_numpy(), 'h': df.high.to_numpy(),
                                   'l': df.low.to_numpy(), 'c': df.close.to_numpy(), 'v': df.volume.to_numpy()}))
    out = pd.concat(parts, ignore_index=True).sort_values(['contract', 'ts_utc']).reset_index(drop=True)
    out.to_parquet(os.path.join(OUT, f'min_{root}.parquet'), index=False)
    fr = out[out.is_front]
    print(root, len(out), 'rows; front days', fr.trade_date.nunique(), fr.trade_date.min().date(), '->', fr.trade_date.max().date(), flush=True)

if __name__ == '__main__':
    for r in (sys.argv[1:] or ['NQ', 'ES', 'RTY', 'ZN']):
        build(r)
