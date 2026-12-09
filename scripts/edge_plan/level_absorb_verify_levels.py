"""Row 427: independent check of the blind charts' levels (user 12-09: 'Did you confirm the indicator levels with real data?').
Levels from the chart builder (1-minute bars path) vs (A) the raw tick store (a separate data path) and (B) Sierra's own daily
files (.dly, settlement close). No outcomes are read (levels only). Usage: level_absorb_verify_levels.py <key3.json>"""
import json, os, sys, datetime
import numpy as np, pandas as pd, pyarrow.parquet as pq
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import level_absorb as LA, level_absorb_blind_sheet3 as B3
import store as ST
key = json.load(open(sys.argv[1])); TK = LA.TICKS
CTX = LA.build_ctx(('2016-10-03', '2020-12-31'))
def ticks(d):
    f = os.path.join(TK, d + '.parquet'); m = json.load(open(os.path.join(TK, d + '.meta.json')))
    t = pq.read_table(f, columns=['ts_us', 'price']).to_pandas(); return t, m['code']
def et_sec(ts_us, d):   # seconds from the 18:00 ET open of trade date d
    return (ts_us - ST.session_open_utc_us(d)) / 1e6
rows = []
for i, k in sorted(key.items()):
    d = k['date']; days = CTX['days']; j = days.index(d); p = days[j - 1]
    D, M, LV, sig, bl, ff = LA.prep_day(CTX, d); E = B3.all_levels(D, M, LV, B3.pd_profile(B3.prior_rth(CTX, d))); b = int(k['bar'])
    lv = {n: float(E[n][b]) for n in ('pd_h', 'pd_l', 'onh', 'onl', 'ib_h', 'ib_l', 'pd_close')}
    t, code = ticks(d); tp, codep = ticks(p); s = et_sec(t.ts_us.to_numpy(), d); sp = et_sec(tp.ts_us.to_numpy(), p)
    R0, R1, IB1 = LA.T(9, 30), LA.T(16, 0), LA.T(10, 30)
    pr = tp.price.to_numpy()[(sp >= R0) & (sp < R1)]
    ind = dict(pd_h=pr.max(), pd_l=pr.min(), pd_close=pr[-1]) if codep == code and len(pr) else {}
    on = t.price.to_numpy()[(s >= 0) & (s < R0)]
    prevcal = (datetime.date.fromisoformat(d) - datetime.timedelta(days=1)).isoformat()
    if os.path.exists(os.path.join(TK, prevcal + '.parquet')):
        tq, cq = ticks(prevcal)
        if cq == code:
            sq = et_sec(tq.ts_us.to_numpy(), d); on = np.r_[tq.price.to_numpy()[(sq >= 0) & (sq < R0)], on]
    if len(on): ind.update(onh=on.max(), onl=on.min())
    ib = t.price.to_numpy()[(s >= R0) & (s < IB1)]
    if len(ib) and k['end_sec'] >= IB1: ind.update(ib_h=ib.max(), ib_l=ib.min())
    dly = f"/mnt/c/SierraChart/Data/{code[:3]}{code[-1]}.CME.dly"; settle = np.nan
    if os.path.exists(dly):
        Dl = pd.read_csv(dly, skipinitialspace=True); Dl['Date'] = pd.to_datetime(Dl['Date']).dt.strftime('%Y-%m-%d')
        r = Dl[Dl.Date == p]; settle = float(r.Close.iloc[0]) / 100 if len(r) else np.nan
    row = dict(id=i, date=d, settle_dly=settle, pd_close=lv['pd_close'])
    for n, v in lv.items():
        row[n + '_diff'] = (v - ind[n]) if n in ind and np.isfinite(v) else np.nan
    rows.append(row)
R = pd.DataFrame(rows); R['settle_minus_pdclose'] = R.settle_dly - R.pd_close
R.to_csv('scratch/edge_plan/level_absorb/neon/verify_levels.csv', index=False)
for c in [c for c in R.columns if c.endswith('_diff')] + ['settle_minus_pdclose']:
    x = R[c].dropna(); print(f"{c:22s} n={len(x):3d} exact={int((x.abs() < 1e-9).sum()):3d} max|diff|={x.abs().max() if len(x) else float('nan'):.2f} median={x.median() if len(x) else float('nan'):.2f}")
