"""Breadth history Step 0 (docs/BREADTH_HISTORY_PLAN_20261208.md): compress Sierra 1-second market-statistics .scid files to one row per minute.
OUTCOME-BLIND: reads only the breadth series (no NQ prices, no trade outcomes). Research window only: records after 2025-05-16 23:59:59 ET are not read
(the held-back months need a go). Streams the file in chunks through a memmap (hr-028: never the whole file in memory).
Per minute (ET, stamped at the minute START, cv-118): open / high / low / last / mean / std / n (records) / unch (unchanged records, feed health) / sec_of_high / sec_of_low,\nplus causal extreme counts and the longest run of consecutive extreme records (v2 after Hydrogen J269). TRIN is log(clip(x, 0.05, 20)) per record.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/breadth_minutes.py build SYM [SYM ...] | check SYM [SYM ...]"""
import hashlib, json, os, sys
import numpy as np, pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
SRC = '/mnt/c/SierraChart-DTC/Data'; OUT = os.path.join(ROOT, 'scratch', 'breadth')
REC = np.dtype([('t', '<i8'), ('o', '<f4'), ('h', '<f4'), ('l', '<f4'), ('c', '<f4'), ('nt', '<u4'), ('v', '<u4'), ('bv', '<u4'), ('av', '<u4')])
EPOCH = pd.Timestamp('1899-12-30', tz='UTC'); END_ET = pd.Timestamp('2025-05-16 23:59:59', tz='America/New_York'); CHUNK = 4_000_000
CHANGES = ('2019-04-01', '2026-09-03')   # Sierra calculation changes (SCMarketStatistics doc); the 2026 one is outside this window


def end_us():
    return int((END_ET.tz_convert('UTC') - EPOCH) / pd.Timedelta(microseconds=1))


LOGCLIP = ('TRIN',)   # J269: TRIN is a ratio of ratios; one near-zero DecVol print explodes a minute -> log(clip(x, 0.05, 20)) per record BEFORE aggregating
WARM = 20             # sessions of prior daily extremes behind each causal threshold


def _open(sym):
    p = os.path.join(SRC, f'{sym}.scid'); hdr = open(p, 'rb').read(56); assert hdr[:4] == b'SCID'
    hs, rs = int.from_bytes(hdr[4:8], 'little'), int.from_bytes(hdr[8:12], 'little'); assert rs == 40
    n = (os.path.getsize(p) - hs) // rs; return p, n, np.memmap(p, dtype=REC, mode='r', offset=hs, shape=(n,))


def _quarters(mm, stop):
    """Index ranges aligned to ET calendar-quarter starts (so no session is split across two reads)."""
    q = pd.date_range('2016-01-01', '2025-07-01', freq='QS', tz='America/New_York')
    cut = [int(np.searchsorted(mm['t'], int((x.tz_convert('UTC') - EPOCH) / pd.Timedelta(microseconds=1)), side='left')) for x in q]
    cut = sorted(set([0] + [min(c, stop) for c in cut] + [stop])); return list(zip(cut[:-1], cut[1:]))


def _frame(mm, a, b, sym):
    x = np.array(mm[a:b]); ts = EPOCH + pd.to_timedelta(x['t'], unit='us'); et = ts.tz_convert('America/New_York').tz_localize(None)
    f = (lambda v: np.log(np.clip(v.astype(float), 0.05, 20.0))) if sym.split('-')[0] in LOGCLIP else (lambda v: v.astype(float))
    d = pd.DataFrame({'et': et, 'o': f(x['o']), 'h': f(x['h']), 'l': f(x['l']), 'c': f(x['c'])})
    d['m'] = d.et.dt.floor('min'); d['sec'] = (d.et - d.m).dt.total_seconds(); d['td'] = d.et.dt.normalize(); d['clk'] = d.et.dt.hour * 60 + d.et.dt.minute
    d['unch'] = (d.c == d.c.shift(1)) & (d.td == d.td.shift(1)); return d


