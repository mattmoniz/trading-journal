"""Descriptive: who moves first, VX or NQ (1-min cross-correlation + timing around big NQ moves). Look 531, claim vx_nq_leadlag_descriptive_20261124."""
import sys; sys.path.insert(0,'scripts/vx_flow'); import numpy as np, pandas as pd
import vx_flow_lead_explore as base
lo,hi='2026-06-15','2026-11-25'
vx,_=base.vx_front(); nq=base.nq_minutes(lo,hi); full=pd.date_range(lo,hi,freq='min',inclusive='left')
V=vx.reindex(full); N=nq.reindex(full)
vc=V['c'].ffill(limit=5); vs=V['sym'].ffill(limit=5); nc=N['c']; ncon=N['contract']
dv=vc.diff().where(vs==vs.shift()); dn=nc.diff().where(ncon==ncon.shift())
hm=full.hour*60+full.minute; sess=np.where((hm>=570)&(hm<960),'RTH',np.where((hm>=1080)|(hm<570),'GLX',None))
print('1) Correlation of VX 1-min change at minute t with NQ 1-min change at minute t+k (negative = they move opposite, as usual)')
print('   k<0: NQ moved BEFORE the VX move;  k>0: NQ moves AFTER the VX move')
for s in ('RTH','GLX'):
    m=pd.Series(sess==s,index=full)
    out=[]
    for k in range(-5,6):
        a=dv[m]; b=dn.shift(-k)[m]; ok=a.notna()&b.notna()&(a!=0)
        out.append((k, round(np.corrcoef(a[ok],b[ok])[0,1],3)))
    print('  ',s,out)
# 2) event timing around big NQ moves
print('\n2) Around big NQ moves (15-min NQ move beyond its trailing-20-day 97.5th pct, one per hour), average path, sign-flipped so both show the move as positive')
nq15=nc-nc.shift(15); same15=ncon==ncon.shift(15)
day=pd.Series((full+pd.Timedelta(hours=6)).date,index=full)
res={}
for s in ('RTH','GLX'):
    m=(sess==s)&same15.values
    x=nq15[m].dropna(); d=day[x.index]
    thr={}
    days=sorted(d.unique())
    for i,dd in enumerate(days):
        prev=days[max(0,i-20):i]
        if len(prev)<20: continue
        thr[dd]=np.nanpercentile(np.abs(x[d.isin(prev)]),97.5)
    ev=[];last=None
    for t,v in x.items():
        th=thr.get(day[t])
        if th is None or abs(v)<th: continue
        if last is not None and (t-last)<pd.Timedelta(minutes=60): continue
        ev.append((t,np.sign(v))); last=t
    pathN=[];pathV=[]
    for t,sg in ev:
        i=full.get_loc(t)
        if i<45 or i+45>=len(full): continue
        n=nc.iloc[i-45:i+46].values; v=vc.iloc[i-45:i+46].values
        if np.isnan(n).any() or np.isnan(v).any() or vs.iloc[i-45]!=vs.iloc[i+45] or ncon.iloc[i-45]!=ncon.iloc[i+45]: continue
        pathN.append(sg*(n-n[30])); pathV.append(-sg*(v-v[30]))   # anchor = 15 min before the trigger (start of the 15-min window)
    PN=np.mean(pathN,0); PV=np.mean(pathV,0); rel=np.arange(-45,46)+15   # index 30 = t-15 = START of the NQ 15-min move -> 0
    def frac_time(P,f):
        tot=P[-1]; idx=np.where(P>=f*tot)[0]; return int(rel[idx[0]]) if len(idx) else None
    print(f'  {s}: {len(pathN)} events')
    for f in (0.1,0.25,0.5,0.75):
        print(f'     reached {int(f*100)}% of its +30-min move: NQ at {frac_time(PN,f):+d} min, VX at {frac_time(PV,f):+d} min (0 = start of NQ move)')
    sel=[-15,-10,-5,-2,0,2,5,8,10,12,15,20,30,45]
    print('     minute vs NQ start:', sel); print('     NQ % of final  :', [int(100*PN[list(rel).index(k)]/PN[-1]) for k in sel]); print('     VX % of final  :', [int(100*PV[list(rel).index(k)]/PV[-1]) for k in sel])
