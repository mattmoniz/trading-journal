import pandas as pd, numpy as np
SC='/home/mmoniz/trading-journal/scratch/stat_model'
E=pd.read_parquet('/home/mmoniz/trading-journal/scratch/gold_crude/stage_e/trades_GC.parquet'); E=E[E.fresh].reset_index(drop=True)
d=pd.read_parquet(f'{SC}/stitched_1m_GC.parquet',columns=['high','low','close','trade_date'],filters=[('trade_date','>=',pd.Timestamp('2019-01-01')),('trade_date','<=',pd.Timestamp('2025-05-16'))])
et=d.index.tz_convert('America/New_York'); d['of']=((et.hour*60+et.minute-1080)%1440)
PIT1=(13*60+30-1080)%1440
g=d.groupby('trade_date')
out=[]
for _,t in E.iterrows():
    b=g.get_group(t.date); e=b[b.of<=t.k].close.iloc[-1]; w=b[(b.of>t.k)&(b.of<PIT1)]
    ex=b[b.of<PIT1].close.iloc[-1]
    mae=(e-w.low.min()) if t.side==1 else (w.high.max()-e)
    mfe=(w.high.max()-e) if t.side==1 else (e-w.low.min())
    adr=(lambda x: x)(None)
    out.append(dict(date=t.date,side=t.side,pts=t.pts,mae=max(mae,0) if len(w) else 0.0,mfe=mfe if len(w) else 0.0,mins=int(PIT1-t.k)))
M=pd.DataFrame(out)
print('trades',len(M),'| minutes held median',M.mins.median(),'| MAE pts: median',M.mae.median(),'p90',M.mae.quantile(.9).round(1),'p95',M.mae.quantile(.95).round(1),'max',M.mae.max().round(1))
for s in (10,15,20,25,30,40):
    hit=M.mae>=s
    # a stop hit = loss of s pts (plus slippage ignored) instead of the trade's own result
    new=np.where(hit,-s,M.pts)
    print(f"stop {s:>2} pts (${s*10} on MGC): {hit.sum():>3} of {len(M)} trades would have hit it | net a trade {(M.pts*10-3.6).mean():+.2f} -> {(new*10-3.6).mean():+.2f}")
print(M.sort_values('mae',ascending=False).head(6).to_string())
day=d[d.of<1380].groupby('trade_date').agg(h=('high','max'),l=('low','min'))
adr=(day.h-day.l).rolling(20).mean().shift(1)
M['adr']=M.date.map(adr); M['mae_r']=M.mae/M.adr
print('\nMAE as a share of the 20-day range: median',M.mae_r.median().round(3),'p90',M.mae_r.quantile(.9).round(3),'p95',M.mae_r.quantile(.95).round(3),'max',M.mae_r.max().round(3))
for s in (0.2,0.3,0.4,0.5,0.6,0.75,1.0):
    hit=M.mae_r>=s; new=np.where(hit,-s*M.adr,M.pts)
    print(f"stop {s:.2f} x 20-day range: {hit.sum():>3} of {len(M)} hit | net a trade {(M.pts*10-3.6).mean():+.2f} -> {(new*10-3.6).mean():+.2f}")
f=pd.read_parquet('/home/mmoniz/trading-journal/scratch/gold_crude/forward/stitched_1m_GC.parquet',columns=['high','low','trade_date'])
fe=f.index.tz_convert('America/New_York'); f['of']=((fe.hour*60+fe.minute-1080)%1440)
fd=f[f.of<1380].groupby('trade_date').agg(h=('high','max'),l=('low','min')); now=(fd.h-fd.l).tail(20).mean()
print(f"\ntoday's 20-day range (sessions to {fd.index.max().date()}): {now:.1f} pts")