def build(sym):
    """Two passes, each per calendar quarter. Pass 1: minute stats + each session's RTH per-record 1st / 99th percentile.
    Pass 2: causal thresholds = median of the prior WARM sessions' percentiles (never the session itself); per minute the extreme-record count and the
    longest run of consecutive extreme records (J269: a sustained program sweep vs a one-print spike)."""
    p, n, mm = _open(sym); stop = int(np.searchsorted(mm['t'], end_us(), side='right')); Q = _quarters(mm, stop); parts, dq = [], []
    for a, b in Q:
        d = _frame(mm, a, b, sym); g = d.groupby('m', sort=True)
        G = g.agg(open=('o', 'first'), high=('h', 'max'), low=('l', 'min'), last=('c', 'last'), mean=('c', 'mean'), std=('c', 'std'), n=('c', 'size'), unch=('unch', 'sum'))
        G['sec_of_high'] = d.loc[g.h.idxmax(), 'sec'].to_numpy(); G['sec_of_low'] = d.loc[g.l.idxmin(), 'sec'].to_numpy(); parts.append(G)
        R = d[(d.clk >= 570) & (d.clk < 960)]; dq.append(R.groupby('td').c.quantile([0.01, 0.99]).unstack())
    G = pd.concat(parts).sort_index(); DQ = pd.concat(dq).sort_index(); DQ.columns = ['p01', 'p99']
    DQ = DQ[DQ.index.dayofweek < 5]; TH = DQ.rolling(WARM, min_periods=WARM).median().shift(1)   # causal: prior sessions only
    xs = []
    for a, b in Q:
        d = _frame(mm, a, b, sym); th = TH.reindex(d.td); hi, lo = th.p99.to_numpy(), th.p01.to_numpy()
        e_hi = (d.c.to_numpy() >= hi) & np.isfinite(hi); e_lo = (d.c.to_numpy() <= lo) & np.isfinite(lo); out = {}
        for nm, e in (('hi', e_hi), ('lo', e_lo)):
            s = pd.Series(e); brk = (s != s.shift(1)) | (d.m != d.m.shift(1)); rid = brk.cumsum()
            runs = pd.DataFrame({'m': d.m, 'rid': rid, 'e': s})[s].groupby(['m', 'rid']).size()
            out[f'ext_{nm}_n'] = pd.Series(e, index=d.index).groupby(d.m).sum(); out[f'ext_{nm}_run'] = runs.groupby(level=0).max() if len(runs) else pd.Series(dtype=float)
        xs.append(pd.DataFrame(out))
    X = pd.concat(xs); X = X[~X.index.duplicated()]; G = G.join(X, how='left')
    for c in ('ext_hi_n', 'ext_lo_n', 'ext_hi_run', 'ext_lo_run'):
        G[c] = G[c].fillna(0).astype('int32')
    G.index.name = 'minute_et'; G = G.reset_index(); G['trade_date'] = G.minute_et.dt.normalize(); G['clock'] = G.minute_et.dt.hour * 60 + G.minute_et.dt.minute
    G['thr_ready'] = G.trade_date.map(TH.p99.notna()).fillna(False).astype(bool)
    chg = pd.Timestamp(CHANGES[0]); sess = pd.Series(DQ.index); k = int((sess < chg).sum())
    G['post_change_warmup'] = (G.trade_date >= chg) & (G.trade_date <= (sess.iloc[min(k + WARM, len(sess) - 1)]))   # thresholds straddle the 2019 change here
    os.makedirs(OUT, exist_ok=True); fp = os.path.join(OUT, f'minutes_{sym}.parquet'); G.to_parquet(fp, index=False); DQ.to_parquet(os.path.join(OUT, f'daily_extremes_{sym}.parquet'))
    man = os.path.join(OUT, 'manifest.json'); M = json.load(open(man)) if os.path.exists(man) else {}
    M[sym] = dict(version=2, source=p, source_records=int(n), read_records=stop, source_bytes=os.path.getsize(p), log_clip=sym.split('-')[0] in LOGCLIP, first=str(G.minute_et.iloc[0]),
                  last=str(G.minute_et.iloc[-1]), minutes=len(G), sha256=hashlib.sha256(open(fp, 'rb').read()).hexdigest()[:16], built=pd.Timestamp.now().isoformat(timespec='seconds'))
    json.dump(M, open(man, 'w'), indent=1); print(sym, json.dumps(M[sym]), flush=True)


def check(sym):
    G = pd.read_parquet(os.path.join(OUT, f'minutes_{sym}.parquet')); G['td'] = G.trade_date
    R = G[(G.clock >= 570) & (G.clock < 960)]; per = R.groupby('td').agg(mins=('clock', 'size'), secs=('n', 'sum'), lo=('low', 'min'), hi=('high', 'max'), last=('last', 'last'))
    wd = per.index.dayofweek < 5; per = per[wd]
    rep = dict(sym=sym, rth_days=len(per), first=str(per.index.min().date()), last=str(per.index.max().date()),
               days_full_390=int((per.mins >= 389).sum()), days_short_lt300=int((per.mins < 300).sum()), short_days=[str(d.date()) for d in per.index[per.mins < 300]][:40],
               frozen_days=int((per.hi == per.lo).sum()), rth_mins_median=float(per.mins.median()), secs_per_min_median=float((per.secs / per.mins).median()))
    q = R.groupby(R.td.dt.year)['last'].describe(percentiles=[.01, .5, .99])[['count', '1%', '50%', '99%']].round(3)
    rep['by_year'] = {int(k): v for k, v in q.to_dict('index').items()}
    c = pd.Timestamp(CHANGES[0]); b = R[(R.td < c) & (R.td >= c - pd.Timedelta(days=90))]['last']; a = R[(R.td >= c) & (R.td < c + pd.Timedelta(days=90))]['last']
    rep['change_2019'] = dict(before=dict(p1=round(float(b.quantile(.01)), 3), p50=round(float(b.median()), 3), p99=round(float(b.quantile(.99)), 3), sd=round(float(b.std()), 3)),
                              after=dict(p1=round(float(a.quantile(.01)), 3), p50=round(float(a.median()), 3), p99=round(float(a.quantile(.99)), 3), sd=round(float(a.std()), 3)))
    json.dump(rep, open(os.path.join(OUT, f'check_{sym}.json'), 'w'), indent=1, default=str); print(json.dumps(rep, default=str))


if __name__ == '__main__':
    st, syms = sys.argv[1], sys.argv[2:]
    for s in syms:
        {'build': build, 'check': check}[st](s)
