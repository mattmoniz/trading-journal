#!/usr/bin/env python3
# Quote-filled clock trades from Sierra .scid tick files: buy at the ASK, sell at the BID of the first tick at/after each clock (scid tick records: h = ask, l = bid;
# verified 2026-12-14 on 6JH27 / SIH27: 99% / 90% of ask-side trades print at h, bid-side at l). Memmap + searchsorted per contract (hr-028).
# Usage: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/quant/quote_fills.py ROOT TZ HH:MM HH:MM SIDE(+1/-1) USD_PER_SCID_POINT FEE_RT FROM CAL
#   e.g. 6J Asia/Tokyo 9:55 11:00 1 125000 4.80 2019-01-01 XTKS   (6J scid prices are 100x dollars a yen). Reads <= 2025-05-16 unless END (arg 10) is given.
import sys, os, numpy as np, pandas as pd
dt=np.dtype([('t','<i8'),('o','<f4'),('h','<f4'),('l','<f4'),('c','<f4'),('nt','<u4'),('tv','<u4'),('bv','<u4'),('av','<u4')])
D='/mnt/c/SierraChart-DTC/Data'; EPOCH=pd.Timestamp('1899-12-30',tz='UTC')
def us(ts): return int((ts-EPOCH)/pd.Timedelta(microseconds=1))
cache={}
def quote(con, ts):
    if con not in cache:
        p=f'{D}/{con}.scid'; n=(os.path.getsize(p)-56)//40; m=np.memmap(p,dtype=dt,mode='r',offset=56,shape=(n,)); cache.clear(); cache[con]=(m,np.asarray(m['t']))
    m,t=cache[con]; i=np.searchsorted(t,us(ts))
    while i<len(t) and (m['h'][i]<=0 or m['l'][i]<=0 or m['h'][i]<m['l'][i]): i+=1
    if i>=len(t): return None
    lag=(t[i]-us(ts))/1e6
    return (float(m['l'][i]),float(m['h'][i]),lag) if lag<=60 else None
root,tz,(eh,em),(xh,xm),side,mult,fee,lo,cal=sys.argv[1],sys.argv[2],tuple(map(int,sys.argv[3].split(':'))),tuple(map(int,sys.argv[4].split(':'))),int(sys.argv[5]),float(sys.argv[6]),float(sys.argv[7]),sys.argv[8],sys.argv[9]
END=sys.argv[10] if len(sys.argv)>10 else '2025-05-16'   # optional END: only past the held-back date when that window is already spent (say which look spent it)
OUTSEC=float(sys.argv[11]) if len(sys.argv)>11 else 0.0   # optional exit seconds after the exit minute (the gold seat exits at :55)
import exchange_calendars as xc
sess=pd.DatetimeIndex(xc.get_calendar(cal,start=lo,end=END).sessions).tz_localize(None).normalize()
roll=pd.read_parquet(f'scratch/stat_model/roll_{root}.parquet',columns=['trade_date','contract']).set_index('trade_date').contract
rows=[]
for d in sess:
    te=pd.Timestamp(d).tz_localize(tz)+pd.Timedelta(hours=eh,minutes=em); tx=pd.Timestamp(d).tz_localize(tz)+pd.Timedelta(hours=xh,minutes=xm,seconds=OUTSEC)
    td=(te.tz_convert('America/New_York')+pd.Timedelta(hours=6)).tz_localize(None).normalize()
    if td not in roll.index or tx<=te: continue
    con=roll[td]
    if not os.path.exists(f'{D}/{con}.scid'): continue
    a=quote(con,te.tz_convert('UTC')); b=quote(con,tx.tz_convert('UTC'))
    if a is None or b is None: continue
    (bid0,ask0,l0),(bid1,ask1,l1)=a,b
    fill=(bid1-ask0) if side>0 else (bid0-ask1)          # long: buy ask, sell bid; short: sell bid, buy ask
    mid=side*(((bid1+ask1)-(bid0+ask0))/2)
    rows.append(dict(date=d,con=con,fill_usd=fill*mult,mid_usd=mid*mult,spr0=(ask0-bid0),spr1=(ask1-bid1),lag0=l0,lag1=l1))
R=pd.DataFrame(rows); R.to_parquet(f'scratch/quant/quote_fills_{root}.parquet')
def st(x): x=np.asarray(x,float); return f"{x.mean():+.2f} (t {x.mean()/x.std()*np.sqrt(len(x)):+.2f})"
for nm,m in (('all',R.date>=lo),('to 2020',R.date<'2021-01-01'),('2021-25-05-16',(R.date>='2021-01-01')&(R.date<='2025-05-16')),('after 2025-05-16',R.date>'2025-05-16')):
    if not m.any(): continue
    S=R[m]; print(f"{root} {nm} n {len(S)} | mid gross {st(S.mid_usd)} | quote-filled gross {st(S.fill_usd)} | net of fee {fee}: {st(S.fill_usd-fee)} | median spread entry/exit {S.spr0.median():.5g}/{S.spr1.median():.5g} | mean lag {S.lag0.mean():.1f}s/{S.lag1.mean():.1f}s")
