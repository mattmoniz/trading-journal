import os, numpy as np, pandas as pd
from collections import defaultdict, deque
VB='/home/mmoniz/trading-journal/scratch/volbars500_full_20261028'
tr=pd.read_csv('/home/mmoniz/trading-journal/scripts/amt_vbars/trades_V1_explore.csv')
dates=sorted(f[:10] for f in os.listdir(VB) if f.endswith('.bars.tsv'))
need=set(tr['date'].astype(str))
def bucket(sec):  # sec since 18:00 ET -> (sess, 15-min ET bucket)
    m=(1080+int(sec//60))%1440
    return ('RTH' if 55800<=sec<79200 else 'GLX', (m//15)*15)
hist=defaultdict(lambda: deque(maxlen=20))  # (sess,bucket) -> per-session arrays of log dur
out={}
for d in dates:
    if d>'2025-05-16': break
    a=np.loadtxt(os.path.join(VB,d+'.bars.tsv'),delimiter='\t',ndmin=2)
    st,en=a[:,1],a[:,2]; ld=np.log(np.maximum(en-st,1e-3))
    if d in need:
        for r in tr[tr['date'].astype(str)==d].itertuples():
            k=int(r.sig); key=bucket(en[k]); H=hist[key]
            if len(H)>=10:
                pool=np.concatenate(list(H)); z=(ld[k]-pool.mean())/pool.std(ddof=1)
            else: z=np.nan
            acc=ld[k]-ld[k-3] if k>=3 else np.nan
            out[(d,r.ei,r.xj,r.dir)]=(z,acc)
    per=defaultdict(list)
    for i in range(len(en)): per[bucket(en[i])].append(ld[i])
    for key,v in per.items(): hist[key].append(np.array(v))
tr['z']=[out.get((str(r.date),r.ei,r.xj,r.dir),(np.nan,np.nan))[0] for r in tr.itertuples()]
tr['acc']=[out.get((str(r.date),r.ei,r.xj,r.dir),(np.nan,np.nan))[1] for r in tr.itertuples()]
skip=(tr.z<=-1.5)&(tr.acc<0)
print('trades',len(tr),'na z',int(tr.z.isna().sum()),'skipped',int(skip.sum()),'days',tr[skip].date.nunique())
print('base net',round(tr.net.sum(),1),' skipped net',round(tr[skip].net.sum(),1),' delta (skip gain)',round(-tr[skip].net.sum(),1))
tr['half']=np.where(tr.date<tr.date.sort_values().iloc[len(tr)//2],'H1','H2')
print(tr[skip].groupby('half').net.sum().mul(-1).round(1).to_dict(), tr[skip].groupby('dir').net.sum().mul(-1).round(1).to_dict())
# day-block bootstrap of skip gain
g=(-tr[skip].net).groupby(tr[skip].date).sum(); alld=tr.date.unique()
gd=pd.Series(0.0,index=alld); gd.loc[g.index]=g.values
rng=np.random.default_rng(1); b=np.array([gd.values[rng.integers(0,len(gd),len(gd))].sum() for _ in range(5000)])
print('day-block CI80',np.percentile(b,[10,90]).round(1),'CI95',np.percentile(b,[2.5,97.5]).round(1))
# random skip placebo: same count, random trades
rs=[-tr.net.values[rng.choice(len(tr),int(skip.sum()),replace=False)].sum() for _ in range(5000)]
print('pct vs random skip', round((np.array(rs)<=-tr[skip].net.sum()).mean()*100,1))
